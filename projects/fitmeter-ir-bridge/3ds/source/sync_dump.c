#include "sync_dump.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <dirent.h>
#include <time.h>
static const unsigned lengths[7]={9,6,10080,10080,10080,120,120};
void fm_sync_init(FmSyncDump *d){
 memset(d,0,sizeof *d);unsigned offset=0;d->close_result=-1;
 for(unsigned i=0;i<7;i++){d->records[i].command=i;d->records[i].argument=i<2?0:lengths[i];d->records[i].offset=offset;d->records[i].result=FM_SYNC_UNATTEMPTED;offset+=lengths[i];}
}
int fm_sync_collect(FmSession *s,FmSyncDump *d,const uint8_t *identity){
 fm_sync_init(d);int failed=0;
 for(unsigned i=0;i<7;i++){
  FmSyncRecord *r=d->records+i;size_t n=0;
  if(i==0 && identity){memcpy(d->data+r->offset,identity,9);n=9;r->result=0;}
  else r->result=fm_read(s,i,r->argument,d->data+r->offset,lengths[i],&n);
  r->size=(uint32_t)n;
  if(r->result || n!=lengths[i]){failed=1;break;}
 }
 d->close_result=fm_close(s);d->complete=!failed && !d->close_result;return d->complete?0:-1;
}
static void put32(uint8_t *p,uint32_t v){p[0]=v>>24;p[1]=v>>16;p[2]=v>>8;p[3]=v;}
static uint32_t crc32(uint32_t c,const uint8_t *p,size_t n){while(n--){c^=*p++;for(unsigned i=0;i<8;i++)c=(c>>1)^((c&1)?0xedb88320u:0);}return c;}
static unsigned name_id(const char *name){
 if(strncmp(name,"meter-sync-",11))return 0;const char *p=strrchr(name,'-');
 if(!p || strlen(p)!=11 || strcmp(p+7,".fmd"))return 0;unsigned id=0;
 for(unsigned i=1;i<=6;i++){if(p[i]<'0' || p[i]>'9')return 0;id=id*10+p[i]-'0';}return id;
}
static int find(const char *dir,unsigned id,char *path,size_t cap){
 if(!id || id>999999)return -1;DIR *d=opendir(dir);if(!d)return -1;int result=-1;struct dirent *e;
 while((e=readdir(d)))if(name_id(e->d_name)==id){result=snprintf(path,cap,"%s/%s",dir,e->d_name)<(int)cap?0:-1;break;}
 closedir(d);return result;
}
int fm_sync_archive(const char *dir,uint64_t wall_ms,const FmSyncDump *d,const uint8_t *trace,uint32_t trace_size,uint32_t dropped,unsigned *id){
 if(trace_size>196608 || (trace_size && !trace))return -1;
 DIR *folder=opendir(dir);if(!folder)return -1;unsigned highest=0;struct dirent *e;
 while((e=readdir(folder))){unsigned n=name_id(e->d_name);if(n>highest)highest=n;}closedir(folder);if(highest>=999999)return -1;
 char path[512],part[528];time_t now=(time_t)((int64_t)(wall_ms/1000)-2208988800LL);struct tm date=*gmtime(&now);
 if(snprintf(path,sizeof path,"%s/meter-sync-%04d%02d%02d-%02d%02d%02d-%06u.fmd",dir,date.tm_year+1900,date.tm_mon+1,date.tm_mday,date.tm_hour,date.tm_min,date.tm_sec,highest+1)>=(int)sizeof path)return -1;
 snprintf(part,sizeof part,"%s.part",path);FILE *f=fopen(part,"wb");if(!f)return -1;
 uint8_t header[32]={0};memcpy(header,"FMD1",4);put32(header+4,d->complete?0:1);put32(header+8,wall_ms>>32);put32(header+12,(uint32_t)wall_ms);put32(header+16,7);put32(header+20,trace_size);put32(header+24,dropped);
 int failed=fwrite(header,1,32,f)!=32;uint32_t crc=0xffffffff;
 for(unsigned i=0;i<7 && !failed;i++){
  const FmSyncRecord *r=d->records+i;
  if(r->command!=i || r->size>lengths[i] || r->offset>FM_SYNC_DATA_MAX-r->size){failed=1;break;}
  uint8_t meta[12]={i,(uint8_t)(r->result!=0)};meta[2]=r->argument>>8;meta[3]=r->argument;put32(meta+4,r->size);put32(meta+8,(uint32_t)r->result);
  crc=crc32(crc,meta,12);crc=crc32(crc,d->data+r->offset,r->size);
  failed=fwrite(meta,1,12,f)!=12 || fwrite(d->data+r->offset,1,r->size,f)!=r->size;
 }
 if(!failed){crc=crc32(crc,trace,trace_size);failed=fwrite(trace,1,trace_size,f)!=trace_size;}
 put32(header+28,crc^0xffffffff);if(fseek(f,0,SEEK_SET) || fwrite(header,1,32,f)!=32)failed=1;
 if(fclose(f))failed=1;if(failed || rename(part,path)){remove(part);return -1;}if(id)*id=highest+1;return 0;
}
int fm_sync_list(const char *dir,unsigned after,char *out,size_t cap){
 unsigned ids[32],n=0;DIR *d=opendir(dir);if(!d)return -1;struct dirent *e;
 while((e=readdir(d))){unsigned id=name_id(e->d_name);if(!id || id<=after)continue;unsigned pos=0;while(pos<n && ids[pos]<id)pos++;if(pos>=32)continue;if(n<32)n++;for(unsigned j=n-1;j>pos;j--)ids[j]=ids[j-1];ids[pos]=id;}closedir(d);
 size_t used=snprintf(out,cap,"{\"dumps\":[");
 for(unsigned i=0;i<n;i++){char path[512];if(find(dir,ids[i],path,sizeof path))return -1;const char *name=strrchr(path,'/');FILE *f=fopen(path,"rb");if(!f)return -1;if(fseek(f,0,SEEK_END)){fclose(f);return -1;}long size=ftell(f);fclose(f);if(size<0 || used>=cap)return -1;used+=snprintf(out+used,cap-used,"%s{\"id\":%u,\"name\":\"%s\",\"size\":%ld}",i?",":"",ids[i],name+1,size);}
 if(used>=cap)return -1;used+=snprintf(out+used,cap-used,"],\"next_after\":%u}",n?ids[n-1]:after);return used<cap?(int)used:-1;
}
int fm_sync_read_file(const char *dir,unsigned id,unsigned offset,uint8_t *out,size_t cap){
 if(offset>262144)return -1;char path[512];if(find(dir,id,path,sizeof path))return -1;FILE *f=fopen(path,"rb");if(!f)return -1;if(fseek(f,offset,SEEK_SET)){fclose(f);return -1;}size_t n=fread(out,1,cap,f);int failed=ferror(f);fclose(f);return failed?-1:(int)n;
}
