#ifndef WS63_NATIVE_MAP_H
#define WS63_NATIVE_MAP_H
#include "ws63_audio.h"
#include "audio_radio_time.h"
#include "audio_map_timeline.h"
/* Private pinned Controller observation, not a child map installation or RF
 * success event. Protocol maps remain distinct from SED representation.
 * No native pointers are exposed to an application. One latest transaction
 * per bound parent; intermediate history is represented only by counters. */
typedef enum {
    WS63_MAP_QUEUED, WS63_MAP_REFRESH, WS63_MAP_PRE, WS63_MAP_EFFECTIVE,
    WS63_MAP_ACK, WS63_MAP_LATE, WS63_MAP_FAILED, WS63_MAP_REFRESH_EM
} ws63_map_phase;
typedef struct {
    uint32_t generation,revision,instant;
    uint32_t queued,refreshed,pre,effective,acked,late,failed;
    uint8_t old_map[10],new_map[10],approved,seen_pre,seen_effective;
    audio_result fault;
} ws63_native_map_snapshot;
/* Internal hook publication: caller holds IRQ exclusion; payloads borrowed
 * only for this call. Actual native identities and the live Host generation
 * gate publication. token is compared only, never dereferenced or exposed.
 * A failed observation invalidates this transaction for future map consumers.
 * This does not change native signaling, map selection or task state. */
void ws63_native_llcp_map_record(uint16_t acb,void *env,void *lm,uintptr_t token,
    ws63_map_phase phase,uint32_t instant,const uint8_t *old_map,
    const uint8_t *new_map,int approved);
enum { WS63_MAP_IND=0x13, WS63_MAP_IND_BYTES=17 };
enum { WS63_MAP_RX_INGRESS=1, WS63_MAP_RX_ACTION, WS63_MAP_RX_SETTLED, WS63_MAP_RX_RECORDS=8 };
typedef struct {
    uint32_t ordinal,generation,instant,reference;
    uint16_t acb,event;
    uint8_t map[10],stage,phase;
} ws63_map_rx_record;
typedef struct {
    volatile uint32_t sequence;
    ws63_map_rx_record records[WS63_MAP_RX_RECORDS];
} ws63_map_rx_history;
typedef struct {
    volatile uint32_t sequence;
    uint32_t generation,acb,event,reference;
    uint32_t batches,descriptors,clean,early,error,unclassified;
    uint32_t last_descriptors,last_clean,last_early,last_error;
} ws63_acb_rx_batches;
/* Evidence at the native T action before it masks reserved map bits. Caller
 * holds IRQ exclusion and borrows the original fixed-size map PDU. */
void ws63_native_llcp_map_rx_action(uint16_t acb,const void *env,const void *lm,const uint8_t *packet);
#ifdef WS63_AUDIO_NATIVE_TEST
const ws63_map_rx_history *ws63_test_map_rx_history(unsigned slot);
const ws63_acb_rx_batches *ws63_test_acb_rx_batches(unsigned slot);
void evt_task_gle_acb_recv_data_isr(void *env,uint8_t count);
#endif
enum { WS63_MAP_ACK_BEFORE_INSTANT=1, WS63_MAP_ACK_AFTER_INSTANT };
enum { WS63_MAP_REFRESHED_QUEUE=1, WS63_MAP_REFRESHED_EM=2 };
typedef struct {
    uint32_t tx_reference,action_reference;
    uint16_t unmatched_tx;
    uint8_t tx_seen,action,refresh_paths;
} ws63_map_ack_path;
enum { WS63_MAP_TXPD_COMPLETE=1, WS63_MAP_TXPD_INVALID, WS63_MAP_TXPD_LIMIT };
enum { WS63_MAP_TXPD_SCAN_MAX=16 };
typedef struct {
    uint16_t head_index,head_status10;
    uint16_t index,payload,status8,status10,descriptor;
    uint8_t state,walked,matches,position;
} ws63_map_txpd_snapshot;
typedef struct {
    uint32_t reference;
    uint16_t pointer,event,returned,payload,selected_payload,selected_status10;
    uint8_t valid,selected_valid;
} ws63_map_tx_cursor;
/* Borrow the live parent's queue only under IRQ exclusion. Snapshot the native
 * programmed list, not RF transmission or the interpretation of status bits. */
void ws63_native_map_txpd_snapshot(const void *env,uint32_t instant,const uint8_t map[10],
    ws63_map_txpd_snapshot *out);
/* Read the live ACB SED cursor and raw native event field. Both callers own
 * IRQ exclusion. The accepted normal return comes from the LLCP reference. */
void ws63_native_map_tx_cursor(const void *env,ws63_map_tx_cursor *out);
void ws63_native_llcp_map_tx_refreshed(uint16_t acb,void *env,uintptr_t token,uint32_t instant,uint16_t payload);
/* Evidence only. The descriptor payload is borrowed within the original TX
 * confirmation callback. The native FSM still owns dispatch and approval. */
