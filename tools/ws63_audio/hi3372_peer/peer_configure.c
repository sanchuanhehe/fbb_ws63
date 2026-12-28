#include "peer_configure.h"
#ifdef HI3372_PEER_CONTROL
#include "peer_local_audio.h"
static bool local_source_accepted,local_sink_accepted;
#endif
#include "audio_service_config.h"
#include "audio_receive_cache_profile.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#ifdef HI3372_NATIVE_ISO_GROUP
#include "peer_iso_group.h"
#endif
#ifdef HI3372_CONFIGURE_SINK
#include "peer_source_identity.h"
#endif

/* RV32 result records from sle_srv_ssap_client.c.obj::ssapc_find_structure_result_handle.
 * These records and any pointees are borrowed only while the callback runs. */
typedef struct { uint16_t handle; sle_uuid_t uuid; } native_member;
typedef struct {
    uint16_t first,last;
    sle_uuid_t uuid;
    uint8_t property_count;
    const void *properties;
    uint8_t method_count;
    const native_member *methods;
    uint8_t event_count;
    const native_member *events;
} native_summary;
_Static_assert(sizeof(native_member)==20 && offsetof(native_member,uuid)==2, "pinned member ABI");
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(native_summary)==44 && offsetof(native_summary,method_count)==28 &&
               offsetof(native_summary,methods)==32 && offsetof(native_method,value)==4, "pinned SSAP ABI");
#endif
extern errcode_t ssapc_find_structure_all(uint8_t,uint16_t,
    void (*)(uint8_t,uint16_t,uint8_t,native_summary *,errcode_t),bool);
extern errcode_t ssapc_read_req(uint8_t,uint16_t,uint16_t,uint8_t);
extern errcode_t ssapc_call_method_req(uint8_t,uint16_t,native_method *);

enum { IDLE, DISCOVER, PROPERTY, READ, CALL, CONFIGURED, REJECTED, FAILED };
static struct {
    uint32_t magic,version,size,generation,client,conn,phase,active;
    uint32_t discover_rc,discover_status,find_rc,find_status,read_rc,read_status,call_rc,stale;
    uint16_t as_first,as_last,media_first,media_last,handle,media_handle,response_length;
    uint8_t ap,media,response[42];
} record __asm__("hi3372_pcm_config_record") __attribute__((used));
static bool done;
#ifdef HI3372_CONFIGURE_SINK
enum { SINK_IDLE, SINK_WAIT_IDENTITY, SINK_CALL, SINK_CONFIGURED, SINK_REJECTED, SINK_FAILED };
static struct {
    uint32_t magic,version,size,generation,connection,phase,call_rc,invalid;
    uint16_t method,access_point,response_length;
    uint8_t ap,media,response[42];
} sink_record __asm__("hi3372_pcm_sink_config_record") __attribute__((used));
#endif

#ifdef HI3372_NATIVE_OPEN_CONTROL
typedef struct {
    uint32_t call_rc, responses, length;
    uint8_t value[6];
} channel_method_result;
static struct {
    uint32_t magic, version, size, generation, client, conn, method, source, sink;
    uint32_t pending, invalid, opened, member_up, released, member_retired;
    channel_method_result open, release;
} channel_record __asm__("hi3372_pcm_iso_open_record") __attribute__((used));
_Static_assert(sizeof(channel_record)==100, "AS OPEN/RELEASE receipt ABI");

#ifdef HI3372_NATIVE_MEDIA
enum { START_WINDOW_US=2000000u };
static struct {
    uint32_t magic,version,size,generation,conn,armed,started,ran,stopped,closed,remote_stop;
    channel_method_result start,stop;
    channel_method_result fresh;
    uint32_t member,rechecked;
    uint64_t begin_us,first_end_us,fresh_us,end_us;
} methods __asm__("hi3372_media_methods") __attribute__((used));
_Static_assert(sizeof(methods)==144,"AS media methods v2 receipt ABI");
#ifdef HI3372_MEDIA_RESTART
static __typeof__(methods) first_methods __asm__("hi3372_first_media_methods") __attribute__((used));
#endif
/* One OPEN per boot. Keep the actual local cancellation result outside
 * the pinned method receipts. A member DOWN alone is not CM disconnect. */
static bool lost_paths_cancelled;

