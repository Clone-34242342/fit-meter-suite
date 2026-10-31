# Fit Meter diagnostic and manufacturing reference

Investigation: 2026-10-30. This describes the supplied 64 KiB World ROM,
SHA-256 `8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6`.
Addresses are native ROM instruction addresses unless prefixed by EEPROM/RAM.
The pictures match the ROM's `SAMU LINE TEST` and `Ver Sep 27 2012` strings.
That date is a compiled label, not a live clock or a region identifier.

This reference separates instruction tracing from offline execution. Hardware
entry, electrical pin locations, and sensor accuracy remain unverified. No
physical diagnostic command or calibration write was made in this investigation.

## The three diagnostic selections

After the original diagnostic application exchange, D0F9 reads the selector at
RAM FFB08. These selectors are carried inside diagnostic application FF; they
are not ordinary standalone application commands of the same number.

| Selector | Routine | Purpose and storage effects |
|---|---|---|
| F0 | D10D → D143 | Factory configuration and line test. Stores record D9 (one byte) and DA (65-byte LCD/configuration block), then runs the suite. On a passing pressure stage it also calculates and stores temperature correction DB. |
| F1 | D12E → D143 | Line test without those initial configuration writes. Still writes the scratch EEPROM test byte; it is not entirely read-only. Reads existing DB correction instead of calculating/storing a new one. |
| F2 | D133 → D20E | Live sensor display, with freeze/resume. No EEPROM write was found in the traced display/refresh path. |

Other selector values reach a DI/STOP loop at D138. Diagnostic F0 must not be
confused with standalone application F0, the separately documented user-data
erase operation. See DEBUG_ENTRY.md for protocol entry and its evidence limits.

## Live sensor display: what each field means

D30C draws reference/configuration information; D273 refreshes measurements.
The factory result screen DCD2 reuses most of the same fields, adding the result
and stored temperature correction.

| Field | Meaning established from the firmware |
|---|---|
| ACC:X=… Y=… Z=… | Three accelerometer values, formatted as hexadecimal with at least three digits. Live refresh reads them after 6D97. The factory results use the averaged test samples. They are not step counts. |
| PRS:… | Compensated pressure from DFFE, in the pressure driver's integer units (Pa in the current sensor model). This is not elevation. |
| PA(…) | Factory reference pressure, parsed by CF94/EC57 from diagnostic data +2. It is a configured target, not another measured sensor channel. |
| TMP:+/−… | Temperature from E049, formatted in signed tenths. This engineering display does not select the normal UI's Fahrenheit preference. |
| C(+/−…) | Factory reference temperature, parsed by CF09/ECCC from diagnostic data +5, formatted in tenths. This is not the stored temperature correction. |
| BAT:… | Raw battery-channel ADC result, formatted as four hexadecimal digits; refreshed through EA32 → 0D4A. This is not volts or battery percentage. |
| CAL:… | Record DC's packed check-coded battery calibration word, displayed as four hexadecimal digits. E6CF proves its relationship to the battery ADC calibration value in D8. It is not pressure calibration. |
| TMPCAL:+/−… | Result screen only: stored temperature correction from record DB, displayed in tenths. |
| LCD:… | Twenty bytes displayed in two rows of ten hexadecimal bytes, from record DA offsets +2..+21. It exposes stored LCD/configuration bytes, not a live pixel dump or LED status. The individual byte meanings are not all decoded. |

Any short left, center, or right press toggles refresh/freeze in F2. Each of the
three button mappings was verified separately by executing the original ROM:
left produces event 2, center event 3, and right event 1; all freeze the display.
The loop resumes on another short press. Holding both side buttons generates a
different event and is not handled as the freeze toggle. No ordinary menu-return
branch was found in this live diagnostic loop. The refresh interval is counted
in firmware loop iterations; this investigation does not assign it an exact
physical number of milliseconds.

## Factory line-test sequence

