#include "audio_service_peer_client.h"
#include "ws63_native_connection.h"
#include "ws63_native_ssap.h"
#include "ws63_native_work.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <stddef.h>
#include <string.h>
#ifdef WS63_AUDIO_PEER_SESSION
#include "audio_ws63_profile.h"
enum { VERIFY_TIMEOUT_US=1000000, VERIFY_RECORDS=8 };
typedef struct {
    uint32_t generation,token;uint64_t begin_us,end_us;
    uint16_t handle,length;audio_result result;errcode_t status;
    uint8_t index,bytes[AUDIO_AS_PEER_VALUE_MAX];
} verify_record;
#endif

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
#ifdef WS63_AUDIO_PEER_SESSION
    uint16_t media_first,media_last,media_handle;
    uint16_t media_length;
    uint64_t media_request_us,media_verified_us;
    errcode_t media_status;
    uint8_t media,media_sampled,media_wire[2];
    struct {
        /* Transactional control workspace, never a second SDK/PCM owner.
         * Non-copyable core cache keeps every value/pointer in its own arena.
         * Original discovery is not overwritten on partial/failing refresh. */
        audio_as_peer_cache cache;
        uint32_t generation,token,jobs;
        uint64_t begin_us,deadline_us,finished_us,media_request_us,media_verified_us;
        errcode_t media_status;
        uint16_t media_length;
        uint8_t done,local_media,media_done,media_sampled,media_wire[2];
    } prepare;
    struct {
        uint32_t generation,token,overflow;
        uint64_t begin_us,deadline_us,request_us;
        uint8_t step,done,local_media,used;
        verify_record records[VERIFY_RECORDS];
    } verify;
