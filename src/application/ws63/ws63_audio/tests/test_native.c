#include "ws63_native_iob.h"
#include "audio_radio_time.h"
#include "ws63_native_iob_config.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
uint8_t ws63_test_em[32768];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_gle_rx_desc_offset=0x2f3c,g_em_comm_rx_buff_size=1532;
uint16_t g_em_comm_sed_offset=64;
uint8_t g_em_gle_rx_desc_count=6,g_em_comm_rx_buff_count=6,g_max_nb_active_link=16;
static uint8_t env[368],parent[368],lm[128],payload[7],expected[WS63_NATIVE_RX_BYTES];
static unsigned nesting,in_irq,freed,callbacks,msg_freed,fallback,step,queued,allocation_failure;
static uint8_t second_env[368],second_lm[128];
static int second_present;
static unsigned second_callbacks;
static unsigned receive_notifications;
static long rx_tid=15;
static unsigned drain_in_callback;
static ws63_native_rx_drain callback_drain;
static void rx_drain_tests(void);
static ws63_native_rx_custody custody_check(void)
{
    ws63_native_rx_custody q;ws63_native_stats s;
    assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK);ws63_native_iob_stats(&s);
    assert(!q.saturated && q.offered==q.freed+q.quarantined &&
        q.freed==q.copied+q.blocked+q.stale+q.invalid+q.full && q.freed==s.released &&
        q.copied==s.queued && q.queued==s.queued && q.delivered==s.delivered &&
        q.copied==q.copy_retired+q.used && q.copy_retired==q.delivered+q.copy_cancelled &&
        q.stale+q.copy_cancelled==s.stale_rx && q.invalid+q.quarantined==s.invalid &&
        q.blocked==s.rx_paused_descriptors && q.copy_cancelled>=s.rx_paused_copies &&
        q.full==s.overflow && q.borrowed<=1 && q.borrowed<=q.used &&
        q.binds>=q.unbinds && q.active_bindings==q.binds-q.unbinds && q.active_bindings<=2);
    return q;
}
static uint32_t freed_queue,freed_released;
#ifdef WS63_RX_PREFIX_TEST
static void (*prefix_callback)(const ws63_native_rx *);
static uint64_t prefix_base=UINT64_C(0x123456789);
#endif
#ifndef WS63_TEST_REAL_WORK
void ws63_native_work_notify_receive(void)
{
    ws63_native_stats s;ws63_native_iob_stats(&s);
    assert(nesting && s.used && s.queued==receive_notifications+1 &&
        s.queued==freed_queue && s.released==freed_released+1);
    ++receive_notifications; /* fake notification never invokes the RX callback */
}
#endif
uint64_t evt_task_gle_iob_get_base(uint16_t h,unsigned rx) {
    assert((h==3 || (h==4 && second_present)) && rx==1 && nesting);
#ifdef WS63_RX_PREFIX_TEST
    return prefix_base;
#else
    return UINT64_C(0x123456789);
#endif
}
static unsigned acked,ack_fallback,rx_termination,rx_fallback;
static unsigned stop_requests;static uint32_t stop_event;
static unsigned established,retire_on_alloc,rebind_on_alloc,retire_in_callback,parent_present=1,parent_closing;
static uint16_t length=320;
static uint16_t rx_offset=0x4000;
static uint8_t present=1;
#if (defined(WS63_AUDIO_PCM_ZERO_TRACE) || defined(WS63_AUDIO_PCM_RX_ADMISSION_TRACE)) && \
    !defined(WS63_AUDIO_PCM_1440_SESSION) && !defined(WS63_TEST_REAL_WORK)
