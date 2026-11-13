#include "audio_service_peer.h"
#include <string.h>

static uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t get32(const uint8_t *p)
{ return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
audio_result audio_as_peer_decode_group(const uint8_t *p,size_t n,audio_as_peer_group *out)
{
    if(!p || !out)return AUDIO_E_ARGUMENT;
    if(n<2)return AUDIO_E_DATA;
    if(p[1]&0xc0u)return AUDIO_E_UNSUPPORTED;
    audio_as_peer_group g={.id=p[0],.types=p[1]};size_t offset=2;
    for(unsigned bit=0;bit<6;++bit)if(g.types&(1u<<bit)) {
        if(n-offset<2)return AUDIO_E_DATA;
        uint16_t handle=get16(p+offset);if(!handle)return AUDIO_E_DATA;
        for(unsigned previous=0;previous<bit;++previous)if(g.handles[previous]==handle)return AUDIO_E_DATA;
        g.handles[bit]=handle;offset+=2;
    }
    if(offset!=n)return AUDIO_E_DATA;
    *out=g;return AUDIO_OK;
}
audio_result audio_as_peer_decode_ap(const uint8_t *p,size_t n,audio_as_peer_ap *out)
{
    if(!p || !out)return AUDIO_E_ARGUMENT;
    if(n<4 || !p[0] || !p[1] || (size_t)get16(p+2)!=n-4)return AUDIO_E_DATA;
    uint8_t seen=0;
    for(size_t pos=4;pos<n;) {
        if(n-pos<2)return AUDIO_E_DATA;
        uint8_t type=p[pos],length=p[pos+1];pos+=2;
        if(length>n-pos || !length)return AUDIO_E_DATA;
        if(!type || type>4)return AUDIO_E_UNSUPPORTED;
        if(seen&(1u<<type))return AUDIO_E_DATA;
        if(type==4 && length!=4)return AUDIO_E_DATA;
        seen|=(uint8_t)(1u<<type);pos+=length;
    }
    *out=(audio_as_peer_ap){p[0],p[1],get16(p+2)};return AUDIO_OK;
}
static int ap_kind(uint16_t uuid) { return uuid==0x1015?1:uuid==0x1016?2:0; }
static int group_kind(uint16_t uuid) { return uuid==0x1019?1:uuid==0x101f?2:0; }
static const audio_as_peer_property *find(const audio_as_peer_database *d,uint16_t handle)
{
    for(size_t i=0;i<d->count;++i)if(d->properties[i].handle==handle)return &d->properties[i];
    return NULL;
}
static audio_result group_refs(const audio_as_peer_database *d,const audio_as_peer_property *p,
    audio_as_peer_group *g)
{
    audio_result r=audio_as_peer_decode_group(p->value,p->length,g);if(r!=AUDIO_OK)return r;
    /* Mandatory capability and current direction availability, table25. */
    if((g->types&0x21u)!=0x21u)return AUDIO_E_DATA;
    int kind=group_kind(p->uuid);
    for(unsigned bit=0;bit<6;++bit)if(g->types&(1u<<bit)) {
        const audio_as_peer_property *v=find(d,g->handles[bit]);
        uint16_t expected=(uint16_t)(bit==5?(kind==1?0x1077:0x1078):(kind==1?0x101a:0x1020)+bit);
        if(!v || v->service!=0x0606 || v->uuid!=expected)return AUDIO_E_DATA;
    }
    return AUDIO_OK;
}
static audio_result database(const audio_as_peer_database *d)
{
    if(!d->count || !d->properties || !d->control_first || d->control_last<=d->control_first ||
       !d->capability_first || d->capability_last<=d->capability_first ||
       !(d->control_last<d->capability_first || d->capability_last<d->control_first))return AUDIO_E_DATA;
    if(d->count>AUDIO_AS_PEER_PROPERTIES)return AUDIO_E_QUEUE_FULL;
    for(size_t i=0;i<d->count;++i) {
        const audio_as_peer_property *p=&d->properties[i];
        uint16_t first=p->service==0x0605?d->control_first:d->capability_first;
        uint16_t last=p->service==0x0605?d->control_last:d->capability_last;
        if((p->service!=0x0605 && p->service!=0x0606) || p->handle<=first || p->handle>last ||
           (p->length && !p->value))return AUDIO_E_DATA;
        if(p->length>AUDIO_AS_PEER_VALUE_MAX)return AUDIO_E_QUEUE_FULL;
        int ap=ap_kind(p->uuid),group=group_kind(p->uuid);
        if((ap && p->service!=0x0605) || (group && p->service!=0x0606))return AUDIO_E_DATA;
        if((ap || group) && !p->value)return AUDIO_E_DATA;
        audio_as_peer_ap a={0};audio_as_peer_group g={0};
        audio_result r=ap?audio_as_peer_decode_ap(p->value,p->length,&a):
            group?group_refs(d,p,&g):AUDIO_OK;
        if(r!=AUDIO_OK)return r;
        for(size_t j=0;j<i;++j) {
            const audio_as_peer_property *other=&d->properties[j];
            if(other->handle==p->handle)return AUDIO_E_DATA;
            /* Earlier values have already passed structural parsing. */
            if(ap && ap_kind(other->uuid) && other->value[1]==a.id)return AUDIO_E_DATA;
            if(group && group_kind(other->uuid)==group && other->value[0]==g.id)return AUDIO_E_DATA;
        }
    }
    return AUDIO_OK;
}
static audio_result endpoint(const audio_as_peer_database *d,const audio_as_peer_property *ap,
    const audio_pcm_format *format,uint32_t type,audio_as_peer_endpoint *out)
{
    int kind=ap_kind(ap->uuid);const audio_as_peer_property *gp=NULL;
    for(size_t i=0;i<d->count;++i) {
        const audio_as_peer_property *p=&d->properties[i];
        if(group_kind(p->uuid)==kind && p->value[0]==ap->value[0]) { gp=p;break; }
    }
    if(!gp)return AUDIO_E_DATA;
    audio_as_peer_group g;audio_result r=group_refs(d,gp,&g);if(r!=AUDIO_OK)return r;
    const audio_as_peer_property *cap=find(d,g.handles[0]),*types=find(d,g.handles[5]);
    if(!cap->value || !cap->length)return AUDIO_E_DATA;
    if(types->length!=4 || !types->value || (get32(types->value)&~0xfffu))return AUDIO_E_DATA;
    r=audio_as_check_capability(cap->value,cap->length,format,type);
    if(r!=AUDIO_OK)return r;
    if(!(get32(types->value)&type))return AUDIO_E_UNSUPPORTED;
    if(get16(ap->value+2))return AUDIO_E_BUSY;
    *out=(audio_as_peer_endpoint){ap->handle,gp->handle,cap->handle,types->handle,ap->value[1],g.id};
    return AUDIO_OK;
}
audio_result audio_as_peer_select_pcm(const audio_as_peer_database *d,uint32_t generation,
    const audio_pcm_format *format,uint32_t type,uint8_t directions,audio_as_peer_selection *out)
{
    if(!d || !out || !format || !generation || !type || (type&(type-1u)) || (type&~0xfffu) ||
       !directions || (directions&~3u))return AUDIO_E_ARGUMENT;
    if(d->generation!=generation)return AUDIO_E_STALE;
    audio_pcm_layout layout;audio_result r=audio_pcm_measure_layout(format,&layout);if(r!=AUDIO_OK)return r;
    r=database(d);if(r!=AUDIO_OK)return r;
    audio_as_peer_selection next={.generation=generation,.stream_type=type,.directions=directions};
    unsigned found=0,busy=0;
    for(size_t i=0;i<d->count;++i) {
        const audio_as_peer_property *p=&d->properties[i];int kind=ap_kind(p->uuid);if(!kind)continue;
        audio_as_peer_endpoint e={0};r=endpoint(d,p,format,type,&e);
        /* Do not hide malformed references in an unselected direction/AP. */
        if(r!=AUDIO_OK && r!=AUDIO_E_UNSUPPORTED && r!=AUDIO_E_BUSY)return r;
        unsigned direction=kind==1?AUDIO_AS_LOCAL_RX:AUDIO_AS_LOCAL_TX;
        if(!(directions&direction))continue;
        if(r==AUDIO_E_BUSY) { busy|=direction;continue; }
        if(r!=AUDIO_OK)continue;
        audio_as_peer_endpoint *chosen=kind==1?&next.receive:&next.transmit;
        if(!chosen->ap || e.ap<chosen->ap)*chosen=e;
        found|=direction;
    }
    if((found&directions)!=directions)return ((found|busy)&directions)==directions?AUDIO_E_BUSY:AUDIO_E_UNSUPPORTED;
    *out=next;return AUDIO_OK;
}
