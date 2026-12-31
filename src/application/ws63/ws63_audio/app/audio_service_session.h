#ifndef AUDIO_SERVICE_SESSION_H
#define AUDIO_SERVICE_SESSION_H
#include "audio_service_owner.h"
#include "audio_service_peer.h"
/* Explicit partial configuration campaign. Identity attributes describe the
 * real deterministic PCM source below; full MCP controls are still pending. */
#ifdef WS63_AUDIO_VENDOR_INSTALL
void audio_service_session_vendor_retired_report(uint32_t generation,uint32_t epoch);
#endif
uint8_t audio_service_session_media(void);
const char *audio_service_session_name(void);
audio_result audio_service_session_render(uint64_t sample,uint8_t *,size_t);
audio_result audio_service_session_bind(uint16_t lcid,uint32_t generation,uint8_t peer_media);
audio_result audio_service_session_bind_local_source(uint16_t lcid,uint32_t generation);
int audio_service_session_local_source_configured(uint32_t generation);
audio_result audio_service_session_bind_remote_source(uint16_t lcid,uint32_t generation,uint8_t media);
audio_result audio_service_session_configured_pair(uint16_t lcid,uint32_t generation,audio_pcm_format *format,
    audio_as_sle_qos *qos);
/* Selected-peer binding for the SAME SSAP/Host owner. Caller supplies a complete
 * permitted-read snapshot from this exact parent generation, its revision, the
 * format actually selected, and an independently established remote source
 * media-instance ID (T/XS30003 table11 / T/XS30010). Neither AP IDs nor a method
 * request may manufacture that identity or authentication. Copies identifiers,
 * never borrows the cache. The current native consumer is duplex-only: reject
 * single-direction bindings here, before CONFIGURE, until that backend exists.
 * No in-place selection/format/revision replacement on a live binding. Normal
 * release/retirement and a fresh authoritative snapshot are required to rebind.
 * This API performs no discovery, security admission or data-path installation.
 * The old bind API explicitly retains the AP1/AP2 commissioning fixture. */
audio_result audio_service_session_bind_peer(uint16_t lcid,uint32_t generation,uint8_t peer_media,
    const audio_as_peer_selection *,uint32_t revision,const audio_pcm_format *);
#ifdef WS63_AUDIO_PEER_SESSION
/* Before the configuring client sends CONFIGURE: current originally discovered
 * values must still select the bound endpoints/PCM. No association or local
 * configuration may have been committed. This does not authorize a peer. */
audio_result audio_service_session_peer_prepare(uint32_t parent,uint32_t generation,uint32_t token,
    const audio_pcm_format *);
/* The configuring client verifies its accepted remote APs before public
 * CONFIGURE completes. Server-only configuration uses its actual local owner;
 * it does not invent a remote method response or a second configuring client. */
audio_result audio_service_session_peer_readback(uint32_t parent,uint32_t generation,uint32_t token,
    const audio_pcm_format *);
#endif
void audio_service_session_close(void);
/* Existing abort, with first backend source-line metadata only for the exact
 * current parent/stream. Never changes abort result, timing or ownership. */
void audio_service_session_abort_at(uint32_t parent,uint32_t stream,audio_result,uint32_t site);
uint8_t audio_service_session_access(uint16_t handle);
uint8_t audio_service_session_method(uint16_t handle,int command,const uint8_t *,uint16_t,uint8_t *,uint16_t *);
void audio_service_session_complete(uint32_t,uint16_t,audio_result,uint8_t,const uint8_t *,uint16_t);
audio_result audio_service_session_ap(uint8_t ap,uint8_t *,size_t,size_t *);
audio_result audio_service_session_peer(uint8_t client,uint16_t connection);
/* Server-initiated pre-channel release. Reserve a standard event NTF before
 * clearing configuration. Does not terminate a native channel: this owner
 * cannot own ISO yet. QUEUE_FULL leaves configuration untouched; retry later.
 * OK is local notification ownership, not peer confirmation (NTF has no ACK). */
audio_result audio_service_session_release_local(const uint8_t *aps,uint8_t count);
#ifdef WS63_AUDIO_SERVICE_CHANNEL
#include "ws63_native_llcp.h"
#ifdef WS63_AUDIO_PCM_RETAINED_RESTART
#include "ws63_stream_observation.h"
audio_result audio_service_session_pcm_retained(uint32_t,int,ws63_retained_stream_observation *);
#endif
#ifdef WS63_AUDIO_PCM_SERVICE_TIMING
#include "ws63_stream_observation.h"
audio_result audio_service_session_pcm_stopped(uint32_t,ws63_stopped_stream_observation *);
#endif
/* One actual native owner for this service. Driver polls even after failure
 * and disconnect; close refuses to erase live backend resources. */