static uint64_t test_clock=1000;
uint64_t uapi_tcxo_get_us(void) {
    assert(nesting);
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    if(in_irq && !callbacks && test_clock==1000){++test_clock;return 0;}
#endif
    return test_clock++;
}
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_RX_CHECKED_COPY)
static unsigned copy_calls,copy_failure;
int memcpy_s(void *dst,size_t capacity,const void *src,size_t n)
{
    assert(nesting && capacity==WS63_NATIVE_RX_BYTES && n && n<=capacity);
    assert((uintptr_t)dst%4u==0 && src==ws63_test_em+rx_offset);
    assert(rx_offset<=g_em_size && n<=g_em_size-rx_offset);
    ++copy_calls;
    /* Model failure after a partial write: still must not publish or advance
     * the queue. This is not an execution of the WS63 ROM implementation. */
    if(copy_failure) { memset(dst,0xa5,n/2u);return 22; }
    memcpy(dst,src,n);return 0;
}
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
static uint64_t test_clock=1000;
uint64_t uapi_tcxo_get_us(void) {
    assert(nesting);
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    if(in_irq && !callbacks && test_clock==1001){++test_clock;return 0;} /* only enqueue-before is invalid */
#endif
    return test_clock++;
}
static uint8_t trace_cursor;
static unsigned trace_action,trace_native_calls[3];
static unsigned trace_outer_index;
uint8_t em_get_gle_rx_desc(void) { assert(nesting);return trace_cursor; }
static void trace_original(void *task,const void *info)
{
    if(trace_action==1) {
        assert(task && *(const uint16_t *)task==3 && info);
        env[46]=3;env[148]=7;
        ws63_test_em[g_em_comm_sed_offset+196u*3u+85u]=8;
        trace_cursor=1;
    } else if(trace_action==2) { ws63_native_iob_retire(3);present=0; }
    else if(trace_action==3) {
        assert(!in_irq);ws63_native_iob_retire(3);present=0;
        assert(ws63_native_iob_unbind(3)==AUDIO_OK);present=1;
        assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    } else if(trace_action==4) {
        ws63_native_rx_events pending;ws63_native_rx_event unfinished;
        assert(!in_irq && ws63_native_iob_rx_events_read(trace_outer_index,&pending,&unfinished)==AUDIO_E_BUSY);
        trace_action=0;assert(evt_task_gle_iob_rx_cbk(task,info)==92);trace_action=4;
    }
}
int native_evt_task_gle_iob_evt_cbk(void *task,const void *info)
{ ++trace_native_calls[0];trace_original(task,info);return 91; }
ws63_iob_event_token ws63_native_iob_event_enter(void *task,const void *info,unsigned kind)
{ (void)task;(void)info;assert(kind==WS63_EVENT_NORMAL);return (ws63_iob_event_token){0}; }
void ws63_native_iob_event_leave(const ws63_iob_event_token *token,int result)
{ assert(token && !token->environment && result==91); }
int native_evt_task_gle_iob_rx_cbk(void *task,const void *info)
{ ++trace_native_calls[1];trace_original(task,info);return 92; }
int native_evt_task_gle_iob_isr_cbk(uint8_t event,void *task,const void *info)
{ (void)task;(void)info;++trace_native_calls[2];return 100+event; }
#endif
#ifdef WS63_TEST_IRQ_RESTORE
static unsigned fixture_irq_locks;
static void (*fixture_after_irq_restore)(void);
#endif
unsigned int osal_irq_lock(void)
{
#ifdef WS63_TEST_IRQ_RESTORE
    ++fixture_irq_locks;
#endif
    return nesting++;
}
void osal_irq_restore(unsigned int k)
{
    assert(nesting==k+1); nesting=k;
#ifdef WS63_TEST_IRQ_RESTORE
    if(!nesting && fixture_after_irq_restore) {
        void (*after_restore)(void)=fixture_after_irq_restore;
        fixture_after_irq_restore=NULL;
        after_restore();
    }
#endif
}
int osal_in_interrupt(void) { return (int)in_irq; }
long osal_get_current_tid(void) { return rx_tid; }
void *evt_task_comm_env_get(uint16_t h) { return h==3 && present ? env : h==4 && second_present ? second_env : h==1 && parent_present ? parent : NULL; }
void *lm_comm_get_desc_env(uint16_t h) { return h==3 && present ? lm : h==4 && second_present ? second_lm : NULL; }
uint8_t em_get_sed_type(uint16_t h) { return h==3 || h==4 ? 9 : 7; }
int ws63_native_llcp_parent_alive(uint16_t h,uint32_t gen)
{ return h==1 && gen==11 && parent_present && !parent_closing; }
int ws63_native_tx_attached(uint16_t h,uint32_t gen) { (void)h;(void)gen;return 0; }
int ws63_native_llcp_ack(void *e,uint16_t h,const volatile uint8_t *p,uint32_t n)
{ (void)e;(void)h;(void)p;(void)n;return 0; }
static unsigned map_confirm_observed;
static size_t map_confirm_available;
void ws63_native_llcp_map_tx_ack(void *e,uint16_t h,const volatile uint8_t *p,size_t n)
{
    assert(e==parent && h==1 && p==ws63_test_em+0x4000);
    ++map_confirm_observed;map_confirm_available=n;
}
void native_evt_task_gle_iob_connection_established(void *e,uint8_t index)
{ assert(e && index==0);((uint8_t *)e)[118]=1;++established; }
static int acquisition_held;
audio_result ws63_native_iob_schedule_acquire_gate(void *e)
{ assert(e==env && nesting);return acquisition_held?AUDIO_E_BUSY:AUDIO_OK; }
audio_result ws63_native_iob_sync_acquired(void *e) { assert(e==env && nesting);return AUDIO_OK; }
audio_result ws63_native_iob_sync_track(void *e,uint16_t event,uint32_t coarse,uint16_t fine)
{ assert(e==env && nesting);(void)event;(void)coarse;(void)fine;return AUDIO_OK; }
void ws63_native_iob_rx_phase_record(void *e,uint16_t event,uint16_t status,uint32_t coarse,uint16_t fine)
{ assert(e==env && nesting);(void)event;(void)status;(void)coarse;(void)fine; }
void em_free_gle_rx_desc(uint8_t);
static unsigned parsed;
#ifdef WS63_AUDIO_QUERY_MEDIA
static int content_mode;
static unsigned length_calls;
static int model_query;
#endif
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
static uint8_t guard_exercise;
static void guard_state(uint16_t count,unsigned after)
{
    uint8_t *sed=ws63_test_em+g_em_comm_sed_offset+196u*3u;
    sed[0]=5;
    sed[76]=(uint8_t)count;sed[77]=(uint8_t)(count>>8);
    sed[22]=(uint8_t)(count*4u);sed[23]=(uint8_t)(0x40u+after);
    sed[164]=(uint8_t)(0xe0u|after);
    env[264]=after?0:7;env[265]=after?3:0;
}
#endif
void native_evt_task_gle_iob_process_rx_desc_isr(void *e,uint8_t index,uint16_t count)
{
#ifdef WS63_AUDIO_QUERY_MEDIA
    if(index==1) {
        assert(e==env && !model_query && !content_mode);
        uint8_t *pd=ws63_test_em+g_em_gle_rx_desc_offset+72;
        ++parsed;
        if(pd[3]&0x80)em_free_gle_rx_desc(index);
        /* Prove the observer did not retain and dereference a released slot. */
        pd[26]=pd[27]=0xee;
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
        pd[4]=pd[5]=0xee;
#endif
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
        if(guard_exercise) {
            memset(pd+12,0xee,4);pd[24]=pd[25]=0xee;
            guard_state(count,1);
            if(count==1)present=0; /* remove the native child during the parser */
        }
#endif
        return;
    }
#endif
    assert(e==env && index==0 && count==7);++parsed;
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* The native parser is a fixture. Exercise the real two ISR boundaries
     * including a child that disappears between them. */
    if(model_query) {
        unsigned before=length_calls;
        assert(ws63_query_iob_rx_length(3,index)==length && length_calls==before+1);
    }
    if(content_mode) {
        present=content_mode==1;
        evt_task_gle_iob_process_rx_content_isr(e,index,content_mode==3?8:count);
        present=1;
        return;
    }
#endif
    em_free_gle_rx_desc(index);
}
uint16_t em_get_rx_buff_offset(uint8_t i) { assert(i<6); return rx_offset; }
uint16_t evt_task_gle_get_rx_length(uint16_t h,uint8_t i)
{
    assert((h==3 || h==4) && i<6);
#ifdef WS63_AUDIO_QUERY_MEDIA
    ++length_calls;
#endif
    return length;
}
void em_free_gle_rx_desc(uint8_t i)
{
    ws63_native_stats s;ws63_native_iob_stats(&s);freed_queue=s.queued;freed_released=s.released;
    assert(i<6); uint8_t *p=ws63_test_em+g_em_gle_rx_desc_offset+72*i;
    assert(p[3]&0x80); p[3]&=0x7f; freed++;
    size_t n=rx_offset<=g_em_size ? g_em_size-rx_offset : 0;
    if(n>WS63_NATIVE_RX_BYTES)n=WS63_NATIVE_RX_BYTES;
    memset(ws63_test_em+rx_offset,0xee,n);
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
{ assert(fsm==0x2d0001 && (opcode==0x1e || opcode==WS63_MAP_IND)); ack_fallback++; }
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
    ws63_native_rx_custody borrowed=custody_check();assert(borrowed.borrowed==1 && borrowed.used);
#ifdef WS63_RX_PREFIX_TEST
    if(prefix_callback) { prefix_callback(r);return; }
#endif
    if(r->handle==4) {
        assert(second_present && !in_irq && !nesting && r->generation==11 &&
            r->metadata_valid && r->native_event==7 && r->length==length &&
            !memcmp(r->payload,expected,length));
        ++second_callbacks;return;
    }
    (void)u; assert(!in_irq && !nesting && r->generation==11 && r->handle==3);
    assert(r->length==length && !memcmp(r->payload,expected,length));
#ifdef WS63_AUDIO_PCM_RX_ADMISSION_TRACE
    if(!callbacks)assert(!r->enqueue_before_us && r->enqueue_after_us>0 && r->dequeued_us>=r->enqueue_after_us);
    else assert(r->enqueue_before_us>0 && r->enqueue_before_us<=r->enqueue_after_us &&
        r->enqueue_after_us<=r->dequeued_us);
#elif defined(WS63_AUDIO_PCM_ZERO_TRACE)
    assert(r->enqueue_before_us>0 && r->enqueue_before_us<=r->enqueue_after_us &&
        r->enqueue_after_us<=r->dequeued_us);
#endif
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
    assert(ws63_test_em[rx_offset]==0xee); callbacks++;
    if(drain_in_callback) {
        assert(ws63_native_iob_rx_drain_begin(3,11,WS63_RX_DRAIN_UPDATE,(void *)r)==AUDIO_E_ARGUMENT);
        assert(ws63_native_iob_rx_drain_begin(3,11,WS63_RX_DRAIN_UPDATE,&callback_drain)==AUDIO_OK);
        assert(ws63_native_iob_rx_drain_quiescent(&callback_drain)==AUDIO_E_BUSY);
        assert(ws63_native_iob_rx_drain_end(&callback_drain,0)==AUDIO_E_BUSY);
        assert(ws63_native_iob_rx_resume(3,11)==AUDIO_E_BUSY);
        if(drain_in_callback==2)assert(ws63_native_iob_rx_pause(3,11)==AUDIO_OK);
    }
    if(retire_in_callback) { ws63_native_iob_retire(3);present=0; }
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll()==AUDIO_E_STATE);
}
static void fill(void)
{
    uint8_t *p=ws63_test_em+g_em_gle_rx_desc_offset;
    memset(p,0,72);p[3]=0x80;p[16]=125;p[4]=0x28;p[5]=0x83;
    ws63_test_em[g_em_comm_sed_offset+196*3+76]=77;
    size_t n=rx_offset<=g_em_size ? g_em_size-rx_offset : 0;
    if(n>sizeof(expected))n=sizeof(expected);
    memcpy(ws63_test_em+rx_offset,expected,n);
}
static void interrupt_feed(void)
{ fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(env,0,7);in_irq=0; }
int main(void)
{
    ws63_native_rx_custody custody_untouched,custody_before;
    memset(&custody_before,0xa5,sizeof(custody_before));custody_untouched=custody_before;
    assert(ws63_native_iob_rx_custody_read(NULL)==AUDIO_E_ARGUMENT);
    in_irq=1;assert(ws63_native_iob_rx_custody_read(&custody_untouched)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_rx_custody_read(&custody_untouched)==AUDIO_E_STATE &&
        !memcmp(&custody_untouched,&custody_before,sizeof(custody_before)));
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
    ws63_native_rx_events events,original_events;
    memset(&events,0xa5,sizeof(events));original_events=events;
    assert(ws63_native_iob_rx_events_read(0,NULL,NULL)==AUDIO_E_ARGUMENT);
    in_irq=1;assert(ws63_native_iob_rx_events_read(0,&events,NULL)==AUDIO_E_CONTEXT);in_irq=0;
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_events_read(0,&events,NULL)==AUDIO_E_STATE);
#else
    assert(ws63_native_iob_rx_events_read(0,&events,NULL)==AUDIO_E_UNSUPPORTED);
