#include "ws63_native_service.h"
#include "soc_osal.h"
#include <string.h>
extern uint16_t native_cs_reg_character(void *,void *);
extern void *cs_find_item_by_handle(void *,uint16_t);
extern void *g_ssap_item_list[2];
extern int uuid_check_std_base(const void *);
extern uint16_t native_ssapc_encode_discovery_service(void *,uint8_t *,uint16_t,uint8_t,uint8_t);
extern uint32_t uapi_ssaps_send_response(uint16_t,uint16_t,uint16_t,const uint8_t *);
typedef struct {
    uint16_t service_uuid,member_uuid,handle,service_handle;
    uint8_t category,used,attempted;
    audio_result result;
} claim;
static claim claims[WS63_SERVICE_MEMBERS];
static long owner;
static uint8_t have_owner,registering;
static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
/* Native UUID struct is len +16 bytes; 16-bit value is in bytes15..16,
 * NOT bytes1..2. Verified uuid_setu2/uuid_getu2 in the pinned Host archive. */
static int uuid(const uint8_t *p,uint16_t wanted) { return p[0]==2 && uuid_check_std_base(p) && u16(p+15)==wanted; }
static int context(void) { return !osal_in_interrupt() && (!have_owner || osal_get_current_tid()==owner); }
audio_result ws63_native_service_respond(uint16_t request,uint8_t status,const uint8_t *value,uint16_t length)
{
    if(!context() || !have_owner || registering)return AUDIO_E_CONTEXT;
    if(length>256 || (length && !value) || (status && length) || status>0x13)return AUDIO_E_ARGUMENT;
    return uapi_ssaps_send_response(request,status,length,value)?AUDIO_E_RESOURCE:AUDIO_OK;
}
static claim *find(uint16_t service,uint16_t member)
{
    for(unsigned n=0;n<WS63_SERVICE_MEMBERS;n++)if(claims[n].used &&
        claims[n].service_uuid==service && claims[n].member_uuid==member)return &claims[n];
    return NULL;
}
audio_result ws63_native_service_prepare(uint16_t service,uint16_t member,uint8_t category)
{
    if(!context() || registering)return AUDIO_E_CONTEXT;
    if(!service || !member || category<WS63_SERVICE_PROPERTY || category>WS63_SERVICE_EVENT)return AUDIO_E_ARGUMENT;
    if(find(service,member))return AUDIO_E_BUSY;
    for(unsigned n=0;n<WS63_SERVICE_MEMBERS;n++)if(!claims[n].used) {
        claims[n]=(claim){.service_uuid=service,.member_uuid=member,.category=category,.used=1,.result=AUDIO_E_BUSY};
        owner=osal_get_current_tid();have_owner=1;return AUDIO_OK;
    }
    return AUDIO_E_RESOURCE;
}
static int live(const claim *c)
{
    const uint8_t *item=cs_find_item_by_handle(g_ssap_item_list[0],c->handle);
    const uint8_t *service=cs_find_item_by_handle(g_ssap_item_list[0],c->service_handle);
    return item && service && u16(item)==c->handle && item[2]==c->category &&
        uuid(item+4,c->member_uuid) && service[2]==0 && uuid(service+4,c->service_uuid);
}
audio_result ws63_native_service_resolve(uint16_t service,uint16_t member,uint16_t *handle)
{
    if(!context() || registering)return AUDIO_E_CONTEXT;
    if(!handle)return AUDIO_E_ARGUMENT;
    claim *c=find(service,member);if(!c)return AUDIO_E_STATE;
    if(c->result!=AUDIO_OK)return c->result;
    if(!live(c))return AUDIO_E_STALE;
    *handle=c->handle;return AUDIO_OK;
}
audio_result ws63_native_service_forget(void)
{
    if(!context() || registering)return AUDIO_E_CONTEXT;
    /* Never release a reservation while even a damaged/reused native handle
     * remains. Native service deletion is the caller's normal SDK operation. */
    for(unsigned n=0;n<WS63_SERVICE_MEMBERS;n++)if(claims[n].used &&
        ((claims[n].handle && cs_find_item_by_handle(g_ssap_item_list[0],claims[n].handle)) ||
         (claims[n].service_handle && cs_find_item_by_handle(g_ssap_item_list[0],claims[n].service_handle))))return AUDIO_E_BUSY;
    memset(claims,0,sizeof(claims));have_owner=0;return AUDIO_OK;
}
uint16_t cs_reg_character(void *service,void *member)
{
    uint8_t *s=service,*m=member;claim *c=NULL;
    if(s && m && s[47]==1 && s[45]==0 && s[4]==2 && m[3]==2 &&
        uuid_check_std_base(s+4) && uuid_check_std_base(m+3))c=find(u16(s+19),u16(m+18));
    if(!c)return native_cs_reg_character(service,member);
    if(!context() || registering) { c->result=AUDIO_E_CONTEXT;return 0; }
    if(c->attempted) { c->result=AUDIO_E_STATE;return 0; }
    c->attempted=1;c->service_handle=u16(s);
    /* Zero-value native builder nodes only. Methods/events cannot carry data,
     * descriptors or property operations. Explicit dynamic READ properties
     * retain their category, READ permission and required app authorization.
     * T/XS20001 tables37/38: methods carry security permissions only; events
     * have neither data nor permissions. Never silently strip unsafe flags. */
    unsigned nonempty=0;
    unsigned start=c->category==WS63_SERVICE_PROPERTY?24u:20u;
    for(unsigned n=start;n<36;n++)nonempty|=m[n]; /* value/descriptors, plus method operations */
    uint16_t permissions=u16(m+36);
    int flags=c->category==WS63_SERVICE_PROPERTY?
        (u16(m+20)==1 && !u16(m+22) && (permissions&0x11u)==0x11u && !(permissions&~0x1du)):
        (!(permissions&~0x1cu) && (c->category!=WS63_SERVICE_EVENT || !permissions));
    if(!c->service_handle || m[2]!=2 || u16(m)!=0 || nonempty ||
       !flags) {
        c->result=AUDIO_E_DATA;return 0;
    }
    registering=1;m[2]=c->category;
    c->handle=native_cs_reg_character(s,m);
    registering=0;
    if(!c->handle) { m[2]=2;c->result=AUDIO_E_RESOURCE;return 0; }
    c->result=live(c)?AUDIO_OK:AUDIO_E_DATA;
    return c->result==AUDIO_OK?c->handle:0;
}

