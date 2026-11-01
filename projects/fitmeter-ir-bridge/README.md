> **Release status:** See the [suite README](../../README.md) for current support, security limits and packaging. The detailed chronology below includes superseded experiments. Personal capture assets are omitted.

## Security: unauthenticated wireless control and updates

**This is a trusted-LAN development tool, not a secured updater.** The 3DS
connects to the configured computer and accepts its control/update commands
without a password, cryptographic host authentication, signatures or encryption.
A malicious or impersonated host, or an attacker able to interfere with that
connection, can replace the homebrew image and issue the supported device/SD-card
operations. The replacement runs with the homebrew application's permissions.
Size checks, 3DSX magic and CRC32 detect corruption; they do not authenticate an
update or establish that code is safe. The computer's control HTTP API binds to
loopback, but other local processes can call it. The device TCP listener can be
exposed on the LAN by its bind setting. Do not expose it to the internet or use
it on an untrusted network. No authentication retrofit was made for this release,
as requested. Installing/running this software means accepting this limitation.

## Latest build: 1.72 repeated save-send fix

Uploaded saves now replace existing SD files with verification, a `.previous` backup and rollback on failure. This fixes sends that worked once and then failed at `firmware_commit`. See [SD replacement diagnosis and tests](SAVE_REPLACEMENT.md). Retry handling and manual-only step imports from 1.71 remain included.

## Previous build: 1.71 queued-retry progress correction

Retries already queued before a data reply are treated as answered by that reply; fresh retries still resend cached data. See [recording evidence, changes and offline tests](PACKET_PROGRESS.md). Press **R** or tap **Import 3DS steps** for manual-only system step imports; Mario saves reject those imports. Physical Wii U verification is pending.

## Previous build: 1.70 cached retries and manual step import

Press **R** or tap **Import 3DS steps** while emulating to import system steps once. Automatic imports are disabled; Mario saves reject system imports. F5 data retries resend the exact cached frame. See [implementation and offline validation](RETRANSMISSION.md). Physical sync verification is pending.

## Historical release: 1.67 HOME suspension hardening

Installed on 3DS. See [HOME_SUSPEND.md](HOME_SUSPEND.md) for the HOME Menu panic evidence, save/stop handling and pending hardware roundtrip check. Hourly steps/activity estimates from 1.66 remain included.

## Latest build: 1.66 hourly steps and estimated activity

See [HOURLY_ACTIVITY.md](HOURLY_ACTIVITY.md) for exact hourly records, estimated minute graph, source documentation and installation status.

## Latest release: 1.65 pressure sensor and physical IR transport

Installed on the 3DS. See [PRESSURE_SENSOR.md](PRESSURE_SENSOR.md) for the shared sensor model, native altitude checks, and remaining physical-meter pairing validation. On PC, click **Restart meter** to load the rebuilt firmware engine.

## Latest build: 1.64 system pedometer import (installed)

See [SYSTEM_STEPS.md](SYSTEM_STEPS.md) for automatic imports of today's 3DS step total, native-history validation, and hardware limitations. Installed console version is 1.64; hardware source/import total 10 verified.

Latest hardware trace reaches clock-settings transfer after identity acknowledgement. Version 1.58 removes the failed transceiver-power experiment from 1.57, restoring the default IR power behavior while retaining stale-packet cleanup. Registration remains unverified.

Factory-state startup now follows the firmware registration screen and initializes the LCD, fixing the erased-save sound hang.

IR sessions now use 1× timing independently of selected emulator speed; timed logs are buffered during IR, and transmit errors let native timeout handling continue.

New 3DS faster CPU and L2 cache are enabled by default for testing; emulator default remains ¼×.

During emulation, **D-pad left/right changes speed**: ¼×, ⅓×, ½×, 1×, 2×.

**Version 1.58:** original-firmware Fit Meter emulation on 3DS, X toggle, Y/B/A buttons, ¼-speed pacing, larger LCD, saved emulator logs and wireless Luma dump retrieval. See [3DS emulator notes](EMULATOR_3DS.md). Physical GamePad IR interoperability remains unverified.

**Version 1.31:** recordings have New York date/time filenames; verified wireless cleanup and cutoff-based pruning are available; self-updates now refresh the main SD 3DSX. The old recordings were removed from hardware after backup. The physical IR handshake remains unresolved.

**Version 1.28:** Y starts/stops a passive SD recording without the computer. Green = recording; red = stopped/saved. START saves before exit. See [the recorder instructions](diagnostics/Y_BUTTON_RECORDER_V1_27.md). Collection is explicit; no IR test starts on reconnect.

**Version 1.26:** user-requested factory-reset operation, gated by a successful Wii U-role handshake. Acknowledgement alone does not prove erasure. The unsuccessful early-receive experiment was removed.