#endif
    assert(!memcmp(&events,&original_events,sizeof(events)));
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
    acquisition_held=1;in_irq=1;evt_task_gle_iob_connection_established(env,0);in_irq=0;
    assert(!established && !env[118] && !freed && !callbacks);acquisition_held=0;
    in_irq=1;evt_task_gle_iob_connection_established(env,0);
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_E_CONTEXT);in_irq=0;
    assert(established==1 && env[118] && !freed && !callbacks);
    assert(ws63_native_iob_observed(3,12,&observation)==AUDIO_E_STALE);
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_OK);
    assert(observation.generation==11 && observation.coarse==0x3f781234 && !observation.fine && observation.status==0x8000);
    length=320;
    interrupt_feed();assert(freed==1 && !callbacks && receive_notifications==1);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.queued==1 && !flow.dequeued && !flow.polls && flow.first_queue_us==1000);
    assert(flow.first_generation==11 && flow.first_handle==3 && flow.first_event==7 && flow.first_length==320);
#endif
    assert(ws63_native_iob_rx_epoch(3,11,2)==AUDIO_OK);
    assert(ws63_native_iob_poll_budget(AUDIO_RX_SLOTS+1u)==AUDIO_E_ARGUMENT);
    in_irq=1;assert(ws63_native_iob_poll_budget(0)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_poll_budget(0)==AUDIO_OK && !callbacks);
    ws63_native_stats held_stats;ws63_native_iob_stats(&held_stats);
    assert(held_stats.used==1 && !held_stats.delivered && !held_stats.stale_rx);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==1);
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.dequeued==1 && flow.admitted==1 && flow.busy==1 && flow.polls==2);
    assert(flow.first_queue_us<flow.first_poll_us && flow.first_poll_us<flow.first_dequeue_us);
    assert(flow.first_admit_us==flow.first_dequeue_us && !flow.stale && !flow.last_gate);
