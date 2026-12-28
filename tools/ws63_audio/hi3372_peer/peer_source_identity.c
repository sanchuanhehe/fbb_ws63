#include "peer_services.h"
#include "peer_source_identity.h"
#include "soc_osal.h"
#include <stddef.h>
#ifdef HI3372_PEER_CONTROL
#include "audio_service_peer.h"
#include "peer_local_audio.h"
#include <string.h>
#ifdef HI3372_NATIVE_MEDIA
#include "driver/systick.h"
#include "driver/tcxo.h"
/* SDK socmn2/include/shared/clock_calibration.h, also used for tickless PM.
 * The platform header itself pulls in target-only HAL definitions. */
extern uint32_t clk_32k_calibration_get_freq(void);
#ifdef HI3372_MEMBER_CLOCK
#include "peer_media_rate.h"
#endif
#endif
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

/* T/XS 30003 Tables 17/18 distinguish an unavailable operation from an
 * unknown AP. Only the application task may confirm an executed operation. */
static bool control_reply(const uint8_t *value,uint16_t bytes,bool executed,uint8_t body[6],size_t *length)
{
    audio_as_request parsed;
    if (!value || bytes>251 || audio_as_decode_request(value,bytes,&parsed)!=AUDIO_OK ||
        parsed.count>2)return false;
    audio_as_iterator it;
    audio_as_iterate(&parsed,&it);
    audio_as_result result[2]={0};
    for (unsigned i=0;i<parsed.count;++i) {
        audio_as_entry entry;
        if (audio_as_next(&it,&entry)!=AUDIO_OK)return false;
        result[i].code=entry.id==1 || entry.id==2 ? (executed?0:12) : 4;
    }
    return audio_as_encode_response(&parsed,result,parsed.count,body,6,length)==AUDIO_OK;
}

static void prepare_reply_locked(uint16_t conn,uint16_t request,const uint8_t body[6],size_t length)
{
    control.busy=1;
    control.generation=state.generation;
    control.connection=conn;
    control.request=request;
    control.reply_length=(uint8_t)length;
    memcpy(control.reply,body,sizeof(control.reply));
    control.reply_rc=UINT32_MAX;
}

/* control.busy reserves the response storage across the unlocked SDK call.
 * The pinned native interface copies the bytes (+0xaa) before SAPI (+0xf8). */
static errcode_t post_reply(void)
{
    const native_control_response response={control.request,control.reply_length,control.reply};
    return ssaps_send_method_response(control.server,(uint16_t)control.connection,&response);
}

static void posted_locked(errcode_t rc)
{
    control.reply_rc=rc;
    if (!rc)++control.replies;
    control.busy=0;
}

#ifdef HI3372_NATIVE_MEDIA
enum media_phase { MEDIA_OFF, MEDIA_ARMED, MEDIA_QUEUED, MEDIA_OWNED, MEDIA_POSTING, MEDIA_CLOSED };
static struct {
    uint64_t armed_us,received_us;
    uint32_t magic,version,size,phase,generation,connection,timeout_ms;
    uint32_t offered,taken,actions,action_ok,posted,posted_ok,expired,cancelled;
    uint32_t duplicate,occupied,stale,ambiguous,failed,reply_rc;
    uint16_t seen,last_id;
    hi3372_media_request slot;
} media __asm__("hi3372_media_control_record") __attribute__((used));

/* One arm per boot. A callback can be preempted while reading the clock,
 * even within the same tick as the first START or a fresh issue. */
static uint32_t media_attempt;
static uint64_t media_issue_us;

/* The observed TCXO timeline went backwards between arm and START.
 * The low-power timer counts through tickless idle. Pin its scale once,
 * so a later oscillator recalibration cannot rebase an in-flight session.
 * This owner cannot be rearmed in the same boot. TCXO is evidence only. */
static struct {
    uint32_t generation,hz;
    uint64_t arm_tcxo_us,request_tcxo_us,request_us;
    uint32_t seen,backward;
} media_clock __asm__("hi3372_media_clock") __attribute__((used));
_Static_assert(sizeof(media_clock)==40,"local clock evidence ABI");

