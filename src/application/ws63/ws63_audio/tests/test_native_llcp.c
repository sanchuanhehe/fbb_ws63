#include "ws63_native_llcp.h"
#include "ws63_native_map.h"
#include "ws63_controller_clock.h"
#ifdef WS63_AUDIO_UPDATE_CONTROL_TEST
#include "ws63_native_iob_update.h"
static ws63_native_iob_update bridge[2];
static ws63_native_channel bridge_channel[2];
static audio_iob_update_owner bridge_owner[2];
static audio_iob_labels bridge_labels[2];
static unsigned bridge_route,bridge_ack_checks,bridge_arms,stop_child_on_alloc;
static audio_result bridge_event_result[2];
#endif
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint8_t env[2][300],host[2][32],lm[2][160],peer[2][6]={{1},{2}},table[46][6];
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
static uint8_t packet[WS63_VENDOR_B0_BYTES];
static unsigned b0_authenticated,b0_encrypted,lose_b0_protection_on_alloc;
#else
static uint8_t packet[59];
#endif
_Alignas(4) uint8_t ws63_test_em[1024];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_comm_sed_offset=0;
#ifdef WS63_AUDIO_VENDOR_B0_TX_LENGTH
extern void ws63_vendor_b0_copy_to_em(uint8_t *,unsigned,unsigned,unsigned);
static uint8_t llcp_copy_observed[60];
static unsigned llcp_copy_calls,llcp_copy_length,llcp_copy_offset,llcp_copy_capacity;

void em_wr(const uint8_t *source,unsigned length,unsigned offset,unsigned capacity)
{
    assert(source && length<=sizeof(llcp_copy_observed));
    ++llcp_copy_calls;
    llcp_copy_length=length;
    llcp_copy_offset=offset;
    llcp_copy_capacity=capacity;
    memcpy(llcp_copy_observed,source,length);
}

static void vendor_b0_tx_length(void)
{
    uint8_t request[60]={0xb0,0,57,0,8,0,[33]=1,[59]=0x55};
    uint8_t expected[60];
    memcpy(expected,request,sizeof(expected));
    expected[2]=56;
    ws63_vendor_b0_copy_to_em(request,60,100,62);
    assert(llcp_copy_calls==1 && llcp_copy_length==60 && llcp_copy_offset==100 && llcp_copy_capacity==62);
    assert(memcmp(expected,llcp_copy_observed,60)==0);
    expected[2]=57;
    assert(memcmp(expected,request,60)==0);
    ws63_vendor_b0_copy_to_em(request,60,100,59);
    assert(llcp_copy_calls==2 && llcp_copy_capacity==59 && memcmp(request,llcp_copy_observed,60)==0);
    ws63_vendor_b0_copy_to_em(request,60,975,62);
    assert(llcp_copy_calls==3 && llcp_copy_offset==975 && memcmp(request,llcp_copy_observed,60)==0);
    request[33]=2;
    ws63_vendor_b0_copy_to_em(request,60,100,62);
    assert(llcp_copy_calls==4 && memcmp(request,llcp_copy_observed,60)==0);
    const uint8_t standard[10]={0x24,0,7,8,0};
    memcpy(request,standard,sizeof(standard));
    ws63_vendor_b0_copy_to_em(request,sizeof(standard),100,62);
    assert(llcp_copy_calls==5 && llcp_copy_length==sizeof(standard) &&
           memcmp(standard,llcp_copy_observed,sizeof(standard))==0);
}
#endif
static unsigned lm_replaced,converter_calls,converter_invalid,hide_native_peer;
static unsigned event_queries,lm_queries,sed_queries;
static uint8_t sed_kind[2]={7,7};
static unsigned map_pending,param_pending[2],param_lookups;
static unsigned locks,lock_entries,irq,allocated,send_count,fail_alloc,fallback,unknown,mic,destroy,deinit,close_in_cb;
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
static int vendor_mic;
int encrypt_is_rx_mic_en(uint8_t acb) { assert((acb==1 || acb==2) && locks);return vendor_mic; }
#endif
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
unsigned gle_sm_link_is_authenticated(uint16_t acb) { assert(acb==1 && locks);return b0_authenticated; }
unsigned gle_sm_link_is_encrypted(uint16_t acb) { assert(acb==1 && locks);return b0_encrypted; }
#endif
void ws63_native_map_txpd_snapshot(const void *e,uint32_t instant,const uint8_t map[10],ws63_map_txpd_snapshot *out)
{
    (void)instant;
    assert(locks && (e==env[0] || e==env[1]) && map && out);
    *out=(ws63_map_txpd_snapshot){.state=WS63_MAP_TXPD_COMPLETE,.walked=1,.matches=1};
}
void ws63_native_map_tx_cursor(const void *e,ws63_map_tx_cursor *out)
{
    assert(locks && (e==env[0] || e==env[1]) && out);
    out->valid=1;out->pointer=120;out->event=99;
}
void *lm_gle_acb_fsm_find_srv(void *p,uint32_t id)
{
    assert(locks); /* Native list lookup has no internal IRQ exclusion. */
    unsigned handle=id&0xffffu;
    assert(handle>=1 && handle<=2 && p==lm[handle-1]);
    if((id&0xffff0000u)==0x490000u) {
        ++param_lookups;return param_pending[handle-1]?p:NULL;
    }
    assert((id&0xffff0000u)==0x4b0000u);return map_pending?p:NULL;
}
/* Deliberately distinct representations; wrapper must invoke the native
 * converter and compare all five discontiguous SED halfwords, not memcpy LM. */
