# Offline firmware and PC investigation — October 30, 2026

## Captured failure reproduced

`capture_lab.py` replays saved 3DS receive deliveries through the unchanged 64 KiB ROM (SHA256 8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6). The v1.56-review middle session reaches clock and asset banks 00–02. Bank03 should contain 328 bytes; the 325-byte driver delivery begins 6a0ae82855aa instead of the packet header. The injected bytes match the driver's bytes: the damage predates the emulator queue/parser.

The complete recorded delivery sequence returns E4, matching the console. Instrumentation locates this return at ROM BCFA: the dispatcher sees a zero selected handler entry after the damaged response and subsequent repeated request. Stopping immediately after the damaged delivery instead produces E5 because further deliveries are absent. It would be incorrect to call both paths the same failure.

Replacing only that damaged delivery with a complete, CRC-valid bank03 frame from a separate recording produces the additional F3 acknowledgement. This is a software-only positive control. It does not repair any physical packet, prove registration completes, establish a cryptographic key requirement, or reproduce the optical timing. Replays use a focused session entry and an explicit previous-CID seed so the ROM selects the captured CID itself. A saved EEPROM is an input; the live save is not modified.

Reports: `results/captured-v1.56-replay/report.json` and three JSONL traces. The GUI's “Analyze saved 3DS IR logs (offline)” button analyzes the newest saved capture with damaged deliveries. Some valid split deliveries need a streaming reassembler; the analyzer currently treats each delivery as a candidate whole frame. A failed donor control is not evidence that its replacement frame is wrong.

## PC bugs corrected

- Ported the native interval/timer scheduler from the audited 3DS engine: ITMC 81FF produces 64 Hz; native button polling occurs every third interval, or 46.875 ms. Old manually injected button polls were much too fast. RTC periodic flag uses the configured 0.5-second interval. See `../fitmeter-ir-bridge/CLOCK_TIMING.md` for addresses and manual references.
- Removed duplicate manual UI/minute/detector task scheduling. Native main functions 14F7/15CC and the interval ISR now drive their own work. The harness return sentinel moved away from real ROM arithmetic code 1000 to EFFF0.
- Long debugger `tick` commands had an instruction cap that could stop before their requested virtual deadline. Increased the cap; GUI ticks remain bounded 20 ms slices. Global instruction limits still apply.
- Preserve explicit synthetic pose preview at the native portrait selector 8D18, after native activity transfer. The real “recent activity” gate FF814 otherwise masks every preview as idle. Automatic motion mode still uses the original detector. This is a preview override, not a claim about real sensor state.
- Report native step changes at the actual main-loop boundary, with original writer PC. Removed the unused manual-detector path. The original detector counts synthetic walking and running; its warm-up/sample phase can differ from the nominal waveform cycle count.
- Clear the previous virtual operation result immediately when starting a new one. Old results could otherwise appear completed while the next operation was starting.
- GUI sound uses the configured TAU clock rather than an unconditional 8 MHz assumption. Oscillator startup and complete acoustic reproduction remain uncalibrated.

Tests now use registered fixtures for sleeping-meter behavior and erased fixtures for factory registration behavior. Native side presses allow 180 ms for the 46.875 ms sampling/debounce cadence. The running waveform check allows three counts of warm-up/sample-phase variation; exact original-instruction writer addresses and rejection of short bursts remain asserted.

## Receiver investigation: supported lead, not proven cause

The captured installed 3DS IR sysmodule's RX-start function 10722C writes raw I2C register 10h=07h at 107238–107244, followed by 78h=04h. The UART register map identifies these as FCR and EFCR. In the compatible SC16IS740/750/760 family, FCR bit 1 clears the receive FIFO and its level counter but leaves the receive shift register intact; bit 2 clears the transmit FIFO. Thus starting a receive can discard bytes that arrived before its FIFO reset. This is consistent with an initial-header-loss mechanism, but the captures do not timestamp the first optical byte relative to that reset, so it is not yet proven to cause this failure. Nor is the exact chip package identification established here.

Primary register semantics: [NXP SC16IS740/750/760 data sheet](https://www.nxp.com/docs/en/data-sheet/SC16IS740_750_760.pdf), FCR register description. Observed console address mapping: [3dbrew I2C](https://3dbrew.org/wiki/I2C). Local evidence: `../fitmeter-ir-bridge/diagnostics/ir-sysmodule/code.s`.

No new speculative 3DS radio change was deployed as part of this PC update. The rejected 1.57 power-control experiment is not a fix; installed 1.58 restored earlier power behavior and keeps session-boundary stale-RX cleanup. A fresh physical test is still required to establish that cleanup's outcome.

## KDE launcher

Search KDE for “Fit Meter Firmware Emulator”. The user-level desktop entry invokes `launch-emulator.sh`, using the project ROM path and existing `results/interactive-meter` save. A file lock prevents two launcher instances from writing the same default save concurrently. It opens the normal meter; no physical IR operation starts automatically. Z/X/C are left/center/right.

## Validation of this update

The 26-test PC suite, 12 GUI controls checks, 34 focused original-ROM protocol checks, and separate 65-second native clock/cadence test passed. The offline-analysis GUI button completed successfully without sending a device command. Measured GUI pacing was 0.994× at 1× and 0.246× at ¼×; these measure host-to-modeled-time pacing, not physical oscillator calibration. Validation is recorded in `results/pc-update-validation.json`. The updated normal-meter window is open; the existing EEPROM was backed up before launch. The latest bridge status was offline, so no fresh 1.58 device recording was available.
