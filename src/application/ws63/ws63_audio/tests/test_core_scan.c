/* Actual core contracts and interrupt-boundary models, never a timing bound. */
#define main retained_core_models
#include "test_audio.c"
#undef main

static unsigned taken,released,interrupt_at,advance_at;
static uintptr_t expected_key;
static uint8_t scan_pcm[320];
static uintptr_t counted_take(void *u)
{ ++taken;(void)take(u);expected_key=(uintptr_t)taken*17u+3u;return expected_key; }
static void counted_give(void *u,uintptr_t key)
{
    fixture *f=u;assert(key==expected_key);give(u,key);++released;
    if(advance_at && released==advance_at) {advance_at=0;f->time+=100001u;}
    if(interrupt_at && released==interrupt_at) {
        interrupt_at=0;f->irq=1;
        audio_rx_info info={.sequence=0,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
        assert(audio_backend_receive(&f->core,(audio_stream_handle){f->core.generation,2},scan_pcm,&info)==AUDIO_OK);
        f->irq=0;
    }
}
static void reset_counts(void) { taken=released=interrupt_at=advance_at=0; }
static void counted_init(fixture *f,unsigned credits)
{
    init(f,credits);start(f,10000);
    f->core.backend.lock=counted_take;f->core.backend.unlock=counted_give;
    reset_counts();
}
static uint32_t batch[AUDIO_TX_SLOTS],batch_size;
static audio_result ordered_transmit(void *u,uint32_t gen,uint32_t ticket,
    const uint8_t *data,uint16_t length,uint64_t due)
{
    assert(batch_size<AUDIO_TX_SLOTS && data[0]==(uint8_t)ticket);
    batch[batch_size++]=ticket;
    return transmit(u,gen,ticket,data,length,due);
}
static uint32_t enqueue(fixture *f)
{
    uint32_t ticket;
    scan_pcm[0]=(uint8_t)(f->core.ticket+1u);
    assert(audio_submit(&f->core,(audio_stream_handle){f->core.generation,1},scan_pcm,320,f->time,&ticket)==AUDIO_OK);
    return ticket;
}
static void reentrant_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{
    fixture *f=u;
    sent(u,h,ticket,r);
    if(f->sent==1){assert(enqueue(f)==2);assert(enqueue(f)==3);}
}
static void test_fifo(fixture *f,unsigned slots,int reentrant)
{
    counted_init(f,slots);
    uint32_t gen=f->core.generation;
    f->core.backend.transmit=ordered_transmit;
    if(reentrant)f->core.callbacks.sent=reentrant_sent;
    else f->core.ticket=UINT32_MAX-slots-1u;
    uint32_t first=enqueue(f);
    assert(audio_backend_poll_tx(&f->core,gen)==AUDIO_OK && batch_size==1 && batch[0]==first);
    batch_size=0;
    f->time+=10000;
    if(!reentrant)for(unsigned i=1;i<slots;i++)assert(enqueue(f)==first+i);
    assert(audio_backend_tx_done(&f->core,gen,first,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    if(reentrant) {
        assert(audio_backend_poll_tx(&f->core,gen)==AUDIO_OK && batch_size==0);
    } else {
        assert(audio_backend_poll_tx_completions(&f->core,gen)==AUDIO_OK && batch_size==0);
        f->time+=10000;
        assert(enqueue(f)==UINT32_MAX);
        if(slots==2){f->time+=89999;f->transmit_delay_us=1;}
    }
    assert(f->sent==1 && f->core.stats.tx_used==slots && !f->core.stats.credits);
    assert(audio_poll(&f->core)==AUDIO_OK && batch_size==slots && !f->core.stats.tx_expired);
    for(unsigned i=0;i<slots;i++)assert(batch[i]==first+i+1u);
    for(unsigned i=slots;i>0;i--)
        assert(audio_backend_tx_done(&f->core,gen,batch[i-1],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_backend_poll_tx(&f->core,gen)==AUDIO_OK && f->sent==slots+1u);
    assert(!f->core.stats.tx_used && f->core.stats.credits==slots && taken==released);
}
int main(int argc,char **argv)
{
    assert(argc==2);
    if(!strcmp(argv[1],"contracts"))return retained_core_models();
    fixture f;counted_init(&f,2);uint32_t gen=f.core.generation;
    if(!strcmp(argv[1],"fifo"))test_fifo(&f,2,0);
    else if(!strcmp(argv[1],"fifo_full"))test_fifo(&f,AUDIO_TX_SLOTS,0);
    else if(!strcmp(argv[1],"fifo_submit"))test_fifo(&f,2,1);
    else if(!strcmp(argv[1],"fifo_stop")) {
        uint32_t first=enqueue(&f);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.last_ticket==first);
        (void)enqueue(&f);
        op(&f,AUDIO_STOP,NULL); /* backend confirms both ownerships quiescent */
        assert(f.sent==2 && f.transmit_calls==1 && f.core.stats.tx_cancelled==2);
        assert(!f.core.tx_head && !f.core.tx_tail && !f.core.stats.tx_used && f.core.stats.credits==2);
        op(&f,AUDIO_START,NULL);
        uint32_t fresh=enqueue(&f);
        assert(audio_backend_tx_done(&f.core,gen,first,AUDIO_OK)==AUDIO_E_STALE);
        assert(audio_poll(&f.core)==AUDIO_OK && f.transmit_calls==2 && f.last_ticket==fresh);
        assert(audio_backend_tx_done(&f.core,f.core.generation,fresh,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.sent==3 && f.core.stats.credits==2);
    } else if(!strcmp(argv[1],"fifo_invalid")) {
        uint32_t a=enqueue(&f),b=enqueue(&f);
        assert(audio_poll(&f.core)==AUDIO_OK && f.transmit_calls==2);
        assert(audio_backend_tx_done(&f.core,gen,a,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_backend_poll_tx_completions(&f.core,gen)==AUDIO_OK && f.sent==1);
        (void)enqueue(&f); /* slot 0 precedes the still borrowed slot 1 */
        assert(audio_backend_tx_done(&f.core,gen,b,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        f.core.tx_head=0;
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.transmit_calls==2 && f.sent==2);
        assert(audio_backend_failure(&f.core)==AUDIO_E_DATA && f.core.stats.tx_used==1 && f.core.stats.credits==1);
        assert(f.core.first_core_fault.origin==AUDIO_FAULT_TX_ORDER);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.sent==2);
        counted_init(&f,2);gen=f.core.generation;
        (void)enqueue(&f);
        f.core.tx_tail=UINT8_MAX;
        uint32_t ticket=42;
        assert(audio_submit(&f.core,(audio_stream_handle){gen,1},scan_pcm,320,f.time,&ticket)==AUDIO_E_DATA);
        assert(ticket==42 && f.core.stats.tx_used==1 && f.core.stats.credits==1);
        for (int change=0;change<4;++change) {
            counted_init(&f,2);
            (void)enqueue(&f);
            if(change==0)f.core.tx[0].next_queued=UINT8_MAX;
            if(change==1)f.core.tx[0].next_queued=1;
            if(change==2)f.core.tx[0].next_queued=2;
            if(change==3)f.core.tx_head=UINT8_MAX;
            ticket=42;
            assert(audio_submit(&f.core,(audio_stream_handle){f.core.generation,1},scan_pcm,320,
                                f.time,&ticket)==AUDIO_E_DATA && ticket==42);
            assert(audio_backend_poll_tx(&f.core,f.core.generation)==AUDIO_OK);
            assert(!f.sent && !f.transmit_calls && f.core.stats.tx_used==1 && f.core.stats.credits==1);
            audio_core_fault_observation fault;
            assert(audio_backend_fault_snapshot(&f.core,&fault)==AUDIO_OK &&
                   fault.origin==AUDIO_FAULT_TX_ORDER && fault.polling && fault.result==AUDIO_E_DATA &&
                   !fault.clock_valid && !fault.observed_us && !fault.deadline_expired);
        }
    } else if(!strcmp(argv[1],"idle")) {
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && taken==released);
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        assert(taken==3u+(AUDIO_TX_SLOTS+3u)/4u);
#elif defined(WS63_AUDIO_PCM_TX_RESERVE)
        assert(taken==3u+2u);
        /* A charged slot 1 may still own the only completion after slot 0
         * was freed. Never use tx_used or remaining credits as the limit. */
        uint32_t a=enqueue(&f),b=enqueue(&f);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.transmit_calls==2);
        assert(audio_backend_tx_done(&f.core,gen,a,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_backend_poll_tx_completions(&f.core,gen)==AUDIO_OK && f.sent==1 &&
               !f.core.tx[0].state && f.core.tx[1].state==2 && f.core.stats.credits==1);
        assert(audio_backend_tx_done(&f.core,gen,b,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.sent==2 &&
               !f.core.stats.tx_used && f.core.stats.credits==2 && taken==released);
        for(unsigned capacity=1;capacity<=AUDIO_TX_SLOTS;capacity++) {
            counted_init(&f,capacity);gen=f.core.generation;
            assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && taken==released && taken==3u+capacity);
        }
#else
        assert(taken==3u+AUDIO_TX_SLOTS);
#endif
        reset_counts();assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && taken==released);
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        assert(taken==2u+(AUDIO_RX_SLOTS+3u)/4u);
#elif defined(AUDIO_RX_PENDING_MASK)
        assert(taken==3u);
#else
        assert(taken==2u+AUDIO_RX_SLOTS);
#endif
    } else if(!strcmp(argv[1],"borrow")) {
        uint32_t tickets[2];
        for(unsigned i=0;i<2;i++)assert(audio_submit(&f.core,(audio_stream_handle){gen,1},scan_pcm,320,f.time,&tickets[i])==AUDIO_OK);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.transmit_calls==2 && !f.core.stats.credits);
        assert(receive_frame(&f,0,scan_pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && f.received==1 && !f.consumed && !f.sent);
        const uint8_t *borrow=f.borrowed;
        reset_counts();assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && taken==released &&
            f.core.stats.tx_used==2 && !f.core.stats.credits && f.borrowed==borrow && f.received==1);
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        assert(taken==2u+(AUDIO_RX_SLOTS+3u)/4u); /* Delivered RX is not pending work. */
#endif
        for(unsigned i=0;i<2;i++)assert(audio_backend_tx_done(&f.core,gen,tickets[i],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.sent==2 && f.core.stats.credits==2 && !f.core.stats.tx_used);
    } else if(!strcmp(argv[1],"fill")) {
        counted_init(&f,AUDIO_TX_SLOTS);gen=f.core.generation;uint32_t tickets[AUDIO_TX_SLOTS];
        for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)assert(audio_submit(&f.core,(audio_stream_handle){gen,1},scan_pcm,320,f.time,&tickets[i])==AUDIO_OK);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.transmit_calls==AUDIO_TX_SLOTS && !f.core.stats.credits);
        for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)assert(audio_backend_tx_done(&f.core,gen,tickets[i],AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && f.sent==AUDIO_TX_SLOTS && f.core.stats.credits==AUDIO_TX_SLOTS);
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)assert(receive_frame(&f,(uint16_t)i,scan_pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && f.received==AUDIO_RX_SLOTS && f.core.stats.rx_used==AUDIO_RX_SLOTS);
        assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK &&
            !f.core.stats.rx_used && f.core.stats.rx_cancel_after==AUDIO_RX_SLOTS && !f.locked);
    } else if(!strcmp(argv[1],"expiry")) {
        for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
            assert(receive_frame(&f,(uint16_t)i,scan_pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
            if(i+1u<AUDIO_RX_SLOTS)assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK);
        }
        reset_counts();
#ifdef AUDIO_RX_PENDING_MASK
        /* The first unlock leaves the poll gate. The next unlock already
         * lends slot 11, since slots 0..10 no longer take their own locks.
         * Interrupt before that slot's fresh clock, never after the loan. */
        advance_at=1;
#else
        advance_at=2;
#endif
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && !advance_at && f.received==AUDIO_RX_SLOTS-1u &&
            f.core.stats.rx_expire_before==1 && f.core.stats.rx_used==AUDIO_RX_SLOTS-1u && !f.locked);
#ifdef AUDIO_RX_PENDING_MASK
        assert(!f.core.rx_pending);
        /* The former second-unlock interrupt now happens after the fresh
         * clock and borrow. A valid loan is delivered once, not revoked. */
        assert(receive_frame(&f,AUDIO_RX_SLOTS-1u,scan_pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(f.core.rx_pending==(1u<<(AUDIO_RX_SLOTS-1u)));
        reset_counts();advance_at=2;
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && !advance_at &&
               f.received==AUDIO_RX_SLOTS && !f.core.rx_pending &&
               f.core.stats.rx_expire_before==1 && !f.locked);
#endif
    } else if(!strcmp(argv[1],"interrupt")) {
        interrupt_at=2;
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && !interrupt_at && !f.received && f.core.stats.rx_used==1 && !f.locked);
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && f.received==1 && f.core.stats.rx_used==1 && !f.locked);
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && f.received==1); /* No replay. */
    } else assert(0);
    assert(!f.locked && taken==released);return 0;
}
