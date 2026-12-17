#include "audio_internal.h"
#include "ws63_audio_media.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    audio_context core;
    uint64_t time,rx_delay_us,sent_delay_us,request_delay_us,transmit_delay_us;
    unsigned transmit_calls,request_calls;
    unsigned jump_clock_at,clock_reads;
    uint64_t jump_clock_to;
    audio_event last_control;
    audio_rx_delivery last_delivery;
    unsigned locked, irq, events, received, consumed, zeros, sent,submit_wakes;
    unsigned stop_in_rx, stop_in_sink, hold_control, fault_in_rx, fault_in_sent;
    audio_result control_result,last_sent_result,transmit_result;
    uint8_t copied[AUDIO_MAX_SDU];
    uint32_t last_ticket, last_generation;
    const uint8_t *borrowed;
    audio_sync_state sync_log[16];unsigned sync_events,stop_in_sync;
} fixture;
static uintptr_t take(void *u) { fixture *f=u; assert(!f->locked); f->locked=1; return 0; }
static void give(void *u,uintptr_t k) { fixture *f=u; (void)k; assert(f->locked); f->locked=0; }
static int irq(void *u) { return !!((fixture *)u)->irq; }
static const uint64_t *stop_clock_script;
static unsigned stop_clock_index;
static uint64_t clock_now(void *u)
{
    fixture *f=u;
    if(stop_clock_script && stop_clock_index<3)return stop_clock_script[stop_clock_index++];
    if(f->jump_clock_at && ++f->clock_reads==f->jump_clock_at)f->time=f->jump_clock_to;
    return f->time;
}
static audio_result request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *format)
{
    fixture *f=u; (void)op; (void)format; assert(!f->locked && !f->irq);
    ++f->request_calls;f->time+=f->request_delay_us;f->request_delay_us=0;
    if (!f->hold_control) { assert(audio_backend_complete(&f->core,gen,token,f->control_result)==AUDIO_OK); }
    return AUDIO_OK;
}
static audio_result transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *data,uint16_t n,uint64_t due)
{
    fixture *f=u; assert(!f->locked && !f->irq && due>f->time);
    ++f->transmit_calls;memcpy(f->copied,data,n); f->borrowed=data; f->last_ticket=ticket; f->last_generation=gen;
    f->time+=f->transmit_delay_us;f->transmit_delay_us=0;
    return f->transmit_result;
}
static void notify_submit(void *u)
{
    fixture *f=u;assert(!f->locked && !f->irq);++f->submit_wakes;
    assert(f->core.stats.submitted==f->submit_wakes); /* already published */
}
static void event(void *u,const audio_event *e)
{
    fixture *f=u; assert(!f->locked && !f->irq); assert(e); f->events++;
    if(e->type!=AUDIO_EVENT_SYNC)f->last_control=*e;
    assert(audio_backend_rearm(&f->core)==AUDIO_E_CONTEXT);
    assert(audio_backend_radio(&f->core,e->generation,1)==AUDIO_E_CONTEXT);
    if(e->type==AUDIO_EVENT_SYNC) {
        assert(f->sync_events<16);f->sync_log[f->sync_events++]=e->sync;
        if(f->stop_in_sync && e->sync==AUDIO_SYNC_LOST) {
            f->stop_in_sync=0;assert(audio_request(&f->core,AUDIO_STOP,NULL)==AUDIO_OK);
        }
    }
    if(e->type==AUDIO_EVENT_COMPLETE && (e->operation==AUDIO_STOP || e->operation==AUDIO_RELEASE))
        assert(!f->core.stats.tx_used); /* old sent callbacks precede completion */
}
static void received(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    fixture *f=u; assert(!f->locked && !f->irq); assert(h.id==2 && p && i->status==AUDIO_RX_VALID);
    assert(audio_backend_rearm(&f->core)==AUDIO_E_CONTEXT);
    assert(audio_backend_radio(&f->core,h.generation,1)==AUDIO_E_CONTEXT);
    f->received++;f->last_delivery=i->delivery; memcpy(f->copied,p,i->length);
    f->time+=f->rx_delay_us;f->rx_delay_us=0;
    assert(audio_poll(&f->core)==AUDIO_E_CONTEXT);
    if (f->stop_in_rx) { f->stop_in_rx=0; assert(audio_request(&f->core,AUDIO_STOP,NULL)==AUDIO_OK); }
    if(f->fault_in_rx) {
        f->fault_in_rx=0;assert(audio_backend_fault(&f->core,AUDIO_E_DATA)==AUDIO_OK);
        assert(!memcmp(f->copied,p,i->length)); /* Current borrow remains valid. */
    }
}
static void consumed(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    fixture *f=u; (void)seq; assert(!f->locked && !f->irq && due<=f->time);
    assert(audio_backend_rearm(&f->core)==AUDIO_E_CONTEXT);
    if (missing) { for (unsigned j=0;j<n;++j) { assert(!p[j]); } f->zeros++; }
    else { f->consumed++; }
    if (f->stop_in_sink) { f->stop_in_sink=0; assert(audio_request(&f->core,AUDIO_STOP,NULL)==AUDIO_OK); }
}
static void sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{
    fixture *f=u;assert(!f->locked && !f->irq && h.id==1 && ticket);f->sent++;f->last_sent_result=r;
    assert(audio_backend_rearm(&f->core)==AUDIO_E_CONTEXT);
    f->time+=f->sent_delay_us;f->sent_delay_us=0;
    if(f->fault_in_sent) { f->fault_in_sent=0;assert(audio_backend_fault(&f->core,AUDIO_E_DATA)==AUDIO_OK); }
}
static void init(fixture *f,unsigned credits)
{
    memset(f,0,sizeof(*f)); f->time=1000000;
    audio_backend b={f,AUDIO_BACKEND_REQUIRED,(uint16_t)credits,take,give,irq,clock_now,request,transmit,notify_submit};
    audio_callbacks cb={event,received,sent,consumed,f};
    assert(audio_core_init(&f->core,&b,&cb)==AUDIO_OK);
}
static void op(fixture *f,audio_operation action,const audio_pcm_format *format)
{
    /* Existing ownership/clock fixtures retain explicit immediate retirement.
     * Normal default STOP/drain is exercised independently in test_stop_tail. */
    assert((action==AUDIO_STOP?audio_request_stop(&f->core,AUDIO_STOP_CANCEL):
        audio_request(&f->core,action,format))==AUDIO_OK);
    assert(audio_poll(&f->core)==AUDIO_OK);
}
static void start(fixture *f,uint32_t interval)
{
    audio_pcm_format fmt=audio_pcm_16k(interval);
    op(f,AUDIO_DISCOVER,NULL); op(f,AUDIO_CONFIGURE,&fmt); op(f,AUDIO_ENABLE,NULL); op(f,AUDIO_START,NULL);
    assert(audio_get_state(&f->core)==AUDIO_STREAMING);
}
static audio_stream_handle rx_handle(fixture *f)
{ audio_stream_handle tx,rx; assert(audio_get_streams(&f->core,&tx,&rx)==AUDIO_OK); return rx; }
static audio_result receive_frame(fixture *f,uint16_t seq,const uint8_t *p,audio_time_quality q)
{
    audio_rx_info info={.sequence=seq,.length=f->core.format.sdu_bytes,.status=AUDIO_RX_VALID,
        .time_quality=q,.reference_us=f->time,.time_error_us=50};
    return audio_backend_receive(&f->core,rx_handle(f),p,&info);
}
static void test_format(void)
{
    uint8_t b[80],c[80]; size_t n=0,m=0;
    audio_pcm_format f=audio_pcm_16k(10000), decoded={0};
    assert(audio_pcm_encode_config(&f,b,sizeof(b),&n)==AUDIO_OK && n==30);
    /* Independent standard vector, not a round-trip-only assertion. */
    const uint8_t expected[]={1,1,2,2,1,1,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0x40,1,7,1,0};
    assert(!memcmp(b,expected,n));
    assert(audio_pcm_decode_config(b,n,&decoded)==AUDIO_OK && decoded.sdu_bytes==320);
    for (size_t i=0;i<n;i++) { assert(audio_pcm_decode_config(b,i,&decoded)!=AUDIO_OK); }
    memcpy(c,b,n); c[7]=255; assert(audio_pcm_decode_config(c,n,&decoded)==AUDIO_E_DATA);
    memcpy(c,b,n); c[2]=7; assert(audio_pcm_decode_config(c,n,&decoded)==AUDIO_E_UNSUPPORTED);
    memcpy(c,b,n); memcpy(c+n,b,3); assert(audio_pcm_decode_config(c,n+3,&decoded)==AUDIO_E_DATA);
    assert(audio_pcm_encode_capability(c,sizeof(c),&m)==AUDIO_OK && m==20);
    assert(audio_pcm_check_peer(c,m,&f)==AUDIO_OK);
    c[18]=0xff; c[19]=0; assert(audio_pcm_check_peer(c,m,&f)==AUDIO_E_UNSUPPORTED);
    f=audio_pcm_16k(20000); assert(audio_pcm_encode_config(&f,b,sizeof(b),&n)==AUDIO_OK);
    assert(audio_pcm_decode_config(b,n,&decoded)==AUDIO_OK && decoded.interval_us==20000);
    for (unsigned pattern=0;pattern<4;pattern++) {
        assert(audio_pcm_generate((audio_pcm_pattern)pattern,123,0,b,64)==AUDIO_OK);
        assert(audio_pcm_generate((audio_pcm_pattern)pattern,123,16,c,32)==AUDIO_OK);
        assert(!memcmp(b+32,c,32));
    }
}
static void test_lifecycle(void)
{
    fixture f; init(&f,2); assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_E_STATE);
    start(&f,10000); unsigned ev=f.events;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_get_state(&f.core)==AUDIO_STOPPING && f.events==ev);
    assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_E_BUSY);
    assert(audio_poll(&f.core)==AUDIO_OK && audio_get_state(&f.core)==AUDIO_READY);
    audio_pcm_format fmt=audio_pcm_16k(20000); f.control_result=AUDIO_E_UNSUPPORTED;
    uint32_t previous_generation=f.core.generation;
    op(&f,AUDIO_CONFIGURE,&fmt); assert(f.core.format.sdu_bytes==320 && f.core.state==AUDIO_READY);
    assert(f.core.generation==previous_generation);
    f.control_result=AUDIO_OK; op(&f,AUDIO_CONFIGURE,&fmt);
    assert(f.core.generation==previous_generation+1 && !f.core.stats.tx_used && !f.core.stats.rx_used);
    op(&f,AUDIO_ENABLE,NULL); op(&f,AUDIO_START,NULL);
    uint8_t stale_pcm[640]={0};uint32_t ignored;
    assert(audio_submit(&f.core,(audio_stream_handle){previous_generation,1},stale_pcm,640,f.time,&ignored)==AUDIO_E_STALE);
    assert(f.core.format.sdu_bytes==640);
    for (unsigned i=0;i<1000;i++) {
        op(&f,AUDIO_STOP,NULL); assert(!f.core.stats.tx_used && !f.core.stats.rx_used);
        op(&f,AUDIO_START,NULL);
    }
    op(&f,AUDIO_STOP,NULL); op(&f,AUDIO_RELEASE,NULL); assert(f.core.state==AUDIO_DISCONNECTED);
    f.core.backend.capabilities=0; assert(audio_request(&f.core,AUDIO_DISCOVER,NULL)==AUDIO_E_UNSUPPORTED);
}
static void test_stop_acceptance_boundary(void)
{
    fixture f;init(&f,2);start(&f,10000);
    audio_stop_observation observed={0};
    assert(audio_backend_stop_snapshot(&f.core,&observed)==AUDIO_OK && !observed.active &&
        !observed.clock_valid && !observed.accepted.token);
    const uint64_t clocks[]={f.time,f.time+3,f.time+8};stop_clock_script=clocks;stop_clock_index=0;
    uint32_t generation=f.core.generation;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && stop_clock_index==3);
    stop_clock_script=NULL;
    f.time=clocks[2];
    assert(audio_backend_stop_snapshot(&f.core,&observed)==AUDIO_OK && observed.active && observed.clock_valid &&
        observed.current_generation==generation && observed.accepted.generation==generation &&
        observed.accepted.token==f.core.token && observed.accepted.before_us==clocks[1] && observed.accepted.after_us==clocks[2]);
    audio_stop_record accepted=observed.accepted;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_E_BUSY);
    assert(audio_backend_stop_snapshot(&f.core,&observed)==AUDIO_OK && !memcmp(&accepted,&observed.accepted,sizeof(accepted)));
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_stop_snapshot(&f.core,&observed)==AUDIO_OK && !observed.active &&
        observed.current_generation==generation+1 && !memcmp(&accepted,&observed.accepted,sizeof(accepted)));
    audio_stop_observation unchanged=observed;f.irq=1;
    assert(audio_backend_stop_snapshot(&f.core,&observed)==AUDIO_E_CONTEXT && !memcmp(&unchanged,&observed,sizeof(observed)));
    f.irq=0;assert(audio_backend_stop_snapshot(NULL,&observed)==AUDIO_E_ARGUMENT);
    assert(audio_backend_stop_snapshot(&f.core,NULL)==AUDIO_E_ARGUMENT);
    op(&f,AUDIO_START,NULL);
    const uint64_t reversed[]={f.time,f.time+10,f.time+9};stop_clock_script=reversed;stop_clock_index=0;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK && f.core.state==AUDIO_STOPPING);
    stop_clock_script=NULL;
    assert(audio_backend_stop_snapshot(&f.core,&observed)==AUDIO_OK && observed.active && !observed.clock_valid &&
        observed.accepted.generation==generation+1 && observed.accepted.token!=accepted.token);
}
static void test_ownership(void)
{
    fixture f; init(&f,2); start(&f,10000); uint8_t data[320]; memset(data,0x17,sizeof(data));
    audio_stream_handle tx,rx; assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint32_t a,b,c;
    assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_OK); memset(data,0x29,sizeof(data));
    assert(audio_poll(&f.core)==AUDIO_OK && f.copied[0]==0x17 && !f.sent);
    assert(audio_submit(&f.core,tx,data,320,f.time,&b)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,data,320,f.time,&c)==AUDIO_E_NO_CREDIT);
    assert(audio_backend_tx_done(&f.core,tx.generation,a,AUDIO_OK)==AUDIO_OK);
    assert(audio_backend_tx_done(&f.core,tx.generation,a,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.core.stats.credits==1);
    f.hold_control=1; assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK); assert(audio_poll(&f.core)==AUDIO_OK);
    f.time+=2000000; assert(audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.state==AUDIO_FAULTED && f.core.stats.tx_used==1 && f.borrowed[0]==0x29);
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_OK)==AUDIO_E_STALE);
    /* Late TRUE native completion can safely release its own buffer in FAULTED. */
    assert(audio_backend_tx_done(&f.core,tx.generation,b,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.stats.tx_used);
    init(&f,8); start(&f,10000); assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    for (unsigned i=0;i<8;i++) { assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_OK); }
    assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_E_QUEUE_FULL);
    op(&f,AUDIO_STOP,NULL); assert(f.sent==8 && f.core.stats.credits==8);
    op(&f,AUDIO_START,NULL); assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_E_STALE);
    f.irq=1; assert(audio_poll(&f.core)==AUDIO_E_CONTEXT); f.irq=0;
}
static void test_receive(void)
{
    fixture f; init(&f,2); start(&f,10000); uint8_t data[320]={0x12};
    audio_stream_handle old=rx_handle(&f);
    f.irq=1; assert(receive_frame(&f,65535,data,AUDIO_TIME_CALIBRATED)==AUDIO_OK); f.irq=0;
    assert(!f.received); assert(receive_frame(&f,65535,data,AUDIO_TIME_CALIBRATED)==AUDIO_E_DATA);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);
    f.time+=10000; assert(receive_frame(&f,1,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(receive_frame(&f,0,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.rx_reordered==1);
    f.time+=50000; assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1);
    f.time+=10000; assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==2);
    f.time+=10000; assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==3);
    f.time+=10000; assert(audio_poll(&f.core)==AUDIO_OK && f.zeros==1);
    assert(f.core.stats.latency_verified==1 && f.core.stats.latency_unverified==2);
    f.time+=200000; assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.consumer_skipped==19);
    assert(f.core.sync==AUDIO_SYNC_STARVED);
    op(&f,AUDIO_STOP,NULL); op(&f,AUDIO_START,NULL);
    audio_rx_info info={.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,old,data,&info)==AUDIO_E_STALE);
    for (unsigned i=0;i<12;i++) { assert(receive_frame(&f,(uint16_t)i,data,AUDIO_TIME_LOCAL)==AUDIO_OK); }
    assert(receive_frame(&f,12,data,AUDIO_TIME_LOCAL)==AUDIO_E_QUEUE_FULL);
    f.stop_in_rx=1; assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING);
    f.time=f.core.next_playout; /* default STOP retains this committed callback tail */
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.stats.rx_used && f.core.state==AUDIO_READY);
}
static void test_media(void)
{
    audio_reassembly a; uint8_t data[640], out[640]; const uint8_t *sdu; uint16_t n;
    assert(audio_pcm_generate(AUDIO_PCM_RANDOM,0x763,0,data,sizeof(data))==AUDIO_OK);
    audio_reassembly_reset(&a,2);
    assert(audio_reassembly_push(&a,2,AUDIO_FRAGMENT_FIRST,9,640,data,100,1,100,&sdu,&n)==AUDIO_OK && !sdu);
    assert(audio_reassembly_push(&a,2,AUDIO_FRAGMENT_MIDDLE,9,640,data+100,200,2,100,&sdu,&n)==AUDIO_OK);
    assert(audio_reassembly_push(&a,2,AUDIO_FRAGMENT_LAST,9,640,data+300,340,3,100,&sdu,&n)==AUDIO_OK);
    assert(n==640 && !memcmp(sdu,data,640)); memcpy(out,sdu,n);
    assert(audio_reassembly_push(&a,1,AUDIO_FRAGMENT_FIRST,9,640,data,100,1,100,&sdu,&n)==AUDIO_E_STALE);
    assert(audio_reassembly_push(&a,2,AUDIO_FRAGMENT_FIRST,9,640,data,100,1,100,&sdu,&n)==AUDIO_OK);
    assert(audio_reassembly_expire(&a,100)==1 && !a.used);
    assert(audio_reassembly_push(&a,2,AUDIO_FRAGMENT_LAST,9,640,data,540,101,200,&sdu,&n)==AUDIO_E_STATE);
    assert(audio_reassembly_push(&a,2,AUDIO_FRAGMENT_FIRST,9,AUDIO_MAX_SDU+1u,data,100,1,100,&sdu,&n)==AUDIO_E_DATA);
    audio_clock_map m; uint64_t local; uint32_t error;
    assert(audio_clock_calibrate(&m,UINT32_MAX-499,1000000,100,50,10,10000000)==AUDIO_OK);
    assert(audio_clock_convert(&m,500,&local,&error)==AUDIO_OK && local==1001000 && error==52);
    assert(audio_clock_convert(&m,UINT32_MAX-500,&local,&error)==AUDIO_E_TIMEOUT);
    assert(audio_clock_convert(&m,10000000,&local,&error)==AUDIO_E_TIMEOUT);
}
static void test_explicit_policy_and_pending_start(void)
{
    fixture f;init(&f,2);
    f.core.backend.capabilities=AUDIO_BACKEND_REQUIRED ^ AUDIO_BACKEND_SECURITY;
    assert(audio_request(&f.core,AUDIO_DISCOVER,NULL)==AUDIO_E_UNSUPPORTED);
    f.core.backend.capabilities=AUDIO_BACKEND_PLAINTEXT_EXPERIMENT;
    assert(audio_request(&f.core,AUDIO_DISCOVER,NULL)==AUDIO_E_UNSUPPORTED);
    f.core.backend.capabilities|=AUDIO_BACKEND_REQUIRED ^ AUDIO_BACKEND_SECURITY;
    start(&f,10000);op(&f,AUDIO_STOP,NULL);
    uint8_t pcm[320]={0};audio_stream_handle h=rx_handle(&f);
    audio_rx_info info={.sequence=1,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    f.hold_control=1;assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_OK);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.received && f.core.stats.rx_used==1);
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_E_UNSUPPORTED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY && !f.core.stats.rx_used);
    f.hold_control=0;op(&f,AUDIO_START,NULL);assert(!f.received && !f.core.have_playout);
    unsigned count=f.events;assert(audio_backend_fault(&f.core,AUDIO_OK)==AUDIO_E_ARGUMENT);
    f.irq=1;assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);f.irq=0;
    assert(f.events==count && audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    assert(audio_poll(&f.core)==AUDIO_OK && f.events==count+1 && f.core.state==AUDIO_FAULTED);
    assert(audio_poll(&f.core)==AUDIO_OK && f.events==count+1);
}
static void test_fault_receive_ownership(void)
{
    fixture f;uint8_t pcm[320];memset(pcm,0x63,sizeof(pcm));
    init(&f,2);start(&f,10000);
    audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint32_t ticket;assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),f.time,&ticket)==AUDIO_OK);
    assert(receive_frame(&f,10,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1 && f.core.stats.rx_used==1);
    assert(receive_frame(&f,11,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.rx_used==0 && f.core.stats.rx_cancelled==2);
    assert(f.core.stats.tx_used==1 && f.core.stats.credits==1 && !f.sent && f.received==1);
    assert(!memcmp(f.borrowed,pcm,sizeof(pcm))); /* Controller still owns TX. */
    f.time+=100000;assert(audio_poll(&f.core)==AUDIO_OK && !f.consumed && !f.zeros);
    assert(audio_backend_tx_done(&f.core,f.last_generation,ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && !f.core.stats.tx_used && f.core.stats.credits==2);
    assert(f.core.stats.rx_cancelled==2); /* Repeated fault polls do not double release. */

    init(&f,2);start(&f,10000);assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),f.time,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);uint32_t second;
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),f.time,&second)==AUDIO_OK);
    assert(receive_frame(&f,10,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_backend_tx_done(&f.core,f.last_generation,ticket,AUDIO_OK)==AUDIO_OK);f.fault_in_sent=1;
    assert(audio_poll(&f.core)==AUDIO_OK && f.last_ticket==ticket && f.sent==2 && !f.received);
    assert(f.core.stats.tx_cancelled==1 && !f.core.stats.tx_used); /* No new native TX after callback fault. */
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.rx_cancelled==1);

    init(&f,2);start(&f,10000);f.fault_in_rx=1;
    assert(receive_frame(&f,10,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(receive_frame(&f,11,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1 && f.core.stats.rx_used==2);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.rx_cancelled==2 && !f.core.stats.rx_used);

    init(&f,2);start(&f,10000);
    assert(receive_frame(&f,10,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);assert(audio_poll(&f.core)==AUDIO_OK);
    f.time+=2000001;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
    assert(f.core.stats.rx_cancelled==1 && !f.core.stats.rx_used);
}
static void test_unconfirmed_retirement(void)
{
    fixture f;init(&f,1);start(&f,10000);uint8_t pcm[320]={0};
    audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint32_t ticket;
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.sent && !f.core.stats.credits);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.last_sent_result==AUDIO_E_TX_UNCONFIRMED);
    assert(f.core.stats.tx_unconfirmed==1 && f.core.stats.credits==1 && !f.core.stats.tx_used);
    assert(!f.core.stats.tx_completed && !f.core.stats.tx_failed && !f.core.stats.tx_expired && !f.core.stats.tx_cancelled);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_E_STALE);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.core.stats.credits==1);
    /* No implied retry; a new submission requires an explicit application call. */
    assert(f.core.stats.submitted==1);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
