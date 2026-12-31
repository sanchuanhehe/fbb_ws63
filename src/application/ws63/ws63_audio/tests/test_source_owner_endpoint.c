/* Actual endpoint, source owner, copying core and work bridge. Generation
 * preemption/time, kernel queue/timer and native completion remain fixtures. */
#include <stdlib.h>
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
static void source_clock_edge(void);
#define TEST_PCM_CLOCK_HOOK source_clock_edge
#endif
#define TEST_RELAY_PCM_ENTRY retained_relay_models
#include "test_relay_pcm_endpoint.c"
/* The existing endpoint fixture advances the modeled clock during generation.
 * Only that seam is substituted; execute the actual new owner C in this TU. */
#define audio_pcm_generate_frame delayed_generate
#include "../core/audio_pcm_source.c"
#undef audio_pcm_generate_frame

#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
/* Inject at the producer's TCXO read, after the clock has been sampled.
 * The IRQ and recursive kick can neither enter the producer nor consume its
 * scratch. Only the relay's next visit to the pending Host item can prepare. */
enum source_edge { INDEPENDENT,SHARED,URGENT,OLD_STREAM,EXPIRED,ALREADY_DUE };
static enum source_edge edge_kind;
static unsigned edge_armed;
static uint64_t edge_due;
static void source_clock_edge(void)
{
    if(!edge_armed || irq_depth || irq || !ws63_native_work_producer_owned())return;
    edge_armed=0;
    unsigned shared=edge_kind==SHARED;
    clock_us=edge_due+(edge_kind==EXPIRED?endpoint.format.interval_us:40u);
    irq=1;
    ws63_native_work_observe_deadline(endpoint.tx.generation+(edge_kind==OLD_STREAM?1u:0u),
        shared?7u:WS63_SOURCE_TIMER_TOKEN_BIT+7u,edge_due,clock_us,shared);
    ws63_native_work_notify_deadline();
    if(edge_kind==URGENT)ws63_native_work_notify_receive();
    irq=0;
    assert(ws63_native_work_kick()==AUDIO_E_BUSY && !source_owner.prepared_done);
}
static void edge_notify_submit(void *unused)
{ (void)unused;ws63_native_work_notify_submission(); }
static void check_source_edge(enum source_edge kind)
{
    task_id=11;
    ws63_native_work_stats before,after;ws63_native_work_get_stats(&before);
    unsigned index=source_owner.status.next;
    edge_kind=kind;edge_armed=1;
    edge_due=endpoint.origin+(uint64_t)index*endpoint.format.interval_us;
    if(kind==ALREADY_DUE)core.backend.notify_submit=edge_notify_submit;
    clock_us=edge_due-(kind==ALREADY_DUE?0u:1u);
    assert(ws63_native_work_kick()==AUDIO_OK && !edge_armed && relay_queued);
    assert(source_attempt.pending==(kind==ALREADY_DUE) && !source_owner.prepared_done);
    assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_E_BUSY);
    assert(ws63_native_work_kick()==AUDIO_E_BUSY);
    ws63_native_work_get_stats(&after);
    assert(after.posted==before.posted+1 && !core.source_borrows && transmissions==index);
    if(kind==INDEPENDENT) {
        assert(source_owner.prepared_at==edge_due+40 && source_owner.prepared_index==index &&
            source_owner.prepared_done==edge_due+40+generation_delay);
        assert(after.prepare_calls==before.prepare_calls+1 && after.prepare_ready==before.prepare_ready+1);
        assert(!source_attempt.pending && !core.stats.tx_used && core.stats.credits==2);
        try_host_claim=1;
    } else {
        assert(!source_owner.prepared_done && after.prepare_ready==before.prepare_ready);
        unsigned rejected=(kind==OLD_STREAM || kind==EXPIRED)?1u:0u;
        assert(after.prepare_calls==before.prepare_calls+rejected);
        if(kind!=ALREADY_DUE) {
            relay_run(1); /* no stale public attempt or credit to retire */
            assert(!core.stats.tx_used && core.stats.credits==2 && source_owner.status.next==index);
            assert(ws63_native_work_wait()==AUDIO_OK); /* dirty wake survives cancellation */
            return;
        }
    }
    relay_run(0);
    assert(!try_host_claim && transmissions==index+1 && endpoint.submitted==transmissions &&
        source_owner.status.next==index+1 && !source_owner.prepared_done &&
        !core.source_borrows && core.stats.credits==2);
}
#endif

/* The endpoint owns this note until the worker takes an independent copy.
 * None of the worker's output fields belong to a newly accepted attempt. */
