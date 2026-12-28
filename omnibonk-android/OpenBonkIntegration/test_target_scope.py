"""Compile the actual installed placement and rigidbody patches against game doubles."""
from pathlib import Path
import tempfile, subprocess, shutil, sys
from update_target_scope import changes
from update_enemy_sync import ROOT, OMNI
w=Path(sys.argv[1]).resolve()
assert not changes(w), 'install target scope first'
here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as work:
 p=Path(work)
 for f in ('SpawnPositions.cs','RigidBody.cs'):
  shutil.copyfile(w/OMNI/'Patches'/f,p/f)
 shutil.copyfile(here/'TargetScopeFixture.cs.txt',p/'Program.cs')
 (p/'T.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net8.0</TargetFramework><OutputType>Exe</OutputType><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>')
 subprocess.run(['dotnet','run','-c','Release','-p:NuGetAudit=false'],cwd=p,check=True)
subprocess.run([sys.executable,str(here/'test_target_switch.py'),str(w/OMNI/'Scripts/Enemies/TargetSwitcher.cs')],check=True)
