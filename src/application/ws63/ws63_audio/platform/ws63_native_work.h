#ifndef WS63_NATIVE_WORK_H
#define WS63_NATIVE_WORK_H
#include "ws63_audio.h"
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
/* Existing TX dispatch clock, exact active source job/slot only. */
audio_result ws63_native_work_source_dispatch(uint32_t generation,uint32_t ticket,uint64_t dispatch);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
#ifndef WS63_AUDIO_PCM_CORE_DISPATCH
#error "Preclaim tracing requires the retained source dispatch observer"
#endif
typedef enum {
    WS63_PRECLAIM_ORIGIN,
    WS63_PRECLAIM_SECURITY_ENTER,
    WS63_PRECLAIM_SECURITY_LEAVE,
    WS63_PRECLAIM_UPDATE_ENTER,
    WS63_PRECLAIM_UPDATE_LEAVE,
    WS63_PRECLAIM_POINTS,
    WS63_PRECLAIM_ABORT=WS63_PRECLAIM_POINTS
} ws63_preclaim_stage;
typedef struct {
    uint64_t us[WS63_PRECLAIM_POINTS];
    unsigned used,invalid;
} ws63_source_preclaim;
void ws63_native_work_source_preclaim(uint32_t generation,uint32_t ticket,ws63_preclaim_stage);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
#if !defined(WS63_AUDIO_PCM_PRECLAIM_TRACE) || !defined(WS63_AUDIO_PCM_TX_IRQ_COST)
#error "Dispatch IRQ recording requires preclaim and the existing serial TX cost owner"
#endif
typedef struct {
    uint64_t begin_us,end_us,irq_us,away_us,irq_begin_us,irq_end_us,task_begin_us,task_end_us;
    uint32_t calls,switches,irq_id,handler,task;
    audio_result start_result,end_result;
    uint8_t valid,handoff;
} ws63_source_preclaim_irq;
/* For the same Host ticket, hand the running observer to the submit path.
 * With measure=false, only close the prefix. A missing prefix is unsupported. */
audio_result ws63_native_work_source_tx_timing(uint32_t parent,uint32_t generation,uint32_t ticket,int measure);
#endif
#define WS63_WORK_PUBLICATION_TOKEN_VERSION 1u
#if defined(WS63_AUDIO_PCM_IDLE_TIMEOUT) && (!defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_R1_FAILURES) || !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE) || !defined(WS63_AUDIO_PCM_SOURCE_PRIORITY))
#error "Idle timeout guard requires the existing serialized relay, deadline and flush epilogue"
#endif
#if defined(WS63_AUDIO_PCM_INTERNAL_HANDOFF) && (!defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_SOURCE_HANDOFF) || defined(WS63_AUDIO_PCM_HOST_CONTINUATION))
#error "Internal control reason requires the isolated relay/handoff owner"
#endif
/* Private work notifications, never protocol fields. External control remains
 * bit3; the candidate separates only the mandatory local follow-up wake. */
#define WS63_WORK_INTERNAL_CONTROL_REASON 32u
#if defined(WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER) && (!defined(WS63_AUDIO_PCM_HOST_DEADLINE_DEFER) || !defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_SOURCE_PREPARE))
#error "Relay-submit deferral requires the single queued Host, serialized producer and prepared source"
#endif
#if defined(WS63_AUDIO_PCM_HOST_DEADLINE_DEFER) && (!defined(WS63_AUDIO_PCM_SOURCE_TIMER) || !defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN) || !defined(WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER) || !defined(WS63_AUDIO_PCM_SERVICE_TIMING))
#error "Host deadline deferral requires separate timed lanes and the queued Host owner"
#endif
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && defined(WS63_AUDIO_PCM_SOURCE_JOBS) && !defined(WS63_AUDIO_PCM_POST_PHASES)
#error "Relay/source budget observation requires the actual public-submit and Host-flush phases"
#endif
#if defined(WS63_AUDIO_PCM_RESPONSE_PRIORITY) && !defined(WS63_AUDIO_PCM_RELAY_BUDGET)
#error "Response priority experiment requires actual owner priority observations"
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_JOBS) && (!defined(WS63_AUDIO_PCM_SOURCE_BUDGET) || !defined(WS63_AUDIO_PCM_SERVICE_TIMING))
#error "Direct source job observation requires the isolated source/service budget"
#endif
#if defined(WS63_AUDIO_PCM_RELAY_BUDGET) && !defined(WS63_AUDIO_PCM_R1_FAILURES)
#error "Relay budget observation requires actual R1 failure snapshots"
#endif
#if defined(WS63_AUDIO_PCM_R1_FAILURES) && !defined(WS63_AUDIO_PCM_SOURCE_JOBS)
#error "R1 failure snapshots require actual Host/source job observation"
#endif
#if defined(WS63_AUDIO_PCM_POST_PHASES) && !defined(WS63_AUDIO_PCM_R1_FAILURES)
#error "Post phase observations require owned source jobs and frozen R1 failures"
#endif
#if defined(WS63_AUDIO_PCM_HOST_CONTINUATION) && (!defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_SOURCE_HANDOFF))
#error "Host continuation requires the existing relay and one-source control handoff"
#endif
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
typedef struct {
    uint32_t checks,posted,executed,cancelled,deferred,stale,inline_refused,overflow;
    uint32_t deadline,receive,control,queued,epoch;
} ws63_host_continuation_stats;
/* Boot-lifetime bounded metadata; no PCM storage. Task/actual Host only. */
audio_result ws63_native_work_continuation_read(ws63_host_continuation_stats *);
#endif
/* Single coalesced work item. configure/kick/stop are task-only; callback runs
 * on native Host FSM, never on the caller or an ISR. user must remain alive
 * until stop returns OK. The native queue may allocate. It also drives source,
 * RX and completion work: steady-state allocation freedom is NOT certified.
 * Every publication carries a nonzero boot-lifetime scalar token, including
 * normal builds without continuation. Configure/STOP never reset identity;
 * exhaustion rejects BEFORE lending the producer or publishing a queue item.
 * A consumed/cancelled/abandoned token cannot claim a later pending slot. */
