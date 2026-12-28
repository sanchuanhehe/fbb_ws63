/* Exercise the actual fixed-peer deadline owner and terminal callbacks. All
 * Controller, SSAP and platform operations are host boundaries. */
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#define WS63_AUDIO_PCM_SESSION 1
#define WS63_AUDIO_SERVICE_DB 1
#define WS63_AUDIO_SERVICE_PROPERTIES 1
#define WS63_AUDIO_SERVICE_CONFIG 1
#define WS63_AUDIO_SERVICE_CHANNEL 1
#define WS63_AUDIO_PARENT_AUTH 1
#define WS63_AUDIO_PARENT_FRESH_PAIR 1
#define WS63_AUDIO_PCM_SECURE 1
#define WS63_AUDIO_PCM_BODY_PERIODIC 1
#define WS63_AUDIO_PCM_BODY_TRANSPORT 1
#define WS63_AUDIO_PCM_SERVICE_TIMING 1
#define WS63_AUDIO_PCM_SOURCE_BUDGET 1
#define WS63_AUDIO_PCM_RECEIVE_BUDGET 1
#define WS63_AUDIO_PCM_BODY_PSK4M 1
#define WS63_AUDIO_PCM_BODY_HOST_US 2000
#define WS63_AUDIO_PCM_PSK4M 1
#define WS63_AUDIO_PCM_RELAY_READY_PRIORITY 1
#ifdef __clang__
/* This test reaches the existing GCC-only noclone on parent_auth_retired.
 * Keep the warning visible without changing the production attribute. */
#pragma clang diagnostic push
#pragma clang diagnostic warning "-Wunknown-attributes"
#endif
#include "../app/audio_control.c"
#ifdef __clang__
#pragma clang diagnostic pop
#endif

