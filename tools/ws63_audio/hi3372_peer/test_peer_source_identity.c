/* Actual publisher, callback dispatch, method decode and response encoding.
 * The native SSAP API, scheduler and authenticated parent are fixtures. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "peer_source_identity.c"

enum { SERVER=5, MEDIA=8, NAME=10, INSTANCE=15, SERVICE=24, AP1=26, AP2=28,
       METHOD=29, EVENT=33, CONN=0, GEN=9 };
static const native_server_callbacks *identity;
static unsigned locks,servers,started,removed;
static uint16_t waiting;
_Static_assert(sizeof(state)==92,"preserve 0614 snapshot");
#ifdef HI3372_PEER_CONTROL
#include "audio_service_config.h"
enum scenario { OK, REJECT_MEDIA, REGISTER, ADD, AP_FAILED, AP_ALIAS, METHOD_ADD, METHOD_ALIAS, EVENT_ADD,
    BAD_RANGE, ROUTE, START, TIMEOUT, WRONG_START, FAILED_START, DUPLICATE, LAST };
static enum scenario scenario;
static const native_server_callbacks *management;
static const native_range_callbacks *dispatch;
static uint32_t authorized_generation;
static unsigned checks,revoke_at,sent;
static bool nested,interrupt;
static errcode_t enqueue;
static uint8_t last[6];
static uint16_t last_length,last_request;
_Static_assert(sizeof(control)==100,"native control record");
_Static_assert(sizeof(ap_read)==340,"AP read snapshot");
#ifdef HI3372_NATIVE_MEDIA
/* Existing exact-us cases use a 1 MHz fixture. Calibrated cases below
 * supply actual counter ticks independent of the reverting TCXO. */
static uint64_t now_us,tcxo_us;
static uint32_t tick_hz=1000000;
#ifdef HI3372_MEMBER_CLOCK
static share_record_msg_ctrl shared;
static unsigned rate_reads;
static bool rate_change;
share_record_msg_ctrl *share_record_message_get_ctrl(void)
{
    assert(!locks && !interrupt);
    if(++rate_reads==2 && rate_change)++shared.calibrated_32K_info.calibrated_freq;
    return &shared;
}
#endif
uint32_t clk_32k_calibration_get_freq(void) { assert(!locks && !interrupt);return tick_hz; }
uint64_t uapi_systick_get_count(void) { assert(!locks && !interrupt);return now_us; }
static bool down_on_post;
static unsigned issue_during_sample;
uint64_t uapi_tcxo_get_us(void)
{
    assert(!locks && !interrupt);
    if(issue_during_sample) {
        unsigned key=osal_irq_lock();
#ifdef HI3372_MEDIA_RESTART
        if(issue_during_sample==3)assert(hi3372_control_media_restart_locked(GEN,CONN,media.received_us));
        else
#endif
        assert(hi3372_control_media_start_locked(GEN,CONN,now_us,issue_during_sample==2));
        osal_irq_restore(key);
        issue_during_sample=0;
    }
    return tcxo_us;
}
#endif
int osal_in_interrupt(void) { return interrupt; }
bool hi3372_control_authorized_locked(uint32_t generation,uint16_t conn)
{
    assert(locks==1);
    if (++checks==revoke_at)authorized_generation=0;
    return authorized_generation && authorized_generation==generation && conn==CONN;
}
#endif

unsigned int osal_irq_lock(void) { assert(!locks);return ++locks; }
void osal_irq_restore(unsigned int key) { assert(locks==1 && key==1);--locks; }
unsigned long osal_msleep(unsigned int ms)
{
    assert(!locks && ms==10);
    if (waiting==MEDIA) {
        waiting=0;
        identity->start(SERVER,MEDIA,0);
    }
#ifdef HI3372_PEER_CONTROL
    else if (waiting==SERVICE && scenario!=TIMEOUT) {
        waiting=0;
        management->start(SERVER,scenario==WRONG_START?EVENT:SERVICE,scenario==FAILED_START?4:0);
        if (scenario==DUPLICATE)management->start(SERVER,SERVICE,0);
    }
#endif
    return 0;
}

