#include "audio_ws63_profile.h"
#include "audio_service_properties.h"
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
#include "audio_service_catalog.h"
#include "audio_service_peer.h"
#endif
#include "audio_service_wire.h"
#include "ws63_native_service.h"
#include "ws63_native_ssap.h"
#include "ws63_native_work.h"
#include "soc_osal.h"
#include "sle_errcode.h"
#include <string.h>
#ifdef WS63_AUDIO_PEER_DISCOVERY
#include "audio_service_peer_client.h"
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_native_connection.h"
#include "tcxo.h"
#endif
#ifdef WS63_AUDIO_SERVICE_CONFIG
#include "audio_service_session.h"
enum { COUNT=10, RANGES=3, READ_QUEUE=4, VALUE_MAX=128 };
#else
enum { COUNT=8, RANGES=2, READ_QUEUE=4, VALUE_MAX=32 };
#endif
static const uint16_t ids[COUNT]={0x1015,0x1016,0x1019,0x101a,0x1077,0x101f,0x1020,0x1078
#ifdef WS63_AUDIO_SERVICE_CONFIG
    ,0x1063,0x106f
#endif
};
static const uint16_t services[RANGES]={0x0605,0x0606
#ifdef WS63_AUDIO_SERVICE_CONFIG
    ,0x0614
#endif
};
static unsigned range_of(unsigned index) { return index<2?0u:index<8?1u:2u; }
typedef struct { uint16_t conn;uint32_t generation;ssaps_req_read_cb_t request;errcode_t status; } pending_read;
static struct {
    uint16_t provisional,local[COUNT],remote[COUNT],first[RANGES],last[RANGES],conn;
    uint16_t media_provisional,lcid;
    uint8_t media_submitted,media_started,peer_media;
    errcode_t media_status;
    uint8_t started,submitted,ready,connected,phase,discovered,reading,read_done,index;
    uint8_t head,count,failed,read_length,read_bytes[VALUE_MAX];
    errcode_t start_status,discovery_status,read_status;
    pending_read queue[READ_QUEUE];
    uint32_t generation,cancelled,stale;
    long task;
    uint8_t active,local_failed,polling,bound;
#ifdef WS63_AUDIO_PARENT_AUTH
    struct {
        uint64_t deadline_us,last_us;
        audio_result fault;
        uint8_t state,issuing,index; /* 0unused,1waiting,2complete,3failed */
    } recheck;
#endif
} properties;
/* Connection notifications are produced by a native task distinct from the
 * owning SSAP Host task on hardware. Copy transitions; never adopt producer TID. */
static struct {
    struct { uint16_t conn;uint32_t generation;uint8_t connected; } events[4];
    unsigned head,count;
} connections;
extern void uuid_setu2(sle_uuid_t *,uint16_t);
static sle_uuid_t uuid(uint16_t value) { sle_uuid_t u;uuid_setu2(&u,value);return u; }
static uint16_t number(const sle_uuid_t *u)
{ return u->len==2?(uint16_t)(u->uuid[14]|((uint16_t)u->uuid[15]<<8)):0; }
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
enum { SOURCE_NONE,SOURCE_PRIMARY,SOURCE_PROPERTY,SOURCE_READ,SOURCE_DONE,
       SINK_PROPERTY,SINK_READ };
static struct {
    uint64_t deadline;
    uint16_t first,last,handle;
    uint8_t phase,finished,media;
    audio_result fault;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    audio_service_control_handles control;
    audio_service_sink_identity sink;
    uint16_t source_ap_handle;
    uint8_t sink_value[4];
#endif
} peer_source;
static int source_uuid(const sle_uuid_t *u,uint16_t want)
{
    sle_uuid_t canonical=uuid(want);
    return u->len==2 && !memcmp(u->uuid,canonical.uuid,sizeof(canonical.uuid));
}
static int source_end(errcode_t status)
{ return !status || status==0x0b || status==ERRCODE_SSAP_ENTRIES_NOT_FOUND; }
#endif
static int index_of(uint16_t value)
{ for(unsigned i=0;i<COUNT;i++)if(ids[i]==value)return (int)i;return -1; }
static audio_result add(uint8_t server,uint16_t service,uint16_t service_uuid,unsigned first,unsigned end)
{
    for(unsigned i=first;i<end;i++) {
        audio_result r=ws63_native_service_prepare(service_uuid,ids[i],WS63_SERVICE_PROPERTY);
        if(r!=AUDIO_OK)return r;
        ssaps_property_info_t info={.uuid=uuid(ids[i]),.permissions=SSAP_PERMISSION_READ|SSAP_PERMISSION_AUTHORIZATION_NEED,
            .operate_indication=SSAP_OPERATE_INDICATION_BIT_READ};
#ifdef WS63_AUDIO_QUERY_RESPONDER
        /* The SDK owns authentication for incoming reads; preserve normal
         * application authorization in addition to this native permission. */
        info.permissions |= SSAP_PERMISSION_AUTHENTICATION_NEED;
#endif
        uint16_t provisional;
        if(ssaps_add_property_sync(server,service,&info,&provisional))return AUDIO_E_RESOURCE;
    }
    return AUDIO_OK;
}
audio_result audio_service_properties_access(uint8_t server,uint16_t service)
{ return add(server,service,0x0605,0,2); }
audio_result audio_service_properties_ready(uint8_t server)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(properties.local_failed)return AUDIO_E_DATA;
    if(properties.ready)return AUDIO_OK;
    if(!properties.submitted) {
        sle_uuid_t service=uuid(0x0606);
        if(ssaps_add_service_sync(server,&service,true,&properties.provisional))return AUDIO_E_RESOURCE;
        audio_result r=add(server,properties.provisional,0x0606,2,8);if(r!=AUDIO_OK)return r;
        properties.submitted=1;
        if(ssaps_start_service(server,properties.provisional))return AUDIO_E_RESOURCE;
        return AUDIO_E_BUSY;
    }
    if(!properties.started)return AUDIO_E_BUSY;
    if(properties.start_status)return AUDIO_E_RESOURCE;
