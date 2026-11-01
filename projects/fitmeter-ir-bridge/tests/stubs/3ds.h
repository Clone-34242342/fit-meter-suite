#ifndef TEST_3DS_H
#define TEST_3DS_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
typedef uint32_t u32; typedef int32_t Result; typedef int LightLock; typedef void *Thread;
typedef struct { const void *data_vaddr; unsigned nsamples,status; } ndspWaveBuf;
#define SYSCLOCK_ARM11 268123480ULL
#define R_SUCCEEDED(x) ((x)>=0)
#define NDSP_INTERP_NONE 0
#define NDSP_FORMAT_MONO_PCM16 0
#define NDSP_WBUF_FREE 0
#define NDSP_WBUF_DONE 1
void LightLock_Init(LightLock *);void LightLock_Lock(LightLock *);void LightLock_Unlock(LightLock *);
uint64_t osGetTime(void);uint64_t svcGetSystemTick(void);int svcSleepThread(int64_t);
int threadJoin(Thread,uint64_t);void threadFree(Thread);Thread threadCreate(void (*)(void *),void *,size_t,int,int,bool);
int ndspInit(void);void ndspExit(void);void *linearAlloc(size_t);void linearFree(void *);
void ndspChnReset(int);void ndspChnSetInterp(int,int);void ndspChnSetRate(int,double);void ndspChnSetFormat(int,int);
void ndspChnWaveBufClear(int);void ndspChnWaveBufAdd(int,ndspWaveBuf *);void DSP_FlushDataCache(void *,size_t);
#endif
