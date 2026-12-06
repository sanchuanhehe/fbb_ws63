#include "ws63_audio_nmi.h"
#include "chip_io.h"
#include "debug_print.h"
#include "platform_core.h"
#include "systick_porting.h"

/* These read-only APPS register offsets mirror non_os_nmi.c. */
#define NMI_RAW_OFFSET  4u
#define NMI_MASK_OFFSET 8u

/* Each sample has one task writer. The NMI may interrupt between a stamp
 * and its count update, so the counter and stamp are adjacent observations.
 * The RTC low word is native ticks, with no TCXO service or lock in NMI. */
typedef struct {
    volatile uint32_t rtc;
    volatile uint32_t count;
} progress_sample;

static progress_sample idle_feed;
static progress_sample host_enter;
static progress_sample host_exit;

static volatile struct {
    uint32_t rtc;
    uint32_t idle_count, idle_rtc;
    uint32_t enter_count, enter_rtc;
    uint32_t exit_count, exit_rtc;
    uint16_t raw, masked, enabled;
    unsigned entry;
} evidence;

static inline void record_progress(progress_sample *sample)
{
    sample->rtc = readl(RTC_TIME_OUT_L);
    ++sample->count;
}

#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
uint32_t ws63_audio_nmi_rtc_now(void)
{
    return readl(RTC_TIME_OUT_L);
}
#endif

void ws63_audio_nmi_idle_kicked(void)
{
    record_progress(&idle_feed);
}

void ws63_audio_nmi_host_enter(void)
{
    record_progress(&host_enter);
}

void ws63_audio_nmi_host_exit(void)
{
    record_progress(&host_exit);
}

static void capture(unsigned entry)
{
    if (evidence.entry) {
        return;
    }
    evidence.raw = readw(NMI_CTL_REG_BASE_ADDR + NMI_RAW_OFFSET);
    evidence.masked = readw(NMI_CTL_REG_BASE_ADDR + NMI_MASK_OFFSET);
    evidence.enabled = readw(NMI_CTL_REG_BASE_ADDR);
    evidence.rtc = readl(RTC_TIME_OUT_L);
    evidence.idle_count = idle_feed.count;
    evidence.idle_rtc = idle_feed.rtc;
    evidence.enter_count = host_enter.count;
    evidence.enter_rtc = host_enter.rtc;
    evidence.exit_count = host_exit.count;
    evidence.exit_rtc = host_exit.rtc;
    evidence.entry = entry;
}

void ws63_audio_nmi_capture(void)
{
    capture(1); /* Board NMI entry, before its task and stack dumps. */
}

void ws63_audio_nmi_report(void)
{
    capture(2); /* Fallback for a fatal route that did not reach the board hook. */
    PRINT("AUDIO_NMI_HW version=1 entry=%u raw=0x%x masked=0x%x enabled=0x%x rtc=%u\r\n",
        evidence.entry, (unsigned)evidence.raw, (unsigned)evidence.masked, (unsigned)evidence.enabled, evidence.rtc);
    PRINT("AUDIO_NMI_PROGRESS version=1 idle_count=%u idle_rtc=%u host_enter=%u enter_rtc=%u host_exit=%u exit_rtc=%u\r\n",
        evidence.idle_count, evidence.idle_rtc, evidence.enter_count, evidence.enter_rtc,
        evidence.exit_count, evidence.exit_rtc);
}
