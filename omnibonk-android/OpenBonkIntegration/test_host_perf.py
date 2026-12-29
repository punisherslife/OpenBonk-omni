"""OB37.12 reference lookup and timing invariants (no game assets)."""
from pathlib import Path
import tempfile, random
import update_host_perf as hp
from update_marker_performance import projectiles as prior_projectiles

def source_checks():
    here=Path(__file__).parent
    original=here.parent/'UpstreamOmniBonk/plugin'
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        files={
            hp.PROJECTILE:prior_projectiles((original/'Services/ProjectileManagerService.cs').read_text(encoding='utf-8-sig')),
            hp.NETWORK:(original/'Scripts/NetworkHandler.cs').read_text(encoding='utf-8-sig'),
        }
        for rel,s in files.items():
            f=root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
        edits=hp.changes(root)
        assert len(edits)==3
        assert all((root/rel).read_text()==s for rel,s in files.items())
        for f,s in edits.items():f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
        assert not hp.changes(root)
        p=(root/hp.PROJECTILE).read_text()
        assert prior_projectiles(p)==p
        assert 'slot.Count == 1 && slot.Id != 0' in p
        assert 'stored == projectile' in p
        assert p.count('return spawnedProjectile.FirstOrDefault(kv => kv.Value == projectile);')==1
        assert p.count('ObUnindexProjectile(id);')==2
        assert 'obProjectileIndex.Clear();' in p and 'obProjectileInstanceById.Clear();' in p
        print('PASS original native code, current projectile updater, registration/removal/reset, original fallback and idempotence')
        network=(root/hp.NETWORK).read_text()
        for call in ('udpClientService.Poll();','synchronizationService.FlushEnemyDamage();','Helpers.WeaponHitSparks.Flush();','stateBroadcastService.UpdateEnemies();','stateBroadcastService.UpdateProjectiles();','stateBroadcastService.UpdateTumbleWeeds();'):
            assert network.count(call)==files[hp.NETWORK].count(call)==1
        assert network.index('synchronizationService.FlushEnemyDamage();')<network.index('stateBroadcastService.UpdateEnemies();')<network.index('stateBroadcastService.UpdateProjectiles();')
        for field in ('enemyUpdatetickInterval','projectileUpdatetickInterval','lobbyUpdatetickInterval','tumbleWeedUpdateAccumulator'):
            assert network.count(field)==files[hp.NETWORK].count(field)
        timing=(root/hp.TIMING).read_text()
        assert 'frameSum >= 30000.0' in timing and timing.count('Plugin.Log.LogInfo')==1
        assert 'new List' not in timing and 'GetComponents' not in timing and 'Sort(' not in timing
        print('PASS original ticks, ordering and network calls unchanged; bounded aggregate timing only')
        (root/hp.TIMING).write_text('unexpected')
        try: hp.changes(root)
        except ValueError: pass
        else: raise AssertionError('foreign source must not be overwritten')
        print('PASS strict preflight for foreign helper')

class Registry:
    def __init__(self):
        self.live={};self.by_id={};self.unique={};self.fast=0;self.slow=0;self.old_cost=0
    def add(self,i,instance):
        self.live[i]=instance
        if instance is None:return
        self.by_id[i]=instance
        old=self.unique.get(instance)
        self.unique[instance]=(0,old[1]+1) if old else (i,1)
    def remove(self,i):
        self.live.pop(i,None)
        if i not in self.by_id:return
        instance=self.by_id.pop(i);slot=self.unique[instance]
        if slot[1]<=1:self.unique.pop(instance)
        else:self.unique[instance]=(0,slot[1]-1)
    def reset(self):
        self.live.clear();self.by_id.clear();self.unique.clear()
    def lookup(self,instance):
        expected=0
        for i,v in self.live.items():
            self.old_cost+=1
            if v==instance:expected=i;break
        slot=self.unique.get(instance) if instance is not None else None
        if slot and slot[1]==1 and slot[0]!=0 and self.live.get(slot[0])==instance:
            self.fast+=1;actual=slot[0]
        else:
            self.slow+=1;actual=next((i for i,v in self.live.items() if v==instance),0)
        assert actual==expected

def lookup_checks():
    r=Registry();rng=random.Random(12)
    # Typical host: 500 live projectiles, 5k reference lookups/removals/respawns.
    for i in range(1,501):r.add(i,i)
    for i in range(1001,6001):
        p=rng.choice(list(r.live.values()));r.lookup(p)
        k=next(k for k,v in r.live.items() if v==p);r.remove(k);r.add(i,i)
    assert r.fast==5000 and r.slow==0
    print(f'PASS 5,000 unique-instance operations: {r.old_cost:,} modeled linear comparisons replaced by indexed lookup')
    # Explicit alias, destroyed/null, stale identity and reset paths.
    r.add(7001,88);r.add(7002,88);r.lookup(88);r.remove(7001);r.lookup(88)
    r.remove(7002);r.lookup(88);r.add(7003,88);r.lookup(88)
    r.add(7004,None);r.lookup(None);r.remove(7004);r.lookup(None)
    for i in range(8000,12000):
        if i%150==0:r.reset()
        if r.live and rng.random()<.45:r.remove(rng.choice(list(r.live)))
        obj=rng.choice([None,1,2,3,rng.randrange(1,80)])
        r.add(i,obj);r.lookup(obj);r.lookup(rng.randrange(1,80))
    print('PASS aliases, null/missing objects, pooled re-registration, stage resets and randomized fallback equivalence')

if __name__=='__main__':
    source_checks();lookup_checks()
