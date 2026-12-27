using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using LiteNetLib;
using LiteNetLib.Utils;
using MemoryPack;
using OmniBonk.Common;
using OmniBonk.Common.Messages;
using OmniBonk.Common.Messages.GameNetworkMessages;

namespace OmniBonk.Direct;

/// <summary>Source-port foundation: direct private IPv4 game transport, no matchmaker.
/// Call all public methods, including Poll, from the same Unity main thread.
/// Not the gameplay adapter. Peers must use this transport on both devices.</summary>
public sealed class DirectSession : IDisposable
{
    public const int DefaultPort=27015;
    const int MaxPlayers=6;
    const int MaxWireBytes=33000;
    const int MaxHandshakePeers=5;
    const byte ControlChannel=0, GameChannel=1;
    const byte Welcome=1, Ack=2, Ready=3, Game=4, LobbyReady=5, LobbyStart=6, LobbyOptions=7;
    readonly EventBasedNetListener listener = new();
    readonly NetManager manager;
    readonly Dictionary<int,Link> links=new();
    readonly Dictionary<IPEndPoint,(byte[] Nonce,DateTime Deadline,byte[] Key)> pending=new();
    readonly byte[] secret;
    byte[]? lanSecret;
    IPAddress? lanGuest;
    public void AuthorizeLanGuest(IPAddress address,string roomSecret)
    {
        if(!host||closed||LobbyStarted||!AcceptingPlayers)throw new InvalidOperationException();
        var key=Convert.FromBase64String(roomSecret);
        if(key.Length!=32||address.AddressFamily!=System.Net.Sockets.AddressFamily.InterNetwork)throw new ArgumentException();
        lanGuest=address;lanSecret=key;
    }
    IReadOnlyList<uint> readyPeers=Array.Empty<uint>();
    readonly List<IPEndPoint> expiredRequests=new();
    readonly List<Link> expiredLinks=new();
    DateTime nextExpirySweep;
    readonly Queue<(uint Sender,IGameNetworkMessage Message,int Bytes)> earlyMessages=new();
    int earlyMessageBytes;
    const int EarlyMessageLimit=64,EarlyMessageBytesLimit=256*1024;
    readonly bool host;
    readonly string name;
    byte[]? clientNonce;
    NetPeer? expectedHost;
    uint nextId=2;
    bool closed;
    public bool IsHost=>host;
    public uint LocalId{get;private set;}
    public uint Seed{get;private set;}
    public bool SharedExperience{get;private set;}
    public string PlayerName=>name;
    public string HostName{get;private set;}="";
    public MatchInfo GetMatchInfo()=>new MatchInfo { Seed=Seed, EnabledSharedExperience=SharedExperience, Peers=host ? new[]{new PeerInfo{ConnectionId=1,IsHost=true,HostConnectionId=1,Name=name}}.Concat(links.Values.Where(l=>l.Ready).Select(l=>new PeerInfo{ConnectionId=l.Id,IsHost=false,HostConnectionId=1,Name=l.Name})).ToArray() : new[]{new PeerInfo{ConnectionId=1,IsHost=true,HostConnectionId=1,Name=HostName},new PeerInfo{ConnectionId=LocalId,IsHost=false,HostConnectionId=1,Name=name}} };
    public bool Connected{get;private set;}
    public bool AcceptingPlayers{get;set;}=true;
    // Explicit player readiness is separate from the authenticated handshake.
    public bool RequireLobbyStart{get;set;}
    public bool GuestLobbyReady{get;private set;}
    public bool HostLobbyReady{get;private set;}
    public byte LobbyOptionFlags{get;private set;}
    public bool SetHostLobbyOptions(byte flags)
    {
        if(!host||!RequireLobbyStart||LobbyStarted||flags>63)return false;
        LobbyOptionFlags=flags;
        foreach(var id in ConnectedPeers){var link=FindReadyLink(id);if(link!=null)SendControl(link,LobbyOptions,new[]{flags});}
        return true;
    }
    public bool SetHostLobbyReady(bool ready)
    {
        if(!host||!RequireLobbyStart||LobbyStarted)return false;
        HostLobbyReady=ready;foreach(var id in ConnectedPeers){var link=FindReadyLink(id);if(link!=null)SendControl(link,LobbyReady,new[]{ready?(byte)1:(byte)0});}
        return true;
    }
    public bool LobbyStarted{get;private set;}
    public bool SetGuestLobbyReady(bool ready)
    {
        if(host||!RequireLobbyStart||!Connected||LobbyStarted)return false;
        var link=FindReadyLink(1);if(link==null)return false;
        SendControl(link,LobbyReady,new[]{ready?(byte)1:(byte)0});GuestLobbyReady=ready;return true;
    }
    public bool TryStartLobby(bool? sharedExperience=null)
    {
        if(!host||!RequireLobbyStart||LobbyStarted||!GuestLobbyReady||ConnectedPeers.Count!=1)return false;
        var link=FindReadyLink(ConnectedPeers[0]);if(link==null)return false;
        if(sharedExperience.HasValue)SharedExperience=sharedExperience.Value;
        AcceptingPlayers=false;LobbyStarted=true;SendControl(link,LobbyStart,new[]{SharedExperience?(byte)1:(byte)0});return true;
    }
    public IPAddress? ApprovedLanGuest{get;set;}
    public int MaxGuests{get;set;}=MaxHandshakePeers;
    public int LocalPort=>manager.LocalPort;
    public IReadOnlyList<uint> ConnectedPeers=>readyPeers;
    private void RefreshReadyPeers()=>readyPeers=Array.AsReadOnly(links.Values.Where(l=>l.Ready).Select(l=>l.Id).ToArray());
    private Link? FindReadyLink(uint id){foreach(var link in links.Values)if(link.Ready&&link.Id==id)return link;return null;}
    public event Action<uint,IGameNetworkMessage>? Received;
    public event Action<uint>? PeerJoined;
    public event Action<uint>? PeerLeft;
    public event Action? SessionReady;
    public event Action<string>? Failure;
    // Handshake-only diagnostics; bounded even if an internet-facing port is probed.
    // Never log endpoints, invitation secrets, names, proof bytes or gameplay packets.
    public event Action<string>? Diagnostic;
    private int diagnosticCount;
    private void Trace(string stage){if(diagnosticCount++<24)Diagnostic?.Invoke(stage);}
    public DirectSession(bool host,string inviteSecret,string playerName)
    {
        this.host=host; name=ValidateName(playerName); secret=Convert.FromBase64String(inviteSecret);
        if(secret.Length!=32)throw new ArgumentException("Use a generated 32-byte invite secret.");
        manager=new NetManager(listener){IPv6Enabled=false,NatPunchEnabled=false,UnconnectedMessagesEnabled=false,UpdateTime=5,DisconnectTimeout=15000,EnableStatistics=true,ChannelsCount=2,UseNativeSockets=false};
        listener.ConnectionRequestEvent+=OnRequest; listener.PeerConnectedEvent+=OnConnected;
        listener.NetworkReceiveEvent+=OnReceive;
        listener.PeerDisconnectedEvent+=(peer,info)=>{Trace("UDP peer disconnected: "+info.Reason);OnDisconnected(peer);};
    }
    public static string CreateInviteSecret()=>Convert.ToBase64String(RandomBytes(32));
    static byte[] RandomBytes(int count){var bytes=new byte[count];using var rng=RandomNumberGenerator.Create();rng.GetBytes(bytes);return bytes;}
    static string ValidateName(string name){name=(name??"").Trim();if(name.Length==0||Encoding.UTF8.GetByteCount(name)>64)throw new ArgumentException("Player name must be 1–64 UTF-8 bytes.");return name;}
    public void StartHost(int port=DefaultPort,bool sharedExperience=true)
    {
        if(!host||closed||manager.IsRunning)throw new InvalidOperationException();
        if(port<1||port>65535)throw new ArgumentOutOfRangeException(nameof(port));
        if(!manager.Start(port))throw new InvalidOperationException("UDP port unavailable");
        LocalId=1; HostName=name;SharedExperience=sharedExperience; Seed=BitConverter.ToUInt32(RandomBytes(4),0)&0x7fffffffu;Connected=true;Trace("Host UDP listener started");SessionReady?.Invoke();
    }
    public void Join(string ip,int port=DefaultPort)
    {
        if(host||closed||manager.IsRunning)throw new InvalidOperationException();
        if(!IPAddress.TryParse(ip,out var address)||address.AddressFamily!=System.Net.Sockets.AddressFamily.InterNetwork||address.Equals(IPAddress.Any)||address.Equals(IPAddress.Broadcast))throw new ArgumentException("Enter host IPv4.");
        if(port<1||port>65535)throw new ArgumentOutOfRangeException(nameof(port));
        if(!manager.Start())throw new InvalidOperationException("Could not start UDP");
        clientNonce=RandomBytes(32);var proof=JoinProof(clientNonce);var writer=new NetDataWriter();writer.Put(clientNonce);writer.Put(proof);expectedHost=manager.Connect(new IPEndPoint(address,port),writer);Trace("Guest direct UDP connect requested");
    }
    byte[] JoinProof(byte[] nonce,byte[]? key=null)
    {
        using var hmac=new HMACSHA256(key??secret);return hmac.ComputeHash(Concat(Encoding.ASCII.GetBytes("OpenBonk direct join v1/"+Protocol.Version),nonce));
    }
    byte[] HostProof(byte[] c,byte[] h,byte[]? key=null)
    {
        using var hmac=new HMACSHA256(key??secret);return hmac.ComputeHash(Concat(Encoding.ASCII.GetBytes("OpenBonk direct host v1"),c,h));
    }
    static byte[] Concat(params byte[][] arrays){int len=arrays.Sum(a=>a.Length),offset=0;byte[] result=new byte[len];foreach(var a in arrays){Buffer.BlockCopy(a,0,result,offset,a.Length);offset+=a.Length;}return result;}
    void OnRequest(ConnectionRequest req)
    {
        if(!host||(ApprovedLanGuest!=null&&!ApprovedLanGuest.Equals(req.RemoteEndPoint.Address))||!AcceptingPlayers||links.Count+pending.Count>=Math.Min(MaxHandshakePeers,Math.Max(1,MaxGuests))||req.Data.AvailableBytes!=64){Trace("Connection request rejected: lobby unavailable or malformed handshake");req.Reject();return;}
        byte[] data=req.Data.GetRemainingBytes();byte[] n=data.Take(32).ToArray();
        byte[] key=secret;
        if(!PacketCipher.FixedEquals(JoinProof(n),data,32))
        {
            // LAN pairing and WAN invite credentials are independent. A LAN
            // guest cannot use the ephemeral key from a different address.
            if(lanSecret==null||!req.RemoteEndPoint.Address.Equals(lanGuest)||!PacketCipher.FixedEquals(JoinProof(n,lanSecret),data,32)){Trace("Connection request rejected: invite proof mismatch");req.Reject();return;}
            key=lanSecret;
        }
        pending[req.RemoteEndPoint]=(n,DateTime.UtcNow.AddSeconds(12),key);Trace("Authenticated incoming connection request");req.Accept();
    }
    void OnConnected(NetPeer peer)
    {
        if(!host){if(peer!=expectedHost)peer.Disconnect();else Trace("Guest UDP handshake connected; awaiting host proof");return;}
        var endpoint=new IPEndPoint(peer.Address,peer.Port);
        if(!pending.TryGetValue(endpoint,out var pendingPeer)){Trace("Host peer missing pending authorization");peer.Disconnect();return;} pending.Remove(endpoint);
        var nonce=pendingPeer.Nonce;
        if(!AcceptingPlayers||links.Count>=Math.Min(MaxHandshakePeers,Math.Max(1,MaxGuests))||nextId==uint.MaxValue){peer.Disconnect();return;}
        var serverNonce=RandomBytes(32);var link=new Link(peer,nextId++,pendingPeer.Key,nonce,serverNonce,true);links.Add(peer.Id,link);
        // Clear nonce and keyed proof, authenticated by the client before creating the link.
        peer.Send(Concat(serverNonce,HostProof(nonce,serverNonce,pendingPeer.Key)),ControlChannel,DeliveryMethod.ReliableOrdered);Trace("Host proof sent");
        var match=new MatchInfo{Seed=Seed,EnabledSharedExperience=SharedExperience,Peers=new[]{new PeerInfo{ConnectionId=link.Id,IsHost=false,HostConnectionId=1,Name=""},new PeerInfo{ConnectionId=1,IsHost=true,HostConnectionId=1,Name=name}}};
        SendControl(link,Welcome,MemoryPackSerializer.Serialize(match));
    }
    void OnReceive(NetPeer peer,NetPacketReader reader,byte channel,DeliveryMethod delivery)
    {
        try {
            if(reader.AvailableBytes>MaxWireBytes)return;
            var bytes=reader.GetRemainingBytes();
            if(!host && !links.ContainsKey(peer.Id)){
                if(peer!=expectedHost||channel!=ControlChannel||delivery!=DeliveryMethod.ReliableOrdered||clientNonce==null||bytes.Length!=64){Trace("Guest rejected unexpected pre-auth packet");return;}
                var hn=bytes.Take(32).ToArray();if(!PacketCipher.FixedEquals(HostProof(clientNonce,hn),bytes,32)){Trace("Guest rejected host proof");return;}
                links.Add(peer.Id,new Link(peer,1,secret,clientNonce,hn,false));Trace("Guest verified host proof");return;
            }
            // LiteNetLib 1.3.5's bare Unreliable packet header does not carry
            // channelNumber. On receive it reports 0 even when Send used channel 1.
            // All unreliable traffic in this protocol is GAME traffic; control
            // always uses ReliableOrdered. Authenticate the SAME logical lane the
            // sender sealed, not the library's implicit channel 0.
            if(delivery==DeliveryMethod.Unreliable)
            {
                if(channel!=ControlChannel&&channel!=GameChannel)return;
                channel=GameChannel;
            }
            if(!links.TryGetValue(peer.Id,out var link)||channel>GameChannel)return;
            if(!link.Incoming.TryOpen(Lane(channel,delivery),bytes,out var plain)||plain==null||plain.Length==0)return;
            var payload=plain.AsSpan(1).ToArray();
            if(channel==ControlChannel && delivery==DeliveryMethod.ReliableOrdered){HandleControl(link,plain[0],payload);return;}
            if(channel!=GameChannel||plain[0]!=Game||!link.Ready)return;
            // Guests cannot legitimately send gameplay before the host starts.
            // In the other direction gameplay can overtake Start on a different lane.
            if(host&&RequireLobbyStart&&!LobbyStarted)return;
            var msg=MemoryPackSerializer.Deserialize<IGameNetworkMessage>(payload);
            if(msg!=null){
                if(Received!=null)Received.Invoke(link.Id,msg);
                else if(earlyMessages.Count<EarlyMessageLimit&&earlyMessageBytes+payload.Length<=EarlyMessageBytesLimit){earlyMessages.Enqueue((link.Id,msg,payload.Length));earlyMessageBytes+=payload.Length;}
                else {peer.Disconnect();Failure?.Invoke("Initial game messages exceeded the bounded queue");}
            }
        } catch(Exception ex){Trace("Packet processing failed: "+ex.GetType().Name);Failure?.Invoke("Packet rejected: "+ex.GetType().Name);}
        finally {reader.Recycle();}
    }
    void HandleControl(Link link,byte type,byte[] payload)
    {
        if(!host&&type==Welcome&&!link.Ready&&LocalId==0){
            var match=MemoryPackSerializer.Deserialize<MatchInfo>(payload);if(match==null)return;
            var roster=match.Peers.ToArray();if(roster.Length!=2||roster.Count(p=>p.IsHost==true&&p.ConnectionId==1)!=1)return;
            var local=roster.Single(p=>p.IsHost==false);if(local.ConnectionId<2)return;
            LocalId=local.ConnectionId;Seed=match.Seed;SharedExperience=match.EnabledSharedExperience;HostName=ValidateName(roster.Single(p=>p.IsHost==true).Name);
            SendControl(link,Ack,Encoding.UTF8.GetBytes(name));Trace("Guest accepted welcome and sent acknowledgement");return;
        }
        if(host&&type==Ack&&!link.Ready){
            link.Name=ValidateName(new UTF8Encoding(false,true).GetString(payload));link.Ready=true;RefreshReadyPeers();
            SendControl(link,Ready,Array.Empty<byte>());if(RequireLobbyStart){SendControl(link,LobbyReady,new[]{HostLobbyReady?(byte)1:(byte)0});SendControl(link,LobbyOptions,new[]{LobbyOptionFlags});}Trace("Host received guest acknowledgement; peer ready for lobby");PeerJoined?.Invoke(link.Id);return;
        }
        if(!host&&type==Ready&&LocalId>=2&&!link.Ready&&payload.Length==0){link.Ready=true;RefreshReadyPeers();Connected=true;Trace("Guest received authenticated lobby ready");PeerJoined?.Invoke(1);SessionReady?.Invoke();return;}
        if(!RequireLobbyStart||!link.Ready||LobbyStarted)return;
        if(!host&&link.Id==1&&type==LobbyOptions&&payload.Length==1&&payload[0]<=63){LobbyOptionFlags=payload[0];return;}
        if(type==LobbyReady&&payload.Length==1&&payload[0]<=1){if(host)GuestLobbyReady=payload[0]==1;else if(link.Id==1)HostLobbyReady=payload[0]==1;return;}
        // Host's accepted start is authoritative even if a guest unready click raced it.
        if(!host&&link.Id==1&&type==LobbyStart&&(payload.Length==0||payload.Length==1&&payload[0]<=1)){if(payload.Length==1)SharedExperience=payload[0]==1;LobbyStarted=true;AcceptingPlayers=false;}
    }
    void OnDisconnected(NetPeer peer)
    {
        pending.Remove(new IPEndPoint(peer.Address,peer.Port));
        if(links.TryGetValue(peer.Id,out var link)){links.Remove(peer.Id);RefreshReadyPeers();GuestLobbyReady=false;if(link.Ready)PeerLeft?.Invoke(link.Id);link.Dispose();}
        if(!host){Connected=false;Failure?.Invoke("Disconnected from host");}
    }
    static byte Lane(byte channel,DeliveryMethod d)=>(byte)(channel*8+(int)d);
    void SendControl(Link link,byte type,byte[] payload)=>link.Peer.Send(link.Outgoing.Seal(Lane(ControlChannel,DeliveryMethod.ReliableOrdered),Concat(new[]{type},payload)),ControlChannel,DeliveryMethod.ReliableOrdered);
    public bool Send(uint id,IGameNetworkMessage message,DeliveryMethod delivery=DeliveryMethod.ReliableOrdered)
        =>SendSerialized(id,MemoryPackSerializer.Serialize<IGameNetworkMessage>(message),delivery);
    // Same serialized OmniBonk payload, no decode/re-encode for broadcast snapshots.
    public bool SendSerialized(uint id,byte[] payload,DeliveryMethod delivery=DeliveryMethod.ReliableOrdered)
    {
        if(closed||!Connected||(RequireLobbyStart&&!LobbyStarted)||payload==null||payload.Length==0||payload.Length>=32768)return false;
        var link=FindReadyLink(id);if(link==null)return false;
        // Include authenticated framing overhead before choosing the delivery lane.
        int frameSize=57+((payload.Length+1)/16+1)*16;
        if((delivery==DeliveryMethod.Unreliable||delivery==DeliveryMethod.Sequenced||delivery==DeliveryMethod.ReliableSequenced)&&frameSize>link.Peer.GetMaxSinglePacketSize(delivery))delivery=DeliveryMethod.ReliableOrdered;
        var frame=link.Outgoing.Seal(Lane(GameChannel,delivery),Concat(new[]{Game},payload));
        link.Peer.Send(frame,GameChannel,delivery);return true;
    }
    public int GetLatency(uint id)=>FindReadyLink(id)?.Peer.Ping??-1;
    public bool DisconnectPeer(uint id){var link=FindReadyLink(id);if(link==null)return false;link.Peer.Disconnect();return true;}
    // Called after the real game adapter has registered its callbacks and player IDs.
    public void DrainBufferedMessages()
    {
        if(Received==null)return;
        while(earlyMessages.Count>0&&!closed){var entry=earlyMessages.Dequeue();earlyMessageBytes-=entry.Bytes;if(ConnectedPeers.Contains(entry.Sender))Received?.Invoke(entry.Sender,entry.Message);}
    }
    public void Broadcast(IGameNetworkMessage message,DeliveryMethod delivery=DeliveryMethod.ReliableOrdered)
    {if(!host)throw new InvalidOperationException("Only the host broadcasts");foreach(var id in ConnectedPeers)Send(id,message,delivery);}
    public void Poll(){
        if(closed)return;manager.PollEvents();
        var now=DateTime.UtcNow;if(now<nextExpirySweep)return;nextExpirySweep=now.AddSeconds(1);
        expiredRequests.Clear();foreach(var entry in pending)if(entry.Value.Deadline<now)expiredRequests.Add(entry.Key);
        foreach(var endpoint in expiredRequests)pending.Remove(endpoint);
        expiredLinks.Clear();foreach(var link in links.Values)if(!link.Ready&&link.Deadline<now)expiredLinks.Add(link);
        foreach(var link in expiredLinks)link.Peer.Disconnect();
    }
    public void Dispose(){if(closed)return;closed=true;Connected=false;manager.Stop();foreach(var link in links.Values)link.Dispose();links.Clear();readyPeers=Array.Empty<uint>();pending.Clear();earlyMessages.Clear();earlyMessageBytes=0;Array.Clear(secret,0,secret.Length);if(lanSecret!=null)Array.Clear(lanSecret,0,lanSecret.Length);lanSecret=null;lanGuest=null;}
    sealed class Link:IDisposable
    {
        public NetPeer Peer{get;}public uint Id{get;}public DateTime Deadline{get;}=DateTime.UtcNow.AddSeconds(12);public bool Ready;public string Name="";public PacketCipher Incoming{get;}public PacketCipher Outgoing{get;}
        public Link(NetPeer peer,uint id,byte[] secret,byte[] c,byte[] h,bool localHost){Peer=peer;Id=id;Outgoing=new PacketCipher(secret,c,h,localHost);Incoming=new PacketCipher(secret,c,h,!localHost);}
        public void Dispose(){Incoming.Dispose();Outgoing.Dispose();}
    }
}

