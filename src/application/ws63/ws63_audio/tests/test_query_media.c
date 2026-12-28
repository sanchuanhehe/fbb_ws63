/* Actual incoming SSAP, AP owner, channel, secure follower and public core.
 * Catalog, reverse transport, security and native radio are the boundaries of
 * this model. The synthetic indication below exercises the channel owner only.
 * It does not test vendor OPEN translation, encryption or either board. */
#include <stdio.h>
#include "audio_service_catalog.h"
#include "audio_service_properties.h"
#include "audio_internal.h"
#include "ws63_platform.h"
#define main retained_session_channel_models
#include "test_session_channel.c"
#undef main

static audio_context *core;
static audio_result security=AUDIO_OK;
static unsigned started,stopped,released,formal,consumed,tx_retired,start_cancelled;
static uint8_t remote_sink=2,expected[320];
static uint16_t sequence;

audio_result ws63_native_iob_rx_stamp_read(uint16_t handle,uint32_t generation,
    ws63_rx_stamp_stats *out,unsigned index,ws63_iob_rx_phase *row)
{ (void)handle;(void)generation;(void)out;(void)index;(void)row;return AUDIO_E_UNSUPPORTED; }

audio_result ws63_native_iob_rx_boundary_read(uint16_t handle,uint32_t generation,ws63_rx_boundary *out)
{ (void)handle;(void)generation;(void)out;return AUDIO_E_UNSUPPORTED; }

audio_result audio_service_catalog_local_method(uint16_t l,uint32_t g,uint16_t *out)
{
    assert(l==4 && g==1);
    *out=17;return AUDIO_OK;
}
audio_result audio_service_properties_peer_sink(uint16_t l,uint32_t g,uint8_t media,
    audio_service_sink_identity *out)
{
    assert(l==4 && g==1 && media==29);
    *out=(audio_service_sink_identity){.handle=26,.group=2,.ap=remote_sink};return AUDIO_OK;
}
audio_result ws63_parent_crypto_ready(uint16_t acb,uint32_t generation)
{
    assert(!irq && !acb && generation==1);
    return security;
}
audio_result ws63_parent_crypto_reserve_iob(uint16_t acb,uint32_t generation,
    uint32_t transaction,uint32_t proposed,uint32_t *id)
{
    assert(!irq && !acb && generation==1 && transaction && proposed==0x123456);
    *id=proposed;return security;
}
audio_result ws63_native_channel_open_secure(ws63_native_channel *c,uint32_t epoch,
    const audio_iob_wire *wire,const ws63_iob_parent *p)
{
    assert(security==AUDIO_OK && p->reference.role==1);
    audio_result r=ws63_native_channel_open(c,epoch,wire,p);
    if(r==AUDIO_OK)c->crypto_epoch=1;
    return r;
}
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *wire,const ws63_iob_parent *p,
    uint64_t at,uint32_t epoch,ws63_native_iob_start_plan *plan)
{
    (void)wire;(void)p;(void)at;(void)epoch;(void)plan;
    assert(0 && "T cannot originate an OPEN proposal");return AUDIO_E_STATE;
}
void ws63_native_work_notify_submission(void) { assert(!irq && !parent_locks); }
static void event(void *u,const audio_event *e)
{
    (void)u;assert(!irq && !parent_locks);
    if(e->type==AUDIO_EVENT_FAILED && e->operation==AUDIO_START && e->result==AUDIO_E_CANCELLED) {
        assert(e->state==AUDIO_READY && e->generation==core->generation);
        ++start_cancelled;
    }
    if(e->type!=AUDIO_EVENT_COMPLETE || e->result!=AUDIO_OK)return;
    if(e->operation==AUDIO_START)++started;
    if(e->operation==AUDIO_STOP)++stopped;
    if(e->operation==AUDIO_RELEASE)++released;
}
static void received(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!irq && !parent_locks && h.generation==core->generation && h.id==2);
    assert(info->status==AUDIO_RX_VALID && info->length==sizeof(expected));
    assert(!memcmp(p,expected,sizeof(expected)));sequence=info->sequence;++formal;
}
static void sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;assert(!irq && !parent_locks && !missing && due==now && n==sizeof(expected));
#ifdef WS63_AUDIO_QUERY_RESTART
    assert(formal==consumed+1 && seq==sequence && !memcmp(p,expected,n));++consumed;
#else
    assert(formal==1 && seq==sequence && !memcmp(p,expected,n));++consumed;
