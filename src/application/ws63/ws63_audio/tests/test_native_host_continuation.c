/* Actual native_work, kernel/FSM/clock fixtures. No RF or latency guarantee. */
#define fsm_event_func_external legacy_native_enqueue
#define main unused_legacy_work_models
#include "test_native_work.c"
#undef main
#undef fsm_event_func_external
#include "../platform/ws63_native_work.c"
static unsigned producer_calls,app_calls,reason,again,inline_tail,cancel_tail,stop_tail,change_instance;
void fsm_event_func_external(void *i,test_work_handler fn,test_work_handler cleanup,void *a,uint32_t flag)
{
    assert(!depth && !irq);
    if(tid==7 && inline_tail){inline_tail=0;++posts;fn(i,0,a);return;}
    legacy_native_enqueue(i,fn,cleanup,a,flag);
}
static void produce(void *u)
{ assert(u==&fsm2 && tid==1 && ws63_native_work_producer_owned());++producer_calls; }
static void app(void *u)
{
    assert(u==&fsm2 && tid==7 && !irq && !depth && work.pending);++app_calls;
    if(reason&1u){irq=1;ws63_native_work_notify();irq=0;}
    if(reason&4u){irq=1;ws63_native_work_notify_deadline();irq=0;}
    if(reason&8u)ws63_native_work_notify_control();
    if(reason&16u){irq=1;ws63_native_work_notify_receive();irq=0;}
    if(!again)reason=0;
    if(cancel_tail){cancel_tail=0;drop_immediately=1;}
    if(stop_tail){stop_tail=0;assert(ws63_native_work_stop()==AUDIO_E_BUSY);}
    if(change_instance){change_instance=0;g_gle_fsminst=&fsm2;}
}
static ws63_host_continuation_stats stats(void)
{
    long old=tid;tid=7;ws63_host_continuation_stats s;
    assert(ws63_native_work_continuation_read(&s)==AUDIO_OK);tid=old;return s;
}
static void begin(void)
{
    assert(!queued && !work.pending && !depth);tid=1;irq=0;drop_immediately=0;
    assert(ws63_native_work_stop()==AUDIO_OK);g_gle_fsminst=&fsm1;
    assert(ws63_native_work_configure(app,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_set_producer(produce,&fsm2)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
}
int main(void)
{
    begin();reason=28;again=1;
    unsigned original_producers=producer_calls,original_apps=app_calls;
    assert(ws63_native_work_kick()==AUDIO_OK);void *old_arg=queued_arg;
    test_work_handler old_cancel=cancelled,old_execute=queued;
    run();assert(queued && work.pending && app_calls==original_apps+1 && producer_calls==original_producers+1);
    assert(queued_arg!=old_arg && (uintptr_t)queued_arg==(uintptr_t)old_arg+1u);
    ws63_host_continuation_stats s=stats();assert(s.posted==1 && !s.executed && s.queued && s.deadline==1 && s.control==1 && s.receive==1);
    old_cancel(NULL,221,old_arg);old_execute(&fsm1,0,old_arg);s=stats();
    assert(work.pending && queued && s.stale==2 && app_calls==original_apps+1);
    run();s=stats();assert(!queued && !work.pending && app_calls==original_apps+2 && producer_calls==original_producers+1 &&
        s.posted==1 && s.executed==1 && !s.queued && s.deferred==1 && work.dirty);
    /* A new relay kick owns a new bounded budget; a retirement-only wake is
     * still the original path, never a reason to occupy the Host repeatedly. */
    begin();reason=1;again=0;unsigned tail_posts=s.posted;
    assert(ws63_native_work_kick()==AUDIO_OK);run();s=stats();assert(!queued && !work.pending && s.posted==tail_posts);
    begin();reason=4;cancel_tail=1;
    assert(ws63_native_work_kick()==AUDIO_OK);run();s=stats();drop_immediately=0;
    assert(!queued && !work.pending && s.cancelled==1 && s.posted==s.executed+s.cancelled && work.dirty);
    begin();reason=16;inline_tail=1;unsigned before_apps=app_calls;
    assert(ws63_native_work_kick()==AUDIO_OK);run();s=stats();
    assert(!queued && !work.pending && app_calls==before_apps+1 && s.inline_refused==1 && s.cancelled==2 &&
        s.posted==s.executed+s.cancelled && work.dirty);
    begin();reason=8;stop_tail=1;tail_posts=s.posted;
    assert(ws63_native_work_kick()==AUDIO_OK);run();assert(!queued && !work.pending && !work.enabled && stats().posted==tail_posts);
    begin();reason=4;change_instance=1;
    assert(ws63_native_work_kick()==AUDIO_OK);run();assert(!queued && !work.pending && stats().posted==tail_posts);
    /* Reconfiguration never resets publication identity. */
    begin();reason=0;assert(ws63_native_work_kick()==AUDIO_OK);void *current=queued_arg;
    assert((uintptr_t)current>(uintptr_t)old_arg);old_cancel(NULL,221,old_arg);assert(work.pending);run();
    ws63_host_continuation_stats canary;memset(&canary,0xa5,sizeof(canary));s=canary;
    assert(ws63_native_work_continuation_read(&s)==AUDIO_E_CONTEXT && !memcmp(&s,&canary,sizeof(s)));
    irq=1;assert(ws63_native_work_continuation_read(&s)==AUDIO_E_CONTEXT && !memcmp(&s,&canary,sizeof(s)));irq=0;
    unsigned before_producers=producer_calls;work.stats.posted=UINT32_MAX;
    assert(ws63_native_work_kick()==AUDIO_E_RESOURCE && producer_calls==before_producers && !queued && !work.pending && stats().overflow);
    assert(ws63_native_work_stop()==AUDIO_OK && !depth);
    puts("actual native_work continuation: scalar identity; one async Host tail; no producer/callback recursion; kernel/native queue/time fixtures, no RF");
    return 0;
}
