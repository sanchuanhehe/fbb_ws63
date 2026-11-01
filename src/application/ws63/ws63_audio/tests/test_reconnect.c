#include <assert.h>
#include "audio_reconnect.h"
static uint32_t close_calls,close_result;
static uint32_t native_close(void *u)
{ assert(u==&close_calls);++close_calls;return close_result; }
static void parent_close_models(void)
{
    audio_parent_close c={0};close_calls=0;close_result=0x8000600au;
    assert(audio_parent_close_poll(&c,0,0,native_close,&close_calls)==AUDIO_E_ARGUMENT);
    assert(!close_calls);
    /* First connected notification may arrive long after cancellation. Native
     * rejection retries are bounded and absolute, never a tight poll loop. */
    assert(audio_parent_close_poll(&c,1,10000,native_close,&close_calls)==AUDIO_E_BUSY);
    assert(close_calls==1 && !c.accepted && c.last_native==close_result);
    assert(audio_parent_close_poll(&c,1,10249,native_close,&close_calls)==AUDIO_E_BUSY && close_calls==1);
    assert(audio_parent_close_poll(&c,1,10250,native_close,&close_calls)==AUDIO_E_BUSY && close_calls==2);
    close_result=0;
    assert(audio_parent_close_poll(&c,1,10500,native_close,&close_calls)==AUDIO_E_BUSY);
    assert(c.accepted && close_calls==3);
    assert(audio_parent_close_poll(&c,1,11999,native_close,&close_calls)==AUDIO_E_BUSY && close_calls==3);
    assert(audio_parent_close_poll(&c,1,12000,native_close,&close_calls)==AUDIO_E_TIMEOUT && close_calls==3);
    /* Duplicate CONNECTED for this lifetime cannot resend. A new transition
     * (even with reused native handle) gets an independent close request. */
    assert(audio_parent_close_poll(&c,1,13000,native_close,&close_calls)==AUDIO_E_TIMEOUT);
    assert(audio_parent_close_poll(&c,2,13000,native_close,&close_calls)==AUDIO_E_BUSY);
    assert(c.accepted && c.attempts==1 && close_calls==4);
    assert(audio_parent_close_poll(&c,1,13001,native_close,&close_calls)==AUDIO_E_STALE && close_calls==4);
    assert(audio_parent_close_poll(&c,2,12999,native_close,&close_calls)==AUDIO_E_STALE);
    close_result=1;
    for(unsigned i=0;i<3;++i)
        assert(audio_parent_close_poll(&c,3,14000+i*250,native_close,&close_calls)==AUDIO_E_BUSY);
    assert(audio_parent_close_poll(&c,3,14750,native_close,&close_calls)==AUDIO_E_RESOURCE);
    assert(close_calls==7 && !c.accepted);
    assert(audio_parent_close_poll(&c,4,UINT64_MAX,native_close,&close_calls)==AUDIO_E_RESOURCE && close_calls==7);
}
int main(void)
{
    parent_close_models();
    audio_reconnect r={0};uint64_t t=100;
    audio_reconnect_failure(&r,t);assert(r.phase==AUDIO_RECONNECT_DRAIN);
    assert(audio_reconnect_begin(&r,UINT64_MAX,AUDIO_OK)==AUDIO_E_STATE);
    for(unsigned i=0;i<5;++i) {
        assert(audio_reconnect_retired(&r,t)==AUDIO_OK);
        uint64_t due=t+(i==0?250u:i==1?1000u:4000u);
        assert(r.deadline_ms==due);
        audio_reconnect_failure(&r,t+1);assert(r.deadline_ms==due);
        assert(audio_reconnect_begin(&r,due-1,AUDIO_OK)==AUDIO_E_BUSY);
        assert(audio_reconnect_begin(&r,due,AUDIO_E_BUSY)==AUDIO_E_BUSY);
        assert(audio_reconnect_begin(&r,due,AUDIO_E_CONTEXT)==AUDIO_E_CONTEXT);
        assert(r.phase==AUDIO_RECONNECT_WAIT);
        assert(audio_reconnect_begin(&r,due,AUDIO_OK)==AUDIO_OK);
        assert(r.attempts==i+1 && audio_reconnect_begin(&r,due,AUDIO_OK)==AUDIO_E_STATE);
        t=due+100;audio_reconnect_failure(&r,t);
    }
    assert(r.loss_ms==100);
    assert(audio_reconnect_retired(&r,t)==AUDIO_OK);
    assert(audio_reconnect_begin(&r,r.deadline_ms,AUDIO_OK)==AUDIO_OK);
    assert(audio_reconnect_received(&r)==AUDIO_OK && r.attempts==0);
    audio_reconnect_failure(&r,t+10000);assert(r.loss_ms==t+10000);
    assert(audio_reconnect_retired(&r,UINT64_MAX)==AUDIO_E_RESOURCE);
    audio_reconnect_cancel(&r);audio_reconnect_failure(&r,t);
    assert(audio_reconnect_retired(&r,t)==AUDIO_E_STATE);
    assert(audio_reconnect_begin(&r,UINT64_MAX,AUDIO_OK)==AUDIO_E_STATE);
    assert(audio_reconnect_received(&r)==AUDIO_E_STATE);
    return 0;
}
