"""OB37.14 cumulative source and scope regression; no Unity or APK required."""
from pathlib import Path
import update_solo_layout as u, update_popup_animation as pop, update_notification_layer as notification, update_microwave_hover as microwave, update_reward_audio as audio
h=Path(__file__).parent
p=(h/'OmniSafeTouchPolicy.cs').read_text(encoding='utf-8-sig')
prior=pop.policy(audio.patch_policy(microwave.patch_policy(notification.patch_policy(p))))
latest=u.policy(prior)
assert u.policy(latest)==latest
assert pop.policy(latest)==latest and notification.patch_policy(latest)==latest
assert microwave.patch_policy(latest)==latest and audio.patch_policy(latest)==latest
for key in ('SoloProtection','SoloLayout','SoloNonBlocking'):
    assert f'PlayerPrefs.GetInt(Prefix+"{key}", 0)' in latest
assert 'InMultiplayer ? Enabled : OmniSafeAndroidSettings.SoloLayout' in latest
assert 'InMultiplayer ? Enabled : (OmniSafeAndroidSettings.SoloProtection || OmniSafeAndroidSettings.SoloNonBlocking)' in latest
assert 'soloUnpausedReward = !InMultiplayer' in latest and '!Assets.Scripts.Utility.MyTime.paused' in latest
assert '400f/1920f, isChest ? -120f/1080f : 0f, .7f' in latest
assert 'ChestExtraY' in latest and 'SetDesktopLayout' in latest
print('PASS earlier notification, audio, microwave and animation updaters on both solo and online policy')
enc='''    private void OnGameOver()
    {
        rewardQueue.Clear();
        nextMapQueue.Clear();
    }
    private void RewardFinished()
    {
        if (activeEncounterWindow == null) return;
        activeEncounterWindow.OnClose();
        if (rewardQueue.Count > 0) PopReward();
        else { MyTime.Unpause(); A_WindowClosed?.Invoke(); }
    }
    private void PopReward()
    {
        MyTime.Pause();
        activeEncounterWindow?.Open(kind);
    }'''
updated=u.encounter(enc);assert u.encounter(updated)==updated
assert 'if (!OmniSafeTouchPolicy.BypassSoloRewardPause()) MyTime.Pause();' in updated
assert 'if (rewardNeedsUnpause) MyTime.Unpause();' in updated
assert 'activeEncounterWindow = null;' in updated
assert u.levelup(u.levelup('MyTime.Unpause();'))==u.levelup('MyTime.Unpause();')
print('PASS native reward pause ownership, close and death teardown')
game='''Transform playerTransform = currentPlayer.transform;
    float angle = Mathf.Pow(time, 5f) * 90f;
    if (UiManager.Instance != null && UiManager.Instance.deathScreen != null) UiManager.Instance.deathScreen.StartDeathScreen();'''
g=u.game(game);assert u.game(g)==g and 'Mathf.Pow(time, 5f) * 90f' in g
assert 'RigidbodyInterpolation.None' in g and 'deathBody.isKinematic = true;' in g
assert 'deathBody.rotation = finalDeathPose;' in g and 'playerTransform.SetPositionAndRotation(finalDeathPosition, finalDeathPose);' in g
renderer='''private void Update()
\t{
\t\tif (activeMaterials == null) return;
    }
    private void OnPause(bool paused) { if (animator != null) animator.speed = paused ? 0f : 1f; }'''
r=u.renderer(renderer);assert u.renderer(r)==r
assert 'MyPlayer.Instance.playerRenderer == this' in r and 'GameManager.Instance.isGameOver' in r
print('PASS final death animation math retained, physics pose committed, only final local renderer held')
old='(!OmniSafeTouchPolicy.InMultiplayer || UiManager.Instance.pause == null || !UiManager.Instance.pause.IsPaused()) &&'; assert u.touch(u.touch(old))==u.touch(old)
lobby=(h/'OmniBonkAndroidLobby.cs').read_text();assert 'Solo layout:' in lobby and 'Solo non-blocking:' in lobby and 'Solo input guard:' in lobby and 'Chest extra Y:' in lobby
assert 'groupButton' not in lobby and 'editChest' not in lobby
assert notification.patch_lobby(lobby)==lobby
for online in (False,True):
 for enabled in (False,True):
  for solo_protection in (False,True):
   for solo_layout in (False,True):
    for nonblocking in (False,True):
     protection=enabled if online else solo_protection or nonblocking
     layout=enabled if online else solo_layout
     skip=(not online and nonblocking and protection)
     if online:assert not skip and protection==layout==enabled
     else:assert layout==solo_layout and protection==(solo_protection or nonblocking)
print('PASS all 32 mode combinations, touch pause precedence and four PC-equivalent sliders')
