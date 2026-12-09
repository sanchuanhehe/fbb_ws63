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
static audio_result prepare_part(const audio_iob_periodic_view *view,uint32_t ticket,
    ws63_native_tx_input *input,ws63_service_tx_part *part,uint16_t *maximum)
{
    unsigned capacity=view->data_capacity+sizeof(view->head);
    if(capacity>WS63_TX_DESCRIPTOR_LENGTH_MAX)return AUDIO_E_UNSUPPORTED;
    _Static_assert(sizeof(view->head)==sizeof(input->prefix),"periodic view/native prefix contract");
    uint16_t length=(uint16_t)(view->length+sizeof(view->head));
    *input=(ws63_native_tx_input){.data=view->data,.ticket=ticket,.length=length,
        .prefix_length=sizeof(view->head)};
    memcpy(input->prefix,view->head,sizeof(view->head));
    *part=(ws63_service_tx_part){ticket,length};*maximum=(uint16_t)capacity;
    return AUDIO_OK;
}
static __attribute__((noinline)) audio_result submit_plan(ws63_service_tx *s,const ws63_service_tx_sdu *r,
    const ws63_native_tx_pair_window *window,const ws63_service_tx_plan *plan,
    const ws63_native_tx_input *input,const uint16_t *maximum)
{
    const unsigned fragments=plan->count;
    /* All codec/geometry work remains IRQ-enabled. The candidate only joins
     * the existing capacity -> lease -> native copy/publication -> commit.
     * No clock request, allocation, Controller program or app callback here.
     * Nested native locks restore their entry state; original final live,
     * security, slot, capacity, address and three time guards remain intact. */
    ws63_native_tx_capacity cap;
    ws63_service_tx_lease lease;
    audio_result result,recorded=AUDIO_OK;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
    /* Exact current full single-PDU320B comparison, no FIFO or wider mode
     * capability. Reject before acquiring resources/altering owner metadata. */
    if(!window || fragments!=1 || r->length!=320 || r->geometry.max_sdu_bytes!=320 ||
       r->geometry.max_fragment_data_bytes!=320)return AUDIO_E_UNSUPPORTED;
    unsigned key=osal_irq_lock();
    uint64_t begin=uapi_tcxo_get_us(),end=0;
    int measured=0;
    unsigned mask_invalid=publication_irq_enabled();
#ifndef WS63_AUDIO_NATIVE_TEST
    if(!(key&8u))mask_invalid=1; /* entry must be enabled for this full-bracket comparison */
#endif
#endif
    if(!input->required_maximum) {
        result=ws63_native_tx_capacity_get(r->handle,r->parent,&cap);
        if(result!=AUDIO_OK)goto done;
#ifdef WS63_AUDIO_PCM_PUBLISH_ATOMIC
        measured=1; /* actual native owner/context verified before diagnostic writes */
#endif
        if(cap.paused){result=AUDIO_E_STATE;goto done;}
        if(cap.free<fragments){result=AUDIO_E_NO_CREDIT;goto done;}
        for(unsigned n=0;n<fragments;n++)if(maximum[n]>cap.maximum_sdu){result=AUDIO_E_UNSUPPORTED;goto done;}
    }
    result=ws63_service_tx_prepare(s,plan,&lease);if(result!=AUDIO_OK)goto done;
    if(window)result=fragments==1?ws63_native_tx_submit_input_window(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us,window):ws63_native_tx_submit_pair_window(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us,window);
    else result=fragments==1?ws63_native_tx_submit_input_origin(r->handle,r->parent,input,r->generation,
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
static audio_result submit_periodic(ws63_service_tx *s,const ws63_service_tx_sdu *r,int bounded)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!s || !r || alias(s,sizeof(*s),r,sizeof(*r)))return AUDIO_E_ARGUMENT;
    const ws63_native_tx_pair_window *window=r->window;
    if((window!=NULL)!=bounded || (!r->data && r->length) || alias(s,sizeof(*s),r->data,r->length) ||
       (window && alias(s,sizeof(*s),window,sizeof(*window))))return AUDIO_E_ARGUMENT;
    if(r->sdu_in_group>31)return AUDIO_E_ARGUMENT;
    /* This BN1/BN2, FT1 boundary carries ONE SDU/group. */
    if(r->sdu_in_group)return AUDIO_E_UNSUPPORTED;
    audio_iob_periodic_view view;
    audio_result result=audio_iob_periodic_sdu_view_bounded(&r->geometry,r->sdu_in_group,0,
        r->data,r->length,WS63_TX_CREDITS,&view);
    if(result!=AUDIO_OK)return result;
    ws63_native_tx_input input[WS63_TX_CREDITS];
    uint16_t maximum[WS63_TX_CREDITS];
    ws63_service_tx_plan plan={.parent=r->parent,.generation=r->generation,.ticket=r->ticket,.count=view.fragments};
    for(unsigned n=0;n<plan.count;n++) {
        result=prepare_part(&view,r->part_ticket[n],&input[n],&plan.part[n],&maximum[n]);
        if(result!=AUDIO_OK)return result;
        if(n+1u<plan.count) {
            result=audio_iob_periodic_sdu_view(&r->geometry,r->sdu_in_group,n+1u,r->data,r->length,&view);
            if(result!=AUDIO_OK)return result;
        }
    }
    return submit_plan(s,r,window,&plan,input,maximum);
}
audio_result ws63_service_tx_submit_periodic(ws63_service_tx *s,const ws63_service_tx_sdu *r)
{return submit_periodic(s,r,1);}
audio_result ws63_service_tx_submit_periodic_fifo(ws63_service_tx *s,const ws63_service_tx_sdu *r)
{return submit_periodic(s,r,0);}
audio_result ws63_service_tx_prepare_periodic_view(const ws63_service_tx_sdu *r,
    const audio_iob_periodic_view *view,ws63_service_tx_prepared_sdu *out)
{
    if(view->fragments!=1 || view->length!=r->length || view->data!=(r->length?r->data:NULL))return AUDIO_E_ARGUMENT;
    out->plan=(ws63_service_tx_plan){.parent=r->parent,.generation=r->generation,.ticket=r->ticket,.count=1};
    audio_result result=prepare_part(view,r->part_ticket[0],&out->input,&out->plan.part[0],&out->maximum);
#if !defined(WS63_AUDIO_PCM_PUBLISH_ATOMIC) && !defined(WS63_AUDIO_PCM_INPUT_SINGLE_LOCK)
    /* The verified 320 B timed configuration needs one complete native PDU.
     * Move only its capacity check to the existing metadata freeze, before
     * the final native acceptance lock and without enclosing the Host lease. */
    if(result==AUDIO_OK && r->length==320 && view->data_capacity==320)
        out->input.required_maximum=out->maximum;
#endif
    return result;
}
audio_result ws63_service_tx_submit_periodic_prepared(ws63_service_tx *s,const ws63_service_tx_sdu *r,
    const ws63_native_tx_pair_window *window,const ws63_service_tx_prepared_sdu *prepared)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    /* The timed bridge has already checked request/owner aliases and ordinal. */
    if(!window || alias(s,sizeof(*s),window,sizeof(*window)))return AUDIO_E_ARGUMENT;
    return submit_plan(s,r,window,&prepared->plan,&prepared->input,&prepared->maximum);
}
