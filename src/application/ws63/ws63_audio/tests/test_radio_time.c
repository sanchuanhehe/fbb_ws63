#include "audio_radio_time.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static audio_radio_reference ref(void)
{
    audio_radio_reference r={0};r.generation=3;r.sequence=1;r.role=1;
    r.remote_tick=AUDIO_RADIO_MASK-2;r.local_tick=AUDIO_RADIO_MASK-1;
    r.local_fine_us=124;r.interval_ticks=80;r.observed_us=10000;return r;
}
static void rejected(audio_radio_reference *r,uint32_t gen,uint64_t now,uint32_t instant,uint32_t delay,audio_result expected)
{
    audio_radio_instant out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    assert(audio_radio_project(r,gen,now,instant,delay,&out)==expected);
    assert(!memcmp(&out,&canary,sizeof(out)));
}
static void inverse_rejected(audio_radio_reference *r,uint32_t gen,uint64_t now,
    audio_radio_instant local,audio_result expected)
{
    audio_radio_instant out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    assert(audio_radio_unproject(r,gen,now,local,&out)==expected);
    assert(!memcmp(&out,&canary,sizeof(out)));
}
static void inverse(void)
{
    audio_radio_reference r=ref();audio_radio_instant out;
    const uint64_t cycle=(UINT64_C(1)<<30)*125;
    uint32_t seed=0x33223863;
    /* Independent unsigned absolute-microsecond oracle, including every fine
     * phase, both directions, local/G wraps and negative fine borrowing. */
    for(unsigned n=0;n<20000;n++) {
        seed=1664525u*seed+1013904223u;r.remote_tick=seed&AUDIO_RADIO_MASK;
        seed=1664525u*seed+1013904223u;r.local_tick=seed&AUDIO_RADIO_MASK;
        r.local_fine_us=(uint16_t)(n%125);
        uint32_t magnitude=(n*977u)%1000001u;
        uint64_t offset=n%2?magnitude:cycle-magnitude;
        uint64_t local_us=((uint64_t)r.local_tick*125+r.local_fine_us+offset)%cycle;
        uint64_t remote_us=((uint64_t)r.remote_tick*125+offset)%cycle;
        audio_radio_instant point={(uint32_t)(local_us/125),(uint16_t)(local_us%125)};
        assert(audio_radio_unproject(&r,3,10000,point,&out)==AUDIO_OK);
        assert(out.coarse==remote_us/125 && out.fine_us==remote_us%125);
    }
    /* Exact +/-1s endpoints, their one-microsecond neighbors and equality. */
    r=ref();
    for(int direction=-1;direction<=1;direction+=2) {
        for(unsigned over=0;over<=1;over++) {
            uint64_t offset=direction>0?1000000u+over:cycle-1000000u-over;
            uint64_t local_us=((uint64_t)r.local_tick*125+r.local_fine_us+offset)%cycle;
            audio_radio_instant point={(uint32_t)(local_us/125),(uint16_t)(local_us%125)};
            if(over) inverse_rejected(&r,3,10000,point,AUDIO_E_ARGUMENT);
            else {
                uint64_t remote_us=((uint64_t)r.remote_tick*125+offset)%cycle;
                assert(audio_radio_unproject(&r,3,10000,point,&out)==AUDIO_OK);
                assert(out.coarse==remote_us/125 && out.fine_us==remote_us%125);
            }
        }
    }
    audio_radio_instant point={r.local_tick,r.local_fine_us};
    assert(audio_radio_unproject(&r,3,10000,point,&out)==AUDIO_OK &&
           out.coarse==r.remote_tick && out.fine_us==0);
    --point.fine_us;
    assert(audio_radio_unproject(&r,3,10000,point,&out)==AUDIO_OK &&
           out.coarse==r.remote_tick-1 && out.fine_us==124);
    point.coarse=(r.local_tick+0x20000000u)&AUDIO_RADIO_MASK;
    inverse_rejected(&r,3,10000,point,AUDIO_E_ARGUMENT);
    point.coarse=r.local_tick;
    inverse_rejected(&r,2,10000,point,AUDIO_E_STALE);
    inverse_rejected(&r,3,9999,point,AUDIO_E_STALE);
    inverse_rejected(&r,3,110001,point,AUDIO_E_STALE);
    assert(audio_radio_unproject(&r,3,110000,point,&out)==AUDIO_OK);
    point.fine_us=125;inverse_rejected(&r,3,10000,point,AUDIO_E_ARGUMENT);
    point.fine_us=0;point.coarse=AUDIO_RADIO_MASK+1;inverse_rejected(&r,3,10000,point,AUDIO_E_ARGUMENT);
    point.coarse=r.local_tick;
    inverse_rejected(NULL,3,10000,point,AUDIO_E_ARGUMENT);
    inverse_rejected(&r,0,10000,point,AUDIO_E_ARGUMENT);
    assert(audio_radio_unproject(&r,3,10000,point,NULL)==AUDIO_E_ARGUMENT);
    r.sequence=0;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.observed_us=0;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.interval_ticks=65536;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.remote_tick=AUDIO_RADIO_MASK+1;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.local_tick=AUDIO_RADIO_MASK+1;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.local_fine_us=125;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.role=2;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);r=ref();
    r.role=0;inverse_rejected(&r,3,10000,point,AUDIO_E_DATA);
    r.remote_tick=r.local_tick;r.local_fine_us=0;point.fine_us=37;
    assert(audio_radio_unproject(&r,3,10000,point,&out)==AUDIO_OK &&
           out.coarse==point.coarse && out.fine_us==37);
}

