#include "../3ds/source/protocol.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
/* Real captured frames from fitmetersync/testing and its regression fixtures. */
static const uint8_t advert[]={0xa5,0,0x84,1,3,4,0xeb,0xf9};
static const uint8_t ready[]={0xa5,0xeb,3,0,0,0xf3,0x33};
static const uint8_t time_request[]={0xa5,2,6,0,0x0d,0xf4,1,0,0,0x8d};
typedef struct { uint8_t rx[20][FM_MAX_FRAME],tx[20][FM_MAX_FRAME]; size_t rn[20],tn[20]; int nr,nt,pos; unsigned timeouts[20]; } Fake;
static int tx(void *v,const uint8_t *p,size_t n) { Fake *f=v; assert(f->nt<20); memcpy(f->tx[f->nt],p,n); f->tn[f->nt++]=n; return 0; }
static int rx(void *v,FmFrame *out,unsigned timeout) { Fake *f=v; if(f->pos==f->nr)return -1;f->timeouts[f->pos]=timeout; int i=f->pos++; return fm_decode(f->rx[i],f->rn[i],out)>0?0:-1; }
static void queue(Fake *f,uint8_t cid,int ctrl,const uint8_t *p,size_t n) { assert(f->nr<20); f->rn[f->nr]=fm_encode(f->rx[f->nr],FM_MAX_FRAME,cid,ctrl,0,p,n); f->nr++; }
int main(void) {
 FmFrame f; uint8_t buf[FM_MAX_FRAME], payload[FM_MAX_BODY]; memset(payload,0x55,sizeof payload);
 assert(fm_crc((const uint8_t *)"123456789",9)==0xf4);
 assert(fm_decode(advert,sizeof advert,&f)==sizeof advert && f.control && f.payload[3]==0xeb);
 assert(fm_decode(ready,sizeof ready,&f)==sizeof ready && f.response==0 && f.payload[0]==0xf3);
 uint8_t req[]={0xf4,1,0,0};
 size_t n=fm_encode(buf,sizeof buf,2,0,13,req,4); assert(n==sizeof time_request && !memcmp(buf,time_request,n));
 for(size_t i=0;i<n;i++) assert(fm_decode(buf,i,&f)==0);
 buf[n-1]^=1; assert(fm_decode(buf,n,&f)==-1);
 for(size_t size=1;size<=FM_MAX_BODY-2;size++) {
  n=fm_encode(buf,sizeof buf,0xeb,0,256,payload,size); assert(n);
  assert(fm_decode(buf,n,&f)==(int)n && f.size==size && f.response==256);
  assert(!memcmp(f.payload,payload,size));
 }
 assert(!fm_encode(buf,sizeof buf,1,0,0,payload,FM_MAX_BODY));
 const uint8_t short_data[]={0xa5,1,0,0}; assert(fm_decode(short_data,sizeof short_data,&f)==-1);
 Fake peer={0}; FmSession s={.io=&peer,.tx=tx,.rx=rx};
 queue(&peer,0,1,advert+3,4); uint8_t ack=0xf3; queue(&peer,0xeb,0,&ack,1);
 assert(!fm_connect(&s) && s.cid==0xeb);
 uint8_t retry=0xf5; queue(&peer,0xeb,0,&retry,1);
 uint8_t chunk1[]={0xf0,0xab,0xa8,0xa9},chunk2[]={0xf1,0xae,0xaf,0xac};
 queue(&peer,0xeb,0,chunk1,4); queue(&peer,0xeb,0,chunk2,4); queue(&peer,0xeb,0,&ack,1);
 uint8_t data[6]; size_t got; assert(!fm_read(&s,1,0,data,6,&got) && got==6 && data[5]==6);
 assert(peer.tn[1]==peer.tn[2] && !memcmp(peer.tx[1],peer.tx[2],peer.tn[1]));
 assert(fm_decode(peer.tx[1],peer.tn[1],&f)>0 && f.response==13);
 assert(!fm_close(&s) && s.cid==0);
 Fake bad={0}; s=(FmSession){.io=&bad,.tx=tx,.rx=rx,.cid=0xeb};
 queue(&bad,0xeb,0,chunk1,4); assert(fm_read(&s,0,0,data,2,&got)==-1 && got==0);
 assert(fm_write(&s,0xff,0,data,6)==-1 && bad.nt==1);
 Fake writer={0}; s=(FmSession){.io=&writer,.tx=tx,.rx=rx,.cid=0xeb};
 uint8_t more=0xf2; queue(&writer,0xeb,0,&more,1); queue(&writer,0xeb,0,&ack,1);
 assert(!fm_write(&s,0x81,0,data,6) && writer.nt==2);
 assert(fm_decode(writer.tx[1],writer.tn[1],&f)>0 && f.payload[0]==0xf1 && f.size==7 && f.payload[1]==0xab && f.payload[6]==0xac);
 Fake peer4={0};s=(FmSession){.io=&peer4,.tx=tx,.rx=rx};
 uint8_t advert4[]={1,4,4,0x42};queue(&peer4,0,1,advert4,4);queue(&peer4,0x42,0,&ack,1);
 assert(!fm_connect_target(&s,4) && s.cid==0x42);
 assert(fm_connect_target(&s,5)==-1);
 Fake raw={0};s=(FmSession){.io=&raw,.tx=tx,.rx=rx,.cid=0x42};
 queue(&raw,0x42,0,&more,1);queue(&raw,0x42,0,&retry,1);queue(&raw,0x42,0,&more,1);queue(&raw,0x42,0,&ack,1);
 assert(!fm_write_raw(&s,0x86,0x1234,payload,750) && raw.nt==4);
 assert(fm_decode(raw.tx[0],raw.tn[0],&f)>0 && f.payload[1]==0x86 && f.payload[2]==0x12 && f.payload[3]==0x34);
 assert(raw.tn[1]==raw.tn[2] && !memcmp(raw.tx[1],raw.tx[2],raw.tn[1]));
 assert(fm_decode(raw.tx[3],raw.tn[3],&f)>0 && f.payload[0]==0xf1 && f.size==242);
 assert(fm_write_raw(&s,0x7f,0,payload,1)==-1);
 assert(fm_write_raw(&s,0x86,0,NULL,1)==-1);
 assert(fm_write_raw(&s,0x86,0,payload,65535)==-1);
 Fake empty={0};s=(FmSession){.io=&empty,.tx=tx,.rx=rx,.cid=0x42};
 queue(&empty,0x42,0,&more,1);queue(&empty,0x42,0,&ack,1);
 assert(!fm_write_raw(&s,0xff,0,NULL,0));
 assert(fm_decode(empty.tx[1],empty.tn[1],&f)>0 && f.size==1 && f.payload[0]==0xf1);
 Fake diagnostic={0};s=(FmSession){.io=&diagnostic,.tx=tx,.rx=rx};
 queue(&diagnostic,0,1,advert4,4);queue(&diagnostic,0x42,0,&ack,1);
 queue(&diagnostic,0x42,0,&more,1);queue(&diagnostic,0x42,0,&ack,1);
 assert(!fm_connect_target(&s,4));uint8_t sensor=0xf2;
 assert(!fm_write_raw(&s,0xff,0,&sensor,1));
 assert(fm_decode(diagnostic.tx[1],diagnostic.tn[1],&f)>0 && f.payload[0]==0xf4 && f.payload[1]==0xff);
 assert(fm_decode(diagnostic.tx[2],diagnostic.tn[2],&f)>0 && f.size==2 && f.payload[0]==0xf1 && f.payload[1]==0x58);
 Fake mixed={0};s=(FmSession){.io=&mixed,.tx=tx,.rx=rx};
 for(int i=0;i<12;i++)queue(&mixed,0,1,advert4,4);
 queue(&mixed,0,1,advert+3,4);queue(&mixed,0xeb,0,&ack,1);
 assert(!fm_connect(&s) && s.cid==0xeb);
 /* Golden GamePad packets from SD capture 1. This fails the old payload-only
  * response-credit calculation even though its timeless firmware tests passed. */
 Fake golden={0};s=(FmSession){.io=&golden,.tx=tx,.rx=rx,.cid=0xfa};
 uint8_t ident_data[10];memset(ident_data,0xaa,sizeof ident_data);ident_data[0]=0xf1;
 queue(&golden,0xfa,0,ident_data,sizeof ident_data);queue(&golden,0xfa,0,&ack,1);
 assert(fm_read(&s,0,0,data,sizeof data,&got)==-1); /* bounded caller rejects oversized identity */
 Fake identity={0};s=(FmSession){.io=&identity,.tx=tx,.rx=rx,.cid=0xfa};
 queue(&identity,0xfa,0,ident_data,sizeof ident_data);queue(&identity,0xfa,0,&ack,1);
 uint8_t identity_out[9];assert(!fm_read(&s,0,0,identity_out,sizeof identity_out,&got));
 const uint8_t game_ident[]={0xa5,0xfa,6,0,0x10,0xf4,0,0,0,0x82};
 const uint8_t game_ack[]={0xa5,0xfa,3,0,7,0xf3,8};
 assert(identity.tn[0]==sizeof game_ident && !memcmp(identity.tx[0],game_ident,sizeof game_ident));
 assert(identity.tn[1]==sizeof game_ack && !memcmp(identity.tx[1],game_ack,sizeof game_ack));
 Fake personal={0};s=(FmSession){.io=&personal,.tx=tx,.rx=rx,.cid=0xfa};
 queue(&personal,0xfa,0,&more,1);queue(&personal,0xfa,0,&ack,1);
 assert(!fm_write_raw(&s,0x85,0,data,6));
 const uint8_t game_personal[]={0xa5,0xfa,6,0,7,0xf4,0x85,0,0,0x52};
 assert(personal.tn[0]==sizeof game_personal && !memcmp(personal.tx[0],game_personal,sizeof game_personal));
 const size_t caps[]={6,60,61,509,510};const uint16_t wire[]={13,67,69,517,517};
 for(unsigned i=0;i<sizeof caps/sizeof caps[0];i++){
  Fake boundary={0};s=(FmSession){.io=&boundary,.tx=tx,.rx=rx,.cid=0xfa};
  uint8_t final_data[]={0xf1,0xaa};queue(&boundary,0xfa,0,final_data,2);queue(&boundary,0xfa,0,&ack,1);
  uint8_t boundary_out[510];assert(!fm_read(&s,2,0,boundary_out,caps[i],&got));
  assert(fm_decode(boundary.tx[0],boundary.tn[0],&f)>0 && f.response==wire[i]);
 }
 Fake recover={0};s=(FmSession){.io=&recover,.tx=tx,.rx=rx};
 queue(&recover,0,1,advert+3,4);recover.nr++; /* Explicit missing initial ACK. */
 queue(&recover,0xeb,0,ident_data,sizeof ident_data);queue(&recover,0xeb,0,&ack,1);
 FmHandshakeProbe probe;uint8_t recovered_identity[9];
 assert(!fm_connect_identity_probe(&s,100,recovered_identity,&probe));
 assert(probe.cid==0xeb && !probe.initial_ack_received && probe.identity_probe_sent && probe.identity_bytes==9 && !probe.identity_result);
 assert(recover.timeouts[1]==100 && recover.nt==3);
 assert(fm_decode(recover.tx[1],recover.tn[1],&f)>0 && f.payload[0]==0xf4 && f.payload[1]==0 && f.response==16);
 assert(fm_decode(recover.tx[2],recover.tn[2],&f)>0 && f.payload[0]==0xf3 && f.response==7);
 Fake normal_probe={0};s=(FmSession){.io=&normal_probe,.tx=tx,.rx=rx};
 queue(&normal_probe,0,1,advert+3,4);queue(&normal_probe,0xeb,0,&ack,1);
 assert(!fm_connect_identity_probe(&s,100,recovered_identity,&probe));assert(probe.initial_ack_received && !probe.identity_probe_sent && normal_probe.nt==1);
 assert(fm_connect_identity_probe(&s,0,recovered_identity,&probe)==-1);
 Fake partial_probe={0};s=(FmSession){.io=&partial_probe,.tx=tx,.rx=rx};
 queue(&partial_probe,0,1,advert+3,4);partial_probe.nr++;queue(&partial_probe,0xeb,0,ident_data,sizeof ident_data);
 assert(fm_connect_identity_probe(&s,100,recovered_identity,&probe)==-1);
 assert(probe.identity_bytes==9 && probe.identity_result==-1); /* Missing final ACK must stay failure. */
 puts("PASS: captured frames, CRC, framing bounds, XOR-AA application data, segmented reads/writes, F5 replay, peer handshake, diagnostic F2-to-58 encoding");
}
