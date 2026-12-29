#ifndef AUDIO_WS63_PROFILE_H
#define AUDIO_WS63_PROFILE_H
#include "audio_service_config.h"
#include "audio_iob_wire.h"
#include "audio_iob_plan.h"
#include "audio_receive_cache_profile.h"
#include "audio_iob_service.h"
/* Output contract only. V3 is the restart journal; V4 is the single-session
 * periodic BODY journal. Both bind the original copied RELEASE occurrence,
 * never its deferred UART rendering. Historical V2 keeps its line-order gate. */
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
#define AUDIO_WS63_RETIRED_REPORT_VERSION 4u
#elif defined(WS63_AUDIO_PCM_BASELINE_JOURNAL)
#define AUDIO_WS63_RETIRED_REPORT_VERSION 3u
#else
#define AUDIO_WS63_RETIRED_REPORT_VERSION 2u
#endif
/* Small fault metadata only; the full retained report still requires normal
 * DONE. Cold-control has a separate journal/retirement policy. */
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
#define AUDIO_WS63_FAULT_SOURCE_VERSION 0u
#else
#define AUDIO_WS63_FAULT_SOURCE_VERSION 1u
#endif
#if defined(WS63_AUDIO_PCM_SOURCE_BUDGET) && !defined(WS63_AUDIO_PCM_SERVICE_TIMING)
#error "Source budget placement requires the isolated conditional service timing path"
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_SLACK
#if !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !defined(WS63_AUDIO_PCM_BODY_PSK4M) || !defined(WS63_AUDIO_PCM_SOURCE_BUDGET)
#error "Source slack objective is an isolated periodic PSK4M budget candidate"
#endif
#define AUDIO_WS63_SOURCE_PHASE_OBJECTIVE AUDIO_SOURCE_PHASE_MAX_SLACK
#else
#define AUDIO_WS63_SOURCE_PHASE_OBJECTIVE AUDIO_SOURCE_PHASE_LATEST
#endif
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
#if !defined(WS63_AUDIO_PCM_BODY_TRANSPORT) || !defined(WS63_AUDIO_PCM_SERVICE_TIMING) || !defined(WS63_AUDIO_PCM_SOURCE_BUDGET) || !defined(WS63_AUDIO_PCM_RECEIVE_BUDGET) || defined(WS63_AUDIO_PCM_1440_SESSION) || (defined(WS63_AUDIO_PCM_PSK4M) && !defined(WS63_AUDIO_PCM_BODY_PSK4M)) || (defined(WS63_AUDIO_IOB_MEDIA_UPDATE) && !defined(WS63_AUDIO_PCM_BODY_MEDIA_UPDATE)) || defined(WS63_AUDIO_PCM_20MS_EXPERIMENT) || defined(WS63_AUDIO_PCM_PERIOD_SWITCH)
#error "Periodic BODY candidate requires isolated320B timed source/receive owners"
#endif
#elif defined(WS63_AUDIO_PCM_SERVICE_TIMING) && (!defined(WS63_AUDIO_PCM_1440_SESSION) || !defined(WS63_AUDIO_PCM_PSK4M) || !defined(WS63_AUDIO_PCM_SECURE))
#error "Conditional service timing is an isolated secure1440B PSK4M policy"
#endif
#if defined(WS63_AUDIO_PCM_BODY_PSK4M) && (!defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !defined(WS63_AUDIO_PCM_PSK4M) || !defined(WS63_AUDIO_PCM_SECURE))
#error "Periodic PSK4M BODY requires explicit periodic/PSK4M/secure owners"
#endif
#if defined(WS63_AUDIO_PCM_BODY_PSK4M) && (!defined(WS63_AUDIO_PCM_BODY_HOST_US) || WS63_AUDIO_PCM_BODY_HOST_US!=2000 || defined(WS63_AUDIO_PCM_INPUT_SINGLE_LOCK) || defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_USE) || defined(WS63_AUDIO_PCM_TX_BLOCK_START))
#error "Periodic PSK4M BODY keeps original input/clock/storage with declared Host2000"
#endif
#if defined(WS63_AUDIO_PCM_BODY_MEDIA_UPDATE) && (!defined(WS63_AUDIO_PCM_BODY_PERIODIC) || !defined(WS63_AUDIO_IOB_MEDIA_UPDATE))
#error "BODY phase update requires both existing periodic BODY and MEDIA owners"
#endif
/* Declared v1 engineering inputs for the isolated periodic BODY candidate.
 * These are neither A/R presets nor measured WCET/clock calibration. Source
 * phase is job DUE. work covers due->Host-return including wake/preemption;
 * ready spans minimum_phase through preferred_phase+work. work is an upper
 * bound, never an assumed exact duration; ready jitter is an interval radius.
 * Standard STOP/RELEASE, wire fields, PHY and media capabilities are unchanged. */
