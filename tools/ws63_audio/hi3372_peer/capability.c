#include "capability.h"
#include "audio_device_info.h"

audio_result hi3372_pcm_capability_prepare(hi3372_pcm_capability *out, uint8_t server,
    uint8_t instance, uint8_t item, const audio_pcm_format *admitted, uint32_t stream_types)
{
    if (!out || !admitted) {
        return AUDIO_E_ARGUMENT;
    }
    audio_result rc = audio_device_pcm_admit(admitted);
    if (rc != AUDIO_OK) {
        return rc;
    }
    hi3372_pcm_capability candidate = {.server = server, .instance = instance, .item = item};
    size_t length;
    rc = audio_as_encode_capability(admitted->sdu_bytes, stream_types, candidate.body,
                                    sizeof(candidate.body), &length);
    if (rc == AUDIO_OK) {
        candidate.size = (uint8_t)length;
        *out = candidate;
    }
    return rc;
}

errcode_t hi3372_pcm_capability_reply(hi3372_pcm_capability *configured,
    uint16_t device, uint8_t server, const bs_sle_ssaps_req_read_cb_t *request,
    bool authorized, errcode_t status)
{
    if (!configured || !request || !configured->size || configured->size > sizeof(configured->body) ||
        server != configured->server || request->inst_id != configured->instance ||
        request->item_id != configured->item || !request->need_rsp || status != ERRCODE_SUCC) {
        return ERRCODE_INVALID_PARAM;
    }
    uint8_t error = 0;
    bs_sle_ssaps_send_rsp_t reply = {.request_id = request->request_id};
    if (!authorized) {
        error = BS_SSAP_ERRCODE_INSUFFICIENT_AUTHORIZATION;
    } else if (request->type != BS_SSAP_PROPERTY_TYPE_VALUE) {
        error = BS_SSAP_ERRCODE_INVALID_ATTRIBUTE_VALUE_TYPE;
    } else {
        reply.value = configured->body;
        reply.value_len = configured->size;
    }
    return bs_sle_ssaps_send_response(device, server, &reply, error);
}