static void check_fresh_note(void)
{
    const ws63_source_job_sample *p=&endpoint.relay_job;
    const audio_pcm_source_record *s=&source_attempt.record;
    assert(p->parent==source_attempt.parent && p->generation==source_attempt.generation);
    assert(p->index==s->index && p->ticket==s->ticket && p->result==s->result);
    assert(p->due_us==s->scheduled_us && p->generated_us==s->generated_us);
    assert(p->producer_enter_us==s->entered_us && p->producer_exit_us==source_attempt.producer_exit_us);
    assert(p->generation_enter_us==source_attempt.generation_enter_us && p->submitted_us==source_attempt.submitted_us);
    assert(p->submit_enter_us==(s->submit_called?s->submit_us:0) && p->phase_mask==(unsigned)!!s->submit_called);
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    assert(p->host_claim_us==(source_attempt.host_claimed?source_attempt.admission_us:0));
#endif
    assert(!p->host_enter_us && !p->host_exit_us && !p->post && !p->valid);
    assert(!p->flush_enter_us && !p->flush_return_us && p->flush_result==AUDIO_OK);
#ifdef WS63_AUDIO_SOURCE_FLUSH_PROFILE
    assert(!p->flush_steps && !p->flush_error);
    for(unsigned i=0;i<3;i++)assert(!p->flush_step_us[i]);
#endif
#ifdef WS63_AUDIO_SOURCE_RELEASE_TRACE
    const ws63_source_release *a=&p->release,*b=&source_attempt.release;
    assert(a->due_us==b->due_us && a->fired_us==b->fired_us && a->generation==b->generation);
    assert(a->token==b->token && a->serial==b->serial && a->flags==b->flags && a->cache_evicted==b->cache_evicted);
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
    assert(a->entered_us==b->entered_us && a->irq_id==b->irq_id &&
        a->irq_handler==b->irq_handler && a->entry_flags==b->entry_flags);
    assert(a->arm_begin_us==b->arm_begin_us && a->arm_return_us==b->arm_return_us &&
        a->arm_wait_us==b->arm_wait_us && a->arm_flags==b->arm_flags);
#endif
#endif
}

#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
static void check_auth_capture(unsigned scenario)
{
    ws63_auth_source_stats stats,old;
    memset(&stats,0xa5,sizeof(stats));old=stats;
    uint32_t parent=endpoint.parent_generation,gen=endpoint.tx.generation;
    assert(task_id==11 && ws63_native_work_auth_read(parent,gen,&stats)==AUDIO_E_CONTEXT);
    task_id=15;
    assert(ws63_native_work_auth_read(parent+1,gen,&stats)==AUDIO_E_STALE);
    assert(ws63_native_work_auth_read(parent,gen+1,&stats)==AUDIO_E_STALE);
    irq=1;assert(ws63_native_work_auth_read(parent,gen,&stats)==AUDIO_E_CONTEXT);irq=0;
    assert(!memcmp(&stats,&old,sizeof(stats)));
    assert(ws63_native_work_auth_read(parent,gen,&stats)==AUDIO_OK);
    unsigned claimed=scenario==24 || scenario==28 || scenario==34 || scenario==35 || scenario==38;
    unsigned accepted=claimed && scenario!=35;
    assert(stats.parent==parent && stats.generation==gen && stats.checks==1);
    assert(!stats.errors && !stats.saturated && !stats.blocked && !stats.empty && stats.ready==1);
    assert(stats.taken==claimed && stats.samples==claimed && stats.deferred==1-claimed);
    assert(stats.accepted==accepted);
    if(claimed) {
        const ws63_auth_source_sample *s=&stats.sample[0];
        check_fresh_note();
        ws63_source_job_stats jobs;ws63_source_job_sample original;
        assert(ws63_native_work_source_read(0,&jobs,&original)==AUDIO_OK);
        assert(s->frame==0 && s->post==original.post && s->ticket==original.ticket && s->post);
        assert(s->due==original.due_us && s->generated==original.generated_us &&
            s->claimed==original.host_claim_us && s->submitted==original.submitted_us &&
            s->flush==original.flush_return_us && s->result==original.result && s->status==original.flush_result);
        assert(stats.calls==(original.phase_mask!=0) && stats.flushed==(original.phase_mask==7));
        assert(s->mask==original.phase_mask && (!accepted || s->mask==7));
        if(!accepted)assert(s->result==AUDIO_E_NO_CREDIT && !s->ticket);
    }
    task_id=11;
}
#endif

