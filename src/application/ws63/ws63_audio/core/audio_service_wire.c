#include "audio_service_wire.h"
#include <string.h>

static uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t get32(const uint8_t *p)
{ return (uint32_t)get16(p)|((uint32_t)get16(p+2)<<16); }
static void put16(uint8_t *p,uint16_t n) { p[0]=(uint8_t)n;p[1]=(uint8_t)(n>>8); }
static void put32(uint8_t *p,uint32_t n)
{ put16(p,(uint16_t)n);put16(p+2,(uint16_t)(n>>16)); }
static uint32_t get24(const uint8_t *p) { return get16(p)|((uint32_t)p[2]<<16); }
static void put24(uint8_t *p,uint32_t n) { put16(p,(uint16_t)n);p[2]=(uint8_t)(n>>16); }
static int valid_qos(const audio_as_sle_qos *q)
{
    /* T/XS10003-2025 V1.1 §8.10.1 (30003's §8.4.5 reference is stale).
     * Keep DLI range validation separate from the platform admission policy. */
    return q && q->set_id<=0xef && q->group_id<=0xef && q->adaptation<=1 &&
        q->interval_us>=255 && q->interval_us<=0xfffff && q->maximum_sdu<=0xfff &&
        q->transport_ms>=5 && q->transport_ms<=4000;
}
audio_result audio_as_decode_qos_item(const uint8_t *p,size_t n,audio_as_sle_qos *out,size_t *used)
{
    if(!p || !out || !used)return AUDIO_E_ARGUMENT;
    if(n<3)return AUDIO_E_DATA;
    if(p[0]!=2 || p[1]!=0 || p[2]!=2)return AUDIO_E_UNSUPPORTED;
    if(n<16)return AUDIO_E_DATA;
    audio_as_sle_qos q={get24(p+6),get16(p+9),get16(p+12),get16(p+14),p[3],p[4],p[5],p[11]};
    if(!valid_qos(&q))return AUDIO_E_UNSUPPORTED;
    *out=q;*used=16;return AUDIO_OK;
}
audio_result audio_as_encode_qos_item(const audio_as_sle_qos *q,uint8_t *p,size_t cap,size_t *length)
{
    if(!p || !length || !q)return AUDIO_E_ARGUMENT;
    if(!valid_qos(q))return AUDIO_E_UNSUPPORTED;
    if(cap<16)return AUDIO_E_QUEUE_FULL;
    p[0]=2;p[1]=0;p[2]=2;p[3]=q->set_id;p[4]=q->group_id;p[5]=q->adaptation;
    put24(p+6,q->interval_us);put16(p+9,q->maximum_sdu);p[11]=q->retransmissions;
    put16(p+12,q->transport_ms);put16(p+14,q->buffer_ms);*length=16;return AUDIO_OK;
}
audio_result audio_as_recommend_qos(const audio_as_sle_qos *q,uint8_t *p,size_t cap,size_t *length)
{
    if(!q || !p || !length)return AUDIO_E_ARGUMENT;
    if(!valid_qos(q))return AUDIO_E_UNSUPPORTED;
    if(cap<14)return AUDIO_E_QUEUE_FULL;
    /* Recommendation omits set/group identifiers. Hi3322 asms_encode_ep_rsp
     * independently packs 1+2+11 bytes for this branch; no HCI units inferred. */
    p[0]=2;p[1]=0;p[2]=2;p[3]=q->adaptation;put24(p+4,q->interval_us);
    put16(p+7,q->maximum_sdu);p[9]=q->retransmissions;
    put16(p+10,q->transport_ms);put16(p+12,q->buffer_ms);*length=14;return AUDIO_OK;
}
audio_result audio_as_recommend_pcm(const audio_pcm_format *format,uint8_t *p,size_t cap,size_t *length)
{
    if(!p || !length)return AUDIO_E_ARGUMENT;
    uint8_t bytes[38]={1,1,0,0,0,0,0};size_t size=0;
    audio_result r=audio_pcm_encode_config(format,bytes+8,30,&size);if(r!=AUDIO_OK)return r;
    if(cap<8+size)return AUDIO_E_QUEUE_FULL;
    bytes[7]=(uint8_t)size;memcpy(p,bytes,8+size);*length=8+size;return AUDIO_OK;
}