#endif
    length=WS63_NATIVE_RX_BYTES;for(unsigned i=0;i<13;i++) { interrupt_feed(); }
    ws63_native_stats s;ws63_native_iob_stats(&s);assert(s.used==12 && s.overflow==1 && freed==14 && receive_notifications==13);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==13);
    length=WS63_NATIVE_RX_BYTES+1u;interrupt_feed();assert(freed==15 && receive_notifications==13);ws63_native_iob_stats(&s);assert(s.invalid==1);
    length=320;uint8_t msg[26]={0};msg[12]=3;msg[22]=0x40;msg[23]=1;
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,324)==0 && msg_freed==1 && freed==16);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==14);
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,323)==0 && msg_freed==2 && freed==17);
    msg[12]=8;assert(__wrap_hci_gle_rx_icb_data(msg,324)==7 && fallback==1);
    fill();ws63_test_em[g_em_gle_rx_desc_offset+34]=6;
    evt_task_gle_iob_process_rx_content_isr(env,0,7);assert(freed==17);
    ws63_native_iob_stats(&s);assert(s.quarantined==1);
    ws63_native_rx_custody rejected=custody_check();
    assert(rejected.full==1 && rejected.invalid==2 && rejected.quarantined==1 && !rejected.borrowed);
    step=0;lm_gle_iob_send_terminate_process(lm,3,17);assert(queued==1);
    uint8_t node[24]={0},pd[28]={0},kind[4]={1}; const uint8_t *kind_ptr=kind;
    memcpy(node+12,&kind_ptr,sizeof(kind_ptr));pd[5]=0x40;
    memcpy(ws63_test_em+0x4000,payload,7);
    evt_task_gle_acb_tx_ack_tx_node(env,node,pd,0x2d0001); /* wrong parent cannot retire ownership */
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY && !acked && !ack_fallback);
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001);
    assert(acked==1 && !ack_fallback);
    ws63_test_em[0x4003]=0x99;
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001); assert(ack_fallback==1);
    ws63_test_em[0x4000]=WS63_MAP_IND;
    kind[2]=WS63_MAP_IND_BYTES-1;
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001);
    assert(map_confirm_observed==1 && !map_confirm_available && ack_fallback==2);
    kind[2]=WS63_MAP_IND_BYTES;
    evt_task_gle_acb_tx_ack_tx_node(parent,node,pd,0x2d0001);
    assert(map_confirm_observed==2 && map_confirm_available==g_em_size-0x4000 && ack_fallback==3);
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
    assert(acked==1 && ack_fallback==3);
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
    fill();in_irq=1;evt_task_gle_iob_connection_established(env,0);in_irq=0;
    assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_OK);
    interrupt_feed(); /* one copy admitted before the runtime fault */
    ws63_native_rx_custody before_fault=custody_check();
    in_irq=1;ws63_native_iob_fail(3,11,AUDIO_E_STALE);in_irq=0;
    ws63_native_iob_observation saved_observation=observation;
    audio_result observed_after_fault=ws63_native_iob_observed(3,11,&observation);
    interrupt_feed();
    fill();assert(__wrap_hci_gle_rx_icb_data(msg,324)==0);
    ws63_native_rx_custody after_fault=custody_check();
    assert(after_fault.offered==before_fault.offered+2 &&
           after_fault.freed==before_fault.freed+2 && after_fault.stale==before_fault.stale+2 &&
           after_fault.copied==before_fault.copied && after_fault.used==1 && !after_fault.borrowed);
    assert(observed_after_fault==AUDIO_E_STALE && !memcmp(&observation,&saved_observation,sizeof(observation)));
    allocation_failure=1;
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
#ifdef WS63_AUDIO_QUERY_MEDIA
    ws63_rx_boundary boundary;
    assert(ws63_native_iob_rx_boundary_read(3,11,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_boundary_read(3,10,&boundary)==AUDIO_E_STALE);
    in_irq=1;assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
    assert(boundary.cookie && boundary.valid==3 && boundary.no_content==3 && !boundary.ambiguous);
    assert(boundary.descriptors==5 && boundary.used==2 && !boundary.overflow);
    assert(boundary.errors[0].ordinal==3 && boundary.errors[0].first.status==0x8001);
    assert(boundary.errors[1].ordinal==4 && boundary.errors[1].first.status==0x8002);
    unsigned queries_before=length_calls;
    uint8_t *bad_pd=frame_pd+72;
    for(unsigned i=0;i<14;i++) {
        /* Same index reused. Include an unset DONE, raw 324, and a low-five-bit
         * change within one bucket. A full table still counts known entries. */
        unsigned raw=i==13?324:323+i;
        bad_pd[2]=0xd0;
        bad_pd[3]=i?0x80:0;
        bad_pd[26]=(uint8_t)((raw<<5)|i);
        bad_pd[27]=(uint8_t)(raw>>3);
        in_irq=1;evt_task_gle_iob_process_rx_desc_isr(env,1,(uint16_t)(65535u+i));in_irq=0;
    }
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
    assert(boundary.descriptors==19 && boundary.missing_done==1 && boundary.valid==3);
    assert(boundary.head[5].event==65535 && boundary.head[5].index==1 && !boundary.head[5].word);
    assert(!boundary.head[6].event && boundary.head[6].word==((324u<<5)|1u));
    assert(boundary.head[15].event==9 && boundary.used==8 && boundary.overflow==6);
    assert(boundary.errors[2].count==2 && boundary.errors[2].ordinal==7 &&
           boundary.errors[2].first.word==boundary.head[6].word && !boundary.ambiguous);
    /* Five repeated 7s then 65535,0,1,... Detached bucket and missing
     * DONE both stay unknown. A later hit reuses the original bin ID. */
    assert(boundary.track.first==7 && boundary.track.last==12 && boundary.track.discontinuities==5);
    assert(boundary.track.packed[1]==0x43 && !(boundary.track.packed[2]>>4));
    assert(boundary.track.packed[3]==0x65 && boundary.track.packed[5]==0xa9);
    assert(!boundary.track.packed[6] && boundary.track.packed[9]==5);
    assert(freed==old_released+18 && length_calls==queries_before);
    uint32_t old_cookie=boundary.cookie;
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK && boundary.valid==3);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
    assert(boundary.cookie!=old_cookie && !boundary.valid && !boundary.descriptors && !boundary.used);
    assert(!boundary.track.discontinuities && !boundary.track.packed[1]);
    length=320;
    static const uint16_t sizes[]={0,3,4,324,327};
    /* No query for one descriptor. Model 0 -> 0, 4 -> 0,
     * 324 -> 320 and 327 -> 323. No cryptography runs in this test. */
    static const uint16_t returned[]={0,0,0,320,323};
    unsigned ncallbacks=callbacks,nfreed=freed;
    for(unsigned i=0;i<5;i++) {
        fill();
        frame_pd[26]=(uint8_t)((sizes[i]<<5)|31u);
        frame_pd[27]=(uint8_t)(sizes[i]>>3);
        content_mode=i==3?1:i==4?2:0;
        model_query=i!=1;length=returned[i];
        in_irq=1;evt_task_gle_iob_process_rx_desc_isr(env,0,7);in_irq=0;
    }
    length=320;model_query=0;
    assert(freed==nfreed+5 && callbacks==ncallbacks);
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
    assert(boundary.valid==5 && boundary.zero==1 && boundary.shorter==1 && boundary.four==1 &&
           boundary.larger==2 && boundary.first_length==324 && boundary.first_event==7 &&
           boundary.forwarded==1 && boundary.unowned==1 && boundary.no_content==3 && !boundary.ambiguous);
    assert(boundary.track.packed[0]==0x21 && boundary.track.packed[1]==0x22 &&
           boundary.track.packed[2]==2 && boundary.track.discontinuities==4);
    assert(boundary.queried==4 && boundary.returned_zero==2 && boundary.unchanged==1 &&
           boundary.minus_four==3 && !boundary.other && !boundary.first_raw && !boundary.first_returned &&
           boundary.first_query_event==7 && boundary.first_nonzero==320 && boundary.first_nonzero_event==7);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==ncallbacks+1);
    fill();content_mode=3;
    in_irq=1;evt_task_gle_iob_process_rx_desc_isr(env,0,7);in_irq=0;content_mode=0;
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK && boundary.ambiguous);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==ncallbacks+1 && freed==nfreed+6);
#endif
#ifdef WS63_AUDIO_PCM_1440_SESSION
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK);
    assert(flow.descriptors==5 && flow.last_descriptor_event==7 && !flow.saturated);
    assert(flow.queued==flow.dequeued && flow.dequeued==flow.admitted+flow.stale && flow.admitted==callbacks);
    assert(flow.admitted==s.delivered && flow.first_stale_gate==WS63_RX_GATE_CHILD && flow.last_gate==WS63_RX_GATE_FAULT);
    assert(flow.first_descriptor_us<=flow.last_descriptor_us && flow.first_stale_us<=flow.last_stale_us);
    assert(flow.first_dequeue_us<=flow.last_dequeue_us && flow.first_poll_us<=flow.last_poll_us);
    /* Native callback bodies are modeled, not RF. Verify exact delegation,
     * bounded owned snapshots, post-retirement pointer safety and no masking
     * of native return values. Production linked call edges are audited too. */
    assert(ws63_native_iob_rx_events_read(0,&events,NULL)==AUDIO_OK && !events.used);
    uint16_t callback_task=3;uint8_t callback_info[12]={0};callback_info[8]=7;
    env[56]=4;env[57]=0;env[46]=2;
    ws63_test_em[g_em_comm_sed_offset+196u*3u+85u]=7;
    ws63_test_em[g_em_comm_sed_offset+196u*4u+5u]=0x50;
    fill();frame_pd[26]=0;frame_pd[27]=40; /* raw320 */
    trace_action=1;in_irq=1;
    assert(evt_task_gle_iob_evt_cbk(&callback_task,callback_info)==91);in_irq=0;trace_action=0;
    ws63_native_rx_event event_row;
    assert(ws63_native_iob_rx_events_read(0,&events,&event_row)==AUDIO_OK);
    assert(events.used==1 && events.calls[0]==1 && !events.calls[1] && trace_native_calls[0]==1);
    assert(event_row.generation==11 && event_row.handle==3 && event_row.kind==WS63_RX_EVENT_END &&
        event_row.event==7 && event_row.info_valid && event_row.post_owner && event_row.origin_irq);
    assert(event_row.entered_us<event_row.left_us && event_row.before.processed==2 && event_row.after.processed==3);
    assert(event_row.before.total==7 && event_row.after.total==8 && event_row.before.secondary==5);
    assert(event_row.before.cursor==0 && event_row.after.cursor==1 && event_row.before.pd_length==320);
    assert((event_row.before.valid&31u)==31u && (event_row.after.valid&31u)==31u);
    assert(event_row.before.pd_status==0x8000 && !event_row.after.pd_status); /* different ring entries */
    in_irq=1;assert(evt_task_gle_iob_rx_cbk(&callback_task,callback_info)==92);
    for(unsigned code=5;code<=10;code++)assert(evt_task_gle_iob_isr_cbk((uint8_t)code,&callback_task,callback_info)==100+(int)code);
    assert(evt_task_gle_iob_isr_cbk(255,NULL,NULL)==355);in_irq=0;
    assert(ws63_native_iob_rx_events_read(1,&events,&event_row)==AUDIO_OK && event_row.kind==WS63_RX_EVENT_DATA);
    assert(trace_native_calls[2]==7);for(unsigned code=0;code<6;code++)assert(events.dispatch[code]==1);
    trace_cursor=g_em_gle_rx_desc_count;in_irq=1;
    assert(evt_task_gle_iob_evt_cbk(&callback_task,callback_info)==91);in_irq=0;
    assert(ws63_native_iob_rx_events_read(2,&events,&event_row)==AUDIO_OK && !(event_row.before.valid&8u));
    trace_cursor=0;env[56]=env[57]=255;in_irq=1;
    assert(evt_task_gle_iob_evt_cbk(&callback_task,callback_info)==91);in_irq=0;
    assert(ws63_native_iob_rx_events_read(3,&events,&event_row)==AUDIO_OK && !(event_row.before.valid&4u));
    env[56]=4;env[57]=0;trace_action=2;in_irq=1;
    assert(evt_task_gle_iob_rx_cbk(&callback_task,callback_info)==92);in_irq=0;trace_action=0;
    assert(ws63_native_iob_rx_events_read(4,&events,&event_row)==AUDIO_OK && !event_row.post_owner && !event_row.after.valid);
    assert(events.invalid_post==1);
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);present=1;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    trace_action=3;assert(evt_task_gle_iob_evt_cbk(&callback_task,callback_info)==91);trace_action=0;
    assert(ws63_native_iob_rx_events_read(5,&events,&event_row)==AUDIO_OK && !event_row.post_owner && !event_row.after.valid);
    assert(events.invalid_post==2); /* exact env/handle/generation reuse, new cookie */
    trace_outer_index=events.used;trace_action=4;
    assert(evt_task_gle_iob_evt_cbk(&callback_task,callback_info)==91);trace_action=0;
    ws63_native_rx_event nested_row;
    assert(ws63_native_iob_rx_events_read(trace_outer_index,&events,&event_row)==AUDIO_OK);
    assert(ws63_native_iob_rx_events_read(trace_outer_index+1,&events,&nested_row)==AUDIO_OK);
    assert(event_row.kind==WS63_RX_EVENT_END && nested_row.kind==WS63_RX_EVENT_DATA &&
        event_row.post_owner && nested_row.post_owner && event_row.entered_us<nested_row.entered_us &&
        nested_row.left_us<event_row.left_us);
    in_irq=1;for(unsigned i=0;i<2000;i++) {
        assert(evt_task_gle_iob_evt_cbk(&callback_task,callback_info)==91);
        assert(evt_task_gle_iob_rx_cbk(&callback_task,callback_info)==92);
    }in_irq=0;
    assert(ws63_native_iob_rx_events_read(0,&events,NULL)==AUDIO_OK);
    assert(events.used==WS63_RX_EVENT_SAMPLES && events.overflow && events.skipped && !events.saturated);
    original_events=events;
    assert(ws63_native_iob_rx_events_read(WS63_RX_EVENT_SAMPLES,&events,&event_row)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&events,&original_events,sizeof(events)));
    assert(ws63_native_iob_rx_flow_read(&flow)==AUDIO_OK && !flow.saturated);
