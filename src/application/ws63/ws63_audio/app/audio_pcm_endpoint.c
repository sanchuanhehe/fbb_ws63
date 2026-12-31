#ifdef WS63_AUDIO_PCM_GPIO_TRACE
#include "ws63_pcm_gpio.h"
#endif
#include "audio_pcm_endpoint.h"
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#include "audio_pcm_source.h"
#endif
#include "audio_zero_trace.h"
#include "audio_distribution_report.h"
#include "audio_pcm_pattern.h"
#include "audio_ws63_profile.h"
#include "audio_service_session.h"
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
#include "ws63_control_journal.h"
#endif
#include "ws63_platform.h"
#include "ws63_host_stack.h"
#include "ws63_native_deadline.h"
#include "ws63_native_tx.h"
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#include "ws63_service_timing.h"
#endif
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
#include "ws63_fault_live.h"
#if !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !WS63_AUDIO_PCM_RESTART || defined(WS63_AUDIO_PCM_COLD_CONTROL)
/* WS63_AUDIO_PCM_RESTART is supplied by the build, before the fallback below. */
#error Live fault metadata requires retained periodic BODY/non-cold restart
#endif
#endif
#include "ws63_pcm_source.h"
#if defined(WS63_AUDIO_PCM_SOURCE_JOBS) || defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_CONTROL_DUE)
#include "ws63_native_work.h"
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_TIMER) && defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE) && defined(WS63_AUDIO_PCM_POST_FLUSH_REARM)
#define WS63_PCM_HELD_REARM 1
#endif
#include "soc_osal.h"
#include "ws63_retired_output.h"
#include "tcxo.h"
#include <string.h>
#ifdef WS63_AUDIO_PCM_STOP_TEST
#include "audio_control.h"
#endif

#ifndef WS63_AUDIO_PCM_RESTART
#define WS63_AUDIO_PCM_RESTART 0
#endif
#ifndef WS63_AUDIO_PCM_RECONFIGURE
#define WS63_AUDIO_PCM_RECONFIGURE 0
#endif
#ifndef WS63_AUDIO_PCM_STOP_CANCEL
#define WS63_AUDIO_PCM_STOP_CANCEL 0
#endif
#if defined(WS63_AUDIO_PCM_NORMAL_STOP) && (WS63_AUDIO_PCM_STOP_CANCEL || !defined(WS63_AUDIO_PCM_BODY_RESTART))
#error Normal STOP requires retained BODY and excludes CANCEL
#endif
#if WS63_AUDIO_PCM_STOP_CANCEL && (!WS63_AUDIO_PCM_RESTART || WS63_AUDIO_PCM_RECONFIGURE)
#error "Explicit local CANCEL exercise requires normal STOP/START reuse"
#endif
#if WS63_AUDIO_PCM_RESTART && WS63_AUDIO_PCM_RECONFIGURE
#error "Select STOP/START or normal reconfiguration, not both"
#endif
#ifdef WS63_AUDIO_QUERY_RESTART
#if !defined(WS63_AUDIO_QUERY_MEDIA) || !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_VENDOR_BMIC_INPUT) || \
    !defined(WS63_AUDIO_VENDOR_RX_GUARD) || WS63_AUDIO_PCM_RESTART || WS63_AUDIO_PCM_RECONFIGURE || \
    WS63_AUDIO_PCM_STOP_CANCEL || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || defined(WS63_AUDIO_PCM_COLD_CONTROL)
#error Query restart requires the isolated secure two-window follower
#endif
/* Share the existing public two-cycle owner, not the generic 1s build profile. */
#define WS63_AUDIO_PCM_MULTI_CYCLES 1
#else
#define WS63_AUDIO_PCM_MULTI_CYCLES (WS63_AUDIO_PCM_RESTART || WS63_AUDIO_PCM_RECONFIGURE)
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
#if !WS63_AUDIO_PCM_RESTART || !defined(WS63_AUDIO_PCM_SECURE) || (defined(WS63_AUDIO_PCM_SERVICE_TIMING) && !defined(WS63_AUDIO_PCM_BODY_RESTART))
#error Retained restart is the isolated secure baseline two-stream entry
#endif
#endif
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
#if !WS63_AUDIO_PCM_RECONFIGURE
#error "Period switch requires normal reconfiguration"
#endif
#define PCM_CYCLE_LIMIT 3u
#else
#define PCM_CYCLE_LIMIT 2u
#endif
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
#if !WS63_AUDIO_PCM_RESTART || WS63_AUDIO_PCM_STOP_CANCEL
#error "Slow STOP consumer requires isolated normal DRAIN/START reuse"
#endif
#if WS63_AUDIO_PCM_STOP_SLOW_NODE<1 || WS63_AUDIO_PCM_STOP_SLOW_NODE>2 || WS63_AUDIO_PCM_STOP_SLOW_US<=100000 || WS63_AUDIO_PCM_STOP_SLOW_US>500000 || WS63_AUDIO_PCM_STOP_SLOW_US%1000
#error "Slow STOP consumer requires node1/2 and101..500 whole milliseconds"
#endif
#endif
#ifndef WS63_AUDIO_PCM_DURATION_MS
#if WS63_AUDIO_PCM_MULTI_CYCLES && !defined(WS63_AUDIO_QUERY_RESTART)
#define WS63_AUDIO_PCM_DURATION_MS 1000
#else
#define WS63_AUDIO_PCM_DURATION_MS 3000
#endif
#endif
#if WS63_AUDIO_PCM_DURATION_MS < 1000 || WS63_AUDIO_PCM_DURATION_MS > 86400000 || WS63_AUDIO_PCM_DURATION_MS % 10
#error "PCM duration must be 1000..86400000ms in whole 10ms intervals"
#endif
#if defined(WS63_AUDIO_PCM_PERIOD_SWITCH) && WS63_AUDIO_PCM_DURATION_MS % 20
#error "Period switch requires a duration divisible by20ms"
#endif
#if defined(WS63_AUDIO_QUERY_RESTART) && WS63_AUDIO_PCM_DURATION_MS != 3000
#error Query restart keeps 300 frames per window
#endif
#define SOURCE_DURATION_US ((uint64_t)WS63_AUDIO_PCM_DURATION_MS*1000u)
#define STRING_VALUE_(x) #x
#define STRING_VALUE(x) STRING_VALUE_(x)
static const char duration_marker[]="pcm_duration_ms=" STRING_VALUE(WS63_AUDIO_PCM_DURATION_MS);
static const char source_policy_marker[]=WS63_PCM_SOURCE_POLICY;
#ifdef WS63_AUDIO_PCM_SECURE
#define PCM_SECURITY_LABEL "required-experimental"
#else
#define PCM_SECURITY_LABEL "plaintext"
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
static const char playout_policy_marker[]="pcm_playout_policy=receive-budget-timeline-v1";
#elif defined(WS63_AUDIO_PCM_PLAYOUT_TRACKING)
static const char playout_policy_marker[]="pcm_playout_policy=bounded-local-phase-v1";
#else
static const char playout_policy_marker[]="pcm_playout_policy=fixed";
#endif
const char ws63_audio_pcm_session_id[]="ws63-audio-pcm-session-1";
enum phase { DISCOVER,CONFIGURE,ENABLE,START,STREAM,WAIT_STOP,RELEASE,WAIT_RELEASE,DONE,PARKED,FOLLOW_DISCOVER,FOLLOW_CONFIG };
enum bad_pcm_reason { BAD_IDENTITY=1,BAD_STATUS,BAD_LENGTH,BAD_PATTERN,BAD_HISTORY,BAD_CONSUME,BAD_ZERO };
typedef struct {
    uint64_t captured;
    uint32_t generation,crc;
    uint16_t id,sequence,length,copied;
    uint8_t reason,status,edge;
    uint8_t first[16],last[16];
} bad_pcm_sample;
typedef struct {
    uint64_t captured;
    uint32_t generation,frame,crc;
    uint16_t sequence,length;
    uint8_t quality;
} pcm_callback_sample;
typedef struct {
    uint64_t generated,attempted,observed,producer,due;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    uint64_t planned_us;
#endif
    uint32_t generation,index,period;
    audio_result result,reference_result;
    uint32_t used,credits;
} source_reject_sample;
#if defined(WS63_AUDIO_PCM_CONTROL_DUE) && (!defined(WS63_AUDIO_PCM_DUE_PRIORITY) || !WS63_AUDIO_PCM_DUE_ENTRY)
#error Control due checkpoints require the guarded entry-style held-RX pass
#endif
#ifdef WS63_AUDIO_PCM_DUE_SERVICE
typedef struct {
    uint32_t checks,runs,busy,errors;
    uint64_t maximum_us;
} pcm_due_stats;
#endif
typedef struct {
    uint64_t first_us,last_us,stop_observed_us;
    uint32_t generation,generated,first_index,last_index,clock_errors,stop_kind;
} pcm_source_run;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
/* Metadata for observed defer decisions for ONE pending source ordinal. The
 * first/last extent is not continuous blocking time or a CPU-time estimate. */
typedef struct {
    uint64_t origin,first_us,last_us,first_host_due,last_host_due;
    uint32_t generation,next,queries,first_reasons,last_reasons;
} pcm_source_wait;
typedef struct {
    uint32_t checks,pre_origin,closed,not_due,due,unclassified,allowed,deferred,other;
    uint32_t dirty_only,host_only,both,episodes,attempted,skipped,cancelled,invalid,saturated;
    pcm_source_wait wait;
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
    uint32_t internal_allowed;
#endif
} pcm_source_due_trace;
#endif
typedef struct {
    uint64_t elapsed,gap;
    uint32_t index,missed;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    uint64_t origin,observed;
    uint32_t generation,period,next;
    pcm_source_wait wait;
#endif
} pcm_source_skip;
/* Latest query only, with a lifetime-of-this-START count. Earlier queries are
 * explicitly not a complete trace. No PCM, native pointers, ISR work or print. */
typedef struct {
    uint64_t first_before_us,before_us,after_us,producer_us,origin_us,wake_us,deadline_us;
    uint32_t generation,period_us,attempts,busy,missed_origin,saturated;
    audio_result query_result,decision,arm_result;
    uint8_t queried;
} pcm_source_alignment;
typedef struct {
    uint64_t observed_us;
    uint32_t generation,phase,line;
    audio_result result;
} pcm_first_failure;
typedef struct {
    audio_stop_failure core;
    audio_result core_result;
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    /* Completion-time projection of existing task/timer witnesses, not a new
     * scheduler trace. same_post is derived by the independent observer. */
    uint64_t captured_us,host_enter_us,enqueue_begin_us,enqueue_end_us,previous_exit_us;
    uint64_t stage_begin_us,wait_begin_us,wait_return_us;
    uint32_t post,previous_post,running,stage,stage_post,wait_sequence;
    audio_result host_result,timer_result;
    uint64_t timer_due_us,timer_armed_us,fire_due_us,fire_us;
    uint32_t timer_generation,timer_token,timer_active,timer_armed,timer_fault,fire_generation,fire_token;
#endif
} pcm_stop_failure;
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
typedef struct {
    audio_stop_trace trace;
    audio_stop_trace_row rows[AUDIO_RX_SLOTS];
    uint64_t entry_us,return_us,due_us;
    uint32_t generation,token;
    uint16_t sequence;
    uint8_t injected;
    audio_result capture_result;
} pcm_stop_trial;
#endif
typedef struct {
    audio_context *context;
    audio_pcm_format format;
    long owner;
    unsigned have_owner,busy,callback_depth;
    uint32_t session,parent_generation,pattern_base_generation;
    uint64_t accepted_base,delivered_base,cancel_before_base,cancel_after_base;
    audio_stream_handle tx,rx;
#ifdef WS63_TURN_RX_GAP
    ws63_turn_callback last_valid;
#endif
    unsigned node,phase,pending,report_captured,report_emitted,last_request;
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
    audio_result journal_result;
#endif
    unsigned stop_requested,stop_submitted;
    audio_stop_status stop_status;
    pcm_stop_failure stop_failure;
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
    pcm_stop_trial stop_trial;
#endif
    uint64_t stop_due,stop_finished;
#if WS63_AUDIO_PCM_RECONFIGURE
    uint64_t reconfigure_due;
#endif
    audio_result fault;
    uint64_t origin,last_stack;
    pcm_source_run source_run;
    pcm_source_alignment alignment;
    pcm_first_failure first_failure;
    audio_core_fault_observation core_fault;
    audio_result core_fault_result;
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
    ws63_fault_live live_fault;
#endif
    uint64_t source_alignment_deadline,source_producer_us;
    unsigned source_alignment_pending,source_origin_wait;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    uint32_t source_lease;
    audio_pcm_source_status source_status;
    audio_result source_status_result;
#endif
    uint32_t next,submitted,skipped,rejected,received,bad,duplicates,sent,tx_error,consumed,zero,irq;
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    /* Content-valid formal PCM callbacks, using the existing clock read inside
     * received_inner. Owned by this endpoint, copied with retired reports. Not
     * the core pre-call time or an RF timestamp; bad PCM remains in bad_samples. */
    audio_delivery_distribution callback_deviation;
#endif
#ifdef WS63_AUDIO_PCM_DUE_SERVICE
    pcm_due_stats due;
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    pcm_due_stats control_due[2];
#endif
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
    pcm_due_stats before_due;
#endif
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
    pcm_due_stats after_due;
    uint64_t after_maximum_us;
    uint32_t after_calls,after_rearms,after_cancels,after_alignment_waits;
#endif
#endif
    /* One RX and one consume sample, frozen in the existing report. No borrowed buffers or live output. */
    uint32_t bad_rx,bad_consume;
    bad_pcm_sample bad_samples[2];
    uint32_t reject_credit,reject_full,reject_state,reject_busy,reject_expired;
    uint32_t credit_polls,credit_checks,credit_collected,credit_restored,credit_errors;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    struct { uint32_t checks,collected,restored,errors; } host_source_credit;
#endif
    /* Absolute source schedule and observed completions are independent. No retry or PCM wire header. */
    uint64_t last_poll,poll_gap_max,phase_sum,phase_max;
    uint32_t source_polls,source_attempts,skip_events,skip_records;
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
    struct { uint32_t checks,runs,gated,query_errors,poll_errors,saturated; } priority;
#endif
#ifdef WS63_AUDIO_PCM_POST_FLUSH_REARM
    struct {
        uint32_t checks,gated,accepted,errors,saturated;
#ifdef WS63_PCM_HELD_REARM
        uint32_t held_runs;
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
        uint32_t earlier,other,snapshot_errors,records,omitted;
        struct { uint64_t before_due,after_due,source_due;uint32_t generation,before_token,after_token,next; } rows[4];
#endif
    } post_flush;
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    struct { uint32_t deferred,settled,cancelled,invalid,saturated;uint8_t before_flush,pending; } arm_defer;
#endif
#endif
    uint32_t source_sample_count;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    /* Host job and frozen report metadata, not native acceptance. */
    ws63_source_job_sample relay_job;
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
    uint64_t relay_enter_us,relay_host_due_us;
#endif
    uint32_t relay_running,relay_pending,relay_produced,relay_deferred,relay_saturated;
    pcm_source_due_trace source_due;
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
    struct {
        uint32_t checks,preferred,gated,receive_urgent,sink_urgent,unknown,clock_invalid,saturated,used;
        struct { uint64_t now,receive,sink;uint32_t generation,ticket; } sample[4];
    } tx_order;
#endif
#endif
    uint32_t source_reject_count;
    source_reject_sample source_rejects[8];
    struct { uint64_t generated,before,accepted,scheduled,deadline;uint32_t ticket,index; } source_samples[4];
    pcm_source_skip skip[8];
    /* START opens duplex RX immediately, independently of the future local TX origin. */
    uint64_t trace_start,trace_end;
    uint32_t trace_generation,sample_count,sync_count,source_stop_gates;
    pcm_callback_sample samples[4];
    struct { audio_event event;uint64_t captured;uint32_t ordinal; } sync[8];
    /* 64-frame content history uses the compact PCM modulus, independent of SDU sequence and generation. */
    uint64_t seen;
    uint32_t ramp_high;
    uint8_t ramp_valid;
#if defined(WS63_AUDIO_VENDOR_BMIC_INPUT) && defined(WS63_AUDIO_QUERY_MEDIA) && defined(WS63_AUDIO_VENDOR_RX_GUARD) && \
    defined(WS63_AUDIO_PCM_SECURE) && (!WS63_AUDIO_PCM_MULTI_CYCLES || defined(WS63_AUDIO_QUERY_RESTART)) && WS63_AUDIO_PCM_DURATION_MS == 3000
#define PCM_QUERY_RX_MAP 1
    struct pcm_query_rx_map { uint32_t bits[10],outside,duplicates,reordered,changes,first_at;
        uint16_t high_plus_one,base,first_seq,first_frame;
    } query_rx;
#ifdef WS63_AUDIO_QUERY_RESTART
    uint32_t query_rx_base;
#endif
#endif
} pcm_endpoint_state;
static pcm_endpoint_state endpoint;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
/* Submission uses the exclusive work slot. Concurrent prepare can use only
 * the core-owned source, without reading this publication or the endpoint. */
static struct {
    uint64_t host_due_us;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    uint64_t claim_before_us;
    uint32_t credit_index_next;
#endif
    uint32_t parent,generation,lease;
    unsigned running,accounted;
    pcm_source_due_trace due;
} source_relay;
static audio_pcm_source source_owner;
static void source_relay_fault(void)
{
    uint32_t lease=source_relay.lease;
    source_relay.lease=0;
    if(lease && !osal_in_interrupt())(void)audio_pcm_source_stop(&source_owner,lease);
}
#endif
static void source_close_observed(uint32_t kind)
{
    pcm_source_run *s=&endpoint.source_run;
    if(s->stop_kind)return;
    s->stop_observed_us=uapi_tcxo_get_us();s->stop_kind=kind;
    if(s->generated && s->stop_observed_us<s->last_us)++s->clock_errors;
}
/* Preserve the first observed task failure even if later parent/STOP cleanup
 * changes the current fault. The line is meaningful only with this ELF/source.
 * Off-owner/context failures retain their old result but never capture here. */
static void endpoint_fault_set(audio_result result,unsigned line)
{
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(result)source_relay_fault();
#endif
    const int first_on_task=result && !endpoint.first_failure.result && !osal_in_interrupt() &&
       endpoint.have_owner && (endpoint.owner==osal_get_current_tid()
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && !defined(WS63_AUDIO_PCM_SOURCE_OWNER)
       || (endpoint.relay_running && ws63_native_work_producer_owned())
#endif
       );
    if(first_on_task) {
        pcm_first_failure *f=&endpoint.first_failure;
        f->observed_us=uapi_tcxo_get_us();f->generation=endpoint.tx.generation;
        f->phase=endpoint.phase;f->line=line;f->result=result;
        endpoint.core_fault_result=audio_backend_fault_snapshot(endpoint.context,&endpoint.core_fault);
    }
    endpoint.fault=result;
#if defined(WS63_AUDIO_QUERY_MEDIA) && !defined(WS63_AUDIO_PCM_RELAY_SOURCE) && !defined(WS63_AUDIO_PCM_SOURCE_OWNER)
    /* This producer is serialized on the Host task. Once the fault latch
     * closes admission the failed Host turn may skip endpoint_poll entirely.
     * Record that boundary now. No relay accounting, timer action, report,
     * retirement or new submission is allowed from this callback. */
    if(first_on_task && endpoint.phase==STREAM && endpoint.source_run.generation &&
       endpoint.source_run.generation==endpoint.tx.generation)source_close_observed(4);
#endif
}
/* One serialized Host endpoint owns this scratch buffer. poll's busy/callback
 * guards exclude reentry; audio_submit copies before returning. Never retained
 * by native TX, ISR or report snapshots; no per-frame heap or640B stack frame. */
static uint8_t endpoint_pcm[AUDIO_MAX_SDU];
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
/* One metadata note in the SAME exclusive work borrow, not a PCM queue.
 * Producer publishes only its actual source result; the constructing Host
 * commits endpoint counters before any endpoint poll/callback/retirement.
 * Queued-item cancellation retains this note until that Host consumes it.
 * The pending/producing work fence remains mandatory: this does not enable
 * concurrent source execution or permit replacing endpoint configuration. */
static struct {
    audio_pcm_source_record record;
    uint64_t generation_enter_us,submitted_us,producer_exit_us;
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    uint64_t admission_us;
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    unsigned host_claimed;
#endif
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    ws63_source_release release;
#endif
    uint32_t parent,generation,owner,pending;
} source_attempt;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
_Static_assert(sizeof(source_attempt)<=120+sizeof(ws63_source_release),"one bounded source result with release witness");
#else
_Static_assert(sizeof(source_attempt)<=120,"one bounded source result");
#endif
static __attribute__((noinline)) void source_owner_account(void);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
#ifndef WS63_AUDIO_PCM_POST_FLUSH_REARM
#error Prepared source prearm requires the regular post-flush selector
#endif
/* Only the serialized priority pass has a post-flush selector. */
static const uint64_t *source_before_flush;
#endif
/* Shared by serialized Host report/rearm and bounded source-reject sampling,
 * never a callback. No automatic audio_stats copy on the shared Host stack. */
static audio_stats endpoint_stats;
static audio_stop_observation stop_report;
#ifdef WS63_AUDIO_PCM_TX_PRESSURE
/* One explicitly selected single-stream endpoint per boot. Not copied into
 * pcm_endpoint_state/retired report arrays. No rearm/reset API; the owner and
 * generations below prevent a new connection/callback reusing these records. */
static struct {
    audio_context *context;
    long task;
    uint32_t parent,generation,seen,used,overflow,invalid,saturated;
    uint8_t reported;
    struct {
        uint64_t before_us,after_us;
        uint32_t index;
        audio_result core_result,native_result;
        audio_tx_pressure core;
        ws63_native_tx_pressure native;
    } row[4];
} pressure_trace;
_Static_assert(sizeof(pressure_trace)<=2048,"one bounded metadata trace, not a PCM pool");
static __attribute__((noinline)) void pressure_capture(uint32_t index)
{
    if(!endpoint.have_owner || endpoint.owner!=osal_get_current_tid() || osal_in_interrupt() ||
       !endpoint.context || pressure_trace.reported)return;
    if(pressure_trace.seen==UINT32_MAX){pressure_trace.saturated=1;return;}
    ++pressure_trace.seen;
    if(!pressure_trace.context) {
        pressure_trace.context=endpoint.context;pressure_trace.task=endpoint.owner;
        pressure_trace.parent=endpoint.parent_generation;pressure_trace.generation=endpoint.tx.generation;
    }
    if(pressure_trace.context!=endpoint.context || pressure_trace.task!=endpoint.owner ||
       pressure_trace.parent!=endpoint.parent_generation || pressure_trace.generation!=endpoint.tx.generation) {
        if(pressure_trace.invalid!=UINT32_MAX)++pressure_trace.invalid;else pressure_trace.saturated=1;
        return;
    }
    if(pressure_trace.used==4){if(pressure_trace.overflow!=UINT32_MAX)++pressure_trace.overflow;else pressure_trace.saturated=1;return;}
    unsigned at=pressure_trace.used++;pressure_trace.row[at].index=index;
    /* One SW exclusion bracket; Controller descriptor words can still change
     * in hardware. No poll, collect, callback, security mutation or wait. */
    unsigned key=osal_irq_lock();pressure_trace.row[at].before_us=uapi_tcxo_get_us();
    pressure_trace.row[at].core_result=audio_backend_tx_pressure(endpoint.context,endpoint.tx.generation,&pressure_trace.row[at].core);
    pressure_trace.row[at].native_result=audio_service_session_pcm_pressure(endpoint.tx.generation,&pressure_trace.row[at].native);
    pressure_trace.row[at].after_us=uapi_tcxo_get_us();osal_irq_restore(key);
    if(pressure_trace.row[at].core_result!=AUDIO_OK || pressure_trace.row[at].native_result!=AUDIO_OK ||
       !pressure_trace.row[at].before_us || pressure_trace.row[at].after_us<pressure_trace.row[at].before_us) {
        if(pressure_trace.invalid!=UINT32_MAX)++pressure_trace.invalid;else pressure_trace.saturated=1;
    }
}
void audio_pcm_endpoint_pressure_report(uint32_t parent,uint32_t generation)
{
    if(osal_in_interrupt() || !endpoint.have_owner || endpoint.owner!=osal_get_current_tid() ||
       !parent || !generation || pressure_trace.reported)return;
    /* The caller cannot turn an active snapshot into a retired certificate.
     * Recheck both public and native quiescence at this cold outlet. */
    if(endpoint.busy || endpoint.callback_depth || endpoint.phase!=DONE ||
       endpoint.parent_generation!=parent || endpoint.tx.generation!=generation ||
       audio_get_state(endpoint.context)!=AUDIO_DISCONNECTED ||
       audio_service_session_media_quiescent(parent)!=AUDIO_OK ||
       ws63_native_deadline_quiescent()!=AUDIO_OK)return;
    audio_get_stats(endpoint.context,&endpoint_stats);
    if(endpoint_stats.tx_used || endpoint_stats.rx_used || endpoint_stats.credits!=2)return;
    if(pressure_trace.context && (pressure_trace.context!=endpoint.context || pressure_trace.task!=endpoint.owner ||
       pressure_trace.parent!=parent || pressure_trace.generation!=generation))return;
    pressure_trace.reported=1;
    osal_printk("[AUDIOPCM] TX_PRESSURE_SCOPE version=1 parent=%u generation=%u capacity=4 seen=%u used=%u overflow=%u invalid=%u saturated=%u retired=1 irq=0\r\n",
        parent,generation,pressure_trace.seen,pressure_trace.used,pressure_trace.overflow,pressure_trace.invalid,pressure_trace.saturated);
    for(unsigned at=0;at<pressure_trace.used;at++) {
        const audio_tx_pressure *c=&pressure_trace.row[at].core;
        const ws63_native_tx_pressure *n=&pressure_trace.row[at].native;
        osal_printk("[AUDIOPCM] TX_PRESSURE slot=%u index=%u parent=%u generation=%u before_us=%llu after_us=%llu core_result=%d native_result=%d credits=%u used=%u core_q=%u core_i=%u core_done=%u handle=%u native_parent=%u native_generation=%u paused=%u free=%u queued=%u inflight=%u done=%u submitted=%u programmed=%u returned=%u collected=%u irq=0\r\n",
            at,pressure_trace.row[at].index,parent,generation,(unsigned long long)pressure_trace.row[at].before_us,
            (unsigned long long)pressure_trace.row[at].after_us,pressure_trace.row[at].core_result,pressure_trace.row[at].native_result,
            c->credits,c->used,c->queued,c->inflight,c->completed,n->handle,n->generation,n->source_generation,n->paused,
            n->free,n->queued,n->inflight,n->done,n->submitted,n->programmed,n->returned,n->collected);
        for(unsigned i=0;i<2;i++) {
            const audio_tx_pressure_slot *p=&c->slot[i];const ws63_native_tx_pressure_slot *s=&n->slot[i];
            osal_printk("[AUDIOPCM] TX_PRESSURE_CORE slot=%u row=%u state=%u ticket=%u generated_us=%llu submitted_us=%llu deadline_us=%llu irq=0\r\n",
                at,i,p->state,p->ticket,(unsigned long long)p->generated_us,(unsigned long long)p->submitted_us,(unsigned long long)p->deadline_us);
            osal_printk("[AUDIOPCM] TX_PRESSURE_NATIVE slot=%u row=%u state=%u ticket=%u generation=%u bytes=%u index=%u submitted_us=%llu programmed_us=%llu returned_us=%llu deadline_us=%llu wire=%llu pd_valid=%u pd=%u status8=%u status10=%u retired_valid=%u retired_result=%d retired_status_valid=%u retired_status8=%u retired_status10=%u irq=0\r\n",
                at,i,s->state,s->ticket,s->source_generation,s->length,s->index,(unsigned long long)s->submitted_us,
                (unsigned long long)s->programmed_us,(unsigned long long)s->returned_us,(unsigned long long)s->deadline_us,
                (unsigned long long)s->wire_counter,s->descriptor_valid,s->descriptor,s->status8,s->status10,
                s->retirement_valid,s->retirement_result,s->retired_status_valid,s->retired_status8,s->retired_status10);
        }
    }
}
#endif
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
static __attribute__((noinline)) void stop_trial_capture(void)
{
    pcm_stop_trial *q=&endpoint.stop_trial;
    q->capture_result=audio_backend_stop_trace(endpoint.context,endpoint.stop_status.generation,
        endpoint.stop_status.token,0,NULL,&q->trace);
    if(q->capture_result!=AUDIO_OK)return;
    if(q->trace.records>AUDIO_RX_SLOTS){q->capture_result=AUDIO_E_DATA;return;}
    for(unsigned i=0;i<q->trace.records;i++) {
        q->capture_result=audio_backend_stop_trace(endpoint.context,q->trace.generation,q->trace.token,i,&q->rows[i],NULL);
        if(q->capture_result!=AUDIO_OK)return;
    }
}
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
/* Reuse the existing getters only after an actual STOP failure, on the
 * serialized Host task. Keep their large output off the shared task stack. */
static ws63_host_snapshot stop_host_scratch;
static ws63_deadline_snapshot stop_timer_scratch;
#endif
static __attribute__((noinline)) void stop_failure_capture(void)
{
    pcm_stop_failure *s=&endpoint.stop_failure;
    memset(s,0,sizeof(*s));
    s->core_result=audio_backend_stop_failure(endpoint.context,endpoint.stop_status.generation,
        endpoint.stop_status.token,&s->core);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    s->host_result=s->timer_result=AUDIO_E_BUSY;
    if(s->core_result!=AUDIO_OK || !s->core.seen)return;
    s->host_result=ws63_native_work_snapshot(&stop_host_scratch);
    if(s->host_result==AUDIO_OK) {
        const ws63_host_snapshot *h=&stop_host_scratch;
        s->captured_us=h->captured_us;s->host_enter_us=h->host_enter_us;
        s->enqueue_begin_us=h->enqueue_begin_us;s->enqueue_end_us=h->enqueue_end_us;
        s->previous_exit_us=h->previous_exit_us;s->post=h->post;s->previous_post=h->previous_post;s->running=h->running;
#ifdef WS63_AUDIO_PCM_HOST_STAGES
        s->stage_begin_us=h->stage_begin_us;s->stage=h->stage;s->stage_post=h->stage_post;
#endif
#ifdef WS63_AUDIO_PCM_RELAY_BUDGET
        s->wait_begin_us=h->wait_begin_us;s->wait_return_us=h->wait_return_us;s->wait_sequence=h->wait_sequence;
#endif
    }
    s->timer_result=ws63_native_deadline_snapshot(&stop_timer_scratch);
    if(s->timer_result==AUDIO_OK) {
        const ws63_deadline_snapshot *d=&stop_timer_scratch;
        s->timer_due_us=d->due_us;s->timer_armed_us=d->armed_us;s->fire_due_us=d->fire_due_us;s->fire_us=d->fire_us;
        s->timer_generation=d->generation;s->timer_token=d->token;s->timer_active=d->active;
        s->timer_armed=d->armed;s->timer_fault=d->fault;s->fire_generation=d->fire_generation;s->fire_token=d->fire_token;
    }
#endif
}
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
static ws63_submit_drain_stats submit_report;
#endif
static void source_reject_record(uint32_t index,uint64_t generated,uint64_t attempted,audio_result result)
{
#ifdef WS63_AUDIO_PCM_TX_PRESSURE
    if(result==AUDIO_E_NO_CREDIT)pressure_capture(index);
#endif
    /* Observational only: keep the original result, source cadence and timers.
     * At most eight samples per endpoint lifetime, after rejected attempts.
     * Producer is a local preparation callback, NOT an air timestamp. The
     * read-only reference query may fail; that never changes endpoint.fault. */
    if(endpoint.source_reject_count==8)return;
    source_reject_sample *s=&endpoint.source_rejects[endpoint.source_reject_count++];
    memset(s,0,sizeof(*s));s->generation=endpoint.tx.generation;s->index=index;
    s->period=endpoint.format.interval_us;s->result=result;s->attempted=attempted;
    s->generated=generated;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    s->planned_us=endpoint.origin+(uint64_t)index*endpoint.format.interval_us;
#endif
    audio_get_stats(endpoint.context,&endpoint_stats);
    s->used=endpoint_stats.tx_used;s->credits=endpoint_stats.credits;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    /* A relay rejection must not call a Host-only clock/native query. */
    s->reference_result=AUDIO_E_UNSUPPORTED;
#else
    s->reference_result=audio_ws63_host_source_origin(s->generation,&s->due,&s->producer);
#endif
    if(s->reference_result!=AUDIO_OK)s->due=s->producer=0;
    s->observed=uapi_tcxo_get_us();
}
/* Metadata snapshots only; no PCM or native ownership. Initializer never
 * writes these. Serialized Host owner captures, emits and clears the slots. */
#if AUDIO_WS63_FAULT_SOURCE_VERSION && WS63_AUDIO_PCM_MULTI_CYCLES && defined(WS63_AUDIO_PCM_BODY_PERIODIC) && !defined(WS63_AUDIO_PCM_COLD_CONTROL)
#define PCM_FAULT_STREAM_HISTORY 1
typedef struct {
    pcm_source_run source;
    uint64_t request_us,start_us,end_us;
    uint32_t generation,period_us,submitted_total,received_total,consumed_total,zero_total,rejected_total,skipped_total;
    uint16_t bytes;
    uint8_t completed,samples;
    pcm_callback_sample callback[4];
} pcm_fault_stream;
typedef struct {
    uint32_t used,completed,overflow,invalid;
    pcm_fault_stream row[PCM_CYCLE_LIMIT];
} pcm_fault_stream_history;
_Static_assert(sizeof(pcm_fault_stream_history)<=1024,"bounded existing-cycle metadata, never PCM or a new frame pool");
#else
#define PCM_FAULT_STREAM_HISTORY 0
#endif
#if !WS63_AUDIO_PCM_MULTI_CYCLES || !defined(WS63_AUDIO_PCM_COLD_CONTROL)
#define PCM_REPORT_CAPACITY (WS63_AUDIO_PCM_MULTI_CYCLES?1u:2u)
static struct {
    struct {
        pcm_endpoint_state endpoint;
        audio_stats stats;
        ws63_native_deadline_stats deadline;
        uint64_t captured;
        audio_state state;
        unsigned source_emitted;
#if PCM_FAULT_STREAM_HISTORY
        pcm_fault_stream_history streams;
#endif
    } slots[PCM_REPORT_CAPACITY];
    unsigned used,dropped;
} retired_reports;
#endif
#include "pcm_query_rx_map.h"
uint32_t audio_pcm_endpoint_duration_ms(void) { return WS63_AUDIO_PCM_DURATION_MS*(WS63_AUDIO_PCM_MULTI_CYCLES?PCM_CYCLE_LIMIT:1u); }
#if WS63_AUDIO_PCM_MULTI_CYCLES
/* Observation only. Baseline at the accepted START, delta at the completed
 * STOP. No lifetime maxima are relabelled as per-stream bounds. Reuse the
 * existing static audio_stats scratch, never put another full copy on stack. */
