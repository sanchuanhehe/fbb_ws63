/* Actual known-peer server helper/callback; radio/native SSAP/full poll remain
 * modeled. No claim of authentication, arbitrary incoming peer or PCM. */
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#define WS63_AUDIO_CONTROL_NODE 2
#define WS63_AUDIO_PCM_SESSION 1
#define WS63_AUDIO_SERVICE_PROPERTIES 1
#define WS63_AUDIO_SERVICE_CONFIG 1
#define WS63_AUDIO_SERVICE_CHANNEL 1
#define WS63_AUDIO_SERVICE_DB 1
#define WS63_AUDIO_PEER_DISCOVERY 1
#define WS63_AUDIO_DEVICE_DISCOVERY 1
#define WS63_AUDIO_DEVICE_SERVER 1
#include "../app/audio_control.c"
static unsigned irq,locks,watch_calls,begin_calls,foreign_calls,property_calls,prints,wakes,radio_reports;
static int admitted;
static uint64_t clock_us=1000000;
static audio_result watched_result,begin_result,quiet_result;
static char reject_log[384];
unsigned osal_irq_lock(void){return locks++;}
void osal_irq_restore(unsigned key){assert(locks==key+1);locks=key;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return 15;}
uint64_t uapi_tcxo_get_us(void){return clock_us;}
int osal_printk(const char *format,...)
{
    assert(!irq && !locks);++prints;
    if(strstr(format,"DEVICE_SERVER_REJECT")) {
        va_list args;va_start(args,format);
        int n=vsnprintf(reject_log,sizeof(reject_log),format,args);va_end(args);
        assert(n>=0 && (size_t)n<sizeof(reject_log));
    }
    return 0;
}
void ws63_native_work_notify_control(void){assert(!locks);++wakes;}
void ws63_device_discovery_report(void){assert(!irq && !locks);++radio_reports;}
void ws63_device_discovery_connection_seen(void){assert(!locks);++foreign_calls;}
int ws63_device_discovery_parent_admit(uint32_t gen){assert(gen==generation && locks);return admitted;}
audio_result ws63_device_discovery_server_radio_retired(uint32_t gen)
{assert(gen==generation && !locks);return quiet_result;}
audio_result ws63_device_discovery_server_stopped(uint32_t gen)
{assert(gen==generation);return quiet_result;}
audio_result ws63_device_discovery_server_quiet(uint32_t gen)
{assert(gen==generation && locks);return irq?AUDIO_E_CONTEXT:quiet_result;}
audio_result ws63_device_discovery_begin_server(uint32_t gen,uint16_t interval,uint16_t timeout,
    sle_announce_gt_role_t role,const sle_addr_t *local_addr)
{
    assert(!irq && !locks && pcm_watch && watch_calls && gen==7 && interval==80 && timeout==500);
    assert(role==audio_control_announce_role() && local_addr==&control_local_address);
    ++begin_calls;return begin_result;
}
audio_result ws63_native_ssap_watch_peer(const uint8_t peer[6],uint32_t gen)
{assert(!irq && !locks && gen==generation && !memcmp(peer,pcm_peer,6));++watch_calls;return watched_result;}
audio_result audio_service_properties_post_connection(uint16_t id,int connected,uint32_t gen)
{assert(!locks && id==17 && gen==generation && (connected==0 || connected==1));++property_calls;return AUDIO_OK;}
static void reset(void)
{
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    memset(&responder_mtu,0,sizeof(responder_mtu));
#endif
    memset(&device_server,0,sizeof(device_server));memset(&mailbox,0,sizeof(mailbox));
    memset(&device_server_reject,0,sizeof(device_server_reject));reject_log[0]='\0';
    native_acb=UINT16_MAX;fault_control_retired=0;stage=bound=attempt_acquired=pcm_attached=0;pcm_watch=0;generation=7;clock_us=1000000;irq=locks=watch_calls=begin_calls=foreign_calls=property_calls=prints=wakes=radio_reports=0;
    watched_result=begin_result=AUDIO_OK;quiet_result=AUDIO_E_BUSY;admitted=0;
}
static sle_addr_t peer(void){sle_addr_t p={.type=0};memcpy(p.addr,pcm_peer,6);return p;}
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
static int parent_live;
static unsigned link_auth, link_encryption, security_checks;
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t gen)
{ assert(locks && acb==3 && gen==generation);return parent_live; }
unsigned gle_sm_link_is_authenticated(uint16_t acb)
{ assert(locks && parent_live && acb==3);++security_checks;return link_auth; }
unsigned gle_sm_link_is_encrypted(uint16_t acb)
{ assert(locks && parent_live && link_auth && acb==3);++security_checks;return link_encryption; }
static void exercise_source_security(void)
{
    reset();
    native_acb=3;
    stage=16;
    assert(!query_source_authorized() && !security_checks);
    device_server.seen=mailbox.connected=1;
    device_server.parent=mailbox.conn_id=17;
    assert(!query_source_authorized() && !security_checks);
    parent_live=1;
    assert(!query_source_authorized() && security_checks==1);
    link_auth=1;
    assert(!query_source_authorized() && security_checks==3);
    link_encryption=1;
    assert(query_source_authorized() && security_checks==5);
    irq=1;
    assert(!query_source_authorized() && security_checks==5);
    irq=0;
    device_server.down=1;
    assert(!query_source_authorized() && security_checks==5);
    device_server.down=0;
    mailbox.conn_id=18;
    assert(!query_source_authorized() && security_checks==5);
    reset();
}
#endif
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
static void exercise_server_mtu(void)
{
    sle_addr_t remote=peer();
    ssap_exchange_info_t params={.mtu_size=251,.version=0x0101};
    reset();assert(device_server_begin()==AUDIO_OK);
    irq=1;
    server_info(0,17,&params,0); /* no accepted parent */
    admitted=1;stage=14;connection(17,&remote,SLE_ACB_STATE_CONNECTED,0,0);
    server_info(1,17,&params,0);server_info(0,18,&params,0);
    assert(!responder_mtu.events && responder_mtu.foreign==3);
    irq=0;mailbox.info=1;mailbox.mtu=251;mailbox.info_status=0; /* client mailbox cannot open gate */
    assert(query_responder_mtu_result(17,generation)==AUDIO_E_BUSY);
    unsigned before=prints;
    irq=1;server_info(0,17,&params,0);server_info(0,17,&params,0);irq=0;
    params.mtu_size=0; /* SDK may reuse its buffer before stage 5 */
    assert(prints==before && responder_mtu.events==2 && responder_mtu.mtu==251 && !responder_mtu.conflict);
    assert(query_responder_mtu_result(17,generation)==AUDIO_OK);
    assert(query_responder_mtu_result(17,generation+1)==AUDIO_E_STALE);
    assert(query_responder_mtu_result(18,generation)==AUDIO_E_STALE);
    params.mtu_size=250;server_info(0,17,&params,0);
    assert(responder_mtu.conflict && query_responder_mtu_result(17,generation)==AUDIO_E_DATA);
    connection(17,&remote,SLE_ACB_STATE_DISCONNECTED,0,28);server_info(0,17,&params,0);
    assert(responder_mtu.foreign==4 && responder_mtu.events==3);

    for(unsigned n=0;n<3;n++) {
        reset();assert(device_server_begin()==AUDIO_OK);admitted=1;
        connection(17,&remote,SLE_ACB_STATE_CONNECTED,0,0);
        params.mtu_size=n==1?0x100fb:251;
        server_info(0,17,n==2?NULL:&params,n==0?2:0);
        assert(query_responder_mtu_result(17,generation)==AUDIO_E_DATA);
        assert(responder_mtu.status==(n==0?2u:0u) && responder_mtu.present==(n!=2));
    }
}
#endif
int main(void)
{
#ifdef WS63_AUDIO_QUERY_RESPONDER_PASSIVE_MTU
    exercise_server_mtu();
#endif
    reset();watched_result=AUDIO_E_BUSY;
    assert(device_server_begin()==AUDIO_E_BUSY && !begin_calls && !pcm_watch);
    watched_result=AUDIO_OK;assert(device_server_begin()==AUDIO_OK && pcm_watch && begin_calls==1);
    assert(device_server_begin()==AUDIO_E_STATE && begin_calls==1 && watch_calls==2);
    sle_addr_t p=peer();
    connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);
    assert(device_server.error==AUDIO_E_STATE && !device_server.seen && !mailbox.connected && !property_calls && foreign_calls==1);
    reset();begin_result=AUDIO_E_DATA;
    assert(device_server_begin()==AUDIO_E_DATA && pcm_watch && !device_server.phase); /* never erase borrowed watch */
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();
    assert(device_server_handoff()==AUDIO_E_BUSY);
    unsigned before=prints;irq=1;connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);irq=0;
    assert(mailbox.connected && device_server.seen && property_calls==1 && prints==before && !foreign_calls && wakes==1);
    assert(device_server_handoff()==AUDIO_E_BUSY && device_server.phase==1);
    quiet_result=AUDIO_OK;assert(device_server_handoff()==AUDIO_OK && device_server.phase==2 && prints==before);
    assert(device_server_handoff()==AUDIO_OK && prints==before);
    stage=4;device_server_report();assert(prints==before && !radio_reports);
    stage=99;device_server_report();assert(prints==before && !radio_reports);
    stage=98;device_server_report();assert(prints==before && !radio_reports); /* watch still owned */
    pcm_watch=0;device_server_report();assert(prints==before && !radio_reports); /* parent still live */
    mailbox.connected=0;mailbox.down=1;irq=1;device_server_report();irq=0;assert(prints==before && !radio_reports);
    device_server_report();assert(prints==before+1 && radio_reports==1 && device_server.reported);
    device_server_report();assert(prints==before+1 && radio_reports==2);
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();
    connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);quiet_result=AUDIO_OK;assert(device_server_handoff()==AUDIO_OK);
    connection(18,&p,SLE_ACB_STATE_CONNECTED,0,0);
    assert(device_server.error==AUDIO_E_STALE && mailbox.conn_id==17 && property_calls==1 && foreign_calls==1);
    /* Fault does not swallow the real owner's disconnect cleanup. */
    connection(17,&p,SLE_ACB_STATE_DISCONNECTED,0,0);
    assert(mailbox.down && !mailbox.connected && device_server.down && property_calls==2);
    assert(device_server_handoff()==AUDIO_E_STALE);
    connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);assert(!mailbox.connected && property_calls==2);
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();
    connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);
    connection(17,&p,SLE_ACB_STATE_DISCONNECTED,0,0);quiet_result=AUDIO_OK;
    assert(device_server_handoff()==AUDIO_E_STALE && device_server.phase==1);
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();p.addr[5]^=1;
    irq=1;before=prints;
    connection(18,&p,SLE_ACB_STATE_CONNECTED,0,17);
    assert(!mailbox.connected && !property_calls && foreign_calls==1 && device_server.error==AUDIO_E_STATE);
    assert(device_server_reject.seen && !device_server_reject.matches && !device_server_reject.radio_checked);
    assert(!memcmp(device_server_reject.address,p.addr,6) && device_server_reject.generation==7);
    assert(device_server_reject.id==18 && device_server_reject.link_reason==17 && device_server_reject.present);
    char copied[32];
    snprintf(copied,sizeof(copied),"address=%02x%02x%02x%02x%02x%02x",p.addr[0],p.addr[1],p.addr[2],p.addr[3],p.addr[4],p.addr[5]);
    memset(p.addr,0,6);connection(23,&p,SLE_ACB_STATE_CONNECTED,0,5);
    stage=99;device_server_rejection_report();assert(prints==before && !device_server_reject.reported);
    irq=0;stage=14;device_server_rejection_report();assert(prints==before);
    stage=99;device_server_rejection_report();device_server_rejection_report();
    assert(prints==before+1 && strstr(reject_log,copied) && strstr(reject_log,"id=18 addr_present=1 type=0"));
    assert(strstr(reject_log,"address_matches=0") && strstr(reject_log,"radio_checked=0") && strstr(reject_log,"link_reason=17"));
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();p.type=1;
    connection(18,&p,SLE_ACB_STATE_CONNECTED,0,0);
    assert(!mailbox.connected && !property_calls && foreign_calls==1);
    assert(device_server_reject.matches && device_server_reject.type==1 && !device_server_reject.radio_checked);
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;
    connection(18,NULL,SLE_ACB_STATE_CONNECTED,0,0);
    assert(device_server_reject.seen && !device_server_reject.present && !mailbox.connected && !property_calls);
    sle_addr_t fixture={.type=0,.addr={2,0x63,0,0,0,1}};
    if(memcmp(fixture.addr,pcm_peer,sizeof(fixture.addr))) {
        reset();assert(device_server_begin()==AUDIO_OK);admitted=1;
        connection(18,&fixture,SLE_ACB_STATE_CONNECTED,0,0);
        assert(!mailbox.connected && !property_calls && foreign_calls==1);
    }
    reset();assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();
    connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);quiet_result=AUDIO_E_TIMEOUT;
    assert(device_server_handoff()==AUDIO_E_TIMEOUT && pcm_watch && device_server.phase==1);
    reset();assert(device_server_begin()==AUDIO_OK);stage=99;
    assert(device_server_unused_watch_ready()==AUDIO_E_BUSY);quiet_result=AUDIO_OK;
    assert(device_server_unused_watch_ready()==AUDIO_OK);
    mailbox.connected=1;assert(device_server_unused_watch_ready()==AUDIO_E_STATE);mailbox.connected=0;
    device_server.seen=1;assert(device_server_unused_watch_ready()==AUDIO_E_STATE);device_server.seen=0;
    attempt_acquired=ACQUIRED_SSAP;assert(device_server_unused_watch_ready()==AUDIO_E_STATE);attempt_acquired=0;
    bound=1;assert(device_server_unused_watch_ready()==AUDIO_E_STATE);bound=0;
    stage=14;assert(device_server_unused_watch_ready()==AUDIO_E_STATE);stage=99;
    mailbox.down=1;assert(device_server_unused_watch_ready()==AUDIO_E_STATE);mailbox.down=0;
    quiet_result=AUDIO_E_CONTEXT;assert(device_server_unused_watch_ready()==AUDIO_E_CONTEXT);
