#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#include "../platform/ws63_device_discovery.c"
static uint64_t clock_us=1000;static long tid=15;static unsigned irq,locks,prints,late_lines;
static unsigned configured,start_calls,stop_calls,remove_calls,notifies;static errcode_t configure_error;
static errcode_t start_error;static uint8_t configured_role;
static sle_addr_t configured_address;
void ws63_native_work_notify_control(void){assert(!locks);++notifies;}
unsigned osal_irq_lock(void){return locks++;}
void osal_irq_restore(unsigned k){assert(locks==k+1);locks=k;}
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return tid;}
uint64_t uapi_tcxo_get_us(void){return clock_us;}
int osal_printk(const char *format,...)
{
    assert(!irq && !locks && tid==15 && discovery.owner.phase==AUDIO_DISCOVERY_QUIET);
    if(strstr(format,"LATE_FAULT"))++late_lines;
    ++prints;return 0;
}
errcode_t sle_set_seek_param(sle_seek_param_t *p)
{assert(p->seek_type[0]==SLE_SEEK_ACTIVE && !p->filter_duplicates && !irq);++configured;return configure_error;}
errcode_t sle_set_announce_param(uint8_t h,const sle_announce_param_t *p)
{
    assert(h==1 && p->conn_interval_min==80 && p->conn_supervision_timeout==500 && !irq);
    configured_role=p->announce_gt_role;configured_address=p->own_addr;++configured;return 0;
}
errcode_t sle_set_announce_data(uint8_t h,const sle_announce_data_t *p)
{assert(h==1 && p->announce_data_len==28 && p->seek_rsp_data_len==11);++configured;return configure_error;}
errcode_t sle_start_seek(void){assert(!irq && !locks);++start_calls;return start_error;}
errcode_t sle_stop_seek(void){assert(!irq && !locks);++stop_calls;return 0;}
errcode_t sle_start_announce(uint8_t h){assert(h==1);return sle_start_seek();}
errcode_t sle_stop_announce(uint8_t h){assert(h==1);return sle_stop_seek();}
errcode_t sle_remove_announce(uint8_t h){assert(h==1 && !irq);++remove_calls;return 0;}
static void reset(void)
{
    memset(&discovery,0,sizeof(discovery));clock_us=1000;tid=15;irq=locks=prints=late_lines=0;
    configured=start_calls=stop_calls=remove_calls=notifies=0;configure_error=0;
    start_error=0;configured_role=0;
}
static void scan(void)
{
    reset();assert(ws63_device_discovery_begin(7,1,80,500)==AUDIO_OK);
    assert(configured==1 && !start_calls && !prints);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && start_calls==1 && !discovery.owner.enabled);
    irq=1;seek_on(0);irq=0;assert(!discovery.owner.enabled && !prints && notifies==1);
    clock_us=1010;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && discovery.owner.enabled==1);
    uint8_t a[40],r[40];size_t al,rl;audio_device_stream_types s={1,1,1};
    assert(audio_device_info_encode(&s,(const uint8_t *)"WS63AUDIO",9,a,sizeof(a),&al,r,sizeof(r),&rl)==AUDIO_OK);
    sle_seek_result_info_t result={.event_type=3,.addr={.type=0,.addr={2,3,4,5,6,7}},.rssi=206,.data_length=(uint8_t)al,.data=a};
    irq=1;found(&result);irq=0;memset(a,0,sizeof(a)); /* native borrowed memory expires */
    result.event_type=11;result.data_length=(uint8_t)rl;result.data=r;
    irq=1;found(&result);irq=0;memset(r,0,sizeof(r));
    clock_us=1020;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && !prints);
    assert(discovery.owner.candidates[0].info.services==3 && discovery.owner.candidates[0].info.name_length==9);
    assert(discovery.owner.candidates[0].rssi==-50);
#ifdef WS63_AUDIO_DEVICE_CONNECT
    assert(discovery.owner.candidates[0].announce_us==1010 && discovery.owner.candidates[0].response_us==1010);
