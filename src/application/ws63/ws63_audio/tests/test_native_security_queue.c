/* Native FSM is a deterministic model. Private reset is TEST ONLY; production
 * tokens and sticky faults are never reset to permit a new security session. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define WS63_AUDIO_NATIVE_TEST 1
#include "../platform/ws63_native_security_queue.c"
static unsigned locks,irq,runs,freed,mode,nqueued,last_event;
static long tid=10;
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
typedef struct { void *i,*a;ws63_security_event run,drop; } queued;
static queued queue[64];
static unsigned payload[64];
static uint8_t pair_records[2][92],pair_parents[2][24];
static void *model_pair_record,*model_pair_parent;
void *gle_dm_secu_link_find_by_rmt_addr(const uint8_t *address)
{ assert(address);return model_pair_record; }
void *ws63_security_pair_test_parent(const void *record)
{ assert(record==pair_records[0] || record==pair_records[1]);return model_pair_parent; }
unsigned osal_irq_lock(void) { return locks++; }
void osal_irq_restore(unsigned key) { assert(locks==key+1);locks=key; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
void gle_fsm_free_arg(void *i,uint32_t e,void *a)
{
    assert(!i && !locks && !irq && (e==221 || e==204 || e==17));
    if(a) { unsigned *p=a;assert(!*p);++*p; }
    ++freed;
}
static void consume(void *i,uint32_t e,void *a)
{
    assert(i==g_gle_fsminst && !locks && !irq);++runs;last_event=e;
    assert(ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
    if(mode==3) {
        mode=0;
        assert(ws63_native_security_queue_post(i,gle_sm_pairing_start_core,gle_fsm_free_arg,&payload[63],1));
    }
    if(a) { unsigned *p=a;assert(!*p);++*p; }
}
#define HANDLER(name) void name(void *i,uint32_t e,void *a) { consume(i,e,a); }
HANDLER(gle_sm_pairing_start_core)
HANDLER(gle_sm_pairing_remove_core)
HANDLER(gle_sm_pairing_remove_all_core)
HANDLER(gle_sm_set_all_unpaired_core)
HANDLER(gle_sm_recover_key_core)
HANDLER(gle_sm_cmd_enable_encryption)
HANDLER(gle_sm_cmd_encrypt_param_req_reply)
HANDLER(gle_sm_cmd_encrypt_param_req_negative_reply)
HANDLER(gle_sm_cmd_read_support_crypto_algo)
HANDLER(gle_sm_timer_rtx)
#undef HANDLER
void __real_fsm_event_func_external(void *i,ws63_security_event fn,ws63_security_event drop,void *a,uint32_t flag)
{
    assert(!locks && flag==1 && nqueued<64);
    queue[nqueued++]=(queued){i,a,fn,drop};
    if(mode==1 || mode==2) {
        if(mode==1)fn(i,17,a);else drop(NULL,221,a);
        /* Handler finished before the producer resumes: ticket still pinned. */
        assert(stats.pending==1 && ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
    }
}
static void reset_model(void)
{
    assert(!locks);memset(tickets,0,sizeof(tickets));memset(&stats,0,sizeof(stats));
    memset(payload,0,sizeof(payload));memset(queue,0,sizeof(queue));
    serial=irq=runs=freed=mode=nqueued=last_event=0;tid=10;
}
static void post(unsigned n)
{ assert(ws63_native_security_queue_post(g_gle_fsminst,gle_sm_pairing_start_core,gle_fsm_free_arg,&payload[n],1)); }
static void dispatch(unsigned n,int discard)
{
    queued *q=&queue[n];if(discard)q->drop(NULL,221,q->a);else q->run(q->i,17,q->a);
}
int main(int argc,char **argv)
{
    if(argc==2) {
        reset_model();model_pair_record=pair_records[0];model_pair_parent=pair_parents[0];
        pair_parents[0][18]=pair_parents[1][18]=3;
        ws63_security_pair_release lease={.epoch=0x6353,.handle=7},saved=lease;
        if(!strcmp(argv[1],"stable") || !strcmp(argv[1],"missing-native") || !strcmp(argv[1],"release-other")) {
            if(!strcmp(argv[1],"missing-native"))model_pair_record=NULL;
            post(0);
            if(!strcmp(argv[1],"release-other")) {
                pair_parents[1][18]=4;
                assert(ws63_native_security_link_release_begin(pair_parents[1],&lease)==AUDIO_OK);
                assert(ws63_native_security_link_release_end(&lease)==AUDIO_OK);
            }
            dispatch(0,0);assert(runs==1 && stats.executed==1 && !stats.pair_cancelled && payload[0]==1);
        } else if(!strcmp(argv[1],"bad-release")) {
            irq=1;assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_E_CONTEXT);
            irq=0;assert(!memcmp(&lease,&saved,sizeof(lease)));
            pair_parents[0][18]=32;
            assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_E_ARGUMENT && !memcmp(&lease,&saved,sizeof(lease)));
            assert(!stats.pair_release_pending && !pair_releasing[3] && ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
            return 0;
        } else if(!strcmp(argv[1],"overflow")) {
            pair_epochs[3]=UINT32_MAX-1u;
            post(0);
            assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_E_RESOURCE && !memcmp(&lease,&saved,sizeof(lease)));
            assert(pair_epochs[3]==UINT32_MAX-1u && !pair_releasing[3] && !stats.pair_release_pending);
            dispatch(0,0);assert(!runs && stats.pair_cancelled==1 && payload[0]==1 && !stats.pending);
            return 0;
        } else if(!strcmp(argv[1],"return-context")) {
            assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_OK);
            irq=1;assert(ws63_native_security_link_release_end(&lease)==AUDIO_E_CONTEXT && stats.pair_release_pending==1);
            irq=0;tid=20;assert(ws63_native_security_link_release_end(&lease)==AUDIO_E_CONTEXT && stats.pair_release_pending==1);
            tid=10;assert(ws63_native_security_link_release_end(&lease)==AUDIO_OK && !stats.pair_release_pending);
            assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);return 0;
        } else if(!strcmp(argv[1],"end-stale")) {
            assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_OK);
            ws63_security_pair_release wrong=lease;wrong.epoch+=2;
            assert(ws63_native_security_link_release_end(&wrong)==AUDIO_E_STALE && stats.pair_release_pending==1 && pair_releasing[3]);
            assert(ws63_native_security_link_release_end(&lease)==AUDIO_OK && !stats.pair_release_pending && !pair_releasing[3]);
            assert(ws63_native_security_link_release_end(&lease)==AUDIO_E_STALE && pair_epochs[3]==2);
            return 0;
        } else {
            int during=!strcmp(argv[1],"release-post") || !strcmp(argv[1],"release-inline");
            if(during)assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_OK);
            if(!strcmp(argv[1],"release-inline"))mode=1;
            if(!strcmp(argv[1],"missing"))model_pair_record=NULL;
            post(0);
            if(!strcmp(argv[1],"pair"))model_pair_parent=pair_parents[1];
            else if(!strcmp(argv[1],"record"))model_pair_record=pair_records[1];
            else if(!strcmp(argv[1],"missing"))model_pair_record=pair_records[0];
            else if(!strcmp(argv[1],"handle"))pair_parents[0][18]=4;
            else if(!strcmp(argv[1],"release"))assert(ws63_native_security_link_release_begin(pair_parents[0],&lease)==AUDIO_OK);
            else assert(during);
            if(lease.epoch!=saved.epoch) {
                assert(ws63_native_security_queue_quiescent()==AUDIO_E_BUSY);
                assert(ws63_native_security_link_release_end(&lease)==AUDIO_OK);
            }
            if(mode!=1)dispatch(0,0);
            assert(!runs && stats.cancelled==1 && stats.pair_cancelled==1 && payload[0]==1);
            if(!strcmp(argv[1],"release")) {
                /* Exact record/parent/handle address reuse after observed
                 * native release: only a NEW captured ticket may run. */
                post(1);dispatch(1,0);assert(runs==1 && payload[1]==1 && stats.pair_release_entries==1 && stats.pair_release_returns==1);
            }
        }
        assert(!stats.pending && ws63_native_security_queue_quiescent()==AUDIO_OK);
        printf("PAIR_CONTEXT_MODEL case=%s runs=%u cancelled=%u captured=%u checked=%u release_entries=%u release_returns=%u pending=%u native_context=fixture\n",
            argv[1],runs,stats.pair_cancelled,stats.pair_captured,stats.pair_checked,
            stats.pair_release_entries,stats.pair_release_returns,stats.pair_release_pending);return 0;
    }
    assert(argc==1);
    reset_model();
    assert(!ws63_native_security_queue_post(g_gle_fsminst,consume,gle_fsm_free_arg,NULL,1));
    for(unsigned n=0;n<10;n++)
        assert(ws63_native_security_queue_post(g_gle_fsminst,selected[n],gle_fsm_free_arg,n==2?NULL:&payload[n],1));
    assert(stats.pending==10 && stats.high==10 && !runs);
    for(unsigned n=0;n<10;n++)dispatch(n,0);
    assert(runs==10 && last_event==17 && stats.executed==10 && !stats.pending);
    assert(ws63_native_security_queue_quiescent()==AUDIO_OK);
    for(unsigned m=1;m<=2;m++) {
        reset_model();mode=m;post(0);
        assert(!stats.pending && payload[0]==1 && stats.executed+stats.cancelled==1);
        assert(ws63_native_security_queue_quiescent()==AUDIO_OK);
    }
    reset_model();post(0);mode=3;dispatch(0,0);
    assert(stats.pending==1 && nqueued==2);dispatch(1,0);
    assert(runs==2 && stats.high==2 && !stats.pending && payload[63]==1);
    reset_model();post(0);tid=20;post(1);tid=30;
    dispatch(0,0);dispatch(1,0);
    assert(stats.producer_tid==-1 && stats.consumer_tid==30 && !stats.pending);
    tid=10;assert(ws63_native_security_queue_quiescent()==AUDIO_E_CONTEXT);
    reset_model();post(0);dispatch(0,0);post(1);queued old=queue[0];
    old.run(old.i,17,old.a);
    assert(runs==1 && payload[1]==0 && stats.pending==1 && stats.stale==1);
    dispatch(1,1);assert(payload[1]==1 && stats.pending==0);
    assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    reset_model();for(unsigned n=0;n<20;n++)post(n);
    post(20);assert(freed==1 && payload[20]==1 && nqueued==20 && stats.rejected==1);
    for(unsigned n=0;n<20;n++)dispatch(n,1);
    assert(!stats.pending && freed==21 && stats.cancelled==20);
    assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    for(unsigned e=0;e<2;e++) {
        reset_model();post(0);queue[0].drop(NULL,e?204:17,queue[0].a);
        assert(freed==1 && !stats.pending && !stats.failures);
    }
    reset_model();serial=TOKEN_MAX;post(0);
    assert(freed==1 && !nqueued && !stats.pending && stats.failures==1);
    for(unsigned v=0;v<4;v++) {
        reset_model();irq=v==0;
        assert(ws63_native_security_queue_post(v==1?NULL:g_gle_fsminst,
            gle_sm_pairing_start_core,v==2?consume:gle_fsm_free_arg,&payload[0],v==3?0:1));
        irq=0;assert(stats.pending==1 && stats.failures==1 && !nqueued && !payload[0]);
        assert(ws63_native_security_queue_quiescent()==AUDIO_E_RESOURCE);
    }
    reset_model();post(0);dispatch(0,0);post(1);tid=20;dispatch(1,0);
    assert(runs==1 && stats.pending==1 && !payload[1] && stats.failures==1);
    reset_model();post(0);irq=1;dispatch(0,0);irq=0;
    assert(!runs && stats.pending==1 && !payload[0] && stats.failures==1);
    reset_model();post(0);queue[0].run(NULL,17,queue[0].a);
    assert(!runs && stats.pending==1 && !payload[0] && stats.failures==1);
    ws63_native_security_queue_stats copy;ws63_native_security_queue_get_stats(&copy);
    assert(!memcmp(&copy,&stats,sizeof(copy)) && !locks);
    puts("selected SM queue ownership: pass (host model; excludes armed timers/RF)");
    return 0;
}
