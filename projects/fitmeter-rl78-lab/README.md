# World's First Fit Meter emulator

Designed and developed with ❤️ by little_mac
> **Release status:** See the [suite README](../../README.md) for current support, security limits and packaging. The detailed chronology below includes superseded experiments. Personal capture assets are omitted.

# Fit Meter RL78 execution lab

This lab executes original instructions from the user's 64 KiB Fit Meter firmware using GNU's RL78 CPU execution engine and instruction decoder. It runs on the computer, opens no network connection, sends no physical IR, and does not modify or deploy the 3DS app. The original firmware is supplied by path; no ROM image is bundled here.

**Result:** an unseeded role-3 exchange now reaches live-sensor debug at D20E. The actual 3DS protocol C code also completes this exchange against the firmware. Accepting the meter's own 04/04 advertisement selects role 3; making the meter accept our offer selects role 2. The earlier rejection finding applied to role 2 only and was wrongly generalized to all peer sessions. Physical IR connection is still unverified.

The upgraded lab also supports persistent virtual EEPROM at the SPI transaction boundary, registration with post-session finalization and fresh-run identity readback, synthetic step-command transport, and a conditional native erase experiment that preserves the last 128-byte page.

## Run

```sh
make
python3 replay.py
```

`replay.py` defaults to the user's original ROM location. For another copy, pass `--firmware /path/to/firmware.bin`. It verifies SHA-256 `8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6` before using these address-specific scenarios. A C compiler, make, and Python 3 are sufficient; no downloaded runtime dependencies are required. CPU code is GPL-3.0-or-later; see COPYING and provenance.json.

The saved run contains 34 checks covering 40 single-bit-corrupted acceptance frames and every nonzero current Wii U connection ID, plus peer roles, malformed headers, conditional debug entry and reset boot. The same suite passed with AddressSanitizer and UndefinedBehaviorSanitizer. Runtime fixtures and expected output frames are independently constructed in Python; framing, CRC checks, outgoing frame CRC generation, dispatch decisions, payload XOR and memory copies execute in the firmware.

## What was established

| Observation | Firmware execution evidence |
|---|---|
| A correct acceptance for the current Wii U ID establishes role 1 and produces F3 | `results/wiiu-accept.events.jsonl` and instruction trace |
| Acceptance of the alternate advertised ID establishes role 3 | `results/peer-id-accept.events.jsonl` |
| A `01 04 04 cid` offer establishes role 2 and sets application state 4 | `results/peer-offer.events.jsonl` |
| Bare `02`, an extra Wii U control wrapper, foreign IDs and CRC corruption are rejected | Regression report and corresponding event files |
| An immediate F4 FF request after the meter accepts our offer (role 2) returns E4 and never consumes the proposed data payload | `results/peer-ff-request-rejected.annotated.txt` |
| Sending peer F3 advances the meter into requesting identity with F4 00 0000 | `results/peer-ready-advances.events.jsonl` |
| Given explicitly seeded peer/write/FF prerequisites, data byte 58 is XOR-decoded to F2, copied to FFB08, acknowledged with F3, returns DA, and reaches D20E via the original caller and diagnostic dispatcher | `results/seeded-debug-live-sensor.annotated.txt` |
| Changing role to 1, removing FF, removing write state, or breaking CRC prevents that seeded path | Regression report and negative-control traces |
| Diagnostic F0 goes toward storage writes; F1 goes to factory loop; F2 goes to live sensors; unknown values execute STOP | `results/dispatch-*.events.jsonl` |

The earlier seeded trace remains a conditional unit fixture. **It is no longer the strongest evidence:** `results/role3-debug-unseeded.events.jsonl` and the annotated trace show the firmware itself assigning role 3 at CA3B, command FF at C06B, and write phase 3 at C0EE from incoming frames. No debug RAM state is preset in this scenario. `results/actual-3ds-core/report.json` verifies the exchange using the existing 3DS C protocol implementation.

Role 1 and role 3 use dispatch table 31BA; role 2 uses 316A. In state zero, F4 routes to C063 for roles 1/3 but is absent for role 2. After the FF request, state 3 accepts F1 through C408. Role 3 then takes the FF special branch while role 1 uses ordinary application writes. The machine-readable tables are in `results/dispatch-tables.json`.
The normal acceptance routine consults the supplied current ID and CRC without an EEPROM identity/key read. This conclusion covers that routine only, not all pairing or application behavior.

## Execution boundaries and limitations

The CPU engine and decoder execute instruction semantics; this is not C pseudocode standing in for the handshake. The following hardware boundaries are deliberately modeled, with an event for every substitution:

