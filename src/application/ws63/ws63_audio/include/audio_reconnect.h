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
/* Host-owned fault teardown only. serial identifies a CONNECTED transition,
 * not a reused native handle. A zero native result is acceptance, not closure.
 * This helper never frees resources or authorizes a new generation. */
typedef struct {
    uint32_t serial,attempts,last_native;
    uint64_t first_ms,next_ms;
    unsigned accepted;
} audio_parent_close;
typedef uint32_t (*audio_parent_close_request)(void *user);
audio_result audio_parent_close_poll(audio_parent_close *c,uint32_t serial,
    uint64_t now_ms,audio_parent_close_request request,void *user);
#endif