**Latest experiment: v1.25** arms bootstrap reception immediately after starting transmission, before waiting for the send event. This tests a measured receive gap; concurrent service support and physical handshake success remain unverified. See [timing and limits](diagnostics/EARLY_RX_V1_25.md).

**Latest fix: v1.24** corrects event-wait handling: positive timeout status was being mistaken for reception completion, repeatedly cancelling/rearming RX. It also corrects TX timeout interpretation. See [the confirmed polling defect](diagnostics/WAIT_STATUS_V1_24.md). Physical handshake success is still unverified.

**Latest: v1.23** was uploaded and launch-confirmed on the 3DS. Bootstrap reception now uses exact eight-byte advertisements and seven-byte ACKs, with microsecond checkpoints. A physical handshake has not yet been verified. See [handshake investigation](diagnostics/HANDSHAKE_V1_23.md). No IR test starts merely from an update.

**October 30 update:** Staged bridge v1.22 disables the invalid live-count experiment and fixes asset writes to use 509-byte segments. The [emulator panel](../fitmeter-rl78-lab/README.md) now uploads genuine game text, sound and sample Mii banks to a virtual meter and provides explicit 3DS controls. This build has not been deployed or verified on physical IR.

# Fit Meter IR Bridge for New Nintendo 3DS XL

This app lets the computer control the 3DS infrared port over Wi-Fi. The 3DS stays aligned with the Fit Meter, forwards raw bytes and IR service results, and waits for computer commands. It does not automatically pair, write settings, probe commands, or enter diagnostics.

The current build is version **1.58**: `3ds/fitmeterbridge.3dsx`. Its default computer address is **10.0.0.123**, verified on the computer's Wi-Fi interface. TCP port **33333** carries the bridge connection. The computer controller exposes a local API at `127.0.0.1:33334`.

## Run

1. Extract the SD-card ZIP to the root of the 3DS SD card. It contains `3ds/fitmeterbridge/fitmeterbridge.3dsx`, its SMDH icon/metadata, and `host.txt`.
2. Connect the 3DS to Wi-Fi on the same local network as the computer.
3. Run **Fit Meter IR Bridge** from Homebrew Launcher. It automatically connects to `10.0.0.123:33333` and retries if the connection is lost.
4. Leave the 3DS and Fit Meter IR windows facing each other. Start the meter's sync using its center button when a test needs an advertisement.

The computer receiver was started during setup. If it needs restarting, run:

```sh
python3 computer/bridge_host.py --bind 10.0.0.123 --log captures/live.jsonl
```

The 3DS screen should show **CONNECTED**, along with its IR result, received/transmitted byte counts, queue size and dropped-byte count. START stops the app and closes the connection. No data is sent to the meter merely by launching the bridge.

To change the computer IP, edit `sd:/3ds/fitmeterbridge/host.txt`. The receiver must listen on the matching address. If the app remains at “connecting”, check that both devices are on the same LAN and the computer allows inbound TCP port 33333 from that LAN. No router port forwarding is needed.

## Computer controls

These commands use only Python's standard library:

```sh
python3 computer/bridge_client.py status
python3 computer/bridge_client.py rx --timeout-ms 3000
python3 computer/bridge_client.py clear
```

`rx` captures existing queued bytes and newly received data. It does not transmit. Other operations are `tx`, `txrx`, `baud`, `stop`, and `start`. Transmissions take literal hexadecimal bytes; the bridge does not add framing, CRC or SAMU commands.

The importable client allows active testing from computer scripts:

```python
from bridge_client import rpc
state = rpc('status')
capture = rpc('rx', timeout_ms=3000, max_bytes=4096, idle_ms=4)
```

The `txrx` operation sends bytes and waits for a response within one 3DS request, reducing network round trips. It preserves previously queued RX bytes; explicitly use `clear` when a test needs a fresh queue. Bitrate value 3 selects the initial 115200-bit/s setting.

The receiver records requests, received bytes, IR results and computer timestamps in `captures/live.jsonl`. These timestamps describe network operations, not individual IR pulse timing. The 3DS has a 64 KiB receive queue and reports dropped bytes. Computer control serializes requests; captures may be returned as fragments rather than whole IRC frames.

The local API is bound to loopback. The 3DS's outbound connection is used for IR operations only; the bridge provides no computer shell or general filesystem access.

## Verification and limits

The app was cross-compiled with devkitARM GCC 16.1.0 and libctru from devkitPro's official SDK image. The result is recognized as a Nintendo 3DS Homebrew Application. The computer controller passed tests using real TCP and HTTP sockets with a simulated 3DS, fragmented responses, invalid requests, service errors, logging and disconnection.

