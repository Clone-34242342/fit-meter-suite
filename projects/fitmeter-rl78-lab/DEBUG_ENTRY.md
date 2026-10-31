# Live-sensor debug entry: firmware-supported sequence

The original firmware reaches live-sensor routine D20E from protocol inputs without manually seeding debug state. This has also been reproduced with the actual 3DS C protocol core driving the emulator. It has not yet succeeded on physical hardware.

The crucial distinction is **role 3**, where we accept the meter's own 04/04 advertisement. Role 2, where the meter accepts our offer, uses a different request dispatch table. The earlier role-2 rejection was wrongly generalized to both peer roles.

| Step | Input or action | What original firmware establishes |
|---|---|---|
| 1 | Wait for `A5 00 84 01 04 04 cid crc` | The alternate offered ID is in F213 |
| 2 | Send `A5 cid 81 02 crc` | CA3B sets FC4B=3; CA38 copies the ID to FC4A |
| 3 | Receive the meter's F3 ready frame | Its original connection handler built this response |
| 4 | Send a data frame carrying `F4 FF 00 00` | C06B stores FC52=FF; C0EE stores FC4D=3 |
| 5 | Receive F2 | The meter is ready for the write payload |
| 6 | Send final F1 data with byte `58` | 6C1E XOR-decodes 58 to semantic F2 |
| 7 | Receive F3 | C408 copies F2 to FFB08 and sets FC49=DA at C47C |
| 8 | Firmware returns from the sync handler | 6805 recognizes DA, calls D0F9, and D133 calls D20E |

All frames have the actual IRC headers and CRC-8. The data-body length includes two expected-response bytes. The application selector is masked; the request and ACK bytes are not. The connection ID must come from the current advertisement, never from a saved example.

Role 1 (Wii U) and role 3 share the ordinary F4 request dispatch table at 31BA. Role 2 uses 316A and rejects an F4 request in its initial phase. Their later F1 paths converge at C408, which treats FF specially for roles 2/3, while role 1 follows ordinary application-write handling.

The executable evidence is `results/role3-debug-unseeded.annotated.txt`, `results/actual-3ds-core/annotated.txt`, and their event/report JSON files. Watch events identify the actual firmware instructions setting the prerequisites. Native virtual EEPROM also reproduces the debug exchange with the registered fixture and makes no EEPROM changes before stopping at D20E.

## Physical limit

The v1.20 hardware window recorded three CRC-valid advertisements, three five-byte acceptance sends, no valid F3, and no FF request or diagnostic payload. All three captured acceptance packets are accepted by the emulated C966 handler when its advertised ID is set to the matching captured value. See `results/hardware-v1.20-acceptance-replay.json`.

The remaining mismatch is at the physical transport/timing boundary, not an established failure of this byte sequence. Service send-completion events alone do not prove optical reception. v1.21 adds live receive-count polling because the variable-length receive event is signaled after an idle interval. Its physical result must be recorded separately; this change is not itself proof of successful connection.

## Virtual pairing, storage and erase

`virtual_suite.py` runs 15 storage checks. Native registration uses command 80, then the original post-session application code in explicit sync UI context F479=13. The next emulator instance reads back the exact nine-byte fixture identity, including the finalized ninth byte. That is stronger than an ACK or in-session read alone.

The standalone application command F0 with a semantic zero byte (wire AA), followed by disconnect and native post-session processing in UI context 13, takes an erase path. Its 511 page writes fill 0000..FF7F with FF and preserve the final 128 bytes FF80..FFFF. A separate flag write precedes those page writes. This was tested only against deliberately dirty synthetic EEPROM images. Accessibility of this UI context on every real-meter screen is not established.

Standalone application F0 is distinct from diagnostic subcommand F0 under FF. The 3DS sensor test sends only FF/F2; it does not send the standalone erase command or factory storage selectors.

Step command 06 returns a raw response in the virtual transport test. Its history/RAM state is incomplete, so neither a meaningful synthetic step count nor the user's real step history has been validated.


### LCD/PWM debugger update

`emulator_window.py` now displays original firmware LCD command/data output, including
`Ver Sep 27 2012` and sensor fields. Inspect-RAM mode is explicit because board startup
and LCD power initialization are incomplete. Sensor values are not validated readings.
Sound playback synthesizes native PWM settings with a provisional 8 MHz timer clock;
preview duration is host-selected, not recovered melody timing. See README for exact
boundaries and tests. Function 851B is LCD control, correcting its previous audio label.


### Interactive normal UI and virtual-console controls

The GUI now defaults to normal tasks without diagnostic entry. Native UI mode 18
wakes to mode 6 (unregistered) or 9 (registered) after the original center-hold event.
Center is FFF02.6; earlier GUI binding was wrong. Factory and live-sensor modes are
explicit selector choices. Virtual-console controls execute registration finalization
and independent identity readback, native erase with exact range verification, and
snapshot restore. Personalized game assets remain absent. See current README for
the focused scheduler, synthetic peripherals and sound timing boundaries.


### Game setup and pacing update

Normal pairing now sends genuine common, English and sound assets plus sample
Mii images from the game, via the actual protocol core. ACK-only verification
missed corruption from 255-byte writes; complete 509-byte storage segments fix it.
Fresh native reads verify 11 records, and the rendered Mii bitmap matches the game.
Native 54D6 preference loading fixes selection of the otherwise-empty Mii slot.
F1/F2 are explicit fake-peer buttons; a separate 3DS panel runs bounded buffered
plans only on user clicks. Physical IR remains unverified. One monotonic clock
replaces the old multiplying timer chains; 1×/½×/¼× are available.

## Exact-length transport follow-up

Bridge 1.23 is running on the physical 3DS, with exact bootstrap reception and
microsecond timing checkpoints. Physical handshake is still unverified. The new
`test_handshake_windows.py` catches a missing condition in older offline tests:
valid acceptance bytes are rejected by original firmware after the advertised ID
expires. See `results/handshake-window-report.json` and the adjacent bridge
`diagnostics/HANDSHAKE_V1_23.md`. The fault model advances native receive windows;
it does not claim a calibrated millisecond or optical simulation.
