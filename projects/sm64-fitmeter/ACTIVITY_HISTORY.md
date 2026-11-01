# Mario activity, METs and distance persistence

The virtual meter uses the original firmware minute classifier (0FDB), MET writer
(45E2), altitude writer (43C8), and registered-meter activity-tag writer (4736).
They produce separate streams read by Wii U commands 02 (METs), 03 (altitude),
04 (activity tags), 05 (calories), and 06 (steps). A changing LCD or a nonzero
step total alone does not verify all these streams.

## Corrections

- Mario recording enables the native running-record flag F769; the harness enters
  normal tasks after the boot UI states which normally enable it. LCD sleep is
  independent of recording.
- The original native minute timing replaces the old host minute trigger. Samples
  are flushed after the native history task, preventing stale or duplicate data.
- The native classifier now receives actual Mario footfalls during that minute
  and the adapter's minute MET estimate before it selects the activity tag.
  Previously the MET writer override happened after activity classification.
  The same MET snapshot is used by the MET history writer.
- Slow tiptoe animations (92/CA) have a longer gap allowance between footfalls
  and use the explicit light-activity estimate. Airborne/swimming/flying flags
  stop recent walking from leaking into those activities. Movement/warps alone
  do not add steps; animation contacts remain the source of step counts.

## Original firmware classification evidence

A registered generic fixture is made through native command 80; no personal
registration or real save is used. Controlled rest, light, walking, running,
climbing and descending inputs are then executed for over eight virtual minutes.
Native event tags include 0, 2, 5, 7, 15 and 25 respectively. The firmware table
at 25EE stores flat intensity tags 0–9, ascending variants 10–19 and descending
variants 20–29. The firmware, rather than a direct EEPROM color patch, selects
these codes from METs, minute footfalls and barometric change.

The test reads all three history streams and daily steps/calories back through
fresh original-firmware protocol sessions. It compares saved tag samples with
the native classifier's output, checks MET encodings including rest/light/walk/run,
and checks the final step total. Registered mode matters: the original ROM does
not write the full tag stream while its registration state is zero. Tests must
not mistake an unregistered placeholder for a fully registered physical meter.

## What is modeled and what is verified

Mario has no human accelerometer trace or measured metabolic rate. The intensity
inputs remain explicit game estimates: rest 1.0 MET, tiptoe/light 1.8, walking 3.5,
running 8.0. The estimated minute mean and real animation contacts enter native
classification and serialization. These tests establish saved protocol data and
native classification, not physiological accuracy. Calories still run through
native firmware with simulated motion and profile inputs; no exact human-calorie
claim is made. Flying changes pressure without inventing walking contacts.

Distance is not a new EEPROM field to invent. Extracted Wii Fit U messages
001C3504 and 01AE9101 describe distance as step count times a stride estimate
based on profile height. The game computes that from the transferred steps and
registered profile. It is distinct from Mario's world-coordinate travel distance.
Existing gray/zero samples are not retrospectively replaced with guessed activity.

## Real-meter comparison and native energy correction (2026-10-31)

A complete user-initiated physical capture read all seven native records with no
trace loss. The raw capture, personal identity and activity history remain local;
they are not public test fixtures. Importing its protocol records into a separate
candidate EEPROM reproduced commands 00 and 02–06 byte-for-byte. A cold normal
boot restored the captured daily steps and calorie counter.

The Wii U graph does not interpret tags as just MET bands or direction. Its
`SetupNewestBarGraph` (Step_v81.elf, 0238C3F4) reads this exact tag/color-index
mapping at 1004CCEC (rows: flat, rising, falling; columns: intensity bin 0–9):

```
5 5 4 3 4 3 0 0 0 0
5 5 4 3 1 1 1 1 1 1
5 5 4 2 2 2 2 2 2 2
```

Indices are running, ascending, descending, walking, light activity, resting
(0–5). Thus tag 27 is drawn as descending; tag 12 is still light activity.
`activity_graph.py` applies that mapping to research exports. METs are retained
separately. This avoids incorrectly declaring high-MET downhill minutes missing
running records. `SaveTag` at 0233900C credits nonnegative altitude only for
**tags 14–19**; a pressure rise by itself is insufficient.

