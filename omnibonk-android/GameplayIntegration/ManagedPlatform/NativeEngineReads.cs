using UnityEngine;
using OmniBonk.Patches;
using OmniBonk.Patches.Unity;

namespace OmniBonk.Android
{
    // Native source cannot Harmony-patch Unity engine getters. At reviewed
    // gameplay read sites, preserve the original handler order/return semantics.
    internal static class NativeEngineReads
    {
        internal static Transform ComponentTransform(Component component)
        {
            Transform result=null;
            if(AndroidHookGate.Enabled&&!UnityComponentPatches.get_transform_Prefix(component,ref result))return result;
            return component.transform;
        }
        internal static Vector3 Position(Transform transform)
        {
            Vector3 result=default;
            if(AndroidHookGate.Enabled&&!TransformPatches.get_position_Prefix(transform,ref result))return result;
            return transform.position;
        }
        internal static Quaternion Rotation(Transform transform)
        {
            Quaternion result=default;
            if(AndroidHookGate.Enabled&&!TransformPatches.get_rotation_Prefix(transform,ref result))return result;
            return transform.rotation;
        }
        internal static Vector3 RigidbodyPosition(Rigidbody body)
        {
            var result=body.position;
            if(AndroidHookGate.Enabled)RigidBodyPatches.Get_position_PostFix(ref result,body);
            return result;
        }
    }
}
