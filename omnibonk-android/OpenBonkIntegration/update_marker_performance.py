#!/usr/bin/env python3
"""OB37.9 native map marker raster fallback and allocation-only host sampling."""
from pathlib import Path
import argparse, shutil, time
from update_map import MINIMAP, ARROW, BOSS_ARROW
from update_enemy_sync import ROOT, OMNI, patch

EXT = OMNI/'Extensions/Enemy.cs'
QUANT = OMNI/'Helpers/Quantizer.cs'
ENEMY = OMNI/'Services/EnemyManagerService.cs'
HELPER = ROOT/'ObVisibleMapArrow.cs'
SHADER = Path('Assets/Resources/OmniBonk/MapArrow.shader')

HELPER_SOURCE = '''using UnityEngine;
using UnityEngine.Rendering;

// Only native directional markers use this path. No new camera, Canvas,
// polling, asset searches, readback or per-frame geometry allocations.
internal static class ObVisibleMapArrow
{
    private static Mesh mesh;
    private static Shader shader;
    private static bool warned;

    private static Mesh GetMesh()
    {
        if (mesh != null) return mesh;
        // Tip +Z, matching the original north-facing direction convention.
        mesh = new Mesh { name = "OmniBonk directional marker" };
        mesh.vertices = new[] {
            new Vector3(0f,0f,.5f), new Vector3(-.44f,0f,-.5f),
            new Vector3(0f,0f,-.22f), new Vector3(.44f,0f,-.5f)
        };
        mesh.triangles = new[] {0, 1, 2, 0, 2, 3};
        mesh.RecalculateBounds();
        mesh.UploadMeshData(true);
        return mesh;
    }

    internal static MeshRenderer Create(Transform root, MeshRenderer original,
        Camera camera, Transform playerIcon, Color color, out Material owned)
    {
        owned = null;
        if (root == null || original == null || camera == null) return null;
        if (shader == null) shader = Resources.Load<Shader>("OmniBonk/MapArrow");
        if (shader == null || !shader.isSupported)
        {
            if (!warned) { warned = true; Debug.LogWarning("[OB37.9 map] arrow shader unavailable; native marker preserved"); }
            return null;
        }
        // Keep the original marker's size when plausible. Bound corrupt or
        // flattened imported bounds to a readable fraction of the existing map.
        Vector3 bounds = original.bounds.size;
        float size = Mathf.Clamp(Mathf.Max(bounds.x, Mathf.Max(bounds.y, bounds.z)),
            camera.orthographicSize * .05f, camera.orthographicSize * .12f);
        Vector3 parentScale = root.lossyScale;
        if (Mathf.Abs(parentScale.x) < .00001f || Mathf.Abs(parentScale.z) < .00001f) return null;
        var marker = new GameObject("OmniBonk visible direction");
        marker.transform.SetParent(root, false);
        marker.transform.localScale = new Vector3(size / parentScale.x, 1f, size / parentScale.z);
        marker.layer = original.gameObject.layer;
        if ((camera.cullingMask & (1 << marker.layer)) == 0 && playerIcon != null &&
            (camera.cullingMask & (1 << playerIcon.gameObject.layer)) != 0)
            marker.layer = playerIcon.gameObject.layer;

        // Native marker plane is 20 world units below the top-down camera.
        // Adjust only if that depth is actually outside its clipping planes.
        float margin = Mathf.Min(.1f, (camera.farClipPlane-camera.nearClipPlane)*.25f);
        float depth = Mathf.Clamp(20f,camera.nearClipPlane+margin,camera.farClipPlane-margin);
        marker.transform.localPosition = root.InverseTransformVector(Vector3.up*(20f-depth));
        marker.AddComponent<MeshFilter>().sharedMesh = GetMesh();
        var renderer = marker.AddComponent<MeshRenderer>();
        owned = new Material(shader) { name = "OmniBonk direction", enableInstancing = false };
        owned.SetColor("_Color", new Color(color.r,color.g,color.b,1f));
        renderer.sharedMaterial = owned;
        renderer.shadowCastingMode = ShadowCastingMode.Off;
        renderer.receiveShadows = false;
        renderer.allowOcclusionWhenDynamic = false;
        renderer.lightProbeUsage = LightProbeUsage.Off;
        renderer.reflectionProbeUsage = ReflectionProbeUsage.Off;
        renderer.enabled = original.enabled;
        original.enabled = false;
        return renderer;
    }
}
'''

