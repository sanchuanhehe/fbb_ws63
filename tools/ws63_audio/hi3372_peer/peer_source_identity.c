#include "peer_services.h"
#include "peer_source_identity.h"
#include "soc_osal.h"
#include <stddef.h>
#ifdef HI3372_PEER_CONTROL
#include "audio_service_peer.h"
#include "peer_local_audio.h"
#include <string.h>
#endif

/* Pinned demo_bmic_rx libbth_gle. The normal SSAPS database owns both
 * 0614 values. Their read callback observes the automatically answered
 * reads. 0605 APs use separate authorization-required reads below. */
typedef struct {
    sle_uuid_t uuid;
    uint16_t permissions;
    uint32_t operations;
    uint16_t length;
    const uint8_t *value;
} native_property_info;

typedef struct {
    uint16_t request,handle;
    uint8_t type;
    bool response,authorize;
} native_read_request;

typedef struct {
    void (*add[3])(void);
    void (*start)(uint8_t,uint16_t,errcode_t);
    void (*remove)(uint8_t,errcode_t);
    void (*read)(uint8_t,uint16_t,native_read_request *,errcode_t);
    void (*other[4])(void);
} native_server_callbacks;

#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(native_property_info)==32 && offsetof(native_property_info,permissions)==18 &&
               offsetof(native_property_info,value)==28,"pinned native property ABI");
_Static_assert(sizeof(native_server_callbacks)==40 && offsetof(native_server_callbacks,start)==12 &&
               offsetof(native_server_callbacks,read)==20,"pinned native callbacks ABI");
#endif
_Static_assert(sizeof(native_read_request)==8 && offsetof(native_read_request,type)==4,"pinned native read ABI");

extern errcode_t ssaps_register_server(sle_uuid_t *,uint8_t *);
extern errcode_t ssaps_register_multi_callbacks(uint8_t,sle_uuid_t *,const native_server_callbacks *);
extern errcode_t ssaps_add_service_sync(uint8_t,sle_uuid_t *,bool,uint16_t *);
extern errcode_t ssaps_add_property_sync(uint8_t,uint16_t,native_property_info *,uint16_t *);
extern errcode_t ssaps_start_service(uint8_t,uint16_t);
extern errcode_t ssaps_unregister_server(uint8_t);

/* One deterministic PCM source per candidate. This is a local media-instance
 * ID, independent of native server ID, AP ID and assigned attribute handles. */
static const uint8_t source_name[]="Hi3372 PCM source";
static const uint8_t source_instance=29;
enum { SOURCE_IDLE, SOURCE_STARTING, SOURCE_STARTED, SOURCE_FAILED };
static struct {
    uint32_t magic,version,size,phase,register_rc,callbacks_rc,add_rc,name_rc,instance_rc,start_rc,start_status,remove_rc;
    uint32_t start_events,generation,connection,active,reads,instance_reads,invalid,wait_expired;
    uint16_t service,name,instance,last_read;
    uint8_t server,media,removed,reserved;
} state __asm__("hi3372_source_identity_record") __attribute__((used));

static void native_started(uint8_t server,uint16_t service,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if (server==state.server && service==state.service && state.phase==SOURCE_STARTING && !state.start_events) {
        ++state.start_events;
        state.start_status=status;
        state.phase=status?SOURCE_FAILED:SOURCE_STARTED;
    } else ++state.invalid;
    osal_irq_restore(key);
}

static void native_removed(uint8_t server,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if (server==state.server && !status && state.phase==SOURCE_FAILED) state.removed=1;
    else ++state.invalid;
    osal_irq_restore(key);
}

static void native_read(uint8_t server,uint16_t conn,native_read_request *request,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if (state.phase==SOURCE_STARTED && state.active && server==state.server && conn==state.connection &&
        request && !status && request->type==SSAP_PROPERTY_TYPE_VALUE && !request->authorize &&
        (request->handle==state.name || request->handle==state.instance)) {
        ++state.reads;
        state.last_read=request->handle;
        if (request->handle==state.instance) ++state.instance_reads;
    } else ++state.invalid;
    osal_irq_restore(key);
}

