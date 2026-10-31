/* Independently implemented from the local Wii Fit U executable and public protocol notes.
 * Experimental hardware transport; see README. */
#include "protocol.h"
#include <string.h>
uint8_t fm_crc(const uint8_t *p,size_t n) {
 uint8_t c=0; while(n--) { c^=*p++; for(int i=0;i<8;i++) c=(uint8_t)((c<<1)^((c&128)?7:0)); } return c;
}
size_t fm_encode(uint8_t *o,size_t cap,uint8_t cid,int ctrl,uint16_t response,const uint8_t *p,size_t n) {
 if(n && !p) return 0;
 size_t body=n+(ctrl?0:2), h=body>63?4:3;
 if(body>FM_MAX_BODY || h+body+1>cap) return 0;
 o[0]=0xa5; o[1]=cid; o[2]=(ctrl?128:0)|(body>63?64:0);
 if(body>63) { o[2]|=(body>>8)&63; o[3]=(uint8_t)body; } else o[2]|=(uint8_t)body;
 size_t k=h; if(!ctrl) { o[k++]=response>>8; o[k++]=(uint8_t)response; }
 if(n) memcpy(o+k,p,n);
 k+=n; o[k]=fm_crc(o,k); return k+1;
}
int fm_decode(const uint8_t *p,size_t n,FmFrame *f) {
 if(!n) return 0;
 if(p[0]!=0xa5) return -1;
 if(n<3) return 0;
 size_t h=(p[2]&64)?4:3, body=p[2]&63;
 if(n<h) return 0;
 if(h==4) body=(body<<8)|p[3];
 int ctrl=(p[2]&128)!=0;
 if(body>FM_MAX_BODY || body<(ctrl?1u:3u)) return -1;
 if(n<h+body+1) return 0;
 if(fm_crc(p,h+body)!=p[h+body]) return -1;
 f->cid=p[1]; f->control=ctrl; f->response=ctrl?0:(uint16_t)((p[h]<<8)|p[h+1]);
 f->payload=p+h+(ctrl?0:2); f->size=body-(ctrl?0:2); return (int)(h+body+1);
}
static int send_packet(FmSession *s,int control,uint16_t response,const uint8_t *p,size_t n) {
 s->last_size=fm_encode(s->last,sizeof s->last,s->cid,control,response,p,n);
 return s->last_size?s->tx(s->io,s->last,s->last_size):-1;
}
static int recv_packet(FmSession *s,FmFrame *f) {
 for(int i=0;i<4;i++) {
  if(s->rx(s->io,f,3000)) return -1;
  if(f->cid!=s->cid) continue;
  if(f->control) return -1;
  if(f->size==1 && f->payload[0]==0xf5) {
   if(!s->last_size || s->tx(s->io,s->last,s->last_size)) return -1;
   continue;
  }
  return 0;
 }
 return -1;
}
int fm_connect(FmSession *s) { return fm_connect_target(s,3); }
int fm_connect_target(FmSession *s,uint8_t target) {
 if(target!=3 && target!=4) return -1;
 FmFrame f; s->cid=0; s->last_size=0;
 int timeouts=0;
 for(int polls=0;polls<4096 && timeouts<120;polls++) {
  int received=s->rx(s->io,&f,1000);
  if(received==-2)return -1;
  if(received){timeouts++;continue;}
  /* Captured meter advertisement: 01 03 04 cid. */
  if(!f.control || f.cid || f.size!=4 || f.payload[0]!=1 || f.payload[1]!=target || f.payload[2]!=4 || !f.payload[3]) continue;
  s->cid=f.payload[3]; uint8_t accept=2;
  if(send_packet(s,1,0,&accept,1)) return -1;
  if(!recv_packet(s,&f) && f.size==1 && f.payload[0]==0xf3) return 0;
  s->cid=0;
 }
 return -1;
}
int fm_connect_identity_probe(FmSession *s,unsigned ack_timeout_ms,uint8_t identity[9],FmHandshakeProbe *probe){
 if(!identity || !probe || ack_timeout_ms<20 || ack_timeout_ms>500)return -1;
 memset(probe,0,sizeof *probe);probe->identity_result=-1;s->cid=0;s->last_size=0;
 FmFrame f;
 for(unsigned polls=0;polls<120;polls++){
  int received=s->rx(s->io,&f,1000);if(received==-2)return -1;if(received)continue;
  if(!f.control || f.cid || f.size!=4 || f.payload[0]!=1 || f.payload[1]!=3 || f.payload[2]!=4 || !f.payload[3])continue;
  s->cid=f.payload[3];probe->cid=s->cid;uint8_t accept=2;
  if(send_packet(s,1,0,&accept,1))return -1;
  int ack=s->rx(s->io,&f,ack_timeout_ms);
  if(!ack && f.cid==s->cid && !f.control && f.size==1 && f.payload[0]==0xf3){probe->initial_ack_received=1;return 0;}
  if(ack==-2)return -1;
  /* Do not wait the full 3-second command timeout before probing. The
   * firmware waits for its next command immediately after sending F3. */
  probe->identity_probe_sent=1;size_t got=0;
  probe->identity_result=fm_read(s,0,0,identity,9,&got);probe->identity_bytes=(uint8_t)got;
  return !probe->identity_result && got==9?0:-1;
 }
 return -1;
}
int fm_close(FmSession *s) {
 if(!s->cid) return 0;
 uint8_t close=15; int r=send_packet(s,1,0,&close,1); s->cid=0; return r;
}
/* Expected peer payload includes its IRCU opcode. The on-wire response field
 * also includes IRC header, two response bytes and CRC (6/7 bytes overhead).
 * Verified against the user's GamePad capture and __CCRCDCIRCSend. */