#ifdef WS63_AUDIO_SERVICE_CONFIG
    if(!properties.media_submitted) {
        sle_uuid_t service=uuid(0x0614);
        if(ssaps_add_service_sync(server,&service,true,&properties.media_provisional))return AUDIO_E_RESOURCE;
        audio_result r=add(server,properties.media_provisional,0x0614,8,COUNT);if(r!=AUDIO_OK)return r;
        properties.media_submitted=1;
        if(ssaps_start_service(server,properties.media_provisional))return AUDIO_E_RESOURCE;
        return AUDIO_E_BUSY;
    }
    if(!properties.media_started)return AUDIO_E_BUSY;
    if(properties.media_status)return AUDIO_E_RESOURCE;
#endif
    for(unsigned i=0;i<COUNT;i++) {
        audio_result r=ws63_native_service_resolve(services[range_of(i)],ids[i],&properties.local[i]);
        if(r!=AUDIO_OK)return r;
        osal_printk("[AUDIOCTRL] PCM_PROPERTY_LOCAL uuid=%04x handle=%u irq=%d\r\n",ids[i],properties.local[i],osal_in_interrupt());
    }
    properties.ready=1;return AUDIO_OK;
}
int audio_service_properties_started(uint8_t server,uint16_t handle,errcode_t status)
{
    (void)server;
#ifdef WS63_AUDIO_SERVICE_CONFIG
    if(properties.media_submitted && handle==properties.media_provisional) {
        unsigned k=osal_irq_lock();if(properties.media_started)properties.local_failed=1;
        properties.media_status=status;properties.media_started=1;osal_irq_restore(k);return 1;
    }
#endif
    if(!properties.submitted || handle!=properties.provisional)return 0;
    unsigned k=osal_irq_lock();
    if(properties.started)properties.local_failed=1;
    properties.start_status=status;properties.started=1;osal_irq_restore(k);return 1;
}
audio_result audio_service_properties_connection(uint16_t conn,int connected,uint32_t generation)
{
    if(osal_in_interrupt() || (properties.generation && osal_get_current_tid()!=properties.task))return AUDIO_E_CONTEXT;
    if(!generation)return AUDIO_E_ARGUMENT;
    if(!connected) {
        if(!properties.active || properties.conn!=conn || properties.generation!=generation)return AUDIO_E_STALE;
        properties.connected=0;
#ifdef WS63_AUDIO_PEER_DISCOVERY
        audio_service_peer_client_disconnected(conn,generation);
#endif
        return AUDIO_OK;
    }
    if(properties.active) {
        /* A duplicate connect notification is idempotent; never resurrect a
         * disconnected generation or overwrite its pending server requests. */
        return properties.connected && properties.conn==conn && properties.generation==generation?AUDIO_OK:AUDIO_E_BUSY;
    }
    if(generation<=properties.generation)return AUDIO_E_STALE;
    properties.generation=generation;properties.conn=conn;properties.active=properties.connected=1;properties.bound=0;
    properties.task=osal_get_current_tid();return AUDIO_OK;
}
audio_result audio_service_properties_post_connection(uint16_t conn,int connected,uint32_t generation)
{
    if(!generation || (connected!=0 && connected!=1))return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();
    if(connections.count==4) { osal_irq_restore(k);return AUDIO_E_QUEUE_FULL; }
    unsigned tail=(connections.head+connections.count)%4;
    connections.events[tail].conn=conn;connections.events[tail].generation=generation;
    connections.events[tail].connected=(uint8_t)connected;++connections.count;
    osal_irq_restore(k);return AUDIO_OK;
}
audio_result audio_service_properties_connections_poll(void)
{
    if(osal_in_interrupt() || (properties.generation && osal_get_current_tid()!=properties.task))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();unsigned budget=connections.count;osal_irq_restore(k);
    while(budget--) {
        k=osal_irq_lock();unsigned index=connections.head;
        uint16_t conn=connections.events[index].conn;uint32_t generation=connections.events[index].generation;
        int connected=connections.events[index].connected;
        connections.head=(index+1u)%4;--connections.count;osal_irq_restore(k);
        audio_result r=audio_service_properties_connection(conn,connected,generation);
        if(r!=AUDIO_OK && !(r==AUDIO_E_STALE && !connected))return r;
    }
    return AUDIO_OK;
}
static audio_result retire_cache(void)
{
    unsigned k=osal_irq_lock();
    if(connections.count) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    properties.cancelled+=properties.count;
    properties.head=properties.count=properties.active=properties.phase=properties.discovered=0;
    properties.reading=properties.read_done=properties.index=properties.failed=properties.read_length=properties.peer_media=0;
#ifdef WS63_AUDIO_PARENT_AUTH
    memset(&properties.recheck,0,sizeof(properties.recheck));
#endif
    properties.discovery_status=properties.read_status=0;
    memset(properties.remote,0,sizeof(properties.remote));memset(properties.first,0,sizeof(properties.first));
    memset(properties.last,0,sizeof(properties.last));memset(properties.queue,0,sizeof(properties.queue));
    memset(properties.read_bytes,0,sizeof(properties.read_bytes));
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
    memset(&peer_source,0,sizeof(peer_source));
#endif
    osal_irq_restore(k);
    /* Keep local handles, service-registration failures and generation history. */
    return AUDIO_OK;
}
audio_result audio_service_properties_retire(uint16_t conn,uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || (properties.generation && osal_get_current_tid()!=properties.task) || properties.polling)return AUDIO_E_CONTEXT;
    if(!generation || properties.generation!=generation || properties.conn!=conn || !properties.bound || properties.lcid!=lcid)return AUDIO_E_STALE;
    if(properties.connected)return AUDIO_E_BUSY;
    audio_result r=ws63_native_ssap_quiescent(lcid,generation);if(r!=AUDIO_OK)return r;
