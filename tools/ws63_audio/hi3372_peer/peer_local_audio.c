/* FangGe G, one application task and one authenticated unicast set per boot.
 * The native SSAP task only reads a bounded published pair. It cannot drive
 * the application task's channel operations or observe a partial CONFIGURE. */
#include "peer_local_audio.h"
#include "peer_source_identity.h"
#include "peer_iso_group.h"
#include "audio_service_owner.h"
#include "audio_service_peer.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>

#if defined(HI3372_RESTART_SLOTS) && (HI3372_RESTART_SLOTS != 1 || HI3372_RESTART_QUEUE != 1)
#error "RS01 needs the pinned retained-member task and queue observations"
#endif
#if defined(HI3372_CCM_SELECTOR) && (HI3372_CCM_SELECTOR != 1 || HI3372_MEMBER_AUTH != 1 || HI3372_MEMBER_QUEUE != 1)
#error "CCM1 requires the authenticated G member queue"
#endif
#if defined(HI3372_MEMBER_QUEUE) && !defined(HI3372_MEMBER_HISTORY)
#error "Member queue requires the bounded member history profile"
#endif
#if defined(HI3372_MEMBER_HISTORY) && (!defined(HI3372_MEMBER_CLOCK) || !defined(HI3372_NATIVE_MEDIA) || \
    !defined(HI3372_CHECK_GROUP_INSTALL) || !defined(HI3372_RX_LEAD))
#error "Member history requires the authenticated MEMBER_CLOCK observer"
#endif

enum { LOCAL_SOURCE=1, LOCAL_SINK=2, BOTH=3, MAX_CALL=80 };
typedef struct {
    uint16_t size;
    uint8_t media,remote_ap,body[MAX_CALL];
} accepted_config;
typedef struct {
    uint32_t magic,version,size,generation,conn,accepted,published,associated,retired,failed;
    uint16_t method,ap[2],member;
    uint8_t local_media,peer_media,set,slot;
} local_record;
_Static_assert(sizeof(local_record)==52, "native local AP record");
static local_record proof __asm__("hi3372_local_audio_record") __attribute__((used));
static struct {
    accepted_config configs[2];
    audio_as_owner owner;
    audio_as_channel_request work;
    uint8_t snapshot[2][AUDIO_AS_PEER_VALUE_MAX];
    uint16_t length[2];
} session;

static bool parent_locked(uint32_t gen,uint16_t conn)
{
    return gen && gen==proof.generation && proof.conn==conn && !proof.retired &&
           hi3372_control_authorized_locked(gen,conn);
}

bool hi3372_local_ap_read_locked(uint32_t gen,uint16_t conn,uint8_t ap,uint8_t *out,uint16_t *length)
{
    if (!out || !length || !gen || ap<1 || ap>2 || !hi3372_control_authorized_locked(gen,conn))
        return false;
    if (proof.generation && (proof.generation!=gen || proof.conn!=conn))return false;
    if (!proof.published) {
        size_t n;
        if (audio_as_encode_unconfigured_ap(ap,ap,out,*length,&n)!=AUDIO_OK)return false;
        *length=(uint16_t)n;
        return true;
    }
    uint16_t n=session.length[ap-1];
    if (!n || n>*length || n>AUDIO_AS_PEER_VALUE_MAX)return false;
    memcpy(out,session.snapshot[ap-1],n);
    *length=n;
    return true;
}

bool hi3372_local_accept(uint32_t gen,uint16_t conn,uint8_t local_ap,uint8_t remote_ap,
    uint8_t media,const uint8_t *request,uint16_t length)
{
    if (osal_in_interrupt() || !gen || !remote_ap || !media || !request || length<6 || length>MAX_CALL ||
        (local_ap!=LOCAL_SOURCE && local_ap!=LOCAL_SINK) ||
        request[0]!=AUDIO_AS_CONFIGURE || request[1]!=1 || request[2]!=remote_ap ||
        (request[3]+256u*request[4])!=length-5u)return false;
    unsigned key=osal_irq_lock();
    if (!proof.generation && local_ap==LOCAL_SINK && hi3372_control_authorized_locked(gen,conn)) {
        proof.magic=0x4c414350;
        proof.version=1;
        proof.size=sizeof(proof);
        proof.generation=gen;
        proof.conn=conn;
    }
    bool valid=parent_locked(gen,conn) && !proof.failed &&
        (local_ap==LOCAL_SINK ? !proof.accepted :
            proof.accepted==LOCAL_SINK && session.configs[1].remote_ap!=remote_ap);
    osal_irq_restore(key);
    if (!valid)return false;
    accepted_config *c=&session.configs[local_ap-1];
    c->size=length;
    c->media=media;
    c->remote_ap=remote_ap;
    memcpy(c->body,request,length);
    /* Only the local target AP changes. Configuration bytes, source identity
     * and the negotiated set/slot stay exactly as accepted by the peer. */
    c->body[2]=local_ap;
    proof.accepted|=local_ap;
    return true;
}

static audio_result admit(void *user,const audio_as_channel_request *work)
{
    (void)user;
#ifdef HI3372_NATIVE_MEDIA
    if (work->generation==proof.generation && proof.associated==BOTH &&
        ((work->opcode==AUDIO_AS_START && work->mask==LOCAL_SINK) ||
         (work->opcode==AUDIO_AS_STOP && work->mask && work->mask<=BOTH)))return AUDIO_OK;
#endif
    if (work->generation!=proof.generation || work->mask!=BOTH ||
        (work->opcode!=AUDIO_AS_OPEN && work->opcode!=AUDIO_AS_RELEASE))return AUDIO_E_STATE;
    return AUDIO_OK;
}