Physical testing has verified Wi-Fi control, CRC-valid IR reception, and computer-triggered upload/relaunch. A transmit cancellation call crashed the system IR service in version 1.4. Version 1.5 removes that call; its meter handshake is still under test. Firmware analysis can continue without the bridge. Physical tests help verify timing, accepted packets and visible debug behavior. The bridge does not itself establish a working debug-mode entry sequence.

Codex can issue commands through the computer controller during active work in this chat. The receiver does not schedule tests or make decisions by itself after the chat stops.

## Build and test

With devkitPro's `3ds-dev` installed, set `DEVKITPRO` and `DEVKITARM`, then run `make` in `3ds/`. [Official SDK image sources](https://github.com/devkitPro/docker)

```sh
python3 computer/test_bridge.py
```

Research notes: battery reinsertion with the button combinations the user tried did not enter diagnostics, and the Mii data survived. This supports persistent storage; the exact storage medium for Mii data is not yet identified. Read-only connection tests have been attempted. No SAMU settings writes have been sent.


## Version 1.1 connection retest

The first physical attempt reached the computer TCP listener but reset before completing the greeting. Version 1.1 uses blocking initial connection establishment followed by nonblocking I/O, and displays the network stage and errno. The connection fix was subsequently verified on the physical 3DS.


## Updating a running bridge

Versions 1.2 and later accept computer-triggered app updates over the bridge connection. The uploader sends bounded chunks, verifies the total size and CRC32, and relaunches through Rosalina using alternating app files. This was verified on the physical 3DS through updates to versions 1.3 and 1.4. It is the bridge's own upload protocol; Homebrew Launcher's standard 3dslink Netloader remains the recovery method if the app or system has crashed.

```sh
python3 computer/bridge_client.py deploy --file 3ds/fitmeterbridge.3dsx
python3 computer/bridge_client.py log
```

The checkpoint log is `sd:/3ds/fitmeterbridge/bridge.log`. If the system crashes, press A to save the Luma dump, then recover the log and newest `/luma/dumps/arm11/` file over FTP. See [hardware findings](diagnostics/HARDWARE_FINDINGS.md).


## Local buffered tests and screen colors

Version 1.6 added a bounded test plan that runs entirely on the 3DS. The computer sends the target role and a list of read requests before the test begins; the 3DS handles framing, CRC, connection acceptance, data requests and acknowledgements without a Wi-Fi round trip for every frame. Raw frame traces and relative timestamps return with the results. No settings-write commands are permitted in this plan format.

Version 1.7 uses a solid bottom-screen signal: **green means press Retry**, **red means stop retrying**, and **yellow means idle or updating**. The computer operator also announces each active test window and its end.

```sh
python3 computer/bridge_client.py plan --timeout-ms 20000
```

The default plan requests identity and time only. Its response separates transport success from `plan.ok`, includes the failure stage, and reports any trace-buffer overflow. Debug traces are bounded; they are not a lossless recording of every IR pulse. Network reception and local-plan records are saved in `captures/live.jsonl`.

The receive path and updater have been verified on hardware. The system-service transmit cancellation call was removed, but subsequent windows have not yet completed a handshake, so the transmit fix is not declared verified. The app remains experimental.


## Version 1.12 timing and music

Caches the send completion event and avoids restarting receive immediately before a local reply. Local plans can last up to 90 seconds. Query error status before restarting receive, so the result is not mixed with a new receive operation. A complete handshake remains unverified.

The music server now randomly selects a FLAC for each new stream, converts it to stereo 32000 Hz Ogg Vorbis on the computer, and streams it over Wi-Fi. The 3DS drops the old stream when a test stops and buffers a fresh song for the next test. Each successful selection appends a JSON line with America/New_York timestamp and source filename to `playlist log.txt` inside the soundtrack directory. That early version retained cached Ogg files; version 1.17 replaced this with temporary conversion files and removed the old cache. HTTP uses port 33335; decoding runs on a separate 3DS audio thread. The user previously confirmed that music plays during green and stops on red.

```sh
python3 computer/music_server.py --library '~/Music/Mario Kart World - Unofficial Soundtrack [FLAC]'
```

## Explicit live-sensor diagnostic probe (version 1.13)

The user requested an attempt to enter the documented firmware diagnostic mode. `sensor_debug` is a separate operation with a fixed target and payload. It waits for a peer connection (04/04), requires the initial F3, then sends SAMU write FF, argument zero, payload F2. It never selects F0/F1 factory/storage subcommands. The full sequence runs locally on the 3DS.

```sh
python3 computer/bridge_client.py sensor_debug --timeout-ms 90000
```

A result of `connect_failed` means no diagnostic command was sent. `sensor_command_failed` means the later exchange did not complete; inspect the trace to see which bytes were sent. `sensor_command_acknowledged` means an acknowledgement was received; the operator must still confirm the meter LCD actually changed to diagnostics. No claim of successful debug entry follows from compilation or a simulated test. The old read-only plan remains separate.

