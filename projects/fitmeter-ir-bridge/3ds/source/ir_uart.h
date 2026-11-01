#ifndef FM_IR_UART_H
#define FM_IR_UART_H
#include <stdint.h>
#include <stddef.h>
/* Byte-stream UART transport. No kernel/sysmodule patches. The adapter owns
 * the UART exclusively between open/close; IRU transfers must be stopped. */
typedef struct {
 void *context;
 int32_t (*read)(void *,uint8_t,uint8_t *);
 int32_t (*write)(void *,uint8_t,uint8_t);
 int32_t (*read_fifo)(void *,uint8_t *,unsigned);
 int32_t (*write_fifo)(void *,const uint8_t *,unsigned);
 uint64_t (*now_us)(void *);
 void (*sleep_us)(void *,unsigned);
 void (*receive)(void *,const uint8_t *,unsigned);
} FmUartOps;
typedef struct {
 FmUartOps io;int active,fault,transmitting;
 uint64_t tx_start_us,tx_empty_us,rx_enabled_us;
 uint32_t tx_rx_watermark; /* RX bytes collected before the current TX starts. */
 uint32_t tx_bytes,rx_bytes,tx_polls,line_errors,overruns,rx_polls;
 uint8_t lcr,mcr,last_lsr;
 int32_t result;
} FmUart;
enum {FM_UART_TIMEOUT=-2001,FM_UART_LEVEL=-2002,FM_UART_CONFIG=-2003,FM_UART_INACTIVE=-2004,FM_UART_OVERRUN=-2005};
int32_t fm_uart_open(FmUart *,const FmUartOps *);
int32_t fm_uart_close(FmUart *);
int32_t fm_uart_receive(FmUart *);
int32_t fm_uart_send(FmUart *,const uint8_t *,unsigned);
#endif