static const uint8_t wire_map[10]={0xfe,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0x3f};
static const uint8_t hardware_map[10]={0xff,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0xff,0x0f};
static unsigned callbacks,rx_count,acks,faults,rejects,unknowns;static long tid=15;
static int basic_result;
static unsigned basic_calls;
int fsm_send_basic_msg(uint32_t source,uint32_t destination,uint32_t event)
{
    assert(!irq && locks && tid==15 && source==destination && event==0xb007f && (source>>16)==0x1f);
    ++basic_calls;return basic_result;
}
static uint8_t present[2]={1,1},lm_linger[2];static uint16_t last_length;static audio_result last_result;
static unsigned parent_retire_before[16],parent_retire_after[16];
void ws63_native_iob_parent_retire(uint16_t h,int complete)
{
    assert(h<16);
    if(complete) {
        assert(parent_retire_before[h]>parent_retire_after[h]);
        if(h==1 || h==2) assert(!present[h-1]);
        ++parent_retire_after[h];
    } else ++parent_retire_before[h];
}
uint8_t g_max_nb_active_link=16;
static uint32_t last_generation;static audio_iob_wire last_value;
static unsigned token_mode,token_events,reentrant_send,freed,change_parent_on_alloc;
static int32_t allocation_move;
static ws63_llcp_delivery deliveries[32];
static audio_iob_wire token_next;
static uint64_t clock_us=1000;static unsigned native_sync_calls,sync_update,tcxo_reads;
static unsigned saved_count,save_calls,restore_calls;
unsigned list_size(const void *p){assert((p==lm[0]+24 || p==lm[1]+24) && locks);return saved_count;}
int fsm_msg_save_to_tail_ext(void *p,void *m,uint32_t line)
{assert(p==lm[0]+24 && m && line==329 && locks && saved_count<20);++saved_count;++save_calls;return 0;}
int fsm_msg_restore_to_head_ext(void *p,uint32_t trace_state,uint32_t line)
{assert(p==lm[0]+24 && trace_state==134 && line==487 && locks);saved_count=0;++restore_calls;return 0;}
static uint32_t radio_tick;
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
static uintptr_t clock_caller;
static unsigned original_clock_calls,original_clock_move;
static uint32_t original_clock_tick;
void gle_isr(void) { }
uintptr_t ws63_test_clock_caller(void) { return clock_caller; }
uint32_t __real_dts_gle_read_cur_clock(void)
{ ++original_clock_calls;clock_us+=original_clock_move;return original_clock_tick; }
#endif
static unsigned radio_reads,radio_writes,radio_busy,radio_requested,radio_wait;
static int32_t latch_move;
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
static uint64_t clock_script[4];static unsigned clock_script_used,clock_script_at;
static unsigned completion_move,readout_override;static uint32_t readout_tick;
#endif
uint32_t ws63_test_radio_clock_read(void)
{
    assert(locks && !irq);++radio_reads;
    if(radio_busy)return 0x80000000u;
    if(radio_requested && radio_wait){--radio_wait;return 0x80000000u;}
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    unsigned completing=radio_requested;
#endif
    radio_requested=0;
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    if(completing) {
        clock_us+=completion_move;
        if(readout_override){uint32_t ready=radio_tick;radio_tick=readout_tick;return ready;}
    }
#endif
    return radio_tick;
}
void ws63_test_radio_clock_write(uint32_t value)
{
    assert(locks && !irq && value==(radio_tick|0x80000000u));++radio_writes;radio_requested=1;
    if(latch_move<0)clock_us-=(uint32_t)(-latch_move);else clock_us+=(uint32_t)latch_move;
}
static uint32_t sync_remote,sync_local;static uint16_t sync_fine;
uint64_t uapi_tcxo_get_us(void) {
    ++tcxo_reads;
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    if(clock_script_at<clock_script_used)return clock_script[clock_script_at++];
#endif
    return clock_us;
}
static void put16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v)
{ for(unsigned n=0;n<4;n++) p[n]=(uint8_t)(v>>(n*8)); }
void native_evt_task_gle_acb_save_time_info(void *e,const void *event)
{
    ++native_sync_calls;
    if(sync_update) {
        uint8_t *p=e;const uint8_t *i=event;p[103]=1;
        put32(p+104,sync_remote);put32(p+108,sync_local);put16(p+112,sync_fine);
        memcpy(p+114,i+8,2);
    }
}
unsigned int osal_irq_lock(void) { ++lock_entries;return locks++; }
void osal_irq_restore(unsigned int k) { assert(locks==k+1);locks=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
void *gle_device_link_get_by_rmt_addr(const uint8_t *p)
{ assert(!irq);if(hide_native_peer)return NULL;for(unsigned n=0;n<2;n++) if(!memcmp(p,peer[n],6)) return host[n];return NULL; }
void *evt_task_comm_env_get(uint16_t h) { ++event_queries;return h>=1 && h<=2 && present[h-1]?env[h-1]:NULL; }
void *lm_comm_get_desc_env(uint16_t h)
{ ++lm_queries;return h>=1 && h<=2 && (present[h-1] || lm_linger[h-1])?(lm_replaced?(void *)env[h-1]:(void *)lm[h-1]):NULL; }
void lm_gle_acb_llcp_map_to_sed_map(const uint8_t *src,uint8_t *dst)
{
    assert(locks);++converter_calls;memcpy(dst,hardware_map,10);
    dst[0]^=(uint8_t)(src[0]^wire_map[0]);dst[8]^=(uint8_t)(src[8]^wire_map[8]);
    if(converter_invalid)dst[9]=0x80;
}
uint8_t em_get_sed_type(uint16_t h) { assert(h==1 || h==2);++sed_queries;return sed_kind[h-1]; }
const void *__real_evt_task_gle_acb_get_llcp_desc_tbl(uint16_t *n) { *n=46;return table; }
void native_evt_task_gle_acb_recv_llcp(void *e,const uint8_t *p,uint16_t n)
{ assert(e && p && n>=3);++fallback; }
static unsigned rx_batches_called,rx_unclassified;
void native_evt_task_gle_acb_recv_data_isr(void *p,uint8_t count)
{
    uint8_t *e=p;
    assert(e==env[0] || e==env[1]);
    assert(locks==0);++rx_batches_called;
    if(count==3) {
        /* Clean counter wraps. A fixture disagreement must keep the
         * entire batch unclassified, including its clean-looking count. */
        put16(e+136,0);put16(e+138,11);put16(e+142,rx_unclassified?20:21);
    }
}
int evt_task_gle_acb_llcp_allowed_rx(void *e,const void *d)
{ return !((uint8_t *)e)[256] || (d && (((uint8_t *)d)[4]&1)); }
void evt_task_gle_acb_send_mic_failure_terminate(uint16_t h) { assert(h==1 || h==2);++mic; }
void evt_task_gle_acb_send_unknown_rsp(uint32_t a,uint32_t b,uint16_t op)
{ assert(a==b && op>=0x22 && op<=0x26);++unknown; }
void *fsm_msg_alloc(uint16_t n)
{
    assert(!irq && n<=sizeof(packet) && !allocated);if(fail_alloc)return NULL;
    if(allocation_move<0)clock_us-=(uint32_t)(-allocation_move);else clock_us+=(uint32_t)allocation_move;
    if(change_parent_on_alloc)host[0][1]=1;
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
    if(lose_b0_protection_on_alloc)b0_authenticated=0;
#endif
#ifdef WS63_AUDIO_UPDATE_CONTROL_TEST
    if(stop_child_on_alloc)bridge_channel[0].stop_requested=1;
#endif
    allocated=1;last_length=n;return packet;
}
void fsm_msg_buf_free(void *p)
{ assert(locks && allocated && p==packet);allocated=0;++freed; }
void fsm_send_msg(uint32_t s,uint32_t d,uint32_t event,void *p)
{
    assert(allocated && p==packet && event==0xb0006);
    assert((s&0xffff0000)==0x1f0000 && (d&0xffff0000)==0x2d0000 && (s&0xffff)==(d&0xffff));
    allocated=0;++send_count;
}
int native_evt_task_gle_acb_destory(uint16_t h)
{ assert(h>=1 && h<=2 && parent_retire_before[h]>parent_retire_after[h]);present[h-1]=0;++destroy;return 17; }
void native_evt_task_gle_acb_env_deinit(void)
{ for(unsigned h=0;h<16;h++) assert(parent_retire_before[h]>parent_retire_after[h]);present[0]=present[1]=0;++deinit; }
static void cb(void *u,uint32_t gen,ws63_llcp_event event,uint16_t op,const audio_iob_wire *v,audio_result r)
{
    assert(!irq && !locks && tid==15);++callbacks;last_result=r;last_generation=gen;
    assert(ws63_native_llcp_poll()==AUDIO_E_BUSY);
    if(v) last_value=*v;
    ws63_llcp_delivery d;
    assert(ws63_native_llcp_delivery((uint16_t)(uintptr_t)u,gen,&d)==AUDIO_OK &&
        d.token.generation==gen && d.opcode==op);
#ifdef WS63_AUDIO_UPDATE_CONTROL_TEST
    if(bridge_route) {
        unsigned i=(unsigned)(uintptr_t)u-1u;assert(i<2);
        if(event==WS63_LLCP_TX_ACK) {
            assert(ws63_native_iob_update_control_quiet(&bridge[i])==AUDIO_E_CONTEXT);
            ws63_llcp_tx_token saved=bridge[i].control_token;++bridge[i].control_token.serial;
            assert(ws63_native_iob_update_control_event(&bridge[i],&bridge_owner[i],gen,event,op,v,r,clock_us,900000)==AUDIO_E_STALE);
            assert(!bridge_owner[i].acked);bridge[i].control_token=saved;++bridge_ack_checks;
        }
        bridge_event_result[i]=ws63_native_iob_update_control_event(&bridge[i],&bridge_owner[i],gen,event,op,v,r,clock_us,900000);
    }
#endif
    if(event!=WS63_LLCP_FAULT) {
        if(event==WS63_LLCP_TX_ACK)assert(d.association==WS63_LLCP_ASSOC_NATIVE_ACK && d.token.serial);
        if(event==WS63_LLCP_RX)assert(d.association==WS63_LLCP_ASSOC_NONE && !d.token.serial);
        if(token_mode) {
            assert(token_events<32);deliveries[token_events++]=d;
            if(d.owned) {
                assert(ws63_native_llcp_release_owned((uint16_t)(uintptr_t)u,&d.token)==AUDIO_E_CONTEXT);
                assert(ws63_native_llcp_send((uint16_t)(uintptr_t)u,0x22,&token_next)==AUDIO_E_BUSY);
            }
            if(reentrant_send && event==WS63_LLCP_TX_ACK) {
                reentrant_send=0;
                assert(ws63_native_llcp_send((uint16_t)(uintptr_t)u,0x22,&token_next)==AUDIO_OK);
                ws63_llcp_delivery still;
                assert(ws63_native_llcp_delivery((uint16_t)(uintptr_t)u,gen,&still)==AUDIO_OK && !memcmp(&d,&still,sizeof(d)));
            }
        }
    }
    switch(event) {
    case WS63_LLCP_RX:assert(op>=0x22 && op<=0x26);++rx_count;break;
    case WS63_LLCP_TX_ACK:assert(!v);++acks;break;
    case WS63_LLCP_FAULT:
        assert(r!=AUDIO_OK && !v && !op && d.association==WS63_LLCP_ASSOC_NONE && !d.token.serial && !d.owned);
        ++faults;break;
    case WS63_LLCP_PEER_REJECT:assert((token_mode || (op==0x22 && v->reason==0x11)));++rejects;break;
    case WS63_LLCP_PEER_UNKNOWN:assert((token_mode || op==0x22) && r==AUDIO_E_UNSUPPORTED);++unknowns;break;
    }
    if(close_in_cb) assert(ws63_native_llcp_close((uint16_t)(uintptr_t)u)==AUDIO_E_BUSY);
}
static void setup(void)
{
    for(unsigned n=0;n<2;n++) {
        host[n][1]=0;host[n][18]=(uint8_t)(n+1);memcpy(host[n]+12,peer[n],6);
        env[n][44]=(uint8_t)(n+1);env[n][46]=(uint8_t)n;env[n][16]=(uint8_t)(n+1);env[n][18]=0x2d;
        env[n][59]=1;put32(env[n]+84,80);
        put16(env[n]+70,500);put32(env[n]+88,4);put32(env[n]+92,8);
        lm[n][52]=(uint8_t)n;put16(lm[n]+56,80);lm[n][68]=(uint8_t)n;
        memcpy(lm[n]+69,peer[n],6);memcpy(lm[n]+95,wire_map,10);
        const unsigned offsets[5]={28,30,32,138,140};
        for(unsigned j=0;j<5;j++) memcpy(ws63_test_em+196*(n+1)+offsets[j],hardware_map+2*j,2);
        ws63_test_em[196*(n+1)+141]|=0x80;
    }
    table[0][0]=0x22;table[0][2]=60;table[0][3]=0x1f;
    table[1][0]=3;table[1][2]=6;table[1][3]=0x1f;table[1][4]=1;
    for(unsigned n=2;n<46;n++) { table[n][0]=(uint8_t)(0x80+n);table[n][2]=7;table[n][3]=0x1f; }
    table[2][0]=0x0c;table[2][2]=5;
    uint16_t count=0;const uint8_t *t=__wrap_evt_task_gle_acb_get_llcp_desc_tbl(&count);
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
    const uint8_t b0[]={0xb0,0,60,0x1f,0,0};
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    const uint8_t b2[]={0xb2,0,36,0x1f,0,0};
    assert(count==52 && !memcmp(t+50*6,b0,sizeof(b0)) && !memcmp(t+51*6,b2,sizeof(b2)));
#else
    assert(count==51 && !memcmp(t+50*6,b0,sizeof(b0)));
#endif
#else
    assert(count==50);
#endif
    assert(t[2]==59 && table[0][2]==60);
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
    irq=1;assert(ws63_native_llcp_parent_alive(acb,gen));
    assert(!ws63_native_llcp_parent_alive(acb,gen+1));irq=0;
}
static void feed(unsigned n,const uint8_t *p,uint16_t length)
{ irq=1;evt_task_gle_acb_recv_llcp(env[n],p,length);irq=0; }
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
static audio_iob_wire value(void);
static void vendor_b0_probe(void)
{
    const uint8_t fangge[6]={0xee,0xef,0x33,0x9b,0x8d,0x5c};
    const uint8_t expected[60]={0xb0,0,0x38,0,8,0,0x50,0,0x24,0xc5,0x2a,0xea,0xc5,0x2a,0xea,0x10,
        0x27,0,0x71,2,0x11,1,1,0x3c,0x59,0x22,0x2d,0x3c,0x59,0x22,0x2d,0,0,1,0,
        0xb2,0x0c,0xf8,0,0xf8,0,1,0xb2,0x0c,0,0xb2,0x0c,0,0,0xf5,0x40,1,0x28,0x1c,0x85,0xa3,0xd0,0,0x0d,0};
    const uint32_t pid=0xea2ac5u,seed=0x2d22593cu;
    ws63_llcp_tx_token token={0};
    setup();bind(1,1);
    assert(ws63_native_llcp_vendor_b0_send(2,1,8,0,pid,seed,9000,&token)==AUDIO_E_STATE);
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
    bind(0,2);
    assert(ws63_native_llcp_vendor_b0_send(1,2,8,0,pid,seed,9000,&token)==AUDIO_E_STATE);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
    memcpy(peer[0],fangge,sizeof(fangge));memcpy(host[0]+12,fangge,sizeof(fangge));memcpy(lm[0]+69,fangge,sizeof(fangge));
    bind(0,3);
    assert(ws63_native_llcp_vendor_b0_send(1,3,8,0,pid,seed,9000,&token)==AUDIO_E_SECURITY);
    ws63_test_em[201]=0x0f;vendor_mic=1;b0_authenticated=1;b0_encrypted=1;
    lose_b0_protection_on_alloc=1;
    assert(ws63_native_llcp_vendor_b0_send(1,3,8,0,pid,seed,9000,&token)==AUDIO_E_SECURITY);
    assert(freed==1 && !allocated && !send_count && !token.serial);
    lose_b0_protection_on_alloc=0;b0_authenticated=1;
    assert(ws63_native_llcp_vendor_b0_send(1,3,32,0,pid,seed,9000,&token)==AUDIO_E_UNSUPPORTED);
    assert(ws63_native_llcp_vendor_b0_send(1,3,8,0,pid,seed,1000,&token)==AUDIO_E_TIMEOUT);
    assert(!send_count && !token.serial);
    assert(ws63_native_llcp_vendor_b0_send(1,3,8,0,pid,seed,9000,&token)==AUDIO_OK);
    assert(send_count==1 && last_length==60 && !memcmp(packet,expected,60));
    assert(token.generation==3 && token.scope==1 && token.procedure==1 && token.serial==1);
    assert(ws63_native_llcp_release_owned(1,&token)==AUDIO_E_BUSY);
    uint8_t air[60];memcpy(air,packet,sizeof(air));air[2]=57;
    ws63_vendor_b0_copy_to_em(air,sizeof(air),600,64);
    assert(air[2]==57 && !memcmp(llcp_copy_observed,expected,60));
    assert(!ws63_native_llcp_ack(env[1],1,llcp_copy_observed,60));
    assert(!ws63_native_llcp_ack(env[0],1,llcp_copy_observed,59));
    llcp_copy_observed[59]^=1;
    assert(!ws63_native_llcp_ack(env[0],1,llcp_copy_observed,60));
    llcp_copy_observed[59]^=1;
    assert(ws63_native_llcp_ack(env[0],1,llcp_copy_observed,60));
    assert(!ws63_native_llcp_ack(env[0],1,llcp_copy_observed,60));
    assert(ws63_native_llcp_release_owned(1,&token)==AUDIO_E_BUSY);
    token_next=value();token_mode=1;
    assert(ws63_native_llcp_poll()==AUDIO_OK && acks==1 && token_events==1);
    assert(deliveries[0].opcode==0xb0 && deliveries[0].token.serial==token.serial);
    assert(ws63_native_llcp_release_owned(1,&token)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_b0_send(1,3,8,0,pid,seed,9000,&token)==AUDIO_E_STALE);
    uint8_t *b1=ws63_test_em+600;
    memset(b1,0,WS63_VENDOR_B1_BYTES);b1[0]=0xb1;b1[2]=WS63_VENDOR_B1_BYTES-4;
    feed(0,b1,WS63_VENDOR_B1_BYTES);
    ws63_vendor_open_rx_trace trace;
    assert(fallback==1 && ws63_native_llcp_vendor_open_rx_trace(&trace)==AUDIO_OK && trace.count==1 &&
           trace.entry[0].generation==3 && trace.entry[0].opcode==0xb1 &&
           !memcmp(trace.entry[0].packet,b1,WS63_VENDOR_B1_BYTES));
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
}
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
static void vendor_b2_probe(void)
{
    static const uint8_t fangge[6]={0xee,0xef,0x33,0x9b,0x8d,0x5c};
    static const uint8_t map_before[10]={6}, map[10]={12};
    const uint64_t deadline=450000;
    const uint32_t parent_tick=AUDIO_RADIO_MASK-80u;
    setup();
    memcpy(peer[0],fangge,sizeof(fangge));memcpy(host[0]+12,fangge,sizeof(fangge));
    memcpy(lm[0]+69,fangge,sizeof(fangge));
    bind(0,3);
    ws63_test_em[201]=0x0f;vendor_mic=1;b0_authenticated=1;b0_encrypted=1;
    ws63_llcp_tx_token b0={0};
    ws63_vendor_b2_tx out,canary;
    memset(&canary,0xa5,sizeof(canary));out=canary;
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_ARGUMENT);
    assert(ws63_native_llcp_vendor_b0_send(1,3,1,1,0xea2ac5u,0x2d22593cu,deadline,&b0)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_STALE);
    assert(ws63_native_llcp_ack(env[0],1,packet,WS63_VENDOR_B0_BYTES));
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_BUSY);
    token_next=value();token_mode=1;
    assert(ws63_native_llcp_poll()==AUDIO_OK && acks==1);
    assert(ws63_native_llcp_release_owned(1,&b0)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_BUSY);
    uint8_t event[12]={0};put32(event,parent_tick);put16(event+8,10);put16(env[0]+128,11);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_QUEUED,parent_tick,map_before,map,0);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_ACK,0,map_before,map,1);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_EFFECTIVE,parent_tick,map_before,map,1);
    memcpy(lm[0]+95,map,sizeof(map));
    uint8_t converted[10];
    unsigned key=osal_irq_lock();lm_gle_acb_llcp_map_to_sed_map(map,converted);osal_irq_restore(key);
    const unsigned offsets[5]={28,30,32,138,140};
    for(unsigned i=0;i<5;++i)memcpy(ws63_test_em+196+offsets[i],converted+2*i,2);

    map_pending=1;
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_BUSY);
    map_pending=0;
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,clock_us,&out)==AUDIO_E_TIMEOUT);
    lose_b0_protection_on_alloc=1;
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_SECURITY);
    lose_b0_protection_on_alloc=0;b0_authenticated=1;
    const uint64_t original=clock_us;
    allocation_move=100001;
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_STALE);
    allocation_move=0;clock_us=original;
    assert(!memcmp(&out,&canary,sizeof(out)) && send_count==1 && freed==2);

    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_OK);
    uint8_t expected[WS63_VENDOR_B2_BYTES]={0xb2,0,33,1,1,0};
    put32(expected+6,(parent_tick+1640u)&AUDIO_RADIO_MASK);
    memcpy(expected+11,map,sizeof(map));
    assert(last_length==WS63_VENDOR_B2_BYTES && !memcmp(packet,expected,sizeof(expected)) &&
        !memcmp(out.packet,expected,sizeof(expected)) && out.token.serial==b0.serial+1 &&
        out.token.procedure==b0.procedure+1 && out.reference==1 && out.map_revision==1 &&
        out.end_tick==1587);
    ws63_open_map_status hold;
    assert(ws63_native_llcp_open_map_read(1,3,&hold)==AUDIO_OK && hold.held && hold.serial==out.token.serial);
    assert(ws63_native_llcp_open_map_release(1,&out.token)==AUDIO_E_BUSY);
    packet[35]^=1;
    assert(!ws63_native_llcp_ack(env[0],1,packet,WS63_VENDOR_B2_BYTES));
    packet[35]^=1;
    assert(ws63_native_llcp_ack(env[0],1,packet,WS63_VENDOR_B2_BYTES));
    assert(ws63_native_llcp_poll()==AUDIO_OK && acks==2 && deliveries[1].opcode==0xb2);
    assert(ws63_native_llcp_release_owned(1,&out.token)==AUDIO_OK);
    assert(ws63_native_llcp_open_map_release(1,&out.token)==AUDIO_E_BUSY);
    clock_us+=210000;
    put32(event,out.end_tick-1u);put16(event+8,11);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    assert(ws63_native_llcp_open_map_release(1,&out.token)==AUDIO_E_BUSY);
    clock_us+=10000;
    put32(event,out.end_tick);put16(event+8,12);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    assert(ws63_native_llcp_open_map_release(1,&out.token)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_b2_send(1,&b0,20,deadline,&out)==AUDIO_E_STALE);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
}
#endif
#endif
static void map_rx_journal(void)
{
    const ws63_map_rx_history *journal=ws63_test_map_rx_history(1);
    uint8_t p[WS63_MAP_IND_BYTES]={WS63_MAP_IND,0,WS63_MAP_IND_BYTES-3,0xff};
    p[13]=42;
    unsigned previous=fallback;
    ws63_native_llcp_map_rx_action(2,env[0],lm[1],p);
    feed(0,p,sizeof(p));
    feed(1,p,sizeof(p)-1);
    p[16]=0x80;feed(1,p,sizeof(p));p[16]=0;
    assert(journal->sequence==0 && fallback==previous+3);
    feed(1,p,sizeof(p));
    assert(journal->sequence==2 && journal->records[0].stage==WS63_MAP_RX_INGRESS &&
        journal->records[0].instant==42 && journal->records[0].map[0]==0xff &&
        journal->records[0].acb==2 && journal->records[0].generation==2);
    unsigned key=osal_irq_lock();
    ws63_native_llcp_map_rx_action(2,env[1],lm[1],p);
    osal_irq_restore(key);
    p[3]=0xfe;
    assert(journal->sequence==4 && journal->records[1].ordinal==2 &&
        journal->records[1].stage==WS63_MAP_RX_ACTION && journal->records[1].map[0]==0xff);
    for(unsigned n=0;n<WS63_MAP_RX_RECORDS;n++)feed(1,p,sizeof(p));
    assert(journal->sequence==2*(2+WS63_MAP_RX_RECORDS) &&
        journal->records[1].ordinal==2+WS63_MAP_RX_RECORDS && journal->records[1].map[0]==0xfe);
    assert(ws63_test_map_rx_history(0)->sequence==0);
    fallback=previous;
}
static void acb_rx_batches(void)
{
    const ws63_acb_rx_batches *observed=ws63_test_acb_rx_batches(1);
    evt_task_gle_acb_recv_data_isr(env[0],1);
    evt_task_gle_acb_recv_data_isr(env[1],0);
    assert(!observed->sequence && rx_batches_called==2);
    put16(env[1]+116,42);
    put16(env[1]+136,65535);put16(env[1]+138,10);put16(env[1]+142,20);
    irq=1;
    evt_task_gle_acb_recv_data_isr(env[1],3);
    assert(observed->sequence==2 && observed->generation==2 && observed->event==42 &&
           observed->acb==2 && observed->batches==1 && observed->descriptors==3 &&
           observed->clean==1 && observed->early==1 && observed->error==1 && !observed->unclassified);
    put16(env[1]+136,65535);put16(env[1]+138,10);put16(env[1]+142,20);
    rx_unclassified=1;
    evt_task_gle_acb_recv_data_isr(env[1],3);
    irq=0;
    assert(observed->sequence==4 && observed->batches==2 && observed->descriptors==6 &&
           observed->clean==1 && observed->early==1 && observed->error==1 && observed->unclassified==3 &&
           observed->last_descriptors==3 && observed->last_clean==1 && observed->last_early==1 &&
           !observed->last_error && rx_batches_called==4);
}
static audio_iob_wire value(void)
{
    audio_iob_wire v={0};v.slot=4;v.first_sdu=v.second_sdu=320;
    v.first_max_time=v.second_max_time=1;v.first_new_packets=v.second_new_packets=1;
    v.first_flush=v.second_flush=1;v.first_period_us=v.second_period_us=10000;
    v.group_interval=80;v.event_interval=80;v.events=1;return v;
}
static void references(void)
{
    audio_radio_reference r,untouched;memset(&untouched,0x5a,sizeof(untouched));r=untouched;
    assert(ws63_native_llcp_reference(1,1,&r)==AUDIO_E_BUSY && !memcmp(&r,&untouched,sizeof(r)));
    env[1][103]=1; /* Initial native predicted ready is NOT observed sync. */
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_BUSY);
    uint8_t event[12]={0};put32(event,100);put16(event+8,10);put16(env[0]+128,11);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    assert(native_sync_calls==1 && !callbacks);
    assert(ws63_native_llcp_reference(1,1,&r)==AUDIO_OK);
    assert(r.sequence==1 && r.remote_tick==100 && r.local_tick==100 && !r.local_fine_us && r.observed_us==1000);
    clock_us=2000;irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    assert(ws63_native_llcp_reference(1,1,&r)==AUDIO_OK && r.sequence==1 && r.observed_us==1000);
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_BUSY); /* Native did not acquire. */
    sync_update=1;sync_remote=AUDIO_RADIO_MASK-3;sync_local=500;sync_fine=124;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_OK && r.sequence==1 && r.event_count==10);
    assert(r.remote_tick==AUDIO_RADIO_MASK-3 && r.local_tick==500 && r.local_fine_us==124);
    audio_radio_instant target;
    assert(audio_radio_project(&r,2,clock_us,4,2,&target)==AUDIO_OK && target.coarse==509 && target.fine_us==1);
    clock_us+=100000;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_OK);++clock_us;
    r=untouched;assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE && !memcmp(&r,&untouched,sizeof(r)));
    /* Stale/duplicate native calls cannot keep an association fresh. */
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE);
    put16(event+8,11);sync_update=1;sync_remote=76;sync_local=580;sync_fine=125;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE); /* malformed fine */
    put16(event+8,12);sync_update=1;sync_remote=156;sync_local=660;sync_fine=3;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_OK && r.sequence==2 && r.event_count==12);
    env[1][103]=0;assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE);env[1][103]=1;
    put32(env[1]+84,160);assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE);put32(env[1]+84,80);
    assert(ws63_native_llcp_reference(2,1,&r)==AUDIO_E_STALE);
    tid=16;assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_CONTEXT);irq=0;
    uint64_t saved=clock_us;clock_us=0;assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE);clock_us=saved;
    /* Native16-bit event wrap must not freeze observation sequence. */
    put16(event+8,65535);sync_update=1;sync_remote=300;sync_local=800;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;
    put16(event+8,0);sync_remote=380;sync_local=880;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_OK && r.sequence==4 && r.event_count==0);
    /* A malformed new observation invalidates even a still-fresh old pair. */
    put16(event+8,1);sync_update=1;sync_local=960;sync_remote=460;sync_fine=125;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE);
    put16(event+8,2);sync_update=1;sync_local=1040;sync_remote=540;sync_fine=4;clock_us=0;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_E_STALE);
    clock_us=saved;put16(event+8,3);sync_update=1;sync_local=1120;sync_remote=620;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_OK && r.sequence==5);
}
static void parents(void)
{
    ws63_iob_parent p,bad,sentinel;memset(&sentinel,0xa5,sizeof(sentinel));
    assert(ws63_native_llcp_parent(2,2,&p)==AUDIO_OK);
    assert(p.acb==2 && p.reference.sequence==5 && p.reference.role==1 &&
           p.timeout_native==500 && p.duration_88_ticks==4 && p.duration_92_ticks==8 && p.address_type==1);
    assert(!memcmp(p.peer,peer[1],6) && !memcmp(p.llcp_map,wire_map,10) && !memcmp(p.sed_map,hardware_map,10));
    audio_radio_reference r;
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_OK && r.sequence==5);
    /* Unchanged old fields, including after a completion has been posted,
     * must not admit a new IOB while the Controller procedure still exists. */
    param_pending[0]=1;
    assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_OK); /* other parent isolated */
    param_pending[1]=1;bad=sentinel;
    assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);
    assert(!memcmp(&bad,&sentinel,sizeof(bad)));
    audio_radio_reference saved=r;
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_BUSY);
    assert(!memcmp(&r,&saved,sizeof(r)));
    unsigned lookups=param_lookups;
    present[1]=0;
    assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);
    assert(param_lookups==lookups); /* absent parent is NOT an idle procedure */
    present[1]=1;
    assert(ws63_native_llcp_parent(2,1,&bad)==AUDIO_E_STALE);
    assert(param_lookups==lookups); /* do not read a different generation */
    param_pending[0]=param_pending[1]=0;
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_OK);
    map_pending=1;ws63_iob_parent updating;
    assert(ws63_native_llcp_parent(2,2,&updating)==AUDIO_OK && updating.map_pending==1);
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_STALE);map_pending=0;
    ws63_test_em[196*2+5]=0x0f;
    assert(ws63_native_llcp_parent(2,2,&updating)==AUDIO_OK && updating.protection==0x0f00);
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_STALE);ws63_test_em[196*2+5]=0;
    unsigned conversions=converter_calls;
    tid=16;bad=sentinel;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_CONTEXT);irq=0;
    assert(!memcmp(&bad,&sentinel,sizeof(bad)) && conversions==converter_calls);
    lm_replaced=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);lm_replaced=0;
    lm[1][69]^=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);lm[1][69]^=1;
    host[1][12]^=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);host[1][12]^=1;
    lm[1][52]=0;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);lm[1][52]=1;
    for(unsigned off=53;off<=54;off++) {
        env[1][off]=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_UNSUPPORTED);env[1][off]=0;
    }
    env[1][59]=2;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_UNSUPPORTED);env[1][59]=1;
    put16(lm[1]+56,160);assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);put16(lm[1]+56,80);
    put32(env[1]+92,81);assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);put32(env[1]+92,8);
    put32(env[1]+88,0);assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);put32(env[1]+88,4);
    put16(env[1]+70,0);assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);put16(env[1]+70,500);
    /* A pending map update is never inherited until both representations agree. */
    lm[1][95]^=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);lm[1][95]^=1;
    const unsigned offsets[5]={28,30,32,138,140};
    for(unsigned n=0;n<5;n++) {
        unsigned offset=392+offsets[n];ws63_test_em[offset]^=1;
        assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_BUSY);ws63_test_em[offset]^=1;
    }
    g_em_size=392+195;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);g_em_size=sizeof(ws63_test_em);
    g_em_comm_sed_offset=1;assert(ws63_native_llcp_parent(2,2,&bad)==AUDIO_E_STATE);g_em_comm_sed_offset=0;
    assert(!memcmp(&bad,&sentinel,sizeof(bad)));
    audio_radio_reference before;memset(&before,0x5a,sizeof(before));r=before;
    put16(env[1]+70,501);assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_STALE);put16(env[1]+70,500);
    put32(env[1]+92,9);assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_STALE);put32(env[1]+92,8);
    lm[1][68]=0;assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_STALE);lm[1][68]=1;
    assert(!memcmp(&r,&before,sizeof(r)));
    /* Refresh reference without changing configuration: validation returns the
     * new actual pair rather than prolonging the old snapshot's timestamp. */
    uint8_t event[12]={0};put16(event+8,4);sync_update=1;sync_local+=80;sync_remote+=80;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_OK && r.sequence==6);
    uint64_t saved_clock=clock_us;clock_us+=100001;
    assert(ws63_native_llcp_parent_validate(&p,&r)==AUDIO_E_STALE);clock_us=saved_clock;
    assert(ws63_native_llcp_parent(2,1,&bad)==AUDIO_E_STALE);
}
static void task_clock_rejected(uint16_t acb,uint32_t gen,audio_result expected)
{
    ws63_radio_task_sample s,saved;memset(&s,0xa5,sizeof(s));saved=s;
    assert(ws63_native_llcp_task_clock(acb,gen,&s)==expected && !memcmp(&s,&saved,sizeof(s)));
}
static void task_clocks(void)
{
    ws63_radio_task_sample s;uint64_t saved_us=clock_us;
    unsigned previous=radio_reads;
    assert(ws63_native_llcp_task_clock(2,2,NULL)==AUDIO_E_ARGUMENT);
    task_clock_rejected(2,0,AUDIO_E_ARGUMENT);
    irq=1;task_clock_rejected(2,2,AUDIO_E_CONTEXT);irq=0;
    tid=99;task_clock_rejected(2,2,AUDIO_E_CONTEXT);tid=15;
    task_clock_rejected(2,1,AUDIO_E_STALE);task_clock_rejected(9,2,AUDIO_E_STATE);
    present[1]=0;task_clock_rejected(2,2,AUDIO_E_STATE);present[1]=1;
    env[1][103]=0;task_clock_rejected(2,2,AUDIO_E_STALE);env[1][103]=1;
    clock_us=0;task_clock_rejected(2,2,AUDIO_E_STALE);clock_us=saved_us;
    assert(radio_reads==previous); /* never latch idle/stale/foreign bindings */
    radio_tick=1140;radio_wait=2;latch_move=7;
    assert(ws63_native_llcp_task_clock(2,2,&s)==AUDIO_OK);
    assert(s.reference.generation==2 && s.reference.sequence==6 && s.local_tick==1140 &&
        s.remote.coarse==639 && s.remote.fine_us==121 && s.before_us==saved_us && s.after_us==saved_us+7);
    assert(radio_reads==previous+4 && radio_writes==1 && !locks);
    /* Zero radio tick and the30bit wrap are valid; TCXO zero is not. */
    radio_tick=0;radio_wait=0;latch_move=0;
    assert(ws63_native_llcp_task_clock(2,2,&s)==AUDIO_OK && !s.local_tick &&
        s.remote.coarse==AUDIO_RADIO_MASK-500 && s.remote.fine_us==121);
    radio_tick=0x40000000u|1140u; /* result bit30 is not part of coarse time */
    assert(ws63_native_llcp_task_clock(2,2,&s)==AUDIO_OK && s.local_tick==1140);
    radio_tick=1140;radio_busy=1;previous=radio_reads;unsigned writes=radio_writes;
    task_clock_rejected(2,2,AUDIO_E_BUSY);assert(radio_reads==previous+1 && radio_writes==writes);radio_busy=0;
    radio_wait=256;previous=radio_reads;
    task_clock_rejected(2,2,AUDIO_E_TIMEOUT);assert(radio_reads==previous+257);radio_requested=radio_wait=0;
    latch_move=1000;assert(ws63_native_llcp_task_clock(2,2,&s)==AUDIO_OK && s.after_us-s.before_us==1000);
    latch_move=1001;task_clock_rejected(2,2,AUDIO_E_TIMEOUT);
    latch_move=-1;task_clock_rejected(2,2,AUDIO_E_STALE);
    latch_move=2;clock_us=saved_us+99999;
    task_clock_rejected(2,2,AUDIO_E_STALE); /* reference expires DURING capture */
    latch_move=0;clock_us=saved_us+100001;previous=radio_reads;
    task_clock_rejected(2,2,AUDIO_E_STALE);assert(previous==radio_reads);clock_us=saved_us;
    radio_tick=1140;
    task_clock_rejected(1,1,AUDIO_E_STALE); /* G's earlier reference also ages */
    uint8_t event[12]={0};put32(event,1100);put16(event+8,11);put16(env[0]+128,12);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    assert(ws63_native_llcp_task_clock(1,1,&s)==AUDIO_OK && s.reference.role==0 &&
        s.remote.coarse==1140 && !s.remote.fine_us);
}
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
static void controller_clocks(void)
{
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    ws63_gle_irq_clock empty,empty_saved;memset(&empty,0x5a,sizeof(empty));empty_saved=empty;
    irq=1;assert(ws63_native_llcp_irq_clock_read(&empty)==AUDIO_E_BUSY && !memcmp(&empty,&empty_saved,sizeof(empty)));irq=0;
#endif
    audio_radio_task_sample out,saved;ws63_controller_clock_trace t,unchanged;
    memset(&out,0xa5,sizeof(out));saved=out;memset(&t,0x5a,sizeof(t));unchanged=t;
    assert(ws63_native_llcp_controller_clock(2,2,&out,NULL)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_controller_clock(2,1,&out,&t)==AUDIO_E_STALE);
    assert(!memcmp(&t,&unchanged,sizeof(t)) && !memcmp(&out,&saved,sizeof(out)));
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY && t.reason==WS63_CC_EMPTY);
    unsigned reads=radio_reads,writes=radio_writes,clocks=tcxo_reads;
    /* Unclaimed callers, including the exact PC outside ISR, still perform
     * exactly one original call with no extra TCXO reads or publication. */
    clock_caller=0;original_clock_tick=1140;
    assert(__wrap_dts_gle_read_cur_clock()==1140 && original_clock_calls==1 && tcxo_reads==clocks);
    clock_caller=(uintptr_t)gle_isr+WS63_CONTROLLER_CLOCK_RETURN_OFFSET;
    assert(__wrap_dts_gle_read_cur_clock()==1140 && original_clock_calls==2 && tcxo_reads==clocks);
    clock_caller-=2;irq=1;
    assert(__wrap_dts_gle_read_cur_clock()==1140 && original_clock_calls==3 && tcxo_reads==clocks);
    clock_caller+=2;original_clock_move=3;
    assert(__wrap_dts_gle_read_cur_clock()==1140 && original_clock_calls==4 && tcxo_reads==clocks+2);irq=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_OK && t.valid && !t.reason &&
        t.sequence==1 && t.seen==1 && t.stored==1 && !t.invalid && t.reference_sequence==t.current_reference &&
        out.reference.generation==2 && out.local_tick==1140 && out.after_us-out.before_us==3);
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    ws63_gle_irq_clock entry,canary;
    memset(&entry,0x5a,sizeof(entry));canary=entry;
    assert(ws63_native_llcp_irq_clock_read(&entry)==AUDIO_E_CONTEXT && !memcmp(&entry,&canary,sizeof(entry)));
    irq=1;assert(ws63_native_llcp_irq_clock_read(&entry)==AUDIO_OK);irq=0;
    assert(entry.sequence==1 && entry.coarse==1140 && entry.before_us==out.before_us && entry.after_us==out.after_us);
    assert(original_clock_calls==4 && tcxo_reads==clocks+3); /* Getter performed no clock reads. */