void uuid_setu2(sle_uuid_t *u,uint16_t id)
{
    memset(u,0,sizeof(*u));
    u->len=2;u->uuid[14]=(uint8_t)id;u->uuid[15]=(uint8_t)(id>>8);
}
static bool uuid_is(const sle_uuid_t *u,uint16_t id)
{
    sle_uuid_t expected;
    uuid_setu2(&expected,id);
    return !memcmp(u,&expected,sizeof(*u));
}
errcode_t ssaps_register_server(sle_uuid_t *owner,uint8_t *server)
{
    assert(!locks && owner->len==16 && ++servers==1);
    *server=SERVER;
    return 0;
}
errcode_t ssaps_register_multi_callbacks(uint8_t server,sle_uuid_t *uuid,const native_server_callbacks *callbacks)
{
    assert(!locks && server==SERVER && callbacks->start);
    if (uuid_is(uuid,0x0614)) {
        assert(!identity && callbacks->read && callbacks->remove);
        identity=callbacks;
        return 0;
    }
#ifdef HI3372_PEER_CONTROL
    assert(identity && uuid_is(uuid,0x0605) && !management && callbacks->read && state.phase==SOURCE_STARTED);
    management=callbacks;
    return scenario==REGISTER?1:0;
#else
    assert(0);
#endif
}
errcode_t ssaps_add_service_sync(uint8_t server,sle_uuid_t *uuid,bool primary,uint16_t *handle)
{
    assert(!locks && server==SERVER && primary);
    if (uuid_is(uuid,0x0614)) {
        assert(identity);
        *handle=MEDIA;
        return 0;
    }
#ifdef HI3372_PEER_CONTROL
    assert(management && uuid_is(uuid,0x0605));
    *handle=SERVICE;
    return scenario==ADD?2:0;
#else
    assert(0);
#endif
}
errcode_t ssaps_add_property_sync(uint8_t server,uint16_t service,native_property_info *info,uint16_t *handle)
{
    assert(!locks && server==SERVER && info->operations==SSAP_OPERATE_INDICATION_BIT_READ);
#ifdef HI3372_PEER_CONTROL
    if (service==SERVICE) {
        assert(!info->value && !info->length);
        assert(info->permissions==(SSAP_PERMISSION_READ|SSAP_PERMISSION_AUTHENTICATION_NEED|
            SSAP_PERMISSION_ENCRYPTION_NEED|SSAP_PERMISSION_AUTHORIZATION_NEED));
        if (uuid_is(&info->uuid,0x1015)) {
            *handle=AP1;
            return 0;
        }
        assert(uuid_is(&info->uuid,0x1016) && ap_read.handle[0]==AP1);
        *handle=scenario==AP_ALIAS?AP1:AP2;
        return scenario==AP_FAILED?9:0;
    }
#endif
    assert(service==MEDIA);
    assert(info->permissions==(SSAP_PERMISSION_READ|SSAP_PERMISSION_AUTHENTICATION_NEED|SSAP_PERMISSION_ENCRYPTION_NEED));
    if (uuid_is(&info->uuid,0x1063)) {
        assert(info->length==17 && !memcmp(info->value,"Hi3372 PCM source",17));
        *handle=NAME;
    } else {
        assert(uuid_is(&info->uuid,0x106f) && info->length==1 && info->value[0]==29);
        *handle=INSTANCE;
    }
    return 0;
}
errcode_t ssaps_start_service(uint8_t server,uint16_t service)
{
    assert(!locks && server==SERVER && !waiting);
    ++started;
#ifdef HI3372_PEER_CONTROL
    if (service==MEDIA && scenario==REJECT_MEDIA)return 9;
    if (service==SERVICE) {
        assert(started==2 && dispatch);
        if (scenario==START)return 6;
    } else
#endif
    assert(service==MEDIA && started==1);
    waiting=service;
    return 0;
}
errcode_t ssaps_unregister_server(uint8_t server)
{
    assert(!locks && server==SERVER && ++removed==1);
    identity->remove(server,0);
    return 0;
}
#ifdef HI3372_PEER_CONTROL
errcode_t ssaps_add_method_event_sync(uint8_t server,uint16_t service,native_property_info *info,
                                    uint8_t kind,uint16_t *handle)
{
    assert(!locks && server==SERVER && service==SERVICE && !info->operations && !info->value && !info->length);
    if (!kind) {
        assert(uuid_is(&info->uuid,0x1017));
        assert(info->permissions==(SSAP_PERMISSION_AUTHENTICATION_NEED|
            SSAP_PERMISSION_ENCRYPTION_NEED|SSAP_PERMISSION_AUTHORIZATION_NEED));
        *handle=scenario==METHOD_ALIAS?AP2:METHOD;
        return scenario==METHOD_ADD?3:0;
    }
    assert(kind==1 && uuid_is(&info->uuid,0x1018) && !info->permissions);
    *handle=scenario==BAD_RANGE?METHOD:EVENT;
    return scenario==EVENT_ADD?4:0;
}
errcode_t ssaps_register_service_callbacks(const native_range_callbacks *cb,uint16_t first,uint16_t last_handle)
{
    assert(!locks && first==SERVICE && last_handle==EVENT && cb->method && !dispatch);
    if (scenario==ROUTE)return 5;
    dispatch=cb;
    return 0;
}
errcode_t ssaps_send_method_response(uint8_t server,uint16_t conn,const native_control_response *rsp)
{
    assert(!locks && server==SERVER && conn==CONN && !interrupt && control.busy);
    assert(rsp->value && rsp->length<=sizeof(last));
    if (nested)dispatch->method(SERVER,CONN,NULL);
    ++sent;
    last_request=rsp->request;
    last_length=rsp->length;
    memcpy(last,rsp->value,last_length);
#ifdef HI3372_NATIVE_MEDIA
    if (down_on_post) {
        unsigned key=osal_irq_lock();
        hi3372_source_identity_down_locked();
        assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
        osal_irq_restore(key);
    }
#endif
    return enqueue;
}

