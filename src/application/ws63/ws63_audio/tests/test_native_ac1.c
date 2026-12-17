/* Real command fence, modeled query and synchronous SDK policy setter. */
#include <assert.h>
#include "../platform/ws63_native_hci_owner.c"
#ifdef WS63_AUDIO_VENDOR_AC2
#define cold_check ws63_native_hci_observe_ac2
#define policy_current ws63_native_hci_ac2_current
#else
#define cold_check ws63_native_hci_select_ac1
#define policy_current ws63_native_hci_ac1_current
#endif
static unsigned irq,locked,calls,mode;
static long tid=15;
static uint8_t space[80],*manager=space;
void *g_gle_fsminst=&manager;
void *gle_hci_get_command_list_head(void) { return NULL; }
void *gle_hci_get_pend_command(void) { return NULL; }
void native_gle_hci_command_send(void *node) { assert(!locked && node); }
void native_gle_hci_command_clear(void) { assert(0); }
void native_gle_hci_command_remove(void *node,void *p,uint32_t len,uint32_t reason)
{
    (void)reason;
    assert(!locked && node);
    ws63_native_hci_owner_completion(node);
    assert(cold_check(1)==AUDIO_E_BUSY);
    memset(node,0,40);
    if(p)memset(p,0,len);
}
unsigned osal_irq_lock(void) { return locked++; }
void osal_irq_restore(unsigned k) { assert(locked==k+1);locked=k; }
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
audio_result ws63_native_hci_timer_quiescent(void) { return AUDIO_OK; }
#ifndef WS63_AUDIO_VENDOR_AC2
uint32_t uapi_gle_set_secu_params(const uint8_t *p)
{
    const uint8_t expected[]={3,2,0,16,0,0,1,1,3,2,0,0xd5};
    assert(!locked && !irq && tid==15 && !calls && !memcmp(expected,p,12));
    ++calls;
    assert(cold_check(1)==AUDIO_E_STATE);
    if(mode==10)return 22;
    memcpy(manager+60,p,12);
    if(mode==11)manager[71]^=1;
    return 0;
}
#endif
static void query(unsigned n)
{
    uint8_t node[40]={[4]=7,[5]=0x1c,[36]=40};
    uint8_t reply[]={7,0x1c,4,0,3,3,3,0};
    gle_hci_command_send(node);
    if(n==1)reply[3]=1;
    if(n==2)reply[4]=2;
    if(n==3)node[36]=41;
    if(n==4)reply[0]=3;
    gle_hci_command_remove(node,n==5?NULL:reply,n==6?7u:8u,n==7?1u:0u);
}
int main(void)
{
    const uint8_t original[]={3,2,0,16,0,0,3,3,3,2,0,0xd5};
    for(mode=0;mode<15;++mode) {
        /* Separate cold boots. No reset/retry interface in the real owner. */
        memset(&suite,0,sizeof(suite));memset(&stats,0,sizeof(stats));calls=0;
        memset(space,0xab,sizeof(space));memcpy(manager+60,original,12);
        assert(cold_check(1)==AUDIO_E_BUSY);
        query(mode);
        assert(stats.pending==0 && stats.retired==1 && stats.removed==1);
        if(mode==8)query(0);
        if(mode==9)manager[60]^=1;
#ifdef WS63_AUDIO_VENDOR_AC2
        if(mode==10)manager[70]=1;
        if(mode==11)manager[71]^=1;
#endif
        if(mode==12)manager[67]=0;
        if(mode==13)tid=16;
        if(mode==14)irq=1;
        assert(cold_check(2)==AUDIO_E_STATE);
        audio_result r=cold_check(1);
        irq=0;tid=15;
        if(!mode) {
#ifdef WS63_AUDIO_VENDOR_AC2
            assert(r==AUDIO_OK && !calls && policy_current(1) && !memcmp(manager+60,original,12));
#else
            assert(r==AUDIO_OK && calls==1 && policy_current(1));
#endif
            assert(cold_check(1)==AUDIO_E_STATE && !policy_current(2));
            manager[66]^=2;
            assert(!policy_current(1));
        } else {
            assert(r==(mode==12?AUDIO_E_BUSY:mode>=13?AUDIO_E_CONTEXT:AUDIO_E_SECURITY));
#ifdef WS63_AUDIO_VENDOR_AC2
            assert(!calls && !policy_current(1));
#else
            assert(calls==(mode==10 || mode==11) && !policy_current(1));
#endif
            if(calls)assert(cold_check(1)==AUDIO_E_STATE);
        }
        assert(space[59]==0xab && space[72]==0xab && !locked);
    }
    return 0;
}
