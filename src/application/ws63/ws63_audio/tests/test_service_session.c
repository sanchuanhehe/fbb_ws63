/* Exercise real task-side session code with transport/discovery stubs.
 * This validates completion isolation, not native SSAP or RF behaviour. */
#include <assert.h>
#include <stdio.h>
#include "ws63_audio.h"
#define AUDIO_SERVICE_CATALOG_H
#define AUDIO_SERVICE_PROPERTIES_H
audio_result audio_service_catalog_methods(uint16_t *,uint16_t *);
audio_result audio_service_catalog_events(uint16_t *,uint16_t *);
audio_result audio_service_properties_check_ap(uint8_t,uint16_t,uint8_t,const uint8_t *,size_t,unsigned);
int osal_printk(const char *,...);
#include "../app/audio_service_session.c"

static int in_irq;
static unsigned calls;
static audio_ssap_event registered_event;
static audio_result notify_result;
static unsigned notifications;
int osal_in_interrupt(void) { return in_irq; }
int osal_printk(const char *fmt,...) { (void)fmt;return 0; }
int ws63_native_ssap_handle_exists(uint16_t h) { return h==17; }
audio_result audio_service_catalog_methods(uint16_t *local,uint16_t *remote)
{ *local=17;*remote=33;return AUDIO_OK; }
audio_result audio_service_catalog_events(uint16_t *local,uint16_t *remote)
{ *local=18;*remote=34;return AUDIO_OK; }
audio_result ws63_native_ssap_events(uint16_t lcid,const uint16_t *handles,uint8_t count,audio_ssap_event cb,void *u)
{ assert(lcid==4 && count==1 && handles[0]==34 && !u);registered_event=cb;return AUDIO_OK; }
audio_result ws63_native_ssap_notify(uint16_t lcid,uint16_t handle,const uint8_t *p,uint16_t n)
{
    const uint8_t value[]={3,2,1,2};assert(lcid==4 && handle==18 && n==sizeof(value) && !memcmp(p,value,n));
    if(notify_result==AUDIO_OK)++notifications;
    return notify_result;
}
audio_result audio_service_properties_check_ap(uint8_t c,uint16_t conn,uint8_t ap,const uint8_t *v,size_t n,unsigned step)
{ (void)c;(void)conn;(void)ap;(void)v;(void)n;(void)step;return AUDIO_E_BUSY; }
audio_result ws63_native_ssap_call(uint16_t lcid,uint16_t handle,int command,const uint8_t *p,uint16_t n)
{
    assert(lcid==4 && handle==33 && !command && n==4);
    const uint8_t open[]={2,2,1,2};assert(!memcmp(p,open,sizeof(open)));
    ++calls;return AUDIO_OK;
}
int main(void)
{
    const uint8_t rejected[]={2,2,1,12,2,12};
    assert(audio_service_session_bind(4,1,9)==AUDIO_OK);
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && calls==1);
    audio_service_session_close();
    assert(audio_service_session_bind(4,2,9)==AUDIO_OK);
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && calls==2);
    audio_service_session_complete(1,33,AUDIO_E_DATA,4,NULL,0);
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && calls==2);
    in_irq=1;audio_service_session_complete(2,33,AUDIO_OK,0,rejected,sizeof(rejected));in_irq=0;
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && calls==2);
    audio_service_session_complete(2,33,AUDIO_OK,0,rejected,sizeof(rejected));
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && !peer.failed && peer.step==1);
    /* A duplicate current-generation completion is a fault, never a second
     * successful operation. A closed generation is harmless. */
    audio_service_session_complete(2,33,AUDIO_OK,0,rejected,sizeof(rejected));
    assert(audio_service_session_peer(0,1)==AUDIO_E_DATA);
    audio_service_session_close();
    audio_service_session_complete(2,33,AUDIO_E_DATA,4,NULL,0);
    assert(audio_service_session_bind(4,3,9)==AUDIO_OK);
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && calls==3);
    audio_service_session_complete(3,34,AUDIO_OK,0,rejected,sizeof(rejected));
    assert(audio_service_session_peer(0,1)==AUDIO_E_DATA);
    audio_service_session_close();assert(audio_service_session_bind(4,4,9)==AUDIO_OK);
    owner.ap[0].present=owner.ap[1].present=7;
    audio_as_owner before=owner;
    const uint8_t aps[]={1,2},duplicate[]={1,1},value[]={3,2,1,2};
    /* A future installed backend must not be bypassed by the old local event
     * or disconnect helpers while work/references are retained. */
    for(unsigned state=0;state<3;state++) {
        owner.queued=(uint8_t)(state==0);owner.inflight=(uint8_t)(state==1);owner.associated=(uint8_t)(state==2?3:0);
        assert(audio_service_session_release_local(aps,2)==AUDIO_E_BUSY);
        audio_service_session_close();assert(owner.active && owner.ap[0].present==7 && peer.lcid==4);
    }
    owner.queued=owner.inflight=owner.associated=0;
    assert(audio_service_session_release_local(duplicate,2)==AUDIO_E_ARGUMENT && !memcmp(&before,&owner,sizeof(owner)));
    notify_result=AUDIO_E_QUEUE_FULL;
    assert(audio_service_session_release_local(aps,2)==AUDIO_E_QUEUE_FULL && !memcmp(&before,&owner,sizeof(owner)));
    in_irq=1;assert(audio_service_session_release_local(aps,2)==AUDIO_E_CONTEXT);in_irq=0;
    notify_result=AUDIO_OK;assert(audio_service_session_release_local(aps,2)==AUDIO_OK && notifications==1);
    assert(!owner.ap[0].present && !owner.ap[1].present);
    assert(audio_service_session_release_local(aps,2)==AUDIO_E_STATE && notifications==1);
    peer.remote_configured=3;
    registered_event(NULL,3,34,value,sizeof(value));assert(peer.remote_configured==3);
    in_irq=1;registered_event(NULL,4,34,value,sizeof(value));in_irq=0;assert(peer.remote_configured==3);
    registered_event(NULL,4,34,value,sizeof(value));assert(!peer.remote_configured && peer.event_received==1);
    registered_event(NULL,4,34,value,sizeof(value));assert(peer.event_received==1 && !peer.failed);
    peer.remote_configured=3;const uint8_t malformed[]={3,2,1,3};
    registered_event(NULL,4,34,malformed,sizeof(malformed));assert(peer.failed && peer.remote_configured==3);
    audio_service_session_close();assert(audio_service_session_bind(4,5,9)==AUDIO_OK);
    /* RSP then NTF in the same Host drain must not resurrect remote AP state
     * when the commissioning poll later examines its copied response. */
    peer.step=9;peer.pending=1;uint8_t accepted[84];size_t n=expected_response(9,accepted);
    audio_service_session_complete(5,33,AUDIO_OK,0,accepted,(uint16_t)n);assert(peer.remote_configured==3);
    registered_event(NULL,5,34,value,sizeof(value));assert(!peer.remote_configured && peer.event_received==1);
    assert(audio_service_session_peer(0,1)==AUDIO_E_BUSY && !peer.remote_configured);
    puts("Session completion isolation: stale, ISR, duplicate and wrong handle; host only");
    return 0;
}
