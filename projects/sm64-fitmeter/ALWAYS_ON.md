# Sleep mode and sensor update timing

Open **Pause → Options → Fit Meter**. Both settings persist and apply to the
running companion without restarting it.

## Sleep mode — On / Off (default On)

**On** leaves the original native sleep/idle path active. The framebuffer becomes
the plain LCD background when its native display is asleep. Both the corner
framebuffer and the hip model use these same pixels. Holding the meter's center
button wakes it through the original firmware path.

**Off** refreshes only the normal pages' native idle countdown at RAM `F81E`
before housekeeping at `7AF6`. Changing to Off while already asleep performs a
native center-hold wake. It never refreshes the connection-mode deadline (mode
19), so normal connection failures still time out. The standalone PC emulator
retains its own existing sleep controls.

## Update timing — Accurate / Fast (default Accurate)

**Accurate** leaves the firmware's measurement scheduling, compensation and
altitude-history graph unchanged. It does not force a sensor refresh. This means
accurate to the current firmware/board timing model, not a claim of calibrated
physical oscillator, thermal response or barometer timing.

**Fast** requests the original full temperature/pressure conversion routine
`14F7` up to four times a second through its existing pending-measurement flag
`F47A`. Actual completion rate depends on native conversion and interrupt work.
It retains the original compensation and pressure-to-altitude calculation.
The emulated CPU, RTC, steps and minute-history timestamps are not sped up, and
IR sessions are excluded from these extra requests.

While Fast is selected, the native **Altitude** graph page gets an enhanced
**live 60-second preview** from those native compensated altitude measurements.
Its bottom axis explicitly says **−60S / NOW**, rather than the native historical
clock labels. The plot rescales vertically with a minimum 10 m span. This preview
is a host display enhancement; it is not claimed to be an original Fit Meter
feature. It changes neither the native minute history nor Wii U upload data.
Accurate mode restores the original historical graph and clock labels.
A sleeping LCD stays blank in either timing mode.

The settings live in `meter-options.txt` beside the Mario EEPROM as two integers:
`sleep update`, where sleep 1=On/0=Off and update 0=Accurate/1=Fast. Missing or
invalid settings use On/Accurate. The companion checks for changes four times a
second and logs every applied policy change.

Tests compare native sleep with Off, ensure blank sleeping frames and native
wake, measure additional sensor conversions in Fast, and check that the normal
connection timeout remains active. No physical Fit Meter IR test is involved.
