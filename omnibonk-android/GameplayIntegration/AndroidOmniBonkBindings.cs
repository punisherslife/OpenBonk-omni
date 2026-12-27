// Integration source to compile together with the ported original OmniBonk
// gameplay services and the reconstructed OpenBonk Assembly-CSharp. It replaces
// both original desktop matchmaking services, rather than running a second stack.
#if (UNITY_ANDROID && !UNITY_EDITOR) || OMNIBONK_COMPILE_DIAGNOSTICS
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using BepInEx.Logging;
using Microsoft.Extensions.DependencyInjection;
using OmniBonk.Common.Messages;
using OmniBonk.Common.Models;
using OmniBonk.Configuration;
using OmniBonk.Direct;
using OmniBonk.Scripts;
using OmniBonk.Services;
using UnityEngine;
using Assets.Scripts.Managers;

namespace OmniBonk.Android
{
    internal sealed class AndroidUdpService : IUdpClientService, IDirectGameBindings
    {
        private readonly IPlayerManagerService players;
        private readonly ManualLogSource log;
        private readonly DirectGameTransport direct = new DirectGameTransport();
        private int generation;
        private bool completedRun;
        public AndroidUdpService(IPlayerManagerService players,ManualLogSource logger)
        {
            this.players=players;log=logger;
            EventManager.SubscribeGameOverEvents(_=>{if(direct.Attached){completedRun=true;ReportMovement();}});
        }
        public bool Active=>direct.Attached;
        internal bool EnterVerifiedLobby(DirectSession session)
        {
            var menu=UnityEngine.Object.FindObjectOfType<MainMenu>(true);
            if(menu==null||!menu.gameObject.activeInHierarchy||direct.Attached||Plugin.Instance?.NetworkHandler==null)return false;
            if(!session.CanEnterLobby)return false;
            try
            {
                ++generation;completedRun=false;AndroidMovementDiagnostics.Reset();
                Plugin.Instance.SetMainMenu(menu);
                direct.Attach(session,this);
                // The native gameplay service's lifecycle determines when SafeMenu
                // activates, never merely the TCP/UDP connection or main menu.
                var sync=Plugin.Services.GetRequiredService<ISynchronizationService>();
                OmniSafeTouchPolicy.IsOmniBonkRun=()=>direct.Attached && sync.HasNetplaySessionStarted();
                menu.GoToCharacterSelection(); // original desktop lobby also uses this entry point
                return true;
            }
            catch(Exception ex)
            {
                log.LogError("Android lobby initialization failed: "+ex);
                Plugin.Instance.NetworkHandler.ResetNetworking();
                throw;
            }
        }
        public void InitializeMatch(MatchInfo match,uint localId,bool isHost)
        {
            players.ClearLobbyPlayers();
            foreach(var p in match.Peers)
                if(!players.AddPlayer(p.ConnectionId,p.IsHost==true,p.ConnectionId==localId,p.Name))throw new InvalidOperationException("Player registration failed");
            players.SetSeed(checked((int)match.Seed));
            Plugin.Instance.Mode=new NetworkMode{Mode=NetworkModeType.Friendlies,Role=isHost?Role.Host:Role.Client,EnabledSharedExperience=match.EnabledSharedExperience};
            // Same native network loop as the matchmaker path, but DI resolves this
            // service and the no-server start/lock service instead of desktop sockets.
            Plugin.Instance.NetworkHandler.OnMatchFound(true);
        }
        public bool ApplyGuestCharacter(SelectedCharacter character)
        {
            var player=players.GetPlayer(character.ConnectionId);if(player==null)return false;
            // Reject invalid enum values before a prefab lookup. Native skin validation
            // also has to be retained in the final character selection port.
            if(!Enum.IsDefined(typeof(ECharacter),(ECharacter)character.Character))return false;
            player.Character=character.Character;player.Skin=character.Skin;players.UpdatePlayer(player);return true;
        }
        public bool Route(IGameNetworkMessage message,bool isHost)=>Plugin.Services.GetRequiredService<INetMessageRouter>().Route(message,isHost);
        public void GuestSelectionChanged()
        {
            if(!AreAllPeersReady()||!players.HasSelectedCharacter()||!Plugin.Instance.IS_HOST_READY)return;
            var map=WindowManager.activeWindow?.GetComponentInChildren<MapSelectionUi>();
            if(map!=null&&map.runConfig!=null)MapController.StartNewMap(map.runConfig);
        }
        public void PeerDisconnected(uint connectionId)
        {
            int expected=generation;
            // Do not tear down the LiteNetLib manager from inside its own Poll callback.
            MainThreadDispatcher.Enqueue(()=>{
                if(expected!=generation||!direct.Attached)return;
                log.LogInfo("Direct Android peer left: "+connectionId);
                if(completedRun)
                {
                    // The other player may leave the results screen first. Do not
                    // dismiss our results; reconnect from the main menu when we leave.
                    return;
                }
                // Preserve the original native disconnect lifecycle if another
                // guest remains, or if our authenticated host reports a remote guest leaving.
                bool host=direct.IsHost()==true;
                if(connectionId!=1&&(!host||direct.PhysicalPeerCount>0))
                {
                    EventManager.OnPlayerDisconnected(new PlayerDisconnected{ConnectionId=connectionId});
                    if(host)MainThreadDispatcher.Enqueue(()=>{if(expected==generation&&direct.Attached)GuestSelectionChanged();});
                    return;
                }
                // Host loss or last guest loss returns to menu, as before.
                Plugin.Instance.NetworkHandler.ResetNetworking();
                if(GameManager.Instance!=null&&GameManager.Instance.player!=null&&TransitionUI.Instance!=null)TransitionUI.Instance.LoadMenu();
                else UnityEngine.Object.FindObjectOfType<MainMenu>(true)?.GoToMenu();
            });
        }
        public void Warning(string reason)=>log.LogWarning(reason);
        public bool Initialize()=>direct.Attached;
        public void Poll()=>direct.Poll();
        public Task<bool> HandleMatch(MatchInfo matchInfo,uint selfConnectionId,string rdvServerHost,uint rdvServerPort,bool enabledSharedExperience)=>Task.FromResult(false);
        public void Reset()
        {
            if(direct.Attached)
            {
                ReportMovement();
                if(completedRun)OmniBonkAndroidLobby.RequestRematch();else OmniBonkAndroidLobby.ForgetRoom();
            }
            ++generation;direct.Dispose();completedRun=false;AndroidMovementDiagnostics.Reset();OmniSafeTouchPolicy.ClearSession();
        }
        internal void ReportMovement()
        {
            if(direct.Attached)log.LogInfo("[android-movement] "+direct.DescribeMovement()+", "+AndroidMovementDiagnostics.Describe());
        }
        public int GetNetPeerCount()=>direct.PhysicalPeerCount;
        public void UpdateMode(bool isHost){if(direct.IsHost().HasValue&&direct.IsHost()!=isHost)throw new InvalidOperationException("Direct role mismatch");}
        public void CancelAnyNatIntroduction(){} // no rendezvous operations exist in this implementation
        public bool HasHandledHost()=>direct.Attached;
        public void ResetHandledHost(){} // session lifecycle uses Reset
        public void RemovePeer(uint clientConnectionId)=>direct.DisconnectPeer(clientConnectionId);
        internal bool LockGame()=>direct.LockHostLobby();
        public void SendToAllClients<T>(T data,NetDelivery delivery) where T:IGameNetworkMessage=>direct.SendToAllClients(data,delivery);
        public void SendToAllClients(byte[] data,NetDelivery delivery,string messageTypeName=null)=>direct.SendToAllClients(data,delivery,messageTypeName);
        public void SendToHost<T>(T data,NetDelivery? delivery=null) where T:IGameNetworkMessage=>direct.SendToHost(data,delivery);
        public void SendToClient<T>(uint connectionId,T data) where T:IGameNetworkMessage=>direct.SendToClient(connectionId,data);
        public void SendToAllClientsExcept<T>(uint excludedConnectionId,T data) where T:IGameNetworkMessage=>direct.SendToAllClientsExcept(excludedConnectionId,data);
        public int GetLatency(uint connectionId)=>direct.GetLatency(connectionId);
        public string DescribeLink(uint connectionId)=>direct.DescribeLink(connectionId);
        public bool? IsHost()=>direct.IsHost();
        public bool AreAllPeersReady()=>direct.AreAllPeersReady();
        public int GetCurrentReadyPeersCount()=>direct.GetCurrentReadyPeersCount();
        public bool IsHandlingConnection()=>direct.IsHandlingConnection();
        public bool HasAllPeersConnected()=>direct.HasAllPeersConnected();
    }

