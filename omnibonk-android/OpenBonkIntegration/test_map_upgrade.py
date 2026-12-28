"""OB37.8 updater regression. Source and edit invariants only; no Unity assets."""
from pathlib import Path
import tempfile
from update_map import (changes, FULL, FOG, MINIMAP_PATCH, SYNC, MINIMAP, ARROW, BOSS_ARROW, GATE)
from update_parity import arrow_visibility_patch
from update_enemy_sync import minimap_source

FIXTURE = {
    FULL: '''\tprivate void QueueRevealFog(Vector3 worldPos)
\t{
\t\tif (Vector3.Distance(MyPlayer.Instance.transform.position, lastPos) < 1f) return;
\t\tlastPos = MyPlayer.Instance.transform.position;
\t\tfloat half = worldSize * .5f;
\t\tif (worldSize <= 0f || worldPos.x < -half || worldPos.x > half || worldPos.z < -half || worldPos.z > half) return;
\t\tint index = 0;
\t\tif (visitedCords[index]) return;
\t\tvisitedCords[index] = true;
\t\trevealedIndices.Add(index);
\t}''',
    FOG: '''            if (!GameManager.Instance.player.playerInput.CanInput()) return; //Just to wait a bit if not we can reveal not final players positions

            var netPlayers = playerManagerService.GetAllSpawnedNetPlayers();

            foreach (var netPlayer in netPlayers)
            {
                if (netPlayer?.Model != null)
                {
                    // Push and pop in one method, so try/finally (P1-11).
                    playerManagerService.AddGetNetplayerPositionRequest(netPlayer.ConnectionId);
                    try
                    {
                        __instance.QueueRevealFog(netPlayer.Model.transform.position);
                        __instance.RevealFog();
                    }
                    finally
                    {
                        playerManagerService.UnqueueNetplayerPositionRequest();
                    }
                }
            }''',
    MINIMAP_PATCH: '''            var arrows = __instance.arrowDict;
            return target == null || arrows == null || !arrows.ContainsKey(target);''',
    SYNC: '''            var cam = GameManager.Instance.player.minimapCamera.GetComponent<MinimapCamera>();
            cam.arrowDict.Clear(); //Prevent sometimes double add for portal arrow''',
    MINIMAP: '''\t\tprivate void Start()
\t\t{
\t\t\tOpenBonkMinimapPolicy.Apply(minimapCamera);
\t\t}
private void __ob_native_UpdateArrows_3140()
{
    // OB34: Unity destroyed objects compare null after scene teardown,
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
        Vector3 targetPosition = arrow.target.position;
        if (!arrow.gameObject.activeInHierarchy)
        {
            if (distance <= threshold) continue;
            arrow.gameObject.SetActive(true);
        }
        if (distance < threshold)
        {
            arrow.gameObject.SetActive(false);
            continue;
        }
        Vector3 direction = arrow.target.position - transform.position;
        direction.y = 0f;
        float angle = 90f - Mathf.Atan2(direction.z, direction.x) * Mathf.Rad2Deg;
        if (global::OmniBonk.Android.AndroidHookGate.Enabled && arrow.arrowRenderer != null && !arrow.arrowRenderer.enabled)
            arrow.arrowRenderer.enabled = true;
        arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);
        arrow.transform.position = transform.position + direction.normalized * (minimapCamera.orthographicSize * 0.8f) + Vector3.down * 20f;
    }
}
private void __ob_native_AddArrow_4300(Transform target, Color color)
{
    if (arrowDict.TryGetValue(target, out var existing))
    { existing.Set(target, color); return; }
    MinimapArrow arrow = Instantiate(arrowPrefab).GetComponent<MinimapArrow>();
    arrow.Set(target, color);
    arrow.transform.SetParent(null);
    arrow.gameObject.SetActive(true);
    arrowDict.Add(target, arrow);
}
\t\tpublic void RemoveArrow(Transform transform) {}''',
    ARROW: '''\t\tprivate Material material;

\t\tpublic void Set(Transform target, Color color)
\t\t{
\t\t\tmaterial = arrowRenderer.material;
\t\t\tmaterial.SetColor("_Color", color);
\t\t}''',
    BOSS_ARROW: '''\tpublic MeshRenderer meshRenderer;
\tprivate void UpdateBossArrow()
\t{
\t\tfloat distance = direction.magnitude;
\t\tif (IsVisible()) { }
\t\ttransform.position = player.minimapCamera.transform.position + direction.normalized * (player.minimapCamera.orthographicSize * 0.8f) + Vector3.down * 20f;
\t}''',
}

def fixture(root):
    for rel, source in FIXTURE.items():
        file=root/rel; file.parent.mkdir(parents=True,exist_ok=True);file.write_text(source)