#ifdef WS63_AUDIO_PEER_DISCOVERY
    if(audio_service_peer_client_active()) {
        r=audio_service_peer_client_retire(conn,lcid,generation);if(r!=AUDIO_OK)return r;
    }
#endif
    return retire_cache();
}
static __attribute__((noinline)) audio_result retire_never_connected(uint16_t conn,
    uint32_t generation,const uint8_t peer[6])
{
    /* The SDK can terminate an attempt with unassigned connFFFF and no
     *CONNECTED cache. Do not invent that cache or erase a different epoch.
     *An inactive older cache is either initial state or already retired. */
    if(conn!=UINT16_MAX || properties.active || generation<=properties.generation)return AUDIO_E_STALE;
    audio_result r=ws63_native_ssap_watch_quiescent(peer,generation);
    if(r!=AUDIO_OK)return r; /* proves exact pre-watch and its Host owner */
    unsigned k=osal_irq_lock();
    /* A notification may have arrived while native quiet was checked. The
     *Host must process it first; failure must not publish a half tombstone. */
    if(properties.active || generation<=properties.generation || properties.polling ||
       properties.count || properties.reading || connections.count)r=AUDIO_E_BUSY;
    else {
        r=retire_cache();
        if(r==AUDIO_OK) {
            properties.generation=generation;properties.conn=UINT16_MAX;
            properties.task=osal_get_current_tid();properties.bound=0;properties.lcid=0;
        }
    }
    osal_irq_restore(k);return r;
}
audio_result audio_service_properties_retire_unbound(uint16_t conn,uint32_t generation,const uint8_t peer[6])
{
    if(osal_in_interrupt() || (properties.generation && osal_get_current_tid()!=properties.task) || properties.polling)return AUDIO_E_CONTEXT;
    if(!peer || !generation)return AUDIO_E_ARGUMENT;
    if(properties.generation!=generation || properties.conn!=conn)
        return retire_never_connected(conn,generation,peer);
    if(properties.bound)return AUDIO_E_STATE;
    if(properties.connected)return AUDIO_E_BUSY;
    audio_result r=ws63_native_ssap_watch_quiescent(peer,generation);if(r!=AUDIO_OK)return r;
    return retire_cache();
}
audio_result audio_service_properties_bind(uint16_t conn,uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || osal_get_current_tid()!=properties.task)return AUDIO_E_CONTEXT;
    if(!properties.active || !properties.connected || conn!=properties.conn || generation!=properties.generation)return AUDIO_E_STALE;
    if(properties.bound)return AUDIO_E_BUSY;
    properties.lcid=lcid;properties.bound=1;return AUDIO_OK;
}
static int current(uint16_t conn)
{ return properties.active && properties.connected && conn==properties.conn; }
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
audio_result audio_service_properties_peer_sink(uint16_t lcid,uint32_t generation,uint8_t media,
    audio_service_sink_identity *out)
{
    if(!out || !media)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || osal_get_current_tid()!=properties.task)return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    audio_result r=AUDIO_OK;
    if(!properties.active || !properties.connected || !properties.bound || properties.lcid!=lcid ||
       properties.generation!=generation)r=AUDIO_E_STALE;
    else if(peer_source.fault)r=peer_source.fault;
    else if(peer_source.phase!=SOURCE_DONE || !peer_source.sink.ap)r=AUDIO_E_STATE;
    else if(media!=peer_source.media)r=AUDIO_E_DATA;
    else *out=peer_source.sink;
    osal_irq_restore(key);
    return r;
}
#endif
audio_result __attribute__((noinline)) audio_service_properties_query_peer_source(uint8_t client,uint16_t conn,
    uint32_t generation,uint64_t now_ms,uint8_t *media)
{
    enum { QUERY_MS=2000 };
    if(osal_in_interrupt() || osal_get_current_tid()!=properties.task)return AUDIO_E_CONTEXT;
    if(!media || !generation || now_ms>UINT64_MAX-QUERY_MS)return AUDIO_E_ARGUMENT;
    unsigned key=osal_irq_lock();
    audio_result result=AUDIO_E_BUSY;
    uint8_t issue=SOURCE_NONE;
    uint16_t first=0,last=0;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    /* The peer observes 106f as its signal to configure our sink. Resolve
     * 0605 method/event, then its readable 1016 before sending that read.
     * One primary query, one outstanding request and one absolute deadline. */
    if(current(conn) && properties.generation==generation && properties.bound && !peer_source.fault &&
       peer_source.finished && peer_source.handle && now_ms<peer_source.deadline &&
       (peer_source.phase==SOURCE_PROPERTY || peer_source.phase==SINK_PROPERTY ||
        peer_source.phase==SINK_READ || peer_source.phase==SOURCE_READ)) {
        uint16_t lcid=properties.lcid;
        uint8_t phase=peer_source.phase;
        audio_service_control_handles control;
        first=peer_source.first;last=peer_source.last;
        osal_irq_restore(key);
        result=phase==SOURCE_PROPERTY?audio_service_catalog_peer_control(lcid,generation,first,last):AUDIO_OK;
        if(result==AUDIO_OK)result=audio_service_catalog_peer_handles(lcid,generation,&control);
        key=osal_irq_lock();
        if(!current(conn) || properties.generation!=generation || properties.lcid!=lcid || !properties.bound) {
            osal_irq_restore(key);return AUDIO_E_STALE;
        }
        if(result!=AUDIO_OK) {
            if(result!=AUDIO_E_BUSY)peer_source.fault=result;
            osal_irq_restore(key);return result;
        }
        peer_source.control=control;
    }
#endif
    if(!current(conn) || properties.generation!=generation || !properties.bound)result=AUDIO_E_STALE;
    else if(peer_source.fault)result=peer_source.fault;
    else if(peer_source.phase==SOURCE_DONE) {
        *media=peer_source.media;
        result=AUDIO_OK;
    } else if(peer_source.phase==SOURCE_NONE) {
        peer_source.deadline=now_ms+QUERY_MS;
        issue=SOURCE_PRIMARY;first=1;last=UINT16_MAX;
    } else if(now_ms>=peer_source.deadline)result=peer_source.fault=AUDIO_E_TIMEOUT;
    else if(peer_source.finished) {
        if(peer_source.phase==SOURCE_PRIMARY && peer_source.first) {
            issue=SOURCE_PROPERTY;first=peer_source.first;last=peer_source.last;
        } else if(peer_source.phase==SOURCE_PROPERTY && peer_source.handle) {
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
            issue=SINK_PROPERTY;first=peer_source.control.first;last=peer_source.control.last;
        } else if(peer_source.phase==SINK_PROPERTY && peer_source.sink.handle) {
            issue=SINK_READ;first=peer_source.sink.handle;last=0;
        } else if(peer_source.phase==SINK_READ) {
            /* FangGe's unconfigured AP2 uses table-2 group 2, AP 2. This
             * profile is narrower than generic AP discovery. Neither ID
             * denotes the 106f media instance or an IOB group. */
            audio_as_peer_ap ap;
            if(audio_as_peer_decode_ap(peer_source.sink_value,sizeof(peer_source.sink_value),&ap)!=AUDIO_OK ||
               ap.group!=2 || ap.id!=2 || ap.content_length) {
                peer_source.fault=AUDIO_E_DATA;
                osal_irq_restore(key);return AUDIO_E_DATA;
            }
            peer_source.sink.group=ap.group;peer_source.sink.ap=ap.id;
            last=0;
#endif
            issue=SOURCE_READ;first=peer_source.handle;
        } else if(peer_source.phase==SOURCE_READ && peer_source.media) {
            peer_source.phase=SOURCE_DONE;
            *media=peer_source.media;
            result=AUDIO_OK;
        } else result=peer_source.fault=AUDIO_E_DATA;
    }
    if(issue) {
        peer_source.phase=issue;
        peer_source.finished=0;
    }
    osal_irq_restore(key);
    if(!issue)return result;
    errcode_t rc;
    int read_value=issue==SOURCE_READ;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    read_value=read_value || issue==SINK_READ;
#endif
    if(read_value)rc=ssapc_read_req(client,conn,first,SSAP_PROPERTY_TYPE_VALUE);
    else {
        ssapc_find_structure_param_t find={
            .type=issue==SOURCE_PRIMARY?SSAP_FIND_TYPE_PRIMARY_SERVICE:SSAP_FIND_TYPE_PROPERTY,
            .start_hdl=first,.end_hdl=last};
        rc=ssapc_find_structure(client,conn,&find);
    }
    osal_printk("[AUDIOCTRL] PEER_SOURCE_REQUEST generation=%u conn=%u phase=%u first=%u last=%u rc=%u irq=0\r\n",
        generation,conn,issue,first,last,rc);
    if(!rc)return AUDIO_E_BUSY;
    key=osal_irq_lock();peer_source.fault=AUDIO_E_RESOURCE;osal_irq_restore(key);
    return AUDIO_E_RESOURCE;
}
#endif
void audio_service_properties_service(const ssapc_find_service_result_t *p,errcode_t status)
{
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
    unsigned key=osal_irq_lock();
    if(properties.connected && peer_source.phase==SOURCE_PRIMARY && p && source_uuid(&p->uuid,0x0614)) {
        if(peer_source.finished || status || peer_source.first || !p->start_hdl || p->end_hdl<=p->start_hdl)
            peer_source.fault=AUDIO_E_DATA;
        else { peer_source.first=p->start_hdl;peer_source.last=p->end_hdl; }
    }
    osal_irq_restore(key);
    return;
#endif
#ifdef WS63_AUDIO_PEER_DISCOVERY
    if(audio_service_peer_client_active()) { audio_service_peer_client_service(p,status);return; }
#endif
    if(!properties.active || !properties.connected || !p || status)return;
    uint16_t id=number(&p->uuid);unsigned i;
    for(i=0;i<RANGES;i++)if(id==services[i])break;
    if(i==RANGES)return;
    unsigned k=osal_irq_lock();
    if(properties.first[i] || !p->start_hdl || p->end_hdl<=p->start_hdl)properties.failed=1;
    properties.first[i]=p->start_hdl;properties.last[i]=p->end_hdl;osal_irq_restore(k);
    osal_printk("[AUDIOCTRL] PCM_PROPERTY_SERVICE uuid=%04x first=%u last=%u irq=%d\r\n",id,p->start_hdl,p->end_hdl,osal_in_interrupt());
}
void audio_service_properties_found(uint8_t client,uint16_t conn,ssapc_find_property_result_t *p,errcode_t status)
{
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
    unsigned key=osal_irq_lock();
    if(client==0 && current(conn) && peer_source.phase==SOURCE_PROPERTY && p && source_uuid(&p->uuid,0x106f)) {
        if(peer_source.finished || status || peer_source.handle || p->handle<=peer_source.first ||
           p->handle>peer_source.last || !(p->operate_indication&SSAP_OPERATE_INDICATION_BIT_READ))
            peer_source.fault=AUDIO_E_DATA;
        else peer_source.handle=p->handle;
    }
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    if(client==0 && current(conn) && !peer_source.fault && p &&
       (source_uuid(&p->uuid,0x1016) || source_uuid(&p->uuid,0x1015))) {
        const audio_service_control_handles *control=&peer_source.control;
        int sink=number(&p->uuid)==0x1016;
        if(peer_source.phase!=SINK_PROPERTY || peer_source.finished || status ||
           p->handle<=control->first || p->handle>control->last ||
           p->handle==control->method || p->handle==control->event ||
           p->handle==peer_source.source_ap_handle || p->handle==peer_source.sink.handle ||
           (sink && (peer_source.sink.handle || !(p->operate_indication&SSAP_OPERATE_INDICATION_BIT_READ))) ||
           (!sink && peer_source.source_ap_handle))peer_source.fault=AUDIO_E_DATA;
        else if(sink)peer_source.sink.handle=p->handle;
        else peer_source.source_ap_handle=p->handle;
    }
#endif
    osal_irq_restore(key);
    return;
#endif
#ifdef WS63_AUDIO_PEER_DISCOVERY
    if(audio_service_peer_client_active()) { audio_service_peer_client_found(client,conn,p,status);return; }
#endif
    (void)client;
    unsigned k=osal_irq_lock();
    if(!current(conn)) { ++properties.stale;osal_irq_restore(k);return; }
    int i=p?index_of(number(&p->uuid)):-1;
    unsigned range=properties.phase?properties.phase-1u:0;
    if(status || !p || conn!=properties.conn || (properties.phase<1 || properties.phase>RANGES) || i<0 ||
       range!=range_of((unsigned)i) || properties.remote[i] || p->handle<=properties.first[range] ||
       p->handle>properties.last[range] || p->operate_indication!=1 || p->descriptors_count)properties.failed=1;
    else properties.remote[i]=p->handle;
    osal_irq_restore(k);
}
void audio_service_properties_discovered(uint8_t client,uint16_t conn,ssapc_find_structure_result_t *p,errcode_t status)
{
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
    unsigned key=osal_irq_lock();
    int property=peer_source.phase==SOURCE_PROPERTY;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    property=property || peer_source.phase==SINK_PROPERTY;
#endif
    if(client==0 && current(conn) && p &&
       ((peer_source.phase==SOURCE_PRIMARY && p->type==SSAP_FIND_TYPE_PRIMARY_SERVICE) ||
        (property && p->type==SSAP_FIND_TYPE_PROPERTY))) {
        if(peer_source.finished || !source_end(status))peer_source.fault=AUDIO_E_DATA;
        peer_source.finished=1;
    }
    osal_irq_restore(key);
    ws63_native_work_notify_control();
    return;
#endif
#ifdef WS63_AUDIO_PEER_DISCOVERY
    if(audio_service_peer_client_active()) { audio_service_peer_client_discovered(client,conn,p,status);return; }
#endif
    (void)client;
    if(!p || p->type!=SSAP_FIND_TYPE_PROPERTY)return;
    unsigned k=osal_irq_lock();
    if(!current(conn)) { ++properties.stale;osal_irq_restore(k);return; }
    if(conn!=properties.conn || properties.discovered || (properties.phase<1 || properties.phase>RANGES))properties.failed=1;
    properties.discovered=1;properties.discovery_status=status;osal_irq_restore(k);
    ws63_native_work_notify_control();
}
void audio_service_properties_read(uint8_t client,uint16_t conn,ssapc_handle_value_t *p,errcode_t status)
{
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
    unsigned key=osal_irq_lock();
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    /* The SDK reserves read_data.handle/type. Serial requests, connection
     * retirement and the active phase own this bounded callback copy. */
    if(client==0 && current(conn) && !peer_source.fault && peer_source.phase==SINK_READ) {
        if(peer_source.finished || status || !p || !p->data || p->data_len!=sizeof(peer_source.sink_value))
            peer_source.fault=AUDIO_E_DATA;
        else memcpy(peer_source.sink_value,p->data,sizeof(peer_source.sink_value));
        peer_source.finished=1;
    }
#endif
    if(client==0 && current(conn) && peer_source.phase==SOURCE_READ) {
        if(peer_source.finished || status || !p || p->data_len!=1 || !p->data || !p->data[0])
            peer_source.fault=AUDIO_E_DATA;
        else peer_source.media=p->data[0];
        peer_source.finished=1;
    }
    osal_irq_restore(key);
    ws63_native_work_notify_control();
    return;
#endif
#ifdef WS63_AUDIO_PEER_DISCOVERY
    if(audio_service_peer_client_active()) { audio_service_peer_client_read(client,conn,p,status);return; }
#endif
    (void)client;
    unsigned k=osal_irq_lock();
    if(!current(conn)) { ++properties.stale;osal_irq_restore(k);return; }
#ifdef WS63_AUDIO_PARENT_AUTH
    if(properties.recheck.state && (osal_in_interrupt() || client!=0)) {
        properties.failed=1;osal_irq_restore(k);return;
    }
#endif
    /* SDK explicitly reserves read_data.handle/type; serialize one request and
     * correlate by active connection/pending phase instead of trusting them. */
    if(!properties.reading || properties.read_done || conn!=properties.conn || !p ||
       p->data_len>sizeof(properties.read_bytes) || (p->data_len && !p->data))properties.failed=1;
    else { properties.read_length=(uint8_t)p->data_len;if(p->data_len)memcpy(properties.read_bytes,p->data,p->data_len); }
    properties.read_status=status;properties.read_done=1;osal_irq_restore(k);
    /* The copied result remains owned here. Only wake the existing bridge;
     * validation/next request still run on the serialized Host poll. */
    ws63_native_work_notify_control();
}
void audio_service_properties_request(uint8_t server,uint16_t conn,ssaps_req_read_cb_t *p,errcode_t status)
{
    (void)server;
    unsigned k=osal_irq_lock();
    if(!current(conn)) { ++properties.stale;osal_irq_restore(k);return; }
    if(!p || properties.count==READ_QUEUE)properties.failed=1;
    else {
        unsigned tail=(properties.head+properties.count)%READ_QUEUE;
        properties.queue[tail]=(pending_read){conn,properties.generation,*p,status};++properties.count;
    }
    osal_irq_restore(k);
    ws63_native_work_notify_control();
}
static audio_result value(unsigned i,const uint16_t *handles,uint8_t *out,size_t *length)
{
#ifdef WS63_AUDIO_SERVICE_CONFIG
    if(i==8) { const char *name=audio_service_session_name();*length=strlen(name);memcpy(out,name,*length);return AUDIO_OK; }
    if(i==9) { out[0]=audio_service_session_media();*length=1;return AUDIO_OK; }
    if(i<2 && handles==properties.local)return audio_service_session_ap((uint8_t)(i+1u),out,VALUE_MAX,length);
#endif
    if(i<2)return audio_as_encode_unconfigured_ap((uint8_t)(i+1u),(uint8_t)(i+1u),out,32,length);
    if(i==2 || i==5)return audio_as_encode_group(i==2?1:2,handles[i+1],handles[i+2],out,32,length);
    if(i==3 || i==6)return audio_as_encode_capability(AUDIO_WS63_PCM_CAPACITY,1,out,32,length);
    out[0]=1;out[1]=out[2]=out[3]=0;*length=4;return AUDIO_OK;
}
/* Peer capability is a set, not a copy of our declaration. This only checks
 * the current compiled PCM request and undefined stream-purpose bit0. It does
 * not publish extra peer formats as local capabilities or bypass configuration,
 * parent identity/security, live scheduler or resource admission. AP/layout and
 * other property checks remain the explicit fixed-peer fixture until D2b. */
