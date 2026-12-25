#!/usr/bin/env python3
"""Prepare a private migration copy of pinned OmniBonk source, not a playable plugin.
The original GPL sources remain byte-for-byte unchanged. Apply only the reviewed
Android plumbing changes; fail the Android compile until the remaining hooks and
platform bindings have actually been completed and verified.
"""
from pathlib import Path
import hashlib, json, shutil, argparse, re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/'ManagedPlatform'))
from migrate_native import native_migrate
here=Path(__file__).resolve().parent
snapshot=here.parent/'UpstreamOmniBonk'

def exactly(s,old,new):
    n=s.count(old)
    if n!=1: raise ValueError(f'expected exactly one source anchor, found {n}: {old[:100]}')
    return s.replace(old,new,1)

def main():
    p=argparse.ArgumentParser();p.add_argument('destination',type=Path);a=p.parse_args();dest=a.destination.resolve()
    if dest.exists():raise ValueError('destination already exists; choose an empty new source directory')
    original=snapshot/'plugin';manifest=json.loads((snapshot/'SHA256-source.json').read_text())
    for rel,sha in manifest['files'].items():assert hashlib.sha256((original/rel).read_bytes()).hexdigest()==sha,rel
    shutil.copytree(original,dest)
    # The original contract declarations now live in OmniBonk.Direct.dll. One type identity only.
    for rel in ['Services/INetTransport.cs','Services/NetDelivery.cs']:(dest/rel).unlink()
    # The same Unity API semantics use native managed arrays instead of proxy reflection.
    shutil.copyfile(here/'ManagedPlatform/UnityApiBridge.cs',dest/'Helpers/Helper.cs')
    shutil.copyfile(here/'ManagedPlatform/ManagedDynamicData.cs',dest/'ManagedDynamicData.cs')
    shutil.copyfile(here/'AndroidOmniBonkBindings.cs',dest/'AndroidOmniBonkBindings.cs')
    plugin=dest/'Plugin.cs';s=plugin.read_text(encoding='utf-8-sig')
    start='            services.AddSingleton<IWebsocketClientService, WebsocketClientService>();'
    end='            services.AddSingleton<INetMessageRouter, NetMessageRouter>();'
    a0=s.index(start);a1=s.index(end);assert a0<a1
    s=s[:a0]+'            OmniBonk.Android.AndroidOmniBonkBootstrap.RegisterTransport(services);\n\n'+s[a1:]
    # All managed components are compiled into the native player, not injected at runtime.
    s=re.sub(r'^\s*ClassInjector\.RegisterTypeInIl2Cpp<[^>]+>\(\);\s*$', '', s, flags=re.M)
    start='            try\n            {\n                var harmony = new HarmonyLib.Harmony(MyPluginInfo.PLUGIN_GUID);'
    end='            // Outside the try on purpose.'
    a0=s.index(start);a1=s.index(end);assert a0<a1
    s=s[:a0]+'            // Native source hooks are inserted before IL2CPP. Do not invoke Harmony at runtime.\n\n'+s[a1:]
    s=exactly(s,'            var goSteamTicker = new GameObject("SteamTicker");\n            GameObject.DontDestroyOnLoad(goSteamTicker);\n            goSteamTicker.AddComponent<SteamTicker>();','            OmniBonk.Android.AndroidOmniBonkBootstrap.RegisterLobby();')
    # Force direct networking immediately after config initialization, before DI or any lobby logic.
    s=exactly(s,'            ModConfig.Initialize(Config);','            ModConfig.Initialize(Config);\n            ModConfig.UseSteamTransport.Value = false;')
    # This guard is intentionally unconditionally blocking Android builds of the
    # incomplete migration. It must not be bypassed to make a fake playable APK.
    s='#if (UNITY_ANDROID && !UNITY_EDITOR) || (UNITY_EDITOR && !OMNIBONK_COMPILE_DIAGNOSTICS)\n#error Android OmniBonk gameplay migration incomplete: finish native hooks, managed platform adapter and device verification.\n#endif\n'+s
    plugin.write_text(s)
    # No old Steam lobby menu asset should be attached; the source hook weaver
    # intentionally excludes its Start/GoToMenu hooks while retaining native character choice.
    # Do NOT modify the synchronization service, state broadcast rates, quantizer,
    # message router, readiness/encounter logic or gameplay bodies in this preparation.
    verified=['Services/SynchronizationService.cs','Services/StateBroadcastService.cs','Services/NetMessageRouter.cs','Services/ReadinessService.cs','Services/EncounterService.cs','Configuration/Tunables.cs','Services/EnemyManagerService.cs','Services/PlayerManagerService.cs','Services/ProjectileManagerService.cs','Services/PickupManagerService.cs','Services/LobbySettingsService.cs']
    for rel in verified:assert (original/rel).read_bytes()==(dest/rel).read_bytes(),rel
    print('Preserved all',len(manifest['files']),'original source hashes; prepared transport-only bootstrap copy.')
    print('Verified',len(verified),'core gameplay/synchronization files byte-for-byte before platform conversion.')
    native_migrate(dest)
    for name in ('NativeCoroutineHooks.cs','ScopedEnumerator.cs','NativeEngineReads.cs','NativeUnityObjects.cs'):
        shutil.copyfile(here/'ManagedPlatform'/name,dest/name)
    print('Android compile intentionally blocked: real hook migration and Unity/device verification not complete.')
if __name__=='__main__':main()
