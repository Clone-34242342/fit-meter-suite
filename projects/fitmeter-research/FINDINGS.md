# Fit Meter firmware findings and protocol corrections

The strongest new finding is a connection-role-dependent diagnostic path that leads from an IR receive handler to factory-test and live-sensor code. It provides a concrete route to investigate beyond the ordinary Wii U command set. Its complete activation sequence still needs reconstruction and hardware confirmation.

## Firmware identification

The input is `Fit Meter (World).bin`, 65,536 bytes, MD5 `ad767d1e92eb368cc17c01361284cb36`. The last byte differing from `FF` is at `0xF5AB`. The reset vector points to `0x0446`; decoding there as RL78 yields coherent startup code that selects register bank 0, initializes the stack and RAM, copies initialized data from flash, and invokes initialization routines.

The bytes at `0xC0–0xC3` are `6E 3B AA 04`; the ten bytes at `0xC4–0xCD` are zero. These offsets fit RL78 option/security areas. The exact MCU model and its programming protections require part identification and the corresponding Renesas manual. The dump alone does **not** establish that arbitrary reflashing is possible or that there is no integrity check elsewhere.

The complete 256-byte CRC-8 polynomial `0x07` table occurs at `0x2748`. Routine `0x6797` indexes that table at `0x67B8`, supporting its use in protocol framing. See `firmware/crc8.s`.

## Corrections to the earlier notes

| Earlier claim | Evidence and correction |
|---|---|
| Protocol dispatch does not compare the magic and packet types directly | The listing contains `CMP A,#165` at `0xBD91` and `0xC9A5`, plus comparisons against `F0/F1` at `0xBDE2/0xBDE8`. GNU objdump prints many byte immediates in decimal. |
| Factory menu probably requires a battery insertion button combination | A software path from IR reception into factory routines exists. A power-on combination remains unverified. |
| Time payload is seven bytes including seconds | This game's `ReceiveTimeData` at `0x0201B294` requests **six** bytes. Both `SetTime` implementations allocate and send six bytes. |
| Raw data frame is just an IRCU packet after the IRC header | A two-byte big-endian expected-response field precedes the IRCU packet. Omitting it produces a malformed data exchange. |
| Upstream is an already working 3DS sync implementation | The current upstream describes itself as a nonfunctional prototype; transmission functions are unfinished. Its notes and captures are useful evidence, with source inconsistencies requiring checks. |

The public IRCU description also conflicts with its own sequence diagram about which peer is primary. Here, use the roles demonstrated by the game: the console issues `F4` requests after the meter sends its initial `F3`.

## Wire format for the ordinary Wii U role

```text
control frame:
A5 cid flags_and_length [length_low] control_payload CRC8

data frame:
A5 cid flags_and_length [length_low] response_hi response_lo IRCU_payload CRC8
```

Bit 7 marks a control frame. Bit 6 selects the extended length form. The body length includes the two response bytes for data frames; the CRC covers all preceding frame bytes. The extended form stores the high six length bits in the flags byte.

The captured advertisement `A5 00 84 01 03 04 EB F9` comes from the meter. Accept it with connection ID `EB`, wait for an IRCU `F3`, then issue requests. Treat bytes `03 04` as the observed Wii U-targeted advertisement rather than adopting the conflicting source/target parameter names in the Rust implementation. The meter also emits `01 04 04 cid`, as confirmed both by its firmware and an upstream binary capture.

For a read, send IRCU `F4 command argument_hi argument_lo`, receive `F0` chunks and a final `F1`, and reply with `F2` or `F3` respectively. The game then waits for the meter's concluding `F3`. The expected-response field must allow space for the IRCU type byte as well as returned application data.

For a write, send the `F4` request with command bit 7 set, wait for `F2`, send `F0`/`F1` data chunks, and expect `F2`/`F3`. This mapping is directly visible in the game's `__IRCUSendWaitAck` at `0x02037518`, avoiding the reversed enum names in part of upstream's Rust code.

