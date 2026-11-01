#ifndef FM_ASSET_INSTALL_H
#define FM_ASSET_INSTALL_H
#include <stdint.h>
enum {FM_ASSET_INVALID=-2401,FM_ASSET_BACKUP=-2402,FM_ASSET_INSTALL=-2403,FM_ASSET_ROLLBACK=-2404};
/* Verified 64 KiB upload; FAT-compatible replacement with previous-file recovery. */
int fm_asset_install(const char *staged,const char *target,uint32_t crc);
#endif