static unsigned fetches,read_calls;
static uint8_t snapshot[AUDIO_AS_PEER_VALUE_MAX],copied[AUDIO_AS_PEER_VALUE_MAX],read_status;
static uint16_t snapshot_size,copied_size,read_id;
static bool available;
bool hi3372_local_ap_read_locked(uint32_t gen,uint16_t conn,uint8_t ap,uint8_t *out,uint16_t *size)
{
    assert(locks==1 && gen==GEN && conn==CONN && *size==sizeof(snapshot));
    assert(ap==1 || ap==2);
    ++fetches;
    if (!available)return false;
    if (snapshot_size<=*size)memcpy(out,snapshot,snapshot_size);
    *size=snapshot_size;
    return true;
}
errcode_t ssaps_send_response(uint8_t server,uint16_t conn,native_ap_response *rsp)
{
    assert(!locks && !interrupt && server==SERVER && conn==CONN && ap_read.busy);
    if (nested)management->read(SERVER,CONN,NULL,0);
    ++read_calls;
    read_id=rsp->request;
    read_status=rsp->status;
    copied_size=rsp->length;
    if (read_status)assert(!copied_size && !rsp->value);
    else {
        assert(copied_size && copied_size<=sizeof(copied));
        memcpy(copied,rsp->value,copied_size);
    }
    return enqueue;
}
static void test_reads(void)
{
    uint16_t method=0,ap[2]={0};
    native_read_request r={.request=0x8321,.type=SSAP_PROPERTY_TYPE_VALUE,.handle=AP1,
                           .response=true,.authorize=true};
    unsigned key=osal_irq_lock();
    assert(!hi3372_control_handles_locked(GEN,CONN,&method,ap));
    osal_irq_restore(key);
    management->read(SERVER,CONN,&r,0);
    authorized_generation=GEN;
    key=osal_irq_lock();
    assert(!hi3372_control_handles_locked(GEN-1,CONN,&method,ap));
    assert(!hi3372_control_handles_locked(GEN,CONN+1,&method,ap));
    assert(!method && !ap[0] && !ap[1]);
    assert(hi3372_control_handles_locked(GEN,CONN,&method,ap));
    assert(method==METHOD && ap[0]==AP1 && ap[1]==AP2);
    osal_irq_restore(key);
    management->read(SERVER+1,CONN,&r,0);
    management->read(SERVER,CONN+1,&r,0);
    interrupt=true;
    management->read(SERVER,CONN,&r,0);
    interrupt=false;
    management->read(SERVER,CONN,NULL,0);
    management->read(SERVER,CONN,&r,1);
    r.authorize=false;
    management->read(SERVER,CONN,&r,0); /* Auto reply, must not reply again. */
    r.authorize=true;r.response=false;
    management->read(SERVER,CONN,&r,0);
    r.response=true;r.handle=INSTANCE;
    management->read(SERVER,CONN,&r,0);
    r.handle=AP1;r.type=1;
    management->read(SERVER,CONN,&r,0);
    r.type=SSAP_PROPERTY_TYPE_VALUE;
    assert(!fetches && !read_calls && ap_read.denied==4 && ap_read.malformed==6);
    management->read(SERVER,CONN,&r,0);
    assert(read_calls==1 && read_status==SSAP_ERRCODE_READ_NOT_PERMITTED && ap_read.unavailable==1);

    available=true;
    size_t n;
    assert(!audio_as_encode_unconfigured_ap(1,1,snapshot,sizeof(snapshot),&n));
    snapshot_size=(uint16_t)n;
    nested=true;
    management->read(SERVER,CONN,&r,0);
    nested=false;
    assert(read_id==r.request && !read_status && copied_size==4 && !memcmp(copied,snapshot,4));
    assert(ap_read.denied==5 && !ap_read.busy && ap_read.replies[0]==2 && ap_read.length[0]==4);

    uint8_t config[80];
    audio_pcm_format format=audio_pcm_16k(10000);
    audio_as_sle_qos qos={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,
                          .set_id=1,.group_id=1};
    audio_as_configuration before={0},after;
    audio_as_outcome outcome;
    assert(!audio_as_encode_pcm_configuration(&format,&qos,29,config,sizeof(config),&n));
    assert(!audio_as_plan_configure(&before,320,config,n,&after,&outcome) && !outcome.code);
    assert(!audio_as_encode_configured_ap(2,2,&after,snapshot,sizeof(snapshot),&n));
    snapshot_size=(uint16_t)n;
    r.handle=AP2;++r.request;
    management->read(SERVER,CONN,&r,0);
    assert(read_id==r.request && !read_status && copied_size==74 && !memcmp(copied,snapshot,n));
    assert(ap_read.length[1]==n && ap_read.replies[1]==1 && !memcmp(ap_read.value[1],snapshot,n));
    revoke_at=checks+2;
    ++r.request;
    management->read(SERVER,CONN,&r,0);
    assert(read_calls==3 && ap_read.denied==6 && !ap_read.busy && ap_read.request[1]==read_id);
    authorized_generation=GEN;
    r.handle=AP1;
    management->read(SERVER,CONN,&r,0); /* AP2 data must not satisfy AP1. */
    assert(read_status==SSAP_ERRCODE_READ_NOT_PERMITTED && !copied_size);
    snapshot_size=3;
    management->read(SERVER,CONN,&r,0);
    snapshot_size=UINT16_MAX;
    enqueue=11;
    management->read(SERVER,CONN,&r,0);
    assert(ap_read.invalid==3 && read_calls==6 && ap_read.reply_rc[0]==11 && ap_read.replies[0]==4);
    assert(!ap_read.length[0] && !ap_read.busy && !ap_read.value[0][0] && !ap_read.value[0][1]);
    enqueue=0;authorized_generation=0;
}
static void test_calls(void)
{
    uint8_t start[]={3,1,2},open[]={2,2,2,1},duplicate[]={3,2,2,2};
    native_control_request req={.request=0xf30d,.handle=METHOD,.response=1,.length=3,.value=start};
    uuid_setu2(&req.uuid,0x1017);
    assert(dispatch && control.start_events==1 && control.phase==SOURCE_STARTED);
    dispatch->method(SERVER,CONN,&req);
    authorized_generation=GEN-1;
    dispatch->method(SERVER,CONN,&req);
    authorized_generation=GEN;
    dispatch->method(SERVER+1,CONN,&req);
    dispatch->method(SERVER,CONN+1,&req);
    interrupt=true;
    dispatch->method(SERVER,CONN,&req);
    interrupt=false;
    revoke_at=checks+2;
    dispatch->method(SERVER,CONN,&req);
    assert(!sent && control.denied==6 && !control.busy);
    authorized_generation=GEN;
    dispatch->method(SERVER,CONN,NULL);
    req.handle=EVENT;
    dispatch->method(SERVER,CONN,&req);
    req.handle=METHOD;
    uuid_setu2(&req.uuid,0x1018);
    dispatch->method(SERVER,CONN,&req);
    uuid_setu2(&req.uuid,0x1017);
    req.response=0;
    dispatch->method(SERVER,CONN,&req);
    req.response=1;req.value=NULL;++req.request;
    dispatch->method(SERVER,CONN,&req);
    req.value=start;req.length=2;++req.request;
    dispatch->method(SERVER,CONN,&req);
    req.length=UINT16_MAX;++req.request;
    dispatch->method(SERVER,CONN,&req);
    req.length=sizeof(duplicate);req.value=duplicate;++req.request;
    dispatch->method(SERVER,CONN,&req);
    assert(!sent && control.malformed==8 && !control.busy);
    req.length=sizeof(start);req.value=start;++req.request;
    nested=true;
    dispatch->method(SERVER,CONN,&req);
    nested=false;
    assert(sent==1 && control.replies==1 && control.denied==7 && !control.busy && last_request==0xf312);
    assert(last_length==4 && !memcmp(last,(uint8_t[]){3,1,2,12},4));
    memset(start,0,sizeof(start));
    assert(control.reply_length==last_length && !memcmp(last,control.reply,last_length));
    req.length=sizeof(open);req.value=open;req.request=0x33;
    enqueue=27;
    dispatch->method(SERVER,CONN,&req);
    assert(sent==2 && control.replies==1 && control.reply_rc==27 && last_request==0x33 && !control.busy);
    assert(last_length==6 && !memcmp(last,(uint8_t[]){2,2,2,12,1,12},6));
    enqueue=0;open[3]=8;++req.request;
    dispatch->method(SERVER,CONN,&req);
    assert(last_length==6 && !memcmp(last,(uint8_t[]){2,2,2,12,8,4},6));
    hi3372_source_identity_down_locked();
    hi3372_source_identity_up_locked(GEN+1,CONN);
    dispatch->method(SERVER,CONN,&req);
    assert(!state.active && sent==3 && control.denied==8);
    native_read_request stale={.handle=AP2,.response=true,.authorize=true};
    management->read(SERVER,CONN,&stale,0);
    assert(read_calls==6 && ap_read.denied==7);
}

