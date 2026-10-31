# Receiver-start investigation and PC sound correction

## Captured corruption now reproduced at bit level

`uart_turnaround_lab.py` takes a complete, CRC-valid 328-byte bank03 frame from a saved recording, models an ideal 8N1 line, and starts its UART decoder partway through the packet. At 25 bit-times after the initial start bit, the decoder emits **exactly all 325 bytes** of the damaged v1.56-review middle-session delivery. This includes the unusual `6A 0A E8 28` prefix and the final CRC byte. It is not just a match on repeated AA padding.

At the assumed 115200 baud, 25 bit-times represent 217.014 microseconds. This is an inferred phase found by searching recorded data, not a measured delay on the console. The model assumes acquisition of a low level as a start bit and retention of framing-error bytes. It does not model optical pulses, receiver analog behavior, drift, interrupt latency, or FIFO overruns. This exact match strongly supports acquisition mid-character, but cannot alone prove which hardware or software transition caused it.

The resulting bytes are fed into the unchanged RL78 firmware with the full recorded delivery sequence: it returns E4 at BCFA, matching the observed failure. Starting the same UART model before the packet preserves the complete frame and causes the ROM to emit the additional F3 acknowledgement. The positive control stops there; this is not a complete physical registration success and is not a proposed way to reconstruct missing data on the console.

Run with `/usr/bin/python3 uart_turnaround_lab.py`. Evidence is in `results/uart-turnaround/report.json` and its native-ROM traces. The report includes both complete frame byte strings and every model assumption. These captures may contain personal asset data; keep them local.

## Captured 3DS ARM send worker executed offline

`iru_worker_lab.py` executes the captured ARM function at 10BB5C using Unicorn, preserving its code bytes. UART calls, kernel wait calls, and time are explicit model boundaries. For short transfers, the actual instructions reach the sleep at 10BD24 and request **3,333,000 ns** through 102FDC. They later test the TX FIFO free-space result, not the transmitter shift-register-empty flag.

With a model where the THR-empty interrupt fires when the last character enters the shift register, the seven-byte send worker returns 3.246 ms after the last stop bit. This excludes I2C time, cleanup, IPC scheduling, receiver setup, and optical settling; it is not a reconstruction of the measured ~9.7ms app call-to-rearm latency.

The worker's TX mode disables reception (1072E8 writes EFCR=02). Only a later RX start writes EFCR=04. The service disallows starting RX while TX is active. The app therefore cannot eliminate the service's delay merely by moving its StartRecv call ahead of logging. Both send cleanup and receive startup reset FIFOs, which also rules out treating this as an ordinary lossless RX queue throughout the turnaround.

## Candidate correction and rejected shortcut

The correct hardware boundary to wait for is **LSR bit6, indicating both the transmit holding register and shift register are empty**. TX FIFO free space or THR-empty alone is insufficient. Reference: [NXP SC16IS740/750/760 data sheet, section 8.5](https://www.nxp.com/docs/en/data-sheet/SC16IS740_750_760.pdf). The UART register map matches the captured service, but exact chip marking is still unverified.

At the modeled wait boundary, replacing the fixed delay with 50 us polling of shift-register completion finishes between 0 and 50 us after the final stop bit. For the seven-byte control the residual delay is 13.194 us. In contrast, simply replacing the fixed sleep with 50 us returns **36.806 us before the last stop bit**, risking truncating our own transmission. That shortcut is rejected.

This candidate is a replacement boundary in an offline model, **not an installed service patch or an implemented 3DS transport**. It needs a lower-level transport or verified service-side implementation that switches to RX immediately after true TX completion and avoids clearing incoming data afterward. The current IRU API hides the required UART status and serializes the two modes. An app-only patch using unsupported count/send-status calls is not justified: those handlers in the captured installed service do not produce their documented outputs.

Run the actual ARM study with `../../work/venv/bin/python iru_worker_lab.py` from this directory. Unicorn 2.1.4 is isolated in that environment. The two candidate runs hook the delay boundary; they do not modify the captured code or console. Evidence: `results/iru-send-worker.json`. Tests exercise 5,7,8,16,64-byte sends. No system module was patched and no Retry test was started.

## PC ringing bug: fixed

Two bugs were found in the desktop hardware model:

1. TAU06 interrupts were primarily delivered during foreground blocking waits. The native note sequencer also needs that millisecond timer while the foreground is running or idle. It now has an independent deadline; the original ISR at384 advances notes and reaches AD8 to stop PWM.
2. TS0/TT0 trigger registers incorrectly returned the previous write. On the RL78/G13 both always read zero (Renesas R01UH0146EJ0380, sections 6.3.6–6.3.7, printed pages 291–292). A native read-modify-write stopping PWM channels0–2 could consequently carry a stale bit6 and accidentally stop TAU06. Reads now return zero; start/stop side effects are modeled independently.

The native connecting tones now progress through their notes and stop. The regression asserts each sounded note reaches an off event within 250 ms, the final event is off, PCM becomes silence, the failed connection returns to normal, and AD8 never accidentally stops TAU06. The previous timeout test incorrectly accepted a delayed connecting tune after the failure; that was a symptom of the broken scheduler, not proof of an accurate timeout jingle.

Validation: the PC suite passed 33 tests (including imported board checks repeated by the sound test), its 12 GUI controls checks passed, and the 34-check protocol suite passed. Separate UART capture tests passed 2 checks; actual ARM worker tests passed 3. Host pacing remains approximately 1× and ¼× at the corresponding selections. The app was reopened through the KDE launcher with the existing Little Mac save; the save was backed up. A replay using that actual EEPROM copy also reaches final sound-off and returns from failure to the steps screen. No claim of piezo acoustic accuracy or new hardware IR success is made.
