#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "capability.h"

static bs_sle_ssaps_send_rsp_t received;
static uint8_t received_status;
static unsigned calls;

/* Host fixture for the ONE SDK call; use its published Hi3372 signature.
 * All codecs and the callback adapter above this boundary are the real C. */
errcode_t bs_sle_ssaps_send_response(uint16_t device, uint8_t server,
    bs_sle_ssaps_send_rsp_t *reply, uint8_t error)
{
    assert(device == 0x1234 && server == 5);
    received = *reply;
    received_status = error;
    ++calls;
    return 0x5301;
}

int main(void)
{
    const audio_pcm_format fmt = audio_pcm_16k(10000);
    const audio_pcm_format larger = audio_pcm_16k(20000);
    hi3372_pcm_capability cap = {0};
    assert(hi3372_pcm_capability_prepare(&cap, 5, 9, 12, &fmt, 1) == AUDIO_OK);
    assert(audio_as_check_capability(cap.body, cap.size, &fmt, 1) == AUDIO_OK);
    assert(audio_as_check_capability(cap.body, cap.size, &larger, 1) != AUDIO_OK);
    assert(cap.body[0] == 1 && cap.body[1] == 0); /* standard codec count and ID */
    hi3372_pcm_capability original = cap;
    assert(hi3372_pcm_capability_prepare(&cap, 5, 9, 12, &larger, 1) == AUDIO_E_UNSUPPORTED);
    assert(hi3372_pcm_capability_prepare(&cap, 5, 9, 12, &fmt, 0) == AUDIO_E_ARGUMENT);
    assert(memcmp(&cap, &original, sizeof(cap)) == 0);
    bs_sle_ssaps_req_read_cb_t request = {.inst_id = 9, .item_id = 12, .request_id = 0x789,
        .type = BS_SSAP_PROPERTY_TYPE_VALUE, .need_rsp = true};
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 6, &request, true, 0) == ERRCODE_INVALID_PARAM);
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, true, 1) == ERRCODE_INVALID_PARAM);
    request.inst_id++;
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, true, 0) == ERRCODE_INVALID_PARAM);
    request.inst_id--;
    request.item_id++;
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, true, 0) == ERRCODE_INVALID_PARAM);
    request.item_id--;
    request.need_rsp = false;
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, true, 0) == ERRCODE_INVALID_PARAM);
    assert(calls == 0);
    request.need_rsp = true;
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, false, 0) == 0x5301);
    assert(received_status == BS_SSAP_ERRCODE_INSUFFICIENT_AUTHORIZATION && !received.value_len && !received.value);
    request.type = BS_SSAP_DESCRIPTOR_USER_DESCRIPTION;
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, true, 0) == 0x5301);
    assert(received_status == BS_SSAP_ERRCODE_INVALID_ATTRIBUTE_VALUE_TYPE && !received.value_len && !received.value);
    request.type = BS_SSAP_PROPERTY_TYPE_VALUE;
    assert(hi3372_pcm_capability_reply(&cap, 0x1234, 5, &request, true, 0) == 0x5301);
    assert(calls == 3 && !received_status && received.request_id == request.request_id);
    assert(received.value == cap.body && received.value_len == cap.size);
    puts("PASS Hi3372 SSAP PCM capability read adapter (host SDK send fixture)");
}
