/* Real public core and endpoint; backend is a Host model, never RF evidence. */
#include "audio_internal.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int osal_printk(const char *,...);
#include "../app/audio_pcm_endpoint.c"
static audio_context core;
static uint64_t clock_us;
static uint32_t deadline_gen;
static uint64_t deadline_due;
static unsigned deadline_active;
audio_result ws63_native_deadline_begin(uint32_t g) { assert(g);deadline_gen=g;deadline_active=1;return AUDIO_OK; }
audio_result ws63_native_deadline_at(uint32_t g,uint64_t due)
{ assert(deadline_active && g==deadline_gen);deadline_due=due;return AUDIO_OK; }
audio_result ws63_native_deadline_cancel(void) { deadline_active=0;return AUDIO_OK; }
void ws63_native_deadline_get_stats(ws63_native_deadline_stats *s) { memset(s,0,sizeof(*s)); }
static unsigned irq,transmissions,held,locked,stream_prints;
static unsigned checkpoints[10][2];
audio_result ws63_host_stack_checkpoint(unsigned phase,unsigned point)
{ assert(phase<10 && point<2 && !irq);++checkpoints[phase][point];return AUDIO_OK; }
static uint8_t last_copy[320];
int osal_in_interrupt(void) { return (int)irq; }
int osal_printk(const char *f,...) {
    (void)f;if(endpoint.phase==STREAM && !endpoint.trace_end)++stream_prints;return 0;
}
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
static uint64_t clock_now(void *u) { (void)u;return clock_us; }
static int isr(void *u) { (void)u;return (int)irq; }
static uintptr_t lock(void *u) { (void)u;assert(!locked);locked=1;return 0; }
static void unlock(void *u,uintptr_t k) { (void)u;(void)k;assert(locked);locked=0; }
static audio_result request(void *u,audio_operation op,uint32_t gen,uint32_t token,const audio_pcm_format *f)
{
    (void)u;(void)op;assert(f->sdu_bytes==320 && !irq);
    return audio_backend_complete(&core,gen,token,AUDIO_OK);
}
static audio_result transmit(void *u,uint32_t gen,uint32_t ticket,const uint8_t *p,uint16_t n,uint64_t deadline)
{
    (void)u;assert(n==320 && deadline>clock_us && !irq);
    memcpy(last_copy,p,n);++transmissions;
    if(!held)assert(audio_backend_tx_done(&core,gen,ticket,AUDIO_OK)==AUDIO_OK);
    return AUDIO_OK;
}
static void init(unsigned node)
{
    memset(&endpoint,0,sizeof(endpoint));clock_us=1000000;transmissions=held=irq=stream_prints=0;
    audio_backend b={.capabilities=(AUDIO_BACKEND_REQUIRED^AUDIO_BACKEND_SECURITY)|AUDIO_BACKEND_PLAINTEXT_EXPERIMENT,
        .tx_credits=2,.lock=lock,.unlock=unlock,.now_us=clock_now,.in_isr=isr,.request=request,.transmit=transmit};
    assert(audio_core_init(&core,&b,audio_pcm_endpoint_callbacks())==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_OK);
    assert(audio_pcm_endpoint_init(&core,node)==AUDIO_E_STATE);
    for(unsigned i=0;i<4;i++) {
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    }
    assert(endpoint.phase==STREAM && !endpoint.fault);
}
static void inject(unsigned frame,unsigned seq,int corrupt)
{
    uint8_t pcm[320];
    assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(3-endpoint.node)+(uint64_t)frame*160,pcm,sizeof(pcm))==AUDIO_OK);
    if(corrupt)pcm[319]^=1;
    audio_rx_info info={.sequence=(uint16_t)seq,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL};
    assert(audio_backend_receive(&core,endpoint.rx,pcm,&info)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);
}
static void full_lifecycle(unsigned node)
{
    init(node);
    for(unsigned i=0;i<300;i++) {
        clock_us=endpoint.origin+(uint64_t)i*10000;
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);inject(i,i,0);
    }
    assert(endpoint.submitted==300 && transmissions==300 && endpoint.sent==300);
    assert(endpoint.received==300 && !endpoint.bad && !endpoint.duplicates && !endpoint.skipped);
    assert(endpoint.source_polls==300 && endpoint.source_attempts==300 && !endpoint.skip_events);
    assert(deadline_due==endpoint.origin+3000000 && deadline_active);
    assert(endpoint.poll_gap_max==10000 && !endpoint.phase_sum && !endpoint.phase_max);
    assert(endpoint.consumed==294 && !endpoint.zero && core.stats.latency_verified==0);
    assert(!stream_prints && endpoint.sample_count==4 && endpoint.trace_generation==1);
    for(unsigned i=0;i<4;i++)assert(endpoint.samples[i].generation==1 && endpoint.samples[i].frame==i &&
        endpoint.samples[i].captured==endpoint.origin+i*10000u);
    clock_us=endpoint.origin+3000000;
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK); /* real peer would trigger coordinator */
    assert(audio_poll(&core)==AUDIO_OK);
    assert(endpoint.phase==(node==1?RELEASE:WAIT_RELEASE));
    if(node==1)assert(audio_pcm_endpoint_poll()==0);
    else assert(audio_request(&core,AUDIO_RELEASE,NULL)==AUDIO_OK);
    assert(audio_poll(&core)==AUDIO_OK);assert(audio_pcm_endpoint_poll()==1);
    assert(!core.stats.tx_used && !core.stats.rx_used && !endpoint.bad && !endpoint.irq);
    assert(!deadline_active);
    assert(endpoint.trace_end==endpoint.origin+3000000 && !stream_prints);
}
static void backpressure_and_starvation(void)
{
    init(1);held=1;
    assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us+=10000;assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    clock_us+=10000;assert(audio_pcm_endpoint_poll()==0);
    assert(endpoint.submitted==2 && endpoint.rejected==1 && core.stats.tx_used==2);
    clock_us+=50000;assert(audio_pcm_endpoint_poll()==0);
    assert(endpoint.skipped==4 && endpoint.rejected==2 && transmissions==2);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.rejected==2); /* no relative catch-up burst */
    assert(endpoint.source_polls==5 && endpoint.source_attempts==4 && endpoint.skip_events==1);
    assert(endpoint.skip_records==1 && endpoint.skip[0].missed==4 && endpoint.skip[0].index==7);
    assert(endpoint.skip[0].elapsed==70000 && endpoint.skip[0].gap==50000 && endpoint.poll_gap_max==50000);
    irq=1;assert(audio_pcm_endpoint_poll()==AUDIO_E_CONTEXT);irq=0;
}
static void bounded_source_observations(void)
{
    init(1);
    for(unsigned i=0;i<20;i++) {
        clock_us=endpoint.origin+(uint64_t)(i+1)*30000+321;
        assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    }
    assert(endpoint.source_attempts==20 && endpoint.source_polls==20 && endpoint.skip_events==20);
    assert(endpoint.skip_records==8 && endpoint.skipped==41 && endpoint.phase_sum==6420 && endpoint.phase_max==321);
    assert(endpoint.skip[7].index==24 && endpoint.skip[7].missed==2);
    clock_us--;assert(audio_pcm_endpoint_poll()==AUDIO_E_STALE);
    assert(endpoint.source_polls==20 && endpoint.source_attempts==20); /* no unsigned underflow */
}
static void validation_and_zero_fill(void)
{
    init(2);inject(10,100,0);assert(endpoint.received==1);
    clock_us+=10000;inject(10,101,0);assert(endpoint.duplicates==1);
    clock_us+=10000;inject(11,102,1);assert(endpoint.bad==1 && endpoint.received==2);
    clock_us=endpoint.origin+90000;assert(audio_poll(&core)==AUDIO_OK);
    assert(endpoint.zero==1 && endpoint.received==2); /* absence never counts as valid PCM */
    for(unsigned i=0;i<2048;i++) {
        uint8_t pcm[320];uint32_t frame=0;
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(1)+(uint64_t)i*160,pcm,sizeof(pcm))==AUDIO_OK);
        assert(validate(pcm,sizeof(pcm),&frame) && frame==i);
        assert(audio_pcm_generate(AUDIO_PCM_RAMP,0,offset(2)+(uint64_t)i*160,pcm,sizeof(pcm))==AUDIO_OK);
        assert(!validate(pcm,sizeof(pcm),&frame)); /* no local-source echo accepted */
    }
    static const uint8_t check[]="123456789";
    assert(crc32(check,9)==0xcbf43926u);
}
static void bounded_sync_capture(void)
{
    init(1);audio_event e={.type=AUDIO_EVENT_SYNC,.operation=AUDIO_START,.result=AUDIO_OK,
        .state=AUDIO_STREAMING,.sync=AUDIO_SYNC_LOCKED,.generation=1};
    for(unsigned i=0;i<20;i++) { clock_us=endpoint.origin+i*10000u;event(NULL,&e); }
    e.generation=99;
    assert(!stream_prints && endpoint.sync_count==20 && endpoint.sync[0].ordinal==0 &&
        endpoint.sync[6].ordinal==6 && endpoint.sync[7].ordinal==19 && endpoint.sync[7].event.generation==1 &&
        endpoint.sync[7].captured==endpoint.origin+190000u);
    event(NULL,&e); /* Old/wrong-generation events must not hide in the dump. */
    assert(endpoint.fault==AUDIO_E_STALE && endpoint.bad==1 && !deadline_active && endpoint.sync_count==20);
}

