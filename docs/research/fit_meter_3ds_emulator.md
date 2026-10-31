# Fit Meter firmware emulator on Nintendo 3DS — 2026-10-30

The 1.58 build includes the GNU RL78 engine and executes the user's original
65,536-byte firmware. Its CRC32 is `a732b424`; SHA-256 is
`8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6`.
Firmware is uploaded separately to `sd:/3ds/fitmeterbridge/Fit Meter (World).bin`;
it is not included in a public source distribution.

X toggles emulation. Y/B/A are left/center/right, including held input.
The default pacing is 0.25 speed. The LCD uses a 360×240 image, preserving its
96×64 aspect ratio. Hold B to wake the meter. While emulating, SELECT, START and
D-pad bridge shortcuts are disabled, and a pending shutdown timer is suspended.
X stops the worker and saves `emulated-meter.eeprom.bin`. Initial state was copied
from the user's PC emulator, including its Little Mac/text assets. This is an
emulated EEPROM, not a fresh physical-device dump.

This is a focused post-startup firmware harness with modeled peripherals, not a
cycle-accurate RL78 board. Sensor data is synthetic. The firmware constructs and
parses IR packets; byte-driver hooks call the 3DS IRU hardware. Physical two-way GamePad communication and multiple registration asset writes
have been observed; complete successful registration has not been established. Baud rate remains the hardware
rate independently of UI pacing.

## LCD and audio corrections

The original desktop GUI defaulted to inspecting LCD RAM even while the modeled
controller was off. That hid an incomplete wake model. The 3DS renderer respects
controller power and therefore originally displayed a blank panel. The board
adapter now completes a native LCD wake request (RAM FF810=1) through the ROM's
8505 routine, which emits E1 AF. This explicitly models the missing clock-ready
stage associated with ROM 035B–0364; it does not claim that the entire RTC/clock
interrupt has been emulated. A desktop replay of the ported engine verified a
native display-on command and 967 visible pixels after the timeout returned to
the normal screen. A full RTC-ISR experiment was not retained because it changed
button scheduling without passing the existing connection test.

Both screens render into the current backbuffer, then flush, swap and wait for
VBlank. The desktop engine's stdout line buffering was removed: buffered bottom
screen text could otherwise flush after selecting the top screen and paint it
yellow. Each normal top-screen redraw resets its console colors.

The Luma dump crash_dump_00000002.dmp was recovered through the bridge. Its code
bytes identify the audio DSP channel-state reader (the saved 1.38 ELF is shifted
by 0x48 from the crashed build in this region). The faulting write was a stack
push into unmapped memory. An extra ndspInit reference in the emulator lacked a
matching exit before homebrew relaunch. Version 1.40 balances this reference and
joins the DSP service before freeing its resources. This is the identified
lifecycle defect and a plausible explanation of the dump; continued use is
needed to establish that all crash causes are fixed.

## Wireless diagnostics

Existing passive recordings remain intact. Emulator events append to
`sd:/3ds/fitmeterbridge/emulator.log`. Bridge RPCs `emulator_status`,
`emulator_log`, and `emulator_lcd` expose runtime counters, the log tail, and
96×64 grayscale pixels. `crash_list` and `crash_read` retrieve saved ARM11 Luma
dumps without FTP when the bridge is running. A crashed application cannot serve
network requests until relaunched. Luma must first save the exception dump.

ROM and initial EEPROM uploads are bounded to 65,536 bytes, verified after
reading back from SD, and committed only after CRC verification. The initial
EEPROM upload refuses to replace an existing saved EEPROM.

## Validation after the LCD wake fix

