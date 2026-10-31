> **Release status:** See the [suite README](../../README.md) for current support, security limits and packaging. The detailed chronology below includes superseded experiments. Personal capture assets are omitted.

# Fit Meter firmware and New Nintendo 3DS XL research

Your 64 KiB Fit Meter dump contains executable RL78 code, a CRC table matching the IR protocol, and reachable factory diagnostics. A 3DS can implement the Wii U side of the documented protocol using its IR hardware. This folder contains a first reverse-engineering pass and experimental homebrew source for your already homebrew-enabled New Nintendo 3DS XL.

The firmware is **disassembled, with selected routines manually recovered into pseudocode**. It is not a complete C decompilation. The host protocol tests pass; the 3DS executable has not been built or tested against your meter.

## Files to start with

- [Research findings](FINDINGS.md): corrected protocol details, factory path, addresses, and remaining questions.
- [3DS source and build instructions](3ds/README.md): identity/time reads, SD logging, clock and icon writes.
- [Recovered logic](firmware/recovered_logic.c): readable pseudocode for the diagnostic path.
- [Firmware inventory](firmware/inventory.json): hashes, vectors, strings, and reference candidates.
- `firmware/linear-disassembly.s`: GNU RL78 listing of the populated flash range. Data regions also decode as instructions.
- `firmware/*.s`: focused slices for startup, CRC, connections, diagnostics, and sensor displays.
- `game/`: 56 selected functions from your `Step_v81.elf`, with original symbol names and addresses.
- `tools/`: reproducible firmware analysis, IRC capture inspection, and portable protocol tests.

Original ROMs, firmware, game files, and your existing notes were left unchanged. No data was sent to your 3DS or Fit Meter.

## Validation

Run from this folder on Linux with GCC:

```sh
gcc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -g \
  3ds/source/protocol.c tools/test_protocol.c -o /tmp/fitmeter-protocol-test
/tmp/fitmeter-protocol-test
python3 tools/inspect_frames.py tools/test-capture.bin
```

To regenerate the firmware listing, first run `bash tools/build_rl78_objdump.sh`
in a directory where you want its build files, then pass the resulting objdump
path to `tools/analyze_firmware.py FIRMWARE --objdump OBJDUMP --out DIRECTORY`.

The tests cover captured CRC-valid frames, an independent CRC check vector, all supported data-body sizes, truncated/corrupt frames, segmented reception, exact retransmission, response credit, buffer overflow rejection, and a clock-write exchange with a simulated meter. They do not test IR timing, shared-memory behavior, pairing acceptance, or actual meter writes.

Research date: October 29, 2026. Firmware SHA-256: `8d8f0301acec2d6fdd254f5bb23d8830e70710709cb8217e6f075388c0e897b6`.