The ordinary application command list is reads `00–06` for identity, time and activity history; writes `80–85` for identity, time, localization, icon, Mii information and personal settings. The included app exposes only identity/time reads and time/icon writes. History decoding and a full Wii U initialization sequence remain additional work. [Upstream SAMU documentation](https://github.com/HenkKalkwater/fitmetersync/blob/master/docs/samu.md)

### Time payload in this game

`SetTime` at `0x0201AFC4` constructs:

```text
00 year_argument (month_argument + 1) day_argument hour_argument minute_argument
```

The explicit game arguments are byte-sized, and its month argument is zero based. The included app follows the public year convention of years since 2000; the exact calendar convention should be checked against the first six-byte meter read before writing. No seconds byte is sent by these game functions. Identity reads request nine bytes, visible at `0x0201B248`.

## Factory diagnostics reached through IR

The relevant chain is:

```text
received data handler 0xC408
  -> role check at 0xC450
  -> command FF check at 0xC45E
  -> copy application payload to RAM 0xFFB08
  -> send F3 and set status DA at 0xC47C
sync routine 0x67CD
  -> status DA check at 0x6805
  -> factory entry 0xD0F9
```

The RAM role byte is at `0xFFC4B`. Role 1, assigned when accepting the Wii U-targeted connection ID, branches to the ordinary handling at `0xC4B9`. Roles 2 and 3 can reach the special `FF` branch. The connection routine assigns role 2 after accepting a peer advertisement whose device bytes are `04 04`, and role 3 after an acceptance matching its alternate advertised connection ID. See `firmware/connection.s` and `firmware/diagnostic_receive.s`.

This makes a meter-to-meter role a concrete lead for diagnostics. It does not prove that sending `FF` during a normal Wii U session enters the menu. Table initialization, state transitions, and any prerequisite data still need tracing.

At `0xD0F9`, the first byte of the diagnostic buffer selects:

| Diagnostic payload byte | Static behavior |
|---|---|
| `F0` | Calls storage helpers with IDs `D9` and `DA`, then enters `0xD143`. |
| `F1` | Enters factory loop `0xD143`. |
| `F2` | Enters live-sensor loop `0xD20E`. |
| Other values | Disables interrupts and executes `STOP`. |

The factory loop checks more payload: a byte at offset 30 in the range `29–3F`, an additive checksum, and marker bytes `E2 E1`. Validated content reaches another storage-related helper. These operations make a blind command sweep inappropriate as a way to classify supposedly harmless commands. The included app does not send this diagnostic command.

### Confirmed factory display references

| Routine or reference | Evidence |
|---|---|
| `0xD273` | Formats pressure and temperature measurements. |
| `0xD30C` | References the embedded `Sep 27 2012` version string at `0xD31A`; formats sensor/calibration information. |
| `0xD418`, `0xD440` | References `BAT:%04X` and `CAL:%04X`. |
| `0xD587` | Dispatches eleven factory states to routines through `0xDFEB`. |
| `0xD62B` | References `SAMU LINE ` at `0xD637`, and `TEST` at `0xD647`. |
| `0xDD00` | References `RESULT:OK`. |

These features are present and have code references. Whether any is unused in normal production or accessible with buttons alone is unresolved.

## Three button handling and additional write candidates

The unit has left, center and right buttons, confirmed by the user. Routine `0x1203` samples three active-low inputs: `0xFFF0E` bit 7, and `0xFFF02` bits 6 and 5. It builds a three-bit sample and updates three button states. Routine `0x12A4` converts them into events, including a combined held-input event with value 6 at `0x1301`. Those events are stored for the ordinary UI and the factory UI via `0x7AEE` and `0xD4BE`.

The physical left/right-to-pin assignment is unverified. This combined-input code is evidence that combinations are recognized, but it does not establish a debug-entry combination: the traced factory-entry calls still originate in the diagnostic dispatcher. See `firmware/button_scan.s` and `firmware/button_factory_events.s`.

The storage-related helper at `0xCDA8` also explicitly compares write IDs **86, 87 and 88** at `0xCE61`, `0xCE66` and `0xCE6B`, beyond the public command table ending at 85. Branches for 86 and 87 reset RAM words at `0xFF750` and `0xFF74E` to `FFFF`; common handling calls a storage helper using an index derived from the command. Their wire reachability, payload sizes and purpose remain unresolved. These are candidates for additional commands, not confirmed unused features. See `firmware/extra_write_ids.s`.

## What the 3DS source implements

`3ds/source/protocol.c` independently implements bounded IRC framing, CRC checking, the Wii U-role handshake, segmented reads, exact replay on peer `F5`, and selected writes. It aborts on timeouts rather than blindly replaying potentially stateful application data. The simulator exercises these paths.

The hardware adapter in `main.c` uses libctru's raw `ir:u` interface. Bitrate value 3 is documented as 115200 bits/s. Variable-length reception uses shared memory as a ring, queried with IPC command 7, and reception is stopped during transmission to avoid local echo. These transport choices still need a real New Nintendo 3DS XL test. [libctru IR implementation](https://github.com/devkitPro/libctru/blob/master/libctru/source/services/ir.c), [IRU bitrate research](https://www.3dbrew.org/wiki/IRU:SetBitRate), [IRU receive behavior](https://www.3dbrew.org/wiki/IRU:StartRecvTransfer)

The icon sender accepts a 400-byte file and sends bank 0. The earlier notes' 40×40 two-bit dog-icon interpretation is a starting hypothesis for this sender; expression/bank semantics and physical display behavior need confirmation. Preserve an original icon for comparison. The Wii U game's image-generation function is included at `0x0201D054` for further tracing.

## Next experiments

1. Build the homebrew and run identity/time reads on your New Nintendo 3DS XL. Inspect the saved raw frames and payloads before any write.
2. Verify the six-byte calendar convention and perform one clock write. Compare the LCD and a fresh read.
3. Confirm icon-bank addressing from the game's send-buffer construction or an actual Wii U sync capture; then compare a known dog icon on the meter.
4. Reconstruct the role 2/3 setup and the full `FF` payload format, especially storage side effects, before attempting factory entry.
5. Follow the ordinary command tables and storage descriptors for `07–0B` candidates. A range check in the firmware includes these values, but that alone does not prove each is a useful extra read command.

Complete decompilation still requires identifying indirect calls and data tables, naming peripheral registers for the exact MCU, recovering storage layouts, and tracing the step/altitude algorithms. Linear disassembly includes data and cannot alone establish complete code coverage.

## Reproducibility and sources

GNU binutils 2.43.1 was built for target `rl78-elf`; no firmware was patched. `tools/analyze_firmware.py` regenerates the listing, vectors, CRC-table match, call candidates and focused slices. Wii U functions were extracted by ELF section addresses using pyelftools and decoded with Capstone; specialized paired-single floating-point instructions may be mislabeled by its generic PPC decoder.

The upstream repository was inspected at commit `192126ed5f07f5fd441261ebc7f74413be5f49e4`. [Repository and project status](https://github.com/HenkKalkwater/fitmetersync), [IRC framing](https://github.com/HenkKalkwater/fitmetersync/blob/master/docs/irc.md), [IRCU documentation](https://github.com/HenkKalkwater/fitmetersync/blob/master/docs/ircu.md). Your original firmware, executable and notes are the primary evidence for the new address-specific findings above.
