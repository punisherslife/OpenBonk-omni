#!/usr/bin/env python3
"""Upgrade an existing private OpenBonk workspace. No game assets or unrelated files are touched."""
from pathlib import Path
import argparse, hashlib, shutil, subprocess, time

HERE=Path(__file__).resolve().parent
PORT=HERE.parent
ROOT=Path("Assets/Scripts/Assembly-CSharp")
OMNI=ROOT/"OmniBonkAndroid"
DLL=Path("Assets/Plugins/OmniBonkAndroid/OmniBonk.Direct.dll")

def patch(text, pairs, label):
    for old,new in pairs:
        if text.count(new)==1:
            continue
        if text.count(old)!=1:
            raise ValueError(f"{label}: expected exact source anchor once: {old[:100]!r}")
        text=text.replace(old,new,1)
    return text

def read(path):
    if not path.is_file() or path.is_symlink():raise ValueError(f"Missing/ambiguous source: {path}")
    return path.read_text(encoding="utf-8-sig")

def digest(text):
    return hashlib.sha256(text.rstrip().encode()).hexdigest()

def changes(workspace):
    if (workspace/"Temp/UnityLockfile").exists():raise ValueError("Close Unity before updating the workspace.")
    result={}
    lobby_path=workspace/ROOT/"OmniBonkAndroidLobby.cs"
    old=read(lobby_path);new=read(HERE/"OmniBonkAndroidLobby.cs")
    if digest(old)!=digest(new):
        if digest(old) not in (OLD_LOBBY,"86d4b7e138e7e98b7372c1ef1c135c7a9c2c8feae9cbebe440f9601a80f6012d","f041dd9e39f5f5c62eaf1f92b080402c0a4e76e9e9688ddf9b1305f0058768ad","a80b5ab5449a4f8ac3f122ca9664e502f343fb5ccde9e06aed1f9a3e230054d0","469c638c7629c6384d7e82f47a20c621d97e77f61c2183e2354b93d907a26a3d","ee421d12ee6a37a6d8502bfbc4e7e71d806b806c77fadf89ee7a46a8d5ed4d20","c2a0cb32e69ffedd2674580b62facaad60fa4072d2d5e3da456a919d318af5e5","1a1c71d72db117c68e25366ed4659e8e61f1adef760c87fe3c5b1e8ec4d13a96","122a69ae66c985870caf3424d70be5bc98430e2bec3fa74c2244ac7517aeffcf"):raise ValueError("Lobby source differs from the previously published version. No files updated.")
        result[lobby_path]=new
    policy=workspace/ROOT/"OmniSafeTouchPolicy.cs"
    old=read(policy);new=read(HERE/policy.name)
    helper=new[new.index("internal static class FreeBand"):]
    inspect=new[new.index("    internal static void InspectItem"):new.index("    internal static void AfterOpen")]
    upgraded=False
    if "internal static void EndInspectItem(" in old:
        # A later incremental pointer-hover repair extends the original helper.
        # Verify its full reviewed anchors rather than replacing local edits.
        from update_microwave_hover import patch_policy
        patch_policy(old) # Validate old or current reviewed inspection layout.
        upgraded=old.count("MicrowavePanel.Clear();")==3
        if not upgraded:raise ValueError("Incomplete microwave inspection update")
    if not upgraded and not (old.endswith(helper) and old.count("MicrowavePanel.Clear();")==3 and inspect in old):
        # Keep private compile guards and other local changes intact.
        for anchor in ("BeforeOpen", "End", "ClearSession"):
            start=old.index("internal static void "+anchor+"(")
            at=old.index("        RestoreLayout();",start)
            if at>old.index("\n    }",start):raise ValueError("Unexpected touch lifecycle")
            old=old[:at]+"        MicrowavePanel.Clear();\n"+old[at:]
        insert=inspect
        if "class MicrowavePanel" in old or "InspectItem(" in old:raise ValueError("Unknown inspection source")
        old=patch(old,[("    internal static void AfterOpen",insert+"    internal static void AfterOpen")],"touch inspection")
        result[policy]="using TMPro;\n"+old.rstrip()+"\n\n"+helper
    slot=workspace/ROOT/"MicrowaveItemButton.cs"
    old=read(slot)
    import re
    match=re.search(r"public\s+override\s+void\s+StartHover\s*\(\s*\)\s*\{",old)
    if not match or "itemData" not in old:raise ValueError("Unexpected native microwave hover source")
    hook='\n        if (OmniSafeTouchPolicy.Active && itemData != null) OmniSafeTouchPolicy.InspectItem(this, () => itemData.GetName() + "\\n" + itemData.GetDescription());'
    if hook not in old:
        if "OmniSafeTouchPolicy.InspectItem" in old:raise ValueError("Unknown microwave hook")
        result[slot]=old[:match.end()]+hook+old[match.end():]
    # ResetNetworking can drop the session predicate before the outgoing
    # minimap's last UpdateArrows. Restrict cleanup to the same online camera.
    camera=workspace/OMNI/"Patches/Unity/MinimapCamera.cs"
    old=read(camera)
    start=old.index("bool UpdateArrows_Prefix(")
    end=old.index("PruneDeadArrows(__instance);",start)
    before=old[start:end]
    guard="if (!synchronizationService.HasNetplaySessionStarted())"
    replacement="""if (__instance == null) return false;
            bool online = synchronizationService.HasNetplaySessionStarted();
            if (online) lastOnlineCamera = __instance;
            if (!online && lastOnlineCamera != __instance)"""
    before=patch(before,[(guard,replacement)],"minimap teardown")
    new=old[:start]+before+old[end:]
    marker="static class MinimapCameraPatches"
    at=new.index("{",new.index(marker))+1
    field="\n        private static MinimapCamera lastOnlineCamera;"
    if field not in new:new=new[:at]+field+new[at:]
    if old!=new:result[camera]=new
    binding_path=workspace/OMNI/"AndroidOmniBonkBindings.cs"
    # Upgrade only reviewed anchors; preserve the user's native compiler fixes,
    # managed logging namespace, build guards and original teardown wrapper.
    old=read(binding_path)
    intermediate=old
    for before,after in MULTI_BINDING_PAIRS:
        if intermediate.count(after)==1:intermediate=intermediate.replace(after,before,1)
    intermediate=patch(intermediate,BINDING_PAIRS,"native Android bindings")
    new=patch(intermediate,MULTI_BINDING_PAIRS,"six-player native Android bindings")
    if new!=old:result[binding_path]=new
    for rel,pairs in PATCHES.items():
        path=workspace/OMNI/rel;old=read(path);new=patch(old,pairs,rel)
        if new!=old:result[path]=new
    touch=workspace/ROOT/"AndroidTouchControls.cs"
    old=read(touch)
    new=patch(old,[("                       UiManager.Instance != null && UiManager.Instance.encounterWindows != null &&",
                    "                       UiManager.Instance != null && UiManager.Instance.encounterWindows != null &&\n"
                    "                       (!OmniSafeTouchPolicy.InMultiplayer || UiManager.Instance.pause == null || !UiManager.Instance.pause.IsPaused()) &&")],
              "touch overlay pause menu")
    if new!=old:result[touch]=new
    if not (workspace/DLL).is_file() or (workspace/DLL).is_symlink():raise ValueError("Existing native OmniBonk.Direct.dll not found.")
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("workspace",type=Path);p.add_argument("--check",action="store_true");p.add_argument("--skip-build",action="store_true",help="Use the already-built branch DLL (fresh private preparation only).");a=p.parse_args()
    root=a.workspace.expanduser().resolve()
    edits=changes(root)
    if a.check:
        print(f"Lobby upgrade preflight passed ({len(edits)} source files). No files written.")
        return
    if not a.skip_build:
        subprocess.run(["dotnet","build",str(PORT/"Direct/OmniBonk.Direct.csproj"),"-c","Release","-m:1"],check=True)
    source=PORT/"Direct/bin/Release/netstandard2.1/OmniBonk.Direct.dll"
    if not source.is_file() or source.read_bytes()[:2]!=b"MZ":raise ValueError("Build did not produce the native Direct assembly.")
    target=root/DLL
    binaries=source.read_bytes()!=target.read_bytes()
    if not edits and not binaries:
        print("Lobby update already installed.");return
    backup=root.parent/f"omni-lobby-backup-{time.time_ns()}"
    targets=list(edits)+([target] if binaries else [])
    for path in targets:
        b=backup/path.relative_to(root);b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,b)
    # Complete preflight and dependency compilation before touching user's workspace.
    try:
        for path,text in edits.items():path.write_text(text,encoding="utf-8")
        if binaries:shutil.copyfile(source,target)
    except Exception:
        for path in targets:shutil.copy2(backup/path.relative_to(root),path)
        raise
    print(f"Android lobby updated ({len(edits)} sources; Direct DLL {'updated' if binaries else 'unchanged'}). Backup: {backup}")