SHADER_SOURCE = '''Shader "Hidden/OmniBonk/MapArrow"
{
    Properties { _Color ("Color", Color) = (1,1,1,1) }
    SubShader
    {
        Tags { "Queue"="Overlay" "RenderType"="Opaque" }
        Cull Off
        ZTest Always
        ZWrite Off
        Blend One Zero
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            fixed4 _Color;
            float4 vert(float4 vertex : POSITION) : SV_POSITION { return UnityObjectToClipPos(vertex); }
            fixed4 frag() : SV_Target { return fixed4(_Color.rgb, 1); }
            ENDCG
        }
    }
}
'''

def minimap(text):
    old='''    arrow.transform.SetParent(null);
    arrow.gameObject.SetActive(true);'''
    new='''    arrow.transform.SetParent(null);
    arrow.ObInstallVisibleRenderer(minimapCamera, playerIcon);
    arrow.gameObject.SetActive(true);'''
    return patch(text,old,new,'native target raster marker')

def arrow(text):
    old='''\t\tprivate void OnDestroy()'''
    new='''        private bool obRaster;

        internal void ObInstallVisibleRenderer(UnityEngine.Camera camera, Transform playerIcon)
        {
            if (material == null || arrowRenderer == null) return;
            Color color = material.HasProperty("_Color") ? material.GetColor("_Color") : Color.red;
            var replacement = ObVisibleMapArrow.Create(transform, arrowRenderer, camera, playerIcon, color, out var owned);
            if (replacement == null) return;
            Destroy(material);
            arrowRenderer = replacement;
            material = owned;
            obRaster = true;
            obReported = false;
        }

\t\tprivate void OnDestroy()'''
    text=patch(text,old,new,'target arrow material ownership')
    # Keep the older OB37.8 map anchor intact for cumulative reruns.
    return patch(text, '\t\t\tthis.target = target;', '''\t\t\tthis.target = target;
            if (obRaster && material != null)
            {
                material.SetColor("_Color", new Color(color.r,color.g,color.b,1f));
                return;
            }''', 'target arrow reuse material')


def boss(text):
    old='''\tprivate void Update()
\t{
\t\tUpdateBossArrow();
\t}'''
    new='''    private bool obVisibleMarkerInstalled;

\tprivate void Update()
\t{
        if (!obVisibleMarkerInstalled && MyPlayer.Instance != null &&
            MyPlayer.Instance.minimapCamera != null && meshRenderer != null)
        {
            obVisibleMarkerInstalled = true;
            var camera = MyPlayer.Instance.minimapCamera;
            var controller = camera.GetComponent<Assets.Scripts.Camera.MinimapCamera>();
            var original = meshRenderer.sharedMaterial;
            Color color = original != null && original.HasProperty("_Color") ? original.GetColor("_Color") : Color.red;
            var replacement = ObVisibleMapArrow.Create(transform, meshRenderer, camera,
                controller != null ? controller.playerIcon : null, color, out var owned);
            if (replacement != null)
            {
                if (obMaterial != null) Destroy(obMaterial);
                obMaterial = owned;
                meshRenderer = replacement;
            }
        }
\t\tUpdateBossArrow();
\t}'''
    return patch(text,old,new,'boss shrine raster marker')

def enemy_ext(text):
    old='''        public static EnemySnapshot ToSnapshot(this EnemyModel enemy, double timestamp)'''
    new='''        // The sampled model is scratch only. Never hand it to the wire or
        // to the last-sent cache, whose values must survive later samples.
        internal static void CopyToSample(this Enemy enemy, uint enemyId, EnemyModel sample)
        {
            var transform = enemy.transform;
            var position = transform.position;
            sample.Id = enemyId;
            sample.Position.QuantizedX = Quantizer.Quantize(position.x);
            sample.Position.QuantizedY = Quantizer.Quantize(position.y);
            sample.Position.QuantizedZ = Quantizer.Quantize(position.z);
            sample.Yaw.QuantizedYaw = Quantizer.QuantizeYawValue(transform.eulerAngles.y);
            sample.Hp = enemy.hp;
        }

        public static EnemySnapshot ToSnapshot(this EnemyModel enemy, double timestamp)'''
    return patch(text,old,new,'scratch snapshot quantization')

