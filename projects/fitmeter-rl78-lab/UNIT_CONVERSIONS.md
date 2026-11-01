# Original firmware temperature and altitude display conversions

Investigated 2026-10-31 using the supplied 64 KiB World firmware, SHA-256
`8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6`.
No ROM patch, physical IR command, or physical calibration write was performed.

## Fahrenheit: no fixed eight-degree conversion error

The normal temperature display enters at ROM `89B9`. It takes a signed Celsius
value in tenths, supplied through `F806` by `8C68`, and reads unit preference
record `9E` (EEPROM `7F68`, length one). Zero selects Fahrenheit; nonzero leaves
the Celsius value unchanged.

Instructions `89D2..89E3` multiply by nine, use signed integer division by five
at `05A2`, and add **320 tenths**, not 32 tenths or an extra eight degrees:

```
F_tenths = trunc_toward_zero(C_tenths * 9 / 5) + 320
```

The correct real-valued formula is `F = C * 1.8 + 32`. The original integer
conversion introduces at most **0.08°F** error for inputs on the Celsius-tenth
grid. Positive Celsius inputs round the Fahrenheit result slightly downward;
negative Celsius inputs round it slightly upward. This is not an eight-degree
bias. [NIST temperature reference](https://www.nist.gov/pml/owm/si-units-temperature).

| Celsius input | Original Fahrenheit output | Exact Fahrenheit |
|---:|---:|---:|
| −40.0 | −40.0 | −40.0 |
| −17.8 | 0.0 | −0.04 |
| −10.2 | 13.7 | 13.64 |
| −0.1 | 31.9 | 31.82 |
| 0.0 | 32.0 | 32.0 |
| 20.0 | 68.0 | 68.0 |
| 25.0 | 77.0 | 77.0 |
| 37.0 | 98.6 | 98.6 |
| 85.0 | 185.0 | 185.0 |

The diagnostic `TMP` field is a different engineering display, not this
preference-dependent normal UI.

An actual meter reading eight Fahrenheit degrees above a reference thermometer
is **not explained by this conversion**. Eight Fahrenheit degrees of temperature
difference corresponds to about 4.44 Celsius degrees. Sensor calibration,
placement, thermal settling, and enclosure/body heating require separate physical
measurements; this offline experiment does not establish which, if any, explains
a reported discrepancy. Upstream sensor compensation and any calibration must
not be mistaken for Celsius-to-Fahrenheit arithmetic.

## Mario starter save: confirmed unit-art mismatch

The original generic Mario starter paired **Celsius unit artwork** in record
`2A` (EEPROM `167C..16B7`) with Fahrenheit preference `9E=00`. The live game at
Cool, Cool Mountain area 1 supplied **−102 tenths C**, while its LCD visibly
showed **13.7°C**. The numeric result was Fahrenheit; the unit artwork was Celsius.
This was a starter-save setup error, not evidence of a Fahrenheit arithmetic bug.

The starter now uses `9E=01`. Before the Mario bridge starts, an existing virtual
save with the exact known Celsius artwork and `9E=00` is backed up, then only byte
`7F68` changes to `01`. Unknown/custom unit artwork is left untouched. Identity,
Mii frames, activity, and all other bytes remain unchanged. This does not alter
the physical meter or Wii U settings. No automatic change to its feet logic was
made: the purpose of this emulator is to expose the original ROM behavior.

## Feet: original LCD uses a coarse factor of three

The altitude-number renderer enters at **`8836`** and reads preference record
**`A0`** (EEPROM **`7F6A`**, length one). Zero selects a multiplication by **3**;
nonzero leaves the metric value unchanged. The instructions at `884F..885E`
sign-extend the integer input through `7B57`, put 3 in the multiplier, and call
**`04D2`, a multiplication helper**. It is not a divide-by-three operation.
The value is then limited to `−9999..9999` for the LCD.

Relative to exact metres-to-international-feet conversion, this is **8.56% low in
magnitude**, before integer/input precision and the display limit:

```
original feet = metres * 3
exact feet    = metres / 0.3048
original / exact = 3 * 0.3048 = 0.9144
```

The discrepancy scales with height; it is not a fixed number of feet.

| Metric input | Original feet | Exact feet | Original minus exact |
|---:|---:|---:|---:|
| 1 m | 3 | 3.28084 | −0.28084 |
| 100 m | 300 | 328.08399 | −28.08399 |
| 1000 m | 3000 | 3280.83990 | −280.83990 |

One international foot is exactly 0.3048 metres.
[NIST foot definition](https://www.nist.gov/pml/us-surveyfoot).
For a negative elevation, the original feet value is correspondingly closer to
zero than the exact conversion. Multiplying an unsaturated original feet number
by about **1.0936133** corrects this scale approximation only; it cannot correct
pressure/altitude errors, rounding, reference offsets, or a saturated display.
This finding concerns the meter's normal **LCD renderer**. It does not establish
that Wii Fit U's graphs, altitude challenges, distance/miles, or all firmware
history fields use the same factor.

## Reproduction and evidence limits

```
make -C outputs/fitmeter-rl78-lab
python3 outputs/fitmeter-rl78-lab/probe_unit_conversions.py --full
```

The new `temperature-display` and `altitude-display` scenarios enter the original
routines with explicit post-sensor inputs. Every probe uses a temporary, synthetic
64 KiB EEPROM containing the desired unit preference. The original record reader,
signed division/multiply routines, sign handling, number formatter, and LCD writes
execute. Peripheral multiplication/division registers use the existing emulator
model; the conversion decision and arithmetic instruction sequences are not
replaced. No user save or external device is used.

Results: **2,502 temperature executions** cover both preferences at every Celsius
tenth from −40 through +85°C. Formatter digit readback matches every converted
number. **24 altitude executions** cover both preferences, negative/positive
heights, zero, and display clipping. All returned normally with zero EEPROM
writes. See `results/unit-conversions.json` for machine-readable evidence.
The 8.56% finding is also directly visible in the original instruction sequence,
independent of the emulator's atmospheric model. These tests do not validate
real thermometer accuracy, real pressure calibration, or every possible firmware
revision.
