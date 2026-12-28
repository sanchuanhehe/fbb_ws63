#ifndef WS63_NATIVE_IOB_CONFIG_H
#define WS63_NATIVE_IOB_CONFIG_H
#include "ws63_iob_update_profile.h"
#include "ws63_rx_status.h"
#include "ws63_audio.h"
#include "ws63_native_map.h"
#include "ws63_native_scheduler.h"
#include "ws63_native_event_fence.h"

/* PRIVATE, hash-pinned construction boundary, NOT standard ISO admission.
 * Explicit native ticks are 125us. Their mapping from standard first/second
 * airtime and gaps is constrained by the caller's versioned plan. Default
 * GFSK/1MHz; isolated GFSK2M and PSK4M builds require their exact readback rows.
 * Shared bidirectional PID/CRC24 and one new packet/flush=1 only. Nonzero
 * crypto_epoch requires parent-auth construction support and a reserved private
 * key/IV identity; it does NOT advertise or validate secure PCM airtime.
 * Caller supplies the validated future anchor/channel map in legacy80 and
 * serializes lifecycle work. Construction locks task scheduling; an optional
 * publication guard also locks IRQs across the scheduler call. map_valid opts
 * into installing the SED map before scheduling and restoring it on updates.
 * No radio-ready/established callback or PCM capability is implied by OK. */
/* Private publication guard: bounded, no waits/allocations/callbacks. Invoked
 * with IRQs locked immediately before and after the native scheduler call.
 * A post-publication failure MUST retain native resources, not unwind/free an
 * already published task. user is borrowed only until start returns. */
typedef audio_result (*ws63_native_iob_guard)(void *user,uint16_t handle,int published);
enum { WS63_IOB_PHY_GFSK1M=0, WS63_IOB_PHY_PSK4M_MCS10=1, WS63_IOB_PHY_GFSK2M=2,
       WS63_IOB_PHY_FT2_2M_MCS6=3 };
typedef struct {
    uint32_t checks,stage,expected_reference,current_reference,anchor,clock,lead;
    uint32_t expected_coarse,projected_coarse;
    uint16_t expected_fine,projected_fine;
    uint8_t published,reason;
} ws63_iob_publication_observation;
enum { WS63_REFERENCE_OK=0,WS63_REFERENCE_PARENT=1,WS63_REFERENCE_ROLLBACK=2,
    WS63_REFERENCE_PROJECT=3,WS63_REFERENCE_MAPPING=4,WS63_REFERENCE_FIRST_MAP=5 };
typedef struct {
    uint32_t expected_reference,current_reference,expected_coarse,projected_coarse;
    uint16_t expected_fine,projected_fine;
    audio_result result;
    uint8_t reason;
} ws63_iob_reference_precheck;
enum { WS63_PUBLISH_PARENT=1, WS63_PUBLISH_REFERENCE=2, WS63_PUBLISH_CLOCK=3,
       WS63_PUBLISH_LEAD=4, WS63_PUBLISH_BIND=5, WS63_PUBLISH_COMPLETE=6,WS63_PUBLISH_MAP=7 };
typedef struct {
    uint32_t generation, shared_pid, shared_crc24;
    uint32_t crypto_epoch; /* 0 plaintext; private reserved parent transaction */
    uint16_t group_ticks, event_ticks, first_offset_ticks, reservation_ticks;
    uint8_t event_count, role; /* 0 G, 1 T */
    uint8_t map_valid,sed_map[10];
    uint8_t follow_parent;
    uint8_t phy_profile; /* nonzero only for a compiled private PHY row */
    uint16_t parent_acb;
    ws63_native_iob_guard guard;
    void *guard_user;
    ws63_first_map first_map;
} ws63_native_iob_config;

/* Use the centre intersection on both diagnostic WS63 peers, or only the
 * follower for the protected FangGe candidate.
 * The input is the parent's physical SED (76 bits), never its 80-bit RF map.
 * Keep this conversion out of the LLCP witness and first-map identity. */
static inline int ws63_iob_uses_child_centres(const ws63_native_iob_config *c)
{
#if defined(WS63_AUDIO_VENDOR_FT2) && defined(WS63_AUDIO_VENDOR_CHILD_MAP)
    return c->role==1 && c->follow_parent && c->phy_profile==WS63_IOB_PHY_FT2_2M_MCS6;
#elif defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
    return c->role<=1 && c->follow_parent && c->phy_profile==WS63_IOB_PHY_GFSK2M;
#elif defined(WS63_AUDIO_VENDOR_CHILD_MAP) && defined(WS63_AUDIO_VENDOR_GFSK2M)
    return c->role==1 && c->follow_parent && c->phy_profile==WS63_IOB_PHY_GFSK2M;
#else
    (void)c;
    return 0;
#endif
}

