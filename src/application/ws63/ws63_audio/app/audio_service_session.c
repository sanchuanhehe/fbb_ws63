#include "audio_service_session.h"
#include "audio_service_catalog.h"
#include "audio_service_properties.h"
#include "ws63_native_ssap.h"
#include "soc_osal.h"
#include <string.h>
/* Single Host task / actual SSAP connection. This partial service owns only
 * pre-channel configuration. ISO and full MCP controls are not admitted yet. */
static audio_as_owner owner;
static struct {
    uint16_t lcid,peer_method,local_event,peer_event;
    uint8_t pending,done,failed,step,read_ap,finished;
    uint8_t local_reads,remote_configured,event_received,event_sent;
    uint16_t length;
    uint8_t response[84];
} peer;
static size_t expected_response(unsigned step,uint8_t *p);
static void event_received(void *user,uint32_t generation,uint16_t handle,const uint8_t *p,uint16_t n)
{
    (void)user;
    if(osal_in_interrupt() || !owner.active || generation!=owner.generation)return;
    if(handle!=peer.peer_event || !p || n<2) { peer.failed=1;return; }
    /* START/STOP require a channel association that this owner cannot make.
     * Do not turn those events into successful stream operations. */
    if(p[0]!=3)return;
    if(!p[1] || p[1]>2 || n!=2u+p[1]) { peer.failed=1;return; }
    unsigned mask=0;
    for(unsigned i=0;i<p[1];i++) {
        unsigned ap=p[2+i];
        if(ap<1 || ap>2 || (mask&(1u<<(ap-1u)))) { peer.failed=1;return; }
        mask|=1u<<(ap-1u);
    }
    unsigned applied=mask&peer.remote_configured;
    peer.remote_configured&=(uint8_t)~mask;
    if(applied)++peer.event_received;
    osal_printk("[AUDIOCTRL] PCM_EVENT_RX generation=%u handle=%u code=3 mask=%u applied=%u remaining=%u irq=%d scope=prechannel-release\r\n",
        generation,handle,mask,applied,peer.remote_configured,osal_in_interrupt());
}
uint8_t audio_service_session_media(void) { return 1; }
const char *audio_service_session_name(void) { return "WS63 PCM source"; }
audio_result audio_service_session_render(uint64_t sample,uint8_t *out,size_t bytes)
{ return audio_pcm_generate(AUDIO_PCM_RAMP,0,sample,out,bytes); }
audio_result audio_service_session_bind(uint16_t lcid,uint32_t generation,uint8_t media)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(owner.active)return owner.generation==generation && peer.lcid==lcid?AUDIO_OK:AUDIO_E_BUSY;
    uint16_t local,remote,local_event,remote_event;audio_result r=audio_service_catalog_methods(&local,&remote);
    if(r!=AUDIO_OK)return r;
    r=audio_service_catalog_events(&local_event,&remote_event);if(r!=AUDIO_OK)return r;
    r=audio_as_owner_open(&owner,generation,local,320,audio_service_session_media(),media);
    if(r==AUDIO_OK) {
        memset(&peer,0,sizeof(peer));peer.lcid=lcid;peer.peer_method=remote;
        peer.local_event=local_event;peer.peer_event=remote_event;
        r=ws63_native_ssap_events(lcid,&remote_event,1,event_received,NULL);
        if(r!=AUDIO_OK) { audio_as_owner_close(&owner);return r; }
        osal_printk("[AUDIOCTRL] PCM_CONFIG_BIND generation=%u method=%u peer_method=%u local_media=%u peer_media=%u irq=%d scope=prechannel-config-partial-MCP\r\n",
            generation,local,remote,owner.local_media,owner.peer_media,osal_in_interrupt());
        osal_printk("[AUDIOCTRL] PCM_EVENT_BIND generation=%u local=%u peer=%u irq=%d\r\n",generation,local_event,remote_event,osal_in_interrupt());
    }
    return r;
}
void audio_service_session_close(void)
{
    if(osal_in_interrupt())return;
    if(!owner.active)return;
    if(audio_as_owner_close(&owner)!=AUDIO_OK)return;
    memset(&peer,0,sizeof(peer));
    osal_printk("[AUDIOCTRL] PCM_CONFIG_CLOSE generation=%u active=%u ap1=%u ap2=%u irq=%d\r\n",
        owner.generation,owner.active,owner.ap[0].present,owner.ap[1].present,osal_in_interrupt());
}
uint8_t audio_service_session_access(uint16_t handle)
{
    if(osal_in_interrupt())return 12;
    if(!ws63_native_ssap_handle_exists(handle))return 4;
    return owner.active && handle==owner.method?0:12;
}
static void bytes(const uint8_t *p,size_t n) { for(size_t i=0;i<n;i++)osal_printk("%02x",p[i]); }
uint8_t audio_service_session_method(uint16_t handle,int command,const uint8_t *p,uint16_t n,uint8_t *reply,uint16_t *length)
{
    if(osal_in_interrupt())return 12;
    uint8_t result=audio_as_owner_method(&owner,owner.generation,handle,command,p,n,reply,length);
    if(!result && n && (p[0]==AUDIO_AS_CONFIGURE || p[0]==AUDIO_AS_RELEASE))peer.local_reads=0;
    osal_printk("[AUDIOCTRL] PCM_CONFIG_SERVE handle=%u error=%u ap1=%u ap2=%u request=",handle,result,owner.ap[0].present,owner.ap[1].present);
    bytes(p,n);osal_printk(" response=");if(!result)bytes(reply,*length);
    osal_printk(" irq=%d\r\n",osal_in_interrupt());return result;
}
void audio_service_session_complete(uint32_t generation,uint16_t handle,audio_result result,uint8_t error,const uint8_t *p,uint16_t n)
{
    /* An old session may finish after teardown/rebind. It cannot fault or
     * complete the new owner's outstanding transaction. */
    if(osal_in_interrupt() || !owner.active || generation!=owner.generation)return;
    if(!peer.pending || peer.done ||
       handle!=peer.peer_method || result!=AUDIO_OK || error || n>sizeof(peer.response) || !p) { peer.failed=1;return; }
    memcpy(peer.response,p,n);peer.length=n;peer.done=1;
    /* Preserve wire order when a response and the next event are drained in
     * one Host poll: establish peer configuration before processing its NTF. */
    uint8_t expected[84];size_t expected_length=expected_response(peer.step,expected);
    if(n==expected_length && !memcmp(p,expected,n)) {
        if(peer.step==3 || peer.step==9)peer.remote_configured=3;
        else if(peer.step==5)peer.remote_configured=0;
    }
}
audio_result audio_service_session_ap(uint8_t ap,uint8_t *out,size_t cap,size_t *length)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    audio_result r=owner.active?audio_as_owner_read(&owner,owner.generation,ap,out,cap,length):
        audio_as_encode_unconfigured_ap(ap,ap,out,cap,length);
    if(r==AUDIO_OK && owner.active && (ap==1 || ap==2) && owner.ap[ap-1u].present==AUDIO_AS_CONFIGURED)
        peer.local_reads|=(uint8_t)(1u<<(ap-1u));
    return r;
}
audio_result audio_service_session_release_local(const uint8_t *aps,uint8_t count)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!owner.active || peer.failed)return AUDIO_E_STATE;
    if(owner.queued || owner.inflight || owner.associated)return AUDIO_E_BUSY;
    if(!aps || !count || count>2)return AUDIO_E_ARGUMENT;
    uint8_t value[4]={3,count,0,0};unsigned mask=0;
    for(unsigned i=0;i<count;i++) {
        unsigned ap=aps[i];
        if(ap<1 || ap>2 || (mask&(1u<<(ap-1u))))return AUDIO_E_ARGUMENT;
        if(!owner.ap[ap-1u].present)return AUDIO_E_STATE;
        mask|=1u<<(ap-1u);value[2+i]=(uint8_t)ap;
    }
    audio_result r=ws63_native_ssap_notify(peer.lcid,peer.local_event,value,(uint16_t)(2u+count));
    if(r!=AUDIO_OK)return r;
    for(unsigned i=0;i<2;i++)if(mask&(1u<<i))memset(&owner.ap[i],0,sizeof(owner.ap[i]));
    peer.local_reads&=(uint8_t)~mask;
    osal_printk("[AUDIOCTRL] PCM_EVENT_TX generation=%u handle=%u code=3 mask=%u ap1=%u ap2=%u irq=%d scope=queued-prechannel-release\r\n",
        owner.generation,peer.local_event,mask,owner.ap[0].present,owner.ap[1].present,osal_in_interrupt());
    return AUDIO_OK;
}
/* Bounded commissioning campaign, separate from normal service semantics.
 * Wire templates are standard PCM, no private SDU header. External analyzer
 * independently checks every request, response and actual AP read value. */
