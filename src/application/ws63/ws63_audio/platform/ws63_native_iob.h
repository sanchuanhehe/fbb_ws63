#ifndef WS63_NATIVE_IOB_H
#define WS63_NATIVE_IOB_H
#include "ws63_iob_update_profile.h"
#include <stdint.h>
#include "ws63_audio.h"
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) && defined(WS63_AUDIO_PCM_BODY_PERIODIC)
#include "ws63_native_work.h"
#endif
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) && !defined(WS63_AUDIO_PCM_1440_SESSION) && !defined(WS63_AUDIO_PCM_BODY_PERIODIC)
#error RX admission trace requires the high-SDU or explicit periodic BODY private queue ABI
#endif

/* Private native-copy capacity, separate from the public business SDU pool.
 * Only the explicitly selected periodic BODY transport owns this head. MIC is
 * removed by the Controller length query; type/MAC/CRC/PHY fields are not
 * guessed or reserved here. Default opaque images retain their original ABI. */
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
#include "audio_iob_frame.h"
enum { WS63_NATIVE_RX_BYTES=AUDIO_MAX_SDU+AUDIO_IOB_PERIODIC_BODY_HEAD };
#else
enum { WS63_NATIVE_RX_BYTES=AUDIO_MAX_SDU };
#endif

/* Version-pinned Controller integration API, not an application API. A bind
 * must come from successful normal ISO negotiation, with its parent ACB and
 * peer-visible 24-bit logical link id. Never derive the logical id from a
 * local SED handle. Formal bind uses the parent LLCP session generation.
 * Current probe/manual anchors are not negotiation evidence. */
typedef struct {
    uint64_t native_base;
    uint32_t generation, coarse,stream_epoch;
    uint16_t handle, length, status, fine;
    uint16_t native_event,group_counter,air_control;
    uint8_t metadata_valid;
#ifdef WS63_RX_NOTIFY_STAGE
    uint8_t notify_stage;
    uint32_t notify_age_us;
#endif
#if defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE) || defined(WS63_AUDIO_PCM_ZERO_TRACE)
    /* Private diagnostic ABI. Local TCXO interval bracketing publication of
     * this owned queue entry, after checked copy/layout capture; not RF time.
     * Dequeue is sampled under the existing lock before lending to Host RX.
     * Zero/backwards observations remain raw and never gate media delivery. */
    uint64_t enqueue_before_us,enqueue_after_us,dequeued_us;
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_RX_CHECKED_COPY)
    /* Private component ABI, uniform for the selected checked-copy image. Keep
     * the owned destination word-aligned for the native checked EM copy. */
    _Alignas(4)
#endif
    uint8_t payload[WS63_NATIVE_RX_BYTES];
#ifdef WS63_RX_WAKE_TRACE
    ws63_rx_wake_trace wake;
#endif
} ws63_native_rx;
#ifdef WS63_RX_NOTIFY_STAGE
_Static_assert(offsetof(ws63_native_rx,enqueue_before_us)==40,"RX stage must fit existing padding");
#endif
typedef void (*ws63_native_rx_callback)(const ws63_native_rx *, void *user);
typedef struct {
    uint32_t queued, delivered, overflow, invalid, released, quarantined;
    uint32_t terminate_queued, terminate_failed, terminate_acked, terminate_received, callback_in_irq;
    uint32_t stale_rx, retired, valid_observation, invalid_observation, late_terminate_ack;
    uint32_t cascade_queued, cascade_alloc_failed;
    uint32_t runtime_faults,fault_stops,valid_frames;
    uint32_t rx_descriptors,rx_error_frames;
    uint16_t last_rx_status;
    uint16_t used, high_water;
    /* Raw descriptor diagnostics only: missing bit15 and mask0x3b3f may
     * overlap. Do not name these CRC/MIC or count valid_frames as PCM SDUs. */
    uint32_t rx_missing_done,rx_masked;
    uint16_t rx_error_or,rx_first_error;
    /* Component admission cancellation only, never RF loss. Descriptor count
     * includes empty/native frames; copies are already in the owned FIFO. */
    uint32_t rx_paused_descriptors,rx_paused_copies;
} ws63_native_stats;
/* Component-lifetime observation, independent of radio/SDU/application counts.
 * offered counts calls to the owned descriptor consumer (not empty/error ISR
 * observations). freed counts actual RXPD frees. copied counts FIFO publish;
 * copy_retired counts worker returns, including cancelled copies. used
 * includes the borrowed tail, borrowed is0/1. No reset/ownership authority.
 * Task-only atomic snapshot, retained after unbind; errors leave out intact.
 * Counters saturate and invalidate proof without changing data processing. */