static inline audio_result ws63_iob_child_map(const ws63_native_iob_config *c,
                                              const uint8_t parent[10],uint8_t child[10])
{
    if(!ws63_iob_uses_child_centres(c)) {
        for(unsigned i=0;i<10;i++)child[i]=parent[i];
        return AUDIO_OK;
    }
    /* RF 1..77 except 22, even RF centres only. Reject an unusable set
     * before publishing any bytes. A transition never falls back to full. */
    static const uint8_t centres[10]={0xaa,0xaa,0x4a,0x55,0x55,0x55,0x55,0x55,0x55,0x05};
    if(parent[9]&0xf0u)return AUDIO_E_DATA;
    unsigned count=0;
    for(unsigned i=0;i<10 && count<2;i++) {
        unsigned bits=parent[i]&centres[i];
        if(bits) count+=(bits&(bits-1u))?2u:1u;
    }
    if(count<2)return AUDIO_E_DATA;
    for(unsigned i=0;i<10;i++)child[i]=(uint8_t)(parent[i]&centres[i]);
    return AUDIO_OK;
}


typedef struct {
    uint32_t generation, syncword,map_installation; /* local observation identity only */
    int native_status;
    audio_result admission;
    uint16_t handle;
    uint8_t installed, scheduler_called, retained, crypto_consumed;
    ws63_iob_publication_observation publication;
    /* Pre-construction proof, before allocator/native init/key consumption.
     * A successful check is NOT publication; the final strict guard remains. */
    ws63_iob_reference_precheck precheck;
} ws63_native_iob_build;
/* legacy80 is copied; never modified or retained. Result is initialized even
 * on rejection (handle=UINT16_MAX). A nonzero retained means native resources
 * remain possibly referenced: report fault, DO NOT free/reuse or call it stopped.
 * crypto_consumed is irreversible for this transaction even after all resources
 * are released: never retry construction with the same crypto epoch/identity.
 * Native destruction/global deinit retire the private binding before free.
 * Late events remain the responsibility of the Host generation/owner gate. */
audio_result ws63_native_iob_start_configured(const void *legacy80,
    const ws63_native_iob_config *config, ws63_native_iob_build *result);

/* Task retirement fence. Both native environments must be gone before the
 * private crypto tombstone/slot can be reused. May return BUSY after event
 * destruction while the LM still owns its record; does not destroy anything. */
audio_result ws63_native_iob_reap_configured(uint16_t handle,uint32_t generation);

/* Requires this exact owned secure installation; safe for bounded ISR checks. */
audio_result ws63_native_iob_secure(uint16_t handle,uint32_t generation);

/* Actual original-schedule cursor for the future0x25/26 installer. No clock
 * division, RX/PDU-derived ordinal, synthetic first callback or installation
 * success. The pinned scheduler starts callback counter0; every completed
 * START/CANCEL must be consecutive with native step1. Missing/duplicate calls
 * invalidate this cursor without changing the existing native media result.
 * next_group is the next not-yet-processed OLD group, not the last started
 * group's RX time or an application SDU sequence. Native39-bit tx_counter is
 * separately named and MUST NOT be substituted for next_group.
 * Exact construction installation + parent generation and constructing Host
 * task required. BUSY before first completion/during callback, STATE after
 * retirement/stop, STALE on identity mismatch; failures leave out unchanged.
 * The ordinal never resets on update. This cursor alone neither identifies a
 * schedule's origin/revision nor proves live configuration/readback. */
typedef struct {
    uint64_t next_group,tx_counter;
    uint32_t generation,installation,crypto_epoch;
    uint16_t handle,parent_acb,next_event;
    uint8_t role;
} ws63_iob_schedule_position;
audio_result ws63_native_iob_schedule_position(uint16_t handle,uint32_t generation,
    uint32_t installation,ws63_iob_schedule_position *out);
/* Task-only, actual quiet-gap snapshot for update readback. All programmed EEQ
 * receipts must have ended, not merely the last START. RX is the native39-bit
 * SED base70/72/74 (bit7 excluded), TX is the owned extended native counter.
 * These different identities are NOT SDU delivery or RF success. No resets,
 * pool release or event cancellation; BUSY until the exact gap is observed. */
typedef struct {
    ws63_iob_schedule_position position;
    uint64_t rx_base;
    uint16_t group_ticks;
} ws63_iob_update_identity;
audio_result ws63_native_iob_update_identity_read(uint16_t,uint32_t,uint32_t,ws63_iob_update_identity *);