audio_result audio_service_session_channel_bind(uint16_t acb,uint8_t role);
audio_result audio_service_session_channel_event(uint32_t,ws63_llcp_event,uint16_t,const audio_iob_wire *,audio_result);
audio_result audio_service_session_channel_poll(void);
#ifdef WS63_AUDIO_PCM_RX_ENTRY
audio_result audio_service_session_channel_poll_rx_entry(void);
#endif
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
audio_result audio_service_session_channel_poll_due(uint32_t generation);
#endif
int audio_service_session_needs_parent_close(void);
int audio_service_session_channel_ready(void);
int audio_service_session_channel_retired(void);
int audio_service_session_channel_released(void);
/* Same Host owner and parent, released APs/media plus local control queue idle.
 * Also permits actual closed/detached old parent after full media retirement.
 * Read only: NOT peer release acknowledgment or a substitute for quiescence. */
audio_result audio_service_session_report_ready(uint32_t parent_generation);
/* Default PCM's post-parent bulk output. Public completion captures values,
 * never authorizes emission. Require detached media/SSAP and actual native
 * parent retirement; retain LLCP history until later explicit close. BUSY never
 * drives protocol/moves deadlines. Observation errors cannot rewrite results.
 * Cold-control/non-PCM policies retain their own outlets. */
/* Read-only normal parent-retired output gate; no rendering/ownership change. */
audio_result audio_service_session_reports_ready(uint32_t parent_generation);
/* Fault outlet after closed/detached LLCP: exact retired channel/parent, real
 * pools/control queues and native peer absence. No normal RELEASE claim. */
audio_result audio_service_session_fault_reports_ready(uint32_t parent_generation);
/* BODY checks source-job sampling. QUERY_MEDIA uses its retained native
 * slot after the fault retirement gates. Neither path frees resources. */
audio_result audio_service_session_fault_reports_flush(uint32_t parent_generation);
#ifdef WS63_AUDIO_PCM_BODY_TASK_SERVICE
audio_result audio_service_session_body_task_service(unsigned boundary);
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
audio_result audio_service_session_rx_after_llcp(void);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
audio_result audio_service_session_rx_checkpoint(uint32_t parent,unsigned edge);
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
audio_result audio_service_session_body_held_rx(uint32_t generation);
#endif
#ifdef WS63_AUDIO_PCM_PRE_TX_INGRESS
audio_result audio_service_session_pre_tx_ingress(uint32_t generation);
#endif
#endif
audio_result audio_service_session_reports_flush(uint32_t parent_generation);
audio_result audio_service_session_local(uint8_t opcode);
audio_result audio_service_session_remote(uint8_t opcode);
/* Formal CONFIGURE uses the caller's copied format, not commissioning
 * vectors. Local/remote AP media identities follow their actual service role.
 * The owner's admitted maximum still gates requests; encoding is not OPEN. */
audio_result audio_service_session_configure(int local,const audio_pcm_format *);
audio_result audio_service_session_remote_result(void);
/* Private formal-backend bridge: installs actual task PCM/completion ingress,
 * not diagnostic sampling. Public audio engine lifecycle/security admission
 * still has to call it; default configured-channel comparison does not. */
audio_result audio_service_session_pcm_bind(uint32_t stream_generation,const audio_callbacks *);
audio_result audio_service_session_pcm_bind_context(uint32_t,const audio_callbacks *,audio_context *);
audio_result audio_service_session_pcm_source_origin(uint32_t stream_generation,
    uint64_t *origin_us,uint64_t *producer_us);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#include "ws63_turn_trace.h"
ws63_turn_edge *audio_service_session_turn_trace(uint32_t parent,unsigned edge);
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
audio_result audio_service_session_play_due(uint32_t parent,uint32_t stream,unsigned after_auth);
audio_result audio_service_session_play_before_rearm(uint32_t parent);
#endif
int audio_service_session_pcm_turn(uint32_t parent,uint32_t stream,uint64_t origin,
    uint32_t ordinal,uint64_t now,unsigned edge,ws63_turn_edge *trace,const ws63_turn_callback *prior);
int audio_service_session_pcm_window_open(uint32_t parent,uint32_t stream,uint64_t origin,
    uint32_t ordinal,uint64_t now);
uint64_t audio_service_session_pcm_wake_due(uint32_t parent,uint32_t stream,uint64_t origin,
    uint32_t ordinal,uint32_t period_us);
uint64_t audio_service_session_pcm_claim_due(uint32_t parent,uint32_t stream,uint64_t origin,
    uint32_t ordinal,uint64_t now);
void audio_service_session_pcm_turn_bind(uint32_t ticket,unsigned edge);
#endif
audio_result audio_service_session_pcm_collect_tx(uint32_t stream_generation,uint16_t *collected);
#ifdef WS63_AUDIO_PCM_TX_PRESSURE
struct ws63_native_tx_pressure;
/* Current source/parent owner only. Observation, never completion collection. */
audio_result audio_service_session_pcm_pressure(uint32_t,struct ws63_native_tx_pressure *);
#endif
audio_result audio_service_session_pcm_next_delivery(uint32_t,uint64_t *);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
/* Host-only copied predicates, permission to offer a bounded idle hint only. */
int audio_service_session_pcm_idle_eligible(uint32_t generation);
#endif
audio_result audio_service_session_pcm_submit(uint32_t stream_generation,uint32_t ticket,
    const uint8_t *,uint16_t,uint64_t deadline_us);