static uint64_t tick_time(uint64_t count,uint32_t hz)
{
    if(!hz || count>UINT64_MAX/1000000u)return 0;
    return count*1000000u/hz;
}

static uint64_t systick_us(uint32_t hz)
{
    return hz?tick_time(uapi_systick_get_count(),hz):0;
}

#ifdef HI3372_MEMBER_CLOCK
typedef struct {
    uint32_t magic,version,size,generation,connection,local_hz,selected_hz,reason;
    hi3372_rate_read before,after;
    uint64_t tick,check;
} member_rate_record;
static member_rate_record member_rate __asm__("hi3372_member_rate") __attribute__((used));
_Static_assert(sizeof(member_rate_record)==72,"member rate receipt");

static uint32_t check_rate(const member_rate_record *r)
{
    if(r->before.magic!=SHARE_RECORD_MAGIC || r->after.magic!=SHARE_RECORD_MAGIC)return 1;
    if(r->before.finished!=1 || r->after.finished!=1)return 2;
    if(!r->before.hz || r->before.hz!=r->after.hz)return 3;
    /* One board, one frozen diagnostic. Necessary intersection of the three
     * previous event brackets, not a general oscillator spec or calibration. */
    if(r->before.hz<33185 || r->before.hz>34161)return 4;
    if(!r->tick || r->check<r->tick || !tick_time(r->check,r->before.hz))return 5;
    return 0;
}
#endif

uint64_t hi3372_media_now_us(void)
{
    return systick_us(media_clock.hz);
}

/* demo_bmic_rx ssaps_method_handle+0x6a..78 allocates incrementing 16-bit
 * request IDs (zero included). ssaps_send_user_method_response searches by
 * ID. A late callback must never answer a still-held request by accident. */
static bool media_intercept_locked(uint16_t conn,const native_control_request *request,
                                   uint64_t now,uint64_t tcxo,uint32_t attempt)
{
    uint16_t delta=(uint16_t)(request->request-media.last_id);
    if (media.seen && (!delta || delta>=0x8000u)) {
        if ((media.phase==MEDIA_QUEUED || media.phase==MEDIA_OWNED) &&
            request->request==media.slot.request_id)media.ambiguous=1;
        ++media.duplicate;
        ++control.denied;
        return true;
    }
    media.seen=1;
    media.last_id=request->request;
    const uint8_t *p=request->value;
    if (!p || !((request->length==3 && (p[0]==AUDIO_AS_START || p[0]==AUDIO_AS_STOP) &&
                  p[1]==1 && p[2]==2) ||
                 (request->length==4 && p[0]==AUDIO_AS_STOP && p[1]==2 && p[2]==1 && p[3]==2)))
        return false;
    if (media.phase!=MEDIA_ARMED) {
        if (media.phase==MEDIA_QUEUED || media.phase==MEDIA_OWNED)++media.occupied;
        return false; /* A distinct operation gets the ordinary refusal. */
    }
    if (!media_clock.seen) {
        media_clock.seen=1;
        media_clock.request_us=now;
        media_clock.request_tcxo_us=tcxo;
    }
    if (now<media.armed_us)media_clock.backward=1;
    if (media.generation!=state.generation || media.connection!=conn ||
        attempt!=media_attempt ||
        now<media_issue_us || media.offered==UINT32_MAX) {
        ++media.failed;
        media.phase=MEDIA_CLOSED;
        return false;
    }
    media.slot=(hi3372_media_request){.generation=state.generation,.token=++media.offered,
        .conn=conn,.method=control.method,.request_id=request->request,.length=(uint8_t)request->length};
    memcpy(media.slot.body,p,request->length);
    media.received_us=now;
    media.ambiguous=0;
    media.phase=MEDIA_QUEUED;
    return true;
}

