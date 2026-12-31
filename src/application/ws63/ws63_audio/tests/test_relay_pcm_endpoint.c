/* Actual endpoint/public core/work slot; native transport, timer/kernel are fixtures. */
static void interrupt_generation(void);
static void collect_poll_hook(void);
#define TEST_PCM_GENERATION_HOOK interrupt_generation
#define TEST_PCM_COLLECT_HOOK collect_poll_hook
#define main legacy_endpoint_models_not_run
#include "test_pcm_endpoint.c"
#undef main
#include "los_event.h"
typedef void (*native_cb)(void *,uint32_t,void *);
static native_cb relay_queued,relay_cancel;
static void *relay_instance,*relay_arg;
static int relay_fsm;
void *g_gle_fsminst=&relay_fsm;
static unsigned irq_depth,relay_ran,relay_callbacks,scope_only,request_start,close_on_generation,flush_drain_early;
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
static unsigned continuation_inject;
#endif
static audio_result expected_source_error;
static audio_result order_receive_result=AUDIO_E_BUSY;
static uint64_t order_receive_due;
static uint32_t next_parent=30;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
static unsigned test_turn,bound_turn;
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
static unsigned play_calls,test_play,play_case,live_calls;
static int play_live(uint32_t parent,uint16_t conn)
{
    assert(parent==endpoint.parent_generation && conn==12);
    ++live_calls;
    return !(play_case==52 && play_calls);
}
audio_result audio_service_session_play_due(uint32_t parent,uint32_t stream,unsigned after_auth)
{
    assert(parent==endpoint.parent_generation && stream==endpoint.tx.generation);
    assert(after_auth==!test_turn);
    ++play_calls;
    if(play_case==53)return AUDIO_E_BUSY;
    assert(test_play && core.have_playout && core.next_playout==clock_us && !source_attempt.pending);
    core.next_playout+=10000;
    if(play_case==54) {
        order_receive_result=AUDIO_OK;
        order_receive_due=clock_us+100;
    }
    if(play_case==55)assert(audio_request_stop(&core,AUDIO_STOP_DRAIN)==AUDIO_OK);
    if(play_case==56){irq=1;ws63_native_work_notify_receive();irq=0;}
    if(play_case==57)clock_us+=endpoint.format.interval_us;
    /* Model a callback returning with no public credit. The separate
     * pressure fixture exercises real outstanding nodes and retirement. */
    if(play_case==62){assert(core.stats.credits==2);core.stats.credits=0;}
    return AUDIO_OK; /* callback and exact playback tested on real BODY separately */
}
#endif
int audio_service_session_pcm_turn(uint32_t parent,uint32_t stream,uint64_t origin,uint32_t ordinal,uint64_t now,unsigned edge,ws63_turn_edge *trace,const ws63_turn_callback *prior)
{
    assert(edge==1 || edge==2);(void)trace;(void)prior;
    assert(test_turn && parent==endpoint.parent_generation && stream==endpoint.tx.generation &&
        origin==endpoint.origin && ordinal==source_owner.prepared_index && now==clock_us);
    return 1; /* service timing and the real publish are exercised separately */
}
static int test_window_state=1;
static uint64_t test_wake_shift_us,test_claim_due_us;
int audio_service_session_pcm_window_open(uint32_t parent,uint32_t stream,uint64_t origin,uint32_t ordinal,uint64_t now)
{
    assert(parent==endpoint.parent_generation && stream==endpoint.tx.generation &&
        origin==endpoint.origin && ordinal==source_owner.prepared_index && now==clock_us);
    return test_window_state;
}
uint64_t audio_service_session_pcm_wake_due(uint32_t parent,uint32_t stream,uint64_t origin,uint32_t ordinal,uint32_t period_us)
{
    assert(parent==endpoint.parent_generation && stream==endpoint.tx.generation &&
        origin==endpoint.origin && period_us==endpoint.format.interval_us);
    return origin+(uint64_t)ordinal*period_us+(ordinal>=4u?test_wake_shift_us:0u);
}
uint64_t audio_service_session_pcm_claim_due(uint32_t parent,uint32_t stream,uint64_t origin,uint32_t ordinal,uint64_t now)
{
    assert(parent==endpoint.parent_generation && stream==endpoint.tx.generation &&
        origin==endpoint.origin && ordinal==endpoint.next);
    return test_claim_due_us>now?test_claim_due_us:0;
}
void audio_service_session_pcm_turn_bind(uint32_t ticket,unsigned edge)
{
    assert(ticket && !bound_turn && edge==test_turn && ticket==source_attempt.record.ticket);
    bound_turn=edge;
}
#endif
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
static unsigned internal_defer_once;
#endif
unsigned osal_irq_lock(void){return irq_depth++;}
void osal_irq_restore(unsigned k){assert(irq_depth==k+1);irq_depth=k;}
#ifdef WS63_AUDIO_PCM_RELAY_READY_PRIORITY
#include "los_task.h"
static unsigned preempt_with_prepare;
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
static unsigned try_pressure_claim;
static uint32_t pressure_done;
static unsigned try_host_claim;
static audio_result expire_during_host_admission(void *unused)
{
    assert(source_relay.claim_before_us>clock_us && source_owner.status.busy && core.source_borrows==1);
    clock_us=source_relay.claim_before_us;
    return source_owner_admit(unused);
}
#endif
uint16_t LOS_TaskPriGet(uint32_t tid)
{
    assert(irq_depth && (tid==11 || tid==15));
    return tid==11?10u:11u;
}
#endif
unsigned LOS_EventInit(EVENT_CB_S *e){assert(irq_depth);e->bits=0;return LOS_OK;}
unsigned LOS_EventWrite(EVENT_CB_S *e,unsigned bits){assert(irq_depth && bits==1);e->bits|=bits;return LOS_OK;}
unsigned LOS_EventRead(EVENT_CB_S *e,unsigned m,unsigned mode,unsigned ticks)
{
    assert(!irq_depth && !irq && task_id==11 && m==1 && mode==(LOS_WAITMODE_OR|LOS_WAITMODE_CLR) && ticks==1);
    unsigned hit=e->bits&m;e->bits&=~hit;
    return hit?hit:LOS_ERRNO_EVENT_READ_TIMEOUT;
}
void fsm_event_func_external(void *p,native_cb run,native_cb cancel,void *arg,uint32_t flag)
{
    assert(!irq_depth && !irq && (task_id==11
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
        || task_id==15
#endif
        ) && flag==1 && !relay_queued);
    relay_instance=p;relay_arg=arg;relay_queued=run;relay_cancel=cancel;
}
audio_result audio_ws63_host_next_receive(uint32_t generation,uint64_t *due)
{assert(task_id==15 && generation==core.generation && due);if(order_receive_result==AUDIO_OK)*due=order_receive_due;return order_receive_result;}
#ifdef WS63_AUDIO_PCM_SOURCE_TIMER
audio_result audio_service_session_body_held_rx(uint32_t generation)
{
    assert(!irq && task_id==15 && generation==core.generation && order_receive_result==AUDIO_OK && clock_us>=order_receive_due);
    order_receive_result=AUDIO_E_BUSY;
    return AUDIO_OK;
}
#endif
audio_result ws63_native_deadline_snapshot(ws63_deadline_snapshot *p)
{
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    *p=(ws63_deadline_snapshot){.generation=deadline_gen,.token=deadline_at_calls,
        .due_us=deadline_due,.active=deadline_active,.armed=deadline_active};return AUDIO_OK;
#else
    (void)p;return AUDIO_E_BUSY;
#endif
}
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
static unsigned idle_control_ready=1;
int audio_service_session_pcm_idle_eligible(uint32_t generation)
{assert(task_id==15 && generation==core.generation);return (int)idle_control_ready;}
int audio_ws63_relay_idle_ready(long owner,uint32_t generation)
{
    assert(irq_depth && !irq && owner==15);
    int ready=core.generation==generation && core.state==AUDIO_STREAMING && !core.pending && !core.polling;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(core.tx[i].state==1 || core.tx[i].state==3)ready=0;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(core.rx[i].state==1)ready=0;
    return ready;
}
audio_result ws63_native_deadline_future(long owner,uint32_t generation,uint32_t token,uint64_t due,uint64_t now)
{
    assert(irq_depth && !irq && owner==15);
    return deadline_active && generation==deadline_gen && token==deadline_at_calls &&
        due==deadline_due && now && now<due && due-now<=10000u?AUDIO_OK:AUDIO_E_BUSY;
}
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
static void relay_run(int cancel);
#endif
static void interrupt_generation(void)
{
    if(!close_on_generation)return;
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    if(close_on_generation==5) {
        close_on_generation=0;
        assert(source_owner.status.busy && !source_relay.running && !core.stats.tx_used);
        relay_run(0);
        assert(source_owner.status.busy && !core.stats.tx_used);
        return;
    }
#endif
    if(close_on_generation==2) {
        close_on_generation=0;
        assert(ws63_native_work_stop()==AUDIO_E_BUSY);return;
    }
    if(close_on_generation==3) {
        close_on_generation=0;
        assert(source_relay.running && !endpoint.relay_running && !endpoint.busy);
        task_id=15;endpoint_fault_set(AUDIO_E_CANCELLED,__LINE__);task_id=11;
        assert(!source_relay.lease && !source_owner.status.active && source_owner.status.busy);
        return;
    }
    if(close_on_generation==4) {
        close_on_generation=0;
        assert(source_relay.running && task_id==11);
        irq=1;ws63_native_work_notify_deadline();irq=0;
        return;
    }
    assert(source_relay.running && !endpoint.relay_running && !endpoint.busy);
#else
    assert(endpoint.relay_running);
#endif
    close_on_generation=0;
    assert(task_id==11 && !irq);
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);task_id=11;
}
/* The real legacy collection helper may run a full public poll when credit
 * is exhausted. Model its side effect, not a harmless counter-only stub. */
