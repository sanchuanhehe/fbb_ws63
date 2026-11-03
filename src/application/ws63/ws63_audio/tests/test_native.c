#include "ws63_native_iob.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
uint8_t ws63_test_em[32768];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_gle_rx_desc_offset=0x2f3c,g_em_comm_rx_buff_size=1532;
uint16_t g_em_comm_sed_offset=64;
uint8_t g_em_gle_rx_desc_count=6,g_em_comm_rx_buff_count=6,g_max_nb_active_link=16;
static uint8_t env[368],parent[368],lm[128],payload[7],expected[AUDIO_MAX_SDU];
static unsigned nesting,in_irq,freed,callbacks,msg_freed,fallback,step,queued,allocation_failure;
uint64_t evt_task_gle_iob_get_base(uint16_t h,unsigned rx) { assert(h==3 && rx==1 && nesting);return UINT64_C(0x123456789); }
static unsigned acked,ack_fallback,rx_termination,rx_fallback;
static unsigned stop_requests;static uint32_t stop_event;
static unsigned established,retire_on_alloc,rebind_on_alloc,retire_in_callback,parent_present=1,parent_closing;
static uint16_t length=320;
static uint8_t present=1;
#ifdef WS63_AUDIO_PCM_1440_SESSION
static uint64_t test_clock=1000;
uint64_t uapi_tcxo_get_us(void) { assert(nesting);return test_clock++; }
#endif
unsigned int osal_irq_lock(void) { return nesting++; }
void osal_irq_restore(unsigned int k) { assert(nesting==k+1); nesting=k; }
int osal_in_interrupt(void) { return (int)in_irq; }
void *evt_task_comm_env_get(uint16_t h) { return h==3 && present ? env : h==1 && parent_present ? parent : NULL; }
void *lm_comm_get_desc_env(uint16_t h) { return h==3 && present ? lm : NULL; }
uint8_t em_get_sed_type(uint16_t h) { return h==3 ? 9 : 7; }
int ws63_native_llcp_parent_alive(uint16_t h,uint32_t gen)
{ return h==1 && gen==11 && parent_present && !parent_closing; }
int ws63_native_tx_attached(uint16_t h,uint32_t gen) { (void)h;(void)gen;return 0; }
int ws63_native_llcp_ack(void *e,uint16_t h,const volatile uint8_t *p,uint32_t n)
{ (void)e;(void)h;(void)p;(void)n;return 0; }
void native_evt_task_gle_iob_connection_established(void *e,uint8_t index)
{ assert(e && index==0);((uint8_t *)e)[118]=1;++established; }
audio_result ws63_native_iob_sync_acquired(void *e) { assert(e==env && nesting);return AUDIO_OK; }
audio_result ws63_native_iob_sync_track(void *e,uint16_t event,uint32_t coarse,uint16_t fine)
{ assert(e==env && nesting);(void)event;(void)coarse;(void)fine;return AUDIO_OK; }
void ws63_native_iob_rx_phase_record(void *e,uint16_t event,uint16_t status,uint32_t coarse,uint16_t fine)
{ assert(e==env && nesting);(void)event;(void)status;(void)coarse;(void)fine; }
void em_free_gle_rx_desc(uint8_t);
static unsigned parsed;
void native_evt_task_gle_iob_process_rx_desc_isr(void *e,uint8_t index,uint16_t count)
{ assert(e==env && index==0 && count==7);++parsed;em_free_gle_rx_desc(index); }
uint16_t em_get_rx_buff_offset(uint8_t i) { assert(i<6); return 0x4000; }
uint16_t evt_task_gle_get_rx_length(uint16_t h,uint8_t i) { assert(h==3 && i<6); return length; }
void em_free_gle_rx_desc(uint8_t i)
{
    assert(i<6); uint8_t *p=ws63_test_em+g_em_gle_rx_desc_offset+72*i;
    assert(p[3]&0x80); p[3]&=0x7f; freed++; memset(ws63_test_em+0x4000,0xee,AUDIO_MAX_SDU);
}
void *fsm_msg_alloc(uint16_t size)
{
    assert(!in_irq && !nesting && (size==7 || size==1));
    if(retire_on_alloc) ws63_native_iob_retire(3);
    if(rebind_on_alloc) {
        /* Same session, handle, PID and memory addresses: generation/pointer
         * comparisons alone cannot detect a replacement during allocation. */
        ws63_native_iob_retire(3);present=0;
        assert(ws63_native_iob_unbind(3)==AUDIO_OK);present=1;
        assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    }
    return allocation_failure ? NULL : payload;
}
void fsm_msg_buf_free(void *p) { assert(p); msg_freed++; }
void fsm_send_msg(uint32_t src,uint32_t dst,uint32_t ev,void *p)
{
    if(ev==0xb0049 || ev==0xb004a) {
        assert(nesting && src==0x200003 && dst==0x200003 && *(uint8_t *)p==0x16);
        ++stop_requests;stop_event=ev;return;
    }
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
    if(callbacks==0)assert(r->stream_epoch==1); /* queued before barrier2 */
    else if(callbacks<14)assert(r->stream_epoch==2);
    assert(ws63_native_iob_rx_epoch(3,11,100)==AUDIO_E_BUSY);
    if(callbacks==13) {
        /* Alternative FSM ingress cannot invent absent event metadata. */
        assert(!r->metadata_valid && !r->native_base && !r->native_event);
    } else {
        assert(r->metadata_valid && r->native_event==7 && r->group_counter==77);
        assert(r->native_base==UINT64_C(0x123456789) && r->air_control==0x8328);
    }
    assert(ws63_test_em[0x4000]==0xee); callbacks++;
    if(retire_in_callback) { ws63_native_iob_retire(3);present=0; }
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll()==AUDIO_E_STATE);
}
static void fill(void)
{
    uint8_t *p=ws63_test_em+g_em_gle_rx_desc_offset;
    memset(p,0,72);p[3]=0x80;p[16]=125;p[4]=0x28;p[5]=0x83;
    ws63_test_em[g_em_comm_sed_offset+196*3+76]=77;
    memcpy(ws63_test_em+0x4000,expected,sizeof(expected));
}
static void interrupt_feed(void)
{ fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(env,0,7);in_irq=0; }
int main(void)
{
    ws63_native_rx_flow flow;memset(&flow,0xa5,sizeof(flow));
    ws63_native_rx_flow untouched_flow=flow;
    assert(ws63_native_iob_rx_flow_read(NULL)==AUDIO_E_ARGUMENT);
    in_irq=1;assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_E_CONTEXT);in_irq=0;
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_E_STATE);
#else
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_E_UNSUPPORTED);
#endif
    assert(!memcmp(&flow,&untouched_flow,sizeof(flow)));
    env[6]=0x83;env[40]=3;lm[0]=3;lm[2]=0x20;lm[58]=0xa0;lm[59]=0x0f;
    for(unsigned i=0;i<sizeof(expected);i++) { expected[i]=(uint8_t)(i*37+11); }
    assert(ws63_native_iob_init(callback,NULL)==AUDIO_OK);
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(3,12,1)==AUDIO_E_STALE);
    assert(ws63_native_iob_rx_epoch(3,11,0)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_epoch(3,11,1)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(3,11,1)==AUDIO_E_STALE);
    in_irq=1;assert(ws63_native_iob_rx_epoch(3,11,2)==AUDIO_E_CONTEXT);in_irq=0;
    ws63_native_iob_observation observation={0},untouched=observation;
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_E_BUSY);
    assert(!memcmp(&observation,&untouched,sizeof(observation)));
    /* Native RX invokes readiness before its full error mask: every error bit
     * must prevent the native transition, including on a zero-length frame. */
    length=0;uint8_t *rxpd=ws63_test_em+g_em_gle_rx_desc_offset;
    for(unsigned bit=0;bit<16;bit++) if(0x3b3fu&(1u<<bit)) {
        fill();rxpd[2]=(uint8_t)(1u<<bit);rxpd[3]|=(uint8_t)((1u<<bit)>>8);
        in_irq=1;evt_task_gle_iob_connection_established(env,0);in_irq=0;
        assert(!established && !env[118] && !callbacks && !freed);
    }
    fill();rxpd[3]=0;evt_task_gle_iob_connection_established(env,0);assert(!established);
    fill();rxpd[16]=126;evt_task_gle_iob_connection_established(env,0);assert(!established);
    fill();env[265]=1;evt_task_gle_iob_connection_established(env,0);assert(!established);env[265]=0;
    evt_task_gle_iob_connection_established(env,6);assert(!established);
    fill();rxpd[18]=0x34;rxpd[19]=0x12;rxpd[20]=0x78;rxpd[21]=0xff;
    in_irq=1;evt_task_gle_iob_connection_established(env,0);
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_E_CONTEXT);in_irq=0;
    assert(established==1 && env[118] && !freed && !callbacks);
    assert(ws63_native_iob_observed(3,12,&observation)==AUDIO_E_STALE);
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_OK);
    assert(observation.generation==11 && observation.coarse==0x3f781234 && !observation.fine && observation.status==0x8000);
    length=320;
    interrupt_feed();assert(freed==1 && !callbacks);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.queued==1 && !flow.dequeued && !flow.polls && flow.first_queue_us==1000);
    assert(flow.first_generation==11 && flow.first_handle==3 && flow.first_event==7 && flow.first_length==320);