/* EEQ-only OLD reference fence. Successful START is not END. Query requires
 * actual original END/LATE/SKET/CANCEL receipts through the expanded ordinal,
 * matching native active refs and the exact live Host/generation/installation.
 * New event references may remain. Does not drain TX/RX/reassembly/application
 * queues or prove new config application; never use alone as update.retired. */
audio_result ws63_native_iob_events_retired(uint16_t,uint32_t,uint32_t,uint64_t through_group);
/* Value snapshot survives native retirement for diagnosis until slot reuse.
 * It is captured receipt state, not a read from freed Controller storage. */
audio_result ws63_native_iob_events_read(uint16_t,uint32_t,uint32_t,ws63_native_event_fence *);
/* First actual non-normal callback; copied owner-local metadata only. The
 * last programmed/map snapshot belongs to this event ONLY when matched=1.
 * No callback CPU timestamp or air-result proof is supplied. */
typedef struct {
    uint64_t group,next_group,settled_before,reference_age_us;
    uint32_t seen,generation,installation,pending_before,completed_before;
    uint32_t local_tick,remote_tick,map_revision,map_instant,reference_sequence,lease_sequence;
    int32_t native_result;
    uint16_t event,program_event,program_fine,handle;
    uint8_t kind,valid,completed,role,group_valid,active_before,active_after,matched;
    uint8_t map_valid,lease_held,lease_intent,saturated,sed_map[10];
} ws63_iob_event_anomaly;
_Static_assert(sizeof(ws63_iob_event_anomaly)<=128,"Bounded first non-normal event metadata");
audio_result ws63_native_iob_event_anomaly_read(uint16_t,uint32_t,uint32_t,ws63_iob_event_anomaly *);
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
#include "ws63_controller_clock.h"
#ifndef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
#error Event source requires the existing pinned ISR clock capture
#endif
typedef struct {
    ws63_gle_irq_clock clock;
    uint64_t captured_us;
    uint32_t generation,installation,caller_pc,word0,word1,info0,info4;
    audio_result queue_result,clock_result;
    uint16_t handle,event,fine,label;
    uint8_t role,valid,joined,index,capacity;
} ws63_iob_event_source;
_Static_assert(sizeof(ws63_iob_event_source)<=160,"bounded first LATE source metadata");
audio_result ws63_native_iob_event_source_read(uint16_t,uint32_t,uint32_t,ws63_iob_event_source *);
#endif
/* CANCEL is a program receipt, not an END/LATE/SKET completion. Preserve its
 * own first two identities without consuming/replacing the first LATE/SKET.
 * info_word0/env80 are pinned native RAM fields, not a CPU timestamp/reason.
 * original_result and adapter_result deliberately have separate semantics. */
#define WS63_IOB_CANCEL_CAPACITY 2u
typedef struct {
    ws63_iob_event_anomaly event;
    uint32_t info_word0,env80;
    int32_t adapter_result;
} ws63_iob_cancel_record;
typedef struct {
    uint32_t seen,omitted;
    uint8_t used,saturated;
    ws63_iob_cancel_record records[WS63_IOB_CANCEL_CAPACITY];
} ws63_iob_cancel_trace;
_Static_assert(sizeof(ws63_iob_cancel_trace)<=288,"Bounded CANCEL metadata");
audio_result ws63_native_iob_cancel_read(uint16_t,uint32_t,uint32_t,ws63_iob_cancel_trace *);
/* Optional RAM-only enqueue observation. ROM-internal calls do not pass this
 * entry: an absent match is UNKNOWN, never proof of a particular ROM cause.
 * word12/word16 are raw native fields with different clock contracts. */
#define WS63_IOB_CANCEL_SOURCE_CAPACITY 4u
typedef struct {
    uint32_t caller_pc,word12,word16;
    uint16_t event,fine;
    uint8_t byte28,byte29,byte30,byte31;
} ws63_iob_cancel_source_record;
typedef struct {
    uint32_t seen,omitted;
    uint8_t used,saturated;
    ws63_iob_cancel_source_record records[WS63_IOB_CANCEL_SOURCE_CAPACITY];
} ws63_iob_cancel_source_trace;
_Static_assert(sizeof(ws63_iob_cancel_source_trace)<=96,"Bounded RAM CANCEL source metadata");
audio_result ws63_native_iob_cancel_source_read(uint16_t,uint32_t,uint32_t,ws63_iob_cancel_source_trace *);
typedef struct {
    void *environment;
    uint32_t generation,installation;
    uint16_t event;
    uint8_t kind,anomaly_first;
} ws63_iob_event_token;
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(ws63_iob_event_token)==16,"Preserve original WS63 event token size");
#endif
/* Internal native wrappers only. Preserve the original callback exactly once;
 * no app callbacks/allocation/printing, no successful fallback on missing data. */
