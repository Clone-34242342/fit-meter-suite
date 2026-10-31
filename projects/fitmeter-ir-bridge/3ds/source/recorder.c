#include "recorder.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <time.h>
#define LIMIT (1024u*1024u)
static uint8_t *buffer;
static size_t used,raw_bytes;
static unsigned capture_id;
static FILE *file;
static const char *error="";
static void put32(uint8_t *p,uint32_t x){p[0]=x>>24;p[1]=x>>16;p[2]=x>>8;p[3]=x;}
static void put64(uint8_t *p,uint64_t x){put32(p,x>>32);put32(p+4,(uint32_t)x);}
static unsigned name_id(const char *name){
 if(strncmp(name,"capture-",8))return 0;
 const char *p=strrchr(name,'-');if(!p || strlen(p)!=11 || strcmp(p+7,".fmr"))return 0;
 unsigned id=0;for(int i=1;i<=6;i++){if(p[i]<'0' || p[i]>'9')return 0;id=id*10+(unsigned)(p[i]-'0');}return id;
}
int recorder_path(const char *dir,unsigned id,char *path,size_t cap){
 DIR *d=opendir(dir);if(!d)return -1;struct dirent *e;int result=-1;
 while((e=readdir(d)))if(id && name_id(e->d_name)==id){result=snprintf(path,cap,"%s/%s",dir,e->d_name)<(int)cap?0:-1;break;}
 closedir(d);return result;
}
/* This installation uses America/New_York. osGetTime's epoch is 1900.
 * Apply the post-2007 US DST rule without depending on newlib's timezone setup. */
static void local_date(uint64_t wall_ms,struct tm *out){
 time_t utc=(time_t)((int64_t)(wall_ms/1000)-2208988800LL);struct tm t=*gmtime(&utc);
 int dst=t.tm_mon>2 && t.tm_mon<10;
 int first_weekday=((t.tm_wday-(t.tm_mday-1))%7+7)%7;int sunday=1+(7-first_weekday)%7;
 if(t.tm_mon==2){int day=sunday+7;dst=t.tm_mday>day || (t.tm_mday==day && t.tm_hour>=7);}
 if(t.tm_mon==10)dst=t.tm_mday<sunday || (t.tm_mday==sunday && t.tm_hour<6);
 utc-=dst?14400:18000;*out=*gmtime(&utc);
}
int recorder_active(void){return file!=NULL;}
unsigned recorder_id(void){return capture_id;}
size_t recorder_bytes(void){return raw_bytes;}
const char *recorder_error(void){return error;}
int recorder_begin(const char *dir,uint64_t wall_ms,unsigned baud){
 if(file)return -1;
 error="";raw_bytes=0;used=0;
 if(!buffer)buffer=malloc(LIMIT);
 if(!buffer){error="Not enough memory";return -1;}
 /* Scan existing names on every start so relaunch never overwrites a recording. */
 unsigned highest=0;DIR *d=opendir(dir);if(!d){error="Cannot open captures folder";return -1;}
 struct dirent *e;while((e=readdir(d))){unsigned id=name_id(e->d_name);if(id>highest)highest=id;}closedir(d);
 if(highest>=999999){error="Capture IDs exhausted";return -1;}
 capture_id=highest+1;char path[256];struct tm date;local_date(wall_ms,&date);
 snprintf(path,sizeof path,"%s/capture-%04d-%02d-%02d_%02d-%02d-%02d-%06u.fmr",dir,date.tm_year+1900,date.tm_mon+1,date.tm_mday,date.tm_hour,date.tm_min,date.tm_sec,capture_id);
 file=fopen(path,"wb");if(!file){error="Cannot create capture";return -1;}
 memcpy(buffer,"FMR1",4);put64(buffer+4,wall_ms);put32(buffer+12,baud);used=16;
 return 0;
}
int recorder_append(uint64_t elapsed_us,const uint8_t *bytes,size_t size){
 if(!file || !size)return 0;
 if(size>LIMIT-12 || used>LIMIT-12-size){error="Capture buffer full; recording stopped";return -1;}
 put64(buffer+used,elapsed_us);put32(buffer+used+8,(uint32_t)size);memcpy(buffer+used+12,bytes,size);used+=12+size;raw_bytes+=size;return 0;
}
int recorder_end(uint64_t duration_us,unsigned dropped){
 if(!file)return -1;
 /* Final record length 0 carries duration and dropped-byte count. Its presence
  * distinguishes a complete recording from an interrupted/partial save. */
 uint8_t footer[16];put64(footer,duration_us);put32(footer+8,0);put32(footer+12,dropped);
 int failed=fwrite(buffer,1,used,file)!=used;
 if(fwrite(footer,1,sizeof footer,file)!=sizeof footer)failed=1;
 if(fclose(file))failed=1;
 file=NULL;if(failed){error="SD save failed";return -1;}return 0;
}
int recorder_list(const char *dir,unsigned after,char *out,size_t cap){
 unsigned ids[32],count=0;DIR *d=opendir(dir);if(!d)return -1;
 struct dirent *e;
 while((e=readdir(d))){unsigned id=name_id(e->d_name);if(!id || id<=after)continue;
  unsigned pos=0;while(pos<count && ids[pos]<id)pos++;
  if(pos>=32)continue;
  if(count<32)count++;
  for(unsigned i=count-1;i>pos;i--)ids[i]=ids[i-1];
  ids[pos]=id;
 }
 closedir(d);size_t used_out=(size_t)snprintf(out,cap,"{\"recording\":%s,\"capture_id\":%u,\"raw_bytes\":%lu,\"ids\":[",file?"true":"false",capture_id,(unsigned long)raw_bytes);
 for(unsigned i=0;i<count;i++){if(used_out>=cap)return -1;used_out+=(size_t)snprintf(out+used_out,cap-used_out,"%s%u",i?",":"",ids[i]);}
 if(used_out>=cap)return -1;
 used_out+=(size_t)snprintf(out+used_out,cap-used_out,"],\"files\":[");
 for(unsigned i=0;i<count;i++){char path[300];if(recorder_path(dir,ids[i],path,sizeof path))return -1;const char *name=strrchr(path,'/');if(used_out>=cap)return -1;used_out+=(size_t)snprintf(out+used_out,cap-used_out,"%s{\"id\":%u,\"name\":\"%s\"}",i?",":"",ids[i],name?name+1:path);}
 if(used_out>=cap)return -1;
 used_out+=(size_t)snprintf(out+used_out,cap-used_out,"],\"next_after\":%u}",count?ids[count-1]:after);
 return used_out<cap?(int)used_out:-1;
}
int recorder_read(const char *dir,unsigned id,unsigned offset,uint8_t *out,size_t cap){
 if(!id || id>999999 || (file && id==capture_id))return -1;
 char path[300];if(recorder_path(dir,id,path,sizeof path))return -1;FILE *f=fopen(path,"rb");if(!f)return -1;
 if(fseek(f,offset,SEEK_SET)){fclose(f);return -1;}size_t size=fread(out,1,cap,f);int failed=ferror(f);fclose(f);return failed?-1:(int)size;
}
