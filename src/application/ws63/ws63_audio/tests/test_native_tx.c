#include "ws63_native_tx.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef WS63_TX_CONTRACT_NATIVE_RX
uint8_t ws63_test_em[32768];
extern void *contract_rx_env(uint16_t);
extern void *contract_rx_lm(uint16_t);
#else
uint8_t ws63_test_em[4096];
#endif
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_comm_txpd_desc_offset=64,g_em_gle_tx_buff_data_size=644,g_em_gle_tx_buff_data_offset=512;
static uint16_t allocated_original[2];
static uint8_t env[368],lm[128],nodes[2][32],aux[2][32],buffers[2][8];
static unsigned depth,irq,live=1,present=1,mic,allocated[2],buffer_used[2],alloc_calls,free_calls,buf_free_calls;
static unsigned security_loss_at;
static unsigned failed_at,retire_at,programs,fallback,foreign,errors,legacy_queue;
static unsigned lookup_mode;
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
/* Model of the checked API, NOT execution of ROM/libc or EM bus semantics. */
static unsigned copy_calls,copy_fail,copy_fail_call;
int memcpy_s(void *dst,size_t capacity,const void *src,size_t count)
{
    assert(depth && !irq && capacity==count && count);
    uintptr_t at=(uintptr_t)dst,base=(uintptr_t)ws63_test_em;
    assert(at>=base && at-base<=g_em_size && count<=g_em_size-(at-base));
    ++copy_calls;
    if(copy_fail || copy_fail_call==copy_calls){memcpy(dst,src,count/2u);return 1;} /* partial failure */
    memcpy(dst,src,count);return 0;
}
#endif
static long tid=15;
static uint64_t clock_us=1000,counter=100;
static uint64_t clock_values[8]; /* publication/copy brackets may need four reads */
static unsigned clock_count,clock_cursor,copy_check_offset;
static void *last_node;
static unsigned completion_signals;
static uint16_t programmed_status8;
static uint16_t programmed_length=320;
static uint8_t programmed_first=0x63;
void ws63_native_work_notify(void) { assert(irq && depth);++completion_signals; }
static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static void p16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void)
{
    if(clock_cursor<clock_count) {
        if(clock_cursor==1 && copy_check_offset)for(unsigned n=0;n<320;n++)
            assert(ws63_test_em[copy_check_offset+n]==0x63); /* EM copied BEFORE this clock */
        clock_us=clock_values[clock_cursor++];
    }
    return clock_us;
}
uint64_t evt_task_gle_iob_get_base(uint16_t h,unsigned rx) { assert(h==1 && !rx && depth);return counter-env[353]; }
int ws63_native_iob_tx_live(uint16_t h,uint32_t g) { return live && present && h==1 && g==11; }
void ws63_native_iob_fail(uint16_t h,uint32_t g,audio_result r)
{ assert(h==1 && g==11 && r!=AUDIO_OK);live=0;++errors; }
void *evt_task_comm_env_get(uint16_t h) {
#ifdef WS63_TX_CONTRACT_NATIVE_RX
    if(h==2)return contract_rx_env(h);
#endif
    return h==1 && present && lookup_mode!=3?(lookup_mode==1?nodes[0]:env):NULL; }
void *lm_comm_get_desc_env(uint16_t h) {
#ifdef WS63_TX_CONTRACT_NATIVE_RX
    if(h==2)return contract_rx_lm(h);
#endif
    return h==1 && present && lookup_mode!=2?(lookup_mode==4?aux[0]:lm):NULL; }
