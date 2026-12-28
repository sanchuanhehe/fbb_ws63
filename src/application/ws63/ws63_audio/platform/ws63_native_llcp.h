#ifndef WS63_NATIVE_LLCP_H
#define WS63_NATIVE_LLCP_H
#include "ws63_iob_update_profile.h"
#include "audio_iob_wire.h"
#include "audio_radio_time.h"
#include "ws63_native_map.h"
#ifdef WS63_AUDIO_VENDOR_INSTALL
#include "audio_service_config.h"
/* Private, single OPEN on the armed FangGe parent. Never represents a
 * received 0x22. The caller must still complete native admission. */
audio_result ws63_vendor_open_plan(uint16_t acb,uint32_t generation,uint32_t epoch,uint64_t queued,
    const audio_as_configuration ap[2],audio_iob_wire *out);
audio_result ws63_vendor_first_guard(uint16_t acb,uint32_t generation,uint32_t epoch,
    const audio_iob_wire *wire,const ws63_first_map *first);
#endif
/* V2.2.0 control transport, NOT ISO establishment. Bind on the Host task after
 * normal ACB connection. Upper lifecycle owns admission/instant/procedure rules.
 * Generation must strictly increase across this module's successful binds.
 * Two bounded bindings, four ingress slots each, ONE outstanding native TX.
 * PCM/data/credit are separate. Callback data is borrowed until return. */
typedef enum { WS63_LLCP_RX, WS63_LLCP_TX_ACK, WS63_LLCP_PEER_REJECT,
               WS63_LLCP_FAULT, WS63_LLCP_PEER_UNKNOWN } ws63_llcp_event;
typedef void (*ws63_llcp_callback)(void *user,uint32_t generation,
    ws63_llcp_event event,uint16_t opcode,const audio_iob_wire *value,audio_result result);
typedef struct {
    uint32_t received,delivered,acked,submitted,invalid,overflow,destroyed;
    uint32_t unsupported,security_rejected;
    uint16_t queued,high_water;
} ws63_llcp_stats;
audio_result ws63_native_llcp_bind_peer(const uint8_t peer[6],uint32_t generation,
    ws63_llcp_callback callback,void *user,uint16_t *acb,uint8_t *role);
audio_result ws63_native_llcp_send(uint16_t acb,uint16_t opcode,const audio_iob_wire *value);
audio_result ws63_native_llcp_reject(uint16_t acb,uint16_t request_opcode,uint8_t reason);
/* Local sideband only; never appended to standard LLCP bytes. serial is
 * assigned only on actual native publication. Legacy sends have scope/procedure0.
 * Owned sends retain an exclusive lease until release, independently of ACK.
 * scope/procedure must advance lexicographically on this parent; failed sends
 * do not consume them. scope is the caller's real ISO incarnation, not a tag. */
typedef struct { uint32_t generation,scope,procedure,serial; } ws63_llcp_tx_token;
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
enum { WS63_VENDOR_B0_BYTES=60, WS63_VENDOR_B1_BYTES=74 };
audio_result ws63_native_llcp_vendor_b0_send(uint16_t acb,uint32_t generation,uint8_t group,
    uint8_t label,uint32_t pid,uint32_t crc_seed,uint64_t deadline_us,ws63_llcp_tx_token *);
#endif
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
enum { WS63_VENDOR_B2_BYTES=36 };
typedef struct {
    ws63_llcp_tx_token token;
    uint32_t reference, map_revision, end_tick;
    uint8_t packet[WS63_VENDOR_B2_BYTES];
} ws63_vendor_b2_tx;
/* Authenticated test peer, same parent and retired native B0 ACK. Keeps the
 * parent map producer serialized through the first proposed RF reservation. */
audio_result ws63_native_llcp_vendor_b2_send(uint16_t acb,const ws63_llcp_tx_token *precursor,
    uint16_t lead_events,uint64_t deadline_us,ws63_vendor_b2_tx *);