#endif
#if defined(WS63_AUDIO_PCM_1440_SESSION) || defined(WS63_AUDIO_PCM_RX_CHECKED_COPY)
    /* Real native ingress/queue code with a modeled checked-copy boundary.
     * All bytes are verified after descriptor release destroys the source. */
    const uint16_t copy_lengths[]={1,2,3,4,319,320,321,322,323,WS63_NATIVE_RX_BYTES-1u,WS63_NATIVE_RX_BYTES};
    for(unsigned align=0;align<4;align++) {
        rx_offset=(uint16_t)(0x4000u+align);
        for(unsigned i=0;i<sizeof(copy_lengths)/sizeof(copy_lengths[0]);i++) {
            length=copy_lengths[i];unsigned old_copy=copy_calls,old_count=callbacks;
            interrupt_feed();assert(copy_calls==old_copy+1u);
            assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_count+1u);
        }
    }
    rx_offset=(uint16_t)(g_em_size-WS63_NATIVE_RX_BYTES);length=WS63_NATIVE_RX_BYTES;
    interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK);
    unsigned old_copy=copy_calls,old_count=callbacks,old_free=freed;
    length=WS63_NATIVE_RX_BYTES+1u;interrupt_feed();assert(copy_calls==old_copy && freed==++old_free);
    rx_offset=(uint16_t)(g_em_size-1u);length=2;
    interrupt_feed();assert(copy_calls==old_copy && freed==++old_free);
    rx_offset=0x4000;length=WS63_NATIVE_RX_BYTES;g_em_comm_rx_buff_size=WS63_NATIVE_RX_BYTES-1u;
    interrupt_feed();assert(copy_calls==old_copy && freed==++old_free);g_em_comm_rx_buff_size=1532;
    length=0;interrupt_feed();assert(copy_calls==old_copy && freed==++old_free);
    length=WS63_NATIVE_RX_BYTES;copy_failure=1;
    ws63_native_iob_stats(&s);uint32_t invalid_before=s.invalid;
    interrupt_feed();assert(copy_calls==old_copy+1u && freed==++old_free);copy_failure=0;
    ws63_native_iob_stats(&s);assert(!s.used && s.invalid==invalid_before+1u);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_count);
    interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==old_count+1u);
