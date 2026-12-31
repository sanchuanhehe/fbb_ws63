#ifndef WS63_SERVICE_CHANNEL_H
#define WS63_SERVICE_CHANNEL_H
#include "audio_service_owner.h"
#include "ws63_native_channel.h"
#include "ws63_audio_periodic.h"
#include "ws63_native_tx.h"
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
#include "ws63_tx_retire_trace.h"
#endif
#include "ws63_service_tx.h"
#include "ws63_radio_planner.h"
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
typedef struct { uint32_t checks,ready,runs,accepted,errors; } ws63_rx_checkpoint;
#endif
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Task-owned, one per observed START. Uses the upper QUEUED time bracket,
 * never a TXPD timestamp or a statement about RF transmission. */
typedef struct {
    uint32_t stream,valid,invalid,min_us,max_us,bins[5];
} ws63_queue_slack;
#if defined(WS63_RX_WAKE_TRACE) && defined(WS63_AUDIO_PCM_READY_PROJECT) && defined(WS63_AUDIO_PCM_TX_RESERVE)
#define WS63_RX_FIFO_WAIT 1
#ifdef WS63_RX_PRIOR_HISTORY
#include "ws63_service_timing.h"
#endif
/* Task-only, two normal receive epochs. No pointers or FIFO ABI changes. */
typedef struct {
    uint32_t stream,epoch,max_us,notify_post,take_post;
    uint16_t samples,errors,bins[6],same,cross,unknown,event;
    uint8_t route;
#ifdef WS63_RX_NOTIFY_STAGE
    /* Indexed by the enqueue owner's last marker, never the consumer's.
     * Each sum is bounded by the existing, saturation-checked samples. */
    uint16_t late,at_take,after_take,no_target;
    uint16_t phase[2][6],phase_late[2][6];
#ifdef WS63_TURN_OLD_AXIS
    /* Last unanswered checkpoint. One serialized task, scalar time and
     * identity only. Matched when the same frame reaches periodic push. */
    struct ws63_rx_delay {
        uint64_t counter,queued_us,seen_us;
        uint32_t parent,epoch,stream;
        uint16_t handle;
        uint8_t edge,reason;
    } first;
    uint16_t deferred[6],late_deferred[6],by_edge[3],late_edge[3];
    uint16_t seen_before,late_at_first,unresolved,without_check;
    uint16_t retained,irq_covers,irq_after,irq_unknown;
#endif
#ifdef WS63_RX_PRIOR_HISTORY
    /* Longest active, cross-post, late FIFO residence per stream.
     * Keep failed lookups visible. No selection by available evidence. */
    struct ws63_rx_cross_sample {
        ws63_rx_prior prior;
        ws63_recent_publish tx;
        uint8_t tx_matches;
        uint64_t group,queued_us,check_us,take_us,parsed_us,complete_us,projected_us,target_us,decision_us;
        uint32_t notify_token,notify_post,take_token,take_post,delay_us;
        uint16_t calls;
        uint8_t stage,reason,edge;
        int result;
    } peak;
#endif
#endif
} ws63_rx_fifo_wait;
#endif
#endif
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
#if (defined(WS63_AUDIO_PCM_SERVICE_TIMING) && !defined(WS63_AUDIO_PCM_BODY_PERIODIC)) || (defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && !defined(WS63_AUDIO_PCM_BODY_MEDIA_UPDATE)) || defined(WS63_AUDIO_PCM_1440_SESSION) || (defined(WS63_AUDIO_PCM_PSK4M) && !defined(WS63_AUDIO_PCM_BODY_PSK4M))
#error BODY transport experiment is baseline local320 only; no timing/update/high-format mixing
#endif
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
#include "ws63_stream_observation.h"
#endif
#if defined(WS63_AUDIO_PCM_RX_ENTRY) && !defined(WS63_AUDIO_PCM_SERVICE_TIMING)
#error RX entry admission requires the timed task-owned receiver
#endif
#if defined(WS63_AUDIO_PCM_RX_AFTER_LLCP) && !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
#error Post-LLCP ingress requires the timed BODY task owner
#endif
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) && !defined(WS63_AUDIO_PCM_R1_FAILURES)
#error RX admission trace requires bounded R1 failure ownership
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
#if !defined(WS63_AUDIO_PCM_RECEIVE_BUDGET) || !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PCM_RX_TASK_DISPATCH) || !defined(WS63_AUDIO_PCM_R1_FAILURES)
#error Late complete requires secure receive-budget task dispatch and R1 evidence
#endif
#if !defined(WS63_AUDIO_PCM_LATE_RESPONSE_US) || !defined(WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US)
#error Late complete requires explicit declared response and conditional clock budgets
#endif
#if WS63_AUDIO_PCM_LATE_RESPONSE_US < 1 || WS63_AUDIO_PCM_LATE_RESPONSE_US > 100000 || WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US < 0 || WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US > 100000
#error Late complete budget outside the bounded experimental range
#endif
typedef struct { uint64_t checked,kept,budget,unavailable,errors; } ws63_late_policy_stats;
#define WS63_R1_TYPES 4u
#else
#define WS63_R1_TYPES 3u
#endif
#if defined(WS63_AUDIO_PCM_CHANNEL_DUE) && !defined(WS63_AUDIO_PCM_DUE_PRIORITY)
#error Channel checkpoints require the guarded held-RX owner
#endif
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
typedef struct { uint32_t checks,runs,deferred,delivered,late,incomplete,errors; } ws63_due_priority_stats;
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
#if !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !defined(WS63_AUDIO_PCM_RX_ENTRY) || !defined(WS63_AUDIO_PCM_RX_TASK_DISPATCH)
#error BODY task service requires periodic BODY, native entry and task RX dispatch
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
#ifndef WS63_AUDIO_PCM_SOURCE_PRIORITY
#error BODY control service requires the isolated due-source priority owner
#endif
#define WS63_BODY_SERVICE_BOUNDARIES 4u
#else
#define WS63_BODY_SERVICE_BOUNDARIES 2u
#endif
typedef struct {
    uint32_t calls[WS63_BODY_SERVICE_BOUNDARIES],gated,deferred,dispatch_runs,errors,reentry;
#ifdef WS63_AUDIO_PCM_BODY_DUE_FIRST
    uint32_t held_queries,held_due,held_completed;
#endif
#ifdef WS63_AUDIO_PCM_BODY_CONTROL_SERVICE
    uint32_t ready_gated,ready_empty,ready_future,ready_due,ready_fallback,ready_errors;
#endif
    uint8_t running,saturated;
} ws63_body_task_service_stats;
#endif
#ifdef WS63_AUDIO_IOB_PARAMETERS
#include "audio_iob_labels.h"
/* Private Host result, not ISO installation or an application PCM event. */
typedef struct {
    uint32_t generation,epoch,sequence;
    audio_result result;
    uint8_t tag,accepted;
} ws63_parameter_result;
#endif
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
#if !defined(WS63_AUDIO_IOB_PARAMETERS) || (defined(WS63_AUDIO_IOB_UPDATE_EMPTY) && defined(WS63_AUDIO_PCM_SESSION))
#error Empty ISO phase installation requires labels and forbids PCM sessions
#endif
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && !defined(WS63_AUDIO_PCM_SERVICE_TIMING)
#error Media phase installation requires the formal timed PCM service
#endif
#include "ws63_service_update.h"
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
#ifndef WS63_AUDIO_IOB_PARAMETERS
#error Parameter timing requires the owning label service
#endif
#include "ws63_parameter_timing.h"
#endif
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
#ifndef WS63_AUDIO_IOB_PARAMETERS
#error Retired trace requires the owning label service
#endif
/* Serialized Host owner, parent lifetime. Value copies only, no Controller,
 * wire or PCM buffer pointers. Observation overflow never gates protocol. */
