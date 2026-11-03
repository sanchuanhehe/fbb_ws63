#ifndef AUDIO_PCM_PATTERN_H
#define AUDIO_PCM_PATTERN_H
#include "ws63_audio.h"
/* PRIVATE deterministic endpoint instrumentation. These are ramp repetition
 * indices, never wire SDU sequences, globally unique sessions or RF results.
 * The compact layout alone does not authorize CONFIGURE or a larger pool.
 * Failure leaves outputs unchanged. No allocation, callbacks or task/IRQ work. */
audio_result audio_pcm_ramp_frame_mask(const audio_pcm_format *,uint32_t *frame_mask);
/* base is the generator's per-channel sample-time offset, before interleave.
 * Identify the frame modulo frame_mask+1, then verify EVERY sample byte.
 * A pattern with too short a repetition period cannot prove uniqueness. */
audio_result audio_pcm_ramp_identify(const audio_pcm_format *,uint64_t base,
    const uint8_t *pcm,size_t length,uint32_t *frame);
#endif