D587 dispatches state RAM FF76E; D4CC advances or branches to failure.

| State | Routine | What happens |
|---|---|---|
| 0 | D60A | Waits at a start prompt for a button event. |
| 1 | D62B | Shows SAMU LINE TEST/date and EEPROM. Writes AA then FF to scratch record 98 and verifies readback. |
| 2 | D6C0 | Checks D8's battery calibration value against DC's check-coded word, then checks current battery ADC against 789 decimal. |
| 3 | D6FC | Initializes the pressure sensor; tests pressure and temperature against supplied references and tolerances. F0 additionally averages ten temperature measurements and saves a correction. |
| 4 | D8D9 | Initializes the accelerometer, obtains a stable sample average, checks each axis against configured limits, then displays MOVE and waits for movement. |
| 5 | DB6F → E76C | Interactive LCD patterns: grayscale combinations, border/line pattern, both planes on, each plane separately, then blank. |
| 6 | DB74 | Button test: center, then left, then right. Each accepted press beeps. It waits for the expected button rather than automatically declaring a button fault. |
| 7 | DBE8 | Graphical OK banner and completion sound. |
| 8 | DEF5 | Graphical NG banner and numeric error from FF2EE. |
| 9 | DCD2 | Detailed results and configuration values. |
| 10 | DFEB | Disables interrupts and enters STOP; this is a terminal factory state, not the normal main menu. |

LCD pattern controls: left goes backward; right or center goes forward. Advancing
from the final blank pattern ends the LCD test. This mapping is established from
E76C and the separately replayed physical-button event mapping; reaching this
stage through a full passing sensor suite has not been demonstrated here.

On the OK/NG banner, a short simultaneous left+right chord (event 5) advances to
the results. Offline replay verified NG → results → terminal STOP. Center can
beep on the result banner but does not restart the suite.

The accelerometer stability phase seeks 100 stable samples within at most 300
iterations. The configured byte at diagnostic data +1 is used for stability and
for the later movement threshold; MOVE checks deviation on all three axes.
A stationary synthetic sensor can therefore wait at MOVE even when it passes
initialization and static limits. The button and movement stages contain waits
which should not be mistaken for a general-purpose debug menu hanging.

## Every line-test NG code found

| Code | Meaning | Assignment address |
|---|---|---|
| NG1 | EEPROM scratch readback mismatch; also F0 configuration-block readback mismatch before the suite. | D62B path; D1F6 |
| NG2 | Battery calibration word/check-word mismatch: ED07(D8) differs from DC. | D6DD |
| NG3 | Pressure-sensor initialization failed. | D744 |
| NG4 | Three rejected pressure samples against factory reference/tolerances. | D827 |
| NG5 | Three rejected temperature samples against factory reference/tolerances. | D836 |
| NG6 | Accelerometer initialization failed. | D91C |
| NG7 | Accelerometer failed to acquire the required stable samples within its iteration budget. | DA3A |
| NG8 | Averaged X, Y, or Z falls outside its configured acceptance range. | DAA7 / DAD8 / DB09 |
| NG9 | Current battery ADC below 789 decimal. | D6F1 |

These are factory test results, not nine interchangeable communication errors.
A wrong test reference can produce NG4/NG5/NG8 on otherwise functional sensors.
NG2 and NG4 have both been reproduced by original-ROM execution; the other
entries above are instruction-traced conditions, not claimed hardware fault
injections. See FACTORY_ERROR_CODES.md and saved NG2/NG4 evidence.

## Separate pin-gated manufacturing service

There is another service loop at EA8C, distinct from the FF/F0/F1/F2 screen
selection. Startup at 147F tests bit 0 of register FFF0C; if it is low, 1486 calls
EA8C. The locally saved Renesas hardware manual identifies this register as P12
and bit 0 as P120. No PCB test pad, external button equivalent, or remote IR
route into this particular loop has been established.

