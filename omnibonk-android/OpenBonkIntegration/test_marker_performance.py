"""Regression of OB37.10 source migration plus equivalent multiplayer stream models."""
from pathlib import Path
import tempfile, random, math, struct
import update_map as previous
import update_marker_performance as current
from test_map_upgrade import fixture

# Review the existing cumulative updater against the actual prior native sources.
def checks(native_arrow, native_boss, prepared):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); fixture(root)
        (root/current.ARROW).write_text(native_arrow)
        (root/current.BOSS_ARROW).write_text(native_boss)
        for rel,source in ((current.EXT,'Extensions/Enemy.cs'),(current.QUANT,'Helpers/Quantizer.cs'),(current.ENEMY,'Services/EnemyManagerService.cs'),(current.PROJECTILE,'Services/ProjectileManagerService.cs'),(current.PROJECTILE_EXT,'Extensions/ProjectileBase.cs'),(current.STREAM,'Services/StateBroadcastService.cs')):
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text((prepared/source).read_text(encoding='utf-8-sig'))
        for p,s in previous.changes(root).items(): p.write_text(s)
        desired={p:p.read_text() for p in root.rglob('*.cs')}
        edits=current.changes(root)
        assert len(edits)==11
        assert desired=={p:p.read_text() for p in root.rglob('*.cs')}
        for p,s in edits.items():p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
        assert not current.changes(root)
        assert not previous.changes(root), 'previous cumulative map updater must remain idempotent'
        assert (root/previous.FULL).read_text()==desired[root/previous.FULL]
        assert (root/previous.FOG).read_text()==desired[root/previous.FOG]
        assert (root/previous.SYNC).read_text()==desired[root/previous.SYNC]
        print('PASS 11 edits, prior map updater and OB37.10 idempotence; fog and networking unchanged')
        arrow=(root/current.ARROW).read_text()
        boss=(root/current.BOSS_ARROW).read_text()
        helper=(root/current.HELPER).read_text()
        shader=(root/current.SHADER).read_text()
        assert 'arrowRenderer = replacement;' in arrow and 'Destroy(material);' in arrow and 'obRaster && material != null' in arrow
        assert 'meshRenderer = replacement;' in boss and 'obVisibleMarkerInstalled' in boss
        assert 'original.sharedMaterial = owned;' in helper and 'return original;' in helper
        assert 'new Mesh' not in helper and 'new GameObject' not in helper
        assert 'original.transform.localScale =' not in helper
        assert 'SetTexture("_MainTex", texture)' in helper and 'SetFloat("_Cutoff", cutoff)' in helper
        assert 'SetColor("_Color", color)' in helper and 'material.SetColor("_Color", color)' in arrow
        assert 'ZTest Always' in shader and 'ZWrite Off' in shader and 'Cull Off' in shader
        assert 'Resources.Load<Shader>("OmniBonk/MapArrow")' in helper
        assert 'clip(texel.a - _Cutoff);' in shader and 'return texel * _Color;' in shader
        assert 'void Update()' not in helper and 'AndroidHookGate' not in helper
        print('PASS original native mesh, texture, UVs, local scale, cutoff and tint preserved; no frame scanning')
        src=(root/current.ENEMY).read_text()
        for token in ('changed.Sort(StalestFirst);','TakeUpTo(changed, MAX_ENEMIES_PER_TICK);','ENEMY_REFRESH_PERIOD_TICKS','lastSentEnemies[model.Id] = model;','return selected;'):
            assert token in src and token in desired[root/current.ENEMY]
        assert 'selected.Add(snapshot);' in src and 'selected.Add(candidates[i].Model);' not in src
        assert 'sampled.Clear();' in src and 'samplePool.Clear();' in src
        print('PASS selection, delta thresholds, stale refresh and last-sent cache unchanged')
        pro=(root/current.PROJECTILE).read_text()
        ext=(root/current.PROJECTILE_EXT).read_text()
        stream=(root/current.STREAM).read_text()
        assert 'HasDelta(previous, current)' in pro and 'obProjectileScratch.Add(current.Id, current);' in pro
        assert 'previousSpawnedProjectilesDelta = obProjectileScratch;' in pro
        assert 'positionDelta > POSITION_THRESHOLD' in pro
        assert 'result.FordwardVector.QuantizedZ = Quantizer.Quantize(forward.z)' in ext
        for line in ('MemoryPackSerializer.Serialize<IGameNetworkMessage>(buildChunk(items, 0))',
                     'MemoryPackSerializer.Serialize<IGameNetworkMessage>(buildChunk(chunk, chunkIndex))',
                     'var itemsPerChunk = Math.Max(1, (MAX_PACKET_SIZE_BYTES - CHUNK_ENVELOPE_HEADROOM_BYTES) / bytesPerItem);',
                     'Transport.SendToAllClients(chunkBytes, deliveryMethod, label);'):
            assert line in stream and line in desired[root/current.STREAM]
        print('PASS projectile thresholds, message serializers, chunk limits and delivery methods retained')
        (root/current.HELPER).write_text('unexpected')
        try: current.changes(root)
        except ValueError: pass
        else: raise AssertionError('must reject unknown helper')
        print('PASS conflicting existing helper safely rejected')