#ifdef WS63_AUDIO_QUERY_RESTART
#define PCM_QUERY_TX_FIELDS(X) X(submitted) X(tx_dispatch_samples) X(tx_dispatch_invalid) \
    X(tx_completed) X(tx_failed) X(tx_unconfirmed) X(tx_cancelled) X(tx_expired)
#else
#define PCM_QUERY_TX_FIELDS(X)
#endif
#define PCM_CYCLE_CORE_FIELDS(X) \
    X(rx_accepted) X(rx_delivered) X(rx_cancel_before) X(rx_cancel_after) \
    X(rx_expire_before) X(rx_expire_after) X(consumed) X(zero_filled) X(consumer_skipped) \
    X(consume_return_samples) X(consume_return_invalid) X(consume_return_over_target) \
    X(late_complete_accepted) X(late_complete_dispatched) \
    X(late_complete_sink_selected) X(late_complete_sink_returned) \
    X(late_complete_cancel_before) X(late_complete_cancel_after) \
    X(late_complete_expire_before) X(late_complete_expire_after) PCM_QUERY_TX_FIELDS(X)
typedef struct {
#define PCM_CYCLE_DECLARE(name) uint64_t name;
    PCM_CYCLE_CORE_FIELDS(PCM_CYCLE_DECLARE)
#undef PCM_CYCLE_DECLARE
    uint64_t rejected[AUDIO_DELIVERY_REASON_COUNT];
    uint8_t valid,frozen,begun;
} pcm_cycle_core;
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
typedef struct {
    uint32_t generation,queries,eligible,empty,arm_requests,due_passes,guard_busy,errors;
    uint64_t first_arm_return_us,first_due_us;
} pcm_pending_rx;
#endif
/* Bounded real STOP/START or CONFIGURE cycles, no core reinitialization or device reset.
 * Legacy top-level counters remain cumulative; core/distribution snapshots
 * below have their explicit per-stream scopes. */
static struct {
    uint32_t generation,parent,session,request_generation,sample_count,submitted,received,consumed,tx_error,bad,duplicates,zero,skipped,rejected;
    uint64_t request_us,origin,end,accepted,delivered,cancel_before,cancel_after;
    uint64_t trace_start;
    uint32_t period_us;uint16_t bytes;
    pcm_source_run source_run;
    pcm_source_alignment alignment;
    pcm_cycle_core core; /* explicit per-START/STOP delta, unlike old CYCLE */
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    audio_pcm_source_status source_status;
    audio_result source_status_result;
#endif
#ifdef WS63_AUDIO_SOURCE_DISTRIBUTION
    ws63_source_distribution source_distribution;
    audio_result source_distribution_result;
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    ws63_auth_source_stats auth_source;
    audio_result auth_source_result;
#endif
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
    ws63_source_core_entry source_core;
    audio_result source_core_result;
#endif
    audio_stop_status stop_status;
    pcm_stop_failure stop_failure;
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
    ws63_retained_stream_observation retained[2];
    audio_result retained_result[2];
#endif

#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
    pcm_stop_trial stop_trial;
#endif
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
    pcm_pending_rx pending_rx;
#endif
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    struct { uint64_t entry_us,stack_before_us,stack_after_us,return_us;uint32_t generation; } handler;
#endif
#if defined(WS63_AUDIO_PCM_TIMED_RESTART) || defined(WS63_AUDIO_PCM_BODY_RESTART)
    ws63_stopped_stream_observation native_stop;
    audio_result native_stop_result;
#endif
#ifdef WS63_AUDIO_PCM_TIMED_RESTART
    ws63_start_observation start;
    audio_result start_result;
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    audio_delivery_distribution callback_deviation;
#endif
    uint32_t tx_used,rx_used,credits;
#ifdef WS63_AUDIO_QUERY_RESTART
    struct pcm_query_rx_map query_rx;
    uint32_t sent,bad_rx,bad_consume,valid_consumed,credit_checks,credit_collected,credit_restored,credit_errors;
#endif
    struct { uint64_t captured;uint32_t frame,crc,generation;uint16_t sequence; } samples[4];
} cycles[PCM_CYCLE_LIMIT];
static unsigned completed_cycles;
#if PCM_FAULT_STREAM_HISTORY
/* One serialized Host capture before rearm clears cycles[]. Only copy already
 * collected metadata. Do not sample payloads, poll, callback or change media. */
static __attribute__((noinline)) void fault_stream_capture(pcm_fault_stream_history *out,uint64_t captured)
{
    memset(out,0,sizeof(*out));
    if(completed_cycles>PCM_CYCLE_LIMIT)out->overflow=1;
    unsigned count=completed_cycles<PCM_CYCLE_LIMIT?completed_cycles:PCM_CYCLE_LIMIT;
    if(count<PCM_CYCLE_LIMIT && cycles[count].generation &&
       cycles[count].generation==endpoint.source_run.generation)++count;
    for(unsigned i=0;i<count;i++) {
        pcm_fault_stream *p=&out->row[out->used++];
        p->completed=(uint8_t)(i<completed_cycles);out->completed+=p->completed;
        p->generation=cycles[i].generation;p->period_us=cycles[i].period_us;p->bytes=cycles[i].bytes;
        p->request_us=cycles[i].request_us;p->start_us=cycles[i].trace_start;
        p->end_us=p->completed?cycles[i].end:captured;
        p->source=p->completed?cycles[i].source_run:endpoint.source_run;
#define PCM_FAULT_TOTAL(field,name) p->field=p->completed?cycles[i].name:endpoint.name
        PCM_FAULT_TOTAL(submitted_total,submitted);PCM_FAULT_TOTAL(received_total,received);
        PCM_FAULT_TOTAL(consumed_total,consumed);PCM_FAULT_TOTAL(zero_total,zero);
        PCM_FAULT_TOTAL(rejected_total,rejected);PCM_FAULT_TOTAL(skipped_total,skipped);
#undef PCM_FAULT_TOTAL
        if(cycles[i].sample_count>4)out->overflow=1;
        p->samples=(uint8_t)(cycles[i].sample_count<4?cycles[i].sample_count:4u);
        for(unsigned j=0;j<p->samples;j++) {
            pcm_callback_sample *s=&p->callback[j];
            s->captured=cycles[i].samples[j].captured;s->generation=cycles[i].samples[j].generation;
            s->sequence=cycles[i].samples[j].sequence;s->frame=cycles[i].samples[j].frame;
            s->crc=cycles[i].samples[j].crc;s->length=p->bytes;
            if(s->generation!=p->generation)++out->invalid;
        }
        if(!p->generation || p->source.generation!=p->generation ||
           cycles[i].parent!=endpoint.parent_generation || cycles[i].session!=endpoint.session)++out->invalid;
        if(p->completed && (!cycles[i].core.valid || !cycles[i].core.frozen))++out->invalid;
    }
    /* No successful START is allowed to disappear silently at a fault. A
     * pre-START failure can legitimately have no source or submitted data. */
    if(endpoint.source_run.generation && (!out->used ||
       out->row[out->used-1u].generation!=endpoint.source_run.generation))++out->invalid;
}
static __attribute__((noinline)) void fault_stream_report(const pcm_fault_stream_history *h,const pcm_endpoint_state *e,uint64_t captured,uint64_t emitted)
{
    osal_printk("[AUDIOPCM] FAULT_STREAM_SCOPE version=1 parent=%u session=%u rows=%u completed=%u capacity=%u overflow=%u invalid=%u captured_us=%llu emitted_us=%llu scope=frozen-existing-cycles-before-rearm irq=0\r\n",
        e->parent_generation,e->session,h->used,h->completed,PCM_CYCLE_LIMIT,h->overflow,h->invalid,
        (unsigned long long)captured,(unsigned long long)emitted);
    for(unsigned i=0;i<h->used && i<PCM_CYCLE_LIMIT;i++) {
        const pcm_fault_stream *p=&h->row[i];const pcm_source_run *s=&p->source;
        osal_printk("[AUDIOPCM] FAULT_STREAM_RUN version=1 parent=%u session=%u index=%u generation=%u completed=%u period_us=%u bytes=%u request_us=%llu start_us=%llu end_us=%llu generated=%u first_index=%u last_index=%u first_us=%llu last_us=%llu stop_observed_us=%llu stop_kind=%u clock_errors=%u submitted_total=%u received_total=%u consumed_total=%u zero_total=%u rejected_total=%u skipped_total=%u samples=%u scope=endpoint-cumulative-at-stream-boundary irq=0\r\n",
            e->parent_generation,e->session,i,p->generation,p->completed,p->period_us,p->bytes,
            (unsigned long long)p->request_us,(unsigned long long)p->start_us,(unsigned long long)p->end_us,
            s->generated,s->first_index,s->last_index,(unsigned long long)s->first_us,(unsigned long long)s->last_us,
            (unsigned long long)s->stop_observed_us,s->stop_kind,s->clock_errors,p->submitted_total,p->received_total,
            p->consumed_total,p->zero_total,p->rejected_total,p->skipped_total,p->samples);
        for(unsigned j=0;j<p->samples && j<4;j++) {
            const pcm_callback_sample *samp=&p->callback[j];
            osal_printk("[AUDIOPCM] FAULT_STREAM_CALLBACK version=1 parent=%u session=%u index=%u slot=%u generation=%u seq=%u frame=%u bytes=%u crc=%08x capture_us=%llu irq=0\r\n",
                e->parent_generation,e->session,i,j,samp->generation,samp->sequence,samp->frame,samp->length,
                samp->crc,(unsigned long long)samp->captured);
        }
    }
}
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
static uint32_t retained_overflow;
static uint8_t retained_seen[PCM_CYCLE_LIMIT];
static __attribute__((noinline)) void retained_capture(unsigned point,uint32_t generation)
{
    if(point>1 || completed_cycles>=PCM_CYCLE_LIMIT || (retained_seen[completed_cycles]&(1u<<point))) {
        if(retained_overflow!=UINT32_MAX)++retained_overflow;
        return;
    }
    retained_seen[completed_cycles]|=(uint8_t)(1u<<point);
    cycles[completed_cycles].retained_result[point]=audio_service_session_pcm_retained(generation,(int)point,
        &cycles[completed_cycles].retained[point]);
}
#endif
#ifdef WS63_AUDIO_QUERY_RESTART
/* The one existing Host stats scratch is sufficient. The pair of bounded
 * summaries replaces the spare single-window retirement slot. */
#define cycle_snapshot endpoint_stats
_Static_assert(sizeof(cycles)+sizeof(completed_cycles)<=sizeof(retired_reports.slots[0]),"reuse report budget");
#else
static audio_stats cycle_snapshot;
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
static void receive_budget_cycle_begin(void);
#endif
static void cycle_core_begin(pcm_cycle_core *c)
{
    audio_get_stats(endpoint.context,&cycle_snapshot);
#define PCM_CYCLE_BASE(name) c->name=cycle_snapshot.name;
    PCM_CYCLE_CORE_FIELDS(PCM_CYCLE_BASE)
#undef PCM_CYCLE_BASE
    for(unsigned n=0;n<AUDIO_DELIVERY_REASON_COUNT;n++)c->rejected[n]=cycle_snapshot.rx_delivery_rejected[n];
    c->valid=1;c->frozen=0;c->begun=1;
}
static void cycle_core_end(pcm_cycle_core *c)
{
    /* Counter rollback is unavailable evidence, never unsigned wrap or a
     * successful recovery. The original pool/credit STOP gate stays below. */
#define PCM_CYCLE_DELTA(name) \
    if(cycle_snapshot.name<c->name){c->valid=0;c->name=0;}else c->name=cycle_snapshot.name-c->name;
    PCM_CYCLE_CORE_FIELDS(PCM_CYCLE_DELTA)
#undef PCM_CYCLE_DELTA
    for(unsigned n=0;n<AUDIO_DELIVERY_REASON_COUNT;n++) {
        uint64_t value=cycle_snapshot.rx_delivery_rejected[n];
        if(value<c->rejected[n]){c->valid=0;c->rejected[n]=0;}else c->rejected[n]=value-c->rejected[n];
    }
    c->frozen=(uint8_t)(audio_get_state(endpoint.context)==AUDIO_READY &&
        !cycle_snapshot.tx_used && !cycle_snapshot.rx_used && cycle_snapshot.credits==2);
}
#endif

#ifdef WS63_AUDIO_QUERY_RESTART
/* Endpoint totals remain cumulative. Freeze independent per-generation map,
 * source and application witnesses at STOP or first captured failure. */
static void query_window_seal(unsigned i)
{
    cycles[i].query_rx=endpoint.query_rx;
    cycles[i].source_run=endpoint.source_run;
#define QUERY_SAVE(field) cycles[i].field=endpoint.field
    QUERY_SAVE(submitted);QUERY_SAVE(sent);QUERY_SAVE(tx_error);QUERY_SAVE(rejected);QUERY_SAVE(skipped);
    QUERY_SAVE(received);QUERY_SAVE(consumed);QUERY_SAVE(bad_rx);QUERY_SAVE(bad_consume);QUERY_SAVE(zero);
    QUERY_SAVE(credit_checks);QUERY_SAVE(credit_collected);QUERY_SAVE(credit_restored);QUERY_SAVE(credit_errors);
#undef QUERY_SAVE
    cycles[i].tx_used=endpoint_stats.tx_used;cycles[i].rx_used=endpoint_stats.rx_used;
    cycles[i].credits=endpoint_stats.credits;
}
/* Normalize only the already copied scratch, after true retirement. */
static __attribute__((noinline)) unsigned query_tx_delta(const pcm_cycle_core *prior)
{
    if(!prior)return 1;
    unsigned valid=prior->valid && prior->frozen;
#define QUERY_FINAL_FIELD(field) \
    if(endpoint_stats.field<prior->field){endpoint_stats.field=0;valid=0;}else endpoint_stats.field-=prior->field;
    PCM_QUERY_TX_FIELDS(QUERY_FINAL_FIELD)
#undef QUERY_FINAL_FIELD
    return valid;
}
static __attribute__((noinline)) void query_rx_report(const pcm_endpoint_state *e,unsigned emitted)
{
    if(emitted)return;
    for(unsigned i=0;i<PCM_CYCLE_LIMIT;i++) {
        if(!cycles[i].generation || !cycles[i].end || cycles[i].parent!=e->parent_generation ||
           cycles[i].session!=e->session)continue;
        const pcm_cycle_core *c=&cycles[i].core;
        const pcm_source_run *s=&cycles[i].source_run;
        audio_result fault=i<completed_cycles?AUDIO_OK:e->fault;
#define QUERY_DELTA(field) (cycles[i].field-(i?cycles[i-1u].field:0u))
        osal_printk("[AUDIOPCM] QUERY_WINDOW version=1 parent=%u session=%u index=%u generation=%u complete=%u fault=%d request_us=%llu start_us=%llu origin_us=%llu end_us=%llu generated=%u first_index=%u last_index=%u first_us=%llu last_us=%llu stop_observed_us=%llu stop_kind=%u clock_errors=%u irq=0\r\n",
            e->parent_generation,e->session,i,cycles[i].generation,(unsigned)(i<completed_cycles),fault,
            (unsigned long long)cycles[i].request_us,(unsigned long long)cycles[i].trace_start,
            (unsigned long long)cycles[i].origin,(unsigned long long)cycles[i].end,s->generated,s->first_index,s->last_index,
            (unsigned long long)s->first_us,(unsigned long long)s->last_us,(unsigned long long)s->stop_observed_us,
            s->stop_kind,s->clock_errors);
        osal_printk("[AUDIOPCM] QUERY_WINDOW_TX version=1 parent=%u session=%u index=%u generation=%u submitted=%u sent=%u errors=%u rejected=%u skipped=%u completed=%llu unconfirmed=%llu failed=%llu cancelled=%llu expired=%llu checks=%u collected=%u restored=%u credit_errors=%u tx_used=%u credits=%u irq=0\r\n",
            e->parent_generation,e->session,i,cycles[i].generation,QUERY_DELTA(submitted),QUERY_DELTA(sent),
            QUERY_DELTA(tx_error),QUERY_DELTA(rejected),QUERY_DELTA(skipped),(unsigned long long)c->tx_completed,
            (unsigned long long)c->tx_unconfirmed,(unsigned long long)c->tx_failed,(unsigned long long)c->tx_cancelled,
            (unsigned long long)c->tx_expired,cycles[i].credit_checks,cycles[i].credit_collected,
            cycles[i].credit_restored,cycles[i].credit_errors,cycles[i].tx_used,cycles[i].credits);
        osal_printk("[AUDIOPCM] QUERY_WINDOW_RX version=1 parent=%u session=%u index=%u generation=%u accepted=%llu delivered=%llu received=%u bad_rx=%u consumed=%u valid_consumed=%u bad_consume=%u zero=%u cancel_before=%llu cancel_after=%llu expire_before=%llu expire_after=%llu rx_used=%u valid=%u frozen=%u irq=0\r\n",
            e->parent_generation,e->session,i,cycles[i].generation,(unsigned long long)c->rx_accepted,
            (unsigned long long)c->rx_delivered,QUERY_DELTA(received),QUERY_DELTA(bad_rx),QUERY_DELTA(consumed),cycles[i].valid_consumed,
            QUERY_DELTA(bad_consume),QUERY_DELTA(zero),(unsigned long long)c->rx_cancel_before,
            (unsigned long long)c->rx_cancel_after,(unsigned long long)c->rx_expire_before,
            (unsigned long long)c->rx_expire_after,cycles[i].rx_used,c->valid,c->frozen);
        query_rx_line(e,&cycles[i].query_rx,cycles[i].generation,fault,QUERY_DELTA(received));
#undef QUERY_DELTA
    }
}
#endif

/* Distinct residues modulo32 distinguish peer PCM from our own ramp even
 * after sample-counter wrap; whole-frame offsets alone would alias. */
