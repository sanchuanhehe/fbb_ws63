/* Standalone original-vs-current regression harness. The driver supplies the
 * exact pre-change sources from Git; this is not a clock/RF calibration test. */
#include "audio_iob_collect.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
audio_result reference_radio_project(const audio_radio_reference *,uint32_t,uint64_t,uint32_t,uint32_t,audio_radio_instant *);
audio_result reference_radio_unproject(const audio_radio_reference *,uint32_t,uint64_t,audio_radio_instant,audio_radio_instant *);
audio_result reference_radio_task_project(const audio_radio_task_sample *,uint32_t,uint64_t,audio_radio_instant,const audio_radio_task_limits *,audio_radio_task_window *);
audio_result reference_iob_collect_at(const audio_iob_wire *,unsigned,const audio_radio_task_sample *,uint32_t,uint64_t,const audio_radio_task_limits *,uint64_t,uint32_t,audio_iob_collect_window *);
audio_result reference_iob_collect_select(const audio_iob_wire *,unsigned,const audio_radio_task_sample *,uint32_t,uint64_t,const audio_radio_task_limits *,uint64_t,uint32_t,audio_iob_collect_window *);
audio_result reference_iob_periodic_measure(const audio_iob_wire *,unsigned,audio_iob_periodic_budget *);
audio_result reference_iob_periodic_identify(const audio_iob_wire *,unsigned,uint64_t,uint64_t,uint8_t,audio_iob_periodic_identity *);
static unsigned identity_successes,identity_single,identity_multiple;
const uint64_t *math_abi(size_t *);
const uint64_t *reference_math_abi(size_t *);
static uint32_t random_state=0x63b8c539u;
static unsigned successes[5],outcomes[5][15];
static uint32_t random32(void)
{ random_state^=random_state<<13;random_state^=random_state>>17;random_state^=random_state<<5;return random_state; }
static void untouched(const void *p,size_t n)
{ const unsigned char *b=p;for(size_t i=0;i<n;i++)assert(b[i]==0xa5); }
static void result(unsigned which,audio_result a,audio_result b)
{ assert(a==b && a<=0 && a>=-14);++outcomes[which][(unsigned)(-a)];if(a==AUDIO_OK)++successes[which]; }
static void instant(audio_result r,const audio_radio_instant *a,const audio_radio_instant *b)
{ if(r==AUDIO_OK)assert(a->coarse==b->coarse && a->fine_us==b->fine_us);else {untouched(a,sizeof(*a));untouched(b,sizeof(*b));} }
static void window(const audio_radio_task_window *a,const audio_radio_task_window *b)
{ assert(a->earliest_us==b->earliest_us && a->latest_us==b->latest_us && a->delta_us==b->delta_us && a->model_margin_us==b->model_margin_us); }
static void collection(audio_result r,const audio_iob_collect_window *a,const audio_iob_collect_window *b)
{
    if(r!=AUDIO_OK){untouched(a,sizeof(*a));untouched(b,sizeof(*b));return;}
    assert(a->counter==b->counter && a->after_us==b->after_us && a->through_us==b->through_us);
    instant(AUDIO_OK,&a->group_start,&b->group_start);window(&a->group,&b->group);
    window(&a->opening,&b->opening);window(&a->next_opening,&b->next_opening);
}
static void identity_compare(const audio_iob_wire *w,unsigned first,uint64_t origin,uint64_t base,uint8_t ordinal)
{
    audio_iob_periodic_budget m,n;memset(&m,0xa5,sizeof(m));memset(&n,0xa5,sizeof(n));
    audio_result a=reference_iob_periodic_measure(w,first,&m),b=audio_iob_periodic_measure(w,first,&n);
    assert(a==b);
    if(a==AUDIO_OK) {
        assert(m.collection_span_us==n.collection_span_us && m.source_span_us==n.source_span_us &&
            m.delivery_offset_us==n.delivery_offset_us && m.discard_span_us==n.discard_span_us &&
            m.sdus_per_group==n.sdus_per_group && m.pdus_per_sdu==n.pdus_per_sdu && m.required_new_pdus==n.required_new_pdus);
    } else {untouched(&m,sizeof(m));untouched(&n,sizeof(n));}
    audio_iob_periodic_identity x,y;memset(&x,0xa5,sizeof(x));memset(&y,0xa5,sizeof(y));
    a=reference_iob_periodic_identify(w,first,origin,base,ordinal,&x);
    b=audio_iob_periodic_identify(w,first,origin,base,ordinal,&y);assert(a==b);
    if(a!=AUDIO_OK){untouched(&x,sizeof(x));untouched(&y,sizeof(y));return;}
    ++identity_successes;if(m.required_new_pdus==1)++identity_single;else ++identity_multiple;
    assert(x.counter==y.counter && x.sdu==y.sdu && x.group==y.group &&
        x.ordinal==y.ordinal && x.sdu_in_group==y.sdu_in_group && x.fragment==y.fragment);
    instant(AUDIO_OK,&x.group_start,&y.group_start);instant(AUDIO_OK,&x.delivery,&y.delivery);
}
static void periodic_cases(void)
{
    const uint64_t maximum=(UINT64_C(1)<<39)-1u;
    for(unsigned i=0;i<200000;i++) {
        unsigned first=i&1u,count=1u+random32()%15u,fragments=1u+random32()%(15u/count);
        uint32_t periods=65535u/count;if(periods>8388u)periods=8388u;
        uint32_t period=(1u+random32()%periods)*125u;
        uint32_t ceiling=4095u/fragments;if(ceiling>2047u)ceiling=2047u;
        uint32_t pdu=1u+random32()%ceiling,sdu=(fragments-1u)*pdu+1u+random32()%pdu;
        uint32_t bn=count*fragments,flush=1u+random32()%255u;
        uint64_t origin=(((uint64_t)random32()<<7)|random32()%128u)&maximum;
        uint64_t room=maximum-origin;
        uint64_t group=(((uint64_t)random32()<<7)|random32()%128u)%(room/bn+1u);
        uint64_t base=origin+group*bn;uint8_t ordinal=(uint8_t)(random32()%bn);
        audio_iob_wire w={.instant=random32()&AUDIO_RADIO_MASK,.group_interval=period/125u*count,
            .anchor_delay_us=random32()&0xffffffu,.reference_delay_us=random32()&0xffffffu};
        switch(i%16u) {
        case 0:origin=1;base=0;break;
        case 1:base=maximum+1;break;
        case 2:origin=maximum+1;break;
        case 3:++bn;break;
        case 4:w.instant=AUDIO_RADIO_MASK+1u;break;
        case 5:ordinal=(uint8_t)bn;break;
        case 6:period=0;break;
        case 7:flush=256;break;
        case 8:w.first_adaptation=w.second_adaptation=1;break;
        case 9:first=2;break;
        case 10:break; /* NULL wire below */
        case 11:if(bn>1){base=maximum-bn+2u;origin=base;ordinal=0;}break;
        case 12:origin=0;base=1;break;
        case 13:w.group_interval=65535;period=546125;sdu=pdu=1;bn=15;flush=255;
            origin=0;base=((maximum-(bn-1u))/bn)*bn;ordinal=14;w.anchor_delay_us=w.reference_delay_us=0xffffff;break;
        case 14:w.group_interval=8191;period=8191u*125u;sdu=1440;pdu=1447;bn=1;flush=255;
            origin=0;base=maximum;ordinal=0;w.instant=AUDIO_RADIO_MASK;break;
        default:break;
        }
        w.first_period_us=w.second_period_us=period;w.first_sdu=w.second_sdu=sdu;
        w.first_pdu=w.second_pdu=pdu;w.first_new_packets=w.second_new_packets=bn;
        w.first_flush=w.second_flush=flush;
        identity_compare(i%16u==10?NULL:&w,first,origin,base,ordinal);
    }
    assert(identity_successes>30000 && identity_single>10000 && identity_multiple>10000);
    assert(reference_iob_periodic_identify(NULL,0,0,0,0,NULL)==audio_iob_periodic_identify(NULL,0,0,0,0,NULL));
}
int main(void)
{
    size_t abi_count,reference_count;
    const uint64_t *abi=math_abi(&abi_count),*reference_abi=reference_math_abi(&reference_count);
    /* Nine reviewed types,90 members (offset+size), size+alignment/type and
     * result width. Changing this selected ABI needs an explicit review. */
    assert(abi_count==reference_count && abi_count==199 && !memcmp(abi,reference_abi,abi_count*sizeof(*abi)));
    static const uint32_t rates[]={0,0,0,1,999999,1000000};
    static const uint32_t references[]={0,1,124,125,126,6000,6001,9999,10000,20001,999999,1000000,0xffffff};
    static const int32_t ticks[]={-8001,-8000,-7999,-1,0,1,7999,8000,8001};
    for(unsigned i=0;i<100000;i++) {
        uint64_t before=UINT64_C(10000000)+(uint64_t)i*10000;
        if(i%32==0)before=UINT64_MAX-(random32()%1500u);
        if(i%32==1)before=1u+random32()%1500u;
        audio_radio_task_sample s={0};s.before_us=before;s.after_us=before+random32()%1100u;
        audio_radio_reference *r=&s.reference;r->generation=7;r->sequence=1;r->role=(uint8_t)(i%2);
        r->remote_tick=random32()&AUDIO_RADIO_MASK;r->local_tick=r->role?(random32()&AUDIO_RADIO_MASK):r->remote_tick;
        r->local_fine_us=r->role?(uint16_t)(random32()%125u):0;r->interval_ticks=80;
        r->observed_us=before>50000?before-random32()%50000u:1;
        int32_t displacement=i%3?ticks[random32()%9u]:(int32_t)(random32()%16003u)-8001;
        s.local_tick=(r->local_tick+(uint32_t)displacement)&AUDIO_RADIO_MASK;
        (void)reference_radio_unproject(r,7,s.after_us,(audio_radio_instant){s.local_tick,0},&s.remote);
        uint64_t now=s.after_us+random32()%110000u;uint32_t gen=i%23?7u:8u;
        if(i%47==0)s.remote.fine_us=125;
        if(i%53==0)r->sequence=0;
        audio_radio_instant a,b,local={s.local_tick,(uint16_t)(random32()%126u)};
        memset(&a,0xa5,sizeof(a));memset(&b,0xa5,sizeof(b));
        audio_result ra=reference_radio_unproject(r,gen,now,local,&a),rb=audio_radio_unproject(r,gen,now,local,&b);
        result(0,ra,rb);instant(ra,&a,&b);
        uint32_t lead=random32()%8002u,delay=random32()%1001u;
        memset(&a,0xa5,sizeof(a));memset(&b,0xa5,sizeof(b));
        uint32_t target=(r->remote_tick+lead)&AUDIO_RADIO_MASK;
        ra=reference_radio_project(r,gen,now,target,delay,&a);rb=audio_radio_project(r,gen,now,target,delay,&b);
        result(1,ra,rb);instant(ra,&a,&b);
        audio_radio_task_limits limits={1000000,rates[random32()%6u],random32()%127u,random32()%127u};
        if(i%31==0)limits.rate_error_ppm=1000001;
        if(i%37==0)limits.max_distance_us=0;
        if(i%41==0)limits.association_error_us=0xffffff;
        if(i%43==0)limits.read_error_us=0xffffff;
        target=(s.remote.coarse+(uint32_t)ticks[random32()%9u])&AUDIO_RADIO_MASK;
        audio_radio_task_window x,y;memset(&x,0xa5,sizeof(x));memset(&y,0xa5,sizeof(y));
        audio_radio_instant point={target,(uint16_t)(random32()%126u)};
        ra=reference_radio_task_project(&s,gen,now,point,&limits,&x);rb=audio_radio_task_project(&s,gen,now,point,&limits,&y);
        result(2,ra,rb);if(ra==AUDIO_OK)window(&x,&y);else{untouched(&x,sizeof(x));untouched(&y,sizeof(y));}
        uint64_t counter=((uint64_t)random32()<<7)|(random32()&127u);
        if(i%29==0)counter=(UINT64_C(1)<<39)-1u;
        uint32_t group=i%3==0?40u:i%3==1?80u:160u;
        audio_iob_wire w={.group_interval=group,.first_sdu=1440,.second_sdu=1440,
            .first_pdu=1447,.second_pdu=1447,.first_period_us=group*125u,.second_period_us=group*125u,
            .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
            .anchor_delay_us=8000,.reference_delay_us=references[random32()%13u]};
        w.instant=(uint32_t)(((uint64_t)s.remote.coarse-counter*group+(uint32_t)ticks[random32()%9u])&AUDIO_RADIO_MASK);
        if(i%17==0)w.first_period_us/=2;
        if(i%19==0)w.second_pdu=1000;
        if(i%59==0)w.reference_delay_us=0x1000000;
        uint32_t setup=i%61?1u+random32()%10000u:0;unsigned first=i%67?i%2u:2u;
        /* Explicit interior stratum, alongside the random invalid/edge cases:
         * observe midway through a real10ms single-SDU collection window. */
        if(i%8==2) {
            w.group_interval=80;w.first_period_us=w.second_period_us=10000;
            w.first_pdu=w.second_pdu=1447;w.reference_delay_us=6000;
            w.instant=(uint32_t)(((uint64_t)s.remote.coarse-counter*80u+80u)&AUDIO_RADIO_MASK);
            limits=(audio_radio_task_limits){1000000,0,0,1};now=s.after_us+5000;setup=1000;first=1;
        }
        audio_iob_collect_window c,d;memset(&c,0xa5,sizeof(c));memset(&d,0xa5,sizeof(d));
        ra=reference_iob_collect_at(&w,first,&s,gen,now,&limits,counter,setup,&c);
        rb=audio_iob_collect_at(&w,first,&s,gen,now,&limits,counter,setup,&d);
        result(3,ra,rb);collection(ra,&c,&d);
        memset(&c,0xa5,sizeof(c));memset(&d,0xa5,sizeof(d));
        ra=reference_iob_collect_select(&w,first,&s,gen,now,&limits,counter,setup,&c);
        rb=audio_iob_collect_select(&w,first,&s,gen,now,&limits,counter,setup,&d);
        result(4,ra,rb);collection(ra,&c,&d);
    }
    for(unsigned f=0;f<5;f++)assert(successes[f]>500);
    periodic_cases();
    printf("{\"vectors\":100000,\"comparisons\":500000,\"seed\":1673053497,\"successes\":[%u,%u,%u,%u,%u],"
        "\"periodic_vectors\":200000,\"periodic_comparisons\":400000,\"identity_successes\":%u,\"identity_single\":%u,\"identity_multiple\":%u,"
        "\"mismatches\":0,\"failure_outputs_unchanged\":true}\n",successes[0],successes[1],successes[2],successes[3],successes[4],
        identity_successes,identity_single,identity_multiple);
    return 0;
}
