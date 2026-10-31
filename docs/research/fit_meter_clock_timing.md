# Fit Meter clock and scheduling audit — October 30, 2026

Applies to the 3DS original-ROM engine in version 1.56 and the desktop
lab updated October 30, 2026. This audit corrects firmware
peripheral/event timing; it does not establish instruction-cycle accuracy or
measured oscillator tolerance on the user's physical Fit Meter.

## Primary references

Renesas RL78/G13 User's Manual: Hardware, R01UH0146EJ0380, revision 3.80:
https://www.renesas.cn/zh/document/man/rl78g13-users-manual-hardware
Read locally as work/rl78-manuals/hardware.pdf and hardware.txt.
Relevant printed pages: 237–238 (OSMC/HOCODIV), 280 onward (TAU prescaler),
382–383 (RTCC0), 407 (ITMC), 875 (option byte). Register addresses and firmware
behavior match G13. Exact package marking on this user's unit is unverified.

RL78 Family User's Manual: Software R01US0015EJ0220:
https://llvm-gcc-renesas.com/pdf/r01us0015ej0220_rl78.pdf
Used alongside the original GNU RL78 instruction implementation. This change
retains that instruction engine; it corrects the board-event harness.

## Clock settings actually present in the ROM

- ROM C0–C3: 6E 3B AA 04. C2=AA selects LS flash mode and 8 MHz HOCO.
- ROM 08DA–0909: CMC=12; enables the subsystem oscillator; OSMC=00 selects
  the subsystem crystal as the interval/RTC clock; HOCODIV=02 preserves 8 MHz.
- CKC is FFFA4, CSC is FFFA1. E2A selects main clock and starts HOCO.
  E3B selects subsystem clock and stops HOCO when the sound sequencer is idle.
  The old comment that called FFFA4 CSC was wrong.
- ROM 096D: TPS0=0002, TMR06=0000, TDR06=1999. CKM0=8 MHz/4=2 MHz;
  interval=(1999+1)/2 MHz=1 ms. ROM 1EA8 changes TPS0 to0000 and TDR06
  to7999, preserving the same1ms period. The old fixture combined TPS=2
  with TDR=7999, which was an inconsistent initialization.
- ROM C7D*: TMR07=0000, TDR07=39999. With TPS0=0 and 8 MHz, its deadline
  interrupt period is5ms. TDR06/07 are FFF6C/FFF6E; these are not TDR00/01.
- ROM 0DE5/0DFD: ITMC compare511 and enabled bit15. With32768Hz subsystem
  clock, (511+1)/32768 =15.625ms, or64 interrupts/sec, vector38 -> ROM00DB.
- ROM 0B18: RTCC0=09; 0B29 starts it. CT=1 means a half-second event,
  not one second. The event flag is now scheduled from the actual start,
  including elapsed IR receive time, rather than starting a new artificial
  one-second wait only after communication finishes.

## Firmware scheduling and fixes

The interval ISR itself calls7AF6 (animation),1203 (button sampling),12A4
(button debounce/events) every third interrupt:46.875ms. It also handles the
sensor/housekeeping/minute paths. The old 3DS harness independently called
1203/12A4 every10ms and7AF6 every50ms, bypassed this ISR, and independently
advanced minute and housekeeping callbacks. This mixed several time bases.

Version1.56 executes the original interval ISR and removes those duplicate
calls. Its main loop also includes original14F7/15CC, previously skipped;
these are needed to complete native sensor/wake/clock-state transitions.
Idle time advances to the next hardware event instead of repeatedly injecting
an artificial10ms delay call. The LCD backend waits for the ISR's real1->2
wake transition before issuing the ROM's display-on routine.

The native main-call return trampoline moved from1000 to EFFF0 (outside the
64KiB ROM):1000 is genuine arithmetic code reached during minute handling.
Timer06 delays are derived from current CKC/HOCODIV/TPS0/TMR06/TDR06 settings.
Sound pitch uses the actual selected TAU00 clock and prescaler rather than a
fixed8MHz numerator. The IRU transport changes from1.55 are retained.

The default speed selection remains1/4 per user preference. The corrected1x
now follows these native event rates. Selecting1/4 deliberately stretches them
fourfold. IR active sessions still override the selected pacing to1x.

## Validation and limits

Original-ROM tests cover factory and registered states, native button wake,
LCD-on visible output, held input entering connection, timeout/error and
return, and failed physical-transmit callbacks. Test holds were lengthened to
3.3s: the former1.5s input was insufficient after restoring the real debounce
cadence, because the first long hold wakes the device and a subsequent native
32-poll hold starts connecting.

A65-second no-input run executes4150 interval interrupts and1383 button polls.
Consecutive polls are46/47ms apart (integer-ms reporting of46.875ms). The real
ROM minute routine increments minute25->26 at60150ms,60s after initialization.
Ordinary43-tick animation cycles take2015/2016ms; startup and the native minute
routine can reset the animation phase. No host minute callback is injected.
See diagnostics/timing-clock-audit-20261030/offline-report.json.

The model still starts after boot, models serial/ADC/sensor transactions, and
advances time chiefly at firmware waits/idle boundaries. Instruction execution
and all interrupt priorities/peripheral latencies are not yet cycle calibrated.
Real-world feel and complete Wii U registration require hardware verification;
these offline checks are not evidence of a completed physical registration.

## Console validation after installation

Version1.56 was confirmed running on the New3DS, CPU/L2 enabled. Receive-only
start and stop both succeeded. During a brief idle1x pacing check the steady
reported virtual/wall ratios were0.998,0.999,0.999. No IR transmission occurred.
The selected speed was restored to1/4 afterward. Current EEPROM was backed up
and CRC-verified before restart (CRC32 88a26f95); no reset was performed.
The LCD RPC returned6144 pixels with multiple shades after installation.
Eight bridge tests, both native engine tests (including the65s run), and five
C clock/pacing/IR policy checks passed. Hardware registration was not retested.