EA8C receives command state and EBB8 dispatches command IDs 1..8. Result bytes
are written to FFF48, which the same manual identifies as TXD2/SDR10. This is a
serial manufacturing interface; physical routing and baud rate are not yet
established here. It should not be advertised as another working 3DS IR command.

| Service ID | Routine | What is established |
|---|---|---|
| 1 | E5D6 | Destructive EEPROM pattern/write/readback test across 512 × 128-byte pages, then fills those pages with FF. A1/F1 result bytes. This can destroy registration/history and factory records. |
| 2 | E94C | Counter/clock-edge test using FFF9E and FFF92, with an intervening delay. A2/F2 result bytes. Exact clock accuracy criterion is not recovered. |
| 3 | E9A6 | Accelerometer identity/status check: register 0F must be 33 and register 17 bit 7 must be set. A3/F3 result bytes. |
| 4 | E160 | Accelerometer stability, averaging, limits, and movement checks using provided arguments; returns formatted sensor data and A4/F4 or intermediate B4/E4 status. No persistent record write was found in this routine. |
| 5 | E9FB | Pressure-sensor identity read at register D0, expected 55. A5/F5 result bytes. |
| 6 | E3E5 | Parameterized pressure/temperature sampling and acceptance tests, with formatted measurements and A6/F6 or intermediate B6/E6 status. Full fixture argument semantics remain partly undecoded. |
| 7 | E6CF | Battery ADC calibration: parses acceptable bounds, measures ADC, stores raw word to D8 and ED07 check-coded word to DC, reads both back. A7 on success, F7 for out-of-range ADC, F1 for readback mismatch. |
| 8 | EC2B | Disables interrupts and STOPs. |

A0/F0/AA also occur in the surrounding service negotiation, and are status bytes
on this serial interface, not the standalone IR erase command. The full service
framing, timeout units, and actual test-jig wiring are still research work.

This service ID 7 is the newly identified origin of the D8/DC pair behind NG2:
these values come from a measured battery-channel ADC, not an arbitrary key or
pressure calibration constant.

## Persistent-write audit

| Native record | EEPROM range | Diagnostic use |
|---|---|---|
| 98 | 7EFD (one byte) | Line-test scratch byte; overwritten AA then FF, original byte is not restored. |
| D8 | FFB7..FFB8 | Battery ADC calibration word; read by line test, written by service ID 7. |
| D9 | FFB9 | One-byte factory configuration written by diagnostic F0. Exact interpretation not fully decoded. |
| DA | FFBA..FFFA | 65-byte LCD/configuration block written by diagnostic F0 and read for displays. |
| DB | FFFB..FFFC | Temperature correction; diagnostic F0 writes after its temperature averaging phase. |
| DC | FFFD..FFFE | Check-coded battery calibration word; service ID 7 writes. |

Record addresses and lengths are decoded from this ROM's native table at
20D8 + 4×record (address) and 20DA + 4×record (length). The standalone user-data
erase preserves FF80..FFFF, whereas service ID 1's whole-EEPROM pattern test is
a different operation. Do not use the latter as a convenient user-data reset.

## Evidence and remaining limits

- Original disassembly: ../fitmeter-research/firmware/linear-disassembly.s.
- Button/freeze replay and record-table extraction: results/debug-reference-evidence.json.
- NG2/NG4 original-ROM execution: ../fitmeter-ir-bridge/diagnostics/factory-ng2-ng4/.
- Six board UI regressions, including both native failure branches, pass.
- Local Renesas reference: work/rl78-manuals/hardware.pdf and hardware.txt in
  the project workspace; the SFR table identifies FFF0C and FFF48.

The additional service commands are statically traced, not executed against a
real unit. A fully passing factory run, factory-jig electrical behavior, complete
LCD configuration decoding, and calibrated sensor limits are not established.
No ROM patch, factory calibration, 3DS update, or physical test was performed
for this reference.