static errcode_t add_property(uint16_t id,const uint8_t *value,uint16_t length,uint16_t *handle)
{
    native_property_info info={.permissions=SSAP_PERMISSION_READ|SSAP_PERMISSION_AUTHENTICATION_NEED|
                                             SSAP_PERMISSION_ENCRYPTION_NEED,
        .operations=SSAP_OPERATE_INDICATION_BIT_READ,.length=length,.value=value};
    uuid_setu2(&info.uuid,id);
    return ssaps_add_property_sync(state.server,state.service,&info,handle);
}

#ifdef HI3372_PEER_CONTROL
/* demo_bmic_rx btsrv_handle_ssaps_msg+0x242..0x2b4. This native method
 * callback is indexed by handle range, separate from the 40-byte lifecycle
 * callbacks above. It borrows value only until the callback returns. */
typedef struct {
    uint16_t request,handle;
    sle_uuid_t uuid;
    uint8_t response;
    uint16_t length;
    const uint8_t *value;
} native_control_request;
typedef struct {
    void (*other[3])(void);
    void (*method)(uint8_t,uint16_t,const native_control_request *);
} native_range_callbacks;
typedef struct { uint16_t request,length; const uint8_t *value; } native_control_response;
typedef struct { uint16_t request; uint8_t status; uint16_t length; uint8_t *value; } native_ap_response;
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(offsetof(native_read_request,response)==5 && offsetof(native_read_request,authorize)==6 &&
               sizeof(native_ap_response)==12 && offsetof(native_ap_response,status)==2 &&
               offsetof(native_ap_response,length)==4 && offsetof(native_ap_response,value)==8,
               "pinned native property read ABI");
_Static_assert(sizeof(native_control_request)==28 && offsetof(native_control_request,response)==21 &&
               offsetof(native_control_request,length)==22 && offsetof(native_control_request,value)==24,
               "pinned native method request ABI");
_Static_assert(sizeof(native_range_callbacks)==16 && offsetof(native_range_callbacks,method)==12 &&
               sizeof(native_control_response)==8 && offsetof(native_control_response,value)==4,
               "pinned native method route and response ABI");
#endif
extern errcode_t ssaps_add_method_event_sync(uint8_t,uint16_t,native_property_info *,uint8_t,uint16_t *);
extern errcode_t ssaps_register_service_callbacks(const native_range_callbacks *,uint16_t,uint16_t);
extern errcode_t ssaps_send_method_response(uint8_t,uint16_t,const native_control_response *);
extern errcode_t ssaps_send_response(uint8_t,uint16_t,native_ap_response *);

/* Separate from the established 0614 snapshot. Counts and the last reply
 * survive parent retirement. An SDK enqueue is not a peer receipt. */
static struct {
    uint32_t magic,version,size,phase,callbacks_rc,add_rc,method_rc,event_rc,route_rc;
    uint32_t start_rc,start_status,start_events,invalid,generation,connection,requests;
    uint32_t denied,malformed,reply_rc,replies,busy;
    uint16_t service,method,event,request;
    uint8_t server,reply_length,reply[6];
} control __asm__("hi3372_control_record") __attribute__((used));
static sle_uuid_t method_uuid;

/* Keep only the last attempted reply per access point. A successful enqueue
 * never establishes that the other peer received the value. */
static struct {
    uint32_t magic,version,size,add_rc[2],generation,connection,reads,denied,malformed;
    uint32_t unavailable,invalid,busy,reply_rc[2],replies[2];
    uint16_t handle[2],request[2],length[2];
    uint8_t status[2],reserved[2],value[2][AUDIO_AS_PEER_VALUE_MAX];
} ap_read __asm__("hi3372_ap_read_record") __attribute__((used));

static void control_started(uint8_t server,uint16_t service,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if (server==control.server && service==control.service &&
        control.phase==SOURCE_STARTING && !control.start_events) {
        ++control.start_events;
        control.start_status=status;
        control.phase=status?SOURCE_FAILED:SOURCE_STARTED;
    } else ++control.invalid;
    osal_irq_restore(key);
}

static bool control_bound_locked(uint8_t server,uint16_t conn)
{
    return control.phase==SOURCE_STARTED && state.phase==SOURCE_STARTED &&
        !control.invalid && !state.invalid && state.active && state.generation &&
        server==state.server && conn==state.connection &&
        hi3372_control_authorized_locked(state.generation,conn);
}

