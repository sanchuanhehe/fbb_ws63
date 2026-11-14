/* Production SM queue -> command owner, modeled native HCI FIFO/free.
 * No keys/Controller/encrypted-radio or future-producer-fence claim. */
#define main inherited_hci_owner_models
#include "test_native_hci_owner.c"
#undef main
#include "ws63_native_security_queue.h"
static int instance;
void *g_gle_fsminst=&instance;
static struct {void *instance,*arg;ws63_security_event run,cancel;} posted;
static void *submitted_node;
static unsigned sm_arguments;
void __real_fsm_event_func_external(void *i,ws63_security_event run,ws63_security_event cancel,void *a,uint32_t f)
{assert(!locked && f==1 && !posted.run);posted.instance=i;posted.run=run;posted.cancel=cancel;posted.arg=a;}
void gle_fsm_free_arg(void *i,uint32_t e,void *a)
{(void)i;assert(e==221 && a && sm_arguments);free(a);--sm_arguments;}
#define UNUSED(name) void name(void *i,uint32_t e,void *a) {(void)i;(void)e;(void)a;assert(0);}
UNUSED(gle_sm_pairing_start_core)
UNUSED(gle_sm_pairing_remove_core)
UNUSED(gle_sm_pairing_remove_all_core)
UNUSED(gle_sm_set_all_unpaired_core)
UNUSED(gle_sm_recover_key_core)
UNUSED(gle_sm_cmd_encrypt_param_req_reply)
UNUSED(gle_sm_cmd_encrypt_param_req_negative_reply)
UNUSED(gle_sm_cmd_read_support_crypto_algo)
UNUSED(gle_sm_timer_rtx)
void gle_sm_cmd_enable_encryption(void *i,uint32_t e,void *a)
{
    assert(i==g_gle_fsminst && e==1 && a && sm_arguments);
    ws63_native_security_queue_stats sm;ws63_native_security_queue_get_stats(&sm);
    assert(sm.pending==1 && ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
    submitted_node=send(WS63_HCI_ENCRYPT_RAW);
    ws63_native_security_queue_get_stats(&sm);
    assert(sm.pending==1 && stats.pending==1 && stats.encryption_submitted==1 && !stats.encryption_retired);
    free(a);--sm_arguments;
}
int main(void)
{
    void *arg=malloc(1);assert(arg);++sm_arguments;
    assert(ws63_native_security_queue_post(g_gle_fsminst,gle_sm_cmd_enable_encryption,gle_fsm_free_arg,arg,1));
    assert(ws63_native_security_queue_quiescent()==AUDIO_E_BUSY && ws63_native_hci_owner_quiescent()==AUDIO_OK);
    posted.run(posted.instance,1,posted.arg);posted.run=NULL;
    assert(!sm_arguments && ws63_native_security_queue_quiescent()==AUDIO_OK && stats.pending==1);
    busy();gle_hci_command_clear(); /* not yet in native live list: cannot retire */
    assert(stats.pending==1 && !stats.encryption_retired && !freed);
    list(submitted_node);((uint8_t *)submitted_node)[8]=3;((uint8_t *)submitted_node)[9]=0x1c;
    void *node=NULL;uint32_t serial=0;
    assert(ws63_native_hci_owner_timer_claim(WS63_HCI_ENCRYPT_OPCODE,&node,&serial)==AUDIO_OK && node==submitted_node);
    assert(ws63_native_hci_owner_timer_current(node,serial,WS63_HCI_ENCRYPT_OPCODE));
    remove_node(node);assert(stats.encryption_retired==1 && !stats.pending && allocated==freed);
    synchronous=1;
    for(unsigned n=0;n<1000;n++)(void)send(WS63_HCI_ENCRYPT_RAW);
    synchronous=0;assert(stats.encryption_submitted==1001 && stats.encryption_retired==1001);
    list(send(WS63_HCI_ENCRYPT_RAW));gle_hci_command_clear();
    assert(stats.encryption_submitted==stats.encryption_retired && !stats.pending);
    /* pack_hci_gle_par a2 metadata and a bare opcode are NOT the raw a0 ID. */
    unsigned count=stats.submitted;
    remove_node(send(0x11c03));remove_node(send(WS63_HCI_ENCRYPT_OPCODE));
    assert(stats.submitted==count && allocated==freed && ws63_native_hci_owner_quiescent()==AUDIO_OK);
    puts("SM to HCI command custody has no modeled retirement gap; no Controller/reuse claim");return 0;
}
