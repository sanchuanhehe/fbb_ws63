/* Included only by the pinned, one-member AS task. No BT-core stop or
 * Controller writes. RS01 reads live timing separately from the observers. */
#ifndef HI3372_PEER_INSTALL_CHECK_H
#define HI3372_PEER_INSTALL_CHECK_H

#if defined(HI3372_MEMBER_EVENTS) && (HI3372_MEMBER_EVENTS != 1 || HI3372_CCM_SELECTOR != 1)
#error "EO01 requires the protected single-member selector profile"
#endif

#if !defined(HI3372_NATIVE_MEDIA) || !defined(HI3372_RX_LEAD)
#error "Requires the authenticated RX_LEAD task"
#endif

#if defined(HI3372_CCM_SELECTOR) && (HI3372_CCM_SELECTOR != 1 || HI3372_MEMBER_AUTH != 1 || HI3372_MEMBER_QUEUE != 1)
#error "CCM1 requires the authenticated G member queue"
#endif
#if defined(HI3372_MEMBER_AUTH) && (HI3372_MEMBER_AUTH != 1 || HI3372_MEMBER_QUEUE != 1 || \
    HI3372_PEER_CONTROL != 1 || defined(HI3372_NATIVE_INCOMING_CONTROL))
#error "Parent metadata requires the G member queue profile"
#endif

#if defined(HI3372_MEMBER_QUEUE) && (HI3372_MEMBER_QUEUE != 1 || \
    HI3372_MEMBER_HISTORY != 1 || HI3372_MEMBER_CLOCK != 1 || \
    HI3372_CHECK_GROUP_INSTALL != 1 || HI3372_NATIVE_MEDIA != 1 || HI3372_RX_LEAD != 1)
#error "Queue evidence requires the pinned member history profile"
#endif

enum { CHECK_POINTS=4, CHECK_PARENT=1, CHECK_FT1=2, CHECK_OTHER=3, CHECK_UNREADABLE=4 };
typedef struct {
    uint64_t begin,end;
    uint32_t accepted,before,after,parent_sync,child_sync;
    uint16_t tx[3],rx[3],parent_ctrl,child_ctrl;
    uint8_t header,relation,valid,reason;
} install_point;
static struct {
    uint32_t magic,version,size,generation,conn,member,attempts,invalid;
    install_point samples[CHECK_POINTS];
} install_check __asm__("hi3372_install_check") __attribute__((used));
_Static_assert(sizeof(install_point)==56 && sizeof(install_check)==256,"installation check ABI");

#ifndef HI3372_INSTALL_FIXTURE
#define BMIC_U8(a) (*(const volatile uint8_t *)(uintptr_t)(0xa6000000u+(a)))
#define BMIC_U16(a) (*(const volatile uint16_t *)(uintptr_t)(0xa6000000u+(a)))
#define BMIC_U32(a) (*(const volatile uint32_t *)(uintptr_t)(0xa6000000u+(a)))
#define PARENT_SED ((const volatile uint16_t *)(uintptr_t)0x5981385cu)
#define CHILD_SED ((const volatile uint16_t *)(uintptr_t)0x59813940u)
#endif

/* Read only the two installed public IV inputs, never the preceding key
 * registers. Return one classification, never the inputs, a delta or a
 * differing index. Both comparisons use all four halfwords. The FT1
 * hypothesis assumes a common basis and two different FT1 sync words. */
static __attribute__((noinline)) unsigned install_relation(uint32_t sync_delta)
{
    unsigned same=0,link=0,any_p=0,any_c=0,all_p=0xffffu,all_c=0xffffu;
    for(unsigned i=0;i<4;i++) {
        unsigned p=PARENT_SED[27+i],c=CHILD_SED[27+i];
        unsigned d=p^c;
        same|=d;
        link|=d^(sync_delta&0xffffu);
        sync_delta>>=16;
        any_p|=p;
        any_c|=c;
        all_p&=p;
        all_c&=c;
    }
    if(!any_p || !any_c || all_p==0xffffu || all_c==0xffffu)return CHECK_UNREADABLE;
    return !same?CHECK_PARENT:(!link?CHECK_FT1:CHECK_OTHER);
}

/* Match the signed 79ff4ed4 bmic image, allocation tables and the complete
 * forward/reverse ownership checks of live_map.tcl before touching a SED. */
static bool install_owner(uint32_t m,uint32_t g)
{
    return !((m|g)&3u) && m>=0x10000u && m<=0x20000u-480 &&
        g>=0x10000u && g<=0x20000u-116 && (m+480<=g || g+116<=m) &&
        BMIC_U32(0x3cd18)==0x0c451503u && BMIC_U32(0x3c54c)==0xd80395beu &&
        BMIC_U8(0x8a0)>2 && BMIC_U32(0x92c)==0x3778 &&
        BMIC_U32(0xfe74)==m && BMIC_U32(0x10314)==g &&
        BMIC_U32(m+24)==0x10000u && BMIC_U16(m+28)==2 &&
        BMIC_U16(g)==0x800 && BMIC_U32(g+108)==m;
}

static uint32_t install_sync(const volatile uint16_t *s)
{
    uint32_t low=s[3];
    return low|((uint32_t)s[4]<<16);
}

#ifdef HI3372_MEMBER_CLOCK
#include "peer_media_rate.h"
/* One observation per existing task bracket. Keep both reads, including
 * disagreements. None of these counters is an input to the media owner. */
