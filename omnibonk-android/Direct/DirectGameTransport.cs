using System;
using System.Collections.Generic;
using System.Linq;
using LiteNetLib;
using MemoryPack;
using OmniBonk.Common;
using OmniBonk.Common.Messages;
using OmniBonk.Common.Messages.GameNetworkMessages;
using OmniBonk.Services;

namespace OmniBonk.Direct;

/// <summary>Boundary to OmniBonk's original game services. An Android game build
/// implements this against IPlayerManagerService, INetMessageRouter and the
/// native lobby lifecycle; fake Unity objects are not part of this library.</summary>
public interface IDirectGameBindings
{
    void InitializeMatch(MatchInfo match,uint localId,bool isHost);
    bool ApplyGuestCharacter(SelectedCharacter character);
    bool Route(IGameNetworkMessage message,bool isHost);
    void GuestSelectionChanged();
    void PeerDisconnected(uint connectionId);
    void Warning(string reason);
}

/// <summary>Implements the actual upstream INetTransport contract over exactly
/// one authenticated DirectSession. Both Android peers must use this transport.</summary>
public sealed class DirectGameTransport : INetTransport, IDisposable
{
    private DirectSession? session;
    private IDirectGameBindings? bindings;
    private readonly HashSet<uint> chosenCharacters=new();
    public uint LocalId=>session?.LocalId??0;
    public bool Attached=>session!=null;
    public void Attach(DirectSession direct, IDirectGameBindings game)
    {
        if(session!=null)throw new InvalidOperationException("Already attached");
        if(direct==null||game==null||!direct.Connected||direct.ConnectedPeers.Count!=1)throw new InvalidOperationException("Two authenticated Android players required");
        var match=direct.GetMatchInfo();var roster=match.Peers.ToArray();
        if(roster.Length!=2||roster.Select(p=>p.ConnectionId).Distinct().Count()!=2||roster.Count(p=>p.IsHost==true&&p.ConnectionId==1)!=1||!roster.Any(p=>p.ConnectionId==direct.LocalId))throw new InvalidOperationException("Invalid direct roster");
        session=direct;bindings=game;direct.AcceptingPlayers=false;
        try{
            game.InitializeMatch(match,direct.LocalId,direct.IsHost);
            direct.Received+=Receive;direct.PeerLeft+=OnPeerLeft;direct.Failure+=OnWarning;
            direct.DrainBufferedMessages();
        }catch{Detach(false);throw;}
    }
    private void OnWarning(string reason)=>bindings?.Warning(reason);
    private void OnPeerLeft(uint id){chosenCharacters.Remove(id);bindings?.PeerDisconnected(id);}
    private void Receive(uint sender,IGameNetworkMessage message)
    {
        var s=session;var game=bindings;if(s==null||game==null||!s.ConnectedPeers.Contains(sender))return;
        // Clients receive gameplay only from their authenticated host, never from another direct peer.
        if(!s.IsHost){if(sender==1&&!game.Route(message,false))OnWarning("Unknown host game message");return;}
        if(!GameMessageGuard.ClientMaySend(sender,message)){OnWarning("Rejected unexpected or mismatched guest message: "+message.GetType().Name);return;}
        if(message is Introduced)return; // Authenticated welcome already populated identity; never reassign from payload.
        if(message is SelectedCharacter selected){
            // Mirror the original UDP/Steam transport's special host-side handling.
            if(!game.ApplyGuestCharacter(selected))return;
            chosenCharacters.Add(sender);SendToAllClientsExcept(sender,selected);game.GuestSelectionChanged();return;
        }
        if(!game.Route(message,true))OnWarning("Unknown guest game message");
    }
    public void Poll()=>session?.Poll();
    public bool DisconnectPeer(uint id)=>session?.DisconnectPeer(id)==true;
    public bool LockHostLobby(){if(IsHost()!=true||!HasAllPeersConnected())return false;session!.AcceptingPlayers=false;return true;}
    public void SendToAllClients<T>(T data,NetDelivery delivery) where T:IGameNetworkMessage
        =>SendToAllClients(MemoryPackSerializer.Serialize<IGameNetworkMessage>(data),delivery,typeof(T).Name);
    public void SendToAllClients(byte[] data,NetDelivery delivery,string? messageTypeName=null)
    {
        if(IsHost()!=true){OnWarning("Only host may broadcast");return;}
        foreach(var id in session!.ConnectedPeers)SendRaw(id,data,delivery,messageTypeName??"snapshot");
    }
    public void SendToHost<T>(T data,NetDelivery? delivery=null) where T:IGameNetworkMessage
    {
        if(IsHost()!=false){OnWarning("Only a guest may send to host");return;}
        var packet=MemoryPackSerializer.Serialize<IGameNetworkMessage>(data);
        // Match original UDP client's 1000-byte promotion rule for sizable state messages.
        SendRaw(1,packet,packet.Length>=1000?NetDelivery.ReliableOrdered:delivery??NetDelivery.ReliableSequenced,typeof(T).Name);
    }
    public void SendToClient<T>(uint connectionId,T data)where T:IGameNetworkMessage
    {
        if(IsHost()!=true){OnWarning("Only host may send directly to guest");return;}
        SendRaw(connectionId,MemoryPackSerializer.Serialize<IGameNetworkMessage>(data),NetDelivery.ReliableOrdered,typeof(T).Name);
    }
    public void SendToAllClientsExcept<T>(uint excludedConnectionId,T data)where T:IGameNetworkMessage
    {
        if(IsHost()!=true){OnWarning("Only host may relay");return;}
        var packet=MemoryPackSerializer.Serialize<IGameNetworkMessage>(data);
        foreach(var id in session!.ConnectedPeers)if(id!=excludedConnectionId)SendRaw(id,packet,NetDelivery.ReliableOrdered,typeof(T).Name);
    }
    private void SendRaw(uint id,byte[] payload,NetDelivery delivery,string messageType)
    {
        var method=delivery switch{NetDelivery.Unreliable=>DeliveryMethod.Unreliable,NetDelivery.ReliableUnordered=>DeliveryMethod.ReliableUnordered,NetDelivery.ReliableSequenced=>DeliveryMethod.ReliableSequenced,_=>DeliveryMethod.ReliableOrdered};
        if(session?.SendSerialized(id,payload,method)!=true)OnWarning("Direct send failed for "+messageType);
    }
    public int GetLatency(uint connectionId)=>session?.GetLatency(connectionId)??-1;
    public string DescribeLink(uint connectionId)=>GetLatency(connectionId)<0?"Direct UDP disconnected":"Direct UDP "+GetLatency(connectionId)+" ms";
    public bool? IsHost()=>session?.IsHost;
    public bool AreAllPeersReady()=>IsHost()==true&&HasAllPeersConnected()&&session!.ConnectedPeers.All(chosenCharacters.Contains);
    public int GetCurrentReadyPeersCount()=>IsHost()==true?session!.ConnectedPeers.Count(chosenCharacters.Contains):0;
    public bool IsHandlingConnection()=>session!=null&&!HasAllPeersConnected();
    public bool HasAllPeersConnected()=>session?.Connected==true&&session.ConnectedPeers.Count==1;
    public void Dispose()=>Detach(true);
    private void Detach(bool dispose)
    {
        var previous=session;session=null;bindings=null;chosenCharacters.Clear();
        if(previous==null)return;previous.Received-=Receive;previous.PeerLeft-=OnPeerLeft;previous.Failure-=OnWarning;
        if(dispose)previous.Dispose();
    }
}