static audio_result peer_capability(void)
{
    audio_pcm_format format=audio_pcm_default_format();
    return audio_as_check_capability(properties.read_bytes,properties.read_length,&format,1);
}
audio_result audio_service_properties_poll(void)
{
    if(osal_in_interrupt() || properties.polling || (properties.generation && osal_get_current_tid()!=properties.task))return AUDIO_E_CONTEXT;
    unsigned k=osal_irq_lock();
    if(properties.failed || properties.local_failed) { osal_irq_restore(k);return AUDIO_E_DATA; }
    /* Retain copied request IDs until actual native teardown is certified.
     * Never send an error via a stale ID after disconnect or LCID reuse. */
    if(!properties.connected) { osal_irq_restore(k);return AUDIO_OK; }
    if(!properties.count) { osal_irq_restore(k);return AUDIO_OK; }
    pending_read read=properties.queue[properties.head];
    properties.head=(uint8_t)((properties.head+1u)%READ_QUEUE);--properties.count;
    int connected=current(read.conn) && read.generation==properties.generation;osal_irq_restore(k);
    if(!connected) { ++properties.stale;return AUDIO_OK; }
    uint8_t response[VALUE_MAX],error=0;size_t length=0;unsigned i;
    for(i=0;i<COUNT;i++)if(properties.local[i]==read.request.handle)break;
    if(!read.request.need_rsp)return AUDIO_OK; /* native handled unclaimed normal read */
    if(read.status || !connected || !properties.ready)error=9;
    else if(i==COUNT)error=4;
    else if(read.request.type!=SSAP_PROPERTY_TYPE_VALUE || !read.request.need_authorize)error=6;
    else if(value(i,properties.local,response,&length)!=AUDIO_OK)error=5;
    properties.polling=1;
    audio_result r=ws63_native_service_respond(read.request.request_id,error,response,(uint16_t)length);
    properties.polling=0;
    osal_printk("[AUDIOCTRL] PCM_PROPERTY_SERVE handle=%u request=%u status=%u length=%u result=%d irq=%d\r\n",
        read.request.handle,read.request.request_id,error,(unsigned)length,r,osal_in_interrupt());
    return r;
}
audio_result audio_service_properties_peer(uint8_t client,uint16_t conn)
{
    if(!current(conn))return AUDIO_E_STATE;
    if(properties.failed || properties.local_failed)return AUDIO_E_DATA;
    if(properties.phase==RANGES+2)return AUDIO_OK;
    if(!properties.phase || (properties.phase<RANGES && properties.discovered)) {
        unsigned range=properties.phase;
        if(properties.phase && properties.discovery_status && properties.discovery_status!=0x0b)return AUDIO_E_DATA;
        if(!properties.first[range])return AUDIO_E_DATA;
        ssapc_find_structure_param_t find={.type=SSAP_FIND_TYPE_PROPERTY,.start_hdl=properties.first[range],.end_hdl=properties.last[range]};
        properties.discovered=0;properties.phase=(uint8_t)(range+1u);
        if(ssapc_find_structure(client,conn,&find))return AUDIO_E_RESOURCE;
        return AUDIO_E_BUSY;
    }
    if(properties.phase<RANGES || (properties.phase==RANGES && !properties.discovered))return AUDIO_E_BUSY;
    if(properties.phase==RANGES) {
        if(properties.discovery_status && properties.discovery_status!=0x0b)return AUDIO_E_DATA;
        for(unsigned i=0;i<COUNT;i++)if(!properties.remote[i])return AUDIO_E_DATA;
        properties.phase=RANGES+1;
    }
    if(properties.reading) {
        if(!properties.read_done)return AUDIO_E_BUSY;
        uint8_t expected[VALUE_MAX];size_t length=properties.read_length;
        audio_result r;
        if(properties.index==3 || properties.index==6)r=peer_capability();
        else {
            r=value(properties.index,properties.remote,expected,&length);
#ifdef WS63_AUDIO_SERVICE_CONFIG
            if(properties.index==9) {
                if(properties.read_length!=1 || !properties.read_bytes[0])return AUDIO_E_DATA;
                properties.peer_media=properties.read_bytes[0];expected[0]=properties.peer_media;
            }
#endif
            if(r==AUDIO_OK && (length!=properties.read_length || memcmp(expected,properties.read_bytes,length)))r=AUDIO_E_DATA;
        }
        if(properties.read_status)return AUDIO_E_DATA;
        if(r!=AUDIO_OK)return r;
        osal_printk("[AUDIOCTRL] PCM_PROPERTY_READ uuid=%04x handle=%u length=%u value=",ids[properties.index],properties.remote[properties.index],(unsigned)length);
        for(unsigned i=0;i<length;i++)osal_printk("%02x",properties.read_bytes[i]);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
        ++properties.index;properties.reading=properties.read_done=0;
    }
    if(properties.index==COUNT) { properties.phase=RANGES+2;return AUDIO_OK; }
    properties.reading=1;
    if(ssapc_read_req(client,conn,properties.remote[properties.index],SSAP_PROPERTY_TYPE_VALUE))return AUDIO_E_RESOURCE;
    return AUDIO_E_BUSY;
}

