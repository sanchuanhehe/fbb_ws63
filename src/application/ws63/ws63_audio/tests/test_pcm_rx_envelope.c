/* Actual bounded capture; synthetic EM and clocks, not hardware/air evidence. */
#include "ws63_pcm_layout.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint8_t em[4096];static char text[8192];static size_t used;
static unsigned irq,depth,prints;static uint64_t clock_us=100;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned k){assert(depth==k+1);depth=k;}
int osal_in_interrupt(void){return (int)irq;}
uint64_t uapi_tcxo_get_us(void){return clock_us++;}
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);++prints;va_list a;va_start(a,fmt);
    int n=vsnprintf(text+used,sizeof(text)-used,fmt,a);va_end(a);
    assert(n>=0 && (size_t)n<sizeof(text)-used);used+=(size_t)n;return n;
}
static void put16(unsigned at,uint16_t value){em[at]=(uint8_t)value;em[at+1]=(uint8_t)(value>>8);}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
    ws63_pcm_rx_envelope_meta m={.layout={.generation=7,.epoch=1,.handle=3,.index=1,
        .buffer_offset=512,.pd_buffer_offset=2,.raw_length=324,.length=320,.status=0x8000,
        .control=0x8328,.event=17,.counter=UINT64_C(0x123456789)},
        .em_size=4096,.pd=64,.sed=2048,.buffer_size=400,.sed_group=17,.role=0,.metadata_valid=1};
    if(mode>=20) {
        const uint16_t lengths[]={1,319,320,640};assert(mode<24);
        m.layout.length=lengths[mode-20];m.layout.raw_length=(uint16_t)(m.layout.length+4u);
        m.buffer_size=700;m.role=(uint8_t)(mode&1u);
    }
    memset(em,0x63,sizeof(em));put16(66,0x8000);put16(68,0x8328);
    put16(90,(uint16_t)(m.layout.raw_length<<5));em[98]=2;
    irq=1;assert(ws63_pcm_rx_envelope_wanted());
    if(mode!=1)ws63_pcm_layout_capture(WS63_LAYOUT_RX,&m.layout,em+512,m.buffer_size);
    if(mode==2)m.pd=4090;
    if(mode==3)m.sed=UINT32_MAX; /* no16-bit truncation before bounds */
    if(mode==4)m.em_size=65537;
    if(mode==5)m.pd=600; /* descriptor/payload overlap */
    if(mode==6)m.sed=500;
    if(mode==7)m.buffer_size=4096;
    if(mode==8)m.layout.length=641;
    if(mode==9)++m.layout.epoch;
    if(mode==10)++m.layout.counter;
    if(mode==11)put16(66,0x8001);
    if(mode==12)em[98]=3;
    if(mode==13)put16(90,323u<<5);
    if(mode==14)put16(68,0x8329);
    if(mode==15)clock_us=0;
    if(mode==16)m.role=2;
    if(mode==17)m.metadata_valid=2;
    if(mode!=18)ws63_pcm_rx_envelope_capture(mode==19?NULL:&m,em);
    assert(!prints);
    if(mode!=18)assert(!ws63_pcm_rx_envelope_wanted());
    memset(em,0xff,sizeof(em));if(mode!=18)ws63_pcm_rx_envelope_capture(NULL,NULL);
    ws63_pcm_layout_report();assert(!prints);irq=0;ws63_pcm_layout_report();
    if(mode==0 || mode>=20) {
        assert(strstr(text,"RX_ENVELOPE_SCOPE version=1 capacity=1 first_rx=1 used=1 valid=1 reason=0"));
        assert(strstr(text,"RX_ENVELOPE_TIME begin=100 end=101 status_before=32768 status_after=32768"));
        assert(strstr(text,"RX_ENVELOPE_DATA kind=0 offset=0"));
        assert(strstr(text,"RX_ENVELOPE_DATA kind=1 offset=32 hex=6363636363630000000000000000000000000000000000000000000000006363"));
        assert(strstr(text,"PCM_LAYOUT kind=1 generation=7"));
    } else if(mode==18)assert(strstr(text,"first_rx=1 used=0 valid=0 reason=0"));
    else assert(strstr(text,"first_rx=1 used=1 valid=0 reason="));
    unsigned n=prints;ws63_pcm_layout_report();assert(prints==n && !ws63_pcm_rx_envelope_wanted());
    puts(text);
    puts("Actual RX snapshot/model PASS; unchanged PCM and diagnostic failure only, no standard header ownership/air proof");return 0;
}
