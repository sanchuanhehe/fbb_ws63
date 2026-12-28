/* Fixtures for test_peer_configure.c only. One fresh process per case.
 * Simulated time, SSAP transport, SDK handle lookups, ICB delivery and credit.
 * The owner, PCM generator, path admission, HCI wrapper and sink run real C. */
#include <stdio.h>
#include <pthread.h>
static unsigned posted,freed,taken;
static unsigned fault_sleeps;
static uint64_t stop_wake;
static bool preempt_after_sample;
static void delay_response(uint8_t opcode)
{
    if(opcode!=delayed_method)return;
    if(method_delay==BEFORE_LOCK) {
        preempt_after_sample=true;
        return;
    }
    if(method_delay==SLOW_WAKE || method_delay==BACKSTEP) {
        assert(opcode==AUDIO_AS_STOP);
        stop_wake=tick+(method_delay==SLOW_WAKE?2000001u:499u);
        tick+=500; /* first poll after submission */
        return;
    }
    tick+=(opcode==AUDIO_AS_STOP?1999999u:2499999u)+(method_delay-BEFORE_LIMIT);
}
static bool invalid_clock;
static bool member_down, local_gate;
static bool dispatching;
static uint64_t submitted[2], response_due;
bool hi3372_control_media_pristine_locked(uint32_t gen,uint16_t conn)
{
    return gen==9 && conn==12 && !posted && !taken && !reverse_received;
}
bool hi3372_control_media_start_locked(uint32_t gen,uint16_t conn,uint64_t now,bool fresh)
{
    assert(now && fresh==!!methods.begin_us);
    return hi3372_control_media_pristine_locked(gen,conn);
}
#ifdef HI3372_MEDIA_RESTART
/* The real control task and installation gates have independent tests. */
static unsigned rearm_attempts, second_issued;
bool hi3372_peer_media_restart_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t accepted,uint32_t credit)
{
    assert(gen==9 && conn==12 && member==0xa2 && !rearm_attempts++);
    assert(taken==1 && posted && !path_closed && stats.stopped && methods.remote_stop);
    assert(accepted==FRAMES && credit==2 && hi3372_pcm_sdu_idle(gen));
    hi3372_local_tx_mask bits={0};
    memcpy(bits,stats.tx,sizeof(stats.tx));
    assert(hi3372_local_fault_tx_matches_locked(&bits));
    bits[WORDS]=1;
    assert(!hi3372_local_fault_tx_matches_locked(&bits));
    return !testing("credit");
}
bool hi3372_control_media_restart_locked(uint32_t gen,uint16_t conn,uint64_t now)
{
    assert(now>first_methods.end_us && !second_issued++ && rearm_attempts==1);
    assert(first_methods.remote_stop && first_stats.stopped && !stats.generation &&
           gen==9 && conn==12 && session.owner.associated==3 && !session.owner.streaming);
    assert(!endpoint.next && !endpoint.high && !endpoint.due && hi3372_pcm_sdu_idle(gen));
    return !testing("stale");
}
#endif
static void start_callback(void)
{
    assert(!dispatching && starts>=1 && starts<=2 && channel_record.pending==AUDIO_AS_START);
    dispatching=true;
    bool first=starts==1;
    uint8_t body[]={AUDIO_AS_START,1,mode==START_WRONG_AP?3:2,
        mode==START_OTHER_REASON?4:first || mode==START_REFUSED?12:0};
    native_method response={42,sizeof(body),body};
    if(!first && mode==START_OLD_REPLY) {
        /* A stale duplicate cannot be distinguished by a local request ID.
         * Even a subsequent successful reply must not enable this stream. */
        body[3]=12;
        hi3372_configure_response(2,12,&response);
        body[3]=0;
    }
    hi3372_configure_response(2,12,&response);
    if(mode==START_DUPLICATE)hi3372_configure_response(2,12,&response);
    memset(body,0xaa,sizeof(body)); /* callback borrow ends here */
    if(mode==START_UNAUTHORIZED)auth_ok=false;
    if(mode==START_REVERSE)reverse_received=true;
    dispatching=false;
}
bool hi3372_peer_media_cancel_lost_locked(uint32_t gen,uint16_t conn,bool parent_down)
{
    assert(gen==9 && conn==12 && parent_down==(mode==31) && !path_closed);
    local_gate=member_down || parent_down;
    return local_gate;
}
bool hi3372_peer_media_live_locked(uint32_t gen,uint16_t conn,uint8_t set,uint8_t slot,uint16_t member)
{
    assert(gen==9 && conn==12 && set==8 && !slot && member==0xa2);
    if(sink_case==SINK_CANCEL && endpoint.slot[0].state==1)return false;
    return !member_down && !path_closed;
}
/* Model an unrelated global refund while the last member event is pending. */
bool hi3372_peer_media_drained_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t accepted,uint32_t initial,uint32_t *observed)
{
    assert(gen==9 && conn==12 && member==0xa2 && initial==2 && observed);
    assert(!member_down && !path_closed);
#ifdef HI3372_MEDIA_RESTART
    assert(accepted==stats.accepted+first_stats.accepted);
    if(first_stats.stopped) {
        hi3372_local_tx_mask bits;
        memcpy(bits,first_stats.tx,sizeof(stats.tx));
        memcpy(bits+WORDS,stats.tx,sizeof(stats.tx));
        assert(hi3372_local_fault_tx_matches_locked(&bits));
        bits[0]^=1;
        assert(!hi3372_local_fault_tx_matches_locked(&bits));
    }
#else
    assert(accepted==stats.accepted);
#endif
    *observed=gle_tx_icb_data_num_get();
    if(mode==36 || (mode==37 && tick-stats.source_end<120000))return false;
    if(stop_case>=DRAIN_BEFORE)
        tick=stats.source_end+1999999+(stop_case-DRAIN_BEFORE);
    if(sink_loss>=LOSS_DRAIN && *observed==initial)loss_drained=true;
    return *observed==initial;
}
void __wrap_hci_tl_gle_recv_icb_data_proc(void *,uint8_t,void *);
uint64_t hi3372_media_now_us(void)
{
    /* Interrupt after copying borrowed PCM or at either STOP deadline
     * sample following the final positive drain check. */
    if(sink_loss && !loss_injected) {
        if(loss_drained)++drain_clocks;
        if((sink_loss==LOSS_FIRST && endpoint.next==1 && endpoint.slot[0].state==2) ||
           (sink_loss==LOSS_TAIL && stats.source_end && endpoint.next==FRAMES &&
            endpoint.slot[(FRAMES-1)%AUDIO_RX_SLOTS].state==2) ||
           (sink_loss==LOSS_DRAIN && drain_clocks==1) ||
           (sink_loss==LOSS_FINAL && drain_clocks==2)) {
            loss_injected=true;
            if(stop_guard) {
                assert(session.owner.inflight && session.owner.request.opcode==AUDIO_AS_STOP);
                if(stop_guard==STALE_STOP)++session.owner.operation_epoch;
                if(stop_guard==FOREIGN_STOP)session.owner.request.opcode=AUDIO_AS_RELEASE;
                if(stop_guard==EXPIRED_STOP)tick=stats.source_end+2000000;
            }
            if(mode==31) {
                auth_ok=false;
                hi3372_configure_down_locked();
            } else member_down=true;
        }
    }
    /* Last slot was delivered. Preempt just after STOP samples its clock. */
    if(sink_clock_back && sink_preempted && endpoint.next==FRAMES &&
       endpoint.slot[(FRAMES-1)%AUDIO_RX_SLOTS].state==2)return tick-1;
    if(sink_clock_case() && !sink_preempted && stats.source_end &&
       endpoint.next==FRAMES-1 && tick==endpoint.due) {
        assert(endpoint.slot[(FRAMES-1)%AUDIO_RX_SLOTS].state==2);
        sink_preempted=true;
        uint64_t sampled=tick;
        tick+=sink_pause_us;
        return sampled;
    }
    if(preempt_after_sample) {
        preempt_after_sample=false;
        uint64_t stale=tick;
        tick+=2000000;
        return stale;
    }
    if(!invalid_clock)return tick;
    invalid_clock=false;
    return stop_case==FREE_NO_CLOCK?0:stats.source_end-1;
}
/* Stop the real wrapper in fsm_free after the application publishes slot 0.
 * The simulated AS task advances only while that borrowed buffer is pinned. */
