#include "iob_collect_compare.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef WS63_TEST_RECEIPT_COUNTS
static unsigned admissions,projections;
extern audio_result __real_audio_iob_periodic_admit_single_wire(const audio_iob_wire *,unsigned);
audio_result __wrap_audio_iob_periodic_admit_single_wire(const audio_iob_wire *w,unsigned first)
{
    ++admissions;
    return __real_audio_iob_periodic_admit_single_wire(w,first);
}
extern audio_result __real_audio_radio_task_project(const audio_radio_task_sample *,uint32_t,uint64_t,
    audio_radio_instant,const audio_radio_task_limits *,audio_radio_task_window *);
audio_result __wrap_audio_radio_task_project(const audio_radio_task_sample *s,uint32_t generation,
    uint64_t now,audio_radio_instant target,const audio_radio_task_limits *l,audio_radio_task_window *out)
{
    ++projections;
    return __real_audio_radio_task_project(s,generation,now,target,l,out);
}
#define RESET_COUNTS() do { admissions=0; projections=0; } while(0)
#define CHECK_COUNTS(a,p) assert(admissions==(a) && projections==(p))
#else
#define RESET_COUNTS() ((void)0)
#define CHECK_COUNTS(a,p) ((void)0)
#endif
static const audio_radio_task_limits limits={1000000,0,0,1};
static audio_iob_wire wire={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
    .first_sdu=320,.second_sdu=320,.first_pdu=320,.second_pdu=320,.first_new_packets=1,
    .second_new_packets=1,.first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
static audio_radio_task_sample sample={.reference={.generation=7,.sequence=4,
    .remote_tick=1288,.local_tick=1288,.observed_us=989000,.interval_ticks=80},
    .remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
static void reject(audio_iob_sdu_receipt r,uint64_t now,audio_result want)
{
    audio_iob_collect_window v,saved;memset(&v,0xa5,sizeof(v));memcpy(&saved,&v,sizeof(v));
    assert(audio_iob_collect_assign_received_origin(&wire,1,0,&sample,7,now,&limits,5,1000,&r,&v)==want);
    assert(!memcmp(&v,&saved,sizeof(v)));
}
static void nominal(const audio_iob_wire *w,const audio_radio_task_sample *s,uint64_t origin)
{
    const audio_radio_task_limits model={1000000,0,17,3};
    const uint64_t now=1030000,current=origin+4u;
    for(unsigned first=0;first<2;first++)for(unsigned step=1;step<3;step++) {
        audio_iob_collect_window v,expected;
        assert(audio_iob_collect_at_origin(w,first,origin,s,7,now,&model,current+step,1000,&expected)==AUDIO_OK);
        audio_iob_sdu_receipt r={expected.after_us+1u,expected.after_us+3u};
        RESET_COUNTS();
        assert(audio_iob_collect_assign_received_origin(w,first,origin,s,7,now,&model,current,1000,&r,&v)==AUDIO_OK);
        CHECK_COUNTS(1,1);
        same_window(&v,&expected);
    }
}
static void initial_limits(void)
{
    /* On the first candidate the opening is farther in the past than
     * the group. All three distances and both TCXO bounds still apply. */
    audio_radio_task_limits l=limits;
    audio_iob_collect_window v,saved;
    memset(&saved,0xa5,sizeof(saved));memcpy(&v,&saved,sizeof(v));
    l.max_distance_us=11999;
    RESET_COUNTS();
    assert(audio_iob_collect_at(&wire,1,&sample,7,1000000,&l,3,1000,&v)==AUDIO_E_ARGUMENT);
    CHECK_COUNTS(1,2);
    assert(!memcmp(&v,&saved,sizeof(v)));
    l.max_distance_us=12000;
    RESET_COUNTS();
    assert(audio_iob_collect_at(&wire,1,&sample,7,1000000,&l,3,1000,&v)==AUDIO_OK);
    CHECK_COUNTS(1,1);
    assert(v.opening.delta_us==-12000 && v.next_opening.delta_us==-2000);
    assert(v.opening.earliest_us==sample.before_us-12000u-126u &&
        v.next_opening.latest_us==sample.after_us-2000u+1u);
    audio_radio_task_sample low=sample;
    low.reference.observed_us=10000;low.before_us=12125;low.after_us=12130;
    memcpy(&v,&saved,sizeof(v));
    assert(audio_iob_collect_at(&wire,1,&low,7,13000,&l,3,1000,&v)==AUDIO_E_DATA);
    assert(!memcmp(&v,&saved,sizeof(v)));
    ++low.before_us;
    assert(audio_iob_collect_at(&wire,1,&low,7,13000,&l,3,1000,&v)==AUDIO_OK &&
        !v.opening.earliest_us && v.opening.latest_us==131);
}
static void next_receipt_edges(void)
{
    /* Cover both cutoff sources, both directions, the 39-bit upper limit
     * and a receipt crossing the uncertain edge by just one microsecond. */
    const uint64_t current=(UINT64_C(1)<<39)-4u,origin=current-5u,now=1030000;
    for(unsigned first=0;first<2;first++)for(unsigned long_ref=0;long_ref<2;long_ref++) {
        audio_iob_wire w=wire;w.reference_delay_us=long_ref?16001u:6500u;
        audio_iob_collect_window expected,v,saved;
        assert(audio_iob_collect_at_origin(&w,first,origin,&sample,7,now,&limits,current+1,1000,&expected)==AUDIO_OK);
        audio_iob_sdu_receipt r={expected.after_us+1,expected.next_opening.earliest_us};
        RESET_COUNTS();
        assert(audio_iob_collect_assign_received_origin(&w,first,origin,&sample,7,now,&limits,current,1000,&r,&v)==AUDIO_OK);
        CHECK_COUNTS(1,1);same_window(&v,&expected);
        memcpy(&saved,&v,sizeof(v));++r.after_us;
        assert(audio_iob_collect_assign_received_origin(&w,first,origin,&sample,7,now,&limits,current,1000,&r,&v)==AUDIO_E_BUSY);
        assert(!memcmp(&v,&saved,sizeof(v)));
        r.before_us=r.after_us=expected.next_opening.latest_us+10001u;
        assert(audio_iob_collect_assign_received_origin(&w,first,origin,&sample,7,now,&limits,current,1000,&r,&v)==AUDIO_E_STALE);
        assert(!memcmp(&v,&saved,sizeof(v)));
    }
}
static void nominal_limits(void)
{
    /* Group 6 at +24000 and its next opening at +28000. Verify both
     * distance and task-time endpoints before mutating either window. */
    const audio_iob_sdu_receipt r={1009000,1009001};
    const uint64_t now=1010000;
    audio_radio_task_limits l=limits;
    audio_iob_collect_window v,saved;
    memset(&v,0xa5,sizeof(v));memcpy(&saved,&v,sizeof(v));
    for(unsigned d=23999;d<=28000;d+=4000) {
        l.max_distance_us=d;
        assert(audio_iob_collect_assign_received_origin(&wire,1,0,&sample,7,now,&l,5,1000,&r,&v)==AUDIO_E_ARGUMENT);
        assert(!memcmp(&v,&saved,sizeof(v)));
    }
    l.max_distance_us=28000;
    assert(audio_iob_collect_assign_received_origin(&wire,1,0,&sample,7,now,&l,5,1000,&r,&v)==AUDIO_OK);
    assert(v.counter==6 && v.next_opening.delta_us==28000);
    for(unsigned i=0;i<3;i++) {
        uint64_t offset=UINT64_MAX-(sample.after_us+1u+(i==0?23999u:(i==1?27999u:28000u)));
        audio_radio_task_sample high=sample;
        high.before_us+=offset;high.after_us+=offset;high.reference.observed_us+=offset;
        const audio_iob_sdu_receipt late={r.before_us+offset,r.after_us+offset};
        memcpy(&v,&saved,sizeof(v));
        audio_result x=audio_iob_collect_assign_received_origin(&wire,1,0,&high,7,now+offset,&l,5,1000,&late,&v);
        if(i<2)assert(x==AUDIO_E_DATA && !memcmp(&v,&saved,sizeof(v)));
        else assert(x==AUDIO_OK && v.counter==6 && v.next_opening.latest_us==UINT64_MAX);
    }
}
static void successors(const audio_iob_wire *w,const audio_radio_task_sample *s,uint64_t origin)
{
    /* Nonzero rate produces different margins for different endpoints. The
     * reusable projection includes the full margin of this exact endpoint. */
    const audio_radio_task_limits drift={1000000,173,12,3};
    const uint64_t now=1030000,current=origin+4u;
    for(unsigned first=0;first<2;first++)for(unsigned step=0;step<3;step++) {
        audio_iob_collect_window v,expected;
        assert(audio_iob_collect_at_origin(w,first,origin,s,7,now,&drift,current+step,1000,&expected)==AUDIO_OK);
        audio_iob_sdu_receipt receipt={expected.after_us+1u,expected.after_us+3u};
        audio_iob_wire current_wire=*w;
        RESET_COUNTS();
        assert(audio_iob_collect_assign_received_origin(&current_wire,first,origin,s,7,now,&drift,current,1000,&receipt,&v)==AUDIO_OK);
        CHECK_COUNTS(1,3+2*step);
        same_window(&v,&expected);memcpy(&expected,&v,sizeof(v));
        /* A new receipt at the same addresses still needs fresh admission. */
        if(first)current_wire.first_adaptation=1;else current_wire.second_adaptation=1;
        RESET_COUNTS();
        assert(audio_iob_collect_assign_received_origin(&current_wire,first,origin,s,7,now,&drift,current,1000,&receipt,&v)==AUDIO_E_UNSUPPORTED);
        CHECK_COUNTS(1,0);
        assert(!memcmp(&v,&expected,sizeof(v)));
    }
    audio_iob_wire next=*w;
    next.instant=(w->instant+5u*w->group_interval+7u)&AUDIO_RADIO_MASK;
    audio_iob_collect_cutover t={w,&next,origin,origin+5u,1};
    audio_iob_collect_window v,expected;
    /* Inspect three candidates across the real boundary, then reuse only
     * the second candidate's next opening on the new anchor. */
    assert(audio_iob_collect_at_cutover(&t,1,s,7,now,&drift,current+2u,1000,&expected)==AUDIO_OK);
    audio_iob_sdu_receipt receipt={expected.after_us+1u,expected.after_us+3u};
    RESET_COUNTS();
    assert(audio_iob_collect_assign_received_cutover(&t,1,s,7,now,&drift,current,1000,&receipt,&v)==AUDIO_OK);
    /* Old axis, new opening, independent first group on the new axis. */
    CHECK_COUNTS(3,9);
    same_window(&v,&expected);memcpy(&expected,&v,sizeof(v));
    t.new_tx_ready=0;
    assert(audio_iob_collect_assign_received_cutover(&t,1,s,7,now,&drift,current,1000,&receipt,&v)==AUDIO_E_BUSY);
    assert(!memcmp(&v,&expected,sizeof(v)));
    /* The valid last old group still needs a proven opening on the new axis. */
    next.first_pdu=next.first_sdu-1u;
    assert(audio_iob_collect_at_cutover(&t,1,s,7,now,&drift,current,1000,&v)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&v,&expected,sizeof(v)));
}
int main(void)
{
    audio_iob_sdu_receipt r={1000000,1000001};audio_iob_collect_window legacy,v;
    /* Discriminating counterexample: SAME completed SDU, later clock work.
     * Legacy point-now selects6; receipt retains5, whose load cutoff passed.
     * Assignment OK is deliberately NOT publication/admission success. */
    assert(audio_iob_collect_select_origin(&wire,1,0,&sample,7,1010000,&limits,5,1000,&legacy)==AUDIO_OK && legacy.counter==6);
    assert(audio_iob_collect_assign_received_origin(&wire,1,0,&sample,7,1010000,&limits,5,1000,&r,&v)==AUDIO_OK &&
        v.counter==5 && v.through_us==1002869 && r.after_us<v.through_us && 1010000>v.through_us);
    printf("COUNTEREXAMPLE receipt=%llu..%llu observed=1010000 legacy_group=%llu assigned_group=%llu cutoff=%llu; no RF inference\n",
        (unsigned long long)r.before_us,(unsigned long long)r.after_us,(unsigned long long)legacy.counter,
        (unsigned long long)v.counter,(unsigned long long)v.through_us);
    reject((audio_iob_sdu_receipt){998000,998001},1000000,AUDIO_E_BUSY);
    reject((audio_iob_sdu_receipt){1007800,1008001},1010000,AUDIO_E_BUSY);
    reject((audio_iob_sdu_receipt){0,1},1000000,AUDIO_E_ARGUMENT);
    reject((audio_iob_sdu_receipt){1000000,999999},1000000,AUDIO_E_ARGUMENT);
    reject((audio_iob_sdu_receipt){1000000,1000001},1000000,AUDIO_E_ARGUMENT);
    reject((audio_iob_sdu_receipt){1038001,1038001},1039000,AUDIO_E_STALE);
    const uint64_t origins[]={0,33,65535,UINT64_C(0x100000001),(UINT64_C(1)<<39)-10u};
    for(unsigned first=0;first<2;first++)for(unsigned i=0;i<sizeof(origins)/sizeof(origins[0]);i++) {
        uint64_t origin=origins[i],counter=origin+5u;
        audio_iob_wire next=wire;next.instant=1481;
        audio_iob_collect_cutover t={&wire,&next,origin,counter+1u,0};
        audio_result debug=audio_iob_collect_assign_received_origin(&wire,first,origin,&sample,7,1010000,&limits,counter,1000,&r,&v);
        if(debug!=AUDIO_OK)fprintf(stderr,"assignment first=%u origin=%llu result=%d\n",first,(unsigned long long)origin,debug);
        assert(debug==AUDIO_OK && v.counter==counter);
        assert(audio_iob_collect_assign_received_cutover(&t,first,&sample,7,1010000,&limits,counter,1000,&r,&v)==AUDIO_OK && v.counter==counter);
        audio_iob_sdu_receipt new_r={1009000,1009001};audio_iob_collect_window saved;memcpy(&saved,&v,sizeof(v));
        assert(audio_iob_collect_assign_received_cutover(&t,first,&sample,7,1010000,&limits,counter,1000,&new_r,&v)==AUDIO_E_BUSY && !memcmp(&v,&saved,sizeof(v)));
        t.new_tx_ready=1;
        assert(audio_iob_collect_assign_received_cutover(&t,first,&sample,7,1010000,&limits,counter,1000,&new_r,&v)==AUDIO_OK && v.counter==counter+1u);
        assert(audio_iob_collect_assign_received_origin(&wire,first,origin,&sample,8,1010000,&limits,counter,1000,&r,&v)==AUDIO_E_STALE);
    }
    /* Exact cutoff stays the SAME group; after it, caller rejects, never6. */
    const uint64_t edges[]={1002868,1002869,1002870};
    for(unsigned i=0;i<3;i++) {
        audio_iob_sdu_receipt edge={edges[i],edges[i]};
        assert(audio_iob_collect_assign_received_origin(&wire,1,0,&sample,7,1010000,&limits,5,1000,&edge,&v)==AUDIO_OK && v.counter==5);
        assert((edge.after_us>v.through_us)==(i==2));
    }
    /* Actual 30-bit radio wrap is not task time or a native counter wrap. */
    initial_limits();nominal_limits();next_receipt_edges();
    nominal(&wire,&sample,0);
    successors(&wire,&sample,0);
    wire.instant=AUDIO_RADIO_MASK-399u;sample.remote.coarse=sample.local_tick=sample.reference.remote_tick=sample.reference.local_tick=AUDIO_RADIO_MASK-111u;
    assert(audio_iob_collect_assign_received_origin(&wire,0,0,&sample,7,1010000,&limits,5,1000,&r,&v)==AUDIO_OK && v.group_start.coarse==0 && v.counter==5);
    wire.reference_delay_us=6001;
    nominal(&wire,&sample,(UINT64_C(1)<<39)-10u);
    successors(&wire,&sample,(UINT64_C(1)<<39)-10u);
    union {audio_iob_collect_window out;audio_iob_wire w;audio_iob_sdu_receipt r;audio_radio_task_sample s;} u,saved;
    memset(&u,0,sizeof(u));u.r=r;memcpy(&saved,&u,sizeof(u));
    assert(audio_iob_collect_assign_received_origin(&wire,0,0,&sample,7,1010000,&limits,5,1000,&u.r,&u.out)==AUDIO_E_ARGUMENT && !memcmp(&u,&saved,sizeof(u)));
    u.w=wire;memcpy(&saved,&u,sizeof(u));
    assert(audio_iob_collect_assign_received_origin(&u.w,0,0,&sample,7,1010000,&limits,5,1000,&r,&u.out)==AUDIO_E_ARGUMENT && !memcmp(&u,&saved,sizeof(u)));
    puts("Recorded SDU receipt/group assignment MODEL PASS; no native acceptance, calibration or RF claim");return 0;
}
