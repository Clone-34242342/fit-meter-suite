#ifndef FM_SYNC_DUMP_H
#define FM_SYNC_DUMP_H
#include "protocol.h"
#define FM_SYNC_RECORDS 7
#define FM_SYNC_DATA_MAX 30495
#define FM_SYNC_UNATTEMPTED (-999)
typedef struct {uint8_t command;uint16_t argument;uint32_t size,offset;int result;} FmSyncRecord;
typedef struct {FmSyncRecord records[FM_SYNC_RECORDS];uint8_t data[FM_SYNC_DATA_MAX];int complete,close_result;} FmSyncDump;
void fm_sync_init(FmSyncDump *dump);
/* Read-only: commands 00..06 and session close. No clock writes or history clear. */
int fm_sync_collect(FmSession *session,FmSyncDump *dump,const uint8_t *verified_identity);
int fm_sync_archive(const char *dir,uint64_t wall_ms,const FmSyncDump *dump,const uint8_t *trace,uint32_t trace_size,uint32_t dropped,unsigned *id);
int fm_sync_list(const char *dir,unsigned after,char *out,size_t capacity);
int fm_sync_read_file(const char *dir,unsigned id,unsigned offset,uint8_t *out,size_t capacity);
#endif
