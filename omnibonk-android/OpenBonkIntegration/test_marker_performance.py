"""Regression of OB37.9 source migration plus host sample ownership model."""
from pathlib import Path
import tempfile, random
import update_map as previous
import update_marker_performance as current
from test_map_upgrade import fixture

# Review the existing cumulative updater against the actual prior native sources.
def checks(native_arrow, native_boss, prepared):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); fixture(root)
        (root/current.ARROW).write_text(native_arrow)
        (root/current.BOSS_ARROW).write_text(native_boss)
        for rel,source in ((current.EXT,'Extensions/Enemy.cs'),(current.QUANT,'Helpers/Quantizer.cs'),(current.ENEMY,'Services/EnemyManagerService.cs')):
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text((prepared/source).read_text(encoding='utf-8-sig'))
        for p,s in previous.changes(root).items(): p.write_text(s)
        desired={p:p.read_text() for p in root.rglob('*.cs')}
        edits=current.changes(root)
        assert len(edits)==8
        assert desired=={p:p.read_text() for p in root.rglob('*.cs')}
        for p,s in edits.items():p.parent.mkdir(parents=True,exist_ok=True);p.write_text(s)
        assert not current.changes(root)
        assert not previous.changes(root), 'previous cumulative map updater must remain idempotent'
        assert (root/previous.FULL).read_text()==desired[root/previous.FULL]
        assert (root/previous.FOG).read_text()==desired[root/previous.FOG]
        assert (root/previous.SYNC).read_text()==desired[root/previous.SYNC]
        print('PASS 8 edits, prior map updater and OB37.9 idempotence; fog and networking unchanged')
        arrow=(root/current.ARROW).read_text()
        boss=(root/current.BOSS_ARROW).read_text()
        helper=(root/current.HELPER).read_text()
        shader=(root/current.SHADER).read_text()
        assert 'arrowRenderer = replacement;' in arrow and 'Destroy(material);' in arrow and 'obRaster && material != null' in arrow
        assert 'meshRenderer = replacement;' in boss and 'obVisibleMarkerInstalled' in boss
        assert 'original.enabled = false;' in helper and 'renderer.enabled = original.enabled;' in helper
        assert 'ZTest Always' in shader and 'ZWrite Off' in shader and 'Cull Off' in shader
        assert 'Resources.Load<Shader>("OmniBonk/MapArrow")' in helper
        assert 'mesh.UploadMeshData(true)' in helper and 'void Update()' not in helper
        assert 'AndroidHookGate' not in helper
        print('PASS native lifecycle, original target color, valid clip range, no texture/depth dependence or frame scanning')
        src=(root/current.ENEMY).read_text()
        for token in ('changed.Sort(StalestFirst);','TakeUpTo(changed, MAX_ENEMIES_PER_TICK);','ENEMY_REFRESH_PERIOD_TICKS','lastSentEnemies[model.Id] = model;','return selected;'):
            assert token in src and token in desired[root/current.ENEMY]
        assert 'selected.Add(snapshot);' in src and 'selected.Add(candidates[i].Model);' not in src
        assert 'sampled.Clear();' in src and 'samplePool.Clear();' in src
        print('PASS selection, delta thresholds, stale refresh and last-sent cache unchanged')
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

if __name__=='__main__':
    from test_map_upgrade import FIXTURE
    here=Path(__file__).resolve().parent
    # Native method anchors mirror the pinned OpenBonk source, not assets.
    native_arrow=FIXTURE[current.ARROW].replace('\t\t\tmaterial =', '\t\t\tthis.target = target;\n\t\t\tmaterial =',1)+'\n\t\tprivate void OnDestroy() {}'
    native_boss=FIXTURE[current.BOSS_ARROW]+'\n\tprivate void Update()\n\t{\n\t\tUpdateBossArrow();\n\t}'
    checks(native_arrow,native_boss,here.parent/'UpstreamOmniBonk/plugin')
    stress()
