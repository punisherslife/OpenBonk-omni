#!/usr/bin/env python3
"""Assemble the desktop-free Android gameplay candidate after hook planning.
This is a private source tree for Unity compilation/debugging, NOT an APK.
The original canonical snapshot and the fail-closed compile guard remain.
"""
from pathlib import Path
import argparse, shutil, re, sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'ManagedPlatform'))
from lower_platform_syntax import lower
here=Path(__file__).resolve().parent

def finalize(candidate,exposed,out):
    if out.exists():raise ValueError('Choose a new private candidate destination')
    shutil.copytree(candidate,out)
    shutil.rmtree(out/'Patches')
    shutil.copytree(exposed,out/'Patches')
    def rewrite(rel,fn):
        p=out/rel;original=p.read_text(encoding='utf-8-sig');text=fn(original)
        if original==text:raise ValueError(f'No change: {rel}')
        p.write_text(text)
    def replace(s,old,new,n=1):
        if s.count(old)!=n:raise ValueError(f'Expected {n} of {old!r}, found {s.count(old)}')
        return s.replace(old,new)
    def between(s,start,end,new=''):
        a=s.index(start);b=s.index(end,a+len(start));return s[:a]+new+s[b:]
    def plugin(s):
        s=re.sub(r'^\s*\[BepIn(?:Plugin|Incompatibility)\([^\n]*\)\]\s*$', '',s,flags=re.M)
        s=replace(s,'public class Plugin : BasePlugin','public class Plugin')
        s=replace(s,'public override void Load()','private readonly ConfigFile Config;\n        public Plugin(ConfigFile config){Config=config;}\n        public void Load()')
        s=replace(s,'internal static new ManualLogSource Log;','internal static ManualLogSource Log;')
        s=replace(s,'Log = base.Log;','Log = new ManualLogSource();')
        s=replace(s,'        public PlayTogetherButton PlayTogetherButton = null;\n','')
        s=between(s,'            // Same call-site guard as above.','            var services = new ServiceCollection();')
        # The Android lobby does not resolve Steam, old matchmaking, changelog
        # fetch or desktop bundle UI classes at all.
        for line in ['            services.AddSingleton<IChangelogService, ChangelogService>();\n','            services.AddSingleton<IUiAssetService, UiAssetService>();\n']:
            s=replace(s,line,'')
        s=between(s,'            services.AddSingleton<ISteamService, SteamService>();','            Services = services.BuildServiceProvider();')
        s=between(s,'#if DEBUG\n            // Read once at load;','#endif','#endif').replace('#endif#endif','#endif')
        # Remove the dangling DEBUG directive pair above only if present.
        s=s.replace('#endif\n\n            var goNetPlayersDisplayer','\n            var goNetPlayersDisplayer')
        return s
    rewrite('Plugin.cs',plugin)

    # Keep the original API contracts, not implementations that contact a
    # matchmaking server or open the second transport.
    def contract(rel,classname):
        def cut(s):
            a=s.index('    public interface I');b=s.index('    internal class '+classname,a)
            return s[:s.index('namespace OmniBonk.Services')]+ 'namespace OmniBonk.Services\n{\n'+s[a:b]+'}\n'
        rewrite(rel,cut)
    contract('Services/UdpClientService.cs','UdpClientService')
    contract('Services/WebsocketClientService.cs','WebsocketClientService')

    def lobby(s):
        s=replace(s,'INetTransport netTransport,\n        ISteamLobbyService steamLobbyService,\n        ISteamService steamService,\n        SteamPersonaService steamPersonaService)','INetTransport netTransport)')
        s=between(s,'        public bool CanInvite =>','        /// <summary>Not on', '        public bool CanInvite => false;\n        public void InviteFriends() { } // IP/port invitations are handled by the Android lobby.\n\n')
        s=replace(s,'            var steamIdsByConnectionId = ResolveSteamIds();\n','')
        s=replace(s,'steamIdsByConnectionId.TryGetValue(p.ConnectionId, out var steamId) ? steamId : 0UL','0UL')
        s=replace(s,'steamService.IsAvailable ? steamService.LocalSteamId : 0UL','0UL')
        return between(s,'        /// <summary>Steam calls read a local cache','        public bool IsLocalPlayerReady')
    rewrite('Services/LobbyView.cs',lobby)
    def handler(s):
        s=replace(s,'        private ISteamNetTransport steamNetTransport;\n','')
        s=between(s,'        /// <summary>Steam-transport counterpart','        private void OnGameStarted()')
        s=between(s,'                // Pumped here as well as in SteamTicker;','                if (GameManager.Instance')
        s=between(s,'        public void HandleNetworking()','        public void ResetNetworking()', '        public void HandleNetworking(){OnFailedToConnectToMatchMaker("Use Android Host/Join by IP.");}\n\n')
        return between(s,'            // Every teardown funnels here;','            // FIX P0-5')
    rewrite('Scripts/NetworkHandler.cs',handler)
    def mainmenu(s):
        a=s.index('        [HarmonyPrefix]\n        [HarmonyPatch(nameof(MainMenu.GoToMapSelection))]')
        b=s.index('        /// <summary>Restores the button text',a)
        return 'using OmniBonk.Services;\nusing Microsoft.Extensions.DependencyInjection;\nusing System;\nusing HarmonyLib;\nnamespace OmniBonk.Patches{[HarmonyPatch(typeof(MainMenu))]internal static class MainMenuPatches{\nprivate static readonly ISynchronizationService synchronizationService=Plugin.Services.GetService<ISynchronizationService>();\n'+s[a:b]+'}}\n'
    rewrite('Patches/MainMenu.cs',mainmenu)
    def window(s):
        s=replace(s,'        private static GameObject friendliesInfoDisplay;\n','')
        s=replace(s,'        private static MyButton previousSelectedButton = null;\n','')
        s=between(s,'        [HarmonyPostfix]\n        [HarmonyPatch(nameof(WindowManager.WindowOpened))]','        /// <summary>A bare', '''        internal static void CloseNetplaySession()
        {
            EnemyPatch.EnemiesDistanceThrottler.ClearAll();
            Plugin.Instance.NetworkHandler.ResetNetworking();
            Plugin.Instance.NetPlayersDisplayer.ResetCards();
            Plugin.Instance.HideModal();
            Plugin.Instance.ResetWorldSize();
            Plugin.Instance.CameraSwitcher.ResetToLocalPlayer();
            Plugin.Instance.ClearPrefabs();
            Plugin.Instance.RestoreDeath(false);
            DestroyReadyStatusDisplay();
            if (SpawnPlayerPortalPatches.WaitForLobbyCoroutine != null)
            {
                CoroutineRunner.Instance.Stop(SpawnPlayerPortalPatches.WaitForLobbyCoroutine);
                SpawnPlayerPortalPatches.WaitForLobbyCoroutine=null;
            }
        }
        [HarmonyPostfix]
        [HarmonyPatch(nameof(WindowManager.WindowOpened))]
        public static void WindowOpened_Postfix(Window newWindow)
        {
            if (newWindow.name == "Menu") CloseNetplaySession();
        }

''')
        s=between(s,'            if (ButtonManager.selectedButton2 == Plugin.Instance.PlayTogetherButton','            if (WindowManager.activeWindow?.name == "W_Character"')
        return between(s,'        private static void CreateFriendliesInfoDisplay','        private static void CreateReadyStatusDisplay')
    rewrite('Patches/WindowManager.cs',window)
    def notification(s):
        s=between(s,'                var achievementData = data.GetUnlockRequirement();','                if (sfx != null)', '''                var localizationService = Plugin.Services.GetService<ILocalizationService>();
                var title=localizationService.GetCustomLocalizedString(localizedName.tableReference,localizedName.tableEntryReference);
                localizationService.EnqueueNextLocalizedDescription(descriptionArgs);
                var description=localizationService.GetNextCustomLocalizedDescription(localizedDescription.tableReference,localizedDescription.tableEntryReference);
                var popup=Plugin.Instance.GetAchievementPopup();
                if(popup==null)return false;
                var achievementData=ScriptableObject.CreateInstance<Assets.Scripts.Saves___Serialization.Progression.Achievements.MyAchievement>();
                achievementData.icon=data.GetIcon();
                popup.EnqueueOmniBonkNotification(achievementData,title,description);
''')
        return s
    rewrite('Scripts/NotificationQueueManager.cs',notification)

    # Native mouse API is a real Unity API. Desktop BepInEx-specific wrapper is
    # unnecessary, and the original camera state/movement code stays unchanged.
    rewrite('Scripts/CameraSwitcher.cs',lambda s: replace(replace(s,'BepInEx.Unity.IL2CPP.UnityEngine.Input.GetKeyInt((BepInEx.Unity.IL2CPP.UnityEngine.KeyCode)KeyCode.Mouse0)','UnityEngine.Input.GetKey(KeyCode.Mouse0)'),'BepInEx.Unity.IL2CPP.UnityEngine.Input.GetKeyInt((BepInEx.Unity.IL2CPP.UnityEngine.KeyCode)KeyCode.Mouse1)','UnityEngine.Input.GetKey(KeyCode.Mouse1)'))
    rewrite('AndroidOmniBonkBindings.cs',lambda s: replace(s,'                Plugin.Instance.NetworkHandler.ResetNetworking();\n                if(GameManager.Instance','                Patches.WindowManagerPatches.CloseNetplaySession();\n                if(GameManager.Instance'))
    omitted=['Services/LogCaptureDiagnostics.cs','Services/UiAssetService.cs','Services/ChangelogService.cs','Services/NetplaySessionService.cs','Services/INetplaySessionService.cs','Scripts/Button/PlayTogetherButton.cs','Scripts/Modal/LobbyPanel.cs','Scripts/Modal/ChangelogModal.cs','Scripts/SteamTicker.cs','Patches/Unity/UnityLocalizedString.cs','Patches/MapGeneration/MapGenerationController.cs','Patches/MapGeneration/MapGenerationFinalBoss.cs','Patches/MapGeneration/RsgController.cs']
    omitted += [f'Patches/SpecialAttack/{n}.cs' for n in ('EnemySpecialAttackFollowing','EnemySpecialAttackHitscanMultiple','EnemySpecialAttackManyRandom','EnemySpecialAttackPrefabMulti')]
    omitted += [p.relative_to(out).as_posix() for p in (out/'Services').glob('*Steam*.cs')]
    for rel in omitted:(out/rel).unlink()
    shutil.rmtree(out/'Scripts/Bot')
    shutil.rmtree(out/'Patches/Bot')
    for p in out.rglob('*.cs'):
        s=p.read_text(encoding='utf-8-sig')
        s=s.replace('using BepInEx.Configuration;','using OmniBonk.Android;').replace('using BepInEx.Logging;','using OmniBonk.Android;')
        s=re.sub(r'^using (?:BepInEx(?:\.[^;]+)?|Il2CppInterop\.[^;]+);\n','',s,flags=re.M)
        p.write_text(s)
    for name in ('NativeConfig.cs','NativeLogging.cs','NativeRuntimeBootstrap.cs','NativeClock.cs'):
        shutil.copyfile(here/'ManagedPlatform'/name,out/name)
    lower(out)
    assert '#error Android OmniBonk gameplay migration incomplete' in (out/'Plugin.cs').read_text()
    print('Assembled direct-only native gameplay source, omitted',len(omitted),'desktop/runtime-state-machine files and debug bot.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('prepared',type=Path);p.add_argument('exposed',type=Path);p.add_argument('output',type=Path);a=p.parse_args();finalize(a.prepared,a.exposed,a.output)
