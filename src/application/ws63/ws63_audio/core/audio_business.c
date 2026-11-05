#include "audio_business.h"
#include <string.h>

static audio_result reject(audio_business_error *e,audio_business_reason reason,
                           unsigned direction,unsigned period,audio_result result)
{
    if(e)*e=(audio_business_error){reason,(uint8_t)direction,(uint8_t)period};
    return result;
}
audio_result audio_business_prepare(const audio_business_contract *c,audio_business_plan *out,audio_business_error *e)
{
    if(!c || !out)return reject(e,AUDIO_BUSINESS_BAD_CONTRACT,0,0,AUDIO_E_ARGUMENT);
    if(c->schema_version!=AUDIO_BUSINESS_VERSION && c->schema_version!=AUDIO_BUSINESS_RECEIVE_VERSION)
        return reject(e,AUDIO_BUSINESS_BAD_VERSION,0,0,AUDIO_E_UNSUPPORTED);
    if(!c->revision || c->quality_locked!=1 || c->security_required>1 ||
       (c->required_bandwidth_mhz!=0 && c->required_bandwidth_mhz!=1 &&
        c->required_bandwidth_mhz!=2 && c->required_bandwidth_mhz!=4) ||
       c->direction[0].enabled>1 || c->direction[1].enabled>1 ||
       (!c->direction[0].enabled && !c->direction[1].enabled))
        return reject(e,AUDIO_BUSINESS_BAD_CONTRACT,0,0,AUDIO_E_ARGUMENT);
    audio_business_plan p={0};
    p.normalized.schema_version=c->schema_version;p.normalized.revision=c->revision;
    p.normalized.required_bandwidth_mhz=c->required_bandwidth_mhz;
    p.normalized.security_required=c->security_required;p.normalized.quality_locked=1;
    for(unsigned d=0;d<2;d++) {
        const audio_business_direction *in=&c->direction[d];
        if(!in->enabled)continue;
        if(in->playout_origin>AUDIO_PLAYOUT_FROM_COMPLETION ||
           (c->schema_version==AUDIO_BUSINESS_VERSION && in->playout_origin!=AUDIO_PLAYOUT_FROM_DELIVERY))
            return reject(e,AUDIO_BUSINESS_BAD_VERSION,d,0,AUDIO_E_UNSUPPORTED);
        if(!in->sample_rate_hz || (in->valid_bits!=16 && in->valid_bits!=24 && in->valid_bits!=32) ||
           !in->channels || in->channels>8 || in->signed_samples!=1 || in->little_endian!=1)
            return reject(e,AUDIO_BUSINESS_BAD_FORMAT,d,0,AUDIO_E_UNSUPPORTED);
        if(!in->period_count || in->period_count>AUDIO_BUSINESS_PERIODS || !in->burst_sdu_limit)
            return reject(e,AUDIO_BUSINESS_BAD_PERIOD,d,0,AUDIO_E_ARGUMENT);
        if(!in->deadline_us || !in->playout_target_us || in->playout_target_us>=in->deadline_us)
            return reject(e,AUDIO_BUSINESS_BAD_DEADLINE,d,0,AUDIO_E_ARGUMENT);
        audio_business_direction *n=&p.normalized.direction[d];*n=*in;
        for(unsigned i=in->period_count;i<AUDIO_BUSINESS_PERIODS;i++)n->period_us[i]=0;
        for(unsigned i=1;i<in->period_count;i++)for(unsigned j=i;j && n->period_us[j]<n->period_us[j-1];j--) {
            uint32_t t=n->period_us[j];n->period_us[j]=n->period_us[j-1];n->period_us[j-1]=t;
        }
        audio_business_demand *demand=&p.direction[d];demand->period_count=in->period_count;
        uint32_t bytes_per_sample=(uint32_t)in->channels*(in->valid_bits/8u);
        demand->payload_bytes_per_second=(uint64_t)in->sample_rate_hz*bytes_per_sample;
        demand->payload_bits_per_second=demand->payload_bytes_per_second*8u;
        p.duplex_payload_bits_per_second+=demand->payload_bits_per_second;
        int preferred=0;
        for(unsigned i=0;i<in->period_count;i++) {
            uint32_t period=n->period_us[i];
            if(!period || (i && period==n->period_us[i-1]))
                return reject(e,AUDIO_BUSINESS_BAD_PERIOD,d,i,AUDIO_E_ARGUMENT);
            if(period==in->preferred_period_us)preferred=1;
            uint64_t product=(uint64_t)in->sample_rate_hz*period;
            if(product%1000000u)return reject(e,AUDIO_BUSINESS_FRACTIONAL_SAMPLE,d,i,AUDIO_E_UNSUPPORTED);
            uint64_t samples=product/1000000u;
            if(!samples || samples>UINT32_MAX/bytes_per_sample)
                return reject(e,AUDIO_BUSINESS_OVERFLOW,d,i,AUDIO_E_UNSUPPORTED);
            uint32_t bytes=(uint32_t)samples*bytes_per_sample;
            demand->period[i]=(audio_business_period){period,(uint32_t)samples,bytes};
            if(bytes>demand->max_sdu_bytes)demand->max_sdu_bytes=bytes;
        }
        if(!preferred)return reject(e,AUDIO_BUSINESS_BAD_PERIOD,d,0,AUDIO_E_ARGUMENT);
        demand->burst_bytes_max=(uint64_t)demand->max_sdu_bytes*in->burst_sdu_limit;
    }
    *out=p;if(e)*e=(audio_business_error){AUDIO_BUSINESS_VALID,0,0};return AUDIO_OK;
}
static void put32(uint8_t **p,uint32_t v)
{ for(unsigned i=0;i<4;i++){*(*p)++=(uint8_t)v;v>>=8;} }
audio_result audio_business_encode(const audio_business_contract *c,uint8_t *out,size_t capacity,size_t *length)
{
    if(!out || !length)return AUDIO_E_ARGUMENT;
    size_t needed=c && c->schema_version==AUDIO_BUSINESS_RECEIVE_VERSION?
        AUDIO_BUSINESS_RECEIVE_CANONICAL_BYTES:AUDIO_BUSINESS_CANONICAL_BYTES;
    if(capacity<needed)return AUDIO_E_RESOURCE;
    audio_business_plan p;
    audio_result r=audio_business_prepare(c,&p,NULL);if(r!=AUDIO_OK)return r;
    uint8_t *b=out;const audio_business_contract *n=&p.normalized;
    put32(&b,n->schema_version);put32(&b,n->revision);
    *b++=n->required_bandwidth_mhz;*b++=n->security_required;*b++=n->quality_locked;*b++=0;
    for(unsigned d=0;d<2;d++) {
        const audio_business_direction *f=&n->direction[d];
        *b++=f->enabled;*b++=f->valid_bits;*b++=f->channels;*b++=f->signed_samples;
        *b++=f->little_endian;*b++=f->period_count;*b++=0;*b++=0;
        put32(&b,f->sample_rate_hz);put32(&b,f->preferred_period_us);
        put32(&b,f->deadline_us);put32(&b,f->playout_target_us);put32(&b,f->interruption_budget_us);
        put32(&b,f->burst_sdu_limit);
        for(unsigned i=0;i<AUDIO_BUSINESS_PERIODS;i++)put32(&b,f->period_us[i]);
        if(n->schema_version==AUDIO_BUSINESS_RECEIVE_VERSION)put32(&b,f->playout_origin);
    }
    /* 12 byte header +2*48 byte direction, four reserved trailing bytes. */
    put32(&b,0);*length=(size_t)(b-out);return AUDIO_OK;
}
