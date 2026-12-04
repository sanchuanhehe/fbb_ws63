/* Actual service channel, owner, SDU codec and reassembly. Native device,
 * clocks/transport/retirement are fixtures, never RF/negotiation evidence. */
#include "service_channel_stubs.h"
#include "audio_internal.h"
#include "audio_ws63_profile.h"
#include "audio_iob_service.h"
static unsigned received_frames;
static uint8_t pcm[320];
int osal_printk(const char *format,...)
{assert(!irq && tid==15 && strstr(format,"BODY_TRANSPORT"));return 0;}
static void body_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!irq && tid==15 && h.id==2 && i->status==AUDIO_RX_VALID && i->length==320 &&
        i->sequence==1000 && !i->reference_us && !i->delivery.version && !memcmp(p,pcm,320));++received_frames;
}
/* Close the previously separate actual-channel and actual-core seams. The
 * native ingress/retirement/control/clock below remain declared fixtures. */
static audio_context formal_core;
static ws63_service_channel formal_channel;
static audio_as_owner formal_owner;
static unsigned formal_locked,formal_rx,formal_sink,formal_sent,formal_role;
static uint32_t formal_generation,stop_generation,stop_token;
static uint16_t formal_first;
static uint64_t formal_due;
static audio_rx_info formal_info;
static uintptr_t formal_lock(void *u) { (void)u;assert(!formal_locked);formal_locked=1;return 0; }
static void formal_unlock(void *u,uintptr_t k) { (void)u;(void)k;assert(formal_locked);formal_locked=0; }
static int formal_irq(void *u) { (void)u;return irq; }
static uint64_t formal_time(void *u) { (void)u;return now; }
static uint8_t formal_byte(uint16_t sequence,unsigned i)
{ return (uint8_t)((uint32_t)sequence*19u+i*37u+formal_role*91u+formal_generation*23u); }
static void formal_check(const uint8_t *p,uint16_t sequence)
{ for(unsigned i=0;i<320;i++)assert(p[i]==formal_byte(sequence,i)); }
static void formal_received(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!formal_locked && !irq && tid==15 && h.id==2 && h.generation==formal_generation &&
        i->status==AUDIO_RX_VALID && i->length==320 && i->sequence==(uint16_t)(formal_first+formal_rx) &&
        !i->reference_us && !i->delivery.version);
    formal_check(p,i->sequence);formal_info=*i;++formal_rx;
}
static void formal_consumed(void *u,const uint8_t *p,uint16_t n,uint16_t sequence,uint64_t due,int missing)
{
    (void)u;assert(!formal_locked && !irq && tid==15 && n==320 && !missing &&
        sequence==(uint16_t)(formal_first+formal_sink) && due==formal_due+formal_sink*10000u && due<=now);
    formal_check(p,sequence);++formal_sink;
}
static void formal_completed(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;assert(!formal_locked && !irq && h.generation==formal_generation && ticket && result==AUDIO_E_TX_UNCONFIRMED);
    ++formal_sent;
}
static void formal_media_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{ (void)u;assert(!formal_locked && !irq);assert(audio_backend_receive(&formal_core,h,p,i)==AUDIO_OK); }
static void formal_media_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{ (void)u;assert(!formal_locked && !irq);assert(audio_backend_tx_done(&formal_core,h.generation,ticket,result)==AUDIO_OK); }
static audio_result formal_transmit(void *u,uint32_t generation,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    (void)u;uint64_t generated=0;assert(!formal_locked && !irq);
    assert(audio_backend_tx_origin(&formal_core,generation,ticket,&generated)==AUDIO_OK);
    return ws63_service_channel_submit_origin(&formal_channel,generation,ticket,p,n,generated,deadline);
}
static audio_result formal_request(void *u,audio_operation op,uint32_t generation,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)f;assert(!formal_locked && !irq);
    if(op==AUDIO_START) {
        const audio_callbacks cb={.receive=formal_media_rx,.sent=formal_media_sent};
        assert(ws63_service_channel_media_context(&formal_channel,generation,&cb,&formal_core)==AUDIO_OK);
        uint8_t req[]={3,1,2},answer[6];uint16_t length=sizeof(answer);
        assert(!audio_as_owner_method(&formal_owner,formal_owner.generation,17,0,req,sizeof(req),answer,&length) && !answer[3]);
        assert(ws63_service_channel_poll(&formal_channel)==AUDIO_OK);
        assert(ws63_service_channel_source_start(&formal_channel,generation)==AUDIO_OK);
    } else if(op==AUDIO_STOP) {
        method(&formal_owner,AUDIO_AS_STOP,0);stop_generation=generation;stop_token=token;
        return AUDIO_OK; /* actual native retirement is deliberately delayed */
    } else if(op==AUDIO_RELEASE)assert(!formal_channel.ready && !tx_live);
    assert(audio_backend_complete(&formal_core,generation,token,AUDIO_OK)==AUDIO_OK);return AUDIO_OK;
}
static void formal_restart(uint8_t role)
{
    formal_role=role;now=1000000;formal_sent=0;formal_locked=0;stop_generation=stop_token=0;
    setup(&formal_channel,&formal_owner,role,40u+role);unsigned created=tx_opens;
    method(&formal_owner,AUDIO_AS_OPEN,0);
    if(role)assert(ws63_service_channel_event(&formal_channel,formal_owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
    assert(ws63_service_channel_poll(&formal_channel)==AUDIO_E_BUSY);
    if(!role)assert(ws63_service_channel_event(&formal_channel,formal_owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(ws63_service_channel_poll(&formal_channel)==AUDIO_OK && tx_opens==created+1u);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=formal_lock,.unlock=formal_unlock,
        .in_isr=formal_irq,.now_us=formal_time,.request=formal_request,.transmit=formal_transmit};
    const audio_callbacks cb={.receive=formal_received,.consume=formal_consumed,.sent=formal_completed};
    assert(audio_core_init(&formal_core,&backend,&cb)==AUDIO_OK);
    audio_pcm_format format=audio_pcm_16k(10000);
    for(audio_operation op=AUDIO_DISCOVER;op<=AUDIO_ENABLE;op=(audio_operation)(op+1))
        assert(audio_request(&formal_core,op,op==AUDIO_CONFIGURE?&format:NULL)==AUDIO_OK && audio_poll(&formal_core)==AUDIO_OK);
    audio_stream_handle old_tx={0},old_rx={0};uint32_t old_epoch=0,old_ticket=0;audio_rx_info old_info={0};
    ws63_native_rx old_packet={0};
    for(unsigned cycle=0;cycle<2;cycle++) {
        formal_generation=cycle+1u;formal_rx=formal_sink=0;formal_first=cycle?65535:1000;
        assert(audio_request(&formal_core,AUDIO_START,NULL)==AUDIO_OK && audio_poll(&formal_core)==AUDIO_OK);
        audio_stream_handle tx,rx;assert(audio_get_streams(&formal_core,&tx,&rx)==AUDIO_OK &&
            tx.generation==formal_generation && rx.generation==formal_generation && rx_epoch>old_epoch &&
            tx_opens==created+1u && tx_live);
        uint64_t origin=now;formal_due=origin+60000u;
        if(cycle) {
            assert(audio_submit_before(&formal_core,old_tx,pcm,320,now,now+100000,&old_ticket)==AUDIO_E_STALE);
            assert(ws63_service_channel_submit_origin(&formal_channel,old_tx.generation,99,pcm,320,now,now+100000)==AUDIO_E_STALE);
            assert(audio_backend_receive(&formal_core,old_rx,pcm,&old_info)==AUDIO_E_STALE);
            assert(audio_backend_tx_done(&formal_core,old_tx.generation,old_ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_E_STALE);
            uint32_t stale=formal_channel.stale_media_rx;native_rx(&old_packet,native_user);
            assert(formal_channel.stale_media_rx==stale+1u && !formal_rx && !formal_core.stats.rx_used && formal_core.stats.credits==2);
        }
        for(unsigned i=0;i<320;i++)pcm[i]=formal_byte(formal_first,i);
        uint32_t ticket=0;
        assert(audio_submit_before(&formal_core,tx,pcm,320,now,now+100000,&ticket)==AUDIO_OK && audio_poll(&formal_core)==AUDIO_OK);
        assert(tx_inflight && formal_core.stats.tx_used==1 && formal_core.stats.credits==1);
        for(unsigned frame=0;frame<2;frame++) {
            uint64_t group=(uint64_t)formal_first+frame;now=origin+frame*12000u;
            for(unsigned i=0;i<320;i++)pcm[i]=formal_byte((uint16_t)group,i);
            ws63_native_rx input={.generation=formal_owner.generation,.handle=3,.stream_epoch=rx_epoch,
                .metadata_valid=1,.status=0x8000,.length=323,.native_base=group};
            const audio_iob_periodic_geometry geometry={320,320};size_t written=0;
            assert(audio_iob_periodic_sdu_encode(&geometry,0,0,pcm,320,input.payload,sizeof(input.payload),&written)==AUDIO_OK && written==323);
            native_rx(&input,native_user);if(!frame)old_packet=input;
            memset(input.payload,0xd7,sizeof(input.payload));assert(audio_poll(&formal_core)==AUDIO_OK && formal_rx==frame+1u);
            assert(formal_core.next_playout==formal_due && !formal_sink);
        }
        now=origin+20000u;
        assert(audio_request(&formal_core,AUDIO_STOP,NULL)==AUDIO_OK && audio_poll(&formal_core)==AUDIO_OK && stop_token);
        assert(ws63_service_channel_poll(&formal_channel)==AUDIO_E_BUSY && tx_inflight && formal_core.stats.credits==1 &&
            formal_channel.ready && tx_live && !formal_channel.receiving);
        uint32_t stopped=formal_channel.rx_stopped;native_rx(&old_packet,native_user);
        assert(formal_channel.rx_stopped==stopped+1u && formal_rx==2);
        now=formal_due;assert(audio_poll(&formal_core)==AUDIO_OK && formal_sink==1 && formal_core.state==AUDIO_STOPPING);
        test_returns[0]=(ws63_native_tx_result){.generation=formal_owner.generation,.source_generation=formal_generation,
            .ticket=ticket,.length=323,.result=AUDIO_E_TX_UNCONFIRMED,.generated_valid=1};
        test_return_count=1;test_return_cursor=0;tx_inflight=tx_done=0;
        assert(ws63_service_channel_poll(&formal_channel)==AUDIO_OK && ws63_service_tx_quiet(&formal_channel.tx_sdus)==AUDIO_OK);
        assert(audio_backend_complete(&formal_core,stop_generation,stop_token,AUDIO_OK)==AUDIO_OK);
        assert(audio_poll(&formal_core)==AUDIO_OK && formal_core.state==AUDIO_STOPPING && formal_core.stats.credits==2 &&
            formal_sent==cycle+1u && formal_channel.ready && tx_live && tx_paused);
        now=formal_due+10000u;assert(audio_poll(&formal_core)==AUDIO_OK && formal_sink==2 && formal_core.state==AUDIO_READY);
        assert(!formal_core.stats.rx_used && !formal_core.stats.tx_used && !formal_core.stats.zero_filled &&
            !formal_core.stats.rx_cancel_after && !formal_core.stats.rx_duplicate && !formal_core.stats.callback_in_isr);
        old_tx=tx;old_rx=rx;old_epoch=rx_epoch;old_ticket=ticket;old_info=formal_info;
        now+=1000000;
    }
    method(&formal_owner,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&formal_channel)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&formal_channel)==AUDIO_OK && !tx_live && !formal_channel.ready &&
        tx_opens==created+1u && !formal_channel.rx.stats.used && ws63_service_tx_quiet(&formal_channel.tx_sdus)==AUDIO_OK);
    assert(audio_request(&formal_core,AUDIO_RELEASE,NULL)==AUDIO_OK && audio_poll(&formal_core)==AUDIO_OK &&
        formal_core.state==AUDIO_DISCONNECTED && !formal_core.stats.rx_used && !formal_core.stats.tx_used && formal_core.stats.credits==2);
    assert(ws63_service_channel_unbind(&formal_channel)==AUDIO_OK);
    assert(formal_core.stats.rx_delivered==4 && formal_core.stats.consumed==4 && formal_core.stats.tx_unconfirmed==2);
    printf("BODY_RESTART_MODEL role=%u generations=2 formal=4 consumed=4 unconfirmed=2 path_creations=1 zero=0 cancel_after=0 fixture_native=1 fixture_clock=1\n",role);
}
/* Audit the REAL current profile against the EXISTING standard service model.
 * Policy times are explicit hypothetical budgets, NOT measured upper bounds.
 * Copies with nonzero A/R are diagnostic model controls, never installed or
 * presented as a supported native profile. No guard or wire change below. */
static void body_periodic_budget_boundary(void)
{
    audio_as_configuration ap[2];
    for(unsigned d=0;d<2;d++)ap[d]=(audio_as_configuration){.present=AUDIO_AS_CONFIGURED,
        .format=audio_pcm_16k(10000),.qos={.interval_us=10000,.maximum_sdu=320,
        .transport_ms=AUDIO_WS63_TRANSPORT_MS,.buffer_ms=AUDIO_WS63_BUFFER_MS,.set_id=2,.group_id=3}};
    audio_iob_wire wire;
    assert(audio_ws63_pcm_proposal(ap,0,3,4000,&wire)==AUDIO_OK &&
        !wire.anchor_delay_us && !wire.reference_delay_us);
    const audio_iob_wire baseline=wire;
    const audio_iob_periodic_layout layout={1,1,1,AUDIO_WS63_MIC_BYTES};
    audio_iob_periodic_extent extent;
    assert(audio_iob_periodic_extent_get(320,(uint16_t)wire.first_pdu,&layout,&extent)==AUDIO_OK &&
        extent.body_bytes==323 && extent.pdu_bytes==327 && extent.fragments==1);
    audio_iob_service_request request={.wire=&wire,.geometry={&extent.data,&extent.data}};
    for(unsigned d=0;d<2;d++) {
        const audio_iob_direction direction={.frame=(uint8_t)(d?wire.second_frame:wire.first_frame),
            .bandwidth=(uint8_t)(d?wire.second_bw:wire.first_bw),.pilot=(uint8_t)(d?wire.second_pilot:wire.first_pilot),
            .crc_type=(uint8_t)(d?wire.second_crc_type:wire.first_crc_type),
            .feedback=(uint8_t)(d?wire.second_feedback:wire.first_feedback),
            .pdu_max=extent.pdu_bytes,.storage_bytes=extent.phy_data_bytes};
        assert(audio_ws63_radio_airtime(NULL,&direction,&request.frame_us[d])==AUDIO_OK);
        request.direction[d]=(audio_iob_service_policy){.first_ready_phase_us=250,.submit_bound_us=500,
            .host_bound_us=500,.clock_error_us=100,.producer_cutoff_us=-1000,.new_event={0},.event_count=1,
            .burst_sdu_limit=1,.deadline_us=100000,.playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION,
            .receive_buffer_us=60000,.delivery_response_us=1000,.consume_response_us=1000,
            .timing_specified=AUDIO_SERVICE_RX_ALL};
    }
    static audio_iob_service_budget result,saved;memset(&result,0xa5,sizeof(result));saved=result;
    audio_iob_service_error error;
    assert(audio_iob_service_measure(&request,&result,&error)==AUDIO_E_TIMEOUT &&
        error.reason==AUDIO_SERVICE_SOURCE_SETUP && !memcmp(&result,&saved,sizeof(result)));
    /* Isolate the NEXT independent missing budget with ONLY R changed. */
    wire.reference_delay_us=6000;
    assert(audio_iob_service_measure(&request,&result,&error)==AUDIO_E_TIMEOUT &&
        error.reason==AUDIO_SERVICE_DELIVERY && !memcmp(&result,&saved,sizeof(result)));
    /* Complete A/R control proves the oracle isn't rejecting all BODY data.
     * Its feasibility is only a model; adapter peer admission MUST still reject it. */
    wire.anchor_delay_us=8000;
    assert(audio_iob_service_measure(&request,&result,&error)==AUDIO_OK);
    assert(!audio_ws63_pcm_peer_supported(ap,0,&wire));
    wire=baseline;
    assert(audio_ws63_pcm_peer_supported(ap,0,&wire) && !wire.anchor_delay_us && !wire.reference_delay_us);
    puts("BODY_PERIODIC_BUDGET_MODEL baseline=SOURCE_SETUP reference-only=DELIVERY A8msR6ms=model-only adapter-peer-rejected=1 timing-bounds=fixture RF=unproved");
}
int main(void)
{
    body_periodic_budget_boundary();
    for(uint8_t role=0;role<2;role++) {
        static ws63_service_channel s;audio_as_owner owner;setup(&s,&owner,role,20u+role);
        unsigned before_opens=tx_opens;received_frames=0;
        method(&owner,2,0);
        if(role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_RX,34,&sent,AUDIO_OK)==AUDIO_OK);
        assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        if(!role)assert(ws63_service_channel_event(&s,owner.generation,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
        observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && tx_opens==before_opens+1u && s.rx.max_pdu==320);
        const audio_callbacks cb={.receive=body_receive,.sent=sent_pcm};
        assert(ws63_service_channel_media(&s,1,&cb)==AUDIO_OK);
        uint8_t begin[3]={3,1,2},answer[6];uint16_t answer_length=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,begin,sizeof(begin),answer,&answer_length) && answer_length==4 && !answer[3]);
        radio_status.active=1;
        assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        assert(ws63_service_channel_source_start(&s,1)==AUDIO_OK);
        for(unsigned i=0;i<320;i++)pcm[i]=(uint8_t)(i*37u+role*91u);
        uint32_t epoch=s.native.epoch;
        assert(epoch && s.tx_body_epoch==epoch && s.tx_body.max_sdu_bytes==320 &&
            s.tx_body.max_fragment_data_bytes==320);
        ++s.native.epoch;
        assert(ws63_service_channel_submit_origin(&s,1,1,pcm,320,now,now+10000)==AUDIO_E_STALE);
        s.native.epoch=epoch;
        uint32_t *pdu=role?&s.native.wire.second_pdu:&s.native.wire.first_pdu;
        ++*pdu;
        assert(ws63_service_channel_submit_origin(&s,1,1,pcm,320,now,now+10000)==AUDIO_E_UNSUPPORTED);
        --*pdu;
        assert(!tx_inflight && ws63_service_tx_quiet(&s.tx_sdus)==AUDIO_OK);
        assert(ws63_service_channel_submit_origin(&s,1,1,pcm,320,now,now+10000)==AUDIO_OK && tx_inflight);
        assert(ws63_service_channel_submit_origin(&s,1,2,pcm,320,now,now+10000)==AUDIO_E_NO_CREDIT);
        assert(tx_origin_stream==1 && tx_origin_parent==owner.generation && tx_origin_us==now);
        tx_done=1;uint16_t collected=0;
        assert(ws63_service_channel_collect_tx(&s,1,&collected)==AUDIO_OK && collected==1 && ws63_service_tx_quiet(&s.tx_sdus)==AUDIO_OK);
        ws63_native_rx input={.generation=owner.generation,.handle=3,.stream_epoch=rx_epoch,
            .metadata_valid=1,.status=0x8000,.length=323,.native_base=1000};
        const audio_iob_periodic_geometry geometry={320,320};size_t written=0;
        assert(audio_iob_periodic_sdu_encode(&geometry,0,0,pcm,320,input.payload,sizeof(input.payload),&written)==AUDIO_OK && written==323);
        input.payload[2]=1;native_rx(&input,native_user);assert(!received_frames && s.rx_push_failed==1);
        input.payload[2]=0;input.length=322;native_rx(&input,native_user);assert(!received_frames && s.rx_push_failed==2);
        input.length=323;native_rx(&input,native_user);assert(received_frames==1 && s.rx_pushed==1);
        memset(input.payload,0xd7,sizeof(input.payload));
        method(&owner,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.ready && tx_live && tx_paused);
        native_rx(&input,native_user);assert(received_frames==1);
        assert(ws63_service_channel_media(&s,2,&cb)==AUDIO_OK);answer_length=sizeof(answer);
        assert(!audio_as_owner_method(&owner,owner.generation,17,0,begin,sizeof(begin),answer,&answer_length) && !answer[3]);
        assert(ws63_service_channel_poll(&s)==AUDIO_OK && tx_opens==before_opens+1u);
        assert(ws63_service_channel_source_start(&s,2)==AUDIO_OK);
        assert(s.tx_body_epoch==epoch);
        method(&owner,4,0);assert(ws63_service_channel_poll(&s)==AUDIO_OK);
        method(&owner,5,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
        retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && !tx_live && !s.ready && !s.tx_body_epoch);
        assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
    }
    for(uint8_t role=0;role<2;role++)formal_restart(role);
    puts("BODY transport MODEL: actual channel/codec/identity/SDU retirement and retained STOP/START; native device fixtures, NOT RF header-owner proof");return 0;
}