typedef struct {
    uint32_t scheduled,window;
    uint16_t rx[5],events[5],last_nonzero;
    uint8_t route,insert_failed;
} member_counters;
typedef struct {
    uint32_t event;
    hi3372_rate_read publication;
    member_counters first,last;
} member_sample;
static member_sample member_samples[CHECK_POINTS] __asm__("hi3372_member_samples") __attribute__((used));
_Static_assert(sizeof(member_counters)==32 && sizeof(member_samples)==320,"member samples ABI");
static void member_read(uint32_t m,member_counters *c)
{
    c->scheduled=BMIC_U32(m+124);
    c->window=BMIC_U32(m+148);
    for(unsigned i=0;i<4;i+=2) {
        uint32_t rx=BMIC_U32(m+152+2*i),ev=BMIC_U32(m+196+2*i);
        c->rx[i]=(uint16_t)rx;c->rx[i+1]=(uint16_t)(rx>>16);
        c->events[i]=(uint16_t)ev;c->events[i+1]=(uint16_t)(ev>>16);
    }
    c->rx[4]=BMIC_U16(m+160);
    c->events[4]=BMIC_U16(m+204);
    c->route=BMIC_U8(m+422);
    c->insert_failed=BMIC_U8(m+426);
    c->last_nonzero=BMIC_U16(m+428);
}
#endif

#ifdef HI3372_MEMBER_AUTH
/* A fourth bit distinguishes "not observed" from two genuine zeroes.
 * One accepted SDU: a larger value is evidence against this narrow model.
 * These two counters are independent reads, never an atomic TXPD witness. */
static unsigned first_queue_level(uint32_t m)
{
    unsigned heads=BMIC_U16(m+178),depth=BMIC_U8(m+369);
    return (heads>1 || depth>1)?4u:(8u|(heads<<1)|depth);
}
static void first_queue_record(unsigned first,unsigned last);
#endif
#ifdef HI3372_CCM_SELECTOR
/* CCM1 is a single-boot AS-task receipt. The two SEDs are fixed by
 * install_owner(). Only public halfwords are sampled. A nonzero +22
 * is a head observation in word units, not a PD lease or a TX event. */
typedef struct {
    uint32_t event;
    uint16_t parent_select,child_select,parent_protect,child_protect;
    uint16_t head_word,heads,tx[3],rx[3];
    uint8_t depth,reserved[3];
} ccm_read;
typedef struct {
    uint64_t begin,end;
    uint32_t accepted;
    uint16_t valid,reason;
    ccm_read first,last;
} ccm_point;
static struct {
    uint32_t magic,version,size,generation,conn,member,attempt_mask,invalid_mask;
    ccm_point points[8];
} ccm __asm__("hi3372_ccm_select") __attribute__((used));
_Static_assert(sizeof(ccm_read)==32 && sizeof(ccm_point)==88 && sizeof(ccm)==736,"CCM1 ABI");

static void ccm_fields(ccm_read *r,uint32_t m)
{
    r->parent_select=PARENT_SED[7]&0x3c00u;
    r->child_select=CHILD_SED[7]&0x3c00u;
    r->parent_protect=PARENT_SED[2]&0xf00u;
    r->child_protect=CHILD_SED[2]&0xf00u;
    r->head_word=CHILD_SED[11];
    r->heads=BMIC_U16(m+178);
    r->depth=BMIC_U8(m+369);
    for(unsigned j=0;j<3;j++) {
        unsigned mask=j==2?127u:0xffffu;
        r->tx[j]=CHILD_SED[32+j]&mask;
        r->rx[j]=CHILD_SED[35+j]&mask;
    }
}

/* Both reads are retained on disagreement. Even a stable selector does
 * not prove engine inputs, actual air transmission or MIC verification. */
static unsigned ccm_issue(const ccm_read *a,const ccm_read *b)
{
    if(a->event!=b->event)return 5;
    if(a->parent_protect!=0xf00 || a->child_protect!=0xf00 ||
       b->parent_protect!=0xf00 || b->child_protect!=0xf00)return 6;
    if(a->parent_select!=b->parent_select || a->child_select!=b->child_select)return 7;
    for(unsigned j=0;j<3;j++)if(a->tx[j]!=b->tx[j] || a->rx[j]!=b->rx[j])return 8;
    if(a->head_word!=b->head_word || a->heads!=b->heads || a->depth!=b->depth)return 9;
    if((a->parent_select && a->parent_select!=0x1400) ||
       (a->child_select && a->child_select!=0x1400))return 10;
    return 0;
}
static void ccm_finish(unsigned i,unsigned issue)
{
    ccm_point *p=&ccm.points[i];
    if(!issue)issue=ccm_issue(&p->first,&p->last);
    p->reason=(uint16_t)issue;
    if(issue)ccm.invalid_mask|=1u<<i;
    else p->valid=1;
}

static void ccm_install(unsigned i,const install_point *s)
{
    if(!i) {
        ccm.magic=0x314d4343;
        ccm.version=1;
        ccm.size=sizeof(ccm);
        ccm.generation=install_check.generation;
        ccm.conn=install_check.conn;
        ccm.member=install_check.member;
    }
    ccm.attempt_mask|=1u<<i;
    ccm_point *p=&ccm.points[i];
    p->begin=s->begin;
    p->end=s->end;
    p->accepted=s->accepted;
    p->first.event=s->before;
    p->last.event=s->after;
    ccm_finish(i,s->valid?0:1);
}
#endif

