/* Real production control entry/stop/recovery functions, native boundaries
 * modeled. No radio, native cancellation or PCM hardware acceptance. */
#include <assert.h>
#include <stdio.h>
#define WS63_AUDIO_CONTROL_NODE 1
#define WS63_AUDIO_PCM_SESSION 1
#define WS63_AUDIO_PCM_RECOVERY 1
#define WS63_AUDIO_SERVICE_DB 1
#define WS63_AUDIO_SERVICE_PROPERTIES 1
#define WS63_AUDIO_SERVICE_CONFIG 1
#define WS63_AUDIO_SERVICE_CHANNEL 1
#include "../app/audio_control.c"

static unsigned irq,depth,wakes,registrations,fail_registration,inject_stop,inject_connected,quiet_calls;
static uint64_t clock_us=1000000;
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned key) { assert(depth==key+1);depth=key; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return 15; }
int osal_printk(const char *format,...) { (void)format;return 0; }
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
void ws63_native_work_notify_control(void) { assert(!depth && !irq);++wakes; }
static errcode_t registration(void)
{
    assert(!depth && !control_initialized);
    assert(ws63_audio_control_request_stop()==AUDIO_E_STATE);
    assert(!stop_requested && !wakes);
    ++registrations;return registrations==fail_registration?1u:0u;
}
errcode_t sle_announce_seek_register_callbacks(sle_announce_seek_callbacks_t *p)
{ assert(p && p->sle_enable_cb==enabled);return registration(); }
errcode_t sle_connection_register_callbacks(sle_connection_callbacks_t *p)
{ assert(p && p->connect_state_changed_cb==connection);return registration(); }
errcode_t ssapc_register_callbacks(ssapc_callbacks_t *p)
{ assert(p && p->exchange_info_cb==info);return registration(); }
errcode_t ssaps_register_callbacks(ssaps_callbacks_t *p)
{ assert(p && p->mtu_changed_cb==server_info);return registration(); }
errcode_t enable_sle(void) { return registration(); }
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{ assert(phase==7 && point==0);return AUDIO_OK; }
audio_result ws63_native_connection_quiescent(void)
{
    assert(!depth);++quiet_calls;
    if(inject_stop) { inject_stop=0;assert(ws63_audio_control_request_stop()==AUDIO_OK); }
    if(inject_connected) {
        inject_connected=0;
        sle_addr_t peer={.type=0,.addr={2,0x63,0,0,0,2}};
        connection(7,&peer,SLE_ACB_STATE_CONNECTED,0,0);
    }
    return AUDIO_OK;
}
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t gen)
{ assert(!depth && acb==1 && gen==5);++quiet_calls;return AUDIO_OK; }
/* Initialization registers these real function pointers; this model never
 * invokes discovery/property traffic. Fail immediately if the boundary moves. */
void audio_service_properties_found(uint8_t a,uint16_t b,ssapc_find_property_result_t *c,errcode_t d)
{ (void)a;(void)b;(void)c;(void)d;assert(0); }
void audio_service_properties_read(uint8_t a,uint16_t b,ssapc_handle_value_t *c,errcode_t d)
{ (void)a;(void)b;(void)c;(void)d;assert(0); }
void audio_service_properties_request(uint8_t a,uint16_t b,ssaps_req_read_cb_t *c,errcode_t d)
{ (void)a;(void)b;(void)c;(void)d;assert(0); }
void audio_service_catalog_started(uint8_t a,uint16_t b,errcode_t c)
{ (void)a;(void)b;(void)c;assert(0); }
audio_result audio_service_properties_post_connection(uint16_t conn,int connected,uint32_t gen)
{ assert(conn==7 && connected && gen==5);return AUDIO_OK; }
void audio_service_properties_service(const ssapc_find_service_result_t *a,errcode_t b)
{ (void)a;(void)b;assert(0); }
void audio_service_catalog_service(const ssapc_find_service_result_t *a,errcode_t b)
{ (void)a;(void)b;assert(0); }
void audio_service_properties_discovered(uint8_t a,uint16_t b,ssapc_find_structure_result_t *c,errcode_t d)
{ (void)a;(void)b;(void)c;(void)d;assert(0); }
uint8_t audio_service_session_access(uint16_t h)
{ (void)h;assert(0);return 0; }
uint8_t audio_service_session_method(uint16_t h,int command,const uint8_t *p,uint16_t n,uint8_t *r,uint16_t *length)
{ (void)h;(void)command;(void)p;(void)n;(void)r;(void)length;assert(0);return 0; }
void audio_service_session_complete(uint32_t g,uint16_t h,audio_result result,uint8_t error,const uint8_t *p,uint16_t n)
{ (void)g;(void)h;(void)result;(void)error;(void)p;(void)n;assert(0); }

static void reset(void)
{
    assert(!depth);irq=wakes=registrations=fail_registration=0;
    control_initialized=stop_requested=stage=0;stop_requested_us=0;
    reconnect=(audio_reconnect){0};memset(&mailbox,0,sizeof(mailbox));
    clock_us=1000000;inject_stop=inject_connected=quiet_calls=0;
    connection_serial=connection_serial_fault=0;
}
static void prepare_retry(void)
{
    reset();ws63_audio_control_init();assert(control_initialized && stage==1);
    stage=99;endpoint_parked=1;generation=5;native_acb=1;
    mailbox.enable=1;mailbox.down=1;mailbox.conn_id=7;
    reconnect=(audio_reconnect){.phase=AUDIO_RECONNECT_WAIT,.deadline_ms=0};
}
int main(void)
{
    reset();
    assert(ws63_audio_control_request_stop()==AUDIO_E_STATE && !wakes && !stop_requested);
    ws63_audio_control_init();assert(control_initialized && stage==1 && registrations==5);
    assert(reconnect.phase==AUDIO_RECONNECT_IDLE && !stop_requested);
    irq=1;assert(ws63_audio_control_request_stop()==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_audio_control_request_stop()==AUDIO_OK && stop_requested_us==clock_us && wakes==1);
    clock_us+=100;assert(ws63_audio_control_request_stop()==AUDIO_OK && stop_requested_us==1000000 && wakes==2);
    for(unsigned n=1;n<=5;n++) {
        reset();fail_registration=n;ws63_audio_control_init();
        assert(stage==99 && !control_initialized && registrations==n);
        assert(ws63_audio_control_request_stop()==AUDIO_E_STATE && !stop_requested && !wakes);
    }
    prepare_retry();inject_stop=1;recovery_poll();
    assert(stop_requested && reconnect.phase==AUDIO_RECONNECT_CANCELLED && quiet_calls==2);
    assert(generation==5 && stage==99 && mailbox.conn_id==7 && !reconnect.attempts);
    prepare_retry();inject_connected=1;recovery_poll();
    assert(mailbox.connected && generation==5 && stage==99 && !reconnect.attempts);
    prepare_retry();assert(ws63_audio_control_request_stop()==AUDIO_OK);recovery_poll();
    assert(!quiet_calls && generation==5 && reconnect.phase==AUDIO_RECONNECT_CANCELLED);
    prepare_retry();recovery_poll();
    assert(generation==6 && stage==1 && !mailbox.connected && !mailbox.down && !mailbox.conn_id);
    assert(mailbox.enable && reconnect.phase==AUDIO_RECONNECT_CONNECTING && reconnect.attempts==1);
    puts("real control stop/init/retry publication models PASS; RF not tested");return 0;
}
