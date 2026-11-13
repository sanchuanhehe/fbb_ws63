/* Literal standard vectors, independent of local service encoders and fixture
 * AP IDs/handles. No native callbacks, RF, security or lifecycle result claim. */
#include "audio_service_peer.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static const uint8_t source[]={7,91,0,0},sink[]={9,42,0,0};
static const uint8_t source_group[]={7,0x23,0x22,0x02,0x24,0x02,0x23,0x02};
static const uint8_t sink_group[]={9,0x21,0x42,0x02,0x43,0x02};
/* Extra codec before PCM, reordered PCM TLVs, rates16/48k, depths16/24,
 * up to2 channels, signed integer/float, both endian, maximum1440B. These
 * extra peer capabilities do NOT become local supported configurations. */
static const uint8_t capability[]={2,7,0,0,0,0,0, 0,0,0,0,0,20,
    6,2,0xa0,5, 5,1,2, 4,1,6, 3,1,2, 2,1,6, 1,2,0x84,0,
    3,3,0,0,0};
static const uint8_t types[]={3,0,0,0};
static audio_as_peer_property values[16];
static audio_as_peer_database db;
static audio_pcm_format format;
static audio_as_peer_selection selected,sentinel;
static void fixture(void)
{
    const audio_as_peer_property p[]={
        {0x0606,0x1078,0x243,types,sizeof(types)},
        {0x0605,0x1016,0x126,sink,sizeof(sink)},
        {0x0606,0x101b,0x224,NULL,0}, /* optional metadata discovery only */
        {0x0606,0x101a,0x222,capability,sizeof(capability)},
        {0x0606,0x101f,0x241,sink_group,sizeof(sink_group)},
        {0x0605,0x1015,0x113,source,sizeof(source)},
        {0x0606,0x1077,0x223,types,sizeof(types)},
        {0x0606,0x1019,0x221,source_group,sizeof(source_group)},
        {0x0606,0x1020,0x242,capability,sizeof(capability)},
        {0x0605,0xaaaa,0x130,NULL,0}};
    memcpy(values,p,sizeof(p));db=(audio_as_peer_database){17,0x100,0x180,0x200,0x280,values,10};
    format=audio_pcm_16k(10000);memset(&selected,0xa5,sizeof(selected));sentinel=selected;
}
static audio_result choose(unsigned directions)
{ return audio_as_peer_select_pcm(&db,17,&format,1,(uint8_t)directions,&selected); }
static void fails(audio_result result)
{ assert(choose(3)==result);assert(!memcmp(&selected,&sentinel,sizeof(selected))); }
static void parsers(void)
{
    audio_as_peer_group g,old;memset(&g,0xa5,sizeof(g));old=g;
    for(size_t i=0;i<sizeof(source_group);++i) {
        assert(audio_as_peer_decode_group(source_group,i,&g)==AUDIO_E_DATA);
        assert(!memcmp(&g,&old,sizeof(g)));
    }
    assert(audio_as_peer_decode_group(source_group,sizeof(source_group),&g)==AUDIO_OK);
    assert(g.id==7 && g.types==0x23 && g.handles[0]==0x222 && g.handles[1]==0x224 && g.handles[5]==0x223);
    uint8_t group[]={0,0x21,1,0,2,0};
    assert(audio_as_peer_decode_group(group,sizeof(group),&g)==AUDIO_OK && !g.id);
    group[4]=1;assert(audio_as_peer_decode_group(group,sizeof(group),&g)==AUDIO_E_DATA);
    group[4]=0;assert(audio_as_peer_decode_group(group,sizeof(group),&g)==AUDIO_E_DATA);
    group[1]=0x80;assert(audio_as_peer_decode_group(group,2,&g)==AUDIO_E_UNSUPPORTED);
    audio_as_peer_ap a,prior;memset(&a,0xa5,sizeof(a));prior=a;
    for(size_t i=0;i<sizeof(source);++i) {
        assert(audio_as_peer_decode_ap(source,i,&a)==AUDIO_E_DATA);
        assert(!memcmp(&a,&prior,sizeof(a)));
    }
    uint8_t ap[]={7,91,6,0,4,4,1,2,3,4};
    assert(audio_as_peer_decode_ap(ap,sizeof(ap),&a)==AUDIO_OK && a.content_length==6);
    ap[5]=3;assert(audio_as_peer_decode_ap(ap,sizeof(ap),&a)==AUDIO_E_DATA);
    ap[4]=7;assert(audio_as_peer_decode_ap(ap,sizeof(ap),&a)==AUDIO_E_UNSUPPORTED);
    ap[0]=0;assert(audio_as_peer_decode_ap(ap,sizeof(ap),&a)==AUDIO_E_DATA);
}
static void selection(void)
{
    fixture();assert(choose(3)==AUDIO_OK);
    assert(selected.generation==17 && selected.directions==3 && selected.stream_type==1);
    assert(selected.transmit.ap==42 && selected.transmit.group==9 && selected.transmit.ap_handle==0x126);
    assert(selected.receive.ap==91 && selected.receive.group==7 && selected.receive.capability_handle==0x222);
    fixture();assert(choose(1)==AUDIO_OK && !selected.receive.ap && selected.transmit.ap==42);
    fixture();assert(choose(2)==AUDIO_OK && !selected.transmit.ap && selected.receive.ap==91);
    /* A peer may implement ONLY the complementary role; no dummy local mirror. */
    fixture();values[5]=values[9];db.count=5; /* sink, sink group/cap/types plus optional */
    values[2]=values[4];values[3]=values[8];db.count=4;
    assert(choose(1)==AUDIO_OK);memset(&selected,0xa5,sizeof(selected));fails(AUDIO_E_UNSUPPORTED);
    fixture();
    for(size_t i=0;i<db.count/2;++i) {
        audio_as_peer_property p=values[i];values[i]=values[db.count-1-i];values[db.count-1-i]=p;
    }
    assert(choose(3)==AUDIO_OK && selected.transmit.ap==42 && selected.receive.ap==91);
    fixture();static const uint8_t smaller[]={9,3,0,0};
    values[10]=(audio_as_peer_property){0x0605,0x1016,0x140,smaller,sizeof(smaller)};db.count=11;
    assert(choose(3)==AUDIO_OK && selected.transmit.ap==3);
}
static void rejection(void)
{
    fixture();db.generation=18;fails(AUDIO_E_STALE);
    fixture();db.count=33;fails(AUDIO_E_QUEUE_FULL);
    fixture();values[0].length=129;fails(AUDIO_E_QUEUE_FULL);
    fixture();values[0].handle=values[1].handle;fails(AUDIO_E_DATA);
    fixture();values[0].service=0x0605;fails(AUDIO_E_DATA);
    fixture();values[1].handle=db.control_first;fails(AUDIO_E_DATA);
    fixture();values[3].uuid=0x1020;fails(AUDIO_E_DATA); /* wrong direction reference */
    fixture();values[2].handle=0x225;fails(AUDIO_E_DATA); /* missing optional reference */
    fixture();static const uint8_t duplicate_ap[]={9,91,0,0};
    values[1].value=duplicate_ap;fails(AUDIO_E_DATA); /* global source/sink AP identity */
    fixture();values[10]=values[7];values[10].handle=0x250;db.count=11;fails(AUDIO_E_DATA);
    fixture();static const uint8_t orphan[]={8,91,0,0};values[5].value=orphan;fails(AUDIO_E_DATA);
    fixture();static const uint8_t reserved[]={0,0,0,0x80};values[0].value=reserved;fails(AUDIO_E_DATA);
    fixture();values[0].length=3;fails(AUDIO_E_DATA);
    fixture();static const uint8_t unavailable[]={2,0,0,0};values[0].value=unavailable;fails(AUDIO_E_UNSUPPORTED);
    fixture();uint8_t cap[sizeof(capability)];memcpy(cap,capability,sizeof(cap));
    cap[15]=0x3f;cap[16]=1;values[8].value=cap;fails(AUDIO_E_UNSUPPORTED); /* max319 */
    fixture();memcpy(cap,capability,sizeof(cap));cap[12]=0xff;values[8].value=cap;fails(AUDIO_E_DATA);
    fixture();values[8].length=sizeof(capability)-1;fails(AUDIO_E_DATA);
    fixture();values[8].value=NULL;values[8].length=0;fails(AUDIO_E_DATA);
    fixture();static const uint8_t busy[]={9,42,6,0,4,4,1,2,3,4};
    values[1].value=busy;values[1].length=sizeof(busy);fails(AUDIO_E_BUSY);
    fixture();db.capability_first=0x170;fails(AUDIO_E_DATA);
    fixture();assert(audio_as_peer_select_pcm(&db,17,&format,3,3,&selected)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&selected,&sentinel,sizeof(selected)));
    /* Truncation never produces a selected endpoint, including a truncated
     * unknown-codec prefix; do not infer whole-database completeness here. */
    for(size_t n=0;n<sizeof(capability);++n) {
        fixture();values[8].length=n;assert(choose(3)!=AUDIO_OK);
        assert(!memcmp(&selected,&sentinel,sizeof(selected)));
    }
}
static void readback(void)
{
    /* Literal table2 configuration, not generated by the reader under test. */
    uint8_t value[]={7,91,70,0,
        1,36,0,0,0,0,0,30,1,1,2,2,1,1,3,9,1,0,0,0,0,0,0,0,0,4,1,1,5,1,1,6,2,0x40,1,7,1,0,
        2,15,0,2,1,1,0,0x10,0x27,0,0x40,1,0,20,0,60,0,
        3,13,1,4,1,0,0,0,2,1,1,3,2,1,9};
    audio_pcm_format f=audio_pcm_16k(10000);
    const audio_as_peer_endpoint ep={.ap=91,.group=7};
    const audio_as_sle_qos q={.interval_us=10000,.maximum_sdu=320,.transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1};
    assert(sizeof(value)==74 && audio_as_peer_check_ap(value,sizeof(value),&ep,&f,&q,9,1)==AUDIO_OK);
    uint8_t ordered[74];memcpy(ordered,value,4);
    memcpy(ordered+4,value+59,15);memcpy(ordered+19,value+42,17);memcpy(ordered+36,value+4,38);
    /* Both AP-item and metadata TLV order may change. */
    const uint8_t metadata[]={3,13,3,2,1,9,2,1,1,1,4,1,0,0,0};memcpy(ordered+4,metadata,sizeof(metadata));
    assert(audio_as_peer_check_ap(ordered,sizeof(ordered),&ep,&f,&q,9,1)==AUDIO_OK);
    for(size_t n=0;n<sizeof(value);++n)assert(audio_as_peer_check_ap(value,n,&ep,&f,&q,9,1)!=AUDIO_OK);
    value[73]=8;assert(audio_as_peer_check_ap(value,sizeof(value),&ep,&f,&q,9,1)==AUDIO_E_DATA);value[73]=9;
    value[1]=42;assert(audio_as_peer_check_ap(value,sizeof(value),&ep,&f,&q,9,1)==AUDIO_E_DATA);value[1]=91;
    value[0]=9;assert(audio_as_peer_check_ap(value,sizeof(value),&ep,&f,&q,9,1)==AUDIO_E_DATA);value[0]=7;
    value[4]=2;assert(audio_as_peer_check_ap(value,sizeof(value),&ep,&f,&q,9,1)==AUDIO_E_DATA);value[4]=1;
    assert(audio_as_peer_check_ap(value,sizeof(value),&ep,&f,&q,9,0)==AUDIO_E_DATA);
    assert(audio_as_peer_check_ap(source,sizeof(source),&ep,&f,&q,9,0)==AUDIO_OK);
    assert(audio_as_peer_check_ap(source,sizeof(source),&ep,&f,&q,9,1)==AUDIO_E_DATA);
    assert(audio_as_peer_check_ap(value,129,&ep,&f,&q,9,1)==AUDIO_E_QUEUE_FULL);
}
int main(void)
{ parsers();selection();rejection();readback();puts("remote AP/group/PCM intersection and semantic readback: host only");return 0; }
