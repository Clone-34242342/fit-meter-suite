# Fit Meter Suite

A research toolkit for the Wii Fit U Fit Meter: Nintendo 3DS IR bridge and
firmware emulator, Linux debugger/music companion, and a Super Mario 64 PC mod.
This is an experimental release, not a finished hardware replacement.

> **SECURITY: The 3DS wireless control/updater is unauthenticated and unencrypted.**
> It trusts its configured computer, which can replace the running homebrew app
> and issue supported device/save operations. CRC32 checks corruption, not trust.
> A malicious/impersonated host or connection attacker can supply replacement code.
> The local computer API is also accessible to other local processes. Use only a
> trusted LAN; do not expose the bridge to the internet. This behavior is retained
> deliberately for development. **No security retrofit is included.**
> See [the complete notice](SECURITY.md).

## Downloads and start menu

Download the packages from [GitHub Releases](https://github.com/Clone-34242342/fit-meter-suite/releases).

The release has three **Linux x86_64 AppImages**:

- **FitMeter-Emulator**: original RL78 firmware, LCD, buttons, sound, debugger and
  controls for the 3DS bridge.
- **FitMeter-3DS-Music**: random FLAC-to-temporary-OGG streaming to the 3DS. Tracks
  are supplied by the user; a timestamped playlist log stays in the music folder.
- **SM64-FitMeter**: compiled SM64CoopDX mod with the meter on Mario's hip.

Make an AppImage executable and run it. Run `python3 packaging/install_desktop.py
/path/to/downloads` to install the KDE application-menu entries. These builds
bundle Python, Qt, multimedia tools and libraries; they were built/tested on
Linux Mint 22 / Ubuntu 24.04-family systems (glibc 2.39 or newer), not every Linux
distribution. FUSE2 is needed for normal AppImage mounting; alternatively set
`APPIMAGE_EXTRACT_AND_RUN=1`. They unpack their shared writable runtime into the
user cache so detached music services continue after the window closes.

**Nintendo 3DS does not run AppImages.** The console download is a separate SD
package with the main bridge/emulator `.3dsx` and legacy research `.3dsx`, plus
SMDH metadata. Copy it to the SD card. Set the computer's LAN address in
`3ds/fitmeterbridge/host.txt`; the included value is an example. On the bridge,
X toggles the meter emulator; Y/B/A are left/middle/right. Outside emulation, L captures a read-only physical-meter sync to SD. Place your own firmware at `sdmc:/3ds/fitmeterbridge/Fit Meter (World).bin`.
The main bridge source/build is version 1.74 (read-only physical sync dumps/imports, native EEPROM restore and manual-only system step imports). The older research program is retained for reference.

## Required local files

No Nintendo firmware ROM, SM64 ROM, full Wii U game, soundtrack, personal Mii
capture, personal activity save or recorded device traffic is included. A generic
starter meter image with placeholder registration and Mario portraits is bundled.

On first use, the Linux launcher asks for your own:

- Documented 64 KiB **Fit Meter (World).bin** (SHA-256 is checked).
- Extracted Wii Fit U folder containing `content/samu` only for standalone lab
  operations that extract game resources. **The Mario app does not require it.**
- Original US SM64 ROM in z64 byte order for the Mario mod (MD5 checked).
- A FLAC directory for music, if using the music companion.

Selections stay in `~/.config/fitmeter-suite/config.json`. Environment variables
`FITMETER_FIRMWARE`, `FITMETER_GAME`, `SM64_ROM`, and `FITMETER_MUSIC_LIBRARY`
can override those paths. Music conversion uses temporary files, not a persistent
converted-song collection. The mod includes its game-derived meter mesh and a
Mario portrait set; these are separate from the required ROM inputs. No claim of
Nintendo endorsement or ownership of Nintendo assets is made.

## Current implementation and limits

- The original firmware instructions run using the GNU RL78 engine; peripheral
  models and scheduler shortcuts are documented. This is not a cycle-perfect board.
- Physical Wii U registration with the standalone 3DS meter emulator succeeded
  in earlier testing. Perfect physical-**meter** pairing from a fake Wii U on the
  3DS is still unverified. Physical factory-debug entry is also unverified.
- Mario footfalls feed persistent steps. Minute intensity/altitude history has
  passed native firmware readback. Temperature and pressure go through sensor
  compensation. Sky courses have chosen base elevations plus local climbing.
- Mario activity intensity is still approximate: tiptoeing uses an estimated
  1.8 MET light-activity input, walking 3.5 MET and running 8.0 MET. Jumps,
  swimming and flying have no validated dedicated exertion model. No one-step-per-jump rule was invented.
- The new jump-motion replay tests synthetic raw inputs through the native
  detector. They establish sensitivity, not physical jump accuracy.
- Mario portraits are written via emulated Wii U portrait commands into a staged
  virtual EEPROM, verified through native readback, then committed. They are not
  a per-frame RAM patch, and Mario's ordinary game save is separate.
- **R** cycles the meter camera; **L** or a corner-display click focuses its
  controls. D-pad Left/Down/Right maps to left/middle/right while focused.
- The PC/3DS Mario save handoff exists but its full physical Wii U sync remains
  unverified. Mario launches offline using its local save. Use the manual transfer buttons
  to retrieve Wii U changes or send new Mario activity; each transfer backs up
  the copy it replaces.

## Source and documentation

| Directory | Contents |
|---|---|
| `projects/fitmeter-ir-bridge` | Main 3DS app, desktop bridge/music, transport tests |
| `projects/fitmeter-rl78-lab` | Linux emulator, native CPU/peripheral models, offline tests |
| `projects/fitmeter-research` | Earlier 3DS research app and inspection tools |
| `projects/sm64-fitmeter` | Mario adapter, engine patch, asset exporter, tests |
| `docs/research` | Consolidated firmware, diagnostics, protocol and sensor notes |
| `packaging` | AppImage builder, path-selection launcher and KDE installer |

Start with [documentation index](docs/README.md) and [build instructions](docs/BUILD.md).

The November 1 source update includes manual PC/3DS save transfers, dual-bank
Mario portrait refresh, native calorie cold-start restore, read-only physical
meter capture/import tools, and the history-marker fix that lets the original
Wii U parser reach older Mario recording sessions. See the project notes for
which checks are offline and which physical behaviors remain unverified.

The PC emulator also has an **offline PC Classic Ball prototype** with Gallery 2 reference
graphics/paths/timing, gray ghost positions, movement beeps, one/two/three-ball
selection, RTC display, and boot/game-over menus; see [rules and controls](projects/fitmeter-rl78-lab/BALL.md).
It is original host-side game code, not a Nintendo ROM emulator or RL78 payload.

The PC emulator also has an **offline debugger-loaded Hello World** button.
It executes original custom RL78 instructions in virtual RAM and drives the
native LCD routines. **No IR Hello World sender or physical custom-code
execution is implemented.** See [the saved investigation notes](docs/code-loading/README.md).

Older documents retain the investigation history and can describe superseded
states; this README and the status banner on each project describe this release.
Personal binary profiles referenced by historical notes are not distributed.

## Provenance and licenses

The original RL78 GNU engine is GPL-3.0-or-later; its sources and COPYING are
retained. Integration adapters marked GPL retain that license. Third-party
components retain their own terms and notices; this repository does not relicense
Nintendo assets or every upstream component. The Mario build pins SM64CoopDX
commit `8cd6e5977d9f920d51ca71f2c61801d019ed79c6` from
https://github.com/coop-deluxe/sm64coopdx. Bundled system-component notices are in
the AppImage runtime's `share/licenses`. Packaging provenance and dependencies
are listed in `docs/package-manifest.json`.

## Temperature and display update (alpha.3)

Alpha.3 made Mario’s meter stay awake; the next update makes this a runtime
Sleep mode setting, default On. Every original playable area
has an explicit [base temperature in Fahrenheit](projects/sm64-fitmeter/TEMPERATURES.md).
The starter’s Fahrenheit-numbers/Celsius-label mismatch is repaired with a
backup; a wrong file selection at first launch can be corrected immediately.
See the [original firmware unit-conversion investigation](projects/fitmeter-rl78-lab/UNIT_CONVERSIONS.md):
Fahrenheit arithmetic is accurate within 0.08°F, while the LCD's feet conversion
uses a coarse factor of three (8.56% low in magnitude). No ROM patch was made.

## Save files and 3DS firmware placement

PC Mario meter save: `~/.local/share/sm64-fitmeter/mario-meter.eeprom.bin`.
3DS Mario meter save: `/3ds/fitmeterbridge/mario-meter.eeprom.bin` on the SD card.
Put your own **64 KiB Fit Meter firmware** at
`/3ds/fitmeterbridge/Fit Meter (World).bin` — that exact filename, not the Mario ROM.
The ordinary 3DS Activity Log profile stays in the separate
`/3ds/fitmeterbridge/emulated-meter.eeprom.bin` file.

The PC emulator provides **Send Mario save to 3DS**, **Retrieve Mario save from 3DS**,
and **Use 3DS Activity Log profile** buttons.
See the [full location, backup, ROM and transfer guide](projects/sm64-fitmeter/SAVES.md).

The current source also adds live Sleep mode and Update timing options,
launch-time Mario portrait restoration, and PC save-transfer controls.
See [meter settings](projects/sm64-fitmeter/ALWAYS_ON.md).

### Follow the latest local Mario build

For local development, install the menu entry with:

```sh
python3 packaging/install_desktop.py --follow-builds release
```

The Mario entry keeps its stable name and Applications path. That path is a
symlink to the current build output. Future successful `build_appimages.py`
builds update it automatically, including builds from another checkout. Images
are built and self-tested under a temporary name before atomic publication, so
an unfinished or failed build does not replace the last usable launcher. Normal
installation without `--follow-builds` keeps independent AppImage copies.
