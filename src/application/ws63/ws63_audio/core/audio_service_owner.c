#include "audio_service_owner.h"
#include <string.h>

static audio_result owner_open(audio_as_owner *s,uint32_t gen,uint16_t method,uint16_t max,
    uint8_t local,uint8_t peer)
{
    if(!s || !gen || !method || !local)return AUDIO_E_ARGUMENT;
    if(!audio_as_pcm_maximum_supported(max))return AUDIO_E_UNSUPPORTED;
    if(s->active)return AUDIO_E_BUSY;
    if(gen<=s->generation)return AUDIO_E_STALE;
    memset(s,0,sizeof(*s));s->generation=gen;s->method=method;s->maximum=max;
    s->local_media=local;s->peer_media=peer;s->active=1;return AUDIO_OK;
}
audio_result audio_as_owner_open(audio_as_owner *s,uint32_t gen,uint16_t method,uint16_t max,
    uint8_t local,uint8_t peer)
{ return peer ? owner_open(s,gen,method,max,local,peer) : AUDIO_E_ARGUMENT; }
audio_result audio_as_owner_open_local(audio_as_owner *s,uint32_t gen,uint16_t method,uint16_t max,
    uint8_t local)
{ return owner_open(s,gen,method,max,local,0); }
audio_result audio_as_owner_bind_peer_source(audio_as_owner *s,uint32_t gen,uint8_t peer,
    audio_as_configuration_admit configure)
{
    if(!s || !peer || !configure || !gen)return AUDIO_E_ARGUMENT;
    if(!s->active || gen!=s->generation)return AUDIO_E_STALE;
    if(s->dispatching || s->queued || s->inflight || s->associated || s->streaming)return AUDIO_E_BUSY;
    if(s->admit || s->peer_media || s->channel_fault || s->ap[1].present ||
       s->ap[0].present!=AUDIO_AS_CONFIGURED)return AUDIO_E_STATE;
    s->peer_media=peer;
    s->configure=configure;
    return AUDIO_OK;
}
audio_result audio_as_owner_close(audio_as_owner *s)
{
    if(!s)return AUDIO_E_ARGUMENT;
    if(s->dispatching || s->queued || s->inflight || s->associated || s->streaming)return AUDIO_E_BUSY;
    uint32_t generation=s->generation;memset(s,0,sizeof(*s));s->generation=generation;
    return AUDIO_OK;
}
audio_result audio_as_owner_channel_backend(audio_as_owner *s,uint32_t gen,audio_as_channel_admit admit,void *user)
{
    if(!s || !s->active || s->dispatching)return AUDIO_E_STATE;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(s->queued || s->inflight || s->associated)return AUDIO_E_BUSY;
    s->admit=admit;s->configure=NULL;s->channel_user=user;s->clock_us=NULL;s->media_enabled=0;return AUDIO_OK;
}
audio_result audio_as_owner_channel_take(audio_as_owner *s,uint32_t gen,audio_as_channel_request *out)
{
    if(!s || !out)return AUDIO_E_ARGUMENT;
    if(!s->active || s->dispatching)return AUDIO_E_STATE;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(!s->queued || s->inflight)return AUDIO_E_BUSY;
    *out=s->request;s->queued=0;s->inflight=1;return AUDIO_OK;
}
audio_result audio_as_owner_media_backend(audio_as_owner *s,uint32_t gen,int enabled)
{
    if(!s || !s->active || s->dispatching || !s->admit)return AUDIO_E_STATE;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(enabled!=0 && enabled!=1)return AUDIO_E_ARGUMENT;
    if(s->queued || s->inflight || s->streaming)return AUDIO_E_BUSY;
    s->media_enabled=(uint8_t)enabled;return AUDIO_OK;
}
audio_result audio_as_owner_source_started(audio_as_owner *s,uint32_t gen)
{
    if(!s || !s->active || s->dispatching || !s->media_enabled || s->channel_fault)return AUDIO_E_STATE;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(s->queued || s->inflight)return AUDIO_E_BUSY;
    if(!(s->associated&1u) || (s->streaming&1u))return AUDIO_E_STATE;
    s->streaming|=1u;return AUDIO_OK;
}
static audio_result operation(const audio_as_owner *s,uint32_t gen,uint32_t epoch)
{
    if(!s || !s->active || s->dispatching)return AUDIO_E_STATE;
    if(gen!=s->generation || epoch!=s->operation_epoch)return AUDIO_E_STALE;
    return s->inflight?AUDIO_OK:AUDIO_E_STATE;
}
audio_result audio_as_owner_channel_fault(audio_as_owner *s,uint32_t gen,uint32_t epoch,audio_result error)
{
    audio_result r=operation(s,gen,epoch);if(r!=AUDIO_OK)return r;
    if(error>=AUDIO_OK)return AUDIO_E_ARGUMENT;
    if(s->channel_fault==AUDIO_OK)s->channel_fault=error;
    return AUDIO_OK;
}
audio_result audio_as_owner_channel_finish(audio_as_owner *s,uint32_t gen,uint32_t epoch,audio_result result)
{
    audio_result r=operation(s,gen,epoch);if(r!=AUDIO_OK)return r;
    if(result>AUDIO_OK)return AUDIO_E_ARGUMENT;
    if(s->channel_fault!=AUDIO_OK)result=s->channel_fault;
    if(s->request.opcode==AUDIO_AS_OPEN) {
        if(result==AUDIO_OK)s->associated|=s->request.mask;
    } else if(s->request.opcode==AUDIO_AS_START) {
        if(result==AUDIO_OK)s->streaming|=s->request.mask;
    } else if(s->request.opcode==AUDIO_AS_STOP) {
        if(result==AUDIO_OK)s->streaming&=(uint8_t)~s->request.mask;
    } else {
        /* finish RELEASE certifies retirement even on a latched timeout.
         * A failed release retains configuration for explicit later recovery. */
        s->associated&=(uint8_t)~s->request.mask;
        s->streaming&=(uint8_t)~s->request.mask;
        if(result==AUDIO_OK)for(unsigned i=0;i<2;i++)
            if(s->request.clear_mask&(1u<<i))memset(&s->ap[i],0,sizeof(s->ap[i]));
    }
    s->completed_epoch=epoch;s->completed_result=result;
    s->inflight=0;memset(&s->request,0,sizeof(s->request));return result;
}
static int media_matches(const audio_as_configuration *c,uint8_t media)
{
    if(!c->present)return 1;
    /* Planner owns and validates the metadata boundaries; owner validates
     * identity against independently supplied local/peer source instances. */
    for(size_t pos=1;pos<c->metadata_length;pos+=2u+c->metadata[pos+1])
        if(c->metadata[pos]==3)return c->metadata[pos+1]==2 &&
            c->metadata[pos+2]==1 && c->metadata[pos+3]==media;
    return 0;
}
audio_result audio_as_owner_channel_lost(audio_as_owner *s,uint32_t gen,uint8_t mask,audio_result error)
{
    if(!s || !s->active || s->dispatching)return AUDIO_E_STATE;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(!mask || (mask&~3u) || error>AUDIO_OK)return AUDIO_E_ARGUMENT;
    if(s->queued || s->inflight)return AUDIO_E_BUSY;
    if((s->associated&mask)!=mask)return AUDIO_E_STATE;
    s->associated&=(uint8_t)~mask;
    s->streaming&=(uint8_t)~mask;
    if(s->channel_fault==AUDIO_OK)s->channel_fault=error;
    return AUDIO_OK;
}
typedef struct {
    audio_as_owner *owner;
    const audio_as_configuration *other;
    unsigned index;
} configuration_admission;
static void configuration_check(void *user,const audio_as_configuration *candidate,audio_as_outcome *out)
{
    configuration_admission *c=user;audio_as_owner *s=c->owner;
    if(!media_matches(candidate,c->index?s->peer_media:s->local_media)) {
        *out=(audio_as_outcome){.code=9,.information={1,3},.length=2};return;
    }
    if(s->configure)s->configure(s->channel_user,(uint8_t)(c->index+1u),candidate,c->other,out);
}
uint8_t audio_as_owner_method(audio_as_owner *s,uint32_t gen,uint16_t handle,int command,
    const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{
    if(!s || !reply || !length || !s->active || s->dispatching || gen!=s->generation)return 12;
    if(handle!=s->method)return 4;
    if(command)return 12; /* response-owning method calls only */
    audio_as_request req;
    if(audio_as_decode_request(p,n,&req)!=AUDIO_OK)return 3;
    audio_as_configuration proposed[2]={s->ap[0],s->ap[1]};
    audio_as_channel_request request={.generation=gen,.opcode=req.opcode};
    size_t code_offset[2]={0};
    audio_as_iterator it;audio_as_entry entry;audio_as_iterate(&req,&it);
    size_t offset=2;
    if(*length<2)return 5;
    while(it.left) {
        const uint8_t *start=it.next;size_t before=it.remaining;
        if(audio_as_next(&it,&entry)!=AUDIO_OK)return 3;
        audio_as_outcome outcome={0};unsigned index=entry.id==1?0u:1u;
        if(entry.id!=1 && entry.id!=2)outcome.code=4;
        else if(!s->peer_media && (index || (req.opcode!=AUDIO_AS_CONFIGURE && req.opcode!=AUDIO_AS_RELEASE)))
            outcome.code=12;
        else if((s->associated&(1u<<index)) && req.opcode!=AUDIO_AS_RELEASE &&
                req.opcode!=AUDIO_AS_START && req.opcode!=AUDIO_AS_STOP)outcome.code=12;
        else if((s->queued || s->inflight) && (s->request.mask&(1u<<index)))outcome.code=12;
        else if(req.opcode==AUDIO_AS_OPEN) {
            if(s->ap[index].present!=AUDIO_AS_CONFIGURED || !s->admit || s->queued || s->inflight ||
               s->channel_fault!=AUDIO_OK || s->operation_epoch==UINT32_MAX)outcome.code=12;
            else request.mask|=(uint8_t)(1u<<index);
        } else if(req.opcode==AUDIO_AS_START || req.opcode==AUDIO_AS_STOP) {
            unsigned bit=1u<<index;
            if(!s->media_enabled || !s->admit || s->queued || s->inflight || s->channel_fault ||
               s->operation_epoch==UINT32_MAX || !(s->associated&bit) ||
               (req.opcode==AUDIO_AS_START?(index!=1 || (s->streaming&bit)):!(s->streaming&bit)))outcome.code=12;
            else request.mask|=(uint8_t)bit;
        } else if(req.opcode==AUDIO_AS_CONFIGURE) {
            audio_as_configuration next;
            configuration_admission check={s,&proposed[1u-index],index};
            s->dispatching=1;
            audio_result r=audio_as_plan_configure_checked(&s->ap[index],s->maximum,
                entry.configuration,entry.length,&next,&outcome,configuration_check,&check);
            s->dispatching=0;
            if(r!=AUDIO_OK)outcome.code=3;
            else {
                if(outcome.code<=1 && !media_matches(&next,index?s->peer_media:s->local_media)) {
                    outcome=(audio_as_outcome){.code=9,.information={1,3},.length=2};
                    /* A full rejected proposal clears partial state; a failed
                     * staged identity update retains the preceding settings. */
                    if(next.present==7)memset(&next,0,sizeof(next));else next=s->ap[index];
                }
                proposed[index]=next;
            }
        } else if(req.opcode==AUDIO_AS_RELEASE && s->ap[index].present) {
            if(s->associated&(1u<<index)) {
                if(!s->admit || s->queued || s->inflight || s->operation_epoch==UINT32_MAX)outcome.code=12;
                else { request.mask|=(uint8_t)(1u<<index);request.clear_mask|=(uint8_t)(1u<<index); }
            } else {
            /* Table16 indication1 requires clearing; for indication0 our
             * explicit pre-channel server policy is also to clear. No channel
             * can be opened here yet, hence no outstanding borrowed resources.
             * A future active owner must finish disassociation before clearing. */
            memset(&proposed[index],0,sizeof(proposed[index]));
            }
        } else outcome.code=12;
        audio_as_request one={req.opcode,1,start,before-it.remaining};
        audio_as_result result={outcome.code,outcome.information,outcome.length};
        uint8_t bytes[42];size_t used=0;
        if(audio_as_encode_response(&one,&result,1,bytes,sizeof(bytes),&used)!=AUDIO_OK)return 5;
        if(used-2u>*length-offset)return 5;
        if(entry.id==1 || entry.id==2)code_offset[index]=offset+1u;
        memcpy(reply+offset,bytes+2,used-2u);offset+=used-2u;
    }
    reply[0]=req.opcode;reply[1]=req.count;*length=(uint16_t)offset;
    if(request.mask) {
        request.epoch=s->operation_epoch+1u;
        s->dispatching=1;
        if(s->clock_us)request.queued_us=s->clock_us(s->channel_user);
        request.ap[0]=s->ap[0];request.ap[1]=s->ap[1];
        audio_result admitted=s->admit(s->channel_user,&request);s->dispatching=0;
        if(admitted!=AUDIO_OK) {
            for(unsigned i=0;i<2;i++)if(request.mask&(1u<<i))reply[code_offset[i]]=12;
        } else {
            s->request=request;s->queued=1;s->operation_epoch=request.epoch;
        }
    }
    s->ap[0]=proposed[0];s->ap[1]=proposed[1];return 0;
}
audio_result audio_as_owner_read(const audio_as_owner *s,uint32_t gen,uint8_t ap,
    uint8_t *out,size_t capacity,size_t *length)
{
    if(!s || !s->active)return AUDIO_E_STATE;
    if(gen!=s->generation)return AUDIO_E_STALE;
    if(ap!=1 && ap!=2)return AUDIO_E_ARGUMENT;
    return audio_as_encode_configured_ap(ap,ap,&s->ap[ap-1u],out,capacity,length);
}
