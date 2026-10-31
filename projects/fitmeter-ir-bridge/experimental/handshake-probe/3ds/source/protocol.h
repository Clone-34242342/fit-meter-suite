#ifndef FITMETER_PROTOCOL_H
#define FITMETER_PROTOCOL_H
#include <stdint.h>
#include <stddef.h>
#define FM_MAX_BODY 4096
#define FM_MAX_FRAME (FM_MAX_BODY+5)
typedef struct { uint8_t cid, control; uint16_t response; const uint8_t *payload; size_t size; } FmFrame;
uint8_t fm_crc(const uint8_t *data, size_t size);
size_t fm_encode(uint8_t *out, size_t cap, uint8_t cid, int control,
                 uint16_t response, const uint8_t *payload, size_t size);
/* 0 = incomplete, -1 = invalid, positive = consumed bytes. Payload borrows input. */
int fm_decode(const uint8_t *data, size_t size, FmFrame *frame);
typedef int (*FmTx)(void *, const uint8_t *, size_t);
typedef int (*FmRx)(void *, FmFrame *, unsigned timeout_ms);
typedef struct { void *io; FmTx tx; FmRx rx; uint8_t cid;
 uint8_t last[FM_MAX_FRAME]; size_t last_size; } FmSession;
int fm_connect(FmSession *s);
/* Accept target 3 (Wii U) or experimental target 4 (peer meter advertisement). */
int fm_connect_target(FmSession *s, uint8_t target);
/* Explicit read-only diagnostic: bounded initial ACK wait, then identity only.
 * A recovered return requires a complete identity exchange, not a guessed state. */
typedef struct {uint8_t cid,initial_ack_received,identity_probe_sent,identity_bytes;int identity_result;} FmHandshakeProbe;
int fm_connect_identity_probe(FmSession *s,unsigned ack_timeout_ms,uint8_t identity[9],FmHandshakeProbe *probe);
int fm_close(FmSession *s);
int fm_read(FmSession *s, uint8_t cmd, uint16_t arg, uint8_t *out, size_t cap, size_t *size);
int fm_write(FmSession *s, uint8_t cmd, uint16_t bank, const uint8_t *data, size_t size);
/* Research interface: any write ID 80..FF. Payload meaning is caller's responsibility. */
int fm_write_raw(FmSession *s, uint8_t cmd, uint16_t bank, const uint8_t *data, size_t size);
#endif
