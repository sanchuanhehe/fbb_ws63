/* Actual standard decoder, fixed assembler, task projection and dispatch.
 * Clock/parent projection are fixtures, not radio or physical error bounds. */
#include "ws63_audio_periodic.h"
#include "audio_iob_plan.h"
#include "audio_iob_frame.h"
#include <assert.h>
#include <string.h>
static audio_periodic_rx rx,old;
static uint8_t pcm[320],body[323];
static uint64_t now,copy_cost,resolve_cost,target=1000,cutoff=3000;
static unsigned reads,fail_read,resolves,calls;
static audio_result projection_result;
static audio_rx_info delivered;
static audio_iob_periodic_identity id;
static audio_result clock_read(void *user,uint64_t *out)
{
    (void)user;++reads;if(reads==fail_read)return AUDIO_E_RESOURCE;
    if(reads==2)now+=copy_cost;
    *out=now;return AUDIO_OK;
}
static void receive(void *user,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)user;assert(h.generation==17 && h.id==2);
    assert(audio_periodic_stop(&rx)==AUDIO_E_CONTEXT);
    if(info->status==AUDIO_RX_VALID)assert(info->length==320 && !memcmp(p,pcm,320));
    else assert(!p && !info->length);
    delivered=*info;++calls;
}
static audio_result resolve(void *user,const audio_iob_periodic_identity *identity,
    audio_delivery_projection *p,uint64_t *deadline)
{
    assert(user==&rx && identity==&id && rx.busy);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_E_CONTEXT);
    assert(audio_periodic_stop(&rx)==AUDIO_E_CONTEXT);
    unsigned complete=0;
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)if(!rx.slots[i].active && rx.slots[i].ready) {
        ++complete;assert(rx.slots[i].total==320 && !memcmp(rx.slots[i].bytes,pcm,320));
    }
    assert(complete==1);++resolves;now+=resolve_cost;
    *p=(audio_delivery_projection){.earliest_us=target-10,.latest_us=target,
        .protocol_tick=id.delivery.coarse,.protocol_fine_us=id.delivery.fine_us,
        .mapping_sequence=3,.schedule_epoch=9,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
    *deadline=cutoff;return projection_result;
}
static void setup(uint16_t maximum,uint16_t pdu)
{
    memset(&rx,0,sizeof(rx));memset(&old,0,sizeof(old));memset(&delivered,0,sizeof(delivered));
    now=900;reads=fail_read=resolves=calls=0;copy_cost=5;resolve_cost=200;projection_result=AUDIO_OK;
    target=1000;cutoff=3000;
    id=(audio_iob_periodic_identity){.counter=41,.group=7,.sdu=7,.sdus_per_group=1,.pdus_per_sdu=1,
        .delivery={80,1}};
    const audio_callbacks cb={.receive=receive};
    assert(audio_periodic_init_budgeted(&rx,(audio_stream_handle){17,2},maximum,pdu,&cb,clock_read,NULL,60000)==AUDIO_OK);
    const audio_iob_periodic_frame frame={pcm,320,AUDIO_IOB_SEG_COMPLETE,0};size_t n=0;
    assert(audio_iob_periodic_frame_encode(&frame,body,sizeof(body),&n)==AUDIO_OK && n==323);
}
static audio_result push(void)
{
    audio_result r=audio_periodic_push_identified_resolved(&rx,17,&id,body,sizeof(body),resolve,&rx);
    const audio_periodic_causes *c=&rx.causes;
    assert(c->push_attempts==c->push_accepted+c->push_late+c->push_full+c->push_invalid+
        c->push_duplicate+c->push_stale+c->push_clock+c->push_other);
    assert(!calls && !rx.busy);return r;
}
static void completion_before_projection(void)
{
    setup(320,320);assert(push()==AUDIO_OK && resolves==1 && now==1105);
    assert(rx.stats.used==1 && rx.timing.ready_late_bind==1);
    assert(rx.slots[0].complete_before_us==900 && rx.slots[0].complete_after_us==905);
    assert(rx.slots[0].delivery==target && rx.slots[0].deadline==cutoff);
    /* Legacy observation stays strict; no supplied earlier timestamp exists. */
    const audio_callbacks cb={.receive=receive};
    assert(audio_periodic_init_budgeted(&old,(audio_stream_handle){17,2},320,320,&cb,clock_read,NULL,60000)==AUDIO_OK);
    const audio_delivery_projection p=rx.slots[0].projection;
    assert(audio_periodic_push_identified(&old,17,&id,body,sizeof(body),target,cutoff,&p)==AUDIO_E_TIMEOUT);
    assert(old.causes.push_late==1 && !old.stats.used);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1);
    assert(delivered.status==AUDIO_RX_VALID && delivered.delivery.target_us==1000 &&
        delivered.delivery.observed_us==1105 && delivered.delivery.complete_after_us==905 &&
        delivered.delivery.receive_buffer_us==60000);
    assert(audio_periodic_stop(&rx)==AUDIO_OK && audio_periodic_stop(&old)==AUDIO_OK);
}
static void completion_boundaries_and_dispatch(void)
{
    for(unsigned boundary=0;boundary<3;boundary++) {
        setup(320,320);now=994+boundary;resolve_cost=0;
        audio_result expected=boundary?AUDIO_E_TIMEOUT:AUDIO_OK;
        assert(push()==expected);
        assert(rx.timing.ready_rejected==(boundary?1u:0u));
        assert(rx.stats.used==(boundary?0u:1u));
        assert(rx.timing.ready_rollbacks==(boundary?1u:0u));
        assert(audio_periodic_stop(&rx)==AUDIO_OK);
    }
    setup(320,320);resolve_cost=2095;assert(push()==AUDIO_OK && now==cutoff);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1 && delivered.status==AUDIO_RX_LOST);
    assert(delivered.delivery.reason==AUDIO_DELIVERY_HOST_LATE && rx.causes.dispatch_late==1);
    const audio_periodic_failure *loss=&rx.timing.failure[0];
    assert(loss->group==id.group && loss->kind==AUDIO_PERIODIC_LATE_DISPATCH && !loss->length &&
        loss->complete_us==905 && loss->held_us==cutoff && loss->observed==cutoff);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void errors_duplicates_and_stop(void)
{
    for(unsigned failure=1;failure<=3;failure++) {
        setup(320,320);fail_read=failure;assert(push()==AUDIO_E_RESOURCE);
        assert(!rx.stats.used && rx.causes.push_clock==1);
        assert(audio_periodic_stop(&rx)==AUDIO_OK);
    }
    setup(320,320);projection_result=AUDIO_E_STALE;assert(push()==AUDIO_E_STALE);
    assert(!rx.stats.used && rx.timing.ready_rollbacks==1 && rx.timing.ready_projections==1 &&
        rx.causes.push_other==1 && !rx.causes.push_duplicate && !rx.causes.push_late);
    projection_result=AUDIO_OK;target=2000;cutoff=4000;assert(push()==AUDIO_OK);unsigned n=resolves;
    assert(push()==AUDIO_E_STALE && resolves==n && rx.stats.used==1);
    body[3]^=1;assert(push()==AUDIO_E_DATA && resolves==n && rx.stats.used==1);
    assert(!memcmp(rx.slots[0].bytes,pcm,320) && rx.slots[0].status==AUDIO_RX_INVALID && !rx.slots[0].total);
    assert(audio_periodic_stop(&rx)==AUDIO_OK && rx.stats.cancelled==1 && !rx.stats.used);
    assert(audio_periodic_push_identified_resolved(&rx,17,&id,body,sizeof(body),resolve,&rx)==AUDIO_E_STATE);
    setup(640,320);id.pdus_per_sdu=2;body[0]=2;
    assert(push()==AUDIO_E_UNSUPPORTED); /* Correct multi-fragment shape still needs its separate time contract. */
    assert(!rx.stats.used && !resolves);assert(audio_periodic_stop(&rx)==AUDIO_OK);
    setup(320,320);body[0]|=1;assert(push()==AUDIO_E_UNSUPPORTED && !resolves && !reads);
    body[0]&=(uint8_t)~1u;id.sdu_in_group=1;assert(push()==AUDIO_E_DATA && !resolves && !reads);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    setup(320,320);projection_result=AUDIO_E_TIMEOUT;assert(push()==AUDIO_E_TIMEOUT);
    assert(rx.causes.push_other==1 && !rx.causes.push_late && !rx.timing.ready_rejected && !rx.stats.used);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void duplicate_target_gate(void)
{
    const uint64_t decisions[]={999,1000,1001,2999,3000,3001};
    for(unsigned conflict=0;conflict<2;conflict++)for(unsigned d=0;d<6;d++) {
        setup(320,320);resolve_cost=0;assert(push()==AUDIO_OK);
        assert(now==905);now=decisions[d];if(conflict)body[3]^=1;
        audio_result expected=d?AUDIO_E_TIMEOUT:(conflict?AUDIO_E_DATA:AUDIO_E_STALE);
        assert(push()==expected && resolves==1 && rx.stats.used==1);
        assert(!memcmp(rx.slots[0].bytes,pcm,320) && rx.slots[0].complete_before_us==900 &&
            rx.slots[0].complete_after_us==905 && rx.slots[0].delivery==target && rx.slots[0].deadline==cutoff);
        if(d) {
            assert(rx.slots[0].status==AUDIO_RX_VALID && rx.slots[0].total==320 &&
                !rx.stats.duplicates && !rx.stats.invalid && rx.causes.push_late==1 &&
                !rx.causes.push_duplicate && !rx.timing.ready_rejected && !rx.timing.ready_rollbacks);
            assert(rx.timing.failure_samples==1 && rx.timing.failure[0].observed==now &&
                rx.timing.failure[0].delivery==target && rx.timing.failure[0].projection.schedule_epoch==9);
        }
        if(now<target)now=target;
        assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1);
        assert(delivered.status==(now>=cutoff?AUDIO_RX_LOST:(!d && conflict?AUDIO_RX_INVALID:AUDIO_RX_VALID)));
        assert(audio_periodic_stop(&rx)==AUDIO_OK);
    }
    /* A newly completed slot whose projection already crossed r1 is still
     * protected against a later conflicting duplicate. No time backdating. */
    setup(320,320);assert(push()==AUDIO_OK && now==1105);body[3]^=1;
    assert(push()==AUDIO_E_TIMEOUT && rx.slots[0].status==AUDIO_RX_VALID && resolves==1);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    for(unsigned backwards=0;backwards<2;backwards++) {
        setup(320,320);resolve_cost=0;assert(push()==AUDIO_OK);body[3]^=1;
        now=backwards?904:999;if(!backwards)fail_read=reads+1;
        assert(push()==(backwards?AUDIO_E_DATA:AUDIO_E_RESOURCE));
        assert(rx.slots[0].status==AUDIO_RX_VALID && rx.slots[0].total==320 &&
            rx.causes.push_clock==1 && !rx.stats.invalid && !rx.stats.duplicates && resolves==1);
        assert(audio_periodic_stop(&rx)==AUDIO_OK && !rx.stats.used);
    }
    /* Same logical SDU cannot silently change its protocol time identity. */
    setup(320,320);resolve_cost=0;assert(push()==AUDIO_OK);unsigned n=reads;
    ++id.delivery.coarse;body[3]^=1;assert(push()==AUDIO_E_DATA && reads==n && resolves==1);
    assert(rx.slots[0].status==AUDIO_RX_VALID && rx.stats.used==1 && !rx.stats.duplicates);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    /* Do not adopt an unprojected slot from the legacy API as a framed owner. */
    setup(320,320);resolve_cost=0;
    assert(audio_periodic_push_timed(&rx,17,7,pcm,320,target,cutoff)==AUDIO_OK);n=reads;
    assert(push()==AUDIO_E_DATA && reads==n && !resolves && rx.slots[0].status==AUDIO_RX_VALID);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
int main(void)
{
    for(unsigned i=0;i<sizeof(pcm);i++)pcm[i]=(uint8_t)(i*37u+19u);
    completion_before_projection();completion_boundaries_and_dispatch();errors_duplicates_and_stop();
    duplicate_target_gate();
    return 0;
}