#ifdef WS63_AUDIO_QUERY_RESPONDER
    reset();memset(&responder,0,sizeof(responder));
    assert(device_server_begin()==AUDIO_OK);admitted=1;p=peer();
    connection(17,&p,SLE_ACB_STATE_CONNECTED,0,0);
    sle_auth_info_evt_t formal={0};sle_addr_t other=p;other.addr[1]^=1;
    query_paired(17,&other,0);query_authenticated(18,&p,0,&formal);
    assert(responder.foreign==2 && !responder.paired && !responder.authenticated);
    query_paired(17,&p,3);query_authenticated(17,&p,4,NULL);
    assert(responder.pair_status==3 && responder.auth_status==4 && !responder.auth_info);
    query_authenticated(17,&p,0,&formal);
    assert(responder.authenticated==2 && responder.auth_info && !responder.auth_status);
    uint8_t primary[]={4,0x11,1,0,255,255}; /* fifth FangGe round: mixed scope */
    ws63_query_responder_ingress(generation-1,3,primary,sizeof(primary));
    ws63_query_responder_ingress(generation,3,primary,2);
    assert(!responder.queries && responder.invalid==1);
    ws63_query_responder_ingress(generation,3,primary,sizeof(primary));
    ws63_query_responder_ingress(generation,4,primary,sizeof(primary));
    assert(responder.invalid==2 && responder.queries==1 && responder.first==1 && responder.last==65535);
    assert(responder.first_control==0x11 && responder.lcid==3);
    for(unsigned scope=0;scope<3;scope++)for(unsigned mode=0;mode<2;mode++) {
        primary[1]=(uint8_t)(1u|(scope<<3)|(mode<<5));
        ws63_query_responder_ingress(generation,3,primary,sizeof(primary));
    }
    const uint8_t ignored[]={2,3,4,0x13}; /* other structure types */
    for(unsigned i=0;i<sizeof(ignored);i++) {
        primary[1]=ignored[i];ws63_query_responder_ingress(generation,3,primary,sizeof(primary));
    }
    const uint8_t reserved[]={0x19,0x39,0x41,0x81};
    for(unsigned i=0;i<sizeof(reserved);i++) {
        primary[1]=reserved[i];ws63_query_responder_ingress(generation,3,primary,sizeof(primary));
    }
    assert(responder.queries==7 && responder.invalid==6 && responder.first_control==0x11);
    deadline=15000;
    assert(query_responder_wait(0,1,14999)==AUDIO_E_BUSY);
    assert(query_responder_wait(0,1,15000)==AUDIO_E_TIMEOUT);
    assert(query_responder_wait(1,0,15000)==AUDIO_OK);
    stage=16;query_responder_report();assert(!responder.reported);
    connection(17,&p,SLE_ACB_STATE_DISCONNECTED,0,16);
    query_paired(17,&p,0);assert(responder.foreign==3 && responder.paired==1);
    stage=98;query_responder_report();assert(responder.reported && responder.disconnect_reason==16);
#endif
#ifdef WS63_AUDIO_QUERY_SOURCE_CONFIG
    exercise_source_security();
#endif
    puts("Known-peer server MODEL PASS: actual helper/callback; no full poll/radio/SSAP/PCM acceptance");return 0;
}
#include "native_stubs/audio_control_unreached.h"