#endif
    uint64_t captured=out.after_us;original_clock_move=0;clock_us=captured+15000;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_OK);saved=out;
    ++clock_us;assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_STALE &&
        t.reason==WS63_CC_AGE && !t.valid && !memcmp(&out,&saved,sizeof(out)));
    clock_us=captured-1;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_STALE && t.reason==WS63_CC_AGE);
    clock_us=captured;
    /* A new native association makes the old cache ineligible even within its
     * age limit. Only a subsequent actual native clock call can refresh it. */
    uint8_t event[12]={0};put16(event+8,18);put32(event,1200);
    sync_update=1;sync_local=1200;sync_remote=700;sync_fine=4;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_STALE && t.reason==WS63_CC_REFERENCE);
    original_clock_tick=0;irq=1;assert(!__wrap_dts_gle_read_cur_clock());irq=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_OK && !out.local_tick && t.sequence==2);
    saved=out;
    /* Invalid newly observed pairs invalidate old data; no silent reuse. */
    const uint64_t before=clock_us;
    irq=1;ws63_native_llcp_clock_observed(10,0,before);irq=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY && t.reason==WS63_CC_PAIR);
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    assert(!t.valid && !t.before_us && !t.after_us && !t.local_tick &&
        t.rejected.condition==WS63_PAIR_ZERO_BEFORE && !t.rejected.before_us &&
        t.rejected.after_us==before && t.rejected.coarse==10 && t.rejected.seen==t.seen &&
        t.rejected.sequence==t.sequence && !memcmp(&out,&saved,sizeof(out)));
#endif
    irq=1;ws63_native_llcp_clock_observed(10,before,before-1);irq=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    assert(t.rejected.condition==WS63_PAIR_REVERSED && t.rejected.before_us==before &&
        t.rejected.after_us==before-1 && t.rejected.seen==t.seen && t.rejected.sequence==t.sequence);
#endif
    irq=1;ws63_native_llcp_clock_observed(10,before,before+1001);irq=0;
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    irq=1;assert(ws63_native_llcp_irq_clock_read(&entry)==AUDIO_OK && entry.after_us-entry.before_us==1001 && entry.coarse==10);irq=0;
#endif
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    assert(t.rejected.condition==WS63_PAIR_SPAN && t.rejected.before_us==before &&
        t.rejected.after_us==before+1001 && t.rejected.coarse==10 && !t.valid);
#endif
    irq=1;ws63_native_llcp_clock_observed(AUDIO_RADIO_MASK+1,before,before);irq=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY && t.invalid==4 &&
        !memcmp(&out,&saved,sizeof(out)));
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    assert(t.rejected.condition==WS63_PAIR_COARSE && t.rejected.coarse==AUDIO_RADIO_MASK+1 &&
        t.rejected.before_us==before && t.rejected.after_us==before && t.rejected.seen==t.seen);
#endif
    clock_us=before+1000;irq=1;ws63_native_llcp_clock_observed(AUDIO_RADIO_MASK,before,clock_us);irq=0;
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_OK && out.local_tick==AUDIO_RADIO_MASK);
#ifdef WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK
    assert(!t.rejected.condition && !t.rejected.before_us && !t.rejected.after_us && !t.rejected.coarse);
#endif
    put32(env[1]+84,160);
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_STALE && t.reason==WS63_CC_REFERENCE);
    put32(env[1]+84,80);
    /* Task misuse does not publish/invalidate any slot; no radio access. */
    ws63_native_llcp_clock_observed(10,clock_us,clock_us);
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_OK);
    assert(radio_reads==reads && radio_writes==writes);
    /* Refresh T for the following independent map tests; leave original native
     * observation counters/expected sequences to those tests. */
}
#endif
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
static void retained_observe(uint32_t tick,uint64_t before,uint64_t after)
{
    clock_us=after;irq=1;ws63_native_llcp_clock_observed(tick,before,after);irq=0;
}
/* Successful reads project remote again. Check all sample values, not
 * unspecified struct padding. A failed read must preserve every output byte. */
