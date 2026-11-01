#ifndef AUDIO_MEDIA_LOSS_PROBE_H
#define AUDIO_MEDIA_LOSS_PROBE_H
#include "ws63_audio.h"
/* TEST ONLY: one Host-owned loss window after20 admitted STREAMING frames.
 * No reset/rearm API: a newer parent/core generation is never dropped. */
int audio_media_loss_probe_drop(uint32_t parent,uint32_t generation,uint64_t now);
void audio_media_loss_probe_accepted(uint32_t parent,uint32_t generation,uint64_t now);
void audio_media_loss_probe_report(uint32_t parent,uint32_t generation,audio_result reason,uint64_t now);
#endif
