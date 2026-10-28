/* New local implementation against libbgtp SHA256 017a773c...f6ddc7f.
 * Native ABI evidence: artifacts/ws63-audio/native-abi. No foreign SDK structs.
 * This repairs transport ownership and emits real LLCP terminate requests.
 * It does NOT fabricate SDU sequence/status from diagnostic payload bytes.
 * Standard DLI/ISO adaptation remains above the raw native receive boundary. */
#include "ws63_native_iob.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#ifdef WS63_AUDIO_LLCP
#include "ws63_native_llcp.h"
#endif

#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4, "WS63 native ABI requires 32-bit pointers");
#endif

extern void *evt_task_comm_env_get(uint16_t handle);
extern void *lm_comm_get_desc_env(uint16_t handle);
extern uint8_t em_get_sed_type(uint16_t handle);
extern uint16_t em_get_rx_buff_offset(uint8_t index);
extern uint16_t evt_task_gle_get_rx_length(uint16_t handle, uint8_t index);
extern void em_free_gle_rx_desc(uint8_t index);
extern void *fsm_msg_alloc(uint16_t length);
extern void fsm_msg_buf_free(void *payload);
extern void fsm_send_msg(uint32_t source, uint32_t destination, uint32_t event, void *payload);
extern void fsm_send_basic_msg(uint32_t source, uint32_t destination, uint32_t event);
extern void evt_task_gle_acb_llcp_ack(uint32_t fsm_id, uint16_t opcode);
extern int __real_lm_gle_llcp_terminate_act(void *message);
extern void fsm_trans_state_ext(void *env, uint8_t state, uint16_t line);
extern void lm_gle_iob_del_all_srv_fsm(void *env);
extern void fsm_msg_restore_to_head_ext(void *list, uint8_t task, uint16_t line);
extern void btc_timer_set(uint32_t event, uint32_t destination, uint32_t duration);
extern int __real_hci_gle_rx_icb_data(void *message, uint16_t length);
extern uint32_t g_em_size;
extern uint16_t g_em_gle_rx_desc_offset, g_em_comm_rx_buff_size;
extern uint8_t g_em_gle_rx_desc_count, g_em_comm_rx_buff_count, g_max_nb_active_link;

typedef struct {
    void *env;
    uint32_t generation, logical_id;
    uint16_t iob, acb;
    uint8_t active, terminating;
} binding;
static binding links[2];
static ws63_native_rx queue[AUDIO_RX_SLOTS];
static ws63_native_stats stats;
static uint16_t head, tail;
static uint8_t initialized, polling;
static ws63_native_rx_callback callback;
static void *callback_user;
static uint16_t u16(const volatile uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t u32(const uint8_t *p) { return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static binding *find(uint16_t h)
{
    for (unsigned i=0;i<2;i++) { if (links[i].active && links[i].iob==h) { return &links[i]; } }
    return NULL;
}
audio_result ws63_native_iob_init(ws63_native_rx_callback cb, void *user)
{
    if (!cb) { return AUDIO_E_ARGUMENT; }
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    unsigned int k=osal_irq_lock();
    if (initialized) { osal_irq_restore(k); return AUDIO_E_STATE; }
    callback=cb; callback_user=user; initialized=1; osal_irq_restore(k); return AUDIO_OK;
}
audio_result ws63_native_iob_bind(uint16_t iob,uint16_t acb,uint32_t id,uint32_t gen)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if (iob>=g_max_nb_active_link || acb>=g_max_nb_active_link || iob==acb || id>0xffffff || !gen) {
        return AUDIO_E_ARGUMENT;
    }
    unsigned int k=osal_irq_lock();
    uint8_t *env=evt_task_comm_env_get(iob);
    if (!initialized || find(iob) || !env || env[6]!=0x83 || em_get_sed_type(iob)!=9 ||
        !evt_task_comm_env_get(acb) || !lm_comm_get_desc_env(iob)) { osal_irq_restore(k); return AUDIO_E_STATE; }
    for (unsigned i=0;i<2;i++) {
        if (!links[i].active) {
            links[i]=(binding){env,gen,id,iob,acb,1,0}; osal_irq_restore(k); return AUDIO_OK;
        }
    }
    osal_irq_restore(k); return AUDIO_E_RESOURCE;
}
audio_result ws63_native_iob_bind_rx(uint16_t iob,uint32_t gen)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if (iob>=g_max_nb_active_link || !gen) { return AUDIO_E_ARGUMENT; }
    unsigned int k=osal_irq_lock(); uint8_t *env=evt_task_comm_env_get(iob);
    if (!initialized || find(iob) || !env || env[6]!=0x83 || em_get_sed_type(iob)!=9) {
        osal_irq_restore(k); return AUDIO_E_STATE;
    }
    for (unsigned i=0;i<2;i++) {
        if (!links[i].active) {
            links[i]=(binding){env,gen,0,iob,UINT16_MAX,1,0}; osal_irq_restore(k); return AUDIO_OK;
        }
    }
    osal_irq_restore(k); return AUDIO_E_RESOURCE;
}
audio_result ws63_native_iob_unbind(uint16_t handle)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    unsigned int k=osal_irq_lock(); binding *b=find(handle);
    if (!b) { osal_irq_restore(k); return AUDIO_E_STATE; }
    /* End-event acknowledgment and descriptor destruction must precede unbind.
     * Do not detach during a callback, or while owned queued records remain. */
    if (evt_task_comm_env_get(handle) || lm_comm_get_desc_env(handle) || polling || stats.used) {
        osal_irq_restore(k); return AUDIO_E_BUSY;
    }
    b->active=0; osal_irq_restore(k); return AUDIO_OK;
}

