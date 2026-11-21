#include "audio_radio_time.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#ifdef WS63_RADIO_TASK_LEGACY_ORACLE
/* The optional oracle is compiled from the pinned Git predecessor in a
 * separate translation unit, not maintained as a second implementation. */
audio_result legacy_audio_radio_task_project(const audio_radio_task_sample *,uint32_t,
    uint64_t,audio_radio_instant,const audio_radio_task_limits *,audio_radio_task_window *);
#define scalar_project legacy_audio_radio_task_project
#else
#define scalar_project audio_radio_task_project
#endif

static audio_radio_task_sample sample(uint32_t tick,unsigned role)
{
    audio_radio_task_sample s={.reference={.generation=7,.sequence=9,.remote_tick=tick,
        .local_tick=tick,.interval_ticks=80,.role=(uint8_t)role,.observed_us=9999000},
        .local_tick=tick,.before_us=10000000,.after_us=10000011};
    if(role){s.reference.local_tick=(tick+400u)&AUDIO_RADIO_MASK;s.reference.local_fine_us=124;s.local_tick=s.reference.local_tick;}
    assert(audio_radio_unproject(&s.reference,7,s.after_us,(audio_radio_instant){s.local_tick,0},&s.remote)==AUDIO_OK);
    return s;
}
static audio_radio_instant point(audio_radio_instant start,int64_t delta)
{
    const int64_t cycle=(INT64_C(1)<<30)*125;
    int64_t absolute=((int64_t)start.coarse*125+start.fine_us+delta)%cycle;
    if(absolute<0)absolute+=cycle;
    return (audio_radio_instant){(uint32_t)(absolute/125),(uint16_t)(absolute%125)};
}
static void rejected(const audio_radio_task_sample *s,uint32_t gen,uint64_t now,
    audio_radio_instant target,const audio_radio_task_limits *l,audio_result result)
{
    audio_radio_task_window out,saved;memset(&saved,0xa5,sizeof(saved));out=saved;
    assert(audio_radio_task_project(s,gen,now,target,l,&out)==result && !memcmp(&out,&saved,sizeof(out)));
}
static void triplet(const audio_radio_task_sample *s,uint32_t generation,uint64_t now,
    const audio_radio_instant target[3],const audio_radio_task_limits *limits)
{
    audio_radio_task_window scalar[3],actual[3],saved[3];
    memset(saved,0xa5,sizeof(saved));memcpy(actual,saved,sizeof(actual));
    audio_result expected=AUDIO_OK;
    for(unsigned i=0;i<3 && expected==AUDIO_OK;i++)
        expected=scalar_project(s,generation,now,target[i],limits,&scalar[i]);
    assert(audio_radio_task_project3(s,generation,now,target,limits,actual)==expected);
    if(expected!=AUDIO_OK)assert(!memcmp(actual,saved,sizeof(actual)));
    else for(unsigned i=0;i<3;i++) {
        assert(actual[i].earliest_us==scalar[i].earliest_us && actual[i].latest_us==scalar[i].latest_us &&
            actual[i].delta_us==scalar[i].delta_us && actual[i].model_margin_us==scalar[i].model_margin_us);
    }
}
static void triplets(void)
{
    const uint32_t rates[]={0,1,500,20000,1000000};
    for(unsigned n=0;n<20000;n++) {
        audio_radio_task_sample s=sample(n%2?AUDIO_RADIO_MASK-3u:5000u,(n/2u)%2u),before=s;
        audio_radio_task_limits limits={1000000,rates[n%5],n%8,n%3};
        int64_t delta=(int64_t)((n*977u)%2000003u)-1000001;
        audio_radio_instant targets[3]={point(s.remote,delta),point(s.remote,delta-6500),point(s.remote,delta+3500)};
        triplet(&s,7,s.after_us+n%100001u,targets,&limits);
        assert(!memcmp(&s,&before,sizeof(s)));
        for(unsigned i=0;i<3;i++) {
            audio_radio_instant bad[3];memcpy(bad,targets,sizeof(bad));bad[i].fine_us=125;
            triplet(&s,7,s.after_us,bad,&limits);
        }
    }
    audio_radio_task_sample s=sample(0,1),bad=s;
    audio_radio_task_limits limits={1000000,0,0,1};
    audio_radio_instant targets[3]={s.remote,point(s.remote,-6500),point(s.remote,3500)};
    triplet(&s,0,s.after_us,targets,&limits);triplet(&s,8,s.after_us,targets,&limits);
    triplet(&s,7,s.after_us-1u,targets,&limits);triplet(&s,7,s.after_us+100001u,targets,&limits);
    bad.remote.fine_us++;triplet(&bad,7,s.after_us,targets,&limits);
    bad=s;bad.before_us=0;triplet(&bad,7,s.after_us,targets,&limits);
    bad=s;bad.after_us=bad.before_us+1001;triplet(&bad,7,bad.after_us,targets,&limits);
    bad=s;bad.reference.sequence=0;triplet(&bad,7,s.after_us,targets,&limits);
    bad=s;bad.reference.observed_us=bad.before_us-100001;triplet(&bad,7,s.after_us,targets,&limits);
    bad=s;bad.before_us=125;bad.after_us=125;bad.reference.observed_us=125;
    triplet(&bad,7,125,targets,&limits);
    bad=s;bad.before_us=UINT64_MAX-1;bad.after_us=UINT64_MAX;bad.reference.observed_us=bad.before_us;
    triplet(&bad,7,UINT64_MAX,targets,&limits);
    limits.rate_error_ppm=1000001;triplet(&s,7,s.after_us,targets,&limits);
    limits.rate_error_ppm=0;
    union {audio_radio_task_sample s;audio_radio_task_limits limits;
        audio_radio_instant targets[3];audio_radio_task_window out[3];} alias,old;
    memset(&alias,0xa5,sizeof(alias));old=alias;
    assert(audio_radio_task_project3(&alias.s,7,s.after_us,targets,&limits,alias.out)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&alias,&old,sizeof(alias)));
    assert(audio_radio_task_project3(&s,7,s.after_us,alias.targets,&limits,alias.out)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&alias,&old,sizeof(alias)));
    assert(audio_radio_task_project3(&s,7,s.after_us,targets,&alias.limits,alias.out)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&alias,&old,sizeof(alias)));
    assert(audio_radio_task_project3(NULL,7,s.after_us,targets,&limits,alias.out)==AUDIO_E_ARGUMENT);
    assert(audio_radio_task_project3(&s,7,s.after_us,NULL,&limits,alias.out)==AUDIO_E_ARGUMENT);
    assert(audio_radio_task_project3(&s,7,s.after_us,targets,NULL,alias.out)==AUDIO_E_ARGUMENT);
    assert(audio_radio_task_project3(&s,7,s.after_us,targets,&limits,NULL)==AUDIO_E_ARGUMENT);
}
int main(void)
{
    unsigned vectors=0;const uint32_t rates[]={0,1,500,20000,1000000};
    for(unsigned role=0;role<2;role++)for(unsigned wrap=0;wrap<2;wrap++)
        for(unsigned d=0;d<41;d++)for(unsigned rr=0;rr<5;rr++) {
            audio_radio_task_sample s=sample(wrap?AUDIO_RADIO_MASK-3u:5000u,role);
            int64_t delta=((int64_t)d-20)*49999;
            audio_radio_task_limits l={1000000,rates[rr],7,1};audio_radio_task_window w;
            assert(audio_radio_task_project(&s,7,s.after_us,point(s.remote,delta),&l,&w)==AUDIO_OK);
            assert(w.delta_us==delta && w.earliest_us<=w.latest_us);
            /* Independent physical containment oracle. For every fractional
             * phase endpoint, both latch-time endpoints and +/-slope error,
             * retain rational microseconds rather than copy the C rounding.
             * Association/read uncertainties here are already TCXO-us. */
            for(unsigned phase=0;phase<=125;phase++)for(unsigned edge=0;edge<2;edge++) {
                int64_t elapsed=delta-(int64_t)phase;
                int64_t absolute=((int64_t)(edge?s.after_us:s.before_us)+elapsed)*1000000;
                int64_t drift=(elapsed<0?-elapsed:elapsed)*rates[rr];
                int64_t other=INT64_C(8000000);
                assert((int64_t)w.earliest_us*1000000<=absolute-drift-other);
                assert((int64_t)w.latest_us*1000000>=absolute+drift+other);
            }
            ++vectors;
        }
    audio_radio_task_sample s=sample(0,1);audio_radio_task_limits l={1000000,0,0,1};
    audio_radio_task_window w;audio_radio_instant target=s.remote;
    assert(audio_radio_task_project(&s,7,s.after_us,target,&l,&w)==AUDIO_OK &&
        w.earliest_us==s.before_us-126 && w.latest_us==s.after_us+1 && w.model_margin_us==1);
    assert(audio_radio_task_project(&s,7,s.after_us+100000,target,&l,&w)==AUDIO_OK);
    rejected(&s,7,s.after_us+100001,target,&l,AUDIO_E_STALE);
    rejected(&s,7,s.after_us-1,target,&l,AUDIO_E_STALE);
    rejected(&s,8,s.after_us,target,&l,AUDIO_E_STALE);
    rejected(&s,0,s.after_us,target,&l,AUDIO_E_ARGUMENT);
    rejected(NULL,7,s.after_us,target,&l,AUDIO_E_ARGUMENT);
    rejected(&s,7,s.after_us,target,NULL,AUDIO_E_ARGUMENT);
    assert(audio_radio_task_project(&s,7,s.after_us,target,&l,NULL)==AUDIO_E_ARGUMENT);
    audio_radio_task_sample bad=s;bad.remote.fine_us++;rejected(&bad,7,s.after_us,target,&l,AUDIO_E_DATA);
    bad=s;bad.local_tick=AUDIO_RADIO_MASK+1u;rejected(&bad,7,s.after_us,target,&l,AUDIO_E_ARGUMENT);
    bad=s;bad.before_us=0;rejected(&bad,7,s.after_us,target,&l,AUDIO_E_DATA);
    bad=s;bad.after_us=bad.before_us-1;rejected(&bad,7,s.after_us,target,&l,AUDIO_E_DATA);
    bad=s;bad.after_us=bad.before_us+1001;rejected(&bad,7,bad.after_us,target,&l,AUDIO_E_DATA);
    bad=s;bad.reference.observed_us=bad.before_us-100001;rejected(&bad,7,s.after_us,target,&l,AUDIO_E_STALE);
    for(int direction=-1;direction<=1;direction+=2) {
        assert(audio_radio_task_project(&s,7,s.after_us,point(target,(int64_t)direction*1000000),&l,&w)==AUDIO_OK);
        rejected(&s,7,s.after_us,point(target,(int64_t)direction*1000001),&l,AUDIO_E_ARGUMENT);
    }
    audio_radio_task_limits wrong=l;wrong.max_distance_us=0;rejected(&s,7,s.after_us,target,&wrong,AUDIO_E_ARGUMENT);
    wrong=l;wrong.max_distance_us=1000001;rejected(&s,7,s.after_us,target,&wrong,AUDIO_E_ARGUMENT);
    wrong=l;wrong.rate_error_ppm=1000001;rejected(&s,7,s.after_us,target,&wrong,AUDIO_E_ARGUMENT);
    wrong=l;wrong.association_error_us=0x1000000;rejected(&s,7,s.after_us,target,&wrong,AUDIO_E_ARGUMENT);
    wrong=l;wrong.read_error_us=0x1000000;rejected(&s,7,s.after_us,target,&wrong,AUDIO_E_ARGUMENT);
    target.fine_us=125;rejected(&s,7,s.after_us,target,&l,AUDIO_E_ARGUMENT);target=s.remote;
    bad=s;bad.before_us=125;bad.after_us=125;bad.reference.observed_us=125;
    rejected(&bad,7,125,target,&l,AUDIO_E_DATA); /* low endpoint underflow */
    bad=s;bad.before_us=UINT64_MAX-1;bad.after_us=UINT64_MAX;bad.reference.observed_us=bad.before_us;
    rejected(&bad,7,UINT64_MAX,target,&l,AUDIO_E_DATA); /* upper expansion overflow */
    assert(vectors==820);triplets();
    printf("Radio/task conditional window PASS:%u physical-containment vectors; no calibrated clock proof\n",vectors);
    return 0;
}
