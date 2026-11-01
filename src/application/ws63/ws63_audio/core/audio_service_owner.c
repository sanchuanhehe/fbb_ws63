#include "audio_service_owner.h"
#include <string.h>

audio_result audio_as_owner_open(audio_as_owner *s,uint32_t gen,uint16_t method,uint16_t max,
    uint8_t local,uint8_t peer)
{
    if(!s || !gen || !method || !local || !peer)return AUDIO_E_ARGUMENT;
    if(max!=320 && max!=640)return AUDIO_E_UNSUPPORTED;
    if(s->active)return AUDIO_E_BUSY;
    if(gen<=s->generation)return AUDIO_E_STALE;
    memset(s,0,sizeof(*s));s->generation=gen;s->method=method;s->maximum=max;
    s->local_media=local;s->peer_media=peer;s->active=1;return AUDIO_OK;
}
void audio_as_owner_close(audio_as_owner *s)
{
    if(!s)return;
    uint32_t generation=s->generation;memset(s,0,sizeof(*s));s->generation=generation;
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
uint8_t audio_as_owner_method(audio_as_owner *s,uint32_t gen,uint16_t handle,int command,
    const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{
    if(!s || !reply || !length || !s->active || gen!=s->generation)return 12;
    if(handle!=s->method)return 4;
    if(command)return 12; /* response-owning method calls only */
    audio_as_request req;
    if(audio_as_decode_request(p,n,&req)!=AUDIO_OK)return 3;
    audio_as_configuration proposed[2]={s->ap[0],s->ap[1]};
    audio_as_iterator it;audio_as_entry entry;audio_as_iterate(&req,&it);
    size_t offset=2;
    if(*length<2)return 5;
    while(it.left) {
        const uint8_t *start=it.next;size_t before=it.remaining;
        if(audio_as_next(&it,&entry)!=AUDIO_OK)return 3;
        audio_as_outcome outcome={0};unsigned index=entry.id==1?0u:1u;
        if(entry.id!=1 && entry.id!=2)outcome.code=4;
        else if(req.opcode==AUDIO_AS_CONFIGURE) {
            audio_as_configuration next;
            audio_result r=audio_as_plan_configure(&s->ap[index],s->maximum,
                entry.configuration,entry.length,&next,&outcome);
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
            /* Table16 indication1 requires clearing; for indication0 our
             * explicit pre-channel server policy is also to clear. No channel
             * can be opened here yet, hence no outstanding borrowed resources.
             * A future active owner must finish disassociation before clearing. */
            memset(&proposed[index],0,sizeof(proposed[index]));
        } else outcome.code=12;
        audio_as_request one={req.opcode,1,start,before-it.remaining};
        audio_as_result result={outcome.code,outcome.information,outcome.length};
        uint8_t bytes[42];size_t used=0;
        if(audio_as_encode_response(&one,&result,1,bytes,sizeof(bytes),&used)!=AUDIO_OK)return 5;
        if(used-2u>*length-offset)return 5;
        memcpy(reply+offset,bytes+2,used-2u);offset+=used-2u;
    }
    reply[0]=req.opcode;reply[1]=req.count;*length=(uint16_t)offset;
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
