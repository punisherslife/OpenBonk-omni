#!/usr/bin/env python3
"""Update just the Android SafeMenu/lobby source in an existing private checkout.
Preserves compiler fixes and exported game assets. No build, networking or upload.
"""
import argparse, shutil, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
REPLACEMENTS={
    'LevelupScreen.cs': [
        ('if (effects != null) effects.SetActive(encounterType == EEncounter.Levelup || encounterType == EEncounter.Moai);',
         'if (effects != null) OmniSafeTouchPolicy.SetRewardEffect(effects, encounterType == EEncounter.Levelup || encounterType == EEncounter.Moai);'),
    ],
    'EncounterUi.cs': [
        ('particles.SetActive(true);','OmniSafeTouchPolicy.SetRewardEffect(particles, true);'),
    ],
    'Assets/Scripts/Actors/Player/MyPlayer.cs': [
        ('levelupParticles.gameObject.SetActive(true);\n\t\t\tlevelupParticles.Play();',
         'if (OmniSafeTouchPolicy.SetRewardEffect(levelupParticles.gameObject, true)) levelupParticles.Play();'),
    ],
}
FILES=('OmniSafeTouchPolicy.cs','OmniBonkAndroidLobby.cs')

def patch_text(text, pairs, rel):
    for old,new in pairs:
        if text.count(new)==1 and old not in text: continue
        if text.count(old)!=1 or new in text:
            raise ValueError(f'{rel}: expected an unambiguous original reward-effect hook')
        text=text.replace(old,new,1)
    return text

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',type=Path,help='Unity project containing Assets')
    parser.add_argument('--check',action='store_true')
    a=parser.parse_args()
    project=a.project.resolve()
    if (project/'Temp/UnityLockfile').exists():
        raise SystemExit('Close Unity before updating the workspace.')
    root=project/'Assets/Scripts/Assembly-CSharp'
    if not root.is_dir():raise SystemExit('Wrong Unity project path.')
    changes={}
    for rel,pairs in REPLACEMENTS.items():
        path=root/rel
        before=path.read_text(encoding='utf-8-sig')
        after=patch_text(before,pairs,rel)
        if before!=after:changes[path]=after
    for rel in FILES:
        path=root/rel
        before=path.read_text(encoding='utf-8-sig')
        after=(HERE/rel).read_text(encoding='utf-8')
        if before!=after:changes[path]=after
    if a.check:
        print(f'Preflight passed: {len(changes)} files would change.');return
    if not changes:
        print('Already updated.');return
    backup=project.parent/f'omnisafe-backup-{time.time_ns()}'
    for path in changes:
        dest=backup/path.relative_to(root)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,dest)
    try:
        for path,after in changes.items():path.write_text(after,encoding='utf-8')
    except BaseException:
        for path in changes:shutil.copy2(backup/path.relative_to(root),path)
        raise
    print(f'Updated {len(changes)} files, originals backed up at {backup}.')
    print('Run the Unity compiler check before building the APK.')

if __name__=='__main__':main()
