#!/usr/bin/env python3
"""Rewrite only explicitly reviewed native game engine read/spawn/destroy sites."""
from pathlib import Path
import argparse, json, subprocess
REV="6442264a1cee71f5057ecf1aca5fbb09e8c396e1"
def apply(repo,check):
    assert subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()==REV
    root=repo/'unity/OpenBonk/Assets/Scripts/Assembly-CSharp'
    manifest=json.loads(Path(__file__).with_name('NativeEngineReads.json').read_text())+json.loads(Path(__file__).with_name('NativeUnityObjects.json').read_text())
    changes={}
    for file in manifest:
        p=root/file['path'];s=changes.get(p,p.read_text(encoding='utf-8-sig'))
        for rule in file['rules']:
            old,new,count=rule['old'],rule['new'],rule['count']
            assert s.count(old)==count,(file['path'],old,s.count(old),count)
            s=s.replace(old,new)
        changes[p]=s
    if not check:
        for p,s in changes.items(): p.write_text(s)
    print(f"{'Checked' if check else 'Bound'} {sum(x['count'] for f in manifest for x in f['rules'])} engine read/spawn/destroy sites in {len(changes)} native gameplay files.")
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkout',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args();apply(a.checkout.resolve(),a.check)
