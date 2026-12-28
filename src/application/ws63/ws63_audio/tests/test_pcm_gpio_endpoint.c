/* Execute the existing real endpoint/core fixture with measurement hooks.
 * Pin ownership is tested separately against the real platform implementation. */
#define WS63_AUDIO_PCM_GPIO_TRACE 1
#define main endpoint_contracts
#include "test_pcm_endpoint.c"
#undef main
static unsigned gpio_generated,gpio_submitted,gpio_rx,gpio_consume,gpio_end;
static uint32_t last_generated_frame,last_generated_stream;
static uint64_t last_generate_done;
void ws63_pcm_gpio_bind(uint32_t p,uint32_t e,uint32_t id,uint32_t instant)
{ (void)p;(void)e;(void)id;(void)instant; }
audio_result ws63_pcm_gpio_start(unsigned node,uint32_t session,uint32_t parent,uint32_t stream)
{ assert(!irq && node && session && parent && stream);return AUDIO_OK; }
void ws63_pcm_gpio_generated(uint32_t stream,uint32_t frame,uint64_t enter,uint64_t done)
{
    assert(!irq && stream && enter<=done && done<=clock_us);++gpio_generated;
    last_generated_frame=frame;last_generated_stream=stream;last_generate_done=done;
}
void ws63_pcm_gpio_submitted(uint32_t stream,uint32_t frame,uint32_t ticket,audio_result result,uint64_t before,uint64_t after)
{
    assert(!irq && stream==last_generated_stream && frame==last_generated_frame);
    assert(last_generate_done<=before && before<=after && after<=clock_us);
    if(result==AUDIO_OK)assert(ticket);
    ++gpio_submitted;
}
void ws63_pcm_gpio_native(uint32_t stream,const ws63_native_tx_result *r) { (void)stream;(void)r; }
void ws63_pcm_gpio_received(uint32_t stream,uint32_t frame,uint16_t seq,uint64_t at)
{ (void)frame;(void)seq;assert(!irq && stream && at<=clock_us);++gpio_rx; }
void ws63_pcm_gpio_consumed(uint32_t stream,uint32_t frame,uint16_t seq,uint64_t enter,uint64_t done)
{ (void)frame;(void)seq;assert(!irq && stream && enter<=done && done<=clock_us);++gpio_consume; }
void ws63_pcm_gpio_end(audio_result fault) { (void)fault;assert(!irq);++gpio_end; }
int main(void)
{
    int r=endpoint_contracts();assert(!r && gpio_generated && gpio_generated==gpio_submitted);
    assert(gpio_rx && gpio_consume && gpio_end);
    unsigned before=gpio_consume;uint8_t zero[320]={0};
    consumed_inner(NULL,zero,320,999,clock_us,1);assert(gpio_consume==before);
    uint8_t bad[320]={0xff};consumed_inner(NULL,bad,320,999,clock_us,0);assert(gpio_consume==before);
    puts("real endpoint GPIO hooks exercised; zero/bad PCM have no consume marker");
    return 0;
}