static pthread_t worker;
static pthread_barrier_t gate;
static uint8_t held[332];
static void rendezvous(void)
{
    int rc=pthread_barrier_wait(&gate);
    assert(!rc || rc==PTHREAD_BARRIER_SERIAL_THREAD);
}
static void *deliver(void *unused)
{
    __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,held);
    return unused;
}
static void finish_free(void)
{
    assert(!freed && endpoint.slot[0].state==2 && !stats.cancelled);
    rendezvous();
    assert(!pthread_join(worker,NULL) && !pthread_barrier_destroy(&gate));
    assert(freed==1 && hi3372_pcm_sdu_idle(9));
}
static void make_inbound(uint32_t index,uint8_t raw[332])
{
    uint16_t psn=(uint16_t)(65534+index+PSN_OFFSET);
    const uint8_t header[]={72,1,0,0,0xa2,0,68,1,(uint8_t)psn,(uint8_t)(psn>>8),64,1};
    memcpy(raw,header,sizeof(header));
    assert(audio_pcm_generate_frame(&session.owner.ap[1].format,AUDIO_PCM_RAMP,0,
        0x8002+WINDOW_OFFSET+index*160,raw+12,320)==AUDIO_OK);
}
static void inbound_pcm(uint32_t index,uint16_t delta)
{
    uint8_t raw[332];
    make_inbound(index,raw);
    uint16_t psn=(uint16_t)(65534+index+delta+PSN_OFFSET);
    raw[8]=(uint8_t)psn;
    raw[9]=(uint8_t)(psn>>8);
    __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,raw);
    memset(raw,0,sizeof(raw));
}
static void offer_sink_boundary(void)
{
    if(sink_case==SINK_LAST) {
        inbound_pcm(FRAMES-1,0);  /* the first actual delivery need not be ramp 0 */
        return;
    }
    inbound_pcm(0,0);
    if(sink_case==SINK_CANCEL)return;
    assert(endpoint.slot[0].state==2 && endpoint.due==tick+AUDIO_RECEIVE_CACHE_US);
    if(sink_case==SINK_FUTURE)inbound_pcm(FRAMES-1,0);
    if(sink_case==SINK_EDGE)inbound_pcm(AUDIO_RX_SLOTS-1,0);
    if(sink_case!=SINK_RETRY)return;
    inbound_pcm(AUDIO_RX_SLOTS,0);  /* out of range and aliases slot 0 */
    tick+=AUDIO_RECEIVE_CACHE_US;
    assert(consume(tick,false) && stats.consumed==1 && !endpoint.slot[0].state);
    inbound_pcm(AUDIO_RX_SLOTS,1);  /* do not rebind this ramp to another PSN */
    for(unsigned i=1;i<AUDIO_RX_SLOTS;++i)inbound_pcm(i,0);
    inbound_pcm(AUDIO_RX_SLOTS,0);  /* now in range, still the same PSN */
    inbound_pcm(AUDIO_RX_SLOTS,0);  /* accepted PSN is filtered by the wrapper */
    inbound_pcm(AUDIO_RX_SLOTS,1);  /* no double publication with a new PSN */
}
unsigned long osal_msleep(unsigned ms)
{
    tick+=1000*ms;
#ifdef HI3372_RX_LEAD
    if(lead.magic && !lead.opened && tick>lead.begin && tick<=lead.due) {
        assert(!stats.generated && !stats.accepted && posted);
#ifdef HI3372_MEDIA_RESTART
        if(testing("old") && second_issued && tick-lead.begin==1000) {
            uint8_t old[332];
            make_inbound(0,old);
            old[8]=0;old[9]=0; /* PSN 0 belongs to the first window */
            assert(audio_pcm_generate_frame(&session.owner.ap[1].format,AUDIO_PCM_RAMP,0,
                0x8002+2*160,old+12,320)==AUDIO_OK);
            __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,old);
            assert(!stats.callbacks && !endpoint.due);
        }
#endif
        if(mode==20 && !sink_clock_case() && (tick-lead.begin)%PERIOD_US==1000)
            inbound_pcm((tick-lead.begin)/PERIOD_US,0);
        if(mode==31 && auth_ok && !sink_loss) {
            auth_ok=false;
            hi3372_configure_down_locked();
        }
    }
