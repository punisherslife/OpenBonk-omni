using UnityEngine;
using OmniBonk.Patches.Unity;

namespace OmniBonk.Android
{
    // Bridge the exact three-argument GameObject creation overload intercepted
    // by the original mod. Native spawn sites call this, not a second spawn.
    internal static class NativeUnityObjects
    {
        internal static GameObject Instantiate(GameObject original, Vector3 position, Quaternion rotation)
        {
            if(!AndroidHookGate.Enabled || original==null)
                return Object.Instantiate(original,position,rotation);
            if(!UnityObjectPatches.Instantiate_Postfix((Object)original,position,rotation)) return null;
            if(!UnityObjectPatches.Instantiate_Prefix(original,position,rotation)) return null;
            var instance=Object.Instantiate(original,position,rotation);
            if(instance!=null) UnityObjectPatches.Instantiate_Postfix(instance,original,position,rotation);
            return instance;
        }
        internal static void Destroy(Object instance)
        {
            if(AndroidHookGate.Enabled && instance!=null)
                UnityObjectPatches.Destroy_Postfix(instance);
            Object.Destroy(instance);
        }
    }
}
