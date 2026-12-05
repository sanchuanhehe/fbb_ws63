#ifndef WS63_AUDIO_PERIODIC_H
#define WS63_AUDIO_PERIODIC_H
#include "ws63_audio.h"
#include "ws63_audio_distribution.h"
/* T/XS10002-2025 6.5.3.2 periodic air-PDU assembly, NOT DLI fragmentation.
 * Caller supplies the independently verified extended air payload counter and
 * local assembly deadline. No sequence is read from payload bytes. Exactly
 * ceil(max_sdu/max_pdu) PDUs belong to one SDU; sequence is counter/fragments
 * modulo16 bits. These counters do not calibrate source-generation time.
 * One serialized task owns this object. Callback storage is borrowed until
 * return; reentry/reset from the callback is rejected. Stop from callbacks
 * must be asynchronous in the owning session. No allocations. */
#define AUDIO_PERIODIC_FRAGMENTS 15u
typedef struct {
    uint64_t group,deadline,delivery;
    audio_delivery_projection projection;
    uint64_t complete_before_us,complete_after_us,held_us;
    uint16_t mask,lengths[AUDIO_PERIODIC_FRAGMENTS];
    uint16_t total;
    uint8_t active,ready,status;
    uint8_t completion_valid;
    uint8_t bytes[AUDIO_MAX_SDU];
} audio_periodic_slot;
typedef struct {
    uint32_t accepted,delivered,duplicates,stale,invalid,expired,overflow,cancelled;
    uint16_t used,high_water;
} audio_periodic_stats;
/* Timed mode only. Attempts exclude foreign generation, reentry, API state and
 * malformed API arguments. Exactly one push outcome per attempt; exactly one
 * dispatch outcome per callback. Units differ: fragments vs SDUs. Never sum a
 * rejected last fragment and its incomplete SDU as two lost SDUs. */
/* With explicit late retention, dispatch_late still classifies the ORIGINAL
 * cutoff violation; late_kept separately counts content retained. It must not
 * be added to dispatch_valid or erase late/protocol deviation observations. */
#define AUDIO_PERIODIC_CAUSE_FIELDS(X) \
    X(push_attempts) X(push_accepted) X(push_late) X(push_full) X(push_invalid) \
    X(push_duplicate) X(push_stale) X(push_clock) X(push_other) \
    X(dispatches) X(dispatch_valid) X(dispatch_invalid) X(dispatch_incomplete) X(dispatch_late)
typedef struct {
#define AUDIO_PERIODIC_CAUSE_DECLARE(name) uint64_t name;
    AUDIO_PERIODIC_CAUSE_FIELDS(AUDIO_PERIODIC_CAUSE_DECLARE)
#undef AUDIO_PERIODIC_CAUSE_DECLARE
} audio_periodic_causes;
/* A serialized task reader, same monotonic-us domain as delivery/deadline.
 * Returns an actual observation, not a fabricated zero on failure. Clock
 * calibration and mapping a negotiated radio target are the caller's job. */
typedef audio_result (*audio_periodic_clock)(void *,uint64_t *);
typedef struct {
    uint64_t observed_us,play_us;
    uint32_t response_us,clock_error_us;
} audio_periodic_late_grant;
/* Task-only read-only policy query. No application/PCM callback or reservation.
 * Called only for an already complete VALID held SDU beyond its old cutoff.
 * BUSY/STATE/STALE/UNSUPPORTED/CONTEXT retain old LOST, TIMEOUT reports exhausted
 * budget; other errors retain storage and propagate to the owning session.
 * Query must bind the supplied stream/sequence/exact projection to its current
 * accepted absolute playback axis. A grant is rechecked with a fresh clock. */
typedef audio_result (*audio_periodic_late_check)(void *,audio_stream_handle,uint16_t,
    const audio_delivery_projection *,audio_periodic_late_grant *);
