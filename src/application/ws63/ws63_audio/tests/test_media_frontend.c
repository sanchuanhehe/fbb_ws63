#define WS63_TEST_UPDATE_FRONTEND 1
#define WS63_TEST_MEDIA_INSTALL 1
#define WS63_TEST_MEDIA_FRONTEND 1
#define main retained_empty_frontend_models
#include "test_update_install.c"
#undef main
#include "media_install_stubs.h"
#include "audio_internal.h"
#include "receive_budget_fixture.h"
static audio_context context;
static unsigned submit_views;
static unsigned returned_callbacks;
static uintptr_t core_lock(void *u) { (void)u;return 0; }
static void core_unlock(void *u,uintptr_t key) { (void)u;(void)key; }
static int core_isr(void *u) { (void)u;return (int)irq; }
static void modeled_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;(void)h;(void)p;(void)i;++returned_callbacks; }
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static uint64_t core_now(void *u) { (void)u;return now; }
#endif
static void media_frontend_setup(void)
{
    context=(audio_context){.state=AUDIO_STREAMING,.generation=21};
    context.backend.lock=core_lock;context.backend.unlock=core_unlock;
    context.backend.in_isr=core_isr;
    context.callbacks.receive=modeled_receive;
    service.media_context=&context;service.media_enabled=service.receiving=service.transmitting=1;
    service.stream_generation=21;service.rx_epoch=1;service.rx.timed=1;
    service.timing.tx_accepted=service.rx.stats.delivered=5;
}
static void media_frontend_group(uint64_t group)
{
    audio_periodic_slot *p=&service.rx.slots[0];p->group=group;p->active=0;service.rx.busy=1;
    audio_rx_info info=frame_info((uint16_t)p->group,now-10u,now);
    /* Controlled completed-consumer boundary; real callback routing has its
     * independent actual service model and final firmware link audit. */
    context.rx[0]=(audio_rx_slot){.state=1,.info=info};
    service.update.formal_valid=0;
    ws63_service_update_delivered(&service,(audio_stream_handle){21,2},p->bytes,&info);
    assert(!service.update.formal_valid); /* Host/core acceptance is not return */
    context.rx[0].state=2; /* completed consumer is an explicit MODEL boundary */
    ws63_service_update_delivered(&service,(audio_stream_handle){21,2},p->bytes,&info);
    assert(service.update.formal_valid);
    service.rx.busy=0;++service.timing.tx_accepted;++service.rx.stats.delivered;
}
static void media_frontend_frame(void)
{ media_frontend_group(service.update.record[service.update.used-1u].origin); }
static void first_retired(void)
{
    frontend_setup(0);radio_read_delay=release_delay=0;
    for(unsigned n=0;n<100 && !service.update.radio_wait;n++) {
        assert(ws63_service_update_poll(&service,0)==AUDIO_OK);
        if(m.core.sent && !m.core.acked) {
            assert(audio_iob_update_on_event(&m.core,9,7,m.core.sequence,AUDIO_UPDATE_TX_ACK,
                m.core.tx_opcode,NULL,now,m.core.deadline_us)==AUDIO_OK);
            m.select.control_acked=1;
        }
        if(published && !programmed.verified) {
            media_frontend_group(programmed.last_old_group+1u);native_finish();
        }
    }
    assert(service.update.used==1 && service.update.radio_wait && !service.update.formal_valid);
    assert(ws63_service_update_quiet(&service) && !m.core.active && !m.core.finished);
}
static void retirement_boundaries(void)
{
    first_retired();ws63_service_update_record *v=&service.update.record[0];
    assert(now==v->completed_us && now==v->barrier_us);
    /* Same-us pre-barrier callbacks were discarded; a subsequent actual
     * borrowed consumer at that same timestamp is accepted, without delaying
     * the media or sliding either timeline. */
    ++radio_valid;assert(ws63_service_update_poll(&service,0)==AUDIO_OK && service.update.radio_wait);
    media_frontend_frame();assert(service.update.formal_us==v->barrier_us);
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && !service.update.radio_wait);
    assert(v->formal_us==v->barrier_us && v->radio_us==v->formal_us);
    first_retired();media_frontend_frame();++radio_valid;
    uint64_t deadline=service.update.deadline_us;
    /* A read entered before the deadline but completed at it cannot publish
     * continuation or roll a new two-second budget forward. */
    radio_read_delay=deadline-now;
    assert(ws63_service_update_poll(&service,0)==AUDIO_E_TIMEOUT);
    assert(service.update.radio_wait && !service.update.done && !service.update.record[0].radio_us);
    assert(service.update.deadline_us==deadline && service.needs_parent_close && ws63_service_update_quiet(&service));
    first_retired();media_frontend_frame();++radio_valid;
    now=v->completed_us-1u;
    assert(ws63_service_update_poll(&service,0)==AUDIO_E_DATA && service.needs_parent_close);
    assert(!service.update.record[0].radio_us && ws63_service_update_quiet(&service));
}
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
static void deferred_BODY_return(void)
{
    first_retired();ws63_service_update_record *v=&service.update.record[0];
    memset(context.rx,0,sizeof(context.rx)); /* earlier native-consumer fixture */
    context.format=audio_pcm_default_format();context.backend.now_us=core_now;
    context.backend.capabilities=AUDIO_BACKEND_REQUIRED|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    audio_stream_handle h={21,2};audio_periodic_slot *p=&service.rx.slots[0];
    p->group=v->origin;p->active=0;service.rx.busy=1;
    audio_rx_info info=frame_info((uint16_t)p->group,now-10u,now);
    info.delivery.observed_us=now;
    audio_result admitted=audio_backend_receive(&context,h,p->bytes,&info);
    if(admitted!=AUDIO_OK)fprintf(stderr,"BODY deferred fixture ingress=%d state=%u format=%u now=%llu invalid=%llu late=%llu duplicate=%llu\n",
        admitted,(unsigned)context.state,context.format.sdu_bytes,(unsigned long long)now,
        (unsigned long long)context.stats.rx_invalid,(unsigned long long)context.stats.rx_late,(unsigned long long)context.stats.rx_duplicate);
    assert(admitted==AUDIO_OK);
    ws63_service_update_delivered(&service,h,p->bytes,&info);
    assert(!service.update.formal_valid);service.rx.busy=0;
    ++radio_valid;
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && service.update.radio_wait && !service.update.formal_valid);
    unsigned before=returned_callbacks;
    assert(audio_poll(&context)==AUDIO_OK && returned_callbacks==before+1u);
    assert(audio_backend_rx_returned(&context,h,&info)==AUDIO_OK);
    now+=5; /* query is an upper observation bound, not exact callback time */
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && !service.update.radio_wait);
    assert(v->formal_group==p->group && v->formal_queued_us==v->barrier_us && v->formal_us==now &&
        v->formal_queued_us<v->formal_us && !service.update.formal_pending.valid);
}
#endif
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
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
audio_result ws63_service_timing_submit_periodic_cutover(ws63_service_timing *s,uint16_t acb,
    const audio_iob_collect_cutover *t,unsigned first,ws63_service_tx *owner,const ws63_service_tx_sdu *r)
{
    assert(owner==&service.tx_sdus && r->geometry.max_sdu_bytes==320 && r->parent==9 && r->handle==4);
    return ws63_service_timing_submit_cutover(s,acb,r->handle,r->parent,t,first,r->generation,r->ticket,
        r->data,r->length,r->generated_us,r->deadline_us);
}
audio_result ws63_service_timing_submit_periodic(ws63_service_timing *s,uint16_t acb,
    const audio_iob_wire *w,unsigned first,uint64_t origin,ws63_service_tx *owner,const ws63_service_tx_sdu *r)
{
    assert(owner==&service.tx_sdus && r->geometry.max_sdu_bytes==320);
    return ws63_service_timing_submit(s,acb,r->handle,r->parent,w,first,origin,r->generation,r->ticket,
        r->data,r->length,r->generated_us,r->deadline_us);
}
#endif
int main(void)
{
    media_test=1;old_tx_pending=old_rx_pending=later_copies=0;
    for(unsigned side=0;side<2;side++)frontend_normal(side);
    retirement_boundaries();
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    deferred_BODY_return();
#endif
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
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    ws63_service_tx_sdu body={.geometry={320,320},.data=pcm,.generated_us=now-10,.deadline_us=now+1000,
        .parent=9,.generation=21,.ticket=5,.part_ticket={5,0},.handle=4,.length=320};
    assert(ws63_service_update_submit_periodic(&service,&body)==AUDIO_E_NO_CREDIT && submit_views==2);
    ++body.generation;
    assert(ws63_service_update_submit_periodic(&service,&body)==AUDIO_E_STALE && submit_views==2);
    --body.generation;++service.rx_epoch;
    assert(ws63_service_update_submit_periodic(&service,&body)==AUDIO_E_STALE && submit_views==2);
    --service.rx_epoch;
#endif
    /* An already accepted public STOP must fail the real START resource
     * guard even before the service has queued/taken its STOP operation. */
    assert(ws63_service_update_poll(&service,0)==AUDIO_OK && published);
    context.state=AUDIO_STOPPING;native_finish();assert(programmed.fault==AUDIO_E_STATE);
    assert(!prints && !service.owner->queued && !service.owner->inflight);
    puts("Actual media frontend/installer MODEL: two normal jobs per role, exact callback-slot group, no EMPTY drain, STOP-before-dispatch guard; native/consumer boundaries modeled");return 0;
}
