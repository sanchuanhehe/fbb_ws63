#ifndef AUDIO_PCM_ENDPOINT_H
#define AUDIO_PCM_ENDPOINT_H
#include "ws63_audio.h"
#if defined(WS63_AUDIO_PCM_SOURCE_OWNER) && (!defined(WS63_AUDIO_PCM_RELAY_SOURCE) || !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || defined(WS63_AUDIO_PCM_GPIO_TRACE))
#error "Source owner first integration requires the serialized periodic relay; GPIO markers need their own exact boundary integration"
#endif
#if defined(WS63_AUDIO_PCM_RELAY_SOURCE) && (!defined(WS63_AUDIO_PCM_SOURCE_PRIORITY) || !defined(WS63_AUDIO_PCM_SOURCE_JOBS) || !defined(WS63_AUDIO_PCM_POST_PHASES))
#error "Relay PCM endpoint requires the guarded priority/submit/Host job pipeline"
#endif
#ifndef WS63_AUDIO_PCM_DUE_ENTRY
#define WS63_AUDIO_PCM_DUE_ENTRY 0
#endif
#if WS63_AUDIO_PCM_DUE_ENTRY!=0 && WS63_AUDIO_PCM_DUE_ENTRY!=1
#error "Due service entry must be0 or1"
#endif
#if WS63_AUDIO_PCM_DUE_ENTRY && !defined(WS63_AUDIO_PCM_DUE_SERVICE)
#error "Entry service requires the explicit due-service candidate"
#endif
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) && !WS63_AUDIO_PCM_DUE_ENTRY
#error "Held RX priority requires isolated entry due service"
#endif
#if defined(WS63_AUDIO_PCM_DUE_AFTER_SOURCE) && !defined(WS63_AUDIO_PCM_DUE_PRIORITY)
#error "After-source service requires the isolated held RX priority path"
#endif
#if defined(WS63_AUDIO_PCM_DUE_BEFORE_SOURCE) && !defined(WS63_AUDIO_PCM_DUE_AFTER_SOURCE)
#error "Before-source service requires the complete isolated entry/after-source path"
#endif
/* Explicit configurable plaintext experiment. No protocol bypass or RF acceptance. */
const audio_callbacks *audio_pcm_endpoint_callbacks(void);
#ifdef WS63_AUDIO_PCM_TX_PRESSURE
/* Once, Host task after actual media retirement; no live log/reset API. */
void audio_pcm_endpoint_pressure_report(uint32_t parent,uint32_t source_generation);
#endif
audio_result audio_pcm_endpoint_init(audio_context *context,unsigned node);
/* Private endpoint configuration, not platform/radio capability admission.
 * Copied before attachment and retained through fault rearm. The explicit
 * normal-reconfiguration fixture may adopt an admitted peer format only after
 * successful public RELEASE/DISCOVER; it does not expand platform support. */
audio_result audio_pcm_endpoint_init_format(audio_context *context,unsigned node,
    const audio_pcm_format *format);
/* Owning Host task only; 0=running, 1=completed lifecycle, negative=failure. */
int audio_pcm_endpoint_poll(void);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
void audio_pcm_endpoint_produce(void *unused);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
audio_result audio_pcm_endpoint_prepare(uint32_t generation,uint64_t due_us);
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
/* Stack-owned by a single Host poll. The sink callback may request STOP
 * or lose its parent. Never retain this guard in a relay or an IRQ. */
typedef struct {
    int (*live)(uint32_t parent,uint16_t connection);
    uint32_t parent;
    uint16_t connection;
    unsigned tried;
} audio_pcm_play_pass;
/* After normal receive/control service, before the existing Host tail flush.
 * Positive means a source attempt must be imported by the priority poll.
 * The earliest Host deadline from this claim is valid for that poll only. */
int audio_pcm_endpoint_claim_prepared(uint32_t parent,uint64_t *host_due);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#include "ws63_turn_trace.h"
int audio_pcm_endpoint_claim_turn(uint32_t parent,uint64_t *host_due,unsigned edge,ws63_turn_edge *trace,audio_pcm_play_pass *pass);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
/* Same claim with the caller site recorded in the current Host post. */
int audio_pcm_endpoint_claim_after_auth(uint32_t parent,uint64_t *host_due,audio_pcm_play_pass *pass);
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PRIORITY
/* Same owning-task poll, only when the established absolute source is due.
 * No startup realignment, radio admission or time-target change. *ran tells
 * the control owner to skip a second source poll in THIS Host callback.
 * The owner must still flush through normal session/security/TX/RX paths. */
/* host_due comes from the prepared-TX query or claim in this Host turn.
 * NULL requires the complete pre-flush selection. */