static void test_admission_wake_and_dispatch_delay(void)
{
    fixture f;init(&f,1);start(&f,10000);uint8_t pcm[320]={0};
    audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);uint32_t ticket;
    assert(audio_submit(&f.core,tx,pcm,319,f.time,&ticket)==AUDIO_E_ARGUMENT && !f.submit_wakes);
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&ticket)==AUDIO_OK && f.submit_wakes==1 && !f.last_ticket);
    uint32_t ignored;assert(audio_submit(&f.core,tx,pcm,320,f.time,&ignored)==AUDIO_E_NO_CREDIT && f.submit_wakes==1);
    f.time+=75;assert(audio_poll(&f.core)==AUDIO_OK && f.last_ticket==ticket);
    assert(f.core.stats.tx_dispatch_samples==1 && f.core.stats.tx_dispatch_sum_us==75 && f.core.stats.tx_dispatch_max_us==75);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.submit_wakes==1);
    f.time+=100; /* admission newer than prior poll; isolate per-slot regression */
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&ticket)==AUDIO_OK && f.submit_wakes==2);
    --f.time;assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.tx_dispatch_invalid==1);
    assert(f.core.stats.tx_dispatch_sum_us==75 && f.core.stats.tx_dispatch_samples==1);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&ticket)==AUDIO_OK);
    op(&f,AUDIO_STOP,NULL);assert(f.core.stats.tx_dispatch_samples==1); /* queued cancel is not dispatch */
    op(&f,AUDIO_RELEASE,NULL);
}
static void test_dispatch_clock_crosses_deadline(void)
{
    /* No queued control/RX: poll entry, control progress, then the slot
     * dispatch are the first three clocks. Cross the deadline at handoff. */
    for(unsigned explicit_deadline=0;explicit_deadline<2;explicit_deadline++) {
        for(unsigned boundary=0;boundary<3;boundary++) {
            fixture f;init(&f,1);start(&f,10000);
            audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
            uint8_t pcm[320]={0x63};uint32_t ticket;
            uint64_t deadline=f.time+(explicit_deadline?100u:100000u);
            assert((explicit_deadline?audio_submit_before(&f.core,tx,pcm,320,f.time,deadline,&ticket):
                audio_submit(&f.core,tx,pcm,320,f.time,&ticket))==AUDIO_OK);
            f.time=deadline-2u;f.jump_clock_at=3;f.jump_clock_to=deadline-1u+boundary;
            assert(audio_poll(&f.core)==AUDIO_OK && f.clock_reads>=3);
            f.jump_clock_at=0;
            if(!boundary) {
                assert(f.transmit_calls==1 && !f.sent && f.borrowed && f.borrowed[0]==0x63);
                assert(f.core.stats.tx_dispatch_samples==1 && !f.core.stats.tx_expired);
                assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
                assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.last_sent_result==AUDIO_E_TX_UNCONFIRMED);
            } else {
                assert(!f.transmit_calls && !f.borrowed && f.sent==1 && f.last_sent_result==AUDIO_E_TIMEOUT);
                assert(f.core.stats.tx_expired==1 && !f.core.stats.tx_dispatch_samples);
                assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_E_STALE);
                assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1);
            }
            assert(!f.core.stats.tx_used && f.core.stats.credits==1 && f.submit_wakes==1);
            op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
        }
    }
    /* Expiring a queued copy does not retire an unrelated native borrow. */
    fixture f;init(&f,2);start(&f,10000);audio_stream_handle tx,rx;
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint8_t pcm[320]={0x31};uint32_t held,expired;
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&held)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.transmit_calls==1);
    const uint8_t *borrowed=f.borrowed;uint64_t deadline=f.time+100;
    pcm[0]=0x32;assert(audio_submit_before(&f.core,tx,pcm,320,f.time,deadline,&expired)==AUDIO_OK);
    f.time=deadline-2;f.clock_reads=0;f.jump_clock_at=3;f.jump_clock_to=deadline;
    assert(audio_poll(&f.core)==AUDIO_OK);f.jump_clock_at=0;
    assert(f.transmit_calls==1 && f.sent==1 && f.last_sent_result==AUDIO_E_TIMEOUT);
    assert(f.core.stats.tx_used==1 && f.core.stats.credits==1 && borrowed[0]==0x31);
    assert(audio_backend_tx_done(&f.core,tx.generation,expired,AUDIO_E_TX_UNCONFIRMED)==AUDIO_E_STALE);
    assert(audio_backend_tx_done(&f.core,tx.generation,held,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==2 && f.core.stats.credits==2 && !f.core.stats.tx_used);
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
}
static void rx_balance(fixture *f)
{
    const audio_stats *s=&f->core.stats;unsigned before=0,after=0;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++) {
        before+=f->core.rx[i].state==1;after+=f->core.rx[i].state==2;
    }
    assert(s->rx_ingress==s->rx_accepted+s->rx_reject_state+s->rx_reject_stale+
        s->rx_reject_invalid+s->rx_reject_late+s->rx_reject_duplicate+s->rx_reject_full);
    assert(s->rx_reject_state==s->rx_state_fault+s->rx_state_radio_lost+s->rx_state_stopping+s->rx_state_ready+s->rx_state_other);
    assert(s->rx_accepted==s->rx_delivered+s->rx_cancel_before+s->rx_expire_before+before);
    assert(s->rx_delivered==s->consumed+s->rx_cancel_after+s->rx_expire_after+after);
    assert(s->rx_cancelled==s->rx_cancel_before+s->rx_cancel_after && s->rx_used==before+after);
}
static void test_rx_state_partition(void)
{
    fixture f;uint8_t pcm[320]={0};init(&f,2);
    audio_stream_handle h={1,2};
    audio_rx_info info={.sequence=1,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    assert(f.core.stats.rx_state_other==1);rx_balance(&f);
    op(&f,AUDIO_DISCOVER,NULL);audio_pcm_format fmt=audio_pcm_16k(10000);
    op(&f,AUDIO_CONFIGURE,&fmt);op(&f,AUDIO_ENABLE,NULL);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    assert(f.core.stats.rx_state_ready==1);rx_balance(&f);
    f.hold_control=1;assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_OK);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.received);
    assert(audio_backend_complete(&f.core,h.generation,f.core.token,AUDIO_OK)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);f.hold_control=0;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    assert(f.core.stats.rx_state_stopping==1);rx_balance(&f);
    assert(f.core.stats.rx_used==1); /* rejection neither creates nor releases a copy */
    f.time=f.core.next_playout;
    assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STALE);
    assert(f.core.stats.rx_reject_state==3 && f.core.stats.rx_reject_stale==1);rx_balance(&f);

    init(&f,2);start(&f,10000);h=rx_handle(&f);
    assert(audio_backend_radio(&f.core,h.generation,1)==AUDIO_OK);
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    assert(f.core.stats.rx_state_radio_lost==1 && !f.core.stats.rx_state_stopping);
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);
    assert(f.core.stats.rx_state_fault==1 && f.core.stats.rx_reject_state==2);rx_balance(&f);
}
static void test_rx_retirement_ledger(void)
{
    fixture f;uint8_t pcm[320]={0};init(&f,2);start(&f,10000);
    audio_stream_handle h=rx_handle(&f);
    assert(receive_frame(&f,10,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(receive_frame(&f,11,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    f.stop_in_rx=1;assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);
    rx_balance(&f);assert(f.core.state==AUDIO_STOPPING);
    audio_rx_info info={.sequence=12,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STATE);rx_balance(&f);
    assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    assert(f.core.stats.rx_cancel_before==1 && !f.core.stats.rx_cancel_after && !f.consumed);
    f.time=f.core.next_playout;assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    assert(f.consumed==1 && f.core.state==AUDIO_READY);
    assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_STALE);rx_balance(&f);
    assert(f.core.stats.rx_reject_state==1 && f.core.stats.rx_reject_stale==1);
    op(&f,AUDIO_RELEASE,NULL);rx_balance(&f); /* No double cancellation. */

    init(&f,2);start(&f,10000);
    assert(receive_frame(&f,1,pcm,AUDIO_TIME_CALIBRATED)==AUDIO_OK);
    f.time+=100001;assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    assert(f.core.stats.rx_expire_before==1 && !f.received);
    init(&f,2);start(&f,10000);
    assert(receive_frame(&f,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    f.time+=100001;assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    assert(f.core.stats.rx_expire_after==1 && !f.consumed);
    assert(receive_frame(&f,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_E_TIMEOUT);rx_balance(&f);
    assert(f.core.stats.rx_reject_late==1);

    init(&f,2);start(&f,10000);h=rx_handle(&f);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)assert(receive_frame(&f,(uint16_t)i,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(receive_frame(&f,0,pcm,AUDIO_TIME_LOCAL)==AUDIO_E_DATA);
    assert(receive_frame(&f,99,pcm,AUDIO_TIME_LOCAL)==AUDIO_E_QUEUE_FULL);
    info.status=AUDIO_RX_INVALID;assert(audio_backend_receive(&f.core,h,pcm,&info)==AUDIO_E_DATA);
    assert(f.core.stats.rx_reject_duplicate==1 && f.core.stats.rx_reject_full==1 && f.core.stats.rx_reject_invalid==1);
    rx_balance(&f);assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);rx_balance(&f);
    assert(f.core.stats.rx_cancel_before==12 && !f.core.stats.rx_cancel_after);
}
static void test_fault_rearm(void)
{
    fixture f;uint8_t pcm[320];memset(pcm,0x63,sizeof(pcm));
    init(&f,2);assert(audio_backend_rearm(&f.core)==AUDIO_E_STATE);start(&f,10000);
    audio_stream_handle tx,rx;assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    uint32_t ticket;assert(audio_submit(&f.core,tx,pcm,320,f.time,&ticket)==AUDIO_OK);
    assert(receive_frame(&f,10,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);
    assert(audio_backend_rearm(&f.core)==AUDIO_E_STATE); /* fault event not delivered */
    assert(audio_poll(&f.core)==AUDIO_OK);
    uint32_t generation=f.core.generation,token=f.core.token;
    assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY && f.core.generation==generation);
    assert(!memcmp(f.borrowed,pcm,sizeof(pcm)));
    assert(audio_backend_tx_done(&f.core,generation,ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY); /* completion still borrowed */
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1);
    f.irq=1;assert(audio_backend_rearm(&f.core)==AUDIO_E_CONTEXT);f.irq=0;
    f.core.tx[3].state=2;assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY);f.core.tx[3].state=0;
    f.core.rx[4].state=2;assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY);f.core.rx[4].state=0;
    --f.core.stats.credits;assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY);++f.core.stats.credits;
    f.core.generation=UINT32_MAX;assert(audio_backend_rearm(&f.core)==AUDIO_E_RESOURCE);f.core.generation=generation;
    audio_stats before=f.core.stats;uint64_t previous_poll=f.core.poll_time;
    assert(audio_backend_rearm(&f.core)==AUDIO_OK && f.core.generation==generation+1);
    assert(f.core.state==AUDIO_DISCONNECTED && f.core.sync==AUDIO_SYNC_NONE && !f.core.backend_fault);
    assert(f.core.ticket==ticket && f.core.token==token && f.core.poll_time==previous_poll);
    assert(!memcmp(&before,&f.core.stats,sizeof(before)) && !f.core.have_playout && !f.core.have_highest);
    assert(!f.core.next_playout && !f.core.last_rx_us && !f.core.streaming_since);
    assert(audio_backend_rearm(&f.core)==AUDIO_E_STATE);
    start(&f,10000);uint32_t new_ticket;
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&new_ticket)==AUDIO_E_STALE);
    assert(audio_backend_complete(&f.core,generation,token,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_backend_tx_done(&f.core,generation,ticket,AUDIO_OK)==AUDIO_E_STALE);
    audio_rx_info info={.sequence=10,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&f.core,rx,pcm,&info)==AUDIO_E_STALE);
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,pcm,320,f.time,&new_ticket)==AUDIO_OK && new_ticket>ticket);
    assert(receive_frame(&f,1,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STREAMING && f.received==2);
    assert(f.core.stats.submitted==2 && f.core.stats.rx_cancelled==1);
}
static void test_starvation_retirement(void)
{
    fixture f;uint8_t pcm[320];memset(pcm,0x63,sizeof(pcm));
    init(&f,2);start(&f,10000);audio_stream_handle tx,rx;
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);uint32_t ticket;
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),f.time,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.borrowed && !f.sent);
    f.time+=999999;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STREAMING && f.core.sync==AUDIO_SYNC_STARVED);
    unsigned events=f.events;++f.time;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED && f.core.backend_fault==AUDIO_E_TIMEOUT);
    assert(f.events==events+1 && f.core.stats.tx_used==1 && f.core.stats.credits==1 && !memcmp(f.borrowed,pcm,320));
    assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY);
    assert(audio_submit(&f.core,tx,pcm,sizeof(pcm),f.time,&ticket)==AUDIO_E_STATE);
    assert(audio_poll(&f.core)==AUDIO_OK && f.events==events+1 && !f.sent);
    assert(audio_backend_tx_done(&f.core,f.last_generation,f.last_ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.core.stats.credits==2 && !f.core.stats.tx_used);
    assert(audio_backend_rearm(&f.core)==AUDIO_OK);

    /* Fresh admitted media resets the deadline; duplicate/rejected input does
     * not. No native-radio observation is required by this public-layer model. */
    init(&f,2);start(&f,10000);f.time+=999999;
    assert(receive_frame(&f,65535,pcm,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1 && f.core.sync==AUDIO_SYNC_LOCKED);
    uint64_t accepted=f.core.last_rx_us;f.time+=100000;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.sync==AUDIO_SYNC_STARVED);
    assert(receive_frame(&f,65535,pcm,AUDIO_TIME_LOCAL)!=AUDIO_OK && f.core.last_rx_us==accepted);
    f.time+=900000;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);

    /* User STOP cancels media expectation, retaining its own2s retirement
     * watchdog. A no-RX fault cannot replace a pending normal STOP. */
    init(&f,2);start(&f,10000);f.time+=999999;f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);++f.time;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING && !f.core.backend_fault);
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_OK)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);
    f.time+=2000000;assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY);

    /* Simulate ingress between captured poll time and lock processing. No
     * unsigned underflow may produce STARVED or a terminal fault. */
    init(&f,2);start(&f,10000);f.core.last_rx_us=f.time+1;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.sync==AUDIO_SYNC_NONE && !f.core.backend_fault);
}

