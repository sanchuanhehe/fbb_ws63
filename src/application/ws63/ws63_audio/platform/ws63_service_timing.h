#ifndef WS63_SERVICE_TIMING_H
#define WS63_SERVICE_TIMING_H
#include "audio_iob_collect.h"
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#include "ws63_turn_trace.h"
#if defined(WS63_AUDIO_PCM_BODY_PSK4M) && !defined(WS63_TURN_OLD_AXIS)
/* Experiment on the 10 ms BN1/flush1 profile only. The source owns
 * scratch before collection. This is not a radio or Host admission lead. */
#define WS63_T_PREPARE_LEAD_US 1500u
#define WS63_T_SCRATCH_BUDGET_US 500u
#endif
#endif
#include "ws63_native_tx.h"
#include "ws63_service_tx.h"
#include "ws63_controller_clock.h"
#if defined(WS63_AUDIO_PCM_TX_REJECT_COST) && !defined(WS63_AUDIO_PCM_TX_IRQ_COST)
#error Rejected TX observation requires the same IRQ collector
#endif
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
#include "ws63_schedule_trace.h"
typedef struct {
    uint64_t prepared_us;
    unsigned owns_cost;
} ws63_service_body_probe;
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
typedef struct {
    audio_radio_task_sample clock;
    ws63_controller_clock_trace trace;
    uint32_t parent,generation,ticket;
    audio_result result;
} ws63_service_controller_clock;
#endif
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
#include "ws63_native_llcp.h"
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
#include "audio_iob_budget.h"
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
#if !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK) || !defined(WS63_AUDIO_PCM_BODY_PSK4M) || defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_INTERNAL_HANDOFF)
#error TX copy-first requires isolated strict RX-copy PSK4M; no other TX provider/internal handoff
#endif
/* Value metadata only. No second clock producer, PCM owner or retry. */
enum { WS63_TX_CLOCK_NONE=0,WS63_TX_CLOCK_COPY=1,WS63_TX_CLOCK_HOST=2,WS63_TX_CLOCK_BLOCKED=3 };
typedef struct {
    ws63_controller_clock_trace trace;
    audio_result copy_result,host_result;
    uint8_t route;
} ws63_tx_clock_route;
#endif
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
#if !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK) || !defined(WS63_AUDIO_PCM_BODY_PSK4M) || defined(WS63_AUDIO_PCM_TX_CONTROLLER_FIRST) || defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE)
#error TX timeout fallback requires the strict current Controller copy and the original task clock as first provider
#endif
typedef struct {
    ws63_controller_clock_trace query;
    uint64_t first_counter;
    uint32_t attempted,usable,published,saturated;
    uint32_t first_stream,first_ticket;
} ws63_tx_clock_fallback;
#endif
#if defined(WS63_AUDIO_PCM_BODY_PSK4M) && defined(WS63_AUDIO_PCM_RELAY_SOURCE)
#define WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG 1
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_TRACE_DEFER) && !defined(WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG)
#error Deferred source observation requires the existing source clock diagnostic
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
typedef struct {
    audio_iob_collect_point point;
    audio_iob_collect_deviation deviation;
    audio_radio_task_sample clock;
    uint64_t generated_us,receipt_before_us,receipt_after_us,observed_us;
    uint32_t ticket;
} ws63_source_clock_point;
typedef struct {
    audio_iob_collect_point origin;
    audio_iob_collect_deviation work; /* owner scratch, not a clock source */
    ws63_source_clock_point record[3]; /* min lower, max upper, latest; NOT a FIFO */
    uint32_t parent,stream,group_ticks,attempts,compared,failed,saturated;
    uint32_t bad_ticket;
    audio_result bad_result;
    uint8_t active;
} ws63_source_clock_trace;
_Static_assert(sizeof(ws63_source_clock_trace)<=768,"bounded scalar metadata, no PCM pool");
#endif
typedef struct {
    audio_radio_task_sample clock;
    audio_iob_collect_window choice;
    audio_iob_sdu_receipt receipt;
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    uint64_t fallback_query_us;
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
    ws63_tx_clock_route tx_clock;
#endif
    uint64_t observed_us,current_counter;
    uint32_t ticket,stream_generation;
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    /* Reuse the existing four accepted prefixes. Observation only, copied
     * synchronously before the next native attempt can replace its scalar
     * record. finished excludes this diagnostic read; no native loan. */
    uint64_t selected_us,finished_us;
    audio_result native_read;
    ws63_native_tx_attempt native;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    ws63_irq_cost irq_cost;
    uint64_t body_prepared_us;
    audio_result irq_result;
#endif
#endif
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE
    ws63_controller_clock_trace controller;
    audio_result controller_result;
#endif
} ws63_service_timing_sample;
enum { WS63_REJECT_GROUP=0,WS63_REJECT_CLOCK=1,WS63_REJECT_SELECT=2,WS63_REJECT_PUBLISH=3 };
enum { WS63_REJECT_BUSY=0,WS63_REJECT_CREDIT,WS63_REJECT_QUEUE,WS63_REJECT_STATE,
    WS63_REJECT_EXPIRED,WS63_REJECT_STALE,WS63_REJECT_SECURITY,WS63_REJECT_CONTEXT,
    WS63_REJECT_ARGUMENT,WS63_REJECT_UNSUPPORTED,WS63_REJECT_DATA,WS63_REJECT_RESOURCE,
    WS63_REJECT_OTHER,WS63_REJECT_CLOCK_SAMPLE,WS63_REJECT_CODES };
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
#if !defined(WS63_AUDIO_PCM_BODY_PSK4M) || defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE)
#error RX clock trace requires the explicit PSK4M BODY with original TX/source clock policy
#endif
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
#define WS63_RX_CLOCK_VERSION "3"
#define WS63_RX_CLOCK_CONTINUATION "0"
#define WS63_RX_CLOCK_POLLS "0"
#elif defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
#define WS63_RX_CLOCK_VERSION "2"
#define WS63_RX_CLOCK_CONTINUATION "1"
#else
#define WS63_RX_CLOCK_VERSION "1"
#define WS63_RX_CLOCK_CONTINUATION "0"
#endif
#ifndef WS63_RX_CLOCK_POLLS
#define WS63_RX_CLOCK_POLLS "256"
#endif
enum { WS63_RX_CLOCK_TASK=1,WS63_RX_CLOCK_PROJECT=2,WS63_RX_CLOCK_SAMPLES=4 };
typedef struct {
    uint64_t sdu,counter,group,native_base,host_us,enqueue_before_us,enqueue_after_us,dequeued_us;
    uint32_t stream,rx_epoch,native_epoch;
    uint16_t event,sed_group;
} ws63_rx_clock_identity;
typedef struct {
    ws63_rx_clock_identity identity;
    audio_radio_instant target;
    audio_radio_task_sample sample; /* valid ONLY after successful task clock */
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    ws63_controller_clock_trace provider; /* actual copy query, never fake MMIO */
#else
    ws63_task_clock_capture capture;
#endif
    uint32_t parent;
    audio_result task_result,result;
    uint8_t stage,sample_valid;
} ws63_rx_clock_failure;
typedef struct {
    ws63_rx_clock_failure current,records[WS63_RX_CLOCK_SAMPLES];
    uint32_t attempts,succeeded,failed[2],cause[2][WS63_REJECT_CODES],phase[6];
    uint32_t used,overflow,saturated;
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    uint32_t provider_reason[WS63_CC_REASONS];
    uint64_t provider_max_age,provider_max_span;
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
    /* First2 successfully acquired continuations, not a PCM/callback queue.
     * A usable clock can still fail projection or subsequent media admission. */
    ws63_rx_clock_failure rescued[2];
    uint32_t continued,completed,usable,stops[6],rescue_used;
#endif
} ws63_rx_clock_trace;
_Static_assert(sizeof(ws63_rx_clock_trace)<=2048,"bounded RX clock metadata, not a PCM queue");
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
typedef struct {
    ws63_controller_clock_trace clock;
    uint64_t counter,reference_observed_us;
    uint32_t stream,reference_generation;
    audio_result projection_result;
} ws63_rx_retained_point;
typedef struct {
    ws63_rx_retained_point points[2];
    uint32_t considered,usable,projection_failed,used,reasons[WS63_CC_REASONS],saturated;
} ws63_rx_retention_trace;
_Static_assert(sizeof(ws63_rx_retention_trace)<=384,"fixed last-good metadata; no PCM queue");
#endif
#endif
typedef struct {
    audio_radio_task_sample clock;
    uint64_t current,observed_us,selected_us,finished_us,generated_us,deadline_us,target,after_us,through_us;
    audio_iob_sdu_receipt receipt;
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    uint64_t fallback_query_us;
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
    ws63_tx_clock_route tx_clock;
#endif
    /* Task wall-clock AFTER selection, before native submit. Diagnostic only:
     * zero means selection was not reached. Not CPU time, copy time or a new
     * collection target. Never retained by Controller or used for admission. */
    uint32_t ticket,source_generation,group_ticks;
    audio_result result,raw_result; /* acquisition result and published class distinct */
    uint8_t stage,flags; /*1 actual group,2 actual clock,4 successful immutable choice */
    uint8_t receipt_assigned; /* assignment can be known even when too late to load */
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    ws63_irq_cost irq_cost;
    uint64_t body_prepared_us;
    audio_result irq_result;
#endif
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
    audio_result native_read;
    ws63_native_tx_attempt native;
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
    ws63_service_controller_clock controller;
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
    ws63_task_clock_capture clock_capture;
#endif
} ws63_service_timing_rejection;
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
typedef struct {
    ws63_task_clock_capture capture;
    uint32_t ticket,stream_generation;
} ws63_service_clock_rescue;
#endif
#if defined(WS63_AUDIO_PCM_HOST_HISTORY) && defined(WS63_AUDIO_PCM_TX_RESERVE) && \
    defined(WS63_AUDIO_RX_PRIOR_HISTORY)