#if defined(HI3372_FT2_SYNC64) && (HI3372_FT2_SYNC64 != 1 || HI3372_FT2_SED != 1)
#error "F2P2 requires the explicit FT2 SED observer"
#endif
#ifdef HI3372_FT2_SED
#if HI3372_FT2_SED != 1 || HI3372_RESTART_SLOTS != 1 || HI3372_RESTART_QUEUE != 1 || HI3372_MEMBER_CLOCK != 1 || \
    HI3372_CHECK_GROUP_INSTALL != 1 || HI3372_MEDIA_RESTART != 1 || defined(HI3372_MEMBER_HISTORY)
#error "FT2 fields require the four retained-slot installation samples"
#endif
/* F2P1. Same AS-task owner, slot 2, first START only. No pointer traversal,
 * polling, extra retries or new acceptance decisions. Bits identify reads
 * completed under the original owner and event brackets. */
typedef struct {
#ifdef HI3372_FT2_SYNC64
    /* F2P2 uses the redundant event word for sync[63:32]. ISC1.before,
     * ISC1.after and member_samples.event retain the event bracket. */
    uint32_t sync_hi;
#else
    uint32_t event;
#endif
    uint16_t first[4],last[4];
} ft2_sed_point;
static struct {
    uint32_t magic,generation;
    uint16_t conn,member;
    uint8_t set,began,ended,stable;
    ft2_sed_point points[CHECK_POINTS];
} ft2_sed __asm__("hi3372_ft2_sed") __attribute__((used));
_Static_assert(sizeof(ft2_sed_point)==20 && sizeof(ft2_sed)==96,"FT2 SED record");

static __attribute__((noinline)) void ft2_sed_read(uint16_t words[4])
{
    /* Only four halfwords of the already verified child, byte offsets
     * 92, 114, 134 and 192. Keep the native encoding for offline review. */
    words[0]=CHILD_SED[46]&0x6707u;
    words[1]=CHILD_SED[57]&0x007fu;
    words[2]=CHILD_SED[67]&0x6000u;
    words[3]=CHILD_SED[96]&0x0c00u;
}
#ifdef HI3372_FT2_SYNC64
/* Signed bmic 79ff4ed4, 0x3dc64 and 0x3dd6a..0x3ddc2. Public PHY only.
 * Both directions must select 2. The SED holds word0 at +198, word1
 * at +194. Keep aligned volatile halfword reads, never load across +202. */
static inline bool ft2_duplex(const uint16_t words[4])
{
    return words[2]==0x4000u && words[3]==0x0800u;
}
static inline uint32_t ft2_word(unsigned index)
{
    uint32_t lo=CHILD_SED[index];
    return lo|((uint32_t)CHILD_SED[index+1]<<16);
}
#endif
#endif

static unsigned install_snapshot(install_point *p)
{
    uint32_t m=BMIC_U32(0xfe74),g=BMIC_U32(0x10314);
    if(!install_owner(m,g))return 1;
    p->before=BMIC_U32(m+92);
#ifdef HI3372_CCM_SELECTOR
    ccm_fields(&ccm.points[p-install_check.samples].first,m);
#endif
#ifdef HI3372_MEMBER_AUTH
    bool first_sdu=p==&install_check.samples[2] && p->accepted==1;
    unsigned head=first_sdu?first_queue_level(m):0;
#endif
#ifdef HI3372_MEMBER_CLOCK
    member_sample *sample=&member_samples[p-install_check.samples];
    sample->event=p->before;
    member_read(m,&sample->first);
    sample->publication=published_rate();
#endif
    p->header=BMIC_U8(0x10c01);
    p->parent_ctrl=PARENT_SED[2];
    p->child_ctrl=CHILD_SED[2];
    p->parent_sync=install_sync(PARENT_SED);
#ifdef HI3372_FT2_SYNC64
    const unsigned i=(unsigned)(p-install_check.samples);
    ft2_sed_point *phy=&ft2_sed.points[i];
    ft2_sed_read(phy->first);
    ft2_sed.began|=1u<<i;
    if(!ft2_duplex(phy->first))return 2;
    p->child_sync=ft2_word(99);
    phy->sync_hi=ft2_word(97);
    if(phy->sync_hi>>31)return 2;
#else
    p->child_sync=install_sync(CHILD_SED);
#endif
    if((p->parent_ctrl&0xf00u)!=0xf00u || (p->child_ctrl&0xf00u)!=0xf00u ||
       !p->parent_sync || !p->child_sync || p->parent_sync==p->child_sync ||
       p->parent_sync==UINT32_MAX || p->child_sync==UINT32_MAX)return 2;
#if defined(HI3372_FT2_SED) && !defined(HI3372_FT2_SYNC64)
    const unsigned i=(unsigned)(p-install_check.samples);
    ft2_sed_point *phy=&ft2_sed.points[i];
    if(!first_stop_epoch) {
        phy->event=p->before;
        ft2_sed_read(phy->first);
        ft2_sed.began|=1u<<i;
    }
#endif
    unsigned relation=install_relation(p->parent_sync^p->child_sync);
    for(unsigned j=0;j<3;j++) {
        p->tx[j]=CHILD_SED[32+j];
        p->rx[j]=CHILD_SED[35+j];
    }
    p->tx[2]&=127u;
    p->rx[2]&=127u;
    for(unsigned j=0;j<3;j++) {
        unsigned mask=j==2?127u:0xffffu;
        if((CHILD_SED[32+j]&mask)!=p->tx[j] || (CHILD_SED[35+j]&mask)!=p->rx[j])return 9;
    }
    if(p->parent_sync!=install_sync(PARENT_SED) ||
#ifndef HI3372_FT2_SYNC64
       p->child_sync!=install_sync(CHILD_SED) ||
#endif
       p->parent_ctrl!=PARENT_SED[2] || p->child_ctrl!=CHILD_SED[2] ||
       p->header!=BMIC_U8(0x10c01))return 3;
#ifdef HI3372_MEMBER_CLOCK
    if(!install_owner(m,g))return 4;
#ifdef HI3372_FT2_SED
    if(!first_stop_epoch) {
        ft2_sed_read(phy->last);
        ft2_sed.ended|=1u<<i;
#ifdef HI3372_FT2_SYNC64
        if(!ft2_duplex(phy->last) || p->child_sync!=ft2_word(99) ||
           phy->sync_hi!=ft2_word(97))return 3;
#endif
    }
#endif
    member_read(m,&sample->last);
#endif
#ifdef HI3372_MEMBER_AUTH
    if(first_sdu)first_queue_record(head,first_queue_level(m));
#endif
#ifdef HI3372_CCM_SELECTOR
    ccm_fields(&ccm.points[p-install_check.samples].last,m);
#endif
    p->after=BMIC_U32(m+92);
    if(!install_owner(m,g))return 4;
    if(p->before!=p->after || relation==CHECK_UNREADABLE)return 5;
    p->relation=(uint8_t)relation;
    return 0;
}

