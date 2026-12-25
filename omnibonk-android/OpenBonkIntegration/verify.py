#!/usr/bin/env python3
"""Static source integration verification; not a Unity compile/device test."""
from pathlib import Path
import subprocess,sys
from tree_sitter import Language,Parser
import tree_sitter_c_sharp
root=Path(sys.argv[1]).resolve(); source=root/'unity/OpenBonk/Assets/Scripts/Assembly-CSharp'
parser=Parser(Language(tree_sitter_c_sharp.language()))
changed=subprocess.check_output(['git','-C',str(root),'diff','--name-only'],text=True).splitlines()
new=[source/'OmniSafeTouchPolicy.cs',source/'OmniBonkAndroidLobby.cs']
for p in [root/x for x in changed]+new:
    assert not parser.parse(p.read_bytes()).root_node.has_error, str(p)
    print('PASS C# syntax:',p.name)
print('PASS: parses all ten touched files and two new source files')
read=lambda p:(source/p).read_text()
policy=read('OmniSafeTouchPolicy.cs'); touch=read('AndroidTouchControls.cs');encounter=read('Assets/Scripts/UI/InGame/Levelup/EncounterWindows.cs');lobby=read('OmniBonkAndroidLobby.cs'); native=read('AndroidNativeInput.cs')
checks={
 'active multiplayer run and touch-mode gate': 'IsOmniBonkRun()' in policy and 'touch_controls != 0' in policy and '#if UNITY_ANDROID && !UNITY_EDITOR' in policy,
 'visible overlay during reward without altering native pause': '(!UiManager.Instance.encounterWindows.HasEncounter() || OmniSafeTouchPolicy.Active)' in touch and '(!MyTime.paused || AndroidTouchLayoutEditor.Editing || OmniSafeTouchPolicy.Active)' in touch,
 'guard before native opening': encounter.index('OmniSafeTouchPolicy.BeforeOpen(this, activeEncounterWindow)') < encounter.index('activeEncounterWindow?.Open(kind)'),
 'restore on close and destruction': encounter.count('OmniSafeTouchPolicy.End(this)')==2,
 'native raycaster wins on actual reward interaction': 'raycaster.Raycast(pointer, nativeHits)' in policy and 'RewardOwnsTouch(eventData)) return' in policy,
 'no global EventSystem recursion': 'EventSystem.RaycastAll(' not in policy,
 'numeric shortcuts suppressed only while protected': all('if (OmniSafeTouchPolicy.Active) return;' in read(p) for p in ['UpgradePicker.cs','EncounterUi.cs']),
 'controller movement/submit and physical mouse cannot select protected rewards': 'OmniSafeTouchPolicy.Active ? 0f' in native and 'BlockUiAction(action)' in native and 'override bool mousePresent' in native,
 'prevent native auto-selection and delayed recovery': 'if (!OmniSafeTouchPolicy.Active && numUpgrades' in read('UpgradePicker.cs') and read('Window.cs').count('if (OmniSafeTouchPolicy.Active) return;')==2 and 'OmniSafeTouchPolicy.Active || !enabled' in read('Assets/Scripts/Managers/ButtonManager.cs'),
 'editor does not unpause a shared reward': 'MyTime.paused && !OmniSafeTouchPolicy.Active' in touch,
 'lobby unavailable until actual adapter registered': 'if (enterGameLobby == null || menu == null' in lobby,
 'native host and join transport pathways': 'session.StartHost(port,sharedExperience==null||sharedExperience())' in lobby and 'session.Join(ip,port)' in lobby and 'TryEndpoint(joinAddress.text' in lobby,
 'automatic game lobby only after verified peer ready': 'session.ConnectedPeers.Count > 0' in lobby and '(!localHost && session.Connected)' in lobby and 'enterGameLobby(candidate)' in lobby,
 'session ownership transferred before scene destruction': lobby.index('session=null;\n            try') < lobby.index('enterGameLobby(candidate)'),
 'no secret saved or written to log': 'PlayerPrefs' not in lobby and 'Debug.Log' not in lobby,
 'no game-player, camera, time or chest-animation source changed': not any(Path(p).name in ['PlayerInput.cs','PlayerCamera.cs','MyTime.cs','ChestWindowUi.cs','ChestOpening.cs'] for p in changed),
 'existing Mods panel retains priority': 'GetComponent<AndroidModsMenu>()?.IsOpen != true' in lobby,
}
for name,ok in checks.items():
    assert ok,name
    print('PASS source invariant:',name)
print(f'PASS {len(checks)} static source invariants; no Unity compilation or gameplay test.')
