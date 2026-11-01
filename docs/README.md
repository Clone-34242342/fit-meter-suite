# Documentation

Current release support and limitations are summarized in the root README.
Historical findings are retained with their original dates; local captures and
personal data referred to by them are not bundled.

- [fit meter](research/fit_meter.md)
- [fit meter 3ds emulator](research/fit_meter_3ds_emulator.md)
- [fit meter 3ds system steps](research/fit_meter_3ds_system_steps.md)
- [fit meter clock timing](research/fit_meter_clock_timing.md)
- [fit meter diagnostic reference](research/fit_meter_diagnostic_reference.md)
- [fit meter direct uart](research/fit_meter_direct_uart.md)
- [fit meter factory error codes](research/fit_meter_factory_error_codes.md)
- [fit meter firmware](research/fit_meter_firmware.md)
- [fit meter home suspend](research/fit_meter_home_suspend.md)
- [fit meter hourly activity](research/fit_meter_hourly_activity.md)
- [fit meter ir turnaround 2026-10-30](research/fit_meter_ir_turnaround_2026-10-30.md)
- [fit meter jump motion](research/fit_meter_jump_motion.md)
- [fit meter offline findings 2026-10-30](research/fit_meter_offline_findings_2026-10-30.md)
- [fit meter pressure sensor](research/fit_meter_pressure_sensor.md)
- [fit meter recorded registration](research/fit_meter_recorded_registration.md)
- [fit meter recorded registration inventory](research/fit_meter_recorded_registration_inventory.tsv)
- [fit meter region](research/fit_meter_region.md)
- [sm64 fit meter](research/sm64_fit_meter.md)

## Current findings and learning guide

- [Offline PC Ball: controls, original rules and math](../projects/fitmeter-rl78-lab/BALL.md)

The documents explain verified firmware behavior, emulator shortcuts and open
questions. This is a reverse-engineering notebook, not a claim that every device
behavior has been decoded. Dated notes can describe earlier states.

- [Custom RAM Hello World and code-loading investigation](code-loading/README.md)
- [Native activity, METs, calories and history-marker fixes](../projects/sm64-fitmeter/ACTIVITY_HISTORY.md)
- [Altitude history and pressure readback](../projects/sm64-fitmeter/ALTITUDE_HISTORY.md)
- [Save locations and manual PC/3DS transfers](../projects/sm64-fitmeter/SAVES.md)
- [Transport retransmission fix](../projects/fitmeter-ir-bridge/RETRANSMISSION.md)
- [Packet progress and retry handling](../projects/fitmeter-ir-bridge/PACKET_PROGRESS.md)
- [Atomic save replacement](../projects/fitmeter-ir-bridge/SAVE_REPLACEMENT.md)
- [Physical-meter data collection and explicit imports](../projects/fitmeter-ir-bridge/SYNC_DUMP.md)
- [Native cold-start restore](../projects/fitmeter-ir-bridge/COLD_START_RESTORE.md)

Source and explanatory notes are public. Firmware/game ROMs, personal saves,
private raw captures, local toolchains and caches are excluded from this GitHub
backup. Native tests requiring those inputs explain how to supply them locally.

## Detailed project notes

- [Native EEPROM cold-start restore (1.73)](../projects/fitmeter-ir-bridge/COLD_START_RESTORE.md)

- [fitmeter-ir-bridge: CLOCK_TIMING](../projects/fitmeter-ir-bridge/CLOCK_TIMING.md)
- [fitmeter-ir-bridge: DIRECT_UART](../projects/fitmeter-ir-bridge/DIRECT_UART.md)
- [fitmeter-ir-bridge: EMULATOR_3DS](../projects/fitmeter-ir-bridge/EMULATOR_3DS.md)
- [fitmeter-ir-bridge: HOME_SUSPEND](../projects/fitmeter-ir-bridge/HOME_SUSPEND.md)
- [fitmeter-ir-bridge: HOURLY_ACTIVITY](../projects/fitmeter-ir-bridge/HOURLY_ACTIVITY.md)
- [fitmeter-ir-bridge: PRESSURE_SENSOR](../projects/fitmeter-ir-bridge/PRESSURE_SENSOR.md)
- [fitmeter-ir-bridge: README](../projects/fitmeter-ir-bridge/README.md)
- [fitmeter-ir-bridge: REGION_FINDINGS](../projects/fitmeter-ir-bridge/REGION_FINDINGS.md)
- [fitmeter-ir-bridge: SYSTEM_STEPS](../projects/fitmeter-ir-bridge/SYSTEM_STEPS.md)
- [fitmeter-rl78-lab: CUSTOM_DATA](../projects/fitmeter-rl78-lab/CUSTOM_DATA.md)
- [fitmeter-rl78-lab: DEBUG_ENTRY](../projects/fitmeter-rl78-lab/DEBUG_ENTRY.md)
- [fitmeter-rl78-lab: DIAGNOSTIC_REFERENCE](../projects/fitmeter-rl78-lab/DIAGNOSTIC_REFERENCE.md)
- [fitmeter-rl78-lab: FACTORY_ERROR_CODES](../projects/fitmeter-rl78-lab/FACTORY_ERROR_CODES.md)
- [fitmeter-rl78-lab: IR_TURNAROUND_2026-10-30](../projects/fitmeter-rl78-lab/IR_TURNAROUND_2026-10-30.md)
- [fitmeter-rl78-lab: JUMP_MOTION](../projects/fitmeter-rl78-lab/JUMP_MOTION.md)
- [fitmeter-rl78-lab: OFFLINE_FINDINGS_2026-10-30](../projects/fitmeter-rl78-lab/OFFLINE_FINDINGS_2026-10-30.md)
- [fitmeter-rl78-lab: README](../projects/fitmeter-rl78-lab/README.md)
- [fitmeter-rl78-lab: RECORDED_REGISTRATION](../projects/fitmeter-rl78-lab/RECORDED_REGISTRATION.md)
- [fitmeter-rl78-lab: STEP_COUNTER](../projects/fitmeter-rl78-lab/STEP_COUNTER.md)
- [fitmeter-research: FINDINGS](../projects/fitmeter-research/FINDINGS.md)
- [fitmeter-research: README](../projects/fitmeter-research/README.md)
- [fitmeter-research: updated-project-firmware-doc](../projects/fitmeter-research/updated-project-firmware-doc.md)
- [sm64-fitmeter: README](../projects/sm64-fitmeter/README.md)

- [Extracted firmware UI/debug strings](research/fit_meter_fw_strings.txt)

- [Mario altitude persistence](../projects/sm64-fitmeter/ALTITUDE_HISTORY.md)
- [Mario activity, METs and distance persistence](../projects/sm64-fitmeter/ACTIVITY_HISTORY.md)

- [Read-only meter sync dumps and explicit imports](../projects/fitmeter-ir-bridge/SYNC_DUMP.md)
