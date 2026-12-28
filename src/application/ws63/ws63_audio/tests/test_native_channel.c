/* Native function boundary model, not radio/SSAP acceptance. */
#include "ws63_native_channel.h"
#include "soc_osal.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint64_t now;
static uint64_t parent_delay,reference_future,last_translate_time;
static int check_projection,refresh_stamp;
static long tid=15;
static int irq,live,tx_attached,parent_alive=1,valid_frame,retain,close_in_poll,crypto_consumed;
static unsigned starts,stops,unbinds;
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
static unsigned control_calls;
audio_result ws63_native_iob_poll_budget(unsigned budget)
{ assert(budget==0);++control_calls;return AUDIO_OK; }
#endif
static audio_result parent_result,start_result,translate_result,stop_result;
static audio_result reap_result;
static unsigned reaps;
audio_result ws63_native_iob_reap_configured(uint16_t h,uint32_t gen)
{ assert(h==3 && gen==11 && !live);++reaps;return reap_result; }
static ws63_iob_publication_observation publication;
static audio_result construction_precheck;
static unsigned installed,scheduled;
static int native_status;
static int64_t construction_time;
static uint8_t precheck_mapping_change;
static uint8_t terminal_flags=3;
static audio_result terminal_result;
/* Model the existing nested IRQ exclusion in the native terminal getter.
 * Deliver one queued native teardown only when interrupts become enabled. */
