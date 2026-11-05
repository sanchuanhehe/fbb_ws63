#include "audio_radio_select.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct { unsigned calls; int fault; } fixture;
/* Synthetic planner oracle only. These capacities/slots are deliberately NOT
 * WS63 airtime or hardware evidence. Production planner is not wired yet. */
static audio_admit_reason model(void *ctx,const audio_radio_query *q,audio_radio_quote *v)
{
    fixture *f=ctx;f->calls++;
    if(f->fault==1)return AUDIO_ADMIT_RESOURCE;
    if(f->fault==2)return (audio_admit_reason)99;
    if(q->candidate->id==10 && q->business->duplex_payload_bits_per_second>600000)return AUDIO_ADMIT_CAPACITY;
    *v=(audio_radio_quote){.planner_version=1,.evidence_id=123,.business_revision=q->business->normalized.revision,
        .candidate_id=q->candidate->id,.candidate_version=q->candidate->version,.snapshot=*q->snapshot,
        .reservation_us=q->candidate->id==10?100u:200u,.horizon_us=1000,.proofs=AUDIO_PROOF_ALL};
    for(unsigned d=0;d<2;d++)if(q->business->normalized.direction[d].enabled) {
        const audio_business_period *p=&q->business->direction[d].period[q->period_index[d]];
        v->period_us[d]=p->period_us;v->sdu_bytes[d]=p->sdu_bytes;
        v->ready_to_consume_bound_us[d]=q->business->normalized.direction[d].playout_target_us+1000;
    }
    switch(f->fault) {
    case 3:v->snapshot.peer_epoch++;break;
    case 4:v->proofs&=(uint8_t)~AUDIO_PROOF_AIRTIME;break;
    case 5:v->ready_to_consume_bound_us[1]=999999;break;
    case 6:v->sdu_bytes[0]++;break;
    case 7:v->reservation_us=1001;break;
    case 8:v->candidate_version++;break;
    case 9:v->business_revision++;break;
    case 10:v->snapshot.resource_epoch++;break;
    case 11:v->horizon_us=0;break;
    case 12:v->evidence_id=0;break;
    case 13:v->ready_to_consume_bound_us[0]=1;break;
    case 14:v->period_us[1]=100;break;
    case 15:
        /* One direction's burst cannot be hidden by the duplex total. */
        if(q->business->normalized.direction[1].burst_sdu_limit>1)return AUDIO_ADMIT_CAPACITY;
        break;
    default:break;
    }
    return AUDIO_ADMIT_OK;
}
static audio_business_contract business(int high)
{
    audio_business_contract c={.schema_version=1,.revision=1,.security_required=1,.quality_locked=1};
    c.direction[0]=(audio_business_direction){.enabled=1,.sample_rate_hz=high?48000u:16000u,
        .valid_bits=high?24u:16u,.channels=high?2u:1u,.signed_samples=1,.little_endian=1,
        .period_us={5000,10000},.preferred_period_us=5000,.period_count=2,
        .deadline_us=30000,.playout_target_us=20000,.burst_sdu_limit=1};
    c.direction[1]=c.direction[0];return c;
}
int main(void)
{
    audio_radio_candidate candidates[]={{10,1,1,15},{20,1,4,15}};
    audio_radio_policy policy={1,7,0};audio_radio_snapshot snap={1,2,3,100,200};
    audio_radio_selection s;fixture f={0};audio_business_contract c=business(0);
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK);
    assert(s.selected && s.choice.candidate_id==10 && s.choice.period_us[0]==5000 && s.choice.period_us[1]==5000);
    assert(!s.execution_authorized && !s.needs_bench_validation && f.calls==8);
    /* Business change, no recompilation/name lookup: capacity rules remove10. */
    c=business(1);c.revision=2;f.calls=0;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK);
    assert(s.choice.candidate_id==20 && s.choice.sdu_bytes[0]==1440 && s.business_revision==2);
    assert(s.candidate[0].reasons==(1u<<AUDIO_ADMIT_CAPACITY) && s.candidate[0].admitted==0);
    /* Sole unsupported candidate must not fall back to a lossy format. */
    assert(audio_radio_select(&c,candidates,1,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected);
    /* Bandwidth is an explicit hard requirement, not a preference. */
    c=business(0);c.required_bandwidth_mhz=4;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK && s.choice.candidate_id==20);
    policy.allowed_bandwidths=1;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected);
    policy.allowed_bandwidths=7;c.required_bandwidth_mhz=0;
    /* Reordering candidates has no effect; stable ID tie-break is explicit. */
    audio_radio_candidate reverse[]={candidates[1],candidates[0]};
    assert(audio_radio_select(&c,reverse,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK && s.choice.candidate_id==10);
    /* Unsupported evidence categories stay distinct and skip expensive planner. */
    for(unsigned bit=0;bit<4;bit++) {
        audio_radio_candidate a={10,1,1,(uint8_t)(15u & ~(1u<<bit))};f.calls=0;
        assert(audio_radio_select(&c,&a,1,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected && f.calls==0);
        assert(s.candidate[0].reasons==(1u<<(bit+1)));
    }
    audio_radio_candidate unverified={10,1,1,7};policy.include_unverified=1;
    assert(audio_radio_select(&c,&unverified,1,&policy,&snap,150,model,&f,&s)==AUDIO_OK && s.selected && s.needs_bench_validation && !s.execution_authorized);
    policy.include_unverified=0;
    /* Missing/stale/bad quotes cannot acquire an executable recommendation. */
    const audio_admit_reason faults[]={AUDIO_ADMIT_OK,AUDIO_ADMIT_RESOURCE,AUDIO_ADMIT_MALFORMED,
        AUDIO_ADMIT_STALE,AUDIO_ADMIT_UNKNOWN,AUDIO_ADMIT_DEADLINE,AUDIO_ADMIT_STALE,
        AUDIO_ADMIT_CAPACITY,AUDIO_ADMIT_STALE,AUDIO_ADMIT_STALE,AUDIO_ADMIT_STALE,
        AUDIO_ADMIT_CAPACITY,AUDIO_ADMIT_UNKNOWN,AUDIO_ADMIT_DEADLINE,AUDIO_ADMIT_MALFORMED};
    for(int fault=1;fault<=14;fault++) {
        f.fault=fault;c=business(0);if(fault==14)c.direction[1].enabled=0;
        assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected);
        assert(s.candidate[0].reasons==(1u<<(unsigned)faults[fault]));
    }
    f.fault=0;c=business(0);c.direction[1].enabled=0;f.calls=0;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK && s.selected && f.calls==4);
    assert(s.choice.sdu_bytes[1]==0 && s.choice.period_us[1]==0);
    /* Snapshot timeout/future: never run a planner against stale resources. */
    f.calls=0;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,201,model,&f,&s)==AUDIO_OK && !s.selected && !f.calls);
    assert(s.candidate[0].reasons==(1u<<AUDIO_ADMIT_STALE));
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,99,model,&f,&s)==AUDIO_OK && !s.selected && !f.calls);
    audio_radio_selection prior=s;c.schema_version=99;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_E_UNSUPPORTED && !memcmp(&s,&prior,sizeof(s)));
    c=business(0);audio_radio_candidate duplicate[]={candidates[0],candidates[0]};
    assert(audio_radio_select(&c,duplicate,2,&policy,&snap,150,model,&f,&s)==AUDIO_E_ARGUMENT && !memcmp(&s,&prior,sizeof(s)));
    assert(audio_radio_select(&c,NULL,0,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected);
    c=business(0);c.direction[1].burst_sdu_limit=2;f.fault=15;
    assert(audio_radio_select(&c,candidates,2,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected);
    assert(s.candidate[1].reasons==(1u<<AUDIO_ADMIT_CAPACITY));
    f.fault=0;f.calls=0;c=business(0);
    audio_radio_candidate many[AUDIO_RADIO_CANDIDATES];
    for(unsigned i=0;i<AUDIO_RADIO_CANDIDATES;i++)many[i]=(audio_radio_candidate){20+i,1,4,15};
    for(unsigned d=0;d<2;d++) {
        c.direction[d].period_count=4;
        c.direction[d].period_us[2]=2500;c.direction[d].period_us[3]=20000;
    }
    assert(audio_radio_select(&c,many,AUDIO_RADIO_CANDIDATES,&policy,&snap,150,model,&f,&s)==AUDIO_OK);
    assert(s.selected && s.choice.candidate_id==20 && f.calls==128);
    for(unsigned i=0;i<AUDIO_RADIO_CANDIDATES;i++)assert(s.candidate[i].evaluated==16 && s.candidate[i].admitted==16);
    /* Review may execute the PURE planner to explain unknown candidates,
     * but even its otherwise complete quote must not manufacture evidence. */
    c=business(0);f.calls=0;policy.include_unverified=1;
    audio_radio_candidate unknown={20,1,4,AUDIO_RADIO_STANDARD};
    assert(audio_radio_review(&c,&unknown,1,&policy,&snap,150,model,&f,&s)==AUDIO_OK);
    assert(f.calls==4 && s.candidate[0].evaluated==4 && !s.candidate[0].admitted && !s.selected && !s.execution_authorized);
    assert((s.candidate[0].reasons&((1u<<AUDIO_ADMIT_NATIVE)|(1u<<AUDIO_ADMIT_PEER)|(1u<<AUDIO_ADMIT_UNVERIFIED)))==
        ((1u<<AUDIO_ADMIT_NATIVE)|(1u<<AUDIO_ADMIT_PEER)|(1u<<AUDIO_ADMIT_UNVERIFIED)));
    unknown.evidence=7;f.calls=0;
    assert(audio_radio_review(&c,&unknown,1,&policy,&snap,150,model,&f,&s)==AUDIO_OK && f.calls==4 && !s.selected);
    unknown.evidence=15;f.fault=4;
    assert(audio_radio_review(&c,&unknown,1,&policy,&snap,150,model,&f,&s)==AUDIO_OK && !s.selected &&
        (s.candidate[0].reasons&(1u<<AUDIO_ADMIT_UNKNOWN)));
    policy.include_unverified=0;prior=s;
    assert(audio_radio_review(&c,&unknown,1,&policy,&snap,150,model,&f,&s)==AUDIO_E_ARGUMENT && !memcmp(&s,&prior,sizeof(s)));
    puts("business-driven dry-run selection model PASS; no WS63 airtime, execution or hardware claim");return 0;
}