/* Explicit model-input selection, not a chip capability or verified WCET.
 * A/R still comes from the common service solver and normal OPEN wire. */
#if defined(WS63_AUDIO_PCM_BODY_PERIODIC) && !defined(WS63_AUDIO_PCM_LATE_COMPLETE)
#define AUDIO_WS63_STRICT_PERIODIC 1
#else
#define AUDIO_WS63_STRICT_PERIODIC 0
#endif
#ifdef WS63_AUDIO_PCM_BODY_HOST_US
#if !defined(WS63_AUDIO_PCM_BODY_PERIODIC) || WS63_AUDIO_PCM_BODY_HOST_US<1000 || WS63_AUDIO_PCM_BODY_HOST_US>4000 || (WS63_AUDIO_PCM_BODY_HOST_US%125)!=0
#error Periodic BODY Host completion budget requires1000..4000us in125us steps
#endif
#define AUDIO_WS63_BODY_HOST_INPUT WS63_AUDIO_PCM_BODY_HOST_US
#define AUDIO_WS63_BODY_TIMING_REVISION 2
#else
#define AUDIO_WS63_BODY_HOST_INPUT 1000
#define AUDIO_WS63_BODY_TIMING_REVISION 1
#endif
enum { AUDIO_WS63_PERIODIC_POLICY_VERSION=AUDIO_WS63_BODY_TIMING_REVISION, AUDIO_WS63_PERIODIC_QUANTUM_US=125,
    AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US=250, AUDIO_WS63_PERIODIC_SOURCE_PHASE_US=2000, AUDIO_WS63_PERIODIC_SOURCE_WORK_US=3000,
    AUDIO_WS63_PERIODIC_HANDOFF_US=500,
    AUDIO_WS63_PERIODIC_HOST_US=AUDIO_WS63_BODY_HOST_INPUT, AUDIO_WS63_PERIODIC_CLOCK_US=250,
    AUDIO_WS63_PERIODIC_SETUP_US=1000,
    /* Dispatch tests now < target + window. The distinct callback response
     * assumption does not establish that the dispatch test will pass. */
    AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US=2000, AUDIO_WS63_PERIODIC_RESPONSE_US=2000,
    AUDIO_WS63_PERIODIC_CONSUME_US=1000, AUDIO_WS63_PERIODIC_DEADLINE_US=100000,
    AUDIO_WS63_PERIODIC_READY_PHASE_US=(AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US+AUDIO_WS63_PERIODIC_SOURCE_PHASE_US+AUDIO_WS63_PERIODIC_SOURCE_WORK_US)/2,
    AUDIO_WS63_PERIODIC_READY_JITTER_US=(AUDIO_WS63_PERIODIC_SOURCE_PHASE_US+AUDIO_WS63_PERIODIC_SOURCE_WORK_US-AUDIO_WS63_PERIODIC_SOURCE_MIN_PHASE_US+1)/2 };

#ifdef WS63_AUDIO_PCM_TX_RESERVE
/* Rank conditional task-local hints by latest service start. Subtracting
 * the same sample of now would not change this order. A released job
 * remains subject to all real-time and ownership gates. Zero means absent
 * on input only. Saturate instead of giving a very early target low urgency. */
static inline uint64_t audio_ws63_latest_start(uint64_t due,uint32_t work)
{
    if(!due)return UINT64_MAX;
    return due>work?due-work:0;
}
static inline uint64_t audio_ws63_dispatch_start(uint64_t target)
{
    _Static_assert(AUDIO_WS63_PERIODIC_DISPATCH_WINDOW_US==AUDIO_WS63_PERIODIC_RESPONSE_US,
        "recalculate release + dispatch window - response budget");
    return target?target:UINT64_MAX;
}

/* An advisory job rank, in one local task-clock domain. No ready bit,
 * deadline or publication is synthesized from a projected start. */
typedef struct {
    uint64_t admission,dispatch,consume;
} audio_ws63_receive_order;

