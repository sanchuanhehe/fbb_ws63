/* Synthetic field fixture. No board, Controller or radio in this test. */
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum { BOTH=3, MEMBER=0x12000, GROUP=0x14000 };
static struct { uint32_t member,streaming,accepted,generation,conn,generated; } stats;
static struct { uint32_t set,slot,member; } proof;
#ifdef HI3372_FT2_SYNC64
static uint16_t parent[38],child[101];
#else
static uint16_t parent[38],child[97];
#endif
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
        case GROUP+108:
            ++owners;
#ifdef HI3372_FT2_SED
            if(fault==32 && owners==2)child[46]^=1;
#ifdef HI3372_FT2_SYNC64
            if(owners==2 && fault>=33 && fault<=36)child[97+fault-33]^=1;
            if(owners==2 && fault==37)child[96]^=0x0800;
            if(owners==2 && fault==38)child[67]^=0x4000;
#endif
#endif
            return fault==4 && owners==2?0:MEMBER;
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
#ifdef HI3372_RESTART_QUEUE
static uint32_t first_stop_epoch;
#endif
#ifdef HI3372_RESTART_SLOTS
enum { PERIOD_US=10000, FRAMES=300 };
static struct { unsigned generation,conn,member,stopped,accepted; uint64_t source_begin; } first_stats;
static struct { uint64_t due,observed;unsigned opened; } lead;
static unsigned irq,commits;
static unsigned osal_irq_lock(void) { assert(!irq);return ++irq; }
static void osal_irq_restore(unsigned v) { assert(irq && irq==v);irq=0; }
static bool media_live_locked(uint32_t g,uint16_t c) { assert(irq && g==9 && c==1);return fault!=30; }
static bool hi3372_peer_media_slots_locked(uint32_t g,uint16_t c,uint16_t m,uint16_t b)
{
    assert(irq && g==9 && c==1 && m==0xa2 && b==(fault==40 ? 361 : 360));
    if(fault==31)return false;
    ++commits;
    return true;
}
#endif
#if defined(HI3372_MEMBER_QUEUE) || defined(HI3372_RESTART_QUEUE)
static unsigned total_reads,extra_reads,head_reads;
static uint32_t observed(unsigned a,unsigned width)
{
    ++total_reads;
#ifdef HI3372_RESTART_SLOTS
    if(first_stats.accepted && !stats.accepted) {
#ifdef HI3372_RESTART_EDGE
        if(fault>=40) {
            if(a==GROUP+108 && owners==2 && fault==41)return 0;
            if(a==GROUP+108 && owners==5 && fault==42)return 0;
            if(a==GROUP+108 && owners==5 && fault==43)clock_us+=1999;
            if(a==MEMBER+196) {
                unsigned i=event_reads++;
                if(fault==44 && i==3)return 0x9000a;
                if(fault==45 && i)return 0xa0009;
                if(fault==46 && i)return 0x9000a;
                return i ? 0x90009 : 0x90008;
            }
            if(a==MEMBER+428 && fault==47 && event_reads>2)return 321;
            if(a==MEMBER+428 && fault==48 && event_reads>1)return 321;
            if(a==MEMBER+376 && fault==49)return 351;
        }
#endif
        switch(a) {
            case MEMBER+92: return 410;
            case MEMBER+124: return 83240;
            case MEMBER+148: return 82546;
            case MEMBER+196: return 0x90008;
            case MEMBER+204: return 0;
            case MEMBER+152: return 0x30005;
            case MEMBER+156: return 0;
            case MEMBER+160: return 5;
            case MEMBER+354: return 1;
            case GROUP+71: return fault!=9;
            case MEMBER+40: return 3;
            case MEMBER+376:return 350;
        }
    }
#endif
#ifdef HI3372_RESTART_QUEUE
    if(fault==14 && a==GROUP+108 && owners==2)clock_us+=1999;
    if(first_stop_epoch && stats.accepted && fault!=5) {
        if(a==MEMBER+196 && fault!=20 && fault!=21) {
            if(fault==25)return 0x170018;
            if(fault==26)return 0x170015;
            return stats.accepted==1 ? 0x170016 : 0x170017;
        }
        if(a==MEMBER+92)return fault==22 ? 22 : 423;
        if(a==MEMBER+124)return 48000+423*80;
        if(a==MEMBER+148)return 48000+400*80+(fault==23?80:fault==24?-1:29);
    }
    if(a==MEMBER+196 && stats.accepted && fault!=20)return fault==21?0x170019:0x170018;
#endif
    switch(a) {
        case MEMBER+178: assert(width==2); ++head_reads; ++extra_reads; return fault==13?head_reads:0;
        case MEMBER+369: assert(width==1); ++extra_reads; return stats.accepted?1:0;
        case GROUP+71: assert(width==1); ++extra_reads; return stats.accepted && fault!=9;
        case MEMBER+354: assert(width==1); ++extra_reads; return stats.accepted && fault!=9 && fault!=12;
        case GROUP+21: assert(width==1); ++extra_reads; return fault==10?2:1;
        case MEMBER+370: assert(width==1); ++extra_reads; return fault==11?0:1;
        case GROUP+92: assert(width==4); ++extra_reads; return 54;
        case MEMBER+40: assert(width==4); ++extra_reads; return 2;
        case GROUP+96: assert(width==4); ++extra_reads; return 0;
        case MEMBER+376: assert(width==4); ++extra_reads; return 52;
        default: return fixture(a);
    }
}
#define BMIC_U8(a) observed((a),1)
#define BMIC_U16(a) observed((a),2)
#define BMIC_U32(a) observed((a),4)
#else
#define BMIC_U8 fixture
#define BMIC_U16 fixture
#define BMIC_U32 fixture
#endif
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
#ifdef HI3372_FT2_SED
    memset(&ft2_sed,0,sizeof(ft2_sed));
