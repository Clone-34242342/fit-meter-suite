#pragma once
#include <3ds.h>
Result cue_audio_init(const char *host);
void cue_audio_set_active(bool active);
void cue_audio_skip(void);
int cue_audio_state(void); /* 0 loading, 1 ready, negative error */
void cue_audio_get_title(char *out,size_t capacity);
void cue_audio_exit(void);
