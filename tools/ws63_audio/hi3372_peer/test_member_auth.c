/* Synthetic G CM-only callbacks. No hardware, SED, media or authentication operation. */
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <sanitizer/asan_interface.h>
#include "peer_services.c"

static unsigned irq_depth;
unsigned int osal_irq_lock(void) { assert(!irq_depth);return ++irq_depth; }
void osal_irq_restore(unsigned int key) { assert(key==1 && irq_depth==1);--irq_depth; }
errcode_t sle_set_pair_request_result(uint16_t conn,uint8_t result)
{ (void)conn;(void)result;abort(); }

enum { BOTH=3 };
static struct { unsigned member,streaming,accepted; } stats;
static struct { unsigned set,slot,member; } proof;
static bool current(uint32_t gen,uint16_t conn) { (void)gen;(void)conn;abort(); }
static uint64_t hi3372_media_now_us(void) { abort(); }
static uint32_t no_access(uint32_t addr) { (void)addr;abort(); }
static const uint16_t *no_sed(void) { abort(); }
#define HI3372_NATIVE_MEDIA 1
#define HI3372_RX_LEAD 1
#define HI3372_INSTALL_FIXTURE 1
#define BMIC_U8(a) no_access(a)
#define BMIC_U16(a) no_access(a)
#define BMIC_U32(a) no_access(a)
#define CHILD_SED no_sed()
#define PARENT_SED no_sed()
#include "peer_install_check.h"

static sle_connection_callbacks_t cb;
static const sle_addr_t own={.type=0,.addr={2,4,6,8,10,12}},other={.type=0,.addr={2,4,6,8,10,14}};
static sle_auth_info_evt_t public_event, inaccessible_event;
static unsigned char legacy[7792];
static void prepare(uint32_t generation,uint16_t conn,unsigned phase)
{
    memset(&data,0,sizeof(data));
    memset(&cb,0,sizeof(cb));
    memset(&history,0,sizeof(history));
    memset(legacy,0xa5,sizeof(legacy));
    memcpy(&history,legacy,sizeof(legacy));
    first_queue_record(9,10); /* A late CM indication must leave the AS sample untouched. */
    hi3372_services_init(&cb);
    assert(cb.auth_complete_cb == authenticated);
    hi3372_services_up(generation,conn,&own,SLE_PAIR_NONE);
    data.phase=phase;
    assert(sizeof(data)==144 && data.size==144 && data.version==1);
}
static void expect(unsigned state,uint32_t gen,uint8_t algo,uint8_t mode)
{
    assert(!irq_depth);
    assert(memcmp(&history,legacy,sizeof(legacy))==0);
    assert(history.auth.generation==gen && history.auth.first_queue==0xa9 && history.auth.crypto_algo==algo &&
           history.auth.integr_chk_ind==mode && history.auth.state==state);
}
static void unknown(void) { expect(0x12,0,0,0); }
static void good(void) { cb.auth_complete_cb(1,&own,0,&public_event); }

int main(void)
{
    (void)sample_install;(void)history_poll;
    _Static_assert(sizeof(history)==7800 && offsetof(__typeof__(history),auth)==7792,"MQ01 + CM tail");
    /* Deliberately inaccessible dummy objects. The test sets only the two public bytes. */
    __asan_poison_memory_region(&inaccessible_event,sizeof(inaccessible_event));
    __asan_poison_memory_region(&public_event,16);
    __asan_poison_memory_region((const unsigned char *)&public_event+19,sizeof(public_event)-19);
    for(unsigned a=0;a<256;++a)for(unsigned i=0;i<256;++i) {
        prepare(9,1,PAIR);
        public_event.crypto_algo=(uint8_t)a;
        public_event.integr_chk_ind=(uint8_t)i;
        good();
        if(a>=1 && a<=4 && i<=3)expect(0x11,9,(uint8_t)a,(uint8_t)i);
        else unknown();
        assert(data.active && data.phase==PAIR && data.authenticated==1 && !data.auth_status &&
               data.auth_info_present && !data.stale);
    }
    public_event.crypto_algo=SLE_CRYTO_ALGO_AC2;
    public_event.integr_chk_ind=SLE_ENCRYPTION_ENABLE_INTEGRITY_CHK_ENABLE;
    for(unsigned phase=LINK;phase<=PAIR;++phase) {
        prepare(UINT32_MAX,1,phase);
        expect(0,0,0,0);
        good();
        expect(0x11,UINT32_MAX,2,0);
        /* An invalid or inaccessible duplicate never triggers another field read. */
        cb.auth_complete_cb(1,&own,0,&inaccessible_event);
        unknown();
        assert(data.authenticated==2 && data.phase==phase);
        good();unknown();
        assert(data.authenticated==3 && data.phase==phase);
    }
    prepare(9,1,LINK);good();public_event.crypto_algo=1;good();unknown();
    assert(data.authenticated==2 && data.phase==LINK);
    prepare(9,1,PAIR);good();data.phase=FOUND;
    assert(!hi3372_control_authorized_locked(9,1));
    data.paired=1;data.pair_status=0;
    assert(hi3372_control_authorized_locked(9,1));
    cb.auth_complete_cb(1,&own,0,&inaccessible_event);unknown();
    assert(data.stale==1 && data.phase==FOUND && hi3372_control_authorized_locked(9,1));
    prepare(9,1,PAIR);good();hi3372_services_down();expect(0x11,9,1,0);
    cb.auth_complete_cb(1,&own,0,&inaccessible_event);unknown();assert(data.stale==1 && !data.active);
    prepare(9,1,PAIR);cb.auth_complete_cb(1,&own,0,NULL);unknown();assert(data.phase==FAILED);
    prepare(9,1,PAIR);cb.auth_complete_cb(1,&own,7,&inaccessible_event);unknown();assert(data.phase==FAILED && data.auth_status==7);
    prepare(9,1,PAIR);cb.auth_complete_cb(1,&other,0,&inaccessible_event);unknown();assert(data.stale==1);good();unknown();
    prepare(9,1,PAIR);cb.auth_complete_cb(2,&own,0,&inaccessible_event);unknown();assert(data.stale==1);
    prepare(9,1,PAIR);cb.auth_complete_cb(1,NULL,0,&inaccessible_event);unknown();assert(data.stale==1);
    prepare(0,1,PAIR);cb.auth_complete_cb(1,&own,0,&inaccessible_event);unknown();
    prepare(9,257,PAIR);cb.auth_complete_cb(257,&own,0,&inaccessible_event);unknown();
    prepare(9,0,PAIR);cb.auth_complete_cb(0,&own,0,&inaccessible_event);unknown();
    prepare(9,1,PAIR);good();hi3372_services_down();hi3372_services_up(10,1,&own,SLE_PAIR_NONE);
    cb.auth_complete_cb(1,&own,0,&inaccessible_event);unknown();
    __asan_unpoison_memory_region(&public_event,sizeof(public_event));
    __asan_unpoison_memory_region(&inaccessible_event,sizeof(inaccessible_event));
    puts("PASS 65536 public byte pairs, missing, duplicates, stale, foreign, phase, conn width, generation, unchanged owner and MQ01");
    return 0;
}