#endif
enum { WS63_LLCP_ASSOC_NONE,WS63_LLCP_ASSOC_NATIVE_ACK,WS63_LLCP_ASSOC_REJECT_CANDIDATE };
typedef struct {
    ws63_llcp_tx_token token;
    uint16_t opcode;
    uint8_t association,owned;
} ws63_llcp_delivery;
audio_result ws63_native_llcp_send_owned(uint16_t acb,uint32_t generation,uint32_t scope,
    uint32_t procedure,uint16_t opcode,const audio_iob_wire *,uint64_t deadline_us,ws63_llcp_tx_token *);
audio_result ws63_native_llcp_reject_owned(uint16_t acb,uint32_t generation,uint32_t scope,
    uint32_t procedure,uint16_t request_opcode,uint8_t reason,uint64_t deadline_us,ws63_llcp_tx_token *);
/* Update owner sequence is NOT this transport's publication procedure (OPEN
 * already used this scope). Allocate next procedure under the same IRQ/life
 * fence as publication; failures consume no procedure/serial or packet.
 * Only standard0x25/26, same Host outside callbacks. The mandatory INTERNAL
 * guard runs before allocation and immediately before the final clock check,
 * IRQs excluded: bounded child identity/security validation only, no app code,
 * wait, allocation or reentry. guard_user is never retained. */
typedef audio_result (*ws63_llcp_publication_guard)(void *guard_user);
audio_result ws63_native_llcp_send_update_owned(uint16_t acb,uint32_t generation,uint32_t scope,
    uint16_t opcode,const audio_iob_wire *,uint64_t deadline_us,
    ws63_llcp_publication_guard,void *guard_user,ws63_llcp_tx_token *);
/* Same owning task, outside callback. Requires no pending/undelivered ACK,
 * queued ingress or current callback; dead parent also needs event/LM absence.
 * Only releases this control lease, NOT ISO resources, timers or media. */
audio_result ws63_native_llcp_release_owned(uint16_t acb,const ws63_llcp_tx_token *);
/* Only the owning service task after real native child LINK_READY. Transport
 * release alone does not end the OPEN/map-procedure arbitration. */
audio_result ws63_native_llcp_open_map_release(uint16_t acb,const ws63_llcp_tx_token *);
/* Isolated update backend: G's real guarded IND atomically holds a SEPARATE
 * finite map-producer arbiter. Existing map must first settle; new requests
 * use the pinned native save/restore queue, not disabled AFH/private wire.
 * idle admits only this exact map token while requiring the transport quiet.
 * release ends ONLY map arbitration, not child/EM/media resources. Caller must
 * prove target handoff or invalidate publication for cancellation first. */
audio_result ws63_native_llcp_update_map_idle(uint16_t,uint32_t,const ws63_llcp_tx_token *);
audio_result ws63_native_llcp_update_map_release(uint16_t,const ws63_llcp_tx_token *);
audio_result ws63_native_llcp_update_map_read(uint16_t,uint32_t,ws63_open_map_status *);
/* Borrowed callback occurrence snapshot copied to caller. Only inside that
 * binding's callback. ACK token comes from publication/actual ACK, never the
 * current application sequence. Reject candidate was copied at native RX
 * enqueue: opcode-only wire cannot prove cross-procedure response identity.
 * Missing/weak candidate must not be turned into an exact reject token. */
/* An actual FAULT callback may read its generation-only snapshot after native
 * death; outside that callback a dead binding still returns STATE. */
audio_result ws63_native_llcp_delivery(uint16_t acb,uint32_t generation,ws63_llcp_delivery *);
/* Close cancels queued ingress, prevents new submissions; BUSY until outstanding
 * native TX ACK or parent destruction. No forced release of Controller-owned TX.
 * Reentrant close is asynchronous: BUSY while poll callback is active. */
audio_result ws63_native_llcp_close(uint16_t acb);
/* Owning task, same live binding/generation. No pending or unconsumed control
 * TX ACK; dead bindings additionally require native event AND LM absence.
 * Does not release an owned lease or prove response acceptance, ISO retirement
 * or parent disconnection. */
audio_result ws63_native_llcp_tx_quiescent(uint16_t acb,uint32_t generation);
/* Stronger task fence for a new update's arm: additionally no owned lease,
 * OPEN/map lease or queued ingress. Does not reserve later work or retire ISO.
 * Dead parents still require actual event/LM absence. */