#endif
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
#ifdef HI3372_FT2_SYNC64
    child[67]=0x4000;child[96]=0x0800;
    child[97]=0x17c3;child[98]=0x5310;
    child[99]=child[3];child[100]=child[4];
#endif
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

#ifdef HI3372_MEMBER_QUEUE
static void test_queue(void)
{
    for(unsigned i=0;i<=13;i++) {
        reset(0);
        total_reads=extra_reads=head_reads=0;
        sample_install(9,1,0);
        assert(!extra_reads);
        stats.accepted=1;
        reads=owners=first_counter=total_reads=0;
        clock_us=99999;
        fault=i;
        history_poll(9,1,100000,101999);
        assert(!total_reads);
        history_poll(9,1,100000,102000);
        unsigned expected=i==1 || i==2 || i==3 || i==7 ? 0 :
            i==4 ? 10 : i==9 || i==12 ? 8 : i==10 || i==11 ? 12 : 20;
        assert(extra_reads==expected);
        if(expected)assert(history.queue_generation==9 && history.queue_tag==QUEUE_TAG);
        const queue_read *q=history.queue[0];
        if(i==4)assert(q[0].stage==3 && !q[1].stage && !history.points[0].valid);
        if(i==6)assert(q[1].stage==3 && !history.points[0].valid);
        if(i==13)assert(q[0].heads!=q[1].heads);
        if(!i) {
            assert(total_reads==90+20 && !memcmp(q,q+1,sizeof(*q)));
            assert(q->stage==3 && q->base==54 && q->offset==2 && !q->psn && q->target==52);
        }
    }
    reset(0);
    sample_install(9,1,0);
    for(unsigned i=0;i<=HISTORY_POINTS;i++) {
        unsigned now=100000+i*HISTORY_GAP_US;
        clock_us=now-1;
        stats.accepted=i<5?0:1;
        total_reads=extra_reads=head_reads=0;
        history_poll(9,1,now,now+5000);
        history_poll(9,1,now+HISTORY_GAP_US-1,now+HISTORY_GAP_US+5000);
        assert(extra_reads==(i<5?8:i<QUEUE_POINTS?20:0));
        assert(total_reads==extra_reads+(i<HISTORY_POINTS?90:0));
    }
    reset(0);
    sample_install(9,1,0);
    clock_us=99999;
    extra_reads=0;
    proof.slot=1;
    history_poll(9,1,100000,105000);
    assert(!extra_reads);
    proof.slot=0;
    history.generation=10;
    clock_us=179999;
    history_poll(9,1,180000,185000);
    assert(!extra_reads);
}
#endif

