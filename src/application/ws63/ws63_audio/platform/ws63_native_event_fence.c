#include "ws63_native_event_fence.h"
#include <limits.h>

static unsigned references(uint32_t bits)
{
    unsigned n=0;
    for(unsigned i=0;i<32;i++)n+=(bits>>i)&1u;
    return n;
}
void ws63_native_event_invalid(ws63_native_event_fence *f,audio_result error)
{ if(!f->fault)f->fault=error==AUDIO_OK?AUDIO_E_DATA:error; }
static void settle(ws63_native_event_fence *f,uint8_t active)
{
    if(references(f->pending)!=active) { ws63_native_event_invalid(f,AUDIO_E_DATA);return; }
    f->active=active;
    while(f->completed&1u) {
        f->completed>>=1;f->pending>>=1;++f->settled_before;
    }
}
void ws63_native_event_program(ws63_native_event_fence *f,uint64_t group,int cancelled,uint8_t active)
{
    if(f->fault)return;
    if(group!=f->next_group || group==UINT64_MAX || f->next_group<f->settled_before || (cancelled!=0 && cancelled!=1)) {
        ws63_native_event_invalid(f,AUDIO_E_STALE);return;
    }
    if(f->next_group-f->settled_before>=32u) { ws63_native_event_invalid(f,AUDIO_E_RESOURCE);return; }
    uint32_t bit=UINT32_C(1)<<(unsigned)(group-f->settled_before);
    if(cancelled) {
        if(f->cancelled==UINT32_MAX) { ws63_native_event_invalid(f,AUDIO_E_RESOURCE);return; }
        ++f->cancelled;f->completed|=bit;
    } else f->pending|=bit;
    ++f->next_group;settle(f,active);
}
void ws63_native_event_complete(ws63_native_event_fence *f,uint16_t event,unsigned kind,uint8_t active)
{
    if(f->fault)return;
    unsigned offset=(uint16_t)(event-(uint16_t)f->settled_before);
    if(kind>WS63_EVENT_SKIPPED || offset>=32u ||
       f->settled_before>UINT64_MAX-offset || f->settled_before+offset>=f->next_group ||
       !(f->pending&(UINT32_C(1)<<offset))) {
        ws63_native_event_invalid(f,AUDIO_E_STALE);return;
    }
    uint32_t *count=kind==WS63_EVENT_NORMAL?&f->normal:kind==WS63_EVENT_LATE?&f->late:&f->skipped;
    if(*count==UINT32_MAX) { ws63_native_event_invalid(f,AUDIO_E_RESOURCE);return; }
    ++*count;f->pending&=~(UINT32_C(1)<<offset);f->completed|=UINT32_C(1)<<offset;
    settle(f,active);
}
audio_result ws63_native_event_check(const ws63_native_event_fence *f,uint64_t through,uint8_t active)
{
    if(f->fault)return f->fault;
    if(active!=f->active || references(f->pending)!=active)return AUDIO_E_DATA;
    return through<f->settled_before?AUDIO_OK:AUDIO_E_BUSY;
}