int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
    if(mode==50){test_play=1;mode=46;}
    if(mode>=51 && mode<=62) {
        play_case=mode;test_play=(mode<58 || mode==62);
        mode=mode==51?40u:43u;
    }
    if(mode==63) {
        relay_setup(1);
        uint64_t origin=endpoint.origin;
        clock_us=origin+600u;
        assert(audio_pcm_endpoint_prepare(endpoint.tx.generation,origin+2001u)==AUDIO_E_STALE);
        clock_us=origin+10100u;
        assert(audio_pcm_endpoint_prepare(endpoint.tx.generation,origin+500u)==AUDIO_E_TIMEOUT);
        clock_us=origin+600u;
        assert(audio_pcm_endpoint_prepare(endpoint.tx.generation,origin+500u)==AUDIO_OK);
        assert(source_owner.prepared_done && source_owner.prepared_index==0u);
        test_wake_shift_us=400u;
        endpoint.next=1u;
        assert(stream_source_wake_due(origin+900u)==origin+10000u);
        endpoint.next=4u;
        assert(stream_source_wake_due(origin+30300u)==origin+40300u);
        assert(stream_source_wake_due(origin+35000u)==origin+40400u);
        endpoint.next=0u;
        test_wake_shift_us=0u;
        assert(ws63_native_work_kick()==AUDIO_OK);
        test_window_state=-1;
        test_claim_due_us=origin+1563u;
        try_host_claim=6;
        relay_run(0);
        assert(!transmissions && !endpoint.submitted && !core.stats.tx_used &&
            source_owner.prepared_done && !source_attempt.pending && deadline_due==origin+1563u);
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
        idle_control_ready=0;
        assert(!audio_pcm_endpoint_handoff_ready(endpoint.parent_generation));
        idle_control_ready=1;
        assert(audio_pcm_endpoint_handoff_ready(endpoint.parent_generation)==1);
#endif
        test_claim_due_us=0u;
        clock_us=origin+1563u;
        test_window_state=1;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        try_host_claim=1;
        relay_run(0);
        assert(transmissions==1u && endpoint.submitted==1u && !core.stats.tx_used &&
            core.stats.credits==2u && !source_attempt.pending);

        /* Frame 1: far-future held RX (> now + lead) defers pre-channel AUTH playout,
         * preserving pass.tried for post-channel edge=1 playout + TX binding. */
        clock_us=origin+10600u;
        assert(audio_pcm_endpoint_prepare(endpoint.tx.generation,origin+10500u)==AUDIO_OK);
        assert(source_owner.prepared_done && source_owner.prepared_index==1u);
        play_case=64;test_play=1;test_turn=1;bound_turn=0;play_calls=0;live_calls=0;try_host_claim=1;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        relay_run(0);
        assert(play_calls==1u && bound_turn==1u && transmissions==2u && endpoint.submitted==2u &&
            !core.stats.tx_used && !source_attempt.pending);

        /* Frame 2: simultaneous due sink + due held RX at edge=1 consumes sink, dispatches held RX, and binds TX.
         * Also verify closed non-edge window (-1) preserves pass.tried for edge=1. */
        clock_us=origin+20600u;
        assert(audio_pcm_endpoint_prepare(endpoint.tx.generation,origin+20500u)==AUDIO_OK);
        assert(source_owner.prepared_done && source_owner.prepared_index==2u);
        test_window_state=-1;
        play_case=63;test_play=1;test_turn=0;play_calls=0;live_calls=0;try_host_claim=6;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        relay_run(0);
        assert(!play_calls && !live_calls && transmissions==2u && source_owner.prepared_done);
        test_window_state=1;
        play_case=65;test_play=1;test_turn=1;bound_turn=0;play_calls=0;live_calls=0;try_host_claim=1;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        relay_run(0);
        assert(play_calls==1u && bound_turn==1u && transmissions==3u && endpoint.submitted==3u &&
            !core.stats.tx_used && !source_attempt.pending);
        play_case=0;test_play=0;test_turn=0;bound_turn=0;core.have_playout=0;
        relay_finish();
        return 0;
    }
#endif
    if(mode>=46 && mode<=49) {
        test_turn=mode==47?2u:1u;
        mode=mode-6; /* reuse success, urgent RX and STOP fixtures */
    }
    if(mode>=40 && mode<=45) {
        relay_setup(mode==41?2:1);
        if(mode==44)clock_us+=AUDIO_WS63_PERIODIC_RESPONSE_US;
        if(mode==45)clock_us+=20000u;
        assert(ws63_native_work_kick()==AUDIO_OK);
        if(mode==44) {
            assert(source_attempt.pending && core.stats.tx_used==1);
        } else {
            assert(source_owner.prepared_done && !source_attempt.pending &&
                   !core.stats.tx_used && !source_owner.status.attempts && core.stats.credits==2);
            try_host_claim=mode==42?2:mode==43?3:1;
        }
        relay_run(0);
        if(mode==42 || mode==43) {
            assert(!transmissions && !endpoint.submitted && !core.stats.tx_used);
            if(mode==42) {
                clock_us=endpoint.origin+1500;
                assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
                try_host_claim=1;relay_run(0);
            } else {
                task_id=15;source_run_closed(2);
                assert(!source_owner.prepared_done && !core.source_borrows);
            }
        }
#ifdef WS63_AUDIO_PCM_RX_AFTER_LLCP
        assert(play_calls==test_play);
#endif
        assert(transmissions==(unsigned)(mode!=43) && endpoint.submitted==transmissions);
        assert(source_owner.status.skipped==(mode==45?2u:0u));
        assert(!core.stats.tx_used && core.stats.credits==2 && !source_attempt.pending);
        relay_finish();return 0;
    }
