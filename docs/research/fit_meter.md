Current 3DS port: [emulator notes](fit_meter_3ds_emulator.md). [Region and units investigation](fit_meter_region.md).

**Captured registration update (October 30):** [Full Wii U → meter data inventory, personal Mii extraction, reset/registration captures, and the Register Little Mac emulator profile](fit_meter_recorded_registration.md). Includes per-bank sizes/provenance and explicit missing-capture game-file fallbacks. The initial meter F3 is now recorded; the 3DS physical handshake is still unresolved.

**Game asset/pacing update:** Virtual pairing now sends genuine English text, graphics, sound and the game's sample Mii. Native readback and LCD output verify them. Fixed ACKed-but-corrupt 255-byte writes to 509-byte blocks, added native preference loading, and fixed multiplying UI timers. The [current lab documentation](../fitmeter-rl78-lab/README.md#genuine-wii-fit-u-setup-assets-and-shared-protocol-correction) describes limits and explicit 3DS controls.

**Interactive emulator update:** The [live window](../fitmeter-rl78-lab/README.md#interactive-meter-window-october-30) now defaults to normal UI tasks, supports native center-hold wake, and offers verified virtual pairing/reset/snapshots. F1/F2 debug modes require an explicit selection. Fake pairing registers identity only; Mii/text assets and full hardware timing remain incomplete.

**LCD/audio emulator update:** The live RL78 window now renders original firmware LCD pixels and supports approximate PWM sound playback. Sensor values and audio timing remain unvalidated; see [emulator instructions](../fitmeter-rl78-lab/README.md#live-lcd-and-sound-window-october-30). No physical test is running.

# Wii Fit U Fit Meter (フィットメーター) — how it talks to the GamePad, and custom icons

**October 30 RL78 execution update:** The [execution lab](../fitmeter-rl78-lab/README.md) now reproduces unseeded role-3 live-sensor entry using the actual 3DS protocol core. Firmware instructions set all debug prerequisites from the exchange. The earlier rejection finding applies to role 2 only. Physical hardware still fails before F3; see the [current findings](../fitmeter-rl78-lab/DEBUG_ENTRY.md) and [execution audit](../fitmeter-ir-bridge/diagnostics/RL78_EXECUTION_AUDIT.md). Persistent virtual registration and conditional erase tests also run locally; no physical wipe was performed.

Internal codename in the game: **SAMU** (`jet::SAMUSeq`, `SAMUProcess`, `SAMUMiiIcon`, `content/samu/`).
Legend: **[proven]** in the original text includes both local evidence and cited reverse-engineering notes; **[guess]** means inference. For the verified firmware findings and corrections, use [the firmware analysis](fit_meter_firmware.md).

Updated October 29, 2026: a separate research pass recovered a role-gated factory diagnostic path, confirmed six-byte time data in this game, and created experimental New Nintendo 3DS XL source. See [the full findings](../fitmeter-research/FINDINGS.md) and [new app instructions](../fitmeter-research/3ds/README.md). The older scaffold is superseded. Hardware communication remains untested.

## 1. Sync, in plain terms
- You hold the Fit Meter's IR window to the **GamePad's IR window** (top edge). The GamePad's IR port is an **IrDA** transceiver, not a TV-remote style 38 kHz IR. [proven — iFixit teardown found a TFBS4650-like IrDA transceiver in the meter; ELF imports `CCRCDCPerIrdaControl` (the GamePad IrDA API)]
- Link: **IrDA-SIR @ 115200 baud** → **IRC** (framing, connection id, 8-bit CRC) → **IRCU** (segmenting + ACKs) → **SAMU** (app commands). [proven — fitmetersync docs]
- It's **two-way**: the console reads meter data, then writes settings / graphics / Mii icon back.

### SAMU commands (from fitmetersync `docs/samu.md`)
| Dir | Cmd | What |
|---|---|---|
| read | 00–06 | Ident, Time, METs/min, Altitude/min, Activity tag/min, kcal/day, steps/day |
| write | 80 | SetIdentData (user id, meter id, flags) |
| write | 81 | SetTimeData |
| write | 82 | SetLocalizeData — **every UI graphic and sound on the meter** (bank number = arg) |
| write | 83 | **SetMiiIconData** — the face icon |
| write | 84 | SetMiiInfoData (references FFLStoreData = Mii data) |
| write | 85 | SetPersonalData (metabolism, kcal goal, units, clock) |

So the meter's firmware stores almost **no built-in art**: menus, text ("Connecting...", "Registered."), digits and jingles are all uploaded by the game from `content/samu/<region>/localize/samu_init_dat.jarc` (or `dog_localize/` for dog profiles). [proven — upstream docs + file list in our dump]

## 2. How the Mii becomes the tiny LCD icon (our ELF)
Symbols in `Step_v81.elf` [proven names, behavior = guess from names]:
- `SAMUMiiIcon::Initialize(FFLiCharInfo*)`, `CreateIcon(FFLExpression, ...)`, `Render`, `SetupCamera` — the game **renders the 3D Mii with FFL** off-screen.
- `SetLCDOptimizedCharInfo`, `LoadLCDOptimizeMacros` / `RunLCDOptimizeMacros` / `GetLCDOptimizePartsNameString` — tweaks Mii parts so they read well at low res.
- `SetTwoToneColorizeThreshold`, `GetSkinColorTypeThreshold`, `RPSysMiiIcon::BinarizationAlpha` — thresholds the render down to a few grey levels.
- `jet::SAMUSeq::CreateSAMULCDTexture(FFLiCharInfo*, ...)` → `__AddMiiIconData` → sent as cmd 0x83. Resent only when the Mii hash changes (fitmetersync).

**So the payload is NOT Mii data the meter interprets — it is a pre-rendered bitmap.** The meter just shows pixels.

### Icon format — decoded from the dog icons [proven for dogs]
Dogs have no Mii, so their icons ship pre-made: `content/samu/dog_icon/mii_dog_0..43.jarc` (44 files).
- `.jarc` = `jCMP` header (0x14 bytes, decompressed size at 0x10) + **zlib** → `jARC` archive.
- Each holds 4 files `mii_dog_N_0..3.dat`, **400 bytes each** (likely 4 expressions/frames — [guess]).
- 400 bytes = **40×40 px, 2 bpp**: 5 pages of 8 rows; each column in a page = 2 bytes (plane0, plane1), bit `y%8` = row. Decoding `mii_dog_0_0.dat` that way gives a clean dog face (verified).

## 3. Can you put a custom sprite on it?
**Likely** — the ordinary icon path sends image data. Exact accepted lengths, banks and any validation still require tracing and hardware confirmation.

Paths, easiest first:
1. **Swap a dog icon (no code, recommended first try).** Make a 40×40 4-level image, encode to the format above, rebuild `jARC` + zlib + `jCMP`, replace e.g. `mii_dog_0.jarc` via Cemu/SDCafiine content replacement on real hardware (Cemu has no real GamePad IR, so the actual sync needs a real Wii U). Make a dog profile using that breed, sync. [guess that it works; format proven]
2. **Patch the Mii path** — hook `CreateSAMULCDTexture` / the cmd 0x83 buffer in a Wii U plugin (Aroma) and overwrite with your bitmap. More work, works for human profiles.
3. **Talk to the meter yourself** — fitmetersync (Rust) documents IRC/IRCU/SAMU and includes an incomplete implementation aimed at 3DS/USB-serial-IrDA communication @115200 (a TFBS4650 + MCP2120-style encoder, or an ESP32/Arduino UART with IrDA encoding). Its README labels it a nonfunctional prototype and its sender remains unfinished. The new experimental C source in `../fitmeter-research/3ds/` implements selected write exchanges, including cmd 0x83, but has not been cross-built or tested on hardware. Pairing/identity requirements beyond connection acceptance remain unverified; a sniffed real sync (their `testing/` dumps) helps.
   Also lets you replace **all** UI graphics/sounds via cmd 0x82.

Risks / unknowns: exact 0x83 framing (bank arg, whether 4 frames sent together) not documented upstream; meter is paired to a user id — write and recovery behavior has not been established. The firmware has storage-related diagnostic operations, so avoid treating unknown commands as harmless reads. Meter MCU: RL78 instruction decoding is coherent, but the exact part and LCD controller remain unidentified. LCD is monochrome w/ grey levels [guess from 2bpp].

## Sources
- fitmetersync (protocol RE from Wii Fit U Quick Check symbols): https://github.com/HenkKalkwater/fitmetersync — `docs/overview.md`, `irc.md`, `ircu.md`, `samu.md`
- Reddit r/WiiUHacks RE thread: https://www.reddit.com/r/WiiUHacks/comments/auyj45/wii_fit_meter_reverse_engineering/
- iFixit (IrDA, TFBS4650-like part): https://www.ifixit.com/Answers/View/205720/Fit+Meter+IR+emitter+freq
- wut nsysccr IrDA API: https://wut.devkitpro.org/group__nsysccr__cdc__irda.html
- Note: GBATEK "Activity Meter" (DS) is a different device — similar idea, not the same protocol.

## October 30 payload correction from both executables

Wii U ThreadMain XORs application data bytes with AA before sending (02019434) and after receiving (02019A00). Fit Meter helper 6C1E performs the matching operation on bytes after IRCU F0/F1; BE2E/BE8F occur after receive CRC validation, and C6D3/C70D occur before transmit CRC generation. The framing, command request and ACK bytes are not masked. The mask is fixed; this is not a save-specific secret. Diagnostic FF payload F2 must be carried as wire byte 58. Bridge version 1.15 fixes data read/write handling. No diagnostic payload was transmitted in prior attempts because they failed before the required handshake.

The game API Send with a null pointer substitutes one semantic zero byte, which becomes AA on the wire. Its standalone F0/F2 application commands must not be confused with the FF diagnostic subcommands. Focused decompilation now covers 234 game functions; see `../fitmeter-ir-bridge/diagnostics/game/README.md`. Automated RL78 candidates are separately labeled, with known incorrect branches documented. The checked fragments and original assembly remain the basis for conclusions.
