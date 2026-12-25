# Stage 3 — original OmniBonk source, Android game service integration and hook migration

**Development checkpoint only. Not a playable APK or a standard OpenBonk mod ZIP. The Android compile is deliberately guarded until the remaining original hooks and platform ports are actually completed.**

## Preserve OmniBonk rather than recreate co-op

This package preserves all 270 original OmniBonk C# plugin source files from commit `605a788ba27ab3d2895998182d72c0a5f9ab924a` under `UpstreamOmniBonk/plugin` with SHA-256 manifest and GPL v2 license. The original source itself is unchanged, including `SynchronizationService`, `StateBroadcastService`, `NetMessageRouter`, `ReadinessService`, `EncounterService`, the damage/attack, pickup, projectile and enemy services, game logic and `Tunables` tick frequencies. All original Common message schema source files are still byte-for-byte identical. The transport uses the exact original `INetTransport` and `NetDelivery` declarations, LiteNetLib 1.3.5 and MemoryPack 1.21.4. The direct socket runs the same original 5 ms update interval and 15 second disconnection timeout. There is no substitute game-state simulation or ghost-only multiplayer.

The deliberately different parts are direct IP/port session admission instead of Steam/matchmaker/NAT punching, private invitation authentication and encrypted direct UDP framing, transport sender validation, Android UI and AOT integration. The inner game packet schemas are the original ones. Encryption overhead, the two-player lobby and Android runtime still need actual performance and gameplay verification; **this is not evidence that the final network performance is identical to Windows OmniBonk.**

## Actual stage 3 changes

- `Direct/DirectGameTransport.cs`: actual upstream `INetTransport` interface implementation, using original delivery modes and original MemoryPack messages, host vs guest routes, verified player IDs and run seed, character-ready gate, exact native selected-character handoff, pre-serialized snapshots, latency, TCP-free direct UDP, safe disconnect and early-message buffering. The guest sender guard includes all 39 message types accepted by the original host router; game-level authority validation remains required. Older reliable-unordered encrypted packets now tolerate a much wider replay window, and the ready-peer snapshot avoids per-frame list allocation. Same established connection, not a second socket.
- `AndroidOmniBonkBindings.cs`: source bindings to original `IPlayerManagerService`, `INetMessageRouter`, `ISynchronizationService`, `NetworkHandler`, and map/character selection. Implements the original `IUdpClientService` and match-start acknowledgement service without a public server or telemetry. The adapter opens the original `MainMenu.GoToCharacterSelection()`. The original game synchronization implementation is used, not rewritten. This class has C# syntax verified but **has not been compiled with Unity or the real migrated gameplay assemblies**.
- `ManagedPlatform/UnityApiBridge.cs`: native Unity-managed equivalents of the original IL2CPP proxy/reflection helper. Same Unity API calls and parameters. `ManagedDynamicData.cs`: AOT-friendly implementation of the actual sidecar tags and native field/property operations used by original networking code. Six runtime fixture checks passed. Native reflection member preservation on Android must still be verified.
- `prepare_original.py`: verifies the pinned upstream source hashes and produces a private source migration copy, changes only the transport/bootstrap seam and managed API helper, preserves 11 core gameplay files byte-for-byte, disables desktop transport injection and Harmony runtime patching. The script adds an intentional compile blocker so an incomplete port cannot be mistaken for a playable APK. **Do not remove the blocker to force a build.**
- `HookWeaver/`: Roslyn source hook planner/emitter that moves the *existing upstream patch-handler invocation* into guarded native method wrappers before IL2CPP rather than replacing mechanics with approximations. The latest plan found 521 declared/recognized patch handlers, with 376 candidate handler bindings to 281 existing game methods, requiring manual review for 145. Candidate files were C# grammar-checked on the actual pinned OpenBonk source. The tool preserves the disabled-gate vanilla call, ref-argument / result mutation, skipped-original behavior, state pairing and finalizers for the supported subset. Six separately compiled runtime fixture checks passed. The larger real game candidate has not been compiled, and order/accessibility/type/coroutine/AOT compatibility still need review.
- The earlier native touch overlay and one Host/Join UI checkpoint is included; its 17 static checks passed again after connecting the shared-experience option and enforcing one guest for the Android-to-Android initial integration.

## Reproduction

`dotnet build Direct/OmniBonk.Direct.csproj -c Release`, followed by `dotnet build Tests/Tests.csproj -c Release`, then `dotnet Tests/bin/Release/net8.0/Tests.dll`. The fixture references the actual .NET Standard 2.1 library. 31 desktop network and service-boundary checks passed (`Test-results.txt`).

