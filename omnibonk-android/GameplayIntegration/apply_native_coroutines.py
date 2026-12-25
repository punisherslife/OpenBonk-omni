#!/usr/bin/env python3
"""Bind original coroutine scope and map hooks to native iterator source.
Only the pinned native source files are edited in a caller-supplied checkout.
Prepare original separately; compile guard still prevents incomplete release.
"""
import argparse, subprocess
from pathlib import Path
import shutil
here=Path(__file__).resolve().parent
REV="6442264a1cee71f5057ecf1aca5fbb09e8c396e1"
hook="global::OmniBonk.Android.NativeCoroutineHooks."
ROOT="unity/OpenBonk/Assets/Scripts/Assembly-CSharp"

def swap(s,old,new):
    if s.count(old)!=1: raise ValueError(f"Native source anchor not unique: {old!r} ({s.count(old)})")
    return s.replace(old,new,1)

def run(repo,check):
    assert subprocess.check_output(['git','-C',str(repo),'rev-parse','HEAD'],text=True).strip()==REV
    root=repo/ROOT
    edits={}
    for name in ['EnemySpecialAttackFollowing','EnemySpecialAttackHitscanMultiple','EnemySpecialAttackManyRandom','EnemySpecialAttackPrefabMulti']:
        p,=root.rglob(name+'.cs')
        src=p.read_text(encoding="utf-8-sig")
        src=swap(src,'private IEnumerator DoAttack()',f'private IEnumerator DoAttack() => {hook}Attack(OmniBonkNativeAttack(), () => enemy);\n\n    private IEnumerator OmniBonkNativeAttack()')
        read='player.transform.position' if name=='EnemySpecialAttackHitscanMultiple' else 'MyPlayer.Instance.transform.position'
        player='player' if name=='EnemySpecialAttackHitscanMultiple' else 'MyPlayer.Instance'
        src=swap(src,read,hook+f'AttackTarget({player}).position')
        edits[p]=src
    p=root/'MapGenerationController.cs'
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'private IEnumerator GenerateMap()\n\t{\n\t\tA_PreGeneration?.Invoke();','private IEnumerator GenerateMap()\n\t{\n\t\t'+hook+'BeforeGenerateMap();\n\t\tA_PreGeneration?.Invoke();')
    s=swap(s,'MapData map = MapController.currentMap;\n\t\tcryptParent.SetActive(false);','MapData map = MapController.currentMap;\n\t\t'+hook+'RegisterMapPrefabs(this, stage, map);\n\t\tcryptParent.SetActive(false);')
    for line in ['Vector3 worldSize = bounds.size;','Vector3 worldSize = proceduralTileGeneration.GetWorldSize();']:
        s=swap(s,line,line+'\n\t\t'+hook+'MapBounds(worldSize);')
    edits[p]=s
    p=root/'MapGenerationFinalBoss.cs'
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'minimapMesh.Set(worldMeshFilter.sharedMesh, stage.fogColor);\n\t\tyield break;', 'minimapMesh.Set(worldMeshFilter.sharedMesh, stage.fogColor);\n\t\t'+hook+'FinalBossBounds();\n\t\tyield break;')
    edits[p]=s
    p=root/'RsgController.cs'
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'A_GenerationFinished?.Invoke(lowestHeight);\n\t}', 'A_GenerationFinished?.Invoke(lowestHeight);\n\t\t'+hook+'CryptGenerated(allPieces, rsgEnd);\n\t}')
    edits[p]=s
    p,=root.rglob('ProjectileBase.cs')
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'if (TryInit(projectileIndex))','if (global::OmniBonk.Android.AndroidHookGate.Enabled) global::OmniBonk.Patches.Projectiles.ProjectileBasePatches.TryInit_Prefix(this);\n\t\t\tif (TryInit(projectileIndex))')
    edits[p]=s
    # Native original synchronization explicitly replays a hit through Enemy.Damage.
    # The desktop proxy publicized this private method. Same assembly access is
    # enough on Android; preserve the exact body and optional weaponDamage flag.
    p,=root.rglob('Enemy.cs')
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'private void Damage(DamageContainer dc, bool weaponDamage = false)','internal void Damage(DamageContainer dc, bool weaponDamage = false)')
    edits[p]=s
    # Native virtual/abstract access must not modify override visibility.
    # These narrowly exposed calls preserve original virtual dispatch.
    p,=root.rglob('ConstantAttack.cs')
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'protected abstract void OnStatUpdate(EStat stat);','protected abstract void OnStatUpdate(EStat stat);\n\t\tinternal void OmniBonkOnStatUpdate(EStat stat) => OnStatUpdate(stat);')
    edits[p]=s
    p,=root.rglob('ItemProjectile.cs')
    s=p.read_text(encoding="utf-8-sig")
    s=swap(s,'protected virtual void ProjectileDone()','internal void OmniBonkProjectileDone() => ProjectileDone();\n\n\tprotected virtual void ProjectileDone()')
    edits[p]=s
    if not check:
        for p,s in edits.items(): p.write_text(s)
    print(f"{'Checked' if check else 'Bound'} 11 native sources, 12 original MoveNext handlers (4 map + 8 attack), native projectile TryInit dispatch, 4 exact target reads.")

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkout',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args();run(a.checkout.resolve(),a.check)
