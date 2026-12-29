#!/usr/bin/env python3
"""OB37 private overlay. Reject unfamiliar source before touching any files."""
from pathlib import Path
from update_enemy_sync import ROOT, OMNI, MINIMAP, SYNC, patch
import argparse, shutil, time

# Match the original host timing but retain the OB37 live-stack identity fix.
# Recognize both the initial upstream source and the previously shipped OB37.4/5.
PICKUP_DELAY_ORIGINAL = '''pickup.readyForPickupTime += 2.0f; //Attempt to compensate for network delay ?

            var netplayId = pickupManagerService.AddSpawnedPickup(pickup);'''
PICKUP_DELAY_PREVIOUS = '''// Respect the native pickupDelay, including zero. Preserve the live stack id.
            var netplayId = pickupManagerService.GetPickupByReference(pickup).Key;
            if (netplayId == 0) netplayId = pickupManagerService.AddSpawnedPickup(pickup);
            if (netplayId == 0) return;
            value = pickup.value;'''
PICKUP_DELAY_CURRENT = '''// Original OmniBonk host pickup fairness delay (OB37.6).
            // A merge updates the same physical drop: do not restart its timer.
            var netplayId = pickupManagerService.GetPickupByReference(pickup).Key;
            if (netplayId == 0)
            {
                netplayId = pickupManagerService.AddSpawnedPickup(pickup);
                if (netplayId == 0) return;
                pickup.readyForPickupTime += 2.0f;
            }
            value = pickup.value;'''

def pickup_delay_patch(text, old, new, label):
    candidates = (old, PICKUP_DELAY_PREVIOUS, new)
    matches = [(anchor, text.count(anchor)) for anchor in candidates if anchor in text]
    if len(matches) != 1 or matches[0][1] != 1:
        raise ValueError(f'{label}: ambiguous or unfamiliar pickup timing source')
    anchor = matches[0][0]
    return text if anchor == new else text.replace(anchor, new, 1)


def arrow_visibility_patch(text, old, new, label):
    # OB37.13 restores the native Quad pitch after the yaw calculation.
    # The later updater installs the helper; do not overwrite that migration.
    final = new.replace('Quaternion.Euler(0f, angle, 0f)',
        'ObNativeArrowPlane.Rotation(arrow.transform, arrow.arrowRenderer, angle, !arrow.obReported)')
    if final in text:
        if text.count(final) != 1 or new in text:
            raise ValueError(f'{label}: ambiguous arrow plane source')
        return text
    # OB37.5 only re-enabled the renderer while multiplayer was active.
    previous = new.replace('if (arrow.arrowRenderer', 'if (global::OmniBonk.Android.AndroidHookGate.Enabled && arrow.arrowRenderer', 1)
    if previous in text:
        if text.count(previous) != 1 or new in text:
            raise ValueError(f'{label}: ambiguous arrow renderer source')
        return text.replace(previous, new, 1)
    return patch(text, old, new, label)


