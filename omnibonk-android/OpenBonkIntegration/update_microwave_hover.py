#!/usr/bin/env python3
"""Bind inspection to actual pointer events; preserve native microwave clicks."""
from pathlib import Path
import argparse, re, shutil, textwrap, time
ROOT=Path('Assets/Scripts/Assembly-CSharp')

def patch(text, old, new, label):
    if text.count(new)==1:return text
    if text.count(old)!=1:raise ValueError(f'{label}: missing/ambiguous anchor {old[:100]!r}')
    return text.replace(old,new,1)

SLOT_INTERFACES='UnityEngine.EventSystems.IPointerEnterHandler, UnityEngine.EventSystems.IPointerDownHandler, UnityEngine.EventSystems.IPointerExitHandler'
POINTER_METHODS='''    // Unity pointer hover is distinct from keyboard/controller selection.
    public void OnPointerEnter(UnityEngine.EventSystems.PointerEventData e) { InspectPointerItem(); }
    public void OnPointerDown(UnityEngine.EventSystems.PointerEventData e) { InspectPointerItem(); }
    public void OnPointerExit(UnityEngine.EventSystems.PointerEventData e) { OmniSafeTouchPolicy.EndInspectItem(this); }
    private void InspectPointerItem()
    {
        if (OmniSafeTouchPolicy.Active && itemData != null)
            OmniSafeTouchPolicy.InspectItem(this, () => itemData.GetName() + "\\n" + itemData.GetDescription());
    }

'''
def patch_slot(text):
    text=patch(text,'public class MicrowaveItemButton : MyButton','public class MicrowaveItemButton : MyButton, '+SLOT_INTERFACES,'native microwave button')
    m=list(re.finditer(r'^([ \t]*)public[ \t]+override[ \t]+void[ \t]+StartHover[ \t]*\([ \t]*\)',text,re.MULTILINE))
    if len(m)!=1:raise ValueError('native microwave StartHover differs')
    anchor=m[0].group(0);indent=m[0].group(1)
    methods=textwrap.indent(textwrap.dedent(POINTER_METHODS),indent)
    text=patch(text,anchor,methods+anchor,'pointer inspection')
    return text

def _patch_pointer_policy(text):
    pairs=[
        ('''        if(!Active||rewardRoot==null||!slot.transform.IsChildOf(rewardRoot))return;
        try { MicrowavePanel.Show(rewardRoot as RectTransform,rewardRoot.GetComponentInChildren<TMPro.TMP_Text>(),text()); }
        catch(Exception ex){Debug.LogWarning("[OmniBonk OB32] description: "+ex.GetType().Name);}
    }
    internal static void AfterOpen''',
         '''        if (!Active || slot == null || rewardRoot == null || !slot.transform.IsChildOf(rewardRoot)) return;
        var microwave = rewardRoot.GetComponent<MicrowaveUi>();
        if (microwave == null || !microwave.isActiveAndEnabled || MicrowavePanel.IsShowing(slot)) return;
        try
        {
            var fontSource = microwave.t_price != null ? (TMP_Text)microwave.t_price : rewardRoot.GetComponentInChildren<TMP_Text>(true);
            MicrowavePanel.Show(rewardRoot as RectTransform, fontSource, text(), slot);
        }
        catch(Exception ex){MicrowavePanel.ReportOnce("description: "+ex.GetType().Name);}
    }
    internal static void EndInspectItem(MicrowaveItemButton slot) { MicrowavePanel.Hide(slot); }
    internal static void AfterOpen'''),
        ('''    static TextMeshProUGUI label;
    internal static void Clear(){
        if(label!=null){label.gameObject.SetActive(false);UnityEngine.Object.Destroy(label.gameObject);}
        label=null;
    }
    internal static void Hide(){if(label!=null&&label.enabled)label.enabled=false;}
    internal static void Show(RectTransform root,TMP_Text source,string text){
        Hide();
        if(root==null||source==null||string.IsNullOrWhiteSpace(text))return;''',
         '''    static TextMeshProUGUI label;
    static MicrowaveItemButton shownSlot;
    static bool reported,loggedVisible;
    internal static void ReportOnce(string reason) { if (!reported) { reported=true; Debug.LogWarning("[OmniBonk] Microwave inspection: "+reason); } }
    internal static void Clear(){
        if(label!=null){label.gameObject.SetActive(false);UnityEngine.Object.Destroy(label.gameObject);}
        label=null;shownSlot=null;reported=false;loggedVisible=false;
    }
    internal static bool IsShowing(MicrowaveItemButton slot) => shownSlot==slot && label!=null && label.enabled;
    internal static void Hide(MicrowaveItemButton slot=null){
        if(slot!=null && shownSlot!=slot)return;
        if(label!=null&&label.enabled)label.enabled=false;
        shownSlot=null;
    }
    internal static void Show(RectTransform root,TMP_Text source,string text,MicrowaveItemButton slot){
        Hide();
        if(root==null||source==null||string.IsNullOrWhiteSpace(text)){ReportOnce("missing native text or window");return;}'''),
        ('''            if(rect!=null&&(t.GetComponent<Graphic>()!=null||t.GetComponent<MicrowaveItemButton>()!=null||t.GetComponent<Selectable>()!=null)){''',
         '''            // Decorative plates and RawImages can cover the whole window;
            // only actual controls and visible text reserve foreground space.
            var nativeText=t.GetComponent<TMP_Text>();
            bool visibleText=nativeText!=null&&nativeText.isActiveAndEnabled&&nativeText.color.a>0&&!string.IsNullOrWhiteSpace(nativeText.text);
            if(rect!=null&&(visibleText||t.GetComponent<MicrowaveItemButton>()!=null||t.GetComponent<Selectable>()!=null)){'''),
        ('        if(width<180)return;', '        if(width<180){ReportOnce("native window too narrow");return;}'),
        ('''            label.font=source.font;label.text=text;label.enabled=true;return;
        }
    }
}''',
         '''            label.font=source.font;label.spriteAsset=source.spriteAsset;label.color=source.color;label.text=text;label.enabled=true;shownSlot=slot;
            if(!loggedVisible){loggedVisible=true;Debug.Log("[OmniBonk] Microwave inspection shown");}
            return;
        }
        ReportOnce("no free description band in native window");
    }
}'''),
    ]
    for old,new in pairs:text=patch(text,old,new,'microwave inspection')
    return text

