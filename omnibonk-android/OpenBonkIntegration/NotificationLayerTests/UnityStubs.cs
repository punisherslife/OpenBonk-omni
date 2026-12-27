using System.Collections;
using System.Collections.Generic;
namespace UnityEngine
{
 public class Object { public static void Destroy(Object value) { } }
 public class Component:Object
 {
  public GameObject gameObject;
  public Transform transform=>gameObject.transform;
  public T GetComponent<T>() where T:Component=>gameObject.GetComponent<T>();
  public T GetComponentInParent<T>(bool inactive=false) where T:Component
  {for(Transform t=transform;t!=null;t=t.parent){var c=t.GetComponent<T>();if(c!=null)return c;}return null;}
 }
 public class GameObject:Object
 {
  private readonly Dictionary<Type,Component> components=new();
  public Transform transform;
  public bool activeSelf=true;
  public bool activeInHierarchy=>activeSelf&&(transform.parent==null||transform.parent.gameObject.activeInHierarchy);
  public GameObject(){transform=AddComponent<RectTransform>();}
  public T AddComponent<T>() where T:Component,new(){var v=new T{gameObject=this};components[typeof(T)]=v;return v;}
  public T GetComponent<T>() where T:Component=>components.Values.OfType<T>().FirstOrDefault();
  public void SetActive(bool active)=>activeSelf=active;
 }
 public class Transform:Component { public Transform parent; }
 public class RectTransform:Transform { public Vector2 sizeDelta;public Vector2 anchoredPosition; }
 public class MonoBehaviour:Component
 {
  public bool enabled=true;
  public bool isActiveAndEnabled=>enabled&&gameObject.activeInHierarchy;
  public IEnumerator running;
  public void StartCoroutine(IEnumerator routine){running=routine;routine.MoveNext();}
 }
 public struct Vector2 {public float x,y;public Vector2(float x,float y){this.x=x;this.y=y;}public static Vector2 up=>new Vector2(0,1);public static Vector2 operator*(Vector2 v,float f)=>new Vector2(v.x*f,v.y*f);}
 public static class Mathf {public static float Lerp(float a,float b,float t)=>a+(b-a)*t;public static int Max(int a,int b)=>Math.Max(a,b);}
 public static class Time {public static float deltaTime=.2f;}
 public class WaitForSeconds {public WaitForSeconds(float t){} }
 public static class Debug {public static void Log(object value){}public static void LogWarning(object value)=>throw new Exception("Unexpected layer error: "+value);}
 public enum RenderMode {ScreenSpaceOverlay,ScreenSpaceCamera,WorldSpace}
 [Flags] public enum AdditionalCanvasShaderChannels {None=0,TexCoord1=1,TexCoord2=2,TexCoord3=4,Normal=8,Tangent=16}
 public class Canvas:Component
 {
  public bool enabled=true,overrideSorting;
  public int sortingLayerID,sortingOrder;
  public AdditionalCanvasShaderChannels additionalShaderChannels;
  public RenderMode renderMode=RenderMode.ScreenSpaceOverlay;
  public Canvas rootCanvas {get{Canvas root=this;for(Transform t=transform.parent;t!=null;t=t.parent){var c=t.GetComponent<Canvas>();if(c!=null)root=c;}return root;}}
 }
 public static class SortingLayer {public static int GetLayerValueFromID(int id)=>id;}
 public class Texture:Object {}
}
namespace UnityEngine.UI {public class RawImage:UnityEngine.Component{public UnityEngine.Texture texture;}}
namespace TMPro {public class TextMeshProUGUI:UnityEngine.Component{public string text;}}
namespace UnityEngine.UIElements.Experimental {public static class Easing{public static float InOutQuad(float t)=>t;}}
namespace Assets.Scripts.Saves___Serialization.Progression.Achievements {public class MyAchievement:UnityEngine.Object{public UnityEngine.Texture GetIcon()=>null;public string GetDisplayName()=>"Item";public string GetUnlockRequirement()=>"Unlocked";}}
namespace Assets.Scripts.Saves___Serialization.Progression.Unlocks {public static class MyAchievements{public static Action<Achievements.MyAchievement> A_Unlocked;}}
public class RandomSfx {public void Play() {}}
