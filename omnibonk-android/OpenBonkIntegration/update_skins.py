#!/usr/bin/env python3
"""Port the PC skin correction to existing native OpenBonk OmniBonk source.
Only two source files change; no build, dependencies, networking or game assets.
"""
import argparse, shutil, time
from pathlib import Path

SEND_OLD = """            localPlayer.Character = (uint)character;
            playerManagerService.UpdatePlayer(localPlayer);

            var isHost = IsServerMode() ?? false;

            IGameNetworkMessage message = new SelectedCharacter"""
SEND_NEW = """            localPlayer.Character = (uint)character;
            // Profile skin, not the last hovered skin. Keep the original packet.
            try
            {
                var preferences = SaveManager.Instance.config.preferences;
                var confirmedSkin = DataManager.Instance.GetSkin(character, preferences.GetCharacterSkin(character));
                if (confirmedSkin != null)
                    localPlayer.Skin = confirmedSkin.name;
            }
            catch (Exception ex)
            {
                logger.LogWarning("Could not resolve confirmed Android skin: " + ex.Message);
            }
            playerManagerService.UpdatePlayer(localPlayer);

            var isHost = IsServerMode() ?? false;

            IGameNetworkMessage message = new SelectedCharacter"""
MODEL_OLD = """            var playerRenderer = Model.AddComponent<PlayerRenderer>();
            playerRenderer.SetCharacter(characterData, inventory, Vector3.zero);

            if (!string.IsNullOrEmpty(skin))
            {
                var allSkins = DataManager.Instance.GetSkins(eCharacter);
                SkinData currentSkin = null;
                foreach (var sk in allSkins)
                {
                    if (sk.name == skin)
                    {
                        currentSkin = sk;
                        break;
                    }
                }

                if (currentSkin != null)
                {
                    playerRenderer.SetSkin(currentSkin);
                    var smr = Model.GetComponentInChildren<SkinnedMeshRenderer>();
                    Il2CppFindHelper.RuntimeSetSharedMaterials(smr, playerRenderer.activeMaterials);
                }
            }

            playerRenderer.rendererObject.SetActive(false);"""
MODEL_NEW = """            // Capture the real visible prefab mesh before SetCharacter creates its helper copy.
            var visibleSkinRenderer = Model.GetComponentInChildren<SkinnedMeshRenderer>();
            var playerRenderer = Model.AddComponent<PlayerRenderer>();
            playerRenderer.SetCharacter(characterData, inventory, Vector3.zero);

            try
            {
                var allSkins = DataManager.Instance.GetSkins(eCharacter);
                SkinData currentSkin = null;
                if (!string.IsNullOrEmpty(skin))
                {
                    foreach (var sk in allSkins)
                    {
                        if (sk != null && sk.name == skin)
                        {
                            currentSkin = sk;
                            break;
                        }
                    }
                }

                // An absent or unknown remote skin must not use this phone's local skin.
                if (currentSkin == null && allSkins.Count > 0)
                    currentSkin = DataManager.Instance.GetSkin(eCharacter, 0);

                if (currentSkin != null && visibleSkinRenderer != null)
                {
                    playerRenderer.SetSkin(currentSkin);
                    Il2CppFindHelper.RuntimeSetSharedMaterials(visibleSkinRenderer, playerRenderer.activeMaterials);
                }
            }
            catch (System.Exception ex)
            {
                Plugin.Log.LogWarning("Could not apply remote Android skin: " + ex.Message);
            }

            playerRenderer.rendererObject.SetActive(false);"""
PATCHES = {
    'Services/SynchronizationService.cs': (SEND_OLD, SEND_NEW),
    'Scripts/NetPlayer/NetPlayer.cs': (MODEL_OLD, MODEL_NEW),
}

def patch(text, old, new, name):
    if text.count(new) == 1 and old not in text: return text
    if text.count(old) != 1 or new in text:
        raise ValueError(f'{name}: source shape differs; no files changed')
    return text.replace(old, new, 1)

def update(project, check=False):
    project = project.resolve()
    if (project/'Temp/UnityLockfile').exists():
        raise ValueError('Close Unity before updating the workspace.')
    root = project/'Assets/Scripts/Assembly-CSharp/OmniBonkAndroid'
    if not root.is_dir(): raise ValueError('Expected native OmniBonk Android Unity project.')
    changes = {}
    for rel, (old, new) in PATCHES.items():
        p = root/rel
        if p.is_symlink(): raise ValueError(f'Unexpected symlink: {rel}')
        before = p.read_text(encoding='utf-8-sig')
        after = patch(before, old, new, rel)
        if before != after: changes[p] = after
    if check or not changes:
        print(f'Preflight passed: {len(changes)} files would change.' if check else 'Already updated.')
        return
    backup = project.parent/f'omni-skins-backup-{time.time_ns()}'
    for p in changes:
        b = backup/p.relative_to(root)
        b.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p,b)
    try:
        for p,after in changes.items(): p.write_text(after,encoding='utf-8')
    except BaseException:
        for p in changes: shutil.copy2(backup/p.relative_to(root),p)
        raise
    print(f'Updated {len(changes)} source files; originals backed up at {backup}.')
    print('Run the Unity compiler check before the private APK build.')

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('project',type=Path)
    p.add_argument('--check',action='store_true')
    a=p.parse_args()
    update(a.project,a.check)
