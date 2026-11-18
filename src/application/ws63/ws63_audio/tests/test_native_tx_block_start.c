/* Actual C owner, fixed modeled allocator/Controller/retirement; no RF claim. */
#define main retained_tx_owner_models
#include "test_native_tx.c"
#undef main
#include "audio_ws63_profile.h"
uint16_t g_em_comm_sed_offset;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t generation)
{ assert(depth && h==1 && generation==11);return AUDIO_OK; }
static void empty(void)
{ for(unsigned n=0;n<2;n++)assert(!allocated[n] && !buffer_used[n]); }
static void geometry(uint16_t base,uint16_t stride,uint32_t size,uint16_t sed)
{
    native_profile(1);live=present=1;mic=AUDIO_WS63_MIC_BYTES?1u:0u;clock_us=1000;
    g_em_gle_tx_buff_data_offset=base;g_em_gle_tx_buff_data_size=stride;g_em_size=size;g_em_comm_sed_offset=sed;
}
static void rejected(uint16_t base,uint16_t stride,uint32_t size,uint16_t sed,audio_result expected)
{
    geometry(base,stride,size,sed);memset(ws63_test_em,0xa5,sizeof(ws63_test_em));
    assert(ws63_native_tx_open(1,11,323)==expected);empty();
    for(unsigned i=0;i<sizeof(ws63_test_em);i++)assert(ws63_test_em[i]==0xa5);
}
int main(void)
{
    rejected(512,320,sizeof(ws63_test_em),0,AUDIO_E_UNSUPPORTED);
    rejected(513,328,sizeof(ws63_test_em),0,AUDIO_E_DATA);
    rejected(512,330,sizeof(ws63_test_em),0,AUDIO_E_DATA);
    rejected(64,328,sizeof(ws63_test_em),0,AUDIO_E_DATA); /* PD / block overlap */
    rejected(512,328,sizeof(ws63_test_em),320,AUDIO_E_DATA); /* SED / block overlap */
    rejected(512,328,sizeof(ws63_test_em),0xfffe,AUDIO_E_DATA);
    rejected(512,328,1167,0,AUDIO_E_DATA); /* second complete block must fit */
    rejected(512,328,65537,0,AUDIO_E_DATA); /* no invented EM beyond16-bit offsets */
    for(unsigned n=1;n<=4;n++) {
        geometry(512,328,sizeof(ws63_test_em),0);alloc_calls=0;failed_at=n;
        assert(ws63_native_tx_open(1,11,323)==AUDIO_E_NO_CREDIT);empty();
    }
    failed_at=0;geometry(512,328,sizeof(ws63_test_em),0);memset(ws63_test_em,0xa5,sizeof(ws63_test_em));
    assert(ws63_native_tx_open(1,11,323)==AUDIO_OK);
    ws63_native_tx_capacity cap;assert(ws63_native_tx_capacity_get(1,11,&cap)==AUDIO_OK && cap.buffer_bytes==328 && cap.maximum_sdu==323 && cap.free==2);
    static uint8_t before[4096];memcpy(before,ws63_test_em,sizeof(before));
    assert(ws63_native_tx_submit(1,11,1,ws63_test_em+511,323,10000)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit(1,11,1,ws63_test_em+840,323,10000)==AUDIO_E_ARGUMENT);
    assert(!memcmp(before,ws63_test_em,sizeof(before)));
    uint8_t body[323]={0,10,0};for(unsigned i=3;i<sizeof(body);i++)body[i]=(uint8_t)(i*17u);
    programmed_length=323;programmed_first=0;counter=100;
    for(unsigned n=0;n<2;n++) {
        assert(u16(buffers[n]+4)==512u+328u*n);
        assert(ws63_native_tx_submit(1,11,n+1u,body,sizeof(body),10000)==AUDIO_OK);
        assert(!memcmp(ws63_test_em+512+328*n,body,sizeof(body)));program();
    }
    assert(ws63_native_tx_capacity_get(1,11,&cap)==AUDIO_OK && !cap.free);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    unsigned frees=buf_free_calls;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY && buf_free_calls==frees);
    for(unsigned n=0;n<2;n++) {
        last_node=nodes[n];returned(0,0);ws63_native_tx_result result;
        /* Paused INFLIGHT retirement is still an unknown air result. Pause
         * alone does not invent cancellation of an already published PDU. */
        assert(ws63_native_tx_take(1,11,&result)==AUDIO_OK && result.result==AUDIO_E_TX_UNCONFIRMED);
    }
    retired_close();empty(); /* fixture free asserts original P0 restored, not F */
    geometry(512,328,sizeof(ws63_test_em),0);assert(ws63_native_tx_open(1,11,323)==AUDIO_OK);
    assert(ws63_native_tx_submit(1,11,9,body,sizeof(body),2000)==AUDIO_OK);clock_us=2001;program();
    ws63_native_tx_result result;assert(ws63_native_tx_take(1,11,&result)==AUDIO_OK && result.result==AUDIO_E_TIMEOUT);
    retired_close();empty();
    assert(!depth && !irq);printf("BLOCK_START F=B P0=B+2 BODY323 MIC%u actual owner/copy/pause/expiry/retirement/restore; allocator/Controller/cipher=fixtures\n",AUDIO_WS63_MIC_BYTES);
    return 0;
}
