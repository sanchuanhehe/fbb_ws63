#define main legacy_audio_main
#include "test_audio.c"
#undef main
#include "ws63_audio_periodic.h"
#include "receive_budget_fixture.h"

typedef struct {
    fixture f;
    audio_periodic_rx rx;
    audio_rx_info observed;
    uint64_t query_delay,bridge_delay;
    unsigned queries,bridges,stop_before_ingress,query_fault;
    audio_result query_result,ingress_result;
} pipeline;
static pipeline p;
static audio_result task_clock(void *u,uint64_t *out)
{ pipeline *x=u;assert(!x->f.irq);if(x->query_fault==2 && x->queries)return AUDIO_E_DATA;
  *out=x->f.time;return AUDIO_OK; }
static audio_result query(void *u,audio_stream_handle h,uint16_t seq,
    const audio_delivery_projection *projection,audio_periodic_late_grant *out)
{
    pipeline *x=u;assert(!x->f.irq);++x->queries;
    assert(audio_periodic_stop(&x->rx)==AUDIO_E_CONTEXT);
    audio_playout_window w;
    audio_result r=audio_backend_playout_window(&x->f.core,h,projection->schedule_epoch,seq,1000,100,&w);
    x->query_result=r;
    if(r==AUDIO_OK)*out=(audio_periodic_late_grant){.observed_us=w.observed_us,.play_us=w.play_us,
        .response_us=w.response_us,.clock_error_us=w.clock_error_us};
    if(x->query_fault==1)return AUDIO_E_DATA;
    if(x->query_fault==3)++out->observed_us; /* unknown future clock */
    if(x->query_fault==4)--x->f.time; /* backwards clock at fresh check */
    /* Injection after the real read-only query: model a task being preempted
     * before the assembler rechecks. This is not a production callback action. */
    x->f.time+=x->query_delay;return r;
}
static void bridge(void *u,audio_stream_handle h,const uint8_t *pcm,const audio_rx_info *info)
{
    pipeline *x=u;assert(!x->f.irq);++x->bridges;x->observed=*info;
    assert(audio_periodic_stop(&x->rx)==AUDIO_E_CONTEXT);
    /* Separately model preemption/cancel between assembly and public ingress. */
    x->f.time+=x->bridge_delay;
    if(x->stop_before_ingress)assert(audio_request(&x->f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    x->ingress_result=audio_backend_receive(&x->f.core,h,pcm,info);
}
static void setup(int enabled,int anchor,uint16_t pdu)
{
    memset(&p,0,sizeof(p));init(&p.f,2);
    p.f.core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    if(enabled)p.f.core.backend.capabilities|=AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
    start(&p.f,10000);
    if(anchor) {
        uint8_t pcm[320]={0};audio_rx_info first=frame_info(0,1000000,1008000);p.f.time=1010000;
        assert(audio_backend_receive(&p.f.core,rx_handle(&p.f),pcm,&first)==AUDIO_OK);
        assert(audio_poll(&p.f.core)==AUDIO_OK && p.f.received==1 && p.f.core.next_playout==1060000);
    } else p.f.time=1010000;
    audio_callbacks cb={.receive=bridge,.user=&p};
    audio_result r=enabled?audio_periodic_init_late_budgeted(&p.rx,rx_handle(&p.f),320,pdu,&cb,
        task_clock,&p,60000,query,&p):audio_periodic_init_budgeted(&p.rx,rx_handle(&p.f),320,pdu,&cb,task_clock,&p,60000);
    assert(r==AUDIO_OK);
}
static audio_result push(uint64_t counter,const uint8_t *pcm,uint16_t length,uint64_t due)
{
    audio_delivery_projection projection={.earliest_us=due-10,.latest_us=due,
        .protocol_tick=280,.mapping_sequence=9,.schedule_epoch=3,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
    return audio_periodic_push_projected(&p.rx,rx_handle(&p.f).generation,counter,pcm,length,due,due+2000,&projection);
}
static void finish(void)
{
    assert(audio_periodic_stop(&p.rx)==AUDIO_OK && !p.rx.stats.used);
    if(p.f.core.state!=AUDIO_STOPPING)assert(audio_request_stop(&p.f.core,AUDIO_STOP_CANCEL)==AUDIO_OK);
    else p.f.time=p.f.core.operation_deadline-1; /* existing pending drain expires its tail; native STOP remains on time */
    assert(audio_poll(&p.f.core)==AUDIO_OK && !p.f.core.stats.rx_used && p.f.core.stats.credits==2);
    op(&p.f,AUDIO_RELEASE,NULL);
}
static void actual_pipeline(void)
{
    uint8_t pcm[320];for(unsigned n=0;n<sizeof(pcm);n++)pcm[n]=(uint8_t)(n*37u+9u);
    for(unsigned mode=0;mode<8;mode++) {
        setup(mode!=0,1,327);
        assert(push(1,pcm,sizeof(pcm),1018000)==AUDIO_OK);
        p.f.time=1020000; /* exactly original cutoff, which remains observable */
        if(mode==2)p.query_delay=48900; /* fresh check at admit-before */
        if(mode==3)p.bridge_delay=48900; /* public ingress at admit-before */
        if(mode==6)p.stop_before_ingress=1;
        if(mode==7)p.query_delay=100; /* still fits; cost must remain observable */
        assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && p.bridges==1);
        assert(p.rx.timing.late==1 && p.rx.causes.dispatch_late==1 && !p.rx.causes.dispatch_valid &&
            p.rx.timing.dispatch_deviation.cutoff==1 && p.observed.delivery.reason==AUDIO_DELIVERY_HOST_LATE &&
            p.observed.delivery.observed_us==p.observed.delivery.deadline_us+(mode==7?100u:0u) && p.observed.reference_us==0 &&
            p.observed.time_quality==AUDIO_TIME_LOCAL);
        assert(p.rx.timing.failure[0].observed==p.observed.delivery.deadline_us &&
            p.rx.timing.sample[0].observed==p.observed.delivery.observed_us);
        if(mode==0 || mode==2) {
            assert(p.observed.status==AUDIO_RX_LOST && p.observed.delivery.version==AUDIO_RX_RECEIVE_BUDGET_VERSION &&
                p.ingress_result==AUDIO_E_DATA && !p.rx.stats.delivered && p.rx.stats.expired==1);
            assert(mode==0?(!p.queries && !p.rx.timing.late_checked):
                (p.queries==1 && p.rx.timing.late_budget==1 && !p.rx.timing.late_kept));
        } else {
            assert(p.observed.status==AUDIO_RX_VALID && p.observed.delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION &&
                p.observed.delivery.playout.play_us==1070000 && p.observed.delivery.playout.response_us==1000 &&
                p.rx.stats.delivered==1 && !p.rx.stats.expired && p.rx.timing.late_kept==1);
            assert(p.ingress_result==(mode==3?AUDIO_E_TIMEOUT:mode==6?AUDIO_E_STATE:AUDIO_OK));
        }
        if(mode==4)p.f.rx_delay_us=60000; /* real formal callback blocks owner */
        if(mode==5)p.f.time=1068900; /* copied, but formal dispatch now too late */
        assert(audio_poll(&p.f.core)==AUDIO_OK);
        unsigned delivered=(mode==1 || mode==4 || mode==7)?2u:1u;
        assert(p.f.received==delivered);
        assert(p.f.core.stats.late_complete_accepted==((mode==1 || mode==4 || mode==5 || mode==7)?1u:0u));
        assert(p.f.core.stats.late_complete_dispatched==((mode==1 || mode==4 || mode==7)?1u:0u));
        if(mode==1 || mode==4 || mode==7)assert(!memcmp(p.f.copied,pcm,sizeof(pcm)) &&
            p.f.last_delivery.reason==AUDIO_DELIVERY_HOST_LATE && p.f.last_delivery.version==AUDIO_RX_LATE_COMPLETE_VERSION);
        if(mode==3)assert(p.f.core.stats.late_complete_expired==1);
        if(mode==5)assert(p.f.core.stats.late_complete_refused_before==1 &&
            p.f.core.stats.late_complete_budget_before==1 && p.f.core.stats.rx_expire_before==1);
        if(mode==4) {
            assert(p.f.core.next_playout==1090000 && p.f.core.stats.consumer_skipped==2 &&
                !p.f.consumed && p.f.core.stats.rx_expire_after==2 && p.f.zeros==1);
        } else if(mode!=6) {
            if(p.f.time<1060000){p.f.time=1060000;assert(audio_poll(&p.f.core)==AUDIO_OK);}
            p.f.time=1070000;assert(audio_poll(&p.f.core)==AUDIO_OK);
            assert(p.f.consumed==((mode==1 || mode==7)?2u:1u) && p.f.zeros==((mode==1 || mode==7)?0u:1u) &&
                p.f.core.next_playout==1080000);
        }
        finish();
        const audio_stats *s=&p.f.core.stats;
        assert(s->late_complete_accepted==s->late_complete_dispatched+s->late_complete_cancel_before+s->late_complete_expire_before);
        assert(s->late_complete_dispatched==s->late_complete_sink_selected+s->late_complete_cancel_after+s->late_complete_expire_after);
        assert(s->late_complete_sink_returned==s->late_complete_sink_selected);
        if(mode==4)assert(s->late_complete_expire_after==1 && !s->late_complete_sink_returned);
    }
}
static void late_copy_retirement(void)
{
    uint8_t pcm[320]={0};
    for(unsigned mode=0;mode<3;mode++) {
        setup(1,1,327);assert(push(1,pcm,sizeof(pcm),1018000)==AUDIO_OK);
        p.f.time=1020000;assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && p.ingress_result==AUDIO_OK);
        if(mode)assert(audio_poll(&p.f.core)==AUDIO_OK && p.f.core.stats.late_complete_dispatched==1);
        if(mode==2) {
            p.f.core.callbacks.consume=NULL;p.f.time=1070000;assert(audio_poll(&p.f.core)==AUDIO_OK);
            assert(p.f.core.stats.late_complete_sink_selected==1 && !p.f.core.stats.late_complete_sink_returned);
        }
        finish();
        assert(p.f.core.stats.late_complete_cancel_before==(mode==0?1u:0u));
        assert(p.f.core.stats.late_complete_cancel_after==(mode==1?1u:0u));
        assert(p.f.core.stats.late_complete_dispatched==p.f.core.stats.late_complete_sink_selected+
            p.f.core.stats.late_complete_cancel_after+p.f.core.stats.late_complete_expire_after);
    }
}
static void refuse_noneligible(void)
{
    uint8_t pcm[320]={0};
    setup(1,0,327);assert(push(1,pcm,sizeof(pcm),1018000)==AUDIO_OK);p.f.time=1020000;
    assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && p.query_result==AUDIO_E_BUSY &&
        p.rx.timing.late_unavailable==1 && p.observed.status==AUDIO_RX_LOST && !p.f.core.have_playout);finish();
    setup(1,1,160);assert(push(2,pcm,160,1018000)==AUDIO_OK);p.f.time=1020000;
    assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && !p.queries && p.rx.causes.dispatch_incomplete==1 &&
        p.observed.status==AUDIO_RX_LOST && p.observed.delivery.reason==AUDIO_DELIVERY_INCOMPLETE);finish();
    setup(1,1,160);assert(push(2,pcm,160,1018000)==AUDIO_OK);pcm[0]=1;
    assert(push(2,pcm,160,1018000)==AUDIO_E_DATA);p.f.time=1020000;
    assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && !p.queries &&
        p.observed.delivery.assembly_status==AUDIO_RX_INVALID && p.observed.status==AUDIO_RX_LOST);finish();
    setup(1,1,327);p.f.time=1018000;
    assert(push(1,pcm,sizeof(pcm),1018000)==AUDIO_E_TIMEOUT && !p.rx.stats.used && !p.queries &&
        p.rx.causes.push_late==1);finish();
}
static void grant_does_not_reserve_pool(void)
{
    setup(1,1,327);uint8_t pcm[320]={0};audio_stream_handle h=rx_handle(&p.f);
    for(uint16_t seq=1;seq<AUDIO_RX_SLOTS;seq++) {
        uint64_t offset=(uint64_t)seq*10000u;audio_rx_info i=frame_info(seq,1000000+offset,1008000+offset);
        p.f.time=1010000+offset;assert(audio_backend_receive(&p.f.core,h,pcm,&i)==AUDIO_OK);
    }
    assert(p.f.core.stats.rx_used==AUDIO_RX_SLOTS);
    assert(push(AUDIO_RX_SLOTS,pcm,sizeof(pcm),1008000+(uint64_t)AUDIO_RX_SLOTS*10000u)==AUDIO_OK);
    p.f.time=1010000+(uint64_t)AUDIO_RX_SLOTS*10000u;
    assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && p.rx.timing.late_kept==1 &&
        p.ingress_result==AUDIO_E_QUEUE_FULL && !p.f.core.stats.late_complete_accepted &&
        p.f.core.stats.rx_used==AUDIO_RX_SLOTS && p.f.received==1);
    finish();
}
static void unknown_query_retains_storage(void)
{
    uint8_t pcm[320]={0};
    for(unsigned fault=1;fault<=4;fault++) {
        setup(1,1,327);assert(push(1,pcm,sizeof(pcm),1018000)==AUDIO_OK);
        p.f.time=1020000;p.query_fault=fault;
        assert(audio_periodic_poll_timed(&p.rx)==AUDIO_E_DATA && p.rx.stats.used==1 &&
            p.rx.timing.late_checked==1 && p.rx.timing.late_errors==1 && !p.rx.timing.late_kept &&
            !p.rx.causes.dispatches && !p.bridges && p.f.received==1);
        assert(p.rx.timing.failures==1 && p.rx.timing.failure[0].kind==AUDIO_PERIODIC_LATE_QUERY_ERROR &&
            p.rx.timing.failure[0].observed==p.rx.timing.failure[0].deadline &&
            p.rx.timing.failure[0].status==AUDIO_RX_VALID && !p.rx.timing.late);
        if(fault==2)assert(p.rx.timing.clock_errors==1);
        if(fault==4)assert(p.rx.timing.clock_backwards==1);
        p.query_fault=0;if(fault==4)++p.f.time;
        finish();assert(p.rx.stats.cancelled==1);
    }
}
static void malformed_or_unapproved_metadata(void)
{
    uint8_t pcm[320]={0};setup(1,1,327);audio_stream_handle h=rx_handle(&p.f);
    audio_rx_info valid=frame_info(1,1010000,1018000);
    valid.delivery.version=AUDIO_RX_LATE_COMPLETE_VERSION;valid.delivery.reason=AUDIO_DELIVERY_HOST_LATE;
    valid.delivery.observed_us=valid.delivery.deadline_us;
    valid.delivery.playout.play_us=1070000;valid.delivery.playout.response_us=1000;valid.delivery.playout.clock_error_us=100;
    p.f.time=1020000;
    for(unsigned n=0;n<13;n++) {
        audio_rx_info bad=valid;audio_result expected=AUDIO_E_DATA;
        switch(n) {
        case 0:bad.delivery.version=AUDIO_RX_RECEIVE_BUDGET_VERSION;break;
        case 1:bad.delivery.reason=AUDIO_DELIVERY_VALID;break;
        case 2:bad.delivery.assembly_status=AUDIO_RX_INVALID;break;
        case 3:bad.delivery.completion_valid=0;break;
        case 4:++bad.delivery.projection.schedule_epoch;break;
        case 5:++bad.delivery.projection.latest_us;break;
        case 6:bad.delivery.projection.mapping_sequence=0;break;
        case 7:++bad.delivery.playout.play_us;break; /* stale phase cannot extend */
        case 8:bad.delivery.playout.play_us=p.f.time;expected=AUDIO_E_TIMEOUT;break;
        case 9:bad.delivery.playout.response_us=UINT32_MAX;expected=AUDIO_E_TIMEOUT;break;
        case 10:--bad.delivery.observed_us;break;
        case 11:++bad.delivery.observed_us;break;
        default:bad.delivery.deadline_us=bad.delivery.target_us;break;
        }
        assert(audio_backend_receive(&p.f.core,h,pcm,&bad)==expected && p.f.core.stats.rx_used==1 &&
            p.f.core.next_playout==1060000 && p.f.received==1 && !p.f.core.stats.late_complete_accepted);
    }
    p.f.core.backend.capabilities^=AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
    assert(audio_backend_receive(&p.f.core,h,pcm,&valid)==AUDIO_E_UNSUPPORTED);
    p.f.core.backend.capabilities|=AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
    p.f.irq=1;assert(audio_backend_receive(&p.f.core,h,pcm,&valid)==AUDIO_E_CONTEXT);p.f.irq=0;
    audio_receive_clock clock=p.f.core.receive_clock,before=clock;uint64_t due=9;
    assert(audio_receive_clock_begin(&clock,&valid,10000,p.f.time,&due)==AUDIO_E_STATE &&
        due==9 && !memcmp(&clock,&before,sizeof(clock)));
    finish();
    setup(1,0,327);p.f.time=1020000;
    assert(audio_backend_receive(&p.f.core,rx_handle(&p.f),pcm,&valid)==AUDIO_E_DATA && !p.f.core.have_playout);finish();
}
static void changed_axis_is_not_inferred_air_loss(void)
{
    setup(1,1,327);uint8_t pcm[320]={0};assert(push(1,pcm,sizeof(pcm),1018000)==AUDIO_OK);
    p.f.time=1020000;assert(audio_periodic_poll_timed(&p.rx)==AUDIO_OK && p.ingress_result==AUDIO_OK);
    /* Model a later phase update, not a new RF schedule or r1 change. The old
     * private window is no lease. Its mismatch is not proven budget exhaustion. */
    --p.f.core.next_playout;
    assert(audio_poll(&p.f.core)==AUDIO_OK && p.f.received==1 &&
        p.f.core.stats.late_complete_refused_before==1 && !p.f.core.stats.late_complete_budget_before &&
        p.f.core.next_playout==1059999);
    finish();
}
int main(void)
{
    late_copy_retirement();
    /* A policy bit alone cannot enable content retention on an arrival clock. */
    init(&p.f,2);audio_backend backend=p.f.core.backend;audio_context virgin;
    memset(&virgin,0x5a,sizeof(virgin));backend.capabilities|=AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT;
    assert(audio_core_init(&virgin,&backend,&p.f.core.callbacks)==AUDIO_E_UNSUPPORTED);
    for(size_t n=0;n<sizeof(virgin);n++)assert(((const uint8_t *)&virgin)[n]==0x5a);
    backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    assert(audio_core_init(&virgin,&backend,&p.f.core.callbacks)==AUDIO_OK);
    actual_pipeline();refuse_noneligible();grant_does_not_reserve_pool();
    unknown_query_retains_storage();malformed_or_unapproved_metadata();
    changed_axis_is_not_inferred_air_loss();
    puts("Complete-late policy MODEL PASS: formal content, protocol deviation, playout and ownership stay separate");return 0;
}
