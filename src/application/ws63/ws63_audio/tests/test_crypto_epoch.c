/* Actual admission/tombstone C, model native parent and quiescence gates. */
#include "ws63_native_crypto_epoch.h"
#include <assert.h>
#include <string.h>
static unsigned locks,irq;
static long tid=15;
static int alive=1;
static audio_result ram,aes,queue,worker,messages,heap,ecc,host_mp;
void lm_gle_acb_retrieve_sk(const void *p,uint32_t n,uint32_t tag)
{(void)p;(void)n;(void)tag;assert(0);}
unsigned osal_irq_lock(void) {return locks++;}
void osal_irq_restore(unsigned k) {assert(locks==k+1);locks=k;}
int osal_in_interrupt(void) {return (int)irq;}
long osal_get_current_tid(void) {return tid;}
int ws63_native_llcp_parent_alive(uint16_t h,uint32_t gen) {assert(h==3 && gen==9);return alive;}
audio_result ws63_native_crypto_tasks_quiescent(void) {return ram;}
audio_result ws63_native_aes_tasks_quiescent(void) {return aes;}
audio_result ws63_native_aes_quiescent(void) {return queue;}
audio_result ws63_native_crypto_worker_quiescent(void) {return worker;}
audio_result ws63_native_crypto_messages_quiescent(void) {return messages;}
audio_result ws63_native_task_heap_quiescent(void) {return heap;}
audio_result ws63_native_ecc_quiescent(void) {return ecc;}
audio_result ws63_native_host_mp_quiescent(void) {return host_mp;}
static ws63_native_crypto_epoch_stats snapshot(void)
{ws63_native_crypto_epoch_stats s;ws63_native_crypto_epoch_get_stats(&s);return s;}
static audio_result admit(uint32_t tag,uint32_t *gen)
{return ws63_crypto_epoch_admit(tag,(uintptr_t)lm_gle_acb_retrieve_sk,gen);}
int main(int argc,char **argv)
{
    assert(argc==2);const char *name=argv[1];uint32_t gen=77;
    if(!strcmp(name,"prearm-unscoped-not-rebound")) {
        assert(admit(0x500003,&gen)==AUDIO_OK && !gen && snapshot().unscoped==1);
        assert(ws63_crypto_epoch_bind(3,9)==AUDIO_E_RESOURCE && !snapshot().phase);return 0;
    }
    if(!strcmp(name,"bad-tag")) {
        assert(admit(0x5000003,&gen)==AUDIO_E_DATA && !gen && snapshot().faults);
        assert(ws63_crypto_epoch_bind(3,9)==AUDIO_E_RESOURCE);return 0;
    }
    if(!strcmp(name,"invalid-bind")) {
        assert(ws63_crypto_epoch_bind(3,0)==AUDIO_E_ARGUMENT);
        assert(ws63_crypto_epoch_bind(UINT16_MAX,9)==AUDIO_E_ARGUMENT);
        irq=1;assert(ws63_crypto_epoch_bind(3,9)==AUDIO_E_CONTEXT);irq=0;
        alive=0;assert(ws63_crypto_epoch_bind(3,9)==AUDIO_E_STALE);alive=1;
    }
    assert(ws63_crypto_epoch_bind(3,9)==AUDIO_OK);
    assert(snapshot().phase==1 && snapshot().binds==1 && snapshot().owner_tid==15);
    if(!strcmp(name,"normal") || !strcmp(name,"invalid-bind")) {
        tid=6;assert(admit(0x500003,&gen)==AUDIO_OK && gen==9);
        assert(ws63_crypto_epoch_current(0x500003,gen));irq=1;
        assert(ws63_crypto_epoch_callback(0x500003,gen));irq=0;tid=15;
        assert(snapshot().admitted==1 && snapshot().callbacks==1);
    } else if(!strcmp(name,"foreign-and-other-callback")) {
        assert(admit(0x500004,&gen)==AUDIO_OK && !gen && snapshot().foreign==1);
        assert(ws63_crypto_epoch_admit(0x500003,0,&gen)==AUDIO_OK && !gen);
        assert(ws63_crypto_epoch_current(0x500003,0)); /* explicitly NOT parent proof */
    } else if(!strcmp(name,"stale-callback")) {
        assert(!ws63_crypto_epoch_callback(0x500003,8));
        assert(!ws63_crypto_epoch_callback(0x500004,9));assert(snapshot().callback_blocked==2);
    } else if(!strcmp(name,"wrong-owner")) {
        tid=6;assert(ws63_crypto_epoch_close(3,9)==AUDIO_E_CONTEXT);
        assert(ws63_crypto_epoch_retire(3,9)==AUDIO_E_CONTEXT);tid=15;
    } else if(strcmp(name,"retire-debts") && strcmp(name,"closed-admission") && strcmp(name,"no-reopen"))assert(0);
    assert(ws63_crypto_epoch_close(3,8)==AUDIO_E_STALE);
    assert(ws63_crypto_epoch_close(3,9)==AUDIO_E_BUSY && snapshot().phase==1);
    alive=0;assert(ws63_crypto_epoch_close(3,9)==AUDIO_OK && snapshot().phase==2);
    assert(ws63_crypto_epoch_close(3,9)==AUDIO_OK && snapshot().closed==1);
    assert(!ws63_crypto_epoch_current(0x500003,9));
    assert(!ws63_crypto_epoch_callback(0x500003,9));
    assert(admit(0x500003,&gen)==AUDIO_E_CANCELLED && !gen && snapshot().denied==1);
    if(!strcmp(name,"retire-debts")) {
        audio_result *gates[]={&ram,&aes,&queue,&worker,&messages,&heap,&ecc,&host_mp};
        for(unsigned n=0;n<8;n++) {
            *gates[n]=AUDIO_E_BUSY;assert(ws63_crypto_epoch_retire(3,9)==AUDIO_E_BUSY && snapshot().phase==2);
            *gates[n]=AUDIO_E_RESOURCE;assert(ws63_crypto_epoch_retire(3,9)==AUDIO_E_RESOURCE && snapshot().phase==2);
            *gates[n]=AUDIO_OK;
        }
    }
    assert(ws63_crypto_epoch_retire(3,9)==AUDIO_OK && snapshot().phase==3 && snapshot().retired==1);
    assert(ws63_crypto_epoch_retire(3,9)==AUDIO_OK && snapshot().retired==1);
    /* Persistent closed owner: no old/new generation reuse proof is invented. */
    assert(ws63_crypto_epoch_bind(3,10)==AUDIO_E_STATE);
    assert(ws63_crypto_epoch_bind(3,9)==AUDIO_E_STATE);
    assert(admit(0x500003,&gen)==AUDIO_E_CANCELLED && !gen);
    assert(!locks && !snapshot().faults);return 0;
}
