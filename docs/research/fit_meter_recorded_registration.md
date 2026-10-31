# Recorded Wii U → Fit Meter registration data

Updated October 30, 2026. This inventory comes from the user's passive SD
recordings, not an invented setup profile. Personal binary data stays in the
local project. The physical Fit Meter was reset/registered by the user using
the Wii U; the 3DS recorder transmitted zero IR bytes.

## Recordings and direction

| Recording | Device-clock filename | Observed contents |
|---|---|---|
| 1 | `capture-2026-10-30_17-55-00-000001.fmr` | GamePad normal sync: identity, personal data, clock, MET/altitude/activity/calories/steps reads, clean close |
| 2 | `capture-2026-10-30_17-55-43-000002.fmr` | GamePad identity read, standalone `F0` reset with semantic zero (wire `AA`), close |
| 3 | `capture-2026-10-30_17-57-13-000003.fmr` | GamePad full registration writes; source for this inventory |
| 4 | `capture-2026-10-30_17-58-19-000004.fmr` | Meter advertisement, initial F3, registered identity reply, reset acknowledgements |
| 5 | `capture-2026-10-30_17-58-42-000005.fmr` | Meter advertisement, initial F3, erased identity reply (nine FF bytes), registration acknowledgements |

The direction/mapping is inferred from packet contents and agrees with the
user's description: first record the GamePad deleting/registering, then record
the meter doing the same. The two sides were recorded in separate sessions;
their timestamps must not be subtracted as if they were one simultaneous trace.
File times follow the 3DS clock and may differ from the Wii U/PC clocks.
All five files have complete save footers and zero application dropped bytes;
optical or receive-window losses can still occur.

## Data recovered

| Write command | Meaning | Banks | Total decoded bytes |
|---|---|---:|---:|
| `81` | Clock | 1 | 6 |
| `82` | Localized text/graphics/sound resource banks | 52 | 25552 |
| `83` | Personal Mii portrait/expression frames | 8 | 3200 |
| `84` | Mii metadata (FFLStoreData plus game wrapper) | 1 | 102 |
| `85` | Personal-data settings | 1 | 15 |
| `80` | Save-data/meter identity and registration flag | 1 | 9 |

There are 64 write operations. All eight 400-byte Mii frames, the complete
102-byte Mii metadata, 15-byte personal settings, nine-byte identity, and
six-byte clock are from CRC-valid captured packets. Nothing personal was
synthesized from the game's debug sample Mii. The eight frames contain distinct
eye/mouth expressions, including closed eyes and open mouths.

52 resource banks were addressed. Five were missing or incomplete in the
recording: decimal **5, 6, 8, 29, 48** (hex **05, 06, 08, 1D, 30**). Those
were restored from the original game's US-English SAMU archives. The captured
509-byte prefix of bank 48 matches the original asset. Completely missing
banks are explicitly marked as game-file fallbacks. Bank 50 is a complete
CRC-valid captured resource that differs from the static game asset; the
captured version was preserved. Other complete static resource banks match
the game data. The profile contains source labels and SHA-256 for every bank.

## Complete write inventory

Bank values in this table are hexadecimal. The [TSV inventory](fit_meter_recorded_registration_inventory.tsv)
includes full SHA-256 checksums and binary filenames.

