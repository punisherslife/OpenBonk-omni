# OmniBonk Android / OpenBonk direct networking foundation

**Development checkpoint, not a playable mod or APK. Do not copy these DLLs into an installed OpenBonk app.**

Goal: Android-to-Android co-op using OmniBonk's original game message schemas, with one player directly hosting on a fixed UDP port and the other joining by IP and a private invite secret. No Steam account, rendezvous server or public matchmaking server is necessary for this transport.

## What is actually implemented and checked

- Unmodified OmniBonk Common message sources, built for .NET Standard 2.1 to match the Unity 2023.2 scripting API. No game assets inside this package. The project still also supports .NET 8 for desktop tests.
- `DirectSession` uses LiteNetLib 1.3.5, as OmniBonk does. It uses a fixed host port (default UDP 27015) and an automatically assigned guest source port; there is no NAT punch/relay path. It allocates host-assigned player IDs, shares the run seed and shared-experience option, performs a private invite challenge, and sends actual OmniBonk `IGameNetworkMessage` MemoryPack messages. The packet layer uses independent directional keys, encryption and a MAC, and rejects modified or replayed packets. No external servers, telemetry or username lookup in this component.
- The desktop fixture references the exact .NET Standard 2.1 DLLs, not an alternative .NET 8 build. Real loopback UDP connections passed the 19 checks in `Test-results.txt`, including wrong-invite rejection, roster identity, two authenticated guests, disconnect, lobby lock and game-state packet round-trip. No Android device, AOT/IL2CPP build, game rendering or actual Internet/port forward was tested.
- `HookAudit.json` inventories 485 OmniBonk patch handlers targeting 343 uniquely spelled method/property targets. 460 handlers have a name match in the reconstructed game scripts; 22 reference external/missing types (including Unity engine functions and compiler-generated coroutine state machines), and 3 refer to a missing declaration. **This is a name-only audit**, not a verification of overloads, inheritance, accessibility, field names, behavior or source changes. The JSON names the candidate source files and exact original handlers.

## Build and reproduce desktop tests

.NET 8 SDK is required. From this directory:

```sh
dotnet build Direct/OmniBonk.Direct.csproj -c Release
dotnet build Tests/Tests.csproj -c Release
dotnet Tests/bin/Release/net8.0/Tests.dll
```

The first command downloads pinned NuGet dependencies. Do not copy framework dependency DLLs into the Unity project blindly: Unity's own framework assemblies and IL2CPP stripping have to be checked in the actual Android build. To regenerate the source audit with the public repositories checked out:

```sh
dotnet build Audit/Audit.csproj -c Release
dotnet Audit/bin/Release/net8.0/Audit.dll /path/to/OpenBonk /path/to/OmniBonk HookAudit.json
```

## Remaining work to make this playable

1. Prepare an asset-authorized OpenBonk Unity project using the upstream build instructions and the user's own compatible Steam files. Unity 2023.2.22f1 + Android support, SDK, NDK, JDK, AssetRipper 2.0.0, compatible Linux Steam game data and sufficient working disk are prerequisites for the documented full launcher build. The Windows data is optional for the dual-import path. This cloud workspace has neither Unity nor the user's full game assets, and its disk is smaller than the upstream 35 GB dual-build recommendation. The existing public APK is not a generic managed-plugin loader. OpenBonk's Lua/content mod ZIPs cannot install the desktop OmniBonk BepInEx assembly.
2. Convert OmniBonk's game hooks to compiled Unity source or build-time code weaving before IL2CPP. The original desktop BepInEx `BasePlugin`, `ClassInjector`, IL2CPP wrapper types, Harmony detours, Steamworks paths and Windows-only assumptions cannot simply run unchanged. Start with lifecycle, player spawning and movement, match seed/map selection, host-authoritative enemy state, readiness, XP, reward synchronization and revives. Translate the coroutine patch points and Unity engine interception into explicit source hooks/call sites. Keep vanilla solo unaffected.
3. Implement `INetTransport` and the lobby services against `DirectSession`; only accept authorised game messages and verify that claimed player IDs match authenticated senders. Use game-thread polling. The current module exposes message events, not game state application, and client-side match info only includes itself and host until a full lobby roster adapter is integrated.
4. Add a minimal in-game host/join screen, with IP, UDP port, invite secret, and normal native game menu flow. Verify dependencies, Android INTERNET permission and serialization/AOT preservation. Test offline solo, both roles, shared XP on/off, map seed/stages, enemies, weapons, reward menus, revives, disconnect, rejoin and a complete run on two real Android devices. No game FPS measurements have been made.
5. The final deliverable should be a separately signed private test APK with a different application ID, plus source and build instructions. The user's existing OpenBonk saves need backup; the upstream signing key is not available, so the final local APK cannot be installed over the official APK just by changing the version number. Only distribute project files as permitted; keep any embedded game data private.

