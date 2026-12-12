#include "pcm_media.h"
#include "pcm_media_native.h"
#include "pcm_path_native.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { GEN = 12, DEVICE = 0x71, METHOD = 17, HANDLE = 0x139 };
static audio_as_owner owner;
static bool irq, native_reject;
static uint8_t credit = 1;
static uint16_t capacity = 320, route_device = DEVICE;
static unsigned sends, deliveries, frees;
static uint8_t src[320], copy[320], raw[4+8+320];

int osal_in_interrupt(void) { return irq; }
unsigned int osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned int value) { assert(value == 0); }
void fsm_free(void *instance, uint8_t event, void *buf)
{ assert(instance == NULL && event == 2 && buf == raw); ++frees; }
void __real_hci_tl_gle_recv_icb_data_proc(void *instance, uint8_t event, void *buf)
{ (void)instance; (void)event; (void)buf; assert(0); }
void __wrap_hci_tl_gle_recv_icb_data_proc(void *, uint8_t, void *);

uint16_t sle_get_device_id_by_conn_id(uint16_t conn)
{ assert(conn == 0x456); return route_device; }
uint16_t gle_tx_icb_data_len_get(void) { return capacity; }
uint8_t gle_tx_icb_data_num_get(void) { return credit; }
uint32_t sle_iso_send_data(uint8_t type, uint8_t group, const struct hi3372_pcm_member *member,
                           const struct native_pcm_sdu *sdu)
{
    assert(type == 0 && group == 4 && member->connection == 0x456 && member->member == 3);
    assert(sdu->size == sizeof(src) && sdu->sequence == 0x1234);
    ++sends;
    if (native_reject) return 0x80006015;
    memcpy(copy, sdu->pcm, sizeof(copy));
    return 0;
}
uint32_t sle_iso_get_link_hdl(uint8_t type, uint8_t group, const struct hi3372_pcm_member *m,
                              uint16_t *gh, uint16_t *mh)
{
    assert(type == 0 && group == 4 && m->connection == 0x456 && m->member == 3);
    *gh = 11; *mh = HANDLE; return 0;
}
uint32_t sle_iso_set_data_path(uint8_t type, uint8_t group, const struct hi3372_pcm_member *m,
                               const struct native_path_config *c)
{
    uint16_t g, h; assert(!sle_iso_get_link_hdl(type, group, m, &g, &h));
    assert(c->path_id == 0 && c->direction < 2); return 0;
}
uint32_t sle_iso_remove_data_path(uint8_t type, uint8_t group, const struct hi3372_pcm_member *m,
                                  uint8_t dir)
{
    uint16_t g, h; assert(!sle_iso_get_link_hdl(type, group, m, &g, &h) && dir < 2); return 0;
}

static audio_result admit(void *u, const audio_as_channel_request *r)
{ (void)u; assert(r->generation == GEN); return AUDIO_OK; }

static void method(const uint8_t *p, size_t length)
{
    uint8_t reply[16]; uint16_t n = sizeof(reply);
    assert(!audio_as_owner_method(&owner, GEN, METHOD, 0, p, (uint16_t)length, reply, &n));
    assert(reply[0] == p[0] && reply[1] == p[1]);
    for (unsigned i = 0; i < p[1]; ++i) assert(reply[2*i+3] == 0);
}

static void configure(uint8_t ap, uint8_t media)
{
    uint8_t request[128] = {AUDIO_AS_CONFIGURE, 1, ap, 0, 0};
    size_t n;
    audio_pcm_format f = {16000,10000,320,16,1,1,1};
    audio_as_sle_qos q = {.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,
                          .set_id=1,.group_id=1};
    assert(!audio_as_encode_pcm_configuration(&f, &q, media, request+5, sizeof(request)-5, &n));
    request[3] = (uint8_t)n;
    method(request, n+5);
}

static bool offer(uint32_t gen, uint16_t seq, const uint8_t *pcm, uint16_t size)
{
    assert(gen == GEN && seq == 0x1234 && size == sizeof(copy));
    for (unsigned i = 0; i < size; ++i) assert(pcm[i] == (uint8_t)(i*3+11));
    ++deliveries; return true;
}

