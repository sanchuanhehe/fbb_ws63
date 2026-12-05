#include "peer_configure.h"
#include "audio_service_config.h"
#include "audio_receive_cache_profile.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>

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

bool hi3372_configure_active_locked(void) { return record.active!=0; }
void hi3372_configure_down_locked(void)
{
    if(record.active && record.phase<CONFIGURED)record.phase=FAILED;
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
    audio_pcm_format format=audio_pcm_16k(10000);
    audio_as_sle_qos qos={.interval_us=format.interval_us,.maximum_sdu=format.sdu_bytes,
        .transport_ms=20,.buffer_ms=AUDIO_RECEIVE_CACHE_MS,.set_id=1,.group_id=1};
    uint8_t request[80]={AUDIO_AS_CONFIGURE,1,source->ap};
    size_t length;
    if(audio_as_encode_pcm_configuration(&format,&qos,record.media,request+5,sizeof(request)-5,&length)!=AUDIO_OK) {
        (void)next(FAILED);
        return;
    }
    request[3]=(uint8_t)length;request[4]=(uint8_t)(length>>8);
    native_method method={record.handle,(uint16_t)(length+5),request};
    if(!next(CALL) || !wait_step(ssapc_call_method_req(client,conn,&method),&record.call_rc,&budget))return;
    const uint8_t accepted[]={AUDIO_AS_CONFIGURE,1,source->ap,0};
    (void)next(record.response_length==sizeof(accepted) && !memcmp(record.response,accepted,sizeof(accepted))
               ? CONFIGURED : REJECTED);
}
