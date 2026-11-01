# Mario altitude persistence and fast polling

Mario supplies level-base elevation plus local height as virtual atmospheric
pressure. The original firmware compensates the sensor input and records native
minute altitude changes; its EEPROM history is separate from the LCD number and
the opt-in 60-second HUD preview. Native command 03 exports that history to Wii U.

## Fixed fast-mode baseline reset

A controlled pressure-change replay showed altitude history in Accurate mode,
but a zero-run in Fast mode. Fast polling called the full conversion at 14F7.
That routine also initializes the reference heights at native context offsets
80, 84 and 100. Repeating it every 250 ms reset the references used by native
altitude-change processing. The LCD could move while the saved graph stayed flat.

Fast polls now skip the reference-initialization stores at 1584–15A1 while accepting the newly
compensated current altitude at context offset 76. The original pressure filter,
minute delta processing and EEPROM compressor still run. Accurate mode is
unchanged. Saving and restoring references after a conversion was insufficient:
the native processing could observe a transient reset during that conversion. New game_native_minute_altitude diagnostics show the signed centimetre
delta presented to the original history writer at 43C8 (which quantizes by 100).
No synthetic altitude bytes are inserted directly into the EEPROM.

## Native minute scheduling

A second bug was a competing host timer that forced the minute-task flags from
virtual milliseconds. It could dispatch the EEPROM writer before the native
minute calculation, skipping a descent or recording the same delta twice. Mario
now uses the firmware's own minute-ready flags and task dispatcher. Stream
checkpointing is requested by the native altitude writer and performed after
that task has returned. No host timer forces minute sample generation.

## Regression

The actual firmware runs for over four virtual minutes at two starting clock phases while virtual pressure changes
from 101325 Pa to 100100 Pa and back. The test checks a nonzero native minute
delta, checkpoints the EEPROM, then uses fresh firmware processes and command 03
twice to read its 10080-byte history at each phase. The native zero-run encoding is decoded so
a run length cannot be mistaken for an altitude. Both reads must agree and
contain both positive and negative samples. This verifies persisted data, independently of the HUD.

The fix applies to newly recorded samples. Past zero entries are not reconstructed
from guesses, and the existing user save is not rewritten during this test.

## Extended native readback validation

The pressure replay now also covers a roughly 1,949 m rise and descent (80000 Pa
versus 101325 Pa), exercising FA/FB continuation bytes used for large changes.
Every decoded sample must equal the original history writer's signed centimetre
input truncated to metres; both fresh protocol reads must agree. The test uses
the shared decoder and explicitly stops before padding, so an FF padding byte
cannot masquerade as a negative altitude and falsely pass a descent assertion.

The original pressure, filter and altitude history path passed this stronger
check; no replacement altitude encoding or altitude-driven calorie bonus was
invented. The Wii U's qualified ascent is distinct from cumulative pressure rise.