#endif
}
static void completed(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;assert(!irq && !parent_locks && h.id==1 && ticket);
    /* Fixture reports a failed send. Quiescence must still restore credit. */
    assert(result==AUDIO_E_TIMEOUT);++tx_retired;
}
static void pump(void)
{
    now+=1000;
    audio_result r=audio_service_session_channel_poll();
    assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
    r=audio_ws63_host_poll();
    assert(r==AUDIO_OK || r==AUDIO_E_BUSY);
}

/* PARKED retained ingress, complete SSAP method. A refusal must finish this
 * transaction without reserving the token needed by a later real START. */
static void start_before_association(void)
{
    const uint8_t request[]={0x13,3,17,0,3,1,2};
    const uint8_t refused[]={0x14,3,3,1,2,0x0c};
    const unsigned before=wire_responses;
    const uint32_t epoch=owner.operation_epoch,serial=server.response_serial;
    const int queued=owner.queued,inflight=owner.inflight;
    assert(!owner.associated && !channel.ready && !deferred.active);
    assert(audio_ssap_receive(&server,owner.generation,request,sizeof(request))==AUDIO_OK);
    assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK);
    assert(wire_responses==before+1 && wire_length==sizeof(refused));
    if(memcmp(wire_response,refused,sizeof(refused))) {
        for(unsigned i=0;i<wire_length;i++)fprintf(stderr,"%02x",wire_response[i]);
        fputc('\n',stderr);
        assert(0 && "expected SSAP method response with AS result 0x0c");
    }
    assert(!server.peer_pending && !server.tx_count && server.response_serial==serial);
    assert(!deferred.active && owner.operation_epoch==epoch);
    assert(owner.queued==queued && owner.inflight==inflight && !owner.streaming);
    assert(!peer.pending && !transport_calls && !channel.receiving && !started);
}

static void configure_pair(int fail_reservation,int single_refusal)
{
    audio_ssap_ops ops={.in_task=server_task,.send=server_send,.access=server_access,
        .method=server_method,.complete=server_complete,.fault=server_fault};
    assert(audio_ssap_init(&server,&ops)==AUDIO_OK);
    assert(audio_ssap_open(&server,1,251,1,now/1000u)==AUDIO_OK);
    parent=(ws63_iob_parent){.reference={.generation=1,.role=1,.interval_ticks=80,
        .remote_tick=1000,.observed_us=now,.sequence=1},.duration_88_ticks=8,
        .duration_92_ticks=8,.protection=0xf00,.timeout_native=200};
    assert(audio_service_session_bind_local_source(4,1)==AUDIO_OK);
    audio_as_sle_qos qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,
        .buffer_ms=60,.set_id=0,.group_id=8};
    audio_pcm_format fmt=audio_pcm_16k(10000);
    for(uint8_t ap=1;ap<=2;++ap) {
        uint8_t packet[96]={AUDIO_SSAP_REQ,3,17,0,AUDIO_AS_CONFIGURE,1,ap,0,0};
        size_t used=0;
        assert(audio_as_encode_pcm_configuration(&fmt,&qos,ap==1?1:29,packet+9,
            sizeof(packet)-9,&used)==AUDIO_OK);
        packet[7]=(uint8_t)used;
        if(ap==2 && fail_reservation)reserve_result=AUDIO_E_RESOURCE;
        assert(audio_ssap_receive(&server,1,packet,(uint16_t)(used+9u))==AUDIO_OK);
        assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK);
        if(ap==1) {
            assert(wire_responses==1 && wire_length==6 && !wire_response[5]);
            assert(audio_service_session_bind_remote_source(4,1,29)==AUDIO_OK);
        }
    }
    if(fail_reservation) {
        assert(!response_reserved && !deferred.active && !channel.bound && peer.failed);
        assert(wire_responses==2 && wire_length==6 && wire_response[0]==1 && wire_response[5]==12);
        assert(audio_service_session_configured_pair(4,1,&fmt,&qos)==AUDIO_E_DATA);
        return;
    }
    assert(wire_responses==1 && response_reserved==1 && deferred.active);
    assert(audio_service_session_configured_pair(4,1,&fmt,&qos)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,1)==AUDIO_OK);
    assert(audio_service_session_parent_prepare(7,10000)==AUDIO_OK);
    assert(audio_ws63_host_attach(1,0)==AUDIO_OK);
    assert(audio_ws63_host_ready(1)==AUDIO_OK);
    assert(audio_request(core,AUDIO_DISCOVER,NULL)==AUDIO_OK);
    pump();pump();
    assert(!response_sent && deferred.active && !channel.media_enabled);
    uint8_t open[]={AUDIO_AS_OPEN,2,1,2},reply[12];uint16_t n=sizeof(reply);
    assert(audio_service_session_method(17,0,open,sizeof(open),reply,&n)==12 && !owner.queued);
    assert(audio_request(core,AUDIO_CONFIGURE,&fmt)==AUDIO_OK);
    pump();pump();
    assert(channel.media_enabled && !response_sent && deferred.active);
    assert(audio_get_state(core)==AUDIO_CONFIGURED && !transport_calls);
    assert(audio_request(core,AUDIO_ENABLE,NULL)==AUDIO_OK);
    pump();
    assert(response_sent==1 && !deferred.active && final_length==4);
    assert(!memcmp(final_response,(const uint8_t[]){AUDIO_AS_CONFIGURE,1,2,0},4));
    server_flush();
    if(!single_refusal)start_before_association();
    n=sizeof(reply);
    assert(!audio_service_session_method(17,0,open,sizeof(open),reply,&n));
    assert(n==6 && owner.queued && !reply[3] && !reply[5] && !owner.associated);
    assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_E_STATE);
    audio_iob_wire proposal;
    assert(audio_ws63_pcm_proposal(owner.ap,0,0x123456,2620,&proposal)==AUDIO_OK);
    assert(audio_service_session_channel_event(1,WS63_LLCP_RX,AUDIO_IOB_ESTABLISH,&proposal,AUDIO_OK)==AUDIO_OK);
    pump();
    assert(!channel.ready && !owner.associated && !transport_calls);
    start_before_association();
    const uint8_t start[]={3,1,2};
    n=sizeof(reply);
    assert(audio_service_session_method(17,1,start,sizeof(start),reply,&n)==12);
    assert(audio_service_session_method(17,0,start,2,reply,&n)==12);
    assert(audio_service_session_method(17,0,(const uint8_t[]){3,1,1},3,reply,&n)==12);
    assert(audio_service_session_method(18,0,start,sizeof(start),reply,&n)!=0);
    n=3;
    assert(audio_service_session_method(17,0,start,sizeof(start),reply,&n)!=0);
    assert(!deferred.active && !owner.streaming && !transport_calls);
    observed=1;pump();
    assert(audio_get_state(core)==AUDIO_READY && channel.ready && owner.associated==3 && !transport_calls);
    assert(query_start.count==(single_refusal?1u:2u) && !query_start.overflow);
    assert(query_start.stream==core->generation && query_start.associated_at==now);
    for(unsigned i=0;i<query_start.count;i++) {
        const query_start_decision *d=&query_start.row[i];
        assert(d->at && d->at<query_start.associated_at && !d->queued && !d->ready &&
               !d->associated && d->result==12);
    }
}