| Address | Substitution |
|---|---|
| 666C | Inject queued received bytes and report receive success or timeout |
| 675D | Capture the firmware-generated outgoing byte buffer |
| 0E17, 6CB2 | Complete timer/background waits without real time passing |
| 0CE0 | Complete watchdog service |
| 3F57 | Default fixtures supply record 98 only; virtual EEPROM mode executes this routine |
| 570F | Optional virtual EEPROM read/write transactions; native record/page code executes |
| D20E, D143 | Stop at live-sensor or factory entry |
| 3D11 | Default fixtures stop; virtual EEPROM mode executes record writes |
| 851B | Post-session experiments stub display control |

Focused scenarios initialize the ROM's data section exactly as startup copies it, then set documented function-entry/caller state. They do not run the whole OS/UI to that point. Incoming queue placement, packet boundaries, and receive success are assumptions at the byte-driver boundary. No pulse decoder, calibrated physical SIR timing, complete interrupt scheduling, complete sensor model is established; the debugger now has the focused LCD bus model described below. Virtual EEPROM is available as a transaction-level model. Delay argument 5 is observed, but its real time unit is not calibrated here. GNU's stock synthetic TM00 interrupt is disabled because it is not a verified Fit Meter timer model.

`boot` executes from the real reset vector 0446 without hardware hooks. A 20-million-instruction run executes startup and reaches 0E20/0E23 waiting on flag FF5DC, which requires an unmodeled timer interrupt. This is useful progress but **not a complete booting Fit Meter board emulator**. The optional `boot-timer` scenario injects synthetic events through ROM vector 0046 -> 0384 when the delay loop is waiting. It executes the original interrupt prologue, counter decrement, flag update and RETI, completing the first boot-time delay after ten events. It then stops after a bounded total of 32 events in a later wait. This is an event-driven experiment, not calibrated timer hardware: it does not establish oscillator rate, mask/priority semantics or complete peripheral scheduling. Completion flags are written by the firmware ISR, not forced by the harness. The next peripheral work must derive real timer scheduling from the firmware's peripheral configuration.

## Wii U header clarification

The WUT `nsysccr/irda.h` supplied by the user distinguishes the Wii U-to-GamePad control request (`command`, request size, data) from an optical IRC packet. Its small/large packet structures include A5 magic, session ID, length and receive-size fields. WUT documents that the GamePad fills in the session ID before transmission. The 3DS's raw IR path must supply the complete actual IRC frame and CRC, rather than prepend a Wii U service-control request. The original meter firmware accepts the full IRC frame and rejects the wrapper in the saved fixture.

Source: https://github.com/devkitPro/wut/blob/2c98cc91aa02e676b479a37699eed617d9f7b7c6/include/nsysccr/irda.h . The generated documentation URL returned HTTP 403 in this environment; the corresponding source was read instead. This header does not establish physical compatibility or correct turnaround timing on its own.

## Individual traces

```sh
./fitmeter-lab --firmware '/path/to/Fit Meter (World).bin' \
  --scenario connection --rx a5118102d5 \
  --trace /tmp/connection.jsonl --instructions
```

The focused connection fixture seeds current Wii U ID 11 and alternate peer ID 22; the meter's full session startup increments the first before advertising. These are test seeds, not fixed IDs for physical use. All numbers passed to `--write` are hexadecimal and restricted to the data/SFR address space. `--subcommand` accepts normal C numeric syntax, such as 0xf2. Runs are instruction-bounded. Default fixtures stop at factory/storage entry; optional virtual EEPROM tests execute writes against synthetic local files only.

`annotate.py` renders a trace using a separately generated GNU objdump listing. Both JSONL register/write traces and short event logs are saved. Addresses in JSON are decimal; annotated files use hexadecimal. See `results/report.json` for assertions and limitations.

## Upgraded offline experiments

```sh
python3 bridge_replay.py
python3 virtual_suite.py
```

The first command compiles the actual adjacent 3DS protocol source into a temporary native library and connects its send/receive callbacks to the emulator's interactive byte boundary. Its temporary library is removed afterward. The second runs 15 persistent-storage checks and saves synthetic before/after images and change reports under `results/virtual-meter/`. It never opens a physical-device connection.

With `--eeprom-in`/`--eeprom-out`, the original 3F57 record reader and 3D11 writer execute; only SPI transaction function 570F is substituted with a 64 KiB backing image. Operations 0, 1 and 2 cover read, write and multi-page write. This models transaction contents, not electrical SPI signals, write delays or fault behavior.

