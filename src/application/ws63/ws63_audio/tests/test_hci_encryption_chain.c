/* Production SM queue -> command owner, modeled native HCI FIFO/free.
 * No keys/Controller/encrypted-radio or future-producer-fence claim. */
#define main inherited_hci_owner_models
#include "test_native_hci_owner.c"
#undef main
#include "ws63_native_security_queue.h"
void *btos_new(uint32_t n) {(void)n;assert(0);return NULL;}
void *__real__list_s_node_new(uint32_t n) {(void)n;assert(0);return NULL;}
/* This legacy SM-only fixture never posts internal HCI events. */
static int hci_instance;
void *hci_fsminst=&hci_instance;
void fsm_free(void *i,uint32_t e,void *a) {(void)i;(void)e;(void)a;assert(0);}
void hci_tl_gle_recv_event_proc(void *i,uint32_t e,void *a) {(void)i;(void)e;(void)a;assert(0);}
void __real_fsm_event_func_internal(void *i,ws63_security_event r,ws63_security_event c,void *a,uint32_t f)
{(void)i;(void)r;(void)c;(void)a;(void)f;assert(0);}
static int instance;
void *g_gle_fsminst=&instance;
void *gle_dm_secu_link_find_by_rmt_addr(const uint8_t *address)
{ assert(address);return NULL; }
static uint8_t pair_record[92],pair_parent_fixture[24];
void *gle_dm_secu_link_find_by_handle(uint16_t handle)
{assert(handle==0);return pair_record;}
void *ws63_security_pair_test_parent(const void *record)
{assert(record==pair_record);return pair_parent_fixture;}
static struct {void *instance,*arg;ws63_security_event run,cancel;} posted;
static void *submitted_node;
static unsigned sm_arguments;
void __real_fsm_event_func_external(void *i,ws63_security_event run,ws63_security_event cancel,void *a,uint32_t f)
{assert(!locked && f==1 && !posted.run);posted.instance=i;posted.run=run;posted.cancel=cancel;posted.arg=a;}
void gle_fsm_free_arg(void *i,uint32_t e,void *a)
{(void)i;assert(e==221);if(a) {assert(sm_arguments);free(a);--sm_arguments;}}
#define UNUSED(name) void name(void *i,uint32_t e,void *a) {(void)i;(void)e;(void)a;assert(0);}
UNUSED(gle_sm_pairing_start_core)
UNUSED(gle_sm_pairing_remove_core)
UNUSED(gle_sm_pairing_remove_all_core)
UNUSED(gle_sm_set_all_unpaired_core)
UNUSED(gle_sm_recover_key_core)
UNUSED(gle_sm_timer_rtx)
static void deliver_security(void *i,uint32_t e,void *a,unsigned kind)
{
    assert(i==g_gle_fsminst && e==1 && kind<WS63_HCI_SECURITY_COUNT);
    assert(kind==WS63_HCI_SECURITY_QUERY?(!a && !sm_arguments):(a && sm_arguments));
    ws63_native_security_queue_stats sm;ws63_native_security_queue_get_stats(&sm);
    assert(sm.pending==1 && ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
    unsigned before=stats.security[kind].submitted;
    submitted_node=send(ws63_hci_security_raw(kind));
    ws63_native_security_queue_get_stats(&sm);
    assert(sm.pending==1 && stats.pending==1 && stats.security[kind].submitted==before+1u &&
        stats.security[kind].submitted==stats.security[kind].retired+1u);
    if(a) {free(a);--sm_arguments;}
}
void gle_sm_cmd_enable_encryption(void *i,uint32_t e,void *a)
{deliver_security(i,e,a,WS63_HCI_SECURITY_START);}
void gle_sm_cmd_encrypt_param_req_reply(void *i,uint32_t e,void *a)
{deliver_security(i,e,a,WS63_HCI_SECURITY_REPLY);}
void gle_sm_cmd_encrypt_param_req_negative_reply(void *i,uint32_t e,void *a)
{deliver_security(i,e,a,WS63_HCI_SECURITY_NEGATIVE);}
void gle_sm_cmd_read_support_crypto_algo(void *i,uint32_t e,void *a)
{deliver_security(i,e,a,WS63_HCI_SECURITY_QUERY);}
int main(void)
{
    const ws63_security_event handlers[WS63_HCI_SECURITY_COUNT]={gle_sm_cmd_enable_encryption,
        gle_sm_cmd_encrypt_param_req_reply,gle_sm_cmd_encrypt_param_req_negative_reply,gle_sm_cmd_read_support_crypto_algo};
    const uint32_t raw_ids[4]={0x119c03u,0x1c05u,0x1c06u,0x1c07u};
    for(unsigned n=0;n<4;n++) {
        assert(ws63_hci_security_raw(n)==raw_ids[n] && ws63_hci_security_raw_class(raw_ids[n])==n);
        assert(ws63_hci_security_opcode_class((uint16_t)(raw_ids[n]&0x7fff))==n);
        for(unsigned b=16;b<32;b++)assert(ws63_hci_security_raw_class(raw_ids[n]^(1u<<b))==WS63_HCI_SECURITY_COUNT);
    }
    for(unsigned op=0;op<65536;op++) {
        unsigned expected=WS63_HCI_SECURITY_COUNT;
        for(unsigned n=0;n<4;n++)if((raw_ids[n]&0x7fff)==op)expected=n;
        assert(ws63_hci_security_opcode_class((uint16_t)op)==expected);
    }
    assert(ws63_hci_security_raw(4)==0 && ws63_hci_security_raw_class(0x11c05)==4 && ws63_hci_security_raw_class(0x1c03)==4);
    for(unsigned kind=0;kind<WS63_HCI_SECURITY_COUNT;kind++) {
        void *arg=NULL;if(kind!=WS63_HCI_SECURITY_QUERY) {arg=calloc(1,kind==WS63_HCI_SECURITY_START?22u:kind==WS63_HCI_SECURITY_REPLY?20u:2u);assert(arg);++sm_arguments;}
        assert(ws63_native_security_queue_post(g_gle_fsminst,handlers[kind],gle_fsm_free_arg,arg,1));
        assert(ws63_native_security_queue_quiescent()==AUDIO_E_BUSY && ws63_native_hci_owner_quiescent()==AUDIO_OK);
        posted.run(posted.instance,1,posted.arg);posted.run=NULL;
        assert(!sm_arguments && ws63_native_security_queue_quiescent()==AUDIO_OK && stats.pending==1);
        busy();gle_hci_command_clear(); /* queued, not yet in native live list */
        assert(stats.pending==1 && stats.security[kind].submitted==stats.security[kind].retired+1u);
        list(submitted_node);uint16_t opcode=ws63_hci_security_opcode(kind);
        ((uint8_t *)submitted_node)[8]=(uint8_t)opcode;((uint8_t *)submitted_node)[9]=(uint8_t)(opcode>>8);
        void *node=NULL;uint32_t serial=0;
        assert(ws63_native_hci_owner_timer_claim(opcode,&node,&serial)==AUDIO_OK && node==submitted_node);
        assert(ws63_native_hci_owner_timer_current(node,serial,opcode));
        remove_node(node);assert(stats.security[kind].retired==1 && !stats.pending && allocated==freed);
        synchronous=1;for(unsigned n=0;n<1000;n++)(void)send(raw_ids[kind]);synchronous=0;
        assert(stats.security[kind].submitted==1001 && stats.security[kind].retired==1001);
        list(send(raw_ids[kind]));gle_hci_command_clear();
        assert(stats.security[kind].submitted==stats.security[kind].retired && !stats.pending);
    }
    unsigned count=stats.submitted;
    assert(ws63_native_security_queue_post(g_gle_fsminst,handlers[3],gle_fsm_free_arg,NULL,1));
    posted.cancel(NULL,221,posted.arg);posted.run=NULL;
    assert(ws63_native_security_queue_quiescent()==AUDIO_OK && stats.submitted==count);
    remove_node(send(0x11c03));remove_node(send(WS63_HCI_ENCRYPT_OPCODE));
    assert(stats.submitted==count && allocated==freed && ws63_native_hci_owner_quiescent()==AUDIO_OK);
    puts("four SM/HCI custody classes, exact IDs, queued/inline/clear/null-query cancel MODEL; no Controller/reuse claim");return 0;
}
