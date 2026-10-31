# HOME transition investigation and 1.67 hardening

The user reported a crash after pressing HOME in 1.66 and rebooted. The bridge
reconnected, and all four available Luma ARM11 dumps were downloaded. The highest
numbered dump, `diagnostics/v1.66-home-crash/crash_dump_00000003.dmp`, identifies:

- Process `menu`, title 0004003000008F02 (HOME Menu), core 0.
- Prefetch abort / svcBreak panic, PC 00136F28, LR 001668EC.
- This is a HOME Menu panic, not a direct RL78 interpreter fault. The dump alone
  does not prove why HOME Menu panicked or that the app's behavior was unrelated.
- Luma's debugger port was unavailable after reboot. The user was asked to enable
  it so the caller could be inspected without another HOME transition.

1.66 had no APT suspension callback. The emulation and network music workers
weren't explicitly quiesced before the HOME handoff. This was a lifecycle gap,
not an established explanation of the menu panic.

## Version 1.67

Registered an APT ON_SUSPEND / ON_RESTORE hook. On HOME suspension, finish/join
the emulator worker (which writes its virtual EEPROM), finish any passive
recording, close UART/IR ownership, join the music worker, and release the
emulator and music NDSP references. Flush checkpoint logs before libctru captures
the screen, sleeps DSP and releases GPU access. On return, reinitialize music
and restart emulation from the saved profile if it was running. This is a saved
restart, not a complete CPU/RAM snapshot; the native screen can start asleep.

HOME is temporarily disallowed during a bounded IR plan/native exchange so the
menu cannot interrupt UART ownership changes. It remains available outside those
operations. START/X behavior otherwise follows existing app controls.

Added cooperative engine cancellation every 256 interpreter steps so a stop can
join the worker even while original firmware is waiting for an IR handshake.
Existing native reads/writes still execute; the ROM bytes are unchanged.

Checkpoints identify `apt-suspend-begin`,
`apt-suspend-saved-and-audio-released`, `apt-restore-begin`, audio/emulator restart
results, and `apt-restore-done`. The startup transport label was also corrected
to direct-uart-temt.

## Verification and outstanding test

All 26 offline tests pass, including a new cancellation-during-native-IR case in
the adapter regression test. The app builds and 1.67 was uploaded wirelessly;
the console acknowledged version 1.67 and emulation was started at its 1x default.
The previous 1.66 hardware-save download already verified 65 steps and native
estimated-activity readback. These checks do not emulate the HOME Menu process.

**A successful physical HOME → return transition is not yet confirmed.** This
release hardens suspension and adds evidence for the next test; it is not proof
that the HOME Menu panic's root cause has been fixed. Lid sleep is not handled
by the new callback; libctru's existing sleep support remains.
