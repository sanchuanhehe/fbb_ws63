#include "audio_service_catalog.h"
#include "sle_ssap_server.h"
#include "sle_errcode.h"
#include "ws63_native_service.h"
#include "ws63_native_ssap.h"
#include "soc_osal.h"
#include <string.h>
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
#include "audio_service_properties.h"
#endif
static struct {
    uint8_t server,started,reported,query,done,phase;
    uint16_t provisional,first,last,method,event,local_method,local_event,lcid;
    long task;
    uint32_t generation;
    unsigned services,members;
    errcode_t status,discovery_status;
    uint8_t wrong,local_wrong,active;
} catalog;
/* Pinned native helper supplies the canonical 128-bit base as well as len2.
 * Native discovery classifies by that base, not by len alone. */
extern void uuid_setu2(sle_uuid_t *,uint16_t);
static sle_uuid_t uuid(uint16_t n)
{ sle_uuid_t u;uuid_setu2(&u,n);return u; }
static uint16_t number(const sle_uuid_t *u)
{ return u->len==2?(uint16_t)(u->uuid[14]|((uint16_t)u->uuid[15]<<8)):0; }
audio_result audio_service_catalog_start(uint8_t server)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    catalog.server=server;
    audio_result r=ws63_native_service_prepare(0x0605,0x1017,WS63_SERVICE_METHOD);
    if(r!=AUDIO_OK)return r;
    r=ws63_native_service_prepare(0x0605,0x1018,WS63_SERVICE_EVENT);
    if(r!=AUDIO_OK)return r;
    sle_uuid_t service=uuid(0x0605);
    errcode_t e=ssaps_add_service_sync(server,&service,true,&catalog.provisional);
    if(e)return AUDIO_E_RESOURCE;
    for(unsigned n=0;n<2;n++) {
        ssaps_property_info_t member={.uuid=uuid((uint16_t)(0x1017u+n))};uint16_t ignored;
        e=ssaps_add_property_sync(server,catalog.provisional,&member,&ignored);
        if(e)return AUDIO_E_RESOURCE;
    }
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    r=audio_service_properties_access(server,catalog.provisional);if(r!=AUDIO_OK)return r;
#endif
    e=ssaps_start_service(server,catalog.provisional);
    osal_printk("[AUDIOCTRL] SERVICE_DB_SUBMIT server=%u provisional=%u result=%u irq=%d scope=typed-registration-not-audio-service\r\n",server,catalog.provisional,e,osal_in_interrupt());
    return e?AUDIO_E_RESOURCE:AUDIO_OK;
}
void audio_service_catalog_started(uint8_t server,uint16_t handle,errcode_t status)
{
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    if(audio_service_properties_started(server,handle,status))return;
#endif
    unsigned k=osal_irq_lock();
    if(server!=catalog.server || handle!=catalog.provisional || catalog.started)catalog.local_wrong=1;
    catalog.started=1;catalog.status=status;osal_irq_restore(k);
}
audio_result audio_service_catalog_ready(void)
{
    unsigned k=osal_irq_lock();unsigned started=catalog.started,wrong=catalog.local_wrong;errcode_t status=catalog.status;osal_irq_restore(k);
    if(!started)return AUDIO_E_BUSY;
    if(wrong || status)return AUDIO_E_DATA;
#ifdef WS63_AUDIO_SERVICE_PROPERTIES
    audio_result property_ready=audio_service_properties_ready(catalog.server);
    if(property_ready!=AUDIO_OK)return property_ready;
#endif
    if(catalog.reported)return AUDIO_OK;
    uint16_t method=0,event=0;
    audio_result r=ws63_native_service_resolve(0x0605,0x1017,&method);
    if(r==AUDIO_OK)r=ws63_native_service_resolve(0x0605,0x1018,&event);
    osal_printk("[AUDIOCTRL] SERVICE_DB_LOCAL result=%d method=%u event=%u irq=%d\r\n",r,method,event,osal_in_interrupt());
    if(r==AUDIO_OK) { catalog.reported=1;catalog.local_method=method;catalog.local_event=event; }
    return r;
}
void audio_service_catalog_service(const ssapc_find_service_result_t *p,errcode_t status)
{
    if(!catalog.active || !p || status)return;
    if(number(&p->uuid)!=0x0605)return;
    sle_uuid_t canonical=uuid(0x0605);
    if(memcmp(p->uuid.uuid,canonical.uuid,sizeof(canonical.uuid)))return;
    /* One bounded log call avoids other task logs splitting this evidence
     * record between individual UUID bytes. Never suppress unrelated logs. */
    static const char hex[]="0123456789abcdef";char value[33];
    for(unsigned n=0;n<16;n++) {
        value[2*n]=hex[p->uuid.uuid[n]>>4];value[2*n+1]=hex[p->uuid.uuid[n]&15u];
    }
    value[32]=0;
    osal_printk("[AUDIOCTRL] SERVICE_DB_FOUND first=%u last=%u len=%u uuid=%s irq=%d\r\n",
        p->start_hdl,p->end_hdl,p->uuid.len,value,osal_in_interrupt());
    unsigned k=osal_irq_lock();
    if(catalog.services || catalog.query || catalog.phase)catalog.wrong=1;
    else { ++catalog.services;catalog.first=p->start_hdl;catalog.last=p->end_hdl; }
    osal_irq_restore(k);
}
static void found(void *user,uint32_t generation,uint8_t type,audio_result result,uint8_t error,const audio_ssap_member *members,uint8_t count)
{
    (void)user;
    unsigned k=osal_irq_lock();
    if(!catalog.active || generation!=catalog.generation) { osal_irq_restore(k);return; }
    if(type!=catalog.query || catalog.done || result!=AUDIO_OK || error || count!=1 || !members)catalog.wrong=1;
    else {
        const audio_ssap_member *m=members;
        uint16_t expected=type==4?0x1017:0x1018;
        if(m->uuid!=expected || m->category!=type-1u || m->handle<=catalog.first || m->handle>catalog.last ||
           (type==5 && m->handle==catalog.method))catalog.wrong=1;
        if(type==4)catalog.method=m->handle;else catalog.event=m->handle;
    }
    catalog.members=count;catalog.done=1;catalog.discovery_status=error;
    osal_irq_restore(k);
}
audio_result audio_service_catalog_bind(uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    if(catalog.generation && osal_get_current_tid()!=catalog.task)return AUDIO_E_CONTEXT;
    if(!catalog.reported || catalog.local_wrong || catalog.status)return AUDIO_E_STATE;
    if(catalog.active)return AUDIO_E_BUSY;
    if(!generation || generation<=catalog.generation)return AUDIO_E_STALE;
    const audio_ssap_member members[2]={{catalog.local_method,0x1017,3},{catalog.local_event,0x1018,4}};
    audio_result r=ws63_native_ssap_catalog(lcid,members,2,found,NULL);
    if(r==AUDIO_OK) { catalog.generation=generation;catalog.lcid=lcid;catalog.active=1;catalog.task=osal_get_current_tid(); }
    return r;
}
audio_result audio_service_catalog_retire(uint16_t lcid,uint32_t generation)
{
    if(osal_in_interrupt() || (catalog.generation && osal_get_current_tid()!=catalog.task))return AUDIO_E_CONTEXT;
    if(!generation || catalog.generation!=generation || catalog.lcid!=lcid)return AUDIO_E_STALE;
    audio_result r=ws63_native_ssap_quiescent(lcid,generation);if(r!=AUDIO_OK)return r;
    catalog.active=0;catalog.query=catalog.done=catalog.phase=catalog.wrong=0;
    catalog.first=catalog.last=catalog.method=catalog.event=0;
    catalog.services=catalog.members=0;catalog.discovery_status=0;
    /* Local registered handles and local faults, task and generation history
     * survive. Old completions remain stale even before the next bind. */
    return AUDIO_OK;
}
audio_result audio_service_catalog_peer(uint16_t lcid)
{
    if(!catalog.active || catalog.lcid!=lcid)return AUDIO_E_STATE;
    unsigned k=osal_irq_lock();unsigned phase=catalog.phase,done=catalog.done,wrong=catalog.wrong,members=catalog.members;
    errcode_t status=catalog.discovery_status;osal_irq_restore(k);
    if(wrong) {
        osal_printk("[AUDIOCTRL] SERVICE_DB_ERROR phase=%u query=%u done=%u members=%u services=%u status=%u\r\n",phase,catalog.query,done,members,catalog.services,status);
        return AUDIO_E_DATA;
    }
    if(phase==3)return AUDIO_OK;
    if(phase && !done)return AUDIO_E_BUSY;
    if(phase) {
        osal_printk("[AUDIOCTRL] SERVICE_DB_DISCOVERY type=%u status=%u count=%u method=%u event=%u first=%u last=%u irq=%d\r\n",catalog.query,status,members,catalog.method,catalog.event,catalog.first,catalog.last,osal_in_interrupt());
        /* Native completion commonly uses ATTRIBUTE_NOT_FOUND at range end;
         * an actual member is required regardless of that terminal status. */
        if((status && status!=0x0b && status!=ERRCODE_SSAP_ENTRIES_NOT_FOUND) || members!=1)return AUDIO_E_DATA;
    }
    if(phase==2) { catalog.phase=3;catalog.query=0;return AUDIO_OK; }
    if(catalog.services!=1 || !catalog.first || catalog.last<catalog.first) {
        osal_printk("[AUDIOCTRL] SERVICE_DB_RANGE services=%u first=%u last=%u\r\n",catalog.services,catalog.first,catalog.last);
        return AUDIO_E_DATA;
    }
    uint8_t type=phase?5:4;
    k=osal_irq_lock();catalog.query=type;catalog.done=0;catalog.members=0;catalog.discovery_status=0;osal_irq_restore(k);
    audio_result e=ws63_native_ssap_discover(lcid,type,catalog.first,catalog.last);
    if(e==AUDIO_E_BUSY)return e;
    if(e) { osal_printk("[AUDIOCTRL] SERVICE_DB_REQUEST type=%u result=%d\r\n",type,e);return AUDIO_E_DATA; }
    catalog.phase=(uint8_t)(phase+1u);return AUDIO_E_BUSY;
}

