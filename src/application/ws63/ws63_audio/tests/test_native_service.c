/* Exact native DB layout model; does not establish remote discovery. */
#include "ws63_native_service.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
static uint8_t service[48],member[40],db_service[44],db_member[44];
static unsigned calls,allocation_fail,corrupt,live_service,live_member,in_irq;
static long tid=7;
static uint16_t response_id,response_status,response_length;
static uint8_t response_bytes[256];static unsigned response_fail;
uint32_t uapi_ssaps_send_response(uint16_t id,uint16_t status,uint16_t length,const uint8_t *value)
{
    response_id=id;response_status=status;response_length=length;
    if(length)memcpy(response_bytes,value,length);
    return response_fail;
}
static const uint8_t std_base[14]={0x37,0xbe,0xa8,0x80,0xfc,0x70,0x11,0xea,0xb7,0x20,0,0,0,0};
int uuid_check_std_base(const void *p) { return !memcmp((const uint8_t *)p+1,std_base,14); }
static uint8_t extra[44],encoded[64];
static uint16_t encoded_size;
uint16_t native_ssapc_encode_discovery_service(void *list,uint8_t *out,uint16_t cap,uint8_t base,uint8_t len)
{ (void)list;(void)base;(void)len;assert(cap>=encoded_size);memcpy(out,encoded,encoded_size);return encoded_size; }

