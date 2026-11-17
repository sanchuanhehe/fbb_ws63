/* Actual core + endpoint + absolute source/playout timer selection. Only
 * backend, packet arrivals and timer latency are modeled; no RF acceptance. */
#if !defined(WS63_AUDIO_PCM_RECEIVE_BUDGET) && !defined(TEST_PCM_FIXED_WAKE)
#define WS63_AUDIO_PCM_PLAYOUT_TRACKING 1
#endif
#define WS63_AUDIO_PCM_DURATION_MS 450000
#define TEST_PCM_INITIAL_CLOCK_US UINT64_C(4200000000)
#define main fixed_endpoint_models_unused
#include "test_pcm_endpoint.c"
#undef main

static void cycle(unsigned node,int ppm)
{
    init(node);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
#elif defined(WS63_AUDIO_PCM_PLAYOUT_TRACKING)
    core.backend.capabilities|=AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT;
#endif
    const uint32_t period=core.format.interval_us;
    uint64_t first=endpoint.origin+1700,arrival=first,end=endpoint.origin+SOURCE_DURATION_US;
    unsigned generated=0,dropped=0,media_wakes=0;
    while(clock_us<end) {
        /* Drive only real ingress events and the timer actually selected by
         * the endpoint; never peek at next_playout to invent a wake. */
        assert(deadline_active);
        uint64_t wake=deadline_due+100u,next=arrival<wake?arrival:wake;
        if(next>=end) { clock_us=end;break; }
        assert(next>=clock_us);clock_us=next;
        int dispatch=next==wake;
        if(next==arrival) {
            if(generated && generated%997u==0)++dropped;
            else {
                uint8_t pcm[AUDIO_MAX_SDU];
                assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-node)+(uint64_t)generated*(core.format.sdu_bytes/2u),
                    pcm,core.format.sdu_bytes)==AUDIO_OK);
                audio_rx_info info={.sequence=(uint16_t)(65000u+generated),.length=core.format.sdu_bytes,
                    .status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
                int64_t elapsed=(int64_t)generated*period;elapsed+=elapsed*ppm/1000000;
                uint64_t protocol=first+(uint64_t)elapsed;
                info.delivery=(audio_rx_delivery){.version=AUDIO_RX_RECEIVE_BUDGET_VERSION,
                    .reason=AUDIO_DELIVERY_VALID,.assembly_status=AUDIO_RX_VALID,.target_us=protocol,
                    .deadline_us=protocol+2000,.observed_us=clock_us,.completion_valid=1,
                    .complete_before_us=protocol-8000,.complete_after_us=protocol-7990,.receive_buffer_us=60000,
                    .projection={.earliest_us=protocol-10,.latest_us=protocol,.protocol_tick=100,
                        .mapping_sequence=generated+1,.schedule_epoch=3,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION}};
#endif
                assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);dispatch=1;
            }
            ++generated;int64_t nominal=(int64_t)generated*period;
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
            arrival=first+(uint64_t)(nominal+nominal*ppm/1000000)+(generated*37u%19u)*100u;
#else
            arrival=first+(uint64_t)(nominal+nominal*ppm/1000000)+(generated*37u%21u)*100u;