#define WS63_RECENT_PUBLISH_HISTORY 1
/* Only the two most recent Host adapter exits. A ticket alone cannot
 * identify the previous callback. Cross-reference the worker mark too. */
typedef struct {
    uint64_t intended,target,through_us,selected_us;
    uint32_t parent,stream,ticket;
    int32_t result;
    uint8_t edge,assigned,stage;
} ws63_recent_publish;
#endif
/* One serialized channel owner, fixed workspace, no payload/reference owner.
 * Explicit conditional experimental policy, never a calibrated clock proof. */
typedef struct {
    /* Private synchronous adapter publication borrow. Only the timed SDU
     * bridge sets these while calling submit; never an application callback,
     * native reference, queued closure or second sender. Cleared before return. */
    audio_result (*borrowed_publish)(void *,const ws63_native_tx_pair_window *);
    void *borrowed_publish_user;
    const audio_iob_sdu_receipt *borrowed_receipt;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    ws63_service_body_probe *borrowed_probe;
#endif
    audio_radio_task_sample clock;
#ifdef WS63_AUDIO_PCM_TX_CLOCK_FALLBACK
    ws63_tx_clock_fallback tx_clock_fallback;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_CLOCK_DIAG
    ws63_source_clock_trace source_clock;
#endif
#ifdef WS63_AUDIO_PCM_TX_CONTROLLER_FIRST
    ws63_tx_clock_route tx_clock;
    uint32_t tx_clock_calls,tx_clock_reason[WS63_CC_REASONS],tx_clock_routes[4],tx_clock_host_failed;
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
    ws63_rx_clock_trace rx_clock; /* parent lifetime; never reset at media START */
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    ws63_rx_retention_trace rx_retention;
#endif
#endif
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    /* Borrowed only during submit_cutover; never retained across a Host call. */
    const audio_iob_collect_cutover *cutover;
#endif
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    struct { uint64_t counter;uint32_t generation,ticket;unsigned stage,flags; } zero_last;
#endif
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
    ws63_service_controller_clock controller;
    ws63_service_controller_clock controller_sample[2][4];
    uint32_t controller_calls[2],controller_reason[2][WS63_CC_REASONS];
    uint64_t controller_max_age[2],controller_max_span[2];
    uint8_t controller_used[2];
#endif
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
    ws63_task_clock_capture clock_capture; /* owner workspace, no native refs */
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
    uint32_t clock_calls,clock_continued,clock_completed,clock_usable;
    uint32_t clock_time,clock_invalid,clock_limit,clock_readout_busy;
    ws63_service_clock_rescue clock_rescue[4];
    uint8_t clock_rescue_used;
#endif
#endif
    audio_radio_task_window projected;
    audio_iob_collect_window choice;
    ws63_service_timing_sample tx[4];
    ws63_service_timing_sample origin;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    /* One Host, one outstanding early claim. No data or Controller pointer.
     * A nominal projection can order work but cannot grant a publication. */
    struct {
        uint64_t first_pdu,anchor_pdu,prepare_us,after_us,through_us,expected,first_rx_us,anchor_group;
        uint32_t anchor_tick;
        ws63_turn_stream rows[2];
        ws63_turn_reason decision;
        uint8_t used,edge,overflow,old;
        uint32_t parent,stream,period_us,ordinal,ticket;
        uint32_t considered,early[2],matched,expired,different,stale;
    } turn;
#ifdef WS63_RECENT_PUBLISH_HISTORY
    ws63_recent_publish recent[2];
#endif
#endif
    uint32_t tx_attempts,tx_accepted,tx_rejected,rx_mapped,clock_errors,origin_checks;
    uint32_t receipt_assigned,receipt_entry_late,receipt_clock_late;
    uint32_t selection_checked,selection_late,selection_invalid,selection_saturated;
    uint32_t source_generation;
    uint32_t reject_stage[4],reject_code[WS63_REJECT_CODES];
    ws63_service_timing_rejection rejection[4];
    uint8_t busy,tx_used,origin_valid,rejection_used;
#ifdef WS63_AUDIO_PCM_SOURCE_BUDGET
    audio_radio_task_window source_rx;
    audio_iob_source_phase_budget source_trial,source_budget;
    uint32_t source_phase_checks,source_phase_failures;
#endif
} ws63_service_timing;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
int ws63_service_timing_turn(ws63_service_timing *,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now);
int ws63_service_timing_turn_preload(ws63_service_timing *,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now);
int ws63_service_timing_window_open(const ws63_service_timing *,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now);
int ws63_service_timing_window_open_shifted(const ws63_service_timing *,uint32_t parent,
    uint32_t stream,uint64_t origin,uint32_t ordinal,int32_t open_shift_us,
    int32_t close_shift_us,uint64_t now);
