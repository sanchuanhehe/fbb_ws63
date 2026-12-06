#define WS63_RETIRED_OUTPUT_IMPLEMENTATION
#include "ws63_retired_output.h"
#include "los_task.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

enum { REPORT_LINES = 4, REPORT_SLICE_US = 40000, REPORT_DELAY_TICKS = 2 };

static volatile long report_owner = -1;
static struct {
    uint64_t batch_begin, max_batch_us;
    uint32_t parent, lines, waits, delay_errors, clock_errors;
    unsigned batch_lines;
} out;

bool ws63_retired_output_begin(uint32_t parent)
{
    if (!parent || report_owner >= 0 || osal_in_interrupt()) return false;
    long task = osal_get_current_tid();
    if (task < 0) return false;
    memset(&out, 0, sizeof(out));
    out.parent = parent;
    out.batch_begin = uapi_tcxo_get_us();
    report_owner = task;
    return true;
}

static bool owns_report(void)
{
    return report_owner >= 0 && !osal_in_interrupt() && report_owner == osal_get_current_tid();
}

static uint64_t observe_batch(uint64_t now)
{
    if (!out.batch_begin || now < out.batch_begin) {
        ++out.clock_errors;
        return 0; /* the line count still triggers a wait */
    }
    uint64_t elapsed = now - out.batch_begin;
    if (elapsed > out.max_batch_us) out.max_batch_us = elapsed;
    return elapsed;
}

void ws63_retired_output_after(const char *format)
{
    if (!owns_report() || !format) return;
    size_t size = strlen(format);
    if (!size || format[size - 1] != '\n') return;
    ++out.lines;
    ++out.batch_lines;
    if (observe_batch(uapi_tcxo_get_us()) < REPORT_SLICE_US && out.batch_lines < REPORT_LINES) return;
    /* Only after the SDK print returns and outside the console lock. This is
     * a positive kernel delay, not a same-priority task yield or a WDT feed. */
    if (LOS_TaskDelay(REPORT_DELAY_TICKS) == LOS_OK) ++out.waits;
    else ++out.delay_errors;
    out.batch_lines = 0;
    out.batch_begin = uapi_tcxo_get_us();
}

void ws63_retired_output_end(void)
{
    if (!owns_report()) return;
    if (out.lines) {
        (void)observe_batch(uapi_tcxo_get_us());
        osal_printk("[AUDIOPCM] RETIRED_OUTPUT_PACING version=1 parent=%u lines=%u waits=%u delay_errors=%u clock_errors=%u lines_per_batch=%u slice_us=%u delay_ticks=%u max_batch_us=%llu irq=0\r\n",
            out.parent, out.lines, out.waits, out.delay_errors, out.clock_errors,
            REPORT_LINES, REPORT_SLICE_US, REPORT_DELAY_TICKS, (unsigned long long)out.max_batch_us);
    }
    report_owner = -1;
}
