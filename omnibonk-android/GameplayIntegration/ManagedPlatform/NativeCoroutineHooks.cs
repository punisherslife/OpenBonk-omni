using System;
using System.Collections;
using System.Collections.Generic;
using Assets.Scripts.Actors.Enemies;
using Assets.Scripts._Data.MapsAndStages;
using Assets.Scripts.Managers;
using Microsoft.Extensions.DependencyInjection;
using MonoMod.Utils;
using OmniBonk.Helpers;
using OmniBonk.Services;
using UnityEngine;

namespace OmniBonk.Android
{
    // The pinned OpenBonk source contains real C# iterators. The desktop
    // IL2CPP compiler-generated state machine fields aren't their API.
    // These are the original patch bodies adapted to the native locals.
    internal static class NativeCoroutineHooks
    {
        private static ISynchronizationService Sync=>Plugin.Services.GetRequiredService<ISynchronizationService>();
        private static IPlayerManagerService Players=>Plugin.Services.GetRequiredService<IPlayerManagerService>();

        internal static IEnumerator Attack(IEnumerator original, Func<Enemy> enemy)
        {
            if (!AndroidHookGate.Enabled) return original;
            return new ScopedEnumerator<bool>(original, () =>
            {
                if (!AndroidHookGate.Enabled || !Sync.HasNetplaySessionStarted()) return false;
                var targetId=DynamicData.For(enemy()).Get<uint?>("targetId");
                if (!targetId.HasValue) return false;
                Players.AddGetNetplayerPositionRequest(targetId.Value);
                return true;
            }, opened=>{if(opened) Players.UnqueueNetplayerPositionRequest();});
        }

        // Original UnityComponent get_transform handler, at the exact native
        // read sites in these four attack iterators. No global fake camera or
        // rewritten coordinates. Other engine getter call sites remain open.
        internal static Transform AttackTarget(Component player)
        {
            Transform result=null;
            if (AndroidHookGate.Enabled && !Patches.Unity.UnityComponentPatches.get_transform_Prefix(player,ref result))
                return result;
            return player.transform;
        }

        internal static void BeforeGenerateMap()
        {
            if (!AndroidHookGate.Enabled || !Sync.HasNetplaySessionInitialized()) return;
            if (MapController.runConfig.mapData.eMap==EMap.Graveyard)
                RsgController.SetCustomSeed(Players.GetSeed());
        }

        internal static void RegisterMapPrefabs(MapGenerationController owner, StageData stage, MapData map)
        {
            if (!AndroidHookGate.Enabled || !Sync.HasNetplaySessionInitialized() || (Sync.IsServerMode()??false)) return;
            // Same original client prefab registration set, before any native
            // object placement. Native stage/map locals are now available.
            foreach(var objs in owner.randomObjectPlacer.randomObjects)
                foreach(var prefab in objs.prefabs) Plugin.Instance.AddPrefab(prefab);
            foreach(var objs in stage.randomMapObjects)
                foreach(var prefab in objs.prefabs) Plugin.Instance.AddPrefab(prefab);
            foreach(var prefab in owner.randomObjectPlacer.greedShrineSpawns.prefabs) Plugin.Instance.AddPrefab(prefab);
            foreach(var prefab in owner.randomObjectPlacer.chargeShrineSpawns.prefabs) Plugin.Instance.AddPrefab(prefab);
            foreach(var prefab in map.shrines) Plugin.Instance.AddPrefab(prefab);
            foreach(var objs in map.randomObjectsOverride)
                foreach(var prefab in objs.prefabs)
                    if(!prefab.name.Contains("Microwave")) Plugin.Instance.AddPrefab(prefab);
            Plugin.Instance.AddPrefab(EffectManager.Instance.frogQuest1);
            Plugin.Instance.AddPrefab(EffectManager.Instance.frogQuest2);
            Plugin.Instance.AddPrefab(EffectManager.Instance.frogQuest3);
            if(map.mapType==EMapType.ProceduralMesh)
            {
                Plugin.Instance.AddPrefab(owner.bossPortal);
                Plugin.Instance.AddPrefab(owner.bossPortalFinal);
            }
        }

        internal static void MapBounds(Vector3 worldSize)
        {
            if (!AndroidHookGate.Enabled || !Sync.HasNetplaySessionInitialized()) return;
            var size=MapController.runConfig.mapData.eMap==EMap.Graveyard?new Vector3(5000f,5000f,5000f):worldSize;
            Plugin.Instance.SetWorldSize(size);
            Plugin.Instance.OriginalWorldSize=size;
        }

        internal static void FinalBossBounds()
        {
            if (!AndroidHookGate.Enabled || !Sync.HasNetplaySessionInitialized()) return;
            var size=new Vector3(600f,600f,600f);
            Plugin.Instance.SetWorldSize(size);
            Plugin.Instance.OriginalWorldSize=size;
        }

        internal static void CryptGenerated(IEnumerable<RsgPiece> pieces, InteractableCryptLeave exit)
        {
            if (!AndroidHookGate.Enabled || !Sync.HasNetplaySessionInitialized() || !(Sync.IsServerMode()??false)) return;
            if (MapController.runConfig.mapData.eMap==EMap.Graveyard)
                Plugin.Instance.SetWorldSize(new Vector3(5000f,5000f,5000f));
            var registered=0;
            foreach(var piece in pieces)
                foreach(var child in Il2CppFindHelper.RuntimeGetComponentsInChildren<Component>(piece.children))
                    if(child.name.StartsWith("Pot")||child.name.StartsWith("ChestFreeCrypt"))
                    { Sync.OnSpawnedObjectInCrypt(child.gameObject);registered++; }
            Sync.OnSpawnedObjectInCrypt(exit.gameObject);
            Plugin.Log.LogInfo($"[objects] Crypt generated: registered {registered} pot/chest object(s) and the exit.");
        }
    }
}
