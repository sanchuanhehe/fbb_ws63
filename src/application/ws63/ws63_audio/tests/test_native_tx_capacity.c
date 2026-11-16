/* Real owner/capture code with adjacent ROM-style allocation blocks.
 * This is a capacity/ownership model, not a cipher alignment or RF model. */
#define main retained_tx_fixture
#include "test_native_tx.c"
#undef main
#include "audio_ws63_profile.h"
#include "ws63_pcm_layout.h"
#include <stdarg.h>
#ifdef WS63_AUDIO_PCM_SECURE
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return AUDIO_OK; }
#endif
static char output[4096];
static size_t used;
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);
    va_list ap;va_start(ap,fmt);
    int n=vsnprintf(output+used,sizeof(output)-used,fmt,ap);va_end(ap);
    assert(n>=0 && (size_t)n<sizeof(output)-used);used+=(size_t)n;return n;
}
static void clean(void)
{
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    assert(!stats.reserved_buffers && !stats.reserved_txpd);
    for(unsigned n=0;n<2;n++)assert(!allocated[n] && !buffer_used[n]);
}
int main(void)
{
    native_profile(1);mic=AUDIO_WS63_MIC_BYTES?1:0;
    const uint16_t sizes[]={1,320,640,(uint16_t)(AUDIO_MAX_SDU+3u)
#if AUDIO_MAX_SDU>640
        ,AUDIO_MAX_SDU
#endif
    };
    for(unsigned i=0;i<sizeof(sizes)/sizeof(sizes[0]);i++) {
        uint16_t size=sizes[i],unshifted=(uint16_t)(size+AUDIO_WS63_MIC_BYTES+2u);
        /* Independent boundary vectors for block0 at512 and block1 at512+S:
         * size1 needs S5/plain or9/MIC; multiples of4 need L+MIC+4. */
        uint16_t minimum=(uint16_t)(size+AUDIO_WS63_MIC_BYTES+4u);
        /* When S mod4 is3, block1's +2 address needs3 padding bytes.
         * The first block alone would fit one byte earlier; BOTH must fit. */
        if((minimum&3u)==3u)++minimum;
        for(unsigned stride=0;stride<unshifted;stride++) {
            g_em_gle_tx_buff_data_size=(uint16_t)stride;
            unsigned calls=alloc_calls;
            assert(ws63_native_tx_open(1,11,size)==AUDIO_E_UNSUPPORTED);
            assert(alloc_calls==calls);clean();
        }
        for(unsigned stride=unshifted;stride<minimum;stride++) {
            g_em_gle_tx_buff_data_size=(uint16_t)stride;
            assert(ws63_native_tx_open(1,11,size)==AUDIO_E_UNSUPPORTED);clean();
        }
        g_em_gle_tx_buff_data_size=minimum;
        assert(ws63_native_tx_open(1,11,size)==AUDIO_OK);
        ws63_native_tx_capacity capacity;
        assert(ws63_native_tx_capacity_get(1,11,&capacity)==AUDIO_OK &&
            capacity.maximum_sdu==size && capacity.buffer_bytes==minimum-4u &&
            capacity.buffer_bytes>=size+AUDIO_WS63_MIC_BYTES && capacity.free==2);
        /* Full PCM copy must not alter the next block or our two head bytes. */
        uint8_t data[AUDIO_MAX_SDU+3u];memset(data,0x63,sizeof(data));
        memset(ws63_test_em+512,0xa5,2u*minimum);
        assert(ws63_native_tx_submit(1,11,1,data,size,10000)==AUDIO_OK);
        assert(u16(buffers[0]+4)==516 && !memcmp(ws63_test_em+516,data,size));
        for(unsigned j=512;j<516;j++)assert(ws63_test_em[j]==0xa5);
        for(unsigned j=512u+minimum;j<512u+2u*minimum;j++)assert(ws63_test_em[j]==0xa5);
        retired_close();clean();live=present=1;
    }
    /* Raw input and public pool limits are independent; encoded-width and
     * real block/MIC bounds are not. Impossible widths fail before allocation. */
    unsigned calls=alloc_calls;
    assert(ws63_native_tx_open(1,11,0)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_open(1,11,2048)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_open(1,11,UINT16_MAX)==AUDIO_E_ARGUMENT);
    assert(alloc_calls==calls);clean();
    g_em_gle_tx_buff_data_size=1532;
    assert(ws63_native_tx_open(1,11,2047)==AUDIO_E_UNSUPPORTED);
    assert(alloc_calls==calls);clean();
#ifdef WS63_AUDIO_PCM_SECURE
    g_em_gle_tx_buff_data_size=2052;
    assert(ws63_native_tx_open(1,11,2044)==AUDIO_E_UNSUPPORTED);
    assert(alloc_calls==calls);clean();
#endif
    /* EM's outer bound is independent of the per-block bound. */
    g_em_gle_tx_buff_data_size=(uint16_t)(324u+AUDIO_WS63_MIC_BYTES);
    g_em_size=516u+320u+AUDIO_WS63_MIC_BYTES-1u;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_DATA);clean();g_em_size=sizeof(ws63_test_em);
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit(1,11,1,data,320,10000)==AUDIO_OK);
    program();returned(0,0);ws63_native_tx_result result;
    assert(ws63_native_tx_take(1,11,&result)==AUDIO_OK && result.result==AUDIO_E_TX_UNCONFIRMED);
    retired_close();clean();ws63_pcm_layout_report();
    assert(strstr(output,"tx=1 rx=0"));
#ifdef WS63_AUDIO_PCM_SECURE
    assert(strstr(output,"length=320 extent=324 "));
#else
    assert(strstr(output,"length=320 extent=320 "));
#endif
    puts("TX headroom, MIC, exact capacity, rollback and capture bounds: models only");return 0;
}
