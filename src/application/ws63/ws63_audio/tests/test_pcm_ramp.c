/* Independent scalar ramp vectors; no transport or application RX success. */
#include "audio_pcm_pattern.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

/* Does not call the production generator, layout or modular inverse. */
static void independent(const audio_pcm_format *f,uint64_t base,uint64_t frame,uint8_t *out)
{
    unsigned bytes=f->bits/8u;
    uint64_t samples=(uint64_t)f->sample_rate_hz*f->interval_us/1000000u;
    uint64_t scalar=(base+frame*samples)*f->channels;
    for(size_t i=0;i<f->sdu_bytes;i+=bytes,++scalar)
        for(unsigned b=0;b<bytes;b++)out[i+b]=(uint8_t)(scalar>>(8u*b));
}
/* Keep the reference scalar 64-bit. Check all four byte alignments,
 * odd sample counts, pair rollover and the last representable sample. */
static void scalar_boundaries(unsigned offset)
{
    static uint8_t expected[1440];
    _Alignas(4) static uint8_t storage[1448];
    const audio_pcm_format cases[]={
        {1000,2000,4,16,1,1,1},{1000,3000,6,16,1,1,1},{1000,2000,8,16,2,1,1},
        {16000,10000,320,16,1,1,1},{16000,10000,640,16,2,1,1},
        {48000,10000,1440,24,1,1,1},{48000,5000,1440,24,2,1,1},
        {16000,10000,640,32,1,1,1},{16000,10000,1280,32,2,1,1}
    };
    for(size_t i=0;i<sizeof(cases)/sizeof(*cases);i++) {
        const audio_pcm_format *f=&cases[i];
        const size_t n=f->sdu_bytes;
        const uint64_t last=UINT64_MAX/f->channels-n/(f->bits/8u)/f->channels+1u;
        const uint64_t bases[]={0,0xfffeu/f->channels,0xffffu/f->channels,0xffffffu/f->channels,
                                UINT32_MAX/f->channels,UINT64_C(1)<<55,last};
        uint8_t *p=storage+offset;
        size_t at=7;
        memset(storage,0x53,sizeof(storage));
        assert(audio_pcm_generate_frame(f,AUDIO_PCM_RAMP,0,last+1,p,n)==AUDIO_E_ARGUMENT);
        assert(audio_pcm_verify_frame(f,AUDIO_PCM_RAMP,0,last+1,p,n,&at)==AUDIO_E_ARGUMENT && at==7);
        assert(audio_pcm_generate_frame(f,AUDIO_PCM_RAMP,0,last,p,n-1)==AUDIO_E_QUEUE_FULL);
        assert(audio_pcm_verify_frame(f,AUDIO_PCM_RAMP,0,last,p,n-1,&at)==AUDIO_E_ARGUMENT && at==7);
        for(size_t k=0;k<sizeof(storage);k++)assert(storage[k]==0x53);
        for(size_t j=0;j<sizeof(bases)/sizeof(*bases);j++) {
            independent(f,bases[j],0,expected);
            assert(audio_pcm_generate_frame(f,AUDIO_PCM_RAMP,0x11223344,bases[j],p,n)==AUDIO_OK);
            assert(storage[0]==0x53 && p[-1]==0x53 && p[n]==0x53 && !memcmp(p,expected,n));
            assert(audio_pcm_verify_frame(f,AUDIO_PCM_RAMP,0,bases[j],p,n,&at)==AUDIO_OK && at==SIZE_MAX);
        }
        for(size_t k=0;k<n;k++) {
            p[k]^=1;
            if(k+1<n)p[k+1]^=0x80;
            assert(audio_pcm_verify_frame(f,AUDIO_PCM_RAMP,0,last,p,n,&at)==AUDIO_E_DATA && at==k);
            p[k]^=1;
            if(k+1<n)p[k+1]^=0x80;
        }
    }
}
static void formats_and_wraps(void)
{
    static uint8_t pcm[2880];
    const struct { audio_pcm_format format;uint32_t mask; } cases[]={
        {{16000,10000,320,16,1,1,1},2047},{{16000,20000,640,16,1,1,1},1023},
        {{48000,10000,1440,24,1,1,1},524287},{{48000,5000,1440,24,2,1,1},524287},
        {{48000,2500,720,24,2,1,1},1048575},{{16000,10000,640,32,1,1,1},134217727},
        {{1000000,1,4,32,1,1,1},UINT32_MAX}
    };
    for(size_t i=0;i<sizeof(cases)/sizeof(*cases);i++) {
        const audio_pcm_format *f=&cases[i].format;uint32_t mask=123;
        assert(audio_pcm_ramp_frame_mask(f,&mask)==AUDIO_OK && mask==cases[i].mask);
        uint64_t frames[]={0,1,65535,65536,mask-1u,mask,(uint64_t)mask+1u,(uint64_t)mask+3u};
        for(size_t j=0;j<sizeof(frames)/sizeof(*frames);j++) {
            independent(f,0x8002,frames[j],pcm);uint32_t frame=123;
            assert(audio_pcm_ramp_identify(f,0x8002,pcm,f->sdu_bytes,&frame)==AUDIO_OK && frame==(frames[j]&mask));
        }
        if(f->sdu_bytes>=320) {
            independent(f,0x1001,0,pcm);uint32_t frame=123;
            assert(audio_pcm_ramp_identify(f,0x8002,pcm,f->sdu_bytes,&frame)==AUDIO_E_DATA && frame==123);
        }
    }
    /* Full-width24bit channel lanes, not16bit words or padded32bit slots. */
    audio_pcm_format f={48000,5000,1440,24,2,1,1};
    independent(&f,0x8002,0,pcm);
    static const uint8_t expected[]={4,0,1,5,0,1,6,0,1,7,0,1};
    assert(!memcmp(pcm,expected,sizeof(expected)));
}
static void bad_and_transactional(void)
{
    static uint8_t pcm[1440];audio_pcm_format f={48000,5000,1440,24,2,1,1};
    independent(&f,0x8002,70000,pcm);
    for(size_t i=0;i<sizeof(pcm);i++) {
        uint32_t frame=0x12345678;pcm[i]^=0x80;
        assert(audio_pcm_ramp_identify(&f,0x8002,pcm,sizeof(pcm),&frame)==AUDIO_E_DATA && frame==0x12345678);
        pcm[i]^=0x80;
    }
    uint32_t frame=99;
    assert(audio_pcm_ramp_identify(&f,0x8002,pcm,1439,&frame)==AUDIO_E_ARGUMENT && frame==99);
    assert(audio_pcm_ramp_identify(&f,0x8002,pcm,1441,&frame)==AUDIO_E_ARGUMENT && frame==99);
    assert(audio_pcm_ramp_identify(&f,UINT64_MAX,pcm,1440,&frame)==AUDIO_E_ARGUMENT && frame==99);
    assert(audio_pcm_ramp_identify(&f,0,pcm,1440,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_ramp_identify(&f,0,NULL,1440,&frame)==AUDIO_E_ARGUMENT && frame==99);
    assert(audio_pcm_ramp_frame_mask(NULL,&frame)==AUDIO_E_ARGUMENT && frame==99);
    assert(audio_pcm_ramp_frame_mask(&f,NULL)==AUDIO_E_ARGUMENT);
    f.sdu_bytes=1920;
    assert(audio_pcm_ramp_frame_mask(&f,&frame)==AUDIO_E_UNSUPPORTED && frame==99);
    f=(audio_pcm_format){48000,5000,1440,24,2,1,0};
    assert(audio_pcm_ramp_identify(&f,0,pcm,1440,&frame)==AUDIO_E_UNSUPPORTED && frame==99);
}
int main(void)
{
    formats_and_wraps();bad_and_transactional();
    for(unsigned offset=1;offset<=4;offset++)scalar_boundaries(offset);
    puts("compact ramp index/byte/wrap models PASS; no wire sequence, session or hardware claim");return 0;
}