#endif
    if(response_due && tick>=response_due) {
        response_due=0;
        if(mode==START_CLOCK_BACK)tick=submitted[0]+499;
        start_callback();
    }
    if(stop_wake) {
        assert(ms==10 && channel_record.pending==AUDIO_AS_STOP);
        tick=stop_wake;
        stop_wake=0;
        uint8_t response[]={AUDIO_AS_STOP,2,3,0,2,0};
        native_method reply={42,sizeof(response),response};
        hi3372_configure_response(2,12,&reply);
    }
    if(mode==34 && stats.fault && !freed) {
        ++fault_sleeps;
        if(stop_case==FREE_LAST_SLEEP) {
            /* The iteration cap must hold even if elapsed time under-reports. */
            tick=stats.source_end+fault_sleeps;
            if(fault_sleeps<2000)return ms;
        }
        if(stop_case>=FREE_BEFORE && stop_case<=FREE_LATE)
            tick=stats.source_end+1999999+(stop_case-FREE_BEFORE);
        invalid_clock=stop_case==FREE_NO_CLOCK || stop_case==FREE_CLOCK_BACK;
        finish_free();
    }
    if(mode==35 && stats.source_end && tick-stats.source_end>=1750000)member_down=true;
    return ms;
}
bool hi3372_control_media_arm(uint32_t gen,uint16_t conn,uint32_t ms)
{ return gen==9 && conn==12 && ms==2000; }
bool hi3372_control_media_take(uint32_t gen,uint16_t conn,hi3372_media_request *r)
{
#ifdef HI3372_MEDIA_RESTART
    if(second_issued && taken==1) {
        *r=(hi3372_media_request){gen,2,conn,27,7,3,{3,1,2}};
        ++taken;
        return true;
    }
#endif
    if(taken || mode==21)return false;
    if(mode==32) {
        uint8_t early[]={2,0,0,0,0xa2,0};
        __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,early);
    }
    *r=(hi3372_media_request){gen,1,conn,mode==22?99:27,6,3,{3,1,2}};
    ++taken;return true;
}
bool hi3372_control_media_finish(const hi3372_media_request *r,bool ok)
{
#ifdef HI3372_MEDIA_RESTART
    if(second_issued) {
        assert(r->request_id==7 && r->token==2 && ok && posted && stats.bound);
        /* Same member, gate still closed until the real response returns. */
        inbound_pcm(0,0);
        assert(freed==301 && !stats.callbacks && !endpoint.due);
        return !testing("reply");
    }
#endif
    assert(r->request_id==6 && r->token==1);
    assert(ok==(mode!=22 && mode!=29));
    if(pending_icb) {
        /* A valid matching ICB arrives before SSAP has returned its result.
         * Replay the same PSN (65534) after a successful START. */
        assert(ok && stats.bound && session.owner.inflight && !(session.owner.streaming&LOCAL_SINK));
        uint32_t unchanged=123;
        unsigned irq=osal_irq_lock();
        assert(!hi3372_pcm_sdu_commit_start_locked(8,0xa2,true,&unchanged));
        assert(!hi3372_pcm_sdu_commit_start_locked(9,0xa3,true,&unchanged));
        assert(!hi3372_pcm_sdu_commit_start_locked(9,0xa2,true,NULL));
        assert(unchanged==123);
        osal_irq_restore(irq);
        uint8_t raw[332];
        make_inbound(0,raw);
        __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,raw);
        fprintf(stderr,"pending mode=%u freed=%u callbacks=%u valid=%u first=%llu due=%llu\n",
                mode,freed,stats.callbacks,stats.valid,(unsigned long long)stats.first_callback,
                (unsigned long long)endpoint.due);
        assert(freed==1 && !stats.callbacks && !stats.valid && !stats.first_callback && !endpoint.due);
        if(pending_stop) {
            assert(hi3372_pcm_sdu_stop(9));
            __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,raw);
            assert(freed==2 && !stats.callbacks && !endpoint.due);
        }
    }
    posted=ok;
    return mode!=23;
}
bool hi3372_control_media_cancel(uint32_t gen,uint16_t conn)
{
    ++cancel_calls;
    assert(cancel_calls==1 && !path_closed);
    return !cancel_rejected && auth_ok && gen==9 && conn==12;
}
const struct hi3372_pcm_path *hi3372_peer_iso_borrow(uint32_t g,uint16_t c,
    uint8_t group,uint8_t slot,uint16_t h,enum hi3372_pcm_direction d)
{
    static struct hi3372_pcm_path path[2];
    assert(g==9 && c==12 && group==8 && slot==0 && h==0xa2 && !path_closed);
    path[d]=(struct hi3372_pcm_path){g,{{c,slot},0,group},0x80,h,d,HI3372_PATH_READY,false};
    if(mode==29 && d==HI3372_PCM_RX)path[d].member_handle=0xa3;
    return &path[d];
}
bool hi3372_pcm_path_current(const struct hi3372_pcm_path *p,uint32_t g,enum hi3372_pcm_direction d)
{ return p && p->generation==g && p->direction==d && !path_closed; }
uint16_t gle_tx_icb_data_len_get(void) { return 320; }
uint8_t gle_tx_icb_data_num_get(void)
{ return mode==28 && stats.accepted ? 0:2; }
void fsm_free(void *i,uint8_t e,void *b)
{
    assert(!i && e==0xa4 && b);
    if(b==held) { rendezvous();rendezvous(); }
    ++freed;
}
void __real_hci_tl_gle_recv_icb_data_proc(void *i,uint8_t e,void *b)
{ assert(!i && e==0xa4 && b && mode==32); }
uint32_t sle_iso_send_data(uint8_t type,uint8_t group,const struct hi3372_pcm_member *id,
                         const struct native_pcm_sdu *s)
{
    uint32_t index;
    assert(!type && group==8 && id->connection==12 && !id->member && s->size==320 && posted);
    assert(audio_pcm_ramp_identify(&session.owner.ap[0].format,0x1001+WINDOW_OFFSET,s->pcm,s->size,&index)==AUDIO_OK);
    assert(index+PSN_OFFSET==s->sequence && index<300);
#ifdef HI3372_RX_LEAD
    assert(lead.opened && tick>=lead.due && lead.observed==lead.due &&
           lead.due-lead.begin==400000 && stats.source_begin==lead.due);
    if(mode==20 && !sink_clock_case()) {
        if(index<260)inbound_pcm(index+40,0);
        return 0;
    }
#endif
    if(sink_case) {
        assert(mode==27 && !index);
        offer_sink_boundary();
    }
    if(mode==27 || (mode==35 && index))return 42;
    if(mode==31 && !sink_loss) {
        auth_ok=false;
        hi3372_configure_down_locked();
        return 0;
    }
    if(mode==32 && !index) {
        uint8_t bad[]={2,0,3,0},other[]={2,0,0,0,0xa3,0};
        __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,bad);
        __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,other);
    }
    uint8_t raw[332];
    make_inbound(index,raw);
    if(mode==24 && index==10)raw[331]^=1;
    if(mode==25 && index==12)raw[5]|=0x40;
    if(mode==34 || mode==35) {
        assert(!index);
        memcpy(held,raw,sizeof(raw));
        assert(!pthread_barrier_init(&gate,NULL,2) && !pthread_create(&worker,NULL,deliver,NULL));
        rendezvous();
        assert(!freed && stats.valid==1 && endpoint.slot[0].state==2);
        member_down=mode==34;
    } else __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,raw);
    if(mode==26 && index==15)__wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,raw);
    if(mode==33 && !sink_loss) {
        assert(!index && stats.valid==1 && !stats.consumed);
        member_down=true; /* same parent, previously published sink tail */
        assert(!hi3372_local_stop(8,12) && !hi3372_local_stop(9,13));
        assert(!hi3372_pcm_sdu_idle(9));
    }
    memset(raw,0,sizeof(raw));
    return 0;
}
static errcode_t method_media(uint8_t client,uint16_t conn,native_method *p)
{
    bool start=p->value[0]==AUDIO_AS_START;
    uint8_t response[]={AUDIO_AS_STOP,2,3,0,2,0};
    if(start) {
        assert(p->length==3 && !memcmp(p->value,(uint8_t[]){3,1,2},3));
#ifdef HI3372_MEDIA_RESTART
        if(second_issued) {
            assert(calls==4 && path_opened==1 && !path_closed && members_started==1);
            if(testing("silent"))return 0;
        }
#endif
        if(during_issue) {
            assert(methods.begin_us && !methods.start.responses && !methods.started);
            reverse_received=true;
        }
        if(mode>=START_FRESH) {
            assert(client==2 && conn==12 && p->handle==42 && !dispatching && starts<2);
            assert(!response_due && !methods.started && !stats.linked && !posted && !taken);
            submitted[starts++]=tick;
            if(starts==2) {
                assert(path_rechecks && auth_ok && !reverse_received && tick-submitted[0]<2000000);
                assert(methods.start.responses==1 && !methods.start.call_rc &&
                       !memcmp(methods.start.value,(uint8_t[]){3,1,2,12},4));
            }
            if(mode==START_SILENT || (starts==2 && mode==START_SECOND_SILENT))return 0;
            if(mode==START_CLOCK_BACK && starts==1) {
                response_due=tick+10000;
                tick+=500;
                return 0;
            }
            if(mode==START_FRESH) {
                response_due=tick+10000; /* actual dispatch after SDK return */
                return 0;
            }
            /* The second reply is fast relative to its own submission, but
             * reaches the original deadline. No per-call deadline reset. */
            if(mode==START_EXPIRED)tick+=2000000;
            if(mode==START_LATE || mode==START_SECOND_SILENT)tick+=starts==1?1850000:150000;
            start_callback();
            return mode==START_LOCAL_FAILURE?42:0;
        }
        memcpy(response,(uint8_t[]){3,1,2,0},4);
    } else {
        assert(p->length==4 && !memcmp(p->value,(uint8_t[]){4,2,3,2},4));
#ifdef HI3372_MEDIA_RESTART
        if((testing("no-stop") && !second_issued) || (testing("no-final") && second_issued))return 0;
        /* The AS fixture has no transport clock. Give each peer STOP reply
         * a measured interval instead of making it coincident with TX end. */
        tick+=1000;
#endif
        /* Also release on the unpatched path, where local STOP skipped the
         * pending buffer and never waited. Peer STOP cannot cancel for it. */
        if(mode==34 && !freed)finish_free();
        if(mode==30)return 0;
        delay_response(AUDIO_AS_STOP);
        if(stop_wake)return 0;
        if(mode==32) {
            uint8_t late[]={2,0,0,0,0xa2,0};
            __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,late);
        }
    }
    native_method reply={p->handle,start?4:6,response};
    hi3372_configure_response(client,conn,&reply);
    return 0;
}

