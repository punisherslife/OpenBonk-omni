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
print('PASS: parses all touched files and two new source files')
read=lambda p:(source/p).read_text()
policy=read('OmniSafeTouchPolicy.cs'); touch=read('AndroidTouchControls.cs');encounter=read('Assets/Scripts/UI/InGame/Levelup/EncounterWindows.cs');lobby=read('OmniBonkAndroidLobby.cs'); native=read('AndroidNativeInput.cs')
checks={
 'active multiplayer run and touch-mode gate': 'IsOmniBonkRun()' in policy and 'touch_controls != 0' in policy and 'UNITY_ANDROID && !UNITY_EDITOR' in policy,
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
 'native main-menu PLAY clone, no floating opener': 'Instantiate(menu.btnPlay.gameObject,parent,false)' in lobby and 'openerRoot.transform.SetSiblingIndex(play.GetSiblingIndex() + 1)' in lobby,
 'original independent lobby canvas and height scaling': 'new GameObject("MTLobbyCanvas"' in lobby and 'canvasObject.transform.SetParent' not in lobby and 'scaler.matchWidthOrHeight=1f' in lobby,
 'original card size, palette and explicit form geometry': 'new Vector2(500,785)' in lobby and '#1B1714' in lobby and 'Top((RectTransform)joinAddress.transform,0,-343,430,54)' in lobby,
 'native button and window navigation, no PLAY handlers retained': 'OmniBonkNativeLobbyButton : MyButtonNormal' in lobby and 'b.onClick=new Button.ButtonClickedEvent()' in lobby and 'safePanel.AddComponent<Window>()' in lobby,
 'main menu chrome and navigation restored': 'RestoreChrome()' in lobby and 'playButton.navigation=savedPlayNavigation' in lobby,
 'settings accessible from original OmniBonk lobby and return without joining': 'BuildSafeSettings();' in lobby and 'if(showingSettings){ShowForm();' in lobby,
 'local defaults enabled and no solo config changes': 'GetInt(Prefix+"Enabled", 1)' in policy and 'Enabled && InMultiplayer' in policy,
 'touch and native raycast guard unchanged': 'raycaster.Raycast(pointer, nativeHits)' in policy and 'OmniSafeTouchPolicy.RewardOwnsTouch(eventData)' in policy,
 'native baseline capture and restore, independent chest layout': 'originalPosition = rect.anchoredPosition' in policy and 'originalScale = rect.localScale' in policy and 'chestLayout = window is ChestWindowUi' in policy and 'layoutRoot.anchoredPosition = originalPosition;' in policy and 'ClampToParent(parent)' in policy,
 'three native Unity sliders, preference persistence': lobby.count('=MakeSlider(root,')==3 and 'SetValueWithoutNotify' in lobby and 'PlayerPrefs.SetFloat' in policy,
 'suppression only for known reward effects; no chest opening changes': 'OmniSafeTouchPolicy.SetRewardEffect(effects,' in read('LevelupScreen.cs') and 'OmniSafeTouchPolicy.SetRewardEffect(particles, true)' in read('EncounterUi.cs') and 'OmniSafeTouchPolicy.SetRewardEffect(levelupParticles.gameObject, true)' in read('Assets/Scripts/Actors/Player/MyPlayer.cs') and 'StopEmittingAndClear' in policy,
 'existing Mods panel retains priority': 'GetComponent<AndroidModsMenu>()?.IsOpen != true' in lobby,
}
for name,ok in checks.items():
    assert ok,name
    print('PASS source invariant:',name)
print(f'PASS {len(checks)} static source invariants; no Unity compilation or gameplay test.')
