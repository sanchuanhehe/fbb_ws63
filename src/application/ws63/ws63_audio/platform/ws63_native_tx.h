#ifndef WS63_NATIVE_TX_H
#define WS63_NATIVE_TX_H
#include "ws63_audio.h"
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) && (WS63_AUDIO_VENDOR_FLUSH_FIRST != 1 || \
    WS63_AUDIO_VENDOR_TX_RETIRE != 1 || WS63_AUDIO_VENDOR_TX_PD != 1 || WS63_AUDIO_PCM_SECURE != 1)
#error First flush observation requires the isolated protected TX_RETIRE target
#endif
/* PRIVATE native periodic-PDU boundary, not a public ISO/PCM capability.
 * Two reserved TXPDs and EM buffers per open path; no per-PDU heap allocation.
 * Current implementation supports one owned IOB per Controller; secure builds
 * additionally require the live parent/child crypto owner. The private producer
 * handles at most two new PDUs/group, not a declaration of multi-SDU capability.
 * Wire DLI/SDU adaptation, negotiated service admission and RX sequence mapping
 * remain the caller's responsibility. Native return never proves peer receipt.
 * Live native retirements currently report TX_UNCONFIRMED for every raw bit
 * combination; this backend does not advertise certified per-SDU TX outcomes. */
#define WS63_TX_CREDITS 2u
/* Raw native input bytes, NOT the public business-SDU pool/capability. The
 * pinned TXPD length is11bits INCLUDING any Controller-added MIC. A caller
 * must separately admit its negotiated traffic, framing and actual airtime. */
#define WS63_TX_NATIVE_INPUT_VERSION 3u
#define WS63_TX_DESCRIPTOR_LENGTH_MAX 2047u
/* Owned storage policy, not a claim about every hardware fetch mode. The
 * pinned allocator returns block+2; keep that headroom, align forward INSIDE
 * the same block, and restore the original node before its actual free.
 * Normal PCM must not depend on a diagnostic capture flag for correct data.
 * Retain the old explicit ALIGN4 flag as an alias, not the policy selector. */
#if defined(WS63_AUDIO_PCM_TX_UNALIGNED_PROBE)
#if defined(WS63_AUDIO_PCM_TX_ALIGN4)
#error Conflicting owned-TX storage policies
#endif
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PCM_LAYOUT_CAPTURE) || !defined(WS63_AUDIO_PCM_TX_ENVELOPE))
#error Unaligned TX is an isolated secure envelope counterexample only
#endif
#define WS63_TX_STORAGE_ALIGNMENT 1u
#define WS63_TX_STORAGE_BOOT "PCM_TX_STORAGE version=1 alignment=1 allocator_headroom=2 restore=0 probe=1"
#else
#define WS63_TX_STORAGE_ALIGNMENT 4u
#define WS63_TX_STORAGE_BOOT "PCM_TX_STORAGE version=1 alignment=4 allocator_headroom=2 restore=1 probe=0"
#endif
#define WS63_TX_STORAGE_VERSION 1u
#define WS63_TX_ALLOCATOR_HEADROOM 2u
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
#if defined(WS63_AUDIO_PCM_TX_UNALIGNED_PROBE) || defined(WS63_AUDIO_PCM_TX_PREFIX_MARKER)
#error Block-start BODY cannot share the unaligned or prefix-marker experiment
#endif
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PCM_TX_ENVELOPE))
#error Block-start is an isolated secure periodic BODY envelope candidate
#endif
/* F=B, not an invented two-byte linked header. Caller still supplies the
 * complete native input (current periodic BODY3 + unchanged business SDU). */
#define WS63_TX_BLOCK_START_VERSION 1u
#else
#define WS63_TX_BLOCK_START_VERSION 0u
#endif
#ifdef WS63_AUDIO_PCM_TX_PREFIX_MARKER
#if WS63_TX_STORAGE_ALIGNMENT!=4u || (!defined(WS63_AUDIO_NATIVE_TEST) && !defined(WS63_AUDIO_PCM_TX_ENVELOPE))
#error Owned prefix marker requires aligned isolated TX envelope capture
#endif
/* Diagnostic canary in the two EXCLUSIVELY owned blocks, NOT a protocol head.
 * Seed before publication; restore only after native retirement + Host take.
 * One successful open per boot, no reset/rearm. No PCM/MIC or node metadata is
 * included in these four bytes. Geometry uncertainty retains resources. */
