namespace OmniBonk.Android
{
    // All four log methods used by the original service graph. Unity's normal
    // log, not an external server or a fabricated successful diagnostic.
    public sealed class ManualLogSource
    {
        public void LogInfo(object value)=>UnityEngine.Debug.Log("[OmniBonk] "+value);
        public void LogWarning(object value)=>UnityEngine.Debug.LogWarning("[OmniBonk] "+value);
        public void LogError(object value)=>UnityEngine.Debug.LogError("[OmniBonk] "+value);
        public void LogDebug(object value)=>UnityEngine.Debug.Log("[OmniBonk debug] "+value);
    }
}
namespace OmniBonk
{
    internal static class MyPluginInfo
    {
        internal const string PLUGIN_GUID="com.omnibonk.android.direct";
        internal const string PLUGIN_NAME="OmniBonk Android";
        internal const string PLUGIN_VERSION="0.1.0";
    }
}
