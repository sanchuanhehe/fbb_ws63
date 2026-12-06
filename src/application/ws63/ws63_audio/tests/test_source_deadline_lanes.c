#include <assert.h>
#include "../platform/ws63_native_deadline.c"

typedef struct {
    timer_callback_t callback;
    uintptr_t token;
    uint64_t target;
    unsigned running, starts, stops;
    int fail_start, fail_stop;
} fake_timer;

static fake_timer timers[2];
static uint64_t now;
static unsigned allocated, capacity, depth, wakes, hints, host_fires, source_fires, shared_fires;
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
static unsigned host_only_wakes;
#endif
static int irq;
static long tid;

unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned key) { assert(depth==key+1);depth=key; }
int osal_in_interrupt(void) { return irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void) { return now; }
uint32_t uapi_timer_get_max_us(void) { return 1000000; }

unsigned uapi_timer_create(timer_index_t index,timer_handle_t *handle)
{
    assert(index==TIMER_INDEX_1 && !irq && depth);
    if(allocated==capacity) { *handle=NULL;return 1; }
    *handle=&timers[allocated++];
    return ERRCODE_SUCC;
}

unsigned uapi_timer_start(timer_handle_t handle,uint32_t wait,timer_callback_t callback,uintptr_t token)
{
    fake_timer *timer=handle;
    assert(depth && !irq && !timer->running && wait>=50);
    if(timer->fail_start)return 1;
    ++timer->starts;
    timer->running=1;timer->target=now+wait;timer->callback=callback;timer->token=token;
    return ERRCODE_SUCC;
}

unsigned uapi_timer_stop(timer_handle_t handle)
{
    fake_timer *timer=handle;
    assert(depth && !irq);
    ++timer->stops;
    if(timer->fail_stop)return 1;
    timer->running=0;
    return ERRCODE_SUCC;
}

void ws63_native_work_observe_deadline(uint32_t generation,uint32_t token,uint64_t due,uint64_t fired,
    unsigned shared_source)
{
    const deadline_state *lane=token&WS63_SOURCE_TIMER_TOKEN_BIT?&source_deadline:&deadline;
    assert(irq && depth && generation==lane->stats.generation);
    assert(token==lane->token && due==lane->due && fired==now);
    if(shared_source){assert(lane==&deadline);++shared_fires;}
    if(lane==&deadline)++host_fires;else ++source_fires;
}
void ws63_native_work_notify_deadline(void) { assert(irq && depth);++wakes; }
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
void ws63_native_work_notify_host_deadline(void) { assert(irq && depth);++wakes;++host_only_wakes; }
#endif
void ws63_native_work_request_source_due(void) { assert(!irq && depth);++hints; }

static void deliver(timer_callback_t callback,uintptr_t token)
{
    irq=1;callback(token);irq=0;
}

static void fire(fake_timer *timer)
{
    assert(timer->running && now==timer->target);
    timer->running=0;
    deliver(timer->callback,timer->token);
}

static void reset(void)
{
    deadline=(deadline_state){0};source_deadline=(deadline_state){0};
    timers[0]=(fake_timer){0};timers[1]=(fake_timer){0};
    capacity=2;allocated=depth=wakes=hints=host_fires=source_fires=shared_fires=0;
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    host_only_wakes=0;
#endif
    irq=0;tid=11;now=1000000;
}

