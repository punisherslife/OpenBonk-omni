#!/usr/bin/env python3
"""Prepare a local Android Unity source overlay from the current port branch.
This is a developer diagnostic build preparation, NOT a distributable APK.
Run on Linux x64; Unity/AssetRipper/game data are required separately.
"""
import argparse, subprocess, sys
from pathlib import Path
here=Path(__file__).resolve().parent
port=here.parent
fork=port.parent
REV='6442264a1cee71f5057ecf1aca5fbb09e8c396e1'

def main():
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
    out=a.output.expanduser().resolve()
    if out.exists() or out==fork or fork in out.parents:raise ValueError('Choose a new private output folder outside the repository')
    out.mkdir(parents=True)
    checkout=out/'OpenBonk-source'
    def run(*args,cwd=port):
        print('>>>',' '.join(str(x) for x in args),flush=True)
        subprocess.run([str(x) for x in args],cwd=cwd,check=True)
    run('git','worktree','add','--detach',checkout,REV,cwd=fork)
    run('dotnet','build','GameplayIntegration/NativeDependencies/OmniBonk.Android.Dependencies.csproj','-c','Release')
    run('dotnet','build','HookWeaver/HookWeaver.csproj','-c','Release')
    dependencies=port/'GameplayIntegration/NativeDependencies/bin/Release/netstandard2.1'
    weaver=port/'HookWeaver/bin/Release/net8.0/HookWeaver.dll'
    py=sys.executable
    for script in ('OpenBonkIntegration/apply.py','GameplayIntegration/apply_native_coroutines.py','GameplayIntegration/apply_engine_reads.py','GameplayIntegration/apply_native_notifications.py'):
        run(py,script,checkout,'--check')
        run(py,script,checkout)
    prepared=out/'prepared-omnibonk';native=out/'native-candidate';wrappers=out/'native-game-wrappers';exposed=out/'exposed-patches';plan=out/'hook-plan.json'
    run(py,'GameplayIntegration/prepare_original.py',prepared)
    run('dotnet',weaver,checkout/'unity/OpenBonk/Assets/Scripts/Assembly-CSharp',prepared/'Patches',plan,wrappers,exposed)
    run(py,'HookWeaver/verify_critical.py',plan)
    run(py,'GameplayIntegration/finalize_native_candidate.py',prepared,exposed,native)
    run('dotnet',weaver,'--native-syntax',native,dependencies)
    run(py,'GameplayIntegration/assemble_source_overlay.py',checkout,native,wrappers,dependencies)
    run(py,'OpenBonkIntegration/update_skins.py',checkout/'unity/OpenBonk','--check')
    run(py,'OpenBonkIntegration/update_skins.py',checkout/'unity/OpenBonk')
    run(py,'OpenBonkIntegration/update_lobby.py',checkout/'unity/OpenBonk','--check')
    run(py,'OpenBonkIntegration/update_lobby.py',checkout/'unity/OpenBonk','--skip-build')
    run(py,'OpenBonkIntegration/update_log_export.py',checkout/'unity/OpenBonk','--check')
    run(py,'OpenBonkIntegration/update_log_export.py',checkout/'unity/OpenBonk')
    run(py,'OpenBonkIntegration/update_enemy_sync.py',checkout/'unity/OpenBonk','--check')
    run(py,'OpenBonkIntegration/update_enemy_sync.py',checkout/'unity/OpenBonk')
    for script in ('update_chest_hud.py','update_notification_layer.py','update_reward_audio.py','update_microwave_hover.py','update_parity.py','update_target_scope.py','update_gameplay.py'):
        run(py,'OpenBonkIntegration/'+script,checkout/'unity/OpenBonk','--check')
        run(py,'OpenBonkIntegration/'+script,checkout/'unity/OpenBonk')
    run('dotnet',weaver,'--native-access',checkout/'unity/OpenBonk/Assets/Scripts/Assembly-CSharp',dependencies,out/'native-access-report.json')
    print('Private source overlay prepared:',checkout)
    print('Do not publish this development checkout with local game data or APKs.')
    print('Unity build intentionally remains blocked until its native compiler and device tests are completed.')
if __name__=='__main__':main()

