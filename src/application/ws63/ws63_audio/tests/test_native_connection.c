/* Real adapter with modeled queue scheduling/native ownership, not RF proof. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "../platform/ws63_native_connection.c"
static unsigned locked,irq,synchronous,fail_send,freed,called,other,auth_failures;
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
    if(m->group!=12 || (m->id>4 && m->id!=11)) { ++other;return; }
    if(m->id==3 && ((const unsigned char *)m->argument)[9]==8)++auth_failures;
    /* Simulate Host preemption DURING application callback: seeing down must
     * not permit rearm before native node removal/message free finishes. */
    tid=15;assert(ws63_native_connection_quiescent()==((stats.faults || security_stats.faults || parameter_stats.faults)?AUDIO_E_STATE:AUDIO_E_BUSY));tid=9;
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
        if(group==12 && (id<=4 || id==11)) {
            long saved=tid;tid=15;
            assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);tid=saved;
        }
    }
    return 0;
}
static int32_t post_id(uint32_t id)
{
    size_t bytes=id==1?10u:id==2?19u:id==3?52u:(id==4 || id==11)?10u:18u;
    void *p=malloc(bytes);assert(p);memset(p,0,bytes);
    if(id==3 && tid==6)((unsigned char *)p)[9]=8; /* native caller-side allocation failure */
    int32_t result=__wrap_btsrv_send_simple_msg(12,id,(uintptr_t)p,0,0);
    if(result) { free(p);++freed; } /* native producer retains on failure */
    return result;
}
static int32_t post(void) { return post_id(0); }
int main(int argc,char **argv)
{
    assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    __wrap_btsrv_register_msg_handle_func(12,btsrv_handle_sle_connection_msg);
    __wrap_btsrv_register_msg_handle_func(13,btsrv_handle_ssaps_msg);
    __wrap_btsrv_register_msg_handle_func(14,btsrv_handle_sle_ssap_client_msg);
    assert(handler==connection_dispatch && ws63_native_connection_quiescent()==AUDIO_OK);
    if(argc>1 && !strcmp(argv[1],"unpair")) {
        assert(post_id(11)==0 && security_stats.pending==1);consume();
        assert(freed==1 && security_stats.completed==1);
        synchronous=1;
        for(unsigned i=0;i<1000;i++)assert(post_id(11)==0);
        assert(freed==1001 && !security_stats.pending && !security_stats.faults);
        fail_send=1;assert(post_id(11)==-3);
        assert(freed==1002 && !security_stats.pending && security_stats.faults==1);
        assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"parameters")) {
        assert(post()==0);consume();
        assert(post_id(1)==0 && post_id(2)==0 && parameter_stats.pending==2);
        assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);
        consume();assert(parameter_stats.pending==1 && ws63_native_connection_quiescent()==AUDIO_E_BUSY);
        consume();assert(ws63_native_connection_quiescent()==AUDIO_OK);
        synchronous=1;
        for(unsigned i=0;i<1000;++i)assert(post_id(i&1u?1u:2u)==0);
        ws63_native_connection_stats snapshot;ws63_native_parameter_notifications_get_stats(&snapshot);
        assert(snapshot.submitted==1002 && snapshot.completed==1002 && !snapshot.pending && !snapshot.faults);
        assert(snapshot.producer_tid==15 && snapshot.consumer_tid==9 && snapshot.high==2);
        /* Task-side producers may differ; the consumer is still fixed. This
         * is adapter reentrancy coverage, not a claim about native scheduling. */
        tid=6;assert(post_id(1)==0);tid=15;assert(post_id(2)==0);
        assert(parameter_stats.producer_tid==-1 && parameter_stats.completed==1004 && !parameter_stats.pending);
        assert(freed==1005 && stats.completed==1 && !security_stats.submitted && !service_stats.submitted);
        assert(ws63_native_connection_quiescent()==AUDIO_OK);
    } else if(argc>1 && !strcmp(argv[1],"parameters-failure")) {
        fail_send=1;assert(post_id(1)==-3 && post_id(2)==-3);
        assert(freed==2 && !called && !count && !parameter_stats.pending);
        assert(parameter_stats.submitted==2 && parameter_stats.rejected==2 && parameter_stats.faults==2);
        assert(!stats.submitted && ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"parameters-full")) {
        for(unsigned i=0;i<CONNECTION_SLOTS;++i)assert(post_id(i%5u)==0);
        assert(post_id(2)==-3 && parameter_stats.rejected==1);
        assert(stats.pending+security_stats.pending+parameter_stats.pending==CONNECTION_SLOTS);
        while(count)consume();
        assert(freed==CONNECTION_SLOTS+1 && !stats.pending && !security_stats.pending && !parameter_stats.pending);
        assert(stats.completed+security_stats.completed+parameter_stats.completed==CONNECTION_SLOTS);
        assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"parameters-context")) {
        assert(post_id(1)==0);consume();irq=1;
        assert(post_id(2)==-3 && !parameter_stats.pending && parameter_stats.faults==1);
        irq=0;assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
        assert(__wrap_btsrv_send_simple_msg(12,1,0,0,0)==-3);
        assert(__wrap_btsrv_send_simple_msg(12,2,1,1,0)==-3);
        assert(!count && parameter_stats.rejected==3 && parameter_stats.completed==1);
    } else if(argc>1 && !strcmp(argv[1],"security")) {
        assert(post()==0);consume();
        assert(post_id(3)==0 && post_id(4)==0 && security_stats.pending==2);
        assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);
        consume();assert(security_stats.pending==1 && ws63_native_connection_quiescent()==AUDIO_E_BUSY);
        consume();assert(security_stats.pending==0 && ws63_native_connection_quiescent()==AUDIO_OK);
        /* Consumer may run and free its native payload before sender returns.
         * The sender-side pending ticket must still prevent generation reuse. */
        synchronous=1;
        for(unsigned i=0;i<1000;++i)assert(post_id(i&1u?3u:4u)==0);
        ws63_native_connection_stats snapshot;ws63_native_security_notifications_get_stats(&snapshot);
        assert(snapshot.submitted==1002 && snapshot.completed==1002 && !snapshot.pending && !snapshot.faults);
        assert(snapshot.producer_tid==15 && snapshot.consumer_tid==9 && snapshot.high==2);
        assert(stats.submitted==1 && stats.completed==1 && !service_stats.submitted);
        assert(freed==1003 && ws63_native_connection_quiescent()==AUDIO_OK);
    } else if(argc>1 && !strcmp(argv[1],"security-failure")) {
        fail_send=1;assert(post_id(3)==-3 && post_id(4)==-3);
        assert(freed==2 && !called && !count && !security_stats.pending);
        assert(security_stats.submitted==2 && security_stats.rejected==2 && security_stats.faults==2);
        assert(!stats.submitted && ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"security-full")) {
        for(unsigned i=0;i<CONNECTION_SLOTS;++i)assert(post_id(i%3u==0?0u:i%3u==1?3u:4u)==0);
        assert(post_id(3)==-3 && security_stats.rejected==1);
        assert(stats.pending+security_stats.pending==CONNECTION_SLOTS);
        while(count)consume();
        assert(freed==CONNECTION_SLOTS+1 && !stats.pending && !security_stats.pending);
        assert(stats.completed+security_stats.completed==CONNECTION_SLOTS);
        assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"security-context")) {
        assert(post_id(3)==0);consume();irq=1;
        assert(post_id(4)==-3 && security_stats.pending==0 && security_stats.faults==1);
        irq=0;assert(ws63_native_connection_quiescent()==AUDIO_E_STATE);
    } else if(argc>1 && !strcmp(argv[1],"security-cross-context")) {
        assert(post()==0);consume();tid=6;
        /* Pair API's OOM path emits an auth-failure notification directly on
         * its caller, before a Host FSM event exists. Do not drop that event. */
        assert(post_id(3)==0 && security_stats.producer_tid==6);
        tid=15;assert(post_id(4)==0 && security_stats.producer_tid==-1);
        assert(ws63_native_connection_quiescent()==AUDIO_E_BUSY);
        consume();assert(auth_failures==1 && security_stats.pending==1);
        consume();assert(ws63_native_connection_quiescent()==AUDIO_OK);
        synchronous=1;tid=6;assert(post_id(3)==0);tid=15;
        assert(auth_failures==2 && security_stats.producer_tid==-1 && security_stats.consumer_tid==9);
        assert(freed==4 && called==4 && security_stats.completed==3 && !security_stats.pending && !security_stats.faults);
        assert(ws63_native_connection_quiescent()==AUDIO_OK);
    } else if(argc>1 && !strcmp(argv[1],"full")) {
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
