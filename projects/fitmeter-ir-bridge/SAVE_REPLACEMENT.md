# 1.72: repeat PC-to-3DS save installation on FAT

The first observed game-save upload succeeded. Three subsequent uploads each received all sixteen 4096-byte chunks (65,536 bytes), and their reconstructed CRC32 exactly matched the requested 209377749. All three failed at commit. The game save already existed. This is an SD-file replacement issue, not an IR handshake or disconnected-PC symptom.

The previous commit used rename(asset.part, mario-meter.eeprom.bin) directly. FAT/libfat need not replace an existing destination the way POSIX rename does. This made a fresh install work but a later overwrite fail.

The replacement helper verifies the complete staged 64 KiB file and checksum, rotates an existing destination to .previous, installs the staged upload at the now-unused destination, and verifies the installed file again. On an installation failure it restores the previous file. A rollback failure returns a distinct code and leaves the recoverable .previous file. The helper is used for uploaded ROM/save assets, not the separate 3DSX updater. No device reset, pairing change or authentication change is involved.

The log records asset-commit-result and (on failure) asset-commit-errno. Error codes: -2401 invalid image/checksum, -2402 backup failed, -2403 installation failed with rollback completed, -2404 rollback failed. Existing upload size/checksum verification remains in place.

Five host regressions use a wrapped rename implementation that explicitly rejects overwriting an existing target, rather than the permissive Linux filesystem. They reproduce the original single-rename failure, install repeatedly while retaining the previous file, reject short/bad-CRC uploads without replacing the destination, and inject backup/install failures to check recovery. Existing handoff ownership/readback tests also pass. Physical repeated-save readback results are recorded in the installation diagnostic directory after deployment.