audio_result audio_as_next(audio_as_iterator *it,audio_as_entry *out)
{
    if(!it || !out)return AUDIO_E_ARGUMENT;
    if(!it->left)return AUDIO_E_STATE;
    size_t header=it->opcode==AUDIO_AS_CONFIGURE?3u:it->opcode==AUDIO_AS_RELEASE?2u:1u;
    if(!it->next || it->remaining<header)return AUDIO_E_DATA;
    uint16_t length=header==3u?get16(it->next+1):0;
    if((header==3u && !length) || length>it->remaining-header)return AUDIO_E_DATA;
    if(header==2u && it->next[1]>1)return AUDIO_E_DATA;
    audio_as_entry value={.id=it->next[0],.configuration=length?it->next+header:NULL,
        .length=length,.release_indication=header==2u?it->next[1]:0};
    it->next+=header+length;it->remaining-=header+length;--it->left;*out=value;
    return AUDIO_OK;
}
void audio_as_iterate(const audio_as_request *req,audio_as_iterator *it)
{
    if(!it)return;
    *it=req?(audio_as_iterator){req->entries,req->length,req->count,req->opcode}:(audio_as_iterator){0};
}
audio_result audio_as_decode_request(const uint8_t *p,size_t n,audio_as_request *out)
{
    if(!p || !out)return AUDIO_E_ARGUMENT;
    if(n<2 || !p[1])return AUDIO_E_DATA;
    if(p[0]<AUDIO_AS_CONFIGURE || p[0]>AUDIO_AS_RELEASE)return AUDIO_E_UNSUPPORTED;
    audio_as_request req={p[0],p[1],p+2,n-2};audio_as_iterator it;audio_as_entry entry;
    uint8_t seen[32]={0};audio_as_iterate(&req,&it);
    while(it.left) {
        if(audio_as_next(&it,&entry)!=AUDIO_OK)return AUDIO_E_DATA;
        /* IDs including unknown/zero reach the service for result04. Duplicate
         * entries are malformed and must not apply a transition twice. */
        uint8_t bit=(uint8_t)(1u<<(entry.id&7u));
        if(seen[entry.id>>3]&bit)return AUDIO_E_DATA;
        seen[entry.id>>3]|=bit;
    }
    if(it.remaining)return AUDIO_E_DATA;
    *out=req;return AUDIO_OK;
}
audio_result audio_as_decode_pcm_item(const uint8_t *p,size_t n,audio_pcm_format *out,size_t *consumed)
{
    if(!p || !out || !consumed)return AUDIO_E_ARGUMENT;
    if(n<7 || !p[6] || p[6]>n-7)return AUDIO_E_DATA;
    if(p[0]!=1)return AUDIO_E_UNSUPPORTED;
    for(size_t i=1;i<6;i++)if(p[i])return AUDIO_E_UNSUPPORTED;
    audio_pcm_format format;
    audio_result r=audio_pcm_decode_config(p+7,p[6],&format);
    if(r!=AUDIO_OK)return r;
    *out=format;*consumed=7u+p[6];return AUDIO_OK;
}
audio_result audio_as_encode_capability(uint16_t maximum,uint32_t types,uint8_t *out,size_t cap,size_t *length)
{
    if(!out || !length || !types || (types&~0xfffu))return AUDIO_E_ARGUMENT;
    if(!audio_as_pcm_maximum_supported(maximum))return AUDIO_E_UNSUPPORTED;
    uint8_t wire[32]={1,0,0,0,0,0};size_t pcm_length=0;
    audio_result r=audio_pcm_encode_capability(wire+7,20,&pcm_length);
    if(r!=AUDIO_OK)return r;
    /* Locate type6 rather than coupling the envelope to one TLV offset. */
    for(size_t i=7;i<7+pcm_length;i+=2u+wire[i+1])if(wire[i]==6)put16(wire+i+2,maximum);
    wire[6]=(uint8_t)pcm_length;wire[7+pcm_length]=1; /* unicast only */
    put32(wire+8+pcm_length,types);
    size_t needed=12u+pcm_length;
    if(cap<needed)return AUDIO_E_QUEUE_FULL;
    memcpy(out,wire,needed);*length=needed;return AUDIO_OK;
}
audio_result audio_as_check_capability(const uint8_t *p,size_t n,const audio_pcm_format *format,uint32_t type)
{
    if(!p || !format || !type || (type&~0xfffu) || (type&(type-1u)))return AUDIO_E_ARGUMENT;
    if(n<1 || !p[0])return AUDIO_E_DATA;
    size_t offset=1;audio_result pcm=AUDIO_E_UNSUPPORTED;unsigned seen_pcm=0;
    for(unsigned i=0;i<p[0];i++) {
        if(n-offset<6)return AUDIO_E_DATA;
        size_t bytes=p[offset+5];
        if(bytes>n-offset-6)return AUDIO_E_DATA;
        if(!p[offset]) {
            if(seen_pcm++)return AUDIO_E_DATA;
            for(size_t j=1;j<5;j++)if(p[offset+j])return AUDIO_E_DATA;
            pcm=audio_pcm_check_peer(p+offset+6,bytes,format);
        }
        offset+=6u+bytes;
    }
    if(n-offset!=5)return AUDIO_E_DATA;
    if((p[offset]&~3u) || (get32(p+offset+1)&~0xfffu))return AUDIO_E_DATA;
    if(!(p[offset]&1u) || !(get32(p+offset+1)&type))return AUDIO_E_UNSUPPORTED;
    return pcm;
}
audio_result audio_as_encode_group(uint8_t group,uint16_t capability,uint16_t types,uint8_t *out,size_t cap,size_t *length)
{
    if(!capability || !types || capability==types || !out || !length)return AUDIO_E_ARGUMENT;
    if(cap<6)return AUDIO_E_QUEUE_FULL;
    out[0]=group;out[1]=0x21;put16(out+2,capability);put16(out+4,types);*length=6;return AUDIO_OK;
}
audio_result audio_as_encode_unconfigured_ap(uint8_t group,uint8_t ap,uint8_t *out,size_t cap,size_t *length)
{
    if(!group || !ap || !out || !length)return AUDIO_E_ARGUMENT;
    if(cap<4)return AUDIO_E_QUEUE_FULL;
    out[0]=group;out[1]=ap;put16(out+2,0);*length=4;return AUDIO_OK;
}
static int valid_result(const audio_as_result *r)
{
    if(r->length && !r->information)return 0;
    if(r->code==1) {
        const uint8_t *p=r->information;size_t n=r->length;
        if(!p || !n)return 0;
        if(p[0]==1) {
            if(n==2 && p[1]==0)return 1;
            if(n<8 || p[1]!=1 || n!=8u+p[7])return 0;
            for(unsigned i=2;i<7;i++)if(p[i])return 0;
            audio_pcm_format f;return audio_pcm_decode_config(p+8,p[7],&f)==AUDIO_OK;
        }
        if(p[0]==2 && n==14 && p[1]==0 && p[2]==2) {
            audio_as_sle_qos q={get24(p+4),get16(p+7),get16(p+10),get16(p+12),0,0,p[3],p[9]};
            return valid_qos(&q);
        }
        return 0; /* Non-transparent ports require their actual allocator. */
    }
    if(r->code==0 || (r->code>=2 && r->code<=4) || r->code==11 || r->code==12 || r->code==255)
        return r->length==0;
    if(r->code>=5 && r->code<=8) {
        unsigned maximum=r->code<=6?3u:4u;
        return r->length==1 && r->information[0]>=1 && r->information[0]<=maximum;
    }
    if(r->code==9 || r->code==10) {
        if(r->length<2 || !r->information[0] || r->length!=1u+r->information[0])return 0;
        for(unsigned i=1;i<r->length;i++)if(!r->information[i])return 0;
        return 1;
    }
    return 0; /* application-specific results need their own codecs */
}
audio_result audio_as_encode_response(const audio_as_request *req,const audio_as_result *results,size_t count,
                                     uint8_t *out,size_t cap,size_t *length)
{
    if(!req || !results || !out || !length || !count || count!=req->count)return AUDIO_E_ARGUMENT;
    audio_as_iterator it;audio_as_entry entry;audio_as_iterate(req,&it);
    size_t needed=2;
    for(size_t i=0;i<count;i++) {
        if(!valid_result(&results[i]))return AUDIO_E_ARGUMENT;
        if(audio_as_next(&it,&entry)!=AUDIO_OK)return AUDIO_E_DATA;
        needed+=2u+results[i].length;
    }
    if(it.remaining)return AUDIO_E_DATA;
    if(cap<needed)return AUDIO_E_QUEUE_FULL;
    /* All checks precede publication; output must not overlap request/results. */
    out[0]=req->opcode;out[1]=req->count;size_t offset=2;audio_as_iterate(req,&it);
    for(size_t i=0;i<count;i++) {
        (void)audio_as_next(&it,&entry);out[offset++]=entry.id;
        out[offset++]=(uint8_t)(results[i].code | (results[i].length?0x80u:0u));
        if(results[i].length)memcpy(out+offset,results[i].information,results[i].length);
        offset+=results[i].length;
    }
    *length=needed;return AUDIO_OK;
}
