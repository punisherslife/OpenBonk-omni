using UnityEngine;
namespace UnityEngine {
public class GameObject {public bool activeSelf=true;public bool activeInHierarchy=>activeSelf;public void SetActive(bool value)=>activeSelf=value;public InventoryHud inventory;public T GetComponentInChildren<T>(bool includeInactive) where T:class=>includeInactive||activeSelf?inventory as T:null;}
public enum FindObjectsInactive{Exclude,Include}public enum FindObjectsSortMode{None}
public class Object {public static InventoryHud[] inventories=Array.Empty<InventoryHud>();public static T[] FindObjectsByType<T>(FindObjectsInactive inactive,FindObjectsSortMode sort) where T:class=>inactive==FindObjectsInactive.Include?inventories.Cast<T>().ToArray():inventories.Where(i=>i.Active).Cast<T>().ToArray();}
public static class Debug{public static void LogError(string message)=>throw new Exception(message);}
}
public class BaseEncounterWindow {public GameObject gameObject=new();public int Scheduled; private string callback; public virtual void Open(EEncounter e){}public virtual void OnClose(){}public void Invoke(string method,float seconds){if(seconds!=.35f)throw new Exception("changed reveal time");Scheduled++;callback=method;}public void CancelInvoke(string method){if(method==callback){callback=null;Scheduled=0;}}public void Advance(){if(callback==null)return;var m=callback;callback=null;Scheduled=0;GetType().GetMethod(m,System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic).Invoke(this,null);}}
public enum EEncounter{Chest}public enum EChest{Common}public class ItemData{}
public class ChestOpening {public GameObject gameObject=new();public int OpenCount;public void SetChest(EChest e){}public void OpenChest(ItemData item){OpenCount++;}}
public class Text {public void CrossFadeAlpha(float a,float b,bool c){}}
public class MyButton {public GameObject gameObject=new();}
public static class ChestUtility{public static EChest EncounterToChestType(EEncounter type)=>EChest.Common;}
public enum EStat{Luck}public static class PlayerStats{public static float GetStat(EStat stat)=>0;}
public static class ItemUtility{public static int Rolls;public static ItemData GetRandomChestItem(EChest e,float luck){Rolls++;return new();}}
public class DataManager{public static DataManager Instance=new();public ItemData[] unsortedItems={new()};}
public static class MyInputManager{public static bool horizontal;public static void RefreshHorizontalNavigationForChests(bool value)=>horizontal=value;}
public class SyncState{public bool Online=true;public bool Shared;public bool HasNetplaySessionStarted()=>Online;public bool IsSharedExperienceEnabled()=>Shared;}
namespace OmniBonk.Android{public static class AndroidHookGate{public static bool Enabled;}}
public class UiManager{public static UiManager Instance;public GameObject hud;}
public class InventoryHud {public GameObject itemContainerPrefab; public bool Active;}