typedef struct {
    uint32_t posted, executed, cancelled, coalesced, context_errors;
    uint32_t signals,wakes,rearms,wait_timeouts,signal_errors;
    uint32_t submit_signals;
    uint32_t deadline_signals;
    uint32_t control_signals;
    uint32_t receive_signals;
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    uint32_t host_timer_signals,host_timer_queued,host_timer_active;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    uint32_t deadline_preserved,deadline_offers,overdue_source_requests;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    uint32_t prepare_calls,prepare_ready,prepare_used;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    uint32_t host_prepare_used;
#endif
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SUBMIT_DEFER
    uint32_t relay_submit_deferred,relay_submit_restored;
#endif
} ws63_native_work_stats;
audio_result ws63_native_work_configure(void (*callback)(void *),void *user);
audio_result ws63_native_work_kick(void);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
typedef struct {
    uint32_t checks,skipped,state,dirty,lease,clock,offers,invalid,saturated;
    uint32_t hint,timeouts;
} ws63_work_idle_stats;
/* Existing Host callback only. NULL lease (all zero) revokes its offer.
 * Endpoint must first prove steady media/control quiet,then supply the actual
 * accepted timer lease. The relay independently repeats its live validation. */
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
audio_result ws63_native_work_idle_offer(uint32_t generation,uint64_t source_due,uint64_t host_due);
#else
audio_result ws63_native_work_idle_offer(uint32_t generation,uint32_t token,uint64_t due);
#endif
/* Existing configure caller,ONLY after EventRead TIMEOUT. Does not consume
 * signals,clear dirty,produce,enqueue or change timers on a skip. Every failed
 * condition falls back to the original kick; pending remains BUSY. */
audio_result ws63_native_work_kick_timeout(void);
audio_result ws63_native_work_idle_read(ws63_work_idle_stats *);
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
/* The existing relay may prepare/submit application SDUs before it enqueues
 * the Host item. The SAME pending slot excludes Host execute, reentrant kicks,
 * reconfiguration and cancellation reuse until the producer returns. No new
 * task, PCM queue, ISR application work or native operation is introduced.
 * Configure on the relay before its first kick. Storage remains permanent;
 * stop during production returns BUSY, never permission to release user data. */
audio_result ws63_native_work_set_producer(void (*producer)(void *),void *user);
int ws63_native_work_producer_owned(void);
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
/* The registered relay may borrow private scratch while the coalesced Host
 * item has custody. This callback must not submit, call Host, or use a timer. */
audio_result ws63_native_work_set_source_prepare(audio_result (*prepare)(uint32_t,uint64_t));
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
/* Relay-owned preparation uses the same report as timer-triggered preparation. */
void ws63_native_work_note_source_preparation(audio_result);
#endif
void ws63_native_work_note_prepared_source(void);
#endif
audio_result ws63_native_work_producer_reasons(uint32_t *reasons);
#endif
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN)
/* Producer task after a successful event wait: skip a stale consumed wake if
 * no reason remains. Timeout/bootstrap still use ordinary kick. No allocation
 * or callback if skipped, no change to existing pending-item coalescing. */