/* IRQ lock held. Copy before release. Invalid descriptor/buffer indexes are
 * quarantined: handing them to the ROM free-list would corrupt its allocator. */
static void receive_descriptor(binding *b, uint8_t index, uint16_t requested, int check_length)
{
    uint32_t offset=g_em_gle_rx_desc_offset+72u*index;
    if (index>=g_em_gle_rx_desc_count || offset>g_em_size || g_em_size-offset<72) {
        stats.invalid++; stats.quarantined++; return;
    }
    const volatile uint8_t *pd=(const volatile uint8_t *)(EM_BASE+offset);
    uint16_t status=u16(pd+2);
    if (!(status&0x8000) || pd[34]>=g_em_comm_rx_buff_count) {
        stats.invalid++; stats.quarantined++; return;
    }
    uint16_t length=evt_task_gle_get_rx_length(b->iob,index);
    uint32_t data_offset=em_get_rx_buff_offset(pd[34]);
    const uint8_t *env=b->env;
    if ((status&0x3b3f) || env[265] || !length || length>AUDIO_MAX_SDU ||
        length>g_em_comm_rx_buff_size || data_offset>g_em_size || length>g_em_size-data_offset ||
        (check_length && requested!=length)) { stats.invalid++; }
    else if (stats.used==AUDIO_RX_SLOTS) { stats.overflow++; }
    else {
        ws63_native_rx *record=&queue[head];
        record->generation=b->generation; record->handle=b->iob; record->length=length; record->status=status;
        record->coarse=u16(pd+18)|((uint32_t)(u16(pd+20)&0x3fff)<<16);
        uint16_t fine=(uint16_t)(u16(pd+16)&0x3ff);
        /* Preserve an invalid timestamp marker; do not claim a calibrated time. */
        record->fine=fine<=125 ? (uint16_t)(125-fine) : UINT16_MAX;
        const volatile uint8_t *data=(const volatile uint8_t *)(EM_BASE+data_offset);
        for (uint16_t i=0;i<length;i++) { record->payload[i]=data[i]; }
        head=(uint16_t)((head+1u)%AUDIO_RX_SLOTS); stats.used++; stats.queued++;
        if (stats.used>stats.high_water) { stats.high_water=stats.used; }
    }
    em_free_gle_rx_desc(index); stats.released++;
}