Version 1.44 was observed running on the user's 3DS with LCD enabled and 1,608
non-background native LCD pixels captured through emulator_lcd. The user reported
that the display was working, then reported lag. The saved Luma dump list remained
at the same three files through the later updates; this does not prove that no
unsaved exception occurred. Status round trips during active emulation were about
160–190 ms before optimization. Version 1.45 was uploaded after the user explicitly confirmed readiness. It renders only when the LCD changes or the
status needs refreshing; caches bottom-screen text; decodes 6,144 source pixels
rather than decoding 86,400 destination pixels; and pumps audio independently
of screen changes. The scaler's mapping was checked for every output coordinate.

The port-adapter regression test (`computer/test_3ds_engine.py`) passed: native
button handling, LCD power-on and visible pixels, advertisements, connection
timeout, return to normal, and buzzer commands. It uses a timeout-only fake
byte driver and does not establish physical IR compatibility.

Physical version 1.45 check: six emulator-status round trips had a median of
17.32 ms (range 9.95–71.85 ms). These measure network/control responsiveness, not button-to-photon
latency. LCD power was enabled, the engine advanced, and the same three saved
Luma dumps were listed. Button feel and sustained IR success remain separate
hardware observations. The app was left running for the user.

## Live speed selector (1.46)

While emulating, D-pad left/right cycles 1/4x, 1/3x, 1/2x, 1x and 2x, with
wraparound. The selected multiplier appears on the bottom screen. D-pad down/up,
SELECT and START remain disabled in emulator mode. Y/B/A retain their meter
button mappings. Default speed after application launch is 1/4x; the choice
survives X toggling emulation during that application session.

The worker owns its pacing anchors and adopts speed requests at its next yield,
reanchoring current virtual time to current host time. This avoids a time jump or
catch-up burst after changing speed. Speed changes are recorded in emulator.log
and status includes speed, speed_index and speed_label. The host emulator_speed
RPC uses indices 0..4 in the same order. Hardware IR baud is unchanged.

The pacing regression checks all five ratios and changes at a large existing
virtual timestamp. The ported engine's native button/LCD/timeout regression and
the eight bridge tests passed before upload.

The 1.46 hardware check measured 1/4x=0.250, 1/3x=0.343, and 1/2x=0.500 virtual seconds per wall second in short samples. The device disconnected during the subsequent 1x check; 1x/2x hardware validation was not completed. A mandatory short worker yield has been prepared so an overloaded fast profile cannot rely solely on pacing sleeps to give the UI/network thread CPU time. The cause of the disconnection is not yet established.

The user subsequently reported that it seemed good. No further upload was made. Installed version remains 1.46; the uninstalled fairness candidate is preserved separately in experimental/pacing-fairness.

## New 3DS CPU mode default (1.48)

The application defaults to New 3DS high CPU clock and L2 cache enabled, using
libctru osSetSpeedupEnable(true) and a strong __ctru_speedup default so libctru
also restores the setting after HOME/sleep transitions. On detected New 3DS
hardware, PTMSYSM_ConfigureNew3DSCPU(3) is explicitly checked; status reports
new3ds, cpu_speedup_enabled and cpu_speedup_result, and the bottom screen shows
whether the request succeeded. The SDK defines bit 0 as higher CPU clock and
bit 1 as L2 cache. The virtual Fit Meter still defaults to 1/4x on app launch,
and its D-pad speed selector is retained. svcGetSystemTick uses the fixed system
clock defined by the SDK, independently of this CPU-clock mode.

## Physical GamePad exchange observed on 1.48

The user reported the GamePad displayed Transmitting and then failed. Saved
emulator/bridge logs show native connected=1, connection_id=18, role=1, two
receive batches, and a constructed final identity-data response
`a5120c0010f10935778aa9ee2ff6aa6f`. The IR completion event signaled, but the
subsequent hardware-error query returned 0x100; the adapter then stopped with
physical_ir_send_failed. Fifteen incoming bytes remained queued at that send.
The previous tx-enter and failed tx-enter checkpoints were separated by 3,962 ms.
Emulator speed was 1/4x. These observations establish bidirectional progress
through the connection phase and into an identity reply attempt, not successful
sync or proof that the GamePad received the reply. The meaning of error bit
0x100 is unresolved. Slowed protocol timing is a plausible contributor and
should be isolated from presentation speed before drawing an optical conclusion.
The 8 KiB emulator log tail does not retain the earlier receive hex for this
session because timer-interrupt logging filled it; full saved-log retrieval is
a remaining diagnostics improvement. No new IR test or update was started.

