#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.dotnet:$PATH"
repo="$HOME/OpenBonk-omni"
P="$repo/omnibonk-android/OpenBonkIntegration"
W="$HOME/openbonk-build/steam/build/workspace"
cd "$HOME/openbonk-omni-private-source/OpenBonk-source"
test -x .venv/bin/python
test "$(git -C "$repo" branch --show-current)" = omnibonk-android
test -f "$repo/omnibonk-android/Direct/DirectInvite.cs"
git -C "$repo" merge-base --is-ancestor 5a9455d38f63766ca8629972c22c1f8db67a227f HEAD
python3.13 "$P/update_lobby.py" "$W" --check
python3.13 "$P/update_log_export.py" "$W" --check
python3.13 "$P/update_enemy_sync.py" "$W" --check
python3.13 "$P/update_chest_hud.py" "$W" --check
python3.13 "$P/update_notification_layer.py" "$W" --check
python3.13 "$P/update_reward_audio.py" "$W" --check
python3.13 "$P/update_microwave_hover.py" "$W" --check
python3.13 "$P/update_parity.py" "$W" --check
python3.13 "$P/update_lobby.py" "$W"
python3.13 "$P/update_log_export.py" "$W"
python3.13 "$P/update_enemy_sync.py" "$W"
python3.13 "$P/update_chest_hud.py" "$W"
python3.13 "$P/update_notification_layer.py" "$W"
python3.13 "$P/update_reward_audio.py" "$W"
python3.13 "$P/update_microwave_hover.py" "$W"
python3.13 "$P/update_parity.py" "$W"
python3.13 "$P/update_target_scope.py" "$W" --check
python3.13 "$P/update_target_scope.py" "$W"
python3.13 "$P/update_gameplay.py" "$W" --check
python3.13 "$P/update_gameplay.py" "$W"
python3.13 "$P/update_map.py" "$W" --check
python3.13 "$P/update_map.py" "$W"
python3.13 "$P/update_marker_performance.py" "$W" --check
python3.13 "$P/update_marker_performance.py" "$W"
python3.13 "$P/update_popup_animation.py" "$W" --check
python3.13 "$P/update_popup_animation.py" "$W"
python3.13 "$P/update_host_perf.py" "$W" --check
python3.13 "$P/update_host_perf.py" "$W"
python3.13 "$P/update_arrow_plane.py" "$W" --check
python3.13 "$P/update_arrow_plane.py" "$W"
python3.13 "$P/update_solo_layout.py" "$W" --check
python3.13 "$P/update_solo_layout.py" "$W"
grep -q 'OB36' "$W/Assets/AndroidSplitLauncher/SplitDataLauncher.java"
grep -q 'OB36' "$W/Assets/Scripts/Assembly-CSharp/OmniBonkAndroidLobby.cs"
ulimit -n 65536
.venv/bin/python - <<'PY'
import runpy,subprocess,sys,shutil
from pathlib import Path
h=Path.home();r=h/'openbonk-build/steam';e=h/'Unity/Hub/Editor/2023.2.22f1/Editor/Unity'
m=runpy.run_path('tools/build-local-unity-apk.py')
label,script,args=m['stages'](r/'export/ExportedProject',e,r/'lua/libmegabonk_lua.so',r/'build',None,'com.asuka.openbonktest',False,True)[20]
w="import runpy,sys; p=sys.argv[1]; sys.argv=sys.argv[1:]; m=runpy.run_path(p); g=m['main'].__globals__; g.update({k:g[k]+b'-define:OMNIBONK_COMPILE_DIAGNOSTICS\\n-define:OMNIBONK_PRIVATE_TEST_BUILD\\n' for k in ('DEFINES','REWIRED_DEFINES')}); sys.exit(m['main']())"
assert script=='build-unity-runtime.py' and '--embedded' in args and '--include-rewired' in args
import time
out=r/'build'/('runtime-ob37.14-'+str(time.time_ns()))
args[args.index('--build-root')+1]=str(out)
subprocess.run([sys.executable,'-c',w,str(m['TOOLS']/script),*args],check=True)
apk=out/'android/Megabonk-arm64-launcher-test.apk'
print('Private APK:',apk)
downloads=Path('/mnt/c/Users/A7/Downloads')
if downloads.is_dir():
    target=downloads/'OpenBonk-OmniBonk-OB37.14.apk'
    shutil.copy2(apk,target)
    print('Copied to Windows Downloads:',target)
PY
