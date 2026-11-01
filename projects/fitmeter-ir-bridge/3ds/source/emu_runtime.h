#ifndef FM_EMU_RUNTIME_H
#define FM_EMU_RUNTIME_H
#include <stdint.h>
#include <stddef.h>
#define EMU_ROM_PATH "sdmc:/3ds/fitmeterbridge/Fit Meter (World).bin"
#define EMU_EEPROM_PATH "sdmc:/3ds/fitmeterbridge/emulated-meter.eeprom.bin"
#define EMU_GAME_EEPROM_PATH "sdmc:/3ds/fitmeterbridge/mario-meter.eeprom.bin"
#define EMU_LOG_PATH "sdmc:/3ds/fitmeterbridge/emulator.log"
#define EMU_ROM_CRC32 UINT32_C(0xa732b424)
typedef int (*EmuTransmit)(const uint8_t *,unsigned);
typedef int (*EmuReceive)(uint8_t *,unsigned,unsigned,unsigned *);
typedef void (*EmuSession)(int);
const char *emu_runtime_eeprom_path(void);
int emu_runtime_set_game_profile(unsigned enabled,uint32_t steps,uint32_t pressure_pa,int temperature_tenths_c);
int emu_runtime_game_profile(void);
int emu_runtime_request_step_import(void);
void emu_runtime_import_message(char *,size_t);
int emu_runtime_start(EmuTransmit,EmuReceive,EmuSession);
void emu_runtime_stop(void);
void emu_runtime_exit(void);
int emu_runtime_active(void);
unsigned emu_runtime_speed(void);
const char *emu_runtime_speed_label(void);
void emu_runtime_set_speed(unsigned);
void emu_runtime_step_speed(int);
unsigned emu_runtime_generation(void);
void emu_runtime_input(unsigned);
void emu_runtime_audio(void);
void emu_runtime_render(uint16_t *top);
void emu_runtime_status(char *,size_t);
int emu_runtime_lcd(uint8_t *,size_t);
int emu_runtime_log(uint8_t *,size_t);
int emu_engine_main(int,char **);
int emu_engine_cancelled(void);
void emu_engine_ir_mode(int,uint64_t);
int emu_runtime_ir_active(void);
void emu_runtime_checkpoint(const char *,int32_t);
void emu_runtime_rx_chunk(unsigned,unsigned,unsigned,unsigned,const uint8_t *,unsigned,uint64_t);
int emu_runtime_log_read(uint32_t,uint8_t *,size_t);
int emu_runtime_log_size(uint32_t *);
int emu_engine_yield(uint64_t,unsigned,uint64_t);
unsigned emu_engine_buttons(void);
void emu_engine_lcd(int,const unsigned char *,unsigned);
void emu_engine_tone(unsigned,unsigned,unsigned);
void emu_engine_activity_applied(uint32_t,unsigned);
int emu_engine_step_hours(uint32_t *,uint16_t *,unsigned *);
int emu_engine_system_steps(uint32_t *,uint32_t *,int);
void emu_engine_steps_applied(uint32_t,uint32_t,uint32_t);
int emu_engine_transmit(const uint8_t *,unsigned);
int emu_engine_receive(uint8_t *,unsigned,unsigned,unsigned *);
int emu_engine_printf(const char *,...);
int emu_engine_puts(const char *);
#endif
