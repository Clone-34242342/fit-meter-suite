#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "../3ds/source/ir_uart.h"
typedef struct {
 uint64_t now,stop,arm;unsigned mode,tx_written,tx_shift_pending,resets,writes,drains,rx_n,rx_pos,have;
 unsigned stuck,fail_reg,bad_level,overrun;uint8_t incoming[4096],collected[4096],regs[256];
} Bus;
static int32_t read_reg(void *p,uint8_t a,uint8_t *v){
 Bus *b=p;b->now+=10;if(b->fail_reg==a)return -88;
 if(a==0x40){unsigned pending=b->stop>b->now?(unsigned)((b->stop-b->now+86)/87):0;unsigned fifo=pending?pending-1:0;*v=b->bad_level?65:64-(fifo<64?fifo:64);}
 else if(a==0x48)*v=b->bad_level?65:(b->rx_n-b->rx_pos>64?64:b->rx_n-b->rx_pos);
 else if(a==0x28)*v=(b->now>=b->stop && !b->stuck?0x60:0x20)|(b->overrun?2:0);
 else *v=b->regs[a];return 0;
}
static int32_t write_reg(void *p,uint8_t a,uint8_t v){
 Bus *b=p;b->writes++;b->now+=10;if(b->fail_reg==a)return -88;
 if(a==0x10){b->resets++;if(v&2)b->rx_pos=b->rx_n;}
 if(a==0x78){b->mode=v;if(v==4){assert(b->now>=b->stop || !b->tx_written);b->arm=b->now;}}
 b->regs[a]=v;return 0;
}
static int32_t fifo_write(void *p,const uint8_t *v,unsigned n){
 Bus *b=p;(void)v;assert(b->mode==2);assert(n<=64);unsigned pending=b->stop>b->now?(unsigned)((b->stop-b->now+86)/87):0;assert((pending?pending-1:0)+n<=64);b->tx_written+=n;
 if(b->stop<b->now)b->stop=b->now;
 b->stop+=n*87;return 0;
}
static int32_t fifo_read(void *p,uint8_t *v,unsigned n){
 Bus *b=p;assert(n<=64 && n<=b->rx_n-b->rx_pos);memcpy(v,b->incoming+b->rx_pos,n);b->rx_pos+=n;b->drains++;return 0;
}
static uint64_t now(void *p){return ((Bus *)p)->now;}
static void sleep_us(void *p,unsigned n){((Bus *)p)->now+=n;}
static void receive(void *p,const uint8_t *v,unsigned n){Bus *b=p;assert(n<=sizeof b->collected-b->have);memcpy(b->collected+b->have,v,n);b->have+=n;}
static FmUartOps ops(Bus *b){return (FmUartOps){b,read_reg,write_reg,fifo_read,fifo_write,now,sleep_us,receive};}
static void init(Bus *b,FmUart *s){memset(b,0,sizeof *b);b->regs[0x18]=3;b->regs[0x20]=0x40;FmUartOps io=ops(b);assert(!fm_uart_open(s,&io));}
int main(void){
 Bus b;FmUart s;uint8_t tx[2048]={0xa5,0x13,3,0,0,0xf3,0x23};
 for(unsigned n=5;n<=2048;n=n<64?n+1:n*2){
  init(&b,&s);unsigned resets=b.resets;assert(!fm_uart_send(&s,tx,n));assert(b.tx_written==n);
  assert(b.arm>=b.stop);assert(b.arm-b.stop<70);assert(b.resets==resets);assert(b.mode==4);
  /* Multiple FIFO reads preserve the entire frame without restarting RX. */
  for(unsigned i=0;i<328;i++)b.incoming[i]=(uint8_t)i;b.rx_n=328;
  unsigned writes=b.writes;while(b.rx_pos<b.rx_n)assert(!fm_uart_receive(&s));
  assert(b.have==328 && !memcmp(b.incoming,b.collected,328));assert(b.writes==writes);
  assert(!fm_uart_close(&s));assert(b.mode==6 && !s.active);
 }
 init(&b,&s);b.stuck=1;assert(fm_uart_send(&s,tx,7)==FM_UART_TIMEOUT);assert(s.fault);assert(b.mode==2);
 assert(fm_uart_send(&s,tx,7)==FM_UART_TIMEOUT);assert(!fm_uart_close(&s));
 init(&b,&s);b.bad_level=1;assert(fm_uart_receive(&s)==FM_UART_LEVEL);assert(s.fault);
 init(&b,&s);b.rx_n=1;b.overrun=1;assert(fm_uart_receive(&s)==FM_UART_OVERRUN);assert(s.overruns==1);
 init(&b,&s);b.fail_reg=0x28;assert(fm_uart_send(&s,tx,7)==-88);assert(s.fault);
 init(&b,&s);b.rx_n=4;memcpy(b.incoming,"keep",4);assert(!fm_uart_send(&s,tx,7));assert(b.have==4 && !memcmp(b.collected,"keep",4));assert(s.tx_rx_watermark==4);
 init(&b,&s);assert(!fm_uart_close(&s));assert(fm_uart_send(&s,tx,7)==FM_UART_INACTIVE);
 memset(&b,0,sizeof b);FmUartOps io=ops(&b);assert(fm_uart_open(&s,&io)==FM_UART_CONFIG);assert(!b.writes);
 puts("UART core: TEMT/turnaround, stream preservation, long TX, timeout, overrun, bad levels, I/O failure and ownership checks passed");
}