static uint32_t offset(unsigned node)
{
    uint32_t base=node==1?0x1001u:0x8002u;
#if WS63_AUDIO_PCM_MULTI_CYCLES
    /* Distinguish immediately preceding PCM generation by residue modulo32.
     * Not a globally unique session tag; native generation/epoch guards remain. */
    if(endpoint.tx.generation && endpoint.pattern_base_generation)
        base+=(endpoint.tx.generation-endpoint.pattern_base_generation)*4u;
#endif
    return base;
}
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
static audio_result source_owner_admit(void *unused)
{
    (void)unused;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(source_relay.claim_before_us) {
        uint64_t now=uapi_tcxo_get_us();
        return now && now<source_relay.claim_before_us && source_relay.lease &&
            ws63_native_work_host_source_allowed(source_relay.parent,source_relay.generation,NULL)?AUDIO_OK:AUDIO_E_BUSY;
    }
#endif
    return ws63_native_work_producer_owned() && source_relay.lease?AUDIO_OK:AUDIO_E_CANCELLED;
}
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
static inline void source_host_due(uint64_t due)
{
    /* A defer-only hint. Native RX/Host never acquire authority from it. */
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_relay.host_due_us=due;
#else
    endpoint.relay_host_due_us=due;
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
static __attribute__((noinline)) audio_result pending_start_receive(uint32_t *generation,uint64_t *due)
{
    if(endpoint.phase!=START || !endpoint.pending || endpoint.fault || endpoint.stop_requested ||
       completed_cycles>=PCM_CYCLE_LIMIT)return AUDIO_E_BUSY;
    pcm_pending_rx *s=&cycles[completed_cycles].pending_rx;
    if(s->queries==UINT32_MAX || s->eligible==UINT32_MAX || s->empty==UINT32_MAX)return AUDIO_E_RESOURCE;
    ++s->queries;audio_result r=audio_ws63_host_pending_start_receive(generation,due);
    if(r==AUDIO_OK) {
        if(*generation!=s->generation)return AUDIO_E_STALE;
        ++s->eligible;
    } else if(r==AUDIO_E_BUSY)++s->empty;
    return r;
}
static __attribute__((noinline)) audio_result arm_pending_start_receive(void)
{
    uint32_t generation=0;uint64_t due=0;
    audio_result r=pending_start_receive(&generation,&due);
    if(r==AUDIO_E_BUSY)return ws63_native_deadline_cancel();
    if(r!=AUDIO_OK)return r;
    pcm_pending_rx *s=&cycles[completed_cycles].pending_rx;
    if(s->arm_requests==UINT32_MAX)return AUDIO_E_RESOURCE;
    r=ws63_native_deadline_ensure(generation);
    if(r==AUDIO_OK)r=ws63_native_deadline_at(generation,due);
    if(r==AUDIO_OK) {
        ++s->arm_requests;
        if(!s->first_arm_return_us){s->first_arm_return_us=uapi_tcxo_get_us();s->first_due_us=due;}
    } else ++s->errors;
    return r;
}
#endif
static audio_result arm_stop_deadline(unsigned *cancelled);
#ifdef WS63_PCM_HELD_REARM
static void post_flush_count(uint32_t *value);
#endif
#if defined(WS63_AUDIO_PCM_HOST_SOURCE_CLAIM) && defined(WS63_AUDIO_PCM_TX_RESERVE)
static uint64_t stream_claim_wake_due(uint64_t now);
#endif
static __attribute__((noinline)) audio_result arm_stream_deadline(uint64_t source_due,int after_flush)
{
#ifndef WS63_PCM_HELD_REARM
    (void)after_flush;
#endif
    audio_state state=audio_get_state(endpoint.context);
    if(state==AUDIO_STOPPING)return arm_stop_deadline(NULL);
    if(state!=AUDIO_STREAMING)return ws63_native_deadline_cancel();
#if defined(WS63_AUDIO_PCM_SOURCE_TIMER) && defined(WS63_AUDIO_PCM_SOURCE_OWNER)
    uint64_t absolute_source=source_due;
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    uint64_t host_due=0;
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
    uint64_t receive_due=0;
    audio_result receive=audio_ws63_host_next_receive(endpoint.tx.generation,&receive_due);
#ifdef WS63_PCM_HELD_REARM
    if(after_flush && receive==AUDIO_OK) {
        uint64_t now=uapi_tcxo_get_us();
        if(!now)return AUDIO_E_DATA;
        if(now>=receive_due) {
            /* Still in the serialized Host turn. Apply the normal cutoff
             * before routing an already-due held slot through another wake. */
            post_flush_count(&endpoint.post_flush.held_runs);
            audio_result held=audio_service_session_body_held_rx(endpoint.tx.generation);
            if(held!=AUDIO_OK)return held;
            if(endpoint.fault)return endpoint.fault;
            state=audio_get_state(endpoint.context);
            if(state==AUDIO_STOPPING)return arm_stop_deadline(NULL);
            if(state!=AUDIO_STREAMING)return ws63_native_deadline_cancel();
            receive=audio_ws63_host_next_receive(endpoint.tx.generation,&receive_due);
        }
    }
#endif
    if(receive==AUDIO_OK){if(receive_due<source_due)source_due=receive_due;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        host_due=receive_due;
#endif
    }
    else if(receive!=AUDIO_E_BUSY)return receive;
#endif
    /* The fixed baseline has an absolute sink axis too. Its wake must not be
     * quantized to the unrelated producer phase. Clock tracking/receive-budget
     * policy stays independently selected; this only chooses an earlier wake. */
    uint64_t playout_due=0;
    audio_result r=audio_backend_next_playout(endpoint.context,endpoint.tx.generation,&playout_due);
    if(r==AUDIO_OK) { if(playout_due<source_due)source_due=playout_due;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        if(!host_due || playout_due<host_due)host_due=playout_due;
#endif
    }
    else if(r!=AUDIO_E_BUSY)return r;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    source_host_due(host_due);
#endif
#if defined(WS63_AUDIO_PCM_HOST_SOURCE_CLAIM) && defined(WS63_AUDIO_PCM_TX_RESERVE)
    uint64_t claim_due=stream_claim_wake_due(uapi_tcxo_get_us());
    if(claim_due) {
        if(claim_due<source_due)source_due=claim_due;
#if defined(WS63_AUDIO_PCM_SOURCE_TIMER) && defined(WS63_AUDIO_PCM_SOURCE_OWNER)
        if(absolute_source<claim_due && endpoint.format.interval_us &&
           absolute_source<=UINT64_MAX-endpoint.format.interval_us)
            absolute_source+=endpoint.format.interval_us;
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        if(!host_due || claim_due<host_due)host_due=claim_due;
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
    if(source_relay.lease && source_relay.generation==endpoint.tx.generation) {
        r=ws63_native_deadline_stream_at(endpoint.tx.generation,absolute_source,host_due,
            endpoint.format.interval_us);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
        /* Only the post-flush selector knows both exact obligations. A rolled
         * source target or an already-fired timer cannot certify this offer. */
        if(r==AUDIO_OK && after_flush && endpoint.phase==STREAM && !endpoint.pending && !endpoint.fault &&
           !endpoint.stop_requested && !endpoint.source_alignment_pending && !endpoint.source_origin_wait &&
           audio_service_session_pcm_idle_eligible(endpoint.tx.generation))
            (void)ws63_native_work_idle_offer(endpoint.tx.generation,absolute_source,host_due);
#endif
        return r;
    }
#else
    if(source_relay.lease && source_relay.generation==endpoint.tx.generation &&
       (!host_due || host_due>source_due))
        return ws63_native_deadline_at_source(endpoint.tx.generation,source_due);
#endif
#endif
    return ws63_native_deadline_at(endpoint.tx.generation,source_due);
}
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
#if !defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_POST_FLUSH_REARM)
#error Deferred source arm requires the serialized relay and existing post-flush selector
#endif
static void arm_defer_count(uint32_t *value)
{ if(*value==UINT32_MAX)endpoint.arm_defer.saturated=1;else ++*value; }
/* Only omit the redundant next wake, AFTER the full normal source/lifecycle
 * poll. The existing flush epilogue must still select source/RX/sink minimum.
 * Missing epilogue is diagnostic failure, never permission to skip again. */
static __attribute__((noinline)) audio_result source_arm_before_flush(uint64_t due)
{
    if(endpoint.arm_defer.before_flush && !endpoint.arm_defer.pending) {
        arm_defer_count(&endpoint.arm_defer.deferred);endpoint.arm_defer.pending=1;return AUDIO_OK;
    }
    if(endpoint.arm_defer.pending)arm_defer_count(&endpoint.arm_defer.invalid);
    return arm_stream_deadline(due,0);
}
static void source_arm_settled(unsigned cancelled)
{
    if(!endpoint.arm_defer.pending)return;
    endpoint.arm_defer.pending=0;
    arm_defer_count(cancelled?&endpoint.arm_defer.cancelled:&endpoint.arm_defer.settled);
}
#endif
static audio_result arm_stop_deadline(unsigned *cancelled)
{
    if(cancelled)*cancelled=0;
    if(audio_get_state(endpoint.context)!=AUDIO_STOPPING)return AUDIO_OK;
    uint64_t due=0;
    audio_result r=audio_backend_next_playout(endpoint.context,endpoint.tx.generation,&due);
    if(r==AUDIO_E_BUSY) {
        r=ws63_native_deadline_cancel();if(r==AUDIO_OK && cancelled)*cancelled=1;
        return r;
    }
    if(r!=AUDIO_OK)return r;
    /* The source timer is now exclusively a wake for the existing sink axis.
     * No source generation/submission or relative-delay loop during drain. */
    r=ws63_native_deadline_ensure(endpoint.tx.generation);
    return r==AUDIO_OK?ws63_native_deadline_at(endpoint.tx.generation,due):r;
}
/* Actual completed generation and the first observed source-close boundary.
 * No nominal schedule/observation window is substituted for either endpoint. */
static void source_run_generated(uint32_t index,uint64_t at)
{
    pcm_source_run *s=&endpoint.source_run;
    if(s->generated && at<s->last_us)++s->clock_errors;
    if(!s->generated) {s->first_us=at;s->first_index=index;}
    ++s->generated;s->last_us=at;s->last_index=index;
}
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
static inline pcm_source_due_trace *source_due_live(void)
{
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    return &source_relay.due;
#else
    return &endpoint.source_due;
#endif
}
static void source_due_count(pcm_source_due_trace *d,uint32_t *n)
{ if(*n==UINT32_MAX)d->saturated=1;else ++*n; }
static void source_due_cancel(pcm_source_due_trace *d)
{
    if(d->wait.queries) {
        source_due_count(d,&d->cancelled);
        d->wait=(pcm_source_wait){0};
    }
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
static __attribute__((noinline)) void source_run_closed(uint32_t kind)
#else
static void source_run_closed(uint32_t kind)
#endif
{
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_relay.lease=0;
    source_owner_account();
    if(endpoint.source_lease) {
        endpoint.source_status_result=audio_pcm_source_stop(&source_owner,endpoint.source_lease);
        if(endpoint.source_status_result==AUDIO_OK)
            endpoint.source_status_result=audio_pcm_source_read(&source_owner,&endpoint.source_status);
        /* Closing admission may race an already claimed task attempt. Core
         * STOP completion now waits for that attempt, within its old deadline.
         * The completion callback calls this again and captures final quiet. */
        if(endpoint.source_status_result!=AUDIO_OK && endpoint.source_status_result!=AUDIO_E_BUSY)
            endpoint_fault_set(endpoint.source_status_result,__LINE__);
    }
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    source_due_cancel(source_due_live());
#endif
    source_close_observed(kind);
}
static audio_result source_stop_gate(void)
{
    source_run_closed(2); /* peer STOP observed; not its remote request time */
    ++endpoint.source_stop_gates;endpoint.phase=WAIT_STOP;
    audio_result r=arm_stop_deadline(NULL);
    if(r!=AUDIO_OK)endpoint_fault_set(r,__LINE__);
    return endpoint.fault;
}

static audio_result owner_context(void)
{
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(source_relay.running)return AUDIO_E_CONTEXT;
#elif defined(WS63_AUDIO_PCM_RELAY_SOURCE)
    if(endpoint.relay_running)return AUDIO_E_CONTEXT;
#endif
    if(osal_in_interrupt() || (endpoint.have_owner && endpoint.owner!=osal_get_current_tid()))return AUDIO_E_CONTEXT;
    if(!endpoint.context)return AUDIO_E_STATE;
    if(!endpoint.have_owner) { endpoint.owner=osal_get_current_tid();endpoint.have_owner=1; }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_owner_account();
#endif
    return AUDIO_OK;
}
static int callback_context(void)
{
    if(owner_context()==AUDIO_OK)return 1;
    ++endpoint.irq;endpoint_fault_set(AUDIO_E_CONTEXT,__LINE__);return 0;
}
static int validate(const uint8_t *p,uint16_t n,uint32_t *frame)
{
    if(!p || n!=endpoint.format.sdu_bytes)return 0;
    return audio_pcm_ramp_identify(&endpoint.format,offset(3-endpoint.node),p,n,frame)==AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
/* Retained pure-generator comparator for the endpoint fixture. The actual
 * owner path below never calls it; section GC removes it from owner firmware. */
static __attribute__((unused)) audio_result source_pcm_frame(uint32_t index)
#else
static audio_result source_pcm_frame(uint32_t index)
#endif
{
    audio_pcm_layout p;
    audio_result r=audio_pcm_measure_layout(&endpoint.format,&p);if(r!=AUDIO_OK)return r;
    uint64_t first=offset(endpoint.node)+(uint64_t)index*p.samples_per_channel;
    return audio_pcm_generate_frame(&endpoint.format,AUDIO_PCM_RAMP,0,first,endpoint_pcm,sizeof(endpoint_pcm));
}
/* Constant work and storage across ramp and 16-bit SDU sequence wrap.
 * Reordering beyond64 frames cannot pass the100ms playback contract; reject
 * ambiguous/old content rather than clearing history and accepting it. */
static int ramp_observe(uint32_t frame)
{
    uint32_t mask;
    if(audio_pcm_ramp_frame_mask(&endpoint.format,&mask)!=AUDIO_OK || (frame&~mask))return -1;
    if(!endpoint.ramp_valid) {
        endpoint.ramp_valid=1;endpoint.ramp_high=frame;endpoint.seen=1;return 0;
    }
    uint32_t forward=(frame-endpoint.ramp_high)&mask;
    if(forward && forward<(mask>>1)+1u) {
        endpoint.seen=forward>=64u?UINT64_C(1):(endpoint.seen<<forward)|UINT64_C(1);
        endpoint.ramp_high=frame;return 0;
    }
    uint32_t back=(endpoint.ramp_high-frame)&mask;
    if(back>=64u)return -1;
    uint64_t bit=UINT64_C(1)<<back;
    int duplicate=(endpoint.seen&bit)!=0;endpoint.seen|=bit;return duplicate;
}
static uint32_t crc32(const uint8_t *p,unsigned n)
{
    uint32_t crc=~0u;
    for(unsigned i=0;i<n;i++) {
        crc^=p[i];
        for(unsigned j=0;j<8;j++)crc=(crc>>1)^(0xedb88320u&(0u-(crc&1u)));
    }
    return ~crc;
}
static void bad_pcm_record(unsigned lane,unsigned reason,audio_stream_handle h,
    uint16_t sequence,unsigned status,const uint8_t *p,uint16_t length)
{
    ++endpoint.bad;
    if(lane)++endpoint.bad_consume;else ++endpoint.bad_rx;
    bad_pcm_sample *s=&endpoint.bad_samples[lane];
    if(s->reason)return;
    s->reason=(uint8_t)reason;s->captured=uapi_tcxo_get_us();
    s->generation=h.generation;s->id=h.id;s->sequence=sequence;
    s->status=(uint8_t)status;s->length=length;
    /* Invalid/absent lengths are observations, never permission to overread.
     * CRC is bounded by AUDIO_MAX_SDU and computed at most once per lane. */
    if(p && length && length<=AUDIO_MAX_SDU) {
        s->copied=length;s->edge=(uint8_t)(length<16?length:16);
        memcpy(s->first,p,s->edge);memcpy(s->last,p+length-s->edge,s->edge);
        s->crc=crc32(p,length);
    }
}
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
static __attribute__((noinline)) void fault_live_report(const pcm_endpoint_state *e)
{
    const ws63_fault_live *v=&e->live_fault;
    osal_printk("[AUDIOPCM] FAULT_LIVE_SCOPE version=1 parent=%u session=%u node=%u seen=%u stream=%u core=%u event=%u op=%u state=%u result=%d channel=%d rx=%d host=%d before_us=%llu after_us=%llu scope=fault-task-before-native-cleanup-after-public-RX-clear irq=0\r\n",
        e->parent_generation,e->session,e->node,v->seen,v->stream,v->core_generation,v->event_type,v->operation,v->public_state,v->result,
        v->channel_result,v->rx_result,v->host_result,(unsigned long long)v->before_us,(unsigned long long)v->after_us);
    if(!v->seen || v->channel_result!=AUDIO_OK)return;
    osal_printk("[AUDIOPCM] FAULT_LIVE_CHANNEL parent=%u stream=%u native=%u rx_epoch=%u ready=%u busy=%u working=%u receiving=%u transmitting=%u closed=%u map_pending=%u lost=%u queued=%u inflight=%u streaming=%u associated=%u seen=%u pushed=%u failed=%u stopped=%u stale=%u invalid=%u irq=0\r\n",
        v->parent,v->stream,v->native_epoch,v->rx_epoch,v->ready,v->busy,v->working,v->receiving,v->transmitting,v->receive_closed,v->map_pending,v->radio_lost,
        v->owner_queued,v->owner_inflight,v->owner_streaming,v->owner_associated,v->rx_seen,v->rx_pushed,v->rx_failed,v->rx_stopped,v->rx_stale,v->rx_invalid);
    if(v->rx_result==AUDIO_OK) {
        const ws63_rx_fault_state *r=&v->rx;
        osal_printk("[AUDIOPCM] FAULT_LIVE_RX parent=%u stream=%u generation=%u epoch=%u cookie=%u task=%u handle=%u acb=%u fault=%d active=%u paused=%u held=%u stop=%u stopping=%u dead=%u parent_dead=%u polling=%u head=%u tail=%u used=%u high=%u points=%u irq=0\r\n",
            v->parent,v->stream,r->generation,r->epoch,r->cookie,r->task,r->handle,r->parent,r->fault,r->active,r->paused,r->held,r->stop,r->stopping,r->dead,r->parent_dead,r->polling,
            r->head,r->tail,r->stats.used,r->stats.high_water,r->points);
        osal_printk("[AUDIOPCM] FAULT_LIVE_RX_TOTAL parent=%u stream=%u descriptors=%u errors=%u copied=%u delivered=%u full=%u stale=%u blocked=%u retired=%u cancelled=%u borrowed=%u saturated=%u irq=0\r\n",
            v->parent,v->stream,r->stats.rx_descriptors,r->stats.rx_error_frames,r->stats.queued,r->stats.delivered,r->stats.overflow,r->stats.stale_rx,
            r->stats.rx_paused_descriptors,r->custody.copy_retired,r->custody.copy_cancelled,r->custody.borrowed,r->custody.saturated);
        for(unsigned n=0;n<r->points && n<3;n++) {
            const ws63_rx_fault_point *p=&r->point[n];
            osal_printk("[AUDIOPCM] FAULT_LIVE_FIFO parent=%u stream=%u row=%u slot=%u generation=%u epoch=%u handle=%u bytes=%u event=%u group=%u raw_status=%u metadata=%u base=%llu enq_before_us=%llu enq_after_us=%llu deq_us=%llu irq=0\r\n",
                v->parent,v->stream,n,p->slot,p->generation,p->epoch,p->handle,p->length,p->event,p->group,p->status,p->metadata_valid,
                (unsigned long long)p->native_base,(unsigned long long)p->enqueue_before_us,(unsigned long long)p->enqueue_after_us,(unsigned long long)p->dequeued_us);
        }
    }
    const ws63_native_tx_stats *t=&v->tx;
    osal_printk("[AUDIOPCM] FAULT_LIVE_TX parent=%u stream=%u submitted=%u programmed=%u returned=%u collected=%u cancelled=%u expired=%u free=%u queued=%u inflight=%u done=%u txpd=%u buffers=%u paused=%u irq=0\r\n",
        v->parent,v->stream,t->submitted,t->programmed,t->returned,t->collected,t->cancelled,t->expired,t->free,t->queued,t->inflight,t->completed,t->reserved_txpd,t->reserved_buffers,t->paused);
    if(v->host_result==AUDIO_OK) {
        const ws63_host_snapshot *h=&v->host;
        osal_printk("[AUDIOPCM] FAULT_LIVE_HOST parent=%u stream=%u captured_us=%llu enq_begin_us=%llu enq_end_us=%llu enter_us=%llu previous_exit_us=%llu post=%u previous_post=%u running=%u pending=%u dirty=%u stage=%u stage_post=%u stage_begin_us=%llu marks=%u errors=%u history_used=%u history_errors=%u irq=0\r\n",
            v->parent,v->stream,(unsigned long long)h->captured_us,(unsigned long long)h->enqueue_begin_us,(unsigned long long)h->enqueue_end_us,
            (unsigned long long)h->host_enter_us,(unsigned long long)h->previous_exit_us,h->post,h->previous_post,h->running,h->pending,h->dirty,h->stage,h->stage_post,
            (unsigned long long)h->stage_begin_us,h->stage_marks,h->stage_errors,h->history.used,h->history.errors);
        for(unsigned n=0;n<h->history.used && n<WS63_HOST_HISTORY_POINTS;n++) {
            const ws63_host_stage_point *p=&h->history.points[n];
            osal_printk("[AUDIOPCM] FAULT_LIVE_HOST_POINT parent=%u stream=%u row=%u post=%u at_us=%llu stage=%u mark=%u irq=0\r\n",
                v->parent,v->stream,n,h->history.post,(unsigned long long)p->at_us,p->stage,p->mark);
        }
    }
}
#endif
static void event_inner(const audio_event *e)
{
    if(!callback_context())return;
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
    /* Only one already-raised task FAULT, before any logging/cancel/stack scan.
     * Public RX was already cleared by core control_poll; native is NOT drained
     * here. Keep that boundary explicit instead of calling this core-atomic. */
    if(e->type==AUDIO_EVENT_FAULT && !endpoint.live_fault.seen) {
        ws63_fault_live *v=&endpoint.live_fault;memset(v,0,sizeof(*v));
        v->seen=1;v->parent=endpoint.parent_generation;v->stream=endpoint.tx.generation;
        v->core_generation=e->generation;v->event_type=e->type;v->operation=e->operation;
        v->public_state=e->state;v->result=e->result;v->before_us=uapi_tcxo_get_us();
        v->rx_result=v->host_result=AUDIO_E_STATE;
        v->channel_result=audio_service_session_fault_live(v->parent,v->stream,v);
        v->after_us=uapi_tcxo_get_us();
    }
#endif
    if(e->type==AUDIO_EVENT_SYNC) {
        if(endpoint.phase!=STREAM || endpoint.trace_end || e->generation!=endpoint.trace_generation ||
           e->state!=AUDIO_STREAMING || endpoint.sync_count==UINT32_MAX) {
            ++endpoint.bad;endpoint_fault_set(AUDIO_E_STALE,__LINE__);(void)ws63_native_deadline_cancel();
            osal_printk("[AUDIOPCM] TRACE_FAULT generation=%u state=%u irq=0\r\n",e->generation,e->state);
            return;
        }
        unsigned i=endpoint.sync_count<8?endpoint.sync_count:7;
        endpoint.sync[i].event=*e;endpoint.sync[i].captured=uapi_tcxo_get_us();
        endpoint.sync[i].ordinal=endpoint.sync_count;
        ++endpoint.sync_count;
        return;
    }
    if(endpoint.trace_start && !endpoint.trace_end &&
       (e->type!=AUDIO_EVENT_COMPLETE || e->operation==AUDIO_STOP))endpoint.trace_end=uapi_tcxo_get_us();
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    if(e->type==AUDIO_EVENT_COMPLETE)(void)ws63_control_journal_event(endpoint.parent_generation,e);
    else
#endif
        osal_printk("[AUDIOPCM] EVENT type=%u op=%u result=%d state=%u sync=%u generation=%u irq=0\r\n",
            e->type,e->operation,e->result,e->state,e->sync,e->generation);
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* The passive Host cancelled its wait before sending reverse START.
     * Keep the failed START visible. Only a separate public RELEASE can
     * complete the endpoint, after the channel has really retired. */
    if(e->type==AUDIO_EVENT_FAILED && e->operation==AUDIO_START && e->result==AUDIO_E_CANCELLED &&
       e->state==AUDIO_READY && endpoint.node==2 && endpoint.phase==START && endpoint.pending &&
       !endpoint.fault && e->generation==audio_backend_generation(endpoint.context)) {
        audio_result cancel=ws63_native_deadline_cancel();
        audio_result stack=ws63_host_stack_checkpoint(AUDIO_START,1);
        endpoint.pending=0;endpoint.phase=WAIT_RELEASE;
        if(cancel!=AUDIO_OK || stack!=AUDIO_OK)endpoint_fault_set(cancel!=AUDIO_OK?cancel:stack,__LINE__);
        return;
    }
#endif
    if(e->type!=AUDIO_EVENT_COMPLETE) {
        (void)ws63_native_deadline_cancel();
        (void)ws63_host_stack_checkpoint(7,1);
        endpoint_fault_set(e->result?e->result:AUDIO_E_STATE,__LINE__);return;
    }
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    if(e->operation==AUDIO_START && completed_cycles<PCM_CYCLE_LIMIT)
        cycles[completed_cycles].handler.stack_before_us=uapi_tcxo_get_us();
#endif
    audio_result stack=ws63_host_stack_checkpoint((unsigned)e->operation,1);
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    if(e->operation==AUDIO_START && completed_cycles<PCM_CYCLE_LIMIT)
        cycles[completed_cycles].handler.stack_after_us=uapi_tcxo_get_us();
#endif
    if(stack!=AUDIO_OK) { endpoint_fault_set(stack,__LINE__);return; }
    endpoint.pending=0;
    if(e->operation==AUDIO_STOP || e->operation==AUDIO_START || e->operation==AUDIO_RELEASE) {
        audio_result observed=audio_get_stop_status(endpoint.context,&endpoint.stop_status);
        if(observed!=AUDIO_OK) {endpoint_fault_set(observed,__LINE__);return;}
        if(e->operation==AUDIO_STOP) {
            stop_failure_capture();
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
            stop_trial_capture();
#endif
        }
#if WS63_AUDIO_PCM_MULTI_CYCLES
        if(e->operation!=AUDIO_STOP && completed_cycles && completed_cycles<=PCM_CYCLE_LIMIT)
            cycles[completed_cycles-1u].stop_status=endpoint.stop_status;
#endif
    }
    switch(e->operation) {
    case AUDIO_DISCOVER:
#if WS63_AUDIO_PCM_RECONFIGURE
        if(endpoint.node==2 && completed_cycles>0 && completed_cycles<PCM_CYCLE_LIMIT) {
            uint64_t t=uapi_tcxo_get_us();
            if(t>UINT64_MAX-2000000u) { endpoint_fault_set(AUDIO_E_RESOURCE,__LINE__);break; }
            endpoint.reconfigure_due=t+2000000u;endpoint.phase=FOLLOW_CONFIG;break;
        }
#endif
        endpoint.phase=CONFIGURE;break;
    case AUDIO_CONFIGURE:endpoint.phase=ENABLE;break;
    case AUDIO_ENABLE:endpoint.phase=START;break;
    case AUDIO_START:
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
        if(source_relay.running || source_attempt.pending || source_relay.accounted || source_relay.lease) {
#else
        if(endpoint.relay_pending || endpoint.relay_running) {
#endif
            endpoint_fault_set(AUDIO_E_STATE,__LINE__);break; /* old producer is not disposable */
        }
        source_host_due(0);
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
        retained_capture(0,e->generation);
#endif
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
        memset(&endpoint.stop_trial,0,sizeof(endpoint.stop_trial));
#endif
        endpoint_fault_set(audio_get_streams(endpoint.context,&endpoint.tx,&endpoint.rx),__LINE__);
#ifdef WS63_AUDIO_PCM_SOURCE_JOBS
        if(!endpoint.fault)(void)ws63_native_work_source_scope(endpoint.parent_generation,endpoint.tx.generation,WS63_PCM_SOURCE_JOB_US);
#endif
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
        if(!endpoint.fault)endpoint_fault_set(ws63_pcm_gpio_start(endpoint.node,endpoint.session,endpoint.parent_generation,endpoint.tx.generation),__LINE__);
#endif
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
        if(!endpoint.fault)endpoint_fault_set(ws63_native_deadline_ensure(endpoint.tx.generation),__LINE__);
#else
        if(!endpoint.fault)endpoint_fault_set(ws63_native_deadline_begin(endpoint.tx.generation),__LINE__);
#endif
        if(!endpoint.pattern_base_generation)endpoint.pattern_base_generation=endpoint.tx.generation;
        endpoint.trace_generation=endpoint.tx.generation;
        endpoint.origin=uapi_tcxo_get_us();endpoint.next=0;endpoint.phase=STREAM;
        endpoint.trace_start=endpoint.origin;endpoint.trace_end=0;
        if(endpoint.origin>UINT64_MAX-100000u) { endpoint_fault_set(AUDIO_E_RESOURCE,__LINE__);break; }
        endpoint.source_alignment_deadline=endpoint.origin+100000u;
        endpoint.source_alignment_pending=1;endpoint.source_origin_wait=1;
        endpoint.source_producer_us=0;
        endpoint.source_run=(pcm_source_run){.generation=endpoint.tx.generation};
        endpoint.alignment=(pcm_source_alignment){.generation=endpoint.tx.generation,.period_us=endpoint.format.interval_us};
        endpoint.source_sample_count=0;
        endpoint.credit_polls=endpoint.credit_checks=endpoint.credit_collected=endpoint.credit_restored=endpoint.credit_errors=0;
        memset(endpoint.source_samples,0,sizeof(endpoint.source_samples));
#if WS63_AUDIO_PCM_MULTI_CYCLES
        if(completed_cycles>=PCM_CYCLE_LIMIT) { endpoint_fault_set(AUDIO_E_RESOURCE,__LINE__);break; }
        cycles[completed_cycles].generation=endpoint.tx.generation;
        cycles[completed_cycles].parent=endpoint.parent_generation;
        cycles[completed_cycles].session=endpoint.session;
        cycles[completed_cycles].origin=endpoint.origin;
        cycles[completed_cycles].trace_start=endpoint.trace_start;
        cycles[completed_cycles].period_us=endpoint.format.interval_us;
        cycles[completed_cycles].bytes=endpoint.format.sdu_bytes;
#ifdef WS63_AUDIO_PCM_TIMED_RESTART
        cycles[completed_cycles].start_result=audio_ws63_host_start_observe(endpoint.tx.generation,
            &cycles[completed_cycles].start);
#endif
        /* READY/pending START may already own RX copies. The baseline was
         * taken at accepted request, before any backend worker can run. */
        if(!cycles[completed_cycles].core.begun ||
           cycles[completed_cycles].request_generation!=endpoint.tx.generation)
            cycles[completed_cycles].core.valid=0;
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
        receive_budget_cycle_begin();
#endif
        endpoint.last_poll=endpoint.origin;
        endpoint.seen=0;endpoint.ramp_valid=0;
#ifdef WS63_AUDIO_QUERY_RESTART
        if(endpoint.tx.generation!=endpoint.pattern_base_generation+completed_cycles ||
           endpoint.rx.generation!=endpoint.tx.generation || !cycles[completed_cycles].core.valid) {
            endpoint_fault_set(AUDIO_E_STALE,__LINE__);break;
        }
        endpoint.query_rx=(struct pcm_query_rx_map){0};
        endpoint.query_rx_base=endpoint.received;
        endpoint.sample_count=0; /* samples from the prior START are in its CYCLE_SAMPLE records */
#endif
#endif
        break;
    case AUDIO_STOP:
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
        retained_capture(1,endpoint.tx.generation);
#endif
        source_run_closed(5); /* completion fallback if no earlier gate ran */
        endpoint_fault_set(ws63_native_deadline_cancel(),__LINE__);
#if WS63_AUDIO_PCM_MULTI_CYCLES
        if(completed_cycles>=PCM_CYCLE_LIMIT) { endpoint_fault_set(AUDIO_E_RESOURCE,__LINE__);break; }
        audio_get_stats(endpoint.context,&cycle_snapshot);
        cycles[completed_cycles].end=uapi_tcxo_get_us();
        cycles[completed_cycles].source_run=endpoint.source_run;
        cycles[completed_cycles].alignment=endpoint.alignment;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
        cycles[completed_cycles].source_status=endpoint.source_status;
        cycles[completed_cycles].source_status_result=endpoint.source_status_result;
#endif
        cycles[completed_cycles].stop_status=endpoint.stop_status;
        cycles[completed_cycles].stop_failure=endpoint.stop_failure;
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
        memcpy(&cycles[completed_cycles].stop_trial,&endpoint.stop_trial,sizeof(endpoint.stop_trial));
#endif
        cycle_core_end(&cycles[completed_cycles].core);
#ifdef WS63_AUDIO_SOURCE_DISTRIBUTION
        cycles[completed_cycles].source_distribution_result=ws63_native_work_source_distribution_read(
            endpoint.parent_generation,cycles[completed_cycles].generation,&cycles[completed_cycles].source_distribution);
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        cycles[completed_cycles].auth_source_result=ws63_native_work_auth_read(
            endpoint.parent_generation,cycles[completed_cycles].generation,&cycles[completed_cycles].auth_source);
#endif
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
        cycles[completed_cycles].source_core_result=ws63_native_work_source_core_read(
            endpoint.parent_generation,cycles[completed_cycles].generation,&cycles[completed_cycles].source_core);
#endif
#if defined(WS63_AUDIO_PCM_TIMED_RESTART) || defined(WS63_AUDIO_PCM_BODY_RESTART)
        cycles[completed_cycles].native_stop_result=audio_service_session_pcm_stopped(endpoint.tx.generation,
            &cycles[completed_cycles].native_stop);
#endif
#define SAVE_COUNT(x) cycles[completed_cycles].x=endpoint.x
        SAVE_COUNT(submitted);SAVE_COUNT(received);SAVE_COUNT(consumed);SAVE_COUNT(tx_error);
        SAVE_COUNT(bad);SAVE_COUNT(duplicates);SAVE_COUNT(zero);SAVE_COUNT(skipped);SAVE_COUNT(rejected);
#undef SAVE_COUNT
        cycles[completed_cycles].accepted=cycle_snapshot.rx_accepted-endpoint.accepted_base;
        cycles[completed_cycles].delivered=cycle_snapshot.rx_delivered-endpoint.delivered_base;
        cycles[completed_cycles].cancel_before=cycle_snapshot.rx_cancel_before-endpoint.cancel_before_base;
        cycles[completed_cycles].cancel_after=cycle_snapshot.rx_cancel_after-endpoint.cancel_after_base;
        cycles[completed_cycles].tx_used=cycle_snapshot.tx_used;
        cycles[completed_cycles].rx_used=cycle_snapshot.rx_used;
        cycles[completed_cycles].credits=cycle_snapshot.credits;
        if(endpoint.fault || cycle_snapshot.tx_used || cycle_snapshot.rx_used || cycle_snapshot.credits!=2 ||
           audio_get_state(endpoint.context)!=AUDIO_READY) { endpoint_fault_set(AUDIO_E_RESOURCE,__LINE__);break; }
#ifdef WS63_AUDIO_QUERY_RESTART
        query_window_seal(completed_cycles);
        if(endpoint.stop_status.generation!=endpoint.tx.generation ||
           endpoint.stop_status.phase!=AUDIO_STOP_TAIL_DONE || !endpoint.stop_status.native_quiet ||
           !endpoint.stop_status.channel_associated || endpoint.stop_status.policy!=AUDIO_STOP_DRAIN ||
           endpoint.stop_status.tail_result || endpoint.stop_status.cancel_after || endpoint.stop_status.expired ||
           endpoint.stop_status.consumed!=endpoint.stop_status.eligible || !cycles[completed_cycles].core.valid) {
            endpoint_fault_set(endpoint.stop_status.tail_result?endpoint.stop_status.tail_result:AUDIO_E_STATE,__LINE__);
            break;
        }
#endif
        ++completed_cycles;
        if(completed_cycles<PCM_CYCLE_LIMIT) {
#if WS63_AUDIO_PCM_RECONFIGURE
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
            if(endpoint.node==1)endpoint.format=audio_pcm_16k(completed_cycles==1?20000u:10000u);
#endif
            endpoint.phase=endpoint.node==1?CONFIGURE:WAIT_RELEASE;
#else
            endpoint.phase=START;
#endif
            break;
        }
#endif
        endpoint.phase=endpoint.node==1?RELEASE:WAIT_RELEASE;break;
    case AUDIO_RELEASE:
        endpoint_fault_set(ws63_native_deadline_cancel(),__LINE__);endpoint.phase=DONE;
#if WS63_AUDIO_PCM_RECONFIGURE
        if(!endpoint.fault && endpoint.node==2 && completed_cycles>0 && completed_cycles<PCM_CYCLE_LIMIT) {
            endpoint.phase=FOLLOW_DISCOVER;break; /* backend owns the new public DISCOVER */
        }
#endif
        if(endpoint.stop_requested) {
            endpoint.stop_finished=uapi_tcxo_get_us();
            if(endpoint.stop_finished>=endpoint.stop_due && !endpoint.fault) {
                /* RELEASE's own per-operation deadline is not the whole
                 * application's STOP/RELEASE budget. Do not hide late completion
                 * merely because the next endpoint poll sees DONE. */
                endpoint_fault_set(AUDIO_E_TIMEOUT,__LINE__);
                (void)audio_backend_fault(endpoint.context,AUDIO_E_TIMEOUT);
            }
        }
        break;
    }
}
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
static struct {
    audio_rx_delivery delivery;
    uint64_t callback_us,consume_enter_us,validated_us,due_us;
    uint32_t parent,generation,frame;
    uint16_t sequence;
    uint8_t consumed;
} receive_budget_samples[4];
static uint8_t receive_budget_used,receive_budget_reported;
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
/* Reuse four slots: first two ordinary and first two v3 callbacks. Never
 * overwrite an outstanding identity just to capture a later frame. */
static uint8_t receive_budget_ordinary,receive_budget_late;
#endif
#if WS63_AUDIO_PCM_MULTI_CYCLES
/* Reserve a share of the SAME four records for every planned stream. Unused
 * shares are not stolen from later generations. Missing coverage stays missing.
 * With two streams: one ordinary and one late (or two ordinary without v3).
 * With three: 2/1/1 total slots; only the first has a reserved late slot. */
static uint8_t receive_budget_cycle_used;
static void receive_budget_cycle_begin(void)
{
    receive_budget_cycle_used=0;
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    receive_budget_ordinary=receive_budget_late=0;
#endif
}
#endif
static __attribute__((noinline)) void receive_budget_report(const char *prefix)
{
    if(receive_budget_reported)return;
    receive_budget_reported=1;
    for(unsigned i=0;i<receive_budget_used;i++) {
        const audio_rx_delivery *d=&receive_budget_samples[i].delivery;
        osal_printk("[%s] RECEIVE_TIME version=1 slot=%u parent=%u generation=%u frame=%u seq=%u metadata=%u buffer_us=%u complete_valid=%u complete_before_us=%llu complete_after_us=%llu target_us=%llu dispatch_us=%llu callback_us=%llu consumed=%u due_us=%llu consume_enter_us=%llu validated_us=%llu projection=%u schedule_epoch=%u mapping=%u irq=0\r\n",
            prefix,i,receive_budget_samples[i].parent,receive_budget_samples[i].generation,
            receive_budget_samples[i].frame,receive_budget_samples[i].sequence,d->version,d->receive_buffer_us,
            d->completion_valid,(unsigned long long)d->complete_before_us,(unsigned long long)d->complete_after_us,
            (unsigned long long)d->target_us,(unsigned long long)d->observed_us,
            (unsigned long long)receive_budget_samples[i].callback_us,receive_budget_samples[i].consumed,
            (unsigned long long)receive_budget_samples[i].due_us,(unsigned long long)receive_budget_samples[i].consume_enter_us,
            (unsigned long long)receive_budget_samples[i].validated_us,d->projection.kind,
            d->projection.schedule_epoch,d->projection.mapping_sequence);
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
        if(d->version==AUDIO_RX_LATE_COMPLETE_VERSION)
            osal_printk("[%s] RECEIVE_LATE_WINDOW version=1 slot=%u parent=%u generation=%u frame=%u seq=%u play_us=%llu response_us=%u clock_error_us=%u schedule_epoch=%u mapping=%u irq=0\r\n",
                prefix,i,receive_budget_samples[i].parent,receive_budget_samples[i].generation,
                receive_budget_samples[i].frame,receive_budget_samples[i].sequence,
                (unsigned long long)d->playout.play_us,d->playout.response_us,d->playout.clock_error_us,
                d->projection.schedule_epoch,d->projection.mapping_sequence);
#endif
    }
}
#endif
static void received_inner(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;if(!callback_context())return;
#if defined(WS63_AUDIO_PCM_GPIO_TRACE) || defined(WS63_AUDIO_PCM_RECEIVE_BUDGET) || defined(WS63_AUDIO_PCM_ZERO_TRACE)
    uint64_t callback_at=uapi_tcxo_get_us();
#endif
#ifdef WS63_TURN_RX_GAP
    endpoint.last_valid.callback=0;
#endif
    uint32_t frame=0;
    unsigned reason=h.id!=endpoint.rx.id || h.generation!=endpoint.rx.generation?BAD_IDENTITY:
        info->status!=AUDIO_RX_VALID?BAD_STATUS:
        !p || info->length!=endpoint.format.sdu_bytes?BAD_LENGTH:
        !validate(p,info->length,&frame)?BAD_PATTERN:0;
    if(reason) { bad_pcm_record(0,reason,h,info->sequence,(unsigned)info->status,p,info->length);return; }
    int seen=ramp_observe(frame);
    if(seen<0) { bad_pcm_record(0,BAD_HISTORY,h,info->sequence,(unsigned)info->status,p,info->length);return; }
    if(seen)++endpoint.duplicates;
#ifdef WS63_TURN_RX_GAP
    else ws63_turn_received(&endpoint.last_valid,endpoint.parent_generation,h,info,callback_at);
#endif
    query_rx_observe(info->sequence,frame);
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
    if(!seen)ws63_pcm_gpio_received(h.generation,frame,info->sequence,callback_at);
#endif
    ++endpoint.received;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    audio_zero_formal(endpoint.context,h.generation,info->sequence,callback_at);
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    const audio_rx_delivery *d=&info->delivery;
    audio_delivery_distribution_observe(&endpoint.callback_deviation,h.generation,info->sequence,
        d->target_us,d->deadline_us,callback_at,callback_at>=d->observed_us &&
        (d->version==AUDIO_RX_DELIVERY_VERSION || d->version==AUDIO_RX_RECEIVE_BUDGET_VERSION
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
         || d->version==AUDIO_RX_LATE_COMPLETE_VERSION
#endif
        ));
    /* Preserve generation and lifetime distribution without another clock sample, copy or callback. */
#if WS63_AUDIO_PCM_MULTI_CYCLES
    if(completed_cycles<PCM_CYCLE_LIMIT && cycles[completed_cycles].generation==h.generation)
        audio_delivery_distribution_observe(&cycles[completed_cycles].callback_deviation,h.generation,info->sequence,
            d->target_us,d->deadline_us,callback_at,callback_at>=d->observed_us &&
            (d->version==AUDIO_RX_DELIVERY_VERSION || d->version==AUDIO_RX_RECEIVE_BUDGET_VERSION
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
             || d->version==AUDIO_RX_LATE_COMPLETE_VERSION
#endif
            ));
#endif
    int capture=!seen && receive_budget_used<4;
#if WS63_AUDIO_PCM_MULTI_CYCLES
    const unsigned extra_cycles=4u%PCM_CYCLE_LIMIT;
    unsigned quota=4u/PCM_CYCLE_LIMIT+(completed_cycles<extra_cycles?1u:0u);
    capture=capture && receive_budget_cycle_used<quota;
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    int late_sample=d->version==AUDIO_RX_LATE_COMPLETE_VERSION;
#if WS63_AUDIO_PCM_MULTI_CYCLES
    capture=capture && (late_sample?receive_budget_late<quota-1u:receive_budget_ordinary<1u);
#else
    capture=capture && (late_sample?receive_budget_late<2:receive_budget_ordinary<2);
#endif
#endif
    if(capture) {
        unsigned i=receive_budget_used++;
        receive_budget_samples[i].delivery=info->delivery;receive_budget_samples[i].callback_us=callback_at;
        receive_budget_samples[i].parent=endpoint.parent_generation;receive_budget_samples[i].generation=h.generation;
        receive_budget_samples[i].sequence=info->sequence;receive_budget_samples[i].frame=frame;
#if WS63_AUDIO_PCM_MULTI_CYCLES
        ++receive_budget_cycle_used;
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
        if(late_sample)++receive_budget_late;else ++receive_budget_ordinary;
#endif
    }
#endif
#ifdef WS63_AUDIO_PCM_STOP_TEST
    /* Explicit hardware fixture: actual application callback requests stop.
     * No native state injection, reset, protocol bypass or altered SDU bytes. */
    if(endpoint.node==WS63_AUDIO_PCM_STOP_TEST && endpoint.received==40) {
        audio_result r=ws63_audio_control_request_stop();
        osal_printk("[AUDIOPCM] APP_STOP_REQUEST result=%d received=%u tid=%ld irq=0\r\n",r,endpoint.received,osal_get_current_tid());
        if(r!=AUDIO_OK)endpoint_fault_set(r,__LINE__);
    }
#endif
    /* Bounded sideband digests, not private bytes in the standard PCM SDU.
     * First four samples only; offline tools independently regenerate content. */
#if WS63_AUDIO_PCM_MULTI_CYCLES
    if(completed_cycles>=PCM_CYCLE_LIMIT) { endpoint_fault_set(AUDIO_E_STALE,__LINE__);return; }
    if(cycles[completed_cycles].sample_count<4) {
        unsigned i=cycles[completed_cycles].sample_count++;
        cycles[completed_cycles].samples[i].captured=uapi_tcxo_get_us();
        cycles[completed_cycles].samples[i].frame=frame;
        cycles[completed_cycles].samples[i].crc=crc32(p,info->length);
        cycles[completed_cycles].samples[i].generation=h.generation;
        cycles[completed_cycles].samples[i].sequence=info->sequence;
    }
#endif
    if(endpoint.sample_count<4) {
        unsigned i=endpoint.sample_count++;
        endpoint.samples[i].captured=uapi_tcxo_get_us();endpoint.samples[i].generation=h.generation;
        endpoint.samples[i].frame=frame;endpoint.samples[i].sequence=info->sequence;
        endpoint.samples[i].length=info->length;endpoint.samples[i].quality=(uint8_t)info->time_quality;
        endpoint.samples[i].crc=crc32(p,info->length);
    }
}
static void sent_inner(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;(void)ticket;if(!callback_context())return;
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    audio_zero_tx_sent(endpoint.context,h.generation,ticket,result);
#endif
    if(h.id!=endpoint.tx.id || h.generation!=endpoint.tx.generation)++endpoint.bad;
    if(result==AUDIO_OK)++endpoint.sent;else ++endpoint.tx_error;
}
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
static __attribute__((noinline)) void stop_trial_delay(uint16_t seq,uint64_t due)
{
    if(endpoint.node==WS63_AUDIO_PCM_STOP_SLOW_NODE && !endpoint.stop_trial.injected &&
       audio_get_state(endpoint.context)==AUDIO_STOPPING) {
        audio_result r=audio_get_stop_status(endpoint.context,&endpoint.stop_status);
        if(r==AUDIO_OK && endpoint.stop_status.policy==AUDIO_STOP_DRAIN &&
           endpoint.stop_status.phase==AUDIO_STOPPING_DRAIN) {
            pcm_stop_trial *q=&endpoint.stop_trial;q->injected=1;q->generation=endpoint.stop_status.generation;
            q->token=endpoint.stop_status.token;q->sequence=seq;q->due_us=due;q->entry_us=uapi_tcxo_get_us();
            /* Controlled application fault, owner TASK with the existing
             * borrowed PCM held. One yielding call, no IRQ work or printing;
             * actual return time decides the outcome, never the request. */
            (void)osal_msleep(WS63_AUDIO_PCM_STOP_SLOW_US/1000u);
            q->return_us=uapi_tcxo_get_us();
        }
    }
}
#endif
static void consumed_inner(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;(void)seq;(void)due;if(!callback_context())return;
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
    if(!missing)stop_trial_delay(seq,due);
#endif
#if defined(WS63_AUDIO_PCM_GPIO_TRACE) || defined(WS63_AUDIO_PCM_RECEIVE_BUDGET)
    uint64_t consume_enter=uapi_tcxo_get_us();
#endif
    if(missing) {
        ++endpoint.zero;
        for(unsigned i=0;i<n;i++)if(p[i]) { bad_pcm_record(1,BAD_ZERO,endpoint.rx,seq,0,p,n);break; }
    } else {
        uint32_t frame;
        int valid=validate(p,n,&frame);
        if(!valid)bad_pcm_record(1,BAD_CONSUME,endpoint.rx,seq,0,p,n);
#ifdef WS63_AUDIO_QUERY_RESTART
        else if(completed_cycles<PCM_CYCLE_LIMIT && cycles[completed_cycles].generation==endpoint.rx.generation)
            ++cycles[completed_cycles].valid_consumed;
#endif
        ++endpoint.consumed;
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
        if(valid)for(unsigned i=0;i<receive_budget_used;i++)if(!receive_budget_samples[i].consumed &&
            receive_budget_samples[i].parent==endpoint.parent_generation &&
            receive_budget_samples[i].generation==endpoint.rx.generation && receive_budget_samples[i].sequence==seq &&
            receive_budget_samples[i].frame==frame) {
            receive_budget_samples[i].due_us=due;receive_budget_samples[i].consume_enter_us=consume_enter;
            receive_budget_samples[i].validated_us=uapi_tcxo_get_us();receive_budget_samples[i].consumed=1;break;
        }
#endif
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
        if(valid)ws63_pcm_gpio_consumed(endpoint.rx.generation,frame,seq,consume_enter,uapi_tcxo_get_us());
#endif
    }
}
/* Keep recovery out of every application callback, including completion and
 * consume. The core also rejects rearm while its worker is dispatching. */
static void event(void *u,const audio_event *e)
{
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    unsigned index=completed_cycles;
    int start=e && e->type==AUDIO_EVENT_COMPLETE && e->operation==AUDIO_START &&
        index<PCM_CYCLE_LIMIT && !osal_in_interrupt() && endpoint.have_owner && endpoint.owner==osal_get_current_tid();
    if(start) {
        cycles[index].handler.entry_us=uapi_tcxo_get_us();
        cycles[index].handler.generation=e->generation;
    }
#endif
    (void)u;++endpoint.callback_depth;event_inner(e);--endpoint.callback_depth;
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    if(start)cycles[index].handler.return_us=uapi_tcxo_get_us();
#endif
}
static void received(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ ++endpoint.callback_depth;received_inner(u,h,p,i);--endpoint.callback_depth; }
static void sent(void *u,audio_stream_handle h,uint32_t t,audio_result r)
{ ++endpoint.callback_depth;sent_inner(u,h,t,r);--endpoint.callback_depth; }
static void consumed(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{ ++endpoint.callback_depth;consumed_inner(u,p,n,seq,due,missing);--endpoint.callback_depth; }
const audio_callbacks *audio_pcm_endpoint_callbacks(void)
{
    static const audio_callbacks cb={.event=event,.receive=received,.sent=sent,.consume=consumed};return &cb;
}
audio_result audio_pcm_endpoint_init(audio_context *context,unsigned node)
{
    audio_pcm_format format=audio_pcm_default_format();
    return audio_pcm_endpoint_init_format(context,node,&format);
}
audio_result audio_pcm_endpoint_init_format(audio_context *context,unsigned node,const audio_pcm_format *format)
{
    if(!context || (node!=1 && node!=2))return AUDIO_E_ARGUMENT;
#ifdef WS63_AUDIO_QUERY_RESTART
    if(node!=2 || !format || format->interval_us!=10000 || format->sdu_bytes!=320)return AUDIO_E_UNSUPPORTED;
#endif
    if(endpoint.context)return AUDIO_E_STATE;
    if(audio_pool_capacity()!=AUDIO_MAX_SDU)return AUDIO_E_DATA;
    audio_result r=audio_pcm_validate(format);if(r!=AUDIO_OK)return r;
    if(SOURCE_DURATION_US%format->interval_us)return AUDIO_E_UNSUPPORTED;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    r=audio_pcm_source_init(&source_owner,context,endpoint_pcm,sizeof(endpoint_pcm));
    if(r!=AUDIO_OK)return r;
#endif
    endpoint.context=context;endpoint.node=node;endpoint.session=1;endpoint.format=*format;
    osal_printk("[AUDIOPCM] STORAGE %s tx_slots=%u rx_slots=%u capability=%s irq=0\r\n",
        AUDIO_POOL_PROFILE,AUDIO_TX_SLOTS,AUDIO_RX_SLOTS,AUDIO_PCM_CAP_PROFILE);
    osal_printk("[AUDIOPCM] BOOT %s node=%u bytes=%u period_us=%u " AUDIO_RECEIVE_CACHE_BOOT " duration_us=%llu security=" PCM_SECURITY_LABEL " time=LOCAL stack_phases=1 fault_deadline=1 rx_phase=1 rx_error=1 rx_status=1 rx_track=1 start_fault=1 tx_residency=1 deferred_trace=1 trace_origin=start rx_ledger=1 restart=%u %s %s %s\r\n",
        ws63_audio_pcm_session_id,node,format->sdu_bytes,format->interval_us,(unsigned long long)SOURCE_DURATION_US,WS63_AUDIO_PCM_RESTART,duration_marker,source_policy_marker,playout_policy_marker);
#ifdef WS63_AUDIO_QUERY_RESTART
    osal_printk("[AUDIOPCM] QUERY_RESTART version=1 node=2 windows=2 frames=300 step=4 parent_reuse=1 irq=0\r\n");
#endif
    osal_printk("[AUDIOPCM] " WS63_TX_STORAGE_BOOT " irq=0\r\n");
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    osal_printk("[AUDIOPCM] RELAY_SOURCE_POLICY version=1 source_job=2 owner=existing-relay-slot host=native-RX-TX-sink-timer pool=existing-public-copy irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    osal_printk("[AUDIOPCM] SOURCE_OWNER_POLICY version=1 mode=serialized-relay scratch=existing-endpoint public_copy=1 lease=monotonic native_retirement=separate irq=0\r\n");
    osal_printk("[AUDIOPCM] SOURCE_ACCOUNT_POLICY version=1 mode=owning-host note=existing-work snapshots=host-after-source-return irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    osal_printk("[AUDIOPCM] PCM_TX_FRAME_START version=1 allocator_headroom=2 frame_headroom=0 body_header=3 restore=1 experimental=1 irq=0\r\n");
#endif
#if WS63_AUDIO_PCM_STOP_CANCEL
    osal_printk("[AUDIOPCM] STOP_CANCEL_SCOPE version=2 node=%u local_policy=%u peer_policy=0 streams=2 scope=local-initiator-only irq=0\r\n",
        node,node==1?1u:0u);
#endif
#ifdef WS63_AUDIO_PCM_NORMAL_STOP
    osal_printk("[AUDIOPCM] NORMAL_STOP_SCOPE version=1 node=%u local_policy=0 peer_policy=0 streams=2 scope=existing-bounded-drain-retained-channel irq=0\r\n",node);
#endif
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
    osal_printk("[AUDIOPCM] STOP_SLOW_SCOPE version=1 node=%u target=%u configured_us=%u streams=2 trace=1 scope=controlled-task-consumer irq=0\r\n",
        node,WS63_AUDIO_PCM_STOP_SLOW_NODE,WS63_AUDIO_PCM_STOP_SLOW_US);
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_CACHE_MS
    osal_printk("[AUDIOPCM] RECEIVE_CACHE_PROFILE version=1 buffer_ms=%u source=build-profile irq=0\r\n",AUDIO_RECEIVE_CACHE_MS);
#endif
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    osal_printk("[AUDIOPCM] LATE_COMPLETE_POLICY version=1 response_us=%u clock_error_us=%u physical_bound_verified=0 metadata=3 irq=0\r\n",
        WS63_AUDIO_PCM_LATE_RESPONSE_US,WS63_AUDIO_PCM_LATE_CLOCK_ERROR_US);
    osal_printk("[AUDIOPCM] RECEIVE_TRACE_POLICY version=1 ordinary_capacity=2 late_capacity=2 capacity=4 irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PCM_TX_ONLY_FLUSH
    osal_printk("[AUDIOPCM] TX_FLUSH_POLICY version=1 mode=tx-control-ready irq=0\r\n");
#endif
#ifdef WS63_AUDIO_PCM_HOST_HISTORY
    osal_printk("[AUDIOPCM] HOST_HISTORY version=1 points=32 sites=%u irq=0\r\n",WS63_HOST_STAGE_LAST);
#endif
#ifdef WS63_AUDIO_PCM_CORE_SCAN
    osal_printk("[AUDIOPCM] CORE_SCAN version=1 quantum=4 tx_slots=%u rx_slots=%u scope=bounded-slot-state-only irq=0\r\n",AUDIO_TX_SLOTS,AUDIO_RX_SLOTS);
#endif
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
    osal_printk("[AUDIOPCM] BODY_TASK_SERVICE_POLICY version=1 entry=1 post_tx=1 native_budget=1 public=rx-only timers=unchanged scope=task-order-not-air-or-latency-proof irq=0\r\n");
#ifdef WS63_AUDIO_PCM_BODY_DUE_FIRST
    osal_printk("[AUDIOPCM] BODY_DUE_FIRST_POLICY version=1 entry_only=1 native_budget=1 max_passes=2 scope=held-before-ingress-same-guards irq=0\r\n");
#endif
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
    osal_printk("[AUDIOPCM] FORMAT rate_hz=%u bits=%u channels=%u signed=1 endian=LE bytes=%u period_us=%u pcm_1440_session=1 irq=0\r\n",
        format->sample_rate_hz,format->bits,format->channels,format->sdu_bytes,format->interval_us);
#endif
    return AUDIO_OK;
}
static void report_identity(const pcm_endpoint_state *e,const char *prefix)
{
    osal_printk("[%s] SESSION id=%u parent=%u endpoint_scope=session core_stats_scope=lifetime pattern_base=%u irq=0\r\n",prefix,
        e->session,e->parent_generation,e->pattern_base_generation);
}
static void report_bad_pcm(const pcm_endpoint_state *e,const char *prefix)
{
    osal_printk("[%s] BAD_PCM_SCOPE rx=%u consume=%u capacity=2 irq=0\r\n",prefix,e->bad_rx,e->bad_consume);
    for(unsigned lane=0;lane<2;lane++) {
        const bad_pcm_sample *s=&e->bad_samples[lane];if(!s->reason)continue;
        osal_printk("[%s] BAD_PCM lane=%u reason=%u generation=%u id=%u seq=%u status=%u length=%u sampled=%u crc=%08x capture_us=%llu first=",prefix,
            lane,s->reason,s->generation,s->id,s->sequence,s->status,s->length,s->copied,s->crc,(unsigned long long)s->captured);
        for(unsigned i=0;i<s->edge;i++)osal_printk("%02x",s->first[i]);
        osal_printk(" last=");for(unsigned i=0;i<s->edge;i++)osal_printk("%02x",s->last[i]);
        osal_printk(" irq=0\r\n");
    }
}
static void report_stop_tail(const audio_stop_status *tail,const char *prefix,const char *tag)
{
    osal_printk("[%s] %s version=%u generation=%u token=%u policy=%u phase=%u eligible=%u consumed=%u cancel_before=%u cancel_after=%u expired=%u result=%d native_quiet=%u associated=%u clock_valid=%u accepted_us=%llu deadline_us=%llu tx_retired_us=%llu tail_done_us=%llu consume_us=%llu consume_due_us=%llu tardiness_max_us=%llu completed_us=%llu restarted_us=%llu released_us=%llu scope=core-last-stop-not-peer-or-air irq=0\r\n",
        prefix,tag,tail->version,tail->generation,tail->token,tail->policy,tail->phase,tail->eligible,tail->consumed,
        tail->cancel_before,tail->cancel_after,tail->expired,tail->tail_result,tail->native_quiet,tail->channel_associated,tail->clock_valid,
        (unsigned long long)tail->accepted_us,(unsigned long long)tail->drain_deadline_us,
        (unsigned long long)tail->tx_retired_us,(unsigned long long)tail->tail_done_us,
        (unsigned long long)tail->last_consume_us,(unsigned long long)tail->last_consume_due_us,
        (unsigned long long)tail->consume_tardiness_max_us,(unsigned long long)tail->completed_us,
        (unsigned long long)tail->restarted_us,(unsigned long long)tail->released_us);
}
static __attribute__((noinline)) void report_stop_failure(const pcm_stop_failure *s,const char *prefix,const char *tag)
{
    const audio_stop_failure *f=&s->core;
    osal_printk("[%s] %s version=%u result=%d generation=%u token=%u seen=%u overflow=%u reason=%u seq=%u axis_seq=%u period_us=%u have_axis=%u due_valid=%u slot_state=%u quality=%u time_error_us=%u epoch=%u missed=%llu decision_us=%llu poll_us=%llu previous_sink_us=%llu axis_due_us=%llu frame_due_us=%llu arrival_us=%llu reference_us=%llu drain_deadline_us=%llu previous_consume_us=%llu scope=first-core-stop-decision irq=0\r\n",
        prefix,tag,f->version,s->core_result,f->generation,f->token,f->seen,f->overflow,f->reason,
        f->sequence,f->axis_sequence,f->period_us,f->have_axis,f->frame_due_valid,f->slot_state,f->time_quality,
        f->time_error_us,f->schedule_epoch,(unsigned long long)f->missed,(unsigned long long)f->decision_us,
        (unsigned long long)f->poll_us,(unsigned long long)f->previous_sink_us,(unsigned long long)f->axis_due_us,
        (unsigned long long)f->frame_due_us,(unsigned long long)f->arrival_us,(unsigned long long)f->reference_us,
        (unsigned long long)f->drain_deadline_us,(unsigned long long)f->previous_consume_us);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    if(f->seen) {
        osal_printk("[%s] %s_HOST version=1 generation=%u token=%u result=%d captured_us=%llu entered_us=%llu enqueue_begin_us=%llu enqueue_end_us=%llu previous_exit_us=%llu stage_begin_us=%llu wait_begin_us=%llu wait_return_us=%llu post=%u previous_post=%u running=%u stage=%u stage_post=%u wait_sequence=%u scope=stop-completion-snapshot-not-decision irq=0\r\n",
            prefix,tag,f->generation,f->token,s->host_result,(unsigned long long)s->captured_us,
            (unsigned long long)s->host_enter_us,(unsigned long long)s->enqueue_begin_us,(unsigned long long)s->enqueue_end_us,
            (unsigned long long)s->previous_exit_us,(unsigned long long)s->stage_begin_us,(unsigned long long)s->wait_begin_us,
            (unsigned long long)s->wait_return_us,s->post,s->previous_post,s->running,s->stage,s->stage_post,s->wait_sequence);
        osal_printk("[%s] %s_TIMER version=1 generation=%u token=%u result=%d due_us=%llu armed_us=%llu fire_due_us=%llu fire_us=%llu timer_generation=%u timer_token=%u active=%u armed=%u fault=%u fire_generation=%u fire_token=%u scope=stop-completion-last-timer-not-causal irq=0\r\n",
            prefix,tag,f->generation,f->token,s->timer_result,(unsigned long long)s->timer_due_us,(unsigned long long)s->timer_armed_us,
            (unsigned long long)s->fire_due_us,(unsigned long long)s->fire_us,s->timer_generation,s->timer_token,
            s->timer_active,s->timer_armed,s->timer_fault,s->fire_generation,s->fire_token);
    }
#endif
}
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
static void report_stop_trial(const pcm_stop_trial *q,const char *prefix,unsigned index)
{
    const audio_stop_trace *t=&q->trace;
    osal_printk("[%s] CYCLE_STOP_TRACE version=1 index=%u result=%d generation=%u token=%u records=%u eligible=%u consumed=%u cancelled=%u expired=%u fault=%u clock_valid=%u scope=core-slot-outcomes-before-START irq=0\r\n",
        prefix,index,q->capture_result,t->generation,t->token,t->records,t->eligible,t->consumed,t->cancelled,t->expired,t->fault,t->clock_valid);
    for(unsigned i=0;i<t->records && i<AUDIO_RX_SLOTS;i++) {
        const audio_stop_trace_row *s=&q->rows[i];
        osal_printk("[%s] CYCLE_STOP_TRACE_ROW version=1 index=%u generation=%u token=%u slot=%u seq=%u outcome=%u reason=%u due_valid=%u due_us=%llu decision_us=%llu irq=0\r\n",
            prefix,index,t->generation,t->token,i,s->sequence,s->outcome,s->reason,s->due_valid,
            (unsigned long long)s->due_us,(unsigned long long)s->decision_us);
    }
    osal_printk("[%s] CYCLE_STOP_SLOW version=1 index=%u injected=%u generation=%u token=%u seq=%u due_us=%llu entry_us=%llu return_us=%llu configured_us=%u target=%u scope=controlled-task-delay irq=0\r\n",
        prefix,index,q->injected,q->generation,q->token,q->sequence,(unsigned long long)q->due_us,
        (unsigned long long)q->entry_us,(unsigned long long)q->return_us,WS63_AUDIO_PCM_STOP_SLOW_US,WS63_AUDIO_PCM_STOP_SLOW_NODE);
}
#endif
static void report_totals(const pcm_endpoint_state *e,const audio_stats *stats,const char *prefix)
{
    report_stop_tail(&e->stop_status,prefix,"STOP_TAIL");
    report_stop_failure(&e->stop_failure,prefix,"STOP_FAILURE");
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
    ws63_native_work_submission_stats(&submit_report);
    osal_printk("[%s] WORK_SUBMIT_DRAIN version=1 checks=%u cleared=%u preserved=%u empty_wakes=%u rejected=%u source_mask=%u saturated=%u scope=work-lifetime-wake-reasons-not-resources irq=0\r\n",
        prefix,submit_report.checks,submit_report.cleared,submit_report.preserved,submit_report.empty_wakes,
        submit_report.rejected,submit_report.source_mask,submit_report.saturated);
#endif
    audio_result stop_result=audio_backend_stop_snapshot(e->context,&stop_report);
    if(stop_result==AUDIO_OK)
        osal_printk("[%s] STOP_ACCEPT version=1 generation=%u token=%u current_generation=%u state=%u active=%u before_us=%llu after_us=%llu clock_valid=%u scope=core-lifetime-last-stop irq=0\r\n",
            prefix,stop_report.accepted.generation,stop_report.accepted.token,stop_report.current_generation,stop_report.state,
            stop_report.active,(unsigned long long)stop_report.accepted.before_us,(unsigned long long)stop_report.accepted.after_us,stop_report.clock_valid);
    osal_printk("[%s] END node=%u fault=%d submitted=%u skipped=%u rejected=%u received=%u bad=%u duplicate=%u sent=%u tx_error=%u consumed=%u zero=%u irq=%u\r\n",prefix,
        e->node,e->fault,e->submitted,e->skipped,e->rejected,e->received,
        e->bad,e->duplicates,e->sent,e->tx_error,e->consumed,e->zero,e->irq);
    /* Legacy compact counters; full-width RX/TX ledgers follow. */
    osal_printk("[%s] STATS rx_bytes=%u rx_late=%u rx_duplicate=%u rx_reordered=%u rx_overflow=%u tx_used=%u rx_used=%u credits=%u tx_high=%u rx_high=%u verified=%u unverified=%u local_max_us=%u\r\n",prefix,
        (unsigned)stats->rx_bytes,(unsigned)stats->rx_late,(unsigned)stats->rx_duplicate,(unsigned)stats->rx_reordered,(unsigned)stats->rx_overflow,
        stats->tx_used,stats->rx_used,stats->credits,stats->tx_high_water,stats->rx_high_water,(unsigned)stats->latency_verified,
        (unsigned)stats->latency_unverified,(unsigned)stats->local_residence_max_us);
    /* Full-width lifetime consumption, including opportunities skipped before
     * selecting a frame. A small zero count alone cannot prove a continuous
     * sink timeline; this report does not add work to the per-frame callback. */
    osal_printk("[%s] CONSUMPTION consumed=%llu zero=%llu skipped=%llu expired=%llu verified=%llu unverified=%llu local_max_us=%llu calibrated_max_us=%llu scope=core-lifetime irq=0\r\n",prefix,
        (unsigned long long)stats->consumed,(unsigned long long)stats->zero_filled,
        (unsigned long long)stats->consumer_skipped,(unsigned long long)stats->latency_over_deadline,
        (unsigned long long)stats->latency_verified,(unsigned long long)stats->latency_unverified,
        (unsigned long long)stats->local_residence_max_us,(unsigned long long)stats->latency_upper_max_us);
    osal_printk("[%s] RX_DELIVERY_REJECTED version=1 unknown=%llu valid=%llu invalid=%llu incomplete=%llu host_late=%llu scope=public-validity-gate irq=0\r\n",prefix,
        (unsigned long long)stats->rx_delivery_rejected[AUDIO_DELIVERY_UNKNOWN],
        (unsigned long long)stats->rx_delivery_rejected[AUDIO_DELIVERY_VALID],
        (unsigned long long)stats->rx_delivery_rejected[AUDIO_DELIVERY_CONTENT_INVALID],
        (unsigned long long)stats->rx_delivery_rejected[AUDIO_DELIVERY_INCOMPLETE],
        (unsigned long long)stats->rx_delivery_rejected[AUDIO_DELIVERY_HOST_LATE]);
    osal_printk("[%s] RECEIVE_BUDGET version=1 anchors=%llu invalid=%llu expired=%llu bracket_max_us=%llu dispatch_wait_max_us=%llu observations=%llu ignored=%llu advance_us=%llu delay_us=%llu physical_bound_verified=0 irq=0\r\n",prefix,
        (unsigned long long)stats->receive_budget_anchors,(unsigned long long)stats->receive_budget_invalid,
        (unsigned long long)stats->receive_budget_expired,(unsigned long long)stats->receive_bracket_max_us,
        (unsigned long long)stats->receive_dispatch_wait_max_us,(unsigned long long)stats->receive_clock_observations,
        (unsigned long long)stats->receive_clock_ignored,(unsigned long long)stats->receive_clock_advance_us,
        (unsigned long long)stats->receive_clock_delay_us);
#ifdef WS63_AUDIO_PCM_LATE_COMPLETE
    osal_printk("[%s] LATE_COMPLETE_PUBLIC version=1 accepted=%llu dispatched=%llu ingress_expired=%llu refused_before=%llu budget_before=%llu scope=local-policy-not-protocol-success irq=0\r\n",prefix,
        (unsigned long long)stats->late_complete_accepted,(unsigned long long)stats->late_complete_dispatched,
        (unsigned long long)stats->late_complete_expired,(unsigned long long)stats->late_complete_refused_before,
        (unsigned long long)stats->late_complete_budget_before);
    osal_printk("[%s] LATE_COMPLETE_RETIRE version=1 selected=%llu returned=%llu cancel_before=%llu cancel_after=%llu expire_before=%llu expire_after=%llu scope=core-owned-copy-retirement irq=0\r\n",prefix,
        (unsigned long long)stats->late_complete_sink_selected,(unsigned long long)stats->late_complete_sink_returned,
        (unsigned long long)stats->late_complete_cancel_before,(unsigned long long)stats->late_complete_cancel_after,
        (unsigned long long)stats->late_complete_expire_before,(unsigned long long)stats->late_complete_expire_after);
#endif
    osal_printk("[%s] RECEIVE_CACHE version=1 samples=%llu min_us=%llu max_us=%llu over_target=%llu consume_tardiness_max_us=%llu scope=software-completion-not-E2E irq=0\r\n",prefix,
        (unsigned long long)stats->receive_cache_samples,(unsigned long long)stats->receive_cache_min_us,
        (unsigned long long)stats->receive_cache_max_us,(unsigned long long)stats->receive_cache_over_target,
        (unsigned long long)stats->consume_tardiness_max_us);
    osal_printk("[%s] CONSUME_RETURN version=1 samples=%llu invalid=%llu min_us=%llu max_us=%llu over_target=%llu tardiness_max_us=%llu callback_max_us=%llu scope=core-lifetime-software-completion-to-callback-return irq=0\r\n",prefix,
        (unsigned long long)stats->consume_return_samples,(unsigned long long)stats->consume_return_invalid,
        (unsigned long long)stats->consume_return_cache_min_us,(unsigned long long)stats->consume_return_cache_max_us,
        (unsigned long long)stats->consume_return_over_target,(unsigned long long)stats->consume_return_tardiness_max_us,
        (unsigned long long)stats->consume_callback_max_us);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    audio_distribution_report(prefix,"APP_RX_DEVIATION","endpoint-lifetime-content-valid-callback-observation-local-target",
        e->parent_generation,e->rx.generation,0,&e->callback_deviation);
    receive_budget_report(prefix);
#endif
}
static __attribute__((noinline)) void source_alignment_report(const char *prefix,uint32_t parent,
    uint32_t session,unsigned cycle,const pcm_source_alignment *s)
{
    osal_printk("[%s] SOURCE_ALIGNMENT version=1 parent=%u session=%u cycle=%u generation=%u period_us=%u attempts=%u busy=%u missed_origin=%u saturated=%u queried=%u first_before_us=%llu before_us=%llu after_us=%llu producer_us=%llu origin_us=%llu wake_us=%llu deadline_us=%llu query_result=%d decision=%d arm_result=%d scope=latest-query-per-start-local-tcxo irq=0\r\n",
        prefix,parent,session,cycle,s->generation,s->period_us,s->attempts,s->busy,s->missed_origin,
        s->saturated,s->queried,(unsigned long long)s->first_before_us,(unsigned long long)s->before_us,
        (unsigned long long)s->after_us,(unsigned long long)s->producer_us,(unsigned long long)s->origin_us,
        (unsigned long long)s->wake_us,(unsigned long long)s->deadline_us,s->query_result,s->decision,s->arm_result);
}
static void first_failure_report(const char *prefix,const pcm_endpoint_state *e)
{
    if(e->first_failure.result) {
        const audio_core_fault_observation *f=&e->core_fault;
        osal_printk("[%s] CORE_FAULT version=1 parent=%u session=%u read=%d seen=%u generation=%u token=%u origin=%u result=%d state=%u operation=%u clock_valid=%u observed_us=%llu last_rx_us=%llu streaming_since_us=%llu poll_time_us=%llu operation_deadline_us=%llu irq=0\r\n",
            prefix,e->parent_generation,e->session,e->core_fault_result,f->seen,f->generation,f->token,f->origin,f->result,f->state,f->operation,f->clock_valid,
            (unsigned long long)f->observed_us,(unsigned long long)f->last_rx_us,(unsigned long long)f->streaming_since_us,
            (unsigned long long)f->poll_time_us,(unsigned long long)f->operation_deadline_us);
        osal_printk("[%s] CORE_FAULT_RX version=1 parent=%u generation=%u accepted=%llu delivered=%llu highest=%u next=%u tx_used=%u rx_used=%u credits=%u pending=%u dispatched=%u completed=%u polling=%u radio_lost=%u rebuffering=%u have_playout=%u have_highest=%u deadline_expired=%u scope=core-first-fault-pre-cleanup-not-native-or-air irq=0\r\n",
            prefix,e->parent_generation,f->generation,(unsigned long long)f->rx_accepted,(unsigned long long)f->rx_delivered,f->highest_sequence,f->next_sequence,
            f->tx_used,f->rx_used,f->credits,f->pending,f->dispatched,f->completed,f->polling,f->radio_lost,f->rebuffering,f->have_playout,f->have_highest,f->deadline_expired);
    }

    const pcm_first_failure *f=&e->first_failure;
    osal_printk("[%s] FIRST_FAILURE version=1 parent=%u session=%u generation=%u phase=%u line=%u result=%d observed_us=%llu scope=first-owner-task-endpoint-error-source-bound irq=0\r\n",
        prefix,e->parent_generation,e->session,f->generation,f->phase,f->line,f->result,
        (unsigned long long)f->observed_us);
}
#if WS63_AUDIO_PCM_MULTI_CYCLES
static __attribute__((noinline)) void report_cycle_time(const char *prefix,unsigned index)
{
    const pcm_source_run *r=&cycles[index].source_run;
    const pcm_cycle_core *c=&cycles[index].core;
    source_alignment_report(prefix,cycles[index].parent,cycles[index].session,index,&cycles[index].alignment);
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    const audio_pcm_source_status *owner=&cycles[index].source_status;
    osal_printk("[%s] SOURCE_OWNER_CYCLE version=1 index=%u parent=%u generation=%u result=%d lease=%u active=%u busy=%u next=%u attempts=%u generated=%u accepted=%u rejected=%u skipped=%u scope=source-owner-not-native-retirement irq=0\r\n",
        prefix,index,cycles[index].parent,cycles[index].generation,cycles[index].source_status_result,
        owner->lease,owner->active,owner->busy,owner->next,owner->attempts,owner->generated,
        owner->accepted,owner->rejected,owner->skipped);
#endif
#ifdef WS63_AUDIO_PCM_BODY_RESTART
    if(!index)osal_printk("[%s] BODY_RESTART version=1 parent=%u completed=%u expected=2 body_bytes=323 pcm_bytes=320 period_us=10000 scope=retained-ISO-two-media-generations irq=0\r\n",prefix,cycles[index].parent,completed_cycles);
#endif
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
    if(!index) {
        unsigned seen=0;
        for(unsigned i=0;i<PCM_CYCLE_LIMIT;i++)seen+=(retained_seen[i]&1u)+((retained_seen[i]>>1)&1u);
        osal_printk("[%s] RETAINED_SCOPE version=1 capacity=4 seen=%u overflow=%u irq=0\r\n",prefix,seen,retained_overflow);
    }
    for(unsigned point=0;point<2;point++) {
        const ws63_retained_stream_observation *v=&cycles[index].retained[point];
        const ws63_native_tx_checkpoint *t=&v->tx;
        osal_printk("[%s] RETAINED_ID version=1 index=%u point=%u result=%d parent=%u generation=%u native_epoch=%u crypto_epoch=%u rx_epoch=%u acb=%u handle=%u role=%u associated=%u streaming=%u receiving=%u transmitting=%u stopped=%u before_us=%llu after_us=%llu irq=0\r\n",
            prefix,index,point,cycles[index].retained_result[point],v->parent,v->generation,v->native_epoch,
            v->crypto_epoch,v->rx_epoch,v->acb,t->handle,v->role,v->associated,v->streaming,v->receiving,
            v->transmitting,v->stopped,(unsigned long long)v->before_us,(unsigned long long)v->after_us);
        osal_printk("[%s] RETAINED_TX version=1 index=%u point=%u generation=%u submitted=%u programmed=%u collected=%u descriptor=%llu wire=%llu have=%u used=%u paused=%u free=%u queued=%u inflight=%u done=%u index0=%u index1=%u offset0=%u offset1=%u irq=0\r\n",
            prefix,index,point,t->generation,t->submitted,t->programmed,t->collected,
            (unsigned long long)t->descriptor_base,(unsigned long long)t->wire_base,t->have_counter,
            t->counter_used,t->paused,t->free,t->queued,t->inflight,t->done,
            t->index[0],t->index[1],t->offset[0],t->offset[1]);
    }
#endif
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    osal_printk("[%s] CYCLE_START_HANDLER version=1 index=%u parent=%u generation=%u entry_us=%llu stack_before_us=%llu stack_after_us=%llu origin_us=%llu return_us=%llu scope=task-callback-entry-stack-origin-return irq=0\r\n",
        prefix,index,cycles[index].parent,cycles[index].handler.generation,
        (unsigned long long)cycles[index].handler.entry_us,(unsigned long long)cycles[index].handler.stack_before_us,
        (unsigned long long)cycles[index].handler.stack_after_us,(unsigned long long)cycles[index].trace_start,
        (unsigned long long)cycles[index].handler.return_us);
#endif
#ifdef WS63_AUDIO_PCM_TIMED_RESTART
    const ws63_start_observation *a=&cycles[index].start;
    osal_printk("[%s] CYCLE_START version=1 index=%u parent=%u generation=%u token=%u result=%d valid=%u complete=%u saturated=%u clock_errors=%u request_us=%llu first_poll_us=%llu last_poll_us=%llu request_first_us=%llu request_last_us=%llu reject_last_us=%llu response_us=%llu sink_us=%llu source_us=%llu completed_us=%llu polls0=%u polls1=%u polls2=%u gap0_us=%llu gap1_us=%llu gap2_us=%llu attempts=%u rejections=%u scope=coordinator-task-observations-not-wire-arrival irq=0\r\n",
        prefix,index,a->parent,a->generation,a->token,cycles[index].start_result,a->valid,a->complete,a->saturated,a->clock_errors,
        (unsigned long long)a->request_us,(unsigned long long)a->first_poll_us,(unsigned long long)a->last_poll_us,
        (unsigned long long)a->request_first_us,(unsigned long long)a->request_last_us,(unsigned long long)a->reject_last_us,
        (unsigned long long)a->response_us,(unsigned long long)a->sink_us,(unsigned long long)a->source_us,(unsigned long long)a->completed_us,
        a->polls[0],a->polls[1],a->polls[2],(unsigned long long)a->gap_us[0],(unsigned long long)a->gap_us[1],(unsigned long long)a->gap_us[2],a->attempts,a->rejections);
#ifdef WS63_AUDIO_PCM_START_HOLD
    const ws63_start_hold_observation *h=&a->hold;
    osal_printk("[%s] CYCLE_START_HOLD version=1 index=%u parent=%u generation=%u token=%u effective_us=%u ready_us=%llu until_us=%llu deadline_us=%llu polls=%u accepted_before=%llu accepted_after=%llu delivered_before=%llu delivered_after=%llu have_pending=%u first_sequence=%u timer_result=%d timer_generation=%u fire_generation=%u fire_token=%u fire_due_us=%llu fire_us=%llu scope=verified-ready-to-real-completion-task-observations irq=0\r\n",
        prefix,index,a->parent,a->generation,a->token,h->effective_us,
        (unsigned long long)h->ready_us,(unsigned long long)h->until_us,(unsigned long long)h->deadline_us,h->polls,
        (unsigned long long)h->accepted_before,(unsigned long long)h->accepted_after,
        (unsigned long long)h->delivered_before,(unsigned long long)h->delivered_after,
        h->have_pending,h->first_pending_sequence,h->timer_result,h->timer_generation,h->fire_generation,h->fire_token,
        (unsigned long long)h->fire_due_us,(unsigned long long)h->fire_us);
#endif
#endif
#if defined(WS63_AUDIO_PCM_TIMED_RESTART) || defined(WS63_AUDIO_PCM_BODY_RESTART)
    const ws63_stopped_stream_observation *n=&cycles[index].native_stop;
    osal_printk("[%s] CYCLE_NATIVE version=1 index=%u parent=%u generation=%u result=%d native_epoch=%u rx_epoch=%u captured_us=%llu source_valid=%u source_counter=%llu source_observed_us=%llu source_after_us=%llu free=%u queued=%u inflight=%u done=%u paused=%u scope=paused-TX-archived-assembler-ISO-retained irq=0\r\n",
        prefix,index,n->parent,n->generation,cycles[index].native_stop_result,n->native_epoch,n->rx_epoch,
        (unsigned long long)n->captured_us,n->source_valid,(unsigned long long)n->source_counter,
        (unsigned long long)n->source_observed_us,(unsigned long long)n->source_after_us,
        n->capacity.free,n->capacity.queued,n->capacity.inflight,n->capacity.done,n->capacity.paused);
#if defined(WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE) && defined(WS63_AUDIO_PCM_BODY_RESTART)
    const ws63_crypto_identity_progress *identity=&n->identity;
    osal_printk("[%s] CYCLE_IDENTITY version=1 index=%u parent=%u generation=%u result=%d epoch=%u acb=%u handle=%u before_us=%llu after_us=%llu valid=%u tuple_valid=%u installs=%u hits=%u misses=%u rejected=%u clears=%u task=%u isr=%u saturated=%u scope=paused-ISO-counters-not-security irq=0\r\n",
        prefix,index,n->parent,n->generation,n->identity_result,identity->epoch,identity->acb,identity->handle,
        (unsigned long long)identity->before_us,(unsigned long long)identity->after_us,
        identity->valid,identity->tuple_valid,identity->installs,identity->hits,identity->misses,
        identity->rejected,identity->clears,identity->task,identity->isr,identity->saturated);
#endif
    osal_printk("[%s] CYCLE_TRANSPORT version=1 index=%u generation=%u tx_attempts=%u tx_accepted=%u tx_rejected=%u rx_mapped_total=%u clock_errors_total=%u rx_accepted=%llu rx_delivered=%llu rx_expired=%llu rx_cancelled=%llu rx_epochs=%u scope=TX-stream-RX-parent-cumulative irq=0\r\n",
        prefix,index,n->generation,n->tx_attempts,n->tx_accepted,n->tx_rejected,n->rx_mapped_total,n->clock_errors_total,
        (unsigned long long)n->rx_accepted,(unsigned long long)n->rx_delivered,(unsigned long long)n->rx_expired,
        (unsigned long long)n->rx_cancelled,n->rx_epochs);
#ifdef WS63_AUDIO_SOURCE_DISTRIBUTION
    const ws63_source_distribution *sd=&cycles[index].source_distribution;
    osal_printk("[%s] CYCLE_SOURCE_BUDGET version=1 index=%u parent=%u generation=%u result=%d jobs=%u complete=%u partial=%u invalid=%u saturated=%u total_us=%llu scope=due-to-Host-exit-existing-stamps irq=0\r\n",
        prefix,index,sd->parent,sd->generation,cycles[index].source_distribution_result,
        sd->jobs,sd->complete,sd->partial,sd->invalid,sd->saturated,(unsigned long long)sd->sum_job_us);
    for(unsigned phase=0;phase<WS63_SOURCE_PHASES;phase++) {
        const ws63_source_phase_distribution *d=&sd->phase[phase];
        osal_printk("[%s] CYCLE_SOURCE_PHASE version=1 index=%u parent=%u generation=%u phase=%u count=%u sum_us=%llu min_us=%llu max_us=%llu b0=%u b1=%u b2=%u b3=%u b4=%u b5=%u b6=%u b7=%u scope=local-wall-not-CPU-or-IRQ-cause irq=0\r\n",
            prefix,index,sd->parent,sd->generation,phase,sd->complete,(unsigned long long)d->sum_us,
            (unsigned long long)d->minimum_us,(unsigned long long)d->maximum_us,
            d->bins[0],d->bins[1],d->bins[2],d->bins[3],d->bins[4],d->bins[5],d->bins[6],d->bins[7]);
    }
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
    const ws63_auth_source_stats *auth=&cycles[index].auth_source;
    osal_printk("[%s] CYCLE_AUTH_CLAIM version=1 index=%u parent=%u generation=%u result=%d checks=%u blocked=%u empty=%u ready=%u deferred=%u taken=%u calls=%u accepted=%u flushed=%u errors=%u saturated=%u samples=%u irq=0\r\n",
        prefix,index,auth->parent,auth->generation,cycles[index].auth_source_result,auth->checks,
        auth->blocked,auth->empty,auth->ready,auth->deferred,auth->taken,auth->calls,auth->accepted,
        auth->flushed,auth->errors,auth->saturated,auth->samples);
    for(unsigned j=0;j<auth->samples && j<WS63_AUTH_SOURCE_SAMPLES;++j) {
        const ws63_auth_source_sample *x=&auth->sample[j];
        osal_printk("[%s] CYCLE_AUTH_SAMPLE version=1 index=%u parent=%u generation=%u slot=%u post=%u frame=%u ticket=%u due=%llu generated=%llu claimed=%llu submitted=%llu flush=%llu mask=%u result=%d status=%d irq=0\r\n",
            prefix,index,auth->parent,auth->generation,j,x->post,x->frame,x->ticket,
            (unsigned long long)x->due,(unsigned long long)x->generated,(unsigned long long)x->claimed,
            (unsigned long long)x->submitted,(unsigned long long)x->flush,x->mask,x->result,x->status);
    }
#endif
#endif
#ifdef WS63_AUDIO_SOURCE_CORE_ENTRY
    const ws63_source_core_entry *sc=&cycles[index].source_core;
    osal_printk("[%s] CYCLE_CORE_ENTRY version=1 index=%u parent=%u generation=%u result=%d jobs=%u complete=%u partial=%u invalid=%u saturated=%u samples=%u before_sum=%llu before_max=%llu core_sum=%llu core_max=%llu extra_clocks=0 scope=backend-return-core-first-clock-TX-return irq=0\r\n",
        prefix,index,sc->parent,sc->generation,cycles[index].source_core_result,sc->jobs,sc->complete,
        sc->partial,sc->invalid,sc->saturated,sc->samples,(unsigned long long)sc->sum_us[0],
        (unsigned long long)sc->max_us[0],(unsigned long long)sc->sum_us[1],(unsigned long long)sc->max_us[1]);
    for(unsigned j=0;j<sc->samples && j<WS63_SOURCE_JOB_SAMPLES;j++) {
        const ws63_source_core_sample *s=&sc->sample[j];
        osal_printk("[%s] CYCLE_CORE_PREFIX version=1 index=%u parent=%u generation=%u slot=%u source_index=%u ticket=%u post=%u result=%d backend_us=%llu entry_us=%llu return_us=%llu scope=same-source-post-existing-stamps irq=0\r\n",
            prefix,index,sc->parent,sc->generation,j,s->index,s->ticket,s->post,s->result,
            (unsigned long long)s->backend_us,(unsigned long long)s->entry_us,(unsigned long long)s->return_us);
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
        osal_printk("[%s] CYCLE_CORE_DISPATCH version=1 index=%u parent=%u generation=%u slot=%u source_index=%u ticket=%u post=%u dispatch_us=%llu extra_clocks=0 scope=existing-core-dispatch-before-backend irq=0\r\n",
            prefix,index,sc->parent,sc->generation,j,s->index,s->ticket,s->post,
            (unsigned long long)sc->dispatch_us[j]);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_TRACE
        const ws63_source_preclaim *p=&sc->preclaim[j];
        osal_printk("[%s] CYCLE_PRECLAIM version=1 index=%u parent=%u generation=%u slot=%u source_index=%u ticket=%u post=%u used=%u invalid=%u origin_us=%llu security_enter_us=%llu security_leave_us=%llu update_enter_us=%llu update_leave_us=%llu irq=0\r\n",
            prefix,index,sc->parent,sc->generation,j,s->index,s->ticket,s->post,p->used,p->invalid,
            (unsigned long long)p->us[WS63_PRECLAIM_ORIGIN],
            (unsigned long long)p->us[WS63_PRECLAIM_SECURITY_ENTER],
            (unsigned long long)p->us[WS63_PRECLAIM_SECURITY_LEAVE],
            (unsigned long long)p->us[WS63_PRECLAIM_UPDATE_ENTER],
            (unsigned long long)p->us[WS63_PRECLAIM_UPDATE_LEAVE]);
#endif
#ifdef WS63_AUDIO_PCM_PRECLAIM_IRQ
        const ws63_source_preclaim_irq *q=&sc->preclaim_irq[j];
        osal_printk("[%s] CYCLE_PRECLAIM_SCHED version=3 index=%u parent=%u generation=%u slot=%u source_index=%u ticket=%u post=%u start=%d end=%d valid=%u handoff=%u begin_us=%llu end_us=%llu irq_us=%llu away_us=%llu calls=%u switches=%u irq_id=%u handler=%u task=%u irq_begin_us=%llu irq_end_us=%llu task_begin_us=%llu task_end_us=%llu irq=0\r\n",
            prefix,index,sc->parent,sc->generation,j,s->index,s->ticket,s->post,q->start_result,q->end_result,q->valid,q->handoff,
            (unsigned long long)q->begin_us,(unsigned long long)q->end_us,
            (unsigned long long)q->irq_us,(unsigned long long)q->away_us,q->calls,q->switches,q->irq_id,q->handler,q->task,
            (unsigned long long)q->irq_begin_us,(unsigned long long)q->irq_end_us,
            (unsigned long long)q->task_begin_us,(unsigned long long)q->task_end_us);
#endif
    }
#endif
    const ws63_stopped_tx_rejections *tr=&n->tx_rejections;
    osal_printk("[%s] CYCLE_TX_REJECT version=1 index=%u parent=%u generation=%u valid=%u attempts=%u accepted=%u rejected=%u group=%u clock=%u select=%u publish=%u busy=%u credit=%u queue=%u state=%u expired=%u stale=%u security=%u context=%u argument=%u unsupported=%u data=%u resource=%u other=%u clock_sample=%u assigned=%u entry_late=%u clock_late=%u scope=TX-stream-existing-counters irq=0\r\n",
        prefix,index,n->parent,n->generation,tr->valid,n->tx_attempts,n->tx_accepted,n->tx_rejected,
        tr->stage[WS63_REJECT_GROUP],tr->stage[WS63_REJECT_CLOCK],tr->stage[WS63_REJECT_SELECT],tr->stage[WS63_REJECT_PUBLISH],
        tr->code[WS63_REJECT_BUSY],tr->code[WS63_REJECT_CREDIT],tr->code[WS63_REJECT_QUEUE],tr->code[WS63_REJECT_STATE],
        tr->code[WS63_REJECT_EXPIRED],tr->code[WS63_REJECT_STALE],tr->code[WS63_REJECT_SECURITY],tr->code[WS63_REJECT_CONTEXT],
        tr->code[WS63_REJECT_ARGUMENT],tr->code[WS63_REJECT_UNSUPPORTED],tr->code[WS63_REJECT_DATA],tr->code[WS63_REJECT_RESOURCE],
        tr->code[WS63_REJECT_OTHER],tr->code[WS63_REJECT_CLOCK_SAMPLE],tr->assigned,tr->entry_late,tr->clock_late);
#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
    const ws63_tx_cutoff_snapshot *cut=&n->cutoff_total;
    const ws63_tx_cutoff_points *points=&cut->points;
    osal_printk("[%s] CYCLE_TX_CUTOFF version=1 index=%u parent=%u generation=%u epoch=%u result=%d "
        "receipt=%u before_copy=%u after_copy=%u publication=%u input_enter=%u input_exit=%u "
        "native_enter=%u locked=%u eligible=%u unknown=%u saturated=%u scope=paused-owner-totals irq=0\r\n",
        prefix,index,n->parent,n->generation,n->native_epoch,(int)n->cutoff_result,cut->receipt,cut->before_copy,
        cut->after_copy,cut->publication,points->input_enter,points->input_exit,points->native_enter,
        points->locked,points->eligible,points->unknown,cut->saturated);
#endif
#define CYCLE_CAUSE_ARG(name) ,(unsigned long long)n->causes.name
    osal_printk("[%s] CYCLE_PERIODIC version=1 index=%u generation=%u push_attempts=%llu push_accepted=%llu push_late=%llu push_full=%llu push_invalid=%llu push_duplicate=%llu push_stale=%llu push_clock=%llu push_other=%llu dispatches=%llu dispatch_valid=%llu dispatch_invalid=%llu dispatch_incomplete=%llu dispatch_late=%llu scope=parent-archived-causes irq=0\r\n",
        prefix,index,n->generation AUDIO_PERIODIC_CAUSE_FIELDS(CYCLE_CAUSE_ARG));
#undef CYCLE_CAUSE_ARG
#endif
    osal_printk("[%s] CYCLE_TIME version=2 index=%u parent=%u session=%u generation=%u request_us=%llu start_us=%llu end_us=%llu period_us=%u bytes=%u valid=%u frozen=%u scope=accepted-request-to-completed-STOP-local irq=0\r\n",
        prefix,index,cycles[index].parent,cycles[index].session,cycles[index].generation,
        (unsigned long long)cycles[index].request_us,(unsigned long long)cycles[index].trace_start,(unsigned long long)cycles[index].end,
        cycles[index].period_us,cycles[index].bytes,c->valid,c->frozen);
    osal_printk("[%s] CYCLE_SOURCE version=2 index=%u generation=%u generated=%u first_index=%u last_index=%u first_us=%llu last_us=%llu stop_observed_us=%llu stop_kind=%u clock_errors=%u scope=actual-generation-completion-local irq=0\r\n",
        prefix,index,r->generation,r->generated,r->first_index,r->last_index,
        (unsigned long long)r->first_us,(unsigned long long)r->last_us,
        (unsigned long long)r->stop_observed_us,r->stop_kind,r->clock_errors);
    osal_printk("[%s] CYCLE_RX version=2 index=%u generation=%u accepted=%llu delivered=%llu consumed=%llu cancel_before=%llu cancel_after=%llu expire_before=%llu expire_after=%llu zero=%llu skipped=%llu returned=%llu return_invalid=%llu return_over_target=%llu scope=per-stream-core-delta irq=0\r\n",
        prefix,index,cycles[index].generation,(unsigned long long)c->rx_accepted,(unsigned long long)c->rx_delivered,
        (unsigned long long)c->consumed,(unsigned long long)c->rx_cancel_before,(unsigned long long)c->rx_cancel_after,
        (unsigned long long)c->rx_expire_before,(unsigned long long)c->rx_expire_after,
        (unsigned long long)c->zero_filled,(unsigned long long)c->consumer_skipped,
        (unsigned long long)c->consume_return_samples,(unsigned long long)c->consume_return_invalid,
        (unsigned long long)c->consume_return_over_target);
    osal_printk("[%s] CYCLE_REJECT version=2 index=%u generation=%u unknown=%llu valid=%llu content_invalid=%llu incomplete=%llu host_late=%llu scope=public-validity-gate-not-RF-loss irq=0\r\n",
        prefix,index,cycles[index].generation,(unsigned long long)c->rejected[AUDIO_DELIVERY_UNKNOWN],
        (unsigned long long)c->rejected[AUDIO_DELIVERY_VALID],(unsigned long long)c->rejected[AUDIO_DELIVERY_CONTENT_INVALID],
        (unsigned long long)c->rejected[AUDIO_DELIVERY_INCOMPLETE],(unsigned long long)c->rejected[AUDIO_DELIVERY_HOST_LATE]);
    osal_printk("[%s] CYCLE_LATE version=2 index=%u generation=%u accepted=%llu dispatched=%llu selected=%llu returned=%llu cancel_before=%llu cancel_after=%llu expire_before=%llu expire_after=%llu scope=per-stream-owned-v3-retirement irq=0\r\n",
        prefix,index,cycles[index].generation,(unsigned long long)c->late_complete_accepted,
        (unsigned long long)c->late_complete_dispatched,(unsigned long long)c->late_complete_sink_selected,
        (unsigned long long)c->late_complete_sink_returned,(unsigned long long)c->late_complete_cancel_before,
        (unsigned long long)c->late_complete_cancel_after,(unsigned long long)c->late_complete_expire_before,
        (unsigned long long)c->late_complete_expire_after);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
    const pcm_pending_rx *pending=&cycles[index].pending_rx;
    osal_printk("[%s] CYCLE_PENDING_RX version=2 index=%u parent=%u generation=%u queries=%u eligible=%u empty=%u arm_requests=%u due_passes=%u guard_busy=%u errors=%u first_arm_return_us=%llu first_due_us=%llu scope=accepted-START-native-RX-wake-not-completion irq=0\r\n",
        prefix,index,cycles[index].parent,pending->generation,pending->queries,pending->eligible,pending->empty,
        pending->arm_requests,pending->due_passes,pending->guard_busy,pending->errors,
        (unsigned long long)pending->first_arm_return_us,(unsigned long long)pending->first_due_us);
#endif
    audio_distribution_report(prefix,"CYCLE_APP_DEVIATION","per-stream-content-valid-callback-local-target",
        cycles[index].parent,cycles[index].generation,0,&cycles[index].callback_deviation);
#endif
}
#endif
static void report_full(const pcm_endpoint_state *e,const audio_stats *stats,
    const ws63_native_deadline_stats *d,audio_state state,uint64_t captured,const char *prefix)
{
    osal_printk("[%s] PLAYOUT_WAKE version=1 source=1 playout=1 irq=0\r\n",prefix);
    if(e->stop_requested)
        osal_printk("[%s] APP_STOP_RESULT started_us=%llu finished_us=%llu submitted_at_request=%u submitted_final=%u state=%u fault=%d irq=0\r\n",prefix,
            (unsigned long long)(e->stop_due-2000000u),
            (unsigned long long)(e->stop_finished?e->stop_finished:captured),
            e->stop_submitted,e->submitted,state,e->fault);
    report_identity(e,prefix);
    report_bad_pcm(e,prefix);
#ifdef WS63_AUDIO_PCM_RX_TASK_DISPATCH
    osal_printk("[%s] RX_TASK_DISPATCH version=1 parent=%u generation=%u first_generation=%u last_generation=%u calls=%llu runs=%llu delivered=%llu busy=%llu state=%llu stale=%llu context=%llu errors=%llu max_us=%llu scope=core-lifetime-task-owned-rx-only irq=0\r\n",prefix,
        e->parent_generation,e->rx.generation,stats->rx_task_first_generation,stats->rx_task_last_generation,
        (unsigned long long)stats->rx_task_calls,(unsigned long long)stats->rx_task_runs,
        (unsigned long long)stats->rx_task_delivered,(unsigned long long)stats->rx_task_busy,
        (unsigned long long)stats->rx_task_state,(unsigned long long)stats->rx_task_stale,
        (unsigned long long)stats->rx_task_context,(unsigned long long)stats->rx_task_errors,
        (unsigned long long)stats->rx_task_max_us);
#endif
#ifdef WS63_AUDIO_PCM_DUE_SERVICE
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    for(unsigned i=0;i<2;i++) {
        const pcm_due_stats *checkpoint=&e->control_due[i];
        osal_printk("[%s] CONTROL_DUE version=1 generation=%u boundary=%u checks=%u runs=%u busy=%u errors=%u max_us=%llu scope=guarded-held-rx-no-rearm irq=0\r\n",
            prefix,e->trace_generation,i,checkpoint->checks,checkpoint->runs,checkpoint->busy,checkpoint->errors,(unsigned long long)checkpoint->maximum_us);
    }
#endif
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
    osal_printk("[%s] DUE_BEFORE_SOURCE version=1 generation=%u checks=%u runs=%u busy=%u errors=%u max_us=%llu irq=0\r\n",
        prefix,e->trace_generation,e->before_due.checks,e->before_due.runs,e->before_due.busy,e->before_due.errors,
        (unsigned long long)e->before_due.maximum_us);
#endif
    osal_printk("[%s] DUE_SERVICE generation=%u checks=%u runs=%u busy=%u errors=%u max_us=%llu stage=%u irq=0\r\n",
        prefix,e->trace_generation,e->due.checks,e->due.runs,e->due.busy,e->due.errors,(unsigned long long)e->due.maximum_us,(unsigned)WS63_AUDIO_PCM_DUE_ENTRY);
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
    osal_printk("[%s] DUE_AFTER_SOURCE version=1 generation=%u calls=%u checks=%u runs=%u busy=%u errors=%u max_us=%llu total_max_us=%llu rearms=%u cancels=%u alignment_waits=%u irq=0\r\n",
        prefix,e->trace_generation,e->after_calls,e->after_due.checks,e->after_due.runs,e->after_due.busy,
        e->after_due.errors,(unsigned long long)e->after_due.maximum_us,(unsigned long long)e->after_maximum_us,
        e->after_rearms,e->after_cancels,e->after_alignment_waits);
#endif
#endif
    osal_printk("[%s] PLAYOUT_CLOCK observations=%llu ignored=%llu advance_us=%llu delay_us=%llu scope=local-phase-only irq=0\r\n",prefix,
        (unsigned long long)stats->playout_observations,(unsigned long long)stats->playout_ignored,
        (unsigned long long)stats->playout_advance_us,(unsigned long long)stats->playout_delay_us);
    osal_printk("[%s] PLAYOUT_REJECT age=%llu order=%llu gap=%llu spacing=%llu cursor=%llu phase=%llu bounds=%llu argument=%llu scope=local-phase-only irq=0\r\n",prefix,
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_AGE],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_ORDER],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_GAP],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_SPACING],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_CURSOR],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_PHASE],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_BOUNDS],
        (unsigned long long)stats->playout_reject[AUDIO_PLAYOUT_ARGUMENT]);
#if WS63_AUDIO_PCM_MULTI_CYCLES
    for(unsigned c=0;c<completed_cycles && c<PCM_CYCLE_LIMIT;c++) {
        report_cycle_time(prefix,c);
        report_stop_tail(&cycles[c].stop_status,prefix,"CYCLE_STOP_TAIL");
        report_stop_failure(&cycles[c].stop_failure,prefix,"CYCLE_STOP_FAILURE");
#ifdef WS63_AUDIO_PCM_STOP_SLOW_NODE
        report_stop_trial(&cycles[c].stop_trial,prefix,c);
#endif
#if WS63_AUDIO_PCM_RECONFIGURE
        osal_printk("[%s] CYCLE_WINDOW index=%u generation=%u start_us=%llu end_us=%llu period_us=%u bytes=%u irq=0\r\n",
            prefix,c,cycles[c].generation,(unsigned long long)cycles[c].trace_start,
            (unsigned long long)cycles[c].end,cycles[c].period_us,cycles[c].bytes);
#endif
        osal_printk("[%s] CYCLE index=%u generation=%u origin_us=%llu end_us=%llu submitted=%u received=%u consumed=%u tx_error=%u bad=%u duplicate=%u zero=%u skipped=%u rejected=%u accepted=%llu delivered=%llu cancel_before=%llu cancel_after=%llu tx_used=%u rx_used=%u credits=%u samples=%u irq=%u\r\n",prefix,
            c,cycles[c].generation,(unsigned long long)cycles[c].origin,(unsigned long long)cycles[c].end,
            cycles[c].submitted,cycles[c].received,cycles[c].consumed,cycles[c].tx_error,cycles[c].bad,
            cycles[c].duplicates,cycles[c].zero,cycles[c].skipped,cycles[c].rejected,
            (unsigned long long)cycles[c].accepted,(unsigned long long)cycles[c].delivered,
            (unsigned long long)cycles[c].cancel_before,(unsigned long long)cycles[c].cancel_after,
            cycles[c].tx_used,cycles[c].rx_used,cycles[c].credits,cycles[c].sample_count,e->irq);
        for(unsigned i=0;i<cycles[c].sample_count;i++)
            osal_printk("[%s] CYCLE_SAMPLE cycle=%u generation=%u seq=%u frame=%u crc=%08x capture_us=%llu irq=%u\r\n",prefix,
                c,cycles[c].samples[i].generation,cycles[c].samples[i].sequence,cycles[c].samples[i].frame,
                cycles[c].samples[i].crc,(unsigned long long)cycles[c].samples[i].captured,e->irq);
    }
#endif
    osal_printk("[%s] TRACE generation=%u origin_us=%llu end_us=%llu samples=%u sync_count=%u sync_records=%u scope=local-callback-capture irq=0\r\n",prefix,
        e->trace_generation,(unsigned long long)e->trace_start,(unsigned long long)e->trace_end,
        e->sample_count,e->sync_count,e->sync_count<8?e->sync_count:8);
    for(unsigned i=0;i<e->sample_count;i++)
        osal_printk("[%s] SAMPLE seq=%u frame=%u bytes=%u crc=%08x quality=%u capture_us=%llu generation=%u irq=0\r\n",prefix,
            e->samples[i].sequence,e->samples[i].frame,e->samples[i].length,e->samples[i].crc,
            e->samples[i].quality,(unsigned long long)e->samples[i].captured,e->samples[i].generation);
    for(unsigned i=0;i<e->sync_count && i<8;i++) {
        const audio_event *event=&e->sync[i].event;
        osal_printk("[%s] SYNC_CAPTURE sample=%u type=%u op=%u result=%d state=%u sync=%u generation=%u capture_us=%llu irq=0\r\n",prefix,
            e->sync[i].ordinal,event->type,event->operation,event->result,event->state,event->sync,event->generation,
            (unsigned long long)e->sync[i].captured);
    }
    report_totals(e,stats,prefix);
    osal_printk("[%s] RX_PUBLIC ingress=%llu accepted=%llu delivered=%llu consumed=%llu reject_state=%llu reject_stale=%llu reject_invalid=%llu reject_late=%llu reject_duplicate=%llu reject_full=%llu cancel_before=%llu cancel_after=%llu expire_before=%llu expire_after=%llu used=%u irq=%u\r\n",prefix,
        (unsigned long long)stats->rx_ingress,(unsigned long long)stats->rx_accepted,(unsigned long long)stats->rx_delivered,
        (unsigned long long)stats->consumed,(unsigned long long)stats->rx_reject_state,(unsigned long long)stats->rx_reject_stale,
        (unsigned long long)stats->rx_reject_invalid,(unsigned long long)stats->rx_reject_late,(unsigned long long)stats->rx_reject_duplicate,
        (unsigned long long)stats->rx_reject_full,(unsigned long long)stats->rx_cancel_before,(unsigned long long)stats->rx_cancel_after,
        (unsigned long long)stats->rx_expire_before,(unsigned long long)stats->rx_expire_after,stats->rx_used,e->irq);
    osal_printk("[%s] RX_STATE_REJECT total=%llu fault=%llu radio_lost=%llu stopping=%llu ready=%llu other=%llu irq=%u\r\n",prefix,
        (unsigned long long)stats->rx_reject_state,(unsigned long long)stats->rx_state_fault,
        (unsigned long long)stats->rx_state_radio_lost,(unsigned long long)stats->rx_state_stopping,
        (unsigned long long)stats->rx_state_ready,(unsigned long long)stats->rx_state_other,e->irq);
    osal_printk("[%s] SOURCE_STOP gates=%u irq=%u\r\n",prefix,e->source_stop_gates,e->irq);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
    osal_printk("[%s] PREPARED_TX_ORDER version=1 parent=%u checks=%u preferred=%u gated=%u receive_urgent=%u sink_urgent=%u unknown=%u clock_invalid=%u saturated=%u samples=%u capacity=4 omitted=%u lead_us=%u scope=endpoint-lifetime-order-hint irq=0\r\n",
        prefix,e->parent_generation,e->tx_order.checks,e->tx_order.preferred,e->tx_order.gated,
        e->tx_order.receive_urgent,e->tx_order.sink_urgent,e->tx_order.unknown,e->tx_order.clock_invalid,
        e->tx_order.saturated,e->tx_order.used,e->tx_order.preferred-e->tx_order.used,
        AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US);
    for(unsigned i=0;i<e->tx_order.used;i++)
        osal_printk("[%s] PREPARED_TX_POINT version=1 slot=%u parent=%u generation=%u ticket=%u now_us=%llu receive_us=%llu sink_us=%llu irq=0\r\n",
            prefix,i,e->parent_generation,e->tx_order.sample[i].generation,e->tx_order.sample[i].ticket,
            (unsigned long long)e->tx_order.sample[i].now,(unsigned long long)e->tx_order.sample[i].receive,
            (unsigned long long)e->tx_order.sample[i].sink);
#endif
    unsigned produced=e->relay_produced,pending=e->relay_pending,saturated=e->relay_saturated;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(e==&endpoint && source_attempt.pending) {
        pending=1;
        if(produced==UINT32_MAX)saturated=1;else ++produced;
    }
#endif
    osal_printk("[%s] RELAY_SOURCE_SCOPE version=1 parent=%u generation=%u produced=%u pending=%u deferred_host=%u running=%u saturated=%u owner=existing-relay-slot scope=endpoint-lifetime irq=0\r\n",
        prefix,e->parent_generation,e->tx.generation,produced,pending,e->relay_deferred,e->relay_running,saturated);
    const pcm_source_due_trace *sd=&e->source_due;
    osal_printk("[%s] SOURCE_DUE_SCOPE version=1 parent=%u checks=%u pre_origin=%u closed=%u not_due=%u due=%u unclassified=%u allowed=%u deferred=%u other=%u dirty_only=%u host_only=%u both=%u episodes=%u attempted=%u skipped=%u cancelled=%u active=%u invalid=%u saturated=%u scope=endpoint-lifetime irq=0\r\n",
        prefix,e->parent_generation,sd->checks,sd->pre_origin,sd->closed,sd->not_due,sd->due,sd->unclassified,
        sd->allowed,sd->deferred,sd->other,sd->dirty_only,sd->host_only,sd->both,sd->episodes,
        sd->attempted,sd->skipped,sd->cancelled,sd->wait.queries!=0,sd->invalid,sd->saturated);
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
    osal_printk("[%s] INTERNAL_HANDOFF_POLICY version=1 parent=%u own_reason=%u urgent_mask=24 allowed_due=%u irq=0\r\n",
        prefix,e->parent_generation,WS63_WORK_INTERNAL_CONTROL_REASON,sd->internal_allowed);
#endif
#endif
    osal_printk("[%s] TX_REJECT credit=%u full=%u state=%u busy=%u expired=%u irq=%u\r\n",prefix,
        e->reject_credit,e->reject_full,e->reject_state,e->reject_busy,
        e->reject_expired,e->irq);
    osal_printk("[%s] SOURCE_REJECT_SCOPE records=%u rejected=%u capacity=8 irq=0\r\n",prefix,e->source_reject_count,e->rejected);
    osal_printk("[%s] SOURCE_CREDIT generation=%u polls=%u checks=%u collected=%u restored=%u errors=%u scope=latest-stream irq=0\r\n",prefix,
        e->tx.generation,e->credit_polls,e->credit_checks,e->credit_collected,e->credit_restored,e->credit_errors);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    osal_printk("[%s] SOURCE_HOST_CREDIT version=1 parent=%u generation=%u checks=%u collected=%u restored=%u errors=%u scope=endpoint-lifetime irq=0\r\n",prefix,
        e->parent_generation,e->tx.generation,e->host_source_credit.checks,e->host_source_credit.collected,
        e->host_source_credit.restored,e->host_source_credit.errors);
#endif
    for(unsigned i=0;i<e->source_reject_count;i++) {
        const source_reject_sample *s=&e->source_rejects[i];
        osal_printk("[%s] SOURCE_REJECT slot=%u generation=%u index=%u period_us=%u result=%d generated_us=%llu attempted_us=%llu observed_us=%llu tx_used=%u credits=%u reference_result=%d producer_us=%llu due_us=%llu irq=0\r\n",
            prefix,i,s->generation,s->index,s->period,s->result,(unsigned long long)s->generated,
            (unsigned long long)s->attempted,(unsigned long long)s->observed,s->used,s->credits,
            s->reference_result,(unsigned long long)s->producer,(unsigned long long)s->due);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        osal_printk("[%s] RELAY_REJECT_PLAN version=1 slot=%u parent=%u generation=%u index=%u generated_us=%llu result=%d planned_us=%llu irq=0\r\n",
            prefix,i,e->parent_generation,s->generation,s->index,(unsigned long long)s->generated,
            s->result,(unsigned long long)s->planned_us);
#endif
    }
    osal_printk("[%s] TX_OUTCOME completed=%u unconfirmed=%u expired=%u cancelled=%u failed=%u irq=%u\r\n",prefix,
        (unsigned)stats->tx_completed,(unsigned)stats->tx_unconfirmed,(unsigned)stats->tx_expired,
        (unsigned)stats->tx_cancelled,(unsigned)stats->tx_failed,e->irq);
    osal_printk("[%s] TX_PUBLIC_DELAY samples=%llu invalid=%llu sum_us=%llu max_us=%llu scope=local-tcxo irq=%u\r\n",prefix,
        (unsigned long long)stats->tx_dispatch_samples,(unsigned long long)stats->tx_dispatch_invalid,
        (unsigned long long)stats->tx_dispatch_sum_us,(unsigned long long)stats->tx_dispatch_max_us,e->irq);
    osal_printk("[%s] SOURCE_TIMING polls=%u attempts=%u skip_events=%u records=%u gap_max_us=%llu phase_sum_us=%llu phase_max_us=%llu scope=local-tcxo irq=%u\r\n",prefix,
        e->source_polls,e->source_attempts,e->skip_events,e->skip_records,
        (unsigned long long)e->poll_gap_max,(unsigned long long)e->phase_sum,
        (unsigned long long)e->phase_max,e->irq);
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
    osal_printk("[%s] SOURCE_PRIORITY version=1 parent=%u session=%u generation=%u checks=%u runs=%u gated=%u query_errors=%u poll_errors=%u saturated=%u once_per_host=1 scope=endpoint-calls-not-SDUs irq=0\r\n",prefix,
        e->parent_generation,e->session,e->source_run.generation,e->priority.checks,e->priority.runs,
        e->priority.gated,e->priority.query_errors,e->priority.poll_errors,e->priority.saturated);
#endif
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    osal_printk("[%s] SOURCE_ARM_DEFER version=1 parent=%u generation=%u deferred=%u settled=%u cancelled=%u invalid=%u saturated=%u pending=%u before_flush=%u scope=endpoint-lifetime-next-wake-only irq=0\r\n",
        prefix,e->parent_generation,e->tx.generation,e->arm_defer.deferred,e->arm_defer.settled,e->arm_defer.cancelled,
        e->arm_defer.invalid,e->arm_defer.saturated,e->arm_defer.pending,e->arm_defer.before_flush);
#endif
#ifdef WS63_AUDIO_PCM_POST_FLUSH_REARM
    osal_printk("[%s] POST_FLUSH_REARM version=1 parent=%u generation=%u checks=%u gated=%u accepted=%u errors=%u saturated=%u scope=absolute-minimum-not-delivery irq=0\r\n",prefix,
        e->parent_generation,e->source_run.generation,e->post_flush.checks,e->post_flush.gated,
        e->post_flush.accepted,e->post_flush.errors,e->post_flush.saturated);
#ifdef WS63_PCM_HELD_REARM
    osal_printk("[%s] POST_FLUSH_HELD_RX version=1 parent=%u generation=%u passes=%u scope=held-rx-before-absolute-rearm irq=0\r\n",prefix,
        e->parent_generation,e->source_run.generation,e->post_flush.held_runs);
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    osal_printk("[%s] POST_FLUSH_TIMER version=1 parent=%u generation=%u earlier=%u other=%u snapshot_errors=%u records=%u omitted=%u capacity=4 scope=metadata-not-fire irq=0\r\n",prefix,
        e->parent_generation,e->source_run.generation,e->post_flush.earlier,e->post_flush.other,
        e->post_flush.snapshot_errors,e->post_flush.records,e->post_flush.omitted);
    for(unsigned i=0;i<e->post_flush.records;i++)
        osal_printk("[%s] POST_FLUSH_EARLIER version=1 parent=%u slot=%u generation=%u next=%u before_token=%u after_token=%u before_due_us=%llu after_due_us=%llu source_due_us=%llu irq=0\r\n",prefix,
            e->parent_generation,i,e->post_flush.rows[i].generation,e->post_flush.rows[i].next,
            e->post_flush.rows[i].before_token,e->post_flush.rows[i].after_token,
            (unsigned long long)e->post_flush.rows[i].before_due,(unsigned long long)e->post_flush.rows[i].after_due,
            (unsigned long long)e->post_flush.rows[i].source_due);
#endif
#endif
    for(unsigned i=0;i<e->source_sample_count;i++) {
        osal_printk("[%s] SOURCE_SAMPLE slot=%u generation=%u ticket=%u index=%u generated_us=%llu before_us=%llu accepted_us=%llu irq=0\r\n",prefix,
            i,e->tx.generation,e->source_samples[i].ticket,e->source_samples[i].index,
            (unsigned long long)e->source_samples[i].generated,(unsigned long long)e->source_samples[i].before,
            (unsigned long long)e->source_samples[i].accepted);
        osal_printk("[%s] SOURCE_SCHEDULE slot=%u generation=%u ticket=%u index=%u scheduled_us=%llu generated_us=%llu deadline_us=%llu irq=0\r\n",
            prefix,i,e->tx.generation,e->source_samples[i].ticket,e->source_samples[i].index,
            (unsigned long long)e->source_samples[i].scheduled,(unsigned long long)e->source_samples[i].generated,
            (unsigned long long)e->source_samples[i].deadline);
    }
    osal_printk("[%s] SOURCE_ORIGIN generation=%u producer_us=%llu origin_us=%llu pending=%u waiting=%u period_us=%u lead_us=%u irq=0\r\n",prefix,
        e->tx.generation,(unsigned long long)e->source_producer_us,
        (unsigned long long)e->origin,e->source_alignment_pending,e->source_origin_wait,e->format.interval_us,
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
        0u); /* radio collection phase, not the legacy producer half-period */
#else
        ws63_pcm_source_lead_us(e->format.interval_us));
#endif
    const pcm_source_run *run=&e->source_run;
    source_alignment_report(prefix,e->parent_generation,e->session,UINT32_MAX,&e->alignment);
    first_failure_report(prefix,e);
    osal_printk("[%s] SOURCE_RUN version=1 parent=%u generation=%u generated=%u first_index=%u last_index=%u first_us=%llu last_us=%llu stop_observed_us=%llu stop_kind=%u clock_errors=%u scope=last-source-stream-actual-completion irq=0\r\n",prefix,
        e->parent_generation,run->generation,run->generated,run->first_index,run->last_index,
        (unsigned long long)run->first_us,(unsigned long long)run->last_us,
        (unsigned long long)run->stop_observed_us,run->stop_kind,run->clock_errors);
    for(unsigned i=0;i<e->skip_records;i++) {
        osal_printk("[%s] SOURCE_SKIP sample=%u index=%u missed=%u elapsed_us=%llu gap_us=%llu irq=%u\r\n",prefix,
            i,e->skip[i].index,e->skip[i].missed,(unsigned long long)e->skip[i].elapsed,
            (unsigned long long)e->skip[i].gap,e->irq);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        const pcm_source_skip *s=&e->skip[i];const pcm_source_wait *w=&s->wait;
        osal_printk("[%s] SOURCE_SKIP_ID version=1 sample=%u parent=%u generation=%u period_us=%u origin_us=%llu observed_us=%llu next=%u index=%u queries=%u first_us=%llu last_us=%llu first_reasons=%u last_reasons=%u first_host_due_us=%llu last_host_due_us=%llu irq=0\r\n",
            prefix,i,e->parent_generation,s->generation,s->period,(unsigned long long)s->origin,
            (unsigned long long)s->observed,s->next,s->index,w->queries,
            (unsigned long long)w->first_us,(unsigned long long)w->last_us,w->first_reasons,w->last_reasons,
            (unsigned long long)w->first_host_due,(unsigned long long)w->last_host_due);
#endif
    }
    osal_printk("[%s] DEADLINE arms=%u fired=%u cancelled=%u stale=%u errors=%u early=%u allocated=%u active=%u armed=%u generation=%u late_max_us=%llu irq=%u\r\n",prefix,
        d->arms,d->fired,d->cancelled,d->stale,d->errors,d->early,d->allocated,d->active,d->armed,d->generation,
        (unsigned long long)d->late_max_us,e->irq);
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
#ifdef WS63_AUDIO_PCM_RX_ENTRY
    osal_printk("[%s] DEADLINE_RX_ENTRY version=1 arms=%u host_arms=%u irq=%u splits=%u host_only=%u full_calls=%u full_poll=%u full_due=%u earlier=%u retry=%u\r\n",
        prefix,d->rx_entry_arms,d->arms,e->irq,d->rx_entry_splits,d->rx_entry_host_only,d->rx_full_calls,d->rx_full_arms,
        d->rx_full_due,d->rx_earlier,d->rx_retry_arms);
#endif
    ws63_native_deadline_stats source;
    ws63_native_deadline_get_source_stats(&source);
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    osal_printk("[%s] DEADLINE_SOURCE version=3 arms=%u fired=%u cancelled=%u stale=%u errors=%u early=%u allocated=%u active=%u armed=%u generation=%u late_max_us=%llu repeat_skipped=%u cadence_arms=%u irq=%u\r\n",
        prefix,source.arms,source.fired,source.cancelled,source.stale,source.errors,source.early,
        source.allocated,source.active,source.armed,source.generation,(unsigned long long)source.late_max_us,
        source.repeat_skipped,source.cadence_arms,e->irq);
    osal_printk("[%s] DEADLINE_SHARED_SOURCE version=1 fired=%u host_fired=%u irq=%u\r\n",
        prefix,d->shared_source_fired,d->fired,e->irq);
#ifdef WS63_AUDIO_PCM_HOST_STAGES
    ws63_source_irq_custody custody;
    audio_result custody_result=ws63_native_work_source_irq_custody(&custody);
    if(custody_result==AUDIO_OK) {
        osal_printk("[%s] SOURCE_IRQ_CUSTODY version=1 result=0 free=%u producing=%u in_flight=%u early=%u invalid=%u saturated=%u stage_version=%u scope=independent-timer-lifetime irq=0\r\n",
            prefix,custody.free,custody.producing,custody.in_flight,custody.early,custody.invalid,
            custody.saturated,WS63_HOST_STAGE_VERSION);
        for(unsigned i=0;i<=WS63_HOST_STAGE_LAST;i++)
            if(custody.stage[i])osal_printk("[%s] SOURCE_IRQ_STAGE stage=%u fired=%u irq=0\r\n",prefix,i,custody.stage[i]);
    } else osal_printk("[%s] SOURCE_IRQ_CUSTODY version=1 result=%d irq=0\r\n",prefix,custody_result);
#endif
#else
    osal_printk("[%s] DEADLINE_SOURCE version=1 arms=%u fired=%u cancelled=%u stale=%u errors=%u early=%u allocated=%u active=%u armed=%u generation=%u late_max_us=%llu irq=%u\r\n",
        prefix,source.arms,source.fired,source.cancelled,source.stale,source.errors,source.early,
        source.allocated,source.active,source.armed,source.generation,(unsigned long long)source.late_max_us,e->irq);
#endif
#endif
}
static __attribute__((noinline)) void report_playout_samples(void)
{
    /* Final owner-task report only, never add a live context pointer to the
     * deferred retirement snapshots. First-per-reason samples span the core
     * lifetime and carry their own original stream generation. */
    unsigned count=0,errors=0;
    for(unsigned i=0;i<AUDIO_PLAYOUT_REJECT_COUNT;i++) {
        audio_playout_reject_sample s;
        audio_result r=audio_backend_playout_sample(endpoint.context,i,&s);
        if(r==AUDIO_E_BUSY)continue;
        if(r!=AUDIO_OK) { ++errors;continue; }
        ++count;
        osal_printk("[AUDIOPCM] PLAYOUT_SAMPLE reason=%u generation=%u observation=%llu period_us=%u sequence=%u next_sequence=%u previous_sequence=%u previous_valid=%u fraction=%d arrival_us=%llu observed_us=%llu previous_us=%llu due_us=%llu irq=0\r\n",
            s.reason,s.generation,(unsigned long long)s.observation,s.period_us,s.sequence,s.next_sequence,
            s.previous_sequence,s.previous_valid,s.fraction,(unsigned long long)s.arrival_us,
            (unsigned long long)s.observed_us,(unsigned long long)s.previous_us,(unsigned long long)s.due_us);
    }
    osal_printk("[AUDIOPCM] PLAYOUT_SAMPLE_SCOPE capacity=8 stored=%u query_errors=%u scope=core-lifetime-first-per-reason irq=0\r\n",count,errors);
}
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
__attribute__((noinline))
#endif
static void report(void)
{
    if(endpoint.report_captured)return;
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
    if(!endpoint.fault) {
        /* Freeze values on actual public completion, then let the Host keep
         * progressing. Capturing is NOT permission to print while connected. */
        if(endpoint.phase!=DONE || audio_get_state(endpoint.context)!=AUDIO_DISCONNECTED)return;
    }
#endif
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    if(!endpoint.fault && endpoint.journal_result==AUDIO_OK) {
        audio_result quiet=ws63_control_journal_flush(endpoint.parent_generation);
        if(quiet!=AUDIO_OK)return; /* never print the large success report while media is owned */
    } else osal_printk("[AUDIOPCM] CONTROL_JOURNAL_UNAVAILABLE result=%d fault=%d irq=0\r\n",endpoint.journal_result,endpoint.fault);
#endif
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
    ws63_pcm_gpio_end(endpoint.fault);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* Freeze the live relay telemetry only with the producer stopped. Fault
     * reports keep an outstanding note visible even if its import failed. */
    if(source_relay.running)return;
    endpoint.source_due=source_relay.due;
    uint64_t deferred=(uint64_t)source_relay.due.deferred+source_relay.due.other;
    endpoint.relay_deferred=deferred>UINT32_MAX?UINT32_MAX:(uint32_t)deferred;
    if(deferred>UINT32_MAX)endpoint.relay_saturated=1;
#endif
    audio_get_stats(endpoint.context,&endpoint_stats);endpoint.report_captured=1;
    uint64_t captured=uapi_tcxo_get_us();
    if(!endpoint.trace_end)endpoint.trace_end=captured;
#ifdef WS63_AUDIO_QUERY_RESTART
    if(endpoint.fault && completed_cycles<PCM_CYCLE_LIMIT && cycles[completed_cycles].generation &&
       !cycles[completed_cycles].end) {
        /* Freeze the partial generation before rearm, without claiming a
         * completed STOP or using the following retirement as its media end. */
        cycle_core_end(&cycles[completed_cycles].core);
        cycles[completed_cycles].end=captured;
        query_window_seal(completed_cycles);
    }
#endif
    static ws63_native_deadline_stats d;ws63_native_deadline_get_stats(&d);
    audio_state state=audio_get_state(endpoint.context);
#if !WS63_AUDIO_PCM_MULTI_CYCLES || !defined(WS63_AUDIO_PCM_COLD_CONTROL)
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
    if(endpoint.fault) {
#else
    {
#endif
        unsigned stored=retired_reports.used<PCM_REPORT_CAPACITY;
        if(stored) {
            unsigned slot=retired_reports.used++;
            retired_reports.slots[slot].endpoint=endpoint;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
            if(source_attempt.pending) {
                pcm_endpoint_state *frozen=&retired_reports.slots[slot].endpoint;
                frozen->relay_pending=1;
                if(frozen->relay_produced==UINT32_MAX)frozen->relay_saturated=1;else ++frozen->relay_produced;
            }
#endif
            retired_reports.slots[slot].endpoint.context=NULL; /* never borrow the live core */
            retired_reports.slots[slot].endpoint.owner=0;
            retired_reports.slots[slot].stats=endpoint_stats;
            retired_reports.slots[slot].deadline=d;
            retired_reports.slots[slot].captured=captured;
            retired_reports.slots[slot].state=state;
            retired_reports.slots[slot].source_emitted=0;
#if PCM_FAULT_STREAM_HISTORY
            if(endpoint.fault)fault_stream_capture(&retired_reports.slots[slot].streams,captured);
#endif
        } else if(retired_reports.dropped!=UINT32_MAX)++retired_reports.dropped;
        /* Failure and pool summary remain immediate and immutable. Heavy data
         * is explicitly namespaced when emitted later, never a new delivery. */
        if(endpoint.fault) {
            report_identity(&endpoint,"AUDIOPCM");report_totals(&endpoint,&endpoint_stats,"AUDIOPCM");
            osal_printk("[AUDIOPCM] RETIRED_REPORT_CAPTURE session=%u parent=%u captured_us=%llu stored=%u held=%u dropped=%u irq=0\r\n",
                endpoint.session,endpoint.parent_generation,(unsigned long long)captured,stored,retired_reports.used,retired_reports.dropped);
        } else osal_printk("[AUDIOPCM] REPORT_CAPTURE version=%u session=%u parent=%u captured_us=%llu stored=%u capacity=%u dropped=%u irq=0\r\n",
            AUDIO_WS63_RETIRED_REPORT_VERSION,endpoint.session,endpoint.parent_generation,(unsigned long long)captured,stored,PCM_REPORT_CAPACITY,retired_reports.dropped);
        return;
    }
#endif
    report_full(&endpoint,&endpoint_stats,&d,state,captured,"AUDIOPCM");
    report_playout_samples();endpoint.report_emitted=1;
}
static audio_result emit_retired_reports(void)
{
#ifndef WS63_AUDIO_PCM_COLD_CONTROL
    audio_result service=audio_service_session_reports_flush(endpoint.parent_generation);
    if(service!=AUDIO_OK)return service;
#endif
#ifdef WS63_AUDIO_PCM_TX_PRESSURE
    audio_pcm_endpoint_pressure_report(endpoint.parent_generation,endpoint.tx.generation);
#endif
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    /* Core owns storage. Read one row at a time only after actual media quiet;
     * no full-journal temporary on the shared Host stack. */
    static unsigned zero_reported;
    if(!zero_reported) {
        static audio_zero_scope scope;static audio_zero_record row;
        audio_result r=audio_zero_read(endpoint.context,0,NULL,&scope);if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PCM_DEFAULT_ZERO_TRACE
        osal_printk("[AUDIOPCM] ZERO_DEFAULT_SCOPE version=1 parent=%u session=%u generation=%u protocol_target=NONE tx_window=UNOBSERVED retired=1 irq=0\r\n",
            endpoint.parent_generation,endpoint.session,endpoint.rx.generation);
#endif
        osal_printk("[AUDIOPCM] ZERO_SCOPE version=1 parent=%u seen=%u records=%u overflow=%u invalid=%u saturated=%u history_overwrites=%u capacity=32 history_capacity=16 match_window_us=1000000 retired=1 irq=0\r\n",
            endpoint.parent_generation,scope.seen,scope.used,scope.overflow,scope.invalid,scope.saturated,scope.history_overwrites);
        for(unsigned i=0;i<scope.used;i++) {
            r=audio_zero_read(endpoint.context,i,&row,NULL);if(r!=AUDIO_OK)return r;
            osal_printk("[AUDIOPCM] ZERO_ROW version=1 parent=%u slot=%u generation=%u seq=%u planned_us=%llu decision_before_us=%llu decision_after_us=%llu enter_us=%llu return_us=%llu callback=%u clock_valid=%u match_state=%u used_before=%u used_after=%u radio_lost=%u rebuffering=%u skipped=%llu irq=0\r\n",
                endpoint.parent_generation,i,row.generation,row.sequence,(unsigned long long)row.planned_us,
                (unsigned long long)row.decision_before_us,(unsigned long long)row.decision_after_us,
                (unsigned long long)row.consume_enter_us,(unsigned long long)row.consume_return_us,
                row.callback,row.clock_valid,row.matching_state,row.used_before,row.used_after,row.radio_lost,row.rebuffering,
                (unsigned long long)row.skipped);
            const audio_zero_evidence *e=&row.evidence;
            osal_printk("[AUDIOPCM] ZERO_CHAIN version=1 parent=%u slot=%u generation=%u seq=%u native_valid=%u push_seen=%u counter=%llu native_epoch=%u rx_epoch=%u enqueue_before_us=%llu enqueue_after_us=%llu dequeued_us=%llu target_us=%llu host_us=%llu push_result=%d formal_seen=%u formal_us=%llu late_seen=%u late_us=%llu irq=0\r\n",
                endpoint.parent_generation,i,row.generation,row.sequence,e->native_valid,e->push_seen,
                (unsigned long long)e->counter,e->native_epoch,e->rx_epoch,(unsigned long long)e->enqueue_before_us,
                (unsigned long long)e->enqueue_after_us,(unsigned long long)e->dequeued_us,(unsigned long long)e->target_us,
                (unsigned long long)e->host_us,e->push_result,e->formal_seen,(unsigned long long)e->formal_us,
                e->late_seen,(unsigned long long)e->late_us);
        }
        osal_printk("[AUDIOPCM] ZERO_TX_SCOPE version=1 parent=%u seen=%u records=%u overflow=%u capacity=32 retired=1 irq=0\r\n",
            endpoint.parent_generation,scope.tx_seen,scope.tx_used,scope.tx_overflow);
        static audio_zero_tx tx;
        for(unsigned i=0;i<scope.tx_used;i++) {
            r=audio_zero_tx_read(endpoint.context,i,&tx);if(r!=AUDIO_OK)return r;
            osal_printk("[AUDIOPCM] ZERO_TX version=1 parent=%u slot=%u generation=%u ticket=%u source_index=%u result=%d scheduled_us=%llu generated_us=%llu deadline_us=%llu completed_us=%llu window_valid=%u counter=%llu stage=%u native_called=%u native_accepted=%u irq=0\r\n",
                endpoint.parent_generation,i,tx.generation,tx.ticket,tx.source_index,tx.result,
                (unsigned long long)tx.scheduled_us,(unsigned long long)tx.generated_us,
                (unsigned long long)tx.deadline_us,(unsigned long long)tx.completed_us,tx.window_valid,
                (unsigned long long)tx.window_counter,tx.stage,tx.native_called,tx.native_accepted);
        }
        zero_reported=1;
    }
#endif
#if !WS63_AUDIO_PCM_MULTI_CYCLES || !defined(WS63_AUDIO_PCM_COLD_CONTROL)
    endpoint.busy=1;
    for(unsigned i=0;i<retired_reports.used;i++) {
        const pcm_endpoint_state *e=&retired_reports.slots[i].endpoint;
        if(e->fault)osal_printk("[AUDIOPCM] RETIRED_REPORT_BEGIN session=%u parent=%u captured_us=%llu irq=0\r\n",
            e->session,e->parent_generation,(unsigned long long)retired_reports.slots[i].captured);
        else osal_printk("[AUDIOPCM] REPORT_EMIT_BEGIN version=%u session=%u parent=%u captured_us=%llu irq=0\r\n",
            AUDIO_WS63_RETIRED_REPORT_VERSION,e->session,e->parent_generation,(unsigned long long)retired_reports.slots[i].captured);
        report_full(e,&retired_reports.slots[i].stats,&retired_reports.slots[i].deadline,
            retired_reports.slots[i].state,retired_reports.slots[i].captured,e->fault?"AUDIOPCM_RETIRED":"AUDIOPCM");
        query_rx_report(e,retired_reports.slots[i].source_emitted);
        if(!e->fault) {
            report_playout_samples();endpoint.report_emitted=1;
        }
        if(e->fault)osal_printk("[AUDIOPCM] RETIRED_REPORT_END session=%u parent=%u irq=0\r\n",e->session,e->parent_generation);
        else osal_printk("[AUDIOPCM] REPORT_EMIT_END version=%u session=%u parent=%u dropped=%u irq=0\r\n",
            AUDIO_WS63_RETIRED_REPORT_VERSION,e->session,e->parent_generation,retired_reports.dropped);
    }
    /* Emit once and release only value snapshots, never underlying resources. */
    memset(retired_reports.slots,0,sizeof(retired_reports.slots));retired_reports.used=0;
    endpoint.busy=0;
#endif
    return AUDIO_OK;
}
audio_result audio_pcm_endpoint_reports_flush(void)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(endpoint.phase!=DONE || !endpoint.report_captured || endpoint.fault)return AUDIO_E_STATE;
    r=audio_service_session_media_quiescent(endpoint.parent_generation);if(r!=AUDIO_OK)return r;
    r=ws63_native_deadline_quiescent();if(r!=AUDIO_OK)return r;
#if defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
    /* The parent-retired gate still applies. Only bulk output after the journal needs pacing. */
    r=audio_service_session_reports_ready(endpoint.parent_generation);if(r!=AUDIO_OK)return r;
    if(endpoint.journal_result!=AUDIO_OK)return endpoint.journal_result;
    r=ws63_control_journal_flush(endpoint.parent_generation);if(r!=AUDIO_OK)return r;
#elif defined(WS63_AUDIO_PCM_RETIRED_PACING)
    /* TURN has no control journal. It needs the same proof that the
     * disconnected parent, native path and SSAP are no longer active. */
    r=audio_service_session_reports_ready(endpoint.parent_generation);if(r!=AUDIO_OK)return r;
#endif
#ifdef WS63_AUDIO_PCM_RETIRED_PACING
    /* Keep the original Host context and owners while the board schedules
     * between records. Begin only after all the normal quiet gates above. */
    if(!ws63_retired_output_begin(endpoint.parent_generation))return AUDIO_E_CONTEXT;
    r=emit_retired_reports();
    ws63_retired_output_end();
    return r;
#else
    return emit_retired_reports();
#endif
}
audio_result audio_pcm_endpoint_fault_source_flush(uint32_t retired_parent_generation)
{
#if AUDIO_WS63_FAULT_SOURCE_VERSION
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(!retired_parent_generation)return AUDIO_E_ARGUMENT;
    if(retired_parent_generation!=endpoint.parent_generation)return AUDIO_E_STALE;
    if(endpoint.phase!=PARKED || audio_get_state(endpoint.context)!=AUDIO_DISCONNECTED)return AUDIO_E_STATE;
    r=ws63_native_deadline_quiescent();if(r!=AUDIO_OK)return r;
    r=audio_service_session_fault_reports_ready(retired_parent_generation);if(r!=AUDIO_OK)return r;
#if defined(WS63_AUDIO_PCM_BODY_PERIODIC) || defined(WS63_AUDIO_QUERY_MEDIA)
    r=audio_service_session_fault_reports_flush(retired_parent_generation);if(r!=AUDIO_OK)return r;
#endif
    unsigned found=0;endpoint.busy=1;
    for(unsigned i=0;i<retired_reports.used;i++) {
        const pcm_endpoint_state *e=&retired_reports.slots[i].endpoint;
        if(e->parent_generation!=retired_parent_generation || !e->fault)continue;
        found=1;if(retired_reports.slots[i].source_emitted)continue;
        const pcm_source_run *s=&e->source_run;
        uint64_t emitted=uapi_tcxo_get_us();
        source_alignment_report("AUDIOPCM",e->parent_generation,e->session,UINT32_MAX,&e->alignment);
        first_failure_report("AUDIOPCM",e);
        osal_printk("[AUDIOPCM] FAULT_SOURCE_RUN version=1 parent=%u session=%u generation=%u period_us=%u fault=%d generated=%u first_index=%u last_index=%u first_us=%llu last_us=%llu stop_observed_us=%llu stop_kind=%u clock_errors=%u captured_us=%llu emitted_us=%llu slot=%u capacity=%u dropped=%u scope=frozen-local-generation-completion-not-observation-window irq=0\r\n",
            e->parent_generation,e->session,s->generation,e->format.interval_us,e->fault,s->generated,
            s->first_index,s->last_index,(unsigned long long)s->first_us,(unsigned long long)s->last_us,
            (unsigned long long)s->stop_observed_us,s->stop_kind,s->clock_errors,
            (unsigned long long)retired_reports.slots[i].captured,(unsigned long long)emitted,
            i,PCM_REPORT_CAPACITY,retired_reports.dropped);
#ifdef WS63_AUDIO_QUERY_MEDIA
        /* END can precede the last completion. Lifetime totals apply only to the initial single-session
         * query. Keep the frozen slot and its capture time intact. */
        if(e->session==1 && endpoint.session==2 && retired_reports.used==1 && !retired_reports.dropped) {
            audio_get_stats(endpoint.context,&endpoint_stats);
            const audio_stats *final=&endpoint_stats;
#ifdef WS63_AUDIO_QUERY_RESTART
            /* Exactly one initialized parent. Subtract only a completed
             * first window, never an outstanding record or its TX result. */
            if(completed_cycles<PCM_CYCLE_LIMIT && cycles[completed_cycles].generation &&
               cycles[completed_cycles].generation==s->generation) {
                unsigned current=completed_cycles;
                const pcm_cycle_core *prior=current?&cycles[0].core:NULL;
                unsigned valid=query_tx_delta(prior);
#define QUERY_FINAL(field) (unsigned long long)final->field
                osal_printk("[AUDIOPCM] QUERY_TX_FINAL version=1 parent=%u session=%u index=%u generation=%u valid=%u initial_used=%u submitted=%llu dispatch=%llu invalid=%llu completed=%llu unconfirmed=%llu expired=%llu cancelled=%llu failed=%llu tx_used=%u rx_used=%u credits=%u irq=0\r\n",
                    e->parent_generation,e->session,current,s->generation,valid,retired_reports.slots[i].stats.tx_used,
                    QUERY_FINAL(submitted),QUERY_FINAL(tx_dispatch_samples),QUERY_FINAL(tx_dispatch_invalid),
                    QUERY_FINAL(tx_completed),QUERY_FINAL(tx_unconfirmed),QUERY_FINAL(tx_expired),
                    QUERY_FINAL(tx_cancelled),QUERY_FINAL(tx_failed),final->tx_used,final->rx_used,final->credits);
#undef QUERY_FINAL
            }
#else
            osal_printk("[AUDIOPCM] FAULT_TX_FINAL version=1 parent=%u session=%u generation=%u slot=%u captured_us=%llu initial_used=%u submitted=%llu dispatch=%llu invalid=%llu completed=%llu unconfirmed=%llu expired=%llu cancelled=%llu failed=%llu irq=0\r\n",
                e->parent_generation,e->session,s->generation,i,
                (unsigned long long)retired_reports.slots[i].captured,retired_reports.slots[i].stats.tx_used,
                (unsigned long long)final->submitted,(unsigned long long)final->tx_dispatch_samples,
                (unsigned long long)final->tx_dispatch_invalid,(unsigned long long)final->tx_completed,
                (unsigned long long)final->tx_unconfirmed,(unsigned long long)final->tx_expired,
                (unsigned long long)final->tx_cancelled,(unsigned long long)final->tx_failed);
#endif
        }
#endif
#if PCM_FAULT_STREAM_HISTORY
        fault_stream_report(&retired_reports.slots[i].streams,e,retired_reports.slots[i].captured,emitted);
#endif
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
        fault_live_report(e);
#endif
        query_rx_report(e,0);
        retired_reports.slots[i].source_emitted=1;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
        /* The frozen callback metadata is owned by this retirement slot.
         * Parent/native/security/timer quiet gates above have all passed.
         * No borrowed PCM, live application callback, queue or new report pool. */
        osal_printk("[AUDIOPCM] FAULT_CALLBACK_SCOPE version=1 parent=%u session=%u node=%u samples=%u capacity=4 captured_us=%llu irq=0\r\n",
            e->parent_generation,e->session,e->node,e->sample_count,
            (unsigned long long)retired_reports.slots[i].captured);
        for(unsigned j=0;j<e->sample_count && j<4;j++) {
            const pcm_callback_sample *p=&e->samples[j];
            osal_printk("[AUDIOPCM] FAULT_CALLBACK_SAMPLE version=1 parent=%u session=%u slot=%u generation=%u seq=%u frame=%u bytes=%u crc=%08x capture_us=%llu irq=0\r\n",
                e->parent_generation,e->session,j,p->generation,p->sequence,p->frame,p->length,p->crc,
                (unsigned long long)p->captured);
        }
#endif
    }
    endpoint.busy=0;return found?AUDIO_OK:AUDIO_E_STATE;
#else
    (void)retired_parent_generation;return AUDIO_E_UNSUPPORTED;
#endif
}
audio_result audio_pcm_endpoint_fault_snapshot(audio_stats *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(audio_get_state(endpoint.context)!=AUDIO_FAULTED)return AUDIO_E_STATE;
    audio_get_stats(endpoint.context,out);return AUDIO_OK;
}
audio_result audio_pcm_endpoint_rearm(uint32_t retired_parent_generation)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* Do not abandon a borrowed, unimported or unflushed old result. */
    if(source_relay.running || source_attempt.pending || source_relay.accounted)return AUDIO_E_BUSY;
#endif
    if(!retired_parent_generation)return AUDIO_E_ARGUMENT;
    if(endpoint.parent_generation && retired_parent_generation!=endpoint.parent_generation)return AUDIO_E_STALE;
    if(!endpoint.fault || audio_get_state(endpoint.context)!=AUDIO_FAULTED)return AUDIO_E_STATE;
    if(endpoint.session==UINT32_MAX)return AUDIO_E_RESOURCE;
    endpoint.busy=1;
    r=ws63_native_deadline_cancel();
    if(r==AUDIO_OK)r=ws63_native_deadline_quiescent();
    if(r!=AUDIO_OK) { endpoint.busy=0;return r; }
    /* Preserve the original failure report before the core clears its latch.
     * A later successful retirement is a separate record, never a changed END. */
    source_run_closed(4); /* first task-observed source close, not a remote time */
    report();
    r=audio_ws63_host_rearm(retired_parent_generation);
    if(r!=AUDIO_OK) { endpoint.busy=0;return r; }
    audio_get_stats(endpoint.context,&endpoint_stats);
    osal_printk("[AUDIOPCM] REARM_RETIRED session=%u parent=%u fault=%d submitted=%u received=%u tx_used=%u rx_used=%u credits=%u core_generation=%u state=parked irq=0\r\n",
        endpoint.session,retired_parent_generation,endpoint.fault,endpoint.submitted,endpoint.received,
        endpoint_stats.tx_used,endpoint_stats.rx_used,endpoint_stats.credits,audio_backend_generation(endpoint.context));
    audio_context *context=endpoint.context;unsigned node=endpoint.node;long owner=endpoint.owner;
    audio_pcm_format format=endpoint.format;
    uint32_t next_session=endpoint.session+1;
    memset(&endpoint,0,sizeof(endpoint));
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    memset(&source_relay,0,sizeof(source_relay));
#endif
    endpoint.context=context;endpoint.node=node;endpoint.owner=owner;endpoint.have_owner=1;endpoint.format=format;
    endpoint.session=next_session;endpoint.parent_generation=retired_parent_generation;endpoint.phase=PARKED;
    endpoint.accepted_base=endpoint_stats.rx_accepted;endpoint.delivered_base=endpoint_stats.rx_delivered;
    endpoint.cancel_before_base=endpoint_stats.rx_cancel_before;endpoint.cancel_after_base=endpoint_stats.rx_cancel_after;
#if WS63_AUDIO_PCM_MULTI_CYCLES && !defined(WS63_AUDIO_QUERY_RESTART)
    memset(cycles,0,sizeof(cycles));completed_cycles=0;memset(&cycle_snapshot,0,sizeof(cycle_snapshot));
#endif
    return AUDIO_OK;
}
audio_result audio_pcm_endpoint_attach(uint32_t parent_generation)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(!parent_generation)return AUDIO_E_ARGUMENT;
    if(endpoint.phase!=DISCOVER || endpoint.fault || endpoint.pending || endpoint.session!=1)return AUDIO_E_STATE;
    if(endpoint.parent_generation && endpoint.parent_generation!=parent_generation)return AUDIO_E_STALE;
    r=audio_ws63_host_ready(parent_generation);if(r!=AUDIO_OK)return r;
    if(!endpoint.parent_generation) {
#if WS63_AUDIO_PCM_RECONFIGURE
        if(endpoint.node==2) { r=audio_ws63_host_follow(1);if(r!=AUDIO_OK)return r; }
        osal_printk("[AUDIOPCM] RECONFIGURE_CONTRACT cycles=%u parent=%u period_us=%u pcm_reconfigure=1 irq=0\r\n",PCM_CYCLE_LIMIT,parent_generation,endpoint.format.interval_us);
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
        osal_printk("[AUDIOPCM] PERIOD_SWITCH_CONTRACT periods_us=10000,20000,10000 bytes=320,640,320 pcm_period_switch=1 irq=0\r\n");
#endif
#endif
        endpoint.parent_generation=parent_generation;
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC) || \
    defined(WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL)
        endpoint.journal_result=ws63_control_journal_begin(endpoint.context,parent_generation,audio_backend_generation(endpoint.context));