ws63_iob_event_token ws63_native_iob_event_enter(void *,const void *,unsigned);
void ws63_native_iob_event_leave(const ws63_iob_event_token *,int native_result);

/* PRIVATE cooperative ownership of the child's SINGLE scheduler pending slot.
 * Token is unrelated to LLCP procedure, SDU or the16-bit scheduler counter.
 * Same constructing Host, parent generation and actual installation required.
 * reserve rejects initial acquisition/tracking/native pending and stale cursor;
 * it suppresses new T corrections but keeps valid-RX supervision running.
 * Inputs/outputs must not overlap. No Controller resources are acquired until
 * publish, no capability or full ISO admission follows from this lease. */
typedef struct { uint32_t generation,installation,sequence;uint16_t handle; } ws63_iob_schedule_lease;
audio_result ws63_native_iob_schedule_reserve(uint16_t,uint32_t,uint32_t,uint64_t deadline_us,
    ws63_iob_schedule_lease *,ws63_native_schedule_view *);
/* EMPTY-update cooperative intent: claims the same sole pending-slot owner
 * before waiting for an EEQ gap. Only an already acquired periodic child is
 * eligible; a known existing T correction may finish, never be overwritten.
 * Strict refresh/publication gates still wait for its actual consumption.
 * No callback/current-counter reset or Controller publication occurs here. */
audio_result ws63_native_iob_schedule_claim(uint16_t,uint32_t,uint32_t,uint64_t deadline_us,
    ws63_iob_schedule_lease *,ws63_native_schedule_view *);
/* Actual original normal END identity receipt. This is a past stable counter
 * floor, NOT proof the Controller is quiet at Host read time, TX retirement,
 * or permission to release any new EEQ reference. Bound to this exact lease.
 * minimum_next_group allows target-END proof on the after side. Both outputs
 * remain unchanged on error; the strict live identity API above is unchanged. */
typedef struct {
    uint64_t next_group,captured_us;
    uint32_t generation,installation,sequence;
    uint16_t event;
    uint8_t normal;
} ws63_iob_identity_receipt;
audio_result ws63_native_iob_update_checkpoint(const ws63_iob_schedule_lease *,uint64_t minimum_next_group,
    ws63_iob_update_identity *,ws63_iob_identity_receipt *);
/* Refresh the primary snapshot through the held generation/installation and
 * live-env fence, rather than dereferencing a possibly retired borrowed env.
 * Readback only; after publication pending0 still does not prove application.
 * Does not extend the deadline or permit a second publication. */
audio_result ws63_native_iob_schedule_refresh(const ws63_iob_schedule_lease *,ws63_native_schedule_view *);
/* Read the exact original start argument only under the current owned lease.
 * Capture is not a safe effective-event/full-update authorization. */
audio_result ws63_native_iob_schedule_template_read(const ws63_iob_schedule_lease *,ws63_native_schedule_template *);
/* Only a held lease may invoke the real future primitive. Mandatory caller
 * guard still checks full accepted transaction/map/parent/security/radio time.
 * request.deadline equals the original lease deadline; it cannot be extended.
 * retained initialized0 by caller, becomes1 if THIS lease may have published,
 * even on error/duplicate attempt. No actual-media-applied result is supplied. */
audio_result ws63_native_iob_schedule_publish(const ws63_iob_schedule_lease *,
    const ws63_native_schedule_view *,const ws63_native_schedule_request *,
    ws63_native_schedule_guard,void *,uint8_t *retained);
/* Unpublished holds release without changing Controller state. Published
 * holds require a witnessed original end with active byte7 clear,
 * actual successful native destruction/deinit AND event/LM absence: pending0,
 * destruction alone or elapsed time never grants release. A later
 * period-only installer below additionally allows live release after its
 * actual target START/readback and old EEQ fence. This retires the scheduler
 * publication only, NOT TX/RX/public owners or a whole0x25/26 update. */
audio_result ws63_native_iob_schedule_release(const ws63_iob_schedule_lease *);
typedef struct {
    uint64_t deadline_us;
    uint32_t generation,installation,sequence;
    uint16_t handle;
    uint8_t held,published,publishing,native_end_seen,native_destroyed,event_present,lm_present;
} ws63_iob_schedule_status;
/* Bounded Host snapshot while this exact lease is held; no print or outcome
 * promotion. raw presence may refer to a reused handle and stays conservative.
 * Failure leaves output unchanged. It is not a full ISO retirement report. */
