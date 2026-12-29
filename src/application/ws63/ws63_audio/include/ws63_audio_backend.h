#ifndef WS63_AUDIO_BACKEND_H
#define WS63_AUDIO_BACKEND_H
#include "ws63_audio.h"

/* Task-owner submission drain after normal session/security polling. Applies
 * pending control, TX expiry/completions and normal callbacks, but does not
 * traverse RX or consume PCM. Caller must retain the normal full poll and
 * absolute RX/sink wake path. No retry/retarget of backend rejection. */
audio_result audio_backend_poll_tx(audio_context *,uint32_t generation);
/* Task owner only. Dispatch callbacks and return credits for completed TX
 * already recorded by the backend. Queued and borrowed slots are untouched.
 * The caller retains the normal control, security, RX and sink polls. */
audio_result audio_backend_poll_tx_completions(audio_context *,uint32_t generation);

/* Private platform boundary; no native Controller structs cross this interface.
 * The backend MUST exclusively own the connection's SSAP dispatcher. These
 * capability bits describe VERIFIED adapter functions, not chip advertising. */
enum {
    AUDIO_BACKEND_SSAP = 1u, AUDIO_BACKEND_ISO = 2u,
    AUDIO_BACKEND_TX_DONE = 4u, AUDIO_BACKEND_RX = 8u,
    AUDIO_BACKEND_QUIESCE = 16u, AUDIO_BACKEND_SECURITY = 32u,
    AUDIO_BACKEND_REQUIRED = 63u,
    /* Local explicit policy, NOT a verified security capability or a wire bit.
     * Only caller-authorized plaintext experiments may set this alternative. */
    AUDIO_BACKEND_PLAINTEXT_EXPERIMENT = 64u,
    /* Local experimental CONFIGURE budget only; NOT an air/standard capability.
     * Allows2s retirement +1s configuration +2s actual parent alignment. */
    AUDIO_BACKEND_PERIOD_SWITCH_EXPERIMENT = 128u,
    /* Receiver-local digital playout experiment, NOT air capability or E2E
     * calibration. Absence retains the fixed local cadence for comparison. */
    AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT = 256u,
    /* Absolute receive-budget timeline, conditional radio projection only.
     * Mutually exclusive with arrival-based phase tracking. */
    AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT = 512u,
    /* Explicit v3 local content-retention policy, requires RECEIVE_BUDGET.
     * No RF/timing capability; absence rejects v3, preserving old semantics. */
    AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT = 1024u
};

typedef struct {
    void *user;
    uint32_t capabilities;
    uint16_t tx_credits;
    uintptr_t (*lock)(void *user);
    void (*unlock)(void *user, uintptr_t key);
    int (*in_isr)(void *user);
    uint64_t (*now_us)(void *user);
    /* Returning OK accepts an asynchronous operation. STOP completion certifies
     * that native media-buffer references are quiescent; the data channel stays
     * associated and core-local tail playout may still be pending. RELEASE and
     * CONFIGURE from READY replace/remove the channel and certify its retirement.
     * A matching late successful completion still certifies safe reclamation,
     * but MUST NOT convert the public operation timeout into success. Without
     * that certificate or real tx_done, timed-out TX storage remains borrowed.
     * For DISCOVER success peer capability/security checks are backend duties. */
    audio_result (*request)(void *user, audio_operation op, uint32_t generation,
                            uint32_t token, const audio_pcm_format *format);
    /* Borrowed owned-pool storage until tx_done or successful quiescence.
     * Failure MUST mean no native references were retained. */
    audio_result (*transmit)(void *user, uint32_t generation, uint32_t ticket,
                             const uint8_t *pcm, uint16_t length, uint64_t deadline_us);
    /* Optional, bounded task-context notification after successful copy/admit,
     * outside core lock. MUST only wake/schedule owner; never run audio_poll,
     * transmit, application logic or wait synchronously. Absent = polling. */
    void (*notify_submit)(void *user);
} audio_backend;

/* Local STOP acceptance brackets the actual core state publication, under the
 * same lock. It is not source intent, backend dispatch or protocol completion.
 * Invalid clocks do not undo an accepted STOP. Historical identity survives
 * completion/rearm; current state/active are an atomic query-time snapshot. */
