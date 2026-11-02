/* Real gate, modeled native completion/clock only. Not hardware readiness proof. */
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "../platform/ws63_boot_gate.c"
static unsigned irq,depth,registration_lost;
static uint64_t clock_us;
static power_callback callback;
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned key) { assert(depth==key+1);depth=key; }
int osal_in_interrupt(void) { return (int)irq; }
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
power_callback get_bth_power_on_comp_callback_interface(void) { return callback; }
void bth_register_power_on_comp_cbk(power_callback cb) { if(!registration_lost)callback=cb; }
static void other(uint32_t status) { (void)status;assert(0); }
static void reset(void)
{ assert(!depth);memset(&gate,0,sizeof(gate));irq=registration_lost=0;clock_us=0;callback=NULL; }
int main(void)
{
    assert(ws63_boot_gate_poll()==AUDIO_E_STATE);
    for(unsigned order=0;order<2;order++) {
        reset();assert(ws63_boot_gate_arm()==AUDIO_OK && callback);
        assert(ws63_boot_gate_arm()==AUDIO_E_STATE);
        assert(ws63_boot_gate_poll()==AUDIO_E_BUSY);
        clock_us=100;
        if(order)ws63_audio_boot_clock_ready(24000000);else callback(0);
        assert(ws63_boot_gate_poll()==AUDIO_E_BUSY);
        clock_us=1000000;
        if(order)callback(0);else ws63_audio_boot_clock_ready(24000000);
        assert(ws63_boot_gate_poll()==AUDIO_OK);
        ws63_boot_gate_stats s;ws63_boot_gate_get_stats(&s);
        assert(s.power_count==s.clock_count && s.power_count==1 && s.ready && s.ready_us==clock_us);
        clock_us+=10000000;assert(ws63_boot_gate_poll()==AUDIO_OK);
        ws63_boot_gate_get_stats(&s);assert(s.ready_us==1000000);
        callback=other;assert(ws63_boot_gate_poll()==AUDIO_E_RESOURCE);
    }
    reset();callback=other;assert(ws63_boot_gate_arm()==AUDIO_E_BUSY && callback==other && !gate.armed);
    reset();registration_lost=1;assert(ws63_boot_gate_arm()==AUDIO_E_RESOURCE);
    reset();irq=1;assert(ws63_boot_gate_arm()==AUDIO_E_CONTEXT && !callback);irq=0;
    assert(ws63_boot_gate_arm()==AUDIO_OK);irq=1;callback(0);irq=0;assert(ws63_boot_gate_poll()==AUDIO_E_CONTEXT);
    reset();assert(ws63_boot_gate_arm()==AUDIO_OK);callback(7);ws63_audio_boot_clock_ready(1);
    assert(ws63_boot_gate_poll()==AUDIO_E_RESOURCE);
    reset();assert(ws63_boot_gate_arm()==AUDIO_OK);callback(0);ws63_audio_boot_clock_ready(0);
    assert(ws63_boot_gate_poll()==AUDIO_E_DATA);
    reset();assert(ws63_boot_gate_arm()==AUDIO_OK);callback(0);callback(0);
    assert(ws63_boot_gate_poll()==AUDIO_E_STATE);
    reset();assert(ws63_boot_gate_arm()==AUDIO_OK);ws63_audio_boot_clock_ready(1);ws63_audio_boot_clock_ready(1);
    assert(ws63_boot_gate_poll()==AUDIO_E_STATE);
    reset();ws63_audio_boot_clock_ready(1);assert(ws63_boot_gate_arm()==AUDIO_E_STATE);
    reset();assert(ws63_boot_gate_arm()==AUDIO_OK);clock_us=4999999;assert(ws63_boot_gate_poll()==AUDIO_E_BUSY);
    clock_us=5000000;assert(ws63_boot_gate_poll()==AUDIO_E_TIMEOUT);
    callback(0);ws63_audio_boot_clock_ready(1);assert(ws63_boot_gate_poll()==AUDIO_E_TIMEOUT);
    reset();clock_us=10;assert(ws63_boot_gate_arm()==AUDIO_OK);clock_us=9;
    assert(ws63_boot_gate_poll()==AUDIO_E_TIMEOUT);
    puts("native startup gate model PASS; no hardware readiness claim");return 0;
}