audio_result ws63_native_work_kick_notified(void);
#endif
#ifdef WS63_AUDIO_PCM_RX_WAKE_DRAIN
#ifndef WS63_AUDIO_PCM_RELAY_SOURCE
#error "RX wake acknowledgement requires the retained single producer/Host owner"
#endif
/* Native FIFO owner ONLY, under the SAME IRQ exclusion that proved the entire
 * FIFO empty and no copied record borrowed, after its poll finished. Clear
 * only RX bit16. Other bindings count in that FIFO; a later IRQ publishes a
 * new bit. Never acknowledge a merely exhausted budget or a held callback. */
audio_result ws63_native_work_receive_drained(void);
typedef struct {
    uint32_t checks,cleared,preserved,empty_wakes,deferred,relay_deferred,rejected,source_mask,saturated;
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
    uint32_t queued_deferred;
#endif
} ws63_receive_drain_stats;
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
_Static_assert(sizeof(ws63_receive_drain_stats)==40,"bounded boot notification counters only");
#else
_Static_assert(sizeof(ws63_receive_drain_stats)==36,"bounded boot notification counters only");
#endif
audio_result ws63_native_work_receive_stats(ws63_receive_drain_stats *);
#endif
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
/* Host only, inside the SAME IRQ exclusion as the public queued-copy check.
 * Caller has proved no TX slot is queued (state1). Clear only the submission
 * wake reason, never a credit/resource/completion or another notification.
 * Reentrant IRQ exclusion is supported; no clock or application work. */
audio_result ws63_native_work_submission_drained(void);
typedef struct { uint32_t checks,cleared,preserved,empty_wakes,rejected,source_mask,saturated; } ws63_submit_drain_stats;
void ws63_native_work_submission_stats(ws63_submit_drain_stats *);
#endif
audio_result ws63_native_work_stop(void);
/* Optional completion wake for the configure caller (existing bridge task).
 * One static LiteOS event, one waiter, no IRQ enqueue/allocation/app callback.
 * signal_enable/wait are task-only; notify is IRQ-safe and only sets an event.
 * wait sleeps at most one kernel tick, preserving the periodic fallback. Stop
 * disables notification and wakes the waiter; configure cannot race a waiter.
 * Host functional enqueue still occurs ONLY in task through kick(). */
audio_result ws63_native_work_signal_enable(void);
void ws63_native_work_notify(void); /* native TX retirement only */
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC) && \
    defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN) && defined(WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER) && \
    defined(WS63_AUDIO_PCM_SOURCE_PREPARE) && defined(WS63_AUDIO_PCM_R1_FAILURES) && \
    defined(WS63_AUDIO_PCM_SERVICE_TIMING) && !defined(WS63_AUDIO_PCM_1440_SESSION)
#define WS63_RX_WAKE_TRACE 1
/* Diagnostic only. Publication is the boot-lifetime reservation token.
 * posted counts handoffs and may still name an older job during production. */
enum {
    WS63_RX_WAKE_OFF=1, WS63_RX_WAKE_ACTIVE, WS63_RX_WAKE_QUEUED,
    WS63_RX_WAKE_WRITE, WS63_RX_WAKE_WRITE_ERROR
};
enum {
    WS63_RX_PENDING=1, WS63_RX_PRODUCING=2, WS63_RX_ACTIVE=4,
    WS63_RX_PREPARE_DUE=8, WS63_RX_WAITING=16, WS63_RX_PREPARING=32
};
typedef struct {
    uint64_t reserve_us;
    uint32_t notify_token,notify_post,take_token,take_post;
    uint32_t coalesced,prepare_kicks,cancelled;
    uint8_t dirty,state,route,valid;
} ws63_rx_wake_trace;
_Static_assert(sizeof(ws63_rx_wake_trace)==40,"bounded RX wake receipt");
/* Native FIFO only, under its existing publication or borrow lock. */
uint32_t ws63_native_work_rx_notice_locked(ws63_rx_wake_trace *);
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_HOST_STAGES)
#define WS63_RX_NOTIFY_STAGE 1
/* Immediately after notice, inside the same FIFO exclusion. Stage zero
 * means unavailable. The age ends at enqueue_after_us, not IRQ exit. */
uint8_t ws63_native_work_rx_stage_locked(const ws63_rx_wake_trace *,uint64_t,uint32_t *);
#endif
uint8_t ws63_native_work_rx_route_locked(uint32_t before);
void ws63_native_work_rx_take_locked(ws63_rx_wake_trace *);
#endif
/* Owned native RX has finished copying, published its queue slot and released
 * the descriptor. IRQ-safe event only; no Host enqueue/application callback. */
