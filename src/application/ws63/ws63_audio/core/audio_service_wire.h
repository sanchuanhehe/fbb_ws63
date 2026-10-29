#ifndef AUDIO_SERVICE_WIRE_H
#define AUDIO_SERVICE_WIRE_H
#include "ws63_audio.h"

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
typedef struct { uint8_t id; const uint8_t *configuration; uint16_t length; } audio_as_entry;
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
 * Result01 recommendation layouts are deliberately not implemented here yet. */
typedef struct { uint8_t code; const uint8_t *information; uint16_t length; } audio_as_result;
audio_result audio_as_encode_response(const audio_as_request *,const audio_as_result *,size_t count,
                                     uint8_t *,size_t,size_t *);
#endif
