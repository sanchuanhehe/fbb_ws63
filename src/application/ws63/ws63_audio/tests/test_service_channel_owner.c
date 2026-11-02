#include "audio_service_owner.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static audio_as_owner owner;
static audio_result admission;
static unsigned admits;
static audio_as_channel_request admitted;
static audio_result admit(void *user,const audio_as_channel_request *r)
{
    assert(user==&owner && owner.dispatching && !owner.queued && !owner.inflight);
    admitted=*r;++admits;
    audio_as_channel_request out;
    assert(audio_as_owner_close(&owner)==AUDIO_E_BUSY);
    assert(audio_as_owner_channel_take(&owner,owner.generation,&out)==AUDIO_E_STATE);
    assert(audio_as_owner_channel_backend(&owner,owner.generation,NULL,NULL)==AUDIO_E_STATE);
    return admission;
}
static unsigned configure_calls;
static void guarded_configuration(void *user,uint8_t ap,const audio_as_configuration *candidate,
    const audio_as_configuration *other,audio_as_outcome *out)
{
    assert(user==&owner && ap>=1 && ap<=2 && owner.dispatching && candidate->present==7);
    assert(other && (other->present==0 || other->present==7)); /* borrowed, never retained */
    assert(!out->code);++configure_calls;
    assert(audio_as_owner_close(&owner)==AUDIO_E_BUSY);
    assert(audio_as_owner_channel_backend(&owner,owner.generation,NULL,NULL)==AUDIO_E_STATE);
    uint8_t request[]={2,1,1},reply[8];uint16_t n=sizeof(reply);
    assert(audio_as_owner_method(&owner,owner.generation,17,0,request,sizeof(request),reply,&n)==12);
}
static void configure(void)
{
    static const uint8_t proposal[]={1,0,0,0,0,0,30,1,1,2,2,1,1,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0x40,1,7,1,0,
        2,0,2,1,1,0,0x10,0x27,0,0x40,1,0,20,0,60,0,3,1,4,1,0,0,0,2,1,1,3,2,1,7};
    for(unsigned i=0;i<2;i++) {
        uint8_t p[72]={1,1,(uint8_t)(i+1),67,0},reply[8];uint16_t n=sizeof(reply);
        memcpy(p+5,proposal,sizeof(proposal));p[71]=(uint8_t)(i?9:7);
        assert(audio_as_owner_method(&owner,owner.generation,17,0,p,sizeof(p),reply,&n)==0);
        assert(n==4 && !reply[3] && owner.ap[i].present==7);
    }
}
static void init(uint32_t generation)
{
    assert(audio_as_owner_open(&owner,generation,17,320,7,9)==AUDIO_OK);
    configure();admission=AUDIO_OK;
    assert(audio_as_owner_channel_backend(&owner,generation,admit,&owner)==AUDIO_OK);
}
static void call(const uint8_t *p,uint16_t n,uint8_t a,uint8_t b)
{
    uint8_t reply[16];uint16_t length=sizeof(reply);
    assert(audio_as_owner_method(&owner,owner.generation,17,0,p,n,reply,&length)==0);
    assert(length==6 && reply[0]==p[0] && reply[1]==2 && reply[2]==1 && reply[3]==a && reply[4]==2 && reply[5]==b);
}
int main(void)
{
    const uint8_t open[]={2,2,1,2},release[]={5,2,1,1,2,1},start[]={3,2,1,2};
    init(1);
    unsigned count=admits;audio_as_owner before=owner;uint8_t reply[8];
    for(uint16_t cap=0;cap<6;cap++) {
        uint16_t n=cap;assert(audio_as_owner_method(&owner,1,17,0,open,sizeof(open),reply,&n)==5);
        assert(admits==count && !memcmp(&before,&owner,sizeof(owner)));
    }
    admission=AUDIO_E_RESOURCE;call(open,sizeof(open),12,12);
    assert(!owner.queued && !owner.associated && !owner.operation_epoch);
    admission=AUDIO_OK;call(open,sizeof(open),0,0);
    assert(owner.queued && !owner.inflight && !owner.associated && owner.operation_epoch==1 && admits==count+2);
    assert(admitted.mask==3 && admitted.opcode==2 && admitted.ap[0].format.interval_us==10000 && admitted.ap[1].format.sdu_bytes==320);
    before=owner;call(open,sizeof(open),12,12);assert(!memcmp(&before,&owner,sizeof(owner)));
    call(start,sizeof(start),12,12);call(release,sizeof(release),12,12);
    assert(audio_as_owner_close(&owner)==AUDIO_E_BUSY);
    assert(audio_as_owner_channel_backend(&owner,1,NULL,NULL)==AUDIO_E_BUSY);
    audio_as_channel_request work={0};
    assert(audio_as_owner_channel_take(&owner,2,&work)==AUDIO_E_STALE && !work.generation);
    assert(audio_as_owner_channel_finish(&owner,1,1,AUDIO_OK)==AUDIO_E_STATE); /* not taken */
    assert(audio_as_owner_channel_take(&owner,1,&work)==AUDIO_OK && work.epoch==1 && work.mask==3);
    work.ap[0].format.interval_us=20000;assert(owner.request.ap[0].format.interval_us==10000); /* owned copy */
    assert(audio_as_owner_channel_take(&owner,1,&work)==AUDIO_E_BUSY);
    assert(audio_as_owner_channel_finish(&owner,2,1,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_as_owner_channel_finish(&owner,1,99,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_as_owner_channel_finish(&owner,1,1,AUDIO_OK)==AUDIO_OK && owner.associated==3);
    call(start,sizeof(start),12,12); /* READY is not STREAMING */
    assert(audio_as_owner_close(&owner)==AUDIO_E_BUSY);
    call(release,sizeof(release),0,0);
    assert(owner.queued && owner.associated==3 && owner.ap[0].present==7 && owner.operation_epoch==2);
    assert(audio_as_owner_channel_take(&owner,1,&work)==AUDIO_OK && work.opcode==5 && work.clear_mask==3);
    assert(audio_as_owner_channel_finish(&owner,1,1,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_as_owner_channel_fault(&owner,1,2,AUDIO_E_TIMEOUT)==AUDIO_OK);
    assert(audio_as_owner_channel_fault(&owner,1,2,AUDIO_E_DATA)==AUDIO_OK && owner.channel_fault==AUDIO_E_TIMEOUT);
    assert(audio_as_owner_close(&owner)==AUDIO_E_BUSY && owner.ap[1].present==7);
    assert(audio_as_owner_channel_finish(&owner,1,2,AUDIO_OK)==AUDIO_E_TIMEOUT); /* late retirement, never PASS */
    assert(!owner.associated && owner.ap[0].present==7 && !owner.inflight);
    call(open,sizeof(open),12,12);
    assert(audio_as_owner_close(&owner)==AUDIO_OK);
    init(2);call(open,sizeof(open),0,0);
    assert(audio_as_owner_channel_take(&owner,2,&work)==AUDIO_OK);
    assert(audio_as_owner_channel_finish(&owner,1,1,AUDIO_OK)==AUDIO_E_STALE);
    assert(audio_as_owner_channel_finish(&owner,2,1,AUDIO_OK)==AUDIO_OK);
    call(release,sizeof(release),0,0);
    assert(audio_as_owner_channel_take(&owner,2,&work)==AUDIO_OK);
    assert(audio_as_owner_channel_finish(&owner,2,2,AUDIO_OK)==AUDIO_OK && !owner.associated && !owner.ap[0].present && !owner.ap[1].present);
    assert(audio_as_owner_close(&owner)==AUDIO_OK);
    init(3);owner.ap[1].present=0;call(open,sizeof(open),0,12);
    assert(audio_as_owner_channel_take(&owner,3,&work)==AUDIO_OK && work.mask==1);
    assert(audio_as_owner_channel_finish(&owner,3,1,AUDIO_E_RESOURCE)==AUDIO_E_RESOURCE && !owner.associated);
    owner.operation_epoch=UINT32_MAX;call(open,sizeof(open),12,12);
    assert(audio_as_owner_close(&owner)==AUDIO_OK);
    assert(audio_as_owner_open(&owner,4,17,320,7,9)==AUDIO_OK);
    assert(audio_as_owner_channel_backend(&owner,4,admit,&owner)==AUDIO_OK);
    owner.configure=guarded_configuration;configure();assert(configure_calls==2 && !owner.dispatching);
    assert(audio_as_owner_channel_backend(&owner,4,NULL,NULL)==AUDIO_OK && !owner.configure);
    assert(audio_as_owner_close(&owner)==AUDIO_OK);
    puts("Host-only asynchronous service work ownership; no real backend installed by this test");return 0;
}