void ws63_native_work_notify_receive(void);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
/* IRQ-safe control event after a protected B2 copy. No inline Host work. */
void ws63_native_work_notify_proposal(void);
#endif
void ws63_native_work_notify_control(void); /* task-only copied control event/request, not TX */
#ifdef WS63_AUDIO_PCM_SOURCE_HANDOFF
#if !defined(WS63_AUDIO_PCM_SOURCE_JOBS) || !defined(WS63_AUDIO_PCM_POST_PHASES)
#error "Source handoff requires the owned source/flush and existing work slot"
#endif
/* Owning Host callback only, after its marked source flush returned. Request
 * CONTROL on the existing event/producer; return OK only after EventWrite.
 * Does not enqueue, release pending, run a callback or change media ownership.
 * Caller must return and must run controls on the next invocation (no loop of
 * handoffs). Failed writes preserve prior reasons; one request per Host post. */
audio_result ws63_native_work_defer_control(void);
#endif
void ws63_native_work_notify_deadline(void); /* bounded timer IRQ wake only */
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
/* Host-only timer (no independent/shared source obligation). Always preserve
 * its reason; an existing work owner can inherit the wake until exit/cancel. */
void ws63_native_work_notify_host_deadline(void);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
/* Owned Host task hint. Retain the deadline reason for publication when the
 * Host item retires. The existing release path owns the EventWrite. */
void ws63_native_work_request_source_due(void);
#endif
void ws63_native_work_notify_submission(void); /* task-only successful admission */
audio_result ws63_native_work_wait(void);
void ws63_native_work_get_stats(ws63_native_work_stats *out);
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#define WS63_WORK_WAKE_SAMPLES 16u
enum { WS63_WAKE_WAITING=0,WS63_WAKE_POSTED=1,WS63_WAKE_RUNNING=2,
    WS63_WAKE_FINISHED=3,WS63_WAKE_CANCELLED=4,WS63_WAKE_CONTEXT=5,WS63_WAKE_DISABLED=6 };
typedef struct {
    uint64_t due_us,fired_us,enqueue_begin_us,enqueue_end_us,host_enter_us,host_exit_us,cancel_us;
    uint32_t generation,token,post,state,joined_existing;
} ws63_native_work_wake_sample;
typedef struct { uint32_t seen,samples,overflow,invalid,clock_errors; } ws63_native_work_wake_stats;
/* Bounded writes from the real deadline IRQ. A validated shared Host token
 * may offer preparation for this exact source target; the task still has to
 * check its lease. Existing notify/kick remain authoritative.
 * First16 system-lifetime firings, never reset by configure or generation reuse.
 * Several IRQs may share one subsequent task post. A fire during execute belongs
 * to a future post, not the callback already in progress. Source-release builds
 * also keep eight first-fire keys; this does not reset this first16 prefix. */
void ws63_native_work_observe_deadline(uint32_t generation,uint32_t token,uint64_t due,uint64_t fired,
    unsigned shared_source);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
/* Separate callback-token range; the legacy Host wake prefix retains its own
 * sequence. Exact source release records may use either timer lane. */
#define WS63_SOURCE_TIMER_TOKEN_BIT UINT32_C(0x80000000)
#endif
audio_result ws63_native_work_wake_read(unsigned index,ws63_native_work_wake_stats *,ws63_native_work_wake_sample *);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && defined(WS63_AUDIO_PCM_SERVICE_TIMING)
#define WS63_AUDIO_SOURCE_RELEASE_TRACE 1
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
#define WS63_AUDIO_SOURCE_IRQ_ENTRY 1
#define WS63_SOURCE_RELEASE_VERSION 2u
#else
#define WS63_SOURCE_RELEASE_VERSION 1u
#endif
/* Already sampled timer IRQ metadata, not a wake cause inferred from time.
 * flags bit0 valid input; bit1 counter saturated; bit2 an earlier fire may
 * have been evicted. An unrelated generation/due remains unrelated. */
typedef struct {
    uint64_t due_us,fired_us;
    uint32_t generation,token,serial,flags,cache_evicted;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    uint64_t entered_us;
    uint32_t irq_id,irq_handler,entry_flags;
    uint64_t arm_begin_us,arm_return_us;
    uint32_t arm_wait_us,arm_flags;
#endif
} ws63_source_release;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
_Static_assert(sizeof(ws63_source_release)==88,"bounded dispatch and arm metadata only");
/* Existing OsIntHandle hooks only. No registration or timer ownership change.
 * This is a handler-dispatch boundary, not the hardware assertion/ISR prologue. */
