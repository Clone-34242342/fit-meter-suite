# Pressure sensor correction, version 1.65

Installed on 3DS and built for PC on 2026-10-30. Both adapters now use the same
`3ds/source/rl78/pressure_model.h` implementation. The original ROM remains unchanged.

The old adapters bypassed conversion routine 64CE, returned zero measurement
bytes and ignored the bus at 6540. The focused normal startup also omitted sensor
identification/calibration. These substitutions were incomplete and could drive
the native altitude display into its 9999 limit.

The replacement emulates the BMP085-compatible register interface expected by
this firmware: ID D0=55, AA–BF calibration bytes, conversion command/status F4,
F6–F8 result bytes, temperature/pressure command selection, four oversampling
settings, conversion busy times, and reset. Writes through the original 6540
routine send one byte even when their unused length argument is zero. Original
startup routine 5F70 now loads the calibration; original 64CE and compensation
routines execute instead of being bypassed. Original UI code computes and formats
altitude, including region-dependent units. Diagnostics log native compensated
pressure, temperature, and displayed altitude.

Default input is **101325 Pa and about 15 C**, representing a simulated stable
sea-level environment. Neither PC nor New 3DS supplies a real barometer here.
No location or real-world elevation is inferred. The lab `--pressure-pa` option
accepts 30000–110000 for offline scenarios. Existing personal history is not wiped.

Calibration is the published Bosch example, not calibration copied from the
user's physical meter. Reference: Bosch BMP180 data sheet, compensation example
and compatible register map, [manufacturer-authored PDF mirror](https://datacapturecontrol.com/docs/datasheets/bmp180-datasheet.pdf).
The firmware interface establishes compatibility; this does not identify the
exact sensor package fitted to every Fit Meter revision.

## Verification

- 23 bridge tests pass. Production register model passes AddressSanitizer and
  UndefinedBehaviorSanitizer checks; Bosch example UP=23843/OSS=0 gives 69964 Pa.
- Native ROM tests on **both PC and 3DS execution adapters** use 101325, 90000,
  and 70000 Pa. Compensation stays within 5 Pa; temperature is 150 tenths C.
  The captured US-profile altitude screen shows 0, 2964, and 9036 respectively
  (feet). The adapters agree, and the original display is not forced to zero.
  These checks establish adapter agreement, not exact metre/foot scaling: the
  original LCD uses 3 feet/metre (8.56% low). See
  [unit conversion investigation](../fitmeter-rl78-lab/UNIT_CONVERSIONS.md).
- Existing step import, Mii preservation, native clock, audio and IR timeout
  regression checks pass. Three production-UART replay tests also pass.
- After wireless installation, actual 3DS logs report native pressure 101325,
  temperature 150, and speed about 1x. Physical visual confirmation of the
  altitude screen remains the user's check.
- A currently running PC firmware process retains its old binary until the user
  clicks **Restart meter**; the next process uses the updated model and preserves
  its saved profile through the GUI's normal restart path.

## Physical-meter registration correction included in 1.65

The latest physical Little Mac operation failed before any profile write. Its
trace received advertisement `a500840103041d35`, transmitted acceptance
`a51d81022f`, then attempted an identity probe after 100 ms without an F3 reply.
The checkpoint log measured acceptance-send-to-receive-arm at 9723 us, and the
identity-probe transition at 9838 us. These are measurements from the old IRU
path, not direct-UART measurements. Complete failed trace and checkpoints are in
`diagnostics/physical-registration-v1.64/`.

Nonpassive computer-triggered plans (pairing, Little Mac, identity, reset/debug)
now use the same direct UART/TEMT session boundary and production byte transport
as native-ROM emulation. The UART is polled during the existing protocol parser;
IRU receive-size changes and restarts are bypassed for those plans. Passive
recording retains its existing IRU path. Logs identify `plan-backend-direct-uart-temt`.
The PC control script saves/stops inactive virtual emulation before a physical
operation and refuses to interrupt a virtual IR exchange.

This removes a demonstrated transport difference. Successful Wii U registration
of the emulated meter does not prove successful impersonation of the Wii U toward
a physical meter. Physical Little Mac registration with 1.65 remains unverified;
no automatic pairing, reset, debug command or physical test was run for release.

Additional offline check: the entire captured Little Mac registration profile
passes through the production protocol and UART C cores into the original meter
ROM using a temporary EEPROM image. All 64 write operations succeed, with no
UART line errors or overruns. This does not exercise optical hardware.