    // Original MapController patch awaits SendGameStarting before starting a
    // friendly match. Honor that ordering without contacting a matchmaker.
    internal sealed class AndroidNoMatchmakerService : IWebsocketClientService
    {
        private readonly AndroidUdpService transport;
        public AndroidNoMatchmakerService(AndroidUdpService transport){this.transport=transport;}
        public Task ConnectAndMatchAsync(string serverUrl,uint rdvServerPort,NetworkHandler networkHandler)=>Task.FromException(new NotSupportedException("Use Android OmniBonk Host/Join by invitation."));
        public Task Reset()=>Task.CompletedTask;
        public Task SendRunStatistics(int playerCount,string mapName,int stageLevel,List<string> characters)=>Task.CompletedTask;
        public Task<bool> SendGameStarting()=>Task.FromResult(transport.LockGame());
    }
    internal static class AndroidHookGate
    {
        internal static Func<bool> Predicate;
        public static bool Enabled=>Predicate!=null&&Predicate();
    }
    // Tiny counters on existing movement paths, formatted only when a session ends.
    internal static class AndroidMovementDiagnostics
    {
        private static long accepted,changed,applied,noModel,noAnimator;
        private static Vector3 last;
        private static bool hasLast;
        internal static void RecordSnapshot(Vector3 pos)
        {
            accepted++;
            if(!hasLast||(last-pos).sqrMagnitude>.000001f)changed++;
            last=pos;hasLast=true;
        }
        internal static void RecordApplied()=>applied++;
        internal static void RecordMissingModel()=>noModel++;
        internal static void RecordMissingAnimator()=>noAnimator++;
        internal static string Describe()=>$"accepted snapshots={accepted}, position changes={changed}, applied poses={applied}, missing model={noModel}, missing animator={noAnimator}";
        internal static void Reset(){accepted=changed=applied=noModel=noAnimator=0;last=Vector3.zero;hasLast=false;}
    }

