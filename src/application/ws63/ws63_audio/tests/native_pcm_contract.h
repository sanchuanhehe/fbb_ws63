/* Included ONLY by the isolated RV32 composition harness. Actual public core,
 * SDU/native owner, original constructors, standard decoder and digital sink.
 * Control completion, allocator, group clock, transport and retirement are
 * fixtures. This is not a Controller framing-mode selector or board image. */
#include "audio_internal.h"
static audio_context formal_core __attribute__((section(".formal_bss")));
uint32_t ws63_contract_formal_version,ws63_contract_formal_counts[14];
uint32_t ws63_contract_formal_mode;
uint32_t ws63_contract_formal_records[8][12] __attribute__((section(".formal_bss")));
uint8_t ws63_contract_formal_bodies[8][2][323] __attribute__((section(".formal_bss")));
uint8_t ws63_contract_formal_pds[8][2][28] __attribute__((section(".formal_bss")));
static audio_stream_handle formal_tx,formal_rx;
static unsigned formal_frame,formal_pdus,formal_body;
static uint64_t formal_base,formal_origin;
static uint32_t formal_enabled,formal_started,formal_released;
static uintptr_t formal_lock(void *u){(void)u;return osal_irq_lock();}
static void formal_unlock(void *u,uintptr_t k){(void)u;osal_irq_restore((unsigned)k);}
static int formal_irq(void *u){(void)u;return (int)irq;}
static uint64_t formal_clock(void *u){(void)u;return clock_us;}
static uint32_t formal_hash(const uint8_t *p,unsigned n)
{uint32_t h=2166136261u;for(unsigned i=0;i<n;i++)h=(h^p[i])*16777619u;return h;}
static void formal_content(const uint8_t *p,unsigned frame)
{
    uint32_t seed=0x63fbb831u;
    for(unsigned i=0;i<320;i++) {seed=1664525u*seed+1013904223u;assert(p[i]==(uint8_t)((seed>>24)^(frame*17u)));}
}
static audio_result formal_control(void *u,audio_operation op,uint32_t g,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)f;assert(!irq && !depth);
    if(op==AUDIO_ENABLE)++formal_enabled;
    if(op==AUDIO_START)++formal_started;
    /* The RELEASE fixture first declares native retirement and closes the
     * actual C owner, then certifies completion. Never certify live buffers. */
    if(op==AUDIO_RELEASE){retired_close();++formal_released;}
    assert(audio_backend_complete(&formal_core,g,token,AUDIO_OK)==AUDIO_OK);return AUDIO_OK;
}
static audio_result formal_transmit(void *u,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t due)
{
    (void)u;assert(!irq && !depth && n==320 && formal_frame<8);formal_content(p,formal_frame);
    uint64_t generated=0;assert(audio_backend_tx_origin(&formal_core,g,ticket,&generated)==AUDIO_OK && generated==clock_us);
#ifndef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
    const ws63_native_tx_pair_window w={.target={formal_base,clock_us-500,clock_us+1000,1},
        .received_before_us=clock_us,.received_after_us=clock_us};
#endif
    const ws63_service_tx_sdu request={.geometry={320,(uint16_t)(320u/formal_pdus)},.data=p,
#ifndef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
        .window=&w,
#endif
        .generated_us=generated,.deadline_us=due,.parent=11,.generation=g,.ticket=ticket,
        .part_ticket={2u*formal_frame+1u,2u*formal_frame+2u},.handle=1,.length=n};
    ws63_contract_formal_records[formal_frame][1]=ticket;
#ifdef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
    return ws63_service_tx_submit_periodic_fifo(&pair_tx_sdus,&request);
#else
    return ws63_service_tx_submit_periodic(&pair_tx_sdus,&request);
#endif
}
static void formal_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!irq && !depth && pair_receiver.busy && h.generation==formal_rx.generation && h.id==2);
    assert(info->status==AUDIO_RX_VALID && info->length==320 && info->sequence>=5 && info->sequence<13);
    formal_content(p,info->sequence-5u);assert(audio_backend_receive(&formal_core,h,p,info)==AUDIO_OK);
}
static void formal_app_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!irq && !depth && h.id==2 && h.generation==formal_rx.generation && info->length==320 &&
        info->status==AUDIO_RX_VALID && info->sequence>=5 && info->sequence<13);
    unsigned frame=info->sequence-5u;formal_content(p,frame);
    assert(!ws63_contract_formal_records[frame][3]);ws63_contract_formal_records[frame][3]=formal_hash(p,320);
    ++ws63_contract_formal_counts[2];
}
static void formal_consume(void *u,const uint8_t *p,uint16_t n,uint16_t sequence,uint64_t due,int missing)
{
    (void)u;assert(!irq && !depth && !missing && n==320 && sequence>=5 && sequence<13);
    unsigned frame=sequence-5u;formal_content(p,frame);
    assert(due==71000u+frame*10000u && due==clock_us && !ws63_contract_formal_records[frame][4]);
    ws63_contract_formal_records[frame][4]=formal_hash(p,n);ws63_contract_formal_records[frame][11]=(uint32_t)clock_us;
    ++ws63_contract_formal_counts[3];
}
static void formal_sent(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;assert(!irq && !depth && h.id==1 && h.generation==formal_tx.generation && ticket>0 && ticket<=8 && result==AUDIO_E_TX_UNCONFIRMED);
    unsigned frame=ticket-1u;assert(ws63_contract_formal_records[frame][6]==formal_pdus);
    ws63_contract_formal_records[frame][7]=(uint32_t)result;++ws63_contract_formal_counts[4];
}
static void formal_operation(audio_operation op)
{
    audio_pcm_format f=audio_pcm_16k(10000);
    assert(audio_request(&formal_core,op,op==AUDIO_CONFIGURE?&f:NULL)==AUDIO_OK);
    assert(audio_poll(&formal_core)==AUDIO_OK);
}
#ifdef WS63_TX_CONTRACT_NATIVE_RX
#include "native_pcm_rx_contract.h"
#endif
#ifdef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
__attribute__((noinline,section(".rx_fixture_text")))
#endif
static void formal_pipeline(unsigned kind,unsigned arg)
{
    assert((kind==75 || kind==76) && arg<=1);formal_pdus=kind==75?1u:2u;formal_body=320u/formal_pdus+3u;
    ws63_contract_counter_checks=0; /* No separate counter-boundary sweep here. */
    native_profile(formal_pdus);formal_origin=formal_pdus==1?94u:88u;
    p16(ws63_test_em+g_em_comm_sed_offset+196+168,(uint16_t)(arg?0x800:0));
    assert(ws63_native_tx_open(1,11,(uint16_t)formal_body)==AUDIO_OK);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=1,
        .lock=formal_lock,.unlock=formal_unlock,.in_isr=formal_irq,.now_us=formal_clock,
        .request=formal_control,.transmit=formal_transmit};
    const audio_callbacks app={.receive=formal_app_receive,.consume=formal_consume,.sent=formal_sent};
    assert(audio_core_init(&formal_core,&backend,&app)==AUDIO_OK);
    formal_operation(AUDIO_DISCOVER);formal_operation(AUDIO_CONFIGURE);formal_operation(AUDIO_ENABLE);formal_operation(AUDIO_START);
    assert(audio_get_streams(&formal_core,&formal_tx,&formal_rx)==AUDIO_OK);
    const audio_callbacks assembled={.receive=formal_receive};
