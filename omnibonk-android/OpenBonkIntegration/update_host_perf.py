#!/usr/bin/env python3
"""OB37.12: validated projectile reverse lookup and bounded netplay timing counters."""
from pathlib import Path
import argparse, shutil, time
from update_enemy_sync import OMNI, patch
from update_marker_performance import append_field
PROJECTILE=OMNI/'Services/ProjectileManagerService.cs'
NETWORK=OMNI/'Scripts/NetworkHandler.cs'
TIMING=OMNI/'Services/ObNetplayTiming.cs'

TIMING_SOURCE='''using System;
using UnityEngine;

namespace OmniBonk.Services
{
    // Bounded aggregate timing, no per-frame logs, sorting, scene searches
    // or allocations. These times measure the network tick, not total game CPU.
    internal static class ObNetplayTiming
    {
        private static int frames, slow, hitches, enemyTicks, projectileTicks;
        private static double frameSum, worstFrame;
        private static long pollSum, networkSum, enemySum, projectileSum, worstNetwork;
        private static bool host;

        internal static long Start(bool active)
            => active ? System.Diagnostics.Stopwatch.GetTimestamp() : 0L;

        internal static long Elapsed(long start)
            => start == 0L ? 0L : System.Diagnostics.Stopwatch.GetTimestamp() - start;

        internal static void Enemy(long start)
        {
            if (start == 0L) return;
            enemyTicks++;
            enemySum += Elapsed(start);
        }

        internal static void Projectile(long start)
        {
            if (start == 0L) return;
            projectileTicks++;
            projectileSum += Elapsed(start);
        }

        internal static void Frame(long start,long poll,bool isHost)
        {
            if (start == 0L) return;
            long network = Elapsed(start);
            float delta = Time.unscaledDeltaTime;
            if (!(delta > 0f) || float.IsNaN(delta) || float.IsInfinity(delta)) return;
            host = isHost;
            double frameMs = delta * 1000.0;
            frames++;
            frameSum += frameMs;
            if (frameMs > 33.3333) slow++;
            if (frameMs > 100.0) hitches++;
            worstFrame = Math.Max(worstFrame,frameMs);
            pollSum += poll;
            networkSum += network;
            worstNetwork = Math.Max(worstNetwork,network);
            if (frameSum >= 30000.0) ReportAndReset();
        }

        private static double Ms(long ticks)
            => ticks * 1000.0 / System.Diagnostics.Stopwatch.Frequency;

        internal static void ReportAndReset()
        {
            if (frames > 0)
                Plugin.Log.LogInfo("[OB37.12 perf] " + (host ? "host" : "client") +
                    " frames=" + frames + " avgFPS=" + (frames*1000.0/frameSum).ToString("F1") +
                    " >33ms=" + slow + " >100ms=" + hitches + " worstFrameMs=" + worstFrame.ToString("F1") +
                    " networkAvgMs=" + (Ms(networkSum)/frames).ToString("F2") +
                    " networkWorstMs=" + Ms(worstNetwork).ToString("F2") +
                    " pollAvgMs=" + (Ms(pollSum)/frames).ToString("F2") +
                    " enemyTickAvgMs=" + (enemyTicks > 0 ? Ms(enemySum)/enemyTicks : 0.0).ToString("F2") +
                    " projectileTickAvgMs=" + (projectileTicks > 0 ? Ms(projectileSum)/projectileTicks : 0.0).ToString("F2"));
            frames=slow=hitches=enemyTicks=projectileTicks=0;
            frameSum=worstFrame=0.0;
            pollSum=networkSum=enemySum=projectileSum=worstNetwork=0L;
        }
    }
}
'''