audio_result ws63_native_llcp_control_idle(uint16_t acb,uint32_t generation);
/* Read-only, owning Host task. Retain this binding's historical diagnostics,
 * but require actual parent destruction, no event/LM or HCI RX references and
 * no pending LLCP work. Unlike tx_quiescent, a live locally idle link is BUSY.
 * Does not prove a peer received a particular response or close the binding. */
audio_result ws63_native_llcp_parent_retired(uint16_t acb,uint32_t generation);
audio_result ws63_native_llcp_poll(void);
void ws63_native_llcp_get_stats(ws63_llcp_stats *out);
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
/* Header-only evidence for the passive interop probe. Legacy candidate
 * indices are observed only and still go through the original receiver. */
enum { WS63_OPEN_RX_HEADERS=8 };
enum {
    WS63_OPEN_RX_DELEGATED=1, WS63_OPEN_RX_SECURITY, WS63_OPEN_RX_ENVELOPE,
    WS63_OPEN_RX_IDENTITY, WS63_OPEN_RX_FULL, WS63_OPEN_RX_QUEUED
};
typedef struct {
    uint32_t generation;
    uint16_t acb,opcode,length;
    uint8_t declared,expected,decision;
} ws63_open_rx_header;
typedef struct {
    uint32_t count,overflow;
    ws63_open_rx_header entry[WS63_OPEN_RX_HEADERS];
} ws63_open_rx_trace;
audio_result ws63_native_llcp_open_rx_trace(ws63_open_rx_trace *out);
/* Passive capture before the pinned receiver has validated the PDU. Protection
 * is the live parent SED mode. It does not by itself attest this PDU's MIC. */
/* Covers the 60-byte single-member vendor precursor as well as the OPEN PDUs.
 * Oversize packets remain with the original receiver and count as unobserved. */
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
enum { WS63_VENDOR_OPEN_RX_MAX=WS63_VENDOR_B1_BYTES };
#else
enum { WS63_VENDOR_OPEN_RX_MAX=64 };
#endif
enum { WS63_VENDOR_OPEN_RX_RECORDS=4 };
typedef struct {
    uint32_t generation,reference;
    uint16_t acb,opcode,related,length,protection;
    uint8_t role,peer_type,peer[6],packet[WS63_VENDOR_OPEN_RX_MAX];
} ws63_vendor_open_rx_record;
typedef struct {
    uint32_t count,ignored,overflow;
    ws63_vendor_open_rx_record entry[WS63_VENDOR_OPEN_RX_RECORDS];
} ws63_vendor_open_rx_trace;
audio_result ws63_native_llcp_vendor_open_rx_trace(ws63_vendor_open_rx_trace *out);
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
/* Per T binding, from bind to first retirement. Only protected entries
 * contribute to delegation and opcode counters. No borrowed packet data. */
typedef struct {
    uint32_t generation,ref13,ref209;
    uint16_t acb,entries,stale,short_rx,outside,unprotected,protected_rx;
    uint16_t delegated,armed,after_b2,op13,bad13,op209,len209,not35;
    uint16_t r03_13,r0c_13,r03_209,r0c_209,r03_203,r0c_203,bad_reply;
    uint16_t not32;
    uint8_t decl209,retired,overflow;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
    uint8_t group_updates; /* 0209, B4, replacement B0, replacement B2 */
    uint32_t group_checks; /* accepted event guards, not TX/RX completions */
#endif
} ws63_vendor_map_rx;
audio_result ws63_native_llcp_vendor_map_rx(uint16_t acb,uint32_t generation,ws63_vendor_map_rx *out);
/* Owns only the remote proposal for the armed authenticated parent. No native
 * group, scheduled event, acknowledgement or OPEN completion is implied. */