#ifdef HI3372_MEDIA_RESTART
static int verify_restart(void)
{
    assert(members_started==1 && path_opened==1 && cancel_calls==1 && methods.closed);
    if(testing("no-stop") || testing("changed") || testing("credit") || testing("stale") ||
       testing("silent") || testing("no-final")) {
        assert(!path_closed && !channel_record.released && !members_retired && !proof.retired);
        assert(!stats.retired && !first_stats.retired && hi3372_pcm_sdu_idle(9));
        assert(calls==(testing("no-final")?5u:testing("silent")?4u:3u));
        assert(rearm_attempts==(!testing("changed") && !testing("no-stop")));
        assert(second_issued==(testing("silent") || testing("stale") || testing("no-final")));
        assert(channel_record.invalid==(!testing("no-stop") && !testing("no-final")));
        return 0;
    }
    assert(calls==6 && members_retired==1 && path_closed==1 && !channel_record.invalid);
    assert(channel_record.released && proof.retired && !session.owner.active);
    assert(rearm_attempts==1 && second_issued==1 && !hi3372_local_rearm(9,12,0xa2));
    assert(first_methods.started && first_methods.ran && first_methods.stopped && first_methods.remote_stop);
    assert(methods.started && methods.stopped && methods.remote_stop && !first_methods.closed);
    assert(first_stats.bound && first_stats.stopped && !first_stats.retired && !first_stats.final_credit);
    assert(first_stats.valid==300 && first_stats.consumed==300 && first_stats.counts.delivered==300);
    assert(first_stats.dli[0]==65534 && first_stats.dli[299]==297);
    assert(first_stats.stop_credit==2 && first_stats.accepted==300 && first_stats.source_end<methods.begin_us);
    assert(stats.bound && stats.stopped && stats.retired && stats.final_credit==2 && stats.stop_credit==2);
    assert(!hi3372_pcm_sdu_idle(9) && !stats.cancelled && !stats.zeros && !stats.invalid);
    if(testing("reply")) {
        assert(!methods.ran && !stats.reply && !stats.generated && !stats.callbacks && freed==301);
        return 0;
    }
    assert(testing("full") || testing("old"));
    assert(methods.ran && stats.valid==300 && stats.before_start==1 && stats.consumed==300);
    assert(stats.accepted==300 && stats.dli[0]==298 && stats.dli[299]==597);
    assert(stats.counts.delivered==600 && stats.counts.stale==testing("old"));
    assert(freed==601u+testing("old") && first_stats.last_consume<stats.first_callback);
    assert(first_stats.source_end-first_stats.source_begin==3000000 &&
           stats.source_end-stats.source_begin==3000000);
    assert(first_boundary.sample[3].icb.counts.delivered==300 &&
           boundary.sample[3].icb.counts.delivered==600);
    assert(first_lead.opened && lead.opened && first_lead.due<lead.begin);
    assert(fwrite(&first_stats,1,sizeof(first_stats),stdout)==sizeof(first_stats));
    assert(fwrite(&stats,1,sizeof(stats),stdout)==sizeof(stats));
    assert(fwrite(&first_methods,1,sizeof(first_methods),stdout)==sizeof(first_methods));
    assert(fwrite(&methods,1,sizeof(methods),stdout)==sizeof(methods));
    assert(fwrite(&first_boundary,1,sizeof(first_boundary),stdout)==sizeof(first_boundary));
    assert(fwrite(&boundary,1,sizeof(boundary),stdout)==sizeof(boundary));
    assert(fwrite(&first_lead,1,sizeof(first_lead),stdout)==sizeof(first_lead));
    assert(fwrite(&lead,1,sizeof(lead),stdout)==sizeof(lead));
    return 0;
}
#endif
static void check_fault_quiet(bool expected)
{
    uint32_t tx=UINT32_MAX,credit=UINT32_MAX;
    unsigned k=osal_irq_lock();
    bool ok=hi3372_local_fault_quiet_locked(9,12,0xa2,&tx,&credit);
    osal_irq_restore(k);
    assert(ok==expected);
    assert(tx==(ok?stats.accepted:UINT32_MAX) && credit==(ok?stats.initial_credit:UINT32_MAX));
}