## Forwarding design (after actual Android testing)

- Same Wi-Fi: guest enters host phone's LAN IPv4, for example 192.168.1.50, and UDP port 27015. No router forwarding needed.
- Different networks: only the host router forwards UDP 27015 to the host phone's reserved LAN address. The guest enters the host public IPv4 plus port and private invite. The guest does not need to forward anything. If the host's network uses CGNAT or a carrier does not allow inbound IPv4, an inbound forward may not work; use a trusted VPN/overlay instead.
- The prototype is not a production security audit. It has a replay window, but does not prevent all denial-of-service, authenticated malicious gameplay payloads, or packet-length side channels; further protocol and game validation are required. Do not expose the prototype itself to the open Internet. No forwarding is needed until a playable Android build exists. Keep the 256-bit generated invite secret private.

## Provenance

- OmniBonk source: https://github.com/CEOYap/omnibonk at `605a788ba27ab3d2895998182d72c0a5f9ab924a`, GPL v2; see `LICENSE`. The only Common project modification is its target framework and language configuration. The new Direct integration foundation and tests are supplied under GPL v2 as part of this checkpoint.
- OpenBonk source inspected: https://github.com/martin2844/OpenBonk at `6442264a1cee71f5057ecf1aca5fbb09e8c396e1`, release manifest v0.1.45-beta. Full build: https://github.com/martin2844/OpenBonk/blob/main/docs/BUILD_QUICKSTART.md. No reconstructed OpenBonk source or game binaries/assets included.
- Package references: LiteNetLib 1.3.5, MemoryPack 1.21.4. Restore these from NuGet; their binaries are not bundled in this source checkpoint.

## Stage 2 update

The `OpenBonkIntegration/` directory contains the Android-specific SafeMenu source hooks and a direct Host/Join main-menu screen bridged to this transport. Read its README for apply/build prerequisites and test status. The actual full OmniBonk gameplay adapter is still missing, so this cumulative package is not installable on Android as a mod ZIP or APK.

## Stage 3 — most recent checkpoint; supersedes the earlier progress summaries above

Read `GameplayIntegration/README.md`. User's exactness requirement: original OmniBonk gameplay and state synchronization are the source of truth, and all 270 original gameplay files and all Common message code are included unmodified. The direct transport now implements the original INetTransport contract and the native-service adapter source exists. Polling is matched to the upstream 5 ms setting. 31 desktop network/bridge checks, 6 source-wrapper runtime fixture checks, 6 managed data runtime fixture checks and 17 static Android UI checks passed. The Android port remains incomplete: 376 source candidate handler bindings, 145 requiring review, substantial platform migration and the actual Unity/Android build and two-device validation. No APK, no installable Lua mod, no game assets.

## GitHub fork workflow

The `omnibonk-android` branch includes a GitHub Actions **source build**, not an APK release. It compiles the .NET Standard networking code, executes the desktop transport fixture, checks the native Android source modifications on the pinned OpenBonk source and runs the hook and data compatibility fixtures. Its artifact is test reports only. The actual APK will require the remaining original OmniBonk hook/platform migration, a Unity Android build environment and the game owner's compatible Steam files kept private. Do not put game data, credentials, signing keys, Unity license material, or generated game-containing APKs in this public repository or its workflow artifacts.
