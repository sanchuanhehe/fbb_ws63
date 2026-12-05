#ifndef HI3372_PCM_CAPABILITY_H
#define HI3372_PCM_CAPABILITY_H
#include "audio_service_wire.h"
#include "ssf_ssap_server.h"

/* Immutable installation-time storage, held until every native response has
 * retired. The SSAP owner supplies actual instance/item identities and routes
 * only the capability property (101a or 1020, as installed). */
typedef struct {
    uint8_t server, instance, item, size;
    uint8_t body[32];
} hi3372_pcm_capability;

audio_result hi3372_pcm_capability_prepare(hi3372_pcm_capability *out, uint8_t server,
    uint8_t instance, uint8_t item, const audio_pcm_format *admitted, uint32_t stream_types);
errcode_t hi3372_pcm_capability_reply(hi3372_pcm_capability *configured,
    uint16_t device, uint8_t server, const bs_sle_ssaps_req_read_cb_t *request,
    bool authorized, errcode_t status);
#endif