# Generated reviewed source anchors below. Previously applied changes are accepted.
OLD_LOBBY = '39c1be8b5dc497d14344bcfd3b5c6ca3070de933b3d07d788e573ce4d9eb4d93'
MULTI_BINDING_PAIRS=[('if(!session.Connected||session.ConnectedPeers.Count!=1||!session.LobbyStarted)return false;', 'if(!session.CanEnterLobby)return false;'), ('                // With exactly two players, host/last-guest loss returns to menu,\n                // like the original UdpClientService. Do not enqueue stale gameplay events after reset.', '                // Preserve the original native disconnect lifecycle if another\n                // guest remains, or if our authenticated host reports a remote guest leaving.\n                bool host=direct.IsHost()==true;\n                if(connectionId!=1&&(!host||direct.PhysicalPeerCount>0))\n                {\n                    EventManager.OnPlayerDisconnected(new PlayerDisconnected{ConnectionId=connectionId});\n                    if(host)MainThreadDispatcher.Enqueue(()=>{if(expected==generation&&direct.Attached)GuestSelectionChanged();});\n                    return;\n                }\n                // Host loss or last guest loss returns to menu, as before.'), ('public int GetNetPeerCount()=>direct.HasAllPeersConnected()?1:0;', 'public int GetNetPeerCount()=>direct.PhysicalPeerCount;'), ('Use Android OmniBonk Host/Join by IP.', 'Use Android OmniBonk Host/Join by invitation.')]

