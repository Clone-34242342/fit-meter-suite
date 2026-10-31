#ifndef FM_APP_INSTALL_H
#define FM_APP_INSTALL_H
#include <stdint.h>
int app_fingerprint(const char *path,uint32_t *size,uint32_t *crc);
int app_install(const char *source,const char *destination,uint32_t size,uint32_t crc);
#endif
