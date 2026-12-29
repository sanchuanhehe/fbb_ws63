#include "audio_iob_collect.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
int main(void)
{
    audio_iob_collect_point a={.counter=100,.earliest_us=1000000,.latest_us=1000140,.start={12345,0}},b=a;
    audio_iob_collect_deviation d;
    for(unsigned phase=0;phase<3;phase++)for(unsigned elapsed=0;elapsed<4;elapsed++) {
        uint64_t groups=elapsed?elapsed==1?300u:elapsed==2?8640000u:13421773u:0;
        int shift=phase==0?0:phase==1?1:-1;
        b.counter=a.counter+groups;b.start.coarse=(uint32_t)((a.start.coarse+groups*80u+(uint32_t)shift)&AUDIO_RADIO_MASK);
        b.earliest_us=a.earliest_us+groups*10000u+(uint64_t)(int64_t)(shift*125);
        b.latest_us=b.earliest_us+140;
        assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_OK && d.lower_us==-140 && d.upper_us==140 && d.phase_us==shift*125);
        b.earliest_us+=1000;b.latest_us+=1000;
        assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_OK && d.lower_us==860 && d.upper_us==1140);
    }
    b=a;b.counter++;b.start.coarse+=80;b.earliest_us+=10000-1500;b.latest_us=b.earliest_us+100;
    assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_OK && d.lower_us==-1640 && d.upper_us==-1400);
    audio_iob_collect_deviation saved=d;
    b.counter=a.counter-1;assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_E_STALE && !memcmp(&d,&saved,sizeof(d)));
    b=a;b.start.coarse+=80;assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_E_UNSUPPORTED && !memcmp(&d,&saved,sizeof(d)));
    b=a;b.start.fine_us=1;assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_E_UNSUPPORTED);
    b=a;b.counter++;b.start.coarse+=80;a.earliest_us=UINT64_MAX-200;a.latest_us=UINT64_MAX-100;
    assert(audio_iob_collect_compare(&a,&b,80,&d)==AUDIO_E_DATA && !memcmp(&d,&saved,sizeof(d)));
    assert(audio_iob_collect_compare(NULL,&b,80,&d)==AUDIO_E_ARGUMENT);
    assert(audio_iob_collect_compare(&a,&b,0,&d)==AUDIO_E_ARGUMENT);
    union { audio_iob_collect_point point;audio_iob_collect_deviation deviation; } u;memset(&u,0,sizeof(u));u.point=b;
    audio_iob_collect_point copy=u.point;assert(audio_iob_collect_compare(&u.point,&b,80,&u.deviation)==AUDIO_E_ARGUMENT && !memcmp(&u.point,&copy,sizeof(copy)));
    /* One negative tick in the same group wraps the 30-bit tick axis.
     * Translated zero is invalid, exactly one is valid. */
    a=(audio_iob_collect_point){0,125,126,{0,0}};
    b=(audio_iob_collect_point){0,1,2,{AUDIO_RADIO_MASK,0}};
    assert(audio_iob_collect_compare(&a,&b,2,&d)==AUDIO_E_DATA && !memcmp(&d,&saved,sizeof(d)));
    ++a.earliest_us;
    assert(audio_iob_collect_compare(&a,&b,2,&d)==AUDIO_OK && d.expected_earliest_us==1 &&
           d.expected_latest_us==1 && d.phase_us==-125 && d.lower_us==0 && d.upper_us==1);
    saved=d;
    assert(audio_iob_collect_compare(&a,&b,1,&d)==AUDIO_E_UNSUPPORTED && !memcmp(&d,&saved,sizeof(d)));
    /* Both signs accept INT64_MAX magnitude, reject one beyond it. */
    a=b=(audio_iob_collect_point){0,1,1,{0,0}};
    b.earliest_us=b.latest_us=(uint64_t)INT64_MAX+1u;
    assert(audio_iob_collect_compare(&a,&b,1,&d)==AUDIO_OK && d.upper_us==INT64_MAX);
    assert(audio_iob_collect_compare(&b,&a,1,&d)==AUDIO_OK && d.lower_us==-INT64_MAX);
    saved=d;
    ++b.latest_us;
    assert(audio_iob_collect_compare(&a,&b,1,&d)==AUDIO_E_DATA && !memcmp(&d,&saved,sizeof(d)));
    assert(audio_iob_collect_compare(&b,&a,1,&d)==AUDIO_E_DATA && !memcmp(&d,&saved,sizeof(d)));
    puts("Already-projected group compare: phase changes separate,30bit wrap/24h+, local jumps, overflow/alias leave output intact; not physical drift/calibration.");
}
