#include "ws63_service_tx.h"
#include "soc_osal.h"
#include <string.h>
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
    /* Read-only actual owner/context/capacity check before metadata writes.
     * Final native submit still rechecks live security, counters and resources. */
    ws63_native_tx_capacity cap;
    result=ws63_native_tx_capacity_get(r->handle,r->parent,&cap);if(result!=AUDIO_OK)return result;
    if(cap.paused)return AUDIO_E_STATE;
    if(cap.free<shape.fragments)return AUDIO_E_NO_CREDIT;
    for(unsigned n=0;n<shape.fragments;n++)if(maximum[n]>cap.maximum_sdu)return AUDIO_E_UNSUPPORTED;
    ws63_service_tx_lease lease;
    result=ws63_service_tx_prepare(s,&plan,&lease);if(result!=AUDIO_OK)return result;
    if(bounded)result=shape.fragments==1?ws63_native_tx_submit_input_window(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us,r->window):ws63_native_tx_submit_pair_window(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us,r->window);
    else result=shape.fragments==1?ws63_native_tx_submit_input_origin(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us):ws63_native_tx_submit_pair(r->handle,r->parent,input,r->generation,
        r->generated_us,r->deadline_us);
    audio_result recorded=result==AUDIO_OK?ws63_service_tx_publish(s,&lease):ws63_service_tx_abort(s,&lease);
    return recorded==AUDIO_OK?result:AUDIO_E_DATA; /* never abort an accepted pair */
}
audio_result ws63_service_tx_submit_periodic(ws63_service_tx *s,const ws63_service_tx_sdu *r)
{return submit_periodic(s,r,1);}
audio_result ws63_service_tx_submit_periodic_fifo(ws63_service_tx *s,const ws63_service_tx_sdu *r)
{return submit_periodic(s,r,0);}