static void peer_stop_closes_source(unsigned node)
{
    init(node);assert(audio_pcm_endpoint_poll()==0);assert(audio_poll(&core)==AUDIO_OK);
    assert(endpoint.submitted==1 && deadline_active);
    clock_us+=10000;assert(audio_request(&core,AUDIO_STOP,NULL)==AUDIO_OK);
    assert(audio_pcm_endpoint_poll()==0 && endpoint.phase==WAIT_STOP && !deadline_active);
    assert(endpoint.source_stop_gates==1 && endpoint.source_attempts==1 && !endpoint.rejected);
    clock_us+=30000;assert(audio_pcm_endpoint_poll()==0 && endpoint.source_attempts==1 && !endpoint.skipped);
    assert(audio_poll(&core)==AUDIO_OK && !core.stats.tx_used);
    assert(endpoint.phase==(node==1?RELEASE:WAIT_RELEASE) && !endpoint.fault);
}
int main(void)
{
    peer_stop_closes_source(1);peer_stop_closes_source(2);
    full_lifecycle(1);full_lifecycle(2);backpressure_and_starvation();validation_and_zero_fill();bounded_source_observations();bounded_sync_capture();
    for(unsigned op=0;op<6;op++)assert(checkpoints[op][1]);
    assert(checkpoints[6][1]);
    puts("public PCM endpoint Host models PASS; RF not tested");return 0;
}
