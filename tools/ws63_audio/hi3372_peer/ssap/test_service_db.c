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
    puts("PASS Hi3372 SSF schema, native ID projection and AP state (host SSF fixtures)");
}