int encrypt_is_tx_mic_en(uint16_t h) { assert(h==1);return (int)mic; }
#ifdef WS63_TX_PREFIX_TEST
static void *model_prog[2],*model_tail;
static unsigned model_count,model_count_extra;
#endif
uint32_t list_size(const void *q)
{
    assert(q==env+240 || q==env+252);
#ifdef WS63_TX_PREFIX_TEST
    if(q==env+252)return model_count+model_count_extra;
#endif
    return legacy_queue;
}
void *list_head(const void *q)
{
    assert(depth && q==env+252);
#ifdef WS63_TX_PREFIX_TEST
    return model_count?model_prog[0]:model_tail;
#else
    return NULL;
#endif
}
void *ws63_native_tx_test_list_next(const void *node)
{
    assert(depth);
#ifdef WS63_TX_PREFIX_TEST
    for(unsigned i=0;i<model_count;i++)if(model_prog[i]==node)return i+1u<model_count?model_prog[i+1u]:model_tail;
#endif
    (void)node;assert(0);return NULL;
}
void *em_alloc_txpd(uint32_t size)
{
    assert(!irq && !depth && size==32);++alloc_calls;
    if(alloc_calls==failed_at)return NULL;
    if(alloc_calls==retire_at)live=0;
    if(alloc_calls==security_loss_at)mic=0;
    for(unsigned n=0;n<2;n++)if(!allocated[n]) {
        allocated[n]=1;memset(nodes[n],0,32);p16(nodes[n]+4,(uint16_t)n);
        void *p=aux[n];memcpy(nodes[n]+12,&p,sizeof(p));return nodes[n];
    }
    assert(0);return NULL;
}
void *em_alloc_gle_pri_tx_buff(void)
{
    assert(!irq && !depth);++alloc_calls;
    if(alloc_calls==failed_at)return NULL;
    if(alloc_calls==retire_at)live=0;
    if(alloc_calls==security_loss_at)mic=0;
    for(unsigned n=0;n<2;n++)if(!buffer_used[n]) {
        buffer_used[n]=1;
        /* Match ROM: adjacent allocation blocks, two bytes of headroom. */
        allocated_original[n]=(uint16_t)(g_em_gle_tx_buff_data_offset+n*g_em_gle_tx_buff_data_size+2u);
        p16(buffers[n]+4,allocated_original[n]);
        buffers[n][6]=(uint8_t)n;buffers[n][7]=1;return buffers[n];
    }
    assert(0);return NULL;
}
void em_free_txpd(void *p)
{
    assert(!irq && !depth);
    for(unsigned n=0;n<2;n++)if(p==nodes[n]) { assert(allocated[n]);allocated[n]=0;++free_calls;return; }
    assert(0);
}
void em_free_gle_pri_tx_buff(void *p)
{
    assert(!irq && !depth);
    for(unsigned n=0;n<2;n++)if(p==buffers[n]) {
        assert(buffer_used[n] && u16(buffers[n]+4)==allocated_original[n]);
        buffer_used[n]=0;++buf_free_calls;return;
    }
    assert(0);
}
void evt_task_gle_iob_init_txpd(uint16_t i) { assert(irq && depth && i<2);memset(ws63_test_em+64+28*i,0,28); }
void native_evt_task_gle_iob_prog_hci_data(void *e) { assert(e);++fallback; }
int native_evt_task_gle_iob_tx_node_free(void *node) { assert(node==(void *)99);++foreign;return 7; }
void evt_task_gle_iob_config_tx_flush_time(void *a,void *e,unsigned n)
{ assert(irq && depth && (a==aux[0] || a==aux[1]) && e==env && n==0); }
uint64_t evt_task_gle_iob_cal_basecnt(uint8_t flush,uint8_t count,void *e)
{ assert(irq && depth && flush==1 && count==env[353] && e==env);return counter; }
void evt_task_gle_iob_prog_tx_node(void *e,void *node)
{
    assert(irq && depth && e==env);last_node=node;++programs;
#ifdef WS63_TX_PREFIX_TEST
    assert(model_count<2);model_prog[model_count++]=node;
#endif
    uint16_t index=u16((uint8_t *)node+4);assert(index<2 && u16(aux[index]+4)==programmed_length);
    void *buf;memcpy(&buf,aux[index]+24,sizeof(buf));assert(buf==buffers[index]);
    assert(ws63_test_em[u16(buffers[index]+4)]==programmed_first);
    uint64_t assigned;memcpy(&assigned,aux[index]+16,sizeof(assigned));
    assert(assigned>=counter && assigned-counter<env[353]);
    p16(ws63_test_em+64+28*index+2,(uint16_t)(assigned-counter));
    p16(ws63_test_em+64+28*index+8,programmed_status8);
}
static void produce_current_group(void) { irq=1;evt_task_gle_iob_prog_hci_data(env);irq=0; }
/* Advance the modeled GROUP once, including empty events. cal_basecnt itself
 * is a pure function of that group, never an incrementing PDU allocator. */
