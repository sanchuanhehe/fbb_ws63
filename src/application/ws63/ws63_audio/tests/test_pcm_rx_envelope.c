/* Actual bounded capture; synthetic EM and clocks, not hardware/air evidence. */
#include "ws63_pcm_layout.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint8_t em[4096];static char text[16384];static size_t used;
static unsigned irq,depth,prints;static uint64_t clock_us=100;
static unsigned interleave,injected;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned k){assert(depth==k+1);depth=k;}
int osal_in_interrupt(void){return (int)irq;}
uint64_t uapi_tcxo_get_us(void){return clock_us++;}
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);++prints;va_list a;va_start(a,fmt);
    size_t start=used;int n=vsnprintf(text+used,sizeof(text)-used,fmt,a);va_end(a);
    assert(n>=0 && (size_t)n<sizeof(text)-used);used+=(size_t)n;
    if(interleave && strstr(text+start,"_DATA ")) {
        assert(strstr(text+start," irq=0\r\n"));
        if(!injected++) {const char external[]="xo update temp:3,diff:0,xo:0x3083c\r\n";
            assert(sizeof(external)<sizeof(text)-used);memcpy(text+used,external,sizeof(external));used+=sizeof(external)-1u;}
    }
    return n;
}
static void put16(unsigned at,uint16_t value){em[at]=(uint8_t)value;em[at+1]=(uint8_t)(value>>8);}
static void identity_mode(unsigned mode,ws63_pcm_rx_envelope_meta *m)
{
    assert(mode>=30 && mode<=37);irq=1;
    put16(78,99);
    if(mode==32) {
        ws63_pcm_rx_identity_capture(&m->layout,17,0,0,em+64,72);
        uint64_t saved=m->layout.counter;m->layout.counter=UINT64_C(1)<<39;
        ws63_pcm_rx_identity_capture(&m->layout,17,0,1,em+64,72);m->layout.counter=saved;
        ws63_pcm_rx_identity_capture(&m->layout,17,0,1,em+64,71);
        ws63_pcm_rx_identity_capture(&m->layout,17,0,1,NULL,72);
        ws63_pcm_rx_identity_capture(&m->layout,17,0,1,(const volatile uint8_t *)(UINTPTR_MAX-1u),72);
        ws63_pcm_rx_identity_capture(NULL,17,0,1,em+64,72);
    }
    if(mode==34)clock_us=0;
    if(mode==36)put16(66,0x8001);
    ws63_pcm_rx_identity_capture(&m->layout,17,0,1,em+64,72);
    if(mode==30 || mode==37) {
        ws63_pcm_layout_capture(WS63_LAYOUT_RX,&m->layout,em+512,m->buffer_size);
        ws63_pcm_rx_envelope_capture(m,em);
    }
    if(mode==30 || mode==37) {
        m->layout.event=252;ws63_pcm_rx_identity_capture(&m->layout,252,0,1,em+64,72);
        for(unsigned n=253;n<=258;n++) {
            m->layout.event=(uint16_t)n;m->layout.counter=n;
            put16(78,(uint16_t)(mode==37?n&255u:n));
            ws63_pcm_rx_identity_capture(&m->layout,(uint16_t)n,0,1,em+64,72);
            if(n==253)ws63_pcm_rx_identity_capture(&m->layout,(uint16_t)n,0,1,em+64,72);
        }
    }
    if(mode==31)for(unsigned n=0;n<9;n++) {
        m->layout.event=253;m->layout.counter=n;m->layout.control=(uint16_t)(0x8328u^(n<<3));
        put16(68,m->layout.control);ws63_pcm_rx_identity_capture(&m->layout,253,0,1,em+64,72);
    }
    if(mode==35)for(unsigned n=0;n<4;n++) {
        ws63_pcm_layout_meta other=m->layout;
        if(n==0)++other.epoch;
        if(n==1)++other.generation;
        if(n==2)++other.handle;
        ws63_pcm_rx_identity_capture(&other,17,(uint8_t)(n==3),1,em+64,72);
    }
    assert(!prints);memset(em,0xff,sizeof(em)); /* no borrowed descriptor survives */
    ws63_pcm_layout_report();assert(!prints);irq=0;ws63_pcm_layout_report();
    assert(strstr(text,"RXPD_IDENTITY_SCOPE version=1 capacity=8"));
    assert(strstr(text,"word14=99"));
    if(mode==30 || mode==37) {
        assert(strstr(text,"used=7 seen=9 filtered=1 duplicate=1 foreign=0 invalid=0 overflow=0"));
        assert(strstr(text,mode==37?"word14=0 role=0 valid=1":"word14=256 role=0 valid=1"));
    }
    if(mode==31)assert(strstr(text,"used=8 seen=10 filtered=0 duplicate=0 foreign=0 invalid=0 overflow=2"));
    if(mode==32)assert(strstr(text,"used=1 seen=7 filtered=0 duplicate=0 foreign=0 invalid=6 overflow=0"));
    if(mode==34 || mode==36)assert(strstr(text,"used=1 seen=1 filtered=0 duplicate=0 foreign=0 invalid=1 overflow=0"));
    if(mode==35)assert(strstr(text,"used=1 seen=5 filtered=0 duplicate=0 foreign=4 invalid=0 overflow=0"));
    unsigned before=prints;irq=1;ws63_pcm_rx_identity_capture(NULL,0,0,0,NULL,0);
    irq=0;ws63_pcm_layout_report();assert(before==prints);
    puts(text);puts("Raw RX identity capture PASS; no standard field or hardware proof");
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
    interleave=!strcmp(argv[1],"interleave");
    ws63_pcm_rx_envelope_meta m={.layout={.generation=7,.epoch=1,.handle=3,.index=1,
        .buffer_offset=512,.pd_buffer_offset=2,.raw_length=324,.length=320,.status=0x8000,
        .control=0x8328,.event=17,.counter=UINT64_C(0x123456789)},
        .em_size=4096,.pd=64,.sed=2048,.buffer_size=400,.sed_group=17,.role=0,.metadata_valid=1};
    if(mode>=20 && mode<30) {
        const uint16_t lengths[]={1,319,320,640};assert(mode<24);
        m.layout.length=lengths[mode-20];m.layout.raw_length=(uint16_t)(m.layout.length+4u);
        m.buffer_size=700;m.role=(uint8_t)(mode&1u);
    }
    memset(em,0x63,sizeof(em));put16(66,0x8000);put16(68,0x8328);
    put16(90,(uint16_t)(m.layout.raw_length<<5));em[98]=2;
    if(mode>=30){identity_mode(mode,&m);return 0;}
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
