/* Isolated RV32 test extension, NEVER board firmware. Original Controller
 * archive function calculates the length. MIC-enabled query and RX transport
 * remain fixtures; no cipher/MIC verification, RF or full descriptor ISR. */
static unsigned contract_rx_length_active,contract_rx_length_row;
static unsigned contract_rx_length_freed,contract_rx_length_copied,contract_rx_length_callbacks;
uint32_t ws63_contract_rx_length_version,ws63_contract_rx_length_mic_queries;
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
uint32_t ws63_contract_rx_body_version,ws63_contract_rx_body_capacity[2];
#endif
uint32_t ws63_contract_rx_length_records[14][6];
ws63_native_rx_custody ws63_contract_rx_length_custody;
__attribute__((section(".rx_fixture_text"))) int encrypt_is_rx_mic_en(uint16_t h)
{
    assert(irq && depth && h==2);++ws63_contract_rx_length_mic_queries;return (int)mic;
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_length_free(void)
{
    assert(irq && depth && contract_rx_length_row<14);
    ws63_native_stats q;ws63_native_iob_stats(&q);
    assert(q.released==contract_rx_frees+contract_rx_length_freed);
    memset(ws63_test_em+0x4000,0xd7,g_em_comm_rx_buff_size);
    memset(ws63_test_em+g_em_gle_rx_desc_offset,0xe9,72);++contract_rx_length_freed;
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_length_notify(void)
{
    assert(irq && depth && contract_rx_length_freed==contract_rx_length_row+1u);
    ++contract_rx_length_copied;
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_length_bad_body(const ws63_native_rx *r)
{
    assert(!irq && !depth && r->generation==12 && r->handle==2 && r->stream_epoch==1 &&
        r->metadata_valid==0 && r->status==0x8000 && r->length>0 && r->length<=WS63_NATIVE_RX_BYTES);
    uint32_t *row=ws63_contract_rx_length_records[contract_rx_length_row];assert(r->length==row[1]);
    for(unsigned i=0;i<r->length;i++)assert(r->payload[i]==0xa5 && ws63_test_em[0x4000+i]==0xd7);
    ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.used==1 && q.borrowed==1);
    audio_iob_periodic_frame out,before;memset(&out,0x69,sizeof(out));memcpy(&before,&out,sizeof(out));
    audio_result result=audio_iob_periodic_frame_decode(r->payload,r->length,&out);
    assert(result==(r->length<3?AUDIO_E_DATA:AUDIO_E_UNSUPPORTED) && !memcmp(&out,&before,sizeof(out)));
    row[3]=(uint32_t)result;++contract_rx_length_callbacks;
}
__attribute__((section(".rx_fixture_text"))) static void contract_rx_length_boundaries(void)
{
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
    const uint16_t raw[]={0,1,2,3,4,5,6,7,8,
        (uint16_t)(WS63_NATIVE_RX_BYTES+(mic?4u:0u)-1u),
        (uint16_t)(WS63_NATIVE_RX_BYTES+(mic?4u:0u)),
        (uint16_t)(WS63_NATIVE_RX_BYTES+(mic?4u:0u)+1u),1532,2047};
#else
    static const uint16_t raw[]={0,1,2,3,4,5,6,7,8,1440,1444,1445,1532,2047};
#endif
    uint32_t before[14];memcpy(before,ws63_contract_formal_counts,sizeof(before));
    contract_rx_present=1;contract_rx_length_active=1;
    memset(contract_rx_native_env,0,sizeof(contract_rx_native_env));contract_rx_native_env[6]=0x83;
    p16(contract_rx_native_env+40,2);
    /* Fresh RX-only test binding, distinct from the retired negotiated fixture.
     * No parent time/identity/metadata or normal session is fabricated here. */
    assert(ws63_native_iob_bind_rx(2,12)==AUDIO_OK && ws63_native_iob_rx_epoch(2,12,1)==AUDIO_OK);
    for(contract_rx_length_row=0;contract_rx_length_row<14;contract_rx_length_row++) {
        uint16_t raw_length=raw[contract_rx_length_row];
        uint16_t calculated=raw_length?(uint16_t)(raw_length-(mic?4u:0u)):0;
        uint32_t *row=ws63_contract_rx_length_records[contract_rx_length_row];row[0]=raw_length;row[1]=calculated;
        uint8_t *pd=ws63_test_em+g_em_gle_rx_desc_offset;memset(pd,0,72);p16(pd+2,0x8000);
        p16(pd+26,(uint16_t)(raw_length<<5));memset(ws63_test_em+0x4000,0xa5,g_em_comm_rx_buff_size);
        unsigned copied=contract_rx_length_copied,callbacks=contract_rx_length_callbacks;
        irq=1;evt_task_gle_iob_process_rx_content_isr(contract_rx_native_env,0,0);irq=0;
        assert(ws63_native_iob_poll()==AUDIO_OK && contract_rx_length_freed==contract_rx_length_row+1u);
        unsigned accepted=calculated>0 && calculated<=WS63_NATIVE_RX_BYTES && calculated<=g_em_comm_rx_buff_size;
        assert(contract_rx_length_copied==copied+accepted && contract_rx_length_callbacks==callbacks+accepted);
        row[2]=accepted;row[4]=contract_rx_length_freed;row[5]=contract_rx_length_callbacks;
    }
    ws63_native_iob_retire(2);contract_rx_present=0;assert(ws63_native_iob_unbind(2)==AUDIO_OK);
    assert(ws63_native_iob_rx_custody_read(&ws63_contract_rx_length_custody)==AUDIO_OK);
    const ws63_native_rx_custody *q=&ws63_contract_rx_length_custody;
    unsigned n=8u*formal_pdus,m=contract_rx_length_copied;
    assert(q->offered==n+14u && q->freed==n+14u && q->copied==n+m && q->invalid==14u-m &&
        !q->blocked && !q->stale && !q->full && !q->quarantined && !q->copy_cancelled &&
        q->copy_retired==n+m && q->delivered==n+m && q->queued==n+m && q->binds==2 && q->unbinds==2 &&
        !q->saturated && !q->used && !q->borrowed && !q->active_bindings);
    assert(!memcmp(before,ws63_contract_formal_counts,sizeof(before)) && formal_core.state==AUDIO_DISCONNECTED);
    contract_rx_length_active=0;ws63_contract_rx_length_version=1;
#ifdef WS63_AUDIO_PCM_BODY_TRANSPORT
    ws63_contract_rx_body_capacity[0]=AUDIO_MAX_SDU;ws63_contract_rx_body_capacity[1]=WS63_NATIVE_RX_BYTES;
    ws63_contract_rx_body_version=1;
#endif
}
