#include "ws63_service_tx.h"
#include <string.h>
enum { PREPARED=1,ACTIVE=2 };
static int alias(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (x<y+bn && y<x+an);
}
audio_result ws63_service_tx_prepare(ws63_service_tx *s,const ws63_service_tx_plan *p,ws63_service_tx_lease *out)
{
    if(!s || !p || !out || alias(s,sizeof(*s),p,sizeof(*p)) || alias(s,sizeof(*s),out,sizeof(*out)) ||
       alias(p,sizeof(*p),out,sizeof(*out)) || !p->parent || !p->generation || !p->ticket ||
       !p->count || p->count>WS63_TX_CREDITS)return AUDIO_E_ARGUMENT;
    unsigned used=0,free_index=WS63_TX_CREDITS;
    for(unsigned n=0;n<p->count;n++) {
        if(!p->part[n].ticket || !p->part[n].length || p->part[n].length>WS63_TX_DESCRIPTOR_LENGTH_MAX)
            return AUDIO_E_ARGUMENT;
        for(unsigned m=0;m<n;m++)if(p->part[n].ticket==p->part[m].ticket)return AUDIO_E_ARGUMENT;
    }
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        const ws63_service_tx_entry *e=&s->entry[i];
        if(!e->state){if(free_index==WS63_TX_CREDITS)free_index=i;continue;}
        if(e->state>ACTIVE || !e->plan.count || e->plan.count>WS63_TX_CREDITS)return AUDIO_E_DATA;
        used+=e->plan.count;
        if(e->plan.parent!=p->parent)return AUDIO_E_STALE;
        if(e->plan.generation==p->generation && e->plan.ticket==p->ticket)return AUDIO_E_STATE;
        for(unsigned n=0;n<p->count;n++)for(unsigned m=0;m<e->plan.count;m++)
            if(p->part[n].ticket==e->plan.part[m].ticket)return AUDIO_E_STATE;
    }
    if(free_index==WS63_TX_CREDITS || used+p->count>WS63_TX_CREDITS)return AUDIO_E_NO_CREDIT;
    if(s->serial==UINT32_MAX)return AUDIO_E_RESOURCE;
    ws63_service_tx_entry *e=&s->entry[free_index];
    /* The plan cannot alias this owner. Copy it directly, reset even an
     * unused part's result, then mark the fully initialized slot prepared. */
    e->plan=*p;
    for(unsigned n=0;n<WS63_TX_CREDITS;n++)e->result[n]=AUDIO_OK;
    e->returned=0;e->serial=++s->serial;e->state=PREPARED;
    *out=(ws63_service_tx_lease){p->parent,e->serial,(uint8_t)free_index};return AUDIO_OK;
}
static audio_result change(ws63_service_tx *s,const ws63_service_tx_lease *l,int publish)
{
    if(!s || !l || alias(s,sizeof(*s),l,sizeof(*l)) || l->index>=WS63_TX_CREDITS || !l->serial)
        return AUDIO_E_ARGUMENT;
    ws63_service_tx_entry *e=&s->entry[l->index];
    if(e->state!=PREPARED || e->serial!=l->serial || e->plan.parent!=l->parent)return AUDIO_E_STALE;
    if(publish)e->state=ACTIVE;else memset(e,0,sizeof(*e));return AUDIO_OK;
}
audio_result ws63_service_tx_publish(ws63_service_tx *s,const ws63_service_tx_lease *l) { return change(s,l,1); }
audio_result ws63_service_tx_abort(ws63_service_tx *s,const ws63_service_tx_lease *l) { return change(s,l,0); }
audio_result ws63_service_tx_collected(ws63_service_tx *s,const ws63_native_tx_result *r,ws63_service_tx_completion *out)
{
    if(!s || !r || !out || alias(s,sizeof(*s),r,sizeof(*r)) || alias(s,sizeof(*s),out,sizeof(*out)) ||
       alias(r,sizeof(*r),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    if(r->generated_valid>1)return AUDIO_E_DATA;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++) {
        ws63_service_tx_entry *e=&s->entry[i];if(!e->state)continue;
        if(e->state>ACTIVE || !e->plan.count || e->plan.count>WS63_TX_CREDITS)return AUDIO_E_DATA;
        for(unsigned n=0;n<e->plan.count;n++)if(e->plan.part[n].ticket==r->ticket) {
            if(r->generation!=e->plan.parent || (r->generated_valid && r->source_generation!=e->plan.generation))
                return AUDIO_E_STALE;
            if(e->state!=ACTIVE)return AUDIO_E_STATE;
            if(e->returned&(1u<<n))return AUDIO_E_STALE;
            if(r->length!=e->plan.part[n].length)return AUDIO_E_DATA;
            if(r->result!=AUDIO_OK && r->result!=AUDIO_E_TX_UNCONFIRMED && r->result!=AUDIO_E_CANCELLED &&
               r->result!=AUDIO_E_TIMEOUT && r->result!=AUDIO_E_SECURITY)return AUDIO_E_DATA;
            e->result[n]=r->result;e->returned|=(uint8_t)(1u<<n);
            ws63_service_tx_completion done={0};
            if(e->returned==((1u<<e->plan.count)-1u)) {
                done=(ws63_service_tx_completion){e->plan.generation,e->plan.ticket,AUDIO_OK,1};
                for(unsigned m=0;m<e->plan.count;m++)if(e->result[m]!=AUDIO_OK) {
                    done.result=e->result[m];if(done.result!=AUDIO_E_TX_UNCONFIRMED)break;
                }
                memset(e,0,sizeof(*e));
            }
            *out=done;return AUDIO_OK;
        }
    }
    return AUDIO_E_STALE;
}
audio_result ws63_service_tx_quiet(const ws63_service_tx *s)
{
    if(!s)return AUDIO_E_ARGUMENT;
    for(unsigned i=0;i<WS63_TX_CREDITS;i++)if(s->entry[i].state)return AUDIO_E_BUSY;
    return AUDIO_OK;
}