static void test_radio_rebuffer(void)
{
    fixture f;uint8_t old[320],fresh[320];memset(old,0x33,sizeof(old));memset(fresh,0x77,sizeof(fresh));
    init(&f,2);start(&f,10000);uint32_t gen=f.core.generation,ticket;
    assert(audio_submit(&f.core,(audio_stream_handle){gen,1},old,320,f.time,&ticket)==AUDIO_OK);
    assert(receive_frame(&f,10,old,AUDIO_TIME_LOCAL)==AUDIO_OK);assert(audio_poll(&f.core)==AUDIO_OK);
    assert(f.received==1 && f.core.stats.tx_used==1 && f.core.stats.credits==1);
    assert(receive_frame(&f,11,old,AUDIO_TIME_LOCAL)==AUDIO_OK);
    unsigned events=f.events;
    f.irq=1;assert(audio_backend_radio(&f.core,gen,1)==AUDIO_E_CONTEXT);f.irq=0;
    assert(audio_backend_radio(&f.core,gen+1,1)==AUDIO_E_STALE);
    assert(audio_backend_radio(&f.core,gen,1)==AUDIO_OK && f.events==events);
    assert(f.core.stats.rx_used==0 && f.core.stats.rx_cancel_before==1 && f.core.stats.rx_cancel_after==1);
    assert(f.core.stats.tx_used==1 && f.core.stats.credits==1 && !memcmp(f.borrowed,old,320));
    assert(receive_frame(&f,12,old,AUDIO_TIME_LOCAL)==AUDIO_E_STATE);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.sync==AUDIO_SYNC_LOST);
    f.time+=60000;assert(audio_poll(&f.core)==AUDIO_OK && f.zeros==1 && !f.consumed);
    f.time+=15000;assert(audio_backend_radio(&f.core,gen,0)==AUDIO_OK);
    assert(receive_frame(&f,400,fresh,AUDIO_TIME_LOCAL)==AUDIO_OK);
    uint64_t due=1140000;assert(f.core.rebuffer_due==due); /* 1.075s arrival, old10ms sink grid */
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==2 && f.core.sync==AUDIO_SYNC_NONE);
    assert(f.sync_log[f.sync_events-2]==AUDIO_SYNC_LOST && f.sync_log[f.sync_events-1]==AUDIO_SYNC_NONE);
    for(unsigned i=0;i<5;i++) { f.time+=10000;assert(audio_poll(&f.core)==AUDIO_OK && !f.consumed); }
    f.time=due-1;assert(audio_poll(&f.core)==AUDIO_OK && !f.consumed && f.core.rebuffering);
    f.time=due;assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1 && f.core.sync==AUDIO_SYNC_LOCKED);
    assert(!memcmp(f.copied,fresh,320) && !f.core.stats.rx_used && !f.core.stats.rx_late);
    assert(audio_backend_tx_done(&f.core,gen,ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.credits==2);
    op(&f,AUDIO_STOP,NULL);assert(!f.core.radio_lost && !f.core.rebuffering);
    assert(audio_backend_radio(&f.core,gen,0)==AUDIO_E_STALE);
    /* Loss and restoration before the next worker must still emit LOST first.
     * A STOP requested from that callback suppresses restoration/RX/consume. */
    init(&f,2);start(&f,10000);gen=f.core.generation;f.stop_in_sync=1;
    assert(audio_backend_radio(&f.core,gen,1)==AUDIO_OK);
    assert(audio_backend_radio(&f.core,gen,0)==AUDIO_OK);
    assert(receive_frame(&f,1,fresh,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_STOPPING && !f.received && !f.consumed);
    assert(f.sync_events==1 && f.sync_log[0]==AUDIO_SYNC_LOST);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_READY && !f.core.stats.rx_used);
    f.hold_control=1;assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_radio(&f.core,f.core.generation,1)==AUDIO_OK);
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_E_UNSUPPORTED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.radio_lost && !f.core.sync_notice_loss);
    f.hold_control=0;op(&f,AUDIO_START,NULL);assert(f.core.state==AUDIO_STREAMING);
    f.time=UINT64_MAX-60000;assert(receive_frame(&f,1,fresh,AUDIO_TIME_LOCAL)==AUDIO_E_TIMEOUT);
    assert(!f.core.stats.rx_used);
}

