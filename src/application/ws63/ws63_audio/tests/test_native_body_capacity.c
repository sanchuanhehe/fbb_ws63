/* Actual raw RX owner -> standard assembler -> public core/sink. Controller
 * allocator/clock/length/security and control completions remain fixtures. */
#define WS63_RX_PREFIX_TEST 1
#define main retained_native_body_models
#include "test_native.c"
#undef main
#include "audio_internal.h"
#include "audio_iob_plan.h"
#include "ws63_audio_periodic.h"
#ifdef WS63_AUDIO_PCM_SECURE
enum { body_mic_bytes=4 };
#else
enum { body_mic_bytes=0 };
#endif
static audio_context body_core;
static audio_periodic_rx body_assembly;
static audio_stream_handle body_rx;
static audio_pcm_format body_format;
static uint8_t body_pcm[AUDIO_MAX_SDU];
static uint64_t body_time;
static unsigned body_cycle,body_received,body_consumed;
static uint32_t body_hash[2];
static uintptr_t body_lock(void *u){(void)u;return osal_irq_lock();}
static void body_unlock(void *u,uintptr_t k){(void)u;osal_irq_restore((unsigned)k);}
static int body_irq(void *u){(void)u;return (int)in_irq;}
static uint64_t body_clock(void *u){(void)u;return body_time;}
static audio_result assembly_clock(void *u,uint64_t *t){(void)u;*t=body_time;return AUDIO_OK;}
static audio_result body_control(void *u,audio_operation op,uint32_t g,uint32_t token,const audio_pcm_format *f)
{(void)u;(void)op;(void)f;return audio_backend_complete(&body_core,g,token,AUDIO_OK);}
static audio_result body_transmit(void *u,uint32_t g,uint32_t t,const uint8_t *p,uint16_t n,uint64_t d)
{(void)u;(void)g;(void)t;(void)p;(void)n;(void)d;assert(0);return AUDIO_E_UNSUPPORTED;}
static void body_operation(audio_operation op)
{
    assert(audio_request(&body_core,op,op==AUDIO_CONFIGURE?&body_format:NULL)==AUDIO_OK);
    assert(audio_poll(&body_core)==AUDIO_OK);
}
static uint32_t body_digest(const uint8_t *p,unsigned n)
{uint32_t h=2166136261u;for(unsigned i=0;i<n;i++)h=(h^p[i])*16777619u;return h;}
static void body_content(const uint8_t *p)
{for(unsigned i=0;i<AUDIO_MAX_SDU;i++)assert(p[i]==(uint8_t)(i*37u+body_cycle*17u+11u));}
static void body_app(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(!nesting && !in_irq && h.generation==body_rx.generation && h.id==2 &&
        i->status==AUDIO_RX_VALID && i->length==AUDIO_MAX_SDU && i->sequence==5u+body_cycle);
    body_content(p);body_hash[body_cycle]=body_digest(p,AUDIO_MAX_SDU);++body_received;
}
static void body_sink(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    (void)u;assert(!nesting && !in_irq && !missing && n==AUDIO_MAX_SDU && seq==5u+body_cycle && due==body_time);
    body_content(p);assert(body_hash[body_cycle]==body_digest(p,n));++body_consumed;
}
static void body_assembled(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{(void)u;assert(audio_backend_receive(&body_core,h,p,i)==AUDIO_OK);}
static void body_native(const ws63_native_rx *r)
{
    assert(!nesting && !in_irq && r->handle==3 && r->generation==11 && r->stream_epoch==body_rx.generation &&
        r->length==WS63_NATIVE_RX_BYTES && r->metadata_valid==1 && r->native_base==99u+body_cycle &&
        r->group_counter==5u+body_cycle && r->native_event==5u+body_cycle && r->air_control==0);
    for(unsigned i=0;i<WS63_NATIVE_RX_BYTES;i++)assert(ws63_test_em[rx_offset+i]==0xee);
    ws63_native_rx_custody q=custody_check();assert(q.used==1 && q.borrowed==1);
    const audio_iob_wire w={.instant=1000,.group_interval=(uint16_t)(body_format.interval_us/125u),
        .first_sdu=AUDIO_MAX_SDU,.first_pdu=WS63_NATIVE_RX_BYTES+body_mic_bytes,
        .first_period_us=body_format.interval_us,.first_new_packets=1,.first_flush=1};
    const audio_iob_periodic_geometry g={AUDIO_MAX_SDU,AUDIO_MAX_SDU};audio_iob_periodic_identity id;
    assert(audio_iob_periodic_identify_geometry_at(&w,1,&g,94,0,r->native_base,0,&id)==AUDIO_OK && id.sdu==5u+body_cycle);
    assert(audio_periodic_push_identified(&body_assembly,body_rx.generation,&id,r->payload,r->length,
        body_time+body_format.interval_us,body_time+body_format.interval_us+2000u,NULL)==AUDIO_OK);
}
static void body_reject_boundaries(void)
{
    ws63_native_stats a,b;ws63_native_iob_stats(&a);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    unsigned old_copy=copy_calls;
#endif
    length=WS63_NATIVE_RX_BYTES+1u;interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK);
    uint16_t original=rx_offset;rx_offset=(uint16_t)(g_em_size-WS63_NATIVE_RX_BYTES+1u);
    length=WS63_NATIVE_RX_BYTES;interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK);rx_offset=original;
    uint16_t block=g_em_comm_rx_buff_size;g_em_comm_rx_buff_size=WS63_NATIVE_RX_BYTES-1u;
    interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK);g_em_comm_rx_buff_size=block;
    ws63_native_iob_stats(&b);assert(b.invalid==a.invalid+3u && b.released==a.released+3u &&
        b.queued==a.queued && b.quarantined==a.quarantined);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(copy_calls==old_copy);
