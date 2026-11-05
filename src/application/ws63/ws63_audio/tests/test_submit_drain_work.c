/* Actual notification/Host bridge; only kernel event and FSM transport are
 * modeled. The atomic public-pool condition is tested separately. */
#define main retained_work_models
#include "test_native_work.c"
#undef main
#include "../platform/ws63_native_work.c"
static unsigned reasons,consume_while_pending;
static void notify_reasons(unsigned mask)
{
    if(mask&2u)ws63_native_work_notify_submission();
    if(mask&8u)ws63_native_work_notify_control();
    irq=1;
    if(mask&1u)ws63_native_work_notify();
    if(mask&4u)ws63_native_work_notify_deadline();
    if(mask&16u)ws63_native_work_notify_receive();
    irq=0;
}
static void drain_tick(void *u)
{
    assert(u==&fsm2 && tid==7 && !irq && !depth);++calls;
    unsigned mask=reasons;reasons=0;notify_reasons(mask);
    unsigned key=osal_irq_lock(); /* same exclusion as the caller's empty-pool check */
    assert(ws63_native_work_submission_drained()==AUDIO_OK);
    osal_irq_restore(key);
    ws63_submit_drain_stats s;ws63_native_work_submission_stats(&s);
    assert(s.source_mask==(mask&~2u));
#ifdef WS63_AUDIO_PCM_R1_FAILURES
    ws63_host_snapshot h;assert(ws63_native_work_snapshot(&h)==AUDIO_OK && h.dirty==!!s.source_mask);
#endif
    if(consume_while_pending) {
        consume_while_pending=0;tid=1;
        assert(ws63_native_work_wait()==AUDIO_OK);
        assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY);tid=7;
    }
}
int main(void)
{
    g_gle_fsminst=&fsm1;
    assert(ws63_native_work_configure(drain_tick,&fsm2)==AUDIO_OK && ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_submission_drained()==AUDIO_E_CONTEXT);
    const unsigned other[]={0,1,4,8,16,29};
    for(unsigned i=0;i<sizeof(other)/sizeof(other[0]);i++) {
        ws63_submit_drain_stats before,after;ws63_native_work_submission_stats(&before);
        reasons=other[i]|2u;consume_while_pending=i&1u;
        assert(ws63_native_work_kick()==AUDIO_OK);run();
        ws63_native_work_submission_stats(&after);
        assert(after.cleared==before.cleared+1 && after.source_mask==other[i]);
        unsigned was=posts;
        audio_result wait=ws63_native_work_wait();
        if(other[i]) {
            assert(wait==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_OK && posts==was+1);run();
        } else {
            assert(wait==AUDIO_OK || wait==AUDIO_E_TIMEOUT);
            assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY && posts==was);
        }
    }
    /* Submission arriving AFTER the empty check publishes a new reason and
     * cannot be discarded merely because an earlier submission was drained. */
    ws63_native_work_notify_submission();
    assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_OK);run();
    /* A timeout/bootstrap still drives control progress without notifications. */
    unsigned was=posts;assert(ws63_native_work_kick()==AUDIO_OK);run();assert(posts==was+1);
    tid=99;assert(ws63_native_work_kick_notified()==AUDIO_E_CONTEXT);
    assert(ws63_native_work_submission_drained()==AUDIO_E_CONTEXT);tid=1;
    irq=1;assert(ws63_native_work_kick_notified()==AUDIO_E_CONTEXT && ws63_native_work_submission_drained()==AUDIO_E_CONTEXT);irq=0;
    /* Saturation is evidence loss only, never a wake/credit ownership change. */
    submit_drain.checks=UINT32_MAX;reasons=2;
    assert(ws63_native_work_kick()==AUDIO_OK);run();
    assert(submit_drain.checks==UINT32_MAX && submit_drain.saturated && !work.dirty);
    assert(ws63_native_work_stop()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_STATE);
    assert(ws63_native_work_configure(drain_tick,&fsm2)==AUDIO_OK && ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY); /* old event bits cannot resurrect work */
    assert(ws63_native_work_stop()==AUDIO_OK);
    puts("Submission notification drain model PASS: other reasons, pending wake, race, fallback, stop and saturation; no RF proof");return 0;
}