typedef enum {
    WS63_VENDOR_RADIO_UNCHECKED,
    WS63_VENDOR_RADIO_PROFILE,
    WS63_VENDOR_RADIO_PARENT,
    WS63_VENDOR_RADIO_PROJECT,
    WS63_VENDOR_RADIO_WINDOW,
    WS63_VENDOR_RADIO_MAP,
    WS63_VENDOR_RADIO_MATCH,
#ifdef WS63_AUDIO_VENDOR_FT2
    WS63_VENDOR_RADIO_FT2_LAYOUT, /* stock timing or unmodelled bytes differ */
    WS63_VENDOR_RADIO_FT2_UNBOUND /* no independently pinned stock airtime */
#endif
} ws63_vendor_radio_stage;
typedef struct {
    uint32_t shared_pid,period_us[2],local_begin,map_revision,map_instant,phase_us;
    uint32_t reference_sequence;
    uint32_t crc_raw[2],crc_initial;
    uint16_t pdu_bytes[2],slot_ticks[2],reservation_ticks;
    uint8_t peer_map[10],parent_sed_map[10];
    uint8_t frame,bandwidth,pilot,crc_type; /* symmetric stock B0 diagnostic profile */
    ws63_vendor_radio_stage stage;
    audio_result result;
} ws63_vendor_radio_report;
typedef struct {
    uint32_t generation,instant;
    uint16_t acb,group_ticks,sdu_g,sdu_t;
    uint8_t group,label,member,precursor,proposal,retired;
    uint16_t rejected,duplicates;
    audio_result last_error;
    ws63_vendor_radio_report radio;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    uint32_t epoch,live_crc,first_checks;
    audio_result last_check;
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    /* Copied from the exact FIFO slot admitted by the Host. TCXO microseconds. */
    uint64_t b2_queued_us,b2_taken_us;
    uint32_t b2_queued_ref,b2_taken_ref;
#endif
#endif
} ws63_vendor_context_report;
audio_result ws63_native_llcp_vendor_arm(uint16_t acb,uint32_t generation,uint8_t group,uint8_t label,
    uint32_t interval_us,uint16_t sdu_bytes);
audio_result ws63_native_llcp_vendor_context(uint16_t acb,uint32_t generation,ws63_vendor_context_report *out);
#endif
/* Standard Feature Exchange Request/Response from the original RX path. A
 * generation of zero means the application had not yet bound that parent. */
enum { WS63_FEATURE_RX_RECORDS=4, WS63_FEATURE_BYTES=10 };
typedef struct {
    uint32_t generation;
    uint16_t acb,opcode;
    uint8_t role,peer_type,peer[6],features[WS63_FEATURE_BYTES];
} ws63_feature_rx_record;
typedef struct {
    uint32_t count,overflow;
    ws63_feature_rx_record entry[WS63_FEATURE_RX_RECORDS];
} ws63_feature_rx_trace;
audio_result ws63_native_llcp_feature_rx_trace(ws63_feature_rx_trace *out);
#endif
/* Host-owner snapshot, from a NEW native event after bind, never the initial
 * predicted T fields. Returns BUSY until observed, STALE after100ms. Does not
 * latch the radio clock (unsafe while idle) or claim an E2E timing bound. */
audio_result ws63_native_llcp_reference(uint16_t acb,uint32_t generation,
    audio_radio_reference *out);
/* Actual task/radio capture, NOT the ISR's observation timestamp treated as an
 * event time. One coarse latch is bracketed by two TCXO reads under IRQ lock.
 * Exact owner/live binding/fresh real ACB association required. At most256 busy
 * reads; no idle latch, fine read, retries, allocation or callbacks. Zero TCXO,
 * backwards time or a bracket wider than1000us fails without changing output.
 * local_tick is quantized125us; remote is its offset projection through the
 * retained reference. It is NOT a calibrated TCXO/G map, rate/error bound,
 * SDU/counter origin or permission to enable nonzero A/R. */
typedef audio_radio_task_sample ws63_radio_task_sample;
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t generation,
    ws63_radio_task_sample *out);
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
#include "ws63_native_clock.h"
enum { WS63_CLOCK_REFERENCE=1,WS63_CLOCK_LATCH,WS63_CLOCK_SPAN,WS63_CLOCK_PROJECT,WS63_CLOCK_COMPLETE };
typedef struct {
    uint64_t before_us,after_us;
    ws63_clock_latch_capture latch;
    uint32_t reference_sequence;
    audio_result result;
    uint8_t phase,valid,time_valid,span_over;
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    ws63_clock_continuation continuation;
#endif
} ws63_task_clock_capture;
/* Explicit diagnostic attempt, same live-parent/IRQ/generation rules. No
 * output on pre-admission errors; caller must clear its own capture first.
 * One additional TCXO read only when this admitted capture fails before the
 * ordinary after read. Raw clock result/output policy never changes. */
