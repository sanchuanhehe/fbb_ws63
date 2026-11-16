#include "audio_iob_frame.h"
#include <string.h>

static int overlap(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    if(an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y)return 1;
    return an && bn && x<y+bn && y<x+an;
}
audio_result audio_iob_periodic_frame_encode(const audio_iob_periodic_frame *in,
    uint8_t *body,size_t capacity,size_t *written)
{
    if(!in || !body || !written || (!in->data && in->length))return AUDIO_E_ARGUMENT;
    if(in->length>AUDIO_IOB_DATA_MAX || in->segment>AUDIO_IOB_SEG_LAST || in->sdu_in_group>31)
        return AUDIO_E_ARGUMENT;
    size_t size=(size_t)in->length+AUDIO_IOB_PERIODIC_BODY_HEAD;
    if(capacity<size)return AUDIO_E_RESOURCE;
    if(overlap(in,sizeof(*in),body,size) || overlap(in,sizeof(*in),written,sizeof(*written)) ||
       overlap(body,size,written,sizeof(*written)) || overlap(in->data,in->length,body,size) ||
       overlap(in->data,in->length,written,sizeof(*written)))return AUDIO_E_ARGUMENT;
    body[0]=(uint8_t)(((unsigned)in->length<<3)|((unsigned)in->segment<<1));
    body[1]=(uint8_t)(in->length>>5);body[2]=in->sdu_in_group;
    if(in->length)memcpy(body+AUDIO_IOB_PERIODIC_BODY_HEAD,in->data,in->length);
    *written=size;return AUDIO_OK;
}
audio_result audio_iob_periodic_frame_decode(const uint8_t *body,size_t size,
    audio_iob_periodic_frame *out)
{
    if(!body || !out)return AUDIO_E_ARGUMENT;
    if(size<AUDIO_IOB_PERIODIC_BODY_HEAD || size>AUDIO_IOB_DATA_MAX+AUDIO_IOB_PERIODIC_BODY_HEAD)
        return AUDIO_E_DATA;
    if(overlap(body,size,out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    /* Do not interpret an aperiodic offset byte as a periodic SDU ordinal. */
    if(body[0]&1u)return AUDIO_E_UNSUPPORTED;
    if((body[1]&0xc0u) || (body[2]&0xc0u))return AUDIO_E_DATA;
    if(body[2]&0x20u)return AUDIO_E_UNSUPPORTED;
    uint16_t length=(uint16_t)((body[0]>>3)|((unsigned)(body[1]&0x3fu)<<5));
    if((size_t)length!=size-AUDIO_IOB_PERIODIC_BODY_HEAD)return AUDIO_E_DATA;
    *out=(audio_iob_periodic_frame){.data=body+AUDIO_IOB_PERIODIC_BODY_HEAD,.length=length,
        .segment=(uint8_t)((body[0]>>1)&3u),.sdu_in_group=body[2]};
    return AUDIO_OK;
}
