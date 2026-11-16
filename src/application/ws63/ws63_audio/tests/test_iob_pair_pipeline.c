/* One composed actual-C chain, not board/RF validation. Native alloc/producer
 * constructor/return and control completion are fixtures. No second sender. */
#define WS63_PAIR_TEST_MAIN pair_unit_models
#define WS63_PAIR_DYNAMIC_PAYLOAD 1
#include "test_native_tx_pair.c"
#include "audio_internal.h"
#include "audio_iob_frame.h"
#include "ws63_audio_periodic.h"
static audio_context core;
static audio_periodic_rx rx;
static uint8_t pcm[320],bodies[2][163];
static uint32_t public_ticket,public_generation;
static unsigned app_received,app_consumed,app_sent,retirements;
static uintptr_t core_lock(void *u) { (void)u;return osal_irq_lock(); }
static void core_unlock(void *u,uintptr_t key) { (void)u;osal_irq_restore((unsigned)key); }
static int core_isr(void *u) { (void)u;return (int)irq; }
static uint64_t core_clock(void *u) { (void)u;return clock_us; }
static audio_result rx_clock(void *u,uint64_t *out) { (void)u;*out=clock_us;return AUDIO_OK; }
static audio_result control(void *u,audio_operation op,uint32_t g,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)op;(void)f;assert(!irq && !depth);
    assert(audio_backend_complete(&core,g,token,AUDIO_OK)==AUDIO_OK);return AUDIO_OK;
}
static audio_result transmit_sdu(void *u,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t due)
{
    (void)u;assert(!depth && !irq && n==320 && !memcmp(p,pcm,320));
    const audio_iob_periodic_geometry geometry={320,160};
    ws63_native_tx_input pair_input[2];
    for(unsigned fragment=0;fragment<2;fragment++) {
        size_t written=0;
        assert(audio_iob_periodic_sdu_encode(&geometry,0,fragment,p,n,
            bodies[fragment],sizeof(bodies[fragment]),&written)==AUDIO_OK && written==163);
        assert(bodies[fragment][0]==(fragment?6:2) && bodies[fragment][1]==5 && !bodies[fragment][2]);
        pair_input[fragment]=(ws63_native_tx_input){bodies[fragment],101u+fragment,(uint16_t)written};
    }
    audio_result result=ws63_native_tx_submit_pair(1,11,pair_input,g,clock_us,due);
    if(result==AUDIO_OK){public_ticket=ticket;public_generation=g;}
    return result;
}
static void receive_sdu(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!depth && !irq && rx.busy && info->length==320 && info->status==AUDIO_RX_VALID);
    assert(!memcmp(p,pcm,320));assert(audio_backend_receive(&core,h,p,info)==AUDIO_OK);
}
static void app_rx(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)u;assert(!depth && !irq && h.id==2 && info->length==320 && info->sequence==49 &&
        info->status==AUDIO_RX_VALID && !memcmp(p,pcm,320));++app_received;
}
static void app_sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;assert(!depth && !irq && !missing && n==320 && seq==49 && due<=clock_us &&
        !memcmp(p,pcm,320));++app_consumed;
}
static void app_tx(void *u,audio_stream_handle h,uint32_t ticket,audio_result result)
{
    (void)u;assert(!depth && !irq && retirements==2 && h.id==1 && ticket==public_ticket &&
        result==AUDIO_E_TX_UNCONFIRMED);++app_sent;
}
static void operation(audio_operation op)
{
    audio_pcm_format format=audio_pcm_default_format();
    assert(audio_request(&core,op,op==AUDIO_CONFIGURE?&format:NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned role=(unsigned)strtoul(argv[1],NULL,10);assert(role<2);
    setup();
    for(unsigned i=0;i<320;i++)pcm[i]=(uint8_t)(i*37u+role*91u+11u);
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=core_lock,
        .unlock=core_unlock,.in_isr=core_isr,.now_us=core_clock,.request=control,.transmit=transmit_sdu};
    const audio_callbacks callbacks={.receive=app_rx,.consume=app_sink,.sent=app_tx};
    assert(audio_core_init(&core,&backend,&callbacks)==AUDIO_OK);
    operation(AUDIO_DISCOVER);operation(AUDIO_CONFIGURE);operation(AUDIO_ENABLE);operation(AUDIO_START);
    audio_stream_handle tx,receive;assert(audio_get_streams(&core,&tx,&receive)==AUDIO_OK);
    uint32_t ticket=0;assert(audio_submit(&core,tx,pcm,320,clock_us,&ticket)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK && ticket==public_ticket && core.stats.tx_used==1 && core.stats.credits==1);
    memset(bodies,0xa5,sizeof(bodies)); /* native owns both copies */
    produce_current_group();assert(stats().programmed==2 && stats().inflight==2);
    const audio_callbacks assembly_cb={.receive=receive_sdu};
    assert(audio_periodic_init_timed(&rx,receive,320,160,&assembly_cb,rx_clock,NULL)==AUDIO_OK);
    for(unsigned reversed=0;reversed<2;reversed++) {
        unsigned fragment=1u-reversed;uint16_t offset=u16(buffers[fragment]+4);
        /* Fixture transport hands over the still-owned constructed bytes.
         * Expected identity is one SDU/group, BN2, actual native base98. */
        assert(audio_periodic_push_framed(&rx,receive.generation,98u+fragment,0,
            ws63_test_em+offset,163,11000,13000,NULL)==AUDIO_OK);
    }
    finish(1);ws63_native_tx_result b=take(102,AUDIO_E_TX_UNCONFIRMED);++retirements;
    assert(core.stats.tx_used==1 && core.stats.credits==1 && !app_sent);
    finish(0);ws63_native_tx_result a=take(101,AUDIO_E_TX_UNCONFIRMED);++retirements;
    assert(a.source_generation==public_generation && b.source_generation==public_generation &&
        a.wire_counter==98 && b.wire_counter==99 && stats().free==2);
    /* Explicit test adapter joins both real take results; no false first-PDU
     * public completion. Production multi-fragment routing is not enabled. */
    assert(audio_backend_tx_done(&core,public_generation,public_ticket,AUDIO_E_TX_UNCONFIRMED)==AUDIO_OK);
    for(unsigned i=0;i<2;i++)memset(ws63_test_em+u16(buffers[i]+4),0xa5,163);
    clock_us=11000;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && rx.stats.delivered==1);
    assert(audio_poll(&core)==AUDIO_OK && app_received==1 && app_sent==1 && !app_consumed &&
        !core.stats.tx_used && core.stats.credits==2);
    clock_us=71000;assert(audio_poll(&core)==AUDIO_OK && app_consumed==1 && !core.stats.rx_used);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);operation(AUDIO_STOP);operation(AUDIO_RELEASE);
    retired_close();assert(!depth && !irq);return 0;
}