/* AS task is the sole writer. Do not mask interrupts during cross-core
 * reads. A failed bracket consumes the point, never triggering a retry. */
static __attribute__((noinline)) void sample_install(uint32_t gen,uint16_t conn,unsigned index)
{
    if(index>=CHECK_POINTS || osal_in_interrupt() || install_check.attempts!=index)return;
#ifdef HI3372_FT2_SYNC64
    if(first_stop_epoch)return;
#endif
    if(!index) {
        install_check.magic=0x31435349;
        install_check.version=1;
        install_check.size=sizeof(install_check);
        install_check.generation=gen;
        install_check.conn=conn;
        install_check.member=stats.member;
#ifdef HI3372_FT2_SED
        if(!first_stop_epoch) {
#ifdef HI3372_FT2_SYNC64
            ft2_sed.magic=0x32503246;
#else
            ft2_sed.magic=0x31503246;
#endif
            ft2_sed.generation=gen;
            ft2_sed.conn=conn;
            ft2_sed.member=stats.member;
            ft2_sed.set=proof.set;
        }
#endif
    }
    install_point *p=&install_check.samples[install_check.attempts++];
    p->accepted=stats.accepted;
    p->begin=hi3372_media_now_us();
    if(!current(gen,conn) || install_check.generation!=gen || conn!=1 ||
       install_check.conn!=conn || install_check.member!=0xa2 || stats.member!=0xa2 ||
       proof.set!=8 || proof.slot || proof.member!=stats.member || stats.streaming!=BOTH)p->reason=6;
    else p->reason=(uint8_t)install_snapshot(p);
    if(!current(gen,conn))p->reason=7;
    p->end=hi3372_media_now_us();
    if(!p->begin || p->end<p->begin)p->reason=8;
    if(p->reason) {
        p->relation=0;
        ++install_check.invalid;
    } else p->valid=1;
#ifdef HI3372_FT2_SED
    const ft2_sed_point *phy=&ft2_sed.points[index];
    if(!first_stop_epoch && p->valid && (ft2_sed.began&ft2_sed.ended&(1u<<index)) &&
       ft2_sed.generation==gen && ft2_sed.conn==conn && ft2_sed.member==stats.member && ft2_sed.set==proof.set &&
       !memcmp(phy->first,phy->last,sizeof(phy->first)))ft2_sed.stable|=1u<<index;
#endif
#ifdef HI3372_CCM_SELECTOR
    ccm_install(index,p);
#endif
}

#ifdef HI3372_MEMBER_HISTORY
/* Optional task-only companion. The observer never decides timing or
 * delivery. +232 is a cursor, not a publication flag. Retain both reads
 * without chasing any pointer or reading an active RX descriptor. */
enum { HISTORY_POINTS=44, HISTORY_GAP_US=80000 };
typedef struct {
    uint32_t event,cursor;
    member_counters counts;
    uint16_t status[16];
} history_read;
typedef struct {
    uint64_t begin,end;
    uint32_t accepted,valid;
    history_read first,last;
} history_point;
#endif

#if defined(HI3372_RESTART_QUEUE) && (HI3372_RESTART_QUEUE != 1 || HI3372_MEDIA_RESTART != 1 || \
    HI3372_CHECK_GROUP_INSTALL != 1 || HI3372_MEMBER_CLOCK != 1 || defined(HI3372_MEMBER_HISTORY))
#error "RQ01 requires the retained clock profile without single-window history"
#endif

#if defined(HI3372_MEMBER_QUEUE) || defined(HI3372_RESTART_QUEUE)
/* MQ01 extends the same parked record. Never follow a queue pointer,
 * touch a PD, or interpret +178 as publication or acknowledgement. */
enum { QUEUE_POINTS=8, QUEUE_TAG=0x3130514d };
typedef struct {
    uint16_t heads;
    uint8_t depth,stage,group_seen,member_seen,bn,within;
    uint32_t base,offset,psn,target;
} queue_read;

