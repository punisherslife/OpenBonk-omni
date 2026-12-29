#!/usr/bin/env python3
"""OB37.14: desktop-style solo SafeMenu options and native final death pose."""
from pathlib import Path
import argparse, re, shutil, time
from update_enemy_sync import ROOT, patch

POLICY=ROOT/'OmniSafeTouchPolicy.cs'
ENCOUNTER=ROOT/'Assets/Scripts/UI/InGame/Levelup/EncounterWindows.cs'
LEVELUP=ROOT/'LevelupScreen.cs'
TOUCH=ROOT/'AndroidTouchControls.cs'
GAME=ROOT/'GameManager.cs'
RENDERER=ROOT/'PlayerRenderer.cs'


def policy(text):
    pairs=[
        ('    internal static bool HideRewardEffects => Enabled && InMultiplayer && OmniSafeAndroidSettings.HideEffects;', '''    internal static bool LayoutEnabled => InMultiplayer ? Enabled : OmniSafeAndroidSettings.SoloLayout;
    internal static bool ProtectionEnabled => InMultiplayer ? Enabled : (OmniSafeAndroidSettings.SoloProtection || OmniSafeAndroidSettings.SoloNonBlocking);
    internal static bool HideRewardEffects => LayoutEnabled && OmniSafeAndroidSettings.HideEffects;
    private static bool soloUnpausedReward;
    internal static bool ShouldUnpauseReward => !soloUnpausedReward;

    // Only the native reward's own pause is bypassed. Never bypass PauseUi,
    // portal/cutscene/death pauses, or OmniBonk's shared-experience barrier.
    internal static bool BypassSoloRewardPause()
    {
        soloUnpausedReward = !InMultiplayer && OmniSafeAndroidSettings.SoloNonBlocking && Active &&
            !Assets.Scripts.Utility.MyTime.paused && GameManager.Instance != null &&
            !GameManager.Instance.cutscene && !GameManager.Instance.isGameOver;
        return soloUnpausedReward;
    }'''),
        ('            return Enabled && InMultiplayer &&\n', '            return ProtectionEnabled &&\n'),
        ('if (Enabled && InMultiplayer && rewardRoot is RectTransform rect', 'if (LayoutEnabled && rewardRoot is RectTransform rect'),
        # Preserve the exact old foreground / raycaster anchor for cumulative reruns.
        ('        // controls exist, rather than scanning the inactive UI first.\n        rewardRaycasters.Clear();', '''        // controls exist, rather than scanning the inactive UI first.
        rewardRaycasters.Clear();
        if (!InMultiplayer && rewardRoot != null && (LayoutEnabled || ProtectionEnabled))
            AchievementPopup.SetOmniBonkForeground(false, true);'''),
        ('        layoutRoot = null;\n        openingPending = layoutApplied = false;', '''        soloUnpausedReward = false;
        layoutRoot = null;
        openingPending = layoutApplied = false;'''),
        ('    private static bool enabled = true, hideEffects = true;','    private static bool enabled = true, hideEffects = true, soloProtection, soloLayout, soloNonBlocking;'),
        ('        hideEffects = PlayerPrefs.GetInt(Prefix+"HideEffects", 1) != 0;','''        hideEffects = PlayerPrefs.GetInt(Prefix+"HideEffects", 1) != 0;
        soloProtection = PlayerPrefs.GetInt(Prefix+"SoloProtection", 0) != 0;
        soloLayout = PlayerPrefs.GetInt(Prefix+"SoloLayout", 0) != 0;
        soloNonBlocking = PlayerPrefs.GetInt(Prefix+"SoloNonBlocking", 0) != 0;'''),
        ('''    private static Vector3 Read(string key) => Clamp(new Vector3(
        PlayerPrefs.GetFloat(Prefix+key+".X",0),PlayerPrefs.GetFloat(Prefix+key+".Y",0),
        PlayerPrefs.GetFloat(Prefix+key+".Scale",1)));''','''    // Same starting layout as desktop; normalize to the actual Android parent
    // so 16:9, 16:10 and ultrawide remain proportional. Existing saved values
    // are kept, including independent chest adjustments.
    internal static Vector3 DefaultLayout(bool isChest) => new Vector3(400f/1920f, isChest ? -120f/1080f : 0f, .7f);
    private static Vector3 Read(string key)
    {
        var defaults = DefaultLayout(key == "Chest");
        return Clamp(new Vector3(PlayerPrefs.GetFloat(Prefix+key+".X",defaults.x),
            PlayerPrefs.GetFloat(Prefix+key+".Y",defaults.y),PlayerPrefs.GetFloat(Prefix+key+".Scale",defaults.z)),key == "Chest");
    }'''),
        ('    private static Vector3 Clamp(Vector3 v) => new Vector3(Safe(v.x,0,-.25f,.25f), Safe(v.y,0,-.25f,.25f), Safe(v.z,1,.5f,1f));','    private static Vector3 Clamp(Vector3 v,bool isChest) => new Vector3(Safe(v.x,400f/1920f,-1200f/1920f,1200f/1920f), Safe(v.y,0,isChest?-1200f/1080f:-700f/1080f,isChest?1000f/1080f:700f/1080f), Safe(v.z,.7f,.25f,1.5f));'),
        ('    internal static bool HideEffects {get{Load();return hideEffects;}set{Load();hideEffects=value;PlayerPrefs.SetInt(Prefix+"HideEffects",value?1:0);}}', '''    internal static bool HideEffects {get{Load();return hideEffects;}set{Load();hideEffects=value;PlayerPrefs.SetInt(Prefix+"HideEffects",value?1:0);}}
    internal static bool SoloProtection {get{Load();return soloProtection;}set{Load();soloProtection=value;PlayerPrefs.SetInt(Prefix+"SoloProtection",value?1:0);}}
    internal static bool SoloLayout {get{Load();return soloLayout;}set{Load();soloLayout=value;PlayerPrefs.SetInt(Prefix+"SoloLayout",value?1:0);}}
    internal static bool SoloNonBlocking {get{Load();return soloNonBlocking;}set{Load();soloNonBlocking=value;PlayerPrefs.SetInt(Prefix+"SoloNonBlocking",value?1:0);}}'''),
        ('        Load();value=Clamp(value);','        Load();value=Clamp(value,isChest);'),
        ('    internal static void Save()=>PlayerPrefs.Save();', '''    internal static float ChestExtraY {get{Load();return (chest.y-reward.y)*1080f;}}
    internal static void SetDesktopLayout(int axis,float value)
    {
        Load();
        var r=reward;var c=chest;
        if(axis==0)r.x=c.x=Mathf.Round(value/10f)*10f/1920f;
        else if(axis==1)
        {
            float extra=c.y-r.y;
            r.y=Mathf.Round(value/10f)*10f/1080f;
            c.y=r.y+extra;
        }
        else if(axis==2)r.z=c.z=Mathf.Round(value/.05f)*.05f;
        else if(axis==3)c.y=r.y+Mathf.Round(value/10f)*10f/1080f;
        else return;
        SetLayout(false,r);SetLayout(true,c);
    }
    internal static void ResetLayout(){SetLayout(false,DefaultLayout(false));SetLayout(true,DefaultLayout(true));}
    internal static void Save()=>PlayerPrefs.Save();'''),
    ]
    for old,new in pairs:text=patch(text,old,new,'solo SafeMenu policy')
    return text


