/* Actual channel fail setter; native lifetime/clock/parent details are fixtures. */
#include "service_channel_stubs.h"
int main(void)
{
    static ws63_service_channel s;audio_as_owner o;
    setup(&s,&o,0,77);
    parent_failure=(ws63_parent_live_failure){.generation=77,.acb=0,.seen=1,
        .reason=WS63_PARENT_LIVE_FAULT,.binding_fault=AUDIO_E_QUEUE_FULL,.observed=255};
    parent_failure_read=AUDIO_OK;s.backend_fault_site=1234;
    assert(ws63_service_channel_abort(&s,AUDIO_E_STATE)==AUDIO_E_STATE);
    ws63_channel_first_failure first=s.first_failure;
    assert(first.seen && first.site && first.generation==77 && first.result==AUDIO_E_STATE &&
        first.backend_site==1234 && first.parent_read==AUDIO_OK && first.parent_live.reason==WS63_PARENT_LIVE_FAULT &&
        first.parent_live.binding_fault==AUDIO_E_QUEUE_FULL && !first.closing && first.owner_active);
    assert(s.closing && s.needs_parent_close && s.fault==AUDIO_E_STATE);
    parent_failure.reason=WS63_PARENT_LIVE_CLOSING;
    assert(ws63_service_channel_abort(&s,AUDIO_E_SECURITY)==AUDIO_E_STATE &&
        !memcmp(&first,&s.first_failure,sizeof(first)));
    setup(&s,&o,0,78);assert(!s.first_failure.seen && !s.backend_fault_site);
    assert(ws63_service_channel_abort(&s,AUDIO_E_CANCELLED)==AUDIO_E_CANCELLED &&
        s.first_failure.parent_read==AUDIO_E_BUSY && !s.first_failure.parent_live.seen &&
        s.first_failure.result==AUDIO_E_CANCELLED && !s.first_failure.backend_site);
    setup(&s,&o,0,79);method(&o,AUDIO_AS_OPEN,0);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.working);
    parent_alive=0;parent_failure_read=AUDIO_OK;
    parent_failure=(ws63_parent_live_failure){.generation=79,.seen=1,.reason=WS63_PARENT_LIVE_EVENT,.observed=255};
    assert(ws63_service_channel_poll(&s)==AUDIO_E_STATE && s.first_failure.seen &&
        s.first_failure.site!=first.site && !s.first_failure.backend_site && s.first_failure.working &&
        s.first_failure.parent_read==AUDIO_OK && s.first_failure.parent_live.reason==WS63_PARENT_LIVE_EVENT);
    puts("Actual first channel failure/site preserved; native predicates/clock are fixtures, not hardware root proof");
    return 0;
}
