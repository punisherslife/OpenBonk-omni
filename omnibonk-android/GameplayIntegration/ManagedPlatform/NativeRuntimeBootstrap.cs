using UnityEngine;

namespace OmniBonk.Android
{
    // Source build lifecycle (not a BepInEx plugin). The candidate compile guard
    // in Plugin.cs remains until the real Unity IL2CPP build can be validated.
    public sealed class NativeRuntimeBootstrap : MonoBehaviour
    {
        private ConfigFile config;
#if !OMNIBONK_COMPILE_DIAGNOSTICS
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
#endif
        private static void Initialize()
        {
            if(Plugin.Instance!=null)return;
            var host=new GameObject("OmniBonk Android");
            DontDestroyOnLoad(host);
            var runner=host.AddComponent<NativeRuntimeBootstrap>();
            runner.config=new ConfigFile();
            var plugin=new Plugin(runner.config);
            plugin.Load();
        }
        private void Update()=>config?.FlushPending();
        private void OnApplicationQuit()=>config?.FlushPending();
    }
}
