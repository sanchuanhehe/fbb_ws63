/* Pinned libbgtp017a773c...f6ddc7f, see event-time-map-abi.txt.
 * Original native procedures run exactly once. No new application callback,
 * wire packet, allocation or map write. Records accepted native transactions
 * for the child event consumer; this module does not claim child installation. */
#include "ws63_native_map.h"
#include "soc_osal.h"
#include <string.h>
extern void *evt_task_comm_env_get(uint16_t);
extern void *lm_comm_get_desc_env(uint16_t);
extern void *lm_gle_acb_fsm_find_srv(void *,uint32_t);
extern void *list_head(const void *);
extern const void *hw_em_tx_desc_get_txpd_node(void);
extern uint8_t g_em_ble_txcntl_desc_cnt,g_em_comm_txpd_desc_count_extra,g_em_comm_tx_buff_data_s_count;
extern uint16_t g_em_comm_txpd_desc_offset,g_em_comm_tx_buff_data_s_offset,g_em_comm_tx_buff_data_s_size;
extern uint8_t g_max_nb_active_link,em_get_sed_type(uint16_t);
extern uint16_t g_em_comm_sed_offset;
extern void native_evt_task_gle_acb_add_instant_prog(uint16_t,const void *);
extern void native_evt_task_gle_acb_refresh_map_instant(void *,void *);
extern void native_lm_gle_acb_map_instant_prog_cbk(uint32_t,uint8_t);
extern int native_lm_gle_map_ind_ack_act(void *);
extern int native_lm_gle_map_ind_ack_instant_past_act(void *);
extern int native_lm_gle_llcp_chnl_map_ind_act(void *);
extern void native_lm_gle_acb_set_map(void *,uint16_t);
extern int native_lm_gle_req_map_upd_act(void *);
extern uint32_t g_em_size;
static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
int lm_gle_req_map_upd_act(void *message)
{
    uint16_t acb=0;void *lm=NULL;
    if(message) {
        acb=u16((const uint8_t *)message+12);
        lm=lm_comm_get_desc_env(acb);
        if(ws63_native_llcp_open_map_defer(acb,lm,message))return 1;
    }
    uint32_t scope=ws63_native_llcp_initial_map_enter(acb,lm,message);
    int result=native_lm_gle_req_map_upd_act(message);
    ws63_native_llcp_initial_map_leave(scope,result);return result;
}
int ws63_initial_map_compare(const void *current,const void *candidate,size_t length)
{
    int result=memcmp(current,candidate,length);
    return ws63_native_llcp_initial_map_compare(current,candidate,length,result);
}
#ifdef WS63_AUDIO_NATIVE_TEST
extern void *ws63_test_map_pointer(uint32_t);
extern uint8_t ws63_test_em[];
#define NATIVE_POINTER(v) ws63_test_map_pointer(v)
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
_Static_assert(sizeof(void *)==4,"Pinned RV32 map ABI");
#define NATIVE_POINTER(v) ((void *)(uintptr_t)(v))
#define EM_BASE ((uintptr_t)0x49010000u)
#endif
static uint8_t *ptr(const uint8_t *p) { return NATIVE_POINTER(u32(p)); }
enum { POOL_NODES=25, NODE_BYTES=16, DESC_BYTES=28, COMMON_BLOCK_BYTES=260 };
static unsigned txpd_count(void)
{
    const unsigned count=(unsigned)g_em_ble_txcntl_desc_cnt+g_em_comm_txpd_desc_count_extra;
    return g_em_comm_txpd_desc_count_extra && count<=POOL_NODES?count:0;
}
void ws63_native_map_tx_cursor(const void *env,ws63_map_tx_cursor *out)
{
    const uint8_t *e=env;
    const uint16_t acb=u16(e+44);
    const uint32_t sed=(uint32_t)g_em_comm_sed_offset+196u*acb;
    if(acb>=g_max_nb_active_link || (sed&1u) || sed>g_em_size || g_em_size-sed<196u ||
       em_get_sed_type(acb)!=7)return;
    out->pointer=((const volatile uint16_t *)(EM_BASE+sed))[11];
    out->event=u16(e+116);
    out->valid=1;
    const uint32_t descriptor=out->pointer,base=g_em_comm_txpd_desc_offset;
    const uint32_t relative=descriptor-base;
    if(!descriptor || (descriptor&1u) || relative<(uint32_t)g_em_ble_txcntl_desc_cnt*DESC_BYTES ||
       relative>=txpd_count()*DESC_BYTES || relative%DESC_BYTES || descriptor+DESC_BYTES>g_em_size)return;
    const volatile uint16_t *pd=(const volatile uint16_t *)(EM_BASE+descriptor);
    out->selected_payload=pd[2];out->selected_status10=pd[5];out->selected_valid=1;
}
void ws63_native_map_txpd_snapshot(const void *env,uint32_t instant,const uint8_t map[10],ws63_map_txpd_snapshot *out)
{
    /* The ROM initializes indexed 16 B nodes and 28 B descriptors. Native
     * prog_llcp stores a common TX block's unshifted byte offset at TXPD+4. */
    const unsigned first=g_em_ble_txcntl_desc_cnt,count=txpd_count();
    const uint32_t desc_base=g_em_comm_txpd_desc_offset,common_base=g_em_comm_tx_buff_data_s_offset;
    const uint32_t common_bytes=(uint32_t)g_em_comm_tx_buff_data_s_count*COMMON_BLOCK_BYTES;
    const uintptr_t pool=(uintptr_t)hw_em_tx_desc_get_txpd_node();
    *out=(ws63_map_txpd_snapshot){.state=WS63_MAP_TXPD_INVALID};
    if(!pool || !count || (desc_base&1u) || g_em_size>UINT16_MAX+1u ||
       desc_base+count*DESC_BYTES>g_em_size || !common_bytes ||
       g_em_comm_tx_buff_data_s_size!=COMMON_BLOCK_BYTES || common_base+common_bytes>g_em_size)return;
    const uint8_t *node=list_head((const uint8_t *)env+232);
    uint32_t visited=0;
    while(node && out->walked<WS63_MAP_TXPD_SCAN_MAX) {
        const uintptr_t offset=(uintptr_t)node-pool;
        if(offset>=count*NODE_BYTES || offset%NODE_BYTES)return;
        const uint16_t index=u16(node+4);
        if(index<first || index!=offset/NODE_BYTES || (visited&(UINT32_C(1)<<index)))return;
        visited|=UINT32_C(1)<<index;
        const uint32_t descriptor=desc_base+index*DESC_BYTES;
        const volatile uint16_t *pd=(const volatile uint16_t *)(EM_BASE+descriptor);
        const uint16_t status10=pd[5],payload=pd[2];
        if(!out->walked){out->head_index=index;out->head_status10=status10;}
        const uint32_t relative=(uint32_t)payload-common_base;
        if(relative<common_bytes && relative%COMMON_BLOCK_BYTES==0) {
            const volatile uint8_t *p=(const volatile uint8_t *)(EM_BASE+payload);
            if(p[0]==WS63_MAP_IND && !p[1] &&
               (p[13]|((uint32_t)p[14]<<8)|((uint32_t)p[15]<<16)|((uint32_t)p[16]<<24))==instant) {
                unsigned byte=0;
                while(byte<10 && p[byte+3]==map[byte])++byte;
                if(byte==10) {
                    if(!out->matches) {
                        out->position=out->walked;out->index=index;out->payload=payload;
                        out->status8=pd[4];out->status10=status10;out->descriptor=(uint16_t)descriptor;
                    }
                    ++out->matches;
                }
            }
        }
        ++out->walked;node=ptr(node);
    }
    out->state=node?WS63_MAP_TXPD_LIMIT:WS63_MAP_TXPD_COMPLETE;
}
/* Bounded traversal, never retain a node: native phase0 frees it immediately
 * after the callback. Native next pointer at0; list_head handles list layout.
 * A duplicate opcode/loop/excess length is a failed observation, not success. */