## IR real-time clock and error recovery (1.49)

Native connection entry (C966/67FF) switches pacing to 1x regardless of the selected
speed. Session return at 6802 and deferred-task completion restore the selected
speed with fresh anchors, avoiding catch-up bursts or stale time offsets. Real
receive waits advance native timer ISR time under the same 1x clock, so blocked
receive time is not stretched again by a slow UI profile. Status now exposes
ir_realtime, effective_speed and a measured actual_speed.

Timing-critical native events and IRU checkpoints are buffered in up to 512 KiB
of RAM during IR, then flushed after the session. Entries include wall_ms using
the 3DS system-time epoch, distinct from firmware virtual_ms. Overflow is
explicitly reported. Repetitive timer/zero-UI events are filtered. The new
emulator_log_info/read RPCs retrieve older saved logs beyond the former 8 KiB
tail; whole-log reads are refused during an IR session.

A pre-send GetErrorStatus snapshot is taken after stopping receive and compared
with the post-send status. Pre-existing bits no longer cause an automatic new
transmit-failure diagnosis. Newly appearing bits are still logged and reported.
This does not establish the undocumented meaning of 0x100, nor prove that a
send with an unchanged bit succeeded optically. The original native send routine
675D has no checked transport result in this model: failed physical sends are
now recorded as packet-loss events and let native ACK/retry/timeout handling
continue, instead of killing the emulator. The earlier claim that an additional
3DS timeout sequence was absent was superseded by the user's report that waiting
longer did reach it; slowing that sequence was the problem under investigation.

Offline checks passed for all five pacing ratios, IR selecting 1x from every
profile, stale versus newly appearing status bits, native LCD/buttons, timeout
and failure UI, and injected repeated physical-send failures. Eight bridge tests
also passed. Physical successful sync/deletion remain unverified; no reset or
pairing command was sent by the agent during installation.

Raw variable receive transfers can signal both ordinary idle completions and
errors; GetErrorStatus is part of that shared receive/send service state:
https://www.3dbrew.org/wiki/IRU:StartRecvTransfer

Hardware startup verification: version 1.49 reconnected with New 3DS CPU/L2
enabled. Selected and measured speed both reported 0.250 outside an IR session;
LCD output was enabled and the engine remained active. The user was told the
build was ready. A physical IR session under the new timing policy has not yet
been confirmed in these installation checks.

The recovered last old session contains 106 advertisements, zero received
packet batches, and native session return E1, followed by continued operation.
That session did not reach a confirmed reset command. The particular earlier
delete action cannot be uniquely identified from the unannotated old log tail.

## Factory-save restart freeze (1.50–1.51)

The erased save was downloaded from the user's SD and independently verified as
65,536 FF bytes (CRC32 DEAB7E4E). After a restart, the old focused startup fixture
forced UI mode 18 (normal sleep), followed by normal profile modes 6/19. Those
screens attempted to use the just-erased graphics/sound data. The observed freeze
was a still-running CPU waiting at 67EE for sound completion, with a constant
PWM period of 384 and duty 382 and no IR packets sent. It was stopped remotely;
the 3DS UI/network remained responsive and no new saved Luma dump appeared.

1.51 preserves the native initialization UI decision for the factory state,
using the same nonzero initialization flag that ROM 7959 uses to select UI mode
2. It also executes the original LCD startup routine at 8403, omitted by the old
post-startup fixture. Initialized images retain the previous normal sleep/wake
fixture. Thus this corrects the erased-image branch without claiming to replace
the entire boot harness. Original firmware still draws the factory GamePad/meter
pairing graphic; no host text or imported profile fabricates that screen.

