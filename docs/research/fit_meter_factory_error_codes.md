# Physical NG 4 versus emulated NG 2

The user supplied photos of a real Fit Meter showing `SAMU LINE TEST`, the
`Ver Sep 27 2012` diagnostic build label, a live sensor screen, and a reported
NG 4 result. The lab's corresponding factory test has produced NG 2. The ROM
contains distinct branches for both codes; they are not equivalent error labels.
The pictured build date matches the string in the supplied World firmware, but
that alone is not a full firmware identity/region comparison.

## Native code evidence

Error byte **FF2EE** is formatted as a digit by **DFD1..DFE5**. Factory tests
enter through F1/D143 and dispatch through D587. F2/D20E is the separate live
sensor display path.

| Result | Assignment PC | Native condition |
|---|---|---|
| NG 2 | D6DD | D6C0 reads native record D8 into FC6C, applies ED07 to its word, reads record DC via CF49 into FC7C, and compares the result. A mismatch writes 2. This is a factory stored-word/check-word check, not a complete EEPROM CRC or proof of a broken storage chip. |
| NG 3 | D744 | Pressure-sensor initialization 5F70 returned failure. |
| NG 4 | D827 | Pressure-test retry counter at local HL+34 reached three. D7AA/D7AD obtains the pressure sample, compares its deviation from parsed factory-test reference/tolerances, and increments that counter for an out-of-range result. |
| NG 5 | D836 | The adjacent temperature-test retry counter at HL+35 reached three. |

D6FC displays `PRS` before initializing the sensor and checking pressure and
temperature against the factory-test arguments. It parses its reference and
limits from the FB08 command/test-data block (including offsets +2, +7 and +10
for the pressure branch). Factory arguments and calibration state matter. An
NG 4 result does **not** by itself establish physical barometer damage.

D6C0 is reached before D6FC in the standard test progression. Thus an ordinary
NG 4 observation is consistent with getting past the earlier stored-word check;
it does not demonstrate that the entire factory suite passed.

Native record reads verify D8 uses EEPROM **FFB7..FFB8**, and DC uses
**FFFD..FFFE**, for this ROM. ED07 constructs a check-coded 16-bit word from the
low 12 bits and their nibble sum. Further tracing identifies the writer: manufacturing service ID 7 (E6CF)
stores the measured battery-channel ADC in D8 and its ED07 check word in DC.
Thus this pair is battery ADC calibration, not physical pressure calibration.
See DIAGNOSTIC_REFERENCE.md for the separate pin-gated service and full NG list.

## Offline reproduction

The PC adapter now logs `factory_error_code`, including the actual writer PC.
Two original-ROM executions reproduce the user's distinction:

1. An unaltered virtual save with blank factory information reaches NG 2 at D6DD.
2. A **temporary synthetic fixture** sets the D8 word and DC check word to zero
   so they match. Original code passes that comparison and naturally reaches
   NG 4 at D827 under the fixture's factory-test parameters. No error branch or
   result digit is forced. This is not valid calibration recovered from hardware
   and is not installed into the app's normal save.

The normal factory navigation and the new NG 4 reproduction are regression-tested
in `test_board_ui.py`: six tests pass. The latter uses an isolated temporary
EEPROM image. Both code paths and the pictures are preserved in
`../fitmeter-ir-bridge/diagnostics/factory-ng2-ng4/`.

The new logging/reproduction changes are PC-only in this investigation. The
installed 3DS remains 1.67; no physical IR command, factory reset, diagnostic
entry, or calibration write was performed for this comparison. The real unit's
entry method still needs the user's clarification, including whether the photos
show their own test or a reference example.
