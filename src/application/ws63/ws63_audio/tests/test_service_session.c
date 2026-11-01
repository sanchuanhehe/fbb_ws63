/* Exercise real task-side session code with transport/discovery stubs.
 * This validates completion isolation, not native SSAP or RF behaviour. */
#include <assert.h>
#include <stdio.h>
#include "ws63_audio.h"
#define AUDIO_SERVICE_CATALOG_H
#define AUDIO_SERVICE_PROPERTIES_H
audio_result audio_service_catalog_methods(uint16_t *,uint16_t *);
audio_result audio_service_properties_check_ap(uint8_t,uint16_t,uint8_t,const uint8_t *,size_t,unsigned);
int osal_printk(const char *,...);
#include "../app/audio_service_session.c"

static int in_irq;
static unsigned calls;
int osal_in_interrupt(void) { return in_irq; }
int osal_printk(const char *fmt,...) { (void)fmt;return 0; }
int ws63_native_ssap_handle_exists(uint16_t h) { return h==17; }
audio_result audio_service_catalog_methods(uint16_t *local,uint16_t *remote)
{ *local=17;*remote=33;return AUDIO_OK; }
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
    puts("Session completion isolation: stale, ISR, duplicate and wrong handle; host only");
    return 0;
}