static void test_configuration_deadline_budget(void)
{
    for(unsigned switching=0;switching<2;switching++)for(unsigned ready=0;ready<2;ready++) {
        fixture f;init(&f,2);audio_pcm_format format=audio_pcm_16k(10000);
        op(&f,AUDIO_DISCOVER,NULL);
        if(ready) { op(&f,AUDIO_CONFIGURE,&format);op(&f,AUDIO_ENABLE,NULL); }
        if(switching)f.core.backend.capabilities|=AUDIO_BACKEND_PERIOD_SWITCH_EXPERIMENT;
        uint64_t budget=(ready?3000000u:1000000u)+(switching?2000000u:0u);
        uint32_t token=f.core.token,generation=f.core.generation;
        audio_state state=f.core.state;uint64_t previous=f.core.operation_deadline;
        f.time=UINT64_MAX-budget+1;
        assert(audio_request(&f.core,AUDIO_CONFIGURE,&format)==AUDIO_E_RESOURCE);
        assert(!f.core.pending && f.core.token==token && f.core.generation==generation &&
            f.core.state==state && f.core.operation_deadline==previous);
        f.time=UINT64_MAX-budget;
        assert(audio_request(&f.core,AUDIO_CONFIGURE,&format)==AUDIO_OK);
        assert(f.core.operation_deadline==UINT64_MAX && f.core.token==token+1);
        --f.time;
        assert(audio_request(&f.core,AUDIO_CONFIGURE,&format)==AUDIO_E_BUSY);
        assert(f.core.operation_deadline==UINT64_MAX && f.core.token==token+1);
    }
}

