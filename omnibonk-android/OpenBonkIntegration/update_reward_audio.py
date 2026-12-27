#!/usr/bin/env python3
"""Preserve native level-up audio while suppressing the associated particle burst.
OB35 Android logs show MyPlayer.OnLevelUp playing a disabled AudioSource.
Only the player celebration effect is changed; chest and other menus are untouched.
"""
from pathlib import Path
import argparse, shutil, time
ROOT=Path('Assets/Scripts/Assembly-CSharp')
POLICY=ROOT/'OmniSafeTouchPolicy.cs'
PLAYER=ROOT/'Assets/Scripts/Actors/Player/MyPlayer.cs'
ANCHOR='    private static void RefreshRaycasters()'
HELPER='''    // Keep the native level-up audio source active when it shares the visual
    // particle root. Stop and clear particles before the next render; native
    // OnLevelUp still plays its own audio and stops the effect on its native timer.
    internal static bool SetPlayerLevelupEffect(ParticleSystem particles, AudioSource sound)
    {
        if (particles == null) return false;
        var effect = particles.gameObject;
        if (HideRewardEffects && sound != null &&
            (sound.transform == effect.transform || sound.transform.IsChildOf(effect.transform)))
        {
            effect.SetActive(true);
            foreach (var child in effect.GetComponentsInChildren<ParticleSystem>(true))
                child.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            return false;
        }
        return SetRewardEffect(effect, true);
    }

'''
OLD='if (OmniSafeTouchPolicy.SetRewardEffect(levelupParticles.gameObject, true)) levelupParticles.Play();'
NEW='if (OmniSafeTouchPolicy.SetPlayerLevelupEffect(levelupParticles, levelupSfx)) levelupParticles.Play();'
def patch_policy(text):
    if text.count(HELPER)==1:return text
    if 'SetPlayerLevelupEffect(' in text or text.count(ANCHOR)!=1:raise ValueError('Unknown reward-effect policy source')
    return text.replace(ANCHOR,HELPER+ANCHOR,1)
def patch_player(text):
    if text.count(NEW)==1:return text
    if text.count(OLD)!=1 or NEW in text:raise ValueError('Unknown native MyPlayer OnLevelUp source')
    return text.replace(OLD,NEW,1)
def changes(workspace):
    if (workspace/'Temp/UnityLockfile').exists():raise ValueError('Close Unity before updating the workspace.')
    result={}
    for rel,patch in ((POLICY,patch_policy),(PLAYER,patch_player)):
        path=workspace/rel
        if not path.is_file() or path.is_symlink():raise ValueError(f'Missing source: {rel}')
        old=path.read_text(encoding='utf-8-sig');new=patch(old)
        if old!=new:result[path]=new
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument('workspace',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args();root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check:print(f'Reward audio preflight passed ({len(edits)} source files).');return
    if not edits:print('Reward audio fix already installed.');return
    backup=root.parent/f'omni-reward-audio-backup-{time.time_ns()}'
    for path in edits:
        saved=backup/path.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,saved)
    try:
        for path,text in edits.items():path.write_text(text,encoding='utf-8')
    except Exception:
        for path in edits:shutil.copy2(backup/path.relative_to(root),path)
        raise
    print(f'Reward audio fixed ({len(edits)} sources). Backup: {backup}')
if __name__=='__main__':main()
