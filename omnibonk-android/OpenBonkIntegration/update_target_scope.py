#!/usr/bin/env python3
"""Scoped native enemy placement and target bookkeeping. No transport changes."""
from pathlib import Path
from update_enemy_sync import ROOT, patch
import argparse, re, shutil, time
EDITS = [
    ('OmniBonkAndroid/Patches/SpawnPositions.cs', 'using Assets.Scripts.Game.Spawning;\n                 \nusing OmniBonk.Services;\nusing Microsoft.Extensions.DependencyInjection;\n\nnamespace OmniBonk.Patches\n{\n                                          \n    internal class SpawnPositionsPatches\n    {\n        private static readonly ISynchronizationService synchronizationService = Plugin.Services.GetService<ISynchronizationService>();\n        private static readonly IPlayerManagerService playerManagerService = Plugin.Services.GetService<IPlayerManagerService>();\n\n        /// <summary>Spawns enemies around a random player.</summary>\n                       \n                                                                    \n        public static void GetEnemySpawnPosition_Prefix()\n        {\n            try\n            {\n\n                if (!synchronizationService.HasNetplaySessionStarted() || synchronizationService.IsLoadingNextLevel())\n                {\n                    return;\n                }\n\n                var isServer = synchronizationService.IsServerMode();\n                if (isServer.HasValue && isServer.Value)\n                {\n                    var randomPlayerId = playerManagerService.GetRandomPlayerAliveConnectionId();\n\n                    if (randomPlayerId.HasValue)\n                    {\n                        playerManagerService.AddGetNetplayerPosition(randomPlayerId.Value);\n                    }\n                }\n            }\n            catch (System.Exception ex)\n            {\n                Plugin.Log.LogError($"Error in SpawnPositionsPatch.GetEnemySpawnPosition_Prefix: {ex}");\n            }\n        }\n    }\n}\n', 'using UnityEngine;\nusing Assets.Scripts.Game.Spawning;\nusing OmniBonk.Services;\nusing Microsoft.Extensions.DependencyInjection;\n\nnamespace OmniBonk.Patches\n{\n    internal class SpawnPositionsPatches\n    {\n        private static readonly ISynchronizationService synchronizationService = Plugin.Services.GetService<ISynchronizationService>();\n        private static readonly IPlayerManagerService playerManagerService = Plugin.Services.GetService<IPlayerManagerService>();\n\n        // A placement query is not necessarily an enemy spawn: teleports and\n        // rejected spawns also call it. Never leak its anchor into other reads.\n        private static uint? activeAnchor, pendingAnchor;\n        private static Vector3 pendingPosition;\n        private static int pendingFrame = -1;\n        internal static uint? ActiveAnchor => activeAnchor;\n\n        public static void GetEnemySpawnPosition_Prefix(out uint? __state)\n        {\n            __state = activeAnchor;\n            activeAnchor = null;\n            DiscardPending();\n            try\n            {\n                if (!synchronizationService.HasNetplaySessionStarted() || synchronizationService.IsLoadingNextLevel()) return;\n                if (synchronizationService.IsServerMode() != true) return;\n                activeAnchor = playerManagerService.GetRandomPlayerAliveConnectionId();\n            }\n            catch (System.Exception ex)\n            {\n                Plugin.Log.LogError($"Error in SpawnPositionsPatch.GetEnemySpawnPosition_Prefix: {ex}");\n            }\n        }\n\n        public static void GetEnemySpawnPosition_Postfix(Vector3 __result)\n        {\n            pendingAnchor = activeAnchor;\n            pendingPosition = __result;\n            pendingFrame = Time.frameCount;\n        }\n\n        public static void GetEnemySpawnPosition_Finalizer(uint? __state, System.Exception __exception)\n        {\n            activeAnchor = __state;\n            if (__exception != null) DiscardPending();\n        }\n\n        // Retain a selected target only for a native spawn at the returned\n        // position in the same frame; a failed position cannot taint a later spawn.\n        internal static bool TryTakeAnchor(Vector3 pos, out uint id)\n        {\n            id = pendingAnchor.GetValueOrDefault();\n            bool accepted = pendingAnchor.HasValue && pendingFrame == Time.frameCount && pos == pendingPosition;\n            DiscardPending();\n            return accepted;\n        }\n\n        internal static void RebindPending(Vector3 before, Vector3 after)\n        {\n            if (pendingAnchor.HasValue && pendingFrame == Time.frameCount && pendingPosition == before)\n                pendingPosition = after;\n        }\n\n        internal static void DiscardPending()\n        {\n            pendingAnchor = null;\n            pendingFrame = -1;\n        }\n\n        internal static void Reset()\n        {\n            activeAnchor = null;\n            DiscardPending();\n        }\n    }\n}\n'),
    ('OmniBonkAndroid/Patches/RigidBody.cs', '                 \nusing OmniBonk.Services;\nusing Microsoft.Extensions.DependencyInjection;\nusing UnityEngine;\n\nnamespace OmniBonk.Patches\n{\n                                     \n    internal class RigidBodyPatches\n    {\n        private static readonly IPlayerManagerService playerManagerService = Plugin.Services.GetService<IPlayerManagerService>();\n        private static readonly ISynchronizationService synchronizationService = Plugin.Services.GetService<ISynchronizationService>();\n        /// <summary>Redirects get_position (used by enemy spawn positioning) so enemies can spawn near a remote player.</summary>\n                        \n                                      \n        public static void Get_position_PostFix(ref Vector3 __result, Rigidbody __instance)\n        {\n            if (!synchronizationService.HasNetplaySessionStarted())\n            {\n                return;\n            }\n\n            var netplayerIdNullable = playerManagerService.PeakNetplayerPosition();\n            if (netplayerIdNullable.HasValue)\n            {\n                var netPlayer = playerManagerService.GetNetPlayerByNetplayId(netplayerIdNullable.Value);\n                if (netPlayer != null)\n                {\n                    __result = netPlayer.Model.transform.position;\n                }\n\n                return;\n            }\n        }\n    }\n}\n', "using OmniBonk.Services;\nusing Microsoft.Extensions.DependencyInjection;\nusing UnityEngine;\n\nnamespace OmniBonk.Patches\n{\n    internal class RigidBodyPatches\n    {\n        private static readonly IPlayerManagerService playerManagerService = Plugin.Services.GetService<IPlayerManagerService>();\n        private static readonly ISynchronizationService synchronizationService = Plugin.Services.GetService<ISynchronizationService>();\n        /// <summary>Redirects get_position (used by enemy spawn positioning) so enemies can spawn near a remote player.</summary>\n        public static void Get_position_PostFix(ref Vector3 __result, Rigidbody __instance)\n        {\n            // No native calls outside the placement scope. Only redirect the\n            // host player's own Rigidbody, never the positions of enemies/items.\n            var anchor = SpawnPositionsPatches.ActiveAnchor;\n            if (!anchor.HasValue) return;\n            var local = GameManager.Instance?.player?.playerMovement?.rb;\n            if (local == null || __instance != local) return;\n            var netPlayer = playerManagerService.GetNetPlayerByNetplayId(anchor.Value);\n            if (netPlayer != null && netPlayer.Model != null)\n                __result = netPlayer.Model.transform.position;\n        }\n    }\n}\n"),
    ('OmniBonkAndroid/Patches/Enemies/Enemy.cs', 'public static void init_PostFix(Enemy __instance)', 'public static void init_PostFix(Enemy __instance, Vector3 pos)'),
    ('OmniBonkAndroid/Patches/Enemies/Enemy.cs', 'playerManagerService.TryGetGetNetplayerPosition(out uint id)', 'SpawnPositionsPatches.TryTakeAnchor(pos, out uint id)'),
    ('OmniBonkAndroid/Patches/Enemies/EnemyManager.cs', 'pos = enemyManagerService.RecentreBossSpawnOnRandomPlayer(pos);', 'var requestedPosition = pos;\n                pos = enemyManagerService.RecentreBossSpawnOnRandomPlayer(pos);\n                SpawnPositionsPatches.RebindPending(requestedPosition, pos);'),
    ('OmniBonkAndroid/Scripts/NetworkHandler.cs', 'Patches.Projectiles.ProjectileBasePatches.ResetReceived();', 'Patches.Projectiles.ProjectileBasePatches.ResetReceived();\n            Patches.SpawnPositionsPatches.Reset();'),
    ('OmniBonkAndroid/Scripts/Enemies/TargetSwitcher.cs', '                PickANewTarget();\n                if (currentTarget.transform == null)\n                {\n                    ResetTimer();\n                    return;\n                }\n                if (CanSwitch())\n                {\n                    enemyData.Set("targetId", currentTargetNetplayId);\n                    enemy.target = currentTarget.rigidBody;\n                }\n                ResetTimer();', '                var previousTarget = currentTarget;\n                var previousId = currentTargetNetplayId;\n                PickANewTarget();\n                if (currentTarget.transform != null && currentTarget.rigidBody != null && CanSwitch())\n                {\n                    enemyData.Set("targetId", currentTargetNetplayId);\n                    enemy.target = currentTarget.rigidBody;\n                }\n                else\n                {\n                    currentTarget = previousTarget;\n                    currentTargetNetplayId = previousId;\n                }\n                ResetTimer();'),
    ('Assets/Scripts/Game/Spawning/SpawnPositions.cs', '    global::OmniBonk.Patches.SpawnPositionsPatches.GetEnemySpawnPosition_Prefix();\n    if (__ob_run)\n        __ob_result = __ob_native_GetEnemySpawnPosition_813(enemyData, attempts, useDirectionBias, maxDistance);\n    return __ob_result;', '    global::OmniBonk.Patches.SpawnPositionsPatches.GetEnemySpawnPosition_Prefix(out uint? obPreviousAnchor);\n    try\n    {\n        if (__ob_run)\n            __ob_result = __ob_native_GetEnemySpawnPosition_813(enemyData, attempts, useDirectionBias, maxDistance);\n        global::OmniBonk.Patches.SpawnPositionsPatches.GetEnemySpawnPosition_Postfix(__ob_result);\n        return __ob_result;\n    }\n    catch (System.Exception)\n    {\n        global::OmniBonk.Patches.SpawnPositionsPatches.DiscardPending();\n        throw;\n    }\n    finally\n    {\n        global::OmniBonk.Patches.SpawnPositionsPatches.GetEnemySpawnPosition_Finalizer(obPreviousAnchor, null);\n    }'),
    ('Assets/Scripts/Actors/Enemies/Enemy.cs', 'global::OmniBonk.Patches.Enemies.EnemyPatch.init_PostFix(this);', 'global::OmniBonk.Patches.Enemies.EnemyPatch.init_PostFix(this, pos);'),
    ('Assets/Scripts/Actors/Enemies/Enemy.cs', '    if (__ob_run)\n        __ob_native_TeleportToPlayer_26698();', '    try\n    {\n        if (__ob_run)\n            __ob_native_TeleportToPlayer_26698();\n    }\n    finally { global::OmniBonk.Patches.SpawnPositionsPatches.DiscardPending(); }'),
]
def resolve_generated_anchor(source, old, new, label):
    # HookWeaver names its private native methods using source offsets. A
    # supported visibility-only preparation can shift the numeric suffix.
    # Require exactly one declaration; the original strict wrapper anchor
    # below still checks the entire reviewed body, including the native call.
    matches = re.findall(r'__ob_native_(GetEnemySpawnPosition|TeleportToPlayer)_\d+', old)
    for name in set(matches):
        declaration = re.compile(r'^\s*(?:private|internal|public)\s+(?:static\s+)?(?:Vector3|void)\s+(__ob_native_' + name + r'_\d+)\s*\(', re.MULTILINE)
        found = declaration.findall(source)
        if len(found) != 1:
            raise ValueError(f'{label}: expected exactly one generated {name} declaration')
        symbol = found[0]
        pattern = r'__ob_native_' + name + r'_\d+'
        old = re.sub(pattern, symbol, old)
        new = re.sub(pattern, symbol, new)
    return old, new

