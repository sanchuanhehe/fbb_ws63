/* Actual publisher, callback dispatch, method decode and response encoding.
 * The native SSAP API, scheduler and authenticated parent are fixtures. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "peer_source_identity.c"

enum { SERVER=5, MEDIA=8, NAME=10, INSTANCE=15, SERVICE=24, METHOD=29, EVENT=33, CONN=0, GEN=9 };
static const native_server_callbacks *identity;
static unsigned locks,servers,started,removed;
static uint16_t waiting;
_Static_assert(sizeof(state)==92,"preserve 0614 snapshot");
#ifdef HI3372_PEER_CONTROL
enum scenario { OK, REJECT_MEDIA, REGISTER, ADD, METHOD_ADD, METHOD_ALIAS, EVENT_ADD,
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
    assert(identity && uuid_is(uuid,0x0605) && !management && state.phase==SOURCE_STARTED);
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
    assert(!locks && server==SERVER && service==MEDIA && info->operations==SSAP_OPERATE_INDICATION_BIT_READ);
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
        *handle=scenario==METHOD_ALIAS?SERVICE:METHOD;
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
    return enqueue;
}
static void test_calls(void)
{
    uint8_t start[]={3,1,2},open[]={2,2,2,1},duplicate[]={3,2,2,2};
    native_control_request req={.request=0xf312,.handle=METHOD,.response=1,.length=3,.value=start};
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
    req.response=1;req.value=NULL;
    dispatch->method(SERVER,CONN,&req);
    req.value=start;req.length=2;
    dispatch->method(SERVER,CONN,&req);
    req.length=UINT16_MAX;
    dispatch->method(SERVER,CONN,&req);
    req.length=sizeof(duplicate);req.value=duplicate;
    dispatch->method(SERVER,CONN,&req);
    assert(!sent && control.malformed==8 && !control.busy);
    req.length=sizeof(start);req.value=start;
    nested=true;
    dispatch->method(SERVER,CONN,&req);
    nested=false;
    assert(sent==1 && control.replies==1 && control.denied==7 && !control.busy && last_request==0xf312);
    assert(last_length==4 && !memcmp(last,(uint8_t[]){3,1,2,4},4));
    memset(start,0,sizeof(start));
    assert(control.reply_length==last_length && !memcmp(last,control.reply,last_length));
    req.length=sizeof(open);req.value=open;req.request=0x33;
    enqueue=27;
    dispatch->method(SERVER,CONN,&req);
    assert(sent==2 && control.replies==1 && control.reply_rc==27 && last_request==0x33 && !control.busy);
    assert(last_length==6 && !memcmp(last,(uint8_t[]){2,2,2,4,1,4},6));
    hi3372_source_identity_down_locked();
    hi3372_source_identity_up_locked(GEN+1,CONN);
    dispatch->method(SERVER,CONN,&req);
    assert(!state.active && sent==2 && control.denied==8);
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
    test_calls();
#else
    hi3372_source_identity_down_locked();
#endif
    assert(!state.invalid && !state.active && state.reads==1 && state.instance_reads==1 && !locks);
    puts("source identity owner PASS");
}
