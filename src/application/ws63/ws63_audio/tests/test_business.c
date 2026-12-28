#include "audio_business.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_business_contract target(void)
{
    audio_business_contract c={.schema_version=1,.revision=1,.required_bandwidth_mhz=4,
        .security_required=1,.quality_locked=1};
    c.direction[0]=(audio_business_direction){.enabled=1,.sample_rate_hz=48000,
        .valid_bits=24,.channels=2,.signed_samples=1,.little_endian=1,
        .period_us={5000,2500},.preferred_period_us=5000,.period_count=2,
        .deadline_us=30000,.playout_target_us=20000,.burst_sdu_limit=1,
        .interruption_budget_us=0};
    c.direction[1]=c.direction[0];return c;
}
static void unchanged(audio_business_contract c,audio_business_reason reason)
{
    audio_business_plan p,before;memset(&p,0xa5,sizeof(p));before=p;
    audio_business_error e;
    assert(audio_business_prepare(&c,&p,&e)!=AUDIO_OK && e.reason==reason);
    assert(!memcmp(&p,&before,sizeof(p)));
    uint8_t b[AUDIO_BUSINESS_CANONICAL_BYTES],prior[sizeof(b)];memset(b,0x5a,sizeof(b));memcpy(prior,b,sizeof(b));
    size_t n=17;assert(audio_business_encode(&c,b,sizeof(b),&n)!=AUDIO_OK);
    assert(n==17 && !memcmp(b,prior,sizeof(b)));
}
int main(void)
{
    audio_business_contract c=target();audio_business_plan p;audio_business_error e;
    assert(audio_business_prepare(&c,&p,&e)==AUDIO_OK && e.reason==AUDIO_BUSINESS_VALID);
    assert(p.duplex_payload_bits_per_second==4608000);
    for(unsigned d=0;d<2;d++) {
        assert(p.direction[d].payload_bits_per_second==2304000);
        assert(p.direction[d].payload_bytes_per_second==288000);
        assert(p.direction[d].period[0].samples_per_channel==120 && p.direction[d].period[0].sdu_bytes==720);
        assert(p.direction[d].period[1].samples_per_channel==240 && p.direction[d].period[1].sdu_bytes==1440);
        assert(p.direction[d].burst_bytes_max==1440 && p.direction[d].max_sdu_bytes==1440);
    }
    /* Canonical ordering ignores unused storage and C padding, not direction. */
    uint8_t a[AUDIO_BUSINESS_CANONICAL_BYTES+1],b[sizeof(a)];size_t na=0,nb=0;
    memset(a,0x7d,sizeof(a));assert(audio_business_encode(&c,a,sizeof(a),&na)==AUDIO_OK);
    assert(na==AUDIO_BUSINESS_CANONICAL_BYTES && a[na]==0x7d);
    c.direction[0].period_us[0]=2500;c.direction[0].period_us[1]=5000;c.direction[0].period_us[3]=UINT32_MAX;
    assert(audio_business_encode(&c,b,sizeof(b),&nb)==AUDIO_OK && na==nb && !memcmp(a,b,na));
    assert(a[0]==1 && a[4]==1 && a[8]==4 && a[9]==1 && a[10]==1);
    c=target();c.direction[1].enabled=0;c.direction[0].burst_sdu_limit=3;
    assert(audio_business_prepare(&c,&p,&e)==AUDIO_OK && p.duplex_payload_bits_per_second==2304000);
    assert(p.direction[0].burst_bytes_max==4320 && !p.direction[1].period_count && !p.normalized.direction[1].sample_rate_hz);
    /* Asymmetric demand, direction swap, and rate independent of payload value. */
    c.direction[1]=(audio_business_direction){.enabled=1,.sample_rate_hz=16000,.valid_bits=16,.channels=1,
        .signed_samples=1,.little_endian=1,.period_us={10000,20000},.preferred_period_us=10000,.period_count=2,
        .deadline_us=100000,.playout_target_us=60000,.burst_sdu_limit=1};
    assert(audio_business_prepare(&c,&p,&e)==AUDIO_OK && p.duplex_payload_bits_per_second==2560000);
    assert(p.direction[1].period[0].sdu_bytes==320 && p.direction[1].period[1].sdu_bytes==640);
    audio_business_direction swap=c.direction[0];c.direction[0]=c.direction[1];c.direction[1]=swap;
    assert(audio_business_prepare(&c,&p,&e)==AUDIO_OK && p.direction[0].payload_bits_per_second==256000);
    assert(p.direction[1].payload_bits_per_second==2304000);
    c=target();c.direction[0].period_us[0]=1000;c.direction[0].period_us[1]=10000;c.direction[0].preferred_period_us=10000;
    assert(audio_business_prepare(&c,&p,&e)==AUDIO_OK && p.direction[0].period[0].sdu_bytes==288 && p.direction[0].period[1].sdu_bytes==2880);
    c=target();c.schema_version=3;unchanged(c,AUDIO_BUSINESS_BAD_VERSION);
    c=target();c.direction[0].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;unchanged(c,AUDIO_BUSINESS_BAD_VERSION);
    c=target();c.quality_locked=0;unchanged(c,AUDIO_BUSINESS_BAD_CONTRACT);
    c=target();c.required_bandwidth_mhz=3;unchanged(c,AUDIO_BUSINESS_BAD_CONTRACT);
    c=target();c.direction[0].enabled=c.direction[1].enabled=0;unchanged(c,AUDIO_BUSINESS_BAD_CONTRACT);
    c=target();c.direction[1].period_us[1]=5000;unchanged(c,AUDIO_BUSINESS_BAD_PERIOD);
    c=target();c.direction[0].period_count=5;unchanged(c,AUDIO_BUSINESS_BAD_PERIOD);
    c=target();c.direction[0].preferred_period_us=10000;unchanged(c,AUDIO_BUSINESS_BAD_PERIOD);
    c=target();c.direction[0].burst_sdu_limit=0;unchanged(c,AUDIO_BUSINESS_BAD_PERIOD);
    c=target();c.direction[0].sample_rate_hz=44100;unchanged(c,AUDIO_BUSINESS_FRACTIONAL_SAMPLE);
    c=target();c.direction[0].sample_rate_hz=4000000000u;c.direction[0].period_us[0]=4000000000u;
    c.direction[0].preferred_period_us=4000000000u;unchanged(c,AUDIO_BUSINESS_OVERFLOW);
    c=target();c.direction[0].valid_bits=20;unchanged(c,AUDIO_BUSINESS_BAD_FORMAT);
    c=target();c.direction[0].playout_target_us=c.direction[0].deadline_us;unchanged(c,AUDIO_BUSINESS_BAD_DEADLINE);
    c=target();size_t n=19;assert(audio_business_encode(&c,b,111,&n)==AUDIO_E_RESOURCE && n==19);
    assert(audio_business_prepare(NULL,&p,&e)==AUDIO_E_ARGUMENT);
    c=target();c.schema_version=AUDIO_BUSINESS_RECEIVE_VERSION;
    for(unsigned d=0;d<2;d++)c.direction[d].playout_origin=AUDIO_PLAYOUT_FROM_COMPLETION;
    uint8_t v2[AUDIO_BUSINESS_RECEIVE_CANONICAL_BYTES+1];memset(v2,0x71,sizeof(v2));size_t n2=0;
    assert(audio_business_prepare(&c,&p,&e)==AUDIO_OK && p.normalized.direction[0].playout_origin==1);
    assert(audio_business_encode(&c,v2,sizeof(v2),&n2)==AUDIO_OK && n2==120 && v2[n2]==0x71);
    assert(v2[0]==2 && v2[60]==1 && v2[112]==1); /* header +48/52 byte directions */
    c.direction[0].playout_origin=2;unchanged(c,AUDIO_BUSINESS_BAD_VERSION);
    /* Preparation must not widen the currently deployed PCM admission. */
    audio_pcm_format unsupported={48000,5000,1440,24,2,1,1};
    assert(audio_pcm_validate(&unsupported)==AUDIO_E_UNSUPPORTED);
    printf("business-v1: 48k24 stereo 5ms=1440B, 2.5ms=720B, duplex=4608000bit/s; demand only, NOT radio admission\n");
    printf("canonical_target_hex=");c=target();assert(audio_business_encode(&c,a,sizeof(a),&na)==AUDIO_OK);
    for(size_t i=0;i<na;i++)printf("%02x",a[i]);
    puts("");return 0;
}