#endif
    if(mode<2)source_and_cancel(mode+1u);
    else if(mode<4) {
        stop_before_host(mode-1u);
        assert(endpoint.source_lease==2 && source_owner.status.lease==2 && !source_owner.status.active);
    } else if(mode==4)priority_and_epochs();
    else if(mode==5)actual_total_budget();
    else if(mode==6) {
        relay_setup(1);uint8_t bytes[320]={0};uint32_t tickets[2];task_id=15;
        for(unsigned i=0;i<2;i++)assert(audio_submit_before(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,clock_us+100000,&tickets[i])==AUDIO_OK);
        held=1;assert(audio_poll(&core)==AUDIO_OK && !core.stats.credits);task_id=11;
        for(unsigned i=0;i<5;i++) {
            clock_us=endpoint.origin+10000u*i;
            assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.record.result==AUDIO_E_NO_CREDIT);relay_run(0);
        }
        assert(source_owner.status.attempts==5 && source_owner.status.rejected==5 && !source_owner.status.accepted);
        task_id=15;held=0;
        for(unsigned i=0;i<2;i++)assert(audio_backend_tx_done(&core,endpoint.tx.generation,tickets[i],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2 && !core.stats.tx_used);
        task_id=11;clock_us=endpoint.origin+50000;
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.record.result==AUDIO_OK);relay_run(0);
        assert(source_owner.status.attempts==6 && source_owner.status.accepted==1 && transmissions==3 && core.stats.credits==2);
        relay_finish();
    }
    else if(mode==7) {
        relay_setup(1);close_on_generation=1;
        assert(ws63_native_work_kick()==AUDIO_OK && relay_handoff_pending());
        assert(!endpoint.rejected && !endpoint.reject_state && source_attempt.pending && !core.stats.tx_used);
        relay_run(0);assert(endpoint.rejected==1 && endpoint.reject_state==1 &&
            !source_attempt.pending && core.state==AUDIO_READY && core.stats.credits==2);relay_finish();
    } else if(mode==8) {
        relay_setup(1);close_on_generation=2;
        assert(ws63_native_work_kick()==AUDIO_E_STATE);
        assert(!endpoint.fault && !endpoint.rejected && source_attempt.pending &&
            !endpoint.submitted && !core.stats.tx_used && core.stats.credits==2 &&
            source_owner.status.rejected==1 && !source_owner.status.accepted && !source_owner.status.busy);
        /* Abort closes the work owner; it must not force-clear the retained
         * endpoint metadata. There was no native/public copy to release. */
        assert(relay_handoff_pending() && !endpoint.relay_pending && !relay_queued);
        task_id=15;
        assert(audio_pcm_endpoint_poll()==AUDIO_E_CANCELLED && endpoint.rejected==1 &&
            !source_attempt.pending && endpoint.fault==AUDIO_E_CANCELLED);
    } else if(mode==9) {
        relay_setup(1);
        uint8_t prior[sizeof(endpoint)];memcpy(prior,&endpoint,sizeof(prior));
        assert(ws63_native_work_kick()==AUDIO_OK);
        assert(memcmp(prior,&endpoint,sizeof(prior))==0);
        assert(source_attempt.pending && !endpoint.submitted && !endpoint.source_attempts &&
            !endpoint.source_polls && !endpoint.source_run.generated && core.stats.tx_used==1);
        assert(!source_relay.running && !source_relay.accounted && !endpoint.relay_running &&
            !endpoint.relay_pending && !endpoint.relay_produced && !endpoint.busy);
        uint64_t generated=source_attempt.record.generated_us;
        /* Wrong-task snapshots cannot import or discard the result. */
        assert(owner_context()==AUDIO_E_CONTEXT && source_attempt.pending && !endpoint.submitted);
        relay_run(0);assert(!source_attempt.pending && endpoint.submitted==1 && endpoint.source_attempts==1 &&
            endpoint.source_polls==1 && endpoint.source_run.first_us==generated && endpoint.source_run.last_us==generated);
        assert(endpoint.relay_job.ticket==source_attempt.record.ticket &&
            endpoint.relay_job.producer_exit_us==source_attempt.producer_exit_us);
        task_id=15;assert(audio_pcm_endpoint_poll()>=0 && audio_pcm_endpoint_poll()>=0);
        assert(endpoint.submitted==1 && endpoint.source_attempts==1 && transmissions==1 && core.stats.credits==2);
        task_id=11;relay_finish();
    } else if(mode==10) {
        relay_setup(1);assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending);
        uint32_t generation=core.generation,parent=source_attempt.parent;
        ++source_attempt.parent;task_id=15;
        unsigned ran=1;
        assert(audio_pcm_endpoint_poll_priority(parent,&ran,NULL)==AUDIO_E_STALE && !ran &&
            source_attempt.pending && !endpoint.relay_job.ticket);
        assert(audio_pcm_endpoint_rearm(parent)==AUDIO_E_BUSY && source_attempt.pending &&
            endpoint.fault==AUDIO_E_STALE && !endpoint.submitted && !endpoint.source_attempts &&
            core.generation==generation && core.stats.tx_used==1 && core.stats.credits==1);
        /* A mismatched note cannot be silently cleared by rearm/old-event
         * handling. Restore only the model corruption to finish safely. */
        source_attempt.parent=parent;task_id=11;expected_source_error=AUDIO_E_STALE;
        relay_run(0);assert(!source_attempt.pending && endpoint.submitted==1 && core.stats.tx_used==1);
    } else if(mode==11) {
        relay_setup(1);
        uint64_t origin=endpoint.origin;uint32_t period=endpoint.format.interval_us;
        /* Host accounting cannot authorize or retarget a source attempt.
         * Restore its coherent values before asking it to import the result. */
        endpoint.origin+=1000;endpoint.next=9;endpoint.format.interval_us=20000;
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending);
        assert(source_attempt.record.index==0 && source_attempt.record.scheduled_us==origin &&
            source_attempt.record.result==AUDIO_OK && source_attempt.record.ticket);
        endpoint.origin=origin;endpoint.next=0;endpoint.format.interval_us=period;
        relay_run(0);
        assert(endpoint.submitted==1 && endpoint.next==1 && endpoint.relay_job.due_us==origin && transmissions==1);
        task_id=15;source_run_closed(3);task_id=11;
        clock_us=origin+period;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending && !endpoint.relay_pending);
        relay_run(0);assert(endpoint.submitted==1 && core.stats.credits==2);
        relay_finish();
    } else if(mode==12) {
        relay_setup(1);assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending);
        uint32_t ticket=source_attempt.record.ticket;
        relay_run(1);assert(source_attempt.pending && !endpoint.relay_pending);
        memset(&endpoint.relay_job,0xa5,sizeof(endpoint.relay_job));
        task_id=15;assert(owner_context()==AUDIO_OK && !source_attempt.pending && source_relay.accounted);
        check_fresh_note();
        assert(endpoint.relay_pending && endpoint.relay_produced==1 && endpoint.relay_job.ticket==ticket);
        task_id=11;clock_us=endpoint.origin+10000;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending && source_relay.accounted);
        assert(source_owner.status.attempts==1 && core.stats.tx_used==1);
        relay_run(0);assert(!source_relay.accounted && !endpoint.relay_pending && transmissions==1 && core.stats.credits==2);
        relay_finish();
    } else if(mode==13) {
        relay_setup(1);close_on_generation=3;
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending && !endpoint.relay_pending);
        assert(source_attempt.record.result==AUDIO_E_CANCELLED && !source_attempt.record.ticket &&
            !source_owner.status.busy && !core.stats.tx_used && core.stats.credits==2);
        expected_source_error=AUDIO_E_CANCELLED;relay_run(0);
        assert(!source_attempt.pending && !source_relay.accounted && !source_relay.lease && !transmissions);
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        expected_source_error=AUDIO_E_CANCELLED;relay_run(0);
        relay_finish();
    } else if(mode==14 || mode==15) {
        relay_setup(1);
        uint64_t origin=endpoint.origin;clock_us=origin-1000;
        assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending()); /* older Host item */
        ws63_native_work_stats before,after;
        ws63_native_work_get_stats(&before);
        clock_us=origin;
        irq=1;ws63_native_work_notify_deadline();ws63_native_work_notify_deadline();irq=0;
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_E_BUSY);
        assert(!source_owner.status.attempts);
        relay_run(mode==15); /* execution and cancellation must both preserve the wake */
        ws63_native_work_get_stats(&after);
        assert(after.deadline_signals==before.deadline_signals+2 &&
            after.deadline_preserved==before.deadline_preserved+(mode==14) &&
            after.deadline_offers==before.deadline_offers);
        /* Model does not deliver a second hardware timer or a one-tick fallback. */
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_OK);
        assert(source_attempt.pending && source_attempt.record.index==0 && source_attempt.record.scheduled_us==origin);
        relay_run(0);ws63_native_work_get_stats(&after);
        assert(after.deadline_offers==before.deadline_offers+1 && after.deadline_signals==before.deadline_signals+2);
        assert(transmissions==1 && endpoint.submitted==1 && core.stats.credits==2);
        assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT); /* no sticky wake/repost */
        relay_finish();
    } else if(mode==16) {
        relay_setup(1);close_on_generation=4;
        ws63_native_work_stats before,after;
        ws63_native_work_get_stats(&before);
        irq=1;ws63_native_work_notify_deadline();irq=0;
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_OK);
        assert(source_attempt.pending && !close_on_generation);
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_E_BUSY);
        relay_run(0);
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_OK);
        assert(!source_attempt.pending && source_owner.status.attempts==1); /* same ordinal */
        relay_run(0);ws63_native_work_get_stats(&after);
        assert(after.deadline_signals==before.deadline_signals+2 && after.deadline_offers==before.deadline_offers+2 &&
            after.deadline_preserved==before.deadline_preserved+1 && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
        assert(transmissions==1 && endpoint.submitted==1 && core.stats.credits==2);
        relay_finish();
    } else if(mode==17) {
        relay_setup(1);uint64_t origin=endpoint.origin;clock_us=origin-1000;
        ws63_native_work_stats before,after;ws63_native_work_get_stats(&before);
        assert(ws63_native_work_kick()==AUDIO_OK && !relay_handoff_pending());
        clock_us=origin+10;source_hint_fixture=1;relay_run(0);
        ws63_native_work_get_stats(&after);
        assert(after.overdue_source_requests==before.overdue_source_requests+1 &&
            after.signals==before.signals && after.rearms==before.rearms+1 &&
            after.deadline_signals==before.deadline_signals && !source_owner.status.attempts);
        /* No timer IRQ or OS tick delivered. The next ordinary relay owns the
         * same source index, and the hint does not directly execute it. */
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick()==AUDIO_OK);
        assert(source_attempt.pending && source_attempt.record.index==0 && source_attempt.record.scheduled_us==origin);
        relay_run(0);ws63_native_work_get_stats(&after);
        assert(after.deadline_offers==before.deadline_offers+1 && transmissions==1 && core.stats.credits==2);
        assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
        relay_finish();
    }
