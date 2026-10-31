# Native step detector: current working path

The previous version could display a seeded count, but its normal scheduler never
acquired accelerometer samples or called the detector. The Walking/Running pose
selector changed Mii preview inputs only. It could not produce steps.

The updated normal window has a separate **Motion input (simulated)** selector:

- **Stationary** feeds a constant gravity vector and should add no steps.
- **Walking** feeds a repeating two-step-per-second synthetic waveform.
- **Running** feeds a repeating three-step-per-second synthetic waveform.

Selecting Walking/Running opens the original step display. Allow roughly four
seconds for the native confirmation/warm-up logic. The counter may initially stay
zero, then credit several confirmed steps together. Selecting Stationary stops
new motion; a final pending detection may settle afterward. Pause stops virtual
time and therefore sample generation. Motion resets to Stationary on restart.

The **CPU +1/+100/+1000** buttons execute instructions; they are not footstep
inputs. The register formerly labeled CPU steps is now labeled Instructions.

## What runs in the original firmware

Normal startup now executes **1AE4**, which calls A613 and initializes offsets,
scale factors, detector state, and UI defaults. Calling A613 alone left the three
scale factors at zero, so all scaled acceleration and filter outputs were zero.
The native defaults include offsets 511 and scale factors 32; these are firmware
defaults, not calibration measured from the user's physical meter.

Each modeled sensor sample executes **6D97**, including native SPI reads from the
modeled LIS3DH register file, then **A6D6**, including the original filter,
candidate rejection, multi-step confirmation and counter updates. Native 7AF6
still advances UI timers. The self-contained **0EED..0F03** tail of native 0EC9
runs as focused once-per-second housekeeping, including startup suppression and
activity calculations. This supplies the task fragment normally entered after a
native scheduler counter check; it is not a complete hardware interrupt schedule.
Explicit pose previews temporarily hold their fixture instead of recalculating it.

The sensor transaction exposed another missing peripheral behavior: **0E2A/0E3B**
request clock switching and poll status bit 7 of FFFA4. The harness now models
immediate completion by reflecting request bit 6 into bit 7. Oscillator switching
latency is not modeled. The ROM itself is unchanged.

`native_step_total` records include the actual ROM PC that wrote the counter.
The successful tests recorded writers inside **AD00..AE99**, not a host increment.
The first credited batch and subsequent increments come from that native code.

## Evidence and limits

`test_native_motion.py` checks complete 30-second runs:

| Input | Native total |
|---|---:|
| Stationary | 0 |
| Walking fixture | 60 |
| Running fixture | 90 |

It also verifies that a short isolated burst is rejected and the total stops
changing after motion settles. `results/native-motion-counts.json` records the
writer PCs and fixture results. GUI integration checks counting, file persistence
and restart. Original LCD output displays the detected total.

The 32 ms sample period, gravity scale, waveform amplitude and cadence are explicit
simulation fixtures. They exercise the original algorithm but do not establish
physical timing or validate the detector against recorded real accelerometer data.
There are no sends to the 3DS or real Fit Meter in these tests.

The latest total persists in `eeprom.profile.json`, alongside other virtual profile
fields, and is restored into the native counter on startup. Save/restore snapshots
include that file. This is host persistence of the virtual RAM counter, not a claim
that native EEPROM activity history has been initialized or that a Wii U can read
complete historical steps through command 06. That history/sync path remains work.

The native detector clamps this daily counter at 65,529. Custom profile imports
now validate that limit to avoid silently losing an oversized imported total as
soon as the detector runs. The low-level `--steps` fixture can still seed larger
values when deliberately investigating native overflow/clamping behavior.

## System step import, 1.64 (2026-10-30)

The 3DS bridge now imports its system daily steps as an absolute native total.
Original routine 4A0D commits the native daily history; original command 06
returns the imported count in the captured registered-profile fixture. Offline
restart/reapply checks cover 12,345, 65,529 and zero while preserving Mii banks.
This supersedes the earlier statement that this history path was unimplemented.
See ../fitmeter-ir-bridge/SYSTEM_STEPS.md for scope and pending hardware checks.
The lab also has an opt-in --commit-steps flag to commit a --steps value through
4A0D in normal-board mode; use a temporary EEPROM output, not a personal save.
