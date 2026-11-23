/* Actual new control helper/callback, device and discovery boundaries modeled.
 * This does not execute the complete poll FSM, radio, native SSAP or pairing. */
#include <assert.h>
#include <stdio.h>
#define WS63_AUDIO_CONTROL_NODE 1
#define WS63_AUDIO_PCM_SESSION 1
#define WS63_AUDIO_SERVICE_PROPERTIES 1
#define WS63_AUDIO_SERVICE_CONFIG 1
#define WS63_AUDIO_SERVICE_CHANNEL 1
#define WS63_AUDIO_SERVICE_DB 1
#define WS63_AUDIO_PEER_DISCOVERY 1
#define WS63_AUDIO_DEVICE_DISCOVERY 1
#define WS63_AUDIO_DEVICE_CONNECT 1
#include "../app/audio_control.c"
static unsigned irq,locks,select_calls,validate_calls,param_calls,watch_calls,connect_calls,foreign_calls,property_calls;
static unsigned prints,wakes;
static uint64_t clock_us=1000000;
static uint64_t validation_delay;
static unsigned inject_pre_request,inject_in_request;
static audio_result selected_result,validated_result,watched_result;
static errcode_t parameter_result,connect_result;
static ws63_discovered_peer model;
unsigned osal_irq_lock(void){return locks++;}
void osal_irq_restore(unsigned key){assert(locks==key+1);locks=key;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return 15;}
uint64_t uapi_tcxo_get_us(void){return clock_us;}
int osal_printk(const char *format,...){(void)format;assert(!irq && !locks);++prints;return 0;}
void ws63_native_work_notify_control(void){assert(!locks);++wakes;}
void ws63_device_discovery_connection_seen(void){assert(!locks);++foreign_calls;}
audio_result ws63_device_discovery_select(ws63_discovered_peer *out)
{++select_calls;if(irq)return AUDIO_E_CONTEXT;if(selected_result==AUDIO_OK)*out=model;return selected_result;}
audio_result ws63_device_discovery_validate(const ws63_discovered_peer *peer)
{
    assert(!memcmp(peer,&model,sizeof(model)));++validate_calls;clock_us+=validation_delay;
    if(inject_pre_request) {
        inject_pre_request=0;
        /* The watch is owned, but the SDK connect has not been invoked. */
        assert(device_connect.phase==3 && !connect_calls);
        connection(17,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    }
    return irq?AUDIO_E_CONTEXT:validated_result;
}
errcode_t sle_default_connection_param_set(sle_default_connect_param_t *p)
{
    assert(!irq && !locks && p->min_interval==80 && p->max_interval==80 && p->timeout==500 && p->scan_interval==400 && p->scan_window==400);
    ++param_calls;return parameter_result;
}
audio_result ws63_native_ssap_watch_peer(const uint8_t peer[6],uint32_t gen)
{assert(!irq && !locks && gen==generation && !memcmp(peer,model.address.addr,6));++watch_calls;return watched_result;}
errcode_t sle_connect_remote_device(const sle_addr_t *peer)
{
    assert(!irq && !locks && pcm_watch && device_connect.phase==3 && !memcmp(peer,&model.address,sizeof(*peer)));
    ++connect_calls;
    if(inject_in_request) {
        assert(device_connect.requesting);
        uint64_t requested=device_connect.request_us;unsigned validated=validate_calls;
        assert(device_connect_request()==AUDIO_E_STATE && validate_calls==validated && device_connect.request_us==requested);
        connection(17,&model.address,inject_in_request==2?SLE_ACB_STATE_DISCONNECTED:SLE_ACB_STATE_CONNECTED,0,0);
        assert(device_connect_parent(17,&mailbox.peer)==AUDIO_E_STALE && !device_connect.parent_reported);
    }
    return connect_result;
}
audio_result audio_service_properties_post_connection(uint16_t id,int connected,uint32_t gen)
{assert(!locks && id==17 && gen==generation && (connected==0 || connected==1));++property_calls;return AUDIO_OK;}
static void reset(void)
{
    memset(&device_connect,0,sizeof(device_connect));memset(&mailbox,0,sizeof(mailbox));memset(pcm_peer,0,sizeof(pcm_peer));
    pcm_watch=0;generation=7;clock_us=1000000;validation_delay=0;irq=locks=select_calls=validate_calls=param_calls=watch_calls=connect_calls=foreign_calls=property_calls=prints=wakes=0;
    selected_result=validated_result=watched_result=AUDIO_OK;parameter_result=connect_result=0;
    inject_pre_request=inject_in_request=0;
    model=(ws63_discovered_peer){.selected_us=999000,.announce_us=998000,.generation=7,.revision=19,
        .address={.type=0,.addr={8,7,6,5,4,3}},.rssi=-50,.index=2};
}
int main(void)
{
    reset();inject_pre_request=1;
    assert(device_connect_request()==AUDIO_E_STATE);
    assert(!connect_calls && !device_connect.parent_seen && !mailbox.connected && !property_calls && foreign_calls==1);
    /* A callback may be delivered synchronously inside the real SDK request.
     * It still cannot complete the parent handoff until that request returns. */
    reset();inject_in_request=1;
    assert(device_connect_request()==AUDIO_OK && connect_calls==1 && device_connect.phase==4);
    assert(!device_connect.requesting && mailbox.connected && property_calls==1 && device_connect.parent_seen && !foreign_calls);
    assert(device_connect_parent(17,&mailbox.peer)==AUDIO_OK);
    reset();inject_in_request=1;connect_result=43;
    assert(device_connect_request()==AUDIO_E_DATA && !device_connect.requesting && device_connect.phase==5);
    assert(mailbox.connected && property_calls==1 && device_connect.parent_seen);
    assert(device_connect_parent(17,&mailbox.peer)==AUDIO_E_STALE && !device_connect.parent_reported);
    reset();inject_in_request=2;
    assert(device_connect_request()==AUDIO_OK && !device_connect.requesting && device_connect.phase==4);
    assert(!mailbox.connected && mailbox.down && device_connect.parent_down);
    assert(device_connect_parent(17,&model.address)==AUDIO_E_STALE);
    reset();connect_result=43;
    assert(device_connect_request()==AUDIO_E_DATA);
    connection(17,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    assert(device_connect.error==AUDIO_E_STATE && !device_connect.parent_seen && !mailbox.connected && !property_calls && foreign_calls==1);
    reset();assert(device_connect_request()==AUDIO_OK && device_connect.phase==4 && pcm_watch &&
        select_calls==1 && param_calls==1 && watch_calls==1 && connect_calls==1 && !mailbox.connected);
    assert(device_connect_request()==AUDIO_E_STATE && connect_calls==1);
    connection(17,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    assert(mailbox.connected && mailbox.conn_id==17 && property_calls==1 && !foreign_calls);
    assert(device_connect_parent(17,&mailbox.peer)==AUDIO_OK && device_connect.parent_reported);
    unsigned before=prints;assert(device_connect_parent(17,&mailbox.peer)==AUDIO_OK && prints==before);
    connection(18,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    assert(device_connect.error==AUDIO_E_STALE && mailbox.conn_id==17 && foreign_calls==1 && property_calls==1);
    reset();selected_result=AUDIO_E_UNSUPPORTED;
    assert(device_connect_request()==AUDIO_E_UNSUPPORTED && !param_calls && !watch_calls && !connect_calls);
    reset();model.generation=6;
    assert(device_connect_request()==AUDIO_E_STALE && !device_connect.phase && !param_calls);
    reset();parameter_result=42;
    assert(device_connect_request()==AUDIO_E_DATA && device_connect.parameter_status==42 && !watch_calls && !connect_calls);
    reset();watched_result=AUDIO_E_BUSY;
    assert(device_connect_request()==AUDIO_E_BUSY && device_connect.phase==2 && !connect_calls);
    irq=1;assert(device_connect_request()==AUDIO_E_CONTEXT && param_calls==1 && watch_calls==1);irq=0;
    watched_result=AUDIO_OK;assert(device_connect_request()==AUDIO_OK && select_calls==1 && param_calls==1 && watch_calls==2 && connect_calls==1);
    reset();validated_result=AUDIO_E_STALE;
    assert(device_connect_request()==AUDIO_E_STALE && pcm_watch && !connect_calls); /* borrowed watch retained */
    reset();validation_delay=1998000; /* exact ingress TTL crossed during validation */
    assert(device_connect_request()==AUDIO_E_STALE && pcm_watch && device_connect.phase==3 && !connect_calls);
    reset();model.response_us=997999;validation_delay=1997999;
    assert(device_connect_request()==AUDIO_E_STALE && pcm_watch && !connect_calls);
    reset();model.selected_us=1000001;
    assert(device_connect_request()==AUDIO_E_STALE && pcm_watch && !connect_calls);
    reset();connect_result=43;
    assert(device_connect_request()==AUDIO_E_DATA && device_connect.phase==5 && pcm_watch && connect_calls==1 && !mailbox.connected);
    assert(device_connect_request()==AUDIO_E_STATE && connect_calls==1);
    reset();assert(device_connect_request()==AUDIO_OK);
    sle_addr_t other=model.address;other.addr[5]^=1;
    connection(18,&other,SLE_ACB_STATE_CONNECTED,0,0);
    assert(!mailbox.connected && foreign_calls==1 && !property_calls);
    connection(17,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    connection(18,&model.address,SLE_ACB_STATE_DISCONNECTED,0,0);
    assert(device_connect.error==AUDIO_E_STALE && mailbox.connected && mailbox.conn_id==17);
    reset();assert(device_connect_request()==AUDIO_OK);
    connection(17,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    connection(17,&model.address,SLE_ACB_STATE_DISCONNECTED,0,0);
    assert(!mailbox.connected && mailbox.down && device_connect.parent_down);
    connection(17,&model.address,SLE_ACB_STATE_CONNECTED,0,0);
    assert(device_connect.error==AUDIO_E_STALE && !mailbox.connected);
    puts("Candidate control MODEL PASS: real helper/callback, one request and immutable peer; no full control poll/radio/SSAP/PCM acceptance");return 0;
}
/* ASan retains global callback tables. These other stages are intentionally
 * outside this helper/callback test; any execution is a test failure. */
void audio_service_session_parent_notify(uint16_t a,errcode_t b,const sle_connection_param_update_evt_t *c)
{(void)a;(void)b;(void)c;assert(0);}
void audio_service_session_parent_cancel(void){assert(0);}
void audio_service_properties_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
void audio_service_catalog_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
void audio_service_properties_discovered(uint8_t a,uint16_t b,ssapc_find_structure_result_t *c,errcode_t d)
{(void)a;(void)b;(void)c;(void)d;assert(0);}
audio_result ws63_host_stack_checkpoint(unsigned a,unsigned b)
{(void)a;(void)b;assert(0);return AUDIO_E_STATE;}
errcode_t sle_disconnect_remote_device(const sle_addr_t *a){(void)a;assert(0);return 1;}
uint8_t audio_service_session_access(uint16_t a){(void)a;assert(0);return 0;}
uint8_t audio_service_session_method(uint16_t a,int b,const uint8_t *c,uint16_t d,uint8_t *e,uint16_t *f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);return 0;}
void audio_service_session_complete(uint32_t a,uint16_t b,audio_result c,uint8_t d,const uint8_t *e,uint16_t f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);}
