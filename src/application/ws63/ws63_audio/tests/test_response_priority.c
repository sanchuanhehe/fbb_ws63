/* Run the real Host/stage/observer lifecycle, including Host preemption inside
 * enqueue, then verify a failed priority application cannot publish work. */
#define main response_legacy_main
#include "test_native_work.c"
#undef main
int main(void)
{
    assert(response_legacy_main()==0);
    ws63_native_work_stats before,after;
    ws63_native_work_get_stats(&before);
    unsigned began=observer_begins,ended=observer_ends;
    wrong_relay_priority=1;
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_E_STATE);
    assert(observer_begins==began && ws63_native_work_kick()==AUDIO_E_STATE);
    wrong_relay_priority=0;
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);
    unsigned ran=calls;
    wrong_host_priority=1;run();wrong_host_priority=0;
    ws63_native_work_get_stats(&after);
    assert(calls==ran && after.context_errors==before.context_errors+1);
    assert(ws63_native_work_wait()==AUDIO_E_STATE);
    assert(ws63_native_work_stop()==AUDIO_OK && observer_ends==ended+1 && observer_begins==began+1);
    assert(ws63_native_work_configure(tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(calls==ran+1 && ws63_native_work_stop()==AUDIO_OK);
    puts("Response priority mismatch/owner/restart model PASS; no RTOS response bound");
    return 0;
}