#endif
        osal_printk("[AUDIOPCM] ATTACH session=%u parent=%u core_generation=%u irq=0\r\n",
            endpoint.session,parent_generation,audio_backend_generation(endpoint.context));
    }
    return AUDIO_OK;
}
audio_result audio_pcm_endpoint_resume(uint32_t new_parent_generation)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(endpoint.phase!=PARKED || endpoint.fault)return AUDIO_E_STATE;
#ifdef WS63_AUDIO_QUERY_RESTART
    /* The single-parent fixture retains both value rows through fault flush. */
    if(retired_reports.used)return AUDIO_E_BUSY;
#endif
    if(new_parent_generation<=endpoint.parent_generation)return AUDIO_E_STALE;
    r=audio_ws63_host_ready(new_parent_generation);if(r!=AUDIO_OK)return r;
    endpoint.parent_generation=new_parent_generation;endpoint.phase=DISCOVER;
    osal_printk("[AUDIOPCM] RESUME session=%u parent=%u core_generation=%u irq=0\r\n",
        endpoint.session,new_parent_generation,audio_backend_generation(endpoint.context));
    return AUDIO_OK;
}
uint32_t audio_pcm_endpoint_received_frames(uint32_t parent_generation)
{
    if(owner_context()!=AUDIO_OK || endpoint.parent_generation!=parent_generation || endpoint.fault)return 0;
    return endpoint.received;
}
audio_result audio_pcm_endpoint_request_stop(uint64_t requested_us)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
#if WS63_AUDIO_PCM_MULTI_CYCLES
    (void)requested_us;return AUDIO_E_UNSUPPORTED;
