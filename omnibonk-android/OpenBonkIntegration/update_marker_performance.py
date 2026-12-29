#!/usr/bin/env python3
"""OB37.10 native arrow assets/overlay and allocation-only multiplayer streams."""
from pathlib import Path
import argparse, hashlib, re, shutil, time
from update_map import MINIMAP, ARROW, BOSS_ARROW
from update_enemy_sync import ROOT, OMNI, patch

EXT = OMNI/'Extensions/Enemy.cs'
QUANT = OMNI/'Helpers/Quantizer.cs'
ENEMY = OMNI/'Services/EnemyManagerService.cs'
PROJECTILE = OMNI/'Services/ProjectileManagerService.cs'
PROJECTILE_EXT = OMNI/'Extensions/ProjectileBase.cs'
STREAM = OMNI/'Services/StateBroadcastService.cs'
PREVIOUS_ASSET_HASHES = {
    # The exact OB37.9 vector-only fallback, never an arbitrary user asset.
    'ObVisibleMapArrow.cs': 'dae7eec5fb9323fb0532dd78d20f84e9b7c0249a070d1a2b340c5b5d87d143ab',
    'MapArrow.shader': '9a6be9ed3b942e7bc457a9e6cff1535ad5316c965f64ff3544d349f0da6d1573',
}
HELPER = ROOT/'ObVisibleMapArrow.cs'
SHADER = Path('Assets/Resources/OmniBonk/MapArrow.shader')

HELPER_SOURCE = '''using UnityEngine;

// Do not create a replacement graphic. Use the exact native mesh, texture,
// UVs, local scale, tint and cutoff. Only the marker raster/depth path changes.
internal static class ObVisibleMapArrow
{
    private static Shader shader;
    private static bool warned;
    private static int reports;

    internal static MeshRenderer Create(Transform root, MeshRenderer original,
        UnityEngine.Camera camera, Transform playerIcon, Color color, out Material owned)
    {
        owned = null;
        if (root == null || original == null || camera == null) return null;
        var source = original.sharedMaterial;
        if (source == null) return null;
        if (shader == null) shader = Resources.Load<Shader>("OmniBonk/MapArrow");
        if (shader == null || !shader.isSupported)
        {
            if (!warned) { warned = true; Debug.LogWarning("[OB37.10 map] arrow shader unavailable; native marker preserved"); }
            return null;
        }
        // Keep the source properties explicitly, even across a shader change.
        // No mesh swap, quad/arrow creation, resizing or texture replacement.
        Texture texture = source.HasProperty("_MainTex") ? source.GetTexture("_MainTex") : null;
        float cutoff = source.HasProperty("_Cutoff") ? source.GetFloat("_Cutoff") : .5f;
        owned = new Material(source) { name = source.name + " (Android map overlay)" };
        owned.shader = shader;
        owned.enableInstancing = false;
        owned.renderQueue = 4000;
        if (texture != null) owned.SetTexture("_MainTex", texture);
        owned.SetFloat("_Cutoff", cutoff);
        owned.SetColor("_Color", color);
        original.sharedMaterial = owned;
        original.forceRenderingOff = false;
        original.allowOcclusionWhenDynamic = false;
        if ((camera.cullingMask & (1 << original.gameObject.layer)) == 0 && playerIcon != null &&
            (camera.cullingMask & (1 << playerIcon.gameObject.layer)) != 0)
            original.gameObject.layer = playerIcon.gameObject.layer;
        // A bounded creation-only diagnostic. No GPU readback, logging loop,
        // new camera, Canvas or per-frame work.
        if (reports++ < 12)
        {
            var filter = original.GetComponent<MeshFilter>();
            var mesh = filter != null ? filter.sharedMesh : null;
            Debug.Log("[OB37.10 map] native mesh=" + (mesh != null ? mesh.name : "missing") +
                " verts=" + (mesh != null ? mesh.vertexCount : 0) +
                " meshBounds=" + (mesh != null ? mesh.bounds.ToString() : "none") +
                " texture=" + (texture != null ? texture.name + " " + texture.width + "x" + texture.height : "missing") +
                " cutoff=" + cutoff + " tint=" + color +
                " localScale=" + original.transform.localScale +
                " clip=" + camera.nearClipPlane + ".." + camera.farClipPlane);
        }
        return original;
    }
}
'''

