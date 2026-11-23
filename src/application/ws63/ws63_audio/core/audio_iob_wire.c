#include "audio_iob_wire.h"
#include <string.h>

typedef struct { size_t offset; unsigned bits; uint32_t max; } field;
#define F(n,b,m) {offsetof(audio_iob_wire,n),b,m}
#define R(b) {sizeof(audio_iob_wire),b,0}
static const field ids[]={F(set_id,8,255),F(group_id,8,255)};
static const field instant[]={F(instant,32,0x3fffffff)};
static const field timing[]={
    F(group_interval,16,65535),F(event_interval,16,65535),
    F(intra_us,16,65535),F(inter_us,16,65535),F(events,8,255),
    F(anchor_delay_us,24,0xffffff),F(reference_delay_us,24,0xffffff)};
static const field slot[]={F(slot,3,4),R(2)};
static const field tag[]={F(tag,4,15),R(1)};
static const field tail[]={
    F(receiver_order,1,1),F(first_adaptation,1,1),F(second_adaptation,1,1),
    F(first_id,24,0xffffff),F(second_id,24,0xffffff),
    /* Section7.3.2.37 refers to table17: encodings14/15 are reserved. */
    F(first_frame,4,13),F(second_frame,4,13),
    F(first_bw,2,2),F(second_bw,2,2),F(first_pilot,2,3),F(second_pilot,2,3),
    F(first_sdu,12,4095),F(second_sdu,12,4095),
    F(first_period_us,20,0xfffff),F(second_period_us,20,0xfffff),
    F(first_pdu,11,2047),F(second_pdu,11,2047),
    F(first_max_time,9,511),F(second_max_time,9,511),
    F(first_new_packets,4,15),F(second_new_packets,4,15),
    F(first_crc,32,UINT32_MAX),F(second_crc,32,UINT32_MAX),
    F(first_flush,8,255),F(second_flush,8,255),
    F(first_crc_type,1,1),F(second_crc_type,1,1),
    F(first_feedback,6,34),F(second_feedback,3,7),R(5)};
static const field update_tag[]={F(tag,4,15),R(4)};
static const field offset[]={F(update_offset,16,65535)};
static const field terminate[]={F(logical_id,24,0xffffff),F(reason,8,255)};
#undef F
#undef R

static int required_counts(uint16_t opcode,const audio_iob_wire *v)
{
    if(opcode!=AUDIO_IOB_PARAMETERS_RSP &&
       (!v->first_max_time || !v->second_max_time ||
        !v->first_new_packets || !v->second_new_packets))return 0;
    return opcode!=AUDIO_IOB_ESTABLISH || (v->first_flush && v->second_flush);
}

static int compare_fields(const audio_iob_wire *a,const audio_iob_wire *b,
    const field *f,size_t count,int compare,int *different)
{
    for(size_t i=0;i<count;i++) {
        if(f[i].offset==sizeof(*a))continue; /* codec writes reserved zero */
        uint32_t x,y;
        memcpy(&x,(const uint8_t *)a+f[i].offset,sizeof(x));
        memcpy(&y,(const uint8_t *)b+f[i].offset,sizeof(y));
        if(x>f[i].max || y>f[i].max)return 0;
        if(compare && x!=y)*different=1;
    }
    return 1;
}
audio_result audio_iob_wire_establish_phase_match(const audio_iob_wire *a,const audio_iob_wire *b)
{
    if(!a || !b)return AUDIO_E_ARGUMENT;
    int different=0;
#define SAME(part,cmp) do { if(!compare_fields(a,b,part,sizeof(part)/sizeof(part[0]),cmp,&different))return AUDIO_E_DATA; } while(0)
    SAME(ids,1);SAME(instant,0);SAME(timing,1);SAME(slot,1);SAME(tail,1);
#undef SAME
    /* Validate all fields before reporting a legal mismatch, just as both
     * full encodes preceded the old byte comparison. Invalid wins over diff. */
    if(!required_counts(AUDIO_IOB_ESTABLISH,a) || !required_counts(AUDIO_IOB_ESTABLISH,b))return AUDIO_E_DATA;
    return different?AUDIO_E_UNSUPPORTED:AUDIO_OK;
}

size_t audio_iob_wire_size(uint16_t opcode)
{
    switch(opcode) {
    case AUDIO_IOB_TERMINATE:return 4;
    case AUDIO_IOB_ESTABLISH:return 56;
    case AUDIO_IOB_PARAMETERS_REQ:case AUDIO_IOB_PARAMETERS_RSP:return 52;
    case AUDIO_IOB_UPDATE_REQ:return 3;
    case AUDIO_IOB_UPDATE_IND:return 9;
    default:return 0;
    }
}

/* Byte operations avoid packed/unaligned native ABI assumptions. Arrays above
 * describe consecutive LSB-first standard fields; no host C bitfields. */
