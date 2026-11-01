#include "service_channel_stubs.h"
int main(void)
{
    static ws63_service_channel s;audio_as_owner o;
    setup(&s,&o,0,1);method(&o,2,0);assert(o.queued && !s.ready && !sends);
    send_result=AUDIO_E_NO_CREDIT;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !sends);
    send_result=AUDIO_OK;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && sends==1 && !opens);
    assert(sent.set_id==2 && sent.group_id==3 && sent.group_interval==80 && sent.first_period_us==10000);
    assert(ws63_service_channel_event(&s,99,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_E_STALE && !s.acked);
    assert(ws63_service_channel_event(&s,1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==1 && !o.associated && !tx_opens);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3 && s.tx_open && s.rx.initialized && tx_opens==1);
    ws63_native_rx input={.generation=1,.handle=3};native_rx(&input,native_user);assert(s.prestart_rx==1 && !delivered);
    input.generation=99;native_rx(&input,native_user);input.generation=1;
    s.rx_epoch=1;native_rx(&input,native_user);s.rx_epoch=0;
    s.fault=AUDIO_E_DATA;native_rx(&input,native_user);s.fault=AUDIO_OK;
    assert(s.rx_seen==4 && s.prestart_rx==1 && s.rx_foreign==1 && s.rx_stopped==1 && s.rx_faulted==1);
    assert(!s.rx_pushed && !s.rx_push_failed && !delivered);
    method(&o,5,0);assert(o.ap[0].present==7);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && closes==1 && s.native.owned && !tx_closes);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !s.native.owned && !s.tx_open && !s.rx.initialized && !o.ap[0].present && !o.associated);
    assert(s.tx_final_valid && s.tx_final.submitted==7 && s.tx_final.collected==7 && s.tx_final.free==2);
    /* The same parent can start a fresh channel after clean release. The
     * native owner must receive a new epoch, not stale received/ACK flags. */
    for(unsigned i=0;i<2;i++)o.ap[i]=s.work.ap[i];
    uint32_t epoch=s.native.epoch;observed=retired=0;method(&o,2,0);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.acked && !s.received);
    assert(ws63_service_channel_event(&s,1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.epoch>epoch && !s.native.native_retired);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3 && !s.tx_final_valid);
    method(&o,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT);
    assert(o.inflight && o.associated==3 && s.tx_open && s.rx.initialized && o.ap[0].present==7);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && o.inflight && s.needs_parent_close);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated);
    assert(o.ap[0].present==7 && o.channel_fault==AUDIO_E_TIMEOUT);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* T copies an actual indication arriving after acceptance but before take. */
    setup(&s,&o,1,2);method(&o,2,0);audio_iob_wire w=sent;
    assert(ws63_service_channel_event(&s,2,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !o.associated);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.associated==3);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !o.associated && o.channel_fault==AUDIO_OK && o.ap[0].present==7);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Queue time belongs to the accepted operation, not its first poll. */
    setup(&s,&o,0,3);method(&o,2,0);unsigned before=sends;now+=2000000;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT && s.needs_parent_close && sends==before && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* TX allocation failure retains native ownership until actual destruction. */
    setup(&s,&o,0,4);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,4,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;tx_result=AUDIO_E_RESOURCE;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && s.native.owned && !o.associated && o.inflight);
    parent_alive=0;retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_RESOURCE && !s.native.owned && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Wrong profile cannot construct even after a valid-looking indication. */
    setup(&s,&o,1,5);method(&o,2,0);w=sent;w.first_period_us=20000;before=opens;
    assert(ws63_service_channel_event(&s,5,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    reject_result=AUDIO_E_NO_CREDIT;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==before && !o.associated && !rejects && !s.needs_parent_close);
    reject_result=AUDIO_OK;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && rejects==1 && s.reject_sent && o.inflight);
    assert(ws63_service_channel_event(&s,5,WS63_LLCP_TX_ACK,3,NULL,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.needs_parent_close && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_UNSUPPORTED && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Cancellation while native admission is BUSY must not construct later. */
    setup(&s,&o,0,7);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,7,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    construct_blocked=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.state==WS63_CHANNEL_OPENING && !s.native.owned);
    now+=2000000;construct_blocked=0;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.native.stop_requested && !s.native.owned && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !s.native.owned);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* Rejection backpressure expires against the accepted OPEN deadline. */
    setup(&s,&o,1,8);method(&o,2,0);w=sent;w.first_period_us=20000;
    assert(ws63_service_channel_event(&s,8,WS63_LLCP_RX,34,&w,AUDIO_OK)==AUDIO_OK);
    reject_result=AUDIO_E_NO_CREDIT;before=rejects;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && !s.needs_parent_close);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.needs_parent_close && rejects==before);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_UNSUPPORTED && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    setup(&s,&o,0,6);o.ap[0].format=audio_pcm_16k(20000);method(&o,2,12);assert(!o.queued);
    irq=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_CONTEXT);irq=0;tid=16;assert(ws63_service_channel_poll(&s)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    /* STOP timeout cannot free an in-flight TX, clear its association or turn
     * a late native return into successful STOP. Retire on parent loss only. */
    setup(&s,&o,0,9);method(&o,2,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,9,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    audio_callbacks cb={.receive=receive,.sent=sent_pcm};
    assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
    uint8_t start[3]={3,1,2},answer[6];uint16_t length=sizeof(answer);
    assert(!audio_as_owner_method(&o,9,17,0,start,3,answer,&length));
    assert(ws63_service_channel_poll(&s)==AUDIO_OK && o.streaming==2);
    s.tx_startup_count=4;
    assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK && o.streaming==3 && !s.tx_startup_count);
    uint8_t pcm[320]={0};
    for(unsigned i=1;i<=6;i++) {
        assert(ws63_service_channel_submit(&s,1,i,pcm,320,now+10000)==AUDIO_OK);
        tx_done=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(s.tx_startup_count==(i<4?i:4));
    }
    for(unsigned i=0;i<4;i++)assert(s.tx_startup[i].ticket==i+1 && s.tx_startup[i].generation==9 &&
        s.tx_startup[i].result==AUDIO_E_TIMEOUT && !s.tx_startup[i].raw_valid);
    assert(ws63_service_channel_source_start(&s,2)==AUDIO_E_STALE && s.tx_startup_count==4);
    assert(ws63_service_channel_submit(&s,1,7,pcm,320,now+10000)==AUDIO_OK);
    /* Modeled two-fragment partial SDU: cancellation must survive subsequent
     * TX STOP timeout/parent retirement without being counted twice. */
    assert(audio_periodic_stop(&s.rx)==AUDIO_OK);
    assert(audio_periodic_init(&s.rx,(audio_stream_handle){1,2},640,327,&cb)==AUDIO_OK);
    uint8_t part[327]={0};
    assert(audio_periodic_push(&s.rx,1,0,part,sizeof(part),now,now+20000)==AUDIO_OK);
    assert(s.rx.stats.used==1 && s.rx_epoch_active);
    method(&o,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(s.rx_totals.epochs==1 && s.rx_totals.accepted==1 && s.rx_totals.cancelled==1 && !s.rx_totals.delivered && !s.rx_epoch_active);
    now+=2000000;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.fault==AUDIO_E_TIMEOUT);
    assert(o.inflight && o.associated==3 && o.streaming==3 && tx_live && tx_inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    retired=1;tx_done=1;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_TIMEOUT && !o.inflight && !o.associated && !o.streaming);
    assert(o.completed_result==AUDIO_E_TIMEOUT && !tx_live && !s.rx.initialized);
    assert(s.rx_totals.epochs==1 && s.rx_totals.cancelled==1 && s.rx_totals.high_water==1);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    puts("Service consumer boundary models: real owner state, mocked native radio; no hardware claim");return 0;
}