#ifdef WS63_AUDIO_PCM_SOURCE_WAKE_ONCE
    else if(mode>=18 && mode<=20) {
        relay_setup(1);
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending);
        order_receive_result=AUDIO_OK;
        order_receive_due=clock_us+(mode==20?1u:5000u);
        prearm_result=mode==19?AUDIO_E_BUSY:AUDIO_OK;
        unsigned prior_pairs=paired_calls;
        relay_run(0);
        assert(prearm_calls==(mode!=20));
        if(mode!=20)assert(prearm_host_due==order_receive_due);
        assert(paired_calls==prior_pairs+(mode==18?1u:2u) && !source_before_flush);
        assert(transmissions==1 && endpoint.submitted==1 && core.stats.credits==2);
        relay_finish();
    }
#ifdef WS63_AUDIO_PCM_RELAY_READY_PRIORITY
    else if(mode==23) {
        relay_setup(1);
        uint64_t due=endpoint.origin;
        clock_us=due-1000;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        clock_us=due+400;
        preempt_with_prepare=1;relay_run(0);
        assert(!preempt_with_prepare && !transmissions && !relay_queued);
        clock_us=due+1300;
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.record.prepared &&
            source_attempt.record.entered_us==due+400 && source_attempt.admission_us==due+1300);
        relay_run(0);ws63_native_work_stats stats;ws63_native_work_get_stats(&stats);
        assert(stats.prepare_calls==1 && stats.prepare_ready==1 && stats.prepare_used==1);
        assert(transmissions==1 && endpoint.submitted==1 && core.stats.credits==2);
        relay_finish();
    }
