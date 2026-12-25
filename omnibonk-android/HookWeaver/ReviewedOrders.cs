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
        ["Counter.Group"] = new[]{"GroupScope.Open","GroupRules.Prefix","GroupRules.Postfix","GroupScope.Close"},
    };

    // Native source calls the original DamageContainer argument "dc" and adds
    // an optional weaponDamage flag; upstream handlers call it damageContainer.
    internal static string NativeArgument(string target,string name,string type)
        => target=="Enemy.Damage" && name=="damageContainer" && type=="DamageContainer" ? "dc" : name;
}
