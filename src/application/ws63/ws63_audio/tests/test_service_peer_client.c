/* Same real SDK callback routers and local server fixture. Only native API
 * acceptance/queue drain is modeled; no fake second protocol consumer. */
#define main fixed_cache_original_main
#define ws63_native_work_notify_control fixed_work_notify
#define ssapc_find_structure fixed_find_structure
#define ssapc_read_req fixed_read_req
#include "test_service_cache.c"
#undef main
#undef ws63_native_work_notify_control
#undef ssapc_find_structure
#undef ssapc_read_req
#include "audio_service_peer_client.h"
#ifdef WS63_AUDIO_PEER_SESSION
#include "audio_service_config.h"
static unsigned readback_values,prepare_values;
static const char *query_mode;
static const uint8_t media_value[]={9};
#define EXPECTED_READS 9
#define EXPECTED_DISCOVERIES 3
#else
#define EXPECTED_READS 8
#define EXPECTED_DISCOVERIES 2
#endif

static uint64_t clock_us=1000,advance_on_quiet;
static audio_result notifications=AUDIO_OK,local_idle=AUDIO_OK;
static unsigned inline_reply,busy_reply;
static errcode_t issue_status;
static const uint8_t source_ap[]={7,91,0,0},sink_ap[]={9,42,0,0};
static const uint8_t source_group[]={7,0x23,0x22,2,0x24,2,0x23,2};
static const uint8_t sink_group[]={9,0x21,0x42,2,0x43,2};
static const uint8_t cap[]={2,7,0,0,0,0,0,0,0,0,0,0,20,
    6,2,0xa0,5,5,1,2,4,1,6,3,1,2,2,1,6,1,2,0x84,0,3,3,0,0,0};
