#include "ws63_controller_clock.h"
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
#include "soc_osal.h"
#include "tcxo.h"
extern uint32_t __real_dts_gle_read_cur_clock(void);
extern void gle_isr(void);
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
    int capture=CLOCK_CALLER==(uintptr_t)gle_isr+WS63_CONTROLLER_CLOCK_RETURN_OFFSET && osal_in_interrupt();
    uint64_t before=capture?uapi_tcxo_get_us():0;
    /* Exactly one original native transaction, including for all unclaimed
     * callers. Its original unbounded wait is NOT made bounded by this hook. */
    uint32_t result=__real_dts_gle_read_cur_clock();
    if(capture)ws63_native_llcp_clock_observed(result,before,uapi_tcxo_get_us());
    return result;
}
#endif