static void program(void) { produce_current_group();counter+=env[353]; }
static void native_profile(unsigned count)
{
    assert(count && count<=2);env[351]=env[352]=1;
    env[353]=env[354]=(uint8_t)count;env[49]=1;p16(env+346,(uint16_t)count);
}
static void returned(uint16_t status8,uint16_t status10)
{
    unsigned i=u16((uint8_t *)last_node+4);p16(ws63_test_em+64+28*i+8,status8);p16(ws63_test_em+64+28*i+10,status10);
#ifdef WS63_TX_PREFIX_TEST
    unsigned at=0;for(;at<model_count;at++)if(model_prog[at]==last_node)break;
    assert(at<model_count);for(;at+1u<model_count;at++)model_prog[at]=model_prog[at+1u];--model_count;
#endif
    irq=1;assert(evt_task_gle_iob_tx_node_free(last_node)==0);irq=0;
}
static void retired_close(void)
{
    live=0;present=0;ws63_native_tx_result r;
    while(ws63_native_tx_take(1,11,&r)==AUDIO_OK)assert(r.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_close(1,11)==AUDIO_OK);
    ws63_native_tx_stats resources;ws63_native_tx_stats_get(&resources);
    assert(!resources.reserved_txpd && !resources.reserved_buffers);
    for(unsigned n=0;n<2;n++)assert(!allocated[n] && !buffer_used[n]);
}
extern void ws63_native_tx_test_submitted_count(uint32_t);
extern void ws63_native_tx_test_drain_sequence(uint32_t);
static void exclusive_drain(void)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));native_profile(1);live=present=1;clock_us=100000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_drain t,other,saved;memset(&saved,0xa5,sizeof(saved));other=saved;
    assert(ws63_native_tx_drain_begin(2,11,0,&other)==AUDIO_E_STATE && !memcmp(&other,&saved,sizeof(other)));
    assert(ws63_native_tx_drain_begin(1,12,0,&other)==AUDIO_E_STALE);
    assert(ws63_native_tx_drain_begin(1,0,0,&other)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_drain_begin(1,11,2,&other)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_drain_begin(1,11,0,NULL)==AUDIO_E_ARGUMENT);
    void *aliases[]={env,lm,nodes[0],aux[0],buffers[0],ws63_test_em+u16(buffers[0]+4)};
    for(unsigned i=0;i<sizeof(aliases)/sizeof(aliases[0]);i++)
        assert(ws63_native_tx_drain_begin(1,11,0,aliases[i])==AUDIO_E_ARGUMENT);
    tid=99;assert(ws63_native_tx_drain_begin(1,11,0,&other)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_tx_drain_begin(1,11,0,&other)==AUDIO_E_CONTEXT);irq=0;
    assert(!memcmp(&other,&saved,sizeof(other)));
    unsigned alloc=alloc_calls,freed=free_calls,bfreed=buf_free_calls;
    assert(ws63_native_tx_submit(1,11,1,data,320,120000)==AUDIO_OK);program();
    assert(ws63_native_tx_submit(1,11,2,data,320,120000)==AUDIO_OK);
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_UPDATE,&t)==AUDIO_OK);
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_STOP,&other)==AUDIO_E_BUSY);
    assert(!memcmp(&other,&saved,sizeof(other)));
    assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_E_BUSY);
    assert(ws63_native_tx_drain_end(&t,0)==AUDIO_E_BUSY);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_BUSY && ws63_native_tx_resume(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_submit(1,11,3,data,320,120000)==AUDIO_E_STATE);
    ws63_native_tx_result r;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==2 && r.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_E_BUSY);
    returned(0x80,0x80); /* retirement still does not prove an ACK */
    assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_E_BUSY);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==1 && r.result==AUDIO_E_TX_UNCONFIRMED);
    ws63_native_tx_stats before,after;ws63_native_tx_stats_get(&before);
    assert(before.free==2 && before.drain_held && before.drains_started==1 && before.drains_ended==0 && before.drain_collisions==1);
    assert(free_calls==freed && buf_free_calls==bfreed && alloc_calls==alloc);
    other=t;other.sequence++;assert(ws63_native_tx_drain_quiescent(&other)==AUDIO_E_STALE);
    other=t;other.generation++;assert(ws63_native_tx_drain_end(&other,0)==AUDIO_E_STALE);
    other=t;other.kind=WS63_TX_DRAIN_STOP;assert(ws63_native_tx_drain_quiescent(&other)==AUDIO_E_STALE);
    tid=99;assert(ws63_native_tx_drain_end(&t,0)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_E_CONTEXT);irq=0;
    legacy_queue=1;assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_E_BUSY);
    assert(ws63_native_tx_drain_end(&t,1)==AUDIO_E_BUSY);legacy_queue=0;
    for(unsigned m=1;m<=4;m++) {lookup_mode=m;
        assert(ws63_native_tx_drain_quiescent(&t)==(m==1 || m==4?AUDIO_E_STALE:AUDIO_E_BUSY));}
    lookup_mode=0;assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_OK);
    mic=1;assert(ws63_native_tx_drain_end(&t,1)==AUDIO_E_SECURITY);mic=0;
    assert(ws63_native_tx_drain_end(&t,2)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_drain_end(&t,1)==AUDIO_OK);
    ws63_native_tx_stats_get(&after);
    assert(!after.paused && !after.drain_held && after.drains_ended==1);
    assert(after.counter_used==before.counter_used && after.new_packets==before.new_packets &&
        after.program_groups==before.program_groups && after.collected==before.collected);
    assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_E_STALE);
    /* An ordinary STOP invalidates UPDATE's right to resume, not the resources. */
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_UPDATE,&other)==AUDIO_OK && other.sequence!=t.sequence);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_drain_end(&other,1)==AUDIO_E_STATE);
    assert(ws63_native_tx_drain_end(&other,0)==AUDIO_OK);
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_UPDATE,&t)==AUDIO_E_STATE);
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_STOP,&t)==AUDIO_OK);
    assert(ws63_native_tx_drain_end(&t,1)==AUDIO_E_STATE);
    live=present=0;assert(ws63_native_tx_drain_quiescent(&t)==AUDIO_OK);
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_drain_end(&t,0)==AUDIO_OK);retired_close();
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_STOP,&other)==AUDIO_OK && other.sequence!=t.sequence);
    assert(ws63_native_tx_drain_end(&t,0)==AUDIO_E_STALE);
    assert(ws63_native_tx_drain_end(&other,0)==AUDIO_OK);retired_close();
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_test_drain_sequence(UINT32_MAX);other=saved;
    assert(ws63_native_tx_drain_begin(1,11,WS63_TX_DRAIN_STOP,&other)==AUDIO_E_RESOURCE && !memcmp(&other,&saved,sizeof(other)));
    ws63_native_tx_stats_get(&after);assert(!after.drains_started && !after.drain_held && !after.paused);
    retired_close(); /* test-only exhaustion remains terminal, as in production */
}
static void pause_resume(void)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));
    live=present=1;clock_us=100000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_capacity capacity,saved;memset(&saved,0xa5,sizeof(saved));capacity=saved;
    assert(ws63_native_tx_capacity_get(1,11,&capacity)==AUDIO_OK && capacity.generation==11 &&
        capacity.maximum_sdu==320 && capacity.buffer_bytes==640 && capacity.free==2 &&
        !capacity.queued && !capacity.inflight && !capacity.done);
    capacity=saved;assert(ws63_native_tx_capacity_get(1,12,&capacity)==AUDIO_E_STALE && !memcmp(&capacity,&saved,sizeof(saved)));
    tid=99;assert(ws63_native_tx_capacity_get(1,11,&capacity)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_tx_capacity_get(1,11,&capacity)==AUDIO_E_CONTEXT);irq=0;
    unsigned allocations=alloc_calls,frees=free_calls,buffer_frees=buf_free_calls;
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_STATE);
    assert(ws63_native_tx_resume(1,11)==AUDIO_E_STATE);
    assert(ws63_native_tx_pause(1,12)==AUDIO_E_STALE);
    assert(ws63_native_tx_pause(2,11)==AUDIO_E_STATE);
    assert(ws63_native_tx_pause(1,0)==AUDIO_E_ARGUMENT);
    tid=99;
    assert(ws63_native_tx_pause(1,11)==AUDIO_E_CONTEXT);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_CONTEXT);
    assert(ws63_native_tx_resume(1,11)==AUDIO_E_CONTEXT);tid=15;
    irq=1;
    assert(ws63_native_tx_pause(1,11)==AUDIO_E_CONTEXT);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_CONTEXT);
    assert(ws63_native_tx_resume(1,11)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_tx_submit(1,11,1,data,320,120000)==AUDIO_OK);program();
    assert(ws63_native_tx_submit(1,11,2,data,320,120000)==AUDIO_OK);
    clock_us=101000;
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK); /* no duplicate cancellation */
    assert(ws63_native_tx_submit(1,11,3,data,320,120000)==AUDIO_E_STATE);
    unsigned programmed=programs,traversed=fallback;
    program();assert(programs==programmed && fallback==traversed+1);
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    assert(stats.paused && stats.inflight==1 && stats.completed==1 && !stats.queued);
    assert(stats.cancelled==1 && stats.reserved_txpd==2 && stats.reserved_buffers==2);
    assert(ws63_native_tx_capacity_get(1,11,&capacity)==AUDIO_OK && capacity.paused &&
        capacity.free==0 && capacity.inflight==1 && capacity.done==1 && capacity.buffer_bytes==640);
    ws63_native_tx_result r;
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_resume(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==2 && r.result==AUDIO_E_CANCELLED);
    assert(r.returned_us==101000 && !r.programmed_us);
    /* Exceeding the session's two-second guard cannot manufacture native
     * release. The session must fault/retain, not report STOP success. */
    clock_us=2201000;
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_resume(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_E_BUSY);
    returned(0x80,0);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_BUSY); /* completion still owned */
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==1 && r.returned_us==clock_us);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);
    assert(ws63_native_tx_quiescent(1,12)==AUDIO_E_STALE);
    assert(ws63_native_tx_resume(1,12)==AUDIO_E_STALE);
    mic=1;assert(ws63_native_tx_resume(1,11)==AUDIO_E_SECURITY);mic=0;
    env[264]=1;assert(ws63_native_tx_resume(1,11)==AUDIO_E_SECURITY);env[264]=0;
    env[265]=1;assert(ws63_native_tx_resume(1,11)==AUDIO_E_SECURITY);env[265]=0;
    live=0;assert(ws63_native_tx_resume(1,11)==AUDIO_E_STATE);live=1;
    ws63_native_tx_stats_get(&stats);assert(stats.paused);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    /* Repeated pauses retain exactly the same reserved pool and can reuse a
     * ticket only after its prior completion is consumed. Models, not RF. */
    for(unsigned i=0;i<1000;i++) {
        assert(ws63_native_tx_submit(1,11,1,data,320,clock_us+10000)==AUDIO_OK);
        if(i&1) {
            program();assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
            assert(ws63_native_tx_quiescent(1,11)==AUDIO_E_BUSY);returned(0,0);
        } else assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==1);
        assert(r.result==((i&1)?AUDIO_E_TX_UNCONFIRMED:AUDIO_E_CANCELLED));
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_E_BUSY);
        assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);
        assert(ws63_native_tx_resume(1,11)==AUDIO_OK);clock_us+=10000;
    }
    assert(alloc_calls==allocations && free_calls==frees && buf_free_calls==buffer_frees);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    retired_close();
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_stats_get(&stats);assert(!stats.paused);retired_close();
}
static void retirement_ledger(void)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));
    live=present=1;clock_us=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_result r;ws63_native_tx_stats s;
    unsigned signal_start=completion_signals;
    for(unsigned bits=0;bits<4;bits++) {
        uint64_t base=bits*1000u;clock_us=base;
        assert(ws63_native_tx_submit(1,11,bits+1,data,320,base+1000)==AUDIO_OK);
        clock_us=base+100;program();clock_us=base+300;
        returned(bits&1?0x80:0,bits&2?0x80:0);
        ws63_native_tx_stats_get(&s);assert(s.completed==1 && s.free==1 && s.collected==bits);
        clock_us=base+700;
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.raw_valid && r.collected_us==clock_us && r.result==AUDIO_E_TX_UNCONFIRMED);
        ws63_native_tx_stats_get(&s);assert(s.free==2 && !s.completed && s.raw[bits]==1);
    }
    assert(s.submitted==4 && s.programmed==4 && s.returned==4 && s.collected==4);
    assert(completion_signals==signal_start+4);
    assert(s.submit_program.samples==4 && s.submit_program.sum_us==400 && s.submit_program.max_us==100);
    assert(s.program_return.sum_us==800 && s.program_return.max_us==200);
    assert(s.return_collect.sum_us==1600 && s.return_collect.max_us==400);
    assert(s.last_status8==0x80 && s.last_status10==0x80);
    assert(s.residency_samples==4 && !s.residency_invalid);
    /* Equal total residence keeps the first complete ticket, including time0. */
    assert(s.longest_residency.ticket==1 && !s.longest_residency.submitted_us &&
        s.longest_residency.programmed_us==100 && s.longest_residency.returned_us==300 &&
        s.longest_residency.collected_us==700);
    /* Before-program expiry has a real retirement timestamp but no raw PD. */
    clock_us=4000;assert(ws63_native_tx_submit(1,11,5,data,320,4100)==AUDIO_OK);
    clock_us=4100;program();clock_us=4600;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && !r.raw_valid && r.returned_us==4100);
    ws63_native_tx_stats_get(&s);assert(s.expired==1 && s.collected==5 && s.return_collect.sum_us==2100);
    assert(completion_signals==signal_start+5);
    /* Invalid clocks cannot underflow into enormous timings or retain credit. */
    assert(ws63_native_tx_submit(1,11,6,data,320,6000)==AUDIO_OK);
    clock_us=4599;program();clock_us=4598;returned(0,0);clock_us=4597;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
    ws63_native_tx_stats_get(&s);
    assert(s.submit_program.invalid==1 && s.program_return.invalid==1 && s.return_collect.invalid==1);
    assert(s.free==2 && s.collected==6);
    assert(s.residency_samples==4 && s.residency_invalid==1 && s.longest_residency.ticket==1);
    /* A security transition retires a queued copy, never fabricates raw status. */
    clock_us=5000;assert(ws63_native_tx_submit(1,11,7,data,320,6000)==AUDIO_OK);
    mic=1;clock_us=5100;program();mic=0;clock_us=5200;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_SECURITY && !r.raw_valid && r.returned_us==5100);
    ws63_native_tx_stats_get(&s);assert(s.security==1 && s.collected==7 && s.free==2);
    assert(completion_signals==signal_start+7);
    retired_close();
}
static void longest_residency(void)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));
    live=present=1;clock_us=1000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_stats s;ws63_native_tx_result r;
    ws63_native_tx_stats_get(&s);
    assert(!s.residency_samples && !s.residency_invalid && !s.longest_residency.ticket);
    assert(ws63_native_tx_submit(1,11,1,data,320,100000)==AUDIO_OK);
    clock_us=11000;program();clock_us=12000;returned(0,0);
    clock_us=13000;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
    clock_us=20000;assert(ws63_native_tx_submit(1,11,2,data,320,100000)==AUDIO_OK);
    clock_us=21000;program();clock_us=61000;returned(0x80,0x80);
    clock_us=62000;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
    ws63_native_tx_stats_get(&s);
    assert(s.residency_samples==2 && !s.residency_invalid && s.free==2);
    assert(s.longest_residency.ticket==2 && s.longest_residency.result==AUDIO_E_TX_UNCONFIRMED);
    assert(s.longest_residency.collected_us-s.longest_residency.submitted_us==42000);
    /* Different stage maxima sum to51ms, but no packet held a credit51ms. */
    assert(s.submit_program.max_us+s.program_return.max_us+s.return_collect.max_us==51000);
    /* A queued cancellation is collected normally but is not a programmed sample. */
    assert(ws63_native_tx_submit(1,11,3,data,320,100000)==AUDIO_OK);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_CANCELLED);
    ws63_native_tx_stats_get(&s);assert(s.residency_samples==2 && s.longest_residency.ticket==2);
    retired_close();live=present=1;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_stats_get(&s);assert(!s.residency_samples && !s.residency_invalid && !s.longest_residency.ticket);
    retired_close();
}
static void bit13_observation(void)
{
    /* Injected model words, NOT evidence that WS63 hardware uses bit13. */
    uint8_t data[320];memset(data,0x63,sizeof(data));
    live=present=1;clock_us=100000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_result r;ws63_native_tx_stats s;
    for(unsigned context=0;context<4;context++)for(unsigned bits=0;bits<16;bits++) {
        live=1;
        if((context&1) && bits)assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
        programmed_status8=(bits&2)?0x2000:0;
        assert(ws63_native_tx_submit(1,11,1,data,320,clock_us+10000)==AUDIO_OK);
        program();
        if(context&1)assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        if(context&2)live=0;
        returned((uint16_t)(((bits&1)?0x2000:0)|((bits&4)?0x80:0)),(bits&8)?0x80:0);
        /* The record must survive descriptor reuse/changes until Host take. */
        memset(ws63_test_em+64,0,56);
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
        assert(r.raw_valid && r.retire_context==context && r.programmed_status8==programmed_status8);
        assert(((r.status8>>13)&1)==(bits&1));
        assert(r.result==((context&2)?AUDIO_E_CANCELLED:AUDIO_E_TX_UNCONFIRMED));
        ws63_native_tx_stats_get(&s);assert(s.free==2 && !s.completed);
        clock_us+=1000;
        live=1;
        if((context&1) && bits==15)assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    }
    assert(s.returned==64 && s.collected==64 && !s.raw_source_overflow);
    for(unsigned i=0;i<4;i++) {
        assert(s.sources[i].context==i && s.sources[i].samples==16);
        assert(s.sources[i].status8_or==0x2080 && s.sources[i].status10_or==0x80);
        for(unsigned j=0;j<4;j++)assert(s.sources[i].bit13[j]==4);
    }
    programmed_status8=0;retired_close();
}
static void source_phase(void)
{
    live=present=1;clock_us=1000;p16(env+100,80);p16(env+346,1);assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    uint64_t origin=99,producer=88;
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_BUSY && origin==99 && producer==88);
    program(); /* empty producer event is still a valid phase observation */
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_OK && origin==6000 && producer==1000);
    clock_us=5500;
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_OK && origin==16000);
    clock_us=17000;assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_BUSY);
    clock_us=999;assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_STALE);
    clock_us=1000;tid=99;assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_tx_source_origin(1,12,10000,&origin,&producer)==AUDIO_E_STALE);
    assert(ws63_native_tx_source_origin(1,11,10000,NULL,&producer)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);clock_us=11000;program();
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_STATE);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_OK && producer==11000 && origin==16000);
    clock_us=UINT64_MAX-10000;program();
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_STALE);
    retired_close();live=present=1;clock_us=1000;
}
static void source_phase_20ms(void)
{
#ifdef WS63_AUDIO_PCM_SOURCE_5MS_LEAD
    const uint64_t phase=15000;
#else
    const uint64_t phase=10000;
#endif
    live=present=1;clock_us=1000;p16(env+100,160);p16(env+346,1);
    assert(ws63_native_tx_open(1,11,640)==AUDIO_OK);
    uint64_t origin=99,producer=88;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_BUSY);
    program();
    assert(ws63_native_tx_source_origin(1,11,10000,&origin,&producer)==AUDIO_E_UNSUPPORTED);
    assert(origin==99 && producer==88);
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_OK && origin==1000+phase && producer==1000);
    clock_us=phase;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_OK && origin==1000+phase);
    clock_us=phase+1;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_OK && origin==21000+phase);
    clock_us=30000;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_OK && origin==21000+phase);
