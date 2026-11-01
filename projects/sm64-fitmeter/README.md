# Super Mario 64 Fit Meter

A compiled Linux SM64CoopDX build connected to the original Wii Fit U Fit Meter
firmware emulator. Search the application menu for **Super Mario 64 Fit Meter**.
The launcher starts both processes and enters a local game directly. Close the
game normally to save and stop the companion. No physical device is modified.

## Implemented

- Game-extracted `meter.jmdl` from Wii Fit U `content/ui/models_data.jarc`,
  attached to Mario's right hip, doubled from the previous version (3.2× the first version) for visibility at 240p. The two vertex buffers, submesh selections, and
  primary material texture slots are decoded explicitly. The original game's
  reflective material shaders are approximated with textured vertex shading.
- Original ROM LCD output, 96×64 with four shades, appears as a 48×32 corner display
  and on the model. Both use the same pixels. Sleep mode defaults to On and follows the native idle timeout; a sleeping
  display is blank gray. Switch Sleep mode Off to keep readings and portraits
  visible. The HUD retains complete frames across intermediate active redraws.
  Click the corner display or press controller **L** to toggle meter controls.
  While focused, D-pad **Left / Down / Right** operate its left / middle / right
  buttons; Keyboard arrows and F6/F7/F8 do the same. Hold Down or F7 to wake it.
  Mario controls are suppressed while focused; R still changes the camera. Click the display or press L again to return to Mario.
- **R** cycles Lakitu → Mario → Fit Meter → Lakitu. The new side camera follows
  the animated hip and keeps the meter upright. Mario bends his right elbow and
  rests an open hand above the meter in this view; normal animations resume on exit.
- Firmware PWM beeps are mixed at Mario's hip with distance attenuation and stereo
  panning. The native stop event silences the tone; startup tones are discarded.
- The Wii U logo has an opaque casing-color undercoat, baked before texture export,
  so transparent RGB cannot produce a black rectangular background.
- Eight front-facing Mario portraits replace only the Mii image banks in the
  existing virtual save. Mesh and eye textures come from the personal US SM64 ROM;
  custom mouth/happy-eyelid poses and a legible M badge complete the expressions.
  Bank order follows the captured Little Mac portrait set: normal, half blink,
  happy closed eyes, happy closed + open mouth, normal + open mouth, wide happy
  mouth, flat closed eyes, flat closed + open mouth. Native firmware still selects
  and animates the banks. `assets/mario-portrait/` retains the PNGs, two-plane data,
  import manifest, provenance and reproducible renderer (`render_portraits.py`).
- Footfalls are counted from the original animation-contact function, once per
  game tick, for the local Mario. Distance, warps, sliding and swimming do not
  add steps. Airborne footstep calls are rejected. Counts persist across runs.
- Walking/running classification uses animation footfalls and Mario's speed
  threshold of 24 units/tick. Pauses and a stopped game produce resting activity.
  MET intensity is a model: tiptoe/light 1.8, walking 3.5, running 8.0, resting 1.0. These are not
  measured human energy expenditure or a claim of canonical Mario physiology.
- Height uses **100 SM64 units = 1 metre** plus a chosen course base elevation.
  Rainbow Ride starts at 1,500 m, Wing Mario Over the Rainbow at 2,000 m, and
  Bowser in the Sky (including its separate boss arena) at 2,500 m, measured at
  each map's Y=0. Other courses currently use a 0 m base. These are fictional
  world-building choices, not recovered official elevations. Climbing within any
  stage adds local Y/100 to its base; standard-atmosphere pressure uses the sum.
  Sensor limits still apply. Teleports can change pressure without adding steps.
  Logs contain both base and local elevation as well as their combined value.
  Course temperatures are ambient estimates at local Y=0; their lapse rate uses
  the local climb, so a sky stage's already-cold ambient is not cooled twice.
- Every original playable level/area has an explicit base temperature: see the
  [46-area Fahrenheit table](TEMPERATURES.md) and editable `temperature_profiles.json`.
  Snowy areas stay below freezing; values are chosen fictional settings.
  The Celsius artwork/numeric-preference mismatch in the starter save is repaired
  with a one-byte change and a pre-change backup.