#ifdef WS63_AUDIO_PEER_DISCOVERY
audio_result audio_service_properties_discovery_begin(uint8_t client,uint16_t conn,uint32_t generation,
    const audio_pcm_format *format,uint8_t directions,uint64_t now)
{
    if(osal_in_interrupt() || properties.task!=osal_get_current_tid() || properties.polling)return AUDIO_E_CONTEXT;
    if(!current(conn) || !properties.bound || properties.phase || properties.reading || properties.read_done)return AUDIO_E_STATE;
    if(properties.generation!=generation)return AUDIO_E_STALE;
    return audio_service_peer_client_begin(client,conn,properties.lcid,generation,format,directions,now);
}
audio_result audio_service_properties_discovery_poll(uint64_t now)
{ return audio_service_peer_client_poll(now); }
audio_result audio_service_properties_discovery_snapshot(uint32_t generation,audio_as_peer_selection *out,uint32_t *revision)
{ return audio_service_peer_client_snapshot(generation,out,revision); }
#ifdef WS63_AUDIO_PEER_SESSION
audio_result audio_service_properties_discovery_media(uint32_t generation,uint8_t *out)
{ return audio_service_peer_client_media(generation,out); }
audio_result audio_service_properties_discovery_prepare(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *format,uint8_t media,uint64_t now)
{ return audio_service_peer_client_prepare(parent,revision,generation,token,format,media,now); }
audio_result audio_service_properties_discovery_verify(uint32_t parent,uint32_t revision,
    uint32_t generation,uint32_t token,const audio_pcm_format *format,uint8_t media,uint64_t now)
{ return audio_service_peer_client_verify(parent,revision,generation,token,format,media,now); }
#endif
#endif

