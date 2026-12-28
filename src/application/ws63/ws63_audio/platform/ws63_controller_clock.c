#include "ws63_controller_clock.h"
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) || defined(WS63_AUDIO_VENDOR_TX_RETIRE)
#include "soc_osal.h"
#include "tcxo.h"
extern uint32_t __real_dts_gle_read_cur_clock(void);
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
#if defined(WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE) || !defined(WS63_AUDIO_VENDOR_TX_PD)
#error The vendor retirement observer must be the only clock observer
#endif
#include "ws63_native_tx.h"
#include "ws63_vendor_turn.h"
#ifndef WS63_AUDIO_VENDOR_TURN
extern void evt_task_gle_iob_flush_and_free_txnode(void);
#endif
#else
extern void gle_isr(void);
#endif
#ifdef WS63_AUDIO_NATIVE_TEST
extern uintptr_t ws63_test_clock_caller(void);
#define CLOCK_CALLER ws63_test_clock_caller()
#else
#define CLOCK_CALLER ((uintptr_t)__builtin_extract_return_addr(__builtin_return_address(0)))
#endif
#if defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline,noclone))
#else
__attribute__((noinline))
#endif
uint32_t __wrap_dts_gle_read_cur_clock(void)
{
#ifdef WS63_AUDIO_VENDOR_TX_RETIRE
    /* Same single ROM transaction even outside IOB. Pin the actual caller
     * and return offset with a final ELF check before allowing a trial. */
    uintptr_t caller=CLOCK_CALLER;
    uint32_t result=__real_dts_gle_read_cur_clock();
#ifdef WS63_AUDIO_VENDOR_TURN
    if(caller==(uintptr_t)evt_task_gle_iob_statistics+WS63_TURN_STAT_RETURN)
        ws63_turn_stats_clock(result);
    if(caller==(uintptr_t)native_evt_task_gle_iob_flush_and_free_txnode+WS63_TX_FLUSH_CLOCK_RETURN)
#else
    if(caller==(uintptr_t)evt_task_gle_iob_flush_and_free_txnode+WS63_TX_FLUSH_CLOCK_RETURN)
#endif
        ws63_native_tx_flush_clock(result);
    return result;
#else
    int capture=CLOCK_CALLER==(uintptr_t)gle_isr+WS63_CONTROLLER_CLOCK_RETURN_OFFSET && osal_in_interrupt();
    uint64_t before=capture?uapi_tcxo_get_us():0;
    /* Exactly one original native transaction, including for all unclaimed
     * callers. Its original unbounded wait is NOT made bounded by this hook. */
    uint32_t result=__real_dts_gle_read_cur_clock();
    if(capture)ws63_native_llcp_clock_observed(result,before,uapi_tcxo_get_us());
    return result;
#endif
}
#endif
