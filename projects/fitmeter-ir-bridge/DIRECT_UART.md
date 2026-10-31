# Direct UART transport — working 3DS/Wii U registration

The installed build is now 1.65. See PRESSURE_SENSOR.md for the new physical-control routing; physical-meter pairing remains unverified. Wii Fit U registration with the 3DS running the original Fit Meter ROM succeeded on hardware in 1.62, and a later 1.63 recording also contains native session return **0xAA**. The user confirmed the registration worked and their Mii appeared.

## Result and implementation

`3ds/source/ir_uart.c` is the production driver, also compiled into the offline tests. It sends through the UART FIFO, waits for **LSR bit 6 (holding and shift registers empty)**, and immediately enables RX with one EFCR write. It does not reset RX between packets. Receive FIFO reads append to the existing byte queue. Overruns, invalid FIFO levels, I/O errors and TX timeouts stop the driver instead of silently reporting a successful transfer.

This removes IRU's fixed transmit-worker sleep and per-transfer transceiver sleep/wake sequence from emulator IR sessions. The original RL78 firmware and its protocol decisions remain unchanged. The lower-level I2C adapter uses the IPC layouts recovered from the installed IR module.

The console's `i2c::IR` port is full because the IR module already owns its connection. The app first makes a nonblocking lookup. On the observed port-full result D0401834, it uses Luma's supported ControlService operation to duplicate the existing client session handle and verifies its service name. This adds a reference to the existing session; the original handle stays in the IR module. The IRU transfer state must be idle before takeover. Automatic IRU sleep is disabled for the owned session and restored on exit. No kernel/system-module patch, process termination, or restart is used by the final driver.

Primary implementation reference: [LumaTeam ControlService.c](https://github.com/LumaTeam/Luma3DS/blob/cef6015b5d7005e51675855ff8b451299dcf5706/k11_extension/source/svc/ControlService.c), and the matching [custom SVC ABI](https://github.com/LumaTeam/Luma3DS/blob/cef6015b5d7005e51675855ff8b451299dcf5706/sysmodules/rosalina/source/csvc.s). The app checks that Luma's system-info extension is available before using its custom service call. Unsupported configurations return an error.

The captured IR power handler was executed offline to establish polarity: command 12h value 1 wakes this installed service; value 0 sleeps it. The driver also verifies that the UART and transceiver sleep bits are clear. The earlier 1.57 experiment used the opposite state value and is not a valid implementation of a continuously awake receiver.

The direct driver is used by emulator IR sessions. Passive SD recording, raw bridge operations, and PC-controlled local plans currently retain their existing IRU path; applying the direct transport to those paths is further work.

## Hardware evidence

- `diagnostics/v1.61-readiness-*`: successful takeover, receive-only check, and restore, with zero transmitted bytes.
- `diagnostics/v1.62-readiness-*`: installed 1.62 confirmed, and the same no-transmit check passed. SD image CRC 3001A297 matched the local 484008-byte image.
- `diagnostics/v1.62-live`: runtime counters reached 150 TX / 150 RX, then returned from IR. The exact saved recording contains session return AA. Its retained portion has 91 complete valid receive deliveries and no damaged delivery. Logging overflow discarded 294010 bytes, so the saved trace is not a complete 150-packet record.
- Retained 1.62 TEMT-to-RX-enable observations had median 104 us (range 102–367 us). These are the interval from observing transmitter-empty to completion of the RX-enable call, not total transmission duration or a direct optical measurement.
- `diagnostics/v1.63-install-*/recent-full-events.jsonl`: a recent partial range of the SD log includes another session return AA, speed context, and no trace-overflow event. Its retained turnaround samples have median 103 us and maximum 364 us. The partial file range is not evidence that every preceding session had no overflow.

The bit-level UART study and captured ARM send-worker study remain in the desktop lab. They motivated the change; successful physical registration is the new validation that was missing from the earlier offline-only claims.

## 1.63: audio, default speed and useful logs

- Startup selection is now **1×**, per the latest user instruction. D-pad speed choices remain ¼, ⅓, ½, 1, 2. IR sessions continue to use 1×.
- The actual RL78 TAU06 ISR is now scheduled independently of foreground waits. TS0/TT0 trigger-register reads return zero, as required by the CPU manual. This ports the tested PC fix for notes remaining active. The registered EEPROM is preserved.
- Speed events record `selected_speed`, index/label, `effective_speed`, `ir_realtime`, `actual_speed`, and virtual time. They are emitted at emulator startup, selection changes, IR mode changes, and every two seconds for measured speed. A measured value describes elapsed host versus virtual time, rather than simply echoing the requested selection.
- FIFO prefix diagnostics are coalesced per byte-driver delivery instead of logged on every small FIFO read. Original packet bytes and original-firmware receive events remain logged. This reduces the trace-buffer pressure seen during the successful 1.62 transfer.
- On-screen version, API version and boot checkpoint all use `app_version.h`.

Actual 1.63 log entries show selected/effective 1.0 and normal-screen measured rates around 0.97–1.03. This does not establish cycle accuracy or analog sound fidelity.

## Saved registration and Mii

A 65536-byte EEPROM was downloaded from the SD after the successful registration, with CRC32 **C36644B8** and SHA256 **74ad259575c54fa9d775bc2fd49d6473e2cca83844f2310a6cec6c127157308d**. It is in `diagnostics/v1.62-registered-save-*`, together with the fingerprint, a native desktop rendering and a read-only load report. The PC original-ROM harness loads that exact save and reaches the normal steps screen without changing the input image.

All eight 400-byte Mii frames were extracted using the original ROM's record reader. `native-mii-frames/import.json` references the exact binary banks and can be imported into the PC lab. PNG files are previews; the binary files preserve the native two-plane values exactly. The native record permutation is 0,1,6,7,4,5,2,3.

## Validation

- 20 bridge Python tests passed, including the native 3DS-engine adapter checks.
- Production UART C tests passed for 5–2048-byte sends, full 328-byte receive preservation across multiple FIFO reads, final-stop-bit timing, timeout, overrun, invalid FIFO levels, I/O failures, and ownership checks. AddressSanitizer/UBSan also passed.
- 3DS adapter tests cover the recovered IPC layouts, nonblocking lookup, port-full/Luma duplicate-handle path, name verification, ready-state gate, wake/restore and error rollback.
- Three timed original-ROM replay tests passed, including the exact captured damaged-frame counterexample and an intentionally slow receiver that must lose bytes.
- Two tests execute the captured ARM power handler and confirm real register writes for awake/sleep polarity.
- Full offline setup through the production UART C core passed 64 operations and 148 frames in each direction, followed by successful identity read and reset on disposable EEPROM copies. Neither a user's real Fit Meter nor a live save was reset by these tests.
- The audio regression checks the actual native sound callback returns to period 0, each tested note reaches an off event, and the 65-second minute/button-cadence run still passes.

Physical registration succeeded; factory-debug access on the user's real Fit Meter remains a separate, unverified operation. The standalone Y recorder and its existing files were not removed or repurposed.

Version 1.65 extends the direct UART backend to nonpassive computer-triggered plans. See PRESSURE_SENSOR.md for failed-operation evidence and pending hardware checks.