#ifdef WS63_AUDIO_SERVICE_CONFIG
uint8_t audio_service_properties_peer_media(void) { return properties.active && properties.connected?properties.peer_media:0; }
audio_result audio_service_properties_check_ap(uint8_t client,uint16_t conn,uint8_t ap,
    const uint8_t *expected,size_t length,unsigned step)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(!current(conn) || properties.phase!=RANGES+2 || ap<1 || ap>2 || !expected || length>VALUE_MAX)return AUDIO_E_STATE;
#ifdef WS63_AUDIO_PARENT_AUTH
    if(properties.recheck.state)return AUDIO_E_BUSY;
#endif
    if(!properties.reading) {
        properties.reading=1;properties.read_done=0;
        if(ssapc_read_req(client,conn,properties.remote[ap-1u],SSAP_PROPERTY_TYPE_VALUE))return AUDIO_E_RESOURCE;
        return AUDIO_E_BUSY;
    }
    if(!properties.read_done)return AUDIO_E_BUSY;
    if(properties.failed || properties.read_status || properties.read_length!=length || memcmp(expected,properties.read_bytes,length))return AUDIO_E_DATA;
    osal_printk("[AUDIOCTRL] PCM_AP_READ step=%u ap=%u length=%u value=",step,ap,(unsigned)length);
    for(unsigned i=0;i<length;i++)osal_printk("%02x",properties.read_bytes[i]);
    osal_printk(" irq=%d\r\n",osal_in_interrupt());
    properties.reading=properties.read_done=0;return AUDIO_OK;
}
#endif

