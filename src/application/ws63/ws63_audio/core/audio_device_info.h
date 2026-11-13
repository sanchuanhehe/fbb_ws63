#ifndef AUDIO_DEVICE_INFO_H
#define AUDIO_DEVICE_INFO_H
#include "ws63_audio.h"

/* T/XS20001 V1.2.0 §6.5: public-information payload, NOT the outer SLE
 * type255 envelope or BLE AD structures. D0 codec only: no radio ownership,
 * address cache, callbacks, connection or authentication decisions here. */
enum { AUDIO_DI_NAME_MAX=128, AUDIO_DI_INPUT_MAX=255,
       AUDIO_DI_SERVICE_ASMC=1, AUDIO_DI_SERVICE_ASAP=2,
       AUDIO_DI_SEEN_NAME=1, AUDIO_DI_SEEN_SERVICES=2, AUDIO_DI_SEEN_STREAMS=4,
       AUDIO_DI_SEEN_LEVEL=8, AUDIO_DI_SEEN_ACCESS=16 };
typedef struct { uint32_t supported,transmit,receive; } audio_device_stream_types;
typedef struct {
    audio_device_stream_types streams;
    uint8_t name[AUDIO_DI_NAME_MAX];
    uint8_t name_length,name_complete,services,services_complete;
    uint8_t level,access,seen,duplicates,unknown;
} audio_device_info;

/* First deployment's single source for D0 capability, advertisement and
 * admission fixtures. Undefined stream type bit0 is the existing test role,
 * NOT PCM or music. No additional codec/format or radio certification claim.
 * Experimental20ms/period-switch/1440 builds must not reuse this declaration.
 * Existing production fixture is deliberately not switched over in D0. */
audio_result audio_device_pcm_baseline(audio_pcm_format *,audio_device_stream_types *);
audio_result audio_device_pcm_admit(const audio_pcm_format *);
audio_result audio_device_pcm_capability(uint8_t *,size_t,size_t *);

/* 28B public announce: level1, SLE access, PARTIAL0605/0606, table89.
 * Name goes in scan response. Caller must own both output buffers (disjoint
 * from each other/inputs) and publish only after BOTH succeed. Failure leaves
 * both buffers and lengths unchanged. Stream types must be nonzero supported
 * bits0..11, with transmit/receive subsets; zero directional availability is OK.
 * A real owner must first establish the advertised services/capabilities. */
audio_result audio_device_info_encode(const audio_device_stream_types *,
    const uint8_t *name,size_t name_length,uint8_t *announce,size_t announce_capacity,size_t *announce_length,
    uint8_t *response,size_t response_capacity,size_t *response_length);

/* Parse ONE complete public-information payload; output is an owned snapshot,
 * unchanged on failure. Unknown types/services are skipped. Identical singleton
 * duplicates are counted; conflicting duplicates are rejected. Partial lists
 * union, complete lists are authoritative and must agree with partial lists.
 * Short/full names must share a prefix. No padding, NUL or invalid UTF-8 names.
 * Separate advertising/response reports must be combined by the D1 owner under
 * address+scan-generation, never carried across devices or epochs here. */
audio_result audio_device_info_decode(const uint8_t *,size_t,audio_device_info *);
/* Candidate hint only. Requires both standard services plus matching stream
 * availability. Codec, security, APs and live resources still need confirmation. */
int audio_device_info_candidate(const audio_device_info *,const audio_device_stream_types *local);
#endif