#endif
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    /* Readiness timestamp representation, not application SDU delivery. The
     * original native transition is modeled; actual wrapper/ownership is real. */
    const uint8_t raw_fine_cases[]={0,1,124,125};
    for(unsigned wrap=0;wrap<2;wrap++)for(unsigned i=0;i<sizeof(raw_fine_cases);i++) {
        parent_present=1;present=1;parent_closing=0;env[265]=env[118]=0;fill();
        uint32_t coarse=wrap?AUDIO_RADIO_MASK:0;uint8_t raw=raw_fine_cases[i];
        rxpd[16]=raw;rxpd[17]=0;
        for(unsigned k=0;k<4;k++)rxpd[18+k]=(uint8_t)(coarse>>(8u*k));
        assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
        unsigned before_free=freed,before_cb=callbacks;
        in_irq=1;evt_task_gle_iob_connection_established(env,0);in_irq=0;
        assert(ws63_native_iob_observed(3,11,&observation)==AUDIO_OK &&
            observation.coarse==((coarse+(raw==0))&AUDIO_RADIO_MASK) && observation.fine==(125u-raw)%125u);
        assert(freed==before_free && callbacks==before_cb);
        ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    }
#ifdef WS63_AUDIO_QUERY_MEDIA
    /* Same physical slot, overwritten by the fixture on every native free.
     * Even after the prefix fills, no extra reads, queries or callbacks. */
    present=parent_present=1;parent_closing=0;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    nfreed=freed;queries_before=length_calls;ncallbacks=callbacks;
    for(unsigned i=0;i<=WS63_QUERY_RXPD_EVENTS;i++) {
        unsigned loaded=i%2u==0 && i<WS63_QUERY_RXPD_EVENTS;
        bad_pd[3]=0x80;bad_pd[2]=loaded?0xd0:0x81;
        bad_pd[26]=loaded?0x90:0x10;bad_pd[27]=loaded?0x28:0;
        in_irq=1;evt_task_gle_iob_process_rx_desc_isr(env,1,(uint16_t)i);in_irq=0;
    }
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
    assert(boundary.descriptors==WS63_QUERY_RXPD_EVENTS+1u && !boundary.track.discontinuities &&
           !boundary.track.first && boundary.track.last==WS63_QUERY_RXPD_EVENTS);
    assert(boundary.used==2 && !boundary.overflow && boundary.errors[0].count==192 &&
           boundary.errors[1].count==193 && (boundary.errors[0].first.word>>5)==324);
    for(unsigned i=0;i<sizeof(boundary.track.packed);i++)assert(boundary.track.packed[i]==0x43);
    assert(freed==nfreed+boundary.descriptors && length_calls==queries_before && callbacks==ncallbacks);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