#endif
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
    if(p && p->uuid.len==2 && p->uuid.uuid[15]==6 &&
       ((p->uuid.uuid[14]>=5 && p->uuid.uuid[14]<=6)
#ifdef WS63_AUDIO_PEER_SESSION
        || p->uuid.uuid[14]==0x14
#endif
       )) {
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
    if(!((query.phase>=2 && query.phase<=3)
#ifdef WS63_AUDIO_PEER_SESSION
         || query.phase==6
#endif
        ) || query.complete || status || !p)fault(AUDIO_E_DATA);
    else if(query.property_count==AUDIO_AS_PEER_PROPERTIES) { ++query.overflow;fault(AUDIO_E_QUEUE_FULL); }
    else query.properties[query.property_count++]=(property_copy){p->handle,p->uuid,p->operate_indication};
    osal_irq_restore(key);
}
void audio_service_peer_client_discovered(uint8_t client,uint16_t conn,const ssapc_find_structure_result_t *p,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if(!current(client,conn)) { ++query.stale;osal_irq_restore(key);return; }
    if(!p || query.complete || !((query.phase>=1 && query.phase<=3)
#ifdef WS63_AUDIO_PEER_SESSION
       || query.phase==6
#endif
       ) ||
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
    if(!(query.phase==4
#ifdef WS63_AUDIO_PEER_SESSION
       || query.phase==7 || query.phase==8 || query.phase==9
#endif
       ) || !query.pending_handle || query.read_done || !p || (p->data_len && !p->data))fault(AUDIO_E_DATA);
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
#ifdef WS63_AUDIO_PEER_SESSION
static audio_result enumerate_media(void)
{
    ssapc_find_structure_param_t find={.type=SSAP_FIND_TYPE_PROPERTY,
        .start_hdl=query.media_first,.end_hdl=query.media_last};
    unsigned key=osal_irq_lock();query.phase=6;query.complete=0;query.property_count=0;
    query.completion_status=0;query.issuing=1;osal_irq_restore(key);
    errcode_t accepted=ssapc_find_structure(query.client,query.conn,&find);
    key=osal_irq_lock();query.issuing=0;query.last_api=accepted;if(accepted)fault(AUDIO_E_RESOURCE);osal_irq_restore(key);
    return query.fault?query.fault:AUDIO_E_BUSY;
}
#endif
static __attribute__((noinline)) audio_result peer_read_issue(uint16_t handle)
{
    unsigned key=osal_irq_lock();query.pending_handle=handle;query.read_done=0;query.read_length=0;
    query.read_status=0;query.issuing=1;osal_irq_restore(key);
    errcode_t accepted=ssapc_read_req(query.client,query.conn,handle,SSAP_PROPERTY_TYPE_VALUE);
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
#ifdef WS63_AUDIO_PEER_SESSION
    if(query.phase==8 || query.phase==9)return AUDIO_E_BUSY; /* exact public operation owns the SDK */
#endif
    if(now>=query.deadline_us)return fault(AUDIO_E_TIMEOUT);
    if((query.phase<=3
#ifdef WS63_AUDIO_PEER_SESSION
        || query.phase==6
#endif
       ) && !query.complete)return AUDIO_E_BUSY;
    if(query.pending_handle && !query.read_done)return AUDIO_E_BUSY;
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
#ifdef WS63_AUDIO_PEER_SESSION
                if(number(&p->uuid)==0x0614) {
                    if(query.media_first || !p->start_hdl || p->end_hdl<=p->start_hdl)return fault(AUDIO_E_DATA);
                    query.media_first=p->start_hdl;query.media_last=p->end_hdl;continue;
                }
#endif
                r=audio_as_peer_cache_service(&query.cache,number(&p->uuid),p->start_hdl,p->end_hdl);
                if(r!=AUDIO_OK)return fault(r);
            }
            r=audio_as_peer_cache_services_done(&query.cache);if(r!=AUDIO_OK)return fault(r);
#ifdef WS63_AUDIO_PEER_SESSION
            const audio_as_peer_database *d=&query.cache.database;
            if(!query.media_first)return fault(AUDIO_E_UNSUPPORTED);
            if(!((query.media_last<d->control_first || query.media_first>d->control_last) &&
                 (query.media_last<d->capability_first || query.media_first>d->capability_last)))return fault(AUDIO_E_DATA);
#endif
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
#ifdef WS63_AUDIO_PEER_SESSION
        return enumerate_media();
#else
        query.phase=4;
#endif
    }
#ifdef WS63_AUDIO_PEER_SESSION
    if(query.phase==6) {
        uint32_t status=protocol(query.completion_status);
        if(status && status!=0x0b)return fault(AUDIO_E_DATA);
        for(unsigned i=0;i<query.property_count;++i) {
            const property_copy *p=&query.properties[i];
            if(p->handle<=query.media_first || p->handle>query.media_last)return fault(AUDIO_E_DATA);
            for(unsigned j=0;j<i;++j)if(query.properties[j].handle==p->handle)return fault(AUDIO_E_DATA);
            if(number(&p->uuid)!=0x106f)continue;
            if(query.media_handle)return fault(AUDIO_E_DATA);
            if(!(p->operations&1u))return fault(AUDIO_E_UNSUPPORTED);
            query.media_handle=p->handle;
        }
        if(!query.media_handle)return fault(AUDIO_E_UNSUPPORTED);
        query.phase=7;query.media_request_us=now;return peer_read_issue(query.media_handle);
    }
    if(query.phase==7) {
        query.media_status=query.read_status;query.media_length=query.read_length;query.media_verified_us=now;
        query.media_sampled=(uint8_t)(query.read_length<2?query.read_length:2);
        if(query.media_sampled)memcpy(query.media_wire,query.read,query.media_sampled);
        if(query.pending_handle!=query.media_handle || !query.read_done || query.read_status ||
           query.read_length!=1 || !query.read[0])return fault(AUDIO_E_DATA);
        query.media=query.read[0];query.pending_handle=0;query.read_done=0;query.phase=4;
    }
#endif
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
    return peer_read_issue(handle);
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
#ifdef WS63_AUDIO_PEER_SESSION
audio_result audio_service_peer_client_media(uint32_t generation,uint8_t *media)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!media)return AUDIO_E_ARGUMENT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    if(generation!=query.generation)return AUDIO_E_STALE;
    if(query.fault)return query.fault;
    if(query.phase!=5)return AUDIO_E_BUSY;
    if(!query.media || !query.media_handle)return AUDIO_E_DATA;
    *media=query.media;return AUDIO_OK;
}
static int query_format(const audio_pcm_format *f)
{
    const audio_pcm_format *q=&query.format;
    return f->sample_rate_hz==q->sample_rate_hz && f->interval_us==q->interval_us &&
        f->sdu_bytes==q->sdu_bytes && f->bits==q->bits && f->channels==q->channels &&
        f->signed_samples==q->signed_samples && f->little_endian==q->little_endian;
}
static int same_endpoint(const audio_as_peer_endpoint *a,const audio_as_peer_endpoint *b)
{
    return a->ap==b->ap && a->group==b->group && a->ap_handle==b->ap_handle &&
        a->group_handle==b->group_handle && a->capability_handle==b->capability_handle &&
        a->stream_type_handle==b->stream_type_handle;
}
static __attribute__((noinline)) audio_result prepare_cache_begin(void)
{
    audio_as_peer_cache *c=&query.prepare.cache;const audio_as_peer_cache *original=&query.cache;
    /* Only the owning task in phase5 with no SDK request may replace this
     * private prior workspace. No native operation holds a pointer into it. */
    memset(c,0,sizeof(*c));
    audio_result r=audio_as_peer_cache_begin(c,query.generation);if(r!=AUDIO_OK)return r;
    const audio_as_peer_database *d=&original->database;
    r=audio_as_peer_cache_service(c,0x605,d->control_first,d->control_last);if(r!=AUDIO_OK)return r;
    r=audio_as_peer_cache_service(c,0x606,d->capability_first,d->capability_last);if(r!=AUDIO_OK)return r;
    r=audio_as_peer_cache_services_done(c);if(r!=AUDIO_OK)return r;
    for(size_t i=0;i<d->count;++i) {
        const audio_as_peer_property *p=&original->properties[i];
        r=audio_as_peer_cache_property(c,p->service,p->uuid,p->handle,original->operations[i]);
        if(r!=AUDIO_OK)return r;
    }
    r=audio_as_peer_cache_enumerated(c,0x605);if(r!=AUDIO_OK)return r;
    return audio_as_peer_cache_enumerated(c,0x606);
}
audio_result audio_service_peer_client_prepare(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *f,uint8_t local_media,uint64_t now)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!f || !generation || !token || !local_media || now>UINT64_MAX-VERIFY_TIMEOUT_US)return AUDIO_E_ARGUMENT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    if(parent!=query.generation || revision!=query.cache.revision)return AUDIO_E_STALE;
    if(query.fault)return query.fault;
    if(query.issuing)return AUDIO_E_BUSY;
    if(now<query.last_us)return fault(AUDIO_E_STALE);
    query.last_us=now;
    if(!query_format(f))return AUDIO_E_UNSUPPORTED; /* current selected-format contract */
    if(query.phase!=5 && query.phase!=9)return AUDIO_E_BUSY;
    if(query.prepare.generation==generation && query.prepare.token==token) {
        if(query.prepare.local_media!=local_media)return AUDIO_E_STALE;
        if(query.prepare.done)return AUDIO_OK;
    } else {
        if(query.phase!=5 || query.pending_handle)return AUDIO_E_BUSY;
        if(generation<query.prepare.generation ||
           (generation==query.prepare.generation && token<=query.prepare.token))return AUDIO_E_STALE;
        if(query.cache.state!=AUDIO_AS_PEER_CACHE_READY || !query.media)return AUDIO_E_STATE;
        if(query.prepare.jobs==UINT32_MAX)return fault(AUDIO_E_RESOURCE);
        audio_result r=prepare_cache_begin();if(r!=AUDIO_OK)return fault(r);
        ++query.prepare.jobs;query.prepare.generation=generation;query.prepare.token=token;
        query.prepare.local_media=local_media;query.prepare.begin_us=now;query.prepare.deadline_us=now+VERIFY_TIMEOUT_US;
        query.prepare.done=query.prepare.media_done=query.prepare.media_sampled=0;
        query.prepare.finished_us=query.prepare.media_request_us=query.prepare.media_verified_us=0;
        query.prepare.media_status=query.prepare.media_length=0;query.phase=9;
    }
    if(now>=query.prepare.deadline_us)return fault(AUDIO_E_TIMEOUT);
    if(query.pending_handle && !query.read_done)return AUDIO_E_BUSY;
    audio_result r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fault(r);
    r=ws63_native_ssap_local_idle(query.lcid,query.generation);if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fault(r);
    if(query.fault)return query.fault;
    uint64_t fresh=uapi_tcxo_get_us();if(fresh<now)return fault(AUDIO_E_STALE);
    now=query.last_us=fresh;if(now>=query.prepare.deadline_us)return fault(AUDIO_E_TIMEOUT);
    if(query.pending_handle) {
        if(!query.prepare.media_done) {
            query.prepare.media_status=query.read_status;query.prepare.media_length=query.read_length;
            query.prepare.media_verified_us=now;
            query.prepare.media_sampled=(uint8_t)(query.read_length<2?query.read_length:2);
            if(query.prepare.media_sampled)memcpy(query.prepare.media_wire,query.read,query.prepare.media_sampled);
            if(query.pending_handle!=query.media_handle || query.read_status || query.read_length!=1 ||
               query.read[0]!=query.media)return fault(AUDIO_E_STALE);
            query.prepare.media_done=1;
        } else {
            if(query.read_status)return fault(AUDIO_E_DATA);
            r=audio_as_peer_cache_store(&query.prepare.cache,query.pending_handle,query.read,query.read_length);
            if(r!=AUDIO_OK)return fault(r);
        }
        unsigned key=osal_irq_lock();query.pending_handle=0;query.read_done=0;osal_irq_restore(key);
    }
    if(!query.prepare.media_done) {
        query.prepare.media_request_us=now;return peer_read_issue(query.media_handle);
    }
    uint16_t handle=0;r=audio_as_peer_cache_next_read(&query.prepare.cache,&handle);if(r!=AUDIO_OK)return fault(r);
    if(handle)return peer_read_issue(handle);
    r=audio_as_peer_cache_select(&query.prepare.cache,parent,f,1,query.directions);
    if(r!=AUDIO_OK)return fault(r);
    const audio_as_peer_selection *a=&query.prepare.cache.selection,*b=&query.cache.selection;
    if(a->directions!=b->directions || a->stream_type!=b->stream_type ||
       !same_endpoint(&a->transmit,&b->transmit) || !same_endpoint(&a->receive,&b->receive))return fault(AUDIO_E_STALE);
    query.prepare.finished_us=now;query.prepare.done=1;query.phase=5;return AUDIO_OK;
}
static void verify_save(audio_result result,uint64_t now)
{
    if(query.verify.used==VERIFY_RECORDS) {
        if(query.verify.overflow!=UINT32_MAX)++query.verify.overflow;
        return; /* observation capacity never changes protocol outcome */
    }
    verify_record *r=&query.verify.records[query.verify.used++];
    *r=(verify_record){.generation=query.verify.generation,.token=query.verify.token,
        .begin_us=query.verify.request_us,.end_us=now,.handle=query.pending_handle,
        .length=query.read_length,.result=result,.status=query.read_status,.index=query.verify.step};
    if(r->length)memcpy(r->bytes,query.read,r->length);
}
audio_result audio_service_peer_client_verify(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *f,uint8_t local_media,uint64_t now)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!f || !generation || !token || !local_media || now>UINT64_MAX-VERIFY_TIMEOUT_US)return AUDIO_E_ARGUMENT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    if(parent!=query.generation || revision!=query.cache.revision)return AUDIO_E_STALE;
    if(query.fault)return query.fault;
    if(!query.prepare.done || query.prepare.generation!=generation || query.prepare.token!=token ||
       query.prepare.local_media!=local_media)return AUDIO_E_STALE;
    if(query.issuing)return AUDIO_E_BUSY;
    if(now<query.last_us)return fault(AUDIO_E_STALE);
    query.last_us=now;
    if(!query_format(f))return AUDIO_E_UNSUPPORTED;
    if(query.verify.generation==generation && query.verify.token==token) {
        if(query.verify.local_media!=local_media)return AUDIO_E_STALE;
        if(query.verify.done)return AUDIO_OK;
    } else {
        if(query.phase!=5)return AUDIO_E_BUSY;
        if(generation<query.verify.generation || (generation==query.verify.generation && token<=query.verify.token))return AUDIO_E_STALE;
        if(query.pending_handle || query.cache.state!=AUDIO_AS_PEER_CACHE_READY || !query.media)return AUDIO_E_STATE;
        query.verify.generation=generation;query.verify.token=token;query.verify.local_media=local_media;
        query.verify.begin_us=now;query.verify.deadline_us=now+VERIFY_TIMEOUT_US;
        query.verify.step=query.verify.done=0;query.phase=8;
    }
    if(now>=query.verify.deadline_us)return fault(AUDIO_E_TIMEOUT);
    if(query.pending_handle && !query.read_done)return AUDIO_E_BUSY;
    audio_result r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fault(r);
    r=ws63_native_ssap_local_idle(query.lcid,query.generation);if(r!=AUDIO_OK)return r==AUDIO_E_BUSY?r:fault(r);
    if(query.fault)return query.fault;
    uint64_t fresh=uapi_tcxo_get_us();
    if(fresh<now)return fault(AUDIO_E_STALE);
    now=query.last_us=fresh;
    if(now>=query.verify.deadline_us)return fault(AUDIO_E_TIMEOUT);
    const audio_as_peer_selection *s=&query.cache.selection;
    const audio_as_peer_endpoint *ep=query.verify.step?&s->transmit:&s->receive;
    if(query.pending_handle) {
        const audio_as_sle_qos q={.interval_us=f->interval_us,.maximum_sdu=f->sdu_bytes,
            .transport_ms=AUDIO_WS63_TRANSPORT_MS,.buffer_ms=AUDIO_WS63_BUFFER_MS,.set_id=1,.group_id=1};
        r=query.read_status?AUDIO_E_DATA:audio_as_peer_check_ap(query.read,query.read_length,ep,f,&q,
            query.verify.step?local_media:query.media,1);
        verify_save(r,now);
        if(r!=AUDIO_OK)return fault(r);
        unsigned key=osal_irq_lock();query.pending_handle=0;query.read_done=0;osal_irq_restore(key);
        ++query.verify.step;
        if(query.verify.step==2) { query.verify.done=1;query.phase=5;return AUDIO_OK; }
        ep=&s->transmit;
    }
    query.verify.request_us=now;return peer_read_issue(ep->ap_handle);
}
#endif
audio_result audio_service_peer_client_cancel(void)
{
    if(!owner())return AUDIO_E_CONTEXT;
    if(!query.active || !query.connected)return AUDIO_E_STATE;
    (void)fault(AUDIO_E_CANCELLED);return AUDIO_OK;
}
static void report_properties(const char *tag,const audio_as_peer_cache *c)
{
    static const char hex[]="0123456789abcdef";
    for(size_t i=0;i<c->database.count;++i) {
        const audio_as_peer_property *p=&c->properties[i];
        for(size_t j=0;j<p->length;++j) { query.hex[2*j]=hex[p->value[j]>>4];query.hex[2*j+1]=hex[p->value[j]&15u]; }
        query.hex[2*p->length]=0;
        osal_printk("[AUDIOCTRL] %s generation=%u service=%04x uuid=%04x handle=%u operations=%u length=%u value=%s irq=0\r\n",
            tag,query.generation,p->service,p->uuid,p->handle,c->operations[i],(unsigned)p->length,query.hex);
    }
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
#ifdef WS63_AUDIO_PEER_SESSION
    static const char media_hex[]="0123456789abcdef";
    for(unsigned i=0;i<query.media_sampled;++i) {
        query.hex[2*i]=media_hex[query.media_wire[i]>>4];query.hex[2*i+1]=media_hex[query.media_wire[i]&15u];
    }
    query.hex[2*query.media_sampled]=0;
    osal_printk("[AUDIOCTRL] PEER_MEDIA version=1 generation=%u first=%u last=%u uuid=106f handle=%u length=%u sampled=%u status=%u media=%u value=%s request_us=%llu verified_us=%llu irq=0 scope=source-instance-not-authentication\r\n",
        query.generation,query.media_first,query.media_last,query.media_handle,query.media_length,query.media_sampled,
        query.media_status,query.media,query.hex,(unsigned long long)query.media_request_us,(unsigned long long)query.media_verified_us);
    osal_printk("[AUDIOCTRL] PEER_VERIFY version=1 parent=%u generation=%u token=%u used=%u overflow=%u step=%u done=%u begin_us=%llu deadline_us=%llu irq=0\r\n",
        query.generation,query.verify.generation,query.verify.token,query.verify.used,query.verify.overflow,
        query.verify.step,query.verify.done,(unsigned long long)query.verify.begin_us,(unsigned long long)query.verify.deadline_us);
    const audio_as_peer_cache *prepared=&query.prepare.cache;
    osal_printk("[AUDIOCTRL] PEER_PREPARE version=1 parent=%u revision=%u generation=%u token=%u jobs=%u properties=%u reads=%u bytes=%u done=%u begin_us=%llu deadline_us=%llu finished_us=%llu irq=0 scope=latest-request-revalidation-not-rediscovery\r\n",
        query.generation,c->revision,query.prepare.generation,query.prepare.token,query.prepare.jobs,
        (unsigned)prepared->database.count,prepared->read_count,prepared->used,query.prepare.done,
        (unsigned long long)query.prepare.begin_us,(unsigned long long)query.prepare.deadline_us,(unsigned long long)query.prepare.finished_us);
    if(query.prepare.jobs) {
        for(unsigned i=0;i<query.prepare.media_sampled;++i) {
            query.hex[2*i]=media_hex[query.prepare.media_wire[i]>>4];query.hex[2*i+1]=media_hex[query.prepare.media_wire[i]&15u];
        }
        query.hex[2*query.prepare.media_sampled]=0;
        osal_printk("[AUDIOCTRL] PEER_PREPARE_MEDIA version=1 parent=%u generation=%u token=%u handle=%u length=%u sampled=%u status=%u value=%s request_us=%llu verified_us=%llu irq=0\r\n",
            query.generation,query.prepare.generation,query.prepare.token,query.media_handle,query.prepare.media_length,
            query.prepare.media_sampled,query.prepare.media_status,query.hex,
            (unsigned long long)query.prepare.media_request_us,(unsigned long long)query.prepare.media_verified_us);
        report_properties("PEER_PREPARE_PROPERTY",prepared);
    }
#endif
#ifdef WS63_AUDIO_PEER_SESSION
    static const char hex[]="0123456789abcdef";
    for(unsigned i=0;i<query.verify.used;++i) {
        const verify_record *r=&query.verify.records[i];
        for(unsigned j=0;j<r->length;++j) { query.hex[2*j]=hex[r->bytes[j]>>4];query.hex[2*j+1]=hex[r->bytes[j]&15u]; }
        query.hex[2*r->length]=0;
        osal_printk("[AUDIOCTRL] PEER_AP_VERIFY version=1 parent=%u index=%u generation=%u token=%u direction=%u handle=%u length=%u status=%u result=%d request_us=%llu verified_us=%llu value=%s irq=0\r\n",
            query.generation,i,r->generation,r->token,r->index,r->handle,r->length,r->status,r->result,
            (unsigned long long)r->begin_us,(unsigned long long)r->end_us,query.hex);
    }
#endif
    report_properties("PEER_PROPERTY",c);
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