static uint16_t reply_wire_size(size_t payload){return (uint16_t)(payload+(payload<62?6:7));}
int fm_read(FmSession *s,uint8_t cmd,uint16_t arg,uint8_t *out,size_t cap,size_t *size) {
 *size=0; if(!s->cid || cmd>0x7f || cap>65534) return -1;
 uint8_t req[]={0xf4,cmd,(uint8_t)(arg>>8),(uint8_t)arg};
 size_t window=cap>509?509:cap;
 uint16_t credit=reply_wire_size(window+1);
 if(send_packet(s,0,credit,req,sizeof req)) return -1;
 int final=0;
 /* Limit malformed or endless peer streams. No timeout retries: avoid duplicate data. */
 for(unsigned packets=0;packets<4096;packets++) {
  FmFrame f; if(recv_packet(s,&f)) return -1;
  uint8_t type=f.payload[0];
  if(final) return (f.size==1 && type==0xf3)?0:-1;
  if(type!=0xf0 && type!=0xf1) return -1;
  size_t n=f.size-1; if(n>window || n>cap-*size) return -1;
  /* Wii U ThreadMain 02019434 / firmware 6C1E: application bytes only. */
  for(size_t i=0;i<n;i++)out[*size+i]=f.payload[i+1]^0xaa;
  *size+=n;
  final=(type==0xf1); uint8_t ack=final?0xf3:0xf2;
  size_t left=cap-*size; window=left>509?509:left;credit=final?reply_wire_size(1):reply_wire_size(window+1);
  if(!final && !left) return -1;
  if(send_packet(s,0,credit,&ack,1)) return -1;
 }
 return -1;
}
int fm_write(FmSession *s,uint8_t cmd,uint16_t bank,const uint8_t *data,size_t size) {
 /* Convenience interface for known clock/icon lengths. */
 if(!s->cid || !data || !((cmd==0x81 && bank==0 && size==6) || (cmd==0x83 && size==400))) return -1;
 return fm_write_raw(s,cmd,bank,data,size);
}
int fm_write_raw(FmSession *s,uint8_t cmd,uint16_t bank,const uint8_t *data,size_t size) {
 if(!s->cid || cmd<0x80 || size>65534 || (size && !data)) return -1;
 uint8_t req[]={0xf4,cmd,(uint8_t)(bank>>8),(uint8_t)bank};
 if(send_packet(s,0,reply_wire_size(1),req,4)) return -1;
 FmFrame f; if(recv_packet(s,&f) || f.size!=1 || f.payload[0]!=0xf2) return -1;
 size_t pos=0;
 do {
  /* Firmware advances fixed 509-byte storage segments after F0. Short
   * intermediate fragments corrupt resource records even when ACKed. */
  size_t n=size-pos; if(n>509) n=509;
  uint8_t p[510]; int last=(pos+n==size); p[0]=last?0xf1:0xf0;
  /* CRC is calculated later over these obfuscated wire bytes. */
  for(size_t i=0;i<n;i++)p[i+1]=data[pos+i]^0xaa;
  if(send_packet(s,0,reply_wire_size(1),p,n+1) || recv_packet(s,&f) || f.size!=1 || f.payload[0]!=(last?0xf3:0xf2)) return -1;
  pos+=n;
 } while(pos<size);
 return 0;
}
