#ifndef AUDIO_SERVICE_WIRE_H
#define AUDIO_SERVICE_WIRE_H
#include "ws63_audio.h"
/* Local compiled codec ceiling, distinct from pool storage and live radio. */
static inline int audio_as_pcm_maximum_supported(uint16_t maximum)
{
#ifdef WS63_AUDIO_PCM_1440_SESSION
    return maximum==1440;
#else
    return maximum==320 || maximum==640;
#endif
}

/* T/XS30003-2025 tables2,26-28,9-10,13-18. Wire codecs, NOT lifecycle
 * acceptance. The single Host owner supplies discovered handles/security and
 * actual backend results. No RF capability or successful ISO state is inferred.
 * Request views borrow immutable input until the caller finishes iterating.
 * Encode destinations must not overlap request/result inputs. No heap or
 * callbacks are used. A caller must check transport capacity BEFORE committing
 * a method's side effects and must not treat encode success as backend success. */
enum { AUDIO_AS_CONFIGURE=1, AUDIO_AS_OPEN=2, AUDIO_AS_START=3,
       AUDIO_AS_STOP=4, AUDIO_AS_RELEASE=5 };
typedef struct {
    uint8_t opcode, count;
    const uint8_t *entries;
    size_t length;
} audio_as_request;
/* Table16 RELEASE entries carry an extra indication:0 lets the server decide
 * whether configuration is removed,1 requires removal. Table23 release EVENTS
 * have only AP identifiers and must not be parsed as method requests. */
typedef struct { uint8_t id; const uint8_t *configuration; uint16_t length;
    uint8_t release_indication; } audio_as_entry;
typedef struct { const uint8_t *next; size_t remaining; uint8_t left,opcode; } audio_as_iterator;

audio_result audio_as_decode_request(const uint8_t *,size_t,audio_as_request *);
void audio_as_iterate(const audio_as_request *,audio_as_iterator *);
audio_result audio_as_next(audio_as_iterator *,audio_as_entry *);
/* Type1 codec configuration item only; consumed permits the owner to parse
 * subsequent QoS/metadata/port items. It is not a whole-configuration validator.
 * Failure leaves output format/consumed unchanged. */
audio_result audio_as_decode_pcm_item(const uint8_t *,size_t,audio_pcm_format *,size_t *consumed);

/* Table28 envelope reuses the standard PCM TLVs; maximum is an explicit
 * admission limit, not a claim that AUDIO_MAX_SDU was tested over radio. */
audio_result audio_as_encode_capability(uint16_t maximum_sdu,uint32_t stream_types,
                                       uint8_t *,size_t,size_t *);
audio_result audio_as_check_capability(const uint8_t *,size_t,const audio_pcm_format *,uint32_t stream_type);
audio_result audio_as_encode_group(uint8_t group,uint16_t capability_handle,
                                  uint16_t stream_type_handle,uint8_t *,size_t,size_t *);
audio_result audio_as_encode_unconfigured_ap(uint8_t group,uint8_t ap,uint8_t *,size_t,size_t *);

/* Encode a table17 response for the verified request. Each result belongs to
 * the corresponding AP in request order. High-bit/additional-info rules are
 * checked. Runtime, not this codec, decides success and commits/rolls back.
 * Result01 supports PCM recommendations and unicast SLE QoS recommendations;
 * these serialize a proposal, not an installed or measured radio schedule. */
typedef struct { uint8_t code; const uint8_t *information; uint16_t length; } audio_as_result;
audio_result audio_as_encode_response(const audio_as_request *,const audio_as_result *,size_t count,
                                     uint8_t *,size_t,size_t *);
/* Table19: type1/count1/PCM-id/parameter-length/parameters. */
audio_result audio_as_recommend_pcm(const audio_pcm_format *,uint8_t *,size_t,size_t *);
/* Table6 values; SDU interval in us, transport/playout delays in ms. This is
 * the service wire contract, NOT a WS63/Hi3322 HCI structure or tick unit. */
typedef struct {
    uint32_t interval_us;
    uint16_t maximum_sdu,transport_ms,buffer_ms;
    uint8_t set_id,group_id,adaptation,retransmissions;
} audio_as_sle_qos;
/* T/XS 10003-2025 V1.1 §8.10.1. Both event-group identifiers may be zero.
 * A configured endpoint's presence and the accepted transaction establish
 * ownership. Platform checks still decide which legal QoS can run. */
static inline int audio_as_sle_qos_valid(const audio_as_sle_qos *q)
{
    return q && q->set_id<=0xef && q->group_id<=0xef && q->adaptation<=1 &&
        q->interval_us>=255 && q->interval_us<=0xfffff && q->maximum_sdu<=0xfff &&
        q->transport_ms>=5 && q->transport_ms<=4000;
}
audio_result audio_as_decode_qos_item(const uint8_t *,size_t,audio_as_sle_qos *,size_t *);
audio_result audio_as_encode_qos_item(const audio_as_sle_qos *,uint8_t *,size_t,size_t *);
audio_result audio_as_recommend_qos(const audio_as_sle_qos *,uint8_t *,size_t,size_t *);
#endif