static void collect_poll_hook(void)
{
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    assert(try_pressure_claim && !core.stats.credits);
    if(pressure_done){
        assert(audio_backend_tx_done(&core,endpoint.tx.generation,pressure_done,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        pressure_done=0;
    }
    assert(audio_backend_poll_tx_completions(&core,endpoint.tx.generation)==AUDIO_OK);
    if(try_pressure_claim==3){
        order_receive_result=AUDIO_OK;order_receive_due=clock_us+300;
    }
#else
    assert(audio_poll(&core)==AUDIO_OK);
#endif
}
static void relay_host(void *unused)
{
    (void)unused;assert(task_id==15 && !irq_depth && !irq);++relay_callbacks;
    if(scope_only) {
        assert(ws63_native_work_source_scope(endpoint.parent_generation,endpoint.tx.generation,3000)==AUDIO_OK);return;
    }
#ifdef WS63_AUDIO_PCM_RELAY_READY_PRIORITY
    if(preempt_with_prepare) {
        unsigned shared=preempt_with_prepare==2;
        preempt_with_prepare=0;
        uint64_t due=endpoint.origin;
        assert(clock_us==due+400 && !source_attempt.pending && !relay_queued);
        if(shared) {
            /* An early source wake and a matching Host-only wake can alert the
             * worker, but neither authorizes this exact source preparation. */
            irq=1;ws63_native_work_observe_deadline(endpoint.tx.generation,1,due,due-1,1);
            ws63_native_work_observe_deadline(endpoint.tx.generation,2,due,clock_us,0);irq=0;
            task_id=11;assert(ws63_native_work_kick()==AUDIO_E_BUSY && !source_owner.prepared_done);task_id=15;
        }
        irq=1;ws63_native_work_observe_deadline(endpoint.tx.generation,
            shared?3u:WS63_SOURCE_TIMER_TOKEN_BIT+1,due,clock_us,shared);
        ws63_native_work_notify_deadline();irq=0;
        task_id=11;assert(ws63_native_work_kick()==AUDIO_E_BUSY);
        task_id=15;assert(source_owner.prepared_at==due+400 && !source_attempt.pending &&
            !core.stats.tx_used && core.stats.credits==2 && !source_owner.status.attempts && !relay_queued);
    }
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    uint64_t claim_host_due=UINT64_MAX;
    int took=0;
    unsigned pressure=try_pressure_claim;
    unsigned claim_prearms=prearm_calls,claim_pairs=paired_calls;
    if(try_pressure_claim) {
        unsigned mode=try_pressure_claim,previous=transmissions,checks=collect_requests;
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        took=audio_pcm_endpoint_claim_after_auth(endpoint.parent_generation,&claim_host_due,NULL);
#else
        took=audio_pcm_endpoint_claim_prepared(endpoint.parent_generation,&claim_host_due);
#endif
        assert(took==(mode<=2) && collect_requests==checks+1 && previous==transmissions);
        assert(endpoint.host_source_credit.checks==1 && !endpoint.host_source_credit.errors);
        if(took)assert(source_attempt.pending && source_attempt.record.prepared &&
            source_attempt.record.result==(mode==1?AUDIO_OK:AUDIO_E_NO_CREDIT));
        else {
            assert(!source_attempt.pending && !source_owner.status.attempts);
            uint64_t ignored=0;
            assert(audio_pcm_endpoint_claim_prepared(endpoint.parent_generation,&ignored)==0 && collect_requests==checks+1);
        }
        order_receive_result=AUDIO_E_BUSY;
        try_pressure_claim=0;
    }
    if(try_host_claim) {
        audio_pcm_play_pass pass={0};
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        pass.live=play_live;pass.connection=12;
#else
        (void)pass;
#endif
        unsigned expected=try_host_claim;try_host_claim=0;
        if(expected==1 || expected==5 || expected==6) {
            order_receive_result=AUDIO_OK;order_receive_due=clock_us+6000;
            prearm_result=expected==5?AUDIO_E_BUSY:AUDIO_OK;
        } else if(expected==2){
            order_receive_result=AUDIO_OK;order_receive_due=clock_us+300;
        } else if(expected==3) {
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
            if(!play_case)
#endif
                assert(audio_request_stop(&core,AUDIO_STOP_DRAIN)==AUDIO_OK);
        } else if(expected==4) {
            order_receive_result=AUDIO_OK;order_receive_due=clock_us+2700;
            source_owner.config.admit=expire_during_host_admission;
        }
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
        if(play_case>=51 && play_case<=63) {
            assert(!test_turn && !source_attempt.pending);
            if(play_case==58)source_owner.prepared_done=clock_us+1; /* stale observation */
            if(play_case==61)clock_us+=endpoint.format.interval_us; /* stale ordinal */
            core.have_playout=1;core.next_playout=clock_us+(play_case==59);
            order_receive_result=play_case==60?AUDIO_OK:AUDIO_E_BUSY;
            order_receive_due=clock_us+(play_case==60?1u:10000u);
        }
#endif
        if(test_turn) {
            assert(audio_pcm_endpoint_claim_turn(endpoint.parent_generation,&claim_host_due,3,NULL,&pass)==AUDIO_E_ARGUMENT);
            ws63_turn_edge trace={0};
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
            if(test_play) {
                core.have_playout=1;core.next_playout=clock_us;
                if(play_case==64 || play_case==65) {
                    order_receive_result=AUDIO_OK;
                    order_receive_due=clock_us+(play_case==64?8000u:0u);
                    test_turn=0;
                    assert(audio_pcm_endpoint_claim_after_auth(endpoint.parent_generation,&claim_host_due,&pass)==0);
                    assert(!pass.tried && !play_calls && !live_calls && order_receive_result==AUDIO_OK);
                    test_turn=1;
                } else {
                    order_receive_result=AUDIO_E_BUSY;order_receive_due=clock_us+10000; /* next sink */
                }
            }
#endif
            took=audio_pcm_endpoint_claim_turn(endpoint.parent_generation,&claim_host_due,test_turn,&trace,&pass);
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
            if(play_case==64) {
                assert(took && pass.tried && play_calls==1u && live_calls==2u &&
                    order_receive_result==AUDIO_OK && !trace.held_due && !trace.sink_due);
            } else if(play_case==65) {
                assert(took && pass.tried && play_calls==1u && live_calls==3u &&
                    order_receive_result==AUDIO_E_BUSY && !trace.held_due && !trace.sink_due);
                order_receive_due=clock_us+10000u;
            }
#endif
            if(bound_turn)assert(trace.reason[TURN_BOUND]==1);
            assert(bound_turn==(took?test_turn:0));
        } else
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        took=audio_pcm_endpoint_claim_after_auth(endpoint.parent_generation,&claim_host_due,&pass);
#else
        took=audio_pcm_endpoint_claim_prepared(endpoint.parent_generation,&claim_host_due);
#endif
#if defined(WS63_AUDIO_PCM_TX_RESERVE) && defined(WS63_AUDIO_PCM_RX_AFTER_LLCP)
        if(play_case>=51 && play_case<=63) {
            if(play_case==62) {
                assert(!took && !collect_requests && !core.stats.credits);
                core.stats.credits=2; /* end of read-window fixture */
            }
            if((play_case>=58 && play_case<62) || test_window_state<0)
                assert(!pass.tried && !play_calls && !live_calls);
            else assert(pass.tried && play_calls==1 && live_calls==(play_case==53?1u:2u));
            if(play_case==53) {
                ws63_turn_edge trace={0};
                assert(!audio_pcm_endpoint_claim_turn(endpoint.parent_generation,&claim_host_due,1,&trace,&pass));
                assert(play_calls==1 && trace.reason[TURN_PLAY]==1);
            }
        }
#endif
        if(expected==6)assert(!took && audio_pcm_endpoint_claim_prepared(endpoint.parent_generation,&claim_host_due)==0);
        assert(took==(expected==1 || expected==5));
        assert(claim_host_due==(took?order_receive_due:UINT64_MAX));
        assert(!took || (core.stats.tx_used==1 && source_attempt.pending &&
            !relay_queued && source_attempt.host_claimed));
#ifdef WS63_AUDIO_PCM_TX_RESERVE
        if(test_turn) {
            /* A second Host entry imports the one existing relay note. */
            assert(audio_pcm_endpoint_claim_turn(endpoint.parent_generation,&claim_host_due,1,NULL,&pass)==0);
            assert(!took || (core.stats.tx_used==1 && !source_attempt.pending &&
                endpoint.relay_pending && bound_turn==test_turn));
        }
#endif
        if(expected==4) {
            source_owner.config.admit=source_owner_admit;
            assert(source_owner.prepared_done && !source_owner.status.attempts && !source_owner.status.next &&
                !source_owner.status.busy && !core.source_borrows && !core.stats.tx_used &&
                core.stats.credits==2 && !source_attempt.pending);
        }
        order_receive_result=AUDIO_E_BUSY;
    }
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    if(source_hint_fixture) {
        uint64_t due=endpoint.origin;
        unsigned prior=source_deadline_calls;
        order_receive_result=AUDIO_OK;order_receive_due=due;
        assert(arm_stream_deadline(due,0)==AUDIO_OK && deadline_due==due && source_deadline_calls==prior);
        order_receive_due=due+1000;
        assert(arm_stream_deadline(due,0)==AUDIO_OK && deadline_due==due && source_deadline_calls==prior+1);
        assert(arm_stream_deadline(due,0)==AUDIO_OK && source_deadline_calls==prior+2); /* coalesces */
        order_receive_result=AUDIO_E_BUSY;source_hint_fixture=0;return;
    }
#endif
    if(request_start) {
        request_start=0;assert(audio_request(&core,AUDIO_START,NULL)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK);return;
    }
    unsigned ran=0;
    unsigned collected_before=collect_requests,transmitted_before=transmissions;
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    unsigned arms_before=deadline_at_calls,deferred_before=endpoint.arm_defer.deferred;
#endif
    const uint64_t *host_due=NULL;
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    unsigned preferred=0;uint64_t next_host=0;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,&next_host)==AUDIO_OK);
    if(preferred)host_due=&next_host;
#endif
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(took)host_due=&claim_host_due;
#endif
    int result=audio_pcm_endpoint_poll_priority(endpoint.parent_generation,&ran,host_due);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    if(took && !pressure)assert(prearm_calls==claim_prearms+1 && prearm_host_due==claim_host_due &&
        paired_calls==claim_pairs+(prearm_result==AUDIO_E_BUSY));
#endif
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    assert(!endpoint.arm_defer.before_flush);
    if(endpoint.arm_defer.deferred!=deferred_before) {
        assert(deadline_at_calls==arms_before && endpoint.arm_defer.pending);
    }
#endif
    assert(collect_requests==collected_before && transmissions==transmitted_before);
    if(expected_source_error) {
        if(!ran && !result)result=audio_pcm_endpoint_poll();
        assert(result==expected_source_error);expected_source_error=AUDIO_OK;clock_us+=500;return;
    }
    assert(result>=0);
    relay_ran=ran;
    if(ran) {
        ws63_source_partial p={.index=123},saved=p;
        assert(ws63_native_work_source_partial_read(0,&p)==AUDIO_E_BUSY && !memcmp(&p,&saved,sizeof(p)));
    }
    if(flush_drain_early){flush_drain_early=0;assert(audio_poll(&core)==AUDIO_OK);}
    unsigned queued=0;
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)queued|=core.tx[i].state==1;
    if(ran)assert(ws63_native_work_flush_begin()==AUDIO_OK);
    if(ran && queued)assert(ws63_native_work_flush_step(0)==AUDIO_OK);
    if(!ran)assert(audio_pcm_endpoint_poll()>=0);
    clock_us+=500;assert(audio_poll(&core)==AUDIO_OK);
    if(ran && queued) {
        assert(ws63_native_work_flush_step(1)==AUDIO_OK);
        assert(ws63_native_work_flush_step(2)==AUDIO_OK);
    }
    if(ran)assert(ws63_native_work_flush_end(AUDIO_OK)==AUDIO_OK);
