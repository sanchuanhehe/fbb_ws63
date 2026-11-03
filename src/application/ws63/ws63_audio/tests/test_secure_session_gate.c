/* Compile the real service bridge with security; the unused legacy channel
 * fixture is retained only to supply its existing transport/task stubs. */
#define WS63_AUDIO_PCM_SECURE 1
#define main retained_session_channel_models
#include "test_session_channel.c"
#undef main
static unsigned ready_calls;
static audio_result ready_result=AUDIO_E_SECURITY;
audio_result ws63_parent_crypto_ready(uint16_t acb,uint32_t generation)
{ assert(acb==3 && generation==7 && !irq && tid==15);++ready_calls;return ready_result; }
int main(void)
{
    session_task=channel.task=15;owner.generation=channel.generation=7;
    channel.acb=3;
    assert(audio_service_session_security_ready(0)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_security_ready(6)==AUDIO_E_STALE);
    assert(audio_service_session_security_ready(7)==AUDIO_E_STATE);
    owner.active=channel.bound=1;
    irq=1;assert(audio_service_session_security_ready(7)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_security_ready(7)==AUDIO_E_CONTEXT);tid=15;
    channel.task=16;assert(audio_service_session_security_ready(7)==AUDIO_E_CONTEXT);channel.task=15;
    channel.fault=AUDIO_E_TIMEOUT;assert(audio_service_session_security_ready(7)==AUDIO_E_TIMEOUT);channel.fault=AUDIO_OK;
    assert(!ready_calls);
    assert(audio_service_session_security_ready(7)==AUDIO_E_SECURITY);
    ready_result=AUDIO_OK;assert(audio_service_session_security_ready(7)==AUDIO_OK && ready_calls==2);
    channel.bound=0;assert(audio_service_session_security_ready(7)==AUDIO_E_STATE && ready_calls==2);
    puts("Actual service security boundary; private native admission modeled");return 0;
}
