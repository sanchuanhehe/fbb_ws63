#include "audio_service_owner.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const uint8_t codec[]={1,0,0,0,0,0,30,1,1,2,2,1,1,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0x40,1,7,1,0};
static const uint8_t qos[]={2,0,2,1,1,0,0x10,0x27,0,0x40,1,0,20,0,60,0};
static const uint8_t metadata[]={3,1,4,1,0,0,0,2,1,1,3,2,1,7};
static size_t config(uint8_t *p,uint8_t media,int full)
{
    size_t n=0;
    if(full) { memcpy(p,codec,sizeof(codec));n+=sizeof(codec);memcpy(p+n,qos,sizeof(qos));n+=sizeof(qos); }
    memcpy(p+n,metadata,sizeof(metadata));n+=sizeof(metadata);p[n-1]=media;return n;
}
static uint16_t request(uint8_t *p,uint8_t media,int full)
{
    p[0]=AUDIO_AS_CONFIGURE;p[1]=1;p[2]=1;
    size_t n=config(p+5,media,full);p[3]=(uint8_t)n;p[4]=0;return (uint16_t)(n+5);
}
static void response(audio_as_owner *s,const uint8_t *p,uint16_t n,const uint8_t *expected,uint16_t length)
{
    uint8_t out[128];uint16_t used=sizeof(out);
    assert(audio_as_owner_method(s,s->generation,s->method,0,p,n,out,&used)==0);
    assert(used==length && !memcmp(out,expected,length));
}
static void require_ap_pair(void *user,uint8_t ap,const audio_as_configuration *candidate,
    const audio_as_configuration *other,audio_as_outcome *outcome)
{
    assert(!user && ap==2 && other->present==AUDIO_AS_CONFIGURED);
    if(candidate->qos.group_id!=other->qos.group_id)
        *outcome=(audio_as_outcome){.code=7,.information={3},.length=1};
}
int main(void)
{
    audio_as_owner s={0};uint8_t p[160],out[160];uint16_t cap;size_t length;
    assert(audio_as_owner_open(&s,1,17,320,7,9)==AUDIO_OK);
    assert(audio_as_owner_open(&s,2,17,320,7,9)==AUDIO_E_BUSY);
    uint16_t n=request(p,0,1);
    const uint8_t bad[]={1,1,1,0x89,1,3};
    response(&s,p,n,bad,sizeof(bad));assert(!s.ap[0].present);
    n=request(p,9,1);response(&s,p,n,bad,sizeof(bad));assert(!s.ap[0].present);
    n=request(p,7,1);
    audio_as_owner saved=s;
    for(uint16_t capacity=0;capacity<4;capacity++) {
        cap=capacity;assert(audio_as_owner_method(&s,1,17,0,p,n,out,&cap)==5);
        assert(!memcmp(&saved,&s,sizeof(s)) && cap==capacity);
    }
    for(uint16_t cut=0;cut<n;cut++) {
        cap=sizeof(out);assert(audio_as_owner_method(&s,1,17,0,p,cut,out,&cap)==3);
        assert(!memcmp(&saved,&s,sizeof(s)));
    }
    cap=sizeof(out);assert(audio_as_owner_method(&s,2,17,0,p,n,out,&cap)==12);
    assert(audio_as_owner_method(&s,1,18,0,p,n,out,&cap)==4);
    assert(audio_as_owner_method(&s,1,17,1,p,n,out,&cap)==12);
    assert(!memcmp(&saved,&s,sizeof(s)));
    const uint8_t ok[]={1,1,1,0};response(&s,p,n,ok,sizeof(ok));assert(s.ap[0].present==7);
    assert(audio_as_owner_read(&s,1,1,out,sizeof(out),&length)==AUDIO_OK && length==74 && out[73]==7);
    const uint8_t release[]={5,2,1,1,2,1}, released[]={5,2,1,0,2,12};
    saved=s;
    const uint8_t legacy_release[]={5,2,1,2},reserved_release[]={5,2,1,1,2,2};
    cap=sizeof(out);assert(audio_as_owner_method(&s,1,17,0,legacy_release,sizeof(legacy_release),out,&cap)==3);
    assert(!memcmp(&s,&saved,sizeof(s)));
    assert(audio_as_owner_method(&s,1,17,0,reserved_release,sizeof(reserved_release),out,&cap)==3);
    assert(!memcmp(&s,&saved,sizeof(s)));
    cap=5;assert(audio_as_owner_method(&s,1,17,0,release,sizeof(release),out,&cap)==5);
    assert(!memcmp(&s,&saved,sizeof(s)));
    response(&s,release,sizeof(release),released,sizeof(released));assert(!s.ap[0].present && !s.ap[1].present);
    /* Two APs, independently authenticated local/peer IDs, bounded response.
     * Failing to reserve the whole response must not commit even AP1. */
    n=request(p,7,1);p[1]=2;p[n++]=2;p[n++]=67;p[n++]=0;
    n=(uint16_t)(n+config(p+n,9,1));saved=s;cap=5;
    assert(audio_as_owner_method(&s,1,17,0,p,n,out,&cap)==5 && !memcmp(&saved,&s,sizeof(s)));
    const uint8_t both[]={1,2,1,0,2,0};response(&s,p,n,both,sizeof(both));
    assert(s.ap[0].present==7 && s.ap[1].present==7 && s.ap[1].metadata[13]==9);
    assert(audio_as_owner_read(&s,1,2,out,sizeof(out),&length)==AUDIO_OK && length==74 && out[73]==9);
    const uint8_t unsupported[]={2,2,1,2}, reject[]={2,2,1,12,2,12};
    saved=s;response(&s,unsupported,sizeof(unsupported),reject,sizeof(reject));assert(!memcmp(&saved,&s,sizeof(s)));
    const uint8_t both_release[]={5,2,1,0,2,0},server_decides[]={5,2,1,0,2,0};
    response(&s,server_decides,sizeof(server_decides),both_release,sizeof(both_release));
    assert(!s.ap[0].present && !s.ap[1].present); /* explicit indication0 policy */
    /* Staged metadata mismatch preserves preceding valid state; a full
     * rejected proposal discards it. Neither request supplies its authority. */
    n=request(p,7,0);cap=sizeof(out);
    assert(audio_as_owner_method(&s,1,17,0,p,n,out,&cap)==0 && out[3]==0x81 && cap==42 && s.ap[0].present==4);
    saved=s;n=request(p,9,0);response(&s,p,n,bad,sizeof(bad));assert(!memcmp(&saved,&s,sizeof(s)));
    n=request(p,9,1);response(&s,p,n,bad,sizeof(bad));assert(!s.ap[0].present);
    /* Mixed unknown/known AP outcomes preserve request order. */
    const uint8_t mixed[]={2,2,99,1}, mixed_reply[]={2,2,99,4,1,12};response(&s,mixed,sizeof(mixed),mixed_reply,sizeof(mixed_reply));
    const uint8_t duplicate[]={5,2,1,1,1,0};cap=sizeof(out);
    assert(audio_as_owner_method(&s,1,17,0,duplicate,sizeof(duplicate),out,&cap)==3);
    audio_as_owner_close(&s);assert(s.generation==1 && !s.active && !s.ap[0].present);
    assert(audio_as_owner_read(&s,1,1,out,sizeof(out),&length)==AUDIO_E_STATE);
    assert(audio_as_owner_open(&s,1,17,320,7,9)==AUDIO_E_STALE);
    assert(audio_as_owner_open(&s,2,17,320,7,9)==AUDIO_OK);
    assert(audio_as_owner_read(&s,1,1,out,sizeof(out),&length)==AUDIO_E_STALE);
    assert(audio_as_owner_close(&s)==AUDIO_OK);
    assert(audio_as_owner_open_local(&s,3,17,320,7)==AUDIO_OK);
    n=request(p,7,1);
    p[2]=2;
    const uint8_t no_peer_source[]={1,1,2,12};
    response(&s,p,n,no_peer_source,sizeof(no_peer_source));
    assert(!s.ap[0].present && !s.ap[1].present);
    p[2]=1;
    response(&s,p,n,ok,sizeof(ok));
    assert(s.ap[0].present==7 && !s.ap[1].present && !s.peer_media);
    const uint8_t open_local[]={2,1,1}, no_channel[]={2,1,1,12};
    response(&s,open_local,sizeof(open_local),no_channel,sizeof(no_channel));
    assert(!s.queued && !s.associated);
    assert(audio_as_owner_bind_peer_source(&s,2,29,require_ap_pair)==AUDIO_E_STALE);
    assert(audio_as_owner_bind_peer_source(&s,3,0,require_ap_pair)==AUDIO_E_ARGUMENT);
    assert(audio_as_owner_bind_peer_source(&s,3,29,require_ap_pair)==AUDIO_OK);
    assert(audio_as_owner_bind_peer_source(&s,3,7,require_ap_pair)==AUDIO_E_STATE);
    n=request(p,7,1);p[2]=2;
    const uint8_t wrong_source[]={1,1,2,0x89,1,3};
    response(&s,p,n,wrong_source,sizeof(wrong_source));
    n=request(p,29,1);p[2]=2;
    p[5+sizeof(codec)+4]=2;
    const uint8_t wrong_group[]={1,1,2,0x87,3};
    response(&s,p,n,wrong_group,sizeof(wrong_group));
    assert(!s.ap[1].present);
    p[5+sizeof(codec)+4]=1;
    const uint8_t second_ap[]={1,1,2,0};
    response(&s,p,n,second_ap,sizeof(second_ap));
    assert(s.ap[1].present==7 && s.ap[1].metadata[13]==29);
    response(&s,unsupported,sizeof(unsupported),reject,sizeof(reject));
    response(&s,release,sizeof(release),both_release,sizeof(both_release));
    assert(audio_as_owner_close(&s)==AUDIO_OK && !s.ap[0].present);
    puts("Host configuration owner: identity, response reservation, rollback and generation; no ISO acceptance");
    return 0;
}
