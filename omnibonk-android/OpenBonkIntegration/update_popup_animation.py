#!/usr/bin/env python3
"""OB37.11: PC-equivalent reward-root animation on Android; no reward/input/network changes."""
from pathlib import Path
import argparse, shutil, time
from update_enemy_sync import ROOT, patch

POLICY=ROOT/'OmniSafeTouchPolicy.cs'
ENCOUNTER=ROOT/'Assets/Scripts/UI/InGame/Levelup/EncounterWindows.cs'
SCALE=ROOT/'ScaleOnAwake.cs'
UI=ROOT/'UiAnimation.cs'
PULSE=ROOT/'AnimateUi.cs'

def policy(text):
    old='''    private static Vector3 originalScale;
    private static bool chestLayout;'''
    new='''    private static Vector3 originalScale;
    private static Vector3 settledScale;
    private static float openingElapsed;
    private static int openingFrame;
    private static bool openingPending, layoutApplied;
    private static int openingCount, openingSamples, openingSlowFrames;
    private static float openingWorstFrame;
    private static bool chestLayout;'''
    text=patch(text,old,new,'popup animation state')
    old='''        owner = encounterOwner;
        rewardRoot = window != null ? window.transform : null;'''
    new='''        owner = encounterOwner;
        openingPending = true;
        rewardRoot = window != null ? window.transform : null;'''
    text=patch(text,old,new,'popup ownership')
    old='''            originalPosition = rect.anchoredPosition;
            originalScale = rect.localScale;
            chestLayout = window is ChestWindowUi;
            ApplyLayout();'''
    new='''            originalPosition = rect.anchoredPosition;
            var nativeScale = rect.GetComponent<ScaleOnAwake>();
            originalScale = nativeScale != null ? nativeScale.OmniSafeRestingScale : rect.localScale;
            chestLayout = window is ChestWindowUi;
            // Do not write a scaled pose before activation: ScaleOnAwake
            // captures its prefab default on the first native OnEnable.
            openingElapsed = 0f;
            openingFrame = Time.frameCount;'''
    text=patch(text,old,new,'capture unmodified native rest pose')
    old='''        AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);
        RefreshRaycasters();'''
    new='''        AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);
        // Open is synchronous. Rebuild the canvas cache once after native
        // controls exist, rather than scanning the inactive UI first.
        rewardRaycasters.Clear();'''
    text=patch(text,old,new,'one native raycaster discovery per popup')
    old='''    internal static void AfterOpen(object encounterOwner)
    {
        if (ReferenceEquals(owner, encounterOwner))
        {
            ApplyLayout();
            RefreshRaycasters();
        }
    }'''
    new='''    internal static void AfterOpen(object encounterOwner)
    {
        // A native Open may synchronously finish and open the next reward.
        // Consume each current opening exactly once, even with nested calls.
        if (!ReferenceEquals(owner, encounterOwner) || !openingPending) return;
        openingPending = false;
        ApplyLayout();
        RefreshRaycasters();
    }

    // Only the exact reward root has an alternate opening animation.
    // Native chest item reveal, child fades, beams and other UI stay native.
    internal static bool OwnsRootAnimation(Transform target)
        => layoutRoot != null && target == layoutRoot;

    // Exact PC OmniSafeMenu opening curve and hitch-resistant time step.
    internal static float OpeningFactor(float elapsed)
    {
        float t = Mathf.Clamp01(elapsed / .30f);
        return .72f + .28f * (t * t * (3f - 2f * t));
    }

    internal static float AnimationStep(float elapsed, float delta)
        => Mathf.Min(.30f, elapsed + Mathf.Clamp(delta, 0f, .033f));

    internal static void LateLayout(object encounterOwner)
    {
        if (!layoutApplied || openingElapsed >= .30f || !ReferenceEquals(owner, encounterOwner) ||
            layoutRoot == null || !layoutRoot.gameObject.activeInHierarchy || openingFrame == Time.frameCount) return;
        openingFrame = Time.frameCount;
        float delta = Time.unscaledDeltaTime;
        // Opening-only counters; report once on session end, not per popup/frame.
        openingSamples++;
        if (delta > .025f) openingSlowFrames++;
        openingWorstFrame = Mathf.Max(openingWorstFrame, delta);
        openingElapsed = AnimationStep(openingElapsed, delta);
        Vector3 scale = settledScale * OpeningFactor(openingElapsed);
        if (layoutRoot.localScale != scale) layoutRoot.localScale = scale;
    }'''
    text=patch(text,old,new,'PC opening curve and frame-scoped animation')
    old='''        var values = OmniSafeAndroidSettings.Layout(chestLayout);
        layoutRoot.localScale = originalScale * values.z;
        layoutRoot.anchoredPosition = originalPosition + new Vector2(parent.rect.width * values.x, parent.rect.height * values.y);
        if(values.x != 0 || values.y != 0 || values.z != 1) ClampToParent(parent);'''
    new='''        var values = OmniSafeAndroidSettings.Layout(chestLayout);
        settledScale = originalScale * values.z;
        Vector2 position = originalPosition + new Vector2(parent.rect.width * values.x, parent.rect.height * values.y);
        if (layoutRoot.anchoredPosition != position) layoutRoot.anchoredPosition = position;
        // Clamp the final requested size once, without ever showing that full
        // size before the first .72-scale animation frame.
        if(values.x != 0 || values.y != 0 || values.z != 1) ClampToParent(parent);
        openingElapsed = 0f;
        openingFrame = Time.frameCount;
        layoutApplied = true;
        openingCount++;
        Vector3 firstScale = settledScale * OpeningFactor(0f);
        if (layoutRoot.localScale != firstScale) layoutRoot.localScale = firstScale;'''
    text=patch(text,old,new,'settled layout before animation without full-size flash')
    old='''        layoutRoot.GetWorldCorners(layoutCorners);
        float minX=float.PositiveInfinity,maxX=float.NegativeInfinity,minY=float.PositiveInfinity,maxY=float.NegativeInfinity;
        foreach(var corner in layoutCorners)
        {
            Vector3 local=parent.InverseTransformPoint(corner);'''
    new='''        // The root is a direct child of parent. Calculate the same world-
        // corners-in-parent bounds from its settled local TRS without forcing
        // a native full-size transform write or per-frame geometry work.
        layoutRoot.GetLocalCorners(layoutCorners);
        Matrix4x4 settled = Matrix4x4.TRS(layoutRoot.localPosition, layoutRoot.localRotation, settledScale);
        float minX=float.PositiveInfinity,maxX=float.NegativeInfinity,minY=float.PositiveInfinity,maxY=float.NegativeInfinity;
        foreach(var corner in layoutCorners)
        {
            Vector3 local=settled.MultiplyPoint3x4(corner);'''
    text=patch(text,old,new,'safe-area bounds of settled native root')
    old='''        layoutRoot.anchoredPosition+=new Vector2(dx,dy);'''
    new='''        if (dx != 0f || dy != 0f) layoutRoot.anchoredPosition+=new Vector2(dx,dy);'''
    text=patch(text,old,new,'skip no-op layout write')
    old='''        layoutRoot = null;
    }

    // Only the native reward UI'''
    new='''        layoutRoot = null;
        openingPending = layoutApplied = false;
        openingElapsed = 0f;
    }

    // Only the native reward UI'''
    text=patch(text,old,new,'reset animation on native close and session teardown')
    old='''        IsOmniBonkRun = null;'''
    new='''        if (openingCount > 0)
            Debug.Log("[OB37.11 popup] " + openingCount + " openings, " + openingSamples +
                " animation frames, " + openingSlowFrames + " over 25ms, worst=" +
                (openingWorstFrame * 1000f).ToString("F1") + "ms");
        openingCount = openingSamples = openingSlowFrames = 0;
        openingWorstFrame = 0f;
        IsOmniBonkRun = null;'''
    return patch(text,old,new,'aggregate opening timing at session end')