def unique_regex(text,pattern,replacement,marker,label):
    if text.count(marker)==1:return text
    if marker in text: raise ValueError(f'{label}: duplicate marker')
    matches=list(re.finditer(pattern,text,re.M))
    if len(matches)!=1:raise ValueError(f'{label}: expected exact source anchor once')
    m=matches[0];return text[:m.start()]+replacement(m)+text[m.end():]


def encounter(text):
    text=patch(text,'MyTime.Pause();\n\t\t\tactiveEncounterWindow?.Open(kind);','if (!OmniSafeTouchPolicy.BypassSoloRewardPause()) MyTime.Pause();\n\t\t\tactiveEncounterWindow?.Open(kind);','solo native reward pause') if 'MyTime.Pause();\n\t\t\tactiveEncounterWindow?.Open(kind);' in text or 'if (!OmniSafeTouchPolicy.BypassSoloRewardPause()) MyTime.Pause();\n\t\t\tactiveEncounterWindow?.Open(kind);' in text else unique_regex(text,r'MyTime\.Pause\(\);(\s*activeEncounterWindow\?\.Open\(kind\);)', lambda m:'if (!OmniSafeTouchPolicy.BypassSoloRewardPause()) MyTime.Pause();'+m[1], 'if (!OmniSafeTouchPolicy.BypassSoloRewardPause()) MyTime.Pause();','solo native reward pause')
    text=unique_regex(text,r'^(?P<i>[ \t]*)if \(activeEncounterWindow == null\)\s*return;\s*activeEncounterWindow\.OnClose\(\);',lambda m:m['i']+'if (activeEncounterWindow == null) return;\n'+m['i']+'bool rewardNeedsUnpause = OmniSafeTouchPolicy.ShouldUnpauseReward;\n'+m['i']+'activeEncounterWindow.OnClose();','bool rewardNeedsUnpause = OmniSafeTouchPolicy.ShouldUnpauseReward;','reward close pause ownership')
    text=patch(text,'else { MyTime.Unpause(); A_WindowClosed?.Invoke(); }','else { if (rewardNeedsUnpause) MyTime.Unpause(); A_WindowClosed?.Invoke(); }','reward close native unpause') if 'else { MyTime.Unpause(); A_WindowClosed?.Invoke(); }' in text or 'else { if (rewardNeedsUnpause) MyTime.Unpause(); A_WindowClosed?.Invoke(); }' in text else unique_regex(text,r'else\s*\{\s*MyTime\.Unpause\(\);\s*A_WindowClosed\?\.Invoke\(\);\s*\}',lambda m:m[0].replace('MyTime.Unpause();','if (rewardNeedsUnpause) MyTime.Unpause();',1),'if (rewardNeedsUnpause) MyTime.Unpause();','reward close native unpause')
    # With non-blocking solo rewards a player can die with a native window open.
    # Close it through OnClose, without selecting or applying a reward.
    text=unique_regex(text,r'(?P<i>^[ \t]*)rewardQueue\.Clear\(\);\n(?P=i)nextMapQueue\.Clear\(\);',lambda m:m[0]+'\n'+m['i']+'''if (!OmniSafeTouchPolicy.InMultiplayer && !OmniSafeTouchPolicy.ShouldUnpauseReward && activeEncounterWindow != null)
            {
                activeEncounterWindow.OnClose();
                OmniSafeTouchPolicy.End(this);
                activeEncounterWindow = null;
                encounterInProgress = false;
            }''','if (!OmniSafeTouchPolicy.InMultiplayer && !OmniSafeTouchPolicy.ShouldUnpauseReward && activeEncounterWindow != null)','clear open nonblocking solo reward on death')
    return text


