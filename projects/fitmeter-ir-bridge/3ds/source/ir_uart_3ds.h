#ifndef FM_IR_UART_3DS_H
#define FM_IR_UART_3DS_H
#include "ir_uart.h"
int32_t fm_uart_3ds_begin(void (*receive)(void *,const uint8_t *,unsigned),void *context);
int32_t fm_uart_3ds_end(void);
FmUart *fm_uart_3ds_state(void);
#endif
