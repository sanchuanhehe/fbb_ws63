/* Actual producer/public core/Host endpoint/rearm/work. The service eligibility
 * predicate and native timer are fixtures here; real timer tested separately. */
#define TEST_RELAY_PCM_ENTRY unused_relay_endpoint_models
#include "test_relay_pcm_endpoint.c"
int main(void)
{
    relay_setup(1);
    assert(ws63_native_work_kick()==AUDIO_OK && endpoint.relay_pending);relay_run(0);
    assert(endpoint.submitted==1 && transmissions==1 && !endpoint.relay_pending);
    task_id=15;ws63_work_idle_stats before,after;
    assert(ws63_native_work_idle_read(&before)==AUDIO_OK && before.hint && before.offers);
    task_id=11;unsigned callbacks=relay_callbacks,produced=endpoint.relay_produced,arms=deadline_at_calls;
    uint64_t due=deadline_due;
    assert(clock_us<due && ws63_native_work_kick_timeout()==AUDIO_E_BUSY && !relay_queued);
    assert(relay_callbacks==callbacks && endpoint.relay_produced==produced && deadline_at_calls==arms && deadline_due==due);
    /* The normal notified path still produces exactly one frame at its due. */
    clock_us=endpoint.origin+endpoint.next*10000u;ws63_native_work_notify_deadline();
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);
    assert(endpoint.submitted==2 && transmissions==2);
    /* A pending control in the service fixture refuses renewal on the next
     * complete owner pass. No duplicate PCM or altered absolute source axis. */
    idle_control_ready=0;uint64_t origin=endpoint.origin;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);task_id=15;
    assert(ws63_native_work_idle_read(&after)==AUDIO_OK && !after.hint);
    task_id=11;assert(ws63_native_work_kick_timeout()==AUDIO_OK);relay_run(0);
    assert(endpoint.origin==origin && endpoint.submitted==2 && transmissions==2);
    idle_control_ready=1;
    /* Real asynchronous STOP closes public admission and prevents an offer. */
    task_id=15;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);task_id=11;
    assert(ws63_native_work_kick()==AUDIO_OK);relay_run(0);task_id=15;
    assert(ws63_native_work_idle_read(&after)==AUDIO_OK && !after.hint && after.skipped==before.skipped+1u);
    task_id=11;assert(!endpoint.relay_pending && endpoint.submitted==2);relay_finish();
    puts("actual PCM endpoint idle offer: same fixed copy and absolute axis; controls/STOP refuse hint; native/timer eligibility fixtures, no RF");
    return 0;
}
