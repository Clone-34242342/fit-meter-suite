#include "app_install.h"
#include <stdio.h>
#include <string.h>
static uint32_t checksum(uint32_t crc,const unsigned char *p,unsigned n){while(n--){crc^=*p++;for(int i=0;i<8;i++)crc=(crc>>1)^((crc&1)?0xedb88320u:0);}return crc;}
int app_fingerprint(const char *path,uint32_t *size,uint32_t *crc){
 FILE *f=fopen(path,"rb");if(!f)return -1;unsigned char block[4096];uint32_t total=0,value=0xffffffff;size_t n;int valid=1;
 while((n=fread(block,1,sizeof block,f))){if(!total && (n<4 || memcmp(block,"3DSX",4)))valid=0;total+=(uint32_t)n;value=checksum(value,block,n);if(total>2097152){valid=0;break;}}
 if(ferror(f) || total<32)valid=0;
 fclose(f);if(!valid)return -1;*size=total;*crc=value^0xffffffff;return 0;
}
int app_install(const char *source,const char *dest,uint32_t size,uint32_t crc){
 uint32_t got_size,got_crc;if(!size || app_fingerprint(source,&got_size,&got_crc) || got_size!=size || got_crc!=crc)return -1;
 char temp[300],previous[300];if(snprintf(temp,sizeof temp,"%s.next",dest)>=(int)sizeof temp || snprintf(previous,sizeof previous,"%s.previous",dest)>=(int)sizeof previous)return -1;
 FILE *in=fopen(source,"rb");if(!in)return -1;FILE *out=fopen(temp,"wb");if(!out){fclose(in);return -1;}
 unsigned char block[4096];size_t n;int failed=0;
 while((n=fread(block,1,sizeof block,in)))if(fwrite(block,1,n,out)!=n){failed=1;break;}
 if(ferror(in))failed=1;
 fclose(in);if(fclose(out))failed=1;
 if(failed || app_fingerprint(temp,&got_size,&got_crc) || got_size!=size || got_crc!=crc){remove(temp);return -1;}
 /* Keep a recoverable previous image, including when the FAT rename fails. */
 FILE *old=fopen(dest,"rb");int existed=old!=NULL;if(old)fclose(old);
 if(existed){remove(previous);if(rename(dest,previous)){remove(temp);return -1;}}
 if(rename(temp,dest)){if(existed)rename(previous,dest);return -1;}
 return 0;
}
