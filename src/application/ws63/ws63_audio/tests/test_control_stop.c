/* Real production control entry/stop/recovery functions, native boundaries
 * modeled. No radio, native cancellation or PCM hardware acceptance. */
#include <assert.h>
#include <stdio.h>
#include <stdarg.h>
#define WS63_AUDIO_CONTROL_NODE 1
#define WS63_AUDIO_PCM_SESSION 1
#define WS63_AUDIO_PCM_RECOVERY 1
#define WS63_AUDIO_PCM_FAIL_NODE 1
#define WS63_AUDIO_PCM_FAIL_AFTER 3
#define WS63_AUDIO_SERVICE_DB 1
#define WS63_AUDIO_SERVICE_PROPERTIES 1
#define WS63_AUDIO_SERVICE_CONFIG 1
#define WS63_AUDIO_SERVICE_CHANNEL 1
#include "../app/audio_control.c"

static unsigned irq,depth,wakes,registrations,fail_registration,inject_stop,inject_connected,quiet_calls;
static uint64_t clock_us=1000000;
static audio_result native_quiet,ssap_quiet,llcp_quiet,peer_quiet,cache_quiet,service_quiet,watch_quiet,hci_quiet;
static audio_result parent_update_quiet;
static unsigned parent_notified,parent_cancelled;
static unsigned catalog_retired,property_retired,unbound_retired,service_retired,watch_retired,llcp_closed;
static audio_stats observed_public;
static ws63_native_stats observed_native;
static ws63_native_tx_stats observed_tx;
static audio_result observed_result;
static unsigned final_pool_reports;
static unsigned capture_parent,parent_print_calls;
static char parent_record[512];
static ws63_iob_parent clock_parent;
static audio_result clock_parent_result;
static unsigned clock_reads,clock_reports;
static unsigned task_clock_reads,task_clock_prints;
static audio_result task_clock_result=AUDIO_OK;
static unsigned clock_reference_prints,timing_prints;
audio_result audio_service_session_media_quiescent(uint32_t gen)
{ (void)gen;return service_quiet; }

void audio_service_session_parent_notify(uint16_t conn,errcode_t status,const sle_connection_param_update_evt_t *p)
{ assert(conn==7 && !status && p && p->interval==160 && !depth);++parent_notified; }
void audio_service_session_parent_cancel(void) { assert(!depth);++parent_cancelled; }
audio_result audio_service_session_parent_retire(uint32_t gen)
{ assert(gen==5 && (attempt_acquired&ACQUIRED_SESSION));return parent_update_quiet; }
uint32_t audio_pcm_endpoint_duration_ms(void) { return 60000; }
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t gen,ws63_iob_parent *out)
{ (void)acb;(void)gen;++clock_reads;*out=clock_parent;return clock_parent_result; }
audio_result ws63_native_llcp_task_clock(uint16_t acb,uint32_t gen,ws63_radio_task_sample *out)
{
    assert(!irq && !depth && acb==native_acb && gen==generation);++task_clock_reads;
    if(task_clock_result==AUDIO_OK)*out=(ws63_radio_task_sample){.reference=clock_parent.reference,
        .local_tick=clock_parent.reference.local_tick,.before_us=clock_us,.after_us=clock_us+3};
    return task_clock_result;
}
audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *p,audio_radio_reference *out)
{ *out=p->reference;return AUDIO_OK; }
audio_result ws63_native_llcp_map_snapshot(uint16_t acb,uint32_t gen,ws63_native_map_snapshot *out)
{ (void)acb;(void)gen;memset(out,0,sizeof(*out));return AUDIO_OK; }
audio_result ws63_native_llcp_map_revision(uint16_t acb,uint32_t gen,uint32_t rev,ws63_native_map_snapshot *out)
{ (void)rev;return ws63_native_llcp_map_snapshot(acb,gen,out); }


unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned key) { assert(depth==key+1);depth=key; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return 15; }
int osal_printk(const char *format,...)
{
    if(capture_parent) {
        assert(!irq && !depth);++parent_print_calls;
        va_list args;va_start(args,format);
        int n=vsnprintf(parent_record,sizeof(parent_record),format,args);
        va_end(args);assert(n>0 && (unsigned)n<sizeof(parent_record));
    }
    if(strstr(format,"TIMING")) { assert(!irq && !depth);++timing_prints; }
    if(strstr(format,"CLOCK_OBSERVATION")) ++clock_reports;
    if(strstr(format,"CLOCK_REFERENCE")) ++clock_reference_prints;
    if(strstr(format,"CLOCK_TASK")) { assert(!irq && !depth);++task_clock_prints; }
    if(strstr(format,"REARM_POOLS")) { assert(!irq && !depth);++final_pool_reports; }
    return 0;
}
audio_result audio_pcm_endpoint_fault_snapshot(audio_stats *out)
{ *out=observed_public;return observed_result; }
void ws63_native_iob_stats(ws63_native_stats *out) { *out=observed_native; }
void ws63_native_tx_stats_get(ws63_native_tx_stats *out) { *out=observed_tx; }
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_work_get_stats(ws63_native_work_stats *out) { memset(out,0,sizeof(*out)); }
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
{ assert(p && p->connect_state_changed_cb==connection && p->connect_param_update_cb==parameter_updated);return registration(); }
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
    return native_quiet;
}
audio_result ws63_native_llcp_quiescent(uint16_t acb,uint32_t gen)
{ assert(!depth && acb==1 && gen==5);++quiet_calls;return llcp_quiet; }
audio_result ws63_native_llcp_peer_quiescent(const uint8_t peer[6],uint32_t gen)
{ assert(!depth && !memcmp(peer,pcm_peer,6) && gen==5);++quiet_calls;return peer_quiet; }
audio_result ws63_native_llcp_close(uint16_t acb)
{ assert(acb==1 && (attempt_acquired&ACQUIRED_LLCP));++llcp_closed;return llcp_quiet; }
audio_result ws63_native_ssap_quiescent(uint16_t id,uint32_t gen)
{ assert(id==4 && gen==5 && (attempt_acquired&ACQUIRED_SSAP));return ssap_quiet; }
audio_result audio_service_session_retire_prehost(uint16_t id,uint32_t gen)
{ assert(id==4 && gen==5 && (attempt_acquired&ACQUIRED_SESSION));++service_retired;return service_quiet; }
audio_result audio_service_catalog_retire(uint16_t id,uint32_t gen)
{ assert(id==4 && gen==5 && (attempt_acquired&ACQUIRED_CATALOG));++catalog_retired;return cache_quiet; }
audio_result audio_service_properties_retire(uint16_t conn,uint16_t id,uint32_t gen)
{ assert(conn==7 && id==4 && gen==5 && (attempt_acquired&ACQUIRED_PROPERTIES));++property_retired;return cache_quiet; }
audio_result audio_service_properties_retire_unbound(uint16_t conn,uint32_t gen,const uint8_t peer[6])
{ assert(conn==7 && gen==5 && !memcmp(peer,pcm_peer,6) && !(attempt_acquired&ACQUIRED_PROPERTIES));++unbound_retired;return cache_quiet; }
audio_result ws63_native_hci_rx_quiescent(uint16_t acb)
{ assert(acb==1 && (attempt_acquired&ACQUIRED_LLCP));return hci_quiet; }
audio_result ws63_native_hci_rx_all_quiescent(void)
{ assert(!(attempt_acquired&ACQUIRED_LLCP));return hci_quiet; }
audio_result ws63_native_ssap_watch_retire(const uint8_t peer[6],uint32_t gen)
{ assert(!memcmp(peer,pcm_peer,6) && gen==5);++watch_retired;return watch_quiet; }
void ws63_native_ssap_get_stats(ws63_native_ssap_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_connection_get_stats(ws63_native_connection_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_service_notifications_get_stats(ws63_native_connection_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_security_notifications_get_stats(ws63_native_connection_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_parameter_notifications_get_stats(ws63_native_connection_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_hci_rx_get_stats(ws63_native_hci_rx_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_parameter_queue_get_stats(ws63_native_hci_rx_stats *out) { memset(out,0,sizeof(*out)); }
audio_result ws63_native_hci_owner_quiescent(void) { return AUDIO_OK; }
void ws63_native_hci_owner_get_stats(ws63_native_hci_owner_stats *out) { memset(out,0,sizeof(*out)); }
void ws63_native_hci_timer_get_stats(ws63_native_hci_timer_stats *out) { memset(out,0,sizeof(*out)); }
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
#ifndef TEST_PARENT_ENTRY
audio_result audio_service_properties_post_connection(uint16_t conn,int connected,uint32_t gen)
{ assert(conn==7 && connected && gen==5);return AUDIO_OK; }
#endif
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
    pcm_attached=endpoint_parked=fault_control_retired=pcm_watch=attempt_acquired=0;
    native_quiet=ssap_quiet=llcp_quiet=peer_quiet=cache_quiet=service_quiet=watch_quiet=hci_quiet=AUDIO_OK;
    parent_update_quiet=AUDIO_OK;parent_notified=parent_cancelled=0;
    catalog_retired=property_retired=unbound_retired=service_retired=watch_retired=llcp_closed=0;
}
static void prepare_retry(void)
{
    reset();ws63_audio_control_init();assert(control_initialized && stage==1);
    stage=99;endpoint_parked=1;generation=5;native_acb=1;attempt_acquired=ACQUIRED_LLCP;
    mailbox.enable=1;mailbox.down=1;mailbox.conn_id=7;
    reconnect=(audio_reconnect){.phase=AUDIO_RECONNECT_WAIT,.deadline_ms=0};
}
static void copied_event_wake(void)
{
    reset();generation=5;
    enabled(0);assert(mailbox.enable && wakes==1 && !stage);
    seek_stopped(0);assert(mailbox.seek_stopped==1 && wakes==2 && !stage);
    sle_seek_result_info_t peer={0};peer.addr.type=0;memcpy(peer.addr.addr,pcm_peer,6);
    peer.data=(uint8_t *)name;peer.data_length=sizeof(name);
    found(&peer);assert(mailbox.found && wakes==3 && !stage);
    found(&peer);assert(wakes==3); /* repeated advertising not a wake storm */
    peer.addr.addr[0]^=1;found(&peer);assert(wakes==3);
    mailbox.connected=1;mailbox.conn_id=7;
    ssap_exchange_info_t parameters={.mtu_size=251};
    info(0,8,&parameters,0);assert(wakes==3 && !mailbox.info);
    info(0,7,&parameters,0);assert(wakes==4 && mailbox.info && mailbox.mtu==251);
    server_info(0,8,&parameters,0);assert(wakes==4 && !mailbox.server_info);
    server_info(0,7,&parameters,1);assert(wakes==4 && !mailbox.server_info);
    server_info(0,7,&parameters,0);assert(wakes==5 && mailbox.server_info && !stage);
    mailbox.connected=0;info(0,7,&parameters,0);assert(wakes==5);
    sle_connection_param_update_evt_t value={160,0,200};
    parameter_updated(7,0,&value);assert(parent_notified==1 && wakes==6 && !stage);
    reset();
}
static void prepare_partial(unsigned acquired)
{
    prepare_retry();endpoint_parked=0;pcm_watch=1;attempt_acquired=acquired;
    lcid=4;native_acb=(acquired&ACQUIRED_LLCP)?1:UINT16_MAX;
    reconnect.phase=AUDIO_RECONNECT_DRAIN;
}
static void partial_retirement(void)
{
    /* Real manager function, native/service modules mocked here and covered
     * independently. Every completed acquisition prefix, before PCM attach. */
    const unsigned prefixes[]={0,1,3,7,15,31,63};
    for(unsigned i=0;i<sizeof(prefixes)/sizeof(prefixes[0]);++i) {
        unsigned acquired=prefixes[i];prepare_partial(acquired);
        retire_prehost_control(7);
        assert(fault_control_retired && !pcm_watch && !pcm_attached && !endpoint_parked);
        assert(catalog_retired==!!(acquired&ACQUIRED_CATALOG));
        assert(service_retired==!!(acquired&ACQUIRED_SESSION));
        assert(property_retired==!!(acquired&ACQUIRED_PROPERTIES));
        assert(unbound_retired==!(acquired&ACQUIRED_PROPERTIES) && watch_retired==1);
        assert(reconnect.phase==AUDIO_RECONNECT_WAIT && reconnect.deadline_ms==1250);
        retire_prehost_control(7);assert(watch_retired==1); /* no duplicate release */
        recovery_poll();assert(generation==5);clock_us=1250000;recovery_poll();
        assert(generation==6 && stage==1 && !attempt_acquired && !endpoint_parked);
    }
    audio_result *gates[]={&native_quiet,&ssap_quiet,&llcp_quiet,&peer_quiet,&cache_quiet,&service_quiet,&watch_quiet,&hci_quiet,&parent_update_quiet};
    for(unsigned i=0;i<sizeof(gates)/sizeof(gates[0]);++i) {
        prepare_partial(63);*gates[i]=AUDIO_E_BUSY;retire_prehost_control(7);
        assert(!fault_control_retired && pcm_watch && reconnect.phase==AUDIO_RECONNECT_DRAIN);
        recovery_poll();assert(generation==5);
        *gates[i]=AUDIO_OK;retire_prehost_control(7);
        assert(fault_control_retired && !pcm_watch && reconnect.phase==AUDIO_RECONNECT_WAIT);
    }
    prepare_partial(63);audio_reconnect_cancel(&reconnect);stop_requested=1;
    retire_prehost_control(7);assert(fault_control_retired && reconnect.phase==AUDIO_RECONNECT_CANCELLED);
    clock_us=9000000;recovery_poll();assert(generation==5 && stage==99);
    prepare_partial(63);pcm_attached=1;retire_prehost_control(7);
    assert(!fault_control_retired && !watch_retired); /* full media uses its own drain */
}
static void protocol_commission_and_observer(void)
{
    reset();stage=6;native_acb=0;bound=1;method_done=method_ok=0;
    assert(pcm_commission_begin(1000)==AUDIO_E_STATE && stage==6);
    pcm_attached=1;
    assert(pcm_commission_begin(1000)==AUDIO_OK && stage==8 && deadline==96000);
    assert(!method_done && !method_ok); /* No invented rejected-method success. */
    clock_samples=clock_sequence=clock_reads=clock_reports=clock_reference_prints=0;
    clock_parent_result=AUDIO_E_BUSY;
    pcm_clock_observe(1000);assert(clock_reads==1 && !clock_samples && stage==8);
    pcm_clock_observe(1009);assert(clock_reads==1); /* bounded retry */
    clock_parent_result=AUDIO_E_STATE;
    pcm_clock_observe(1010);assert(clock_observe_failed && !clock_reports && stage==8);
    service_quiet=AUDIO_E_BUSY;pcm_clock_report();assert(!clock_reports && !clock_reported);
    service_quiet=AUDIO_OK;pcm_clock_report();assert(clock_reports==1 && clock_reported);
    pcm_clock_observe(5000);assert(clock_reads==2 && clock_reports==1);
    stage=6;assert(pcm_commission_begin(1000)==AUDIO_OK);
    clock_parent_result=AUDIO_E_BUSY;pcm_clock_observe(3000);
    assert(clock_reports==1 && clock_observe_failed && stage==8 && !clock_samples);
    pcm_clock_report();assert(clock_reports==2);
    stage=6;assert(pcm_commission_begin(1000)==AUDIO_OK);
    clock_parent_result=AUDIO_OK;generation=1;clock_us=1000000;
    task_clock_reads=task_clock_prints=0;task_clock_result=AUDIO_OK;
    clock_parent=(ws63_iob_parent){.acb=0,.timeout_native=200,
        .reference={.generation=1,.sequence=1,.event_count=1,.role=0,.interval_ticks=80,
                    .remote_tick=8000,.local_tick=8000,.observed_us=1000000}};
    irq=1;pcm_clock_observe(1000);irq=0;assert(!clock_samples);
    pcm_clock_observe(1000);assert(clock_samples==1 && clock_sequence==1 && stage==8);
    assert(task_clock_reads==1 && !task_clock_prints && clock_records[0].task_clock_result==AUDIO_OK);
    unsigned read=clock_reads;pcm_clock_observe(1999);assert(clock_reads==read);
    clock_us=2000000;clock_parent.reference.observed_us=clock_us;
    /* Re-reading the same sequence is not another clock sample. */
    pcm_clock_observe(2000);assert(clock_samples==1 && !clock_observe_failed);
    clock_parent.reference.sequence=2;clock_parent.reference.event_count=101;
    clock_parent.reference.remote_tick=clock_parent.reference.local_tick=16000;
    task_clock_result=AUDIO_E_BUSY;
    pcm_clock_observe(2010);assert(clock_samples==2 && stage==8 && !method_done && !method_ok);
    assert(task_clock_reads==2 && !task_clock_prints && clock_records[1].task_clock_result==AUDIO_E_BUSY);
    read=clock_reads;pcm_clock_observe(9000);assert(clock_reads==read && clock_reports==2);
    assert(!clock_reference_prints); /* No synchronous output while sampling. */
    ws63_iob_parent saved=clock_records[1].parent;
    memset(&clock_parent,0,sizeof(clock_parent)); /* Native snapshot can disappear. */
    service_quiet=AUDIO_E_BUSY;pcm_clock_report();assert(!clock_reference_prints);
    service_quiet=AUDIO_OK;irq=1;pcm_clock_report();irq=0;assert(!clock_reference_prints);
    pcm_clock_report();assert(clock_reference_prints==2 && clock_reported);
    assert(task_clock_prints==4); /* two bounded rows/sample, only after quiet */
    assert(!memcmp(&saved,&clock_records[1].parent,sizeof(saved)));
    pcm_clock_report();assert(clock_reference_prints==2);
    assert(sample_clock_reference(0)==AUDIO_E_ARGUMENT && sample_clock_reference(3)==AUDIO_E_ARGUMENT);
    /* No observer work after fault/stop, even with samples still missing. */
    clock_samples=0;stage=99;pcm_clock_observe(9000);assert(clock_reads==read);
}

static void timing_capture(void)
{
    memset(&control_timing,0,sizeof(control_timing));generation=1;clock_us=0;
    CONTROL_TIME(INIT_ENTER);assert(control_timing.used==1 && control_timing.records[0].seen==1);
    assert(control_timing.records[0].at[CT_INIT_ENTER]==0); /* zero is valid */
    clock_us=100;CONTROL_TIME(INIT_ENTER);assert(control_timing.records[0].at[CT_INIT_ENTER]==0);
    CONTROL_TIME(INIT_RETURN);assert(control_timing.records[0].at[CT_INIT_RETURN]==100);
    irq=1;CONTROL_TIME(FAULT);irq=0;assert(control_timing.invalid==1);
    control_timing_mark(CT_COUNT);assert(control_timing.invalid==2);
    generation=2;clock_us=200;CONTROL_TIME(FIRST_POLL);
    generation=3;CONTROL_TIME(FIRST_POLL);CONTROL_TIME(FAULT);
    assert(control_timing.used==2 && control_timing.dropped==1 && !timing_prints);
    assert(control_timing.records[0].generation==1 && control_timing.records[1].generation==2);
    service_quiet=AUDIO_E_BUSY;control_timing_report();assert(!timing_prints && !control_timing.reported);
    service_quiet=AUDIO_OK;irq=1;control_timing_report();irq=0;assert(!timing_prints);
    control_timing_report();assert(timing_prints==4 && control_timing.reported);
    CONTROL_TIME(FAULT);control_timing_report();assert(timing_prints==4);
    memset(&control_timing,0,sizeof(control_timing));generation=1;clock_us=1000000;
}
int main(void)
{
    copied_event_wake();
    timing_capture();
    protocol_commission_and_observer();
    reset();
    ws63_iob_parent logged={.acb=0,.protection=3840,.map_pending=1,.timeout_native=500,.duration_88_ticks=8,.duration_92_ticks=8,
        .peer={2,0x63,0,0,0,2},.llcp_map={0xfe,0xff,0xbf,0xff,0xff,0xff,0xff,0xff,0xff,0x3f},
        .sed_map={0xff,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0x0f},
        .reference={.generation=1,.role=0,.sequence=148,.interval_ticks=80}};
    ws63_iob_parent unchanged=logged;
    capture_parent=1;log_parent(2,&logged,AUDIO_OK);capture_parent=0;
    assert(parent_print_calls==1 && !memcmp(&logged,&unchanged,sizeof(logged)));
    assert(!strcmp(parent_record,"[AUDIOCTRL] PARENT sample=2 acb=0 generation=1 role=0 seq=148 interval=80 duration88=8 duration92=8 timeout_native=500 addr_type=0 peer=026300000002 wire_map=feffbfffffffffffff3f sed_map=ffffffffffffffffff0f protection=3840 map_pending=1 revalidated=1 prior_result=0 irq=0\r\n"));
    /* Wide counters and non-ASCII high bytes remain bounded and terminated.
     * These are not admitted radio parameters or hardware console tests. */
    logged.protection=UINT16_MAX;logged.map_pending=UINT8_MAX;
    logged.reference.generation=UINT32_MAX;logged.reference.sequence=UINT32_MAX;
    logged.duration_88_ticks=UINT32_MAX;logged.duration_92_ticks=UINT32_MAX;
    memset(logged.peer,0x80,sizeof(logged.peer));memset(logged.llcp_map,0,sizeof(logged.llcp_map));
    memset(logged.sed_map,0xab,sizeof(logged.sed_map));
    capture_parent=1;log_parent(UINT32_MAX,&logged,AUDIO_E_STALE);capture_parent=0;
    assert(parent_print_calls==2 && strstr(parent_record,"generation=4294967295"));
    assert(strstr(parent_record,"peer=808080808080 wire_map=00000000000000000000 sed_map=abababababababababab protection=65535 map_pending=255 revalidated=1 prior_result=-7 irq=0\r\n"));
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
    partial_retirement();
    const unsigned phases[]={0,1,4,5,6,7,8,9,10,98,99};
    for(unsigned i=0;i<sizeof(phases)/sizeof(phases[0]);++i) {
        prepare_partial(7);stage=phases[i];reconnect=(audio_reconnect){0};
        fail_prehost_parent_down(1,0);
        unsigned failed=phases[i]>0 && phases[i]<9;
        assert(stage==(failed?99:phases[i]) && attempt_acquired==7 && pcm_watch);
        assert(reconnect.phase==(failed?AUDIO_RECONNECT_DRAIN:AUDIO_RECONNECT_IDLE));
    }
    prepare_partial(7);stage=5;fail_prehost_parent_down(0,0);assert(stage==5);
    fail_prehost_parent_down(1,1);assert(stage==5);
    pcm_attached=1;fail_prehost_parent_down(1,0);assert(stage==5); /* real media fault path */
    prepare_partial(7);stage=5;
    assert(!fail_acquired(2) && stage==5 && !fault_control_retired);
    assert(fail_acquired(3) && stage==99 && reconnect.phase==AUDIO_RECONNECT_DRAIN);
    stage=5;assert(!fail_acquired(3) && stage==5); /* one-shot fixture */
    /* Fast cleanup needs an actual quiet snapshot even before the timed2s
     * observation, never a nonzero snapshot relabeled as successful retirement. */
    generation=77;clock_us=1000000;observed_result=AUDIO_OK;
    observed_public.tx_used=1;observed_public.credits=1;
    fault_pool_observation(1);assert(!final_pool_reports);
    observed_public.tx_used=0;observed_public.credits=2;observed_native.used=1;
    fault_pool_observation(1);assert(!final_pool_reports);
    observed_native.used=0;observed_tx.reserved_txpd=2;
    fault_pool_observation(1);assert(!final_pool_reports);
    observed_tx.reserved_txpd=0;
    fault_pool_observation(1);assert(final_pool_reports==1);
    for(unsigned i=0;i<20;i++)fault_pool_observation(1);
    assert(final_pool_reports==1); /* once per parent, independent of retries */
    generation=78;fault_pool_observation(1);assert(final_pool_reports==2);
    generation=79;observed_result=AUDIO_E_STATE;
    fault_pool_observation(1);assert(final_pool_reports==2);
    puts("real control stop/init/retry and bounded final-pool observation models PASS; RF not tested");return 0;
}
