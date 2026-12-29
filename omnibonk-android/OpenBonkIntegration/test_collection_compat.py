"""Existing Unity workspace C# collection initializer migration regression."""
from pathlib import Path
import tempfile, re
import update_marker_performance as mp
import update_host_perf as hp

def change_style(source, names, style):
    for name,typ in names.items():
        value = {
          'empty': '[]',
          'target': 'new()',
          'explicit': 'new '+typ+'()',
          'compact': 'new '+typ.replace(', ',',')+'()',
          'initializer': 'new '+typ+' { }',
        }[style]
        source,n=re.subn(r'\b'+name+r' = \[\];',name+' = '+value+';',source)
        if n<1:raise AssertionError(name)
    return source

def check():
    original=Path(__file__).parent.parent/'UpstreamOmniBonk/plugin/Services'
    en=(original/'EnemyManagerService.cs').read_text(encoding='utf-8-sig')
    pr=(original/'ProjectileManagerService.cs').read_text(encoding='utf-8-sig')
    enemies={'sampled':'Dictionary<uint, EnemyModel>','lastSentEnemies':'Dictionary<uint, EnemyModel>','lastSentTick':'Dictionary<uint, long>'}
    projectiles={'previousSpawnedProjectilesDelta':'Dictionary<uint, Projectile>','spawnedProjectile':'ConcurrentDictionary<uint, ProjectileBase>'}
    for style in ('empty','target','explicit','compact','initializer'):
        e=change_style(en,enemies,style);p=change_style(pr,projectiles,style)
        e2=mp.enemy_manager(e);p2=mp.projectiles(p);p3=hp.projectile(p2)
        assert e2==mp.enemy_manager(e2)
        assert p3==hp.projectile(p3)==mp.projectiles(p3)
        assert e2.count('samplePool = new Stack<EnemyModel>()')==1
        assert p3.count('obProjectileScratch = new Dictionary<uint, Projectile>()')==1
        assert p3.count('obProjectileIndex = new Dictionary<int, (uint, int)>()')==1
        for line in e.splitlines():
            if any(name+' =' in line for name in enemies) and line.strip().endswith(';'):
                assert line in e2
        for line in p.splitlines():
            if any(name+' =' in line for name in projectiles) and line.strip().endswith(';'):
                # Nonempty sample assignments are replaced by the prior
                # optimization; original empty initializers are preserved.
                if 'ToDictionary' not in line:assert line in p3
        print('PASS',style,'enemy and projectile declaration/reset; unchanged initialization and idempotence')
    bad=en.replace('sampled = [];','sampled = MakeSomethingElse();',1)
    try:mp.enemy_manager(bad)
    except ValueError:pass
    else:raise AssertionError('Unknown initializer accepted')
    dup=en.replace('        private readonly Dictionary<uint, EnemyModel> sampled = [];','        private readonly Dictionary<uint, EnemyModel> sampled = [];\n        private readonly Dictionary<uint, EnemyModel> sampled = new();')
    try:mp.enemy_manager(dup)
    except ValueError:pass
    else:raise AssertionError('Ambiguous initializer accepted')
    print('PASS unknown and ambiguous source rejected without edits')
if __name__=='__main__':check()
