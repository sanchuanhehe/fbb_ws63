#include "ws63_native_iob.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
uint8_t ws63_test_em[32768];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_gle_rx_desc_offset=0x2f3c,g_em_comm_rx_buff_size=1532;
uint8_t g_em_gle_rx_desc_count=6,g_em_comm_rx_buff_count=6,g_max_nb_active_link=16;
static uint8_t env[368],parent[368],lm[128],payload[7],expected[640];
static unsigned nesting,in_irq,freed,callbacks,msg_freed,fallback,step,queued,allocation_failure;
static unsigned acked,ack_fallback,rx_termination,rx_fallback;
static uint16_t length=320;
static uint8_t present=1;
unsigned int osal_irq_lock(void) { return nesting++; }
void osal_irq_restore(unsigned int k) { assert(nesting==k+1); nesting=k; }
int osal_in_interrupt(void) { return (int)in_irq; }
void *evt_task_comm_env_get(uint16_t h) { return h==3 && present ? env : h==1 ? parent : NULL; }
void *lm_comm_get_desc_env(uint16_t h) { return h==3 && present ? lm : NULL; }
uint8_t em_get_sed_type(uint16_t h) { return h==3 ? 9 : 8; }
uint16_t em_get_rx_buff_offset(uint8_t i) { assert(i<6); return 0x4000; }
uint16_t evt_task_gle_get_rx_length(uint16_t h,uint8_t i) { assert(h==3 && i<6); return length; }
void em_free_gle_rx_desc(uint8_t i)
{
    assert(i<6); uint8_t *p=ws63_test_em+g_em_gle_rx_desc_offset+72*i;
    assert(p[3]&0x80); p[3]&=0x7f; freed++; memset(ws63_test_em+0x4000,0xee,640);
}
void *fsm_msg_alloc(uint16_t size) { assert(!in_irq && size==7); return allocation_failure ? NULL : payload; }
void fsm_msg_buf_free(void *p) { assert(p); msg_freed++; }
void fsm_send_msg(uint32_t src,uint32_t dst,uint32_t ev,void *p)
{
    if (ev==0x6004c) { assert(src==0x2d0001 && dst==0x200003); rx_termination++; return; }
    assert(step==4); assert(src==0x200003 && dst==0x2d0001 && ev==0xb0006 && p==payload);
    const uint8_t vector[]={0x1e,0,0,0x56,0x34,0x12,17}; assert(!memcmp(p,vector,7)); queued++;
}
void fsm_send_basic_msg(uint32_t src,uint32_t dst,uint32_t ev)
{ assert(src==0x2d0001 && dst==0x200003 && ev==0xb0048); acked++; }
void evt_task_gle_acb_llcp_ack(uint32_t fsm,uint16_t opcode)
{ assert(fsm==0x2d0001 && opcode==0x1e); ack_fallback++; }
int __real_lm_gle_llcp_terminate_act(void *m) { assert(m); rx_fallback++; return 3; }
void fsm_trans_state_ext(void *p,uint8_t state,uint16_t line)
{ (void)line; assert(p==lm && state==77 && step==0); step++; }
void lm_gle_iob_del_all_srv_fsm(void *p) { assert(p==lm && step==1); step++; }
void fsm_msg_restore_to_head_ext(void *p,uint8_t task,uint16_t line)
{ (void)line; assert(p==lm+24 && task==42 && step==2); step++; }
void btc_timer_set(uint32_t ev,uint32_t dst,uint32_t duration)
{ assert(ev==0xb0044 && dst==0x200003 && duration==4000 && step==3); step++; }
int __real_hci_gle_rx_icb_data(void *m,uint16_t n) { (void)m;(void)n;fallback++;return 7; }
static void callback(const ws63_native_rx *r,void *u)
{
    (void)u; assert(!in_irq && !nesting && r->generation==11 && r->handle==3);
    assert(r->length==length && !memcmp(r->payload,expected,length));
    assert(ws63_test_em[0x4000]==0xee); callbacks++;
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll()==AUDIO_E_STATE);
}
static void fill(void)
{
    uint8_t *p=ws63_test_em+g_em_gle_rx_desc_offset;
    memset(p,0,72);p[3]=0x80;p[16]=125;memcpy(ws63_test_em+0x4000,expected,640);
}
static void interrupt_feed(void)
{ fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(env,0,NULL);in_irq=0; }
int main(void)
{
    env[6]=0x83;env[40]=3;lm[0]=3;lm[2]=0x20;lm[58]=0xa0;lm[59]=0x0f;
    for(unsigned i=0;i<640;i++) { expected[i]=(uint8_t)(i*37+11); }
    assert(ws63_native_iob_init(callback,NULL)==AUDIO_OK);
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    interrupt_feed();assert(freed==1 && !callbacks); assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==1);
    length=640;for(unsigned i=0;i<13;i++) { interrupt_feed(); }
    ws63_native_stats s;ws63_native_iob_stats(&s);assert(s.used==12 && s.overflow==1 && freed==14);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==13);
    length=641;interrupt_feed();assert(freed==15);ws63_native_iob_stats(&s);assert(s.invalid==1);
    length=320;uint8_t msg[26]={0};msg[12]=3;msg[22]=0x40;msg[23]=1;
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,324)==0 && msg_freed==1 && freed==16);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==14);
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,323)==0 && msg_freed==2 && freed==17);
    msg[12]=8;assert(__wrap_hci_gle_rx_icb_data(msg,324)==7 && fallback==1);
    fill();ws63_test_em[g_em_gle_rx_desc_offset+34]=6;
    evt_task_gle_iob_process_rx_content_isr(env,0,NULL);assert(freed==17);
    ws63_native_iob_stats(&s);assert(s.quarantined==1);
    step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==1);
    uint8_t node[24]={0},pd[28]={0},kind=1; const uint8_t *kind_ptr=&kind;
    memcpy(node+12,&kind_ptr,sizeof(kind_ptr));pd[5]=0x40;
    memcpy(ws63_test_em+0x4000,payload,7);
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001);
    assert(acked==1 && !ack_fallback);
    ws63_test_em[0x4003]=0x99;
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001); assert(ack_fallback==1);
    uint8_t incoming[27]={0};incoming[8]=1;incoming[10]=0x2d;incoming[12]=1;
    memcpy(incoming+20,payload,7);
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==0 && rx_termination==1 && !rx_fallback);
    incoming[23]=0x99;
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==3 && rx_fallback==1);
    allocation_failure=1;step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==1);
    ws63_native_iob_stats(&s);assert(s.terminate_queued==1 && s.terminate_failed==1);
    /* ACK routing above is a model stimulus, not evidence of an on-air ACK. */
    present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    puts("PASS host native-ABI model: RX copy/release/task delivery; 320/640 boundaries; bounded queue; quarantine; FSM transfer; real terminate envelope + state/timer ordering");
    return 0;
}