typedef struct {
    uint32_t offered,freed,copied,blocked,stale,invalid,full,quarantined;
    uint32_t copy_retired,copy_cancelled,binds,unbinds,saturated;
    uint32_t queued,delivered,used,borrowed,active_bindings;
} ws63_native_rx_custody;
audio_result ws63_native_iob_rx_custody_read(ws63_native_rx_custody *out);
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
#if WS63_AUDIO_VENDOR_RXPD_WINDOW != 1 || WS63_AUDIO_VENDOR_TX_RETIRE != 1 || WS63_AUDIO_QUERY_MEDIA != 1
#error The RXPD window is a private TX_RETIRE media observation only
#endif
/* Preserve the initial two slots and four descriptors either side of the
 * first DONE with a nonzero length field. n is one-based, zero if unused.
 * Rejected rows are bit patterns only. Even +4 may be stale slot data. */
enum { WS63_RX_EDGE_HEAD=2, WS63_RX_EDGE_SIDE=4,
       WS63_RX_EDGE_ROWS=WS63_RX_EDGE_HEAD+2*WS63_RX_EDGE_SIDE+1 };
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
/* Only public control projections. A missing read is never a zero state. */
typedef struct {
    uint16_t head,clock;
    uint8_t flags;
} ws63_rx_guard;
#endif
typedef struct {
    uint32_t n,coarse;
    uint16_t event,index,status,control,word,fine_raw;
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    ws63_rx_guard before,after;
    /* Read only before native release. Labels on rejected packets are raw
     * control words and cannot be used as an authenticated packet ID. */
    uint16_t raw12,raw14,raw24;
    uint8_t label; /* 0 unavailable, 1 both reads agree, 2 inconsistent */
#endif
} ws63_rx_edge;
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
enum { WS63_RX_LABEL_CODES=2 };
typedef struct {
    /* First loaded 0x8008 and 0x8010, even if outside the transition. */
    uint32_t first[WS63_RX_LABEL_CODES];
    ws63_rx_edge extra[WS63_RX_LABEL_CODES];
} ws63_rx_labels;
#endif
#endif
#ifdef WS63_AUDIO_QUERY_MEDIA
/* Read only RXPD metadata before native release. A nonzero +26 on a
 * rejected descriptor can be residue from an earlier use of the slot. */
enum { WS63_QUERY_RXPD_HEAD=16, WS63_QUERY_RXPD_BINS=8, WS63_QUERY_RXPD_EVENTS=384 };
/* One nibble per observed descriptor, low nibble first. This is a sequence
 * of bucket IDs, not reconstructed words or an implicit event counter.
 * Only a continuous one-descriptor-per-event run may be joined to a map. */
typedef struct {
    uint32_t discontinuities;
    uint16_t first,last;
    uint8_t packed[WS63_QUERY_RXPD_EVENTS/2];
} ws63_rxpd_track;
typedef struct { uint16_t event,status,word,index; } ws63_rxpd_word;
typedef struct {
    ws63_rxpd_word first;
    uint32_t ordinal,count;
} ws63_rxpd_bin;
/* One native binding, including time before START. Length is RXPD+26 >> 5
 * before the vendor MIC decision. No inference about SDU size or airtime. */
