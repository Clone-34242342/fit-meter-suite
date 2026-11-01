#include "ir_uart.h"
#include <string.h>
enum {IER=0x08,FCR=0x10,LCR=0x18,MCR=0x20,LSR=0x28,TXLVL=0x40,RXLVL=0x48,EFCR=0x78};
static int32_t failed(FmUart *s,int32_t r){s->fault=1;s->result=r;return r;}
static int32_t rd(FmUart *s,unsigned a,uint8_t *v){int32_t r=s->io.read(s->io.context,a,v);return r?failed(s,r):0;}
static int32_t wr(FmUart *s,unsigned a,unsigned v){int32_t r=s->io.write(s->io.context,a,v);return r?failed(s,r):0;}
int32_t fm_uart_open(FmUart *s,const FmUartOps *io){
 memset(s,0,sizeof *s);s->io=*io;
 int32_t r=rd(s,LCR,&s->lcr);if(r)return r;
 r=rd(s,MCR,&s->mcr);if(r)return r;
 /* IRU has already set baud. Reject DLAB/word-format surprises; do not write
  * unknown divisor/enhanced-register banks. */
 if(s->lcr!=3 || !(s->mcr&0x40))return failed(s,FM_UART_CONFIG);
 uint8_t ier,gpio;
 if((r=rd(s,IER,&ier)) || (r=rd(s,0x58,&gpio)))return r;
 if((ier&0x10) || (gpio&1))return failed(s,FM_UART_CONFIG);
 s->active=1;
 if((r=wr(s,IER,0)) || (r=wr(s,EFCR,6)) || (r=wr(s,FCR,7)) || (r=wr(s,EFCR,4)))return r;
 s->rx_enabled_us=s->io.now_us(s->io.context);return 0;
}
int32_t fm_uart_close(FmUart *s){
 if(!s->active)return 0;
 /* Never permit IRU to take over while this driver is still active. */
 int32_t r=s->io.write(s->io.context,EFCR,6);
 int32_t q=s->io.write(s->io.context,IER,0);
 s->active=0;s->transmitting=0;s->result=r?r:q;return s->result;
}
int32_t fm_uart_receive(FmUart *s){
 if(!s->active || s->fault)return s->result?s->result:FM_UART_INACTIVE;
 uint8_t n,lsr,bytes[64];int32_t r;
 /* Bound each poll to four FIFOs; continuous noise cannot starve controls. */
 for(unsigned batch=0;batch<4;batch++){
  s->rx_polls++;
  if((r=rd(s,RXLVL,&n)))return r;
  if(n>64)return failed(s,FM_UART_LEVEL);
  if(!n)return 0;
  if((r=rd(s,LSR,&lsr)))return r;
  s->last_lsr=lsr;if(lsr&0x9c)s->line_errors++;
  if(lsr&2){s->overruns++;return failed(s,FM_UART_OVERRUN);}
  r=s->io.read_fifo(s->io.context,bytes,n);if(r)return failed(s,r);
  s->rx_bytes+=n;s->io.receive(s->io.context,bytes,n);
 }
 return 0;
}
int32_t fm_uart_send(FmUart *s,const uint8_t *bytes,unsigned size){
 if(!s->active || s->fault || !size || size>2048)return s->result?s->result:FM_UART_INACTIVE;
 int32_t r=fm_uart_receive(s);if(r)return r;
 s->tx_rx_watermark=s->rx_bytes;
 s->tx_start_us=s->io.now_us(s->io.context);s->transmitting=1;
 /* TX resets are unnecessary: TEMT from the prior send proves it drained.
  * RX is disabled for local echo, but its FIFO is preserved throughout. */
 if((r=wr(s,EFCR,2)))return r;
 uint64_t deadline=s->tx_start_us+1000000;unsigned sent=0;
 while(sent<size){
  uint8_t room;if((r=rd(s,TXLVL,&room)))return r;
  if(room>64)return failed(s,FM_UART_LEVEL);
  if(room){unsigned n=size-sent;if(n>room)n=room;
   r=s->io.write_fifo(s->io.context,bytes+sent,n);if(r)return failed(s,r);sent+=n;
  }
  if(s->io.now_us(s->io.context)>=deadline)return failed(s,FM_UART_TIMEOUT);
  if(sent<size)s->io.sleep_us(s->io.context,50);
 }
 for(;;){
  uint8_t lsr;s->tx_polls++;
  if((r=rd(s,LSR,&lsr)))return r;
  s->last_lsr=lsr;
  if(lsr&0x40)break; /* THR + shift register empty, not just FIFO space. */
  if(s->io.now_us(s->io.context)>=deadline)return failed(s,FM_UART_TIMEOUT);
  s->io.sleep_us(s->io.context,50);
 }
 s->tx_empty_us=s->io.now_us(s->io.context);
 /* Critical turnaround: exactly one register write, no sleep/reset/log/IPC
  * status query between observing TEMT and enabling RX. */
 if((r=wr(s,EFCR,4)))return r;
 s->rx_enabled_us=s->io.now_us(s->io.context);s->transmitting=0;s->tx_bytes+=size;
 return 0;
}