static int same_retained_sample(const audio_radio_task_sample *x,const audio_radio_task_sample *y)
{
    const audio_radio_reference *a=&x->reference,*b=&y->reference;
    return a->generation==b->generation && a->sequence==b->sequence &&
        a->remote_tick==b->remote_tick && a->local_tick==b->local_tick &&
        a->interval_ticks==b->interval_ticks && a->local_fine_us==b->local_fine_us &&
        a->event_count==b->event_count && a->role==b->role && a->observed_us==b->observed_us &&
        x->remote.coarse==y->remote.coarse && x->remote.fine_us==y->remote.fine_us &&
        x->local_tick==y->local_tick && x->before_us==y->before_us && x->after_us==y->after_us;
}
static void retained_controller_clocks(void)
{
    uint64_t start=clock_us;audio_radio_task_sample out,saved;
    ws63_controller_clock_trace t;unsigned reads=radio_reads,writes=radio_writes;
    for(unsigned wrapped=0;wrapped<2;wrapped++) {
        uint64_t base=start+100u;uint32_t tick=wrapped?AUDIO_RADIO_MASK-4u:100u;
        retained_observe(tick,base,base+3u);
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK && !t.retained_after_span);
        memcpy(&saved,&out,sizeof(saved));
        retained_observe((tick+16u)&AUDIO_RADIO_MASK,base+1000u,base+3000u);
        assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY &&
            t.reason==WS63_CC_PAIR && t.rejected.condition==WS63_PAIR_SPAN &&
            !t.valid && !t.retained_after_span && !t.retained_consistent && !memcmp(&out,&saved,sizeof(out)));
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK && t.retained_after_span &&
            t.retained_consistent && t.valid && t.reference_sequence==t.current_reference &&
            t.rejected.condition==WS63_PAIR_SPAN && same_retained_sample(&out,&saved));
        /* A second wide capture must not replace the good bracket or reset
         * its age. Quantized coarse wrap is handled in the same30bit domain. */
        retained_observe((tick+32u)&AUDIO_RADIO_MASK,base+4000u,base+6000u);
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK &&
            t.retained_after_span && t.retained_consistent && same_retained_sample(&out,&saved));
        clock_us=saved.after_us+15000u;
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK &&
            same_retained_sample(&out,&saved));
        memcpy(&saved,&out,sizeof(saved));
        ++clock_us;
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_STALE && t.reason==WS63_CC_AGE && !t.valid &&
            !memcmp(&out,&saved,sizeof(out)));
        start+=16000u;
    }
    /* Reversed coarse time, an excessive jump, or a wide pair whose TCXO
     * interval cannot overlap the coarse delta never rescue the old object. */
    const uint32_t bad_ticks[]={99u,2000u,100u};
    for(unsigned n=0;n<3;n++) {
        retained_observe(100,start,start+3u);assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK);memcpy(&saved,&out,sizeof(saved));
        retained_observe(bad_ticks[n],start+1000u,start+3000u);
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY &&
            t.reason==WS63_CC_PAIR && t.retained_after_span && !t.retained_consistent &&
            !t.before_us && !t.after_us && !memcmp(&out,&saved,sizeof(out)));
    }
    retained_observe(100,start,start+3u);assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK);memcpy(&saved,&out,sizeof(saved));
    retained_observe(116,start+1000u,start+3000u);
    put32(env[1]+84,160);
    assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_STALE && t.reason==WS63_CC_REFERENCE &&
        t.retained_consistent && !memcmp(&out,&saved,sizeof(out)));put32(env[1]+84,80);
    /* The actual native reference update invalidates eligibility even though
     * the previous pair is fresh and its coarse/TCXO continuity is plausible. */
    uint8_t event[12]={0};put16(event+8,19);put32(event,1200);
    sync_update=1;sync_local=1200;sync_remote=700;sync_fine=4;
    irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_STALE && t.reason==WS63_CC_REFERENCE);
    for(unsigned n=0;n<3;n++) {
        retained_observe(100,start+3000u,start+3003u);
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK);memcpy(&saved,&out,sizeof(saved));
        if(n==0)retained_observe(116,0,start+6000u);
        if(n==1)retained_observe(116,start+4000u,start+3999u);
        if(n==2)retained_observe(AUDIO_RADIO_MASK+1u,start+4000u,start+6000u);
        assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_BUSY && !t.retained_after_span &&
            !memcmp(&out,&saved,sizeof(out)));
    }
    retained_observe(100,start+6000u,start+6003u);
    assert(ws63_native_llcp_controller_clock(2,2,&out,&t)==AUDIO_OK && t.valid);
    assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK && !t.retained_after_span);
    retained_observe(108,start+6100u,start+7101u);memcpy(&saved,&out,sizeof(saved));
    assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_OK && t.retained_after_span &&
        same_retained_sample(&out,&saved));
    memcpy(&saved,&out,sizeof(saved));
    ws63_controller_clock_trace trace_saved;memcpy(&trace_saved,&t,sizeof(t));
    tid=99;assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_CONTEXT);tid=15;
    assert(!memcmp(&t,&trace_saved,sizeof(t)) && !memcmp(&out,&saved,sizeof(out)));
    irq=1;assert(ws63_native_llcp_rx_controller_clock(2,2,&out,&t)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_llcp_rx_controller_clock(2,1,&out,&t)==AUDIO_E_STALE);
    assert(!memcmp(&t,&trace_saved,sizeof(t)) && radio_reads==reads && radio_writes==writes);
    /* Keep the fixture's actual time after the new reference publication;
     * rewinding it would make the following independent event tests stale. */
    clock_us=start+7101u;
}
#endif
#if (defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
static void clock_failure_captures(void)
{
    ws63_radio_task_sample s,saved;ws63_task_clock_capture c,unchanged;
    memset(&s,0xa5,sizeof(s));saved=s;memset(&c,0xa5,sizeof(c));unchanged=c;
    uint64_t saved_us=clock_us;unsigned reads=radio_reads,writes=radio_writes;
    tid=99;assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_llcp_task_clock_observed(2,0,&s,&c)==AUDIO_E_ARGUMENT);
    assert(radio_reads==reads && radio_writes==writes && !memcmp(&c,&unchanged,sizeof(c)) && !memcmp(&s,&saved,sizeof(s)));
    radio_tick=1140;radio_wait=255;latch_move=3;
    unsigned clocks=tcxo_reads;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_OK && tcxo_reads==clocks+2);
    assert(c.valid && c.phase==WS63_CLOCK_COMPLETE && c.result==AUDIO_OK && c.time_valid && !c.span_over &&
        c.before_us==saved_us && c.after_us==saved_us+3 && c.reference_sequence==6 &&
        c.latch.valid && c.latch.requested && c.latch.polls==256 && c.latch.initial==1140 && c.latch.last==1140);
    saved=s;reads=radio_reads;writes=radio_writes;clocks=tcxo_reads;
    radio_wait=256;latch_move=0;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_TIMEOUT && tcxo_reads==clocks+2);
    assert(!memcmp(&s,&saved,sizeof(s)) && radio_reads==reads+257 && radio_writes==writes+1 &&
        c.phase==WS63_CLOCK_LATCH && c.result==AUDIO_E_TIMEOUT && c.latch.polls==256 &&
        c.latch.requested && c.latch.initial==1140 && c.latch.last==0x80000000u && c.time_valid && !c.span_over);
    radio_requested=radio_wait=0;radio_busy=1;reads=radio_reads;writes=radio_writes;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_BUSY && radio_reads==reads+1 && radio_writes==writes);
    assert(c.phase==WS63_CLOCK_LATCH && c.latch.valid && !c.latch.requested && !c.latch.polls &&
        c.latch.initial==0x80000000u && c.latch.last==c.latch.initial && !memcmp(&s,&saved,sizeof(s)));
    radio_busy=0;radio_wait=256;latch_move=1001;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_TIMEOUT && c.phase==WS63_CLOCK_LATCH &&
        c.latch.polls==256 && c.span_over && c.time_valid); /* preserve both facts */
    radio_requested=radio_wait=0;latch_move=1001;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_TIMEOUT && c.phase==WS63_CLOCK_SPAN &&
        c.time_valid && c.span_over && c.latch.polls==1 && !memcmp(&s,&saved,sizeof(s)));
    latch_move=-1;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_STALE && c.phase==WS63_CLOCK_SPAN &&
        !c.time_valid && !c.span_over && c.after_us<c.before_us);
    latch_move=0;radio_tick=20000;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_ARGUMENT && c.phase==WS63_CLOCK_PROJECT &&
        c.time_valid && c.latch.valid && c.latch.polls==1 && !memcmp(&s,&saved,sizeof(s)));
    clock_us=saved_us+100001;reads=radio_reads;
    assert(ws63_native_llcp_task_clock_observed(2,2,&s,&c)==AUDIO_E_STALE && c.phase==WS63_CLOCK_REFERENCE &&
        c.valid && c.time_valid && !c.reference_sequence && !c.latch.valid && radio_reads==reads);
    /* NULL capture uses the legacy clock-call count/ownership contract. */
    clock_us=saved_us;radio_tick=1140;radio_wait=256;clocks=tcxo_reads;
    assert(ws63_native_llcp_task_clock(2,2,&s)==AUDIO_E_TIMEOUT && tcxo_reads==clocks+1);
    radio_requested=radio_wait=0;
}
#endif
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
#ifdef WS63_AUDIO_PCM_RX_CLOCK_BUDGET
#define test_clock_budgeted ws63_native_llcp_task_clock_rx_budgeted
#else
#define test_clock_budgeted ws63_native_llcp_task_clock_budgeted
#endif
static void clock_deadline_policy(void)
{
    uint64_t saved_us=clock_us;ws63_radio_task_sample out,saved;
    ws63_task_clock_capture c;memset(&out,0xa5,sizeof(out));saved=out;
    unsigned reads=radio_reads,writes=radio_writes;
    tid=99;assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_E_CONTEXT);irq=0;
    assert(test_clock_budgeted(2,2,&out,NULL)==AUDIO_E_ARGUMENT);
    assert(reads==radio_reads && writes==radio_writes && !memcmp(&out,&saved,sizeof(out)));
    radio_tick=1140;radio_wait=256;latch_move=70;
    assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_OK);
    assert(radio_writes==writes+1 && radio_reads==reads+259 && c.phase==WS63_CLOCK_COMPLETE &&
        c.latch.polls==257 && !(c.latch.last&0x80000000u) && c.continuation.valid &&
        c.continuation.stop==WS63_CLOCK_CONTINUE_COMPLETE && c.continuation.checks==1 &&
        c.continuation.busy_at_256==0x80000000u && c.after_us-c.before_us==70);
    readout_override=1;readout_tick=1177;radio_tick=1140;radio_wait=256;clock_us=saved_us;
    assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_OK && out.local_tick==1177 &&
        c.continuation.ready_word==1140 && c.latch.last==1177 && c.continuation.final_reads==1);
    saved=out;readout_tick=0x80000499u;radio_tick=1140;radio_wait=256;clock_us=saved_us;
    assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_E_BUSY && !memcmp(&out,&saved,sizeof(out)) &&
        c.phase==WS63_CLOCK_LATCH && c.continuation.stop==WS63_CLOCK_CONTINUE_READOUT_BUSY);
    readout_override=0;radio_tick=1140;
    saved=out;clock_us=saved_us;radio_wait=256;latch_move=1000;reads=radio_reads;writes=radio_writes;
    assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_E_TIMEOUT &&
        c.phase==WS63_CLOCK_LATCH && c.continuation.stop==WS63_CLOCK_CONTINUE_TIME &&
        c.latch.polls==256 && c.continuation.checks==1 && radio_reads==reads+257 && radio_writes==writes+1);
    assert(!memcmp(&out,&saved,sizeof(out)));radio_requested=0;
    /* A completion reached before the guard can still exceed the final bracket.
     * Never publish a coarse sample merely because its request eventually cleared. */
    clock_us=saved_us;radio_wait=256;latch_move=999;completion_move=2;
    assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_E_TIMEOUT &&
        c.phase==WS63_CLOCK_SPAN && c.continuation.stop==WS63_CLOCK_CONTINUE_COMPLETE && c.span_over);
    assert(!memcmp(&out,&saved,sizeof(out)));completion_move=0;
    clock_us=saved_us+99999;radio_wait=256;latch_move=2;
    assert(test_clock_budgeted(2,2,&out,&c)==AUDIO_E_STALE &&
        c.phase==WS63_CLOCK_PROJECT && c.continuation.stop==WS63_CLOCK_CONTINUE_COMPLETE);
    assert(!memcmp(&out,&saved,sizeof(out)));
    /* Ordinary task capture still ends at256, even in the policy-enabled build. */
    clock_us=saved_us;radio_wait=256;latch_move=0;reads=radio_reads;
    assert(ws63_native_llcp_task_clock_observed(2,2,&out,&c)==AUDIO_E_TIMEOUT &&
        c.latch.polls==256 && !c.continuation.valid && radio_reads==reads+257);radio_requested=0;
    /* Direct continuation boundaries do not issue ANY new request. */
    ws63_clock_latch_capture initial={1140,0x80000000u,256,1,1},latch;
    ws63_clock_continuation detail;uint32_t tick=0xa5a5a5a5u;
    unsigned key=osal_irq_lock();clock_us=saved_us+999;radio_requested=1;radio_wait=0;
    latch=initial;writes=radio_writes;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_OK && tick==1140 &&
        latch.polls==257 && detail.checks==1 && detail.stop==WS63_CLOCK_CONTINUE_COMPLETE && radio_writes==writes);
    tick=0xa5a5a5a5u;clock_us=saved_us+1000;radio_requested=1;latch=initial;reads=radio_reads;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_E_TIMEOUT &&
        tick==0xa5a5a5a5u && radio_reads==reads && latch.polls==256 && detail.stop==WS63_CLOCK_CONTINUE_TIME);
    clock_us=saved_us;radio_wait=10000;latch=initial;reads=radio_reads;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_E_TIMEOUT &&
        detail.stop==WS63_CLOCK_CONTINUE_LIMIT && latch.polls==4096 && detail.checks==3840 &&
        radio_reads==reads+3840 && tick==0xa5a5a5a5u);
    radio_wait=3839;latch=initial;radio_requested=1;reads=radio_reads;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_OK &&
        detail.stop==WS63_CLOCK_CONTINUE_COMPLETE && latch.polls==4096 && detail.checks==3840 && radio_reads==reads+3841);
    assert(detail.ready_word==1140 && detail.final_reads==1);
    tick=0xa5a5a5a5u;radio_requested=1;radio_wait=0;latch=initial;
    readout_override=1;readout_tick=1177;reads=radio_reads;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_OK && tick==1177 &&
        detail.ready_word==1140 && latch.last==1177 && detail.final_reads==1 && radio_reads==reads+2);
    radio_tick=1140;readout_tick=0x80000499u;tick=0xa5a5a5a5u;radio_requested=1;latch=initial;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_E_BUSY && tick==0xa5a5a5a5u &&
        detail.stop==WS63_CLOCK_CONTINUE_READOUT_BUSY && detail.ready_word==1140 && latch.last==readout_tick && detail.final_reads==1);
    radio_tick=1140;readout_override=0;
    tick=0xa5a5a5a5u;radio_requested=1;
    clock_us=0;latch=initial;reads=radio_reads;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_E_STALE &&
        detail.stop==WS63_CLOCK_CONTINUE_INVALID && detail.checks==1 && radio_reads==reads);
    clock_us=saved_us;
    radio_wait=1;latch=initial;clock_script[0]=saved_us+7;clock_script[1]=saved_us+6;
    clock_script_at=0;clock_script_used=2;reads=radio_reads;
    assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_E_STALE &&
        detail.stop==WS63_CLOCK_CONTINUE_INVALID && detail.checks==2 && radio_reads==reads+1);
    clock_script_used=clock_script_at=0;
    for(unsigned invalid=0;invalid<2;invalid++) {
        latch=initial;reads=radio_reads;
        assert(ws63_native_clock_continue(&tick,&latch,invalid?UINT64_MAX-999:0,&detail)==AUDIO_E_STALE &&
            detail.stop==WS63_CLOCK_CONTINUE_INVALID && !detail.checks && radio_reads==reads);
    }
    latch=initial;latch.polls=255;memset(&detail,0xa5,sizeof(detail));ws63_clock_continuation unchanged=detail;
    reads=radio_reads;assert(ws63_native_clock_continue(&tick,&latch,saved_us,&detail)==AUDIO_E_ARGUMENT &&
        !memcmp(&detail,&unchanged,sizeof(detail)) && radio_reads==reads && radio_writes==writes);
    osal_irq_restore(key);radio_requested=radio_wait=0;clock_us=saved_us;latch_move=0;
}
#endif
static void event_time_rejected(uint16_t acb,uint32_t generation,audio_radio_instant local,audio_result expected)
{
    ws63_radio_event_time out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    unsigned held=locks,cb_before=callbacks,alloc_before=allocated,conv_before=converter_calls;
    assert(ws63_native_llcp_event_time(acb,generation,local,&out)==expected);
    assert(!memcmp(&out,&canary,sizeof(out)) && locks==held && callbacks==cb_before &&
           allocated==alloc_before && converter_calls==conv_before);
}
static void event_times(void)
{
    /* G's previous reference is stale. A fresh real native event publishes it. */
    uint8_t event[12]={0};put32(event,1000);put16(event+8,12);put16(env[0]+128,13);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    audio_radio_reference r;assert(ws63_native_llcp_reference(2,2,&r)==AUDIO_OK);
    audio_radio_instant local={r.local_tick+10,(uint16_t)(r.local_fine_us-1)};
    ws63_radio_event_time out;
    unsigned cb_before=callbacks,alloc_before=allocated,conv_before=converter_calls;
    /* Non-Host thread and nested IRQ lock are allowed; Host lookup stub aborts
     * if called in IRQ. No native map converter or user callback is invoked. */
    tid=99;irq=1;unsigned key=osal_irq_lock();
    assert(ws63_native_llcp_event_time(2,2,local,&out)==AUDIO_OK &&
           out.remote.coarse==r.remote_tick+9 && out.remote.fine_us==124 &&
           out.reference_sequence==r.sequence && out.reference_age_us==clock_us-r.observed_us);
    assert(locks==key+1 && callbacks==cb_before && allocated==alloc_before && converter_calls==conv_before);
    audio_radio_instant g={1001,124};
    assert(ws63_native_llcp_event_time(1,1,g,&out)==AUDIO_OK && out.remote.coarse==1001 && out.remote.fine_us==124);
    event_time_rejected(2,1,local,AUDIO_E_STALE);
    event_time_rejected(3,2,local,AUDIO_E_STATE);
    event_time_rejected(2,0,local,AUDIO_E_ARGUMENT);
    audio_radio_instant invalid={AUDIO_RADIO_MASK+1,0};
    event_time_rejected(2,2,invalid,AUDIO_E_ARGUMENT);
    invalid=(audio_radio_instant){r.local_tick,125};event_time_rejected(2,2,invalid,AUDIO_E_ARGUMENT);
    assert(ws63_native_llcp_event_time(2,2,local,NULL)==AUDIO_E_ARGUMENT);
    lm_replaced=1;event_time_rejected(2,2,local,AUDIO_E_STATE);lm_replaced=0;
    present[1]=0;event_time_rejected(2,2,local,AUDIO_E_STATE);present[1]=1;
    env[1][46]=0;event_time_rejected(2,2,local,AUDIO_E_STATE);env[1][46]=1;
    env[1][103]=0;event_time_rejected(2,2,local,AUDIO_E_STALE);env[1][103]=1;
    put32(env[1]+84,160);event_time_rejected(2,2,local,AUDIO_E_STALE);put32(env[1]+84,80);
    uint64_t saved=clock_us;
    clock_us=r.observed_us+100000;
    assert(ws63_native_llcp_event_time(2,2,local,&out)==AUDIO_OK && out.reference_age_us==100000);
    ws63_event_map map={.revision=UINT32_MAX};
    ws63_event_map_reject reject={0};
    ++clock_us;event_time_rejected(2,2,local,AUDIO_E_STALE);
    assert(ws63_native_llcp_event_map(2,2,local,125,&map,&reject)==AUDIO_E_STALE &&
        reject.stage==WS63_MAP_REJECT_REFERENCE && reject.checked_us==clock_us &&
        reject.reference_us==r.observed_us && reject.reference_sequence==r.sequence &&
        reject.reference_interval==80 && reject.live_interval==80 && reject.t_reference_valid &&
        !reject.reference_invalid && !reject.remote_valid && map.revision==UINT32_MAX);
    clock_us=0;event_time_rejected(2,2,local,AUDIO_E_STALE);clock_us=saved;
    env[1][103]=0;
    assert(ws63_native_llcp_event_map(2,2,local,125,&map,&reject)==AUDIO_E_STALE &&
        reject.stage==WS63_MAP_REJECT_REFERENCE && !reject.t_reference_valid &&
        reject.checked_us==saved && reject.reference_us==r.observed_us && map.revision==UINT32_MAX);
    env[1][103]=1;
    audio_radio_instant beyond={(local.coarse+AUDIO_RADIO_PROJECTION_MAX_TICKS)&AUDIO_RADIO_MASK,local.fine_us};
    assert(ws63_native_llcp_event_map(2,2,beyond,125,&map,&reject)==AUDIO_E_ARGUMENT &&
        reject.stage==WS63_MAP_REJECT_PROJECTION && reject.checked_us==saved &&
        reject.reference_sequence==r.sequence && !reject.remote_valid && map.revision==UINT32_MAX);
    osal_irq_restore(key);irq=0;tid=15;
}
static void map_records(void)
{
    ws63_native_map_snapshot s,canary;memset(&canary,0xa5,sizeof(canary));s=canary;
    assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_E_BUSY && !memcmp(&s,&canary,sizeof(s)));
    uint8_t old[10]={6},next[10]={12};
    irq=1;ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_QUEUED,800,old,next,0);irq=0;
    ws63_event_map chosen,guard;memset(&guard,0xa5,sizeof(guard));chosen=guard;
    ws63_event_map_reject reject={.stage=UINT8_MAX,.checked_us=UINT64_MAX};
    irq=1;
    unsigned before_locks=lock_entries,before_conversions=converter_calls;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){799,0},125,&chosen,&reject)==AUDIO_OK &&
        chosen.revision==0 && reject.stage==UINT8_MAX && reject.checked_us==UINT64_MAX);
    assert(lock_entries==before_locks+1 && converter_calls==before_conversions+1);
    ws63_event_map cached=chosen;
    uint64_t before_clock=clock_us;
    clock_us+=16;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){799,1},124,&chosen,NULL)==AUDIO_OK &&
           chosen.revision==0 && chosen.remote_begin.fine_us==1 &&
           chosen.reference_age_us==cached.reference_age_us+16 && !memcmp(chosen.sed_map,cached.sed_map,10));
    assert(lock_entries==before_locks+2 && converter_calls==before_conversions+1);
    clock_us=before_clock;
    chosen=guard;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){799,124},2,&chosen,&reject)==AUDIO_E_BUSY &&
        !memcmp(&chosen,&guard,sizeof(chosen)) && reject.stage==WS63_MAP_REJECT_TIMELINE &&
        reject.remote_valid && reject.remote_begin.coarse==799 && reject.remote_begin.fine_us==124 &&
        reject.checked_us==clock_us && reject.latest_revision==1 && reject.oldest_instant==800);
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){800,0},125,&chosen,NULL)==AUDIO_E_STATE);
    irq=0;
    old[0]=next[0]=0x55;
    assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_OK && s.revision==1 && s.generation==1 &&
           s.queued==1 && s.instant==800 && s.old_map[0]==6 && s.new_map[0]==12);
    old[0]=6;next[0]=12;
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_REFRESH,900,old,next,0);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_ACK,0,old,next,1);
    assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_OK && s.instant==900 && s.approved &&
           s.refreshed==1 && s.acked==1);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_PRE,900,old,next,1);
    ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_EFFECTIVE,900,old,next,1);
    assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_OK && s.pre==1 && s.effective==1 &&
           s.seen_pre && s.seen_effective && s.revision==1);
    audio_map_transition entry,unchanged;memset(&unchanged,0xa5,sizeof(unchanged));entry=unchanged;
    assert(ws63_native_llcp_map_transition(1,1,1,&entry)==AUDIO_OK && entry.revision==1 && entry.instant==900 && entry.approved && entry.settled);
    entry=unchanged;
    assert(ws63_native_llcp_map_transition(1,2,1,&entry)==AUDIO_E_STALE && !memcmp(&entry,&unchanged,sizeof(entry)));
    assert(ws63_native_llcp_map_transition(1,1,2,&entry)==AUDIO_E_STALE && !memcmp(&entry,&unchanged,sizeof(entry)));
    irq=1;assert(ws63_native_llcp_map_transition(1,1,1,&entry)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_map_transition(1,1,1,&entry)==AUDIO_E_CONTEXT);tid=15;
    uint8_t saved_lm_map[10];memcpy(saved_lm_map,lm[0]+95,10);memcpy(lm[0]+95,next,10);
    volatile uint16_t *parent_sed=(volatile uint16_t *)(ws63_test_em+g_em_comm_sed_offset+196u);
    const unsigned map_words[5]={14,15,16,69,70};uint16_t saved_sed[5];uint8_t accepted_sed[10];
    for(unsigned i=0;i<5;i++)saved_sed[i]=parent_sed[map_words[i]];
    unsigned first_key=osal_irq_lock();lm_gle_acb_llcp_map_to_sed_map(next,accepted_sed);osal_irq_restore(first_key);
    for(unsigned i=0;i<5;i++)parent_sed[map_words[i]]=(uint16_t)((uint16_t)accepted_sed[2*i]|((uint16_t)accepted_sed[2*i+1]<<8));

    ws63_first_map first,first_canary;memset(&first_canary,0xa5,sizeof(first_canary));first=first_canary;
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){900,0},125,&first)==AUDIO_OK &&
        first.valid && first.generation==1 && first.head_revision==1 && first.revision==1 && first.instant==900 && first.span_us==125);
    ws63_iob_parent update_parent;assert(ws63_native_llcp_parent(1,1,&update_parent)==AUDIO_OK);
    audio_radio_reference checked,reference_canary;memset(&reference_canary,0xa5,sizeof(reference_canary));checked=reference_canary;
    unsigned guard_reads=radio_reads,guard_writes=radio_writes;
    irq=1;tid=99; /* Host lookup stub asserts !irq: this must be Controller-only. */
    assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_OK);
    ws63_parent_guard_trace diagnostic;
    assert(ws63_native_llcp_update_guard_observe(&update_parent,&first,&checked,&diagnostic)==AUDIO_OK);
    assert(diagnostic.observed && diagnostic.step==WS63_PARENT_GUARD_PASSED && !diagnostic.result &&
        !diagnostic.connection_fsm && !diagnostic.map_fsm && diagnostic.head_revision==first.head_revision &&
        diagnostic.selected_revision==first.revision && diagnostic.span_us==125 && diagnostic.sampled_us==clock_us);
    assert(!memcmp(diagnostic.expected_map,diagnostic.selected_map,10));
    param_pending[0]=1;checked=reference_canary;
    assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_E_BUSY && !memcmp(&checked,&reference_canary,sizeof(checked)));assert(ws63_native_llcp_update_guard_observe(&update_parent,&first,&checked,&diagnostic)==AUDIO_E_BUSY);
    assert(diagnostic.step==WS63_PARENT_GUARD_CONNECTION && diagnostic.connection_fsm==1 && diagnostic.map_fsm==2);
    param_pending[0]=0;
    map_pending=1;assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_update_guard_observe(&update_parent,&first,&checked,&diagnostic)==AUDIO_E_BUSY);
    assert(diagnostic.step==WS63_PARENT_GUARD_MAP_FSM && diagnostic.connection_fsm==0 && diagnostic.map_fsm==1);map_pending=0;
    put16(env[0]+70,501);assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_E_STALE);assert(ws63_native_llcp_update_guard_observe(&update_parent,&first,&checked,&diagnostic)==AUDIO_E_STALE && diagnostic.step==WS63_PARENT_GUARD_FIELDS);
    put16(env[0]+70,500);
    lm[0][69]^=1;assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_E_STALE);lm[0][69]^=1;
    parent_sed[2]^=0x100;assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_E_SECURITY);parent_sed[2]^=0x100;
    ws63_first_map wrong=first;++wrong.revision;
    assert(ws63_native_llcp_update_guard(&update_parent,&wrong,&checked)==AUDIO_E_STALE);
    assert(ws63_native_llcp_update_guard_observe(&update_parent,&wrong,&checked,&diagnostic)==AUDIO_E_STALE && diagnostic.step==WS63_PARENT_GUARD_FIRST_MAP);
    assert(diagnostic.selected_revision==first.revision && diagnostic.first_revision==wrong.revision);
    wrong=first;++wrong.head_revision;
    assert(ws63_native_llcp_update_guard_observe(&update_parent,&wrong,&checked,&diagnostic)==AUDIO_E_STALE && diagnostic.step==WS63_PARENT_GUARD_FIRST_MAP);
    assert(diagnostic.head_revision!=diagnostic.first_head && diagnostic.selected_revision==diagnostic.first_revision);
    present[0]=0;assert(ws63_native_llcp_update_guard(&update_parent,&first,&checked)==AUDIO_E_STATE);assert(ws63_native_llcp_update_guard_observe(&update_parent,&first,&checked,&diagnostic)==AUDIO_E_STATE && diagnostic.step==WS63_PARENT_GUARD_LIVE);
    present[0]=1;
    assert(ws63_native_llcp_update_guard_observe(NULL,&first,&checked,&diagnostic)==AUDIO_E_ARGUMENT && diagnostic.step==WS63_PARENT_GUARD_ARGUMENT);
    assert(!memcmp(&checked,&reference_canary,sizeof(checked)) && radio_reads==guard_reads && radio_writes==guard_writes);
    tid=15;irq=0;
    ws63_event_map actual={.revision=first.revision,.instant=first.instant};memcpy(actual.sed_map,first.sed_map,10);
    ws63_native_map_snapshot witness,witness_canary;audio_map_transition witnessed;
    memset(&witness_canary,0xa5,sizeof(witness_canary));witness=witness_canary;witnessed=unchanged;
    unsigned witness_reads=radio_reads,witness_writes=radio_writes,witness_clocks=tcxo_reads;
    irq=1;tid=99;
    assert(ws63_native_llcp_map_witness(1,1,&actual,&witness,&witnessed)==AUDIO_OK &&
        witness.revision==1 && witnessed.revision==1 && witnessed.settled && witnessed.approved &&
        witnessed.instant==900 && !memcmp(witness.new_map,witnessed.new_map,10));
    witness=witness_canary;witnessed=unchanged;actual.sed_map[0]^=1;
    assert(ws63_native_llcp_map_witness(1,1,&actual,&witness,&witnessed)==AUDIO_E_DATA &&
        !memcmp(&witness,&witness_canary,sizeof(witness)) && !memcmp(&witnessed,&unchanged,sizeof(witnessed)));
    actual.sed_map[0]^=1;
    assert(ws63_native_llcp_map_witness(1,2,&actual,&witness,&witnessed)==AUDIO_E_STALE);
    tid=15;irq=0;
    assert(radio_reads==witness_reads && radio_writes==witness_writes && tcxo_reads==witness_clocks);
    irq=1;tid=99;assert(ws63_native_llcp_first_map_check(1,1,&first,&actual)==AUDIO_OK);tid=15;irq=0;
    ws63_first_map refused=first_canary;
    assert(ws63_native_llcp_first_map(1,2,(audio_radio_instant){900,0},125,&refused)==AUDIO_E_STALE && !memcmp(&refused,&first_canary,sizeof(refused)));
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){899,124},2,&refused)==AUDIO_E_BUSY && !memcmp(&refused,&first_canary,sizeof(refused)));
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){899,0},125,&refused)==AUDIO_E_STALE);
    parent_sed[14]^=1;assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){900,0},125,&refused)==AUDIO_E_BUSY);
    irq=1;assert(ws63_native_llcp_first_map_check(1,1,&first,&actual)==AUDIO_E_BUSY);irq=0;parent_sed[14]^=1;
    map_pending=1;assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){900,0},125,&refused)==AUDIO_E_BUSY);
    irq=1;assert(ws63_native_llcp_first_map_check(1,1,&first,&actual)==AUDIO_E_BUSY);irq=0;map_pending=0;
    irq=1;assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){900,0},125,&refused)==AUDIO_E_CONTEXT);irq=0;
    memcpy(lm[0]+95,saved_lm_map,10);
    ws63_native_map_snapshot completed=s;
    assert(ws63_native_llcp_map_revision(1,1,1,&s)==AUDIO_OK && !memcmp(&s,&completed,sizeof(s)));
    s=canary;
    assert(ws63_native_llcp_map_revision(1,1,0,&s)==AUDIO_E_BUSY && !memcmp(&s,&canary,sizeof(s)));
    assert(ws63_native_llcp_map_revision(1,1,2,&s)==AUDIO_E_STALE && !memcmp(&s,&canary,sizeof(s)));
    assert(ws63_native_llcp_map_revision(1,2,1,&s)==AUDIO_E_STALE && !memcmp(&s,&canary,sizeof(s)));
    irq=1;assert(ws63_native_llcp_map_revision(1,1,1,&s)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_map_revision(1,1,1,&s)==AUDIO_E_CONTEXT);tid=15;
    assert(!memcmp(&s,&canary,sizeof(s)));
    irq=1;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){900,0},125,&chosen,NULL)==AUDIO_OK &&
           chosen.revision==1 && chosen.instant==900 && chosen.reference_sequence>0);
    chosen=guard;assert(ws63_native_llcp_event_map(1,2,(audio_radio_instant){900,0},125,&chosen,&reject)==AUDIO_E_STALE &&
           !memcmp(&chosen,&guard,sizeof(chosen)) && reject.stage==WS63_MAP_REJECT_PARENT &&
           !reject.reference_sequence && !reject.count && !reject.checked_us);
    irq=0;
    /* A newer pending transaction must not replace the evidence for the map
     * installed in the current event. Bounded history expires old revisions. */
    uint8_t following[10]={12,[8]=3}; /* Same leading byte as next. */
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_QUEUED,1000,next,following,0);
    assert(ws63_native_llcp_map_revision(1,1,1,&s)==AUDIO_OK && !memcmp(&s,&completed,sizeof(s)));
    assert(ws63_native_llcp_map_revision(1,1,2,&s)==AUDIO_OK && !s.approved && s.instant==1000);
    assert(ws63_native_llcp_map_transition(1,1,2,&entry)==AUDIO_OK && !entry.approved && !entry.settled);
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_REFRESH,1000,next,following,0);
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_REFRESH_EM,1000,next,following,0);
    unsigned cursor_key=osal_irq_lock();
    ws63_native_llcp_map_tx_refreshed(1,env[0],18,1000,1024);
    ws63_native_llcp_map_tx_refreshed(1,env[0],17,1000,1284);
    osal_irq_restore(cursor_key);
    uint8_t map_pdu[WS63_MAP_IND_BYTES]={WS63_MAP_IND,0,14};
    memcpy(map_pdu+3,following,10);put32(map_pdu+13,999);
    irq=1;
    ws63_native_llcp_map_tx_ack(env[0],1,map_pdu,sizeof(map_pdu));
    ws63_native_llcp_map_tx_ack(env[0],1,map_pdu,sizeof(map_pdu)-1u);
    put32(map_pdu+13,1000);
    ws63_native_llcp_map_tx_ack(env[1],1,map_pdu,sizeof(map_pdu));
    ws63_native_llcp_map_tx_ack(env[0],1,map_pdu,sizeof(map_pdu));
    ws63_native_llcp_map_ack_action(1,env[0],lm[0],17,WS63_MAP_ACK_BEFORE_INSTANT);
    irq=0;
    chosen=guard;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){1000,0},125,&chosen,&reject)==AUDIO_E_STATE &&
           !memcmp(&chosen,&guard,sizeof(chosen)) && reject.stage==WS63_MAP_REJECT_TIMELINE &&
           reject.ack_revision==2 && reject.ack_instant==1000 && !reject.ack_approved &&
           reject.ack_path.tx_seen && reject.ack_path.tx_reference && !reject.ack_path.action &&
           reject.ack_path.unmatched_tx==2 &&
           reject.ack_path.refresh_paths==(WS63_MAP_REFRESHED_QUEUE|WS63_MAP_REFRESHED_EM) &&
           reject.txpd.state==WS63_MAP_TXPD_COMPLETE && reject.txpd.matches==1 &&
           reject.tx_now.valid && reject.tx_now.pointer==120 && reject.tx_now.event==99 &&
           reject.tx_refresh.valid && reject.tx_refresh.reference==reject.reference_sequence &&
           reject.tx_refresh.payload==1024);
    ws63_native_llcp_map_ack_action(1,env[0],lm[0],18,WS63_MAP_ACK_AFTER_INSTANT);
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){1000,0},125,&chosen,&reject)==AUDIO_E_STATE &&
           reject.ack_path.action==WS63_MAP_ACK_AFTER_INSTANT && reject.ack_path.action_reference &&
           !reject.ack_approved); /* Evidence still cannot authorize the map. */
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_REFRESH,1001,next,following,0);
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){1001,0},125,&chosen,&reject)==AUDIO_E_STATE &&
           reject.ack_instant==1001 && !reject.ack_path.tx_seen && !reject.ack_path.action &&
           reject.ack_path.refresh_paths==WS63_MAP_REFRESHED_QUEUE && !reject.tx_refresh.valid && !reject.tx_refresh.payload);
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_REFRESH,1000,next,following,0);
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_ACK,0,next,following,1);
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_EFFECTIVE,1000,next,following,1);
    before_conversions=converter_calls;
    converter_invalid=1;chosen=guard;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){1000,0},125,&chosen,&reject)==AUDIO_E_DATA &&
           !memcmp(&chosen,&guard,sizeof(chosen)) && converter_calls==before_conversions+1 &&
           reject.stage==WS63_MAP_REJECT_CONVERSION && reject.remote_valid && !reject.checked_us && !reject.txpd.state);
    converter_invalid=0;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){1000,0},125,&chosen,NULL)==AUDIO_OK &&
           chosen.revision==2 && chosen.instant==1000 && chosen.sed_map[8]==(uint8_t)(hardware_map[8]^wire_map[8]^3) &&
           converter_calls==before_conversions+2);
    memcpy(lm[0]+95,following,10);
    first_key=osal_irq_lock();lm_gle_acb_llcp_map_to_sed_map(following,accepted_sed);osal_irq_restore(first_key);
    for(unsigned i=0;i<5;i++)parent_sed[map_words[i]]=(uint16_t)((uint16_t)accepted_sed[2*i]|((uint16_t)accepted_sed[2*i+1]<<8));
    irq=1;
    assert(ws63_native_llcp_first_map_check(1,1,&first,&actual)==AUDIO_E_STALE);irq=0;
    memcpy(lm[0]+95,saved_lm_map,10);

    for(unsigned revision=3;revision<=5;revision++) {
        uint8_t previous[10];memcpy(previous,following,10);following[0]=(uint8_t)(following[0]^6u);
        ws63_native_llcp_map_record(1,env[0],lm[0],16+revision,WS63_MAP_LATE,800+revision*100,previous,following,1);
    }
    chosen=guard;irq=1;
    assert(ws63_native_llcp_event_map(1,1,(audio_radio_instant){950,0},125,&chosen,&reject)==AUDIO_E_STALE &&
        !memcmp(&chosen,&guard,sizeof(chosen)) && reject.stage==WS63_MAP_REJECT_TIMELINE &&
        reject.checked_us==clock_us && reject.count==AUDIO_MAP_HISTORY && reject.truncated &&
        reject.oldest_instant==1000 && reject.latest_revision==5 &&
        reject.remote_valid && reject.remote_begin.coarse==950 && !reject.timeline_fault);
    irq=0;
    entry=unchanged;assert(ws63_native_llcp_map_transition(1,1,1,&entry)==AUDIO_E_STALE && !memcmp(&entry,&unchanged,sizeof(entry)));
    witness=witness_canary;witnessed=unchanged;irq=1;
    assert(ws63_native_llcp_map_witness(1,1,&actual,&witness,&witnessed)==AUDIO_E_STALE &&
        !memcmp(&witness,&witness_canary,sizeof(witness)) && !memcmp(&witnessed,&unchanged,sizeof(witnessed)));irq=0;
    assert(ws63_native_llcp_map_transition(1,1,5,&entry)==AUDIO_OK && entry.settled && entry.approved && entry.instant==1300);
    memcpy(lm[0]+95,following,10);refused=first_canary;
    assert(ws63_native_llcp_first_map(1,1,(audio_radio_instant){1300,0},125,&refused)==AUDIO_E_STALE && !memcmp(&refused,&first_canary,sizeof(refused)));
    memcpy(lm[0]+95,saved_lm_map,10);
    s=canary;
    assert(ws63_native_llcp_map_revision(1,1,1,&s)==AUDIO_E_STALE && !memcmp(&s,&canary,sizeof(s)));
    assert(ws63_native_llcp_map_revision(1,1,2,&s)==AUDIO_OK && s.approved && s.seen_effective);
    assert(ws63_native_llcp_map_revision(1,1,5,&s)==AUDIO_OK && s.instant==1300 && s.approved);
    for(unsigned i=0;i<5;i++)parent_sed[map_words[i]]=saved_sed[i];
    s=canary;irq=1;assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_map_snapshot(1,2,&s)==AUDIO_E_STALE && !memcmp(&s,&canary,sizeof(s)));
    ws63_native_llcp_map_record(1,env[1],lm[0],17,WS63_MAP_FAILED,0,NULL,NULL,0);
    assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_OK); /* wrong native identity ignored */
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_REFRESH,1000,old,next,1);
    s=canary;assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_E_DATA && !memcmp(&s,&canary,sizeof(s)));
    ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_LATE,1000,old,next,1);
    assert(ws63_native_llcp_map_snapshot(1,1,&s)==AUDIO_OK && s.revision==6 && s.late==4 && s.failed==1 &&
           !s.seen_pre && !s.seen_effective && s.instant==1000);
}
static void owned_rejected(uint32_t gen,uint32_t scope,uint32_t procedure,uint64_t deadline,audio_result want)
{
    ws63_llcp_tx_token out,before;memset(&out,0xa5,sizeof(out));before=out;
    audio_iob_wire w={.set_id=2,.group_id=3,.tag=4,.instant=300,.update_offset=80};
    unsigned count=send_count;
    assert(ws63_native_llcp_send_owned(1,gen,scope,procedure,0x26,&w,deadline,&out)==want);
    assert(!memcmp(&out,&before,sizeof(out)) && send_count==count && !allocated);
}
static void tokens(void)
{
    setup();hide_native_peer=0;present[0]=present[1]=1;host[0][1]=host[1][1]=0;
    bind(0,5);bind(1,6);token_mode=1;token_events=0;clock_us=1000;token_next=value();
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    clock_script_at=clock_script_used=0;
#endif
    ws63_llcp_delivery d,canary;memset(&canary,0x5a,sizeof(canary));d=canary;
    assert(ws63_native_llcp_delivery(1,5,&d)==AUDIO_E_CONTEXT && !memcmp(&d,&canary,sizeof(d)));
    owned_rejected(4,7,10,9000,AUDIO_E_STALE);
    owned_rejected(5,0,10,9000,AUDIO_E_ARGUMENT);owned_rejected(5,7,0,9000,AUDIO_E_ARGUMENT);
    owned_rejected(5,7,10,0,AUDIO_E_ARGUMENT);owned_rejected(5,7,10,1000,AUDIO_E_TIMEOUT);
    owned_rejected(5,7,10,2001001,AUDIO_E_ARGUMENT);
    clock_us=0;owned_rejected(5,7,10,9000,AUDIO_E_DATA);clock_us=1000;
    fail_alloc=1;owned_rejected(5,7,10,9000,AUDIO_E_NO_CREDIT);fail_alloc=0;
    unsigned free_before=freed;allocation_move=8000;owned_rejected(5,7,10,9000,AUDIO_E_TIMEOUT);
    allocation_move=-1;clock_us=1000;owned_rejected(5,7,10,9000,AUDIO_E_DATA);
    allocation_move=0;clock_us=1000;change_parent_on_alloc=1;owned_rejected(5,7,10,9000,AUDIO_E_STATE);
    change_parent_on_alloc=0;host[0][1]=0;assert(freed==free_before+3);
    audio_iob_wire w={.set_id=2,.group_id=3,.tag=4,.instant=300,.update_offset=80};
    ws63_llcp_tx_token first,next;
    assert(ws63_native_llcp_send_owned(1,5,7,10,0x26,&w,9000,&first)==AUDIO_OK && first.generation==5 &&
        first.scope==7 && first.procedure==10 && first.serial==1 && last_length==12);
    uint8_t original[12];memcpy(original,packet,sizeof(original));
    assert(ws63_native_llcp_send(1,0x22,&token_next)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_release_owned(1,&first)==AUDIO_E_BUSY);
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;
    assert(ws63_native_llcp_release_owned(1,&first)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_poll()==AUDIO_OK && token_events==1);
    assert(deliveries[0].association==WS63_LLCP_ASSOC_NATIVE_ACK && deliveries[0].owned &&
        !memcmp(&deliveries[0].token,&first,sizeof(first)));
    assert(ws63_native_llcp_tx_quiescent(1,5)==AUDIO_OK); /* lease is separate */
    assert(ws63_native_llcp_send(1,0x22,&token_next)==AUDIO_E_BUSY);
    const uint8_t rejection[]={3,0,3,0x26,0,14};feed(0,rejection,sizeof(rejection));
    assert(ws63_native_llcp_release_owned(1,&first)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_poll()==AUDIO_OK && token_events==2);
    assert(deliveries[1].association==WS63_LLCP_ASSOC_REJECT_CANDIDATE &&
        !memcmp(&deliveries[1].token,&first,sizeof(first)));
    assert(ws63_native_llcp_release_owned(1,&first)==AUDIO_OK);
    assert(ws63_native_llcp_release_owned(1,&first)==AUDIO_E_STALE);
    owned_rejected(5,7,10,9000,AUDIO_E_STALE);
    const uint8_t unknown_reply[]={0x0c,0,2,0x26,0};feed(0,unknown_reply,sizeof(unknown_reply));
    owned_rejected(5,7,11,9000,AUDIO_E_BUSY); /* queued old ingress before new publication */
    assert(ws63_native_llcp_poll()==AUDIO_OK && deliveries[2].association==WS63_LLCP_ASSOC_NONE && !deliveries[2].token.serial);
    w.instant=400;
    assert(ws63_native_llcp_send_owned(1,5,7,11,0x26,&w,9000,&next)==AUDIO_OK && next.serial==2);
    assert(ws63_native_llcp_release_owned(1,&first)==AUDIO_E_STALE);
    assert(!ws63_native_llcp_ack(env[0],1,original,sizeof(original)));
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;
    assert(ws63_native_llcp_poll()==AUDIO_OK && deliveries[3].token.procedure==11);
    assert(ws63_native_llcp_release_owned(1,&next)==AUDIO_OK);
    owned_rejected(5,6,12,9000,AUDIO_E_STALE);
    /* Ordinary sends still get immutable per-callback serials. RX candidates
     * cannot be re-tagged when an ACK callback publishes a later packet. */
    assert(ws63_native_llcp_send(1,0x22,&token_next)==AUDIO_OK);
    const uint8_t legacy_reject[]={3,0,3,0x22,0,14};feed(0,legacy_reject,sizeof(legacy_reject));
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,59));irq=0;
    reentrant_send=1;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(deliveries[4].token.serial==3 && deliveries[5].association==WS63_LLCP_ASSOC_REJECT_CANDIDATE && deliveries[5].token.serial==3);
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,59));irq=0;
    assert(ws63_native_llcp_poll()==AUDIO_OK && deliveries[6].token.serial==4);
    ws63_llcp_tx_token reply;
    assert(ws63_native_llcp_reject_owned(2,6,7,10,0x25,14,9000,&reply)==AUDIO_OK && last_length==6);
    const uint8_t expected[]={3,0,3,0x25,0,14};assert(!memcmp(packet,expected,6));
    irq=1;assert(ws63_native_llcp_ack(env[1],2,packet,6));irq=0;
    assert(ws63_native_llcp_poll()==AUDIO_OK && deliveries[7].opcode==3 && deliveries[7].token.generation==6);
    assert(ws63_native_llcp_release_owned(2,&reply)==AUDIO_OK);
    /* Destruction cancels local completion, never manufactures an ACK. */
    assert(ws63_native_llcp_send_owned(1,5,8,1,0x26,&w,9000,&next)==AUDIO_OK);
    assert(evt_task_gle_acb_destory(1)==17);
    lm_linger[0]=1;
    assert(ws63_native_llcp_release_owned(1,&next)==AUDIO_E_BUSY && ws63_native_llcp_close(1)==AUDIO_E_BUSY);
    lm_linger[0]=0;
    assert(ws63_native_llcp_release_owned(1,&next)==AUDIO_OK);
    assert(ws63_native_llcp_poll()==AUDIO_OK && ws63_native_llcp_close(1)==AUDIO_OK);
    assert(ws63_native_llcp_close(2)==AUDIO_OK);token_mode=0;
}
static void open_map_arbitration(void)
{
    for(unsigned which=0;which<4;which++) {
        setup();present[0]=present[1]=1;hide_native_peer=0;lm_replaced=0;
        clock_us=1000;allocation_move=0;map_pending=0;
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
        clock_script_used=clock_script_at=0;
#endif
        uint32_t gen=7+2*which;bind(0,gen);bind(1,gen+1);
        saved_count=save_calls=restore_calls=0;
        audio_iob_wire w=value();ws63_llcp_tx_token token;
        memset(&token,0xa5,sizeof(token));ws63_llcp_tx_token untouched=token;
        unsigned before_send=send_count;
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_E_BUSY);
        assert(!memcmp(&token,&untouched,sizeof(token)) && !allocated && send_count==before_send);
        ws63_open_map_status empty;
        assert(ws63_native_llcp_open_map_read(1,gen,&empty)==AUDIO_OK && !empty.held && !empty.serial);
        uint8_t initial_msg[24]={0};put32(initial_msg+4,0xb007f);put32(initial_msg+12,0x1f0001);
        assert(!ws63_native_llcp_open_map_defer(1,lm[0],initial_msg) && !save_calls);
        uint8_t event[12]={0};put32(event,1000);put16(event+8,10);put16(env[0]+128,11);
        irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
        const uint8_t initial_old[10]={6},initial_new[10]={12};
        ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_QUEUED,900,initial_old,initial_new,0);
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_E_BUSY);
        ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_ACK,0,initial_old,initial_new,1);
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_E_BUSY);
        ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_EFFECTIVE,900,initial_old,initial_new,1);
        memcpy(lm[0]+95,initial_new,10);uint8_t initial_sed[10];unsigned key=osal_irq_lock();
        lm_gle_acb_llcp_map_to_sed_map(initial_new,initial_sed);osal_irq_restore(key);
        const unsigned words[5]={28,30,32,138,140};
        for(unsigned i=0;i<5;i++)memcpy(ws63_test_em+196+words[i],initial_sed+2*i,2);
        map_pending=1;
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_E_BUSY);map_pending=0;
        ws63_test_em[196+28]^=1;
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_E_BUSY);ws63_test_em[196+28]^=1;
        clock_us=9000;
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_E_TIMEOUT);clock_us=1000;
        assert(!memcmp(&token,&untouched,sizeof(token)) && !allocated && send_count==before_send);
        assert(ws63_native_llcp_send_owned(1,gen,1,1,AUDIO_IOB_ESTABLISH,&w,9000,&token)==AUDIO_OK);
        assert(token.serial==1); /* Waiting neither consumed a serial nor extended9000. */
        ws63_open_map_status o,canary;memset(&canary,0xa5,sizeof(canary));o=canary;
        assert(ws63_native_llcp_open_map_read(1,gen,&o)==AUDIO_OK && o.held && o.serial==token.serial);
        assert(ws63_native_llcp_open_map_release(1,&token)==AUDIO_E_BUSY);
        irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,59));irq=0;
        assert(ws63_native_llcp_poll()==AUDIO_OK && ws63_native_llcp_release_owned(1,&token)==AUDIO_OK);
        /* Transport ACK/free does not end the OPEN map hold. */
        w.update_offset=80;
        assert(ws63_native_llcp_send(1,0x26,&w)==AUDIO_E_BUSY);
        uint8_t msg[24]={0};put32(msg+4,0xb007f);put32(msg+12,0x1f0001);
        assert(!ws63_native_llcp_open_map_defer(2,lm[1],msg));
        map_pending=1;assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));map_pending=0;
        irq=1;assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));irq=0;
        tid=99;put32(msg+4,0xb007e);assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));
        put32(msg+4,0xb007f);
        assert(ws63_native_llcp_open_map_defer(1,lm[0],msg)==1 && saved_count==1);
        assert(ws63_native_llcp_open_map_release(1,&token)==AUDIO_E_CONTEXT && !restore_calls);
        assert(ws63_native_llcp_open_map_read(1,gen,&o)==AUDIO_E_CONTEXT);tid=15;
        assert(ws63_native_llcp_open_map_defer(1,lm[0],msg)==1 && saved_count==2 && save_calls==2);
        assert(ws63_native_llcp_open_map_read(1,gen,&o)==AUDIO_OK && o.owner_tid==15 &&
            o.entry_calls==5 && o.held_calls==5 && o.irq_calls==1 && o.other_owner==2 && o.existing==1 && o.unavailable==1 &&
            o.caller_tid==15 && o.first_held_tid==15 && o.first_held_reason==WS63_MAP_OPEN_EXISTING &&
            o.last_reason==WS63_MAP_OPEN_ELIGIBLE && !o.saturated);
        assert(o.request_event==0xb007f && o.request_destination==0x1f0001);
        /* Controller provenance is checked independently from Host ownership. */
        put32(msg+12,0x1f0002);assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));
        put32(msg+12,0x1f0001);
        lm[0][69]^=1;assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));lm[0][69]^=1;
        lm[0][52]=1;assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));lm[0][52]=0;
        lm_replaced=1;assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));lm_replaced=0;
        assert(!ws63_native_llcp_open_map_defer(1,NULL,msg) && save_calls==2);
        ws63_llcp_tx_token wrong=token;++wrong.serial;
        assert(ws63_native_llcp_open_map_release(1,&wrong)==AUDIO_E_STALE && !restore_calls);
        assert(ws63_native_llcp_open_map_read(1,gen+1,&o)==AUDIO_E_STALE);
        if(!which) {
            clock_us=2000;
            assert(ws63_native_llcp_open_map_release(1,&token)==AUDIO_OK && restore_calls==1 && !saved_count);
            assert(ws63_native_llcp_open_map_release(1,&token)==AUDIO_OK && restore_calls==1);
            assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));
        } else if(which==1) {
            saved_count=20;
            assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg) && save_calls==2 && !restore_calls);
        } else if(which==2) {
            unsigned before_fault=callbacks, before_timeout=faults;
            ws63_llcp_delivery delivery;
            clock_us=8999;
            assert(ws63_native_llcp_poll()==AUDIO_OK && callbacks==before_fault);
            assert(ws63_native_llcp_delivery(1,gen,&delivery)==AUDIO_E_CONTEXT);
            clock_us=9000;
            assert(ws63_native_llcp_poll()==AUDIO_OK && !restore_calls && callbacks==before_fault+1 &&
                faults==before_timeout+1 && last_generation==gen && last_result==AUDIO_E_TIMEOUT);
        } else {
            /* close is a real cancellation even when it returns BUSY. */
            assert(ws63_native_llcp_close(1)==AUDIO_E_BUSY);
            assert(!ws63_native_llcp_open_map_defer(1,lm[0],msg));
        }
        assert(evt_task_gle_acb_destory(1)==17);
        assert(ws63_native_llcp_open_map_read(1,gen,&o)==AUDIO_OK && !o.held && o.ended==(which?2:1));
        if(which==1)assert(o.fault==AUDIO_E_RESOURCE);
        if(which==2)assert(o.fault==AUDIO_E_TIMEOUT);
        assert(restore_calls==(!which));
        assert(ws63_native_llcp_close(1)==AUDIO_OK && ws63_native_llcp_close(2)==AUDIO_OK);
        assert(ws63_native_llcp_open_map_read(1,gen,&o)==AUDIO_E_STATE);
        saved_count=0;
    }
}
static void open_probe_before_cleanup(void)
{
    setup();present[0]=present[1]=1;hide_native_peer=0;lm_replaced=0;map_pending=0;clock_us=1000;
    bind(0,15);bind(1,16);
    ws63_open_map_probe out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    unsigned reads=radio_reads,writes=radio_writes,sends_before=send_count;
    assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_OK && out.live && out.role==0 &&
        out.ready==AUDIO_E_BUSY && !out.count && !out.revision && !out.map_check_valid && out.sed_valid);
    out=canary;irq=1;assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_open_probe(1,14,&out)==AUDIO_E_STALE && !memcmp(&out,&canary,sizeof(out)));
    const uint8_t old[10]={6},next[10]={12};
    /* Deliberate early-hook fixture: preserve the existing sticky-fault
     * policy, but make its actual reference failure visible before close. */
    ws63_native_llcp_map_record(1,env[0],lm[0],77,WS63_MAP_QUEUED,900,old,next,0);
    assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_OK && out.map_check_valid &&
        out.map_check_us==1000 && out.map_phase==WS63_MAP_QUEUED &&
        out.map_reference_result==AUDIO_E_BUSY && out.map_record_result==AUDIO_E_BUSY &&
        out.timeline_fault==AUDIO_E_BUSY && out.ready==AUDIO_E_BUSY && out.revision==1 && !out.count);
    uint8_t event[12]={0};put32(event,1000);put16(event+8,10);put16(env[0]+128,11);
    irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
    ws63_native_llcp_map_record(1,env[0],lm[0],77,WS63_MAP_EFFECTIVE,900,old,next,1);
    assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_OK && out.reference_sequence &&
        out.map_reference_result==AUDIO_OK && out.map_record_result==AUDIO_E_BUSY && out.timeline_fault==AUDIO_E_BUSY);
    assert(radio_reads==reads && radio_writes==writes && send_count==sends_before);
    assert(evt_task_gle_acb_destory(1)==17);
    hide_native_peer=1;
    assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_OK && out.dead && !out.live &&
        !out.sed_valid && out.timeline_fault==AUDIO_E_BUSY && out.map_reference_result==AUDIO_OK);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);out=canary;
    assert(ws63_native_llcp_open_probe(1,15,&out)==AUDIO_E_STATE && !memcmp(&out,&canary,sizeof(out)));
    assert(ws63_native_llcp_close(2)==AUDIO_OK);hide_native_peer=0;
}
static unsigned publication_guards,publication_fail_at;
static uint64_t publication_clock_move;
static audio_result publication_guard(void *user)
{
    assert(locks && !irq && tid==15 && user==&publication_guards);++publication_guards;
    if(publication_guards==2)clock_us+=publication_clock_move;
    return publication_guards==publication_fail_at?AUDIO_E_STATE:AUDIO_OK;
}
static void auto_update_tokens(void)
{
    setup();present[0]=present[1]=1;hide_native_peer=0;lm_replaced=0;map_pending=0;
    clock_us=1000;allocation_move=0;change_parent_on_alloc=0;bind(0,17);bind(1,18);
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    clock_script_used=clock_script_at=0;
#endif
    token_mode=1;token_events=0;publication_clock_move=0;publication_fail_at=0;
    audio_iob_wire w={.set_id=2,.group_id=3,.tag=4,.instant=400,.update_offset=80};
    ws63_llcp_tx_token previous,next,canary;memset(&canary,0xa5,sizeof(canary));next=canary;
    assert(ws63_native_llcp_send_owned(1,17,7,10,0x26,&w,9000,&previous)==AUDIO_OK);
    assert(ws63_native_llcp_control_idle(1,17)==AUDIO_E_BUSY);
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_tx_quiescent(1,17)==AUDIO_OK && ws63_native_llcp_control_idle(1,17)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_release_owned(1,&previous)==AUDIO_OK && ws63_native_llcp_control_idle(1,17)==AUDIO_OK);
    for(unsigned stage=1;stage<=2;stage++) {
        publication_guards=0;publication_fail_at=stage;unsigned sent_before=send_count,free_before=freed;
        assert(ws63_native_llcp_send_update_owned(1,17,7,0x26,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_E_STATE);
        assert(!memcmp(&next,&canary,sizeof(next)) && send_count==sent_before && freed==free_before+(stage==2));
    }
    publication_guards=0;publication_fail_at=0;publication_clock_move=8000;
    assert(ws63_native_llcp_send_update_owned(1,17,7,0x26,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_E_TIMEOUT);
    assert(!memcmp(&next,&canary,sizeof(next)));publication_clock_move=0;clock_us=1000;publication_guards=0;
    fail_alloc=1;
    assert(ws63_native_llcp_send_update_owned(1,17,7,0x26,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_E_NO_CREDIT);
    fail_alloc=0;publication_guards=0;
    assert(ws63_native_llcp_send_update_owned(1,17,7,0x26,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_OK);
    assert(next.procedure==11 && next.serial==2 && publication_guards==2 && last_length==12);
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_release_owned(1,&next)==AUDIO_OK);
    const uint8_t unknown_packet[]={0x0c,0,2,0x26,0};feed(0,unknown_packet,sizeof(unknown_packet));
    assert(ws63_native_llcp_tx_quiescent(1,17)==AUDIO_OK && ws63_native_llcp_control_idle(1,17)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_poll()==AUDIO_OK && ws63_native_llcp_control_idle(1,17)==AUDIO_OK);
    assert(ws63_native_llcp_send_owned(1,17,7,UINT32_MAX,0x26,&w,9000,&previous)==AUDIO_OK);
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_release_owned(1,&previous)==AUDIO_OK);
    next=canary;
    assert(ws63_native_llcp_send_update_owned(1,17,7,0x26,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_E_RESOURCE);
    assert(!memcmp(&next,&canary,sizeof(next)));
    assert(ws63_native_llcp_send_update_owned(1,17,8,0x26,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_OK && next.procedure==1);
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_release_owned(1,&next)==AUDIO_OK);
    publication_guards=0;
    assert(ws63_native_llcp_send_update_owned(2,18,7,0x25,&w,9000,publication_guard,&publication_guards,&next)==AUDIO_OK && last_length==6 && next.procedure==1);
    irq=1;assert(ws63_native_llcp_ack(env[1],2,packet,6));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_release_owned(2,&next)==AUDIO_OK);
    assert(ws63_native_llcp_close(1)==AUDIO_OK && ws63_native_llcp_close(2)==AUDIO_OK);token_mode=0;
}
#ifdef WS63_AUDIO_UPDATE_CONTROL_TEST
/* Only native child cursor and actual install ops are modeled here. LLCP
 * allocation/publication/ACK ingress and core update owner are real source.
 * In particular arm REJECTS; successful control is never successful install. */
audio_result ws63_native_iob_schedule_position(uint16_t handle,uint32_t gen,uint32_t installation,
    ws63_iob_schedule_position *out)
{
    assert(!irq && tid==15 && handle>=3 && handle<=4);unsigned i=handle-3u;
    assert(gen==bridge_channel[i].generation && installation==bridge_channel[i].build.map_installation);
    *out=(ws63_iob_schedule_position){.generation=gen,.installation=installation,.handle=handle,
        .parent_acb=(uint16_t)(i+1u),.role=(uint8_t)i,.next_group=1,.next_event=1,.tx_counter=1};
    return AUDIO_OK;
}
static audio_result bridge_clock(void *user,uint64_t *out)
{ assert(user==&bridge[0] || user==&bridge[1]);*out=clock_us;return AUDIO_OK; }
static audio_result bridge_validate(void *user,const audio_iob_update_preparation *p,uint32_t revision,uint64_t deadline)
{ assert((user==&bridge[0] || user==&bridge[1]) && p->last_old_group==3 && revision==1 && deadline==900000);return AUDIO_OK; }
static audio_result bridge_arm(void *user,const audio_iob_update_preparation *p,uint32_t old,uint32_t next,
    uint64_t deadline,uint8_t *retained)
{ (void)user;assert(p->last_old_group==3 && old==1 && next==2 && deadline==900000);++bridge_arms;*retained=0;return AUDIO_E_UNSUPPORTED; }
static audio_result bridge_read(void *user,audio_iob_update_readback *out)
{ (void)user;(void)out;assert(0 && "no real native install in this control model");return AUDIO_E_BUSY; }
static audio_result bridge_cancel(void *user,uint32_t revision)
{ (void)user;(void)revision;assert(0 && "arm retained no resources");return AUDIO_E_STATE; }
static audio_result bridge_retired(void *user,uint32_t revision)
{ (void)user;(void)revision;assert(0 && "no installed revision to retire");return AUDIO_E_STATE; }
static void bridge_bind(unsigned i,uint32_t generation)
{
    memset(&bridge[i],0,sizeof(bridge[i]));memset(&bridge_owner[i],0,sizeof(bridge_owner[i]));
    memset(&bridge_labels[i],0,sizeof(bridge_labels[i]));
    bridge_channel[i]=(ws63_native_channel){.state=WS63_CHANNEL_LINK_READY,.task=15,.generation=generation,
        .epoch=7,.handle=(uint16_t)(i+3u),.acb=(uint16_t)(i+1u),.owned=1,.wire=value()};
    bridge_channel[i].wire.set_id=2;bridge_channel[i].wire.group_id=3;bridge_channel[i].wire.receiver_order=1;
    bridge_channel[i].plan.config=(ws63_native_iob_config){.generation=generation,.parent_acb=(uint16_t)(i+1u),
        .role=(uint8_t)i,.group_ticks=80};
    bridge_channel[i].build.map_installation=30u+i;
    const ws63_iob_update_window window={1,2,8};
    assert(ws63_native_iob_update_select_bind(&bridge[i],&bridge_channel[i],&window)==AUDIO_OK);
    audio_iob_labels *l=&bridge_labels[i];l->bound=1;l->generation=generation;l->epoch=7;l->role=(uint8_t)i;
    l->labels[4].valid=1;l->labels[4].epoch=7;audio_iob_wire parameters=bridge_channel[i].wire;parameters.tag=4;size_t n=0;
    assert(audio_iob_parameters_encode(AUDIO_IOB_PARAMETERS_REQ,&parameters,l->labels[4].bytes,52,&n)==AUDIO_OK && n==52);
    audio_iob_update_ops ops={.user=&bridge[i],.clock=bridge_clock,.choose=ws63_native_iob_update_choose,
        .resolve=ws63_native_iob_update_resolve,.validate=bridge_validate,.send=ws63_native_iob_update_send,
        .control_quiet=ws63_native_iob_update_control_quiet,.arm=bridge_arm,.readback=bridge_read,
        .cancel=bridge_cancel,.retired=bridge_retired};
    assert(audio_iob_update_bind(&bridge_owner[i],l,&bridge_channel[i].wire,1,0,&ops)==AUDIO_OK);
}
static void bridge_finish_failed(unsigned i,audio_result expected)
{
    audio_iob_update_owner *o=&bridge_owner[i];
    for(unsigned n=0;n<4 && o->active;n++)(void)audio_iob_update_poll(o,clock_us,1);
    audio_iob_update_result result;
    assert(audio_iob_update_take(o,o->generation,7,&result)==AUDIO_OK && result.result==expected &&
        !result.applied && result.committed_revision==1 && result.needs_parent_close && !o->declined);
}
static void native_update_bridge(void)
{
    setup();present[0]=present[1]=1;hide_native_peer=0;lm_replaced=0;map_pending=0;
    clock_us=1000;allocation_move=0;change_parent_on_alloc=0;bind(0,19);bind(1,20);
    token_mode=1;token_events=0;bridge_route=0;bridge_arms=bridge_ack_checks=0;
    bridge_bind(0,19);bridge_bind(1,20);
    audio_iob_wire seed={.set_id=2,.group_id=3,.tag=4,.instant=80,.update_offset=80};ws63_llcp_tx_token previous;
    assert(ws63_native_llcp_send_owned(1,19,7,10,0x26,&seed,900000,&previous)==AUDIO_OK);
    assert(ws63_native_iob_update_control_quiet(&bridge[0])==AUDIO_E_BUSY); /* foreign lease */
    irq=1;assert(ws63_native_llcp_ack(env[0],1,packet,12));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_iob_update_control_quiet(&bridge[0])==AUDIO_E_BUSY);
    assert(ws63_native_llcp_release_owned(1,&previous)==AUDIO_OK);
    unsigned before=send_count,free_before=freed;stop_child_on_alloc=1;
    assert(ws63_native_iob_update_send(&bridge[0],0x26,&seed,1,900000)==AUDIO_E_STATE);
    assert(!bridge[0].control_owned && !bridge[0].control_sequence && send_count==before && freed==free_before+1);
    stop_child_on_alloc=0;bridge_channel[0].stop_requested=0;
    assert(audio_iob_update_request(&bridge_owner[0],19,7,4,clock_us,900000)==AUDIO_OK);
    assert(audio_iob_update_poll(&bridge_owner[0],clock_us,1)==AUDIO_E_BUSY && bridge_owner[0].prepared_valid);
    assert(audio_iob_update_poll(&bridge_owner[0],clock_us,1)==AUDIO_E_BUSY && bridge_owner[0].sent &&
        bridge[0].control_sequence==1 && bridge[0].control_token.procedure==11);
    uint8_t g_packet[12];memcpy(g_packet,packet,12);assert(last_length==12 && packet[0]==0x26 && packet[2]==9);
    assert(ws63_native_iob_update_control_quiet(&bridge[0])==AUDIO_E_BUSY && !bridge_arms);
    assert(ws63_native_iob_update_control_event(&bridge[0],&bridge_owner[0],19,WS63_LLCP_TX_ACK,0x26,NULL,AUDIO_OK,clock_us,900000)==AUDIO_E_CONTEXT);
    assert(ws63_native_iob_update_control_event(&bridge[0],&bridge_owner[0],19,WS63_LLCP_FAULT,0,NULL,AUDIO_E_STATE,clock_us,900000)==AUDIO_E_CONTEXT && !bridge_owner[0].negative);
    bridge_route=1;bridge_channel[0].stop_requested=1; /* ACK still drains after STOP */
    irq=1;assert(ws63_native_llcp_ack(env[0],1,g_packet,12));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(bridge_event_result[0]==AUDIO_OK && bridge_owner[0].acked && bridge[0].control_acked);
    bridge_channel[0].stop_requested=0;bridge_route=0;
    assert(audio_iob_update_poll(&bridge_owner[0],clock_us,1)==AUDIO_E_BUSY && bridge_arms==1);
    bridge_finish_failed(0,AUDIO_E_UNSUPPORTED);
    assert(ws63_native_iob_update_send(&bridge[0],0x26,&seed,1,900000)==AUDIO_E_STALE);
    /* T receives the G indication before its own request's native ACK. */
    assert(audio_iob_update_request(&bridge_owner[1],20,7,4,clock_us,900000)==AUDIO_OK);
    assert(audio_iob_update_poll(&bridge_owner[1],clock_us,1)==AUDIO_E_BUSY && bridge_owner[1].sent);
    uint8_t t_packet[6];memcpy(t_packet,packet,6);assert(last_length==6 && packet[0]==0x25 && packet[2]==3);
    bridge_route=1;feed(1,g_packet,12);assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(bridge_event_result[1]==AUDIO_OK && bridge_owner[1].received && !bridge_owner[1].acked);
    assert(audio_iob_update_poll(&bridge_owner[1],clock_us,1)==AUDIO_E_BUSY && bridge_owner[1].prepared_valid);
    assert(audio_iob_update_poll(&bridge_owner[1],clock_us,1)==AUDIO_E_BUSY && bridge_arms==1);
    irq=1;assert(ws63_native_llcp_ack(env[1],2,t_packet,6));irq=0;assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(bridge_event_result[1]==AUDIO_OK && bridge_owner[1].acked);bridge_route=0;
    assert(audio_iob_update_poll(&bridge_owner[1],clock_us,1)==AUDIO_E_BUSY && bridge_arms==2);
    bridge_finish_failed(1,AUDIO_E_UNSUPPORTED);assert(bridge_ack_checks==2);
    assert(evt_task_gle_acb_destory(1)==17 && evt_task_gle_acb_destory(2)==17);
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_close(1)==AUDIO_OK && ws63_native_llcp_close(2)==AUDIO_OK);
    /* Opcode-only peer rejection is UNKNOWN association, not exact REJECT.
     * Keep the pending control reference until true native destruction. */
    setup();present[0]=present[1]=1;hide_native_peer=0;lm_replaced=0;bind(1,21);bridge_bind(1,21);
    assert(audio_iob_update_request(&bridge_owner[1],21,7,4,clock_us,900000)==AUDIO_OK);
    assert(audio_iob_update_poll(&bridge_owner[1],clock_us,1)==AUDIO_E_BUSY);
    const uint8_t rejection[]={3,0,3,0x25,0,14};bridge_route=1;feed(1,rejection,sizeof(rejection));
    assert(ws63_native_llcp_poll()==AUDIO_OK && bridge_event_result[1]==AUDIO_E_STATE &&
        bridge[1].needs_parent_close && bridge_owner[1].negative && !bridge_owner[1].declined);
    bridge_route=0;assert(ws63_native_iob_update_control_quiet(&bridge[1])==AUDIO_E_BUSY && bridge[1].control_owned);
    assert(evt_task_gle_acb_destory(2)==17);lm_linger[1]=1;
    assert(ws63_native_iob_update_control_quiet(&bridge[1])==AUDIO_E_BUSY);
    lm_linger[1]=0;assert(ws63_native_iob_update_control_quiet(&bridge[1])==AUDIO_OK && !bridge[1].control_owned);
    bridge_route=1;assert(ws63_native_llcp_poll()==AUDIO_OK && bridge_event_result[1]==AUDIO_E_STATE);bridge_route=0;
    bridge_finish_failed(1,AUDIO_E_STATE);assert(ws63_native_llcp_close(2)==AUDIO_OK);
    assert(ws63_native_iob_update_control_quiet(&bridge[1])==AUDIO_OK);token_mode=0;
}
#endif
#ifdef WS63_AUDIO_UPDATE_MAP_TEST
static unsigned map_guard_calls,map_guard_flip;
static audio_result map_test_guard(void *user)
{
    assert(user==&map_guard_calls && locks && !irq);++map_guard_calls;
    if(map_guard_flip && map_guard_calls==2)map_pending=1;
    return AUDIO_OK;
}
static void map_test_ack(uint16_t acb,ws63_llcp_tx_token *token)
{
    irq=1;assert(ws63_native_llcp_ack(env[acb-1u],acb,packet,last_length));irq=0;
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_release_owned(acb,token)==AUDIO_OK);
}
static void update_map_arbitration(void)
{
    for(unsigned scenario=0;scenario<4;scenario++) {
        setup();present[0]=present[1]=1;hide_native_peer=lm_replaced=0;map_pending=0;
        clock_us=1000;allocation_move=0;token_next=value();token_mode=1;token_events=0;close_in_cb=reentrant_send=0;
        saved_count=save_calls=restore_calls=0;map_guard_calls=map_guard_flip=0;
        uint32_t generation=100u+2u*scenario;bind(0,generation);bind(1,generation+1u);
        uint8_t event[12]={0};put32(event,1000);put16(event+8,10);put16(env[0]+128,11);
        irq=1;evt_task_gle_acb_save_time_info(env[0],event);irq=0;
        uint8_t old[10]={6},next[10]={12},converted[10];
        ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_QUEUED,900,old,next,0);
        ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_ACK,0,old,next,1);
        ws63_native_llcp_map_record(1,env[0],lm[0],17,WS63_MAP_EFFECTIVE,900,old,next,1);
        memcpy(lm[0]+95,next,10);unsigned key=osal_irq_lock();lm_gle_acb_llcp_map_to_sed_map(next,converted);osal_irq_restore(key);
        const unsigned words[5]={28,30,32,138,140};
        for(unsigned i=0;i<5;i++)memcpy(ws63_test_em+196+words[i],converted+2*i,2);
        ws63_llcp_tx_token open_token,token,canary;audio_iob_wire open=value();
        assert(ws63_native_llcp_send_owned(1,generation,1,1,0x22,&open,9000,&open_token)==AUDIO_OK);
        map_test_ack(1,&open_token);assert(ws63_native_llcp_open_map_release(1,&open_token)==AUDIO_OK);
        ws63_open_map_status initial,initial_after,status;
        assert(ws63_native_llcp_open_map_read(1,generation,&initial)==AUDIO_OK && initial.ended==1);
        audio_iob_wire indication={.tag=1,.set_id=1,.group_id=1,.instant=1200,.update_offset=80};
        memset(&canary,0x63,sizeof(canary));token=canary;
        param_pending[0]=1;
        assert(ws63_native_llcp_send_update_owned(1,generation,1,0x26,&indication,9000,map_test_guard,&map_guard_calls,&token)==AUDIO_E_BUSY && !memcmp(&token,&canary,sizeof(token)));
        param_pending[0]=0;map_pending=1;
        assert(ws63_native_llcp_send_update_owned(1,generation,1,0x26,&indication,9000,map_test_guard,&map_guard_calls,&token)==AUDIO_E_BUSY && !memcmp(&token,&canary,sizeof(token)));
        map_pending=0;map_guard_flip=1;map_guard_calls=0;
        assert(ws63_native_llcp_send_update_owned(1,generation,1,0x26,&indication,9000,map_test_guard,&map_guard_calls,&token)==AUDIO_E_BUSY && !memcmp(&token,&canary,sizeof(token)) && !allocated);
        map_pending=0;map_guard_flip=0;map_guard_calls=0;
        assert(ws63_native_llcp_send_update_owned(1,generation,1,0x26,&indication,9000,map_test_guard,&map_guard_calls,&token)==AUDIO_OK && token.serial==open_token.serial+1u);
        assert(ws63_native_llcp_update_map_read(1,generation,&status)==AUDIO_OK && status.held && status.serial==token.serial);
        assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_E_BUSY);
        map_test_ack(1,&token);
        assert(ws63_native_llcp_control_idle(1,generation)==AUDIO_E_BUSY);
        assert(ws63_native_llcp_update_map_idle(1,generation,NULL)==AUDIO_E_BUSY);
        assert(ws63_native_llcp_update_map_idle(1,generation,&token)==AUDIO_OK);
        ws63_llcp_tx_token wrong=token;++wrong.serial;
        assert(ws63_native_llcp_update_map_idle(1,generation,&wrong)==AUDIO_E_STALE);
        assert(ws63_native_llcp_update_map_release(1,&wrong)==AUDIO_E_STALE);
        uint8_t message[24]={0};put32(message+4,0xb007f);put32(message+12,0x1f0001);
        tid=99; /* actual Controller task is distinct from the owning Host */
        if(scenario==3)saved_count=20;
        assert(ws63_native_llcp_open_map_defer(1,lm[0],message)==(scenario==3?0:1));tid=15;
        assert(ws63_native_llcp_open_map_read(1,generation,&initial_after)==AUDIO_OK && !memcmp(&initial,&initial_after,sizeof(initial)));
        assert(ws63_native_llcp_update_map_read(1,generation,&status)==AUDIO_OK && status.held && status.deferred==(scenario==3?0u:1u));
        if(scenario==0) {
            assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_OK && restore_calls==1 && !saved_count);
            assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_OK && restore_calls==1);
            assert(!ws63_native_llcp_open_map_defer(1,lm[0],message)); /* native producer resumes */
            assert(ws63_native_llcp_update_map_read(1,generation,&status)==AUDIO_OK && status.ended==1 && !status.held && !status.fault);
            ws63_llcp_tx_token next_token;
            assert(ws63_native_llcp_send_update_owned(1,generation,1,0x26,&indication,9000,map_test_guard,&map_guard_calls,&next_token)==AUDIO_OK);
            assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_E_STALE);
            map_test_ack(1,&next_token);assert(ws63_native_llcp_update_map_release(1,&next_token)==AUDIO_OK);
        } else {
            if(scenario==1) {
                clock_us=9000;assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_E_TIMEOUT);
            } else if(scenario==2) {
                ws63_native_llcp_map_record(1,env[0],lm[0],18,WS63_MAP_QUEUED,1500,next,old,0);
                assert(ws63_native_llcp_update_map_read(1,generation,&status)==AUDIO_OK && status.map_queued_held==1 && status.fault==AUDIO_E_STATE);
            } else assert(status.fault==AUDIO_E_RESOURCE && !save_calls); /* no native queue eviction */
            assert(evt_task_gle_acb_destory(1)==17);lm_linger[0]=1;
            assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_E_BUSY);lm_linger[0]=0;
            assert(ws63_native_llcp_update_map_release(1,&token)==AUDIO_OK && !restore_calls);
            assert(ws63_native_llcp_update_map_read(1,generation,&status)==AUDIO_OK && !status.held && status.ended==2 && status.fault);
        }
        ws63_llcp_tx_token t_token;
        audio_iob_wire request={.set_id=1,.group_id=1,.tag=1};
        assert(ws63_native_llcp_send_update_owned(2,generation+1u,1,0x25,&request,clock_us+8000u,map_test_guard,&map_guard_calls,&t_token)==AUDIO_OK);
        assert(ws63_native_llcp_update_map_read(2,generation+1u,&status)==AUDIO_OK && !status.held && !status.serial);
        map_test_ack(2,&t_token);assert(ws63_native_llcp_control_idle(2,generation+1u)==AUDIO_OK);
        assert(ws63_native_llcp_close(1)==AUDIO_OK && ws63_native_llcp_close(2)==AUDIO_OK);
        token_mode=0;saved_count=0;
    }
}
#endif

