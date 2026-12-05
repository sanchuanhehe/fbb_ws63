#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "service_db.h"

/* The library under test uses the actual SDK types and protocol encoding. The
 * six SSF/GLE interfaces below model only actual DB IDs and SDK calls. */
static unsigned bad, calls;
static const uint16_t native[2][6] = {
    {0x2448,0x244b,0x244f,0x2458}, {0x5010,0x5050,0x5070,0x5080,0x5090,0x5200}
};
static const uint8_t identity[2][2] = {{2,3},{2,8}};

void uuid_setu2(bs_sle_uuid_t *u, uint16_t v)
{
    u->len = 2;
    u->uuid[14] = (uint8_t)v;
    u->uuid[15] = (uint8_t)(v>>8);
}

uint16_t bs_ssaps_get_handle_with_item_id(uint8_t inst, uint8_t item)
{
    if (bad == 1 && item == 1) return UINT16_MAX;
    return native[inst == 8][item];
}

const uint8_t *bs_ssaps_get_service_inst_with_handle(uint16_t handle)
{
    if (bad == 2) return NULL;
    return identity[handle >= 0x5000];
}

uint8_t bs_ssaps_get_item_id_with_handle(const uint8_t *inst, uint16_t handle)
{
    if (bad == 3) return 7;
    for (uint8_t i = 0; i < 6; ++i) {
        if (native[inst[1]==8][i] == handle) return i;
    }
    return UINT8_MAX;
}

errcode_t bs_sle_ssaps_service_instance_init(uint8_t server,
    bs_sle_ssaps_service_template_t *s, uint8_t *instance)
{
    assert(server == 2 && s->uuid.len == 2 && s->uuid.uuid[15] == 6 && s->is_primary);
    assert((s->uuid.uuid[14] == 5 && s->item_count == 4) ||
           (s->uuid.uuid[14] == 6 && s->item_count == 6));
    ++calls;
    *instance = s->uuid.uuid[14] == 5 ? 3 : 8;
    return 0;
}

static void started(uint8_t server, uint8_t instance, errcode_t result)
{ (void)server; (void)instance; (void)result; }
static void read_req(uint16_t c, uint8_t s, bs_sle_ssaps_req_read_cb_t *r, errcode_t status)
{ (void)c; (void)s; (void)r; (void)status; }
static void method_req(uint16_t c, uint8_t s, bs_sle_ssaps_req_call_method_cb_t *r)
{ (void)c; (void)s; (void)r; }

static unsigned method_sends, policy_calls;
static errcode_t mock_send_result;
static uint8_t sent[42];
static audio_as_owner *current_owner;

errcode_t bs_sle_ssaps_send_method_response(uint16_t dev, uint8_t srv, bs_sle_ssaps_send_rsp_t *r)
{
    assert(dev == 0x4321 && srv == 2 && r->request_id == 0x9abc && r->value_len <= sizeof(sent));
    assert(current_owner->dispatching && audio_as_owner_close(current_owner) == AUDIO_E_BUSY);
    memcpy(sent, r->value, r->value_len);
    ++method_sends;
    return mock_send_result;
}

static audio_result admit_channel(void *unused, const audio_as_channel_request *request)
{
    (void)unused; (void)request;
    assert(0 && "CONFIGURE must not OPEN or submit a PCM frame");
    return AUDIO_E_STATE;
}

static void check_target(void *unused, uint8_t ap, const audio_as_configuration *c,
    const audio_as_configuration *other, audio_as_outcome *outcome)
{
    (void)unused; (void)other;
    assert(ap == 2 && c->format.sdu_bytes == 320 && c->qos.interval_us == 10000 && !outcome->code);
    ++policy_calls;
}

static void configure_calls(const hi3372_pcm_handles *h)
{
    uint8_t body[74] = {AUDIO_AS_CONFIGURE, 1, 2};
    size_t size;
    audio_pcm_format format = audio_pcm_16k(10000);
    audio_as_sle_qos qos = {.interval_us=10000, .maximum_sdu=320, .transport_ms=20,
                            .buffer_ms=60, .set_id=1, .group_id=1};
    assert(audio_as_encode_pcm_configuration(&format, &qos, 9, body+5, sizeof(body)-5, &size)==AUDIO_OK);
    body[3] = (uint8_t)size;
    audio_as_owner owner = {0};
    assert(audio_as_owner_open(&owner, 16, h->method, 320, 7, 9)==AUDIO_OK);
    current_owner = &owner;
    hi3372_pcm_config_route rt = {.owner=&owner, .handles=h, .generation=16, .device=0x4321, .direction=2};
    bs_sle_ssaps_req_call_method_cb_t call = {.inst_id=h->control, .item_id=2, .request_id=0x9abc,
        .need_rsp=true, .length=(uint16_t)(5+size), .value=body};
    hi3372_pcm_config_receipt result = {.request_id=0xbeef};
    assert(hi3372_pcm_configure_respond(&rt, 15, 0x4321, 2, true, &call, &result)==AUDIO_E_STALE);
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4320, 2, true, &call, &result)==AUDIO_E_STALE);
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 1, true, &call, &result)==AUDIO_E_STALE);
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, false, &call, &result)==AUDIO_E_SECURITY);
    call.need_rsp=false;
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_E_UNSUPPORTED);
    call.need_rsp=true;
    call.item_id=3;
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_E_STALE);
    call.item_id=2;
    --call.length;
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_E_DATA);
    ++call.length;
    assert(!method_sends && result.request_id==0xbeef && !owner.ap[1].present);
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_OK);
    assert(!memcmp(sent,(uint8_t[]){1,1,2,12},4) && result.ap_result==12 && !owner.ap[1].present);
    assert(audio_as_owner_channel_backend(&owner, 16, admit_channel, NULL)==AUDIO_OK);
    owner.configure = check_target;
    assert(audio_as_owner_media_backend(&owner, 16, 1)==AUDIO_OK);
    body[2]=1;
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_OK);
    assert(sent[3]==12 && !policy_calls && !owner.ap[0].present);
    body[2]=2;
    mock_send_result=ERRCODE_FAIL;
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_E_RESOURCE);
    assert(!owner.ap[1].present && result.sdk_enqueue==ERRCODE_FAIL);
    mock_send_result=ERRCODE_SUCC;
    assert(hi3372_pcm_configure_respond(&rt, 16, 0x4321, 2, true, &call, &result)==AUDIO_OK);
    assert(!memcmp(sent,(uint8_t[]){1,1,2,0},4) && policy_calls==2 && method_sends==4);
    assert(result.request_id==0x9abc && owner.ap[1].present==AUDIO_AS_CONFIGURED);
    assert(!owner.associated && !owner.streaming && !owner.queued && !owner.inflight);
    uint8_t ap_value[96];
    bs_sle_ssaps_req_read_cb_t read = {.inst_id=h->control, .item_id=1, .need_rsp=true,
                                        .type=BS_SSAP_PROPERTY_TYPE_VALUE};
    assert(hi3372_pcm_read_ap(h, &owner, 16, 2, &read, ap_value, sizeof(ap_value), &size)==AUDIO_OK);
    assert(size==74 && ap_value[0]==2 && ap_value[1]==2 && ap_value[size-1]==9);
    assert(audio_as_owner_close(&owner)==AUDIO_OK);
    current_owner=NULL;
}