def quantizer(text):
    old='''            yawDeg = Mathf.Repeat(yawDeg, 360f);
            var res = (ushort)(yawDeg / 360f * ushort.MaxValue);
            return new QuantizedRotation { QuantizedYaw = res };
        }'''
    new='''            return new QuantizedRotation { QuantizedYaw = QuantizeYawValue(yawDeg) };
        }

        [MethodImpl(MethodImplOptions.AggressiveInlining)]
        internal static ushort QuantizeYawValue(float yawDeg)
        {
            yawDeg = Mathf.Repeat(yawDeg, 360f);
            return (ushort)(yawDeg / 360f * ushort.MaxValue);
        }'''
    return patch(text,old,new,'same yaw quantization without allocation')

def enemy_manager(text):
    old='''        private readonly Dictionary<uint, EnemyModel> sampled = [];'''
    new=old+'''
        // Bounded by concurrent enemy high-water mark, not total level spawns.
        // Scratch samples never escape this class.
        private readonly Stack<EnemyModel> samplePool = new Stack<EnemyModel>();'''
    text=patch(text,old,new,'host sample pool')
    old='''            sampled.Clear();
            foreach (var (id, enemy) in spawnedEnemies)
            {
                sampled[id] = enemy.ToModel(id);
            }'''
    new='''            foreach (var scratch in sampled.Values) samplePool.Push(scratch);
            sampled.Clear();
            foreach (var (id, enemy) in spawnedEnemies)
            {
                var scratch = samplePool.Count > 0 ? samplePool.Pop() : new EnemyModel();
                enemy.CopyToSample(id, scratch);
                sampled[id] = scratch;
            }'''
    text=patch(text,old,new,'host per-tick scratch samples')
    old='''                selected.Add(candidates[i].Model);'''
    new='''                // Immutable-on-the-wire copy. The previous last-sent snapshot
                // remains intact while all current samples are reused next tick.
                var source = candidates[i].Model;
                var snapshot = new EnemyModel { Id = source.Id, Hp = source.Hp };
                snapshot.Position.QuantizedX = source.Position.QuantizedX;
                snapshot.Position.QuantizedY = source.Position.QuantizedY;
                snapshot.Position.QuantizedZ = source.Position.QuantizedZ;
                snapshot.Yaw.QuantizedYaw = source.Yaw.QuantizedYaw;
                selected.Add(snapshot);'''
    text=patch(text,old,new,'copy selected snapshot only')
    old='''            lastSentEnemies = [];
            lastSentTick = [];
            enemyStreamTick = 0;'''
    new=old+'''
            sampled.Clear();
            samplePool.Clear();
            selected.Clear();
            changed.Clear();
            unchanged.Clear();'''
    return patch(text,old,new,'host pool stage reset')

def changes(root):
    if (root/'Temp/UnityLockfile').exists(): raise ValueError('Close Unity first')
    edits={}
    for rel,fn in ((MINIMAP,minimap),(ARROW,arrow),(BOSS_ARROW,boss),(EXT,enemy_ext),(QUANT,quantizer),(ENEMY,enemy_manager)):
        p=root/rel
        if not p.is_file() or p.is_symlink() or root not in p.resolve().parents:
            raise ValueError(f'Native source missing: {rel}')
        old=p.read_text(encoding='utf-8-sig')
        new=fn(old)
        if old!=new: edits[p]=new
    for rel,source in ((HELPER,HELPER_SOURCE),(SHADER,SHADER_SOURCE)):
        p=root/rel
        if p.is_symlink() or root not in p.resolve().parents: raise ValueError(str(rel))
        if p.exists():
            if p.read_text(encoding='utf-8-sig')!=source: raise ValueError(f'Unexpected file: {rel}')
        else: edits[p]=source
    return edits

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace',type=Path);parser.add_argument('--check',action='store_true')
    a=parser.parse_args();root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check: print(f'OB37.9 marker/performance preflight: {len(edits)} edits.');return
    if not edits: print('OB37.9 marker/performance update already installed.');return
    backup=root.parent/f'omni-marker-performance-backup-{time.time_ns()}'
    created=[]
    for p in edits:
        if p.exists():
            saved=backup/p.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,saved)
        else: created.append(p)
    try:
        for p,s in edits.items():
            p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s,encoding='utf-8')
    except Exception:
        for p in edits:
            if p in created: p.unlink(missing_ok=True)
            else: shutil.copy2(backup/p.relative_to(root),p)
        raise
    print(f'OB37.9 marker/performance installed ({len(edits)} files); backup {backup}')

if __name__=='__main__': main()
