/* Reuse the existing real-service fixture, without running its destructive
 * final local-registration-fault cases. No duplicate fake protocol server. */
#define main service_cache_legacy_main
#define ssapc_read_req discovery_read_req
#include "test_service_cache.c"
#undef ssapc_read_req
#undef main
static audio_result notifications;
static errcode_t issue_status;
static unsigned inline_read,duplicate_in_drain;
static uint64_t local_us=1000,advance_in_drain;
uint64_t uapi_tcxo_get_us(void) { return local_us; }
static void completion(uint8_t client,int malformed)
{
    uint8_t bytes[32];size_t n=0;
    assert(audio_as_encode_capability(320,1,bytes,sizeof(bytes),&n)==AUDIO_OK);
    if(malformed)bytes[3]^=1;
    ssapc_handle_value_t v={.data=bytes,.data_len=(uint16_t)n};
    read_handle=0;audio_service_properties_read(client,4,&v,0);memset(bytes,0x55,sizeof(bytes));
}
audio_result ws63_native_connection_quiescent(void)
{
    if(advance_in_drain)local_us=advance_in_drain;
    if(duplicate_in_drain) { duplicate_in_drain=0;completion(0,0); }
    return notifications;
}
errcode_t ssapc_read_req(uint8_t client,uint16_t conn,uint16_t handle,uint8_t type)
{
    errcode_t r=discovery_read_req(client,conn,handle,type);
    assert(!depth && !irq);
    if(inline_read) {
        tid=42;completion(0,0);tid=15;
        assert(audio_service_properties_recheck_poll(4,epoch,local_us)==AUDIO_E_BUSY);
    }
    return issue_status?issue_status:r;
}
static void open_peer(void)
{
    quiet=AUDIO_E_BUSY;notifications=AUDIO_OK;issue_status=0;inline_read=duplicate_in_drain=0;
    advance_in_drain=0;local_us=1000;read_handle=0;query.start_hdl=0;
    assert(audio_service_properties_connection(4,1,epoch)==AUDIO_OK);
    assert(audio_service_properties_bind(4,7,epoch)==AUDIO_OK);
    assert(audio_service_catalog_bind(7,epoch)==AUDIO_OK);commission();
}
static void close_peer(void)
{
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_E_BUSY);
    quiet=AUDIO_OK;assert(audio_service_catalog_retire(7,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    completion(0,0); /* old disconnected callback cannot restart/relabel a read */
    ++epoch;base=(uint16_t)(base+1000);open_peer();
}
static audio_result begin(uint16_t id)
{ return audio_service_properties_recheck_begin(1,4,epoch,id,local_us); }
static audio_result poll(void)
{ return audio_service_properties_recheck_poll(4,epoch,local_us); }
int main(void)
{
    assert(audio_service_catalog_start(1)==AUDIO_OK);
    audio_result r=AUDIO_E_BUSY;
    for(unsigned i=0;i<6 && r==AUDIO_E_BUSY;i++) {
        if(started_handle) { uint16_t h=started_handle;started_handle=0;audio_service_catalog_started(1,h,0); }
        r=audio_service_catalog_ready();
    }
    assert(r==AUDIO_OK);open_peer();
    assert(begin(0x1015)==AUDIO_E_UNSUPPORTED);
    assert(audio_service_properties_recheck_begin(1,4,epoch+1,0x101a,1000)==AUDIO_E_STALE);
    tid=42;assert(begin(0x101a)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(begin(0x101a)==AUDIO_E_CONTEXT);irq=0;
    notifications=AUDIO_E_BUSY;unsigned before=read_count;
    assert(begin(0x101a)==AUDIO_E_BUSY && read_count==before);
    notifications=AUDIO_OK;inline_read=1;assert(begin(0x101a)==AUDIO_OK && read_count==before+1);
    assert(poll()==AUDIO_OK);assert(poll()==AUDIO_OK);
    assert(begin(0x101a)==AUDIO_E_BUSY && read_count==before+1);
    close_peer();assert(begin(0x1020)==AUDIO_OK);
    assert(poll()==AUDIO_E_BUSY);completion(0,0);
    notifications=AUDIO_E_BUSY;assert(poll()==AUDIO_E_BUSY);notifications=AUDIO_OK;
    assert(poll()==AUDIO_OK);close_peer();
    assert(begin(0x101a)==AUDIO_OK);completion(0,0);local_us=2001000;
    assert(poll()==AUDIO_E_TIMEOUT);local_us=1000;assert(poll()==AUDIO_E_TIMEOUT);
    assert(begin(0x101a)==AUDIO_E_BUSY);close_peer();
    inline_read=1;issue_status=9;assert(begin(0x101a)==AUDIO_E_RESOURCE);
    assert(poll()==AUDIO_E_RESOURCE);close_peer();
    assert(begin(0x101a)==AUDIO_OK);completion(0,1);assert(poll()==AUDIO_E_DATA);close_peer();
    assert(begin(0x101a)==AUDIO_OK);completion(0,0);completion(0,0);
    assert(poll()==AUDIO_E_DATA);close_peer();
    assert(begin(0x101a)==AUDIO_OK);completion(1,0);assert(poll()==AUDIO_E_DATA);close_peer();
    assert(begin(0x101a)==AUDIO_OK);irq=1;completion(0,0);irq=0;
    assert(poll()==AUDIO_E_DATA);close_peer();
    assert(begin(0x101a)==AUDIO_OK);local_us=999;assert(poll()==AUDIO_E_STALE);close_peer();
    assert(begin(0x101a)==AUDIO_OK);completion(0,0);advance_in_drain=2001000;
    assert(poll()==AUDIO_E_TIMEOUT);close_peer();
    assert(begin(0x101a)==AUDIO_OK);completion(0,0);duplicate_in_drain=1;
    assert(poll()==AUDIO_E_DATA);close_peer();
    assert(begin(0x101a)==AUDIO_OK);
    assert(audio_service_properties_connection(4,0,epoch)==AUDIO_OK);
    assert(poll()==AUDIO_E_STATE);quiet=AUDIO_OK;
    assert(audio_service_catalog_retire(7,epoch)==AUDIO_OK);
    assert(audio_service_properties_retire(4,7,epoch)==AUDIO_OK);
    assert(!depth);puts("real capability reread: identity, async copy, deadline, interleaving and retirement models passed");return 0;
}
