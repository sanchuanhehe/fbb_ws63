/* Actual coordinator + service owner/channel + periodic BODY + public core.
 * Native device, peer response, clock and retirement remain explicit fixtures. */
#define WS63_TEST_CUSTOM_BODY_WINDOW 1
#define WS63_TEST_SESSION_OUTPUT 1
#define main retained_service_channel_main
#include "test_session_channel.c"
#undef main
#include "audio_internal.h"
#include "audio_session_backend.h"
#include "ws63_control_journal.h"
#include <stdlib.h>
static audio_context session_core;
static audio_session_backend session_backend;
int test_session_stream_active(void) {return session_core.state==AUDIO_STREAMING || session_core.state==AUDIO_STOPPING;}
static unsigned role,peer_stop,formal_count,sink_count,sent_count,event_count,rejected_starts,stale_responses;
static uint64_t group=5,group_begin=1020000,complete_at,consume_at;
static uint16_t expected_sequence;
static uint8_t business[320],body[323];
static unsigned peer_pending_op,peer_wait,peer_start_tries,open_indicated;
static uint8_t peer_request[160];static uint16_t peer_request_length;
static uintptr_t core_lock(void *u) {(void)u;return osal_irq_lock();}
static void core_unlock(void *u,uintptr_t k) {(void)u;osal_irq_restore((unsigned)k);}
static uint64_t core_clock(void *u) {(void)u;return now;}
static int core_irq(void *u) {(void)u;return irq;}
static void app_event(void *u,const audio_event *e)
{
    (void)u;assert(!irq && !parent_locks && e->result==AUDIO_OK);
    if(e->type==AUDIO_EVENT_COMPLETE){++event_count;assert(ws63_control_journal_event(1,e)==AUDIO_OK);}
}
static void app_formal(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!irq && !parent_locks && h.generation==session_core.generation && h.id==2 &&
        i->status==AUDIO_RX_VALID && i->length==320 && i->sequence==expected_sequence &&
        !i->reference_us && i->time_quality==AUDIO_TIME_LOCAL &&
        i->delivery.version==2 && i->delivery.completion_valid && i->delivery.complete_before_us==complete_at &&
        i->delivery.complete_after_us==complete_at && !memcmp(p,business,320));++formal_count;
}
static void app_sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;assert(!irq && !parent_locks && !missing && n==320 && seq==expected_sequence &&
        due==consume_at && now==due && !memcmp(p,business,320));++sink_count;
}
static void app_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result r)
{(void)u;assert(!irq && !parent_locks && h.generation==session_core.generation && ticket && r==AUDIO_E_TX_UNCONFIRMED);++sent_count;}
static audio_result core_transmit(void *u,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    uint64_t generated=0;assert(audio_backend_tx_origin(&session_core,g,ticket,&generated)==AUDIO_OK);
    return audio_session_backend_transmit_origin(u,g,ticket,p,n,generated,deadline);
}
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t g,ws63_native_tx_group_reference *out)
{assert(h==3 && g==1 && !tx_paused);*out=(ws63_native_tx_group_reference){group,now-5000,80};return AUDIO_OK;}
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *w)
{(void)h;(void)g;(void)ticket;(void)p;(void)n;(void)stream;(void)generated;(void)deadline;(void)w;assert(0);return AUDIO_E_STATE;}
audio_result ws63_native_tx_submit_input_window(uint16_t h,uint32_t g,const ws63_native_tx_input *p,
    uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_pair_window *w)
{
    assert(!irq && !parent_locks && p && w && p->prefix_length==3 && p->length==323 &&
        !p->prefix[0] && p->prefix[1]==10 && !p->prefix[2] && w->target.counter==group &&
        w->received_before_us==now && w->received_after_us==now && !memcmp(p->data,business,320));
    audio_result r=ws63_native_tx_submit_origin(h,g,p->ticket,p->data,320,stream,generated,deadline);
    if(r==AUDIO_OK){memcpy(body,p->prefix,3);memcpy(body+3,p->data,320);}return r;
}
audio_result ws63_native_work_wake_read(unsigned i,ws63_native_work_wake_stats *s,ws63_native_work_wake_sample *row)
{(void)i;(void)s;(void)row;return AUDIO_E_STATE;}
audio_result ws63_native_deadline_quiescent(void) {return AUDIO_OK;} /* no native timer in this model */
static void capture_clock(void)
{
    const uint64_t wrap=((uint64_t)AUDIO_RADIO_MASK+1u)*125u;
    uint64_t remote=((uint64_t)(channel.native.wire.instant+400u)*125u+now+wrap-group_begin)%wrap;
    uint32_t tick=(channel.native.wire.instant+400u)&AUDIO_RADIO_MASK;
    rx_task_result=AUDIO_OK;rx_task_sample=(audio_radio_task_sample){
        .reference={.generation=1,.sequence=8,.remote_tick=tick,.local_tick=tick,.interval_ticks=80,.observed_us=now-1u,.role=(uint8_t)role},
        .local_tick=(uint32_t)(remote/125u),.remote={(uint32_t)(remote/125u),0},.before_us=now,.after_us=now};
}
static void peer_call(const uint8_t *p,uint16_t n)
{
    assert(peer.issuing && peer.pending && !peer.done);
    const uint8_t obsolete[]={3,1,2,0};
    audio_service_session_complete(99,33,AUDIO_OK,0,obsolete,sizeof(obsolete));
    assert(!peer.done && !peer.failed);++stale_responses;
    assert(!peer_pending_op && n && n<=sizeof(peer_request));peer_pending_op=p[0];peer_wait=0;
    memcpy(peer_request,p,n);peer_request_length=n;
}
static void peer_step(void)
{
    if(!peer_pending_op)return;
    if(peer_pending_op==AUDIO_AS_START)assert(session_core.state!=AUDIO_STREAMING && session_backend.active);
    if(++peer_wait<2)return;
    uint8_t response[6]={0};uint16_t n=6;response[0]=(uint8_t)peer_pending_op;
    if(peer_pending_op==AUDIO_AS_START) {
        n=4;response[1]=1;response[2]=peer_request[2];
        if(!peer_start_tries++) {response[3]=12;++rejected_starts;}
        else {
            if(!(owner.streaming&2u)) {server_request(peer_request,peer_request_length);return;}
            if(deferred.active)return;
        }
    } else {
        assert(peer_request[1]==2);response[1]=2;response[2]=peer_request[2];
        size_t second=peer_pending_op==AUDIO_AS_CONFIGURE?5u+peer_request[3]+((size_t)peer_request[4]<<8):
            peer_pending_op==AUDIO_AS_RELEASE?4u:3u;
        assert(second<peer_request_length);response[4]=peer_request[second];
    }
    audio_service_session_complete(1,33,AUDIO_OK,0,response,n);
    if(peer_pending_op==AUDIO_AS_RELEASE)retired=1; /* actual native retirement boundary is modeled */
    peer_pending_op=0;
}
static void pump(void)
{
    if(role && !open_indicated && owner.queued && owner.request.opcode==AUDIO_AS_OPEN) {
        audio_iob_wire proposal;assert(audio_ws63_pcm_proposal(owner.ap,0,0x123456,
            parent.reference.remote_tick+WS63_AUDIO_IOB_OPEN_LEAD_EVENTS*80u+20u,&proposal)==AUDIO_OK);
        assert(audio_service_session_channel_event(1,WS63_LLCP_RX,AUDIO_IOB_ESTABLISH,&proposal,AUDIO_OK)==AUDIO_OK);open_indicated=1;
    }
    audio_result r=audio_service_session_channel_poll();assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
    if(!role && channel.sent && !channel.acked)
        assert(audio_service_session_channel_event(1,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
    if(channel.native.owned)observed=1;
    if(response_sent>wire_responses)server_flush();
    peer_step();
    r=audio_session_backend_poll(&session_backend);assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
    assert(audio_poll(&session_core)==AUDIO_OK && !session_backend.fault && !session_core.backend_fault);
}
static void operation(audio_operation op,audio_state target)
{
    audio_pcm_format f=audio_pcm_16k(10000);
    assert(audio_request(&session_core,op,op==AUDIO_CONFIGURE?&f:NULL)==AUDIO_OK);
    for(unsigned i=0;session_core.state!=target && i<50;i++){pump();++now;}
    assert(session_core.state==target && !session_backend.active);
}
int main(int argc,char **argv)
{
    assert(argc==3);peer_stop=(unsigned)strtoul(argv[2],NULL,10);assert(peer_stop<2);role=(unsigned)strtoul(argv[1],NULL,10);assert(role<2);now=1000000;
    parent=(ws63_iob_parent){.timeout_native=200,.duration_88_ticks=8,.duration_92_ticks=8,
        .reference={.generation=1,.role=(uint8_t)role,.interval_ticks=80,.remote_tick=1000,.observed_us=now}};
    audio_ssap_ops ssap={.in_task=server_task,.send=server_send,.access=server_access,.method=server_method,.complete=server_complete,.fault=server_fault};
    assert(audio_ssap_init(&server,&ssap)==AUDIO_OK && audio_ssap_open(&server,1,251,1,now/1000u)==AUDIO_OK);
    assert(audio_service_session_bind(4,1,9)==AUDIO_OK && audio_service_session_channel_bind(0,(uint8_t)role)==AUDIO_OK);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);transport_hook=peer_call;
    const audio_backend backend={.user=&session_backend,.capabilities=(AUDIO_BACKEND_REQUIRED&~AUDIO_BACKEND_SECURITY)|AUDIO_BACKEND_PLAINTEXT_EXPERIMENT|AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT,
        .tx_credits=2,.lock=core_lock,.unlock=core_unlock,.in_isr=core_irq,.now_us=core_clock,
        .request=audio_session_backend_request,.transmit=core_transmit};
    const audio_callbacks cb={.event=app_event,.receive=app_formal,.consume=app_sink,.sent=app_sent};
    assert(audio_core_init(&session_core,&backend,&cb)==AUDIO_OK && audio_session_backend_attach(&session_backend,&session_core,(uint8_t)role,1)==AUDIO_OK);
    assert(ws63_control_journal_begin(&session_core,1,1)==AUDIO_OK);
    operation(AUDIO_DISCOVER,AUDIO_DISCOVERED);operation(AUDIO_CONFIGURE,AUDIO_CONFIGURED);operation(AUDIO_ENABLE,AUDIO_READY);
    unsigned path_opens=tx_opens;assert(path_opens==1 && channel.ready && owner.associated==3);
    ws63_native_rx old_packet={0};audio_stream_handle old_tx={0};
    for(unsigned cycle=0;cycle<2;cycle++) {
        now=group_begin+(group-5u)*10000u-10000u;capture_clock();operation(AUDIO_START,AUDIO_STREAMING);
        assert(owner.streaming==3 && channel.receiving && channel.transmitting && tx_opens==path_opens);
        expected_sequence=(uint16_t)group;
        if(cycle) {
            unsigned stale=channel.stale_media_rx;native_rx(&old_packet,native_user);
            assert(channel.stale_media_rx==stale+1u && formal_count==cycle && !session_core.stats.rx_used);
            uint32_t rejected=0;assert(audio_submit(&session_core,old_tx,business,320,now,&rejected)==AUDIO_E_STALE);
        }
        uint64_t origin=0,producer=0;assert(audio_service_session_pcm_source_origin(session_core.generation,&origin,&producer)==AUDIO_OK);
        now=origin+1000u;capture_clock();
        assert(audio_pcm_generate_frame(&session_core.format,AUDIO_PCM_RAMP,0,
            (role?0x8002u:0x1001u)+cycle*160u,business,sizeof(business))==AUDIO_OK);
        audio_stream_handle tx,rx;assert(audio_get_streams(&session_core,&tx,&rx)==AUDIO_OK);uint32_t ticket=0;
        assert(audio_submit(&session_core,tx,business,320,now,&ticket)==AUDIO_OK);pump();
        assert(tx_inflight && session_core.stats.credits==1 && !memcmp(body+3,business,320));
        complete_at=group_begin+(group-5u)*10000u+5750u;now=complete_at;capture_clock();
        ws63_native_rx packet={.generation=1,.handle=3,.stream_epoch=rx_epoch,.metadata_valid=1,.status=0x8000,.length=323,
            .native_base=group,.native_event=(uint16_t)group,.group_counter=(uint16_t)group};memcpy(packet.payload,body,323);
        native_rx(&packet,native_user);old_packet=packet;old_tx=tx;assert(formal_count==cycle);
        uint64_t delivery=0;assert(audio_service_session_pcm_next_delivery(session_core.generation,&delivery)==AUDIO_OK && delivery>now);
        now=delivery;capture_clock();pump();assert(formal_count==cycle+1u && sink_count==cycle);
        consume_at=complete_at+60000u;assert(session_core.next_playout==consume_at);
        if(peer_stop) {const uint8_t stop[]={4,2,1,2};server_request(stop,sizeof(stop));}
        else assert(audio_request(&session_core,AUDIO_STOP,NULL)==AUDIO_OK);
        pump();
        assert(session_core.state==AUDIO_STOPPING && owner.associated==3 && tx_inflight && channel.ready);
        test_returns[0]=(ws63_native_tx_result){.generation=1,.source_generation=session_core.generation,.ticket=ticket,.length=323,
            .result=AUDIO_E_TX_UNCONFIRMED,.wire_counter=group,.targeted=1,.target_wire_counter=group,.generated_valid=1};
        test_return_count=1;test_return_cursor=0;tx_inflight=0;
        for(unsigned i=0;session_backend.active && i<20;i++){pump();++now;}
        assert(!session_backend.active && session_core.state==AUDIO_STOPPING && session_core.stats.credits==2 && sent_count==cycle+1u);
        now=consume_at;capture_clock();pump();assert(session_core.state==AUDIO_READY && sink_count==cycle+1u &&
            owner.associated==3 && channel.ready && tx_live && tx_paused && tx_opens==path_opens);
        group+=10;
    }
    operation(AUDIO_RELEASE,AUDIO_DISCONNECTED);
    assert(session_backend.released && !owner.associated && !owner.ap[0].present && !owner.ap[1].present &&
        !channel.ready && !tx_live && !channel.native.owned && !channel.rx.stats.used &&
        ws63_service_tx_quiet(&channel.tx_sdus)==AUDIO_OK && !session_core.stats.tx_used && !session_core.stats.rx_used &&
        session_core.stats.credits==2 && !session_core.stats.zero_filled && !session_core.stats.rx_cancel_after &&
        !session_core.stats.callback_in_isr && !session_core.stats.rx_duplicate && stale_responses==transport_calls && rejected_starts==1 && event_count==8 && formal_count==sink_count && sent_count==2);
    assert(!model_session_stream_output);
    audio_service_session_close();assert(!owner.active && !channel.bound);
    assert(audio_ssap_close(&server)==AUDIO_OK && audio_ssap_poll(&server,now/1000u)==AUDIO_OK);
    assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY); /* SSAP and parent still referenced */
    ssap_quiet=AUDIO_OK;assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY);
    parent_report_quiet=AUDIO_OK;
    audio_result flushed=AUDIO_E_BUSY;
    for(unsigned i=0;flushed==AUDIO_E_BUSY && i<WS63_CONTROL_JOURNAL_CAPACITY+2u;i++)flushed=ws63_control_journal_flush(1);
    assert(flushed==AUDIO_OK);
    printf("BODY_SESSION_COMPOSITION role=%u peer_STOP=%u formal=%u consumed=%u unconfirmed=%u events=%u rejected_START=%u path_opens=%u; actual backend/service/SSAPserver/channel/core, peer/native/clock/retirement fixtures; no hardware or RF proof\n",
        role,peer_stop,formal_count,sink_count,sent_count,event_count,rejected_starts,path_opens);
    return 0;
}