The original FF save and the subsequent pre-fix saved image (CRC A40F3C98) both
replayed offline as native modes 2 -> 3 -> 4 -> 2: registration prompt,
connecting, timeout/error, return to registration. Both emitted advertisements
and no erased-data buzzer sequence. The factory LCD was enabled with 766 visible
pixels. The existing registered-image test and repeated TX-loss test also passed.
Sound output now rejects frequencies above Nyquist and removes square-wave DC
offset to avoid alias tones from invalid/high-frequency PWM values.

Read-only emulator_save_info/read RPCs (43/42) retrieve the stopped emulator's
saved EEPROM with size/CRC verification. The erased and pre-fix copies are kept
under diagnostics/post-wiiu-delete. No profile was restored onto the console.

## First registration progresses to clock transfer (1.51–1.52)

The latest trace supersedes the earlier no-reply observation: Wii U accepted the
advertisement, read the erased identity, acknowledged its reply, and issued SAMU
81 (clock settings). The captured clock-data delivery was only the trailing
fragment d5d8d0da6eb4e4; the GamePad then repeated its clock command after roughly
one second. Native session result E4 followed. There was no completed registration.
A 0x100 status appeared after the identity reply, but subsequent GamePad ACK and
clock-write traffic show that this status alone did not prove the identity reply
was lost.

The ACK send path took about 10 ms to return to receive in this trace. 1.52 polls
IRU GetSendState (command 8: zero while sending, one otherwise) with a bounded
one-second deadline and immediately re-arms RX before diagnostic queries. The
completion event remains a fallback if state polling is unavailable. Command 4
WaitSendTransfer is still avoided because of the earlier physical sysmodule crash.
The engine worker temporarily increases its scheduler priority by one during IR,
then restores it afterward, so rendering is less likely to delay response handling.

This is a targeted test of the observed truncated-packet failure, not proof of a
successful hardware fix. The factory and registered-image offline regressions
and eight bridge tests passed. Physical retest is required. Semantics source:
https://www.3dbrew.org/wiki/IRU:GetSendState

## Version 1.53 rollback and live debugger check

Version 1.52's GetSendState-based receive restart failed on hardware: receive
start returned an error immediately after transmitting. That optimization and
the temporary priority boost were reverted in 1.53. Its ARM text section matches
1.51 byte for byte; the earlier 1.52 notes describe a failed experiment.

On October 30, Luma GDB became reachable on 192.168.1.101. Extended-remote process
listing identified PID 75 as the bridge; symbols resolved its emulator worker
into emu_engine_yield. A second brief attachment read runtime globals and saved
the emulated address range F0000–FFFFF to diagnostics/luma-live-20261030. Both
attachments detached cleanly. No physical IR test was started.

The latest saved trace (diagnostics/latest-review-20261030-191708) shows session
0x13 completing identity, clock write, and multiple asset transfers. Asset
command 82 bank 0x25 then receives 515 bytes beginning 42 00 00 07 F0, without
the expected A5 13 prefix. No ACK follows; the GamePad repeats the write request
about one second later and the firmware returns E4. Session 0x12 also fails on
a headerless data fragment, earlier at bank 0x23. Packet-start loss is observed;
its cause is not established. A CPU snapshot after failure cannot recover
bytes that were never captured.

## Version 1.54 receive-boundary diagnostics

Adds iru_rx_chunk events when IRU_WaitRecvTransfer supplies bytes from shared
memory. Each event records receive-arm generation, previous consumed count,
driver byte count, queue occupancy before collection, first sixteen raw bytes,
and microseconds since receive was armed. These precede queue copying and
firmware parsing, so a missing prefix can be localized to this boundary. No
GetSendState polling or new IR service commands were added. The 1.53 transport
sequence and firmware are retained. Events buffer in RAM during IR sessions.

