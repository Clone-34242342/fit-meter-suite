/* Current-console-day activity estimates. Only virtual MET history is replaced.
 * The ROM still serializes/compresses every minute and reads the result for IR. */
#ifndef FM_ACTIVITY_HISTORY_H
#define FM_ACTIVITY_HISTORY_H
#define FM_MET_START 0x8512u
#define FM_MET_SIZE 10080u
static unsigned activity_building,activity_cursor,activity_minutes,activity_resume;
static unsigned activity_disabled;
static unsigned activity_valid,activity_day,activity_hash,activity_minute,activity_saved_met;
static unsigned char activity_base[10080],activity_regs[7];
static uint16_t activity_hours[24];
static const unsigned activity_addresses[7]={0xff742,0xff743,0xff750,0xff751,0xff758,0xff75a,0xff75b};
static uint32_t activity_checksum(const unsigned char *p,unsigned n){uint32_t h=2166136261u;while(n--){h^=*p++;h*=16777619u;}return h;}
static unsigned activity_code(unsigned minute,unsigned end){
 unsigned hour=minute/60,width=hour==end/60?end%60:60;
 if(!width || !activity_hours[hour])return 0;
 /* Illustrative walking only: 100 steps/minute -> 3 MET; uniform hour mean.
  * Native encoding is tenths MET above resting 1 MET. Not measured intensity. */
 unsigned code=((unsigned)activity_hours[hour]*20+width*100-1)/(width*100);
 return code>20?20:code;
}
static int activity_baseline(uint32_t day){
 unsigned char header[24]={0},reg[7],base[10080];char path[512],part[528],backup[528];
 uint32_t identity=activity_checksum(virtual_eeprom+32500,9);
 if(!eeprom_output_path || snprintf(path,sizeof path,"%s.3ds-activity-base",eeprom_output_path)>=(int)sizeof path)return -1;
 snprintf(backup,sizeof backup,"%s.bak",path);
 FILE *f=fopen(path,"rb");
 if(!f){FILE *old=fopen(backup,"rb");if(old){fclose(old);if(rename(backup,path))return -3;f=fopen(path,"rb");}}
 int had_file=f!=NULL;
 if(f){
  size_t a=fread(header,1,sizeof header,f),b=fread(reg,1,sizeof reg,f),c=fread(base,1,sizeof base,f);int extra=fgetc(f);fclose(f);
  if(a!=sizeof header || b!=sizeof reg || c!=sizeof base || extra!=EOF || memcmp(header,"FM3AH01",7))return -2;
  uint32_t values[4];memcpy(values,header+8,sizeof values);
  if(values[3]!=(activity_checksum(base,sizeof base)^activity_checksum(reg,sizeof reg)^values[0]^values[1]))return -2;
  if(values[0]==day && values[1]==identity){memcpy(activity_base,base,sizeof base);memcpy(activity_regs,reg,sizeof reg);return 0;}
 }
 memcpy(activity_base,virtual_eeprom+FM_MET_START,FM_MET_SIZE);
 for(unsigned i=0;i<7;i++)activity_regs[i]=memory[activity_addresses[i]];
 memcpy(header,"FM3AH01",7);uint32_t values[4]={day,identity,0,0};values[3]=activity_checksum(activity_base,FM_MET_SIZE)^activity_checksum(activity_regs,7)^day^identity;memcpy(header+8,values,sizeof values);
 snprintf(part,sizeof part,"%s.part",path);f=fopen(part,"wb");if(!f)return -3;
 int bad=fwrite(header,1,sizeof header,f)!=sizeof header || fwrite(activity_regs,1,7,f)!=7 || fwrite(activity_base,1,FM_MET_SIZE,f)!=FM_MET_SIZE;
 if(fclose(f))bad=1;
 if(bad){remove(part);return -3;}
 snprintf(backup,sizeof backup,"%s.bak",path);remove(backup);
 if(had_file && rename(path,backup)){remove(part);return -3;}
 if(rename(part,path)){if(had_file)rename(backup,path);remove(part);return -3;}
 remove(backup);return 0;
}
static int activity_begin(uint32_t day,const uint16_t *hours,unsigned minutes,unsigned phase){
 if(activity_disabled || !minutes || minutes>1439)return 0;
 unsigned hash=activity_checksum((const unsigned char *)hours,48);
 if(activity_valid && day==activity_day && hash==activity_hash && minutes==activity_minute)return 0;
 if(!activity_valid || day!=activity_day){int r=activity_baseline(day);if(r){activity_disabled=1;printf("{\"event\":\"activity_history_baseline_error\",\"result\":%d}\n",r);return 0;}}
 activity_valid=1;activity_day=day;activity_hash=hash;activity_minute=minutes;
 memcpy(activity_hours,hours,48);memcpy(virtual_eeprom+FM_MET_START,activity_base,FM_MET_SIZE);
 for(unsigned i=0;i<7;i++)memory[activity_addresses[i]]=activity_regs[i];
 activity_saved_met=mem_get_si((0xf0000|mem_get_hi(0xffcde))+44);
 activity_cursor=0;activity_minutes=minutes;activity_resume=phase;activity_building=1;
 printf("{\"event\":\"activity_history_rebuild\",\"source\":\"3DS hourly steps\",\"estimated\":true,\"distribution\":\"uniform within each hour\",\"day\":%u,\"minutes\":%u}\n",day,minutes);
 return 1;
}
#endif
