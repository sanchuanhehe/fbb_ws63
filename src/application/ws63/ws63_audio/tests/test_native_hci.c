/* Model only: native queue removal owns and frees both allocations. */
#include "ws63_native_hci.h"
#include "ws63_native_llcp.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>

void *g_gle_fsminst=(void *)1,*hci_fsminst=(void *)2;
static int irq,alloc_fail,allocation,free_count,sends,fallback,role,revalidate_fail;
static long tid=15;
static void *node_base,*payload,*sent;
static const uint8_t map[10]={0x00,0xff,0xbf,0xff,0xff,0xff,0xff,0xff,0xff,0x3f};
unsigned osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned key) { (void)key; }
int osal_in_interrupt(void) { return irq; }
long osal_get_current_tid(void) { return tid; }
static void p32(uint8_t *p,uint32_t v) { memcpy(p,&v,4); }
static uint32_t u32(const uint8_t *p) { uint32_t v;memcpy(&v,p,4);return v; }
#ifdef WS63_AUDIO_PCM_SESSION
#include "ws63_native_hci_owner.h"
static int native_retired=1;
/* Boundary model: actual owner implementation has its separate queue/free
 * tests. Here the real classification adapter must obey its BUSY contract. */
void ws63_native_hci_owner_completion(void *p) { (void)p;native_retired=0; }
audio_result ws63_native_hci_owner_quiescent(void)
{ return native_retired?AUDIO_OK:AUDIO_E_BUSY; }
#endif
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t generation,ws63_iob_parent *out)
{
    assert(acb==3 && generation==9);
    if(tid!=15) return AUDIO_E_CONTEXT;
    if(revalidate_fail && allocation) return AUDIO_E_STALE;
    memset(out,0,sizeof(*out));out->reference.role=(uint8_t)role;return AUDIO_OK;
}
void *pack_hci_gle_par(uint32_t op,uint8_t confirm,uint32_t event,uint16_t mode)
{
    assert(op==0x409 && confirm==43 && event==0x10409 && mode==7);
    allocation++;
    if(alloc_fail==1) return NULL;
    node_base=calloc(1,48);assert(node_base);
    uint8_t *node=(uint8_t *)node_base+8;
    p32(node+4,op);p32(node+20,event);node[24]=(uint8_t)mode;node[36]=confirm;
    return node;
}
void *btos_new(uint32_t length)
{
    assert(length==10);allocation++;
    if(alloc_fail==2) return NULL;
    payload=malloc(length);assert(payload);return payload;
}
void btos_free(void *p)
{
    assert(p && (p==node_base || p==payload));
    if(p==node_base) node_base=NULL; else payload=NULL;
    free(p);free_count++;
}
void gle_hci_command_send(void *p)
{
    const uint8_t *n=p;
    assert(n==(uint8_t *)node_base+8 && u32(n)==0x10000100 && n[12]==10 && n[13]==0);
    assert(u32(n+16)==(uint32_t)(uintptr_t)payload && u32(n+32)!=0);
    assert(!memcmp(payload,map,10));sent=p;sends++;
}
void native_gle_hci_cmd_send_proc_cbk(void *node,const void *response,uint16_t length,uint16_t status)
{ (void)node;(void)response;(void)length;(void)status;fallback++; }
static void reset_case(void)
{
    assert(!node_base && !payload);
    irq=alloc_fail=allocation=free_count=sends=fallback=role=revalidate_fail=0;
    tid=15;g_gle_fsminst=(void *)1;hci_fsminst=(void *)2;sent=NULL;
}
static void submit(void)
{
    int before=free_count;
    uint8_t borrowed[10];memcpy(borrowed,map,10);
    assert(ws63_native_hci_classify(3,9,borrowed)==AUDIO_OK);
    memset(borrowed,0,sizeof(borrowed));assert(!memcmp(payload,map,10));
    assert(sends==1 && free_count==before);
}
static void complete(const void *response,uint16_t len,uint16_t status)
{
    int before=free_count;
    gle_hci_cmd_send_proc_cbk(sent,response,len,status);
    assert(free_count==before); /* hook never frees native-owned data */
#ifdef WS63_AUDIO_PCM_SESSION
    if(!irq && tid==15) {
        ws63_native_hci_result result;
        assert(ws63_native_hci_take_result(3,9,&result)==AUDIO_E_BUSY);
        assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_BUSY);
    }
