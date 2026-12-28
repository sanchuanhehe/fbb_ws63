/* Real codec/reassembly/core/sink C; clocks, Controller identity and transport
 * are host fixtures. NEVER evidence that WS63 silicon inserts/strips a head. */
#define main legacy_audio_tests
#include "test_audio.c"
#undef main
#include "audio_iob_frame.h"
#include "audio_iob_plan.h"
#include "ws63_audio_periodic.h"
#include <stdlib.h>

static uint8_t data[4095],body[2050],before[2050];
static audio_periodic_rx receiver,saved;
static fixture endpoint;
static uint64_t now;
static uint64_t slow_step;
static unsigned reads,calls,valid,lost,invalid,role;
static audio_rx_info last_info;
static unsigned local_pipeline;
static uint8_t last_bytes[AUDIO_MAX_SDU];
static audio_result task_clock(void *u,uint64_t *value)
{ (void)u;++reads;*value=now;return AUDIO_OK; }
static void assembled(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *i)
{
    (void)u;assert(h.id==2 && receiver.busy);++calls;last_info=*i;
    if(i->status==AUDIO_RX_VALID){++valid;if(i->length)memcpy(last_bytes,p,i->length);}
    else if(i->status==AUDIO_RX_LOST)++lost;else ++invalid;
    assert(audio_periodic_push_framed(&receiver,h.generation,0,0,body,3,100,200,NULL)==AUDIO_E_CONTEXT);
    now+=slow_step;
}
static size_t pack(unsigned segment,unsigned ordinal,unsigned length,const uint8_t *bytes)
{
    audio_iob_periodic_frame f={.data=bytes,.length=(uint16_t)length,
        .segment=(uint8_t)segment,.sdu_in_group=(uint8_t)ordinal};
    size_t n=0;assert(audio_iob_periodic_frame_encode(&f,body,sizeof(body),&n)==AUDIO_OK);return n;
}
static void reject_decode(size_t n,audio_result expected)
{
    audio_iob_periodic_frame view,canary;memset(&canary,0x5a,sizeof(canary));view=canary;
    assert(audio_iob_periodic_frame_decode(body,n,&view)==expected && !memcmp(&view,&canary,sizeof(view)));
}
static void codec(void)
{
    for(unsigned i=0;i<sizeof(data);i++)data[i]=(uint8_t)(i*37u+11u);
    /* Independent standard bytes, not merely encoder/decoder round trips. */
    size_t n=pack(AUDIO_IOB_SEG_COMPLETE,0,320,data);
    assert(n==323 && body[0]==0 && body[1]==0x0a && body[2]==0 && !memcmp(body+3,data,320));
    n=pack(AUDIO_IOB_SEG_LAST,31,2047,data);
    assert(n==2050 && body[0]==0xfe && body[1]==0x3f && body[2]==31);
    for(unsigned length=0;length<=2047;length++)for(unsigned seg=0;seg<4;seg++)for(unsigned sdu=0;sdu<32;sdu++) {
        n=pack(seg,sdu,length,length?data:NULL);
        assert(body[0]==(uint8_t)((length%32u)*8u+seg*2u) && body[1]==length/32u && body[2]==sdu);
        audio_iob_periodic_frame f;
        assert(audio_iob_periodic_frame_decode(body,n,&f)==AUDIO_OK && f.length==length &&
            f.segment==seg && f.sdu_in_group==sdu && f.data==body+3 && !memcmp(f.data,data,length));
    }
    n=pack(0,0,320,data);memcpy(before,body,sizeof(body));
    for(size_t size=0;size<n;size++)reject_decode(size,AUDIO_E_DATA);
    reject_decode(n+1,AUDIO_E_DATA);reject_decode(SIZE_MAX,AUDIO_E_DATA);
    body[0]|=1;body[2]=0xc0;reject_decode(n,AUDIO_E_UNSUPPORTED);body[0]&=0xfe;body[2]=0;
    body[1]|=0x40;reject_decode(n,AUDIO_E_DATA);body[1]&=0x3f;
    body[2]=0x20;reject_decode(n,AUDIO_E_UNSUPPORTED);
    body[2]=0x40;reject_decode(n,AUDIO_E_DATA);body[2]=0;
    assert(audio_iob_periodic_frame_decode(body,n,(audio_iob_periodic_frame *)(void *)body)==AUDIO_E_ARGUMENT);
    audio_iob_periodic_frame f={data,320,0,0};size_t written=77;
    for(size_t capacity=0;capacity<n;capacity++) {
        assert(audio_iob_periodic_frame_encode(&f,body,capacity,&written)==AUDIO_E_RESOURCE && written==77);
        assert(!memcmp(body,before,sizeof(body)));
    }
    for(unsigned mode=0;mode<4;mode++) {
        f=(audio_iob_periodic_frame){data,320,0,0};
        if(mode==0)f.segment=4;
        if(mode==1)f.sdu_in_group=32;
        if(mode==2)f.length=2048;
        if(mode==3)f.data=NULL;
        assert(audio_iob_periodic_frame_encode(&f,body,sizeof(body),&written)==AUDIO_E_ARGUMENT && written==77);
        assert(!memcmp(body,before,sizeof(body)));
    }
    f=(audio_iob_periodic_frame){body+2,320,0,0};
    assert(audio_iob_periodic_frame_encode(&f,body,sizeof(body),&written)==AUDIO_E_ARGUMENT && written==77);
    f=(audio_iob_periodic_frame){data,320,0,0};
    assert(audio_iob_periodic_frame_encode(&f,body,sizeof(body),(size_t *)(void *)(body+8))==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_encode(&f,(uint8_t *)(void *)&f,323,&written)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_encode(&f,(uint8_t *)(UINTPTR_MAX-1u),323,&written)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_decode((const uint8_t *)(UINTPTR_MAX-1u),3,&f)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_encode(NULL,body,sizeof(body),&written)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_encode(&f,NULL,sizeof(body),&written)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_decode(NULL,n,&f)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_frame_decode(body,n,NULL)==AUDIO_E_ARGUMENT);
    assert(!memcmp(body,before,sizeof(body)));
    puts("262144 actual C field combinations; exact bytes, bounds, reserved/mode/bit5 and transactional aliases PASS");
}
static void open_assembly(uint16_t maximum,uint16_t fragment,uint32_t generation)
{
    memset(&receiver,0,sizeof(receiver));now=1;slow_step=0;reads=calls=valid=lost=invalid=0;
    audio_callbacks cb={.receive=assembled};
    assert(audio_periodic_init_timed(&receiver,(audio_stream_handle){generation,2},maximum,fragment,&cb,task_clock,NULL)==AUDIO_OK);
}
static audio_result push(uint64_t counter,unsigned ordinal,unsigned segment,unsigned length,
    const uint8_t *bytes,uint64_t due)
{
    size_t n=pack(segment,ordinal,length,bytes);
    return audio_periodic_push_framed(&receiver,receiver.stream.generation,counter,(uint8_t)ordinal,body,n,due,due+2000,NULL);
}
static void assembly(void)
{
    memset(data,0x63,sizeof(data));open_assembly(320,160,7);
    /* Last first, then first; data are copied before the input is recycled. */
    assert(push(1,0,AUDIO_IOB_SEG_LAST,160,data+160,10000)==AUDIO_OK);
    assert(push(1,0,AUDIO_IOB_SEG_LAST,160,data+160,10000)==AUDIO_E_STALE);
    assert(push(0,0,AUDIO_IOB_SEG_FIRST,160,data,10000)==AUDIO_OK);
    memset(body,0xa5,sizeof(body));now=10000;
    assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && calls==valid && valid==1 &&
        last_info.length==320 && !memcmp(last_bytes,data,320));
    now=10001;assert(push(2,0,AUDIO_IOB_SEG_FIRST,160,data,20000)==AUDIO_OK);
    saved=receiver;unsigned previous=reads;
    size_t n=pack(AUDIO_IOB_SEG_LAST,1,160,data+160);
    assert(audio_periodic_push_framed(&receiver,7,3,0,body,n,20000,22000,NULL)==AUDIO_E_DATA);
    assert(!memcmp(&receiver,&saved,sizeof(receiver)) && reads==previous);
    n=pack(AUDIO_IOB_SEG_MIDDLE,0,160,data+160);
    assert(audio_periodic_push_framed(&receiver,7,3,0,body,n,20000,22000,NULL)==AUDIO_E_DATA);
    assert(!memcmp(&receiver,&saved,sizeof(receiver)) && reads==previous);
    now=20000;assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && lost==1 && valid==1);
    now=20001;assert(push(4,0,AUDIO_IOB_SEG_FIRST,160,data,30000)==AUDIO_OK);
    data[0]^=1;assert(push(4,0,AUDIO_IOB_SEG_FIRST,160,data,30000)==AUDIO_E_DATA);data[0]^=1;
    assert(push(5,0,AUDIO_IOB_SEG_LAST,160,data+160,30000)==AUDIO_E_DATA);
    now=30000;assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && invalid==1);
    now=30001;assert(push(6,0,AUDIO_IOB_SEG_FIRST,160,data,40000)==AUDIO_OK);
    assert(audio_periodic_stop(&receiver)==AUDIO_OK && !receiver.stats.used && receiver.stats.cancelled==1);
    open_assembly(320,320,8);saved=receiver;n=pack(0,0,320,data);previous=reads;
    assert(audio_periodic_push_framed(&receiver,7,0,0,body,n,10000,12000,NULL)==AUDIO_E_STALE);
    assert(!memcmp(&receiver,&saved,sizeof(receiver)) && reads==previous);
    assert(audio_periodic_push_framed(&receiver,8,0,0,(const uint8_t *)&receiver,3,10000,12000,NULL)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&receiver,&saved,sizeof(receiver)));
    assert(audio_periodic_push_framed(&receiver,8,0,0,body,n,10000,12000,
        (const audio_delivery_projection *)(const void *)&receiver)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&receiver,&saved,sizeof(receiver)));
    /* The new body entry preserves the existing r1 admission boundary. */
    now=100;assert(push(65535,0,0,320,data,101)==AUDIO_OK);
    now=101;assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && last_info.sequence==65535);
    now=102;assert(push(65536,0,0,320,data,102)==AUDIO_E_TIMEOUT);
    assert(push(65536,0,0,320,data,103)==AUDIO_OK);now=103;
    assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && last_info.sequence==0);
    assert(audio_periodic_stop(&receiver)==AUDIO_OK);
    open_assembly(320,320,9);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)assert(push(i,i%2u,0,320,data,100000u+i*10000u)==AUDIO_OK);
    assert(push(AUDIO_RX_SLOTS,0,0,320,data,300000)==AUDIO_E_QUEUE_FULL && receiver.stats.overflow==1);
    assert(audio_periodic_stop(&receiver)==AUDIO_OK && receiver.stats.cancelled==AUDIO_RX_SLOTS && !calls);
    open_assembly(320,320,10);
    assert(push(0,0,0,320,data,10000)==AUDIO_OK && push(1,1,0,320,data,20000)==AUDIO_OK);
    slow_step=15000;now=10000;
    assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && valid==1 && lost==1 &&
        receiver.causes.dispatch_late==1 && !receiver.stats.used);
    assert(audio_periodic_stop(&receiver)==AUDIO_OK);
    open_assembly(640,240,11);
    assert(push(1,3,AUDIO_IOB_SEG_MIDDLE,240,data+240,10000)==AUDIO_OK);
    assert(push(2,3,AUDIO_IOB_SEG_LAST,160,data+480,10000)==AUDIO_OK);
    assert(push(0,3,AUDIO_IOB_SEG_FIRST,240,data,10000)==AUDIO_OK);
    now=10000;assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && valid==1 &&
        last_info.length==640 && !memcmp(last_bytes,data,640));
    assert(audio_periodic_stop(&receiver)==AUDIO_OK);
    puts("actual standard body -> existing periodic slots: reorder/duplicate/conflict/missing/generation/wrap/r1/stop PASS");
}
static uint8_t pattern(uint16_t seq,unsigned i)
{ return (uint8_t)((uint32_t)seq*19u+i*37u+role*91u); }
static void app_receive(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    assert(info->length==320);
    for(unsigned i=0;i<320;i++)assert(p[i]==pattern(info->sequence,i));
    received(u,h,p,info);
}
static void app_consume(void *u,const uint8_t *p,uint16_t n,uint16_t seq,uint64_t due,int missing)
{
    assert(n==320 && !missing);
    for(unsigned i=0;i<320;i++)assert(p[i]==pattern(seq,i));
    consumed(u,p,n,seq,due,missing);
}
static audio_result endpoint_clock(void *u,uint64_t *value)
{ *value=((fixture *)u)->time;return AUDIO_OK; }
static void transfer(void *u,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    fixture *f=u;assert(!f->irq && !f->locked && receiver.busy && h.generation==rx_handle(f).generation);
    assert(info->status==AUDIO_RX_VALID && info->length==320);
    if(local_pipeline)assert(!info->delivery.version && !info->reference_us);
    assert(audio_backend_receive(&f->core,h,p,info)==AUDIO_OK);
}
static void pipeline(unsigned local)
{
    local_pipeline=local;
    for(role=0;role<2;role++) {
        fixture *f=&endpoint;init(f,2);if(!local)f->core.backend.capabilities|=AUDIO_BACKEND_RECEIVE_BUDGET_EXPERIMENT;
        f->core.callbacks.receive=app_receive;f->core.callbacks.consume=app_consume;
        start(f,10000);audio_stream_handle h=rx_handle(f);
        memset(&receiver,0,sizeof(receiver));audio_callbacks cb={.receive=transfer,.user=f};
        assert((local?audio_periodic_init(&receiver,h,320,160,&cb):
            audio_periodic_init_budgeted(&receiver,h,320,160,&cb,endpoint_clock,f,60000))==AUDIO_OK);
        audio_iob_wire w={.group_interval=160,.instant=100,.first_sdu=320,.first_pdu=160,
            .first_period_us=10000,.first_flush=1,.first_new_packets=4};
        const audio_iob_periodic_geometry geometry={320,160};
        uint64_t origin=f->time;
        for(unsigned frame=0;frame<8;frame++) {
            uint64_t seq=65534u+frame;f->time=origin+frame*10000u;
            for(unsigned i=0;i<320;i++)data[i]=pattern((uint16_t)seq,i);
            uint64_t due=f->time+10000u;
            const audio_delivery_projection projection={.earliest_us=due,.latest_us=due,
                .protocol_tick=(uint32_t)(100+frame*80),.protocol_fine_us=0,.mapping_sequence=1,
                .schedule_epoch=1,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
            for(unsigned fragment=0;fragment<2;fragment++) {
                uint64_t counter=seq*2u+fragment,base=counter-counter%4u+(local?94u:0u);
                audio_iob_periodic_identity identity;
                assert(audio_iob_periodic_identify_at(&w,1,local?94u:0u,32767,base,(uint8_t)(counter%4u),&identity)==AUDIO_OK);
                assert(identity.sdu==seq && identity.group==seq/2u && identity.fragment==fragment &&
                    identity.delivery.coarse==projection.protocol_tick);
                size_t n=0;
                assert(audio_iob_periodic_sdu_encode(&geometry,identity.sdu_in_group,fragment,
                    data,320,body,sizeof(body),&n)==AUDIO_OK && n==163);
                assert((local?audio_periodic_push_identified_local(&receiver,h.generation,&identity,body,n,f->time,due+2000u):
                    audio_periodic_push_framed(&receiver,h.generation,identity.counter,
                    identity.sdu_in_group,body,n,due,due+2000u,&projection))==AUDIO_OK);
                memset(body,0xa5,n);
            }
            assert(!f->received || f->received==frame); /* never from push/ISR */
            f->time=due;assert((local?audio_periodic_poll(&receiver,f->time):audio_periodic_poll_timed(&receiver))==AUDIO_OK &&
                audio_poll(&f->core)==AUDIO_OK && f->received==frame+1u);
        }
        while(f->consumed<8) { f->time=f->core.next_playout;assert(audio_poll(&f->core)==AUDIO_OK); }
        assert(!f->zeros && !f->core.stats.rx_used && !receiver.stats.used && f->core.stats.credits==2);
        uint32_t old=h.generation;assert(audio_periodic_stop(&receiver)==AUDIO_OK);
        op(f,AUDIO_STOP,NULL);op(f,AUDIO_START,NULL);h=rx_handle(f);assert(h.generation!=old);
        memset(&receiver,0,sizeof(receiver));assert((local?audio_periodic_init(&receiver,h,320,160,&cb):
            audio_periodic_init_budgeted(&receiver,h,320,160,&cb,endpoint_clock,f,60000))==AUDIO_OK);
        size_t n=pack(AUDIO_IOB_SEG_FIRST,0,160,data);
        audio_iob_periodic_identity id={.pdus_per_sdu=2,.sdus_per_group=1};
        assert((local?audio_periodic_push_identified_local(&receiver,old,&id,body,n,f->time,f->time+12000):
            audio_periodic_push_framed(&receiver,old,0,0,body,n,f->time+10000,f->time+12000,NULL))==AUDIO_E_STALE);
        assert(audio_periodic_stop(&receiver)==AUDIO_OK);op(f,AUDIO_STOP,NULL);op(f,AUDIO_RELEASE,NULL);
        assert(!f->core.stats.tx_used && !f->core.stats.rx_used && f->core.stats.credits==2);
    }
    puts("actual encode -> strip/identity -> existing reassembly -> formal core callback -> absolute digital sink PASS; transport/clock/backend remain fixtures, NOT WS63 air validation");
}
static void local_admission(void)
{
    memset(&receiver,0,sizeof(receiver));reads=calls=valid=lost=invalid=0;slow_step=0;now=100;
    const audio_callbacks cb={.receive=assembled};
    assert(audio_periodic_init(&receiver,(audio_stream_handle){7,2},320,160,&cb)==AUDIO_OK);
    const audio_iob_wire w={.instant=1000,.group_interval=80,.first_sdu=320,.first_pdu=160,
        .first_period_us=10000,.first_new_packets=2,.first_flush=1};
    audio_iob_periodic_identity id[2];
    for(unsigned n=0;n<2;n++)assert(audio_iob_periodic_identify_at(&w,1,94,0,104,(uint8_t)n,&id[n])==AUDIO_OK && id[n].sdu==5);
    memset(data,0x63,320);size_t n=pack(AUDIO_IOB_SEG_LAST,0,160,data+160);saved=receiver;
    assert(audio_periodic_push_identified(&receiver,7,&id[1],body,n,1000,2000,NULL)==AUDIO_E_STATE && !memcmp(&saved,&receiver,sizeof(saved)));
    audio_iob_periodic_identity bad=id[1];bad.sdu++;
    assert(audio_periodic_push_identified_local(&receiver,7,&bad,body,n,100,200)==AUDIO_E_DATA && !memcmp(&saved,&receiver,sizeof(saved)));
    body[2]=1;assert(audio_periodic_push_identified_local(&receiver,7,&id[1],body,n,100,200)==AUDIO_E_DATA && !memcmp(&saved,&receiver,sizeof(saved)));body[2]=0;
    assert(audio_periodic_push_identified_local(&receiver,6,&id[1],body,n,100,200)==AUDIO_E_STALE && !memcmp(&saved,&receiver,sizeof(saved)));
    assert(audio_periodic_push_identified_local(&receiver,7,(const audio_iob_periodic_identity *)(void *)&receiver,body,n,100,200)==AUDIO_E_ARGUMENT);
    assert(audio_periodic_push_identified_local(&receiver,7,&id[1],(const uint8_t *)&receiver,n,100,200)==AUDIO_E_ARGUMENT);
    assert(audio_periodic_push_identified_local(&receiver,7,&id[1],body,n,100,100)==AUDIO_E_TIMEOUT && !receiver.stats.used);
    assert(audio_periodic_push_identified_local(&receiver,7,&id[1],body,n,100,200)==AUDIO_OK && !calls && !reads);
    memset(body,0xa5,n);n=pack(AUDIO_IOB_SEG_LAST,0,160,data+160);
    assert(audio_periodic_push_identified_local(&receiver,7,&id[1],body,n,101,200)==AUDIO_E_STALE && receiver.stats.duplicates==1);
    n=pack(AUDIO_IOB_SEG_FIRST,0,160,data);
    assert(audio_periodic_push_identified_local(&receiver,7,&id[0],body,n,101,200)==AUDIO_OK && calls==1 && valid==1 && !reads);
    assert(last_info.sequence==5 && last_info.length==320 && !last_info.delivery.version && !last_info.reference_us && !memcmp(last_bytes,data,320));
    /* No fake r1 on the local path; incomplete expiry remains the original
     * local LOST semantics, and STOP still cancels only held partial copies. */
    for(unsigned part=0;part<2;part++)assert(audio_iob_periodic_identify_at(&w,1,94,0,106,(uint8_t)part,&id[part])==AUDIO_OK);
    assert(audio_periodic_push_identified_local(&receiver,7,&id[0],body,n,150,200)==AUDIO_OK);
    assert(audio_periodic_poll(&receiver,200)==AUDIO_OK && lost==1 && !receiver.stats.used && last_info.sequence==6);
    assert(audio_periodic_stop(&receiver)==AUDIO_OK);
    open_assembly(320,160,8);saved=receiver;
    assert(audio_periodic_push_identified_local(&receiver,8,&id[0],body,n,100,200)==AUDIO_E_STATE && !memcmp(&saved,&receiver,sizeof(saved)));
    assert(audio_periodic_stop(&receiver)==AUDIO_OK);
    puts("local BODY identity/origin normalization, immediate callback ownership, expiry and strict timed/local separation PASS; no r1/capability proof");
}
static void whole_sdu(void)
{
    unsigned sdus=0,pdus=0;
    const audio_iob_periodic_geometry profiles[]={{320,320},{320,160},{640,240},{15,1},
#ifdef WS63_AUDIO_PCM_1440_POOL
        {1440,512},
#endif
    };
    for(unsigned p=0;p<sizeof(profiles)/sizeof(profiles[0]);p++) {
        const audio_iob_periodic_geometry *g=&profiles[p];audio_iob_periodic_shape first;
        assert(audio_iob_periodic_shape_get(g,0,&first)==AUDIO_OK);
        for(unsigned actual=0;actual<=g->max_sdu_bytes;actual++) {
            for(unsigned i=0;i<actual;i++)data[i]=(uint8_t)(i*37u+actual);
            open_assembly(g->max_sdu_bytes,g->max_fragment_data_bytes,7);
            assert(receiver.fragments==first.fragments);
            /* Each iteration starts from a COMPLETE SDU; no manually sliced
             * fixture source, cursor, or inferred header enters the sender. */
            for(unsigned reverse=first.fragments;reverse;reverse--) {
                unsigned index=reverse-1u;audio_iob_periodic_shape shape;
                assert(audio_iob_periodic_shape_get(g,index,&shape)==AUDIO_OK);
                size_t n=0;
                assert(audio_iob_periodic_sdu_encode(g,13,index,actual?data:NULL,actual,
                    body,sizeof(body),&n)==AUDIO_OK && n<=shape.body_capacity);
                audio_iob_periodic_frame view;
                assert(audio_iob_periodic_frame_decode(body,n,&view)==AUDIO_OK && view.segment==shape.segment);
                unsigned amount=actual>shape.data_offset?actual-shape.data_offset:0;
                if(amount>shape.data_capacity)amount=shape.data_capacity;
                assert(view.length==amount && view.sdu_in_group==13 && n==amount+3u);
                if(amount)assert(!memcmp(view.data,data+shape.data_offset,amount));
                uint64_t counter=17u*first.fragments+index;
                assert(audio_periodic_push_framed(&receiver,7,counter,13,body,n,10000,12000,NULL)==AUDIO_OK);
                ++pdus;
                memset(body,0xa5,n);
            }
            assert(!calls && receiver.stats.used==1);now=10000;
            assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && valid==1 && calls==1 &&
                !lost && !invalid && last_info.sequence==17 && last_info.length==actual &&
                !memcmp(last_bytes,data,actual) && !receiver.stats.used);
            assert(audio_periodic_stop(&receiver)==AUDIO_OK);
            ++sdus;
        }
    }
    audio_iob_periodic_geometry g={640,240};audio_iob_periodic_shape shape,canary;
    const uint16_t varying[]={0,1,239,240,241,480,639,640};
    open_assembly(640,240,7);
    for(unsigned sdu=0;sdu<sizeof(varying)/sizeof(varying[0]);sdu++) {
        for(unsigned i=0;i<varying[sdu];i++)data[i]=(uint8_t)(sdu*19u+i);
        uint64_t due=10000u+(uint64_t)sdu*10000u;
        for(unsigned fragment=0;fragment<3;fragment++) {
            size_t n=0;assert(audio_iob_periodic_sdu_encode(&g,(uint8_t)(sdu%2u),fragment,
                data,varying[sdu],body,sizeof(body),&n)==AUDIO_OK);
            assert(audio_periodic_push_framed(&receiver,7,sdu*3u+fragment,(uint8_t)(sdu%2u),
                body,n,due,due+2000u,NULL)==AUDIO_OK);++pdus;
        }
        now=due;assert(audio_periodic_poll_timed(&receiver)==AUDIO_OK && valid==sdu+1u &&
            last_info.sequence==sdu && last_info.length==varying[sdu] && !receiver.stats.used);
        if(varying[sdu])assert(!memcmp(last_bytes,data,varying[sdu]));
        ++sdus;
    }
    assert(audio_periodic_stop(&receiver)==AUDIO_OK);
    memset(&canary,0x5a,sizeof(canary));size_t written=777;memset(body,0xa5,sizeof(body));
    memcpy(before,body,sizeof(body));
    for(unsigned mode=0;mode<6;mode++) {
        audio_iob_periodic_geometry bad=g;unsigned index=0;audio_result expected=AUDIO_E_ARGUMENT;
        if(mode==0)bad.max_sdu_bytes=0;
        if(mode==1)bad.max_sdu_bytes=4096;
        if(mode==2)bad.max_fragment_data_bytes=0;
        if(mode==3)bad.max_fragment_data_bytes=2048;
        if(mode==4)index=3;
        if(mode==5){bad.max_fragment_data_bytes=1;expected=AUDIO_E_UNSUPPORTED;}
        shape=canary;assert(audio_iob_periodic_shape_get(&bad,index,&shape)==expected && !memcmp(&shape,&canary,sizeof(shape)));
        assert(audio_iob_periodic_sdu_encode(&bad,0,index,data,640,body,sizeof(body),&written)==expected);
        assert(written==777 && !memcmp(body,before,sizeof(body)));
    }
    assert(audio_iob_periodic_sdu_encode(&g,32,0,data,640,body,sizeof(body),&written)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_sdu_encode(&g,0,0,data,641,body,sizeof(body),&written)==AUDIO_E_ARGUMENT);
    /* Destination overlaps ONLY an unselected tail, not this PDU's source.
     * Reject the complete SDU alias before encoding even its3B head. */
    memset(data,0x63,640);uint8_t source_before[640];memcpy(source_before,data,640);
    assert(audio_iob_periodic_sdu_encode(&g,0,0,data,640,data+400,243,&written)==AUDIO_E_ARGUMENT);
    assert(!memcmp(data,source_before,640) && written==777);
    assert(audio_iob_periodic_sdu_encode(&g,0,0,data,640,body,sizeof(body),(size_t *)(void *)(data+400))==AUDIO_E_ARGUMENT);
    assert(!memcmp(data,source_before,640) && !memcmp(body,before,sizeof(body)));
    assert(audio_iob_periodic_sdu_encode(&g,0,0,data,640,(uint8_t *)(void *)&g,243,&written)==AUDIO_E_ARGUMENT);
    assert(g.max_sdu_bytes==640 && g.max_fragment_data_bytes==240);
    open_assembly(320,320,8);receiver.fragments=0;
    size_t n=pack(0,0,320,data);saved=receiver;unsigned previous=reads;
    assert(audio_periodic_push_framed(&receiver,8,0,0,body,n,10000,12000,NULL)==AUDIO_E_STATE);
    assert(!memcmp(&saved,&receiver,sizeof(receiver)) && reads==previous);
    printf("SDU_FRAGMENT_CASES sdus=%u pdus=%u variable_stream=8 whole_source_alias_rejected=1\n",sdus,pdus);
    puts("complete SDU -> shared shape -> standard bodies -> existing reassembly: all0..max lengths, reverse order, empty padding,15-fragment ceiling and whole-source aliases PASS");
}
static void borrowed_views(void)
{
    const audio_iob_periodic_geometry g={640,240};audio_iob_periodic_view v,canary;
    memset(data,0x63,sizeof(data));memcpy(before,data,sizeof(before));
    for(unsigned length=0;length<=640;length++)for(unsigned n=0;n<3;n++) {
        assert(audio_iob_periodic_sdu_view(&g,13,n,length?data:NULL,length,&v)==AUDIO_OK);
        unsigned start=n*240u,amount=length>start?length-start:0;if(amount>240)amount=240;
        unsigned capacity=n==2?160u:240u,segment=n==0?2u:n==1?4u:6u;
        assert(v.fragments==3 && v.data==(amount?data+start:NULL) && v.length==amount && v.data_capacity==capacity &&
            v.head[0]==(uint8_t)((amount%32u)*8u+segment) && v.head[1]==amount/32u && v.head[2]==13);
    }
    assert(!memcmp(data,before,sizeof(before)));memset(&canary,0xa5,sizeof(canary));v=canary;
    assert(audio_iob_periodic_sdu_view_bounded(&g,13,0,data,640,2,&v)==AUDIO_E_UNSUPPORTED &&
        !memcmp(&v,&canary,sizeof(v)));
    assert(audio_iob_periodic_sdu_view_bounded(&g,13,0,data,640,0,&v)==AUDIO_E_ARGUMENT &&
        !memcmp(&v,&canary,sizeof(v)));
    const audio_iob_periodic_geometry one={320,320},two={640,320};
    assert(audio_iob_periodic_sdu_view_bounded(&one,0,0,data,320,1,&v)==AUDIO_OK &&
        v.fragments==1 && v.data==data && v.data_capacity==320 && v.length==320 &&
        v.head[0]==0 && v.head[1]==10 && v.head[2]==0);
    assert(audio_iob_periodic_sdu_view_bounded(&two,0,1,NULL,0,2,&v)==AUDIO_OK &&
        v.fragments==2 && !v.data && v.data_capacity==320 && !v.length &&
        v.head[0]==6 && v.head[1]==0 && v.head[2]==0);
    v=canary;
    assert(audio_iob_periodic_sdu_view(&g,32,0,data,640,&v)==AUDIO_E_ARGUMENT && !memcmp(&v,&canary,sizeof(v)));
    assert(audio_iob_periodic_sdu_view(&g,0,3,data,640,&v)==AUDIO_E_ARGUMENT && !memcmp(&v,&canary,sizeof(v)));
    assert(audio_iob_periodic_sdu_view(&g,0,0,data,641,&v)==AUDIO_E_ARGUMENT && !memcmp(&v,&canary,sizeof(v)));
    assert(audio_iob_periodic_sdu_view(&g,0,0,data,640,(void *)(data+504))==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_sdu_view(&g,0,0,data,640,(void *)&g)==AUDIO_E_ARGUMENT);
    assert(audio_iob_periodic_sdu_view(&g,0,0,data,640,(void *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
    assert(!memcmp(data,before,sizeof(before)));
}
static void layout_lengths(void)
{
    const uint16_t sdus[]={1,160,320,640,1440,4095};
    const uint16_t pdus[]={3,4,6,7,8,160,163,166,167,320,326,327,647,1447,2043,2047};
    audio_iob_periodic_extent canary,out;memset(&canary,0xa5,sizeof(canary));
    for(unsigned link=0;link<2;link++)for(unsigned type=0;type<2;type++)for(unsigned secure=0;secure<2;secure++)
     for(unsigned s=0;s<sizeof(sdus)/sizeof(sdus[0]);s++)for(unsigned p=0;p<sizeof(pdus)/sizeof(pdus[0]);p++) {
        audio_iob_periodic_layout layout={1,(uint8_t)link,(uint8_t)type,(uint8_t)(secure?4:0)};
        unsigned outer=link*2u+type*2u,head_bytes=outer+3u;out=canary;
        audio_result expected=AUDIO_E_UNSUPPORTED;unsigned quota=0,fragments=0;
        if(pdus[p]>head_bytes) {
            quota=pdus[p]-head_bytes;fragments=(sdus[s]+quota-1u)/quota;
            if(fragments<=15)expected=AUDIO_OK;
        }
        assert(audio_iob_periodic_extent_get(sdus[s],pdus[p],&layout,&out)==expected);
        if(expected!=AUDIO_OK){assert(!memcmp(&out,&canary,sizeof(out)));continue;}
        unsigned amount=sdus[s]<quota?sdus[s]:quota;
        assert(out.data.max_sdu_bytes==sdus[s] && out.data.max_fragment_data_bytes==quota &&
            out.fragments==fragments && out.outer_bytes==outer && out.body_bytes==amount+3u &&
            out.pdu_limit==pdus[p] && out.pdu_bytes==amount+head_bytes &&
            out.body_with_mic_bytes==amount+3u+layout.mic_bytes &&
            out.phy_data_bytes==amount+head_bytes+layout.mic_bytes);
    }
    audio_iob_periodic_layout layout={1,1,1,4};
    assert(audio_iob_periodic_extent_get(320,167,&layout,&out)==AUDIO_OK &&
        out.data.max_fragment_data_bytes==160 && out.body_bytes==163 && out.body_with_mic_bytes==167 &&
        out.pdu_bytes==167 && out.phy_data_bytes==171 && out.fragments==2);
    assert(audio_iob_periodic_extent_get(320,326,&layout,&out)==AUDIO_OK &&
        out.data.max_fragment_data_bytes==319 && out.fragments==2);
    audio_iob_wire w={.instant=1000,.group_interval=80,.first_sdu=320,.first_pdu=326,
        .first_period_us=10000,.first_new_packets=2,.first_flush=1};
    audio_iob_periodic_budget old,mapped;
    assert(audio_iob_periodic_measure(&w,1,&old)==AUDIO_OK && old.pdus_per_sdu==1);
    assert(audio_iob_periodic_measure_geometry(&w,1,&out.data,&mapped)==AUDIO_OK && mapped.pdus_per_sdu==2);
    audio_iob_periodic_identity id;
    assert(audio_iob_periodic_identify_at(&w,1,88,0,98,0,&id)==AUDIO_E_UNSUPPORTED);
    assert(audio_iob_periodic_identify_geometry_at(&w,1,&out.data,88,0,98,1,&id)==AUDIO_OK &&
        id.sdu==5 && id.fragment==1 && id.pdus_per_sdu==2);
    for(unsigned kind=0;kind<6;kind++) {
        audio_iob_periodic_layout bad=layout;out=canary;audio_result expected=AUDIO_E_ARGUMENT;
        if(kind==0)bad.version=2;
        if(kind==1)bad.linked=2;
        if(kind==2)bad.type_index=2;
        if(kind==3)bad.mic_bytes=2;
        if(kind==4)bad.version=0;
        if(kind==0 || kind==4)expected=AUDIO_E_UNSUPPORTED;
        assert(audio_iob_periodic_extent_get(kind==5?0:320,167,&bad,&out)==expected && !memcmp(&out,&canary,sizeof(out)));
    }
    assert(audio_iob_periodic_extent_get(320,167,&layout,(void *)&layout)==AUDIO_E_ARGUMENT && layout.version==1);
    assert(audio_iob_periodic_extent_get(320,167,&layout,(void *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
    puts("Explicit standard periodic layout -> DATA/body/PDU/MIC extents; legacy quota kept separate, no hardware mode proof");
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);
    if(mode==0)codec();else if(mode==1)assembly();else if(mode==2)pipeline(0);else if(mode==3)whole_sdu();
    else if(mode==4)borrowed_views();else if(mode==5)layout_lengths();else if(mode==6)pipeline(1);
    else {assert(mode==7);local_admission();}
    return 0;
}