#ifdef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
    assert(audio_periodic_init(&pair_receiver,formal_rx,320,(uint16_t)(320u/formal_pdus),&assembled)==AUDIO_OK);
#else
    assert(audio_periodic_init_timed(&pair_receiver,formal_rx,320,(uint16_t)(320u/formal_pdus),&assembled,pair_clock,NULL)==AUDIO_OK);
#endif
    const audio_iob_wire accepted={.instant=1000,.group_interval=80,.first_sdu=320,
        .first_pdu=formal_pdus==1?327:167,.first_period_us=10000,.first_new_packets=formal_pdus,.first_flush=1};
    const audio_iob_periodic_geometry geometry={320,(uint16_t)(320u/formal_pdus)};
#ifdef WS63_TX_CONTRACT_NATIVE_RX
    contract_rx_open();
#endif
    for(formal_frame=0;formal_frame<8;formal_frame++) {
        clock_us=1000u+formal_frame*10000u;counter=100u+formal_frame*formal_pdus;formal_base=counter-formal_pdus;
        pattern(periodic_sdu,320);for(unsigned n=0;n<320;n++)periodic_sdu[n]^=(uint8_t)(formal_frame*17u);
        uint32_t *record=ws63_contract_formal_records[formal_frame];record[0]=5u+formal_frame;
        record[2]=formal_hash(periodic_sdu,320);record[5]=formal_pdus;record[10]=(uint32_t)clock_us;
        uint32_t ticket=0;assert(audio_submit(&formal_core,formal_tx,periodic_sdu,320,clock_us,&ticket)==AUDIO_OK && ticket==formal_frame+1u);
        memset(periodic_sdu,0xc3,320);assert(audio_poll(&formal_core)==AUDIO_OK && !formal_core.stats.credits);
        uint32_t refused=0xa5;assert(audio_submit(&formal_core,formal_tx,periodic_sdu,320,clock_us,&refused)==AUDIO_E_NO_CREDIT && refused==0xa5);
        ++ws63_contract_formal_counts[1];if(formal_pdus==1)program();else pair_program();assert(model_count==formal_pdus);
        assert(evt_task_gle_iob_get_base(1,0)==formal_base);
#ifdef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
        clock_us+=10000; /* Declared transport arrival, never a physical bound. */
#endif
        for(unsigned reversed=0;reversed<formal_pdus;reversed++) {
            unsigned part=formal_pdus-1u-reversed;uint16_t offset=u16(buffers[part]+4);
            memcpy(ws63_contract_formal_bodies[formal_frame][part],ws63_test_em+offset,formal_body);
            memcpy(ws63_contract_formal_pds[formal_frame][part],ws63_test_em+64+28u*part,28);
#ifdef WS63_TX_CONTRACT_NATIVE_RX
            contract_rx_offer(&accepted,&geometry,part,offset);
#else
            audio_iob_periodic_identity identity;
            assert(audio_iob_periodic_identify_geometry_at(&accepted,1,&geometry,formal_origin,0,formal_base,(uint8_t)part,&identity)==AUDIO_OK && identity.sdu==record[0]);
            memcpy(periodic_body,ws63_test_em+offset,formal_body);
#ifdef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
            assert(audio_periodic_push_identified_local(&pair_receiver,formal_rx.generation,&identity,periodic_body,formal_body,
                clock_us,clock_us+2000)==AUDIO_OK);
#else
            assert(audio_periodic_push_identified(&pair_receiver,formal_rx.generation,&identity,periodic_body,formal_body,
                clock_us+10000,clock_us+12000,NULL)==AUDIO_OK);
#endif
#endif
            memset(periodic_body,0xd7,formal_body);record[8+part]=formal_hash(ws63_contract_formal_bodies[formal_frame][part],formal_body);
        }
#ifdef WS63_TX_CONTRACT_NATIVE_RX
        contract_rx_poll();
#endif
        while(model_count){last_node=model_prog[model_count-1u];returned(0,0);}
        for(unsigned n=0;n<formal_pdus;n++) {
            ws63_native_tx_result retired;assert(ws63_native_tx_take(1,11,&retired)==AUDIO_OK);
            ws63_service_tx_completion done;assert(ws63_service_tx_collected(&pair_tx_sdus,&retired,&done)==AUDIO_OK);
            ++record[6];++ws63_contract_formal_counts[5];
            if(done.ready)assert(audio_backend_tx_done(&formal_core,done.generation,done.ticket,done.result)==AUDIO_OK);
        }
        assert(ws63_service_tx_quiet(&pair_tx_sdus)==AUDIO_OK);
        for(unsigned n=0;n<formal_pdus;n++)memset(ws63_test_em+u16(buffers[n]+4),0xe9,formal_body);
#ifdef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
        assert(audio_periodic_poll(&pair_receiver,clock_us)==AUDIO_OK && pair_receiver.stats.delivered==formal_frame+1u);
#else
        clock_us+=10000;assert(audio_periodic_poll_timed(&pair_receiver)==AUDIO_OK && pair_receiver.stats.delivered==formal_frame+1u);
#endif
        assert(audio_poll(&formal_core)==AUDIO_OK && formal_core.stats.credits==1 && !formal_core.stats.tx_used);
    }
    /* Normal STOP drains already delivered tails on the unchanged absolute
     * local sink axis. No new frame, no extra buffer and no r1 extension. */
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);assert(audio_periodic_stop(&pair_receiver)==AUDIO_OK);
#ifdef WS63_TX_CONTRACT_NATIVE_RX
    contract_rx_pause();