#ifdef HI3372_FT2_SED
static void test_ft2_sed(void)
{
    first_stop_epoch=0;
    reset(0);
    const uint16_t want[]={0x2101,0x4b,0x4000,0x0800};
    child[46]=0xb9f9;child[57]=0xffcb;child[67]=0xdfff;child[96]=0xfbff;
    for(unsigned i=0;i<4;i++) {
        stats.accepted=i<2?0:i==2?1:32;
        sample_install(9,1,i);
        const ft2_sed_point *s=&ft2_sed.points[i];
#ifdef HI3372_FT2_SYNC64
        assert(install_check.samples[i].valid && s->sync_hi==0x531017c3 &&
               install_check.samples[i].before==23 && install_check.samples[i].after==23 &&
               member_samples[i].event==23);
#else
        assert(install_check.samples[i].valid && s->event==23);
#endif
        assert(!memcmp(want,s->first,sizeof(want)) && !memcmp(want,s->last,sizeof(want)));
    }
#ifdef HI3372_FT2_SYNC64
    assert(ft2_sed.magic==0x32503246);
#else
    assert(ft2_sed.magic==0x31503246);
#endif
    assert(ft2_sed.generation==9 && ft2_sed.set==8 &&
           ft2_sed.conn==1 && ft2_sed.member==0xa2);
    assert(ft2_sed.began==15 && ft2_sed.ended==15 && ft2_sed.stable==15);
    __typeof__(ft2_sed) frozen=ft2_sed;
    child[57]^=1;
    for(unsigned i=0;i<5;i++)sample_install(9,1,i);
    assert(!memcmp(&frozen,&ft2_sed,sizeof(frozen)));
    for(unsigned f=1;f<=7;f++) {
        reset(f);
        sample_install(9,1,0);
        assert(!ft2_sed.stable);
        if(f<=3 || f==7)assert(!ft2_sed.began && !ft2_sed.ended);
        if(f==4)assert(ft2_sed.began==1 && !ft2_sed.ended);
        if(f==5 || f==6)assert(ft2_sed.began==1 && ft2_sed.ended==1);
    }
    reset(32);
    sample_install(9,1,0);
    assert(install_check.samples[0].valid && ft2_sed.began==1 && ft2_sed.ended==1 && !ft2_sed.stable);
    assert(ft2_sed.points[0].first[0]==0 && ft2_sed.points[0].last[0]==1);
    reset(0);
    sample_install(9,1,0);
    first_stop_epoch=3;
    sample_install(9,1,1);
    assert(ft2_sed.began==1 && ft2_sed.ended==1 && ft2_sed.stable==1);
    first_stop_epoch=0;
#ifdef HI3372_FT2_SYNC64
    /* Public PID 0x123456 from test_iob_syncword.c. The unused FT1 field
     * really is zero. Neither adjacent words nor natural address order work. */
    reset(0);
    child[3]=child[4]=0;
    child[99]=0xaee9;child[100]=0x34cf;
    child[46]=0x4101;child[57]=0x5a;
    for(unsigned j=0;j<4;j++) {
        stats.accepted=j<2?0:j==2?1:32;
        sample_install(9,1,j);
        assert(install_check.samples[j].valid && install_check.samples[j].child_sync==0x34cfaee9 &&
               ft2_sed.points[j].sync_hi==0x531017c3);
    }
    assert(ft2_sed.stable==15 && !install_check.invalid && owners==12);
    for(unsigned f=33;f<=38;f++) {
        reset(f);
        sample_install(9,1,0);
        sample_install(9,1,0);
        assert(install_check.attempts==1 && install_check.invalid==1 &&
               install_check.samples[0].reason==3 && !install_check.samples[0].valid &&
               ft2_sed.began==1 && ft2_sed.ended==1 && !ft2_sed.stable);
    }
    for(unsigned a=0;a<4;a++)for(unsigned b=0;b<4;b++) {
        reset(0);
        child[96]=(uint16_t)(a<<10);child[67]=(uint16_t)(b<<13);
        sample_install(9,1,0);
        assert(ft2_sed.began==1);
        if(a==2 && b==2)assert(ft2_sed.stable && install_check.samples[0].valid);
        else assert(install_check.samples[0].reason==2 && !ft2_sed.ended &&
                    !ft2_sed.stable && !ft2_sed.points[0].sync_hi);
    }
    reset(0);child[98]|=0x8000;
    sample_install(9,1,0);
    assert(install_check.samples[0].reason==2 && !ft2_sed.stable);
    reset(0);first_stop_epoch=3;
    sample_install(9,1,0);
    assert(!install_check.attempts && !ft2_sed.began && !owners);
    first_stop_epoch=0;
    puts("F2P2 public FT2 sync, four halves, selector and no-retry boundaries passed");
#endif
}
#endif

