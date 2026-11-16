#include "ws63_pcm_layout.h"
#define main native_fixture_main
#ifdef WS63_LAYOUT_TX_TEST
#include "test_native_tx.c"
#else
#include "test_native.c"
#endif
#undef main
#include <stdarg.h>
#ifdef WS63_AUDIO_PCM_RX_ENVELOPE
uint64_t uapi_tcxo_get_us(void){static uint64_t clock=100;return clock++;}
#endif
static char layout_log[4096];
static size_t layout_used;
int osal_printk(const char *fmt,...)
{
    assert(!osal_in_interrupt());
    va_list ap;va_start(ap,fmt);
    int n=vsnprintf(layout_log+layout_used,sizeof(layout_log)-layout_used,fmt,ap);va_end(ap);
    assert(n>=0 && (size_t)n<sizeof(layout_log)-layout_used);layout_used+=(size_t)n;return n;
}
int main(void)
{
    assert(!native_fixture_main());assert(!layout_used);
    ws63_pcm_layout_report();
#ifdef WS63_LAYOUT_TX_TEST
    assert(strstr(layout_log,"tx=1 rx=0") && strstr(layout_log,"PCM_LAYOUT kind=0"));
#else
    assert(strstr(layout_log,"tx=0 rx=1") && strstr(layout_log,"PCM_LAYOUT kind=1"));
#ifdef WS63_AUDIO_PCM_RX_ENVELOPE
    assert(strstr(layout_log,"RX_ENVELOPE_SCOPE version=1 capacity=1 first_rx=1 used=1 valid=1 reason=0"));
    assert(strstr(layout_log,"RX_ENVELOPE_DATA kind=0 offset=0") && strstr(layout_log,"RX_ENVELOPE_DATA kind=1 offset=192"));
#endif
#endif
    assert(strstr(layout_log,"PCM_LAYOUT_DATA kind="));return 0;
}