typedef struct {
    uint32_t generation,em_size,faults;
    uint16_t handle,stride,block[WS63_TX_CREDITS],offset[WS63_TX_CREDITS];
    uint8_t used,seeded,restored;
    uint8_t before[WS63_TX_CREDITS][4],marker[WS63_TX_CREDITS][4];
    uint8_t retired[WS63_TX_CREDITS][4],after[WS63_TX_CREDITS][4];
} ws63_native_prefix_trace;
/* Task-only immutable scalar snapshot after quiescent close. NULL while the
 * owner is active/preparing or before the first seed; no EM pointer escapes. */
const ws63_native_prefix_trace *ws63_native_tx_prefix_retired(void);
#endif
#ifdef WS63_AUDIO_VENDOR_TX_PD
/* Four initial programs, or bounded diagnostics for the selected window(s). All offsets
 * are local EM bytes. Never follow a sampled SED or TXPD pointer. */
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
#ifdef WS63_AUDIO_QUERY_RESTART
#define WS63_TX_PD_LIMIT 600u
#else
#define WS63_TX_PD_LIMIT 300u
#endif
#define WS63_TX_FLUSH_CLOCK_RETURN 12u
void ws63_native_tx_flush_clock(uint32_t coarse);
#else
#define WS63_TX_PD_LIMIT 4u
#endif
typedef struct {
    uint16_t handle,index,original,offset,pd,program4,program24;
    uint16_t callback,event,head,head_end,sed26,sed100,sed156;
    uint16_t pd4,pd8,pd10,pd18,pd22,pd24,retire_event;
    int native_result;
    uint8_t armed,observed;
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
    uint16_t clock_event;
    uint32_t coarse,shift,deadline;
    uint8_t clock_sampled;
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) || defined(WS63_AUDIO_VENDOR_TURN)
    uint16_t first_flush; /* Tail padding in the pinned snapshot ABI. */
#endif
#endif
} ws63_tx_pd_snapshot;
#if defined(WS63_AUDIO_VENDOR_FLUSH_FIRST) || defined(WS63_AUDIO_VENDOR_TURN)
_Static_assert(sizeof(ws63_tx_pd_snapshot)==68u,"unexpected TX snapshot ABI");
#endif
#endif
#if defined(WS63_AUDIO_PCM_TX_ENVELOPE) || defined(WS63_AUDIO_VENDOR_TX_PD)
/* Diagnostic only, called AFTER the original START programmer, while the exact
 * native installation is still owned. Bounded first-TX copy; never schedules,
 * frees, prints, follows a PD address, or changes a protocol result. */