#else
    if(endpoint.fault || endpoint.phase==PARKED)return AUDIO_E_STATE;
    if(endpoint.stop_requested || endpoint.phase==DONE)return AUDIO_OK;
    if(endpoint.phase!=STREAM && endpoint.phase!=WAIT_STOP && endpoint.phase!=RELEASE && endpoint.phase!=WAIT_RELEASE)
        return AUDIO_E_BUSY;
    uint64_t t=uapi_tcxo_get_us();
    if(requested_us>t)return AUDIO_E_STALE;
    if(requested_us>UINT64_MAX-2000000u)return AUDIO_E_RESOURCE;
    if(t-requested_us>=2000000u)return AUDIO_E_TIMEOUT;
    endpoint.stop_due=requested_us+2000000u;endpoint.stop_requested=1;
    source_run_closed(3); /* application request accepted on this local task */
    endpoint.stop_submitted=endpoint.submitted;
    return AUDIO_OK;
#endif
}
/* A query is preemptable: its producer may legally be newer than entry time.
 * Revalidate against the returned observation bracket, not the entry snapshot.
 * Only an uncommitted initial source epoch can be retried here. No accepted
 * PCM, protocol delivery target or existing playback axis is moved. */
static __attribute__((noinline)) audio_result source_alignment_poll(uint64_t *now)
{
    pcm_source_alignment *s=&endpoint.alignment;
    if(!s->attempts) {s->first_before_us=*now;s->deadline_us=endpoint.source_alignment_deadline;}
    if(s->attempts!=UINT32_MAX)++s->attempts;else s->saturated=1;
    s->before_us=s->after_us=*now;s->producer_us=s->origin_us=s->wake_us=0;
    s->query_result=s->decision=s->arm_result=AUDIO_OK;s->queried=0;
    if(!*now) {s->decision=AUDIO_E_DATA;return s->decision;}
    if(*now>=endpoint.source_alignment_deadline) {s->decision=AUDIO_E_TIMEOUT;return s->decision;}
    s->queried=1;
    s->query_result=audio_ws63_host_source_origin(endpoint.tx.generation,&s->origin_us,&s->producer_us);
    s->after_us=uapi_tcxo_get_us();*now=s->after_us;
    if(!s->after_us || s->after_us<s->before_us)s->decision=AUDIO_E_DATA;
    else if(s->after_us>=endpoint.source_alignment_deadline)s->decision=AUDIO_E_TIMEOUT;
    else if(s->query_result!=AUDIO_OK && s->query_result!=AUDIO_E_BUSY)s->decision=s->query_result;
    else if(s->query_result==AUDIO_OK) {
        if(!s->producer_us || s->producer_us>s->after_us || s->origin_us<=s->before_us ||
           (s->origin_us>s->after_us && s->origin_us-s->after_us>(uint64_t)endpoint.format.interval_us*3u/2u))
            s->decision=AUDIO_E_DATA;
        else if(s->origin_us<=s->after_us) {
            if(s->missed_origin!=UINT32_MAX)++s->missed_origin;else s->saturated=1;
            s->decision=AUDIO_E_BUSY; /* future at entry, passed before return */
        }
    } else s->decision=AUDIO_E_BUSY;
    if(s->decision==AUDIO_E_BUSY) {
        if(s->busy!=UINT32_MAX)++s->busy;else s->saturated=1;
        /* Charge query/preemption time to the original 100ms START budget.
         * Clamp without overflow; do not restart the timeout on each query. */
        s->wake_us=endpoint.source_alignment_deadline-s->after_us<=1000u?
            endpoint.source_alignment_deadline:s->after_us+1000u;
        s->arm_result=arm_stream_deadline(s->wake_us,0);
        return s->arm_result==AUDIO_OK?AUDIO_E_BUSY:s->arm_result;
    }
    if(s->decision!=AUDIO_OK)return s->decision;
    endpoint.origin=s->origin_us;endpoint.source_producer_us=s->producer_us;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    uint64_t duration=SOURCE_DURATION_US+(endpoint.node==1?0:UINT64_C(7000000));
    if(endpoint.origin>UINT64_MAX-duration)return AUDIO_E_RESOURCE;
    audio_pcm_source_config config={.stream=endpoint.tx,.format=endpoint.format,.origin_us=endpoint.origin,
        .end_us=endpoint.origin+duration,.first_sample=offset(endpoint.node),.pattern=AUDIO_PCM_RAMP,
        .admit=source_owner_admit,.notify_retired=ws63_native_work_notify_control};
    audio_result owner=audio_pcm_source_start(&source_owner,&config,&endpoint.source_lease);
    if(owner!=AUDIO_OK)return owner;
    endpoint.source_status_result=audio_pcm_source_read(&source_owner,&endpoint.source_status);
    if(endpoint.source_status_result!=AUDIO_OK)return endpoint.source_status_result;
#endif
    endpoint.source_alignment_pending=0;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_relay.parent=endpoint.parent_generation;
    source_relay.generation=endpoint.tx.generation;
    source_relay.lease=endpoint.source_lease;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    source_relay.credit_index_next=0;
#endif
#endif
#if WS63_AUDIO_PCM_MULTI_CYCLES
    cycles[completed_cycles].origin=endpoint.origin;endpoint.last_poll=endpoint.origin;
#endif
    return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
/* Observe the ORIGINAL decision using its already-read time and reasons.
 * No Host lookup, clock read, timer work, allocation or change to admission. */
static void source_due_observe(const audio_pcm_source_window *window,uint64_t now,uint32_t reasons,uint64_t host_due,int held)
{
    pcm_source_due_trace *d=source_due_live();
    source_due_count(d,&d->checks);
    if(now<window->origin_us) {
        source_due_count(d,&d->pre_origin);if(held)source_due_count(d,&d->other);return;
    }
    uint64_t elapsed=now-window->origin_us;
    if(elapsed>=window->duration_us) {
        source_due_count(d,&d->closed);if(held)source_due_count(d,&d->other);return;
    }
    uint64_t advance=(uint64_t)window->next*window->period_us;
    if(advance>UINT64_MAX-window->origin_us) {
        source_due_count(d,&d->unclassified);source_due_count(d,&d->invalid);if(held)source_due_count(d,&d->other);return;
    }
    if(elapsed<advance) {
        source_due_count(d,&d->not_due);if(held)source_due_count(d,&d->other);return;
    }
    source_due_count(d,&d->due);
    if(!held) {
        source_due_count(d,&d->allowed);
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
        if(reasons&WS63_WORK_INTERNAL_CONTROL_REASON)source_due_count(d,&d->internal_allowed);
#endif
        return;
    }
    source_due_count(d,&d->deferred);
    unsigned dirty=(reasons&24u)!=0;
    unsigned host=host_due && now>=host_due;
    if(dirty && host)source_due_count(d,&d->both);
    else if(dirty)source_due_count(d,&d->dirty_only);
    else if(host)source_due_count(d,&d->host_only);
    else source_due_count(d,&d->invalid);
    pcm_source_wait *w=&d->wait;
    if(w->queries && (w->generation!=window->generation || w->next!=window->next || w->origin!=window->origin_us || now<w->last_us)) {
        source_due_count(d,&d->invalid);source_due_cancel(d);
    }
    if(!w->queries) {
        *w=(pcm_source_wait){.origin=window->origin_us,.first_us=now,.generation=window->generation,
            .next=window->next,.first_host_due=host_due,.first_reasons=reasons};
        source_due_count(d,&d->episodes);
    }
    w->last_us=now;w->last_host_due=host_due;w->last_reasons=reasons;
    source_due_count(d,&w->queries);
}
static void source_due_generated(uint32_t index,uint64_t now,pcm_source_skip *skip)
{
    pcm_source_due_trace *d=source_due_live();pcm_source_wait *w=&d->wait;
    if(skip) {
        skip->origin=endpoint.origin;skip->observed=now;skip->generation=endpoint.tx.generation;
        skip->period=endpoint.format.interval_us;skip->next=endpoint.next;
    }
    if(!w->queries)return;
    if(w->generation!=endpoint.tx.generation || w->origin!=endpoint.origin || w->next!=endpoint.next || now<w->last_us) {
        source_due_count(d,&d->invalid);source_due_cancel(d);return;
    }
    if(skip)skip->wait=*w;
    source_due_count(d,&d->attempted);
    if(index>endpoint.next)source_due_count(d,&d->skipped);
    *w=(pcm_source_wait){0};
}
#endif
/* The source-owner path commits the captured attempt on the Host only. The
 * retained legacy path still generates/copies under its exclusive borrow.
 * Neither path owns a native descriptor or timer here. */
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
static inline __attribute__((always_inline)) audio_result source_owner_commit_attempt(uint32_t index,uint64_t elapsed,
    uint64_t gap,uint64_t phase)
#else
static inline __attribute__((always_inline)) audio_result source_generate(uint32_t index,uint64_t elapsed,uint64_t gap)
#endif
{
    uint32_t missed=index-endpoint.next;
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    source_due_generated(index,endpoint.origin+elapsed,
        missed && endpoint.skip_records<8?&endpoint.skip[endpoint.skip_records]:NULL);
#endif
    if(missed) {
        ++endpoint.skip_events;
        if(endpoint.skip_records<8) {
            unsigned i=endpoint.skip_records++;
            endpoint.skip[i].index=index;endpoint.skip[i].missed=missed;
            endpoint.skip[i].elapsed=elapsed;endpoint.skip[i].gap=gap;
        }
    }
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
    uint64_t phase=elapsed%endpoint.format.interval_us;
#endif
    endpoint.phase_sum+=phase;
    if(phase>endpoint.phase_max)endpoint.phase_max=phase;
    ++endpoint.source_attempts;
    endpoint.skipped+=index-endpoint.next;endpoint.next=index+1;
    uint32_t ticket=0;
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
    uint16_t bytes=endpoint.format.sdu_bytes;
#endif
#if (defined(WS63_AUDIO_PCM_GPIO_TRACE) || defined(WS63_AUDIO_PCM_POST_PHASES)) && !defined(WS63_AUDIO_PCM_SOURCE_OWNER)
    uint64_t generate_enter=uapi_tcxo_get_us();
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* This branch is Host-only accounting of the already completed producer
     * attempt. It never generates/submits again or retargets its deadline. */
    const audio_pcm_source_record source=source_attempt.record;
    audio_result r=source.result;
    if(source.lease!=endpoint.source_lease || source.index!=index || source.skipped!=missed) {
        endpoint_fault_set(r!=AUDIO_OK?r:AUDIO_E_DATA,__LINE__);return endpoint.fault;
    }
    ticket=source.ticket;
    uint64_t generate_done=source.generated_us;
    uint64_t submit_before=source.submit_us?source.submit_us:source.returned_us;
    uint64_t scheduled=source.scheduled_us;
    if(source.generated)source_run_generated(index,generate_done);
#else
    audio_result r=source_pcm_frame(index);
    uint64_t generate_done=uapi_tcxo_get_us();
    if(r==AUDIO_OK)source_run_generated(index,generate_done);
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
    if(r==AUDIO_OK)ws63_pcm_gpio_generated(endpoint.tx.generation,index,generate_enter,generate_done);
#endif
    uint64_t submit_before=uapi_tcxo_get_us();
    uint64_t scheduled=endpoint.origin+(uint64_t)index*endpoint.format.interval_us;
    /* Keep the old nominal expiry. Correcting generation metadata must
     * not revive an old frame or postpone its existing100ms deadline. */
    if(r==AUDIO_OK && scheduled>UINT64_MAX-100000u)r=AUDIO_E_RESOURCE;
    /* A generator may be preempted beyond the original deadline. This is a
     * source expiry, not an invalid generated>=deadline API argument. Never
     * submit it with a new deadline or publish a zero-budget copy. */
    if(r==AUDIO_OK && generate_done>=scheduled+100000u)r=AUDIO_E_TIMEOUT;
#ifdef WS63_AUDIO_PCM_POST_PHASES
    uint64_t submit_enter=0;
    int submit_called=0;
#endif
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
        /* Stop/owner cancellation may have preempted generation. Public core
         * admission still repeats its own generation/state/deadline checks. */
        if(!ws63_native_work_producer_owned() || endpoint.fault)r=AUDIO_E_CANCELLED;
    }
    if(r==AUDIO_OK) {
#endif
#ifdef WS63_AUDIO_PCM_POST_PHASES
        submit_enter=submit_before;
        submit_called=1;
#endif
        r=audio_submit_before(endpoint.context,endpoint.tx,endpoint_pcm,bytes,generate_done,scheduled+100000u,&ticket);
    }
#endif /* SOURCE_OWNER: one source owner or the retained original generator */
#if defined(WS63_AUDIO_PCM_POST_PHASES) && !defined(WS63_AUDIO_PCM_RELAY_SOURCE)
    /* Bookkeeping stays outside the generation/API bracket; a skipped
     * submit is distinct from an API call returning an error. */
    (void)ws63_native_work_source_inputs(endpoint.parent_generation,endpoint.tx.generation,index,generate_enter,submit_enter,submit_called);
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_JOBS) && !defined(WS63_AUDIO_PCM_RELAY_SOURCE)
    /* Observe the executing callback directly; a same-due IRQ may have
     * been assigned to a FUTURE post while this one generated the frame.
     * Errors remain diagnostic counters, never change the data result. */
    (void)ws63_native_work_source_mark(endpoint.parent_generation,endpoint.tx.generation,index,ticket,
        scheduled,generate_done,r);
