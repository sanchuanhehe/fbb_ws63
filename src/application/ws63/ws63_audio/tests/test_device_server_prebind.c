/* Actual known-peer no-parent branch with the real property/cache owner.
 * The platform and native queues are modeled; no fake DISCONNECTED. */
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#define WS63_AUDIO_CONTROL_NODE 2
#define WS63_AUDIO_PCM_SESSION 1
#define WS63_AUDIO_SERVICE_CHANNEL 1
#define WS63_AUDIO_SERVICE_DB 1
#define WS63_AUDIO_PEER_DISCOVERY 1
#define WS63_AUDIO_DEVICE_DISCOVERY 1
#define WS63_AUDIO_DEVICE_SERVER 1
#define WS63_AUDIO_QUERY_RESPONDER 1
#define WS63_AUDIO_QUERY_NATIVE_AUTH 1
#define WS63_AUDIO_QUERY_SOURCE_CONFIG 1
#define WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU 1
#define WS63_AUDIO_PARENT_AUTH 1
#define WS63_AUDIO_PARENT_FRESH_PAIR 1
#ifdef __clang__
#pragma clang diagnostic push
#pragma clang diagnostic warning "-Wunknown-attributes"
#endif
#include "../app/audio_control.c"
#ifdef __clang__
#pragma clang diagnostic pop
#endif

static unsigned irq,depth,retired,prebind,partial,late,pending;
static audio_result radio_q,stop_q,conn_q,peer_q,owner_q,rx_q,watch_q,final_q;
static audio_result locked_conn,locked_peer,locked_owner,locked_radio,locked_watch;
unsigned osal_irq_lock(void){return depth++;}
void osal_irq_restore(unsigned key){assert(depth==key+1);depth=key;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return 15;}
uint64_t uapi_tcxo_get_us(void){return 1000000;}
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);
    if(strstr(fmt," PREBIND_RETIRED "))++prebind;
    if(strstr(fmt," PARTIAL_CONTROL_RETIRED ")) {
        char text[160];va_list ap;va_start(ap,fmt);
        int n=vsnprintf(text,sizeof(text),fmt,ap);va_end(ap);
        assert(n>0 && (size_t)n<sizeof(text));
        assert(strstr(text,"generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0"));++partial;
    }
    return 0;
}
audio_result ws63_device_discovery_begin_server(uint32_t gen,uint16_t interval,uint16_t timeout,
    sle_announce_gt_role_t role,const sle_addr_t *addr)
{
    (void)interval;(void)timeout;(void)role;
    assert(addr && gen==1 && pcm_watch && !irq && !depth);return AUDIO_OK;
}
audio_result ws63_native_ssap_watch_peer(const uint8_t peer[6],uint32_t gen)
{assert(peer==pcm_peer && gen==1 && !pcm_watch);return AUDIO_OK;}
audio_result ws63_device_discovery_server_radio_retired(uint32_t gen)
{assert(gen==1);return irq?AUDIO_E_CONTEXT:(depth?locked_radio:radio_q);}
audio_result ws63_device_discovery_server_stopped(uint32_t gen)
{assert(gen==1);return stop_q;}
int ws63_device_discovery_parent_admit(uint32_t gen){assert(depth && gen==1);return 1;}
void ws63_device_discovery_connection_seen(void){assert(0);}
void ws63_native_work_notify_control(void){assert(!depth);}
audio_result ws63_native_connection_quiescent(void){return depth?locked_conn:conn_q;}
audio_result ws63_native_hci_owner_quiescent(void)
{
    /* A real conn 0 arriving after property retirement but before the
     * final owner check must still hold the watch. */
    if(!depth && late) {
        late=0;sle_addr_t addr={0};memcpy(addr.addr,pcm_peer,6);
        connection(0,&addr,SLE_ACB_STATE_CONNECTED,0,0);
    }
    return depth?locked_owner:owner_q;
}
audio_result ws63_native_ssap_watch_status(const uint8_t peer[6],uint32_t gen)
{assert(depth && !irq && gen==1 && peer==pcm_peer && pcm_watch);return locked_watch;}
audio_result ws63_native_hci_rx_all_quiescent(void){return rx_q;}
audio_result ws63_native_llcp_peer_quiescent(const uint8_t peer[6],uint32_t gen)
{assert(peer==pcm_peer && gen==1);return depth?locked_peer:peer_q;}
audio_result ws63_native_ssap_watch_quiescent(const uint8_t peer[6],uint32_t gen)
{
    assert(peer==pcm_peer && gen==1 && pcm_watch && !depth && !irq);
    if(pending) {
        pending=0;
        assert(audio_service_properties_post_connection(0,1,gen)==AUDIO_OK);
    }
    return watch_q;
}
audio_result ws63_native_ssap_watch_retire(const uint8_t peer[6],uint32_t gen)
{
    assert(depth && !irq && gen==1 && peer==pcm_peer && pcm_watch && !retired);
    assert(!mailbox.connected && !mailbox.down && !device_server.seen);
    if(final_q==AUDIO_OK)++retired;
    return final_q;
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
audio_result audio_service_session_parent_retire(uint32_t g){(void)g;assert(0);return AUDIO_E_STATE;}
/* Sanitizers retain unrelated static callback tables. */
audio_result ws63_parent_auth_cancel(ws63_parent_auth *owner){(void)owner;assert(0);return AUDIO_E_STATE;}
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t gen){(void)acb;(void)gen;assert(0);return 0;}
unsigned gle_sm_link_is_authenticated(uint16_t acb){(void)acb;assert(0);return 0;}
unsigned gle_sm_link_is_encrypted(uint16_t acb){(void)acb;assert(0);return 0;}
void ws63_parent_auth_notify(ws63_parent_auth *a,uint16_t b,const sle_addr_t *c,errcode_t d,const sle_auth_info_evt_t *e)
{(void)a;(void)b;(void)c;(void)d;(void)e;assert(0);}
void ws63_parent_auth_pair_notify(ws63_parent_auth *a,uint16_t b,const sle_addr_t *c,errcode_t d)
{(void)a;(void)b;(void)c;(void)d;assert(0);}
void ws63_parent_unpair_notify(ws63_parent_unpair *a,const sle_addr_t *b,errcode_t c)
{(void)a;(void)b;(void)c;assert(0);}
void audio_service_session_parent_notify(uint16_t a,errcode_t b,const sle_connection_param_update_evt_t *c)
{(void)a;(void)b;(void)c;assert(0);}
void audio_service_session_parent_cancel(void){assert(0);}
void audio_service_catalog_service(const ssapc_find_service_result_t *a,errcode_t b)
{(void)a;(void)b;assert(0);}
audio_result ws63_host_stack_checkpoint(unsigned a,unsigned b)
{(void)a;(void)b;assert(0);return AUDIO_E_STATE;}
errcode_t sle_disconnect_remote_device(const sle_addr_t *a){(void)a;assert(0);return 1;}
uint8_t audio_service_session_access(uint16_t a){(void)a;assert(0);return 0;}
uint8_t audio_service_session_method(uint16_t a,int b,const uint8_t *c,uint16_t d,uint8_t *e,uint16_t *f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);return 0;}
void audio_service_session_complete(uint32_t a,uint16_t b,audio_result c,uint8_t d,const uint8_t *e,uint16_t f)
{(void)a;(void)b;(void)c;(void)d;(void)e;(void)f;assert(0);}

