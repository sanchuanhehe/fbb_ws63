/* Actual work slot/event-write/execute code, kernel and source clocks modeled. */
#define main legacy_work_models
#include "test_native_work.c"
#undef main
static unsigned handoff_runs;
static void handoff_tick(void *user)
{
    assert(user==&fsm2 && !depth && !irq && tid==7);
    ++handoff_runs;
    if(handoff_runs==2)return; /* actual next callback progresses, no new source */
    assert(ws63_native_work_defer_control()==AUDIO_E_STATE); /* no owned source */
    assert(ws63_native_work_source_scope(777,777,3000)==AUDIO_OK);
    uint64_t start=uapi_tcxo_get_us(),generated=uapi_tcxo_get_us();
    assert(ws63_native_work_source_inputs(777,777,1,start,generated,1)==AUDIO_OK);
    assert(ws63_native_work_source_mark(777,777,1,77,start,generated,AUDIO_OK)==AUDIO_OK);
    assert(ws63_native_work_defer_control()==AUDIO_E_STATE); /* no returned flush */
    assert(ws63_native_work_flush_begin()==AUDIO_OK);
    assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);
    irq=1;assert(ws63_native_work_defer_control()==AUDIO_E_CONTEXT);irq=0;
    tid=1;assert(ws63_native_work_defer_control()==AUDIO_E_CONTEXT);tid=7;
    unsigned before=posts;
    event_failure=1;assert(ws63_native_work_defer_control()==AUDIO_E_RESOURCE);event_failure=0;
    assert(posts==before && ws63_native_work_kick()==AUDIO_E_BUSY);
    assert(ws63_native_work_defer_control()==AUDIO_OK);
    assert(ws63_native_work_defer_control()==AUDIO_E_BUSY); /* one event per post */
    assert(posts==before && ws63_native_work_kick()==AUDIO_E_BUSY); /* pending still borrowed */
    ws63_native_work_notify_submission();
#ifdef WS63_AUDIO_PCM_SUBMIT_DRAIN
    assert(ws63_native_work_submission_drained()==AUDIO_OK); /* preserve CONTROL */
#endif
    tid=1;assert(ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_E_BUSY);tid=7;
}
int main(void)
{
    assert(legacy_work_models()==0);
    assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_configure(handoff_tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_defer_control()==AUDIO_E_STATE);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(handoff_runs==1 && ws63_native_work_wait()==AUDIO_OK); /* exit rearm */
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(handoff_runs==2 && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    assert(ws63_native_work_stop()==AUDIO_OK);
    puts("Actual source/control event handoff: checked wake, one borrowed slot, exit rearm, original wake selection; kernel/media fixtures, no RF");
    return 0;
}
