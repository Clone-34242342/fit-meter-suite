# Nintendo 3DS system steps → emulated Fit Meter (1.64)

Build 1.64 imports today's Nintendo 3DS system step total into the emulated Fit
Meter, using the user's original ROM. It is now installed wirelessly and running
at 1×. Hardware PTM returned 10 steps for the console's current day, 15,174
lifetime steps, and result 0. The meter imported 10. A CRC-verified download of
its saved EEPROM (CRC32 eb3ca38f) returns 000A through original command 06 in a
fresh offline protocol session. The canonical SD application fingerprint matches
the built 488,292-byte image (CRC32 51458ba2). Physical Wii U transfer of these
system-derived steps still awaits the user's normal sync.

Open the emulator with X. Its bottom screen shows **3DS steps today** and the
meter's imported count. The existing Y/B/A buttons and 1× default remain.
Hold B to initiate the ordinary Wii U sync when desired. No automatic physical
IR session starts. X stops the emulator and saves its virtual EEPROM normally.
The actual plastic Fit Meter is not modified by this feature.

## Implementation

- Read-only `ptm:u` commands B (hourly history), C (lifetime sanity check) and 9
  (pedometer state). No system step records are modified.
- Query 24 hourly bins starting at the console's local calendar midnight, with a
  48-byte output buffer. PTM's timestamp is milliseconds since 2000; `osGetTime`
  uses 1900, so the reader converts epochs explicitly. The stock installed
  libctru helper starts at the current time and describes an hours-byte buffer;
  this reader supplies its own timestamp and correct byte size.
- Refresh once per minute outside the native IR exchange, and force a refresh
  immediately before a pending connection. Failed reads are throttled and do not
  overwrite the meter's existing count. Same-day decreases are rejected; a new
  day can start at zero. Source data may lag until the system records an hour.
- Set an **absolute daily total**, never add it to the previous count. Clamp the
  imported value at the original firmware's 65,529-step maximum. This limit is
  reported in status; the unclamped source count is retained for inspection.
- FFCE0 points to the native 32-bit current total. Original routine 4A0D writes
  its current history record. The engine invokes it once for the initial import
  (including zero), a changed day, or a changed count, before native IR starts.
  Factory registration screens do not receive imports.
- Mii portraits, identity, old history, sensor readings, and original ROM bytes
  are not replaced. Calories/altitude are not inferred from a step count.
- `system_steps_source` logs report source availability, result and totals;
  `system_steps_applied` logs report day, before/after and absolute-total semantics.
  RPC `pedometer_status` returns the latest cached state without starting IR.

## Validation and limits

`python3 -m unittest discover -s outputs/fitmeter-ir-bridge/computer -p 'test_*.py'`
passes 21 tests. New checks exercise the production PTM reader with mocked IPC,
including command permissions, epoch conversion, output byte length, caching,
read failures, day rollover, decreasing counts and the clamp.

The actual ported 3DS engine executes the original ROM against a captured
registered-profile fixture. Import 12,345; restart and import 12,345 again;
then import 65,529 and zero. Fresh protocol sessions read command 06 and return
the corresponding big-endian counts. Native record reads verify all eight Mii
banks and the registration byte remain identical. This is an offline check,
not evidence of physical Wii U acceptance of system-derived steps.

This version imports today's count, not the console's entire historical log.
The meter's preference-dependent midnight/03:00 rollover and the 3DS calendar
midnight can differ; behavior across that boundary still needs a dedicated
hardware comparison. EEPROM follows the emulator's existing save-on-stop path;
readers do not write the full SD image every minute. Use X to save before exiting.
Actual PTM service availability is verified. Comparison with Activity Log
and a physical Wii U sync remain to be verified. The app reports service errors instead of fabricating
steps. The firmware's own transmit/history behavior remains authoritative.

The console reported pedometer_enabled=false in this active homebrew session.
The bridge reads existing history and does not alter that system setting.
The day and midnight query follow the console clock, not the PC timezone.
