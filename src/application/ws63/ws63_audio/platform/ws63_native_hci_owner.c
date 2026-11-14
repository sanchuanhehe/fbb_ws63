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
void gle_hci_command_remove(void *node,void *response,uint32_t length,uint32_t reason)
{
    unsigned k=osal_irq_lock();command_ticket *t=find(node);
    int valid=!t || context();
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
