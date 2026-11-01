/* Transport retry guard. Original ROM and protocol state stay untouched.
 * A valid F5 resends the last data frame without regenerating/advancing it. */
#ifndef FM_IR_RETRY_H
#define FM_IR_RETRY_H
#include <stdint.h>
#include <string.h>
#define FM_RETRY_LIMIT 4
 typedef struct { uint8_t packet[1024]; unsigned size,attempts; } FmIrRetry;
static inline uint8_t fm_retry_crc(const uint8_t *p,unsigned n){uint8_t c=0;while(n--){c^=*p++;for(unsigned i=0;i<8;i++)c=(uint8_t)((c<<1)^((c&128)?7:0));}return c;}
static inline void fm_retry_clear(FmIrRetry *s){s->size=s->attempts=0;}
static inline int fm_retry_data(const uint8_t *p,unsigned n){
 if(n<7 || p[0]!=0xa5 || (p[2]&128))return 0;
 unsigned h=(p[2]&64)?4:3;if(n<h+4)return 0;
 unsigned body=h==4?((p[2]&63)<<8)|p[3]:p[2]&63;
 return n==h+body+1 && body>=3 && (p[h+2]==0xf0 || p[h+2]==0xf1) && fm_retry_crc(p,n-1)==p[n-1];
}
static inline void fm_retry_sent(FmIrRetry *s,const uint8_t *p,unsigned n){
 fm_retry_clear(s);if(n<=sizeof s->packet && fm_retry_data(p,n)){memcpy(s->packet,p,n);s->size=n;}
}
/* Only a complete, CRC-valid, same-session short F5 is consumed. */
static inline int fm_retry_requested(const FmIrRetry *s,const uint8_t *p,unsigned n){
 return s->size && n==7 && p[0]==0xa5 && p[1]==s->packet[1] && p[2]==3 && p[5]==0xf5 && fm_retry_crc(p,6)==p[6];
}
/* A complete retry already collected before sending the requested data is
 * fulfilled by that send. Do not send the same data twice across the ACK. */
static inline int fm_retry_pre_tx_satisfied(const uint8_t *tx,unsigned tx_n,const uint8_t *rx,unsigned rx_n){
 return rx_n==7 && fm_retry_data(tx,tx_n) && rx[0]==0xa5 && rx[1]==tx[1] && rx[2]==3 && rx[5]==0xf5 && fm_retry_crc(rx,6)==rx[6];
}
#endif
