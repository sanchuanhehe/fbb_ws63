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
int main(int argc,char **argv)
{
    assert(argc==2);
    if(!strcmp(argv[1],"contracts"))return retained_core_models();
    fixture f;counted_init(&f,2);uint32_t gen=f.core.generation;
    if(!strcmp(argv[1],"idle")) {
        assert(audio_backend_poll_tx(&f.core,gen)==AUDIO_OK && taken==released);
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        assert(taken==3u+(AUDIO_TX_SLOTS+3u)/4u);
#else
        assert(taken==3u+AUDIO_TX_SLOTS);
#endif
        reset_counts();assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && taken==released);
#ifdef WS63_AUDIO_PCM_CORE_SCAN
        assert(taken==2u+(AUDIO_RX_SLOTS+3u)/4u);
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
        reset_counts();advance_at=2;
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && !advance_at && f.received==AUDIO_RX_SLOTS-1u &&
            f.core.stats.rx_expire_before==1 && f.core.stats.rx_used==AUDIO_RX_SLOTS-1u && !f.locked);
    } else if(!strcmp(argv[1],"interrupt")) {
        interrupt_at=2;
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && !interrupt_at && !f.received && f.core.stats.rx_used==1 && !f.locked);
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && f.received==1 && f.core.stats.rx_used==1 && !f.locked);
        assert(audio_backend_poll_rx(&f.core,gen)==AUDIO_OK && f.received==1); /* No replay. */
    } else assert(0);
    assert(!f.locked && taken==released);return 0;
}
