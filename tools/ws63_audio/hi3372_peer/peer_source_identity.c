#include "peer_source_identity.h"
#include "peer_services.h"
#include "soc_osal.h"
#include <stddef.h>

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