enum { AUDIO_PERIODIC_LATE_PUSH=1,AUDIO_PERIODIC_LATE_DISPATCH=2,AUDIO_PERIODIC_INCOMPLETE=3,
    AUDIO_PERIODIC_LATE_QUERY_ERROR=4 };
typedef struct {
    uint64_t group,delivery,deadline,observed;
    audio_delivery_projection projection;
    uint64_t complete_us,held_us; /* zero unless this failed dispatch refers to a valid held SDU */
    uint16_t length;
    uint8_t kind,status;
} audio_periodic_failure;
typedef struct {
    uint32_t held,dispatches,late,incomplete,rejected_late,clock_errors,clock_backwards;
    /* First four real task dispatch observations; full assembly identity, not
     * payload samples or calibrated application callback entry timestamps. */
    struct { uint64_t group,delivery,deadline,observed;uint16_t length;uint8_t status; } sample[4];
    uint8_t samples;
    /* First four REAL timing failures anywhere in this assembler epoch,
     * independently of the successful-dispatch prefix. status/length describe
     * the actual decision, including VALID retained-late under explicit v3.
     * LATE_QUERY_ERROR records held content, NOT any delivery decision; its
     * known cutoff violation survives even when the query's cause is unknown.
     * Metadata only; push
     * still never calls an application. No timer/platform assumptions. */
    audio_periodic_failure failure[4];
    uint32_t failures,failure_overflow,failure_saturated;
    uint8_t failure_samples;
    /* All timed dispatch decisions in this assembler epoch, including LOST
     * and INVALID. It is not an application callback distribution. */
    audio_delivery_distribution dispatch_deviation;
    /* Only explicit policy attempts; partition checked=kept+budget+unavailable
     * +errors at a quiescent boundary. kept is private assembly delivery,
     * never formal application/consumption or on-time protocol success. */
    uint64_t late_checked,late_kept,late_budget,late_unavailable,late_errors;
    /* Explicit complete-before-projection path only. Late bind is Host
     * processing after target, NOT on-time delivery. Rollbacks retain the
     * ordinary copy-attempt stats but publish no slot/callback. */
    uint64_t ready_projections,ready_late_bind,ready_rejected,ready_rollbacks;
} audio_periodic_timing_stats;
typedef struct {
    audio_stream_handle stream;
    audio_callbacks callbacks;
    uint16_t max_sdu,max_pdu;
    uint8_t fragments,initialized,busy,have_highest;
    uint64_t highest,completed;
    audio_periodic_clock clock;
    void *clock_user;
    uint64_t last_observation;
    uint8_t timed,have_observation;
    uint32_t receive_buffer_us; /* nonzero selects explicit v2 completion capture */
    audio_periodic_late_check late_check;
    void *late_user;
    audio_periodic_stats stats;
    audio_periodic_causes causes;
    audio_periodic_timing_stats timing;
    audio_periodic_slot slots[AUDIO_RX_SLOTS];
} audio_periodic_rx;
/* Object must initially be zeroed. Reinitializing a live object is BUSY. */
audio_result audio_periodic_init(audio_periodic_rx *rx,audio_stream_handle stream,
    uint16_t max_sdu,uint16_t max_pdu,const audio_callbacks *callbacks);
/* Explicit timed mode uses the SAME bounded assembly slots, no second PCM
 * queue. Push never invokes an application callback. Every fragment of a SDU
 * must carry the identical immutable delivery/deadline; deadline>delivery.
 * Fragments observed at/after delivery are late, even if dispatch grace remains.
 * Complete/invalid SDUs wait until delivery; incomplete ones become LOST there.
 * Complete SDUs dispatched at/after deadline become LOST too. These local
 * observations cannot certify RF timing, calibrated source time or E2E latency.
 * Callback storage remains borrowed until return; no reentry/synchronous stop.
 * Legacy push/poll reject a timed object, and timed APIs reject a legacy one. */
