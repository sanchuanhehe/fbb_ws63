/* Real secure service/assembler; native lifetime/queue boundaries modeled.
 * Does not prove RF or a real task-response bound. */
#define main legacy_timing_main
#include "test_service_timing.c"
#undef main
#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
#define main due_priority_main
#endif
#include "audio_internal.h"
static ws63_service_channel channel;
static audio_as_owner owner;
static uint8_t pcm[1440];
static audio_rx_status status_seen;
static unsigned callback_count;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
static uint64_t callback_us,callback_delay;
static uint8_t callback_stop;
#endif
static void held(void);
static audio_result read_now(void *,uint64_t *);
static audio_context formal;
static unsigned formal_depth;
static uintptr_t formal_lock(void *u) { (void)u;return formal_depth++; }
static void formal_unlock(void *u,uintptr_t k) { (void)u;assert(formal_depth==k+1);formal_depth=(unsigned)k; }
static int formal_isr(void *u) { (void)u;return osal_in_interrupt(); }
static uint64_t formal_now(void *u) { (void)u;return now; }
static audio_result formal_request(void *u,audio_operation o,uint32_t g,uint32_t t,const audio_pcm_format *f)
{ (void)u;(void)o;(void)g;(void)t;(void)f;assert(0);return AUDIO_E_STATE; }
static audio_result formal_transmit(void *u,uint32_t g,uint32_t t,const uint8_t *p,uint16_t n,uint64_t d)
{ (void)u;(void)g;(void)t;(void)p;(void)n;(void)d;assert(0);return AUDIO_E_STATE; }
static void formal_owner(void)
{
    audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=formal_lock,.unlock=formal_unlock,
        .in_isr=formal_isr,.now_us=formal_now,.request=formal_request,.transmit=formal_transmit};
    audio_callbacks callbacks={0};assert(audio_core_init(&formal,&backend,&callbacks)==AUDIO_OK);
    formal.state=AUDIO_STREAMING;channel.media_context=&formal;
    /* Model a still-borrowed native TX. A local receive fence cannot retire it. */
    formal.tx[0].state=2;formal.tx[0].ticket=71;formal.stats.tx_used=1;formal.stats.credits=1;
}
static void formal_fence(void)
{
    held();formal_owner();now+=1000;
    assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);
    uint8_t streaming=owner.streaming,receiving=channel.receiving;unsigned ordinary=ordinary_polls;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
    assert(channel.local_receive_closed && !channel.rx.initialized && !channel.rx.stats.used && channel.rx.stats.cancelled==1);
    assert(channel.receive_admission.closures==1 && channel.receive_admission.cancelled==1 &&
        channel.receive_admission.generation==1 && channel.receive_admission.state==AUDIO_STOPPING && channel.receive_admission.clock_valid);
    assert(channel.receive_admission.stop_before_us==now && channel.receive_admission.stop_after_us==now &&
        channel.receive_admission.stop_token==formal.token && channel.receive_admission.before_target==1 &&
        channel.receive_admission.samples==1 && !channel.receive_admission.late_ready);
    assert(owner.streaming==streaming && channel.receiving==receiving && ordinary_polls==ordinary && !channel.working);
    assert(formal.state==AUDIO_STOPPING && formal.pending && !formal.dispatched && !formal.completed &&
        formal.tx[0].state==2 && formal.tx[0].ticket==71 && formal.stats.tx_used==1 && formal.stats.credits==1);
    uint64_t due=123;assert(ws63_service_channel_next_delivery(&channel,1,&due)==AUDIO_E_BUSY && due==123);
    now+=10000;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !callback_count && ordinary_polls==ordinary+1);
    assert(channel.receive_admission.closures==1 && channel.rx.timing.late==0 && !channel.rx.timing.dispatches);
    assert(channel.rx_totals.cancelled==1 && channel.rx_totals.epochs==1 && !channel.rx_epoch_active);
    /* A subsequent native callback is released by its normal owner and never
     * admitted to an already-cancelled assembler; no new periodic timeout. */
    uint32_t stopped=channel.rx_stopped;ws63_native_rx native={.generation=channel.generation,.handle=3};
    native_rx(&native,native_user);assert(channel.rx_stopped==stopped+1 && !callback_count);

    held();formal_owner();now+=4000; /* already late at STOP: cancel, never VALID */
    assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && !callback_count && channel.rx.stats.cancelled==1 &&
        channel.local_receive_closed && !channel.rx.timing.late && formal.tx[0].state==2 && formal.pending);
    assert(channel.receive_admission.after_deadline==1 && channel.receive_admission.late_ready==1 &&
        channel.receive_admission.sample[0].kind==2); /* separately retained missed deadline */

    held();assert(audio_periodic_stop(&channel.rx)==AUDIO_OK);
    assert(audio_periodic_init_timed(&channel.rx,(audio_stream_handle){1,2},1440,720,&channel.callbacks,read_now,NULL)==AUDIO_OK);
    assert(audio_periodic_push_timed(&channel.rx,1,2,pcm,720,now+2000,now+4000)==AUDIO_OK);
    assert(audio_periodic_push_timed(&channel.rx,1,3,pcm+720,720,now+2000,now+4000)==AUDIO_OK);
    assert(audio_periodic_push_timed(&channel.rx,1,4,pcm,720,now+2000,now+4000)==AUDIO_OK);
    formal_owner();assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);
    irq=1;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);irq=0;
    tid=14;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);tid=15;
    assert(channel.rx.stats.used==2 && !channel.local_receive_closed);
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
    assert(channel.receive_admission.cancelled==2 && channel.rx_totals.cancelled==2 && !channel.rx.stats.used);
    /* The preceding receive fence was not a completed STOP. Model BOTH the
     * retained secure ISO and public/native retirement before READY/rebind;
     * changing generation around a borrowed TX is not a STOP certificate. */
    channel.receiving=0;channel.tx_open=1;tx_live=tx_paused=1;
    owner.associated=3;channel.native.epoch=channel.native.crypto_epoch=4;
    formal.tx[0].state=0;formal.stats.tx_used=0;formal.stats.credits=2;
    formal.generation=2;formal.state=AUDIO_READY;
    assert(ws63_service_channel_media_context(&channel,2,&channel.callbacks,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_service_channel_media_context(&channel,3,&channel.callbacks,&formal)==AUDIO_E_STALE && channel.local_receive_closed);
    assert(ws63_service_channel_media_context(&channel,2,&channel.callbacks,&formal)==AUDIO_OK &&
        !channel.local_receive_closed && channel.media_context==&formal && channel.stream_generation==2);
    assert(ws63_service_channel_media_context(&channel,2,&channel.callbacks,&formal)==AUDIO_OK);
    audio_callbacks different=channel.callbacks;different.user=&formal;
    assert(ws63_service_channel_media_context(&channel,2,&different,&formal)==AUDIO_E_STALE && channel.callbacks.user==NULL);

    held();formal_owner();formal.generation=2;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_STALE && channel.closing &&
        !channel.local_receive_closed && channel.rx.stats.used==1 && formal.tx[0].state==2);
    held();formal_owner();assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);channel.rx.busy=1;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT && channel.closing &&
        !channel.local_receive_closed && channel.rx.busy && channel.rx.stats.used==1 && formal.tx[0].state==2);
    held();formal_owner();assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);now=0;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && channel.local_receive_closed &&
        !channel.receive_admission.clock_valid && !channel.rx.stats.used && !callback_count);
}
static void cancel_time_boundaries(void)
{
    static const struct { uint64_t lower,upper;uint8_t kind; } cases[]={
        {1000,1000,0},{2000,2000,1},{3999,3999,1},{4000,4000,2},{5000,5000,2},
        {1999,2000,3},{3999,4000,3},{0,0,3}};
    for(unsigned i=0;i<sizeof(cases)/sizeof(cases[0]);i++) {
        held();formal_owner();assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);
        /* Inject a clock uncertainty interval into the already accepted model
         * request. The real core publication brackets are tested separately. */
        formal.last_stop.before_us=cases[i].lower?1000000+cases[i].lower:0;
        formal.last_stop.after_us=cases[i].upper?1000000+cases[i].upper:0;
        now=1010000;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
        assert(channel.receive_admission.sample[0].kind==cases[i].kind && channel.receive_admission.cancelled==1);
        assert(channel.receive_admission.before_target+channel.receive_admission.in_window+
            channel.receive_admission.after_deadline+channel.receive_admission.unknown==1);
        assert(channel.receive_admission.late_ready==(cases[i].kind==2?1u:0u));
        assert(!channel.rx.timing.dispatches && !channel.rx.timing.late && formal.tx[0].state==2);
    }
}
static audio_result read_now(void *user,uint64_t *out)
{ (void)user;*out=now;return AUDIO_OK; }
static void arrived(void *user,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)user;assert(!irq && tid==15 && channel.busy && channel.rx.busy && h.generation==1);
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);
    assert(!info->length || (info->length==sizeof(pcm) && !memcmp(p,pcm,sizeof(pcm))));
    ++callback_count;status_seen=info->status;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    callback_us=now;now+=callback_delay;
    if(callback_stop)assert(audio_request(&formal,AUDIO_STOP,NULL)==AUDIO_OK);