def check():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); fixture(root)
        before={p:p.read_bytes() for p in root.rglob('*.cs')}
        edits=changes(root)
        assert len(edits)==len(FIXTURE) and before=={p:p.read_bytes() for p in root.rglob('*.cs')}
        for p,s in edits.items(): p.write_text(s)
        assert not changes(root)
        print('PASS all seven source migrations and idempotent rerun')
        full=(root/FULL).read_text(); peer=full.split('internal void QueueOmniBonkPeerFog(')[1].split('internal void FlushOmniBonkPeerFog(')[0]
        assert 'QueueFogCell(worldPos);' in peer and 'lastPos' not in peer and '"blind"' in peer
        assert full.count('lastPos = MyPlayer.Instance.transform.position;')==1
        fog=(root/FOG).read_text(); assert 'AddGetNetplayerPositionRequest' not in fog and fog.count('FlushOmniBonkPeerFog();')==1
        assert 'QueueOmniBonkPeerFog(netPlayer.Model.transform.position)' in fog
        print('PASS peer-coordinate path independent of local motion; one batched flush and native blind guard')
        mini=(root/MINIMAP).read_text(); assert mini==minimap_source(mini)
        assert 'if (distance <= threshold) continue;\n            arrow.gameObject.SetActive(true);' in mini
        assert 'arrow.gameObject.SetActive(false);\n            continue;' in mini
        assert 'arrow.arrowRenderer.enabled = true;\n        arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);' in mini
        assert 'arrowDict.Clear()' not in (root/SYNC).read_text()
        assert 'existing == null' in (root/MINIMAP_PATCH).read_text()
        print('PASS earlier OB34/OB37 anchors, near/far loop, duplicate refresh, no boss-driven roster clear')
        assert 'camera.cullingMask & (1 << renderer.gameObject.layer)' in mini
        assert 'camera.cullingMask & (1 << playerIcon.gameObject.layer)' in mini
        assert 'obMarkerReports >= 12' in mini and 'WorldToViewportPoint' in mini
        assert 'material.enableInstancing = false' in (root/ARROW).read_text()
        boss=(root/BOSS_ARROW).read_text(); assert 'distance > threshold' in boss and 'Destroy(obMaterial)' in boss
        assert 'meshRenderer.sharedMaterial.enableInstancing' in boss
        print('PASS conditional original-marker renderer correction and bounded diagnostics')
    for defect in ('unfamiliar native fog', 'unfamiliar arrow', 'Unity running'):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);fixture(root)
            if defect=='unfamiliar native fog': (root/FULL).write_text('unexpected')
            elif defect=='unfamiliar arrow': (root/ARROW).write_text('unexpected')
            else: (root/'Temp').mkdir();(root/'Temp/UnityLockfile').touch()
            before={p:p.read_bytes() for p in root.rglob('*.cs')}
            try: changes(root)
            except ValueError: pass
            else: raise AssertionError(defect)
            assert before=={p:p.read_bytes() for p in root.rglob('*.cs')}
            print('PASS rejected '+defect+' without writes')

def check_solo():
    rotation = 'arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);'
    guard = 'if (arrow.arrowRenderer != null && !arrow.arrowRenderer.enabled)\n            arrow.arrowRenderer.enabled = true;\n        ' + rotation
    previous_guard = guard.replace('if (arrow.arrowRenderer', 'if (' + GATE + ' && arrow.arrowRenderer', 1)
    for source in (rotation, previous_guard, guard):
        assert arrow_visibility_patch(source, rotation, guard, 'renderer') == guard
    print('PASS native, OB37.7 and already-upgraded renderer guard')
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); fixture(root)
        file=root/MINIMAP
        file.write_text(arrow_visibility_patch(file.read_text(), rotation, guard, 'renderer'))
        for p,s in changes(root).items(): p.write_text(s)
        desired={p:p.read_text() for p in root.rglob('*.cs')}
        for rel in (MINIMAP, ARROW, BOSS_ARROW):
            assert GATE not in desired[root/rel]
        # Restore the previous exact OB37.5 conditional renderer snippets.
        substitutions={
            MINIMAP: (
                ('Vector3 direction = arrow.target.position - minimapCamera.transform.position;', 'Vector3 direction = arrow.target.position - (' + GATE + ' ? minimapCamera.transform.position : transform.position);'),
                ('arrow.transform.position = minimapCamera.transform.position +', 'arrow.transform.position = (' + GATE + ' ? minimapCamera.transform.position : transform.position) +'),
                ('if (!arrow.obReported)', 'if (' + GATE + ' && !arrow.obReported)'),
                ('    ObPrepareMarker(arrow.arrowRenderer, minimapCamera, playerIcon);', '    if (' + GATE + ')\n        ObPrepareMarker(arrow.arrowRenderer, minimapCamera, playerIcon);'),
            ),
            ARROW: (
                ('if (arrowRenderer == null)\n                arrowRenderer = GetComponentInChildren<MeshRenderer>(true);', 'if (' + GATE + ' && arrowRenderer == null)\n                arrowRenderer = GetComponentInChildren<MeshRenderer>(true);'),
                ('            material.enableInstancing = false;', '            if (' + GATE + ') material.enableInstancing = false;'),
            ),
            BOSS_ARROW: (
                ('if (!obPrepared && distance > threshold)', 'if (' + GATE + ' && !obPrepared && distance > threshold)'),
                ('if (!obReported)', 'if (' + GATE + ' && !obReported)'),
            )
        }
        for rel, pairs in substitutions.items():
            f=root/rel;s=desired[f]
            for a,b in pairs:
                assert s.count(a)==1
                s=s.replace(a,b,1)
            f.write_text(s)
        edits=changes(root)
        assert set(edits) == {root/rel for rel in substitutions}
        for f,s in edits.items():
            assert s==desired[f]
            f.write_text(s)
        assert not changes(root)
        print('PASS prior map migration changes only three native render files; fog and networking untouched')
        assert 'if (!obPrepared && distance > threshold)' in (root/BOSS_ARROW).read_text()
        assert 'if (!obReported)' in (root/BOSS_ARROW).read_text()
        assert 'if (!arrow.obReported)' in (root/MINIMAP).read_text()
        assert 'obMarkerReports >= 12' in (root/MINIMAP).read_text()
        print('PASS solo boss/shrine and target diagnostics retain native thresholds and bounded reports')

if __name__=='__main__':
    check()
    check_solo()
