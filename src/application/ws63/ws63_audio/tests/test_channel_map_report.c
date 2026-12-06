#include "audio_channel_map_report.h"
#include "ws63_native_map.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static char output[32768];static size_t used;static int in_irq;static long tid=15;
static unsigned historical_reads,live_reads;
static uint8_t arb_end=1;
static unsigned irq_depth,map_reads_disabled;
unsigned osal_irq_lock(void){return irq_depth++;}
void osal_irq_restore(unsigned key){assert(irq_depth==key+1u);irq_depth=key;}
uint64_t uapi_tcxo_get_us(void){return 2000;}
audio_result ws63_native_llcp_open_map_read(uint16_t a,uint32_t g,ws63_open_map_status *o)
{assert(!in_irq && tid==15 && a==0 && g==9);*o=(ws63_open_map_status){.generation=g,.scope=7,.serial=4,.procedure=1,
    .deferred=1,.restores=arb_end==1,.ended=arb_end,.started_us=1000,.deadline_us=2000000,.released_us=1400};return AUDIO_OK;}
int osal_in_interrupt(void){return in_irq;}
long osal_get_current_tid(void){return tid;}
audio_result ws63_native_llcp_map_snapshot(uint16_t a,uint32_t g,ws63_native_map_snapshot *m)
{assert(a==0 && g==9 && !map_reads_disabled);++live_reads;*m=(ws63_native_map_snapshot){.generation=g,.revision=1,.instant=900,.late=1,.approved=1};return AUDIO_OK;}
audio_result ws63_native_llcp_map_revision(uint16_t a,uint32_t g,uint32_t rev,ws63_native_map_snapshot *m)
{assert(rev==1);return ws63_native_llcp_map_snapshot(a,g,m);}
audio_result ws63_native_llcp_map_transition(uint16_t a,uint32_t g,uint32_t rev,audio_map_transition *t)
{assert(a==0 && g==9 && rev==1);*t=(audio_map_transition){.revision=1,.instant=900,.approved=1,.settled=1};return AUDIO_OK;}
audio_result ws63_native_llcp_map_retained(uint16_t a,uint32_t g,uint32_t rev,ws63_native_map_snapshot *m,audio_map_transition *t)
{assert(!in_irq && tid==15 && a==0 && g==9 && rev<=1 && !map_reads_disabled);++historical_reads;
 *m=(ws63_native_map_snapshot){.generation=g,.revision=1,.instant=900,.late=1,.approved=1};
 if(rev){assert(t);*t=(audio_map_transition){.revision=1,.instant=900,.approved=1,.settled=1};}return AUDIO_OK;}
int osal_printk(const char *fmt,...)
{
    assert(!in_irq && tid==15);va_list a;va_start(a,fmt);
    int n=vsnprintf(output+used,sizeof(output)-used,fmt,a);va_end(a);
    assert(n>=0 && (size_t)n<sizeof(output)-used);used+=(size_t)n;return n;
}
audio_result ws63_native_iob_map_status(uint16_t h,uint32_t g,ws63_iob_map_status *s)
{assert(h==1 && g==9);*s=(ws63_iob_map_status){.generation=9,.events=9,.startup_count=8};return AUDIO_OK;}
audio_result ws63_native_iob_event_anomaly_read(uint16_t h,uint32_t g,uint32_t install,ws63_iob_event_anomaly *a)
{ (void)h;(void)g;(void)install;*a=(ws63_iob_event_anomaly){0};return AUDIO_OK; }
audio_result ws63_native_iob_cancel_read(uint16_t h,uint32_t g,uint32_t install,ws63_iob_cancel_trace *t)
{ assert(h==1 && g==9 && install==3 && !in_irq && tid==15);
  *t=(ws63_iob_cancel_trace){0};return AUDIO_OK; } /* No cancellation exercised by this map fixture. */