#ifdef HI3372_RESTART_QUEUE
static void test_restart_queue(void)
{
    reset(0);
    for(unsigned j=0;j<4;j++) {
        stats.accepted=j<2?0:j==2?1:32;
        sample_install(9,1,j);
    }
    __typeof__(install_check) original=install_check;
    unsigned char members[sizeof(member_samples)];
    memcpy(members,member_samples,sizeof(members));
    assert(original.attempts==4);
    for(unsigned w=0;w<2;w++)for(unsigned k=0;k<2;k++) {
        first_stop_epoch=w?3:0;
        stats.accepted=k?9:1;
        restart_point *p=&restart_queue.window[w][k];
        clock_us=99999;
        owners=extra_reads=0;
        restart_idle(9,1,100000,102000);
        assert(restart_queue.magic==0x31305152 && restart_queue.size==648);
        assert(p->valid && p->generation==9 && p->stop_epoch==first_stop_epoch &&
               p->accepted==stats.accepted && p->begin==100000 && p->end==100001 &&
               p->due==102000 && p->first.event==(w?423u:23u) && p->first.queue.target==52 &&
               p->first.queue.stage==3 && owners==3 && extra_reads==20);
        unsigned used=total_reads;
        restart_idle(9,1,100010,103000);
        assert(total_reads==used && p->begin==100000);
    }
    assert(!memcmp(&original,&install_check,sizeof(original)) &&
           !memcmp(members,member_samples,sizeof(members)));
    for(unsigned i=1;i<=26;i++) {
        reset(i);
        memset(&restart_queue,0,sizeof(restart_queue));
        install_check.generation=9;
        install_check.conn=1;
        install_check.member=0xa2;
        first_stop_epoch=3;
        restart_point *p=&restart_queue.window[1][0];
        stats.accepted=i==15?2:1;
        if(i==16)proof.slot=1;
        if(i==17)install_check.generation=10;
        clock_us=i==19?100000:99999;
        first_counter=extra_reads=total_reads=head_reads=0;
        restart_idle(9,1,100000,i==18?101999:102000);
        assert(!p->valid && !restart_queue.window[0][0].accepted);
        if(i==7 || i==15)assert(!p->accepted && !total_reads && clock_us==99999);
        else {
            unsigned used=total_reads;
            if(i>=16 && i<=19)assert(!total_reads);
            if(i==4)assert(p->first.queue.stage==3 && !p->last.queue.stage);
            if(i==5)assert(p->first.event!=p->last.event);
            if(i==8)assert(p->first.counts.rx[0]!=p->last.counts.rx[0]);
            if(i==9 || i==12)assert(extra_reads==8 && p->first.queue.stage==1);
            if(i==10 || i==11)assert(extra_reads==12 && p->first.queue.stage==2);
            if(i==13)assert(p->first.queue.heads!=p->last.queue.heads);
            if(i==14)assert(p->end==p->due);
            fault=0;
            restart_idle(9,1,100010,105000);
            assert(total_reads==used && p->accepted==1 && !p->valid);
        }
    }
    puts("RQ01 four double reads and 26 rejection cases passed");
}
#endif