def changes(workspace):
    if (workspace/'Temp/UnityLockfile').exists():
        raise ValueError('Close Unity first')
    edits = {}
    for rel, old, new in EDITS:
        path = workspace/ROOT/rel
        if path.is_symlink() or not path.is_file() or workspace not in path.resolve().parents:
            raise ValueError(str(path))
        source = path.read_text(encoding='utf-8-sig')
        previous = edits.get(path, source)
        old, new = resolve_generated_anchor(previous, old, new, str(rel))
        updated = patch(previous, old, new, str(rel))
        if updated != source:
            edits[path] = updated
    return edits

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace', type=Path)
    parser.add_argument('--check', action='store_true')
    args=parser.parse_args()
    root=args.workspace.expanduser().resolve()
    edits=changes(root)
    if args.check:
        print(f'Enemy placement preflight: {len(edits)} edits, no writes.')
        return
    if not edits:
        print('Enemy placement scope already installed.')
        return
    backup=root.parent/f'omni-target-scope-backup-{time.time_ns()}'
    for path in edits:
        dest=backup/path.relative_to(root)
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,dest)
    try:
        for path, text in edits.items():
            path.write_text(text,encoding='utf-8')
    except Exception:
        for path in edits:
            shutil.copy2(backup/path.relative_to(root),path)
        raise
    print(f'Enemy placement scope applied to {len(edits)} files.')
if __name__=='__main__':main()