int main(void)
{
    hi3372_pcm_template control = {0}, properties = {0};
    bs_sle_ssaps_callbacks_t cb = {.start_service_cb=started, .delete_service_cb=started, .read_request_cb=read_req};
    uint8_t a = UINT8_MAX, b = UINT8_MAX;
    assert(hi3372_pcm_install_service(2, 0x605, &cb, &control, &a) == ERRCODE_INVALID_PARAM);
    assert(!calls && a == UINT8_MAX);
    cb.call_method_cb = method_req;
    assert(hi3372_pcm_install_service(2, 0x605, &cb, &control, &a) == 0 && a == 3);
    assert(hi3372_pcm_install_service(2, 0x606, &cb, &properties, &b) == 0 && b == 8);
    assert(control.items[2].type == BS_SSAP_ITEM_TYPE_METHOD &&
           control.items[2].method_and_event.uuid.uuid[14] == 0x17 &&
           control.items[2].method_and_event.permissions == BS_SSAP_PERMISSION_AUTHORIZATION_NEED);
    assert(control.items[3].type == BS_SSAP_ITEM_TYPE_EVENT && !control.items[3].method_and_event.permissions);
    assert(properties.items[1].type == BS_SSAP_ITEM_TYPE_PROPERTY &&
           properties.items[1].property.uuid.uuid[14] == 0x1a &&
           properties.items[1].property.permissions == (BS_SSAP_PERMISSION_READ | BS_SSAP_PERMISSION_AUTHORIZATION_NEED));
    hi3372_pcm_handles h = {0};
    assert(hi3372_pcm_resolve_handles(2, a, b, &h) == AUDIO_OK && h.method == 0x244f);
    uint8_t body[10] = {0}; size_t n;
    assert(hi3372_pcm_encode_group(&h, 1, body, sizeof(body), &n) == AUDIO_OK && n == 6);
    assert(memcmp(body,(uint8_t[]){1,0x21,0x50,0x50,0x70,0x50},6) == 0);
    assert(hi3372_pcm_encode_group(&h, 2, body, sizeof(body), &n) == AUDIO_OK && n == 6);
    assert(memcmp(body,(uint8_t[]){2,0x21,0x90,0x50,0x00,0x52},6) == 0);
    assert(hi3372_pcm_encode_group(&h, 2, body, 5, &n) == AUDIO_E_QUEUE_FULL);
    hi3372_pcm_handles before = h;
    for (bad = 1; bad <= 3; ++bad) {
        assert(hi3372_pcm_resolve_handles(2, a, b, &h) == AUDIO_E_DATA);
        assert(!memcmp(&h, &before, sizeof(h)));
    }
    bad = 0;
    assert(hi3372_pcm_resolve_handles(4,a,b,&h) == AUDIO_E_DATA);
    assert(hi3372_pcm_resolve_handles(2,a,a,&h) == AUDIO_E_ARGUMENT);
    bs_sle_ssaps_req_read_cb_t req = {.inst_id=a,.item_id=1,.type=BS_SSAP_PROPERTY_TYPE_VALUE,.need_rsp=true};
    audio_as_owner owner = {0};
    assert(audio_as_owner_open(&owner, 12, h.method, 320, 1, 2) == AUDIO_OK);
    assert(hi3372_pcm_read_ap(&h,&owner,11,2,&req,body,sizeof(body),&n) == AUDIO_E_STALE);
    assert(hi3372_pcm_read_ap(&h,&owner,12,2,&req,body,sizeof(body),&n) == AUDIO_OK);
    assert(n == 4 && !memcmp(body,(uint8_t[]){2,2,0,0},4));
    assert(audio_as_owner_close(&owner) == AUDIO_OK);
    assert(hi3372_pcm_read_ap(&h,&owner,12,2,&req,body,sizeof(body),&n) == AUDIO_E_STATE);
    configure_calls(&before);
    puts("PASS Hi3372 SSF schema, native IDs, CONFIGURE queue rollback and AP readback (host SSF fixtures)");
}
