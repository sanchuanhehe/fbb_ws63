#ifndef AUDIO_RECONNECT_H
#define AUDIO_RECONNECT_H
#include "ws63_audio.h"
typedef enum { AUDIO_RECONNECT_IDLE,AUDIO_RECONNECT_DRAIN,AUDIO_RECONNECT_WAIT,
    AUDIO_RECONNECT_CONNECTING,AUDIO_RECONNECT_ACTIVE,AUDIO_RECONNECT_CANCELLED } audio_reconnect_phase;
typedef struct {
    audio_reconnect_phase phase;
    uint32_t attempts;
    uint64_t deadline_ms,loss_ms;
} audio_reconnect;
void audio_reconnect_failure(audio_reconnect *r,uint64_t now_ms);
audio_result audio_reconnect_retired(audio_reconnect *r,uint64_t now_ms);
audio_result audio_reconnect_begin(audio_reconnect *r,uint64_t now_ms,audio_result resources);
audio_result audio_reconnect_received(audio_reconnect *r);
void audio_reconnect_cancel(audio_reconnect *r);
#endif
