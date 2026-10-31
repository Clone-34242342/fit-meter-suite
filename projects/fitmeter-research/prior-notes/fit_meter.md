# Wii Fit U Fit Meter (フィットメーター) — how it talks to the GamePad, and custom icons

Internal codename in the game: **SAMU** (`jet::SAMUSeq`, `SAMUProcess`, `SAMUMiiIcon`, `content/samu/`).
Legend: **[proven]** = seen in our dump / ELF or in cited RE docs; **[guess]** = inference.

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
**Yes, very likely** — the meter receives raw pixels, no Mii validation is possible on its side.

Paths, easiest first:
1. **Swap a dog icon (no code, recommended first try).** Make a 40×40 4-level image, encode to the format above, rebuild `jARC` + zlib + `jCMP`, replace e.g. `mii_dog_0.jarc` via Cemu/SDCafiine content replacement on real hardware (Cemu has no real GamePad IR, so the actual sync needs a real Wii U). Make a dog profile using that breed, sync. [guess that it works; format proven]
2. **Patch the Mii path** — hook `CreateSAMULCDTexture` / the cmd 0x83 buffer in a Wii U plugin (Aroma) and overwrite with your bitmap. More work, works for human profiles.
3. **Talk to the meter yourself** — fitmetersync (Rust) already speaks IRC/IRCU/SAMU over a 3DS or a USB-serial-IrDA adapter @115200 (a TFBS4650 + MCP2120-style encoder, or an ESP32/Arduino UART with IrDA encoding). Add a cmd 0x83 sender. Need correct ident/user id so the meter accepts the session; a sniffed real sync (their `testing/` dumps) helps.
   Also lets you replace **all** UI graphics/sounds via cmd 0x82.

Risks / unknowns: exact 0x83 framing (bank arg, whether 4 frames sent together) not documented upstream; meter is paired to a user id — a bad write might need re-registering in Wii Fit U (no known brick reports, no auth seen beyond ids/CRC); flash wear is a non-issue for a few writes. Meter MCU / LCD controller part numbers: not found publicly. LCD is monochrome w/ grey levels [guess from 2bpp].

## Sources
- fitmetersync (protocol RE from Wii Fit U Quick Check symbols): https://github.com/HenkKalkwater/fitmetersync — `docs/overview.md`, `irc.md`, `ircu.md`, `samu.md`
- Reddit r/WiiUHacks RE thread: https://www.reddit.com/r/WiiUHacks/comments/auyj45/wii_fit_meter_reverse_engineering/
- iFixit (IrDA, TFBS4650-like part): https://www.ifixit.com/Answers/View/205720/Fit+Meter+IR+emitter+freq
- wut nsysccr IrDA API: https://wut.devkitpro.org/group__nsysccr__cdc__irda.html
- Note: GBATEK "Activity Meter" (DS) is a different device — similar idea, not the same protocol.
