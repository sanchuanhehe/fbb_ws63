/* FangGe G, one application task and one authenticated unicast set per boot.
 * The native SSAP task only reads a bounded published pair. It cannot drive
 * the application task's channel operations or observe a partial CONFIGURE. */
#include "peer_local_audio.h"
#include "peer_source_identity.h"
#include "peer_iso_group.h"
#include "audio_service_owner.h"
#include "audio_service_peer.h"
#include "soc_osal.h"
#include <string.h>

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
    if (audio_as_owner_close(&session.owner)!=AUDIO_OK)return false;
    unsigned key=osal_irq_lock();
    proof.published=0;
    proof.retired=1;
    osal_irq_restore(key);
    return true;
}
