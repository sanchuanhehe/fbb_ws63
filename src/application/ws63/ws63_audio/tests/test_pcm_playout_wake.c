/* Actual core + endpoint + absolute source/playout timer selection. Only
 * backend, packet arrivals and timer latency are modeled; no RF acceptance. */
#define WS63_AUDIO_PCM_PLAYOUT_TRACKING 1
#define WS63_AUDIO_PCM_DURATION_MS 450000
#define TEST_PCM_INITIAL_CLOCK_US UINT64_C(4200000000)
#define main fixed_endpoint_models_unused
#include "test_pcm_endpoint.c"
#undef main

static void cycle(unsigned node,int ppm)
{
    init(node);core.backend.capabilities|=AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT;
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
                assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);dispatch=1;
            }
            ++generated;int64_t nominal=(int64_t)generated*period;
            arrival=first+(uint64_t)(nominal+nominal*ppm/1000000)+(generated*37u%21u)*100u;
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
int main(void)
{
    for(unsigned node=1;node<=2;node++)for(int ppm=-500;ppm<=500;ppm+=500)cycle(node,ppm);
    puts("Endpoint-driven absolute source/playout wake models PASS; no RF proof");return 0;
}
