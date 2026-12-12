#ifndef WS63_NATIVE_CHANNEL_H
#define WS63_NATIVE_CHANNEL_H
#include "ws63_iob_update_profile.h"
#include "ws63_native_iob_start.h"
#include "ws63_native_iob.h"

/* Private native association owner. The caller must already own a successful
 * standard LLCP negotiation and its parent/session. No service acceptance is
 * inferred here. It has no automatic start/stop timer, PCM source or app logic.
 * Zero-initialize once; all calls run on one Host task. Public audio handles
 * must not expose this private native handle or its copied construction plan. */
typedef enum { WS63_CHANNEL_EMPTY, WS63_CHANNEL_OPENING, WS63_CHANNEL_ACQUIRING,
    WS63_CHANNEL_LINK_READY, WS63_CHANNEL_STOPPING, WS63_CHANNEL_CLOSED,
    WS63_CHANNEL_FAULTED } ws63_channel_state;
/* Last successful parent capture at OPEN preflight. Bounded owner storage;
 * checks==0 means not executed, not a measured zero clock or radio result. */
typedef struct {
    uint64_t entered_us,observed_us,sampled_us;
    uint32_t checks,reference;
    audio_result result;
} ws63_channel_preflight;
#ifdef WS63_AUDIO_VENDOR_INSTALL
/* First unsuccessful start_into return, before a later poll can replace build.
 * The channel owns the immutable wire and parent/operation identity. No timer
 * read or observation of hardware is performed by this snapshot. */
typedef struct {
    uint64_t sampled_us;
    uint32_t attempt,reference,remote_tick,current_reference;
    uint32_t checks,anchor,clock,lead;
    int native_status;
    audio_result result,admission;
    uint16_t handle;
    uint8_t prechecked,precheck_reason,stage,reason,published;
    uint8_t installed,scheduled,retained,crypto_consumed;
} ws63_open_first_attempt;
_Static_assert(sizeof(ws63_open_first_attempt)<=64,"bounded initial OPEN evidence");
#endif
/* First safely retired pre-publication CLOCK timeout, plus bounded aggregate.
 * No raw hardware result/physical clock failure is inferred from this record. */
typedef struct {
    uint64_t first_us,last_us,deadline_us;
    uint32_t count,reference;
    audio_result result;
    int native_status;
    uint16_t handle;
    uint8_t stage,published;
} ws63_channel_clock_retry;
typedef struct {
    ws63_channel_state state;
    long task;
    uint32_t generation,epoch,crypto_epoch; /* parent generation and independent operation epoch */
    uint16_t acb,handle;
    uint8_t owned,native_retired,stop_requested,stop_submitted,signal_peer,reason;
    uint8_t needs_parent_close,polling;
    uint64_t deadline_us;
    audio_result fault;
    /* GLOBAL native group named by wire.instant. Initial OPEN zero; advanced
     * together with the accepted wire only after verified update retirement.
     * This is neither a PDU counter origin nor an RX/PCM session epoch. */
    uint64_t origin_group;
    audio_iob_wire wire;
    ws63_iob_parent parent;
    ws63_native_iob_start_plan plan;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    /* Actual retained initial OPEN plan, distinct from mutable runtime plan.
     * No full plan duplicate; original first_map proof is preserved separately
     * by update retirement. Cleared only by commit_open for a new epoch. */
    struct {
        audio_iob_wire wire;
        uint32_t installation;
        uint16_t reservation_ticks;
        uint8_t sed_map[10],captured;
    } initial_plan;
#endif
    ws63_native_iob_build build;
    ws63_native_iob_observation observation;
    ws63_channel_preflight preflight;
    ws63_channel_clock_retry clock_retry;
    uint32_t reference_retries;
    ws63_iob_reference_precheck first_reference_retry;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    ws63_open_first_attempt first_failed_start;
    /* One observation per OPEN, independent of the replaceable build. */
    struct {
        uint64_t entered_us;
        uint32_t expected_coarse,projected_coarse,reference;
        uint16_t expected_fine,projected_fine;
        audio_result result;
    } refresh;
#endif
} ws63_native_channel;

/* Copy negotiated inputs and reserve this owner; no native construction yet.
 * OK means accepted. poll performs construction and observes a real valid
 * frame before LINK_READY; that state is NOT SDU path installation or PCM. */
audio_result ws63_native_channel_open(ws63_native_channel *,uint32_t epoch,const audio_iob_wire *,const ws63_iob_parent *);
/* Secure experiment uses the accepted OPEN epoch for its private identity. */
audio_result ws63_native_channel_open_secure(ws63_native_channel *,uint32_t epoch,const audio_iob_wire *,const ws63_iob_parent *);
/* Asynchronous stop with two-second guard. Repeated close does not extend it.
 * signal_peer=0 is only for parent loss/local teardown. A failure is latched:
 * cleanup may proceed, but never converts that operation into success. */
audio_result ws63_native_channel_close(ws63_native_channel *,uint32_t epoch,uint8_t reason,int signal_peer);
/* Caller must keep polling, including after failure. When native_retired is
 * set, retire TX/SDU owners; native unbind stays BUSY while they reference it.
 * CLOSED proves native destruction and unbind, not content/latency acceptance.
 * needs_parent_close requires the higher owner to disconnect the real parent.
 * FAULTED cannot be reused even after late cleanup; recover a fresh session. */
audio_result ws63_native_channel_poll(ws63_native_channel *);
#if defined(WS63_AUDIO_PCM_DUE_PRIORITY) || defined(WS63_AUDIO_PCM_BODY_TASK_SERVICE)
/* Existing lifecycle validation/cascade with ZERO RX queue drain; only an
 * already LINK_READY owner is eligible. Does not replace normal polling. */
audio_result ws63_native_channel_poll_control(ws63_native_channel *);
#endif
#endif