#ifdef WS63_AUDIO_PCM_HOST_SOURCE_CLAIM
    else if(mode==39) {
        relay_setup(1);
        uint32_t period=endpoint.format.interval_us,index=1,lease=source_relay.lease;
        uint64_t start=endpoint.origin+period,end=start+period;
        clock_us=start;
        assert(audio_pcm_source_prepare(&source_owner,lease,clock_us)==AUDIO_OK);
        assert(source_owner.prepared_index==index);
        task_id=15;
        uint64_t now=0,host_due=UINT64_MAX;
        clock_us=start-1u;
        assert(!source_claim_fence(endpoint.tx.generation,index,&now,&host_due,NULL,NULL));
        assert(!now && host_due==UINT64_MAX);
        clock_us=start;
        assert(source_claim_fence(endpoint.tx.generation,index,&now,&host_due,NULL,NULL)==end && now==start && !host_due);
        clock_us=end-1u;
        assert(source_claim_fence(endpoint.tx.generation,index,&now,&host_due,NULL,NULL)==end && now==end-1u);
        clock_us=end;
        assert(!source_claim_fence(endpoint.tx.generation,index,&now,&host_due,NULL,NULL) && now==end-1u);

        audio_pcm_source_record unchanged={.ticket=99};
        assert(audio_pcm_source_claim_prepared(&source_owner,lease,index,end,&unchanged)==AUDIO_E_BUSY);
        assert(audio_pcm_source_claim_prepared(&source_owner,lease,index+1u,end,&unchanged)==AUDIO_E_BUSY);
        assert(audio_pcm_source_claim_prepared(&source_owner,lease,UINT32_MAX,end,&unchanged)==AUDIO_E_ARGUMENT);
        assert(unchanged.ticket==99 && !core.source_borrows && !core.stats.tx_used && core.stats.credits==2 &&
            !source_owner.status.next && !source_owner.status.attempts && source_owner.prepared_done);
        assert(audio_pcm_source_slot_remaining(UINT64_MAX-5u,10,0,UINT64_MAX)==5);
        assert(!audio_pcm_source_slot_remaining(start,0,index,start));
        assert(audio_pcm_source_slot_remaining(1,UINT32_MAX,UINT32_MAX-1u,
            1u+(uint64_t)UINT32_MAX*(UINT32_MAX-1u))==UINT32_MAX);
        relay_finish();
    }
    else if(mode>=34 && mode<=37) {
        relay_setup(1);uint8_t bytes[320]={0};uint32_t tickets[2];
        task_id=15;
        for(unsigned i=0;i<2;++i)
            assert(audio_submit(&core,endpoint.tx,bytes,sizeof(bytes),clock_us,&tickets[i])==AUDIO_OK);
        held=1;assert(audio_poll(&core)==AUDIO_OK && !core.stats.credits && transmissions==2);
        try_pressure_claim=mode-33u;
        pressure_done=mode!=35?tickets[0]:0;
        if(mode==37)collect_stops=1;
        task_id=11;
        assert(ws63_native_work_kick()==AUDIO_OK && source_owner.prepared_done &&
            !source_attempt.pending && !source_owner.status.attempts && !collect_requests);
        held=0;relay_run(0);
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        check_auth_capture(mode);
#endif
        assert(!try_pressure_claim && !pressure_done && transmissions==(mode==34?3u:2u));
        assert(endpoint.submitted==(mode==34?1u:0u) && endpoint.reject_credit==(mode==35?1u:0u));
        assert(!source_attempt.pending && !core.source_borrows);
        task_id=15;
        ws63_native_work_stats stats;ws63_native_work_get_stats(&stats);
        assert(stats.prepare_calls==1 && stats.prepare_ready==1 &&
            stats.prepare_used==(mode<=35?1u:0u) && stats.host_prepare_used==stats.prepare_used);
        if(mode!=37) {
            assert(core.stats.credits==(mode==35?0u:1u));
            if(mode==35)assert(audio_backend_tx_done(&core,endpoint.tx.generation,tickets[0],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
            assert(audio_backend_tx_done(&core,endpoint.tx.generation,tickets[1],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        } else assert(audio_get_state(&core)==AUDIO_READY);
        assert(audio_poll(&core)==AUDIO_OK && core.stats.credits==2 && !core.stats.tx_used);
        relay_finish();
    }
    else if((mode>=24 && mode<=28) || mode==38) {
        int claimed=mode==24 || mode==28 || mode==38;
        relay_setup(1);
        uint64_t due=endpoint.origin;
        clock_us=due-1000;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        clock_us=due+400;preempt_with_prepare=mode==38?2u:1u;try_host_claim=mode==38?1u:mode-23u;
        relay_run(0);
#ifdef WS63_AUDIO_PCM_SOURCE_AFTER_AUTH
        check_auth_capture(mode);
#endif
        assert(!preempt_with_prepare && !try_host_claim && !relay_queued && !source_attempt.pending);
        assert(transmissions==(unsigned)claimed && endpoint.submitted==transmissions);
        if(mode==26) {
            task_id=15;source_run_closed(2);
            assert(!source_owner.prepared_done && !source_owner.status.busy &&
                !core.source_borrows && !core.stats.tx_used && core.stats.credits==2);
        } else {
            if(mode==27)clock_us+=450;
            else clock_us=due+1300;
            assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending==!claimed);
            if(mode==27)assert(source_attempt.record.prepared && source_attempt.record.index==0 &&
                source_attempt.record.entered_us==due+400);
            relay_run(0);ws63_native_work_stats stats;ws63_native_work_get_stats(&stats);
            assert(stats.prepare_used==1 && stats.host_prepare_used==(unsigned)claimed);
            assert(transmissions==1 && endpoint.submitted==1 && core.stats.credits==2);
            task_id=15;ws63_source_job_stats job_stats;ws63_source_job_sample job;
            assert(ws63_native_work_source_read(0,&job_stats,&job)==AUDIO_OK &&
                job_stats.completed==1 && job.valid && job.phase_mask==7);
            if(claimed)assert(job.host_enter_us<job.host_claim_us && job.generated_us<=job.host_claim_us &&
                job.host_claim_us<=job.submit_enter_us && job.submitted_us<=job.flush_enter_us);
            else assert(!job.host_claim_us && job.producer_exit_us<=job.host_enter_us);
            if(mode==24){check_source_edge(INDEPENDENT);check_source_edge(ALREADY_DUE);}
            if(mode==25)check_source_edge(URGENT);
            if(mode==27)check_source_edge(EXPIRED);
            if(mode==28)check_source_edge(OLD_STREAM);
            if(mode==38)check_source_edge(SHARED);
        }
        relay_finish();
    }
#endif
#endif
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    else if(mode==21 || mode==22) {
        relay_setup(1);
        uint64_t due=endpoint.origin;
        clock_us=due-1000;
        assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
        clock_us=due+400;
        irq=1;ws63_native_work_observe_deadline(endpoint.tx.generation,
            WS63_SOURCE_TIMER_TOKEN_BIT+1,due,clock_us,0);ws63_native_work_notify_deadline();irq=0;
        if(mode==22)close_on_generation=5; /* original Host item runs inside preparation */
        assert(ws63_native_work_kick()==AUDIO_E_BUSY && source_owner.prepared_at==due+400);
        assert(!source_attempt.pending && !core.stats.tx_used && core.stats.credits==2 &&
            !source_owner.status.attempts);
        if(mode==21) {assert(ws63_native_work_kick()==AUDIO_E_BUSY);relay_run(0);}
        else assert(!relay_queued && !close_on_generation);
        clock_us=due+1300;
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.record.prepared &&
            source_attempt.record.entered_us==due+400 && source_attempt.admission_us==due+1300);
        relay_run(0);ws63_native_work_stats s;ws63_native_work_get_stats(&s);
        assert(s.prepare_calls==1 && s.prepare_ready==1 && s.prepare_used==1);
        assert(transmissions==1 && endpoint.submitted==1 && core.stats.credits==2);
        relay_finish();
    }
#endif
    else if(mode==39) {
        /* Skip slots both inside and outside the release trace. The relay
         * only screens for due work. The owner still assigns each ordinal. */
        relay_setup(1);
        generation_delay=0;
        const uint32_t frame[]={0,1,3,4,6,7};
        for(unsigned i=0;i<sizeof(frame)/sizeof(frame[0]);i++) {
            uint64_t due=endpoint.origin+frame[i]*UINT64_C(10000);
            clock_us=endpoint.origin+(uint64_t)source_owner.status.next*10000u-1u;
            assert(ws63_native_work_kick()==AUDIO_OK && !source_attempt.pending);
            relay_run(0);
            assert(transmissions==i && source_owner.status.attempts==i && core.stats.credits==2);
            clock_us=due+((i%2 || i==2)?9999u:0u);
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
            ws63_native_work_observe_arm(endpoint.tx.generation,1,due,due-100,due-95,95);
#endif
            irq=1;
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
            ws63_native_work_source_irq_enter(27,0x10aabcu,due-2);
#endif
            ws63_native_work_observe_deadline(endpoint.tx.generation,1,due,due,0);
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
            ws63_native_work_source_irq_exit(27,0x10aabcu);
#endif
            /* Ensure lookup uses the actual due time even on the skipped
             * ordinal, not the previous hint or most recent timer. */
            if(clock_us>due)ws63_native_work_observe_deadline(endpoint.tx.generation,2,due+1,clock_us,0);
            irq=0;
            assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending);
            assert(source_attempt.record.scheduled_us==due && source_attempt.record.index==frame[i]);
            assert(source_attempt.release.due_us==(i<WS63_SOURCE_JOB_SAMPLES?due:0));
#ifdef WS63_AUDIO_SOURCE_IRQ_ENTRY
            assert(source_attempt.release.arm_begin_us==(i<WS63_SOURCE_JOB_SAMPLES?due-100:0));
            assert(source_attempt.release.entered_us==(i<WS63_SOURCE_JOB_SAMPLES?due-2:0));
#endif
            assert(!endpoint.relay_pending);
            memset(&endpoint.relay_job,0xa5,sizeof(endpoint.relay_job));
            relay_run(0);
            check_fresh_note();
            assert(!endpoint.fault && transmissions==i+1 && endpoint.next==frame[i]+1 &&
                endpoint.skipped==frame[i]-i && core.stats.credits==2 && !core.stats.tx_used);
        }
        relay_finish();
    }
    else if(mode>=29 && mode<=33) {
        relay_setup(1);
        uint64_t due=endpoint.origin+20000;
        if(mode==30)generation_delay=0;
        clock_us=due+(mode==30?9999u:0u);
        assert(ws63_native_work_kick()==AUDIO_OK && source_attempt.pending);
        assert(source_attempt.record.index==2 && source_attempt.record.skipped==2 &&
            source_attempt.record.scheduled_us==due && core.stats.tx_used==1);
        if(mode<=30) {
            relay_run(0);
            assert(!endpoint.fault && endpoint.phase_sum==(mode==30?9999u:0u));
            assert(endpoint.next==3 && endpoint.skipped==2 && transmissions==1 && core.stats.credits==2);
            relay_finish();
        } else {
            uint64_t admission=mode==31?due+10000:mode==32?due-1:due;
            source_attempt.record.entered_us=admission;
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
            source_attempt.admission_us=admission;
#endif
            if(mode==33)source_attempt.record.scheduled_us++;
            expected_source_error=AUDIO_E_STALE;relay_run(0);
            assert(endpoint.fault==AUDIO_E_STALE && !expected_source_error);
            assert(source_attempt.pending && !endpoint.relay_pending && !source_relay.accounted);
            assert(!endpoint.source_attempts && !endpoint.phase_sum && !transmissions);
            assert(core.stats.tx_used==1 && core.stats.credits==1); /* old public copy still owned */
        }
    } else assert(0);
    task_id=15;source_run_closed(3);
    assert(endpoint.source_status_result==AUDIO_OK && !endpoint.source_status.active && !endpoint.source_status.busy);
    assert(endpoint.source_status.lease==endpoint.source_lease &&
        endpoint.source_status.attempts==endpoint.source_status.accepted+endpoint.source_status.rejected);
    assert(audio_pcm_source_init(&source_owner,&core,endpoint_pcm,sizeof(endpoint_pcm))==AUDIO_E_STATE);
#ifdef WS63_AUDIO_PCM_ZERO_TRACE
    assert(!core.zero_trace.invalid && !core.zero_trace.overflow);
#endif
    puts("Serialized relay + actual PCM source owner/core lifecycle PASS; no RF or concurrent scheduler proof");return 0;
}