def projectile(text):
    suffix='''
        // Fast only when a live native instance has a single registered id.
        // On pooled duplicate/alias, null, or missed entry the original
        // enumeration remains the authority, including its ordering.
        private readonly object obProjectileIndexLock = new object();
        private readonly Dictionary<int, (uint Id, int Count)> obProjectileIndex = new Dictionary<int, (uint, int)>();
        private readonly Dictionary<uint, int> obProjectileInstanceById = new Dictionary<uint, int>();

        private void ObIndexProjectile(uint id, ProjectileBase projectile)
        {
            if (projectile == null) return;
            int instance = projectile.GetInstanceID();
            obProjectileInstanceById[id] = instance;
            if (obProjectileIndex.TryGetValue(instance, out var slot))
                obProjectileIndex[instance] = (0u, slot.Count + 1);
            else obProjectileIndex[instance] = (id, 1);
        }

        private void ObUnindexProjectile(uint id)
        {
            if (!obProjectileInstanceById.Remove(id, out int instance)) return;
            if (!obProjectileIndex.TryGetValue(instance, out var slot)) return;
            if (slot.Count <= 1) obProjectileIndex.Remove(instance);
            // After an ambiguous registration, conservatively keep the slow
            // path until all aliases have been removed. No identity guessing.
            else obProjectileIndex[instance] = (0u, slot.Count - 1);
        }
'''
    text=append_field(text,r'private[ \t]+readonly','ConcurrentDictionary','ProjectileBase','spawnedProjectile',suffix,'projectile reverse identity index')
    old='''                spawnedProjectile.TryRemove(id, out var _);
                projectileOwners.TryRemove(id, out var _);'''
    new='''                lock (obProjectileIndexLock)
                {
                    if (spawnedProjectile.TryRemove(id, out var _)) ObUnindexProjectile(id);
                    projectileOwners.TryRemove(id, out var _);
                }'''
    text=patch(text,old,new,'dead projectile unregister')
    old='''            currentProjectileId++;
            if (!spawnedProjectile.TryAdd(currentProjectileId, projectile))
            {
                Plugin.Log.LogWarning($"Attempted to add a projectile that already exists. Id: {currentProjectileId}");
                return 0;
            }

            // FIX P2-5.
            projectileOwners[currentProjectileId] = ownerId;

            return currentProjectileId;'''
    new='''            lock (obProjectileIndexLock)
            {
                currentProjectileId++;
                if (!spawnedProjectile.TryAdd(currentProjectileId, projectile))
                {
                    Plugin.Log.LogWarning($"Attempted to add a projectile that already exists. Id: {currentProjectileId}");
                    return 0;
                }

                // FIX P2-5.
                projectileOwners[currentProjectileId] = ownerId;
                ObIndexProjectile(currentProjectileId, projectile);
                return currentProjectileId;
            }'''
    text=patch(text,old,new,'register original projectile identity')
    old='''            return spawnedProjectile.FirstOrDefault(kv => kv.Value == projectile);'''
    new='''            if (projectile != null)
            {
                lock (obProjectileIndexLock)
                {
                    if (obProjectileIndex.TryGetValue(projectile.GetInstanceID(), out var slot) &&
                        slot.Count == 1 && slot.Id != 0 &&
                        spawnedProjectile.TryGetValue(slot.Id, out var stored) && stored == projectile)
                        return new KeyValuePair<uint, ProjectileBase>(slot.Id, stored);
                }
            }
            return spawnedProjectile.FirstOrDefault(kv => kv.Value == projectile);'''
    text=patch(text,old,new,'constant-time unique projectile lookup with original fallback')
    old='''            projectileOwners.TryRemove(id, out var _);

            if (!spawnedProjectile.TryRemove(id, out var projectile))
            {
                Plugin.Log.LogWarning($"Attempted to remove an projectile that does not exist {id}");
                return null;
            }

            return projectile;'''
    new='''            lock (obProjectileIndexLock)
            {
                projectileOwners.TryRemove(id, out var _);

                if (!spawnedProjectile.TryRemove(id, out var projectile))
                {
                    Plugin.Log.LogWarning($"Attempted to remove an projectile that does not exist {id}");
                    return null;
                }
                ObUnindexProjectile(id);
                return projectile;
            }'''
    text=patch(text,old,new,'explicit projectile unregister')
    old='''            currentProjectileId = 0;
            spawnedProjectile.Clear();
            projectileOwners.Clear();'''
    new='''            lock (obProjectileIndexLock)
            {
                currentProjectileId = 0;
                spawnedProjectile.Clear();
                projectileOwners.Clear();
                obProjectileIndex.Clear();
                obProjectileInstanceById.Clear();
            }'''
    return patch(text,old,new,'reset cached projectile identities with original registry')