Build completed; eight bridge tests and both native firmware adapter tests passed.
Those tests do not verify real hardware timing or successful registration.

### First 1.54 hardware attempt

One version 1.54 attempt was observed live. Identity and clock were accepted.
Asset 82 bank 00 (436 bytes) and bank 01 (372 bytes) were ACKed.
After bank 02 request and F2 ACK, IRU supplied 323 bytes whose raw shared-memory
prefix was 7414aaaaaaaaaaaaaaaaaaaaaaaaaaaa. The earlier complete bank 02
frame was 328 bytes with an A5 header. The queue was empty before collection;
seen_before=0; receive generation=21; receive arm age=31682 us.
The injected firmware bytes have exactly the same prefix as shared memory.
This rules out the queue/parser stripping the header in this event; it does
not establish whether IRU started too late, the receiver decoded noise,
or another lower-level receive defect occurred. No new TX error was reported.
GamePad repeated the bank 02 request ~976ms later; firmware returned E4.
No subsequent test was requested or initiated.

## Version 1.55 receive turnaround correction

Read-only GDB inspection of the installed IR sysmodule established the busy
state gate and one-byte result reply (see diagnostics/ir-sysmodule/findings.txt
for addresses). The earlier interpretation of 0x100 as a hardware error bit
was incorrect: only the low byte of that IPC reply is written by the service.

After the send event, RX is now armed before logging and status queries.
The service signals that event just before returning to ready; a specific
C8A10FF0 busy response is retried for at most five milliseconds with 100us
sleeps. Other errors are returned directly. Command8 polling and command4
remain unused. Status is masked to a byte and logged as an observation after
RX is armed, since the shared status may already describe a receive operation.
It is no longer treated as a new TX error bitmask. Logs retain raw RX prefixes
and add TX-to-RX interval and busy-retry counts. Default speed remains 1/4x.

Build, eight bridge tests, two native adapter tests, and the four C wait/count/
receive/pacing checks passed. Physical registration remains unverified.

## Version 1.56 clock and scheduler correction

See [clock audit](fit_meter_clock_timing.md) for Renesas manual references, ROM clock
settings, known limits and the65s validation report. Original interval ISR38
now drives buttons/UI/animation/housekeeping/minutes at native rates. Duplicate
manual calls were removed; skipped main14F7/15CC restored. TAU06 delays and
sound pitch use the selected clock/prescaler. RTC sync is the configured0.5s
event from its actual start. Default1/4 selection remains;1x should be used
to judge this corrected model against hardware. Real-time IR override remains.
The out-of-ROM main-call trampoline prevents intercepting real ROM1000 math.
Physical registration remains unverified. The separate PC lab still has its
previous scheduler; offline tests here compile the actual3DS engine on Linux.

### Version1.56 failed registration review

Version1.56 hardware review: three logged connection windows.

1. Quarter-selected attempt:106 advertisements, no RX, return E1.
   Native deadline3.009s; radio interval5.362s wall time. Thus the UI
   scheduler correction does not make blocking IR replay wall time exact.
2. After speed changed to1x:13 TX,14 RX, return E4. Identity accepted,
   clock accepted, asset82 banks00/01/02 accepted. Bank03 should have a
   328-byte frame; raw driver delivers325 bytes beginning6a0ae82855aa...,
   without A513 header. Queue empty before collection; generation132;
   arm age33033us. Same damaged prefix reaches the firmware. GamePad
   repeats bank03 request ~976ms later, then firmware exits E4.
   Median TX-to-RX9.757ms: pre-query rearm did not remove the ~10ms
   send-completion delay. Clock changes did not solve reception.
3.106 more advertisements and two RX deliveries at the beginning.
   The driver ring contained15 bytes, armed5.203s earlier: previous
   bank03 request plus A513810F20 (a previous-session handshake message).
   These were delivered before any fresh acceptance; no fresh handshake
   completes. Returns E1. Idle RX/queue state carries across sessions;
   need explicit preservation/logging/discard at session boundaries.

