# Fit Meter region and temperature-unit investigation — 2026-10-30

No region lock has been identified in the connection paths traced so far. This
is not proof that every retail firmware/hardware revision is identical.
The filename “World” is a label, not an independent verification of compatibility.

The supplied game has meta.xml product_code WUP-P-ASTE, title_id
0005000010102300, and region 00000002: the US game data. It contains Japanese,
US and European SAMU localization folders. Decompiled functions at 02347B78
(AddLocalizeLangData) and 02348268 (SendInitialData) select game-side localization
resources and send them to the meter. Regional text assets do not require a
separate ROM in the protocol we have traced.

The exact supplied Fit Meter ROM supports both temperature unit paths. At
0089B9 it reads native EEPROM record 009E. For a zero value, code 0089CD–0089E3
multiplies temperature by 9, divides by 5 and adds 320 (temperatures in tenths):
the Fahrenheit conversion. A nonzero value bypasses that conversion. This is
concrete evidence of Fahrenheit support in the currently emulated ROM.

The user's CRC-valid captured personal-settings command 85 is
9bffffff00000000000000000001f4. Its temperature flag at byte offset 4 is zero.
An independent native record read from the PC Little Mac emulator image returned
00 for record 009E, consistent with Fahrenheit. If the 3DS display shows Celsius,
that observation needs investigation of its current EEPROM/graphics/UI path; it
is not by itself evidence that the wrong-region ROM was loaded. No forced unit
patch has been applied to the captured profile.

Upstream implementation documentation independently describes localization and
personal settings, including the Celsius/Fahrenheit flag:
https://github.com/HenkKalkwater/fitmetersync/blob/master/docs/samu.md
The setup bank extractor uses us-en; us-en-us differs only in banks 08 and 32 in
the supplied archives. The captured registration profile's missing banks were
filled from the documented base assets; these fallbacks are listed in its
manifest and are not a claim of a complete original capture.
