#include "ws63_native_hci_owner.h"
#include "soc_osal.h"
#include "ws63_native_hci_timer.h"
#include <stddef.h>
#include <string.h>
extern void *gle_hci_get_command_list_head(void);
extern void *gle_hci_get_pend_command(void);
/* Pinned Host b7f381be...; ABI evidence in parent-parameter-abi.txt. Strong
 * definitions plus explicit native aliases intercept same-object calls too.
 * Eight metadata slots, not a larger native queue or a new command allocator. */
extern void native_gle_hci_command_send(void *);
extern void native_gle_hci_command_remove(void *,void *,uint32_t,uint32_t);
extern void native_gle_hci_command_clear(void);
#define COMMAND_SLOTS 8u
typedef struct {
    void *node;
    uint32_t serial;
    uint8_t used,sending,retired,clear_level; /* 0 free,1 control,2+ security class */
} command_ticket;
static command_ticket commands[COMMAND_SLOTS];
static ws63_native_hci_owner_stats stats;
static unsigned clear_level;
static uint32_t next_serial;
static uint32_t u32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static command_ticket *find(void *node)
{
    for(unsigned i=0;i<COMMAND_SLOTS;++i)
        if(commands[i].used && commands[i].node==node)return &commands[i];
    return NULL;
}
static int context(void)
{
    if(osal_in_interrupt() || (stats.owner_tid && stats.owner_tid!=osal_get_current_tid())) {
        ++stats.faults;return 0;
    }
    return 1;
}
static void release(command_ticket *t)
{
    if(t->retired && !t->sending) {
#ifdef WS63_AUDIO_PARENT_AUTH
        if(t->used>=2 && t->used<2+WS63_HCI_SECURITY_COUNT)++stats.security[t->used-2u].retired;
#endif
        t->node=NULL;t->used=0;--stats.pending;++stats.retired;
    }
}
void gle_hci_command_send(void *node)
{
    /* Native callers supply an allocated40B command node. Null/unrelated
     * traffic preserves native handling, without reading an invented payload. */
    uint32_t op=node?u32((const uint8_t *)node+4):0;
#ifdef WS63_AUDIO_PARENT_AUTH
    unsigned security=ws63_hci_security_raw_class(op);
#endif
    if(op!=0xff9807u && op!=0x1808u && op!=0x409u
#ifdef WS63_AUDIO_PARENT_AUTH
       && security==WS63_HCI_SECURITY_COUNT
#endif
       ) {
        native_gle_hci_command_send(node);return;
    }
    unsigned k=osal_irq_lock();
    if(!context()) { osal_irq_restore(k);return; } /* uncertain ownership retained */
    if(!stats.owner_tid)stats.owner_tid=osal_get_current_tid();
    if(find(node)) { ++stats.faults;osal_irq_restore(k);return; } /* never double-enqueue */
    command_ticket *t=NULL;
    for(unsigned i=0;i<COMMAND_SLOTS;++i)if(!commands[i].used) { t=&commands[i];break; }
    if(!t) {
        /* Native owns allocation already; let normal dispatch/release proceed
         * but permanently forbid claiming a fully observed drain this boot. */
        ++stats.faults;osal_irq_restore(k);native_gle_hci_command_send(node);return;
    }
    if(next_serial==UINT32_MAX) {
        ++stats.faults;osal_irq_restore(k);return; /* retain uncertain native allocation */
    }
    *t=(command_ticket){.node=node,.serial=++next_serial,.used=1,.sending=1};
#ifdef WS63_AUDIO_PARENT_AUTH
    if(security<WS63_HCI_SECURITY_COUNT) {
        t->used=(uint8_t)(2u+security);++stats.security[security].submitted;
    }
#endif
    ++stats.submitted;++stats.pending;if(stats.pending>stats.high)stats.high=stats.pending;
    osal_irq_restore(k);
    native_gle_hci_command_send(node);
    k=osal_irq_lock();t->sending=0;release(t);osal_irq_restore(k);
}
#if defined(WS63_AUDIO_COLD_AC1_RESPONDER) || defined(WS63_AUDIO_VENDOR_AC2)
#ifndef WS63_AUDIO_PARENT_AUTH
#error Protected suite comparison requires the authenticated command owner
#endif
/* This private 12-byte setter is pinned to the WS63 Host archive by the build.
 * It differs from the public sle_set_secu_param and from the sample defaults.
 * Read only the manager's policy, never the link or key records. */