audio_result audio_periodic_init_timed(audio_periodic_rx *,audio_stream_handle,
    uint16_t max_sdu,uint16_t max_pdu,const audio_callbacks *,audio_periodic_clock,void *);
/* Same bounded slots/drop rules. Capture real completion brackets and attach
 * the accepted AP receive budget. Adds one task clock read per completed SDU.
 * Clock failure retains copies; owner must fault/stop, never fabricate time. */
audio_result audio_periodic_init_budgeted(audio_periodic_rx *,audio_stream_handle,
    uint16_t max_sdu,uint16_t max_pdu,const audio_callbacks *,audio_periodic_clock,void *,uint32_t buffer_us);
/* Explicit alternative, same slots and push threshold. Retains only valid
 * complete late SDUs with a current absolute play window; v3 metadata preserves
 * HOST_LATE and original target/cutoff. No late initial/rebuffer anchor is
 * manufactured. Legacy init_budgeted remains v2 with unchanged drop rules. */
audio_result audio_periodic_init_late_budgeted(audio_periodic_rx *,audio_stream_handle,
    uint16_t max_sdu,uint16_t max_pdu,const audio_callbacks *,audio_periodic_clock,void *,uint32_t buffer_us,
    audio_periodic_late_check,void *late_user);
audio_result audio_periodic_push_timed(audio_periodic_rx *,uint32_t generation,
    uint64_t counter,const uint8_t *,uint16_t length,uint64_t delivery_us,uint64_t deadline_us);
/* Same drop/ownership rules, with an immutable conditional projection attached
 * to this SDU. Explicit kind1, latest==delivery, valid protocol tick/fine and
 * nonzero mapping/schedule identities required. Projection is not calibration.
 * Every fragment must carry identical context. Inputs may not alias rx. */
audio_result audio_periodic_push_projected(audio_periodic_rx *,uint32_t generation,
    uint64_t counter,const uint8_t *,uint16_t length,uint64_t delivery_us,uint64_t deadline_us,
    const audio_delivery_projection *);
/* PERIODIC standard adaptation body -> existing fixed-geometry assembly.
 * Only a backend with a PROVEN full-body boundary may call this. Current WS63
 * pure-PCM backend is NOT such a boundary and is not silently switched over.
 * Input begins at the two-byte segmentation/N header plus SDU ordinal; outer
 * linked PDU/group/type fields and MIC/CRC must already be independently handled.
 * counter and expected group-local SDU ordinal come from verified packet/epoch
 * identity, never side logs or payload patterns. Header segment must match the
 * negotiated fixed fragment position. No extra pool; callback remains in poll.
 * Decode/identity failures leave assembler and clock untouched; successful
 * decode retains existing push/callback/drop accounting and timing policy.
 * Does not enable aperiodic, variable fragment geometry or hardware modes. */
audio_result audio_periodic_push_framed(audio_periodic_rx *,uint32_t generation,
    uint64_t counter,uint8_t sdu_in_group,const uint8_t *body,size_t length,
    uint64_t delivery_us,uint64_t deadline_us,const audio_delivery_projection *);
/* Canonical identity-bearing BODY entry. The backend derives id from the
 * accepted wire, verified PDU/group origins and actual received packet, after
 * parent/session/epoch/security checks. It must first prove the BODY boundary.
 * Uses the standard group-local SDU field, segment and N; assembly/public
 * sequence follow id.sdu, NOT id.counter/fragments. Logical identity remains
 * continuous across accepted radio reanchors; a new stream resets history.
 * Checks identity arithmetic and projected protocol target before any clock,
 * copy or callback. This does not authenticate an arbitrary caller-supplied
 * identity, prove a Controller mode or change the existing deadline policy.
 * The low-level push_framed counter above is a LOGICAL assembly counter;
 * never pass a native PDU counter without normalizing its verified origin. */