def levelup(text):
    return patch(text,'MyTime.Unpause();','if (OmniSafeTouchPolicy.ShouldUnpauseReward) MyTime.Unpause();','native levelup reward unpause')


def touch(text):
    old='(!OmniSafeTouchPolicy.InMultiplayer || UiManager.Instance.pause == null || !UiManager.Instance.pause.IsPaused()) &&'
    new=old+'\n                       (!OmniSafeTouchPolicy.Active || UiManager.Instance.pause == null || !UiManager.Instance.pause.IsPaused()) &&'
    return patch(text,old,new,'solo pause menu takes priority over touch overlay')


def game(text):
    old='Transform playerTransform = currentPlayer.transform;'
    new='''Transform playerTransform = currentPlayer.transform;
        // This is the final death coroutine, not OmniBonk's temporary spectator
        // death or OpenBonk's retry prompt. Remove Rigidbody interpolation's
        // cached standing pose before animating the native transform.
        var deathBody = currentPlayer.GetComponent<Rigidbody>();
        if (deathBody != null)
        {
            deathBody.interpolation = RigidbodyInterpolation.None;
            deathBody.isKinematic = true;
        }'''
    text=patch(text,old,new,'final death physics pose ownership')
    old='if (UiManager.Instance != null && UiManager.Instance.deathScreen != null) UiManager.Instance.deathScreen.StartDeathScreen();'
    new='''// Commit the exact final native 90-degree pose to both the transform and
        // the physics body. The results camera must not see the old standing pose.
        Quaternion finalDeathRotation = Quaternion.AngleAxis(90f, rotationAxis);
        Vector3 finalDeathPosition = rotationPoint + finalDeathRotation * radius;
        Quaternion finalDeathPose = finalDeathRotation * initialRotation;
        if (deathBody != null)
        {
            deathBody.position = finalDeathPosition;
            deathBody.rotation = finalDeathPose;
        }
        playerTransform.SetPositionAndRotation(finalDeathPosition, finalDeathPose);
        Debug.Log("[OB37.14 death] final tilt=" + Quaternion.Angle(initialRotation, finalDeathPose));
        '''+old
    # OB37.14 originally used the unqualified Debug class. The woven GameManager
    # also imports System.Diagnostics, so migrate the installed source exactly.
    previous = new
    new = new.replace('Debug.Log("[OB37.14 death]', 'UnityEngine.Debug.Log("[OB37.14 death]')
    if previous in text:
        if text.count(previous) != 1 or new in text:
            raise ValueError('final death diagnostic: ambiguous prior source')
        return text.replace(previous,new,1)
    return patch(text,old,new,'retain completed native death animation')