void ws63_native_tx_observe_installed(void *env,uint32_t generation,uint16_t callback_event,int native_result);
#endif
typedef struct {
    uint32_t generation,ticket;
    uint64_t packet_counter;
    uint64_t wire_counter;
    uint64_t target_wire_counter; /* Exact native wire PDU, NOT a group ordinal. */
    uint8_t targeted;
    uint64_t collect_after_us,collect_through_us;
    uint8_t collection_valid;
    uint64_t submitted_us,programmed_us,returned_us,collected_us;
    /* Native PDU acceptance, not source generation/public copy or RF result.
     * submitted_us is the lower bracket immediately before QUEUED publication;
     * accepted_us the upper bracket. copy_begin_us precedes the owned EM copy.
     * Only successful publication carries this record; source SDU identity and
     * collection-group assignment remain the upper transport's responsibility. */
    uint64_t copy_begin_us,accepted_us;
    uint64_t generated_us; /* Source-local application timestamp, no calibration. */
    uint64_t deadline_us; /* Exact accepted software expiry, not native flush/ACK. */
    uint32_t source_generation; /* Public stream, distinct from native parent. */
    uint8_t generated_valid; /* Legacy private PDU submit leaves this0. */
    uint8_t accepted_valid; /* Positive monotonic TCXO bracket, NOT calibration. */
    uint16_t status8,status10,length;
    uint16_t programmed_status8;
    uint32_t retire_pc; /* Native return address; resolve against this ELF. */
    uint8_t retire_context; /* bit0: paused; bit1: no longer live. */
    uint16_t native_event;
    uint8_t wire_sequence;
    uint8_t raw_valid; /* Only a real INFLIGHT native retirement has PD status. */
    audio_result result;
#ifdef WS63_AUDIO_VENDOR_TX_PD
    ws63_tx_pd_snapshot pd;
#endif
} ws63_native_tx_result;
typedef struct {
    uint64_t sum_us,max_us;
    uint32_t samples,invalid;
} ws63_native_tx_delay;
#define WS63_TX_RAW_SOURCES 4u
typedef struct {
    uint32_t pc,context,samples;
    /* index: programmed PD+8 bit13 << 1 | retired PD+8 bit13.
     * Observation only. Neither bit13 nor this caller proves air outcome. */
    uint32_t bit13[4];
    uint16_t status8_or,status10_or;
} ws63_native_tx_raw_source;
typedef struct {
    uint32_t submitted,programmed,returned,cancelled,expired,invalid;
    uint32_t security,collected;
    uint32_t drains_started,drains_ended,drain_collisions;
    uint8_t drain_held;
    /* Rejected submissions never enter accepted/retired resource accounting.
     * Saturating observations only; they never grant a credit or ticket. */
    uint32_t reject_expired_before_copy,reject_expired_after_copy,reject_clock,reject_saturated;
    /* Native owner lifetime. These are collection-cutoff rejections, NOT
     * the final SDU deadline above or an air/ACK/flush result. Increment only
     * at the first rejecting guard; no extra clock, retry or credit change. */
    uint32_t reject_window_receipt,reject_window_before_copy;
    uint32_t reject_window_after_copy,reject_window_publication;
    uint32_t reject_copy; /* Bounds/checked-copy error; no accepted/credit debt. */
    uint32_t target_waits,target_missed,target_rejected;
    /* Collected raw bit7 combinations: PD+8 bit7 | (PD+10 bit7 << 1).
     * No ACK/TIMEOUT names: register meaning is still under ABI review. */
    uint32_t raw[4];
    uint16_t last_status8,last_status10;
    ws63_native_tx_raw_source sources[WS63_TX_RAW_SOURCES];
    uint32_t raw_source_overflow;
    ws63_native_tx_delay submit_program,program_return,return_collect;
    /* Longest observed submit->collect for ONE actually programmed ticket.
     * Stage maxima above may belong to different packets and cannot be added.
     * Task-only bounded capture; no claim about air result/public completion. */
    uint32_t residency_samples,residency_invalid;
    ws63_native_tx_result longest_residency;
    uint16_t free,queued,inflight,completed;
    /* Actual pointers reserved by this path, distinct from global free pools.
     * Does not attribute resources owned by ACB or any other native client. */
    uint16_t reserved_txpd,reserved_buffers;
    uint8_t paused;
    /* Diagnostic counts never authorize counter reuse. The current window
     * survives completion collection and pause/resume until native retirement. */
    uint32_t program_groups,group_quota_waits,counter_faults;
    uint64_t descriptor_base,wire_base;
    uint8_t counter_used,new_packets,batch_high;
    uint32_t phy_checked,phy_applied,phy_faults;
    uint8_t phy_before,phy_after;
} ws63_native_tx_stats;
typedef struct {
    uint32_t generation;
    uint16_t maximum_sdu,buffer_bytes;
    uint8_t free,queued,inflight,done,paused;
} ws63_native_tx_capacity;
/* Owning task only, two-slot read-only snapshot of ACTUALLY reserved storage.
 * buffer_bytes is the minimum usable data region after address alignment and
 * includes any MIC space; maximum_sdu is the legacy INTERNAL field name for
 * this open path's native INPUT limit, not a public business-SDU capability.
 * No allocation, credit consumption, retirement or lease. DONE is owned until
 * take. Failure leaves output unchanged; not a cross-group resource proof. */
