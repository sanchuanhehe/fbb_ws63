#include "ws63_native_event_fence.h"
#include <assert.h>
#include <string.h>

int main(void)
{
    ws63_native_event_fence f={0};
    assert(ws63_native_event_check(&f,0,0)==AUDIO_E_BUSY);
    ws63_native_event_program(&f,0,0,1);
    ws63_native_event_program(&f,1,1,1); /* CANCEL does not end event0. */
    ws63_native_event_program(&f,2,0,2);
    ws63_native_event_complete(&f,2,WS63_EVENT_LATE,1);
    assert(!f.fault && !f.settled_before && f.next_group==3);
    assert(ws63_native_event_check(&f,1,1)==AUDIO_E_BUSY);
    ws63_native_event_complete(&f,0,WS63_EVENT_NORMAL,0);
    assert(f.settled_before==3 && !f.pending && !f.completed && f.cancelled==1 && f.late==1);
    assert(ws63_native_event_check(&f,2,0)==AUDIO_OK);
    ws63_native_event_program(&f,3,0,1);
    assert(ws63_native_event_check(&f,2,1)==AUDIO_OK); /* New refs allowed. */
    assert(ws63_native_event_check(&f,3,1)==AUDIO_E_BUSY);
    ws63_native_event_complete(&f,3,WS63_EVENT_SKIPPED,0);
    assert(f.skipped==1 && ws63_native_event_check(&f,3,0)==AUDIO_OK);
    ws63_native_event_complete(&f,3,WS63_EVENT_NORMAL,0);assert(f.fault==AUDIO_E_STALE);
    ws63_native_event_fence frozen=f;ws63_native_event_program(&f,4,1,0);assert(!memcmp(&f,&frozen,sizeof(f)));

    f=(ws63_native_event_fence){0};
    for(unsigned i=0;i<32;i++)ws63_native_event_program(&f,i,0,(uint8_t)(i+1));
    assert(!f.fault && f.pending==UINT32_MAX);
    for(unsigned i=32;i>0;i--)ws63_native_event_complete(&f,(uint16_t)(i-1),WS63_EVENT_NORMAL,(uint8_t)(i-1));
    assert(!f.fault && f.settled_before==32 && !f.pending && !f.completed);
    f=(ws63_native_event_fence){0};
    for(unsigned i=0;i<33;i++)ws63_native_event_program(&f,i,0,(uint8_t)(i+1));
    assert(f.fault && ws63_native_event_check(&f,0,0)!=AUDIO_OK);

    /* Actual expanded ordinals supplied by the production group owner; this
     * test does not derive them by dividing a clock or guessing wrapped time. */
    f=(ws63_native_event_fence){0};
    for(uint64_t i=0;i<140000;i++) {
        ws63_native_event_program(&f,i,0,1);
        ws63_native_event_complete(&f,(uint16_t)i,WS63_EVENT_NORMAL,0);
        assert(ws63_native_event_check(&f,i,0)==AUDIO_OK);
    }
    assert(f.settled_before==140000 && f.normal==140000);
    f=(ws63_native_event_fence){.next_group=UINT64_MAX-1,.settled_before=UINT64_MAX-1};
    ws63_native_event_program(&f,UINT64_MAX-1,1,0);
    assert(f.settled_before==UINT64_MAX && ws63_native_event_check(&f,UINT64_MAX-1,0)==AUDIO_OK);
    ws63_native_event_program(&f,UINT64_MAX,1,0);assert(f.fault);

    f=(ws63_native_event_fence){0};ws63_native_event_program(&f,0,0,0);assert(f.fault==AUDIO_E_DATA);
    f=(ws63_native_event_fence){0};ws63_native_event_program(&f,0,0,1);
    ws63_native_event_complete(&f,1,WS63_EVENT_NORMAL,0);assert(f.fault==AUDIO_E_STALE);
    f=(ws63_native_event_fence){0};ws63_native_event_program(&f,0,0,1);
    assert(ws63_native_event_check(&f,0,0)==AUDIO_E_DATA);
    ws63_native_event_complete(&f,0,WS63_EVENT_NORMAL,1);assert(f.fault==AUDIO_E_DATA);
    f=(ws63_native_event_fence){.normal=UINT32_MAX};ws63_native_event_program(&f,0,0,1);
    ws63_native_event_complete(&f,0,WS63_EVENT_NORMAL,0);assert(f.fault==AUDIO_E_RESOURCE);
    return 0;
}
