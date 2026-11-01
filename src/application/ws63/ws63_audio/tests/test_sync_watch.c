#include "audio_sync_watch.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    audio_sync_watch s={0};
    assert(audio_sync_watch_event(NULL,0,1,0)==AUDIO_E_ARGUMENT);
    assert(audio_sync_watch_event(&s,0,0,0)==AUDIO_E_ARGUMENT);
    assert(audio_sync_watch_observe(&s,0,0)==AUDIO_E_STALE);
    assert(audio_sync_watch_event(&s,65520,1,0)==AUDIO_OK);
    for(unsigned i=1;i<=31;i++) {
        assert(audio_sync_watch_event(&s,(uint16_t)(65520+i),1,i*10000u)==AUDIO_OK);
        assert(s.missing==i && !s.lost);
    }
    assert(audio_sync_watch_event(&s,16,1,320000)==AUDIO_OK);
    assert(s.closed==32 && s.missing==32 && s.lost && s.losses==1);
    audio_sync_watch before=s;
    assert(audio_sync_watch_observe(&s,15,320001)==AUDIO_E_STALE);
    assert(!memcmp(&s,&before,sizeof(s)));
    assert(audio_sync_watch_event(&s,16,1,320001)==AUDIO_E_STALE);
    assert(audio_sync_watch_event(&s,17,2,320001)==AUDIO_E_STALE);
    assert(audio_sync_watch_event(&s,17,1,319999)==AUDIO_E_STALE);
    assert(audio_sync_watch_event(&s,(uint16_t)(16+32768),1,320001)==AUDIO_E_STALE);
    assert(!memcmp(&s,&before,sizeof(s)));
    assert(audio_sync_watch_observe(&s,16,1319999)==AUDIO_OK);
    assert(!s.lost && !s.missing && s.recovered==1);
    assert(audio_sync_watch_observe(&s,16,1319999)==AUDIO_OK && s.recovered==1);
    assert(audio_sync_watch_event(&s,17,1,1320000)==AUDIO_OK && !s.missing);
    /* Gap closes one observed group and three unseen groups, rather than
     * treating one new callback as one event or treating every gap as valid. */
    s=(audio_sync_watch){0};
    assert(audio_sync_watch_event(&s,65530,2,10)==AUDIO_OK);
    assert(audio_sync_watch_observe(&s,65530,11)==AUDIO_OK);
    assert(audio_sync_watch_event(&s,2,2,40010)==AUDIO_OK && s.closed==4 && s.missing==3);
    assert(audio_sync_watch_event(&s,60,2,330010)==AUDIO_OK && s.missing==32 && s.lost);
    assert(audio_sync_watch_event(&s,62,2,1330009)==AUDIO_OK);
    assert(audio_sync_watch_observe(&s,62,1330010)==AUDIO_E_TIMEOUT && s.expired);
    assert(audio_sync_watch_observe(&s,62,1330011)==AUDIO_E_TIMEOUT && !s.recovered);
    assert(audio_sync_watch_event(&s,64,2,1330011)==AUDIO_E_TIMEOUT);
    s=(audio_sync_watch){0}; /* new owner/generation explicitly resets storage */
    assert(audio_sync_watch_event(&s,0,1,UINT64_MAX-2000000)==AUDIO_OK);
    assert(audio_sync_watch_event(&s,32,1,UINT64_MAX-1000000)==AUDIO_OK && s.lost);
    assert(audio_sync_watch_observe(&s,32,UINT64_MAX-1)==AUDIO_OK);
    assert(audio_sync_watch_event(&s,33,1,UINT64_MAX)==AUDIO_OK && !s.expired);
    s.closed=UINT32_MAX;before=s;
    assert(audio_sync_watch_event(&s,34,1,UINT64_MAX)==AUDIO_E_RESOURCE);
    assert(!memcmp(&s,&before,sizeof(s)));
    s=(audio_sync_watch){.active=1,.step=1,.losses=UINT32_MAX};before=s;
    assert(audio_sync_watch_event(&s,32,1,100)==AUDIO_E_RESOURCE);
    assert(!memcmp(&s,&before,sizeof(s)));
    s.losses=0;s.recovered=UINT32_MAX;s.lost=1;before=s;
    assert(audio_sync_watch_observe(&s,0,100)==AUDIO_E_RESOURCE);
    assert(!memcmp(&s,&before,sizeof(s)));
    puts("native-event sync supervision policy models PASS; no RF/reacquisition proof");
    return 0;
}