/* The original encoder already owns ordering, capacity, UUID format and DB
 * ranges. Repair table59's member mask ONLY for explicitly claimed services.
 * Walk actual registered items; holes and unclaimed properties are preserved.
 * The native encoder's (end>start ? 2 : 0) loses methods/events. */
uint16_t ws63_native_service_encode(void *list,uint8_t *out,uint16_t capacity,uint8_t base,uint8_t uuid_length)
{
    uint16_t used=native_ssapc_encode_discovery_service(list,out,capacity,base,uuid_length);
    unsigned step=(unsigned)base+uuid_length;
    if(!context() || !out || base!=5 || (uuid_length!=2 && uuid_length!=16) ||
       used>capacity || used%step)return used;
    for(unsigned offset=0;offset<used;offset+=step) {
        uint8_t *record=out+offset;
        uint16_t first=u16(record),last=u16(record+2);
        unsigned owned=0;
        for(unsigned n=0;n<WS63_SERVICE_MEMBERS;n++)if(claims[n].used &&
            claims[n].result==AUDIO_OK && claims[n].service_handle==first && live(&claims[n]))owned=1;
        if(!owned || last<first)continue;
        uint8_t mask=0;
        for(uint32_t handle=(uint32_t)first+1u;handle<=last;handle++) {
            const uint8_t *item=cs_find_item_by_handle(g_ssap_item_list[0],(uint16_t)handle);
            if(item && item[2]>=1 && item[2]<=4)mask|=(uint8_t)(1u<<(item[2]-1u));
        }
        record[4u+uuid_length]=mask;
    }
    return used;
}