typedef struct {
    uint64_t before_us,after_us;
    uint32_t generation,token;
} audio_stop_record;
typedef struct {
    audio_stop_record accepted;
    uint32_t current_generation;
    audio_state state;
    uint8_t active,clock_valid;
} audio_stop_observation;
audio_result audio_backend_stop_snapshot(audio_context *,audio_stop_observation *);
/* Private read-only two-credit pressure diagnostic. No PCM pointers/callbacks,
 * polling, retirement or reservation. One current STREAMING generation, outside
 * a core poll; output cannot alias the core. More than two backend credits or
 * pending copies is UNSUPPORTED. Failure leaves output unchanged. */
typedef struct {
    uint64_t generated_us,submitted_us,deadline_us;
    uint32_t ticket;
    uint8_t state; /*0 empty,1 queued,2 backend in-flight,3 completion pending */
} audio_tx_pressure_slot;
typedef struct {
    uint32_t generation,credits,used;
    uint8_t queued,inflight,completed;
    audio_tx_pressure_slot slot[2];
} audio_tx_pressure;
audio_result audio_backend_tx_pressure(audio_context *,uint32_t,audio_tx_pressure *);
/* Versioned local failure evidence, independent of public STOP status v1 and
 * standard STOP wire. One immutable first sample per accepted STOP; subsequent
 * decisions increment seen/overflow, never replace the first. No PCM pointers,
 * allocation, extra clock read or policy change. The actual worker branches
 * record under the core lock. Owner TASK may read during its event callback;
 * wrong historical generation/token or ISR leave output unchanged. A sample
 * classifies a local decision, not why that task ran late or an air outcome.
 * frame_due_valid only certifies checked projection on the retained local
 * sequence axis; reference_us keeps its source-generation meaning/quality. */
#define AUDIO_STOP_FAILURE_VERSION 1u
typedef enum {
    AUDIO_STOP_FAILURE_CURSOR=1, AUDIO_STOP_FAILURE_FRAME_DEADLINE,
    AUDIO_STOP_FAILURE_DRAIN_LIMIT, AUDIO_STOP_FAILURE_CONSUME_RETURN
} audio_stop_failure_reason;
typedef struct {
    uint64_t decision_us,poll_us,previous_sink_us,axis_due_us,frame_due_us;
    uint64_t arrival_us,reference_us,drain_deadline_us,previous_consume_us,missed;
    uint32_t generation,token,seen,overflow,period_us,time_error_us,schedule_epoch;
    uint16_t sequence,axis_sequence;
    uint8_t version,reason,slot_state,time_quality,frame_due_valid,have_axis;
} audio_stop_failure;
audio_result audio_backend_stop_failure(audio_context *,uint32_t generation,uint32_t token,audio_stop_failure *);
/* Per-slot STOP disposition metadata, no PCM/pointer borrowing or clock read.
 * Uses the original RX slots: valid only during STOPPING or stopped READY,
 * before another START/configuration/release; not durable history. Owner task,
 * no active receive/consume borrow. Invalid/stale calls leave outputs intact.
 * Existing immutable first-failure v1 (including overflow) stays unchanged. */
#define AUDIO_STOP_TRACE_VERSION 1u
enum { AUDIO_STOP_TRACE_CONSUMED=1,AUDIO_STOP_TRACE_CANCELLED,AUDIO_STOP_TRACE_EXPIRED };
enum { AUDIO_STOP_TRACE_FAULT=5,AUDIO_STOP_TRACE_POLICY_CANCEL,AUDIO_STOP_TRACE_NO_CONSUMER };
typedef struct {
    uint64_t decision_us,due_us;
    uint16_t sequence;
    uint8_t outcome,reason,due_valid;
} audio_stop_trace_row;
typedef struct {
    uint32_t generation,token;
    uint8_t version,records,eligible,consumed,cancelled,expired,fault,clock_valid;
} audio_stop_trace;
audio_result audio_backend_stop_trace(audio_context *,uint32_t generation,uint32_t token,unsigned index,
    audio_stop_trace_row *,audio_stop_trace *);
/* Read-only bounded exact pending START state. Counters are core lifetime;
 * caller records a same-generation baseline. No PCM/pointer borrowing, clock,
 * callback or completion. Outputs unchanged on wrong token/state/context. */
typedef struct {
    uint64_t accepted,delivered,deadline_us;
    uint16_t first_sequence;
    uint8_t have_queued;
} audio_start_snapshot;
audio_result audio_backend_start_snapshot(audio_context *,uint32_t generation,uint32_t token,audio_start_snapshot *);

/* Ingress may run in ISR; copies bounded metadata/PCM under backend lock.
 * An overflow is explicit. The backend retains its own RX descriptor ownership. */
/* Latches a matching result, not public success. The worker must finish the
 * operation (including retirement callbacks) before its absolute deadline;
 * an on-time result processed too late is also reported as TIMEOUT/FAULTED. */