bool hi3372_configure_fault_closed_locked(uint32_t gen,uint16_t conn)
{
    /* Only hi3372_configure_down_locked clears active after CONFIGURE.
     * The same CM transition also closes the reverse request owner. Its
     * later cancel() can return false because it was already closed. */
    return !osal_in_interrupt() && gen && lost_paths_cancelled &&
        record.generation==gen && record.conn==conn && record.phase==CONFIGURED && !record.active &&
        sink_record.generation==gen && sink_record.connection==conn &&
        sink_record.phase==SINK_CONFIGURED && !sink_record.invalid &&
        channel_record.generation==gen && channel_record.conn==conn && channel_record.client==record.client &&
        channel_record.opened && channel_record.member_up && !channel_record.invalid && !channel_record.pending &&
        !channel_record.released && !channel_record.member_retired &&
        channel_record.release.call_rc==UINT32_MAX && !channel_record.release.responses &&
        methods.generation==gen && methods.conn==conn && methods.armed && methods.started &&
        (!methods.stopped || !methods.remote_stop) && hi3372_control_media_fault_closed_locked(gen,conn);
}
#endif

static void channel_response_locked(uint8_t client,uint16_t conn,const native_method *p)
{
    if (!record.active || client!=channel_record.client || conn!=channel_record.conn ||
        !p || p->handle!=channel_record.method || !p->value ||
#ifdef HI3372_NATIVE_MEDIA
        p->length!=(channel_record.pending==AUDIO_AS_START?4:6) ||
#else
        p->length!=6 ||
#endif
        p->value[0]!=channel_record.pending) {
        ++channel_record.invalid;
        return;
    }
    channel_method_result *result=channel_record.pending==AUDIO_AS_OPEN?&channel_record.open:&channel_record.release;
#ifdef HI3372_NATIVE_MEDIA
    if (channel_record.pending==AUDIO_AS_START)
        result=methods.rechecked?&methods.fresh:&methods.start;
    if (channel_record.pending==AUDIO_AS_STOP)result=&methods.stop;
#endif
    if (result->responses++) { ++channel_record.invalid; return; }
    result->length=p->length;
    memcpy(result->value,p->value,p->length);
}
#endif