    internal static class AndroidOmniBonkBootstrap
    {
        // Call before service provider is built, in place of the desktop transport registrations.
        internal static void RegisterTransport(IServiceCollection services)
        {
            services.AddSingleton<AndroidUdpService>();
            services.AddSingleton<IUdpClientService>(sp=>sp.GetRequiredService<AndroidUdpService>());
            services.AddSingleton<INetTransport>(sp=>sp.GetRequiredService<AndroidUdpService>());
            services.AddSingleton<IWebsocketClientService,AndroidNoMatchmakerService>();
        }
        // Call after the original non-Steam services and native handlers exist.
        internal static void RegisterLobby()
        {
            ModConfig.UseSteamTransport.Value=false;
            var transport=Plugin.Services.GetRequiredService<AndroidUdpService>();
            AndroidHookGate.Predicate=()=>transport.Active;
            OmniBonkAndroidLobby.Register(transport.EnterVerifiedLobby,GetNativePlayerName,()=>ModConfig.EnabledSharedExperience.Value);
        }
        // OpenBonk's own launcher sets this extra and its leaderboard caches the same
        // key. Use that name for both handshake and subsequent original player snapshots.
        private static string GetNativePlayerName()
        {
            string name=PlayerPrefs.GetString("openbonk.player_name","Player");
#if UNITY_ANDROID && !UNITY_EDITOR
            try
            {
                using var unity=new AndroidJavaClass("com.unity3d.player.UnityPlayer");
                using var activity=unity.GetStatic<AndroidJavaObject>("currentActivity");
                using var intent=activity.Call<AndroidJavaObject>("getIntent");
                string launcher=intent.Call<string>("getStringExtra","openbonk_player_name");
                if(!string.IsNullOrWhiteSpace(launcher))name=launcher.Trim();
            }
            catch(Exception){}
#endif
            name=(name??"").Trim();if(name.Length==0)name="Player";
            while(System.Text.Encoding.UTF8.GetByteCount(name)>64)
                name=name.Substring(0,name.Length-(name.Length>=2&&char.IsSurrogatePair(name,name.Length-2)?2:1));
            ModConfig.PlayerName.Value=name;
            return name;
        }
    }
}
#endif

