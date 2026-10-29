/* Exact native DB layout model; does not establish remote discovery. */
#include "ws63_native_service.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
static uint8_t service[48],member[40],db_service[44],db_member[44];
static unsigned calls,allocation_fail,corrupt,live_service,live_member,in_irq;
static long tid=7;
void *g_ssap_item_list[2];
int osal_in_interrupt(void) { return (int)in_irq; }
long osal_get_current_tid(void) { return tid; }
static void put16(uint8_t *p,unsigned n) { p[0]=(uint8_t)n;p[1]=(uint8_t)(n>>8); }
static void uuid(uint8_t *p,unsigned id) { memset(p,0,17);p[0]=2;put16(p+15,id); }
void *cs_find_item_by_handle(void *head,uint16_t h)
{ assert(!head);return h==16 && live_service?db_service:h==17 && live_member?db_member:NULL; }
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
int main(void)
{
    uint16_t h=123;
    assert(ws63_native_service_prepare(0,0x1017,3)==AUDIO_E_ARGUMENT);
    assert(ws63_native_service_prepare(0x605,0x1017,2)==AUDIO_E_ARGUMENT);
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
    puts("native typed service registration model passed");return 0;
}