static uint8_t *map_node(uint8_t *env)
{
    uint8_t *found=NULL,*node=list_head(env+244);
    for(unsigned n=0;node && n<16;n++) {
        if(u16(node+4)==0x13) { if(found) return NULL;found=node; }
        node=ptr(node);
    }
    return node?NULL:found;
}
static void record(uint16_t acb,ws63_map_phase phase,int require_node,const uint8_t *wire)
{
    uint8_t *env=evt_task_comm_env_get(acb),*lm=lm_comm_get_desc_env(acb);
    if(!env || !lm) return;
    uint8_t *svc=lm_gle_acb_fsm_find_srv(lm,0x4b0000u|acb);
    uint8_t *data=svc?ptr(svc+36):NULL;
    uint8_t *node=require_node?map_node(env):NULL;
    if(!data || (require_node && (!node || u32(node+16)!=(0x4b0000u|acb))) ||
       (wire && (!node || u32(wire+13)!=u32(node+12) || memcmp(wire+3,data+12,10)))) {
        ws63_native_llcp_map_record(acb,env,lm,(uintptr_t)svc,WS63_MAP_FAILED,0,NULL,NULL,0);
        return;
    }
    /* ACK must not restore service+8: TX retries may have rewritten node/wire
     * instant while leaving that initial service value unchanged. */
    uint32_t instant=node?u32(node+12):0;
    ws63_native_llcp_map_record(acb,env,lm,(uintptr_t)svc,phase,instant,
        lm+95,data+12,lm[52]==1 || data[0]!=0);
    if(phase==WS63_MAP_REFRESH_EM)
        ws63_native_llcp_map_tx_refreshed(acb,env,(uintptr_t)svc,instant,(uint16_t)((uintptr_t)wire-EM_BASE));
}
void evt_task_gle_acb_add_instant_prog(uint16_t acb,const void *parameters)
{
    native_evt_task_gle_acb_add_instant_prog(acb,parameters);
    const uint8_t *p=parameters;
    if(u16(p)!=0x13) return;
    unsigned k=osal_irq_lock();record(acb,WS63_MAP_QUEUED,1,NULL);osal_irq_restore(k);
}
void evt_task_gle_acb_refresh_map_instant(void *env,void *packet)
{
    native_evt_task_gle_acb_refresh_map_instant(env,packet);
    unsigned k=osal_irq_lock();
    uint16_t acb=u16((uint8_t *)env+44);
    void *lm=lm_comm_get_desc_env(acb);
    if(evt_task_comm_env_get(acb)!=env || !lm) { osal_irq_restore(k);return; }
    /* The original ACB refresh walks the software queue and live TXPD list.
     * The second walk passes the TXPD's data pointer in EM. Neither walk is
     * notification of an RF transmission or peer reception. */
    const uint8_t *p=packet;
    uintptr_t address=(uintptr_t)p;
    uintptr_t offset=address-EM_BASE;
    /* TXPD+4 is a 16-bit offset. Detect an EM address outside the active
     * allocation as invalid rather than treating it as a queued RAM packet. */
    int in_em=address>=EM_BASE && offset<=UINT16_MAX;
    if(!p || (in_em && (offset>g_em_size || g_em_size-offset<WS63_MAP_IND_BYTES)) || u16(p)!=WS63_MAP_IND) {
        ws63_native_llcp_map_record(acb,env,lm,0,WS63_MAP_FAILED,0,NULL,NULL,0);
    } else record(acb,in_em?WS63_MAP_REFRESH_EM:WS63_MAP_REFRESH,1,p);
    osal_irq_restore(k);
}
void lm_gle_acb_map_instant_prog_cbk(uint32_t fsm_id,uint8_t phase)
{
    unsigned k=osal_irq_lock();
    if((fsm_id&0xffff0000u)==0x4b0000u)
        record((uint16_t)fsm_id,phase?WS63_MAP_PRE:WS63_MAP_EFFECTIVE,1,NULL);
    osal_irq_restore(k);
    native_lm_gle_acb_map_instant_prog_cbk(fsm_id,phase);
}
int lm_gle_map_ind_ack_act(void *message)
{
    const uint32_t destination=u32((const uint8_t *)message+12);
    const uint16_t acb=(uint16_t)destination;
    if((destination&0xffff0000u)==0x4b0000u) {
        unsigned k=osal_irq_lock();void *lm=lm_comm_get_desc_env(acb);
        if(lm)ws63_native_llcp_map_ack_action(acb,evt_task_comm_env_get(acb),lm,
            (uintptr_t)lm_gle_acb_fsm_find_srv(lm,destination),WS63_MAP_ACK_BEFORE_INSTANT);
        osal_irq_restore(k);
    }
    int result=native_lm_gle_map_ind_ack_act(message);
    unsigned k=osal_irq_lock();record(acb,WS63_MAP_ACK,0,NULL);osal_irq_restore(k);
    return result;
}
/* Only a synchronous set_map inside the native T IND action establishes the
 * accepted immediate path. Return0 also covers invalid-map rejection and
 * must NOT be treated as acceptance. Deferred/saved messages are not records. */