/* Like WS63 channel_local, admission is local only. It cannot provide the
 * peer's SSAP result, member UP, path completion or release evidence. */
static bool local_method(const uint8_t *p,uint16_t n)
{
    uint8_t response[6];
    uint16_t size=sizeof(response);
    if (audio_as_owner_method(&session.owner,proof.generation,proof.method,0,p,n,response,&size) ||
        size!=2+2*p[1] || response[0]!=p[0] || response[1]!=p[1] ||
        response[2]!=p[2] || response[3])return false;
    return p[1]==1 || (response[4]==LOCAL_SINK && !response[5]);
}

bool hi3372_local_prepare(uint32_t gen,uint16_t conn,uint8_t local_media,uint8_t remote_media)
{
    if (osal_in_interrupt() || proof.accepted!=BOTH || proof.published || proof.failed ||
        session.configs[0].media!=local_media || session.configs[1].media!=remote_media)return false;
    unsigned key=osal_irq_lock();
    bool current=parent_locked(gen,conn) && hi3372_control_handles_locked(gen,conn,&proof.method,proof.ap);
    osal_irq_restore(key);
    if (!current || !hi3372_peer_iso_group_ids(gen,conn,&proof.set,&proof.slot))return false;
    audio_as_owner *owner=&session.owner;
    if (audio_as_owner_open(owner,gen,proof.method,320,local_media,remote_media)!=AUDIO_OK)return false;
    for (unsigned i=0;i<2;++i) {
        const accepted_config *c=&session.configs[i];
        const audio_as_configuration *cfg=&owner->ap[i];
        size_t n;
        if (!local_method(c->body,c->size) || cfg->present!=AUDIO_AS_CONFIGURED ||
            cfg->format.sdu_bytes!=320 || cfg->format.interval_us!=10000 ||
            cfg->format.sample_rate_hz!=16000 || cfg->format.channels!=1 || cfg->format.bits!=16 ||
            !cfg->format.signed_samples || !cfg->format.little_endian ||
            cfg->qos.set_id!=proof.set || cfg->qos.group_id!=proof.slot ||
            cfg->qos.adaptation || cfg->qos.maximum_sdu!=320 ||
            audio_as_owner_read(owner,gen,(uint8_t)(i+1),session.snapshot[i],
                                sizeof(session.snapshot[i]),&n)!=AUDIO_OK)goto reject;
        session.length[i]=(uint16_t)n;
    }
    if (audio_as_owner_channel_backend(owner,gen,admit,NULL)!=AUDIO_OK)goto reject;
    key=osal_irq_lock();
    current=parent_locked(gen,conn);
    if (current) {
        proof.local_media=local_media;
        proof.peer_media=remote_media;
        proof.published=BOTH;
    }
    osal_irq_restore(key);
    if (current)return true;
reject:
    proof.failed=1;
    (void)audio_as_owner_close(owner); /* no association or external resources yet */
    return false;
}

static bool local_channel(const uint8_t *p,uint16_t n)
{
    audio_as_owner *owner=&session.owner;
    audio_as_channel_request *work=&session.work;
    if (!local_method(p,n) || audio_as_owner_channel_take(owner,proof.generation,work)!=AUDIO_OK ||
        work->opcode!=p[0] || work->mask!=BOTH)return false;
    return audio_as_owner_channel_finish(owner,proof.generation,work->epoch,AUDIO_OK)==AUDIO_OK;
}

bool hi3372_local_associate(uint32_t gen,uint16_t conn)
{
    if (osal_in_interrupt() || proof.published!=BOTH || proof.associated || proof.failed)return false;
    unsigned key=osal_irq_lock();
    bool current=parent_locked(gen,conn);
    osal_irq_restore(key);
    if (!current || !hi3372_peer_iso_paths_current(gen,conn,proof.set,proof.slot,&proof.member))return false;
    key=osal_irq_lock();
    current=parent_locked(gen,conn);
    osal_irq_restore(key);
    if (!current)return false;
    const uint8_t open[]={AUDIO_AS_OPEN,2,LOCAL_SOURCE,LOCAL_SINK};
    if (!local_channel(open,sizeof(open)))return false;
    proof.associated=session.owner.associated;
#ifdef HI3372_NATIVE_MEDIA
    if (audio_as_owner_media_backend(&session.owner,gen,1)!=AUDIO_OK)return false;
#endif
    return proof.associated==BOTH;
}

/* Call only after actual path removal, peer RELEASE and member retirement.
 * A failure leaves the owner and the published pair available for diagnosis. */
bool hi3372_local_release(uint32_t gen,uint16_t conn)
{
    if (osal_in_interrupt() || gen!=proof.generation || conn!=proof.conn ||
        proof.published!=BOTH || proof.retired || session.owner.streaming)return false;
    const uint8_t release[]={AUDIO_AS_RELEASE,2,LOCAL_SOURCE,1,LOCAL_SINK,1};
    if (proof.associated && !local_channel(release,sizeof(release)))return false;
#ifdef HI3372_NATIVE_MEDIA
    if (!hi3372_local_quiet(gen,conn))return false;
#endif
    if (audio_as_owner_close(&session.owner)!=AUDIO_OK)return false;
    unsigned key=osal_irq_lock();
    proof.published=0;
    proof.retired=1;
    osal_irq_restore(key);
    return true;
}