#endif
    assert(ws63_device_discovery_begin(8,1,80,500)==AUDIO_E_STATE);
    tid=16;assert(ws63_device_discovery_poll()==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_device_discovery_poll()==AUDIO_E_CONTEXT);irq=0;
    clock_us=3001010;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && stop_calls==1);
    seek_off(0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK && discovery.owner.done_us);
    ws63_device_discovery_report();assert(prints);unsigned before=prints;
    ws63_device_discovery_report();assert(prints==before);
    seek_on(0);clock_us++;assert(ws63_device_discovery_poll()!=AUDIO_OK && late_lines==1);
}
static void announce(void)
{
    reset();assert(ws63_device_discovery_begin(7,2,80,500)==AUDIO_OK && configured==2);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && start_calls==1);
    announce_on(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    clock_us+=6000000;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && stop_calls==1);
    announce_off(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && remove_calls==1);
    assert(!discovery.owner.done_us && !prints);
    announce_removed(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    ws63_device_discovery_report();assert(prints && discovery.owner.removed==1);
    reset();configure_error=42;assert(ws63_device_discovery_begin(7,2,80,500)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_DATA && !start_calls && remove_calls==1);
    announce_removed(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_DATA && discovery.owner.done_us);
}
static void pressure(void)
{
    reset();assert(ws63_device_discovery_begin(7,1,80,500)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);seek_on(0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    uint8_t p[3]={1,1,1};sle_seek_result_info_t v={.event_type=3,.data=p,.data_length=3};
    for(unsigned i=0;i<7;i++)found(&v);
    assert(discovery.used==6 && discovery.report_drops==1);
    seek_off(0);seek_off(0);seek_off(0);assert(discovery.used==8 && discovery.control_drops==1);
    clock_us++;assert(ws63_device_discovery_poll()!=AUDIO_OK && discovery.owner.fault);
    assert(!discovery.owner.done_us && !prints); /* never invent native quiet */
}
static void cancellation(void)
{
    reset();assert(ws63_device_discovery_begin(7,1,80,500)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && start_calls==1);
    irq=1;assert(ws63_device_discovery_cancel()==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_device_discovery_cancel()==AUDIO_OK && !stop_calls && !discovery.owner.done_us);
    seek_on(0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && stop_calls==1);
    assert(!discovery.owner.done_us);
    seek_off(0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK && discovery.owner.cancelled);
    assert(ws63_device_discovery_cancel()==AUDIO_E_STATE);
}
#ifdef WS63_AUDIO_DEVICE_CONNECT
static void offered(const uint8_t address[6],uint8_t type,uint8_t rssi)
{
    uint8_t a[40],response[40];size_t al,rl;const audio_device_stream_types streams={1,1,1};
    assert(audio_device_info_encode(&streams,(const uint8_t *)"OtherPCM",8,a,sizeof(a),&al,
        response,sizeof(response),&rl)==AUDIO_OK);
    sle_seek_result_info_t result={.event_type=3,.addr={.type=type},.rssi=rssi,
        .data_length=(uint8_t)al,.data=a};memcpy(result.addr.addr,address,6);
    irq=1;found(&result);irq=0;
}
static void selected_peer(void)
{
    reset();assert(ws63_device_discovery_begin(7,1,80,500)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);seek_on(0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    ws63_discovered_peer selected,saved;memset(&selected,0xa5,sizeof(selected));saved=selected;
    assert(ws63_device_discovery_select(&selected)==AUDIO_E_STATE && !memcmp(&selected,&saved,sizeof(saved)));
    clock_us=2999000;
    const uint8_t lower[]={8,7,6,5,4,3},higher[]={8,7,6,5,4,4},foreign_type[]={9,7,6,5,4,3};
    offered(higher,0,206);offered(lower,0,206);offered(foreign_type,1,250);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    clock_us=3001001;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && stop_calls==1);
    seek_off(0);
    assert(ws63_device_discovery_select(&selected)==AUDIO_E_STATE);
    clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    assert(ws63_device_discovery_select(&selected)==AUDIO_OK && selected.generation==7 &&
        selected.revision && selected.address.type==0 && !memcmp(selected.address.addr,lower,6) && selected.rssi==-50);
    assert(ws63_device_discovery_validate(&selected)==AUDIO_OK);
    tid=16;assert(ws63_device_discovery_validate(&selected)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_device_discovery_select(&saved)==AUDIO_E_CONTEXT);irq=0;
    ws63_discovered_peer bad=selected;++bad.generation;
    assert(ws63_device_discovery_validate(&bad)==AUDIO_E_STALE);
    bad=selected;++bad.revision;assert(ws63_device_discovery_validate(&bad)==AUDIO_E_STALE);
    bad=selected;++bad.announce_us;assert(ws63_device_discovery_validate(&bad)==AUDIO_E_STALE);
    bad=selected;++bad.response_us;assert(ws63_device_discovery_validate(&bad)==AUDIO_E_STALE);
    bad=selected;bad.address.addr[5]^=1;assert(ws63_device_discovery_validate(&bad)==AUDIO_E_STALE);
    assert(ws63_device_discovery_select((ws63_discovered_peer *)&discovery)==AUDIO_E_ARGUMENT);
    offered(lower,0,206);assert(ws63_device_discovery_validate(&selected)==AUDIO_E_BUSY);
    clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    assert(ws63_device_discovery_validate(&selected)==AUDIO_OK);
    clock_us+=AUDIO_DISCOVERY_TTL_US;
    assert(ws63_device_discovery_validate(&selected)==AUDIO_E_STALE);
    saved=selected;assert(ws63_device_discovery_select(&selected)==AUDIO_E_UNSUPPORTED && !memcmp(&selected,&saved,sizeof(saved)));
    reset();assert(ws63_device_discovery_begin(8,1,80,500)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);seek_on(0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);offered(lower,0,206);
    clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    assert(ws63_device_discovery_cancel()==AUDIO_OK);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);seek_off(0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_OK && ws63_device_discovery_select(&selected)==AUDIO_E_STATE);
}
static void queued_candidate_age(void)
{
    reset();assert(ws63_device_discovery_begin(7,1,80,500)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);seek_on(0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    const uint8_t address[]={8,7,6,5,4,3};clock_us=1000000;offered(address,0,206);
    clock_us=2999999;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    assert(discovery.owner.candidates[0].announce_us==1000000 && discovery.owner.last_us==2999999);
    clock_us=3001001;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && stop_calls==1);
    seek_off(0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    ws63_discovered_peer out,saved;memset(&out,0xa5,sizeof(out));saved=out;
    assert(ws63_device_discovery_select(&out)==AUDIO_E_UNSUPPORTED && !memcmp(&out,&saved,sizeof(out)) && !discovery.owner.fault);
}
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
static void server(void)
{
    const sle_addr_t address={.type=SLE_ADDRESS_TYPE_PUBLIC,.addr={2,0x63,0,0,3,9}};
    reset();assert(!ws63_device_discovery_parent_admit(7));
    assert(ws63_device_discovery_begin_server(7,80,500,SLE_ANNOUNCE_ROLE_G_CAN_NEGO,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_device_discovery_begin_server(7,80,500,(sle_announce_gt_role_t)-1,&address)==AUDIO_E_ARGUMENT && !discovery.initialized);
    assert(ws63_device_discovery_begin_server(7,80,500,SLE_ANNOUNCE_ROLE_G_CAN_NEGO,&address)==AUDIO_OK);
    assert(configured_address.type==SLE_ADDRESS_TYPE_PUBLIC && !memcmp(configured_address.addr,address.addr,6));
    assert(configured_role==SLE_ANNOUNCE_ROLE_G_CAN_NEGO && discovery.owner.run_us==15000000u);
    assert(!ws63_device_discovery_parent_admit(7) && ws63_device_discovery_server_quiet(7)==AUDIO_E_BUSY);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && start_calls==1 && ws63_device_discovery_parent_admit(7));
    assert(!ws63_device_discovery_parent_admit(8) && ws63_device_discovery_server_quiet(8)==AUDIO_E_STALE);
    irq=1;assert(ws63_device_discovery_parent_admit(7));assert(ws63_device_discovery_server_quiet(7)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(ws63_device_discovery_server_quiet(7)==AUDIO_E_CONTEXT);tid=15;
    announce_on(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    announce_terminal(1);assert(ws63_device_discovery_server_quiet(7)==AUDIO_E_BUSY);
    clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && remove_calls==1 && !stop_calls);
    assert(ws63_device_discovery_server_quiet(7)==AUDIO_E_BUSY);
    announce_removed(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    assert(ws63_device_discovery_server_quiet(7)==AUDIO_OK && discovery.owner.terminated==1 && discovery.owner.removed==1);
    assert(ws63_device_discovery_server_radio_retired(7)==AUDIO_OK);
    assert(ws63_device_discovery_server_stopped(7)==AUDIO_E_STATE); /* TERMINAL */
    discovery.owner.fault=AUDIO_E_TIMEOUT;
    assert(ws63_device_discovery_server_radio_retired(7)==AUDIO_OK && ws63_device_discovery_server_quiet(7)==AUDIO_E_TIMEOUT);
    discovery.owner.fault=AUDIO_OK;
    announce_on(1,0);assert(ws63_device_discovery_server_quiet(7)==AUDIO_E_BUSY);
    clock_us++;assert(ws63_device_discovery_poll()!=AUDIO_OK && ws63_device_discovery_server_quiet(7)!=AUDIO_OK);
    reset();assert(ws63_device_discovery_begin_server(7,80,500,SLE_ANNOUNCE_ROLE_T_CAN_NEGO,&address)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);announce_on(1,0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);
    clock_us+=15000000;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && stop_calls==1);
    assert(ws63_device_discovery_server_stopped(7)==AUDIO_E_BUSY);
    announce_off(1,0);clock_us++;
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && remove_calls==1);
    assert(ws63_device_discovery_server_stopped(7)==AUDIO_E_BUSY);
    announce_removed(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    assert(ws63_device_discovery_server_stopped(7)==AUDIO_OK);
    assert(ws63_device_discovery_server_stopped(8)==AUDIO_E_STALE);
    tid=16;assert(ws63_device_discovery_server_stopped(7)==AUDIO_E_CONTEXT);tid=15;
    announce_on(1,0);assert(ws63_device_discovery_server_stopped(7)==AUDIO_E_BUSY);
    reset();assert(ws63_device_discovery_begin_server(7,80,500,SLE_ANNOUNCE_ROLE_T_CAN_NEGO,&address)==AUDIO_OK);
    start_error=42;assert(ws63_device_discovery_poll()==AUDIO_E_DATA && !ws63_device_discovery_parent_admit(7));
    reset();assert(ws63_device_discovery_begin_server(7,80,500,SLE_ANNOUNCE_ROLE_T_CAN_NEGO,&address)==AUDIO_OK);
    assert(ws63_device_discovery_cancel()==AUDIO_OK && !ws63_device_discovery_parent_admit(7));
    clock_us++;assert(ws63_device_discovery_poll()==AUDIO_E_BUSY && !start_calls && remove_calls==1);
    announce_removed(1,0);clock_us++;assert(ws63_device_discovery_poll()==AUDIO_OK);
    assert(ws63_device_discovery_server_quiet(7)==AUDIO_E_STATE);
    assert(ws63_device_discovery_server_radio_retired(7)==AUDIO_OK);
    reset();assert(ws63_device_discovery_begin_server(7,80,500,SLE_ANNOUNCE_ROLE_T_CAN_NEGO,&address)==AUDIO_OK);
    assert(ws63_device_discovery_poll()==AUDIO_E_BUSY);clock_us+=AUDIO_DISCOVERY_RESPONSE_US;
    assert(ws63_device_discovery_poll()==AUDIO_E_TIMEOUT && ws63_device_discovery_server_quiet(7)==AUDIO_E_TIMEOUT);
}
#endif
int main(void)
{
    scan();announce();pressure();cancellation();
#ifdef WS63_AUDIO_DEVICE_CONNECT
    selected_peer();queued_candidate_age();
#endif
#ifdef WS63_AUDIO_DEVICE_SERVER
    server();
#endif
    puts("Real discovery adapter boundary models only; no radio/SSAP/PCM claim");return 0;
}
