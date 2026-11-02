/* Real node fence, modeled native queues/frees. No Controller or RF evidence. */
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include "../platform/ws63_native_hci_owner.c"
static unsigned locked,irq,allocated,freed,sends,synchronous,nested,omit_callback;
static long tid=15;
audio_result ws63_native_hci_timer_quiescent(void) { return AUDIO_OK; }
static struct { void *node;unsigned listed; } nodes[32];
unsigned osal_irq_lock(void) { return locked++; }
void osal_irq_restore(unsigned k) { assert(locked==k+1);locked=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
static void busy(void)
{
    audio_result r=ws63_native_hci_owner_quiescent();
    assert(r==AUDIO_E_BUSY || r==AUDIO_E_RESOURCE || r==AUDIO_E_CONTEXT);
}
static unsigned index_of(void *p)
{
    for(unsigned i=0;i<32;++i)if(nodes[i].node==p)return i;
    assert(0);return 0;
}
void *gle_hci_get_command_list_head(void)
{
    void *head=NULL;
    for(unsigned i=32;i>0;--i)if(nodes[i-1].listed) {
        void *p=nodes[i-1].node;memcpy((uint8_t *)p-8,&head,sizeof(head));head=p;
    }
    return head;
}
void *gle_hci_get_pend_command(void) { return NULL; }
static void *make(uint32_t opcode)
{
    uint8_t *base=calloc(1,48);assert(base);uint8_t *p=base+8;memcpy(p+4,&opcode,4);++allocated;return p;
}
void native_gle_hci_command_send(void *p)
{
    assert(!locked);++sends;
    if(!p)return;
    unsigned i=0;while(i<32 && nodes[i].node)++i;assert(i<32);
    nodes[i].node=p;nodes[i].listed=0;
    if(synchronous) {
        nodes[i].listed=1;gle_hci_command_remove(p,NULL,0,258);
        busy(); /* producer has not yet returned, even though node is freed */
    }
}
static void complete_and_free(unsigned i)
{
    void *p=nodes[i].node;command_ticket *ticket=find(p);uint32_t old_serial=ticket?ticket->serial:0;nodes[i].listed=0;
    if(!omit_callback)ws63_native_hci_owner_completion(p);
    if(find(p))busy(); /* registered callback is BEFORE payload/node free */
    if(nested) { nested=0;gle_hci_command_clear();busy(); }
    free((uint8_t *)p-8);nodes[i].node=NULL;++freed;
    if(old_serial)assert(!ws63_native_hci_owner_timer_current(p,old_serial,0x1807));
    if(stats.pending)busy(); /* native routine still returning */
}
void native_gle_hci_command_remove(void *p,void *response,uint32_t length,uint32_t reason)
{
    assert(!locked && !response && length==0 && reason==258);
    unsigned i=index_of(p);assert(nodes[i].listed);complete_and_free(i);
}
void native_gle_hci_command_clear(void)
{
    assert(!locked);
    for(unsigned i=0;i<32;++i)if(nodes[i].node && nodes[i].listed)complete_and_free(i);
}
static void *send(uint32_t op)
{ void *p=make(op);gle_hci_command_send(p);return p; }
static void list(void *p) { nodes[index_of(p)].listed=1; }
static void remove_node(void *p) { list(p);gle_hci_command_remove(p,NULL,0,258); }
int main(int argc,char **argv)
{
    if(argc>1) {
        if(!strcmp(argv[1],"full")) {
            for(unsigned i=0;i<COMMAND_SLOTS+1;++i)list(send(0xff9807));
            assert(stats.pending==COMMAND_SLOTS && stats.faults==1);
            gle_hci_command_clear();assert(!stats.pending && allocated==freed);
            assert(ws63_native_hci_owner_quiescent()==AUDIO_E_RESOURCE);
        } else if(!strcmp(argv[1],"missing")) {
            list(send(0x1808));omit_callback=1;gle_hci_command_clear();
            assert(allocated==freed && stats.pending==1 && !stats.retired);
            assert(ws63_native_hci_owner_quiescent()==AUDIO_E_BUSY);
        } else if(!strcmp(argv[1],"context")) {
            void *p=send(0xff9807);tid=9;remove_node(p);tid=15;
            assert(allocated==freed && stats.pending==1 && stats.faults);
            assert(ws63_native_hci_owner_quiescent()==AUDIO_E_RESOURCE);
        } else if(!strcmp(argv[1],"identity")) {
            void *a=send(0xff9807),*b=send(0xff9807),*identity=(void *)1;uint32_t serial=9;
            list(a);list(b);((uint8_t *)a)[8]=((uint8_t *)b)[8]=7;
            ((uint8_t *)a)[9]=((uint8_t *)b)[9]=0x18;
            assert(ws63_native_hci_owner_timer_claim(0x1807,&identity,&serial)==AUDIO_E_BUSY);
            assert(identity==(void *)1 && serial==9);
            ((uint8_t *)a)[28]=1;
            assert(ws63_native_hci_owner_timer_claim(0x1807,&identity,&serial)==AUDIO_OK && identity==b);
            remove_node(a);remove_node(b);assert(allocated==freed);
        } else {
            assert(!strcmp(argv[1],"irq"));irq=1;void *p=make(0xff9807);
            gle_hci_command_send(p);assert(!sends && !freed && stats.faults);
            irq=0;assert(ws63_native_hci_owner_quiescent()==AUDIO_E_RESOURCE);
            free((uint8_t *)p-8); /* simulated power reset, not a production cleanup */
        }
        puts("HCI command fault model retains failure, not false retirement");return 0;
    }
    assert(ws63_native_hci_owner_quiescent()==AUDIO_OK);
    void *p=send(0xff9807);busy();
    void *identity=NULL;uint32_t serial=0;
    assert(ws63_native_hci_owner_timer_claim(0x1807,&identity,&serial)==AUDIO_E_STATE);
    list(p);((uint8_t *)p)[8]=7;((uint8_t *)p)[9]=0x18;
    assert(ws63_native_hci_owner_timer_claim(0x1807,&identity,&serial)==AUDIO_OK && identity==p && serial);
    assert(ws63_native_hci_owner_timer_current(p,serial,0x1807));
    assert(!ws63_native_hci_owner_timer_current(p,serial+1,0x1807));
    nodes[index_of(p)].listed=0;
    assert(!ws63_native_hci_owner_timer_current(p,serial,0x1807));
    gle_hci_command_clear(); /* not yet in native command list */
    assert(stats.pending==1 && !stats.retired && !freed);
    remove_node(p);assert(stats.retired==1 && stats.removed==1 && !stats.pending);
    assert(ws63_native_hci_owner_quiescent()==AUDIO_OK);
    synchronous=1;for(unsigned i=0;i<1000;++i)(void)send(i&1u?0xff9807:0x409);
    synchronous=0;assert(stats.retired==1001 && !stats.pending && allocated==freed);
    void *queued=send(0xff9807);list(send(0x1808));list(send(0x409));
    gle_hci_command_clear();assert(stats.pending==1 && stats.cleared==2);
    remove_node(queued);assert(!stats.pending);
    list(send(0xff9807));list(send(0x1808));nested=1;
    gle_hci_command_clear();assert(!stats.pending && !clear_level && stats.cleared==4);
    /* Other native commands continue unchanged and do not consume metadata. */
    unsigned submitted=stats.submitted;p=send(0x1234);remove_node(p);
    assert(stats.submitted==submitted && allocated==freed && !stats.faults);
    ws63_native_hci_owner_stats s;ws63_native_hci_owner_get_stats(&s);
    assert(s.submitted==s.retired && s.retired==s.removed+s.cleared && s.owner_tid==15);
    assert(ws63_native_hci_owner_quiescent()==AUDIO_OK);
    tid=9;assert(ws63_native_hci_owner_quiescent()==AUDIO_E_CONTEXT);tid=15;
    puts("HCI node lifetime model passed; deferred timers/Controller procedures not modeled");return 0;
}