/* Replay a peer that gave up after two early START refusals. The native
 * owner can finish before the next public poll or remain in progress. */
static void release_before_streaming(const char *mode)
{
    const uint8_t request[]={AUDIO_AS_RELEASE,2,1,1,2,1},reply[]={AUDIO_AS_RELEASE,2,1,0,2,0};
    const uint32_t token=core->token;
    assert(!owner.streaming && !peer.pending && core->pending && core->dispatched);
    server_request(request,sizeof(request));
    assert(deferred.active && deferred.epoch && owner.queued);
    if(!strcmp(mode,"release_expired"))now=core->operation_deadline;
    if(!strcmp(mode,"release_security"))security=AUDIO_E_SECURITY;
    if(!strcmp(mode,"release_stale"))++deferred.token.generation;
    if(!strcmp(mode,"release_epoch"))++deferred.epoch;
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    if(!strcmp(mode,"release_fast")) {
        retired=1;
        assert(audio_service_session_channel_poll()==AUDIO_OK && !deferred.active);
    }
    if(strcmp(mode,"release_fast") && strcmp(mode,"release_wait")) {
        (void)audio_ws63_host_poll();
        assert(audio_get_state(core)==AUDIO_FAULTED && !start_cancelled && !released);
        assert(!transport_calls && !started && !consumed);
        return;
    }
    assert(audio_ws63_host_poll()==AUDIO_OK);
    assert(start_cancelled==1 && !started && !stopped && !released && !core->pending);
    assert(audio_get_state(core)==AUDIO_READY && !channel.transmitting && !channel.receiving);
    assert(audio_backend_complete(core,core->generation,token,AUDIO_OK)==AUDIO_E_STALE);
    if(!retired) {
        pump();assert(deferred.active && owner.associated==3 && !released);
        retired=1;pump();
    }
    assert(!deferred.active && final_length==sizeof(reply) && !memcmp(final_response,reply,sizeof(reply)));
    server_flush();pump();pump();
    assert(released==1 && start_cancelled==1 && !started && !stopped && !formal && !consumed);
    assert(!transport_calls && !peer.pending && !tx_live && !tx_inflight);
    assert(audio_get_state(core)==AUDIO_DISCONNECTED && audio_service_session_channel_released());
    assert(core->stats.credits==2 && !core->stats.tx_used && !core->stats.rx_used);
}

