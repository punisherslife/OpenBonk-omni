using System;
using UnityEngine;
using Assets.Scripts.Managers;
using Assets.Scripts.UI.InGame.Rewards;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using System.Collections.Generic;

// Compiled into OpenBonk before IL2CPP. The real OmniBonk game-session adapter
// registers the predicate. A socket connection or lobby alone is not a run.
internal static class OmniSafeTouchPolicy
{
    internal static Func<bool> IsOmniBonkRun;
    internal static bool Enabled = true;
    private static object owner;
    private static Transform rewardRoot;
    private static readonly List<GraphicRaycaster> rewardRaycasters = new List<GraphicRaycaster>();
    private static readonly List<RaycastResult> nativeHits = new List<RaycastResult>();

    internal static bool Active
    {
        get
        {
#if UNITY_ANDROID && !UNITY_EDITOR
            return Enabled && IsOmniBonkRun != null && IsOmniBonkRun() &&
                   SaveManager.Instance?.config?.cfControlSettings != null &&
                   SaveManager.Instance.config.cfControlSettings.touch_controls != 0 &&
                   (rewardRoot != null || UiManager.Instance?.encounterWindows?.HasEncounter() == true);
#else
            return false;
#endif
        }
    }

    // Called synchronously before Open invokes native button setup. No LateUpdate
    // or delayed source-order race is needed to decide whether UI keys are safe.
    internal static void BeforeOpen(object encounterOwner, BaseEncounterWindow window)
    {
        owner = encounterOwner;
        rewardRoot = window != null ? window.transform : null;
        if (window is LevelupScreen levelup && levelup.window != null)
            rewardRoot = levelup.window.transform;
        if (Active)
        {
            ButtonManager.SetNull();
            if (SelectionArrow.Instance != null) SelectionArrow.Instance.Hide();
        }
        RefreshRaycasters();
    }

    internal static void AfterOpen(object encounterOwner)
    {
        if (ReferenceEquals(owner, encounterOwner)) RefreshRaycasters();
    }

    internal static void End(object encounterOwner)
    {
        if (!ReferenceEquals(owner, encounterOwner)) return;
        owner = null;
        rewardRoot = null;
        rewardRaycasters.Clear();
        nativeHits.Clear();
    }

    // Session teardown must call this before the next solo run or lobby scene.
    internal static void ClearSession()
    {
        owner = null;
        rewardRoot = null;
        rewardRaycasters.Clear();
        nativeHits.Clear();
        IsOmniBonkRun = null;
    }

    private static void RefreshRaycasters()
    {
        rewardRaycasters.Clear();
        if (!Active || rewardRoot == null) return;
        foreach (var r in rewardRoot.GetComponentsInParent<GraphicRaycaster>(true)) AddRaycaster(r);
        foreach (var r in rewardRoot.GetComponentsInChildren<GraphicRaycaster>(true)) AddRaycaster(r);
    }

    private static void AddRaycaster(GraphicRaycaster r)
    {
        if (r != null && !(r is OmniSafeTouchRaycaster) && !rewardRaycasters.Contains(r)) rewardRaycasters.Add(r);
    }

    private static bool IsInsideReward(GameObject go) => go != null && rewardRoot != null &&
        (go.transform == rewardRoot || go.transform.IsChildOf(rewardRoot));

    private static bool NativeInteractiveHit(GameObject go)
    {
        if (!IsInsideReward(go)) return false;
        // Ignore the giant background graphic itself. All actual interactive
        // descendants (including scroll and hover targets) retain native pointer events.
        var selectable = go.GetComponentInParent<Selectable>();
        if (selectable != null && IsInsideReward(selectable.gameObject)) return true;
        if (ChildHandler<IPointerClickHandler>(go) || ChildHandler<IPointerDownHandler>(go) ||
            ChildHandler<IDragHandler>(go) || ChildHandler<IScrollHandler>(go) || ChildHandler<IPointerEnterHandler>(go)) return true;
        return false;
    }

    private static bool ChildHandler<T>(GameObject go) where T : IEventSystemHandler
    {
        var handler = ExecuteEvents.GetEventHandler<T>(go);
        return IsInsideReward(handler) && handler.transform != rewardRoot;
    }

    // Query only the active encounter's original canvas raycasters. Do not call
    // EventSystem.RaycastAll here: that would recurse into our own raycaster.
    internal static bool RewardOwnsTouch(PointerEventData pointer)
    {
        if (!Active || rewardRoot == null) return false;
        foreach (var raycaster in rewardRaycasters)
        {
            if (raycaster == null || !raycaster.isActiveAndEnabled) continue;
            nativeHits.Clear();
            raycaster.Raycast(pointer, nativeHits);
            foreach (var hit in nativeHits)
                if (NativeInteractiveHit(hit.gameObject)) { nativeHits.Clear(); return true; }
        }
        nativeHits.Clear();
        return false;
    }

    internal static bool BlockUiAction(string action)
    {
        if (!Active || string.IsNullOrEmpty(action)) return false;
        return string.Equals(action,"UIHorizontal",StringComparison.OrdinalIgnoreCase) ||
               string.Equals(action,"UIVertical",StringComparison.OrdinalIgnoreCase) ||
               string.Equals(action,"UISubmit",StringComparison.OrdinalIgnoreCase) ||
               string.Equals(action,"UICancel",StringComparison.OrdinalIgnoreCase) ||
               string.Equals(action,"UIAbort",StringComparison.OrdinalIgnoreCase) ||
               string.Equals(action,"UIShoulderLeft",StringComparison.OrdinalIgnoreCase) ||
               string.Equals(action,"UIShoulderRight",StringComparison.OrdinalIgnoreCase);
    }
}

// Native touch overlay remains rendered at its original sorting order. At a
// reward option, yield the pointer to the underlying actual Unity reward UI.
// A drag started on a gameplay control continues through Unity's existing
// pointer capture; no synthetic mouse events and no duplicate item selection.
internal sealed class OmniSafeTouchRaycaster : GraphicRaycaster
{
    public override void Raycast(PointerEventData eventData, List<RaycastResult> resultAppendList)
    {
        if (OmniSafeTouchPolicy.RewardOwnsTouch(eventData)) return;
        base.Raycast(eventData, resultAppendList);
    }
}
