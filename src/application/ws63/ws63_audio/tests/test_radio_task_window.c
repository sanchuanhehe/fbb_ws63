#include "audio_radio_time.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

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
static void triple(const audio_radio_task_sample *s,uint32_t gen,uint64_t now,
    const audio_radio_instant targets[3],const audio_radio_task_limits *l)
{
    audio_radio_task_window expected[3],actual[3],saved[3];
    memset(saved,0xa5,sizeof(saved));memcpy(actual,saved,sizeof(actual));
    audio_result result=AUDIO_OK;
    for(unsigned i=0;i<3 && result==AUDIO_OK;i++)
        result=audio_radio_task_project(s,gen,now,targets[i],l,&expected[i]);
    assert(audio_radio_task_project3(s,gen,now,targets,l,actual)==result);
    if(result!=AUDIO_OK){assert(!memcmp(actual,saved,sizeof(actual)));return;}
    for(unsigned i=0;i<3;i++)assert(actual[i].earliest_us==expected[i].earliest_us &&
        actual[i].latest_us==expected[i].latest_us && actual[i].delta_us==expected[i].delta_us &&
        actual[i].model_margin_us==expected[i].model_margin_us);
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
            const audio_radio_instant targets[3]={point(s.remote,delta),point(s.remote,-delta),s.remote};
            triple(&s,7,s.after_us,targets,&l);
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
    /* Transactional failure at every endpoint, including stale samples with
     * invalid LATER targets. Sequential first-error order must be retained. */
    audio_radio_instant targets[3]={s.remote,point(s.remote,1000),point(s.remote,-1000)};
    for(unsigned i=0;i<3;i++) {
        audio_radio_instant original=targets[i];targets[i].fine_us=125;
        triple(&s,7,s.after_us,targets,&l);triple(&s,8,s.after_us,targets,&l);
        triple(&s,7,s.after_us+100001,targets,&l);targets[i]=point(s.remote,1000001);
        triple(&s,7,s.after_us,targets,&l);targets[i]=original;
    }
    triple(&bad,7,UINT64_MAX,targets,&l);
    triple(NULL,7,s.after_us,targets,&l);triple(&s,7,s.after_us,targets,NULL);
    assert(audio_radio_task_project3(&s,7,s.after_us,NULL,&l,&w)==AUDIO_E_ARGUMENT);
    assert(audio_radio_task_project3(&s,7,s.after_us,targets,&l,NULL)==AUDIO_E_ARGUMENT);
    assert(vectors==820);
    printf("Radio/task conditional window PASS:%u physical-containment vectors; no calibrated clock proof\n",vectors);
    return 0;
}
