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
static uint32_t fixture(unsigned a)
{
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

int main(void)
{
    reset(0);
    sample_install(9,1,0);
    assert(install_check.samples[0].relation==CHECK_PARENT);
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
    puts("Local installation guard and bounded relation fixture passed");
}