`python GameplayIntegration/prepare_original.py /new/private/AndroidGameplaySource` prepares the source migration copy, not an APK. See `PreparationResults.txt`.

`dotnet build GameplayIntegration/ManagedFixture/ManagedFixture.csproj -c Release` and `dotnet GameplayIntegration/ManagedFixture/bin/Release/net8.0/ManagedFixture.dll` exercise the sidecar compatibility behavior outside Unity.

`dotnet build HookWeaver/HookWeaver.csproj -c Release` then `dotnet HookWeaver/bin/Release/net8.0/HookWeaver.dll /path/to/OpenBonk/unity/OpenBonk/Assets/Scripts/Assembly-CSharp UpstreamOmniBonk/plugin/Patches HookWeaver/HookPlan.json /new/empty/candidate/output` writes candidates outside the source checkout. Never apply candidates automatically to a playable game until the manual hooks/type compatibility have been completed. The generated real game source is not distributed here.

The source-wrapper fixture can be regenerated by deleting only its generated fixture directory (not the original game data) and running the hook tool on `HookWeaver/Fixture/Game` and `HookWeaver/Fixture/Patches`, outputting `HookWeaver/Fixture/Generated`. Build `HookWeaver/Fixture/Fixture.csproj` and run its .NET8 DLL. The included generated fixture is a small synthetic example, not game code.

## Remaining prerequisites and blockers