void *g_ssap_item_list[2];
int osal_in_interrupt(void) { return (int)in_irq; }
long osal_get_current_tid(void) { return tid; }
static void put16(uint8_t *p,unsigned n) { p[0]=(uint8_t)n;p[1]=(uint8_t)(n>>8); }
static void uuid(uint8_t *p,unsigned id) { memset(p,0,17);memcpy(p+1,std_base,14);p[0]=2;put16(p+15,id); }
void *cs_find_item_by_handle(void *head,uint16_t h)
{ assert(!head);return h==16 && live_service?db_service:h==17 && live_member?db_member:h==18 && extra[2]?extra:NULL; }
uint16_t native_cs_reg_character(void *s,void *m)
{
    assert(s==service && m==member);++calls;
    if(allocation_fail)return 0;
    memset(db_member,0,sizeof(db_member));put16(db_member,17);put16(member,17);
    db_member[2]=corrupt?2:member[2];memcpy(db_member+4,member+3,17);
    memcpy(db_member+24,member+20,4);memcpy(db_member+28,member+36,2);
    live_member=1;return 17;
}
static void deleted(void) { live_member=live_service=0;assert(ws63_native_service_forget()==AUDIO_OK); }
static void setup(void)
{
    memset(service,0,sizeof(service));memset(member,0,sizeof(member));
    memset(db_service,0,sizeof(db_service));put16(service,16);put16(db_service,16);
    uuid(service+4,0x605);uuid(db_service+4,0x605);service[47]=1;
    uuid(member+3,0x1017);member[2]=2;member[36]=0x0c;
    live_service=1;allocation_fail=corrupt=0;
}
static void encoding(void)
{
    uint8_t out[64];
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
    assert(cs_reg_character(service,member)==17);
    /* Independent table58/59 vector: method17 + event18, no property. */
    const uint8_t original[]={16,0,18,0,5,6,2,32,0,34,0,6,6,2};
    memcpy(encoded,original,sizeof(original));encoded_size=sizeof(original);extra[2]=4;
    memset(out,0xa5,sizeof(out));
    assert(ws63_native_service_encode(NULL,out,sizeof(out),5,2)==14);
    assert(out[6]==12 && !memcmp(out,original,6) && !memcmp(out+7,original+7,7) && out[14]==0xa5);
    extra[2]=2;ws63_native_service_encode(NULL,out,sizeof(out),5,2);assert(out[6]==6);
    extra[2]=1;ws63_native_service_encode(NULL,out,sizeof(out),5,2);assert(out[6]==5);
    extra[2]=0;ws63_native_service_encode(NULL,out,sizeof(out),5,2);assert(out[6]==4);
    live_member=0;ws63_native_service_encode(NULL,out,sizeof(out),5,2);assert(!memcmp(out,original,14));live_member=1;
    tid=8;ws63_native_service_encode(NULL,out,sizeof(out),5,2);assert(!memcmp(out,original,14));tid=7;
    encoded_size=6;ws63_native_service_encode(NULL,out,sizeof(out),5,2);assert(!memcmp(out,original,6));
    /* Reference/base layouts and foreign services remain native. */
    encoded_size=14;ws63_native_service_encode(NULL,out,sizeof(out),7,2);assert(!memcmp(out,original,14));
    /* Full UUID records also preserve payload and only repair the mask. */
    memset(encoded,0,21);encoded_size=21;put16(encoded,16);put16(encoded+2,18);encoded[20]=2;
    ws63_native_service_encode(NULL,out,sizeof(out),5,16);assert(out[20]==4 && !memcmp(out,encoded,20));
    deleted();
}
int main(void)
{
    encoding();
    uint16_t h=123;
    assert(ws63_native_service_prepare(0,0x1017,3)==AUDIO_E_ARGUMENT);
    assert(ws63_native_service_prepare(0x605,0x1017,1)==AUDIO_E_ARGUMENT);
    in_irq=1;assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_E_CONTEXT);in_irq=0;
    setup();assert(cs_reg_character(service,member)==17 && db_member[2]==2);deleted(); /* unowned untouched */
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
    assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_E_BUSY);
    assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_BUSY && h==123);
    tid=8;assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_CONTEXT);tid=7;
    assert(cs_reg_character(service,member)==17 && member[2]==3 && db_member[2]==3 && db_member[28]==0x0c);
    assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_OK && h==17);
    assert(ws63_native_service_forget()==AUDIO_E_BUSY);
    db_member[2]=2;assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_STALE);
    assert(ws63_native_service_forget()==AUDIO_E_BUSY);db_member[2]=3;
    assert(!cs_reg_character(service,member));assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_STATE);deleted();
    setup();uuid(member+3,0x1018);member[36]=0;
    assert(ws63_native_service_prepare(0x605,0x1018,4)==AUDIO_OK);
    assert(cs_reg_character(service,member)==17 && db_member[2]==4 && db_member[24]==0);deleted();
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
    member[24]=1;unsigned before=calls;assert(!cs_reg_character(service,member) && calls==before && member[2]==2);
    assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_DATA);assert(ws63_native_service_forget()==AUDIO_E_BUSY);deleted();
    for(unsigned offset=20;offset<36;offset++) {
        setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
        member[offset]=1;before=calls;assert(!cs_reg_character(service,member) && calls==before);deleted();
    }
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);member[36]=1;
    assert(!cs_reg_character(service,member));deleted();
    setup();uuid(member+3,0x1018);assert(ws63_native_service_prepare(0x605,0x1018,4)==AUDIO_OK);
    assert(!cs_reg_character(service,member));deleted(); /* event must have no permissions */
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);allocation_fail=1;
    assert(!cs_reg_character(service,member) && member[2]==2);assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_RESOURCE);deleted();
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);corrupt=1;
    assert(!cs_reg_character(service,member));assert(ws63_native_service_resolve(0x605,0x1017,&h)==AUDIO_E_DATA);deleted();
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
    /* Same UUID in another protocol/service is NOT claimed. */
    service[47]=2;assert(cs_reg_character(service,member)==17 && db_member[2]==2);deleted();
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
    uuid(service+4,0x606);assert(cs_reg_character(service,member)==17 && db_member[2]==2);deleted();
    for(unsigned n=0;n<WS63_SERVICE_MEMBERS;n++)assert(ws63_native_service_prepare(0x605,(uint16_t)(0x1017+n),3)==AUDIO_OK);
    assert(ws63_native_service_prepare(0x605,0x1030,4)==AUDIO_E_RESOURCE);deleted();
    setup();assert(ws63_native_service_prepare(0x605,0x1017,3)==AUDIO_OK);
    memset(member+4,0,14);assert(cs_reg_character(service,member)==17 && db_member[2]==2);deleted();
    setup();uuid(member+3,0x1015);member[36]=0x11;member[20]=1;
    assert(ws63_native_service_prepare(0x605,0x1015,WS63_SERVICE_PROPERTY)==AUDIO_OK);
    assert(cs_reg_character(service,member)==17 && member[2]==2 && db_member[28]==0x11);
    assert(ws63_native_service_resolve(0x605,0x1015,&h)==AUDIO_OK && h==17);deleted();
    setup();assert(ws63_native_service_prepare(0x605,0x1015,WS63_SERVICE_PROPERTY)==AUDIO_OK);
    uint8_t value[]={1,2,0,0};
    assert(ws63_native_service_respond(0x1234,0,value,4)==AUDIO_OK);
    value[0]=9;assert(response_id==0x1234 && !response_status && response_length==4 && response_bytes[0]==1);
    assert(ws63_native_service_respond(0x1235,9,NULL,0)==AUDIO_OK && response_status==9 && !response_length);
    assert(ws63_native_service_respond(0x1235,9,value,4)==AUDIO_E_ARGUMENT);
    tid=8;assert(ws63_native_service_respond(0x1235,0,value,4)==AUDIO_E_CONTEXT);tid=7;
    in_irq=1;assert(ws63_native_service_respond(0x1235,0,value,4)==AUDIO_E_CONTEXT);in_irq=0;
    response_fail=22;assert(ws63_native_service_respond(0x1235,0,value,4)==AUDIO_E_RESOURCE);response_fail=0;deleted();
    /* Authorization cannot be silently removed, nor can writes/value storage
     * be smuggled into the explicitly dynamic read-only property contract. */
    for(unsigned kind=0;kind<4;kind++) {
        setup();uuid(member+3,0x1015);member[36]=0x11;member[20]=1;
        if(kind==0)member[36]=1;
        if(kind==1)member[20]=5;
        if(kind==2)member[24]=1;
        if(kind==3)member[36]=0x13;
        assert(ws63_native_service_prepare(0x605,0x1015,WS63_SERVICE_PROPERTY)==AUDIO_OK);
        before=calls;assert(!cs_reg_character(service,member) && calls==before);deleted();
    }
    puts("native typed service registration and discovery mask model passed");return 0;
}