#ifdef HI3372_NATIVE_MEDIA
static const uint8_t start_sink[]={3,1,2},stop_sink[]={4,1,2},stop_pair[]={4,2,1,2};
static void offer(uint16_t id,const uint8_t *body,uint16_t length)
{
    native_control_request request={.request=id,.handle=METHOD,.response=1,.length=length,.value=body};
    uuid_setu2(&request.uuid,0x1017);
    dispatch->method(SERVER,CONN,&request);
}
static void prepare_publisher(void)
{
    /* Isolate one-boot fixtures. Production has no request-slot reset API. */
    assert(!locks);
    memset(&state,0,sizeof(state));
    memset(&control,0,sizeof(control));
    memset(&ap_read,0,sizeof(ap_read));
    memset(&media,0,sizeof(media));
    memset(&media_clock,0,sizeof(media_clock));
    identity=management=NULL;dispatch=NULL;
    servers=started=removed=waiting=sent=enqueue=checks=revoke_at=0;
    nested=interrupt=down_on_post=false;
    assert(hi3372_source_identity_start());
    hi3372_source_identity_up_locked(GEN,CONN);
    authorized_generation=GEN;
    tcxo_us=33848;
}

#ifdef HI3372_MEMBER_CLOCK
static void prepare_clock(void)
{
    prepare_publisher();
    memset(&member_rate,0,sizeof(member_rate));
    shared.magic=SHARE_RECORD_MAGIC;
    shared.calibrated_32K_info=(calibrated_32K_info_t){.is_finished=true,.calibrated_freq=33565};
    rate_reads=0;rate_change=false;
    tick_hz=32000;now_us=33565u*10;
}