static void inverse_fine_phase_boundaries(void)
{
    static const int32_t edges[]={-8001,-8000,-7999,-1,0,1,7999,8000,8001};
    const uint64_t cycle=(UINT64_C(1)<<30)*125u;
    audio_radio_reference r=ref();
    r.local_tick=1;r.remote_tick=AUDIO_RADIO_MASK-1u;
    for(size_t i=0;i<sizeof(edges)/sizeof(edges[0]);++i) {
        int32_t ticks=edges[i];
        uint32_t local=(r.local_tick+(uint32_t)ticks)&AUDIO_RADIO_MASK;
        for(uint16_t from=0;from<125u;++from)for(uint16_t to=0;to<125u;++to) {
            r.local_fine_us=from;
            audio_radio_instant point={local,to},out;
            int64_t offset=(int64_t)ticks*125+to-from;
            if(offset < -1000000 || offset > 1000000) {
                inverse_rejected(&r,3,10000,point,AUDIO_E_ARGUMENT);
            } else {
                uint64_t expected=(cycle+(uint64_t)((int64_t)r.remote_tick*125+offset))%cycle;
                assert(audio_radio_unproject(&r,3,10000,point,&out)==AUDIO_OK);
                assert(out.coarse==expected/125u && out.fine_us==expected%125u);
            }
        }
    }
}

static void g_identity_boundaries(void)
{
    static const int32_t edges[]={-0x20000000,-0x1fffffff,-8001,-8000,-7999,0,7999,8000,8001,0x1fffffff};
    audio_radio_reference r=ref();
    r.role=0;
    r.local_fine_us=0;
    for(unsigned wrap=0;wrap<2;++wrap) {
        r.local_tick=wrap?AUDIO_RADIO_MASK-1u:1u;
        r.remote_tick=r.local_tick;
        for(size_t i=0;i<sizeof(edges)/sizeof(edges[0]);++i) {
            uint32_t coarse=(r.local_tick+(uint32_t)edges[i])&AUDIO_RADIO_MASK;
            for(uint16_t fine=0;fine<125u;++fine) {
                audio_radio_instant local={coarse,fine},out;
                int64_t distance=(int64_t)edges[i]*125+fine;
                if(distance < -1000000 || distance > 1000000) {
                    inverse_rejected(&r,3,110000,local,AUDIO_E_ARGUMENT);
                } else {
                    assert(audio_radio_unproject(&r,3,110000,local,&out)==AUDIO_OK);
                    assert(out.coarse==local.coarse && out.fine_us==local.fine_us);
                }
            }
        }
    }
    audio_radio_instant local={r.local_tick,1};
    inverse_rejected(&r,2,10000,local,AUDIO_E_STALE);
    inverse_rejected(&r,3,110001,local,AUDIO_E_STALE);
    ++r.local_fine_us;
    inverse_rejected(&r,3,10000,local,AUDIO_E_DATA);
}