/// <summary>Validate the transport sender against the actual upstream host router's
/// accepted message types and explicit sender fields. Attribution is not always
/// a sender ID. Game-level sanity/authority validation remains mandatory.</summary>
public static class GameMessageGuard
{
    private static bool Finite(float value)=>!float.IsNaN(value)&&!float.IsInfinity(value);
    public static bool ClientMaySend(uint id,IGameNetworkMessage m)
    {
        if(id<=1||m==null)return false;
        return m switch
        {
            Introduced x=>x.ConnectionId==id&&!x.IsHost,
            SelectedCharacter x=>x.ConnectionId==id,
            LobbyReadyChanged x=>x.ConnectionId==id,
            ProtocolHello x=>x.ConnectionId==id&&x.ProtocolVersion==Protocol.Version,
            ClientReadyStamped x=>x.ConnectionId==id,
            ClientInGameReady x=>x.ConnectionId==id,
            PlayerUpdate x=>x.ConnectionId==id&&Finite(x.Position.X)&&Finite(x.Position.Y)&&Finite(x.Position.Z),
            AbstractSpawnedProjectile x=>x.OwnerId==id,
            ProjectileDone x=>x.SenderConnectionId==id,
            PickupApplied x=>x.OwnerId==id,
            PickupFollowingPlayer x=>x.PlayerId==id,
            ChestOpened x=>x.OwnerId==id,
            WeaponAdded x=>x.OwnerId==id,
            PlayerStatsChanged x=>x.OwnerId==id&&x.Stats!=null&&x.Stats.Values.All(Finite),
            InteractableUsed x=>x.OwnerId==id,
            StartingChargingShrine x=>x.PlayerChargingId==id,
            StoppingChargingShrine x=>x.PlayerChargingId==id,
            EnemyExploder x=>x.SenderId==id,
            StartingChargingPylon x=>x.PlayerChargingId==id,
            StoppingChargingPylon x=>x.PlayerChargingId==id,
            FinalBossOrbDestroyed x=>x.SenderId==id,
            PlayerDied x=>x.PlayerId==id,
            TomeAdded x=>x.OwnerId==id,
            WantToStartFollowingPickup x=>x.OwnerId==id,
            ItemAdded x=>x.OwnerId==id,
            ItemRemoved x=>x.OwnerId==id,
            WeaponToggled x=>x.OwnerId==id,
            StartingChargingLamp x=>x.PlayerChargingId==id,
            StoppingChargingLamp x=>x.PlayerChargingId==id,
            TimerStarted x=>x.SenderId==id,
            HatChanged x=>x.OwnerId==id,
            AddXp x=>x.OwnerId==id&&Finite(x.LeftOverXp),
            EncounterClosedStamped x=>x.OwnerId==id,
            EncounterClosed x=>x.OwnerId==id,
            GoldChanged x=>x.OwnerId==id,
            ItemVisualEffects x=>x.SenderId==id&&x.Entries!=null&&x.Sources!=null,
            // These payloads use kill/damage/visual ownership or shared object identity, not a sender field.
            EnemyDied x=>Finite(x.DamageProcCoefficient),
            EnemyDamaged x=>Finite(x.Damage)&&Finite(x.DamageProcCoefficient)&&Finite(x.DamageKnockback),
            ItemProjectilesSpawned x=>x.Spawns!=null,
            InteractableCharacterFightEnemySpawned=>true,
            ChargeShrineCompleted=>true,
            _=>false
        };
    }
}