static unsigned replies;
static bool reply_error;
static uint8_t reply_status;
errcode_t bs_sle_ssaps_send_method_response(uint16_t dev, uint8_t srv, bs_sle_ssaps_send_rsp_t *r)
{
    assert(owner.dispatching && dev==DEVICE && srv==3 && r->request_id==0x123);
    assert(r->value_len==4 && !memcmp(r->value, (uint8_t[]){AUDIO_AS_START,1,2},3));
    reply_status=r->value[3];
    if (!reply_status) {
        struct hi3372_pcm_sdu_counts stats;
        assert(owner.inflight && !(owner.streaming & 2) && hi3372_pcm_sdu_counts(GEN,&stats));
        assert(audio_as_owner_source_started(&owner,GEN)==AUDIO_E_STATE);
    }
    ++replies;
    return reply_error ? 1 : 0;
}

int main(int argc, char **argv)
{
    const hi3372_pcm_handles handles = {.method=METHOD,.server=3,.control=9,.ap={14,15}};
    hi3372_pcm_config_route source = {.owner=&owner,.handles=&handles,.generation=GEN,
                                      .device=DEVICE,.direction=1};
    hi3372_pcm_config_route sink = source;
    sink.direction = 2;
    struct hi3372_pcm_path paths[2] = {{0}};
    const struct hi3372_pcm_link link = {{0x456,3},0,4};
    const struct hi3372_pcm_dli_codec cfg = {.format=0xfe}; /* test input only */
    assert(!audio_as_owner_open(&owner, GEN, METHOD, 320, 7, 9));
    assert(!audio_as_owner_channel_backend(&owner, GEN, admit, NULL));
    assert(!audio_as_owner_media_backend(&owner, GEN, 1));
    configure(1,7); configure(2,9);
    for (unsigned i=0;i<2;++i) {
        assert(hi3372_pcm_path_setup(&paths[i], GEN, &link, (enum hi3372_pcm_direction)i, &cfg));
        assert(hi3372_pcm_path_result(&paths[i], GEN, false, 4, 0, &link.id, i, 0)
               == HI3372_PATH_CONFIRMED);
    }
    const uint8_t open[] = {AUDIO_AS_OPEN,2,1,2}, start[] = {AUDIO_AS_START,1,2};
    audio_as_channel_request work;
    method(open, sizeof(open));
    assert(!audio_as_owner_channel_take(&owner,GEN,&work));
    assert(!audio_as_owner_channel_finish(&owner,GEN,work.epoch,AUDIO_OK)); /* fixture OPEN */
    assert(!hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320).accepted);
    /* A fixture supplies the peer source-ready decision, independent of AP2's local START. */
    assert(!audio_as_owner_source_started(&owner,GEN));
    if (argc==1) {
        method(start,sizeof(start));
        assert(hi3372_pcm_media_sink_start(&sink,GEN,owner.operation_epoch,true,&paths[1],offer) == AUDIO_E_STATE);
        assert(!audio_as_owner_channel_take(&owner,GEN,&work));
        assert(hi3372_pcm_media_sink_start(&sink,GEN,work.epoch-1,true,&paths[1],offer) == AUDIO_E_STALE);
        assert(hi3372_pcm_media_sink_start(&sink,GEN,work.epoch,true,&paths[0],offer) == AUDIO_E_STATE);
        assert(!hi3372_pcm_media_sink_start(&sink,GEN,work.epoch,true,&paths[1],offer));
        assert(!audio_as_owner_channel_finish(&owner,GEN,work.epoch,AUDIO_OK));
    } else {
        uint8_t body[]={AUDIO_AS_START,1,2};
        bs_sle_ssaps_req_call_method_cb_t call={.inst_id=9,.item_id=2,.request_id=0x123,
            .need_rsp=true,.length=3,.value=body};
        hi3372_pcm_config_receipt receipt={.request_id=0x456};
        #define START_REQ(g,a) hi3372_pcm_media_start_respond(&sink,g,DEVICE,3,a,&call,&paths[1],offer,&receipt)
        irq=true;
        assert(START_REQ(GEN,true)==AUDIO_E_CONTEXT);
        irq=false;
        assert(START_REQ(GEN,false)==AUDIO_E_SECURITY);
        assert(START_REQ(GEN-1,true)==AUDIO_E_STALE);
        call.inst_id=7;
        assert(START_REQ(GEN,true)==AUDIO_E_STALE);
        call.inst_id=9;
        body[2]=1;
        assert(START_REQ(GEN,true)==AUDIO_E_UNSUPPORTED);
        body[2]=2;
        --call.length;
        assert(START_REQ(GEN,true)==AUDIO_E_UNSUPPORTED);
        ++call.length;
        assert(!replies && !owner.queued && !owner.inflight && receipt.request_id==0x456);
        if (!strcmp(argv[1],"missing-rx")) {
            hi3372_pcm_path_cancel(&paths[1],GEN);
            assert(!START_REQ(GEN,true) && replies==1 && reply_status==12 && receipt.ap_result==12);
            assert(owner.streaming==1 && !owner.inflight && !hi3372_pcm_sdu_stop(GEN));
            return 0;
        }
        if (!strcmp(argv[1],"enqueue-fail")) {
            reply_error=true;
            assert(START_REQ(GEN,true)==AUDIO_E_RESOURCE && replies==1 && receipt.sdk_enqueue);
            assert(owner.streaming==1 && owner.channel_fault==AUDIO_E_RESOURCE && !owner.inflight);
            assert(hi3372_pcm_sdu_stop(GEN)); /* fenced, still owned */
            return 0;
        }
        assert(!strcmp(argv[1],"start"));
        assert(!START_REQ(GEN,true) && receipt.request_id==0x123 && !receipt.ap_result && replies==1);
        uint32_t epoch=owner.operation_epoch;
        assert(!START_REQ(GEN,true) && receipt.ap_result==12 && replies==2);
        assert(owner.operation_epoch==epoch && owner.streaming==3);
        #undef START_REQ
    }

    for (unsigned i=0;i<sizeof(src);++i) src[i]=(uint8_t)(i*3+11);
    irq = true;
    assert(hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320).admission == AUDIO_E_CONTEXT);
    irq = false;
    assert(hi3372_pcm_media_submit(&source, GEN, false, &paths[0], 0x1234, src, 320).admission == AUDIO_E_SECURITY);
    route_device = UINT16_MAX;
    assert(hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320).admission == AUDIO_E_STALE);
    route_device = DEVICE;
    capacity = 319;
    assert(hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320).admission == AUDIO_E_UNSUPPORTED);
    capacity = 320; credit = 0;
    assert(hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320).admission == AUDIO_E_NO_CREDIT);
    credit = 1;
    assert(hi3372_pcm_media_submit(&source, GEN, true, &paths[1], 0x1234, src, 320).admission == AUDIO_E_STATE);
    assert(!sends);
    native_reject = true;
    struct hi3372_pcm_tx_receipt r = hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320);
    assert(!r.accepted && r.admission == AUDIO_OK && r.sdk_status == 0x80006015 && sends == 1);
    native_reject = false;
    r = hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320);
    assert(r.accepted && r.admission == AUDIO_OK && r.sdk_status == 0 && sends == 2);
    memset(src,0xff,sizeof(src));
    /* Explicit fixture between the two SDK boundaries. No RF transport. */
    const uint8_t header[] = {0x48,1,0,0,0x39,1,0x44,1,0x34,0x12,0x40,1};
    memcpy(raw,header,sizeof(header)); memcpy(raw+sizeof(header),copy,sizeof(copy));
    __wrap_hci_tl_gle_recv_icb_data_proc(NULL,2,raw);
    assert(deliveries == 1 && frees == 1);

    const uint8_t stop[] = {AUDIO_AS_STOP,2,1,2};
    method(stop,sizeof(stop));
    assert(hi3372_pcm_media_submit(&source, GEN, true, &paths[0], 0x1234, src, 320).admission == AUDIO_E_STATE);
    assert(hi3372_pcm_sdu_stop(GEN) && hi3372_pcm_sdu_retired(GEN)); /* fixture quiescence */
    assert(!audio_as_owner_channel_take(&owner,GEN,&work));
    assert(!audio_as_owner_channel_finish(&owner,GEN,work.epoch,AUDIO_OK));
    assert(owner.associated == 3 && !owner.streaming);
    const uint8_t release[] = {AUDIO_AS_RELEASE,2,1,1,2,1};
    method(release,sizeof(release));
    assert(!audio_as_owner_channel_take(&owner,GEN,&work));
    for (unsigned i=0;i<2;++i) {
        assert(hi3372_pcm_path_remove(&paths[i],GEN));
        assert(hi3372_pcm_path_result(&paths[i],GEN,true,4,0,&link.id,i,0) == HI3372_PATH_CONFIRMED);
    }
    assert(!audio_as_owner_channel_finish(&owner,GEN,work.epoch,AUDIO_OK));
    assert(!audio_as_owner_close(&owner) && sends == 2);
    puts("Hi3372 AS control, DLI submit and task RX passed with SDK/transport fixtures");
}
