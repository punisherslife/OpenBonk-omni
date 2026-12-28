"""Regression for source-offset names emitted by HookWeaver; no Unity assets."""
from pathlib import Path
import tempfile
from update_target_scope import EDITS, changes
from update_enemy_sync import ROOT

def fixture(root, suffix=26698, placement=813):
    snippets = {}
    for rel, old, new in EDITS:
        snippets.setdefault(rel, []).append(old)
    for rel, parts in snippets.items():
        path = root/ROOT/rel
        path.parent.mkdir(parents=True, exist_ok=True)
        s = '\n\n'.join(parts)
        if rel.endswith('/Spawning/SpawnPositions.cs'):
            s=s.replace('__ob_native_GetEnemySpawnPosition_813',f'__ob_native_GetEnemySpawnPosition_{placement}')
            s+=f'\nprivate static Vector3 __ob_native_GetEnemySpawnPosition_{placement}(EnemyData enemyData, int attempts, bool useDirectionBias, float maxDistance) {{ return default; }}\n'
        if rel.endswith('/Actors/Enemies/Enemy.cs'):
            s=s.replace('__ob_native_TeleportToPlayer_26698',f'__ob_native_TeleportToPlayer_{suffix}')
            s+=f'\nprivate void __ob_native_TeleportToPlayer_{suffix}() {{ }}\n'
        path.write_text(s)
    return root/ROOT/'Assets/Scripts/Actors/Enemies/Enemy.cs',root/ROOT/'Assets/Scripts/Game/Spawning/SpawnPositions.cs'

def run(suffix,placement):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        enemy,pos=fixture(root,suffix,placement)
        before={p:p.read_bytes() for p in root.rglob('*.cs')}
        edits=changes(root)
        assert len(edits)==8
        assert before=={p:p.read_bytes() for p in root.rglob('*.cs')}
        assert f'__ob_native_TeleportToPlayer_{suffix}();' in edits[enemy]
        assert f'__ob_native_GetEnemySpawnPosition_{placement}(enemyData,' in edits[pos]
        for p,s in edits.items():p.write_text(s)
        assert not changes(root)
        print(f'PASS variant {suffix}/{placement}: strict migration, no writes on preflight and idempotent')
run(26698,813)
run(26699,814)
run(31151,929)
for variant in ('wrong call','ambiguous declaration','modified wrapper'):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);enemy,_=fixture(root,26699)
        s=enemy.read_text()
        if variant=='wrong call':s=s.replace('__ob_native_TeleportToPlayer_26699();','__ob_native_TeleportToPlayer_26698();')
        if variant=='ambiguous declaration':s+='\nprivate void __ob_native_TeleportToPlayer_26698() {}\n'
        if variant=='modified wrapper':s=s.replace('if (__ob_run)\n        __ob_native_TeleportToPlayer_26699();','if (differentGate)\n        __ob_native_TeleportToPlayer_26699();')
        enemy.write_text(s)
        try:
            changes(root)
        except ValueError:
            print('PASS reject '+variant)
        else:
            raise AssertionError('accepted '+variant)
print('6 updater regression scenarios passed')