audio_result ws63_native_tx_capacity_get(uint16_t,uint32_t,ws63_native_tx_capacity *);
/* PRIVATE bounded pressure observation, no lease/credit/retirement authority.
 * SW states0 FREE,1 QUEUED,2 INFLIGHT,3 DONE. A DONE slot is safely retired but
 * still owned until Host take; its result is not an air/application outcome.
 * Current descriptor words may change in hardware even while IRQs are masked;
 * they are raw observations, not ACK/CRC/MIC/flush classifications. FREE rows
 * are zeroed, never expose stale tickets. Owning task/exact source generation
 * only, no callbacks/MMIO writes/queue progress. Failure leaves output intact. */
typedef struct {
    uint64_t submitted_us,programmed_us,returned_us,deadline_us,wire_counter;
    uint32_t ticket,source_generation;
    uint16_t length,index,descriptor,status8,status10,retired_status8,retired_status10;
    uint8_t state,descriptor_valid,retirement_valid,retired_status_valid;
    audio_result retirement_result; /* meaningful only if retirement_valid */
} ws63_native_tx_pressure_slot;
typedef struct ws63_native_tx_pressure {
    uint32_t generation,source_generation,submitted,programmed,returned,collected;
    uint16_t handle;
    uint8_t paused,free,queued,inflight,done;
    ws63_native_tx_pressure_slot slot[WS63_TX_CREDITS];
} ws63_native_tx_pressure;
audio_result ws63_native_tx_pressure_get(uint16_t,uint32_t,uint32_t,ws63_native_tx_pressure *);
#if defined(WS63_AUDIO_PCM_RETAINED_RESTART) || defined(WS63_AUDIO_NATIVE_TEST)
/* Local owned-resource checkpoint, NOT a security/air/SDU certificate.
 * Counter bases are the last programmed group, not a current radio clock.
 * No pointer or key escapes. Output unchanged on failure; owning task only. */
typedef struct {
    uint64_t descriptor_base,wire_base;
    uint32_t generation,submitted,programmed,collected;
    uint16_t handle,index[2],offset[2];
    uint8_t paused,have_counter,counter_used,free,queued,inflight,done;
} ws63_native_tx_checkpoint;
audio_result ws63_native_tx_checkpoint_get(uint16_t,uint32_t,ws63_native_tx_checkpoint *);
#endif
/* Reserve two bounded native blocks for max_input_bytes BEFORE an optional
 * Controller MIC. This owner treats input as opaque; no header is added or
 * inferred. Limits come from descriptor width, live EM block capacity and
 * alignment, not AUDIO_MAX_SDU (the independent public PCM pool). Success is
 * storage admission only: the sole caller must still validate the selected
 * wire mode, SDU/PDU geometry, security, negotiated traffic and airtime. */
audio_result ws63_native_tx_open(uint16_t handle,uint32_t generation,uint16_t max_input_bytes);
/* Optional one-shot local eligibility gate, before any submit. Does not alter
 * negotiated radio anchors or create PCM; caller must submit already generated
 * data and retain/retry on NO_CREDIT. No programming before this TCXO time. */
audio_result ws63_native_tx_start_at(uint16_t handle,uint32_t generation,uint64_t local_us);
/* Read-only initial source phase for a10ms/20ms single-opportunity schedule. Uses a
 * recent actual producer invocation, not a Controller pointer or air timestamp.
 * Requested period must match the live native group and the sampled producer
 * configuration. Select the versioned ws63_pcm_source policy (half-period by
 * default, explicit20ms experiment may choose5ms lead) with >=1ms setup and at most
 *1.5period sample age. This is an engineering preparation policy, not measured
 * airtime, RF capability admission or subsequent source-clock discipline. */
audio_result ws63_native_tx_source_origin(uint16_t handle,uint32_t generation,
    uint32_t period_us,uint64_t *origin_us,uint64_t *producer_us);
/* Task-only copy-on-submit. Rejection retains no caller buffer; OK consumes
 * one credit until a real native return/cancellation is collected in task.
 * Source must be caller-owned storage outside Controller EM. EM aliases are
 * rejected before copying, including overlap and other/in-flight blocks. */