static void exercise_fault_quiet(void)
{
    /* Simulate the other half of a loss only after the original fixture
     * has completed. The Host still has to prove cancellation and credits. */
    bool saved_auth=auth_ok,saved_down=member_down;
    member_down=true;
    auth_ok=false;
    if(mode==35 || (mode==34 && stop_case>=FREE_AT)) {
        assert(!fault_stop_finished && hi3372_pcm_sdu_idle(9));
        check_fault_quiet(false);
        /* A second STOP after the late return must not reset the budget. */
        assert(!hi3372_local_stop(9,12) && !fault_stop_finished && !stats.cancelled);
        assert(endpoint.slot[0].state==2);
        check_fault_quiet(false);
    } else {
        uint32_t tx=0,credit=0;
        unsigned k=osal_irq_lock();
        assert(!hi3372_local_fault_quiet_locked(8,12,0xa2,&tx,&credit));
        assert(!hi3372_local_fault_quiet_locked(9,13,0xa2,&tx,&credit));
        assert(!hi3372_local_fault_quiet_locked(9,12,0xa3,&tx,&credit));
        assert(!hi3372_local_fault_quiet_locked(9,12,0xa2,&tx,&tx));
        assert(!hi3372_local_fault_quiet_locked(9,12,0xa2,NULL,&credit));
        assert(!tx && !credit);
        osal_irq_restore(k);
        assert(stats.accepted==1 && stats.initial_credit==2);
        check_fault_quiet(true);
        if(mode==31) {
            /* A refused late ICB still pins its buffer until fsm_free returns. */
            memcpy(held,(uint8_t[]){2,0,0,0,0xa2,0},6);
            assert(!pthread_barrier_init(&gate,NULL,2) && !pthread_create(&worker,NULL,deliver,NULL));
            rendezvous();
            check_fault_quiet(false);
            rendezvous();
            assert(!pthread_join(worker,NULL) && !pthread_barrier_destroy(&gate));
            assert(freed==1 && !stats.callbacks);
        }
        for(unsigned state=1;state<=2;++state) {
            endpoint.slot[AUDIO_RX_SLOTS-1].state=state;
            check_fault_quiet(false);
        }
        endpoint.slot[AUDIO_RX_SLOTS-1].state=0;
        uint64_t end=stats.source_end;
        stats.source_end=0;
        check_fault_quiet(false);
        stats.source_end=end;
        check_fault_quiet(true);
        hi3372_local_tx_mask copy={0};
        memcpy(copy,stats.tx,sizeof(stats.tx));
        unsigned lock=osal_irq_lock();
        assert(hi3372_local_fault_tx_matches_locked(&copy));
        assert(!hi3372_local_fault_tx_matches_locked(NULL));
        copy[WORDS-1]^=1;
        assert(!hi3372_local_fault_tx_matches_locked(&copy));
        osal_irq_restore(lock);
        assert(hi3372_pcm_sdu_idle(9) && !stats.stopped && !stats.retired && !proof.retired);
    }
    auth_ok=saved_auth;
    member_down=saved_down;
}

static int verify_method_delay(void)
{
    const channel_method_result *reply=delayed_method==AUDIO_AS_OPEN?&channel_record.open:
        delayed_method==AUDIO_AS_STOP?&methods.stop:&channel_record.release;
    bool timely=method_delay==BEFORE_LIMIT;
    assert(!stop_wake && !channel_record.pending && !channel_record.invalid);
    assert(!reply->call_rc && reply->responses==1 && reply->length==6 &&
           !memcmp(reply->value,(uint8_t[]){delayed_method,2,3,0,2,0},6));
    assert(fwrite(&channel_record,1,sizeof(channel_record),stdout)==sizeof(channel_record));
    assert(fwrite(&methods,1,sizeof(methods),stdout)==sizeof(methods));
    assert(!fflush(stdout));
    if(delayed_method==AUDIO_AS_OPEN && !timely) {
        assert(!channel_record.opened && !members_started && !path_opened && !methods.started);
        assert(!stats.linked && !stats.generated && !stats.callbacks && channel_record.released);
    } else {
        assert(channel_record.opened && members_started && path_opened);
        assert(methods.started && methods.ran && methods.stopped && stats.stopped);
        assert(stats.accepted==300 && stats.consumed==300 && !stats.zeros);
        if(delayed_method==AUDIO_AS_STOP && !timely) {
            assert(!methods.remote_stop && !channel_record.released && !members_retired && !path_closed);
            assert(!proof.retired && !stats.retired && record.active && !local_gate);
        } else {
            assert(methods.remote_stop && path_closed && members_retired && channel_record.member_retired);
            assert(channel_record.released==timely && proof.retired==timely && stats.retired==timely);
        }
    }
    channel_method_result retained=*reply;
    native_method stale={42,6,retained.value};
    hi3372_configure_response(2,12,&stale);
    assert(channel_record.invalid==1 && !memcmp(&retained,reply,sizeof(retained)));
    return 0;
}

