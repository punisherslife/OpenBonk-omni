#!/usr/bin/env python3
"""Update the existing private, already-woven Android Unity workspace.

Fix the replicated enemy spawn null IEnumerator and stale pooled interpolators;
make native minimap teardown safe even after the OmniBonk hook gate is disabled.
No network protocol, game assets, or compile guards are changed.
"""
from pathlib import Path
import argparse
import re
import shutil
import time

ROOT = Path('Assets/Scripts/Assembly-CSharp')
OMNI = ROOT / 'OmniBonkAndroid'
ENEMY = ROOT / 'Assets/Scripts/Actors/Enemies/Enemy.cs'
MINIMAP = ROOT / 'Assets/Scripts/Camera/MinimapCamera.cs'
SYNC = OMNI / 'Services/SynchronizationService.cs'
INTERP = OMNI / 'Scripts/Snapshot/EnemyInterpolator.cs'


def patch(text, old, new, label):
    if text.count(new) == 1:
        return text
    if text.count(old) != 1:
        raise ValueError(f'{label}: expected exactly one matching source anchor')
    return text.replace(old, new, 1)


def enemy_source(text):
    # The reviewed HookWeaver routine has one boolean prefix and no result postfix.
    # Guard the exact generated shape, accepting its source-offset suffix.
    signature = r'(?:private|internal|public)\s+IEnumerator\s+StartTeleporting\(Vector3 toPosition, bool skipStart = false\)\s*\{'
    expected = re.compile(signature + r'\s*if \(!global::OmniBonk\.Android\.AndroidHookGate\.Enabled\)\s*\{\s*return (?P<native>__ob_native_StartTeleporting_\d+)\(toPosition, skipStart\);\s*\}\s*IEnumerator __ob_result = default;\s*bool __ob_run = true;\s*if \(__ob_run\)\s*__ob_run = global::OmniBonk\.Patches\.Enemies\.EnemyPatch\.StartTeleporting_Prefix\(this\);\s*if \(__ob_run\)\s*__ob_result = (?P=native)\(toPosition, skipStart\);(?P<rest>\s*return __ob_result;\s*\})')
    marker = '''
    else
    {
        // OB34: the host owns teleports, but native InitEnemy still passes
        // this routine to StartCoroutine on a client. Never return null.
        // An interrupted pooled enemy may retain a disabled teleport collider.
        if (skipStart) collider.enabled = true;
        __ob_result = System.Array.Empty<object>().GetEnumerator();
    }'''
    if marker in text:
        without = text.replace(marker, '', 1)
        if len(list(expected.finditer(without))) != 1:
            raise ValueError('Enemy: installed wrapper no longer matches reviewed shape')
        return text
    matches = list(expected.finditer(text))
    if len(matches) != 1:
        raise ValueError('Enemy: unexpected generated StartTeleporting wrapper; no files updated')
    match = matches[0]
    return text[:match.start('rest')] + marker + text[match.start('rest'):]


def minimap_source(text):
    # Fix inside the original method, not inside a gated prefix: the outgoing
    # scene can still update after network teardown disables AndroidHookGate.
    match = re.findall(r'private void __ob_native_UpdateArrows_\d+\(\)\s*\{\s*', text)
    if len(match) != 1:
        raise ValueError('Minimap: missing generated native UpdateArrows')
    old = '''    foreach (MinimapArrow arrow in arrowDict.Values)
    {
        Vector3 playerPosition = MyPlayer.Instance.transform.position;
        Vector3 targetPosition = arrow.target.position;'''
    new = '''    // OB34: Unity destroyed objects compare null after scene teardown,
    // even when the network hook gate is no longer active.
    if (MyPlayer.Instance == null || minimapCamera == null) return;
    foreach (MinimapArrow arrow in arrowDict.Values)
    {
        if (arrow == null) continue;
        if (arrow.target == null)
        {
            if (arrow.gameObject.activeSelf) arrow.gameObject.SetActive(false);
            continue;
        }
        Vector3 playerPosition = MyPlayer.Instance.transform.position;
        Vector3 targetPosition = arrow.target.position;'''
    return patch(text, old, new, 'Minimap native arrow target')


def synchronization_source(text):
    old = '            var interpolator = enemy.gameObject.AddComponent<EnemyInterpolator>();\n            interpolator.Initialize(enemy);'
    new = '''            // OB34: enemies return to a GameObject pool. Reuse exactly one
            // interpolator so stale components cannot process the old enemy.
            var interpolator = enemy.GetComponent<EnemyInterpolator>();
            if (interpolator == null)
                interpolator = enemy.gameObject.AddComponent<EnemyInterpolator>();
            interpolator.Initialize(enemy);'''
    return patch(text, old, new, 'SynchronizationService pooled enemy spawn')


def interpolator_source(text):
    old = '''        private void OnEnable()
        {
            EnemyInterpolatorManager.Register(this);
        }

        private void OnDisable()
        {
            EnemyInterpolatorManager.Unregister(this);
        }'''
    new = '''        private void OnEnable()
        {
            // OB34: native pooling may activate before this life is initialized.
            // Register only once Initialize has attached a fresh owner.
            if (enemy != null) EnemyInterpolatorManager.Register(this);
        }

        private void OnDisable()
        {
            EnemyInterpolatorManager.Unregister(this);
            snapshotsBuffer.Clear();
            LastSnapshotAt = -1f;
            enemy = null;
        }'''
    text = patch(text, old, new, 'EnemyInterpolator pool lifecycle')
    old = '''        public void Initialize(Enemy enemy)
        {
            this.enemy = enemy;'''
    new = '''        public void Initialize(Enemy enemy)
        {
            snapshotsBuffer.Clear();
            LastSnapshotAt = -1f;
            this.enemy = enemy;'''
    text = patch(text, old, new, 'EnemyInterpolator.Initialize')
    old = '''            if (!HasEnoughSnapshots())
                return;'''
    new = '''            if (enemy == null || !HasEnoughSnapshots())
                return;'''
    return patch(text, old, new, 'EnemyInterpolator.Tick')


def changes(workspace):
    if (workspace / 'Temp/UnityLockfile').exists():
        raise ValueError('Close Unity before updating the workspace')
    edits = {}
    for rel, transform in ((ENEMY, enemy_source), (MINIMAP, minimap_source),
                           (SYNC, synchronization_source), (INTERP, interpolator_source)):
        file = workspace / rel
        if not file.is_file() or file.is_symlink():
            raise ValueError(f'Missing/ambiguous native source: {file}')
        text = file.read_text(encoding='utf-8-sig')
        updated = transform(text)
        if updated != text:
            edits[file] = updated
    return edits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    root = args.workspace.expanduser().resolve()
    edits = changes(root)
    if args.check:
        print(f'Enemy sync preflight passed ({len(edits)} source files). No files written.')
        return
    if not edits:
        print('Enemy sync update already installed.')
        return
    backup = root.parent / f'omni-enemy-sync-backup-{time.time_ns()}'
    for file in edits:
        saved = backup / file.relative_to(root)
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, saved)
    try:
        for file, text in edits.items():
            file.write_text(text, encoding='utf-8')
    except Exception:
        for file in edits:
            shutil.copy2(backup / file.relative_to(root), file)
        raise
    print(f'Enemy sync upgraded ({len(edits)} source files). Backup: {backup}')


if __name__ == '__main__':
    main()
