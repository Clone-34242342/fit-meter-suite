# Building and packaging

The published source tree has four sibling projects. Keep that layout: the Linux
lab includes the bridge's shared pressure model and protocol/UART sources.

## 3DS builds

Install devkitPro's supported 3ds-dev toolchain plus the 3DS libogg/tremor ports.
Set DEVKITPRO/DEVKITARM as required by devkitPro, then build:

```sh
make -C projects/fitmeter-ir-bridge/3ds -j4
make -C projects/fitmeter-research/3ds -j4
```

The Makefiles produce 3DSX and SMDH files. ROM firmware is loaded separately from
the user's SD card, not embedded. See the individual source headers and manuals.
The release zip has an example host.txt; replace its LAN address with your PC's.
The earlier research app is legacy; prefer the main bridge/emulator.

## Linux and original-ROM replay

Install a C compiler, Python 3.12, PyQt5 with QtMultimedia, Pillow, NumPy and FFmpeg.
Capstone and Unicorn are optional dependencies for specific inspection/ARM replay
tools, not required for the main GUI. Build the GNU RL78 harness with:

```sh
make -C projects/fitmeter-rl78-lab
export FITMETER_FIRMWARE='/your/path/Fit Meter (World).bin'
export FITMETER_GAME='/your/path/WiiFitU-game'
python3 projects/fitmeter-rl78-lab/emulator_window.py --state-dir "$HOME/.local/share/fitmeter-suite/emulator"
```

The public build includes no personal captured registration. Import your own
profile rather than using historical Little Mac registration references.

## Mario build

The Mario AppImage includes the compiled meter model and a generic starter meter
EEPROM with its display resources and Mario portrait banks. Playing the mod does
not require a Wii Fit U dump. Only regenerating those game-derived assets requires
the original game files. The firmware and US SM64 ROM remain user inputs.

Use the pinned upstream checkout and the integration patch. Put your US z64 ROM
at work/sm64coopdx/baserom.us.z64 (or set up its symlink). The generated static meter
mesh header is retained, so rebuilding does not require extracting it again.
`extract_model.py` is for regenerating it from a locally extracted meter.jmdl and
its ten textures; its generated input assets are not all included in this source
release. The bundled model approximates the game's original reflective materials.

`projects/sm64-fitmeter/rebuild.py` clones/checks out the pinned upstream commit,
applies the patch, copies adapter headers and builds. It expects SDL2/OpenGL/curl
and standard build tools. It recognizes the local work/sm64-deps development-header
layout used during this project; on a normally provisioned build host, system
headers/libraries can supply these dependencies. Set SM64_ROM before launching.

## AppImages

`packaging/build_appimages.py` targets **Linux x86_64**, Python 3.12 and the
Debian/Ubuntu Qt5 plugin directory layout. It copies the interpreter, Qt, Pillow,
NumPy, FFmpeg, 3dslink, native firmware/protocol/UART binaries, console builds and
Mario runtime. It recursively collects shared-library dependencies, keeping
libc and GPU drivers supplied by the host. This release was built on glibc 2.39;
compatibility with older distributions is not claimed.

Build the two 3DS apps and Mario runtime first. By default, inputs come from
projects/*; FITMETER_BUILD_INPUTS can name another directory with those same four
project folders. Set APPIMAGETOOL to an executable official appimagetool AppImage,
and FITMETER_3DSLINK if 3dslink is not on PATH. Then run:

```sh
python3 packaging/build_appimages.py
```

AppImages are written to release/. Each supports `--self-test`, which loads the
packaged dependencies and native libraries without starting a device connection.
The current builder/ABI/library provenance is in package-manifest.json.

`packaging/portable.py` prompts for local asset files and chooses writable save
paths. It supplies precompiled protocol/UART libraries, so offline pair/reset
operations don't require a C compiler on the user's computer. The toolchain is
needed to rebuild, not to run the ordinary packaged GUI.

`packaging/collect_sources.py` is a maintainer-only export utility for the original
workspace layout. It is not a prerequisite for building this published checkout.

## Tests and limits

The Mario integration suite covers pressure/temperature, sky-course base heights,
step events, complete sleeping LCD frames, native minute history, and tone stopping.
The standalone native-motion suite exercises the original step detector. The raw
jump-like replay documents synthetic inputs separately from physical validation.
The release's package smoke report records actual tests; a successful launch does
not establish successful physical IR communication.
