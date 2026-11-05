#include "audio_radio_select.h"

static int same_snapshot(const audio_radio_snapshot *a,const audio_radio_snapshot *b)
{
    return a->peer_epoch==b->peer_epoch && a->resource_epoch==b->resource_epoch &&
        a->configuration_epoch==b->configuration_epoch && a->captured_us==b->captured_us &&
        a->valid_until_us==b->valid_until_us;
}
static audio_admit_reason check(const audio_radio_query *q,const audio_radio_quote *v)
{
    if(!v->planner_version || !v->evidence_id || v->proofs!=AUDIO_PROOF_ALL)
        return AUDIO_ADMIT_UNKNOWN;
    if(v->business_revision!=q->business->normalized.revision ||
       v->candidate_id!=q->candidate->id || v->candidate_version!=q->candidate->version ||
       !same_snapshot(&v->snapshot,q->snapshot))return AUDIO_ADMIT_STALE;
    if(!v->horizon_us || !v->reservation_us || v->reservation_us>v->horizon_us)
        return AUDIO_ADMIT_CAPACITY;
    for(unsigned d=0;d<2;d++) {
        const audio_business_direction *f=&q->business->normalized.direction[d];
        const audio_business_period *p=&q->business->direction[d].period[q->period_index[d]];
        if(!f->enabled) {
            if(v->period_us[d] || v->sdu_bytes[d] || v->ready_to_consume_bound_us[d])return AUDIO_ADMIT_MALFORMED;
            continue;
        }
        if(v->period_us[d]!=p->period_us || v->sdu_bytes[d]!=p->sdu_bytes)return AUDIO_ADMIT_STALE;
        if(!v->ready_to_consume_bound_us[d] || v->ready_to_consume_bound_us[d]<f->playout_target_us ||
           v->ready_to_consume_bound_us[d]>f->deadline_us)return AUDIO_ADMIT_DEADLINE;
    }
    return AUDIO_ADMIT_OK;
}
static unsigned nonpreferred(const audio_business_plan *p,const audio_radio_quote *q)
{
    unsigned n=0;
    for(unsigned d=0;d<2;d++)if(p->normalized.direction[d].enabled &&
        q->period_us[d]!=p->normalized.direction[d].preferred_period_us)n++;
    return n;
}
static uint32_t worst(const audio_radio_quote *q)
{ return q->ready_to_consume_bound_us[0]>q->ready_to_consume_bound_us[1] ?
    q->ready_to_consume_bound_us[0]:q->ready_to_consume_bound_us[1]; }