#endif
    assert(ws63_native_iob_rx_epoch(3,11,2)==AUDIO_OK);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==1);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.dequeued==1 && flow.admitted==1 && flow.busy==1 && flow.polls==1);
    assert(flow.first_queue_us<flow.first_poll_us && flow.first_poll_us<flow.first_dequeue_us);
    assert(flow.first_admit_us==flow.first_dequeue_us && !flow.stale && !flow.last_gate);
#endif
    length=AUDIO_MAX_SDU;for(unsigned i=0;i<13;i++) { interrupt_feed(); }
    ws63_native_stats s;ws63_native_iob_stats(&s);assert(s.used==12 && s.overflow==1 && freed==14);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==13);
    length=AUDIO_MAX_SDU+1u;interrupt_feed();assert(freed==15);ws63_native_iob_stats(&s);assert(s.invalid==1);
    length=320;uint8_t msg[26]={0};msg[12]=3;msg[22]=0x40;msg[23]=1;
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,324)==0 && msg_freed==1 && freed==16);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==14);
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,323)==0 && msg_freed==2 && freed==17);
    msg[12]=8;assert(__wrap_hci_gle_rx_icb_data(msg,324)==7 && fallback==1);
    fill();ws63_test_em[g_em_gle_rx_desc_offset+34]=6;
    evt_task_gle_iob_process_rx_content_isr(env,0,7);assert(freed==17);
    ws63_native_iob_stats(&s);assert(s.quarantined==1);
    step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==1);
    uint8_t node[24]={0},pd[28]={0},kind=1; const uint8_t *kind_ptr=&kind;
    memcpy(node+12,&kind_ptr,sizeof(kind_ptr));pd[5]=0x40;
    memcpy(ws63_test_em+0x4000,payload,7);
    evt_task_gle_acb_tx_ack_tx_node(env,node,pd,0x2d0001); /* wrong parent cannot retire ownership */
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY && !acked && !ack_fallback);
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001);
    assert(acked==1 && !ack_fallback);
    ws63_test_em[0x4003]=0x99;
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001); assert(ack_fallback==1);
    uint8_t incoming[27]={0};incoming[8]=1;incoming[10]=0x2d;incoming[12]=1;
    memcpy(incoming+20,payload,7);
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==0 && rx_termination==1 && !rx_fallback);
    uint8_t terminal_flags=0;
    assert(ws63_native_iob_terminal(3,11,&terminal_flags)==AUDIO_OK && terminal_flags==3);
    assert(ws63_native_iob_terminal(3,12,&terminal_flags)==AUDIO_E_STALE);
    incoming[23]=0x99;
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==3 && rx_fallback==1);
    allocation_failure=1;step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==1);
    ws63_native_iob_stats(&s);assert(s.terminate_queued==1 && s.terminate_failed==1);
    /* ACK routing above is a model stimulus, not evidence of an on-air ACK. */
    allocation_failure=0;
    interrupt_feed();unsigned old_callbacks=callbacks;
    step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==2);
    ws63_native_iob_retire(3);present=0;
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY);
    present=1; /* exact same native pointer/handle reuse must not revive RX */
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_callbacks);
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_E_STATE);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.stale==1 && flow.first_stale_gate==WS63_RX_GATE_CHILD);
    assert(flow.last_gate==WS63_RX_GATE_CHILD && flow.last_queue_us<flow.first_stale_us);