#ifdef WS63_AUDIO_PARENT_AUTH
static audio_result recheck_fail(audio_result reason)
{
    if(!properties.recheck.fault)properties.recheck.fault=reason;
    properties.recheck.state=3;return properties.recheck.fault;
}
static audio_result recheck_identity(uint16_t conn,uint32_t generation)
{
    if(osal_in_interrupt() || properties.task!=osal_get_current_tid() || properties.polling)return AUDIO_E_CONTEXT;
    if(!generation || generation!=properties.generation || conn!=properties.conn)return AUDIO_E_STALE;
    if(!current(conn) || !properties.bound || properties.phase!=RANGES+2)return AUDIO_E_STATE;
    return AUDIO_OK;
}
audio_result audio_service_properties_recheck_begin(uint8_t client,uint16_t conn,
    uint32_t generation,uint16_t id,uint64_t now)
{
    audio_result r=recheck_identity(conn,generation);if(r!=AUDIO_OK)return r;
    if(now>UINT64_MAX-2000000u)return AUDIO_E_ARGUMENT;
    int index=index_of(id);if(index!=3 && index!=6)return AUDIO_E_UNSUPPORTED;
    if(properties.failed || properties.local_failed)return AUDIO_E_DATA;
    if(properties.recheck.state || properties.reading || properties.read_done)return AUDIO_E_BUSY;
    /* Group14 callbacks can preempt their SDK producer. Wait for the original
     * consumer/free AND returning producer before reusing a tokenless read slot. */
    r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return r;
    unsigned k=osal_irq_lock();
    if(properties.failed || properties.local_failed) { osal_irq_restore(k);return AUDIO_E_DATA; }
    properties.recheck.index=(uint8_t)index;properties.recheck.deadline_us=now+2000000u;
    properties.recheck.last_us=now;properties.recheck.state=1;properties.recheck.issuing=1;
    properties.read_length=0;properties.read_status=0;properties.reading=1;properties.read_done=0;
    osal_irq_restore(k);
    errcode_t accepted=ssapc_read_req(client,conn,properties.remote[index],SSAP_PROPERTY_TYPE_VALUE);
    k=osal_irq_lock();properties.recheck.issuing=0;
    r=accepted?recheck_fail(AUDIO_E_RESOURCE):AUDIO_OK;
    osal_irq_restore(k);
    osal_printk("[AUDIOCTRL] PCM_PROPERTY_RECHECK_REQUEST generation=%u conn=%u uuid=%04x handle=%u accepted=%u irq=0\r\n",
        generation,conn,id,properties.remote[index],accepted==0);
    return r;
}
audio_result audio_service_properties_recheck_poll(uint16_t conn,uint32_t generation,uint64_t now)
{
    audio_result r=recheck_identity(conn,generation);if(r!=AUDIO_OK)return r;
    if(properties.recheck.issuing)return AUDIO_E_BUSY;
    if(!properties.recheck.state)return AUDIO_E_STATE;
    if(properties.recheck.fault)return properties.recheck.fault;
    if(properties.failed || properties.local_failed)return recheck_fail(AUDIO_E_DATA);
    if(now<properties.recheck.last_us)return recheck_fail(AUDIO_E_STALE);
    properties.recheck.last_us=now;
    if(properties.recheck.state==2)return AUDIO_OK;
    if(now>=properties.recheck.deadline_us)return recheck_fail(AUDIO_E_TIMEOUT);
    if(!properties.read_done)return AUDIO_E_BUSY;
    r=ws63_native_connection_quiescent();if(r!=AUDIO_OK)return r;
    /* Re-read time and callback fault after the native drain, which may allow
     * task preemption. Old caller time cannot revive a late completion. */
    unsigned k=osal_irq_lock();uint64_t current_us=uapi_tcxo_get_us();
    if(current_us<now)r=recheck_fail(AUDIO_E_STALE);
    else if(current_us>=properties.recheck.deadline_us)r=recheck_fail(AUDIO_E_TIMEOUT);
    else if(properties.failed || properties.local_failed)r=recheck_fail(AUDIO_E_DATA);
    if(r!=AUDIO_OK) { osal_irq_restore(k);return r; }
    properties.recheck.last_us=current_us;
    /* Validate the actual copied reply for this serialized request. The
     * capability may be a compatible superset; no cached completion, fixture
     * byte equality or new local format is inferred from it. */
    size_t length=properties.read_length;
    r=peer_capability();
    if(r!=AUDIO_OK || properties.read_status) {
        r=recheck_fail(properties.read_status?AUDIO_E_DATA:r);osal_irq_restore(k);return r;
    }
    properties.reading=properties.read_done=0;properties.recheck.state=2;
    osal_irq_restore(k);
    osal_printk("[AUDIOCTRL] PCM_PROPERTY_RECHECK_RESULT generation=%u conn=%u uuid=%04x handle=%u length=%u value=",
        generation,conn,ids[properties.recheck.index],properties.remote[properties.recheck.index],(unsigned)length);
    for(unsigned i=0;i<length;i++)osal_printk("%02x",properties.read_bytes[i]);
    osal_printk(" irq=0\r\n");
    return AUDIO_OK;
}
#endif
