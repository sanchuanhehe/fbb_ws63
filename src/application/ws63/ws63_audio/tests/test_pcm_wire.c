/* Standard byte vectors and policy isolation, not radio/PCM hardware proof. */
#include "ws63_audio.h"
#include "audio_service_config.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static const uint8_t stereo5[]={1,1,7,2,1,2,3,9,1,0x18,0,0,0,0,0,0,0,
    4,1,1,5,1,1,6,2,0xa0,5,7,1,0};
static const uint8_t peer48[]={1,2,0x80,0,2,1,4,3,1,2,4,1,2,5,1,1,6,2,0xa0,5};
static unsigned admitted;
static void admit(void *user,const audio_as_configuration *candidate,audio_as_outcome *out)
{ (void)user;(void)candidate;(void)out;++admitted; }
static int same(const audio_pcm_format *a,const audio_pcm_format *b)
{
    return a->sample_rate_hz==b->sample_rate_hz && a->interval_us==b->interval_us &&
        a->sdu_bytes==b->sdu_bytes && a->bits==b->bits && a->channels==b->channels &&
        a->signed_samples==b->signed_samples && a->little_endian==b->little_endian;
}
static void vector_and_bounds(void)
{
    audio_pcm_format f={48000,5000,1440,24,2,1,1},decoded;
    uint8_t out[32];size_t length=0;
    assert(audio_pcm_encode_config(&f,out+1,30,&length)==AUDIO_OK && length==30);
    assert(!memcmp(out+1,stereo5,30));
    assert(audio_pcm_decode_config(stereo5,sizeof(stereo5),&decoded)==AUDIO_OK && same(&f,&decoded));
    assert(audio_pcm_validate(&f)==AUDIO_E_UNSUPPORTED);
    for(size_t cap=0;cap<30;cap++) {
        memset(out,0xa5,sizeof(out));length=123;
        assert(audio_pcm_encode_config(&f,out+1,cap,&length)==AUDIO_E_QUEUE_FULL && length==123);
        for(size_t i=0;i<sizeof(out);i++)assert(out[i]==0xa5);
    }
    assert(audio_pcm_encode_config(&f,out+1,30,&length)==AUDIO_OK && out[0]==0xa5 && out[31]==0xa5);
    /* Same standard SDU bytes with one None-Location channel means10ms,
     * not5ms. Length/rate/depth/channel jointly determine duration. */
    uint8_t mono[30];memcpy(mono,stereo5,30);mono[9]=0;
    f=(audio_pcm_format){48000,10000,1440,24,1,1,1};
    assert(audio_pcm_decode_config(mono,30,&decoded)==AUDIO_OK && same(&f,&decoded));
    assert(audio_pcm_encode_config(&f,out,30,&length)==AUDIO_OK && !memcmp(out,mono,30));
    memcpy(mono,stereo5,30);mono[25]=0xd0;mono[26]=2;
    f=(audio_pcm_format){48000,2500,720,24,2,1,1};
    assert(audio_pcm_decode_config(mono,30,&decoded)==AUDIO_OK && same(&f,&decoded));
    memcpy(mono,stereo5,30);mono[25]=0x40;mono[26]=0x0b;
    f=(audio_pcm_format){48000,10000,2880,24,2,1,1};
    assert(audio_pcm_decode_config(mono,30,&decoded)==AUDIO_OK && same(&f,&decoded));
    /* Codec lengths are independent of current640/1440 pools and DLI max4095. */
    f=(audio_pcm_format){16000,1365000,65520,24,1,1,1};
    assert(audio_pcm_encode_config(&f,out,30,&length)==AUDIO_OK);
    assert(audio_pcm_decode_config(out,30,&decoded)==AUDIO_OK && same(&f,&decoded));
}
static void selected_matrix(void)
{
    const uint32_t rates[]={16000,48000},periods[]={2500,5000,10000,20000};
    const uint8_t depths[]={16,24,32};
    for(size_t a=0;a<2;a++)for(size_t b=0;b<3;b++)for(uint8_t ch=1;ch<=2;ch++)for(size_t p=0;p<4;p++) {
        uint32_t bytes=rates[a]/1000u*periods[p]/1000u*depths[b]/8u*ch;
        audio_pcm_format f={rates[a],periods[p],(uint16_t)bytes,depths[b],ch,1,1},decoded;
        uint8_t encoded[30];size_t n=0;
        assert(audio_pcm_encode_config(&f,encoded,sizeof(encoded),&n)==AUDIO_OK && n==30);
        assert(encoded[2]==(a?7:2) && encoded[5]==b+1 && encoded[9]==(ch==2?0x18:0));
        assert(audio_pcm_decode_config(encoded,n,&decoded)==AUDIO_OK && same(&f,&decoded));
    }
}
static void malformed_and_transactional(void)
{
    audio_pcm_format out,before;
    uint8_t bad[64];
    for(size_t n=0;n<30;n++) {
        memset(&out,0xa5,sizeof(out));before=out;
        assert(audio_pcm_decode_config(stereo5,n,&out)!=AUDIO_OK && !memcmp(&out,&before,sizeof(out)));
    }
    const struct { unsigned pos;uint8_t value; } corrupt[]={
        {2,6},{5,0},{5,4},{7,8},{8,0},{9,1},{9,2},{9,0x19},{10,1},
        {19,0},{22,0},{29,1},{25,0},{26,0},{25,0xa1},{26,0xff}
    };
    for(size_t i=0;i<sizeof(corrupt)/sizeof(*corrupt);i++) {
        memcpy(bad,stereo5,30);bad[corrupt[i].pos]=corrupt[i].value;
        memset(&out,0xa5,sizeof(out));before=out;
        assert(audio_pcm_decode_config(bad,30,&out)!=AUDIO_OK && !memcmp(&out,&before,sizeof(out)));
    }
    memcpy(bad,stereo5,30);memcpy(bad+30,stereo5,3);
    assert(audio_pcm_decode_config(bad,33,&out)==AUDIO_E_DATA);
    memcpy(bad,stereo5,30);bad[30]=8;bad[31]=1;bad[32]=1;
    assert(audio_pcm_decode_config(bad,33,&out)==AUDIO_E_UNSUPPORTED);
    /* TLV order is irrelevant, while channel meaning and field identity are not. */
    memcpy(bad,stereo5+3,27);memcpy(bad+27,stereo5,3);
    assert(audio_pcm_decode_config(bad,30,&out)==AUDIO_OK && out.interval_us==5000);
    audio_pcm_format f={48000,5000,1440,24,2,1,1};
    const audio_pcm_format unsupported[]={
        {44100,10000,1764,16,2,1,1},{48000,5000,1920,24,2,1,1},
        {48000,5001,1440,24,2,1,1},{48000,5000,1440,24,2,0,1},
        {48000,5000,1440,24,2,1,0},{48000,5000,2160,24,3,1,1}
    };
    for(size_t i=0;i<sizeof(unsupported)/sizeof(*unsupported);i++) {
        memset(bad,0xa5,sizeof(bad));size_t n=999;
        assert(audio_pcm_encode_config(&unsupported[i],bad,sizeof(bad),&n)==AUDIO_E_UNSUPPORTED && n==999);
        for(size_t j=0;j<sizeof(bad);j++)assert(bad[j]==0xa5);
    }
    assert(audio_pcm_encode_config(NULL,bad,30,(size_t[]){0})==AUDIO_E_ARGUMENT);
    assert(audio_pcm_encode_config(&f,NULL,30,(size_t[]){0})==AUDIO_E_ARGUMENT);
}
static void peer_and_local_policy(void)
{
    audio_pcm_format f={48000,5000,1440,24,2,1,1};
    assert(audio_pcm_check_peer(peer48,sizeof(peer48),&f)==AUDIO_OK);
    uint8_t bad[20];
    const struct { unsigned pos;uint8_t value; } missing[]={
        {2,4},{6,2},{9,1},{12,1},{15,0},{18,0x9f},{19,4}
    };
    for(size_t i=0;i<sizeof(missing)/sizeof(*missing);i++) {
        memcpy(bad,peer48,20);bad[missing[i].pos]=missing[i].value;
        assert(audio_pcm_check_peer(bad,20,&f)==AUDIO_E_UNSUPPORTED);
    }
    memcpy(bad,peer48,20);bad[15]=2;
    assert(audio_pcm_check_peer(bad,20,&f)==AUDIO_OK);
    size_t n=0;assert(audio_pcm_encode_capability(bad,sizeof(bad),&n)==AUDIO_OK && n==20);
    assert(bad[2]==4 && bad[6]==2 && bad[9]==1 && bad[18]==0x80 && bad[19]==2);
    assert(audio_pcm_check_peer(bad,n,&f)==AUDIO_E_UNSUPPORTED);
    assert(audio_pcm_validate(&f)==AUDIO_E_UNSUPPORTED);
    /* A valid, short48k16/mono wire format fits the old320B capacity, but is
     * still refused by actual CONFIGURE policy before publishing state. */
    f=(audio_pcm_format){48000,3000,288,16,1,1,1};
    uint8_t request[37]={1,0,0,0,0,0,30};n=0;
    assert(audio_pcm_encode_config(&f,request+7,30,&n)==AUDIO_OK && n==30);
    audio_pcm_format decoded;size_t used=0;
    assert(audio_as_decode_pcm_item(request,sizeof(request),&decoded,&used)==AUDIO_OK && same(&f,&decoded));
    audio_as_configuration current={.present=4,.metadata_length=1,.metadata={3}},next;
    audio_as_outcome outcome;
    assert(audio_as_plan_configure(&current,320,request,sizeof(request),&next,&outcome)==AUDIO_OK);
    assert(outcome.code==5 && outcome.length==1 && outcome.information[0]==2 && !memcmp(&next,&current,sizeof(next)));
    static const uint8_t qos[]={2,0,2,1,1,0,0xb8,0x0b,0,0x20,1,0,20,0,60,0};
    static const uint8_t metadata[]={3,1,4,1,0,0,0,2,1,1,3,2,1,7};
    uint8_t full[67];memcpy(full,request,37);memcpy(full+37,qos,16);memcpy(full+53,metadata,14);
    audio_as_configuration empty={0};
    assert(audio_as_plan_configure_checked(&empty,640,full,sizeof(full),&next,&outcome,admit,NULL)==AUDIO_OK);
    assert(outcome.code==5 && outcome.information[0]==2 && !admitted && !memcmp(&next,&empty,sizeof(next)));
    uint8_t output[80];n=999;audio_as_sle_qos q={.interval_us=3000,.maximum_sdu=288,.transport_ms=20,.buffer_ms=60};
    assert(audio_as_encode_pcm_configuration(&f,&q,7,output,sizeof(output),&n)==AUDIO_E_UNSUPPORTED && n==999);
}
int main(void)
{
    vector_and_bounds();selected_matrix();malformed_and_transactional();peer_and_local_policy();
    puts("PCM wire vectors/policy isolation PASS; no radio or local high-format capability claim");return 0;
}