See `diagnostics/CONNECTION_PAIRING_AUDIT.md` for the firmware checks, game registration fields and why no save-file key was found at the current failing stage.

## Version 1.15: source-verified payload mask and complete byte traces

The game worker and meter firmware both XOR application data bytes with AA. Version 1.15 encodes write data before framing/CRC and decodes read data after CRC. IRCU type/request/ACK bytes and connection frames stay clear. A diagnostic payload F2 therefore appears on the wire as 58. The handshake remains unverified; this correction applies after connection.

Local traces now include RAW_RX records before rejecting invalid CRC or incomplete frames. This distinguishes valid packets from the bytes the service actually delivered. See `diagnostics/game/README.md` for 234 decompiled game functions, firmware cross-checks, default payload handling and limitations.

## Passive GamePad reference capture (version 1.16)

`python3 computer/bridge_client.py sniff --timeout-ms 30000` records a normal Wii U sync. Aim the 3DS IR receiver toward the GamePad while the GamePad and Fit Meter perform their usual exchange. This explicit mode contains no transmit path. Green/music marks recording; red marks completion. RAW_RX retains bytes before framing/CRC checks; RX records valid frames. Capture overflow is reported.

## Continuous random music (version 1.17)

```sh
python3 computer/play_music.py --library '~/Music/Mario Kart World - Unofficial Soundtrack [FLAC]'
```

This starts a detached HTTP streamer and enables continuous music on the connected 3DS, independently of this chat. Songs are chosen randomly from the FLAC directory; timestamps and selections continue to append to its `playlist log.txt`. Conversions use a temporary `/tmp/fitmeter-music-*` directory and each Ogg is removed after its HTTP stream closes. Server termination cleans up its temporary directory. Earlier retained Ogg conversions were removed.

Music mode stops IR reception, rejects transmit/test requests, and leaves the bottom screen yellow. START on the 3DS stops playback and exits. The computer and 3DS must remain on with Wi-Fi connected. `rpc('music', enabled=False)` disables music mode when testing resumes. Runtime PID/log files are in `/tmp/fitmeter-music-player-<uid>/`.

The user deferred further Wii U/Fit Meter testing until tomorrow. No IR testing is running. The prior supposed GamePad reference capture occurred with the Wii U off and therefore contains meter advertisements only.

## Music controls and KDE launcher (version 1.18)

Search the KDE application menu for **3DS Mario Kart World Music**. It starts the detached music services, enables playback and displays the song reported by the 3DS. Play and Stop control playback; closing the desktop window leaves streaming running. The installed launcher is `~/.local/share/applications/3ds-mario-kart-world-music.desktop`, which invokes `~/.local/bin/3ds-mario-kart-world-music` and this project's `computer/music_desktop.py`. The desktop controller uses PyQt5.

The 3DS bottom screen shows the current song title supplied in each HTTP audio response. **D-pad Right** discards the current audio stream and requests another random song. **SELECT** toggles both screen backlights while audio and Wi-Fi continue. **START** stops music, restores backlights and exits. A new song may take a few seconds to convert and buffer. All Ogg conversions remain temporary under `/tmp`; timestamped choices still append to the source library's `playlist log.txt`.

Version 1.18 was deployed wirelessly: hardware status reports the current title, successful LCD service initialization, active music and zero IR transmissions. Physical SELECT and D-pad presses await user verification. Compilation and 11 automated host/playlist tests passed.

## Shutdown timer (version 1.19)

Press **D-pad Down** to arm a 30-minute console shutdown timer; pressing Down again restarts the full 30 minutes. **D-pad Up** cancels it. The bottom screen displays the remaining minutes and seconds. SELECT can turn off the backlights while the timer and music continue. Keep this homebrew running: exiting, updating, or restarting it clears the timer. The timer uses the 3DS monotonic system tick and requests a hardware system shutdown through PTMSYSM at expiry. Service errors appear on screen and in bridge status. Closing the lid suspends the app; an expired timer is handled when the app resumes.

## Offline RL78 firmware execution

The [RL78 execution audit](diagnostics/RL78_EXECUTION_AUDIT.md) supersedes the earlier assumption that a fresh peer connection can accept an immediate FF write request. The separate computer-side firmware lab executes the original connection and diagnostic instructions, with explicit hardware substitutions and reproducible traces. It makes no IR transmissions. Conditional entry into the live-sensor routine is reproduced, but remote reachability of its internal prerequisites remains unresolved.

Read-only physical meter capture, analysis and explicit PC/3DS imports: [SYNC_DUMP.md](SYNC_DUMP.md). Bridge 1.74 uses L for standalone SD capture.
