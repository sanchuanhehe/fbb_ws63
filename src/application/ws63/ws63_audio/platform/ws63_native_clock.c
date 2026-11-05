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
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
#define RECORD_CLOCK(n,request) do { if(capture)*capture=(ws63_clock_latch_capture){initial,v,(uint16_t)(n),(request),1}; } while(0)
WS63_CLOCK_CAPTURE_ENTRY audio_result ws63_native_clock_latch_observed(uint32_t *out,ws63_clock_latch_capture *capture)
#else
#define RECORD_CLOCK(n,request) do {} while(0)
audio_result ws63_native_clock_latch(uint32_t *out)
#endif
{
    if(!out)return AUDIO_E_ARGUMENT;
    uint32_t v=CLOCK_READ();
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
    uint32_t initial=v;
#endif
    if(v&0x80000000u){RECORD_CLOCK(0,0);return AUDIO_E_BUSY;}
    CLOCK_WRITE((v&0x7fffffffu)|0x80000000u);
    for(unsigned n=0;n<256;n++) {
        v=CLOCK_READ();
        if(!(v&0x80000000u)) {*out=v&AUDIO_RADIO_MASK;RECORD_CLOCK(n+1,1);return AUDIO_OK;}
    }
    RECORD_CLOCK(256,1);
    return AUDIO_E_TIMEOUT;
}
#ifdef WS63_AUDIO_PCM_CLOCK_CAPTURE
audio_result ws63_native_clock_latch(uint32_t *out)
{ return ws63_native_clock_latch_observed(out,NULL); }
#endif
