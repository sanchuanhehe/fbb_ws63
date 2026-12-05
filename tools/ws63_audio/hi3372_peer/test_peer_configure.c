#include <assert.h>
#include "peer_configure.c"

static unsigned mode, calls;
#ifdef HI3372_CONFIGURE_SINK
static uint8_t seen_media;
uint8_t hi3372_source_identity_observed(uint32_t gen,uint16_t conn)
{ assert(gen==9 && conn==12);return seen_media; }
#endif
unsigned osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned key) { assert(!key); }
unsigned long osal_msleep(unsigned ms) { return ms; }
void uuid_setu2(sle_uuid_t *u,uint16_t n)
{
    memset(u,0,sizeof(*u));u->len=2;u->uuid[14]=(uint8_t)n;u->uuid[15]=(uint8_t)(n>>8);
}
bool hi3372_configure_link_locked(uint32_t gen,uint8_t client,uint16_t conn)
{ return gen==9 && client==2 && conn==12; }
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
        hi3372_configure_response(client,conn+1,&reply);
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
int main(void)
{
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
}