#ifdef HI3372_NATIVE_MEDIA
#include "pcm_media.h"
#include "pcm_media_native.h"
#include "audio_pcm_pattern.h"
#include "audio_receive_cache_profile.h"

/* One-shot, encrypted interoperability window. Local times only. DLI PSNs
 * and ramp indices are stored separately. The bitmap does not drive playout. */
enum { PERIOD_US=10000, FRAMES=300, PCM_SIZE=320, WORDS=(FRAMES+31)/32 };
static struct {
    uint32_t magic,version,size,generation,conn,member;
    uint64_t source_begin,first_generated,last_generated,source_end,first_callback,last_consume;
    uint32_t linked,bound,reply,streaming,generated,accepted,expired,no_credit,sdk_reject,last_sdk;
    uint32_t callbacks,valid,invalid,repeat,full,late,consumed,zeros,cancelled,peak_late_us;
    uint32_t initial_credit,stop_credit,final_credit,stopped,retired,fault;
    uint32_t tx[WORDS],rx[WORDS],sink[WORDS];
    uint16_t dli[FRAMES];
    struct hi3372_pcm_sdu_counts counts;
    uint32_t before_start;
} stats __asm__("hi3372_media_record") __attribute__((used));
_Static_assert(sizeof(stats)==960 && offsetof(__typeof__(stats),before_start)==956,
               "media v2 uses the former tail padding");
#ifdef HI3372_MEDIA_RESTART
/* Per-window results only. PCM ownership and all SDK ledgers stay in place. */
static __typeof__(stats) first_stats __asm__("hi3372_first_media_record") __attribute__((used));
static uint32_t first_stop_epoch;
#define WINDOW_OFFSET (first_stop_epoch ? 4u : 0u)
#ifndef HI3372_RESTART_SLOTS
#define PSN_OFFSET (first_stop_epoch ? FRAMES : 0u)
#endif
#else
#define WINDOW_OFFSET 0u
#define PSN_OFFSET 0u
#endif

/* Separate from the v1 final counters. A STOP error or a lost parent must
 * not turn an unread field into a measured zero or imply safe retirement. */
typedef struct {
    uint64_t observed_us;
    uint32_t phase,authorized,global_credit,linked,stopped;
    struct hi3372_icb_sample icb;
} media_sample;
static struct {
    uint32_t magic,version,size,generation,conn,member,set,slot;
    media_sample sample[MEDIA_PEER_STOP_EXIT];
} boundary __asm__("hi3372_media_boundary") __attribute__((used));
_Static_assert(sizeof(media_sample)==128 && sizeof(boundary)==544, "media boundary ABI");
#ifdef HI3372_MEDIA_RESTART
static __typeof__(boundary) first_boundary __asm__("hi3372_first_media_boundary") __attribute__((used));
#endif

void hi3372_local_sample(uint32_t gen,uint16_t conn,enum hi3372_media_phase phase)
{
    if (osal_in_interrupt() || phase<MEDIA_SOURCE_LINKED || phase>MEDIA_PEER_STOP_EXIT ||
        !stats.linked || gen!=stats.generation || conn!=stats.conn || stats.retired)return;
    media_sample *s=&boundary.sample[phase-1];
    if (s->phase)return; /* single AS task, one observation per exit */
    if (phase==MEDIA_SOURCE_LINKED) {
        boundary.magic=0x424d4350;
        boundary.version=1;
        boundary.size=sizeof(boundary);
        boundary.generation=gen;
        boundary.conn=conn;
        boundary.member=stats.member;
        boundary.set=proof.set;
        boundary.slot=proof.slot;
    }
    s->observed_us=hi3372_media_now_us();
    unsigned k=osal_irq_lock();
    s->authorized=parent_locked(gen,conn);
    /* Pinned getter reads the global ICB byte. No path lookup after DOWN. */
    s->global_credit=gle_tx_icb_data_num_get();
    s->linked=stats.linked;
    s->stopped=stats.stopped;
    hi3372_pcm_sdu_sample_locked(&s->icb);
    s->phase=phase;
    osal_irq_restore(k);
}

typedef struct { uint32_t state,index; uint8_t pcm[PCM_SIZE]; } sink_slot;
static struct {
    sink_slot slot[AUDIO_RX_SLOTS];
    uint32_t next,high;
    uint64_t due;
    uint8_t tx[PCM_SIZE],output[PCM_SIZE];
} endpoint;
/* One AS owner per boot. A timeout while fsm_free still holds the buffer
 * must stay failed even when the callback subsequently returns. */
static bool fault_stop_finished;

static bool media_live_locked(uint32_t gen,uint16_t conn)
{
    return parent_locked(gen,conn) && proof.associated==BOTH && !proof.failed &&
        hi3372_peer_media_live_locked(gen,conn,proof.set,proof.slot,proof.member);
}

static bool current(uint32_t gen,uint16_t conn)
{
    unsigned k=osal_irq_lock();
    bool ok=media_live_locked(gen,conn);
    osal_irq_restore(k);
    return ok;
}

bool hi3372_local_start_member_locked(uint32_t gen,uint16_t conn,uint32_t *member)
{
    const audio_as_owner *o=&session.owner;
    if(!member || stats.generation || !media_live_locked(gen,conn) || proof.published!=BOTH ||
       !o->active || o->generation!=gen || o->associated!=BOTH || o->streaming ||
       !o->media_enabled || o->channel_fault || o->queued || o->inflight || o->dispatching)return false;
    *member=proof.member;
    return true;
}