#endif
#ifdef WS63_AUDIO_VENDOR_RXPD_WINDOW
    /* A loaded first descriptor must freeze the window even across a long
     * run. A new cookie starts empty; then exercise an event wrap at n=53. */
    assert(boundary.edge_first==1);
    for(unsigned i=0;i<WS63_RX_EDGE_ROWS;i++)assert(boundary.edge[i].n<=5);
    present=parent_present=1;parent_closing=0;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    nfreed=freed;queries_before=length_calls;ncallbacks=callbacks;old_parsed=parsed;
    for(unsigned n=1;n<=65;n++) {
        bad_pd[2]=n==50?0x81:n>=53?0xd0:0;
        bad_pd[3]=n==49?0:0x80;
        bad_pd[4]=(uint8_t)(n*8u);bad_pd[5]=0x42;
        bad_pd[16]=(uint8_t)n;bad_pd[17]=0xfc;
        bad_pd[18]=(uint8_t)n;bad_pd[19]=2;bad_pd[20]=1;bad_pd[21]=0xc0;
        bad_pd[26]=n>=53||n==49?0x90:0x10;
        bad_pd[27]=n>=53||n==49?0x28:0;
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
        if(n==60 || n==61)bad_pd[2]=0xc8;
        bad_pd[12]=1;bad_pd[13]=5;
        /* One deliberately stale raw mark. It must not affect dispatch. */
        bad_pd[14]=(uint8_t)(n-(n==53?54u:53u));bad_pd[15]=n<=53?0xff:0;
        bad_pd[24]=4;bad_pd[25]=0;
        guard_exercise=1;
        guard_state((uint16_t)(n-53u),0);
#endif
        in_irq=1;evt_task_gle_iob_process_rx_desc_isr(env,1,(uint16_t)(n-53u));in_irq=0;
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
        guard_exercise=0;
        present=1;env[264]=env[265]=0;
#endif
        if(n==52) {
            assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
            assert(!boundary.edge_first && boundary.missing_done==1);
        }
    }
    assert(ws63_native_iob_rx_boundary_read(3,11,&boundary)==AUDIO_OK);
    assert(boundary.edge_first==53 && boundary.descriptors==65 && !boundary.track.discontinuities);
    unsigned seen=0;
    for(unsigned i=0;i<WS63_RX_EDGE_ROWS;i++) {
        const ws63_rx_edge *r=&boundary.edge[i];
        unsigned n=r->n;
        assert((n>=1 && n<=2) || (n>=49 && n<=57));
        seen|=1u<<(n<=2?n-1u:n-47u);
        assert(r->index==1 && r->event==(uint16_t)(n-53u));
        assert(r->coarse==0x10200u+n && r->fine_raw==n);
        assert(r->status==(n==49?0:n==50?0x8081:n>=53?0x80d0:0x8000));
        assert(r->control==(n==49?0:0x4200u+(uint8_t)(n*8u)));
        assert(r->word==(n==49?0:n>=53?0x2890:0x10));
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
        assert(r->label==(n==49?0:1));
        assert(r->raw12==(n==49?0:0x0501) && r->raw24==(n==49?0:4));
        assert(r->raw14==(n==49?0:n==53?0xffff:r->event));
        assert(r->before.flags==(n==49?0:0xa0));
        assert(r->before.clock==(n==49?0:r->event));
        assert(r->before.head==(n==49?0:0x4000u+(uint8_t)(r->event*4u)));
        int unavailable=n==49 || n==54;
        assert(r->after.flags==(unavailable?0:0xc1));
        assert(r->after.clock==(unavailable?0:r->event));
        assert(r->after.head==(unavailable?0:0x4100u+(uint8_t)(r->event*4u)));
#endif
    }
    assert(seen==(1u<<WS63_RX_EDGE_ROWS)-1u);
#ifdef WS63_AUDIO_VENDOR_RX_GUARD
    assert(boundary.labels.first[0]==60 && boundary.labels.first[1]==53);
    const ws63_rx_edge *late=&boundary.labels.extra[0];
    assert(late->n==60 && late->label==1 && late->status==0x80c8 && late->raw14==7);
    assert(late->before.head==0x401c && late->after.head==0x411c);
    assert(!boundary.labels.extra[1].n);
#endif
    assert(freed==nfreed+64 && parsed==old_parsed+65 && length_calls==queries_before && callbacks==ncallbacks);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
#endif
    rx_drain_tests();
    ws63_native_rx_custody final=custody_check();
    assert(!final.used && !final.borrowed && !final.active_bindings && final.copy_cancelled &&
        final.blocked && final.stale && final.binds==final.unbinds);
    puts("PASS host native-ABI model: fixed-capacity RX copy/release/task delivery; bounded queue; quarantine; FSM transfer; terminate envelope/state/timer ordering; conditional owned callback snapshots");
    return 0;
}

