#include "ws63_native_scheduler.h"
#include "audio_radio_time.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

extern uint8_t g_es_env[];
extern int es_elt_cmp_task_id(const void *,const void *);
extern void *list_locate(void *,int (*)(const void *,const void *),const void *);
extern int evt_sched_update_acl_param_with_instant(const uint32_t *);
extern int evt_task_comm_task_update(const void *);
#ifdef WS63_AUDIO_NATIVE_TEST
/* Host address translation models32-bit native pointers, not target layout. */
extern void *ws63_test_scheduler_pointer(uint32_t);
#else
_Static_assert(sizeof(void *)==4,"WS63 scheduler ABI requires32-bit pointers");
#endif
static uint16_t u16(const uint8_t *p)
{ return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void *pointer(const uint8_t *p)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    return ws63_test_scheduler_pointer(u32(p));
#else
    return (void *)(uintptr_t)u32(p);
#endif
}
static int overlaps(const void *a,size_t an,const void *b,size_t bn)
{ uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;return x<=y?y-x<an:x-y<bn; }
static audio_result read_locked(void *environment,ws63_native_schedule_view *out)
{
    const uint8_t *e=environment;
    if(!e || ((uintptr_t)e&3u))return AUDIO_E_ARGUMENT;
    if(e[6]!=0x83)return AUDIO_E_UNSUPPORTED;
    uint32_t id=u32(e);const uint8_t *n=list_locate(g_es_env+32,es_elt_cmp_task_id,&id);
    if(!n)return AUDIO_E_STATE;
    if(((uintptr_t)n&3u) || pointer(n+4)!=e)return AUDIO_E_STALE;
    const uint8_t *c=pointer(n+8);
    if(!c || ((uintptr_t)c&3u))return AUDIO_E_DATA;
    /* Only the existing owned periodic association. ES0 and EE2 are distinct;
     * nonzero ES modes do not consume this pending tuple in the same way. */
    if(c[25]>1 || c[26] || c[27]!=2 || c[29])return AUDIO_E_UNSUPPORTED;
    if(!u32(c+4) || u32(c+4)>UINT16_MAX || u32(n+12)>AUDIO_RADIO_MASK ||
       u16(n+26)>=125 || c[70]>1)return AUDIO_E_DATA;
    ws63_native_schedule_view v={.environment=(uintptr_t)e,.node=(uintptr_t)n,
        .configuration=(uintptr_t)c,.task_id=id,.period=u32(c+4),.tick=u32(n+12),
        .duration8_us=u32(c+8),.duration12_us=u32(c+12),.event=u16(n+24),
        .fine=u16(n+26),.processed_event=u16(c+54),.pending=c[70]};
    if(v.pending) {
        v.pending_event=u16(c+56);v.pending_period=u32(c+60);v.pending_tick=u32(c+64);v.pending_fine=u16(c+68);
        if(!v.pending_period || v.pending_period>UINT16_MAX || v.pending_tick>AUDIO_RADIO_MASK ||
           (v.pending_fine>=125 && v.pending_fine!=UINT16_MAX))return AUDIO_E_DATA;
    }
    *out=v;return AUDIO_OK;
}
static int same(const ws63_native_schedule_view *a,const ws63_native_schedule_view *b)
{
    return a->environment==b->environment && a->node==b->node && a->configuration==b->configuration &&
        a->task_id==b->task_id && a->period==b->period && a->tick==b->tick &&
        a->duration8_us==b->duration8_us && a->duration12_us==b->duration12_us &&
        a->event==b->event && a->fine==b->fine && a->processed_event==b->processed_event &&
        a->pending==b->pending && a->pending_event==b->pending_event &&
        a->pending_period==b->pending_period && a->pending_tick==b->pending_tick && a->pending_fine==b->pending_fine;
}
audio_result ws63_native_schedule_read(void *environment,ws63_native_schedule_view *out)
{
    if(!out || !environment || overlaps(out,sizeof(*out),environment,368))return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();ws63_native_schedule_view v;audio_result r=read_locked(environment,&v);
    if(r==AUDIO_OK && (overlaps(out,sizeof(*out),(const void *)v.node,32) ||
       overlaps(out,sizeof(*out),(const void *)v.configuration,72)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)*out=v;
    osal_irq_restore(k);return r;
}
static void put32(uint8_t *p,uint32_t value)
{ for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(value>>(i*8u)); }
static int template_matches(const ws63_native_schedule_view *v,const ws63_native_schedule_template *t)
{
    const uint8_t *c=(const uint8_t *)v->configuration,*p=t->bytes;
    /* Original ctor: type0x83, EE2, priority table index5. The full native
     * API rewrites raw16/flags24/25 as well; don't restore stale captured flags.
     * Runtime priority aging is NOT compared with constructor-time priority. */
    return u32(p)==v->task_id && p[28]==0x83 && p[30]==2 && p[31]==5 &&
        u32(p+20)==u32(c+16) && u16(p+24)==u16(c+20) &&
        p[29]==c[22] && p[30]==c[23] && p[32]==c[29] && p[33]==c[24] && p[34]==c[25];
}
/* Pinned native32B copies retain node+8 (shared72B config). No immediate
 * geometry write while an owned copy survives in native copy lists +44/+56/+68,
 * or while actual native programming still holds task byte7. This is only a
 * local-reference gate, NOT a peer instant/map/security/whole-update proof.
 * Native list traversal retains its explicitly unknown full WCET bound. */
static audio_result geometry_references(const ws63_native_schedule_view *view)
{
    const uint8_t *e=(const uint8_t *)view->environment;
    if(e[7])return AUDIO_E_BUSY;
    const uint32_t id=view->task_id;
    const unsigned lists[]={44,56,68};
    for(unsigned i=0;i<3;i++)if(list_locate(g_es_env+lists[i],es_elt_cmp_task_id,&id))return AUDIO_E_BUSY;
    return AUDIO_OK;
}
static int geometry_same(const ws63_native_geometry_request *a,const ws63_native_geometry_request *b)
{ return a->period==b->period && a->duration8_us==b->duration8_us &&
    a->duration12_us==b->duration12_us && a->deadline_us==b->deadline_us; }
audio_result ws63_native_schedule_geometry(void *environment,const ws63_native_schedule_view *expected,
    const ws63_native_schedule_template *captured,const ws63_native_geometry_request *request,
    ws63_native_geometry_guard guard,void *user,uint8_t *retained)
{
    if(!environment || !expected || !captured || !request || !guard || !retained)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    /* Owned adapter policy, not standard or universal hardware limits. */
    if(!request->period || request->period>AUDIO_RADIO_PROJECTION_MAX_TICKS || !request->deadline_us ||
       !request->duration8_us || !request->duration12_us || request->duration8_us%125u || request->duration12_us%125u ||
       request->duration8_us>(uint64_t)request->period*125u || request->duration12_us>(uint64_t)request->period*125u)
        return AUDIO_E_ARGUMENT;
    const void *inputs[]={expected,captured,request,retained};
    const size_t sizes[]={sizeof(*expected),sizeof(*captured),sizeof(*request),1};
    for(unsigned i=0;i<4;i++) {
        if(overlaps(inputs[i],sizes[i],environment,368))return AUDIO_E_ARGUMENT;
        for(unsigned j=0;j<i;j++)if(overlaps(inputs[i],sizes[i],inputs[j],sizes[j]))return AUDIO_E_ARGUMENT;
    }
    unsigned key=osal_irq_lock();ws63_native_schedule_view before,after;
    audio_result result=read_locked(environment,&before);
    if(result==AUDIO_OK)for(unsigned i=0;i<4;i++)if(
        overlaps(inputs[i],sizes[i],(const void *)before.node,32) ||
        overlaps(inputs[i],sizes[i],(const void *)before.configuration,72))result=AUDIO_E_ARGUMENT;
    if(result==AUDIO_OK && *retained)result=AUDIO_E_STATE;
    if(result==AUDIO_OK && !same(&before,expected))result=AUDIO_E_STALE;
    if(result==AUDIO_OK && before.pending)result=AUDIO_E_BUSY;
    if(result==AUDIO_OK && !template_matches(&before,captured))result=AUDIO_E_STALE;
    if(result==AUDIO_OK)result=geometry_references(&before);
    uint64_t entered=0,checked=0;
    if(result==AUDIO_OK) {
        entered=uapi_tcxo_get_us();
        if(!entered)result=AUDIO_E_DATA;
        else if(entered>=request->deadline_us)result=AUDIO_E_TIMEOUT;
        else if(request->deadline_us-entered>2000000u)result=AUDIO_E_ARGUMENT;
    }
    if(result!=AUDIO_OK){osal_irq_restore(key);return result;}
    ws63_native_schedule_template parameters=*captured;
    ws63_native_geometry_request frozen=*request;
    result=guard(user,0);
    if(result==AUDIO_OK)result=read_locked(environment,&after);
    if(result==AUDIO_OK && (!same(&before,&after) || !same(&after,expected) ||
       memcmp(captured,&parameters,sizeof(parameters)) || !geometry_same(request,&frozen) ||
       !template_matches(&after,captured)))result=AUDIO_E_STALE;
    if(result==AUDIO_OK)result=geometry_references(&after);
    if(result==AUDIO_OK) {
        checked=uapi_tcxo_get_us();
        if(!checked || checked<entered)result=AUDIO_E_DATA;
        else if(checked>=frozen.deadline_us)result=AUDIO_E_TIMEOUT;
    }
    if(result==AUDIO_OK) {
        uint32_t original_geometry[]={u32(parameters.bytes+8),u32(parameters.bytes+12),u32(parameters.bytes+16)};
        put32(parameters.bytes+8,frozen.period);put32(parameters.bytes+12,frozen.duration8_us);
        put32(parameters.bytes+16,frozen.duration12_us);
        *retained=1; /* original API can mutate before any failing return */
        result=evt_task_comm_task_update(parameters.bytes)?AUDIO_E_RESOURCE:AUDIO_OK;
        if(result==AUDIO_OK)result=guard(user,1);
        if(result==AUDIO_OK)result=read_locked(environment,&after);
        ws63_native_schedule_view wanted=before;
        wanted.period=frozen.period;wanted.duration8_us=frozen.duration8_us;wanted.duration12_us=frozen.duration12_us;
        for(unsigned i=0;i<3;i++)put32(parameters.bytes+8u+4u*i,original_geometry[i]);
        if(result==AUDIO_OK && (!same(&after,&wanted) || !template_matches(&after,captured) ||
           memcmp(captured,&parameters,sizeof(parameters)) || !geometry_same(request,&frozen)))result=AUDIO_E_DATA;
        if(result==AUDIO_OK && geometry_references(&after)!=AUDIO_OK)result=AUDIO_E_STATE;
        if(result==AUDIO_OK) {
            uint64_t finished=uapi_tcxo_get_us();
            if(!finished || finished<checked)result=AUDIO_E_DATA;
            else if(finished>=frozen.deadline_us)result=AUDIO_E_TIMEOUT;
        }
    }
    osal_irq_restore(key);return result;
}
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
static ws63_schedule_cursor cursor(const ws63_native_schedule_view *v)
{
    return (ws63_schedule_cursor){.period=v->period,.tick=v->tick,.duration8_us=v->duration8_us,
        .duration12_us=v->duration12_us,.pending_period=v->pending_period,.pending_tick=v->pending_tick,
        .event=v->event,.fine=v->fine,.processed_event=v->processed_event,
        .pending_event=v->pending_event,.pending_fine=v->pending_fine,.pending=v->pending};
}
static uint32_t difference(const ws63_native_schedule_view *a,const ws63_native_schedule_view *b)
{
    return ((uint32_t)(a->environment!=b->environment)<<0)|((uint32_t)(a->node!=b->node)<<1)|
        ((uint32_t)(a->configuration!=b->configuration)<<2)|((uint32_t)(a->task_id!=b->task_id)<<3)|
        ((uint32_t)(a->period!=b->period)<<4)|((uint32_t)(a->tick!=b->tick)<<5)|
        ((uint32_t)(a->duration8_us!=b->duration8_us)<<6)|((uint32_t)(a->duration12_us!=b->duration12_us)<<7)|
        ((uint32_t)(a->event!=b->event)<<8)|((uint32_t)(a->fine!=b->fine)<<9)|
        ((uint32_t)(a->processed_event!=b->processed_event)<<10)|((uint32_t)(a->pending!=b->pending)<<11)|
        ((uint32_t)(a->pending_event!=b->pending_event)<<12)|((uint32_t)(a->pending_period!=b->pending_period)<<13)|
        ((uint32_t)(a->pending_tick!=b->pending_tick)<<14)|((uint32_t)(a->pending_fine!=b->pending_fine)<<15);
}
#define S_STAGE(n) do {if(trace)trace->stage=(n);} while(0)
#define S_READ(bit) do {if(trace && r==AUDIO_OK){trace->current=cursor(&current);trace->seen|=(bit);}} while(0)
#define S_DIFF(v) do {if(trace)trace->mismatch=difference(&current,(v));} while(0)
static audio_result future_owned(void *environment,const ws63_native_schedule_view *expected,
    const ws63_native_schedule_request *request,ws63_native_schedule_guard guard,void *user,uint8_t *retained,
    ws63_schedule_attempt *trace,uint8_t *observed)
#else
#define S_STAGE(n) ((void)0)
#define S_READ(bit) ((void)0)
#define S_DIFF(v) ((void)0)
audio_result ws63_native_schedule_future(void *environment,const ws63_native_schedule_view *expected,
    const ws63_native_schedule_request *request,ws63_native_schedule_guard guard,void *user,uint8_t *retained)
#endif
{
    if(!environment || !expected || !request || !guard || !retained ||
       overlaps(retained,1,environment,368) || overlaps(retained,1,expected,sizeof(*expected)) ||
       overlaps(retained,1,request,sizeof(*request)))return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!request->period || request->period>AUDIO_RADIO_PROJECTION_MAX_TICKS ||
       request->tick>AUDIO_RADIO_MASK || request->fine>=125 || !request->deadline_us)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();ws63_native_schedule_view current;audio_result r=read_locked(environment,&current);
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    if(trace) {
        if(r!=AUDIO_OK) {osal_irq_restore(k);return r;}
        if(overlaps(trace,sizeof(*trace),(const void *)current.node,32) ||
           overlaps(trace,sizeof(*trace),(const void *)current.configuration,72)) {osal_irq_restore(k);return AUDIO_E_ARGUMENT;}
        uint8_t outer=trace->publication_stage;memset(trace,0,sizeof(*trace));trace->publication_stage=outer;
        trace->expected=cursor(expected);*observed=1;
    }
#endif
    S_STAGE(2);S_READ(1);
    if(r==AUDIO_OK) {S_STAGE(3);S_DIFF(expected);if(!same(&current,expected))r=AUDIO_E_STALE;}
    if(r==AUDIO_OK)S_STAGE(4);
    if(r==AUDIO_OK && (overlaps(retained,1,(const void *)current.node,32) ||
       overlaps(retained,1,(const void *)current.configuration,72)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK)S_STAGE(5);
    if(r==AUDIO_OK && current.pending)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        S_STAGE(6);
        uint16_t events=(uint16_t)(request->event-current.event);
        uint32_t ticks=(request->tick-current.tick)&AUDIO_RADIO_MASK;
        if(!events || events>=0x8000u || !ticks || ticks>AUDIO_RADIO_PROJECTION_MAX_TICKS)r=AUDIO_E_STALE;
    }
    uint64_t before=0;
    if(r==AUDIO_OK) {S_STAGE(7);before=uapi_tcxo_get_us();if(!before)r=AUDIO_E_DATA;}
    if(r==AUDIO_OK) {S_STAGE(8);r=guard(user);}
    if(r==AUDIO_OK) {
        S_STAGE(9);r=read_locked(environment,&current);S_READ(2);
        if(r==AUDIO_OK) {S_STAGE(10);S_DIFF(expected);if(!same(&current,expected))r=AUDIO_E_STALE;}
    }
    if(r==AUDIO_OK) {
        S_STAGE(11);
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now<before)r=AUDIO_E_DATA;
        else if(now>=request->deadline_us)r=AUDIO_E_TIMEOUT;
        else if(request->deadline_us-now>2000000u)r=AUDIO_E_ARGUMENT;
    }
    if(r==AUDIO_OK) {
        S_STAGE(12);
        uint32_t words[4]={current.task_id,request->period,request->tick,
            (uint32_t)request->fine|((uint32_t)request->event<<16)};
        *retained=1; /* Nothing below may grant retry/free permission. */
        if(evt_sched_update_acl_param_with_instant(words))r=AUDIO_E_RESOURCE;
        else {
            S_STAGE(13);r=read_locked(environment,&current);S_READ(4);
            ws63_native_schedule_view staged=*expected;staged.pending=1;
            staged.pending_period=request->period;staged.pending_tick=request->tick;
            staged.pending_event=request->event;staged.pending_fine=request->fine;
            if(r==AUDIO_OK)S_DIFF(&staged);
            if(r!=AUDIO_OK || !same(&current,&staged))r=AUDIO_E_DATA;
        }
    }
    osal_irq_restore(k);return r;
}