typedef struct {
    uint64_t captured_us;
    uint32_t epoch,stream,sequence;
    audio_result result;
    uint16_t opcode;
    uint8_t kind,side,tag,origin,media,length,accepted,parent_close;
    union { uint8_t bytes[52];uint32_t counts[6]; } value;
} ws63_parameter_trace_record;
typedef struct {
    ws63_parameter_trace_record record[16];
    uint32_t overflow,invalid,saturated;
    uint8_t used,reported;
} ws63_parameter_trace;
_Static_assert(sizeof(ws63_parameter_trace)<=1424,"bounded control observation storage");
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#include "ws63_service_timing.h"
#include "ws63_stream_observation.h"
#endif
#if defined(WS63_AUDIO_PCM_DUE_GUARD_TRACE) && (!defined(WS63_AUDIO_PCM_R1_FAILURES) || !defined(WS63_AUDIO_PCM_HOST_STAGES) || !defined(WS63_AUDIO_PCM_DUE_PRIORITY))
#error Due guard trace requires owned R1 snapshots, Host stages and held-RX guards
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
/* One owning-Host invocation, six monotonic local TCXO boundaries. No PCM,
 * pointers or clock conversion; frozen only while this invocation is active. */
typedef struct {
    uint64_t phase_us[6];
    uint32_t serial,steps,active,clock_error;
} ws63_due_guard_sample;
typedef struct {
    ws63_due_guard_sample current;
    uint32_t started,clock_errors,saturated;
} ws63_due_guard_trace;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
#include "ws63_native_work.h"
#include "ws63_native_deadline.h"
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
#if !defined(WS63_AUDIO_PCM_SERVICE_TIMING) || (!defined(WS63_AUDIO_PCM_1440_SESSION) && !defined(WS63_AUDIO_PCM_BODY_PERIODIC))
#error RX admission trace requires timed high-SDU or explicit periodic BODY private ABI
#endif
typedef struct {
    uint64_t enqueue_before_us,enqueue_after_us,dequeued_us,preproject_us,projected_us,native_base;
    uint32_t native_parent,native_rx_epoch;
    uint16_t handle,event,sed_group,air_control;
    uint8_t present,time_valid;
#ifdef WS63_RX_NOTIFY_STAGE
    uint8_t notify_stage;
    uint32_t notify_age_us;
#endif
#ifdef WS63_RX_WAKE_TRACE
    ws63_rx_wake_trace wake;
#ifdef WS63_AUDIO_PCM_HOST_WALL
    ws63_entry_irq entry;
#endif
#endif
} ws63_rx_admission_sample;
#ifdef WS63_RX_NOTIFY_STAGE
_Static_assert(offsetof(ws63_rx_admission_sample,wake)==72,"fixed RX admission ABI");
#ifdef WS63_AUDIO_PCM_HOST_WALL
_Static_assert(sizeof(ws63_rx_admission_sample)==152,"fixed RX admission and entry ABI");
#endif
#endif
#endif
typedef struct {
    audio_periodic_failure failure;
    ws63_host_snapshot host;
    ws63_deadline_snapshot timer;
    uint32_t parent,generation,epoch,ordinal;
    audio_result host_result,timer_result;
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    ws63_rx_admission_sample rx_chain;
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    ws63_due_guard_sample due_guard;
#endif
#ifdef WS63_AUDIO_PCM_SCHEDULE_TRACE
    uint32_t schedule_handle;
    audio_result schedule_result;
#endif
} ws63_r1_failure_sample;
typedef struct {
    ws63_r1_failure_sample sample[4];
    uint32_t seen,omitted,saturated,invalid,epoch_seen;
    uint32_t count[WS63_R1_TYPES],epoch_count[WS63_R1_TYPES],epochs,epoch;
    uint8_t used,cursor;
} ws63_r1_failure_trace;
#endif
#ifndef WS63_AUDIO_IOB_OPEN_LEAD_EVENTS
#define WS63_AUDIO_IOB_OPEN_LEAD_EVENTS 40
#endif
#if WS63_AUDIO_IOB_OPEN_LEAD_EVENTS != 20 && WS63_AUDIO_IOB_OPEN_LEAD_EVENTS != 40
#error Unsupported IOB OPEN lead experiment
#endif
const char *ws63_service_channel_open_profile(void);
/* One static Host-task object per Controller. Explicit partial backend:
 * Default320B/10ms; explicit20ms build additionally admits640B/20ms. Both
 * are symmetric unencrypted rows, not universal Controller capabilities. Media opt-in requires real task
 * callbacks; SSAP START/STOP replies must await owner.completed_epoch/result.
 * Uses real native calls, never diagnostic injection or copied fake completion.
 * Caller owns the ordinary LLCP binding and routes its callbacks here exactly
 * once; caller must disconnect the actual parent when needs_parent_close is set.
 * Continue poll after errors until retired; never zero live native references. */
