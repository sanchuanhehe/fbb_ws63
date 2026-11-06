/* Real work/Host-stage owners and existing lifecycle fixtures. Metadata only. */
#define WS63_STAGE_TEST_MAIN legacy_stage_main
#include "test_host_stages.c"
#undef WS63_STAGE_TEST_MAIN
static unsigned history_round;
static void history_tick(void *u)
{
    assert(u==&fsm2 && tid==7 && !depth && !irq);
    ws63_host_snapshot first,copy,last;
    assert(ws63_native_work_snapshot(&first)==AUDIO_OK && first.running);
    assert(first.history.post==first.post && !first.history.used && !first.history.seen && !first.history.errors);
    uint64_t before=trace_now;
    assert(ws63_native_work_stage(WS63_STAGE_ENTRY)==AUDIO_OK && trace_now==before+10);
    assert(ws63_native_work_stage(WS63_STAGE_SSAP)==AUDIO_OK);
    trace_now+=1500; /* includes preemption/waiting, never called pure CPU */
    assert(ws63_native_work_stage(WS63_STAGE_LLCP)==AUDIO_OK);
    before=trace_now;assert(ws63_native_work_snapshot(&copy)==AUDIO_OK && trace_now==before+10);
    assert(copy.history.used==3 && copy.history.seen==3 && !copy.history.errors && copy.history.post==copy.post);
    assert(copy.history.points[0].stage==WS63_STAGE_ENTRY && copy.history.points[1].stage==WS63_STAGE_SSAP &&
        copy.history.points[2].stage==WS63_STAGE_LLCP && copy.history.points[2].at_us>copy.history.points[1].at_us+1500);
    for(unsigned i=0;i<copy.history.used;i++) {
        assert(copy.history.points[i].at_us>=copy.host_enter_us && copy.history.points[i].at_us<=copy.captured_us);
        if(i)assert(copy.history.points[i].mark>copy.history.points[i-1].mark);
    }
    irq=1;assert(ws63_native_work_stage(WS63_STAGE_PUBLIC)==AUDIO_E_CONTEXT);irq=0;
    tid=1;assert(ws63_native_work_stage(WS63_STAGE_PUBLIC)==AUDIO_E_CONTEXT);tid=7;
    assert(ws63_native_work_snapshot(&last)==AUDIO_OK && last.history.used==3 && !last.history.errors);
    assert(ws63_native_work_stage(WS63_STAGE_PUBLIC)==AUDIO_OK);
    assert(ws63_native_work_snapshot(&last)==AUDIO_OK && last.history.used==4);
    assert(copy.history.used==3 && copy.history.points[2].stage==WS63_STAGE_LLCP); /* owned immutable copy */
    if(!history_round) {
        for(unsigned i=4;i<WS63_HOST_HISTORY_POINTS+5;i++)assert(ws63_native_work_stage(WS63_STAGE_CHANNEL)==AUDIO_OK);
        assert(ws63_native_work_snapshot(&last)==AUDIO_OK && last.history.used==32 && last.history.seen==37 && !last.history.errors);
        assert(ws63_native_work_stage(0)==AUDIO_E_ARGUMENT);
        assert(ws63_native_work_snapshot(&last)==AUDIO_OK && last.history.errors && last.history.seen==37);
    }
    ++history_round;
}
int main(void)
{
    assert(legacy_stage_main()==0);
    assert(ws63_native_work_configure(history_tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    tid=7;ws63_host_snapshot after;
    assert(ws63_native_work_snapshot(&after)==AUDIO_OK && !after.running && !after.history.post && !after.history.used);tid=1;
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(history_round==2 && ws63_native_work_stop()==AUDIO_OK);
    puts("Bounded same-post stage history PASS; original clock-read counts/lifecycle retained, no CPU/RF bound");return 0;
}