#endif
}
static void held(void)
{
    now=1000000;test_sdu=1440;setup(&channel,&owner,0,20);observed=1;
    channel.native=(ws63_native_channel){.state=WS63_CHANNEL_LINK_READY,.owned=1,.handle=3,.generation=20};
    channel.ready=channel.receiving=channel.media_enabled=1;channel.stream_generation=1;
    channel.callbacks=(audio_callbacks){.receive=arrived,.sent=sent_pcm};
    assert(audio_periodic_init_timed(&channel.rx,(audio_stream_handle){1,2},1440,1440,
        &channel.callbacks,read_now,NULL)==AUDIO_OK);
    assert(audio_periodic_push_timed(&channel.rx,1,1,pcm,sizeof(pcm),now+2000,now+4000)==AUDIO_OK);
    channel.rx_epoch_active=1;
    callback_count=0;ordinary_delay=5000;
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    callback_us=callback_delay=0;callback_stop=0;
#endif
}
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
static void lose_parent(ws63_native_channel *c) { (void)c;parent_alive=0; }
static void lose_security(ws63_native_channel *c) { (void)c;secure_result=AUDIO_E_SECURITY; }
static void channel_checkpoints(void)
{
    /* Target equality is eligible to dispatch, not an RX admission change.
     * The exact hard deadline remains LOST; future targets do not move. */
    static const uint64_t at[]={1999,2000,2001,3999,4000};
    for(unsigned i=0;i<sizeof(at)/sizeof(at[0]);i++) {
        held();now+=at[i];ordinary_delay=0;
        assert(ws63_service_channel_poll(&channel)==AUDIO_OK);
        assert(callback_count==(at[i]<2000?0u:1u));
        if(callback_count)assert(status_seen==(at[i]<4000?AUDIO_RX_VALID:AUDIO_RX_LOST));
        assert(channel.due_priority.checks==0); /* external accounting unchanged */
    }
    /* Target crossed by ordinary RX processing; dispatch before unrelated TX
     * completion collection, even though that modeled collection is slow. */
    held();now+=1999;ordinary_delay=2;completion_delay=5000;
    channel.tx_open=1;tx_live=1;tx_inflight=1;
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && callback_count==1 && status_seen==AUDIO_RX_VALID);
    assert(callback_us==1002001 && now==1007001 && channel.channel_due[0].counts.deferred==1 &&
        channel.channel_due[1].counts.delivered==1 && tx_inflight==1 && !tx_done && !channel.due_priority.checks);
    held();now+=1999;ordinary_delay=2001;
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && status_seen==AUDIO_RX_LOST &&
        channel.channel_due[1].counts.late==1 && callback_us==1004000);
    /* Missing fragments keep their own cause; no synthetic content recovery. */
    held();assert(audio_periodic_stop(&channel.rx)==AUDIO_OK);
    assert(audio_periodic_init_timed(&channel.rx,(audio_stream_handle){1,2},1440,720,
        &channel.callbacks,read_now,NULL)==AUDIO_OK);
    assert(audio_periodic_push_timed(&channel.rx,1,1,pcm,720,now+2000,now+4000)==AUDIO_OK);
    now+=2000;assert(ws63_service_channel_poll(&channel)==AUDIO_OK && status_seen==AUDIO_RX_LOST &&
        channel.channel_due[0].counts.incomplete==1 && !channel.channel_due[0].counts.late);
    /* A slow callback cannot shift the next frame's target/deadline. */
    held();assert(audio_periodic_push_timed(&channel.rx,1,2,pcm,sizeof(pcm),now+3000,now+5000)==AUDIO_OK);
    now+=2000;ordinary_delay=0;callback_delay=4000;
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && callback_count==2 && status_seen==AUDIO_RX_LOST &&
        channel.rx.timing.late==1 && channel.rx.stats.used==0);
    /* Accepted application STOP during the callback closes RX before the full
     * native batch, leaving borrowed TX and its credit with the original owner. */
    held();formal_owner();
    assert(audio_periodic_push_timed(&channel.rx,1,2,pcm,sizeof(pcm),now+10000,now+12000)==AUDIO_OK);
    callback_stop=1;now+=2000;
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && callback_count==1 && status_seen==AUDIO_RX_VALID &&
        channel.local_receive_closed && channel.rx.stats.cancelled==1 && !channel.rx.stats.used &&
        formal.state==AUDIO_STOPPING && formal.tx[0].state==2 && formal.stats.credits==1);
    held();now+=1999;ordinary_delay=2;ordinary_hook=lose_parent;
    assert(ws63_service_channel_poll(&channel)==AUDIO_E_STATE && !callback_count && channel.closing);
    held();now+=1999;ordinary_delay=2;ordinary_hook=lose_security;
    assert(ws63_service_channel_poll(&channel)==AUDIO_E_SECURITY && !callback_count && channel.closing);
    held();channel.channel_due[0].counts.delivered=UINT32_MAX;
    assert(ws63_service_channel_poll(&channel)==AUDIO_E_RESOURCE && !callback_count && !ordinary_polls);
}
#endif
int main(void)
{
    assert(legacy_timing_main()==0); /* keep full normal setup/stop/sync model */
    formal_fence();
    cancel_time_boundaries();
    held();now+=2000;
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && callback_count==1 &&
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
        status_seen==AUDIO_RX_VALID && channel.channel_due[0].counts.delivered==1);