typedef struct {
    uint64_t accepted,delivered,duplicates,stale,invalid,expired,overflow,cancelled;
    audio_periodic_causes causes; /* retired epochs only; live epoch separate */
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    ws63_late_policy_stats late;
#endif
    uint32_t epochs;
#ifdef WS63_AUDIO_PCM_READY_PROJECT
    uint64_t ready_projections,ready_late_bind,ready_rejected,ready_rollbacks;
#endif
    uint16_t high_water;
} ws63_service_rx_totals;
#define WS63_RX_IDENTITY_SAMPLES 4u
typedef struct {
    audio_iob_periodic_identity identity;
    audio_radio_instant raw,local,remote;
    int64_t group_phase_us;
    uint64_t base;
    uint32_t generation,source_generation,epoch,instant,group_ticks,reference;
    uint32_t period_us,anchor_us,reference_us;
    uint16_t native_event,sed_group,control,length,sdu_bytes,pdu_bytes;
    uint8_t first,new_packets,flush;
    audio_result clock_result;
    audio_radio_task_sample task_clock;
    audio_radio_task_window task_window;
    uint64_t host_observed_us;
    audio_result task_result,window_result;
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
    ws63_controller_clock_trace controller;
    audio_result controller_result;
#endif
} ws63_rx_identity_sample;
typedef struct {
    /* Native-owner lifetime; sample retains its OWN OPEN and stream identity.
     * Metadata only, no PCM or Controller pointers. No reset at source START. */
    ws63_rx_identity_sample sample[WS63_RX_IDENTITY_SAMPLES];
    uint32_t seen,derived,invalid,mapped,clock_errors,event_match,sed_match,phase_in_group,saturated;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    uint32_t diagnostic_attempts,diagnostic_omitted,projection_attempts,projection_failures;
#endif
    uint8_t used;
} ws63_rx_identity_observation;
typedef struct {
    uint64_t group,target_us,deadline_us,stop_before_us,stop_after_us;
    uint32_t generation,token,closure;
    uint8_t timed,ready,status,kind;
} ws63_stop_cancel_sample;
enum { WS63_OPEN_QUEUED,WS63_OPEN_PARENT,WS63_OPEN_PROPOSAL,WS63_OPEN_TRANSLATE,
    WS63_OPEN_SEND,WS63_OPEN_PEER,WS63_OPEN_RELEASE_CONTROL,WS63_OPEN_CONSTRUCT,
    WS63_OPEN_OBSERVE,WS63_OPEN_PARAMETERS,WS63_OPEN_READY,WS63_OPEN_STAGES };