#ifdef WS63_AUDIO_COLD_AC1_RESPONDER
extern uint32_t uapi_gle_set_secu_params(const uint8_t *);
#endif
extern void *g_gle_fsminst;
enum { POLICY_SIZE=12, POLICY_OFFSET=60, CIPHER_MASK=6, INTEGRITY_MASK=7 };
static struct {
    const uint8_t *policy;
    uint32_t serial;
    uint8_t invalid,attempted,confirmed,expected[POLICY_SIZE];
} suite;
static const uint8_t *manager_policy(void)
{
    const uint8_t *manager=NULL;
    if(g_gle_fsminst)memcpy(&manager,g_gle_fsminst,sizeof(manager));
    return manager?manager+POLICY_OFFSET:NULL;
}
/* Only the single real query ticket may produce the capability witness.
 * The native remove call owns both pointers and may free them on return. */
static __attribute__((noinline)) void observe_suite_query(const command_ticket *t,
    const uint8_t *p,uint32_t length,uint32_t reason)
{
    static const uint8_t required[4]={3,3,3,0};
    const uint8_t *cmd=t->node;
    if(suite.serial || clear_level || t->retired || reason || length!=8 || !p ||
       u32(cmd+4)!=0x1c07u || cmd[36]!=40 || p[0]!=7 || p[1]!=0x1c ||
       p[3] || memcmp(p+4,required,sizeof(required))) {
        suite.invalid=1;return;
    }
    suite.serial=t->serial;
    suite.policy=manager_policy();
    if(!suite.policy)suite.invalid=1;
}
static int query_retired(void)
{
    return suite.serial && !suite.invalid && !clear_level && !stats.faults &&
        stats.security[WS63_HCI_SECURITY_QUERY].submitted==1 &&
        stats.security[WS63_HCI_SECURITY_QUERY].retired==1 && suite.policy==manager_policy();
}
#ifdef WS63_AUDIO_VENDOR_AC2
int ws63_native_hci_ac2_current(uint32_t generation)
#else
int ws63_native_hci_ac1_current(uint32_t generation)
#endif
{
    return generation==1 && !osal_in_interrupt() && stats.owner_tid==osal_get_current_tid() &&
        suite.confirmed && query_retired() && !memcmp(suite.policy,suite.expected,POLICY_SIZE);
}
#ifdef WS63_AUDIO_VENDOR_AC2
__attribute__((noinline)) audio_result ws63_native_hci_observe_ac2(uint32_t generation)
#else
__attribute__((noinline)) audio_result ws63_native_hci_select_ac1(uint32_t generation)
#endif
{
    static const uint8_t original[POLICY_SIZE]={3,2,0,16,0,0,3,3,3,2,0,5};
    if(generation!=1 || suite.attempted)return AUDIO_E_STATE;
    audio_result r=ws63_native_hci_owner_quiescent();
    if(r!=AUDIO_OK)return r;
    if(!stats.security[WS63_HCI_SECURITY_QUERY].submitted)return AUDIO_E_BUSY;
    if(!query_retired() || stats.submitted!=1 || stats.removed!=1 || stats.cleared)
        return AUDIO_E_SECURITY;
    /* Wait for the native SM callback, not just command retirement. Keep
     * the pairing flags (including the untouched upper nibble) and KE/KDF. */
    uint8_t request[POLICY_SIZE];
    memcpy(request,suite.policy,sizeof(request));
    if(memcmp(request,original,CIPHER_MASK) || request[10] || (request[11]&15u)!=5u)
        return AUDIO_E_SECURITY;
    if(memcmp(request+CIPHER_MASK,original+CIPHER_MASK,4))return AUDIO_E_BUSY;
#ifdef WS63_AUDIO_COLD_AC1_RESPONDER
    request[CIPHER_MASK]=1;request[INTEGRITY_MASK]=1;
#endif
    memcpy(suite.expected,request,sizeof(request));
    suite.attempted=1;
#ifdef WS63_AUDIO_COLD_AC1_RESPONDER
    if(uapi_gle_set_secu_params(request) || !query_retired() ||
#else
    if(!query_retired() ||
#endif
       memcmp(suite.policy,suite.expected,sizeof(request)))return AUDIO_E_SECURITY;
    suite.confirmed=1;
    return AUDIO_OK;
}
#endif
void gle_hci_command_remove(void *node,void *response,uint32_t length,uint32_t reason)
{
    unsigned k=osal_irq_lock();command_ticket *t=find(node);
    int valid=!t || context();
#if defined(WS63_AUDIO_COLD_AC1_RESPONDER) || defined(WS63_AUDIO_VENDOR_AC2)
    if(t && valid && t->used==2u+WS63_HCI_SECURITY_QUERY)
        observe_suite_query(t,response,length,reason);
#endif
    osal_irq_restore(k);
    /* Original unlink, timer deletion, callback, flow control and frees all
     * finish before metadata retirement. Do not dereference node afterward. */
    native_gle_hci_command_remove(node,response,length,reason);
    k=osal_irq_lock();
    if(t && valid) { t->retired=1;++stats.removed;release(t); }
    osal_irq_restore(k);
}
void ws63_native_hci_owner_completion(void *node)
{
    unsigned k=osal_irq_lock();command_ticket *t=find(node);
    if(t && context() && clear_level) {
        /* Only a callback actually reached inside this clear marks a node;
         * queued but not yet listed commands are deliberately left pending. */
        if(clear_level>UINT8_MAX)++stats.faults;
        else t->clear_level=(uint8_t)clear_level;
    }
    osal_irq_restore(k);
}
void gle_hci_command_clear(void)
{
    unsigned k=osal_irq_lock();int valid=context();
    unsigned level=0;
    if(valid && clear_level<UINT8_MAX)level=++clear_level;
    else { ++stats.faults;valid=0; }
    osal_irq_restore(k);
    native_gle_hci_command_clear();
    k=osal_irq_lock();
    if(valid) {
        for(unsigned i=0;i<COMMAND_SLOTS;++i) {
            command_ticket *t=&commands[i];
            if(t->used && t->clear_level==level) {
                t->clear_level=0;t->retired=1;++stats.cleared;release(t);
            }
        }
        --clear_level;
    }
    osal_irq_restore(k);
}
audio_result ws63_native_hci_owner_quiescent(void)
{
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;
    if(osal_in_interrupt() || (stats.owner_tid && stats.owner_tid!=osal_get_current_tid()))r=AUDIO_E_CONTEXT;
    else if(stats.faults)r=AUDIO_E_RESOURCE;
    else if(stats.pending || clear_level)r=AUDIO_E_BUSY;
    osal_irq_restore(k);return r==AUDIO_OK?ws63_native_hci_timer_quiescent():r;
}
void ws63_native_hci_owner_get_stats(ws63_native_hci_owner_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);
}

