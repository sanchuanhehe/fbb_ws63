#include "service_channel_stubs.h"
/* Actual consumer; native return records are a controlled device-boundary
 * fixture. Not a construction, RF, security or complete-lifecycle test. */
static unsigned notifications;
static void completed(void *user,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    ws63_service_channel *s=user;
    assert(!irq && tid==15 && s->busy && h.generation==9 && h.id==1 && ticket);
    assert(result==AUDIO_E_TX_UNCONFIRMED);++notifications;
    uint16_t count=99;
    assert(ws63_service_channel_collect_tx(s,9,&count)==AUDIO_E_CONTEXT && !count);
}
static void prepare(ws63_service_channel *s,audio_as_owner *o)
{
    setup(s,o,0,2);(void)method;
    s->stream_generation=s->tx_started_generation=9;s->media_enabled=s->tx_open=s->ready=1;
    s->native.handle=3;s->callbacks.sent=completed;s->callbacks.user=s;notifications=0;
    for(unsigned n=0;n<WS63_TX_CREDITS+1;n++)test_returns[n]=(ws63_native_tx_result){
        .generation=2,.source_generation=9,.generated_valid=1,.ticket=n+1,.length=320,.result=AUDIO_E_TX_UNCONFIRMED};
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        const ws63_service_tx_plan p={.parent=2,.generation=9,.ticket=n+1,.part={{n+1,320}},.count=1};
        ws63_service_tx_lease lease;
        assert(ws63_service_tx_prepare(&s->tx_sdus,&p,&lease)==AUDIO_OK &&
            ws63_service_tx_publish(&s->tx_sdus,&lease)==AUDIO_OK);
    }
}
int main(void)
{
    static ws63_service_channel s;audio_as_owner o;prepare(&s,&o);uint16_t count=99;
    assert(ws63_service_channel_collect_tx(&s,9,NULL)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_E_CONTEXT && !count);irq=0;
    tid=99;assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_service_channel_collect_tx(&s,8,&count)==AUDIO_E_STALE);
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_OK && !count && !notifications);
    /* Synthetic extra result tests the traversal bound, never a declaration
     * of three native credits. Exactly two takes/bridge notices in one call. */
    test_return_count=WS63_TX_CREDITS+1;
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_OK && count==2 && notifications==2);
    assert(test_return_count==1 && s.tx_startup_count==2 && !s.busy);
    assert(ws63_service_channel_unbind(&s)==AUDIO_E_BUSY); /* fixed pool still owned */
    /* Same actual consumer, one accepted SDU/two native identities. Native
     * takes are fixtures; the production map must delay only the SDU notice,
     * never the first native take/credit. No board framing-mode assertion. */
    test_return_count=test_return_cursor=0;notifications=0;
    const ws63_service_tx_plan pair={.parent=2,.generation=9,.ticket=99,.part={{11,163},{12,163}},.count=2};
    ws63_service_tx_lease lease;
    assert(ws63_service_tx_prepare(&s.tx_sdus,&pair,&lease)==AUDIO_OK &&
        ws63_service_tx_publish(&s.tx_sdus,&lease)==AUDIO_OK);
    test_returns[0]=(ws63_native_tx_result){.generation=2,.source_generation=9,.generated_valid=1,
        .ticket=12,.length=163,.result=AUDIO_E_TX_UNCONFIRMED};test_return_count=1;
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_OK && count==1 && !notifications &&
        ws63_service_tx_quiet(&s.tx_sdus)==AUDIO_E_BUSY);
    test_returns[1]=(ws63_native_tx_result){.generation=2,.source_generation=9,.generated_valid=1,
        .ticket=11,.length=163,.result=AUDIO_E_TX_UNCONFIRMED};test_return_count=1;
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_OK && count==1 && notifications==1 &&
        ws63_service_tx_quiet(&s.tx_sdus)==AUDIO_OK);
    prepare(&s,&o);test_returns[0].source_generation=8;test_return_count=1;
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_E_STALE && count==1 && !notifications &&
        s.fault==AUDIO_E_STALE && s.closing && !s.busy);
    prepare(&s,&o);test_returns[0].generation=1;test_return_count=1;
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_E_STALE && count==1 && !notifications);
    prepare(&s,&o);test_returns[0].generated_valid=2;test_return_count=1;
    assert(ws63_service_channel_collect_tx(&s,9,&count)==AUDIO_E_DATA && count==1 && !notifications);
    puts("Bounded channel completion bridge PASS; only actual modeled takes, generation/reentry guards, no RF claim");return 0;
}