#if defined(WS63_AUDIO_PCM_IDLE_TIMEOUT) || defined(WS63_AUDIO_PCM_SOURCE_WAKE_ONCE)
    assert(audio_pcm_endpoint_rearm_after_flush(endpoint.parent_generation)==AUDIO_OK);
#endif
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    if(ran)assert(audio_pcm_endpoint_rearm_after_flush(endpoint.parent_generation)==AUDIO_OK);
    assert(!endpoint.arm_defer.pending && !endpoint.arm_defer.invalid && !endpoint.arm_defer.saturated);
    assert(endpoint.arm_defer.deferred==endpoint.arm_defer.settled+endpoint.arm_defer.cancelled);
#endif
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
    if(ran && internal_defer_once) {
        internal_defer_once=0;assert(ws63_native_work_defer_control()==AUDIO_OK);
        assert(ws63_native_work_defer_control()==AUDIO_E_BUSY);
    }
#endif
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    if(continuation_inject){continuation_inject=0;irq=1;ws63_native_work_notify_receive();irq=0;}
#endif
}
static int relay_handoff_pending(void)
{
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    return source_attempt.pending || endpoint.relay_pending;
#else
    return endpoint.relay_pending!=0;
#endif
}
static void relay_run(int cancel)
{
    assert(relay_queued);native_cb cb=cancel?relay_cancel:relay_queued;relay_queued=NULL;
    task_id=15;cb(relay_instance,0,relay_arg);task_id=11;
}
static void relay_setup(unsigned node)
{
    task_id=11;assert(ws63_native_work_configure(relay_host,NULL)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK);
    assert(ws63_native_work_set_producer(audio_pcm_endpoint_produce,NULL)==AUDIO_OK);
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    assert(ws63_native_work_set_source_prepare(audio_pcm_endpoint_prepare)==AUDIO_OK);
#endif
    task_id=15;init_for_parent(node,next_parent++);
    /* The fixture bootstraps the endpoint outside execute. Establish its
     * observed scope in a real Host item BEFORE the future absolute source. */
    uint64_t origin=endpoint.origin;clock_us=origin-1000;
    task_id=11;scope_only=1;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);scope_only=0;
    clock_us=origin;
    generation_delay=250;relay_ran=0;
}
static void relay_finish(void)
{
    assert(!relay_queued && !endpoint.relay_running && !relay_handoff_pending());
    task_id=11;assert(ws63_native_work_stop()==AUDIO_OK);generation_delay=0;
}
static void source_and_cancel(unsigned node)
{
    relay_setup(node);uint64_t origin=endpoint.origin;
    unsigned arms=deadline_at_calls,collects=collect_requests;
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    irq=1;ws63_native_work_observe_deadline(endpoint.tx.generation,1,origin,origin-10,0);irq=0;
#endif
    task_id=11;assert(ws63_native_work_kick()==AUDIO_OK);
    assert(relay_handoff_pending());
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    /* The actual public copy is already owned by core; only the Host may
     * commit endpoint counters. Cancellation must not discard this note. */
    assert(!endpoint.submitted && !endpoint.source_run.generated && source_attempt.pending &&
        source_owner.status.accepted==1 && core.stats.submitted==1);
    assert(source_attempt.record.generated_us==origin+250 && !transmissions);
#else
    assert(endpoint.submitted==1 && endpoint.source_run.generated==1);
    assert(endpoint.relay_job.generated_us==origin+250 && !transmissions);
#endif
    assert(deadline_at_calls==arms && collect_requests==collects); /* no Host/timer use */
    uint8_t preserved[320];memcpy(preserved,core.tx[0].data,sizeof(preserved));
    memset(endpoint_pcm,0,sizeof(endpoint_pcm)); /* public submission owns its copy */
    /* A cancelled queued Host item must retain the source metadata/copy; a new
     * kick cannot generate the same SDU or overwrite its pending note. */
    relay_run(1);assert(relay_handoff_pending() && core.stats.tx_used==1);
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    irq=1;ws63_native_work_observe_deadline(endpoint.tx.generation,2,origin+10000,origin+50,0);irq=0;
#endif
    clock_us+=100;assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(relay_ran==1 && !relay_handoff_pending() && endpoint.submitted==1 && transmissions==1);
    assert(!memcmp(preserved,last_copy,sizeof(preserved)) && core.stats.credits==2);
    task_id=15;ws63_source_job_stats stats;ws63_source_job_sample sample;
    assert(ws63_native_work_source_read(0,&stats,&sample)==AUDIO_OK && sample.valid);
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    assert(sample.release.flags==1 && sample.release.token==1 && sample.release.due_us==origin &&
        sample.release.fired_us==origin-10 && sample.release.generation==sample.generation);
#endif
    assert(sample.producer_enter_us==origin && sample.producer_exit_us==origin+250 &&
        sample.host_enter_us==origin+350 && sample.host_exit_us==origin+850);
    assert(stats.max_job_us==850 && stats.max_callback_us==500 && stats.max_producer_us==250 &&
        stats.max_producer_to_host_us==100 && !stats.phase_invalid && !stats.rejected);
    relay_finish();
}
static void priority_and_epochs(void)
{
    relay_setup(1);uint64_t due=endpoint.origin;
    ws63_native_work_notify_receive();assert(ws63_native_work_kick()==AUDIO_OK);
    assert(!relay_handoff_pending() && !endpoint.submitted);relay_run(0);
    assert(!relay_ran && source_due_live()->deferred);
    source_host_due(clock_us);
    assert(ws63_native_work_kick()==AUDIO_OK && !endpoint.submitted);relay_run(0);
    source_host_due(0);
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());relay_run(0);
    assert(endpoint.submitted==1 && endpoint.relay_job.due_us==due); /* target never moved */
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    uint32_t saved=source_relay.generation;++source_relay.generation;
#else
    uint32_t saved=endpoint.tx.generation;++endpoint.tx.generation;
