/* Real endpoint/core START, formal callbacks, STOP, second START and fault
 * rearm. Transport, parent retirement, clocks and timer are explicit fixtures.
 * Copy existing cycle metadata only; no additional per-frame sampling. */
static void history_print_hook(const char *line);
#define TEST_PCM_PRINT_HOOK(line) history_print_hook(line)
#define main existing_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
audio_result audio_ws63_host_next_receive(uint32_t generation,uint64_t *out)
{ assert(generation==core.generation && out && !irq);return AUDIO_E_BUSY; }
static unsigned history_scopes,history_runs,history_callbacks;
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
static unsigned live_calls,live_scopes,live_FIFO;
audio_result ws63_native_work_source_scope(uint32_t parent,uint32_t generation,uint32_t budget)
{ assert(parent==attached_parent && generation==core.generation && budget==3000 && !irq);return AUDIO_OK; }
audio_result ws63_native_work_source_mark(uint32_t parent,uint32_t generation,uint32_t index,uint32_t ticket,
    uint64_t due,uint64_t generated,audio_result result)
{ assert(parent==attached_parent && generation==core.generation && index<1000 && ticket && generated>=due && result==AUDIO_OK && !irq);return AUDIO_OK; }
audio_result ws63_native_work_snapshot(ws63_host_snapshot *out)
{ assert(out && !irq);memset(out,0,sizeof(*out));out->captured_us=clock_us;return AUDIO_OK; }
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *out)
{ assert(out && !irq);return AUDIO_E_BUSY; }
audio_result audio_service_session_fault_live(uint32_t parent,uint32_t stream,ws63_fault_live *out)
{
    assert(parent==1 && stream==2 && out && !irq && endpoint.callback_depth==1 && !endpoint.fault);
    assert(core.state==AUDIO_FAULTED && core.first_core_fault.seen && !core.stats.rx_used);
    ++live_calls;out->rx_result=out->host_result=AUDIO_OK;out->rx_epoch=2;out->native_epoch=1;
    out->rx.generation=1;out->rx.epoch=2;out->rx.handle=1;
    out->rx.stats.used=out->rx.stats.high_water=12;out->rx.stats.queued=12;out->rx.points=3;
    for(unsigned n=0;n<3;n++) {
        ws63_rx_fault_point *p=&out->rx.point[n];p->slot=(uint16_t)(n==2?11:n);
        p->generation=1;p->epoch=2;p->handle=1;p->length=323;p->metadata_valid=1;
        p->enqueue_before_us=clock_us-20;p->enqueue_after_us=clock_us-10;
    }
    out->host.running=1;out->host.stage=7;out->host.captured_us=clock_us;
    return AUDIO_OK; /* Native/Host values are fixtures, not hardware evidence. */
}
#endif
static void history_print_hook(const char *line)
{
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
    if(strstr(line,"[AUDIOPCM] EVENT "))assert(live_calls==1 && endpoint.live_fault.seen);
    if(strstr(line,"[AUDIOPCM] FAULT_LIVE_")) {
        assert(endpoint.phase==PARKED && !irq && !endpoint.callback_depth && !deadline_active && fault_source_parent_ready==AUDIO_OK);
        if(strstr(line,"FAULT_LIVE_SCOPE "))++live_scopes;
        if(strstr(line,"FAULT_LIVE_FIFO "))++live_FIFO;
        fputs(line,stdout);
    }
#endif
    if(!strstr(line,"[AUDIOPCM] FAULT_STREAM_"))return;
    assert(endpoint.phase==PARKED && core.state==AUDIO_DISCONNECTED &&
        !irq && !endpoint.callback_depth && !deadline_active && fault_source_parent_ready==AUDIO_OK);
    if(strstr(line,"FAULT_STREAM_SCOPE "))++history_scopes;
    if(strstr(line,"FAULT_STREAM_RUN "))++history_runs;
    if(strstr(line,"FAULT_STREAM_CALLBACK "))++history_callbacks;
    fputs(line,stdout);
}
int main(void)
{
    _Static_assert(PCM_FAULT_STREAM_HISTORY,"exercise the actual multi-generation fault capture");
    for(unsigned node=1;node<=2;node++) {
        history_scopes=history_runs=history_callbacks=0;
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
        live_calls=live_scopes=live_FIFO=0;
#endif
        init(node);
        assert(audio_pcm_endpoint_poll()==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        inject(0,0,0);
        clock_us+=70000u;
        assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
        assert(completed_cycles==1 && cycles[0].source_run.generated==1 && !endpoint.fault);
        uint64_t first=cycles[0].source_run.first_us;
        assert(audio_pcm_endpoint_poll()==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(endpoint.phase==STREAM && endpoint.source_run.generation==2);
        align_source();
        for(unsigned n=0;n<2;n++) {
            clock_us=endpoint.origin+(uint64_t)n*10000u;
            assert(audio_pcm_endpoint_poll()==AUDIO_OK && audio_poll(&core)==AUDIO_OK);inject(n,n,0);
        }
        assert(endpoint.source_run.generated==2 && endpoint.submitted==3 && cycles[1].sample_count==2);
        assert(audio_backend_fault(&core,AUDIO_E_TIMEOUT)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
        assert(audio_pcm_endpoint_rearm(1)==AUDIO_OK && completed_cycles==0 && !cycles[0].generation);
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
        assert(live_calls==1 && !live_scopes && !live_FIFO);
        const ws63_fault_live live=retired_reports.slots[0].endpoint.live_fault;
        assert(live.seen && live.stream==2 && live.core_generation==2 && live.rx.stats.used==12 && live.after_us>=live.before_us);
#endif
        const pcm_fault_stream_history *h=&retired_reports.slots[0].streams;
        assert(h->used==2 && h->completed==1 && !h->overflow && !h->invalid);
        assert(h->row[0].completed && h->row[0].source.generated==1 && h->row[0].source.first_us==first);
        assert(!h->row[1].completed && h->row[1].source.generated==2 && h->row[1].source.stop_kind==4);
        assert(h->row[0].submitted_total==1 && h->row[1].submitted_total==3);
        assert(h->row[0].samples==1 && h->row[1].samples==2 &&
            h->row[0].callback[0].generation==1 && h->row[1].callback[1].generation==2);
        pcm_fault_stream_history saved=*h;
        /* Later storage reuse cannot mutate the frozen history. No production
         * resume or Controller reset is implied by this model-only overwrite. */
        memset(cycles,0xa5,sizeof(cycles));
        assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_E_BUSY && !history_scopes);
        fault_source_parent_ready=AUDIO_OK;
        assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK);
        assert(history_scopes==1 && history_runs==2 && history_callbacks==3 && !stream_prints);
        assert(audio_pcm_endpoint_fault_source_flush(1)==AUDIO_OK && history_scopes==1);
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
        assert(live_scopes==1 && live_FIFO==3 && live_calls==1 &&
            !memcmp(&live,&retired_reports.slots[0].endpoint.live_fault,sizeof(live)));
#endif
        assert(!memcmp(&saved,h,sizeof(saved)) && core.stats.tx_used==0 && core.stats.credits==2);
        printf("FAULT_STREAM_HISTORY node=%u completed=1 partial=1 samples=3 immutable=1; transport/clock/retirement fixtures, no hardware or recovery proof\n",node);
#ifdef WS63_AUDIO_PCM_FAULT_LIVE
        printf("FAULT_LIVE_MODEL node=%u bytes=%zu once=%u retired_scopes=%u fifo=%u; actual endpoint/core, native/Host getters are fixtures\n",
            node,sizeof(ws63_fault_live),live_calls,live_scopes,live_FIFO);
#endif
    }
    return 0;
}
