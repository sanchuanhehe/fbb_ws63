#include "audio_iob_frame.h"
#include <string.h>

static int overlap(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    if(an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y)return 1;
    return an && bn && x<y+bn && y<x+an;
}
static void head(uint8_t *p,uint16_t length,uint8_t segment,uint8_t ordinal)
{
    p[0]=(uint8_t)(((unsigned)length<<3)|((unsigned)segment<<1));
    p[1]=(uint8_t)(length>>5);p[2]=ordinal;
}
audio_result audio_iob_periodic_extent_get(uint16_t maximum_sdu,uint16_t maximum_pdu,
    const audio_iob_periodic_layout *layout,audio_iob_periodic_extent *out)
{
    if(!layout || !out || overlap(layout,sizeof(*layout),out,sizeof(*out)) ||
       !maximum_sdu || maximum_sdu>4095 || !maximum_pdu || maximum_pdu>2047 ||
       layout->linked>1 || layout->type_index>1 ||
       (layout->mic_bytes && layout->mic_bytes!=4))return AUDIO_E_ARGUMENT;
    if(layout->version!=1)return AUDIO_E_UNSUPPORTED;
    uint16_t outer=(uint16_t)(2u*layout->linked+2u*layout->type_index);
    if(maximum_pdu<=outer+AUDIO_IOB_PERIODIC_BODY_HEAD)return AUDIO_E_UNSUPPORTED;
    audio_iob_periodic_extent v={.data={maximum_sdu,
        (uint16_t)(maximum_pdu-outer-AUDIO_IOB_PERIODIC_BODY_HEAD)},
        .pdu_limit=maximum_pdu,.outer_bytes=(uint8_t)outer};
    audio_iob_periodic_shape shape;
    audio_result result=audio_iob_periodic_shape_get(&v.data,0,&shape);if(result!=AUDIO_OK)return result;
    v.fragments=shape.fragments;v.body_bytes=shape.body_capacity;
    v.pdu_bytes=(uint16_t)(v.body_bytes+outer);
    v.body_with_mic_bytes=(uint16_t)(v.body_bytes+layout->mic_bytes);
    v.phy_data_bytes=(uint16_t)(v.pdu_bytes+layout->mic_bytes);
    *out=v;return AUDIO_OK;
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
    head(body,in->length,in->segment,in->sdu_in_group);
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
audio_result audio_iob_periodic_shape_get(const audio_iob_periodic_geometry *g,
    unsigned fragment,audio_iob_periodic_shape *out)
{
    if(!g || !out || !g->max_sdu_bytes || g->max_sdu_bytes>4095 ||
       !g->max_fragment_data_bytes || g->max_fragment_data_bytes>AUDIO_IOB_DATA_MAX ||
       overlap(g,sizeof(*g),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    unsigned count=g->max_sdu_bytes<=g->max_fragment_data_bytes?1u:
        ((unsigned)g->max_sdu_bytes+g->max_fragment_data_bytes-1u)/g->max_fragment_data_bytes;
    if(count>AUDIO_IOB_PERIODIC_FRAGMENT_LIMIT)return AUDIO_E_UNSUPPORTED;
    if(fragment>=count)return AUDIO_E_ARGUMENT;
    unsigned offset=fragment*g->max_fragment_data_bytes;
    unsigned length=(unsigned)g->max_sdu_bytes-offset;
    if(length>g->max_fragment_data_bytes)length=g->max_fragment_data_bytes;
    unsigned segment=count==1?AUDIO_IOB_SEG_COMPLETE:!fragment?AUDIO_IOB_SEG_FIRST:
        fragment+1u==count?AUDIO_IOB_SEG_LAST:AUDIO_IOB_SEG_MIDDLE;
    *out=(audio_iob_periodic_shape){.data_offset=(uint16_t)offset,.data_capacity=(uint16_t)length,
        .body_capacity=(uint16_t)(length+AUDIO_IOB_PERIODIC_BODY_HEAD),
        .fragments=(uint8_t)count,.segment=(uint8_t)segment};
    return AUDIO_OK;
}
audio_result audio_iob_periodic_sdu_view_bounded(const audio_iob_periodic_geometry *g,
    uint8_t ordinal,unsigned fragment,const uint8_t *sdu,size_t length,
    unsigned fragment_cap,audio_iob_periodic_view *out)
{
    if(!g || !out || (!sdu && length) || ordinal>31 || overlap(g,sizeof(*g),out,sizeof(*out)) ||
       overlap(sdu,length,out,sizeof(*out)) || !fragment_cap ||
       fragment_cap>AUDIO_IOB_PERIODIC_FRAGMENT_LIMIT)return AUDIO_E_ARGUMENT;
    audio_iob_periodic_shape shape;audio_result result=audio_iob_periodic_shape_get(g,fragment,&shape);
    if(result!=AUDIO_OK)return result;
    if(shape.fragments>fragment_cap)return AUDIO_E_UNSUPPORTED;
    if(length>g->max_sdu_bytes)return AUDIO_E_ARGUMENT;
    size_t amount=length>shape.data_offset?length-shape.data_offset:0;
    if(amount>shape.data_capacity)amount=shape.data_capacity;
    audio_iob_periodic_view v={.data=amount?sdu+shape.data_offset:NULL,.length=(uint16_t)amount,
        .data_capacity=shape.data_capacity,.fragments=shape.fragments};
    head(v.head,v.length,shape.segment,ordinal);*out=v;return AUDIO_OK;
}
audio_result audio_iob_periodic_sdu_view(const audio_iob_periodic_geometry *g,
    uint8_t ordinal,unsigned fragment,const uint8_t *sdu,size_t length,audio_iob_periodic_view *out)
{
    return audio_iob_periodic_sdu_view_bounded(g,ordinal,fragment,sdu,length,
        AUDIO_IOB_PERIODIC_FRAGMENT_LIMIT,out);
}
audio_result audio_iob_periodic_sdu_encode(const audio_iob_periodic_geometry *g,
    uint8_t ordinal,unsigned fragment,const uint8_t *sdu,size_t length,
    uint8_t *body,size_t capacity,size_t *written)
{
    if(!body || !written)return AUDIO_E_ARGUMENT;
    audio_iob_periodic_view v;audio_result result=audio_iob_periodic_sdu_view(g,ordinal,fragment,sdu,length,&v);
    if(result!=AUDIO_OK)return result;
    size_t size=(size_t)v.length+AUDIO_IOB_PERIODIC_BODY_HEAD;
    if(overlap(sdu,length,body,size) || overlap(sdu,length,written,sizeof(*written)) ||
       overlap(g,sizeof(*g),body,size) || overlap(g,sizeof(*g),written,sizeof(*written)))
        return AUDIO_E_ARGUMENT;
    if(capacity<size)return AUDIO_E_RESOURCE;
    if(overlap(body,size,written,sizeof(*written)))return AUDIO_E_ARGUMENT;
    memcpy(body,v.head,sizeof(v.head));if(v.length)memcpy(body+sizeof(v.head),v.data,v.length);
    *written=size;return AUDIO_OK;
}
