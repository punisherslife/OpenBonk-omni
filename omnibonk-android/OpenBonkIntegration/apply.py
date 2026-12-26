#!/usr/bin/env python3
"""Apply the Android SafeMenu hook changes to the exact inspected OpenBonk source.
Do not apply to a packaged APK. Does not access game assets or install anything.
"""
from pathlib import Path
from update_safemenu import REPLACEMENTS
import argparse, subprocess, shutil
BASE='6442264a1cee71f5057ecf1aca5fbb09e8c396e1'
P='unity/OpenBonk/Assets/Scripts/Assembly-CSharp'
def rewrite(root,rel,replacements):
    path=root/P/rel
    text=path.read_text(encoding='utf-8-sig')
    for old,new in replacements:
        count=text.count(old)
        if count!=1: raise ValueError(f'{rel}: expected exact hook once, found {count}: {old[:120]}')
        text=text.replace(old,new,1)
    return path,text

def main():
    p=argparse.ArgumentParser();p.add_argument('checkout',type=Path);p.add_argument('--check',action='store_true'); a=p.parse_args()
    root=a.checkout.resolve()
    if subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()!=BASE: raise SystemExit('Wrong OpenBonk revision; review hooks instead of blindly applying.')
    changes=[]
    def add(rel,*pairs): changes.append(rewrite(root,rel,pairs))
    add('AndroidTouchControls.cs',
        ('(!MyTime.paused || AndroidTouchLayoutEditor.Editing) &&','(!MyTime.paused || AndroidTouchLayoutEditor.Editing || OmniSafeTouchPolicy.Active) &&'),
        ('!UiManager.Instance.encounterWindows.HasEncounter();','(!UiManager.Instance.encounterWindows.HasEncounter() || OmniSafeTouchPolicy.Active);'),
        ('if (shouldShow && overlay == null) CreateOverlay();','if (shouldShow && overlay == null) CreateOverlay();\n        if (OmniSafeTouchPolicy.Active) layoutEditor?.EndForReward();'),
        ('typeof(CanvasScaler), typeof(GraphicRaycaster));','typeof(CanvasScaler), typeof(OmniSafeTouchRaycaster));'),
        ('private void StartEditing()\n    {\n        if (Editing) return;','internal void EndForReward() { if (Editing) FinishEditing(); }\n    private void StartEditing()\n    {\n        if (Editing || OmniSafeTouchPolicy.Active) return;'),
        ('if (MyTime.paused) MyTime.Unpause();','if (MyTime.paused && !OmniSafeTouchPolicy.Active) MyTime.Unpause();'))
    add('Assets/Scripts/UI/InGame/Levelup/EncounterWindows.cs',
        ('PlayerXp.A_LevelUp -= OnLevelUp;','OmniSafeTouchPolicy.End(this);\n\t\t\tPlayerXp.A_LevelUp -= OnLevelUp;'),
        ('activeEncounterWindow.OnClose();\n\t\t\tactiveEncounterWindow = null;','activeEncounterWindow.OnClose();\n\t\t\tOmniSafeTouchPolicy.End(this);\n\t\t\tactiveEncounterWindow = null;'),
        ('MyTime.Pause();\n\t\t\tactiveEncounterWindow?.Open(kind);','OmniSafeTouchPolicy.BeforeOpen(this, activeEncounterWindow);\n\t\t\tMyTime.Pause();\n\t\t\tactiveEncounterWindow?.Open(kind);\n\t\t\tOmniSafeTouchPolicy.AfterOpen(this);'))
    add('AndroidNativeInput.cs',
        ('internal static float UiAxis(string axis) => ResolveUiAxis(axis, AndroidDeviceInput.HasControllerAxes,','internal static float UiAxis(string axis) => OmniSafeTouchPolicy.Active ? 0f : ResolveUiAxis(axis, AndroidDeviceInput.HasControllerAxes,'),
        ('public static bool GetButton(string action)\n\t{','public static bool GetButton(string action)\n\t{\n\t\tif (OmniSafeTouchPolicy.BlockUiAction(action)) return false;'),
        ('public static bool GetButtonDown(string action)\n\t{','public static bool GetButtonDown(string action)\n\t{\n\t\tif (OmniSafeTouchPolicy.BlockUiAction(action)) return false;'),
        ('public static bool GetButtonUp(string action)\n\t{','public static bool GetButtonUp(string action)\n\t{\n\t\tif (OmniSafeTouchPolicy.BlockUiAction(action)) return false;'),
        ('public override float GetAxisRaw(string axisName) => AndroidNativeInput.UiAxis(axisName);','public override float GetAxisRaw(string axisName) => AndroidNativeInput.UiAxis(axisName);\n\tpublic override bool mousePresent => !OmniSafeTouchPolicy.Active && base.mousePresent;'),
        ('public override bool GetButtonDown(string buttonName)\n\t{','public override bool GetButtonDown(string buttonName)\n\t{\n\t\tif (OmniSafeTouchPolicy.Active) return false;'))
    add('UpgradePicker.cs',
        ('if (numUpgrades > 0 && EventSystem.current != null) EventSystem.current.SetSelectedGameObject(buttons[0].gameObject);','if (!OmniSafeTouchPolicy.Active && numUpgrades > 0 && EventSystem.current != null) EventSystem.current.SetSelectedGameObject(buttons[0].gameObject);'),
        ('private void KeyboardInput()\n\t{','private void KeyboardInput()\n\t{\n\t\tif (OmniSafeTouchPolicy.Active) return;'))
    add('EncounterUi.cs',('private void KeyboardInput()\n\t{','private void KeyboardInput()\n\t{\n\t\tif (OmniSafeTouchPolicy.Active) return;'), *REPLACEMENTS['EncounterUi.cs'])
    for rel,pairs in REPLACEMENTS.items():
        if rel!='EncounterUi.cs': add(rel,*pairs)
    add('Window.cs',('private void DelayedButtonFocus()\n\t{','private void DelayedButtonFocus()\n\t{\n\t\tif (OmniSafeTouchPolicy.Active) return;'),('private void RecoverButtonFocus()\n\t{','private void RecoverButtonFocus()\n\t{\n\t\tif (OmniSafeTouchPolicy.Active) return;'))
    add('Assets/Scripts/Managers/ButtonManager.cs',('if (!enabled || btn == null || EventSystem.current == null || !btn.gameObject.activeInHierarchy) return;','if (OmniSafeTouchPolicy.Active || !enabled || btn == null || EventSystem.current == null || !btn.gameObject.activeInHierarchy) return;'))
    add('UiFocusManager.cs',('private void Update()\n\t{','private void Update()\n\t{\n\t\tif (OmniSafeTouchPolicy.Active) return;'))
    add('MainMenu.cs', ('AndroidPerformanceSettings.ConfigureMenuCamera(menuCamera != null ? menuCamera.camera : null);','AndroidPerformanceSettings.ConfigureMenuCamera(menuCamera != null ? menuCamera.camera : null);\n\t\tOmniBonkAndroidLobby.Attach(this);'))
    add('AndroidModsMenu.cs', ('private bool open;','private bool open;\n    internal bool IsOpen => open;'))
    # Do not silently overwrite a different local file or partial previous apply.
    new_files=['OmniSafeTouchPolicy.cs','OmniBonkAndroidLobby.cs']
    if any((root/P/n).exists() for n in new_files): raise ValueError('Android port sources already exist; start from clean checkout.')
    if not a.check:
        for path,text in changes: path.write_text(text,encoding='utf-8')
        for n in new_files: shutil.copyfile(Path(__file__).with_name(n),root/P/n)
    print(f'{len(changes)} files and {len(new_files)} new integration sources: '+('check only' if a.check else 'applied'))
if __name__=='__main__':main()
