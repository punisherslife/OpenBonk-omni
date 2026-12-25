from pathlib import Path
import json,sys
plan=json.loads(Path(sys.argv[1]).read_text())
rows=plan["rows"]
targets={
    "Enemy.Damage":4,"Enemy.DamageFromPlayerWeapon":3,
    "Enemy.EnemyDied":5,"MapController.StartNewMap":4,
    "WeaponAttack.SuccessfullySpawnedProjectile":1,
    "GameManager.Update":2,"LevelupScreen.ShowLevelupScreen":2,
    "ChestWindowUi.OpeningFinished":2,"UpgradeButton.SelectUpgrade":1,"ProjectilePoisonFlask.ExplodeFlask":2
}
for target,count in targets.items():
    relevant=[r for r in rows if r.get("target")==target]
    assert len(relevant)==count,(target,len(relevant))
    assert all(r["status"].startswith("candidate-") for r in relevant),(target,relevant)
    print("PASS exact native target:",target,len(relevant))
print("Verified",sum(targets.values()),"original handler bindings in",len(targets),"critical gameplay groups.")

for r in rows:
    if r["status"].startswith("manual-"):
        print("REMAINING",r.get("target"),r["handler"],r["status"])

from collections import Counter
manual=Counter(r.get("target","")+"|"+r["handler"] for r in rows if r["status"].startswith("manual-"))
review=json.loads(Path(__file__).with_name("ManualNativeBindings.json").read_text())
expected=Counter({k:v["count"] for k,v in review.items()})
assert manual==expected,{"unclassified":dict(manual-expected),"missing":dict(expected-manual)}
assert plan["stats"]["handlerCount"]==plan["stats"]["sourceCandidates"]+sum(manual.values())
print("All",len(rows),"original handler declarations classified: ordinary wrapper candidates or reviewed native replacements. Not Unity runtime verification.")
