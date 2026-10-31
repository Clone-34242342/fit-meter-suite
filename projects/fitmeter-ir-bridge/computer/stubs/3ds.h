#ifndef FM_STUB_3DS_H
#define FM_STUB_3DS_H
#include <stdint.h>
#include <stdbool.h>
bool srvGetBlockingPolicy(void);
void srvSetBlockingPolicy(bool);
typedef uint32_t u32,Handle;typedef int32_t Result;typedef int64_t s64;
#define R_FAILED(x) ((int32_t)(x)<0)
#define SYSCLOCK_ARM11 268123480ULL
u32 *getThreadCommandBuffer(void);
Result svcSendSyncRequest(Handle);
Result srvGetServiceHandle(Handle *,const char *);
Result svcCloseHandle(Handle);
Handle iruGetServHandle(void);
Handle *srvGetSessionHandle(void);
uint64_t svcGetSystemTick(void);
uint64_t osGetTime(void);
Result svcSleepThread(s64);
Result svcGetSystemInfo(s64 *,int32_t,int32_t);
#endif