audio_result audio_backend_complete(audio_context *ctx, uint32_t generation, uint32_t token,
                                     audio_result result);
audio_result audio_backend_tx_done(audio_context *ctx, uint32_t generation, uint32_t ticket,
                                    audio_result result);
/* Read the exact application-provided generation time at the backend's
 * transmit boundary, while that pool copy is borrowed/in-flight. Never infer
 * it from a deadline or admission clock. Task-only, output unchanged on error;
 * not a source-clock calibration or permission to retain a new reference. */
audio_result audio_backend_tx_origin(audio_context *,uint32_t generation,uint32_t ticket,
    uint64_t *generated_us);
/* Internal endpoint scheduling: preserve an earlier absolute expiry while
 * supplying the actual observed generation-complete time. Cannot extend the
 * public100ms bound; all ordinary copy/admission/ownership rules still apply. */
audio_result audio_submit_before(audio_context *,audio_stream_handle,const void *,uint16_t,
    uint64_t generated_us,uint64_t deadline_us,uint32_t *ticket);
audio_result audio_backend_receive(audio_context *ctx, audio_stream_handle stream,
                                    const uint8_t *pcm, const audio_rx_info *info);
/* v3 is an explicit exception to ISR ingress: task-only, outside a core poll,
 * and requires both receive-budget and late-complete capability policies.
 * Current sequence/epoch/remaining response budget are checked again before
 * formal RX; a copied retained-late SDU is not guaranteed to reach a callback. */
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
/* Registered backend owner TASK only, after the ordinary session/parent/radio/
 * security/peer-STOP gate. Dispatch already admitted RX through the SAME formal
 * callback and deadline checks. No control/TX/sink work. ISR refuses; a core
 * poll/callback already in progress returns BUSY, leaving queued copies owned.
 * Pending loss/restore notifications also defer to full poll: the application
 * may STOP in a sync event before any subsequent media callback.
 * Application callbacks may submit/accept async STOP; synchronous poll reentry
 * remains forbidden. Normal full poll must still follow in the owning task. */
audio_result audio_backend_poll_rx(audio_context *,uint32_t generation);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Same serialized owner, after a successful guarded periodic dispatch.
 * Attempt one due, already returned PCM copy. No control, underrun fill,
 * catch-up, RX or STOP progress here. BUSY leaves the full poll intact. */
audio_result audio_backend_consume_due(audio_context *,uint32_t generation);
#endif
#endif
/* Owner-task snapshot, no callbacks/clock/state change. OK only while an exact
 * timed SDU still occupies a formally delivered slot AFTER the application
 * callback returned. BUSY includes merely admitted, borrowed, cancelled and
 * already consumed frames; this is not a durable history or sink receipt.
 * Match generation, sequence AND completion/projection identity, never unwrap
 * a16bit sequence or infer application delivery from ingress acceptance. */
audio_result audio_backend_rx_returned(audio_context *,audio_stream_handle,const audio_rx_info *);
/* Latch a real asynchronous backend failure. Worker emits the fault; native
 * borrowed buffers remain retained until actual completion/quiescence. */
audio_result audio_backend_fault(audio_context *ctx,audio_result reason);
/* Serialized owner task only, outside audio_poll/application callbacks.
 * The transport must fence its native/assembly queues before each transition.
 * Loss cancels owned RX copies but keeps TX references and the silence clock;
 * restoration restarts the60ms prebuffer from fresh ingress. Application sync
 * events are emitted later by audio_poll, never directly from this function. */
audio_result audio_backend_radio(audio_context *ctx,uint32_t generation,int lost);
/* First actual core fault in the current stream. Private observation, not
 * radio failure classification or a cleanup certificate. Preserved through
 * rearm, replaced at the next successful START or a newer generation fault.
 * BACKEND_NOTICE and TX_ORDER do not sample an additional clock. */
enum { AUDIO_FAULT_RX_WATCHDOG=1,AUDIO_FAULT_BACKEND_NOTICE=2,AUDIO_FAULT_CONTROL_TIMEOUT=3,
       AUDIO_FAULT_TX_ORDER=4 };
typedef struct {
    uint64_t observed_us,last_rx_us,streaming_since_us,poll_time_us,operation_deadline_us;
    uint64_t rx_accepted,rx_delivered;
    uint32_t seen,generation,token,origin,clock_valid,tx_used,rx_used,credits;
    audio_result result;
    audio_state state;
    audio_operation operation;
    uint16_t highest_sequence,next_sequence;
    uint8_t pending,dispatched,completed,polling,radio_lost,rebuffering,have_playout,have_highest,deadline_expired;
} audio_core_fault_observation;
/* Read-only, task context including an owning callback. Empty=BUSY; errors
 * leave output unchanged. Never clears/acknowledges a fault or native owner. */
