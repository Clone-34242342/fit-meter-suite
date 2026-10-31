# 3DS hourly steps and estimated Wii U activity (1.66)

Version 1.66 is installed wirelessly and passes offline tests. It extends the existing daily-step import with today's full
24-hour PTM snapshot and a clearly identified estimated activity timeline.

The user authorized spreading each recorded hour evenly over its minutes. Exact
hourly counts are retained in status, SD logs and JSON/CSV exports. Minute times,
METs and running classification cannot be recovered from those hourly counts.

## Read sources and documentation

- [PTM service commands](https://www.3dbrew.org/wiki/PTM_Services): read-only
  GetStepHistory (B), total count (C), and pedometer state (9).
- [Activity Log](https://www.3dbrew.org/wiki/Activity_Log): the displayed history
  is based on hourly records.
- [Saved system files](https://3dbrew.org/wiki/PTM_Savegame): Pedometer.dat and
  PlayHistory.dat. This project uses services, not direct edits to system saves.
- [libctru PTM implementation](https://github.com/devkitPro/libctru/blob/master/libctru/source/services/ptmu.c).
- [Public Fit Meter protocol notes](https://github.com/HenkKalkwater/fitmetersync/blob/master/docs/samu.md): command 02 carries MET history.
  Some upstream compression descriptions are incomplete; the local game and ROM
  are the authority for the tested encoding.

The 24-bin PTM reader already existed in 1.64; 1.66 retains the bins instead of
exposing just their sum. RPC `pedometer_status` now returns `hourly_steps`, source
resolution, and the number of estimated minutes committed. The bottom screen
shows 24 exact hourly counts and labels Wii U activity **estimated**. The source
clock/day is the console's clock, which can differ from the PC's timezone.

Export the current snapshot without starting IR:

```
python3 computer/pedometer_history.py --output /tmp/3ds-hourly-export
```

This writes `3ds-hourly-steps.json` and `3ds-hourly-steps.csv`, with timestamps in
console-calendar terms. Existing JSONL logs retain successive snapshots.

## Estimate and native storage

For each completed minute since the current console midnight, assign a uniform
value for that hour. The illustrative curve is resting 1 MET plus 2 MET at an
assumed 100 steps/minute; it is capped at ordinary walking (3 MET), with 0.1 MET
quantization. Current-hour counts are spread over elapsed complete minutes only;
future minutes are not written. The chosen intensity is an approximation, not a
measurement or a validated calories model. No running or altitude is inferred.

The Wii U executable's `RPStepSAMUData::getSAMUMETs` at 0205F0F4 uses a day stride
of 1440 samples. `SAMUProcess::SaveMETs` at 02335DD0 handles zero-run compression.
These functions were disassembled locally in `work/hourly-history/`.

Original meter routine 45E2 writes/compresses each estimated minute; its input is
context+44. Original 6616/4B47 writes the end-time anchor using the meter's current
clock. Original command 02 reads back the resulting timeline newest-first, as
expected by the game. All original ROM bytes and native protocol code remain.
The temporary MET input is restored after import; no caloric history is fabricated
from these estimates. Daily steps still use original routine 4A0D and command 06.

Only the MET ring at EEPROM 8512..AC71 and its associated volatile pointers are
restored/rebuilt for this feature. Personal settings, identity, Mii portraits,
daily steps, altitude and calorie records are not restored from the baseline.
The file `emulated-meter.eeprom.bin.3ds-activity-base` stores a checksummed 10,111-
byte baseline keyed by source day and profile identity. Reusing it prevents an
app restart or another import from appending today's activity a second time.
Writes use a temporary file and recoverable backup. A malformed baseline disables
graph replacement and logs an error; it does not trigger a factory reset.

Rebuilding happens outside native IR exchanges. Low-level EEPROM chatter is
suppressed during the rebuild; `activity_history_rebuild` and
`activity_history_ready` explicitly identify the source and estimated minutes.
Normal save-on-X behavior persists the final virtual EEPROM.

## Validation and limits

26 bridge tests pass, including production PTM IPC and original-ROM activity
export. Dedicated tests verify two distinct hours, updated counts, zero-run
compression, one elapsed minute without invented future samples, restart without
duplicate samples, baseline backup recovery, corruption rejection, daily imports,
and Mii/identity preservation. Existing pressure/clock/audio/IR regressions pass.

This imports **today's 3DS hourly snapshot**. It does not yet backfill all previous
Activity Log dates. Clock/day-roll differences, importing across midnight, and
physical Wii U graph rendering need hardware comparison. The sidecar protects
normal same-day restart/rebuild idempotence; it does not establish full device
power-loss or arbitrary save-edit compatibility. The final acceptance test is an
ordinary Wii U sync and inspection of its activity graph, not an offline replay.
No automatic sync, pairing, reset or debug operation is started by this update.

## Hardware installation check

The console reports 65 steps: hourly bins [0,10,55,0,...]. Original native
command 02, run offline on a CRC-verified save downloaded from the console,
returns the expected 131-minute estimate (71 nonzero minute samples and a
60-minute quiet run). Command 06 returns 0041 (65 steps). Canonical SD image
size/CRC matches the built image. The emulator was restarted and left at 1x.
No physical sync was started. Wii U visual graph acceptance still needs testing.
