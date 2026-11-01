# Version 1.70: cached IR retries and manual step imports

## Retry failure and correction

The October 31 physical capture from v1.67 completed the handshake and progressed into command 02/03 activity reads, both with argument 0x2760. After F5 requests, one 517-byte frame changed payload and a final 417-byte frame became a 120-byte frame. Exact incoming-delivery replay through the original ROM reproduced these discrepancies and the eventual E4 rejection at BCFA. A control removing the extra seven trailing RX bytes still failed, so those bytes alone were not the explanation.

The v1.70 runtime intercepts complete, CRC-valid, same-session F5 requests **only while an F0/F1 data frame is outstanding**. It resends the cached wire frame byte for byte, without delivering F5 into the ROM's shared receive/transmit buffer or running its data-generation path again. The original segment state remains ready for the next F2/F3. Acknowledgements invalidate the cache, as do session changes, failed sends and emulator stops. At most four retries are served per outstanding frame; the original receive deadline is not extended. Invalid, truncated, concatenated and foreign-session requests are passed unchanged to the firmware.

This is an explicit host transport workaround, not a claimed correction to the RL78 CPU or a patch to the firmware image. The underlying native regeneration discrepancy is not fully explained. It does not repair corrupt input or invent GamePad replies.

Each retransmission logs `ir_cached_retransmit`, byte length, attempt, send result and the full transmitted hex. Runtime status reports `retry_policy: cached-data-frame`.

## Manual step button

While the emulator is on, press **R** or tap the bottom-screen **Import 3DS steps** strip. This requests one fresh read of the console's daily count and hourly history. The normal Activity Log profile imports the absolute daily system count and rebuilds estimated minute activity once. Subsequent polls do not import again. A failed read leaves the meter count unchanged and requires another button press to retry. Requests during IR transfer are rejected.

The Mario game-save profile rejects system imports, including queued requests, so its count/history stay separate. Stops/restarts clear queued requests. Starting the app or reconnecting to the PC no longer automatically imports PTM steps. The counter is not added to Mario's existing count. The UI gives import success/failure feedback, runtime status reports `step_import_mode: manual`, and the log records requests and applied counts.

## Offline validation

`computer/test_runtime_retry.py` compiles the **shipping emu_runtime.c**, replacing console services only. Six tests cover exact long/final retransmissions; wrong CID, CRC, partial/trailing data; bounded retries and send failure; stale cache invalidation; manual-only PTM polling, one-shot history, failed reads and Mario protection.

The integration test drives the original ROM through a complete 20-packet command-03 history read, injects F5 at the first and final packets, checks byte-identical retransmission from the shipping runtime and supplies explicitly synthetic correct acknowledgements. A subsequent identity read succeeds, demonstrating preserved ROM protocol state. These are offline peer controls, not a recording of a successful physical Wii U round trip. Historical recordings contain the GamePad's reactions to old incorrect packets; replaying those later reactions unchanged is not a valid positive control for corrected output.

The 3DS cross-build must pass before deployment. Physical Wii U sync still needs user verification after installation. No reset, re-registration or deliberate IR test is performed during the update.
