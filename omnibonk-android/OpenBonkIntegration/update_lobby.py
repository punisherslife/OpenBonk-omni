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
        if digest(old)!=OLD_LOBBY:raise ValueError("Lobby source differs from the previously published version. No files updated.")
        result[lobby_path]=new
    binding_path=workspace/OMNI/"AndroidOmniBonkBindings.cs"
    # Upgrade only reviewed anchors; preserve the user's native compiler fixes,
    # managed logging namespace, build guards and original teardown wrapper.
    old=read(binding_path);new=patch(old,BINDING_PAIRS,"native Android bindings")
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