audio_result ws63_native_iob_schedule_status(const ws63_iob_schedule_lease *,ws63_iob_schedule_status *);
/* PRIVATE period-only native installation step for the future full0x25/26
 * backend. SAME PHY/geometry/quotas/PID/CRC/crypto, no init_sed/init_link/reset.
 * request.event is low16(last_old_group+1), and tick/fine is the exact native
 * local START identity already projected/admitted by the owning transaction.
 * Mandatory internal guard runs under IRQ exclusion both at publication(0)
 * and target programming(1): bounded owner/peer/security/map/resource checks,
 * NO application callbacks, allocation or waits. Its user must remain owned
 * until lease release/real native retirement. This primitive does not acquire
 * TX/RX/reassembly/public fences, derive peer time or authorize an ISO update.
 * The full backend MUST hold those fences and accepted transaction identity.
 * retained remains1 after any possible publication, including failure.
 * Not registered to audio_iob_update_ops; no PCM/AUTO capability is implied. */
typedef audio_result (*ws63_iob_period_guard)(void *,unsigned phase);
/* Diagnostic checkpoint, not a vendor status/air result. Scalar writes only
 * in the isolated empty-update build (and its explicit native model). */
typedef enum {
    WS63_PERIOD_UNOBSERVED, WS63_PERIOD_IDENTITY, WS63_PERIOD_OLD_EEQ,
    WS63_PERIOD_CLOCK, WS63_PERIOD_GUARD, WS63_PERIOD_POST_GUARD,
    WS63_PERIOD_CRYPTO, WS63_PERIOD_POST_EEQ, WS63_PERIOD_SCHEDULE_READ,
    WS63_PERIOD_LAYOUT, WS63_PERIOD_WRITE, WS63_PERIOD_FIELDS,
    WS63_PERIOD_NATIVE_RETURN, WS63_PERIOD_NATIVE_FIELDS, WS63_PERIOD_MAP,
    WS63_PERIOD_VERIFIED
} ws63_iob_period_checkpoint;
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
#if defined(WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK) && !defined(WS63_AUDIO_NATIVE_EVENT_SOURCE)
#error Period IRQ clock copies require existing native event-source clock custody
#endif
/* First effective event only, in the existing transaction-owned status.
 * Entry, install return, native entry/return and wrapper return. Task/IRQ wall
 * samples, NOT an EEQ commit timestamp, RF point or WCET bound. */
typedef struct {
    uint64_t stamp[5];
    int32_t native_result,wrapper_result;
    uint8_t mask,invalid,in_interrupt;
    /* Version2 observer: original ROM push returned, not exact HW commit/RF.
     * One extra TCXO only on this same first effective event. */
    uint64_t push_return_us;
    uint32_t node,configuration,word12,word16,word20,offset,control;
    uint16_t push_event,push_fine,word28,sed_index,sed_offset,entry[3];
    uint8_t push_seen,push_done,push_invalid,push_irq,index_before,index_after,capacity,urgent,push_overflow;
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    /* Existing native ISR read copied at install mark0 and post-push mark.
     * No new radio/TCXO read. Not necessarily this callback's IRQ entry. */
    ws63_gle_irq_clock irq_clock[2];
    audio_result irq_result[2];
    uint8_t irq_seen;
#endif
} ws63_iob_period_cost;
#endif
typedef struct {
    uint64_t last_old_group,packet_before,packet_after,programmed_us;
    uint32_t generation,installation,sequence,old_period,new_period,local_tick;
    uint32_t map_revision,map_effective;
    uint8_t sed_map[10],map_verified;
    audio_result fault;
    uint16_t handle,event,fine;
    uint8_t published,writing,configured,verified;
    uint8_t checkpoint; /* 0 when this build has no diagnostic writer */
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
    ws63_iob_period_cost cost;
#endif
} ws63_iob_period_status;
typedef struct {
    ws63_schedule_attempt scheduler;
    ws63_native_schedule_request request;
    uint64_t completed_groups,last_old_group;
    audio_result result;
    uint8_t observed,stage,retained;
} ws63_period_attempt;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
/* Same original checks/result; fixed owned values only. No retry policy. */
audio_result ws63_native_iob_period_arm_observe(const ws63_iob_schedule_lease *,
    const ws63_native_schedule_view *,const ws63_native_schedule_request *,uint64_t,
    ws63_iob_period_guard,void *,uint8_t *,ws63_period_attempt *);
