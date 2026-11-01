#include <assert.h>
#include "audio_reconnect.h"
int main(void)
{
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
