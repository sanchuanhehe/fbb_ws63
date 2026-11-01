/* Actual session, owner and native consumer; mocked discovery/transport/radio.
 * Exercises the configured build path, not the older pre-channel campaign. */
#include "service_channel_stubs.h"
#define AUDIO_SERVICE_CATALOG_H
#define AUDIO_SERVICE_PROPERTIES_H
audio_result audio_service_catalog_methods(uint16_t *,uint16_t *);
audio_result audio_service_catalog_events(uint16_t *,uint16_t *);
audio_result audio_service_properties_check_ap(uint8_t,uint16_t,uint8_t,const uint8_t *,size_t,unsigned);
int osal_printk(const char *,...);
#include "../app/audio_service_session.c"
static unsigned transport_calls;
static uint8_t transport[160];static uint16_t transport_length;
int osal_printk(const char *f,...) { (void)f;return 0; }
int ws63_native_ssap_handle_exists(uint16_t h) { return h==17; }
audio_result audio_service_catalog_methods(uint16_t *l,uint16_t *r) { *l=17;*r=33;return AUDIO_OK; }
audio_result audio_service_catalog_events(uint16_t *l,uint16_t *r) { *l=18;*r=34;return AUDIO_OK; }
audio_result ws63_native_ssap_events(uint16_t l,const uint16_t *h,uint8_t n,audio_ssap_event cb,void *u)
{ assert(l==4 && *h==34 && n==1 && cb && !u);return AUDIO_OK; }
audio_result ws63_native_ssap_notify(uint16_t l,uint16_t h,const uint8_t *p,uint16_t n)
{ (void)l;(void)h;(void)p;(void)n;return AUDIO_E_UNSUPPORTED; }
audio_result audio_service_properties_check_ap(uint8_t c,uint16_t cn,uint8_t a,const uint8_t *v,size_t n,unsigned s)
{ (void)c;(void)cn;(void)a;(void)v;(void)n;(void)s;return AUDIO_E_BUSY; }
audio_result ws63_native_ssap_call(uint16_t l,uint16_t h,int command,const uint8_t *p,uint16_t n)
{ assert(l==4 && h==33 && !command && n<=sizeof(transport));memcpy(transport,p,n);transport_length=n;++transport_calls;return AUDIO_OK; }
void ws63_native_iob_stats(ws63_native_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_tx_stats_get(ws63_native_tx_stats *out) { memset(out,0,sizeof(*out)); }
int main(void)
{
    /* Retain the common helpers in this test's compiled boundary fixture. */
    (void)setup;(void)method;
    parent=(ws63_iob_parent){.reference={.generation=1,.role=0,.interval_ticks=80,.remote_tick=1000}};
    assert(audio_service_session_bind(4,1,9)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,1)==AUDIO_E_BUSY);
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_E_DATA && !owner.queued);
    assert(audio_service_session_local(AUDIO_AS_CONFIGURE)==AUDIO_OK);
    assert(owner.ap[0].present==7 && owner.ap[1].present==7);
    assert(owner.ap[0].metadata[owner.ap[0].metadata_length-1]==1);
    assert(owner.ap[1].metadata[owner.ap[1].metadata_length-1]==9);
    assert(audio_service_session_remote(AUDIO_AS_CONFIGURE)==AUDIO_OK && transport_calls==1 && transport_length==142);
    assert(transport[71]==9 && transport[141]==1); /* opposite source identities */
    assert(audio_service_session_remote_result()==AUDIO_E_BUSY);
    const uint8_t configured[]={1,2,1,0,2,0};
    audio_service_session_complete(99,33,AUDIO_OK,0,configured,sizeof(configured));
    assert(audio_service_session_remote_result()==AUDIO_E_BUSY);
    audio_service_session_complete(1,33,AUDIO_OK,0,configured,sizeof(configured));
    assert(audio_service_session_remote_result()==AUDIO_OK && !audio_service_session_channel_ready());
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK && owner.queued);
    audio_service_session_close();assert(owner.active && channel.bound);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && sends==1 && !opens);
    assert(audio_service_session_channel_event(1,WS63_LLCP_TX_ACK,34,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_ready());
    assert(audio_service_session_remote(AUDIO_AS_RELEASE)==AUDIO_OK);
    const uint8_t release[]={5,2,1,1,2,1},released[]={5,2,1,0,2,0};
    assert(transport_length==sizeof(release) && !memcmp(transport,release,sizeof(release)));
    audio_service_session_complete(1,33,AUDIO_OK,0,released,sizeof(released));
    assert(audio_service_session_remote_result()==AUDIO_OK && !audio_service_session_channel_retired());
    retired=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_retired());
    assert(!audio_service_session_channel_released() && !owner.channel_fault);
    assert(audio_service_session_local(AUDIO_AS_RELEASE)==AUDIO_OK && audio_service_session_channel_released());
    audio_service_session_close();assert(!owner.active && !channel.bound && !delivered);
    /* Rebind another generation: parent fault before work must still retire
     * accepted work; close cannot erase it while the parent remains alive. */
    parent.reference.generation=2;observed=retired=0;
    assert(audio_service_session_bind(4,2,9)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_CONFIGURE)==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
    now+=2000000;assert(audio_service_session_channel_poll()==AUDIO_E_BUSY && audio_service_session_needs_parent_close());
    audio_service_session_close();assert(owner.active);
    parent_alive=0;assert(audio_service_session_channel_poll()==AUDIO_E_TIMEOUT);
    audio_service_session_close();assert(!owner.active && !channel.bound);
    puts("Configured session + consumer integration: mocked native boundary, not RF acceptance");return 0;
}