#endif
}
int main(void)
{
    assert(retained_native_body_models()==0);assert(WS63_NATIVE_RX_BYTES==AUDIO_MAX_SDU+AUDIO_IOB_PERIODIC_BODY_HEAD);
    present=parent_present=1;parent_closing=0;env[265]=env[118]=0;rx_tid=15;
    ws63_native_rx_custody before=custody_check();prefix_callback=body_native;prefix_base=99;
    body_time=1000;
#ifdef WS63_AUDIO_PCM_1440_SESSION
    body_format=audio_pcm_default_format();assert(body_format.sdu_bytes==1440);
#else
    body_format=audio_pcm_16k(20000);assert(body_format.sdu_bytes==640);
#endif
    const audio_backend backend={.capabilities=AUDIO_BACKEND_REQUIRED,.tx_credits=2,.lock=body_lock,
        .unlock=body_unlock,.in_isr=body_irq,.now_us=body_clock,.request=body_control,.transmit=body_transmit};
    const audio_callbacks app={.receive=body_app,.consume=body_sink};
    assert(audio_core_init(&body_core,&backend,&app)==AUDIO_OK);
    body_operation(AUDIO_DISCOVER);body_operation(AUDIO_CONFIGURE);body_operation(AUDIO_ENABLE);
    assert(ws63_native_iob_bind(3,1,0x63831,11)==AUDIO_OK);
    for(body_cycle=0;body_cycle<2;body_cycle++) {
        body_operation(AUDIO_START);audio_stream_handle tx;assert(audio_get_streams(&body_core,&tx,&body_rx)==AUDIO_OK);
        assert(ws63_native_iob_rx_epoch(3,11,body_rx.generation)==AUDIO_OK);
        if(body_cycle)assert(ws63_native_iob_rx_resume(3,11)==AUDIO_OK);
        const audio_callbacks cb={.receive=body_assembled};
        assert(audio_periodic_init_timed(&body_assembly,body_rx,AUDIO_MAX_SDU,AUDIO_MAX_SDU,&cb,assembly_clock,NULL)==AUDIO_OK);
        for(unsigned i=0;i<AUDIO_MAX_SDU;i++)body_pcm[i]=(uint8_t)(i*37u+body_cycle*17u+11u);
        const audio_iob_periodic_geometry g={AUDIO_MAX_SDU,AUDIO_MAX_SDU};size_t n=0;
        assert(audio_iob_periodic_sdu_encode(&g,0,0,body_pcm,AUDIO_MAX_SDU,expected,sizeof(expected),&n)==AUDIO_OK && n==WS63_NATIVE_RX_BYTES);
        length=(uint16_t)n;prefix_base=99u+body_cycle;fill();uint8_t *pd=ws63_test_em+g_em_gle_rx_desc_offset;pd[4]=pd[5]=0;
        uint16_t raw=(uint16_t)((n+body_mic_bytes)<<5);pd[26]=(uint8_t)raw;pd[27]=(uint8_t)(raw>>8);
        ws63_test_em[g_em_comm_sed_offset+196u*3u+76]=(uint8_t)(5u+body_cycle);
        ws63_test_em[g_em_comm_sed_offset+196u*3u+77]=0;
        ws63_test_em[rx_offset-1u]=0x41;ws63_test_em[rx_offset+WS63_NATIVE_RX_BYTES]=0x42;
        in_irq=1;evt_task_gle_iob_process_rx_content_isr(env,0,(uint16_t)(5u+body_cycle));in_irq=0;
        assert(ws63_native_iob_poll()==AUDIO_OK && body_received==body_cycle);
        assert(ws63_test_em[rx_offset-1u]==0x41 && ws63_test_em[rx_offset+WS63_NATIVE_RX_BYTES]==0x42);
        body_time+=body_format.interval_us;assert(audio_periodic_poll_timed(&body_assembly)==AUDIO_OK);
        assert(audio_poll(&body_core)==AUDIO_OK && body_received==body_cycle+1u);
        body_time=body_core.next_playout;assert(audio_poll(&body_core)==AUDIO_OK && body_consumed==body_cycle+1u);
        body_reject_boundaries();ws63_native_rx_drain d;assert(ws63_native_iob_rx_drain_begin(3,11,0,&d)==AUDIO_OK);
        assert(ws63_native_iob_rx_drain_quiescent(&d)==AUDIO_OK && ws63_native_iob_rx_drain_end(&d,0)==AUDIO_OK);
        assert(audio_periodic_stop(&body_assembly)==AUDIO_OK);body_operation(AUDIO_STOP);assert(body_core.state==AUDIO_READY);
    }
    body_operation(AUDIO_RELEASE);ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    ws63_native_rx_custody q=custody_check();assert(q.offered==before.offered+8u && q.freed==before.freed+8u &&
        q.invalid==before.invalid+6u && q.copied==before.copied+2u && q.copy_retired==before.copy_retired+2u &&
        !q.used && !q.borrowed && !q.active_bindings && body_core.stats.credits==2 && !body_core.stats.rx_used &&
        !body_core.stats.tx_used && !body_core.stats.zero_filled && body_core.state==AUDIO_DISCONNECTED);
    printf("MAX_BODY business=%u raw=%u native_size=%zu received=%u consumed=%u rejected=6 freed=8 hash0=%08x hash1=%08x clock=fixture IRQ_app=0\n",
        AUDIO_MAX_SDU,WS63_NATIVE_RX_BYTES,sizeof(ws63_native_rx),body_received,body_consumed,body_hash[0],body_hash[1]);return 0;
}
