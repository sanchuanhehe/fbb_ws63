#include "ws63_boot_gate.h"
#include "soc_osal.h"
#include "tcxo.h"
/* Pinned libbg_common bth_power_on.c.obj: setter stores one pointer; getter
 * returns it. bt_vendor_init's completion invokes it with a0=0 on its task.
 * Refuse another owner rather than overwrite/chain an unknown callback ABI. */
typedef void (*power_callback)(uint32_t status);
extern power_callback get_bth_power_on_comp_callback_interface(void);
extern void bth_register_power_on_comp_cbk(power_callback);
static ws63_boot_gate_stats gate;
static void power_ready(uint32_t status)
{
    unsigned key=osal_irq_lock();
    if(osal_in_interrupt())gate.fault=AUDIO_E_CONTEXT;
    else if(!gate.armed || gate.power_count)gate.fault=AUDIO_E_STATE;
    else {
        gate.power_count=1;gate.power_status=status;gate.power_us=uapi_tcxo_get_us();
        if(status)gate.fault=AUDIO_E_RESOURCE;
    }
    osal_irq_restore(key);
}
audio_result ws63_boot_gate_arm(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=AUDIO_OK;
    if(gate.armed || gate.fault)r=AUDIO_E_STATE;
    else if(get_bth_power_on_comp_callback_interface())r=AUDIO_E_BUSY;
    else {
        gate.armed=1;gate.armed_us=uapi_tcxo_get_us();
        bth_register_power_on_comp_cbk(power_ready);
        if(get_bth_power_on_comp_callback_interface()!=power_ready) {
            gate.fault=AUDIO_E_RESOURCE;r=gate.fault;
        }
    }
    osal_irq_restore(key);return r;
}
void ws63_audio_boot_clock_ready(uint32_t hz)
{
    unsigned key=osal_irq_lock();
    if(osal_in_interrupt())gate.fault=AUDIO_E_CONTEXT;
    else if(!gate.armed || gate.clock_count)gate.fault=AUDIO_E_STATE;
    else {
        gate.clock_count=1;gate.clock_hz=hz;gate.clock_us=uapi_tcxo_get_us();
        if(!hz)gate.fault=AUDIO_E_DATA;
    }
    osal_irq_restore(key);
}
audio_result ws63_boot_gate_poll(void)
{
    if(osal_in_interrupt())return AUDIO_E_CONTEXT;
    unsigned key=osal_irq_lock();audio_result r=gate.fault;
    uint64_t now=uapi_tcxo_get_us();
    if(r==AUDIO_OK) {
        if(!gate.armed)r=AUDIO_E_STATE;
        else if(get_bth_power_on_comp_callback_interface()!=power_ready)
            r=gate.fault=AUDIO_E_RESOURCE;
        else if(gate.ready)r=AUDIO_OK;
        else if(now<gate.armed_us || now-gate.armed_us>=5000000u)
            r=gate.fault=AUDIO_E_TIMEOUT;
        else if(gate.power_count && gate.clock_count) { gate.ready=1;gate.ready_us=now; }
        else r=AUDIO_E_BUSY;
    }
    osal_irq_restore(key);return r;
}
void ws63_boot_gate_get_stats(ws63_boot_gate_stats *out)
{
    if(!out)return;
    unsigned key=osal_irq_lock();*out=gate;osal_irq_restore(key);
}