static unsigned irq_depth,terminal_transition,transition_pending,transitions;
static uint8_t transition_flags;
unsigned int osal_irq_lock(void)
{ unsigned key=irq_depth;assert(key<2);++irq_depth;return key; }
void osal_irq_restore(unsigned int key)
{
    assert(irq_depth==key+1);irq_depth=key;
    if(!irq_depth && transition_pending) {
        transition_pending=0;terminal_flags=transition_flags;live=0;++transitions;
    }
}
audio_result ws63_native_iob_terminal(uint16_t h,uint32_t g,uint8_t *flags)
{
    assert(h==3 && g==11);unsigned key=osal_irq_lock();*flags=terminal_flags;
    if(terminal_transition) {terminal_transition=0;transition_pending=1;}
    osal_irq_restore(key);return terminal_result;
}
static ws63_iob_parent parent;
#ifdef WS63_AUDIO_VENDOR_INSTALL
static unsigned recaptures;
static int refresh_case;
#endif
static ws63_native_channel *current;
int osal_in_interrupt(void) { return irq; }
long osal_get_current_tid(void) { return tid; }
uint64_t uapi_tcxo_get_us(void) { return now; }
void *evt_task_comm_env_get(uint16_t h) { assert(h==3);return live?&live:NULL; }
void *lm_comm_get_desc_env(uint16_t h) { return evt_task_comm_env_get(h); }
int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t gen)
{ assert(acb==1 && gen==11);return parent_alive; }
audio_result ws63_native_llcp_parent(uint16_t acb,uint32_t gen,ws63_iob_parent *out)
{
    assert(acb==1 && gen==11);if(parent_result)return parent_result;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    if(refresh_case && starts) {
        ++recaptures;
        if(refresh_case==2)return AUDIO_E_BUSY;
        if(refresh_case==3)parent.peer[0]++;
    }
#endif
    now+=parent_delay;
    if(refresh_stamp)parent.reference.observed_us=now+reference_future;
    *out=parent;return AUDIO_OK;
}
audio_result ws63_native_iob_translate(const audio_iob_wire *w,const ws63_iob_parent *p,uint64_t t,ws63_native_iob_start_plan *out)
{
    assert(w->first_sdu==320 && p->acb==1 && (check_projection || t==now));
    last_translate_time=t;
    if(check_projection) {
        audio_radio_instant projected;
        audio_result r=audio_radio_project(&p->reference,11,t,w->instant?w->instant:1100,0,&projected);
        if(r!=AUDIO_OK)return r;
    }
    if(translate_result)return translate_result;
    memset(out,0,sizeof(*out));out->config.generation=11;return AUDIO_OK;
}
#ifdef WS63_AUDIO_PCM_SECURE
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *w,const ws63_iob_parent *p,
    uint64_t t,uint32_t crypto,ws63_native_iob_start_plan *out)
{
    audio_result r=ws63_native_iob_translate(w,p,t,out);
    if(r==AUDIO_OK)out->config.crypto_epoch=crypto;
    return r;
}
#endif
audio_result ws63_native_iob_start_into(const audio_iob_wire *w,const ws63_iob_parent *p,uint32_t crypto,ws63_native_iob_start_plan *plan,ws63_native_iob_build *out)
{
    assert(crypto==current->crypto_epoch);
    audio_result translated=ws63_native_iob_translate(w,p,now,plan);
    if(translated!=AUDIO_OK){*out=(ws63_native_iob_build){.handle=UINT16_MAX};return translated;}
    assert(w->first_sdu==320 && p->acb==1);++starts;
    *out=(ws63_native_iob_build){.handle=3,.generation=11,.admission=start_result,.retained=(uint8_t)retain,.crypto_consumed=(uint8_t)crypto_consumed,
        .map_installation=4,.publication=publication,.installed=(uint8_t)installed,.scheduler_called=(uint8_t)scheduled,.native_status=native_status,
        .precheck={.result=construction_precheck,.expected_reference=p->reference.sequence}};
    if(construction_time<0)now-=(uint64_t)-construction_time;else now+=(uint64_t)construction_time;
    if(precheck_mapping_change)out->precheck=(ws63_iob_reference_precheck){.result=AUDIO_E_STALE,
        .reason=precheck_mapping_change==2?WS63_REFERENCE_FIRST_MAP:WS63_REFERENCE_MAPPING,
        .expected_reference=127,.current_reference=128,.expected_fine=102,.projected_fine=101};
#ifdef WS63_AUDIO_VENDOR_INSTALL
    if(refresh_case) {
        assert(crypto==1 && w->instant==51720 && current->polling);
        plan->config.crypto_epoch=crypto;
#ifdef WS63_AUDIO_VENDOR_FT2
        plan->config.phy_profile=refresh_case==18?WS63_IOB_PHY_GFSK2M:WS63_IOB_PHY_FT2_2M_MCS6;
        plan->config.role=(uint8_t)(refresh_case==19?0:p->reference.role);
#else
        plan->config.phy_profile=WS63_IOB_PHY_GFSK2M;
        plan->config.role=p->reference.role;
#endif
        if(starts==1) {
            if(refresh_case!=4)++parent.reference.sequence;
            parent.reference.remote_tick+=80;
            parent.reference.local_tick+=80;
            parent.reference.local_fine_us=1;
            if(refresh_case==5)current->stop_requested=1;
            if(refresh_case!=6)start_result=AUDIO_OK;
            live=retain;
            return AUDIO_E_STALE;
        }
        assert(p->reference.sequence==167 && p->reference.remote_tick==51600 && p->reference.local_fine_us==1);
    }
#endif
    live=start_result==AUDIO_OK || retain;return start_result;
}
audio_result ws63_native_iob_poll(void)
{
    if(close_in_poll) {
        close_in_poll=0;
        assert(ws63_native_channel_poll(current)==AUDIO_E_CONTEXT);
        assert(ws63_native_channel_close(current,current->epoch,0x16,1)==AUDIO_OK);
    }
    return AUDIO_OK;
}
audio_result ws63_native_iob_stop(uint16_t h,uint32_t gen,uint8_t reason,int signal)
{ assert(h==3 && gen==11 && reason==0x16 && signal==parent_alive);++stops;return stop_result; }
audio_result ws63_native_iob_observed(uint16_t h,uint32_t gen,ws63_native_iob_observation *out)
{ assert(h==3 && gen==11);if(!valid_frame)return AUDIO_E_BUSY;*out=(ws63_native_iob_observation){.generation=11};return AUDIO_OK; }
audio_result ws63_native_iob_unbind(uint16_t h)
{ assert(h==3 && !live);++unbinds;return tx_attached?AUDIO_E_BUSY:AUDIO_OK; }
static audio_iob_wire wire={.first_sdu=320};
static void reset(ws63_native_channel *c)
{
    memset(c,0,sizeof(*c));current=c;now=100;tid=15;irq=live=tx_attached=valid_frame=retain=close_in_poll=0;
#ifdef WS63_AUDIO_VENDOR_INSTALL
    recaptures=0;refresh_case=0;
#endif
    starts=stops=unbinds=0;crypto_consumed=precheck_mapping_change=0;parent_alive=1;parent_result=start_result=translate_result=stop_result=AUDIO_OK;
    terminal_flags=3;terminal_result=AUDIO_OK;
    assert(!irq_depth);terminal_transition=transition_pending=transitions=0;transition_flags=0;
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
    control_calls=0;
#endif
    reap_result=AUDIO_OK;reaps=0;
    parent=(ws63_iob_parent){.acb=1,.reference={.generation=11},.peer={1,2,3,4,5,6}};
    parent_delay=reference_future=last_translate_time=0;check_projection=refresh_stamp=0;
    memset(&publication,0,sizeof(publication));construction_precheck=AUDIO_OK;
    installed=scheduled=0;native_status=0;construction_time=0;
}
static void open_ready(ws63_native_channel *c)
{
    assert(ws63_native_channel_open(c,1,&wire,&parent)==AUDIO_OK && !starts && !c->owned);
    assert(ws63_native_channel_poll(c)==AUDIO_E_BUSY && starts==1 && c->owned && c->state==WS63_CHANNEL_ACQUIRING);
    valid_frame=1;assert(ws63_native_channel_poll(c)==AUDIO_OK && c->state==WS63_CHANNEL_LINK_READY);
}
static void clock_retry_cases(void)
{
    for(unsigned bad=0;bad<13;bad++) {
        ws63_native_channel c;reset(&c);
        assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
        const uint64_t deadline=c.deadline_us;
        start_result=AUDIO_E_TIMEOUT;installed=1;native_status=bad==0?31:-1;
        publication=(ws63_iob_publication_observation){.checks=1,.stage=WS63_PUBLISH_CLOCK,.current_reference=77};
        switch(bad) {
        case 1:retain=1;break;
        case 2:crypto_consumed=1;break;
        case 3:scheduled=1;break;
        case 4:publication.published=1;break;
        case 5:publication.stage=WS63_PUBLISH_MAP;break;
        case 6:construction_precheck=AUDIO_E_STALE;break;
        case 7:native_status=0;break;
        case 8:construction_time=(int64_t)(deadline-now);break;
        case 9:construction_time=-1;break;
        case 12:c.clock_retry.count=UINT32_MAX;break;
        }
        audio_result r=ws63_native_channel_poll(&c);
        if(bad>=1 && bad<=9) {
            assert(r==(bad==9?AUDIO_E_DATA:AUDIO_E_TIMEOUT) && c.state==WS63_CHANNEL_FAULTED &&
                !c.clock_retry.count && c.owned==(bad==1));continue;
        }
        if(bad==12) {assert(r==AUDIO_E_RESOURCE && c.clock_retry.count==UINT32_MAX);continue;}
        assert(r==AUDIO_E_BUSY && c.state==WS63_CHANNEL_OPENING && !c.owned && !c.fault &&
            c.clock_retry.count==1 && c.clock_retry.result==AUDIO_E_TIMEOUT && c.clock_retry.reference==77 &&
            c.clock_retry.stage==WS63_PUBLISH_CLOCK && c.clock_retry.native_status==native_status && c.clock_retry.handle==3 && c.clock_retry.first_us==now &&
            c.clock_retry.deadline_us==deadline && c.deadline_us==deadline && c.build.admission==AUDIO_E_TIMEOUT);
        if(bad==10) {
            assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_CANCELLED);
            assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && starts==1);continue;
        }
        if(bad==11) {
            now=deadline;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && starts==1);continue;
        }
        uint64_t first=c.clock_retry.first_us;++now;
        assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.clock_retry.count==2 &&
            c.clock_retry.first_us==first && c.clock_retry.last_us==now);
        start_result=AUDIO_OK;
        assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.owned && c.deadline_us==deadline);
        valid_frame=1;assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.clock_retry.count==2 &&
            c.state==WS63_CHANNEL_LINK_READY && !c.fault && c.clock_retry.result==AUDIO_E_TIMEOUT);
    }
}
static void configured_resource_wait_cases(void)
{
    ws63_native_channel c;reset(&c);open_ready(&c);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    const uint64_t local_deadline=c.deadline_us;live=0;reap_result=AUDIO_E_BUSY;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.owned && !c.native_retired && !c.fault && !unbinds && reaps==1);
    ++now;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.deadline_us==local_deadline && !c.native_retired && !unbinds);
    reap_result=AUDIO_OK;assert(ws63_native_channel_poll(&c)==AUDIO_OK && !c.owned && c.native_retired && c.state==WS63_CHANNEL_CLOSED);
    reset(&c);open_ready(&c);live=0;reap_result=AUDIO_E_BUSY;uint64_t detected=now;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.stop_requested && !c.native_retired && !c.fault);
    assert(c.deadline_us==detected+2000000u && !unbinds);
    now=c.deadline_us-1;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.deadline_us==detected+2000000u);
    ++now;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.owned && !c.native_retired && c.state==WS63_CHANNEL_FAULTED && !unbinds);
    reap_result=AUDIO_OK;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && !c.owned && c.native_retired && c.state==WS63_CHANNEL_FAULTED);
    reset(&c);open_ready(&c);live=0;reap_result=AUDIO_E_STALE;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_STALE && c.owned && !c.native_retired && !unbinds);
}
static void terminal_snapshot_race_cases(void)
{
    /* Remote terminate and local ACK after STOP submission: the old reader
     * combined a stale terminal=0 with new env=NULL and falsely CANCELLED.
     * Both sides of that snapshot must instead precede or follow teardown. */
    for(unsigned local=0;local<2;++local) {
        ws63_native_channel c;reset(&c);open_ready(&c);
        if(local) {
            assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
            assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.stop_submitted);
        }
        terminal_flags=0;transition_flags=(uint8_t)(local?2:1);terminal_transition=1;
        uint64_t deadline=c.deadline_us;
        assert(ws63_native_channel_poll(&c)==(local?AUDIO_E_BUSY:AUDIO_OK));
        assert(transitions==1 && !live && !irq_depth && c.owned && !c.native_retired && !c.fault && !reaps && !unbinds);
        assert(c.deadline_us==deadline);
        assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.state==WS63_CHANNEL_CLOSED &&
            !c.owned && c.native_retired && reaps==1 && unbinds==1 && !irq_depth);
    }
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
    {
    ws63_native_channel c;reset(&c);open_ready(&c);
    terminal_flags=0;transition_flags=1;terminal_transition=1;
    assert(ws63_native_channel_poll_control(&c)==AUDIO_OK && !c.fault && c.owned);
    assert(transitions==1 && !irq_depth && !live);
    assert(ws63_native_channel_poll_control(&c)==AUDIO_OK && !c.owned && c.native_retired);
    }