bool hi3372_local_recheck_paths(uint32_t gen,uint16_t conn,uint32_t member)
{
    uint16_t live;
    /* SDK lookups run outside the IRQ lock. Revalidate the original member
     * and both local owners under the lock before submitting the request. */
    return !osal_in_interrupt() && current(gen,conn) && member==proof.member &&
        hi3372_peer_iso_paths_current(gen,conn,proof.set,proof.slot,&live) && live==member;
}

static hi3372_pcm_config_route route(uint8_t ap)
{
    return (hi3372_pcm_config_route){&session.owner,proof.generation,(uint16_t)proof.conn,
        proof.method,proof.member,ap};
}

static bool mark(uint32_t *map,uint32_t i)
{
    uint32_t bit=1u<<(i%32u);
    if(map[i/32u]&bit)return false;
    map[i/32u]|=bit;
    return true;
}

/* The SDK's serialized HCI task lends the view. Reserve/publish under IRQ
 * lock, copy and verify outside it. A late publication cannot move the axis. */
static bool receive_pcm(uint32_t gen,uint16_t psn,const uint8_t *pcm,uint16_t n)
{
    if(osal_in_interrupt() || gen!=stats.generation || !current(gen,(uint16_t)stats.conn))return false;
    uint64_t now=hi3372_media_now_us();
    uint32_t i=0;
    bool identified=now && n==PCM_SIZE &&
        audio_pcm_ramp_identify(&session.owner.ap[1].format,0x8002u+WINDOW_OFFSET,pcm,n,&i)==AUDIO_OK && i<FRAMES;
    /* The RX-lead reader sees either the previous whole decision or this
     * callback with its classification. The payload check stays outside. */
    unsigned k=osal_irq_lock();
    ++stats.callbacks;
    if(!identified) { ++stats.invalid;osal_irq_restore(k);return false; }
    /* v2 counts unique verified offers. The ICB wrapper advances its PSN
     * only on acceptance. A full-window refusal may therefore return with
     * the same PSN, but a different PSN must not take over this ramp. */
    if(mark(stats.rx,i)) {
        ++stats.valid;
        stats.dli[i]=psn;
        if(!stats.first_callback)stats.first_callback=now;
    } else {
        ++stats.repeat;
        if(stats.dli[i]!=psn) { osal_irq_restore(k);return false; }
    }
    sink_slot *slot=&endpoint.slot[i%AUDIO_RX_SLOTS];
    uint32_t next=endpoint.due?endpoint.next:i;
    if(i<next) { ++stats.late;osal_irq_restore(k);return false; }
    if(slot->state || i-next>=AUDIO_RX_SLOTS) {
        ++stats.full;osal_irq_restore(k);return false;
    }
    slot->state=1;
    osal_irq_restore(k);
    memcpy(slot->pcm,pcm,PCM_SIZE);
    k=osal_irq_lock();
    bool valid=i>=endpoint.next && media_live_locked(gen,(uint16_t)stats.conn);
    /* Commit the axis and its drain limit with the slot. A rejected offer
     * cannot create a deadline, extend STOP or move the existing phase. */
    if(valid) {
        slot->index=i;
        if(!endpoint.due) {
            endpoint.next=i;
            endpoint.due=now+AUDIO_RECEIVE_CACHE_US;
        }
        if(i>endpoint.high)endpoint.high=i;
        slot->state=2;
    } else {
        slot->state=0;
        ++stats.cancelled;
    }
    osal_irq_restore(k);
    return valid;
}

typedef enum { SINK_EMPTY, SINK_PENDING, SINK_OWNER_LOST } sink_result;

/* One absolute interval per decision. Never play expired data to catch up.
 * Drain stops at the highest published slot, without manufacturing tail loss. */
static sink_result consume(uint64_t now,bool draining)
{
    unsigned k=osal_irq_lock();
    uint32_t i=endpoint.next;
    if(!endpoint.due || i>=FRAMES || (draining && i>endpoint.high)) {
        osal_irq_restore(k);return SINK_EMPTY;
    }
    if(now<endpoint.due) { osal_irq_restore(k);return SINK_PENDING; }
    const uint64_t due=endpoint.due;
    endpoint.next++;
    endpoint.due+=PERIOD_US;
    sink_slot *s=&endpoint.slot[i%AUDIO_RX_SLOTS];
    bool present=s->state==2 && s->index==i;
    osal_irq_restore(k);
    /* The outer sample only opens this slot. IRQs, STOP idle checks and
     * validation can take us across the next slot before digital consumption.
     * Keep the borrowed slot pinned until this decision, including on expiry. */
    bool verified=false;
    const bool checking=present && now-due<PERIOD_US;
    if(checking) {
        memcpy(endpoint.output,s->pcm,PCM_SIZE);
        uint32_t frame;
        verified=audio_pcm_ramp_identify(&session.owner.ap[1].format,0x8002u+WINDOW_OFFSET,endpoint.output,
            PCM_SIZE,&frame)==AUDIO_OK && i==frame;
    }
    const uint64_t at=hi3372_media_now_us();
    const bool timed=at>=now;
    const uint64_t lag=timed?at-due:0;
    /* DOWN can interrupt the copy or clock read. Publish with the same
     * owner check as RX. On loss the task still owes cancellation of the
     * pinned slot after the last HCI borrow, even when draining STOP. */
    k=osal_irq_lock();
    if(!stats.linked || stats.fault || stats.stopped || stats.retired ||
       stats.member!=proof.member || !media_live_locked(stats.generation,(uint16_t)stats.conn)) {
        osal_irq_restore(k);
        memset(endpoint.output,0,PCM_SIZE);
        return SINK_OWNER_LOST;
    }
    if(checking && !verified)++stats.invalid;
    stats.last_consume=timed?at:0;
    if(lag>stats.peak_late_us)stats.peak_late_us=lag>UINT32_MAX?UINT32_MAX:(uint32_t)lag;
    bool play=verified && timed && lag<PERIOD_US;
    if(play && !mark(stats.sink,i)) {
        ++stats.invalid;
        play=false;
    }
    if(play)++stats.consumed;
    else ++stats.zeros;
    if(present) {
        if(lag>=PERIOD_US)++stats.late;
        s->state=0;
    }
    osal_irq_restore(k);
    if(!play)memset(endpoint.output,0,PCM_SIZE);
    return SINK_PENDING;
}

