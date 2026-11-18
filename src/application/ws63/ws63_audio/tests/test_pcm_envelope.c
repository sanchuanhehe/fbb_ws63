#include "ws63_pcm_layout.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned irq,depth,printed;
static char logbuf[8192];static size_t used;
static uint8_t em[4096],node[8];
static uint64_t clock_us=100;
static unsigned interleave,injected;
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
uint64_t uapi_tcxo_get_us(void) { return ++clock_us; }
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);++printed;va_list ap;va_start(ap,fmt);
    size_t start=used;int n=vsnprintf(logbuf+used,sizeof(logbuf)-used,fmt,ap);va_end(ap);
    assert(n>=0 && (size_t)n<sizeof(logbuf)-used);used+=(size_t)n;
    if(interleave && strstr(logbuf+start,"_DATA ")) {
        assert(strstr(logbuf+start," irq=0\r\n"));
        if(!injected++) {const char external[]="xo update temp:3,diff:0,xo:0x3083c\r\n";
            assert(sizeof(external)<sizeof(logbuf)-used);memcpy(logbuf+used,external,sizeof(external));used+=sizeof(external)-1u;}
    }
    return n;
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
    interleave=!strcmp(argv[1],"interleave");
    ws63_pcm_envelope_meta m={.generation=11,.source_generation=1,.ticket=7,.em_size=4096,
        .handle=1,.index=0,.block=512,.stride=330,.original=514,.offset=516,.capacity=326,
        .pd=64,.sed=2048,.length=320,.counter=100,.new_packets=1,
        .generated_us=80,.accepted_us=90,.programmed_us=99};
    memset(em,0x63,sizeof(em));node[4]=4;node[5]=2;node[7]=1;
    em[64+4]=4;em[64+5]=2;em[64+24]=0x44;em[64+25]=1;
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    m.stride=328;m.offset=512;m.capacity=328;node[4]=0;em[64+4]=0;
#endif
    if(mode==1)m.capacity=325;
    if(mode==2)m.pd=513;
    if(mode==3)m.sed=4000;
    if(mode==4)m.block=4090;
    if(mode==5)node[7]=0;
    if(mode==6)m.offset=513;
    if(mode==7)m.original=513;
    if(mode==8)m.length=641;
    if(mode==14) { m.offset=514;m.capacity=328;node[4]=2;em[64+4]=2; }
    irq=1;
    if(mode!=9)ws63_pcm_envelope_begin(&m,em,node,100);
    if(mode>=1 && mode<=8) {
        assert(!ws63_pcm_envelope_wanted());uint32_t ticket=0;
        assert(!ws63_pcm_envelope_pending(1,11,&ticket));
    } else if(mode!=9) {
        uint32_t ticket=42;
        assert(!ws63_pcm_envelope_pending(1,12,&ticket) && ticket==42);
        assert(!ws63_pcm_envelope_pending(2,11,&ticket) && ticket==42);
        assert(ws63_pcm_envelope_pending(1,11,&ticket) && ticket==7);
        assert(ws63_pcm_envelope_bounds(4096,512,m.stride,514,m.offset,m.capacity,64,2048));
        assert(!ws63_pcm_envelope_bounds(4095,512,330,514,516,326,64,2048));
        assert(!ws63_pcm_envelope_bounds(4096,512,330,514,516,326,92,2048));
        ws63_pcm_envelope_begin(&m,NULL,NULL,0); /* first immutable */
        if(mode!=10) {
            em[2048+22]=64;em[2048+23]=0;
            ws63_pcm_envelope_installed(mode==11?1u:mode==12?2u:0u,mode==13?NULL:em,17,16,0,101);
            memset(em,0xff,sizeof(em));
            ws63_pcm_envelope_installed(0,em,55,55,-1,105);
            assert(!ws63_pcm_envelope_pending(1,11,&ticket));
        }
    }
    ws63_pcm_layout_report();assert(!printed);irq=0;
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    if(mode==16)irq=1;
    ws63_pcm_envelope_buffer_freed(1,11,0,512,514,512,514);
    irq=0;
    ws63_pcm_envelope_buffer_freed(1,11,mode==15?0u:1u,1024,1026,1024,1026);
    if(mode==17)ws63_pcm_envelope_buffer_freed(1,11,2,1536,1538,1536,1538);
#endif
    ws63_pcm_layout_report();
    if(mode==0) {
        assert(strstr(logbuf,"used=1 valid=1 installed=1 reason=0 overflow=0"));
        assert(strstr(logbuf,"callback_event=17 env_event=16 native_result=0 head_before=64 head_after=64"));
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
        assert(strstr(logbuf,"prefix=0") && !strstr(logbuf,"TX_ENVELOPE_DATA kind=1 "));
        assert(strstr(logbuf,"count=2 capacity=2 invalid=0 overflow=0 free_returned=1 irq=0"));
        assert(strstr(logbuf,"slot=0 index=0 frame=512 original=514 before=512 restored=514 irq=0"));
        assert(strstr(logbuf,"slot=1 index=1 frame=1024 original=1026 before=1024 restored=1026 irq=0"));
#else
        assert(strstr(logbuf,"kind=1 offset=0 hex=63636363 irq=0"));
        assert(strstr(logbuf,"kind=4 offset=0 hex=63636363 irq=0"));
#endif
    }
    if(mode>=1 && mode<=8)assert(strstr(logbuf,"used=1 valid=0 installed=0 reason=3"));
    if(mode==9)assert(strstr(logbuf,"used=0 valid=0 installed=0 reason=0"));
    if(mode==10)assert(strstr(logbuf,"used=1 valid=1 installed=0 reason=0"));
    if(mode>=11 && mode<=13)assert(!strstr(logbuf,"TX_ENVELOPE_DATA kind=7"));
    if(mode==14)assert(strstr(logbuf,"prefix=2") && strstr(logbuf,"TX_ENVELOPE_DATA kind=4 offset=0 hex=6363 irq=0"));
#ifdef WS63_AUDIO_PCM_TX_BLOCK_START
    if(mode==15 || mode==16)assert(strstr(logbuf,"invalid=1"));
    if(mode==17)assert(strstr(logbuf,"overflow=1"));
#endif
    unsigned count=printed;ws63_pcm_layout_report();ws63_pcm_envelope_begin(&m,em,node,200);
    assert(printed==count && !ws63_pcm_envelope_wanted());puts(logbuf);return 0;
}