static void test_media(void)
{
    hi3372_media_request item;
    (void)stop_sink;(void)stop_pair;
    for(unsigned error=1;error<=5;error++) {
        prepare_clock();
        if(error==1)shared.magic=0;
        if(error==2)shared.calibrated_32K_info.is_finished=false;
        if(error==3)rate_change=true;
        if(error==4)shared.calibrated_32K_info.calibrated_freq=UINT32_MAX;
        if(error==5)now_us=UINT64_MAX;
        assert(!hi3372_control_media_arm(GEN,CONN,20) && member_rate.reason==error);
        assert(!media.phase && !media_clock.hz && !member_rate.selected_hz && rate_reads==2);
    }
    prepare_clock();
    assert(!hi3372_control_media_arm(GEN+1,CONN,20) && !member_rate.magic);
    assert(hi3372_control_media_arm(GEN,CONN,20) && !member_rate.reason);
    assert(media_clock.hz==33565 && member_rate.selected_hz==33565 && member_rate.local_hz==32000);
    assert(media.armed_us==10000000 && member_rate.generation==GEN && member_rate.connection==CONN);
    shared.calibrated_32K_info.calibrated_freq=33600;
    assert(!hi3372_control_media_arm(GEN,CONN,20) && member_rate.after.hz==33565);
    now_us+=13426; /* 400 ms at the published rate */
    assert(hi3372_media_now_us()==10400000);
    offer(1,start_sink,sizeof(start_sink));now_us+=671;
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,true) && sent==1 && !last[3]);
    now_us+=100695-671;
    assert(hi3372_media_now_us()==13400000 && media_clock.hz==33565);
    prepare_clock();
    assert(hi3372_control_media_arm(GEN,CONN,20));
    offer(1,start_sink,sizeof(start_sink));now_us+=672;
    assert(!hi3372_control_media_take(GEN,CONN,&item) && media.expired==1);
}
#else
static void fresh_hz(uint32_t hz)
{
    prepare_publisher();
    tick_hz=0;
    now_us=1;
    assert(!hi3372_control_media_arm(GEN,CONN,20));
    tick_hz=hz;
    now_us=UINT64_MAX;
    assert(!hi3372_control_media_arm(GEN,CONN,20));
    now_us=0;
    assert(!hi3372_control_media_arm(GEN,CONN,20));
    now_us=UINT32_MAX-1000u;
    assert(!hi3372_control_media_arm(GEN,CONN,0));
    assert(!hi3372_control_media_arm(GEN+1,CONN,20));
    assert(hi3372_control_media_arm(GEN,CONN,20));
    assert(!hi3372_control_media_arm(GEN,CONN,20));
}
static void fresh_session(void) { fresh_hz(1000000); }

static void test_media_clock(void)
{
    hi3372_media_request item;
    fresh_hz(32768);
    assert(media_clock.hz==32768 && media_clock.arm_tcxo_us==33848);
    /* Counter advances across 32 bits. Even recalibration and a TCXO
     * regression like FLOW must not shift request admission/deadline. */
    tick_hz=32900;
    now_us+=3277;
    tcxo_us=8487;
    offer(1,start_sink,sizeof(start_sink));
    assert(media.offered==1 && media.received_us>=media.armed_us+100000);
    assert(media_clock.seen && media_clock.request_us==media.received_us &&
           media_clock.request_tcxo_us==8487 && !media_clock.backward);
    now_us+=655;
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,true) && sent==1 && !last[3]);

    fresh_hz(32768);
    offer(1,start_sink,sizeof(start_sink));
    now_us+=656;
    assert(!hi3372_control_media_take(GEN,CONN,&item));
    assert(media.expired==1 && last[3]==12);

    fresh_hz(32000);
    now_us--;
    offer(1,start_sink,sizeof(start_sink));
    assert(media.failed && !media.offered && media_clock.backward && last[3]==12);
    assert(!hi3372_control_media_take(GEN,CONN,&item));

    fresh_hz(32000);
    now_us=0;
    offer(1,start_sink,sizeof(start_sink));
    assert(media.failed && media_clock.seen && media_clock.backward &&
           !media_clock.request_us && !media.offered && last[3]==12);
}

static void test_media(void)
{
    test_media_clock();
    hi3372_media_request item={0},old;
#ifndef HI3372_MEMBER_CLOCK
    /* Callback entry and START publication can straddle an IRQ lock within
     * a single tick. Neither the first nor the fresh attempt can adopt it. */
    for(unsigned attempt=1;attempt<=2;++attempt) {
        fresh_session();
        unsigned irq=osal_irq_lock();
        assert(!hi3372_control_media_start_locked(GEN-1,CONN,now_us,false));
        assert(!hi3372_control_media_start_locked(GEN,CONN+1,now_us,false));
        assert(!hi3372_control_media_start_locked(GEN,CONN,now_us-1,false));
        assert(!hi3372_control_media_start_locked(GEN,CONN,now_us,true));
        if(attempt==2)assert(hi3372_control_media_start_locked(GEN,CONN,now_us,false));
        osal_irq_restore(irq);
        issue_during_sample=attempt;
        offer(1,start_sink,sizeof(start_sink));
        assert(!issue_during_sample && media.failed && !media.offered && !media_clock.backward);
        assert(sent==1 && last[3]==12 && !hi3372_control_media_take(GEN,CONN,&item));
    }
    fresh_session();
    unsigned irq=osal_irq_lock();
    assert(hi3372_control_media_start_locked(GEN,CONN,now_us,false));
    assert(!hi3372_control_media_start_locked(GEN,CONN,now_us,false));
    osal_irq_restore(irq);
    offer(0,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,true) && !last[3]);
    fresh_session();
    irq=osal_irq_lock();
    assert(hi3372_control_media_start_locked(GEN,CONN,now_us+1,false));
    osal_irq_restore(irq);
    offer(0,start_sink,sizeof(start_sink));
    assert(media.failed && !media.offered && sent==1 && last[3]==12);