static inline audio_ws63_receive_order audio_ws63_receive_starts(
    uint64_t target,uint64_t held,uint64_t playout)
{
    /* Admission is strict; the final microsecond at r1 is already too
     * late. A projected interval includes sample spread, clock margin is
     * the configured allowance, not a physical error measurement. */
    return (audio_ws63_receive_order){
        audio_ws63_latest_start(target,AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US+1),
        audio_ws63_dispatch_start(held),
        audio_ws63_latest_start(playout,AUDIO_WS63_PERIODIC_CONSUME_US)
    };
}

static inline uint64_t audio_ws63_tx_start(uint64_t through)
{
    return audio_ws63_latest_start(through,AUDIO_WS63_PERIODIC_SOURCE_WORK_US+
        AUDIO_WS63_PERIODIC_CLOCK_US);
}
#endif

/* Versioned adapter policy, NOT the complete standard/chip capability.
 * See docs/ws63_audio/fixed-radio-profile-audit.txt for source evidence.
 * Changing this profile requires airtime, native ABI and two-board validation;
 * changing only these constants must never enable a new advertised mode. */
#ifndef WS63_AUDIO_PCM_1440_EVENT_MARGIN
#define WS63_AUDIO_PCM_1440_EVENT_MARGIN 0
#endif
#ifndef WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS
#define WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS 0
#endif
#if WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS<0 || WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS>3
#error "First-direction sweep supports1/2/3 extra125us ticks, or disabled0"
#endif
#if WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS && (defined(WS63_AUDIO_PCM_1440_WIDE_EVENT) || WS63_AUDIO_PCM_1440_EVENT_MARGIN || !defined(WS63_AUDIO_PCM_1440_SESSION))
#error "First-direction sweep requires isolated1440B and excludes legacy margins"
#endif
#if WS63_AUDIO_PCM_1440_EVENT_MARGIN<0 || WS63_AUDIO_PCM_1440_EVENT_MARGIN>2
#error "Select diagnostic margin0/first1/second2"
#endif
#if defined(WS63_AUDIO_PCM_1440_WIDE_EVENT) && WS63_AUDIO_PCM_1440_EVENT_MARGIN
#error "Select legacy both margins or one directional margin"
#endif
#if (defined(WS63_AUDIO_PCM_1440_WIDE_EVENT) || WS63_AUDIO_PCM_1440_EVENT_MARGIN) && !defined(WS63_AUDIO_PCM_1440_SESSION)
#error "Event margins are isolated1440B diagnostics only"
#endif
#if defined(WS63_AUDIO_PCM_PERIOD_SWITCH) && defined(WS63_AUDIO_PCM_20MS_EXPERIMENT)
#error "Select period switching or fixed20ms experiment"
#endif
#if defined(WS63_AUDIO_PCM_SECURE) && (defined(WS63_AUDIO_PCM_PERIOD_SWITCH) || defined(WS63_AUDIO_PCM_20MS_EXPERIMENT))
#error "Secure PCM candidate only supports the baseline10ms format"
#endif
#ifdef WS63_AUDIO_PCM_PSK4M
#if defined(WS63_AUDIO_PCM_PERIOD_SWITCH) || defined(WS63_AUDIO_PCM_20MS_EXPERIMENT)
#error "PSK4M experiment only admits the10ms comparison PCM"
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
#if WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS
#define AUDIO_PROFILE_STR1(v) #v
#define AUDIO_PROFILE_STR(v) AUDIO_PROFILE_STR1(v)
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v10-first" AUDIO_PROFILE_STR(WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS) "-margin-diagnostic"
#elif defined(WS63_AUDIO_PCM_1440_WIDE_EVENT)
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v7-wide-event-diagnostic"
#elif WS63_AUDIO_PCM_1440_EVENT_MARGIN==1
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v8-first-margin-diagnostic"
#elif WS63_AUDIO_PCM_1440_EVENT_MARGIN==2
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v9-second-margin-diagnostic"
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v6-1440-experimental"
#endif
/* Controlled processing/turnaround margins, NOT airtime corrections or AUTO
 * rows. Retained first/second aliases are4ticks; sweep probes1..3 first ticks. */
enum { AUDIO_WS63_PCM_CAPACITY=1440 };
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v5-experimental"
enum { AUDIO_WS63_PCM_CAPACITY=320 };
#endif
enum { AUDIO_WS63_PCM_DEFAULT_PERIOD_US=10000,
#ifdef WS63_AUDIO_PCM_SECURE
       AUDIO_WS63_MIC_BYTES=4
#else
       AUDIO_WS63_MIC_BYTES=0
#endif
       };