static void parent_failure_case(unsigned reason)
{
    assert(reason>=1 && reason<=7);setup();unsigned n=reason==WS63_PARENT_LIVE_FAULT?1u:0u;
    bind(n,1);uint16_t handle=(uint16_t)(n+1u);ws63_parent_live_failure out,before;
    memset(&out,0xa5,sizeof(out));before=out;
    assert(ws63_native_llcp_parent_failure(handle,1,&out)==AUDIO_E_BUSY && !memcmp(&out,&before,sizeof(out)));
    if(reason==WS63_PARENT_LIVE_DEAD)evt_task_gle_acb_destory(handle);
    else if(reason==WS63_PARENT_LIVE_CLOSING) {
        audio_iob_wire v=value();assert(ws63_native_llcp_send(handle,0x22,&v)==AUDIO_OK);
        assert(ws63_native_llcp_close(handle)==AUDIO_E_BUSY);
    } else if(reason==WS63_PARENT_LIVE_FAULT) {
        audio_iob_wire v=value();size_t size=0;uint8_t p[59]={0x22,0,56};
        assert(audio_iob_wire_encode(0x22,&v,p+3,56,&size)==AUDIO_OK && size==56);
        for(unsigned i=0;i<5;i++)feed(n,p,sizeof(p));
    } else if(reason==WS63_PARENT_LIVE_EVENT)present[n]=0;
    else if(reason==WS63_PARENT_LIVE_LM)lm_replaced=1;
    else if(reason==WS63_PARENT_LIVE_SED)sed_kind[n]=9;
    else env[n][46]=2;
    event_queries=lm_queries=sed_queries=0;unsigned clocks=tcxo_reads;
    irq=1;assert(!ws63_native_llcp_parent_alive(handle,1));irq=0;
    assert(event_queries==(reason>=WS63_PARENT_LIVE_EVENT) &&
        lm_queries==(reason>=WS63_PARENT_LIVE_LM) && sed_queries==(reason>=WS63_PARENT_LIVE_SED));
    unsigned events=event_queries,lms=lm_queries,seds=sed_queries;
    assert(ws63_native_llcp_parent_failure(handle,1,&out)==AUDIO_OK && out.seen &&
        out.reason==reason && out.generation==1 && out.acb==handle && out.role==n && out.in_irq);
    assert(out.observed==(reason==WS63_PARENT_LIVE_SED?9:reason==WS63_PARENT_LIVE_ROLE?2:255));
    assert(tcxo_reads==clocks && event_queries==events && lm_queries==lms && sed_queries==seds);
    before=out;irq=1;assert(ws63_native_llcp_parent_failure(handle,1,&out)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_parent_failure(handle,1,&out)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_parent_failure(handle,2,&out)==AUDIO_E_STALE && !memcmp(&out,&before,sizeof(out)));
    assert(!ws63_native_llcp_parent_alive(handle,2));
    present[n]=1;lm_replaced=0;sed_kind[n]=7;env[n][46]=(uint8_t)n;
    if(reason>=WS63_PARENT_LIVE_EVENT)assert(ws63_native_llcp_parent_alive(handle,1));
    assert(ws63_native_llcp_parent_failure(handle,1,&out)==AUDIO_OK && !memcmp(&out,&before,sizeof(out)));
    if(reason==WS63_PARENT_LIVE_CLOSING) {
        irq=1;assert(ws63_native_llcp_ack(env[n],handle,packet,59));irq=0;
    }
    assert(ws63_native_llcp_close(handle)==AUDIO_OK);
    assert(ws63_native_llcp_parent_failure(handle,1,&out)==AUDIO_E_STATE && !memcmp(&out,&before,sizeof(out)));
    bind(n,2);assert(ws63_native_llcp_parent_failure(handle,2,&out)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_close(handle)==AUDIO_OK);
    puts("Actual Controller live predicate: short-circuit/first-failure/owner/generation; native getters are fixtures");
}
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
static void feature_exchange_trace(void)
{
    setup();
    uint8_t p[]={0x0b,0,10,1,2,3,4,5,6,7,8,0xc0,10};
    feed(0,p,sizeof(p)-1);
    p[2]=9;feed(0,p,sizeof(p));p[2]=10;
    present[0]=0;feed(0,p,sizeof(p));present[0]=1;
    feed(0,p,sizeof(p));
    bind(0,1);
    p[0]=0x0a;feed(0,p,sizeof(p));
    feed(0,p,sizeof(p));feed(0,p,sizeof(p));feed(0,p,sizeof(p));
    ws63_feature_rx_trace trace;
    irq=1;assert(ws63_native_llcp_feature_rx_trace(&trace)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_llcp_feature_rx_trace(NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_llcp_feature_rx_trace(&trace)==AUDIO_OK && trace.count==4 && trace.overflow==1);
    assert(trace.entry[0].generation==0 && trace.entry[0].acb==1 && trace.entry[0].opcode==0x0b);
    assert(trace.entry[1].generation==1 && trace.entry[1].acb==1 && trace.entry[1].opcode==0x0a);
    assert(trace.entry[1].role==0 && trace.entry[1].peer_type==lm[0][68] &&
        !memcmp(trace.entry[1].peer,peer[0],6) && !memcmp(trace.entry[1].features,p+3,10));
    ws63_open_rx_trace open;
    assert(ws63_native_llcp_open_rx_trace(&open)==AUDIO_OK && !open.count && !open.overflow);
    assert(fallback==8 && ws63_native_llcp_close(1)==AUDIO_OK);
}

static void vendor_open_trace(void)
{
    uint8_t precursor[60]={0xb0,0,56,0,8,1,[33]=1};
    const uint8_t second[]={0xb1,0,2,0,8,1};
    uint8_t oversize[WS63_VENDOR_OPEN_RX_MAX+1]={0xb0,0,WS63_VENDOR_OPEN_RX_MAX-3,0};
    uint8_t proposal[36]={0xb2,0,33};
    const uint8_t unknown_reply[]={0x0c,0,2,0xb4,0};
    ws63_vendor_open_rx_trace trace;
    for(unsigned i=3;i<sizeof(proposal);++i)proposal[i]=(uint8_t)(0xa0+i);
    setup();
    feed(1,proposal,sizeof(proposal)); /* No bound parent. */
    bind(1,1);
    feed(1,proposal,sizeof(proposal)); /* No SED protection. */
    put16(ws63_test_em+196*2+4,0x0f00);
    feed(1,proposal,sizeof(proposal)-1); /* Declaration exceeds borrowed range. */
    lm[1][69]++;
    feed(1,proposal,sizeof(proposal)); /* Different live peer. */
    lm[1][69]--;
    feed(1,precursor,3); /* Do not read the incomplete extended header. */
    precursor[3]=1;feed(1,precursor,sizeof(precursor));precursor[3]=0;
    feed(1,oversize,sizeof(oversize)); /* Even matching length stays with the original receiver. */
    feed(1,precursor,sizeof(precursor));
    feed(1,second,sizeof(second));
    feed(1,proposal,sizeof(proposal));
    feed(1,unknown_reply,sizeof(unknown_reply));
    feed(1,proposal,sizeof(proposal));
    assert(fallback==12 && !unknown && !mic && !rx_count);
    irq=1;assert(ws63_native_llcp_vendor_open_rx_trace(&trace)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_llcp_vendor_open_rx_trace(NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_llcp_vendor_open_rx_trace(&trace)==AUDIO_OK);
    assert(trace.count==4 && trace.ignored==7 && trace.overflow==1);
    assert(trace.entry[0].opcode==0xb0 && trace.entry[0].length==sizeof(precursor) &&
        !memcmp(trace.entry[0].packet,precursor,sizeof(precursor)));
    assert(trace.entry[1].opcode==0xb1 && trace.entry[1].length==sizeof(second) &&
        !memcmp(trace.entry[1].packet,second,sizeof(second)));
    const ws63_vendor_open_rx_record *p=&trace.entry[2];
    assert(p->generation==1 && p->acb==2 && p->role==1 && p->peer_type==lm[1][68] &&
           !memcmp(p->peer,peer[1],6) && p->protection==0x0f00 && p->length==sizeof(proposal));
    assert(p->opcode==0xb2 && p->related==0xb2 && !memcmp(p->packet,proposal,p->length));
    assert(trace.entry[3].opcode==0x0c && trace.entry[3].related==0xb4 &&
           !memcmp(trace.entry[3].packet,unknown_reply,sizeof(unknown_reply)));
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
}
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
static unsigned proposal_wakes;
void ws63_native_work_notify_proposal(void)
{
    assert(irq && !locks);
    ++proposal_wakes;
}
#endif
static void vendor_feed(const uint8_t *p,uint16_t n)
{
    uint8_t *em=ws63_test_em+800;
    memcpy(em,p,n);feed(1,em,n);memset(em,0xcc,n);
}

/* The last generation already owns the two protected B0/B2 admissions. Probe
 * observer coverage without substituting any handler for native fallback. */
static void vendor_map_coverage(uint32_t generation)
{
    ws63_vendor_map_rx m={0};
    uint8_t update[35]={9,2,32},parent[17]={0x13,0,14};
    unsigned before=fallback;
    assert(ws63_native_llcp_vendor_map_rx(2,generation,&m)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_vendor_map_rx(2,generation-1u,&m)==AUDIO_E_STALE);
    assert(ws63_native_llcp_vendor_map_rx(1,1,&m)==AUDIO_E_STALE);
    assert(ws63_native_llcp_vendor_map_rx(2,0,&m)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_llcp_vendor_map_rx(2,generation,&m)==AUDIO_E_CONTEXT);irq=0;
    vendor_feed(update,2); /* no opcode dereference or native call */
    lm_replaced=1;vendor_feed(update,sizeof(update));lm_replaced=0;
    feed(1,update,sizeof(update)); /* outside EM */
    vendor_mic=0;vendor_feed(update,sizeof(update));vendor_mic=1;
    vendor_feed(parent,sizeof(parent));parent[2]=0;vendor_feed(parent,sizeof(parent));
    vendor_feed(update,sizeof(update));vendor_feed(update,3);
    update[2]=31;vendor_feed(update,sizeof(update));
    const uint16_t related[]={0x13,0x209,0x203};
    uint8_t reply[6]={0};
    for(unsigned i=0;i<3;i++) {
        put16(reply+3,related[i]);
        reply[0]=3;reply[2]=3;vendor_feed(reply,6);
        reply[0]=0x0c;reply[2]=2;vendor_feed(reply,5);
    }
    vendor_feed(reply,3);
    assert(fallback==before+15 && !locks && !callbacks && !send_count && !allocated);
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_map_rx(2,generation,&m)==AUDIO_OK);
    assert(m.generation==generation && m.acb==2 && m.retired && !m.overflow &&
           m.entries==18 && m.stale==1 && m.short_rx==1 && m.outside==1 && m.unprotected==1 &&
           m.protected_rx==14 && m.delegated==12 && m.armed==14 && m.after_b2==12);
    assert(m.op13==2 && m.bad13==1 && m.ref13 && m.op209==3 && m.ref209==m.ref13 &&
           m.len209==35 && m.decl209==32 && m.not35==1 && m.not32==1);
    assert(m.r03_13==1 && m.r0c_13==1 && m.r03_209==1 && m.r0c_209==1 &&
           m.r03_203==1 && m.r0c_203==1 && m.bad_reply==1);
    bind(1,generation+1u);
    assert(ws63_native_llcp_vendor_map_rx(2,generation,&m)==AUDIO_E_STALE);
    for(unsigned i=0;i<=UINT16_MAX;i++)vendor_feed(update,sizeof(update));
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_map_rx(2,generation+1u,&m)==AUDIO_OK);
    assert(m.overflow && m.entries==UINT16_MAX && m.op209==UINT16_MAX &&
           m.protected_rx==UINT16_MAX && m.delegated==UINT16_MAX && !m.armed && !m.after_b2 &&
           !m.op13 && !m.r03_13 && m.decl209==31 && m.not32==UINT16_MAX);
}

