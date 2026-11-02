/* Actual adapter with model native queues/owners; not controller/RF evidence. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "../platform/ws63_native_hci_rx.c"
int ws63_native_hci_timer_fallback(void *i,ws63_hci_timer_event f,ws63_hci_timer_event c,void *a,uint32_t flag)
{ (void)i;(void)f;(void)c;(void)a;(void)flag;return 0; }
void *hci_fsminst=(void *)(uintptr_t)0x1000;
void *g_gle_fsminst=(void *)(uintptr_t)0x3000;
uint8_t g_max_nb_active_link=16;
static unsigned locked,irq,allocated,freed,called,native_posted,queued,sync_cancel;
static long tid=9;
static uint8_t env_storage[3];
static void *env[2]={env_storage,env_storage+1};
static uint8_t types[2]={7,7};
static void *retained;
static unsigned retain_fragment,nested;
static uint8_t link_storage[2][96];
static void *fragments[2];
static unsigned clears,removes,clear_fails;
static unsigned parameter_called,parameter_freed,parameter_nested,preempt;
static unsigned link_present[2]={1,1};
static struct { void *instance,*argument;event_fn run,cancel;uint32_t flag; } events[24];
unsigned osal_irq_lock(void) { return locked++; }
void osal_irq_restore(unsigned key) { assert(locked==key+1);locked=key; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
void *evt_task_comm_env_get(uint16_t handle)
{ assert(locked && !irq);return handle<2?env[handle]:NULL; }
uint8_t em_get_sed_type(uint16_t handle)
{ assert(locked && !irq && handle<2);return types[handle]; }
void fsm_free(void *instance,uint32_t event,void *argument)
{
    (void)instance;(void)event;assert(!locked && !irq && argument);++freed;free(argument);
}
void *gle_device_link_get_by_rmt_addr(const uint8_t *peer)
{
    assert(locked && !irq);
    if(peer[0]!=0x63 || peer[1]>1 || !link_present[peer[1]])return NULL;
    return link_storage[peer[1]];
}
void gle_fsm_free_arg(void *instance,uint32_t event,void *argument)
{
    ++parameter_freed;fsm_free(instance,event,argument);
}
static void parameter_post(unsigned handle)
{
    uint8_t *p=calloc(1,23);assert(p);++allocated;
    p[4]=0x63;p[5]=(uint8_t)handle;p[10]=80;p[12]=80;
    link_storage[handle][18]=(uint8_t)handle;
    __wrap_fsm_event_func_external(g_gle_fsminst,gle_connection_param_update,gle_fsm_free_arg,p,1);
}
void gle_connection_param_update(void *instance,uint32_t event,void *argument)
{
    assert(instance==g_gle_fsminst && event==1 && tid==7 && !locked && !irq);
    const uint8_t *p=argument;assert(p[4]==0x63 && p[10]==80);
    assert(ws63_native_hci_rx_quiescent(p[5])==AUDIO_E_BUSY);
    assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_BUSY);++parameter_called;
    if(parameter_nested) { parameter_nested=0;parameter_post(p[5]); }
    /* Real native consumer hands off HCI and then frees its request. This
     * model only checks that exact first-stage ownership, not HCI retirement. */
    fsm_free(instance,event,argument);
}
void gle_hci_clear_recv_buffer(void *link)
{
    assert(!locked && !irq && tid==7);++clears;
    unsigned i=link==link_storage[0]?0u:1u;
    assert(link==link_storage[i] && fragments[i]);
    if(clear_fails)return;
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
    if(probe.attempted) {
        __wrap_btos_free(fragments[i]);__wrap_btos_free((void *)(uintptr_t)0x1000);
    } else
#endif
    fsm_free(NULL,0,fragments[i]);
    fragments[i]=NULL;
    memset(link_storage[i]+76,0,8);
}
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
void *btos_new(uint32_t size)
{ void *p=calloc(1,size);assert(p);++allocated;return p; }
void __real_btos_free(void *p)
{ if(p && p!=(void *)(uintptr_t)0x1000)fsm_free(NULL,0,p); }
void *gle_device_link_get_by_handle(uint16_t handle)
{ assert(!locked && !irq && tid==7);return handle<2?link_storage[handle]:NULL; }
uint32_t gle_hci_acb_data_recv(void *link,void *payload,uint32_t flag)
{
    assert(!locked && !irq && tid==7 && flag==1 && link==link_storage[0]);
    const uint8_t expected[]={4,0,0,0,0x71,0x63,0xa5,0x5a};
    assert(!memcmp(payload,expected,sizeof(expected)) && !fragments[0]);
    fragments[0]=payload;link_storage[0][34]=1;
    link_storage[0][76]=8;link_storage[0][77]=16;
    link_storage[0][80]=8;link_storage[0][81]=16;
    return 0;
}
int osal_printk(const char *format,...) { (void)format;return 0; }
#endif
void *__real_gle_device_link_remove(void *link)
{
    assert(!locked && !irq && link);++removes;
    return link; /* Preserve native unlink result; caller owns final link free. */
}
void __real_fsm_event_func_external(void *instance,event_fn run,event_fn cleanup,void *argument,uint32_t flag)
{
    assert(!locked && !irq);++native_posted;
    if(sync_cancel || preempt) {
        long saved=tid;tid=7;
        if(sync_cancel)cleanup(NULL,221,argument);else run(instance,1,argument);
        assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_BUSY);
        tid=saved;return;
    }
    assert(queued<24);
    events[queued].instance=instance;events[queued].argument=argument;
    events[queued].run=run;events[queued].cancel=cleanup;events[queued++].flag=flag;
}
static void *buffer(unsigned handle)
{
    uint8_t *p=calloc(1,11);assert(p);++allocated;
    p[0]=7;p[2]=1;p[4]=1; /* actual transport type consumed, offset advanced */
    p[5]=(uint8_t)handle;p[6]=(uint8_t)(handle>>8);p[7]=2;p[9]=0xab;p[10]=0xcd;
    return p;
}
static void post(unsigned handle)
{ __wrap_fsm_event_func_external(hci_fsminst,hci_tl_gle_recv_acb_data_proc,fsm_free,buffer(handle),1); }
void hci_tl_gle_recv_acb_data_proc(void *instance,uint32_t event,void *argument)
{
    assert(instance==hci_fsminst && event==1 && tid==7 && !locked && !irq);
    const uint8_t *p=argument;assert(p[9]==0xab && p[10]==0xcd);
    assert(ws63_native_hci_rx_quiescent(p[5])==AUDIO_E_BUSY);++called;
    if(nested) { nested=0;post(p[5]); }
    if(retain_fragment) { assert(!retained);retained=argument; }
    else fsm_free(instance,event,argument);
}
static void one(int cancelled)
{
    assert(queued);event_fn fn=cancelled?events[0].cancel:events[0].run;
    void *instance=events[0].instance,*arg=events[0].argument;uint32_t flag=events[0].flag;
    --queued;memmove(events,events+1,queued*sizeof(events[0]));
    fn(cancelled?NULL:instance,cancelled?221:flag,arg);
}
static void drain(int cancelled) { while(queued)one(cancelled); }
static void settled(void)
{
    ws63_native_hci_rx_stats s;ws63_native_hci_rx_get_stats(&s);
    assert(!s.pending && s.queued==s.executed+s.discarded);
    assert(!queued && !locked && allocated==freed);
}
int main(int argc,char **argv)
{
    if(argc>1 && !strncmp(argv[1],"parameter",9)) {
        tid=7;
        if(!strcmp(argv[1],"parameter-full")) {
            for(unsigned i=0;i<SLOTS;++i)post(0);
            parameter_post(0);assert(parameter_queue_stats.rejected==1 && context_fault);
            assert(parameter_freed==1 && !parameter_called && queued==SLOTS);
            drain(0);settled();
            assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_CONTEXT);
        } else if(!strcmp(argv[1],"parameter-context")) {
            parameter_post(0);drain(0);parameter_post(0);tid=8;one(0);
            assert(parameter_called==1 && parameter_queue_stats.pending==1 && context_fault);
            assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_CONTEXT);
            /* Simulated power loss only: production must retain this slot. */
            for(unsigned i=0;i<SLOTS;++i)if(packets[i].used)free(packets[i].argument);
        } else {
            assert(!strcmp(argv[1],"parameter"));
            parameter_post(0);post(1);drain(0);
            assert(parameter_called==1 && called==1 && !parameter_freed);
            /* Same pointer/address/handle reuse must not revive a queued old request. */
            parameter_post(0);parameter_post(1);ws63_native_hci_rx_retire(0);
            parameter_post(0);env[0]=NULL;ws63_native_hci_rx_retired(0);env[0]=env_storage;
            drain(0);assert(parameter_called==2 && parameter_freed==2);
            parameter_post(0);link_present[0]=0;drain(0);link_present[0]=1;
            assert(parameter_called==2 && parameter_freed==3);
            parameter_post(0);g_gle_fsminst=(void *)(uintptr_t)0x4000;drain(0);
            assert(parameter_called==2 && parameter_freed==4);
            parameter_post(0);drain(1);assert(parameter_freed==5);
            sync_cancel=1;parameter_post(0);sync_cancel=0;assert(parameter_freed==6);
            preempt=1;
            for(unsigned i=0;i<1000;++i)parameter_post(i&1u);
            preempt=0;assert(parameter_called==1002);
            parameter_nested=1;parameter_post(0);drain(0);assert(parameter_called==1004);
            tid=6;parameter_post(0);tid=7;drain(0);
            ws63_native_hci_rx_stats snapshot;ws63_native_parameter_queue_get_stats(&snapshot);
            assert(snapshot.producer_tid==-1 && snapshot.consumer_tid==7 && !snapshot.pending);
            assert(snapshot.executed==parameter_called && snapshot.discarded==parameter_freed);
            assert(snapshot.queued==snapshot.executed+snapshot.discarded && !snapshot.context_errors);
            assert(ws63_native_hci_rx_all_quiescent()==AUDIO_OK);
            settled();
        }
        puts("Native parameter request queue model only; no interval/HCI completion acceptance");return 0;
    }
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
    if(argc>1 && (!strcmp(argv[1],"probe") || !strcmp(argv[1],"probe-early") || !strcmp(argv[1],"probe-context"))) {
        stats.consumer_tid=7;
        if(!strcmp(argv[1],"probe-context")) {
            assert(ws63_native_hci_fragment_probe(0)==AUDIO_E_CONTEXT);
            assert(!allocated && !probe.attempted);return 0;
        }
        tid=7;assert(ws63_native_hci_fragment_probe(0)==AUDIO_OK);
        assert(probe.retained==1 && fragments[0] && allocated==1 && !freed);
        assert(ws63_native_hci_fragment_probe(0)==AUDIO_E_STATE);
        assert(ws63_native_hci_fragment_probe_report()==AUDIO_E_RESOURCE);
        int early=!strcmp(argv[1],"probe-early");
        if(early)gle_hci_clear_recv_buffer(link_storage[0]);
        assert(__wrap_gle_device_link_remove(link_storage[0])==link_storage[0]);
        assert(ws63_native_hci_fragment_probe_report()==(early?AUDIO_E_RESOURCE:AUDIO_OK));
        assert(probe.payload_free==1 && probe.node_free==1 && allocated==freed);
        assert(probe.during_remove==(early?0u:2u));
        puts("Diagnostic retention/free model only; no RF or PCM acceptance");return 0;
    }