static int better(const audio_business_plan *p,const audio_radio_quote *a,const audio_radio_quote *b)
{
    uint64_t left=(uint64_t)a->reservation_us*b->horizon_us;
    uint64_t right=(uint64_t)b->reservation_us*a->horizon_us;
    if(left!=right)return left<right;
    unsigned na=nonpreferred(p,a),nb=nonpreferred(p,b);
    if(na!=nb)return na<nb;
    if(worst(a)!=worst(b))return worst(a)<worst(b);
    if(a->candidate_id!=b->candidate_id)return a->candidate_id<b->candidate_id;
    for(unsigned d=0;d<2;d++)if(a->period_us[d]!=b->period_us[d])return a->period_us[d]<b->period_us[d];
    return 0;
}
static audio_result evaluate(const audio_business_contract *c,const audio_radio_candidate *candidates,
    size_t count,const audio_radio_policy *policy,const audio_radio_snapshot *snapshot,uint64_t now,
    audio_radio_planner planner,void *context,audio_radio_selection *out,int review)
{
    if(!c || !out || !policy || !snapshot || !planner || count>AUDIO_RADIO_CANDIDATES ||
       (count && !candidates) || !policy->version || !policy->allowed_bandwidths ||
       (policy->allowed_bandwidths&~7u) || policy->include_unverified>1 ||
       !snapshot->peer_epoch || !snapshot->resource_epoch || !snapshot->configuration_epoch ||
       snapshot->captured_us>snapshot->valid_until_us)return AUDIO_E_ARGUMENT;
    for(size_t i=0;i<count;i++) {
        const audio_radio_candidate *a=&candidates[i];
        if(!a->id || !a->version || (a->evidence&~15u) ||
           (a->bandwidth_mhz!=1 && a->bandwidth_mhz!=2 && a->bandwidth_mhz!=4))return AUDIO_E_ARGUMENT;
        for(size_t j=0;j<i;j++)if(candidates[j].id==a->id)return AUDIO_E_ARGUMENT;
    }
    audio_business_plan business;
    audio_result r=audio_business_prepare(c,&business,NULL);if(r!=AUDIO_OK)return r;
    audio_radio_selection s={0};s.policy_version=policy->version;
    s.business_revision=business.normalized.revision;s.candidate_count=(uint8_t)count;
    for(size_t i=0;i<count;i++) {
        const audio_radio_candidate *a=&candidates[i];audio_radio_candidate_report *cr=&s.candidate[i];
        cr->candidate_id=a->id;
        audio_admit_reason reason=AUDIO_ADMIT_OK;
        if(now<snapshot->captured_us || now>snapshot->valid_until_us)reason=AUDIO_ADMIT_STALE;
        else if(!(a->evidence&AUDIO_RADIO_STANDARD))reason=AUDIO_ADMIT_STANDARD;
        else if(!(a->evidence&AUDIO_RADIO_NATIVE))reason=AUDIO_ADMIT_NATIVE;
        else if(!(a->evidence&AUDIO_RADIO_PEER))reason=AUDIO_ADMIT_PEER;
        else if(!(a->evidence&AUDIO_RADIO_BENCH) && !policy->include_unverified)reason=AUDIO_ADMIT_UNVERIFIED;
        else if(!(policy->allowed_bandwidths&a->bandwidth_mhz) ||
                (c->required_bandwidth_mhz && c->required_bandwidth_mhz!=a->bandwidth_mhz))reason=AUDIO_ADMIT_BANDWIDTH;
        uint32_t missing=0;
        if(review && (reason==AUDIO_ADMIT_OK || reason==AUDIO_ADMIT_NATIVE || reason==AUDIO_ADMIT_PEER || reason==AUDIO_ADMIT_UNVERIFIED)) {
            if(!(a->evidence&AUDIO_RADIO_NATIVE))missing|=1u<<AUDIO_ADMIT_NATIVE;
            if(!(a->evidence&AUDIO_RADIO_PEER))missing|=1u<<AUDIO_ADMIT_PEER;
            if(!(a->evidence&AUDIO_RADIO_BENCH))missing|=1u<<AUDIO_ADMIT_UNVERIFIED;
            reason=(!(policy->allowed_bandwidths&a->bandwidth_mhz) ||
                (c->required_bandwidth_mhz && c->required_bandwidth_mhz!=a->bandwidth_mhz))?
                AUDIO_ADMIT_BANDWIDTH:AUDIO_ADMIT_OK;
        }
        cr->reasons=missing;
        if(reason!=AUDIO_ADMIT_OK){cr->reasons|=1u<<(unsigned)reason;continue;}
        unsigned n0=business.direction[0].period_count,n1=business.direction[1].period_count;
        if(!n0)n0=1;
        if(!n1)n1=1;
        for(unsigned x=0;x<n0;x++)for(unsigned y=0;y<n1;y++) {
            audio_radio_query query={&business,a,snapshot,{(uint8_t)x,(uint8_t)y}};
            audio_radio_quote quote={0};cr->evaluated++;
            reason=planner(context,&query,&quote);
            if((unsigned)reason>=AUDIO_ADMIT_REASON_COUNT)reason=AUDIO_ADMIT_MALFORMED;
            if(reason==AUDIO_ADMIT_OK)reason=check(&query,&quote);
            if(reason!=AUDIO_ADMIT_OK){cr->reasons|=1u<<(unsigned)reason;continue;}
            if(missing)continue; /* diagnostic evaluation cannot grant evidence */
            cr->admitted++;
            if(!s.selected || better(&business,&quote,&s.choice)) {
                s.selected=1;s.choice=quote;s.needs_bench_validation=(uint8_t)!(a->evidence&AUDIO_RADIO_BENCH);
            }
        }
    }
    *out=s;return AUDIO_OK;
}
audio_result audio_radio_select(const audio_business_contract *c,const audio_radio_candidate *candidates,
    size_t count,const audio_radio_policy *policy,const audio_radio_snapshot *snapshot,uint64_t now,
    audio_radio_planner planner,void *context,audio_radio_selection *out)
{ return evaluate(c,candidates,count,policy,snapshot,now,planner,context,out,0); }
audio_result audio_radio_review(const audio_business_contract *c,const audio_radio_candidate *candidates,
    size_t count,const audio_radio_policy *policy,const audio_radio_snapshot *snapshot,uint64_t now,
    audio_radio_planner planner,void *context,audio_radio_selection *out)
{
    if(!policy || policy->include_unverified!=1)return AUDIO_E_ARGUMENT;
    return evaluate(c,candidates,count,policy,snapshot,now,planner,context,out,1);
}
