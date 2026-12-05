#ifndef AUDIO_PCM_SOURCE_H
#define AUDIO_PCM_SOURCE_H
#include "ws63_audio.h"

/* Task producer for the existing public copying API. No native/Host poll,
 * PCM queue, heap, timer, application callback or protocol owner. One producer owns scratch;
 * lifecycle is serialized by the SAME core lock. Caller must retain both core
 * and scratch until stop returns OK. A BUSY stop closes admission under the
 * same lock as the final public copy. A copy committed before that edge stays
 * owned by the pool. Host STOP drains/cancels committed copies independently.
 * Source quiescence is NOT native TX/resource retirement.
 * Core terminal-control success/rearm waits for claimed source attempts too.
 * Init requires fresh zeroed storage and cannot reset a published instance.
 * Restart uses start and a strictly newer lease. Private API, not wire. */
typedef struct {
    audio_stream_handle stream;
    audio_pcm_format format;
    uint64_t origin_us,end_us,first_sample;
    audio_pcm_pattern pattern;
    uint32_t seed;
    /* Optional bounded private task guard immediately before public copying.
     * No application dispatch, blocking or native media operation. Called with
     * the core lock released; failure is retained, never converted to success. */
    audio_result (*admit)(void *);
    void *admit_user;
    /* Optional boot-lifetime task/event wake ONLY, no application dispatch.
     * Frozen locally before retiring the attempt; no borrowed user pointer.
     * Runs unlocked after the last source borrow retires while a successful
     * terminal backend completion is waiting. A stale wake cannot publish
     * state; the Host must repeat its normal generation/control checks. */
    void (*notify_retired)(void);
} audio_pcm_source_config;
typedef struct {
    uint64_t scheduled_us,entered_us,generated_us,submit_us,returned_us;
    uint32_t lease,index,skipped,ticket;
    audio_result result;
    uint8_t generated,submit_called;
    uint8_t prepared;
} audio_pcm_source_record;
typedef struct {
    uint32_t lease,next,attempts,generated,accepted,rejected,skipped;
    uint8_t active,busy;
} audio_pcm_source_status;
typedef struct {
    uint64_t origin_us,duration_us;
    uint32_t generation,lease,period_us,next,generated,credits;
} audio_pcm_source_window;
typedef struct audio_pcm_source {
    audio_context *context;
    uint32_t id; /* core-issued,monotonic across distinct source instances */
    uint8_t *scratch;
    size_t capacity;
    audio_pcm_source_config config;
    audio_pcm_source_status status;
    uint64_t prepared_at,prepared_done;
    uint32_t prepared_index;
} audio_pcm_source;

/* A prepared ordinal already identifies one half-open source interval.
 * Zero means outside that interval. Subtract the origin before comparing
 * so the interval test also works when an absolute end would overflow. */
static inline uint32_t audio_pcm_source_slot_remaining(uint64_t origin,uint32_t period,
    uint32_t index,uint64_t now)
{
    if(now<origin)return 0;
    uint64_t elapsed=now-origin,offset=(uint64_t)index*period;
    if(elapsed<offset || elapsed-offset>=period)return 0;
    return period-(uint32_t)(elapsed-offset);
}

audio_result audio_pcm_source_init(audio_pcm_source *,audio_context *,uint8_t *,size_t);
/* Only the already configured STREAMING format/handle is accepted. START does
 * not create a public session or change capability. No output/state on failure. */
audio_result audio_pcm_source_start(audio_pcm_source *,const audio_pcm_source_config *,uint32_t *lease);
audio_result audio_pcm_source_stop(audio_pcm_source *,uint32_t lease);
audio_result audio_pcm_source_read(audio_pcm_source *,audio_pcm_source_status *);
/* Observe one active source schedule under the same lock as START and STOP.
 * No reservation or clock read. Failure preserves out. Poll still rechecks
 * the lease, stream state and absolute ordinal before claiming an attempt. */
audio_result audio_pcm_source_read_window(audio_pcm_source *,audio_pcm_source_window *);
/* Prepare at most one current ordinal in the existing scratch. No credit,
 * submit, or schedule advancement. The same producer owns prepare and poll.
 * Host control can stop while a prepare borrows scratch; the terminal wake
 * uses the same retirement contract as poll. */
audio_result audio_pcm_source_prepare(audio_pcm_source *,uint32_t lease,uint64_t observed_us);
/* One absolute-period attempt; missed indices are skipped, never burst/retried.
 * Deadline remains scheduled+100ms, not actual generation+100ms. BUSY/not-due
 * leaves out unchanged. An attempted but rejected frame has its actual result
 * and no ticket; acceptance is NOT retirement, air success or peer delivery. */
audio_result audio_pcm_source_poll(audio_pcm_source *,uint32_t lease,audio_pcm_source_record *out);
/* Existing serialized relay already captured its TCXO entry. Preserve that
 * exact absolute-index decision when adopting the owner: no second entry-clock
 * decision may silently select a different frame after preemption. Generation
 * completion/public admission still use fresh core-clock readings. A future
 * observation cannot authorize a copy (generated<observed is rejected). */
audio_result audio_pcm_source_poll_observed(audio_pcm_source *,uint32_t lease,uint64_t observed_us,
    audio_pcm_source_record *out);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
/* Host may consume only a completed preparation for the current ordinal.
 * A busy admission guard preserves the scratch, ordinal and caller's record
 * for the regular relay. STOP still retires the preparation.
 * Same source borrow, single ordinal advancement and public-copy contract. */
audio_result audio_pcm_source_claim_prepared(audio_pcm_source *,uint32_t lease,uint32_t index,
    uint64_t observed_us,audio_pcm_source_record *out);
#endif
#endif