bool hi3372_configure_active_locked(void) { return record.active!=0; }
void hi3372_configure_down_locked(void)
{
    if(record.active && record.phase<CONFIGURED)record.phase=FAILED;
#ifdef HI3372_CONFIGURE_SINK
    if(sink_record.phase==SINK_WAIT_IDENTITY || sink_record.phase==SINK_CALL)sink_record.phase=SINK_FAILED;
#endif
    record.active=0;
}
static bool owned(uint8_t client,uint16_t conn,unsigned phase)
{
    if(record.active && record.client==client && record.conn==conn && record.phase==phase && !done)return true;
    ++record.stale;
    return false;
}
static int uuid_is(const sle_uuid_t *value,uint16_t id)
{
    sle_uuid_t expected;
    uuid_setu2(&expected,id);
    return !memcmp(value,&expected,sizeof(expected));
}
static void discovered(uint8_t client,uint16_t conn,uint8_t count,native_summary *items,errcode_t status)
{
    unsigned key=osal_irq_lock();
    if(owned(client,conn,DISCOVER)) {
        record.discover_status=status;
        if(items && !status && count<=16)for(unsigned i=0;i<count;++i) {
            const native_summary *s=&items[i];
            if(uuid_is(&s->uuid,0x0605)) {
                if(s->first!=record.as_first || s->last!=record.as_last || s->method_count>16 ||
                   !s->methods || record.handle) { record.phase=FAILED;break; }
                for(unsigned j=0;j<s->method_count;++j) {
                    const native_member *m=&s->methods[j];
                    if(!uuid_is(&m->uuid,0x1017))continue;
                    if(record.handle || m->handle<=s->first || m->handle>s->last) { record.phase=FAILED;break; }
                    record.handle=m->handle;
                }
            } else if(uuid_is(&s->uuid,0x0614)) {
                if(record.media_first || !s->first || s->last<=s->first ||
                   !(s->last<record.as_first || s->first>record.as_last)) { record.phase=FAILED;break; }
                record.media_first=s->first;
                record.media_last=s->last;
            }
        }
        if(!record.handle || !record.media_first)record.phase=FAILED;
        done=true;
    }
    osal_irq_restore(key);
}
void hi3372_configure_property_locked(uint8_t client,uint16_t conn,native_property *p,errcode_t status)
{
    if(record.phase==DISCOVER)return; /* vendor aggregate owns its intermediate rows */
    if(!owned(client,conn,PROPERTY))return;
    if(!p || status) { record.phase=FAILED;return; }
    if(!uuid_is(&p->uuid,0x106f))return;
    if(record.media_handle || p->handle<=record.media_first || p->handle>record.media_last)record.phase=FAILED;
    else record.media_handle=p->handle;
}
void hi3372_configure_complete_locked(uint8_t client,uint16_t conn,native_completion *p,errcode_t status)
{
    if(record.phase==DISCOVER)return; /* aggregate completion has its own ABI */
    if(!owned(client,conn,PROPERTY))return;
    record.find_status=status;
    if(!p || p->type!=SSAP_FIND_TYPE_PROPERTY || !record.media_handle ||
       (status && status!=SSAP_ERRCODE_ATTRIBUTE_NOT_FOUND && status!=ERRCODE_SSAP_ENTRIES_NOT_FOUND))
        record.phase=FAILED;
    done=true;
}
void hi3372_configure_read_locked(uint8_t client,uint16_t conn,native_read *p,errcode_t status)
{
    if(!owned(client,conn,READ))return;
    record.read_status=status;
    if(status || !p || p->type!=SSAP_PROPERTY_TYPE_VALUE || p->handle!=record.media_handle ||
       p->length!=1 || !p->value || !p->value[0])record.phase=FAILED;
    else record.media=p->value[0];
    done=true;
}
void hi3372_configure_response(uint8_t client,uint16_t conn,native_method *p)
{
    unsigned key=osal_irq_lock();
#ifdef HI3372_NATIVE_OPEN_CONTROL
    if (channel_record.generation) {
        if (channel_record.pending) channel_response_locked(client,conn,p);
        else ++channel_record.invalid;
        osal_irq_restore(key);
        return;
    }
#endif
#ifdef HI3372_CONFIGURE_SINK
    if(sink_record.phase==SINK_CALL) {
        if(!record.active || client!=record.client || conn!=sink_record.connection) {
            ++sink_record.invalid;
        } else if(!p || !p->value || p->handle!=sink_record.method || p->length<4 ||
                  p->length>sizeof(sink_record.response)) {
            ++sink_record.invalid;
            sink_record.phase=SINK_FAILED;
        } else {
            const uint8_t accepted[]={AUDIO_AS_CONFIGURE,1,sink_record.ap,0};
            sink_record.response_length=p->length;
            memcpy(sink_record.response,p->value,p->length);
            sink_record.phase=p->length==sizeof(accepted) && !memcmp(p->value,accepted,sizeof(accepted)) ?
                SINK_CONFIGURED : SINK_REJECTED;
        }
        osal_irq_restore(key);
        return;
    }
#endif

    if(owned(client,conn,CALL)) {
        if(!p || p->handle!=record.handle || !p->value || p->length<4 || p->length>sizeof(record.response))
            record.phase=FAILED;
        else {
            record.response_length=p->length;
            memcpy(record.response,p->value,p->length);
        }
        done=true;
    }
    osal_irq_restore(key);
}
static bool wait_step(errcode_t rc,uint32_t *receipt,unsigned *budget)
{
    unsigned key=osal_irq_lock();
    *receipt=rc;
    while(!rc && record.active && !done && record.phase!=FAILED && *budget) {
        osal_irq_restore(key);
        --*budget;
        osal_msleep(10);
        key=osal_irq_lock();
    }
    bool ok=!rc && record.active && done && record.phase!=FAILED;
    if(!ok)record.phase=FAILED;
    osal_irq_restore(key);
    return ok;
}
static bool next(unsigned phase)
{
    unsigned key=osal_irq_lock();
    bool live=record.active && record.phase!=FAILED;
    if(live) {
        record.phase=phase;
        done=false;
    }
    osal_irq_restore(key);
    return live;
}
static bool configuration_qos(const audio_pcm_format *format, audio_as_sle_qos *qos)
{
    *qos=(audio_as_sle_qos){.interval_us=format->interval_us,.maximum_sdu=format->sdu_bytes,
        .transport_ms=20,.buffer_ms=AUDIO_RECEIVE_CACHE_MS,.set_id=1,.group_id=1};
#if defined(HI3372_NATIVE_ISO_GROUP) && !defined(HI3372_NATIVE_INCOMING_CONTROL)
    return hi3372_peer_iso_group_ids(record.generation,(uint16_t)record.conn,&qos->set_id,&qos->group_id);
#else
    return true;
#endif
}
static audio_result configure_wire(uint8_t ap,uint8_t media,uint8_t request[80],uint16_t *length)
{
    audio_pcm_format format=audio_pcm_16k(10000);
    audio_as_sle_qos qos;
    if (!configuration_qos(&format,&qos)) return AUDIO_E_STATE;
    size_t encoded;
    audio_result r=audio_as_encode_pcm_configuration(&format,&qos,media,request+5,75,&encoded);
    if(r!=AUDIO_OK)return r;
    request[0]=AUDIO_AS_CONFIGURE;request[1]=1;request[2]=ap;
    request[3]=(uint8_t)encoded;request[4]=(uint8_t)(encoded>>8);
    *length=(uint16_t)(encoded+5);
    return AUDIO_OK;
}
void hi3372_configure_source(uint32_t gen,uint8_t client,uint16_t conn,
    uint16_t as_first,uint16_t as_last,const audio_as_peer_endpoint *source)
{
    if(!source || !source->ap || !source->ap_handle || source->ap_handle<=as_first || source->ap_handle>as_last)return;
    unsigned key=osal_irq_lock();
    if(record.generation || !hi3372_configure_link_locked(gen,client,conn)) { osal_irq_restore(key);return; }
    record.magic=0x43464750;record.version=1;record.size=sizeof(record);record.generation=gen;
    record.client=client;record.conn=conn;record.phase=DISCOVER;record.active=1;
    record.as_first=as_first;record.as_last=as_last;record.ap=source->ap;
    record.discover_rc=record.find_rc=record.read_rc=record.call_rc=UINT32_MAX;
    record.discover_status=record.find_status=record.read_status=UINT32_MAX;
    osal_irq_restore(key);
    unsigned budget=500;
    if(!wait_step(ssapc_find_structure_all(client,conn,discovered,true),&record.discover_rc,&budget) ||
       !next(PROPERTY))return;
    native_find find={.type=SSAP_FIND_TYPE_PROPERTY,.start=record.media_first,.end=record.media_last};
    if(!wait_step(ssapc_find_structure(client,conn,&find),&record.find_rc,&budget) || !next(READ))return;
    if(!wait_step(ssapc_read_req(client,conn,record.media_handle,SSAP_PROPERTY_TYPE_VALUE),&record.read_rc,&budget))return;
    uint8_t request[80];uint16_t length;
    if(configure_wire(source->ap,record.media,request,&length)!=AUDIO_OK) {
        (void)next(FAILED);
        return;
    }
    native_method method={record.handle,length,request};
    if(!next(CALL) || !wait_step(ssapc_call_method_req(client,conn,&method),&record.call_rc,&budget))return;
    const uint8_t accepted[]={AUDIO_AS_CONFIGURE,1,source->ap,0};
    bool confirmed=record.response_length==sizeof(accepted) && !memcmp(record.response,accepted,sizeof(accepted));
    if(!next(confirmed?CONFIGURED:REJECTED))return;
#ifdef HI3372_PEER_CONTROL
    if(confirmed)local_sink_accepted=hi3372_local_accept(gen,conn,2,source->ap,record.media,request,length);
#endif
}

