# Read-only physical Fit Meter sync capture (bridge 1.74)

## Capture and fetch

The 3DS can act as the Wii U peer and save every protocol-visible sync record.
No actual Wii U is needed for this operation. Exit virtual emulation with X, aim
its IR window at the physical meter, press **L** on the bridge, then start the
meter connection while the 3DS is green. Each attempt lasts at most 60 seconds.
It saves a new timestamped `.fmd` archive on SD, including failed/partial attempts.
The computer need not be connected during an L-button capture.

In the PC firmware emulator, **Physical Fit Meter research** provides:

- **Capture meter sync (read-only)**: preloads the complete fixed read sequence
  onto the 3DS. Timing-sensitive commands execute locally, without PC decisions.
- **Fetch SD sync dumps**: downloads completed archives wirelessly; no FTP needed.
- **Analyze a sync dump**: writes raw streams, packet traces, a JSON summary and
  a CSV of the newest decoded minute segment. Native date anchors are retained;
  the CSV uses relative indices rather than guessed times for older segments.
- **Import dump → PC emulator**: stops/checkpoints this offline emulator, verifies
  the reconstruction through original firmware, backs up its save/sidecars and
  replaces the exported sync records. It then restarts the offline emulator.
- **Import dump → 3DS emulator**: backs up the separate game-profile EEPROM,
  reconstructs and verifies its imported records, uploads it, and checks complete
  byte-for-byte SD readback before starting emulation. This replaces the 3DS game
  profile (the same separate file used for Mario transfers), not the normal 3DS
  Activity Log profile. The PC Mario save is kept.

Use the experiment-note field to describe walking, running or stairs and the
approximate intervals before capturing. Capture does not automatically import.
Snapshots overlap when they contain the same history; keep their timestamps and
notes rather than treating repeated daily totals as new steps.

## Scope and read-only behavior

The fixed sequence uses commands 00–06: identity (9 bytes), clock (6), MET history
(10080), altitude history (10080), activity tags (10080), daily calorie history
(120), and daily step history (120). It then closes the session. It sends no clock
write, registration write, factory reset, debug command or history-clear command.
These seven exports total 30,495 application bytes. They are not a raw EEPROM
image: portrait banks, full personal profile and game text/resources are not
readable through this sequence. Raw accelerometer samples are not exported by it.

Imports preserve the destination's non-exported portrait/profile/resources and
copy the captured identity and five exported history regions. They reconstruct
native circular regions and require exact original-firmware readback of commands
00 and 02–06 before committing. The clock is external RTC state rather than an
EEPROM clone field; its raw export stays in the manifest and a valid capture clock
can initialize the PC virtual RTC sidecar. A stale PC step seed and hourly-import
baseline are backed up and removed so they cannot replace captured totals.

## Stored files

SD archives: `/3ds/fitmeterbridge/meter-sync/meter-sync-YYYYMMDD-HHMMSS-NNNNNN.fmd`.
The filename uses the console clock and a monotonically increasing ID, including
when two attempts have the same timestamp. FMD1 has a 32-byte header, seven bounded
record descriptors/data payloads, and timestamped TX/RX/raw-RX trace records.
Its body CRC32 is checked during download/import. The trace buffer holds 196608
bytes; overflow is explicitly counted. A smaller trace subset fits the immediate
Wi-Fi result; the full retained trace is in the SD archive.

PC files are beneath the emulator state's `3ds-captures/sync-<timestamp>/`.
Each `.fmd` is accompanied by a derived folder with `capture.json`, `analysis.json`,
`00-identity.bin` through `06-steps.bin`, `recent-minute-samples.csv` and optional
`experiment-note.txt`. Existing captures are retained. PC import backups are
`sync-import-backups/<timestamp>/` beside its EEPROM. 3DS import backups and native
verification reports are in that import operation's output directory.

## Verification and limits

The actual C collector runs against the original World firmware offline. Tests
verify all seven exports, no emulated EEPROM writes during collection, archive
CRC/length checks, non-overwriting IDs, reconstruction/readback, cold-start totals,
PC sidecar cleanup and simulated 3DS import success/failure behavior. Partial
captures are available for research but are rejected for import. Imports with
missing/unrecognized history anchors or mismatched native readback are rejected.

A user-initiated physical capture on 2026-10-31 completed all seven records
without trace loss. Its data passed native protocol reconstruction and cold-boot
validation. Installing a build or passing replay alone is not hardware proof. A green
screen means the 3DS is listening; a complete archive requires every record and a
clean session close. Failed attempts still keep trace evidence for debugging.
The existing unauthenticated wireless update/control behavior is unchanged.

Identity import correction: command 00 concatenates records 95, 96 and 98.
The separate registration flag (97) is preserved. The ninth identity byte is
at 7EFD, not 7EFC. This prevents import from disabling later native history writes.