bool hi3372_control_media_arm(uint32_t generation,uint16_t conn,uint32_t timeout_ms)
{
    if (osal_in_interrupt() || !timeout_ms)return false;
#ifdef HI3372_MEMBER_CLOCK
    member_rate_record rate={.magic=0x314b434d,.version=1,.size=sizeof(rate),
                             .generation=generation,.connection=conn};
    rate.local_hz=clk_32k_calibration_get_freq();
    rate.before=published_rate();
    rate.tick=uapi_systick_get_count();
    uint64_t tcxo=uapi_tcxo_get_us();
    rate.check=uapi_systick_get_count();
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    rate.after=published_rate();
    rate.reason=check_rate(&rate);
    uint32_t hz=rate.reason?0:rate.before.hz;
    uint64_t now=tick_time(rate.tick,hz);
    unsigned key=osal_irq_lock();
    bool owner=!member_rate.magic && media.phase==MEDIA_OFF && !control.busy &&
        generation==state.generation && control_bound_locked(control.server,conn);
    if(owner) {
        rate.selected_hz=hz;
        member_rate=rate;
    }
    bool ok=owner && now;
#else
    uint32_t hz=clk_32k_calibration_get_freq();
    uint64_t now=systick_us(hz);
    uint64_t tcxo=uapi_tcxo_get_us();
    unsigned key=osal_irq_lock();
    bool ok=now && media.phase==MEDIA_OFF && !control.busy && generation==state.generation &&
        control_bound_locked(control.server,conn);
#endif
    if (ok) {
        media_clock.generation=generation;
        media_clock.hz=hz;
        media_clock.arm_tcxo_us=tcxo;
        media.armed_us=now;
        media_issue_us=now;
        media_attempt=0;
        media.generation=generation;
        media.connection=conn;
        media.timeout_ms=timeout_ms;
        media.phase=MEDIA_ARMED;
    }
    osal_irq_restore(key);
    return ok;
}

static bool media_unused_locked(uint32_t gen,uint16_t conn)
{
    return gen && state.generation==gen && media.generation==gen && media.connection==conn &&
        control_bound_locked(control.server,conn) && !control.busy && media.phase==MEDIA_ARMED &&
        !media.offered && !media.expired && !media.stale && !media.failed;
}

bool hi3372_control_media_pristine_locked(uint32_t gen,uint16_t conn)
{
    return !media.seen && media_unused_locked(gen,conn);
}

bool hi3372_control_media_start_locked(uint32_t gen,uint16_t conn,uint64_t now,bool fresh)
{
    uint32_t prior=fresh?1u:0u;
    if (media_attempt!=prior || now<media_issue_us ||
        (fresh && media.seen) || !media_unused_locked(gen,conn))return false;
    media_issue_us=now;
    media_attempt=prior+1;
    return true;
}

/* Check the single borrowed slot and all completions through its token.
 * Neither the request ID (which wraps) nor the operation count alone suffices. */
static bool reverse_actions_locked(uint32_t gen,uint16_t conn,uint32_t expected)
{
    const hi3372_media_request *r=&media.slot;
    return !control.busy && !ap_read.busy &&
        control.generation==gen && control.connection==conn &&
        media.offered==expected && media.taken==expected && media.actions==expected &&
        media.action_ok==expected && media.posted==expected && media.posted_ok==expected &&
        !media.reply_rc && !media.failed && !media.ambiguous && !media.cancelled && !media.stale &&
        r->generation==gen && r->conn==conn && r->token==expected &&
        r->method==control.method && r->length==3 &&
        r->body[0]==AUDIO_AS_START && r->body[1]==1 && r->body[2]==2;
}

#ifdef HI3372_MEDIA_RESTART
static bool reverse_reply_locked(uint32_t gen,uint16_t conn,uint32_t expected)
{
    const hi3372_media_request *r=&media.slot;
    return reverse_actions_locked(gen,conn,expected) && !control.malformed && !control.denied &&
        control.requests==expected && control.replies==expected && !control.reply_rc &&
        control.request==r->request_id && control.reply_length==4 && !control.reply[3] &&
        !memcmp(control.reply,r->body,3) && media.seen && media.last_id==r->request_id &&
        !media.duplicate && !media.occupied && !media.expired;
}

/* 1/2 are the original START and its optional explicit-refusal reissue.
 * Keep the first token, request-ID watermark and clock. A callback already
 * sampling its clock across this edge must fail the existing attempt check. */