audio_result ws63_native_llcp_task_clock_observed(uint16_t,uint32_t,
    ws63_radio_task_sample *,ws63_task_clock_capture *);
#ifdef WS63_AUDIO_PCM_CLOCK_DEADLINE
/* Explicit TX-only opt-in. Same parent/IRQ ownership and1000us final bracket;
 * only a256-poll pending transaction may continue. Ordinary observed/RX/guard
 * calls never extend. No sample/window/SDU retry or changed radio target. */
audio_result ws63_native_llcp_task_clock_budgeted(uint16_t,uint32_t,
    ws63_radio_task_sample *,ws63_task_clock_capture *);
#endif
#endif
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
#if !defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE) || defined(WS63_AUDIO_PCM_CLOCK_DEADLINE)
#error RX-only clock budget requires its own trace, excludes TX continuation
#endif
/* Explicit RX projection only. Continue the SAME256-poll pending request with
 * the existing guarded1000us/4096poll policy and final readout. Ordinary/TX/
 * source/guard callers retain256. Not a whole-IRQ/WCET or clock-error bound. */
audio_result ws63_native_llcp_task_clock_rx_budgeted(uint16_t,uint32_t,
    ws63_radio_task_sample *,ws63_task_clock_capture *);
#endif
/* Private live-parent input to the normal IOB constructor. The two maps are
 * deliberately distinct: LM stores LLCP bits, while IOB's legacy input needs
 * SED bits. Snapshot only supports the audited 1MHz, divisor1 parent subset.
 * No key material, borrowed pointers, reservation or establishment permission.
 * Native duration/timeout values retain their units; timeout is NOT ms here. */
typedef struct {
    audio_radio_reference reference;
    uint16_t acb, timeout_native, protection;
    uint32_t duration_88_ticks, duration_92_ticks;
    uint8_t peer[6], address_type, llcp_map[10], sed_map[10], map_pending;
} ws63_iob_parent;
/* Atomic bounded snapshot on the binding's owner task. BUSY if a native parent
 * interval procedure is still present (even with matching old fields), or
 * live LM/SED configuration disagrees; STALE for old radio time.
 * Procedure absence does NOT prove queued Host requests/timers are retired.
 * Output untouched on failure. Never latch the idle radio clock. */
#ifdef WS63_AUDIO_PARENT_PROTECTION_PROBE
audio_result ws63_native_parent_control(uint16_t acb,uint32_t generation,
    uint16_t *protection,uint16_t *selector);
#endif
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t generation,
    ws63_iob_parent *out);
/* Re-read identity/configuration and return the latest radio reference only
 * when they still match. STALE on changed configuration, including timeout.
 * This does not reserve the scheduler or close a later dispatch-time race;
 * the final constructor must validate inside its own publication boundary. */
audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *parent,
    audio_radio_reference *current);
/* Internal Controller-side recheck for an already owned future update. IRQ
 * safe: no Host lookup/pointer, clock latch, allocation or app callback. It
 * checks immutable parent fields/security plus absence of interval/map FSMs,
 * then the approved/settled complete target map identity. A fresh reference
 * is copied only on success. Does NOT acquire a scheduler/Host resource lease. */
audio_result ws63_native_llcp_update_guard(const ws63_iob_parent *,
    const ws63_first_map *,audio_radio_reference *current);
/* Internal value-only observation of the SAME guard. Caller owns a distinct
 * trace object through this synchronous call (no overlap with inputs/current).
 * Failed current output remains untouched; trace records the original return.
 * FSM booleans are2 until the original short-circuit query actually executes.
 * Not an authorization, native ABI definition or an application callback. */
enum { WS63_PARENT_GUARD_ARGUMENT=1, WS63_PARENT_GUARD_LIVE, WS63_PARENT_GUARD_IDENTITY,
    WS63_PARENT_GUARD_FIELDS, WS63_PARENT_GUARD_CAPABILITY, WS63_PARENT_GUARD_CONNECTION,
    WS63_PARENT_GUARD_MAP_FSM, WS63_PARENT_GUARD_EM, WS63_PARENT_GUARD_SECURITY,
    WS63_PARENT_GUARD_REFERENCE, WS63_PARENT_GUARD_EVENT_MAP, WS63_PARENT_GUARD_FIRST_MAP,
    WS63_PARENT_GUARD_PASSED };