#ifdef WS63_AUDIO_VENDOR_FT2
#include "audio_ws63_profile.h"
/* Synthetic Host-only cases. Neither the injected residual nor the local
 * MCS6 profile claims a bmic timing measurement or a peer acknowledgement. */
static void vendor_ft2(void)
{
#ifdef WS63_AUDIO_VENDOR_FT2_GAP_US
    enum { gap=WS63_AUDIO_VENDOR_FT2_GAP_US, admitted=WS63_VENDOR_RADIO_MATCH };
#else
    enum { gap=125, admitted=WS63_VENDOR_RADIO_FT2_UNBOUND };
#endif
    enum { pilot=WS63_AUDIO_VENDOR_FT2_PILOT, ticks=pilot==0?11:10,
           total=ticks*250, span=total+750, phy=pilot==0?0x05:0xa5,
           layout=WS63_VENDOR_RADIO_FT2_LAYOUT };
    static const struct { uint8_t b0,b2,mask,stage; } changes[]={
        {48,0,1,0},{48,0,16,0},{49,0,1,0},{49,0,4,0},{49,0,16,0},{49,0,64,0},
        {49,0,0xa0,0}, /* the other otherwise legal pilot */
        {48,0,0x11,0},{21,0,1,layout},{22,0,1,layout},
        {56,0,(ticks^(ticks-1))<<4,WS63_VENDOR_RADIO_PROFILE},
        {58,0,ticks^(ticks-1),WS63_VENDOR_RADIO_PROFILE},
        {56,0,(ticks^(ticks+1))<<4,layout},{58,0,ticks^(ticks+1),layout},
        {35,0,1,layout},{42,0,1,layout},{47,0,0x40,layout},
        {37,0,1,layout},{40,0,1,layout},{41,0,1,layout},{57,0,0x80,layout},{59,0,2,layout},
        {0,10,8,layout},{0,35,1,layout},{0,11,2,WS63_VENDOR_RADIO_MAP},
        {37,39,124,layout},{37,39,250,layout}, /* paired but out of range */
#ifdef WS63_AUDIO_VENDOR_FT2_GAP_US
        {37,39,gap==125?126:125,layout}, /* legal geometry, different stock pin */
#endif
        {0,0,0,admitted}
    };
    size_t count=0;
    const audio_ws63_radio_entry *rows=audio_ws63_radio_catalog(&count);
    assert(count==2 && rows[0].kind==AUDIO_WS63_RADIO_GFSK1M &&
        rows[1].kind==AUDIO_WS63_RADIO_FT2_2M_MCS6 && rows[1].frame==1 &&
        rows[1].bandwidth==1 && rows[1].pilot==pilot && !rows[1].crc_type);
    assert(AUDIO_WS63_RADIO_CATALOG_VERSION==(pilot?4:3) && AUDIO_WS63_RADIO_FRAME_MASK==3 &&
        AUDIO_WS63_RADIO_BW_MASK==3 && AUDIO_WS63_RADIO_PILOT_MASK==(8|(1u<<pilot)));
    audio_iob_direction d={.frame=1,.bandwidth=1,.pilot=pilot,.feedback=26,.pdu_max=327,.storage_bytes=331};
    uint32_t us=0;
    assert(audio_ws63_radio_airtime(NULL,&d,&us)==AUDIO_OK && us==(pilot?1012u:1183u));
    us=42;
    for(unsigned i=0;i<7;i++) {
        audio_iob_direction bad=d;
        switch(i) {
            case 0:bad.pilot=pilot?0:2;break;
            case 1:bad.bandwidth=2;break;
            case 2:bad.frame=0;break;
            case 3:bad.crc_type=1;break;
            case 4:bad.storage_bytes=327;break;
            case 5:bad.pdu_max=320;bad.storage_bytes=324;break;
            default:bad.feedback=6;break;
        }
        assert(audio_ws63_radio_airtime(NULL,&bad,&us)==AUDIO_E_UNSUPPORTED && us==42);
    }
    setup();bind(0,1);vendor_mic=1;
    uint8_t *sed=ws63_test_em+196*2;
    put16(sed+4,0x0f00);put16(sed+10,0x1234);put16(sed+12,0);
    sync_remote=0x72b4-40;sync_local=500;sync_fine=0;
    uint8_t map[10];memcpy(map,wire_map,10);map[2]&=0xbfu;
    memcpy(lm[1]+95,map,10);
    audio_as_configuration ap[2]={{.present=7,.format=audio_pcm_16k(10000),
        .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=8}}};
    ap[1]=ap[0];
    for(unsigned i=0;i<sizeof(changes)/sizeof(changes[0]);i++) {
        const uint32_t gen=2u+i;
        bind(1,gen);
        assert(ws63_native_llcp_vendor_arm(2,gen,8,0,10000,320)==AUDIO_OK);
        uint8_t b0[60]={0xb0,0,56,0,8,0,80,0,0x24,0x50,0xdd,0xd0,0x50,0xdd,0xd0,
            0x10,0x27,0,0x71,2,0x11,1,1,1,2,3,4,1,2,3,4,0,0,1,0,total&255,total>>8,gap,0,gap,0,
            1,total&255,total>>8,0,total&255,total>>8,0,0x11,phy,
            0x40,1,0x28,0x1c,0x85,0xa3,ticks<<4,0,ticks,0};
        uint8_t b2[36]={0xb2,0,33,8,0,0,0xb4,0x72},event[12]={0};
        memcpy(b2+11,map,10);
        if(changes[i].b0 && changes[i].b2)b0[37]=b0[39]=changes[i].mask;
        else if(changes[i].b0)b0[changes[i].b0]^=changes[i].mask;
        else if(changes[i].b2)b2[changes[i].b2]^=changes[i].mask;
        put16(event+8,(uint16_t)(10u+i));
        sync_update=1;irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
        ws63_native_llcp_map_record(2,env[1],lm[1],(uint16_t)(20u+i),WS63_MAP_LATE,sync_remote-1,map,map,1);
        vendor_feed(b0,sizeof(b0));vendor_feed(b2,sizeof(b2));
        ws63_vendor_context_report st;
        assert(ws63_native_llcp_poll()==AUDIO_OK);
        assert(ws63_native_llcp_vendor_context(2,gen,&st)==AUDIO_OK && !st.epoch && !st.first_checks);
        assert(st.radio.stage==changes[i].stage);
        if(!changes[i].stage)assert(!st.precursor && !st.proposal && st.rejected==2);
        else assert(st.proposal && !st.rejected && st.radio.frame==1 && st.radio.bandwidth==1 && st.radio.pilot==pilot);
        audio_iob_wire w={.instant=42};
        if(st.radio.stage!=WS63_VENDOR_RADIO_MATCH) {
            const audio_result expected=(!changes[i].stage || st.radio.stage==WS63_VENDOR_RADIO_MAP)?
                AUDIO_E_DATA:AUDIO_E_UNSUPPORTED;
            assert(ws63_vendor_open_plan(2,gen,7,clock_us,ap,&w)==expected && w.instant==42);
            assert(ws63_native_llcp_vendor_context(2,gen,&st)==AUDIO_OK && !st.epoch && !st.first_checks);
        } else {
            assert(st.radio.result==AUDIO_OK && st.radio.phase_us==5000 && st.radio.reservation_ticks==2*ticks+4);
            assert(ws63_vendor_open_plan(2,gen,7,clock_us+1,ap,&w)==AUDIO_E_STALE && w.instant==42);
            assert(ws63_vendor_open_plan(2,gen,7,clock_us,ap,&w)==AUDIO_OK);
            assert(w.first_bw==1 && w.second_bw==1 && w.first_frame==1 && w.second_frame==1 &&
                   w.first_pilot==pilot && w.second_pilot==pilot && w.first_max_time==ticks && w.second_max_time==ticks &&
                   w.first_flush==1 && w.second_flush==1 && w.event_interval==2*ticks && w.group_interval==80);
            ws63_first_map first={.generation=gen,.acb=2,.valid=1,.span_us=span,
                .revision=st.radio.map_revision,.instant=st.radio.map_instant};
            memcpy(first.sed_map,st.radio.parent_sed_map,10);
            assert(ws63_vendor_first_guard(2,gen,7,&w,&first)==AUDIO_OK);
            assert(ws63_vendor_first_guard(2,gen-1u,7,&w,&first)==AUDIO_E_STALE);
            assert(ws63_vendor_first_guard(2,gen,8,&w,&first)==AUDIO_E_STALE);
            audio_iob_wire bad=w;bad.first_frame=0;
            assert(ws63_vendor_first_guard(2,gen,7,&bad,&first)==AUDIO_E_STALE);
            bad=w;bad.second_pilot=3;
            assert(ws63_vendor_first_guard(2,gen,7,&bad,&first)==AUDIO_E_STALE);
            bad=w;bad.first_max_time++;
            assert(ws63_vendor_first_guard(2,gen,7,&bad,&first)==AUDIO_E_STALE);
            bad=w;bad.first_flush=2;
            assert(ws63_vendor_first_guard(2,gen,7,&bad,&first)==AUDIO_E_STALE);
            first.span_us=4000;
            assert(ws63_vendor_first_guard(2,gen,7,&w,&first)==AUDIO_E_STALE);
            first.span_us=span;
            assert(ws63_vendor_first_guard(2,gen,7,&w,&first)==AUDIO_OK);
#ifdef WS63_AUDIO_VENDOR_B2_MAP
            unsigned key=osal_irq_lock();
            assert(ws63_vendor_b2_map_check(2,gen,7,&first)==AUDIO_OK);
            osal_irq_restore(key);
            vendor_feed(b2,sizeof(b2));
            assert(ws63_vendor_first_guard(2,gen,7,&w,&first)==AUDIO_E_UNSUPPORTED);
#endif
        }
        assert(!callbacks && !send_count && !allocated && !locks && !irq);
        assert(ws63_native_llcp_close(2)==AUDIO_OK);
        assert(ws63_native_llcp_vendor_context(2,gen,&st)==AUDIO_OK && st.retired && st.radio.stage==changes[i].stage);
    }
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
}
#endif