#endif
        }
        if(!dispatch)continue;
        assert(audio_poll(&core)==AUDIO_OK);
        assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);
        uint64_t source=endpoint.origin+(uint64_t)endpoint.next*period,playout=0;
        audio_result r=audio_backend_next_playout(&core,core.generation,&playout);
        assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
        assert(deadline_due==(r==AUDIO_OK && playout<source?playout:source));
        if(r==AUDIO_OK && playout<source)++media_wakes;
    }
    printf("endpoint timer node=%u period=%u ppm=%d RX=%u zero=%u injected_loss=%u max_us=%llu media_arms=%u ignored=%llu\n",
        node,period,ppm,endpoint.received,endpoint.zero,dropped,
        (unsigned long long)core.stats.local_residence_max_us,media_wakes,
        (unsigned long long)core.stats.playout_ignored);
    assert(endpoint.received==generated-dropped && endpoint.zero==dropped && media_wakes);
    assert(!endpoint.bad && !endpoint.duplicates && !endpoint.skipped && !endpoint.rejected && !endpoint.fault);
    assert(!core.stats.rx_late && !core.stats.rx_overflow && !core.stats.consumer_skipped);
    assert(core.stats.local_residence_max_us<66000 && !core.stats.latency_verified);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    assert(core.stats.receive_budget_anchors==1 && !core.stats.receive_budget_invalid && !core.stats.receive_budget_expired);
    assert(core.stats.receive_cache_samples==endpoint.consumed && core.stats.receive_cache_max_us<64000);
    const audio_delivery_distribution *d=&endpoint.callback_deviation;
    assert(d->samples==endpoint.received && !d->invalid && !d->early && !d->saturated && !d->cutoff &&
        d->min_us==0 && d->max_us==1800 && d->first_generation==endpoint.rx.generation &&
        d->last_generation==endpoint.rx.generation && d->max_generation==endpoint.rx.generation);
    uint64_t sum=0;for(unsigned i=0;i<8;i++)sum+=d->bins[i];assert(sum==endpoint.received);
    assert(!d->bins[5] && !d->bins[6] && !d->bins[7]);
#endif
    assert(endpoint.submitted==SOURCE_DURATION_US/period);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(poll_stop_tail()==AUDIO_OK && !deadline_active);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    assert(core.stats.rx_accepted==core.stats.consumed+core.stats.rx_cancel_after);
}
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
/* Real ingress/formal callback + radio fence + endpoint-selected timer. A
 * restored receive-budget anchor need not lie on the old silence cadence. */