audio_result ws63_native_tx_submit(uint16_t handle,uint32_t generation,uint32_t ticket,
    const uint8_t *data,uint16_t length,uint64_t deadline_us);
/* Exact sideband source identity, copied with the owned PDU. Does not alter
 * PCM bytes, assign a collection window, or treat submit time as generation. */
audio_result ws63_native_tx_submit_origin(uint16_t handle,uint32_t generation,uint32_t ticket,
    const uint8_t *,uint16_t,uint32_t source_generation,uint64_t generated_us,uint64_t deadline_us);
typedef struct {
    const uint8_t *data;
    uint32_t ticket;
    uint16_t length; /* TOTAL opaque input, prefix included; no Controller MIC */
    uint8_t prefix_length;
    uint8_t prefix[3]; /* optional bounded bytes, no inferred wire head/mode */
} ws63_native_tx_input;
/* prefix_length0 preserves the flat input contract. Otherwise data points to
 * length-prefix_length bytes (NULL allowed only when that count is0). Prefix
 * bytes precede data INSIDE the existing align4 destination, never at P-2.
 * Both are copied by the same owned submit (atomic for a pair); no borrowed pointers remain.
 * This is storage composition only, not permission to duplicate hardware heads. */
typedef struct {
    uint64_t counter,after_us,through_us;
    uint8_t bounded;
} ws63_native_tx_window;
/* One immutable received-complete SDU bracket in the SAME local-us domain.
 * The owner must establish its actual access-layer boundary and accepted
 * session/child/clock mapping; this value cannot manufacture that evidence.
 * target.counter is the FIRST native wire PDU counter, not a group ordinal.
 * BN2 requires an even start with room for both wire and descriptor counters.
 * Whole receipt bracket and complete owned publication must fit the window. */
typedef struct {
    ws63_native_tx_window target;
    uint64_t received_before_us,received_after_us;
} ws63_native_tx_pair_window;
/* PRIVATE two-PDU atomic acceptance into THIS owner, not a second sender.
 * Requires BN2/FT1, both reserved credits FREE and a common source generation,
 * generation-complete time and deadline. Inputs are opaque native bytes: this
 * does not choose a framing mode or encode/authorize a standard SDU. No heap,
 * extra credit, source borrowing after return or application callback.
 * OK accepts BOTH; rejection publishes neither and creates no ticket/order/
 * completion/credit debt. Copied bytes may remain in unpublished private EM.
 * This mode cannot mix with single FIFO/group-bound submits during one open,
 * including STOP/START. A pair waits for a whole unused native group quota;
 * per-PDU deadline/security faults can still prevent actual transmission.
 * Caller must collect BOTH real retirements before completing/releasing its
 * one SDU and must separately prove collection, framing, scheduling and RX.
 * No board/protocol caller is enabled by adding this primitive. */
audio_result ws63_native_tx_submit_pair(uint16_t handle,uint32_t generation,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t source_generation,
    uint64_t generated_us,uint64_t deadline_us);
/* Same owner/copy/retirement as pair, with an exact immutable target/window.
 * This scheduling kind is fixed for the native open (cannot mix with FIFO
 * pair/single or single group-bound). Both PDUs target counter/counter+1 in
 * one group. Future targets wait; missed targets expire without programming,
 * never silently retarget. No new pool, callback or framing capability.
 * Inputs, including receipt/window, must remain immutable until return. */
audio_result ws63_native_tx_submit_pair_window(uint16_t,uint32_t,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t,
    uint64_t generated_us,uint64_t deadline_us,const ws63_native_tx_pair_window *);
/* PRIVATE dual-SDU primitive, separate from a two-fragment SINGLE SDU.
 * Each ticket owns one complete opaque PDU, its own origin, receipt bracket,
 * opening and expiry. One common stream generation and producer cutoff.
 * Caller verifies framing, ordinal, source clock and association with the
 * accepted wire. Exact targets are an even wire counter and its successor.
 * No format/PHY admission or scheduling change in an existing open.
 * Inputs are immutable and borrowed through return. Both are accepted or
 * neither is published (private FREE bytes may have been copied). Each real
 * take carries that ticket's generated_us, deadline_us and collection bounds;
 * retire independently, including cancellation, expiry and UNCONFIRMED. */
