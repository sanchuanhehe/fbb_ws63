#include "audio_device_info.h"
#include "audio_service_wire.h"
#include <string.h>

static uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t get32(const uint8_t *p)
{ return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void put32(uint8_t *p,uint32_t v)
{ for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(v>>(8u*i)); }
static int streams_valid(const audio_device_stream_types *s)
{ return s && !(s->supported&~0xfffu) && !((s->transmit|s->receive)&~s->supported); }
static int streams_equal(const audio_device_stream_types *a,const audio_device_stream_types *b)
{ return a->supported==b->supported && a->transmit==b->transmit && a->receive==b->receive; }
static int utf8(const uint8_t *p,size_t n)
{
    for(size_t i=0;i<n;) {
        uint32_t v=p[i++],minimum=0;unsigned more=0;
        if(!v)return 0;
        if(v<0x80)continue;
        if(v>=0xc2 && v<=0xdf) { v&=31;more=1;minimum=0x80; }
        else if(v>=0xe0 && v<=0xef) { v&=15;more=2;minimum=0x800; }
        else if(v>=0xf0 && v<=0xf4) { v&=7;more=3;minimum=0x10000; }
        else return 0;
        if(more>n-i)return 0;
        while(more--) { if((p[i]&0xc0)!=0x80)return 0;v=(v<<6)|(p[i++]&63u); }
        if(v<minimum || v>0x10ffff || (v>=0xd800 && v<=0xdfff))return 0;
    }
    return 1;
}
audio_result audio_device_pcm_baseline(audio_pcm_format *f,audio_device_stream_types *s)
{
    if(!f || !s)return AUDIO_E_ARGUMENT;
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_20MS_EXPERIMENT) || defined(WS63_AUDIO_PCM_PERIOD_SWITCH)
    return AUDIO_E_UNSUPPORTED;
#else
    *f=audio_pcm_16k(10000);*s=(audio_device_stream_types){1,1,1};return AUDIO_OK;
#endif
}
audio_result audio_device_pcm_admit(const audio_pcm_format *f)
{
    if(!f)return AUDIO_E_ARGUMENT;
    audio_pcm_format b;audio_device_stream_types s;
    audio_result r=audio_device_pcm_baseline(&b,&s);if(r!=AUDIO_OK)return r;
    return f->sample_rate_hz==b.sample_rate_hz && f->interval_us==b.interval_us &&
        f->sdu_bytes==b.sdu_bytes && f->bits==b.bits && f->channels==b.channels &&
        f->signed_samples==b.signed_samples && f->little_endian==b.little_endian?AUDIO_OK:AUDIO_E_UNSUPPORTED;
}
audio_result audio_device_pcm_capability(uint8_t *p,size_t n,size_t *length)
{
    audio_pcm_format b;audio_device_stream_types s;
    audio_result r=audio_device_pcm_baseline(&b,&s);if(r!=AUDIO_OK)return r;
    return audio_as_encode_capability(b.sdu_bytes,s.supported,p,n,length);
}
audio_result audio_device_info_encode(const audio_device_stream_types *s,const uint8_t *name,size_t n,
    uint8_t *a,size_t ac,size_t *al,uint8_t *r,size_t rc,size_t *rl)
{
    if(!streams_valid(s) || !s->supported || !name || !n || n>AUDIO_DI_NAME_MAX || !utf8(name,n) ||
       !a || !al || !r || !rl || al==rl)return AUDIO_E_ARGUMENT;
    if(ac<28 || rc<n+2)return AUDIO_E_QUEUE_FULL;
    const uint8_t head[]={1,1,1,2,1,2,7,4,5,6,6,6,3,14,6,6};
    memcpy(a,head,sizeof(head));put32(a+16,s->supported);put32(a+20,s->transmit);put32(a+24,s->receive);
    r[0]=0x0b;r[1]=(uint8_t)n;memcpy(r+2,name,n);*al=28;*rl=n+2;return AUDIO_OK;
}
static audio_result name_field(audio_device_info *s,uint8_t t,const uint8_t *p,size_t n)
{
    if(!n || n>AUDIO_DI_NAME_MAX || !utf8(p,n))return AUDIO_E_DATA;
    if(s->seen&AUDIO_DI_SEEN_NAME) {
        size_t common=s->name_length<n?s->name_length:n;
        if(memcmp(s->name,p,common) || (s->name_complete && t==0x0b && n!=s->name_length) ||
           (s->name_complete && t==0x0a && n>=s->name_length) ||
           (!s->name_complete && t==0x0b && n<=s->name_length) ||
           (!s->name_complete && t==0x0a && n!=s->name_length))return AUDIO_E_DATA;
        ++s->duplicates;
        if(s->name_complete || t==0x0a)return AUDIO_OK;
    }
    memcpy(s->name,p,n);s->name_length=(uint8_t)n;s->name_complete=(uint8_t)(t==0x0b);
    s->seen|=AUDIO_DI_SEEN_NAME;return AUDIO_OK;
}
audio_result audio_device_info_decode(const uint8_t *p,size_t n,audio_device_info *out)
{
    if(!p || !n || n>AUDIO_DI_INPUT_MAX || !out)return AUDIO_E_ARGUMENT;
    audio_device_info s={0};
    /* Keep full UUID membership for complete/partial consistency, including
     * services this audio-only consumer does not understand. Bounded127 UUIDs. */
    uint16_t uuids[127];size_t count=0,complete_count=0;uint8_t complete_seen=0;
    for(size_t pos=0;pos<n;) {
        if(n-pos<2)return AUDIO_E_DATA;
        uint8_t t=p[pos++],length=p[pos++];const uint8_t *v=p+pos;
        if(length>n-pos)return AUDIO_E_DATA;
        pos+=length;
        if(t==1 || t==2) {
            uint8_t seen=(uint8_t)(t==1?AUDIO_DI_SEEN_LEVEL:AUDIO_DI_SEEN_ACCESS);
            uint8_t *value=t==1?&s.level:&s.access;
            if(length!=1 || (t==1?v[0]>4:(v[0]&~3u)!=0))return AUDIO_E_DATA;
            if(s.seen&seen) { if(*value!=v[0])return AUDIO_E_DATA;++s.duplicates; }
            *value=v[0];s.seen|=seen;
        } else if(t==5 || t==7) {
            if(length<2 || (length&1u))return AUDIO_E_DATA;
            for(size_t j=0;j<length;j+=2) {
                uint16_t u=get16(v+j);size_t k=0;for(;k<count;k++)if(uuids[k]==u)break;
                if(k<count) { ++s.duplicates;continue; }
                if(complete_seen || count==127)return AUDIO_E_DATA;
                uuids[count++]=u;
            }
            if(t==5) {
                /* A complete list must include every previously seen partial
                 * UUID; compare sets (not number/order/duplicates). */
                for(size_t k=0;k<count;k++) {
                    size_t j=0;for(;j<length;j+=2)if(get16(v+j)==uuids[k])break;
                    if(j==length)return AUDIO_E_DATA;
                }
                if(complete_seen && count!=complete_count)return AUDIO_E_DATA;
                complete_count=count;complete_seen=1;
            }
            s.seen|=AUDIO_DI_SEEN_SERVICES;s.services_complete=complete_seen;
        } else if(t==3) {
            if(length<2)return AUDIO_E_DATA;
            if(get16(v)!=0x0606) { ++s.unknown;continue; }
            if(length!=14)return AUDIO_E_DATA;
            audio_device_stream_types streams={get32(v+2),get32(v+6),get32(v+10)};
            if(!streams_valid(&streams))return AUDIO_E_DATA;
            if(s.seen&AUDIO_DI_SEEN_STREAMS) {
                if(!streams_equal(&s.streams,&streams))return AUDIO_E_DATA;
                ++s.duplicates;
            }
            s.streams=streams;s.seen|=AUDIO_DI_SEEN_STREAMS;
        } else if(t==0x0a || t==0x0b) {
            audio_result e=name_field(&s,t,v,length);if(e!=AUDIO_OK)return e;
        } else ++s.unknown;
    }
    for(size_t i=0;i<count;i++) {
        if(uuids[i]==0x0605)s.services|=AUDIO_DI_SERVICE_ASMC;
        if(uuids[i]==0x0606)s.services|=AUDIO_DI_SERVICE_ASAP;
    }
    *out=s;return AUDIO_OK;
}
int audio_device_info_candidate(const audio_device_info *p,const audio_device_stream_types *local)
{
    return p && streams_valid(local) && (p->seen&AUDIO_DI_SEEN_STREAMS) && streams_valid(&p->streams) &&
        p->services==(AUDIO_DI_SERVICE_ASMC|AUDIO_DI_SERVICE_ASAP) &&
        ((local->transmit&p->streams.receive) || (local->receive&p->streams.transmit));
}
