# Fit Meter firmware verified analysis

Updated October 29, 2026. Target software platform: the user's homebrew-enabled New Nintendo 3DS XL.

`Fit Meter (World).bin` is a 65,536-byte image with coherent Renesas RL78 startup code. The strongest new finding is an IR receive path into factory diagnostics that depends on the connection role. Its complete activation sequence is not yet hardware-tested.

See [full findings](FINDINGS.md), [recovered pseudocode](firmware/recovered_logic.c), and [3DS source instructions](3ds/README.md).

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

[Fit Meter Lab](3ds/README.md) contains a bounded IRC/IRCU core, identity/time reads, SD logs and experimental time/icon writes. Host tests pass with AddressSanitizer and UndefinedBehaviorSanitizer. devkitARM was unavailable and its package server returned HTTP 403, so no 3DSX or hardware success is claimed.

Next: build and capture identity/time on the New Nintendo 3DS XL, verify calendar bytes, validate one ordinary write, then reconstruct the alternate-role diagnostics. History formats, storage layouts, exact MCU peripherals and step/altitude algorithms still require work. Linear disassembly is not complete C decompilation.

Original notes are retained under `prior-notes/`. The firmware and game binaries were not modified.