SHADER_SOURCE = '''Shader "Hidden/OmniBonk/MapArrow"
{
    Properties
    {
        _MainTex ("Texture", 2D) = "white" {}
        _Cutoff ("Alpha Cutoff", Range(0,1)) = .5
        _Color ("Color Tint", Color) = (1,1,1,1)
    }
    SubShader
    {
        Tags { "Queue"="Overlay" "RenderType"="TransparentCutout" }
        Blend One OneMinusSrcAlpha
        Cull Off
        ZTest Always
        ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float4 _Color;
            float _Cutoff;
            struct appdata { float4 vertex : POSITION; float2 uv : TEXCOORD0; };
            struct v2f { float4 vertex : SV_POSITION; float2 uv : TEXCOORD0; };
            v2f vert(appdata v)
            {
                v2f o;
                o.vertex = UnityObjectToClipPos(v.vertex);
                o.uv = v.uv;
                return o;
            }
            fixed4 frag(v2f i) : SV_Target
            {
                fixed4 texel = tex2D(_MainTex, i.uv);
                clip(texel.a - _Cutoff);
                return texel * _Color;
            }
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
    from update_map import render_patch
    native = '\t\t\tthis.target = target;'
    previous = '''\t\t\tthis.target = target;
            if (obRaster && material != null)
            {
                material.SetColor("_Color", new Color(color.r,color.g,color.b,1f));
                return;
            }'''
    return render_patch(text, native, previous,
        previous.replace('new Color(color.r,color.g,color.b,1f)', 'color'), 'target arrow native tint')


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

def type_pattern(collection, value):
    return rf'{collection}[ \t]*<[ \t]*uint[ \t]*,[ \t]*{value}[ \t]*>'

def empty_assignment(name, collection, value):
    # The Unity workspace can contain an explicit C# 9 lowering of the
    # upstream collection expression. Accept only the same empty type/value.
    typed=type_pattern(collection,value)
    empty=rf'(?:\[[ \t]*\]|new[ \t]*\([ \t]*\)|new[ \t]+{typed}[ \t]*(?:\([ \t]*\)(?:[ \t]*\{{[ \t]*\}})?|\{{[ \t]*\}}))'
    return rf'{name}[ \t]*=[ \t]*{empty}[ \t]*;'

def append_anchor(text, pattern, suffix, label):
    matches=list(re.finditer(pattern,text,re.M))
    if len(matches)!=1:
        raise ValueError(f'{label}: expected exactly one matching reviewed empty-collection anchor (found {len(matches)})')
    original=matches[0].group(0)
    return patch(text,original,original+suffix,label)

def append_field(text, modifiers, collection, value, name, suffix, label):
    pattern=rf'^[ \t]*{modifiers}[ \t]+{type_pattern(collection,value)}[ \t]+{empty_assignment(name,collection,value)}'
    return append_anchor(text,pattern,suffix,label)


def enemy_manager(text):
    text=append_field(text,r'private[ \t]+readonly','Dictionary','EnemyModel','sampled','''
        // Bounded by concurrent enemy high-water mark, not total level spawns.
        // Scratch samples never escape this class.
        private readonly Stack<EnemyModel> samplePool = new Stack<EnemyModel>();''','host sample pool')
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
    pattern=(r'^[ \t]*'+empty_assignment('lastSentEnemies','Dictionary','EnemyModel')+
             r'\n[ \t]*'+empty_assignment('lastSentTick','Dictionary','long')+
             r'\n[ \t]*enemyStreamTick[ \t]*=[ \t]*0[ \t]*;')
    return append_anchor(text,pattern,'''
            sampled.Clear();
            samplePool.Clear();
            selected.Clear();
            changed.Clear();
            unchanged.Clear();''','host pool stage reset')

def projectile_ext(text):
    old='''            return new Projectile()
            {
                Id = projectileId,
                Position = Quantizer.Quantize(position),
                FordwardVector = Quantizer.Quantize(rotation * Vector3.forward)
            };'''
    new='''            // Projectile already constructs both vector fields. Fill them
            // rather than allocating and immediately discarding two vectors.
            var result = new Projectile { Id = projectileId };
            result.Position.QuantizedX = Quantizer.Quantize(position.x);
            result.Position.QuantizedY = Quantizer.Quantize(position.y);
            result.Position.QuantizedZ = Quantizer.Quantize(position.z);
            var forward = rotation * Vector3.forward;
            result.FordwardVector.QuantizedX = Quantizer.Quantize(forward.x);
            result.FordwardVector.QuantizedY = Quantizer.Quantize(forward.y);
            result.FordwardVector.QuantizedZ = Quantizer.Quantize(forward.z);
            return result;'''
    return patch(text,old,new,'identical projectile vector values without redundant objects')

def projectiles(text):
    text=append_field(text,'private','Dictionary','Projectile','previousSpawnedProjectilesDelta',
        '\n        private Dictionary<uint, Projectile> obProjectileScratch = new Dictionary<uint, Projectile>();\n        private readonly List<Projectile> obProjectileSamples = new List<Projectile>();','reusable projectile dictionary')
    old='''            var currentProjectiles = spawnedProjectile.Select(kv => kv.Value.ToModel(kv.Key)).ToList();

            if (previousSpawnedProjectilesDelta.Count == 0)
            {
                previousSpawnedProjectilesDelta = currentProjectiles.ToDictionary(p => p.Id);
                return currentProjectiles;
            }

            var deltas = new List<Projectile>();

            foreach (var current in currentProjectiles)
            {
                if (!previousSpawnedProjectilesDelta.TryGetValue(current.Id, out var previous) || HasDelta(previous, current))
                {
                    deltas.Add(current);
                }
            }

            previousSpawnedProjectilesDelta = currentProjectiles.ToDictionary(p => p.Id);

            return deltas;'''
    new='''            // Preserve the original two phases: sample every projectile,
            // then compare against the previous sample in enumeration order.
            // Reuse only private containers; emitted models remain immutable.
            obProjectileSamples.Clear();
            foreach (var kv in spawnedProjectile)
                obProjectileSamples.Add(kv.Value.ToModel(kv.Key));
            obProjectileScratch.Clear();
            var deltas = new List<Projectile>();
            foreach (var current in obProjectileSamples)
            {
                obProjectileScratch.Add(current.Id, current);
                if (!previousSpawnedProjectilesDelta.TryGetValue(current.Id, out var previous) || HasDelta(previous, current))
                    deltas.Add(current);
            }
            obProjectileSamples.Clear();
            var completed = previousSpawnedProjectilesDelta;
            previousSpawnedProjectilesDelta = obProjectileScratch;
            obProjectileScratch = completed;
            obProjectileScratch.Clear();
            return deltas;'''
    text=patch(text,old,new,'projectile original two-phase delta with reused containers')
    return append_anchor(text,r'^[ \t]*'+empty_assignment('previousSpawnedProjectilesDelta','Dictionary','Projectile'),
        '\n            obProjectileScratch.Clear();\n            obProjectileSamples.Clear();','projectile stage reset')

def streams(text):
    old='List<EnemyModel> enemies = enemyManagerService.GetAllEnemiesDeltaAndUpdate().ToList();'
    new='''var enemySnapshot = enemyManagerService.GetAllEnemiesDeltaAndUpdate();
            // Serialized synchronously before another sample can clear this list.
            List<EnemyModel> enemies = enemySnapshot as List<EnemyModel> ?? enemySnapshot.ToList();'''
    from update_map import render_patch
    alternate='List<EnemyModel> enemies = [.. enemyManagerService.GetAllEnemiesDeltaAndUpdate()];'
    text=render_patch(text,old,alternate,new,'avoid copying host selected enemy list')
    old='''            SendStreamUpdate(
                projectileManagerService.GetAllProjectilesDeltaAndUpdate().ToList(),'''
    new='''            var projectileSnapshot = projectileManagerService.GetAllProjectilesDeltaAndUpdate();
            SendStreamUpdate(
                projectileSnapshot as List<Projectile> ?? projectileSnapshot.ToList(),'''
    alternate='''            SendStreamUpdate(
                [.. projectileManagerService.GetAllProjectilesDeltaAndUpdate()],'''
    text=render_patch(text,old,alternate,new,'avoid copying projectile delta list')
    old='''            for (int start = 0, chunkIndex = 0; start < items.Count; start += itemsPerChunk, chunkIndex++)
            {
                var count = Math.Min(itemsPerChunk, items.Count - start);
                var chunk = items.GetRange(start, count);'''
    new='''            // Reuse a single temporary chunk list. MemoryPack returns an
            // independent byte array immediately; the transport only sees bytes.
            var chunk = new List<TItem>(Math.Min(itemsPerChunk, items.Count));
            for (int start = 0, chunkIndex = 0; start < items.Count; start += itemsPerChunk, chunkIndex++)
            {
                var count = Math.Min(itemsPerChunk, items.Count - start);
                chunk.Clear();
                for (int i = 0; i < count; i++) chunk.Add(items[start + i]);'''
    return patch(text,old,new,'identical chunk membership and byte serialization')


def changes(root):
    if (root/'Temp/UnityLockfile').exists(): raise ValueError('Close Unity first')
    edits={}
    for rel,fn in ((MINIMAP,minimap),(ARROW,arrow),(BOSS_ARROW,boss),(EXT,enemy_ext),(QUANT,quantizer),(ENEMY,enemy_manager),(PROJECTILE_EXT,projectile_ext),(PROJECTILE,projectiles),(STREAM,streams)):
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
            old = p.read_text(encoding='utf-8-sig')
            if old != source:
                digest = hashlib.sha256(old.encode()).hexdigest()
                if digest != PREVIOUS_ASSET_HASHES.get(p.name):
                    raise ValueError(f'Unexpected file: {rel}')
                edits[p] = source
        else: edits[p]=source
    return edits

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace',type=Path);parser.add_argument('--check',action='store_true')
    a=parser.parse_args();root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check: print(f'OB37.10 native-marker/performance preflight: {len(edits)} edits.');return
    if not edits: print('OB37.10 native-marker/performance update already installed.');return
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
    print(f'OB37.10 native-marker/performance installed ({len(edits)} files); backup {backup}')

if __name__=='__main__': main()
