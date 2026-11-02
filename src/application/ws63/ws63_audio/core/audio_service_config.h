#ifndef AUDIO_SERVICE_CONFIG_H
#define AUDIO_SERVICE_CONFIG_H
#include "audio_service_wire.h"

/* Pre-channel configuration planner, T/XS30003 §8.2.3. It owns no radio or
 * session resources and cannot open/start/stop a stream. The Host owner must
 * isolate each client's APs, authorize requests, reject active-channel edits,
 * reserve a response, then commit the proposed state. No callbacks or heap.
 * Full service/backend admission remains a separate integration requirement. */
enum { AUDIO_AS_HAVE_CODEC=1,AUDIO_AS_HAVE_QOS=2,AUDIO_AS_HAVE_METADATA=4,
       AUDIO_AS_CONFIGURED=7,AUDIO_AS_METADATA_MAX=32 };
typedef struct {
    uint8_t present,codec[37],qos_bytes[16],metadata[AUDIO_AS_METADATA_MAX];
    uint8_t metadata_length;
    audio_pcm_format format;
    audio_as_sle_qos qos;
} audio_as_configuration;
typedef struct { uint8_t code,information[38];uint16_t length; } audio_as_outcome;

/* Complete table10 configuration item sequence for one PCM AP. Format and
 * QoS must agree; media identifies the actual discovered source for that AP.
 * This encodes a request, not radio admission. Failure leaves bytes/length
 * unchanged. Inputs/output must not overlap. No callbacks or heap. */
audio_result audio_as_encode_pcm_configuration(const audio_pcm_format *,const audio_as_sle_qos *,
    uint8_t media,uint8_t *out,size_t capacity,size_t *length);

/* max_sdu is the owner's explicit admitted limit (320 or640). Current PCM
 * policy: undefined stream, long duration,1..8 media IDs; periodic unicast
 * SLE, no requested retransmission,20ms transport allowance,60ms buffer.
 * Media IDs must ALSO be checked against the owner's real media service.
 * These are proposed service parameters, NOT a claimed radio/latency result.
 * On OK, outcome can still be a standard rejection. The caller commits next
 * only once response ownership is assured. API errors leave outputs unchanged.
 * Single-step parameter rejection clears next; failed staged retries retain
 * current. Successful metadata/codec retries discard later-stage settings. */
audio_result audio_as_plan_configure(const audio_as_configuration *current,uint16_t max_sdu,
    const uint8_t *configuration,size_t length,audio_as_configuration *next,audio_as_outcome *outcome);
/* Pure static policy on a fully assembled candidate, before publication.
 * No allocation, resource probe or reentry. Fill a standard rejection outcome;
 * success leaves code=0. Planner applies the SAME full/staged rollback rules.
 * Partial metadata/codec recommendations remain supported without this hook. */
typedef void (*audio_as_configuration_check)(void *,const audio_as_configuration *,audio_as_outcome *);
audio_result audio_as_plan_configure_checked(const audio_as_configuration *,uint16_t,
    const uint8_t *,size_t,audio_as_configuration *,audio_as_outcome *,
    audio_as_configuration_check,void *);
/* AP attribute uses one-byte type AND one-byte length for each item; this is
 * distinct from method configuration items. Header content length is LE16. */
audio_result audio_as_encode_configured_ap(uint8_t group,uint8_t ap,const audio_as_configuration *,
    uint8_t *out,size_t capacity,size_t *length);
#endif