#endif
    if(argc>1) {
        void *p=buffer(0);
        if(!strcmp(argv[1],"irq-producer")) {
            irq=1;__wrap_fsm_event_func_external(hci_fsminst,hci_tl_gle_recv_acb_data_proc,fsm_free,p,1);irq=0;
            assert(!native_posted && !queued && !called && !freed && stats.pending==1);
        } else if(!strcmp(argv[1],"wrong-consumer")) {
            post(0);tid=7;drain(0);assert(called==1);
            __wrap_fsm_event_func_external(hci_fsminst,hci_tl_gle_recv_acb_data_proc,fsm_free,p,1);
            tid=8;one(0);assert(called==1 && freed==1 && stats.pending==1);
        } else if(!strcmp(argv[1],"remove-context") || !strcmp(argv[1],"clear-failed")) {
            stats.consumer_tid=7;tid=7;
            fragments[0]=p;link_storage[0][76]=1;link_storage[0][80]=1;
            if(!strcmp(argv[1],"remove-context"))tid=8;
            else clear_fails=1;
            assert(__wrap_gle_device_link_remove(link_storage[0])==link_storage[0]);
            assert(removes==1 && fragments[0]==p && freed==0 && stats.fragment_faults==1);
            assert(clears==clear_fails);
        } else {
            assert(!strcmp(argv[1],"bad-abi"));
            __wrap_fsm_event_func_external(hci_fsminst,hci_tl_gle_recv_acb_data_proc,fsm_free,p,2);
            assert(!native_posted && !called && !freed && stats.pending==1);
        }
        assert(ws63_native_hci_rx_quiescent(0)==AUDIO_E_CONTEXT);
        assert(context_fault && (stats.context_errors || stats.fragment_faults));
        /* Process-ending simulated power reset, NOT a production cleanup API.
         * Faulted adapter deliberately retains uncertain references. */
        free(p);puts("HCI context/ABI fault retained resources, no false quiescence");return 0;
    }
    /* Synchronous cancellation on producer9 must not claim consumer task9. */
    sync_cancel=1;post(0);sync_cancel=0;assert(!stats.consumer_tid && freed==1);
    assert(ws63_native_hci_rx_all_quiescent()==AUDIO_OK);
    post(0);assert(ws63_native_hci_rx_quiescent(0)==AUDIO_E_BUSY);
    assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_BUSY);
    tid=7;drain(0);assert(called==1 && stats.producer_tid==9 && stats.consumer_tid==7);settled();
    /* Epoch defeats exact pointer reuse, independent handles stay live. */
    post(0);post(1);ws63_native_hci_rx_retire(0);
    post(0); /* old env still visible during destructor: cannot acquire new epoch */
    assert(ws63_native_hci_rx_quiescent(0)==AUDIO_E_BUSY);
    env[0]=NULL;ws63_native_hci_rx_retired(0);env[0]=env_storage;
    drain(0);assert(called==2);settled();
    post(0);drain(0);assert(called==3);settled();
    post(0);env[0]=env_storage+2;drain(0);assert(called==3);env[0]=env_storage;settled();
    post(0);types[0]=3;drain(0);assert(called==3);types[0]=7;settled();
    post(0);post(1);ws63_native_hci_rx_retire_all();post(1);
    env[0]=NULL;env[1]=NULL;ws63_native_hci_rx_retired_all();
    env[0]=env_storage;env[1]=env_storage+1;
    drain(0);assert(called==3);settled();
    post(0);drain(1);assert(called==3);settled();
    /* Nested enqueue cannot reuse the currently executing owner slot. */
    nested=1;post(0);drain(0);assert(called==5);settled();
    /* Original consumer owns retained fragment; adapter must not double free. */
    retain_fragment=1;post(0);drain(0);retain_fragment=0;
    assert(retained && stats.pending==0 && allocated==freed+1);
    fragments[0]=retained;retained=NULL;
    link_storage[0][76]=1;link_storage[0][80]=1;
    fragments[1]=buffer(1);link_storage[1][76]=2;link_storage[1][80]=2;
    assert(__wrap_gle_device_link_remove(link_storage[0])==link_storage[0]);
    assert(!fragments[0] && fragments[1] && clears==1 && removes==1);
    assert(__wrap_gle_device_link_remove(link_storage[0])==link_storage[0]);
    assert(clears==1 && removes==2); /* no second free for an empty list */
    assert(__wrap_gle_device_link_remove(link_storage[1])==link_storage[1]);
    assert(stats.fragment_links==2 && stats.fragment_cleared==2 && !stats.fragment_faults);
    assert(stats.remove_tid==7 && removes==3 && clears==2);settled();
    for(unsigned i=0;i<SLOTS+1;++i)post(0);
    assert(stats.rejected==1 && queued==SLOTS);drain(0);settled();
    unsigned prior=called;
    env[0]=NULL;post(0);env[0]=env_storage;drain(0);assert(called==prior);settled();
    uint8_t *p=buffer(0);p[2]=7;
    __wrap_fsm_event_func_external(hci_fsminst,hci_tl_gle_recv_acb_data_proc,fsm_free,p,1);
    drain(0);assert(called==prior);settled();
    post(0);hci_fsminst=(void *)(uintptr_t)0x2000;drain(0);assert(called==prior);settled();
    /* Other FSM traffic uses exactly the original callback/argument/flag. */
    p=buffer(0);__wrap_fsm_event_func_external(hci_fsminst,fsm_free,fsm_free,p,3);
    assert(queued==1 && events[0].argument==p && events[0].run==fsm_free && events[0].flag==3);
    drain(0);settled();
    assert(ws63_native_hci_rx_all_quiescent()==AUDIO_OK);
    irq=1;assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_CONTEXT);irq=0;
    tid=8;assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_CONTEXT);tid=7;
    closing[15]=1;assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_BUSY);closing[15]=0;
    g_max_nb_active_link=HANDLES+1;assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_RESOURCE);g_max_nb_active_link=16;
    epochs[0]=UINT32_MAX-1;post(0);ws63_native_hci_rx_retire(0);drain(0);post(0);drain(0);
    assert(called==prior && ws63_native_hci_rx_quiescent(0)==AUDIO_E_RESOURCE);
    assert(ws63_native_hci_rx_quiescent(1)==AUDIO_OK);settled();
    assert(ws63_native_hci_rx_all_quiescent()==AUDIO_E_RESOURCE);
    puts("HCI queued ownership/epoch models passed; no RF/recovery claim");return 0;
}
