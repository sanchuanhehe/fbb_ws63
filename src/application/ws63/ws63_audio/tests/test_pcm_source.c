/* Actual public core and PCM generator. Kernel scheduling, native retirement,
 * radio, ISR timing and peer delivery are fixtures, NOT hardware evidence. */
#define main retained_public_core_tests
#include "test_audio.c"
#undef main
#include "audio_pcm_source.h"

static audio_pcm_source source;
static uint8_t scratch[AUDIO_MAX_SDU];
static uint32_t lease;
static unsigned clocks,close_at,close_core,notify_close,notify_reenter,notify_drain,poll_stop,quiet_notices;
static uint64_t generation_delay;
static void quiet_notice(void)
{
    assert(!source.status.busy && !source.context->source_borrows);
    ++quiet_notices; /* fixture event only; it does not run a Host/application */
}
static audio_pcm_source_config config(fixture *f)
{
    audio_stream_handle tx,rx;assert(audio_get_streams(&f->core,&tx,&rx)==AUDIO_OK);
    return (audio_pcm_source_config){.stream=tx,.format=audio_pcm_16k(10000),
        .origin_us=f->time,.end_us=f->time+3000000u,.first_sample=0x2000,.pattern=AUDIO_PCM_RAMP,
        .notify_retired=quiet_notice};
}
static void poll_stop_while_source_borrowed(fixture *f)
{
    assert(source.status.busy && f->core.source_borrows==1);unsigned events=f->events;
    if(poll_stop==2)f->time=f->core.operation_deadline+1;
    assert(audio_poll(&f->core)==AUDIO_OK && f->core.source_borrows==1);
    if(poll_stop==1)assert(audio_get_state(&f->core)==AUDIO_STOPPING && f->core.pending &&
        f->core.completed && f->events==events && !quiet_notices);
    else assert(audio_get_state(&f->core)==AUDIO_FAULTED &&
        audio_backend_rearm(&f->core)==AUDIO_E_BUSY && !quiet_notices);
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
        if(close_core) {
            assert(audio_request_stop(&f->core,AUDIO_STOP_CANCEL)==AUDIO_OK);
            if(poll_stop)poll_stop_while_source_borrowed(f);
        }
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
        if(poll_stop)poll_stop_while_source_borrowed(f);
    }
    if(notify_drain)assert(audio_backend_poll_tx(&f->core,f->core.generation)==AUDIO_OK);
}
static void setup(fixture *f)
{
    init(f,2);start(f,10000);clocks=close_at=close_core=notify_close=notify_reenter=notify_drain=poll_stop=quiet_notices=0;generation_delay=0;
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
static audio_result close_lease_in_admit(void *user)
{
    fixture *f=user;
    assert(!f->locked && source.status.busy && f->core.source_borrows==1);
    audio_pcm_source_window window={.lease=99};
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_E_BUSY && window.lease==99);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_E_BUSY);
    return AUDIO_OK;
}
static void test_source_window_revalidation(void)
{
    fixture f;setup(&f);
    audio_pcm_source_window window;
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_OK && !clocks);
    assert(window.generation==f.core.generation && window.lease==lease && window.origin_us==f.time &&
        window.duration_us==3000000 && window.period_us==10000 && !window.next && !window.generated);
    (void)produce(&f,AUDIO_OK);
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_OK && window.next==1 && window.generated==1);
    f.irq=1;
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_E_CONTEXT && window.next==1);f.irq=0;
    assert(audio_pcm_source_stop(&source,window.lease)==AUDIO_OK);
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_E_STATE && window.next==1);
    audio_pcm_source_config p=config(&f);p.origin_us+=20000;
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK && lease!=window.lease);
    audio_pcm_source_record record={.ticket=99};
    assert(audio_pcm_source_poll_observed(&source,window.lease,p.origin_us,&record)==AUDIO_E_STALE && record.ticket==99);
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_OK &&
        window.lease==lease && window.origin_us==p.origin_us && !window.next && !window.generated);
    assert(audio_request_stop(&f.core,AUDIO_STOP_CANCEL)==AUDIO_OK);
    assert(audio_pcm_source_read_window(&source,&window)==AUDIO_E_STATE && window.lease==lease);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK && f.core.stats.credits==2);
}
static void test_cancel_between_admit_and_copy(void)
{
    fixture f;setup(&f);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    audio_pcm_source_config p=config(&f);
    p.admit=close_lease_in_admit;p.admit_user=&f;
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK);

    uint32_t stopped=lease;
    audio_pcm_source_record r=produce(&f,AUDIO_E_CANCELLED);
    assert(r.submit_called && !r.ticket && audio_get_state(&f.core)==AUDIO_STREAMING);
    assert(!f.core.ticket && !f.submit_wakes && !f.core.stats.submitted &&
        !f.core.stats.tx_used && f.core.stats.credits==2 && !f.core.source_borrows);
    audio_pcm_source_status status;
    assert(audio_pcm_source_read(&source,&status)==AUDIO_OK);
    assert(!status.active && !status.busy && status.rejected==1 && !status.accepted);

    assert(audio_pcm_source_stop(&source,stopped)==AUDIO_OK);
    p=config(&f);
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK && lease==stopped+1);
    r=produce(&f,AUDIO_OK);
    assert(r.ticket && f.submit_wakes==1 && f.core.stats.credits==1);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(f.core.stats.credits==2 && !f.core.stats.tx_used);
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
static audio_tx_source_stamp early_stamp;
static audio_result read_stamp_during_wake(void *user,uint32_t gen,uint32_t ticket,
    const uint8_t *data,uint16_t n,uint64_t due)
{
    fixture *f=user;
    /* Host preempts the producer from notify_submit, before source bookkeeping
     * returns. Use the actual backend's ticket, never latest-ticket guessing. */
    assert(source.status.busy && source.status.accepted+1==f->core.stats.submitted);
    assert(audio_backend_tx_source_stamp(&f->core,gen,ticket,&early_stamp)==AUDIO_OK);
    assert(early_stamp.version==AUDIO_TX_SOURCE_VERSION && early_stamp.owner==source.id &&
        early_stamp.lease==lease && early_stamp.scheduled_us==source.config.origin_us+
            (uint64_t)early_stamp.index*source.config.format.interval_us);
    assert(early_stamp.entered_us>=early_stamp.scheduled_us && early_stamp.submit_us>=early_stamp.entered_us);
    audio_result r=transmit(user,gen,ticket,data,n,due);
    assert(audio_backend_tx_done(&f->core,gen,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    return r;
}
static void test_stamp_before_wake_and_reuse(void)
{
    fixture f;setup(&f);f.core.backend.transmit=read_stamp_during_wake;notify_drain=1;
    audio_pcm_source_record a=produce(&f,AUDIO_OK);
    assert(!early_stamp.index && early_stamp.submit_us==a.submit_us && f.sent==1 && !f.core.stats.tx_used);
    audio_tx_source_stamp out={.owner=99};
    assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,a.ticket,&out)==AUDIO_E_STALE && out.owner==99);
    f.time+=10000;audio_pcm_source_record b=produce(&f,AUDIO_OK);
    assert(b.ticket!=a.ticket && early_stamp.index==1 && f.sent==2 && f.core.stats.credits==2);
    assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,a.ticket,&out)==AUDIO_E_STALE && out.owner==99);
    notify_drain=0;assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    /* Reuse the SAME slot with ordinary public input. No old source tag may
     * survive or be inferred merely because the generation/ticket is valid. */
    uint8_t data[320]={0};uint32_t normal;
    assert(audio_submit(&f.core,source.config.stream,data,320,f.time,&normal)==AUDIO_OK);
    assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,normal,&out)==AUDIO_E_UNSUPPORTED && out.owner==99);
    f.irq=1;assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,normal,&out)==AUDIO_E_CONTEXT);f.irq=0;
    assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,normal,&f.core.tx[0].source)==AUDIO_E_ARGUMENT);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
