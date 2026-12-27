import sys,re
from pathlib import Path
root=Path(sys.argv[1])/'Assets/Scripts/Assembly-CSharp'
out=Path(__file__).parent

def method(source,signature):
    start=source.index(signature); brace=source.index('{',start);depth=1;end=brace+1
    while depth:
        c=source[end];depth+=int(c=='{')-int(c=='}');end+=1
    return source[start:end]

native=(root/'ChestWindowUi.cs').read_text()
open_wrapper=method(native,'public override void Open(')
close_wrapper=method(native,'public override void OnClose()')
open_native=re.search(r'__ob_native_Open_\d+',open_wrapper).group()
close_native=re.search(r'__ob_native_OnClose_\d+',close_wrapper).group()
all_native='\n'.join([open_wrapper,close_wrapper,method(native,'private void '+open_native+'('),method(native,'private void '+close_native+'('),method(native,'private void ShowOpenButton()'),method(native,'public void OpenButton()')])
(out/'Native.cs').write_text('''using UnityEngine;
public class ChestWindowUi : BaseEncounterWindow {
 public ChestOpening chestOpening = new(); public MyButton b_take=new(), b_leave=new(), b_open=new(), b_banish=new(); public Text t_itemName=new(), t_itemDesc=new(), t_itemRarity=new(); private EChest chestType; public ItemData itemData;
 public static Action A_Open, A_Close;
 public void InvokeLateCallback()=>ShowOpenButton();
'''+all_native+'\n}\n')
patch=(root/'OmniBonkAndroid/Patches/ChestWindowUI.cs').read_text()
(out/'Patch.cs').write_text('''namespace OmniBonk.Patches {
public static class ChestWindowUiPatches {
 public static readonly SyncState synchronizationService=new();
 public static void Open_Prefix(ChestWindowUi instance,EEncounter encounterType){}
 public static void OnClose_Postfix(ChestWindowUi instance){}
'''+method(patch,'public static void Open_Postfix(')+'\n}}\n')
card=(root/'OmniBonkAndroid/Scripts/NetPlayer/NetPlayerCard.cs').read_text()
start=card.index('// Native UiManager deliberately hides');end=card.index('            if (originalInventoryHud != null && originalInventoryHud.itemContainerPrefab != null)',start)
(out/'Card.cs').write_text('''using UnityEngine;using Object=UnityEngine.Object;using System.Linq;
public class Card { public InventoryHud Find(){
'''+card[start:end]+'\nreturn originalInventoryHud;} }\n')
