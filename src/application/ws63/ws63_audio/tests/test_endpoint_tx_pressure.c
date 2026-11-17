/* Actual endpoint/core; native query is a fixture, independently tested with
 * actual native owner in test_tx_pressure. No RF or scheduler proof. */
#define WS63_AUDIO_PCM_TX_PRESSURE 1
#define main retained_endpoint_models
#include "test_pcm_endpoint.c"
#undef main
static unsigned exclusion,queries;
static audio_result query_result;
unsigned int osal_irq_lock(void) { unsigned old=exclusion++;return old; }
void osal_irq_restore(unsigned int key) { assert(exclusion==key+1);exclusion=key; }
audio_result audio_service_session_pcm_pressure(uint32_t generation,ws63_native_tx_pressure *out)
{
    assert(exclusion && !irq && task_id==15 && generation==core.generation);
    ++queries;if(query_result)return query_result;
    memset(out,0,sizeof(*out));out->generation=attached_parent;out->source_generation=generation;
    out->handle=3;unsigned at=0;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(core.tx[i].state) {
        assert(at<2);out->slot[at].state=2;out->slot[at].ticket=core.tx[i].ticket;
        out->slot[at++].source_generation=generation;++out->inflight;
    }
    out->free=(uint8_t)(2-at);clock_us+=3;return AUDIO_OK;
}
static void boot(void)
{
    /* Model distinct physical boots, never a production trace reset API. */
    memset(&pressure_trace,0,sizeof(pressure_trace));queries=exclusion=0;query_result=AUDIO_OK;
    init(1);held=1;
    for(unsigned i=0;i<2;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000;
        assert(audio_pcm_endpoint_poll()==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    }
}
static void reject(void)
{
    clock_us=endpoint.origin+(uint64_t)(endpoint.source_run.last_index+1)*10000;
    assert(audio_pcm_endpoint_poll()==AUDIO_OK && !endpoint.fault && !stream_prints && !exclusion);
}
static void retire(void)
{
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(core.tx[i].state==2)
        assert(audio_backend_tx_done(&core,core.tx[i].generation,core.tx[i].ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2);
    assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK && poll_stop_tail()==AUDIO_OK);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==1);
}
int main(void)
{
    boot();reject();assert(queries==1 && pressure_trace.used==1 && pressure_trace.seen==1);
    assert(pressure_trace.row[0].core.inflight==2 && pressure_trace.row[0].native.inflight==2);
    assert(pressure_trace.row[0].after_us-pressure_trace.row[0].before_us==3);
    assert(endpoint.rejected==1 && endpoint.source_rejects[0].result==AUDIO_E_NO_CREDIT);
    assert(pressure_trace.row[0].after_us<=endpoint.source_rejects[0].observed);
    audio_pcm_endpoint_pressure_report(1,endpoint.tx.generation);assert(!pressure_trace.reported);
    for(unsigned i=0;i<10;i++)reject();
    assert(queries==4 && pressure_trace.seen==11 && pressure_trace.used==4 && pressure_trace.overflow==7);
    assert(!pressure_trace.invalid && endpoint.rejected==11 && core.stats.tx_used==2);
    retire();transport_quiet=AUDIO_E_BUSY;
    audio_pcm_endpoint_pressure_report(1,1);assert(!pressure_trace.reported);
    transport_quiet=AUDIO_OK;task_id=16;audio_pcm_endpoint_pressure_report(1,1);assert(!pressure_trace.reported);task_id=15;
    audio_pcm_endpoint_pressure_report(2,1);assert(!pressure_trace.reported);
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && pressure_trace.reported && !stream_prints);
    audio_pcm_endpoint_pressure_report(1,1);assert(queries==4);
    boot();query_result=AUDIO_E_BUSY;reject();
    assert(pressure_trace.invalid==1 && pressure_trace.row[0].native_result==AUDIO_E_BUSY && !endpoint.fault);
    uint32_t saved=endpoint.parent_generation;endpoint.parent_generation++;
    pressure_capture(99);assert(pressure_trace.invalid==2 && pressure_trace.used==1 && queries==1);
    endpoint.parent_generation=saved;irq=1;pressure_capture(100);irq=0;
    assert(pressure_trace.seen==2 && queries==1);
    pressure_trace.seen=UINT32_MAX;pressure_capture(101);assert(pressure_trace.saturated && queries==1);
    boot();retire();assert(audio_pcm_endpoint_reports_flush()==AUDIO_OK && pressure_trace.reported && !pressure_trace.seen);
    puts("TX pressure endpoint MODEL: four bounded readonly brackets, explicit overflow/error, cold quiescent outlet only");return 0;
}