enum { MEDIA_RESTART_ATTEMPT=3 };
bool hi3372_control_media_restart_locked(uint32_t gen,uint16_t conn,uint64_t now)
{
    if(osal_in_interrupt() || !gen || gen!=state.generation || gen!=media.generation ||
       conn!=media.connection || !control_bound_locked(control.server,conn) ||
       media.phase!=MEDIA_ARMED || (media_attempt!=1 && media_attempt!=2) ||
       media_clock.backward || !now || now<media.received_us || now<media_issue_us ||
       !reverse_reply_locked(gen,conn,1))return false;
    media_issue_us=now;
    media_attempt=MEDIA_RESTART_ATTEMPT;
    return true;
}
#endif

static bool media_current_locked(uint32_t gen,uint16_t conn)
{
    if (media.generation!=gen || media.connection!=conn)return false;
    if (gen==state.generation && control_bound_locked(control.server,conn))return true;
    ++media.stale;
    media.phase=MEDIA_CLOSED;
    return false;
}

static bool media_timely_locked(uint64_t now)
{
    if (now>=media.received_us && now-media.received_us<(uint64_t)media.timeout_ms*1000u)
        return !media.ambiguous;
    ++media.expired;
    return false;
}

/* Claims the only response before dropping the lock. After an SDK error or
 * loss of the parent, the application owns cleanup; never retry this ID. */
static bool media_post_and_unlock(unsigned key,bool executed,bool close)
{
    const hi3372_media_request *r=&media.slot;
    uint8_t body[6]={0};
    size_t length;
    if (control.busy || !control_reply(r->body,r->length,executed,body,&length)) {
        ++media.failed;
        media.phase=MEDIA_CLOSED;
        osal_irq_restore(key);
        return false;
    }
    media.phase=MEDIA_POSTING;
    prepare_reply_locked(r->conn,r->request_id,body,length);
    osal_irq_restore(key);
    errcode_t rc=post_reply();
    key=osal_irq_lock();
    posted_locked(rc);
    media.reply_rc=rc;
    if (!rc) {
        ++media.posted;
        if (executed)++media.posted_ok;
    }
    bool ok=!rc && media.phase==MEDIA_POSTING && media_current_locked(r->generation,r->conn);
    if (!ok)++media.failed;
    media.phase=ok && !close?MEDIA_ARMED:MEDIA_CLOSED;
    osal_irq_restore(key);
    return ok;
}

bool hi3372_control_media_take(uint32_t gen,uint16_t conn,hi3372_media_request *out)
{
    if (!out || osal_in_interrupt())return false;
    uint64_t now=hi3372_media_now_us();
    unsigned key=osal_irq_lock();
    if (media.phase!=MEDIA_QUEUED || control.busy || !media_current_locked(gen,conn)) {
        osal_irq_restore(key);
        return false;
    }
    if (!media_timely_locked(now)) {
        (void)media_post_and_unlock(key,false,false);
        return false;
    }
    *out=media.slot;
    ++media.taken;
    media.phase=MEDIA_OWNED;
    osal_irq_restore(key);
    return true;
}

bool hi3372_control_media_finish(const hi3372_media_request *r,bool action_ok)
{
    if (!r || osal_in_interrupt())return false;
    uint64_t now=hi3372_media_now_us();
    unsigned key=osal_irq_lock();
    if (media.phase!=MEDIA_OWNED || r->token!=media.slot.token ||
        r->method!=media.slot.method || r->request_id!=media.slot.request_id ||
        r->length!=media.slot.length || memcmp(r->body,media.slot.body,r->length) ||
        !media_current_locked(r->generation,r->conn)) {
        osal_irq_restore(key);
        return false;
    }
    ++media.actions;
    if (action_ok)++media.action_ok;
    bool timely=media_timely_locked(now);
    bool posted=media_post_and_unlock(key,action_ok && timely,!timely);
    return timely && posted;
}

