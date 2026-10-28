#include "ws63_native_llcp.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint8_t env[2][300],host[2][32],peer[2][6]={{1},{2}},table[46][6],packet[59];
static unsigned locks,irq,allocated,send_count,fail_alloc,fallback,unknown,mic,destroy,deinit,close_in_cb;
static unsigned callbacks,rx_count,acks,faults,rejects,unknowns;static long tid=15;
static uint8_t present[2]={1,1};static uint16_t last_length;static audio_result last_result;
uint8_t g_max_nb_active_link=16;
static uint32_t last_generation;static audio_iob_wire last_value;
unsigned int osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned int k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
void *gle_device_link_get_by_rmt_addr(const uint8_t *p)
{ for(unsigned n=0;n<2;n++) if(!memcmp(p,peer[n],6)) return host[n];return NULL; }
void *evt_task_comm_env_get(uint16_t h) { return h>=1 && h<=2 && present[h-1]?env[h-1]:NULL; }
uint8_t em_get_sed_type(uint16_t h) { assert(h==1 || h==2);return 7; }
const void *__real_evt_task_gle_acb_get_llcp_desc_tbl(uint16_t *n) { *n=46;return table; }
void native_evt_task_gle_acb_recv_llcp(void *e,const uint8_t *p,uint16_t n)
{ assert(e && p && n>=3);++fallback; }
int evt_task_gle_acb_llcp_allowed_rx(void *e,const void *d)
{ return !((uint8_t *)e)[256] || (d && (((uint8_t *)d)[4]&1)); }
void evt_task_gle_acb_send_mic_failure_terminate(uint16_t h) { assert(h==1 || h==2);++mic; }
void evt_task_gle_acb_send_unknown_rsp(uint32_t a,uint32_t b,uint16_t op)
{ assert(a==b && op>=0x22 && op<=0x26);++unknown; }
void *fsm_msg_alloc(uint16_t n)
{ assert(!irq && n<=59 && !allocated);if(fail_alloc)return NULL;allocated=1;last_length=n;return packet; }
void fsm_send_msg(uint32_t s,uint32_t d,uint32_t event,void *p)
{
    assert(allocated && p==packet && event==0xb0006);
    assert((s&0xffff0000)==0x1f0000 && (d&0xffff0000)==0x2d0000 && (s&0xffff)==(d&0xffff));
    allocated=0;++send_count;
}
int native_evt_task_gle_acb_destory(uint16_t h)
{ assert(h>=1 && h<=2);present[h-1]=0;++destroy;return 17; }
void native_evt_task_gle_acb_env_deinit(void) { present[0]=present[1]=0;++deinit; }
static void cb(void *u,uint32_t gen,ws63_llcp_event event,uint16_t op,const audio_iob_wire *v,audio_result r)
{
    assert(!irq && !locks && tid==15);++callbacks;last_result=r;last_generation=gen;
    assert(ws63_native_llcp_poll()==AUDIO_E_BUSY);
    if(v) last_value=*v;
    switch(event) {
    case WS63_LLCP_RX:assert(op>=0x22 && op<=0x26);++rx_count;break;
    case WS63_LLCP_TX_ACK:assert(!v);++acks;break;
    case WS63_LLCP_FAULT:assert(r!=AUDIO_OK && !v);++faults;break;
    case WS63_LLCP_PEER_REJECT:assert(op==0x22 && v->reason==0x11);++rejects;break;
    case WS63_LLCP_PEER_UNKNOWN:assert(op==0x22 && r==AUDIO_E_UNSUPPORTED);++unknowns;break;
    }
    if(close_in_cb) assert(ws63_native_llcp_close((uint16_t)(uintptr_t)u)==AUDIO_E_BUSY);
}
static void setup(void)
{
    for(unsigned n=0;n<2;n++) {
        host[n][1]=0;host[n][18]=(uint8_t)(n+1);memcpy(host[n]+12,peer[n],6);
        env[n][44]=(uint8_t)(n+1);env[n][46]=(uint8_t)n;env[n][16]=(uint8_t)(n+1);env[n][18]=0x2d;
    }
    table[0][0]=0x22;table[0][2]=60;table[0][3]=0x1f;
    table[1][0]=3;table[1][2]=6;table[1][3]=0x1f;table[1][4]=1;
    for(unsigned n=2;n<46;n++) { table[n][0]=(uint8_t)(0x80+n);table[n][2]=7;table[n][3]=0x1f; }
    table[2][0]=0x0c;table[2][2]=5;
    uint16_t count=0;const uint8_t *t=__wrap_evt_task_gle_acb_get_llcp_desc_tbl(&count);
    assert(count==50 && t[2]==59 && table[0][2]==60);
    assert(!memcmp(t+6,table[1],45*6));
    const uint8_t tail[]={0x23,0,55,0x1f,0,0,0x24,0,55,0x1f,0,0,
                          0x25,0,6,0x1f,0,0,0x26,0,12,0x1f,0,0};
    assert(!memcmp(t+46*6,tail,sizeof(tail)));
}
static void bind(unsigned n,uint32_t gen)
{
    uint16_t acb;uint8_t role;
    assert(ws63_native_llcp_bind_peer(peer[n],gen,cb,(void *)(uintptr_t)(n+1),&acb,&role)==AUDIO_OK);
    assert(acb==n+1 && role==n);
}
static void feed(unsigned n,const uint8_t *p,uint16_t length)
{ irq=1;evt_task_gle_acb_recv_llcp(env[n],p,length);irq=0; }
static audio_iob_wire value(void)
{
    audio_iob_wire v={0};v.slot=4;v.first_sdu=v.second_sdu=320;
    v.first_max_time=v.second_max_time=1;v.first_new_packets=v.second_new_packets=1;
    v.first_flush=v.second_flush=1;v.first_period_us=v.second_period_us=10000;
    v.group_interval=80;v.event_interval=80;v.events=1;return v;
}
int main(void)
{
    setup();bind(0,1);bind(1,2);audio_iob_wire v=value();
    assert(ws63_native_llcp_send(2,0x22,&v)==AUDIO_E_STATE); /* T cannot originate */
    tid=16;assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_E_CONTEXT);
    assert(ws63_native_llcp_poll()==AUDIO_E_CONTEXT);tid=15;
    fail_alloc=1;assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_E_NO_CREDIT);fail_alloc=0;
    assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_OK && send_count==1 && last_length==59);
    uint8_t sent[59];memcpy(sent,packet,59);
    assert(sent[0]==0x22 && sent[1]==0 && sent[2]==56 && sent[24]==4);
    assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_E_BUSY);
    feed(1,sent,59);memset(sent,0xee,sizeof(sent));assert(!callbacks);
    assert(ws63_native_llcp_poll()==AUDIO_OK && rx_count==1 && last_value.first_sdu==320 && last_generation==2);
    assert(!ws63_native_llcp_ack(env[1],1,packet,59));
    assert(!ws63_native_llcp_ack(env[0],1,packet,58));
    packet[4]^=1;assert(!ws63_native_llcp_ack(env[0],1,packet,59));packet[4]^=1;
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,59));irq=0;assert(!acks);
    assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_E_BUSY); /* consume completion first */
    assert(ws63_native_llcp_poll()==AUDIO_OK && acks==1 && last_generation==1);
    assert(!ws63_native_llcp_ack(env[0],1,packet,59));
    assert(ws63_native_llcp_reject(2,0x22,0x11)==AUDIO_OK && last_length==6);
    const uint8_t rejected[]={3,0,3,0x22,0,0x11};assert(!memcmp(packet,rejected,6));
    feed(0,packet,6);assert(ws63_native_llcp_poll()==AUDIO_OK && rejects==1);
    irq=1;assert(ws63_native_llcp_ack(env[1],2,packet,6));irq=0;
    assert(ws63_native_llcp_poll()==AUDIO_OK && acks==2);
    /* Preserve ordinary LLCP; reject new ISO on wrong role, malformed envelope,
     * security transition, and unbound link without delegating to legacy IMB. */
    uint8_t other[]={0x0c,0,2,0,0};feed(0,other,5);assert(fallback==1);
    other[3]=0x22;feed(0,other,5);assert(ws63_native_llcp_poll()==AUDIO_OK && unknowns==1 && fallback==1);
    assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_OK);memcpy(sent,packet,59);
    feed(0,sent,59);assert(unknown==1);
    feed(1,sent,58);assert(unknown==2);
    env[1][256]=1;feed(1,sent,59);assert(mic==1);env[1][256]=0;
    /* Bounded overflow latches a task-context fault and cancels queued ingress. */
    for(unsigned n=0;n<5;n++) feed(1,sent,59);
    assert(ws63_native_llcp_poll()==AUDIO_OK && faults==1 && last_result==AUDIO_E_QUEUE_FULL);
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
    feed(1,sent,59);assert(unknown==3 && fallback==1);
    /* No forced native TX free on close. Real destroy releases the pending
     * ownership and same env pointer reuse cannot resurrect old ingress. */
    host[0][1]=1;
    assert(ws63_native_llcp_poll()==AUDIO_OK && faults==2);
    assert(ws63_native_llcp_close(1)==AUDIO_E_BUSY);
    assert(evt_task_gle_acb_destory(1)==17 && destroy==1);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
    present[0]=1;host[0][1]=0;uint16_t h;uint8_t role;
    assert(ws63_native_llcp_bind_peer(peer[0],1,cb,NULL,&h,&role)==AUDIO_E_STALE);
    bind(0,3);bind(1,4);
    assert(!ws63_native_llcp_ack(env[0],1,sent,59));
    /* Invalid standard body is reported as DATA, not a valid establishment. */
    sent[24]=5;feed(1,sent,59);assert(ws63_native_llcp_poll()==AUDIO_OK && last_result==AUDIO_E_DATA);
    sent[24]=4;close_in_cb=1;feed(1,sent,59);feed(1,sent,59);
    assert(ws63_native_llcp_poll()==AUDIO_OK);close_in_cb=0;
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
    assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_OK);
    evt_task_gle_acb_env_deinit();assert(deinit==1);
    assert(ws63_native_llcp_poll()==AUDIO_OK && faults==3 && last_result==AUDIO_E_STATE);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
    ws63_llcp_stats stats;ws63_native_llcp_get_stats(&stats);
    assert(stats.queued==0 && stats.high_water==4 && stats.overflow==1 && stats.acked==2);
    assert(stats.destroyed==2 && stats.invalid==1 && stats.security_rejected==1);
    puts("Native LLCP bridge model PASS; no hardware ISO claim");return 0;
}
