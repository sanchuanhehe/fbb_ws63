/* Real core control/TX/RX/sink with established backend/time fixture. */
#define main legacy_audio_main
#include "test_audio.c"
#undef main
static unsigned reentry_checked;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
static unsigned dispatch_calls;
static uint64_t last_dispatch;
static uint32_t dispatch_generation,dispatch_ticket;
audio_result ws63_audio_source_dispatch(const audio_context *context,uint32_t gen,uint32_t ticket,uint64_t stamp)
{
    assert(context && context->generation==gen && context->polling);
    ++dispatch_calls;last_dispatch=stamp;dispatch_generation=gen;dispatch_ticket=ticket;
    return AUDIO_E_CONTEXT; /* diagnostic refusal cannot change media outcome */
}
#endif
static audio_stream_handle tx_handle(fixture *f)
{ audio_stream_handle tx,rx;assert(audio_get_streams(&f->core,&tx,&rx)==AUDIO_OK);return tx; }
static void sent_reentry(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    fixture *f=u;sent(u,h,ticket,result);
    uint64_t entry=f->core.poll_time;
    assert(audio_backend_poll_tx(&f->core,h.generation)==AUDIO_E_CONTEXT);
    assert(audio_poll(&f->core)==AUDIO_E_CONTEXT && f->core.poll_time==entry);++reentry_checked;
}
static void full_poll_remains_rx_and_sink_owner(void)
{
    fixture f;init(&f,2);start(&f,10000);uint8_t pcm[320]={0};
    audio_rx_info a={.sequence=0,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,rx_handle(&f),pcm,&a)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);
    f.time=f.core.next_playout;a.sequence=1;
    assert(audio_backend_receive(&f.core,rx_handle(&f),pcm,&a)==AUDIO_OK);
    uint32_t ticket;assert(audio_submit(&f.core,tx_handle(&f),pcm,320,f.time,&ticket)==AUDIO_OK);
    f.core.callbacks.sent=sent_reentry;reentry_checked=0;
    assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK && f.transmit_calls==1);
    assert(f.received==1 && !f.consumed && f.core.stats.rx_used==2 && f.core.stats.tx_used==1);
    assert(audio_backend_tx_done(&f.core,f.core.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK && reentry_checked==1 && f.sent==1);
    assert(!f.core.stats.tx_used && f.core.stats.credits==2 && f.received==1 && !f.consumed);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==2 && f.consumed==1);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
static void stop_fault_and_fresh_expiry(void)
{
    uint8_t pcm[320]={0};
    for(unsigned mode=0;mode<3;mode++) {
        fixture f;init(&f,2);start(&f,10000);uint32_t ticket;
        assert(audio_submit(&f.core,tx_handle(&f),pcm,320,f.time,&ticket)==AUDIO_OK);
        if(mode==0)assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
        else if(mode==1)f.time+=100000;
        else f.time=f.core.last_rx_us+1000000;
        for(unsigned n=0;n<3;n++)assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK);
        assert(!f.transmit_calls && !f.core.stats.tx_used && f.core.stats.credits==2 && f.sent==1);
        if(mode==1)assert(f.last_sent_result==AUDIO_E_TIMEOUT);
        if(mode==2)assert(f.core.backend_fault==AUDIO_E_TIMEOUT);
    }
    fixture f;init(&f,2);start(&f,10000);uint32_t first,second;
    assert(audio_submit(&f.core,tx_handle(&f),pcm,320,f.time,&first)==AUDIO_OK);
    assert(audio_submit(&f.core,tx_handle(&f),pcm,320,f.time,&second)==AUDIO_OK);
    f.transmit_result=AUDIO_E_NO_CREDIT;f.sent_delay_us=100001;
    assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK && f.transmit_calls==1 && f.sent==2);
    assert(f.last_sent_result==AUDIO_E_TIMEOUT && !f.core.stats.tx_used && f.core.stats.credits==2);
}
static void context_and_generation(void)
{
    fixture f;init(&f,2);start(&f,10000);uint32_t generation=f.core.generation;
    assert(audio_backend_poll_tx(NULL,generation)==AUDIO_E_ARGUMENT);
    f.irq=1;assert(audio_backend_poll_tx(&f.core,generation)==AUDIO_E_CONTEXT);f.irq=0;
    f.core.polling=1;assert(audio_backend_poll_tx(&f.core,generation)==AUDIO_E_CONTEXT);f.core.polling=0;
    assert(audio_backend_poll_tx(&f.core,generation+1)==AUDIO_E_STALE);
    f.time=f.core.poll_time-1;assert(audio_backend_poll_tx(&f.core,generation)==AUDIO_E_ARGUMENT && !f.core.polling);
}
static void entry_stamp_is_not_return_or_next_poll(void)
{
    fixture f;init(&f,2);start(&f,10000);uint8_t pcm[320]={0};uint32_t ticket;
    assert(audio_submit(&f.core,tx_handle(&f),pcm,320,f.time,&ticket)==AUDIO_OK);
    uint64_t entry=f.time;f.transmit_delay_us=1700;
    assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK);
    assert(f.core.poll_time==entry && f.time==entry+1700);
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
    assert(dispatch_calls && last_dispatch==entry && dispatch_generation==f.core.generation && dispatch_ticket==ticket);
#endif
    assert(audio_backend_tx_done(&f.core,f.core.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    f.core.callbacks.sent=sent_reentry;f.sent_delay_us=1500;entry=f.time;
    assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK && f.core.poll_time==entry && f.time==entry+1500);
    uint64_t before=f.core.poll_time;
    assert(audio_backend_poll_tx(&f.core,f.core.generation+1)==AUDIO_E_STALE && f.core.poll_time==before);
    f.irq=1;assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_E_CONTEXT && f.core.poll_time==before);f.irq=0;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.poll_time==f.time && f.core.poll_time>before);
}
static void tx_only_dispatch_expiry(void)
{
    for(unsigned boundary=0;boundary<3;boundary++) {
        fixture f;init(&f,1);start(&f,10000);uint8_t pcm[320]={0};uint32_t ticket;
        uint64_t deadline=f.time+100;
        assert(audio_submit_before(&f.core,tx_handle(&f),pcm,320,f.time,deadline,&ticket)==AUDIO_OK);
        f.time=deadline-2;f.jump_clock_at=3;f.jump_clock_to=deadline-1+boundary;
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
        unsigned before_calls=dispatch_calls;
#endif
        assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK && f.clock_reads==3);
        f.jump_clock_at=0;
        assert(f.transmit_calls==(boundary?0u:1u));
#ifdef WS63_AUDIO_PCM_CORE_DISPATCH
        assert(dispatch_calls==before_calls+(boundary?0u:1u));
        if(!boundary)assert(last_dispatch==deadline-1 &&
            dispatch_generation==f.core.generation && dispatch_ticket==ticket);
#endif
        if(!boundary) {
            assert(audio_backend_tx_done(&f.core,f.core.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
            assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK);
        } else assert(f.last_sent_result==AUDIO_E_TIMEOUT && f.core.stats.tx_expired==1 && !f.core.stats.tx_dispatch_samples);
        assert(f.sent==1 && f.core.stats.credits==1 && !f.core.stats.tx_used && !f.core.polling);
    }
}
int main(void)
{
    full_poll_remains_rx_and_sink_owner();stop_fault_and_fresh_expiry();context_and_generation();entry_stamp_is_not_return_or_next_poll();
    tx_only_dispatch_expiry();
    puts("TX/control-only task drain model PASS; no RX/sink dispatch, retry, RF or WCET claim");return 0;
}
