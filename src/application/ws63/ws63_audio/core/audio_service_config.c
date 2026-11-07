#include "audio_service_config.h"
#include "audio_receive_cache_profile.h"
#include <string.h>

typedef struct { const uint8_t *p[4];size_t n[4];unsigned mask; } items;
static unsigned bit(unsigned type) { return 1u<<(type-1u); }
/* Metadata contains the three table11 fields for this role. Validate their
 * boundaries before looking for the next top-level item: inner and outer
 * type numbers overlap. No scan for a plausible opcode inside a value. */
static audio_result metadata_size(const uint8_t *p,size_t n,size_t *used)
{
    size_t pos=1;unsigned seen=0;
    while(seen!=7) {
        if(n-pos<2)return AUDIO_E_DATA;
        unsigned type=p[pos],length=p[pos+1];
        if(type<1 || type>3 || !length || (seen&bit(type)))return AUDIO_E_DATA;
        if(length>n-pos-2)return AUDIO_E_DATA;
        if((type==1 && length!=4) || (type==2 && length!=1))return AUDIO_E_DATA;
        pos+=2u+length;seen|=bit(type);
    }
    *used=pos;return AUDIO_OK;
}
static audio_result split(const uint8_t *p,size_t n,items *out)
{
    items parts={0};size_t pos=0;
    while(pos<n) {
        unsigned type=p[pos];size_t length;
        if(type<1 || type>3 || (parts.mask&bit(type)))return AUDIO_E_DATA;
        if(type==1) {
            if(n-pos<7 || !p[pos+6])return AUDIO_E_DATA;
            length=7u+p[pos+6];
        } else if(type==2) {
            if(n-pos<3)return AUDIO_E_DATA;
            /* Unknown transparent modes have no defined size. */
            if(p[pos+2]!=0 && p[pos+2]!=2)return AUDIO_E_UNSUPPORTED;
            length=p[pos+2]==2?16u:4u;
        } else {
            audio_result r=metadata_size(p+pos,n-pos,&length);if(r!=AUDIO_OK)return r;
        }
        if(length>n-pos)return AUDIO_E_DATA;
        parts.p[type]=p+pos;parts.n[type]=length;parts.mask|=bit(type);pos+=length;
    }
    *out=parts;return AUDIO_OK;
}
static audio_as_outcome failure(uint8_t code,uint8_t detail)
{
    audio_as_outcome o={.code=code};
    if(code==5 || code==7) { o.information[0]=detail;o.length=1; }
    if(code==9) { o.information[0]=1;o.information[1]=detail;o.length=2; }
    return o;
}
static audio_as_outcome metadata(const uint8_t *p,size_t n)
{
    for(size_t pos=1;pos<n;pos+=2u+p[pos+1]) {
        unsigned type=p[pos],length=p[pos+1];const uint8_t *v=p+pos+2;
        if(type==1 && (v[0]!=1 || v[1] || v[2] || v[3]))return failure(9,1);
        if(type==2 && v[0]!=1)return failure(9,2);
        if(type==3) {
            if(!v[0] || v[0]>8 || length!=1u+v[0])return failure(9,3);
            for(unsigned i=1;i<length;i++) {
                if(!v[i])return failure(9,3); /* T/XS30010 table14:1..255 */
                for(unsigned j=1;j<i;j++)if(v[i]==v[j])return failure(9,3);
            }
        }
    }
    if(n>AUDIO_AS_METADATA_MAX)return failure(9,3);
    return failure(0,0);
}
static audio_as_sle_qos recommended(const audio_pcm_format *f)
{
    return (audio_as_sle_qos){.interval_us=f->interval_us,.maximum_sdu=f->sdu_bytes,
        .transport_ms=20,.buffer_ms=AUDIO_RECEIVE_CACHE_MS,.set_id=1,.group_id=1};
}
audio_result audio_as_encode_pcm_configuration(const audio_pcm_format *f,const audio_as_sle_qos *q,
    uint8_t media,uint8_t *out,size_t cap,size_t *length)
{
    if(!f || !q || !media || !out || !length)return AUDIO_E_ARGUMENT;
    audio_result r=audio_pcm_validate(f);if(r!=AUDIO_OK)return r;
    if(q->interval_us!=f->interval_us || q->maximum_sdu!=f->sdu_bytes ||
       q->adaptation || q->retransmissions || q->transport_ms!=20 || q->buffer_ms!=AUDIO_RECEIVE_CACHE_MS)
        return AUDIO_E_UNSUPPORTED;
    uint8_t wire[67]={1,0,0,0,0,0,30};size_t used;
    r=audio_pcm_encode_config(f,wire+7,30,&used);if(r!=AUDIO_OK)return r;
    r=audio_as_encode_qos_item(q,wire+37,16,&used);if(r!=AUDIO_OK)return r;
    static const uint8_t meta[]={3,1,4,1,0,0,0,2,1,1,3,2,1,0};
    memcpy(wire+53,meta,sizeof(meta));wire[66]=media;
    if(cap<sizeof(wire))return AUDIO_E_QUEUE_FULL;
    memcpy(out,wire,sizeof(wire));*length=sizeof(wire);return AUDIO_OK;
}
audio_result audio_as_plan_configure_checked(const audio_as_configuration *current,uint16_t max_sdu,
    const uint8_t *p,size_t n,audio_as_configuration *next,audio_as_outcome *outcome,
    audio_as_configuration_check check,void *user)
{
    if(!current || !p || !n || !next || !outcome)return AUDIO_E_ARGUMENT;
    if(!audio_as_pcm_maximum_supported(max_sdu))return AUDIO_E_UNSUPPORTED;
    if(current->present!=0 && current->present!=4 && current->present!=5 && current->present!=7)
        return AUDIO_E_STATE;
    items parts;audio_result r=split(p,n,&parts);if(r!=AUDIO_OK)return r;
    audio_as_configuration candidate=*current;audio_as_outcome o={0};
    unsigned m=parts.mask;
    if(current->present==7 || (m!=7 && m!=4 && m!=1 && m!=2) ||
       (m==1 && current->present!=4 && current->present!=5) ||
       (m==2 && current->present!=5))o=failure(12,0);
    else {
        if(m==7 || m==4) {
            memset(&candidate,0,sizeof(candidate));o=metadata(parts.p[3],parts.n[3]);
            if(!o.code) {
                memcpy(candidate.metadata,parts.p[3],parts.n[3]);
                candidate.metadata_length=(uint8_t)parts.n[3];candidate.present=4;
            }
        }
        if(!o.code && (m==7 || m==1)) {
            size_t used=0;audio_pcm_format f;
            r=audio_as_decode_pcm_item(parts.p[1],parts.n[1],&f,&used);
            /* Standard wire representability is broader than the deployed
             * PCM engine. Keep unsupported configurations rejected before
             * publishing partial state or asking OPEN for radio resources. */
            if(r!=AUDIO_OK || used!=parts.n[1] || audio_pcm_validate(&f)!=AUDIO_OK || f.sdu_bytes>max_sdu) {
                unsigned id=0;for(unsigned i=1;i<6;i++)id|=parts.p[1][i];
                o=failure(5,(uint8_t)(id?1:2));
            } else {
                candidate.format=f;memcpy(candidate.codec,parts.p[1],37);
                candidate.present=5;memset(&candidate.qos,0,sizeof(candidate.qos));
                memset(candidate.qos_bytes,0,sizeof(candidate.qos_bytes));
            }
        }
        if(!o.code && (m==7 || m==2)) {
            size_t used=0;audio_as_sle_qos q;
            const uint8_t *b=parts.p[2];
            r=audio_as_decode_qos_item(b,parts.n[2],&q,&used);
            if(r!=AUDIO_OK || used!=parts.n[2] || q.interval_us!=candidate.format.interval_us ||
               q.maximum_sdu!=candidate.format.sdu_bytes || q.adaptation || q.retransmissions ||
               q.transport_ms!=20 || q.buffer_ms!=AUDIO_RECEIVE_CACHE_MS)o=failure(7,b[1]?1:b[2]!=2?2:3);
            else { candidate.qos=q;memcpy(candidate.qos_bytes,b,16);candidate.present=7; }
        }
        if(!o.code && candidate.present==AUDIO_AS_CONFIGURED && check) {
            check(user,&candidate,&o);
            if(o.length>sizeof(o.information) || o.code==1)return AUDIO_E_ARGUMENT;
        }
        if(!o.code && m==4) {
            audio_pcm_format f=audio_pcm_default_format();size_t length=0;
            r=audio_as_recommend_pcm(&f,o.information,sizeof(o.information),&length);
            if(r!=AUDIO_OK)return r;
            o.code=1;o.length=(uint16_t)length;
        } else if(!o.code && m==1) {
            audio_as_sle_qos q=recommended(&candidate.format);size_t length=0;
            r=audio_as_recommend_qos(&q,o.information,sizeof(o.information),&length);
            if(r!=AUDIO_OK)return r;
            o.code=1;o.length=(uint16_t)length;
        }
        if(o.code>1) {
            if(m==7)memset(&candidate,0,sizeof(candidate));else candidate=*current;
        }
    }
    *next=candidate;*outcome=o;return AUDIO_OK;
}
audio_result audio_as_plan_configure(const audio_as_configuration *current,uint16_t max_sdu,
    const uint8_t *p,size_t n,audio_as_configuration *next,audio_as_outcome *outcome)
{ return audio_as_plan_configure_checked(current,max_sdu,p,n,next,outcome,NULL,NULL); }
audio_result audio_as_encode_configured_ap(uint8_t group,uint8_t ap,const audio_as_configuration *c,
    uint8_t *out,size_t cap,size_t *length)
{
    if(!group || !ap || !c || !out || !length)return AUDIO_E_ARGUMENT;
    if(c->present!=0 && c->present!=4 && c->present!=5 && c->present!=7)return AUDIO_E_STATE;
    if(!c->present)return audio_as_encode_unconfigured_ap(group,ap,out,cap,length);
    if(c->metadata_length<1 || c->metadata_length>AUDIO_AS_METADATA_MAX)return AUDIO_E_STATE;
    size_t needed=4u+(size_t)c->metadata_length+1u;
    if(c->present&1)needed+=38;
    if(c->present&2)needed+=17;
    if(cap<needed)return AUDIO_E_QUEUE_FULL;
    out[0]=group;out[1]=ap;out[2]=(uint8_t)(needed-4);out[3]=0;size_t pos=4;
    for(unsigned type=1;type<=3;type++)if(c->present&bit(type)) {
        const uint8_t *source=type==1?c->codec:type==2?c->qos_bytes:c->metadata;
        size_t bytes=type==1?36u:type==2?15u:(size_t)c->metadata_length-1u;
        out[pos++]=(uint8_t)type;out[pos++]=(uint8_t)bytes;
        memcpy(out+pos,source+1,bytes);pos+=bytes;
    }
    *length=pos;return AUDIO_OK;
}