typedef struct {
    ws63_open_map_probe map;
    uint64_t observed_us;
    ws63_llcp_tx_token control;
    audio_result result,probe_result;
    uint8_t stage,sent,received,acked,held,native_state;
} ws63_open_admission_sample;
typedef struct {
    /* Two named snapshots, not a purported exhaustive event journal. First
     * wait and terminal only; counters/last checkpoint describe omitted polls.
     * Fault capture precedes owner mutation, teardown and explicit LLCP close. */
    ws63_open_admission_sample first,terminal;
    uint64_t last_us,deadline_us;
    uint32_t epoch,checks,waits,overflow,saturated;
    uint32_t stages[WS63_OPEN_STAGES];
    audio_result last_result;
    uint8_t last_stage,have_first,have_terminal,reported;
} ws63_open_admission_trace;
_Static_assert(sizeof(ws63_open_admission_trace)<=512,"bounded OPEN diagnostic storage");
typedef struct {
    /* First actual fail() site, before fault/teardown; no new time read. */
    ws63_parent_live_failure parent_live;
    uint32_t site,generation,stream,epoch,backend_site;
    audio_result result,parent_read;
    uint8_t seen,ready,closing,working,receiving,transmitting,owner_active;
} ws63_channel_first_failure;
_Static_assert(sizeof(ws63_channel_first_failure)<=56,"bounded first channel failure");
typedef struct ws63_service_channel {
    audio_as_owner *owner;
    /* Manager identity retained to parent retirement; pending blocks OPEN.
     * Rebind cannot erase the identity, even after APPLIED. Unbind remains
     * allowed so failure cleanup can destroy the actual parent. */
    void *parent_update_owner;
    uint8_t parent_update_pending;
    ws63_native_channel native;
    audio_periodic_rx rx;
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    ws63_service_timing timing;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    /* Parent-owner lifetime, across safe RX epoch resets; raw first4 failures,
     * all subsequent failure counts. No payload/native references. */
    ws63_r1_failure_trace r1_failures;
#endif
#ifdef WS63_AUDIO_PCM_RX_ENTRY
    /* Parent-lifetime execution counts, not SDUs or successful reception. */
    struct { uint32_t checks,runs,gated,errors,saturated; } rx_entry;
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
    ws63_rx_checkpoint rx_after_llcp;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    struct { uint32_t due,advanced,late; } reserved_rx;
    /* One decision per live checkpoint. Arm zero is before PUBLIC, one
     * follows PUBLIC, two follows the single source/flush pair. */
    struct ws63_ingress_pass {
        ws63_rx_checkpoint count;
        uint32_t empty,held,play,invalid,late,play_due,no_target,adjacent;
    } ingress[2][3];
    /* One conditional RX ordering point. No Controller or payload borrow,
     * no producer authority and no changes to the START TX reservation. */
    struct ws63_rx_order_point {
        uint64_t group,origin,due_us,observed_us;
        uint32_t parent,stream,epoch,native_epoch,instant,period_us;
    } rx_order;
    uint32_t early_play[2];
    struct ws63_play_counts { uint32_t checked,consumed,open; } auth_play[2],tail_play[2];
    struct { uint32_t due,delivered,late; } after_public[2];
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    uint8_t rx_cover_pending; /* the next target must be read from the assembler */
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
    struct { uint32_t checks,runs,gated,errors,saturated; } pre_tx_ingress;
#endif
#endif
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
    ws63_due_guard_trace due_guard; /* parent-owner lifetime, not stream reset */
#endif
    /* Retired assembler epochs only; no payload/reference ownership. */
    ws63_service_rx_totals rx_totals;
#ifdef WS63_RX_FIFO_WAIT
    ws63_rx_fifo_wait fifo_wait[2];
    uint32_t fifo_overflow;
#endif
    ws63_rx_identity_observation rx_identity;
    ws63_radio_planner radio_planner;
    ws63_radio_review_input radio_input;
    audio_business_contract radio_business;
    uint8_t rx_epoch_active;
    audio_callbacks callbacks;
    /* Optional formal core owner, borrowed until media rebind/unbind after
     * quiescence. Diagnostic callbacks may remain unguarded for comparison. */
    audio_context *media_context;
    uint8_t local_receive_closed;
    struct {
        uint64_t before_us,after_us;
        uint32_t closures,cancelled,generation,state,clock_valid;
        uint64_t stop_before_us,stop_after_us;
        uint32_t stop_token,stop_clock_valid;
        /* Exclusive cancellation-time relations, not dispatch outcomes:
         * kind0 before target,1 in [target,deadline),2 deadline before STOP,
         * 3 unknown/crossing bracket. late_ready is a subset of kind2. */
        uint32_t before_target,in_window,after_deadline,unknown,late_ready;
        ws63_stop_cancel_sample sample[4];
        uint8_t samples;
    } receive_admission;
    audio_as_channel_request work;
    audio_iob_wire wire;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    uint32_t vendor_open_epoch;
#endif
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    ws63_service_update update;
#endif
#ifdef WS63_AUDIO_IOB_PARAMETERS
    audio_iob_labels parameters;
    ws63_iob_parent parameter_parent;
    ws63_native_iob_start_plan parameter_plan;
    audio_iob_wire parameter_trial;
    uint32_t parameter_requested_epoch,parameter_completed_epoch;
    ws63_parameter_result parameter_result; /* one locally requested receipt */
    uint8_t parameter_records,parameter_reports,parameter_origin,parameter_result_pending;
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    ws63_parameter_trace parameter_trace;
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
    ws63_parameter_timing parameter_timing;
#endif
#endif
    /* Owner-task snapshot immediately before native close resets its counters.
     * Valid only after close succeeds; not a second resource owner. */
    ws63_native_tx_stats tx_final;
    ws63_service_tx tx_sdus; /* accepted SDU -> actual native retirement map */
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
    /* The installed OPEN owns this geometry across STOP/START. */
    audio_iob_periodic_geometry tx_body;
    uint32_t tx_body_epoch;
#endif
    uint8_t tx_final_valid;
    ws63_native_tx_drain tx_drain;
    uint8_t tx_drain_held;
    ws63_native_rx_drain rx_drain;
    uint32_t rx_drains_started,rx_drains_ended,rx_drain_epoch,rx_stop_completed_epoch;
    uint8_t rx_drain_held;
    /* First four collected completions of the latest successful source START.
     * Metadata only, owned by this serialized task; no payload/IRQ references.
     * Keep outside tx_stats to avoid multiplying copies in pool snapshots. */
    ws63_native_tx_result tx_startup[4];
    uint8_t tx_startup_count;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    ws63_queue_slack queue_slack[2];
    uint32_t queue_slack_overflow;
#endif
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
    ws63_tx_retire_trace tx_retire;
#endif
    long task;
    uint64_t deadline_us;
    /* First OPEN only, Host-owned metadata. No native/payload references.
     * Bitmask1 queued,2 proposal(G),4 ACK(G)/RX(T),8 constructed,16 ready. */
    struct {
        uint64_t queued,proposed,accepted,constructed,ready;
        uint32_t epoch,seen,reference_tick,instant;
    } open_timing;
    ws63_open_admission_trace open_admission;
    ws63_channel_first_failure first_failure;
    uint32_t backend_fault_site;
    uint32_t generation,logical_id,prestart_rx,rx_epoch,stream_generation,stale_media_rx,invalid_media_rx;
    /* Host-owned ingress accounting; no payload storage or ISR mutation. */
    uint32_t rx_seen,rx_foreign,rx_stopped,rx_faulted,rx_pushed,rx_push_failed;
    uint32_t radio_losses,radio_recovered,rx_sync_dropped,rx_resyncs;
    uint8_t radio_lost;
    uint32_t rx_started_generation,tx_started_generation; /* Committed START per direction. */
    uint16_t acb;
    uint8_t role,bound,io_registered,busy,working,sent,received,acked;
    uint8_t tx_open,ready,closing,needs_parent_close;
    uint8_t reject_pending,reject_sent,reject_acked;
    ws63_llcp_tx_token open_control;
    uint8_t open_control_held;
    uint8_t media_enabled,receiving,transmitting;
    audio_result fault;
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
    ws63_due_priority_stats due_priority;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    /* Same serialized Host owner, no independent resource/payload ownership.
     * Separate from external due passes so old counter joins stay meaningful. */
    struct { ws63_due_priority_stats counts;uint64_t max_us; } channel_due[2];
#endif
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
    ws63_body_task_service_stats body_task_service;
#endif
} ws63_service_channel;
audio_result ws63_service_channel_bind(ws63_service_channel *,audio_as_owner *,uint16_t acb,
    uint8_t role,uint32_t logical_id,const audio_callbacks *);