static void rx_drain_tests(void)
{
    ws63_native_rx_drain t,canary,old;
    memset(&canary,0xa5,sizeof(canary));t=canary;
    parent_present=1;present=1;parent_closing=0;env[265]=env[118]=0;length=7;rx_tid=15;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(3,11,1)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_begin(3,12,1,&t)==AUDIO_E_STALE && !memcmp(&t,&canary,sizeof(t)));
    rx_tid=16;assert(ws63_native_iob_rx_pause(3,11)==AUDIO_E_CONTEXT);rx_tid=15;
    in_irq=1;assert(ws63_native_iob_rx_drain_begin(3,11,1,&t)==AUDIO_E_CONTEXT);in_irq=0;
    assert(!memcmp(&t,&canary,sizeof(t)));
    /* Admission from the first callback closes further copies/callbacks but
     * cannot retire its currently borrowed tail or a second queued copy. */
    unsigned before=callbacks;ws63_native_stats a,z;ws63_native_iob_stats(&a);
    interrupt_feed();interrupt_feed();
    ws63_rx_fault_state frozen,canary_fault;memset(&canary_fault,0xa5,sizeof(canary_fault));frozen=canary_fault;
    assert(ws63_native_iob_rx_fault_read(3,12,&frozen)==AUDIO_E_STALE && !memcmp(&frozen,&canary_fault,sizeof(frozen)));
    rx_tid=16;assert(ws63_native_iob_rx_fault_read(3,11,&frozen)==AUDIO_E_CONTEXT);rx_tid=15;
    in_irq=1;assert(ws63_native_iob_rx_fault_read(3,11,&frozen)==AUDIO_E_CONTEXT);in_irq=0;
    assert(!memcmp(&frozen,&canary_fault,sizeof(frozen)));
    assert(ws63_native_iob_rx_fault_read(3,11,&frozen)==AUDIO_OK);
    assert(frozen.generation==11 && frozen.epoch==1 && frozen.handle==3 && frozen.task==15 &&
        frozen.stats.used==2 && frozen.points==2 && frozen.custody.borrowed==0 &&
        frozen.point[0].generation==11 && frozen.point[1].epoch==1 &&
        frozen.point[0].slot==frozen.tail && frozen.head==(frozen.tail+2u)%AUDIO_RX_SLOTS);
    ws63_native_iob_stats(&z);assert(z.used==2 && z.delivered==a.delivered && callbacks==before);
    drain_in_callback=1;
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==before+1);drain_in_callback=0;
    assert(frozen.stats.used==2 && frozen.points==2); /* immutable owned value after drain */
    t=callback_drain;assert(ws63_native_iob_rx_drain_quiescent(&t)==AUDIO_OK);
    interrupt_feed();
    fill();uint8_t message[32]={0};message[12]=3;message[22]=(uint8_t)length;
    unsigned old_free=msg_freed;
    assert(__wrap_hci_gle_rx_icb_data(message,(uint16_t)(length+4u))==0 && msg_freed==old_free+1);
    ws63_native_iob_stats(&z);
    assert(z.rx_paused_descriptors==a.rx_paused_descriptors+2 && z.rx_paused_copies==a.rx_paused_copies+1);
    (void)custody_check();
    assert(ws63_native_iob_rx_drain_end(&t,1)==AUDIO_E_STATE);
    assert(ws63_native_iob_rx_epoch(3,11,2)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_end(&t,1)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_quiescent(&t)==AUDIO_E_STALE);
    interrupt_feed();assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==before+2);
    assert(ws63_native_iob_rx_drain_begin(3,11,1,&t)==AUDIO_OK);
    old=t;old.cookie++;assert(ws63_native_iob_rx_drain_end(&old,0)==AUDIO_E_STALE);
    old=t;old.sequence++;assert(ws63_native_iob_rx_drain_quiescent(&old)==AUDIO_E_STALE);
    rx_tid=16;assert(ws63_native_iob_rx_drain_quiescent(&t)==AUDIO_E_CONTEXT);rx_tid=15;
    in_irq=1;assert(ws63_native_iob_rx_drain_end(&t,0)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_rx_pause(3,11)==AUDIO_OK);old=canary;
    assert(ws63_native_iob_rx_drain_begin(3,11,0,&old)==AUDIO_E_BUSY && !memcmp(&old,&canary,sizeof(old)));
    assert(ws63_native_iob_rx_epoch(3,11,3)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_end(&t,1)==AUDIO_E_STATE); /* STOP beats UPDATE */
    assert(ws63_native_iob_rx_drain_end(&t,0)==AUDIO_OK);
    assert(ws63_native_iob_rx_resume(3,11)==AUDIO_OK);
    /* Other connection's FIFO entry does not prevent this owner's fence. */
    second_present=1;second_env[6]=0x83;second_env[40]=4;
    assert(ws63_native_iob_bind_rx(4,12)==AUDIO_OK);
    fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(second_env,0,7);in_irq=0;
    assert(ws63_native_iob_rx_drain_begin(3,11,0,&t)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_quiescent(&t)==AUDIO_OK && ws63_native_iob_rx_drain_end(&t,0)==AUDIO_OK);
    assert(ws63_native_iob_rx_resume(3,11)==AUDIO_E_STALE);
    ws63_native_rx_drain other;assert(ws63_native_iob_rx_drain_begin(4,12,0,&other)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_quiescent(&other)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==before+2);
    assert(ws63_native_iob_rx_drain_end(&other,0)==AUDIO_OK);
    ws63_native_iob_retire(4);second_present=0;assert(ws63_native_iob_unbind(4)==AUDIO_OK);
    assert(ws63_native_iob_rx_epoch(3,11,4)==AUDIO_OK && ws63_native_iob_rx_resume(3,11)==AUDIO_OK);
    interrupt_feed();assert(ws63_native_iob_rx_drain_begin(3,11,0,&t)==AUDIO_OK);
    old=t;ws63_native_iob_retire(3);present=0;
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY && ws63_native_iob_rx_drain_quiescent(&t)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll_budget(0)==AUDIO_OK && ws63_native_iob_rx_drain_quiescent(&t)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==before+2);
    assert(ws63_native_iob_unbind(3)==AUDIO_E_BUSY); /* held even after copies retire */
    assert(ws63_native_iob_rx_drain_end(&t,0)==AUDIO_OK && ws63_native_iob_unbind(3)==AUDIO_OK);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_drain_begin(3,11,0,&t)==AUDIO_OK && t.cookie!=old.cookie);
    assert(ws63_native_iob_rx_drain_end(&old,0)==AUDIO_E_STALE);
    parent_closing=1;assert(ws63_native_iob_rx_resume(3,11)==AUDIO_E_BUSY); /* lease first */
    assert(ws63_native_iob_rx_drain_end(&t,0)==AUDIO_OK && ws63_native_iob_rx_resume(3,11)==AUDIO_E_STATE);
    parent_closing=0;ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);

    /* A different binding's queued payload remains in custody while the
     * native handle being replaced has already lost its Controller owners. */
    second_present=1;present=1;
    assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_bind(4,1,0x123457,11)==AUDIO_OK);
    for(unsigned n=0;n<2;n++) {
        fill();in_irq=1;evt_task_gle_iob_process_rx_content_isr(second_env,0,7);in_irq=0;
    }
    ws63_native_rx_custody foreign_only=custody_check();
    assert(foreign_only.used==2 && foreign_only.active_bindings==2);
    ws63_native_iob_retire(3);present=0;
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);
    ws63_native_rx_custody detached=custody_check();
    assert(detached.used==foreign_only.used && detached.copy_cancelled==foreign_only.copy_cancelled &&
        detached.copy_retired==foreign_only.copy_retired && detached.active_bindings==1);
    present=1;assert(ws63_native_iob_bind(3,1,0x123456,11)==AUDIO_OK);
    assert(ws63_native_iob_rx_fault_read(4,11,&frozen)==AUDIO_OK && frozen.points==2 &&
        frozen.point[0].handle==4 && frozen.point[0].generation==11);
    assert(ws63_native_iob_poll_budget(1)==AUDIO_OK && second_callbacks==1 && custody_check().used==1);
    ws63_native_iob_retire(4);second_present=0;assert(ws63_native_iob_unbind(4)==AUDIO_E_BUSY);
    assert(ws63_native_iob_poll()==AUDIO_OK && callbacks==before+2 && second_callbacks==1);
    assert(ws63_native_iob_unbind(4)==AUDIO_OK);
    ws63_native_iob_retire(3);present=0;assert(ws63_native_iob_unbind(3)==AUDIO_OK);
}