typedef struct {
    uint32_t cookie,valid,zero,shorter,four,larger,forwarded,unowned,no_content;
    uint32_t queried,returned_zero,unchanged,minus_four,other;
    uint16_t first_raw,first_returned,first_query_event,first_nonzero,first_nonzero_event;
    uint16_t first_length,first_event;
    uint32_t descriptors,missing_done,overflow;
    uint8_t ambiguous,used;
    ws63_rxpd_word head[WS63_QUERY_RXPD_HEAD];
    ws63_rxpd_bin errors[WS63_QUERY_RXPD_BINS];
    ws63_rxpd_track track;
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
    uint32_t edge_first;
    ws63_rx_edge edge[WS63_RX_EDGE_ROWS];
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    ws63_rx_labels labels;
#endif
#endif
} ws63_rx_boundary;
uint16_t ws63_query_iob_rx_length(uint16_t handle,uint8_t index);
audio_result ws63_native_iob_rx_boundary_read(uint16_t handle,uint32_t generation,
                                             ws63_rx_boundary *out);
#endif
/* Fault-event task snapshot of the owned SRAM ring, not a radio observation.
 * Three metadata positions: tail, second (if present), last (if distinct).
 * No payload/pointers/EM access, queue progress or lifetime authority. */
typedef struct {
    uint64_t native_base,enqueue_before_us,enqueue_after_us,dequeued_us;
    uint32_t generation,epoch;
    uint16_t slot,handle,length,event,group,status;
    uint8_t metadata_valid;
} ws63_rx_fault_point;
typedef struct {
    uint32_t generation,epoch,cookie,task;
    audio_result fault;
    uint16_t handle,parent,head,tail;
    uint8_t active,paused,held,stop,stopping,dead,parent_dead,polling,points;
    ws63_native_stats stats;
    ws63_native_rx_custody custody;
    ws63_rx_fault_point point[3];
} ws63_rx_fault_state;
/* Exact task/binding/generation; all failures leave output unchanged. */
audio_result ws63_native_iob_rx_fault_read(uint16_t,uint32_t,ws63_rx_fault_state *);
/* Diagnostic lifetime aggregate across owned bindings, not application RX or
 * RF timestamps. Enabled only in the explicit1440B session candidate. Gate is
 * the FIRST failed check in the existing lazy callback-admission predicate. */
enum { WS63_RX_GATE_ADMIT=0,WS63_RX_GATE_BINDING=1,WS63_RX_GATE_FAULT=2,
       WS63_RX_GATE_STOP=3,WS63_RX_GATE_GENERATION=4,WS63_RX_GATE_CHILD=5,
       WS63_RX_GATE_PARENT=6,WS63_RX_GATE_PAUSED=7 };
typedef struct {
    uint64_t first_descriptor_us,last_descriptor_us,first_queue_us,last_queue_us;
    uint64_t first_poll_us,last_poll_us,first_dequeue_us,last_dequeue_us;
    uint64_t first_admit_us,last_admit_us,first_stale_us,last_stale_us;
    uint32_t polls,busy,descriptors,queued,dequeued,admitted,stale,saturated;
    uint32_t first_generation;
    uint16_t first_handle,first_event,first_length,last_descriptor_event;
    uint8_t first_stale_gate,last_gate;
} ws63_native_rx_flow;
/* Task-only value snapshot, no reset/live state mutation. Default builds
 * return UNSUPPORTED without writing out. No cross-board clock calibration. */
audio_result ws63_native_iob_rx_flow_read(ws63_native_rx_flow *out);
enum { WS63_RX_EVENT_END=0,WS63_RX_EVENT_DATA=1,WS63_RX_EVENT_SAMPLES=48 };
typedef struct {
    uint16_t pd_status,pd_length,env_event;
    uint8_t processed,total,secondary,cursor,buffer,valid;
} ws63_native_rx_event_point;
typedef struct {
    uint64_t entered_us,left_us;
    uint32_t generation,ordinal;
    uint16_t handle,event;
    uint8_t kind,info_valid,post_owner,role,origin_irq;
    ws63_native_rx_event_point before,after;
} ws63_native_rx_event;
typedef struct {
    uint32_t dispatch[6],calls[2],used,skipped,overflow,invalid_post,saturated;
} ws63_native_rx_events;
/* The same explicit candidate only. Lifetime, bounded first20/each32 callback
 * samples. Point.valid: env1/mainSED2/secondarySED4/ring8/stable-status16;
 * fault32/stop64/parent-live128 are owner flags, not descriptor validity.
 * Raw counters are not assigned unverified hardware meanings. */