#endif
    /* Responses accumulate, but slot and last_id name the latest request.
     * A second unconsumed request must not inherit the first one's success. */
    fresh_session();
    offer(0,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,true));
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_cancel(GEN,CONN));
    assert(media.offered==2 && media.posted==2 && media.taken==1 && media.cancelled==1);
    assert(media.actions==1 && media.action_ok==1 && media.posted_ok==1 && !media.failed && !media.expired);
    assert(media.last_id==1 && media.slot.request_id==1 && media.slot.token==2);
    fresh_session();
    unsigned key=osal_irq_lock();
    assert(hi3372_control_media_pristine_locked(GEN,CONN));
    assert(!hi3372_control_media_pristine_locked(GEN+1,CONN));
    assert(!hi3372_control_media_pristine_locked(GEN,CONN+1));
    osal_irq_restore(key);
    offer(0,start_sink,sizeof(start_sink));
    key=osal_irq_lock();
    assert(!hi3372_control_media_pristine_locked(GEN,CONN));
    assert(!hi3372_control_media_start_locked(GEN,CONN,media.received_us,false));
    osal_irq_restore(key);
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,true));
    key=osal_irq_lock();
    assert(!hi3372_control_media_pristine_locked(GEN,CONN));
    assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
    hi3372_source_identity_down_locked();
    assert(hi3372_control_media_fault_closed_locked(GEN,CONN));
    assert(!hi3372_control_media_fault_closed_locked(GEN-1,CONN));
    assert(!hi3372_control_media_fault_closed_locked(GEN,CONN+1));
    ap_read.busy=1;
    assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
    ap_read.busy=0;
    control.busy=1;
    assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
    control.busy=0;
    interrupt=true;
    assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
    interrupt=false;
    assert(hi3372_control_media_fault_closed_locked(GEN,CONN));
    osal_irq_restore(key);
    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,true));
    offer(2,stop_pair,sizeof(stop_pair));
    key=osal_irq_lock();
    hi3372_source_identity_down_locked();
    assert(media.cancelled==1 && !hi3372_control_media_fault_closed_locked(GEN,CONN));
    osal_irq_restore(key);
    fresh_session();
    uint8_t borrowed[]={3,1,2};
    offer(0xfffe,borrowed,sizeof(borrowed));
    borrowed[0]=4;
    assert(media.offered==1 && !sent);
    assert(!hi3372_control_media_take(GEN-1,CONN,&item));
    assert(!hi3372_control_media_take(GEN,CONN+1,&item));
    interrupt=true;
    assert(!hi3372_control_media_take(GEN,CONN,&item));
    interrupt=false;
    now_us+=19999;
    assert(hi3372_control_media_take(GEN,CONN,&item) && item.token==1 && item.method==METHOD);
    assert(item.length==3 && !memcmp(item.body,start_sink,3));
    old=item;
    assert(!hi3372_control_media_take(GEN,CONN,&item));
    ++item.request_id;
    assert(!hi3372_control_media_finish(&item,true));
    item=old;item.body[0]=4;
    assert(!hi3372_control_media_finish(&item,true));
    item=old;++item.generation;
    assert(!hi3372_control_media_finish(&item,true));
    assert(!sent && hi3372_control_media_finish(&old,true));
    assert(sent==1 && last_request==0xfffe && last_length==4 && !memcmp(last,(uint8_t[]){3,1,2,0},4));
    assert(!hi3372_control_media_finish(&old,true));
    offer(0xfffe,start_sink,sizeof(start_sink));
    assert(sent==1 && media.duplicate==1 && media.offered==1);

    offer(0xffff,stop_pair,sizeof(stop_pair));
    offer(0,start_sink,sizeof(start_sink)); /* distinct pending request gets a refusal */
    assert(sent==2 && last_request==0 && last[3]==12 && media.occupied==1);
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(!hi3372_control_media_finish(&old,true) && item.length==4);
    assert(hi3372_control_media_finish(&item,true));
    assert(sent==3 && last_length==6 && !memcmp(last,(uint8_t[]){4,2,1,0,2,0},6));
    offer(1,stop_sink,sizeof(stop_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_finish(&item,false));
    assert(sent==4 && last[3]==12 && media.action_ok==2 && media.posted_ok==2 && media.posted==3);
    offer(2,(uint8_t[]){3,1,1},3);
    offer(3,(uint8_t[]){4,2,1,9},4);
    assert(sent==6 && media.offered==3 && last[3]==12 && last[5]==4);
    assert(hi3372_control_media_cancel(GEN,CONN));
    offer(4,start_sink,sizeof(start_sink));
    assert(sent==7 && last[3]==12 && !hi3372_control_media_take(GEN,CONN,&item));

    fresh_session();
    offer(0,start_sink,sizeof(start_sink));
    offer(0,(uint8_t[]){3,1,9},3); /* same ID cannot steal the pending reply */
    assert(!sent && media.ambiguous);
    assert(!hi3372_control_media_take(GEN,CONN,&item) && sent==1 && last[3]==12);
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    offer(1,start_sink,sizeof(start_sink));
    assert(sent==1 && !hi3372_control_media_finish(&item,true));
    assert(sent==2 && last[3]==12 && !media.posted_ok && media.action_ok==1);
    offer(1,start_sink,sizeof(start_sink));
    assert(sent==2 && !hi3372_control_media_finish(&item,true));

    fresh_session();
    offer(10,start_sink,sizeof(start_sink));
    now_us+=20000;
    assert(!hi3372_control_media_take(GEN,CONN,&item));
    assert(sent==1 && last[3]==12 && media.expired==1);
    offer(11,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    now_us+=20000;
    assert(!hi3372_control_media_finish(&item,true));
    assert(sent==2 && last[3]==12 && media.expired==2 && !media.posted_ok);

    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(!hi3372_control_media_cancel(GEN-1,CONN) && !sent);
    assert(hi3372_control_media_cancel(GEN,CONN) && sent==1 && last[3]==12);
    assert(!hi3372_control_media_cancel(GEN,CONN) && sent==1);
    offer(2,stop_sink,sizeof(stop_sink));
    assert(sent==2 && last[3]==12 && media.phase==MEDIA_CLOSED && media.cancelled==1 &&
           media.offered==1 && !media.taken && !media.posted_ok);
    assert(!hi3372_control_media_take(GEN,CONN,&item));
    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    enqueue=17;
    assert(!hi3372_control_media_cancel(GEN,CONN) && sent==1 && media.reply_rc==17);
    assert(media.phase==MEDIA_CLOSED && media.failed==1 && !media.posted && media.cancelled==1);
    assert(!hi3372_control_media_cancel(GEN,CONN) && sent==1);
    enqueue=0;
    offer(2,start_sink,sizeof(start_sink));
    assert(sent==2 && last[3]==12 && media.offered==1 && !hi3372_control_media_take(GEN,CONN,&item));
    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    assert(hi3372_control_media_cancel(GEN,CONN));
    assert(!hi3372_control_media_finish(&item,true) && sent==1 && last[3]==12);

    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    authorized_generation=GEN+1;
    assert(!hi3372_control_media_finish(&item,true) && !sent && media.stale==1);
    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    hi3372_source_identity_down_locked();
    assert(!hi3372_control_media_finish(&item,true) && !sent && media.cancelled==1);
    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    enqueue=17;
    assert(!hi3372_control_media_finish(&item,true) && media.reply_rc==17 && media.action_ok==1);
    assert(!media.posted_ok && !hi3372_control_media_finish(&item,true) && sent==1);
    fresh_session();
    offer(1,start_sink,sizeof(start_sink));
    assert(hi3372_control_media_take(GEN,CONN,&item));
    down_on_post=true;
    assert(!hi3372_control_media_finish(&item,true) && media.posted_ok==1 && !state.active);
    assert(media.failed && media.phase==MEDIA_CLOSED && sent==1);
    key=osal_irq_lock();
    assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
    osal_irq_restore(key);
}
#endif
#endif
#endif


#ifdef HI3372_MEDIA_RESTART
static void test_media_restart(void)
{
    for(unsigned trial=0;trial<7;trial++) {
#ifdef HI3372_MEMBER_CLOCK
        prepare_clock();
        assert(hi3372_control_media_arm(GEN,CONN,20));
#else
        fresh_session();
#endif
        hi3372_media_request first,next;
        uint64_t now=hi3372_media_now_us();
        unsigned key=osal_irq_lock();
        assert(!hi3372_control_media_restart_locked(GEN,CONN,now));
        assert(hi3372_control_media_start_locked(GEN,CONN,now,false));
        if(trial==1)assert(hi3372_control_media_start_locked(GEN,CONN,now,true));
        osal_irq_restore(key);
        offer(UINT16_MAX,start_sink,sizeof(start_sink));
        assert(hi3372_control_media_take(GEN,CONN,&first));
        key=osal_irq_lock();
        assert(!hi3372_control_media_restart_locked(GEN,CONN,now));
        osal_irq_restore(key);
        assert(hi3372_control_media_finish(&first,true) && first.token==1 && sent==1);
        if(trial==2) {
            issue_during_sample=3;
            offer(0,start_sink,sizeof(start_sink));
            assert(!issue_during_sample && media.failed && media.offered==1 && last[3]==12);
            continue;
        }
        now_us+=tick_hz;
        now=hi3372_media_now_us();
        key=osal_irq_lock();
        assert(!hi3372_control_media_restart_locked(GEN-1,CONN,now));
        assert(!hi3372_control_media_restart_locked(GEN,CONN+1,now));
        assert(!hi3372_control_media_restart_locked(GEN,CONN,media.received_us-1));
        ap_read.busy=1;
        assert(!hi3372_control_media_restart_locked(GEN,CONN,now));
        ap_read.busy=0;
        media.posted_ok=0;
        assert(!hi3372_control_media_restart_locked(GEN,CONN,now));
        media.posted_ok=1;
        assert(hi3372_control_media_restart_locked(GEN,CONN,now));
        assert(!hi3372_control_media_restart_locked(GEN,CONN,now));
        assert(!hi3372_control_media_start_locked(GEN,CONN,now,true));
        osal_irq_restore(key);
        if(trial==3) {
            hi3372_source_identity_down_locked();
            key=osal_irq_lock();
            assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
            osal_irq_restore(key);
            continue;
        }
        if(trial==4) {
            offer(UINT16_MAX,start_sink,sizeof(start_sink));
            assert(!hi3372_control_media_take(GEN,CONN,&next) && media.duplicate==1 && sent==1);
        }
        offer(0,start_sink,sizeof(start_sink));
        assert(hi3372_control_media_take(GEN,CONN,&next) && next.token==2 && !next.request_id);
        assert(!hi3372_control_media_finish(&first,true) && sent==1);
        if(trial==5) {
            assert(hi3372_control_media_cancel(GEN,CONN) && last[3]==12 && sent==2);
            assert(!hi3372_control_media_finish(&next,true) && media.posted_ok==1);
            key=osal_irq_lock();
            hi3372_source_identity_down_locked();
            assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
            osal_irq_restore(key);
            continue;
        }
        if(trial==6) {
            down_on_post=true;
            assert(!hi3372_control_media_finish(&next,true) && media.posted_ok==2 && media.failed);
            key=osal_irq_lock();
            assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
            osal_irq_restore(key);
            continue;
        }
        assert(hi3372_control_media_finish(&next,true) && media.posted_ok==2 && sent==2);
        if(trial)assert(hi3372_control_media_cancel(GEN,CONN) && !media.cancelled && !media.failed);
        key=osal_irq_lock();
        assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
        hi3372_source_identity_down_locked();
        if(trial==4) {
            assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
            osal_irq_restore(key);
            continue;
        }
        assert(hi3372_control_media_fault_closed_locked(GEN,CONN));
        assert(!hi3372_control_media_fault_closed_locked(GEN-1,CONN));
        assert(!hi3372_control_media_fault_closed_locked(GEN,CONN+1));
        /* Mutate one retained witness at a time, never the live SDK. */
#define REJECT_CHANGE(field) do { \
            (field)^=1u; \
            assert(!hi3372_control_media_fault_closed_locked(GEN,CONN)); \
            (field)^=1u; \
        } while(0)
        REJECT_CHANGE(media_attempt);
        REJECT_CHANGE(control.requests);
        REJECT_CHANGE(control.replies);
        REJECT_CHANGE(control.request);
        REJECT_CHANGE(control.reply_length);
        REJECT_CHANGE(control.reply_rc);
        REJECT_CHANGE(control.reply[0]);
        REJECT_CHANGE(control.reply[3]);
        REJECT_CHANGE(control.busy);
        REJECT_CHANGE(ap_read.busy);
        REJECT_CHANGE(media.last_id);
        REJECT_CHANGE(media.slot.token);
        REJECT_CHANGE(media.slot.method);
        REJECT_CHANGE(media.action_ok);
        REJECT_CHANGE(media.posted_ok);
        REJECT_CHANGE(media.expired);
        REJECT_CHANGE(media.occupied);
        REJECT_CHANGE(media_clock.generation);
        REJECT_CHANGE(media_clock.seen);
        REJECT_CHANGE(media_clock.backward);
#undef REJECT_CHANGE
        uint64_t issue=media_issue_us;
        media_issue_us=media.received_us+1;
        assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
        media_issue_us=media_clock.request_us-1;
        assert(!hi3372_control_media_fault_closed_locked(GEN,CONN));
        media_issue_us=issue;
        assert(hi3372_control_media_fault_closed_locked(GEN,CONN));
        osal_irq_restore(key);
    }
}
#endif

