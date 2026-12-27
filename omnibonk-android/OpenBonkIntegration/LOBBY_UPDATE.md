# OB36 private Android update

Both Android phones require the same private build. No game assets are uploaded. Build without re-extracting:

```bash
cd ~/OpenBonk-omni && git pull --ff-only origin omnibonk-android && bash omnibonk-android/OpenBonkIntegration/rebuild-OB33.sh
```

Close Unity first. The existing script name stays compatible. It checks each updater before editing, backs up affected files, rebuilds the Direct DLL and runs Unity runtime stage 20 only. Look for **OB36** in Help's game log. The script prints the APK path and copies it to Windows Downloads if that folder is present.

## Host and join

Host creates one room. No raw IP is shown in the normal lobby. It has **Copy LAN Code** and **Copy Internet Code**. Friends open Join and tap **Paste & Join**, or enter the complete invitation manually and tap Join. Both codes carry IPv4, port and the existing private secret. The same endpoint and persistent secret produce the same code. New Code is available in host Options while alone.

- **Same Wi-Fi:** use Copy LAN Code. No extra pairing step, no additional port and no forwarding. Wi-Fi client isolation must be off. The prior bare-IP RSA pairing remains removed from the active game path after the Android 16 `CryptographicException`.
- **Internet:** forward only the selected game UDP port (27015 default) to the host. Use Copy Internet Code. The host detects the public IPv4 via one HTTPS request to `https://api.ipify.org` (no name, save, invitation or game data is sent). A manual public IP fallback appears only if detection fails. This does not verify router forwarding, CGNAT or NAT loopback; test Internet joining from a different network.
- Both routes use the same authenticated DirectSession connection and original OmniBonk packets/rates. Clipboard actions are explicit and use Android native clipboard with Unity fallback. Android may display its own privacy notification. Never share invitations publicly.
- **Up to six players total:** one host plus as many as five authenticated guests. The host shares the same appropriate invite with friends; roster and each individual ready state are host-authoritative, and Start is enabled only with the host and all present guests ready. The host confirms the full roster before starting the native game. A leaving guest is removed from readiness and native gameplay using OmniBonk's disconnect lifecycle; host loss or last-guest loss returns to menu. No new LAN discovery is attempted. The invitation format and private endpoint key remain unchanged; all devices must install OB36 because the control-plane negotiation is newer.
- Original OmniBonk options: Saves (local choice), Shared XP, No Projectile Cap, No Enemy Cap, Skip Chest Animation, Duo Shrines and Endless. Host rules are authoritative and guest read-only. Same room can reopen after both/all players leave completed results. The wider landscape card has larger touch targets, a six-row lobby and cutout-safe full-screen backdrop.

## Device evidence and polish

OB35 actual Android 13 host / Android 16 guest logs show a successful LAN invitation handshake, 5,940 host / 5,972 guest movement packets sent and routed with zero rejection, no repeated enemy spawn errors, and a successful automatic lobby rejoin after run results. The only recorded exception was `ChestWindowUi.ShowOpenButton`: OmniBonk formerly nulled the open-button reference after auto-opening, then the native delayed callback attempted to use it. OB36 preserves the per-window native reference and cancels stale reveal timers, leaving normal chest and Solo behavior intact. Teammate cards now look for the actual native InventoryHud including temporarily inactive HUD children. Level-up effects still stop/clear particles, but the associated native audio source is kept active when it shares the visual effect hierarchy. The lobby scrim matches the original scaffold's 0.78 alpha, with full-display coverage, and native achievement notifications receive a temporary foreground layer above the custom lobby / modified reward UI; native position and animation stay unchanged.

OB35 two-phone LAN and return-to-lobby verified. OB36 source-level changes and multi-player tests are checked separately; Android 3–6 player gameplay, WAN reachability, actual loaded prefab rendering, chest/audio and achievement appearance still need device tests. No LAN discovery or additional services introduced.

Validation for OB36: release Direct DLL built with zero errors; 196 real local UDP/MemoryPack and native-binding boundary checks pass (including 3- and 6-player games, full roster, independent readiness, rejoin, seventh-player rejection, spoof guard, departure and frozen-roster rejection). 18 chest/HUD fixture checks, 5 reward audio behavior checks, 38 notification updater checks, 15 managed foreground lifecycle checks, 455 six-player layout bounds checks, and C#9 syntax parsing passed. These do not replace Unity Android compilation and physical-device 3–6 player testing.
