#include "ws63_native_scheduler.h"
#include "audio_radio_time.h"
#include "soc_osal.h"
#include "tcxo.h"

extern uint8_t g_es_env[];
extern int es_elt_cmp_task_id(const void *,const void *);
extern void *list_locate(void *,int (*)(const void *,const void *),const void *);
extern int evt_sched_update_acl_param_with_instant(const uint32_t *);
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
audio_result ws63_native_schedule_future(void *environment,const ws63_native_schedule_view *expected,
    const ws63_native_schedule_request *request,ws63_native_schedule_guard guard,void *user,uint8_t *retained)
{
    if(!environment || !expected || !request || !guard || !retained ||
       overlaps(retained,1,environment,368) || overlaps(retained,1,expected,sizeof(*expected)) ||
       overlaps(retained,1,request,sizeof(*request)))return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!request->period || request->period>AUDIO_RADIO_PROJECTION_MAX_TICKS ||
       request->tick>AUDIO_RADIO_MASK || request->fine>=125 || !request->deadline_us)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();ws63_native_schedule_view current;audio_result r=read_locked(environment,&current);
    if(r==AUDIO_OK && !same(&current,expected))r=AUDIO_E_STALE;
    if(r==AUDIO_OK && (overlaps(retained,1,(const void *)current.node,32) ||
       overlaps(retained,1,(const void *)current.configuration,72)))r=AUDIO_E_ARGUMENT;
    if(r==AUDIO_OK && current.pending)r=AUDIO_E_BUSY;
    if(r==AUDIO_OK) {
        uint16_t events=(uint16_t)(request->event-current.event);
        uint32_t ticks=(request->tick-current.tick)&AUDIO_RADIO_MASK;
        if(!events || events>=0x8000u || !ticks || ticks>AUDIO_RADIO_PROJECTION_MAX_TICKS)r=AUDIO_E_STALE;
    }
    uint64_t before=0;
    if(r==AUDIO_OK) { before=uapi_tcxo_get_us();if(!before)r=AUDIO_E_DATA; }
    if(r==AUDIO_OK)r=guard(user);
    if(r==AUDIO_OK) {
        r=read_locked(environment,&current);
        if(r==AUDIO_OK && !same(&current,expected))r=AUDIO_E_STALE;
    }
    if(r==AUDIO_OK) {
        uint64_t now=uapi_tcxo_get_us();
        if(!now || now<before)r=AUDIO_E_DATA;
        else if(now>=request->deadline_us)r=AUDIO_E_TIMEOUT;
        else if(request->deadline_us-now>2000000u)r=AUDIO_E_ARGUMENT;
    }
    if(r==AUDIO_OK) {
        uint32_t words[4]={current.task_id,request->period,request->tick,
            (uint32_t)request->fine|((uint32_t)request->event<<16)};
        *retained=1; /* Nothing below may grant retry/free permission. */
        if(evt_sched_update_acl_param_with_instant(words))r=AUDIO_E_RESOURCE;
        else {
            r=read_locked(environment,&current);
            ws63_native_schedule_view staged=*expected;staged.pending=1;
            staged.pending_period=request->period;staged.pending_tick=request->tick;
            staged.pending_event=request->event;staged.pending_fine=request->fine;
            if(r!=AUDIO_OK || !same(&current,&staged))r=AUDIO_E_DATA;
        }
    }
    osal_irq_restore(k);return r;
}