#ifdef HI3372_RESTART_SLOTS
static void test_restart_slots(void)
{
    restart_read a={.event=410,.counts={.scheduled=83240,.window=82546,.events={8,9},
        .rx={5,3,0,0,5}},.queue={.stage=3,.base=54,.offset=3,.psn=0,.target=350}};
    const unsigned gap=3590889;
    assert(next_slots(&a,gap)==360);
    /* E409 already started. An END from the previous statistics interval
     * is counted, but its START is deliberately absent. */
    a.event--;a.counts.events[1]--;a.counts.scheduled-=80;a.counts.rx[4]--;
    assert(next_slots(&a,gap)==360);
    restart_read b=a;
    b.counts.window=(b.counts.window-83000u)&0x3fffffffu;
    b.counts.scheduled-=83000u;
    assert(next_slots(&b,gap)==360);
    assert(next_slots(&a,3570001)==360 && !next_slots(&a,3570000));
    assert(next_slots(&a,3609999)==360 && !next_slots(&a,3610000));
#define BAD(field,val) do { b=a;b.field=(val);assert(!next_slots(&b,gap)); } while(0)
    BAD(queue.target,351);BAD(queue.psn,1);BAD(queue.offset,55);BAD(queue.stage,2);
    BAD(counts.events[0],9);BAD(counts.events[0],6);BAD(counts.events[1],0);
    BAD(counts.events[2],1);BAD(counts.events[3],1);BAD(counts.events[4],1);
    BAD(counts.rx[1],4);BAD(counts.route,1);BAD(counts.insert_failed,1);
    BAD(counts.window,82600);BAD(queue.heads,9);BAD(event,0x40000000u);
#undef BAD
    b=a;b.event+=65235-360;
    assert(next_slots(&b,652340000)==65235);
    b.event++;assert(!next_slots(&b,652350000));
    for(unsigned i=0;i<12;i++) {
        const unsigned why[]={0,2,4,7,9,10,11,13,14,30,31,6};
#ifdef HI3372_RESTART_EDGE
        memset(&restart_probe,0,sizeof(restart_probe));
#endif
        reset(why[i]);commits=0;
        memset(&slots,0,sizeof(slots));
        stats.generation=9;stats.conn=1;stats.generated=0;
        first_stats=(__typeof__(first_stats)){9,1,0xa2,1,300,1000000};
        first_stop_epoch=3;
        lead.due=lead.observed=clock_us=1000000+gap;lead.opened=1;
        uint16_t origin=0;
        bool bound=bind_restart_slots(9,1,lead.due,&origin);
        assert(bound==(i==0) && commits==bound && !irq);
        assert((slots.status==1)==bound && origin==(bound?360:0));
#ifdef HI3372_RESTART_EDGE
        const unsigned reasons[]={1,2,3,0,1,1,1,6,1,1,1,5};
        assert(restart_probe.reason[0]==reasons[i] && restart_probe.attempts==(why[i]!=7));
#endif
        assert(!bind_restart_slots(9,1,lead.due,&origin) && commits==bound && !irq);
    }
    puts("RS01 task, single bind, elapsed and rollover boundaries passed");
#ifdef HI3372_RESTART_EDGE
    for(unsigned n=40;n<50;n++) {
        reset(n);commits=0;
        memset(&slots,0,sizeof(slots));
        memset(&restart_probe,0,sizeof(restart_probe));
        lead.due=lead.observed=clock_us=1000000+3597215;
        uint16_t origin=0;
        bool bound=bind_restart_slots(9,1,lead.due,&origin);
        assert(bound==(n==40) && commits==bound && !irq && origin==(bound?361:0));
        const unsigned first[]={7,4,7,7,7,6,6,7,6,6},last[]={1,0,4,1,6,0,0,1,0,0};
        assert(restart_probe.reason[0]==first[n-40] && restart_probe.reason[1]==last[n-40]);
        assert(restart_probe.magic==0x32305352 && !restart_probe.reserved);
        assert(restart_probe.attempts==1+(first[n-40]==7) && event_reads==2*restart_probe.attempts);
        assert(restart_probe.reads[0].counts.events[0]==8);
        if(n==40)assert(slots.starts==9 && slots.event==410 && owners==6);
        if(n==43)assert(slots.status==5 && slots.end-slots.begin==2000);
        assert(!bind_restart_slots(9,1,lead.due,&origin) && commits==bound);
    }
    puts("RS02 one START crossing, owner changes, mixed snapshots and total deadline passed");
#endif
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
#ifdef HI3372_MEMBER_QUEUE
    test_queue();
#ifdef HI3372_MEMBER_AUTH
    reset(0);
    sample_install(9,1,0);
    sample_install(9,1,1);
    assert(!history.auth.first_queue);
    stats.accepted=1;
    sample_install(9,1,2);
    assert(history.auth.first_queue==0x99);
    assert(!history.auth.state && !history.auth.generation);
    stats.accepted=32;
    sample_install(9,1,3);
    assert(history.auth.first_queue==0x99);
    fault=13;
    head_reads=0;
    assert(first_queue_level(MEMBER)==11);
    assert(first_queue_level(MEMBER)==4); /* Never truncate a second head to zero. */
    reset(0);
    sample_install(9,1,0);
    sample_install(9,1,1);
    stats.accepted=1;
    proof.slot=1;
    sample_install(9,1,2);
    assert(!history.auth.first_queue && install_check.samples[2].reason==6);
#endif
#endif
#endif
#ifdef HI3372_FT2_SED
    test_ft2_sed();
#endif
#ifdef HI3372_RESTART_QUEUE
    test_restart_queue();
#endif
#ifdef HI3372_RESTART_SLOTS
    test_restart_slots();
#endif
    puts("Local installation guard and bounded relation fixture passed");
}