static const uint8_t purpose[]={3,0,0,0};
static const struct { uint16_t service,id,handle;const uint8_t *value;size_t length; } attributes[]={
    {0x605,0x1016,0x126,sink_ap,sizeof(sink_ap)},
    {0x605,0xaaaa,0x130,NULL,0},
    {0x605,0x1015,0x113,source_ap,sizeof(source_ap)},
    {0x606,0x1078,0x243,purpose,sizeof(purpose)},
    {0x606,0x101b,0x224,NULL,0},
    {0x606,0x101a,0x222,cap,sizeof(cap)},
    {0x606,0x101f,0x241,sink_group,sizeof(sink_group)},
    {0x606,0x1077,0x223,purpose,sizeof(purpose)},
    {0x606,0x1019,0x221,source_group,sizeof(source_group)},
    {0x606,0x1020,0x242,cap,sizeof(cap)}
#ifdef WS63_AUDIO_PEER_SESSION
    ,{0x614,0x106f,0x355,media_value,sizeof(media_value)}
    ,{0x614,0x1063,0x356,NULL,0} /* optional name, not a local fixture requirement */
#endif
};
#define ATTRIBUTE_COUNT (sizeof(attributes)/sizeof(attributes[0]))
uint64_t uapi_tcxo_get_us(void) { return clock_us; }
void ws63_native_work_notify_control(void) { assert(!depth);++control_wakes; }
audio_result ws63_native_connection_quiescent(void)
{ assert(!depth && !irq && tid==15);if(advance_on_quiet)clock_us=advance_on_quiet;return notifications; }
audio_result ws63_native_ssap_local_idle(uint16_t lcid,uint32_t generation)
{ assert(lcid==7 && generation==epoch && !depth && !irq && tid==15);return local_idle; }
static void complete_read(unsigned truncated)
{
    size_t i=0;for(;i<ATTRIBUTE_COUNT && attributes[i].handle!=read_handle;++i){}assert(i<ATTRIBUTE_COUNT && attributes[i].value);
    uint8_t bytes[128];size_t n=attributes[i].length;memcpy(bytes,attributes[i].value,n);
#ifdef WS63_AUDIO_PEER_SESSION
    if(readback_values && (attributes[i].id==0x1015 || attributes[i].id==0x1016)) {
        int source=attributes[i].id==0x1015;
        audio_pcm_format f=audio_pcm_16k(10000);
        audio_as_sle_qos q={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1};
        uint8_t request[67];size_t count=0;audio_as_configuration current={0},next;audio_as_outcome outcome;
        assert(audio_as_encode_pcm_configuration(&f,&q,(uint8_t)(source?9:1),request,sizeof(request),&count)==AUDIO_OK);
        assert(audio_as_plan_configure(&current,320,request,count,&next,&outcome)==AUDIO_OK && !outcome.code);
        assert(audio_as_encode_configured_ap((uint8_t)(source?7:9),(uint8_t)(source?91:42),&next,bytes,sizeof(bytes),&n)==AUDIO_OK);
        if(!strcmp(query_mode,"verify-bad-media"))bytes[n-1u]=99;
        if(!strcmp(query_mode,"verify-truncated"))--n;
    }
    if(prepare_values) {
        if(!strcmp(query_mode,"prepare-media") && attributes[i].id==0x106f)bytes[0]=10;
        if(!strcmp(query_mode,"prepare-capacity") && attributes[i].id==0x101a) { bytes[15]=0x3f;bytes[16]=1; }
        if(!strcmp(query_mode,"prepare-purpose") && attributes[i].id==0x1077)memset(bytes,0,n);
        if(!strcmp(query_mode,"prepare-group") && attributes[i].id==0x1019)bytes[2]=0x99;
        if(!strcmp(query_mode,"prepare-identity") && attributes[i].id==0x1015)bytes[1]=92;
        if(!strcmp(query_mode,"prepare-truncated") && attributes[i].id==0x101a)--n;
        if(!strcmp(query_mode,"prepare-busy") && attributes[i].id==0x1015) {
            static const uint8_t occupied[]={7,91,6,0,4,4,1,2,3,4};memcpy(bytes,occupied,sizeof(occupied));n=sizeof(occupied);
        }
    }
    if(attributes[i].id==0x106f) {
        if(!strcmp(query_mode,"media-zero"))bytes[0]=0;
        if(!strcmp(query_mode,"media-length"))bytes[n++]=9;
    }
#endif
    if(busy_reply && attributes[i].id==0x1015) {
        static const uint8_t busy[]={7,91,6,0,4,4,1,2,3,4};memcpy(bytes,busy,sizeof(busy));n=sizeof(busy);
    }
    if(truncated && attributes[i].id==0x101a)--n;
    ssapc_handle_value_t value={.handle=0,.type=0,.data=bytes,.data_len=(uint16_t)n};read_handle=0;
    irq=1;audio_service_properties_read(0,4,&value,0);irq=0;
    memset(bytes,0xa5,sizeof(bytes));
}
errcode_t ssapc_find_structure(uint8_t client,uint16_t conn,ssapc_find_structure_param_t *p)
{ assert(!depth && !irq);return fixed_find_structure(client,conn,p); }
errcode_t ssapc_read_req(uint8_t client,uint16_t conn,uint16_t handle,uint8_t type)
{
    errcode_t r=fixed_read_req(client,conn,handle,type);assert(!depth && !irq);
    if(inline_reply) { complete_read(0);assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_BUSY); }
    return issue_status?issue_status:r;
}
static void primary(void)
{
    for(unsigned i=0;i<EXPECTED_DISCOVERIES;++i) {
#ifdef WS63_AUDIO_PEER_SESSION
        if(i==2 && !strcmp(query_mode,"missing-media"))continue;
#endif
        ssapc_find_service_result_t p={.start_hdl=(uint16_t)(0x100u*(i+1u)),.end_hdl=(uint16_t)(0x100u*(i+1u)+0x80u)};
        uuid_setu2(&p.uuid,(uint16_t)(i==2?0x614:0x605+i));irq=1;audio_service_properties_service(&p,0);irq=0;
        memset(&p,0xa5,sizeof(p));
    }
    ssapc_find_structure_result_t complete={.type=SSAP_FIND_TYPE_PRIMARY_SERVICE};
    audio_service_properties_discovered(0,4,&complete,0x0b);
}
static void property_results(unsigned overflow)
{
    uint16_t service=(uint16_t)(query.start_hdl==0x100?0x605:query.start_hdl==0x200?0x606:0x614);assert(query.start_hdl);query.start_hdl=0;
    if(overflow)for(unsigned i=0;i<33;++i) {
        ssapc_find_property_result_t p={.handle=(uint16_t)(0x101+i),.operate_indication=1};uuid_setu2(&p.uuid,0xaaaa);
        audio_service_properties_found(0,4,&p,0);
    }
    else for(size_t i=0;i<ATTRIBUTE_COUNT;++i)if(attributes[i].service==service) {
        ssapc_find_property_result_t p={.handle=attributes[i].handle,.operate_indication=0x1d,.descriptors_count=2};
        uuid_setu2(&p.uuid,attributes[i].id);
        irq=1;audio_service_properties_found(0,4,&p,0);irq=0;
        memset(&p,0xa5,sizeof(p)); /* no borrowed descriptor/UUID pointer retained */
    }
    ssapc_find_structure_result_t complete={.type=SSAP_FIND_TYPE_PROPERTY};
    audio_service_properties_discovered(0,4,&complete,0);
}
static audio_result finish(unsigned truncated)
{
    for(unsigned step=0;step<40;++step) {
        audio_result r=audio_service_properties_discovery_poll(clock_us);clock_us+=10;
        if(r!=AUDIO_E_BUSY)return r;
        if(query.start_hdl)property_results(0);
        else if(read_handle)complete_read(truncated);
    }
    if(busy_reply)return AUDIO_E_BUSY;
    assert(0);return AUDIO_E_STATE;
}
static void close_cache(void)
{
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_BUSY);
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
    quiet=AUDIO_OK;notifications=AUDIO_E_BUSY;
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_BUSY && audio_service_peer_client_active());
    notifications=AUDIO_OK;assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    assert(!audio_service_peer_client_active());
    /* This models native cancellation AFTER disconnect and both quiet proofs,
     * not forcibly clearing an in-flight native object to report success. */
    read_handle=0;query.start_hdl=0;
}
int main(int argc,char **argv)
{
    const char *mode=argc==2?argv[1]:"normal";assert(argc<=2);
#ifdef WS63_AUDIO_PEER_SESSION
    query_mode=mode;
#endif
    assert(audio_service_catalog_start(1)==AUDIO_OK);audio_result r=AUDIO_E_BUSY;
    for(unsigned i=0;i<6 && r==AUDIO_E_BUSY;++i) {
        if(started_handle) { uint16_t h=started_handle;started_handle=0;audio_service_catalog_started(1,h,0); }
        r=audio_service_catalog_ready();
    }
    assert(r==AUDIO_OK);assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);audio_pcm_format format=audio_pcm_16k(10000);
    assert(audio_service_properties_discovery_begin(1,4,epoch,&format,3,clock_us)==AUDIO_OK);
    audio_as_peer_selection pending;memset(&pending,0xa5,sizeof(pending));uint32_t pending_revision=99;
    assert(audio_service_properties_discovery_snapshot(epoch,&pending,&pending_revision)==AUDIO_E_BUSY);
    assert(pending_revision==99 && pending.generation==UINT32_C(0xa5a5a5a5));
    primary();notifications=AUDIO_E_BUSY;
    assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_BUSY && discovery_count==0);
    notifications=AUDIO_OK;local_idle=AUDIO_E_BUSY;
    assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_BUSY && discovery_count==0);
    local_idle=AUDIO_OK;
    if(!strcmp(mode,"timeout")) {
        advance_on_quiet=5001000;
        assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_TIMEOUT && discovery_count==0);advance_on_quiet=0;
    } else if(!strcmp(mode,"overflow")) {
        assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_BUSY);property_results(1);
        assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_QUEUE_FULL);
    } else if(!strcmp(mode,"cancel")) {
        assert(audio_service_peer_client_cancel()==AUDIO_OK);
        assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_CANCELLED);
    } else {
        if(!strcmp(mode,"inline"))inline_reply=1;
        if(!strcmp(mode,"busy"))busy_reply=1;
        if(!strcmp(mode,"reject"))issue_status=9;
        r=finish(!strcmp(mode,"truncated"));
        if(!strcmp(mode,"busy")) {
            assert(r==AUDIO_E_BUSY && read_count==EXPECTED_READS);clock_us=5001000;
            assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_TIMEOUT);
        }
        else if(!strcmp(mode,"reject"))assert(r==AUDIO_E_RESOURCE);
        else if(!strcmp(mode,"truncated"))assert(r==AUDIO_E_DATA);