/* Model elapsed task callback time, not sleeps or RF. Later queued data must
 * use the current clock, never the audio_poll entry timestamp. */
static void test_slow_callbacks(void)
{
    uint8_t data[640]={0x12};
    for(unsigned period=10000;period<=20000;period+=10000) {
        for(unsigned calibrated=0;calibrated<2;calibrated++) {
            fixture f;init(&f,2);start(&f,period);
            audio_time_quality quality=calibrated?AUDIO_TIME_CALIBRATED:AUDIO_TIME_LOCAL;
            assert(receive_frame(&f,65535,data,quality)==AUDIO_OK);
            assert(receive_frame(&f,0,data,quality)==AUDIO_OK);
            f.time+=60000;f.rx_delay_us=50000;
            assert(audio_poll(&f.core)==AUDIO_OK);
            /* First borrow started on time. It returned after both frames'
             * playout opportunities; no second callback or stale consumption. */
            assert(f.received==1 && !f.consumed && f.zeros==1);
            assert(f.core.stats.consumer_skipped==50000u/period);
            assert(f.core.stats.rx_expire_before==1 && f.core.stats.rx_expire_after==1);
            assert(!f.core.stats.rx_used && !f.core.stats.latency_verified);
            assert(f.core.sync==AUDIO_SYNC_STARVED);
            op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_START,NULL);
            assert(receive_frame(&f,5,data,quality)==AUDIO_OK);
            assert(audio_poll(&f.core)==AUDIO_OK);f.time+=60000;
            assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1);
            /* Preserve the existing sink's interval boundary: a callback just
             * under one interval late still consumes, at the boundary skips.
             * Report actual residence/calibrated upper bound, not entry time. */
            for(unsigned delay=period-1;delay<=period;delay++) {
                init(&f,2);start(&f,period);
                assert(receive_frame(&f,0,data,quality)==AUDIO_OK);
                f.time+=60000;f.rx_delay_us=delay;
                assert(audio_poll(&f.core)==AUDIO_OK && f.received==1);
                if(delay<period) {
                    assert(f.consumed==1 && !f.zeros && !f.core.stats.consumer_skipped);
                    assert(f.core.stats.local_residence_max_us==60000u+delay);
                    assert(f.core.stats.latency_verified==calibrated);
                    if(calibrated)assert(f.core.stats.latency_upper_max_us==60000u+delay+50u);
                } else {
                    assert(!f.consumed && f.zeros==1 && f.core.stats.consumer_skipped==1);
                    assert(f.core.stats.rx_expire_after==1 && !f.core.stats.latency_verified);
                }
                assert(!f.core.stats.rx_used);
            }
        }
    }
    fixture f;init(&f,2);start(&f,10000);audio_stream_handle tx,rx;
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);uint32_t a,b;
    assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.transmit_calls==1);
    assert(audio_submit(&f.core,tx,data,320,f.time,&b)==AUDIO_OK);
    assert(audio_backend_tx_done(&f.core,tx.generation,a,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    f.sent_delay_us=100000;
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(f.transmit_calls==1 && f.sent==2 && f.last_sent_result==AUDIO_E_TIMEOUT);
    assert(f.core.stats.tx_unconfirmed==1 && f.core.stats.tx_expired==1 &&
        !f.core.stats.tx_used && f.core.stats.credits==2);
}

static void test_local_residence_deadline(void)
{
    uint8_t data[640]={0x41};
    /* Three elapsed slots across wrap, but only one held copy in those
     * slots. It misses its turn before the 100 ms residence limit. */
    {
        fixture f;init(&f,2);start(&f,10000);
        assert(receive_frame(&f,65535,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(receive_frame(&f,2,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.received==2);
        uint64_t due=f.core.next_playout;
        f.time+=90000;
        assert(audio_poll(&f.core)==AUDIO_OK);
        assert(f.core.stats.consumer_skipped==3 && f.core.stats.rx_expire_after==1);
        assert(!f.core.stats.rx_expire_before && !f.core.stats.latency_over_deadline);
        assert(f.consumed==1 && f.core.stats.local_residence_max_us==90000 && !f.zeros);
        assert(!f.core.stats.rx_used && f.core.next_sequence==3 && f.core.next_playout==due+40000);
    }
    /* A future sequence can still be locally too old. Exercise before/after
     * formal delivery, exact deadline, +1us, and the 16-bit sequence wrap. */
    for(unsigned delivered=0;delivered<2;delivered++) for(unsigned extra=0;extra<2;extra++) {
        fixture f;init(&f,2);start(&f,10000);
        assert(receive_frame(&f,65532,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(receive_frame(&f,0,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        if(delivered)assert(audio_poll(&f.core)==AUDIO_OK && f.received==2);
        f.time+=100000u+extra;
        assert(audio_poll(&f.core)==AUDIO_OK);
        assert(f.core.stats.consumer_skipped==4 && !f.core.stats.rx_used);
        assert(f.core.stats.local_residence_max_us<=100000u);
        /* The older copy always misses its slot. Only the matching one
         * already delivered and strictly past the limit fails at selection. */
        assert(f.core.stats.rx_expire_before==(delivered?0u:1u+extra));
        assert(f.core.stats.rx_expire_after==(delivered?1u+extra:0u));
        assert(f.core.stats.latency_over_deadline==(delivered && extra));
        if(extra) {
            assert(!f.consumed && f.zeros==1);
            assert(f.core.stats.rx_expire_before+f.core.stats.rx_expire_after==2);
            assert(f.received==(delivered?2u:0u));
        } else {
            assert(f.consumed==1 && !f.zeros);
            assert(f.received==(delivered?2u:1u));
        }
        op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_START,NULL);
        assert(receive_frame(&f,9,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK);f.time+=60000;
        assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==(extra?1u:2u));
    }
    /* Calibration uncertainty also applies before the formal callback. The
     * raw age is still <100ms, but its declared upper bound is already late. */
    for(unsigned error=0;error<=2;error+=2) {
        fixture f;init(&f,2);start(&f,10000);
        audio_rx_info info={.sequence=65532,.length=320,.status=AUDIO_RX_VALID,
            .time_quality=AUDIO_TIME_CALIBRATED,.reference_us=f.time,.time_error_us=error};
        assert(audio_backend_receive(&f.core,rx_handle(&f),data,&info)==AUDIO_OK);
        info.sequence=0;
        assert(audio_backend_receive(&f.core,rx_handle(&f),data,&info)==AUDIO_OK);
        f.time+=99999;
        assert(audio_poll(&f.core)==AUDIO_OK);
        assert(f.received==(error?0u:1u));
        assert(f.core.stats.rx_expire_before==(error?2u:1u));
        op(&f,AUDIO_STOP,NULL);assert(!f.core.stats.rx_used);
    }
    /* Real core with two independent ideal clocks: producer period is 100ppm
     * shorter; fixed local sink accumulates 45ms over 450s. This reproduces
     * a mechanism, NOT the measured board's oscillator error or root cause.
     * A bounded discard is required even before clock discipline is available. */
    for(unsigned period=10000;period<=20000;period+=10000) {
        fixture f;init(&f,2);start(&f,period);
        uint64_t arrival=f.time,origin=f.time;unsigned generated=0;
        unsigned frames=450000000u/period;
        while(generated<frames) {
            uint64_t next=arrival;
            if(f.core.have_playout && f.core.next_playout<next)next=f.core.next_playout;
            f.time=next;
            if(next==arrival) {
                assert(receive_frame(&f,(uint16_t)(65000u+generated),data,AUDIO_TIME_LOCAL)==AUDIO_OK);
                generated++;arrival=origin+(uint64_t)generated*(period-period/10000u);
            }
            assert(audio_poll(&f.core)==AUDIO_OK);
        }
        printf("local residence model period=%u produced=%u consumed=%u zero=%u max_us=%llu expired_after=%llu high=%u\n",
            period,generated,f.consumed,f.zeros,(unsigned long long)f.core.stats.local_residence_max_us,
            (unsigned long long)f.core.stats.rx_expire_after,f.core.stats.rx_high_water);
        assert(f.core.stats.rx_accepted==frames && f.received==frames);
        assert(f.core.stats.rx_expire_after>0 && f.zeros>0);
        assert(f.core.stats.local_residence_max_us<=100000u);
        assert(!f.core.stats.rx_overflow && !f.core.stats.rx_reordered && !f.core.stats.latency_verified);
        op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
        assert(!f.core.stats.rx_used && !f.core.stats.tx_used && f.core.stats.credits==2);
        assert(f.core.stats.rx_accepted==f.core.stats.consumed+f.core.stats.rx_expire_after+f.core.stats.rx_cancel_after);
    }
}

/* Exercise both locked readers at a slot boundary. The late packet is fresh
 * on ingress, so only the absolute sequence cursor can make it obsolete. */
static void test_playout_cursor_boundaries(void)
{
    static const uint16_t distances[]={0,1,AUDIO_RX_SLOTS-1,32767};
    uint8_t data[640]={0x5c};
    for(uint32_t period=10000;period<=20000;period+=10000) {
        for(size_t j=0;j<sizeof(distances)/sizeof(distances[0]);j++) {
            const uint32_t distance=distances[j];
            const uint64_t edge=(uint64_t)(distance+1u)*period;
            const uint64_t probes[]={0,period-1u,period,edge-1,edge,edge+1,
                (UINT64_C(1)<<32)+edge};
            for(size_t i=0;i<sizeof(probes)/sizeof(probes[0]);i++) {
                fixture f;init(&f,2);f.time=UINT32_MAX-65000u;start(&f,period);
                assert(receive_frame(&f,65534,data,AUDIO_TIME_CALIBRATED)==AUDIO_OK);
                f.time=f.core.next_playout;
                assert(audio_poll(&f.core)==AUDIO_OK && f.consumed==1);
                const uint64_t anchor=f.core.next_playout,elapsed=probes[i],missed=elapsed/period;
                assert(f.core.next_sequence==65535 && anchor>UINT32_MAX);
                f.time=anchor+elapsed;
                assert(receive_frame(&f,(uint16_t)(65535u+distance),data,AUDIO_TIME_CALIBRATED)==AUDIO_OK);
                assert(audio_poll(&f.core)==AUDIO_OK);
                assert(f.core.stats.consumer_skipped==missed);
                assert(f.core.next_sequence==(uint16_t)(65535u+missed+1u));
                assert(f.core.next_playout==anchor+(missed+1u)*period);
                assert(f.received==1u+(missed<=distance) && f.consumed==1u+(missed==distance));
                assert(f.zeros==(missed!=distance) && f.core.stats.rx_expire_before==(missed>distance));
                assert(!f.core.stats.rx_expire_after && f.core.stats.rx_used==(missed<distance));
                op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
                assert(!f.core.stats.rx_used && f.core.stats.credits==2);
            }
        }
    }
}

static void test_playout_tracking(void)
{
    uint8_t data[640]={0x42};
    const int ppm_values[]={-500,-100,0,100,500};
    for(unsigned period=10000;period<=20000;period+=10000) for(unsigned mode=0;mode<5;mode++) {
        fixture f;init(&f,2);f.time=4200000000ULL;start(&f,period);
        f.core.backend.capabilities|=AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT;
        int ppm=ppm_values[mode];uint64_t origin=f.time,arrival=f.time;
        unsigned generated=0,dropped=0,frames=450000000u/period;
        while(generated<frames) {
            uint64_t next=arrival;
            if(f.core.have_playout && f.core.next_playout<next)next=f.core.next_playout;
            f.time=next;
            if(next==arrival) {
                if(generated && generated%997u==0)dropped++;
                else assert(receive_frame(&f,(uint16_t)(65000u+generated),data,AUDIO_TIME_LOCAL)==AUDIO_OK);
                generated++;
                int64_t nominal=(int64_t)generated*period;
                /* Reproducible0..2ms delivery jitter; first arrival was exact. */
                uint32_t jitter=(generated*37u%21u)*100u;
                arrival=origin+(uint64_t)(nominal+nominal*ppm/1000000)+jitter;
            }
            assert(audio_poll(&f.core)==AUDIO_OK);
        }
        printf("tracked playout period=%u ppm=%d RX=%u zero=%u lost=%u max_us=%llu ignored=%llu high=%u\n",
            period,ppm,f.received,f.zeros,dropped,(unsigned long long)f.core.stats.local_residence_max_us,
            (unsigned long long)f.core.stats.playout_ignored,f.core.stats.rx_high_water);
        assert(f.received==frames-dropped && f.zeros==dropped);
        assert(!f.core.stats.rx_late && !f.core.stats.rx_overflow && !f.core.stats.rx_reordered);
        assert(f.core.stats.local_residence_max_us<66000 && !f.core.stats.latency_verified);
        assert(f.core.stats.playout_observations && f.core.stats.playout_advance_us && f.core.stats.playout_delay_us);
        op(&f,AUDIO_STOP,NULL);
        assert(!f.core.playout_clock.valid && !f.core.playout_observed && !f.core.stats.rx_used);
        assert(f.core.stats.rx_accepted==f.core.stats.consumed+f.core.stats.rx_cancel_after);
        op(&f,AUDIO_START,NULL);
        assert(receive_frame(&f,17,data,AUDIO_TIME_LOCAL)==AUDIO_OK);assert(audio_poll(&f.core)==AUDIO_OK);
        assert(f.core.playout_clock.sequence==17 && !f.core.playout_clock.fraction);
        assert(audio_backend_radio(&f.core,f.core.generation,1)==AUDIO_OK);
        assert(!f.core.playout_clock.valid && !f.core.playout_observed);
        assert(audio_backend_radio(&f.core,f.core.generation,0)==AUDIO_OK);
        assert(receive_frame(&f,18,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && !f.core.playout_clock.valid && f.core.rebuffering);
        f.time=f.core.rebuffer_due;assert(audio_poll(&f.core)==AUDIO_OK && !f.core.rebuffering);
        f.time+=period;assert(receive_frame(&f,19,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.playout_clock.valid && f.core.playout_clock.sequence==19);
        op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    }
    audio_playout_clock c={0};uint64_t due=1060000;int32_t shift;
    assert(audio_playout_adjust(&c,65535,1000000,1000000,65535,10000,&due,&shift,NULL)==AUDIO_OK && !shift);
    audio_playout_clock saved=c;
    assert(audio_playout_adjust(&c,65535,1001000,1001000,65535,10000,&due,&shift,NULL)==AUDIO_E_STALE);
    assert(audio_playout_adjust(&c,65534,1001000,1001000,65535,10000,&due,&shift,NULL)==AUDIO_E_STALE);
    assert(audio_playout_adjust(&c,0,999999,1001000,65535,10000,&due,&shift,NULL)==AUDIO_E_STALE);
    assert(audio_playout_adjust(&c,0,1010000,1020001,65535,10000,&due,&shift,NULL)==AUDIO_E_STALE);
    assert(!memcmp(&c,&saved,sizeof(c)) && due==1060000);
    assert(audio_playout_adjust(&c,32,1330000,1330000,32,10000,&due,&shift,NULL)==AUDIO_E_STALE);
    assert(c.sequence==32 && !c.fraction && due==1060000); /* gap re-anchor, no jump */
    audio_playout_reject_reason reason;
    c=(audio_playout_clock){.arrival_us=1000000,.sequence=0,.valid=1};due=1010000;
    assert(audio_playout_adjust(&c,1,1010000,1010000,0,10000,&due,&shift,&reason)==AUDIO_E_STALE && reason==AUDIO_PLAYOUT_CURSOR);
    due=1060000;
    assert(audio_playout_adjust(&c,1,1000100,1000100,0,10000,&due,&shift,&reason)==AUDIO_E_STALE && reason==AUDIO_PLAYOUT_SPACING);
    due=1066000;
    assert(audio_playout_adjust(&c,1,1010000,1010000,0,10000,&due,&shift,&reason)==AUDIO_E_STALE && reason==AUDIO_PLAYOUT_PHASE);
    due=1010001;c.fraction=-63;
    assert(audio_playout_adjust(&c,1,1010000,1010000,65531,10000,&due,&shift,&reason)==AUDIO_E_STALE && reason==AUDIO_PLAYOUT_BOUNDS);
    assert(due==1010001 && c.fraction==-63);
    fixture f;init(&f,2);start(&f,10000);due=123;
    assert(audio_backend_next_playout(&f.core,f.core.generation,&due)==AUDIO_E_BUSY && due==123);
    assert(audio_backend_next_playout(&f.core,f.core.generation+1,&due)==AUDIO_E_STALE && due==123);
    f.irq=1;assert(audio_backend_next_playout(&f.core,f.core.generation,&due)==AUDIO_E_CONTEXT);f.irq=0;
    assert(receive_frame(&f,0,data,AUDIO_TIME_LOCAL)==AUDIO_OK);
    assert(audio_backend_next_playout(&f.core,f.core.generation,&due)==AUDIO_OK && due==f.time+60000);
    op(&f,AUDIO_STOP,NULL);due=123;
    assert(audio_backend_next_playout(&f.core,f.core.generation,&due)==AUDIO_E_BUSY && due==123);
}

static void test_playout_reject_samples(void)
{
    fixture f;init(&f,2);start(&f,10000);
    f.core.backend.capabilities|=AUDIO_BACKEND_PLAYOUT_TRACKING_EXPERIMENT;
    audio_playout_reject_sample sample,sentinel;
    memset(&sample,0xa5,sizeof(sample));sentinel=sample;
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_PHASE,&sample)==AUDIO_E_BUSY);
    assert(!memcmp(&sample,&sentinel,sizeof(sample)));
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_REJECT_COUNT,&sample)==AUDIO_E_ARGUMENT);
    f.irq=1;assert(audio_backend_playout_sample(&f.core,0,&sample)==AUDIO_E_CONTEXT);f.irq=0;
    f.core.polling=1;assert(audio_backend_playout_sample(&f.core,0,&sample)==AUDIO_E_CONTEXT);f.core.polling=0;
    assert(!memcmp(&sample,&sentinel,sizeof(sample)));
    uint8_t data[320]={0};uint64_t origin=f.time;uint32_t generation=f.core.generation;
    assert(receive_frame(&f,0,data,AUDIO_TIME_LOCAL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    /* 5050us is inside the spacing tolerance, outside the phase bound. */
    f.time=origin+15050;
    assert(receive_frame(&f,1,data,AUDIO_TIME_LOCAL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_PHASE,&sample)==AUDIO_OK);
    assert(sample.reason==AUDIO_PLAYOUT_PHASE && sample.generation==generation && sample.observation==2);
    assert(sample.period_us==10000 && sample.sequence==1 && sample.next_sequence==0 && sample.previous_sequence==0);
    assert(sample.previous_valid==1 && !sample.fraction && sample.arrival_us==origin+15050);
    assert(sample.observed_us==sample.arrival_us && sample.previous_us==origin && sample.due_us==origin+60000);
    sentinel=sample;f.time+=10000;
    assert(receive_frame(&f,2,data,AUDIO_TIME_LOCAL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.stats.playout_reject[AUDIO_PLAYOUT_PHASE]==2);
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_PHASE,&sample)==AUDIO_OK && !memcmp(&sample,&sentinel,sizeof(sample)));
    f.time=origin+330000;
    assert(receive_frame(&f,33,data,AUDIO_TIME_LOCAL)==AUDIO_OK && audio_poll(&f.core)==AUDIO_OK);
    assert(f.core.playout_clock.sequence==33); /* GAP re-anchored after the saved state. */
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_GAP,&sample)==AUDIO_OK);
    assert(sample.previous_sequence==0 && sample.previous_us==origin && sample.sequence==33);
    op(&f,AUDIO_STOP,NULL);
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_PHASE,&sample)==AUDIO_OK && !memcmp(&sample,&sentinel,sizeof(sample)));
    /* The record remains historical after a normal new generation. */
    op(&f,AUDIO_START,NULL);
    assert(f.core.generation!=generation);
    assert(audio_backend_playout_sample(&f.core,AUDIO_PLAYOUT_PHASE,&sample)==AUDIO_OK && sample.generation==generation);
}

static void test_control_deadline_publication(void)
{
    const audio_operation operations[]={AUDIO_STOP,AUDIO_RELEASE,AUDIO_CONFIGURE};
    uint8_t data[320]={0x53};audio_pcm_format replacement=audio_pcm_16k(20000);
    for(unsigned i=0;i<3;i++) for(unsigned boundary=0;boundary<4;boundary++) {
        fixture f;init(&f,2);start(&f,10000);audio_operation action=operations[i];
        if(action!=AUDIO_STOP)op(&f,AUDIO_STOP,NULL);
        else {
            audio_stream_handle tx,rx;uint32_t ticket;
            assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
            assert(audio_submit(&f.core,tx,data,sizeof(data),f.time,&ticket)==AUDIO_OK);
            assert(audio_poll(&f.core)==AUDIO_OK && f.core.stats.tx_used==1);
        }
        f.hold_control=1;uint32_t generation=f.core.generation;
        assert(audio_request(&f.core,action,action==AUDIO_CONFIGURE?&replacement:NULL)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.pending);
        uint64_t deadline=f.core.operation_deadline;
        f.time=boundary==2?deadline+1:boundary==1?deadline:deadline-1;
        assert(audio_backend_complete(&f.core,generation,f.core.token,AUDIO_OK)==AUDIO_OK);
        if(boundary==3)f.time=deadline; /* completed in time, worker publishes late */
        assert(audio_poll(&f.core)==AUDIO_OK);
        assert(!f.core.pending && !f.core.stats.tx_used && f.core.stats.credits==2);
        assert(audio_backend_complete(&f.core,generation,f.core.token,AUDIO_OK)==AUDIO_E_STALE);
        if(!boundary) {
            assert(f.last_control.type==AUDIO_EVENT_COMPLETE && f.last_control.result==AUDIO_OK);
            assert(f.core.state==(action==AUDIO_STOP?AUDIO_READY:action==AUDIO_RELEASE?AUDIO_DISCONNECTED:AUDIO_CONFIGURED));
            assert(f.core.generation==generation+1);
        } else {
            assert(f.last_control.type==AUDIO_EVENT_FAULT && f.last_control.result==AUDIO_E_TIMEOUT);
            assert(f.core.state==AUDIO_FAULTED && f.core.generation==generation);
            assert(f.core.format.interval_us==10000); /* no half-published replacement */
            assert(audio_request(&f.core,AUDIO_START,NULL)==AUDIO_E_STATE);
        }
    }
    /* Without a quiescence certificate, timeout must retain the borrowed TX. */
    fixture f;init(&f,2);start(&f,10000);audio_stream_handle tx,rx;uint32_t ticket;
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,data,sizeof(data),f.time,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);f.time=f.core.operation_deadline;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
    assert(f.core.stats.tx_used==1 && f.core.stats.credits==1 && !f.sent && !memcmp(f.borrowed,data,sizeof(data)));
    assert(audio_backend_rearm(&f.core)==AUDIO_E_BUSY);
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_backend_tx_done(&f.core,tx.generation,ticket,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && !f.core.stats.tx_used && f.core.stats.credits==2);
    assert(audio_backend_rearm(&f.core)==AUDIO_OK);
    /* A separately latched backend fault wins the result, but must not erase
     * an already matching certificate that native buffers are safe to retire. */
    init(&f,2);start(&f,10000);
    assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
    assert(audio_submit(&f.core,tx,data,sizeof(data),f.time,&ticket)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);f.hold_control=1;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK);
    assert(audio_backend_complete(&f.core,f.core.generation,f.core.token,AUDIO_OK)==AUDIO_OK);
    assert(audio_backend_fault(&f.core,AUDIO_E_DATA)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
    assert(f.last_control.result==AUDIO_E_DATA && !f.core.stats.tx_used && f.core.stats.credits==2);
    assert(audio_backend_rearm(&f.core)==AUDIO_OK);
    /* No backend operation is dispatched after an expired queued request. */
    init(&f,2);start(&f,10000);unsigned calls=f.request_calls;
    assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);f.time=f.core.operation_deadline;
    assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED && f.request_calls==calls);
    /* A slow synchronous request or completion callback cannot backdate success. */
    for(unsigned slow_sent=0;slow_sent<2;slow_sent++) {
        init(&f,2);start(&f,10000);
        if(slow_sent) {
            assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
            assert(audio_submit(&f.core,tx,data,sizeof(data),f.time,&ticket)==AUDIO_OK);
            assert(audio_poll(&f.core)==AUDIO_OK);f.sent_delay_us=2000000;
        } else f.request_delay_us=2000000;
        uint32_t generation=f.core.generation;
        assert(audio_request(&f.core,AUDIO_STOP,NULL)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.core.state==AUDIO_FAULTED);
        assert(f.last_control.result==AUDIO_E_TIMEOUT && f.core.generation==generation);
        assert(!f.core.stats.tx_used && f.core.stats.credits==2);
    }
}