def scale(text):
    old='''\tprivate void OnEnable()
\t{
\t\tif (defaultScale == Vector3.zero) FindScale();
\t\ttransform.localScale = Vector3.zero;'''
    new='''    internal Vector3 OmniSafeRestingScale => defaultScale != Vector3.zero ? defaultScale : transform.localScale;

\tprivate void OnEnable()
\t{
\t\tif (defaultScale == Vector3.zero) FindScale();
        // Preserve the native rest pose. Only the exact active popup root is
        // animated by OmniSafeMenu, on the same curve as the PC implementation.
        if (OmniSafeTouchPolicy.OwnsRootAnimation(transform)) { t = 1f; return; }
\t\ttransform.localScale = Vector3.zero;'''
    text=patch(text,old,new,'native ScaleOnAwake root handoff')
    old='''\t\tif (t >= 1f) return;
\t\tt += Time.deltaTime / scaleTime;'''
    new='''\t\tif (t >= 1f) return;
        if (OmniSafeTouchPolicy.OwnsRootAnimation(transform)) { t = 1f; return; }
\t\tt += Time.deltaTime / scaleTime;'''
    return patch(text,old,new,'stop only a competing active root animation')

def ui(text):
    old='''\t\tif (element == null) return;
\t\tfromScale = element.transform.localScale.x;'''
    new='''\t\tif (element == null) return;
        if (OmniSafeTouchPolicy.OwnsRootAnimation(element.transform)) { scaleTimer = 1f; return; }
\t\tfromScale = element.transform.localScale.x;'''
    text=patch(text,old,new,'native alternate scale setter root only')
    old='''\t\tif (scaleTimer >= 1f || element == null || scaleTimespan <= 0f) return;
\t\tscaleTimer = Mathf.Clamp01'''
    new='''\t\tif (scaleTimer >= 1f || element == null || scaleTimespan <= 0f) return;
        if (OmniSafeTouchPolicy.OwnsRootAnimation(element.transform)) { scaleTimer = 1f; return; }
\t\tscaleTimer = Mathf.Clamp01'''
    return patch(text,old,new,'preserve native child fades and scale animations')

