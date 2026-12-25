# Android-native SafeMenu and direct lobby integration (source checkpoint)

**Not an APK. Not a mod ZIP for the standard OpenBonk importer. The full OmniBonk Android gameplay adapter is still missing, so do not present this as playable co-op.**

This directory extends the included direct networking checkpoint with Android-specific source changes for OpenBonk commit `6442264a1cee71f5057ecf1aca5fbb09e8c396e1` (v0.1.45-beta). It contains a guarded source application script, two new original C# integration files and a static verification script. It does not contain any OpenBonk executable, game assets, saves or signing material.

## Requested behavior implemented in the source

- An active **OmniBonk gameplay session** plus the native touch-control setting are both required. Ordinary solo, the connected-but-not-playing lobby and controller mode keep the normal native behavior. SafeMenu defaults on when the actual adapter registers a run; it can be disabled through the adapter's future setting.
- The existing game touch overlay remains rendered even when an encounter is visible. Its original user-configured controls and safe-area positions are kept. Real clickable reward UI gets priority over the overlay's invisible camera-touch surface, including item offers, chest buttons, shrine/Shady Guy offers and microwave item slots, using the active native encounter canvas raycast. A gesture that began on a movement/look control keeps Unity's pointer ownership. No synthetic mouse click or forced reward choice.
- Native UI navigation, submit/cancel and direct numeric shortcuts are guarded from the **opening call**, not a delayed frame. Programmatic focus recovery is suppressed during that touch-only encounter. Native touch taps still operate the game's real buttons. The existing controls and touch layout editor are preserved; the editor does not resume a paused shared reward or open during a reward. The native chest animation, camera code and game time logic are unchanged.
- The main-menu OmniBonk button opens one simple Host/Join screen. Host chooses a UDP port (default 27015) and gets a private invite to copy. Join enters `IPv4:port` and the invite. The direct socket implementation is the one tested in the previous checkpoint. The screen only advances after the real backend verifies a peer and accepts ownership of the session. No separate Steam lobby, server input step or floating button during gameplay.
- The screen is only attached if a real gameplay adapter registers it. The source does not silently pretend a socket-only connection is a playable run. No automatic global pause bypass or guessed camera state is added. Shared experience pause and local-only reward pause must be handled correctly by the forthcoming actual netplay port.

## Apply to source once (developer/build machine only)

1. Clone the [OpenBonk repository](https://github.com/martin2844/OpenBonk) and check out the pinned commit. Prepare a compatible private Unity source project according to its build guide, using your own authorized game data.
2. Build the previous checkpoint's `Direct/OmniBonk.Direct.csproj` under .NET 8 for its .NET Standard 2.1 output. Its dependencies need to be integrated into the Unity project with correct Unity framework assembly resolution and IL2CPP/AOT preservation; a blind DLL copy is not enough.
3. Run `python3 OpenBonkIntegration/apply.py /path/to/OpenBonk --check`, then `python3 OpenBonkIntegration/apply.py /path/to/OpenBonk`. The script rejects the wrong revision and refuses unexpected/multiple anchors rather than patching unknown code. It changes ten specific original source files and adds the two integration sources. It never uses APK patching or downloads game assets.
4. **Before an Android compile**, register the actual gameplay adapter with `OmniBonkAndroidLobby.Register(Func<DirectSession,bool> enterGameLobby, Func<string> playerName)`. The delegate must initialize native player/character/map-selection lobby, transfer session ownership if successful, honor the shared seed, enforce peer identities, pump the direct session on the game thread, and route existing OmniBonk game messages. The actual game session lifecycle supplies `OmniSafeTouchPolicy.IsOmniBonkRun` only while playing a real OmniBonk run, toggles `Enabled` and calls `ClearSession` on teardown. The adapter is not provided in this checkpoint.
5. The private Android build is still blocked by Unity/project setup, game data and substantial remaining gameplay port work. The native overlay raycast behavior, actual UI placement, controller navigation, Android sockets, AOT serialization and real two-device play all need real tests in the compiled APK. Do not expose the prototype to the Internet until reviewed and tested.

## Verification performed

The exact pinned checkout was applied from a fresh clone. Both new source files and all ten changed files parsed as C# without grammar errors; 17 targeted static source invariants passed, including online+touch gate, opening order, native touch priority, no global raycast recursion, no solo camera/chest/time changes and session ownership transfer. A repeated application was rejected; `git diff --check` passed. The prior 19 desktop direct-network tests are still included under `Test-results.txt` at package root. **These are not Unity compiler results, Android tests, visual tests or performance measurements.**

To repeat the static check: `python -m pip install tree-sitter==0.25.2 tree-sitter-c-sharp==0.23.1`, then `python OpenBonkIntegration/verify.py /path/to/patched/OpenBonk`.

## Real-device acceptance checks for final APK

- Same Wi-Fi and forwarded-port connection from separate networks. Wrong invite rejected; only verified guest allowed, clean disconnect and no stale session after Back.
- In-game: character selection, same seed/map, players/animations, combat, enemy and projectile state, inventory, XP with shared experience on and off, loot, normal chest reveal, shrine, Shady Guy, offering, microwave, revival, stage transitions and complete runs.
- Open/close every reward while holding movement or dragging look. Confirm both visible native controls and actual reward tap work with independent fingers; no ghost selection, accidental movement from a tap, missing button, stutter or scale jump. Test shared pause versus live local encounter correctly, on several aspect ratios with custom button layouts. Test controller-only behavior and untouched vanilla solo.
- Test main-menu button placement against actual scene; verify keyboard display, touch and optional gamepad navigation, back, pause, both phones' focus/background, and profile preservation.
- Other existing PC OmniSafeMenu features (offsets/effects, revive camera and FPS settings) still need Android-specific integration and testing; do not assume PC DLL compatibility.
