# Jump-like motion replay: evidence and limits

The Mario mod was not changed or restarted for this investigation. In particular,
no automatic step was added for jumping, swimming or flying. The live game keeps
its existing grounded-footfall counter; this is not yet firmware-equivalent
jump classification.

## Original firmware path

Sensor acquisition at 6D97 reads the modeled LIS3DH register file. A6D6 executes
original filtering, candidate rejection and multi-step confirmation. Counter
writers in this probe were ADBE and AE41. There is no semantic Mario jump, car,
swim or flight flag at this sensor boundary. No claim is made that every related
firmware routine has been decoded.

The screenshot's ACC X/Y/Z fields are accelerometer measurements; PRS/TMP are
pressure/temperature. They are not step or jump classifications. NG4 concerns
factory pressure-test acceptance; NG2 concerns a calibration/check-word mismatch.
Neither establishes what jumping contributes to steps.

## New offline replay capability

`--accel-trace PATH.csv` supplies monotonically timed signed raw X/Y/Z register
values (columns ms,x_raw,y_raw,z_raw, first timestamp zero). Inputs are held until
the next timestamp, including after the last row. Comments beginning # are allowed.
Use a copy of the meter image. This path does not invoke the game's step/MET
overrides. `probe_jump_motion.py` creates synthetic sensitivity fixtures and
records original-ROM counter writes. The isolated binary built for this run is
in work/fitmeter-motion-replay-lab; the running game's emulator binary was not replaced.

The fixture assumes resting Z=8192 (existing harness gravity convention), a
120ms push, 400ms zero-specific-force flight and 64ms landing pulse. Timing and
amplitudes were NOT measured from a real Fit Meter and are not validated human
jump mechanics. Sample scheduling/calibration remain emulator assumptions.

| Synthetic input, 30 seconds | Native steps |
|---|---:|
| stationary | 0 |
| walking_positive_control | 59 |
| isolated_jump_like | 0 |
| repeated_jump_like | 31 |
| slow_jump_like | 0 |

An unchanged sinusoidal running fixture also produced 88 steps (nominal 90,
within the existing warm-up/phase tolerance). Malformed, duplicate-time,
nonzero-start and out-of-range traces are rejected (empty trace rejected by loader).

These results establish input sensitivity and native rejection/confirmation,
not real-world counts per jump. Rapid pulses can cause multiple candidates;
therefore neither “always zero” nor “one step per jump” is justified. The next
validation input is a measured hip-motion trace, ideally paired with before/after
physical Fit Meter counts. No physical jumping test was requested or performed.

## Transport, nonwalking activity and distance

Nintendo's manual warns that vehicles, shuffling and elevators/escalators can
produce inaccurate results; it does not promise exactly zero counts in a car.
A changing pressure reading can occur independently of steps. Swimming/flying
should not generate steps solely because Mario travels or gains altitude.
Nonwalking body motion can still contribute to activity intensity; that is
separate from counting footfalls. No new swimming/flying activity feature was added.

The exact Wii U conversion from steps/user data to walking challenge distance is
not established by this probe. The front-end statement about stride-based miles
was not independently verified here; do not claim matching Wii U miles yet.

Sources:
- https://csassets.nintendo.com/noaext/image/private/t_KA_PDF/manual-WiiU-Wii_Fit_U?_a=BATCtdAA0
- https://www.nintendo.co.jp/wiiu/interview/astj/vol1/index2.html
- DIAGNOSTIC_REFERENCE.md and STEP_COUNTER.md
- results/jump-motion-probe/report.json and raw JSONL/CSV fixtures