The connected environment is a Linux cloud computer with ~18 GB free; Unity 2023.2.22f1 with Android Support and AssetRipper are not installed, and the user's authorized compatible Steam game files are absent. The upstream documented dual-input build recommends at least 35 GB. The user's Windows build PC was not reachable. A real OpenBonk source build requires access to the compatible game data (keep it on the authorized build machine) and a configured Unity Android build environment. See the [upstream local build guide](https://github.com/martin2844/OpenBonk/blob/main/docs/BUILD_QUICKSTART.md). The managed plugin still needs platform migration (proxy object pointers/delegates, Steam-only code, the loader/config/logging APIs, Unity C# language compatibility, access modifiers and IL2CPP/AOT retention). Critical original hooks still needing manual work include enemy damage/kill overloads and ordering, map and attack coroutines, engine-object interception and start-map ordering. The explicit compile guard prevents claiming a successful or installable build before these are completed.

Next step: use the compatible OpenBonk game build environment to compile the real original service code and finish/review all native hook mappings; exercise the complete run on two actual Android devices before forwarding to the public Internet. Do not copy this ZIP into the existing APK importer. All fixes and source are preserved here for continuation; no game assets, saves or signing material are included.

## Stage 4 — native ownership and critical hook ordering

The original source snapshot is still unchanged. The private preparation path now performs checked, revision-specific platform conversions after verifying the snapshot: inventories, passive ability, player-health and recycled-hit object identity use weak managed reference identities rather than desktop proxy pointers; projectile spawn dispatch uses the actual native ProjectileBase/subclass types, with the original packet construction and delivery unchanged. Native CLR collections, reviver/death delegates, projectile diagnostics and pooled projectile placeholder allocation replace desktop proxy equivalents. Changes do not add fields to packets.

The source wrapper now handles independent per-patch-class state, original prefix skip semantics, explicitly reviewed ordering for the enemy damage/kill, map start, gameplay update and reward completion groups, and private-handler exposure in a separate generated patch directory. Native Enemy.Damage receives the original DamageContainer through the verified `dc` parameter, with the extra native weaponDamage parameter passed unchanged to the original method. Neither original patch source nor the original game checkout is overwritten. Candidate files with preceding preprocessor directives no longer duplicate those directives.

The GitHub workflow regenerates the source fixture from scratch including the exposed patches. Its critical target gate verifies every listed handler in the nine real gameplay groups rather than merely counting matches. As before, candidate source is **not a Unity build**. Other same-kind ordering groups, engine interception/coroutines, DI/config/bootstrap, compiler-version adaptation, native access and AOT work remain. The explicit compile guard stays in place. Do not treat successful desktop tests as a playable Android game.

### Native coroutine integration

`apply_native_coroutines.py` anchors the native attack iterator scopes and world-generation hooks directly in eight pinned source files. Four attacks now scope the original target request to each native MoveNext (not across yields); their direct local-player transform reads call OmniBonk's original redirection handler. The real map/stage locals register the original client prefab set, initialize the original Graveyard seed, set quantization bounds on both terrain branches, and register crypt pots/chests/exit only on completed generation. The original final-boss bounds are retained. The abstract projectile TryInit handler is invoked directly at the real native virtual dispatch after weapon assignment. This is source-level porting of the original behavior; neither the actual map generation nor the native attacks have been tested in Unity. The old compiler-generated-state-machine patch files remain in the audit snapshot; their equivalents must replace them (not run alongside them) in any eventual real compile.

### Native engine call sites

The original redirect/instantiate/destroy handlers can no longer be installed on Unity engine functions dynamically. The checked native manifests bind 50 targeting reads (including player transform, melee rotation, laser hips and rigidbody spawn positions) and 25 direct chest, quest, procedural boss and final-boss orb instantiate/destroy sites to native wrapper functions. The wrappers use the real Unity API on the solo branch and call the existing OmniBonk prefix/postfix bodies on the multiplayer branch. The replay coffin and orb destruction paths are also migrated. These are deliberately scoped, explicit source anchors, not a global property-name replacement. Unlisted engine call sites may need further migration, and real Unity compilation and gameplay tests remain necessary.

### Private native assembly preparation

`finalize_native_candidate.py` combines the checked platform changes and exposed patch methods into a separate private source tree. It replaces the desktop loader/config/log APIs with native Unity startup, locally persisted typed settings and Unity logs. The Steam, public matchmaking, desktop lobby asset and changelog code are not loaded or included in this Android candidate. Original character/map readiness, player-state routing and the original synchronization services are retained. The native notification popup consumes the existing OmniBonk localization strings without mutating actual achievement assets or adding a global Unity localization hook. The obsolete room-code widget is removed because Direct Host/Join already authenticates the peer.

The final preparation also lowers the pinned primary constructors/spread collections and uses native-compatible BCL calls. `HookWeaver --native-syntax` removes Harmony metadata and converts collection expressions for the Unity 2023.2 language level; unsupported source constructs are reported instead of ignored. The damage accumulator keeps struct buckets and the original packet layout and is compared byte-for-byte against the original accumulator for a deterministic 5,000-hit workload. None of these checks substitute for the actual Unity compilation or device testing. The compile guard remains.

### Prepare a private local Unity source overlay from the fork

From the `omnibonk-android` branch, with .NET 8.0.428 installed and compatible Linux Unity build prerequisites, run:

```bash
cd omnibonk-android
python3.13 GameplayIntegration/prepare_private_port.py "$HOME/openbonk-omni-private-source"
```

This creates a separate pinned source checkout with the native candidate and dependency manifest, without changing your original OpenBonk checkout or opening your game files. It does **not** release or compile a playable APK: the development compile guard remains. The development linker retention is deliberately conservative; reduce after validating native reflection and IL2CPP, not before. Use the upstream local build workflow on that private checkout to obtain native compiler diagnostics once the compatible Linux game files, Unity editor and AssetRipper are available. Never publish generated projects, APKs or game assets. A successful GitHub source workflow validates preparation and desktop fixtures, not a Unity build.

The private overlay now also runs a Roslyn native-member accessibility pass. Desktop IL2CPP reference proxies expose private game members; native Unity code does not. The pass widens only exact source symbols Roslyn can identify as inaccessible within the same Assembly-CSharp, leaves special/virtual/readonly cases for review, and emits `native-access-report.json`. This model lacks the actual Unity engine assemblies and cannot report every real compiler issue. In particular, native `Enemy.Damage` is exposed only internally so the original replicated-hit call can use the true native damage path; coroutine execution now directly calls Unity's managed `StartCoroutine`.

The access audit identified two protected virtual/abstract calls needing specific review. Native internal forwarding methods now call the original `ConstantAttack.OnStatUpdate` and `ItemProjectile.ProjectileDone` virtual dispatch rather than changing the virtual/override access rules. These are native source-level corrections only.

### Real Unity compiler diagnostics, without enabling or packaging the port

After the official builder has assembled the private `steam/build/workspace` from your compatible owned game files and this staged overlay, you can obtain real editor compilation diagnostics with:

```bash
python3.13 GameplayIntegration/diagnose_unity.py \
  --workspace "$HOME/openbonk-build/steam/build/workspace" \
  --unity "$HOME/Unity/Hub/Editor/2023.2.22f1/Editor/Unity" \
  --log "$HOME/openbonk-omni-compiler.log"
```

Run it from the port branch checkout's `omnibonk-android` directory. Adapt both paths to your actual setup. It requires the isolated workspace marker, keeps the Android **player** build blocked, temporarily suppresses OmniBonk runtime startup for the editor-only diagnostic, runs no APK build method and restores the original compiler response file. Use the resulting log to fix the remaining actual Unity API/type errors. Editor compilation still does not exercise all Android player-only conditional code.
