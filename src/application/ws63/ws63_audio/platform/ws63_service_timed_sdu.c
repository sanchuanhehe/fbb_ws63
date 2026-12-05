#include "ws63_audio_placement.h"
#include "ws63_service_timing.h"
#include "soc_osal.h"
#include "tcxo.h"
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
#include "audio_iob_update.h"
/* BODY geometry must stay identical across this currently phase-only native
 * installer. Do not let an arithmetic cutover admit a different wire shape. */
static __attribute__((noinline)) audio_result cutover_shape(const audio_iob_collect_cutover *t,
    const audio_iob_wire *w,uint64_t origin)
{
    if(t->before!=w || t->old_origin!=origin || !t->after)return AUDIO_E_ARGUMENT;
    return audio_iob_wire_establish_phase_match(w,t->after);
}
#endif
/* No new queue/pool/copy. This borrowed join exists only on the serialized
 * adapter stack while the existing timing and native owners finish the call. */
typedef struct {
    ws63_service_tx *owner;
    const ws63_service_tx_sdu *request;
    ws63_service_tx_prepared_sdu prepared;
    audio_result preparation;
} publication;
static int overlap(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (an && bn && x<y+bn && y<x+an);
}
static WS63_SUBMIT_TEXT audio_result publish_body_sdu(void *user,const ws63_native_tx_pair_window *window)
{
    const publication *p=user;
    if(p->preparation!=AUDIO_OK)return p->preparation;
    return ws63_service_tx_submit_periodic_prepared(p->owner,p->request,window,&p->prepared);
}
WS63_SUBMIT_TEXT audio_result ws63_service_timing_submit_periodic(ws63_service_timing *s,uint16_t acb,
    const audio_iob_wire *w,unsigned first,uint64_t group_origin,ws63_service_tx *owner,const ws63_service_tx_sdu *r)
{
    if(!s || !w || !owner || !r || first>1)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || s->busy || s->borrowed_publish || s->borrowed_publish_user || s->borrowed_receipt)return AUDIO_E_CONTEXT;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    if(s->borrowed_probe)return AUDIO_E_CONTEXT;
#endif
    if(r->window || (!r->data && r->length) || !r->parent || !r->generation || !r->ticket || !r->part_ticket[0] ||
       overlap(s,sizeof(*s),w,sizeof(*w)) || overlap(s,sizeof(*s),owner,sizeof(*owner)) ||
       overlap(s,sizeof(*s),r,sizeof(*r)) || overlap(s,sizeof(*s),r->data,r->length) ||
       overlap(owner,sizeof(*owner),r,sizeof(*r)) || overlap(owner,sizeof(*owner),w,sizeof(*w)) ||
       overlap(owner,sizeof(*owner),r->data,r->length) || overlap(r,sizeof(*r),r->data,r->length) ||
       overlap(w,sizeof(*w),r->data,r->length))return AUDIO_E_ARGUMENT;
    /* Complete, well-addressed SDU claim BEFORE geometry/clock/resource work.
     * Preserve this bracket through preemption; do not fit a later interval. */
    audio_iob_sdu_receipt receipt={.before_us=uapi_tcxo_get_us()};
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    ws63_service_body_probe probe={0};
    int measure=ws63_service_tx_cost_wanted(s);
    if(measure) {
        /* Close the receipt and arm the existing collector in one exclusion
         * interval. An already armed preclaim or foreign hook stays owned. */
        unsigned key=osal_irq_lock();
        receipt.after_us=uapi_tcxo_get_us();
        probe.owns_cost=ws63_irq_cost_begin(r->parent,r->generation,r->ticket)==AUDIO_OK;
        osal_irq_restore(key);
    } else
#endif
        receipt.after_us=uapi_tcxo_get_us();
    audio_result result;
    size_t length;
    audio_iob_periodic_view view;
    publication p;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(s->cutover) {
        result=cutover_shape(s->cutover,w,group_origin);
        if(result!=AUDIO_OK)goto done;
    }
#endif
    /* Preserve geometry/wire error precedence even for an oversized SDU.
     * A too-long request never lends this view to the publisher. */
    length=r->length<=r->geometry.max_sdu_bytes?r->length:0;
    result=audio_iob_periodic_sdu_view_bounded(&r->geometry,0,0,r->data,length,1,&view);
    if(result!=AUDIO_OK)goto done;
    if(r->sdu_in_group || r->part_ticket[1]) {result=AUDIO_E_UNSUPPORTED;goto done;}
    result=audio_iob_periodic_admit_single_view(w,first,&view);
    if(result!=AUDIO_OK)goto done;
    if(r->length>r->geometry.max_sdu_bytes) {result=AUDIO_E_ARGUMENT;goto done;}
    p.owner=owner;p.request=r;
    /* Keep the receipt and rejection ordering. This pure preparation is
     * reported only if timing selects a window and calls the publisher. */
    p.preparation=ws63_service_tx_prepare_periodic_view(r,&view,&p.prepared);
    s->borrowed_publish=publish_body_sdu;s->borrowed_publish_user=&p;s->borrowed_receipt=&receipt;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    if(measure) {
        probe.prepared_us=uapi_tcxo_get_us();
        s->borrowed_probe=&probe;
    }
#endif
    result=ws63_service_timing_submit(s,acb,r->handle,r->parent,w,first,group_origin,
        r->generation,r->ticket,r->data,r->length,r->generated_us,r->deadline_us);
    s->borrowed_publish=NULL;s->borrowed_publish_user=NULL;s->borrowed_receipt=NULL;
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    s->borrowed_probe=NULL;
#endif
done:
#ifdef WS63_AUDIO_PCM_TX_IRQ_COST
    if(probe.owns_cost)(void)ws63_irq_cost_end(r->parent,r->generation,r->ticket,NULL,NULL);
#endif
    return result;
}
WS63_SUBMIT_TEXT audio_result ws63_service_timing_submit_periodic_cutover(ws63_service_timing *s,uint16_t acb,
    const audio_iob_collect_cutover *t,unsigned first,ws63_service_tx *owner,const ws63_service_tx_sdu *r)
{
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    if(!s || !t || !t->before || !t->after)return AUDIO_E_ARGUMENT;
    if(overlap(s,sizeof(*s),t,sizeof(*t)) || overlap(s,sizeof(*s),t->before,sizeof(*t->before)) ||
       overlap(s,sizeof(*s),t->after,sizeof(*t->after)))return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || s->busy || s->cutover)return AUDIO_E_CONTEXT;
    s->cutover=t;
    audio_result result=ws63_service_timing_submit_periodic(s,acb,t->before,first,t->old_origin,owner,r);
    s->cutover=NULL;return result;
#else
    (void)s;(void)acb;(void)t;(void)first;(void)owner;(void)r;return AUDIO_E_UNSUPPORTED;
#endif
}
