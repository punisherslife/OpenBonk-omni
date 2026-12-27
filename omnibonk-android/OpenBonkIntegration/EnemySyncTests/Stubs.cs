using UnityEngine;
namespace UnityEngine {
public class MonoBehaviour { }
public class Collider {public bool enabled;}
public class GameObject {public bool activeSelf=true;public bool activeInHierarchy=>activeSelf;public void SetActive(bool v)=>activeSelf=v;}
public class Transform {public Vector3 position; public Quaternion rotation;}
public class MinimapArrow { public Transform target; public Transform transform=new Transform();public GameObject gameObject=new GameObject();}
public class MyPlayer {public static MyPlayer Instance;public Transform transform=new Transform();}
public class CameraStub {public float orthographicSize=1;}
public struct Vector3 { public float x,y,z; public Vector3(float x,float y,float z){this.x=x;this.y=y;this.z=z;} public static Vector3 operator -(Vector3 a,Vector3 b)=>new(a.x-b.x,a.y-b.y,a.z-b.z); public static Vector3 operator +(Vector3 a,Vector3 b)=>new(a.x+b.x,a.y+b.y,a.z+b.z); public static Vector3 operator *(Vector3 a,float f)=>new(a.x*f,a.y*f,a.z*f);public static Vector3 down=>new(0,-1,0);public float magnitude=>MathF.Sqrt(x*x+y*y+z*z);public Vector3 normalized=>magnitude>0?this*(1/magnitude):this;public static float Distance(Vector3 a,Vector3 b)=>(a-b).magnitude;public static Vector3 Lerp(Vector3 a,Vector3 b,float t)=>a+(b-a)*t;}
public struct Quaternion {public static Quaternion Euler(float a,float b,float c)=>new();public static Quaternion Slerp(Quaternion a,Quaternion b,float t)=>new();}
public static class Mathf {public const float Rad2Deg=57.29578f;public static float Atan2(float a,float b)=>MathF.Atan2(a,b);public static float Clamp01(float v)=>Math.Clamp(v,0,1);}
public static class Time{public static float unscaledTime;public static double timeAsDouble;}
}
namespace Assets.Scripts.Actors.Enemies {
[Flags]public enum EEnemyFlag {None=0,AnyBoss=1}
public partial class Enemy {public float hp; public EEnemyFlag enemyFlag;public Transform transform=new Transform();public static Action<Enemy> A_HealthChange;}
}
namespace OmniBonk.Android {public static class AndroidHookGate {public static bool Enabled;}}
namespace OmniBonk.Patches.Enemies {using Assets.Scripts.Actors.Enemies; public static class EnemyPatch {public static bool RunNative=true;public static bool StartTeleporting_Prefix(Enemy enemy)=>RunNative;}}
namespace OmniBonk.Patches.Unity {using Assets.Scripts.Camera;public static class MinimapCameraPatches {public static bool UpdateArrows_Prefix(MinimapCamera camera)=>true;}}
namespace OmniBonk {public static class Plugin {public static Logger Log=new(); public class Logger {public void LogWarning(string message)=>throw new Exception(message);}}}
namespace OmniBonk.Scripts.Snapshot{public class EnemySnapshot {public double Timestamp;public float Hp;public Vector3 Position;public Quaternion Rotation;}}
