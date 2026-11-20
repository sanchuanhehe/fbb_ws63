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
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
#define RECORD_CLOCK(n,request) do { if(capture)*capture=(ws63_clock_latch_capture){initial,v,(uint16_t)(n),(request),1}; } while(0)
WS63_CLOCK_CAPTURE_ENTRY audio_result ws63_native_clock_latch_observed(uint32_t *out,ws63_clock_latch_capture *capture)
#else
#define RECORD_CLOCK(n,request) do {} while(0)
audio_result ws63_native_clock_latch(uint32_t *out)
#endif
{
    if(!out)return AUDIO_E_ARGUMENT;
    uint32_t v=CLOCK_READ();
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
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
#if defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)
audio_result ws63_native_clock_latch(uint32_t *out)
{ return ws63_native_clock_latch_observed(out,NULL); }
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
#include "tcxo.h"
audio_result ws63_native_clock_continue(uint32_t *out,ws63_clock_latch_capture *capture,
    uint64_t before_us,ws63_clock_continuation *continuation)
{
    if(!out || !capture || !continuation || !capture->valid || !capture->requested ||
       capture->polls!=256 || capture->initial&0x80000000u || !(capture->last&0x80000000u))
        return AUDIO_E_ARGUMENT;
    ws63_clock_continuation c={.busy_at_256=capture->last,.valid=1};
    uint32_t v=capture->last;unsigned polls=256;
    uint64_t previous=before_us;
    audio_result result=AUDIO_E_TIMEOUT;
    if(!before_us || before_us>UINT64_MAX-WS63_CLOCK_ACQUISITION_US) {
        c.stop=WS63_CLOCK_CONTINUE_INVALID;result=AUDIO_E_STALE;
    } else for(;polls<WS63_CLOCK_HARD_POLLS;) {
        c.checked_us=uapi_tcxo_get_us();++c.checks;
        if(!c.checked_us || c.checked_us<previous) {
            c.stop=WS63_CLOCK_CONTINUE_INVALID;result=AUDIO_E_STALE;break;
        }
        if(c.checked_us-before_us>=WS63_CLOCK_ACQUISITION_US) {
            c.stop=WS63_CLOCK_CONTINUE_TIME;break;
        }
        previous=c.checked_us;
        v=CLOCK_READ();++polls;
        if(!(v&0x80000000u)) {
            /* Pinned ROM136596..1365a2 polls the ready bit, THEN reads data.
             * Do not assume the first ready word is the final readout. Only
             * this isolated continuation changes; ordinary callers retain
             * their previous path for a controlled hardware comparison. */
            c.ready_word=v;c.final_reads=1;v=CLOCK_READ();
            if(v&0x80000000u) {c.stop=WS63_CLOCK_CONTINUE_READOUT_BUSY;result=AUDIO_E_BUSY;}
            else {c.stop=WS63_CLOCK_CONTINUE_COMPLETE;result=AUDIO_OK;}
            break;
        }
    }
    if(!c.stop)c.stop=WS63_CLOCK_CONTINUE_LIMIT;
    capture->last=v;capture->polls=(uint16_t)polls;*continuation=c;
    if(result==AUDIO_OK)*out=v&AUDIO_RADIO_MASK;
    return result;
}
#endif
#endif