#endif
audio_result ws63_native_iob_period_arm(const ws63_iob_schedule_lease *,
    const ws63_native_schedule_view *,const ws63_native_schedule_request *,uint64_t last_old_group,
    ws63_iob_period_guard,void *,uint8_t *retained);
/* Actual target START + unchanged native task/config + native period/packet
 * readback, not pending0/elapsed time/air success. verified means that original
 * programmer completed, NOT that an SDU or RF event succeeded. Faults remain
 * inspectable; failed identity/context/argument reads leave out unchanged. */
audio_result ws63_native_iob_period_read(const ws63_iob_schedule_lease *,ws63_iob_period_status *);
/* Called before the original native acquisition producer. BUSY means defer
 * that producer while a T lease is held, no app callback or descriptor free. */
audio_result ws63_native_iob_schedule_acquire_gate(void *env);

#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
/* Only the protected follower diagnostic. Compare already sampled words
 * at the two native START boundaries. Do not retain data, labels or keys. */
typedef struct {
    uint32_t installation,before,after,first,last,last_check;
    uint32_t differences,bad_group,bad_value;
    uint8_t bad_field,bad_side,invalid,first91,last91;
} ws63_iob_slot_trace;
#endif

/* Bounded task readback, no secret material. For GFSK2M sync[0:2] is the
 * shared GFSK word low/high; for PSK4M and FT2/2M sync[] is TX low/high then RX low/high.
 * Counters/last registers survive
 * retirement until slot reuse; generation is checked. Checked before/after
 * native START, never an application callback or proof of peer delivery. */
typedef struct {
    uint32_t generation,checks,mismatches;
    uint16_t handle,sed92,sed126,sed154,sed168,sync[4];
    uint8_t profile,format_tx,format_rx,bandwidth_tx,bandwidth_rx;
#if defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_VENDOR_CRC_TEST) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
    uint32_t vendor_crc;
    /* Existing SED samples and the native event-call pair are separate.
     * No data in this diagnostic participates in admission or key selection. */
    uint32_t crc_pre,crc_post,crc_checks,crc_diff;
    uint16_t crc_pre_event,crc_post_event;
    uint8_t crc_valid,crc_saturated;
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_PCM_GFSK2M_DIAG) || defined(WS63_AUDIO_VENDOR_SLOT_TRACE)
    /* Raw last existing PHY-check boundary, retained after retirement. No
     * extra timer/read transaction and no timing-policy admission from this.
     * sed156 is raw: compare low9 only. sed91 is the raw event-count byte. */
    uint32_t env_group,env104,env108;
    uint16_t env_event,env_first,env_events,sed100,sed156,sed98,sed62;
    uint8_t role,sed91,timing_valid;
#endif
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
    ws63_iob_slot_trace slot;
#endif
} ws63_iob_phy_observation;
audio_result ws63_native_iob_phy_read(uint16_t,uint32_t,ws63_iob_phy_observation *);

/* Overlay hooks. Unowned legacy construction/update retains original behavior. */
void evt_task_gle_iob_init_sed(void *env);
void evt_task_gle_iob_end_process(void *env);
int evt_task_gle_iob_evt_cbk(void *,const void *);
int evt_task_gle_iob_late_cbk(void *,const void *);
int evt_task_gle_iob_sket_cbk(void *,const void *);
void evt_task_gle_iob_init_link_param(void *env);
void evt_task_gle_iob_update_sed(void *env);
int evt_task_gle_iob_create_es_task(void *env, const void *parameters);
int evt_task_gle_iob_destory(uint16_t handle); /* vendor spelling */
void evt_task_gle_iob_env_deinit(void);
int evt_task_gle_iob_start_cbk(void *task,const void *event_info);
int evt_task_gle_iob_cancel_cbk(void *task,const void *event_info);
void evt_task_gle_iob_judge_flush(void *env);
/* First valid native RX has scheduled a future anchor. Keep window changes
 * at that same instant and center the native80us window; owned T only. */