static const uint8_t codec[]={1,0,0,0,0,0,30,1,1,2,2,1,1,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0x40,1,7,1,0};
static const uint8_t qos[]={2,0,2,1,1,0,0x10,0x27,0,0x40,1,0,20,0,60,0};
static const uint8_t metadata[]={3,1,4,1,0,0,0,2,1,1,3,2,1,1};
static uint8_t remote_media(unsigned ap) { return ap==1?owner.peer_media:owner.local_media; }
static size_t proposal(unsigned step,unsigned ap,uint8_t *p)
{
    if(step==6) { memcpy(p,metadata,sizeof(metadata));p[13]=remote_media(ap);return sizeof(metadata); }
    if(step==7) { memcpy(p,codec,sizeof(codec));return sizeof(codec); }
    if(step==8 || step==9) { memcpy(p,qos,sizeof(qos));if(step==8)++p[6];return sizeof(qos); }
    memcpy(p,codec,sizeof(codec));memcpy(p+sizeof(codec),qos,sizeof(qos));
    memcpy(p+sizeof(codec)+sizeof(qos),metadata,sizeof(metadata));
    p[66]=step==1?0:step==2?(uint8_t)(remote_media(ap)==255?254:remote_media(ap)+1u):remote_media(ap);
    return 67;
}
static size_t request(unsigned step,uint8_t *p)
{
    p[0]=(step==0 || step==4)?AUDIO_AS_OPEN:(step==5 || step==10)?AUDIO_AS_RELEASE:AUDIO_AS_CONFIGURE;
    p[1]=2;size_t n=2;
    for(unsigned ap=1;ap<=2;ap++) {
        p[n++]=(uint8_t)ap;
        if(p[0]==AUDIO_AS_RELEASE)p[n++]=1; /* table16: clear configuration */
        if(p[0]==AUDIO_AS_CONFIGURE) { size_t used=proposal(step,ap,p+n+2);p[n++]=(uint8_t)used;p[n++]=0;n+=used; }
    }
    return n;
}
static size_t expected_response(unsigned step,uint8_t *p)
{
    p[0]=(step==0 || step==4)?AUDIO_AS_OPEN:(step==5 || step==10)?AUDIO_AS_RELEASE:AUDIO_AS_CONFIGURE;
    p[1]=2;size_t n=2;
    for(unsigned ap=1;ap<=2;ap++) {
        p[n++]=(uint8_t)ap;
        if(step==0 || step==4)p[n++]=12;
        else if(step==1 || step==2) { p[n++]=0x89;p[n++]=1;p[n++]=3; }
        else if(step==8) { p[n++]=0x87;p[n++]=3; }
        else if(step==6) { p[n++]=0x81;p[n++]=1;p[n++]=1;memcpy(p+n,codec+1,36);n+=36; }
        else if(step==7) { p[n++]=0x81;p[n++]=2;p[n++]=0;p[n++]=2;memcpy(p+n,qos+5,11);n+=11; }
        else p[n++]=0;
    }
    return n;
}
static size_t expected_ap(unsigned step,unsigned ap,uint8_t *p)
{
    p[0]=p[1]=(uint8_t)ap;p[2]=p[3]=0;
    if(step!=3 && step!=9)return 4;
    p[2]=70;p[4]=1;p[5]=36;memcpy(p+6,codec+1,36);
    p[42]=2;p[43]=15;memcpy(p+44,qos+1,15);
    p[59]=3;p[60]=13;memcpy(p+61,metadata+1,13);p[73]=remote_media(ap);return 74;
}
audio_result audio_service_session_peer(uint8_t client,uint16_t conn)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(peer.failed)return AUDIO_E_DATA;
    if(!owner.active)return AUDIO_E_STATE;
    if(peer.finished)return AUDIO_OK;
    if(peer.read_ap) {
        uint8_t value[80];size_t length=expected_ap(peer.step,peer.read_ap,value);
        audio_result r=audio_service_properties_check_ap(client,conn,peer.read_ap,value,length,peer.step);
        if(r!=AUDIO_OK)return r;
        if(peer.read_ap==1) { peer.read_ap=2;return AUDIO_E_BUSY; }
        peer.read_ap=0;++peer.step;
    }
    if(peer.step==11) {
        peer.finished=1;
        osal_printk("[AUDIOCTRL] PCM_CONFIG_DONE transactions=10 reads=10 irq=%d scope=prechannel-not-ISO\r\n",osal_in_interrupt());
        osal_printk("[AUDIOCTRL] PCM_EVENT_DONE sent=%u received=%u remote=%u ap1=%u ap2=%u irq=%d\r\n",
            peer.event_sent,peer.event_received,peer.remote_configured,owner.ap[0].present,owner.ap[1].present,osal_in_interrupt());
        return AUDIO_OK;
    }
    if(peer.step==10) {
        if(!peer.event_sent) {
            /* Commissioning only: wait until the peer requested both actual
             * configured AP values, so its preceding read assertions are not
             * raced by this deliberate server-initiated release. */
            if(peer.local_reads!=3 || owner.ap[0].present!=7 || owner.ap[1].present!=7)return AUDIO_E_BUSY;
            const uint8_t aps[]={1,2};audio_result r=audio_service_session_release_local(aps,2);
            if(r==AUDIO_E_QUEUE_FULL || r==AUDIO_E_NO_CREDIT || r==AUDIO_E_BUSY)return AUDIO_E_BUSY;
            if(r!=AUDIO_OK)return r;
            peer.event_sent=1;
        }
        if(peer.event_received!=1 || peer.remote_configured)return AUDIO_E_BUSY;
        peer.read_ap=1;return AUDIO_E_BUSY;
    }
    if(peer.pending) {
        if(!peer.done)return AUDIO_E_BUSY;
        uint8_t expected[84];size_t n=expected_response(peer.step,expected);
        osal_printk("[AUDIOCTRL] PCM_CONFIG_REPLY step=%u length=%u value=",peer.step,peer.length);bytes(peer.response,peer.length);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
        if(n!=peer.length || memcmp(expected,peer.response,n))return AUDIO_E_DATA;
        peer.pending=peer.done=0;
        if(peer.step==2 || peer.step==3 || peer.step==5 || peer.step==9 || peer.step==10)peer.read_ap=1;
        else ++peer.step;
        return AUDIO_E_BUSY;
    }
    uint8_t p[160];size_t n=request(peer.step,p);
    audio_result r=ws63_native_ssap_call(peer.lcid,peer.peer_method,0,p,(uint16_t)n);
    if(r!=AUDIO_OK)return r;
    peer.pending=1;
    osal_printk("[AUDIOCTRL] PCM_CONFIG_CALL step=%u handle=%u length=%u value=",peer.step,peer.peer_method,(unsigned)n);bytes(p,n);
    osal_printk(" irq=%d\r\n",osal_in_interrupt());return AUDIO_E_BUSY;
}