enum { NODE=WS63_AUDIO_CONTROL_NODE };
static unsigned irq,depth,stops,removes,retired,submitted,quiet_reports,failed,blocked,wakes;
static long current_task=15;
static uint64_t clock_us;
static audio_result conn_q,peer_q,watch_q,hci_q,property_q;
static unsigned inject_late,inline_event,api_error;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned k){assert(depth==k+1);depth=k;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return current_task;}
uint64_t uapi_tcxo_get_us(void){return clock_us;}
void ws63_native_work_notify_control(void){assert(!depth && !irq);++wakes;}
int osal_printk(const char *format,...)
{
    assert(!irq && !depth);
    if(strstr(format," FAIL where="))++failed;
    if(strstr(format," DISCOVERY_CLEANUP ")) {
        va_list args;va_start(args,format);
        unsigned node=va_arg(args,unsigned),gen=va_arg(args,unsigned),phase=va_arg(args,unsigned);
        unsigned status=va_arg(args,unsigned),watch=va_arg(args,unsigned);va_end(args);
        assert(node==NODE && gen==generation && stage==99 && watch==pcm_watch);
        if(phase==FIXED_FAILED){assert(status && mailbox.discovery_phase==FIXED_BLOCKED);++blocked;}
        else if(phase==FIXED_DONE){assert(!status && !watch);++quiet_reports;}
        else assert((phase==FIXED_STOP || phase==FIXED_REMOVE) && watch);
    }
    return 0;
}
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{assert(phase==7 && !point);return AUDIO_OK;}
void audio_service_session_parent_cancel(void){assert(!depth);}
audio_result ws63_parent_auth_cancel(ws63_parent_auth *owner){(void)owner;assert(0);return AUDIO_E_STATE;}
errcode_t sle_disconnect_remote_device(const sle_addr_t *addr){(void)addr;assert(0);return 1;}
audio_result audio_service_properties_post_connection(uint16_t id,int up,uint32_t gen)
{(void)id;(void)up;assert(gen==1);++submitted;return AUDIO_OK;}
static void stop_event(errcode_t rc)
{
#if WS63_AUDIO_CONTROL_NODE == 1
    seek_stopped(rc);
#else
    fixed_announce_stopped(1,rc);
#endif
}
static errcode_t stop_request(void)
{
    assert(!depth && !irq && current_task==parent_unpair.task && ++stops==1 && !removes && pcm_watch);
    if(inline_event)stop_event(0);
    return api_error;
}
errcode_t sle_stop_seek(void){assert(NODE==1);return stop_request();}
errcode_t sle_stop_announce(uint8_t h){assert(NODE==2 && h==1);return stop_request();}
errcode_t sle_remove_announce(uint8_t h)
{
    assert(NODE==2 && h==1 && !depth && !irq && stops==1 && ++removes==1 && pcm_watch);
#if WS63_AUDIO_CONTROL_NODE == 2
    if(inline_event)fixed_announce_removed(1,0);
#endif
    return api_error;
}
audio_result ws63_native_connection_quiescent(void){return conn_q;}
audio_result ws63_native_llcp_peer_quiescent(const uint8_t peer[6],uint32_t gen)
{assert(peer==pcm_peer && gen==1);return peer_q;}
audio_result ws63_native_ssap_watch_quiescent(const uint8_t peer[6],uint32_t gen)
{assert(peer==pcm_peer && gen==1);return watch_q;}
audio_result audio_service_properties_retire_unbound(uint16_t id,uint32_t gen,const uint8_t peer[6])
{
    assert(id==UINT16_MAX && gen==1 && peer==pcm_peer && !depth && pcm_watch);
    if(inject_late)connection(0,NULL,SLE_ACB_STATE_CONNECTED,0,0);
    return property_q;
}
audio_result ws63_native_hci_owner_quiescent(void){return hci_q;}
audio_result ws63_native_hci_rx_all_quiescent(void){return hci_q;}
audio_result ws63_native_ssap_watch_retire(const uint8_t peer[6],uint32_t gen)
{
    assert(depth && !irq && peer==pcm_peer && gen==1 && pcm_watch && !mailbox.connected && !mailbox.down);
    assert(stops==1 && removes==(NODE==2) && mailbox.discovery_phase==FIXED_RETIRING);
    ++retired;return AUDIO_OK;
}
#define ZERO_STATS(fn,type) void fn(type *s){memset(s,0,sizeof(*s));}
ZERO_STATS(ws63_native_ssap_get_stats,ws63_native_ssap_stats)
ZERO_STATS(ws63_native_connection_get_stats,ws63_native_connection_stats)
ZERO_STATS(ws63_native_service_notifications_get_stats,ws63_native_connection_stats)
ZERO_STATS(ws63_native_security_notifications_get_stats,ws63_native_connection_stats)
ZERO_STATS(ws63_native_parameter_notifications_get_stats,ws63_native_connection_stats)
ZERO_STATS(ws63_native_hci_rx_get_stats,ws63_native_hci_rx_stats)
ZERO_STATS(ws63_native_parameter_queue_get_stats,ws63_native_hci_rx_stats)
ZERO_STATS(ws63_native_hci_owner_get_stats,ws63_native_hci_owner_stats)
ZERO_STATS(ws63_native_hci_timer_get_stats,ws63_native_hci_timer_stats)
uint32_t ws63_hci_security_raw(unsigned x){return x;}
uint16_t ws63_hci_security_opcode(unsigned x){return (uint16_t)x;}
/* None of these may run for a never-acquired transport. */
audio_result ws63_native_hci_rx_quiescent(uint16_t a){(void)a;assert(0);return AUDIO_E_STATE;}
audio_result ws63_native_llcp_close(uint16_t a){(void)a;assert(0);return AUDIO_E_STATE;}
#define UNUSED_PAIR(fn) audio_result fn(uint16_t a,uint32_t g){(void)a;(void)g;assert(0);return AUDIO_E_STATE;}
UNUSED_PAIR(audio_service_session_retire_prehost)
UNUSED_PAIR(ws63_native_llcp_quiescent)
UNUSED_PAIR(ws63_native_ssap_quiescent)
UNUSED_PAIR(audio_service_catalog_retire)
audio_result audio_service_properties_retire(uint16_t c,uint16_t id,uint32_t gen)
{(void)c;(void)id;(void)gen;assert(0);return AUDIO_E_STATE;}
audio_result audio_service_session_parent_retire(uint32_t g){(void)g;assert(0);return AUDIO_E_STATE;}
/* Sanitizer builds keep the app's static callback tables reachable. */
void audio_service_session_parent_notify(uint16_t a,errcode_t b,const sle_connection_param_update_evt_t *c)
{(void)a;(void)b;(void)c;assert(0);}
void ws63_parent_auth_notify(ws63_parent_auth *a,uint16_t b,const sle_addr_t *c,errcode_t d,const sle_auth_info_evt_t *e)
{(void)a;(void)b;(void)c;(void)d;(void)e;assert(0);}
void ws63_parent_auth_pair_notify(ws63_parent_auth *a,uint16_t b,const sle_addr_t *c,errcode_t d)
{(void)a;(void)b;(void)c;(void)d;assert(0);}
void ws63_parent_unpair_notify(ws63_parent_unpair *a,const sle_addr_t *b,errcode_t c)
{(void)a;(void)b;(void)c;assert(0);}
void audio_service_properties_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
void audio_service_catalog_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
void audio_service_properties_discovered(uint8_t a,uint16_t b,ssapc_find_structure_result_t *c,errcode_t d)
{(void)a;(void)b;(void)c;(void)d;assert(0);}
uint8_t audio_service_session_access(uint16_t a){(void)a;assert(0);return 0;}
uint8_t audio_service_session_method(uint16_t a,int b,const uint8_t *c,uint16_t d,uint8_t *e,uint16_t *f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);return 0;}
void audio_service_session_complete(uint32_t a,uint16_t b,audio_result c,uint8_t d,const uint8_t *e,uint16_t f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);}
static void prepare(void)
{
    assert(!depth);
    memset(&mailbox,0,sizeof(mailbox));memset(&parent_entry,0,sizeof(parent_entry));
    parent_unpair=(ws63_parent_unpair){.task=15,.state=2};
    clock_us=61001000;deadline=61000;stage=NODE==1?2u:4u;
    generation=1;pcm_watch=1;native_acb=UINT16_MAX;
    fault_control_retired=bound=attempt_acquired=pcm_attached=0;
    stops=removes=retired=quiet_reports=failed=blocked=inject_late=inline_event=api_error=submitted=wakes=0;
    conn_q=peer_q=watch_q=hci_q=property_q=AUDIO_OK;
    fixed_discovery_starting();
    assert(mailbox.discovery_phase==FIXED_STARTING);
#if WS63_AUDIO_CONTROL_NODE == 1
    fixed_seek_enabled(0);
#else
    fixed_announce_enabled(1,0);
#endif
    assert(mailbox.discovery_phase==FIXED_ACTIVE && !wakes);
}
static void expire(void)
{
    assert(now()>deadline);
    fixed_discovery_expired(now());fail("deadline",stage);
    assert(stage==99 && failed==1 && pcm_watch && !stops && !removes);
}
static void off(void)
{
    fixed_discovery_poll();assert(stops==1 && !removes && !retired);
    stop_event(0);
#if WS63_AUDIO_CONTROL_NODE == 2
    fixed_discovery_poll();assert(removes==1 && !retired);
    fixed_announce_removed(1,0);
#endif
}
static void held(void)
{
    fixed_discovery_poll();fixed_discovery_poll();
    assert(stage==99 && pcm_watch && !fault_control_retired && !quiet_reports && !retired && !depth);
}
static void done(void)
{
    fixed_discovery_poll();fixed_discovery_poll();
    assert(stops==1 && removes==(NODE==2) && retired==1 && !pcm_watch && !blocked && !depth);
    assert(stage==99 && failed==1 && fault_control_retired && quiet_reports==1 && !mailbox.down && !submitted);
    assert(wakes==NODE);
}
int main(void)
{
    prepare();expire();off();done();
    prepare();expire();inline_event=1;fixed_discovery_poll();done();
    prepare();expire();api_error=1;inline_event=1;held();assert(stops==1 && blocked==1 && !removes);
    prepare();expire();fixed_discovery_poll();stop_event(1);held();assert(blocked==1 && !removes);
    prepare();expire();fixed_discovery_poll();irq=1;stop_event(0);irq=0;held();assert(!wakes && blocked==1 && !removes);
    prepare();expire();fixed_discovery_poll();clock_us=deadline*1000u;held();stop_event(0);held();assert(blocked==1);
    prepare();expire();fixed_discovery_poll();stop_event(0);stop_event(0);held();assert(!removes);
    prepare();expire();conn_q=AUDIO_E_BUSY;held();assert(!stops);conn_q=AUDIO_OK;off();done();
    prepare();expire();off();hci_q=AUDIO_E_BUSY;held();hci_q=AUDIO_OK;done();
    prepare();expire();off();property_q=AUDIO_E_BUSY;held();property_q=AUDIO_OK;done();
    prepare();expire();off();watch_q=AUDIO_E_BUSY;held();watch_q=AUDIO_OK;done();
    prepare();expire();off();inject_late=1;held();assert(!submitted && blocked==1);
    prepare();expire();connection(1,NULL,SLE_ACB_STATE_CONNECTED,0,0);held();assert(!stops);
    prepare();expire();current_task=31;held();assert(!stops);current_task=15;irq=1;held();irq=0;off();done();
    prepare();expire();peer_q=AUDIO_E_BUSY;held();assert(!stops);
    prepare();expire();watch_q=AUDIO_E_STALE;held();assert(!stops && blocked==1);
    prepare();expire();off();hci_q=AUDIO_E_BUSY;clock_us=deadline*1000u;held();assert(blocked==1);
    prepare();expire();off();generation=2;fixed_discovery_poll();assert(!retired && pcm_watch);
    prepare();stage=NODE==1?4u:2u;expire();held();assert(!stops);
    prepare();mailbox.discovery_phase=FIXED_STARTING;expire();held();assert(!stops);
    prepare();fixed_discovery_starting();expire();held();assert(!stops);
    prepare();attempt_acquired=ACQUIRED_SSAP;expire();held();assert(!stops);
    prepare();parent_unpair.foreign=1;expire();held();assert(!stops);
    prepare();expire();off();sle_addr_t parent={0};memcpy(parent.addr,pcm_peer,6);
    connection(0,&parent,SLE_ACB_STATE_CONNECTED,0,0);held();assert(submitted==1 && mailbox.connected);
#if WS63_AUDIO_CONTROL_NODE == 2
    prepare();fixed_announce_enabled(1,0);expire();held();assert(!stops);
    prepare();fixed_announce_terminal(1);fixed_announce_stopped(1,0);fixed_announce_removed(1,0);
    assert(!wakes && mailbox.discovery_phase==FIXED_DISARMED);
    prepare();expire();fixed_discovery_poll();fixed_announce_terminal(1);stop_event(0);held();assert(!removes);
    prepare();expire();fixed_discovery_poll();fixed_announce_stopped(2,0);held();assert(!removes);
    prepare();expire();fixed_discovery_poll();stop_event(0);fixed_discovery_poll();fixed_announce_removed(1,3);held();
    prepare();expire();fixed_discovery_poll();stop_event(0);fixed_discovery_poll();
    clock_us=deadline*1000u;held();fixed_announce_removed(1,0);held();assert(removes==1 && blocked==1);
    prepare();expire();fixed_discovery_poll();stop_event(0);api_error=1;inline_event=1;held();assert(removes==1);
#else
    prepare();fixed_seek_enabled(0);expire();held();assert(!stops);
    prepare();stage=3;seek_stopped(0);assert(mailbox.seek_stopped==1);expire();held();assert(!stops);
#endif
    printf("fixed discovery timeout node %d passed\n",NODE);
    return 0;
}
