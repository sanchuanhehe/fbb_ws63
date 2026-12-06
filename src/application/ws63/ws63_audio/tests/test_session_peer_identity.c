/* Actual selector -> copied session binding -> formal CONFIGURE/OPEN/START/
 * STOP/RELEASE requests and completions. Native/SSAP boundaries are modeled;
 * this is not discovery, authentication, RF or application-delivery evidence. */
#define main retained_fixed_peer_session_models
#include "test_session_channel.c"
#undef main
#ifndef TEST_PEER_SOURCE
#define TEST_PEER_SOURCE 91
#define TEST_PEER_SINK 42
#endif

static audio_as_peer_selection select_actual_values(uint32_t generation,const audio_pcm_format *f)
{
    uint8_t source[]={7,TEST_PEER_SOURCE,0,0},sink[]={9,TEST_PEER_SINK,0,0};
    uint8_t sg[8],dg[8],cap[32],types[]={1,0,0,0};size_t sn=0,dn=0,cn=0;
    assert(audio_as_encode_group(7,23,24,sg,sizeof(sg),&sn)==AUDIO_OK);
    assert(audio_as_encode_group(9,26,27,dg,sizeof(dg),&dn)==AUDIO_OK);
    assert(audio_as_encode_capability(320,1,cap,sizeof(cap),&cn)==AUDIO_OK);
    /* Discovery order, AP IDs and attribute groups differ from local AP1/2.
     * These are standard attribute values, not a preselected identity object. */
    const audio_as_peer_property values[]={
        {0x0606,0x1020,26,cap,cn},{0x0605,0x1016,20,sink,sizeof(sink)},
        {0x0606,0x1077,24,types,sizeof(types)},{0x0606,0x101f,25,dg,dn},
        {0x0605,0x1015,19,source,sizeof(source)},{0x0606,0x1078,27,types,sizeof(types)},
        {0x0606,0x101a,23,cap,cn},{0x0606,0x1019,22,sg,sn}};
    audio_as_peer_database db={generation,16,20,21,27,values,sizeof(values)/sizeof(values[0])};
    audio_as_peer_selection s;
    assert(audio_as_peer_select_pcm(&db,generation,f,1,3,&s)==AUDIO_OK);
    assert(s.receive.ap==TEST_PEER_SOURCE && s.transmit.ap==TEST_PEER_SINK);
    return s; /* all borrowed input bytes are gone; selection owns identities */
}
static void bind_selected(uint32_t generation)
{
    parent_alive=1;observed=retired=0;
    parent=(ws63_iob_parent){.reference={.generation=generation,.role=0,.interval_ticks=80,.remote_tick=1000},
        .duration_88_ticks=8,.duration_92_ticks=8};
    audio_pcm_format f=audio_pcm_16k(10000);
    audio_as_peer_selection s=select_actual_values(generation,&f);
    assert(audio_service_session_bind_peer(4,generation,9,&s,7,&f)==AUDIO_OK);
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
}
static void complete_expected(uint32_t generation,uint8_t opcode)
{
    const uint8_t response[]={opcode,2,TEST_PEER_SOURCE,0,TEST_PEER_SINK,0};
    const uint8_t start[]={3,1,TEST_PEER_SINK,0};
    audio_service_session_complete(generation,33,AUDIO_OK,0,
        opcode==AUDIO_AS_START?start:response,(uint16_t)(opcode==AUDIO_AS_START?sizeof(start):sizeof(response)));
}
static void assert_request(uint8_t opcode)
{
    audio_as_request r;assert(audio_as_decode_request(transport,transport_length,&r)==AUDIO_OK);
    assert(r.opcode==opcode && r.count==(opcode==AUDIO_AS_START?1:2));
    audio_as_iterator it;audio_as_iterate(&r,&it);audio_as_entry e;
    for(unsigned index=0;it.left;++index) {
        assert(audio_as_next(&it,&e)==AUDIO_OK);
        assert(e.id==(opcode==AUDIO_AS_START || index?TEST_PEER_SINK:TEST_PEER_SOURCE));
        if(opcode==AUDIO_AS_CONFIGURE) {
            audio_pcm_format f;size_t used=0;
            assert(audio_as_decode_pcm_item(e.configuration,e.length,&f,&used)==AUDIO_OK);
            assert(f.sample_rate_hz==16000 && f.sdu_bytes==320 && f.interval_us==10000);
            assert(e.configuration[e.length-1u]==(index?1:9)); /* actual source-media IDs, not AP/group IDs */
        } else if(opcode==AUDIO_AS_RELEASE)assert(e.release_indication==1);
    }
}
static void inline_complete(const uint8_t *p,uint16_t n)
{
    assert(n && peer.pending && peer.issuing);
    complete_expected(owner.generation,p[0]);
    assert(audio_service_session_remote_result()==AUDIO_E_BUSY);
    assert(audio_service_session_remote(AUDIO_AS_RELEASE)==AUDIO_E_BUSY);
}
static void preflight(void)
{
    parent=(ws63_iob_parent){.reference={.generation=100,.role=0,.interval_ticks=80,.remote_tick=1000},
        .duration_88_ticks=8,.duration_92_ticks=8};
    audio_pcm_format f=audio_pcm_16k(10000);
    audio_as_peer_selection s=select_actual_values(100,&f),bad=s;
    assert(audio_service_session_bind_peer(4,100,9,NULL,7,&f)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_bind_peer(4,100,9,&s,0,&f)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_bind_peer(4,100,9,&s,7,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_service_session_bind_peer(4,101,9,&s,7,&f)==AUDIO_E_STALE);
    for(unsigned d=1;d<=2;++d) {
        bad=s;bad.directions=(uint8_t)d;
        assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_UNSUPPORTED);
    }
    bad=s;bad.stream_type=2;assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_UNSUPPORTED);
    bad=s;bad.transmit.ap=bad.receive.ap;assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_DATA);
    bad=s;bad.receive.group=0;assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_DATA);
    bad=s;bad.transmit.ap_handle=0;assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_DATA);
    bad=s;bad.transmit.capability_handle=bad.receive.ap_handle;
    assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_DATA);
    audio_pcm_format unsupported=audio_pcm_16k(20000);
    assert(audio_service_session_bind_peer(4,100,9,&s,7,&unsupported)==AUDIO_E_UNSUPPORTED);
    irq=1;assert(audio_service_session_bind_peer(4,100,9,&s,7,&f)==AUDIO_E_CONTEXT);irq=0;
    assert(!owner.active && !channel.bound && !transport_calls);
    assert(audio_service_session_bind_peer(4,100,0,&s,7,&f)==AUDIO_E_ARGUMENT);
    assert(!owner.active);
    assert(audio_service_session_bind_peer(4,100,9,&s,7,&f)==AUDIO_OK);
    assert(audio_service_session_bind_peer(4,100,9,&s,7,&f)==AUDIO_OK);
    assert(audio_service_session_bind(4,100,9)==AUDIO_E_BUSY); /* cannot silently return to fixed APs */
    assert(audio_service_session_bind_peer(4,100,9,&s,8,&f)==AUDIO_E_BUSY);
    assert(audio_service_session_bind_peer(4,100,8,&s,7,&f)==AUDIO_E_BUSY);
    bad=s;bad.receive.ap=43;assert(audio_service_session_bind_peer(4,100,9,&bad,7,&f)==AUDIO_E_BUSY);
    tid=16;assert(audio_service_session_bind_peer(4,100,9,&s,7,&f)==AUDIO_E_CONTEXT);tid=15;
    /* Mutating/destroying the caller's view cannot change the active binding. */
    memset(&s,0,sizeof(s));memset(&f,0,sizeof(f));
    assert(peer.selection.receive.ap==TEST_PEER_SOURCE && peer.selection.transmit.ap==TEST_PEER_SINK);
    assert(peer.selected_format.sample_rate_hz==16000 && peer.selection_revision==7);
    assert(audio_service_session_peer(1,7)==AUDIO_E_UNSUPPORTED); /* fixed negative-test vectors are separate */
    assert(audio_service_session_channel_bind(0,0)==AUDIO_OK);
}
static void normal_lifecycle(void)
{
    audio_pcm_format f=audio_pcm_16k(10000);
    assert(audio_service_session_configure(1,&f)==AUDIO_OK);
    assert(owner.ap[0].present==7 && owner.ap[1].present==7);
    assert(owner.ap[0].metadata[owner.ap[0].metadata_length-1u]==1);
    assert(owner.ap[1].metadata[owner.ap[1].metadata_length-1u]==9);
    assert(audio_service_session_configure(0,&f)==AUDIO_OK);assert_request(1);
    complete_expected(99,1);assert(audio_service_session_remote_result()==AUDIO_E_BUSY);
    complete_expected(100,1);assert(peer.remote_configured==3);
    assert(audio_service_session_remote_result()==AUDIO_OK && peer.remote_configured==3);
    assert(!audio_service_session_channel_ready());
    assert(audio_service_session_local(AUDIO_AS_OPEN)==AUDIO_OK);
    audio_service_session_close();assert(owner.active && channel.bound); /* no in-place overwrite of work */
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    assert(audio_service_session_channel_event(100,WS63_LLCP_TX_ACK,AUDIO_IOB_ESTABLISH,NULL,AUDIO_OK)==AUDIO_OK);
    observed=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_ready());
    assert(audio_service_session_remote(AUDIO_AS_OPEN)==AUDIO_OK);assert_request(2);
    complete_expected(100,2);assert(audio_service_session_remote_result()==AUDIO_OK);
    audio_callbacks cb={.receive=pcm_received,.sent=sent_pcm};
    assert(audio_service_session_pcm_bind(101,&cb)==AUDIO_OK);
    for(uint32_t stream=101;stream<=102;++stream) {
        if(stream==102)assert(audio_service_session_pcm_bind(stream,&cb)==AUDIO_OK);
        assert(audio_service_session_local(AUDIO_AS_START)==AUDIO_OK);
        assert(audio_service_session_channel_poll()==AUDIO_OK && channel.receiving);
        assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_OK);assert_request(3);
        const uint8_t not_ready[]={3,1,TEST_PEER_SINK,12};
        audio_service_session_complete(100,33,AUDIO_OK,0,not_ready,sizeof(not_ready));
        assert(audio_service_session_remote_result()==AUDIO_E_STATE && !peer.failed && !channel.transmitting);
        assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_OK);
        complete_expected(100,3);assert(audio_service_session_remote_result()==AUDIO_OK && channel.transmitting);
        assert(owner.streaming==3 && owner.associated==3);
        assert(audio_service_session_remote(AUDIO_AS_STOP)==AUDIO_OK);assert_request(4);
        complete_expected(100,4);assert(audio_service_session_remote_result()==AUDIO_OK);
        assert(audio_service_session_local(AUDIO_AS_STOP)==AUDIO_OK);
        assert(audio_service_session_channel_poll()==AUDIO_OK);
        assert(!owner.streaming && owner.associated==3 && channel.tx_open && !channel.receiving);
        now+=10000;
    }
    assert(audio_service_session_remote(AUDIO_AS_RELEASE)==AUDIO_OK);assert_request(5);
    complete_expected(100,5);assert(audio_service_session_remote_result()==AUDIO_OK);
    assert(audio_service_session_local(AUDIO_AS_RELEASE)==AUDIO_OK);
    assert(audio_service_session_channel_poll()==AUDIO_E_BUSY);
    retired=1;assert(audio_service_session_channel_poll()==AUDIO_OK && audio_service_session_channel_released());
    assert(!owner.associated && !owner.streaming && !channel.native.owned && !channel.tx_open);
    ssap_quiet=llcp_quiet=AUDIO_OK;audio_service_session_close();assert(!owner.active && !channel.bound);
}
static void transaction_edges(void)
{
    audio_pcm_format f=audio_pcm_16k(10000);
    bind_selected(101);
    transport_result=AUDIO_E_NO_CREDIT;
    assert(audio_service_session_configure(0,&f)==AUDIO_E_NO_CREDIT && !peer.pending && !peer.failed);
    transport_result=AUDIO_OK;transport_hook=inline_complete;
    assert(audio_service_session_configure(0,&f)==AUDIO_OK && peer.done && !peer.issuing);assert_request(1);
    transport_hook=NULL;
    /* A standard release event may also mention other, unselected APs. The
     * response then event order cannot be undone by later result polling. */
    const uint8_t unrelated[]={3,1,17},event[]={3,3,17,TEST_PEER_SOURCE,TEST_PEER_SINK};
    event_received(NULL,101,34,unrelated,sizeof(unrelated));assert(peer.remote_configured==3 && !peer.failed);
    event_received(NULL,101,34,event,sizeof(event));
    assert(!peer.failed && !peer.remote_configured && peer.event_received==1);
    assert(audio_service_session_remote_result()==AUDIO_OK && !peer.remote_configured);
    /* An unrelated source/old fixed AP2 must never complete the selected sink. */
    assert(audio_service_session_remote(AUDIO_AS_OPEN)==AUDIO_OK);
    const uint8_t wrong[]={2,2,1,0,2,0};
    audio_service_session_complete(101,33,AUDIO_OK,0,wrong,sizeof(wrong));
    assert(audio_service_session_remote_result()==AUDIO_E_DATA && peer.failed && peer.pending);
    assert(audio_service_session_remote(AUDIO_AS_RELEASE)==AUDIO_E_STATE);
    audio_service_session_close();assert(!owner.active && !channel.bound);
    bind_selected(102);transport_result=AUDIO_E_NO_CREDIT;transport_hook=inline_complete;
    assert(audio_service_session_configure(0,&f)==AUDIO_E_DATA); /* never advertise contradictory ownership as retryable NO_CREDIT */
    assert(peer.failed && peer.pending && peer.done); /* contradictory result cannot free/replace ownership */
    transport_hook=NULL;transport_result=AUDIO_OK;
    assert(audio_service_session_remote_result()==AUDIO_E_DATA);
    audio_service_session_close();assert(!owner.active && !channel.bound);
    /* Actual owner retirement permits a fresh generation and a fixed fixture;
     * a stale selected response/event cannot contaminate that binding. */
    assert(audio_service_session_bind(4,103,9)==AUDIO_OK);
    complete_expected(102,1);
    const uint8_t old_event[]={3,1,TEST_PEER_SINK};event_received(NULL,102,34,old_event,sizeof(old_event));
    assert(!peer.failed && !peer.selection_revision && !peer.pending);
    audio_service_session_close();
    bind_selected(104);
    const uint8_t duplicate[]={3,2,17,17};
    event_received(NULL,104,34,duplicate,sizeof(duplicate));
    assert(peer.failed && !peer.event_received); /* even an unselected ID cannot repeat */
    audio_service_session_close();assert(!owner.active && !channel.bound);
}
int main(void)
{
    preflight();normal_lifecycle();transaction_edges();
    puts("Selected remote APs -> formal copied session/control lifecycle; HOST MODEL ONLY, no RF/PCM delivery");
    return 0;
}
