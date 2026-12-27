# OB35 private Android update

Both Android phones require the same private build. No game assets are uploaded. Build without re-extracting:

```bash
cd ~/OpenBonk-omni && git pull --ff-only origin omnibonk-android && bash omnibonk-android/OpenBonkIntegration/rebuild-OB33.sh
```

Close Unity first. The existing script name stays compatible. It checks each updater before editing, backs up affected files, rebuilds the Direct DLL and runs Unity runtime stage 20 only. Look for **OB35** in Help's game log. The script prints the APK path and copies it to Windows Downloads if that folder is present.

## Host and join

Host creates one room. No raw IP is shown in the normal lobby. It has **Copy LAN Code** and **Copy Internet Code**. Friend opens Join and taps **Paste & Join**, or enters the complete invitation manually and taps Join. Both codes carry the IPv4, port and existing private secret. The same endpoint and persistent secret produce the same code. New Code is available in host Options while alone.

- **Same Wi-Fi:** use Copy LAN Code. No extra pairing step, no additional port and no forwarding. Wi-Fi client isolation must be off. The prior bare-IP RSA pairing is **removed from the active game path** because Android 16 reported `CryptographicException` before any authenticated join.
- **Internet:** forward only the selected game UDP port (27015 default) to the host. Use Copy Internet Code. The host detects the public IPv4 via one HTTPS request to `https://api.ipify.org` (no name, save, invitation or game data is sent). A manual public IP fallback appears only if detection fails. This does not verify router forwarding, CGNAT or NAT loopback; test Internet joining from a different network.
- Both routes use the same authenticated DirectSession connection and original OmniBonk packets/rates. Clipboard actions are explicit and use Android native clipboard with Unity fallback. Android may display its own privacy notification. Never share invitations publicly.
- Current Android port is deliberately limited to two players. It is not yet a full six-player port. Retaining this constraint avoids adding another synchronization variable before the core device game works.
- Both players can Ready / Not Ready, host starts. Original OmniBonk options: Saves (local choice), Shared XP, No Projectile Cap, No Enemy Cap, Skip Chest Animation, Duo Shrines and Endless. Host rules are authoritative and guest read-only. Same room can reopen after both leave completed results. The wider landscape card has larger touch targets, a two-pane lobby and cutout-safe full-screen backdrop.

## Device evidence

OB33.1 logs from both Android devices confirmed remote movement and readiness, then revealed client enemy initialization threw `routine is null`. OB34 fixed the replicated-enemy coroutine, interpolation pooling and minimap teardown. OB35 retains those fixes, but no OB34 gameplay was observed in the latest logs because the Android 16 guest attempted bare-IP LAN pairing first and failed with `CryptographicException`. The host listened successfully; no WAN handshake was logged. Thus OB35 eliminates the failing RSA route entirely and adds bounded, stage-specific connection traces (no IP, code, name, or secret in diagnostic messages) to distinguish clipboard input, address detection, requests, proof, acknowledgement, timeouts and disconnects. Android 16's own-app checkpoint remains the fallback when direct logcat is empty.

Verification in cloud: 98 real loopback UDP/MemoryPack checks, including complete copied code directly joining on the game port, both host and guest handshake traces, no address or secret in diagnostics, previous readiness/gameplay packet tests. 695 UI geometry assertions passed across ten aspect ratio and safe-area cases. C#9 syntax checked in both Android and diagnostics modes. Physical Android Unity build, network reachability, enemy visuals, full rematches and game FPS need actual device testing. No claim of live Android success until that test.
