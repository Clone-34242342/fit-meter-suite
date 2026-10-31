/* Fit Meter lab memory bus, GPL-3.0-or-later. No physical devices accessed. */
#include <string.h>
#include <stdint.h>
#include "vendor/cpu.h"
#include "vendor/mem.h"
unsigned char memory[MEM_SIZE],initted[MEM_SIZE];
int skip_init;
static int mirror_rom=0x1000,mirror_ram=0xf1000,mirror_len=0x7000;
extern void lab_write(unsigned address,unsigned value);
extern unsigned lab_read(unsigned address,unsigned value);
void init_mem(void){memset(memory,0,sizeof memory);}
void mem_set_mirror(int rom,int ram,int length){mirror_rom=rom;mirror_ram=ram;mirror_len=length;}
void mem_ram_size(int n){(void)n;}
void mem_rom_size(int n){(void)n;}
static unsigned mapped(unsigned a){a&=0xfffff;if(a>=(unsigned)mirror_ram && a<(unsigned)(mirror_ram+mirror_len))return a-mirror_ram+mirror_rom+((memory[RL78_SFR_PMC]&1)?0x10000:0);return a;}
void mem_put_qi(int address,unsigned char v){unsigned a=mapped(address);memory[a]=v;lab_write(a,v);}
void mem_put_hi(int a,unsigned short v){mem_put_qi(a,v);mem_put_qi(a+1,v>>8);}
void mem_put_psi(int a,unsigned long v){for(int i=0;i<3;i++)mem_put_qi(a+i,v>>(8*i));}
void mem_put_si(int a,unsigned long v){for(int i=0;i<4;i++)mem_put_qi(a+i,v>>(8*i));}
void mem_put_blk(int a,const void *data,int n){const unsigned char *p=data;for(int i=0;i<n;i++)mem_put_qi(a+i,p[i]);}
unsigned char mem_get_pc(int a){return memory[a&0xfffff];}
unsigned char mem_get_qi(int address){unsigned a=mapped(address);return lab_read(a,memory[a]);}
unsigned short mem_get_hi(int a){unsigned v=mem_get_qi(a);return v|((unsigned)mem_get_qi(a+1)<<8);}
unsigned long mem_get_psi(int a){unsigned long v=mem_get_hi(a);return v|((unsigned long)mem_get_qi(a+2)<<16);}
unsigned long mem_get_si(int a){unsigned long v=mem_get_psi(a);return v|((unsigned long)mem_get_qi(a+3)<<24);}
void mem_get_blk(int a,void *data,int n){unsigned char *p=data;for(int i=0;i<n;i++)p[i]=mem_get_qi(a+i);}
int sign_ext(int v,int bits){unsigned mask=1u<<(bits-1);return (int)(((unsigned)v&((mask<<1)-1))^mask)-(int)mask;}