void ws63_native_work_source_irq_enter(uint32_t id,uint32_t handler,uint64_t now);
void ws63_native_work_source_irq_exit(uint32_t id,uint32_t handler);
/* Task-only metadata from the successful original timer start, while IRQs
 * are still excluded. No clock, timer, notification or admission effect. */
void ws63_native_work_observe_arm(uint32_t generation,uint32_t token,uint64_t due_us,
    uint64_t begin_us,uint64_t return_us,uint32_t wait_us);
#else
_Static_assert(sizeof(ws63_source_release)==40,"bounded timer metadata only");
#endif
/* Exclusive relay producer borrow only. No clock, timer, notification, PCM or
 * ownership change. Missing/old/early/other-deadline metadata is not admission. */
audio_result ws63_native_work_source_release_read(uint32_t generation,uint64_t due_us,ws63_source_release *);
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#define WS63_SOURCE_JOB_VERSION_TEXT "2"
#else
#define WS63_SOURCE_JOB_VERSION_TEXT "1"
#endif
#define WS63_SOURCE_JOB_SAMPLES 4u
#if defined(WS63_AUDIO_PCM_POST_PHASES) && defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
#define WS63_AUDIO_SOURCE_FLUSH_PROFILE 1
#endif
typedef struct {
    uint64_t due_us,generated_us,host_enter_us,host_exit_us;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    ws63_source_release release;
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    uint64_t producer_enter_us,producer_exit_us;
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    uint64_t host_claim_us; /* zero for publication by the relay before the callback */
#endif
    uint32_t parent,generation,index,ticket,post,valid;
    audio_result result;
#ifdef WS63_AUDIO_PCM_POST_PHASES
    uint64_t generation_enter_us,submit_enter_us,submitted_us,flush_enter_us,flush_return_us;
    uint32_t phase_mask; /* 0=no public API call,1=submit returned,3=flush entered,7=flush returned */
    audio_result flush_result;
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    uint64_t flush_step_us[3]; /* backend return, TX return, guarded BODY RX return */
    uint32_t flush_steps,flush_error;
#endif
#endif
} ws63_source_job_sample;
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
/* Two local examples per source generation. Neither a submitted job nor a
 * completed flush is an over-the-air receipt. Timestamps are existing stamps. */
#define WS63_AUTH_SOURCE_SAMPLES 2u
typedef struct {
    uint64_t due,generated,claimed,submitted,flush;
    uint32_t post,frame,ticket,mask;
    audio_result result,status;
} ws63_auth_source_sample;
typedef struct {
    uint32_t parent,generation,checks,blocked,empty,ready,deferred,taken;
    uint32_t calls,accepted,flushed,errors,saturated,samples;
    ws63_auth_source_sample sample[WS63_AUTH_SOURCE_SAMPLES];
} ws63_auth_source_stats;
_Static_assert(sizeof(ws63_auth_source_stats)<=192,"metadata only");
void ws63_native_work_auth_note(uint32_t parent,uint32_t generation,unsigned live,
    unsigned prepared,uint32_t index,int result);
audio_result ws63_native_work_auth_read(uint32_t parent,uint32_t generation,ws63_auth_source_stats *);
#endif
#if defined(WS63_AUDIO_PCM_BODY_RESTART) && defined(WS63_AUDIO_PCM_RELAY_SOURCE) && defined(WS63_AUDIO_PCM_POST_PHASES)
#define WS63_AUDIO_SOURCE_DISTRIBUTION 1
#define WS63_SOURCE_PHASES 6u
/* Exhaustive local intervals, not CPU/IRQ or RF causes:
 * due->generation entry->complete->Host entry->flush entry->return->Host exit.
 * Existing stamps only. The final stamp precedes Host bookkeeping. */
typedef struct {
    uint64_t sum_us,minimum_us,maximum_us;
    uint32_t bins[8];
} ws63_source_phase_distribution;
typedef struct {
    uint32_t parent,generation,jobs,complete,partial,invalid,saturated;
    uint64_t sum_job_us;
    ws63_source_phase_distribution phase[WS63_SOURCE_PHASES];
} ws63_source_distribution;
_Static_assert(sizeof(ws63_source_distribution)<=384,"fixed source metadata,not PCM storage");
/* Exact current source scope, owning Host, after a marked job returned.
 * Failure leaves output unchanged. No clock read, reset, ownership or verdict. */