#ifdef HI3372_CONFIGURE_SINK
void hi3372_configure_sink(uint32_t gen,uint8_t client,uint16_t conn,const audio_as_peer_endpoint *sink)
{
    unsigned key=osal_irq_lock();
    if(sink_record.phase || !record.active || record.phase!=CONFIGURED || record.generation!=gen ||
       record.client!=client || record.conn!=conn || !hi3372_configure_link_locked(gen,client,conn) ||
       !sink || !sink->ap || sink->ap==record.ap || sink->ap_handle<=record.as_first || sink->ap_handle>record.as_last) {
        osal_irq_restore(key);
        return;
    }
    sink_record.magic=0x534b4350;sink_record.version=1;sink_record.size=sizeof(sink_record);
    sink_record.generation=gen;sink_record.connection=conn;sink_record.phase=SINK_WAIT_IDENTITY;
    sink_record.call_rc=UINT32_MAX;sink_record.method=record.handle;sink_record.access_point=sink->ap_handle;
    sink_record.ap=sink->ap;
    osal_irq_restore(key);

    uint8_t media=0;
    for(unsigned attempts=0;attempts<200 && !media;++attempts) {
        media=hi3372_source_identity_observed(gen,conn);
        if(media)break;
        key=osal_irq_lock();
        bool active=sink_record.phase==SINK_WAIT_IDENTITY;
        osal_irq_restore(key);
        if(!active)return;
        osal_msleep(10);
    }
    uint8_t request[80];uint16_t length;
    audio_result r=configure_wire(sink->ap,media,request,&length);
    key=osal_irq_lock();
    if(r!=AUDIO_OK || sink_record.phase!=SINK_WAIT_IDENTITY || !hi3372_configure_link_locked(gen,client,conn)) {
        sink_record.phase=SINK_FAILED;osal_irq_restore(key);return;
    }
    sink_record.media=media;sink_record.phase=SINK_CALL;
    osal_irq_restore(key);

    native_method method={record.handle,length,request};
    errcode_t rc=ssapc_call_method_req(client,conn,&method);
    key=osal_irq_lock();
    sink_record.call_rc=rc;
    for(unsigned attempts=0;!rc && sink_record.phase==SINK_CALL && attempts<200;++attempts) {
        osal_irq_restore(key);
        osal_msleep(10);
        key=osal_irq_lock();
    }
    if(rc || sink_record.phase==SINK_CALL)sink_record.phase=SINK_FAILED;
#ifdef HI3372_PEER_CONTROL
    bool accepted=sink_record.phase==SINK_CONFIGURED && !sink_record.invalid;
#endif
    osal_irq_restore(key);
#ifdef HI3372_PEER_CONTROL
    if(accepted)local_source_accepted=hi3372_local_accept(gen,conn,1,sink->ap,media,request,length);
#endif
}
#endif