def network(text):
    old='''                udpClientService.Poll();'''
    new='''                long obFrameStart = Services.ObNetplayTiming.Start(isGameStarted);
                udpClientService.Poll();
                long obPollTime = Services.ObNetplayTiming.Elapsed(obFrameStart);'''
    text=patch(text,old,new,'multiplayer polling timer')
    old='''                        synchronizationService.FlushEnemyDamage();
                        Helpers.WeaponHitSparks.Flush();
                        stateBroadcastService.UpdateEnemies();'''
    new='''                        long obEnemyStart = Services.ObNetplayTiming.Start(obFrameStart != 0L);
                        synchronizationService.FlushEnemyDamage();
                        Helpers.WeaponHitSparks.Flush();
                        stateBroadcastService.UpdateEnemies();
                        Services.ObNetplayTiming.Enemy(obEnemyStart);'''
    text=patch(text,old,new,'enemy tick timer around original code')
    old='''                        stateBroadcastService.UpdateProjectiles();'''
    new='''                        long obProjectileStart = Services.ObNetplayTiming.Start(obFrameStart != 0L);
                        stateBroadcastService.UpdateProjectiles();
                        Services.ObNetplayTiming.Projectile(obProjectileStart);'''
    text=patch(text,old,new,'projectile tick timer around original code')
    old='''                        stateBroadcastService.UpdateTumbleWeeds();
                    }
                }'''
    new=old+'''
                if (isGameStarted) Services.ObNetplayTiming.Frame(obFrameStart, obPollTime, isHost);'''
    text=patch(text,old,new,'netplay frame aggregate')
    old='''        public void ResetNetworking()
        {'''
    new=old+'''
            Services.ObNetplayTiming.ReportAndReset();'''
    return patch(text,old,new,'final timing summary before original reset')

def changes(root):
    if (root/'Temp/UnityLockfile').exists(): raise ValueError('Close Unity first')
    edits={}
    for rel,fn in ((PROJECTILE,projectile),(NETWORK,network)):
        f=root/rel
        if not f.is_file() or f.is_symlink() or root not in f.resolve().parents:
            raise ValueError(f'Native source missing: {rel}')
        before=f.read_text(encoding='utf-8-sig');after=fn(before)
        if before!=after:edits[f]=after
    f=root/TIMING
    if f.is_symlink() or root not in f.resolve().parents:raise ValueError(str(f))
    if f.exists():
        if f.read_text(encoding='utf-8-sig')!=TIMING_SOURCE:raise ValueError('Unknown timing source')
    else:edits[f]=TIMING_SOURCE
    return edits

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace',type=Path);parser.add_argument('--check',action='store_true')
    a=parser.parse_args();root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check:print(f'OB37.12 host performance preflight: {len(edits)} edits, no writes.');return
    if not edits:print('OB37.12 host performance already installed.');return
    backup=root.parent/f'omni-host-performance-backup-{time.time_ns()}'
    created=[]
    for f in edits:
        if f.exists():
            saved=backup/f.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,saved)
        else:created.append(f)
    try:
        for f,s in edits.items():f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s,encoding='utf-8')
    except Exception:
        for f in edits:
            if f in created:f.unlink(missing_ok=True)
            else:shutil.copy2(backup/f.relative_to(root),f)
        raise
    print(f'OB37.12 host performance installed ({len(edits)} files), backup {backup}')

if __name__=='__main__':main()