audio_result ws63_native_work_source_distribution_read(uint32_t parent,uint32_t generation,ws63_source_distribution *);
#if defined(WS63_AUDIO_PCM_PRE_TX_INGRESS) && defined(WS63_AUDIO_PCM_TX_ONLY_FLUSH)
#define WS63_AUDIO_SOURCE_CORE_ENTRY 1
typedef struct {
    uint64_t backend_us,entry_us,return_us;
    uint32_t index,ticket,post;
    audio_result result;
} ws63_source_core_sample;
typedef struct {
    uint32_t parent,generation,jobs,complete,partial,invalid,saturated,samples;
    uint64_t sum_us[2],max_us[2];
    ws63_source_core_sample sample[WS63_SOURCE_JOB_SAMPLES];
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
    uint64_t dispatch_us[WS63_SOURCE_JOB_SAMPLES];
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
    ws63_source_preclaim preclaim[WS63_SOURCE_JOB_SAMPLES];
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
    ws63_source_preclaim_irq preclaim_irq[WS63_SOURCE_JOB_SAMPLES];
#endif
} ws63_source_core_entry;
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
_Static_assert(sizeof(ws63_source_core_entry)<=832,"four bounded preclaim and IRQ records");
#elif defined(WS63_AUDIO_PCM_PRECLAIM_TRACE)
_Static_assert(sizeof(ws63_source_core_entry)<=448,"four bounded preclaim records");
#elif defined(WS63_AUDIO_PCM_CORE_DISPATCH)
_Static_assert(sizeof(ws63_source_core_entry)<=256,"bounded source dispatch metadata,not PCM");
#else
_Static_assert(sizeof(ws63_source_core_entry)<=224,"bounded source metadata,not PCM");
#endif
/* Same Host flush only. Reuse core poll's already-read entry stamp AFTER its
 * return, BEFORE BODY/full poll may overwrite it. Failed poll never lends an
 * old stamp. No clock/notification/media decision; failures do not alter TX. */
audio_result ws63_native_work_source_core_entry(uint32_t generation,uint64_t entry,audio_result result);
audio_result ws63_native_work_source_core_read(uint32_t parent,uint32_t generation,ws63_source_core_entry *);
#endif
#endif
typedef struct {
    uint32_t parent,generation,budget_us,marks,completed,overrun,rejected,clock_errors,samples,saturated;
    audio_result setup_result;
    uint64_t max_job_us,max_callback_us;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    uint64_t max_producer_us,max_producer_to_host_us;
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
    uint32_t phase_attempts,phase_submitted,phase_flushed,phase_invalid;
    uint64_t max_generation_us,max_submit_us,max_before_flush_us,max_flush_us;
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    uint64_t max_flush_part_us[4];
    uint32_t flush_profiled,flush_partial,flush_invalid;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    uint32_t partial_samples,partial_overflow;
#endif
#endif
#endif
} ws63_source_job_stats;
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && defined(WS63_AUDIO_SOURCE_FLUSH_PROFILE)
/* Fixed first4 incomplete job witnesses, not PCM storage or another work
 * queue. Capture at the SAME returned job, before its current slot is reused.
 * A rejected API and an incomplete flush are joined by identity, not totals. */
typedef struct {
    uint64_t due_us,generated_us,host_enter_us,host_exit_us;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    uint64_t host_claim_us;
#endif
    uint32_t parent,generation,index,ticket,post,valid,steps,mask;
    audio_result result,flush_result;
} ws63_source_partial;
_Static_assert(sizeof(ws63_source_partial)<=80,"bounded partial-job metadata");
audio_result ws63_native_work_source_partial_read(unsigned index,ws63_source_partial *);
#endif
/* Task metadata only, on the currently executing registered Host callback.
 * Scope is parent+stream, monotonically renewed; same-scope calls never reset
 * evidence or change its budget. Mark EVERY generation attempt, even failure.
 * No allocation/notification/data ownership/ISR application work. Two bounded
 * TCXO samples per execute, constant aggregate updates, first4 raw jobs.
 * Read returns BUSY and changes neither output while a marked job is active:
 * cold logging must wait for callback return rather than inflate that job. */
#ifdef WS63_AUDIO_PCM_POST_TX_COST
#if !defined(WS63_AUDIO_PCM_TX_IRQ_COST) || !defined(WS63_AUDIO_SOURCE_FLUSH_PROFILE)
#error "Post-TX cost reuses the existing IRQ collector and source flush profile"
#endif
#include "ws63_schedule_trace.h"
typedef struct {
    ws63_irq_cost cost;
    uint32_t parent,generation,index,ticket,post,started,finished;
    audio_result begin_result,end_result;
} ws63_post_tx_cost;
/* First4 source jobs in current scope only, task/cold copy. No read while the
 * source callback owns an active collector. Does not change media outcome. */