struct audio_iob_periodic_identity;
/* Task-only conditional time projection AFTER actual standard validation and
 * complete copy into the existing assembler slot. Must recheck live parent,
 * accepted schedule/epoch and time mapping; no application callback, reentry
 * or SDU mutation. Output projection.latest is the unchanged protocol target,
 * deadline is the unchanged local dispatch cutoff. Not a calibrated bound. */
typedef audio_result (*audio_periodic_resolve)(void *,const struct audio_iob_periodic_identity *,
    audio_delivery_projection *,uint64_t *deadline_us);
/* Explicit one-PDU periodic counterpart: validate identity/BODY and copy into
 * a still-unpublished existing slot, observe completion, THEN resolve time.
 * Completion at/after target is rejected, even within dispatch grace. If only
 * resolution/Host processing crosses target, retain the real earlier complete
 * bracket and count ready_late_bind; poll still uses the original deadline.
 * No ISR timestamp, private witness, extra pool or backdated clock is accepted.
 * Failed projection/clock/late completion rolls back this unpublished slot;
 * an older active slot is never overwritten. Legacy APIs remain unchanged.
 * A held duplicate must match the stored protocol target and have a fresh
 * local observation strictly before it; otherwise the held content/metadata
 * stay intact. Late duplicate rejection is an attempt, not loss of that SDU.
 * Before target only, conflicting bytes retain the original INVALID rule.
 * History-only duplicates remain STALE; no target is invented for old history.
 * Only timed budgeted one-PDU geometry is supported; all fragments/modes must
 * use the existing path until their separate complete/target contract exists. */
audio_result audio_periodic_push_identified_resolved(audio_periodic_rx *,uint32_t generation,
    const struct audio_iob_periodic_identity *,const uint8_t *body,size_t length,
    audio_periodic_resolve,void *);
audio_result audio_periodic_push_identified(audio_periodic_rx *,uint32_t generation,
    const struct audio_iob_periodic_identity *,const uint8_t *body,size_t length,
    uint64_t delivery_us,uint64_t deadline_us,const audio_delivery_projection *);
/* Explicit LOCAL immediate-assembly counterpart, for an already established
 * periodic BODY input boundary. Same identity/origin/segment/N validation and
 * fixed pool; only untimed init objects accepted. Complete SDUs may callback
 * within this call, with the original borrow/reentry contract. now/deadline
 * are caller's local processing/assembly lifetime, NOT protocol r1 or a
 * source-generation mapping. Delivery metadata remains absent; no timing or
 * Controller framing capability follows. Timed mode must use the API above. */
audio_result audio_periodic_push_identified_local(audio_periodic_rx *,uint32_t generation,
    const struct audio_iob_periodic_identity *,const uint8_t *body,size_t length,
    uint64_t now_us,uint64_t deadline_us);
/* Earliest delivery first; fresh clock before EACH callback, including after
 * a slow callback. At most AUDIO_RX_SLOTS dispatches/call. Clock failure or
 * backwards observation retains all remaining slots and returns the error;
 * owning session must stop/fault rather than report successful delivery.
 * No whole-missing-SDU inference. Poll does not sleep or allocate. */
audio_result audio_periodic_poll_timed(audio_periodic_rx *);
/* Earliest owned SDU target, for the owning task's absolute wake arbitration.
 * Empty=BUSY, output unchanged; no clock/device access and no timer ownership. */
audio_result audio_periodic_next_delivery(const audio_periodic_rx *,uint64_t *);
audio_result audio_periodic_push(audio_periodic_rx *rx,uint32_t generation,
    uint64_t counter,const uint8_t *pdu,uint16_t length,uint64_t now_us,uint64_t deadline_us);
/* Expires only SDUs with at least one fragment. Whole missing SDUs require
 * the session's negotiated playout timeline; this assembler cannot infer them. */
audio_result audio_periodic_poll(audio_periodic_rx *rx,uint64_t now_us);
/* Cancels owned partial copies; no native references exist in this object. */
audio_result audio_periodic_stop(audio_periodic_rx *rx);
#endif