int audio_pcm_endpoint_poll_priority(uint32_t parent_generation,unsigned *ran,const uint64_t *host_due);
/* Fresh owning-task eligibility after flush; 0=gated,1=streaming,<0=error.
 * No state/clock/timer change, no cached grant to submit or dispatch. */
int audio_pcm_endpoint_handoff_ready(uint32_t parent_generation);
#endif
#if defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE) && defined(WS63_AUDIO_PCM_SOURCE_PRIORITY)
#define WS63_AUDIO_PCM_POST_FLUSH_REARM 1
/* Owning Host only, AFTER a normally accepted flush has returned. Re-evaluate
 * the same absolute source/RX/sink minimum: flush may have admitted an earlier
 * peer target after the source poll already armed its next period. With the
 * independent source timer, service one already-due held RX pass before
 * rearming. No new ingress, source generation or axis change. */
audio_result audio_pcm_endpoint_rearm_after_flush(uint32_t parent_generation);
#endif
#ifdef WS63_AUDIO_PCM_CHANNEL_TAIL_RX
/* At the end of normal channel work on the owning Host, before public-core
 * work. One existing held-RX pass, with ordinary due and retirement guards. */
audio_result audio_pcm_endpoint_service_channel_tail(uint32_t parent_generation,unsigned *attempted);
#endif
#ifdef WS63_AUDIO_PCM_DUE_SERVICE
/* One bounded owning-Host due pass. Rechecks normal
 * session/security/lifecycle paths before servicing an already due RX, then
 * tail mode recomputes the earliest absolute wake. Entry mode leaves rearm to
 * the regular endpoint poll later in the SAME Host callback, including startup
 * source alignment and STOP. No source retry or callback recursion. */
audio_result audio_pcm_endpoint_service_due(void);
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
/* Owning Host only, after complete LLCP or parent-auth phase, never mid-operation.
 * Same guarded held-RX pass; no source generation, rearm or protocol bypass. */
audio_result audio_pcm_endpoint_service_control(unsigned boundary);
#endif
#ifdef WS63_AUDIO_PCM_DUE_AFTER_SOURCE
/* Second bounded pass after source/flush. No source retry; a completed source
 * alignment and live STREAMING state are required before rearming. */
audio_result audio_pcm_endpoint_service_after_source(void);
#endif
#ifdef WS63_AUDIO_PCM_DUE_BEFORE_SOURCE
/* One pass after the regular Host work, before source/control-clock work.
 * Same worker/guards, no source generation or timer rearm. */
audio_result audio_pcm_endpoint_service_before_source(void);
#endif
#endif
/* Immutable build configuration, not an elapsed-time or completion claim. */
uint32_t audio_pcm_endpoint_duration_ms(void);
/* Owning task (including its callbacks): latch active-stream stop, do not wait.
 * Completion still requires real STOP/RELEASE. The automatic restart fixture
 * deliberately rejects this API; it is not the production stop policy. */
audio_result audio_pcm_endpoint_request_stop(uint64_t requested_us);
/* Private recovery boundary: keeps old failure/cumulative core counters. Calls
 * the owning Host rearm only after source cancellation; success parks this
 * endpoint (no submissions) until a strictly newer parent has been attached.
 * Not reconnect or recovery success. Busy/failure never clears endpoint state. */
audio_result audio_pcm_endpoint_rearm(uint32_t retired_parent_generation);
audio_result audio_pcm_endpoint_resume(uint32_t new_parent_generation);
/* First successful Host attach, which may follow failed commissioning attempts.
 * Publish only the exact backend parent while the public core is disconnected. */
audio_result audio_pcm_endpoint_attach(uint32_t parent_generation);
/* Read-only task snapshot for the bounded fault campaign, never a cleanup API. */
audio_result audio_pcm_endpoint_fault_snapshot(audio_stats *out);
/* After normal DONE/capture and real media/timer retirement. Default PCM also
 * requires actual parent/control teardown, then emits frozen normal values once.
 * Old fault metadata stays under AUDIOPCM_RETIRED. No ownership or admission. */
audio_result audio_pcm_endpoint_reports_flush(void);
/* Owning Host, parked after real rearm, media/timer and parent retirement.
 * Emit at most one source-time metadata row per retained fault snapshot; never
 * emit the full report, release storage or authorize a new session. */
audio_result audio_pcm_endpoint_fault_source_flush(uint32_t retired_parent_generation);
uint32_t audio_pcm_endpoint_received_frames(uint32_t parent_generation);

#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
/* Private owning-Host ordering preference only. No submit/RX authorization;
 * all original guards and absolute deadlines remain in their actual workers. */
audio_result audio_pcm_endpoint_prepared_tx_first(uint32_t parent,unsigned *preferred,uint64_t *host_due);
#endif

#endif