audio_result ws63_native_work_post_tx_cost_read(unsigned index,ws63_post_tx_cost *);
#endif
audio_result ws63_native_work_source_scope(uint32_t parent,uint32_t generation,uint32_t budget_us);
audio_result ws63_native_work_source_mark(uint32_t parent,uint32_t generation,uint32_t index,uint32_t ticket,
    uint64_t due_us,uint64_t generated_us,audio_result result);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
/* Host task consumes one completed relay record. Preserves due->Host-return
 * total and the actual Host bracket; generation before Host entry is explicit.
 * No PCM/resource custody is transferred by this metadata API. */
audio_result ws63_native_work_source_external(const ws63_source_job_sample *);
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
/* A live Host callback with no source job and no waiting urgent RX/control. */
int ws63_native_work_host_source_allowed(uint32_t parent,uint32_t generation,unsigned *dirty);
void ws63_native_work_note_host_prepared_source(void);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
int ws63_native_work_host_tail_allowed(uint32_t parent,uint32_t generation);
#endif
#endif
audio_result ws63_native_work_source_read(unsigned index,ws63_source_job_stats *,ws63_source_job_sample *);
#ifdef WS63_AUDIO_PCM_POST_PHASES
/* Only the currently executing owning Host post and its marked source may
 * bracket synchronous public->native dispatch. No retry/notify or data result
 * change. Each accepted boundary adds one bounded TCXO read. BUSY means this
 * post generated no source; STATE means duplicate/out-of-order instrumentation. */
audio_result ws63_native_work_flush_begin(void);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
/* Observer only. Three ordered task markers in the SAME marked source job;
 * no allocation, callbacks, wake, policy change or clock read on idle posts. */
audio_result ws63_native_work_flush_step(unsigned step);
#endif
audio_result ws63_native_work_flush_end(audio_result result);
/* Record already sampled boundaries AFTER public submission. `called` is
 * independent of clock validity: a zero failed sample must not mean skipped.
 * No extra clock read; a skipped API requires submit_enter0 and called0. */
audio_result ws63_native_work_source_inputs(uint32_t parent,uint32_t generation,uint32_t index,
    uint64_t generation_enter,uint64_t submit_enter,int called);
#endif
#endif
#if defined(WS63_AUDIO_PCM_HOST_STAGES) && !defined(WS63_AUDIO_PCM_R1_FAILURES)
#error "Host stage witnesses require owned R1 snapshots"
#endif
#ifdef WS63_AUDIO_PCM_HOST_STAGES
/* Diagnostic call-site identities, NOT scheduler states or airtime results.
 * Only the registered currently running Host may mark. One TCXO read, no
 * notification, allocation or protocol decision; no parent/SDU inference. */
enum {
    WS63_STAGE_ENTRY=1,WS63_STAGE_SSAP,WS63_STAGE_LLCP,WS63_STAGE_PROPERTIES,
    WS63_STAGE_ROOT_RX,WS63_STAGE_CLEANUP,WS63_STAGE_AUTH,WS63_STAGE_CHANNEL,
    WS63_STAGE_PUBLIC,WS63_STAGE_CONTROL,WS63_STAGE_BEFORE_SOURCE,WS63_STAGE_SOURCE,
    WS63_STAGE_FLUSH,WS63_STAGE_DUE_TAIL,WS63_STAGE_AFTER_SOURCE,
    WS63_STAGE_ADMISSION,WS63_STAGE_CHECK_BEFORE,WS63_STAGE_NATIVE_CHANNEL,
    WS63_STAGE_CHECK_AFTER,WS63_STAGE_TX_COMPLETION,WS63_STAGE_RADIO,WS63_STAGE_PERIODIC
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    ,WS63_STAGE_CONTROL_LLCP,WS63_STAGE_CONTROL_AUTH
#endif
};
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
#define WS63_HOST_STAGE_VERSION 2u
#define WS63_HOST_STAGE_LAST WS63_STAGE_CONTROL_AUTH
#else
#define WS63_HOST_STAGE_VERSION 1u
#define WS63_HOST_STAGE_LAST WS63_STAGE_PERIODIC
#endif
audio_result ws63_native_work_stage(unsigned stage);
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
/* Lifetime counts at the independent timer callback. `stage[0]` is running
 * with no valid stage marker for the current post. Other stages identify the
 * last recorded checkpoint, not the interrupted instruction or CPU owner. */
typedef struct {
    uint32_t free,producing,in_flight,early,invalid,saturated;
    uint32_t stage[WS63_HOST_STAGE_LAST+1];
} ws63_source_irq_custody;
audio_result ws63_native_work_source_irq_custody(ws63_source_irq_custody *);
#endif
#define WS63_HOST_STAGE(stage) ((void)ws63_native_work_stage(stage))
#else
#define WS63_HOST_STAGE(stage) ((void)0)
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
#ifdef WS63_AUDIO_PCM_HOST_WALL
#include "ws63_schedule_trace.h"
/* Same TCXO timeline as previous_exit_us and the RX receipt's reserve_us.
 * A zero token means that boundary has no usable cumulative IRQ reading. */
