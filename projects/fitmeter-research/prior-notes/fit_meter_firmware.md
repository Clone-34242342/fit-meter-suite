# Fit Meter firmware — `Fit Meter (World).bin`

md5 `ad767d1e92eb368cc17c01361284cb36`, **65536 bytes (64 KB)**, used up to 0xF5AB, rest 0xFF.

## Format / architecture  [proven]
- **Raw flash image, no header/container.** It is a **Renesas RL78** code-flash dump:
  - 0x00–0x7F: 16-bit LE interrupt vectors (unused = 0xFFFF). Reset vector → **0x0446**. Other used vectors: 0x04→0x00D8, 0x10→0xEFC2, 0x14→0x0425, 0x16→0x0405, 0x38→0x00DB, 0x46→0x0384, 0x48→0x03F8.
  - 0xC0–0xC3: RL78 **option bytes** `6E 3B AA 04` (WDT/LVD/HOCO/OCD config; 0xC3=0x04 → on-chip debug *disabled*... 0x84 would enable).
  - 0xC4–0xCD: on-chip-debug security ID = all zero.
  - Code starts 0xCE/0xD8. 64 KB flash → likely an RL78/L1x (LCD-driver family) part. [part number = guess]
- No whole-image CRC/signature found; nothing to stop a reflash via the RL78 serial programming (TOOL0) pin except physical access.
- Disassemble with `rl78-elf-objdump -D -b binary -m rl78 --start-address=0xd8` (GNU binutils rl78 target) or Ghidra (RL78 processor module), base 0x0.

## IRC layer is in firmware  [proven]
- **CRC-8 table, polynomial 0x07** (init 0) at **0x2748** (256 bytes) — matches the IRC frame checksum (fitmetersync irc.md).
- Frame bytes (0xA5 magic, 0xF0–0xF5 IRCU types, 0x80–0x85 SAMU cmds) are not compared via immediate `CMP A,#imm` → dispatch is table/switch-based (look for jump tables near the IRC RX ISR at vector 0x46/0x48 targets, 0x0384/0x03F8 — likely UART RX/TX / IrDA).

## Strings (debug / factory)  [proven, full list: fit_meter_fw_strings.txt]
| Offset | String | Meaning |
|---|---|---|
| 0x3742 | `SAMU LINE ` | factory production-line mode banner |
| 0x374E | `TEST` | test-mode menu |
| 0x36BC… | `Sep 27 2012`, `Ver %s` | build date / version screen |
| 0x3822 | `RESULT:OK` / `RESULT:NG%1d` | self-test pass/fail with error code |
| 0x36CF | `ACC:X=%03X Y=%03X Z=%03X` | raw accelerometer |
| 0x3697 | `PRS:%ld` / `PA(%ld)` | barometer (pressure in Pa) → altitude |
| 0x369F | `TMP:-`/`TMP:+` `.%d)` | temperature sensor |
| 0x371E | `BAT:%04X` | battery ADC raw |
| 0x3727 | `CAL:%04X`, `TMPCAL:±` | stored calibration (pressure/temp) |
| 0x3730 | `LCD:%02X` | LCD segment/contrast test |
These are the **only** built-in text — everything else is uploaded via SAMU 0x82. A small built-in 6-px font lives ~0x2900–0x2A00 for these screens.

**Hidden debug menu:** a sensor-readout + LCD test + version screen exists in firmware. Entry is almost certainly a button combo at power-on/battery insert (unconfirmed — trace the code referencing 0x374E). Worth trying: hold both side buttons while inserting battery.

## Protocol for impersonating the Wii U (from fitmetersync + firmware CRC)
IrDA SIR 115200 8N1. Frame: `A5 | connID | flags/size(bit7=control, bit6=large) | [size_lo] | payload | CRC8(0x07) over all prior bytes`.
1. Meter (hold middle button) → `CreateConnection {01, target=03(WiiU), source=04(Meter), connID}`.
2. 3DS → control `{02}` Accept (using connID).
3. Meter (secondary) → IRCU `F3` AckFinal.
4. 3DS (primary) → `F4 cmd argHi argLo`; cmd bit7=write. Reads: meter streams `F0`… `F1`, we `F2`/`F3`. Writes: we stream `F0`… `F1`.
5. Close `{0F}`.
SAMU cmds: read 00 Ident,01 Time,02 METs/min,03 Altitude/min,04 Activity/min,05 kcal/day,06 steps/day; write 80 Ident,81 Time,82 Localize(bank=arg),83 MiiIcon (400 B 2bpp, 40×40, paged),84 MiiInfo,85 Personal.

## What a 3DS can do first
1. **Read-only dump**: cmds 00–06 → full meter log (safe, nothing written). Do this first.
2. **Set time (81)** — low risk sanity write.
3. **Custom icon (83)** — 400 B bitmap.
4. **Fake/edited steps** — only by rewriting what the Wii U reads; no write cmd for step logs exists in the known table, so "fake steps" = a 3DS-side fake *meter* for the Wii U (reverse role, device type 04), not a write to the meter.
5. Unknown cmd probe: try read cmds 07–0x7F one by one; meter should NAK/close on unsupported ones — map any that answer (possible factory/EEPROM reads).
