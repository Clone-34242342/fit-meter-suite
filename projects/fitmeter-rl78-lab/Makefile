CC ?= cc
CFLAGS ?= -O2 -g -Wall -Wextra
SOURCES = lab.c memory.c vendor/cpu.c vendor/rl78.c vendor/rl78-decode.c
fitmeter-lab: hello_payload.h boot_restore.h ../fitmeter-ir-bridge/3ds/source/rl78/pressure_model.h clock_model.h $(SOURCES) vendor/cpu.h vendor/mem.h vendor/opcode/rl78.h
	$(CC) $(CFLAGS) -Ivendor $(SOURCES) -o $@
clean:
	rm -f fitmeter-lab
.PHONY: clean
