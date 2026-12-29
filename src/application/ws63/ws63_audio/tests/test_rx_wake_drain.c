/* Real native ISR/FIFO/custody and real work/event bridge together. Kernel,
 * ROM/EM, timing and transport remain fixtures. No formal PCM/RF success. */
#ifdef WS63_AUDIO_PCM_HOST_WALL
/* Exercise component.cmake's snapshot reader flags here. The separately
 * compiled ws63_native_work.c still has the runtime counter hooks. */
#undef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
#endif
#define WS63_RX_COMPOSITION_MAIN preserved_rx_handoff_models
#define WS63_TEST_IRQ_RESTORE 1
#include "test_rx_handoff_composition.c"

static unsigned inject,host_feed,other,budget=AUDIO_RX_SLOTS,borrow_checks;
static unsigned poll_lock_count,feed_on_restore;
static unsigned offer_prepare,prepared;
#ifdef WS63_RX_WAKE_TRACE
static unsigned producer_feed,tail_feed;
static ws63_rx_wake_trace previous_wake,last_wake;
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifndef WS63_RX_NOTIFY_STAGE
#error "TX reserve fixture must exercise the RX notification stage"
#endif
_Static_assert(sizeof(ws63_native_rx)==752,"fixed reserve ABI");
static uint8_t next_marker,last_marker,previous_marker;
static uint64_t marked_at[2];
#ifdef WS63_RX_PRIOR_HISTORY
static const struct {
    unsigned prefix,tail;
    audio_result result;
} prior_cases[]={
    {0,0,AUDIO_OK},{0,6,AUDIO_OK},{0,7,AUDIO_OK},{0,35,AUDIO_OK},
    {29,5,AUDIO_OK},{31,1,AUDIO_E_RESOURCE},{32,0,AUDIO_E_RESOURCE},
    {0,1,AUDIO_E_DATA},{1,1,AUDIO_E_STALE}
};
static unsigned prior_case,prior_checked;
static void check_prior(const ws63_native_rx *r)
{
    const uint64_t before=r->enqueue_before_us,after=r->enqueue_after_us,t=work_clock;
    const unsigned locks=fixture_irq_locks;
    const uint8_t stage=r->notify_stage;
    ws63_rx_wake_trace w=r->wake;
    ws63_rx_prior out;
#define PRIOR() ws63_native_work_rx_prior(&w,before,after,r->dequeued_us,stage,r->notify_age_us,&out)
    audio_result result=PRIOR();
    if(w.notify_post==w.take_post || !stage || w.cancelled || w.notify_post+1u!=w.take_post) {
        assert(result!=AUDIO_OK);
    } else {
        assert(result==prior_cases[prior_case].result);
        ++prior_checked;
        if(result==AUDIO_OK) {
            unsigned n=prior_cases[prior_case].tail,room=31u-prior_cases[prior_case].prefix;
            unsigned kept=n<room?n:room;
            if(kept>WS63_RX_PRIOR_POINTS)kept=WS63_RX_PRIOR_POINTS;
            assert(out.total==n && out.used==kept && out.overflow==(n>kept) && out.history_overflow==(n>room));
            assert(out.before_us==before && out.age_us==r->notify_age_us &&
                   out.reserve_us==w.reserve_us && w.reserve_us<=out.next_enter_us &&
                   out.next_enter_us<=r->dequeued_us);
            assert(out.notify_token==w.notify_token && out.take_token==w.take_token &&
                   out.notify_post==w.notify_post && out.take_post==w.take_post &&
                   out.notify.stage==stage && out.notify.at_us==after-r->notify_age_us &&
                   out.entered_us<=out.notify.at_us && after<=out.exit_us && out.exit_us<=w.reserve_us);
            for(unsigned i=0;i<kept;i++) {
                assert(out.points[i].stage==(i&1u?WS63_STAGE_FLUSH:WS63_STAGE_SOURCE) &&
                       out.points[i].mark==out.notify.mark+i+1u &&
                       out.points[i].at_us>=after && out.points[i].at_us<=out.exit_us);
            }
            assert(ws63_native_work_rx_prior(&w,before,after,r->dequeued_us,stage,r->notify_age_us+1u,&out)!=AUDIO_OK);
            assert(ws63_native_work_rx_prior(&w,after+1u,after,r->dequeued_us,stage,r->notify_age_us,&out)!=AUDIO_OK);
            assert(ws63_native_work_rx_prior(&w,before,after,before,stage,r->notify_age_us,&out)!=AUDIO_OK);
            assert(ws63_native_work_rx_prior(&w,before,after,r->dequeued_us,0,r->notify_age_us,&out)!=AUDIO_OK);
            in_irq=1;assert(PRIOR()==AUDIO_E_CONTEXT);in_irq=0;
            rx_tid=14;assert(PRIOR()==AUDIO_E_CONTEXT);rx_tid=15;
#define BAD_PRIOR(change) do { change;assert(PRIOR()!=AUDIO_OK);w=r->wake; } while(0)
            BAD_PRIOR(++w.take_post);BAD_PRIOR(++w.notify_post);
            BAD_PRIOR(++w.notify_token);BAD_PRIOR(++w.take_token);
            BAD_PRIOR(++w.reserve_us);BAD_PRIOR(w.valid=0);BAD_PRIOR(w.cancelled=1);
            BAD_PRIOR(w.state|=WS63_RX_PRODUCING);BAD_PRIOR(w.route=WS63_RX_WAKE_QUEUED);
#undef BAD_PRIOR
        }
    }
    assert(work_clock==t && fixture_irq_locks==locks);
#undef PRIOR
}
#endif
static void stamp_marker(void)
{
    assert(ws63_native_work_stage(next_marker)==AUDIO_OK);
    marked_at[posts&1u]=work_clock;
    unsigned key=osal_irq_lock();
    ws63_rx_wake_trace current={0};uint32_t age=77;
    (void)ws63_native_work_rx_notice_locked(&current);
    uint64_t t=work_clock;
    assert(ws63_native_work_rx_stage_locked(&current,t,&age)==next_marker && age==0);
    assert(ws63_native_work_rx_stage_locked(&current,t+UINT32_MAX,&age)==next_marker && age==UINT32_MAX);
    assert(!ws63_native_work_rx_stage_locked(&current,t+UINT32_MAX+1,&age) && !age);
    assert(!ws63_native_work_rx_stage_locked(&current,t-1,&age) && !age);
    ++current.notify_post;
    assert(!ws63_native_work_rx_stage_locked(&current,t+1,&age) && !age);
    --current.notify_post;++current.notify_token;
    assert(!ws63_native_work_rx_stage_locked(&current,t+1,&age) && !age);
    assert(work_clock==t && nesting==1);
    osal_irq_restore(key);next_marker=0;
}
#endif
#endif
#ifdef WS63_AUDIO_PCM_HOST_WALL
static ws63_host_snapshot gap_observed;
static unsigned sample_gap, gap_parent=11, gap_generation=1, irq_enabled, irq_invalid;
static uint32_t fixture_total;
static ws63_irq_parts fixture_parts;
static ws63_entry_irq newest_entry,previous_entry;
static unsigned invalidate_entry;
void ws63_irq_runtime_enable(void)
{
    assert(!in_irq && !nesting && rx_tid==15);
    irq_enabled=1;
}
int ws63_irq_runtime_read_locked(uint32_t *total,ws63_irq_parts *parts)
{
    assert(!in_irq && nesting && (rx_tid==14 || rx_tid==15));
    if(parts)*parts=(irq_enabled && !irq_invalid)?fixture_parts:(ws63_irq_parts){0};
    if(!irq_enabled || irq_invalid)return 0;
    *total=fixture_total;
    return 1;
}
#endif
static ws63_receive_drain_stats drain_stats(void)
{
    ws63_receive_drain_stats s;
    assert(ws63_native_work_receive_stats(&s)==AUDIO_OK);return s;
}
static void received_for_drain(const ws63_native_rx *r,void *unused)
{
    (void)unused;assert(!in_irq && !nesting && rx_tid==15);
    assert(r->handle==3 || r->handle==4);
    ++native_callbacks;
#ifdef WS63_RX_WAKE_TRACE
    previous_wake=last_wake;last_wake=r->wake;
#ifdef WS63_RX_NOTIFY_STAGE
#ifdef WS63_RX_PRIOR_HISTORY
    check_prior(r);
#endif
    previous_marker=last_marker;last_marker=r->notify_stage;
    if(last_marker) {
        assert(last_wake.state&WS63_RX_ACTIVE);
        assert(r->notify_age_us && r->enqueue_after_us-r->notify_age_us==marked_at[last_wake.notify_post&1u]);
    } else assert(!r->notify_age_us);
#endif
    assert(last_wake.valid && last_wake.take_post==posts && last_wake.take_token &&
           last_wake.reserve_us && last_wake.reserve_us<=r->dequeued_us);
#ifdef WS63_AUDIO_PCM_HOST_WALL
    previous_entry=newest_entry;
    ws63_native_work_rx_entry(&last_wake,&newest_entry);
    ws63_entry_irq absent={0};
    ws63_rx_wake_trace stale=last_wake;
    ++stale.take_post;absent.token=1;ws63_native_work_rx_entry(&stale,&absent);
    assert(!absent.token && !absent.at_us);
    stale=last_wake;stale.cancelled=1;absent.token=1;ws63_native_work_rx_entry(&stale,&absent);
    assert(!absent.token && !absent.total_us);
    stale=last_wake;++stale.notify_post;absent.token=1;ws63_native_work_rx_entry(&stale,&absent);
    assert(!absent.token && !absent.post);
#endif
#endif
    /* Neither dequeue nor callback entry acknowledges its borrowed record. */
    assert(drain_stats().checks==borrow_checks);
    if(inject){inject=0;feed();}
}
static void produce_for_drain(void *unused)
{
    (void)unused;assert(ws63_native_work_producer_owned());
    assert(ws63_native_work_receive_drained()==AUDIO_E_CONTEXT);
#ifdef WS63_RX_WAKE_TRACE
    if(producer_feed) {
        producer_feed=0;feed();
        assert(ws63_native_work_kick()==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_HOST_WALL
        fixture_total+=8;fixture_parts.gle_us+=8;++fixture_parts.completed;
        if(invalidate_entry)irq_invalid=1;
#endif
    }
#endif
}
static audio_result prepare_in_producer(uint32_t generation,uint64_t due)
{
    assert(!in_irq && !nesting && rx_tid==14 && generation==1 && due==100);
    ++prepared;return AUDIO_OK;
}
static void host_for_drain(void *unused)
{
    (void)unused;assert(rx_tid==15 && !nesting && !in_irq);
#ifdef WS63_RX_NOTIFY_STAGE
#ifdef WS63_RX_PRIOR_HISTORY
    if(tail_feed)for(unsigned i=0;i<prior_cases[prior_case].prefix;i++)
        assert(ws63_native_work_stage(WS63_STAGE_CHANNEL)==AUDIO_OK);
#endif
    if(next_marker)stamp_marker();
#ifdef WS63_RX_PRIOR_HISTORY
    if(tail_feed && prior_case==8) {
        work_clock-=10; /* two indistinguishable markers in one TCXO bin */
        assert(ws63_native_work_stage(WS63_STAGE_PERIODIC)==AUDIO_OK);
    }
#endif
#endif
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(ws63_native_work_source_scope(gap_parent,gap_generation,10000)==AUDIO_OK);
    if(sample_gap)assert(ws63_native_work_snapshot(&gap_observed)==AUDIO_OK);
#endif
    if(offer_prepare) {
        offer_prepare=0;
        in_irq=1;ws63_native_work_observe_deadline(1,8,100,100,1);in_irq=0;
        unsigned writes=event_writes;
        ws63_native_work_notify();
        feed();
        assert(event_writes==writes+2); /* both can wake the available source preparer */
        rx_tid=14;
        assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_BUSY);
        assert(prepared==1);
        rx_tid=15;
    }
    if(host_feed) {
        host_feed=0;unsigned writes=event_writes;
        feed();
        assert(event_writes==writes);
    }
    unsigned writes=event_writes;
    if(other&1u)ws63_native_work_notify();
    if(other&2u)ws63_native_work_notify_submission();
    if(other&4u)ws63_native_work_notify_deadline();
    if(other&8u)ws63_native_work_notify_control();
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    if(other&64u) { timer_irq_injection=in_irq=1;ws63_native_work_notify_host_deadline();timer_irq_injection=in_irq=0; }
#endif
    assert(event_writes==writes+!!(other&4u)); /* only the deadline writes during Host ownership */
    borrow_checks=drain_stats().checks;
    unsigned before=fixture_irq_locks;
    if(feed_on_restore)fixture_after_irq_restore=feed;
    assert(ws63_native_iob_poll_budget(budget)==AUDIO_OK);
    poll_lock_count=fixture_irq_locks-before;
#ifdef WS63_RX_WAKE_TRACE
    if(tail_feed){
        tail_feed=0;feed();
#ifdef WS63_RX_PRIOR_HISTORY
        for(unsigned i=0;i<prior_cases[prior_case].tail;i++)
            assert(ws63_native_work_stage(i&1u?WS63_STAGE_FLUSH:WS63_STAGE_SOURCE)==AUDIO_OK);
        if(prior_case==7)assert(ws63_native_work_stage(0)==AUDIO_E_ARGUMENT);
#endif
    }
#endif
}
static void turn(void)
{ assert(ws63_native_work_kick()==AUDIO_OK);execute_host(); }
static void notified_turn(void)
{ assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_OK);execute_host(); }
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
static void host_deadline(void)
{ timer_irq_injection=in_irq=1;ws63_native_work_notify_host_deadline();timer_irq_injection=in_irq=0; }
static void test_host_deadline_deferral(void)
{
    unsigned writes=event_writes;
    /* When the slot is free, wake the relay immediately. */
    host_deadline();
    assert(event_writes==++writes);
    notified_turn();
    /* An already queued callback owns the Host-lane service. */
    assert(ws63_native_work_kick()==AUDIO_OK);
    host_deadline();
    assert(event_writes==writes && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    execute_host();
    assert(event_writes==writes && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    /* A deadline arriving after entry can need another Host turn. */
    other=64;turn();other=0;
    assert(event_writes==++writes);
    rx_tid=15;assert(drain_stats().source_mask==64u);rx_tid=14;
    notified_turn();
    /* Native cancellation transfers the still-pending work back to relay. */
    assert(ws63_native_work_kick()==AUDIO_OK);
    host_deadline();
    assert(event_writes==writes);
    pending_execute=NULL;rx_tid=15;pending_cancel(pending_instance,0,pending_argument);rx_tid=14;
    assert(event_writes==++writes);
    notified_turn();
    /* An actual source preparation lease remains immediately actionable. */
    assert(ws63_native_work_kick()==AUDIO_OK);
    in_irq=1;ws63_native_work_observe_deadline(1,9,100,100,1);in_irq=0;
    unsigned calls=prepared;
    host_deadline();
    assert(event_writes==++writes && ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY && prepared==calls+1);
    execute_host();
    ws63_native_work_stats stats;
    ws63_native_work_get_stats(&stats);
    assert(stats.host_timer_signals==5 && stats.host_timer_queued==2 && stats.host_timer_active==1);
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
}
#endif
int main(void)
{
#ifdef WS63_RX_WAKE_TRACE
    /* There is no receipt until exactly one notification has returned in
     * this outer interval. An intervening RX must invalidate the result. */
    ws63_rx_wake_trace stamp={0};
    unsigned key=osal_irq_lock();
    uint32_t serial=ws63_native_work_rx_notice_locked(&stamp);
    assert(!ws63_native_work_rx_route_locked(serial));
    ws63_native_work_notify_receive();
    assert(ws63_native_work_rx_route_locked(serial)==WS63_RX_WAKE_OFF);
    ws63_native_work_notify_receive();
    assert(!ws63_native_work_rx_route_locked(serial));
    osal_irq_restore(key);
#endif
    rx_tid=15;length=323;env[6]=0x83;env[40]=3;lm[0]=3;lm[2]=0x20;lm[58]=0xa0;lm[59]=0x0f;
    for(unsigned i=0;i<sizeof(expected);i++)expected[i]=(uint8_t)(i*37u+11u);
    assert(ws63_native_iob_init(received_for_drain,NULL)==AUDIO_OK);
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK && ws63_native_iob_rx_epoch(3,11,1)==AUDIO_OK);
    rx_tid=14;assert(ws63_native_work_configure(host_for_drain,NULL)==AUDIO_OK);
    assert(ws63_native_work_signal_enable()==AUDIO_OK && ws63_native_work_set_producer(produce_for_drain,NULL)==AUDIO_OK);
    assert(ws63_native_work_set_source_prepare(prepare_in_producer)==AUDIO_OK);
    turn();
#ifdef WS63_AUDIO_PCM_HOST_WALL
    /* Keep the previous exit immutable across a total wrap and a new
     * generation. Invalid IRQ reads must not reuse a previous token. */
    sample_gap=1;
    fixture_parts=(ws63_irq_parts){UINT32_MAX,UINT32_MAX-9u,5,2};
    fixture_total=UINT32_MAX-2u;turn();
    assert(gap_observed.gap.parent==11 && gap_observed.gap.generation==1);
    fixture_parts=(ws63_irq_parts){2,UINT32_MAX-6u,7,3};
    fixture_total=3;gap_generation=2;turn();
    ws63_reserve_irq first=gap_observed.gap;
    assert(first.generation==1 && first.reserve_token==first.exit_token+1 &&
           first.reserve_irq_us-first.exit_irq_us==6 && gap_observed.previous_post+1==gap_observed.post);
    assert(first.reserve_parts.completed-first.exit_parts.completed==3 &&
           first.reserve_parts.gle_us-first.exit_parts.gle_us==3 &&
           first.reserve_parts.timer1_us-first.exit_parts.timer1_us==2 &&
           first.reserve_parts.other_us-first.exit_parts.other_us==1);
    irq_invalid=1;turn();
    assert(gap_observed.gap.generation==2 && gap_observed.gap.exit_token==first.reserve_token &&
           !gap_observed.gap.reserve_token && !gap_observed.gap.reserve_irq_us);
    irq_invalid=0;turn();
    assert(!gap_observed.gap.exit_token && gap_observed.gap.reserve_token &&
           !gap_observed.gap.exit_parts.completed && gap_observed.gap.reserve_parts.completed==2);
    feed();notified_turn();
    assert(gap_observed.gap.reserve_token==last_wake.take_token &&
           gap_observed.gap.exit_token==last_wake.notify_token &&
           gap_observed.post==last_wake.take_post &&
           gap_observed.previous_post==last_wake.notify_post &&
           gap_observed.previous_exit_us<last_wake.reserve_us);
    sample_gap=0;
#endif
    for(unsigned mask=0;mask<16;mask++) {
#ifdef WS63_RX_NOTIFY_STAGE
        if(!mask)next_marker=WS63_STAGE_TX_COMPLETION;
#endif
        other=mask;host_feed=1;turn();rx_tid=15;
#ifdef WS63_RX_NOTIFY_STAGE
        assert(last_marker==(mask?0:WS63_STAGE_TX_COMPLETION)); /* includes reuse of the marked slot */
#endif
        ws63_receive_drain_stats s=drain_stats();assert(s.source_mask==mask && s.cleared);
        rx_tid=14;other=0;
        if(mask)notified_turn();
        else {unsigned n=posts;assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
            assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY && posts==n);}
    }
    rx_tid=15;assert(drain_stats().deferred==16 && drain_stats().relay_deferred==24);rx_tid=14;
    offer_prepare=1;turn();
#ifdef WS63_RX_WAKE_TRACE
    assert(last_wake.route==WS63_RX_WAKE_WRITE && (last_wake.state&WS63_RX_ACTIVE) &&
           (last_wake.state&WS63_RX_PREPARE_DUE) && last_wake.notify_token==last_wake.take_token &&
           last_wake.prepare_kicks==1 && last_wake.coalesced==1 && !last_wake.cancelled);
#endif
    rx_tid=15;assert(drain_stats().deferred==16 && drain_stats().relay_deferred==24);rx_tid=14;
    notified_turn(); /* ordinary retirement notification from that Host turn reached the next slot */
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    /* A slot already queued in the vendor FSM has not entered the callback. */
    assert(ws63_native_work_kick()==AUDIO_OK);
    unsigned queued_writes=event_writes;
    ws63_native_work_notify();
#ifdef WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER
    ws63_native_work_notify_submission();
    ws63_native_work_notify_control();
    feed();
    assert(event_writes==queued_writes && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    execute_host();
    rx_tid=15;assert(drain_stats().queued_deferred==4 && !drain_stats().source_mask);rx_tid=14;
#ifdef WS63_RX_WAKE_TRACE
    assert(last_wake.route==WS63_RX_WAKE_QUEUED && last_wake.state==WS63_RX_PENDING &&
           last_wake.notify_token==last_wake.take_token && last_wake.notify_post==last_wake.take_post &&
           last_wake.dirty==(1u|2u|8u) && !last_wake.cancelled);
#endif
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    /* An actually actionable deadline or preparation still wakes immediately. */
    assert(ws63_native_work_kick()==AUDIO_OK);
    ws63_native_work_notify_deadline();
    assert(event_writes==queued_writes+1 && ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY);
    in_irq=1;ws63_native_work_observe_deadline(1,9,100,100,1);in_irq=0;
    ws63_native_work_notify();
    assert(event_writes==queued_writes+2 && ws63_native_work_wait()==AUDIO_OK);
    assert(ws63_native_work_kick_notified()==AUDIO_E_BUSY && prepared==2);
    execute_host();
    /* A vendor cancellation republishes retained reasons once the slot is free. */
    assert(ws63_native_work_kick()==AUDIO_OK);
    queued_writes=event_writes;
    feed();
    assert(event_writes==queued_writes && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
    pending_execute=NULL;rx_tid=15;pending_cancel(pending_instance,0,pending_argument);rx_tid=14;
    assert(event_writes==queued_writes+1);
    notified_turn();
    rx_tid=15;assert(drain_stats().queued_deferred==5 && !drain_stats().source_mask);rx_tid=14;
#ifdef WS63_RX_WAKE_TRACE
    assert(last_wake.route==WS63_RX_WAKE_QUEUED && last_wake.cancelled==1 &&
           last_wake.notify_token!=last_wake.take_token && last_wake.notify_post!=last_wake.take_post);
#endif
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
#else
    assert(event_writes==queued_writes+1);
    execute_host();
    assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_BUSY);
#endif
#ifdef WS63_AUDIO_PCM_HOST_DEADLINE_DEFER
    test_host_deadline_deferral();
#endif
#ifdef WS63_RX_WAKE_TRACE
    /* RX during producer reservation precedes posted++. The same token is
     * borrowed on take. One ordinary BUSY kick is not a preparation. */
    producer_feed=1;turn();
    assert(last_wake.route==WS63_RX_WAKE_WRITE &&
           last_wake.state==(WS63_RX_PENDING|WS63_RX_PRODUCING) &&
           last_wake.notify_token==last_wake.take_token && last_wake.notify_post!=last_wake.take_post &&
           last_wake.coalesced==1 && !last_wake.prepare_kicks && !last_wake.cancelled);
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(newest_entry.token==last_wake.take_token && newest_entry.post==last_wake.take_post &&
           newest_entry.at_us>=last_wake.reserve_us && newest_entry.total_us==fixture_total &&
           newest_entry.parts.gle_us==fixture_parts.gle_us && newest_entry.parts.completed==fixture_parts.completed);
    ws63_entry_irq bad=newest_entry;
    ws63_native_work_rx_entry(&last_wake,&bad); /* outside the borrowed Host callback */
    assert(!bad.token && !bad.at_us);
#endif
    assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_BUSY);
    /* An unheld RX writes the event before the producer owns a slot. */
    feed();notified_turn();
    assert(last_wake.route==WS63_RX_WAKE_WRITE && !last_wake.state &&
           last_wake.notify_token!=last_wake.take_token && !(last_wake.dirty&16u));
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(!newest_entry.token && !newest_entry.at_us);
    producer_feed=invalidate_entry=1;turn();
    assert(!newest_entry.token && !newest_entry.at_us && !newest_entry.total_us);
    invalidate_entry=irq_invalid=0;
    assert(ws63_native_work_wait()==AUDIO_OK && ws63_native_work_kick_notified()==AUDIO_E_BUSY);
#endif
    /* The previous callback has finished polling. A second publication
     * inside the next callback shares the consuming post but not the token
     * at notification. A single per-post receipt would lose the first. */
#ifdef WS63_RX_NOTIFY_STAGE
    next_marker=WS63_STAGE_PERIODIC;
#endif
    tail_feed=1;turn();
#ifdef WS63_RX_NOTIFY_STAGE
    next_marker=WS63_STAGE_PUBLIC;
#endif
    host_feed=1;notified_turn();
#ifdef WS63_RX_NOTIFY_STAGE
    assert(previous_marker==WS63_STAGE_PERIODIC && last_marker==WS63_STAGE_PUBLIC);
#endif
    assert(previous_wake.route==WS63_RX_WAKE_ACTIVE && (previous_wake.state&WS63_RX_ACTIVE) &&
           previous_wake.notify_token!=previous_wake.take_token && !(previous_wake.dirty&16u));
    assert(last_wake.route==WS63_RX_WAKE_ACTIVE && last_wake.state==(WS63_RX_PENDING|WS63_RX_ACTIVE) &&
           last_wake.notify_token==last_wake.take_token && (last_wake.dirty&16u) &&
           last_wake.take_token==previous_wake.take_token && last_wake.take_post==previous_wake.take_post &&
           last_wake.reserve_us==previous_wake.reserve_us);
#ifdef WS63_AUDIO_PCM_HOST_WALL
    assert(previous_entry.token==previous_wake.notify_token && previous_entry.post==previous_wake.notify_post &&
           newest_entry.token==last_wake.take_token && newest_entry.post==last_wake.take_post &&
           previous_entry.at_us<newest_entry.at_us);
#endif
    assert(ws63_native_work_wait()==AUDIO_E_TIMEOUT);
#endif
#ifdef WS63_RX_PRIOR_HISTORY
    assert(prior_checked==1); /* original tail notification is the last old mark */
    for(prior_case=1;prior_case<sizeof(prior_cases)/sizeof(prior_cases[0]);prior_case++) {
        next_marker=WS63_STAGE_PERIODIC;tail_feed=1;turn();
        next_marker=WS63_STAGE_PUBLIC;notified_turn();
        assert(prior_checked==prior_case+1u);
    }
    prior_case=0;next_marker=WS63_STAGE_PERIODIC;tail_feed=1;turn();
    budget=0;notified_turn();budget=AUDIO_RX_SLOTS;notified_turn();
    assert(last_wake.notify_post+2u==last_wake.take_post && ws63_native_work_wait()==AUDIO_E_TIMEOUT);
#endif
    /* Not an empty proof: zero budget, exhausted one-record budget, and a new
     * record queued behind a still-borrowed callback all preserve RX. */
    unsigned writes=event_writes;
    budget=0;host_feed=1;turn();rx_tid=15;
    assert(drain_stats().source_mask==16 && event_writes==writes+1);rx_tid=14;
    budget=1;inject=1;notified_turn();rx_tid=15;assert(drain_stats().source_mask==16);rx_tid=14;
    notified_turn();rx_tid=15;assert(!drain_stats().source_mask);rx_tid=14;
    /* Another binding's queued copy also prevents global acknowledgement. */
    second_present=1;second_env[6]=0x83;second_env[40]=4;second_lm[0]=4;second_lm[2]=0x20;rx_tid=15;
    assert(ws63_native_iob_bind_rx(4,12)==AUDIO_OK);feed();fill();in_irq=1;
    evt_task_gle_iob_process_rx_content_isr(second_env,0,7);in_irq=0;
    assert(custody_check().used==2);rx_tid=14;
    notified_turn();rx_tid=15;assert(drain_stats().source_mask==16);rx_tid=14;
    notified_turn();rx_tid=15;assert(!drain_stats().source_mask);rx_tid=14;
    /* An idle one-record probe takes only the FIFO lock and the nested work
     * acknowledgement. IRQ at its first unlock needs a fresh Host turn. */
    unsigned n=native_callbacks;turn();assert(poll_lock_count==2 && native_callbacks==n);
    feed_on_restore=1;turn();feed_on_restore=0;
    assert(!fixture_after_irq_restore && native_callbacks==n && custody_check().used==1);
    notified_turn();assert(native_callbacks==n+1);
    /* Cancellation does not acknowledge data or synthesize a free record. */
    feed();assert(ws63_native_work_kick_notified()==AUDIO_OK);work_callback cancel=pending_cancel;
    pending_execute=NULL;rx_tid=15;cancel(pending_instance,0,pending_argument);rx_tid=14;
    notified_turn();rx_tid=15;assert(!drain_stats().source_mask);
    /* An empty queue must still escalate parent loss. An allocation failure
     * leaves that cleanup eligible for retry on the next one-record probe. */
    unsigned stops=stop_requests;
    ws63_native_iob_parent_retire(1,0);allocation_failure=1;rx_tid=14;
    turn();assert(poll_lock_count>2 && stop_requests==stops);
    ws63_native_stats native;ws63_native_iob_stats(&native);
    assert(!native.used && native.cascade_alloc_failed==1 && !native.cascade_queued);
    allocation_failure=0;turn();assert(stop_requests==stops+1 && stop_event==0xb004a);
    turn();assert(poll_lock_count==2 && stop_requests==stops+1);
    rx_tid=15;
    ws63_receive_drain_stats s=drain_stats(),unchanged=s;
    in_irq=1;assert(ws63_native_work_receive_drained()==AUDIO_E_CONTEXT);
    assert(ws63_native_work_receive_stats(&s)==AUDIO_E_CONTEXT && !memcmp(&s,&unchanged,sizeof(s)));in_irq=0;
    assert(ws63_native_work_receive_stats(NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_work_receive_drained()==AUDIO_E_CONTEXT); /* no executing lease */
    rx_tid=14;assert(ws63_native_work_stop()==AUDIO_OK);
    assert(ws63_native_work_kick_notified()==AUDIO_E_STATE);
    ws63_native_iob_retire(4);second_present=0;ws63_native_iob_retire(3);present=0;rx_tid=15;
    assert(ws63_native_iob_unbind(4)==AUDIO_OK && ws63_native_iob_unbind(3)==AUDIO_OK);
    assert(!custody_check().used);
    puts("RX wake drain actual FIFO/work C PASS; no PCM, scheduler or RF proof");return 0;
}
