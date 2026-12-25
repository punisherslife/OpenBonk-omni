using Assets.Scripts.Objects.Pooling;
using System;
using UnityEngine;
using UnityEngine.Pool;

namespace OmniBonk.Helpers
{
    public static class PoolHelper
    {
        // Original placeholder pool: same null factory, empty callbacks,
        // collectionCheck=true, default capacity=10 and maxSize=1000.
        public static void EnsureWeaponPoolExists(EWeapon weaponType)
        {
            if (PoolManager.Instance.weaponAttackPools.ContainsKey(weaponType)) return;
            try
            {
                var pool = new ObjectPool<GameObject>(() => null, _ => { }, _ => { }, _ => { }, true, 10, 1000);
                PoolManager.Instance.weaponAttackPools.TryAdd(weaponType, pool);
                PoolManager.Instance.projectilePools.TryAdd(weaponType, pool);
            }
            catch (Exception ex)
            {
                Plugin.Log.LogError($"Error creating pool for {weaponType}: {ex}");
                PoolManager.Instance.weaponAttackPools.TryAdd(weaponType, null);
                PoolManager.Instance.projectilePools.TryAdd(weaponType, null);
            }
        }
    }
}
