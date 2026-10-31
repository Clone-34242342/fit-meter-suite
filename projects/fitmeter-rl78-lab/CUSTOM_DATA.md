# Virtual meter imports, clock and portrait frames

Use **Import custom data…** in the emulator. It changes this virtual meter only;
no 3DS or real Fit Meter receives an import. A pre-operation snapshot preserves
the virtual EEPROM, clock and profile. **Save snapshot** / **Restore latest
snapshot** also include those sidecars. Factory reset clears imported step totals.

Accepted inputs:

- A 40 × 40 PNG: converts to the native four shades and installs the same portrait
  in all eight slots. Transparency is composited onto the light LCD background.
  With one image, expressions remain static.
- A 400-byte raw portrait: same eight-slot installation, without conversion.
- A 65,536-byte EEPROM image: replaces virtual EEPROM. It must match this firmware's
  storage layout. This cannot recover battery-backed clock RAM from an EEPROM dump.
- A JSON profile using `fitmeter-custom-v1`, as below. File paths resolve relative
  to the JSON file. Only the supplied fields change.

```json
{
  "format": "fitmeter-custom-v1",
  "mii_frames": [
    "frame0.png", "frame1.png", "frame2.png", "frame3.png",
    "frame4.png", "frame5.png", "frame6.png", "frame7.png"
  ],
  "steps": 12345,
  "clock": "2026-10-30T15:42:17"
}
```

Every field except `format` is optional. `mii_frames` accepts one or eight paths;
files may be PNGs or 400-byte raw portraits. `steps` is a simulated unsigned total
from 0 through 65,529, supplied to the original step-screen renderer. It does
not initialize native activity history or write a real meter's steps. Use the
separate Motion input selector to drive the native detector with synthetic
accelerometer samples; see STEP_COUNTER.md. `clock` is local time, with no timezone suffix, in years 2000–2099.

Editable PNG templates and an example profile are in `assets/custom-template/`.
These are exact conversions of the game's numbered debug portraits. All eight
have the same facial expression; only the corner numbers differ. They are useful
for checking slot selection, but do not contain genuine blinking or talking art.
The supplied profile imports 12,345 **synthetic** steps only when selected.

Portraits go through original command 83 and are checked with fresh native record
reads, including the firmware's bank permutation `[0,1,6,7,4,5,2,3]`. All eight
original portrait selections reach native LCD writes. The synthetic pose selector
exposes idle (0/1), walking (2/3), running (4/5) and goal (6/7) pairs. This sets
explicit lab inputs; it is not accelerometer emulation. The original renderer
chooses between each pair. Actual bounce/blink/mouth artwork must be in the images.

The missing native 7AF6 housekeeping call now advances animation phase F484.
Its 50 ms scheduling is provisional; physical IRQ timing remains uncalibrated.
No host-drawn animation overlays the firmware LCD.

**Sync clock with fake Wii U** sends command 81 in the game's six-byte format
`[flag,year-2000,month,day,hour,minute]`, then reads command 01 and verifies the full
six bytes. The game does not send seconds. `eeprom.rtc.json` preserves virtual
clock RAM across process changes and catches up for elapsed offline time. The
focused normal scheduler restores time through native 6A99 and advances minutes
with native 19EF. Its date rollover follows the firmware's preference-dependent
midnight/03:00 boundary. Full RTC/power behavior is not emulated.

**Check registration** is the renamed identity read, not a sync command.
**Show steps — native firmware screen** selects original mode 6 through 799E.
In this fixture, registration byte 00 makes native navigation cycle modes 8/9/10,
while FF permits modes 6/7. This debugger button exposes the existing step page
without altering identity flags. The exact product meaning of that menu restriction
still needs comparison with a real paired meter.

The current normal scheduler includes native startup 1AE4 and the detector path.
The native total now updates from simulated walking/running and persists between
restarts. See [STEP_COUNTER.md](STEP_COUNTER.md) for evidence and remaining limits.
