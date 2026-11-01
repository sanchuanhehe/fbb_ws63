/* Real adapter with modeled queue scheduling/native ownership, not RF proof. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "../platform/ws63_native_connection.c"
static unsigned locked,irq,synchronous,fail_send,freed,called,other;
static long tid=15;
static connection_handler handler;
static connection_message queue[CONNECTION_SLOTS+1];
static unsigned count;
unsigned osal_irq_lock(void) { return locked++; }
void osal_irq_restore(unsigned k) { assert(locked==k+1);locked=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
void __real_btsrv_register_msg_handle_func(uint32_t group,connection_handler fn)
{ assert(!locked);if(group>=12 && group<=14)handler=fn;else ++other; }
void btsrv_handle_sle_connection_msg(connection_message *m)
{
    assert(!locked && !irq && tid==9);++called;
    if(m->group!=12 || m->id!=0) { ++other;return; }
    /* Simulate Host preemption DURING application callback: seeing down must
     * not permit rearm before native node removal/message free finishes. */
    tid=15;assert(ws63_native_connection_quiescent()==(stats.faults?AUDIO_E_STATE:AUDIO_E_BUSY));tid=9;
    free((void *)m->argument);++freed;
}
void btsrv_handle_ssaps_msg(connection_message *m)
{
    assert(!locked && !irq && tid==9);
    tid=15;assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);tid=9;
    free((void *)m->extra1);++freed;
}
void btsrv_handle_sle_ssap_client_msg(connection_message *m) { btsrv_handle_ssaps_msg(m); }
static void consume(void)
{
    assert(count);connection_message m=queue[0];
    memmove(queue,queue+1,(--count)*sizeof(*queue));
    long saved=tid;tid=9;handler(&m);tid=saved;
}
int32_t __real_btsrv_send_simple_msg(uint32_t group,uint32_t id,uintptr_t arg,uintptr_t a,uintptr_t b)
{
    assert(!locked && !irq);
    if(fail_send)return -3;
    assert(count<CONNECTION_SLOTS+1);queue[count++]=(connection_message){group,id,arg,a,b};
    if(synchronous) {
        consume();
        if(group==12 && id==0)assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);
    }
    return 0;
}
static int32_t post(void)
{
    void *p=malloc(18);assert(p);memset(p,0,18);
    int32_t result=__wrap_btsrv_send_simple_msg(12,0,(uintptr_t)p,0,0);
    if(result) { free(p);++freed; } /* native producer retains on failure */
    return result;
}
int main(int argc,char **argv)
{
    assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    __wrap_btsrv_register_msg_handle_func(12,btsrv_handle_sle_connection_msg);
    __wrap_btsrv_register_msg_handle_func(13,btsrv_handle_ssaps_msg);
    __wrap_btsrv_register_msg_handle_func(14,btsrv_handle_sle_ssap_client_msg);
    assert(handler==connection_dispatch && ws63_native_connection_quiescent()==AUDIO_OK);
    if(argc>1 && !strcmp(argv[1],"full")) {
        for(unsigned i=0;i<CONNECTION_SLOTS;++i)assert(post()==0);
        assert(post()!=0 && stats.pending==CONNECTION_SLOTS && stats.rejected==1);
        while(count)consume();
        assert(freed==CONNECTION_SLOTS+1 && stats.completed==CONNECTION_SLOTS);
        assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"queue-failure")) {
        fail_send=1;assert(post()==-3);
        assert(freed==1 && !count && !stats.pending && stats.rejected==1);
        assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"service-failure")) {
        void *p=malloc(8);assert(p);fail_send=1;
        assert(__wrap_btsrv_send_simple_msg(14,7,0,(uintptr_t)p,0)==-3);
        assert(!called && !freed && service_stats.pending==1 && service_stats.faults==1);
        assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
        free(p); /* test teardown only; runtime retains failed-send evidence */
    } else if(argc>1 && !strcmp(argv[1],"producer-context")) {
        assert(post()==0);consume();tid=6;
        assert(post()==-3 && stats.pending==0 && stats.faults==1);
        tid=15;assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else {
        assert(post()==0 && stats.pending==1);
        assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);consume();
        assert(ws63_native_connection_quiescent()==AUDIO_OK && freed==1);
        synchronous=1;assert(post()==0);
        assert(ws63_native_connection_quiescent()==AUDIO_OK && freed==2);
        for(unsigned i=0;i<1000;++i)assert(post()==0);
        assert(stats.pending==0 && stats.submitted==1002 && stats.completed==1002 && !stats.faults);
        __wrap_btsrv_register_msg_handle_func(7,btsrv_handle_sle_connection_msg);
        assert(other==1);
        assert(__wrap_btsrv_send_simple_msg(12,5,0,0,0)==0 && other==2);
        assert(stats.submitted==1002 && !stats.pending);
        for(unsigned group=13;group<=14;++group) {
            void *p=malloc(8);assert(p);
            assert(__wrap_btsrv_send_simple_msg(group,group==13?5u:7u,0,(uintptr_t)p,0)==0);
        }
        assert(service_stats.submitted==2 && service_stats.completed==2 && !service_stats.pending);
        assert(freed==1004 && ws63_native_connection_quiescent()==AUDIO_OK);

    }
    assert(!locked && !count);puts("native connection notification lifetime model PASS");return 0;
}