audio_result ws63_native_iob_events_read(uint16_t h,uint32_t g,uint32_t install,ws63_native_event_fence *f)
{assert(h==1 && g==9 && install==3 && !in_irq && tid==15);*f=(ws63_native_event_fence){.next_group=9,.settled_before=9,.normal=9};return AUDIO_OK;}
audio_result ws63_native_iob_first_parent_read(uint16_t h,uint32_t g,ws63_iob_map_trace *header,ws63_iob_first_parent *p)
{
    assert(h==1 && g==9 && !in_irq && tid==15);*header=(ws63_iob_map_trace){.generation=g,.installation=3};
    *p=(ws63_iob_first_parent){.captured=1,.snapshot={.generation=g,.revision=1,.instant=900,.approved=1,.late=1},
        .transition={.revision=1,.instant=900,.approved=1,.settled=1}};return AUDIO_OK;
}
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
audio_result ws63_native_iob_selected_parent_read(uint16_t h,uint32_t g,uint32_t install,unsigned index,
    ws63_iob_map_trace *header,ws63_iob_first_parent *p)
{
    assert(install==3 && !index);return ws63_native_iob_first_parent_read(h,g,header,p);
}
#endif
audio_result ws63_native_iob_map_trace_read(uint16_t h,uint32_t g,unsigned kind,unsigned i,
    ws63_iob_map_trace *s,ws63_iob_event_observation *o)
{
    assert(h==1 && g==9);*s=(ws63_iob_map_trace){.generation=g,.installation=3};
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    s->changes=s->used=1;
#endif
    if(o){*o=(ws63_iob_event_observation){.ordinal=kind==WS63_IOB_MAP_CURRENT?9:i+1,
        .local_tick=1000,.remote_tick=999,.fine=145,.remote_fine=20,.reference_sequence=10,.span_us=6000,
        .revision=1,.instant=900,.map_before_native=1,.map_after_native=1,.lm_after_native=1};o->sed_map[0]=o->live_map[0]=3;}
    return AUDIO_OK;
}
int main(void)
{
    ws63_native_channel c={.state=WS63_CHANNEL_LINK_READY,.task=15,.generation=9,.epoch=7,.handle=1};
    assert(audio_channel_map_report(&c)==AUDIO_E_BUSY && !used);
    assert(audio_channel_clock_retry_report(&c)==AUDIO_E_BUSY && !used);
    c.state=WS63_CHANNEL_CLOSED;c.native_retired=1;
    c.build.map_installation=3;
    in_irq=1;assert(audio_channel_map_report(&c)==AUDIO_E_CONTEXT && !used);in_irq=0;
    in_irq=1;assert(audio_channel_clock_retry_report(&c)==AUDIO_E_CONTEXT && !used);in_irq=0;
    tid=9;assert(audio_channel_map_report(&c)==AUDIO_E_CONTEXT && !used);tid=15;
    tid=9;assert(audio_channel_clock_retry_report(&c)==AUDIO_E_CONTEXT && !used);tid=15;
    const char *hex="0101b4be000050002e007d007d00010000000000002456341256341200f040011410270071024739ca850b11555555005555550001016807";
    uint8_t wire[56];for(unsigned i=0;i<56;i++){unsigned v=0;assert(sscanf(hex+2*i,"%2x",&v)==1);wire[i]=(uint8_t)v;}
    assert(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,wire,sizeof(wire),&c.wire)==AUDIO_OK);
    c.plan.config.first_map=(ws63_first_map){.generation=9,.valid=1,.head_revision=1,.revision=1,.instant=900,.local_begin={999,20},.span_us=6000};
    c.plan.config.reservation_ticks=46;c.plan.config.sed_map[0]=5;
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    c.initial_plan.wire=c.wire;c.initial_plan.installation=3;c.initial_plan.reservation_ticks=46;
    c.initial_plan.sed_map[0]=5;c.initial_plan.captured=1;
