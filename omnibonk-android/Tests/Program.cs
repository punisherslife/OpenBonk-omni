using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using LiteNetLib;
using MemoryPack;
using OmniBonk.Direct;
using OmniBonk.Services;
using OmniBonk.Common.Messages;
using OmniBonk.Common.Messages.GameNetworkMessages;

int checks=0;
void Check(bool ok,string name){if(!ok)throw new Exception("FAIL: "+name);Console.WriteLine("PASS: "+name);checks++;}
int Port(){using var s=new UdpClient(0);return ((IPEndPoint)s.Client.LocalEndPoint!).Port;}
void Pump(Func<bool> done,params DirectSession[] sessions){var deadline=DateTime.UtcNow.AddSeconds(5);while(!done()&&DateTime.UtcNow<deadline){foreach(var s in sessions)s.Poll();Thread.Sleep(5);}}
Check(!LanPairing.Private(IPAddress.Parse("8.8.8.8"))&&LanPairing.Private(IPAddress.Parse("192.168.10.2")),"LAN private IPv4 scope");
using(var defaults=new LanPairing("127.0.0.1","Test",false,27015,true))
    Check(defaults.Select("127.0.0.1")&&defaults.GamePort==27015,"IP alone uses default game port");
int gamePort=Port();
while(gamePort==27016)gamePort=Port();
using(var owner=new LanPairing("127.0.0.1","Owner",true,gamePort,true)){
    double now=0;
    void PairUntil(LanPairing guest,Func<bool> done){
        var until=DateTime.UtcNow.AddSeconds(12);
        while(!done()&&DateTime.UtcNow<until){now+=.05;guest.Poll(now);owner.Poll(now);Thread.Sleep(10);}
        Check(done(),"pairing step completed");
    }
    using var visitor=new LanPairing("127.0.0.1","Guest",false,27015,true);
    Check(!visitor.Select("8.8.8.8")&&!visitor.Select("127.0.0.1:0")&&!visitor.Select("127.0.0.1:27016"),"private endpoint checks");
    Check(visitor.Select("127.0.0.1:"+gamePort),"manual IP:port without discovery");
    PairUntil(visitor,()=>visitor.Approved);
    Check(owner.Approved&&owner.Guest=="Guest"&&owner.PeerAddress=="127.0.0.1","first guest admitted automatically");
    Check(owner.RoomSecret==visitor.RoomSecret,"paired phones share the temporary session key");
    using(var other=new LanPairing("127.0.0.1","Other",false,27015,true)){
        other.Select("127.0.0.1:"+gamePort);
        for(int tick=0;tick<150;tick++){now+=.05;other.Poll(now);owner.Poll(now);Thread.Sleep(10);}
        Check(!other.Approved&&owner.Guest=="Guest"&&owner.RoomSecret==visitor.RoomSecret,"second guest cannot replace first");
    }
    using var server=new DirectSession(true,owner.RoomSecret,"Owner"){ApprovedLanGuest=IPAddress.Parse(owner.PeerAddress),RequireLobbyStart=true,MaxGuests=1};
    using var client=new DirectSession(false,visitor.RoomSecret,"Guest"){RequireLobbyStart=true};
    server.StartHost(owner.GamePort);client.Join(visitor.Address,visitor.GamePort);
    Pump(()=>client.Connected,server,client);
    Check(client.Connected&&client.SetGuestLobbyReady(true),"automatic LAN join enters real authenticated lobby");
    Pump(()=>server.GuestLobbyReady,server,client);
    Check(server.TryStartLobby(),"LAN host can start after ready");
    Pump(()=>client.LobbyStarted,server,client);
    Check(client.LobbyStarted,"LAN client receives native lobby start");
}
// A single host accepts LAN ephemeral credentials and private WAN invite, without leaking either to the other.
Check(DirectInvite.IsPublicAddress("8.8.8.8",out _)&&!DirectInvite.IsPublicAddress("192.168.1.3",out _)&&!DirectInvite.IsPublicAddress("100.64.1.3",out _)&&!DirectInvite.IsPublicAddress("127.0.0.1",out _),"public IPv4 validation");
var primary=DirectSession.CreateInviteSecret();var localKey=DirectSession.CreateInviteSecret();
foreach(bool lanMode in new[]{true,false}){
    int dualPort=Port();using var dual=new DirectSession(true,primary,"UnifiedHost"){RequireLobbyStart=true,MaxGuests=1};
    dual.StartHost(dualPort,false);Check(dual.SetHostLobbyOptions(42),"set native lobby option bits");dual.AuthorizeLanGuest(IPAddress.Loopback,localKey);
    using var peer=new DirectSession(false,lanMode?localKey:primary,"Guest"){RequireLobbyStart=true};peer.Join("127.0.0.1",dualPort);
    Pump(()=>peer.Connected,dual,peer);Check(peer.Connected,"unified host authenticates "+(lanMode?"LAN":"WAN")+" credential");Pump(()=>peer.LobbyOptionFlags==42,dual,peer);Check(peer.LobbyOptionFlags==42&&!peer.SetHostLobbyOptions(0),"guest sees authoritative host settings and cannot change them");dual.SetHostLobbyOptions(13);Pump(()=>peer.LobbyOptionFlags==13,dual,peer);Check(peer.LobbyOptionFlags==13,"guest gets host rule changes");
    Check(dual.SetHostLobbyReady(true),"host can ready up");Pump(()=>peer.HostLobbyReady,dual,peer);Check(peer.HostLobbyReady,"guest sees host readiness");
    Check(peer.SetGuestLobbyReady(true),"unified guest ready");Pump(()=>dual.GuestLobbyReady,dual,peer);
    Check(dual.TryStartLobby(true),"host starts with current shared XP choice");Pump(()=>peer.LobbyStarted,dual,peer);
    Check(peer.LobbyStarted&&peer.SharedExperience&&dual.SharedExperience,"last host setting propagated before game handoff");
}
using(var protectedHost=new DirectSession(true,primary,"UnifiedHost")){
    int guarded=Port();protectedHost.StartHost(guarded);protectedHost.AuthorizeLanGuest(IPAddress.Parse("127.0.0.2"),localKey);
    using var foreign=new DirectSession(false,localKey,"Wrong endpoint");foreign.Join("127.0.0.1",guarded);Pump(()=>foreign.Connected,protectedHost,foreign);
    Check(!foreign.Connected,"LAN secret rejected from non-paired endpoint");
}
var key=RandomNumberGenerator.GetBytes(32);var cn=RandomNumberGenerator.GetBytes(32);var hn=RandomNumberGenerator.GetBytes(32);
using(var tx=new PacketCipher(key,cn,hn,true))using(var rx=new PacketCipher(key,cn,hn,true))using(var reverse=new PacketCipher(key,cn,hn,false)){
    var packet=tx.Seal(1,new byte[]{1,2,3});var altered=(byte[])packet.Clone();altered[30]^=1;
    Check(!rx.TryOpen(1,altered,out _),"modified ciphertext rejected");
    Check(!rx.TryOpen(2,packet,out _),"wrong delivery lane rejected");
    Check(!reverse.TryOpen(1,packet,out _),"reflection rejected by directional keys");
    Check(rx.TryOpen(1,packet,out var plain)&&plain!.SequenceEqual(new byte[]{1,2,3}),"authenticated decryption");
    Check(!rx.TryOpen(1,packet,out _),"replay rejected");
    using var other=new PacketCipher(key,cn,RandomNumberGenerator.GetBytes(32),true);
    Check(!other.TryOpen(1,packet,out _),"old session packet rejected");
    var first=tx.Seal(1,new byte[]{4});var second=tx.Seal(1,new byte[]{5});
    Check(rx.TryOpen(1,second,out _)&&rx.TryOpen(1,first,out _),"bounded out-of-order datagrams accepted");
    var delayed=tx.Seal(1,new byte[]{9});for(int k=0;k<200;k++){var later=tx.Seal(1,new byte[]{10});if(!rx.TryOpen(1,later,out _))throw new Exception("later datagram not accepted");}
    Check(rx.TryOpen(1,delayed,out _)&&!rx.TryOpen(1,delayed,out _),"reliable unordered datagram survives more than 64 intervening packets without replay");
}
// OB35: both Copy LAN and Copy Internet encode the selected reachable IPv4.
// Direct invitations use only the game port, never the older RSA pairing service.
var localInviteSecret=DirectSession.CreateInviteSecret();int samePort=Port();
using(var unifiedHost=new DirectSession(true,localInviteSecret,"Host")){
    var hTrace=new List<string>();unifiedHost.Diagnostic+=hTrace.Add;unifiedHost.StartHost(samePort);
    string copied=DirectInvite.Encode("127.0.0.1",samePort,localInviteSecret);
    Check(DirectInvite.TryDecode(copied,out string endpoint,out int endpointPort,out string endpointSecret),"copied invitation parses to complete endpoint and secret");
    using var visitor35=new DirectSession(false,endpointSecret,"Guest");var gTrace=new List<string>();visitor35.Diagnostic+=gTrace.Add;visitor35.Join(endpoint,endpointPort);
    Pump(()=>visitor35.Connected,unifiedHost,visitor35);
    Check(visitor35.Connected&&unifiedHost.ConnectedPeers.Count==1,"copied code joins directly without RSA or second UDP port");
    Check(hTrace.Any(t=>t.Contains("Authenticated incoming connection request"))&&gTrace.Any(t=>t.Contains("Guest verified host proof"))&&gTrace.Any(t=>t.Contains("authenticated lobby ready")),"bounded logs distinguish request, proof and ready");
    Check(!hTrace.Concat(gTrace).Any(t=>t.Contains(localInviteSecret)||t.Contains("127.0.0.1")||t.Contains(copied)),"handshake diagnostics contain no address or invite secret");
}
var invite=DirectSession.CreateInviteSecret();int port=Port();
using var host=new DirectSession(true,invite,"Host");host.StartHost(port,false);
Check(host.LocalPort==port&&host.Connected&&host.LocalId==1,"host bound exact forwarded UDP port");
using var guest=new DirectSession(false,invite,"Guest");guest.Join("127.0.0.1",port);
Pump(()=>guest.Connected,host,guest);
Check(guest.Connected,"secure direct UDP host and guest connected (loopback)");
Check(guest.LocalId>=2&&guest.Seed==host.Seed&&host.ConnectedPeers.SequenceEqual(new[]{guest.LocalId}),"same run seed and assigned distinct game ID");
Check(!guest.SharedExperience&&guest.HostName=="Host"&&host.GetMatchInfo().Peers.Any(p=>p.Name=="Guest"),"host options and player names delivered");
IGameNetworkMessage? received=null;uint sender=0;host.Received+=(id,m)=>{received=m;sender=id;};
Check(guest.Send(1,new Introduced{ConnectionId=guest.LocalId,Name="Guest"}),"send real OmniBonk message");
Pump(()=>received!=null,host,guest);
Check(received is Introduced i&&i.Name=="Guest"&&sender==guest.LocalId,"real MemoryPack union message round-trip");
IGameNetworkMessage? guestReceived=null;guest.Received+=(id,m)=>guestReceived=m;
host.Broadcast(new PlayerUpdate{ConnectionId=1,Position=new System.Numerics.Vector3(1,2,3)},DeliveryMethod.Sequenced);
Pump(()=>guestReceived!=null,host,guest);
Check(guestReceived is PlayerUpdate update&&update.Position.Y==2,"native player-state message via sequenced UDP");
using var outsider=new DirectSession(false,DirectSession.CreateInviteSecret(),"Wrong invite");outsider.Join("127.0.0.1",port);
Pump(()=>false,host,guest,outsider);Check(!outsider.Connected&&host.ConnectedPeers.Count==1,"wrong invite cannot join");
using var secondGuest=new DirectSession(false,invite,"Second");secondGuest.Join("127.0.0.1",port);Pump(()=>secondGuest.Connected,host,guest,secondGuest);
Check(secondGuest.Connected&&secondGuest.LocalId!=guest.LocalId&&host.ConnectedPeers.Count==2,"multiple independently authenticated guests");
host.AcceptingPlayers=false;using var late=new DirectSession(false,invite,"Late");late.Join("127.0.0.1",port);Pump(()=>false,host,guest,secondGuest,late);
Check(!late.Connected&&host.ConnectedPeers.Count==2,"lobby locked rejects new joins");
secondGuest.Dispose();Pump(()=>host.ConnectedPeers.Count==1,host,guest);Check(host.ConnectedPeers.Count==1,"disconnect removes exact peer");
host.Dispose();Pump(()=>!guest.Connected,guest);Check(!guest.Connected,"host close disconnects guest");
// Full upstream INetTransport boundary on actual UDP, with a game-service fixture
// in place of Unity. Exercise buffered startup, roles, selection, sender identity and cleanup.
var key2=DirectSession.CreateInviteSecret();var port2=Port();
using var h2=new DirectSession(true,key2,"NativeHost");h2.MaxGuests=1;h2.StartHost(port2,false);
using var g2=new DirectSession(false,key2,"NativeGuest");g2.Join("127.0.0.1",port2);Pump(()=>g2.Connected,h2,g2);
Check(h2.ConnectedPeers.Count==1&&g2.Connected,"two-device bridge connection");
var hostBinding=new GameBinding();var guestBinding=new GameBinding();using var hostBridge=new DirectGameTransport();using var guestBridge=new DirectGameTransport();
hostBridge.Attach(h2,hostBinding);
INetTransport hostApi=hostBridge, guestApi=guestBridge;
Check(hostApi.IsHost()==true&&hostApi.HasAllPeersConnected()&&!hostApi.AreAllPeersReady(),"host role and unselected guest gate");
// Sends are buffered by the remote session until its native services initialize.
hostApi.SendToClient(g2.LocalId,new ProtocolHello{ConnectionId=1,ProtocolVersion=1,ModVersion="fixture"});Pump(()=>false,h2,g2);
guestBridge.Attach(g2,guestBinding);
Check(guestBinding.Messages.OfType<ProtocolHello>().Count()==1&&guestBinding.LocalId==g2.LocalId,"early real protocol hello delivered only after match init");
Check(hostBinding.Match!.Seed==guestBinding.Match!.Seed&&!guestBinding.Match.EnabledSharedExperience,"same registered seed and host options in both game bindings");
guestApi.SendToHost(new SelectedCharacter{ConnectionId=g2.LocalId,Character=5,Skin=""},NetDelivery.ReliableOrdered);Pump(()=>hostApi.AreAllPeersReady(),h2,g2);
Check(hostApi.AreAllPeersReady()&&hostApi.GetCurrentReadyPeersCount()==1&&hostBinding.Selected?.Character==5,"real selected-character message unlocks host readiness");
guestApi.SendToHost(new PlayerUpdate{ConnectionId=g2.LocalId,Position=new System.Numerics.Vector3(5,6,7)},NetDelivery.ReliableSequenced);Pump(()=>hostBinding.Messages.OfType<PlayerUpdate>().Any(),h2,g2);
Check(hostBinding.Messages.OfType<PlayerUpdate>().Single().Position.Y==6,"native player update routed by original transport seam");
guestApi.SendToHost(new PlayerUpdate{ConnectionId=1,Position=new System.Numerics.Vector3(99,99,99)},NetDelivery.ReliableOrdered);
guestApi.SendToHost(new RunStarted{MapData=1,StageData="forged",ChallengeName=""},NetDelivery.ReliableOrdered);Pump(()=>hostBinding.Warnings.Count>=2,h2,g2);
Check(hostBinding.Messages.OfType<PlayerUpdate>().Count()==1&&!hostBinding.Messages.OfType<RunStarted>().Any()&&hostBinding.Warnings.Count>=2,"host-only commands and impersonation rejected");
var state=MemoryPackSerializer.Serialize<IGameNetworkMessage>(new LobbyUpdates{Players=new[]{new OmniBonk.Common.Models.Player{ConnectionId=1}}});hostApi.SendToAllClients(state,NetDelivery.ReliableOrdered,"LobbyUpdates");Pump(()=>guestBinding.Messages.OfType<LobbyUpdates>().Any(),h2,g2);
Check(guestBinding.Messages.OfType<LobbyUpdates>().Count()==1,"pre-serialized native state broadcast routed");
var helloLarge=new ProtocolHello{ConnectionId=1,ProtocolVersion=1,ModVersion=new string('x',1600)};hostApi.SendToAllClients(helloLarge,NetDelivery.Unreliable);Pump(()=>guestBinding.Messages.OfType<ProtocolHello>().Count()==2,h2,g2);
Check(guestBinding.Messages.OfType<ProtocolHello>().Last().ModVersion.Length==1600,"oversized encrypted datagram promoted to reliable delivery");
Check(!GameMessageGuard.ClientMaySend(g2.LocalId,new GoldChanged{OwnerId=1})&&!GameMessageGuard.ClientMaySend(g2.LocalId,new PlayerUpdate{ConnectionId=g2.LocalId,Position=new System.Numerics.Vector3(float.NaN,0,0)}),"guest identity and non-finite position rejected");
guestBridge.Dispose();Pump(()=>!hostApi.HasAllPeersConnected(),h2);Check(!hostApi.AreAllPeersReady()&&hostBinding.Disconnected.Contains(g2.LocalId),"disconnect clears native readiness and notifies game binding");
// End-to-end invite, explicit lobby and reconnect on the same port.
var durableKey=DirectSession.CreateInviteSecret();int durablePort=Port();
// The managed test environment restricts non-loopback networking; verify
// private LAN endpoints round trip independently, and simulate both peers on loopback.
string lan="127.0.0.1";
string lanCode=DirectInvite.Encode("192.168.1.50",durablePort,durableKey);
Check(DirectInvite.TryDecode(lanCode,out string lanIp,out int lanPort,out _)&&lanIp=="192.168.1.50"&&lanPort==durablePort,"LAN private IPv4 invite supported");
string code=DirectInvite.Encode(lan,durablePort,durableKey);
Check(DirectInvite.TryDecode(code,out string joinIp,out int joinPort,out string joinKey)&&joinIp==lan&&joinPort==durablePort&&joinKey==durableKey,"invite contains exact endpoint and full 256-bit secret");
Check(DirectInvite.Encode(lan,durablePort,durableKey)==code&&DirectInvite.Encode(lan,durablePort==65535?65534:durablePort+1,durableKey)!=code,"same endpoint and key produce stable reusable invite");
Check(!DirectInvite.TryDecode(code[..^1],out _,out _,out _)&&!DirectInvite.TryDecode("OB2-"+code[4..],out _,out _,out _)&&!DirectInvite.IsAddress("224.0.0.1",out _),"invalid or unsupported invite rejected");
for(int round=0;round<2;round++){
    using var lobbyHost=new DirectSession(true,durableKey,"Owner"){RequireLobbyStart=true,MaxGuests=1};
    using var lobbyGuest=new DirectSession(false,joinKey,"Friend"){RequireLobbyStart=true,MaxGuests=1};
    lobbyHost.StartHost(durablePort,false);lobbyGuest.Join(joinIp,joinPort);
    Pump(()=>lobbyGuest.Connected,lobbyHost,lobbyGuest);
    Check(lobbyGuest.Connected&&!lobbyHost.LobbyStarted&&!lobbyHost.TryStartLobby(),$"round {round+1}: authenticated loopback join cannot start before ready");
    Check(!lobbyGuest.Send(1,new PlayerUpdate{ConnectionId=lobbyGuest.LocalId},DeliveryMethod.Unreliable)
        &&!lobbyHost.Send(lobbyGuest.LocalId,new PlayersStateUpdate(),DeliveryMethod.Unreliable),"game sends blocked until host start");
    using var premature=new DirectGameTransport();
    bool denied=false;try{premature.Attach(lobbyHost,new GameBinding());}catch(InvalidOperationException){denied=true;}
    Check(denied,"native gameplay attachment rejected before host starts");
    Check(lobbyGuest.SetGuestLobbyReady(true),"guest ready sent");Pump(()=>lobbyHost.GuestLobbyReady,lobbyHost,lobbyGuest);
    Check(lobbyHost.GuestLobbyReady,"host received readiness");
    Check(lobbyGuest.SetGuestLobbyReady(false),"guest can unready");Pump(()=>!lobbyHost.GuestLobbyReady,lobbyHost,lobbyGuest);
    Check(!lobbyHost.TryStartLobby(),"unready guest blocks start");
    lobbyGuest.SetGuestLobbyReady(true);Pump(()=>lobbyHost.GuestLobbyReady,lobbyHost,lobbyGuest);
    Check(lobbyHost.TryStartLobby(),"host starts ready lobby");Pump(()=>lobbyGuest.LobbyStarted,lobbyHost,lobbyGuest);
    Check(lobbyGuest.LobbyStarted&&!lobbyHost.AcceptingPlayers&&!lobbyGuest.SetGuestLobbyReady(false),"authenticated start reaches guest and locks lobby");
    using var hb=new DirectGameTransport();using var gb=new DirectGameTransport();
    var hostGame=new GameBinding();var guestGame=new GameBinding();
    hb.Attach(lobbyHost,hostGame);gb.Attach(lobbyGuest,guestGame);
    // Exercise the run barrier separately from lobby Ready. The host ack is
    // carried by the full player stream, not the fast PlayersStateUpdate.
    uint stamp=(uint)round+1;
    hb.SendToAllClients(new ReadinessRoundStarted{SessionId=stamp,RoundId=1},NetDelivery.ReliableOrdered);
    Pump(()=>guestGame.Messages.OfType<ReadinessRoundStarted>().Any(),lobbyHost,lobbyGuest);
    var announced=guestGame.Messages.OfType<ReadinessRoundStarted>().Single();
    Check(announced.SessionId==stamp&&announced.RoundId==1,"native round announcement");
    gb.SendToHost<IGameNetworkMessage>(new ClientReadyStamped{ConnectionId=lobbyGuest.LocalId,SessionId=announced.SessionId,RoundId=announced.RoundId},NetDelivery.ReliableOrdered);
    Pump(()=>hostGame.Messages.OfType<ClientReadyStamped>().Any(),lobbyHost,lobbyGuest);
    var report=hostGame.Messages.OfType<ClientReadyStamped>().Single();
    Check(report.ConnectionId==lobbyGuest.LocalId&&report.SessionId==stamp&&report.RoundId==1,"authenticated stamped client ready reaches host");
    IGameNetworkMessage records=new LobbyUpdates{Players=new[]{
        new OmniBonk.Common.Models.Player{ConnectionId=1,IsReady=true},
        new OmniBonk.Common.Models.Player{ConnectionId=report.ConnectionId,IsReady=true}}};
    hb.SendToAllClients(MemoryPackSerializer.Serialize<IGameNetworkMessage>(records),NetDelivery.Unreliable,"LobbyUpdates(players)");
    Pump(()=>guestGame.Messages.OfType<LobbyUpdates>().Any(),lobbyHost,lobbyGuest);
    Check(guestGame.Messages.OfType<LobbyUpdates>().Single().Players.Single(p=>p.ConnectionId==lobbyGuest.LocalId).IsReady,"full unreliable player record carries host readiness acknowledgement");
    gb.SendToHost<IGameNetworkMessage>(new PlayerUpdate{ConnectionId=lobbyGuest.LocalId,Position=new System.Numerics.Vector3(2,3,4)},NetDelivery.Unreliable);
    Pump(()=>hb.DescribeMovement().Contains("received=1"),lobbyHost,lobbyGuest);
    Check(hb.DescribeMovement().Contains("routed=1")&&gb.DescribeMovement().Contains("sent=1"),"unreliable guest movement reaches host and counters measure actual routed packet");
    hb.SendToAllClients(new PlayersStateUpdate {States=new[]{new PlayerState{ConnectionId=1}}},NetDelivery.Unreliable);
    Pump(()=>gb.DescribeMovement().Contains("received=1"),lobbyHost,lobbyGuest);
    Check(gb.DescribeMovement().Contains("routed=1")&&hb.DescribeMovement().Contains("sent=1"),"unreliable host player stream reaches guest");

}
Console.WriteLine($"{checks} checks passed; desktop network and service-boundary fixture, not Android gameplay.");

sealed class GameBinding:IDirectGameBindings
{
    public MatchInfo? Match;public uint LocalId;public SelectedCharacter? Selected;public List<IGameNetworkMessage> Messages=new();public List<string> Warnings=new();public List<uint> Disconnected=new();
    public void InitializeMatch(MatchInfo m,uint id,bool host){Match=m;LocalId=id;}
    public bool ApplyGuestCharacter(SelectedCharacter c){Selected=c;return true;}
    public bool Route(IGameNetworkMessage m,bool host){if(Match==null)throw new Exception("route before init");Messages.Add(m);return true;}
    public void GuestSelectionChanged(){}
    public void PeerDisconnected(uint id)=>Disconnected.Add(id);
    public void Warning(string reason)=>Warnings.Add(reason);
}