static void start_pair(const char *mode)
{
    const uint8_t start[]={AUDIO_AS_START,1,2},accepted[]={AUDIO_AS_START,1,2,0};
    if(!strcmp(mode,"first")) {
        server_request(start,sizeof(start));pump();
        assert(owner.streaming==2 && response_sent==2 && !transport_calls && !started);
        const query_start_decision *d=&query_start.row[1];
        assert(query_start.count==2 && !query_start.overflow && d->ready && d->associated==3 &&
               d->queued && !d->result && d->at>=query_start.associated_at && d->operation==owner.completed_epoch);
    }
    assert(audio_request(core,AUDIO_START,NULL)==AUDIO_OK);
    pump();
    assert(!transport_calls && !channel.transmitting && !started);
    if(!strncmp(mode,"release_",8) && strcmp(mode,"release_reverse")) {
        release_before_streaming(mode);return;
    }
    if(!strcmp(mode,"missing")) {
        now=core->operation_deadline;(void)audio_ws63_host_poll();
        assert(!started && !transport_calls && audio_get_state(core)==AUDIO_FAULTED);
        return;
    }
    if(strcmp(mode,"first")) {
        pump();assert(!transport_calls);
        server_request(start,sizeof(start));
        assert(deferred.active && !channel.receiving && !transport_calls);
    }
    pump();
    assert(!deferred.active && owner.streaming==2 && channel.receiving && !channel.transmitting);
    if(strcmp(mode,"first")) {
        assert(query_start.row[0].result==12 && query_start.row[1].result==12);
#ifdef WS63_AUDIO_QUERY_RESTART
        assert(query_start.count==3 && !query_start.overflow && query_start.row[2].queued);
#else
        assert(query_start.count==2 && query_start.overflow==1);
#endif
    }
    assert(final_length==4 && !memcmp(final_response,accepted,4));server_flush();
    assert(transport_calls==1 && transport_length==3 && !memcmp(transport,start,2) && transport[2]==remote_sink);
    assert(peer.pending && !started && audio_get_state(core)==AUDIO_READY);
    if(!strcmp(mode,"release_reverse")) {
        const uint8_t release[]={AUDIO_AS_RELEASE,2,1,1,2,1};
        uint8_t reply[12];uint16_t n=sizeof(reply);
        assert(audio_service_session_method(17,0,release,sizeof(release),reply,&n)==12);
        assert(!start_cancelled && peer.pending && !released);
        return;
    }
    if(!strcmp(mode,"stale")) {
        audio_service_session_complete(99,33,AUDIO_OK,0,accepted,sizeof(accepted));
        pump();assert(!peer.done && peer.pending && !started && !channel.transmitting);
    }
    uint8_t response[]={AUDIO_AS_START,1,remote_sink,0};
    if(!strcmp(mode,"reject"))response[3]=12;
    if(!strcmp(mode,"security"))security=AUDIO_E_SECURITY;
    if(!strcmp(mode,"late"))now=core->operation_deadline;
    if(!strcmp(mode,"cancel"))audio_service_session_abort(AUDIO_E_CANCELLED);
    audio_service_session_complete(1,33,AUDIO_OK,0,response,sizeof(response));
    assert(!channel.transmitting && !started);
    if(!strcmp(mode,"reject") || !strcmp(mode,"security") || !strcmp(mode,"late") || !strcmp(mode,"cancel")) {
        (void)audio_ws63_host_poll();
        assert(!channel.transmitting && !started && audio_get_state(core)==AUDIO_FAULTED);
        assert(transport_calls==1);return;
    }
    assert(!strcmp(mode,"normal") || !strcmp(mode,"stale") || !strcmp(mode,"first") || !strcmp(mode,"alternate"));
    pump();
    assert(started==1 && owner.streaming==3 && channel.transmitting && channel.receiving);
    assert(audio_get_state(core)==AUDIO_STREAMING && !peer.pending && transport_calls==1);
}

