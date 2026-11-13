/* Actual engine/endpoint and journal; control/native release are models. */
#define WS63_AUDIO_PCM_RESTART 1
#define main retained_endpoint_model
#include "test_pcm_endpoint.c"
#undef main
static int channel_released,control_pending=1;
#ifdef WS63_AUDIO_PCM_BASELINE_JOURNAL
static unsigned parent_retired;
audio_result audio_service_session_reports_ready(uint32_t parent)
{ assert(parent==endpoint.parent_generation);return parent_retired?AUDIO_OK:AUDIO_E_BUSY; }
#endif
audio_result audio_service_session_report_ready(uint32_t parent)
{assert(parent==endpoint.parent_generation);return channel_released && !control_pending?AUDIO_OK:AUDIO_E_BUSY;}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned node=(unsigned)(argv[1][0]-'0');assert(node==1 || node==2);
    init(node);assert(!endpoint.journal_result && !event_lines); /* no hot callback output */
    for(unsigned cycle=0;cycle<2;cycle++) {
        assert(endpoint.phase==STREAM);
#ifdef WS63_AUDIO_PCM_COLD_CONTROL
        assert(cycles[cycle].handler.entry_us && cycles[cycle].handler.entry_us<=cycles[cycle].trace_start &&
            cycles[cycle].trace_start<=cycles[cycle].handler.return_us);
#endif
        for(unsigned i=0;i<100;i++) {
            clock_us=endpoint.origin+(uint64_t)i*10000;
            assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);inject(i,cycle*1000+i,0);
        }
        clock_us=endpoint.origin+1000000;
        if(node==1)assert(audio_pcm_endpoint_poll()==0);
        else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
        assert(poll_stop_tail()==AUDIO_OK && completed_cycles==cycle+1 && !stream_prints && !endpoint.fault && !event_lines);
        assert(!core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
        if(!cycle) {
            ++clock_us;assert(audio_pcm_endpoint_poll()==0 && audio_poll(&core)==AUDIO_OK);align_source();
        }
    }
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && audio_get_state(&core)==AUDIO_DISCONNECTED);
#ifdef WS63_AUDIO_PCM_BASELINE_JOURNAL
    assert(audio_pcm_endpoint_poll()==1 && endpoint.report_captured && !report_count && !event_lines);
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && !event_lines);
    channel_released=1;control_pending=0; /* local release alone is insufficient */
    assert(audio_pcm_endpoint_reports_flush()==AUDIO_E_BUSY && !event_lines);
    parent_retired=1;unsigned loops=0;
    audio_result r;
    do {
        ++clock_us;assert(audio_poll(&core)==AUDIO_OK);
        r=audio_pcm_endpoint_reports_flush();assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
        assert(++loops<=WS63_CONTROL_JOURNAL_CAPACITY+2);
    } while(r==AUDIO_E_BUSY);
    assert(loops>2 && report_count==1 && !endpoint.fault && event_lines==8 && endpoint.report_emitted);
#else
    assert(audio_pcm_endpoint_poll()==0 && !endpoint.report_captured && !report_count); /* actual release fence */
    channel_released=1;
    for(unsigned i=0;i<3;i++)assert(audio_pcm_endpoint_poll()==0 && !event_lines && !endpoint.report_captured);
    control_pending=0;
    unsigned loops=0;
    while(!endpoint.report_captured) {
        ++clock_us;assert(audio_poll(&core)==AUDIO_OK); /* ordinary owner, never recursion */
        int result=audio_pcm_endpoint_poll();assert(result==0 || result==1);
        assert(++loops<=WS63_CONTROL_JOURNAL_CAPACITY+2);
    }
    assert(loops>2 && report_count==1 && !endpoint.fault && event_lines==8);
#endif
    assert(audio_pcm_endpoint_poll()==1 && report_count==1);
    puts("Two-stream formal endpoint cold control model; no native wire/RF claim");return 0;
}
