namespace UnityEngine
{
    public record struct Vector3(int X,int Y,int Z);
    public record struct Quaternion(int X,int Y,int Z,int W);
    public class Object
    {
        public static int Instantiated,Destroyed;
        public static GameObject Instantiate(GameObject original,Vector3 position,Quaternion rotation){Instantiated++;return new GameObject();}
        public static void Destroy(Object instance){Destroyed++;}
    }
    public static class PlayerPrefs
    {
        private static readonly System.Collections.Generic.Dictionary<string,string> Data=new();
        public static bool HasKey(string key)=>Data.ContainsKey(key);
        public static string GetString(string key)=>Data[key];
        public static void SetString(string key,string value)=>Data[key]=value;
        public static void Save(){}
    }
    public class GameObject:Object {}
    public class Component:Object {public Transform transform;}
    public class Transform:Component {public Vector3 position;public Quaternion rotation;}
    public class Rigidbody:Component {public Vector3 position;}
}
namespace OmniBonk.Android {public static class AndroidHookGate {public static bool Enabled;}}
namespace OmniBonk.Patches
{
    using UnityEngine;
    internal static class RigidBodyPatches
    {
        public static int Calls;
        public static void Get_position_PostFix(ref Vector3 result,Rigidbody body){Calls++;result=new Vector3(8,9,10);}
    }
}
namespace OmniBonk.Patches.Unity
{
    using UnityEngine;
    internal static class UnityComponentPatches
    {
        public static int Calls;public static Transform Redirect;
        public static bool get_transform_Prefix(Component component,ref Transform result){Calls++;result=Redirect;return false;}
    }
    internal static class TransformPatches
    {
        public static int Calls;
        public static bool get_position_Prefix(Transform transform,ref Vector3 result){Calls++;result=new Vector3(5,6,7);return false;}
        public static bool get_rotation_Prefix(Transform transform,ref Quaternion result){Calls++;result=new Quaternion(1,2,3,4);return false;}
    }
    internal static class UnityObjectPatches
    {
        public static int First,Second,Post,Destroyed;
        public static bool AllowFirst=true,AllowSecond=true;
        public static bool Instantiate_Postfix(Object original,Vector3 pos,Quaternion rot){First++;return AllowFirst;}
        public static bool Instantiate_Prefix(Object original,Vector3 pos,Quaternion rot){Second++;return AllowSecond;}
        public static void Instantiate_Postfix(Object result,GameObject original,Vector3 pos,Quaternion rot){Post++;}
        public static void Destroy_Postfix(Object obj){Destroyed++;}
    }
}