audio_result audio_service_session_pcm_submit_origin(uint32_t,uint32_t,const uint8_t *,uint16_t,uint64_t,uint64_t);
typedef struct {
    uint32_t generation,completed_epoch,stream_generation,follow_epoch;
    audio_result fault,completed_result;
    uint8_t role,configured,associated,streaming,pending_opcode,ready,retired;
#ifdef WS63_AUDIO_QUERY_MEDIA
    uint8_t peer_release; /* accepted duplex RELEASE, including a just-answered one */
#endif
    audio_pcm_format format[2];
} audio_session_observation;
/* Private Host snapshot of actual owner/consumer state, not synthetic events. */
audio_result audio_service_session_observe(audio_session_observation *);
/* Read-only fence for DISCOVER after a successful public RELEASE on the same
 * still-bound parent/SSAP session. Requires cleared APs, retired native/media
 * owners and no pending method/borrower, except the exact successful RELEASE
 * response held by explicit passive follow. Does not close/rebind the parent,
 * reset buffers or certify fault recovery. BUSY preserves all ownership. */
audio_result audio_service_session_reuse(uint32_t parent_generation);
/* Explicit task-owned passive policy. Disable while waiting causes a negative
 * response/fault; it never grants new configuration over unretired resources.
 * ready must be called by the public coordinator only after core DISCOVERED,
 * with the observed exact RELEASE epoch. Native/resource fences still apply.
 * A held response has a fixed2s deadline from receipt, not extended by polling. */
audio_result audio_service_session_follow(uint32_t parent_generation,int enable);
audio_result audio_service_session_follow_ready(uint32_t parent_generation,uint32_t epoch);
/* Owner task, exact retired parent generation. Read-only proof of service,
 * media, native IOB and both control transports gone; a fault result alone is
 * not proof. Caller must continue actual cleanup and close LLCP separately. */
audio_result audio_service_session_quiescent(uint32_t parent_generation);
/* Same exact media ownership checks, before the manager closes LLCP/SSAP.
 * OK certifies neither control teardown nor the public PCM pools. */
audio_result audio_service_session_media_quiescent(uint32_t parent_generation);
#ifdef WS63_AUDIO_PCM_1440_SESSION
/* Diagnostic only, after real media/control/security retirement. Prints at
 * most48 value-only snapshots once per boot; no protocol-state mutation. */
audio_result audio_service_session_rx_events_report(uint32_t parent_generation);
#endif
/* Pre-media security may use a never-bound empty owner. After any bind, the
 * existing exact-generation media retirement barrier still applies. No reset. */
audio_result audio_service_session_security_quiescent(uint32_t parent_generation);
/* Task-only live parent/material admission for the explicit secure backend.
 * Exact parent generation; not a proof of per-SDU MIC or peer delivery. */
audio_result audio_service_session_security_ready(uint32_t parent_generation);
/* For an acquired service owner before public Host attachment. Wait for real
 * SSAP drain, then close owner/channel; cannot discard accepted media work. */
audio_result audio_service_session_retire_prehost(uint16_t lcid,uint32_t generation);
void audio_service_session_abort(audio_result);
/* Serialized coordinator only. Match both committed AP formats, retain the
 * actual parent connection identity and align its period before public CONFIGURE
 * completes. No native media may be live; epoch is local, not a peer identifier. */
audio_result audio_service_session_parent_align(uint32_t generation,uint32_t epoch,
    const audio_pcm_format *format);
#ifdef WS63_AUDIO_PCM_SESSION
#include "sle_connection_manager.h"
/* Host owner, before OPEN/media. Actual SDK connection identity from the
 * registered connection callback. G requests only if live interval differs;
 * T waits for native activation. No-op preparation is not an update result. */
audio_result audio_service_session_parent_prepare(uint16_t connection,uint32_t period_us);
/* After actual IOB/media release, retain this SSAP/parent binding and request
 * the opposite10/20ms parent period. Exact generation + monotonically newer
 * local operation epoch; repeat calls with the same epoch/target poll without
 * resetting the2s deadline. G requests SDK update; T observes native activation.
 * BUSY may mean accepted/waiting: do not change epoch or OPEN another channel.
 * This is a private coordinator primitive, not an advertised PCM capability. */
audio_result audio_service_session_parent_reconfigure(uint32_t generation,uint32_t epoch,
    uint16_t connection,uint32_t period_us);
/* SDK task callback: borrowed value copied, no application/protocol work. */
void audio_service_session_parent_notify(uint16_t,errcode_t,const sle_connection_param_update_evt_t *);
/* After real media/channel and LLCP teardown; included in session quiescence. */
audio_result audio_service_session_parent_retire(uint32_t generation);
void audio_service_session_parent_cancel(void);
#endif
#endif
#endif
