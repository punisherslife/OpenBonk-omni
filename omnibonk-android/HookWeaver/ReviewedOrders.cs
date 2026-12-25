using System.Collections.Generic;
using System.Linq;

// Explicit, source-reviewed groups; no filename order inference. Each list must
// match the complete set of handlers for the exact native overload. Prefixes
// execute in this order; postfixes execute after the native body, then finalizers.
internal static class ReviewedOrders
{
    internal static readonly Dictionary<string,string[]> Groups = new()
    {
        ["Enemy.Damage"] = new[]{
            "OmniBonk.Patches.Enemies.WeaponHitAttributionScopePatches.Damage_Prefix",
            "OmniBonk.Patches.Enemies.EnemyPatch.Damage_Prefix",
            "OmniBonk.Patches.Enemies.EnemyPatch.Damage_Postfix",
            "OmniBonk.Patches.Enemies.WeaponHitAttributionScopePatches.Damage_Finalizer"},
        ["Enemy.DamageFromPlayerWeapon"] = new[]{
            "OmniBonk.Patches.Items.DamageFromPlayerWeaponScopePatches.DamageFromPlayerWeapon_Prefix",
            "OmniBonk.Patches.Enemies.EnemyDamageWhilePausedPatches.DamageFromPlayerWeapon_Prefix",
            "OmniBonk.Patches.Items.DamageFromPlayerWeaponScopePatches.DamageFromPlayerWeapon_Finalizer"},
        ["Enemy.EnemyDied"] = new[]{
            "OmniBonk.Patches.Enemies.EnemyPatch.EnemyDied_Prefix",
            "OmniBonk.Patches.Enemies.EnemyPatch.EnemyDied_Postfix",
            "OmniBonk.Patches.Enemies.EnemyPatch.EnemyDied_Cleanup"},
        ["MapController.StartNewMap"] = new[]{
            "OmniBonk.Patches.EndlessStageLoadPatches.StartNewMap_Prefix",
            "OmniBonk.Patches.MapControllerPatches.StartNewMap_Prefix",
            "OmniBonk.Patches.MapControllerPatches.StartNewMap",
            "OmniBonk.Patches.EndlessStageLoadPatches.StartNewMap_Finalizer"},
        ["GameManager.Update"] = new[]{
            "OmniBonk.Patches.GameManagerPatches.Update_Prefix",
            "OmniBonk.Patches.EndlessGraveyardArrivalPatches.Update_Postfix"},
        ["LevelupScreen.ShowLevelupScreen"] = new[]{
            "OmniBonk.Patches.LevelUpScreenPatches.ShowLevelupScreen_Postfix",
            "OmniBonk.Patches.LevelupScreenChoiceGuardPatches.ShowLevelupScreen_Postfix"},
        ["ChestWindowUi.OpeningFinished"] = new[]{
            "OmniBonk.Patches.ChestWindowUiPatches.OpeningFinished_Postfix",
            "OmniBonk.Patches.ChestWindowChoiceGuardPatches.OpeningFinished_Postfix"},
        ["GraveyardBossRoom.CheckSpawnBoss"] = new[]{
            "OmniBonk.Patches.Enemies.ObjectBossSpawns.GraveyardBossRoom_Prefix",
            "OmniBonk.Patches.GraveyardBossRoomPatches.CheckSpawnBoss_Prefix",
            "OmniBonk.Patches.Enemies.ObjectBossSpawns.GraveyardBossRoom_Finalizer"},
        ["EffectManager.EnemyHitEffect"] = new[]{
            "OmniBonk.Patches.Items.ItemHitSparkPatches.WeaponOverload_Prefix",
            "OmniBonk.Patches.EnemyHitEffectPatches.EnemyHitEffect_Prefix",
            "OmniBonk.Patches.Items.ItemHitSparkPatches.WeaponOverload_Finalizer"},
        ["AegisAttack.FixedUpdate"] = new[]{
            "OmniBonk.Patches.AegisHitEffectScopePatches.FixedUpdate_Prefix",
            "OmniBonk.Patches.ConstantAttacks.AegisAttackPatches.FixedUpdate_Prefix",
            "OmniBonk.Patches.AegisHitEffectScopePatches.FixedUpdate_Finalizer"},
        ["LaserBeamAttack.HitEnemy"] = new[]{
            "OmniBonk.Patches.LaserHitEffectScopePatches.HitEnemy_Prefix",
            "OmniBonk.Patches.ConstantAttacks.LaserBeamAttributionPatches.HitEnemy_Prefix",
            "OmniBonk.Patches.ConstantAttacks.LaserBeamAttackPatches.HitEnemy_Prefix",
            "OmniBonk.Patches.ConstantAttacks.LaserBeamAttributionPatches.HitEnemy_Finalizer",
            "OmniBonk.Patches.LaserHitEffectScopePatches.HitEnemy_Finalizer"},
        ["LaserBeamAttack.StopLaser"] = new[]{
            "OmniBonk.Patches.LaserHitEffectScopePatches.StopLaser_Prefix",
            "OmniBonk.Patches.ConstantAttacks.LaserBeamAttributionPatches.StopLaser_Prefix",
            "OmniBonk.Patches.ConstantAttacks.LaserBeamAttributionPatches.StopLaser_Finalizer",
            "OmniBonk.Patches.LaserHitEffectScopePatches.StopLaser_Finalizer"},
        ["SpawnPlayerPortal.StartPortal"] = new[]{
            "OmniBonk.Patches.EndlessGraveyardArrivalPatches.StartPortal_Prefix",
            "OmniBonk.Patches.SpawnPlayerPortalPatches.StartPortal_Prefix"},
        ["PassiveAbilityPlague.OnEnemyDied"] = new[]{
            "OmniBonk.Patches.Items.ItemPoolScopePatches.Plague.Prefix",
            "OmniBonk.Patches.Items.PassiveAbilityPlagueListenerPatches.Prefix",
            "OmniBonk.Patches.Items.ItemPoolScopePatches.Plague.Finalizer"},
        ["PassiveAbilityBullseye.OnEnemyDamaged"] = new[]{
            "OmniBonk.Patches.Items.ItemPoolScopePatches.Bullseye.Prefix",
            "OmniBonk.Patches.Items.PassiveAbilityBullseyeListenerPatches.Prefix",
            "OmniBonk.Patches.Items.ItemPoolScopePatches.Bullseye.Finalizer"},
        ["ItemCactus.OnTakeDamage"] = new[]{
            "OmniBonk.Patches.Items.ItemPoolScopePatches.Cactus.Prefix",
            "OmniBonk.Patches.Items.ItemCactusOwnerPatches.OnTakeDamage_Prefix",
            "OmniBonk.Patches.Items.ItemPoolScopePatches.Cactus.Finalizer"},
        ["ItemCursedDoll.Tick"] = new[]{
            "OmniBonk.Patches.Items.ItemPoolScopePatches.CursedDoll.Prefix",
            "OmniBonk.Patches.Items.ItemCursedDollPatches.Tick_Prefix",
            "OmniBonk.Patches.Items.ItemPoolScopePatches.CursedDoll.Finalizer"},
        ["Rocket.ProjectileDone"] = new[]{
            "OmniBonk.Patches.Projectiles.RocketPatches.ProjectileDone_Prefix",
            "OmniBonk.Patches.Items.ItemRocketVisualPatches.ProjectileDone_Prefix"},
        ["InteractableCharacterFight.SpawnEnemy"] = new[]{
            "OmniBonk.Patches.Enemies.ObjectBossSpawns.CharacterFight_Prefix",
            "OmniBonk.Patches.Interactables.InteractableCharacterFightPatches.SpawnEnemy_Postfix",
            "OmniBonk.Patches.Enemies.ObjectBossSpawns.CharacterFight_Finalizer"},
        ["Counter.Group"] = new[]{"GroupScope.Open","GroupRules.Prefix","GroupRules.Postfix","GroupScope.Close"},
    };

    // Native source calls the original DamageContainer argument "dc" and adds
    // an optional weaponDamage flag; upstream handlers call it damageContainer.
    internal static string NativeArgument(string target,string name,string type)
        => target=="Enemy.Damage" && name=="damageContainer" && type=="DamageContainer" ? "dc" : name;
}
