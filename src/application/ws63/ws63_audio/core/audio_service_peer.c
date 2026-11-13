#include "audio_service_peer.h"
#include "audio_service_config.h"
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
audio_result audio_as_peer_check_ap(const uint8_t *p,size_t n,const audio_as_peer_endpoint *endpoint,
    const audio_pcm_format *f,const audio_as_sle_qos *q,uint8_t media,int configured)
{
    if(!endpoint || !endpoint->ap || !endpoint->group || !f || !q || !media ||
       (configured!=0 && configured!=1))return AUDIO_E_ARGUMENT;
    if(n>AUDIO_AS_PEER_VALUE_MAX)return AUDIO_E_QUEUE_FULL;
    audio_as_peer_ap ap;audio_result r=audio_as_peer_decode_ap(p,n,&ap);if(r!=AUDIO_OK)return r;
    if(ap.id!=endpoint->ap || ap.group!=endpoint->group)return AUDIO_E_DATA;
    if(!configured)return ap.content_length?AUDIO_E_DATA:AUDIO_OK;
    /* Table2's item length is not part of a table10 configuration item.
     * Reuse the real configuration parser instead of interpreting fixed byte
     * offsets or demanding the server reproduce our serialization order. */
    uint8_t items[AUDIO_AS_PEER_VALUE_MAX];size_t used=0;
    for(size_t pos=4;pos<n;pos+=2u+p[pos+1]) {
        unsigned type=p[pos],length=p[pos+1];
        if(type==4)return AUDIO_E_UNSUPPORTED; /* no non-transparent ports in this profile */
        if(used+1u+length>sizeof(items))return AUDIO_E_QUEUE_FULL;
        items[used++]=(uint8_t)type;memcpy(items+used,p+pos+2,length);used+=length;
    }
    if(!used)return AUDIO_E_DATA;
    static const audio_as_configuration empty={0};
    audio_as_configuration actual;audio_as_outcome outcome;
    r=audio_as_plan_configure(&empty,f->sdu_bytes,items,used,&actual,&outcome);
    if(r!=AUDIO_OK)return r;
    if(outcome.code || actual.present!=AUDIO_AS_CONFIGURED)return AUDIO_E_DATA;
    const audio_pcm_format *a=&actual.format;const audio_as_sle_qos *b=&actual.qos;
    if(a->sample_rate_hz!=f->sample_rate_hz || a->interval_us!=f->interval_us ||
       a->sdu_bytes!=f->sdu_bytes || a->bits!=f->bits || a->channels!=f->channels ||
       a->signed_samples!=f->signed_samples || a->little_endian!=f->little_endian ||
       b->interval_us!=q->interval_us || b->maximum_sdu!=q->maximum_sdu ||
       b->transport_ms!=q->transport_ms || b->buffer_ms!=q->buffer_ms ||
       b->set_id!=q->set_id || b->group_id!=q->group_id ||
       b->adaptation!=q->adaptation || b->retransmissions!=q->retransmissions)return AUDIO_E_DATA;
    for(size_t pos=1;pos<actual.metadata_length;pos+=2u+actual.metadata[pos+1]) {
        if(actual.metadata[pos]==3)return actual.metadata[pos+1]==2 &&
            actual.metadata[pos+2]==1 && actual.metadata[pos+3]==media?AUDIO_OK:AUDIO_E_DATA;
    }
    return AUDIO_E_DATA;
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

static audio_result cache_fault(audio_as_peer_cache *c,audio_result r)
{ if(!c->fault)c->fault=r;c->state=AUDIO_AS_PEER_CACHE_FAULT;return c->fault; }
static int required_value(uint16_t uuid)
{
    return ap_kind(uuid) || group_kind(uuid) || uuid==0x101a || uuid==0x1020 || uuid==0x1077 || uuid==0x1078;
}
audio_result audio_as_peer_cache_begin(audio_as_peer_cache *c,uint32_t generation)
{
    if(!c || !generation)return AUDIO_E_ARGUMENT;
    if(c->state!=AUDIO_AS_PEER_CACHE_EMPTY)return AUDIO_E_BUSY;
    if(generation<=c->database.generation)return AUDIO_E_STALE;
    if(c->revision==UINT32_MAX)return AUDIO_E_RESOURCE;
    uint32_t revision=c->revision;memset(c,0,sizeof(*c));c->revision=revision;
    c->database.generation=generation;c->database.properties=c->properties;
    c->state=AUDIO_AS_PEER_CACHE_SERVICES;return AUDIO_OK;
}
audio_result audio_as_peer_cache_service(audio_as_peer_cache *c,uint16_t uuid,uint16_t first,uint16_t last)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(c->fault)return c->fault;
    if(c->state!=AUDIO_AS_PEER_CACHE_SERVICES)return AUDIO_E_STATE;
    if(uuid!=0x0605 && uuid!=0x0606)return AUDIO_OK;
    if(!first || last<=first)return cache_fault(c,AUDIO_E_DATA);
    uint16_t *lo=uuid==0x0605?&c->database.control_first:&c->database.capability_first;
    uint16_t *hi=uuid==0x0605?&c->database.control_last:&c->database.capability_last;
    if(*lo)return cache_fault(c,AUDIO_E_UNSUPPORTED); /* one instance per role in this owner */
    *lo=first;*hi=last;return AUDIO_OK;
}
audio_result audio_as_peer_cache_services_done(audio_as_peer_cache *c)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(c->fault)return c->fault;
    if(c->state!=AUDIO_AS_PEER_CACHE_SERVICES)return AUDIO_E_STATE;
    const audio_as_peer_database *d=&c->database;
    if(!d->control_first || !d->capability_first)return cache_fault(c,AUDIO_E_UNSUPPORTED);
    if(!(d->control_last<d->capability_first || d->capability_last<d->control_first))return cache_fault(c,AUDIO_E_DATA);
    c->state=AUDIO_AS_PEER_CACHE_ENUMERATE;return AUDIO_OK;
}
audio_result audio_as_peer_cache_property(audio_as_peer_cache *c,uint16_t service,uint16_t uuid,
    uint16_t handle,uint32_t operations)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(c->fault)return c->fault;
    if(c->state!=AUDIO_AS_PEER_CACHE_ENUMERATE)return AUDIO_E_STATE;
    if(service!=0x0605 && service!=0x0606)return cache_fault(c,AUDIO_E_DATA);
    unsigned bit=service==0x0605?1u:2u;
    if(c->enumerated&bit)return cache_fault(c,AUDIO_E_STATE);
    uint16_t first=service==0x0605?c->database.control_first:c->database.capability_first;
    uint16_t last=service==0x0605?c->database.control_last:c->database.capability_last;
    if(handle<=first || handle>last)return cache_fault(c,AUDIO_E_DATA);
    for(size_t i=0;i<c->database.count;++i)if(c->properties[i].handle==handle)return cache_fault(c,AUDIO_E_DATA);
    if(c->database.count==AUDIO_AS_PEER_PROPERTIES)return cache_fault(c,AUDIO_E_QUEUE_FULL);
    if(required_value(uuid) && !(operations&1u))return cache_fault(c,AUDIO_E_UNSUPPORTED);
    size_t index=c->database.count++;
    c->properties[index]=(audio_as_peer_property){service,uuid,handle,NULL,0};c->operations[index]=operations;
    return AUDIO_OK;
}
audio_result audio_as_peer_cache_enumerated(audio_as_peer_cache *c,uint16_t service)
{
    if(!c)return AUDIO_E_ARGUMENT;
    if(c->fault)return c->fault;
    if(c->state!=AUDIO_AS_PEER_CACHE_ENUMERATE || (service!=0x0605 && service!=0x0606))return AUDIO_E_STATE;
    unsigned bit=service==0x0605?1u:2u;
    if(c->enumerated&bit)return cache_fault(c,AUDIO_E_DATA);
    c->enumerated|=(uint8_t)bit;
    if(c->enumerated==3) {
        /* Stable query order; no large temporary array or second value pool. */
        for(size_t i=1;i<c->database.count;++i) {
            audio_as_peer_property p=c->properties[i];uint32_t operations=c->operations[i];size_t at=i;
            while(at && c->properties[at-1].handle>p.handle) {
                c->properties[at]=c->properties[at-1];c->operations[at]=c->operations[at-1];--at;
            }
            c->properties[at]=p;c->operations[at]=operations;
        }
        c->state=AUDIO_AS_PEER_CACHE_READ;
    }
    return AUDIO_OK;
}
audio_result audio_as_peer_cache_next_read(audio_as_peer_cache *c,uint16_t *handle)
{
    if(!c || !handle)return AUDIO_E_ARGUMENT;
    if(c->fault)return c->fault;
    if(c->state!=AUDIO_AS_PEER_CACHE_READ)return AUDIO_E_STATE;
    while(c->cursor<c->database.count && !required_value(c->properties[c->cursor].uuid))++c->cursor;
    *handle=c->cursor<c->database.count?c->properties[c->cursor].handle:0;return AUDIO_OK;
}
audio_result audio_as_peer_cache_store(audio_as_peer_cache *c,uint16_t handle,const uint8_t *p,size_t n)
{
    if(!c || !p)return AUDIO_E_ARGUMENT;
    uint16_t expected=0;audio_result r=audio_as_peer_cache_next_read(c,&expected);if(r!=AUDIO_OK)return r;
    if(!handle || handle!=expected)return cache_fault(c,AUDIO_E_STALE);
    if(!n)return cache_fault(c,AUDIO_E_DATA);
    if(n>AUDIO_AS_PEER_VALUE_MAX || n>(size_t)AUDIO_AS_PEER_ARENA-c->used)return cache_fault(c,AUDIO_E_QUEUE_FULL);
    audio_as_peer_property *v=&c->properties[c->cursor];
    memcpy(c->bytes+c->used,p,n);v->value=c->bytes+c->used;v->length=n;
    c->used=(uint16_t)(c->used+n);++c->cursor;++c->read_count;return AUDIO_OK;
}
audio_result audio_as_peer_cache_select(audio_as_peer_cache *c,uint32_t generation,
    const audio_pcm_format *format,uint32_t stream,uint8_t directions)
{
    if(!c || !generation || !format)return AUDIO_E_ARGUMENT;
    if(c->database.generation!=generation)return AUDIO_E_STALE;
    if(c->fault)return c->fault;
    uint16_t pending=0;audio_result r=audio_as_peer_cache_next_read(c,&pending);if(r!=AUDIO_OK)return r;
    if(pending)return AUDIO_E_BUSY;
    if(!c->database.count)return cache_fault(c,AUDIO_E_UNSUPPORTED);
    r=audio_as_peer_select_pcm(&c->database,generation,format,stream,directions,&c->selection);
    if(r==AUDIO_E_UNSUPPORTED || r==AUDIO_E_BUSY)return r;
    if(r!=AUDIO_OK)return cache_fault(c,r);
    if(c->revision==UINT32_MAX)return cache_fault(c,AUDIO_E_RESOURCE);
    ++c->revision;c->state=AUDIO_AS_PEER_CACHE_READY;return AUDIO_OK;
}
audio_result audio_as_peer_cache_snapshot(const audio_as_peer_cache *c,uint32_t generation,
    uint32_t revision,audio_as_peer_selection *out)
{
    if(!c || !out || !generation || !revision)return AUDIO_E_ARGUMENT;
    if(c->database.generation!=generation || c->revision!=revision)return AUDIO_E_STALE;
    if(c->state!=AUDIO_AS_PEER_CACHE_READY)return c->fault?c->fault:AUDIO_E_STATE;
    *out=c->selection;return AUDIO_OK;
}
audio_result audio_as_peer_cache_retire(audio_as_peer_cache *c,uint32_t generation)
{
    if(!c || !generation)return AUDIO_E_ARGUMENT;
    if(c->database.generation!=generation)return AUDIO_E_STALE;
    uint32_t revision=c->revision;memset(c,0,sizeof(*c));
    c->database.generation=generation;c->revision=revision;return AUDIO_OK;
}