#endif
    btos_free(payload);btos_free(node_base);sent=NULL;
#ifdef WS63_AUDIO_PCM_SESSION
    native_retired=1;
#endif
}
static ws63_native_hci_result take(audio_result expected)
{
    ws63_native_hci_result r;
    assert(ws63_native_hci_take_result(3,9,&r)==AUDIO_OK && r.result==expected && r.generation==9);
    assert(ws63_native_hci_take_result(3,9,&r)==AUDIO_E_STATE);return r;
}
int main(void)
{
    uint8_t response[4]={9,4,1,0},invalid[10]={0};
    ws63_native_hci_result result,unchanged;
    reset_case();irq=1;assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_hci_classify(3,0,map)==AUDIO_E_ARGUMENT);
    assert(ws63_native_hci_classify(3,9,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_hci_classify(3,9,invalid)==AUDIO_E_ARGUMENT);
    memcpy(invalid,map,10);invalid[0]=1;assert(ws63_native_hci_classify(3,9,invalid)==AUDIO_E_ARGUMENT);
    tid=16;assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_CONTEXT);tid=15;
    role=1;assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_STATE);role=0;
    hci_fsminst=NULL;assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_STATE);assert(!allocation);
    for(int fail=1;fail<=2;fail++) {
        reset_case();alloc_fail=fail;
        assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_RESOURCE && free_count==fail-1);
        alloc_fail=0;submit();complete(response,4,0);take(AUDIO_OK);
    }
    reset_case();revalidate_fail=1;
    assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_STALE && free_count==2 && !sends);
    reset_case();submit();
    memset(&result,0xa5,sizeof(result));unchanged=result;
    assert(ws63_native_hci_take_result(3,9,&result)==AUDIO_E_BUSY && !memcmp(&result,&unchanged,sizeof(result)));
    assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_BUSY);
    uint8_t foreign[40]={0};gle_hci_cmd_send_proc_cbk(foreign,response,4,0);assert(fallback==1);
    complete(response,4,0);
    assert(ws63_native_hci_classify(3,9,map)==AUDIO_E_BUSY);
    assert(ws63_native_hci_take_result(3,10,&result)==AUDIO_E_STALE);
    tid=16;assert(ws63_native_hci_take_result(3,9,&result)==AUDIO_E_CONTEXT);tid=15;
    result=take(AUDIO_OK);assert(result.controller_status==0 && result.native_status==0 && result.response_length==4);
    for(unsigned scenario=0;scenario<8;scenario++) {
        reset_case();submit();uint8_t rsp[4]={9,4,1,0};
        if(scenario==0) { rsp[3]=11;complete(rsp,4,0);result=take(AUDIO_E_STATE);assert(result.controller_status==11); }
        if(scenario==1) { complete(NULL,0,18);result=take(AUDIO_E_CANCELLED);assert(result.native_status==18 && result.controller_status==UINT16_MAX); }
        if(scenario==2) { complete(NULL,0,2);take(AUDIO_E_STATE); }
        if(scenario==3) { complete(rsp,3,0);take(AUDIO_E_DATA); }
        if(scenario==4) { rsp[0]=8;complete(rsp,4,0);take(AUDIO_E_DATA); }
        if(scenario==5) { ((uint8_t *)sent)[32]^=1;complete(rsp,4,0);take(AUDIO_E_DATA); }
        if(scenario==6) { irq=1;complete(rsp,4,0);irq=0;take(AUDIO_E_CONTEXT); }
        if(scenario==7) { tid=16;complete(rsp,4,0);tid=15;take(AUDIO_E_CONTEXT); }
    }
    reset_case();submit();g_gle_fsminst=NULL;hci_fsminst=NULL;
    complete(NULL,0,18);take(AUDIO_E_CANCELLED); /* real native clear after parent loss */
    puts("native HCI model: ownership, actual completion/error, stale owner and clear pass");return 0;
}