#endif
    msg[12]=3;fill();unsigned old_freed=freed;
    assert(__wrap_hci_gle_rx_icb_data(msg,324)==0 && freed==old_freed+1);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_callbacks);
    incoming[23]=0x56;
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==0 && rx_termination==1 && rx_fallback==1);
    present=0;assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY);
    memcpy(ws63_test_em+0x4000,payload,7);
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001);
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001); /* duplicate cannot kill ACB */
    assert(acked==1 && ack_fallback==1);
    ws63_native_iob_stats(&s);assert(s.stale_rx==2 && s.late_terminate_ack==3 && s.terminate_acked==2);
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);

    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_terminal(3,11,&terminal_flags)==AUDIO_OK && terminal_flags==0);
    retire_on_alloc=1;old_freed=msg_freed;
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==0 && rx_termination==1 && msg_freed==old_freed+1);
    retire_on_alloc=0;present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    retire_on_alloc=1;old_freed=msg_freed;step=0;
    lm_gle_iob_send_terminate_process(lm,3,17);
    assert(queued==2 && msg_freed==old_freed+1);
    retire_on_alloc=0;present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==3);
    present=0;parent_closing=1;
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY); /* closing is not TX free */
    ws63_native_iob_parent_retire(1,0);
    ws63_native_iob_parent_retire(1,1); /* failed destruction retained env */
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY);
    parent_present=0;ws63_native_iob_parent_retire(1,1);
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    parent_present=present=1;parent_closing=0;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    interrupt_feed();interrupt_feed();old_callbacks=callbacks;retire_in_callback=1;
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_callbacks+1);
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    ws63_native_iob_stats(&s);assert(s.used==0 && s.stale_rx==3);
    retire_in_callback=0;present=1;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);rebind_on_alloc=1;
    old_freed=msg_freed;step=0;lm_gle_iob_send_terminate_process(lm,3,17);
    assert(queued==3 && msg_freed==old_freed+1);
    old_freed=msg_freed;
    assert(__wrap_lm_gle_llcp_terminate_act(incoming)==0 && rx_termination==1 && msg_freed==old_freed+1);
    rebind_on_alloc=0;ws63_native_iob_retire(3);present=0;
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_stop(3,12,0x16,1)==AUDIO_E_STALE);
    in_irq=1;assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_E_CONTEXT);in_irq=0;
    allocation_failure=1;assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_E_RESOURCE);allocation_failure=0;
    assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_OK && stop_requests==1 && stop_event==0xb0049);
    assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_E_BUSY && stop_requests==1);
    old_callbacks=callbacks;interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_callbacks);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);parent_closing=1;
    assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_E_STATE);
    assert(ws63_native_iob_stop(3,11,0x16,0)==AUDIO_OK && stop_event==0xb004a && stop_requests==2);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);parent_closing=0;
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);rebind_on_alloc=1;
    assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_E_STALE && stop_requests==2);
    rebind_on_alloc=0;ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    /* Parent destruction must schedule child cleanup even after a prior
     * stop request. Closing alone is not destruction; no ISR allocation. */
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    parent_closing=1;unsigned old_stops=stop_requests;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops);
    in_irq=1;ws63_native_iob_parent_retire(1,0);
    assert(ws63_native_iob_poll()==AUDIO_E_CONTEXT && stop_requests==old_stops);in_irq=0;
    allocation_failure=1;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops);
    ws63_native_iob_stats(&s);assert(s.cascade_alloc_failed==1 && !s.cascade_queued);
    allocation_failure=0;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops+1 && stop_event==0xb004a);
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops+1);
    ws63_native_iob_stats(&s);assert(s.cascade_queued==1);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    parent_closing=0;present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_stop(3,11,0x16,1)==AUDIO_OK);
    old_stops=stop_requests;ws63_native_iob_parent_retire(1,0);
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops+1 && stop_event==0xb004a);
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops+1);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    /* Retirement during allocation invalidates the pending cascade. Worker
     * pins unbind, so actual replacement cannot occur until poll returns. */
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    ws63_native_iob_parent_retire(1,0);old_stops=stop_requests;old_freed=msg_freed;retire_on_alloc=1;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops && msg_freed==old_freed+1);
    retire_on_alloc=0;present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    old_stops=stop_requests;old_callbacks=callbacks;
    in_irq=1;ws63_native_iob_fail(3,10,AUDIO_E_STALE);in_irq=0;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops);
    in_irq=1;ws63_native_iob_fail(3,11,AUDIO_E_STALE);in_irq=0;
    interrupt_feed();allocation_failure=1;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops && callbacks==old_callbacks);
    allocation_failure=0;
    assert(ws63_native_iob_poll()==AUDIO_OK && stop_requests==old_stops+1 && stop_event==0xb004a);
    ws63_native_iob_stats(&s);assert(s.runtime_faults==1 && s.fault_stops==1 && !s.used);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    uint8_t *frame_pd=ws63_test_em+g_em_gle_rx_desc_offset;unsigned old_parsed=parsed,old_released=freed;
    ws63_native_iob_stats(&s);uint32_t frames=s.valid_frames;
    for(unsigned n=0;n<5;n++) {
        frame_pd[2]=(uint8_t)(n==2?1:n==3?2:0);frame_pd[3]=0x80;env[265]=0;in_irq=1;
        evt_task_gle_iob_process_rx_desc_isr(env,0,7);in_irq=0;
    }
    ws63_native_iob_stats(&s);assert(s.valid_frames==frames+3 && parsed==old_parsed+5 && freed==old_released+5);
    assert(s.rx_descriptors==5 && s.rx_error_frames==2 && s.rx_masked==2 && !s.rx_missing_done);
    assert(s.rx_error_or==0x8003 && s.rx_first_error==0x8001 && s.last_rx_status==0x8000);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.descriptors==5 && flow.last_descriptor_event==7 && !flow.saturated);
    assert(flow.queued==flow.dequeued && flow.dequeued==flow.admitted+flow.stale && flow.admitted==callbacks);
    assert(flow.admitted==s.delivered && flow.first_stale_gate==WS63_RX_GATE_CHILD && flow.last_gate==WS63_RX_GATE_FAULT);
    assert(flow.first_descriptor_us<=flow.last_descriptor_us && flow.first_stale_us<=flow.last_stale_us);
    assert(flow.first_dequeue_us<=flow.last_dequeue_us && flow.first_poll_us<=flow.last_poll_us);
#endif
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    puts("PASS host native-ABI model: RX copy/release/task delivery; 320/640 boundaries; bounded queue; quarantine; FSM transfer; real terminate envelope + state/timer ordering");
    return 0;
}
