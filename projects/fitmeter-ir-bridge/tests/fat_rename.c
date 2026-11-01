/* Host test substitute: FAT refuses rename-over-existing. */
#include <stdio.h>
#include <errno.h>
#include <sys/stat.h>
static unsigned calls,fail_at;
int __real_rename(const char *,const char *);
void fat_fail_rename(unsigned call){calls=0;fail_at=call;}
int __wrap_rename(const char *a,const char *b){
 calls++;if(calls==fail_at){errno=EIO;return -1;}
 struct stat st;if(!stat(b,&st)){errno=EEXIST;return -1;}
 return __real_rename(a,b);
}
