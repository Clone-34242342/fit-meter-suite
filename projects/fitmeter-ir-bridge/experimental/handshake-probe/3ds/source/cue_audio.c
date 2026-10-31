/* Small network Ogg Vorbis cue player. Decoder/network work stays off the IR thread. */
#include "cue_audio.h"
#include <tremor/ivorbisfile.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <unistd.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define AUDIO_PORT 33335
#define FRAMES_PER_BUFFER 3840
#define PCM_BYTES (FRAMES_PER_BUFFER*2*sizeof(s16))
static volatile bool quitting,wanted,skip_requested;
static volatile int state;
static volatile int stream_fd=-1;
static Thread worker;
static char server[64],track_title[256]="Buffering music...";
static LightLock title_lock;
static int ndsp_started;
static s16 *pcm;
static ndspWaveBuf waves[3];

static int wait_read(int fd){
 while(!quitting && !skip_requested){fd_set set;FD_ZERO(&set);FD_SET(fd,&set);struct timeval t={0,50000};int r=select(fd+1,&set,NULL,NULL,&t);if(r>0)return 0;if(r<0 && errno!=EINTR)return -1;}
 return -1;
}
static size_t read_stream(void *out,size_t size,size_t count,void *source){
 (void)source;if(!size || count>SIZE_MAX/size)return 0;
 size_t want=size*count,got=0;
 while(got<want && !quitting && !skip_requested){int fd=stream_fd;if(fd<0 || wait_read(fd))break;int n=recv(fd,(u8 *)out+got,want-got,0);if(n<=0)break;got+=(size_t)n;}
 return got/size;
}
static int hex_digit(char c){if(c>='0' && c<='9')return c-'0';if(c>='a' && c<='f')return c-'a'+10;if(c>='A' && c<='F')return c-'A'+10;return -1;}
static void update_title(const char *header){
 char decoded[256]="Mario Kart World";const char *p=strstr(header,"\r\nX-Track-Title: ");
 if(p){p+=17;size_t n=0;while(*p && *p!='\r' && *p!='\n' && n+1<sizeof decoded){
  unsigned char c=(unsigned char)*p++;
  if(c=='%' && p[0] && p[1] && hex_digit(p[0])>=0 && hex_digit(p[1])>=0){c=(unsigned char)((hex_digit(p[0])<<4)|hex_digit(p[1]));p+=2;}
  if(c>=32 && c!=127)decoded[n++]=(char)c;
 }decoded[n]=0;}
 LightLock_Lock(&title_lock);snprintf(track_title,sizeof track_title,"%s",decoded);LightLock_Unlock(&title_lock);
}
void cue_audio_get_title(char *out,size_t capacity){if(!capacity)return;LightLock_Lock(&title_lock);snprintf(out,capacity,"%s",track_title);LightLock_Unlock(&title_lock);}
static int open_stream(void){
 int fd=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);if(fd<0)return -1;
 stream_fd=fd;struct sockaddr_in addr;memset(&addr,0,sizeof addr);addr.sin_family=AF_INET;addr.sin_port=htons(AUDIO_PORT);addr.sin_addr.s_addr=inet_addr(server);
 if(connect(fd,(struct sockaddr *)&addr,sizeof addr)<0){close(fd);stream_fd=-1;return -1;}
 const char request[]="GET /cue.ogg HTTP/1.0\r\nConnection: close\r\n\r\n";
 size_t sent=0;while(sent<sizeof request-1 && !quitting){int n=send(fd,request+sent,sizeof request-1-sent,0);if(n<=0)break;sent+=(size_t)n;}
 char header[2048];size_t n=0;
 while(n+1<sizeof header && !quitting){if(read_stream(header+n,1,1,NULL)!=1)break;n++;if(n>=4 && !memcmp(header+n-4,"\r\n\r\n",4))break;}
 header[n]=0;
 if(sent!=sizeof request-1 || n<4 || strncmp(header,"HTTP/1.",7) || !strstr(header," 200 ") || memcmp(header+n-4,"\r\n\r\n",4)){close(fd);stream_fd=-1;return -1;}
 update_title(header);
 return 0;
}
static void audio_worker(void *unused){
 (void)unused;
 while(!quitting){
  skip_requested=false;state=0;
  if(open_stream()){state=-2;for(int i=0;i<20 && !quitting;i++)svcSleepThread(50000000LL);continue;}
  OggVorbis_File vorbis;ov_callbacks cb={read_stream,NULL,NULL,NULL};
  int opened=ov_open_callbacks(server,&vorbis,NULL,0,cb);
  if(opened){state=-3;close(stream_fd);stream_fd=-1;svcSleepThread(200000000LL);continue;}
  vorbis_info *info=ov_info(&vorbis,-1);
  if(!info || info->channels!=2 || info->rate!=32000){state=-4;ov_clear(&vorbis);close(stream_fd);stream_fd=-1;svcSleepThread(200000000LL);continue;}
  ndspChnReset(0);ndspChnSetInterp(0,NDSP_INTERP_LINEAR);ndspChnSetRate(0,32000);ndspChnSetFormat(0,NDSP_FORMAT_STEREO_PCM16);ndspChnSetPaused(0,true);
  memset(waves,0,sizeof waves);
  for(int i=0;i<3;i++){waves[i].data_pcm16=pcm+i*(PCM_BYTES/sizeof(s16));waves[i].status=NDSP_WBUF_DONE;}
  bool ended=false,played=false;int filled=0;
  while(!quitting && !ended && !skip_requested){
   /* A completed test discards the old stream; the next GET selects a new song. */
   if(played && !wanted)break;
   if(wanted)played=true;
   ndspChnSetPaused(0,!wanted);
   for(int i=0;i<3 && !quitting && !skip_requested;i++){
    if(waves[i].status!=NDSP_WBUF_DONE)continue;
    size_t bytes=0;
    while(bytes<PCM_BYTES && !quitting && !skip_requested){long n=ov_read(&vorbis,(char *)waves[i].data_pcm16+bytes,PCM_BYTES-bytes,NULL);if(n==OV_HOLE)continue;if(n<=0){ended=true;break;}bytes+=(size_t)n;}
    if(bytes){waves[i].nsamples=bytes/(2*sizeof(s16));DSP_FlushDataCache(waves[i].data_pcm16,bytes);ndspChnWaveBufAdd(0,&waves[i]);filled++;if(filled>=3)state=1;}
    if(ended)break;
   }
   svcSleepThread(5000000LL);
  }
  /* Let the final queued PCM finish before selecting the next song. */
  if(ended){
   bool pending=true;
   while(!quitting && wanted && pending && !skip_requested){
    pending=false;for(int i=0;i<3;i++)if(waves[i].status!=NDSP_WBUF_DONE)pending=true;
    if(pending)svcSleepThread(5000000LL);
   }
  }
  ndspChnReset(0);ov_clear(&vorbis);if(stream_fd>=0){close(stream_fd);stream_fd=-1;}
 }
 state=0;
}
Result cue_audio_init(const char *host){
 LightLock_Init(&title_lock);snprintf(server,sizeof server,"%s",host);Result r=ndspInit();if(R_FAILED(r)){state=-1;return r;}ndsp_started=1;
 pcm=linearAlloc(PCM_BYTES*3);if(!pcm){state=-5;ndspExit();ndsp_started=0;return (Result)-1;}
 ndspSetOutputMode(NDSP_OUTPUT_STEREO);quitting=false;wanted=false;
 s32 priority=0x30;svcGetThreadPriority(&priority,CUR_THREAD_HANDLE);
 worker=threadCreate(audio_worker,NULL,64*1024,priority,-1,false);
 if(!worker){linearFree(pcm);pcm=NULL;ndspExit();ndsp_started=0;state=-6;return (Result)-1;}
 return 0;
}
void cue_audio_set_active(bool active){wanted=active;}
void cue_audio_skip(void){skip_requested=true;state=0;LightLock_Lock(&title_lock);snprintf(track_title,sizeof track_title,"Skipping to next song...");LightLock_Unlock(&title_lock);}
int cue_audio_state(void){return state;}
void cue_audio_exit(void){
 if(!ndsp_started)return;
 quitting=true;wanted=false;
 if(stream_fd>=0)shutdown(stream_fd,SHUT_RDWR);
 if(worker){threadJoin(worker,UINT64_MAX);threadFree(worker);worker=NULL;}
 ndspChnReset(0);linearFree(pcm);pcm=NULL;ndspExit();ndsp_started=0;
}
