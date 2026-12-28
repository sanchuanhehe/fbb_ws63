/* Public-counter fixture using the real G source task, sink and PCM validation.
 * All Controller reads, SSAP, paths, transport and time are simulated. */
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define HI3372_PEER_CONTROL 1
#define HI3372_NATIVE_MEDIA 1
#define HI3372_RX_LEAD 1
#define HI3372_MEDIA_RESTART 1
#define HI3372_MEMBER_CLOCK 1
#define HI3372_CHECK_GROUP_INSTALL 1
#define HI3372_RESTART_QUEUE 1
#define HI3372_RESTART_SLOTS 1
#define HI3372_FT2_SED 1
#define HI3372_FT2_SYNC64 1
#define HI3372_FIRST_PHASE 1
#define HI3372_INSTALL_FIXTURE 1
#define HI3372_PEER_MEDIA_RATE_H
typedef struct { uint32_t magic,hz,finished; } hi3372_rate_read;
static hi3372_rate_read published_rate(void) {return (hi3372_rate_read){0};}
enum {MEMBER=0x12000,GROUP=0x14000};
static uint16_t parent[38],child[101];
#define PARENT_SED parent
#define CHILD_SED child
static unsigned observed(unsigned,unsigned);
#define BMIC_U32(a) observed((a),4)
#define BMIC_U16(a) observed((a),2)
#define BMIC_U8(a) observed((a),1)
static unsigned irq;
static unsigned osal_irq_lock(void) {assert(!irq);return ++irq;}
static void osal_irq_restore(unsigned k) {assert(k==1 && irq);irq=0;}
static int osal_in_interrupt(void) {return 0;}
static unsigned long osal_msleep(unsigned);
#include "peer_local_audio.c"

enum scenario {
    NORMAL, TORN, ONLY_END, ENDED, ACTIVE_TWICE, TWO_STARTS, BACK, WRONG_SLOT, WINDOW_RESET,
    BAD_END, BAD_HEAD, DEPTH, BAD_200, BAD_204, INSERT, LOST, LONG_READ, MAX_READ,
    EDGE_AT, EDGE_LATE, TOO_LONG, NO_EDGE, BAD_QUEUE, LATE_PRE, FIRST_RX
};
static enum scenario scenario;
static uint64_t tick;
static unsigned sleeps,reads,tx_count,binds,committed,rx_at,clock_step;
static hi3372_pcm_offer offer;

