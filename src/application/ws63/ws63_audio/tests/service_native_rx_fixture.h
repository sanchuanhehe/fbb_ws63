/* Test-only Controller/EM boundary. No second production receiver or queue.
 * The production RX adapter owns every copy, epoch, borrower and drain token. */
#include "audio_ws63_profile.h"
uint8_t ws63_test_em[32768];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_gle_rx_desc_offset=0x1000,g_em_comm_rx_buff_size=1532,g_em_comm_sed_offset=0x100;
uint8_t g_em_gle_rx_desc_count=1,g_em_comm_rx_buff_count=1,g_max_nb_active_link=4;
static uint8_t model_rx_child[368],model_rx_lm[128],model_rx_parent[368];
static unsigned model_rx_live,model_rx_lock_depth,model_rx_freed,model_rx_notified,model_rx_callbacks,model_rx_registrations;
static void (*model_rx_after_poll)(void);
static uint32_t model_rx_last_epoch;
static uint16_t model_rx_u16(const uint8_t *p){return (uint16_t)(p[0]|((uint16_t)p[1]<<8));}
#ifdef WS63_AUDIO_PCM_RX_CHECKED_COPY
int memcpy_s(void *dst,size_t capacity,const void *src,size_t length)
{
    assert(irq && model_rx_lock_depth && capacity==WS63_NATIVE_RX_BYTES && length && length<=capacity);
    assert((uintptr_t)dst%4u==0 && src==ws63_test_em+0x4000 && length<=g_em_size-0x4000);
    memcpy(dst,src,length);return 0; /* boundary fixture, not the WS63 ROM */
}
#endif
static void model_rx_p16(uint8_t *p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
unsigned osal_irq_lock(void){return model_rx_lock_depth++;}
void osal_irq_restore(unsigned key){assert(model_rx_lock_depth==key+1u);model_rx_lock_depth=key;}
void *evt_task_comm_env_get(uint16_t h)
{return h==0?(parent_alive?model_rx_parent:NULL):h==3 && model_rx_live?model_rx_child:NULL;}
void *lm_comm_get_desc_env(uint16_t h){return h==3 && model_rx_live?model_rx_lm:NULL;}
uint8_t em_get_sed_type(uint16_t h){assert(h==3);return model_rx_live?9:0;}
uint16_t em_get_rx_buff_offset(uint8_t index){assert(index==0 && model_rx_lock_depth);return 0x4000;}
uint16_t evt_task_gle_get_rx_length(uint16_t h,uint8_t index)
{
    assert(h==3 && index==0 && irq && model_rx_lock_depth);
    uint16_t raw=(uint16_t)(model_rx_u16(ws63_test_em+g_em_gle_rx_desc_offset+26)>>5);
    /* Library-query fixture only; original instructions are verified separately. */
    return raw?(uint16_t)(raw-AUDIO_WS63_MIC_BYTES):0;
}
uint64_t evt_task_gle_iob_get_base(uint16_t h,unsigned rx)
{
    assert(h==3 && rx==1 && irq && model_rx_lock_depth);
    const uint8_t *p=ws63_test_em+g_em_comm_sed_offset+196u*h+70u;
    return (uint64_t)model_rx_u16(p)|((uint64_t)model_rx_u16(p+2)<<16)|((uint64_t)(p[4]&127u)<<32);
}
void em_free_gle_rx_desc(uint8_t index)
{
    assert(irq && model_rx_lock_depth && index==0);ws63_native_stats q;ws63_native_iob_stats(&q);
    assert(q.released==model_rx_freed);++model_rx_freed;
    memset(ws63_test_em+0x4000,0xd7,g_em_comm_rx_buff_size);
    memset(ws63_test_em+g_em_gle_rx_desc_offset,0xe9,72);
}
void ws63_native_work_notify_receive(void)
{
    ws63_native_stats q;ws63_native_iob_stats(&q);
    assert(irq && model_rx_lock_depth && q.used && q.released==model_rx_freed);++model_rx_notified;
}
static void model_rx_to_service(const ws63_native_rx *r,void *u)
{
    assert(!irq && !model_rx_lock_depth && r->handle==3 && r->length==323 && r->metadata_valid==1);
    ws63_native_rx_custody q;assert(ws63_native_iob_rx_custody_read(&q)==AUDIO_OK && q.borrowed==1 && q.used);
    assert(ws63_native_iob_poll()==AUDIO_E_STATE);
    for(unsigned i=0;i<g_em_comm_rx_buff_size;i++)assert(ws63_test_em[0x4000+i]==0xd7);
    model_rx_last_epoch=r->stream_epoch;++model_rx_callbacks;native_rx(r,u); /* exact callback registered by the real service */
}
extern audio_result __real_ws63_native_iob_init(ws63_native_rx_callback,void *);
audio_result __wrap_ws63_native_iob_init(ws63_native_rx_callback cb,void *u)
{assert(++model_rx_registrations==1);native_rx=cb;native_user=u;return __real_ws63_native_iob_init(model_rx_to_service,u);}
extern audio_result __real_ws63_native_iob_rx_epoch(uint16_t,uint32_t,uint32_t);
audio_result __wrap_ws63_native_iob_rx_epoch(uint16_t h,uint32_t g,uint32_t epoch)
{
    audio_result r=__real_ws63_native_iob_rx_epoch(h,g,epoch);if(r==AUDIO_OK)rx_epoch=epoch;return r;
}
static void model_rx_bind(const ws63_native_channel *c)
{
    assert(!model_rx_live);model_rx_live=1;model_rx_child[6]=0x83;model_rx_p16(model_rx_child+40,3);
    assert(ws63_native_iob_bind(3,0,c->wire.logical_id,c->generation)==AUDIO_OK);
}
static void model_rx_release(const ws63_native_channel *c)
{
    assert(model_rx_live && c->handle==3);ws63_native_iob_retire(3);model_rx_live=0;
    assert(ws63_native_iob_unbind(3)==AUDIO_OK);
}
static void model_rx_feed(const uint8_t *body,uint64_t base,uint16_t event,uint16_t control)
{
    assert(!irq && !model_rx_lock_depth && model_rx_live && base<(UINT64_C(1)<<39));
    uint8_t *pd=ws63_test_em+g_em_gle_rx_desc_offset,*sed=ws63_test_em+g_em_comm_sed_offset+196u*3u;
    memset(pd,0,72);model_rx_p16(pd+2,0x8000);model_rx_p16(pd+4,control);model_rx_p16(pd+16,125);
    model_rx_p16(pd+26,(uint16_t)((323u+AUDIO_WS63_MIC_BYTES)<<5));
    memcpy(ws63_test_em+0x4000,body,323);model_rx_p16(sed+70,(uint16_t)base);
    model_rx_p16(sed+72,(uint16_t)(base>>16));sed[74]=(uint8_t)(128u|(base>>32));model_rx_p16(sed+76,event);
    irq=1;evt_task_gle_iob_process_rx_content_isr(model_rx_child,0,event);irq=0;
}