static void verify_sink_loss(void)
{
    assert(fwrite(&boundary,1,sizeof(boundary),stdout)==sizeof(boundary));
    assert(fwrite(&proof,1,sizeof(proof),stdout)==sizeof(proof));
    assert(fwrite(&stats,1,sizeof(stats),stdout)==sizeof(stats) && !fflush(stdout));
    assert(loss_injected && local_gate && methods.started && stats.fault && fault_stop_finished==!stop_guard);
    assert(!stats.stopped && !methods.stopped && !stats.retired && !proof.retired);
    assert(!path_closed && !members_retired && !channel_record.released);
    assert(stats.source_begin && stats.source_end>=stats.source_begin);
    unsigned offered=sink_loss==LOSS_FIRST?6:FRAMES;
    unsigned played=sink_loss==LOSS_FIRST?0:(sink_loss==LOSS_TAIL?FRAMES-1:FRAMES);
    assert(stats.generated==offered && stats.accepted==offered && stats.callbacks==offered);
    assert(stats.valid==offered && freed==offered && !stats.zeros && !stats.late && !stats.invalid);
    assert(stats.consumed==played && stats.cancelled==(stop_guard==EXPIRED_STOP?0:offered-played));
    if(!played)assert(!stats.last_consume);
    for(unsigned i=0;i<FRAMES;++i)assert(((stats.sink[i/32]>>(i%32))&1u)==(i<played));
    const struct hi3372_icb_sample *last=&boundary.sample[3].icb;
    assert(last->counts.delivered==offered && last->stopping && !last->in_flight);
    assert(!session.owner.queued && hi3372_pcm_sdu_idle(9) && session.owner.associated==BOTH);
    assert(session.owner.inflight==(stop_guard!=SAME_STOP));
    for(unsigned i=0;i<AUDIO_RX_SLOTS;++i)
        assert(endpoint.slot[i].state==((stop_guard==EXPIRED_STOP && i==(FRAMES-1)%AUDIO_RX_SLOTS)?2:0));
    if(stop_guard) {
        assert(session.owner.streaming==BOTH && session.owner.channel_fault==AUDIO_OK);
        assert(session.owner.request.opcode==(stop_guard==FOREIGN_STOP?AUDIO_AS_RELEASE:AUDIO_AS_STOP));
    } else if(sink_loss==LOSS_TAIL || sink_loss==LOSS_DRAIN) {
        assert(session.owner.streaming==BOTH && session.owner.channel_fault==AUDIO_E_CANCELLED);
        assert(session.owner.completed_epoch==session.work.epoch && session.owner.completed_result==AUDIO_E_CANCELLED);
    }
    assert(!hi3372_local_stop(9,12));
    if(mode==33)check_fault_quiet(false); /* member DOWN alone is not parent DOWN */
    auth_ok=false;
    member_down=true;
    check_fault_quiet(!stop_guard);
}