#else
        status_seen==AUDIO_RX_LOST);
#endif
    held();now+=1999;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
    now++;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && callback_count==1 && status_seen==AUDIO_RX_VALID);
    assert(!ordinary_polls && control_polls==1 && now==1002000 && channel.due_priority.delivered==1);
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ordinary_polls==1 && callback_count==1);
    held();now+=4000;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && status_seen==AUDIO_RX_LOST &&
        channel.due_priority.late==1); /* unchanged hard deadline, never revive */
    held();now+=2000;owner.queued=1;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !control_polls && !callback_count);
    owner.queued=0;test_terminal=1;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
    test_terminal=0;secure_result=AUDIO_E_SECURITY;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_SECURITY && channel.closing && !callback_count);
    held();now+=2000;parent_alive=0;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_STATE && !control_polls && !callback_count);
    held();now+=2000;radio_status=(ws63_iob_sync_status){.active=1,.expired=1};
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_TIMEOUT && !callback_count);
    held();now+=2000;
    assert(ws63_service_channel_poll_due(&channel,2)==AUDIO_E_STALE && !control_polls && !callback_count);
    irq=1;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);irq=0;
    tid=14;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);tid=15;
    channel.due_priority.delivered=UINT32_MAX;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_RESOURCE && !callback_count);
#ifdef WS63_AUDIO_PCM_CHANNEL_DUE
    channel_checkpoints();
#endif
    puts("Held RX before unrelated queue work: MODEL ONLY; guards/deadline/normal later drain preserved");return 0;
}

#ifdef WS63_AUDIO_PCM_DUE_GUARD_TRACE
#undef main
#endif
