#ifndef AUDIO_WS63_PROFILE_H
#define AUDIO_WS63_PROFILE_H
#include "audio_service_config.h"
#include "audio_iob_wire.h"

/* Versioned adapter policy, NOT the complete standard/chip capability.
 * See docs/ws63_audio/fixed-radio-profile-audit.txt for source evidence.
 * Changing this profile requires airtime, native ABI and two-board validation;
 * changing only these constants must never enable a new advertised mode. */
#if defined(WS63_AUDIO_PCM_1440_WIDE_EVENT) && !defined(WS63_AUDIO_PCM_1440_SESSION)
#error "Wide event is an isolated1440B diagnostic only"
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
#ifdef WS63_AUDIO_PCM_1440_WIDE_EVENT
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v7-wide-event-diagnostic"
/* Controlled +500us/direction experiment, NOT an airtime correction or a
 * supported/AUTO row. Ordinary1440B V6 remains13 slots. */
enum { AUDIO_WS63_PCM_CAPACITY=1440,AUDIO_WS63_DIRECTION_SLOTS=17 };
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v6-1440-experimental"
enum { AUDIO_WS63_PCM_CAPACITY=1440,AUDIO_WS63_DIRECTION_SLOTS=13 };
#endif
#else
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-psk4m-mcs10-v5-experimental"
enum { AUDIO_WS63_PCM_CAPACITY=320,AUDIO_WS63_DIRECTION_SLOTS=4 };
#endif
enum { AUDIO_WS63_PCM_DEFAULT_PERIOD_US=10000,
#ifdef WS63_AUDIO_PCM_SECURE
       AUDIO_WS63_MIC_BYTES=4
#else
       AUDIO_WS63_MIC_BYTES=0
#endif
       };
#elif defined(WS63_AUDIO_PCM_SECURE)
#define AUDIO_WS63_PROFILE_NAME "ws63-pcm-gfsk1m-v4-secure-experimental"
enum { AUDIO_WS63_PCM_CAPACITY=320, AUDIO_WS63_PCM_DEFAULT_PERIOD_US=10000,
       AUDIO_WS63_MIC_BYTES=4, AUDIO_WS63_DIRECTION_SLOTS=24 };
#else
enum { AUDIO_WS63_MIC_BYTES=0, AUDIO_WS63_DIRECTION_SLOTS=23 };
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
/* Selected radio row, shared by proposal and native translation. High-rate
 * is an explicit isolated candidate, not a deployed or AUTO capability. */
#ifdef WS63_AUDIO_PCM_PSK4M
enum { AUDIO_WS63_FRAME=1, AUDIO_WS63_BANDWIDTH=2, AUDIO_WS63_PILOT=2,
       AUDIO_WS63_NATIVE_PHY=1 };
#else
enum { AUDIO_WS63_FRAME=0, AUDIO_WS63_BANDWIDTH=0, AUDIO_WS63_PILOT=3,
       AUDIO_WS63_NATIVE_PHY=0 };
#endif
enum {
#ifdef WS63_AUDIO_PCM_1440_SESSION
    AUDIO_WS63_PCM_BYTES=1440,
#else
    AUDIO_WS63_PCM_BYTES=320,
#endif
    AUDIO_WS63_PCM_PERIOD_US=10000,
    AUDIO_WS63_PCM_PDU_BYTES=AUDIO_WS63_PCM_BYTES+7,
    AUDIO_WS63_TRANSPORT_MS=20, AUDIO_WS63_BUFFER_MS=60,
    AUDIO_WS63_SLOT_US=125, AUDIO_WS63_GAP_US=125,
    AUDIO_WS63_GUARD_BEFORE_US=1000, AUDIO_WS63_GUARD_AFTER_US=500,
    AUDIO_WS63_INSTANT_PHASE_TICKS=20
};
/* Default only10ms, fixed experiment only20ms. Explicit switch experiment
 * admits those two rows and requires parent alignment before CONFIGURE completes.
 * Codec maximum SDU is a capacity ceiling, not acceptance of every period. */
audio_result audio_ws63_pcm_format_supported(const audio_pcm_format *);
/* Pure static checks; no parent/resource access and no allocation. */
audio_result audio_ws63_pcm_configuration(const audio_as_configuration *);
audio_result audio_ws63_pcm_pair(const audio_as_configuration ap[2]);
/* Exact selected template + accepted transaction identity. Output unchanged
 * on failure. G/T only affects direction mapping, never application identity.
 * Symmetry is required by v1; future asymmetric profiles need their own row. */
audio_result audio_ws63_pcm_proposal(const audio_as_configuration ap[2],
    uint8_t role,uint32_t logical_id,uint32_t instant,audio_iob_wire *out);
/* Supported/accepted transaction subset, not universal standard legality.
 * Normal peer instant/ID are allowed; freshness/resources are checked later. */
int audio_ws63_pcm_peer_supported(const audio_as_configuration ap[2],
    uint8_t role,const audio_iob_wire *wire);
#endif