static int fields(const audio_iob_wire *v,audio_iob_wire *decoded,uint8_t *bytes,size_t *bit,
                  const field *f,size_t count,int read)
{
    for(size_t n=0;n<count;n++) {
        uint32_t x=0;
        int reserved=f[n].offset==sizeof(*v);
        if(!read && !reserved) memcpy(&x,(const uint8_t *)v+f[n].offset,sizeof(x));
        if(!read && x>f[n].max) return 0;
        /* Same LSB-first schema, including partial/reserved bytes. Process
         * only the current byte's portion: no unaligned/native-word access,
         * shift by32 or cross-call validation cache. Staged output and both
         * range checks retain their original failure/rollback semantics. */
        for(unsigned i=0;i<f[n].bits;) {
            size_t at=*bit/8;unsigned shift=(unsigned)(*bit%8);
            unsigned take=8u-shift,left=f[n].bits-i;
            if(take>left)take=left;
            uint32_t mask=(1u<<take)-1u;
            if(read)x|=(((uint32_t)(bytes[at]>>shift))&mask)<<i;
            else bytes[at]|=(uint8_t)(((x>>i)&mask)<<shift);
            i+=take;*bit+=take;
        }
        if(x>f[n].max) return 0;
        if(read && !reserved) memcpy((uint8_t *)decoded+f[n].offset,&x,sizeof(x));
    }
    return 1;
}

static int transfer(uint16_t opcode,const audio_iob_wire *v,audio_iob_wire *decoded,uint8_t *p,int read)
{
    size_t bit=0;
#define PART(a) do { if(!fields(v,decoded,p,&bit,a,sizeof(a)/sizeof(a[0]),read)) return 0; } while(0)
    if(opcode==AUDIO_IOB_TERMINATE) { PART(terminate); }
    else if(opcode==AUDIO_IOB_UPDATE_REQ || opcode==AUDIO_IOB_UPDATE_IND) {
        PART(update_tag); PART(ids);
        if(opcode==AUDIO_IOB_UPDATE_IND) { PART(instant); PART(offset); }
    } else {
        PART(ids);
        if(opcode==AUDIO_IOB_ESTABLISH) { PART(instant); }
        PART(timing);
        if(opcode==AUDIO_IOB_ESTABLISH) { PART(slot); } else { PART(tag); }
        PART(tail);
        if(!required_counts(opcode,v))return 0;
    }
#undef PART
    return bit==audio_iob_wire_size(opcode)*8;
}

audio_result audio_iob_wire_decode(uint16_t opcode,const uint8_t *p,size_t n,audio_iob_wire *out)
{
    size_t expected=audio_iob_wire_size(opcode);
    if(!expected) return AUDIO_E_UNSUPPORTED;
    if(!p || !out) return AUDIO_E_ARGUMENT;
    if(n!=expected) return AUDIO_E_DATA;
    audio_iob_wire v={0}; uint8_t bytes[AUDIO_IOB_WIRE_MAX];
    memcpy(bytes,p,n);
    if(!transfer(opcode,&v,&v,bytes,1)) return AUDIO_E_DATA;
    *out=v; return AUDIO_OK;
}

audio_result audio_iob_wire_encode(uint16_t opcode,const audio_iob_wire *v,uint8_t *p,size_t n,size_t *written)
{
    size_t expected=audio_iob_wire_size(opcode);
    if(!expected) return AUDIO_E_UNSUPPORTED;
    if(!p || !v || !written || n<expected) return AUDIO_E_ARGUMENT;
    /* Encoding only reads fields: no full mutable wire copy is needed.
     * Keep staged bytes so failure leaves caller output and written unchanged. */
    uint8_t bytes[AUDIO_IOB_WIRE_MAX]={0};
    if(!transfer(opcode,v,NULL,bytes,0)) return AUDIO_E_ARGUMENT;
    memcpy(p,bytes,expected); *written=expected; return AUDIO_OK;
}

audio_result audio_iob_parameters_decode(uint16_t op,const uint8_t *p,size_t n,audio_iob_wire *actual)
{
    if(op!=AUDIO_IOB_PARAMETERS_REQ && op!=AUDIO_IOB_PARAMETERS_RSP)return AUDIO_E_UNSUPPORTED;
    if(!actual)return AUDIO_E_ARGUMENT;
    audio_iob_wire v;
    audio_result r=audio_iob_wire_decode(op,p,n,&v);if(r!=AUDIO_OK)return r;
    ++v.first_flush;++v.second_flush;
    if(op==AUDIO_IOB_PARAMETERS_RSP) {
        ++v.first_max_time;++v.second_max_time;
        ++v.first_new_packets;++v.second_new_packets;
    }
    *actual=v;return AUDIO_OK;
}

audio_result audio_iob_parameters_encode(uint16_t op,const audio_iob_wire *actual,
    uint8_t *p,size_t n,size_t *written)
{
    if(op!=AUDIO_IOB_PARAMETERS_REQ && op!=AUDIO_IOB_PARAMETERS_RSP)return AUDIO_E_UNSUPPORTED;
    if(!actual)return AUDIO_E_ARGUMENT;
    unsigned response=op==AUDIO_IOB_PARAMETERS_RSP;
    if(!actual->first_flush || actual->first_flush>256u ||
       !actual->second_flush || actual->second_flush>256u ||
       !actual->first_max_time || actual->first_max_time>511u+response ||
       !actual->second_max_time || actual->second_max_time>511u+response ||
       !actual->first_new_packets || actual->first_new_packets>15u+response ||
       !actual->second_new_packets || actual->second_new_packets>15u+response)return AUDIO_E_ARGUMENT;
    audio_iob_wire v=*actual;
    --v.first_flush;--v.second_flush;
    if(response) {
        --v.first_max_time;--v.second_max_time;
        --v.first_new_packets;--v.second_new_packets;
    }
    return audio_iob_wire_encode(op,&v,p,n,written);
}