BINDING_PAIRS=[('// both original desktop matchmaking services, rather than running a second stack.\n'
  '#if UNITY_ANDROID && !UNITY_EDITOR\n'
  'using System;\n',
  '// both original desktop matchmaking services, rather than running a second stack.\n'
  '#if (UNITY_ANDROID && !UNITY_EDITOR) || OMNIBONK_COMPILE_DIAGNOSTICS\n'
  'using System;\n'),
 ('        private int generation;\n'
  '        public AndroidUdpService(IPlayerManagerService players,ManualLogSource '
  'logger){this.players=players;log=logger;}\n'
  '        public bool Active=>direct.Attached;\n',
  '        private int generation;\n'
  '        private bool completedRun;\n'
  '        public AndroidUdpService(IPlayerManagerService players,ManualLogSource logger)\n'
  '        {\n'
  '            this.players=players;log=logger;\n'
  '            '
  'EventManager.SubscribeGameOverEvents(_=>{if(direct.Attached){completedRun=true;ReportMovement();}});\n'
  '        }\n'
  '        public bool Active=>direct.Attached;\n'),
 ('            '
  'if(menu==null||!menu.gameObject.activeInHierarchy||direct.Attached||Plugin.Instance?.NetworkHandler==null)return '
  'false;\n'
  '            if(!session.Connected||session.ConnectedPeers.Count!=1)return false;\n'
  '            try\n'
  '            {\n'
  '                ++generation;\n'
  '                Plugin.Instance.SetMainMenu(menu);\n',
  '            '
  'if(menu==null||!menu.gameObject.activeInHierarchy||direct.Attached||Plugin.Instance?.NetworkHandler==null)return '
  'false;\n'
  '            '
  'if(!session.Connected||session.ConnectedPeers.Count!=1||!session.LobbyStarted)return false;\n'
  '            try\n'
  '            {\n'
  '                ++generation;completedRun=false;AndroidMovementDiagnostics.Reset();\n'
  '                Plugin.Instance.SetMainMenu(menu);\n'),
 ('                log.LogInfo("Direct Android peer left: "+connectionId);\n'
  '                // With exactly two players, host/last-guest loss returns to menu,\n',
  '                log.LogInfo("Direct Android peer left: "+connectionId);\n'
  '                if(completedRun)\n'
  '                {\n'
  '                    // The other player may leave the results screen first. Do not\n'
  '                    // dismiss our results; reconnect from the main menu when we leave.\n'
  '                    return;\n'
  '                }\n'
  '                // With exactly two players, host/last-guest loss returns to menu,\n'),
 ('        public Task<bool> HandleMatch(MatchInfo matchInfo,uint selfConnectionId,string '
  'rdvServerHost,uint rdvServerPort,bool enabledSharedExperience)=>Task.FromResult(false);\n'
  '        public void Reset(){++generation;direct.Dispose();OmniSafeTouchPolicy.ClearSession();}\n'
  '        public int GetNetPeerCount()=>direct.HasAllPeersConnected()?1:0;\n',
  '        public Task<bool> HandleMatch(MatchInfo matchInfo,uint selfConnectionId,string '
  'rdvServerHost,uint rdvServerPort,bool enabledSharedExperience)=>Task.FromResult(false);\n'
  '        public void Reset()\n'
  '        {\n'
  '            if(direct.Attached)\n'
  '            {\n'
  '                ReportMovement();\n'
  '                if(completedRun)OmniBonkAndroidLobby.RequestRematch();else '
  'OmniBonkAndroidLobby.ForgetRoom();\n'
  '            }\n'
  '            '
  '++generation;direct.Dispose();completedRun=false;AndroidMovementDiagnostics.Reset();OmniSafeTouchPolicy.ClearSession();\n'
  '        }\n'
  '        internal void ReportMovement()\n'
  '        {\n'
  '            if(direct.Attached)log.LogInfo("[android-movement] "+direct.DescribeMovement()+", '
  '"+AndroidMovementDiagnostics.Describe());\n'
  '        }\n'
  '        public int GetNetPeerCount()=>direct.HasAllPeersConnected()?1:0;\n'),
 ('    }\n    internal static class AndroidOmniBonkBootstrap\n',
  '    }\n'
  '    // Tiny counters on existing movement paths, formatted only when a session ends.\n'
  '    internal static class AndroidMovementDiagnostics\n'
  '    {\n'
  '        private static long accepted,changed,applied,noModel,noAnimator;\n'
  '        private static Vector3 last;\n'
  '        private static bool hasLast;\n'
  '        internal static void RecordSnapshot(Vector3 pos)\n'
  '        {\n'
  '            accepted++;\n'
  '            if(!hasLast||(last-pos).sqrMagnitude>.000001f)changed++;\n'
  '            last=pos;hasLast=true;\n'
  '        }\n'
  '        internal static void RecordApplied()=>applied++;\n'
  '        internal static void RecordMissingModel()=>noModel++;\n'
  '        internal static void RecordMissingAnimator()=>noAnimator++;\n'
  '        internal static string Describe()=>$"accepted snapshots={accepted}, position '
  'changes={changed}, applied poses={applied}, missing model={noModel}, missing '
  'animator={noAnimator}";\n'
  '        internal static void '
  'Reset(){accepted=changed=applied=noModel=noAnimator=0;last=Vector3.zero;hasLast=false;}\n'
  '    }\n'
  '\n'
  '    internal static class AndroidOmniBonkBootstrap\n'),
 ('            AndroidHookGate.Predicate=()=>transport.Active;\n'
  '            '
  'OmniBonkAndroidLobby.Register(transport.EnterVerifiedLobby,()=>ModConfig.PlayerName.Value,()=>ModConfig.EnabledSharedExperience.Value);\n'
  '        }\n',
  '            AndroidHookGate.Predicate=()=>transport.Active;\n'
  '            '
  'OmniBonkAndroidLobby.Register(transport.EnterVerifiedLobby,GetNativePlayerName,()=>ModConfig.EnabledSharedExperience.Value);\n'
  '        }\n'
  "        // OpenBonk's own launcher sets this extra and its leaderboard caches the same\n"
  '        // key. Use that name for both handshake and subsequent original player snapshots.\n'
  '        private static string GetNativePlayerName()\n'
  '        {\n'
  '            string name=PlayerPrefs.GetString("openbonk.player_name","Player");\n'
  '#if UNITY_ANDROID && !UNITY_EDITOR\n'
  '            try\n'
  '            {\n'
  '                using var unity=new AndroidJavaClass("com.unity3d.player.UnityPlayer");\n'
  '                using var activity=unity.GetStatic<AndroidJavaObject>("currentActivity");\n'
  '                using var intent=activity.Call<AndroidJavaObject>("getIntent");\n'
  '                string launcher=intent.Call<string>("getStringExtra","openbonk_player_name");\n'
  '                if(!string.IsNullOrWhiteSpace(launcher))name=launcher.Trim();\n'
  '            }\n'
  '            catch(Exception){}\n'
  '#endif\n'
  '            name=(name??"").Trim();if(name.Length==0)name="Player";\n'
  '            while(System.Text.Encoding.UTF8.GetByteCount(name)>64)\n'
  '                '
  'name=name.Substring(0,name.Length-(name.Length>=2&&char.IsSurrogatePair(name,name.Length-2)?2:1));\n'
  '            ModConfig.PlayerName.Value=name;\n'
  '            return name;\n'
  '        }\n')]