typedef struct {
    uint32_t parent,generation,exit_token,reserve_token,exit_irq_us,reserve_irq_us;
    ws63_irq_parts exit_parts,reserve_parts;
} ws63_reserve_irq;
_Static_assert(sizeof(ws63_reserve_irq)==56,"bounded inter-post clocks");
#ifdef WS63_RX_WAKE_TRACE
/* Entry of the post that owned the FIFO publication. Absent (token=0)
 * unless the same or immediately preceding owner can still be identified. */
typedef struct {
    uint64_t at_us;
    uint32_t token,post,total_us;
    ws63_irq_parts parts;
} ws63_entry_irq;
_Static_assert(sizeof(ws63_entry_irq)<=40,"bounded Host entry sample");
void ws63_native_work_rx_entry(const ws63_rx_wake_trace *wake,ws63_entry_irq *out);
#endif
#endif
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
enum { WS63_HOST_HISTORY_POINTS=32 };
typedef struct { uint64_t at_us;uint32_t stage,mark; } ws63_host_stage_point;
typedef struct {
    uint32_t post,used,seen,errors;
    ws63_host_stage_point points[WS63_HOST_HISTORY_POINTS];
} ws63_host_stage_history;
#if defined(WS63_RX_NOTIFY_STAGE) && defined(WS63_AUDIO_RX_PRIOR_HISTORY)
#define WS63_RX_PRIOR_HISTORY 1
enum { WS63_RX_PRIOR_POINTS=6 };
typedef struct {
    uint64_t entered_us,exit_us,before_us,reserve_us,next_enter_us;
    uint32_t notify_token,notify_post,take_token,take_post,total,age_us;
    uint32_t tx_parent,tx_stream,tx_ticket,tx_index;
    uint8_t used,overflow,history_overflow;
    ws63_host_stage_point notify,points[WS63_RX_PRIOR_POINTS];
} ws63_rx_prior;
_Static_assert(sizeof(ws63_rx_prior)==200,"bounded adjacent post evidence");
/* Consuming Host callback only. Pass the original slot timestamps and notice.
 * On OK, total counts ALL later marks, used is the retained prefix. Zero
 * later marks means notify was the final marker before exit. overflow means
 * total > used, history_overflow means the original 32-point history filled
 * and missed marks. No output is evidence on error. Never an RX admission. */
audio_result ws63_native_work_rx_prior(const ws63_rx_wake_trace *wake,uint64_t enqueue_before_us,
    uint64_t enqueue_after_us,uint64_t dequeued_us,uint8_t stage,uint32_t age_us,ws63_rx_prior *out);
#endif
#endif
typedef struct {
    uint64_t captured_us,enqueue_begin_us,enqueue_end_us,host_enter_us,previous_exit_us;
    uint32_t post,previous_post,running,pending,dirty;
#ifdef WS63_AUDIO_PCM_HOST_STAGES
    uint64_t stage_begin_us;
    uint32_t stage,stage_post,stage_marks,stage_errors;
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
    uint32_t source_kind; /* 0=unknown,1=current marked,2=exact previous returned post */
    ws63_source_job_sample source; /* never an arbitrary old source or a future post */
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
    uint64_t wait_begin_us,wait_return_us;
    uint32_t wait_sequence,relay_tid,relay_priority,host_priority;
    audio_result wait_result;
#endif
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
#ifdef WS63_AUDIO_PCM_HOST_WALL
    ws63_reserve_irq gap;
#endif
    ws63_host_stage_history history; /* exact current post only, owned copy */
#endif
} ws63_host_snapshot;
/* Atomic metadata on the known Host task, even outside our callback. running0
 * explicitly means host_enter is unknown. enqueue_end0 means enqueue has not
 * returned yet (Host preemption is legal). One clock read, no state changes. */
audio_result ws63_native_work_snapshot(ws63_host_snapshot *out);
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
typedef struct {
    uint32_t relay_tid,host_tid,relay_initial_priority,host_initial_priority;
    uint32_t relay_priority,host_priority,waits,clock_errors,saturated;
} ws63_relay_stats;
/* Known Host task, metadata only. Priorities are read from LiteOS, never set.
 * Wait stamps belong to the exact subsequently posted work item. They sample
 * around EventRead, not a certified scheduler ready/running transition. */
audio_result ws63_native_work_relay_read(ws63_relay_stats *);
#endif
#endif
