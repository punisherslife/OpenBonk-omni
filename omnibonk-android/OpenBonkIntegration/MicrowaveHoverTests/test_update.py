import importlib, re, shutil, sys, tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent))
import update_microwave_hover as u
# Tiny native-shape fixture: only source anchors; the complete original button
# from the pinned OpenBonk repo is separately used by the managed event test.
slot='''public class MicrowaveItemButton : MyButton
{
    public override void StartHover()
    {
        if (OmniSafeTouchPolicy.Active && itemData != null) OmniSafeTouchPolicy.InspectItem(this, () => itemData.GetName() + "\\n" + itemData.GetDescription());
        isHovering = true;
    }
    public void SelectUpgrade(){UseNativeSelection();}
}
'''
checks=0
def check(ok):
    global checks
    assert ok
    checks+=1
with tempfile.TemporaryDirectory() as t:
    root=Path(t)/'workspace';a=root/u.ROOT;a.mkdir(parents=True)
    (a/'MicrowaveItemButton.cs').write_text(slot)
    shutil.copyfile(here.parent/'OmniSafeTouchPolicy.cs',a/'OmniSafeTouchPolicy.cs')
    before={p.name:p.read_bytes() for p in a.glob('*.cs')}
    check(len(u.changes(root))==2)
    u.apply(root,True)
    check(before=={p.name:p.read_bytes() for p in a.glob('*.cs')})
    u.apply(root)
    check(not u.changes(root))
    n=(a/'MicrowaveItemButton.cs').read_text();p=(a/'OmniSafeTouchPolicy.cs').read_text()
    check(n.count('UseNativeSelection();')==1)
    check(n.count('IPointerEnterHandler')==1 and n.count('IPointerDownHandler')==1)
    check('if (slot!=null && shownSlot!=slot) return;' in p)
    check('ItemGap = 60f;' in p)
    for gap in (12,36):
        check(u.patch_policy(p.replace('ItemGap = 60f;', f'ItemGap = {gap}f;'))==p)
    check('bottom-ItemGap' in p and 'internal static class FreeBand' not in p and 'anchorCached' in p)
    check(u.patch_policy(p)==p and p.count('MicrowavePanel.Clear();')==3)
    v1=u._patch_pointer_policy((here.parent/'OmniSafeTouchPolicy.cs').read_text())
    check('internal static class FreeBand' in v1)
    check(u.patch_policy(v1)==p)
    backup=list(root.parent.glob('omni-microwave-hover-backup-*'))
    check(len(backup)==1 and all((backup[0]/u.ROOT/f).read_bytes()==v for f,v in before.items()))
    # Unrecognized source stops before modifications.
    (a/'MicrowaveItemButton.cs').write_text(slot.replace('public override void StartHover()','public void Changed()'))
    try: u.changes(root)
    except ValueError:check(True)
    else: raise AssertionError('unrecognized source accepted')
    (root/'Temp').mkdir();(root/'Temp/UnityLockfile').touch()
    try: u.changes(root)
    except ValueError:check(True)
    else: raise AssertionError('Unity lock accepted')
print(f'{checks} updater checks passed.')