- Course-specific fictional ambient temperatures: snowy courses are below zero,
  desert 40°C, lava course 45°C, volcano interior 80°C. Burning requests 120°C,
  which saturates the modeled BMP085-compatible sensor at 85°C. Air temperature
  around lava is distinct from the lava's surface temperature. The model also
  applies a lapse rate with elevation. Temperature estimates are not canonical
  Nintendo data or an exact simulation of volcanic heat transfer.
- Simulated pressure and temperature go through sensor registers, conversions,
  factory coefficients and the original firmware compensation code. Sensor range
  is 30,000..110,000 Pa and −40..85°C. Native pressure/altitude logic remains active.
- The native deferred-history dispatcher stores minute altitude/MET history and
  daily records. The bridge supplies the mean modeled METs of the preceding
  minute; original routines compress records and create native time metadata.
  Minute scheduling follows the clock's initial second, then 60-second cadence.
- Timestamped Mario telemetry and firmware storage/input logs are retained.

## Save files and Wii U synchronization boundary

Everything is separate from the existing PC/3DS emulator save:

`~/.local/share/sm64-fitmeter/`

- `mario-meter.eeprom.bin`: persistent 64 KiB native-format meter storage.
- `activity.json`: daily game step count and last telemetry.
- `lcd.bin`: complete atomic LCD snapshot consumed by the game.
- `logs/`: timestamped telemetry, native history writes and launch logs.
- `sm64/`: isolated game settings and save files, with a symlink to your ROM.

Export the last checkpoint with:

```sh
python3 launch.py --export
```

The firmware's real command 02 activity-history exchange was replayed against the
saved data using the existing 3DS protocol core. A running-intensity minute is
returned as the expected native code 70 (8.0 MET). This establishes readable
native history, not a completed physical Wii U sync.

The PC has no IR transmitter. A companion **3DS bridge 1.68** is built in
`3ds/fitmeterbridge-1.68.3dsx`. Its external-game profile uses a separate
`sdmc:/3ds/fitmeterbridge/mario-meter.eeprom.bin`, disables PTM step/history import,
and seeds Mario's daily total and last pressure/temperature environment.
The normal 3DS Activity Log profile remains separate. Profile selection is
session-local; restarting the application returns to the normal source.

After installing 1.68 and opening the updated computer bridge host, close Mario
and run `python3 transfer_3ds.py send`. The tool backs up an existing remote
Mario save, uploads the new one with CRC verification, reads all 64 KiB back,
and starts the 3DS emulator in game mode. Hold B on the 3DS to wake/connect it
and use the Wii U normally. No automatic IR test is started.

After Wii U registration/sync, run `python3 transfer_3ds.py receive` before
playing Mario again; this backs up the PC save and adopts registration/settings
written by the Wii U. `python3 transfer_3ds.py system` returns to the normal 3DS
PTM source. Transfers refuse to run while the Mario launcher holds its save lock.

**The 3DS build compiled and the protocol tests passed, but it has not been
installed in this session: the 3DS is disconnected. Physical handoff and Wii U
synchronization remain unverified.** The actual running PC emulator is not a
live IR relay; the handoff is a saved-data transfer between sessions.

## Build provenance and validation

Base: https://github.com/coop-deluxe/sm64coopdx,
commit `8cd6e5977d9f920d51ca71f2c61801d019ed79c6`, fetched from main on October 31,
2026. Its normal Lua/DynOS mod support remains available. Updater/Discord/CoopNet
SDKs are disabled in this custom build; local networking remains supported.

Your unmodified US ROM was verified against the project's accepted MD5
`20b854b239203baf6c961b850a4a51a2`. Firmware identity is checked by the existing
lab tools. Extracted game assets and ROM links are personal local inputs.

`rebuild.py` reapplies the small integration patch and compiles from the pinned
checkout. Development headers were downloaded/extracted into `work/sm64-deps`,
without changing installed system packages. The patched game and all adapter
sources are retained; GPL engine provenance remains in the existing RL78 lab.

Validation includes four integration tests, six board/UI regressions, and
the two existing pressure tests (both CPU adapters). Focus/hit testing and audio
gain/panning/saturation checks pass under address/undefined-behavior sanitizers.
A separate game session verified click-to-focus, D-pad middle-button input, L exit,
and one R press per camera change. All eight portraits passed original-ROM
readback; a byte-level save audit confirms only portrait bytes changed. Physical
controller hardware was not exercised. Native tests cover 123 exact
steps, an 8-MET minute, LCD output, and compensated pressure at −10°C, 40°C and
85°C. The game was launched on a separate X display; actual keyboard movement
produced footfalls in telemetry and saved counts. No physical IR was transmitted.

