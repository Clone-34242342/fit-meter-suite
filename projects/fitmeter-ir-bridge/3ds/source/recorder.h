#ifndef FM_RECORDER_H
#define FM_RECORDER_H
#include <stdint.h>
#include <stddef.h>
/* Raw passive receive chunks. Timestamps describe collection, not optical edges. */
int recorder_begin(const char *directory,uint64_t wall_ms,unsigned baud);
int recorder_append(uint64_t elapsed_us,const uint8_t *bytes,size_t size);
int recorder_end(uint64_t duration_us,unsigned dropped);
int recorder_active(void);
unsigned recorder_id(void);
size_t recorder_bytes(void);
const char *recorder_error(void);
int recorder_list(const char *directory,unsigned after,char *out,size_t capacity);
int recorder_path(const char *directory,unsigned id,char *path,size_t capacity);
int recorder_read(const char *directory,unsigned id,unsigned offset,uint8_t *out,size_t capacity);
#endif
