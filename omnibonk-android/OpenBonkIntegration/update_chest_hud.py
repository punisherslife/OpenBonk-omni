#!/usr/bin/env python3
"""Fix OB35's delayed chest callback and native teammate inventory lookup.

Applies only to an existing private, woven OpenBonk Unity project. No assets,
settings, network messages, or native chest reveal/choice logic are replaced.
"""
from pathlib import Path
import argparse
import re
import shutil
import time

ROOT = Path('Assets/Scripts/Assembly-CSharp')
OMNI = ROOT / 'OmniBonkAndroid'
NATIVE = ROOT / 'ChestWindowUi.cs'
CHEST = OMNI / 'Patches/ChestWindowUI.cs'
CARD = OMNI / 'Scripts/NetPlayer/NetPlayerCard.cs'


def patch(text, old, new, label):
    if text.count(new) == 1:
        return text
    if text.count(old) != 1:
        raise ValueError(f'{label}: expected exactly one matching source anchor')
    return text.replace(old, new, 1)


def chest_source(text):
    # The native OpenButton already hides the real control. Keeping it valid
    # avoids a null dereference from the scheduled ShowOpenButton callback and
    # prevents one pooled/destroyed window's button being restored onto another.
    old = '''        /// <summary>Auto-opens and hides the open button (restored in OnClose_Postfix), unless shared experience.</summary>'''
    new = '''        /// <summary>Auto-opens using the native button action, unless shared experience.</summary>'''
    text = patch(text, old, new, 'Chest Open_Postfix description')
    old = '''        private static TMPro.TextMeshProUGUI infoText;
        private static MyButton openButton;'''
    new = '''        private static TMPro.TextMeshProUGUI infoText;
        // OB36: retain the native per-window open button reference, no static cache.'''
    text = patch(text, old, new, 'Chest native button cache')
    old = '''            if (openButton == null && __instance.b_open != null)
            {
                openButton = __instance.b_open;
            }

            __instance.OpenButton();
            __instance.b_open = null;'''
    new = '''            // Native OpenButton cancels the delayed reveal and hides b_open.
            // Never clear its serialized reference or restore a different window's button.
            __instance.OpenButton();'''
    text = patch(text, old, new, 'Chest auto-open callback')
    old = '''            // FIX #93: restore b_open before the early return below. Unity's == also rejects a destroyed button.
            if (openButton != null)
            {
                __instance.b_open = openButton;
            }

            if (CurrentRoutine == null)'''
    new = '''            // The native button reference was never removed.
            if (CurrentRoutine == null)'''
    text = patch(text, old, new, 'Chest OnClose cached reference')
    old = '''        /// <summary>Clears session statics; a kept <c>openButton</c> would be destroyed next session (#93).</summary>
        internal static void Reset()
        {
            CurrentRoutine = null;
            openButton = null;
            infoText = null;'''
    new = '''        /// <summary>Clears session statics between runs.</summary>
        internal static void Reset()
        {
            CurrentRoutine = null;
            infoText = null;'''
    return patch(text, old, new, 'Chest session reset')


def native_source(text):
    # Method suffixes are generated from source offsets, not stable IDs.
    if len(re.findall(r'private void __ob_native_Open_\d+\(EEncounter encounterType\)', text)) != 1 or len(re.findall(r'private void __ob_native_OnClose_\d+\(\)', text)) != 1:
        raise ValueError('Chest native source not a reviewed woven project')
    old = '''    Invoke(nameof(ShowOpenButton), 0.35f);
    A_Open?.Invoke();'''
    new = '''    // A previous opening must never reveal the button in this new chest.
    CancelInvoke(nameof(ShowOpenButton));
    Invoke(nameof(ShowOpenButton), 0.35f);
    A_Open?.Invoke();'''
    text = patch(text, old, new, 'Chest scheduled reveal')
    old = '''\tprivate void ShowOpenButton()
\t{
\t\tb_open.gameObject.SetActive(true);
\t}'''
    new = '''\tprivate void ShowOpenButton()
\t{
\t\t// The native callback may run during scene/window teardown.
\t\tif (b_open == null || !gameObject.activeInHierarchy) return;
\t\tb_open.gameObject.SetActive(true);
\t}'''
    text = patch(text, old, new, 'Chest delayed reveal guard')
    old = '''    gameObject.SetActive(false);
    MyInputManager.RefreshHorizontalNavigationForChests(false);
    A_Close?.Invoke();'''
    new = '''    CancelInvoke(nameof(ShowOpenButton));
    gameObject.SetActive(false);
    MyInputManager.RefreshHorizontalNavigationForChests(false);
    A_Close?.Invoke();'''
    text = patch(text, old, new, 'Chest close cancels delayed reveal')
    old = '''\tpublic void OpenButton()
\t{
\t\ttry { itemData = ItemUtility.GetRandomChestItem(chestType, PlayerStats.GetStat(EStat.Luck)); }'''
    new = '''\tpublic void OpenButton()
\t{
\t\t// The multiplayer auto-open may precede the normal 0.35-second reveal.
\t\tCancelInvoke(nameof(ShowOpenButton));
\t\ttry { itemData = ItemUtility.GetRandomChestItem(chestType, PlayerStats.GetStat(EStat.Luck)); }'''
    return patch(text, old, new, 'Chest native OpenButton cancels reveal')


def card_source(text):
    old = '''            var originalInventoryHud = Il2CppFindHelper.FindAllGameObjects()
                .FirstOrDefault(go => go.GetComponent<InventoryHud>() != null)?.GetComponent<InventoryHud>();'''
    new = '''            // Native UiManager deliberately hides its HUD during the spawn portal.
            // Search that exact hierarchy including inactive children, once per card.
            var nativeHud = UiManager.Instance != null ? UiManager.Instance.hud : null;
            var originalInventoryHud = nativeHud != null ? nativeHud.GetComponentInChildren<InventoryHud>(true) : null;
            if (originalInventoryHud == null || originalInventoryHud.itemContainerPrefab == null)
            {
                // In case a custom map places it outside the normal HUD tree.
                originalInventoryHud = Object.FindObjectsByType<InventoryHud>(FindObjectsInactive.Include, FindObjectsSortMode.None)
                    .FirstOrDefault(hud => hud != null && hud.itemContainerPrefab != null);
            }'''
    return patch(text, old, new, 'Teammate card native InventoryHud lookup')


def changes(workspace):
    if (workspace / 'Temp/UnityLockfile').exists():
        raise ValueError('Close Unity before updating the workspace')
    edits = {}
    for rel, transform in ((NATIVE, native_source), (CHEST, chest_source), (CARD, card_source)):
        file = workspace / rel
        if not file.is_file() or file.is_symlink():
            raise ValueError(f'Missing/ambiguous native source: {file}')
        before = file.read_text(encoding='utf-8-sig')
        after = transform(before)
        if after != before:
            edits[file] = after
    return edits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    root = args.workspace.expanduser().resolve()
    edits = changes(root)
    if args.check:
        print(f'Chest/HUD preflight passed ({len(edits)} source files). No files written.')
        return
    if not edits:
        print('Chest/HUD update already installed.')
        return
    backup = root.parent / f'omni-chest-hud-backup-{time.time_ns()}'
    for file in edits:
        saved = backup / file.relative_to(root)
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, saved)
    try:
        for file, text in edits.items():
            file.write_text(text, encoding='utf-8')
    except BaseException:
        for file in edits:
            shutil.copy2(backup / file.relative_to(root), file)
        raise
    print(f'Chest/HUD upgraded ({len(edits)} source files). Backup: {backup}')


if __name__ == '__main__':
    main()