FIXED_PANEL = r'''
internal static class MicrowavePanel
{
    // One anchor per opened microwave. Measure the actual native item buttons
    // once (not decorative graphics); changing the inspected item cannot move it.
    private const float ItemGap = 60f;
    private static readonly Vector3[] itemCorners = new Vector3[4];
    private static TextMeshProUGUI label;
    private static MicrowaveItemButton shownSlot;
    private static bool reported, loggedVisible, anchorCached;
    private static Vector2 itemAnchor, cachedWindowSize;
    private static float labelWidth;

    internal static void ReportOnce(string reason)
    {
        if (!reported) { reported=true; Debug.LogWarning("[OmniBonk] Microwave inspection: "+reason); }
    }
    internal static void Clear()
    {
        if (label!=null) { label.gameObject.SetActive(false); UnityEngine.Object.Destroy(label.gameObject); }
        label=null; shownSlot=null; reported=false; loggedVisible=false; anchorCached=false;
    }
    internal static bool IsShowing(MicrowaveItemButton slot) => shownSlot==slot && label!=null && label.enabled;
    internal static void Hide(MicrowaveItemButton slot=null)
    {
        if (slot!=null && shownSlot!=slot) return;
        if (label!=null && label.enabled) label.enabled=false;
        shownSlot=null;
    }

    private static bool MeasureItemList(RectTransform root, MicrowaveItemButton slot)
    {
        if (anchorCached && cachedWindowSize==root.rect.size) return true;
        var list=slot.transform.parent;
        if (list==null) return false;
        float left=float.PositiveInfinity, right=float.NegativeInfinity, bottom=float.PositiveInfinity;
        // MicrowaveUi creates every actual item button under itemPrefab's parent.
        foreach (var item in list.GetComponentsInChildren<MicrowaveItemButton>(false))
        {
            if (item==null || !item.gameObject.activeInHierarchy || !(item.transform is RectTransform rect)) continue;
            rect.GetWorldCorners(itemCorners);
            foreach (var corner in itemCorners)
            {
                var point=root.InverseTransformPoint(corner);
                left=Mathf.Min(left,point.x); right=Mathf.Max(right,point.x); bottom=Mathf.Min(bottom,point.y);
            }
        }
        if (float.IsInfinity(bottom) || right<=left) return false;
        labelWidth=Mathf.Min(740f,Mathf.Max(180f,root.rect.width-24f));
        itemAnchor=new Vector2((left+right)*.5f,bottom-ItemGap);
        cachedWindowSize=root.rect.size; anchorCached=true;
        return true;
    }

    internal static void Show(RectTransform root,TMP_Text source,string text,MicrowaveItemButton slot)
    {
        Hide();
        if (root==null || source==null || slot==null || string.IsNullOrWhiteSpace(text)) { ReportOnce("missing native text or window"); return; }
        if (!MeasureItemList(root,slot)) { ReportOnce("native item list has no usable bounds"); return; }
        if (label==null)
        {
            var obj=new GameObject("OmniSafe.ItemDescription");
            var rect=obj.AddComponent<RectTransform>();
            rect.SetParent(root,false);
            obj.AddComponent<LayoutElement>().ignoreLayout=true;
            rect.anchorMin=rect.anchorMax=root.pivot;
            rect.pivot=new Vector2(.5f,1f);
            label=obj.AddComponent<TextMeshProUGUI>();
            label.raycastTarget=false; label.enabled=false;
            label.alignment=TextAlignmentOptions.Top;
            label.enableAutoSizing=false; label.fontSize=32f;
            label.enableWordWrapping=true; label.overflowMode=TextOverflowModes.Overflow;
        }
        label.font=source.font; label.fontSharedMaterial=source.fontSharedMaterial;
        label.spriteAsset=source.spriteAsset; label.color=source.color; label.text=text;
        // Top edge stays just below the lowest native item, even if the
        // description wraps to more lines. No movement or UI selection effects.
        var preferred=label.GetPreferredValues(text,labelWidth,10000f);
        label.rectTransform.sizeDelta=new Vector2(labelWidth,Mathf.Max(40f,preferred.y+8f));
        label.rectTransform.anchoredPosition=itemAnchor;
        label.enabled=true; shownSlot=slot;
        if (!loggedVisible) { loggedVisible=true; Debug.Log("[OmniBonk] Microwave inspection shown below item list"); }
    }
}
'''