static __attribute__((noinline)) void queue_fields(uint32_t m,uint32_t g,uint32_t accepted,queue_read *r)
{
    r->heads=BMIC_U16(m+178);
    r->depth=BMIC_U8(m+369);
    r->group_seen=BMIC_U8(g+71);
    r->member_seen=BMIC_U8(m+354);
    r->stage=1;
    if(!accepted || r->group_seen!=1 || r->member_seen!=1)return;
    r->bn=BMIC_U8(g+21);
    r->within=BMIC_U8(m+370);
    r->stage=2;
    if(r->bn!=1 || r->within!=1)return;
    r->base=BMIC_U32(g+92);
    r->offset=BMIC_U32(m+40);
    r->psn=BMIC_U32(g+96);
    r->target=BMIC_U32(m+376);
    r->stage=3;
}
#endif

#ifdef HI3372_RESTART_QUEUE
/* RQ01 is independent of the four installation points. The AS task takes
 * one bounded idle opportunity per position, even if it cannot use it. */
typedef struct {
    uint32_t event;
    member_counters counts;
    queue_read queue;
} restart_read;
typedef struct {
    uint64_t begin,end,due;
    uint32_t generation,stop_epoch,accepted,valid;
    restart_read first,last;
} restart_point;
static struct {
    uint32_t magic,size;
    restart_point window[2][2];
} restart_queue __asm__("hi3372_restart_queue") __attribute__((used));
_Static_assert(sizeof(restart_read)==60 && sizeof(restart_queue)==648,"RQ01 ABI");

static __attribute__((noinline)) void restart_idle(uint32_t gen,uint16_t conn,uint64_t now,uint64_t due)
{
    uint32_t n=stats.accepted;
    if(n!=1 && n!=9)return;
    restart_point *p=&restart_queue.window[first_stop_epoch!=0][n==9];
    if(p->accepted || osal_in_interrupt())return;
    restart_queue.magic=0x31305152;
    restart_queue.size=sizeof(restart_queue);
    p->accepted=n;
    p->generation=gen;
    p->stop_epoch=first_stop_epoch;
    p->due=due;
    if(!now || due<2000 || now>due-2000)return;
    p->begin=hi3372_media_now_us();
    if(p->begin<now || p->begin>due-2000 || !current(gen,conn) ||
       !gen || install_check.generation!=gen || conn!=1 || install_check.conn!=conn ||
       install_check.member!=0xa2 || proof.set!=8 || proof.slot ||
       proof.member!=0xa2 || stats.member!=0xa2 || stats.streaming!=BOTH)return;
    uint32_t m=BMIC_U32(0xfe74),g=BMIC_U32(0x10314);
    if(!install_owner(m,g))return;
    p->first.event=BMIC_U32(m+92);
    queue_fields(m,g,n,&p->first.queue);
    member_read(m,&p->first.counts);
    if(!install_owner(m,g))return;
    member_read(m,&p->last.counts);
    queue_fields(m,g,n,&p->last.queue);
    p->last.event=BMIC_U32(m+92);
    if(!install_owner(m,g) || !current(gen,conn))return;
    /* +196/+198 reset at +148. +92 remains absolute. Both use the 80-tick
     * event grid. Keep the first-window origin, never guess the reset group. */
    const member_counters *c=&p->first.counts;
    const uint16_t *e=c->events;
    uint32_t phase=(c->window+80u*e[1]-c->scheduled)&0x3fffffffu;
    /* 0x3d990 clears the old START before 0x3d9c2 counts that END. */
    uint32_t reset=e[1]<p->first.event;
    bool stable=p->first.queue.stage==3 && !memcmp(&p->first,&p->last,sizeof(p->first)) &&
        (e[1]==p->first.event || (p->stop_epoch && reset && e[1])) &&
        phase<80 && e[0]+reset-e[1]<=1 && p->first.queue.heads<=e[0];
    p->end=hi3372_media_now_us();
    p->valid=stable && p->end>p->begin && p->end-p->begin<2000 && p->end<due;
}

#ifdef HI3372_RESTART_SLOTS
/* One protected G, two 300-frame bursts, BN=1. No group/PSN rollover in
 * this bounded experiment. The installed group, keys and counters stay live.
 * Never use a parked RQ01 sample to authorize or schedule a packet. */
static struct {
    uint32_t magic;
    uint16_t status,origin;
    uint64_t begin,end;
    uint32_t generation,member,event,scheduled,window,base,offset,psn,target;
    uint16_t starts,ends;
} slots __asm__("hi3372_restart_slots") __attribute__((used));
_Static_assert(sizeof(slots)==64 && FRAMES==300 && PERIOD_US==10000,"RS01 profile");