bool hi3372_local_source_started(uint32_t gen,uint16_t conn)
{
    if(osal_in_interrupt() || !current(gen,conn) || stats.generation ||
       !hi3372_peer_iso_borrow(gen,conn,proof.set,proof.slot,proof.member,HI3372_PCM_TX) ||
       audio_as_owner_source_started(&session.owner,gen)!=AUDIO_OK)return false;
    stats.magic=0x4d414350;
    stats.version=2;stats.size=sizeof(stats);
    stats.generation=gen;stats.conn=conn;stats.member=proof.member;
    stats.linked=1;
    stats.initial_credit=gle_tx_icb_data_num_get();
    hi3372_local_sample(gen,conn,MEDIA_SOURCE_LINKED);
    return true;
}

static bool accept_sink(uint32_t gen,uint16_t conn)
{
    hi3372_media_request req;
    uint64_t begin=hi3372_media_now_us();
    for(unsigned wait=0;wait<2000 && current(gen,conn);++wait) {
        uint64_t now=hi3372_media_now_us();
        if(!begin || now<begin || now-begin>=2000000)break;
        if(!hi3372_control_media_take(gen,conn,&req)) { osal_msleep(1);continue; }
        const struct hi3372_pcm_path *rx=hi3372_peer_iso_borrow(gen,conn,proof.set,proof.slot,
            proof.member,HI3372_PCM_RX);
        const uint8_t start[]={AUDIO_AS_START,1,LOCAL_SINK};
        if(!rx || req.method!=proof.method || req.length!=sizeof(start) ||
           memcmp(req.body,start,sizeof(start)) || !local_method(req.body,req.length) ||
           audio_as_owner_channel_take(&session.owner,gen,&session.work)!=AUDIO_OK) {
            (void)hi3372_control_media_finish(&req,false);
            return false;
        }
        hi3372_pcm_config_route r=route(LOCAL_SINK);
        audio_result rc=
#ifdef HI3372_MEDIA_RESTART
            first_stop_epoch?hi3372_pcm_media_sink_restart(&r,gen,session.work.epoch,
                first_stop_epoch,current(gen,conn),rx,receive_pcm):
#endif
            hi3372_pcm_media_sink_start(&r,gen,session.work.epoch,
            current(gen,conn),rx,receive_pcm);
        stats.bound=rc==AUDIO_OK;
        bool sent=hi3372_control_media_finish(&req,stats.bound!=0);
        stats.reply=sent && stats.bound;
        if(!sent && stats.bound)rc=AUDIO_E_RESOURCE;
        bool finished=audio_as_owner_channel_finish(&session.owner,gen,session.work.epoch,rc)==AUDIO_OK;
        if(!stats.bound)return false;
        /* Binding protects the ICB while the SSAP task posts the response.
         * Publish streaming and the receive gate in one critical section. */
        unsigned k=osal_irq_lock();
        bool ready=finished && stats.reply && session.owner.streaming==BOTH &&
            stats.generation==gen && stats.conn==conn && stats.member==proof.member &&
            media_live_locked(gen,conn);
        bool committed=hi3372_pcm_sdu_commit_start_locked(gen,(uint16_t)stats.member,
                                                         ready,&stats.before_start);
        if(committed)stats.streaming=BOTH;
        osal_irq_restore(k);
        return committed;
    }
    return false;
}

#ifdef HI3372_RX_LEAD
/* Diagnostic source order only. Keep both STARTs, the real RX task, the sink
 * timeline and the normal TX loop. No early SDU or synthetic packet is sent.
 * The receipt is read only after the AS task has exited. */
enum { RX_LEAD_US = 400000 };
static struct {
    uint32_t magic,version,size,generation,conn,member;
    uint64_t begin,due,observed;
    uint32_t callbacks,valid,consumed,opened;
} lead __asm__("hi3372_rx_lead") __attribute__((used));
_Static_assert(sizeof(lead)==64,"RX lead evidence ABI");
#ifdef HI3372_MEDIA_RESTART
static __typeof__(lead) first_lead __asm__("hi3372_first_rx_lead") __attribute__((used));
#endif
#ifdef HI3372_CHECK_GROUP_INSTALL
#include "peer_install_check.h"
#endif
#ifdef HI3372_FIRST_PHASE
#include "peer_first_phase.h"
#endif

