#include "ws63_service_tx.h"
#include "soc_osal.h"
#include <string.h>
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
#include "tcxo.h"
static unsigned publication_irq_enabled(void)
{
#ifdef WS63_AUDIO_NATIVE_TEST
    /* Actual C native fixture asserts nested lock depth at every operation;
     * architectural MIE is checked separately in final ELF/hardware. */
    return 0;
#else
    unsigned state;__asm__ volatile ("csrr %0, mstatus" : "=r" (state));
    return state&8u;
#endif
}
#endif
static int alias(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (an && bn && x<y+bn && y<x+an);
}
static audio_result submit_periodic(ws63_service_tx *s,const ws63_service_tx_sdu *r,int bounded)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!s || !r || alias(s,sizeof(*s),r,sizeof(*r)))return AUDIO_E_ARGUMENT;
    if((r->window!=NULL)!=bounded || (!r->data && r->length) || alias(s,sizeof(*s),r->data,r->length) ||
       (r->window && alias(s,sizeof(*s),r->window,sizeof(*r->window))))return AUDIO_E_ARGUMENT;
    if(r->sdu_in_group>31)return AUDIO_E_ARGUMENT;
    /* This BN1/BN2, FT1 boundary carries ONE SDU/group.
     * The codec's wider ordinal syntax is not native multi-SDU admission. */
    if(r->sdu_in_group)return AUDIO_E_UNSUPPORTED;
    audio_iob_periodic_shape shape;audio_result result=audio_iob_periodic_shape_get(&r->geometry,0,&shape);
    if(result!=AUDIO_OK)return result;
    if(!shape.fragments || shape.fragments>WS63_TX_CREDITS)return AUDIO_E_UNSUPPORTED;
    ws63_native_tx_input input[WS63_TX_CREDITS];
    uint16_t maximum[WS63_TX_CREDITS];
    ws63_service_tx_plan plan={.parent=r->parent,.generation=r->generation,.ticket=r->ticket,.count=shape.fragments};
    for(unsigned n=0;n<shape.fragments;n++) {
        audio_iob_periodic_view v;
        result=audio_iob_periodic_sdu_view(&r->geometry,r->sdu_in_group,n,r->data,r->length,&v);
        if(result!=AUDIO_OK)return result;
        uint16_t length=(uint16_t)(v.length+sizeof(v.head));
        maximum[n]=(uint16_t)(v.data_capacity+sizeof(v.head));
        if(maximum[n]>WS63_TX_DESCRIPTOR_LENGTH_MAX)return AUDIO_E_UNSUPPORTED;
        _Static_assert(sizeof(v.head)==sizeof(input[n].prefix),"periodic view/native prefix contract");
        input[n]=(ws63_native_tx_input){.data=v.data,.ticket=r->part_ticket[n],.length=length,
            .prefix_length=sizeof(v.head)};
        memcpy(input[n].prefix,v.head,sizeof(v.head));plan.part[n]=(ws63_service_tx_part){r->part_ticket[n],length};
    }
    /* All codec/geometry work remains IRQ-enabled. The candidate only joins
     * the existing capacity -> lease -> native copy/publication -> commit.
     * No clock request, allocation, Controller program or app callback here.
     * Nested native locks restore their entry state; original final live,
     * security, slot, capacity, address and three time guards remain intact. */
    ws63_native_tx_capacity cap;
    ws63_service_tx_lease lease;
    audio_result recorded=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
    /* Exact current full single-PDU320B comparison, no FIFO or wider mode
     * capability. Reject before acquiring resources/altering owner metadata. */
    if(!bounded || shape.fragments!=1 || r->length!=320 || r->geometry.max_sdu_bytes!=320 ||
       r->geometry.max_fragment_data_bytes!=320)return AUDIO_E_UNSUPPORTED;
    unsigned key=osal_irq_lock();
    uint64_t begin=uapi_tcxo_get_us(),end=0;
    int measured=0;
    unsigned mask_invalid=publication_irq_enabled();
#ifndef WS63_AUDIO_NATIVE_TEST
    if(!(key&8u))mask_invalid=1; /* entry must be enabled for this full-bracket comparison */
#endif
#endif
    result=ws63_native_tx_capacity_get(r->handle,r->parent,&cap);
    if(result!=AUDIO_OK)goto done;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
    measured=1; /* actual native owner/context verified before diagnostic writes */
#endif
    if(cap.paused){result=AUDIO_E_STATE;goto done;}
    if(cap.free<shape.fragments){result=AUDIO_E_NO_CREDIT;goto done;}
    for(unsigned n=0;n<shape.fragments;n++)if(maximum[n]>cap.maximum_sdu){result=AUDIO_E_UNSUPPORTED;goto done;}
    result=ws63_service_tx_prepare(s,&plan,&lease);if(result!=AUDIO_OK)goto done;
    if(bounded)result=shape.fragments==1?ws63_native_tx_submit_input_window(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us,r->window):ws63_native_tx_submit_pair_window(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us,r->window);
    else result=shape.fragments==1?ws63_native_tx_submit_input_origin(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us):ws63_native_tx_submit_pair(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us);
    recorded=result==AUDIO_OK?ws63_service_tx_publish(s,&lease):ws63_service_tx_abort(s,&lease);
    if(recorded!=AUDIO_OK)result=AUDIO_E_DATA; /* accepted resources NEVER aborted */
done:
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
    mask_invalid|=publication_irq_enabled();end=uapi_tcxo_get_us();osal_irq_restore(key);
    /* Serialized verified Host owner only, after IRQ restore. Native/ISR never
     * consumes this diagnostic row. Bracket excludes outer lock/restore tails
     * and two TCXO call endpoints; it is not a hard interrupt-latency bound. */
    if(measured) {
        ws63_publish_atomic_trace *t=&s->publication;
        if(mask_invalid || t->calls==UINT32_MAX || !begin || end<begin || (t->parent && t->parent!=r->parent))t->invalid=1;
        else {
            ++t->calls;uint64_t span=end-begin;
            if(span>WS63_PUBLISH_ATOMIC_GATE_US)++t->over_gate;
            if(t->calls==1 || span>t->maximum_us) {
                t->maximum_us=span;t->begin_us=begin;t->end_us=end;t->parent=r->parent;
                t->generation=r->generation;t->ticket=r->ticket;t->result=result;
            }
        }
    }
#endif
    return result;
}
audio_result ws63_service_tx_submit_periodic(ws63_service_tx *s,const ws63_service_tx_sdu *r)
{return submit_periodic(s,r,1);}
audio_result ws63_service_tx_submit_periodic_fifo(ws63_service_tx *s,const ws63_service_tx_sdu *r)
{return submit_periodic(s,r,0);}
