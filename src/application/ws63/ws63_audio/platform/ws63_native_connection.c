#include "ws63_native_connection.h"
#include "soc_osal.h"
#include <stddef.h>
/* Pinned common btsrv queue:32 records,20 bytes each. Track connection-state
 * messages(group12,id0), parameter request/completion(group12,id1/2),
 * authentication/encryption/removal(group12,id3/4/11), and SSAP
 * groups13/14. Metadata includes queued, consuming and concurrently
 * returning producers; exhaustion is a real error, never an untracked enqueue.
 * Native18/10/19/52/10/10-byte payloads are neither read, copied nor freed here. */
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
extern void btsrv_handle_ssaps_msg(connection_message *);
extern void btsrv_handle_sle_ssap_client_msg(connection_message *);
typedef struct {
    connection_message message;
    unsigned used,sending,entered,finished;
} connection_ticket;
static connection_ticket tickets[CONNECTION_SLOTS];
static ws63_native_connection_stats stats,service_stats,security_stats,parameter_stats;
static unsigned registered;
static int tracked(uint32_t group,uint32_t id)
{ return (group==12 && (id<=4 || id==11)) || group==13 || group==14; }
static ws63_native_connection_stats *counters(uint32_t group,uint32_t id)
{ return group==12?(id==0?&stats:id<=2?&parameter_stats:&security_stats):&service_stats; }
static connection_handler original(uint32_t group)
{
    if(group==13)return btsrv_handle_ssaps_msg;
    if(group==14)return btsrv_handle_sle_ssap_client_msg;
    return btsrv_handle_sle_connection_msg;
}
static __attribute__((noinline)) void original_dispatch(connection_message *m)
{
    if(m->group==13)btsrv_handle_ssaps_msg(m);
    else if(m->group==14)btsrv_handle_sle_ssap_client_msg(m);
    else btsrv_handle_sle_connection_msg(m);
}
static void ticket_retire(connection_ticket *t)
{
    if(!t->sending && t->finished) { t->used=0;--counters(t->message.group,t->message.id)->pending; }
}
static void connection_dispatch(connection_message *message)
{
    if(!message)return;
    if(!tracked(message->group,message->id)) { original_dispatch(message);return; }
    unsigned key=osal_irq_lock();
    ws63_native_connection_stats *st=counters(message->group,message->id);
    connection_ticket *t=NULL;
    for(unsigned i=0;i<CONNECTION_SLOTS;++i)
        if(tickets[i].used && !tickets[i].entered &&
           tickets[i].message.group==message->group && tickets[i].message.id==message->id &&
           tickets[i].message.argument==message->argument && tickets[i].message.extra1==message->extra1 &&
           tickets[i].message.extra2==message->extra2) {
            t=&tickets[i];break;
        }
    if(osal_in_interrupt() || !t || (st->consumer_tid && st->consumer_tid!=osal_get_current_tid())) {
        ++st->faults;osal_irq_restore(key);
        /* Unknown context/ownership: do not run native heap/list code. Retain
         * evidence/resources and require recovery by reset, not a false drain. */
        return;
    }
    st->consumer_tid=osal_get_current_tid();t->entered=1;
    osal_irq_restore(key);
    /* The original calls the application and performs per-message cleanup
     * (including node removal for disconnect). Keep pending until it has
     * returned and freed its notification, not just until callback entry. */
    original_dispatch(message);
    key=osal_irq_lock();t->finished=1;++st->completed;ticket_retire(t);osal_irq_restore(key);
}
void __wrap_btsrv_register_msg_handle_func(uint32_t group,connection_handler handler)
{
    if(group>=12 && group<=14) {
        ws63_native_connection_stats *st=counters(group,0);
        unsigned bit=1u<<(group-12);
        unsigned key=osal_irq_lock();
        if(handler!=original(group) || (registered&bit) || osal_in_interrupt()) {
            ++st->faults;osal_irq_restore(key);
            __real_btsrv_register_msg_handle_func(group,handler);return;
        }
        registered|=bit;osal_irq_restore(key);
        __real_btsrv_register_msg_handle_func(group,connection_dispatch);return;
    }
    __real_btsrv_register_msg_handle_func(group,handler);
}
int32_t __wrap_btsrv_send_simple_msg(uint32_t group,uint32_t id,uintptr_t argument,uintptr_t extra1,uintptr_t extra2)
{
    if(!tracked(group,id))return __real_btsrv_send_simple_msg(group,id,argument,extra1,extra2);
    unsigned key=osal_irq_lock();
    ws63_native_connection_stats *st=counters(group,id);
    connection_ticket *t=NULL;
    for(unsigned i=0;i<CONNECTION_SLOTS;++i)if(!tickets[i].used) { t=&tickets[i];break; }
    if(!(registered&(1u<<(group-12))) || (group==12 && (!argument || extra1 || extra2)) || osal_in_interrupt() || !t ||
       (st!=&security_stats && st!=&parameter_stats && st->producer_tid && st->producer_tid!=osal_get_current_tid())) {
        ++st->faults;++st->rejected;osal_irq_restore(key);
        /* The six audited connection producers free their payload on rejection. SSAP
         * ownership varies; faults forbid recovery, never guess a cleanup. */
        return -3; /* pinned CMSIS osErrorResource; no ownership transfer */
    }
    /* Pairing allocation failure reports auth failure synchronously on the
     * caller's task, unlike normal Host FSM completion. Preserve that native
     * path: security producers may differ, consumers remain the SLE task.
     * Parameter notifications use the same native allocation/queue/free
     * ownership; don't impose an unproven single producer task on them.
     * -1 records mixed producers without claiming a single Host identity. */
    if((st==&security_stats || st==&parameter_stats) && st->producer_tid && st->producer_tid!=osal_get_current_tid())
        st->producer_tid=-1;
    else st->producer_tid=osal_get_current_tid();
    *t=(connection_ticket){.message={group,id,argument,extra1,extra2},.used=1,.sending=1};
    ++st->submitted;++st->pending;if(st->pending>st->high)st->high=st->pending;
    osal_irq_restore(key);
    int32_t result=__real_btsrv_send_simple_msg(group,id,argument,extra1,extra2);
    key=osal_irq_lock();t->sending=0;
    if(result) {
        ++st->rejected;++st->faults;
        if(t->entered)++st->faults; /* native queue cannot both accept and fail */
        /* Audited connection producers free on failure; SSAP producers have different
         * ownership policies. Quarantine metadata on SSAP failure, do not
         * guess a free or invoke an application callback for a failed enqueue. */
        if(group==12)t->finished=1;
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
    if(osal_in_interrupt() || registered!=7 || stats.faults || service_stats.faults || security_stats.faults || parameter_stats.faults ||
       (stats.producer_tid && stats.producer_tid!=osal_get_current_tid()))result=AUDIO_E_STATE;
    else if(stats.pending || service_stats.pending || security_stats.pending || parameter_stats.pending)result=AUDIO_E_BUSY;
    osal_irq_restore(key);return result;
}
void ws63_native_connection_get_stats(ws63_native_connection_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=stats;osal_irq_restore(key);
}

void ws63_native_service_notifications_get_stats(ws63_native_connection_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=service_stats;osal_irq_restore(key);
}

void ws63_native_security_notifications_get_stats(ws63_native_connection_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=security_stats;osal_irq_restore(key);
}

void ws63_native_parameter_notifications_get_stats(ws63_native_connection_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=parameter_stats;osal_irq_restore(key);
}