typedef struct {
    ws63_native_tx_pair_window window;
    uint64_t generated_us,deadline_us;
} ws63_native_tx_sdu_timing;
audio_result ws63_native_tx_submit_dual_window(uint16_t handle,uint32_t generation,
    const ws63_native_tx_input input[WS63_TX_CREDITS],uint32_t source_generation,
    const ws63_native_tx_sdu_timing timing[WS63_TX_CREDITS]);
/* PRIVATE execution primitive for a future standard SDU collector. The caller
 * must derive this exact wire counter from the accepted instant, verified
 * counter origin and complete-SDU collection window; this API does not do that
 * clock/SDU association or authorize nonzero A/R. Currently one new PDU/group
 * only. It copies once, waits for the requested group, and retires unprogrammed
 * if that group is missed; never silently moves the payload to another group.
 * FIFO/group scheduling cannot mix during one native open (including restarts).
 * No callbacks in ISR, added pool, resource release, counter rollback or RF ACK.
 * A missed queued target completes software TIMEOUT; credit returns after take. */
audio_result ws63_native_tx_submit_group(uint16_t handle,uint32_t generation,uint32_t ticket,
    const uint8_t *,uint16_t,uint32_t source_generation,uint64_t generated_us,uint64_t deadline_us,
    uint64_t target_wire_counter);
/* Exact local collection interval, checked after copy and after tentative
 * publication while IRQ excludes the producer. This does NOT calibrate the
 * caller's window. Errors leave FREE and no ticket/order/credit debt. */
audio_result ws63_native_tx_submit_window(uint16_t,uint32_t,uint32_t,const uint8_t *,uint16_t,
    uint32_t,uint64_t generated_us,uint64_t deadline_us,const ws63_native_tx_window *);
/* Same SINGLE owned submit and targeted BN1 scheduling, with optional bounded
 * prefix+DATA composition and an immutable complete-SDU receipt bracket.
 * No second sender/mode selector. Copies prefix INSIDE the aligned EM block;
 * no P-2 write. Complete receipt and final publication must fit the window.
 * pair_window is reused as a VALUE layout here; BN2 even-counter restrictions
 * belong only to the pair entry. Inputs are borrowed immutable until return.
 * Failure creates no accepted ticket/credit debt; private FREE bytes may have
 * been copied. Caller must independently prove framing/SDU/RX/PHY admission. */
/* Default: metadata is frozen under a separate lock, then the shared single
 * submit reacquires/revalidates. The explicit INPUT_SINGLE_LOCK candidate
 * freezes the same metadata inside that final native owner lock; all live,
 * security/capacity/time and post-copy guards remain. No earlier credit debt.
 * Preparation trace2 interleaves input entry, native entry/lock, input freeze,
 * eligibility; compare selected->eligibility, not just moved entry markers. */
audio_result ws63_native_tx_submit_input_window(uint16_t,uint32_t,const ws63_native_tx_input *,
    uint32_t,uint64_t generated_us,uint64_t deadline_us,const ws63_native_tx_pair_window *);
/* Same prefix copy/ownership, explicitly untargeted FIFO scheduling. Does not
 * claim a complete-SDU receipt/window or assign a protocol collection group.
 * BN1/FT1 only, cannot mix with targeted/pair scheduling in the same open.
 * Source identity remains exact; all live/security/capacity/deadline and EM
 * exclusion checks run in the same owned submit. Not a wire-mode selector. */
audio_result ws63_native_tx_submit_input_origin(uint16_t,uint32_t,const ws63_native_tx_input *,
    uint32_t,uint64_t generated_us,uint64_t deadline_us);
/* Diagnostic scalar copy only, never a resource/credit/acceptance receipt.
 * enter precedes IRQ exclusion; locked is inside it. eligible/copied/published
 * reuse the EXISTING acceptance clocks (including checks, not pure memcpy).
 * flags1/2/4 name reached clocks;8 is successful publication, NOT air success.
 * Only the last owning-task call is retained. Read immediately after submit;
 * a later call/reused ticket replaces it. No Controller/caller pointers. */