def patch_policy(text):
    baseline=_patch_pointer_policy((Path(__file__).resolve().parent/'OmniSafeTouchPolicy.cs').read_text(encoding='utf-8-sig'))
    inspect=baseline[baseline.index("    internal static void InspectItem"):baseline.index("    internal static void AfterOpen")]
    for gap in (12, 36):
        previous=FIXED_PANEL.replace("ItemGap = 60f;", f"ItemGap = {gap}f;").rstrip()
        if text.rstrip().endswith(previous) and inspect in text:
            return text.replace(f"ItemGap = {gap}f;", "ItemGap = 60f;", 1)
    if "private const float ItemGap = 60f;" in text:
        if not text.rstrip().endswith(FIXED_PANEL.rstrip()) or inspect not in text:
            raise ValueError("Unrecognized fixed microwave panel")
        return text
    migrated=_patch_pointer_policy(text)
    start=baseline.index("internal static class FreeBand")
    prior=baseline[start:].rstrip()
    if not migrated.rstrip().endswith(prior):
        raise ValueError("Unrecognized previous microwave panel")
    return migrated[:migrated.index("internal static class FreeBand")]+FIXED_PANEL.lstrip("\n")


def changes(workspace):
    if (workspace/'Temp/UnityLockfile').exists():raise ValueError('Close Unity before updating.')
    out={}
    for name,fn in [('MicrowaveItemButton.cs',patch_slot),('OmniSafeTouchPolicy.cs',patch_policy)]:
        path=workspace/ROOT/name
        if not path.is_file() or path.is_symlink():raise ValueError(f'Missing source: {path}')
        old=path.read_text(encoding='utf-8-sig');new=fn(old)
        if old!=new:out[path]=new
    return out

def apply(workspace,check=False):
    workspace=workspace.expanduser().resolve();edits=changes(workspace)
    if check:print(f'Microwave inspection preflight passed ({len(edits)} source files).');return
    if not edits:print('Microwave inspection already installed.');return
    backup=workspace.parent/f'omni-microwave-hover-backup-{time.time_ns()}'
    for p in edits:
        b=backup/p.relative_to(workspace);b.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,b)
    try:
        for p,new in edits.items():p.write_text(new,encoding='utf-8')
    except Exception:
        for p in edits:shutil.copy2(backup/p.relative_to(workspace),p)
        raise
    print(f'Microwave inspection installed ({len(edits)} files); backup: {backup}')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('workspace',type=Path);p.add_argument('--check',action='store_true');a=p.parse_args();apply(a.workspace,a.check)

