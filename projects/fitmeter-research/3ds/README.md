> **Legacy tool:** This release includes a compiled research 3DSX. Prefer the main Fit Meter bridge/emulator. Statements below about a missing toolchain describe the original investigation, not the current release.

# Fit Meter Lab for New Nintendo 3DS XL

Experimental homebrew source for your homebrew-enabled New Nintendo 3DS XL. It implements the ordinary Wii U role using the built-in IR port. **No compiled 3DSX is included.** The portable protocol core passes host tests; the 3DS transport and meter writes require hardware testing.

## Build

Install the supported devkitPro `3ds-dev` toolchain using its [official setup instructions](https://devkitpro.org/wiki/Getting_Started). Once devkitPro pacman is configured, the package-group command is:

```sh
sudo dkp-pacman -S 3ds-dev
export DEVKITPRO=/opt/devkitpro
export DEVKITARM="$DEVKITPRO/devkitARM"
make
```

Run `make` inside this `3ds` directory. The Makefile is adapted from the [official 3DS application template](https://github.com/devkitPro/3ds-examples/blob/master/templates/application/Makefile), with target `fitmeterlab`. The result should be `fitmeterlab.3dsx` and its SMDH metadata. libctru uses devkitARM as its supported compiler. [libctru setup](https://github.com/devkitPro/libctru#setup)

This environment lacks devkitARM. The package host returned HTTP 403, so cross-compilation could not be completed here. An administrator password does not resolve that server response.

## Run and inspect the first connection

1. Put the built `fitmeterlab.3dsx` and `fitmeterlab.smdh` in `sd:/3ds/fitmeterlab/`.
2. Run it from your Homebrew Launcher.
3. Press **A**, point the meter's IR window at the 3DS IR window, and hold the meter's middle button to start syncing.
4. The app attempts the observed Wii U-role handshake and requests nine-byte identity and six-byte time data. It writes timestamped files and `frames.log` in `sd:/3ds/fitmeterlab/`.
5. Press **B** to close the link, or **START** to exit. START also cancels receive polling during connection attempts.

If the IR service initializes but nothing arrives, save the printed result and the frame log. If service initialization fails, the hexadecimal result is the first diagnostic; it distinguishes service access from protocol failure. The app has a ten-attempt connection window and three-second packet timeouts.

Inspect a copied log on your computer:

```sh
python3 ../tools/inspect_frames.py /path/to/frames.log
```

Each log record contains a timestamp, RX/TX direction, and the complete CRC-checked received frame or transmitted frame. The app's parser resynchronizes past damaged bytes; it does not preserve every rejected/noisy byte. For physical-layer timing research, use a separate raw capture instrument.

## Send clock or icon data

Once identity/time reads succeed, **X** sends the 3DS local clock using command `81`: `00 yy month day hour minute`. Verify the calendar interpretation against your first read; this write changes the meter's clock.

**Y** reads exactly 400 bytes from `sd:/3ds/fitmeterlab/icon.bin` and attempts a command `83` write to bank 0. Bank/expression semantics and the displayed result are unverified. This changes the selected icon data. The app does not generate an icon from a PNG.

The included sender uses chunks of up to 255 application bytes. Frame limits, actual meter chunk behavior, IR turnarounds and session timeout behavior need hardware verification. A reported successful write means that the expected protocol acknowledgement arrived; verify the meter display too.

## Current scope

Implemented: bounded IRC parsing and generation, CRC-8, Wii U-role acceptance, IRCU reads, peer retransmission requests, selected write exchanges, SD logs, and responsive receive polling.

Still needed: a real 3DS cross-build, hardware validation, history-data UI and decompression, complete Wii U setup/localization writes, full pairing semantics, icon-bank confirmation, and role 2/3 diagnostics. The app does not pair/reset the meter or send factory commands. Its C protocol API can request other documented reads, but the UI currently exposes only identity/time.
