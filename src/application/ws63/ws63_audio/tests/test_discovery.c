#include "audio_discovery.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static const audio_device_stream_types local={1,1,1};
static const uint8_t peer[6]={2,3,4,5,6,7};
static uint8_t adv[40],rsp[40];static size_t al,rl;
static void begin(audio_discovery *d,audio_discovery_mode mode)
{
    memset(d,0,sizeof(*d));
    assert(audio_discovery_begin(d,7,mode,1,100,5000000,&local)==AUDIO_OK);
}
static void issue(audio_discovery *d,audio_discovery_action want)
{
    audio_discovery_action a=0;assert(audio_discovery_take(d,&a)==AUDIO_OK && a==want);
    assert(audio_discovery_take(d,&a)==AUDIO_E_BUSY);
    assert(audio_discovery_accepted(d,want,0)==AUDIO_OK);
}
static void active(audio_discovery *d,audio_discovery_mode mode)
{begin(d,mode);issue(d,AUDIO_DISCOVERY_START);assert(audio_discovery_event(d,7,AUDIO_DISCOVERY_START,1,0,200)==AUDIO_OK);}
static audio_result report(audio_discovery *d,uint8_t kind,const uint8_t *p,size_t n,uint64_t t)
{return audio_discovery_report(d,7,peer,0,-50,kind,0,p,n,t);}
static void lifecycle(void)
{
    audio_discovery d;begin(&d,AUDIO_DISCOVERY_ANNOUNCE);
    assert(d.phase==AUDIO_DISCOVERY_STARTING && !d.active_us);
    issue(&d,AUDIO_DISCOVERY_START);assert(d.phase==AUDIO_DISCOVERY_STARTING);
    assert(audio_discovery_cancel(&d,101)==AUDIO_OK && !d.pending);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_START,1,0,200)==AUDIO_OK);
    assert(audio_discovery_poll(&d,201)==AUDIO_E_BUSY && d.phase==AUDIO_DISCOVERY_STOPPING);
    issue(&d,AUDIO_DISCOVERY_STOP);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_STOP,1,0,202)==AUDIO_OK && d.phase==AUDIO_DISCOVERY_REMOVING);
    issue(&d,AUDIO_DISCOVERY_REMOVE);assert(!d.done_us);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_REMOVE,1,0,203)==AUDIO_OK);
    assert(d.phase==AUDIO_DISCOVERY_QUIET && d.done_us==203 && !d.fault);
    assert(audio_discovery_begin(&d,8,AUDIO_DISCOVERY_SEEK,2,204,1000,&local)==AUDIO_E_STATE);
    assert(audio_discovery_event(&d,6,AUDIO_DISCOVERY_START,1,0,205)==AUDIO_E_STALE && !d.fault);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_START,2,0,205)==AUDIO_E_STALE && !d.fault);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_START,1,0,205)==AUDIO_E_STALE && d.fault);
    active(&d,AUDIO_DISCOVERY_ANNOUNCE);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_TERMINAL,1,0,300)==AUDIO_OK && d.phase==AUDIO_DISCOVERY_REMOVING);
    issue(&d,AUDIO_DISCOVERY_REMOVE);assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_REMOVE,1,0,301)==AUDIO_OK);
    assert(d.terminated==1 && d.disabled==0 && d.phase==AUDIO_DISCOVERY_QUIET);
    begin(&d,AUDIO_DISCOVERY_SEEK);
    assert(audio_discovery_cancel(&d,101)==AUDIO_OK && d.phase==AUDIO_DISCOVERY_QUIET && !d.starts);
    begin(&d,AUDIO_DISCOVERY_ANNOUNCE);
    assert(audio_discovery_cancel(&d,101)==AUDIO_OK && d.phase==AUDIO_DISCOVERY_REMOVING);
}
static void failures(void)
{
    audio_discovery d;begin(&d,AUDIO_DISCOVERY_SEEK);issue(&d,AUDIO_DISCOVERY_START);
    assert(audio_discovery_poll(&d,2000100)==AUDIO_E_TIMEOUT && d.phase==AUDIO_DISCOVERY_STARTING);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_START,1,0,2000101)==AUDIO_OK);
    assert(audio_discovery_poll(&d,2000102)==AUDIO_E_TIMEOUT && d.phase==AUDIO_DISCOVERY_STOPPING);
    issue(&d,AUDIO_DISCOVERY_STOP);
    assert(audio_discovery_poll(&d,4000102)==AUDIO_E_TIMEOUT && !d.done_us);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_STOP,1,0,4000103)==AUDIO_OK);
    assert(d.phase==AUDIO_DISCOVERY_QUIET && d.fault==AUDIO_E_TIMEOUT);
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(audio_discovery_poll(&d,5000200)==AUDIO_E_BUSY);issue(&d,AUDIO_DISCOVERY_STOP);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_STOP,1,99,5000201)==AUDIO_E_DATA);
    assert(d.phase==AUDIO_DISCOVERY_STOPPING && !d.done_us);
    begin(&d,AUDIO_DISCOVERY_ANNOUNCE);audio_discovery_action a;
    assert(audio_discovery_take(&d,&a)==AUDIO_OK);
    assert(audio_discovery_accepted(&d,a,99)==AUDIO_E_DATA && d.phase==AUDIO_DISCOVERY_REMOVING);
    issue(&d,AUDIO_DISCOVERY_REMOVE);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_REMOVE,1,0,102)==AUDIO_OK && d.fault);
    active(&d,AUDIO_DISCOVERY_SEEK);assert(audio_discovery_poll(&d,199)==AUDIO_E_STALE && d.cancelled);
    active(&d,AUDIO_DISCOVERY_SEEK);assert(audio_discovery_accepted(&d,AUDIO_DISCOVERY_STOP,0)==AUDIO_E_STATE);
    begin(&d,AUDIO_DISCOVERY_SEEK);issue(&d,AUDIO_DISCOVERY_START);
    assert(audio_discovery_event(&d,7,AUDIO_DISCOVERY_START,1,0,2000100)==AUDIO_OK && d.fault==AUDIO_E_TIMEOUT);
    assert(audio_discovery_poll(&d,2000101)==AUDIO_E_TIMEOUT && d.phase==AUDIO_DISCOVERY_STOPPING);
}
static void candidates(void)
{
    audio_discovery d;active(&d,AUDIO_DISCOVERY_SEEK);
    audio_discovery_candidate c,unchanged;memset(&c,0xa5,sizeof(c));unchanged=c;
    assert(report(&d,8,rsp,rl,300)==AUDIO_OK);
    assert(audio_discovery_select(&d,0,7,d.candidates[0].revision,301,&c)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&c,&unchanged,sizeof(c)));
    assert(report(&d,3,adv,al,302)==AUDIO_OK);
    assert(audio_discovery_get(&d,0,303,&c)==AUDIO_OK && c.info.name_length==9);
    assert(audio_discovery_select(&d,0,6,c.revision,304,&c)==AUDIO_E_STALE);
    assert(audio_discovery_select(&d,0,7,c.revision,305,&c)==AUDIO_OK);
    uint32_t rev=c.revision;
    assert(report(&d,3,adv,al,306)==AUDIO_OK && d.candidates[0].revision==rev);
    uint8_t update[40];memcpy(update,adv,al);update[2]=2; /* valid different discovery level */
    assert(report(&d,3,update,al,307)==AUDIO_OK);
    assert(audio_discovery_select(&d,0,7,rev,308,&c)==AUDIO_E_STALE);
    assert(audio_discovery_get(&d,0,309,&c)==AUDIO_OK && !c.response_length && !c.info.name_length);
    assert(report(&d,8,rsp,rl,310)==AUDIO_OK);
    assert(audio_discovery_report(&d,7,peer,6,-60,3,0,adv,al,311)==AUDIO_OK);
    assert(d.candidates[1].used && !d.candidates[1].response_length); /* same bytes, different identity */
    assert(audio_discovery_report(&d,6,peer,0,-60,3,0,adv,al,312)==AUDIO_E_STALE);
    assert(audio_discovery_report(&d,7,peer,0,-60,3,1,adv,al,313)==AUDIO_E_DATA && !d.candidates[0].used);
    assert(report(&d,3,adv,al,314)==AUDIO_OK);
    assert(audio_discovery_get(&d,0,2000314,&c)==AUDIO_E_STALE);
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(report(&d,3,adv,al,300)==AUDIO_OK && report(&d,8,rsp,rl,301)==AUDIO_OK);
    /* Advertisement refresh must not keep an obsolete response/name alive. */
    assert(report(&d,3,adv,al,1900000)==AUDIO_OK);
    assert(audio_discovery_get(&d,0,2000301,&c)==AUDIO_OK && !c.response_length && !c.info.name_length);
}
static void hostile(void)
{
    audio_discovery d;active(&d,AUDIO_DISCOVERY_SEEK);audio_discovery_candidate c;
    for(unsigned i=0;i<AUDIO_DISCOVERY_CAPACITY;i++) {
        uint8_t addr[6]={2,3,4,5,6,(uint8_t)i};
        assert(audio_discovery_report(&d,7,addr,0,-40,3,0,adv,al,300+i)==AUDIO_OK);
    }
    assert(report(&d,3,adv,al,400)==AUDIO_E_QUEUE_FULL && d.capacity==1);
    assert(report(&d,3,adv,al,2000400)==AUDIO_OK);
    uint8_t bad[]={0xb,3,'b'};assert(report(&d,8,bad,sizeof(bad),2000401)==AUDIO_E_DATA);
    assert(audio_discovery_get(&d,0,2000402,&c)==AUDIO_E_STATE);
    active(&d,AUDIO_DISCOVERY_SEEK);
    uint8_t large[255]={99,253};assert(report(&d,3,large,sizeof(large),300)==AUDIO_OK);
    assert(report(&d,8,rsp,rl,301)==AUDIO_E_QUEUE_FULL && !d.candidates[0].used);
    active(&d,AUDIO_DISCOVERY_SEEK);d.revision=UINT32_MAX;
    assert(report(&d,3,adv,al,300)==AUDIO_E_RESOURCE && d.saturated && d.fault);
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(report(&d,3,adv,al,300)==AUDIO_OK);
    uint8_t conflict[40];memcpy(conflict,rsp,rl);conflict[2]='X';
    uint8_t with_name[80];memcpy(with_name,adv,al);memcpy(with_name+al,rsp,rl);
    assert(report(&d,3,with_name,al+rl,301)==AUDIO_OK);
    assert(report(&d,8,conflict,rl,302)==AUDIO_E_DATA && !d.candidates[0].used);
}
static audio_result captured(audio_discovery *d,uint8_t kind,const uint8_t *p,size_t n,uint64_t source,uint64_t processed)
{return audio_discovery_report_captured(d,7,peer,0,-50,kind,0,p,n,source,processed);}
static void ingress_age(void)
{
    audio_discovery d;audio_discovery_candidate out,saved;
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(captured(&d,3,adv,al,300,1000000)==AUDIO_OK && d.last_us==1000000 && d.candidates[0].announce_us==300);
    assert(captured(&d,8,rsp,rl,350,1000001)==AUDIO_OK && d.candidates[0].response_us==350);
    assert(audio_discovery_get(&d,0,2000299,&out)==AUDIO_OK);
    saved=out;assert(audio_discovery_get(&d,0,2000300,&out)==AUDIO_E_STALE && !memcmp(&out,&saved,sizeof(out)));
    /* The legacy API still measures local cache age from processing time. */
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(report(&d,3,adv,al,1000000)==AUDIO_OK && audio_discovery_get(&d,0,2000300,&out)==AUDIO_OK);
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(captured(&d,3,adv,al,300,2000300)==AUDIO_E_STALE && !d.candidates[0].used && !d.revision && !d.fault);
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(captured(&d,3,adv,al,0,300)==AUDIO_E_ARGUMENT && !d.revision && !d.fault);
    assert(captured(&d,3,adv,al,301,300)==AUDIO_E_ARGUMENT && !d.revision && !d.fault);
    assert(captured(&d,3,adv,al,99,300)==AUDIO_E_STALE && !d.revision && !d.fault);
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(captured(&d,3,adv,al,400,1000)==AUDIO_OK);saved=d.candidates[0];
    uint8_t changed[40];memcpy(changed,adv,al);changed[2]=2;
    assert(captured(&d,3,changed,al,399,1001)==AUDIO_E_STALE && !memcmp(&saved,&d.candidates[0],sizeof(saved)));
    assert(captured(&d,3,adv,al,400,1002)==AUDIO_OK && d.candidates[0].announce_us==400 && d.candidates[0].revision==saved.revision);
    /* An expired malformed queued copy cannot invalidate a fresher peer. */
    assert(captured(&d,3,adv,al,2100000,2100000)==AUDIO_OK);saved=d.candidates[0];
    const uint8_t bad[]={11,3,'x'};
    assert(captured(&d,3,bad,sizeof(bad),300,2100001)==AUDIO_E_STALE && !memcmp(&saved,&d.candidates[0],sizeof(saved)));
    active(&d,AUDIO_DISCOVERY_SEEK);
    assert(captured(&d,3,adv,al,300,1000)==AUDIO_OK && captured(&d,8,rsp,rl,350,1001)==AUDIO_OK);
    assert(captured(&d,3,adv,al,1900000,1900001)==AUDIO_OK);
    assert(audio_discovery_get(&d,0,2000350,&out)==AUDIO_OK && !out.response_length && out.announce_us==1900000);
    active(&d,AUDIO_DISCOVERY_SEEK);assert(report(&d,3,adv,al,0)==AUDIO_E_STALE && d.fault==AUDIO_E_STALE);
}
int main(void)
{
    assert(audio_device_info_encode(&local,(const uint8_t *)"WS63AUDIO",9,adv,sizeof(adv),&al,rsp,sizeof(rsp),&rl)==AUDIO_OK);
    lifecycle();failures();candidates();hostile();ingress_age();
    puts("Owned discovery lifecycle/cache model only; no SDK radio or third-party claim");return 0;
}