#ifdef HI3372_NATIVE_CONTROLLER_GROUP
bool hi3372_configured_duplex_qos(uint32_t gen,uint8_t client,uint16_t conn,audio_as_sle_qos *qos)
{
    unsigned key=osal_irq_lock();
    bool accepted=record.active && record.phase==CONFIGURED && record.generation==gen &&
        record.client==client && record.conn==conn && sink_record.phase==SINK_CONFIGURED &&
        sink_record.generation==gen && sink_record.connection==conn &&
        hi3372_configure_link_locked(gen,client,conn);
    osal_irq_restore(key);
    audio_pcm_format format=audio_pcm_16k(10000);
    if(!accepted || !configuration_qos(&format,qos))return false;
#ifdef HI3372_PEER_CONTROL
    return local_source_accepted && local_sink_accepted &&
        hi3372_local_prepare(gen,conn,sink_record.media,record.media);
#else
    return true;
#endif
}
#endif

#ifdef HI3372_NATIVE_OPEN_CONTROL
#ifdef HI3372_NATIVE_MEDIA
static bool start_window(uint64_t now)
{
    return methods.begin_us && now>=methods.begin_us && now-methods.begin_us<START_WINDOW_US;
}

/* Include time spent inside the SDK and scheduler. A STOP or RELEASE may
 * still be submitted for cleanup without a usable clock, but cannot be
 * acknowledged as timely. The attempt limit also bounds a stalled clock. */
static bool sample_method_time(uint64_t begin,unsigned limit,uint64_t *now)
{
    uint64_t previous=*now;
    *now=hi3372_media_now_us();
    /* Zero is the media clock's invalid sample. A reversed refusal inside
     * the START window must not authorize a second request. */
    if(*now<previous)*now=0;
    return begin && *now>=begin && *now-begin<(uint64_t)limit*10000u;
}

static bool refused_locked(void)
{
    const uint8_t denied[]={AUDIO_AS_START,1,(uint8_t)channel_record.sink,12};
    return methods.start.call_rc==0 && methods.start.responses==1 &&
        methods.start.length==sizeof(denied) && !memcmp(methods.start.value,denied,sizeof(denied));
}

