/* RV32 composition ONLY. Execute the production raw RX adapter; supply a
 * declared RXPD/SED transport/free policy. Length is a fixture by default;
 * native-rx-length instead executes the archive function with a MIC query fixture.
 * No original descriptor ISR, RF, hardware strip/encapsulation or MIC engine.
 * The task bridge below is explicit: it is NOT ws63_service_channel.c. */
#include "ws63_native_iob.h"
uint16_t g_em_gle_rx_desc_offset=0x1000,g_em_comm_rx_buff_size=1532;
uint8_t g_em_gle_rx_desc_count=1,g_em_comm_rx_buff_count=1,g_max_nb_active_link=4;
static uint8_t contract_rx_native_env[368],contract_rx_native_lm[128];
static unsigned contract_rx_present,contract_rx_frees,contract_rx_notifies,contract_rx_callbacks;
static const audio_iob_wire *contract_rx_wire;
static const audio_iob_periodic_geometry *contract_rx_geometry;
uint32_t ws63_contract_native_rx_version,ws63_contract_native_rx_counts[12];
uint32_t ws63_contract_native_rx_records[8][2][12] __attribute__((section(".formal_bss")));
uint8_t ws63_contract_native_rx_pds[8][2][72] __attribute__((section(".formal_bss")));
ws63_native_rx_custody ws63_contract_native_rx_custody;
#ifdef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
#include "native_pcm_rx_length_contract.h"
#endif
__attribute__((section(".rx_fixture_text"))) void *contract_rx_env(uint16_t h)
{assert(h==2);return contract_rx_present?contract_rx_native_env:NULL;}
__attribute__((section(".rx_fixture_text"))) void *contract_rx_lm(uint16_t h)
{assert(h==2);return contract_rx_present?contract_rx_native_lm:NULL;}
__attribute__((section(".rx_fixture_text"))) uint8_t em_get_sed_type(uint16_t h){assert(h==2);return contract_rx_present?9:0;}
__attribute__((section(".rx_fixture_text"))) uint16_t em_get_rx_buff_offset(uint8_t i){assert(depth && i==0);return 0x4000;}
#ifndef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
__attribute__((section(".rx_fixture_text"))) uint16_t evt_task_gle_get_rx_length(uint16_t h,uint8_t i)
{
    assert(depth && irq && h==2 && i==0);
    /* Default arithmetic fixture, not ROM execution or MIC verification. */
    return (uint16_t)((u16(ws63_test_em+g_em_gle_rx_desc_offset+26)>>5)-(mic?4u:0u));
}
#endif
__attribute__((section(".rx_fixture_text"))) void em_free_gle_rx_desc(uint8_t i)
{
    assert(depth && irq && i==0);
#ifdef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
    if(contract_rx_length_active){contract_rx_length_free();return;}
#endif
    ws63_native_stats q;ws63_native_iob_stats(&q);
    assert(q.queued==contract_rx_frees+1u && q.released==contract_rx_frees);
    /* Immediately destroy the only transport source before the Host runs. */
    memset(ws63_test_em+0x4000,0xd7,g_em_comm_rx_buff_size);
    memset(ws63_test_em+g_em_gle_rx_desc_offset,0xe9,72);
    ++contract_rx_frees;
}
__attribute__((section(".rx_fixture_text"))) void ws63_native_work_notify_receive(void)
{
#ifdef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
    if(contract_rx_length_active){contract_rx_length_notify();return;}
#endif
    assert(depth && irq && contract_rx_frees==contract_rx_notifies+1u);
    ++contract_rx_notifies; /* bounded wake witness; never invokes the app */
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_deliver(const ws63_native_rx *r,void *u)
{
    (void)u;
#ifdef WS63_TX_CONTRACT_NATIVE_RX_LENGTH
    if(contract_rx_length_active){contract_rx_length_bad_body(r);return;}
#endif
    assert(!irq && !depth && r->handle==2 && r->generation==11 &&
        r->stream_epoch==formal_rx.generation && r->metadata_valid==1 && r->status==0x8000 &&
        r->length==formal_body && r->native_base==formal_base &&
        r->group_counter==5u+formal_frame && r->native_event==5u+formal_frame &&
        r->coarse==1000u+80u*formal_frame && r->fine==25);
    unsigned part=r->air_control>>3;assert(part<formal_pdus && r->air_control==part*8u);
    assert(!memcmp(r->payload,ws63_contract_formal_bodies[formal_frame][part],formal_body));
    for(unsigned n=0;n<g_em_comm_rx_buff_size;n++)assert(ws63_test_em[0x4000+n]==0xd7);
    ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.borrowed==1 && q.used);
    assert(ws63_native_iob_poll()==AUDIO_E_STATE); /* borrowed record cannot reenter */
    uint32_t *v=ws63_contract_native_rx_records[formal_frame][part];
    const uint32_t values[]={r->generation,r->stream_epoch,r->handle,r->length,r->status,
        (uint32_t)r->native_base,(uint32_t)(r->native_base>>32),r->group_counter,r->native_event,
        r->air_control,r->coarse,r->fine};
    memcpy(v,values,sizeof(values));
    audio_iob_periodic_identity identity;
    assert(audio_iob_periodic_identify_geometry_at(contract_rx_wire,1,contract_rx_geometry,
        formal_origin,0,r->native_base,(uint8_t)part,&identity)==AUDIO_OK && identity.sdu==5u+formal_frame);
    assert(audio_periodic_push_identified(&pair_receiver,formal_rx.generation,&identity,r->payload,r->length,
        clock_us+10000,clock_us+12000,NULL)==AUDIO_OK);
    ++contract_rx_callbacks;
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_open(void)
{
    memset(ws63_test_em+g_em_comm_sed_offset+196u*2u,0,196);
    contract_rx_present=1;contract_rx_native_env[6]=0x83;p16(contract_rx_native_env+40,2);
    assert(ws63_native_iob_init(contract_rx_deliver,NULL)==AUDIO_OK);
    assert(ws63_native_iob_bind(2,1,0x63831,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(2,11,formal_rx.generation)==AUDIO_OK);
    ++ws63_contract_native_rx_counts[0];
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_offer(const audio_iob_wire *w,const audio_iob_periodic_geometry *g,unsigned part,unsigned offset)
{
    assert(!irq && !depth && part<formal_pdus);contract_rx_wire=w;contract_rx_geometry=g;
    uint8_t *pd=ws63_test_em+g_em_gle_rx_desc_offset,*sed=ws63_test_em+g_em_comm_sed_offset+196u*2u;
    memset(pd,0,72);p16(pd+2,0x8000);p16(pd+4,(uint16_t)(part<<3));p16(pd+16,100);
    p16(pd+18,(uint16_t)(1000u+80u*formal_frame));p16(pd+26,(uint16_t)((formal_body+(mic?4u:0u))<<5));
    memcpy(ws63_test_em+0x4000,ws63_test_em+offset,formal_body);
    if(mic)memset(ws63_test_em+0x4000+formal_body,0x6d,4); /* not ciphertext/MIC */
    p16(sed+70,(uint16_t)formal_base);p16(sed+72,(uint16_t)(formal_base>>16));sed[74]=(uint8_t)(0x80u|(formal_base>>32));
    p16(sed+76,(uint16_t)(5u+formal_frame));
    memcpy(ws63_contract_native_rx_pds[formal_frame][part],pd,72);
    irq=1;evt_task_gle_iob_process_rx_content_isr(contract_rx_native_env,0,(uint16_t)(5u+formal_frame));irq=0;
    assert(contract_rx_callbacks==formal_frame*formal_pdus && contract_rx_frees==contract_rx_notifies);
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_poll(void)
{
    assert(ws63_native_iob_poll()==AUDIO_OK && contract_rx_callbacks==(formal_frame+1u)*formal_pdus);
    ws63_native_stats q;ws63_native_iob_stats(&q);assert(!q.used);
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_pause(void)
{
    ws63_native_rx_drain d;
    assert(ws63_native_iob_rx_drain_begin(2,11,WS63_RX_DRAIN_STOP,&d)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_quiescent(&d)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_end(&d,0)==AUDIO_OK);
    ++ws63_contract_native_rx_counts[4];
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_restart(void)
{
    assert(ws63_native_iob_rx_resume(2,11)==AUDIO_E_STALE);
    assert(ws63_native_iob_rx_epoch(2,11,formal_rx.generation)==AUDIO_OK);
    assert(ws63_native_iob_rx_resume(2,11)==AUDIO_OK);++ws63_contract_native_rx_counts[5];
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_close(void)
{
    assert(ws63_native_iob_unbind(2)==AUDIO_E_BUSY); /* live resources never detached */
    ws63_native_iob_retire(2);contract_rx_present=0;
    assert(ws63_native_iob_unbind(2)==AUDIO_OK);
    assert(ws63_native_iob_rx_custody_read(&ws63_contract_native_rx_custody)==AUDIO_OK);
    const ws63_native_rx_custody *q=&ws63_contract_native_rx_custody;
    assert(q->offered==8u*formal_pdus && q->freed==q->offered && q->copied==q->offered &&
        q->copy_retired==q->offered && q->delivered==q->offered && !q->used && !q->borrowed &&
        !q->copy_cancelled && !q->quarantined && !q->invalid && !q->stale && !q->blocked && !q->full &&
        !q->saturated && q->binds==1 && q->unbinds==1 && !q->active_bindings);
    ws63_contract_native_rx_counts[1]=contract_rx_frees;ws63_contract_native_rx_counts[2]=contract_rx_notifies;
    ws63_contract_native_rx_counts[3]=contract_rx_callbacks;ws63_contract_native_rx_counts[6]=q->active_bindings;
    ws63_contract_native_rx_counts[7]=q->used;ws63_contract_native_rx_counts[8]=q->borrowed;
    ws63_contract_native_rx_counts[9]=q->copy_retired;ws63_contract_native_rx_counts[10]=q->copy_cancelled;
    ws63_contract_native_rx_counts[11]=1;ws63_contract_native_rx_version=1;
}
