/* Synthetic field fixture. No board, Controller or radio in this test. */
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { BOTH=3, MEMBER=0x12000, GROUP=0x14000 };
static struct { uint32_t member,streaming,accepted; } stats;
static struct { uint32_t set,slot,member; } proof;
static uint16_t parent[38],child[38];
static unsigned fault,reads,owners,event_reads,clock_us;
#ifdef HI3372_MEMBER_CLOCK
#include "peer_media_rate.h"
static share_record_msg_ctrl clock_source={.magic=SHARE_RECORD_MAGIC,
    .calibrated_32K_info={.calibrated_freq=33565,.is_finished=true}};
share_record_msg_ctrl *share_record_message_get_ctrl(void) { return &clock_source; }
static unsigned first_counter;
#endif
#ifdef HI3372_MEMBER_HISTORY
static unsigned status_reads;
#endif
static uint32_t fixture(unsigned a)
{
#ifdef HI3372_MEMBER_HISTORY
    if(a==MEMBER+232)return 4;
    if(a>=MEMBER+234 && a<=MEMBER+264 && !(a&1)) {
        ++status_reads;
        return ((a-MEMBER-234)/2)&1 ? 0x20 : 0x10;
    }
#endif
    switch(a) {
        case 0x3cd18: return fault==1?0:0x0c451503;
        case 0x3c54c: return 0xd80395be;
        case 0x8a0: return 3;
        case 0x92c: return 0x3778;
        case 0xfe74: return fault==2?MEMBER+1:MEMBER;
        case 0x10314: return fault==3?MEMBER+4:GROUP;
        case MEMBER+24: return 0x10000;
        case MEMBER+28: return 2;
        case GROUP: return 0x800;
        case GROUP+108: ++owners;return fault==4 && owners==2?0:MEMBER;
        case MEMBER+92: return fault==5?++event_reads:23;
#ifdef HI3372_MEMBER_CLOCK
        case MEMBER+124: return 48000+23*80;
        case MEMBER+148: return 48014;
        case MEMBER+152: return (3u<<16) | (fault==8?++first_counter:7);
        case MEMBER+156: return 0x40002;
        case MEMBER+160: return 16;
        case MEMBER+196: return 0x160017;
        case MEMBER+200: return 0;
        case MEMBER+204: return 1;
        case MEMBER+422: return 0;
        case MEMBER+426: return 0;
        case MEMBER+428: return 320;
#endif
        case 0x10c01: return 0;
        default: assert(!"unexpected bmic access");return 0;
    }
}
static bool current(uint32_t gen,uint16_t conn)
{ return gen==9 && conn==1 && !(fault==6 && ++reads>1); }
static bool osal_in_interrupt(void) { return fault==7; }
static uint64_t hi3372_media_now_us(void) { return ++clock_us; }
#define HI3372_NATIVE_MEDIA 1
#define HI3372_RX_LEAD 1
#define HI3372_INSTALL_FIXTURE 1
#define BMIC_U8 fixture
#define BMIC_U16 fixture
#define BMIC_U32 fixture
#define CHILD_SED child
#define PARENT_SED parent
#include "peer_install_check.h"

static void reset(unsigned why)
{
#ifdef HI3372_MEMBER_HISTORY
    memset(&history,0,sizeof(history));
    status_reads=0;
#endif
    memset(&install_check,0,sizeof(install_check));
    memset(child,0,sizeof(child));
    memset(parent,0,sizeof(parent));
    proof.set=8;
    proof.slot=0;
    proof.member=stats.member=0xa2;
    stats.streaming=BOTH;
    stats.accepted=0;
    parent[2]=child[2]=0xf00;
    parent[3]=0x5678;
    parent[4]=0x89ab;
    child[3]=0x1234;
    child[4]=0x3456;
    for(unsigned i=27;i<=30;i++)child[i]=parent[i]=(uint16_t)(0x100+i);
    child[32]=23;
    child[34]=0x8000;
    child[35]=23;
    child[37]=0x8080;
    fault=why;
    owners=reads=event_reads=clock_us=0;
}

