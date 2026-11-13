#include "audio_service_peer_client.h"
#include "ws63_native_connection.h"
#include "ws63_native_ssap.h"
#include "ws63_native_work.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <stddef.h>
#include <string.h>

enum { SERVICE_ROWS=3, QUERY_TIMEOUT_US=5000000 };
typedef struct { uint16_t handle;sle_uuid_t uuid;uint32_t operations; } property_copy;
static struct {
    ssapc_find_service_result_t services[SERVICE_ROWS];
    property_copy properties[AUDIO_AS_PEER_PROPERTIES];
    uint8_t read[AUDIO_AS_PEER_VALUE_MAX];
    char hex[AUDIO_AS_PEER_VALUE_MAX*2+1];
    audio_pcm_format format;
    uint64_t begin_us,deadline_us,last_us,finished_us;
    long task;
    uint32_t generation,stale,overflow;
    uint16_t conn,lcid,pending_handle,read_length;
    uint8_t client,directions,active,connected,phase,issuing,complete,read_done,reported,reporting;
    uint8_t service_count,property_count;
    errcode_t completion_status,read_status,last_api;
    audio_result fault;
    /* Keep this last: transient inbox reset must not erase generation history. */
    audio_as_peer_cache cache;
} query;
extern void uuid_setu2(sle_uuid_t *,uint16_t);
static uint16_t number(const sle_uuid_t *u)
{
    if(u->len!=2)return 0;
    uint16_t n=(uint16_t)(u->uuid[14]|((uint16_t)u->uuid[15]<<8));sle_uuid_t canonical;
    uuid_setu2(&canonical,n);
    return memcmp(canonical.uuid,u->uuid,sizeof(u->uuid))?0:n;
}
static audio_result fault(audio_result r)
{
    /* A valid but occupied AP is retryable within the original budget; BUSY
     * must not become a sticky fault that bypasses the timeout check. */
    if(r==AUDIO_E_BUSY)return r;
    if(!query.fault)query.fault=r;
    return query.fault;
}
static int owner(void) { return !osal_in_interrupt() && query.task==osal_get_current_tid(); }
static int current(uint8_t client,uint16_t conn)
{ return query.active && query.connected && client==0 && conn==query.conn; }
static uint32_t protocol(errcode_t status)
{ return status>=ERRCODE_SLE_SSAP_BASE && status<=ERRCODE_SLE_SSAP_BASE+255u?status-ERRCODE_SLE_SSAP_BASE:status; }
int audio_service_peer_client_active(void) { return query.active; }
audio_result audio_service_peer_client_begin(uint8_t client,uint16_t conn,uint16_t lcid,
    uint32_t generation,const audio_pcm_format *format,uint8_t directions,uint64_t now)
{
    if(osal_in_interrupt() || (query.task && query.task!=osal_get_current_tid()))return AUDIO_E_CONTEXT;
    if(!format || !generation || client!=1 || !directions || (directions&~3u) || now>UINT64_MAX-QUERY_TIMEOUT_US)return AUDIO_E_ARGUMENT;
    if(query.active)return AUDIO_E_BUSY;
    audio_pcm_layout layout;audio_result r=audio_pcm_measure_layout(format,&layout);if(r!=AUDIO_OK)return r;
    r=audio_as_peer_cache_begin(&query.cache,generation);if(r!=AUDIO_OK)return r;
    memset(&query,0,offsetof(__typeof__(query),cache));
    query.format=*format;query.client=client;query.conn=conn;query.lcid=lcid;query.generation=generation;
    query.task=osal_get_current_tid();query.directions=directions;query.active=query.connected=1;query.phase=1;
    query.begin_us=query.last_us=now;query.deadline_us=now+QUERY_TIMEOUT_US;return AUDIO_OK;
}
void audio_service_peer_client_service(const ssapc_find_service_result_t *p,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if(!query.active || !query.connected) { ++query.stale;osal_irq_restore(key);return; }
    /* Copy only possibly relevant short UUIDs. Canonical-base validation and
     * all protocol/reference interpretation happen on the owning Host task. */
    if(p && p->uuid.len==2 && p->uuid.uuid[14]>=5 && p->uuid.uuid[14]<=6 && p->uuid.uuid[15]==6) {
        if(query.phase!=1 || query.complete || status)fault(AUDIO_E_DATA);
        else if(query.service_count==SERVICE_ROWS) { ++query.overflow;fault(AUDIO_E_QUEUE_FULL); }
        else query.services[query.service_count++]=*p;
    }
    osal_irq_restore(key);
}
void audio_service_peer_client_found(uint8_t client,uint16_t conn,const ssapc_find_property_result_t *p,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if(!current(client,conn)) { ++query.stale;osal_irq_restore(key);return; }
    if(query.phase<2 || query.phase>3 || query.complete || status || !p)fault(AUDIO_E_DATA);
    else if(query.property_count==AUDIO_AS_PEER_PROPERTIES) { ++query.overflow;fault(AUDIO_E_QUEUE_FULL); }
    else query.properties[query.property_count++]=(property_copy){p->handle,p->uuid,p->operate_indication};
    osal_irq_restore(key);
}
void audio_service_peer_client_discovered(uint8_t client,uint16_t conn,const ssapc_find_structure_result_t *p,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if(!current(client,conn)) { ++query.stale;osal_irq_restore(key);return; }
    if(!p || query.complete || query.phase<1 || query.phase>3 ||
       p->type!=(query.phase==1?SSAP_FIND_TYPE_PRIMARY_SERVICE:SSAP_FIND_TYPE_PROPERTY))fault(AUDIO_E_DATA);
    else { query.complete=1;query.completion_status=status; }
    osal_irq_restore(key);ws63_native_work_notify_control();
}
void audio_service_peer_client_read(uint8_t client,uint16_t conn,const ssapc_handle_value_t *p,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if(!current(client,conn)) { ++query.stale;osal_irq_restore(key);return; }
    /* handle/type are reserved by this SDK. Correlate the sole accepted read,
     * never use them to relabel an unsolicited reply or overlap requests. */
    if(query.phase!=4 || !query.pending_handle || query.read_done || !p || (p->data_len && !p->data))fault(AUDIO_E_DATA);
    else if(p->data_len>sizeof(query.read)) { ++query.overflow;fault(AUDIO_E_QUEUE_FULL); }
    else {
        if(p->data_len)memcpy(query.read,p->data,p->data_len);
        query.read_length=p->data_len;query.read_status=status;query.read_done=1;
    }
    osal_irq_restore(key);ws63_native_work_notify_control();
}
void audio_service_peer_client_disconnected(uint16_t conn,uint32_t generation)
{
    unsigned key=osal_irq_lock();
    if(query.active && query.conn==conn && query.generation==generation)query.connected=0;
    osal_irq_restore(key);
}
static audio_result enumerate(unsigned range)
{
    const audio_as_peer_database *d=&query.cache.database;
    ssapc_find_structure_param_t find={.type=SSAP_FIND_TYPE_PROPERTY,
        .start_hdl=range?d->capability_first:d->control_first,.end_hdl=range?d->capability_last:d->control_last};
    unsigned key=osal_irq_lock();query.phase=(uint8_t)(range+2u);query.complete=0;query.property_count=0;
    query.completion_status=0;query.issuing=1;osal_irq_restore(key);
    errcode_t accepted=ssapc_find_structure(query.client,query.conn,&find);
    key=osal_irq_lock();query.issuing=0;query.last_api=accepted;if(accepted)fault(AUDIO_E_RESOURCE);osal_irq_restore(key);
    return query.fault?query.fault:AUDIO_E_BUSY;
}
audio_result audio_service_peer_client_poll(uint64_t now)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    if(query.issuing)return AUDIO_E_BUSY;
    if(query.fault)return query.fault;
    if(now<query.last_us)return fault(AUDIO_E_STALE);
    query.last_us=now;
    if(query.phase==5)return AUDIO_OK;
    if(now>=query.deadline_us)return fault(AUDIO_E_TIMEOUT);
    if(query.phase<=3 && !query.complete)return AUDIO_E_BUSY;
    if(query.phase==4 && query.pending_handle && !query.read_done)return AUDIO_E_BUSY;
    /* Callback entry is not native retirement: group13/14 queue consumers
     * and returning producers must both finish before a tokenless next read. */
    audio_result r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fault(r);
    r=ws63_native_ssap_local_idle(query.lcid,query.generation);if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fault(r);
    if(query.fault)return query.fault;
    uint64_t current_us=uapi_tcxo_get_us();
    if(current_us<now)return fault(AUDIO_E_STALE);
    if(current_us>=query.deadline_us)return fault(AUDIO_E_TIMEOUT);
    now=query.last_us=current_us;
    if(query.phase<=3) {
        uint32_t status=protocol(query.completion_status);
        if(status && status!=0x0b)return fault(AUDIO_E_DATA);
        if(query.phase==1) {
            for(unsigned i=0;i<query.service_count;++i) {
                const ssapc_find_service_result_t *p=&query.services[i];
                r=audio_as_peer_cache_service(&query.cache,number(&p->uuid),p->start_hdl,p->end_hdl);
                if(r!=AUDIO_OK)return fault(r);
            }
            r=audio_as_peer_cache_services_done(&query.cache);if(r!=AUDIO_OK)return fault(r);
            return enumerate(0);
        }
        uint16_t service=(uint16_t)(query.phase==2?0x0605:0x0606);
        for(unsigned i=0;i<query.property_count;++i) {
            const property_copy *p=&query.properties[i];
            r=audio_as_peer_cache_property(&query.cache,service,number(&p->uuid),p->handle,p->operations);
            if(r!=AUDIO_OK)return fault(r);
        }
        r=audio_as_peer_cache_enumerated(&query.cache,service);if(r!=AUDIO_OK)return fault(r);
        if(query.phase==2)return enumerate(1);
        query.phase=4;
    }
    if(query.pending_handle) {
        if(query.read_status)return fault(AUDIO_E_DATA);
        r=audio_as_peer_cache_store(&query.cache,query.pending_handle,query.read,query.read_length);
        if(r!=AUDIO_OK)return fault(r);
        unsigned key=osal_irq_lock();query.pending_handle=0;query.read_done=0;osal_irq_restore(key);
    }
    uint16_t handle=0;r=audio_as_peer_cache_next_read(&query.cache,&handle);if(r!=AUDIO_OK)return fault(r);
    if(!handle) {
        r=audio_as_peer_cache_select(&query.cache,query.generation,&query.format,1,query.directions);
        if(r!=AUDIO_OK)return fault(r);
        query.finished_us=now;query.phase=5;return AUDIO_OK;
    }
    unsigned key=osal_irq_lock();query.pending_handle=handle;query.read_done=0;query.read_length=0;
    query.read_status=0;query.issuing=1;osal_irq_restore(key);
    errcode_t accepted=ssapc_read_req(query.client,query.conn,handle,SSAP_PROPERTY_TYPE_VALUE);
    key=osal_irq_lock();query.issuing=0;query.last_api=accepted;if(accepted)fault(AUDIO_E_RESOURCE);osal_irq_restore(key);
    return query.fault?query.fault:AUDIO_E_BUSY;
}
audio_result audio_service_peer_client_snapshot(uint32_t generation,audio_as_peer_selection *out,uint32_t *revision)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!out || !revision)return AUDIO_E_ARGUMENT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    if(query.fault)return query.fault;
    if(query.generation!=generation)return AUDIO_E_STALE;
    if(query.phase!=5)return AUDIO_E_BUSY;
    audio_result r=audio_as_peer_cache_snapshot(&query.cache,generation,query.cache.revision,out);
    if(r==AUDIO_OK)*revision=query.cache.revision;
    return r;
}
audio_result audio_service_peer_client_cancel(void)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    (void)fault(AUDIO_E_CANCELLED);return AUDIO_OK;
}
static __attribute__((noinline)) void report(void)
{
    if(query.reported)return;
    query.reported=1;const audio_as_peer_cache *c=&query.cache;
    const audio_as_peer_selection *s=&c->selection;
    osal_printk("[AUDIOCTRL] PEER_DISCOVERY version=1 generation=%u revision=%u directions=%u properties=%u reads=%u bytes=%u phase=%u fault=%d overflow=%u stale=%u begin_us=%llu finished_us=%llu retired=1 irq=0\r\n",
        query.generation,c->revision,query.directions,(unsigned)c->database.count,c->read_count,c->used,query.phase,query.fault,query.overflow,query.stale,
        (unsigned long long)query.begin_us,(unsigned long long)query.finished_us);
    osal_printk("[AUDIOCTRL] PEER_QUERY_STATUS generation=%u pending_handle=%u last_api=%u read_status=%u discovery_status=%u irq=0\r\n",
        query.generation,query.pending_handle,query.last_api,query.read_status,query.completion_status);
    osal_printk("[AUDIOCTRL] PEER_FORMAT generation=%u rate=%u interval=%u sdu=%u bits=%u channels=%u signed=%u little_endian=%u stream=1 irq=0\r\n",
        query.generation,query.format.sample_rate_hz,query.format.interval_us,query.format.sdu_bytes,
        query.format.bits,query.format.channels,query.format.signed_samples,query.format.little_endian);
    osal_printk("[AUDIOCTRL] PEER_RANGES generation=%u conn=%u lcid=%u control_first=%u control_last=%u capability_first=%u capability_last=%u irq=0\r\n",
        query.generation,query.conn,query.lcid,c->database.control_first,c->database.control_last,c->database.capability_first,c->database.capability_last);
    osal_printk("[AUDIOCTRL] PEER_SELECTION generation=%u revision=%u tx_ap=%u tx_group=%u tx_handle=%u tx_capability=%u tx_types=%u rx_ap=%u rx_group=%u rx_handle=%u rx_capability=%u rx_types=%u irq=0\r\n",
        query.generation,c->revision,s->transmit.ap,s->transmit.group,s->transmit.ap_handle,s->transmit.capability_handle,s->transmit.stream_type_handle,
        s->receive.ap,s->receive.group,s->receive.ap_handle,s->receive.capability_handle,s->receive.stream_type_handle);
    static const char hex[]="0123456789abcdef";
    for(size_t i=0;i<c->database.count;++i) {
        const audio_as_peer_property *p=&c->properties[i];
        for(size_t j=0;j<p->length;++j) { query.hex[2*j]=hex[p->value[j]>>4];query.hex[2*j+1]=hex[p->value[j]&15u]; }
        query.hex[2*p->length]=0;
        osal_printk("[AUDIOCTRL] PEER_PROPERTY generation=%u service=%04x uuid=%04x handle=%u operations=%u length=%u value=%s irq=0\r\n",
            query.generation,p->service,p->uuid,p->handle,c->operations[i],(unsigned)p->length,query.hex);
    }
}
audio_result audio_service_peer_client_retire(uint16_t conn,uint16_t lcid,uint32_t generation)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(query.generation!=generation || query.conn!=conn || query.lcid!=lcid)return AUDIO_E_STALE;
    if(!query.active)return AUDIO_OK;
    if(query.reporting)return AUDIO_E_CONTEXT;
    if(query.connected || query.issuing)return AUDIO_E_BUSY;
    audio_result r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return r;
    r=ws63_native_ssap_quiescent(lcid,generation);if(r!=AUDIO_OK)return r;
    query.reporting=1;report();r=audio_as_peer_cache_retire(&query.cache,generation);query.reporting=0;
    if(r!=AUDIO_OK)return r;
    query.active=0;return AUDIO_OK;
}