#endif
    c.clock_retry=(ws63_channel_clock_retry){.count=2,.first_us=100,.last_us=120,.deadline_us=1500,
        .handle=1,.reference=88,.stage=3,.native_status=-1,.result=AUDIO_E_TIMEOUT};
    assert(audio_channel_clock_retry_report(&c)==AUDIO_OK);
    assert(strstr(output,"OPEN_CLOCK_RETRY version=1 parent=9 child=7 count=2 first_us=100 last_us=120 deadline_us=1500 handle=1 reference=88 stage=3 published=0 native_status=-1 result=-8 irq=0"));
    assert(audio_channel_map_report(&c)==AUDIO_OK);
    assert(strstr(output,"CHANNEL_MAP_SCOPE version=1 parent=9 child=7 role=0 handle=1 installation=3 result=0"));
    assert(strstr(output,"FIRST_PARENT_MAP version=1 parent=9 child=7 role=0 handle=1 installation=3 result=0 revision=1 effective=900"));
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    assert(strstr(output,"SELECTED_PARENT_MAP version=1 parent=9 child=7 role=0 handle=1 installation=3 index=0 result=0 revision=1 effective=900"));
#endif
    assert(strstr(output,"PLAN_MAP version=1 parent=9 child=7 role=0 handle=1 installation=3 anchor=48820 group=80 reservation=5750 map=05"));
    assert(strstr(output,"FIRST_MAP_BIND version=1 parent=9 child=7 role=0 handle=1 installation=3 valid=1 bound_parent=9 acb=0 head=1 revision=1 effective=900 begin=999 begin_fine=20"));
    assert(strstr(output,"FIRST_EVENT_MAP version=1") && strstr(output,"STARTUP_EVENT_MAP version=1") && strstr(output,"CURRENT_MAP version=1"));
    assert(strstr(output,"local=1000 local_fine=145 begin=999 begin_fine=20") && strstr(output,"selected=03000000000000000000 live=03000000000000000000 irq=0"));
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    used=0;output[0]=0;++c.wire.instant;c.plan.config.sed_map[0]=9;c.plan.config.reservation_ticks=47;
    assert(audio_channel_map_report(&c)==AUDIO_OK);
    assert(strstr(output,"PLAN_MAP version=1 parent=9 child=7 role=0 handle=1 installation=3 anchor=48820 group=80 reservation=5750 map=05"));
    assert(strstr(output,"CURRENT_PLAN_MAP version=1 parent=9 child=7 role=0 handle=1 installation=3 anchor=48821 group=80 reservation=5875 map=09"));
    used=0;output[0]=0;c.initial_plan.captured=0;
    assert(audio_channel_map_report(&c)==AUDIO_E_STALE && !strstr(output,"FIRST_EVENT_MAP "));
    used=0;output[0]=0;c.initial_plan.captured=1;c.initial_plan.installation=2;
    assert(audio_channel_map_report(&c)==AUDIO_E_STALE && !strstr(output,"FIRST_EVENT_MAP "));
    c.initial_plan.installation=3;--c.wire.instant;c.plan.config.sed_map[0]=5;c.plan.config.reservation_ticks=46;
