#!/usr/bin/env python3
"""Stage all verified source candidates into a NEW isolated OpenBonk checkout.
No game assets, no signing, no APK, no public artifact. The Android compile
guard deliberately remains to prevent a false successful multiplayer build.
"""
import argparse, hashlib, json, shutil, subprocess
from pathlib import Path
REV='6442264a1cee71f5057ecf1aca5fbb09e8c396e1'
ROOT='unity/OpenBonk/Assets/Scripts/Assembly-CSharp'
def assemble(repo,native,wrappers,deps):
    assert subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()==REV
    root=repo/ROOT;target=root/'OmniBonkAndroid'
    if target.exists():raise ValueError("OmniBonk already staged; use a new isolated checkout")
    assert '#error Android OmniBonk gameplay migration incomplete' in (native/'Plugin.cs').read_text()
    edits=[]
    for p in wrappers.rglob('*.cs'):
        rel=p.relative_to(wrappers);dest=root/rel
        if not dest.is_file() or dest.is_symlink():raise ValueError(f'Native target missing: {rel}')
        edits.append((p,dest))
    # Preserve public .meta GUIDs; only overlay reviewed native C# sources.
    for source,dest in edits:shutil.copyfile(source,dest)
    shutil.copytree(native,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    # Build inputs are separately rooted; do not overwrite existing project
    # package DLLs. A real AssetRipper workspace must verify duplicated assembly
    # identities before Unity compilation. Preserve exact dependency checksums.
    dependency_target=repo/'unity/OpenBonk/Assets/Plugins/OmniBonkAndroid'
    if dependency_target.exists():raise ValueError("Dependency overlay exists")
    dependency_target.mkdir(parents=True)
    assemblies=[]
    for dll in sorted(deps.glob('*.dll')):
        if dll.name=='OmniBonk.Android.Dependencies.dll':continue
        shutil.copyfile(dll,dependency_target/dll.name)
        assemblies.append({'name':dll.name,'sha256':hashlib.sha256(dll.read_bytes()).hexdigest()})
    required={'OmniBonk.Common.dll','OmniBonk.Direct.dll','LiteNetLib.dll','Microsoft.Extensions.DependencyInjection.dll','Microsoft.Extensions.DependencyInjection.Abstractions.dll'}
    assert required.issubset({a['name'] for a in assemblies})
    # Conservative development-only AOT retention for reflection-based native
    # field access. Trim only after actual IL2CPP/gameplay validation.
    link=repo/'unity/OpenBonk/Assets/OmniBonkAndroidDevelopmentLink.xml'
    link.write_text('<linker>\n  <assembly fullname="Assembly-CSharp" preserve="all"/>\n  <assembly fullname="OmniBonk.Common" preserve="all"/>\n  <assembly fullname="OmniBonk.Direct" preserve="all"/>\n  <assembly fullname="Microsoft.Extensions.DependencyInjection" preserve="all"/>\n  <assembly fullname="Microsoft.Extensions.DependencyInjection.Abstractions" preserve="all"/>\n</linker>\n')
    report={'source_files_overlaid':len(edits),'native_omnibonk_sources':len(list(target.rglob('*.cs'))),'dependency_assemblies':assemblies,'release_blocked':True}
    (repo/'OMNIBONK-PRIVATE-DEVELOPMENT.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ['checkout','native','wrappers','dependencies']:p.add_argument(arg,type=Path)
    a=p.parse_args();assemble(a.checkout.resolve(),a.native.resolve(),a.wrappers.resolve(),a.dependencies.resolve())