void evt_task_gle_iob_process_rx_content_isr(void *env,uint8_t index,const void *info)
{
    (void)info; /* Third argument is not assumed to be an SDU sequence/time ABI. */
    unsigned int k=osal_irq_lock();
    binding *b=env ? find(u16((const uint8_t *)env+40)) : NULL;
    if (b && b->env==env) { receive_descriptor(b,index,0,0); }
    else {
        /* Preserve original disposal for unowned IOB links. Other protocols do
         * not acquire a second consumer. This function is only called for the
         * descriptor validated by the native caller. */
        em_free_gle_rx_desc(index);
    }
    osal_irq_restore(k);
}

int __wrap_hci_gle_rx_icb_data(void *message,uint16_t transport_length)
{
    if (!message) { return -1; }
    const uint8_t *m=message; unsigned int k=osal_irq_lock(); binding *b=find(u16(m+12));
    if (!b) { osal_irq_restore(k); return __real_hci_gle_rx_icb_data(message,transport_length); }
    /* Alternative native FSM path: caller returns2, transferring FSM ownership.
     * Header20..25 is handle/length/RXPD; not contiguous PCM. Only IOB binds are
     * intercepted. IMB has a different two-byte air prefix and is untouched. */
    uint16_t length=u16(m+22);
    if (transport_length!=(uint32_t)length+4) { length=UINT16_MAX; }
    receive_descriptor(b,m[24],length,1);
    osal_irq_restore(k); fsm_msg_buf_free((uint8_t *)message+20); return 0;
}

audio_result ws63_native_iob_poll(void)
{
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    unsigned int k=osal_irq_lock();
    if (!initialized || polling) { osal_irq_restore(k); return AUDIO_E_STATE; }
    polling=1; osal_irq_restore(k);
    for (unsigned n=0;n<AUDIO_RX_SLOTS;n++) {
        k=osal_irq_lock();
        if (!stats.used) { osal_irq_restore(k); break; }
        const ws63_native_rx *r=&queue[tail]; osal_irq_restore(k);
        callback(r,callback_user);
        k=osal_irq_lock(); tail=(uint16_t)((tail+1u)%AUDIO_RX_SLOTS); stats.used--; stats.delivered++;
        osal_irq_restore(k);
    }
    k=osal_irq_lock(); polling=0; osal_irq_restore(k); return AUDIO_OK;
}
void ws63_native_iob_stats(ws63_native_stats *out)
{ if (out) { unsigned int k=osal_irq_lock(); *out=stats; osal_irq_restore(k); } }

void lm_gle_send_llcp_iob_terminate_ind(uint16_t iob,uint8_t reason)
{
    binding snapshot; unsigned int k=osal_irq_lock(); binding *b=find(iob);
    if (!b || b->acb==UINT16_MAX || !evt_task_comm_env_get(b->acb)) { stats.terminate_failed++; osal_irq_restore(k); return; }
    snapshot=*b; osal_irq_restore(k);
    /* Same native LLCP envelope as lm_gle_send_llcp_terminate_ind:
     * opcode(LE16), internal control byte, logical-link-id(LE24), reason.
     * Standard on-air opcode0x001E and payload4 bytes, T/XS10002 §7.3.2.32.
     * The parent ACB transports signaling, source remains the IOB LM FSM. */
    uint8_t *p=fsm_msg_alloc(7);
    if (!p) { k=osal_irq_lock(); stats.terminate_failed++; osal_irq_restore(k); return; }
    p[0]=0x1e; p[1]=0; p[2]=0;
    p[3]=(uint8_t)snapshot.logical_id; p[4]=(uint8_t)(snapshot.logical_id>>8);
    p[5]=(uint8_t)(snapshot.logical_id>>16); p[6]=reason;
    k=osal_irq_lock(); b=find(iob);
    if (!b || b->generation!=snapshot.generation || b->terminating) {
        stats.terminate_failed++; osal_irq_restore(k); fsm_msg_buf_free(p); return;
    }
    b->terminating=1; osal_irq_restore(k);
    fsm_send_msg(0x200000u|iob,0x2d0000u|snapshot.acb,0xb0006,p);
    k=osal_irq_lock(); stats.terminate_queued++; osal_irq_restore(k);
}