#endif
    for(unsigned local=0;local<2;++local) {
        ws63_native_channel c;reset(&c);open_ready(&c);
        if(local) {
            assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
            assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY);
        }
        /* A coherent snapshot is not permission to heal missing receipts. */
        live=0;terminal_flags=(uint8_t)(local?1:2);
        assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.native_retired && !c.owned && !irq_depth);
    }
}
#ifdef WS63_AUDIO_IOB_UPDATE_EMPTY
static void initial_plan_history(void)
{
    ws63_native_channel c;reset(&c);wire.instant=80;open_ready(&c);
    assert(c.initial_plan.captured && c.initial_plan.installation==4 && c.initial_plan.wire.instant==80);
    c.wire.instant=160;c.plan.config.sed_map[0]=0x3e;c.plan.config.reservation_ticks=50;
    assert(ws63_native_channel_poll(&c)==AUDIO_OK);
    assert(c.initial_plan.wire.instant==80 && !c.initial_plan.sed_map[0] && !c.initial_plan.reservation_ticks);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);live=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.state==WS63_CHANNEL_CLOSED && c.initial_plan.captured);
    assert(ws63_native_channel_open(&c,2,&wire,&parent)==AUDIO_OK && !c.initial_plan.captured);
    start_result=AUDIO_E_BUSY;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.initial_plan.captured);
    start_result=AUDIO_E_DATA;retain=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_DATA && c.initial_plan.captured && c.initial_plan.installation==4);
    wire.instant=0; /* restore the deliberately minimal native-boundary fixture */
}
#endif
#ifdef WS63_AUDIO_VENDOR_INSTALL
/* TAIL first reference, remote and instant. The sub-tick change and
 * subsequent parent capture are model inputs, not measured drift. */