audio_result ws63_service_channel_event(ws63_service_channel *,uint32_t,ws63_llcp_event,
    uint16_t,const audio_iob_wire *,audio_result);
audio_result ws63_service_channel_poll(ws63_service_channel *);
#ifdef WS63_AUDIO_PCM_RX_ENTRY
/* Owning Host task only, before bulk control work. At most one native queue
 * record; the existing callback repeats parent/security/radio/epoch/STOP checks
 * and only admits to the timed assembler. No timer/target/queue-size change.
 * Normal channel/control/public polling MUST follow in the same Host pass. */
audio_result ws63_service_channel_poll_rx_entry(ws63_service_channel *);
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
audio_result ws63_service_channel_poll_rx_after_llcp(ws63_service_channel *);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifdef WS63_TURN_RX_GAP
int ws63_service_channel_reserve_gap(ws63_service_channel *,uint32_t,uint64_t,
    ws63_turn_edge *,const ws63_turn_callback *);
#endif
audio_result ws63_service_channel_rx_checkpoint(ws63_service_channel *,uint32_t parent,unsigned edge);
audio_result ws63_service_channel_before_public(ws63_service_channel *,uint32_t parent);
audio_result ws63_service_channel_after_public(ws63_service_channel *,uint32_t parent);
audio_result ws63_service_channel_play_due(ws63_service_channel *,uint32_t parent,uint32_t stream,unsigned after_auth);
/* Normal Host tail only. Does not pop the observed native head or arm a timer. */
audio_result ws63_service_channel_play_before_rearm(ws63_service_channel *,uint32_t parent,uint32_t stream);
#endif
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
audio_result ws63_service_channel_poll_rx_pre_tx(ws63_service_channel *,uint32_t generation);
#endif
#endif
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
/* Held timed RX only, serialized owner. Uses the SAME native lifecycle with
 * zero new-RX drain, then validates terminal/security/sync and normal periodic
 * delivery. No TX completion, source generation or cold reporting. The regular
 * poll MUST follow in the same owning callback; pending lifecycle work wins. */
