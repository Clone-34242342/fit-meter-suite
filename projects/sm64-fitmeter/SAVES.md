# Mario ↔ 3DS save handoff and ROM locations

## PC (Linux)

The default Mario meter save is:

```
~/.local/share/sm64-fitmeter/mario-meter.eeprom.bin
```

The same folder contains `activity.json` (Mario's daily steps and sensor state),
`sm64/` (Mario game progress/configuration), `appearance.txt` (White/Black), and
`meter-options.txt` (sleep and update timing). Save-transfer backups are under
`backups/`; portrait and unit-repair backups are under `snapshots/`. Transfer logs
are `logs/handoff.jsonl`. The save itself is exactly **65,536 bytes**.

If a custom Mario state folder was selected, `mario_state` in
`~/.config/fitmeter-suite/config.json` supplies that location. The PC emulator's
Mario-save owner label has a tooltip showing the resolved file path. Its ordinary
offline-lab meter is a separate EEPROM under `emulator_state`; it is not the Mario
save being transferred.

## 3DS SD card

Copy the bundle's `3ds/` folder to the **root of the SD card**. The resulting
paths, relative to the SD root, are:

```
/3ds/fitmeterbridge/fitmeterbridge.3dsx       Homebrew application
/3ds/fitmeterbridge/fitmeterbridge.smdh       Homebrew icon/metadata
/3ds/fitmeterbridge/host.txt                 PC LAN IP address, one line
/3ds/fitmeterbridge/Fit Meter (World).bin     User-supplied 64 KiB Fit Meter ROM
/3ds/fitmeterbridge/mario-meter.eeprom.bin    Separate Mario meter save
/3ds/fitmeterbridge/emulated-meter.eeprom.bin Normal 3DS Activity Log meter save
/3ds/fitmeterbridge/emulator.log             Native emulator/IR diagnostics
```

**Use the exact filename `Fit Meter (World).bin`.** This is the **64 KiB Fit Meter
firmware**, not an 8 MiB Super Mario 64 ROM and not a Wii Fit U executable. The
supported World firmware SHA-256 is
`8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6`.
It is not included in the public download. The PC Mario game uses its separately
selected US Mario 64 ROM; that ROM does not belong at this 3DS path.

## Buttons in the PC firmware emulator

Open **Fit Meter Firmware Emulator** from KDE and leave **Fit Meter Bridge**
running on the 3DS. Set the 3DS `host.txt` to the PC's LAN address.

- **Send Mario save to 3DS** stops/checkpoints 3DS emulation, selects its separate
  game profile, backs up an existing readable Mario save, uploads the PC save,
  and checks its size, CRC and complete byte-for-byte readback. It then starts
  the Mario-profile emulator. Version 1.69 can explicitly report a missing game
  file, so a first upload does not confuse an I/O error with an absent save.
- **Retrieve Mario save from 3DS** stops/checkpoints the session, downloads and
  verifies the Mario save, backs up the PC copy, and returns ownership to the PC.
  It preserves the Wii U's registration and data updates. Version 1.69 also
  reports the stopped Mario session's native RAM counter/date when available;
  a matching current-day value is restored to `activity.json`.
- **Use 3DS Activity Log profile** switches back to the normal system-step
  profile. It does not replace the Mario save with that profile or upload Mario
  data into the normal profile.

Close the Mario game before transferring. An active Wii U IR exchange and active
music playback must finish first. These checks occur before a transfer begins.
Do not run two independent writers against either save file.

Mario **always launches offline from its local save**. Starting the game never
contacts the 3DS, even after sending a save there. If the marker says the last
copy was sent to the 3DS, startup backs up the local EEPROM, activity metadata and
handoff marker, then continues local play. The remote copy stays on the 3DS.

Transfers are manual. Use **Retrieve Mario save from 3DS** when you want Wii U
registration/sync changes on the PC. Close Mario before choosing a transfer.
Receiving backs up the local copy; sending backs up the readable remote copy
before replacement. Continuing independently on both devices does not merge their
histories: choose the direction you want and retain the backups for comparison.
This handoff moves EEPROM and supported RAM-counter metadata; it does not transfer
a complete instantaneous CPU/RTC snapshot.

At **every Mario launch**, its eight portrait banks are checked. If a Wii U sync
installed different Mii artwork, the original command-83 import path restores
Mario's portrait/expression banks after making a backup. Only portrait records
change: registration identity, Mii identity metadata, activity and other save
bytes are preserved.

## Importing the 3DS system step count

Bridge 1.70 does not automatically import system steps. In the Activity Log profile,
press **R** or tap **Import 3DS steps** on the bottom screen to import once.
The Mario game-save profile rejects system imports, keeping Mario's count and
history separate. Importing is also blocked during an IR sync.

## Local Little Mac / saved-Mii registration

Personal registration captures are **not bundled publicly**. The PC app uses a
local `registration_profile` path in its private config, or
`FITMETER_REGISTRATION_PROFILE`. If that profile is absent, the registration
button lets you select a complete `registration.json` capture. The validated
capture already contains all 52 game resource banks and eight Mii portraits, so
this offline registration operation does not require an additional Wii Fit U
game dump. Virtual registration never sends IR to physical hardware.

The wireless controls and updater remain unauthenticated and unencrypted as
documented in the repository SECURITY.md. CRC/readback checks detect transfer
corruption; they do not authenticate a peer or update.

## Cold boot from the EEPROM (1.73)

Current-day steps, calories and history restore directly from the EEPROM; no
PC activity sidecar or automatic 3DS step import is required. The hardware clock
determines today, so an older day's total stays in history rather than becoming
today's steps. The optional SD file `/3ds/fitmeterbridge/source.txt` remembers
only the selected profile (`0` normal, `1` Mario). See the bridge's
[COLD_START_RESTORE.md](../fitmeter-ir-bridge/COLD_START_RESTORE.md).