void ws63_native_llcp_map_tx_ack(void *env,uint16_t acb,const volatile uint8_t *,size_t available);
void ws63_native_llcp_map_ack_action(uint16_t acb,void *env,void *lm,uintptr_t token,uint8_t action);
audio_result ws63_native_llcp_map_snapshot(uint16_t acb,uint32_t generation,
    ws63_native_map_snapshot *out);
/* Explicit normal parent MAP request. OK means queued/already requested or
 * an existing observed transaction, NEVER a settled map or child admission.
 * G owner only changes this binding's opt-in policy; native classification,
 * MAP message/instant/ACK and allocation/forwarding remain native. T is a no-op.
 * Once armed, the ONE pinned comparison in the native request may refresh an
 * unchanged candidate until a real first transaction exists. */
audio_result ws63_native_llcp_initial_map_request(uint16_t,uint32_t);
typedef struct {
    uint32_t generation,requests,actions,comparisons,forced,forwarded,forced_forwarded;
    uint64_t requested_us,handled_us;
    int32_t send_result,native_result;
    uint8_t role,enabled,requested,saturated;
} ws63_initial_map_status;
/* Historical values, Host owner only, survives native parent destruction but
 * not explicit LLCP close. No message/native pointer or installation rights. */
audio_result ws63_native_llcp_initial_map_read(uint16_t,uint32_t,ws63_initial_map_status *);
/* Internal Controller scope. Depth guards nested/IRQ/other-task calls. A
 * returned scope must be ended even if no binding was eligible. */
uint32_t ws63_native_llcp_initial_map_enter(uint16_t,void *,const void *);
void ws63_native_llcp_initial_map_leave(uint32_t,int);
int ws63_native_llcp_initial_map_compare(const void *,const void *,size_t,int);
/* Only the original map object's single audited memcmp relocation targets
 * this symbol. All other memcmp calls, including this wrapper's, stay libc. */
int ws63_initial_map_compare(const void *,const void *,size_t);
/* Task evidence for the revision actually installed by an event. Latest
 * transaction can be in the future; never substitute it for an older one. */
audio_result ws63_native_llcp_map_revision(uint16_t acb,uint32_t generation,
    uint32_t revision,ws63_native_map_snapshot *out);
/* Read-only exact timeline entry. Cumulative phase counters do not establish
 * whether this revision is settled; return the recorded entry, never infer
 * settled from a nonzero historical late/ACK counter. */
audio_result ws63_native_llcp_map_transition(uint16_t acb,uint32_t generation,
    uint32_t revision,audio_map_transition *out);
/* Task-only historical evidence, retained until the explicit LLCP close.
 * revision0 reads the latest snapshot; nonzero also requires its exact timeline
 * entry. Does NOT look up live native/Host objects, select a map or authorize
 * installation. Safe after parent destruction; owner/generation still apply.
 * Outputs remain untouched on failure. Never use this as an admission API. */
audio_result ws63_native_llcp_map_retained(uint16_t acb,uint32_t generation,
    uint32_t revision,ws63_native_map_snapshot *,audio_map_transition *);
/* Bounded owning-task diagnostic, including before the first trusted map.
 * Does not refresh/latch the reference, seed a timeline, admit OPEN or clear a
 * fault. live=0 forbids reading native pointers; copied binding metadata can
 * still explain destruction. Capture before explicit LLCP close clears it.
 * map_check_* describe the last reference-checked map hook, not an RF result.
 * ready is the unchanged initial-map guard AT CAPTURE, not the failed caller's
 * result. Failed API reads leave output untouched. */
typedef struct {
    uint64_t captured_us,reference_us,map_check_us;
    uint32_t generation,revision,instant,reference_sequence;
    uint32_t map_queued,map_acked,map_late,map_failed;
    audio_result binding_fault,map_fault,timeline_fault,ready,map_reference_result,map_record_result;
    uint16_t acb;
    uint8_t role,live,dead,closing,count,truncated,approved,settled,map_pending;
    uint8_t reference_invalid,tx_pending,tx_acked,lease,ingress,open_held,map_check_valid,map_phase,sed_valid;
    uint8_t lm_map[10],sed_map[10];
} ws63_open_map_probe;
audio_result ws63_native_llcp_open_probe(uint16_t,uint32_t,ws63_open_map_probe *);
/* G map arbitration, distinct from transport ACK ownership. Native queue
 * owns saved requests. No map/instant/wire changes or admission permission. */
typedef struct {
    uint32_t generation,scope,procedure,serial,deferred,restores;
    uint64_t started_us,deadline_us,released_us;
    audio_result fault;
    uint8_t held,ended; /* ended1: observed child, ended2: parent destroyed */
    /* Bounded entry evidence, not an authorization or native task identity.
     * First held call and last call are scalars; counters never wrap silently. */
    uint32_t entry_calls,held_calls,irq_calls,other_owner,existing,unavailable,map_queued_held;
    uint32_t parent_table;
    uint32_t request_event,request_destination;
    int32_t owner_tid,caller_tid,first_held_tid;
    uint16_t parent_state;
    uint8_t last_reason,first_held_reason,saturated;
} ws63_open_map_status;
enum { WS63_MAP_OPEN_NOT_HELD,WS63_MAP_OPEN_IRQ,WS63_MAP_OPEN_OTHER_OWNER,
    WS63_MAP_OPEN_IDENTITY,WS63_MAP_OPEN_EXISTING,WS63_MAP_OPEN_ELIGIBLE };