An actual Mario bug was found in the energy inputs. Saved METs used the game's
estimate but the original calorie accumulator still consumed the generic fake
accelerometer waveform. Different game METs could receive the same calorie
input. The adapter now integrates instantaneous estimated effort on the native
virtual clock and supplies **net METs above 1.0** to original routine B58D before
it performs its five-window division, profile-factor multiplication and Q10
accumulation. Profile factor, native rounding, clamping and the daily EEPROM
writer remain original ROM code. Historical calories are not retroactively
replaced. This does not calibrate Mario's MET estimates to a real person.

The same native interval snapshot now feeds the classifier and MET writer.
This replaces the independently phased host rolling minute as the saved minute
source; the host estimate remains a compatibility fallback. A partial first
minute is weighted by its actual elapsed effort, with preceding time at rest.
Logs include `game_native_minute_energy` (integral, METs, profile factor) and
`game_native_calories` (native total and fixed-point accumulator).

Native replay tests deliberately keep a walking sensor waveform while changing
instantaneous effort: resting adds zero active calories; running increases the
native total. Another replay checks all six Wii U graph categories, MET/tag
alignment, saved steps/calories and restoration from an EEPROM-only cold boot.
Minute samples cover actual native boundaries rather than assuming every input
phase starts exactly on a minute boundary.

FD timestamps describe circular-buffer metadata. They are not treated as start
times for the newest samples. Calendar placement remains dependent on the actual
Wii U sync clock and native date decoding; relative research rows are explicit.

The EEPROM-only resume test also exposed a second bug: the visible daily calorie
counter was restored but the Q10 net-energy accumulator at context +20 was zero.
Original B58D recomputed the counter from zero at the next minute. Both the PC
harness and 3DS engine (1.75) now restore that accumulator as saved kcal ×1024.
Fractional calories cannot be recovered from the whole-kcal export. After reboot,
new resting minutes retain prior calories, and new effort adds to that baseline.
Cold-start logs explicitly report `calorie_accumulator_q10`.

A third defect was in research import rather than Mario's sensor model. Command
00's nine-byte identity concatenates native records 95, 96 and 98. Those records
are **not nine contiguous EEPROM bytes**: 95/96 occupy 7EF4–7EFB, registration
flag 97 is at 7EFC, and the ninth identity byte (record 98) is at 7EFD. Import now
writes the eight identifier bytes and byte 98 separately and preserves flag 97.
A complete real capture with trailer 00 does not mean the meter is unregistered.
Tests now exercise native round-trip identity, continued recording, same-day
reboots, next-day zero totals, and preservation of logical minute samples rather
than expecting native padding/segment delimiters to stay byte-for-byte static.

The October 31 Wii U graph comparison exposed a further persistence bug. Mario's
log and EEPROM contained walking/descent tags, but the Wii U reached only the
newest resting segment. The PC adapter called header writer 6616 after each
minute without clearing the previous FD anchor. Old FD bytes accumulated in the
padding; after a restart, SaveU8Data stopped at one of those stale markers before
reaching older play sessions. A correct RTC alone does not fix this.

The adapter now calls original routine 6ADF, the complete native save operation:
it finalizes pending zero runs, clears previous marker positions, writes the
three current minute-stream headers and saves daily totals. Sensor estimates,
minute boundaries and the Wii U's category table are unchanged. Existing damaged
history is not automatically rewritten or relabeled.

`tests/test_history_segments.py` cold-starts two independent recording sessions
and checks every session's MET, altitude and tag samples against the original Wii
U v81 PowerPC dispatchers. `game_history_replay.py` requires a private game ELF,
Unicorn and pyelftools; it executes GetDatePos and both SaveU8Data dispatchers.
Calendar and save-slot services are modeled and final per-minute writes are
captured. This verifies that the game reaches the samples and valid dates; it
does not emulate the final Wii U graph renderer. Before the fix, a three-session
replay reached only one session; afterward it reached all three in all streams.
The physical-meter reference capture remains private and unchanged.