static void restored_frame(unsigned node,unsigned index,uint16_t seq,uint64_t complete,unsigned epoch)
{
    uint8_t pcm[AUDIO_MAX_SDU];
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-node)+(uint64_t)index*(core.format.sdu_bytes/2u),
        pcm,core.format.sdu_bytes)==AUDIO_OK);
    audio_rx_info info={.sequence=seq,.length=core.format.sdu_bytes,.status=AUDIO_RX_VALID,
        .time_quality=AUDIO_TIME_LOCAL,.delivery={.version=AUDIO_RX_RECEIVE_BUDGET_VERSION,
            .reason=AUDIO_DELIVERY_VALID,.assembly_status=AUDIO_RX_VALID,.target_us=complete+8000,
            .deadline_us=complete+10000,.observed_us=clock_us,.completion_valid=1,
            .complete_before_us=complete,.complete_after_us=complete+10,.receive_buffer_us=60000,
            .projection={.earliest_us=complete+7990,.latest_us=complete+8000,.protocol_tick=100,
                .mapping_sequence=index+1,.schedule_epoch=epoch,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION}}};
    assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    /* Both fields publish in one lock interval, even without a prior axis. */
    assert(!core.rebuffer_ready || core.have_playout);
    assert(audio_poll(&core)==AUDIO_OK && !endpoint.bad && !endpoint.fault);
}
static void restored_stop_wake(unsigned node,int had_axis,int cancel)
{
    init(node);core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    uint64_t base=endpoint.origin;uint32_t generation=core.generation;
    unsigned consumed_before=0;
    if(had_axis) {
        clock_us=base+8500;restored_frame(node,0,65534,base,3);
        clock_us=base+60000;assert(audio_poll(&core)==AUDIO_OK && endpoint.consumed==1);
        consumed_before=1;
    }
    assert(audio_backend_radio(&core,generation,1)==AUDIO_OK);
    assert(!core.rebuffer_ready && core.have_playout==(unsigned)had_axis);
    assert(audio_backend_radio(&core,generation,0)==AUDIO_OK && core.rebuffering && !core.rebuffer_ready);
    clock_us=base+70000;restored_frame(node,1,65535,base+61500,4);
    uint64_t target=base+121500;
    assert(core.rebuffer_due==target && core.rebuffer_ready && core.have_playout);
    clock_us+=core.format.interval_us;
    restored_frame(node,2,0,base+61500+core.format.interval_us,4);
    assert(core.rebuffer_due==target); /* second arrival cannot move anchor */
    uint64_t due=0;audio_context before=core;
    assert(audio_backend_next_playout(&core,generation,&due)==AUDIO_OK &&
        due==(core.next_playout<target?core.next_playout:target) && !memcmp(&core,&before,sizeof(core)));
    assert(audio_request_stop(&core,cancel?AUDIO_STOP_CANCEL:AUDIO_STOP_DRAIN)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0);
    if(cancel) {
        assert(!deadline_active && audio_poll(&core)==AUDIO_OK);
        assert(core.stop_status.cancel_after==2 && !core.stop_status.consumed && !core.stop_status.expired);
        return;
    }
    unsigned zero_before=endpoint.zero,turns=0;
    while(deadline_due<target) {
        assert(deadline_active && deadline_due>=clock_us && ++turns<12);
        clock_us=deadline_due;assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==0);
    }
    /* Prior query selected the old cadence beyond target. Do not invent a
     * wake at target: require the endpoint's actual chosen arm to equal it. */
    assert(deadline_active && deadline_due==target);
    clock_us=deadline_due;assert(audio_poll(&core)==AUDIO_OK && endpoint.consumed==consumed_before+1);
    assert(core.stop_status.last_consume_due_us==target && core.stop_status.last_consume_us==target);
    assert(audio_pcm_endpoint_poll()==0 && deadline_active && deadline_due==target+core.format.interval_us);
    clock_us=deadline_due;assert(audio_poll(&core)==AUDIO_OK && endpoint.consumed==consumed_before+2);
    assert(core.state==AUDIO_READY && core.stop_status.consumed==2 && !core.stop_status.expired &&
        !core.stop_status.cancel_after && core.stop_status.tail_result==AUDIO_OK && !core.stats.rx_used &&
        core.stats.credits==2 && endpoint.zero==zero_before && !endpoint.bad && !endpoint.fault);
    assert(audio_pcm_endpoint_poll()==0 && !deadline_active);
}
static unsigned delayed_callbacks;
static void delayed_received(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    received(u,h,p,i);if(!delayed_callbacks++)clock_us+=4000;
}
static void callback_distribution_boundaries(void)
{
    init(1);core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
    core.callbacks.receive=delayed_received;delayed_callbacks=0;
    uint64_t base=endpoint.origin+core.format.interval_us;
    clock_us=base+core.format.interval_us+1000;
    for(unsigned i=0;i<2;i++) {
        uint8_t pcm[AUDIO_MAX_SDU];
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(2)+(uint64_t)i*(core.format.sdu_bytes/2u),
            pcm,core.format.sdu_bytes)==AUDIO_OK);
        uint64_t target=base+(uint64_t)i*core.format.interval_us;
        audio_rx_info info={.sequence=(uint16_t)(65535u+i),.length=core.format.sdu_bytes,.status=AUDIO_RX_VALID,
            .delivery={.version=AUDIO_RX_RECEIVE_BUDGET_VERSION,.reason=AUDIO_DELIVERY_VALID,
                .assembly_status=AUDIO_RX_VALID,.target_us=target,.deadline_us=target+2000,
                .observed_us=target+500,.completion_valid=1,.complete_before_us=target-8000,
                .complete_after_us=target-7990,.receive_buffer_us=60000,
                .projection={.earliest_us=target-10,.latest_us=target,.protocol_tick=100,
                    .mapping_sequence=i+1,.schedule_epoch=3,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION}}};
        assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    }
    assert(audio_poll(&core)==AUDIO_OK && endpoint.received==2 && !endpoint.bad);
    const audio_delivery_distribution *d=&endpoint.callback_deviation;
    assert(d->samples==2 && d->cutoff==2 && d->bins[7]==1 && d->bins[6]==1 && d->min_us==5000 &&
        d->max_us==core.format.interval_us+1000 && d->max_sequence==65535 && d->max_target_us==base &&
        d->max_observed_us==base+core.format.interval_us+1000 && !d->invalid && !d->early);
    assert(core.next_playout==base-8000+60000); /* late callbacks did not rebase the absolute sink axis */
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
    assert(d->samples==2 && !core.stats.rx_used && core.stats.credits==2);
    /* Legacy metadata stays explicitly invalid, not fabricated target zero.
     * Bad PCM still follows the original content failure, outside valid bins. */
    init(1);inject(0,0,0);assert(endpoint.received==1 && endpoint.callback_deviation.samples==1 &&
        endpoint.callback_deviation.invalid==1 && !endpoint.callback_deviation.bins[0]);
    inject(1,1,1);assert(endpoint.bad==1 && endpoint.received==1 && endpoint.callback_deviation.samples==1);
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
    assert(!core.stats.rx_used && core.stats.credits==2);
}
#endif
#ifdef TEST_PCM_FIXED_WAKE
static void fixed_phase_before_stop(uint64_t host_delay)
{
    init(1);uint64_t base=endpoint.origin;uint32_t period=core.format.interval_us;
    unsigned frames=60000u/period;
    assert(!(core.backend.capabilities&(AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT)));
    for(unsigned i=0;i<frames;i++) {
        clock_us=base+1700u+(uint64_t)i*period;inject(i,65534u+i,0);
        assert(audio_pcm_endpoint_poll()==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    }
    clock_us=base+60000;
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    /* Follow the actual endpoint timer. No model-invented playout IRQ. The
     * old source-only arm is base+60000+period; first sink target is61700. */
    assert(deadline_due==base+61700 && !endpoint.consumed);
    clock_us=deadline_due+host_delay;
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==AUDIO_OK);
    unsigned expired=(unsigned)(host_delay/period);
    assert(expired<=1 && core.stats.rx_expire_after==expired && endpoint.consumed==1);
    assert(!endpoint.zero && !endpoint.bad && !endpoint.duplicates);
    assert(audio_request_stop(&core,AUDIO_STOP_DRAIN)==AUDIO_OK && audio_pcm_endpoint_poll()==AUDIO_OK);
    unsigned turns=0;
    while(audio_get_state(&core)==AUDIO_STOPPING) {
        assert(deadline_active && deadline_due>clock_us && ++turns<16);
        clock_us=deadline_due+100;
        assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==AUDIO_OK);
    }
    assert(core.stop_status.eligible==frames-1u-expired && core.stop_status.consumed==frames-1u-expired &&
        !core.stop_status.expired && core.stop_status.tail_result==AUDIO_OK);
    assert(endpoint.received==frames && endpoint.consumed==frames-expired && !endpoint.zero);
    assert(!core.stats.rx_used && core.stats.credits==2 && !deadline_active);
}
#endif
int main(void)
{
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    for(unsigned node=1;node<=2;node++)for(int had_axis=0;had_axis<2;had_axis++)
        for(int cancel=0;cancel<2;cancel++)restored_stop_wake(node,had_axis,cancel);
#endif
#ifdef TEST_PCM_FIXED_WAKE
    fixed_phase_before_stop(7471); /* modeled Host wall-time; not a proven bound */
    fixed_phase_before_stop(TEST_PCM_INTERVAL_US+1u); /* late still expires */
    for(unsigned node=1;node<=2;node++)cycle(node,0); /* fixed clock has no drift follower */
#else
    for(unsigned node=1;node<=2;node++)for(int ppm=-500;ppm<=500;ppm+=500)cycle(node,ppm);
#endif
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    callback_distribution_boundaries();
#endif
    puts("Endpoint-driven absolute source/playout wake models PASS; no RF proof");return 0;
}