static bool serve_rx_first(uint32_t gen,uint16_t conn,uint64_t begin)
{
    if(lead.magic || stats.generated || stats.accepted || begin>UINT64_MAX-RX_LEAD_US)return false;
    lead.magic=0x444c5852;
    lead.version=1;lead.size=sizeof(lead);
    lead.generation=gen;lead.conn=conn;lead.member=stats.member;
    lead.begin=begin;lead.due=begin+RX_LEAD_US;
#ifdef HI3372_CHECK_GROUP_INSTALL
    sample_install(gen,conn,0);
#endif
    uint64_t previous=begin;
    for(unsigned i=0;i<800 && current(gen,conn);++i) {
        uint64_t now=hi3372_media_now_us();
        if(now<previous)break;
        if(now>=lead.due) {
            unsigned key=osal_irq_lock();
            if(media_live_locked(gen,conn) && stats.member==lead.member &&
               !stats.generated && !stats.accepted && now-lead.due<PERIOD_US) {
                lead.observed=now;
                lead.callbacks=stats.callbacks;
                lead.valid=stats.valid;
                lead.consumed=stats.consumed;
                lead.opened=1;
            }
            osal_irq_restore(key);
            return lead.opened!=0;
        }
#ifdef HI3372_CHECK_GROUP_INSTALL
        if(install_check.attempts==1 && now-begin>=RX_LEAD_US/2)sample_install(gen,conn,1);
#endif
        if(consume(now,false)==SINK_OWNER_LOST)return false;
        previous=now;
#ifdef HI3372_MEMBER_HISTORY
        history_poll(gen,conn,now,lead.due);
#endif
        osal_msleep(1);
    }
    return false;
}
#endif

bool hi3372_local_duplex(uint32_t gen,uint16_t conn)
{
    if(osal_in_interrupt() || !stats.linked || !accept_sink(gen,conn))return false;
    const struct hi3372_pcm_path *tx=hi3372_peer_iso_borrow(gen,conn,proof.set,proof.slot,
        proof.member,HI3372_PCM_TX);
    hi3372_pcm_config_route r=route(LOCAL_SOURCE);
    uint64_t base=hi3372_media_now_us();
    if(!tx || !base)return false;
#ifdef HI3372_FIRST_PHASE
    if(!first_stop_epoch && !first_phase_origin(gen,conn,&base))return false;
#endif
#ifdef HI3372_RX_LEAD
    if(!serve_rx_first(gen,conn,base))return false;
    base=lead.due;
#endif
    stats.source_begin=base;
#ifdef HI3372_RESTART_SLOTS
    uint16_t origin=0;
    if(first_stop_epoch && !bind_restart_slots(gen,conn,base,&origin)) {
        stats.source_end=hi3372_media_now_us();
        return false;
    }
#else
    uint16_t origin=PSN_OFFSET;
#endif
    unsigned i=0;
    for(unsigned poll=0;poll<6000 && current(gen,conn);++poll) {
        uint64_t now=hi3372_media_now_us();
        if(now<base)break;
        if(consume(now,false)==SINK_OWNER_LOST)break;
        if(now-base>=FRAMES*PERIOD_US) {
            stats.expired+=FRAMES-i;
            stats.source_end=now;
            return true;
        }
        uint32_t index=(uint32_t)((now-base)/PERIOD_US);
        if(index>=i) {
            stats.expired+=index-i;
            i=index+1;
            if(audio_pcm_generate_frame(&session.owner.ap[0].format,AUDIO_PCM_RAMP,0,
                0x1001u+WINDOW_OFFSET+index*160u,endpoint.tx,PCM_SIZE)!=AUDIO_OK)break;
            uint64_t generated=hi3372_media_now_us();
            if(generated<now)break;
            if(!stats.generated++)stats.first_generated=generated;
            stats.last_generated=generated;
            if(generated-base>=i*PERIOD_US) { ++stats.expired;continue; }
#ifdef HI3372_FIRST_PHASE
            phase_point *phase=phase_before(i,generated);
            if(phase && (phase->submit<generated || phase->submit-base>=i*PERIOD_US)) {
                ++stats.expired;
                continue;
            }
#endif
            struct hi3372_pcm_tx_receipt ack=hi3372_pcm_media_submit(&r,gen,current(gen,conn),
                tx,(uint16_t)(origin+index),endpoint.tx,PCM_SIZE);
#ifdef HI3372_FIRST_PHASE
            if(phase) {
                phase->returned=hi3372_media_now_us();
                phase->accepted=ack.accepted;
                phase_snapshot(&phase->post);
                phase->end=hi3372_media_now_us();
            }
#endif
            if(ack.accepted) {
                ++stats.accepted;
                (void)mark(stats.tx,index);
#ifdef HI3372_CHECK_GROUP_INSTALL
                if(stats.accepted==1)sample_install(gen,conn,2);
                if(stats.accepted==32)sample_install(gen,conn,3);
#endif
            } else if(ack.admission==AUDIO_E_NO_CREDIT)++stats.no_credit;
            else {
                ++stats.sdk_reject;
                stats.last_sdk=ack.admission==AUDIO_OK?ack.sdk_status:(uint32_t)ack.admission;
                break;
            }
        }
#ifdef HI3372_MEMBER_HISTORY
        else history_poll(gen,conn,now,base+i*PERIOD_US);
#elif defined(HI3372_RESTART_QUEUE)
        else if((i==1 || i==9) && stats.accepted==i)
            restart_idle(gen,conn,now,base+i*PERIOD_US);
#endif
        osal_msleep(1);
    }
    stats.source_end=hi3372_media_now_us();
    return false;
}

/* One AS owner, one budget across draining and link loss. Sample after a
 * possible wait as well as before publishing either completion. */
