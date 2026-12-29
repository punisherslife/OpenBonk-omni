"""Notification migration remains idempotent after OB37.11 popup upgrade."""
import update_notification_layer as notification

native='''            if (SelectionArrow.Instance != null) SelectionArrow.Instance.Hide();
        }
        RefreshRaycasters();
        if (!ReferenceEquals(owner, encounterOwner)) return;
        MicrowavePanel.Clear();
    internal static void ClearSession()
    {
        MicrowavePanel.Clear();'''
prior=notification.patch_policy(native)
assert notification.patch_policy(prior)==prior
old='''        AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);
        RefreshRaycasters();'''
new='''        AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);
        // Open is synchronous. Rebuild the canvas cache once after native
        // controls exist, rather than scanning the inactive UI first.
        rewardRaycasters.Clear();'''
assert prior.count(old)==1
latest=prior.replace(old,new)
assert notification.patch_policy(latest)==latest
assert latest.count('AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);')==1
assert latest.count('AchievementPopup.SetOmniBonkForeground(false,false);')==2
for bad in (latest.replace('rewardRaycasters.Clear();','unexpected();'), latest+latest):
    try: notification.patch_policy(bad)
    except ValueError: pass
    else: raise AssertionError('unrecognized/duplicate source must be rejected')
print('PASS original, installed, OB37.11 and repeated notification migration; unexpected and duplicate source rejected')