uint64_t ws63_service_timing_claim_due(const ws63_service_timing *,uint32_t parent,
    uint32_t stream,uint64_t origin,uint32_t ordinal,uint64_t now);
uint64_t ws63_service_timing_claim_due_shifted(const ws63_service_timing *,uint32_t parent,
    uint32_t stream,uint64_t origin,uint32_t ordinal,int32_t open_shift_us,
    int32_t close_shift_us,uint64_t now);
int ws63_service_timing_tx_urgent(const ws63_service_timing *,uint32_t parent,uint32_t stream,
    uint64_t now,uint32_t margin_us);
uint64_t ws63_service_timing_wake_due(const ws63_service_timing *,uint32_t parent,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint32_t period_us);
audio_result ws63_service_timing_reanchor_turn(ws63_service_timing *,uint16_t acb,
    uint32_t generation,const audio_iob_wire *,unsigned first,uint64_t group_origin);
#endif
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
/* Both callers ask before the timing stage increments its attempt count. */
static inline int ws63_service_tx_cost_wanted(const ws63_service_timing *s)
{
#ifdef WS63_AUDIO_PCM_TX_REJECT_COST
    return s->tx_used<4 || (s->tx_attempts<16 && s->rejection_used<4);
#else
    return s->tx_used<4;
#endif
}
#endif
audio_result ws63_service_timing_project(ws63_service_timing *,uint16_t acb,uint32_t generation,audio_radio_instant);
#ifdef WS63_AUDIO_PCM_RX_CLOCK_TRACE
/* Same conditional projection; default clock retains256 polls, trace3 uses
 * the strictly validated native Controller copy. Identity is borrowed only for
 * this synchronous call. Observation cannot retry, retarget or deliver media. */