static bool start_issue_locked(channel_method_result *result,uint64_t now)
{
    uint32_t member;
    uint32_t gen=methods.generation;
    uint16_t conn=(uint16_t)methods.conn;
    if(!now || !methods.armed || methods.started || methods.closed || !record.active ||
       record.generation!=gen || record.conn!=conn || record.client!=channel_record.client ||
       record.phase!=CONFIGURED || sink_record.phase!=SINK_CONFIGURED || sink_record.invalid ||
       sink_record.generation!=gen || sink_record.connection!=conn || sink_record.ap!=channel_record.sink ||
       !channel_record.opened || !channel_record.member_up || channel_record.invalid ||
       channel_record.pending || channel_record.generation!=gen || channel_record.conn!=conn ||
       result->call_rc!=UINT32_MAX || result->responses ||
       !hi3372_local_start_member_locked(gen,conn,&member))return false;
    if(result==&methods.start && !methods.begin_us) {
#ifdef HI3372_MEDIA_RESTART
        if(first_methods.armed) {
            if(first_methods.member!=member || now<=first_methods.end_us ||
               !hi3372_control_media_restart_locked(gen,conn,now))return false;
        } else
#endif
        if(!hi3372_control_media_start_locked(gen,conn,now,false))return false;
        methods.begin_us=now;
        methods.member=member;
        return true;
    }
    if(result!=&methods.fresh || methods.rechecked || methods.member!=member ||
       !refused_locked() || !start_window(methods.first_end_us) || now<methods.first_end_us ||
       !start_window(now) || !hi3372_control_media_start_locked(gen,conn,now,true))return false;
    methods.fresh_us=now;
    methods.rechecked=1;
    return true;
}
#endif

static bool channel_method(uint8_t opcode,channel_method_result *result)
{
    uint8_t source=(uint8_t)channel_record.source,sink=(uint8_t)channel_record.sink;
    uint8_t request[6]={opcode,2,source,sink};
    uint16_t size=4;
    uint8_t success[]={opcode,2,source,0,sink,0};
    uint16_t expected=sizeof(success);
    unsigned limit=250;
#ifdef HI3372_NATIVE_MEDIA
    if(opcode==AUDIO_AS_START) {
        request[1]=success[1]=1;
        request[2]=success[2]=sink;
        size=3;
        expected=4;
    }
    if(opcode==AUDIO_AS_START || opcode==AUDIO_AS_STOP)limit=200;
#endif
    if (opcode==AUDIO_AS_RELEASE) {
        request[3]=1;
        request[4]=sink;
        request[5]=1;
        size=sizeof(request);
    }
    uint8_t client=(uint8_t)channel_record.client;
    uint16_t conn=(uint16_t)channel_record.conn;
#ifdef HI3372_NATIVE_MEDIA
    uint64_t begin=hi3372_media_now_us(),now=begin;
    if(opcode==AUDIO_AS_OPEN && !begin)return false;
#endif
    unsigned key=osal_irq_lock();
    if (!hi3372_configure_link_locked(channel_record.generation,client,conn)) {
        osal_irq_restore(key);
        return false;
    }
#ifdef HI3372_NATIVE_MEDIA
    if(opcode==AUDIO_AS_START && !start_issue_locked(result,now)) {
        osal_irq_restore(key);
        return false;
    }
#endif
    channel_record.pending=opcode;
    osal_irq_restore(key);
    native_method method={(uint16_t)channel_record.method,size,request};
    errcode_t rc=ssapc_call_method_req(client,conn,&method);
#ifdef HI3372_NATIVE_MEDIA
    bool timely=sample_method_time(begin,limit,&now);
#endif
    key=osal_irq_lock();
    result->call_rc=rc;
    for (unsigned elapsed=0; !rc && !result->responses && record.active && elapsed<limit; ++elapsed) {
#ifdef HI3372_NATIVE_MEDIA
        if(!timely || (opcode==AUDIO_AS_START && (!start_window(now) ||
            (methods.rechecked && now<methods.fresh_us) || channel_record.invalid)))break;
#endif
        osal_irq_restore(key);
        osal_msleep(10);
#ifdef HI3372_NATIVE_MEDIA
        timely=sample_method_time(begin,limit,&now);
#endif
        key=osal_irq_lock();
    }
#ifdef HI3372_NATIVE_MEDIA
    /* A reply can arrive while the caller is preempted between the clock
     * sample and taking the lock. Bound the already observed response, then
     * recheck its count and identity. Never read the clock under this lock. */
    if(timely && result->responses) {
        osal_irq_restore(key);
        timely=sample_method_time(begin,limit,&now);
        key=osal_irq_lock();
    }
#endif
    bool accepted=!rc && result->responses==1 && result->length==expected &&
                  !memcmp(result->value,success,expected);
#ifdef HI3372_NATIVE_MEDIA
    accepted=accepted && timely && hi3372_configure_link_locked(channel_record.generation,client,conn);
    if(opcode==AUDIO_AS_START) {
        if(result==&methods.start)methods.first_end_us=now;
        methods.end_us=now;
        accepted=accepted && !channel_record.invalid && start_window(now) &&
                 (!methods.rechecked || now>=methods.fresh_us);
    }
#endif
    channel_record.pending=0;
    osal_irq_restore(key);
    return accepted;
}

