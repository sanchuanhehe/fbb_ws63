/* Actual core + endpoint + absolute source/playout timer selection. Only
 * backend, packet arrivals and timer latency are modeled; no RF acceptance. */
#ifndef WS63_AUDIO_PCM_RECEIVE_BUDGET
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
#else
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
    assert(audio_poll(&core)==AUDIO_OK && !deadline_active);
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    assert(core.stats.rx_accepted==core.stats.consumed+core.stats.rx_cancel_after);
}
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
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
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(d->samples==2 && !core.stats.rx_used && core.stats.credits==2);
    /* Legacy metadata stays explicitly invalid, not fabricated target zero.
     * Bad PCM still follows the original content failure, outside valid bins. */
    init(1);inject(0,0,0);assert(endpoint.received==1 && endpoint.callback_deviation.samples==1 &&
        endpoint.callback_deviation.invalid==1 && !endpoint.callback_deviation.bins[0]);
    inject(1,1,1);assert(endpoint.bad==1 && endpoint.received==1 && endpoint.callback_deviation.samples==1);
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(!core.stats.rx_used && core.stats.credits==2);
}
#endif
int main(void)
{
    for(unsigned node=1;node<=2;node++)for(int ppm=-500;ppm<=500;ppm+=500)cycle(node,ppm);
#ifdef WS63_AUDIO_PCM_RECEIVE_BUDGET
    callback_distribution_boundaries();
#endif
    puts("Endpoint-driven absolute source/playout wake models PASS; no RF proof");return 0;
}