static uint16_t next_slots(const restart_read *r,uint64_t gap)
{
    const member_counters *c=&r->counts;
    const queue_read *q=&r->queue;
    const uint16_t *e=c->events;
    if(q->stage!=3 || q->psn || q->base<q->offset || q->base>=0x40000000u ||
       c->route || c->insert_failed || e[2] || e[3] || e[4] || q->heads>e[0] ||
       r->event>=0x40000000u || c->scheduled>=0x40000000u || c->window>=0x40000000u ||
       e[1]>r->event || ((c->window+80u*e[1]-c->scheduled)&0x3fffffffu)>=80)return 0;
    /* The first END after a statistics reset belongs to the preceding
     * START. Do not advance twice when START is visible but END is not. */
    unsigned reset=e[1]<r->event;
    if(e[1]<reset)return 0;
    unsigned paired=e[1]-reset;
    if(e[0]-paired>1 || (unsigned)c->rx[1]+c->rx[3]+c->rx[4]!=paired)return 0;
    uint32_t anchor=q->base-q->offset;
    uint32_t unseen=r->event+(e[0]-paired);
    if(q->target!=anchor+FRAMES-1 || unseen<anchor)return 0;
    uint32_t elapsed=unseen-anchor;
    /* Cross-check against this task's two absolute source origins. Allow
     * one edge at each bracket, never turn the local clock into the anchor. */
    uint64_t nominal=(uint64_t)elapsed*PERIOD_US;
    if(elapsed<FRAMES-1 || elapsed>=UINT16_MAX-FRAMES ||
       (gap>nominal ? gap-nominal : nominal-gap)>=2*PERIOD_US)return 0;
    return (uint16_t)(elapsed+1);  /* Leave the first unseen START unused. */
}

#ifdef HI3372_RESTART_EDGE
#if !defined(HI3372_FIRST_PHASE) && !defined(HI3372_INSTALL_FIXTURE)
#error "RS02 requires PH01"
#endif
/* Single writer: AS, after slots.magic excludes re-entry. Keep both raw
 * pairs, even for an unbound session. No addresses or security state. */
static struct {
    uint32_t magic;
    uint8_t attempts,reason[2],reserved;
    restart_read reads[4];
} restart_probe __asm__("hi3372_restart_probe") __attribute__((used,aligned(8)));
_Static_assert(sizeof(restart_probe)==248 &&
               __builtin_offsetof(restart_read,counts.events[0])==22,"RS02 ABI");

static bool restart_start_only(const restart_read *a,const restart_read *b,uint64_t gap)
{
    const unsigned off=__builtin_offsetof(restart_read,counts.events[0]);
    const uint8_t *x=(const uint8_t *)a,*y=(const uint8_t *)b;
    if(b->counts.events[0]!=a->counts.events[0]+1u || memcmp(x,y,off) ||
       memcmp(x+off+2,y+off+2,sizeof(*a)-off-2))return false;
    unsigned n=next_slots(a,gap);
    return n && next_slots(b,gap)==n+1;
}
#endif

/* Read in opposite orders, with the live owner checked at all three
 * boundaries. A stable sample alone never authorizes a binding. */
static __attribute__((always_inline)) inline unsigned restart_pair(
    restart_read *a,uint32_t m,uint32_t g,uint32_t gen,uint16_t conn)
{
    restart_read *b=a+1;
    if(!install_owner(m,g))return 2;
    a->event=BMIC_U32(m+92);
    queue_fields(m,g,first_stats.accepted,&a->queue);
    member_read(m,&a->counts);
    if(!install_owner(m,g))return 3;
    member_read(m,&b->counts);
    queue_fields(m,g,first_stats.accepted,&b->queue);
    b->event=BMIC_U32(m+92);
    slots.event=a->event;slots.scheduled=a->counts.scheduled;slots.window=a->counts.window;
    slots.base=a->queue.base;slots.offset=a->queue.offset;slots.psn=a->queue.psn;slots.target=a->queue.target;
    slots.starts=a->counts.events[0];slots.ends=a->counts.events[1];
    if(!install_owner(m,g))return 4;
    if(!current(gen,conn))return 5;
    return memcmp(a,b,sizeof(*a)) ? 6 : 1;
}

static __attribute__((noinline)) bool bind_restart_slots(uint32_t gen,uint16_t conn,
                                                        uint64_t base,uint16_t *origin)
{
    if(osal_in_interrupt() || slots.magic)return false;
    slots.magic=0x31305352;slots.status=2;
    slots.begin=hi3372_media_now_us();
    slots.generation=gen;slots.member=stats.member;
    if(!gen || conn!=1 || !current(gen,conn) || proof.set!=8 || proof.slot ||
       proof.member!=0xa2 || stats.member!=proof.member || first_stats.member!=stats.member ||
       stats.generation!=gen || stats.conn!=conn || stats.streaming!=BOTH ||
       stats.generated || stats.accepted || first_stop_epoch!=3 || !first_stats.stopped ||
       first_stats.generation!=gen || first_stats.conn!=conn || first_stats.accepted!=FRAMES ||
       !first_stats.source_begin || base<=first_stats.source_begin || !lead.opened ||
       base!=lead.due || slots.begin<lead.observed || base>UINT64_MAX-PERIOD_US)return false;
    slots.status=3;
    uint32_t m=BMIC_U32(0xfe74),g=BMIC_U32(0x10314);
    uint64_t gap=base-first_stats.source_begin;
#ifdef HI3372_RESTART_EDGE
    restart_probe.magic=0x32305352;
    restart_read *a=restart_probe.reads;
    for(unsigned i=0;;i++,a+=2) {
        restart_probe.attempts=i+1;
        unsigned reason=restart_pair(a,m,g,gen,conn);
        restart_probe.reason[i]=reason;
        if(reason==1) {
            if(i && memcmp(a-1,a,sizeof(*a)))return false;
            break;
        }
        if(i || reason!=6 || !restart_start_only(a,a+1,gap))return false;
        restart_probe.reason[0]=7;
    }
#else
    restart_read pair[2]={0},*a=pair;
    if(restart_pair(a,m,g,gen,conn)!=1)return false;
#endif
    slots.status=4;
    uint16_t psn=next_slots(a,gap);
    if(!psn)return false;
    slots.status=5;
    slots.end=hi3372_media_now_us();
    if(slots.end<=slots.begin || slots.end-slots.begin>=2000 || slots.end>=base+PERIOD_US)return false;
    slots.status=6;
    unsigned key=osal_irq_lock();
    bool bound=media_live_locked(gen,conn) &&
        hi3372_peer_media_slots_locked(gen,conn,proof.member,psn);
    if(bound) {
        slots.origin=psn;
        *origin=psn;
        slots.status=1;
    }
    osal_irq_restore(key);
    return bound;
}
#endif
#endif

