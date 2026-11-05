#define main legacy_audio_main
#include "test_audio.c"
#undef main
#include "ws63_audio_periodic.h"
static audio_rx_info frame_info(uint16_t seq,uint64_t complete,uint64_t target)
{
    audio_rx_info i={.sequence=seq,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL,
        .delivery={.version=AUDIO_RX_RECEIVE_BUDGET_VERSION,.reason=AUDIO_DELIVERY_VALID,
            .assembly_status=AUDIO_RX_VALID,.target_us=target,.deadline_us=target+2000,
            .observed_us=target+500,.completion_valid=1,.complete_before_us=complete,
            .complete_after_us=complete+10,.receive_buffer_us=60000,
            .projection={.earliest_us=target-10,.latest_us=target,.protocol_tick=200,
                .mapping_sequence=8,.schedule_epoch=3,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION}}};
    return i;
}
static void core_budget_axis(void)
{
    fixture f;init(&f,2);f.core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    start(&f,10000);audio_stream_handle h=rx_handle(&f);uint8_t pcm[320]={0};
    audio_rx_info first=frame_info(65534,1000000,1008000);f.time=1010000;
    assert(audio_backend_receive(&f.core,h,pcm,&first)==AUDIO_OK && f.core.next_playout==1060000);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1 && !f.core.stats.latency_verified);
    audio_rx_info second=frame_info(65535,1010000,1018000);f.time=1029500;
    assert(audio_backend_receive(&f.core,h,pcm,&second)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==2 && f.core.next_playout==1060000);
    f.time=1060000;assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1 && f.core.next_playout==1070000);
    /* A slow Host cannot rebase the next frames to arrival+60ms. */
    audio_rx_info late=frame_info(0,1020000,1028000);f.time=1090000;
    assert(audio_backend_receive(&f.core,h,pcm,&late)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==2 && f.core.stats.rx_expire_before==1 &&
        f.core.next_playout==1100000 && f.core.stats.consumer_skipped==2);
    assert(audio_backend_radio(&f.core,h.generation,1)==AUDIO_OK && !f.core.receive_clock.valid);
    assert(audio_backend_radio(&f.core,h.generation,0)==AUDIO_OK);
    audio_rx_info fresh=frame_info(200,1090500,1098500);f.time=1099500;
    assert(audio_backend_receive(&f.core,h,pcm,&fresh)==AUDIO_OK && f.core.rebuffer_due==1150500);
    assert(audio_poll(&f.core)==AUDIO_OK);
    f.time=1150500;assert(audio_poll(&f.core)==AUDIO_OK && f.core.next_sequence==201 &&
        f.core.next_playout==1160500 && f.core.stats.receive_budget_anchors==2);
    op(&f,AUDIO_STOP,NULL);assert(!f.core.receive_clock.valid && !f.core.stats.rx_used && f.core.stats.credits==2);
    op(&f,AUDIO_START,NULL);h=rx_handle(&f);
    audio_rx_info old={.sequence=1,.length=320,.status=AUDIO_RX_VALID};
    assert(audio_backend_receive(&f.core,h,pcm,&old)==AUDIO_E_DATA && !f.core.have_playout);
    audio_rx_info exhausted=frame_info(1,f.time-70000,f.time-1000);
    exhausted.delivery.observed_us=f.time;
    assert(audio_backend_receive(&f.core,h,pcm,&exhausted)==AUDIO_E_TIMEOUT &&
        !f.core.have_playout && f.core.stats.receive_budget_expired==1);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
