"""Checked source conversions for pinned C#12 declarations and BCL call sites.
Unity 2023.2 uses a C#9-capable compiler. Original source stays immutable.
"""
from pathlib import Path
import re
def lower(root):
    def edit(rel,ops):
        p=root/rel;s=p.read_text(encoding="utf-8-sig")
        for old,new in ops:
            if s.count(old)!=1: raise ValueError(f"{rel}: {old[:80]} count={s.count(old)}")
            s=s.replace(old,new,1)
        p.write_text(s)
    # Primary constructors of the surviving services only capture dependencies.
    # Preserve the exact constructor parameter order and DI public ctor.
    cls={
        'Services/LobbyView.cs':('LobbyViewService','ILobbyViewService',[('IPlayerManagerService','playerManagerService'),('INetTransport','netTransport')]),
        'Services/GameBalanceService.cs':('GameBalanceService','IGameBalanceService',[('IPlayerManagerService','playerManagerService'),('IEndlessRunService','endlessRunService')]),
        'Services/StateBroadcastService.cs':('StateBroadcastService','IStateBroadcastService',[('IPlayerManagerService','playerManagerService'),('IEnemyManagerService','enemyManagerService'),('IProjectileManagerService','projectileManagerService'),('IFinalBossOrbManagerService','finalBossOrbManagerService'),('ISpawnedObjectManagerService','spawnedObjectManagerService')]),
        'Services/NetMessageRouter.cs':('NetMessageRouter','INetMessageRouter',[('IPlayerManagerService','playerManagerService'),('IReadinessService','readinessService'),('IEncounterService','encounterService'),('ManualLogSource','logger')]),
        'Services/EncounterService.cs':('EncounterService','IEncounterService',[('IPlayerManagerService','playerManagerService')]),
    }
    for rel,(name,base,fields) in cls.items():
        p=root/rel;s=p.read_text();pat=r'internal class '+name+r'\(([^)]*)\) : '+base+r'\s*\{'
        match,=re.finditer(pat,s)
        params=', '.join(t+' '+v for t,v in fields)
        assert ' '.join(match.group(1).split())==params,(rel,match.group(1))
        ctor='internal class '+name+' : '+base+'\n    {\n'+''.join('        private readonly '+t+' '+v+';\n' for t,v in fields)+'        public '+name+'('+params+')\n        {\n'+''.join('            this.'+v+' = '+v+';\n' for _,v in fields)+'        }\n'
        p.write_text(s[:match.start()]+ctor+s[match.end():])
    edit('Helpers/DistanceThrottler.cs',[
        ('public class DistanceThrottler(float mediumDistanceUpdateInterval = Tunables.MEDIUM_DISTANCE_UPDATE_INTERVAL_SECONDS)','public class DistanceThrottler'),
        ('private readonly float mediumDistanceUpdateInterval = mediumDistanceUpdateInterval;','private readonly float mediumDistanceUpdateInterval;\n        public DistanceThrottler(float mediumDistanceUpdateInterval = Tunables.MEDIUM_DISTANCE_UPDATE_INTERVAL_SECONDS){this.mediumDistanceUpdateInterval=mediumDistanceUpdateInterval;}')])
    structs=[
        ('Services/LobbyView.cs','LobbyMemberView',[('uint','connectionId','ConnectionId'),('string','name','Name'),('bool','isHost','IsHost'),('bool','isLocal','IsLocal'),('bool','isReady','IsReady'),('ulong','steamId','SteamId'),('bool','isIncompatible','IsIncompatible')],{'steamId':'0UL','isIncompatible':'false'}),
        ('Patches/Items/TeammateCombatStats.cs','WeaponScope',[('bool','active','Active'),('uint?','owner','Owner')],{}),
        ('Patches/Items/TeammateCombatStats.cs','Scope',[('bool','tracker','Tracker'),('bool','position','Position')],{}),
        ('Patches/Enemies/DebuffAttribution.cs','TickScope',[('bool','began','Began'),('float?','savedBaseDamage','SavedBaseDamage')],{}),
        ('Services/EnemyManagerService.cs','Candidate',[('long','staleness','Staleness'),('EnemyModel','model','Model')],{})
    ]
    for rel,name,fields,defaults in structs:
        p=root/rel;s=p.read_text()
        params=', '.join(t+' '+v+(' = '+defaults[v] if v in defaults else '') for t,v,_ in fields)
        old='struct '+name+'('+params+')'
        assert s.count(old)==1,rel
        start=s.index(old);s=s.replace(old,'struct '+name,1)
        brace=s.index('{',start)
        ctor='\n        public '+name+'('+params+') { '+''.join(prop+' = '+v+'; ' for _,v,prop in fields)+'}\n'
        s=s[:brace+1]+ctor+s[brace+1:]
        for t,v,prop in fields:
            old=prop+' { get; } = '+v+';'
            if old in s:new=prop+' { get; }'
            else:old=t+' '+prop+' = '+v+';';new=t+' '+prop+';'
            assert s.count(old)==1,(rel,old)
            s=s.replace(old,new,1)
        p.write_text(s)
    # The record struct is a value-only parsed-source result, not a wire type;
    # all consumers read its three properties. Preserve its default value and
    # value equality using a plain readonly struct with identity fields.
    edit('Patches/RunStats.cs',[('private readonly record struct ParsedSource(SourceKind Kind, EWeapon Weapon, EItem Item);','private readonly struct ParsedSource { public SourceKind Kind {get;} public EWeapon Weapon {get;} public EItem Item {get;} public ParsedSource(SourceKind kind,EWeapon weapon,EItem item){Kind=kind;Weapon=weapon;Item=item;} }')])
    edit('Services/PlayerManagerService.cs',[
        ('return [.. players.Values];','return players.Values.ToArray();'),
        ('return [.. players.Where(p => p.Value.Hp > 0).Select(p => p.Value)];','return players.Where(p => p.Value.Hp > 0).Select(p => p.Value).ToArray();'),
        ('return [.. spawnedPlayers.Values];','return spawnedPlayers.Values.ToArray();')])
    edit('Services/StateBroadcastService.cs',[
        ('[.. playerManagerService.GetAllPlayers()]','playerManagerService.GetAllPlayers().ToList()'),
        ('[.. enemyManagerService.GetAllEnemiesDeltaAndUpdate()]','enemyManagerService.GetAllEnemiesDeltaAndUpdate().ToList()'),
        ('[.. finalBossOrbManagerService.GetAllOrbs()]','finalBossOrbManagerService.GetAllOrbs().ToList()'),
        ('[.. projectileManagerService.GetAllProjectilesDeltaAndUpdate()]','projectileManagerService.GetAllProjectilesDeltaAndUpdate().ToList()'),
        ('[.. spawnedObjectManagerService.GetAllTumbleWeedsDeltaAndUpdate()]','spawnedObjectManagerService.GetAllTumbleWeedsDeltaAndUpdate().ToList()'),
        ('[.. chunk]','chunk.ToArray()')])
    edit('Patches/MapController.cs',[('newRunConfig.mapData.stages.IndexOf(newRunConfig.stageData)','System.Array.IndexOf(newRunConfig.mapData.stages,newRunConfig.stageData)')])
    edit('Services/EndlessRunService.cs',[('config.mapData.stages.IndexOf(config.stageData)','System.Array.IndexOf(config.mapData.stages,config.stageData)')])
    edit('Services/GameBalanceService.cs',[('MapController.runConfig?.mapData.stages.IndexOf(currentStage) ?? 0','MapController.runConfig == null ? 0 : System.Array.IndexOf(MapController.runConfig.mapData.stages,currentStage)')])
    # Stopwatch is supported by Unity's managed profile, unlike TickCount64
    # on older Unity runtimes. Units remain monotonic milliseconds.
    p=root/'Services/LobbyView.cs';s=p.read_text()
    assert s.count('Environment.TickCount64')==6
    s=s.replace('Environment.TickCount64','global::OmniBonk.Android.NativeClock.Milliseconds');p.write_text(s)
    # Unity's .NET Standard profile lacks CollectionsMarshal. Keep the same
    # allocation-free struct bucket, keys, hit order and arithmetic.
    edit('Services/EnemyDamageAggregator.cs',[
        ('ref var bucket = ref CollectionsMarshal.GetValueRefOrAddDefault(\n                pending, new Key(enemyId, attackerId, damageSource, damageFlags), out var exists);','var key = new Key(enemyId, attackerId, damageSource, damageFlags);\n            bool exists = pending.TryGetValue(key, out var bucket);'),
        ('bucket.Hits = 1;\n                pendingEnemies.Add(enemyId);','bucket.Hits = 1;\n                pending[key] = bucket;\n                pendingEnemies.Add(enemyId);'),
        ('bucket.Hits++;','bucket.Hits++;\n            pending[key] = bucket;')])
    edit('Helpers/CoroutineRunner.cs',[('return MonoBehaviourExtensions.StartCoroutine(this, routine);','return StartCoroutine(routine);')])
    edit('Scripts/NetPlayer/NetPlayer.cs',[
        ('constantAttack.OnStatUpdate((Assets.Scripts.Menu.Shop.EStat)stat)','constantAttack.OmniBonkOnStatUpdate((Assets.Scripts.Menu.Shop.EStat)stat)'),
        ('constantAttacks[weapon.weaponData.eWeapon].OnStatUpdate(upgrade.stat)','constantAttacks[weapon.weaponData.eWeapon].OmniBonkOnStatUpdate(upgrade.stat)')])
    edit('Patches/Projectiles/ItemProjectileVisuals.cs',[('__instance.ProjectileDone();','__instance.OmniBonkProjectileDone();')])

    print("Lowered exact primary constructors, spread collections and incompatible BCL call sites.")