#ifdef HI3372_MEMBER_HISTORY
#ifdef HI3372_MEMBER_AUTH
/* Only the fixed conn=1 profile is eligible. The CM owner writes the
 * generation and three indication fields. AS alone writes first_queue. */
typedef struct {
    uint32_t generation;
    uint8_t crypto_algo,integr_chk_ind,state,first_queue;
} member_auth;
#endif
static struct {
    uint32_t generation,used;
    history_point points[HISTORY_POINTS];
#ifdef HI3372_MEMBER_QUEUE
    uint32_t queue_tag,queue_generation;
    queue_read queue[QUEUE_POINTS][2];
#endif
#ifdef HI3372_MEMBER_AUTH
    member_auth auth;
#endif
} history __asm__("hi3372_member_history") __attribute__((used));
#ifdef HI3372_MEMBER_QUEUE
_Static_assert(sizeof(history_point)==168 && sizeof(queue_read)==24 &&
               __builtin_offsetof(__typeof__(history),queue_tag)==7400 &&
               __builtin_offsetof(__typeof__(history),queue)+sizeof(history.queue)==7792,"member queue ABI");
#ifdef HI3372_MEMBER_AUTH
_Static_assert(__builtin_offsetof(__typeof__(history),auth)==7792 && sizeof(history)==7800,"member auth ABI");
/* One attempt per boot. 0 absent, 0x11 v1 observed, 0x12 v1 ambiguous.
 * Duplicate, stale or invalid notification poisons only this diagnostic. */
void hi3372_member_auth_locked(uint32_t gen,uint16_t conn,uint8_t algo,uint8_t mode)
{
    member_auth *a=&history.auth;
    bool valid=!a->state && algo && gen && conn==1;
    a->generation=valid?gen:0;
    a->crypto_algo=valid?algo:0;
    a->integr_chk_ind=valid?mode:0;
    a->state=valid?0x11:0x12;
}
static void first_queue_record(unsigned first,unsigned last)
{
    history.auth.first_queue=(uint8_t)(first|(last<<4));
}
#else
_Static_assert(sizeof(history)==7792,"member queue extent");
#endif
#else
_Static_assert(sizeof(history_point)==168 && sizeof(history)==7400,"member history ABI");
#endif

static __attribute__((noinline)) void history_fields(uint32_t m,history_read *r)
{
    member_read(m,&r->counts);
    r->cursor=BMIC_U8(m+232);
    for(unsigned i=0;i<16;i++)r->status[i]=BMIC_U16(m+234+2*i);
}

#ifdef HI3372_CCM_SELECTOR
/* Idle slots only, on existing task turns between history points.
 * A missed phase stays absent. Never loop, delay, catch up or retry. */
static __attribute__((noinline)) void ccm_idle(uint32_t gen,uint16_t conn,uint64_t now,
    uint64_t due,uint32_t m,uint32_t g)
{
    if(due<now || due-now<2000 || ccm.generation!=gen || ccm.conn!=conn || conn!=1 ||
       ccm.member!=0xa2 || history.generation!=gen)return;
    unsigned i;
    if(stats.accepted==1)i=due-now>5000?4:5;
    else if(stats.accepted==2)i=6;
    else if(stats.accepted==32)i=7;
    else return;
    if((ccm.attempt_mask&(1u<<i)) || !install_check.samples[i==7?3:2].valid || osal_in_interrupt())return;
    ccm.attempt_mask|=1u<<i;
    ccm_point *p=&ccm.points[i];
    p->accepted=stats.accepted;
    p->begin=hi3372_media_now_us();
    unsigned issue=0;
    if(p->begin<now || p->begin>due-2000 || (i==4 && due-p->begin<=5000))issue=4;
    else if(!current(gen,conn) || stats.member!=0xa2 || proof.set!=8 || proof.slot ||
            proof.member!=stats.member || stats.streaming!=BOTH)issue=2;
    else if(!install_owner(m,g))issue=3;
    else {
        p->first.event=BMIC_U32(m+92);
        ccm_fields(&p->first,m);
        if(!install_owner(m,g))issue=3;
        else {
            ccm_fields(&p->last,m);
            p->last.event=BMIC_U32(m+92);
            if(!install_owner(m,g))issue=3;
            else if(!current(gen,conn))issue=2;
        }
    }
    p->end=hi3372_media_now_us();
    if(!issue && (!p->begin || p->end<p->begin || p->end>=due))issue=4;
    ccm_finish(i,issue);
}
#endif

#ifdef HI3372_MEMBER_EVENTS
/* EO01 brackets only public counters and queue indices. Reuse the original
 * owner and idle turns, without perturbing the 80 ms history schedule. */