#endif
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && !defined(WS63_AUDIO_PCM_SOURCE_OWNER)
    endpoint.relay_job=(ws63_source_job_sample){.parent=endpoint.parent_generation,.generation=endpoint.tx.generation,
        .index=index,.ticket=ticket,.due_us=scheduled,.generated_us=generate_done,.result=r,
        .producer_enter_us=endpoint.relay_enter_us,.generation_enter_us=generate_enter,
        .submit_enter_us=submit_enter,.submitted_us=submit_called?uapi_tcxo_get_us():0,.phase_mask=submit_called?1u:0u};
#endif
#ifdef WS63_AUDIO_PCM_GPIO_TRACE
    ws63_pcm_gpio_submitted(endpoint.tx.generation,index,ticket,r,submit_before,uapi_tcxo_get_us());
#endif
    if(r==AUDIO_OK) {
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
        audio_zero_tx_source(endpoint.context,endpoint.tx.generation,ticket,index,scheduled,generate_done,scheduled+100000u);
#endif
        ++endpoint.submitted;
        if(endpoint.source_sample_count<4) {
            unsigned slot=endpoint.source_sample_count++;
            endpoint.source_samples[slot].ticket=ticket;endpoint.source_samples[slot].index=index;
            endpoint.source_samples[slot].generated=generate_done;
            endpoint.source_samples[slot].before=submit_before;
            endpoint.source_samples[slot].scheduled=scheduled;
            endpoint.source_samples[slot].deadline=scheduled+100000u;
            endpoint.source_samples[slot].accepted=uapi_tcxo_get_us();
        }
    }
    else {
        switch(r) {
        case AUDIO_E_NO_CREDIT:++endpoint.reject_credit;break;
        case AUDIO_E_QUEUE_FULL:++endpoint.reject_full;break;
        case AUDIO_E_STATE:++endpoint.reject_state;break;
        case AUDIO_E_BUSY:++endpoint.reject_busy;break;
        case AUDIO_E_TIMEOUT:++endpoint.reject_expired;endpoint_fault_set(r,__LINE__);break;
        default:endpoint_fault_set(r,__LINE__);break;
        }
        ++endpoint.rejected;
        source_reject_record(index,generate_done,submit_before,r);
    }
    return endpoint.fault;
}