`bridge_replay.py --mode registration` runs command 80 through the real Wii U-role exchange, then executes native post-session finalization in explicit sync UI context F479=13. A separate emulator run reads back the exact nine-byte fixture identity. In-session reads can still see the old ninth byte: writes target record 97, whereas identity reads include record 98, which finalization updates. Acknowledgment alone is therefore not full registration proof.

`--mode steps` exercises command 06 and preserves the returned raw payload. **No real step count or fully initialized history decoding is claimed:** RAM/history initialization remains incomplete. Never interpret this synthetic response as the user's steps.

`--mode wipe` performs standalone application command F0 with a semantic zero byte (wire AA), closes the session, and executes the firmware's own erase loop in explicit UI context 13. It writes FF to 0000..FF7F and preserves FF80..FFFF. This is separate from diagnostic subcommand F0 under command FF. Only disposable virtual images were used. Snapshot restoration is a host-side file copy, not a discovered device restore command.


## Interactive meter window (October 30)

Run `/usr/bin/python3 emulator_window.py`. It uses system PyQt5 and Qt Multimedia.
It opens **Normal meter**, asleep in firmware UI mode 18, with no diagnostic IR
exchange. Hold **X** to wake; a short X press does not wake. **Z/X/C** mean
left/center/right. Sleep display requests the native UI-mode function 799E with
mode 18, then the original 1203/12A4/7192 button code handles waking. Side pin order
is still provisional; the corrected center input is FFF02.6. The previous mapping
incorrectly put center on FFF0E.7. External held-pin levels are separate from GPIO
output latches so native SPI pin writes cannot release held keys.

Controls:

- **Pair with fake Wii U** installs the game setup assets described below and sends
  command 80 with fixture identity
  `112233445566778800`, completes native registration finalization, and verifies it
  through a fresh emulator process's command 00 identity read. Packet traffic is
  shown live. This is identity registration, **not complete Wii Fit U setup**:
  genuine text/bitmap and sound banks plus the game's sample Mii are now installed.
  Personal Mii/account metadata and activity history remain synthetic. No valid
  steps are claimed. The real physical Fit Meter is never contacted.
- **Factory reset virtual meter** executes the native F0 erase experiment, checks
  that 0000..FF7F became FF while FF80..FFFF was preserved, and verifies erased
  identity independently. Both controls stage their files and commit only after
  verification; an automatic pre-operation snapshot is kept.
- **Check registration** (formerly Read identity), **Save snapshot**, and **Restore latest snapshot** operate on
  the virtual save. Restore also refreshes the identity through the firmware.
- The mode selector enters **Factory tests (F1)** or **Live sensors (F2)** only when
  requested. These still enter through the actual protocol core and original
  firmware dispatcher. In factory mode, any button starts the native sequence;
  Z+C followed by release acknowledges the error screen. Synthetic blank
  calibration produces a real EEPROM error and terminal STOP, rather than a
  fabricated pass. Restart meter starts another run. In F2, short button events
  toggle sensor refresh using the original loop.
- **Sleep display** in diagnostic mode is a host display-sleep wrapper: firmware
  keeps sampling buttons, and its long-center event 4 wakes the display. This is
  distinct from normal mode's native UI sleep/wake. Complete electrical STOP and
  HALT behavior is not emulated.

The persistent virtual save is `results/interactive-meter/eeprom.bin` (64 KiB).
Use `--state-dir PATH` for an isolated meter. Each operation saves its packet log,
CPU report and independent readback under that state directory. GUI telemetry
uses `emulator-events.jsonl`, rotated at 10 MB with two backups. Instruction-level
write tracing is disabled for continuous board UI to avoid filling the disk.
Diagnostic backend reports retain the latest 10,000 events in RAM; the rotating GUI
journal is the live log. Short pairing/reset operations preserve their complete logs.

### Execution boundaries

Normal mode is a focused task scheduler, not a full reset boot. It calls original
A613 context initialization, native record 97 loading, 799E mode initialization,
then 54D6 saved-preference loading, and repeatedly runs 1203 input sampling, 12A4 debounce/hold classification, 7192
UI transitions, A502 rendering, and E17 delay. Context pointer FFCDE=F5E8 matches
startup at 1AEA. No debug role, command or DA status is seeded for normal mode.

The board UI runs the original timer ISR at vector 0046 → 0384 through its full
prologue, delay counter updates, native sound sequencer and RETI. The host supplies
1 ms event ticks at E20 waits, with ordinary initialization fixture TPS0=2 and
TDR06=7999. The assumed timer clock is 8 MHz; physical oscillator rate, scheduling
between busy instructions, interrupt priorities and all sleep hardware are still
unverified. One monotonic wall clock feeds chunks of at most 20 ms, with a bounded
instruction budget per chunk. Input acknowledgments never create new timer
chains. Choose 1×, ½×, or ¼× speed; pause/resume resets the wall-clock anchor. It is interactive, not cycle-accurate emulation.

