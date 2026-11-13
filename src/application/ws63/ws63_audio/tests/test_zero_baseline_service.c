/* Real default channel/assembler, separate core zero model. Native calls and
 * this metadata sink are stubs, not hardware or formal-application evidence. */
#include "audio_zero_trace.h"
#define main service_without_zero_main
#include "test_service_channel.c"
#undef main
static unsigned zero_calls,zero_valid;
void audio_zero_native(audio_context *core,const audio_zero_evidence *e)
{
    /* Existing service fixture deliberately uses no public core. Verify the
     * channel does not invent one or execute application logic in this hook. */
    assert(!core && !irq && tid==15 && e->generation && e->push_seen);
    assert(e->target_us==0 && e->sequence==(uint16_t)e->counter);
    if(e->native_valid) {
        assert(e->native_epoch && e->rx_epoch && e->enqueue_before_us<=e->enqueue_after_us &&
            e->enqueue_after_us<=e->dequeued_us && e->dequeued_us<=e->host_us);
        ++zero_valid;
    }
    ++zero_calls;
}
int main(void)
{
    int r=service_without_zero_main();assert(r==0 && zero_calls && zero_valid);
    puts("Default zero-chain metadata keeps original delivery/stop guards: MODEL ONLY");return r;
}
