/* Synthetic public-field fixture. No Controller, transport or protocol decisions. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "peer_media_rate.h"
#include <sanitizer/asan_interface.h>

enum { MEMBER=0x12000,GROUP=0x14000,BOTH=3 };
static struct { unsigned member,streaming,accepted,generated; } stats;
static struct { unsigned set,slot,member; } proof;
static uint16_t parent[38],child[38];
static unsigned stamp,fault,owners,calls,heads,reads,event;
static uint64_t hi3372_media_now_us(void) { return ++stamp; }
static bool current(uint32_t gen,uint16_t conn)
{ return gen==9 && conn==1 && !(fault==2 && ++calls==2); }
static bool osal_in_interrupt(void) { return fault==11; }
static share_record_msg_ctrl published;
share_record_msg_ctrl *share_record_message_get_ctrl(void) { return &published; }

static unsigned field(unsigned a)
{
    ++reads;
    if(a>=MEMBER+234 && a<=MEMBER+264 && !(a&1))return 0;
    switch(a) {
        case 0x3cd18:return 0x0c451503;
        case 0x3c54c:return 0xd80395be;
        case 0x8a0:return 3;
        case 0x92c:return 0x3778;
        case 0xfe74:return MEMBER;
        case 0x10314:return GROUP;
        case MEMBER+24:return 0x10000;
        case MEMBER+28:return 2;
        case GROUP:return 0x800;
        case GROUP+108:return fault==3 && ++owners==2?0:MEMBER;
        case MEMBER+92:return fault==5?++event:event;
        case MEMBER+178:
            ++heads;
            if(fault==7)child[7]^=0x1400;
            if(fault==8)child[35]^=1;
            if(fault==9)child[11]^=1;
            return event>=51;
        case MEMBER+369:return event>=51;
        case MEMBER+124:case MEMBER+148:case MEMBER+152:case MEMBER+156:
        case MEMBER+160:case MEMBER+196:case MEMBER+200:case MEMBER+204:
        case MEMBER+232:case MEMBER+422:case MEMBER+426:case MEMBER+428:
        case GROUP+71:case MEMBER+354:case 0x10c01:return 0;
        default:assert(!"unexpected access");return 0;
    }
}
#define HI3372_NATIVE_MEDIA 1
#define HI3372_RX_LEAD 1
#define HI3372_INSTALL_FIXTURE 1
#define BMIC_U8 field
#define BMIC_U16 field
#define BMIC_U32 field
#define PARENT_SED parent
#define CHILD_SED child
#include "peer_install_check.h"

static void prepare(void)
{
    memset(&history,0,sizeof(history));
#ifdef HI3372_MEMBER_EVENTS
    memset(&early,0,sizeof(early));
#endif
    stats.generated=0;
    memset(&ccm,0,sizeof(ccm));
    memset(&install_check,0,sizeof(install_check));
    memset(parent,0,sizeof(parent));
    memset(child,0,sizeof(child));
    proof.set=8;proof.slot=0;
    stats.member=proof.member=0xa2;
    stats.streaming=BOTH;
    stats.accepted=fault=calls=owners=0;
    parent[2]=0x2f41;child[2]=0x2f42;
    parent[7]=0xc3ff;child[7]=0xd7ff;
    parent[3]=1;child[3]=2;
    /* Nonzero placeholder for the existing installation fixture only. */
    parent[27]=child[27]=1;
    child[34]=child[37]=0xff85;
    stamp=1000;event=10;
    sample_install(9,1,0);
    event=30;
    sample_install(9,1,1);
    stamp=499999;
    history_poll(9,1,500000,510000);
    stats.accepted=1;event=50;
    sample_install(9,1,2);
    assert(history.used==1 && install_check.invalid==0 && history.auth.first_queue==0x88);
    assert(ccm.magic==0x314d4343 && ccm.version==1 && ccm.size==736 && ccm.generation==9 &&
           ccm.conn==1 && ccm.member==0xa2 && ccm.attempt_mask==7 && !ccm.invalid_mask);
    reads=heads=0;
}
static void idle(unsigned when,unsigned left)
{
    stamp=when-1;
    /* Idle capture must never touch the old comparison inputs. */
    __asan_poison_memory_region(parent+20,24);
    __asan_poison_memory_region(child+20,24);
    history_poll(9,1,when,when+left);
    __asan_unpoison_memory_region(parent+20,24);
    __asan_unpoison_memory_region(child+20,24);
}
#ifdef HI3372_MEMBER_EVENTS
static void check_early(void)
{
    prepare();
    stats.accepted=0;
    idle(519999,9000);
    idle(520000,4999);
    idle(525000,9000);
    assert(!early.attempted && !reads);
    for(unsigned i=0;i<6;i++) {
        event=12+i;
        idle(520000+i*10000,100000);
        assert(early.points[i].sample.valid && early.points[i].sample.first.event==event);
        unsigned before=reads;
        idle(520001+i*10000,99999);
        assert(reads==before);
    }
    stats.accepted=3;
    idle(572000,8000);
    assert(early.attempted==63);
    stats.generated=3;
    event=53;
    idle(573000,7000);
    stats.accepted=stats.generated=4;
    idle(574000,6000);
    assert(early.magic==0x31304f45 && early.generation==9 && early.member==0xa2 &&
           early.version==1 && early.size==1440 && early.conn==1 && early.attempted==255 && !early.invalid);
    assert(early.points[6].sample.accepted==3 && early.points[7].sample.accepted==4);
    assert(early.points[7].first.heads && early.points[7].last.depth && history.used==1);
    assert(ccm.attempt_mask==7 && !install_check.invalid);
    for(unsigned i=2;i<=3;i++) {
        prepare();
        stats.accepted=0;
        fault=i;
        idle(530000,8000);
        assert(early.invalid==2 && !early.points[1].sample.valid);
        fault=0;
        unsigned before=reads;
        idle(530001,7999);
        assert(reads==before && history.used==1);
    }
    prepare();
    stats.accepted=0;
    fault=11;
    idle(520000,8000);
    fault=0;
    history_poll(10,1,520000,530000);
    history_poll(9,2,520000,530000);
    assert(!early.attempted && !reads);
    stamp=524999;
    history_poll(9,1,524998,531000);
    assert(early.invalid==1 && !reads);
    fault=5;
    idle(530000,8000);
    assert(early.points[1].sample.first.event!=early.points[1].sample.last.event);
    puts("EO01 fixed slots, owner, timing, missed and contested points passed");
}
#endif
int main(void)
{
#ifdef HI3372_MEMBER_EVENTS
    check_early();
#endif
    prepare();
    idle(501000,9000);
    assert(heads==2 && ccm.points[4].valid && !ccm.points[4].first.head_word);
    unsigned once=reads;
    idle(502000,8000);
    assert(reads==once);
    child[11]=0x2045;event=51;
    idle(505000,5000);
    stats.accepted=2;
    idle(511000,9000);
    assert(heads==6 && ccm.points[5].first.head_word==0x2045 && ccm.points[6].first.depth==1);
    stats.accepted=32;event=81;
    sample_install(9,1,3);
    idle(551000,9000);
    assert(ccm.attempt_mask==255 && !ccm.invalid_mask && history.used==1);
    for(unsigned i=0;i<8;i++) {
        const ccm_point *p=&ccm.points[i];
        assert(p->valid==1 && !p->reason && p->end>=p->begin && p->begin &&
               !memcmp(&p->first,&p->last,sizeof(p->first)));
        assert(!p->first.parent_select && p->first.child_select==0x1400 &&
               p->first.parent_protect==0xf00 && p->first.child_protect==0xf00 &&
               p->first.tx[2]==5 && p->first.rx[2]==5);
    }
    for(unsigned f=2;f<=10;f++) {
        prepare();
        fault=f;
        if(f==6)child[2]=0;
        if(f==10)parent[7]=0x400;
        if(f==4) {
            stamp=503000;
            history_poll(9,1,501000,508000);
        } else idle(501000,9000);
        assert(!ccm.points[4].valid && ccm.points[4].reason==f && ccm.invalid_mask==16);
        fault=0;
        once=reads;
        idle(502000,8000);
        assert(reads==once && !install_check.invalid && history.used==1);
    }
    prepare();
    idle(501000,1999);
    fault=11;
    idle(502000,8000);
    fault=0;
    history_poll(10,1,503000,510000);
    history_poll(9,2,503000,510000);
    assert(!reads && ccm.attempt_mask==7);
    proof.slot=1;
    idle(504000,6000);
    assert(!reads && ccm.points[4].reason==2);
    prepare();
    parent[2]=child[2]=parent[7]=child[7]=0;
    stats.accepted=32;
    sample_install(9,1,3);
    assert(!ccm.points[3].valid && ccm.points[3].reason==1 && ccm.invalid_mask==8);
    assert(install_check.invalid==1 && install_check.samples[3].reason==2);
    puts("CCM1 eight slots, masked reads, owner, event, deadline, no retry and invalid-input checks passed");
    return 0;
}