| Command | Bank | Decoded bytes | Provenance |
|---|---|---:|---|
| `81` | `00` | 6 | captured, CRC valid |
| `82` | `00` | 428 | captured, CRC valid |
| `82` | `01` | 364 | captured, CRC valid |
| `82` | `02` | 320 | captured, CRC valid |
| `82` | `03` | 320 | captured, CRC valid |
| `82` | `04` | 496 | captured, CRC valid |
| `82` | `05` | 384 | game-file fallback |
| `82` | `06` | 192 | game-file fallback |
| `82` | `1D` | 420 | game-file fallback |
| `82` | `1E` | 420 | captured, CRC valid |
| `82` | `1F` | 400 | captured, CRC valid |
| `82` | `20` | 120 | captured, CRC valid |
| `82` | `21` | 360 | captured, CRC valid |
| `82` | `22` | 360 | captured, CRC valid |
| `82` | `23` | 750 | captured, CRC valid |
| `82` | `24` | 750 | captured, CRC valid |
| `82` | `25` | 750 | captured, CRC valid |
| `82` | `26` | 750 | captured, CRC valid |
| `82` | `27` | 750 | captured, CRC valid |
| `82` | `28` | 750 | captured, CRC valid |
| `82` | `29` | 750 | captured, CRC valid |
| `82` | `2A` | 750 | captured, CRC valid |
| `82` | `2B` | 750 | captured, CRC valid |
| `82` | `2C` | 750 | captured, CRC valid |
| `82` | `2D` | 750 | captured, CRC valid |
| `82` | `2E` | 750 | captured, CRC valid |
| `82` | `2F` | 750 | captured, CRC valid |
| `82` | `30` | 750 | game-file fallback |
| `82` | `10` | 352 | captured, CRC valid |
| `82` | `11` | 480 | captured, CRC valid |
| `82` | `12` | 384 | captured, CRC valid |
| `82` | `13` | 384 | captured, CRC valid |
| `82` | `14` | 384 | captured, CRC valid |
| `82` | `15` | 384 | captured, CRC valid |
| `82` | `16` | 800 | captured, CRC valid |
| `82` | `17` | 384 | captured, CRC valid |
| `82` | `18` | 576 | captured, CRC valid |
| `82` | `19` | 320 | captured, CRC valid |
| `82` | `1A` | 320 | captured, CRC valid |
| `82` | `1B` | 320 | captured, CRC valid |
| `82` | `1C` | 320 | captured, CRC valid |
| `82` | `31` | 256 | captured, CRC valid |
| `82` | `32` | 180 | captured, CRC valid |
| `82` | `33` | 1120 | captured, CRC valid |
| `82` | `07` | 372 | captured, CRC valid |
| `82` | `08` | 444 | game-file fallback |
| `82` | `09` | 384 | captured, CRC valid |
| `82` | `0A` | 384 | captured, CRC valid |
| `82` | `0B` | 384 | captured, CRC valid |
| `82` | `0C` | 384 | captured, CRC valid |
| `82` | `0D` | 384 | captured, CRC valid |
| `82` | `0E` | 384 | captured, CRC valid |
| `82` | `0F` | 384 | captured, CRC valid |
| `85` | `00` | 15 | captured, CRC valid |
| `83` | `00` | 400 | captured, CRC valid |
| `83` | `01` | 400 | captured, CRC valid |
| `83` | `02` | 400 | captured, CRC valid |
| `83` | `03` | 400 | captured, CRC valid |
| `83` | `04` | 400 | captured, CRC valid |
| `83` | `05` | 400 | captured, CRC valid |
| `83` | `06` | 400 | captured, CRC valid |
| `83` | `07` | 400 | captured, CRC valid |
| `84` | `00` | 102 | captured, CRC valid |
| `80` | `00` | 9 | captured, CRC valid |

## Local extracted files and emulator button

- [Registration manifest](../fitmeter-rl78-lab/assets/little-mac/registration.json)
- [Eight captured Mii frames](../fitmeter-rl78-lab/assets/little-mac/mii-frames.png)
- Binary banks are in the same `assets/little-mac` directory as the manifest.
- The PC emulator has a **Register Little Mac** button. It replays these writes
  through the original firmware using the C protocol core, verifies the captured
  Mii banks and native EEPROM records, then synchronizes the virtual clock to
  current New York time. The recorded clock bytes remain in the manifest.
- A snapshot is saved before committing. The physical 3DS/Fit Meter is not used
  by this operation. The profile/button label is Little Mac; captured Mii
  metadata and pairing IDs are preserved as received, not renamed or fabricated.

The firmware's native registration finalization changes the final identity
flag from the captured outgoing FF to 00. Independent identity readback confirms
that result, matching the later registered-meter recording. These identifiers
are pairing data; no secret-key negotiation was found on this traced sync path.

## Handshake implications

The meter recordings explicitly contain the initial F3 after the advertisement.
The GamePad sends the same five-byte acceptance frame shape as our bridge.
Data uses fixed XOR AA obfuscation, while framing/control and CRC are directly
readable. GamePad reply credits include six/seven bytes of frame overhead; the
bridge's old payload-only credit calculation was corrected in installed 1.31.
The initial 3DS/Fit Meter handshake is still physically unverified.

Offline loss tests now distinguish a lost acceptance from a missed initial F3.
A bounded read-only identity probe recovers the latter in byte-level firmware
replay and fails the former. An F5 retransmit immediately after initial F3 is
rejected by this firmware, so it is not used as a blind recovery. A separate
1.32 probe candidate is built but was not installed while the user recorded.
The emulator still does not reproduce calibrated optical/SVC timing.
