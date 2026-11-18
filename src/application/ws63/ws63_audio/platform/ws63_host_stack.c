#include "ws63_host_stack.h"
#include "soc_osal.h"
#include "los_task.h"
#include "tcxo.h"
#include "ws63_response_policy.h"
#include <string.h>
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
#include "ws63_control_journal.h"
#endif
/* Pinned libbg_common fsm.c -> libbt_host osdep.c ABI. Original create_thread
 * fixes schedule_loop at4096 bytes/priority11. Only this exact entry receives
 * the PCM stack budget and the default-OFF response-priority experiment;
 * preserve original behavior for every other native caller. */
typedef void (*host_entry)(void *);
extern void schedule_loop(void *);
extern uint32_t __real_create_thread(host_entry);
extern uint32_t sys_bt_thread_new(const char *,host_entry,void *,uint32_t,uint32_t);
uint32_t __wrap_create_thread(host_entry entry)
{
    if(entry!=schedule_loop)return __real_create_thread(entry);
    return sys_bt_thread_new("schedule_loop",entry,NULL,8192,WS63_AUDIO_HOST_PRIORITY);
}
static struct { uint64_t captured;uint32_t ordinal,tid,size,peak,current,overflow; } stream[8];
static uint32_t stream_count,stream_saturated;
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
        if(phase==3 && point==1 && !final) { stream_count=0;stream_saturated=0; }
        if(final) {
            osal_printk("[AUDIOPCM] HOST_STACK tid=%u size=%u peak=%u current=%u overflow=%u irq=0\r\n",
                tid,info.uwStackSize,info.uwPeakUsed,info.uwCurrUsed,(unsigned)info.bOvf);
            osal_printk("[AUDIOPCM] HOST_STACK_CAPTURE samples=%u records=%u saturated=%u irq=0\r\n",
                stream_count,stream_count<8?stream_count:8,stream_saturated);
            for(unsigned i=0;i<stream_count && i<8;i++)
                osal_printk("[AUDIOPCM] HOST_STACK_PHASE phase=6 point=1 tid=%u size=%u peak=%u current=%u overflow=%u capture_us=%llu sample=%u deferred=1 irq=0\r\n",
                    stream[i].tid,stream[i].size,stream[i].peak,stream[i].current,stream[i].overflow,
                    (unsigned long long)stream[i].captured,stream[i].ordinal);
        } else if(phase==6 && point==1) {
            unsigned i=stream_count<8?stream_count:7;
            stream[i].captured=uapi_tcxo_get_us();stream[i].ordinal=stream_count;stream[i].tid=tid;
            stream[i].size=info.uwStackSize;stream[i].peak=info.uwPeakUsed;
            stream[i].current=info.uwCurrUsed;stream[i].overflow=(unsigned)info.bOvf;
            if(stream_count!=UINT32_MAX)++stream_count;else stream_saturated=1;
        } else {
#if defined(WS63_AUDIO_PCM_COLD_CONTROL) || defined(WS63_AUDIO_PCM_BASELINE_JOURNAL) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
            if(phase<=5) {
                const ws63_control_stack sample={phase,point,tid,info.uwStackSize,info.uwPeakUsed,info.uwCurrUsed,(unsigned)info.bOvf};
                (void)ws63_control_journal_stack(&sample);
            } else /* fault/disconnect/recovery keep their original immediate scope */
#endif
            osal_printk("[AUDIOPCM] HOST_STACK_PHASE phase=%u point=%u tid=%u size=%u peak=%u current=%u overflow=%u irq=0\r\n",
                phase,point,tid,info.uwStackSize,info.uwPeakUsed,info.uwCurrUsed,(unsigned)info.bOvf);
        }
        result=info.uwStackSize==8192 && !info.bOvf && info.uwPeakUsed<=7168 && !stream_saturated?AUDIO_OK:AUDIO_E_RESOURCE;
    }
    key=osal_irq_lock();busy=0;osal_irq_restore(key);return result;
}
audio_result ws63_host_stack_report(void) { return stack_snapshot(0,0,1); }
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{ return phase<=9 && point<=1?stack_snapshot(phase,point,0):AUDIO_E_ARGUMENT; }