bool hi3372_control_media_cancel(uint32_t gen,uint16_t conn)
{
    if (osal_in_interrupt())return false;
    unsigned key=osal_irq_lock();
    if (media.phase==MEDIA_OFF || media.phase==MEDIA_CLOSED || !media_current_locked(gen,conn)) {
        osal_irq_restore(key);
        return false;
    }
    if (media.phase==MEDIA_QUEUED || media.phase==MEDIA_OWNED) {
        ++media.cancelled;
        return media_post_and_unlock(key,false,true);
    }
    bool idle=media.phase==MEDIA_ARMED && !control.busy;
    media.phase=MEDIA_CLOSED;
    osal_irq_restore(key);
    return idle;
}

bool hi3372_control_media_fault_closed_locked(uint32_t gen,uint16_t conn)
{
    /* CLOSED can race the SDK return. Require matching completed actions
     * before passing on to local, path, credit and Controller checks. */
    if(osal_in_interrupt() || !gen || state.generation!=gen || state.connection!=conn ||
       state.active || state.invalid || control.invalid || media.phase!=MEDIA_CLOSED ||
       media.generation!=gen || media.connection!=conn)return false;
#ifdef HI3372_MEDIA_RESTART
    /* Only restart_locked publishes attempt 3, after validating token 1. */
    if(media_attempt==MEDIA_RESTART_ATTEMPT)
        return media_clock.seen && !media_clock.backward && media_clock.generation==gen &&
            media_clock.request_us>=media.armed_us && media_clock.request_us<=media_issue_us &&
            media.received_us>=media_issue_us && reverse_reply_locked(gen,conn,2);
#endif
    return reverse_actions_locked(gen,conn,1);
}
#endif

static void control_method(uint8_t server,uint16_t conn,const native_control_request *request)
{
#ifdef HI3372_NATIVE_MEDIA
    /* Use the same ACPU lock as publication. Do not hold it across either
     * clock call. The bmic target has no lock-free atomic word builtins. */
    unsigned sample_key=osal_irq_lock();
    uint32_t attempt=media_attempt,hz=media_clock.hz;
    osal_irq_restore(sample_key);
    bool irq=osal_in_interrupt();
    uint64_t now=irq?0:systick_us(hz);
    uint64_t tcxo=irq?0:uapi_tcxo_get_us();
#endif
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
#ifdef HI3372_NATIVE_MEDIA
    if (media_intercept_locked(conn,request,now,tcxo,attempt)) {
        osal_irq_restore(key);
        return;
    }
#endif
    control.busy=1;
    uint32_t generation=state.generation;
    osal_irq_restore(key);

    uint8_t body[6]={0};
    size_t length;
    bool valid=control_reply(request->value,request->length,false,body,&length);
    key=osal_irq_lock();
    if (!valid || state.generation!=generation || !control_bound_locked(server,conn)) {
        if (valid)++control.denied;
        else ++control.malformed;
        control.busy=0;
        osal_irq_restore(key);
        return;
    }
    prepare_reply_locked(conn,request->request,body,length);
    osal_irq_restore(key);

    errcode_t rc=post_reply();
    key=osal_irq_lock();
    posted_locked(rc);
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
#ifdef HI3372_NATIVE_MEDIA
    media.magic=0x434d4350;
    media.version=1;
    media.size=sizeof(media);
    media.reply_rc=UINT32_MAX;
#endif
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
    sle_uuid_t identity_uuid;
    uuid_setu2(&identity_uuid,0x0614);
    state.register_rc=ssaps_register_server(&owner,&state.server);
    if (!state.register_rc) {
        state.callbacks_rc=ssaps_register_multi_callbacks(state.server,&identity_uuid,&callbacks);
        if (!state.callbacks_rc) state.add_rc=ssaps_add_service_sync(state.server,&identity_uuid,true,&state.service);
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
{
    state.active=0;
#ifdef HI3372_NATIVE_MEDIA
    if (media.phase==MEDIA_QUEUED || media.phase==MEDIA_OWNED)++media.cancelled;
    media.phase=MEDIA_CLOSED;
#endif
}

uint8_t hi3372_source_identity_observed(uint32_t generation,uint16_t conn)
{
    unsigned key=osal_irq_lock();
    uint8_t instance=state.active && state.generation==generation && state.connection==conn &&
        state.instance_reads==1 && state.last_read==state.instance && !state.invalid ? state.media : 0;
    osal_irq_restore(key);
    return instance;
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