#ifdef HI3372_NATIVE_MEDIA
static bool start_source(uint32_t gen,uint16_t conn)
{
    if(channel_method(AUDIO_AS_START,&methods.start))return true;
    /* Only a completed AS refusal ends the first transaction unambiguously.
     * It does not assert peer readiness. A fresh request needs its own
     * success response. No SDK call from the response callback. */
    unsigned key=osal_irq_lock();
    bool denied=refused_locked() && !channel_record.invalid && !channel_record.pending &&
                record.active && start_window(methods.first_end_us) &&
                hi3372_control_media_pristine_locked(gen,conn);
    osal_irq_restore(key);
    return denied && hi3372_local_recheck_paths(gen,conn,methods.member) &&
           channel_method(AUDIO_AS_START,&methods.fresh);
}

static bool run_started_window(uint32_t gen,uint8_t client,uint16_t conn)
{
    methods.started=hi3372_local_source_started(gen,conn);
    if(methods.started)methods.ran=hi3372_local_duplex(gen,conn);
    hi3372_local_sample(gen,conn,MEDIA_DUPLEX_EXIT);
    methods.stopped=methods.started && hi3372_local_stop(gen,conn);
    hi3372_local_sample(gen,conn,MEDIA_LOCAL_STOP_EXIT);
    methods.remote_stop=channel_method(AUDIO_AS_STOP,&methods.stop);
    hi3372_local_sample(gen,conn,MEDIA_PEER_STOP_EXIT);
    if(methods.stopped && methods.remote_stop)return true;
    /* A missing STOP reply cannot authorize releasing an active member. */
    unsigned key=osal_irq_lock();
    if(record.generation==gen && record.conn==conn && record.client==client &&
       record.phase==CONFIGURED && !channel_record.invalid)
        lost_paths_cancelled=hi3372_peer_media_cancel_lost_locked(gen,conn,!record.active);
    osal_irq_restore(key);
    methods.closed=hi3372_control_media_cancel(gen,conn);
    return false;
}

#ifdef HI3372_MEDIA_RESTART
static bool restart_source(uint32_t gen,uint8_t client,uint16_t conn)
{
    unsigned key=osal_irq_lock();
    bool stopped=methods.armed && methods.started && methods.ran && methods.stopped &&
        methods.remote_stop && !methods.closed && !first_methods.armed &&
        !channel_record.pending && !channel_record.invalid && !channel_record.released &&
        !channel_record.member_retired && hi3372_configure_link_locked(gen,client,conn);
    osal_irq_restore(key);
    if(!stopped || !hi3372_local_rearm(gen,conn,methods.member))return false;
    /* No pending method. The AS task owns both records. Reverse requests
     * keep their original server and request-ID watermark. */
    first_methods=methods;
    memset(&methods,0,sizeof(methods));
    methods.magic=first_methods.magic;
    methods.version=first_methods.version;
    methods.size=sizeof(methods);
    methods.generation=gen;
    methods.conn=conn;
    methods.armed=1;
    methods.start.call_rc=methods.stop.call_rc=methods.fresh.call_rc=UINT32_MAX;
    return channel_method(AUDIO_AS_START,&methods.start); /* never retry the second START */
}
#endif
#endif