bool hi3372_control_handles_locked(uint32_t generation,uint16_t conn,uint16_t *method,uint16_t ap[2])
{
    if (!method || !ap || generation!=state.generation || !control_bound_locked(state.server,conn) ||
        control.service>=ap_read.handle[0] || ap_read.handle[0]>=ap_read.handle[1] ||
        ap_read.handle[1]>=control.method || control.method>=control.event)return false;
    *method=control.method;
    ap[0]=ap_read.handle[0];
    ap[1]=ap_read.handle[1];
    return true;
}

/* gle_ssap_server.c.obj ssaps_read_rsp_data+0x7e tests permission 0x10.
 * Only that branch sets both flags and enters the pending list. Other
 * reads also report callbacks, AFTER automatic ssaps_item_value_send. */
static void control_read(uint8_t server,uint16_t conn,native_read_request *request,errcode_t status)
{
    unsigned key=osal_irq_lock();
    ++ap_read.reads;
    if (osal_in_interrupt() || ap_read.busy || !control_bound_locked(server,conn)) {
        ++ap_read.denied;
        osal_irq_restore(key);
        return;
    }
    if (!request || status || !request->response || !request->authorize ||
        request->type!=SSAP_PROPERTY_TYPE_VALUE ||
        (request->handle!=ap_read.handle[0] && request->handle!=ap_read.handle[1])) {
        ++ap_read.malformed;
        osal_irq_restore(key);
        return;
    }
    unsigned i=request->handle==ap_read.handle[0]?0u:1u;
    uint8_t ap=(uint8_t)(i+1u);
    uint32_t generation=state.generation;
    uint8_t value[AUDIO_AS_PEER_VALUE_MAX];
    uint16_t length=sizeof(value);
    ap_read.busy=1;
    bool available=hi3372_local_ap_read_locked(generation,conn,ap,value,&length);
    osal_irq_restore(key);

    audio_as_peer_ap parsed;
    bool valid=available && length<=sizeof(value) &&
        audio_as_peer_decode_ap(value,length,&parsed)==AUDIO_OK && parsed.id==ap;
    if (!valid)length=0;
    memset(value+length,0,sizeof(value)-length);
    native_ap_response response={.request=request->request,.length=length,.value=length?value:NULL,
        .status=valid?0:SSAP_ERRCODE_READ_NOT_PERMITTED};
    key=osal_irq_lock();
    if (generation!=state.generation || !control_bound_locked(server,conn)) {
        ++ap_read.denied;
        ap_read.busy=0;
        osal_irq_restore(key);
        return;
    }
    if (!available)++ap_read.unavailable;
    else if (!valid)++ap_read.invalid;
    ap_read.generation=generation;
    ap_read.connection=conn;
    ap_read.request[i]=response.request;
    ap_read.length[i]=response.length;
    ap_read.status[i]=response.status;
    ap_read.reply_rc[i]=UINT32_MAX;
    memcpy(ap_read.value[i],value,sizeof(value));
    osal_irq_restore(key);

    /* The SDK copies into its own message at ssaps_send_response+0x92. */
    errcode_t rc=ssaps_send_response(server,conn,&response);
    key=osal_irq_lock();
    ap_read.reply_rc[i]=rc;
    if (!rc)++ap_read.replies[i];
    ap_read.busy=0;
    osal_irq_restore(key);
}

/* No server-side stream transition backend yet. T/XS 30003 Tables 17/18
 * distinguish an unavailable operation from an unknown access point. */
static bool control_reply(const native_control_request *request,uint8_t body[6],size_t *length)
{
    audio_as_request parsed;
    if (!request->value || request->length>251 ||
        audio_as_decode_request(request->value,request->length,&parsed)!=AUDIO_OK ||
        parsed.count>2)return false;
    audio_as_iterator it;
    audio_as_iterate(&parsed,&it);
    audio_as_result result[2]={0};
    for (unsigned i=0;i<parsed.count;++i) {
        audio_as_entry entry;
        if (audio_as_next(&it,&entry)!=AUDIO_OK)return false;
        result[i].code=entry.id==1 || entry.id==2 ? 12 : 4;
    }
    return audio_as_encode_response(&parsed,result,parsed.count,body,6,length)==AUDIO_OK;
}