#ifndef WS63_AUDIO_PCM_SOURCE_5MS_LEAD
    for(clock_us=30001;clock_us<=31001;clock_us+=500)
        assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_BUSY);
#else
    clock_us=31000;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_OK && origin==36000);
    clock_us=31001;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_BUSY);
#endif
    clock_us=1000;p16(env+346,2);
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_UNSUPPORTED);
    program();p16(env+346,1);
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_STALE);
    p16(env+100,80);program();p16(env+100,160);
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_STALE);
    program();
    assert(ws63_native_tx_source_origin(1,11,5000,&origin,&producer)==AUDIO_E_UNSUPPORTED);
    clock_us=UINT64_MAX-20000-phase+1;program();
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_STALE);
    clock_us=0;program();
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_E_STALE);
    retired_close();live=present=1;clock_us=1000;p16(env+100,80);p16(env+346,1);
}
static void two_credit_source_phase(void)
{
    /* Synthetic32ms native hold, motivated by hardware observation. Not a
     * claim that RF retirement timing or loss stays fixed after a phase shift. */
    live=present=1;clock_us=1000;p16(env+100,160);p16(env+346,1);
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);program();
    uint64_t origin,producer;
    assert(ws63_native_tx_source_origin(1,11,20000,&origin,&producer)==AUDIO_OK);
    uint8_t data[320];memset(data,0x63,sizeof(data));ws63_native_tx_result r;
    clock_us=origin;assert(ws63_native_tx_submit(1,11,1,data,320,100000)==AUDIO_OK);
    clock_us=21000;program();void *first=last_node;
    clock_us=origin+20000;assert(ws63_native_tx_submit(1,11,2,data,320,100000)==AUDIO_OK);
    clock_us=41000;program();void *second=last_node;