#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) || defined(WS63_AUDIO_PCM_POST_FLUSH_REARM)
static inline uint64_t stream_source_wake_due(uint64_t now)
{
    uint64_t due=endpoint.origin+(uint64_t)endpoint.next*endpoint.format.interval_us;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    uint64_t locked=audio_service_session_pcm_wake_due(endpoint.parent_generation,
        endpoint.tx.generation,endpoint.origin,endpoint.next,endpoint.format.interval_us);
    if(locked>due) {
        if(now && locked>now && locked-now>endpoint.format.interval_us)
            locked=now+endpoint.format.interval_us;
        if(locked>due)due=locked;
    }
#else
    (void)now;
#endif
    return due;
}
#endif
#if defined(WS63_AUDIO_PCM_HOST_SOURCE_CLAIM) && defined(WS63_AUDIO_PCM_TX_RESERVE)
static __attribute__((noinline)) uint64_t stream_claim_wake_due(uint64_t now)
{
    if(!now || !source_relay.lease || source_relay.generation!=endpoint.tx.generation)return 0;
    unsigned key=osal_irq_lock();
    int waiting=source_owner.prepared_done!=0 && source_owner.prepared_index==endpoint.next;
    uint32_t ordinal=source_owner.prepared_index;
    osal_irq_restore(key);
    return waiting?audio_service_session_pcm_claim_due(endpoint.parent_generation,
        endpoint.tx.generation,endpoint.origin,ordinal,now):0;
}
#endif

#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
static void relay_count(uint32_t *value)
{ if(*value==UINT32_MAX)endpoint.relay_saturated=1;else ++*value; }
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
static __attribute__((noinline)) void source_owner_account(void)
{
    if(!source_attempt.pending || source_relay.running || source_relay.accounted || osal_in_interrupt() ||
       !endpoint.have_owner || endpoint.owner!=osal_get_current_tid())return;
    const audio_pcm_source_record *s=&source_attempt.record;
    uint64_t admission=s->entered_us;
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    admission=source_attempt.admission_us;
#endif
    uint64_t previous=endpoint.source_polls?endpoint.last_poll:endpoint.origin;
    /* The note already proposes an index. Verify its half-open source window
     * and reuse the resulting phase, without division before the TX flush. */
    uint64_t elapsed=admission-endpoint.origin;
    uint64_t offset=(uint64_t)s->index*endpoint.format.interval_us;
    if(source_attempt.parent!=endpoint.parent_generation || source_attempt.generation!=endpoint.tx.generation ||
       source_attempt.owner!=source_owner.id || !s->lease ||
       s->lease!=endpoint.source_lease || s->index<endpoint.next ||
       s->entered_us<endpoint.origin || admission<s->entered_us || admission<previous ||
        elapsed<offset || elapsed-offset>=endpoint.format.interval_us ||
        s->scheduled_us!=endpoint.origin+offset ||
       s->skipped!=s->index-endpoint.next) {
        endpoint_fault_set(s->result?s->result:AUDIO_E_STALE,__LINE__);
        return; /* retain the unmatched note */
    }
    /* This is the private, not yet published note. Write producer fields
     * once, including the complete timer record. Reset only worker outputs.
     * source_external still validates and snapshots the note under lock. */
    ws63_source_job_sample *job=&endpoint.relay_job;
    job->parent=source_attempt.parent;job->generation=source_attempt.generation;
    job->index=s->index;job->ticket=s->ticket;job->result=s->result;
    job->due_us=s->scheduled_us;job->generated_us=s->generated_us;
    job->producer_enter_us=s->entered_us;job->producer_exit_us=source_attempt.producer_exit_us;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    job->host_claim_us=source_attempt.host_claimed?admission:0;
#endif
    job->generation_enter_us=source_attempt.generation_enter_us;
    job->submit_enter_us=s->submit_called?s->submit_us:0;
    job->submitted_us=source_attempt.submitted_us;job->phase_mask=s->submit_called?1u:0u;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    job->release=source_attempt.release;
#endif
    job->host_enter_us=0;job->host_exit_us=0;job->post=0;job->valid=0;
    job->flush_enter_us=0;job->flush_return_us=0;job->flush_result=AUDIO_OK;
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    for(unsigned i=0;i<sizeof(job->flush_step_us)/sizeof(job->flush_step_us[0]);i++)job->flush_step_us[i]=0;
    job->flush_steps=0;job->flush_error=0;
#endif
    /* Clear before accounting: a Host fault/snapshot cannot commit it twice.
     * All copied times remain the producer's original times. Rejection queue/
     * credit and sample accepted/observed timestamps below are HOST snapshots,
     * not the earlier public-admission instant or an air result. */
    source_relay.accounted=1;source_attempt.pending=0;
    endpoint.relay_pending=1;relay_count(&endpoint.relay_produced);
    uint64_t gap=admission-previous;endpoint.last_poll=admission;++endpoint.source_polls;
    if(gap>endpoint.poll_gap_max)endpoint.poll_gap_max=gap;
    (void)source_owner_commit_attempt(s->index,elapsed,gap,elapsed-offset);
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
audio_result audio_pcm_endpoint_prepare(uint32_t generation,uint64_t due)
{
    audio_pcm_source_window window;
    audio_result r=audio_pcm_source_read_window(&source_owner,&window);
    if(r!=AUDIO_OK)return r;
    if(window.generation!=generation || due<window.origin_us)return AUDIO_E_STALE;
    uint64_t phase=(due-window.origin_us)%window.period_us;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    if(phase>AUDIO_WS63_PERIODIC_SOURCE_PHASE_US)return AUDIO_E_STALE;
#else
    if(phase)return AUDIO_E_STALE;
#endif
    uint64_t now=uapi_tcxo_get_us();
    if(now<due || now-(due-phase)>=window.period_us)return AUDIO_E_TIMEOUT;
    return audio_pcm_source_prepare(&source_owner,window.lease,now);
}
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
#include "ws63_turn_trace.h"
static int source_claim_live(uint32_t parent,uint32_t generation,uint32_t lease,unsigned *dirty)
{
    return parent==endpoint.parent_generation && generation==endpoint.tx.generation &&
        lease && lease==source_relay.lease && source_relay.generation==generation &&
        endpoint.phase==STREAM && !endpoint.pending && !endpoint.fault && !endpoint.stop_requested &&
        !endpoint.busy && !endpoint.callback_depth && !endpoint.source_alignment_pending &&
        !source_attempt.pending && !endpoint.relay_pending && !source_relay.accounted &&
        !source_relay.claim_before_us && ws63_native_work_host_source_allowed(parent,generation,dirty);
}
static uint64_t source_claim_fence(uint32_t generation,uint32_t index,uint64_t *now,uint64_t *host_deadline,
    ws63_turn_edge *trace,unsigned *play_ready)
{
    unsigned allow_held=play_ready?*play_ready:0;
    if(play_ready)*play_ready=0;
    uint64_t rx=0,sink=0;
    audio_result r=audio_ws63_host_next_receive(generation,&rx);
    audio_result p=audio_backend_next_playout(endpoint.context,generation,&sink);
    if((r!=AUDIO_OK && r!=AUDIO_E_BUSY) || (p!=AUDIO_OK && p!=AUDIO_E_BUSY)) {
        ws63_turn_note(trace,TURN_OWNER);return 0;
    }
    uint64_t at=uapi_tcxo_get_us();
    const uint32_t lead=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US;
    if(!at || at>UINT64_MAX-lead){ws63_turn_note(trace,TURN_OWNER);return 0;}
    if(r==AUDIO_OK && rx<=at+lead){
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP) && \
    defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
        if(allow_held && rx<=at && p==AUDIO_OK && sink<=at &&
           audio_ws63_latest_start(sink,AUDIO_WS63_PERIODIC_CONSUME_US)<audio_ws63_dispatch_start(rx)) {
            *now=at;
            *play_ready=2u;
            return 0;
        }
#else
        (void)allow_held;
#endif
        if(trace && rx<=at)ws63_turn_count(trace,&trace->held_due);
        ws63_turn_note(trace,TURN_HELD);return 0;
    }
    if(p==AUDIO_OK && sink<=at+lead){
        if(play_ready && sink<=at && (allow_held || r==AUDIO_E_BUSY)) {
            *now=at;
            *play_ready=1u;
            return 0;
        }
        if(trace && sink<=at)ws63_turn_count(trace,&trace->sink_due);
        ws63_turn_note(trace,TURN_PLAY);return 0;
    }
    uint32_t remaining=audio_pcm_source_slot_remaining(endpoint.origin,endpoint.format.interval_us,index,at);
    if(!remaining || at>UINT64_MAX-remaining){ws63_turn_note(trace,TURN_OWNER);return 0;}
    uint64_t due=p==AUDIO_OK?sink:0;
    if(r==AUDIO_OK && (!due || rx<due))due=rx;
    uint64_t fence=at+remaining;
    if(due && due-lead<fence)fence=due-lead;
    *now=at;*host_deadline=due;
    return fence;
}
typedef struct { unsigned live,prepared;uint32_t index; } source_claim_probe;
static int claim_prepared(uint32_t parent,uint64_t *host_due,source_claim_probe *probe,unsigned edge,
    ws63_turn_edge *trace,audio_pcm_play_pass *pass)
{
#ifndef WS63_AUDIO_PCM_TX_RESERVE
    (void)edge;
#endif
    if(!host_due)return AUDIO_E_ARGUMENT;
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(parent!=endpoint.parent_generation)return AUDIO_E_STALE;
    uint32_t generation=endpoint.tx.generation,lease=source_relay.lease;
    unsigned dirty=0;
    if(!source_claim_live(parent,generation,lease,&dirty))
        return ws63_turn_note(trace,dirty&8u?TURN_DIRTY_CONTROL:dirty&16u?TURN_DIRTY_RX:TURN_OWNER);
    /* The core and the source scratch use the same IRQ lock. The actual
     * claim rechecks the prepared ordinal and live lease. */
    unsigned key=osal_irq_lock();uint64_t prepared_at=source_owner.prepared_done;
    int prepared=prepared_at!=0;
    uint32_t index=source_owner.prepared_index;osal_irq_restore(key);
    if(probe)*probe=(source_claim_probe){1,(unsigned)prepared,index};
    if(!prepared)return ws63_turn_note(trace,TURN_EMPTY);
    uint64_t now,host_deadline;
    unsigned *attempt=NULL;
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    unsigned play_ready=0;
    /* Only the authenticated checkpoint and pre-PUBLIC can share this
     * one opportunity. A refused attempt still spends this poll's token. */
    if((edge==1 || probe) && pass && pass->live && !pass->tried) {
        play_ready=edge==1 && !probe;
        attempt=&play_ready;
    }
#else
    (void)pass;
#endif
    uint64_t fence=source_claim_fence(generation,index,&now,&host_deadline,trace,attempt);
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    if(play_ready) {
        /* A genuinely due digital sink wins. One attempt only, before
         * claiming a ticket. Its callback may invalidate the source. */
        /* The AUTH checkpoint can see a late previous slot while the
         * relay prepares a successor. Do not spend the shared opportunity
         * on an old ordinal. The owner rechecks it immediately before TX. */
        if(probe && (prepared_at>now ||
           !audio_pcm_source_slot_remaining(endpoint.origin,endpoint.format.interval_us,index,now)
#ifdef WS63_AUDIO_PCM_TX_RESERVE
           || audio_service_session_pcm_window_open(parent,generation,endpoint.origin,index,now)<0
#endif
          ))return 0;
        pass->tried=1;
        if(!pass->live(parent,pass->connection))return ws63_turn_note(trace,TURN_CONTROL);
        r=audio_service_session_play_due(parent,generation,probe!=NULL);
        if(r==AUDIO_E_BUSY) {
            if(trace)ws63_turn_count(trace,&trace->sink_due);
            return ws63_turn_note(trace,TURN_PLAY);
        }
        if(r!=AUDIO_OK){ws63_turn_note(trace,TURN_OWNER);return r;}
        if(!pass->live(parent,pass->connection))return ws63_turn_note(trace,TURN_CONTROL);
        if(probe && audio_get_state(endpoint.context)!=AUDIO_STREAMING)return 0;
        if(!source_claim_live(parent,generation,lease,&dirty))
            return ws63_turn_note(trace,dirty&8u?TURN_DIRTY_CONTROL:dirty&16u?TURN_DIRTY_RX:TURN_OWNER);
#if defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
        if(play_ready==2u) {
            endpoint.busy=1;
            r=audio_service_session_body_held_rx(generation);
            endpoint.busy=0;
            if(r!=AUDIO_OK){ws63_turn_note(trace,TURN_OWNER);return r;}
            if(!pass->live(parent,pass->connection))return ws63_turn_note(trace,TURN_CONTROL);
            if(!source_claim_live(parent,generation,lease,&dirty))
                return ws63_turn_note(trace,dirty&8u?TURN_DIRTY_CONTROL:dirty&16u?TURN_DIRTY_RX:TURN_OWNER);
        }
#endif
        fence=source_claim_fence(generation,index,&now,&host_deadline,trace,NULL);
    }
#endif
    if(!fence)return 0;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    const ws63_turn_callback *prior=NULL;
#ifdef WS63_TURN_RX_GAP
    if(edge==2 && !endpoint.stop_requested && !endpoint.callback_depth)
        prior=&endpoint.last_valid;
#endif
    if(edge) {
        if(!audio_service_session_pcm_turn(parent,generation,endpoint.origin,index,now,edge,trace,prior))return 0;
    } else if(audio_service_session_pcm_window_open(parent,generation,endpoint.origin,index,now)<0)return 0;
#endif
    audio_pcm_source_window window;
    if(audio_pcm_source_read_window(&source_owner,&window)!=AUDIO_OK ||
       window.generation!=generation || window.lease!=lease)return ws63_turn_note(trace,TURN_OWNER);
    /* A speculative pass must not run a completion callback in the
     * middle of an appointment. Leave credit collection to the normal pass. */
    if(edge && !window.credits)return ws63_turn_note(trace,TURN_CREDIT);
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
    if(play_ready && !window.credits)return 0; /* no second callback on this new edge */
#endif
    if(!window.credits && source_relay.credit_index_next<=index) {
        /* May invoke sent callbacks. Collect at most once for this ordinal.
         * Recheck STOP and urgent work using fresh time before copying PCM. */
        source_relay.credit_index_next=index+1u;
        audio_source_credit_observation credit;
        r=audio_ws63_host_collect_retired(generation,&credit);
        uint32_t restored=credit.after>credit.before?credit.after-credit.before:0;
        ++endpoint.credit_polls;
        endpoint.credit_checks+=credit.checked;endpoint.credit_collected+=credit.native_collected;
        endpoint.credit_restored+=restored;
        endpoint.host_source_credit.checks+=credit.checked;
        endpoint.host_source_credit.collected+=credit.native_collected;
        endpoint.host_source_credit.restored+=restored;
        if(r!=AUDIO_OK && r!=AUDIO_E_BUSY) {
            ++endpoint.credit_errors;++endpoint.host_source_credit.errors;return r;
        }
        if(!source_claim_live(parent,generation,lease,NULL))return 0;
        uint64_t after=source_claim_fence(generation,index,&now,&host_deadline,NULL,NULL);
        if(!after || now>=fence || audio_get_state(endpoint.context)!=AUDIO_STREAMING)return 0;
        if(after<fence)fence=after;
    }
    source_relay.claim_before_us=fence;
    audio_pcm_source_record *record=&source_attempt.record;
    *record=(audio_pcm_source_record){0};
    r=audio_pcm_source_claim_prepared(&source_owner,lease,index,now,record);
    source_relay.claim_before_us=0;
    if(!record->lease) {
        ws63_turn_note(trace,TURN_RACE);
        return r==AUDIO_E_BUSY || r==AUDIO_E_STATE || r==AUDIO_E_STALE?0:r;
    }
    ws63_turn_note(trace,r==AUDIO_OK && record->ticket?TURN_BOUND:TURN_RACE);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    if(edge && r==AUDIO_OK && record->ticket)audio_service_session_pcm_turn_bind(record->ticket,edge);
#endif

    source_attempt.parent=parent;source_attempt.generation=generation;source_attempt.owner=source_owner.id;
    source_attempt.generation_enter_us=record->entered_us;source_attempt.admission_us=now;
    source_attempt.producer_exit_us=record->generated_us;
    source_attempt.submitted_us=record->submit_called?record->returned_us:0;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    ws63_source_release *release=&source_attempt.release;
    *release=(ws63_source_release){0};
    if(source_owner.status.generated<=WS63_SOURCE_JOB_SAMPLES) {
        (void)ws63_native_work_source_release_read(generation,record->scheduled_us,release);
        if(release->fired_us>record->generated_us)*release=(ws63_source_release){0};
    }
#endif
    ws63_native_work_note_host_prepared_source();
    source_attempt.host_claimed=1;source_attempt.pending=1;
    *host_due=host_deadline;
    return 1; /* the normal Host priority poll imports this note before flushing */
}
int audio_pcm_endpoint_claim_prepared(uint32_t parent,uint64_t *host_due)
{
    return claim_prepared(parent,host_due,NULL,0,NULL,NULL);
}
#ifdef WS63_AUDIO_PCM_TX_RESERVE
int audio_pcm_endpoint_claim_turn(uint32_t parent,uint64_t *host_due,unsigned edge,ws63_turn_edge *trace,audio_pcm_play_pass *pass)
{
    if(edge<1 || edge>2)return AUDIO_E_ARGUMENT;
    return claim_prepared(parent,host_due,NULL,edge,trace,pass);
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
int audio_pcm_endpoint_claim_after_auth(uint32_t parent,uint64_t *host_due,audio_pcm_play_pass *pass)
{
    if(endpoint.phase!=STREAM || !endpoint.tx.generation)return 0;
    const uint32_t generation=endpoint.tx.generation;
    source_claim_probe probe={0};
    int result=claim_prepared(parent,host_due,&probe,0,NULL,pass);
    ws63_native_work_auth_note(parent,generation,probe.live,probe.prepared,probe.index,result);
    return result;
}
#endif
#endif
/* Registered existing relay only. No native/Host/timer API, callback or print.
 * The existing work reservation still excludes concurrent Host execution. */
void audio_pcm_endpoint_produce(void *unused)
{
    (void)unused;
    if(!ws63_native_work_producer_owned())return;
    uint64_t now=uapi_tcxo_get_us(); /* first clock after the exclusive lease check */
    audio_pcm_source_window window;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(!source_relay.lease || source_attempt.pending || source_relay.accounted || source_relay.running ||
       audio_pcm_source_read_window(&source_owner,&window)!=AUDIO_OK ||
       window.generation!=source_relay.generation || window.lease!=source_relay.lease)return;
    uint64_t host_due=source_relay.host_due_us;
#else
    if(!endpoint.have_owner || endpoint.busy || endpoint.callback_depth || endpoint.relay_pending ||
       endpoint.phase!=STREAM || endpoint.pending || endpoint.fault || endpoint.stop_requested ||
       endpoint.source_alignment_pending)return;
    if(audio_get_state(endpoint.context)!=AUDIO_STREAMING)return;
    window=(audio_pcm_source_window){.origin_us=endpoint.origin,
        .duration_us=SOURCE_DURATION_US+(endpoint.node==1?0:UINT64_C(7000000)),
        .generation=endpoint.tx.generation,.period_us=endpoint.format.interval_us,
        .next=endpoint.next,.generated=endpoint.source_run.generated};
    if(window.generation!=audio_backend_generation(endpoint.context))return;
    uint64_t host_due=endpoint.relay_host_due_us;
#endif
    uint32_t reasons=0;
    if(ws63_native_work_producer_reasons(&reasons)!=AUDIO_OK)return;
    if(!now || !window.origin_us || !window.period_us)return;
    /* Preserve urgent native RX/control and the existing sink/periodic axis.
     * This read can defer source work, never authorize a receive or clear a
     * notification. The Host revisits the same absolute source when still due. */
    int held=(reasons&24u) || (host_due && now>=host_due);
    source_due_observe(&window,now,reasons,host_due,held);
    if(held) {
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
        relay_count(&endpoint.relay_deferred);
#endif
        return;
    }
    if(now<window.origin_us)return;
    uint64_t elapsed=now-window.origin_us;
    if(elapsed>=window.duration_us)return;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* start bounds the last ordinal below UINT32_MAX. Screen for due work
     * without dividing on every relay wake. The owner still rechecks the
     * lease and resolves the actual slot before and after generation. */
    uint64_t advance=(uint64_t)window.next*window.period_us;
    if(elapsed<advance)return;
#else
    uint32_t index=(uint32_t)(elapsed/window.period_us);
    if(index<window.next)return;
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    /* Leave a single prepared copy in the existing scratch, for the Host
     * callback that this same producer wake already publishes. */
#ifdef WS63_AUDIO_PCM_TX_RESERVE
    /* Until the previous delivery grace has elapsed, even a source with
     * credits is preparation-only. The existing Host claim rechecks the
     * live stream, urgent RX/control bits, sink deadline and credit before
     * the one authorized submission. A jump uses its own absolute slot. */
    uint64_t age=elapsed-advance;
    if(age>=window.period_us)age%=window.period_us;
    if(age<AUDIO_WS63_PERIODIC_RESPONSE_US) {
        audio_result ready=audio_pcm_source_prepare(&source_owner,window.lease,now);
        ws63_native_work_note_source_preparation(ready);
        return;
    }
#endif
    if(!window.credits) {
        audio_result prepared=audio_pcm_source_prepare(&source_owner,window.lease,now);
        ws63_native_work_note_source_preparation(prepared);
        if(prepared==AUDIO_OK || prepared==AUDIO_E_BUSY)return;
    }
#endif
#ifndef WS63_AUDIO_PCM_SOURCE_OWNER
    uint64_t previous=endpoint.source_polls?endpoint.last_poll:window.origin_us;
    if(now<previous)return;
    uint64_t gap=now-previous;endpoint.last_poll=now;++endpoint.source_polls;
    if(gap>endpoint.poll_gap_max)endpoint.poll_gap_max=gap;
#endif
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    ws63_source_release *release=&source_attempt.release;
#else
    ws63_source_release release_storage;
    ws63_source_release *release=&release_storage;
#endif
    *release=(ws63_source_release){0};
    /* Only the first4 actual source attempts in this stream. Capture BEFORE
     * generation and carry it with that exact relay job through cancellation
     * or a later Host publication, rather than rereading the latest IRQ then.
     * An IRQ between `now` and this copy is classified independently as after
     * producer entry. It cannot be promoted to this job's wake cause. */
    if(window.generated<WS63_SOURCE_JOB_SAMPLES) {
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
        /* Only a skipped slot in the trace prefix needs the exact quotient. */
        uint32_t index=elapsed-advance<window.period_us?window.next:(uint32_t)(elapsed/window.period_us);
#endif
        (void)ws63_native_work_source_release_read(window.generation,
            window.origin_us+(uint64_t)index*window.period_us,release);
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_relay.running=1;
    source_attempt.parent=source_relay.parent;source_attempt.generation=window.generation;
    source_attempt.owner=source_owner.id;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    source_attempt.host_claimed=0;
#endif
    source_attempt.generation_enter_us=uapi_tcxo_get_us();
    source_attempt.record=(audio_pcm_source_record){0};
    audio_result result=audio_pcm_source_poll_observed(&source_owner,window.lease,now,&source_attempt.record);
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    source_attempt.admission_us=now;
    if(source_attempt.record.prepared) {
        source_attempt.generation_enter_us=source_attempt.record.entered_us;
        ws63_native_work_note_prepared_source();
    }
#endif
    source_attempt.record.result=result; /* also retain an error before the core claimed an attempt */
    source_attempt.submitted_us=source_attempt.record.submit_called?uapi_tcxo_get_us():0;
    source_attempt.producer_exit_us=uapi_tcxo_get_us();
    source_attempt.pending=1;source_relay.running=0;
#else
    endpoint.relay_running=endpoint.busy=1;
    endpoint.relay_enter_us=now;
    (void)source_generate(index,elapsed,gap);
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    endpoint.relay_job.release=*release;
#endif
    endpoint.relay_job.producer_exit_us=uapi_tcxo_get_us();
    endpoint.relay_pending=1;relay_count(&endpoint.relay_produced);
    endpoint.relay_running=endpoint.busy=0;
#endif
}
#endif

/* Keep the serialized entry/owned worker boundary visible in the ELF for
 * call-edge and stack audits, independently of scratch-buffer optimization. */
static __attribute__((noinline)) int pcm_endpoint_poll_owned(void)
{
    if(!endpoint.context || !endpoint.parent_generation)return AUDIO_E_STATE;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(endpoint.fault || endpoint.phase==DONE) {
        source_run_closed(endpoint.fault?4u:5u);
        audio_result cancel=ws63_native_deadline_cancel();if(cancel!=AUDIO_OK)endpoint_fault_set(cancel,__LINE__);
        report();return endpoint.fault?endpoint.fault:(endpoint.report_captured?1:0);
    }
    if(endpoint.stop_requested && uapi_tcxo_get_us()>=endpoint.stop_due) {
        endpoint_fault_set(AUDIO_E_TIMEOUT,__LINE__);
        (void)ws63_native_deadline_cancel();
        (void)audio_backend_fault(endpoint.context,AUDIO_E_TIMEOUT);
        return endpoint.fault; /* retain core/native objects until real retirement */
    }
    /* A peer STOP also enters WAIT_STOP, without our local pending request.
     * Every owner turn must retain the next sink wake until its tail is done. */
    if(endpoint.phase==WAIT_STOP) {
        audio_result r=arm_stop_deadline(NULL);if(r!=AUDIO_OK)endpoint_fault_set(r,__LINE__);
        return endpoint.fault;
    }
    if(endpoint.pending) {
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
        if(endpoint.phase==START) {
            audio_result r=arm_pending_start_receive();
            if(r!=AUDIO_OK){endpoint_fault_set(r,__LINE__);return r;}
        }
#endif
        return 0;
    }
    audio_operation op=AUDIO_DISCOVER;
    switch(endpoint.phase) {
    case DISCOVER:op=AUDIO_DISCOVER;break;
    #if WS63_AUDIO_PCM_RECONFIGURE
    case FOLLOW_CONFIG: {
        if(uapi_tcxo_get_us()>=endpoint.reconfigure_due) { endpoint_fault_set(AUDIO_E_TIMEOUT,__LINE__);return endpoint.fault; }
        audio_pcm_format selected;audio_result r=audio_ws63_host_peer_format(&selected);
        if(r==AUDIO_E_BUSY)return 0;
        if(r!=AUDIO_OK) { endpoint_fault_set(r,__LINE__);return r; }
        /* Commit the copied format only after the actual peer AP pair passed
         * platform admission. Pool capacity alone never opens another mode. */
        endpoint.format=selected;endpoint.phase=CONFIGURE;
        op=AUDIO_CONFIGURE;break;
    }
#endif
    case CONFIGURE:op=AUDIO_CONFIGURE;break;
    case ENABLE:op=AUDIO_ENABLE;break;
    case START:
#if WS63_AUDIO_PCM_RECONFIGURE
        if(endpoint.node==2 && completed_cycles==PCM_CYCLE_LIMIT-1u) {
            audio_result r=audio_ws63_host_follow(0);
            if(r!=AUDIO_OK) { endpoint_fault_set(r,__LINE__);return r; }
        }
#endif
        op=AUDIO_START;break;
    case RELEASE:op=AUDIO_RELEASE;break;
    case STREAM: {
        /* Peer STOP closes public admission before its asynchronous completion.
         * Do not generate another frame or rearm the source while it retires. */
        if(audio_get_state(endpoint.context)==AUDIO_STOPPING) {
            return source_stop_gate();
        }
        if(endpoint.stop_requested) { op=AUDIO_STOP;break; }
#ifndef WS63_AUDIO_PCM_RELAY_SOURCE
        /* A native retirement may arrive after the regular Host poll but
         * before this producer. Only the actual owning task can take DONE and
         * update public credit. One bounded pass, no submit retry or wait. */
        audio_source_credit_observation credit;
        ++endpoint.credit_polls;
        audio_result collected=audio_ws63_host_collect_retired(endpoint.tx.generation,&credit);
        endpoint.credit_checks+=credit.checked;endpoint.credit_collected+=credit.native_collected;
        if(credit.checked && credit.after>credit.before)endpoint.credit_restored+=credit.after-credit.before;
        if(collected!=AUDIO_OK && collected!=AUDIO_E_BUSY) {
            ++endpoint.credit_errors;endpoint_fault_set(collected,__LINE__);return collected;
        }
        if(endpoint.fault)return endpoint.fault;
        if(audio_get_state(endpoint.context)==AUDIO_STOPPING)return source_stop_gate();
        if(endpoint.phase!=STREAM)return 0; /* callbacks may advance lifecycle */
#endif
        /* Relay already copied this SDU before Host entry. The legacy credit
         * helper can run a full public poll and transmit that copy before the
         * explicit source flush. Keep fresh native/session/credit collection
         * in that flush and the regular Host poll, with all original guards. */
        uint64_t now=uapi_tcxo_get_us();
        if(endpoint.source_alignment_pending) {
            audio_result r=source_alignment_poll(&now);
            if(r==AUDIO_E_BUSY && endpoint.alignment.arm_result==AUDIO_OK)return 0;
            if(r!=AUDIO_OK) { endpoint_fault_set(r,__LINE__);return r; }
        }
        if(endpoint.source_origin_wait) {
            if(now<endpoint.origin) {
                audio_result r=arm_stream_deadline(endpoint.origin,0);
                if(r!=AUDIO_OK)endpoint_fault_set(r,__LINE__);
                return endpoint.fault;
            }
            endpoint.source_origin_wait=0;
        }
        if(
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
           !source_before_flush &&
#endif
           now>=endpoint.last_stack && now-endpoint.last_stack>=1000000u) {
            endpoint.last_stack=now;
            audio_result stack=ws63_host_stack_checkpoint(6,1);
            if(stack!=AUDIO_OK) { endpoint_fault_set(stack,__LINE__);return stack; }
        }
        if(now<endpoint.origin) { endpoint_fault_set(AUDIO_E_STALE,__LINE__);(void)ws63_native_deadline_cancel();return endpoint.fault; }
        uint64_t elapsed=now-endpoint.origin;
        if(elapsed>=SOURCE_DURATION_US && endpoint.node==1) { op=AUDIO_STOP;break; }
        /* Bound peer STOP failure independently of the configured run duration. */
        if(elapsed>=SOURCE_DURATION_US+UINT64_C(7000000)) { endpoint_fault_set(AUDIO_E_TIMEOUT,__LINE__);(void)ws63_native_deadline_cancel();return endpoint.fault; }
#ifdef WS63_AUDIO_QUERY_MEDIA
        /* Bound the follower's source too. The peer still owns STOP and
         * RELEASE; continue RX, playout and credit collection on this task. */
        if(elapsed>=SOURCE_DURATION_US) {
            source_run_closed(1); /* local end of production only */
            audio_result arm=arm_stream_deadline(endpoint.origin+SOURCE_DURATION_US+UINT64_C(7000000),0);
            if(arm!=AUDIO_OK)endpoint_fault_set(arm,__LINE__);
            return endpoint.fault;
        }
#endif
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
        audio_result arm=source_arm_before_flush(stream_source_wake_due(now));
#else
        uint64_t due=stream_source_wake_due(now);
        audio_result arm=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
        if(source_before_flush && source_relay.lease && source_relay.generation==endpoint.tx.generation) {
            /* Keep Host RX/sink obligations armed through TX. The normal
             * post-flush selector recomputes both from current state. */
            arm=ws63_native_deadline_prearm_source(endpoint.tx.generation,due,*source_before_flush);
        }
#endif
        if(arm==AUDIO_E_BUSY)arm=arm_stream_deadline(due,0);
#endif
        if(arm!=AUDIO_OK)endpoint_fault_set(arm,__LINE__);
        return endpoint.fault;
#else
        uint64_t previous=endpoint.source_polls?endpoint.last_poll:endpoint.origin;
        if(now<previous) { endpoint_fault_set(AUDIO_E_STALE,__LINE__);(void)ws63_native_deadline_cancel();return endpoint.fault; }
        uint64_t gap=now-previous;endpoint.last_poll=now;++endpoint.source_polls;
        if(gap>endpoint.poll_gap_max)endpoint.poll_gap_max=gap;
        uint32_t index=(uint32_t)(elapsed/endpoint.format.interval_us);
        if(index<endpoint.next) {
            audio_result arm=arm_stream_deadline(endpoint.origin+(uint64_t)endpoint.next*endpoint.format.interval_us,0);
            if(arm!=AUDIO_OK)endpoint_fault_set(arm,__LINE__);
            return endpoint.fault;
        }
        (void)source_generate(index,elapsed,gap);
        audio_result arm=!endpoint.fault?
            arm_stream_deadline(endpoint.origin+(uint64_t)endpoint.next*endpoint.format.interval_us,0):
            ws63_native_deadline_cancel();
        if(arm!=AUDIO_OK)endpoint_fault_set(arm,__LINE__);
        return endpoint.fault;
#endif
    }
    default:return 0; /* peer-owned asynchronous STOP/RELEASE */
    }
    if(op==AUDIO_STOP || op==AUDIO_RELEASE) {
        if(op==AUDIO_STOP)source_run_closed(1); /* local decision, before request */
        audio_result cancel=ws63_native_deadline_cancel();
        if(cancel!=AUDIO_OK) { endpoint_fault_set(cancel,__LINE__);return cancel; }
    }
    if(endpoint.last_request!=(unsigned)op+1u) {
        endpoint.last_request=(unsigned)op+1u;
        audio_result stack=ws63_host_stack_checkpoint((unsigned)op,0);
        if(stack!=AUDIO_OK) { endpoint_fault_set(stack,__LINE__);return stack; }
    }
    audio_result r=
#if WS63_AUDIO_PCM_STOP_CANCEL
        op==AUDIO_STOP?audio_request_stop(endpoint.context,AUDIO_STOP_CANCEL):
#endif
        audio_request(endpoint.context,op,op==AUDIO_CONFIGURE?&endpoint.format:NULL);
    if(r==AUDIO_OK) {
        endpoint.pending=1;if(op==AUDIO_STOP) {
            endpoint.phase=WAIT_STOP;
            audio_result armed=arm_stop_deadline(NULL);if(armed!=AUDIO_OK)endpoint_fault_set(armed,__LINE__);
        }
#if WS63_AUDIO_PCM_MULTI_CYCLES
        if(op==AUDIO_START && completed_cycles<PCM_CYCLE_LIMIT) {
            cycle_core_begin(&cycles[completed_cycles].core);
            cycles[completed_cycles].request_us=uapi_tcxo_get_us();
            cycles[completed_cycles].request_generation=audio_backend_generation(endpoint.context);
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
            cycles[completed_cycles].pending_rx=(pcm_pending_rx){.generation=cycles[completed_cycles].request_generation};
#endif
        }
#endif
    }
    else if(r!=AUDIO_E_BUSY)endpoint_fault_set(r,__LINE__);
    return 0;
}

int audio_pcm_endpoint_poll(void)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(endpoint.phase==PARKED)return 0;
    endpoint.busy=1;int result=pcm_endpoint_poll_owned();endpoint.busy=0;return result;
}
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
int audio_pcm_endpoint_handoff_ready(uint32_t parent)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(!parent)return AUDIO_E_ARGUMENT;
    if(parent!=endpoint.parent_generation)return AUDIO_E_STALE;
    if(endpoint.phase!=STREAM || endpoint.pending || endpoint.fault || endpoint.stop_requested ||
       endpoint.source_alignment_pending || audio_get_state(endpoint.context)!=AUDIO_STREAMING)return 0;
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    if(!audio_service_session_pcm_idle_eligible(endpoint.tx.generation))return 0;
#endif
    /* Rearm and RX service can cross the sink target after the TX flush
     * checked it. Keep this turn's normal control and full poll if due.
     * Only that poll can discard stale slots and consume the current one. */
    uint64_t due=0;
    r=audio_backend_next_playout(endpoint.context,endpoint.tx.generation,&due);
    if(r==AUDIO_E_BUSY)return 1; /* No active playback clock. */
    if(r==AUDIO_E_STATE)return 0; /* The full poll owns a latched fault. */
    if(r!=AUDIO_OK)return r;
    uint64_t now=uapi_tcxo_get_us();
    return now && now>=endpoint.last_poll && now>=endpoint.source_run.last_us && now<due;
}
static void priority_count(uint32_t *value)
{ if(*value==UINT32_MAX)endpoint.priority.saturated=1;else ++*value; }
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
#if !defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
#error Prepared TX ordering requires the existing relay and BODY task service
#endif
static void tx_order_count(uint32_t *value)
{ if(*value==UINT32_MAX)endpoint.tx_order.saturated=1;else ++*value; }
audio_result audio_pcm_endpoint_prepared_tx_first(uint32_t parent,unsigned *preferred,uint64_t *host_due)
{
    if(!preferred || !parent)return AUDIO_E_ARGUMENT;
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(parent!=endpoint.parent_generation)return AUDIO_E_STALE;
    *preferred=0;tx_order_count(&endpoint.tx_order.checks);
    if(endpoint.phase!=STREAM || endpoint.pending || endpoint.fault || endpoint.stop_requested ||
       !endpoint.relay_pending || endpoint.source_alignment_pending || endpoint.relay_job.phase_mask!=1 ||
       endpoint.relay_job.result!=AUDIO_OK || !endpoint.relay_job.ticket ||
       endpoint.relay_job.parent!=parent || endpoint.relay_job.generation!=endpoint.tx.generation ||
       endpoint.tx.generation!=audio_backend_generation(endpoint.context) ||
       audio_get_state(endpoint.context)!=AUDIO_STREAMING) {
        tx_order_count(&endpoint.tx_order.gated);return AUDIO_OK;
    }
    uint64_t receive=0,sink=0;
    r=audio_ws63_host_next_receive(endpoint.tx.generation,&receive);
    if(r!=AUDIO_OK && r!=AUDIO_E_BUSY) {tx_order_count(&endpoint.tx_order.unknown);return AUDIO_OK;}
    audio_result p=audio_backend_next_playout(endpoint.context,endpoint.tx.generation,&sink);
    if(p!=AUDIO_OK && p!=AUDIO_E_BUSY) {tx_order_count(&endpoint.tx_order.unknown);return AUDIO_OK;}
    /* Shared declared Host/clock model, NOT an IRQ/physical worst-case bound.
     * Query NOW after both read-only deadlines. Failure/near-deadline keeps
     * the original RX-first order, never shifts a protocol or sink target. */
    uint64_t now=uapi_tcxo_get_us();
    const uint32_t lead=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US;
    if(!now || now>UINT64_MAX-lead || (r==AUDIO_OK && !receive) || (p==AUDIO_OK && !sink)) {
        tx_order_count(&endpoint.tx_order.clock_invalid);return AUDIO_OK;
    }
    if(r==AUDIO_OK && receive<=now+lead) {tx_order_count(&endpoint.tx_order.receive_urgent);return AUDIO_OK;}
    if(p==AUDIO_OK && sink<=now+lead) {tx_order_count(&endpoint.tx_order.sink_urgent);return AUDIO_OK;}
    *preferred=1;tx_order_count(&endpoint.tx_order.preferred);
    if(host_due) {
        *host_due=p==AUDIO_OK?sink:0;
        if(r==AUDIO_OK && (!*host_due || receive<*host_due))*host_due=receive;
    }
    if(endpoint.tx_order.used<4) {
        unsigned n=endpoint.tx_order.used++;
        endpoint.tx_order.sample[n].now=now;endpoint.tx_order.sample[n].receive=r==AUDIO_OK?receive:0;
        endpoint.tx_order.sample[n].sink=p==AUDIO_OK?sink:0;
        endpoint.tx_order.sample[n].generation=endpoint.tx.generation;
        endpoint.tx_order.sample[n].ticket=endpoint.relay_job.ticket;
    }
    return AUDIO_OK;
}
#endif
int audio_pcm_endpoint_poll_priority(uint32_t parent,unsigned *ran,const uint64_t *host_due)
{
#ifndef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    (void)host_due;
#endif
    if(!ran || !parent)return AUDIO_E_ARGUMENT;
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(parent!=endpoint.parent_generation)return AUDIO_E_STALE;
    *ran=0;priority_count(&endpoint.priority.checks);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(source_attempt.pending)return endpoint.fault?endpoint.fault:AUDIO_E_BUSY;
#endif
    if(!endpoint.relay_pending){priority_count(&endpoint.priority.gated);return 0;}
    r=ws63_native_work_source_external(&endpoint.relay_job);
    if(r!=AUDIO_OK){priority_count(&endpoint.priority.query_errors);return r;}
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_relay.accounted=0;
#endif
    endpoint.relay_pending=0;*ran=1;priority_count(&endpoint.priority.runs);
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    endpoint.arm_defer.before_flush=1;
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    if(endpoint.relay_job.result==AUDIO_OK && endpoint.relay_job.phase_mask==1)
        source_before_flush=host_due;
#endif
    int result=audio_pcm_endpoint_poll();
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    source_before_flush=NULL;
#endif
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    endpoint.arm_defer.before_flush=0;
#endif
    if(result<0)priority_count(&endpoint.priority.poll_errors);
    return result;
#else
    if(endpoint.phase!=STREAM || endpoint.pending || endpoint.fault || endpoint.stop_requested ||
       endpoint.source_alignment_pending || audio_get_state(endpoint.context)!=AUDIO_STREAMING) {
        priority_count(&endpoint.priority.gated);return 0;
    }
    uint64_t now=uapi_tcxo_get_us();
    uint64_t advance=(uint64_t)endpoint.next*endpoint.format.interval_us;
    if(!now || !endpoint.origin || !endpoint.format.interval_us || endpoint.origin>UINT64_MAX-advance ||
       endpoint.tx.generation!=audio_backend_generation(endpoint.context)) {
        priority_count(&endpoint.priority.query_errors);return AUDIO_E_DATA;
    }
    /* Startup's future origin and ordinary local STOP/fault boundaries remain
     * owned by the normal tail. Do not generate early, slide origin, extend a
     * deadline or retarget a frame merely because Host entered this callback. */
    if(now<endpoint.origin || now<endpoint.origin+advance ||
       (endpoint.node==1 && now-endpoint.origin>=SOURCE_DURATION_US) ||
       now-endpoint.origin>=SOURCE_DURATION_US+UINT64_C(7000000)) {
        priority_count(&endpoint.priority.gated);return 0;
    }
    *ran=1;priority_count(&endpoint.priority.runs);
    int result=audio_pcm_endpoint_poll(); /* fresh credit/STOP/state/time checks, same producer */
    if(result<0)priority_count(&endpoint.priority.poll_errors);
    return result;
#endif
}
#endif
#ifdef WS63_AUDIO_PCM_POST_FLUSH_REARM
static void post_flush_count(uint32_t *value)
{ if(*value==UINT32_MAX)endpoint.post_flush.saturated=1;else ++*value; }
__attribute__((noinline)) audio_result audio_pcm_endpoint_rearm_after_flush(uint32_t parent)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(!parent || parent!=endpoint.parent_generation)return AUDIO_E_STALE;
    post_flush_count(&endpoint.post_flush.checks);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    (void)ws63_native_work_idle_offer(0,0,0);
