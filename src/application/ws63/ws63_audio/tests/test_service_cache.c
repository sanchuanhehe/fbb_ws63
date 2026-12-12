/* Actual catalog/property modules and actual SDK public types. Native requests
 * are modeled asynchronously; no RF or native-queue lifetime claim. */
#include "audio_service_catalog.h"
#include "audio_service_properties.h"
#include "audio_service_wire.h"
#include "ws63_native_service.h"
#include "ws63_native_ssap.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static unsigned irq,depth,registrations,starts,responses,read_count,discovery_count;
static unsigned control_wakes;
void ws63_native_work_notify_control(void) { assert(!irq && !depth);++control_wakes; }
static long tid=15;
static uint16_t started_handle,read_handle,base=100;
static uint32_t epoch=1;
static uint8_t remote_media=9,query_type;
static unsigned capability_variant;
static ssapc_find_structure_param_t query;
static audio_ssap_found found_callback;
static audio_result quiet=AUDIO_E_BUSY,catalog_result=AUDIO_OK;
static int reenter;
static const uint8_t peer_address[6]={1,2,3,4,5,6};
static audio_result watch_quiet=AUDIO_E_BUSY;
static unsigned watch_checks,watch_inject_connected;
static const uint16_t ids[]={0x1015,0x1016,0x1019,0x101a,0x1077,0x101f,0x1020,0x1078,0x1063,0x106f};
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
int osal_printk(const char *f,...) { (void)f;return 0; }
void uuid_setu2(sle_uuid_t *u,uint16_t v)
{ memset(u,0,sizeof(*u));u->len=2;u->uuid[14]=(uint8_t)v;u->uuid[15]=(uint8_t)(v>>8); }
static uint16_t number(const sle_uuid_t *u) { return (uint16_t)(u->uuid[14]|((uint16_t)u->uuid[15]<<8)); }
static uint16_t local(uint16_t id) { return (uint16_t)(id==0x1017?17:id==0x1018?18:50+(id&255u)); }
errcode_t ssaps_add_service_sync(uint8_t server,sle_uuid_t *uuid,bool primary,uint16_t *handle)
{ assert(server==1 && primary);*handle=(uint16_t)(number(uuid)==0x0605?16:number(uuid)==0x0606?24:40);++registrations;return 0; }
errcode_t ssaps_add_property_sync(uint8_t server,uint16_t service,ssaps_property_info_t *info,uint16_t *handle)
{ assert(server==1 && service && info);*handle=local(number(&info->uuid));return 0; }
errcode_t ssaps_start_service(uint8_t server,uint16_t handle)
{ assert(server==1 && !started_handle);started_handle=handle;++starts;return 0; }
audio_result ws63_native_service_prepare(uint16_t service,uint16_t id,uint8_t category)
{ assert(service && id && category>=2 && category<=4);return AUDIO_OK; }
audio_result ws63_native_service_resolve(uint16_t service,uint16_t id,uint16_t *handle)
{ assert(service);*handle=local(id);return AUDIO_OK; }
audio_result ws63_native_ssap_catalog(uint16_t lcid,const audio_ssap_member *m,uint8_t count,audio_ssap_found cb,void *user)
{ assert(lcid==7 && count==2 && m[0].handle==17 && m[1].handle==18 && !user);found_callback=cb;return catalog_result; }
audio_result ws63_native_ssap_discover(uint16_t lcid,uint8_t type,uint16_t first,uint16_t last)
{ assert(lcid==7 && first==base && last==base+99);query_type=type;return AUDIO_OK; }
audio_result ws63_native_ssap_quiescent(uint16_t lcid,uint32_t generation)
{ assert(lcid==7 && generation==epoch && !irq && tid==15 && !depth);return quiet; }
audio_result ws63_native_ssap_watch_quiescent(const uint8_t peer[6],uint32_t generation)
{
    assert(!irq && !depth);++watch_checks;
    if(tid!=15)return AUDIO_E_CONTEXT;
    if(generation!=epoch || memcmp(peer,peer_address,6))return AUDIO_E_STALE;
    if(watch_inject_connected) {
        watch_inject_connected=0;
        assert(audio_service_properties_post_connection(4,1,epoch)==AUDIO_OK);
    }
    return watch_quiet;
}
const char *audio_service_session_name(void) { return "PCM model"; }
uint8_t audio_service_session_media(void) { return 1; }
audio_result audio_service_session_ap(uint8_t ap,uint8_t *p,size_t capacity,size_t *n)
{ return audio_as_encode_unconfigured_ap(ap,ap,p,capacity,n); }
audio_result ws63_native_service_respond(uint16_t request,uint8_t status,const uint8_t *p,uint16_t n)
{
    assert(request==77 && !status && p && n && !depth && !irq);++responses;
    if(reenter) {
        assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
        assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_CONTEXT);
    }
    return AUDIO_OK;
}
errcode_t ssapc_find_structure(uint8_t client,uint16_t conn,ssapc_find_structure_param_t *p)
{ assert(client==1 && conn==4 && !query.start_hdl);query=*p;++discovery_count;return 0; }
errcode_t ssapc_read_req(uint8_t client,uint16_t conn,uint16_t handle,uint8_t type)
{ assert(client==1 && conn==4 && type==SSAP_PROPERTY_TYPE_VALUE && !read_handle);read_handle=handle;++read_count;return 0; }
static unsigned range_of(unsigned i) { return i<2?0:i<8?1:2; }
static uint16_t remote(unsigned i) { return (uint16_t)(base+100*range_of(i)+10+i); }
static void ranges(void)
{
    for(unsigned i=0;i<3;++i) {
        ssapc_find_service_result_t p={.start_hdl=(uint16_t)(base+100*i),.end_hdl=(uint16_t)(base+100*i+99)};
        uuid_setu2(&p.uuid,(uint16_t)(i==0?0x0605:i==1?0x0606:0x0614));
        audio_service_catalog_service(&p,0);audio_service_properties_service(&p,0);
    }
}
static audio_result commission(void)
{
    ranges();uint16_t l=0,r=0;
    assert(audio_service_catalog_methods(&l,&r)==AUDIO_E_BUSY);
    for(unsigned i=0;i<2;++i) {
        assert(audio_service_catalog_peer(7)==AUDIO_E_BUSY);
        audio_ssap_member m={(uint16_t)(base+33+i),(uint16_t)(0x1017+i),(uint8_t)(3+i)};
        assert(query_type==4+i);found_callback(NULL,epoch,query_type,AUDIO_OK,0,&m,1);
    }
    assert(audio_service_catalog_peer(7)==AUDIO_OK);
    assert(audio_service_catalog_methods(&l,&r)==AUDIO_OK && l==17 && r==base+33);
    assert(audio_service_catalog_events(&l,&r)==AUDIO_OK && l==18 && r==base+34);
    for(unsigned step=0;step<30;++step) {
        audio_result result=audio_service_properties_peer(1,4);
        if(result==AUDIO_OK) { assert(audio_service_properties_peer_media()==remote_media);return AUDIO_OK; }
        if(result!=AUDIO_E_BUSY)return result;
        assert(result==AUDIO_E_BUSY);
        if(query.start_hdl) {
            for(unsigned i=0;i<10;++i)if(remote(i)>query.start_hdl && remote(i)<=query.end_hdl) {
                ssapc_find_property_result_t p={.handle=remote(i),.operate_indication=1};uuid_setu2(&p.uuid,ids[i]);
                audio_service_properties_found(0,4,&p,0);
            }
            ssapc_find_structure_result_t done={.type=SSAP_FIND_TYPE_PROPERTY};query.start_hdl=0;
            unsigned before=control_wakes;
            audio_service_properties_discovered(0,4,&done,0);
            assert(control_wakes==before+1);
        } else if(read_handle) {
            unsigned i;for(i=0;i<10 && remote(i)!=read_handle;++i){}assert(i<10);
            uint8_t bytes[128];size_t n=0;
            if(i<2)assert(audio_as_encode_unconfigured_ap((uint8_t)(i+1),(uint8_t)(i+1),bytes,sizeof(bytes),&n)==AUDIO_OK);
            else if(i==2 || i==5)assert(audio_as_encode_group(i==2?1:2,remote(i+1),remote(i+2),bytes,sizeof(bytes),&n)==AUDIO_OK);
            else if(i==3 || i==6) {
                if(!capability_variant)assert(audio_as_encode_capability(320,1,bytes,sizeof(bytes),&n)==AUDIO_OK);
                else {
                    static const uint8_t superset[]={2,7,0,0,0,0,0, 0,0,0,0,0,20,
                        6,2,0xa0,5, 5,1,2, 4,1,6, 3,1,2, 2,1,6, 1,2,0x84,0, 3,3,0,0,0};
                    memcpy(bytes,superset,sizeof(superset));n=sizeof(superset);
                    if(capability_variant==2) { bytes[15]=0x3f;bytes[16]=1; } /* max319 */
                    if(capability_variant==3)--n; /* truncated trailing stream types */
                    if(capability_variant==4) { /* no PCM, valid unknown codec */
                        static const uint8_t other[]={1,7,0,0,0,0,0,1,1,0,0,0};
                        memcpy(bytes,other,sizeof(other));n=sizeof(other);
                    }
                }
            }
            else if(i==8) { n=strlen(audio_service_session_name());memcpy(bytes,audio_service_session_name(),n); }
            else if(i==9) { bytes[0]=remote_media;n=1; }
            else { bytes[0]=1;memset(bytes+1,0,3);n=4; }
            unsigned before=control_wakes;
            audio_service_properties_read(0,99,NULL,1); /* foreign connection cannot poison this request */
            assert(control_wakes==before);
            ssapc_handle_value_t value={.data=bytes,.data_len=(uint16_t)n};read_handle=0;
            unsigned requested=read_count;
            audio_service_properties_read(0,4,&value,0);
            assert(control_wakes==before+1 && read_count==requested); /* wake, no inline next request */
            memset(bytes,0xa5,sizeof(bytes)); /* callback copied before notification */
        }
    }
    assert(0);
    return AUDIO_E_DATA;
}
static int never_connected(int race)
{
    /* Real property module, native pre-watch modeled. No invented CONNECTED
     *state or native cleanup. A failed attempt's conn_id is unassignedFFFF. */
    assert(audio_service_properties_post_connection(UINT16_MAX,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_connections_poll()==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(99,epoch,peer_address)==AUDIO_E_STALE);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,0,peer_address)==AUDIO_E_ARGUMENT);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_BUSY);
    watch_quiet=AUDIO_OK;
    if(race) {
        watch_inject_connected=1;
        assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_BUSY);
        assert(audio_service_properties_connections_poll()==AUDIO_OK);
        assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
        assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_STALE);
        assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
        assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_OK);
        return 0;
    }
    irq=1;assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_CONTEXT);irq=0;
    tid=42;assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_CONTEXT);tid=15;
    uint8_t foreign[6]={6,5,4,3,2,1};
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,foreign)==AUDIO_E_STALE);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_OK);
    assert(watch_checks>=4 && !read_count && !responses && !registrations && !discovery_count);
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_E_STALE);
    assert(audio_service_properties_peer(1,4)==AUDIO_E_STATE);
    ++epoch;assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_STALE);
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);quiet=AUDIO_OK;
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    ++epoch;watch_quiet=AUDIO_E_BUSY;
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_E_BUSY);
    watch_quiet=AUDIO_OK;
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_OK);
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_E_STALE);
    epoch=UINT32_MAX;
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(UINT16_MAX,1,peer_address)==AUDIO_E_STALE);
    assert(audio_service_properties_connection(4,1,1)==AUDIO_E_STALE);
    assert(!depth);return 0;
}
static void start_catalog(void)
{
    assert(audio_service_catalog_start(1)==AUDIO_OK);
    audio_result result=AUDIO_E_BUSY;
    for(unsigned i=0;i<6 && result==AUDIO_E_BUSY;++i) {
        if(started_handle) { uint16_t h=started_handle;started_handle=0;audio_service_catalog_started(1,h,0); }
        result=audio_service_catalog_ready();
    }
    assert(result==AUDIO_OK && registrations==3 && starts==3);
}
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
/* The peer-assigned attribute handle is unrelated to the AP number, group
 * number, known source instance or either typed control handle. */
