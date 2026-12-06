#ifndef WS63_RETIRED_OUTPUT_H
#define WS63_RETIRED_OUTPUT_H

#include <stdbool.h>
#include <stdint.h>

#ifdef WS63_AUDIO_PCM_RETIRED_PACING
/* Only the normal outlet, after media, parent, timers and journal retire.
 * Open and close on the same Host task. A rejected begin has no ownership. */
bool ws63_retired_output_begin(uint32_t parent);
void ws63_retired_output_end(void);
void ws63_retired_output_after(const char *format);

/* Preserve the exact SDK console and argument handling. Pace only after a
 * complete line and only while this task owns the retired-report scope. */
#ifndef WS63_RETIRED_OUTPUT_IMPLEMENTATION
#define osal_printk(format, ...) \
    do { \
        const char *ws63_report_format = (format); \
        osal_printk(ws63_report_format, ##__VA_ARGS__); \
        ws63_retired_output_after(ws63_report_format); \
    } while (0)
#endif
#endif

#endif