/* OTHER_OWNER is retained for entry-v1 evidence. Arbiter-v2 admits the pinned
 * non-IRQ Controller callback by native request and live parent identity;
 * it does not apply the unrelated Host API's owner TID to that callback. */
int ws63_native_llcp_open_map_defer(uint16_t acb,void *lm,void *message);
audio_result ws63_native_llcp_open_map_read(uint16_t acb,uint32_t generation,ws63_open_map_status *);
int lm_gle_req_map_upd_act(void *message);
typedef struct {
    audio_radio_instant remote_begin;
    uint32_t revision,instant,reference_sequence;
    uint64_t reference_age_us;
    uint8_t sed_map[10];
} ws63_event_map;
enum {
    WS63_MAP_REJECT_INPUT=1,WS63_MAP_REJECT_PARENT,WS63_MAP_REJECT_REFERENCE,
    WS63_MAP_REJECT_PROJECTION,WS63_MAP_REJECT_PARENT_MAP,WS63_MAP_REJECT_TIMELINE,
    WS63_MAP_REJECT_CONVERSION
};
/* Failure-only receipt. checked_us is the existing clock read at the rejected
 * step, never a later sample. A remote instant exists only after projection. */
typedef struct {
    uint64_t checked_us,reference_us,timeline_latest_us;
    uint32_t reference_sequence,reference_interval,live_interval,oldest_instant,latest_revision;
    audio_radio_instant remote_begin;
    audio_result timeline_fault;
    uint32_t ack_revision,ack_instant;
    ws63_map_ack_path ack_path;
    ws63_map_txpd_snapshot txpd;
    ws63_map_tx_cursor tx_now,tx_refresh;
    uint8_t stage,reference_invalid,t_reference_valid,remote_valid,count,truncated;
    uint8_t ack_approved;
} ws63_event_map_reject;
/* Controller/IRQ-safe read-only witness for an already selected event map.
 * Copies the exact recent native snapshot and accepted timeline entry under
 * the same exclusion as selection. No Host lookup, clock read, map seeding or
 * installation permission. Selected revision must exist in BOTH sources and
 * its native protocol->SED conversion must match. Outputs untouched on error. */
audio_result ws63_native_llcp_map_witness(uint16_t,uint32_t,const ws63_event_map *,
    ws63_native_map_snapshot *,audio_map_transition *);
/* One accepted first-event reservation. Local revision values are scoped to
 * this parent; cross-peer identity also needs instant and actual map bytes.
 * reference fields are evidence, not part of equality or a physical error bound. */
typedef struct {
    uint32_t generation,head_revision,revision,instant,span_us,reference_sequence;
    uint64_t reference_age_us;
    audio_radio_instant local_begin,remote_begin;
    uint16_t acb;
    uint8_t valid,sed_map[10];
} ws63_first_map;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
/* Under the existing event IRQ lock. Valid only for the authenticated
 * single-member FangGe experiment after its original first-map fence. */
audio_result ws63_vendor_b2_map_check(uint16_t acb,uint32_t generation,
    uint32_t epoch,const ws63_first_map *first);
#endif
/* Host-only, atomic read-only selection; requires a complete settled timeline,
 * no current native map procedure, and the full reservation under one map.
 * No output on failure. Does not allocate or authorize resource publication. */
audio_result ws63_native_llcp_first_map(uint16_t,uint32_t,audio_radio_instant,
    uint32_t,ws63_first_map *);
/* Controller/IRQ-safe first-event fence. No Host lookup, writes or callback.
 * A new head/procedure after publication invalidates this first-event lease. */
audio_result ws63_native_llcp_first_map_check(uint16_t,uint32_t,
    const ws63_first_map *,const ws63_event_map *);
/* IRQ-safe whole-window selection from a bounded transaction timeline and a
 * fresh actual parent reference. No Host lookup. Output untouched on failure;
 * BUSY for a window crossing an instant, STALE for evicted/old references.
 * The caller supplies the real local reservation, including any RX advance.
 * Optional reject is only written on failure, under the same IRQ exclusion. */
audio_result ws63_native_llcp_event_map(uint16_t acb,uint32_t generation,
    audio_radio_instant local_begin,uint32_t span_us,ws63_event_map *out,ws63_event_map_reject *reject);

void evt_task_gle_acb_add_instant_prog(uint16_t acb,const void *parameters);
void evt_task_gle_acb_refresh_map_instant(void *env,void *packet);
void lm_gle_acb_map_instant_prog_cbk(uint32_t fsm_id,uint8_t phase);
int lm_gle_map_ind_ack_act(void *message);
int lm_gle_map_ind_ack_instant_past_act(void *message);
int lm_gle_llcp_chnl_map_ind_act(void *message);
void lm_gle_acb_set_map(void *lm,uint16_t acb);
#endif