#ifndef WS63_AUDIO_PCM_SOURCE_5MS_LEAD
    clock_us=origin+40000;assert(clock_us==51000);
    assert(ws63_native_tx_submit(1,11,3,data,320,100000)==AUDIO_E_NO_CREDIT);
#endif
    clock_us=53000;last_node=first;returned(0,0);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==1 && r.result==AUDIO_E_TX_UNCONFIRMED);
#ifdef WS63_AUDIO_PCM_SOURCE_5MS_LEAD
    clock_us=origin+40000;assert(clock_us==56000);
    assert(ws63_native_tx_submit(1,11,3,data,320,100000)==AUDIO_OK);
#endif
    clock_us=57000;last_node=second;returned(0,0);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==2);
    retired_close();live=present=1;clock_us=1000;p16(env+100,80);
}
static void source_origin_metadata(void)
{
    live=present=1;clock_us=5000;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit_origin(1,11,1,data,320,0,4321,20000)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit_origin(1,11,1,data,320,99,5001,20000)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit_origin(1,11,1,data,320,99,5000,5000)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_submit_origin(1,11,1,data,320,99,4321,20000)==AUDIO_OK);
    clock_us=6000;program();clock_us=7000;returned(0,0);
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK &&
        r.generation==11 && r.source_generation==99 && r.generated_valid &&
        r.generated_us==4321 && r.submitted_us==5000 && r.programmed_us==6000);
    assert(ws63_native_tx_submit(1,11,2,data,320,20000)==AUDIO_OK);
    program();returned(0,0);assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK &&
        !r.generated_valid && !r.generated_us && !r.source_generation);
    assert(ws63_native_tx_submit_origin(1,11,3,data,320,100,0,20000)==AUDIO_OK);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_CANCELLED &&
        r.generated_valid && r.source_generation==100 && !r.generated_us);
    retired_close();live=present=1;clock_us=1000;
}
static void clocks(uint64_t a,uint64_t b,uint64_t c,unsigned count,unsigned offset)
{ clock_values[0]=a;clock_values[1]=b;clock_values[2]=c;clock_count=count;clock_cursor=0;copy_check_offset=offset; }
static void unaccepted(audio_result expected,uint64_t deadline)
{
    uint8_t data[320];memset(data,0x63,sizeof(data));
    unsigned before=programs;
    assert(ws63_native_tx_submit_origin(1,11,42,data,320,99,900,deadline)==expected);
    assert(clock_cursor==clock_count);clock_count=copy_check_offset=0;
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(!s.submitted && s.free==2 && !s.queued && !s.inflight && !s.completed && programs==before);
    ws63_native_tx_result out,saved;memset(&saved,0xa5,sizeof(saved));out=saved;
    assert(ws63_native_tx_take(1,11,&out)==AUDIO_E_BUSY && !memcmp(&out,&saved,sizeof(out)));
    for(unsigned n=0;n<sizeof(data);n++)assert(data[n]==0x63);
}
static void acceptance_boundaries(void)
{
    live=present=1;clock_us=1000;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    unsigned offset=u16(buffers[0]+4);assert(offset==516);
    memset(ws63_test_em+offset,0x11,320);
    clocks(1000,0,0,1,0);unaccepted(AUDIO_E_TIMEOUT,1000);
    assert(ws63_test_em[offset]==0x11); /* rejected before copy */
    clocks(1000,2000,0,2,offset);unaccepted(AUDIO_E_TIMEOUT,2000);
    clocks(1000,1100,2000,3,offset);unaccepted(AUDIO_E_TIMEOUT,2000); /* tentative QUEUED aborted */
    clocks(0,0,0,1,0);unaccepted(AUDIO_E_DATA,2000);
    clocks(1000,999,0,2,offset);unaccepted(AUDIO_E_DATA,2000);
    clocks(1000,1100,1099,3,offset);unaccepted(AUDIO_E_DATA,2000);
    clocks(1000,1100,0,3,offset);unaccepted(AUDIO_E_DATA,2000);
    ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
    assert(s.reject_expired_before_copy==1 && s.reject_expired_after_copy==2 && s.reject_clock==4 && !s.reject_saturated);
    uint8_t data[320];memset(data,0x63,sizeof(data));
    clocks(1000,1500,1999,3,offset);
    assert(ws63_native_tx_submit_origin(1,11,42,data,320,99,900,2000)==AUDIO_OK);
    assert(clock_cursor==3);clock_count=copy_check_offset=0;
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==42 &&
        r.result==AUDIO_E_CANCELLED && r.accepted_valid && r.generated_us==900 &&
        r.copy_begin_us==1000 && r.submitted_us==1500 && r.accepted_us==1999 && r.deadline_us==2000);
    assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    clock_us=3000;assert(ws63_native_tx_submit_origin(1,11,50,data,320,99,2900,10000)==AUDIO_OK);
    unsigned second_offset=u16(buffers[1]+4);assert(second_offset==1160);
    clocks(4000,10000,0,2,second_offset);
    assert(ws63_native_tx_submit_origin(1,11,51,data,320,99,3900,10000)==AUDIO_E_TIMEOUT);
    assert(clock_cursor==2);clock_count=copy_check_offset=0;
    ws63_native_tx_stats_get(&s);assert(s.submitted==2 && s.queued==1 && s.free==1 && s.reject_expired_after_copy==3);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==50 && r.accepted_valid &&
        r.submitted_us==3000 && r.accepted_us==3000 && r.result==AUDIO_E_CANCELLED);
    retired_close();live=present=1;clock_us=1000;
}
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
static void checked_copy_cases(void)
{
    static const unsigned sizes[]={1,2,3,31,32,33,319,320,321,639,640,1439,1440};
    _Alignas(4) uint8_t input[AUDIO_MAX_SDU+8],original[AUDIO_MAX_SDU+8];
    uint16_t stride=g_em_gle_tx_buff_data_size;g_em_gle_tx_buff_data_size=1532;
    native_profile(1);live=present=1;mic=0;clock_us=500000;clock_count=clock_cursor=copy_check_offset=0;
    assert(ws63_native_tx_open(1,11,AUDIO_MAX_SDU)==AUDIO_OK);
    for(unsigned size=0;size<sizeof(sizes)/sizeof(sizes[0]);size++)for(unsigned alignment=0;alignment<4;alignment++) {
        unsigned n=sizes[size];if(n>AUDIO_MAX_SDU)continue;
        for(unsigned i=0;i<sizeof(input);i++)input[i]=(uint8_t)(i*37u+size);
        memcpy(original,input,sizeof(input));memset(ws63_test_em+512,0xa5,3064);
        unsigned calls=copy_calls;
        assert(ws63_native_tx_submit_origin(1,11,71,input+alignment,(uint16_t)n,22,499999,600000)==AUDIO_OK);
        unsigned offset=u16(buffers[0]+4);
        assert(copy_calls==calls+1 && !memcmp(ws63_test_em+offset,input+alignment,n));
        for(unsigned i=512;i<512+3064;i++)if(i<offset || i>=offset+n)assert(ws63_test_em[i]==0xa5);
        assert(!memcmp(original,input,sizeof(input)));
        assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
        ws63_native_tx_result done;assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK &&
            done.ticket==71 && done.result==AUDIO_E_CANCELLED && done.length==n);
        assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK && ws63_native_tx_resume(1,11)==AUDIO_OK);
    }
    retired_close();g_em_gle_tx_buff_data_size=stride;
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit(1,11,1,data,320,600000)==AUDIO_OK);program();
    uint8_t held[320];memcpy(held,ws63_test_em+u16(buffers[0]+4),sizeof(held));
    unsigned signals=completion_signals,calls=copy_calls;
    copy_fail=1;
    assert(ws63_native_tx_submit(1,11,2,data,320,600000)==AUDIO_E_DATA);
    copy_fail=0;
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    assert(stats.free==1 && stats.inflight==1 && !stats.queued && !stats.completed &&
        stats.submitted==1 && stats.reject_copy==1 && copy_calls==calls+1 && completion_signals==signals);
    assert(!memcmp(held,ws63_test_em+u16(buffers[0]+4),sizeof(held)));
    g_em_size=(uint32_t)u16(buffers[1]+4)+319u;
    assert(ws63_native_tx_submit(1,11,2,data,320,600000)==AUDIO_E_DATA);
    assert(copy_calls==calls+1);g_em_size=sizeof(ws63_test_em);
    assert(ws63_native_tx_submit(1,11,2,data,320,600000)==AUDIO_OK); /* SAME ticket */
    ws63_native_tx_stats_get(&stats);assert(stats.submitted==2 && stats.reject_copy==2 && stats.queued==1);
    returned(0,0);ws63_native_tx_result done;
    assert(ws63_native_tx_take(1,11,&done)==AUDIO_OK && done.ticket==1 && done.result==AUDIO_E_TX_UNCONFIRMED);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_take(1,11,&done)==AUDIO_OK &&
        done.ticket==2 && done.result==AUDIO_E_CANCELLED);
    assert(ws63_native_tx_quiescent(1,11)==AUDIO_OK);retired_close();
    /* A rejected targeted copy cannot choose the native-open scheduling mode
     * or reserve a target/credit. The same ticket can still use FIFO. */
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);copy_fail=1;
    assert(ws63_native_tx_submit_group(1,11,1,data,320,22,499999,600000,123)==AUDIO_E_DATA);
    copy_fail=0;ws63_native_tx_stats_get(&stats);
    assert(stats.reject_copy==1 && stats.target_rejected==1 && stats.free==2 && !stats.submitted);
    assert(ws63_native_tx_submit(1,11,1,data,320,600000)==AUDIO_OK);retired_close();
}
#endif
static void reject_em_sources(void)
{
    native_profile(1);live=present=1;clock_us=1000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    unsigned offset=u16(buffers[0]+4);
    static uint8_t saved[sizeof(ws63_test_em)];memcpy(saved,ws63_test_em,sizeof(saved));
    const uint8_t *sources[]={ws63_test_em+offset-1,ws63_test_em+offset,
        ws63_test_em+offset+1,ws63_test_em+u16(buffers[1]+4),
        ws63_test_em+64,ws63_test_em+sizeof(ws63_test_em)-1};
    for(unsigned i=0;i<sizeof(sources)/sizeof(sources[0]);i++) {
        assert(ws63_native_tx_submit(1,11,1,sources[i],320,100000)==AUDIO_E_ARGUMENT);
        assert(!memcmp(saved,ws63_test_em,sizeof(saved)));
        ws63_native_tx_stats s;ws63_native_tx_stats_get(&s);
        assert(s.free==2 && !s.queued && !s.inflight && !s.submitted && !s.programmed && s.reject_copy==i+1u);
    }
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit(1,11,1,data,320,100000)==AUDIO_OK);
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK);
    ws63_native_tx_result r;assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_CANCELLED);
    retired_close();live=present=1;
}
int main(void)
{
    native_profile(1);reject_em_sources();source_phase();source_phase_20ms();counter=100;
    for(unsigned fail=1;fail<=4;fail++) {
        alloc_calls=0;failed_at=fail;
        assert(ws63_native_tx_open(1,11,320)==AUDIO_E_NO_CREDIT);
        for(unsigned n=0;n<2;n++)assert(!allocated[n] && !buffer_used[n]);
    }
    failed_at=0;retire_at=4;alloc_calls=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_STALE);live=1;retire_at=0;
    mic=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_SECURITY);mic=0;
    g_em_gle_tx_buff_data_size=319;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);g_em_gle_tx_buff_data_size=644;
    legacy_queue=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_E_BUSY);legacy_queue=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_stats resources;ws63_native_tx_stats_get(&resources);
    assert(resources.reserved_txpd==2 && resources.reserved_buffers==2);
    unsigned saved_alloc=alloc_calls,saved_free=free_calls,saved_buf_free=buf_free_calls;
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit(1,11,1,data,320,2000)==AUDIO_OK);memset(data,0,320);
    assert(ws63_native_tx_submit(1,11,1,data,320,2000)==AUDIO_E_BUSY);
    memset(data,0x63,320);assert(ws63_native_tx_submit(1,11,2,data,320,2000)==AUDIO_OK);
    assert(ws63_native_tx_submit(1,11,3,data,320,2000)==AUDIO_E_NO_CREDIT);
    assert(ws63_native_tx_submit(1,12,3,data,320,2000)==AUDIO_E_STALE);
    tid=99;assert(ws63_native_tx_submit(1,11,3,data,320,2000)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_tx_submit(1,11,3,data,320,2000)==AUDIO_E_CONTEXT);irq=0;
    ws63_native_tx_result r,canary;memset(&canary,0xa5,sizeof(canary));r=canary;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_E_BUSY && !memcmp(&r,&canary,sizeof(r)));
    clock_us=1200;program();assert(programs==1);clock_us=1300;returned(0x80,0);
    assert(ws63_native_tx_submit(1,11,3,data,320,2000)==AUDIO_E_NO_CREDIT); /* pending completion owns credit */
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==1 && r.packet_counter==100 && r.result==AUDIO_E_TX_UNCONFIRMED);
    assert(r.submitted_us==1000 && r.programmed_us==1200 && r.returned_us==1300);
    program();returned(0,0);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==2 && r.result==AUDIO_E_TX_UNCONFIRMED);
    /* Steady-state reuse requires no heap/EM allocator or free calls. */
    for(unsigned n=3;n<103;n++) {
        assert(ws63_native_tx_submit(1,11,n,data,320,2000)==AUDIO_OK);program();returned(0x80,0);
        assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==n);
    }
    assert(alloc_calls==saved_alloc && free_calls==saved_free && buf_free_calls==saved_buf_free);
    assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);
    assert(ws63_native_tx_submit(1,11,200,data,320,1400)==AUDIO_OK);clock_us=1400;program();
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_TIMEOUT);
    assert(ws63_native_tx_submit(1,11,201,data,320,2000)==AUDIO_OK);program();
    assert(ws63_native_tx_submit(1,11,202,data,320,2000)==AUDIO_OK);
    live=0;present=0;assert(ws63_native_tx_close(1,11)==AUDIO_E_BUSY);returned(0x80,0x80);
    retired_close();
    assert(evt_task_gle_iob_tx_node_free((void *)99)==7 && foreign==1);
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(ws63_native_tx_submit(1,11,300,data,320,2000)==AUDIO_OK);
    legacy_queue=1;program();assert(errors==1);legacy_queue=0;retired_close();
    /* Real native credits remain reserved across an eligibility delay. */
    live=present=1;clock_us=10000;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    assert(ws63_native_tx_start_at(1,12,30000)==AUDIO_E_STALE);
    irq=1;assert(ws63_native_tx_start_at(1,11,30000)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_tx_start_at(1,11,10000)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_start_at(1,11,110001)==AUDIO_E_ARGUMENT);
    assert(ws63_native_tx_start_at(1,11,30000)==AUDIO_OK);
    assert(ws63_native_tx_start_at(1,11,40000)==AUDIO_E_STATE);
    assert(ws63_native_tx_submit(1,11,1,data,320,30000)==AUDIO_E_TIMEOUT);
    assert(ws63_native_tx_submit(1,11,1,data,320,50000)==AUDIO_OK);
    clock_us=20000;assert(ws63_native_tx_submit(1,11,2,data,320,60000)==AUDIO_OK);
    unsigned previous_programs=programs;
    clock_us=29999;program();assert(programs==previous_programs);
    assert(ws63_native_tx_submit(1,11,3,data,320,70000)==AUDIO_E_NO_CREDIT);
    clock_us=30000;program();assert(programs==previous_programs+1);
    clock_us=37000;returned(0x80,0);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==1 && r.submitted_us==10000 && r.programmed_us==30000 && r.returned_us==37000);
    assert(ws63_native_tx_submit(1,11,3,data,320,70000)==AUDIO_OK);
    clock_us=40000;program();clock_us=47000;returned(0x80,0);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.ticket==2 && r.submitted_us==20000 && r.programmed_us==40000);
    retired_close();
    /* Reopen clears eligibility; expired stale time cannot carry into restart. */
    live=present=1;assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_test_submitted_count(UINT32_MAX);
    assert(ws63_native_tx_submit(1,11,1,data,320,80000)==AUDIO_OK);
    ws63_native_tx_stats wrapped;ws63_native_tx_stats_get(&wrapped);assert(wrapped.submitted==0);
    /* Statistics wrapping cannot reauthorize a before-first-submit operation. */
    assert(ws63_native_tx_start_at(1,11,70000)==AUDIO_E_STATE);
    program();returned(0x80,0);assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK);
    retired_close();
    pause_resume();
    retirement_ledger();
    bit13_observation();
    longest_residency();
    two_credit_source_phase();
    source_origin_metadata();
    acceptance_boundaries();
#ifdef WS63_AUDIO_PCM_TX_CHECKED_COPY
    checked_copy_cases();
#endif
    exclusive_drain();
    assert(!depth && !irq);
    puts("Native TX fixed-pool ownership model PASS; no RF/PCM/ACK claim");return 0;
}