static void held(void)
{
    device_server_poll_unused_watch();
    assert(pcm_watch && !fault_control_retired && !depth && !retired && !prebind && !partial);
}
int main(int argc,char **argv)
{
    assert(argc==2 && generation==1 && !mailbox.conn_id && native_acb==UINT16_MAX);
    parent_unpair.state=2;
    assert(device_server_begin()==AUDIO_OK);
    stage=99;
    /* BSS ID 0 is a valid connection number and cannot retire this watch. */
    assert(audio_service_properties_retire_unbound(0,generation,pcm_peer)==AUDIO_E_STALE);
    if(!strcmp(argv[1],"late")) {late=1;held();assert(device_server.seen && mailbox.connected && !mailbox.conn_id);held();return 0;}
    if(!strcmp(argv[1],"pending")) {pending=1;held();assert(!pending);held();return 0;}
    if(!strcmp(argv[1],"connection")) {
        sle_addr_t addr={0};memcpy(addr.addr,pcm_peer,6);
        assert(device_server_connection(0,&addr,SLE_ACB_STATE_CONNECTED,0));
        assert(device_server.seen && !device_server.parent);held();return 0;
    }
    assert(!strcmp(argv[1],"clean"));
    irq=1;held();irq=0;
    parent_auth.state=WS63_AUTH_WAITING;held();parent_auth.state=WS63_AUTH_IDLE;
    parent_unpair.state=1;held();parent_unpair.state=2;
    responder_mtu.events=1;held();responder_mtu.events=0;
    responder.queries=1;held();responder.queries=0;
    device_server_reject.seen=1;held();device_server_reject.seen=0;
    mailbox.down=1;held();mailbox.down=0;
    native_acb=0;held();native_acb=UINT16_MAX;
    bound=1;held();bound=0;
    attempt_acquired=ACQUIRED_LLCP;held();attempt_acquired=0;
    property_connection_error=AUDIO_E_RESOURCE;held();property_connection_error=0;
    audio_result *gates[]={&radio_q,&stop_q,&conn_q,&peer_q,&watch_q,&owner_q,&rx_q,
        &locked_radio,&locked_watch,&locked_conn,&locked_owner,&locked_peer,&final_q};
    for(unsigned i=0;i<sizeof(gates)/sizeof(*gates);++i) {
        *gates[i]=AUDIO_E_BUSY;held();*gates[i]=AUDIO_OK;
    }
    device_server_poll_unused_watch();
    assert(!depth && !pcm_watch && fault_control_retired && retired==1 && prebind==1 && partial==1);
    assert(!mailbox.conn_id && !mailbox.connected && !mailbox.down && !device_server.seen);
    device_server_poll_unused_watch();
    assert(retired==1 && prebind==1 && partial==1);
    return 0;
}