static uint64_t consume_delay;
static unsigned backwards_consume;
static void observed_consume(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    consumed(u,p,n,seq,due,missing);
    fixture *f=u;
    if(backwards_consume)--f->time;else f->time+=consume_delay;
}
static void callback_return_budget(void)
{
    for(unsigned mode=0;mode<4;mode++) {
        fixture f;init(&f,2);f.core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
        f.core.callbacks.consume=mode==2?NULL:observed_consume;
        consume_delay=mode==1?25000:4000;backwards_consume=mode==3;
        start(&f,10000);audio_stream_handle h=rx_handle(&f);uint8_t pcm[320]={0};
        audio_rx_info info=frame_info(65535,1000000,1008000);f.time=1010000;
        assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
        f.time=1060000;if(!mode)f.stop_in_sink=1;
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.consumed==1 && !f.core.stats.rx_used);
        assert(f.core.stats.receive_cache_samples==1 && f.core.stats.receive_cache_max_us==60000);
        if(mode<2) {
            assert(f.core.stats.consume_return_samples==1 && !f.core.stats.consume_return_invalid);
            assert(f.core.stats.consume_return_cache_max_us==60000+consume_delay &&
                f.core.stats.consume_callback_max_us==consume_delay &&
                f.core.stats.consume_return_tardiness_max_us==consume_delay && f.core.stats.consume_return_over_target==1);
        } else assert(!f.core.stats.consume_return_samples && f.core.stats.consume_return_invalid==1);
        if(mode==1) {
            /* A slow callback does not move the absolute next cursor. */
            assert(f.core.next_playout==1070000);assert(audio_poll(&f.core)==AUDIO_OK);
            assert(f.core.stats.consumer_skipped==1 && f.core.next_playout==1090000 && f.core.stats.zero_filled==1);
        }
        if(mode==3)f.time=1060000;
        if(mode)op(&f,AUDIO_STOP,NULL);else assert(audio_poll(&f.core)==AUDIO_OK);
        assert(!f.core.stats.rx_used && f.core.stats.credits==2);op(&f,AUDIO_RELEASE,NULL);
    }
}
static void clock_boundaries_and_drift(void)
{
    audio_receive_clock c={0};audio_rx_info i=frame_info(65530,1000000,1008000);uint64_t due=33;
    assert(audio_receive_clock_begin(&c,&i,10000,1008500,&due)==AUDIO_OK && due==1060000);
    audio_receive_clock before=c;audio_rx_info bad=i;bad.delivery.completion_valid=0;
    assert(audio_receive_clock_begin(&c,&bad,10000,1008500,&due)==AUDIO_E_DATA && !memcmp(&before,&c,sizeof(c)));
    bad=i;bad.delivery.projection.schedule_epoch++;
    assert(audio_receive_clock_check(&c,&bad,1008500)==AUDIO_E_DATA);
    bad=i;bad.delivery.receive_buffer_us--;
    assert(audio_receive_clock_check(&c,&bad,1008500)==AUDIO_E_DATA);
    bad=i;bad.delivery.complete_after_us=1008501;
    assert(audio_receive_clock_check(&c,&bad,1008500)==AUDIO_E_DATA);
    /* Explicit model drift, not a measured oscillator or physical error bound. */
    for(int ppm=-500;ppm<=500;ppm+=500) {
        c=(audio_receive_clock){0};i=frame_info(65530,1000000,1008000);
        assert(audio_receive_clock_begin(&c,&i,10000,1008500,&due)==AUDIO_OK);
        uint16_t next=65530;uint64_t total=0;
        for(unsigned n=1;n<5000;n++) {
            int64_t elapsed=(int64_t)n*10000;elapsed+=elapsed*ppm/1000000;
            uint64_t target=1008000+(uint64_t)elapsed,now=target+500;
            if(now>=due) {uint64_t missed=(now-due)/10000+1;due+=missed*10000;next=(uint16_t)(next+missed);}
            audio_delivery_projection p=i.delivery.projection;p.earliest_us=target-10;p.latest_us=target;
            p.mapping_sequence=n+8;int32_t shift=0;
            assert(audio_receive_clock_adjust(&c,(uint16_t)(65530u+n),&p,next,10000,now,&due,&shift)==AUDIO_OK);
            total+=(uint64_t)(shift<0?-shift:shift);
            uint16_t ahead=(uint16_t)((uint16_t)(65530u+n)-next);
            uint64_t expected=target+c.protocol_to_play_us,prediction=due+(uint64_t)ahead*10000;
            uint64_t error=prediction>expected?prediction-expected:expected-prediction;
            assert(error<5000 && due>now);
        }
        assert((ppm==0 && !total) || (ppm!=0 && total>20000));
    }
    c=(audio_receive_clock){0};i=frame_info(0,UINT64_MAX-100000,UINT64_MAX-92000);
    i.delivery.receive_buffer_us=100000;
    assert(audio_receive_clock_begin(&c,&i,10000,UINT64_MAX-91000,&due)==AUDIO_E_RESOURCE && !c.valid);
}
static audio_periodic_rx assembled;
static unsigned reads,arrivals,fail_read;
static audio_rx_info captured;
static audio_result clock_bracket(void *u,uint64_t *out)
{ (void)u;++reads;if(reads==fail_read)return AUDIO_E_DATA;*out=1000u+reads*7u;return AUDIO_OK; }
static void capture(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;assert(h.generation==4 && p && i->status==AUDIO_RX_VALID);captured=*i;++arrivals; }
static void completion_capture(void)
{
    uint8_t pcm[320]={0};audio_callbacks cb={.receive=capture};reads=arrivals=fail_read=0;
    assert(audio_periodic_init_budgeted(&assembled,(audio_stream_handle){4,2},320,327,&cb,clock_bracket,NULL,60000)==AUDIO_OK);
    assert(audio_periodic_push_timed(&assembled,4,1,pcm,320,1020,1100)==AUDIO_OK && reads==2);
    assert(audio_periodic_poll_timed(&assembled)==AUDIO_OK && arrivals==1 && captured.delivery.completion_valid &&
        captured.delivery.complete_before_us==1007 && captured.delivery.complete_after_us==1014 &&
        captured.delivery.receive_buffer_us==60000 && captured.delivery.version==AUDIO_RX_RECEIVE_BUDGET_VERSION);
    assert(audio_periodic_stop(&assembled)==AUDIO_OK);
    reads=0;fail_read=2;
    assert(audio_periodic_init_budgeted(&assembled,(audio_stream_handle){4,2},320,327,&cb,clock_bracket,NULL,60000)==AUDIO_OK);
    assert(audio_periodic_push_timed(&assembled,4,1,pcm,320,1020,1100)==AUDIO_E_DATA && assembled.stats.used==1 &&
        assembled.slots[0].ready && !assembled.slots[0].completion_valid && assembled.causes.push_clock==1);
    assert(audio_periodic_stop(&assembled)==AUDIO_OK && assembled.stats.cancelled==1);
}
int main(void)
{
    core_budget_axis();callback_return_budget();clock_boundaries_and_drift();completion_capture();
    puts("Receive-budget absolute axis MODEL PASS; Host arrival is not clock drift or a new buffer origin");return 0;
}
