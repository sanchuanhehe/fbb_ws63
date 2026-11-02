/* Actual public core/platform/coordinator; service and native period activation
 * are controlled model boundaries. No RF or PCM delivery acceptance claim. */
#define main retained_fixed_period_models
#include "test_session_backend.c"
#undef main
#ifndef TEST_SWITCH_ROLE
#define TEST_SWITCH_ROLE 0
#endif
#ifndef TEST_SWITCH_PASSIVE
#define TEST_SWITCH_PASSIVE 0
#endif
static audio_result align_result=AUDIO_E_BUSY;
static unsigned align_calls;static uint32_t align_token;
audio_result audio_service_session_parent_align(uint32_t gen,uint32_t epoch,const audio_pcm_format *f)
{
    assert(!irq && !depth && gen==observation.generation && epoch==context->token);
    assert(observation.configured==3 && !observation.associated && !observation.ready && !observation.streaming);
    assert(f->interval_us==observation.format[0].interval_us);
    if(align_token)assert(epoch==align_token);
    align_token=epoch;++align_calls;return align_result;
}
static void configure_wait(uint32_t period,int replacement)
{
    audio_pcm_format fmt=audio_pcm_16k(period);unsigned before=align_calls;
    assert(audio_request(context,AUDIO_CONFIGURE,&fmt)==AUDIO_OK);
    uint64_t deadline=context->operation_deadline;
    assert(deadline-now==(replacement?5000000u:3000000u));
    poll();
    if(replacement) {
        poll();assert(remote_op==AUDIO_AS_RELEASE);respond();
        observation.associated=0;observation.ready=0;observation.retired=1;
        poll();poll();
    }
    if(TEST_SWITCH_PASSIVE) {
        observation.configured=3;observation.format[0]=observation.format[1]=fmt;poll();
    } else {
        poll();assert(remote_op==AUDIO_AS_CONFIGURE);respond();
    }
    assert(align_calls>before && context->pending && context->format.interval_us!=period);
    unsigned configs=configuration_requests;uint32_t token=context->token;
    for(unsigned i=0;i<3;i++) { now+=500000;poll(); }
    assert(context->pending && context->operation_deadline==deadline && context->token==token);
    assert(configuration_requests==configs && !observation.associated && !native_submitted);
}
int main(void)
{
    audio_callbacks cb={.event=event,.receive=rx,.sent=tx,.consume=sink};
    assert(audio_ws63_init_policy(&cb,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context)==AUDIO_OK);
    observation.role=TEST_SWITCH_ROLE;
    assert(context->backend.capabilities&AUDIO_BACKEND_PERIOD_SWITCH_EXPERIMENT);
    assert(audio_ws63_host_attach(TEST_SWITCH_ROLE,!TEST_SWITCH_PASSIVE)==AUDIO_OK);
    request(AUDIO_DISCOVER);poll();assert(context->state==AUDIO_DISCOVERED);
    configure_wait(20000,0);
    align_result=AUDIO_OK;poll();assert(context->state==AUDIO_CONFIGURED && context->format.interval_us==20000);
    assert(context->stats.credits==2 && !context->stats.tx_used && !context->stats.rx_used);
    if(TEST_SWITCH_PASSIVE) {
        /* New CONFIGURE from DISCOVERED after actual RELEASE/DISCOVER is
         * covered by follow models. Exercise a native rejection here. */
        assert(audio_request(context,AUDIO_RELEASE,NULL)==AUDIO_OK);poll();poll();
        assert(context->state==AUDIO_DISCONNECTED);
        request(AUDIO_DISCOVER);poll();align_token=0;align_result=AUDIO_E_BUSY;
        configure_wait(10000,0);
    } else {
        request(AUDIO_ENABLE);poll();assert(remote_op==AUDIO_AS_OPEN);respond();
        observation.ready=1;observation.associated=3;poll();assert(context->state==AUDIO_READY);
        /* No live stream is needed to replace READY; real release still gates
         * CONFIGURE. A request never clears the old native references. */
        align_token=0;align_result=AUDIO_E_BUSY;configure_wait(10000,1);
    }
    /* Exhaust the fixed native alignment phase, not the larger outer deadline.
     * No resubmission or successful new public format is permitted. */
    unsigned calls=align_calls;now+=500000;
    audio_result r=audio_ws63_host_poll();assert(r==AUDIO_E_TIMEOUT);
    assert(align_calls==calls && aborts && context->state==AUDIO_FAULTED);
    assert(context->format.interval_us==20000 && !native_submitted);
    puts("CONFIGURE waits real parent alignment, unchanged deadlines and timeout cleanup: HOST MODEL ONLY");return 0;
}
