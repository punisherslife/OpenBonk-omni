# OB34 private Android update

Both Android phones require the same private build. No game assets are uploaded.

## Build incrementally

Close Unity. In Ubuntu / WSL:

```bash
cd ~/OpenBonk-omni && git pull --ff-only origin omnibonk-android && bash omnibonk-android/OpenBonkIntegration/rebuild-OB33.sh
```

The existing script name stays compatible. It checks each updater before editing, backs up affected files, rebuilds the Direct DLL and runs Unity runtime stage 20 only. Look for **OB34** in Help's game log. The script prints the APK path.

## Host and join

Host creates one room. It shows the local Wi-Fi IP and automatically looks up the public IPv4 via one HTTPS request to `https://api.ipify.org` (no name, save, invitation or game data is sent). Manual public IP is a fallback if the service fails. Public IP detection does not prove port forwarding or defeat CGNAT.

- **Same Wi-Fi:** type the displayed local IP in Join, or use Copy LAN and Paste to bypass the LAN pairing handshake. The latter is a complete private-address invitation. No forwarding is needed. Wi-Fi client isolation must be off. Plain IP pairing uses UDP 27016 locally, while the actual game uses the selected game UDP port (27015 by default).
- **Internet:** forward only the selected game UDP port to the host. Copy Code is the complete public IPv4 + port + secret invitation; friend pastes it once. Same public address, port and host secret means same invitation. New Code revokes previous invitations. Do not share codes publicly. Address lookups do not expose the secret.
- Both can Ready / Not Ready, host starts. Original OmniBonk lobby options: Saves (local choice), Shared XP, No Projectile Cap, No Enemy Cap, Skip Chest Animation, Duo Shrines and Endless. Host settings are authoritative, shown read-only to guests, and applied through the native game service. The final shared-XP choice is carried before the native lobby handoff. After both leave the results screen, the same room can reopen with fresh per-session transport keys.
- All native game messages, gameplay update rates and original delivery policies are preserved. The new lobby controls sit outside the original gameplay union. LAN pairing uses an independent ephemeral secret; it cannot expose the WAN secret unless the host explicitly shares an invitation.

## Device evidence and fixes

The OB33.1 logs from both Android devices confirm readiness and remote player movement are now working. They identify the next blocker: client enemy initialization calls `StartCoroutine(StartTeleporting(...))`, but the original non-host teleport hook suppresses the coroutine. The generated native wrapper returned null; Unity threw `routine is null` before registering the replicated enemy with the movement interpolator. OB34 returns a valid empty iterator when the hook suppresses the coroutine, preserving native host and solo behavior. Pooled enemy interpolation is rebound and snapshots reset. Native minimap teardown also checks destroyed targets after the hook gate is disabled. Android 16 log export succeeded through the existing private checkpoint fallback in the supplied log.

Verification in cloud: 94 real loopback UDP/MemoryPack checks, 16 managed enemy/minimap behavior checks, 205 UI geometry assertions at representative resolutions/cutouts, C#9 parsing under Android and diagnostics defines, incremental updater preflight/apply/idempotence. Physical Android Unity build, LAN/WAN reachability, enemy visuals, full rematches and real performance still need device testing. No claim of live Android success until that test.