## Portable Mario package

The model is already compiled into the executable. The Mario AppImage bundles a
generic starter meter EEPROM, including display resources and Mario portraits,
and does not require an extracted Wii Fit U game. It still asks for the documented
Fit Meter firmware and the original US SM64 ROM. Existing saves are retained.

**Casing color:** Pause → Options → Fit Meter → Casing color → White / Black.
The change applies immediately and persists in `appearance.txt` beside the meter save.

## Save files, transfers and 3DS ROM

See [SAVES.md](SAVES.md) for the PC and SD-card paths, Send/Retrieve buttons,
backup behavior, and the exact `Fit Meter (World).bin` firmware placement.

**Sleep mode:** On / Off, default **On**. **Update timing:** Accurate / Fast,
default **Accurate**. Both apply live; [timing and graph details](ALWAYS_ON.md).
The saved portrait is checked at every Mario launch and restored to Mario’s
expression frames if Wii U synchronization replaced its artwork.

Altitude save format and the Fast timing baseline fix are documented in [ALTITUDE_HISTORY.md](ALTITUDE_HISTORY.md).

Native activity-tag/MET persistence, intensity estimates and distance behavior: [ACTIVITY_HISTORY.md](ACTIVITY_HISTORY.md).

### Manual 3DS transfers in the game

Open **Pause → Options → Fit Meter → 3DS save transfer**. Keep Fit Meter Bridge
running on the 3DS. Choose **Send PC meter save to 3DS** or **Receive 3DS meter
save on PC**. Each action replaces the destination copy and keeps a backup. The
menu reports completion or the connection error. No save transfers run on startup,
shutdown, opening the menu, or reconnecting the 3DS.

The companion checkpoints and stops the local firmware before moving the save,
then restarts it from the committed EEPROM. Receiving loads the received native
step total directly, even when it is lower than the previous PC total. Steps,
calories, activity/elevation records and registration travel together in the save;
this does not import the separate normal 3DS Activity Log save.

Mario portraits are refreshed at startup and after a manual receive. The firmware
has two portrait sets: records 00–07 and 7F–86. Command 83 writes the inactive set;
record D5 at FC53 selects the displayed set. The old implementation verified the
first set without activating it. The corrected path writes the inactive set with
native command 83, activates it with the original native record writer, and checks
that all unrelated save bytes are unchanged. Both bank directions are tested
against actual native LCD pixels, using the eight Mario PNG expressions as the
source of truth. Portrait activation does not replace the Mii identity metadata.

### Meter input timing

Click the display or press **L** to toggle meter controls. **D-pad Left / Down /
Right** operate the left / center / right buttons. L and R are not mapped to the
meter's side buttons. Keyboard arrows and F6/F7/F8 remain available.

The companion checks input at 60 Hz. Mario enables an explicit **digital button
adapter**; it seeds the mechanical-contact history so native routine 1203 accepts
a fresh controller edge on its next GPIO poll. It also clears F119's five-poll
(~234 ms) event suppression on a new edge. SDL input is already debounced, so
applying those physical-contact filters again caused delayed or ignored taps.

The native event dispatcher, UI, center hold/repeat timer F11A, RTC, pressure,
activity history and CPU speed remain unchanged. Digital mode is opt-in for
Mario; the stand-alone hardware model defaults to its original contact handling.
A 47 ms minimum edge dwell crosses one native GPIO poll. Very overloaded input
coalesces stale pending edges instead of building an ever-growing replay backlog.
Loss of focus clears queued input. A fractional tick remainder keeps the faster
host loop from changing firmware time.

Actual game tests with automated keyboard input captured all 24 edges of twelve
rapid presses and all twelve native menu changes. Before this change the last
edge lagged by 808 ms; after it, queue delay was zero and the native menu changed
5–46 ms after each received press in that run. These are local test measurements,
not a latency guarantee for every controller or computer. Native center-hold tests
still entered Connecting after the same hold timer, within one GPIO-poll interval.
