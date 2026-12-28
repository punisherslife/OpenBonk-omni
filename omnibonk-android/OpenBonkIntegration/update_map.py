#!/usr/bin/env python3
"""OB37.8: native map arrow correction in solo and multiplayer; shared fog unchanged."""
from pathlib import Path
import argparse, re, shutil, time
from update_enemy_sync import ROOT, OMNI, MINIMAP, SYNC, patch

FULL = ROOT / 'FullMap.cs'
FOG = OMNI / 'Patches/FullMap.cs'
ARROW = ROOT / 'Assets/Scripts/Camera/MinimapArrow.cs'
BOSS_ARROW = ROOT / 'MinimapArrow.cs'
MINIMAP_PATCH = OMNI / 'Patches/Unity/MinimapCamera.cs'
GATE = 'global::OmniBonk.Android.AndroidHookGate.Enabled'


def render_patch(text, original, multiplayer_only, both_modes, label):
    """Upgrade the exact OB37.5 rendering variant or the original native anchor."""
    if multiplayer_only in text:
        if text.count(multiplayer_only) != 1 or both_modes in text:
            raise ValueError(f'{label}: ambiguous map renderer source')
        return text.replace(multiplayer_only, both_modes, 1)
    return patch(text, original, both_modes, label)


def full_map(text):
    # The desktop prefix redirects MyPlayer.transform in IL2CPP; Android's
    # explicit engine-read bridge does not cover this method. Local movement
    # must not suppress a remote coordinate (or rewrite the local lastPos).
    old = '''\t\tlastPos = MyPlayer.Instance.transform.position;
\t\tfloat half = worldSize * .5f;'''
    new = '''\t\tlastPos = MyPlayer.Instance.transform.position;
\t\tQueueFogCell(worldPos);
\t}
\n\tinternal void QueueOmniBonkPeerFog(Vector3 worldPos)
\t{
\t\tif (fogTexture == null || visitedCords == null || ChallengesTracker.HasChallengeModifier("blind")) return;
\t\tQueueFogCell(worldPos);
\t}
\n\tinternal void FlushOmniBonkPeerFog()
\t{
\t\tif (fogTexture != null && !ChallengesTracker.HasChallengeModifier("blind")) RevealFog();
\t}
\n\tprivate void QueueFogCell(Vector3 worldPos)
\t{
\t\tfloat half = worldSize * .5f;'''
    return patch(text, old, new, 'FullMap per-coordinate fog')


def fog_patch(text):
    old = '''            if (!GameManager.Instance.player.playerInput.CanInput()) return; //Just to wait a bit if not we can reveal not final players positions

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
            }'''
    new = '''            if (__instance == null || GameManager.Instance?.player?.playerInput?.CanInput() != true) return;

            // Already-synchronized positions; no position redirection, new packets,
            // or texture upload per peer. Native visited cells deduplicate repeats.
            foreach (var netPlayer in playerManagerService.GetAllSpawnedNetPlayers())
                if (netPlayer?.Model != null)
                    __instance.QueueOmniBonkPeerFog(netPlayer.Model.transform.position);
            __instance.FlushOmniBonkPeerFog();'''
    return patch(text, old, new, 'FullMap native multiplayer hook')


def minimap_patch(text):
    old = '''            var arrows = __instance.arrowDict;
            return target == null || arrows == null || !arrows.ContainsKey(target);'''
    new = '''            if (__instance == null || target == null) return false;
            var arrows = __instance.arrowDict;
            if (arrows == null) return false;
            if (arrows.TryGetValue(target, out var existing) && existing == null)
                arrows.Remove(target);
            // OpenBonk's native AddArrow already refreshes a live duplicate.
            // Allow that path so a boss marker can become a portal marker.
            return true;'''
    return patch(text, old, new, 'Minimap duplicate arrow handler')


def sync(text):
    return patch(text,
        '''            var cam = GameManager.Instance.player.minimapCamera.GetComponent<MinimapCamera>();
            cam.arrowDict.Clear(); //Prevent sometimes double add for portal arrow''',
        '''            // OB37.5: native AddArrow handles duplicate targets. Do not discard
            // unrelated teammate, boss or portal markers when one boss dies.''',
        'SynchronizationService boss arrow lifetime')


