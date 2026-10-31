Current 3DS port: [emulator notes](fit_meter_3ds_emulator.md). [Region and units investigation](fit_meter_region.md).

**Captured registration update (October 30):** [Full Wii U → meter data inventory, personal Mii extraction, reset/registration captures, and the Register Little Mac emulator profile](fit_meter_recorded_registration.md). Includes per-bank sizes/provenance and explicit missing-capture game-file fallbacks. The initial meter F3 is now recorded; the 3DS physical handshake is still unresolved.

**Game asset/pacing update:** Virtual pairing now sends genuine English text, graphics, sound and the game's sample Mii. Native readback and LCD output verify them. Fixed ACKed-but-corrupt 255-byte writes to 509-byte blocks, added native preference loading, and fixed multiplying UI timers. The [current lab documentation](../fitmeter-rl78-lab/README.md#genuine-wii-fit-u-setup-assets-and-shared-protocol-correction) describes limits and explicit 3DS controls.

**Interactive emulator update:** The [live window](../fitmeter-rl78-lab/README.md#interactive-meter-window-october-30) now defaults to normal UI tasks, supports native center-hold wake, and offers verified virtual pairing/reset/snapshots. F1/F2 debug modes require an explicit selection. Fake pairing registers identity only; Mii/text assets and full hardware timing remain incomplete.

**LCD/audio emulator update:** The live RL78 window now renders original firmware LCD pixels and supports approximate PWM sound playback. Sensor values and audio timing remain unvalidated; see [emulator instructions](../fitmeter-rl78-lab/README.md#live-lcd-and-sound-window-october-30). No physical test is running.

# Fit Meter firmware verified analysis

**October 30 RL78 execution update:** The [execution lab](../fitmeter-rl78-lab/README.md) now reproduces unseeded role-3 live-sensor entry using the actual 3DS protocol core. Firmware instructions set all debug prerequisites from the exchange. The earlier rejection finding applies to role 2 only. Physical hardware still fails before F3; see the [current findings](../fitmeter-rl78-lab/DEBUG_ENTRY.md) and [execution audit](../fitmeter-ir-bridge/diagnostics/RL78_EXECUTION_AUDIT.md). Persistent virtual registration and conditional erase tests also run locally; no physical wipe was performed.

Updated October 29, 2026. Target software platform: the user's homebrew-enabled New Nintendo 3DS XL.

`Fit Meter (World).bin` is a 65,536-byte image with coherent Renesas RL78 startup code. The strongest new finding is an IR receive path into factory diagnostics that depends on the connection role. Its complete activation sequence is not yet hardware-tested.

See [full findings](../fitmeter-research/FINDINGS.md), [recovered pseudocode](../fitmeter-research/firmware/recovered_logic.c), and [3DS source instructions](../fitmeter-research/3ds/README.md).

## Confirmed byte and code evidence

- SHA-256: `8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6`.
- MD5: `ad767d1e92eb368cc17c01361284cb36`.
- Reset vector: `0x0446`. Coherent RL78 instructions initialize register bank, stack, RAM and initialized data.
- Last non-`FF` byte: `0xF5AB`.
- Option-area bytes at `0xC0`: `6E 3B AA 04`; ten bytes at `0xC4` are zero. Exact chip model and programming/debug protections require the matching MCU manual.
- CRC-8 polynomial `0x07` table at `0x2748`; routine `0x6797` uses it.
- Immediate comparisons with `A5`, `F0` and `F1` do exist. GNU objdump prints many byte immediates in decimal, explaining why a hex-only search can miss them.

The original claim that the image could freely be reflashed because no whole-image signature was found was unsupported. The original battery-insertion button combination was speculation.

## Factory and live sensor mode

The receive handler at `0xC408` checks role RAM `0xFFC4B`. Role 1 takes the ordinary Wii U branch at `0xC4B9`. Roles 2 and 3 can reach the command `FF` check at `0xC45E`.

In that branch the firmware copies the application payload into RAM `0xFFB08`, sends IRCU `F3`, and sets status `DA`. The synchronization routine checks status `DA` at `0x6805` and calls factory entry `0xD0F9`.

Role 2 is assigned after accepting a peer's `01 04 04 cid` advertisement. Role 3 is assigned after acceptance of the meter's alternate advertised connection ID. The meter emits both `01 03 04 cid` and `01 04 04 cid` advertisements, also visible in upstream captures. This supports investigating a meter-to-meter role; it does not establish a tested recipe.

The diagnostic buffer's first byte selects:

| Byte | Behavior at `0xD0F9` |
|---|---|
| `F0` | Storage helper operations with IDs `D9` and `DA`, then factory loop `0xD143`. |
| `F1` | Factory loop `0xD143`, including additional payload validation and storage-related calls. |
| `F2` | Live sensor loop `0xD20E`. |
| Other | Disable interrupts and stop CPU. |

Full entry still requires checking role/state prerequisites and payload length/layout. The factory loop validates additional bytes, a checksum and `E2 E1` markers. Do not describe unknown commands as harmless read probes. The supplied 3DS app does not transmit these diagnostics.

## Factory display references

| Address | Evidence |
|---|---|
| `0xD273` | Pressure and temperature formatting. |
| `0xD30C` | Version and sensor display routine. |
| `0xD31A` | References `Sep 27 2012`. |
| `0xD418` | References `BAT:%04X`. |
| `0xD440` | References `CAL:%04X`. |
| `0xD587` | Eleven-state factory dispatch. |
| `0xD637` | References `SAMU LINE `, string at `0x3742`. |
| `0xD647` | References `TEST`, string at `0x374E`. |
| `0xDD00` | References `RESULT:OK`, string at `0x3822`. |

These routines exist and have code references. Button-only access and unused production features remain unresolved.

## Protocol corrections from the Wii U executable

Data frames include a two-byte big-endian expected-response field before the IRCU packet:

```text
A5 cid flags_size [size_low] response_hi response_lo IRCU_payload CRC8
```

Control frames have no response-length field. The encoded data-body length includes both response bytes. CRC-8 covers the preceding entire frame.

The ordinary role waits for the meter's initial `F3`, then sends `F4 command argument_hi argument_lo`. Reads receive `F0` and final `F1`, acknowledged with `F2` and `F3`, followed by the meter's concluding `F3`. Writes receive `F2` after their request, then send chunks `F0/F1` and expect `F2/F3`. The game's `0x02037518` confirms that mapping; upstream enum names are inconsistent in places.

The game requests nine identity bytes at `0x0201B1E4` and **six time bytes** at `0x0201B294`. Both `SetTime` implementations allocate six bytes. The explicit version at `0x0201AFC4` builds `00 year_argument (month_argument+1) day_argument hour_argument minute_argument`. No seconds byte is sent. The public seven-byte format should not be used as established fact for this build.

## Buttons and extra command candidates

The user confirms three physical buttons: left, center and right. Routine `0x1203` samples three active-low inputs at `0xFFF0E.7`, `0xFFF02.6` and `0xFFF02.5`. Routine `0x12A4` recognizes press/hold events including a combined-input event 6. Physical left/right pin assignment and a button-only debug entry sequence remain unverified. The existence of combination handling does not prove that a combination opens diagnostics.

The helper at `0xCDA8` contains explicit comparisons with write IDs `86`, `87` and `88`, beyond the public table ending at `85`. Their purpose, payload and reachability through the IR state machine need further tracing; do not present them as confirmed unused features.

## 3DS software and remaining work

[Fit Meter Lab](../fitmeter-research/3ds/README.md) contains a bounded IRC/IRCU core, identity/time reads, SD logs and experimental time/icon writes. Host tests pass with AddressSanitizer and UndefinedBehaviorSanitizer. devkitARM was unavailable and its package server returned HTTP 403, so no 3DSX or hardware success is claimed.

Next: build and capture identity/time on the New Nintendo 3DS XL, verify calendar bytes, validate one ordinary write, then reconstruct the alternate-role diagnostics. History formats, storage layouts, exact MCU peripherals and step/altitude algorithms still require work. Linear disassembly is not complete C decompilation.

Original notes are retained under `../fitmeter-research/prior-notes/`. The firmware and game binaries were not modified.


## Current bridge app

The user changed the software request to a Wi-Fi IR bridge for computer-controlled testing. [Fit Meter IR Bridge](../fitmeter-ir-bridge/README.md) is compiled as a 3DSX and defaults to the verified computer address `192.168.1.100:33333`. The earlier toolchain blocker was resolved using devkitPro's official SDK image. Physical IR/network tests on the 3DS remain pending; the bridge sends no automatic meter commands.

The user reports that battery reinsertion while holding the button combinations they tried did not enter diagnostics, and their Mii data survived. This supports persistent storage, but the exact medium for the Mii is unverified.

## October 30 connection/pairing follow-up

The user confirms this registered meter synchronizes with its Wii U. The 3DS bridge has been built and deployed through version 1.12; Wi-Fi, RX, updates, streamed music and ten consecutive IR send completions were verified, but the initial meter F3 acknowledgement is still missing. No SAMU settings writes or wipe commands were sent.

Firmware CA02–CA60 checks CRC, the 81 acceptance header and current advertised connection IDs F212/F213 before F3. Helper CB93 unconditionally returns success. No stored identity/key comparison occurs on this traced path. The game separately stores a nine-byte identity record (save-data ID, meter ID, registration byte). C8E0 sends an initial 03/04 advertisement; later passes send 04/04 with a shorter receive-wait value. Full annotated evidence is in `../fitmeter-ir-bridge/diagnostics/CONNECTION_PAIRING_AUDIT.md`.

## October 30 payload correction from both executables

Wii U ThreadMain XORs application data bytes with AA before sending (02019434) and after receiving (02019A00). Fit Meter helper 6C1E performs the matching operation on bytes after IRCU F0/F1; BE2E/BE8F occur after receive CRC validation, and C6D3/C70D occur before transmit CRC generation. The framing, command request and ACK bytes are not masked. The mask is fixed; this is not a save-specific secret. Diagnostic FF payload F2 must be carried as wire byte 58. Bridge version 1.15 fixes data read/write handling. No diagnostic payload was transmitted in prior attempts because they failed before the required handshake.

The game API Send with a null pointer substitutes one semantic zero byte, which becomes AA on the wire. Its standalone F0/F2 application commands must not be confused with the FF diagnostic subcommands. Focused decompilation now covers 234 game functions; see `../fitmeter-ir-bridge/diagnostics/game/README.md`. Automated RL78 candidates are separately labeled, with known incorrect branches documented. The checked fragments and original assembly remain the basis for conclusions.
