#include "ws63_native_clock.h"
#ifdef WS63_AUDIO_NATIVE_TEST
extern uint32_t ws63_test_radio_clock_read(void);
extern void ws63_test_radio_clock_write(uint32_t);
#define CLOCK_READ() ws63_test_radio_clock_read()
#define CLOCK_WRITE(v) ws63_test_radio_clock_write(v)
#else
#define CLOCK_READ() (*(volatile uint32_t *)(uintptr_t)0x49001500u)
#define CLOCK_WRITE(v) (*(volatile uint32_t *)(uintptr_t)0x49001500u=(v))
#endif
audio_result ws63_native_clock_latch(uint32_t *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    uint32_t v=CLOCK_READ();if(v&0x80000000u)return AUDIO_E_BUSY;
    CLOCK_WRITE((v&0x7fffffffu)|0x80000000u);
    for(unsigned n=0;n<256;n++) {
        v=CLOCK_READ();
        if(!(v&0x80000000u)) {*out=v&AUDIO_RADIO_MASK;return AUDIO_OK;}
    }
    return AUDIO_E_TIMEOUT;
}