def minimap(text):
    # Keep the older OB34/37 patch anchors intact for cumulative reruns.
    old = 'Vector3 direction = arrow.target.position - transform.position;'
    new = 'Vector3 direction = arrow.target.position - (' + GATE + ' ? minimapCamera.transform.position : transform.position);'
    text = render_patch(text, old, new, 'Vector3 direction = arrow.target.position - minimapCamera.transform.position;', 'Minimap native render-camera center')
    old = 'arrow.transform.position = transform.position + direction.normalized * (minimapCamera.orthographicSize * 0.8f) + Vector3.down * 20f;'
    new = '''arrow.transform.position = (''' + GATE + ''' ? minimapCamera.transform.position : transform.position) + direction.normalized * (minimapCamera.orthographicSize * 0.8f) + Vector3.down * 20f;
        if (''' + GATE + ''' && !arrow.obReported)
        {
            arrow.obReported = true;
            ObReportMarker(arrow.arrowRenderer, minimapCamera, "target");
        }'''
    text = render_patch(text, old, new, new.replace('(' + GATE + ' ? minimapCamera.transform.position : transform.position)', 'minimapCamera.transform.position').replace(GATE + ' && ', ''), 'Minimap native marker placement')
    # The generated AddArrow wrapper is normalized but not all source files are.
    old = '''arrow.Set(target, color);
    arrow.transform.SetParent(null);'''
    new = '''arrow.Set(target, color);
    if (''' + GATE + ''')
        ObPrepareMarker(arrow.arrowRenderer, minimapCamera, playerIcon);
    arrow.transform.SetParent(null);'''
    text = render_patch(text, old, new, new.replace('if (' + GATE + ')\n        ', ''), 'Minimap native arrow renderer')
    text = patch(text, 'OpenBonkMinimapPolicy.Apply(minimapCamera);',
        'obMarkerReports = 0;\n\t\t\tOpenBonkMinimapPolicy.Apply(minimapCamera);', 'Minimap stage diagnostics reset')
    # Helpers are used only on marker creation / first far visibility; no search,
    # replacement mesh, per-frame logs, texture reads or GPU readbacks.
    old = '\t\tpublic void RemoveArrow(Transform transform)'
    new = '''\t\tprivate static int obMarkerReports;
		internal static void ObPrepareMarker(MeshRenderer renderer, UnityEngine.Camera camera, Transform playerIcon)
        {
            if (renderer == null || camera == null) return;
            if ((camera.cullingMask & (1 << renderer.gameObject.layer)) == 0 && playerIcon != null &&
                (camera.cullingMask & (1 << playerIcon.gameObject.layer)) != 0)
                renderer.gameObject.layer = playerIcon.gameObject.layer;
            renderer.forceRenderingOff = false;
            renderer.enabled = true;
        }

        internal static void ObReportMarker(MeshRenderer renderer, UnityEngine.Camera camera, string kind)
        {
            if (obMarkerReports >= 12) return;
            obMarkerReports++;
            if (renderer == null || camera == null)
            { Debug.LogWarning("[OB37.5 map] " + kind + " marker has no renderer or camera"); return; }
            Material mat = renderer.sharedMaterial;
            Shader shader = mat != null ? mat.shader : null;
            Debug.Log("[OB37.5 map] " + kind + " viewport=" + camera.WorldToViewportPoint(renderer.bounds.center) +
                " layer=" + renderer.gameObject.layer + " mask=" + camera.cullingMask +
                " active=" + renderer.gameObject.activeInHierarchy + " enabled=" + renderer.enabled +
                " forcedOff=" + renderer.forceRenderingOff + " shader=" + (shader != null ? shader.name : "missing") +
                " supported=" + (shader != null && shader.isSupported));
        }

\t\tpublic void RemoveArrow(Transform transform)'''
    return patch(text, old, new, 'Minimap bounded render-state check')


