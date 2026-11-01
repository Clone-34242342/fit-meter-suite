# 1.71: late-reply / queued-retry collision

## Recorded evidence

The latest 1.70 capture starts command 03 at wall_ms 4002418807147. Original-ROM transmit preparation reaches its first 517-byte F0 response at 4002418807859: 712 ms later. The UART's send function drains receive bytes **before** sending. The F5 collected by that pre-send drain is logged in the previous receive generation (85), followed by two byte-identical cached retransmissions. Later, the GamePad requests final-size credit after eighteen native fragments; the ROM still needs fragment 19 plus its final fragment 20. Exact ordered native-arrival replay reproduces the resulting E4. There are no damaged delivered frames in this session.

The old cache guard fixed changed retry payloads but treated that already-queued F5 as a new request **after** sending the response. An immediate duplicate response can overlap the peer's acknowledgement. The capture supports a late-response/retry overlap; its RX collection timestamps are not precise optical arrival timestamps, so the particular ACK collision remains a modeled causal hypothesis until hardware retesting.

## Change

The UART exposes `tx_rx_watermark`: the count of bytes collected by its pre-transmit RX drain. After a successful F0/F1 data transmission, the application consumes only complete, CRC-valid, same-CID F5 frames at the queue head that were collected before that transmission. The data just sent has answered those pending retry requests. Other bytes remain untouched. F5 received after transmission still reaches the cached retry handler and retransmits the original data.

This prevents an already-satisfied queued timeout request from immediately transmitting the same fragment across the peer's ACK. It does not synthesize extra F2/F3 messages, increment the ROM's packet counter, edit data, clear arbitrary RX bytes, shorten the native timeout, or reset user state.

Logs include `iru_checkpoint` stage `ir-pre-tx-retry-satisfied`, with the number of consumed pending retry frames. Native original TX, raw RX chunks and fresh cached retransmissions remain logged. Status reports `pre_tx_retry_policy: satisfied-by-current-send`. Manual-only PTM imports and Mario-profile protection remain unchanged.

## Offline validation

Ten tests compile the shipping `emu_runtime.c` with mocked console services. The new delayed-peer test uses 712 ms response preparation, a retry queued at 500 ms, 45 ms frame transmission and an explicitly modeled short ACK. Without queued-retry suppression it reproduces a duplicate/missed-ACK sequence with peer progress one fragment ahead; with suppression peer and ROM progress stay aligned. The model's precise ACK timing is an assumption, not measured GamePad timing. Preparation-delay controls at 100, 510, 712 and 900 ms also pass.

The original-ROM integration completes all twenty command-03 fragments (19 x 509 + 409 = 10,080 bytes), with the queued pre-TX retry plus an independently dropped tenth packet triggering a **fresh post-TX retry**. The entire returned history is byte-for-byte equal to the ordinary baseline. Final F3 and a subsequent identity read succeed. Existing tests retain fresh first/final retries, invalid CID/CRC/partial/trailing frames, retry bounds, stale-cache invalidation and manual import/Mario protection. UART core tests verify the byte watermark, TEMT turnaround, FIFO preservation and failure handling; adapter tests verify exclusive service ownership.

These tests do not simulate analog IR or establish physical Wii U success. Retest the new build normally; no factory reset or extra re-registration is part of this fix.