static void test_distinct_source_ids_and_rearm(void)
{
    fixture f;setup(&f);audio_pcm_source other={0};uint8_t other_scratch[AUDIO_MAX_SDU];
    assert(audio_pcm_source_init(&other,&f.core,other_scratch,sizeof(other_scratch))==AUDIO_OK);
    assert(source.id==1 && other.id==2 && f.core.source_serial==2);
    audio_pcm_source_config p=config(&f);uint32_t other_lease;
    assert(audio_pcm_source_start(&other,&p,&other_lease)==AUDIO_OK && other_lease==lease);
    audio_pcm_source_record a=produce(&f,AUDIO_OK),b={0};
    assert(audio_pcm_source_poll(&other,other_lease,&b)==AUDIO_OK);
    audio_tx_source_stamp x,y;
    assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,a.ticket,&x)==AUDIO_OK);
    assert(audio_backend_tx_source_stamp(&f.core,f.core.generation,b.ticket,&y)==AUDIO_OK);
    assert(x.owner!=y.owner && x.lease==y.lease && x.index==y.index);
    uint32_t old_generation=f.core.generation;
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK && audio_pcm_source_stop(&other,other_lease)==AUDIO_OK);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_rearm(&f.core)==AUDIO_OK && f.core.source_serial==2);
    assert(audio_backend_tx_source_stamp(&f.core,old_generation,a.ticket,&x)==AUDIO_E_STALE);
    audio_pcm_source next={0};assert(audio_pcm_source_init(&next,&f.core,other_scratch,sizeof(other_scratch))==AUDIO_OK && next.id==3);
    f.core.source_serial=UINT32_MAX;audio_pcm_source exhausted={0};
    assert(audio_pcm_source_init(&exhausted,&f.core,other_scratch,sizeof(other_scratch))==AUDIO_E_RESOURCE && !exhausted.context && !exhausted.id);
}
static void test_invalid_stamp_does_not_publish(void)
{
    fixture f;setup(&f);uint8_t data[320]={0};uint64_t deadline=f.time+100000;
    audio_tx_source_stamp good={.version=1,.owner=source.id,.lease=lease,
        .scheduled_us=f.time,.entered_us=f.time,.submit_us=f.time};
    for(unsigned kind=0;kind<10;kind++) {
        audio_tx_source_stamp p=good;
        switch(kind) {
        case 0:p.version=0;break;case 1:p.owner=0;break;case 2:p.owner=f.core.source_serial+1;break;
        case 3:p.lease=0;break;case 4:p.scheduled_us=0;break;case 5:p.scheduled_us=UINT64_MAX;break;
        case 6:p.entered_us=f.time+1;break;case 7:p.submit_us=f.time-1;break;
        case 8:p.submit_us=f.time+1;break;default:p.index=UINT32_MAX;break;
        }
        uint32_t ticket=99;
        assert(audio_submit_source_before(&f.core,source.config.stream,data,320,f.time,deadline,&source,&p,&ticket)==AUDIO_E_ARGUMENT);
        assert(ticket==99 && !f.core.ticket && !f.submit_wakes && !f.core.stats.submitted && !f.core.stats.tx_used && f.core.stats.credits==2);
    }
    uint32_t ticket=99;unsigned before=clocks;
    assert(audio_submit_source_before(&f.core,source.config.stream,data,320,f.time,deadline,&source,&good,&good.owner)==AUDIO_E_ARGUMENT);
    assert(audio_submit_source_before(&f.core,source.config.stream,&good,320,f.time,deadline,&source,&good,&ticket)==AUDIO_E_ARGUMENT);
    assert(audio_submit_source_before(&f.core,source.config.stream,scratch,320,f.time,deadline,&source,&good,&source.status.lease)==AUDIO_E_ARGUMENT);
    assert(clocks==before && ticket==99 && good.owner==source.id && !f.core.stats.submitted);
    assert(audio_submit_source_before(&f.core,source.config.stream,scratch,320,f.time,deadline,&source,&good,&ticket)==AUDIO_E_STALE);
    assert(ticket==99 && !f.core.ticket && !f.submit_wakes && !f.core.stats.tx_used && f.core.stats.credits==2);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
}
static void test_terminal_completion_waits_for_claimed_source(void)
{
    for(unsigned after_copy=0;after_copy<2;after_copy++) {
        fixture f;setup(&f);poll_stop=1;
        if(after_copy)notify_close=1;
        else {close_at=2;close_core=1;}
        audio_pcm_source_record r=produce(&f,after_copy?AUDIO_OK:AUDIO_E_CANCELLED);
        assert(!!r.ticket==!!after_copy && !source.status.busy && !f.core.source_borrows);
        assert(quiet_notices==1 && audio_get_state(&f.core)==AUDIO_STOPPING);
        assert(audio_poll(&f.core)==AUDIO_OK && audio_get_state(&f.core)==AUDIO_READY);
        assert(f.core.stats.credits==2 && !f.core.stats.tx_used && f.sent==after_copy);
        op(&f,AUDIO_START,NULL);audio_pcm_source_config p=config(&f);uint32_t previous=lease;
        assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK && lease==previous+1);
        assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    }
    fixture f;setup(&f);poll_stop=2;close_at=2;close_core=1;
    (void)produce(&f,AUDIO_E_TIMEOUT);
    assert(!source.status.busy && !f.core.source_borrows && !quiet_notices);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK && audio_backend_rearm(&f.core)==AUDIO_OK);
    setup(&f);f.core.source_borrows=UINT32_MAX;audio_pcm_source_record unchanged={.ticket=99};
    assert(audio_pcm_source_poll(&source,lease,&unchanged)==AUDIO_E_RESOURCE && unchanged.ticket==99 && !source.status.busy);
    f.core.source_borrows=0;assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
}
static void test_preparation_consumption_and_expiry(void)
{
    fixture f;setup(&f);
    uint64_t start_us=f.time;
    assert(audio_pcm_source_prepare(&source,lease,f.time-1)==AUDIO_E_BUSY);
    f.irq=1;assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_E_CONTEXT);f.irq=0;
    assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_OK);
    assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_E_BUSY);
    assert(!source.status.attempts && !f.core.stats.tx_used && f.core.stats.credits==2 && !f.submit_wakes);
    f.time+=400;
    audio_pcm_source_record reused=produce(&f,AUDIO_OK);
    assert(reused.prepared && reused.entered_us==start_us && reused.generated_us==start_us &&
        reused.submit_us==start_us+400 && reused.index==0);
    size_t mismatch=0;
    assert(audio_pcm_verify_frame(&f.core.format,AUDIO_PCM_RAMP,0,0x2000,
        f.core.tx[0].data,320,&mismatch)==AUDIO_OK);
    f.time=start_us+10000;assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_OK);
    f.time=start_us+20000;
    audio_pcm_source_record next=produce(&f,AUDIO_OK);
    assert(!next.prepared && next.index==2 && next.skipped==1);
    assert(audio_pcm_verify_frame(&f.core.format,AUDIO_PCM_RAMP,0,0x2000+320,
        f.core.tx[1].data,320,&mismatch)==AUDIO_OK);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(!f.core.stats.tx_used && f.core.stats.credits==2);
}
static void test_prepared_slot_edges(void)
{
    fixture f;setup(&f);
    uint64_t start=source.config.origin_us;
    const uint32_t period=source.config.format.interval_us;
    /* Enter the expected slot, finish at its exclusive end. Never publish
     * the prepared data against the next ordinal. */
    f.time=start+period;
    assert(audio_pcm_source_prepare(&source,lease,start)==AUDIO_E_TIMEOUT);
    assert(!source.prepared_done && !source.status.next && !f.core.source_borrows);
    assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_OK);
    audio_pcm_source_record first=produce(&f,AUDIO_OK);
    assert(first.index==1 && first.skipped==1 && first.prepared && source.status.next==2);
    f.time=start+2u*period-1u;
    assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_E_BUSY);
    assert(!source.prepared_done && !source.status.busy && !f.core.source_borrows);
    f.time=start+3u*period-1u;
    assert(audio_pcm_source_prepare(&source,lease,start+2u*period)==AUDIO_OK);
    audio_pcm_source_record next=produce(&f,AUDIO_OK);
    assert(next.prepared && next.index==2 && !next.skipped && next.generated_us==f.time);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(!f.core.stats.tx_used && f.core.stats.credits==2);
}
static void test_stop_during_preparation(void)
{
    fixture f;setup(&f);
    close_at=1;close_core=1;poll_stop=1;
    assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_E_CANCELLED);
    assert(!source.prepared_done && !source.status.busy && !f.core.source_borrows && quiet_notices==1);
    assert(audio_poll(&f.core)==AUDIO_OK && audio_get_state(&f.core)==AUDIO_READY && f.core.stats.credits==2);
    op(&f,AUDIO_START,NULL);audio_pcm_source_config p=config(&f);uint32_t old=lease;
    assert(audio_pcm_source_start(&source,&p,&lease)==AUDIO_OK && lease==old+1);
    assert(audio_pcm_source_prepare(&source,old,f.time)==AUDIO_E_STALE);
    assert(audio_pcm_source_prepare(&source,lease,f.time)==AUDIO_OK);
    assert(audio_pcm_source_stop(&source,lease)==AUDIO_OK && !source.prepared_done);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
int main(void)
{
    test_copy_and_credit();test_host_interleave();test_cancel_restart();test_cancel_between_admit_and_copy();test_boundaries();
    test_source_window_revalidation();test_stamp_before_wake_and_reuse();
    test_distinct_source_ids_and_rearm();test_invalid_stamp_does_not_publish();
    test_terminal_completion_waits_for_claimed_source();
    test_preparation_consumption_and_expiry();test_prepared_slot_edges();test_stop_during_preparation();
    puts("PCM task producer + actual public core interleaving PASS; no native/RF/scheduling claim");return 0;
}