uint64_t hi3372_media_now_us(void) { return ++tick; }
bool hi3372_control_authorized_locked(uint32_t g,uint16_t c)
{assert(irq);return g==9 && c==1 && !(scenario==LOST && sleeps);}
bool hi3372_peer_media_live_locked(uint32_t g,uint16_t c,uint8_t set,uint8_t slot,uint16_t m)
{return hi3372_control_authorized_locked(g,c) && set==8 && !slot && m==0xa2;}
bool hi3372_peer_media_slots_locked(uint32_t g,uint16_t c,uint16_t m,uint16_t base)
{
    assert(irq && g==9 && c==1 && m==0xa2 && base==360 && !binds);
    ++binds;
    return true;
}
static unsigned observed(unsigned a,unsigned width)
{
    assert(!irq);
    bool prep=!lead.magic;
    unsigned poll=phase1.attempts;
    unsigned event=10,start=10;
    if(prep) {
        if(scenario==ACTIVE_TWICE || scenario==ONLY_END)start=11;
        if(poll>=2) {
            start=11;
            if(scenario==NO_EDGE || scenario==TOO_LONG)start=10;
            if(scenario==ONLY_END || scenario==ENDED || scenario==ACTIVE_TWICE)event=11;
            if(scenario==ACTIVE_TWICE || scenario==TWO_STARTS)start=12;
            if(scenario==TWO_STARTS)event=12;
            if(scenario==BACK)start=event=9;
        }
    } else {
        event=first_stop_epoch?410:51;
        if(stats.source_begin)event+=stats.accepted;
        start=event;
    }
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
    case GROUP+108:return MEMBER;
    case MEMBER+92:
        assert(width==4);
        ++reads;
        if(prep && poll==1 && !clock_step++) {
            if(scenario==LONG_READ)tick+=1999;
            if(scenario==MAX_READ)tick+=1998;
        }
        if(!prep && scenario==LATE_PRE && stats.generated==1 && !stats.accepted && !phase1.points[0].submit)
            tick=stats.source_begin+PERIOD_US-1;
        return event;
    case MEMBER+124:return 48000+80*event+(prep && poll>=2 && scenario==WRONG_SLOT);
    case MEMBER+148:return 48014+(prep && poll>=2 && scenario==WINDOW_RESET);
    case MEMBER+196:
        assert(width==4);
        if(prep && poll==2 && scenario==TORN && !(reads&1))start--;
        return ((event+(prep && scenario==BAD_END))<<16)|start;
    case MEMBER+200:return scenario==BAD_200;
    case MEMBER+204:return scenario==BAD_204;
    case MEMBER+426:return scenario==INSERT;
    case MEMBER+178:assert(width==2);return prep?scenario==BAD_HEAD:stats.accepted;
    case MEMBER+369:assert(width==1);return prep?scenario==DEPTH:stats.accepted!=0;
    case MEMBER+152:return event<<16;
    case MEMBER+156:case MEMBER+160:case MEMBER+422:case MEMBER+428:case 0x10c01:return 0;
    case GROUP+44:return event;
    case GROUP+71:case MEMBER+354:case GROUP+21:case MEMBER+370:return 1;
    case GROUP+92:return 51;
    case MEMBER+40:case GROUP+96:return 0;
    case MEMBER+376:
        if(scenario==BAD_QUEUE && !(reads&1))return 999;
        if(first_stop_epoch && !stats.accepted)return 350;
        return (first_stop_epoch?410:50)+stats.accepted;
    default:assert(!"unexpected controller field");return 0;
    }
}
static unsigned long osal_msleep(unsigned ms)
{
    assert(!irq && ms==1);
    if(!lead.magic) {
        assert(!first_stop_epoch && stats.bound && stats.reply && stats.streaming==BOTH);
        ++sleeps;
        if(scenario==EDGE_AT || scenario==EDGE_LATE) {
            tick=phase1.old.begin+PHASE_PROBE_US-3+(scenario==EDGE_LATE);
            return 0;
        }
        if(scenario==TOO_LONG)tick=phase1.entered+PHASE_LIMIT_US;
        if(scenario==FIRST_RX && !rx_at) {
            assert(committed && offer && !stats.generated && !endpoint.due);
            uint8_t pcm[PCM_SIZE];
            assert(audio_pcm_generate_frame(&session.owner.ap[1].format,AUDIO_PCM_RAMP,0,
                   0x8002,pcm,sizeof pcm)==AUDIO_OK);
            rx_at=(unsigned)tick+1;
            assert(offer(9,13,pcm,sizeof pcm));
            assert(stats.first_callback==rx_at && endpoint.due==rx_at+60000);
        }
    }
    tick+=1000;
    return 0;
}
static void init(enum scenario s)
{
    scenario=s;tick=100000;sleeps=reads=tx_count=committed=rx_at=clock_step=binds=0;
    memset(&phase1,0,sizeof phase1);
    memset(&stats,0,sizeof stats);
    memset(&lead,0,sizeof lead);
    memset(&endpoint,0,sizeof endpoint);
    memset(&restart_queue,0,sizeof restart_queue);
    memset(&install_check,0,sizeof install_check);
    memset(&slots,0,sizeof slots);
    memset(&first_stats,0,sizeof first_stats);
    first_stop_epoch=0;
    proof=(local_record){.generation=9,.conn=1,.member=0xa2,.set=8,.method=27,.associated=BOTH};
    stats.generation=9;stats.conn=1;stats.member=0xa2;
    stats.linked=stats.bound=stats.reply=1;stats.streaming=BOTH;
    session.owner.ap[0].format=session.owner.ap[1].format=audio_pcm_16k(PERIOD_US);
}
static void edge_test(enum scenario s,bool expected)
{
    init(s);
    uint64_t base=tick;
    assert(first_phase_origin(9,1,&base)==expected);
    assert(phase1.entered==100000 && phase1.attempts<=16 && !irq);
    if(expected) {
        assert(phase1.status==5 && base==phase1.next.end && base-phase1.entered<=PHASE_LIMIT_US);
        assert(phase1.next.value.starts==phase1.old.value.starts+1);
        assert(phase1.next.end-phase1.old.begin<=PHASE_PROBE_US);
        if(s==TORN)assert(phase1.skips==1 && phase1.attempts==3);
        if(s==MAX_READ)assert(phase1.old.end-phase1.old.begin==1999);
        if(s==EDGE_AT)assert(phase1.next.end-phase1.old.begin==PHASE_PROBE_US);
    } else assert(base==100000 && phase1.status!=5);
    unsigned taken=reads;
    assert(!first_phase_origin(9,1,&base) && reads==taken);
}
static void edges(void)
{
    for(enum scenario s=NORMAL;s<=NO_EDGE;++s)
        edge_test(s,s==NORMAL || s==TORN || s==ENDED || s==ACTIVE_TWICE || s==MAX_READ || s==EDGE_AT);
    init(NORMAL);
    uint64_t base=tick;
    first_stop_epoch=3;
    assert(!first_phase_origin(9,1,&base) && !phase1.magic && !reads);
    puts("PH01 synthetic START, timing and ownership checks passed");
}