static bool stop_time_left(uint64_t begin,unsigned sleeps,uint64_t *last)
{
    uint64_t now=hi3372_media_now_us();
    if(!begin || sleeps>=2000 || now<*last || now-begin>=2000000)return false;
    *last=now;
    return true;
}

/* Only the AS task owns this slot. Never finish another opcode on a lost
 * link: even a failed RELEASE certifies retirement to the service owner. */
static bool finish_stop(uint32_t gen,uint32_t epoch,uint8_t mask,audio_result result)
{
    audio_as_owner *owner=&session.owner;
    const audio_as_channel_request *r=&owner->request,*w=&session.work;
    if(!epoch || !mask || owner->queued || !owner->inflight || owner->operation_epoch!=epoch ||
       r->generation!=gen || w->generation!=gen || r->epoch!=epoch || w->epoch!=epoch ||
       r->opcode!=AUDIO_AS_STOP || w->opcode!=AUDIO_AS_STOP || r->mask!=mask || w->mask!=mask)
        return false;
    if(result!=AUDIO_OK && audio_as_owner_channel_fault(owner,gen,epoch,result)!=AUDIO_OK)
        return false;
    return audio_as_owner_channel_finish(owner,gen,epoch,result)==result;
}

#ifdef HI3372_MEDIA_RESTART
/* One task owns the AS operation and both source windows. The ICB task may
 * still retire rejected, post-STOP packets. It must not own a PCM borrow. */
bool hi3372_local_rearm(uint32_t gen,uint16_t conn,uint32_t member)
{
    const audio_as_owner *o=&session.owner;
    if(osal_in_interrupt() || first_stop_epoch || !stats.stopped || stats.retired || stats.fault ||
       !stats.linked || !stats.bound || !stats.reply || stats.streaming!=BOTH ||
       stats.generation!=gen || stats.conn!=conn || stats.member!=member ||
       !stats.accepted || stats.accepted>stats.generated || stats.generated>FRAMES ||
       !stats.source_begin || stats.source_end<stats.source_begin || stats.cancelled ||
       !stats.initial_credit || stats.stop_credit!=stats.initial_credit || fault_stop_finished ||
       !o->active || o->generation!=gen || o->dispatching || o->inflight || o->queued ||
       o->associated!=BOTH || o->streaming || o->media_enabled || o->channel_fault ||
       !o->completed_epoch || o->completed_epoch==UINT32_MAX || o->completed_result!=AUDIO_OK ||
       o->completed_epoch!=o->operation_epoch || o->completed_epoch!=session.work.epoch ||
       session.work.generation!=gen || session.work.opcode!=AUDIO_AS_STOP || session.work.mask!=BOTH ||
       !hi3372_local_recheck_paths(gen,conn,member))return false;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;++i)
        if(endpoint.slot[i].state)return false;
    struct hi3372_icb_sample icb;
    unsigned k=osal_irq_lock();
    hi3372_pcm_sdu_sample_locked(&icb);
    bool quiet=icb.generation==gen && icb.member==member && icb.stopping && !icb.in_flight &&
        !icb.overflow && media_live_locked(gen,conn) &&
        hi3372_peer_media_restart_locked(gen,conn,proof.member,stats.accepted,stats.initial_credit);
    osal_irq_restore(k);
    /* The ledger edge is irreversible. A subsequent failure retains the
     * stopped owner; never close the path here or reset member credits. */
    if(!quiet || audio_as_owner_media_backend(&session.owner,gen,1)!=AUDIO_OK)return false;
    first_stats=stats;
    first_stats.counts=icb.counts;
    first_boundary=boundary;
    first_stop_epoch=o->completed_epoch;
    memset(&stats,0,sizeof(stats));
    memset(&boundary,0,sizeof(boundary));
#ifdef HI3372_RX_LEAD
    first_lead=lead;
    memset(&lead,0,sizeof(lead));
#endif
    endpoint.next=endpoint.high=0;
    endpoint.due=0;
    return true;
}
#endif

static inline uint32_t source_accepted(void)
{
#ifdef HI3372_MEDIA_RESTART
    return stats.accepted+first_stats.accepted;
#else
    return stats.accepted;
#endif
}