static void control_method(uint8_t server,uint16_t conn,const native_control_request *request)
{
    unsigned key=osal_irq_lock();
    ++control.requests;
    if (osal_in_interrupt() || control.busy || !control_bound_locked(server,conn)) {
        ++control.denied;
        osal_irq_restore(key);
        return;
    }
    if (!request || request->handle!=control.method || request->response!=1 ||
        memcmp(&request->uuid,&method_uuid,sizeof(method_uuid))) {
        ++control.malformed;
        osal_irq_restore(key);
        return;
    }
    control.busy=1;
    uint32_t generation=state.generation;
    osal_irq_restore(key);

    uint8_t body[6]={0};
    size_t length;
    bool valid=control_reply(request,body,&length);
    key=osal_irq_lock();
    if (!valid || state.generation!=generation || !control_bound_locked(server,conn)) {
        if (valid)++control.denied;
        else ++control.malformed;
        control.busy=0;
        osal_irq_restore(key);
        return;
    }
    control.generation=generation;
    control.connection=conn;
    control.request=request->request;
    control.reply_length=(uint8_t)length;
    memcpy(control.reply,body,sizeof(body));
    control.reply_rc=UINT32_MAX;
    osal_irq_restore(key);

    /* Same BTS task. Native ssaps_send_method_response copies the body
     * (+0xaa) before posting to SAPI (+0xf8). Never use an SSF device ID. */
    const native_control_response response={request->request,(uint16_t)length,body};
    errcode_t rc=ssaps_send_method_response(server,conn,&response);
    key=osal_irq_lock();
    control.reply_rc=rc;
    if (!rc)++control.replies;
    control.busy=0;
    osal_irq_restore(key);
}

static bool control_start(void)
{
    static const native_server_callbacks lifecycle={.start=control_started,.read=control_read};
    static const native_range_callbacks route={.method=control_method};
    control.magic=0x54434350;
    control.version=1;
    control.size=sizeof(control);
    control.phase=SOURCE_STARTING;
    control.server=state.server;
    control.connection=control.add_rc=control.method_rc=control.event_rc=control.route_rc=
        control.start_rc=control.start_status=control.reply_rc=UINT32_MAX;
    ap_read.magic=0x50414350;
    ap_read.version=1;
    ap_read.size=sizeof(ap_read);
    ap_read.connection=ap_read.add_rc[0]=ap_read.add_rc[1]=
        ap_read.reply_rc[0]=ap_read.reply_rc[1]=UINT32_MAX;
    sle_uuid_t service;
    uuid_setu2(&service,0x0605);
    control.callbacks_rc=ssaps_register_multi_callbacks(state.server,&service,&lifecycle);
    if (control.callbacks_rc)return false;
    control.add_rc=ssaps_add_service_sync(state.server,&service,true,&control.service);
    if (control.add_rc || control.service<=state.instance)return false;
    for (unsigned i=0;i<2;++i) {
        native_property_info info={.permissions=SSAP_PERMISSION_READ|SSAP_PERMISSION_AUTHENTICATION_NEED|
            SSAP_PERMISSION_ENCRYPTION_NEED|SSAP_PERMISSION_AUTHORIZATION_NEED,
            .operations=SSAP_OPERATE_INDICATION_BIT_READ};
        uuid_setu2(&info.uuid,i?0x1016:0x1015);
        ap_read.add_rc[i]=ssaps_add_property_sync(state.server,control.service,&info,&ap_read.handle[i]);
        if (ap_read.add_rc[i] || ap_read.handle[i]<=(i?ap_read.handle[0]:control.service))return false;
    }
    native_property_info method={.permissions=SSAP_PERMISSION_AUTHENTICATION_NEED|
        SSAP_PERMISSION_ENCRYPTION_NEED|SSAP_PERMISSION_AUTHORIZATION_NEED};
    uuid_setu2(&method_uuid,0x1017);
    method.uuid=method_uuid;
    control.method_rc=ssaps_add_method_event_sync(state.server,control.service,&method,0,&control.method);
    if (control.method_rc || control.method<=ap_read.handle[1])return false;
    native_property_info event={0};
    uuid_setu2(&event.uuid,0x1018);
    control.event_rc=ssaps_add_method_event_sync(state.server,control.service,&event,1,&control.event);
    if (control.event_rc || control.event<=control.method || control.event==UINT16_MAX)return false;
    /* bs_sle_ssaps_service_instance_init+0x318..0x356 uses the actual service
     * and final item as inclusive limits, then registers before starting. */
    control.route_rc=ssaps_register_service_callbacks(&route,control.service,control.event);
    if (control.route_rc)return false;
    control.start_rc=ssaps_start_service(state.server,control.service);
    unsigned key=osal_irq_lock();
    for (unsigned n=0;!control.start_rc && control.phase==SOURCE_STARTING && n<100;++n) {
        osal_irq_restore(key);
        osal_msleep(10);
        key=osal_irq_lock();
    }
    bool ready=!control.start_rc && control.phase==SOURCE_STARTED && !control.invalid && !state.invalid;
    osal_irq_restore(key);
    return ready;
}
#endif