/* Traverse only the native live list, bounded in task context. A tracked
 * node may already be freed inside original remove before its wrapper returns;
 * metadata pending is NOT permission to dereference that pointer. */
static void *next_native(void *node)
{
    void *next;memcpy(&next,(const uint8_t *)node-8,sizeof(next));return next;
}
audio_result ws63_native_hci_owner_timer_claim(uint16_t opcode,void **node,uint32_t *serial)
{
    if(!node || !serial)return AUDIO_E_ARGUMENT;
    unsigned k=osal_irq_lock();audio_result r=AUDIO_OK;command_ticket *match=NULL;
    if(!context())r=AUDIO_E_CONTEXT;
    else {
        void *p=gle_hci_get_command_list_head(),*pending=gle_hci_get_pend_command();unsigned walked=0;
        for(;p && p!=pending && walked<64;++walked,p=next_native(p)) {
            command_ticket *t=find(p);if(!t || t->retired)continue;
            const uint8_t *bytes=p;
            if((u32(bytes+4)&0x7fffu)!=opcode || (uint16_t)(bytes[8]|((uint16_t)bytes[9]<<8))!=opcode || u32(bytes+28))continue;
            if(match) { r=AUDIO_E_BUSY;break; }
            match=t;
        }
        if(walked==64 && p && p!=pending) { ++stats.faults;r=AUDIO_E_RESOURCE; }
    }
    if(r==AUDIO_OK && !match)r=AUDIO_E_STATE;
    if(r==AUDIO_OK) { *node=match->node;*serial=match->serial; }
    osal_irq_restore(k);return r;
}
int ws63_native_hci_owner_timer_current(void *node,uint32_t serial,uint16_t opcode)
{
    unsigned k=osal_irq_lock();command_ticket *t=find(node);
    int valid=context() && t && !t->retired && t->serial==serial,listed=0;
    if(valid) {
        void *p=gle_hci_get_command_list_head(),*pending=gle_hci_get_pend_command();unsigned walked=0;
        for(;p && p!=pending && walked<64;++walked,p=next_native(p))if(p==node) { listed=1;break; }
        if(walked==64 && p && p!=pending)++stats.faults;
        if(listed) {
            const uint8_t *bytes=node;
            valid=(u32(bytes+4)&0x7fffu)==opcode && (uint16_t)(bytes[8]|((uint16_t)bytes[9]<<8))==opcode;
        } else valid=0;
    }
    osal_irq_restore(k);return valid;
}
