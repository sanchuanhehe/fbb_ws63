#ifndef WS63_RADIO_REVIEW_PCM_H
#define WS63_RADIO_REVIEW_PCM_H
#include "ws63_radio_planner.h"

/* Format-only projection of a completed shadow review. Use the retained
 * first feasible quote, never the last trial/workspace or the installed AP.
 * Logical order is local TX, local RX. This neither admits a format nor
 * populates proof bits. Input and output must not overlap. */
static inline audio_result ws63_radio_review_pcm(const ws63_radio_review_record *r,
    unsigned index,audio_pcm_format out[2])
{
    if(!r || !out || index>=r->count || r->count>WS63_RADIO_ROWS)return AUDIO_E_ARGUMENT;
    const ws63_radio_review_row *row=&r->rows[index];
    const audio_radio_quote *q=&row->quote;
    if(r->fresh!=1 || r->finished_us<r->snapshot.captured_us ||
       r->finished_us>r->snapshot.valid_until_us)return AUDIO_E_STALE;
    if(r->result!=AUDIO_OK || r->selected || r->execution_authorized || q->proofs ||
       !row->feasible || row->feasible>row->calls ||
       row->model_result!=AUDIO_OK)return AUDIO_E_STATE;
    if(q->planner_version!=1 || q->candidate_version!=AUDIO_WS63_RADIO_CATALOG_VERSION ||
       q->evidence_id!=AUDIO_WS63_RADIO_CATALOG_VERSION ||
       q->candidate_id!=r->decisions[index].candidate_id || q->business_revision!=r->business.revision ||
       q->snapshot.peer_epoch!=r->snapshot.peer_epoch || q->snapshot.resource_epoch!=r->snapshot.resource_epoch ||
       q->snapshot.configuration_epoch!=r->snapshot.configuration_epoch ||
       q->snapshot.captured_us!=r->snapshot.captured_us || q->snapshot.valid_until_us!=r->snapshot.valid_until_us ||
       !r->group_ticks || q->horizon_us!=(uint64_t)r->group_ticks*125u)return AUDIO_E_STALE;
    audio_business_plan plan;
    audio_result result=audio_business_prepare(&r->business,&plan,NULL);
    if(result!=AUDIO_OK)return result;
    audio_pcm_format pair[2];
    for(unsigned d=0;d<2;d++) {
        const audio_business_direction *b=&plan.normalized.direction[d];
        const audio_business_demand *p=&plan.direction[d];
        if(!b->enabled)return AUDIO_E_UNSUPPORTED;
        unsigned i=0;
        while(i<p->period_count && p->period[i].period_us!=q->period_us[d])++i;
        if(i==p->period_count || p->period[i].sdu_bytes!=q->sdu_bytes[d])return AUDIO_E_STALE;
        if(q->sdu_bytes[d]>UINT16_MAX)return AUDIO_E_UNSUPPORTED;
        pair[d]=(audio_pcm_format){b->sample_rate_hz,q->period_us[d],(uint16_t)q->sdu_bytes[d],
            b->valid_bits,b->channels,b->signed_samples,b->little_endian};
    }
    out[0]=pair[0];out[1]=pair[1];
    return AUDIO_OK;
}
#endif
