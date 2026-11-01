# Custom code loading investigation

The PC emulator has a **Hello World — offline RAM code** button beside its
virtual debug buttons. Select **Virtual meter (offline)** and **Normal meter**.
Click it after startup; use **Restart meter** to return to normal firmware.
The button is disabled for the physical 3DS target.

This is an original 626-byte RL78 program with original small bitmap lettering.
`build_hello.py` emits its instruction bytes and `hello_payload.h` reproducibly.
It runs at RAM FFB08, calls the original ROM's LCD command driver 8204 and data
driver 826D, and pauses at FFBDA. The host LCD widget decodes the resulting SPI
bytes; it does not draw a replacement Hello World image. Scheduled firmware
interrupts are suspended during this debugger takeover. This demonstrates custom
RAM execution and display output in the emulator, not a complete new firmware,
physical-board verification, or an IR-only exploit. Restart discards this RAM.

`test_ram_hello.py` checks instruction execution in RAM, calls into both native
LCD loops, 151 illuminated pixels in the intended row, unchanged ROM hash and no
EEPROM writes during the payload. The UI was also tested by clicking the button
and checking that selecting the physical target disables it.

## IR findings, November 1, 2026

The original diagnostic FF write handler at C408 derives a payload length and
calls memcpy at C46D with destination RAM FFB08. Offline, CRC-valid role-3
exchanges with payload lengths 1 through 512 reach that copy. At 384 bytes, the
copy reaches FFC87 and protocol fields such as the session ID and role change.
At 512 bytes it reaches FFD07. (Addresses here include the native RAM prefix F.)
This is a candidate memory-corruption path, not demonstrated arbitrary execution.
The modeled receive boundary still substitutes for the physical UART driver.
The source/destination regions can overlap; a length-controlled copy is not proof
that every destination byte is independently controllable.

`ir_write_audit.py --output DIRECTORY` reproduces this bounded offline check
against the hash-verified original firmware. It never opens a network connection,
loads a private save, or accesses a physical device. The raw evidence stays in a
local diagnostics directory. No physical IR packet was sent in this investigation.

The missing piece is a firmware-controlled transfer of execution into supplied
RAM code. None has been demonstrated. The existing diagnostic selectors F0/F1/F2
choose built-in functions; unrecognized selectors enter a stop loop, not a custom
entry point. The Hello World button deliberately uses an explicit debugger loader
instead of presenting a host-injected PC change as an IR exploit.

## Storage and RAM

The firmware accesses its separate nonvolatile EEPROM through the storage bus.
EEPROM can hold code bytes as data, but no direct CPU instruction-fetch mapping
or custom-code loader has been established for it. A loader could copy EEPROM
content to executable RAM if we obtain execution control. The Renesas RL78/G13
hardware manual R01UH0146 Rev.3.80 states that instructions may execute from RAM
apart from the general-purpose register area. This is CPU capability, not proof
that a specific board/IR path has been verified.

Removing the battery clears volatile state but does not erase EEPROM; calibration,
registration and history writes can persist. The custom Hello World program makes
no storage writes. Native startup preceding it may perform ordinary clock/history
bookkeeping. The emulator's save file remains the normal virtual EEPROM.

## Ball plan

An original offline PC Ball recreation is available; see [BALL.md](../BALL.md).
A native RL78 Ball payload remains unimplemented. Requested controls are left/right
for hand position and center for sleep/wake. Its awake input loop should sample
independently of the stock pedometer's button debounce/power policy. No real-board
polling rate is claimed. Proving an IR-only Hello World takes priority over game
implementation; the debugger demonstration is not a substitute for that proof.
