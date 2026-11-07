#include "service_channel_stubs.h"

/* Service boundary is real; native token/ACK/device callbacks here are models.
 * The actual LLCP producer/queue lifetime is tested separately in test_native_llcp. */
static void mismatch(void)
{
    static ws63_service_channel s;audio_as_owner o;
    setup(&s,&o,0,31);method(&o,AUDIO_AS_OPEN,0);unsigned before=opens;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.sent && s.open_control_held);
    assert(s.open_control.generation==31 && s.open_control.scope==s.work.epoch && s.open_control.procedure==1);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY);
    model_delivery_mismatch=1;
    assert(ws63_service_channel_event(&s,31,WS63_LLCP_TX_ACK,0x22,NULL,AUDIO_OK)==AUDIO_E_STALE);
    assert(!s.acked && s.open_control_held && s.needs_parent_close && opens==before);
    model_release_result=AUDIO_E_BUSY;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.open_control_held);
    parent_alive=0;model_release_result=AUDIO_E_STATE; /* closed binding, actual full absence required */
    assert(ws63_service_channel_poll(&s)==AUDIO_E_STALE && !s.open_control_held && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void release_before_construct(void)
{
    static ws63_service_channel s;audio_as_owner o;setup(&s,&o,0,32);method(&o,AUDIO_AS_OPEN,0);
    unsigned before=opens;assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    assert(ws63_service_channel_event(&s,32,WS63_LLCP_TX_ACK,0x22,NULL,AUDIO_OK)==AUDIO_OK);
    model_release_result=AUDIO_E_BUSY;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==before && s.open_control_held);
    model_release_result=AUDIO_OK;
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && opens==before+1 && !s.open_control_held);
    observed=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK && s.ready);
    method(&o,AUDIO_AS_RELEASE,0);assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY);
    retired=1;assert(ws63_service_channel_poll(&s)==AUDIO_OK);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
static void cancelled_before_ack(void)
{
    static ws63_service_channel s;audio_as_owner o;setup(&s,&o,0,33);method(&o,AUDIO_AS_OPEN,0);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.open_control_held);
    assert(ws63_service_channel_abort(&s,AUDIO_E_CANCELLED)==AUDIO_E_CANCELLED);
    assert(ws63_service_channel_poll(&s)==AUDIO_E_BUSY && s.open_control_held && o.inflight);
    parent_alive=0;assert(ws63_service_channel_poll(&s)==AUDIO_E_CANCELLED && !s.open_control_held && !o.inflight);
    assert(ws63_service_channel_unbind(&s)==AUDIO_OK);
}
int main(void)
{
    mismatch();release_before_construct();cancelled_before_ack();
    puts("OPEN control token, ACK identity and retirement: PASS (modeled native boundary)");return 0;
}