def arrow(text):
    old = '''\t\tprivate Material material;
\n\t\tpublic void Set(Transform target, Color color)'''
    new = '''\t\tprivate Material material;
        internal bool obReported;
\n\t\tpublic void Set(Transform target, Color color)'''
    text = patch(text, old, new, 'MinimapArrow diagnostic flag')
    old = '''\t\t\tmaterial = arrowRenderer.material;
\t\t\tmaterial.SetColor("_Color", color);'''
    new = '''\t\t\tif (''' + GATE + ''' && arrowRenderer == null)
                arrowRenderer = GetComponentInChildren<MeshRenderer>(true);
            if (arrowRenderer == null) return;
            material = arrowRenderer.material;
            if (material == null) return;
            // Each arrow already owns a material instance. Avoid the Android
            // marker-instancing render path while preserving its texture/color.
            if (''' + GATE + ''') material.enableInstancing = false;
            material.SetColor("_Color", color);'''
    return render_patch(text, old, new, new.replace(GATE + ' && ', '').replace('if (' + GATE + ') ', ''), 'MinimapArrow native material')


def boss_arrow(text):
    old = '\tpublic MeshRenderer meshRenderer;\n'
    new = '''\tpublic MeshRenderer meshRenderer;
    private bool obPrepared, obReported;
    private Material obMaterial;

    private void OnDestroy()
    {
        if (obMaterial != null) Destroy(obMaterial);
    }
'''
    text = patch(text, old, new, 'Boss arrow per-instance state')
    old = '''\t\tfloat distance = direction.magnitude;
\t\tif (IsVisible())'''
    new = '''\t\tfloat distance = direction.magnitude;
        if (''' + GATE + ''' && !obPrepared && distance > threshold)
        {
            obPrepared = true;
            var camera = player.minimapCamera;
            var controller = camera.GetComponent<Assets.Scripts.Camera.MinimapCamera>();
            Assets.Scripts.Camera.MinimapCamera.ObPrepareMarker(meshRenderer, camera, controller != null ? controller.playerIcon : null);
            // This original prefab's material is shared, so make a private
            // copy only if the Android instancing path is actually enabled.
            if (meshRenderer.sharedMaterial != null && meshRenderer.sharedMaterial.enableInstancing)
            {
                obMaterial = meshRenderer.material;
                if (obMaterial != null) obMaterial.enableInstancing = false;
            }
        }
\t\tif (IsVisible())'''
    text = render_patch(text, old, new, new.replace(GATE + ' && ', ''), 'Boss arrow one-time native renderer setup')
    old = '''\t\ttransform.position = player.minimapCamera.transform.position + direction.normalized * (player.minimapCamera.orthographicSize * 0.8f) + Vector3.down * 20f;'''
    new = old + '''
        if (''' + GATE + ''' && !obReported)
        {
            obReported = true;
            Assets.Scripts.Camera.MinimapCamera.ObReportMarker(meshRenderer, player.minimapCamera, "boss spawner");
        }'''
    # Old is contained in new; patch() checks the full new first.
    return render_patch(text, old, new, new.replace(GATE + ' && ', ''), 'Boss arrow first visible marker diagnostic')


def changes(workspace):
    if (workspace/'Temp/UnityLockfile').exists(): raise ValueError('Close Unity first')
    edits = {}
    for rel, transform in ((FULL, full_map), (FOG, fog_patch), (MINIMAP_PATCH, minimap_patch), (SYNC, sync),
                           (MINIMAP, minimap), (ARROW, arrow), (BOSS_ARROW, boss_arrow)):
        file = workspace/rel
        if not file.is_file() or file.is_symlink() or workspace not in file.resolve().parents:
            raise ValueError(f'Missing/ambiguous native source: {rel}')
        before = file.read_text(encoding='utf-8-sig')
        after = transform(before)
        if before != after: edits[file] = after
    return edits


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path); parser.add_argument('--check', action='store_true')
    args=parser.parse_args(); root=args.workspace.expanduser().resolve(); edits=changes(root)
    if args.check:
        print(f'OB37.8 map preflight passed ({len(edits)} source files). No files written.'); return
    if not edits:
        print('OB37.8 map update already installed.'); return
    backup=root.parent/f'omni-map-backup-{time.time_ns()}'
    for file in edits:
        saved=backup/file.relative_to(root); saved.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(file,saved)
    try:
        for file, source in edits.items(): file.write_text(source, encoding='utf-8')
    except Exception:
        for file in edits: shutil.copy2(backup/file.relative_to(root),file)
        raise
    print(f'OB37.8 map update installed ({len(edits)} source files). Backup: {backup}')

if __name__=='__main__': main()