static int verify_media(void)
{
    assert(methods.started && !channel_record.invalid);
    assert(stats.version==2 && stats.before_start==pending_icb);
#ifdef HI3372_RX_LEAD
    assert(fwrite(&lead,1,sizeof(lead),stdout)==sizeof(lead));
    if(mode==20 && !pending_stop && !sink_clock_case()) {
        assert(lead.generation==9 && lead.conn==12 && lead.member==0xa2);
        assert(lead.valid==40 && lead.callbacks==40 && lead.consumed==34);
        assert(stats.first_callback<lead.observed && stats.first_generated==lead.due);
    }
    if(mode==31) {
        assert(lead.begin && !lead.opened && !lead.observed && !stats.source_begin);
        assert(!stats.accepted && !stats.generated && !methods.ran && stats.fault && local_gate);
        assert(!proof.retired && !members_retired && !path_closed && !channel_record.released);
        check_fault_quiet(false);
        return 0;
    }
#endif
    assert(boundary.generation==9 && boundary.conn==12 && boundary.member==0xa2 &&
           boundary.set==8 && !boundary.slot);
    for(unsigned i=0;i<4;++i) {
        const media_sample *s=&boundary.sample[i];
        assert(s->phase==i+1 && s->linked && s->observed_us && !s->icb.overflow);
        assert(!i || s->observed_us>=boundary.sample[i-1].observed_us);
        assert(s->authorized==(mode!=31 || !i));
        assert(s->icb.entries==s->icb.malformed+s->icb.unbound+s->icb.foreign+s->icb.matched);
        assert(s->global_credit==((i && mode==28)?0:2));
    }
    const struct hi3372_icb_sample *last=&boundary.sample[3].icb;
    if(mode==34 || mode==35) {
        assert(!methods.stopped && !methods.ran && stats.fault && local_gate);
        assert(!proof.retired && !members_retired && !path_closed && !channel_record.released);
        assert(!stats.retired && !stats.consumed && !stats.zeros && last->stopping);
        assert(boundary.sample[1].icb.in_flight==1 && last->counts.delivered==1);
        uint64_t elapsed=boundary.sample[2].observed_us-boundary.sample[1].observed_us;
        if(mode==34) {
            assert(freed==1 && !last->in_flight && hi3372_pcm_sdu_idle(9));
            assert(fault_sleeps==(stop_case==FREE_LAST_SLEEP?2000u:1u));
            if(stop_case>=FREE_AT) {
                assert(!fault_stop_finished && !stats.cancelled && endpoint.slot[0].state==2);
            } else {
                assert(stats.cancelled==1 && !endpoint.slot[0].state && fault_stop_finished);
                assert(elapsed==(stop_case==FREE_BEFORE?1999999u:1000u));
            }
        } else {
            assert(elapsed==2000000 && last->in_flight==1 && !stats.cancelled);
            finish_free(); /* still isolated after the deadline */
        }
    }
    assert(!boundary.sample[0].icb.generation && last->in_flight==(mode==35));
    assert(last->generation==(stats.bound?9u:0u) && last->member==(stats.bound?0xa2u:0u));
    if(mode<START_FRESH) {
        assert(fwrite(&boundary,1,sizeof(boundary),stdout)==sizeof(boundary));
        assert(fwrite(&proof,1,sizeof(proof),stdout)==sizeof(proof));
        assert(fwrite(&stats,1,sizeof(stats),stdout)==sizeof(stats));
        if(sink_case || sink_clock_case())assert(!fflush(stdout)); /* retain snapshots on assertion failure */
    }
    check_fault_quiet(false);
    if(mode==31 || mode==33 || mode==34 || mode==35)exercise_fault_quiet();
    if(mode==34 || mode==35)return 0;
    if(mode==36 || mode==37) {
        assert(stats.stop_credit==2 && stats.consumed==300 && !stats.cancelled && !stats.zeros);
        uint64_t elapsed=boundary.sample[2].observed_us-boundary.sample[1].observed_us;
        if(mode==36 || stop_case>=DRAIN_AT) {
            assert(elapsed==(stop_case==DRAIN_LATE?2000001u:2000000u));
            assert(!methods.stopped && !stats.stopped && stats.fault && !local_gate);
            assert(!fault_stop_finished);
            assert(!proof.retired && !stats.retired && !members_retired && !path_closed && !channel_record.released);
            return 0;
        }
        assert(elapsed==(stop_case==DRAIN_BEFORE?1999999u:120000u));
    }
    if(mode==28 || mode==30 || mode==31 || mode==33) {
        assert(local_gate==(mode==31 || mode==33) && methods.closed==auth_ok);
        assert(methods.stop.call_rc==(mode==31?UINT32_MAX:0));
        assert(!proof.retired && !members_retired && !path_closed && !channel_record.released);
        assert(!stats.retired && !stats.final_credit && !stats.counts.delivered);
        if(mode==28)assert(stats.fault && !methods.stopped && stats.no_credit==299);
        if(mode==30)assert(methods.stopped && !methods.remote_stop && last->counts.delivered==300);
        if(mode==31)assert(!methods.ran && !methods.stopped && !methods.remote_stop &&
                          stats.accepted==1 && !last->entries && last->stopping && stats.fault);
        if(mode==33) {
            assert(!methods.ran && !methods.stopped && stats.fault && stats.accepted==1 &&
                stats.cancelled==1 && !stats.consumed && !stats.zeros && last->stopping &&
                last->counts.delivered==1 && !endpoint.slot[0].state && hi3372_pcm_sdu_idle(9));
            uint8_t late[]={2,0,0,0,0xa2,0};
            __wrap_hci_tl_gle_recv_icb_data_proc(NULL,0xa4,late);
            struct hi3372_pcm_sdu_counts retained;
            assert(hi3372_pcm_sdu_counts(9,&retained) && retained.stopping==1 && stats.callbacks==1);
        }
        return 0;
    }
    assert(!local_gate && methods.closed && methods.stopped && methods.remote_stop && proof.retired &&
        stats.retired && !session.owner.streaming && channel_record.released && members_retired);
    if(pending_stop) {
        assert(stats.reply && !stats.streaming && !methods.ran && !stats.generated && !stats.callbacks);
        assert(freed==2 && last->matched==2 && stats.counts.stopping==1 && !stats.consumed);
    } else if(mode==21 || mode==22 || mode==23 || mode==29) {
        assert(!methods.ran && !stats.reply && !stats.generated && freed==pending_icb);
        assert(!stats.callbacks && !stats.valid && !stats.consumed && !stats.first_callback);
    } else if(mode==27) {
        assert(!methods.ran && stats.last_sdk==42 && stats.sdk_reject==1 && !stats.accepted);
        if(sink_case) {
            assert(!stats.late && !stats.invalid && !stats.fault && stats.final_credit==2);
            assert(freed==last->matched && stats.counts.delivered==stats.consumed);
            assert(stats.callbacks==stats.counts.delivered+stats.counts.refused);
            assert(stats.callbacks==stats.valid+stats.repeat);
            for(unsigned i=0;i<AUDIO_RX_SLOTS;++i)assert(!endpoint.slot[i].state);
        }
        if(sink_case==SINK_FUTURE) {
            assert(stats.full==1 && stats.counts.refused==1 && stats.consumed==1);
            assert(!endpoint.high && endpoint.next==1 && !stats.zeros && !stats.cancelled);
            assert(stats.last_consume-stats.first_callback==AUDIO_RECEIVE_CACHE_US);
        }
        if(sink_case==SINK_EDGE) {
            assert(!stats.full && !stats.counts.refused && stats.consumed==2);
            assert(endpoint.high==AUDIO_RX_SLOTS-1 && stats.zeros==AUDIO_RX_SLOTS-2);
        }
        if(sink_case==SINK_RETRY) {
            assert(stats.counts.duplicate==1 && stats.counts.refused==3 && stats.full==1);
            assert(stats.repeat==3 && stats.dli[AUDIO_RX_SLOTS]==(uint16_t)(65534+AUDIO_RX_SLOTS));
            assert(stats.consumed==AUDIO_RX_SLOTS+1 && !stats.zeros && !stats.cancelled);
            assert(stats.last_consume-stats.first_callback==AUDIO_RECEIVE_CACHE_US+AUDIO_RX_SLOTS*PERIOD_US);
        }
        if(sink_case==SINK_CANCEL) {
            assert(stats.counts.refused==1 && stats.cancelled==1 && !stats.consumed);
            assert(!stats.zeros && !endpoint.due && !endpoint.next && !stats.last_consume);
        }
        if(sink_case==SINK_LAST) {
            assert(stats.consumed==1 && !stats.zeros && !stats.full && !stats.counts.refused);
            assert(endpoint.high==FRAMES-1 && endpoint.next==FRAMES);
            assert(stats.last_consume-stats.first_callback==AUDIO_RECEIVE_CACHE_US);
        }
    } else {
        assert(methods.ran && stats.generated==300 && stats.accepted==300 &&
               freed==300+(mode==26)+4*(mode==32)+pending_icb);
        if(pending_icb)assert(stats.valid==300 && stats.callbacks==300 && stats.dli[0]==65534);
        if(mode==32)assert(last->entries==304 && last->malformed==1 && last->foreign==1 &&
                          last->unbound==1 && last->matched==301 && last->counts.stopping==1 &&
                          !boundary.sample[2].icb.counts.stopping);
        assert(stats.source_end-stats.source_begin==3000000);
        assert(stats.invalid==(mode==24) && stats.counts.timestamped==(mode==25));
        assert(stats.counts.duplicate==(mode==26));
        if(sink_clock_case()) {
            const unsigned dropped=sink_clock_back || sink_pause_us>=PERIOD_US;
            assert(sink_preempted && stats.valid==FRAMES && stats.counts.delivered==FRAMES);
            if(sink_clock_back)assert(!stats.last_consume);
            else assert(stats.last_consume-stats.first_callback==
                AUDIO_RECEIVE_CACHE_US+(FRAMES-1)*PERIOD_US+sink_pause_us);
            assert(stats.peak_late_us==sink_pause_us && stats.late==(sink_pause_us>=PERIOD_US) && !stats.cancelled);
            assert(stats.zeros==dropped && stats.consumed==FRAMES-dropped);
            assert(((stats.sink[(FRAMES-1)/32]>>((FRAMES-1)%32))&1u)==1u-dropped);
            if(dropped)assert(!memcmp(endpoint.output,(uint8_t[PCM_SIZE]){0},PCM_SIZE));
            for(unsigned i=0;i<AUDIO_RX_SLOTS;++i)assert(!endpoint.slot[i].state);
            assert(stats.stop_credit==2 && stats.final_credit==2 && !stats.fault && path_closed);
            return 0;
        }
        assert(stats.zeros==(mode==24 || mode==25) && stats.consumed==300-stats.zeros);
        assert(!stats.cancelled && !stats.late && stats.counts.delivered==stats.consumed);
        assert(stats.dli[2]==0 && stats.dli[1]==65535);
    }
    return 0;
}