audio_result audio_backend_fault_snapshot(audio_context *,audio_core_fault_observation *);
/* Private latched fault read. Does not clear ownership or acknowledge cleanup. */
audio_result audio_backend_failure(audio_context *ctx);
/* Private owner-task recovery boundary, NOT a replacement for native cleanup.
 * Caller must prove old native/media/control transports have detached first.
 * Requires FAULTED, no poll/callback, no queued/in-flight/completion/RX slots and
 * all credits returned. Never frees or synthesizes completion. Preserves totals,
 * token/ticket and monotonic clock; advances generation and clears time mapping.
 * Does not reconnect, emit success, or advertise audio recovery. */
audio_result audio_backend_rearm(audio_context *ctx);
/* Private identity read, including FAULTED while real TX completions drain.
 * A backend's last request generation may lag after successful STOP/RELEASE. */
uint32_t audio_backend_generation(audio_context *ctx);
/* Serialized owner after audio_poll, never ISR/callback. BUSY means no active
 * consumption clock; errors leave output unchanged. Radio loss may still have
 * a silence deadline. Select the earliest source/playout absolute deadline;
 * do not postpone it on unrelated wakes. During local STOPPING_DRAIN returns
 * the earlier of the retained absolute sink target and drain timeout; no
 * source generation may be rearmed. A ready recovery target between old
 * silence ticks is also considered, without committing/rebasing either axis.
 * Ready without have_playout is not published by normal ingress. Not a remote
 * time or calibration. */
audio_result audio_backend_next_playout(audio_context *,uint32_t generation,uint64_t *due_us);
/* Private read-only timing snapshot, NOT permission to deliver a late SDU.
 * Serialized owner task outside poll/callback/ISR, current RX handle(id2) and
 * exact accepted schedule epoch required. No established/rebuffered timeline
 * returns BUSY: never fabricate arrival+buffer. The frame must be strictly
 * before its absolute play target after the caller's DECLARED response and
 * clock budgets; these values do not certify a physical bound or WCET.
 * No reservation/lease; caller must recheck identities, time, state and pool
 * capacity before publishing. Old push/poll/drop/callback semantics unchanged.
 * Output must not alias ctx and is untouched on failure. Local monotonic
 * timestamps only; clock checks use the last poll/accepted-RX floor and do
 * not turn this read-only query into a new clock calibration/tracker. */
#define AUDIO_PLAYOUT_WINDOW_VERSION 1u
typedef struct {
    uint64_t observed_us,play_us,admit_before_us,slack_us;
    uint32_t generation,schedule_epoch,mapping_sequence,response_us,clock_error_us;
    uint16_t sequence;
    uint8_t version;
} audio_playout_window;
audio_result audio_backend_playout_window(audio_context *,audio_stream_handle,
    uint32_t schedule_epoch,uint16_t sequence,uint32_t response_us,uint32_t clock_error_us,
    audio_playout_window *);
/* Bounded first rejection of each reason during this core's lifetime. These
 * value-only historical samples survive STOP/rearm like the cumulative stats;
 * generation identifies the original stream, not the current active one.
 * Query by serialized owner outside poll/callback/ISR. BUSY means no sample;
 * errors leave output unchanged. Local timestamps are NOT clock calibration. */
typedef struct {
    uint64_t arrival_us, observed_us, previous_us, due_us, observation;
    uint32_t generation, period_us;
    int32_t fraction;
    uint16_t sequence, next_sequence, previous_sequence;
    uint8_t previous_valid, reason;
} audio_playout_reject_sample;
audio_result audio_backend_playout_sample(audio_context *,unsigned reason,audio_playout_reject_sample *);
/* Single worker only. Bounded work per call; returns CONTEXT for ISR/reentrance.
 * now_us must be monotonic, already extended across native counter wraps. */
audio_result audio_poll(audio_context *ctx);
const char *audio_ws63_backend_status(void);
audio_result audio_ws63_init(const audio_callbacks *callbacks, audio_context **ctx);
typedef enum { AUDIO_SECURITY_REQUIRED, AUDIO_SECURITY_PLAINTEXT_EXPERIMENT } audio_security_policy;
audio_result audio_ws63_init_policy(const audio_callbacks *,audio_security_policy,audio_context **);
#endif