#ifdef HI3372_MEMBER_HISTORY
static void test_history(void)
{
    reset(0);
    sample_install(9,1,0);
    history_poll(9,1,100000,101999);
    assert(!history.used && !status_reads);
    for(unsigned i=0;i<=HISTORY_POINTS;i++) {
        unsigned now=100000+i*HISTORY_GAP_US;
        clock_us=now-1;
        history_poll(9,1,now,now+5000);
        history_poll(9,1,now+HISTORY_GAP_US-1,now+HISTORY_GAP_US+5000);
    }
    assert(history.generation==9 && history.used==HISTORY_POINTS && status_reads==32*HISTORY_POINTS);
    const history_point *p=&history.points[0];
    assert(p->valid && p->begin==100000 && p->end==100001 && p->first.event==23 &&
           p->first.cursor==4 && p->first.status[0]==0x10 && p->first.status[15]==0x20 &&
           !memcmp(&p->first,&p->last,sizeof(p->first)));
    for(unsigned i=1;i<=8;i++) {
        reset(0);
        sample_install(9,1,0);
        reads=owners=first_counter=0;
        clock_us=99999;
        fault=i;
        history_poll(9,1,100000,105000);
        assert(history.used==(i!=7) && p->valid==(i==5 || i==8));
        assert(status_reads==((i==5 || i==6 || i==8)?32:i==4?16:0));
        if(i==5 || i==8)assert(memcmp(&p->first,&p->last,sizeof(p->first)));
    }
    reset(0);
    sample_install(9,1,0);
    clock_us=99999;
    proof.slot=1;
    history_poll(9,1,100000,105000);
    assert(history.used==1 && !status_reads && !p->valid);
}
#endif

int main(void)
{
    reset(0);
    sample_install(9,1,0);
    assert(install_check.samples[0].relation==CHECK_PARENT);
#ifdef HI3372_MEMBER_CLOCK
    const member_sample *s=&member_samples[0];
    assert(s->event==23 && s->publication.hz==33565 && s->publication.finished==1);
    assert(s->first.scheduled==49840 && s->first.window==48014 && s->first.last_nonzero==320);
    assert(!memcmp(&s->first,&s->last,sizeof(s->last)));
    assert(!memcmp(s->first.rx,(uint16_t[]){7,3,2,4,16},10));
    assert(!memcmp(s->first.events,(uint16_t[]){23,22,0,0,1},10));
    reset(8);
    sample_install(9,1,0);
    assert(install_check.attempts==1 && install_check.samples[0].valid);
    assert(s->first.rx[0]==1 && s->last.rx[0]==2 && first_counter==2);
    reset(0);
    sample_install(9,1,0);
#endif
    assert(install_check.samples[0].tx[0]==23 && !install_check.samples[0].tx[2] &&
           !install_check.samples[0].rx[2]);
    child[27]^=parent[3]^child[3];
    child[28]^=parent[4]^child[4];
    sample_install(9,1,1);
    assert(install_check.samples[1].relation==CHECK_FT1);
    child[30]^=1;
    stats.accepted=1;
    sample_install(9,1,2);
    assert(install_check.samples[2].relation==CHECK_OTHER);
    stats.accepted=32;
    child[2]=0;
    sample_install(9,1,3);
    sample_install(9,1,4);
    assert(install_check.samples[3].reason==2 && install_check.invalid==1 &&
           install_check.attempts==4);
    for(unsigned i=1;i<=6;i++) {
        reset(i);
        sample_install(9,1,0);
        sample_install(9,1,0);
        assert(install_check.attempts==1 && install_check.invalid==1 &&
               !install_check.samples[0].valid && !install_check.samples[0].relation);
    }
    reset(7);
    sample_install(9,1,0);
    assert(!install_check.attempts);
    reset(0);
    sample_install(8,1,0);
    assert(install_check.samples[0].reason==7 && !owners);
    reset(0);
    proof.slot=1;
    sample_install(9,1,0);
    assert(install_check.samples[0].reason==6 && !owners);
    reset(0);
    memset(child+27,0,8);
    sample_install(9,1,0);
    assert(install_check.samples[0].reason==5 && !install_check.samples[0].valid);
    reset(0);
    parent[3]=child[3];
    parent[4]=child[4];
    sample_install(9,1,0);
    assert(install_check.samples[0].reason==2);
#ifdef HI3372_MEMBER_HISTORY
    test_history();
#endif
    puts("Local installation guard and bounded relation fixture passed");
}
