#include "ws63_native_connection.h"
#include "soc_osal.h"
#include <stddef.h>
/* Pinned common btsrv queue:32 records,20 bytes each. Track connection-state
 * message(group12,id0) only. Metadata includes queued, consuming and concurrently
 * returning producers; exhaustion is a real error, never an untracked enqueue.
 * The native18-byte payload is neither copied nor freed by this adapter. */
#define CONNECTION_SLOTS 40u
typedef struct {
    uint32_t group,id;
    uintptr_t argument,extra1,extra2;
} connection_message;
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(connection_message)==20,"native btsrv message ABI");
_Static_assert(offsetof(connection_message,argument)==8,"native payload offset");
#endif
typedef void (*connection_handler)(connection_message *);
extern int32_t __real_btsrv_send_simple_msg(uint32_t,uint32_t,uintptr_t,uintptr_t,uintptr_t);
extern void __real_btsrv_register_msg_handle_func(uint32_t,connection_handler);
extern void btsrv_handle_sle_connection_msg(connection_message *);
typedef struct {
    uintptr_t argument;
    unsigned used,sending,entered,finished;
} connection_ticket;
static connection_ticket tickets[CONNECTION_SLOTS];
static ws63_native_connection_stats stats;
static unsigned registered;
static void ticket_retire(connection_ticket *t)
{
    if(!t->sending && t->finished) { t->used=0;t->argument=0;--stats.pending; }
}
static void connection_dispatch(connection_message *message)
{
    if(!message || message->group!=12 || message->id!=0) {
        btsrv_handle_sle_connection_msg(message);return;
    }
    unsigned key=osal_irq_lock();
    connection_ticket *t=NULL;
    for(unsigned i=0;i<CONNECTION_SLOTS;++i)
        if(tickets[i].used && tickets[i].argument==message->argument && !tickets[i].entered) {
            t=&tickets[i];break;
        }
    if(osal_in_interrupt() || !t || (stats.consumer_tid && stats.consumer_tid!=osal_get_current_tid())) {
        ++stats.faults;osal_irq_restore(key);
        /* Unknown context/ownership: do not run native heap/list code. Retain
         * evidence/resources and require recovery by reset, not a false drain. */
        return;
    }
    stats.consumer_tid=osal_get_current_tid();t->entered=1;
    osal_irq_restore(key);
    /* The original calls the application, then deletes its connection node
     * and frees the notification. Keep pending throughout ALL of that work. */
    btsrv_handle_sle_connection_msg(message);
    key=osal_irq_lock();t->finished=1;++stats.completed;ticket_retire(t);osal_irq_restore(key);
}
void __wrap_btsrv_register_msg_handle_func(uint32_t group,connection_handler handler)
{
    if(group==12) {
        unsigned key=osal_irq_lock();
        if(handler!=btsrv_handle_sle_connection_msg || registered || osal_in_interrupt()) {
            ++stats.faults;osal_irq_restore(key);
            __real_btsrv_register_msg_handle_func(group,handler);return;
        }
        registered=1;osal_irq_restore(key);
        __real_btsrv_register_msg_handle_func(group,connection_dispatch);return;
    }
    __real_btsrv_register_msg_handle_func(group,handler);
}
int32_t __wrap_btsrv_send_simple_msg(uint32_t group,uint32_t id,uintptr_t argument,uintptr_t extra1,uintptr_t extra2)
{
    if(group!=12 || id!=0)return __real_btsrv_send_simple_msg(group,id,argument,extra1,extra2);
    unsigned key=osal_irq_lock();
    connection_ticket *t=NULL;
    for(unsigned i=0;i<CONNECTION_SLOTS;++i)if(!tickets[i].used) { t=&tickets[i];break; }
    if(!registered || !argument || extra1 || extra2 || osal_in_interrupt() || !t ||
       (stats.producer_tid && stats.producer_tid!=osal_get_current_tid())) {
        ++stats.faults;++stats.rejected;osal_irq_restore(key);
        /* Native producer checks nonzero and frees its own18-byte payload. */
        return -3; /* pinned CMSIS osErrorResource; no ownership transfer */
    }
    stats.producer_tid=osal_get_current_tid();
    *t=(connection_ticket){.argument=argument,.used=1,.sending=1};
    ++stats.submitted;++stats.pending;if(stats.pending>stats.high)stats.high=stats.pending;
    osal_irq_restore(key);
    int32_t result=__real_btsrv_send_simple_msg(group,id,argument,extra1,extra2);
    key=osal_irq_lock();t->sending=0;
    if(result) {
        ++stats.rejected;++stats.faults;
        if(t->entered)++stats.faults; /* native queue cannot both accept and fail */
        t->finished=1;
    }
    /* The higher-priority consumer may already have freed the message before
     * the queue API returns. Never dereference argument or reuse this ticket
     * until BOTH sides have finished. */
    ticket_retire(t);osal_irq_restore(key);return result;
}
audio_result ws63_native_connection_quiescent(void)
{
    unsigned key=osal_irq_lock();
    audio_result result=AUDIO_OK;
    if(osal_in_interrupt() || !registered || stats.faults ||
       (stats.producer_tid && stats.producer_tid!=osal_get_current_tid()))result=AUDIO_E_STATE;
    else if(stats.pending)result=AUDIO_E_BUSY;
    osal_irq_restore(key);return result;
}
void ws63_native_connection_get_stats(ws63_native_connection_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=stats;osal_irq_restore(key);
}
