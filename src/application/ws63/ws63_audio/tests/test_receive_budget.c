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
static uint64_t window_rng=UINT64_C(0x418ea79c20b16d35);
static uint64_t window_random(void)
{
    window_rng=window_rng*UINT64_C(6364136223846793005)+UINT64_C(1442695040888963407);
    return window_rng;
}
static void strict_window_model(void)
{
    audio_receive_window out,before;memset(&before,0x5a,sizeof(before));out=before;
    uint64_t slack=7;
    assert(audio_receive_response_slack(0,0,0,&slack)==AUDIO_E_TIMEOUT && slack==7);
    assert(audio_receive_response_slack(200,100,100,&slack)==AUDIO_E_TIMEOUT && slack==7);
    assert(audio_receive_response_slack(201,100,100,&slack)==AUDIO_OK && slack==1);
    assert(audio_receive_response_slack(UINT64_C(8589934590),UINT32_MAX,UINT32_MAX,&slack)==AUDIO_E_TIMEOUT && slack==1);
    assert(audio_receive_response_slack(UINT64_C(8589934591),UINT32_MAX,UINT32_MAX,&slack)==AUDIO_OK && slack==1);
    assert(audio_receive_response_slack(3,0,0,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_receive_clock_window(65535,2000000,0,10000,2008000,1000,999,&out)==AUDIO_OK &&
        out.play_us==2010000 && out.admit_before_us==2008001 && out.slack_us==1);
    out=before;
    assert(audio_receive_clock_window(65535,2000000,0,10000,2008001,1000,999,&out)==AUDIO_E_TIMEOUT &&
        !memcmp(&out,&before,sizeof(out)));
    assert(audio_receive_clock_window(0,2000000,0,10000,2000000,0,0,&out)==AUDIO_E_TIMEOUT);
    assert(audio_receive_clock_window(0,2000000,0,10000,2000001,0,0,&out)==AUDIO_E_TIMEOUT);
    assert(audio_receive_clock_window(1,2000000,0,10000,1900000,0,0,&out)==AUDIO_E_STALE);
    assert(audio_receive_clock_window(0,2000000,32768,10000,1900000,0,0,&out)==AUDIO_E_STALE);
    assert(audio_receive_clock_window(0,UINT64_MAX-999,1,1000,1,0,0,&out)==AUDIO_E_RESOURCE);
    assert(audio_receive_clock_window(0,2000000,0,999,1,0,0,&out)==AUDIO_E_ARGUMENT);
    assert(audio_receive_clock_window(0,2000000,0,100001,1,0,0,&out)==AUDIO_E_ARGUMENT);
    assert(audio_receive_clock_window(0,2000000,0,10000,1,0,0,NULL)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&out,&before,sizeof(out)));
    /* Independent128bit oracle, including64bit local-clock edges,32bit budget
     * sum overflow and16bit sequence wrap. No production helper in oracle. */
    unsigned successful=0;
    for(unsigned n=0;n<50000;n++) {
        uint16_t next=(uint16_t)window_random(),seq=(uint16_t)window_random();
        uint64_t due=window_random(),now=window_random();
        uint32_t period=(uint32_t)(window_random()%99001u)+1000u;
        uint32_t response=(uint32_t)window_random(),error=(uint32_t)window_random();
        if(n%4u==0){due=UINT64_MAX-(n%100u);now=due-100000;}
        if(n%4u==1){seq=(uint16_t)(next+n%17u);now=due>100000?due-100000:0;}
        if(n%4u==2){response=n%1000u;error=n%100u;}
        uint16_t steps=(uint16_t)(seq-next);
        __uint128_t target=(__uint128_t)due+(__uint128_t)steps*period;
        __uint128_t reserved=(__uint128_t)response+error;
        audio_result expected=steps>=32768u?AUDIO_E_STALE:
            target>UINT64_MAX?AUDIO_E_RESOURCE:target<=now || target-now<=reserved?AUDIO_E_TIMEOUT:AUDIO_OK;
        out=before;
        assert(audio_receive_clock_window(next,due,seq,period,now,response,error,&out)==expected);
        if(expected==AUDIO_OK) {
            ++successful;assert(out.play_us==(uint64_t)target &&
                out.admit_before_us==(uint64_t)(target-reserved) && out.slack_us==(uint64_t)(target-now-reserved));
        } else assert(!memcmp(&out,&before,sizeof(out)));
    }
    assert(successful>1000);
}
static void query_reject(fixture *f,audio_stream_handle h,uint32_t epoch,uint16_t seq,audio_result expected)
{
    audio_playout_window out,before;memset(&before,0x5a,sizeof(before));out=before;
    audio_context old=f->core;
    assert(audio_backend_playout_window(&f->core,h,epoch,seq,1000,100,&out)==expected);
    assert(!memcmp(&out,&before,sizeof(out)) && !memcmp(&old,&f->core,sizeof(old)));
}
static void window_in_callback(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    query_reject(u,h,3,i->sequence,AUDIO_E_CONTEXT);received(u,h,p,i);
}
static void owned_window_query(void)
{
    fixture f;init(&f,2);f.core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    f.core.callbacks.receive=window_in_callback;start(&f,10000);audio_stream_handle h=rx_handle(&f);
    query_reject(&f,h,3,65534,AUDIO_E_BUSY); /* no invented initial arrival+buffer */
    uint8_t pcm[320]={0};audio_rx_info first=frame_info(65534,1000000,1008000);f.time=1010000;
    assert(audio_backend_receive(&f.core,h,pcm,&first)==AUDIO_OK);
    audio_playout_window w;audio_context old=f.core;
    assert(audio_backend_playout_window(&f.core,h,3,65534,1000,100,&w)==AUDIO_OK &&
        w.version==AUDIO_PLAYOUT_WINDOW_VERSION && w.generation==h.generation && w.sequence==65534 &&
        w.schedule_epoch==3 && w.mapping_sequence==8 && w.observed_us==1010000 && w.play_us==1060000 &&
        w.admit_before_us==1058900 && w.slack_us==48900 && w.response_us==1000 && w.clock_error_us==100);
    assert(!memcmp(&old,&f.core,sizeof(old)));
    query_reject(&f,(audio_stream_handle){h.generation+1,2},3,65534,AUDIO_E_STALE);
    query_reject(&f,(audio_stream_handle){h.generation,1},3,65534,AUDIO_E_STALE);
    query_reject(&f,h,4,65534,AUDIO_E_STALE);
    f.irq=1;query_reject(&f,h,3,65534,AUDIO_E_CONTEXT);f.irq=0;
    f.core.backend.capabilities^=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    query_reject(&f,h,3,65534,AUDIO_E_UNSUPPORTED);
    f.core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    uint64_t saved=f.time;f.time=f.core.poll_time-1;
    query_reject(&f,h,3,65534,AUDIO_E_DATA);f.time=saved;
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);
    f.time=1058899;assert(audio_backend_playout_window(&f.core,h,3,65534,1000,100,&w)==AUDIO_OK && w.slack_us==1);
    f.time=1058900;query_reject(&f,h,3,65534,AUDIO_E_TIMEOUT);
    f.time=1060000;query_reject(&f,h,3,65534,AUDIO_E_TIMEOUT);
    assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1);
    query_reject(&f,h,3,65534,AUDIO_E_STALE);
    /* Catch-up has not yet moved the cursor; a future frame keeps its own
     * absolute target. The overdue predecessor cannot borrow its interval. */
    f.time=1075000;query_reject(&f,h,3,65535,AUDIO_E_TIMEOUT);
    assert(audio_backend_playout_window(&f.core,h,3,0,1000,100,&w)==AUDIO_OK && w.play_us==1080000 && w.slack_us==3900);
    assert(f.core.next_sequence==65535 && f.core.next_playout==1070000);
    assert(audio_backend_radio(&f.core,h.generation,1)==AUDIO_OK);
    query_reject(&f,h,3,0,AUDIO_E_BUSY);
    assert(audio_backend_radio(&f.core,h.generation,0)==AUDIO_OK);
    query_reject(&f,h,3,0,AUDIO_E_BUSY);
    assert(audio_poll(&f.core)==AUDIO_OK);
    audio_rx_info fresh=frame_info(200,1090000,1098000);fresh.delivery.projection.schedule_epoch=4;f.time=1100000;
    assert(audio_backend_receive(&f.core,h,pcm,&fresh)==AUDIO_OK);
    query_reject(&f,h,4,200,AUDIO_E_BUSY); /* still rebuffering */
    assert(audio_poll(&f.core)==AUDIO_OK);
    f.time=1150000;assert(audio_poll(&f.core)==AUDIO_OK);
    query_reject(&f,h,3,201,AUDIO_E_STALE);
    assert(audio_backend_playout_window(&f.core,h,4,201,1000,100,&w)==AUDIO_OK && w.play_us==1160000);
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);query_reject(&f,h,4,201,AUDIO_E_BUSY);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.stats.rx_used && f.core.stats.credits==2);
    op(&f,AUDIO_START,NULL);audio_stream_handle next=rx_handle(&f);
    query_reject(&f,h,4,201,AUDIO_E_STALE);query_reject(&f,next,4,201,AUDIO_E_BUSY);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
int main(void)
{
    core_budget_axis();callback_return_budget();clock_boundaries_and_drift();completion_capture();
    strict_window_model();owned_window_query();
    puts("Receive-budget absolute axis MODEL PASS; Host arrival is not clock drift or a new buffer origin");return 0;
}