def pulse(text):
    return patch(text,'if (animateScale) transform.localScale =','if (animateScale && !OmniSafeTouchPolicy.OwnsRootAnimation(transform)) transform.localScale =','native only competing root pulse suppression')

def encounter(text):
    return patch(text,'closedEncounterThisFrame = false;','closedEncounterThisFrame = false;\n            OmniSafeTouchPolicy.LateLayout(this);','native post-animation encounter late tick')

def changes(root):
    if (root/'Temp/UnityLockfile').exists(): raise ValueError('Close Unity first')
    edits={}
    for rel,fn in ((POLICY,policy),(ENCOUNTER,encounter),(SCALE,scale),(UI,ui),(PULSE,pulse)):
        f=root/rel
        if not f.is_file() or f.is_symlink() or root not in f.resolve().parents:
            raise ValueError(f'Native source missing: {rel}')
        before=f.read_text(encoding='utf-8-sig');after=fn(before)
        if before!=after:edits[f]=after
    return edits

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace',type=Path);parser.add_argument('--check',action='store_true')
    a=parser.parse_args();root=a.workspace.expanduser().resolve();edits=changes(root)
    if a.check:print(f'OB37.11 popup animation preflight: {len(edits)} edits, no writes.');return
    if not edits:print('OB37.11 popup animation already installed.');return
    backup=root.parent/f'omni-popup-animation-backup-{time.time_ns()}'
    for f in edits:
        saved=backup/f.relative_to(root);saved.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,saved)
    try:
        for f,s in edits.items():f.write_text(s,encoding='utf-8')
    except Exception:
        for f in edits:shutil.copy2(backup/f.relative_to(root),f)
        raise
    print(f'OB37.11 popup animation installed ({len(edits)} source files), backup {backup}')

if __name__=='__main__':main()
