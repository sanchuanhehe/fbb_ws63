#include <assert.h>
#include "peer_configure.c"
#ifdef HI3372_PEER_CONTROL
#include "peer_local_audio.c"
static bool auth_ok=true;
int osal_in_interrupt(void) { return 0; }
bool hi3372_control_authorized_locked(uint32_t generation,uint16_t conn)
{ return auth_ok && generation==9 && conn==12; }
bool hi3372_control_handles_locked(uint32_t generation,uint16_t conn,uint16_t *method,uint16_t ap[2])
{
    assert(hi3372_control_authorized_locked(generation,conn));
    *method=27;ap[0]=24;ap[1]=26;return true;
}
#endif

static unsigned mode, calls;
#ifdef HI3372_NATIVE_MEDIA
/* Keep a..r and their binary snapshots stable. These cases each use a
 * separate process, including a new SDK dispatch and a fresh clock. */
enum {
    START_FRESH=38, START_REFUSED, START_SILENT, START_WRONG_AP, START_DUPLICATE,
    START_UNAUTHORIZED, START_EXPIRED, START_CHANGED_MEMBER, START_LATE,
    START_REVERSE, START_NO_PATH, START_SECOND_SILENT, START_OTHER_REASON,
    START_LOCAL_FAILURE, START_OLD_REPLY, START_RECHECK_EXPIRED, START_CLOCK_BACK
};
static bool pending_icb,pending_stop;
static bool remove_failure,cancel_rejected;
static unsigned cancel_calls;
static bool before_issue,during_issue,reverse_received;
enum stop_case {
    STOP_DEFAULT, FREE_BEFORE, FREE_AT, FREE_LATE, FREE_NO_CLOCK, FREE_CLOCK_BACK,
    FREE_LAST_SLEEP, DRAIN_BEFORE, DRAIN_AT, DRAIN_LATE
};
static enum stop_case stop_case;
static uint32_t sink_pause_us;
static bool sink_preempted,sink_clock_back;
static enum sink_loss { NO_LOSS, LOSS_FIRST, LOSS_TAIL, LOSS_DRAIN, LOSS_FINAL } sink_loss;
static enum { SAME_STOP, STALE_STOP, FOREIGN_STOP, EXPIRED_STOP } stop_guard;
static bool loss_injected, loss_drained;
static unsigned drain_clocks;
/* Let both builds start inbound data with local TX so the last slot
 * is consumed during STOP on the same absolute axis. */