#endif
    formal_operation(AUDIO_STOP);assert(formal_core.state==AUDIO_STOPPING);
    while(ws63_contract_formal_counts[3]<8) {clock_us+=10000;assert(audio_poll(&formal_core)==AUDIO_OK);}
    assert(formal_core.state==AUDIO_READY && formal_core.stats.rx_cancel_after==0 && formal_core.stats.zero_filled==0);
    ws63_contract_formal_counts[11]=1;
    const audio_rx_info old={.sequence=13,.length=320,.status=AUDIO_RX_VALID};
    assert(audio_backend_receive(&formal_core,formal_rx,periodic_sdu,&old)==AUDIO_E_STALE);ws63_contract_formal_counts[13]=1;
    formal_operation(AUDIO_START);assert(audio_get_streams(&formal_core,&formal_tx,&formal_rx)==AUDIO_OK);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK && formal_enabled==1 && formal_started==2);ws63_contract_formal_counts[12]=1;
#ifdef WS63_TX_CONTRACT_NATIVE_RX
    contract_rx_restart();
    contract_rx_pause();
#endif
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);formal_operation(AUDIO_STOP);++ws63_contract_formal_counts[11];
    ws63_native_tx_stats native;ws63_native_tx_stats_get(&native);ws63_contract_formal_counts[6]=native.free;
    ws63_contract_formal_counts[7]=formal_core.stats.tx_used;ws63_contract_formal_counts[8]=formal_core.stats.rx_used;
    ws63_contract_formal_counts[9]=formal_core.stats.credits;
    assert(!native.queued && !native.inflight && native.free==2);
    formal_operation(AUDIO_RELEASE);assert(formal_released==1 && formal_core.state==AUDIO_DISCONNECTED);
#ifdef WS63_TX_CONTRACT_NATIVE_RX
    contract_rx_close();
#ifdef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
    contract_rx_length_boundaries();
#endif
#endif
    ws63_contract_formal_counts[10]=formal_core.state;clean();
    ws63_contract_formal_counts[0]=1;ws63_contract_formal_version=1;
#ifdef WS63_TX_CONTRACT_FORMAL_LOCAL_FIFO
    ws63_contract_formal_mode=1;
#endif
}