static int verify_start(void)
{
    _Static_assert(sizeof(methods)==144 && offsetof(__typeof__(methods),fresh)==84 &&
                   offsetof(__typeof__(methods),begin_us)==112,"media-methods v2 offsets");
    assert(methods.version==2 && methods.size==sizeof(methods));
    assert(methods.generation==9 && methods.conn==12 && methods.armed && !channel_record.pending);
    assert(!response_due && !dispatching && channel_record.opened && channel_record.member_up);
    assert(members_started==1 && path_opened==1 && proof.member==0xa2);
    bool second=mode==START_FRESH || mode==START_REFUSED || mode==START_LATE ||
                mode==START_SECOND_SILENT || mode==START_OLD_REPLY;
    assert(starts==(second?2u:1u) && methods.begin_us==submitted[0]);
    if(mode==START_CLOCK_BACK)assert(!methods.first_end_us && !methods.end_us && !methods.rechecked);
    assert(methods.start.call_rc==(mode==START_LOCAL_FAILURE?42u:0u));
    if(mode==START_SILENT)assert(!methods.start.responses && !methods.start.length);
    else {
        const uint8_t expected[]={3,1,mode==START_WRONG_AP?3:2,mode==START_OTHER_REASON?4:12};
        assert(methods.start.responses==(mode==START_DUPLICATE?2u:1u));
        assert(methods.start.length==4 && !memcmp(methods.start.value,expected,4));
    }
    if(mode==START_NO_PATH || mode==START_CHANGED_MEMBER || mode==START_RECHECK_EXPIRED)
        assert(path_rechecks);
    if(second) {
        assert(methods.rechecked && methods.member==0xa2 && !methods.fresh.call_rc);
        assert(methods.first_end_us>=methods.begin_us && methods.first_end_us<=methods.fresh_us &&
               methods.fresh_us==submitted[1] && methods.end_us>=methods.fresh_us);
        if(mode==START_SECOND_SILENT)assert(!methods.fresh.responses && !methods.fresh.length);
        else {
            const uint8_t expected[]={3,1,2,mode==START_REFUSED || mode==START_OLD_REPLY?12:0};
            assert(methods.fresh.responses==(mode==START_OLD_REPLY?2u:1u));
            assert(methods.fresh.length==4 && !memcmp(methods.fresh.value,expected,4));
        }
    } else assert(!methods.fresh.responses && methods.fresh.call_rc==UINT32_MAX);
    if(mode==START_SILENT || mode==START_LATE || mode==START_SECOND_SILENT)
        assert(methods.end_us-methods.begin_us==2000000);
    if(mode==START_FRESH) {
        assert(methods.first_end_us>methods.begin_us && methods.end_us>methods.fresh_us &&
               methods.end_us-methods.begin_us<2000000);
        assert(path_closed==1 && members_retired==1 && channel_record.member_retired);
        assert(verify_media()==0); /* full 300-frame callback, sink, STOP and retirement */
    } else {
        assert(!methods.started && !methods.ran && !methods.stopped && !methods.remote_stop);
        assert(!stats.linked && !stats.generated && !stats.callbacks && !stats.consumed &&
               !stats.accepted && !stats.bound && !taken && !posted && !freed);
        if(mode==START_REFUSED) {
            /* Releasing an unstarted endpoint retains a global credit sample
             * even though there was no PCM owner, initial credit or magic. */
            uint8_t expected_stats[sizeof(stats)]={0};
            expected_stats[160]=2;
            assert(channel_record.released && channel_record.member_retired && proof.retired &&
                   !memcmp(&stats,expected_stats,sizeof(stats)));
        }
        if(mode==START_DUPLICATE || mode==START_OLD_REPLY)assert(channel_record.invalid);
        /* A delayed notification after the transaction has closed cannot
         * publish success or overwrite the original method receipts. */
        unsigned invalid=channel_record.invalid;
        __typeof__(methods) before=methods;
        uint8_t ok[]={3,1,2,0};
        native_method late={42,sizeof(ok),ok};
        hi3372_configure_response(2,12,&late);
        assert(channel_record.invalid==invalid+1 && !memcmp(&before,&methods,sizeof(methods)));
    }
    assert(fwrite(&methods,1,sizeof(methods),stdout)==sizeof(methods));
    return 0;
}