#endif
    audio_state state=audio_get_state(endpoint.context);
    /* A flush may have completed STOP/RELEASE. Do not cancel an independently
     * owned setup/restart timer, or resurrect the old source after that edge. */
    if(endpoint.fault || (state!=AUDIO_STREAMING && state!=AUDIO_STOPPING) ||
       (state==AUDIO_STREAMING && (endpoint.phase!=STREAM || endpoint.source_alignment_pending))) {
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
        source_arm_settled(1); /* ordinary fault/lifecycle gate; no source resurrection */
#endif
        post_flush_count(&endpoint.post_flush.gated);return AUDIO_OK;
    }
    uint64_t source_due=0,advance=(uint64_t)endpoint.next*endpoint.format.interval_us;
    if(endpoint.tx.generation!=audio_backend_generation(endpoint.context) ||
       (state==AUDIO_STREAMING && (!endpoint.origin || !endpoint.format.interval_us ||
        endpoint.origin>UINT64_MAX-advance))) {
        post_flush_count(&endpoint.post_flush.errors);return AUDIO_E_DATA;
    }
    uint64_t rearm_now=uapi_tcxo_get_us();
    if(state==AUDIO_STREAMING && rearm_now>=endpoint.last_stack &&
       rearm_now-endpoint.last_stack>=1000000u) {
        endpoint.last_stack=rearm_now;
        audio_result stack=ws63_host_stack_checkpoint(6,1);
        if(stack!=AUDIO_OK) {
            endpoint_fault_set(stack,__LINE__);
            post_flush_count(&endpoint.post_flush.errors);
            return stack;
        }
        rearm_now=uapi_tcxo_get_us();
    }
    if(state==AUDIO_STREAMING)source_due=stream_source_wake_due(rearm_now);
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    ws63_deadline_snapshot before,after;
    audio_result previous=ws63_native_deadline_snapshot(&before);
#endif
    endpoint.busy=1;
    r=arm_stream_deadline(source_due,1);
    endpoint.busy=0;
    if(r!=AUDIO_OK){post_flush_count(&endpoint.post_flush.errors);return r;}
    post_flush_count(&endpoint.post_flush.accepted);
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    source_arm_settled(0); /* actual absolute selector succeeded, including STOP sink/cancel */
#endif
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    /* Pure metadata, no clock read or ISR work. First four earlier replacements
     * only; omitted is explicit. This proves timer selection, not its firing,
     * Host response, physical r1, air success or application delivery. */
    audio_result current=ws63_native_deadline_snapshot(&after);
    if(previous!=AUDIO_OK || current!=AUDIO_OK)post_flush_count(&endpoint.post_flush.snapshot_errors);
    else if(before.active && before.armed && !before.fault && after.active && after.armed && !after.fault &&
            before.generation==endpoint.tx.generation && after.generation==endpoint.tx.generation &&
            after.due_us<before.due_us) {
        post_flush_count(&endpoint.post_flush.earlier);
        unsigned i=endpoint.post_flush.records;
        if(i<4) {
            uint64_t recorded_source=source_due;
#if defined(WS63_AUDIO_PCM_SOURCE_OWNER) && defined(WS63_AUDIO_PCM_SOURCE_TIMER)
            if(recorded_source && after.due_us>recorded_source &&
               source_relay.lease && source_relay.generation==endpoint.tx.generation &&
               endpoint.format.interval_us && recorded_source<=UINT64_MAX-endpoint.format.interval_us)
                recorded_source+=endpoint.format.interval_us;
#endif
            endpoint.post_flush.rows[i].before_due=before.due_us;
            endpoint.post_flush.rows[i].after_due=after.due_us;
            endpoint.post_flush.rows[i].source_due=recorded_source;
            endpoint.post_flush.rows[i].generation=endpoint.tx.generation;
            endpoint.post_flush.rows[i].before_token=before.token;
            endpoint.post_flush.rows[i].after_token=after.token;
            endpoint.post_flush.rows[i].next=endpoint.next;
            ++endpoint.post_flush.records;
        } else post_flush_count(&endpoint.post_flush.omitted);
    } else post_flush_count(&endpoint.post_flush.other);
#endif
#if defined(WS63_AUDIO_PCM_IDLE_TIMEOUT) && !defined(WS63_AUDIO_PCM_SOURCE_TIMER)
    /* Reuse the already-read actual timer lease AFTER the normal selector.
     * Setup,STOP/drain,unsettled controls and origin alignment keep fallback.
     * This grants no radio/media admission; the relay revalidates the timer. */
    if(state==AUDIO_STREAMING && endpoint.phase==STREAM && !endpoint.pending && !endpoint.fault &&
       !endpoint.stop_requested && !endpoint.source_alignment_pending && !endpoint.source_origin_wait &&
       current==AUDIO_OK && after.active && after.armed && !after.fault &&
       after.generation==endpoint.tx.generation && audio_service_session_pcm_idle_eligible(endpoint.tx.generation))
        (void)ws63_native_work_idle_offer(after.generation,after.token,after.due_us);
#endif
    return AUDIO_OK;
}
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
#ifndef WS63_PCM_HELD_REARM
#error Channel tail RX requires the existing held RX guard and source timer
#endif
audio_result audio_pcm_endpoint_service_channel_tail(uint32_t parent,unsigned *attempted)
{
    *attempted=0;
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(!parent || parent!=endpoint.parent_generation)return AUDIO_E_STALE;
    if(endpoint.phase!=STREAM || endpoint.pending || endpoint.fault || endpoint.stop_requested)
        return AUDIO_OK;
    uint32_t stream=endpoint.tx.generation;
    uint64_t due;
    r=audio_ws63_host_next_receive(stream,&due);
    if(r==AUDIO_E_BUSY)return AUDIO_OK;
    if(r!=AUDIO_OK)return r;
    /* Read after the preemptible query. The real assembler still reads the
     * current clock at dispatch and applies its original cutoff. */
    uint64_t now=uapi_tcxo_get_us();
    if(!now)return AUDIO_E_DATA;
    if(now<due)return AUDIO_OK;
    *attempted=1;
    endpoint.busy=1;
    r=audio_service_session_body_held_rx(stream);
    endpoint.busy=0;
    return r==AUDIO_OK && endpoint.fault?endpoint.fault:r;
}
#endif
#ifdef WS63_AUDIO_PCM_DUE_SERVICE
static __attribute__((noinline)) audio_result endpoint_due_pass(pcm_due_stats *stats)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(endpoint.fault || endpoint.stop_requested)return AUDIO_OK;
    uint32_t generation=endpoint.tx.generation;
    uint64_t due=0;
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
    int starting=endpoint.phase!=STREAM || audio_get_state(endpoint.context)!=AUDIO_STREAMING;
    if(starting) {
        r=pending_start_receive(&generation,&due);
        if(r==AUDIO_E_BUSY)return AUDIO_OK;
        if(r!=AUDIO_OK)return r;
    }
#else
    if(endpoint.phase!=STREAM || audio_get_state(endpoint.context)!=AUDIO_STREAMING)return AUDIO_OK;
#endif
    if(stats->checks==UINT32_MAX)return AUDIO_E_RESOURCE;
    ++stats->checks;
    uint64_t now=uapi_tcxo_get_us();if(!now)return AUDIO_E_DATA;
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
    if(!starting)
#endif
        r=audio_ws63_host_next_receive(generation,&due);
    if(r==AUDIO_E_BUSY)return AUDIO_OK;
#if WS63_AUDIO_PCM_DUE_ENTRY
    /* The normal receive query is preemptable. Keep its cost in `now`, but
     * decide against a fresh clock so a deadline crossed in the query is not
     * deferred until the regular control prefix has run. */
    if(r==AUDIO_OK) {
        uint64_t checked=uapi_tcxo_get_us();
        if(!checked || checked<now)return AUDIO_E_DATA;
        if(checked<due)return AUDIO_OK;
    }
#else
    if(r==AUDIO_OK && now<due)return AUDIO_OK;
#endif
    if(r!=AUDIO_OK)return r;
    /* A held RX may already be due at entry, or become due during source work.
     * Retain the full normal channel
     * checks (parent, sync, STOP/RELEASE, retirement), not a raw RX bypass. */
    endpoint.busy=1;++stats->runs;
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
    if(starting) {
        pcm_pending_rx *s=&cycles[completed_cycles].pending_rx;
        if(s->due_passes==UINT32_MAX){endpoint.busy=0;return AUDIO_E_RESOURCE;}
        ++s->due_passes;
    }
#endif
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
    r=audio_service_session_channel_poll_due(generation);
#else
    r=audio_service_session_channel_poll();
#endif
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
    /* Early due work only moves owned RX. The ordinary Host turn owns START
     * progress/completion; its legitimate pending BUSY is not a media fault.
     * Do not pump the public core here or normalize unrelated BUSY/errors. */
    int core_allowed=!starting;
#elif defined(WS63_AUDIO_PCM_CONTROL_DUE)
    int core_allowed=1;
#endif
    if(r==AUDIO_E_BUSY) {
        ++stats->busy;r=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
        if(starting) {
            pcm_pending_rx *s=&cycles[completed_cycles].pending_rx;
            if(s->guard_busy==UINT32_MAX){endpoint.busy=0;return AUDIO_E_RESOURCE;}
            ++s->guard_busy;core_allowed=0; /* normal control first; retain common wall-time epilogue */
        }
#endif
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
        /* Unlike the usual after-control passes, a mid-control pass may
         * precede applying a queued peer STOP/configuration. BUSY is not
         * permission to pump public callbacks ahead of that operation. */
        if(stats==&endpoint.control_due[0] || stats==&endpoint.control_due[1])core_allowed=0;
#endif
    }
#if defined(WS63_AUDIO_PCM_CONTROL_DUE) || defined(WS63_AUDIO_PCM_PENDING_START_RX)
    if(r==AUDIO_OK && core_allowed)r=audio_ws63_host_poll();
#else
    if(r==AUDIO_OK)r=audio_ws63_host_poll();
#endif
    if(r==AUDIO_OK && endpoint.fault)r=endpoint.fault;
#if !WS63_AUDIO_PCM_DUE_ENTRY
    /* Callbacks may request STOP. Preserve the retained sink wake during drain;
     * other inactive states cancel. Never regenerate PCM or spin to catch up. */
    if(r==AUDIO_OK && !endpoint.fault)r=arm_stream_deadline(
        endpoint.origin+(uint64_t)endpoint.next*endpoint.format.interval_us,0);
#endif
    /* Entry does not know that first source alignment has finished. The normal
     * endpoint poll later in this callback owns rearm, including STOP/cancel;
     * do not arm against the old trace origin or retry source generation here. */
    uint64_t end=uapi_tcxo_get_us();
    if(!end || end<now){if(r==AUDIO_OK)r=AUDIO_E_DATA;}
    else if(end-now>stats->maximum_us)stats->maximum_us=end-now;
    if(r!=AUDIO_OK){++stats->errors;endpoint_fault_set(r,__LINE__);}
    endpoint.busy=0;return r;
}
audio_result audio_pcm_endpoint_service_due(void)
{ return endpoint_due_pass(&endpoint.due); }
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
audio_result audio_pcm_endpoint_service_control(unsigned boundary)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(boundary>=2)return AUDIO_E_ARGUMENT;
    WS63_HOST_STAGE(boundary?WS63_STAGE_CONTROL_AUTH:WS63_STAGE_CONTROL_LLCP);
    return endpoint_due_pass(&endpoint.control_due[boundary]);
}
#endif
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
audio_result audio_pcm_endpoint_service_before_source(void)
{ return endpoint_due_pass(&endpoint.before_due); }
#endif
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
audio_result audio_pcm_endpoint_service_after_source(void)
{
    audio_result r=owner_context();if(r!=AUDIO_OK)return r;
    if(endpoint.busy || endpoint.callback_depth)return AUDIO_E_CONTEXT;
    if(endpoint.after_calls==UINT32_MAX)return AUDIO_E_RESOURCE;
    uint64_t start=uapi_tcxo_get_us();if(!start)return AUDIO_E_DATA;
    ++endpoint.after_calls;
    uint32_t ran=endpoint.after_due.runs;
    r=endpoint_due_pass(&endpoint.after_due);
    if(r!=AUDIO_OK && !endpoint.fault){++endpoint.after_due.errors;endpoint_fault_set(r,__LINE__);}
    if(r==AUDIO_OK) {
        endpoint.busy=1;
#ifdef WS63_AUDIO_PCM_PENDING_START_RX
        if(endpoint.phase==START && endpoint.pending && !endpoint.stop_requested && !endpoint.fault) {
            /* The regular endpoint poll may have just armed early RX. Keep
             * the SAME fresh owned target through this tail; STREAMING is not
             * required for the pending lease. Empty/ineligible still cancels. */
            r=arm_pending_start_receive();
        } else
#endif
        if(!endpoint.fault && audio_get_state(endpoint.context)==AUDIO_STOPPING) {
            /* The regular endpoint pass may just have armed the STOP tail.
             * Source inactivity is not timer inactivity: retain the same
             * absolute sink target (including application-requested DRAIN).
             * No axis/CANCEL still cancels; errors retain the normal fault. */
            unsigned cancelled=0;r=arm_stop_deadline(&cancelled);
            if(r==AUDIO_OK && cancelled)++endpoint.after_cancels;
        } else
        if(endpoint.phase!=STREAM || endpoint.stop_requested ||
           audio_get_state(endpoint.context)!=AUDIO_STREAMING) {
            r=ws63_native_deadline_cancel();if(r==AUDIO_OK)++endpoint.after_cancels;
        } else if(endpoint.after_due.runs!=ran) {
            if(endpoint.source_alignment_pending)++endpoint.after_alignment_waits;
            else {
                uint64_t offset=(uint64_t)endpoint.next*endpoint.format.interval_us;
                if(offset>UINT64_MAX-endpoint.origin)r=AUDIO_E_RESOURCE;
                else r=arm_stream_deadline(endpoint.origin+offset,0);
                if(r==AUDIO_OK)++endpoint.after_rearms;
            }
        }
        if(r!=AUDIO_OK){++endpoint.after_due.errors;endpoint_fault_set(r,__LINE__);}
        endpoint.busy=0;
    }
    uint64_t end=uapi_tcxo_get_us();
    if(!end || end<start) {
        if(r==AUDIO_OK){++endpoint.after_due.errors;endpoint_fault_set(AUDIO_E_DATA,__LINE__);r=AUDIO_E_DATA;}
    } else if(end-start>endpoint.after_maximum_us)endpoint.after_maximum_us=end-start;
    return r;
}
#endif
#endif
