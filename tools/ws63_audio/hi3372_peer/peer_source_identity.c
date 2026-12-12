#include "peer_services.h"
#include "peer_source_identity.h"
#include "soc_osal.h"
#include <stddef.h>
#ifdef HI3372_PEER_CONTROL
#include "audio_service_wire.h"
#include <string.h>
#endif

/* Pinned demo_bmic_rx libbth_gle. The normal SSAPS database owns both
 * property values. The callbacks observe its real start/read, and never send
 * another response to an automatically answered read. */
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
#if UINTPTR_MAX == UINT32_MAX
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

/* Diagnostic discovery only. No local AP has been published. Do not mirror
 * the connected peer's APs or manufacture a successful stream transition.
 * T/XS 30003 Tables 17/18: result 04 for each unknown access point. */
static bool control_reply(const native_control_request *request,uint8_t body[6],size_t *length)
{
    audio_as_request parsed;
    if (!request->value || request->length>251 ||
        audio_as_decode_request(request->value,request->length,&parsed)!=AUDIO_OK ||
        parsed.count>2)return false;
    const audio_as_result unknown[2]={{.code=4},{.code=4}};
    return audio_as_encode_response(&parsed,unknown,parsed.count,body,6,length)==AUDIO_OK;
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
    static const native_server_callbacks lifecycle={.start=control_started};
    static const native_range_callbacks route={.method=control_method};
    control.magic=0x54434350;
    control.version=1;
    control.size=sizeof(control);
    control.phase=SOURCE_STARTING;
    control.server=state.server;
    control.connection=control.add_rc=control.method_rc=control.event_rc=control.route_rc=
        control.start_rc=control.start_status=control.reply_rc=UINT32_MAX;
    sle_uuid_t service;
    uuid_setu2(&service,0x0605);
    control.callbacks_rc=ssaps_register_multi_callbacks(state.server,&service,&lifecycle);
    if (control.callbacks_rc)return false;
    control.add_rc=ssaps_add_service_sync(state.server,&service,true,&control.service);
    if (control.add_rc || control.service<=state.instance)return false;
    native_property_info method={.permissions=SSAP_PERMISSION_AUTHENTICATION_NEED|
        SSAP_PERMISSION_ENCRYPTION_NEED|SSAP_PERMISSION_AUTHORIZATION_NEED};
    uuid_setu2(&method_uuid,0x1017);
    method.uuid=method_uuid;
    control.method_rc=ssaps_add_method_event_sync(state.server,control.service,&method,0,&control.method);
    if (control.method_rc || control.method<=control.service)return false;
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