audio_result ws63_service_channel_poll_due(ws63_service_channel *,uint32_t generation);
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
/* Entry0 or post-TX1 in the SAME Host owner: at most1 native RX, already-due
 * timed delivery, existing public RX callbacks. No wait/retry/new queue.
 * Full control/TX/sink/lifecycle polling still follows in the same turn. */
/* 0 entry / 1 post TX; opt-in 2 after LLCP / 3 after auth are held-SDU only. */
audio_result ws63_service_channel_body_task_service(ws63_service_channel *,unsigned boundary);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
/* One held-RX pass before the existing absolute Host rearm. No new ingress. */
audio_result ws63_service_channel_body_held_rx(ws63_service_channel *,uint32_t generation);
#endif
#endif
audio_result ws63_service_channel_unbind(ws63_service_channel *);
audio_result ws63_service_channel_abort(ws63_service_channel *,audio_result);
#ifdef WS63_AUDIO_IOB_PARAMETERS
/* Serialized Host-only G requester; canonical actual counts, current ISO epoch.
 * OK accepts one asynchronous label definition. No send/install occurs here.
 * Each accepted procedure owns a fresh absolute 2s deadline; retries never
 * extend it. Normal channel_poll drives it alongside PCM. Take its one receipt
 * before another local request; passive T requests do not need a result reader.
 * STOP/RELEASE cancels; published control remains owned until native quiet and
 * can require parent teardown. Same immutable tag policy as audio_iob_labels. */