static bool sink_clock_case(void) { return sink_pause_us || sink_clock_back; }
static enum { SINK_DEFAULT, SINK_FUTURE, SINK_RETRY, SINK_EDGE, SINK_CANCEL, SINK_LAST } sink_case;
static enum method_delay { ON_TIME, BEFORE_LIMIT, AT_LIMIT, AFTER_LIMIT, SLOW_WAKE, BACKSTEP, BEFORE_LOCK } method_delay;
static uint8_t delayed_method;
#ifdef HI3372_MEDIA_RESTART
static const char *restart_scenario;
static bool testing(const char *s) { return restart_scenario && !strcmp(s,restart_scenario); }
#endif
static unsigned media_scenario(const char *name)
{
#ifdef HI3372_MEDIA_RESTART
    if(!strncmp(name,"restart-",8)) {
        restart_scenario=name+8;
        return 20;
    }
#endif
    if(!strcmp(name,"reverse-early") || !strcmp(name,"reverse-during")) {
        before_issue=!strcmp(name,"reverse-early");
        during_issue=!before_issue;
        return 20;
    }
    if(!strcmp(name,"path-remove") || !strcmp(name,"path-cancel-failed") ||
       !strcmp(name,"path-rollback")) {
        remove_failure=true;
        cancel_rejected=!strcmp(name,"path-cancel-failed");
        return !strcmp(name,"path-rollback")?17:20;
    }
    static const struct { const char *member,*parent; enum sink_loss when; } losses[]={
        {"sink-down", "sink-parent", LOSS_FIRST}, {"tail-down", "tail-parent", LOSS_TAIL},
        {"drain-down","drain-parent",LOSS_DRAIN}, {"final-down","final-parent",LOSS_FINAL}
    };
    for(unsigned i=0;i<sizeof(losses)/sizeof(*losses);++i) {
        bool parent=!strcmp(name,losses[i].parent);
        if(parent || !strcmp(name,losses[i].member)) {
            sink_loss=losses[i].when;
            return parent?31:33;
        }
    }
    if(!strcmp(name,"tail-stale"))stop_guard=STALE_STOP;
    if(!strcmp(name,"tail-other"))stop_guard=FOREIGN_STOP;
    if(!strcmp(name,"tail-late"))stop_guard=EXPIRED_STOP;
    if(stop_guard) { sink_loss=LOSS_TAIL;return 33; }
    static const struct { const char *name; uint8_t opcode; enum method_delay delay; } delayed[]={
        {"open-before",AUDIO_AS_OPEN,BEFORE_LIMIT}, {"open-at",AUDIO_AS_OPEN,AT_LIMIT},
        {"open-after",AUDIO_AS_OPEN,AFTER_LIMIT}, {"stop-before",AUDIO_AS_STOP,BEFORE_LIMIT},
        {"stop-at",AUDIO_AS_STOP,AT_LIMIT}, {"stop-after",AUDIO_AS_STOP,AFTER_LIMIT},
        {"stop-wake",AUDIO_AS_STOP,SLOW_WAKE}, {"stop-back",AUDIO_AS_STOP,BACKSTEP},
        {"stop-publish",AUDIO_AS_STOP,BEFORE_LOCK},
        {"release-before",AUDIO_AS_RELEASE,BEFORE_LIMIT}, {"release-at",AUDIO_AS_RELEASE,AT_LIMIT},
        {"release-after",AUDIO_AS_RELEASE,AFTER_LIMIT}
    };
    for(unsigned i=0;i<sizeof(delayed)/sizeof(*delayed);++i)
        if(!strcmp(delayed[i].name,name)) {
            delayed_method=delayed[i].opcode;
            method_delay=delayed[i].delay;
            return 20;
        }
    if(!strcmp(name,"sink-before"))sink_pause_us=PERIOD_US-1;
    if(!strcmp(name,"sink-at"))sink_pause_us=PERIOD_US;
    if(!strcmp(name,"sink-after"))sink_pause_us=PERIOD_US+1;
    sink_clock_back=!strcmp(name,"sink-clock-back");
    if(sink_clock_case())return 20;
    if(!strcmp(name,"sink-future"))sink_case=SINK_FUTURE;
    if(!strcmp(name,"sink-retry"))sink_case=SINK_RETRY;
    if(!strcmp(name,"sink-edge"))sink_case=SINK_EDGE;
    if(!strcmp(name,"sink-cancel"))sink_case=SINK_CANCEL;
    if(!strcmp(name,"sink-last"))sink_case=SINK_LAST;
    if(sink_case)return 27; /* end the source with the existing SDK refusal */
    static const char *const clocks[]={
        "free-before","free-at","free-late","free-no-clock","free-clock-back",
        "free-last-sleep","drain-before","drain-at","drain-late"
    };
    _Static_assert(sizeof(clocks)/sizeof(*clocks)==DRAIN_LATE,"STOP case table");
    for(unsigned i=0;i<sizeof(clocks)/sizeof(*clocks);++i)
        if(!strcmp(clocks[i],name)) {
            stop_case=(enum stop_case)(i+1);
            return stop_case>=DRAIN_BEFORE?37:34;
        }
    static const char *const names[]={
        "fresh","refused","silent","wrong-ap","duplicate","unauthorized","expired",
        "changed-member","late","reverse","no-path","second-silent","other-reason",
        "local-failure","old-reply","recheck-expired","start-clock-back"
    };
    _Static_assert(sizeof(names)/sizeof(*names)==START_CLOCK_BACK-START_FRESH+1,
                   "START case table");
    pending_stop=!strcmp(name,"pending-stop");
    if(pending_stop || !strcmp(name,"pending-success") || !strcmp(name,"pending-failed")) {
        pending_icb=true;
        return !strcmp(name,"pending-failed")?23:20;
    }
    if(name[0]>='a' && name[0]<='r' && !name[1])return 20+name[0]-'a';
    for(unsigned i=0;i<sizeof(names)/sizeof(*names);++i)
        if(!strcmp(names[i],name))return START_FRESH+i;
    assert(0 && "unknown media scenario");
    return 0;
}
static uint64_t tick=10000;
static unsigned starts, path_rechecks;
#endif
#ifdef HI3372_NATIVE_ISO_GROUP
bool hi3372_peer_iso_group_ids(uint32_t gen,uint16_t conn,uint8_t *set,uint8_t *group)
{
    assert(gen==9 && conn==12);
    *set=8;
    *group=0;
    return true;
}
#endif
#ifdef HI3372_NATIVE_OPEN_CONTROL
static unsigned members_started, members_retired;
#ifdef HI3372_NATIVE_HOST_SDU
static unsigned path_opened, path_closed;
#ifdef HI3372_PEER_CONTROL
bool hi3372_peer_iso_paths_current(uint32_t gen,uint16_t conn,uint8_t set,uint8_t slot,uint16_t *member)
{
    assert(gen==9 && conn==12 && set==8 && !slot && path_opened && !path_closed);
    *member=0xa2;
#ifdef HI3372_MEDIA_RESTART
    if(stats.stopped && testing("changed"))*member=0xa3;
#endif
#ifdef HI3372_NATIVE_MEDIA
    if(mode>=START_FRESH && starts) {
        ++path_rechecks;
        /* The native lookup can cease to match between AS transactions.
         * Do not overwrite the original member in the local proof. */
        if(mode==START_CHANGED_MEMBER)*member=0xa3;
        if(mode==START_RECHECK_EXPIRED)tick+=2000000;
        if(mode==START_NO_PATH)return false;
    }
#endif
    return mode!=19;
}
#endif
bool hi3372_peer_iso_paths_open(uint32_t gen,uint16_t conn)
{
    assert(gen==9 && conn==12 && channel_record.member_up && !path_opened && calls==1);
#ifdef HI3372_NATIVE_MEDIA
    if(before_issue)reverse_received=true;
#endif
    ++path_opened;
    return mode!=17;
}
bool hi3372_peer_iso_paths_close(uint32_t gen,uint16_t conn)
{
    assert(gen==9 && conn==12 && path_opened==1 && !path_closed);
#ifndef HI3372_NATIVE_MEDIA
    assert(calls==1);
#endif
#ifdef HI3372_PEER_CONTROL
    if(mode==17 || mode==19)assert(!proof.associated && !session.owner.associated);
    else assert(proof.associated==3 && session.owner.associated==3 && proof.member==0xa2);
#ifdef HI3372_NATIVE_MEDIA
    assert(!session.owner.streaming);
#else
    assert(!session.owner.streaming && !session.owner.media_enabled);
#endif
#endif
    ++path_closed;
#ifdef HI3372_NATIVE_MEDIA
    if(remove_failure)return false;
#endif
    return mode!=18;
}
#endif
bool hi3372_peer_iso_member_open(uint32_t gen,uint16_t conn)
{
    assert(gen==9 && conn==12 && channel_record.opened);
    ++members_started;
    return mode!=16;
}
bool hi3372_peer_iso_member_retire(uint32_t gen,uint16_t conn)
{
    assert(gen==9 && conn==12);
    ++members_retired;
    return mode!=15 && mode!=16;
}
#endif
#ifdef HI3372_CONFIGURE_SINK
static uint8_t seen_media;
uint8_t hi3372_source_identity_observed(uint32_t gen,uint16_t conn)
{ assert(gen==9 && conn==12);return seen_media; }
#endif
unsigned osal_irq_lock(void)
{
#ifdef HI3372_RX_LEAD
    /* A lead read immediately before publication must still see a whole
     * callback classification, including on the 40th matching ICB. */
    assert(stats.callbacks==stats.valid+stats.invalid+stats.repeat);
#endif
    return 0;
}
void osal_irq_restore(unsigned key) { assert(!key); }
#ifdef HI3372_NATIVE_MEDIA
#include "test_peer_media.h"
/* Reverse request lifecycle is tested separately against the real server. */
static bool reverse_busy;
bool hi3372_control_media_fault_closed_locked(uint32_t gen,uint16_t conn)
{ return gen==9 && conn==12 && !auth_ok && posted && !reverse_busy; }
static void check_fault_control(void)
{
    unsigned key=osal_irq_lock();
    assert(lost_paths_cancelled==local_gate);
    assert(!hi3372_configure_fault_closed_locked(8,12));
    assert(!hi3372_configure_fault_closed_locked(9,13));
    assert(hi3372_configure_fault_closed_locked(9,12)==(mode==31));
    if(mode==31) {
        assert(!methods.closed && methods.ran==(sink_loss>=LOSS_TAIL) && !record.active);
        reverse_busy=true;
        assert(!hi3372_configure_fault_closed_locked(9,12));
        reverse_busy=false;
        lost_paths_cancelled=false;
        assert(!hi3372_configure_fault_closed_locked(9,12));
        lost_paths_cancelled=true;
        channel_record.pending=AUDIO_AS_RELEASE;
        assert(!hi3372_configure_fault_closed_locked(9,12));
        channel_record.pending=0;
        channel_record.release.call_rc=0;
        assert(!hi3372_configure_fault_closed_locked(9,12));
        channel_record.release.call_rc=UINT32_MAX;
        methods.stopped=methods.remote_stop=1;
        assert(!hi3372_configure_fault_closed_locked(9,12));
        methods.stopped=methods.remote_stop=0;
        assert(hi3372_configure_fault_closed_locked(9,12));
    }
    osal_irq_restore(key);
}
#else
unsigned long osal_msleep(unsigned ms) { return ms; }
#endif
void uuid_setu2(sle_uuid_t *u,uint16_t n)
{
    memset(u,0,sizeof(*u));u->len=2;u->uuid[14]=(uint8_t)n;u->uuid[15]=(uint8_t)(n>>8);
}
bool hi3372_configure_link_locked(uint32_t gen,uint8_t client,uint16_t conn)
{
#ifdef HI3372_NATIVE_MEDIA
    /* The original service discovery can still be current after a separate
     * authorization check has failed. */
    if(!auth_ok && mode!=START_UNAUTHORIZED)return false;
#endif
    return gen==9 && client==2 && conn==12;
}
errcode_t ssapc_find_structure_all(uint8_t client,uint16_t conn,
    void (*cb)(uint8_t,uint16_t,uint8_t,native_summary *,errcode_t),bool fresh)
{
    assert(client==2 && conn==12 && fresh);
    native_member method={.handle=mode==1?45:42};
    uuid_setu2(&method.uuid,0x1017);
    native_summary results[]={{.first=40,.last=44,.method_count=1,.methods=&method},{.first=90,.last=94}};
    uuid_setu2(&results[0].uuid,0x0605);uuid_setu2(&results[1].uuid,0x0614);
    cb(client,conn+1,2,results,0);
    cb(client,conn,2,results,0);
    return 0;
}
errcode_t ssapc_find_structure(uint8_t client,uint16_t conn,native_find *p)
{
    assert(p->type==SSAP_FIND_TYPE_PROPERTY && p->start==90 && p->end==94);
    native_property prop={.handle=92};
    uuid_setu2(&prop.uuid,0x106f);
    hi3372_configure_property_locked(client,conn,&prop,0);
    native_completion complete={.type=SSAP_FIND_TYPE_PROPERTY};
    hi3372_configure_complete_locked(client,conn,&complete,SSAP_ERRCODE_ATTRIBUTE_NOT_FOUND);
    return 0;
}
errcode_t ssapc_read_req(uint8_t client,uint16_t conn,uint16_t handle,uint8_t type)
{
    assert(handle==92 && type==SSAP_PROPERTY_TYPE_VALUE);
    uint8_t media=mode==2?0:4;
    native_read p={.handle=handle,.type=type,.length=1,.value=&media};
    hi3372_configure_read_locked(client,conn,&p,0);
    return 0;
}
errcode_t ssapc_call_method_req(uint8_t client,uint16_t conn,native_method *p)
{
    ++calls;
    audio_as_request wire;
    assert(p->handle==42 && audio_as_decode_request(p->value,p->length,&wire)==AUDIO_OK);
#ifdef HI3372_NATIVE_OPEN_CONTROL
    if (mode>=10) {
#ifdef HI3372_NATIVE_MEDIA
        if(wire.opcode==AUDIO_AS_START || wire.opcode==AUDIO_AS_STOP)
            return method_media(client,conn,p);
        bool release=wire.opcode==AUDIO_AS_RELEASE;
#else
        bool release=calls==2;
#endif
        assert(wire.opcode==(release?AUDIO_AS_RELEASE:AUDIO_AS_OPEN) && wire.count==2);
        assert(p->length==(release?6:4));
        const uint8_t request[]={wire.opcode,2,3,release?1:2,2,1};
        assert(!memcmp(p->value,request,p->length));
        if (mode==12 && !release) return 0;
        uint8_t reply[]={wire.opcode,2,3,(!release && mode==11) || (release && mode==15)?12:0,2,0};
        native_method result={.handle=p->handle,.length=sizeof(reply),.value=reply};
#ifdef HI3372_NATIVE_MEDIA
        delay_response(wire.opcode);
#endif
        hi3372_configure_response(client,conn+(mode==13 && !release),&result);
        if (mode==14 && !release) hi3372_configure_response(client,conn,&result);
        memset(reply,0,sizeof(reply));
        return 0;
    }
#endif
    assert(wire.opcode==AUDIO_AS_CONFIGURE && wire.count==1);
    audio_as_iterator iter;
    audio_as_entry item;
    audio_as_iterate(&wire,&iter);
    assert(audio_as_next(&iter,&item)==AUDIO_OK);
#ifdef HI3372_CONFIGURE_SINK
    if(item.id==2) {
        assert(item.configuration[item.length-1]==29);
        uint8_t response[]={AUDIO_AS_CONFIGURE,1,2,mode==5?7:0};
        native_method reply={.handle=42,.length=sizeof(response),.value=response};
#ifndef HI3372_PEER_CONTROL
        hi3372_configure_response(client,conn+1,&reply);
#endif
        assert(sink_record.phase==SINK_CALL);
        if(mode==6)hi3372_configure_down_locked();
        else hi3372_configure_response(client,conn,&reply);
        return 0;
    }
#endif
    assert(item.id==3 && item.configuration[item.length-1]==4);
    uint8_t response[]={AUDIO_AS_CONFIGURE,1,3,mode==3?12:0};
    native_method reply={.handle=42,.length=sizeof(response),.value=response};
    hi3372_configure_response(client,conn+1,&reply);
    if(mode==4)hi3372_configure_down_locked();
    else hi3372_configure_response(client,conn,&reply);
    memset(response,0,sizeof(response));
    return 0;
}
#ifdef HI3372_NATIVE_MEDIA
int main(int argc,char **argv)
#else
int main(void)
#endif
{
#ifdef HI3372_PEER_CONTROL
    const audio_as_peer_endpoint remote_source={.ap=3,.ap_handle=43},remote_sink={.ap=2,.ap_handle=44};
#ifdef HI3372_NATIVE_MEDIA
    assert(argc==2);
    unsigned scenario=media_scenario(argv[1]);
    {
#else
    for(unsigned scenario=10;scenario<=19;++scenario) {
#endif
        /* Fresh boot per case. Source instance 4 and sink AP 2 are distinct
         * from the local media instance 29 and local 0605 method 27. */
        memset(&record,0,sizeof(record));memset(&sink_record,0,sizeof(sink_record));
        memset(&channel_record,0,sizeof(channel_record));memset(&proof,0,sizeof(proof));
        memset(&session,0,sizeof(session));
        calls=mode=path_opened=path_closed=members_started=members_retired=0;
        done=local_sink_accepted=local_source_accepted=false;
        uint8_t ap[128];uint16_t n=sizeof(ap);
        hi3372_configure_source(9,2,12,40,44,&remote_source);
        assert(record.phase==CONFIGURED && local_sink_accepted && !proof.published);
        assert(hi3372_local_ap_read_locked(9,12,2,ap,&n) && n==4 && ap[0]==2 && ap[1]==2);
        assert(!hi3372_local_ap_read_locked(8,12,2,ap,&n));
        seen_media=29;
        hi3372_configure_sink(9,2,12,&remote_sink);
        assert(local_source_accepted && sink_record.phase==SINK_CONFIGURED);
        audio_as_sle_qos qos;
        assert(!hi3372_local_prepare(9,12,4,29) && !proof.published);
        assert(hi3372_configured_duplex_qos(9,2,12,&qos) && proof.published==3);
        assert(!proof.associated && proof.method==27 && proof.ap[1]==26);
        assert(!hi3372_local_ap_read_locked(9,12,1,ap,&n) && n==4);
        for(unsigned i=1;i<=2;++i) {
            n=sizeof(ap);
            assert(hi3372_local_ap_read_locked(9,12,i,ap,&n));
            assert(n>4 && ap[0]==i && ap[1]==i && ap[n-1]==(i==1?29:4));
        }
        auth_ok=false;
        assert(!hi3372_local_ap_read_locked(9,12,1,ap,&n));
        assert(!hi3372_local_associate(9,12));
        auth_ok=true;
        mode=scenario;calls=0;
        hi3372_peer_run_open(9,2,12);
#ifdef HI3372_NATIVE_MEDIA
#ifdef HI3372_MEDIA_RESTART
        if(restart_scenario)return verify_restart();
#endif
        if(before_issue) {
            assert(reverse_received && !methods.started && !methods.begin_us && calls==2);
            assert(methods.start.call_rc==UINT32_MAX && !methods.start.responses && !posted && !taken);
            assert(cancel_calls==1 && methods.closed && !stats.generated && !stats.callbacks);
            assert(path_closed && channel_record.released && channel_record.member_retired && proof.retired);
            return 0;
        }
        if(during_issue)assert(reverse_received && methods.started && posted && taken==1);
        if(remove_failure) {
            assert(channel_record.member_up && path_closed==1 && channel_record.invalid==(mode==17?2u:1u));
            assert(!channel_record.released && !channel_record.member_retired && !members_retired &&
                   channel_record.release.call_rc==UINT32_MAX);
            assert(!stats.retired && !proof.retired && session.owner.active && !session.owner.streaming);
            if(mode==17)assert(!methods.started && !posted && !proof.associated);
            else assert(methods.stopped && methods.remote_stop && proof.associated==3);
            assert(methods.armed && cancel_calls==1 && methods.closed==!cancel_rejected);
            hi3372_peer_run_open(9,2,12);
            assert(cancel_calls==1 && path_opened==1 && path_closed==1 && !members_retired);
            return 0;
        }
        if(sink_loss)verify_sink_loss();
        check_fault_control();
        if(sink_loss)return 0;
        if(delayed_method)return verify_method_delay();
        if(mode>=START_FRESH)return verify_start();
        return verify_media();
#endif
        bool retained=mode==15 || mode==16 || mode==18;
        assert(proof.retired==!retained && session.owner.active==retained);
        assert(proof.published==(retained?3:0));
        if(!retained)assert(hi3372_local_ap_read_locked(9,12,2,ap,&n) && n==4);
        if(mode==17 || mode==19)assert(channel_record.invalid && !proof.associated);
        if(mode==10)assert(!channel_record.invalid && channel_record.opened &&
            channel_record.member_up && channel_record.released && channel_record.member_retired);
    }
    return 0;
#else
    for(mode=0;mode<5;++mode) {
        record.generation=record.active=calls=0;
        done=false;
        /* Production executes this only once per boot. Reset the static object for this fixture. */
        memset(&record,0,sizeof(record));
        const audio_as_peer_endpoint endpoint={.ap=3,.ap_handle=43};
        hi3372_configure_source(9,2,12,40,44,&endpoint);
        assert(record.phase==(mode==0?CONFIGURED:mode==3?REJECTED:FAILED));
        assert(calls==(mode==1 || mode==2 ? 0u : 1u));
        if(mode==0)assert(record.response[2]==3 && record.handle==42 && record.media==4 && record.stale==2);
    }
#ifdef HI3372_CONFIGURE_SINK
    for(unsigned scenario=0;scenario<4;++scenario) {
        record.phase=CONFIGURED;record.active=1;record.handle=42;
        memset(&sink_record,0,sizeof(sink_record));calls=0;
        const audio_as_peer_endpoint endpoint={.ap=2,.ap_handle=44};
        mode=scenario+4;seen_media=scenario==3?0:29;
        hi3372_configure_sink(8,2,12,&endpoint);
        assert(!calls && sink_record.phase==SINK_IDLE);
        hi3372_configure_sink(9,2,12,&endpoint);
        const unsigned expected[]={SINK_CONFIGURED,SINK_REJECTED,SINK_FAILED,SINK_FAILED};
        assert(sink_record.phase==expected[scenario] && calls==(scenario==3?0u:1u));
        assert(record.phase==CONFIGURED);
    }
#endif
#ifdef HI3372_NATIVE_OPEN_CONTROL
    unsigned last=16;
#ifdef HI3372_NATIVE_HOST_SDU
    last=18;
#endif
    for (mode=10;mode<=last;++mode) {
#ifdef HI3372_NATIVE_HOST_SDU
        path_opened=path_closed=0;
#endif
        memset(&channel_record,0,sizeof(channel_record));
        calls=members_started=members_retired=0;
        record.phase=CONFIGURED;
        record.active=1;
        record.generation=9;
        record.client=2;
        record.conn=12;
        record.ap=3;
        record.handle=42;
        sink_record.phase=SINK_CONFIGURED;
        sink_record.generation=9;
        sink_record.connection=12;
        sink_record.ap=2;
        hi3372_peer_run_open(8,2,12);
        assert(!calls && !channel_record.generation);
        hi3372_peer_run_open(9,2,12);
#ifdef HI3372_NATIVE_HOST_SDU
        assert(path_opened==channel_record.member_up && path_closed==path_opened);
        if(mode==18) {
            assert(calls==1 && !members_retired && !channel_record.released && channel_record.invalid);
            continue;
        }
#endif
        bool accepted=mode==10 || mode>=15;
        assert(calls==2 && channel_record.opened==accepted && members_started==(unsigned)accepted);
        assert(channel_record.member_up==(accepted && mode!=16));
        assert(channel_record.released==(mode!=15) && channel_record.member_retired==(mode!=15 && mode!=16));
        assert(members_retired==1 && !channel_record.pending);
        hi3372_peer_run_open(9,2,12);
        assert(calls==2);
    }
#endif
#endif
}