bool hi3372_source_identity_start(void)
{
    static const native_server_callbacks callbacks={.start=native_started,.remove=native_removed,.read=native_read};
    if (state.magic)return false; /* the identified campaign uses one attempt per boot */
    state.magic=0x53524350;
    state.version=1;
    state.size=sizeof(state);
    state.media=source_instance;
    state.phase=SOURCE_STARTING;
    state.server=UINT8_MAX;
    state.connection=UINT32_MAX;
    state.register_rc=state.callbacks_rc=state.add_rc=state.name_rc=state.instance_rc=
        state.start_rc=state.start_status=state.remove_rc=UINT32_MAX;
    sle_uuid_t owner={.len=16,.uuid={0x33,0x72,0x50,0x43,0x4d,0x2d,0x53,0x53,0x41,0x50,1,0,0,0,0,2}};
    sle_uuid_t media;
    uuid_setu2(&media,0x0614);
    state.register_rc=ssaps_register_server(&owner,&state.server);
    if (!state.register_rc) {
        state.callbacks_rc=ssaps_register_multi_callbacks(state.server,&media,&callbacks);
        if (!state.callbacks_rc) state.add_rc=ssaps_add_service_sync(state.server,&media,true,&state.service);
        if (!state.add_rc && state.service) {
            state.name_rc=add_property(0x1063,source_name,sizeof(source_name)-1,&state.name);
            if (!state.name_rc) state.instance_rc=add_property(0x106f,&source_instance,1,&state.instance);
            if (!state.instance_rc && state.name>state.service && state.instance>state.name)
                state.start_rc=ssaps_start_service(state.server,state.service);
        }
    }
    unsigned key=osal_irq_lock();
    for (unsigned n=0;!state.start_rc && state.phase==SOURCE_STARTING && n<100;++n) {
        osal_irq_restore(key);
        osal_msleep(10);
        key=osal_irq_lock();
    }
    bool succeeded=!state.start_rc && state.phase==SOURCE_STARTED && !state.invalid;
    if (!succeeded)state.phase=SOURCE_FAILED;
    osal_irq_restore(key);
#ifdef HI3372_PEER_CONTROL
    if (succeeded && !control_start()) {
        key=osal_irq_lock();
        control.phase=state.phase=SOURCE_FAILED;
        osal_irq_restore(key);
        succeeded=false;
    }
#endif
    if (!succeeded && !state.register_rc)state.remove_rc=ssaps_unregister_server(state.server);
    return succeeded;
}

void hi3372_source_identity_up_locked(uint32_t generation,uint16_t conn)
{
    if (state.phase==SOURCE_STARTED && !state.generation && generation) {
        state.generation=generation;
        state.connection=conn;
        state.active=1;
    }
}

void hi3372_source_identity_down_locked(void)
{ state.active=0; }

uint8_t hi3372_source_identity_observed(uint32_t generation,uint16_t conn)
{
    unsigned key=osal_irq_lock();
    uint8_t media=state.active && state.generation==generation && state.connection==conn &&
        state.instance_reads==1 && state.last_read==state.instance && !state.invalid ? state.media : 0;
    osal_irq_restore(key);
    return media;
}

void hi3372_source_identity_wait(void)
{
    unsigned key=osal_irq_lock();
    unsigned completed=0;
    for (unsigned n=0;state.active && n<350 && completed<50;++n) {
        if (state.instance_reads) ++completed;
        osal_irq_restore(key);
        osal_msleep(10);
        key=osal_irq_lock();
    }
    if (state.active && !state.instance_reads)state.wait_expired=1;
    osal_irq_restore(key);
}