static void vendor_mapping_refresh(void)
{
#ifdef WS63_AUDIO_VENDOR_FT2
    enum { cases=19 }; /* also reject another PHY or config role */
#else
    enum { cases=17 };
#endif
    for(int scenario=1;scenario<=cases;++scenario) {
        ws63_native_channel c;reset(&c);
        audio_iob_wire request=wire;request.instant=51720;
        parent.reference=(audio_radio_reference){.generation=11,.sequence=166,.remote_tick=51520,
            .local_tick=71035,.interval_ticks=80,.observed_us=99,.role=1};
        check_projection=1;
        assert(ws63_native_channel_open_secure(&c,1,&request,&parent)==AUDIO_OK);
        uint64_t deadline=c.deadline_us;
        refresh_case=scenario;start_result=AUDIO_E_STALE;native_status=-1;installed=1;
        publication=(ws63_iob_publication_observation){.checks=1,.stage=WS63_PUBLISH_REFERENCE,
            .reason=WS63_REFERENCE_MAPPING,.expected_reference=166,.current_reference=167,
            .expected_coarse=71235,.projected_coarse=71235,.projected_fine=1};
        switch(scenario) {
            case 7: publication.published=1;break;
            case 8: scheduled=1;break;
            case 9: retain=1;break;
            case 10: crypto_consumed=1;break;
            case 11: publication.projected_fine=0;break;
            case 12: publication.current_reference=166;break;
            case 13: publication.reason=WS63_REFERENCE_FIRST_MAP;break;
            case 14: construction_time=1500000;break;
            case 15: construction_time=-1;break;
            case 16: publication.checks=2;break;
            case 17: construction_precheck=AUDIO_E_STALE;break;
        }
        audio_result rc=ws63_native_channel_poll(&c);
        assert(!c.polling && c.first_failed_start.attempt==1 && c.first_failed_start.result==AUDIO_E_STALE);
        assert(c.deadline_us==deadline && c.wire.instant==51720 && c.crypto_epoch==1 && c.epoch==1);
        if(scenario<=4 || scenario==6)assert(recaptures==1 && c.refresh.entered_us==100);
        else assert(!recaptures && !c.refresh.entered_us && starts==1);
        switch(scenario) {
            case 1:
                assert(rc==AUDIO_E_BUSY && starts==2 && c.owned && c.state==WS63_CHANNEL_ACQUIRING);
                assert(c.refresh.expected_fine==0 && c.refresh.projected_fine==1 && c.refresh.reference==167);
                break;
            case 2:
                assert(rc==AUDIO_E_BUSY && starts==1 && !c.refresh.reference);
                assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && recaptures==2 && starts==1);
                break;
            case 3: case 4: case 10: assert(rc==AUDIO_E_STALE && !c.owned && c.needs_parent_close);break;
            case 6: assert(rc==AUDIO_E_BUSY && !c.owned && starts==2);break;
            case 9: assert(c.owned && c.fault==AUDIO_E_STALE);break;
            case 14: assert(rc==AUDIO_E_TIMEOUT);break;
            case 15: assert(rc==AUDIO_E_DATA);break;
        }
    }
}
static void vendor_first_start(void)
{
    ws63_native_channel c;reset(&c);
    /* Only the final remote tick and instant come from the failed trial.
     * Earlier LEAD rejection is a model; the old firmware did not save it. */
    audio_iob_wire request=wire;request.instant=50760;
    parent.reference=(audio_radio_reference){.generation=11,.sequence=137,.remote_tick=50640,
        .local_tick=70332,.interval_ticks=80,.observed_us=99,.role=1};
    check_projection=1;
    assert(ws63_native_channel_open(&c,1,&request,&parent)==AUDIO_OK);
    const uint64_t deadline=c.deadline_us;
    parent_result=AUDIO_E_BUSY;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.preflight.checks && !c.first_failed_start.attempt);
    parent_result=AUDIO_OK;
    start_result=AUDIO_E_STALE;native_status=31;installed=1;
    publication=(ws63_iob_publication_observation){.checks=1,.stage=WS63_PUBLISH_LEAD,
        .current_reference=137,.anchor=70448,.clock=70368,.lead=80};
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.owned && !c.fault);
    const ws63_open_first_attempt first=c.first_failed_start;
    assert(first.attempt==1 && first.reference==137 && first.remote_tick==50640 && first.sampled_us==100 &&
        first.current_reference==137 && first.prechecked && !first.precheck_reason && first.checks==1 &&
        first.stage==WS63_PUBLISH_LEAD && first.anchor==70448 && first.clock==70368 && first.lead==80 &&
        first.native_status==31 && first.result==AUDIO_E_STALE && first.admission==AUDIO_E_STALE &&
        first.installed && !first.scheduled && !first.published && !first.retained && !first.crypto_consumed);
    parent.reference.sequence++;parent.reference.remote_tick+=80;parent.reference.local_tick+=80;
    publication.clock+=70;publication.lead=10;publication.current_reference++;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.build.publication.lead==10);
    parent.reference.sequence++;parent.reference.remote_tick+=80;parent.reference.local_tick+=80;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_ARGUMENT && starts==2 && !c.owned && c.needs_parent_close);
    assert(c.preflight.checks==3 && c.preflight.result==AUDIO_E_ARGUMENT && c.preflight.reference==139 &&
        c.parent.reference.remote_tick==50800 && c.wire.instant==50760 && c.deadline_us==deadline &&
        !c.build.publication.checks && !c.build.generation && !c.reference_retries && !c.clock_retry.count);
    assert(c.first_failed_start.attempt==1 && c.first_failed_start.lead==80 && c.first_failed_start.reference==137);

    /* A retried first-map failure must survive successful admission and
     * retirement but not the next OPEN, even on the same parent. */
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    start_result=AUDIO_E_STALE;precheck_mapping_change=2;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.first_failed_start.checks &&
        c.first_failed_start.prechecked && c.first_failed_start.precheck_reason==WS63_REFERENCE_FIRST_MAP);
    start_result=AUDIO_OK;precheck_mapping_change=0;valid_frame=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.owned && c.first_failed_start.attempt==1);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1);
    live=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.first_failed_start.attempt==1 && !c.owned);
    assert(ws63_native_channel_open(&c,2,&wire,&parent)==AUDIO_OK && !c.first_failed_start.attempt);
}
#endif
int main(void)
{
#ifdef WS63_AUDIO_VENDOR_INSTALL
    vendor_mapping_refresh();
    vendor_first_start();
#endif
#ifdef WS63_AUDIO_IOB_UPDATE_EMPTY
    initial_plan_history();
#endif
    configured_resource_wait_cases();
    terminal_snapshot_race_cases();
    clock_retry_cases();
    ws63_native_channel c;reset(&c);
    assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    start_result=AUDIO_E_STALE;precheck_mapping_change=2;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.reference_retries && !c.fault && !c.owned);
    reset(&c);
    assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    uint64_t retry_deadline=c.deadline_us;start_result=AUDIO_E_STALE;precheck_mapping_change=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.fault && !c.owned &&
        c.reference_retries==1 && c.first_reference_retry.expected_fine==102 && c.first_reference_retry.projected_fine==101 &&
        c.deadline_us==retry_deadline && c.epoch==1 && c.wire.first_sdu==320);
    start_result=AUDIO_OK;precheck_mapping_change=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.owned && c.reference_retries==1 &&
        c.deadline_us==retry_deadline);
    reset(&c);