#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
audio_result ws63_native_schedule_future(void *env,const ws63_native_schedule_view *expected,
    const ws63_native_schedule_request *request,ws63_native_schedule_guard guard,void *user,uint8_t *retained)
{ return future_owned(env,expected,request,guard,user,retained,NULL,NULL); }
audio_result ws63_native_schedule_future_observe(void *env,const ws63_native_schedule_view *expected,
    const ws63_native_schedule_request *request,ws63_native_schedule_guard guard,void *user,uint8_t *retained,
    ws63_schedule_attempt *trace)
{
    if(!trace || !env || !expected || !request || !retained ||
       overlaps(trace,sizeof(*trace),env,368) || overlaps(trace,sizeof(*trace),expected,sizeof(*expected)) ||
       overlaps(trace,sizeof(*trace),request,sizeof(*request)) || overlaps(trace,sizeof(*trace),retained,1) ||
       overlaps(trace,sizeof(*trace),(const void *)expected->node,32) ||
       overlaps(trace,sizeof(*trace),(const void *)expected->configuration,72))return AUDIO_E_ARGUMENT;
    /* No observer writes until the ORIGINAL read has validated both live
     * output exclusions; unavailable/invalid reads leave trace unchanged. */
    uint8_t observed=0;audio_result r=future_owned(env,expected,request,guard,user,retained,trace,&observed);
    if(observed){trace->result=r;if(r==AUDIO_OK)trace->stage=14;}return r;
}
#endif
#undef S_STAGE
#undef S_READ
#undef S_DIFF
