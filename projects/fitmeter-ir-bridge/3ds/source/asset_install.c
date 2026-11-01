#include "asset_install.h"
#include <stdio.h>
#include <string.h>
#include <errno.h>
static int verified(const char *path,uint32_t expected){
 FILE *f=fopen(path,"rb");if(!f)return 0;
 unsigned char data[4096];size_t n;unsigned total=0;uint32_t crc=0xffffffff;
 while((n=fread(data,1,sizeof data,f))){
  total+=(unsigned)n;if(total>65536)break;
  for(size_t i=0;i<n;i++){crc^=data[i];for(unsigned b=0;b<8;b++)crc=(crc>>1)^((crc&1)?0xedb88320u:0);}
 }
 int valid=!ferror(f) && total==65536 && (crc^0xffffffff)==expected;
 if(fclose(f))valid=0;
 return valid;
}
int fm_asset_install(const char *staged,const char *target,uint32_t crc){
 if(!staged || !target || !strcmp(staged,target) || !verified(staged,crc))return FM_ASSET_INVALID;
 char previous[300];if(snprintf(previous,sizeof previous,"%s.previous",target)>=(int)sizeof previous)return FM_ASSET_INVALID;
 errno=0;FILE *old=fopen(target,"rb");int existed=old!=NULL;
 if(old){if(fclose(old))return FM_ASSET_BACKUP;}
 else if(errno!=ENOENT)return FM_ASSET_BACKUP;
 if(existed){
  /* FAT rename does not overwrite a destination. Keep the current save
   * recoverable and remove only an obsolete backup of an older commit. */
  if(remove(previous) && errno!=ENOENT)return FM_ASSET_BACKUP;
  if(rename(target,previous))return FM_ASSET_BACKUP;
 }
 if(rename(staged,target)){
  int install_errno=errno;
  if(existed && rename(previous,target))return FM_ASSET_ROLLBACK;
  errno=install_errno;return FM_ASSET_INSTALL;
 }
 if(!verified(target,crc)){
  if(remove(target) || (existed && rename(previous,target)))return FM_ASSET_ROLLBACK;
  return FM_ASSET_INVALID;
 }
 return 0;
}