audio_result ws63_native_iob_sync_acquired(void *env);
typedef struct {
    uint32_t generation,losses,recovered;
    uint8_t active,lost,expired;
} ws63_iob_sync_status;
/* Small task snapshot; no pointers, callbacks, resets or RX ownership change. */
audio_result ws63_native_iob_sync_status(uint16_t handle,uint32_t generation,ws63_iob_sync_status *out);
typedef struct {
    uint32_t ordinal;
    uint32_t local_tick,clock_offset;
    uint16_t fine,event,data_id,rx_window;
    uint32_t remote_tick,revision,instant,reference_sequence,span_us;
    uint64_t reference_age_us;
    uint16_t remote_fine;
    uint8_t sed_map[10],live_map[10],map_before_native,map_after_native,lm_after_native;
    int native_result;
} ws63_iob_event_observation;
typedef struct {
    uint32_t generation,events,switches,revision,instant,reference_sequence,remote_begin;
    uint64_t reference_age_us;
    uint8_t sed_map[10];
    uint16_t normalized_event;
    audio_result fault;
    uint32_t clock_adjustments,acquisition_adjustments;
    uint8_t startup_count,normalization_seen;
    uint16_t normalized_fine;
    uint32_t normalized_tick;
    ws63_iob_event_observation startup[8];
} ws63_iob_map_status;
/* Task observation only; retained after retirement until this slot is reused.
 * Event-map installation counts are NOT valid RX or application delivery. */
audio_result ws63_native_iob_map_status(uint16_t handle,uint32_t generation,ws63_iob_map_status *out);
/* Observation only. Existing first8 records, the last event, and at most8
 * changes in selected revision/instant/map. Later unchanged events are an
 * intentional sampling tail, not an overflow; lost change rows ARE overflow.
 * These copies do not change map admission, scheduling or native results.
 * Task getter returns one row, retained until this exact slot is reused. */
enum { WS63_IOB_MAP_CURRENT,WS63_IOB_MAP_STARTUP,WS63_IOB_MAP_CHANGE,WS63_IOB_MAP_BEFORE_CHANGE,
       WS63_IOB_MAP_CHANGE_CAPACITY=8 };
typedef struct {
    uint32_t generation,installation,changes,overflow,invalid,saturated;
    uint8_t used;
} ws63_iob_map_trace;
audio_result ws63_native_iob_map_trace_read(uint16_t handle,uint32_t generation,
    unsigned kind,unsigned index,ws63_iob_map_trace *,ws63_iob_event_observation *);
/* One named first-event witness per actual installation, separate from the
 * four-entry working timeline. Fixed metadata only; does not expand media
 * queues or authorize a map. Captured once BEFORE the first native program,
 * retained through retirement until slot reuse. result preserves capture
 * failure without changing protocol results. Task getter only; no output on
 * absent capture, wrong generation, context or invalid arguments. */
typedef struct {
    ws63_native_map_snapshot snapshot;
    audio_map_transition transition;
    audio_result result;
    uint8_t captured;
} ws63_iob_first_parent;
audio_result ws63_native_iob_first_parent_read(uint16_t,uint32_t,ws63_iob_map_trace *,ws63_iob_first_parent *);
/* MEDIA/BODY observation: one witness for each kept CHANGE row, captured at
 * that actual selection, before the working parent history can age it out.
 * Uses the existing8-change capacity/overflow. Installation is mandatory;
 * task getter leaves outputs unchanged on error, including absent/evicted
 * rows, wrong owner or IRQ context. No admission or resource authority. */
audio_result ws63_native_iob_selected_parent_read(uint16_t,uint32_t,uint32_t,unsigned,
    ws63_iob_map_trace *,ws63_iob_first_parent *);
/* Bounded phase evidence only. Never changes scheduling or trusts an errored
 * RX timestamp. First4 descriptors then every32nd, at most16 records per owner.
 * Task reads one row at a time; no large shared-Host stack snapshot.
 * Retained after retirement/deinit for reporting; slot reuse clears the data
 * and rejects the previous generation, just like the existing map report. */
/* First rejected owned pre-native START only; zero stage means no captured
 * failure, not proof that other native/Host paths succeeded. Expected coarse
 * is meaningful only for TRACK_APPLY and COARSE_PHASE; track_fine for the former.
 * Values describe scheduled events, not trusted RX or calibrated wall time. */
enum {
    WS63_START_EVENT_MAP=1, WS63_START_OWNER=2, WS63_START_SYNC=3,
    WS63_START_TRACK_APPLY=4, WS63_START_EVENT_STEP=5, WS63_START_COARSE_PHASE=6,
    WS63_START_MAP_INSTALL=7, WS63_START_COUNTER=8, WS63_START_INPUT=9, WS63_START_SECURITY=10,
    WS63_START_FIRST_MAP=11,WS63_START_POST_MAP=12,WS63_START_PERIOD=13
};
typedef struct {
    uint32_t stage;
    int32_t error;
    uint32_t local,expected,previous_local,track_tick;
    uint16_t event,fine,previous_event,previous_fine,track_event,track_fine;
    uint8_t role,have_schedule,step,info_valid;
    /* Selection at a rejected FIRST_MAP fence, NOT an installed/live SED map.
     * Copied once under the existing IRQ lock; no fresh lookup or clock read. */
    uint8_t first_map_observed_valid;
    ws63_event_map first_map_observed;
    ws63_event_map_reject map_reject;
} ws63_iob_start_fault;
/* First acquisition failure only, not START/map selection or an RX delivery.
 * Raw native env fields copied before teardown; no clock/protocol changes. */