/* Model only the non-PCM dependencies at the normal task entry. */
static struct hi3372_pcm_path paths[2];
const struct hi3372_pcm_path *hi3372_peer_iso_borrow(uint32_t g,uint16_t c,uint8_t set,
    uint8_t slot,uint16_t m,enum hi3372_pcm_direction d)
{
    assert(g==9 && c==1 && set==8 && !slot && m==0xa2 && d<=HI3372_PCM_RX);
    return &paths[d];
}
bool hi3372_control_media_take(uint32_t g,uint16_t c,hi3372_media_request *r)
{
    assert(g==9 && c==1);
    *r=(hi3372_media_request){.method=27,.length=3,.body={AUDIO_AS_START,1,LOCAL_SINK}};
    return true;
}
uint8_t audio_as_owner_method(audio_as_owner *o,uint32_t g,uint16_t h,int cmd,
    const uint8_t *p,uint16_t n,uint8_t *out,uint16_t *len)
{
    assert(o==&session.owner && g==9 && h==27 && !cmd && n==3 && *len>=4);
    memset(out,0,*len);memcpy(out,p,3);*len=4;return 0;
}
audio_result audio_as_owner_channel_take(audio_as_owner *o,uint32_t g,audio_as_channel_request *r)
{assert(o==&session.owner && g==9);r->epoch=first_stop_epoch?4:2;return AUDIO_OK;}
audio_result audio_as_owner_channel_finish(audio_as_owner *o,uint32_t g,uint32_t epoch,audio_result rc)
{
    assert(o==&session.owner && g==9 && epoch==(first_stop_epoch?4u:2u) && rc==AUDIO_OK);
    o->streaming=BOTH;return AUDIO_OK;
}
bool hi3372_control_media_finish(const hi3372_media_request *r,bool ok)
{assert(r->method==27 && ok && offer);return true;}
audio_result hi3372_pcm_media_sink_start(const hi3372_pcm_config_route *r,uint32_t g,uint32_t e,
    bool ok,const struct hi3372_pcm_path *p,hi3372_pcm_offer fn)
{
    assert(r->member==0xa2 && g==9 && e==(first_stop_epoch?4u:2u) && ok && p==&paths[HI3372_PCM_RX]);
    offer=fn;return AUDIO_OK;
}
audio_result hi3372_pcm_media_sink_restart(const hi3372_pcm_config_route *r,uint32_t g,uint32_t e,
    uint32_t stop,bool ok,const struct hi3372_pcm_path *p,hi3372_pcm_offer fn)
{
    assert(stop==3);return hi3372_pcm_media_sink_start(r,g,e,ok,p,fn);
}
bool hi3372_pcm_sdu_commit_start_locked(uint32_t g,uint16_t m,bool ok,uint32_t *before)
{assert(irq && g==9 && m==0xa2 && ok && !*before);++committed;return true;}
struct hi3372_pcm_tx_receipt hi3372_pcm_media_submit(const hi3372_pcm_config_route *r,
    uint32_t g,bool ok,const struct hi3372_pcm_path *p,uint16_t psn,const uint8_t *pcm,uint16_t n)
{
    unsigned i=stats.generated-1;
    uint32_t actual;
    assert(!irq && r->member==0xa2 && g==9 && ok && p==&paths[HI3372_PCM_TX] && n==PCM_SIZE);
    assert(audio_pcm_ramp_identify(&session.owner.ap[0].format,0x1001+WINDOW_OFFSET,
                                   pcm,n,&actual)==AUDIO_OK && i==actual);
    assert(lead.opened && stats.source_begin==lead.begin+400000 && psn==(first_stop_epoch?360:0)+i);
    assert((stats.last_generated-stats.source_begin)/PERIOD_US==i);
    assert(!(scenario==LATE_PRE && !i));
    ++tx_count;
    return (struct hi3372_pcm_tx_receipt){.admission=AUDIO_OK,.accepted=true};
}
static void start(void)
{
    stats.bound=stats.reply=stats.streaming=0;
    assert(hi3372_local_duplex(9,1));
    assert(!irq && lead.opened && lead.due==lead.begin+400000 && stats.generated==FRAMES);
}
static void windows(void)
{
    init(FIRST_RX);
    start();
    assert(committed==1 && lead.begin==phase1.next.end && stats.first_callback==rx_at && rx_at<lead.begin);
    assert(lead.valid==1 && lead.callbacks==1 && lead.consumed==1);
    assert(stats.valid==1 && stats.consumed==1 && !stats.late && !stats.invalid && !stats.full);
    assert(stats.sink[0]==1 && stats.dli[0]==13 && endpoint.due==rx_at+60000+FRAMES*PERIOD_US);
    assert(tx_count==300 && stats.accepted==300 && !stats.expired);
    const unsigned points[]={1,9,250,270,290};
    for(unsigned i=0;i<5;i++) {
        phase_point *p=&phase1.points[i];
        assert(p->n==points[i] && p->accepted && p->generated<p->submit && p->submit<p->returned &&
               p->returned<p->end && p->pre.valid && p->post.valid && p->pre.heads==p->n-1);
        assert(p->pre.target==p->post.target && p->post.heads==p->pre.heads);
        assert(p->post.group==p->post.event);
    }
    /* Simulate only the STOP boundary. The real second PSN binding uses the
     * new event 410, residual clock bracket and first anchor 51. */
    __typeof__(phase1) saved=phase1;
    first_stats=stats;first_stats.stopped=1;first_stop_epoch=3;
    tick=stats.source_begin+3200000;
    memset(&lead,0,sizeof lead);memset(&stats,0,sizeof stats);memset(&endpoint,0,sizeof endpoint);
    stats.linked=1;stats.generation=9;stats.conn=1;stats.member=0xa2;
    start();
    assert(committed==2 && tx_count==600 && stats.accepted==300 && !stats.expired);
    assert(slots.status==1 && slots.origin==360 && binds==1 && !memcmp(&saved,&phase1,sizeof saved));
    puts("PH01 simulated RX before lead, original 400 ms, 2 x 300 source and retained PSN binding passed");
}
int main(void)
{
    edges();
    windows();
    init(BAD_QUEUE);start();
    assert(!phase1.points[0].pre.valid && !phase1.points[0].post.valid && stats.accepted==300);
    init(LATE_PRE);start();
    assert(!phase1.points[0].accepted && !phase1.points[0].returned && stats.expired==1 && tx_count==299);
    puts("PH01 unstable queue and late submission cases passed");
    return 0;
}