def renderer(text):
    old='private void Update()\n\t{\n\t\tif (activeMaterials == null'
    new='''private bool IsFinalLocalCorpse() => GameManager.Instance != null && GameManager.Instance.isGameOver &&
        MyPlayer.Instance != null && MyPlayer.Instance.playerRenderer == this &&
        MyPlayer.Instance.inventory?.playerHealth?.IsDead() == true;

    private void Update()
\t{
        if (IsFinalLocalCorpse()) return;
\t\tif (activeMaterials == null'''
    if old in text or new in text:
        text=patch(text,old,new,'do not rotate final dead local renderer upright')
    else:
        text=unique_regex(text,r'private void Update\(\)\s*\{\s*if \(activeMaterials == null',lambda m:new,'private bool IsFinalLocalCorpse()','do not rotate final dead local renderer upright')
    return patch(text,'if (animator != null) animator.speed = paused ? 0f : 1f;', 'if (animator != null) animator.speed = paused || IsFinalLocalCorpse() ? 0f : 1f;','final death stays frozen after unpause')


def changes(root):
    if (root/'Temp/UnityLockfile').exists():raise ValueError('Close Unity first')
    edits={}
    for rel,fn in ((POLICY,policy),(ENCOUNTER,encounter),(LEVELUP,levelup),(TOUCH,touch),(GAME,game),(RENDERER,renderer)):
        p=root/rel
        if p.is_symlink() or not p.is_file() or root not in p.resolve().parents:raise ValueError(str(rel))
        old=p.read_text(encoding='utf-8-sig');new=fn(old)
        if old!=new:edits[p]=new
    return edits


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('workspace',type=Path);parser.add_argument('--check',action='store_true');a=parser.parse_args()
    root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check:print(f'OB37.14 solo/death preflight: {len(edits)} edits, no writes.');return
    if not edits:print('OB37.14 solo layout/death already installed.');return
    backup=root.parent/f'omni-solo-layout-backup-{time.time_ns()}'
    for f in edits:
        saved=backup/f.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,saved)
    try:
        for f,s in edits.items():f.write_text(s,encoding='utf-8')
    except Exception:
        for f in edits:shutil.copy2(backup/f.relative_to(root),f)
        raise
    print(f'OB37.14 solo layout/death installed ({len(edits)} files); backup {backup}')

if __name__=='__main__':main()
