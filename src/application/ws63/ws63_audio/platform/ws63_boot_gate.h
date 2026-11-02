#ifndef WS63_BOOT_GATE_H
#define WS63_BOOT_GATE_H
#include "ws63_audio.h"
/* Boot only: common Host initialization and SDK clock calibration precede SLE
 * enable. Neither event substitutes for SLE's asynchronous enable callback. */
typedef struct {
    uint64_t armed_us,power_us,clock_us,ready_us;
    uint32_t power_status,clock_hz,power_count,clock_count;
    audio_result fault;
    unsigned armed,ready;
} ws63_boot_gate_stats;
audio_result ws63_boot_gate_arm(void); /* app initializer, before kernel start */
audio_result ws63_boot_gate_poll(void); /* task; BUSY until both real events */
void ws63_boot_gate_get_stats(ws63_boot_gate_stats *);
void ws63_audio_boot_clock_ready(uint32_t hz); /* SDK app_main after calibration */
#endif