static void vendor_context(void)
{
    /* Real ingress packets from the 2026-12-07 two-board control run. */
    const uint8_t b0[]={
        0xb0,0x00,0x38,0x00,0x08,0x00,0x50,0x00,0x24,0x50,0xdd,0xd0,0x50,0xdd,0xd0,
        0x10,0x27,0x00,0x71,0x02,0x11,0x01,0x01,0xf9,0x4a,0xa3,0x65,0xf9,0x4a,0xa3,
        0x65,0x00,0x00,0x01,0x00,0x70,0x17,0xf6,0x00,0xf6,0x00,0x01,0x70,0x17,0x00,
        0x70,0x17,0x00,0x00,0xf0,0x40,0x01,0x28,0x1c,0x85,0xa3,0x80,0x01,0x18,0x00,
    };
    const uint8_t b2[]={
        0xb2,0x00,0x21,0x08,0x00,0x00,0xb4,0x72,0x00,0x00,0x00,0xfe,0xff,0x8f,0xbf,
        0xff,0xff,0xff,0xbf,0xff,0x3f,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00,
        0x00,0x00,0x00,0x00,0x00,0x00,
    };
    ws63_vendor_context_report status;
    setup();bind(0,1);bind(1,2);
    put16(ws63_test_em+196*2+4,0x0f00);
    assert(ws63_native_llcp_vendor_arm(1,1,8,0,10000,320)==AUDIO_E_STATE);
    assert(ws63_native_llcp_vendor_arm(2,2,8,0,5000,160)==AUDIO_E_UNSUPPORTED);
    assert(ws63_native_llcp_vendor_arm(2,1,8,0,10000,320)==AUDIO_E_STALE);
    assert(ws63_native_llcp_vendor_arm(2,2,8,0,10000,320)==AUDIO_E_SECURITY);
    vendor_feed(b0,sizeof(b0));assert(fallback==1);
    vendor_mic=1;clock_us=7;
    tid=99;assert(ws63_native_llcp_vendor_arm(2,2,8,0,10000,320)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_vendor_arm(2,2,8,0,10000,320)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_arm(2,2,8,0,10000,320)==AUDIO_E_BUSY);
    feed(1,b0,sizeof(b0)); /* Host memory cannot stand in for an RX packet. */
    vendor_feed(b0,3);vendor_feed(b2,sizeof(b2));
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && status.rejected==3 &&
        status.last_error==AUDIO_E_STATE && !status.precursor && !status.proposal);

    uint8_t other[sizeof(b0)];memcpy(other,b0,sizeof(other));
    other[4]=9;vendor_feed(other,sizeof(other));other[4]=8;
    other[50]^=1;vendor_feed(other,sizeof(other));other[50]^=1;
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    /* The early B2 woke the task, but was rejected without B0. */
    assert(proposal_wakes==1 && !status.b2_queued_us);
    clock_us=27;
#endif
    vendor_feed(b0,sizeof(b0));vendor_feed(b2,sizeof(b2));
    vendor_feed(b2,sizeof(b2)); /* Existing parent FIFO bound. */
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && !status.precursor);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    assert(proposal_wakes==2 && !status.b2_taken_us);
    clock_us=39;
#endif
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && status.precursor && status.proposal &&
        status.group_ticks==80 && status.sdu_g==320 && status.sdu_t==320 && status.instant==0x72b4 &&
        status.rejected==6 && status.last_error==AUDIO_E_UNSUPPORTED && !status.member && !status.retired);
    assert(status.radio.shared_pid==0xd0dd50 && status.radio.period_us[0]==10000 &&
        status.radio.period_us[1]==10000 && status.radio.pdu_bytes[0]==327 &&
        status.radio.pdu_bytes[1]==327 && status.radio.slot_ticks[0]==24 &&
        status.radio.slot_ticks[1]==24 && !memcmp(status.radio.peer_map,b2+11,10));
    assert(status.radio.crc_type==0 && status.radio.crc_raw[0]==0x65a34af9u &&
        status.radio.crc_raw[1]==0x65a34af9u && status.radio.crc_initial==0xa34af9u);
    assert(status.radio.stage!=WS63_VENDOR_RADIO_UNCHECKED && status.radio.result!=AUDIO_OK);

    vendor_feed(b0,sizeof(b0));vendor_feed(b2,sizeof(b2));
    other[23]^=1;vendor_feed(other,sizeof(other));
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && status.duplicates==2 &&
        status.last_error==AUDIO_E_BUSY && status.rejected==7);
    vendor_feed(b2,sizeof(b2));vendor_mic=0;
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && status.rejected==8 && status.last_error==AUDIO_E_SECURITY);
    vendor_mic=1;clock_us=2000007;
    vendor_feed(b2,sizeof(b2));assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && status.rejected==9 && status.last_error==AUDIO_E_TIMEOUT);
    vendor_feed(b2,sizeof(b2)); /* Retire while a candidate is in the FIFO. */
    assert(ws63_native_llcp_close(2)==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,2,&status)==AUDIO_OK && status.retired && status.rejected==9);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    assert(proposal_wakes==2 && status.b2_queued_us==27 && status.b2_taken_us==39);
#endif
    ws63_llcp_stats s;ws63_native_llcp_get_stats(&s);
    assert(!s.queued && !s.delivered && !callbacks && !send_count && !allocated && fallback==1);
    bind(1,3);
    assert(ws63_native_llcp_vendor_arm(2,3,8,0,10000,320)==AUDIO_OK);
    vendor_feed(b2,sizeof(b2));assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK && !status.proposal && status.last_error==AUDIO_E_STATE);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    assert(proposal_wakes==3 && !status.b2_queued_us && !status.b2_taken_us);
#endif
    const unsigned fields[]={10,15,19,53,55,56,58,23,30,31};
    for(unsigned i=0;i<sizeof(fields)/sizeof(fields[0]);i++) {
        memcpy(other,b0,sizeof(b0));other[fields[i]]^=(i==3?4u:i==5?16u:1u);
        vendor_feed(other,sizeof(other));assert(ws63_native_llcp_poll()==AUDIO_OK);
        assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK && !status.precursor &&
            !status.radio.shared_pid && !status.radio.crc_raw[0] && !status.radio.crc_raw[1] &&
            status.last_error==AUDIO_E_UNSUPPORTED);
    }
    /* The T SDU starts at bit 413. Bits 424..425 are its high bits,
     * followed by the first PDU field at bit 426 of the complete B0. */
    for(unsigned high=1;high<=3;high++) {
        memcpy(other,b0,sizeof(b0));other[53]|=(uint8_t)high;
        vendor_feed(other,sizeof(other));assert(ws63_native_llcp_poll()==AUDIO_OK);
        assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK &&
            !status.precursor && !status.radio.shared_pid && !status.sdu_g && !status.sdu_t &&
            status.last_error==AUDIO_E_UNSUPPORTED);
    }
    const uint16_t bad_phy[]={0xf001,0xf010,0xf100,0xf400,0xfa00,0xb000,0xe000};
    for(unsigned i=0;i<sizeof(bad_phy)/sizeof(bad_phy[0]);i++) {
        memcpy(other,b0,sizeof(other));put16(other+48,bad_phy[i]);
        vendor_feed(other,sizeof(other));assert(ws63_native_llcp_poll()==AUDIO_OK);
        assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK &&
               !status.precursor && status.last_error==AUDIO_E_UNSUPPORTED);
    }
    vendor_feed(b0,sizeof(b0));assert(ws63_native_llcp_poll()==AUDIO_OK);
    uint8_t bad_map[sizeof(b2)];memcpy(bad_map,b2,sizeof(b2));bad_map[10]=1;
    vendor_feed(bad_map,sizeof(bad_map));assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK && !status.proposal &&
        status.last_error==AUDIO_E_UNSUPPORTED);
    bad_map[10]=0;memset(bad_map+11,0,10);
    vendor_feed(bad_map,sizeof(bad_map));bad_map[11]=1;vendor_feed(bad_map,sizeof(bad_map));
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK && !status.proposal &&
        status.rejected==24 && status.last_error==AUDIO_E_DATA);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    unsigned before_rejects=proposal_wakes;
    vendor_mic=0;vendor_feed(b2,sizeof(b2));vendor_mic=1;
    vendor_feed(b2,sizeof(b2)-1);
    for(unsigned pos=3;pos<=5;++pos) {
        memcpy(other,b2,sizeof(b2));other[pos]^=1;
        vendor_feed(other,sizeof(b2));
    }
    assert(proposal_wakes==before_rejects && ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK && !status.proposal && status.rejected==29);