audio_result ws63_service_timing_project_rx(ws63_service_timing *,uint16_t,uint32_t,
    audio_radio_instant,const ws63_rx_clock_identity *);
#endif
audio_result ws63_service_timing_submit(ws63_service_timing *,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *,unsigned first,uint64_t group_origin,uint32_t stream,uint32_t ticket,
    const uint8_t *,uint16_t,uint64_t generated,uint64_t deadline);
/* Complete BUSINESS SDU -> same receipt/clock/immutable BN1 collection
 * assignment -> existing standard BODY owned copy and retirement metadata.
 * Task/serialized owner only. request.window MUST be NULL: never accept a
 * caller-fitted target or fall back to FIFO. One SDU/PDU per group, FT1 only.
 * geometry is an already-admitted DATA quota, not native/PHY length. Caller
 * still owns wire/framing/native/security/resource admission; this does not
 * enable a SDK mode, negotiate A/R or prove calibrated timing. All borrows end
 * on return, even rejection. DATA after publication may retain native debt:
 * owner must fault/retire; never reset metadata or assume zero acceptance. */
audio_result ws63_service_timing_submit_periodic(ws63_service_timing *,uint16_t acb,
    const audio_iob_wire *,unsigned first,uint64_t group_origin,ws63_service_tx *,const ws63_service_tx_sdu *);
/* Private non-empty integration entry. Caller supplies accepted immutable
 * old/new views, not an arbitrary pending proposal. Does not enable/arm the
 * native update backend. Default build returns UNSUPPORTED. */
audio_result ws63_service_timing_submit_cutover(ws63_service_timing *,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_collect_cutover *,unsigned first,uint32_t stream,uint32_t ticket,
    const uint8_t *,uint16_t,uint64_t generated,uint64_t deadline);
/* Same complete-SDU borrow and standard BODY publisher, with the existing
 * accepted old/new collection axis. Only phase-only BN1/FT1 is admitted;
 * new-axis submission still waits for the install owner's real arm. */
audio_result ws63_service_timing_submit_periodic_cutover(ws63_service_timing *,uint16_t acb,
    const audio_iob_collect_cutover *,unsigned first,ws63_service_tx *,const ws63_service_tx_sdu *);
audio_result ws63_service_timing_origin(ws63_service_timing *,uint16_t acb,uint16_t handle,
    uint32_t generation,const audio_iob_wire *,unsigned first,uint64_t group_origin,uint64_t *,uint64_t *);
#endif
