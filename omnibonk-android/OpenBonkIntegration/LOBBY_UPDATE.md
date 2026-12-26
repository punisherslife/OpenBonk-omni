# Private Android lobby and movement update

On both Android devices install the rebuilt **private** APK. Do not mix earlier Android builds with this one.

- The original game movement, enemy and projectile stream uses OmniBonk's existing MemoryPack payloads and delivery policies. Fixed an authenticated framing bug with LiteNetLib 1.3.5: its bare Unreliable packet arrived with channel 0 although sent on game channel 1, causing a lane mismatch. All such datagrams now resolve to the original logical game lane before authentication; control is still reliable ordered. Before the fix a real loopback guest movement datagram reported channel=0, authenticated lane=12 and never reached the router; after the fix the identical datagram arrived.
- The host enters the reachable IPv4 (local Wi-Fi IPv4 by default; public IPv4 when forwarding) and UDP port. The invitation encodes both plus the existing 256-bit private authorization key. The guest pastes only the invitation. The code is deterministic for the same endpoint and private key, and the key is retained in the app's local preferences. Host can revoke the previous code with **New invite** while waiting for a friend. Never share invites publicly. Connections continue to use fresh nonces and directional authenticated encryption.
- Same LAN: use the host's LAN IPv4 code; no router forwarding needed if clients can reach each other. Internet: forward the selected UDP port to the host and use the public IPv4 code. LAN discovery has local platform fallback but no public IP lookup or external service. Public IP may not work on LAN if the router lacks hairpin NAT.
- Guest can Ready/Not ready. Host Start game is enabled only with the authenticated guest ready. The original character and map selection flow follows. On a completed team run, when both leave their results screen, the original game state is fully reset and the host reopens the same lobby; guest retries joining for up to three minutes. A disconnected player on the results screen isn't forced out early. Leave cancels rematch.
- Reads the existing OpenBonk launcher name and keeps it consistent in original gameplay packets.
- Full-screen backdrop extends beyond the interactive safe area; panel still fits the camera notch. The mobile touch overlay hides when the multiplayer pause menu is open, but gameplay itself does not pause.
- End-of-session movement counters trace sent, received, routed and applied movement without per-frame log output. Help export now tries app UID logs, private checkpoint and native Player.log; it exports a diagnostic report even when none are available. No game files sent anywhere.

## Incremental installation
From the existing Linux build environment:

    git -C ~/OpenBonk-omni pull --ff-only origin omnibonk-android
    export PATH="$HOME/.dotnet:$PATH"
    P="$HOME/OpenBonk-omni/omnibonk-android/OpenBonkIntegration"
    W="$HOME/openbonk-build/steam/build/workspace"
    python3.13 "$P/update_lobby.py" "$W" --check &&
    python3.13 "$P/update_log_export.py" "$W" --check &&
    python3.13 "$P/update_lobby.py" "$W" &&
    python3.13 "$P/update_log_export.py" "$W"

Then use the previously working incremental runtime APK build. Do not run full export/preparation again; Unity cache and private game assets stay local.

## Verification
55 actual local UDP + MemoryPack checks passed, including authenticated ready/not-ready/start, two clean sessions using the same port and invitation, LAN IPv4 code roundtrip, both directions of unreliable movement, unchanged original selection and identity checks, oversized payload handling, and replay rejection. Python updater checked the prior source, native teardown/compile guard preservation, idempotency, fresh binding, unknown source rejection and multiplayer-only pause overlay. Log exporter passed 28 Python/Java/.NET checkpoint tests. C#9 syntax checked for Android Unity sources. The cloud sandbox did not permit non-loopback networking; actual Android Unity compilation, physical LAN/WAN, rendering, controls, two-phone gameplay and performance are not yet device-verified.