#elif defined(WS63_AUDIO_PCM_SECURE)
#ifdef WS63_AUDIO_VENDOR_FT2
#if WS63_AUDIO_VENDOR_FT2_PILOT==0
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-ft2-2m-mcs6-p0-v1-secure-experimental"
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-ft2-2m-mcs6-p2-v1-secure-experimental"
#endif
#elif defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk2m-v1-secure-diagnostic"
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-v4-secure-experimental"
#endif
enum { AUDIO_WS63_PCM_CAPACITY=320, AUDIO_WS63_PCM_DEFAULT_PERIOD_US=10000,
       AUDIO_WS63_MIC_BYTES=4 };
#else
enum { AUDIO_WS63_MIC_BYTES=0 };
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-v3-switch-experimental"
enum { AUDIO_WS63_PCM_CAPACITY=640, AUDIO_WS63_PCM_DEFAULT_PERIOD_US=10000 };
#elif defined(WS63_AUDIO_PCM_20MS_EXPERIMENT)
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-v2-experimental"
enum { AUDIO_WS63_PCM_CAPACITY=640, AUDIO_WS63_PCM_DEFAULT_PERIOD_US=20000 };
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-v1"
enum { AUDIO_WS63_PCM_CAPACITY=320, AUDIO_WS63_PCM_DEFAULT_PERIOD_US=10000 };
#endif
#endif
/* Fixed policy of ws63_native_iob_translate_owned before the MIC. In
 * COMPLETE_PDU mode this limits the negotiated PDU ceiling, not just the
 * DATA or the shorter packet being budgeted. Independent of actual EM size. */
enum { AUDIO_WS63_NATIVE_BUFFER_BEFORE_MIC=AUDIO_MAX_SDU };
/* Direction offsets/event interval are derived from complete airtime plus
 * explicit diagnostic policy in audio_ws63_profile.c, never duplicated slot
 * constants here. Selected radio row, shared by proposal and native translation. High-rate
 * is an explicit isolated candidate, not a deployed or AUTO capability. */
#if !defined(WS63_AUDIO_VENDOR_FT2) && (defined(WS63_AUDIO_VENDOR_FT2_PILOT) || defined(WS63_AUDIO_VENDOR_FT2_GAP_US))
#error "stock FT2 options require an explicit FT2 profile"
#endif
#ifdef WS63_AUDIO_VENDOR_FT2
/* All consumers must agree on the same stock T row. The LLCP owner alone
 * checks QUERY_NATIVE_OPEN, QUERY_VENDOR_CONTEXT and the raw stock pair. */
#if WS63_AUDIO_VENDOR_FT2!=1 || !defined(WS63_AUDIO_VENDOR_FT2_PILOT) || \
    (WS63_AUDIO_VENDOR_FT2_PILOT!=0 && WS63_AUDIO_VENDOR_FT2_PILOT!=2) || \
    WS63_AUDIO_PCM_SECURE!=1 || WS63_AUDIO_PARENT_AUTH!=1 || WS63_AUDIO_VENDOR_INSTALL!=1 || \
    WS63_AUDIO_VENDOR_CHILD_MAP!=1 || WS63_AUDIO_VENDOR_B2_MAP!=1 || defined(WS63_AUDIO_VENDOR_GFSK2M) || \
    defined(WS63_AUDIO_PCM_GFSK2M_DIAG) || defined(WS63_AUDIO_PCM_PSK4M) || defined(WS63_AUDIO_PCM_BODY_TRANSPORT) || \
    defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_IOB_MEDIA_UPDATE)
#error "stock FT2 requires one isolated authenticated 2 MHz MCS6 PCM profile"
#endif
#ifdef WS63_AUDIO_VENDOR_FT2_GAP_US
_Static_assert(WS63_AUDIO_VENDOR_FT2_GAP_US>=125 && WS63_AUDIO_VENDOR_FT2_GAP_US<250,
    "stock FT2 single-event rounding residual");
#endif
enum { AUDIO_WS63_FRAME=1, AUDIO_WS63_BANDWIDTH=1, AUDIO_WS63_PILOT=WS63_AUDIO_VENDOR_FT2_PILOT,
       AUDIO_WS63_FT2_SLOT_TICKS=AUDIO_WS63_PILOT==0?11:10 };