int main(void)
{
#ifdef HI3372_PEER_CONTROL
    /* Each iteration represents a fresh boot of the one-shot candidate. */
    for (scenario=REJECT_MEDIA;scenario<LAST;++scenario) {
        assert(!hi3372_source_identity_start());
        assert(servers==1 && removed==1 && state.removed && state.phase==SOURCE_FAILED);
        if (scenario==TIMEOUT) {
            management->start(SERVER,SERVICE,0);
            assert(control.invalid && control.phase==SOURCE_FAILED);
        }
        memset(&state,0,sizeof(state));
        memset(&control,0,sizeof(control));
        memset(&ap_read,0,sizeof(ap_read));
        identity=management=NULL;dispatch=NULL;
        servers=started=removed=waiting=0;
    }
    scenario=OK;
#endif
    assert(hi3372_source_identity_start() && !hi3372_source_identity_start());
    assert(servers==1 && !removed && !locks);
    hi3372_source_identity_up_locked(GEN,CONN);
    native_read_request read={.handle=INSTANCE,.type=SSAP_PROPERTY_TYPE_VALUE};
    identity->read(SERVER,CONN,&read,0);
    assert(hi3372_source_identity_observed(GEN,CONN)==29);
    assert(!hi3372_source_identity_observed(GEN+1,CONN));
#ifdef HI3372_PEER_CONTROL
    test_reads();
    test_calls();
#else
    hi3372_source_identity_down_locked();
#endif
    assert(!state.invalid && !state.active && state.reads==1 && state.instance_reads==1 && !locks);
#ifdef HI3372_NATIVE_MEDIA
    test_media();
#ifdef HI3372_MEDIA_RESTART
    test_media_restart();
#endif
#endif
    puts("source identity owner PASS");
}
