/* Fit Meter God Mode: experimental control panel using raw 3DS ir:u.
 * Transport uses the documented IRU variable-length receive ring.
 * Hardware testing is still required. */
#include <3ds/types.h>
#include <3ds/result.h>
#include <3ds/svc.h>
#include <3ds/gfx.h>
#include <3ds/console.h>
#include <3ds/os.h>
#include <3ds/services/apt.h>
#include <3ds/services/hid.h>
#include <3ds/services/ir.h>
#include <3ds/ipc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <sys/stat.h>
#include <time.h>
#include "protocol.h"
#define RING_SIZE 0x4000
static u32 *shared;
static FILE *logfile;
static int active,abort_requested;
static u32 ring_seen;
static uint8_t pending[FM_MAX_FRAME*2];
static size_t pending_size, consumed;
static FmSession session;
static Result get_rx_count(u32 *count) {
 u32 *ipc=getThreadCommandBuffer(); ipc[0]=IPC_MakeHeader(7,0,0);
 Result r=svcSendSyncRequest(iruGetServHandle()); if(R_FAILED(r)) return r;
 *count=ipc[2]; return (Result)ipc[1];
}
static int start_rx(void) {
 ring_seen=0;
 Result r=IRU_StartRecvTransfer(RING_SIZE,1);
 active=R_SUCCEEDED(r); return active?0:-1;
}
static void stop_rx(void) {
 if(active) { u32 ignored; IRU_WaitRecvTransfer(&ignored); active=0; }
}
static void record(const char *dir,const uint8_t *p,size_t n) {
 if(!logfile) return;
 fprintf(logfile,"%llu %s ",(unsigned long long)osGetTime(),dir);
 for(size_t i=0;i<n;i++) fprintf(logfile,"%02x",p[i]);
 fputc('\n',logfile); fflush(logfile);
}
static int transmit(void *unused,const uint8_t *p,size_t n) {
 (void)unused; stop_rx();
 record("TX",p,n);
 Result r=iruSendData((u8 *)p,(u32)n,true);
 if(R_FAILED(r)) { printf("TX error %08lX\n",(unsigned long)r); return -1; }
 return start_rx();
}
static int receive(void *unused,FmFrame *frame,unsigned timeout_ms) {
 (void)unused;
 if(abort_requested)return -1;
 if(consumed) { memmove(pending,pending+consumed,pending_size-consumed); pending_size-=consumed; consumed=0; }
 u64 end=osGetTime()+timeout_ms;
 while(osGetTime()<end) {
  if(!aptMainLoop()) { abort_requested=1; return -1; }
  hidScanInput(); if(hidKeysDown()&KEY_START) { abort_requested=1; return -1; }
  if(!active && start_rx()) return -1;
  u32 count; Result r=get_rx_count(&count);
  if(R_FAILED(r)) { printf("RX count error %08lX\n",(unsigned long)r); return -1; }
  u32 delta=count-ring_seen;
  if(delta>RING_SIZE || delta>sizeof pending-pending_size) { printf("RX overrun\n"); return -1; }
  /* ir:u's shared-memory mapping is updated by the service; volatile prevents cached compiler reads. */
  volatile const u8 *ring=(volatile const u8 *)shared;
  while(ring_seen!=count) pending[pending_size++]=ring[(ring_seen++)%RING_SIZE];
  while(pending_size) {
   int n=fm_decode(pending,pending_size,frame);
   if(n>0) { consumed=(size_t)n; record("RX",pending,consumed); return 0; }
   if(!n) break;
   memmove(pending,pending+1,--pending_size);
  }
  svcSleepThread(1000000LL);
 }
 return -1;
}
static int save_data(const char *name,const uint8_t *p,size_t n) {
 char path[180]; snprintf(path,sizeof path,"sdmc:/3ds/fitmeterlab/%s-%llu.bin",name,(unsigned long long)osGetTime());
 FILE *f=fopen(path,"wb");
 if(!f) { printf("Cannot save %s\n",name); return -1; }
 size_t written=fwrite(p,1,n,f); int closed=fclose(f);
 printf("%s: %u bytes%s\n",name,(unsigned)n,(written==n && !closed)?" saved":" SAVE ERROR");
 return written==n && !closed?0:-1;
}
enum { CONNECT,IDENT,TIME_READ,HISTORY,READ_ARG,READ_CAP,CLOCK_WRITE,ICON_LOAD,
 ICON_EDIT,ICON_BANK,ICON_SEND,PAYLOAD_EDIT,WRITE_CMD,WRITE_ARG,WRITE_FILE,
 RAW_READ_CMD,RAW_READ,SEND_PACKET,LISTEN,TARGET,DEBUG_TRY,CLOSE,ITEMS };