int main(void)
{
    audio_radio_reference r=ref();audio_radio_instant out;
    assert(audio_radio_project(&r,3,10000,1,2,&out)==AUDIO_OK && out.coarse==3 && out.fine_us==1);
    rejected(&r,2,10000,1,2,AUDIO_E_STALE);
    rejected(&r,3,9999,1,2,AUDIO_E_STALE);
    rejected(&r,3,110001,1,2,AUDIO_E_STALE);
    assert(audio_radio_project(&r,3,110000,1,2,&out)==AUDIO_OK);
    rejected(&r,3,10000,r.remote_tick,0,AUDIO_E_ARGUMENT);
    rejected(&r,3,10000,r.remote_tick-1,0,AUDIO_E_ARGUMENT);
    rejected(&r,3,10000,(r.remote_tick+0x20000000u)&AUDIO_RADIO_MASK,0,AUDIO_E_ARGUMENT);
    rejected(&r,3,10000,0x40000000,0,AUDIO_E_ARGUMENT);
    rejected(&r,3,10000,1,0x1000000,AUDIO_E_ARGUMENT);
    uint32_t edge=(r.remote_tick+8000)&AUDIO_RADIO_MASK;
    assert(audio_radio_project(&r,3,10000,edge,0,&out)==AUDIO_OK);
    rejected(&r,3,10000,edge,1,AUDIO_E_ARGUMENT);
    rejected(&r,3,10000,(edge+1)&AUDIO_RADIO_MASK,0,AUDIO_E_ARGUMENT);
    r.local_fine_us=125;rejected(&r,3,10000,1,0,AUDIO_E_DATA);r=ref();
    r.local_tick=0x40000000;rejected(&r,3,10000,1,0,AUDIO_E_DATA);r=ref();
    r.interval_ticks=0;rejected(&r,3,10000,1,0,AUDIO_E_DATA);r=ref();
    r.sequence=0;rejected(&r,3,10000,1,0,AUDIO_E_DATA);r=ref();
    r.observed_us=0;rejected(&r,3,0,1,0,AUDIO_E_DATA);r=ref();
    r.role=0;rejected(&r,3,10000,1,0,AUDIO_E_DATA);
    r.local_tick=r.remote_tick;r.local_fine_us=0;
    assert(audio_radio_project(&r,3,10000,1,0,&out)==AUDIO_OK && out.coarse==1 && !out.fine_us);
    /* Independent microsecond modulo oracle, including all fine phases and
     * many coarse wraps, carries, and bounded delayed endpoints. */
    uint32_t seed=0x3863;
    for(unsigned n=0;n<20000;n++) {
        r=ref();seed=1664525u*seed+1013904223u;r.remote_tick=seed&AUDIO_RADIO_MASK;
        seed=1664525u*seed+1013904223u;r.local_tick=seed&AUDIO_RADIO_MASK;
        r.local_fine_us=(uint16_t)(n%125);
        uint32_t ticks=1+n%4000,delay=(n*127)%400000;
        uint32_t instant=(r.remote_tick+ticks)&AUDIO_RADIO_MASK;
        uint64_t absolute=((uint64_t)r.local_tick*125+r.local_fine_us+(uint64_t)ticks*125+delay)%((UINT64_C(1)<<30)*125);
        assert(audio_radio_project(&r,3,10000,instant,delay,&out)==AUDIO_OK);
        assert(out.coarse==absolute/125 && out.fine_us==absolute%125);
        audio_radio_instant back;
        assert(audio_radio_unproject(&r,3,10000,out,&back)==AUDIO_OK);
        assert(back.coarse==((instant+delay/125)&AUDIO_RADIO_MASK) && back.fine_us==delay%125);
    }
    inverse();
    inverse_fine_phase_boundaries();
    g_identity_boundaries();
    puts("Radio reference arithmetic PASS; no dispatch/latency/airtime proof");return 0;
}
