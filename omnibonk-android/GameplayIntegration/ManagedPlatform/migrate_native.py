"""Reviewed native managed conversions. They never touch the original snapshot.
All transformed source anchors and counts are checked to refuse a different revision.
"""
from pathlib import Path
import re, shutil

here=Path(__file__).resolve().parent
def native_migrate(root):
    changes={}
    def change(rel, transform):
        p=root/rel
        src=p.read_text(encoding="utf-8-sig")
        dst=transform(src)
        if dst==src: raise ValueError(f"No native change for {rel}")
        p.write_text(dst)
        changes[rel]=True
    def rep(s,old,new,n=1):
        if s.count(old)!=n: raise ValueError(f"Expected {n} of {old!r}, found {s.count(old)}")
        return s.replace(old,new)
    def strip_imports(s):
        return re.sub(r'^using Il2CppInterop\.[^;]+;\n', '', s, flags=re.M)
    refs={
        'Patches/Inventories/WeaponInventory.cs':4,
        'Patches/Items/EventListenerOwnership.cs':10,
        'Patches/Items/HitItemOwnership.cs':2,
        'Patches/Items/RemoteItemCopies.cs':2,
        'Patches/Enemies/WeaponHitAttribution.cs':2,
        'Patches/Bot/BotInvincibilityPatches.cs':2,
        'Services/PlayerManagerService.cs':6,
    }
    # Count only the original member-access expressions. Native classes are
    # plain reference types and the tokens are never put on the wire.
    for rel,count in refs.items():
        def convert_refs(s):
            s,n=re.subn(r'\b([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*)\.Pointer\b',r'global::OmniBonk.Android.NativeReferenceIdentity.Of(\1)',s)
            if n!=count: raise ValueError(f"{rel}: identity anchor count {n}, expected {count}")
            return s
        change(rel,convert_refs)
    shutil.copyfile(here/'NativeReferenceIdentity.cs',root/'NativeReferenceIdentity.cs')
    shutil.copyfile(here/'NativePoolHelper.cs',root/'Helpers/PoolHelper.cs')
    # Original method uses only ProjectileBase and known native subclasses.
    # Preserve all switch bodies, quantizers, owner selection and delivery.
    def projectiles(s):
        s=rep(s,'Il2CppObjectBase instance, uint? owner','ProjectileBase instance, uint? owner')
        s=rep(s,'Il2CppObjectBase proj, uint? owner','ProjectileBase proj, uint? owner')
        s=rep(s,'IL2CPP.PointerToValueGeneric<ProjectileBase>(proj.Pointer, false, false)','proj')
        s,n=re.subn(r'IL2CPP\.PointerToValueGeneric<(Projectile\w+)>\(proj\.Pointer, false, false\)',r'(\1)proj',s)
        if n!=10: raise ValueError(f"Expected ten projectile subtype casts, got {n}")
        return strip_imports(s)
    change('Services/SynchronizationService.cs',projectiles)
    change('Patches/WeaponAttack.cs',lambda s: rep(s,'Il2CppObjectBase projectile','Assets.Scripts.Inventory__Items__Pickups.Weapons.Projectiles.ProjectileBase projectile').replace('using Il2CppInterop.Runtime.InteropTypes;\n',''))
    change('Scripts/Interactables/InteractableReviver.cs',lambda s: strip_imports(rep(s,'DelegateSupport.ConvertDelegate<Il2CppSystem.Action<Enemy, DamageContainer>>(OnEnemyDied)','OnEnemyDied')))
    def diag(s):
        s=rep(s,'Il2CppInterop.Runtime.IL2CPP.il2cpp_class_get_name(\n                        Il2CppInterop.Runtime.IL2CPP.il2cpp_object_get_class(((Il2CppInterop.Runtime.InteropTypes.Il2CppObjectBase)(object)component).Pointer))','component.GetType().Name')
        return rep(s,'System.Runtime.InteropServices.Marshal.PtrToStringAnsi(type)','type')
    change('Helpers/ReceivedProjectileDiagnostics.cs',diag)
    change('Patches/RigidBody.cs',lambda s: rep(s,'ref Vector3 __result, Transform __instance','ref Vector3 __result, Rigidbody __instance'))
    def unity_objects(s):
        s=rep(s,'Il2CppObjectBase','UnityEngine.Object',5)
        s=rep(s,'IL2CPP.PointerToValueGeneric<UnityEngine.Object>(__result.Pointer, false, false)','__result')
        s,n=re.subn(r'IL2CPP\.PointerToValueGeneric<GameObject>\((__result|result|obj)\.Pointer, false, false\)',r'\1 as GameObject',s)
        if n!=7: raise ValueError(f"Expected seven original native game-object casts, got {n}")
        return strip_imports(s)
    change('Patches/Unity/UnityObject.cs',unity_objects)
    # The original synchronization service also spawns revival coffins via the
    # hooked overload and removes replicated boss orbs. Route these same calls.
    def unity_replay(s):
        s=rep(s,'GameObject.Instantiate(desertGraves[0], position, Quaternion.Euler(-90, 0, 0))','global::OmniBonk.Android.NativeUnityObjects.Instantiate(desertGraves[0], position, Quaternion.Euler(-90, 0, 0))')
        return rep(s,'GameObject.Destroy(orbObj)','global::OmniBonk.Android.NativeUnityObjects.Destroy(orbObj)')
    change('Services/SynchronizationService.cs',unity_replay)

    # Managed delegates are already managed System.Action. GetInvocationList
    # remains and the original per-subscriber exception handling stays intact.
    def plugin(s):
        s=rep(s,'invocationList[i]?.TryCast<Il2CppSystem.Action>()','invocationList[i] as System.Action')
        return strip_imports(rep(s,'GetMapEventsManager()?.mapEvents?.TryCast<MapEventsDesert>()','GetMapEventsManager()?.mapEvents as MapEventsDesert'))
    change('Plugin.cs',plugin)
    # Rewrite only CLR type qualifiers on reviewed non-Steam gameplay source;
    # engine interop, UI assets, Steam and reflection hooks remain separate.
    for p in root.rglob('*.cs'):
        rel=p.relative_to(root).as_posix()
        if 'Steam' in p.name or p.name in ('UnityLocalizedString.cs','UiAssetService.cs'): continue
        s=p.read_text(encoding='utf-8-sig')
        t=re.sub(r'\bIl2CppSystem\.(Collections\.Generic\.|Action\b|Func\b|Random\b)',r'System.\1',s)
        t=t.replace('using Il2CppSystem.Collections.Generic;','using System.Collections.Generic;')
        if t!=s: p.write_text(t);changes[rel]=True
    print('Native reference identity, projectile subtype casts, managed delegate and collection migration:',len(changes),'reviewed source files.')
    return changes