static int peer_sink_query(const char *variant,uint8_t *media)
{
    audio_service_sink_identity snapshot={.handle=0xaaaa};
    assert(audio_service_properties_peer_sink(7,epoch,29,&snapshot)==AUDIO_E_STATE && snapshot.handle==0xaaaa);
    assert(discovery_count==3 && !read_count && query.type==SSAP_FIND_TYPE_PROPERTY &&
           query.start_hdl==base && query.end_hdl==base+99);
    query.start_hdl=0;
    ssapc_find_property_result_t p={.handle=160,.operate_indication=1};
    uuid_setu2(&p.uuid,0x1015);audio_service_properties_found(0,4,&p,0);
    p.handle=177;uuid_setu2(&p.uuid,0x1016);
    audio_service_properties_found(0,5,&p,0);
    audio_service_properties_found(1,4,&p,0);
    if(!strcmp(variant,"peer-source-sink-alias-method"))p.handle=134;
    if(!strcmp(variant,"peer-source-sink-alias-event"))p.handle=151;
    if(!strcmp(variant,"peer-source-sink-alias-source"))p.handle=160;
    if(!strcmp(variant,"peer-source-sink-range"))p.handle=200;
    if(!strcmp(variant,"peer-source-sink-unreadable"))p.operate_indication=0;
    if(!strcmp(variant,"peer-source-sink-missing"))p.uuid.uuid[0]^=1;
    audio_service_properties_found(0,4,&p,0);
    if(!strcmp(variant,"peer-source-sink-duplicate"))audio_service_properties_found(0,4,&p,0);
    ssapc_find_structure_result_t done={.type=SSAP_FIND_TYPE_PROPERTY};
    audio_service_properties_discovered(0,4,&done,0x0b);
    if(!strcmp(variant,"peer-source-sink-complete-twice"))audio_service_properties_discovered(0,4,&done,0);
    audio_result r=audio_service_properties_query_peer_source(1,4,epoch,104,media);
    if(!p.operate_indication || p.handle!=177 || p.uuid.uuid[0] || !strcmp(variant,"peer-source-sink-duplicate") ||
       !strcmp(variant,"peer-source-sink-complete-twice")) {
        assert(r==AUDIO_E_DATA && !read_count && *media==0x55);return 0;
    }
    assert(r==AUDIO_E_BUSY && read_count==1 && read_handle==177 && *media==0x55);
    read_handle=0;
    uint8_t value[5]={0};
    size_t length=0;
    assert(audio_as_encode_unconfigured_ap(2,2,value,sizeof(value),&length)==AUDIO_OK && length==4);
    ssapc_handle_value_t read={.data=value,.data_len=4};
    if(!strcmp(variant,"peer-source-sink-group"))value[0]=1;
    if(!strcmp(variant,"peer-source-sink-source"))value[1]=1;
    if(!strcmp(variant,"peer-source-sink-media"))value[1]=29;
    if(!strcmp(variant,"peer-source-sink-configured"))value[2]=1;
    if(!strcmp(variant,"peer-source-sink-short"))read.data_len=3;
    if(!strcmp(variant,"peer-source-sink-long"))read.data_len=5;
    audio_service_properties_read(0,5,&read,0);
    audio_service_properties_read(1,4,&read,0);
    assert(audio_service_properties_query_peer_source(1,4,epoch+1,104,media)==AUDIO_E_STALE);
    assert(audio_service_properties_query_peer_source(1,4,epoch,104,media)==AUDIO_E_BUSY && read_count==1);
    if(!strcmp(variant,"peer-source-sink-timeout")) {
        assert(audio_service_properties_query_peer_source(1,4,epoch,2100,media)==AUDIO_E_TIMEOUT);
        audio_service_properties_read(0,4,&read,0);
        assert(audio_service_properties_query_peer_source(1,4,epoch,2101,media)==AUDIO_E_TIMEOUT);
        assert(read_count==1 && *media==0x55);return 0;
    }
    audio_service_properties_read(0,4,&read,!strcmp(variant,"peer-source-sink-error")?1u:0u);
    if(!strcmp(variant,"peer-source-sink-read-twice"))audio_service_properties_read(0,4,&read,0);
    memset(value,0,sizeof(value)); /* callback input is borrowed */
    r=audio_service_properties_query_peer_source(1,4,epoch,104,media);
    if(!strcmp(variant,"peer-source-sink-late")) {
        assert(r==AUDIO_E_BUSY && read_count==2 && read_handle==30);
        audio_service_properties_read(0,4,&read,0);
        assert(audio_service_properties_query_peer_source(1,4,epoch,105,media)==AUDIO_E_DATA && *media==0x55);
        return 0;
    }
    if(!strncmp(variant,"peer-source-sink-",17)) {
        assert(r==AUDIO_E_DATA && read_count==1 && *media==0x55);return 0;
    }
    assert(r==AUDIO_E_BUSY && read_count==2 && read_handle==30 && discovery_count==3);
    assert(audio_service_properties_peer_sink(7,epoch,29,&snapshot)==AUDIO_E_STATE && snapshot.handle==0xaaaa);
    return 1;
}
#endif
static int peer_source_query(const char *variant)
{
    uint8_t media=0x55;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    start_catalog();
    assert(audio_service_catalog_bind(7,epoch)==AUDIO_OK);
    assert(audio_service_catalog_peer_control(8,epoch,28,30)==AUDIO_E_STALE);
    assert(audio_service_catalog_peer_control(7,epoch+1,28,30)==AUDIO_E_STALE);
#endif
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_query_peer_source(1,4,epoch,100,&media)==AUDIO_E_STALE);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
    assert(audio_service_properties_query_peer_source(1,4,epoch+1,100,&media)==AUDIO_E_STALE);
    irq=1;assert(audio_service_properties_query_peer_source(1,4,epoch,100,&media)==AUDIO_E_CONTEXT);irq=0;
    assert(audio_service_properties_query_peer_source(1,4,epoch,100,&media)==AUDIO_E_BUSY);
    assert(discovery_count==1 && query.type==SSAP_FIND_TYPE_PRIMARY_SERVICE &&
           query.start_hdl==1 && query.end_hdl==UINT16_MAX);
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    if(strcmp(variant,"peer-source-missing")) {
        ssapc_find_service_result_t ctrl={.start_hdl=base,.end_hdl=(uint16_t)(base+99)};
        uuid_setu2(&ctrl.uuid,0x0605);
        if(!strcmp(variant,"peer-source-overlap"))ctrl.start_hdl=30;
        audio_service_catalog_service(&ctrl,0);
        if(!strcmp(variant,"peer-source-duplicate"))audio_service_catalog_service(&ctrl,0);
    }
    {
#else
    if(!strcmp(variant,"peer-source-timeout")) {
        assert(audio_service_properties_query_peer_source(1,4,epoch,2100,&media)==AUDIO_E_TIMEOUT);
    } else {
#endif
        ssapc_find_service_result_t service={.start_hdl=16,.end_hdl=20};
        uuid_setu2(&service.uuid,0x0606);audio_service_properties_service(&service,0);
        service.start_hdl=28;service.end_hdl=30;uuid_setu2(&service.uuid,0x0614);
        audio_service_properties_service(&service,0);
        ssapc_find_structure_result_t done={.type=SSAP_FIND_TYPE_PRIMARY_SERVICE};
        audio_service_properties_discovered(0,12,&done,0);
        assert(audio_service_properties_query_peer_source(1,4,epoch,101,&media)==AUDIO_E_BUSY);
        assert(discovery_count==1 && media==0x55);
        audio_service_properties_discovered(0,4,&done,0x0b);query.start_hdl=0;
        assert(audio_service_properties_query_peer_source(1,4,epoch,102,&media)==AUDIO_E_BUSY);
        assert(discovery_count==2 && query.type==SSAP_FIND_TYPE_PROPERTY && query.start_hdl==28 && query.end_hdl==30);
        ssapc_find_property_result_t property={.handle=29,.operate_indication=1};
        uuid_setu2(&property.uuid,0x1063);audio_service_properties_found(0,4,&property,0);
        property.handle=30;uuid_setu2(&property.uuid,0x106f);audio_service_properties_found(0,4,&property,0);
        done.type=SSAP_FIND_TYPE_PROPERTY;audio_service_properties_discovered(0,4,&done,0);query.start_hdl=0;
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
        audio_result result=audio_service_properties_query_peer_source(1,4,epoch,103,&media);
        assert(!read_count && media==0x55 && discovery_count==2);
        if(!strcmp(variant,"peer-source-missing") || !strcmp(variant,"peer-source-overlap") ||
           !strcmp(variant,"peer-source-duplicate")) {
            assert(result==AUDIO_E_DATA && !query_type);return 0;
        }
        assert(result==AUDIO_E_BUSY && query_type==4);
        audio_ssap_member method={134,0x1017,3},event={151,0x1018,4};
        found_callback(NULL,epoch+1,4,AUDIO_OK,0,&method,1);
        assert(audio_service_properties_query_peer_source(1,4,epoch,104,&media)==AUDIO_E_BUSY);
        assert(query_type==4 && !read_count);
        if(!strcmp(variant,"peer-source-timeout")) {
            assert(audio_service_properties_query_peer_source(1,4,epoch,2100,&media)==AUDIO_E_TIMEOUT);
            found_callback(NULL,epoch,4,AUDIO_OK,0,&method,1);
            assert(audio_service_properties_query_peer_source(1,4,epoch,2101,&media)==AUDIO_E_TIMEOUT);
            assert(!read_count && media==0x55);return 0;
        }
        if(!strcmp(variant,"peer-source-bad-method"))method.uuid=0x1018;
        found_callback(NULL,epoch,4,AUDIO_OK,0,&method,1);
        result=audio_service_properties_query_peer_source(1,4,epoch,104,&media);
        if(method.uuid!=0x1017) { assert(result==AUDIO_E_DATA && !read_count);return 0; }
        assert(result==AUDIO_E_BUSY && query_type==5 && !read_count);
        if(!strcmp(variant,"peer-source-aliased"))event.handle=method.handle;
        found_callback(NULL,epoch,5,AUDIO_OK,0,&event,1);
        result=audio_service_properties_query_peer_source(1,4,epoch,104,&media);
        if(event.handle==method.handle) { assert(result==AUDIO_E_DATA && !read_count);return 0; }
        assert(result==AUDIO_E_BUSY && !read_count && discovery_count==3);
        uint16_t l,r;
        if(!strcmp(variant,"peer-source-late")) {
            found_callback(NULL,epoch,5,AUDIO_OK,0,&event,1);
            assert(audio_service_catalog_methods(&l,&r)==AUDIO_E_DATA);
            ssapc_find_property_result_t sink={.handle=177,.operate_indication=1};
            uuid_setu2(&sink.uuid,0x1016);audio_service_properties_found(0,4,&sink,0);
            audio_service_properties_discovered(0,4,&done,0);
            assert(audio_service_properties_query_peer_source(1,4,epoch,104,&media)==AUDIO_E_DATA && !read_count);
            assert(audio_service_catalog_events(&l,&r)==AUDIO_E_DATA);return 0;
        }
        assert(audio_service_catalog_methods(&l,&r)==AUDIO_OK && l==17 && r==134);
        assert(audio_service_catalog_events(&l,&r)==AUDIO_OK && l==18 && r==151);
        if(!peer_sink_query(variant,&media))return 0;
#else
        assert(audio_service_properties_query_peer_source(1,4,epoch,103,&media)==AUDIO_E_BUSY);
        assert(read_count==1 && read_handle==30);
#endif
        uint8_t value=29;
        ssapc_handle_value_t response={.data_len=1,.data=&value};
        audio_service_properties_read(0,12,&response,0);
        assert(audio_service_properties_query_peer_source(1,4,epoch,104,&media)==AUDIO_E_BUSY);
        if(!strcmp(variant,"peer-source-invalid")) {
            value=0;audio_service_properties_read(0,4,&response,0);
            assert(audio_service_properties_query_peer_source(1,4,epoch,105,&media)==AUDIO_E_DATA);
        } else {
            audio_service_properties_read(0,4,&response,0);
            assert(audio_service_properties_query_peer_source(1,4,epoch,105,&media)==AUDIO_OK && media==29);
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
            audio_service_sink_identity sink={.handle=0xaaaa};
            assert(audio_service_properties_peer_sink(8,epoch,media,&sink)==AUDIO_E_STALE);
            assert(audio_service_properties_peer_sink(7,epoch+1,media,&sink)==AUDIO_E_STALE);
            assert(audio_service_properties_peer_sink(7,epoch,2,&sink)==AUDIO_E_DATA && sink.handle==0xaaaa);
            assert(audio_service_properties_peer_sink(7,epoch,media,&sink)==AUDIO_OK);
            assert(sink.ap==2 && sink.group==2 && sink.handle==177);
#endif
        }
    }
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_query_peer_source(1,4,epoch,106,&media)==AUDIO_E_STALE);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_BUSY);
    quiet=AUDIO_OK;assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    audio_service_sink_identity gone;
    assert(audio_service_properties_peer_sink(7,epoch,29,&gone)==AUDIO_E_STALE);
    assert(audio_service_catalog_retire(7,epoch)==AUDIO_OK);
    assert(audio_service_catalog_peer_control(7,epoch,28,30)==AUDIO_E_STALE);