Accelerometer CSI transactions at 6F0C run original transfer loops, with immediate
completion and synthetic registers (WHO_AM_I=33, status=08, zero samples). ADC
completion supplies a synthetic 900 count. Pressure bus calls 6540/64CE return
explicit synthetic zero data. These substitutions allow the original UI to run;
they are not sensor-accuracy or calibration evidence.

LCD data comes from original writes at 8231/829A to FFF10. Native 8204/826D loops
execute; completion flag FFFE1.5 is modeled. B0..B7 page commands and paired
bitplanes yield a 96×64 four-level image, including native firmware font pixels.
[Powar's LCD code](https://github.com/UnrealPowerz/powar/blob/master/lcd.c) supports
the format interpretation, not proof of identical controller silicon. Inspect RAM
while LCD is off exposes RAM regardless of AE/AF power; native normal sleep is
still shown as asleep. Scan orientation, contrast and extended commands remain
incomplete. Unsigned division and 16-bit multiplication MMIO let the original
formatting and PWM code execute.

Sound now follows original 09EF PWM settings **and native timer-driven melody
start/stop**, including the factory error tone. Qt plays a low-volume square-wave
approximation; Mute is available. Clock/pitch and piezo acoustics need physical
comparison. Preview firmware tone remains a separate 0.4-second host-duration
preview; it is not used to fake the native sequence's timing. Function 851B is LCD
control (AE/A9), correcting the earlier audio-control label.

### Verification

```sh
python3 test_board_ui.py
/usr/bin/python3 test_board_gui.py
python3 test_peripherals.py
python3 replay.py
python3 virtual_suite.py
python3 hardware_replay.py
```

Four native integration tests cover short-vs-long center wake, all button paths,
sensor pause toggles, factory states 1/2/8/9/10, timer-driven audio stop, terminal
STOP, registration, verified erase and exact snapshot restore. Registered normal navigation 18→9→10→9→12 is verified. Nine offscreen GUI
checks exercise the real window with temporary saves. The 34 protocol, 15 storage,
and two LCD/PWM tests pass too. Captured-hardware replay correctly reproduces a
**failed** real connection; no physical IR success is claimed. Native UI tests
also pass with AddressSanitizer/UndefinedBehaviorSanitizer. Reports and current
screenshots are included. Firmware bytes and vendor CPU instructions are unchanged.


## Genuine Wii Fit U setup assets and shared protocol correction

`game_assets.py` extracts bounded jCMP/zlib/jARC entries from the supplied game:

- `content/samu/samu_common_dat.jarc`: 13 common graphics banks.
- `content/samu/samu_sound_dat.jarc`: 14 sound banks.
- `content/samu/us-en/localize/samu_init_dat.jarc`: 25 US English banks.
- `content/debug/samu_debug_dat.jarc`: eight 40×40 sample Mii portraits and the
  game's 102-byte debug Mii metadata fixture. That fixture is placeholder data,
  not a valid personal FFLStoreData record. The pictured Mii is the game's sample,
  not the user's personal Mii.

The resulting 61 banks retain source paths and SHA-256 hashes in
`assets/game-setup/setup-assets.json`. Pairing now runs 64 native writes: identity,
61 banks, the game's verified six-byte clock format, and a fifteen-byte synthetic
personal-settings fixture (goal 284, metabolism 116, Celsius, metric, 24-hour).
These values are test data, not inferred facts about the user. Native finalization
executes before commit. A fresh native record reader then verifies eight Mii
records (firmware order 0,1,6,7,4,5,2,3) and the Connecting, Registered and Settings
text records byte for byte. No direct host writes construct the resource records.

The former protocol writer fragmented every 255 bytes. Firmware ACKed these
packets but advanced its storage-segment index as if a complete 509-byte segment
had arrived, corrupting resource records. `protocol.c` now sends up to 509 bytes;
400-byte portraits fit in one final packet. This same corrected C file is used by
the offline bridge and staged 3DS app v1.22. A regression deliberately reinstates
the old 255-byte writer: setup still ACKs, but native asset readback fails. The
native LCD's top-left 40×40 pixels now exactly match a genuine game portrait.

Normal UI additionally calls original 54D6 startup loading. Without it, an
uninitialized saved-profile flag made the renderer select an empty alternate Mii
slot despite correct image uploads. RTC passage, physical sensor inputs, personal
account/Mii metadata, and complete board boot remain incomplete. Display-asset
setup is verified; `full_game_initialization_complete` remains false deliberately.

## Computer control of the 3DS bridge

Explicit **Virtual: factory debug F1** and **Virtual: sensor debug F2** buttons
start the existing role-3 command FF exchanges against original firmware. They do
not seed diagnostic role/status prerequisites or send infrared to real hardware.
No button-only diagnostic entry is claimed.

The separate 3DS panel uses the existing local bridge API at
`http://127.0.0.1:33334`. Connect/check ensures the existing bridge host is running, then only reads device status. The 3DS app connects to
this computer's `10.0.0.123:33333`. Read meter runs a pre-buffered identity/time
plan; sensor debug runs the existing fixed FF:F2 diagnostic plan. Both IR windows
are bounded to 30 seconds, with the 3DS green/music cues. Requests happen only
when those explicitly labeled 3DS buttons are clicked. Virtual pairing/reset do
not send physical commands. No real-meter wipe button was added.

Fetch logs retrieves wireless checkpoints, last-plan raw frames, and status into
`results/interactive-meter/3ds-captures/<timestamp>/`. Send/update app uses the
running app's Wi-Fi updater; if offline, it can send the staged 3DSX with local
3dslink to Homebrew Launcher's netloader at the previously verified address
`10.0.0.78`. That receiver must be running. No deployment was performed by the
agent for this update, and the physical bridge was offline when checked.

The staged 1.22 app also disables the previously invalid live-count poll and
requires the guarded reply ABI. Physical IR handshake success is still unverified.
Reusing a logical protocol core does not simulate the physical optics or 3DS
service turnaround. The desktop panel leaves firmware tests running independently
of any model response time.

Additional verification:

```sh
python3 test_game_assets.py
python3 test_device_control.py
/usr/bin/python3 test_pacing.py
```

The native asset upload and C protocol tests pass under ASan/UBSan. Eleven fresh
native reads and an actual LCD bitmap match validate game assets. Five mocked
RPC-boundary checks validate explicit plans and offline refusal without physical
IR. Wall-clock pacing measured about 0.99× at 1× and 0.25× at quarter speed while
repeated inputs were sent. See `results/game-assets-report.json` and
`results/pacing-report.json`. The earlier UI could spawn another timer chain for
each input acknowledgment; this pacing bug is fixed.

## Clock, step screen and custom imports — latest update

See [CUSTOM_DATA.md](CUSTOM_DATA.md) for the new sync/import controls, eight-frame
PNG templates, synthetic step totals and native animation scheduling. The shipped
sample portraits have identical facial expressions: timer execution alone cannot
make those images blink or open their mouths. Physical animation timing is still
provisional. `test_clock_custom.py` verifies protocol clock readback, native minute
advance/restart persistence, custom portrait readback, step LCD changes and all
eight native portrait selections.

## Native step counting — latest update

The normal window now executes native startup 1AE4, sensor acquisition 6D97 and
the original A6D6 detector. Choose **Motion input → Walking/Running**; allow about
four seconds for confirmation. Stationary adds no steps. Detected totals persist
across restarts. **CPU +N** controls execute instructions, not footsteps. See
[STEP_COUNTER.md](STEP_COUNTER.md) for the zero-calibration/root-cause findings,
clock-switch model, native writer PCs, 0/60/90 fixture results and history limits.
The older A613-only normal-startup description above is superseded by this update.

## October 30 PC update

Launch from KDE by searching **Fit Meter Firmware Emulator**. The app keeps the existing interactive-meter EEPROM and has an **Analyze saved 3DS IR logs (offline)** button. [Offline findings](OFFLINE_FINDINGS_2026-10-30.md) cover captured E4 reproduction, positive controls, native timing corrections, and remaining IR limitations.

### Factory NG 2 / NG 4 comparison

See [FACTORY_ERROR_CODES.md](FACTORY_ERROR_CODES.md). NG 2 is an early factory
stored-word check; NG 4 is a later pressure-range failure. Both are reproduced
through original ROM branches using explicitly separate offline fixtures. A
synthetic matching word is a test input, not recovered physical calibration.

## Complete diagnostic reference

[DIAGNOSTIC_REFERENCE.md](DIAGNOSTIC_REFERENCE.md) maps the live fields, factory stages, all nine NG codes, button controls, persistent writes, and the separate pin-gated serial manufacturing service. It distinguishes replayed behavior from static tracing and hardware unknowns.

Custom RAM execution and IR-loader research: see [payloads/README.md](payloads/README.md). The offline Hello World button does not prove IR code execution.