#endif
    clock_us=endpoint.origin+10000;
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending());
    /* Native epoch admission is not bypassed by a stale source plan. */
    #ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    source_relay.generation=saved;
#else
    endpoint.tx.generation=saved;
#endif
    relay_run(0);assert(endpoint.submitted==1);
    relay_finish();
}
static void source_due_identity(void)
{
    relay_setup(1);uint64_t origin=endpoint.origin;
    unsigned clocks=deadline_at_calls,collects=collect_requests;
    source_host_due(origin);
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending());
    assert(source_due_live()->wait.queries==1 && source_due_live()->wait.next==0);
    assert(deadline_at_calls==clocks && collect_requests==collects);
    relay_run(0);
    clock_us=origin+21000;source_host_due(clock_us);
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending());relay_run(0);
    source_host_due(0);clock_us=origin+22000;
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
    assert(endpoint.skip_records==1 && endpoint.skip[0].missed==2 && endpoint.skip[0].index==2 &&
        endpoint.skip[0].generation==endpoint.tx.generation && endpoint.skip[0].origin==origin &&
        endpoint.skip[0].observed==origin+22000 && endpoint.skip[0].period==10000 && !endpoint.skip[0].next);
    assert(endpoint.skip[0].wait.queries==2 && endpoint.skip[0].wait.first_us==origin &&
        endpoint.skip[0].wait.last_us==origin+21000 && endpoint.skip[0].wait.first_host_due==origin &&
        endpoint.skip[0].wait.last_host_due==origin+21000 && !source_due_live()->wait.queries &&
        source_due_live()->attempted==1 && source_due_live()->skipped==1 && source_due_live()->episodes==1 &&
        source_due_live()->deferred==2 && source_due_live()->host_only==2 && !source_due_live()->invalid);
    relay_run(0);
    clock_us=origin+30000;ws63_native_work_notify_receive();
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending());relay_run(0);
    task_id=15;source_run_closed(3);task_id=11;
    assert(source_due_live()->cancelled==1 && !source_due_live()->wait.queries &&
        source_due_live()->episodes==source_due_live()->attempted+source_due_live()->cancelled);
    relay_finish();

    /* Missing a wake/being preempted is distinct from an observed defer. */
    relay_setup(1);origin=endpoint.origin;clock_us=origin+20000;
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
    assert(endpoint.skip_records==1 && endpoint.skip[0].generation==endpoint.tx.generation &&
        endpoint.skip[0].next==0 && endpoint.skip[0].index==2 && !endpoint.skip[0].wait.queries);
    relay_run(0);relay_finish();
}
static void stop_before_host(unsigned node)
{
    relay_setup(node);assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    task_id=11;relay_run(0);
    assert(!relay_handoff_pending() && transmissions==0 && core.stats.tx_cancelled==1 && core.stats.credits==2);
    unsigned produced=endpoint.relay_produced;
    assert(core.stats.tx_used==0);
    /* Normal STOP retained READY/configuration. START through the same work
     * and public backend creates a new stream epoch, with no DISCOVER/OPEN. */
    uint32_t generation=core.generation;request_start=1;
    clock_us+=10000;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(core.state==AUDIO_STREAMING && endpoint.tx.generation==generation && !relay_handoff_pending() &&
        endpoint.relay_produced==produced);
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0); /* future source alignment */
    assert(!endpoint.source_alignment_pending);
    clock_us=endpoint.origin;assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(endpoint.relay_produced==produced+1 && transmissions==1 && core.stats.credits==2);
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.state==AUDIO_READY);
    assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&core)==AUDIO_OK);
    assert(core.state==AUDIO_DISCONNECTED && !core.stats.tx_used && !core.stats.rx_used && core.stats.credits==2);
    relay_finish();
}
static void generation_stop_and_credit(void)
{
    relay_setup(1);close_on_generation=1;
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
    assert(endpoint.rejected==1 && endpoint.reject_state==1 && !core.stats.tx_used && !endpoint.submitted);
    assert(endpoint.source_rejects[0].planned_us==endpoint.origin);
    relay_run(0);assert(core.state==AUDIO_READY && !endpoint.fault && core.stats.credits==2);
    relay_finish();
    relay_setup(1);
    uint8_t bytes[320]={0};uint32_t tickets[2];
    assert(audio_submit_before(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,clock_us+100000,&tickets[0])==AUDIO_OK);
    assert(audio_submit_before(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,clock_us+100000,&tickets[1])==AUDIO_OK);
    assert(ws63_native_work_kick()==AUDIO_OK && endpoint.reject_credit==1 && relay_handoff_pending());
    assert(core.stats.tx_used==2 && core.stats.credits==0 && !endpoint.submitted && !endpoint.fault);
    assert(endpoint.source_rejects[0].planned_us==endpoint.origin);
    relay_run(0);assert(core.stats.credits==2 && !core.stats.tx_used && transmissions==2);
    task_id=15;ws63_source_job_stats stats;
    assert(ws63_native_work_source_read(0,&stats,NULL)==AUDIO_OK && stats.flush_profiled==1 && !stats.flush_partial);
    relay_finish();
}
static void actual_total_budget(void)
{
    relay_setup(1);generation_delay=100000;
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
#ifdef WS63_AUDIO_PCM_SOURCE_OWNER
    assert(!endpoint.reject_expired && !endpoint.rejected && source_attempt.pending && source_owner.status.rejected==1);
#else
    assert(endpoint.reject_expired==1);
#endif
    assert(!endpoint.submitted && !core.stats.tx_used && core.stats.credits==2);
    expected_source_error=AUDIO_E_TIMEOUT;relay_run(0);task_id=15;
    ws63_source_job_stats stats;ws63_source_job_sample sample;
    assert(ws63_native_work_source_read(0,&stats,&sample)==AUDIO_OK);
    assert(stats.overrun==1 && stats.max_job_us==100500 && stats.max_callback_us==500 &&
        stats.max_producer_us==100000 && sample.result==AUDIO_E_TIMEOUT);
    relay_finish();
}
static void rejected_partial_identity(void)
{
    relay_setup(1);uint8_t bytes[320]={0};uint32_t tickets[2];
    task_id=15;
    for(unsigned i=0;i<2;i++)assert(audio_submit_before(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,clock_us+100000,&tickets[i])==AUDIO_OK);
    held=1;assert(audio_poll(&core)==AUDIO_OK && core.stats.tx_used==2 && !core.stats.credits);
    task_id=11;
    for(unsigned i=0;i<5;i++) {
        clock_us=endpoint.origin+10000u*i;
        assert(ws63_native_work_kick()==AUDIO_OK && endpoint.relay_job.result==AUDIO_E_NO_CREDIT);
        relay_run(0);
    }
    task_id=15;ws63_source_job_stats stats;ws63_source_partial partial,saved;
    assert(ws63_native_work_source_read(0,&stats,NULL)==AUDIO_OK);
    assert(stats.completed==5 && stats.flush_partial==5 && !stats.flush_profiled &&
        stats.partial_samples==4 && stats.partial_overflow==1);
    for(unsigned i=0;i<4;i++) {
        assert(ws63_native_work_source_partial_read(i,&partial)==AUDIO_OK);
        assert(partial.parent==endpoint.parent_generation && partial.generation==endpoint.tx.generation &&
            partial.index==i && !partial.ticket && partial.result==AUDIO_E_NO_CREDIT && partial.mask==7 &&
            !partial.steps && partial.valid && partial.flush_result==AUDIO_OK &&
            partial.due_us==endpoint.source_rejects[i].planned_us && partial.generated_us==endpoint.source_rejects[i].generated &&
            partial.host_enter_us<=partial.host_exit_us);
    }
    saved=partial;task_id=11;
    assert(ws63_native_work_source_partial_read(0,&partial)==AUDIO_E_CONTEXT && !memcmp(&partial,&saved,sizeof(partial)));
    task_id=15;irq=1;
    assert(ws63_native_work_source_partial_read(0,&partial)==AUDIO_E_CONTEXT && !memcmp(&partial,&saved,sizeof(partial)));irq=0;
    task_id=15;held=0;
    for(unsigned i=0;i<2;i++)assert(audio_backend_tx_done(&core,endpoint.tx.generation,tickets[i],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2 && !core.stats.tx_used);
    relay_finish();relay_setup(1);task_id=15;
    assert(ws63_native_work_source_partial_read(0,&partial)==AUDIO_E_ARGUMENT && !memcmp(&partial,&saved,sizeof(partial)));
    relay_finish();
    relay_setup(1);flush_drain_early=1;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);task_id=15;
    assert(ws63_native_work_source_partial_read(0,&partial)==AUDIO_OK && partial.result==AUDIO_OK &&
        partial.ticket==1 && partial.index==0 && !partial.steps && partial.mask==7 && partial.valid);
    relay_finish();
}
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
static void prepared_order_model(void)
{
    relay_setup(1);task_id=15;unsigned preferred=77;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && !preferred);
    task_id=11;assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
    task_id=15;
    uint64_t submitted_before=core.stats.submitted;uint64_t origin_before=endpoint.origin;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && preferred);
    uint32_t lead=AUDIO_WS63_PERIODIC_HOST_US+AUDIO_WS63_PERIODIC_CLOCK_US;
    order_receive_result=AUDIO_OK;order_receive_due=clock_us+lead;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && !preferred);
    ++order_receive_due;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && preferred);
    order_receive_result=AUDIO_E_STALE;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && !preferred);
    order_receive_result=AUDIO_E_BUSY;
    core.have_playout=1;core.next_playout=clock_us+lead;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && !preferred);
    ++core.next_playout;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && preferred);
    core.have_playout=0;
    for(unsigned i=0;i<4;i++)assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && preferred);
    assert(endpoint.tx_order.used==4 && endpoint.tx_order.preferred==7 && endpoint.tx_order.receive_urgent==1 &&
        endpoint.tx_order.sink_urgent==1 && endpoint.tx_order.unknown==1 && core.stats.submitted==submitted_before &&
        endpoint.origin==origin_before && core.stats.tx_used==1 && !transmissions);
    audio_state old_state=core.state;core.state=AUDIO_STOPPING;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && !preferred);core.state=old_state;
    preferred=77;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation+1u,&preferred,NULL)==AUDIO_E_STALE && preferred==77);
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,NULL,NULL)==AUDIO_E_ARGUMENT);
    uint64_t saved=clock_us;clock_us=UINT64_MAX;
    assert(audio_pcm_endpoint_prepared_tx_first(endpoint.parent_generation,&preferred,NULL)==AUDIO_OK && !preferred);clock_us=saved;
    task_id=11;relay_run(0);relay_finish();
}
#endif
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
static void internal_reason_model(void)
{
    relay_setup(1);uint64_t origin=endpoint.origin;internal_defer_once=1;
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());relay_run(0);
    assert(transmissions==1 && !internal_defer_once && !relay_handoff_pending());
    clock_us=origin+10000;source_host_due(0);
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending() && endpoint.submitted==2);
    assert(source_due_live()->internal_allowed==1 && endpoint.relay_job.due_us==origin+10000);
    relay_run(0);assert(transmissions==2 && core.stats.credits==2);
    /* Actual external control still wins over source preparation. */
    clock_us=origin+20000;ws63_native_work_notify_control();
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending() && endpoint.submitted==2);
    relay_run(0);
    internal_defer_once=1;assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());relay_run(0);
    /* Internal bit plus RX remains urgent, and uses the SAME queued slot. */
    clock_us=origin+30000;ws63_native_work_notify_receive();
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending() && endpoint.submitted==3);
    relay_run(0);
    internal_defer_once=1;assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());relay_run(0);
    clock_us=origin+40000;source_host_due(clock_us);
    assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending() && endpoint.submitted==4);
    assert(source_due_live()->internal_allowed==1);
    relay_run(0);source_host_due(0);
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());relay_run(0);
    assert(endpoint.submitted==5 && transmissions==5 && !endpoint.skipped && !source_due_live()->invalid);
    relay_finish();
}
#endif
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
static void deferred_wake_boundaries(void)
{
    relay_setup(1);task_id=15;
    unsigned arms=deadline_at_calls,tx=transmissions;uint64_t due=endpoint.origin+10000;
    endpoint.arm_defer.before_flush=1;
    assert(source_arm_before_flush(due)==AUDIO_OK && deadline_at_calls==arms && endpoint.arm_defer.pending);
    endpoint.arm_defer.before_flush=0;
    deadline_at_result=AUDIO_E_RESOURCE;
    assert(audio_pcm_endpoint_rearm_after_flush(endpoint.parent_generation)==AUDIO_E_RESOURCE &&
        endpoint.arm_defer.pending && !endpoint.arm_defer.settled && endpoint.post_flush.errors==1);
    deadline_at_result=AUDIO_OK;
    /* Missing epilogue must retain the ordinary arm on a later call, expose
     * invalid observation, and never declare the first attempt settled. */
    arms=deadline_at_calls;
    assert(source_arm_before_flush(due)==AUDIO_OK && deadline_at_calls==arms+1 &&
        endpoint.arm_defer.pending && endpoint.arm_defer.invalid==1 && transmissions==tx);
    endpoint.fault=AUDIO_E_STATE;
    assert(audio_pcm_endpoint_rearm_after_flush(endpoint.parent_generation)==AUDIO_OK &&
        !endpoint.arm_defer.pending && endpoint.arm_defer.cancelled==1 && !endpoint.arm_defer.settled);
    relay_finish();
}
#endif
#ifndef TEST_RELAY_PCM_ENTRY
#define TEST_RELAY_PCM_ENTRY main
#endif
int TEST_RELAY_PCM_ENTRY(void)
{
#ifdef WS63_AUDIO_PCM_DEFER_SOURCE_ARM
    deferred_wake_boundaries();
#endif
#ifdef WS63_AUDIO_PCM_INTERNAL_HANDOFF
    internal_reason_model();
#endif
#ifdef WS63_AUDIO_PCM_PREPARED_TX_FIRST
    prepared_order_model();
#endif
    source_due_identity();source_and_cancel(1);source_and_cancel(2);priority_and_epochs();stop_before_host(1);stop_before_host(2);
    generation_stop_and_credit();
    actual_total_budget();rejected_partial_identity();
#ifdef WS63_AUDIO_PCM_HOST_CONTINUATION
    relay_setup(1);continuation_inject=1;
    assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());relay_run(0);
    assert(relay_queued && !relay_handoff_pending() && endpoint.relay_produced==1 && transmissions==1);
    relay_run(0);task_id=15;ws63_host_continuation_stats continuation;
    assert(ws63_native_work_continuation_read(&continuation)==AUDIO_OK && continuation.posted==1 &&
        continuation.executed==1 && !continuation.cancelled && !continuation.queued && !continuation.overflow);
    assert(endpoint.relay_produced==1 && transmissions==1 && !core.stats.tx_used && core.stats.credits==2);
    relay_finish();
#endif
    assert(!irq_depth && !locked && !irq);
    puts("actual relay endpoint/core/work: copy, total time, cancellation, urgent Host and STOP gates pass; native/kernel fixtures");
    return 0;
}
