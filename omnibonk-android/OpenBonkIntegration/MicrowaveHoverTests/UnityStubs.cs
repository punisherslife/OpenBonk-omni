using System;
using System.Collections.Generic;
namespace UnityEngine {
 public class Transform {public object position;}
 public class Color {public static Color red;}
}
namespace UnityEngine.UI {public class RawImage {public object texture;}}
namespace UnityEngine.EventSystems {
 public class PointerEventData {}
 public interface IPointerEnterHandler {void OnPointerEnter(PointerEventData e);}
 public interface IPointerDownHandler {void OnPointerDown(PointerEventData e);}
 public interface IPointerExitHandler {void OnPointerExit(PointerEventData e);}
}
namespace Assets.Scripts.Inventory__Items__Pickups.Items {
 public enum EItem {A,B}
 public class ItemData {public object icon;public int maxAmount;public EItem eItem;public string GetName()=>eItem.ToString();public string GetDescription()=>eItem+" localized description";}
}
namespace Assets.Scripts.Actors.Player{
 public class MyPlayer {public static MyPlayer Instance=new();public Inventory inventory=new();}
 public class Inventory {public ItemInventory itemInventory=new();}
 public class ItemInventory {public int GetAmount(Assets.Scripts.Inventory__Items__Pickups.Items.EItem e)=>0;}
}
namespace Assets.Scripts.UI.Localization {public static class LocalizationUtility{public static string GetLocalizedString(string a,string b,Dictionary<string,string> c)=>"";}}
public abstract class MyButton{
 protected bool isHovering;
 public UnityEngine.Transform transform=new();
 public abstract void StartHover();
 public abstract void StopHover();
 protected abstract void OnClick();
}
public class MicrowaveUi {public int selections;public void SelectUpgrade(Assets.Scripts.Inventory__Items__Pickups.Items.EItem e){selections++;}}
public class DataManager {
 public static DataManager Instance=new();
 public Assets.Scripts.Inventory__Items__Pickups.Items.ItemData GetItem(Assets.Scripts.Inventory__Items__Pickups.Items.EItem item)=>new(){eItem=item};
}
public class AlwaysUi {public static AlwaysUi Instance=new();public Popup UiTextPopup=new();}
public class Popup{public void SetText(string s,object position,UnityEngine.Color color){}}
public static class OmniSafeTouchPolicy {
 public static bool Active;
 public static string Text;
 public static MicrowaveItemButton current;
 public static int shows;
 public static void InspectItem(MicrowaveItemButton slot,Func<string> text){if(current==slot)return;Text=text();current=slot;shows++;}
 public static void EndInspectItem(MicrowaveItemButton slot){if(current==slot){current=null;Text=null;}}
}