typedef struct {
    uint32_t generation,source_generation,ticket,serial;
    uint64_t enter_us,locked_us,eligible_us,copied_us,published_us,unlock_us;
    /* BODY input wrapper only: v1 before metadata exclusion/after restore;
     * selected v2 input_enter before native call, input_exit after metadata
     * freeze INSIDE native exclusion. Includes wall wait, not CPU time.
     * Zero for legacy raw submits and an unavailable preparation witness. */
    uint64_t input_enter_us,input_exit_us;
    audio_result result;
    uint16_t handle;
    uint8_t flags,valid;
} ws63_native_tx_attempt;
#ifdef WS63_AUDIO_PCM_TX_NATIVE_FRONTIER
audio_result ws63_native_tx_attempt_read(uint16_t,uint32_t,uint32_t,uint32_t,ws63_native_tx_attempt *);
#endif
#ifdef WS63_AUDIO_PCM_TX_CUTOFF_TRACE
#if !defined(WS63_AUDIO_PCM_TX_NATIVE_FRONTIER) || !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || defined(WS63_AUDIO_PCM_INPUT_SINGLE_LOCK)
#error "TX cutoff trace requires periodic BODY with the two-lock frontier"
#endif
/* Diagnostic owner totals. Only the earliest observed late sample is counted.
 * An unavailable witness cannot be inferred from a prior ticket. */
typedef struct {
    uint32_t input_enter,input_exit,native_enter,locked,eligible,unknown;
} ws63_tx_cutoff_points;
typedef struct {
    ws63_tx_cutoff_points points;
    uint32_t receipt,before_copy,after_copy,publication,saturated;
} ws63_tx_cutoff_snapshot;
_Static_assert(sizeof(ws63_tx_cutoff_snapshot)==44,"unexpected cutoff observation growth");
audio_result ws63_native_tx_cutoff_get(uint16_t,uint32_t,ws63_tx_cutoff_snapshot *);
#endif
typedef struct { uint64_t counter,producer_us;uint32_t group_ticks; } ws63_native_tx_group_reference;
/* Task-owned read-only actual native group, never an incrementing allocator.
 * It may advance before submission; target enforcement handles that race. */
audio_result ws63_native_tx_current_group(uint16_t,uint32_t,ws63_native_tx_group_reference *);
/* Explicit BN1/BN2 producer snapshot. first_wire_pdu is the installed SED
 * base in39-bit WIRE PDU units; it is NOT the logical group ordinal, the
 * post-increment descriptor base, nonce or SDU sequence. new_pdus is the
 * admitted native stride. An accepted group/PDU origin mapping must be joined
 * by the owner; never blindly divide this value by new_pdus.
 * Task-owned, IRQ-serialized, bounded and read-only. Requires a live unpaused
 * producer, single native event, exact FT1/NSE/BN readback and a fresh local
 * producer timestamp. BN2 requires even base and room for the entire pair.
 * No counter advance, target assignment, clock calibration, resource lease,
 * security admission or completion/air-success guarantee. Submission still
 * rechecks live security, resources, time and the exact target. Legacy query
 * above remains BN1-only. Errors leave out unchanged; no alias with native
 * state, node/buffer metadata or EM is allowed. */
typedef struct {
    uint64_t first_wire_pdu,producer_us,observed_us;
    uint32_t generation,group_ticks;
    uint16_t handle;
    uint8_t new_pdus;
} ws63_native_tx_producer_reference;
audio_result ws63_native_tx_producer(uint16_t,uint32_t,ws63_native_tx_producer_reference *);
/* PRIVATE WS63_AUDIO_IOB_MEDIA_UPDATE backend; default builds return
 * UNSUPPORTED without output. No production caller/streaming update capability
 * is registered until the RX timeline and final installation owner are ready.
 * Read-only, bounded old-prefix accounting while the producer keeps running.
 * through_wire_counter is in the ORIGINAL SED/PDU domain, NOT descriptor base,
 * native START/CANCEL ordinal or application SDU sequence. Caller must bind its
 * mapping to the accepted schedule/installation; this query cannot derive it.
 * Require bounded BN1/FT1 collection for every occupied slot and the exact
 * source generation. Verify the actual native programmed list contains exactly
 * our INFLIGHT nodes; unknown/cyclic/unmatched references fail without output.
 * OK means a valid snapshot, NOT a lease, mutation, quiescence or install grant.
 * old_collected additionally needs actual SED base past the boundary and every
 * old QUEUED/INFLIGHT/DONE record taken by Host. Newer references may remain.
 * No submit gate, descriptor/pool/credit/counter change, allocation or callbacks.
 * Join with actual old EEQ END, accepted timeline, live security/resource and
 * final native publication guards; don't use alone to release/change anything.
 * All errors leave out unchanged; out must not overlap native/owned storage. */