static const char *items[]={"Connect","Read identity","Read time","Read history stream",
 "History/read argument","Read byte limit","Set clock from 3DS","Load icon.bin","Edit icon pixels",
 "Icon bank","Send icon","Edit payload.bin","Write command","Write argument/bank",
 "Send payload.bin","Read command","Run custom read","Send packet.bin verbatim",
 "Listen and log 3 seconds","Advertisement target","Try live sensor debug EXP","Disconnect"};
static const char *history_names[]={"METs","Altitude","Activity","Calories","Steps"};
static uint8_t icon[400],payload[32768],read_buffer[32768];
static size_t payload_size;
static int selection,history_cmd=6,target=3,connected,dirty=1;
static uint8_t write_cmd=0x85,read_cmd;
static uint16_t read_arg,write_arg,icon_bank,read_cap=4096;
static char status[120]="Experimental source: hardware validation pending.";
static int load_file(const char *name,uint8_t *p,size_t cap,size_t *size) {
 char path[128]; snprintf(path,sizeof path,"sdmc:/3ds/fitmeterlab/%s",name);
 FILE *f=fopen(path,"rb"); if(!f)return -1;
 *size=fread(p,1,cap,f); int extra=fgetc(f); int error=ferror(f); fclose(f);
 return (extra!=EOF || error)?-1:0;
}
static int store_file(const char *name,const uint8_t *p,size_t n) {
 char path[128]; snprintf(path,sizeof path,"sdmc:/3ds/fitmeterlab/%s",name);
 FILE *f=fopen(path,"wb"); if(!f)return -1;
 size_t got=fwrite(p,1,n,f); int r=fclose(f); return got==n && !r?0:-1;
}
static void finished(int result,const char *action) {
 snprintf(status,sizeof status,"%s: %s",action,result?"failed; inspect frames.log":"done");
 if(result && connected) { fm_close(&session); stop_rx(); connected=0; }
 dirty=1;
}
static unsigned icon_pixel(unsigned x,unsigned y) {
 unsigned i=(y/8)*80+x*2,bit=y%8;
 return ((icon[i]>>bit)&1)|(((icon[i+1]>>bit)&1)<<1);
}
static void icon_set(unsigned x,unsigned y,unsigned value) {
 unsigned i=(y/8)*80+x*2,mask=1u<<(y%8);
 icon[i]=(icon[i]&~mask)|((value&1)?mask:0);
 icon[i+1]=(icon[i+1]&~mask)|((value&2)?mask:0);
}
static void pixel(u8 *fb,int x,int y,u8 r,u8 g,u8 b) {
 if(x<0 || x>=320 || y<0 || y>=240)return;
 size_t i=((size_t)x*240+239-y)*3; fb[i]=b; fb[i+1]=g; fb[i+2]=r;
}
static void preview(int cursor,int cx,int cy) {
 u16 width,height; u8 *fb=gfxGetFramebuffer(GFX_BOTTOM,GFX_LEFT,&width,&height);
 (void)width;(void)height; memset(fb,24,320*240*3);
 for(int y=0;y<40;y++) for(int x=0;x<40;x++) {
  u8 v=(u8)(255-icon_pixel(x,y)*85);
  for(int a=0;a<4;a++)for(int b=0;b<4;b++)pixel(fb,80+x*4+a,40+y*4+b,v,v,v);
 }
 if(cursor)for(int i=0;i<4;i++) {
  pixel(fb,80+cx*4+i,40+cy*4,255,40,40);pixel(fb,80+cx*4+i,43+cy*4,255,40,40);
  pixel(fb,80+cx*4,40+cy*4+i,255,40,40);pixel(fb,83+cx*4,40+cy*4+i,255,40,40);
 }
}
static void screen_flip(void) { gfxFlushBuffers();gfxSwapBuffers();gspWaitForVBlank(); }
static void edit_icon(void) {
 int x=0,y=0; consoleClear();puts("FIT METER GOD MODE / ICON EDITOR\n\nD-pad: move pixel   A: cycle shade\nX: save icon.bin    B: return\nSTART: exit app\n\n40 x 40, four shades; bank format experimental.");
 while(aptMainLoop() && !abort_requested) {
  hidScanInput();u32 k=hidKeysDown();
  if(k&KEY_START){abort_requested=1;break;} if(k&KEY_B)break;
  if(k&KEY_LEFT)x=(x+39)%40;
  if(k&KEY_RIGHT)x=(x+1)%40;
  if(k&KEY_UP)y=(y+39)%40;
  if(k&KEY_DOWN)y=(y+1)%40;
  if(k&KEY_A)icon_set(x,y,(icon_pixel(x,y)+1)%4);
  if(k&KEY_X) { int r=store_file("icon.bin",icon,400);printf("\x1b[9;0H%s             ",r?"Save failed":"Saved icon.bin"); }
  preview(1,x,y);screen_flip();
 }
 dirty=1;
}
static void edit_payload(void) {
 size_t n=0;if(load_file("payload.bin",payload,sizeof payload,&n)) n=0;
 payload_size=n;if(!payload_size){payload[0]=0;payload_size=1;}
 size_t cursor=0;
 while(aptMainLoop() && !abort_requested) {
  consoleClear();puts("FIT METER GOD MODE / HEX EDITOR\nD-pad: cursor  A: +1  Y: -1\nSELECT: append byte  L: delete last\nX: save payload.bin  B: return\nSTART: exit app");
  printf("Bytes %u  Cursor %04X = %02X\n\n",(unsigned)payload_size,(unsigned)cursor,payload[cursor]);
  size_t page=(cursor/128)*128;
  for(size_t i=page;i<payload_size && i<page+128;i++) {
   if(i%8==0)printf("\n%04X ",(unsigned)i);
   printf(i==cursor?"\x1b[32m%02X\x1b[0m ":"%02X ",payload[i]);
  }
  preview(0,0,0);screen_flip();
  hidScanInput();u32 k=hidKeysDown();
  if(k&KEY_START){abort_requested=1;break;}if(k&KEY_B)break;
  if((k&KEY_LEFT)&&cursor)cursor--;
  if((k&KEY_RIGHT)&&cursor+1<payload_size)cursor++;
  if((k&KEY_UP)&&cursor>=8)cursor-=8;
  if((k&KEY_DOWN)&&cursor+8<payload_size)cursor+=8;
  if(k&KEY_A)payload[cursor]++;
  if(k&KEY_Y)payload[cursor]--;
  if((k&KEY_SELECT)&&payload_size<sizeof payload){cursor=payload_size;payload[payload_size++]=0;}
  if((k&KEY_L)&&payload_size>1){payload_size--;if(cursor>=payload_size)cursor=payload_size-1;}
  if(k&KEY_X) { int r=store_file("payload.bin",payload,payload_size);snprintf(status,sizeof status,"payload.bin %s (%u bytes)",r?"save failed":"saved",(unsigned)payload_size); }
 }
 dirty=1;
}
static void draw_menu(void) {
 consoleClear();printf("FIT METER GOD MODE 0.2 / EXPERIMENTAL\nLink: %s  cid %02X\n",connected?"connected":"closed",session.cid);
 puts("D-pad select/change  A run  L faster  START exit");
 for(int i=0;i<ITEMS;i++) {
  printf(i==selection?"\x1b[32m> %-27s":"\x1b[0m  %-27s",items[i]);
  switch(i) {
   case HISTORY:printf("%s",history_names[history_cmd-2]);break;
   case READ_ARG:printf("%04X",read_arg);break;
   case READ_CAP:printf("%u",read_cap);break;
   case ICON_BANK:printf("%04X",icon_bank);break;
   case WRITE_CMD:{static const char *names[]={"Ident","Time","Locale","Icon","Mii","Personal"};printf("%02X %s",write_cmd,write_cmd<=0x85?names[write_cmd-0x80]:"EXP");break;}
   case WRITE_ARG:printf("%04X",write_arg);break;
   case RAW_READ_CMD:printf("%02X",read_cmd);break;
   case TARGET:printf("%s",target==3?"Wii U":"Peer EXP");break;
   default:break;
  }
  printf("\x1b[0m\n");
 }
 printf("\n%.49s\n%.49s",status,status[0] && strlen(status)>49?status+49:"");
 dirty=0;
}
static void adjust(int direction,int fast) {
 unsigned step=fast?256:1;
 switch(selection) {
  case HISTORY:history_cmd=2+(history_cmd-2+direction+5)%5;break;
  case READ_ARG:read_arg=(uint16_t)(read_arg+direction*(int)step);break;
  case READ_CAP:{int c=read_cap+direction*(fast?4096:256);if(c<256)c=256;if(c>32768)c=32768;read_cap=(uint16_t)c;break;}
  case ICON_BANK:icon_bank=(uint16_t)(icon_bank+direction*(int)step);break;
  case WRITE_CMD:write_cmd=0x80|((write_cmd+direction)&0x7f);break;
  case WRITE_ARG:write_arg=(uint16_t)(write_arg+direction*(int)step);break;
  case RAW_READ_CMD:read_cmd=(read_cmd+direction)&0x7f;break;
  case TARGET:target=target==3?4:3;break;
  default:break;
 }
 dirty=1;
}
static void run_read(uint8_t cmd,uint16_t arg,size_t cap) {
 size_t n=0;int r=fm_read(&session,cmd,arg,read_buffer,cap,&n);
 char name[24];snprintf(name,sizeof name,"read-%02X-%s",cmd,r?"partial":"ok");
 int saved=(!r || n)?save_data(name,read_buffer,n):-1;
 finished(r,"Read");
 size_t used=(size_t)snprintf(status,sizeof status,"Read %02X: %u bytes %s, SD %s. ",cmd,(unsigned)n,r?"partial/error":"OK",saved?"error":"saved");
 for(size_t i=0;i<n && i<12 && used+4<sizeof status;i++)used+=(size_t)snprintf(status+used,sizeof status-used,"%02X ",read_buffer[i]);
}
static void run_action(int usable) {
 if(selection==ICON_EDIT){edit_icon();return;}
 if(selection==PAYLOAD_EDIT){edit_payload();return;}
 if(selection==ICON_LOAD){size_t n;finished(load_file("icon.bin",icon,400,&n)||n!=400,"Load icon");return;}
 if(!usable){snprintf(status,sizeof status,"IR unavailable; check service result.");dirty=1;return;}
 if(selection==CONNECT) {
  fm_close(&session);stop_rx();pending_size=consumed=0;connected=0;
  printf("Listening for %s advertisement...\n",target==3?"Wii U":"peer meter");
  screen_flip();
  int r=start_rx() || fm_connect_target(&session,(uint8_t)target);
  connected=!r;finished(r,"Connect");return;
 }
 if(selection==DEBUG_TRY) {
  /* Candidate route only: role-3 acceptance + FF write carrying F2.
   * The complete diagnostic payload and real-world activation are unverified.
   * F0/F1 diagnostics have storage side effects and are not used here. */
  fm_close(&session);stop_rx();pending_size=consumed=0;connected=0;
  puts("Trying peer link + FF/F2 live sensors...\nHold meter center button and align IR.");screen_flip();
  int r=start_rx() || fm_connect_target(&session,4);
  if(!r){uint8_t diagnostic=0xf2;r=fm_write_raw(&session,0xff,0,&diagnostic,1);}
  if(r){fm_close(&session);snprintf(status,sizeof status,"Debug attempt failed. Check frames.log; entry remains unverified.");}
  else snprintf(status,sizeof status,"Debug request ACK received. Check meter screen; activation unverified.");
  /* A meter in the sensor loop may no longer process normal link commands. */
  session.cid=0;stop_rx();dirty=1;return;
 }
 if(selection==CLOSE){finished(fm_close(&session),"Disconnect");stop_rx();connected=0;return;}
 if(selection==LISTEN) {
  if(connected){snprintf(status,sizeof status,"Disconnect before passive listening.");dirty=1;return;}
  pending_size=consumed=0;FmFrame f;int r=receive(NULL,&f,3000);
  if(!r)snprintf(status,sizeof status,"Logged frame cid %02X, %u bytes",f.cid,(unsigned)f.size);
  else snprintf(status,sizeof status,"No complete frame in 3 seconds.");
  stop_rx();dirty=1;return;
 }
 if(selection==SEND_PACKET){size_t n;int r=load_file("packet.bin",payload,FM_MAX_FRAME,&n);if(!r)r=n?transmit(NULL,payload,n):-1;finished(r,"Raw packet send");return;}
 if(selection==READ_ARG || selection==READ_CAP || selection==ICON_BANK || selection==WRITE_CMD || selection==WRITE_ARG || selection==RAW_READ_CMD || selection==TARGET)return;
 if(!connected){snprintf(status,sizeof status,"Connect before sending application commands.");dirty=1;return;}
 switch(selection) {
  case IDENT:run_read(0,0,9);break;
  case TIME_READ:run_read(1,0,6);break;
  case HISTORY:run_read((uint8_t)history_cmd,read_arg?read_arg:read_cap,read_cap);break;
  case RAW_READ:run_read(read_cmd,read_arg,read_cap);break;
  case CLOCK_WRITE:{time_t now=time(NULL);struct tm *t=localtime(&now);int r=-1;
   if(t && t->tm_year>=100 && t->tm_year<=355){uint8_t p[]={0,(uint8_t)(t->tm_year-100),(uint8_t)(t->tm_mon+1),(uint8_t)t->tm_mday,(uint8_t)t->tm_hour,(uint8_t)t->tm_min};r=fm_write(&session,0x81,0,p,6);}finished(r,"Clock write");break;}
  case ICON_SEND:finished(fm_write(&session,0x83,icon_bank,icon,400),"Icon write");break;
  case WRITE_FILE:{size_t n;int r=load_file("payload.bin",payload,sizeof payload,&n);if(!r)r=fm_write_raw(&session,write_cmd,write_arg,payload,n);finished(r,"Custom write");break;}
  default:break;
 }
}
int main(void) {
 gfxInitDefault();consoleInit(GFX_TOP,NULL);
 puts("Fit Meter God Mode / experimental IR tools");
 mkdir("sdmc:/3ds/fitmeterlab",0777);logfile=fopen("sdmc:/3ds/fitmeterlab/frames.log","a");
 if(!logfile)puts("SD log could not be opened.");
 shared=memalign(0x1000,RING_SIZE);Result r=shared?iruInit(shared,RING_SIZE):(Result)-1;
 int initialized=R_SUCCEEDED(r);if(initialized)r=IRU_SetBitRate(3);
 int usable=initialized && R_SUCCEEDED(r);session.tx=transmit;session.rx=receive;
 snprintf(status,sizeof status,"IR %08lX. Connect to start; writes change meter data.",(unsigned long)r);
 size_t n;if(load_file("icon.bin",icon,400,&n)||n!=400)memset(icon,0,sizeof icon);
 while(aptMainLoop() && !abort_requested) {
  hidScanInput();u32 k=hidKeysDown();if(k&KEY_START)break;
  if(k&KEY_UP){selection=(selection+ITEMS-1)%ITEMS;dirty=1;}
  if(k&KEY_DOWN){selection=(selection+1)%ITEMS;dirty=1;}
  if(k&KEY_LEFT)adjust(-1,(hidKeysHeld()&KEY_L)!=0);
  if(k&KEY_RIGHT)adjust(1,(hidKeysHeld()&KEY_L)!=0);
  if(k&KEY_A)run_action(usable);
  if(!connected && session.cid){fm_close(&session);stop_rx();}
  if(dirty)draw_menu();
  preview(0,0,0);screen_flip();
 }
 if(usable){fm_close(&session);stop_rx();}if(initialized)iruExit();
 if(logfile)fclose(logfile);
 gfxExit();return 0;
}
