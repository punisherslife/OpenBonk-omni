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

def patch_policy(text):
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
