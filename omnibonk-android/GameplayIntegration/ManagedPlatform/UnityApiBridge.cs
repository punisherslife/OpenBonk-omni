// Replacement for upstream Helpers/Helper.cs only when compiled as native
// Unity managed source before IL2CPP. Same API calls and parameters, without
// desktop proxy reflection or Il2CppArrayBase conversion.
using System;
using System.Linq;
using UnityEngine;
namespace OmniBonk.Helpers
{
    public static class Il2CppFindHelper
    {
        public static GameObject[] FindAllGameObjects()=>UnityEngine.Object.FindObjectsByType<GameObject>(FindObjectsSortMode.None);
        public static AnimatorClipInfo[] RuntimeGetCurrentAnimatorClipInfo(this Animator animator,int layer)=>animator.GetCurrentAnimatorClipInfo(layer);
        public static RaycastHit[] RuntimeSphereCastAll(Ray ray,float radius,float maxDistance,int layerMask)=>Physics.SphereCastAll(ray,radius,maxDistance,layerMask);
        public static Collider[] RuntimeOverlapSphere(Vector3 position,float radius,int layerMask)=>Physics.OverlapSphere(position,radius,layerMask);
        public static void RuntimeSetSharedMaterials(this Renderer renderer,Material[] materials)=>renderer.sharedMaterials=materials;
        public static Material[] RuntimeGetSharedMaterials(this Renderer renderer)=>renderer.sharedMaterials;
        public static Material RuntimeGetSharedMaterial(this Renderer renderer)=>renderer.sharedMaterial;
        public static T[] RuntimeGetComponentsInChildren<T>(this GameObject gameObject,bool includeInactive=false) where T:UnityEngine.Object=>gameObject.GetComponentsInChildren(typeof(T),includeInactive).OfType<T>().ToArray();
        public static T[] RuntimeGetComponents<T>(this GameObject gameObject) where T:UnityEngine.Object=>gameObject.GetComponents(typeof(T)).OfType<T>().ToArray();
        public static T[] RuntimeGetComponents<T>(this Component component) where T:UnityEngine.Object=>component.gameObject.RuntimeGetComponents<T>();
        public static T[] RuntimeGetComponentsInChildren<T>(this Component component,bool includeInactive=false) where T:UnityEngine.Object=>component.gameObject.RuntimeGetComponentsInChildren<T>(includeInactive);
    }
}