# Synthetic deterministic stream: compare values and order while old returned
# snapshots are held across frames. No claim this is a Unity runtime benchmark.
def stress():
    r=random.Random(23)
    old_sent,new_sent={},{}
    old_tick,new_tick={},{}
    live={i:(0,0,500) for i in range(500)}
    scratch={};pool=[];sent_history=[];alloc=0;baseline=0;wire_alloc=0
    for tick in range(1,601):
        if tick%20==0:
            live.pop(next(iter(live)));live[500+tick]=(10,10,500)
        for i in r.sample(list(live),min(230,len(live))):
            a,b,c=live[i];live[i]=(a+r.randrange(-2,3),b+r.randrange(-2,3),c-r.randrange(0,2))
        baseline+=len(live)*5
        for model in scratch.values():pool.append(model)
        scratch.clear()
        for i,values in live.items():
            if pool:model=pool.pop()
            else:model=[None,None,None];alloc+=3
            model[:]=values;scratch[i]=model
        def choose(samples,last,when):
            for i in list(when):
                if i not in samples:when.pop(i);last.pop(i)
            changed=[];unchanged=[]
            for i,v in samples.items():
                age=tick-when[i] if i in when else 2**63-1
                if i not in last or tuple(v)!=last[i]:changed.append((age,i))
                elif age>=40:unchanged.append((age,i))
            changed.sort(key=lambda x:-x[0]);unchanged.sort(key=lambda x:-x[0])
            selected=changed[:189]
            selected+=unchanged[:max(0,min(189-len(selected),(len(samples)+39)//40))]
            return [(i,tuple(samples[i])) for _,i in selected]
        old=choose(live,old_sent,old_tick);new=choose(scratch,new_sent,new_tick)
        assert old==new
        wire_alloc+=3*len(new)
        for i,v in old:old_sent[i]=v;old_tick[i]=tick
        for i,v in new:new_sent[i]=v;new_tick[i]=tick
        if tick%50==1:sent_history.append((new,tuple(new)))
        assert all(tuple(x)==copy for x,copy in sent_history)
    assert alloc==1500
    assert (alloc+wire_alloc)<baseline/2
    print(f'PASS 600 ticks/500 enemies, identical selected state and ordering, no borrowed samples on wire; modeled model-object allocations {baseline} -> {alloc+wire_alloc}')


def projectile_stress():
    rng=random.Random(67)
    old_previous={};new_previous={};scratch={}
    held=[]
    def changed(a,b):
        # Quantized positions converted to the same world units as HasDelta.
        return math.sqrt(sum(((x-y)*1000.0/32767)**2 for x,y in zip(a[:3],b[:3]))) > .05
    live={i:(0,0,0,1,1,1) for i in range(300)}
    for tick in range(1,501):
        if tick%5==0:
            live.pop(next(iter(live)));live[300+tick]=(10,10,5,0,1,1)
        if tick%100==0:live.clear()
        if tick%100==1:live.update({i:(0,0,0,1,1,1) for i in range(300)})
        for i in rng.sample(list(live),min(120,len(live))):
            a,b,c,d,e,f=live[i];live[i]=(a+rng.randrange(-2,3),b,c,d,e,f)
        items=list(live.items())
        old=[(i,v) for i,v in items if i not in old_previous or changed(old_previous[i],v)]
        old_previous=dict(items)
        scratch.clear();new=[]
        for i,v in live.items():
            scratch[i]=v
            if i not in new_previous or changed(new_previous[i],v):new.append((i,v))
        new_previous,scratch=scratch,new_previous
        scratch.clear()
        assert old==new
        if tick%17==0:held.append((new,tuple(new)))
        assert all(tuple(x)==y for x,y in held)
        # Compare modeled chunk bytes before/after reusing one list. The real
        # MemoryPack calls and size/delivery constants are unchanged in source.
        def pack(seq):return b''.join(struct.pack('<I6h',i,*v) for i,v in seq)
        blob=pack(old);size=max(1,(1000-100)//max(1,len(blob)//max(1,len(old))))
        prior=[pack(old[i:i+size]) for i in range(0,len(old),size)]
        after=[];chunk=[]
        for i in range(0,len(new),size):
            chunk.clear();chunk.extend(new[i:i+size]);after.append(pack(chunk))
        assert prior==after
    print('PASS 500 projectile ticks with spawn/despawn, reset, no movement, retained messages and identical modeled chunks')

if __name__=='__main__':
    from test_map_upgrade import FIXTURE
    here=Path(__file__).resolve().parent
    # Native method anchors mirror the pinned OpenBonk source, not assets.
    native_arrow=FIXTURE[current.ARROW].replace('\t\t\tmaterial =', '\t\t\tthis.target = target;\n\t\t\tmaterial =',1)+'\n\t\tprivate void OnDestroy() {}'
    native_boss=FIXTURE[current.BOSS_ARROW]+'\n\tprivate void Update()\n\t{\n\t\tUpdateBossArrow();\n\t}'
    checks(native_arrow,native_boss,here.parent/'UpstreamOmniBonk/plugin')
    stress()
    projectile_stress()