#elif defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
/* Both WS63 peers use the same protected ESTABLISH row. The private
 * installer/catalog is shared, but no FangGe LLCP or BODY owner is present. */
#if WS63_AUDIO_PCM_GFSK2M_DIAG != 1 || !defined(WS63_AUDIO_VENDOR_GFSK2M) || WS63_AUDIO_VENDOR_GFSK2M != 1 || \
    !defined(WS63_AUDIO_PCM_SECURE) || !defined(WS63_AUDIO_PARENT_AUTH) || defined(WS63_AUDIO_PCM_PSK4M) || defined(WS63_AUDIO_PCM_BODY_TRANSPORT) || \
    defined(WS63_AUDIO_PCM_PERIOD_SWITCH) || defined(WS63_AUDIO_PCM_20MS_EXPERIMENT) || defined(WS63_AUDIO_PCM_1440_SESSION) || \
    defined(WS63_AUDIO_QUERY_VENDOR_CONTEXT) || defined(WS63_AUDIO_VENDOR_INSTALL) || defined(WS63_AUDIO_VENDOR_CHILD_MAP) || \
    defined(WS63_AUDIO_VENDOR_B2_MAP) || defined(WS63_AUDIO_PCM_COLD_CONTROL)
#error "GFSK2M diagnostic requires isolated authenticated WS63 opaque PCM"
#endif
enum { AUDIO_WS63_FRAME=0, AUDIO_WS63_BANDWIDTH=1, AUDIO_WS63_PILOT=3 };
#elif defined(WS63_AUDIO_PCM_PSK4M)
enum { AUDIO_WS63_FRAME=1, AUDIO_WS63_BANDWIDTH=2, AUDIO_WS63_PILOT=2 };
#else
enum { AUDIO_WS63_FRAME=0, AUDIO_WS63_BANDWIDTH=0, AUDIO_WS63_PILOT=3 };
#endif
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
#undef AUDIO_WS63_PROFILE_NAME
#ifdef WS63_AUDIO_PCM_BODY_PSK4M
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-body-periodic-v1-secure-experimental"
#elif defined(WS63_AUDIO_PCM_SECURE)
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-body-periodic-v1-secure-experimental"
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-body-periodic-v1-plain-experimental"
#endif
#endif
enum {
#if defined(WS63_AUDIO_PCM_SERVICE_TIMING) && !defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    AUDIO_WS63_SERVICE_ANCHOR_US=8000, AUDIO_WS63_SERVICE_REFERENCE_US=6000,
#else
    AUDIO_WS63_SERVICE_ANCHOR_US=0, AUDIO_WS63_SERVICE_REFERENCE_US=0,
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
    AUDIO_WS63_PCM_BYTES=1440,
#else
    AUDIO_WS63_PCM_BYTES=320,
#endif
    AUDIO_WS63_PCM_PERIOD_US=10000,
    AUDIO_WS63_PCM_PDU_BYTES=AUDIO_WS63_PCM_BYTES+7,
    AUDIO_WS63_TRANSPORT_MS=20, AUDIO_WS63_BUFFER_MS=AUDIO_RECEIVE_CACHE_MS,
    AUDIO_WS63_SLOT_US=125, AUDIO_WS63_GAP_US=125,
    AUDIO_WS63_GUARD_BEFORE_US=1000, AUDIO_WS63_GUARD_AFTER_US=500,
    AUDIO_WS63_INSTANT_PHASE_TICKS=20, AUDIO_WS63_T_ADVANCE_TICKS=4
};
/* Default only10ms, fixed experiment only20ms. Explicit switch experiment
 * admits those two rows and requires parent alignment before CONFIGURE completes.
 * Codec maximum SDU is a capacity ceiling, not acceptance of every period. */
audio_result audio_ws63_pcm_format_supported(const audio_pcm_format *);
/* Pure static checks; no parent/resource access and no allocation. */
audio_result audio_ws63_pcm_configuration(const audio_as_configuration *);
audio_result audio_ws63_pcm_compatible_configuration(const audio_as_configuration *,const audio_as_configuration *other);
audio_result audio_ws63_pcm_pair(const audio_as_configuration ap[2]);
/* Pinned local radio catalog, independent of the selected PCM service row.
 * ESTABLISH frame/BW/pilot fields do not themselves negotiate arbitrary MCS.
 * PSK resolves only to the single versioned association in this build;
 * the caller must still establish the SAME association with the peer. This
 * is not discovery, a BENCH/proof bit, or permission to change a live link. */