void lm_gle_iob_send_terminate_process(void *env,uint16_t iob,uint8_t reason)
{
    if (!env || env!=lm_comm_get_desc_env(iob)) { return; }
    /* Install WAIT_TX_ACK and timer BEFORE enqueue, so a rapid ACK cannot race
     * the transition. Native ACK/timeout handlers still end the scheduler and
     * wait for0xb004b before deleting environment/SED. No direct destruction. */
    fsm_trans_state_ext(env,77,109);
    lm_gle_iob_del_all_srv_fsm(env);
    fsm_msg_restore_to_head_ext((uint8_t *)env+24,42,111);
    btc_timer_set(0xb0044,u32(env),u16((const uint8_t *)env+58));
    lm_gle_send_llcp_iob_terminate_ind(iob,reason);
}

/* The stock ACK table routes opcode0x1e to the ACB LM, regardless of PID.
 * Inspect the actually ACKed TXPD before its native tx-node free. An IOB
 * termination must acknowledge the IOB FSM, not tear down its parent ACB.
 * Other LLCP/data traffic retains the native behavior exactly. */
void evt_task_gle_acb_tx_ack_tx_node(void *env,void *node,const void *txpd,uint32_t fsm_id)
{
    (void)env;
    const uint8_t *n=node, *pd=txpd;
    if (!n || !pd) { return; }
    const uint8_t *kind;
#ifdef WS63_AUDIO_NATIVE_TEST
    /* A test fixture uses a native pointer stored at offset12 on a 64-bit host. */
    memcpy(&kind,n+12,sizeof(kind));
#else
    kind=(const uint8_t *)(uintptr_t)u32(n+12);
#endif
    if (!kind || *kind!=1) { return; }
    uint32_t offset=u16(pd+4);
    if (offset>g_em_size || g_em_size-offset<7) { return; }
    const volatile uint8_t *p=(const volatile uint8_t *)(EM_BASE+offset);
#ifdef WS63_AUDIO_LLCP
    if(ws63_native_llcp_ack(env,(uint16_t)fsm_id,p,g_em_size-offset)) { return; }
#endif
    uint16_t opcode=u16(p);
    if (opcode==0x1e) {
        uint32_t id=p[3]|((uint32_t)p[4]<<8)|((uint32_t)p[5]<<16);
        unsigned int k=osal_irq_lock();
        for (unsigned i=0;i<2;i++) {
            binding *b=&links[i];
            if (b->active && b->terminating && b->acb==(uint16_t)fsm_id && b->logical_id==id) {
                uint16_t iob=b->iob; b->terminating=0; stats.terminate_acked++;
                osal_irq_restore(k); fsm_send_basic_msg(fsm_id,0x200000u|iob,0xb0048); return;
            }
        }
        osal_irq_restore(k);
    }
    evt_task_gle_acb_llcp_ack(fsm_id,opcode);
}

int __wrap_lm_gle_llcp_terminate_act(void *message)
{
    if (!message) { return 0; }
    const uint8_t *m=message;
    /* Invoked after the native LLCP table's length/role/security checks.
     * Its 7-byte envelope begins at FSM payload+20. */
    uint32_t id=m[23]|((uint32_t)m[24]<<8)|((uint32_t)m[25]<<16);
    uint16_t acb=u16(m+12), target=UINT16_MAX;
    unsigned int k=osal_irq_lock();
    for (unsigned i=0;i<2;i++) {
        if (links[i].active && links[i].acb==acb && links[i].logical_id==id) { target=links[i].iob; break; }
    }
    osal_irq_restore(k);
    if (target==UINT16_MAX) { return __real_lm_gle_llcp_terminate_act(message); }
    uint8_t *p=fsm_msg_alloc(7);
    if (!p) { k=osal_irq_lock(); stats.terminate_failed++; osal_irq_restore(k); return 0; }
    memcpy(p,m+20,7);
    /* 0x6004c is the LOCAL legacy IOB FSM event, never an on-air opcode.
     * Sending opcode0x004c on air would mean a different operation in V2.2. */
    fsm_send_msg(u32(m+8),0x200000u|target,0x6004c,p);
    k=osal_irq_lock(); stats.terminate_received++; osal_irq_restore(k);
    return 0; /* native dispatcher releases the original message once */
}