PATCHES={'Scripts/NetworkHandler.cs': [('            isHost = false;\n\n',
                                '            isHost = false;\n'
                                '            isGameStarted = false;\n'
                                '            Plugin.Instance.IS_HOST_READY = false;\n'
                                '            lobbyUpdateAccumulator = enemyUpdateAccumulator = '
                                'projectileUpdateAccumulator = tumbleWeedUpdateAccumulator = '
                                'statsCheckAccumulator = 0f;\n'
                                '\n')],
 'Scripts/Snapshot/PlayerInterpolator.cs': [('            snapshotsBuffer.Add(snapshot);',
                                             '            snapshotsBuffer.Add(snapshot);\n'
                                             '            '
                                             'global::OmniBonk.Android.AndroidMovementDiagnostics.RecordSnapshot(snapshot.Position);'),
                                            ('            if (modelTransform == null || animator == null)\n'
                                             '            {\n'
                                             '                return;\n'
                                             '            }',
                                             '            if (modelTransform == null || animator == null)\n'
                                             '            {\n'
                                             '                if (modelTransform == null) '
                                             'global::OmniBonk.Android.AndroidMovementDiagnostics.RecordMissingModel();\n'
                                             '                if (animator == null) '
                                             'global::OmniBonk.Android.AndroidMovementDiagnostics.RecordMissingAnimator();\n'
                                             '                return;\n'
                                             '            }'),
                                            ('            animator.UpdateAnimator(newer.AnimatorState);',
                                             '            animator.UpdateAnimator(newer.AnimatorState);\n'
                                             '            '
                                             'global::OmniBonk.Android.AndroidMovementDiagnostics.RecordApplied();')]}

if __name__=="__main__":main()