typedef struct {
    uint64_t sampled_us;
    uint32_t generation,head_revision,head_instant,tail_revision,tail_instant;
    uint32_t first_head,first_revision,first_instant,selected_revision,selected_instant;
    uint32_t local_tick,span_us,remote_tick,reference;
    audio_result result;
    uint16_t acb,local_fine,remote_fine;
    uint8_t observed,step,connection_fsm,map_fsm,approved,settled,truncated;
    uint8_t expected_map[10],selected_map[10];
} ws63_parent_guard_trace;
audio_result ws63_native_llcp_update_guard_observe(const ws63_iob_parent *,
    const ws63_first_map *,audio_radio_reference *current,ws63_parent_guard_trace *);
/* Controller-side identity gate; IRQ-safe, no Host lookup or callback. Used
 * only after a Host-owned bind. False is NOT proof native TX was reclaimed. */
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t generation);
/* First FALSE of the existing Controller predicate in this binding. Captured
 * under its existing IRQ exclusion, with the original short-circuit queries.
 * No pointers, clock, Host lookup, native ownership or new authorization.
 * observed=255 when SED/role was not queried. Cleared at actual binding close.
 * Task owner only; errors leave output untouched. BUSY means not observed. */
enum { WS63_PARENT_LIVE_DEAD=1,WS63_PARENT_LIVE_CLOSING,WS63_PARENT_LIVE_FAULT,
    WS63_PARENT_LIVE_EVENT,WS63_PARENT_LIVE_LM,WS63_PARENT_LIVE_SED,WS63_PARENT_LIVE_ROLE };
typedef struct {
    uint32_t generation;
    audio_result binding_fault;
    uint16_t acb;
    uint8_t seen,reason,dead,closing,role,observed,in_irq;
} ws63_parent_live_failure;
_Static_assert(sizeof(ws63_parent_live_failure)<=20,"bounded first Controller predicate");
audio_result ws63_native_llcp_parent_failure(uint16_t,uint32_t,ws63_parent_live_failure *);
/* Owner's post-close absence check: no binding, native event or LM remains.
 * Not a close operation or native TX ownership certificate on its own. */
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t generation);
/* Exact peer must have no native Host link or extension binding. PCM builds
 * also fence all tracked HCI queues; use when no ACB was acquired. Read-only. */
audio_result ws63_native_llcp_peer_quiescent(const uint8_t peer[6],uint32_t generation);
/* Private Controller event boundary. IRQ/task safe after Host-owned bind;
 * checks native identities and generation without Host lookup, allocation,
 * callbacks or radio-clock latch. Reads latest real ACB observation and TCXO
 * age atomically, then projects the supplied local point to G. This is not
 * evidence of IOB RX, a drift/uncertainty bound, or a map switch. It does not
 * add T's500us acquisition advance. Failed reads leave output unchanged. */
typedef struct {
    audio_radio_instant remote;
    uint32_t reference_sequence;
    uint64_t reference_age_us;
} ws63_radio_event_time;
audio_result ws63_native_llcp_event_time(uint16_t acb,uint32_t generation,
    audio_radio_instant local,ws63_radio_event_time *out);
/* Original native sync update still runs exactly once, including unbound ACBs.
 * Adds only a bounded observation; no application callback or allocation. */
void evt_task_gle_acb_save_time_info(void *env,const void *event_info);
/* Called only with the actually ACKed packet, before its native TXPD is freed.
 * Returns1 iff this binding owns that exact packet; never calls application. */
int ws63_native_llcp_ack(void *env,uint16_t acb,const volatile uint8_t *packet,size_t available);
const void *__wrap_evt_task_gle_acb_get_llcp_desc_tbl(uint16_t *count);
void evt_task_gle_acb_recv_llcp(void *env,const uint8_t *packet,uint16_t length);
int evt_task_gle_acb_destory(uint16_t acb);
void evt_task_gle_acb_env_deinit(void);
#endif