#ifdef WS63_AUDIO_PEER_SESSION
        else if(!strcmp(mode,"missing-media"))assert(r==AUDIO_E_UNSUPPORTED);
        else if(!strcmp(mode,"media-zero") || !strcmp(mode,"media-length"))assert(r==AUDIO_E_DATA);
#endif
        else {
            assert(r==AUDIO_OK && read_count==EXPECTED_READS && discovery_count==EXPECTED_DISCOVERIES);
            audio_as_peer_selection s;uint32_t revision=0;
            assert(audio_service_properties_discovery_snapshot(epoch,&s,&revision)==AUDIO_OK && revision==1);
            assert(s.transmit.ap==42 && s.transmit.group==9 && s.receive.ap==91 && s.receive.group==7);
            assert(audio_service_properties_discovery_snapshot(epoch+1,&s,&revision)==AUDIO_E_STALE);
            tid=42;assert(audio_service_properties_discovery_poll(clock_us)==AUDIO_E_CONTEXT);tid=15;
            if(!strcmp(mode,"duplicate")) {
                ssapc_handle_value_t unsolicited={0};audio_service_properties_read(0,4,&unsolicited,0);
                assert(audio_service_properties_discovery_snapshot(epoch,&s,&revision)==AUDIO_E_DATA);
            }
#ifdef WS63_AUDIO_PEER_SESSION
            else {
                uint8_t media=0;assert(audio_service_properties_discovery_media(epoch,&media)==AUDIO_OK && media==9);
                assert(audio_service_properties_discovery_media(epoch+1,&media)==AUDIO_E_STALE);
                /* A cached identity cannot authorize current CONFIGURE.
                 * Wrong parent/revision and readback before prepare do not issue. */
                unsigned original_reads=read_count;
                assert(audio_service_properties_discovery_prepare(epoch+1,revision,5,12,&format,1,clock_us)==AUDIO_E_STALE);
                assert(audio_service_properties_discovery_prepare(epoch,revision+1,5,12,&format,1,clock_us)==AUDIO_E_STALE);
                assert(audio_service_properties_discovery_verify(epoch,revision,5,12,&format,1,clock_us)==AUDIO_E_STALE);
                assert(read_count==original_reads);
                prepare_values=1;
                if(!strcmp(mode,"prepare-inline"))inline_reply=1;
                if(!strcmp(mode,"prepare-reject"))issue_status=9;
                if(!strcmp(mode,"prepare-quiet-timeout"))advance_on_quiet=clock_us+1000000;
                audio_result prep=AUDIO_E_BUSY;
                for(unsigned step=0;step<20 && prep==AUDIO_E_BUSY;++step) {
                    prep=audio_service_properties_discovery_prepare(epoch,revision,5,12,&format,1,clock_us);clock_us+=10;
                    if(prep==AUDIO_E_BUSY) {
                        uint32_t untouched=99;audio_as_peer_selection unpublished={0};
                        assert(audio_service_properties_discovery_snapshot(epoch,&unpublished,&untouched)==AUDIO_E_BUSY && untouched==99);
                    }
                    if(read_handle && !strcmp(mode,"prepare-cancel")) {
                        assert(audio_service_peer_client_cancel()==AUDIO_OK);continue;
                    }
                    if(read_handle && !strcmp(mode,"prepare-timeout")) { clock_us+=1000000;continue; }
                    if(read_handle)complete_read(0);
                }
                int prepare_failure=strncmp(mode,"prepare-",8)==0 && strcmp(mode,"prepare-inline") && strcmp(mode,"prepare-repeat");
                if(prepare_failure) {
                    audio_result expected=!strcmp(mode,"prepare-media") || !strcmp(mode,"prepare-identity")?AUDIO_E_STALE:
                        !strcmp(mode,"prepare-capacity") || !strcmp(mode,"prepare-purpose")?AUDIO_E_UNSUPPORTED:
                        !strcmp(mode,"prepare-reject")?AUDIO_E_RESOURCE:
                        !strcmp(mode,"prepare-cancel")?AUDIO_E_CANCELLED:
                        strstr(mode,"timeout")?AUDIO_E_TIMEOUT:!strcmp(mode,"prepare-busy")?AUDIO_E_BUSY:AUDIO_E_DATA;
                    assert(prep==expected);
                    if(!strcmp(mode,"prepare-quiet-timeout"))assert(read_count==original_reads);
                    advance_on_quiet=0;
                    if(expected==AUDIO_E_BUSY) {
                        clock_us+=1000000;
                        assert(audio_service_properties_discovery_prepare(epoch,revision,5,12,&format,1,clock_us)==AUDIO_E_TIMEOUT);
                    }
                    assert(audio_service_properties_discovery_verify(epoch,revision,5,12,&format,1,clock_us)!=AUDIO_OK);
                    close_cache();puts("actual pre-CONFIGURE reread rejects stale/unsupported/late data; host model only");return 0;
                }
                assert(prep==AUDIO_OK && read_count==original_reads+EXPECTED_READS);
                assert(audio_service_properties_discovery_prepare(epoch,revision,5,12,&format,1,clock_us)==AUDIO_OK);
                assert(audio_service_properties_discovery_prepare(epoch,revision,5,12,&format,2,clock_us)==AUDIO_E_STALE);
                assert(read_count==original_reads+EXPECTED_READS);
                assert(audio_service_properties_discovery_snapshot(epoch,&s,&revision)==AUDIO_OK && revision==1);
                prepare_values=0;readback_values=1;
                if(!strcmp(mode,"verify-inline"))inline_reply=1;
                audio_result v=AUDIO_E_BUSY;unsigned before=read_count;
                if(!strcmp(mode,"verify-quiet-timeout"))advance_on_quiet=clock_us+1000000;
                for(unsigned step=0;step<10 && v==AUDIO_E_BUSY;++step) {
                    v=audio_service_properties_discovery_verify(epoch,revision,5,12,&format,1,clock_us);
                    clock_us+=10;
                    if(read_handle && !strcmp(mode,"verify-cancel")) {
                        assert(audio_service_peer_client_cancel()==AUDIO_OK);continue;
                    }
                    if(read_handle && !strcmp(mode,"verify-timeout")) { clock_us+=1000000;continue; }
                    if(read_handle)complete_read(0);
                }
                if(!strcmp(mode,"verify-quiet-timeout")) { assert(v==AUDIO_E_TIMEOUT && read_count==before);advance_on_quiet=0; }
                else if(!strcmp(mode,"verify-timeout"))assert(v==AUDIO_E_TIMEOUT);
                else if(!strcmp(mode,"verify-cancel"))assert(v==AUDIO_E_CANCELLED);
                else if(!strcmp(mode,"verify-bad-media") || !strcmp(mode,"verify-truncated"))assert(v==AUDIO_E_DATA);
                else {
                    assert(v==AUDIO_OK && read_count==before+2);
                    assert(audio_service_properties_discovery_verify(epoch,revision,5,12,&format,1,clock_us)==AUDIO_OK && read_count==before+2);
                    assert(audio_service_properties_discovery_verify(epoch,revision,5,11,&format,1,clock_us)==AUDIO_E_STALE);
                    assert(audio_service_properties_discovery_verify(epoch,revision+1,5,13,&format,1,clock_us)==AUDIO_E_STALE);
                    if(!strcmp(mode,"prepare-repeat")) {
                        readback_values=0;prepare_values=1;unsigned count=read_count;prep=AUDIO_E_BUSY;
                        for(unsigned step=0;step<20 && prep==AUDIO_E_BUSY;++step) {
                            prep=audio_service_properties_discovery_prepare(epoch,revision,6,13,&format,1,clock_us);clock_us+=10;
                            if(read_handle)complete_read(0);
                        }
                        assert(prep==AUDIO_OK && read_count==count+EXPECTED_READS);
                        assert(audio_service_properties_discovery_verify(epoch,revision,5,12,&format,1,clock_us)==AUDIO_E_STALE);
                        assert(audio_service_properties_discovery_prepare(epoch,revision,5,12,&format,1,clock_us)==AUDIO_E_STALE);
                    }
                }
            }
#endif
        }
    }
    close_cache();
    if(!strcmp(mode,"normal")) {
#ifdef WS63_AUDIO_PEER_SESSION
        readback_values=prepare_values=0;
#endif
        ++epoch;clock_us+=100;quiet=AUDIO_E_BUSY;
        assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
        assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
        assert(audio_service_properties_discovery_begin(1,4,epoch,&format,3,clock_us)==AUDIO_OK);
        /* Foreign public connection/client callbacks cannot be relabeled with
         * the new generation. Same-handle reuse follows both real quiet proofs. */
        audio_service_properties_found(0,99,NULL,1);
        audio_service_properties_read(1,4,NULL,1);
        primary();assert(finish(0)==AUDIO_OK);
        audio_as_peer_selection s;uint32_t revision=0;
        assert(audio_service_properties_discovery_snapshot(epoch,&s,&revision)==AUDIO_OK && revision==2);
        assert(audio_service_properties_discovery_snapshot(epoch-1,&s,&revision)==AUDIO_E_STALE);
        close_cache();
    }
    puts("same-owner dynamic peer callbacks, copy, native fences and retirement: host only");return 0;
}
