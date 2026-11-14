#define WS63_TEST_UPDATE_FRONTEND 1
#define WS63_TEST_MEDIA_INSTALL 1
#define WS63_TEST_MEDIA_FRONTEND 1
#define main retained_empty_frontend_models
#include "test_update_install.c"
#undef main
#include "media_install_stubs.h"
#include "audio_internal.h"
static audio_context context;
static unsigned submit_views;
static uintptr_t core_lock(void *u) { (void)u;return 0; }
static void core_unlock(void *u,uintptr_t key) { (void)u;(void)key; }
static void media_frontend_setup(void)
{
    context=(audio_context){.state=AUDIO_STREAMING,.generation=21};
    context.backend.lock=core_lock;context.backend.unlock=core_unlock;
    service.media_context=&context;service.media_enabled=service.receiving=service.transmitting=1;
    service.stream_generation=21;service.rx_epoch=1;service.rx.timed=1;
    service.timing.tx_accepted=service.rx.stats.delivered=5;
}
static void media_frontend_frame(void)
{
    ws63_service_update_record *v=&service.update.record[service.update.used-1u];
    audio_periodic_slot *p=&service.rx.slots[0];p->group=v->origin;p->active=0;service.rx.busy=1;
    audio_rx_info info={.sequence=(uint16_t)p->group,.length=320,.status=AUDIO_RX_VALID};
    /* Controlled completed-consumer boundary; real callback routing has its
     * independent actual service model and final firmware link audit. */
    ws63_service_update_delivered(&service,(audio_stream_handle){21,2},p->bytes,&info);
    service.rx.busy=0;++service.timing.tx_accepted;++service.rx.stats.delivered;
}
audio_result ws63_service_timing_submit(ws63_service_timing *s,uint16_t acb,uint16_t h,uint32_t g,
    const audio_iob_wire *w,unsigned first,uint64_t origin,uint32_t stream,uint32_t ticket,
    const uint8_t *pcm,uint16_t length,uint64_t generated,uint64_t deadline)
{
    (void)first;(void)origin;(void)ticket;(void)pcm;(void)length;(void)generated;(void)deadline;
    assert(s==&service.timing && acb==1 && h==4 && g==9 && stream==21 && w==&channel.wire);
    return AUDIO_E_NO_CREDIT;
}
audio_result ws63_service_timing_submit_cutover(ws63_service_timing *s,uint16_t acb,uint16_t h,uint32_t g,
    const audio_iob_collect_cutover *t,unsigned first,uint32_t stream,uint32_t ticket,
    const uint8_t *pcm,uint16_t length,uint64_t generated,uint64_t deadline)
{
    (void)first;(void)ticket;(void)pcm;(void)length;(void)generated;(void)deadline;
    assert(s==&service.timing && acb==1 && h==4 && g==9 && stream==21 &&
        t->new_origin>t->old_origin && t->before==&channel.wire && t->after==&m.core.prepared.establish);
    ++submit_views;return AUDIO_E_NO_CREDIT;
}
int main(void)
{
    media_test=1;old_tx_pending=old_rx_pending=later_copies=0;
    for(unsigned side=0;side<2;side++)frontend_normal(side);
    deferred_ingress();
    frontend_setup(0);assert(ws63_service_update_poll(&service,0)==AUDIO_OK && m.bound);
    for(unsigned n=0;n<30 && !m.core.armed;n++) {
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
        if(m.core.sent && !m.core.acked) {
            assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,m.core.tx_opcode,NULL,++now,m.core.deadline_us)==AUDIO_OK);
            m.select.control_acked=1;
        }
    }
    assert(m.core.armed && !rx_held && !tx_held && epoch==1);
    uint8_t pcm[320]={0};
    assert(ws63_service_update_submit(&service,21,5,pcm,320,now-10,now+1000)==AUDIO_E_NO_CREDIT && submit_views==1);
    /* An already accepted public STOP must fail the real START resource
     * guard even before the service has queued/taken its STOP operation. */
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && published);
    context.state=AUDIO_STOPPING;native_finish();assert(programmed.fault==AUDIO_E_STATE);
    assert(!prints && !service.owner->queued && !service.owner->inflight);
    puts("Actual media frontend/installer MODEL: two normal jobs per role, exact callback-slot group, no EMPTY drain, STOP-before-dispatch guard; native/consumer boundaries modeled");return 0;
}
