#ifndef HI3372_PCM_SDU_H
#define HI3372_PCM_SDU_H
#include <stdbool.h>
#include <stdint.h>
#include "ws63_audio.h"
#include "pcm_path.h"

/* Single-member RX, negotiated PCM16 LE, mono, 16 kHz, 10 ms. The AS owner
 * calls bind only after authenticated OPEN, Host path installation and START.
 * The nonblocking offer runs in the native HCI FSM task. Its PCM view is
 * borrowed until return. Return true only after consuming or copying it. */
typedef bool (*hi3372_pcm_offer)(uint32_t generation, uint16_t sequence,
                                 const uint8_t *pcm, uint16_t size);

struct hi3372_pcm_sdu_binding {
    uint32_t generation;
    uint16_t member_handle;
    hi3372_pcm_offer offer;
};

struct hi3372_pcm_sdu_counts {
    uint32_t delivered, refused, short_header, unsupported_fragment, timestamped;
    uint32_t invalid_length, status[4], duplicate, stale, stopping, wrong_context, busy;
};

bool hi3372_pcm_sdu_bind(const struct hi3372_pcm_sdu_binding *binding,
                         const audio_pcm_format *negotiated, const struct hi3372_pcm_path *path);
/* Stop rejects new offers immediately. Calls from offer itself are allowed.
 * Retire only after the Controller/Host have quiesced the old member and its
 * queued events. Retire refuses while an offer still borrows the buffer. */
bool hi3372_pcm_sdu_stop(uint32_t generation);
/* Local callback quiescence only. This does not prove path retirement. */
bool hi3372_pcm_sdu_idle(uint32_t generation);
bool hi3372_pcm_sdu_retired(uint32_t generation);
bool hi3372_pcm_sdu_counts(uint32_t generation, struct hi3372_pcm_sdu_counts *out);

#ifdef HI3372_NATIVE_MEDIA
#ifdef HI3372_MEDIA_RESTART
/* Only the AS sink restart owner may prepare this retained binding. Keep
 * delivery closed until its matching response commits under the IRQ lock. */
bool hi3372_pcm_sdu_restart(const struct hi3372_pcm_sdu_binding *binding,
                            const struct hi3372_pcm_path *path);
#endif
/* Called once per START under the dispatch IRQ lock, after the actual response and
 * AS owner completion. A refused START keeps ownership through retirement. */
bool hi3372_pcm_sdu_commit_start_locked(uint32_t generation, uint16_t member,
                                         bool accepted, uint32_t *before_start);
/* Wrapper totals cover this boot. Only the active binding owns counts.
 * The caller holds the same IRQ lock as dispatch and never retains a pointer. */
struct hi3372_icb_sample {
    uint32_t entries, malformed, unbound, foreign, matched, overflow;
    uint32_t generation, member, in_flight, stopping;
    struct hi3372_pcm_sdu_counts counts;
};
void hi3372_pcm_sdu_sample_locked(struct hi3372_icb_sample *out);
#endif

#endif