bool hi3372_local_stop(uint32_t gen,uint16_t conn)
{
    if(osal_in_interrupt() || !gen || !stats.linked || stats.retired || stats.stopped || stats.fault ||
       gen!=stats.generation || conn!=stats.conn || gen!=proof.generation ||
       conn!=proof.conn || proof.retired || stats.member!=proof.member)return false;
    uint64_t begin=hi3372_media_now_us(),now=begin;
    /* This gate only closes the local offer. It must also run after DOWN.
     * No Host row, member, path or credit is released on this failure. */
    if(stats.bound && !hi3372_pcm_sdu_stop(gen))return false;
    unsigned wait=0;
    uint32_t stop_epoch=0;
    uint8_t mask=session.owner.streaming;
    if(!current(gen,conn))goto fault;
    uint8_t stop[]={AUDIO_AS_STOP,mask==BOTH?2:1,LOCAL_SOURCE,LOCAL_SINK};
    if(mask && (!local_method(stop,mask==BOTH?4:3) ||
        audio_as_owner_channel_take(&session.owner,gen,&session.work)!=AUDIO_OK ||
        session.work.opcode!=AUDIO_AS_STOP || session.work.mask!=mask))goto fault;
    if(mask)stop_epoch=session.work.epoch;
    for(;current(gen,conn);++wait) {
        if(!stop_time_left(begin,wait,&now))goto timeout;
        /* Keep draining on the absolute sink axis while completions arrive.
         * A refill of the global pool alone cannot identify this member. */
        sink_result sink=(!stats.bound || hi3372_pcm_sdu_idle(gen))?consume(now,true):SINK_PENDING;
        if(sink==SINK_OWNER_LOST)goto fault;
        if(sink==SINK_EMPTY) {
            unsigned key=osal_irq_lock();
            bool drained=media_live_locked(gen,conn) && hi3372_peer_media_drained_locked(
                gen,conn,stats.member,source_accepted(),stats.initial_credit,&stats.stop_credit);
            osal_irq_restore(key);
            if(!drained) {
                osal_msleep(1);
                continue;
            }
            if(!stop_time_left(begin,wait,&now))goto timeout;
            if(!current(gen,conn))goto fault;
            if(mask && !finish_stop(gen,stop_epoch,mask,AUDIO_OK))goto fault;
            stop_epoch=0;
            if(audio_as_owner_media_backend(&session.owner,gen,0)!=AUDIO_OK)goto fault;
            if(!stop_time_left(begin,wait,&now))goto timeout;
            key=osal_irq_lock();
            bool live=media_live_locked(gen,conn);
            if(live)stats.stopped=1;
            osal_irq_restore(key);
            if(live)return true;
            goto fault;
        }
        osal_msleep(1);
    }
fault:
    stats.fault=1;
    /* After DOWN the current() gate is closed, but an accepted offer can
     * still be returning through fsm_free. Share the original STOP budget.
     * Only the AS task can cancel published slots after the last borrow. */
    if(stats.bound) {
        for(;;) {
            bool idle=hi3372_pcm_sdu_idle(gen);
            if(!stop_time_left(begin,wait,&now))return false;
            if(idle)break;
            ++wait;
            osal_msleep(1);
        }
        for(unsigned i=0;i<AUDIO_RX_SLOTS;++i) {
            if(endpoint.slot[i].state!=2)continue;
            endpoint.slot[i].state=0;
            ++stats.cancelled;
        }
        if(stop_epoch && (!stop_time_left(begin,wait,&now) ||
            !finish_stop(gen,stop_epoch,mask,AUDIO_E_CANCELLED)))return false;
        fault_stop_finished=!session.owner.inflight && !session.owner.queued &&
            stop_time_left(begin,wait,&now);
    }
    return false;
timeout:
    /* Leave unconsumed slots and the binding isolated. A subsequent idle
     * or duplicate STOP cannot reopen this generation's cleanup window. */
    stats.fault=1;
    return false;
}

bool hi3372_local_fault_quiet_locked(uint32_t gen,uint16_t conn,uint16_t member,
    uint32_t *accepted,uint32_t *initial_credit)
{
    if(!accepted || !initial_credit || accepted==initial_credit || osal_in_interrupt() ||
       !gen || gen!=proof.generation || conn!=proof.conn || member!=proof.member ||
       proof.associated!=BOTH || proof.failed || proof.retired ||
       gen!=stats.generation || conn!=stats.conn || member!=stats.member ||
       !stats.linked || !stats.bound || !stats.reply || stats.streaming!=BOTH ||
       !stats.fault || !fault_stop_finished || stats.stopped || stats.retired ||
       !stats.source_begin || stats.source_end<stats.source_begin ||
       stats.accepted>stats.generated || stats.generated>FRAMES || !stats.initial_credit ||
       session.owner.generation!=gen || session.owner.dispatching ||
       session.owner.queued || session.owner.inflight ||
       hi3372_control_authorized_locked(gen,conn) ||
       hi3372_peer_media_live_locked(gen,conn,proof.set,proof.slot,member))return false;
    /* source_end is published by this task only after the last synchronous
     * SDK submit returned. Pending Controller use requires its own checks. */
    struct hi3372_icb_sample icb;
    hi3372_pcm_sdu_sample_locked(&icb);
    if(icb.generation!=gen || icb.member!=member || !icb.stopping || icb.in_flight)return false;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;++i)
        if(endpoint.slot[i].state)return false;
    *accepted=source_accepted();
    *initial_credit=stats.initial_credit;
    return true;
}

bool hi3372_local_fault_tx_matches_locked(const hi3372_local_tx_mask *bits)
{
#ifdef HI3372_MEDIA_RESTART
    _Static_assert(sizeof(stats.tx)*2==sizeof(*bits),"two source windows");
    if(!bits)return false;
    const uint32_t *first=first_stats.stopped?first_stats.tx:stats.tx;
    if(memcmp(*bits,first,sizeof(stats.tx)))return false;
    for(unsigned i=0;i<WORDS;i++)
        if((*bits)[WORDS+i]!=(first_stats.stopped?stats.tx[i]:0))return false;
    return true;
#else
    _Static_assert(sizeof(stats.tx)==sizeof(*bits),"source/dispatch PSN width");
    return bits && !memcmp(bits,stats.tx,sizeof(*bits));
#endif
}

bool hi3372_local_quiet(uint32_t gen,uint16_t conn)
{
    if(stats.linked && (gen!=stats.generation || conn!=stats.conn || !stats.stopped))return false;
    bool bound=stats.bound;
#ifdef HI3372_MEDIA_RESTART
    bound=bound || first_stats.bound;
#endif
    if(bound && (!hi3372_pcm_sdu_counts(gen,&stats.counts) || !hi3372_pcm_sdu_retired(gen)))return false;
    stats.final_credit=gle_tx_icb_data_num_get();
    stats.retired=stats.linked;
    return true;
}
#endif
