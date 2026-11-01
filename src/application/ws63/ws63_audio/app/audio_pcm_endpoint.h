#ifndef AUDIO_PCM_ENDPOINT_H
#define AUDIO_PCM_ENDPOINT_H
#include "ws63_audio.h"
/* Explicit short plaintext experiment. No protocol bypass or RF acceptance. */
const audio_callbacks *audio_pcm_endpoint_callbacks(void);
audio_result audio_pcm_endpoint_init(audio_context *context,unsigned node);
/* Owning Host task only; 0=running, 1=completed lifecycle, negative=failure. */
int audio_pcm_endpoint_poll(void);
/* Read-only task snapshot for the bounded fault campaign, never a cleanup API. */
audio_result audio_pcm_endpoint_fault_snapshot(audio_stats *out);
#endif