#ifdef WS63_AUDIO_PCM_DUE_PRIORITY
    assert(ws63_native_channel_poll_control(&c)==AUDIO_E_BUSY && !control_calls && !starts);
    open_ready(&c);unsigned old_starts=starts;
    assert(ws63_native_channel_poll_control(&c)==AUDIO_OK && control_calls==1 && starts==old_starts);
    irq=1;assert(ws63_native_channel_poll_control(&c)==AUDIO_E_CONTEXT);irq=0;
    c.polling=1;assert(ws63_native_channel_poll_control(&c)==AUDIO_E_CONTEXT);c.polling=0;
    c.stop_requested=1;assert(ws63_native_channel_poll_control(&c)==AUDIO_E_BUSY && control_calls==1);
    c.stop_requested=0;terminal_result=AUDIO_E_DATA;
    assert(ws63_native_channel_poll_control(&c)==AUDIO_E_DATA && c.owned && !c.native_retired);
    reset(&c);
#endif
    /* Reproduce actual time validation, not a mock accepting a future cache
     * observation. Parent capture may advance TCXO after poll's entry clock. */
    parent.reference=(audio_radio_reference){.generation=11,.sequence=1,.remote_tick=1000,
        .local_tick=1000,.interval_ticks=80,.observed_us=now};
    assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    parent_delay=5;refresh_stamp=check_projection=1;
    audio_result timing=ws63_native_channel_poll(&c);
    if(timing!=AUDIO_E_BUSY)fprintf(stderr,"parent snapshot timing: translate_now=%llu reference_observed=%llu actual_now=%llu result=%d\n",
        (unsigned long long)last_translate_time,(unsigned long long)parent.reference.observed_us,(unsigned long long)now,timing);
    assert(timing==AUDIO_E_BUSY && starts==1 && c.owned);
    assert(last_translate_time==105 && c.preflight.checks==1 && c.preflight.reference==1 &&
        c.preflight.entered_us==100 && c.preflight.observed_us==105 &&
        c.preflight.sampled_us==105 && c.preflight.result==AUDIO_OK);
    /* Crossing the original absolute deadline while capturing a parent must
     * not grant a fresh deadline or start the native scheduler. */
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    uint64_t original_deadline=c.deadline_us;
    parent_delay=c.deadline_us-now+1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && !starts);
    assert(c.deadline_us==original_deadline && c.preflight.result==AUDIO_E_TIMEOUT);
    /* Fresh clock sampling still rejects genuinely future/old references. */
    for(unsigned stale=0;stale<2;stale++) {
        reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
        parent.reference=(audio_radio_reference){.generation=11,.sequence=1,.remote_tick=1000,
            .local_tick=1000,.interval_ticks=80,.observed_us=1};
        check_projection=1;parent_delay=stale?100001:5;
        refresh_stamp=!stale;reference_future=1;
        assert(ws63_native_channel_poll(&c)==AUDIO_E_STALE && !starts);
        assert(c.preflight.result==AUDIO_E_STALE);
    }
    reset(&c);
    const audio_result transient[]={AUDIO_E_BUSY,AUDIO_E_STALE};
    for(unsigned i=0;i<2;i++)for(int consumed=0;consumed<2;consumed++) {
        reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
        start_result=transient[i];crypto_consumed=consumed;
        audio_result expected=consumed?(start_result==AUDIO_E_BUSY?AUDIO_E_STATE:start_result):AUDIO_E_BUSY;
        assert(ws63_native_channel_poll(&c)==expected && starts==1 && !c.owned);
        assert(c.build.admission==start_result && c.build.crypto_consumed==consumed);
        assert(ws63_native_channel_poll(&c)==expected);
        assert(starts==(consumed?1u:2u));
        if(consumed)assert(c.state==WS63_CHANNEL_FAULTED && c.needs_parent_close);
        else assert(c.state==WS63_CHANNEL_OPENING && !c.needs_parent_close);
    }
    reset(&c);
    c.state=WS63_CHANNEL_CLOSED;c.epoch=4;c.task=15;c.generation=11;
    c.wire=wire;c.parent=parent;
    ws63_native_channel before=c;
    translate_result=AUDIO_E_RESOURCE;
    assert(ws63_native_channel_open(&c,5,&c.wire,&c.parent)==AUDIO_E_RESOURCE);
    assert(!memcmp(&c,&before,sizeof(c))); /* no half-published owner */
    translate_result=AUDIO_OK;
    assert(ws63_native_channel_open(&c,5,&c.wire,&c.parent)==AUDIO_OK);
    assert(c.epoch==5 && c.plan.config.generation==11 && !c.owned && !starts);
    assert(!memcmp(&c.wire,&before.wire,sizeof(c.wire)) && !memcmp(&c.parent,&before.parent,sizeof(c.parent)));
    reset(&c);open_ready(&c);
    now+=10000000;assert(ws63_native_channel_poll(&c)==AUDIO_OK && !stops); /* no automatic stop */
    assert(ws63_native_channel_close(&c,0,0x16,1)==AUDIO_E_STALE);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK && !stops);
    uint64_t deadline=c.deadline_us;++now;
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_BUSY && c.deadline_us==deadline);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1 && c.owned);
    live=0;tx_attached=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && c.native_retired && c.owned);
    tx_attached=0;assert(ws63_native_channel_poll(&c)==AUDIO_OK && !c.owned && c.state==WS63_CHANNEL_CLOSED);
    assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_E_STALE);
    assert(ws63_native_channel_open(&c,2,&wire,&parent)==AUDIO_OK); /* same parent, new operation epoch */
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_STALE);
    assert(ws63_native_channel_close(&c,2,0x16,1)==AUDIO_E_CANCELLED && c.needs_parent_close);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && starts==1 && c.state==WS63_CHANNEL_FAULTED);

    reset(&c);open_ready(&c);assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    stop_result=AUDIO_E_RESOURCE;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !c.stop_submitted);
    stop_result=AUDIO_OK;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==2);
    now=c.deadline_us;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.owned);
    live=0;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && !c.owned && c.state==WS63_CHANNEL_FAULTED);
    assert(ws63_native_channel_open(&c,2,&wire,&parent)==AUDIO_E_BUSY); /* no success after late cleanup */

    reset(&c);open_ready(&c);assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    live=0;now=c.deadline_us;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.state==WS63_CHANNEL_FAULTED);
    reset(&c);open_ready(&c);live=0; /* remote stop, no local stop signal */
    assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.state==WS63_CHANNEL_CLOSED && !stops);
    reset(&c);open_ready(&c);live=0;terminal_flags=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.state==WS63_CHANNEL_FAULTED && !c.owned);
    reset(&c);open_ready(&c);terminal_result=AUDIO_E_DATA;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_DATA && c.owned);
    reset(&c);open_ready(&c);assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    live=0;terminal_flags=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.state==WS63_CHANNEL_FAULTED && !c.owned);
    reset(&c);open_ready(&c);parent_alive=0;
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1);
    live=0;assert(ws63_native_channel_poll(&c)==AUDIO_OK && c.state==WS63_CHANNEL_CLOSED);

    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    start_result=AUDIO_E_STATE;retain=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_STATE && c.owned);
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_STATE && stops==1);live=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_STATE && !c.owned);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    parent.peer[0]^=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_STALE && !starts && c.needs_parent_close);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    parent_result=AUDIO_E_STALE;assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && !starts);
    now=c.deadline_us;assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && !starts);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY);now=c.deadline_us;valid_frame=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_TIMEOUT && c.state==WS63_CHANNEL_FAULTED && c.owned);
    reset(&c);assert(ws63_native_channel_open(&c,1,&wire,&parent)==AUDIO_OK);
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY);live=0;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_CANCELLED && c.state==WS63_CHANNEL_FAULTED);
    reset(&c);open_ready(&c);close_in_poll=1;
    assert(ws63_native_channel_poll(&c)==AUDIO_E_BUSY && stops==1); /* async close in RX callback */
    irq=1;assert(ws63_native_channel_poll(&c)==AUDIO_E_CONTEXT);irq=0;tid=16;
    assert(ws63_native_channel_close(&c,1,0x16,1)==AUDIO_E_CONTEXT);
    puts("Native channel request/completion/retention models passed; no RF or service OPEN claim");return 0;
}
