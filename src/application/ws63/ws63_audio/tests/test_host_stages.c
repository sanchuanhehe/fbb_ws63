/* Exercise the real coalesced Host implementation and all existing lifecycle
 * cases; this is metadata/context coverage, not kernel/RF timing evidence. */
#define main legacy_work_main
#include "test_native_work.c"
#undef main

static unsigned stage_round;
static void stage_tick(void *user)
{
    assert(user==&fsm2 && tid==7 && !depth && !irq);
    ws63_host_snapshot first,marked,after;
    assert(ws63_native_work_snapshot(&first)==AUDIO_OK && first.running);
    assert(!first.stage && !first.stage_post && !first.stage_begin_us);
    assert(ws63_native_work_stage(WS63_STAGE_ROOT_RX)==AUDIO_OK);
    assert(ws63_native_work_snapshot(&marked)==AUDIO_OK);
    assert(marked.stage==WS63_STAGE_ROOT_RX && marked.stage_post==marked.post);
    assert(marked.host_enter_us<=marked.stage_begin_us && marked.stage_begin_us<=marked.captured_us);
    assert(marked.stage_marks>first.stage_marks);
    irq=1;assert(ws63_native_work_stage(WS63_STAGE_PERIODIC)==AUDIO_E_CONTEXT);irq=0;
    tid=1;assert(ws63_native_work_stage(WS63_STAGE_PERIODIC)==AUDIO_E_CONTEXT);tid=7;
    assert(ws63_native_work_snapshot(&after)==AUDIO_OK);
    assert(after.stage==marked.stage && after.stage_begin_us==marked.stage_begin_us &&
        after.stage_marks==marked.stage_marks && after.stage_errors==marked.stage_errors);
    trace_now+=2100; /* waiting/IRQ time remains in the observed interval */
    assert(ws63_native_work_stage(WS63_STAGE_PERIODIC)==AUDIO_OK);
    assert(ws63_native_work_snapshot(&after)==AUDIO_OK && after.stage==WS63_STAGE_PERIODIC);
    assert(after.stage_begin_us>marked.stage_begin_us+2100);
#ifdef WS63_AUDIO_PCM_CONTROL_DUE
    assert(WS63_HOST_STAGE_VERSION==2 && WS63_HOST_STAGE_LAST==24);
    assert(ws63_native_work_stage(WS63_STAGE_CONTROL_LLCP)==AUDIO_OK);
    assert(ws63_native_work_stage(WS63_STAGE_CONTROL_AUTH)==AUDIO_OK);
    assert(ws63_native_work_snapshot(&after)==AUDIO_OK && after.stage==WS63_STAGE_CONTROL_AUTH);
    assert(ws63_native_work_stage(25)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_snapshot(&marked)==AUDIO_OK && !marked.stage);
#endif
    if(!stage_round) {
        assert(ws63_native_work_stage(0)==AUDIO_E_ARGUMENT);
        assert(ws63_native_work_snapshot(&after)==AUDIO_OK && !after.stage && !after.stage_post &&
            !after.stage_begin_us && after.stage_errors==marked.stage_errors+1);
        assert(ws63_native_work_stage(WS63_STAGE_ENTRY)==AUDIO_OK);
        assert(ws63_native_work_snapshot(&marked)==AUDIO_OK);
        uint64_t saved_clock=trace_now;
        trace_now=marked.stage_begin_us-20;
        assert(ws63_native_work_stage(WS63_STAGE_SSAP)==AUDIO_E_DATA);
        trace_now=saved_clock+100;
        assert(ws63_native_work_snapshot(&after)==AUDIO_OK && !after.stage &&
            after.stage_errors==marked.stage_errors+1);
        saved_clock=trace_now;trace_now=UINT64_MAX-9; /* next sample wraps to zero */
        assert(ws63_native_work_stage(WS63_STAGE_SSAP)==AUDIO_E_DATA);
        trace_now=saved_clock+100;
        assert(ws63_native_work_snapshot(&after)==AUDIO_OK && !after.stage);
        assert(ws63_native_work_stage(WS63_STAGE_ENTRY)==AUDIO_OK);
    }
    ++stage_round;
}
#ifndef WS63_STAGE_TEST_MAIN
#define WS63_STAGE_TEST_MAIN main
#endif
int WS63_STAGE_TEST_MAIN(void)
{
    assert(legacy_work_main()==0);
    assert(ws63_native_work_stage(WS63_STAGE_ENTRY)==AUDIO_E_CONTEXT);
    assert(ws63_native_work_configure(stage_tick,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    tid=7;ws63_host_snapshot after;
    assert(ws63_native_work_snapshot(&after)==AUDIO_OK && !after.running &&
        !after.stage && !after.stage_post && !after.stage_begin_us);tid=1;
    assert(ws63_native_work_kick()==AUDIO_OK);run(); /* no stale stage across posts */
    assert(stage_round==2 && ws63_native_work_stop()==AUDIO_OK);
    puts("Host stage context/reset/invalid-clock model passed; no RF/WCET claim");
    return 0;
}
