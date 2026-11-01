#include "ws63_native_hci_owner.h"
#include "soc_osal.h"
#include <stddef.h>
/* Pinned Host b7f381be...; ABI evidence in parent-parameter-abi.txt. Strong
 * definitions plus explicit native aliases intercept same-object calls too.
 * Eight metadata slots, not a larger native queue or a new command allocator. */
extern void native_gle_hci_command_send(void *);
extern void native_gle_hci_command_remove(void *,void *,uint32_t,uint32_t);
extern void native_gle_hci_command_clear(void);
#define COMMAND_SLOTS 8u
typedef struct {
    void *node;
    uint8_t used,sending,retired,clear_level;
} command_ticket;
static command_ticket commands[COMMAND_SLOTS];
static ws63_native_hci_owner_stats stats;
static unsigned clear_level;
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
        t->node=NULL;t->used=0;--stats.pending;++stats.retired;
    }
}
void gle_hci_command_send(void *node)
{
    /* Native callers supply an allocated40B command node. Null/unrelated
     * traffic preserves native handling, without reading an invented payload. */
    uint32_t op=node?u32((const uint8_t *)node+4):0;
    if(op!=0xff9807u && op!=0x1808u && op!=0x409u) {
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
    *t=(command_ticket){.node=node,.used=1,.sending=1};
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
    osal_irq_restore(k);return r;
}
void ws63_native_hci_owner_get_stats(ws63_native_hci_owner_stats *out)
{
    if(!out)return;
    unsigned k=osal_irq_lock();*out=stats;osal_irq_restore(k);
}
