#!/usr/bin/env bash
# Build in a directory chosen by the caller; no system installation or sudo.
set -euo pipefail
build_root=${1:-work/rl78-tools}
mkdir -p "$build_root"
build_root=$(cd "$build_root" && pwd)
if [[ ! -f "$build_root/binutils-2.43.1.tar.xz" ]]; then
  curl --fail --location --show-error \
    https://ftp.gnu.org/gnu/binutils/binutils-2.43.1.tar.xz \
    --output "$build_root/binutils-2.43.1.tar.xz"
fi
if [[ ! -d "$build_root/binutils-2.43.1" ]]; then
  tar -xf "$build_root/binutils-2.43.1.tar.xz" -C "$build_root"
fi
mkdir -p "$build_root/build"
cd "$build_root/build"
../binutils-2.43.1/configure --target=rl78-elf --disable-nls --disable-werror \
  --disable-gdb --disable-gprof --disable-gas --disable-ld --disable-sim
make -j4 MAKEINFO=true all-binutils
printf 'RL78 objdump: %s/build/binutils/objdump\n' "$build_root"