#endif
    ++epoch;query.start_hdl=0;
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
#ifdef WS63_AUDIO_QUERY_PEER_CONTROL
    assert(audio_service_properties_peer_sink(7,epoch-1,29,&gone)==AUDIO_E_STALE);
    assert(audio_service_properties_peer_sink(7,epoch,29,&gone)==AUDIO_E_STATE);
#endif
    media=0x55;
    assert(audio_service_properties_query_peer_source(1,4,epoch,3000,&media)==AUDIO_E_BUSY);
    assert(query.type==SSAP_FIND_TYPE_PRIMARY_SERVICE && media==0x55);
    return 0;
}
#endif
int main(int argc,char **argv)
{
    if(argc==2) {
#ifdef WS63_AUDIO_QUERY_PEER_SOURCE
        if(!strncmp(argv[1],"peer-source-",12))return peer_source_query(argv[1]);
#endif
        if(!strcmp(argv[1],"never-connected"))return never_connected(0);
        else if(!strcmp(argv[1],"never-connected-race"))return never_connected(1);
        else if(!strcmp(argv[1],"superset"))capability_variant=1;
        else if(!strcmp(argv[1],"too-small"))capability_variant=2;
        else if(!strcmp(argv[1],"truncated"))capability_variant=3;
        else if(!strcmp(argv[1],"no-pcm"))capability_variant=4;
        else assert(0);
    } else assert(argc==1);
    start_catalog();
    tid=42;irq=1;
    assert(audio_service_properties_post_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_connections_poll()==AUDIO_E_CONTEXT);
    irq=0;tid=15;assert(audio_service_properties_connections_poll()==AUDIO_OK);
    tid=42;assert(audio_service_properties_poll()==AUDIO_E_CONTEXT);tid=15;
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK); /* no reset */
    tid=42;for(unsigned i=0;i<4;++i)assert(audio_service_properties_post_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_post_connection(4,1,epoch)==AUDIO_E_QUEUE_FULL);
    tid=15;assert(audio_service_properties_connections_poll()==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
    catalog_result=AUDIO_E_BUSY;assert(audio_service_catalog_bind(7,epoch)==AUDIO_E_BUSY);
    catalog_result=AUDIO_OK;assert(audio_service_catalog_bind(7,epoch)==AUDIO_OK);
    if(capability_variant>=2) {
        assert(commission()==(capability_variant==3?AUDIO_E_DATA:AUDIO_E_UNSUPPORTED));
        assert(!audio_service_properties_peer_media());return 0;
    }
    assert(commission()==AUDIO_OK);assert(read_count==10 && discovery_count==3);
    found_callback(NULL,epoch,4,AUDIO_E_DATA,1,NULL,0);
    audio_service_properties_read(0,4,NULL,1);
    assert(audio_service_catalog_peer(7)==AUDIO_E_DATA);
    assert(audio_service_properties_peer(1,4)==AUDIO_E_DATA);
    assert(audio_service_catalog_ready()==AUDIO_OK); /* peer error is not local DB failure */
    ssaps_req_read_cb_t request={.request_id=77,.handle=local(0x1015),.type=SSAP_PROPERTY_TYPE_VALUE,.need_rsp=true,.need_authorize=true};
    unsigned wake_before=control_wakes;
    audio_service_properties_request(1,4,&request,0);
    assert(control_wakes==wake_before+1 && !responses); /* Host poll owns the response */
    assert(audio_service_properties_connection(99,0,epoch)==AUDIO_E_STALE);
    tid=42;assert(audio_service_properties_post_connection(4,0,epoch)==AUDIO_OK);
    tid=15;assert(audio_service_properties_connections_poll()==AUDIO_OK);
    assert(audio_service_properties_poll()==AUDIO_E_DATA && responses==0); /* preserve fault; never send old request ID */
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_E_BUSY);
    assert(audio_service_catalog_retire(7,epoch)==AUDIO_E_BUSY);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_BUSY);
    assert(audio_service_properties_connection(4,1,epoch+1)==AUDIO_E_BUSY);
    assert(audio_service_properties_retire(4,8,epoch)==AUDIO_E_STALE);
    quiet=AUDIO_OK;irq=1;
    assert(audio_service_catalog_retire(7,epoch)==AUDIO_E_CONTEXT);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_CONTEXT);irq=0;tid=16;
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_service_catalog_retire(7,epoch)==AUDIO_OK);
    assert(audio_service_properties_post_connection(99,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_BUSY);
    assert(audio_service_properties_connections_poll()==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK); /* no double cancellation */
    wake_before=control_wakes;
    found_callback(NULL,epoch,4,AUDIO_E_DATA,1,NULL,0);
    audio_service_properties_read(0,4,NULL,1);audio_service_properties_request(1,4,&request,0);
    assert(control_wakes==wake_before); /* retired epoch cannot wake/advance new work */
    assert(audio_service_properties_peer(1,4)==AUDIO_E_STATE && !audio_service_properties_peer_media());
    assert(audio_service_catalog_ready()==AUDIO_OK && registrations==3);
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_E_STALE);
    assert(audio_service_catalog_bind(7,epoch)==AUDIO_E_STALE);
    ++epoch;base=1000;remote_media=10;quiet=AUDIO_E_BUSY;
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
    assert(audio_service_catalog_bind(7,epoch)==AUDIO_OK);
    found_callback(NULL,epoch-1,4,AUDIO_E_DATA,1,NULL,0); /* cannot fault the new discovery */
    assert(commission()==AUDIO_OK);assert(read_count==20 && discovery_count==6 && registrations==3);
    assert(audio_service_properties_poll()==AUDIO_OK && responses==0);
    audio_service_properties_request(1,4,&request,0);reenter=1;quiet=AUDIO_OK;
    assert(audio_service_properties_poll()==AUDIO_OK && responses==1);reenter=0;
    /* Local registration failures remain sticky across peer retirement. */
    audio_service_catalog_started(1,16,0);assert(audio_service_properties_started(1,24,0));
    assert(audio_service_catalog_retire(7,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    assert(audio_service_catalog_ready()==AUDIO_E_DATA && audio_service_properties_ready(1)==AUDIO_E_DATA);
    assert(audio_service_catalog_bind(7,epoch+1)==AUDIO_E_STATE);
    /* A CONNECTED cache exists before an LCID binding. Keep it until actual
     * disconnect, exact watch drain and queued transition drain; preserve local
     * registration failure and reject old generation resurrection afterwards. */
    ++epoch;assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_E_BUSY);
    audio_service_properties_request(1,4,&request,0);
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(99,epoch,peer_address)==AUDIO_E_STALE);
    assert(audio_service_properties_retire_unbound(4,epoch-1,peer_address)==AUDIO_E_STALE);
    assert(audio_service_properties_retire_unbound(4,epoch,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_E_BUSY);
    watch_quiet=AUDIO_OK;irq=1;
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_E_CONTEXT);irq=0;tid=42;
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_E_CONTEXT);tid=15;
    assert(audio_service_properties_post_connection(4,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_E_BUSY);
    assert(audio_service_properties_connections_poll()==AUDIO_OK);
    unsigned before=responses;
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_OK);
    audio_service_properties_request(1,4,&request,0);audio_service_properties_read(0,4,NULL,1);
    assert(responses==before && audio_service_properties_peer(1,4)==AUDIO_E_STATE);
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_E_STALE);
    assert(audio_service_properties_ready(1)==AUDIO_E_DATA); /* local fault kept */
    ++epoch;assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire_unbound(4,epoch,peer_address)==AUDIO_E_STATE);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    ++epoch;
    assert(audio_service_properties_retire_unbound(UINT16_MAX,epoch,peer_address)==AUDIO_OK);
    assert(audio_service_properties_ready(1)==AUDIO_E_DATA); /* local fault kept */
    assert(!depth);puts("service cache retirement and rediscovery model passed; no hardware claim");return 0;
}