typedef struct {
    uint64_t through_wire_counter,current_wire_counter,captured_us;
    uint32_t generation,source_generation;
    uint16_t handle;
    uint8_t old_queued,old_inflight,old_done,later_queued,later_inflight,later_done;
    uint8_t free,old_collected;
} ws63_native_tx_prefix;
audio_result ws63_native_tx_prefix_read(uint16_t,uint32_t,uint32_t source_generation,
    uint64_t through_wire_counter,ws63_native_tx_prefix *);

audio_result ws63_native_tx_take(uint16_t handle,uint32_t generation,ws63_native_tx_result *out);
/* STOP keeps the associated IOB and its fixed pool alive. pause atomically
 * rejects new submissions and cancels QUEUED copies, never INFLIGHT nodes.
 * OK means the admission/programming gate is closed, NOT quiescence. Continue
 * collecting real completion/cancellation records. quiescent is OK only after
 * every record was taken and no native references remain. The session owns
 * its two-second stop deadline; a timeout must retain the live pool.
 * resume requires paused+quiescent and a live native link with its expected
 * security owner. Neither resume nor collection restores this group's quota.
 * All calls are owner-task only. No allocation/free or native termination. */
audio_result ws63_native_tx_pause(uint16_t handle,uint32_t generation);
audio_result ws63_native_tx_quiescent(uint16_t handle,uint32_t generation);
audio_result ws63_native_tx_resume(uint16_t handle,uint32_t generation);
/* Private exclusive drain of this fixed pool, shared by normal STOP and a
 * future ISO update. BEGIN cancels QUEUED only; INFLIGHT/DONE must really retire
 * and be taken. No allocation, credit expansion, nonce reset or radio update.
 * UPDATE requires a live unpaused path; STOP also permits fault/retired cleanup.
 * Tokens belong to the constructing Host and a monotonic pool-drain sequence.
 * Failure does not publish an output or transfer a buffer. */
enum { WS63_TX_DRAIN_STOP=0,WS63_TX_DRAIN_UPDATE=1 };
typedef struct { uint32_t generation,sequence;uint16_t handle;uint8_t kind; } ws63_native_tx_drain;
audio_result ws63_native_tx_drain_begin(uint16_t,uint32_t,unsigned,ws63_native_tx_drain *);
/* Resource-only proof: every record taken and original native TX lists empty
 * (or both environments gone). Not EEQ/RX/app retirement or install authority. */
audio_result ws63_native_tx_drain_quiescent(const ws63_native_tx_drain *);
/* END requires every owned slot FREE. keep-paused release is cancellation,
 * not proof of radio quiescence; callers must use the query separately.
 * resume1 additionally requires UPDATE, live/security/empty native lists and
 * no intervening STOP. Errors retain the lease. Ordinary resume/close cannot
 * bypass a held token; no counter/group quota is restored by successful END. */
audio_result ws63_native_tx_drain_end(const ws63_native_tx_drain *,int resume);
/* Requires native event and LM destroyed, no in-flight/queued/done records.
 * Returns BUSY instead of force-free. Consume cancellation results first. */
audio_result ws63_native_tx_close(uint16_t handle,uint32_t generation);
void ws63_native_tx_stats_get(ws63_native_tx_stats *out);
int ws63_native_tx_attached(uint16_t handle,uint32_t generation);
void evt_task_gle_iob_prog_hci_data(void *env);
int evt_task_gle_iob_tx_node_free(void *node);
#endif
