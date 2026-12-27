using TMPro;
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
    internal static bool Enabled { get => OmniSafeAndroidSettings.Enabled; set => OmniSafeAndroidSettings.Enabled=value; }
    internal static bool InMultiplayer => IsOmniBonkRun != null && IsOmniBonkRun();
    internal static bool HideRewardEffects => Enabled && InMultiplayer && OmniSafeAndroidSettings.HideEffects;
    private static RectTransform layoutRoot;
    private static Vector2 originalPosition;
    private static Vector3 originalScale;
    private static bool chestLayout;
    private static readonly Vector3[] layoutCorners = new Vector3[4];
    private static object owner;
    private static Transform rewardRoot;
    private static readonly List<GraphicRaycaster> rewardRaycasters = new List<GraphicRaycaster>();
    private static readonly List<RaycastResult> nativeHits = new List<RaycastResult>();

    internal static bool Active
    {
        get
        {
#if (UNITY_ANDROID && !UNITY_EDITOR) || OMNIBONK_COMPILE_DIAGNOSTICS
            return Enabled && InMultiplayer &&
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
        MicrowavePanel.Clear();
        RestoreLayout();
        owner = encounterOwner;
        rewardRoot = window != null ? window.transform : null;
        if (window is LevelupScreen levelup && levelup.window != null)
            rewardRoot = levelup.window.transform;
        if (Enabled && InMultiplayer && rewardRoot is RectTransform rect && rect.parent is RectTransform && rect.GetComponent<Canvas>() == null)
        {
            layoutRoot = rect;
            originalPosition = rect.anchoredPosition;
            originalScale = rect.localScale;
            chestLayout = window is ChestWindowUi;
            ApplyLayout();
        }
        if (Active)
        {
            ButtonManager.SetNull();
            if (SelectionArrow.Instance != null) SelectionArrow.Instance.Hide();
        }
        AchievementPopup.SetOmniBonkForeground(false, Enabled && InMultiplayer && rewardRoot != null);
        RefreshRaycasters();
    }

    internal static void InspectItem(MicrowaveItemButton slot,Func<string> text)
    {
        if(!Active||rewardRoot==null||!slot.transform.IsChildOf(rewardRoot))return;
        try { MicrowavePanel.Show(rewardRoot as RectTransform,rewardRoot.GetComponentInChildren<TMPro.TMP_Text>(),text()); }
        catch(Exception ex){Debug.LogWarning("[OmniBonk OB32] description: "+ex.GetType().Name);}
    }
    internal static void AfterOpen(object encounterOwner)
    {
        if (ReferenceEquals(owner, encounterOwner))
        {
            ApplyLayout();
            RefreshRaycasters();
        }
    }

    internal static void End(object encounterOwner)
    {
        if (!ReferenceEquals(owner, encounterOwner)) return;
        AchievementPopup.SetOmniBonkForeground(false,false);
        MicrowavePanel.Clear();
        RestoreLayout();
        owner = null;
        rewardRoot = null;
        rewardRaycasters.Clear();
        nativeHits.Clear();
    }

    // Session teardown must call this before the next solo run or lobby scene.
    internal static void ClearSession()
    {
        AchievementPopup.SetOmniBonkForeground(false,false);
        MicrowavePanel.Clear();
        RestoreLayout();
        owner = null;
        rewardRoot = null;
        rewardRaycasters.Clear();
        nativeHits.Clear();
        IsOmniBonkRun = null;
    }

    // User offsets are percentages of the actual native parent rect, not pixels.
    // Always calculate from the captured prefab transform; never compound scales.
    private static void ApplyLayout()
    {
        if (layoutRoot == null || !(layoutRoot.parent is RectTransform parent)) return;
        var values = OmniSafeAndroidSettings.Layout(chestLayout);
        layoutRoot.localScale = originalScale * values.z;
        layoutRoot.anchoredPosition = originalPosition + new Vector2(parent.rect.width * values.x, parent.rect.height * values.y);
        if(values.x != 0 || values.y != 0 || values.z != 1) ClampToParent(parent);
    }

    private static void ClampToParent(RectTransform parent)
    {
        // Use the original UI's real bounds, plus the display safe area when
        // the parent is part of a screen-space canvas. Leave neutral layout alone.
        Rect available = parent.rect;
        var canvas = parent.GetComponentInParent<Canvas>();
        if (canvas != null && canvas.renderMode != RenderMode.WorldSpace)
        {
            var camera = canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : canvas.worldCamera;
            Rect safe = Screen.safeArea;
            if (safe.width > 0 && safe.height > 0 &&
                RectTransformUtility.ScreenPointToLocalPointInRectangle(parent,safe.min,camera,out var bottomLeft) &&
                RectTransformUtility.ScreenPointToLocalPointInRectangle(parent,safe.max,camera,out var topRight))
            {
                float x0=Mathf.Max(available.xMin,bottomLeft.x),x1=Mathf.Min(available.xMax,topRight.x);
                float y0=Mathf.Max(available.yMin,bottomLeft.y),y1=Mathf.Min(available.yMax,topRight.y);
                if(x1>x0&&y1>y0)available=Rect.MinMaxRect(x0,y0,x1,y1);
            }
        }
        layoutRoot.GetWorldCorners(layoutCorners);
        float minX=float.PositiveInfinity,maxX=float.NegativeInfinity,minY=float.PositiveInfinity,maxY=float.NegativeInfinity;
        foreach(var corner in layoutCorners)
        {
            Vector3 local=parent.InverseTransformPoint(corner);
            minX=Mathf.Min(minX,local.x);maxX=Mathf.Max(maxX,local.x);
            minY=Mathf.Min(minY,local.y);maxY=Mathf.Max(maxY,local.y);
        }
        float dx=ClampShift(minX,maxX,available.xMin,available.xMax);
        float dy=ClampShift(minY,maxY,available.yMin,available.yMax);
        layoutRoot.anchoredPosition+=new Vector2(dx,dy);
    }

    private static float ClampShift(float min,float max,float low,float high)
    {
        if(max-min>high-low)return 0; // A larger native rect cannot fit without changing its requested scale.
        return min<low?low-min:max>high?high-max:0;
    }

    private static void RestoreLayout()
    {
        if (layoutRoot != null)
        {
            layoutRoot.anchoredPosition = originalPosition;
            layoutRoot.localScale = originalScale;
        }
        layoutRoot = null;
    }

    // Only the native reward UI / local player celebration objects call this.
    // Chest-opening tier beams and item reveal effects do not use this hook.
    internal static bool SetRewardEffect(GameObject effect, bool requested)
    {
        if (effect == null) return false;
        if (requested && HideRewardEffects)
        {
            foreach (var particle in effect.GetComponentsInChildren<ParticleSystem>(true))
                particle.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            effect.SetActive(false);
            return false;
        }
        effect.SetActive(requested);
        return requested;
    }

    // Keep the native level-up audio source active when it shares the visual
    // particle root. Stop and clear particles before the next render; native
    // OnLevelUp still plays its own audio and stops the effect on its native timer.
    internal static bool SetPlayerLevelupEffect(ParticleSystem particles, AudioSource sound)
    {
        if (particles == null) return false;
        var effect = particles.gameObject;
        if (HideRewardEffects && sound != null &&
            (sound.transform == effect.transform || sound.transform.IsChildOf(effect.transform)))
        {
            effect.SetActive(true);
            foreach (var child in effect.GetComponentsInChildren<ParticleSystem>(true))
                child.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
            return false;
        }
        return SetRewardEffect(effect, true);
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

// Local preferences only. No change to network payloads or vanilla solo saves.
// Defaults use the original prefab positions: the user can choose the offset.
internal static class OmniSafeAndroidSettings
{
    private const string Prefix = "OmniSafeMenu.Android.";
    private static bool loaded;
    private static bool enabled = true, hideEffects = true;
    private static Vector3 reward = new Vector3(0,0,1), chest = new Vector3(0,0,1);
    private static void Load()
    {
        if (loaded) return;
        loaded = true;
        enabled = PlayerPrefs.GetInt(Prefix+"Enabled", 1) != 0;
        hideEffects = PlayerPrefs.GetInt(Prefix+"HideEffects", 1) != 0;
        reward = Read("Rewards");
        chest = Read("Chest");
    }
    private static Vector3 Read(string key) => Clamp(new Vector3(
        PlayerPrefs.GetFloat(Prefix+key+".X",0),PlayerPrefs.GetFloat(Prefix+key+".Y",0),
        PlayerPrefs.GetFloat(Prefix+key+".Scale",1)));
    private static float Safe(float v,float fallback,float min,float max)
        => float.IsNaN(v)||float.IsInfinity(v)?fallback:Mathf.Clamp(v,min,max);
    private static Vector3 Clamp(Vector3 v) => new Vector3(Safe(v.x,0,-.25f,.25f), Safe(v.y,0,-.25f,.25f), Safe(v.z,1,.5f,1f));
    internal static bool Enabled {get{Load();return enabled;}set{Load();enabled=value;PlayerPrefs.SetInt(Prefix+"Enabled",value?1:0);}}
    internal static bool HideEffects {get{Load();return hideEffects;}set{Load();hideEffects=value;PlayerPrefs.SetInt(Prefix+"HideEffects",value?1:0);}}
    internal static Vector3 Layout(bool isChest){Load();return isChest?chest:reward;}
    internal static void SetLayout(bool isChest,Vector3 value)
    {
        Load();value=Clamp(value);
        if(isChest)chest=value;else reward=value;
        string key=Prefix+(isChest?"Chest":"Rewards");
        PlayerPrefs.SetFloat(key+".X",value.x);PlayerPrefs.SetFloat(key+".Y",value.y);PlayerPrefs.SetFloat(key+".Scale",value.z);
    }
    internal static void Save()=>PlayerPrefs.Save();
}


internal static class FreeBand
{
    // Rectangles are already projected onto the proposed column.
    internal static bool Find(List<(float low,float high)> blocks,float bottom,float top,float height,out float y)
    {
        blocks.Sort((a,b)=>b.high.CompareTo(a.high));
        foreach(var b in blocks){
            if(top-height>=b.high)break;
            if(b.low<top)top=b.low;
        }
        y=top-height/2;
        return top-height>=bottom;
    }
}


internal static class MicrowavePanel
{
    static TextMeshProUGUI label;
    internal static void Clear(){
        if(label!=null){label.gameObject.SetActive(false);UnityEngine.Object.Destroy(label.gameObject);}
        label=null;
    }
    internal static void Hide(){if(label!=null&&label.enabled)label.enabled=false;}
    internal static void Show(RectTransform root,TMP_Text source,string text){
        Hide();
        if(root==null||source==null||string.IsNullOrWhiteSpace(text))return;
        if(label==null){
            var obj=new GameObject("OmniSafe.ItemDescription");
            var r=obj.AddComponent<RectTransform>();
            r.SetParent(root,false);
            obj.AddComponent<LayoutElement>().ignoreLayout=true;
            r.anchorMin=r.anchorMax=root.pivot;
            r.pivot=new Vector2(.5f,.5f);
            label=obj.AddComponent<TextMeshProUGUI>();
            label.raycastTarget=false;label.enabled=false;
            label.alignment=TextAlignmentOptions.Center;
            label.enableAutoSizing=true;label.fontSizeMin=18;label.fontSizeMax=32;
            label.enableWordWrapping=true;label.overflowMode=TextOverflowModes.Truncate;
        }
        var box=root.rect;
        float width=Mathf.Min(740,box.width-24);
        if(width<180)return;
        var blocks=new List<(float low,float high)>();
        void Visit(Transform t){
            if(!t.gameObject.activeInHierarchy||t==label.transform)return;
            var rect=t.GetComponent<RectTransform>();
            if(rect!=null&&(t.GetComponent<Graphic>()!=null||t.GetComponent<MicrowaveItemButton>()!=null||t.GetComponent<Selectable>()!=null)){
                var q=rect.rect;
                Vector3 Point(float x,float y)=>root.InverseTransformPoint(rect.TransformPoint(new Vector3(x,y,0)));
                var a=Point(q.xMin,q.yMin);var b=Point(q.xMax,q.yMax);
                var c=Point(q.xMin,q.yMax);var d=Point(q.xMax,q.yMin);
                float left=Mathf.Min(a.x,b.x,c.x,d.x),right=Mathf.Max(a.x,b.x,c.x,d.x);
                float low=Mathf.Min(a.y,b.y,c.y,d.y),high=Mathf.Max(a.y,b.y,c.y,d.y);
                // A backdrop wrapping the entire window is behind all content.
                bool backdrop=left<=box.xMin+1&&right>=box.xMax-1&&low<=box.yMin+1&&high>=box.yMax-1&&t.GetComponent<Image>()!=null&&t.GetComponent<Selectable>()==null&&t.GetComponent<MicrowaveItemButton>()==null;
                if(!backdrop&&left<box.center.x+width/2&&right>box.center.x-width/2)
                    blocks.Add((low-6,high+6));
            }
            for(int i=0;i<t.childCount;i++)Visit(t.GetChild(i));
        }
        for(int i=0;i<root.childCount;i++)Visit(root.GetChild(i));
        foreach(float height in new[]{138f,96f,66f}){
            if(!FreeBand.Find(blocks,box.yMin+8,box.yMax-8,height,out float y))continue;
            label.rectTransform.sizeDelta=new Vector2(width,height);
            label.rectTransform.anchoredPosition=new Vector2(box.center.x,y);
            label.font=source.font;label.text=text;label.enabled=true;return;
        }
    }
}
