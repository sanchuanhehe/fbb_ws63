/* Actual public core and PCM generator. Kernel scheduling, native retirement,
 * radio, ISR timing and peer delivery are fixtures, NOT hardware evidence. */
#define main retained_public_core_tests
#include "test_audio.c"
#undef main
#include "audio_pcm_source.h"

static audio_pcm_source source;
static uint8_t scratch[AUDIO_MAX_SDU];
static uint32_t lease;
static unsigned clocks,close_at,close_core,notify_close,notify_reenter;
static uint64_t generation_delay;
static audio_pcm_source_config config(fixture *f)
{
    audio_stream_handle tx,rx;assert(audio_get_streams(&f->core,&tx,&rx)==AUDIO_OK);
    return (audio_pcm_source_config){.stream=tx,.format=audio_pcm_16k(10000),
        .origin_us=f->time,.end_us=f->time+3000000u,.first_sample=0x2000,.pattern=AUDIO_PCM_RAMP};
}
static uint64_t producer_clock(void *user)
{
    fixture *f=user;
    if(++clocks==2)f->time+=generation_delay;
    if(close_at && clocks==close_at) {
        close_at=0;assert(!f->locked);
        assert(audio_pcm_source_stop(&source,lease)==AUDIO_E_BUSY);
        audio_pcm_source_config p=config(f);uint32_t unchanged=99;
        assert(audio_pcm_source_start(&source,&p,&unchanged)==AUDIO_E_BUSY && unchanged==99);
        if(close_core)assert(audio_request_stop(&f->core,AUDIO_STOP_CANCEL)==AUDIO_OK);
    }
    return f->time;
}
static void producer_notify(void *user)
{
    fixture *f=user;notify_submit(user);
    if(notify_reenter) {
        audio_pcm_source_record out={.ticket=99};
        assert(audio_pcm_source_poll(&source,lease,&out)==AUDIO_E_BUSY && out.ticket==99);
    }
    if(notify_close) {
        notify_close=0;
        assert(audio_pcm_source_stop(&source,lease)==AUDIO_E_BUSY);
        assert(audio_request_stop(&f->core,AUDIO_STOP_CANCEL)==AUDIO_OK);
    }
}
static void setup(fixture *f)
{
    init(f,2);start(f,10000);clocks=close_at=close_core=notify_close=notify_reenter=0;generation_delay=0;
    /* New fixture lifetime, after previous fixture's producer/resources have
     * stopped; production restart must NEVER memset/reinitialize the owner. */
    memset(&source,0,sizeof(source));
    f->core.backend.now_us=producer_clock;f->core.backend.notify_submit=producer_notify;
    assert(audio_pcm_source_init(&source,&f->core,scratch,sizeof(scratch))==AUDIO_OK);
    audio_pcm_source_config p=config(f);assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);
    clocks=0;
}
static audio_pcm_source_record produce(fixture *f,audio_result expected)
{
    audio_pcm_source_record r={0};clocks=0;
    assert(audio_pcm_source_poll(&source,lease,&r)==expected && r.result==expected);
    assert(r.lease==lease && r.generated && r.generated_us>=r.entered_us && r.returned_us<=f->time);
    return r;
}
static void test_copy_and_credit(void)
{
    fixture f;setup(&f);notify_reenter=1;
    audio_pcm_source_record a=produce(&f,AUDIO_OK);assert(!a.index && a.ticket && a.submit_called);
    memset(scratch,0xef,sizeof(scratch));size_t mismatch=0;
    assert(audio_pcm_verify_frame(&f.core.format,AUDIO_PCM_RAMP,0,0x2000,
        f.core.tx[0].data,320,&mismatch)==AUDIO_OK);
    f.time+=10000;audio_pcm_source_record b=produce(&f,AUDIO_OK);assert(b.index==1 && b.ticket!=a.ticket);
    f.time+=10000;audio_pcm_source_record rejected=produce(&f,AUDIO_E_NO_CREDIT);
    assert(rejected.index==2 && !rejected.ticket && rejected.submit_called);
    assert(audio_poll(&f.core)==AUDIO_OK && f.transmit_calls==2 && !f.core.stats.credits);
    assert(audio_backend_tx_done(&f.core,f.core.generation,a.ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.core.stats.credits==1);
    /* Same index is never retried even after credit becomes available. */
    audio_pcm_source_record unchanged={.ticket=99};
    assert(audio_pcm_source_poll(&source,lease,&unchanged)==AUDIO_E_BUSY && unchanged.ticket==99);
    f.time+=30000;audio_pcm_source_record d=produce(&f,AUDIO_OK);
    assert(d.index==5 && d.skipped==2 && d.scheduled_us==source.config.origin_us+50000);
    audio_pcm_source_status status;assert(audio_pcm_source_read(&source,&status)==AUDIO_OK);
    assert(status.attempts==4 && status.generated==4 && status.accepted==3 && status.rejected==1 && status.skipped==2);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    assert(audio_backend_tx_done(&f.core,f.core.generation,b.ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_tx_done(&f.core,f.core.generation,d.ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.stats.tx_used && f.core.stats.credits==2);
}
static unsigned interleaved;
static audio_result producing_during_host(void *user,uint32_t gen,uint32_t ticket,const uint8_t *data,uint16_t n,uint64_t due)
{
    fixture *f=user;assert(f->core.polling && !f->locked);
    if(!interleaved++) {
        uint8_t before[AUDIO_MAX_SDU];memcpy(before,data,n);
        /* Host owns another in-flight public slot. Producer has its own
         * scratch and can copy a new frame without entering a Host poll. */
        f->time+=10000;audio_pcm_source_record r=produce(f,AUDIO_OK);
        assert(r.index==1 && !memcmp(before,data,n) && f->core.stats.tx_used==2);
    }
    return transmit(user,gen,ticket,data,n,due);
}
static void test_host_interleave(void)
{
    fixture f;setup(&f);interleaved=0;f.core.backend.transmit=producing_during_host;
    audio_pcm_source_record first=produce(&f,AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && interleaved==2 && f.transmit_calls==2);
    assert(first.ticket && f.core.stats.tx_used==2 && !f.core.stats.credits);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    for(unsigned i=0;i<AUDIO_TX_SLOTS;i++)if(f.core.tx[i].state==2)
        assert(audio_backend_tx_done(&f.core,f.core.generation,f.core.tx[i].ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==2 && f.core.stats.credits==2);
}
static void test_cancel_restart(void)
{
    fixture f;setup(&f);close_at=2;
    audio_pcm_source_record r=produce(&f,AUDIO_E_CANCELLED);
    assert(!r.submit_called && !f.core.stats.tx_used && f.core.stats.credits==2);
    uint32_t old=lease;assert(audio_pcm_source_stop(&source,old)==AUDIO_OK);
    audio_pcm_source_config p=config(&f);assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK && lease==old+1);
    audio_pcm_source_record unchanged={.ticket=99};
    assert(audio_pcm_source_poll(&source,old,&unchanged)==AUDIO_E_STALE && unchanged.ticket==99);
    assert(audio_pcm_source_stop(&source,old)==AUDIO_E_STALE && source.status.active);
    close_at=3;r=produce(&f,AUDIO_E_CANCELLED); /* cancellation at pre-copy clock read */
    assert(!r.submit_called && !r.ticket && !f.core.stats.tx_used);
    p=config(&f);assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);
    notify_close=1;r=produce(&f,AUDIO_OK);
    /* Copy was already committed before reentrant STOP. It is accounted as
     * accepted, then cancelled by the actual core, never retroactively erased. */
    assert(r.ticket && !source.status.active && !source.status.busy && audio_get_state(&f.core)==AUDIO_STOPPING);
    assert(audio_poll(&f.core)==AUDIO_OK && audio_get_state(&f.core)==AUDIO_READY && f.sent==1 && f.core.stats.credits==2);
    op(&f,AUDIO_START,NULL);p=config(&f);
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);
    close_at=2;close_core=1;r=produce(&f,AUDIO_E_CANCELLED);
    assert(!r.ticket && !r.submit_called && audio_get_state(&f.core)==AUDIO_STOPPING);
    assert(audio_poll(&f.core)==AUDIO_OK && audio_pcm_source_stop(&source,lease)==AUDIO_OK);
}
static void test_boundaries(void)
{
    fixture f;setup(&f);audio_pcm_source_record unchanged={.ticket=99};
    assert(audio_pcm_source_read(&source,&source.status)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_source_poll(&source,lease,(audio_pcm_source_record *)(void *)scratch)==AUDIO_E_ARGUMENT);
    audio_pcm_source_config bad_output=config(&f);
    assert(audio_pcm_source_start(&source,&bad_output,&source.status.lease)==AUDIO_E_ARGUMENT);
    f.irq=1;assert(audio_pcm_source_poll(&source,lease,&unchanged)==AUDIO_E_CONTEXT && unchanged.ticket==99);f.irq=0;
    --f.time;assert(audio_pcm_source_poll(&source,lease,&unchanged)==AUDIO_E_BUSY && unchanged.ticket==99);++f.time;
    generation_delay=100000;audio_pcm_source_record r=produce(&f,AUDIO_E_TIMEOUT);
    assert(!r.ticket && !r.submit_called && !f.core.stats.tx_used && r.generated_us==r.scheduled_us+100000);
    generation_delay=0;assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    audio_pcm_source_config p=config(&f);p.format=audio_pcm_16k(20000);uint32_t sentinel=99;
    assert(audio_pcm_source_start(&source,&p,&sentinel)==AUDIO_E_UNSUPPORTED && sentinel==99);
    p=config(&f);p.first_sample=UINT64_MAX;
    assert(audio_pcm_source_start(&source,&p,&sentinel)==AUDIO_E_RESOURCE && sentinel==99);
    p=config(&f);p.end_us=UINT64_MAX;
    assert(audio_pcm_source_start(&source,&p,&sentinel)==AUDIO_E_ARGUMENT && sentinel==99);
    p=config(&f);p.stream.generation++;
    assert(audio_pcm_source_start(&source,&p,&sentinel)==AUDIO_E_STALE && sentinel==99);
    p=config(&f);assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);
    f.time=p.end_us;assert(audio_pcm_source_poll(&source,lease,&unchanged)==AUDIO_E_STATE && unchanged.ticket==99);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    assert(audio_pcm_source_init(&source,&f.core,f.core.tx[0].data,320)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_source_init(&source,&f.core,scratch,sizeof(scratch))==AUDIO_E_STATE);
    /* Absolute indices cross uint16 SDU wrap without changing public/wire
     * numbering or extending the old nominal expiry. */
    p=config(&f);p.end_us=p.origin_us+UINT64_C(700000000);
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);
    f.time=p.origin_us+UINT64_C(655360000);r=produce(&f,AUDIO_OK);
    assert(r.index==65536 && r.skipped==65536);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    source.status.lease=UINT32_MAX;p=config(&f);
    assert(audio_pcm_source_start(&source,&p,&sentinel)==AUDIO_E_RESOURCE && sentinel==99);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(!f.core.stats.tx_used && !f.core.stats.rx_used && f.core.stats.credits==2);
}
int main(void)
{
    test_copy_and_credit();test_host_interleave();test_cancel_restart();test_boundaries();
    puts("PCM task producer + actual public core interleaving PASS; no native/RF/scheduling claim");return 0;
}
