"""Run on the unpatched generated workspace, after HookWeaver --native-syntax."""
from pathlib import Path
import shutil, sys, tempfile
from update_parity import changes, OMNI
w=Path(sys.argv[1]).resolve()
rel=OMNI/'Patches/OpenChest.cs'
original=(w/rel).read_text(encoding='utf-8-sig')
sig='        public static void OnTriggerStay_Postfix(Collider other, OpenChest __instance)'
attrs='        [HarmonyPostfix]\n        [HarmonyPatch(nameof(OpenChest.OnTriggerStay))]\n'
assert original.count(sig)==1 and '[HarmonyPostfix]' not in original
with tempfile.TemporaryDirectory() as d:
    root=Path(d)/'workspace'
    shutil.copytree(w/'Assets/Scripts/Assembly-CSharp',root/'Assets/Scripts/Assembly-CSharp',
                    ignore=shutil.ignore_patterns('*.meta','*.dll','*.pdb'))
    file=root/rel
    for template in (original,original.replace(sig,attrs+sig),original.replace(sig,attrs+sig).replace('\n','\r\n')):
        file.write_bytes(template.encode())
        edits=changes(root)
        assert file.read_bytes()==template.encode()
        result=edits[file]
        assert result.count('public static bool OnTriggerStay_Prefix(')==1
        assert result.count('public static void OnTriggerStay_Postfix(')==1
        assert '[HarmonyPostfix]' not in result
    for bad in (original+original,original.replace(sig,'        [HarmonyPostfix]\n'+sig),original.replace('<= MyTime.time','< MyTime.time')):
        file.write_text(bad)
        try:changes(root)
        except ValueError as ex:assert 'OpenChest.cs' in str(ex)
        else:raise AssertionError('unsafe update accepted')
        assert file.read_text()==bad
    file.write_text(original)
    for path,text in changes(root).items():path.write_text(text)
    assert not changes(root)
print('7 chest migration cases passed')