enum { WS63_ACQUIRE_NO_SED=1,WS63_ACQUIRE_NO_SCHEDULE=2,WS63_ACQUIRE_FINE=4,
    WS63_ACQUIRE_PENDING=8,WS63_ACQUIRE_INSTANT=16,WS63_ACQUIRE_NATIVE_UPDATE=32 };
typedef struct {
    uint32_t generation,installation,reason,coarse;
    int32_t result;
    uint16_t fine,instant,scheduled_event,completed_event,window;
    uint8_t step,have_schedule,pending,sed_valid;
} ws63_iob_acquire_fault;
typedef struct {
    uint32_t generation,group_ticks,event_step,descriptors,errors,bit0,missing_done,samples,saturated;
    uint32_t counter_starts,counter_cancels,counter_wraps,counter_high,counter_low;
    int32_t counter_fault;
    uint32_t first_error_ordinal,last_error_ordinal,error_samples;
    uint16_t first_error_event,last_error_event;
    uint32_t track_seen,track_requested,track_applied,track_cancelled,track_busy,track_invalid,track_pending;
    int32_t track_fault,track_last_error_us,track_max_error_us;
    uint32_t sync_closed,sync_missing,sync_losses,sync_recovered,sync_invalid;
    uint8_t sync_lost,sync_expired;
    ws63_iob_start_fault start_fault;
    ws63_iob_acquire_fault acquire_fault;
} ws63_iob_rx_phase_stats;
typedef struct {
    uint32_t ordinal,local_tick,remote_tick,reference_sequence,reference_age_us,rx_coarse;
    uint16_t event,scheduled_event,status,fine,remote_fine,window,rx_fine_raw;
} ws63_iob_rx_phase;
#ifdef WS63_AUDIO_QUERY_MEDIA
/* A timestamp on an errored descriptor may be stale. This bounded sample
 * never updates clocks, sync, authentication or delivery. */
enum { WS63_RX_STAMP_CAPACITY=24 };
#ifdef WS63_AUDIO_VENDOR_RX_BASE
/* Consecutive readbacks of the RX base at the descriptor boundary. This is
 * neither a committed update checkpoint nor a sequence number for delivery. */
typedef struct { uint16_t words[2][3]; } ws63_rx_base_pair;
#endif
typedef struct {
    uint32_t descriptors,clean,sync,other,missing,sampled,overflow;
#ifdef WS63_AUDIO_VENDOR_RX_BASE
    ws63_rx_base_pair base; /* returned only with the selected stamp */
#endif
} ws63_rx_stamp_stats;
audio_result ws63_native_iob_rx_stamp_read(uint16_t handle,uint32_t generation,
    ws63_rx_stamp_stats *stats,unsigned index,ws63_iob_rx_phase *row);
#endif
enum { WS63_IOB_RX_ERROR_SAMPLES=4 };
/* PCM-session-only scalar evidence, retained until this slot's next installation.
 * index is a signature bin; a NULL bin requests the header only. Never changes
 * descriptor acceptance, releases or timestamp trust. No ISR getter. */
audio_result ws63_native_iob_rx_status_read(uint16_t handle,uint32_t generation,
    ws63_rx_status_summary *,unsigned index,ws63_rx_status_bin *);
/* First four errored descriptors, independent of periodic sampling; raw RX
 * timestamps remain untrusted. Same owner/generation/retirement contract. */
audio_result ws63_native_iob_rx_error_read(uint16_t handle,uint32_t generation,
    ws63_iob_rx_phase_stats *stats,unsigned index,ws63_iob_rx_phase *row);
audio_result ws63_native_iob_sync_track(void *env,uint16_t event,uint32_t coarse,uint16_t fine_raw);
void ws63_native_iob_rx_phase_record(void *env,uint16_t event,uint16_t status,
    uint32_t rx_coarse,uint16_t rx_fine_raw);
audio_result ws63_native_iob_rx_phase_read(uint16_t handle,uint32_t generation,
    ws63_iob_rx_phase_stats *stats,unsigned index,ws63_iob_rx_phase *row);
#endif