typedef struct {
    uint8_t *message,*lm,*env;
    uint8_t old_map[10];
    uint16_t acb;
    long task;
    uint8_t is_ack;
} late_context;
static late_context *late;
static int scoped_action(void *message,int is_ack)
{
    int (*action)(void *)=is_ack?native_lm_gle_map_ind_ack_instant_past_act:native_lm_gle_llcp_chnl_map_ind_act;
    if(osal_in_interrupt()) return action(message);
    unsigned k=osal_irq_lock();
    late_context context={.message=message,.acb=u16((uint8_t *)message+12),.task=osal_get_current_tid()};
    context.is_ack=(uint8_t)is_ack;
    context.lm=lm_comm_get_desc_env(context.acb);context.env=evt_task_comm_env_get(context.acb);
    if(context.lm) memcpy(context.old_map,context.lm+95,10);
    uint32_t destination=u32((const uint8_t *)message+12);
    if(is_ack && context.lm && (destination&0xffff0000u)==0x4b0000u)
        ws63_native_llcp_map_ack_action(context.acb,context.env,context.lm,
            (uintptr_t)lm_gle_acb_fsm_find_srv(context.lm,destination),WS63_MAP_ACK_AFTER_INSTANT);
    if(!is_ack && context.env && context.lm)
        ws63_native_llcp_map_rx_action(context.acb,context.env,context.lm,(const uint8_t *)message+20);
    late_context *previous=late;late=&context;osal_irq_restore(k);
    int result=action(message);
    k=osal_irq_lock();late=previous;osal_irq_restore(k);return result;
}
int lm_gle_llcp_chnl_map_ind_act(void *message) { return scoped_action(message,0); }
int lm_gle_map_ind_ack_instant_past_act(void *message) { return scoped_action(message,1); }
void lm_gle_acb_set_map(void *lm,uint16_t acb)
{
    unsigned k=osal_irq_lock();
    late_context *c=late;
    if(c && !osal_in_interrupt() && osal_get_current_tid()==c->task &&
       c->acb==acb && c->lm==lm && c->env==evt_task_comm_env_get(acb)) {
        if(c->is_ack && !((uint8_t *)lm)[52]) record(acb,WS63_MAP_ACK,0,NULL);
        else if(!c->is_ack && ((uint8_t *)lm)[52]==1 &&
                !lm_gle_acb_fsm_find_srv(lm,0x4b0000u|acb) &&
                !memcmp((uint8_t *)lm+95,c->message+23,10)) {
            ws63_native_llcp_map_record(acb,c->env,lm,(uintptr_t)c->message,WS63_MAP_LATE,
                u32(c->message+33),c->old_map,c->message+23,1);
        }
    }
    osal_irq_restore(k);
    native_lm_gle_acb_set_map(lm,acb);
}