static void one_frame(void)
{
    audio_stream_handle tx,rx;
    assert(audio_get_streams(core,&tx,&rx)==AUDIO_OK);
    ws63_native_rx frame={.generation=1,.handle=3,.length=320,.metadata_valid=1,
        .status=0x8000,.native_base=100,.stream_epoch=rx_epoch};
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x1001,expected,sizeof(expected))==AUDIO_OK);
    memcpy(frame.payload,expected,sizeof(expected));
    native_rx(&frame,native_user);memset(frame.payload,0,sizeof(expected));
    pump();assert(formal==1 && !consumed);
    uint64_t due;
    assert(audio_backend_next_playout(core,rx.generation,&due)==AUDIO_OK && due>now+1000);
    now=due-1000;pump();assert(consumed==1);
    uint32_t ticket;
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x8002,frame.payload,sizeof(expected))==AUDIO_OK);
    assert(audio_submit(core,tx,frame.payload,sizeof(expected),now,&ticket)==AUDIO_OK);
    assert(audio_ws63_host_flush_submissions()==AUDIO_OK);
    assert(tx_inflight && !tx_retired && core->stats.tx_used==1 && core->stats.credits==1);
}
static void stop_pair(int repeat)
{
    const uint8_t stop[]={AUDIO_AS_STOP,2,1,2},release[]={AUDIO_AS_RELEASE,2,1,1,2,1};
    const uint8_t stopped_reply[]={AUDIO_AS_STOP,2,1,0,2,0};
    const uint8_t released_reply[]={AUDIO_AS_RELEASE,2,1,0,2,0};
    uint8_t reply[12];uint16_t n=sizeof(reply);
    assert(audio_service_session_method(17,0,release,sizeof(release),reply,&n)==12);
    server_request(stop,sizeof(stop));pump();
    assert(deferred.active && !stopped && tx_inflight && !tx_retired);
    tx_done=1;pump();
    assert(final_length==6 && !memcmp(final_response,stopped_reply,6));server_flush();
    pump();pump();
    assert(stopped==1 && audio_get_state(core)==AUDIO_READY && !owner.streaming);
    assert(owner.associated==3 && tx_live && !closes && transport_calls==1 && tx_retired==1);
    assert(core->stats.credits==2 && !core->stats.tx_used && !core->stats.rx_used);
    if(repeat) {
        const uint8_t start[]={AUDIO_AS_START,1,2};
        server_request(start,sizeof(start));pump();
        assert(final_length==4 && final_response[3]==12 && !owner.streaming && rx_epoch==1);
        assert(!channel.transmitting && !channel.receiving && transport_calls==1);server_flush();
    }
    server_request(release,sizeof(release));pump();
    assert(!released && deferred.active && owner.associated==3);
    retired=1;pump();
    assert(final_length==6 && !memcmp(final_response,released_reply,6));server_flush();
    pump();pump();
    assert(released==1 && audio_get_state(core)==AUDIO_DISCONNECTED && transport_calls==1);
    assert(audio_service_session_channel_released() && !tx_live && !peer.pending && !deferred.active);
    assert(!query_fault_output_released && !query_fault_details);
}
static void fault_reports(void)
{
    /* Real Host fault with a submitted frame. The model radio can retire
     * only after the test explicitly signals completion and parent loss. */
    assert(core->stats.credits==1 && tx_inflight && !ledger_reports && !radio_reports);
    assert(audio_backend_fault(core,AUDIO_E_TIMEOUT)==AUDIO_OK);
    (void)audio_ws63_host_poll();
    assert(audio_get_state(core)==AUDIO_FAULTED && !tx_retired);
    audio_service_session_abort(AUDIO_E_TIMEOUT);
    audio_service_session_close();
    assert(owner.active && channel.bound);
    parent_alive=0;tx_done=1;retired=1;
    for(unsigned i=0;i<8 && (channel.bound || !tx_retired);++i) {
        now+=1000;
        (void)audio_service_session_channel_poll();
        (void)audio_ws63_host_poll();
        audio_service_session_close();
    }
    assert(!owner.active && !channel.bound && !channel.native.owned && channel.tx_final_valid);
    assert(channel.fault && tx_retired==1 && core->stats.credits==2 && !tx_live);
    /* Stub close maps all releases to CLOSED. The retained fault exit on
     * the boards uses FAULTED and never a normal channel completion. */
    assert(channel.native.native_retired);
    channel.native.state=WS63_CHANNEL_FAULTED;
    assert(!reported_raw && !radio_reports && !ledger_reports && !query_fault_details);
    assert(audio_service_session_fault_reports_flush(2)==AUDIO_E_STALE);
    assert(audio_service_session_fault_reports_flush(1)==AUDIO_E_BUSY);
    llcp_quiet=ssap_quiet=AUDIO_OK;
    assert(audio_service_session_quiescent(1)==AUDIO_OK);
    assert(fault_retirement_reports==1 && !reported_raw && !radio_reports && !ledger_reports);
    peer_report_quiet=AUDIO_E_BUSY;
    assert(audio_service_session_fault_reports_flush(1)==AUDIO_E_BUSY);
    peer_report_quiet=AUDIO_OK;
    assert(audio_ws63_host_rearm(1)==AUDIO_OK && audio_get_state(core)==AUDIO_DISCONNECTED);
    retained_tx_stats.reserved_buffers=1;
    assert(audio_service_session_fault_reports_flush(1)==AUDIO_E_BUSY);
    retained_tx_stats.reserved_buffers=0;
    irq=1;assert(audio_service_session_fault_reports_flush(1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_fault_reports_flush(1)==AUDIO_E_CONTEXT);tid=15;
    assert(!reported_raw && !radio_reports && !ledger_reports && !query_fault_details);
    const uint64_t parked=now;
    query_fault_stall_us=3218361;
    assert(audio_service_session_fault_reports_flush(1)==AUDIO_OK);
    assert(audio_service_session_fault_reports_flush(1)==AUDIO_OK);
    assert(query_fault_details==1 && now==parked+query_fault_stall_us);
    assert(audio_get_state(core)==AUDIO_DISCONNECTED && core->stats.credits==2 && !core->stats.tx_used);
    peer_report_quiet=AUDIO_E_BUSY;
    assert(audio_service_session_fault_reports_flush(1)==AUDIO_E_BUSY && query_fault_details==1);
    assert(reported_raw && radio_reports==1 && ledger_reports==1 && error_reports==1);
    assert(!normal_reports_released && !reported_details && !saved_map_reports && !stopped && !released);
    assert(channel.fault && channel.native.state==WS63_CHANNEL_FAULTED);
}
#ifdef WS63_AUDIO_QUERY_RESTART
/* Same public core, actual incoming method, deferred SSAP and service owner.
 * The native radio and the other endpoint are still test boundaries. */
static void second_response(void *u,uint32_t g,uint16_t handle,audio_result r,uint8_t error,
    const uint8_t *p,uint16_t length)
{
    (void)u;audio_service_session_complete(g,handle,r,error,p,length);
}
static void second_request(const uint8_t *p,uint16_t n)
{
    assert(audio_ssap_call(&server,33,0,p,n,now/1000u)==AUDIO_OK);
}
static void retained_pair(const char *mode)
{
    const uint8_t start[]={AUDIO_AS_START,1,2},accepted[]={AUDIO_AS_START,1,2,0};
    const uint8_t stop[]={AUDIO_AS_STOP,2,1,2},done[]={AUDIO_AS_STOP,2,1,0,2,0};
    const uint8_t release[]={AUDIO_AS_RELEASE,2,1,1,2,1};
    const int fresh=!strcmp(mode,"fresh");
    if(fresh)start_pair("first");
    else start_pair("normal");
    one_frame();
    const uint32_t g=core->generation,install=channel.native.epoch,old_token=core->token;
    const uint32_t old_ticket=tx_ticket;
    audio_stream_handle old_tx,old_rx;
    assert(audio_get_streams(core,&old_tx,&old_rx)==AUDIO_OK && rx_epoch==1);
    ws63_native_rx frame={.generation=1,.handle=3,.length=320,.metadata_valid=1,
        .status=0x8000,.native_base=101,.stream_epoch=rx_epoch};
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x1001+160,expected,sizeof(expected))==AUDIO_OK);
    memcpy(frame.payload,expected,sizeof(expected));native_rx(&frame,native_user);pump();
    uint64_t tail;
    assert(formal==2 && consumed==1 && audio_backend_next_playout(core,g,&tail)==AUDIO_OK);
    frame.native_base++;
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x1001+320,frame.payload,sizeof(expected))==AUDIO_OK);
    native_rx(&frame,native_user);
    assert(core->stats.rx_used==2);
    rx_drain_pending=1;server_request(stop,sizeof(stop));pump();
    uint8_t reply[8];uint16_t n=sizeof(reply);
    assert(audio_service_session_method(17,0,start,sizeof(start),reply,&n)==12);
    assert(rx_drain_held && tx_inflight && deferred.active && !stopped);
    rx_drain_pending=0;pump();assert(tx_inflight && !rx_drain_held && deferred.active);
    tx_done=1;pump();pump();
    assert(!owner.streaming && tx_retired==1 && deferred.active && !stopped && consumed==1);
    assert(core->stop_status.cancel_before==1 && core->stop_status.eligible==1 && formal==2);
    if(!strcmp(mode,"expired")) {
        now=core->stop_status.drain_deadline_us;
        assert(audio_ws63_host_poll()==AUDIO_OK && core->stop_status.tail_result==AUDIO_E_TIMEOUT);
        assert(audio_service_session_channel_poll()==AUDIO_E_DATA && peer.failed);
        assert(final_response[3]==12 && final_response[5]==12 && transport_calls==1);
        return;
    }
    assert(now<tail);now=tail-1000;pump();pump();
    assert(stopped==1 && deferred.active && consumed==2 && core->state==AUDIO_READY);
    assert(core->stop_status.consumed==1 && !core->stop_status.cancel_after && !core->stop_status.expired);
    assert(core->generation==g+1 && !core->have_playout && !core->stats.tx_used && !core->stats.rx_used &&
           core->stats.credits==2 && owner.associated==3 && channel.stream_generation==g);
    assert(audio_service_session_method(17,0,start,sizeof(start),reply,&n)==12);
    assert(audio_service_session_pcm_bind(g+1,&channel.callbacks)==AUDIO_E_STATE);
    assert(audio_service_session_pcm_bind_context(g+1,&channel.callbacks,core)==AUDIO_E_STALE);
    assert(channel.stream_generation==g);
    if(!strcmp(mode,"install") || !strcmp(mode,"stuck")) {
        if(!strcmp(mode,"install"))++channel.native.epoch;
        else now=channel.deadline_us;
        assert(audio_service_session_channel_poll()==AUDIO_E_DATA && peer.failed);
        assert(final_response[3]==12 && final_response[5]==12 && transport_calls==1);
        return;
    }
    assert(audio_request(core,AUDIO_START,NULL)==AUDIO_OK);
    assert(audio_backend_complete(core,g,old_token,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_backend_complete(core,g+1,old_token,AUDIO_OK)==AUDIO_E_STALE);
    audio_callbacks other=channel.callbacks;other.user=NULL;
    assert(audio_service_session_pcm_bind_context(g+1,&other,core)==AUDIO_E_STALE);
    assert(audio_backend_tx_done(core,g,old_ticket,AUDIO_OK)==AUDIO_E_STALE);
    pump();assert(deferred.active && !channel.receiving && !channel.transmitting);
    if(!strcmp(mode,"security")) {
        secure_result=AUDIO_E_SECURITY;(void)audio_ws63_host_poll();
        assert(core->state==AUDIO_FAULTED && channel.stream_generation==g && started==1 && transport_calls==1);
        return;
    }
    pump();pump();
    assert(!deferred.active && final_length==6 && !memcmp(final_response,done,6));
    assert(channel.stream_generation==g+1 && !channel.receiving && !channel.transmitting && tx_paused);
    server_flush();
    if(strcmp(mode,"release")) {
        if(!strcmp(mode,"replaced")) {
            ++channel.native.epoch;
            assert(audio_service_session_method(17,0,start,sizeof(start),reply,&n)==12);
            assert(!channel.receiving && !deferred.active && transport_calls==1);
            return;
        }
        server_request(start,sizeof(start));pump();
        assert(rx_epoch==2 && channel.receiving && !channel.transmitting && owner.streaming==2);
        assert(query_start.count==3 && query_start.overflow==(unsigned)!fresh);
        if(fresh) {
            assert(query_start.row[0].result==12 && !query_start.row[0].queued &&
                   query_start.row[0].operation==1 && query_start.row[1].operation==2 &&
                   query_start.row[2].operation==4 && query_start.row[2].queued &&
                   !query_start.row[2].result);
        }
        assert(!deferred.active && final_length==4 && !memcmp(final_response,accepted,4));
        assert(!peer.pending && transport_calls==1); /* SSAP still owns the response */
        if(!strcmp(mode,"replay")) {
            audio_service_session_complete(1,33,AUDIO_OK,0,accepted,sizeof(accepted));
            assert(peer.failed && !channel.transmitting && transport_calls==1);
            return;
        }
        server_flush();local_idle_result=AUDIO_E_BUSY;pump();
        assert(!peer.pending && transport_calls==1);
        local_idle_result=AUDIO_OK;
        const uint8_t response[]={AUDIO_SSAP_RSP,3,AUDIO_AS_START,1,2,0};
        server.ops.complete=second_response;transport_hook=second_request;
        /* A queued old response blocks the call; one arriving between enqueue
         * and actual transmission must not complete the new request either. */
        assert(audio_ssap_receive(&server,1,response,sizeof(response))==AUDIO_OK);
        pump();assert(!peer.pending && transport_calls==1);
        assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK && !peer.done);
        pump();assert(peer.pending && transport_calls==2 && !memcmp(transport,start,3));
        assert(server.pending && !server.request_sent);
        assert(audio_ssap_receive(&server,1,response,sizeof(response))==AUDIO_OK);
        assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK && server.request_sent && !peer.done);
        assert(wire_length==7 && wire_response[0]==AUDIO_SSAP_REQ && wire_response[2]==33 &&
               !memcmp(wire_response+4,start,3));
        if(!strcmp(mode,"stale")) {
            audio_service_session_complete(99,33,AUDIO_OK,0,accepted,sizeof(accepted));
            pump();assert(peer.pending && !peer.done && started==1 && !channel.transmitting);
        }
        assert(audio_ssap_receive(&server,1,response,sizeof(response))==AUDIO_OK);
        assert(audio_ssap_poll(&server,now/1000u)==AUDIO_OK && !server.pending && peer.done);
        if(!strcmp(mode,"late")) {
            now=core->operation_deadline;(void)audio_ws63_host_poll();
            assert(core->state==AUDIO_FAULTED && !channel.transmitting && started==1);
            return;
        }
        pump();
        assert(started==2 && owner.streaming==3 && !peer.pending && core->state==AUDIO_STREAMING);
        assert(channel.native.epoch==install && channel.native.handle==3 && channel.generation==1 &&
               channel.rx_started_generation==g+1 && channel.tx_started_generation==g+1 &&
               opens==1 && tx_opens==1 && !closes && !tx_closes && core->stop_status.restarted_us);
        audio_rx_info info={.length=320,.status=AUDIO_RX_VALID,.sequence=102,.time_quality=AUDIO_TIME_LOCAL};
        assert(audio_backend_receive(core,old_rx,frame.payload,&info)==AUDIO_E_STALE);
        uint32_t ticket;
        assert(audio_submit(core,old_tx,frame.payload,320,now,&ticket)==AUDIO_E_STALE);
        native_rx(&frame,native_user);pump();
        assert(formal==2 && channel.stale_media_rx==1 && !core->have_playout);
        frame.stream_epoch=rx_epoch;frame.native_base=123;
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x1005,expected,sizeof(expected))==AUDIO_OK);
        memcpy(frame.payload,expected,sizeof(expected));
        uint64_t anchor=now,due;native_rx(&frame,native_user);pump();
        assert(formal==3 && consumed==2 && sequence==123);
        assert(audio_backend_next_playout(core,g+1,&due)==AUDIO_OK && due==anchor+60000);
        now=due-2000;pump();assert(consumed==2);pump();assert(consumed==3);
        audio_stream_handle tx,rx;
        assert(audio_get_streams(core,&tx,&rx)==AUDIO_OK && tx.generation==g+1 && rx.generation==g+1);
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,0x8006,frame.payload,320)==AUDIO_OK);
        assert(audio_submit(core,tx,frame.payload,320,now,&ticket)==AUDIO_OK);
        assert(audio_ws63_host_flush_submissions()==AUDIO_OK && tx_inflight);
        server_request(stop,sizeof(stop));pump();
        tx_done=1;pump();pump();pump();
        assert(stopped==2 && tx_retired==2 && core->state==AUDIO_READY && !deferred.active);
        assert(final_length==6 && !memcmp(final_response,done,6));server_flush();
        assert(!owner.streaming && !channel.receiving && !channel.transmitting && !closes && owner.associated==3);
        assert(audio_service_session_pcm_bind_context(g+2,&channel.callbacks,core)==AUDIO_E_STALE);
        if(!strcmp(mode,"third")) {
            server_request(start,sizeof(start));pump();
            assert(final_length==4 && final_response[3]==12 && !owner.streaming && rx_epoch==2);
            assert(!channel.receiving && !channel.transmitting && transport_calls==2);server_flush();
        }
    }
    server_request(release,sizeof(release));pump();
    assert(!released && deferred.active);
    retired=1;pump();server_flush();pump();pump();
    assert(released==1 && start_cancelled==(unsigned)!strcmp(mode,"release"));
    assert(audio_get_state(core)==AUDIO_DISCONNECTED && audio_service_session_channel_released());
    assert(core->stats.credits==2 && !core->stats.tx_used && !core->stats.rx_used);
    assert(!tx_live && !peer.pending && !deferred.active && !rx_drain_held && !drain_held);
}
#endif
int main(int argc,char **argv)
{
    assert(argc==2);
    if(!strcmp(argv[1],"alternate"))remote_sink=42;
    audio_callbacks cb={.event=event,.receive=received,.consume=sink,.sent=completed};
    assert(audio_ws63_init(&cb,&core)==AUDIO_OK);
    int no_slot=!strcmp(argv[1],"reservation");
    configure_pair(no_slot,!strcmp(argv[1],"first") || !strcmp(argv[1],"fresh"));
    if(no_slot)return 0;
#ifdef WS63_AUDIO_QUERY_RESTART
    retained_pair(argv[1]);return 0;
#endif
    if(!strcmp(argv[1],"fault_reports")) {
        start_pair("normal");one_frame();fault_reports();return 0;
    }
    int repeat=!strcmp(argv[1],"single_repeat");
    start_pair(repeat?"normal":argv[1]);
    if(started){one_frame();stop_pair(repeat);}
    return 0;
}