typedef enum {
    AUDIO_WS63_RADIO_GFSK1M,
    AUDIO_WS63_RADIO_PSK4M_MCS10,
    AUDIO_WS63_RADIO_GFSK2M,
#ifdef WS63_AUDIO_VENDOR_FT2
    AUDIO_WS63_RADIO_FT2_2M_MCS6
#endif
} audio_ws63_radio_kind;
/* Stable candidate ID = kind + 1. A build can omit the middle row, so an
 * ID is never an index into the compiled catalog or a retained review. */
typedef struct {
    uint8_t kind,frame,bandwidth,pilot,crc_type;
} audio_ws63_radio_entry;
#ifdef WS63_AUDIO_VENDOR_FT2
/* Never replay the same candidate ID against the other pilot's version. */
enum { AUDIO_WS63_RADIO_CATALOG_VERSION=AUDIO_WS63_PILOT==0?3:4 };
#elif defined(WS63_AUDIO_VENDOR_GFSK2M)
enum { AUDIO_WS63_RADIO_CATALOG_VERSION=2 };
#else
enum { AUDIO_WS63_RADIO_CATALOG_VERSION=1 };
#endif
const audio_ws63_radio_entry *audio_ws63_radio_catalog(size_t *count);
audio_result audio_ws63_radio_resolve(const audio_iob_direction *,audio_ws63_radio_kind *);
/* Complete standard oracle for ONLY those exact local catalog tuples. Null
 * user required. Failure leaves output unchanged; no heap/device/state access. */
audio_result audio_ws63_radio_airtime(void *,const audio_iob_direction *,uint32_t *);
#if defined(WS63_AUDIO_VENDOR_GFSK2M) || defined(WS63_AUDIO_VENDOR_FT2)
enum { AUDIO_WS63_VENDOR_BW_MASK=1u<<1 };
#else
enum { AUDIO_WS63_VENDOR_BW_MASK=0 };
#endif
#ifdef WS63_AUDIO_VENDOR_FT2
enum { AUDIO_WS63_RADIO_FRAME_MASK=3, AUDIO_WS63_RADIO_BW_MASK=1|AUDIO_WS63_VENDOR_BW_MASK,
       AUDIO_WS63_RADIO_PILOT_MASK=8|(1u<<AUDIO_WS63_PILOT) };
#elif defined(WS63_AUDIO_PCM_PSK4M)
enum { AUDIO_WS63_RADIO_FRAME_MASK=3, AUDIO_WS63_RADIO_BW_MASK=5|AUDIO_WS63_VENDOR_BW_MASK,
       AUDIO_WS63_RADIO_PILOT_MASK=12 };
#else
enum { AUDIO_WS63_RADIO_FRAME_MASK=1, AUDIO_WS63_RADIO_BW_MASK=1|AUDIO_WS63_VENDOR_BW_MASK,
       AUDIO_WS63_RADIO_PILOT_MASK=8 };
#endif
/* Exact selected template + accepted transaction identity. Output unchanged
 * on failure. G/T only affects direction mapping, never application identity.
 * Symmetry is required by v1; future asymmetric profiles need their own row. */
audio_result audio_ws63_pcm_proposal(const audio_as_configuration ap[2],
    uint8_t role,uint32_t logical_id,uint32_t instant,audio_iob_wire *out);
/* G-owned initial proposal only. Select the closest legal phase to the usual
 * first-event policy, including T advance. The live peer may still reject its
 * own resources/map. A received wire instant is always checked as proposed. */
audio_result audio_ws63_pcm_initial_proposal(const audio_as_configuration ap[2],uint32_t logical_id,
    const audio_radio_reference *parent,uint16_t busy_ticks,uint16_t lead_events,audio_iob_wire *out);
/* Supported/accepted transaction subset, not universal standard legality.
 * Normal peer instant/ID are allowed; freshness/resources are checked later. */
int audio_ws63_pcm_peer_supported(const audio_as_configuration ap[2],
    uint8_t role,const audio_iob_wire *wire);
/* Fixed-event INITIAL candidate: same declared policy as configuration,
 * proposal and native admission. No mutation/native install/clock/resource
 * proof. Only BODY_PERIODIC builds implement it; other builds reject. */
audio_result audio_ws63_pcm_periodic_timing(const audio_iob_wire *,audio_iob_service_timing *);
#endif
