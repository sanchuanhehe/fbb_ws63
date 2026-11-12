#include "audio_channel_map_report.h"
#include "ws63_native_map.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static char output[32768];static size_t used;static int in_irq;static long tid=15;
int osal_in_interrupt(void){return in_irq;}
long osal_get_current_tid(void){return tid;}
audio_result ws63_native_llcp_map_snapshot(uint16_t a,uint32_t g,ws63_native_map_snapshot *m)
{assert(a==0 && g==9);*m=(ws63_native_map_snapshot){.generation=g,.revision=1,.instant=900,.late=1,.approved=1};return AUDIO_OK;}
audio_result ws63_native_llcp_map_revision(uint16_t a,uint32_t g,uint32_t rev,ws63_native_map_snapshot *m)
{assert(rev==1);return ws63_native_llcp_map_snapshot(a,g,m);}
audio_result ws63_native_llcp_map_transition(uint16_t a,uint32_t g,uint32_t rev,audio_map_transition *t)
{assert(a==0 && g==9 && rev==1);*t=(audio_map_transition){.revision=1,.instant=900,.approved=1,.settled=1};return AUDIO_OK;}
int osal_printk(const char *fmt,...)
{
    assert(!in_irq && tid==15);va_list a;va_start(a,fmt);
    int n=vsnprintf(output+used,sizeof(output)-used,fmt,a);va_end(a);
    assert(n>=0 && (size_t)n<sizeof(output)-used);used+=(size_t)n;return n;
}
audio_result ws63_native_iob_map_status(uint16_t h,uint32_t g,ws63_iob_map_status *s)
{assert(h==1 && g==9);*s=(ws63_iob_map_status){.generation=9,.events=9,.startup_count=8};return AUDIO_OK;}
audio_result ws63_native_iob_map_trace_read(uint16_t h,uint32_t g,unsigned kind,unsigned i,
    ws63_iob_map_trace *s,ws63_iob_event_observation *o)
{
    assert(h==1 && g==9);*s=(ws63_iob_map_trace){.generation=g,.installation=3};
    if(o){*o=(ws63_iob_event_observation){.ordinal=kind==WS63_IOB_MAP_CURRENT?9:i+1,
        .local_tick=1000,.remote_tick=999,.fine=145,.remote_fine=20,.reference_sequence=10,.span_us=6000,
        .revision=1,.instant=900,.map_before_native=1,.map_after_native=1,.lm_after_native=1};o->sed_map[0]=o->live_map[0]=3;}
    return AUDIO_OK;
}
int main(void)
{
    ws63_native_channel c={.state=WS63_CHANNEL_LINK_READY,.task=15,.generation=9,.epoch=7,.handle=1};
    assert(audio_channel_map_report(&c)==AUDIO_E_BUSY && !used);
    c.state=WS63_CHANNEL_CLOSED;c.native_retired=1;
    c.build.map_installation=3;
    in_irq=1;assert(audio_channel_map_report(&c)==AUDIO_E_CONTEXT && !used);in_irq=0;
    tid=9;assert(audio_channel_map_report(&c)==AUDIO_E_CONTEXT && !used);tid=15;
    const char *hex="0101b4be000050002e007d007d00010000000000002456341256341200f040011410270071024739ca850b11555555005555550001016807";
    uint8_t wire[56];for(unsigned i=0;i<56;i++){unsigned v=0;assert(sscanf(hex+2*i,"%2x",&v)==1);wire[i]=(uint8_t)v;}
    assert(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,wire,sizeof(wire),&c.wire)==AUDIO_OK);
    c.plan.config.first_map=(ws63_first_map){.generation=9,.valid=1,.head_revision=1,.revision=1,.instant=900,.local_begin={999,20},.span_us=6000};
    c.plan.config.reservation_ticks=46;c.plan.config.sed_map[0]=5;
    assert(audio_channel_map_report(&c)==AUDIO_OK);
    assert(strstr(output,"CHANNEL_MAP_SCOPE version=1 parent=9 child=7 role=0 handle=1 installation=3 result=0"));
    assert(strstr(output,"PLAN_MAP version=1 parent=9 child=7 role=0 handle=1 installation=3 anchor=48820 group=80 reservation=5750 map=05"));
    assert(strstr(output,"FIRST_MAP_BIND version=1 parent=9 child=7 role=0 handle=1 installation=3 valid=1 bound_parent=9 acb=0 head=1 revision=1 effective=900 begin=999 begin_fine=20"));
    assert(strstr(output,"FIRST_EVENT_MAP version=1") && strstr(output,"STARTUP_EVENT_MAP version=1") && strstr(output,"CURRENT_MAP version=1"));
    assert(strstr(output,"local=1000 local_fine=145 begin=999 begin_fine=20") && strstr(output,"selected=03000000000000000000 live=03000000000000000000 irq=0"));
    used=0;output[0]=0;c.build.map_installation=2;
    assert(audio_channel_map_report(&c)==AUDIO_E_STALE && !strstr(output,"FIRST_EVENT_MAP "));
    puts("Retired channel map report ownership and actual row serialization: PASS (modeled native getters)");return 0;
}