audio_result ws63_native_iob_rx_events_read(unsigned index,ws63_native_rx_events *stats,
    ws63_native_rx_event *sample);
#ifdef WS63_AUDIO_PCM_1440_SESSION
int evt_task_gle_iob_evt_cbk(void *task,const void *info);
int evt_task_gle_iob_rx_cbk(void *task,const void *info);
int evt_task_gle_iob_isr_cbk(uint8_t event,void *task,const void *info);
#endif
audio_result ws63_native_iob_init(ws63_native_rx_callback callback, void *user);
audio_result ws63_native_iob_bind(uint16_t iob, uint16_t acb, uint32_t logical_id, uint32_t generation);
/* RX-only installation for incremental data-path tests; DOES NOT enable LLCP
 * termination and is not evidence of a negotiated/standard ISO connection. */
audio_result ws63_native_iob_bind_rx(uint16_t iob, uint32_t generation);
audio_result ws63_native_iob_unbind(uint16_t iob);
/* Host-only monotonic RX barrier. ISR records capture this epoch under the same
 * lock; queued old records keep their original epoch. No wire fields changed.
 * Caller checks epoch before assembly/application delivery. Not clock sync. */
audio_result ws63_native_iob_rx_epoch(uint16_t iob,uint32_t generation,uint32_t epoch);
/* Private component-copy/borrower fence. Does not stop native radio/EEQ/RXPD,
 * reassembly or public PCM. Combine those separate fences before any install.
 * Binding cookie + monotonic drain sequence prevent same-generation reuse.
 * All APIs require the binding's constructing Host task, never an ISR.
 * pause closes copy/callback admission; queued copies retain FIFO ownership and
 * normal poll retires them without callback. It also forbids UPDATE resume.
 * A currently borrowed callback is allowed to return; no forced release. */
enum { WS63_RX_DRAIN_STOP=0,WS63_RX_DRAIN_UPDATE=1 };
typedef struct {
    uint32_t generation,cookie,sequence,epoch;
    uint16_t handle;
    uint8_t kind;
} ws63_native_rx_drain;
audio_result ws63_native_iob_rx_pause(uint16_t,uint32_t);
audio_result ws63_native_iob_rx_drain_begin(uint16_t,uint32_t,unsigned,ws63_native_rx_drain *);
/* OK proves no component copy/borrower remains for this exact paused owner.
 * Other bindings' entries/borrowers do not prevent it. No queue mutation. */
audio_result ws63_native_iob_rx_drain_quiescent(const ws63_native_rx_drain *);
/* Both modes require real component quiescence. resume1 is UPDATE only and
 * additionally requires a live healthy owner, strictly newer stream epoch and
 * no intervening pause/STOP. On failure the lease stays held. resume0 releases
 * ownership but keeps admission closed, including after native retirement. */
audio_result ws63_native_iob_rx_drain_end(const ws63_native_rx_drain *,int resume);
/* Normal START opens a previously stopped path only after a strictly newer
 * epoch and no held lease/copy/borrower. Does not reset native counters/credit. */
audio_result ws63_native_iob_rx_resume(uint16_t,uint32_t);
/* Read-only task-context prefix of component-owned native copies. This does
 * NOT close RX admission, borrow/release a record or advance stream_epoch.
 * through is the RX SED/PDU counter domain, never an SDU/descriptor counter.
 * cookie0 captures the current owner; subsequent observations must supply the
 * returned cookie. The borrowed FIFO tail remains included until its callback
 * returns. Later copies/other bindings do not make the old prefix nonempty.
 * An empty prefix is NOT an EEQ/late-radio/assembly/public-sink fence or lease.
 * Only the isolated media-update build enables this API; default UNSUPPORTED
 * leaves output/ownership unchanged, as does every other failure. */
typedef struct {
    uint64_t through_wire_counter;
    uint32_t generation,cookie,epoch;
    uint16_t handle,old_copies,later_copies,foreign_copies;
} ws63_native_rx_prefix;
audio_result ws63_native_iob_rx_prefix_read(uint16_t,uint32_t,uint32_t epoch,
    uint32_t cookie,uint64_t through_wire_counter,ws63_native_rx_prefix *);