#endif

    /* A real LLCP copy with a fixture supplying a fresh controller
     * association, a settled map and the SED conversion/readback. */
    uint8_t event[12]={0};
    uint8_t clean_map[10];memcpy(clean_map,wire_map,sizeof(clean_map));clean_map[2]&=0xbfu;
    memcpy(lm[1]+95,clean_map,sizeof(clean_map));
    put16(event+8,10);sync_remote=0x72b4-104;sync_local=500;sync_fine=0;
    sync_update=1;irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    ws63_native_llcp_map_record(2,env[1],lm[1],19,WS63_MAP_LATE,sync_remote-1,clean_map,clean_map,1);
    memcpy(bad_map,b2,sizeof(bad_map));memcpy(bad_map+11,clean_map,sizeof(clean_map));bad_map[11]^=2;
    vendor_feed(bad_map,sizeof(bad_map));assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_OK && status.proposal &&
        status.radio.stage==WS63_VENDOR_RADIO_MAP && status.radio.result==AUDIO_E_DATA &&
        status.radio.phase_us==3000 && status.radio.local_begin==600 &&
        status.radio.reservation_ticks==52 && status.radio.map_revision==1 &&
        status.radio.map_instant==sync_remote-1);
    assert(ws63_native_llcp_close(2)==AUDIO_OK);bind(1,4);
    assert(ws63_native_llcp_vendor_arm(2,4,8,0,10000,320)==AUDIO_OK);
    put16(event+8,11);sync_remote+=80;sync_local+=80;
    sync_update=1;irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
    ws63_native_llcp_map_record(2,env[1],lm[1],20,WS63_MAP_LATE,sync_remote-1,clean_map,clean_map,1);
    memcpy(bad_map+11,clean_map,sizeof(clean_map));
    vendor_feed(b0,sizeof(b0));
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    /* First slot is rejected by the Host. Preserve the second slot's time,
     * even when its observation is missing. Do not drop the proposal. */
    memcpy(other,bad_map,sizeof(bad_map));other[10]|=1;
    vendor_feed(other,sizeof(bad_map));
    uint64_t saved=clock_us;clock_us=0;
#endif
    vendor_feed(bad_map,sizeof(bad_map));
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    clock_us=saved;
#endif
    assert(ws63_native_llcp_poll()==AUDIO_OK);
    assert(ws63_native_llcp_vendor_context(2,4,&status)==AUDIO_OK && status.proposal &&
        status.radio.stage==WS63_VENDOR_RADIO_MATCH && status.radio.result==AUDIO_OK &&
        status.radio.local_begin==600 && !memcmp(status.radio.parent_sed_map,hardware_map,10));
    assert(evt_task_gle_acb_destory(2)==17);
    assert(ws63_native_llcp_vendor_context(2,4,&status)==AUDIO_OK && status.retired && status.proposal);
#ifdef WS63_AUDIO_VENDOR_B2_WAKE
    assert(!status.b2_queued_us && status.b2_taken_us==saved && status.rejected==1);
    assert(status.b2_queued_ref && status.b2_taken_ref==status.b2_queued_ref);
#endif
    assert(ws63_native_llcp_vendor_context(2,3,&status)==AUDIO_E_STALE);
    /* Mutate only the negotiated PHY and exact slot values. This is a C
     * fixture for ingress and admission, with no native installation. */
    const uint8_t slot_ticks[]={12,24,13};
    const ws63_vendor_radio_stage stages[]={WS63_VENDOR_RADIO_PROFILE,WS63_VENDOR_RADIO_WINDOW,WS63_VENDOR_RADIO_MATCH};
    const audio_result results[]={AUDIO_E_UNSUPPORTED,AUDIO_E_RESOURCE,AUDIO_OK};
    sync_remote=0x72b4-40;
    present[1]=1;
    const unsigned profiles=sizeof(slot_ticks)/sizeof(slot_ticks[0]);
    unsigned runs=profiles;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
    /* Repeat the admitted fixture for four independent update barriers. */
    runs+=4;
#endif
    for(unsigned run=0;run<runs;run++) {
        const unsigned i=run<profiles?run:profiles-1u;
        const uint32_t generation=5u+run;
        if(run<profiles)assert(ws63_native_llcp_close(2)==AUDIO_OK);
        bind(1,generation);
        assert(ws63_native_llcp_vendor_arm(2,generation,8,0,10000,320)==AUDIO_OK);
        /* Same profile, fresh ACB observation. A duplicate event is not
         * allowed to supply a new generation with a time reference. */
        put16(event+8,(uint16_t)(12u+run));
        sync_update=1;irq=1;evt_task_gle_acb_save_time_info(env[1],event);irq=0;sync_update=0;
        ws63_native_llcp_map_record(2,env[1],lm[1],(uint16_t)(21u+run),WS63_MAP_LATE,sync_remote-1,
                                    clean_map,clean_map,1);
        memcpy(other,b0,sizeof(b0));other[49]=0xf5;
        other[56]=(uint8_t)((other[56]&15u)|((slot_ticks[i]&15u)<<4));
        other[57]=(uint8_t)((other[57]&0xe0u)|(slot_ticks[i]>>4));
        other[58]=slot_ticks[i];
#ifdef WS63_AUDIO_VENDOR_INSTALL
        /* bmic 2 MHz AP timing bytes in the Dec 7 first-event capture.
         * PID, seed, instant and parent map still come from this fixture. */
        const uint8_t timing[]={0xb2,0x0c,0xf8,0,0xf8,0,1,0xb2,0x0c,0,0xb2,0x0c,0};
        memcpy(other+35,timing,sizeof(timing));
#endif
        vendor_feed(other,sizeof(other));vendor_feed(bad_map,sizeof(bad_map));
        assert(ws63_native_llcp_poll()==AUDIO_OK);
        assert(ws63_native_llcp_vendor_context(2,generation,&status)==AUDIO_OK && status.proposal &&
               status.radio.frame==0 && status.radio.bandwidth==1 && status.radio.pilot==3 &&
               status.radio.stage==stages[i] && status.radio.result==results[i] &&
               status.radio.slot_ticks[0]==slot_ticks[i] && status.radio.slot_ticks[1]==slot_ticks[i]);
        if(i==2)assert(status.radio.phase_us==5000 && status.radio.reservation_ticks==30);
#ifdef WS63_AUDIO_VENDOR_INSTALL
        audio_as_configuration ap[2];
        ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(10000),
            .qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=8}};
        ap[1]=ap[0];
        audio_iob_wire w={.instant=42};
        uint8_t *sed=ws63_test_em+196*2;
        put16(sed+10,0x9f03);put16(sed+12,0x1b00);
        if(i<2) {
            assert(ws63_vendor_open_plan(2,generation,7,clock_us,ap,&w)==results[i] && w.instant==42);
            continue;
        }
        assert(ws63_vendor_open_plan(2,generation,7,clock_us+1,ap,&w)==AUDIO_E_STALE);
        ap[1].qos.set_id=9;
        assert(ws63_vendor_open_plan(2,generation,7,clock_us,ap,&w)==AUDIO_E_UNSUPPORTED && w.instant==42);
        ap[1]=ap[0];
        assert(ws63_vendor_open_plan(2,generation,7,clock_us,ap,&w)==AUDIO_OK);
        assert(w.first_id==status.radio.shared_pid && w.first_crc==0x9f03 && w.second_crc==w.first_crc &&
               w.first_bw==1 && w.second_bw==1 && w.event_interval==26 && w.instant==status.instant);
        assert(ws63_vendor_open_plan(2,generation,8,clock_us,ap,&w)==AUDIO_E_STALE);
        ws63_first_map first={.generation=generation,.acb=2,.valid=1,.span_us=4000,
            .revision=status.radio.map_revision,.instant=status.radio.map_instant};
        memcpy(first.sed_map,status.radio.parent_sed_map,10);
        assert(ws63_vendor_first_guard(2,generation,7,&w,&first)==AUDIO_OK);
#ifdef WS63_AUDIO_VENDOR_B2_MAP
        /* An event can occur beyond the original OPEN timeout, on another
         * task, but never with a different group owner, parent or lease. */
        uint64_t at_open=clock_us;
        clock_us+=3000000;irq=1;tid=99;
        unsigned key=osal_irq_lock();
        assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_OK);
        assert(ws63_vendor_b2_map_check(2,generation-1u,7,&first)==AUDIO_E_STALE);
        assert(ws63_vendor_b2_map_check(2,generation,8,&first)==AUDIO_E_STALE);
        assert(ws63_vendor_b2_map_check(2,generation,0,&first)==AUDIO_E_STALE);
        first.instant++;
        assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_E_STALE);
        first.instant--;first.sed_map[4]^=1;
        assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_E_STALE);
        first.sed_map[4]^=1;vendor_mic=0;
        assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_E_SECURITY);
        vendor_mic=1;
        osal_irq_restore(key);tid=15;irq=0;clock_us=at_open;
        if(run+1u<runs) {
            const uint8_t parent[17]={0x13,0,14},update[35]={9,2,32},b4[3]={0xb4,0,0};
            vendor_feed(parent,sizeof(parent));
            key=osal_irq_lock();
            assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_OK);
            osal_irq_restore(key);
            switch(run-(profiles-1u)) {
                case 0:vendor_feed(update,sizeof(update));break;
                case 1:vendor_feed(b4,sizeof(b4));break;
                case 2:vendor_feed(other,sizeof(other));break;
                default:vendor_feed(bad_map,sizeof(bad_map));break;
            }
            key=osal_irq_lock();
            assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_E_UNSUPPORTED);
            osal_irq_restore(key);
            assert(ws63_vendor_first_guard(2,generation,7,&w,&first)==AUDIO_E_UNSUPPORTED);
            assert(ws63_native_llcp_close(2)==AUDIO_OK);
            ws63_vendor_map_rx history;
            assert(ws63_native_llcp_vendor_map_rx(2,generation,&history)==AUDIO_OK &&
                   history.retired && history.group_checks==2 && !history.overflow &&
                   history.group_updates==(1u<<(run-(profiles-1u))));
            key=osal_irq_lock();
            assert(ws63_vendor_b2_map_check(2,generation,7,&first)==AUDIO_E_STALE);
            osal_irq_restore(key);
            continue;
        }
#endif
        assert(ws63_vendor_first_guard(2,generation,8,&w,&first)==AUDIO_E_STALE);
        first.sed_map[3]^=1;
        assert(ws63_vendor_first_guard(2,generation,7,&w,&first)==AUDIO_E_STALE);
        first.sed_map[3]^=1;sed[10]^=1;
        assert(ws63_vendor_first_guard(2,generation,7,&w,&first)==AUDIO_E_STALE);
        sed[10]^=1;vendor_mic=0;
        assert(ws63_vendor_first_guard(2,generation,7,&w,&first)==AUDIO_E_SECURITY);
        vendor_mic=1;
#endif
    }
    assert(!callbacks && !send_count && !allocated);
    vendor_map_coverage(4u+runs);
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
}
#endif
#endif
int main(int argc,char **argv)
{
#ifdef WS63_AUDIO_VENDOR_B0_PROBE
    if(argc==2 && !strcmp(argv[1],"vendor-b0-probe")) { vendor_b0_probe();return 0; }
#ifdef WS63_AUDIO_VENDOR_B2_PROBE
    if(argc==2 && !strcmp(argv[1],"vendor-b2-probe")) { vendor_b2_probe();return 0; }
#endif
#endif
#ifdef WS63_AUDIO_VENDOR_B0_TX_LENGTH
    if(argc==2 && !strcmp(argv[1],"vendor-b0-tx-length")) { vendor_b0_tx_length();return 0; }
#endif
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
    if(argc==2 && !strcmp(argv[1],"features")) { feature_exchange_trace();return 0; }
    if(argc==2 && !strcmp(argv[1],"vendor-open")) { vendor_open_trace();return 0; }
#ifdef WS63_AUDIO_QUERY_VENDOR_CONTEXT
#ifdef WS63_AUDIO_VENDOR_FT2
    if(argc==2 && !strcmp(argv[1],"vendor-ft2")) { vendor_ft2();return 0; }
#endif
    if(argc==2 && !strcmp(argv[1],"vendor-context")) { vendor_context();return 0; }
#endif
#endif
    if(argc==2) { assert(argv[1][0]>='1' && argv[1][0]<='7' && !argv[1][1]);parent_failure_case((unsigned)(argv[1][0]-'0'));return 0; }
#ifdef WS63_AUDIO_UPDATE_MAP_TEST
    update_map_arbitration();return 0;
#endif
    setup();bind(0,1);bind(1,2);audio_iob_wire v=value();
    assert(ws63_native_llcp_peer_quiescent(peer[0],1)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_peer_quiescent(peer[0],2)==AUDIO_E_STALE);
    irq=1;assert(ws63_native_llcp_peer_quiescent(peer[0],1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(ws63_native_llcp_peer_quiescent(peer[0],1)==AUDIO_E_CONTEXT);tid=15;
    hide_native_peer=1;assert(ws63_native_llcp_peer_quiescent(peer[0],1)==AUDIO_E_BUSY);hide_native_peer=0;
    assert(ws63_native_llcp_quiescent(1,1)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_quiescent(1,2)==AUDIO_E_STALE);
    irq=1;assert(ws63_native_llcp_quiescent(1,1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(ws63_native_llcp_quiescent(1,1)==AUDIO_E_CONTEXT);tid=15;
    references();parents();task_clocks();
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
    controller_clocks();
#endif
#ifdef WS63_AUDIO_PCM_RX_LAST_GOOD
    retained_controller_clocks();
#endif
#if (defined(WS63_AUDIO_PCM_CLOCK_CAPTURE) || defined(WS63_AUDIO_PCM_RX_CLOCK_TRACE)) && !defined(WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK)
    clock_failure_captures();
#if defined(WS63_AUDIO_PCM_CLOCK_DEADLINE) || defined(WS63_AUDIO_PCM_RX_CLOCK_BUDGET)
    clock_deadline_policy();
#endif
#endif
    event_times();map_records();map_rx_journal();acb_rx_batches();
    assert(ws63_native_llcp_send(2,0x22,&v)==AUDIO_E_STATE); /* T cannot originate */
    tid=16;assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_E_CONTEXT);
    assert(ws63_native_llcp_poll()==AUDIO_E_CONTEXT);tid=15;
    fail_alloc=1;assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_E_NO_CREDIT);fail_alloc=0;
    assert(ws63_native_llcp_tx_quiescent(1,1)==AUDIO_OK);
    assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_E_BUSY); /* locally idle is not retired */
    assert(ws63_native_llcp_parent_retired(1,2)==AUDIO_E_STALE);
    assert(ws63_native_llcp_parent_retired(1,0)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_E_CONTEXT);tid=15;
    assert(ws63_native_llcp_tx_quiescent(1,2)==AUDIO_E_STALE);
    assert(ws63_native_llcp_send(1,0x22,&v)==AUDIO_OK && send_count==1 && last_length==59);
    assert(ws63_native_llcp_tx_quiescent(1,1)==AUDIO_E_BUSY);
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
    assert(ws63_native_llcp_tx_quiescent(1,1)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_poll()==AUDIO_OK && acks==1 && last_generation==1);
    assert(ws63_native_llcp_tx_quiescent(1,1)==AUDIO_OK);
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
    unsigned closed_reads=radio_reads;task_clock_rejected(2,2,AUDIO_E_STATE);assert(radio_reads==closed_reads);
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
    audio_radio_task_sample cc;ws63_controller_clock_trace cc_trace;
    assert(ws63_native_llcp_controller_clock(2,2,&cc,&cc_trace)==AUDIO_E_STATE);
#endif
    feed(1,sent,59);assert(unknown==3 && fallback==1);
    /* No forced native TX free on close. Real destroy releases the pending
     * ownership and same env pointer reuse cannot resurrect old ingress. */
    host[0][1]=1;
    assert(ws63_native_llcp_poll()==AUDIO_OK && faults==2);
    assert(ws63_native_llcp_close(1)==AUDIO_E_BUSY);
    task_clock_rejected(1,1,AUDIO_E_STATE);assert(radio_reads==closed_reads);
    irq=1;event_time_rejected(1,1,(audio_radio_instant){100,0},AUDIO_E_STATE);irq=0;
    assert(evt_task_gle_acb_destory(1)==17 && destroy==1);
    assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_OK);
    present[0]=1;assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_E_BUSY);present[0]=0;
    lm_linger[0]=1;assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_E_BUSY);lm_linger[0]=0;
    assert(!ws63_native_llcp_parent_alive(1,1) && parent_retire_before[1]==1 && parent_retire_after[1]==1);
    audio_radio_reference reference;
    assert(ws63_native_llcp_reference(1,1,&reference)==AUDIO_E_STATE);
    irq=1;event_time_rejected(1,1,(audio_radio_instant){100,0},AUDIO_E_STATE);irq=0;
    ws63_iob_parent parent;
    assert(ws63_native_llcp_parent(1,1,&parent)==AUDIO_E_STATE);
    /* Historical getter must work without dereferencing the destroyed native
     * objects; it grants no selection/admission rights. Exact outputs and
     * task/generation gates survive until explicit binding close only. */
    ws63_native_map_snapshot retained,retained_canary;audio_map_transition historical,historical_canary;
    memset(&retained_canary,0xa5,sizeof(retained_canary));memset(&historical_canary,0xa5,sizeof(historical_canary));
    unsigned reads_before=radio_reads;hide_native_peer=1;
    assert(ws63_native_llcp_map_retained(1,1,0,&retained,NULL)==AUDIO_OK && retained.revision==6);
    assert(ws63_native_llcp_map_retained(1,1,5,&retained,&historical)==AUDIO_OK && historical.revision==5 &&
        historical.instant==retained.instant && !memcmp(retained.new_map,historical.new_map,10));
    retained=retained_canary;historical=historical_canary;
    /* Prior injected non-monotonic revision6 has no trustworthy timeline
     * entry. The latest snapshot exists, but it cannot invent that entry. */
    assert(ws63_native_llcp_map_retained(1,1,6,&retained,&historical)==AUDIO_E_STALE);
    assert(ws63_native_llcp_map_retained(1,1,1,&retained,&historical)==AUDIO_E_STALE);
    assert(!memcmp(&retained,&retained_canary,sizeof(retained)) && !memcmp(&historical,&historical_canary,sizeof(historical)));
    assert(ws63_native_llcp_map_retained(1,2,0,&retained,NULL)==AUDIO_E_STALE);
    assert(ws63_native_llcp_map_retained(1,1,6,&retained,NULL)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_native_llcp_map_retained(1,1,0,&retained,NULL)==AUDIO_E_CONTEXT);irq=0;
    tid=99;assert(ws63_native_llcp_map_retained(1,1,0,&retained,NULL)==AUDIO_E_CONTEXT);tid=15;
    assert(radio_reads==reads_before && !memcmp(&retained,&retained_canary,sizeof(retained)));
    hide_native_peer=0;
    assert(ws63_native_llcp_close(1)==AUDIO_OK);
    assert(ws63_native_llcp_parent_retired(1,1)==AUDIO_E_STATE);
    assert(ws63_native_llcp_map_retained(1,1,0,&retained,NULL)==AUDIO_E_STATE);
    assert(ws63_native_llcp_quiescent(1,1)==AUDIO_OK);
    present[0]=1;host[0][1]=0;uint16_t h;uint8_t role;
    assert(ws63_native_llcp_quiescent(1,1)==AUDIO_E_BUSY); /* closed binding alone insufficient */
    assert(ws63_native_llcp_bind_peer(peer[0],1,cb,NULL,&h,&role)==AUDIO_E_STALE);
    bind(0,3);bind(1,4);
    assert(ws63_native_llcp_map_retained(1,1,0,&retained,NULL)==AUDIO_E_STALE);
    assert(ws63_native_llcp_map_retained(1,3,0,&retained,NULL)==AUDIO_E_BUSY);
#ifdef WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE
    assert(ws63_native_llcp_controller_clock(2,2,&cc,&cc_trace)==AUDIO_E_STALE);
    assert(ws63_native_llcp_controller_clock(2,4,&cc,&cc_trace)==AUDIO_E_BUSY && cc_trace.reason==WS63_CC_EMPTY &&
        !cc_trace.seen && !cc_trace.sequence);
#endif
    ws63_native_map_snapshot map;
    assert(ws63_native_llcp_map_snapshot(1,1,&map)==AUDIO_E_STALE);
    assert(ws63_native_llcp_map_snapshot(1,3,&map)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_parent(1,1,&parent)==AUDIO_E_STALE);
    assert(ws63_native_llcp_parent(1,3,&parent)==AUDIO_E_BUSY);
    assert(ws63_native_llcp_reference(1,3,&reference)==AUDIO_E_BUSY);
    irq=1;
    event_time_rejected(1,1,(audio_radio_instant){100,0},AUDIO_E_STALE);
    event_time_rejected(1,3,(audio_radio_instant){100,0},AUDIO_E_BUSY);
    irq=0;
    assert(ws63_native_llcp_reference(2,4,&reference)==AUDIO_E_BUSY);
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
#ifdef WS63_AUDIO_QUERY_NATIVE_OPEN
    ws63_open_rx_trace trace;
    irq=1;assert(ws63_native_llcp_open_rx_trace(&trace)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_native_llcp_open_rx_trace(NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_llcp_open_rx_trace(&trace)==AUDIO_OK);
    assert(trace.count==WS63_OPEN_RX_HEADERS && trace.overflow);
    assert(trace.entry[0].generation==2 && trace.entry[0].acb==2 && trace.entry[0].opcode==0x22 &&
           trace.entry[0].length==59 && trace.entry[0].declared==56 && trace.entry[0].expected==59 &&
           trace.entry[0].decision==WS63_OPEN_RX_QUEUED);
    assert(trace.entry[1].generation==1 && trace.entry[1].decision==WS63_OPEN_RX_IDENTITY);
    assert(trace.entry[2].length==58 && trace.entry[2].expected==59 &&
           trace.entry[2].decision==WS63_OPEN_RX_ENVELOPE);
    assert(trace.entry[3].decision==WS63_OPEN_RX_SECURITY);
    const uint8_t legacy[]={0xb2,0,0};
    unsigned original_fallback=fallback;
    feed(1,legacy,sizeof(legacy));assert(fallback==original_fallback+1);
#endif
    assert(ws63_native_llcp_peer_quiescent(peer[0],3)==AUDIO_E_BUSY); /* native host link still present */
    hide_native_peer=1;assert(ws63_native_llcp_peer_quiescent(peer[0],3)==AUDIO_OK);
    assert(ws63_native_llcp_peer_quiescent(NULL,3)==AUDIO_E_ARGUMENT);
    assert(ws63_native_llcp_peer_quiescent(peer[0],0)==AUDIO_E_ARGUMENT);
    tokens();open_map_arbitration();open_probe_before_cleanup();auto_update_tokens();
#ifdef WS63_AUDIO_UPDATE_CONTROL_TEST
    native_update_bridge();
#endif
    puts("Native LLCP bridge model PASS; no hardware ISO claim");return 0;
}