App remained active and progressing at1x after review; no service wait failures
or TX timeouts, ring/queue drops, or reported crash were observed in status.
No additional IR tests or software changes were initiated by this review.

## Version1.57 retry boundaries and session-awake experiment

Confirmed bug: in1.56, after the native session returned, hardware RX remained
armed through idle and preserved previous-session frames. The next attempt
received a15-byte old request/handshake chunk from a receiver armed5.203s ago.
The transport now gets explicit runtime callbacks at the beginning and end
of a native IR session. It stops and drains RX, logs raw driver prefixes,
logs the discarded queue byte count, then clears queue/head/seen. A repeated
mode notification within a session does not discard in-progress packets.
The native firmware, ROM, EEPROM profile, and 1.56 clock model are retained.

A separate reception experiment keeps the transceiver awake during each
session. While idle, issue IRU command12h with0 (wake), then11h with0
(disable automatic sleep transitions). After session exit or preparation
failure, restore11h=1 and12h=1. Service code inspection confirms the mode
check at10B85C and wake/sleep handlers at10BDE8,10733C,108C00. This removes
automatic sleep/wake transactions between transfers; improvement in packet
reception or TX-to-RX latency is not established before a real test. The
existing send-completion event wait and bounded busy retry remain unchanged.
No IR sysmodule patches, command4 cancellation, or command8 polling are used.

Command references (primary reverse-engineering documentation):
https://www.3dbrew.org/wiki/IRU:SetSleepModeActive
https://www.3dbrew.org/wiki/IRU:SetSleepModeState

New RPC ir_preflight (44), allowed only outside emulation with RX idle,
exercises wake/auto-sleep, RX arm/stop, and restores normal sleep without
transmitting. It reports each operation result and transmitted=false.
The host must use the updated bridge_host.py to expose/decode that RPC.

Boundary regression tests replay15 stale bytes in the ring, verify drain and
clear before the next session, preserve a live partial frame on duplicate
notifications, clear late bytes on exit, and restore sleep after stop/wake/
auto-mode failures. Existing clock and original-ROM tests also remain in use.
Additional1.56 traces were saved under diagnostics/v1.56-extra-20261030-193915;
the last selection was1/4 according to the user. One reaches bank2C before
a damaged continuation; the other failures are bank03 and bank21.

Installation1.57 confirmed on the console. The non-transmitting preflight
returned0 for session preparation, RX start, RX stop and sleep restoration,
with transmitted=false. Emulator reopened at default1/4; no active IR session
was initiated. All eight bridge tests, both original-ROM/clock tests, and six
C policy/clock checks passed. Current EEPROM was backed up and CRC-verified
before upload (2fe6d516). Physical registration remains to be tested.

## Version1.58 rollback of the session-awake experiment

1.57 regressed hardware communication: console counters show485 transmitted
advertisements and zero received bytes. Its service preflight had passed,
which only established command acceptance/RX lifecycle, not working radio
communication. The session-awake experiment is rejected on that evidence.
See diagnostics/v1.57-regression-20261030-194309.

1.58 removes both sleep-mode commands from the session boundary policy.
IRU's default automatic wake/sleep behavior from1.56 is restored; no explicit
11h/12h power commands remain in the app. The independently confirmed stale
packet fix remains: stop/drain/log/discard only at session entry and exit.
Repeated entry notifications preserve live packet fragments. The1.56 clock
model and transport event wait/rearm sequence remain unchanged.

The simplified boundary regression passes stale-ring, partial-current-frame,
exit-clear and stop-failure cases. ARM build passes. Command44 now exercises
only boundary clear and receive start/stop; its restore field reports the
end-boundary result. It no longer tests power settings. Neither a successful
preflight nor a build proves that a physical handshake has been recovered.
