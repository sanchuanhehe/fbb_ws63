/* Shared assertions for host ownership model and actual RV32 composition.
 * Allocator, clock, MIC query and native retirement are fixtures in BOTH.
 * prefix_case(0..9) runs once per fresh process/VM; never resets the probe. */
static uint8_t prefix_constructed[8],prefix_initial[8],prefix_final[8];
static void prefix_case(unsigned kind)
{
    assert(kind<10);native_profile(1);
    g_em_gle_tx_buff_data_size=1532;
    memset(ws63_test_em,0xa5,sizeof(ws63_test_em));
#ifdef WS63_PREFIX_MARKER_RV32
    p16(ws63_test_em+g_em_comm_sed_offset+196+168,0x800);
#endif
    for(unsigned n=0;n<2;n++)for(unsigned i=0;i<4;i++) {
        unsigned b=512u+n*1532u;
        prefix_initial[4*n+i]=(uint8_t)(0x10u+4*n+i);ws63_test_em[b+i]=prefix_initial[4*n+i];
    }
    assert(!ws63_native_tx_prefix_retired());
    if(kind==2)failed_at=4; /* second buffer allocation, no prefix may be seeded */
    if(kind==7)g_em_gle_tx_buff_data_size=1530; /* rejected geometry, not new support */
    audio_result opened=ws63_native_tx_open(1,11,320);
    if(kind==2 || kind==7) {
        assert(opened==(kind==2?AUDIO_E_NO_CREDIT:AUDIO_E_DATA));
        for(unsigned n=0;n<2;n++)for(unsigned i=0;i<4;i++)
            assert(ws63_test_em[512u+n*1532u+i]==prefix_initial[4*n+i]);
        for(unsigned n=0;n<2;n++)memcpy(prefix_final+4*n,ws63_test_em+512u+n*1532u,4);
        assert(!ws63_native_tx_prefix_retired());return;
    }
    assert(opened==AUDIO_OK && !ws63_native_tx_prefix_retired());
    uint8_t data[320];uint32_t seed=0x63fbb831u;
    for(unsigned i=0;i<320;i++){seed=1664525u*seed+1013904223u;data[i]=(uint8_t)(seed>>24);}
    programmed_first=data[0];
    for(unsigned n=0;n<2;n++) {
        static const uint8_t marker[4]={0xd3,0x6c,0xa5,0x5a};
        for(unsigned i=0;i<4;i++)assert(ws63_test_em[512u+n*1532u+i]==(uint8_t)(marker[i]^(n?0xffu:0u)));
        assert(u16(buffers[n]+4)==516u+n*1532u);
    }
    if(kind==5) {
        assert(ws63_native_tx_close(1,12)==AUDIO_E_STALE);
        irq=1;assert(!ws63_native_tx_prefix_retired());
        assert(ws63_native_tx_close(1,11)==AUDIO_E_CONTEXT);irq=0;
    }
    assert(ws63_native_tx_submit(1,11,1,data,320,10000)==AUDIO_OK);
    if(kind==0)assert(ws63_native_tx_submit(1,11,2,data,320,10000)==AUDIO_OK);
    if(kind==1) {
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_CANCELLED);
    } else {
        for(unsigned n=0;n<(kind==0?2u:1u);n++) {
            program();assert(programs==n+1u && !errors);
            assert(!memcmp(ws63_test_em+u16(buffers[n]+4),data,320));
            for(unsigned j=0;j<2;j++)memcpy(prefix_constructed+4*j,ws63_test_em+512u+j*1532u,4);
            /* Premature close does not restore or free an INFLIGHT/DONE slot. */
            unsigned freed=buf_free_calls;
            assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY && freed==buf_free_calls);
            returned(0,0);
            if(kind!=0 || n==1)live=present=0;
            assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY && freed==buf_free_calls);
            live=present=1;
            ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_TX_UNCONFIRMED);
            live=present=1;
        }
    }
    live=present=0;
    if(kind==3 || kind==8 || kind==9) {
        unsigned freed=buf_free_calls;uint16_t old=g_em_gle_tx_buff_data_size;
        if(kind==3)p16(buffers[1]+4,(uint16_t)(u16(buffers[1]+4)+4u));
        if(kind==8)g_em_gle_tx_buff_data_size=1528;
        if(kind==9)p16(nodes[1]+4,0);
        assert(ws63_native_tx_close(1,11)==AUDIO_E_DATA && buf_free_calls==freed &&
            allocated[0] && allocated[1] && buffer_used[0] && buffer_used[1]);
        assert(!ws63_native_tx_prefix_retired());
        /* Fixture repairs metadata to exercise a safe retry, NOT auto recovery. */
        p16(buffers[1]+4,2048);g_em_gle_tx_buff_data_size=old;p16(nodes[1]+4,1);
    }
    if(kind==4)ws63_test_em[512]=0x7e; /* synthetic external writer, NOT silicon */
    assert(ws63_native_tx_close(1,11)==AUDIO_OK);
    const ws63_native_prefix_trace *t=ws63_native_tx_prefix_retired();
    assert(t && t->used && t->seeded==3 && t->restored==3 && t->handle==1 && t->generation==11 &&
        t->em_size==4096 && t->stride==1532 && t->faults==(unsigned)(kind==3 || kind==8 || kind==9));
    for(unsigned n=0;n<2;n++) {
        assert(!allocated[n] && !buffer_used[n] && u16(buffers[n]+4)==514u+n*1532u);
        assert(t->block[n]==512u+n*1532u && t->offset[n]==516u+n*1532u);
        assert(!memcmp(t->before[n],prefix_initial+4*n,4) && !memcmp(t->after[n],t->before[n],4));
        assert(!memcmp(ws63_test_em+t->block[n],t->before[n],4));
        for(unsigned i=0;i<4;i++)assert(t->retired[n][i]==(kind==4 && !n && !i?0x7e:t->marker[n][i]));
        memcpy(prefix_final+4*n,ws63_test_em+t->block[n],4);
    }
    if(kind==6) {
        ws63_native_prefix_trace saved=*t;live=present=1;
        assert(ws63_native_tx_open(1,11,320)==AUDIO_OK && !ws63_native_tx_prefix_retired());
        for(unsigned n=0;n<2;n++)assert(!memcmp(ws63_test_em+512u+n*1532u,prefix_initial+4*n,4));
        retired_close();assert(!memcmp(t,&saved,sizeof(saved))); /* no rearm */
    }
    assert(!depth && !irq);
}