static void pending_host_does_not_delay_source(void)
{
    reset();
    capacity=1;
    assert(ws63_native_deadline_init()==AUDIO_E_RESOURCE && allocated==1);
    assert(ws63_native_deadline_begin(1)==AUDIO_E_RESOURCE);
    capacity=2;
    assert(ws63_native_deadline_init()==AUDIO_OK && allocated==2);
    assert(ws63_native_deadline_init()==AUDIO_OK && allocated==2);
    assert(ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    assert(ws63_native_deadline_stream_at(1,1002000,1001000,10000)==AUDIO_OK);
    assert(host->target==1001000 && source->target==1002000);
    tid=12;
    assert(ws63_native_deadline_stream_at(1,1003000,1001250,10000)==AUDIO_E_CONTEXT);
    tid=11;
    assert(ws63_native_deadline_stream_at(2,1003000,1001250,10000)==AUDIO_E_STALE);
    assert(ws63_native_deadline_stream_at(1,1003000,3000000,10000)==AUDIO_E_ARGUMENT);
    assert(ws63_native_deadline_at(1,3000000)==AUDIO_E_ARGUMENT);
    assert(host->starts==1 && source->starts==1 && !source->stops);
    now=1001000;fire(host);
    /* Host makes no timer API call between the two real IRQ wakeups. */
    now=1002000;fire(source);
    assert(wakes==2 && host_fires==1 && source_fires==1 && !hints);
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    assert(host_only_wakes==1);
#endif
    ws63_native_deadline_stats stats;
    ws63_native_deadline_get_source_stats(&stats);
    assert(stats.allocated==1 && stats.arms==1 && stats.fired==1 && !stats.late_max_us);
}

static void change_only_the_obligation_that_moved(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    assert(ws63_native_deadline_stream_at(1,1001000,1003000,10000)==AUDIO_OK);
    uintptr_t first=source->token;
    assert(ws63_native_deadline_stream_at(1,1001000,1002000,10000)==AUDIO_OK);
    assert(host->starts==2 && host->stops==1 && source->starts==1 && source->token==first);
    assert(ws63_native_deadline_stream_at(1,1001000,0,10000)==AUDIO_OK);
    assert(!host->running && source->running && source->token==first);
    assert(ws63_native_deadline_stream_at(1,1001000,1001000,10000)==AUDIO_OK);
    assert(host->running && !source->running);
    deliver(source->callback,first);
    assert(!wakes);
    now=1001000;fire(host);
    assert(wakes==1 && host_fires==1);
    assert(ws63_native_deadline_stream_at(1,now,0,10000)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    assert(source->token!=first && source->target==now+10000 && hints==1);
#else
    assert(source->token!=first && source->target==now+50 && hints==1);
#endif
    assert(ws63_native_deadline_stream_at(1,now,0,10000)==AUDIO_OK && hints==1 && source->starts==2);
    now=source->target;fire(source);
    assert(wakes==2 && host_fires==1);
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    assert(shared_fires==1 && !host_only_wakes);
#endif
}

static void cover_new_receive_without_moving_source(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK);
    assert(ws63_native_deadline_cover_rx(1,now+1000,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    assert(ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    assert(ws63_native_deadline_stream_at(1,now+2000,now+1500,10000)==AUDIO_OK);
    uintptr_t host_token=host->token,source_token=source->token;
    assert(ws63_native_deadline_cover_rx(2,now+900,WS63_RX_WAKE_ENTRY)==AUDIO_E_STALE);
    tid=12;assert(ws63_native_deadline_cover_rx(1,now+900,WS63_RX_WAKE_ENTRY)==AUDIO_E_CONTEXT);tid=11;
    irq=1;assert(ws63_native_deadline_cover_rx(1,now+900,WS63_RX_WAKE_ENTRY)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_deadline_cover_rx(1,0,WS63_RX_WAKE_ENTRY)==AUDIO_E_ARGUMENT);
    assert(ws63_native_deadline_cover_rx(1,now+1500,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    assert(ws63_native_deadline_cover_rx(1,now+1600,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    assert(host->token==host_token && host->starts==1 && !host->stops);
    assert(ws63_native_deadline_cover_rx(1,now+900,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    assert(host->token!=host_token && host->target==now+900 && deadline.stats.rx_entry_arms==1);
    assert(host->starts==2 && host->stops==1 && source->starts==1 && !source->stops);
    assert(source->token==source_token && source->target==now+2000);
    deliver(host->callback,host_token);
    assert(!wakes && !host_fires);
    now=host->target;fire(host);
    now=source->target;fire(source);
    assert(host_fires==1 && source_fires==1 && !hints);
    assert(ws63_native_deadline_stream_at(1,now+2000,now+2000,10000)==AUDIO_OK);
    assert(host->running && !source->running);
    host_token=host->token;
    assert(ws63_native_deadline_cover_rx(1,now+2000,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    assert(host->token==host_token && !source->running);
    assert(ws63_native_deadline_cover_rx(1,now+1000,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    assert(host->token!=host_token && host->target==now+1000 && source->target==now+2000);
    assert(deadline.stats.rx_entry_arms==2 && deadline.stats.rx_entry_splits==1 && !deadline.carries_source);
    deliver(host->callback,host_token);
    assert(wakes==2);
    now=host->target;fire(host);
    now=source->target;fire(source);
    assert(wakes==4 && host_fires==2 && source_fires==2);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
    assert(ws63_native_deadline_cover_rx(1,now+1000,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
}

static void preserve_original_arm_when_split_cannot_start(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0],*source=&timers[1];
    const uint64_t shared=now+2000;
    assert(ws63_native_deadline_stream_at(1,shared,shared,10000)==AUDIO_OK);
    uintptr_t token=host->token;
    now=shared-49;
    assert(ws63_native_deadline_cover_rx(1,now+1,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    now=shared;
    assert(ws63_native_deadline_cover_rx(1,shared-1,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    assert(host->running && host->token==token && !host->stops && !source->starts);
    fire(host);
    assert(wakes==1 && host_fires==1);
}

static void earlier_receive_replaces_only_live_future_host_arm(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    const uint64_t source_due=now+1000,host_due=now+2500;
    assert(ws63_native_deadline_stream_at(1,source_due,host_due,10000)==AUDIO_OK);
    const uintptr_t host_token=host->token,source_token=source->token;
    now=source_due;
    fire(source);
    assert(!source->running && !deadline.carries_source && host->token==host_token);
    now=0;
    assert(ws63_native_deadline_cover_rx(1,source_due+600,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    now=source_due;
    assert(ws63_native_deadline_cover_rx(1,now+600,WS63_RX_WAKE_FULL_POLL)==AUDIO_OK);
    assert(host->running && host->token!=host_token && host->target==now+600);
    assert(source->token==source_token && source->starts==1 && !source->stops);
    assert(ws63_native_deadline_cover_rx(1,now+800,WS63_RX_WAKE_FULL_POLL)==AUDIO_E_BUSY);
    assert(deadline.stats.rx_entry_arms==1 && !deadline.stats.rx_entry_splits &&
        deadline.stats.rx_entry_host_only==1 && deadline.stats.rx_full_calls==2 && deadline.stats.rx_full_arms==1);
    deliver(host->callback,host_token);
    assert(wakes==1 && !host_fires);
    now=host->target-49;
    const uintptr_t replacement=host->token;
    assert(ws63_native_deadline_cover_rx(1,now+1,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    now=host->target;
    assert(ws63_native_deadline_cover_rx(1,now-1,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    assert(host->token==replacement && host->stops==1 && !source->running &&
        deadline.stats.rx_entry_host_only==1);
    fire(host);
    assert(wakes==2 && host_fires==1 && source_fires==1);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
}

static void full_poll_leaves_due_receive_to_its_current_host_job(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0],*source=&timers[1];
    assert(ws63_native_deadline_cover_rx(1,now,WS63_RX_WAKE_FULL_POLL)==AUDIO_E_BUSY);
    assert(!host->starts && !source->starts);
    uint64_t shared=now+2000;
    assert(ws63_native_deadline_stream_at(1,shared,shared,10000)==AUDIO_OK);
    uintptr_t old=host->token;
    now+=500;
    assert(ws63_native_deadline_cover_rx(1,now-1,WS63_RX_WAKE_FULL_POLL)==AUDIO_E_BUSY);
    assert(host->token==old && host->target==shared && deadline.carries_source &&
        !source->starts && !host->stops);
    assert(ws63_native_deadline_cover_rx(1,now-1,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    assert(host->target==now+50 && source->target==shared && source->running);
    ws63_deadline_snapshot s;
    assert(ws63_native_deadline_snapshot(&s)==AUDIO_OK && s.arm_origin==WS63_ARM_RX_ENTRY && !s.fire_origin);
    now=host->target;fire(host);
    assert(ws63_native_deadline_snapshot(&s)==AUDIO_OK && s.fire_token==s.token && s.fire_origin==WS63_ARM_RX_ENTRY);
    assert(ws63_native_deadline_stream_at(1,shared,shared-400,10000)==AUDIO_OK);
    assert(ws63_native_deadline_snapshot(&s)==AUDIO_OK && s.arm_origin==WS63_ARM_STREAM &&
        s.fire_origin==WS63_ARM_RX_ENTRY && s.fire_token!=s.token);
    assert(deadline.stats.rx_full_due==2 && !deadline.stats.rx_full_arms);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
}

static void cover_after_the_earlier_host_target_fires(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0],*source=&timers[1];
    uint64_t earlier=now+200,receive=now+650,source_due=now+1500;
    assert(ws63_native_deadline_stream_at(1,source_due,earlier,10000)==AUDIO_OK);
    uintptr_t host_token=host->token,source_token=source->token;
    assert(ws63_native_deadline_cover_rx(1,receive,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    assert(ws63_native_deadline_cover_rx(1,receive,WS63_RX_WAKE_RETRY)==AUDIO_E_BUSY);
    assert(deadline.stats.rx_earlier==1 && !deadline.stats.rx_retry_arms &&
        host->token==host_token && host->running && !host->stops);
    now=earlier;fire(host);
    assert(ws63_native_deadline_cover_rx(1,receive,WS63_RX_WAKE_RETRY)==AUDIO_OK);
    assert(host->running && host->target==receive && host->token!=host_token &&
        deadline.stats.rx_retry_arms==1 && source->token==source_token && source->running && !source->stops);
    now=receive;fire(host);
    ws63_deadline_snapshot s;
    assert(ws63_native_deadline_snapshot(&s)==AUDIO_OK && s.fire_origin==WS63_ARM_RX_RETRY && s.fire_token==s.token);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
}

static void split_faults_keep_their_native_retirement(void)
{
    for(unsigned fault=0;fault<3;fault++) {
        reset();
        assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
        fake_timer *host=&timers[0],*source=&timers[1];
        const uint64_t shared=now+2000;
        assert(ws63_native_deadline_stream_at(1,shared,shared,10000)==AUDIO_OK);
        const uintptr_t token=host->token;
        if(fault==0)source->fail_start=1;
        else if(fault==1)host->fail_stop=1;
        else host->fail_start=1;
        assert(ws63_native_deadline_cover_rx(1,now+1000,WS63_RX_WAKE_ENTRY)==AUDIO_E_RESOURCE);
        assert(!deadline.stats.rx_entry_arms && !deadline.stats.rx_entry_splits);
        assert(deadline.stats.armed && source_deadline.stats.armed);
        if(fault==0)assert(host->running && host->token==token && !host->stops && !source->running);
        else assert(source->running && source->target==shared);
        deliver(host->callback,token);
        deliver(source_expired,source_deadline.token);
        assert(!wakes);
        host->fail_stop=0;
        assert(ws63_native_deadline_cancel()==AUDIO_OK && !source->running && !host->running);
        assert(ws63_native_deadline_quiescent()==AUDIO_E_RESOURCE);
    }
}

static void retire_both_and_reject_old_callbacks(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    assert(ws63_native_deadline_stream_at(1,1002000,1001000,10000)==AUDIO_OK);
    uintptr_t old=source->token;
    assert(ws63_native_deadline_at(1,1001500)==AUDIO_OK); /* STOP/DRAIN */
    assert(!source->running && host->target==1001500);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
    assert(ws63_native_deadline_begin(2)==AUDIO_OK);
    assert(ws63_native_deadline_stream_at(2,1003000,1002000,10000)==AUDIO_OK);
    deliver(source->callback,old);
    assert(wakes==0 && source->running);
    source->fail_stop=1;
    assert(ws63_native_deadline_cancel()==AUDIO_E_RESOURCE);
    assert(!host->running && source->running);
    deliver(source->callback,source->token);
    assert(wakes==0);
    assert(ws63_native_deadline_begin(3)==AUDIO_E_RESOURCE);
    source->fail_stop=0;
    assert(ws63_native_deadline_cancel()==AUDIO_OK && !source->running);
    assert(ws63_native_deadline_quiescent()==AUDIO_E_RESOURCE);
}

static void partial_arm_failure_preserves_retirement_work(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    host->fail_start=1;
    assert(ws63_native_deadline_stream_at(1,1002000,1001000,10000)==AUDIO_E_RESOURCE);
    assert(source->running && source_deadline.stats.armed && deadline.stats.armed);
    deliver(source->callback,source->token);
    assert(!wakes && source_deadline.stats.armed);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && !source->running && !deadline.stats.armed);
    assert(host->stops==1 && ws63_native_deadline_quiescent()==AUDIO_E_RESOURCE);
}

#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
static void shared_fire_updates_cadence_only_for_a_live_mature_source(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0],*source=&timers[1];
    const uint64_t due=now+2000;
    assert(ws63_native_deadline_stream_at(1,due,due,10000)==AUDIO_OK);
    uintptr_t early=host->token;
    now=due-100;host->running=0;deliver(host->callback,early);
    assert(!source_deadline.source_fired_due && !deadline.carries_source && shared_fires==1);
    assert(ws63_native_deadline_stream_at(1,due,due,10000)==AUDIO_OK);
    deliver(host->callback,early);
    assert(!source_deadline.source_fired_due && deadline.carries_source && wakes==1);
    now=due;fire(host);
    assert(source_deadline.source_fired_due==due && !deadline.carries_source && wakes==2 && shared_fires==2);
    /* A Host-only RX/DRAIN wake cannot credit a source even on its grid. */
    assert(ws63_native_deadline_at(1,due+10000)==AUDIO_OK);
    now=due+10000;fire(host);
    assert(source_deadline.source_fired_due==due && !source->running && wakes==3 && shared_fires==2);
    assert(deadline.stats.shared_source_fired==1 && !source_deadline.stats.shared_source_fired);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
    assert(ws63_native_deadline_begin(2)==AUDIO_OK && !source_deadline.source_fired_due);
    deliver(host->callback,early);
    assert(!source_deadline.source_fired_due && wakes==3);
}

static void prepared_source_reuses_only_the_current_host_arm(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    const uint64_t receive=1001500, next_source=1005000;
    assert(ws63_native_deadline_stream_at(1,1001000,receive,10000)==AUDIO_OK);
    uintptr_t host_token=host->token;
    assert(ws63_native_deadline_prearm_source(2,next_source,receive)==AUDIO_E_STALE);
    tid=12;assert(ws63_native_deadline_prearm_source(1,next_source,receive)==AUDIO_E_CONTEXT);tid=11;
    assert(ws63_native_deadline_prearm_source(1,next_source,receive+1)==AUDIO_E_BUSY);
    assert(ws63_native_deadline_prearm_source(1,next_source,0)==AUDIO_E_BUSY);
    assert(ws63_native_deadline_prearm_source(1,now,receive)==AUDIO_E_BUSY);
    assert(ws63_native_deadline_prearm_source(1,receive,receive)==AUDIO_E_BUSY);
    assert(source->starts==1 && !source->stops);
    now=1001000;fire(source);
    assert(ws63_native_deadline_prearm_source(1,receive,receive)==AUDIO_OK && !source->running);
    assert(ws63_native_deadline_prearm_source(1,next_source,receive)==AUDIO_OK);
    assert(host->token==host_token && host->target==receive && host->starts==1 && !host->stops);
    assert(source->target==next_source && source->starts==2 && !hints);
    /* Coincident prearm named the Host wake as source coverage. Do not
     * replace an independently armed next source just to split that pair. */
    assert(ws63_native_deadline_cover_rx(1,now+100,WS63_RX_WAKE_ENTRY)==AUDIO_E_BUSY);
    assert(host->token==host_token && source->target==next_source && !source->stops);
    assert(ws63_native_deadline_prearm_source(1,next_source-1,receive)==AUDIO_E_BUSY);
    now=receive;fire(host);
    assert(ws63_native_deadline_prearm_source(1,next_source,receive)==AUDIO_E_BUSY);
    assert(ws63_native_deadline_stream_at(1,next_source,receive+500,10000)==AUDIO_OK);
    assert(host->starts==2 && source->starts==2); /* post-flush updates only Host */
    assert(ws63_native_deadline_at(1,receive+3000)==AUDIO_OK && !source->running);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
}

static void fired_target_is_offered_once_without_rearming(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *host=&timers[0], *source=&timers[1];
    const uint64_t due=1001000;
    assert(ws63_native_deadline_stream_at(1,due,0,10000)==AUDIO_OK);
    uintptr_t token=source->token;
    /* A vendor callback before the absolute target allows a corrective arm. */
    now=due-200;
    source->running=0;
    deliver(source->callback,token);
    assert(wakes==1 && hints==0 && source_deadline.stats.early==1);
    assert(ws63_native_deadline_stream_at(1,due,0,10000)==AUDIO_OK && source->starts==2);
    now=due;
    fire(source);
    assert(wakes==2 && hints==0 && source_deadline.source_fired_due==due);
    /* Host still owes a sink/RX target. Do not spend the bounded reoffer
     * until that target was serviced. Its native wake stays independent. */
    assert(ws63_native_deadline_stream_at(1,due,due-1,10000)==AUDIO_OK);
    assert(host->running && source->target==due+10000 && hints==0);
    now+=50;fire(host);
    assert(ws63_native_deadline_stream_at(1,due,0,10000)==AUDIO_OK && hints==1);
    assert(ws63_native_deadline_stream_at(1,due,0,10000)==AUDIO_OK && hints==1);
    assert(source->starts==3 && source->running && source_deadline.stats.repeat_skipped==3);
    assert(ws63_native_deadline_stream_at(1,due+10000,0,10000)==AUDIO_OK);
    assert(source->running && source->starts==3);
    assert(ws63_native_deadline_stream_at(1,due,due,10000)==AUDIO_OK);
    assert(source->running && source->target==due+10000 && host->running);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
    assert(ws63_native_deadline_begin(2)==AUDIO_OK);
    assert(ws63_native_deadline_stream_at(2,due,0,10000)==AUDIO_OK && source->running);
}

static void missed_source_keeps_waking_on_its_absolute_grid(uint32_t period)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    fake_timer *source=&timers[1];
    const uint64_t old_due=1001000;
    assert(ws63_native_deadline_stream_at(1,old_due,0,period)==AUDIO_OK);
    for(unsigned i=0;i<45;i++) {
        /* No producer progress. A future source IRQ remains armed even if
         * the Host is behind and cannot offer the current slot immediately. */
        now=old_due+(uint64_t)i*period;
        fire(source);
        assert(ws63_native_deadline_stream_at(1,old_due,now,period)==AUDIO_OK);
        assert(source->running && source->target==now+period && hints==0);
        assert(ws63_native_deadline_stream_at(1,old_due,now,period)==AUDIO_OK);
        assert(source->starts==i+2 && source_fires==i+1);
        now+=50;fire(&timers[0]);
    }
    assert(source_deadline.stats.cadence_arms==45 && source->stops==0);
    now=old_due+45ull*period+period/4u; /* its IRQ is pending */
    uintptr_t token=source->token;
    assert(ws63_native_deadline_stream_at(1,old_due,0,period)==AUDIO_OK);
    assert(source->token==token && hints==0);
    source->running=0;deliver(source->callback,token);
    assert(ws63_native_deadline_stream_at(1,old_due,0,period)==AUDIO_OK && hints==1);
    assert(ws63_native_deadline_stream_at(1,old_due,0,period)==AUDIO_OK && hints==1);
    assert(source->target==old_due+46ull*period);
    assert(ws63_native_deadline_cancel()==AUDIO_OK && ws63_native_deadline_quiescent()==AUDIO_OK);
    assert(ws63_native_deadline_begin(2)==AUDIO_OK);
    assert(ws63_native_deadline_stream_at(2,now+1000,0,period)==AUDIO_OK && source->target==now+1000);
    deliver(source->callback,token);
    assert(source_fires==46);
}

static void source_cadence_shares_a_coincident_wake_and_checks_bounds(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    assert(ws63_native_deadline_stream_at(1,now,0,0)==AUDIO_E_ARGUMENT);
    assert(ws63_native_deadline_stream_at(1,now,0,1000001)==AUDIO_E_ARGUMENT);
    assert(!timers[0].starts && !timers[1].starts && !hints);
    /* Old source target was covered by a Host arm but never fired on its own.
     * When already an entire period late, do not rearm it at +50us. */
    const uint64_t old_due=now;
    now+=10700;
    uint64_t next=old_due+20000;
    assert(ws63_native_deadline_stream_at(1,old_due,next,10000)==AUDIO_OK);
    assert(timers[0].target==next && !timers[1].starts && hints==1);
    now=next;fire(&timers[0]);
    assert(ws63_native_deadline_stream_at(1,old_due,0,10000)==AUDIO_OK);
    assert(timers[1].target==next+10000 && hints==2);
    now=UINT64_MAX-1;
    assert(ws63_native_deadline_stream_at(1,now-10000,0,10000)==AUDIO_E_RESOURCE);
    assert(timers[1].starts==1 && hints==2);
}

static void split_a_coincident_wake_created_by_cadence(void)
{
    reset();
    assert(ws63_native_deadline_init()==AUDIO_OK && ws63_native_deadline_begin(1)==AUDIO_OK);
    const uint64_t old=now;
    now+=10700;
    const uint64_t shared=old+20000;
    assert(ws63_native_deadline_stream_at(1,old,shared,10000)==AUDIO_OK);
    assert(deadline.carries_source && !timers[1].running);
    uint64_t receive=now+1000;
    assert(ws63_native_deadline_cover_rx(1,receive,WS63_RX_WAKE_ENTRY)==AUDIO_OK);
    assert(timers[0].target==receive && timers[1].target==shared && deadline.stats.rx_entry_splits==1);
    assert(hints==1);
}
#endif

int main(void)
{
    pending_host_does_not_delay_source();
    change_only_the_obligation_that_moved();
    cover_new_receive_without_moving_source();
    preserve_original_arm_when_split_cannot_start();
    earlier_receive_replaces_only_live_future_host_arm();
    full_poll_leaves_due_receive_to_its_current_host_job();
    cover_after_the_earlier_host_target_fires();
    split_faults_keep_their_native_retirement();
    retire_both_and_reject_old_callbacks();
    partial_arm_failure_preserves_retirement_work();
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    shared_fire_updates_cadence_only_for_a_live_mature_source();
    prepared_source_reuses_only_the_current_host_arm();
    fired_target_is_offered_once_without_rearming();
    missed_source_keeps_waking_on_its_absolute_grid(10000);
    missed_source_keeps_waking_on_its_absolute_grid(20000);
    source_cadence_shares_a_coincident_wake_and_checks_bounds();
    split_a_coincident_wake_created_by_cadence();
#endif
    return 0;
}
