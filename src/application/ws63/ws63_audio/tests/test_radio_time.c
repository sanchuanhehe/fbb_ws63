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
    }
    puts("Radio reference arithmetic PASS; no dispatch/latency/airtime proof");return 0;
}
