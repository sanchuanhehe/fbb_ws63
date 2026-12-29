#include "ws63_audio.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_pcm_format high(uint32_t period)
{
    audio_pcm_format f={48000,period,(uint16_t)(period*288u/1000u),24,2,1,1};return f;
}

int main(void)
{
    static uint8_t buffer[2880+32],whole[2880],part[1440];
    audio_pcm_layout layout;audio_pcm_format f=high(5000);size_t mismatch;
    assert(audio_pcm_measure_layout(&f,&layout)==AUDIO_OK && layout.samples_per_channel==240 &&
        layout.sample_bytes==3 && layout.channels==2 && layout.frame_bytes==1440);
    /* New layout/generation is not an advertised/accepted configuration. */
    assert(audio_pcm_validate(&f)==AUDIO_E_UNSUPPORTED);
    for(unsigned pattern=0;pattern<=AUDIO_PCM_SINE;pattern++) {
        memset(buffer,0xa5,sizeof(buffer));mismatch=0;
        assert(audio_pcm_generate_frame(&f,(audio_pcm_pattern)pattern,0x1234,100,buffer+16,1440)==AUDIO_OK);
        for(unsigned i=0;i<16;i++)assert(buffer[i]==0xa5 && buffer[1456+i]==0xa5);
        assert(audio_pcm_verify_frame(&f,(audio_pcm_pattern)pattern,0x1234,100,buffer+16,1440,&mismatch)==AUDIO_OK && mismatch==SIZE_MAX);
        for(unsigned i=0;i<1440;i++) {
            buffer[16+i]^=1;mismatch=SIZE_MAX;
            assert(audio_pcm_verify_frame(&f,(audio_pcm_pattern)pattern,0x1234,100,buffer+16,1440,&mismatch)==AUDIO_E_DATA && mismatch==i);
            buffer[16+i]^=1;
        }
        /* A10ms frame is exactly two5ms frames, with per-channel sample
         * count advancing by240, not by the480 interleaved scalar words. */
        audio_pcm_format ten=high(10000);
        assert(audio_pcm_generate_frame(&ten,(audio_pcm_pattern)pattern,0x1234,100,whole,sizeof(whole))==AUDIO_OK);
        assert(!memcmp(whole,buffer+16,1440));
        assert(audio_pcm_generate_frame(&f,(audio_pcm_pattern)pattern,0x1234,340,part,sizeof(part))==AUDIO_OK);
        assert(!memcmp(whole+1440,part,1440));
    }
    /* Independent byte vectors: compact LE24, interleaved channels, sign
     * transition, scaled signed sine and fixed-seed integer-hash random. */
    const uint8_t ramp[]={0,0,0,1,0,0,2,0,0,3,0,0};
    const uint8_t edge[]={0xfe,0xff,0x7f,0xff,0xff,0x7f,0,0,0x80,1,0,0x80};
    const uint8_t random[]={0x60,0x41,0x61,0x0b,0xaf,0xae,0x6e,0xd3,0xc0,0xe8,0xd8,0x88};
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,0,whole,sizeof(whole))==AUDIO_OK && !memcmp(whole,ramp,sizeof(ramp)));
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,0x3fffff,whole,sizeof(whole))==AUDIO_OK && !memcmp(whole,edge,sizeof(edge)));
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RANDOM,0x1234,0,whole,sizeof(whole))==AUDIO_OK && !memcmp(whole,random,sizeof(random)));
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_SINE,0,0,whole,sizeof(whole))==AUDIO_OK);
    assert(whole[3]==0 && whole[4]==0xfb && whole[5]==0x30 && whole[27]==0 && whole[28]==5 && whole[29]==0xcf);
    f.bits=32;f.sdu_bytes=1920;
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_SINE,0,0,whole,sizeof(whole))==AUDIO_OK);
    assert(whole[4]==0 && whole[5]==0 && whole[6]==0xfb && whole[7]==0x30 && whole[38]==5 && whole[39]==0xcf);
    f=high(2500);assert(audio_pcm_measure_layout(&f,&layout)==AUDIO_OK && layout.frame_bytes==720 && layout.samples_per_channel==120);
    /* All deployed16bit/mono patterns must remain byte-for-byte identical. */
    f=audio_pcm_16k(10000);
    for(unsigned p=0;p<=AUDIO_PCM_SINE;p++) {
        assert(audio_pcm_generate((audio_pcm_pattern)p,123,71,whole,320)==AUDIO_OK);
        assert(audio_pcm_generate_frame(&f,(audio_pcm_pattern)p,123,71,part,320)==AUDIO_OK && !memcmp(whole,part,320));
    }
    audio_pcm_layout before;memset(&before,0xa5,sizeof(before));
    for(unsigned bad=0;bad<10;bad++) {
        f=high(5000);audio_result expected=AUDIO_E_UNSUPPORTED;
        switch(bad) {
        case 0:f.sample_rate_hz=0;break;
        case 1:f.interval_us=0;break;
        case 2:f.bits=20;break;
        case 3:f.channels=3;break;
        case 4:f.signed_samples=0;break;
        case 5:f.little_endian=0;break;
        case 6:f.sdu_bytes=1920;break; /* Reject24bit padded into32bit slots. */
        case 7:f.sample_rate_hz=44100;break; /* Fractional220.5 samples/5ms. */
        case 8:f.sample_rate_hz=f.interval_us=UINT32_MAX;break;
        default:f.sdu_bytes=0;break;
        }
        layout=before;memset(whole,0x5a,sizeof(whole));mismatch=99;
        assert(audio_pcm_measure_layout(&f,&layout)==expected && !memcmp(&layout,&before,sizeof(layout)));
        assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,0,whole,sizeof(whole))==expected && whole[0]==0x5a);
        assert(audio_pcm_verify_frame(&f,AUDIO_PCM_RAMP,0,0,whole,sizeof(whole),&mismatch)==expected && mismatch==99);
    }
    f=high(5000);memset(whole,0x5a,sizeof(whole));mismatch=99;
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,0,whole,1439)==AUDIO_E_QUEUE_FULL && whole[0]==0x5a);
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,UINT64_MAX/2,whole,sizeof(whole))==AUDIO_E_ARGUMENT && whole[0]==0x5a);
    assert(audio_pcm_generate_frame(&f,(audio_pcm_pattern)4,0,0,whole,sizeof(whole))==AUDIO_E_ARGUMENT);
    assert(audio_pcm_verify_frame(&f,AUDIO_PCM_RAMP,0,0,whole,1439,&mismatch)==AUDIO_E_ARGUMENT && mismatch==99);
    assert(audio_pcm_verify_frame(&f,AUDIO_PCM_RAMP,0,0,whole,1441,&mismatch)==AUDIO_E_ARGUMENT && mismatch==99);
    assert(audio_pcm_generate_frame(&f,AUDIO_PCM_ZERO,0,0,NULL,1440)==AUDIO_E_ARGUMENT);
    /* A full-width product is required even when the low word matches. */
    f=(audio_pcm_format){UINT32_C(2147983648),2,2,16,1,1,1};
    layout=before;
    assert(audio_pcm_measure_layout(&f,&layout)==AUDIO_E_UNSUPPORTED && !memcmp(&layout,&before,sizeof(layout)));
    f=(audio_pcm_format){21845,1000000,UINT16_MAX,24,1,1,1};
    assert(audio_pcm_measure_layout(&f,&layout)==AUDIO_OK && layout.samples_per_channel==21845);
    --f.sdu_bytes;layout=before;
    assert(audio_pcm_measure_layout(&f,&layout)==AUDIO_E_UNSUPPORTED && !memcmp(&layout,&before,sizeof(layout)));
    f=(audio_pcm_format){1,1000000,3,16,1,1,1}; /* truncated quotient is 1 */
    assert(audio_pcm_measure_layout(&f,&layout)==AUDIO_E_UNSUPPORTED && !memcmp(&layout,&before,sizeof(layout)));
    for(unsigned ch=1;ch<=2;ch++) {
        f=(audio_pcm_format){2,1000000,(uint16_t)(4u*ch),16,(uint8_t)ch,1,1};
        uint64_t last=UINT64_MAX/ch;
        assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,last-1u,whole,sizeof(whole))==AUDIO_OK);
        assert(audio_pcm_verify_frame(&f,AUDIO_PCM_RAMP,0,last-1u,whole,f.sdu_bytes,&mismatch)==AUDIO_OK);
        assert(audio_pcm_generate_frame(&f,AUDIO_PCM_RAMP,0,last,whole,sizeof(whole))==AUDIO_E_ARGUMENT);
    }
    assert(audio_pcm_measure_layout(NULL,&layout)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_measure_layout(&f,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_pcm_verify_frame(&f,AUDIO_PCM_ZERO,0,0,whole,1440,NULL)==AUDIO_E_ARGUMENT);
    puts("compact PCM layout and indexed patterns PASS; not wireless capability or callback acceptance");
    return 0;
}