audio_result ws63_service_channel_parameters_request(ws63_service_channel *,uint32_t generation,
    uint32_t epoch,const audio_iob_wire *,uint32_t *sequence);
audio_result ws63_service_channel_parameters_take(ws63_service_channel *,uint32_t generation,
    uint32_t sequence,ws63_parameter_result *);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
/* Task-only after control/media references retire; never clears ownership. */
audio_result ws63_service_channel_parameter_trace_report(ws63_service_channel *);
#endif
#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
/* Task-only value report after media/control references retire; still usable
 * after safe unbind. Does not erase results or change protocol ownership. */
audio_result ws63_service_channel_parameter_timing_report(ws63_service_channel *);
#endif
#endif
/* Private backend bridge, not a second public audio API. Install only with no
 * active media/work. Stream generation is supplied by the public audio engine;
 * change it after full STOP before restarting. Callback PCM is borrowed only
 * until return, completion comes from actual native return, never submit OK. */
audio_result ws63_service_channel_media(ws63_service_channel *,uint32_t,const audio_callbacks *);
/* Formal backend binding. STOPPING closes only local copied RX admission;
 * it does not finish protocol STOP, pause native TX, return credit or change
 * the owner's streaming bits. Context lifetime must cover all callbacks. */
audio_result ws63_service_channel_media_context(ws63_service_channel *,uint32_t,const audio_callbacks *,audio_context *);
/* Certifies that the caller validated the actual peer sink START response. */
audio_result ws63_service_channel_source_start(ws63_service_channel *,uint32_t);
/* Host-only retirement collection, at most WS63_TX_CREDITS results. Does not
 * program/stop resources. Invokes the registered task sent bridge; platform
 * delivers public callbacks through its normal poll. Count reports actual native takes, including before an
 * error. No INFLIGHT node or public credit is synthesized. */
audio_result ws63_service_channel_collect_tx(ws63_service_channel *,uint32_t,uint16_t *);
audio_result ws63_service_channel_submit(ws63_service_channel *,uint32_t,uint32_t,
    const uint8_t *,uint16_t,uint64_t);
audio_result ws63_service_channel_submit_origin(ws63_service_channel *,uint32_t,uint32_t,
    const uint8_t *,uint16_t,uint64_t generated_us,uint64_t deadline_us);
audio_result ws63_service_channel_next_delivery(ws63_service_channel *,uint32_t,uint64_t *);
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
audio_result ws63_service_channel_retained(ws63_service_channel *,uint32_t,int,
    ws63_retained_stream_observation *);
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
/* Owner task, after completed STOP and before next media bind/START. Same
 * stream only; output unchanged on failure. No retirement/resume side effect. */
audio_result ws63_service_channel_stopped(ws63_service_channel *,uint32_t,ws63_stopped_stream_observation *);
#endif
#endif