/* Asynchronous native FSM request; OK means enqueued, never stopped. Duplicate
 * requests return BUSY. signal_peer=0 is local cascade/cancel after parent loss.
 * Caller must await native destruction + drained RX/TX before unbind succeeds. */
audio_result ws63_native_iob_stop(uint16_t iob,uint32_t generation,uint8_t reason,int signal_peer);
/* Also queues bounded, retryable local child stops after native parent loss. */
audio_result ws63_native_iob_poll(void);
/* Same context/reentry guard and parent-loss cascade. A zero RX budget runs
 * control/lifetime work without borrowing, delivering or releasing RX queue
 * storage. Later normal polling must still drain it. No ISR use. */
audio_result ws63_native_iob_poll_budget(unsigned maximum);
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
/* Task-only FIFO hint. Does not borrow storage, admit RX or clear a wake. */
int ws63_native_iob_rx_head_matches(uint16_t handle,uint32_t parent,uint32_t epoch);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Only the matching owner gets a counter. UINT64_MAX means no timing hint. */
/* Optional upper enqueue stamp is copied from the same locked head as
 * the counter. Neither is proof of delivery or a right to dequeue. */
int ws63_native_iob_rx_head_counter(uint16_t,uint32_t,uint32_t,uint64_t *,uint64_t *);
#endif
#endif
void ws63_native_iob_stats(ws63_native_stats *out);
/* Private per-binding terminal evidence, available until unbind: bit0 actual
 * peer termination dispatched, bit1 actual owned termination packet ACKed.
 * Return the latched runtime fault; absence/old generation never means success.
 * Task-only bounded snapshot; no native pointers or global counter inference. */
audio_result ws63_native_iob_terminal(uint16_t iob,uint32_t generation,uint8_t *flags);
typedef struct {
    uint32_t generation, coarse;
    /* Canonical ascending local pair: fine0..124; countdown RX raw0 carries
     * into the next coarse tick. Not a calibrated cross-device timestamp. */
    uint16_t fine, status;
} ws63_native_iob_observation;
/* First full-error-checked native RX, including an empty radio frame. Task-only
 * observation, NOT application SDU reception, encryption or ISO data-path proof. */
audio_result ws63_native_iob_observed(uint16_t iob,uint32_t generation,
    ws63_native_iob_observation *out);
/* Native lifecycle hooks: invalidate before free, retain owned queued records
 * until the worker drains them. Retirement is asynchronous: a callback already
 * admitted may finish; unbind remains BUSY until it and queued records drain.
 * Parent TX ownership retires only after native
 * parent destruction completes, not merely on an API close/disconnect request. */
void ws63_native_iob_retire(uint16_t iob);
void ws63_native_iob_retire_all(void);
void ws63_native_iob_parent_retire(uint16_t acb,int complete);
/* ISR-safe fault publication; suppress new RX delivery and request bounded,
 * retryable native local stop from the Host worker. Never frees resources. */
void ws63_native_iob_fail(uint16_t iob,uint32_t generation,audio_result reason);
/* Internal admission guard for the bounded native data path; IRQ-safe. */
int ws63_native_iob_tx_live(uint16_t iob,uint32_t generation);

/* Exact local symbol replacements; installed by the audited archive overlay.
 * No application callbacks or allocations in the RX interrupt path. */
/* Native third argument is event_info+8's uint16 event counter, not a pointer. */
void evt_task_gle_iob_process_rx_content_isr(void *env, uint8_t index, uint16_t event_count);
void evt_task_gle_iob_connection_established(void *env, uint8_t index);
void evt_task_gle_iob_process_rx_desc_isr(void *env,uint8_t index,uint16_t event_count);
void lm_gle_send_llcp_iob_terminate_ind(uint16_t iob, uint8_t reason);
void lm_gle_iob_send_terminate_process(void *lm_env, uint16_t iob, uint8_t reason);
int __wrap_hci_gle_rx_icb_data(void *message, uint16_t transport_length);
void evt_task_gle_acb_tx_ack_tx_node(void *env, void *node, const void *txpd, uint32_t fsm_id);
int __wrap_lm_gle_llcp_terminate_act(void *message);
#endif