def changes(workspace):
    if (workspace/'Temp/UnityLockfile').exists():
        raise ValueError('Close Unity first')
    edits = {}
    def edit(rel, old, new, apply_patch=patch):
        path = workspace/rel
        if path.is_symlink() or not path.is_file() or workspace not in path.resolve().parents:
            raise ValueError(str(path))
        source = path.read_text(encoding='utf-8-sig')
        updated = apply_patch(edits.get(path, source), old, new, str(rel)+' '+old[:48])
        if updated != source:
            edits[path] = updated

    marker = (workspace/SYNC).read_text(encoding='utf-8-sig')
    if not any(f'[OmniBonk {version}] gameplay started:' in marker for version in ('OB37.2', 'OB37.4', 'OB37.6')):
        edit(SYNC,'var minimapCamera = GameManager.Instance.player.minimapCamera.GetComponent<MinimapCamera>();',
         """Plugin.Log.LogInfo("[OmniBonk OB37] gameplay started: native pickup delay, stack ids, scoped volleys, touch spectating");
            var minimapCamera = GameManager.Instance.player.minimapCamera.GetComponent<MinimapCamera>();""")
    # Preserve every held HP correction; aggregate only the per-enemy messages.
    edit(SYNC, 'private void OnReceivedEnemyMaxHpScaled(EnemyMaxHpScaled scaled)',
         """private int obHeldCount, obAppliedCount;
        private float obNextHpReport;
        private void OnReceivedEnemyMaxHpScaled(EnemyMaxHpScaled scaled)""")
    edit(SYNC,'pendingRescaledHp.Clear();',"""pendingRescaledHp.Clear();
            obHeldCount = obAppliedCount = 0;
            obNextHpReport = 0f;""")
    edit(SYNC,'pendingRescaledHp.Remove(netplayId);',"""pendingRescaledHp.Remove(netplayId);
            obAppliedCount++;""")
    edit(SYNC,'Plugin.Log.LogInfo($"[boss] client got max-HP rescale for id {scaled.Id} ({scaled.Hp:F0}) before its spawn; held.");',
         """obHeldCount++;
                if (UnityEngine.Time.unscaledTime >= obNextHpReport)
                {
                    obNextHpReport = UnityEngine.Time.unscaledTime + 10f;
                    Plugin.Log.LogInfo($"[OB37] HP before spawn: held={obHeldCount}, dequeued={obAppliedCount}, pending={pendingRescaledHp.Count}");
                }""")

    # Native threshold, rotation and radius. A near target must not skip later peers.
    edit(MINIMAP, '''            arrow.gameObject.SetActive(false);
            return;''', '''            arrow.gameObject.SetActive(false);
            continue;''')
    edit(MINIMAP, '''            if (distance > threshold)
                arrow.gameObject.SetActive(true);
            continue;''', '''            if (distance <= threshold) continue;
            arrow.gameObject.SetActive(true);''')

    # Stage transitions can recreate a model after the original StartGame loop.
    edit(OMNI/'Scripts/NetPlayer/NetPlayer.cs','minimapIcon.layer = playerIcon.gameObject.layer;',
         '''minimapIcon.layer = playerIcon.gameObject.layer;
                if (synchronizationService?.HasNetplaySessionStarted() == true &&
                    Plugin.Instance.NetPlayersDisplayer != null)
                    minimapCamera.AddArrow(Model.transform, Plugin.Instance.NetPlayersDisplayer.GetPlayerColor(connectionId));''')
    edit(MINIMAP,'arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);',
         '''if (arrow.arrowRenderer != null && !arrow.arrowRenderer.enabled)
            arrow.arrowRenderer.enabled = true;
        arrow.transform.rotation = Quaternion.Euler(0f, angle, 0f);''', arrow_visibility_patch)

    projectile = OMNI/'Patches/Projectiles/ProjectileBase.cs'
    # The old FIFO enqueued even on melee and failed shots which never read feet.
    edit(projectile, 'playerManagerService.AddProjectileToSpawn(id);',
         '// WeaponAttack already scopes the remote position request through its finalizer.')
    edit(OMNI/'Patches/Player/MyPlayer.cs',
         'if (playerManagerService.TryGetProjectileToSpawn(out uint netplayerId))',
         'if (playerManagerService.PeakNetplayerPositionRequest() is uint netplayerId)')
    edit(projectile, 'Plugin.Log.LogWarning("Weapon not found ?");',
         '''var own = GameManager.Instance?.player?.inventory?.weaponInventory?.weapons;
                if (weapon == null || own == null || !own.ContainsValue(weapon))
                    Plugin.Log.LogWarning("Unknown projectile weapon: " + __instance.name);''')
    edit(projectile, '''particleOpacity.Refresh(true);
                SaveManager.Instance.config.cfVisualsSettings.particle_opacity = current;''',
         '''try { particleOpacity.Refresh(true); }
                finally { SaveManager.Instance.config.cfVisualsSettings.particle_opacity = current; }''')
    # Refresh before the pool is reused; OnEnable alone respects a one-second cooldown.
    edit(projectile, 'opacityComponents.Remove(instanceId);',
         '''if (hiddenState.TryGetValue(instanceId, out var hidden) && hidden &&
                opacityComponents.TryGetValue(instanceId, out var opacity) && opacity != null)
                opacity.Refresh(true);
            opacityComponents.Remove(instanceId);''')
    edit(SYNC, 'swordProjectileInstance.hitEnemies = new();',
         '''swordProjectileInstance.hitEnemies = new();
                            swordProjectileInstance.transform.position = Quantizer.Dequantize(projectile.Position);''')
    arrow = ROOT/'ProjectileArrow.cs'
    attack = ROOT/'Assets/Scripts/Inventory__Items__Pickups/Weapons/Attacks/WeaponAttack.cs'
    edit(attack, 'public class WeaponAttack : MonoBehaviour\n\t{',
         'public class WeaponAttack : MonoBehaviour\n\t{\n\t\tinternal UnityEngine.Vector3 obVolleyDirection;')
    edit(arrow, 'if (projectileIndex == 0)', '''bool online = global::OmniBonk.Android.AndroidHookGate.Enabled;
        ref Vector3 volley = ref (online ? ref weaponAttack.obVolleyDirection : ref baseDir);
        if (projectileIndex == 0)''')
    for before in ('baseDir = Vector3.zero;', 'baseDir = (target.GetFeetPosition()', 'if (baseDir.sqrMagnitude', 'normal) * baseDir;'):
        edit(arrow, before, before.replace('baseDir','volley'))
    edit(arrow, 'transform.position = MyPlayer.Instance.transform.position;',
         'transform.position = global::OmniBonk.Android.NativeEngineReads.ComponentTransform(MyPlayer.Instance).position;')

    # Keep native stack decisions on the host. A repeated reliable spawn for a
    # live stack is an absolute value update, never another physical pickup.
    manager = ROOT/'PickupManager.cs'
    edit(manager, 'if (CheckOverlap(ePickup, pos, out Pickup existing))',
         'if (!(global::OmniBonk.Android.AndroidHookGate.Enabled && global::OmniBonk.Plugin.CAN_SPAWN_PICKUPS) && CheckOverlap(ePickup, pos, out Pickup existing))')
    edit(manager,'return ePickup == EPickup.Xp ? FinishXpSpawn(existing) : null;',
         'return ePickup == EPickup.Xp ? FinishXpSpawn(existing) : (global::OmniBonk.Android.AndroidHookGate.Enabled ? existing : null);')
    pm = OMNI/'Patches/PickupManager.cs'
    edit(pm,'RecordMerge(priorId.Value, ePickup);','''if (pickupManagerService.GetPickupById(priorId.Value) == __result)
                    {
                        synchronizationService.OnPickupSpawned(__result, ePickup, pos, value);
                        return;
                    }''')
    edit(SYNC, 'if (ePickup == EPickup.Xp && !IsSharedExperienceEnabled())',
         'if (ePickup == EPickup.Xp && !IsSharedExperienceEnabled() && pickupManagerService.GetPickupByReference(pickup).Key == 0)')
    edit(SYNC, PICKUP_DELAY_ORIGINAL, PICKUP_DELAY_CURRENT, pickup_delay_patch)
    edit(SYNC, 'Plugin.CAN_SPAWN_PICKUPS = true;\n            Pickup spawnedPickup;', '''var stack = pickupManagerService.GetPickupById(pickup.Id);
            if (stack != null)
            {
                if ((int)stack.ePickup == pickup.Pickup && stack.value != pickup.Value)
                    stack.AddValue(pickup.Value - stack.value);
                return;
            }
            Plugin.CAN_SPAWN_PICKUPS = true;\n            Pickup spawnedPickup;''')
    edit(SYNC, 'var dynP = DynamicData.For(spawnedPickup);',
         '''if (spawnedPickup == null) { PickupLifetimeDiagnostics.RecordMiss("SpawnPickup", pickup.Id); return; }
            var dynP = DynamicData.For(spawnedPickup);''')
    service = OMNI/'Services/PickupManagerService.cs'
    edit(service, 'return spawnedPickups.FirstOrDefault(kv => kv.Value == pickup);',
         '''if (pickup == null) return default;
            var id = DynamicData.For(pickup).Get<uint?>("pickupId");
            if (!id.HasValue || !spawnedPickups.TryGetValue(id.Value, out var live) ||
                !object.ReferenceEquals(live, pickup)) return default;
            return new KeyValuePair<uint, Pickup>(id.Value, pickup);''')
    edit(service,'pickup.pickedUp = false;', '''pickup.pickedUp = false;
                    if (!pickup.gameObject.activeSelf) pickup.gameObject.SetActive(true);
                    if (pickup.collider != null) pickup.collider.enabled = true;
                    DynamicData.For(pickup).Set("hasSentAlready", false);''')
    edit(SYNC,'DynamicData.For(instance).Set("hasSentAlready", true);',
         '''var liveId = pickupManagerService.GetPickupByReference(instance).Key;
                if (liveId == 0) return;
                DynamicData.For(instance).Set("hasSentAlready", true);''')
    edit(SYNC,'PickupId = pickupManagerService.GetPickupByReference(instance).Key,','PickupId = liveId,')
    # A remote replica may reach the target before the owner's reliable apply.
    # Keep it checked out until that event; never release a recycled instance twice.
    pp = OMNI/'Patches/Pickup.cs'
    edit(pp,'''DynamicData.For(__instance).Data.Clear();
                PickupManager.Instance.DespawnPickup(__instance);''',
         '''__instance.pickedUp = false;
                // Retain target for departure recovery.
                __instance.gameObject.SetActive(false);''')
    edit(pp,'if (__instance.ePickup == EPickup.Time || __instance.ePickup == EPickup.Magnet)',
         'if (!Plugin.CAN_SEND_MESSAGES && (__instance.ePickup == EPickup.Time || __instance.ePickup == EPickup.Magnet))')
    edit(SYNC,'''pickup.ApplyPickup();
                }
            }
            //else if (pickup.ePickup''', '''pickup.ApplyPickup();
                }
                DynamicData.For(pickup).Data.Clear();
                pickupManagerService.RemoveSpawnedPickupById(applied.PickupId);
                return;
            }
            //else if (pickup.ePickup''')
    edit(SYNC,'''PickupManager.Instance.DespawnPickup(pickup);
            pickupManagerService.RemoveSpawnedPickupById(applied.PickupId);''',
         '''pickupManagerService.RemoveSpawnedPickupById(applied.PickupId);
            if (pickup.ePickup == EPickup.Xp) PickupManager.Instance.xpList.RemovePickup(pickup);
            if (pickup.ePickup == EPickup.Gold) PickupManager.Instance.goldList.RemovePickup(pickup);
            PickupManager.Instance.DespawnPickup(pickup);''')
    # The native ApplyPickup body releases the object before its postfix calls
    # OnPickupApplied. Missing logical registration must never release the pool twice.
    edit(SYNC, '''PickupLifetimeDiagnostics.RecordMiss("OnPickupApplied", pickupId);
                DynamicData.For(instance).Data.Clear();
                PickupManager.Instance.DespawnPickup(instance);''',
         '''PickupLifetimeDiagnostics.RecordMiss("OnPickupApplied", pickupId);
                DynamicData.For(instance).Data.Clear();
                // Native PickupTriggered already released this instance.''')
    # Native PickupTriggered already removes local XP. Remote removal is explicit.
    edit(service, '''if (pickup.ePickup == EPickup.Xp)            {
                PickupManager.Instance.xpList.RemovePickup(pickup);
            }''', '// The release site owns native list removal.')
    # PC spectator follows local orientation input. Dead players lose the Android
    # overlay, so route a single drag through the same scale and axis conversion.
    touch = ROOT/'AndroidTouchControls.cs'
    edit(touch,'private static Vector2 ScaleDelta(Vector2 delta)', 'internal static Vector2 ScaleDelta(Vector2 delta)')
    inp = ROOT/'PlayerInput.cs'
    start = 'var controls = SaveManager.Instance.config.cfControlSettings;\n\t\tfloat horizontal = mouseX'
    end = 'if (ChallengesTracker.HasChallengeModifier("inverted_controls")) { horizontal = -horizontal; vertical = -vertical; }'
    raw = (workspace/inp).read_text()
    if raw.count(start)!=1 or raw.count(end)!=1: raise ValueError('rotation conversion changed')
    axes = raw[raw.index(start):raw.index(end)+len(end)]
    edit(inp, axes, '''Vector2 axes = ObRotationAxes(mouseX, mouseY, lookX, lookY, keyX, keyY, deltaTime);
        float horizontal = axes.x, vertical = axes.y;
        /* OB37 axes extracted */''')
    # Insert separately after replacing the original body, including on repeat runs.
    signature = 'private float GetCameraSmoothing()'
    if 'internal static Vector2 ObRotationAxes(' not in raw:
        edit(inp, signature, '''internal static Vector2 ObRotationAxes(float mouseX,float mouseY,float lookX,float lookY,float keyX,float keyY,float deltaTime)
    {
        '''+axes+'''
        return new Vector2(horizontal,vertical);
    }

    '''+signature)
    cam = OMNI/'Scripts/CameraSwitcher.cs'
    edit(cam,'private bool isFollowingTarget = false;', '''private bool isFollowingTarget = false;
        private int obFinger = -1;
        private bool obMoved;''')
    edit(cam,'targetTransform = target.Model.transform;', '''obFinger = -1;
            targetTransform = target.Model.transform;''')
    edit(cam,'bool isLeftClickPressed = UnityEngine.Input.GetKey(KeyCode.Mouse0);',
         '''if (Input.touchCount > 0)
            {
                var ui = global::UiManager.Instance;
                if (Input.touchCount != 1 || ui == null || ui.pause?.IsPaused() == true ||
                    ui.encounterWindows?.HasEncounter() == true || global::Assets.Scripts.Utility.MyTime.paused)
                { obFinger = -1; return; }
                var t = Input.GetTouch(0);
                if (t.phase == TouchPhase.Began)
                {
                    obMoved = false;
                    obFinger = t.fingerId;
                    return;
                }
                if (t.fingerId != obFinger) return;
                if (t.phase == TouchPhase.Moved)
                {
                    obMoved = true;
                    var d = global::AndroidTouchFreeLook.ScaleDelta(t.deltaPosition);
                    var axes = global::PlayerInput.ObRotationAxes(d.x,d.y,0,0,0,0,Time.deltaTime);
                    AddRotation(axes.x,axes.y);
                }
                if (t.phase == TouchPhase.Ended || t.phase == TouchPhase.Canceled)
                {
                    obFinger = -1;
                    if (!obMoved && t.phase == TouchPhase.Ended) PreviousPlayer();
                }
                return;
            }
            bool isLeftClickPressed = UnityEngine.Input.GetKey(KeyCode.Mouse0);''')
    # OB37.2: local input is absolute. Start deltas at the current pose on every switch.
    edit(cam, 'isFollowingTarget = true;', """var localInput = GameManager.Instance?.player?.playerInput;
            lastPlayerRotation = localInput != null ? localInput.cameraRotation : Vector3.zero;
            isFollowingTarget = true;""")
    # Keep the existing AddEncounter hook and LateUpdate drain.
    edit(OMNI/'Patches/EncounterWindow.cs', '''            return true;
        }

        /// <summary>No pause''', '''            // The post-reward shield borrows isTeleporting. Only a real transition
            // should defer a new encounter to the next map. LateUpdate drains this FIFO.
            if (Plugin.Instance.IS_MANUAL_INVINCIBLE && GameManager.Instance.player.isTeleporting
                && !synchronizationService.IsSharedExperienceEnabled() && !synchronizationService.IsLoadingNextLevel())
            {
                __instance.rewardQueue.Enqueue(rewardWindowType);
                return false;
            }

            return true;
        }

        /// <summary>No pause''')

    # The native pickup deactivates the drop without setting pickedup. Snapshot
    # before the skip override, and notify only after actual native consumption.
    drop = ROOT/'Assets/Scripts/Inventory__Items__Pickups/Interactables/OpenChest.cs'
    # NativeSyntaxPrep blanks both desktop attributes before Unity compilation.
    # Require the entire reviewed method either way. Never leave attributes on
    # the new IsLocalCollider helper in an unlowered source checkout.
    chest_patch = OMNI/'Patches/OpenChest.cs'
    attributes = '        [HarmonyPostfix]\n        [HarmonyPatch(nameof(OpenChest.OnTriggerStay))]\n'
    def patch_drop(source, old, new, label):
        if source.count('public static void OnTriggerStay_Postfix(') != 1:
            raise ValueError(f'{label}: missing or duplicate dropped chest hook')
        if attributes + old in source:
            old = attributes + old
        elif '[HarmonyPostfix]' in source or '[HarmonyPatch(nameof(OpenChest.OnTriggerStay))]' in source:
            raise ValueError(f'{label}: unexpected dropped chest attributes')
        return patch(source, old, new, label)
    edit(chest_patch, '''        public static void OnTriggerStay_Postfix(Collider other, OpenChest __instance)
        {
            if (!synchronizationService.HasNetplaySessionStarted())
            {
                return;
            }

            if (__instance.readyForPickupTime <= MyTime.time && !__instance.pickedup && other == GameManager.Instance.player.GetComponent<Collider>()) //Only send if ready and local player
            {
                synchronizationService.OnChestOpened(__instance);
            }
        }
    }
}''', '''        internal static bool IsLocalCollider(Collider other)
        {
            var player=GameManager.Instance?.player;
            return player!=null&&other!=null&&(other==player.GetComponent<Collider>()||other.transform==player.transform||other.transform.IsChildOf(player.transform));
        }

        // Gate the existing wrapper before its temporary skip-animation override.
        public static bool OnTriggerStay_Prefix(Collider other,OpenChest __instance,out bool __state)
        {
            __state=false;
            if(!synchronizationService.HasNetplaySessionStarted())return true;
            if(__instance==null||!IsLocalCollider(other)||GameManager.Instance.player.IsDead())return false;
            if(__instance.pickedup||!__instance.gameObject.activeInHierarchy||__instance.readyForPickupTime>=MyTime.time)return false;
            var window=UiManager.Instance?.encounterWindows?.activeEncounterWindow;
            if(window!=null&&window.gameObject.activeInHierarchy)return false;
            __state=true;
            return true;
        }

        public static void OnTriggerStay_Postfix(OpenChest __instance,bool __state)
        {
            if(!__state||__instance==null)return;
            // Do not infer success from the ready timer. Observe native pickup.
            // Native game continues to own the item and animation.
            if(!__instance.pickedup&&__instance.gameObject.activeInHierarchy)return;
            synchronizationService.OnChestOpened(__instance);
        }
    }
}''', patch_drop)
    edit(OMNI/'Patches/Interactables/ChestAnimationSkip.cs', '''if (other != GameManager.Instance.player.GetComponent<Collider>())''', '''if (!OpenChestPatches.IsLocalCollider(other))''')
    edit(drop, '''    int __ob_state_0 = default;''', '''    if (!global::OmniBonk.Patches.OpenChestPatches.OnTriggerStay_Prefix(other, this, out bool obLocalDrop)) return;
    int __ob_state_0 = default;''')
    edit(drop, '''OpenChestPatches.OnTriggerStay_Postfix(other, this);''', '''OpenChestPatches.OnTriggerStay_Postfix(this, obLocalDrop);''')
    if '[OmniBonk OB37.6] gameplay started:' not in marker:
        previous_version = next((v for v in ('OB37.4', 'OB37.2') if f'[OmniBonk {v}] gameplay started:' in marker), 'OB37')
        edit(SYNC, f'[OmniBonk {previous_version}] gameplay started:', '[OmniBonk OB37.6] gameplay started:')
    edit(SYNC, 'gameplay started: native pickup delay, stack ids', 'gameplay started: original two-second host pickup delay, stack ids')
    return edits


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    root = args.workspace.expanduser().resolve()
    edits = changes(root)
    if args.check:
        print(f'OB37 parity preflight passed ({len(edits)} source files). No files written.')
        return
    if not edits:
        print('OB37 parity update already installed.')
        return
    backup = root.parent / f'omni-parity-backup-{time.time_ns()}'
    for file in edits:
        saved = backup / file.relative_to(root)
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, saved)
    try:
        for file, text in edits.items():
            file.write_text(text, encoding='utf-8')
    except Exception:
        for file in edits:
            shutil.copy2(backup / file.relative_to(root), file)
        raise
    print(f'OB37 parity upgraded ({len(edits)} source files). Backup: {backup}')


if __name__ == '__main__':
    main()
