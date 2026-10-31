# FitMeter3DS (scaffold)
3DS homebrew that plays the Wii U's role toward a Fit Meter over the 3DS's built-in IrDA. Protocol: ../../docs/fit_meter_firmware.md

Build (Linux Mint):
1. Install devkitPro pacman: https://devkitpro.org/wiki/Getting_Started → `sudo dkp-pacman -S 3ds-dev`
2. `export DEVKITPRO=/opt/devkitpro DEVKITARM=$DEVKITPRO/devkitARM`
3. Replace this Makefile with `/opt/devkitpro/examples/3ds/templates/application/Makefile` (keep APP_* vars), then `make` → `fitmeter3ds.3dsx`
4. Copy to `sd:/3ds/`, run from Homebrew Launcher (needs CFW/Luma).

Status: receives the meter's CreateConnection and replies Accept. TODO: IRCU loop (F0–F5), read cmds 00–06 dump to SD, then 81/83 writes, then probe 07–7F.
Note: ir:USER (used by fitmetersync's 3DS build) is the alternative to raw ir:U; check fitmetersync source for a known-working baud setting.
