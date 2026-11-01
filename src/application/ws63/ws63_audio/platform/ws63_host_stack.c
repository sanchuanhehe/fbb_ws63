#include "ws63_host_stack.h"
#include "soc_osal.h"
#include "los_task.h"
#include <string.h>
/* Pinned libbg_common fsm.c -> libbt_host osdep.c ABI. Original create_thread
 * fixes schedule_loop at4096 bytes/priority11. Only this exact entry receives
 * the PCM budget; preserve original behavior for every other native caller. */
typedef void (*host_entry)(void *);
extern void schedule_loop(void *);
extern uint32_t __real_create_thread(host_entry);
extern uint32_t sys_bt_thread_new(const char *,host_entry,void *,uint32_t,uint32_t);
uint32_t __wrap_create_thread(host_entry entry)
{
    if(entry!=schedule_loop)return __real_create_thread(entry);
    return sys_bt_thread_new("schedule_loop",entry,NULL,8192,11);
}
static __attribute__((noinline)) audio_result stack_snapshot(unsigned phase,unsigned point,int final)
{
    static TSK_INFO_S info; /* Host-owned, avoid adding another large stack frame. */
    static unsigned busy;
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();
    if(busy) { osal_irq_restore(key);return AUDIO_E_CONTEXT; }
    busy=1;osal_irq_restore(key);
    uint32_t tid=(uint32_t)osal_get_current_tid();
    uint32_t r=LOS_TaskInfoGet(tid,&info);
    audio_result result=AUDIO_E_CONTEXT;
    if(!r && !strcmp(info.acName,"schedule_loop")) {
        if(final)osal_printk("[AUDIOPCM] HOST_STACK tid=%u size=%u peak=%u current=%u overflow=%u irq=0\r\n",
            tid,info.uwStackSize,info.uwPeakUsed,info.uwCurrUsed,(unsigned)info.bOvf);
        else osal_printk("[AUDIOPCM] HOST_STACK_PHASE phase=%u point=%u tid=%u size=%u peak=%u current=%u overflow=%u irq=0\r\n",
            phase,point,tid,info.uwStackSize,info.uwPeakUsed,info.uwCurrUsed,(unsigned)info.bOvf);
        result=info.uwStackSize==8192 && !info.bOvf && info.uwPeakUsed<=7168?AUDIO_OK:AUDIO_E_RESOURCE;
    }
    key=osal_irq_lock();busy=0;osal_irq_restore(key);return result;
}
audio_result ws63_host_stack_report(void) { return stack_snapshot(0,0,1); }
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{ return phase<=9 && point<=1?stack_snapshot(phase,point,0):AUDIO_E_ARGUMENT; }