static void test_backend_rejection_has_one_public_completion(void)
{
    const audio_result errors[]={AUDIO_E_TIMEOUT,AUDIO_E_CLOCK_SAMPLE,AUDIO_E_DATA,AUDIO_E_NO_CREDIT,AUDIO_E_QUEUE_FULL,AUDIO_E_STATE};
    for(unsigned n=0;n<sizeof(errors)/sizeof(errors[0]);n++) {
        fixture f;init(&f,2);start(&f,10000);audio_stream_handle tx,rx;
        assert(audio_get_streams(&f.core,&tx,&rx)==AUDIO_OK);
        f.transmit_result=errors[n];if(errors[n]==AUDIO_E_TIMEOUT)f.transmit_delay_us=100001;
        uint8_t data[320];memset(data,0x63,sizeof(data));uint32_t a,b;
        assert(audio_submit(&f.core,tx,data,320,f.time,&a)==AUDIO_OK);
        memset(data,0x17,sizeof(data));
        assert(audio_poll(&f.core)==AUDIO_OK && f.transmit_calls==1 && f.copied[0]==0x63 &&
            f.sent==1 && f.last_sent_result==errors[n] && !f.core.stats.tx_used && f.core.stats.credits==2);
        assert(!f.core.stats.tx_completed && f.core.stats.tx_expired==(unsigned)(errors[n]==AUDIO_E_TIMEOUT) &&
            f.core.stats.tx_failed==(unsigned)(errors[n]!=AUDIO_E_TIMEOUT));
        assert(audio_backend_tx_done(&f.core,tx.generation,a,AUDIO_OK)==AUDIO_E_STALE);
        assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.core.stats.credits==2);
        f.transmit_result=AUDIO_OK;
        assert(audio_submit(&f.core,tx,data,320,f.time,&b)==AUDIO_OK && b!=a);
        assert(audio_poll(&f.core)==AUDIO_OK && f.sent==1 && f.core.stats.credits==1);
        assert(audio_backend_tx_done(&f.core,tx.generation,b,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
        assert(audio_poll(&f.core)==AUDIO_OK && f.sent==2 && f.core.stats.credits==2 && !f.core.stats.tx_used &&
            f.core.stats.tx_unconfirmed==1);
    }
}
static void test_delivery_reason_is_not_air_loss(void)
{
    fixture f;init(&f,2);start(&f,10000);audio_stream_handle h=rx_handle(&f);
    const uint8_t causes[]={AUDIO_DELIVERY_INCOMPLETE,AUDIO_DELIVERY_CONTENT_INVALID,AUDIO_DELIVERY_HOST_LATE,255};
    for(unsigned n=0;n<sizeof(causes);n++) {
        audio_rx_info i={.status=AUDIO_RX_LOST,.delivery={.version=AUDIO_RX_DELIVERY_VERSION,.reason=causes[n]}};
        assert(audio_backend_receive(&f.core,h,NULL,&i)==AUDIO_E_DATA);
    }
    audio_rx_info legacy={.status=AUDIO_RX_LOST};
    assert(audio_backend_receive(&f.core,h,NULL,&legacy)==AUDIO_E_DATA);
    assert(f.core.stats.rx_reject_invalid==5 && f.core.stats.rx_delivery_rejected[AUDIO_DELIVERY_UNKNOWN]==2 &&
        f.core.stats.rx_delivery_rejected[AUDIO_DELIVERY_INCOMPLETE]==1 &&
        f.core.stats.rx_delivery_rejected[AUDIO_DELIVERY_HOST_LATE]==1 &&
        f.core.stats.rx_delivery_rejected[AUDIO_DELIVERY_CONTENT_INVALID]==1 && !f.received && !f.core.stats.rx_used);
    uint8_t pcm[320]={0};
    audio_rx_info valid={.length=320,.status=AUDIO_RX_VALID,.delivery={.version=AUDIO_RX_DELIVERY_VERSION,
        .reason=AUDIO_DELIVERY_VALID,.target_us=f.time-2,.deadline_us=f.time+2000,.observed_us=f.time}};
    assert(audio_backend_receive(&f.core,h,pcm,&valid)==AUDIO_OK);
    assert(audio_poll(&f.core)==AUDIO_OK && f.received==1 &&
        f.last_delivery.version==AUDIO_RX_DELIVERY_VERSION && f.last_delivery.reason==AUDIO_DELIVERY_VALID &&
        f.last_delivery.target_us==valid.delivery.target_us && f.last_delivery.deadline_us==valid.delivery.deadline_us &&
        f.last_delivery.observed_us==valid.delivery.observed_us);
    assert(!f.core.stats.latency_verified); /* local dispatch never calibrates source */
    op(&f,AUDIO_STOP,NULL);op(&f,AUDIO_RELEASE,NULL);
    assert(!f.core.stats.rx_used && f.core.stats.credits==2);
}
int main(void)
{
    test_playout_cursor_boundaries();
    test_delivery_reason_is_not_air_loss();
    test_backend_rejection_has_one_public_completion();
    test_playout_tracking();
    test_playout_reject_samples();
    test_local_residence_deadline();
    test_control_deadline_publication();
    test_slow_callbacks();
    test_configuration_deadline_budget();
    test_rx_state_partition();
    test_radio_rebuffer();
    test_starvation_retirement();
    test_rx_retirement_ledger();
    test_admission_wake_and_dispatch_delay();
    test_dispatch_clock_crosses_deadline();
    test_unconfirmed_retirement();
    test_fault_receive_ownership();
    test_fault_rearm();
    test_explicit_policy_and_pending_start();
    test_format(); test_lifecycle(); test_stop_acceptance_boundary(); test_ownership(); test_receive(); test_media();
    puts("PASS host-only: PCM vectors; lifecycle + 1000 cycles; credit/ownership; stop timeout; ISR ingress; stale/reorder/wrap; reassembly; clock error");
    return 0;
}