audio_result __attribute__((noinline)) audio_service_catalog_peer_control(uint16_t lcid,uint32_t generation,
    uint16_t media_first,uint16_t media_last)
{
    if(osal_in_interrupt() || catalog.task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!catalog.active || catalog.lcid!=lcid || catalog.generation!=generation)return AUDIO_E_STALE;
    if(!media_first || media_last<=media_first || catalog.services!=1 || !catalog.first ||
       catalog.last<=catalog.first || (media_first<=catalog.last && media_last>=catalog.first))
        return AUDIO_E_DATA;
    return audio_service_catalog_peer(lcid);
}

audio_result audio_service_catalog_peer_handles(uint16_t lcid,uint32_t generation,
    audio_service_control_handles *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || catalog.task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    audio_result result=AUDIO_OK;
    if(!catalog.active || catalog.lcid!=lcid || catalog.generation!=generation)result=AUDIO_E_STALE;
    else if(catalog.wrong)result=AUDIO_E_DATA;
    else if(catalog.phase!=3)result=AUDIO_E_STATE;
    else *out=(audio_service_control_handles){catalog.first,catalog.last,catalog.method,catalog.event};
    osal_irq_restore(key);
    return result;
}

void ws63_native_ssap_observe(uint16_t lcid,const uint8_t *p,uint16_t n)
{
    static unsigned captured;
    if(!n || (p[0]!=4 && p[0]!=5) || captured>=4 || n>80)return;
    ++captured;
    osal_printk("[AUDIOCTRL] SERVICE_DB_WIRE lcid=%u length=%u pdu=",lcid,n);
    for(unsigned i=0;i<n;i++)osal_printk("%02x",p[i]);
    osal_printk(" irq=%d\r\n",osal_in_interrupt());
}
static void event_wire(const char *direction,uint16_t lcid,const uint8_t *p,uint16_t n)
{
    static unsigned captured;
    if(n<2 || n>16 || p[0]!=AUDIO_SSAP_NTF || !(p[1]&4u) || captured>=4)return;
    static const char hex[]="0123456789abcdef";char value[33];
    for(unsigned i=0;i<n;i++) { value[2*i]=hex[p[i]>>4];value[2*i+1]=hex[p[i]&15u]; }
    value[2*n]=0;++captured;
    osal_printk("[AUDIOCTRL] PCM_EVENT_WIRE direction=%s lcid=%u length=%u pdu=%s irq=%d\r\n",direction,lcid,n,value,osal_in_interrupt());
}
void ws63_native_ssap_event_trace(int sent,uint16_t lcid,const uint8_t *p,uint16_t n)
{ event_wire(sent?"tx":"rx",lcid,p,n); }
audio_result audio_service_catalog_methods(uint16_t *local,uint16_t *peer)
{
    if(!local || !peer)return AUDIO_E_ARGUMENT;
    if(catalog.wrong)return AUDIO_E_DATA;
    if(!catalog.active || !catalog.reported || catalog.phase!=3)return AUDIO_E_BUSY;
    *local=catalog.local_method;*peer=catalog.method;return AUDIO_OK;
}
audio_result audio_service_catalog_local_method(uint16_t lcid,uint32_t generation,uint16_t *method)
{
    if(!method)return AUDIO_E_ARGUMENT;
    if(osal_in_interrupt() || catalog.task!=osal_get_current_tid())return AUDIO_E_CONTEXT;
    if(!catalog.active || !catalog.reported || !catalog.local_method)return AUDIO_E_STATE;
    if(catalog.generation!=generation || catalog.lcid!=lcid)return AUDIO_E_STALE;
    *method=catalog.local_method;
    return AUDIO_OK;
}
audio_result audio_service_catalog_events(uint16_t *local,uint16_t *peer)
{
    if(!local || !peer)return AUDIO_E_ARGUMENT;
    if(catalog.wrong)return AUDIO_E_DATA;
    if(!catalog.active || !catalog.reported || catalog.phase!=3)return AUDIO_E_BUSY;
    *local=catalog.local_event;*peer=catalog.event;return AUDIO_OK;
}