#endif
    used=0;output[0]=0;c.build.map_installation=2;
    assert(audio_channel_map_report(&c)==AUDIO_E_STALE && !strstr(output,"FIRST_EVENT_MAP "));
    used=0;output[0]=0;c.build.map_installation=3;c.state=WS63_CHANNEL_FAULTED;c.fault=AUDIO_E_STALE;
    ws63_iob_rx_phase_stats p={.generation=9,.start_fault={.stage=WS63_START_FIRST_MAP,
        .error=AUDIO_E_STALE,.local=1000,.fine=20,.expected=999,.info_valid=1,
        .first_map_observed_valid=1,.first_map_observed={.revision=2,.instant=950,.remote_begin={999,20}}}};
    p.start_fault.first_map_observed.sed_map[0]=6;
    assert(audio_channel_map_report(&c)==AUDIO_E_BUSY && !used);
    in_irq=1;assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_E_CONTEXT && !used);in_irq=0;
    tid=99;assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_E_CONTEXT && !used);tid=15;
    c.owned=1;assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_E_BUSY && !used);c.owned=0;
    c.native_retired=0;assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_E_BUSY && !used);c.native_retired=1;
    p.generation=8;assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_E_STALE && !used);p.generation=9;
    p.acquire_fault=(ws63_iob_acquire_fault){.generation=9,.installation=2,.reason=4};
    assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_E_STALE && !used);
    p.acquire_fault=(ws63_iob_acquire_fault){0};
    unsigned live_before=live_reads;
    arb_end=2;
    assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_OK && historical_reads==2 && live_reads==live_before);
    assert(strstr(output,"CHANNEL_MAP_FAULT version=1 parent=9 child=7 role=0 handle=1 installation=3 fault=-7"));
    assert(strstr(output,"ACQUISITION_FAULT version=2 parent=9 child=7 role=0 handle=1 installation=3 observed=0 reason=0"));
    assert(strstr(output,"FIRST_MAP_REJECT version=1 parent=9 child=7 role=0 handle=1 installation=3 observed=1 revision=2 effective=950"));
    assert(strstr(output,"selection_only=1 selected=06000000000000000000") && !strstr(output,"SERVICE_CHANNEL_RETIRED "));
    assert(!strstr(output,"CHANNEL_MAP_REJECT "));
    used=0;output[0]=0;
    p.start_fault=(ws63_iob_start_fault){.stage=WS63_START_EVENT_MAP,.error=AUDIO_E_STALE,.event=2631,
        .map_reject={.stage=WS63_MAP_REJECT_REFERENCE,.checked_us=101000,.reference_us=999,
            .reference_sequence=42,.reference_interval=80,.live_interval=80,.count=4,.truncated=1,.oldest_instant=208400,
            .latest_revision=26,.timeline_latest_us=920}};
    assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_OK && live_reads==live_before);
    assert(strstr(output,"CHANNEL_MAP_REJECT version=1 parent=9 child=7 role=0 handle=1 installation=3 event=2631 step=3 error=-7 checked_us=101000 reference_us=999 sequence=42"));
    assert(strstr(output,"remote_valid=0 remote=0 remote_fine=0 history=4 truncated=1 oldest=208400 latest=26 latest_us=920 timeline_fault=0 irq=0"));
    assert(!strstr(output,"CHANNEL_MAP_ACK_PATH "));
    used=0;output[0]=0;p.start_fault.map_reject.stage=WS63_MAP_REJECT_TIMELINE;
    p.start_fault.map_reject.ack_revision=26;p.start_fault.map_reject.ack_instant=231000;
    p.start_fault.map_reject.ack_path=(ws63_map_ack_path){.tx_seen=1,.tx_reference=42,.unmatched_tx=1,
        .refresh_paths=WS63_MAP_REFRESHED_EM};
    p.start_fault.map_reject.txpd=(ws63_map_txpd_snapshot){.state=WS63_MAP_TXPD_COMPLETE,.walked=2,.matches=1,
        .position=1,.head_index=4,.head_status10=128,.index=5,.payload=1024,.status8=8192,.status10=4,.descriptor=204};
    p.start_fault.map_reject.tx_now=(ws63_map_tx_cursor){.valid=1,.pointer=204,.event=83,.reference=42,.returned=82,
        .selected_valid=1,.selected_payload=1024,.selected_status10=4};
    p.start_fault.map_reject.tx_refresh=(ws63_map_tx_cursor){.valid=1,.pointer=204,.event=80,.reference=40,.returned=80,
        .payload=1024,.selected_valid=1,.selected_payload=1024};
    assert(audio_channel_map_fault_report(&c,AUDIO_OK,&p)==AUDIO_OK);
    assert(strstr(output,"CHANNEL_MAP_ACK_PATH version=2 parent=9 child=7 role=0 handle=1 installation=3 event=2631 revision=26 instant=231000 tx_seen=1 tx_ref=42 unmatched=1 action=0 action_ref=0 approved=0 refresh_paths=2 irq=0"));
    assert(strstr(output,"CHANNEL_MAP_TXPD version=1 parent=9 child=7 role=0 handle=1 installation=3 event=2631 revision=26 instant=231000 state=1 walked=2 matches=1 head=4 head_status10=128 position=1 index=5 payload=1024 status8=8192 status10=4 irq=0"));
    assert(strstr(output,"CHANNEL_MAP_TX_CURSOR version=1 parent=9 child=7 role=0 handle=1 installation=3 event=2631 revision=26 instant=231000 descriptor=204 now_valid=1 now_ptr=204 now_event=83 now_ref=42 now_return=82 now_selected=1 now_payload=1024 now_status10=4 refresh_valid=1 refresh_ptr=204 refresh_event=80 refresh_ref=40 refresh_return=80 refresh_selected=1 refresh_cursor_payload=1024 refresh_status10=0 refresh_payload=1024 irq=0"));
    static ws63_service_channel service;audio_as_owner owner={0};
    service.owner=&owner;service.task=15;service.generation=9;service.open_admission.epoch=7;
    service.open_admission.deadline_us=2001000;service.deadline_us=9001000;
    service.open_admission.have_terminal=1;service.open_admission.terminal.result=AUDIO_E_TIMEOUT;
    service.open_admission.terminal.map.timeline_fault=AUDIO_E_BUSY;
    service.open_admission.terminal.map.generation=9;
    used=0;output[0]=0;service.native.owned=1;
    assert(audio_channel_open_admission_report(&service)==AUDIO_E_BUSY && !used && !service.open_admission.reported);
    service.native.owned=0;in_irq=1;
    assert(audio_channel_open_admission_report(&service)==AUDIO_E_CONTEXT && !used);in_irq=0;
    tid=99;assert(audio_channel_open_admission_report(&service)==AUDIO_E_CONTEXT && !used);tid=15;
    assert(audio_channel_open_admission_report(&service)==AUDIO_OK && service.open_admission.reported);
    assert(strstr(output,"OPEN_ADMISSION_SCOPE version=1 parent=9 epoch=7 role=0 acb=0 deadline_us=2001000"));
    assert(strstr(output,"OPEN_ADMISSION_SAMPLE version=1 parent=9 epoch=7 slot=1 stage=0 result=-8"));
    assert(strstr(output,"timeline_fault=-4") && strstr(output,"OPEN_ADMISSION_REFERENCE "));
    size_t once=used;assert(audio_channel_open_admission_report(&service)==AUDIO_OK && used==once);
    static audio_channel_parent_snapshot saved;
    c.state=WS63_CHANNEL_LINK_READY;
    assert(audio_channel_map_capture(&c,&saved)==AUDIO_E_BUSY && !saved.captured);
    c.state=WS63_CHANNEL_CLOSED;c.fault=AUDIO_OK;arb_end=1;
    in_irq=1;assert(audio_channel_map_capture(&c,&saved)==AUDIO_E_CONTEXT && !saved.captured);in_irq=0;
    assert(audio_channel_map_capture(&c,&saved)==AUDIO_OK && saved.captured && saved.count==1 && saved.latest==1 &&
        saved.captured_us==2000 && saved.generation==9 && saved.epoch==7 && saved.installation==3);
    unsigned captured_reads=historical_reads;map_reads_disabled=1;
    assert(audio_channel_map_capture(&c,&saved)==AUDIO_OK && historical_reads==captured_reads);
    used=0;output[0]=0;
    assert(audio_channel_map_report_saved(&c,&saved)==AUDIO_OK && historical_reads==captured_reads);
    assert(strstr(output,"CHANNEL_PARENT_MAP_SCOPE version=1 parent=9 child=7 role=0 handle=1 installation=3 result=0 latest=1 count=1 truncated=0"));
    saved.installation=2;
    assert(audio_channel_map_capture(&c,&saved)==AUDIO_E_STALE && saved.installation==2);
    assert(audio_channel_map_report_saved(&c,&saved)==AUDIO_E_STALE);
    puts("Retired channel map report ownership and actual row serialization: PASS (modeled native getters)");return 0;
}