void hi3372_peer_run_open(uint32_t gen,uint8_t client,uint16_t conn)
{
    unsigned key=osal_irq_lock();
    if (channel_record.generation || record.generation!=gen || record.client!=client ||
        record.conn!=conn || !record.active || record.phase!=CONFIGURED ||
        sink_record.phase!=SINK_CONFIGURED || sink_record.generation!=gen ||
        sink_record.connection!=conn || !hi3372_configure_link_locked(gen,client,conn)) {
        osal_irq_restore(key);
        return;
    }
    channel_record.magic=0x414f4350;
    channel_record.version=1;
    channel_record.size=sizeof(channel_record);
    channel_record.generation=gen;
    channel_record.client=client;
    channel_record.conn=conn;
    channel_record.method=record.handle;
    channel_record.source=record.ap;
    channel_record.sink=sink_record.ap;
    channel_record.open.call_rc=channel_record.release.call_rc=UINT32_MAX;
    osal_irq_restore(key);

#ifdef HI3372_INCOMING_MEMBER_READINESS
    /* The bound 309 control probe owns the genuine B2. Only test native
     * member acceptance after valid duplex CONFIGURE. OPEN stays unissued. */
    channel_record.member_up=hi3372_peer_iso_member_open(gen,conn);
#else
#ifdef HI3372_NATIVE_MEDIA
    methods.magic=0x534d4350;
    methods.version=2;methods.size=sizeof(methods);methods.generation=gen;methods.conn=conn;
    methods.start.call_rc=methods.stop.call_rc=methods.fresh.call_rc=UINT32_MAX;
    methods.armed=hi3372_control_media_arm(gen,conn,2000);
    if(methods.armed)channel_record.opened=channel_method(AUDIO_AS_OPEN,&channel_record.open);
#else
    channel_record.opened=channel_method(AUDIO_AS_OPEN,&channel_record.open);
#endif
    if (channel_record.opened)
        channel_record.member_up=hi3372_peer_iso_member_open(gen,conn);
#endif
#ifdef HI3372_NATIVE_HOST_SDU
    if(channel_record.member_up) {
        /* A rejected second setup may
         * still leave the first direction installed. Close both before
         * asking the peer to release the association. */
#ifdef HI3372_PEER_CONTROL
        if(!hi3372_peer_iso_paths_open(gen,conn) || !hi3372_local_associate(gen,conn)) {
            key=osal_irq_lock();
            ++channel_record.invalid;
            osal_irq_restore(key);
        }
#ifdef HI3372_NATIVE_MEDIA
        else if(!channel_record.invalid && start_source(gen,conn)) {
            if(!run_started_window(gen,client,conn))return;
#ifdef HI3372_MEDIA_RESTART
            if(!restart_source(gen,client,conn)) {
                /* Old borrows or ambiguous remote state stay quarantined. */
                key=osal_irq_lock();
                ++channel_record.invalid;
                osal_irq_restore(key);
                methods.closed=hi3372_control_media_cancel(gen,conn);
                return;
            }
            if(!run_started_window(gen,client,conn))return;
#endif
        }
#endif
#else
        (void)hi3372_peer_iso_paths_open(gen,conn);
#endif
    }
#endif
#ifdef HI3372_NATIVE_MEDIA
    /* No media consumer remains. Refuse queued and later methods before
     * waiting for path removal, even if that removal never completes. */
    if(methods.armed)methods.closed=hi3372_control_media_cancel(gen,conn);
#endif
#ifdef HI3372_NATIVE_HOST_SDU
    if(channel_record.member_up && !hi3372_peer_iso_paths_close(gen,conn)) {
        key=osal_irq_lock();
        ++channel_record.invalid;
        osal_irq_restore(key);
        return;
    }
#endif
    /* RELEASE the remote configuration even if OPEN was rejected or the
     * member never became ready. A missing reply cannot retire native state. */
    channel_record.released=channel_method(AUDIO_AS_RELEASE,&channel_record.release);
    channel_record.member_retired=hi3372_peer_iso_member_retire(gen,conn);
#ifdef HI3372_PEER_CONTROL
    if(channel_record.released && channel_record.member_retired && !hi3372_local_release(gen,conn)) {
        key=osal_irq_lock();
        ++channel_record.invalid;
        osal_irq_restore(key);
    }
#endif
}
#endif