typedef struct { uint16_t heads; uint8_t depth,reserved; } early_queue;
typedef struct { history_point sample; early_queue first,last; } early_point;
static struct {
    uint32_t magic,version,size,generation,conn,member,attempted,invalid;
    early_point points[8];
} early __asm__("hi3372_early_owner") __attribute__((used));
_Static_assert(sizeof(early)==1440 && sizeof(early_point)==176,"EO01 ABI");

static __attribute__((noinline)) void early_idle(uint32_t gen,uint16_t conn,uint64_t now,
    uint64_t due,uint32_t m,uint32_t g)
{
    if(due<now || due-now<5000 || stats.generated!=stats.accepted ||
       history.generation!=gen || !history.points[0].valid || conn!=1)return;
    unsigned i;
    if(!stats.accepted) {
        uint64_t elapsed=now-history.points[0].begin;
        if(elapsed<20000 || elapsed>=75000 || (uint32_t)elapsed%10000>=5000)return;
        i=(uint32_t)elapsed/10000-2;
    } else if(stats.accepted==3 || stats.accepted==4)i=stats.accepted+3;
    else return;
    unsigned bit=1u<<i;
    if((early.attempted&bit) || osal_in_interrupt())return;
    if(!early.attempted) {
        early.magic=0x31304f45;
        early.version=1;
        early.size=sizeof(early);
        early.generation=gen;
        early.conn=conn;
        early.member=stats.member;
    }
    early.attempted|=bit;
    early_point *r=&early.points[i];
    history_point *p=&r->sample;
    p->begin=hi3372_media_now_us();
    p->accepted=stats.accepted;
    if(p->begin>=now && p->begin<=due-2000 &&
       (i>=6 || p->begin-history.points[0].begin<(i+2)*10000u+5000u) &&
       current(gen,conn) && install_check.generation==gen && install_check.conn==conn &&
       install_check.member==0xa2 && stats.member==0xa2 && proof.set==8 && !proof.slot &&
       proof.member==stats.member && stats.streaming==BOTH && install_owner(m,g)) {
        p->first.event=BMIC_U32(m+92);
        r->first.heads=BMIC_U16(m+178);
        r->first.depth=BMIC_U8(m+369);
        history_fields(m,&p->first);
        if(install_owner(m,g)) {
            history_fields(m,&p->last);
            r->last.heads=BMIC_U16(m+178);
            r->last.depth=BMIC_U8(m+369);
            p->last.event=BMIC_U32(m+92);
            p->valid=install_owner(m,g) && current(gen,conn);
        }
    }
    p->end=hi3372_media_now_us();
    if(!p->valid || p->end<p->begin || p->end>due-2000) {
        p->valid=0;
        early.invalid|=bit;
    }
}
#endif

/* Fixed-gap attempts in natural idle time. A missed or invalid point never
 * triggers a catch-up or an extra operation on the connection. */
static __attribute__((noinline)) void history_poll(uint32_t gen,uint16_t conn,uint64_t now,uint64_t due)
{
    static uint32_t owner,group;
    unsigned n=history.used;
#ifdef HI3372_MEMBER_EVENTS
    if((!stats.accepted || stats.accepted==3 || stats.accepted==4) && n && n<HISTORY_POINTS &&
       history.points[n-1].begin && now>=history.points[n-1].begin &&
       now-history.points[n-1].begin<HISTORY_GAP_US)early_idle(gen,conn,now,due,owner,group);
#endif
#ifdef HI3372_CCM_SELECTOR
    if((stats.accepted==1 || stats.accepted==2 || stats.accepted==32) && n && n<HISTORY_POINTS &&
       history.points[n-1].begin && now>=history.points[n-1].begin &&
       now-history.points[n-1].begin<HISTORY_GAP_US)ccm_idle(gen,conn,now,due,owner,group);
#endif
    if(n>=HISTORY_POINTS || !now || (n && (!history.points[n-1].begin || now<history.points[n-1].begin ||
       now-history.points[n-1].begin<HISTORY_GAP_US)) || osal_in_interrupt())return;
    if(due<now || due-now<2000)return;
    history_point *p=&history.points[history.used++];
    p->accepted=stats.accepted;
    p->begin=hi3372_media_now_us();
    if(p->begin<now || p->begin>due-2000)return;
    if(!current(gen,conn) || install_check.generation!=gen || conn!=1 ||
       install_check.conn!=conn || install_check.member!=0xa2 || stats.member!=0xa2 ||
       proof.set!=8 || proof.slot || proof.member!=stats.member || stats.streaming!=BOTH)return;
    uint32_t m=BMIC_U32(0xfe74),g=BMIC_U32(0x10314);
    if(!install_owner(m,g))return;
    if(!history.generation) { history.generation=gen;owner=m;group=g; }
    if(history.generation!=gen || m!=owner || g!=group)return;
    p->first.event=BMIC_U32(m+92);
#ifdef HI3372_MEMBER_QUEUE
    if(n<QUEUE_POINTS) {
        history.queue_tag=QUEUE_TAG;
        history.queue_generation=gen;
        queue_fields(m,g,p->accepted,&history.queue[n][0]);
    }
#endif
    history_fields(m,&p->first);
    if(!install_owner(m,g))return;
    history_fields(m,&p->last);
#ifdef HI3372_MEMBER_QUEUE
    if(n<QUEUE_POINTS)queue_fields(m,g,p->accepted,&history.queue[n][1]);
#endif
    p->last.event=BMIC_U32(m+92);
    p->valid=install_owner(m,g) && current(gen,conn);
    p->end=hi3372_media_now_us();
}
#endif
#endif
