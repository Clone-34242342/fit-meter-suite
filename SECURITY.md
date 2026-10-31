# Security limitations

## Security: unauthenticated wireless control and updates

**This is a trusted-LAN development tool, not a secured updater.** The 3DS
connects to the configured computer and accepts its control/update commands
without a password, cryptographic host authentication, signatures or encryption.
A malicious or impersonated host, or an attacker able to interfere with that
connection, can replace the homebrew image and issue the supported device/SD-card
operations. The replacement runs with the homebrew application's permissions.
Size checks, 3DSX magic and CRC32 detect corruption; they do not authenticate an
update or establish that code is safe. The computer's control HTTP API binds to
loopback, but other local processes can call it. The device TCP listener can be
exposed on the LAN by its bind setting. Do not expose it to the internet or use
it on an untrusted network. No authentication retrofit was made for this release,
as requested. Installing/running this software means accepting this limitation.

