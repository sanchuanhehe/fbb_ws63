/* Pinned Host b7f381be...b9fc0 / Controller017a773c...f6ddc7f.
 * pack_hci_gle_par allocates40B with8B native list prefix. command_remove and
 * command_clear invoke the registered callback BEFORE releasing node/payload.
 * Never synthesize credit, invoke an application callback or free after send. */
#include "ws63_native_hci.h"
#include "ws63_native_llcp.h"
#ifdef WS63_AUDIO_PCM_SESSION
#include "ws63_native_hci_owner.h"
#endif
#include "soc_osal.h"
#include <string.h>
extern void *g_gle_fsminst,*hci_fsminst;
extern void *pack_hci_gle_par(uint32_t,uint8_t,uint32_t,uint16_t);
extern void *btos_new(uint32_t);
extern void btos_free(void *);
extern void gle_hci_command_send(void *);
extern void native_gle_hci_cmd_send_proc_cbk(void *,const void *,uint16_t,uint16_t);
#ifndef WS63_AUDIO_NATIVE_TEST
_Static_assert(sizeof(void *)==4,"Pinned Host command ABI requires RV32");
#endif
static struct {
    uint8_t occupied,complete;
    uint16_t acb;
    uint32_t generation,cookie;
    long owner;
    uint8_t *node;
    ws63_native_hci_result result;
} pending;
static uint32_t next_cookie;
static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v) { put16(p,(uint16_t)v);put16(p+2,(uint16_t)(v>>16)); }
static int valid_map(const uint8_t *map)
{
    if(!map || (map[0]&1u) || (map[2]&0x40u) || (map[9]&0xc0u)) return 0;
    unsigned count=0;
    for(unsigned n=0;n<10;n++) for(unsigned bit=0;bit<8;bit++) count+=(map[n]>>bit)&1u;
    return count>=2;
}
audio_result ws63_native_hci_classify(uint16_t acb,uint32_t generation,const uint8_t map[10])
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!generation || !valid_map(map)) return AUDIO_E_ARGUMENT;
    ws63_iob_parent parent;
    audio_result r=ws63_native_llcp_parent(acb,generation,&parent);
    if(r!=AUDIO_OK) return r;
    if(parent.reference.role) return AUDIO_E_STATE;
    unsigned k=osal_irq_lock();
    if(pending.occupied) { osal_irq_restore(k);return AUDIO_E_BUSY; }
    if(!g_gle_fsminst || !hci_fsminst) { osal_irq_restore(k);return AUDIO_E_STATE; }
    if(next_cookie==UINT32_MAX) { osal_irq_restore(k);return AUDIO_E_RESOURCE; }
    void *host=g_gle_fsminst,*hci=hci_fsminst;
    pending.occupied=1;pending.owner=osal_get_current_tid();pending.acb=acb;
    pending.generation=generation;pending.cookie=++next_cookie;
    osal_irq_restore(k);
    /* Allocate before publication so every allocation failure has unambiguous
     * ownership. gle_hci_cmd_send_proc's void allocation-failure path is not
     * used as an acceptance signal. Fields mirror its audited publication. */
    uint8_t *node=pack_hci_gle_par(0x409,43,0x10409,7);
    uint8_t *payload=node?btos_new(10):NULL;
    r=payload?ws63_native_llcp_parent(acb,generation,&parent):AUDIO_E_RESOURCE;
    if(r==AUDIO_OK && parent.reference.role) r=AUDIO_E_STATE;
    k=osal_irq_lock();
    if(r==AUDIO_OK && (host!=g_gle_fsminst || hci!=hci_fsminst)) r=AUDIO_E_STALE;
    osal_irq_restore(k);
    if(r!=AUDIO_OK) {
        if(payload) btos_free(payload);
        if(node) btos_free(node-8);
        k=osal_irq_lock();memset(&pending,0,sizeof(pending));osal_irq_restore(k);return r;
    }
    memcpy(payload,map,10);
    put32(node,0x10000100u);put16(node+12,10);
    put32(node+16,(uint32_t)(uintptr_t)payload);put32(node+32,pending.cookie);
    k=osal_irq_lock();pending.node=node;osal_irq_restore(k);
    gle_hci_command_send(node);
    return AUDIO_OK;
}
void gle_hci_cmd_send_proc_cbk(void *opaque,const void *response,uint16_t length,uint16_t status)
{
#ifdef WS63_AUDIO_PCM_SESSION
    ws63_native_hci_owner_completion(opaque);
#endif
    unsigned k=osal_irq_lock();
    if(!pending.occupied || opaque!=pending.node) {
        osal_irq_restore(k);native_gle_hci_cmd_send_proc_cbk(opaque,response,length,status);return;
    }
    const uint8_t *node=opaque,*p=response;
    ws63_native_hci_result result={.generation=pending.generation,.native_status=status,
        .controller_status=UINT16_MAX,.response_length=length,.result=AUDIO_E_DATA};
    if(osal_in_interrupt() || pending.owner!=osal_get_current_tid()) result.result=AUDIO_E_CONTEXT;
    else if(u32(node+4)!=0x409 || node[36]!=43 || u32(node+32)!=pending.cookie) result.result=AUDIO_E_DATA;
    else if(status) result.result=status==18?AUDIO_E_CANCELLED:AUDIO_E_STATE;
    else if(p && length==4 && u16(p)==0x409) {
        result.controller_status=p[3];
        result.result=p[3]?AUDIO_E_STATE:AUDIO_OK;
    }
    pending.result=result;pending.complete=1;
    /* Pointer is retired before native free. Only copied status survives; the
     * next request is prohibited until owner-task take_result after return. */
    pending.node=NULL;
    osal_irq_restore(k);
}
audio_result ws63_native_hci_take_result(uint16_t acb,uint32_t generation,ws63_native_hci_result *out)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(!generation || !out) return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(!pending.occupied) r=AUDIO_E_STATE;
    else if(pending.owner!=osal_get_current_tid()) r=AUDIO_E_CONTEXT;
    else if(pending.acb!=acb || pending.generation!=generation) r=AUDIO_E_STALE;
    else if(!pending.complete) r=AUDIO_E_BUSY;
#ifdef WS63_AUDIO_PCM_SESSION
    /* The registered callback runs before original remove/clear frees storage.
     * A copied result is not permission for reentrant native-node reuse. */
    else if((r=ws63_native_hci_owner_quiescent())!=AUDIO_OK) { }
#endif
    else { *out=pending.result;memset(&pending,0,sizeof(pending)); }
    osal_irq_restore(k);return r;
}
