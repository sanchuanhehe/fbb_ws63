#include "ws63_audio.h"
#include "audio_pcm_pattern.h"
#include <string.h>

audio_pcm_format audio_pcm_16k(uint32_t interval_us)
{
    audio_pcm_format f = {16000, interval_us, 0, 16, 1, 1, 1};
    if (interval_us == 10000 || interval_us == 20000) {
        f.sdu_bytes = (uint16_t)(interval_us * 32u / 1000u);
    }
    return f;
}

audio_pcm_format audio_pcm_default_format(void)
{
#ifdef WS63_AUDIO_PCM_1440_SESSION
    return (audio_pcm_format){48000,10000,1440,24,1,1,1};
#elif defined(WS63_AUDIO_PCM_20MS_EXPERIMENT)
    return audio_pcm_16k(20000);
#else
    return audio_pcm_16k(10000);
#endif
}
audio_result audio_pcm_validate(const audio_pcm_format *f)
{
    if (!f) { return AUDIO_E_ARGUMENT; }
#ifdef WS63_AUDIO_PCM_1440_SESSION
    if(f->sample_rate_hz!=48000 || f->bits!=24 || f->channels!=1 ||
       f->signed_samples!=1 || f->little_endian!=1 || f->interval_us!=10000 || f->sdu_bytes!=1440)
        return AUDIO_E_UNSUPPORTED;
#else
    if (f->sample_rate_hz != 16000 || f->bits != 16 || f->channels != 1 ||
        f->signed_samples != 1 || f->little_endian != 1 ||
        (f->interval_us != 10000 && f->interval_us != 20000) ||
        f->sdu_bytes != f->interval_us * 32u / 1000u) { return AUDIO_E_UNSUPPORTED; }
#endif
    return AUDIO_OK;
}

/* Selected standard wire representations, independent of deployed transport
 * admission and advertised local capabilities. Keep unsupported locations out
 * of this format-only API: it cannot preserve an arbitrary channel bitmap. */
static audio_result wire_format(const audio_pcm_format *f,uint8_t *rate,uint8_t *depth)
{
    if(!f)return AUDIO_E_ARGUMENT;
    if(f->sample_rate_hz!=16000 && f->sample_rate_hz!=48000)return AUDIO_E_UNSUPPORTED;
    audio_pcm_layout layout;
    audio_result r=audio_pcm_measure_layout(f,&layout);if(r!=AUDIO_OK)return r;
    *rate=(uint8_t)(f->sample_rate_hz==16000?2:7);
    *depth=(uint8_t)(layout.sample_bytes-1u);return AUDIO_OK;
}

audio_result audio_pcm_encode_capability(uint8_t *out, size_t capacity, size_t *length)
{
    /* Tables 62..67: 16kHz bitmap bit2; 16bit bit1; one channel;
     * signed integer bit1; LE enum1; maximum SDU=640 little endian. */
#ifdef WS63_AUDIO_PCM_1440_SESSION
    static const uint8_t cap[] = {1,2,0x80,0, 2,1,4, 3,1,1, 4,1,2, 5,1,1, 6,2,0xa0,5};
#else
    static const uint8_t cap[] = {1,2,4,0, 2,1,2, 3,1,1, 4,1,2, 5,1,1, 6,2,0x80,2};
#endif
    if (!out || !length) { return AUDIO_E_ARGUMENT; }
    if (capacity < sizeof(cap)) { return AUDIO_E_QUEUE_FULL; }
    memcpy(out, cap, sizeof(cap)); *length = sizeof(cap);
    return AUDIO_OK;
}

audio_result audio_pcm_encode_config(const audio_pcm_format *f, uint8_t *out,
                                     size_t capacity, size_t *length)
{
    /* Table70: system type1 + 64bit None Location or M+030/M-030 (§7.2
     * table31), never a channel count. Canonical stereo lane0=M+030, lane1=
     * M-030 is this component's layout policy, not an inferred audio HAL.
     * Table74: timestamp disabled (no private SDU header). */
    uint8_t cfg[] = {1,1,2, 2,1,1, 3,9,1,0,0,0,0,0,0,0,0,
                     4,1,1, 5,1,1, 6,2,0,0, 7,1,0};
    uint8_t rate=0,depth=0;
    audio_result r = wire_format(f,&rate,&depth);
    if (r != AUDIO_OK) { return r; }
    if (!out || !length) { return AUDIO_E_ARGUMENT; }
    if (capacity < sizeof(cfg)) { return AUDIO_E_QUEUE_FULL; }
    cfg[2]=rate;cfg[5]=depth;cfg[9]=(uint8_t)(f->channels==2?0x18:0);
    cfg[25] = (uint8_t)f->sdu_bytes; cfg[26] = (uint8_t)(f->sdu_bytes >> 8);
    memcpy(out, cfg, sizeof(cfg)); *length = sizeof(cfg);
    return AUDIO_OK;
}

/* Transactional parsing: callers' destination is unchanged on any error. */
static audio_result parse(const uint8_t *data, size_t length, const uint8_t **values,
                           uint8_t *sizes, uint8_t required)
{
    uint8_t seen = 0;
    if (!data || !length) { return AUDIO_E_ARGUMENT; }
    for (size_t pos = 0; pos < length;) {
        if (length - pos < 2) { return AUDIO_E_DATA; }
        uint8_t type = data[pos++], size = data[pos++];
        if (size > length - pos) { return AUDIO_E_DATA; }
        if (!type || type > 7 || !(required & (1u << type))) { return AUDIO_E_UNSUPPORTED; }
        if (!size || (seen & (1u << type))) { return AUDIO_E_DATA; }
        seen |= (uint8_t)(1u << type); values[type] = data + pos; sizes[type] = size;
        pos += size;
    }
    return seen == required ? AUDIO_OK : AUDIO_E_DATA;
}

audio_result audio_pcm_decode_config(const uint8_t *data, size_t length, audio_pcm_format *f)
{
    const uint8_t *v[8] = {0}; uint8_t n[8] = {0};
    if (!f) { return AUDIO_E_ARGUMENT; }
    audio_result r = parse(data, length, v, n, 0xfe);
    if (r != AUDIO_OK) { return r; }
    if (n[1]!=1 || n[2]!=1 || n[3]!=9 || n[4]!=1 || n[5]!=1 || n[6]!=2 || n[7]!=1) {
        return AUDIO_E_DATA;
    }
    if ((*v[1]!=2 && *v[1]!=7) || *v[2]<1 || *v[2]>3 || *v[3]!=1 ||
        *v[4]!=1 || *v[5]!=1 || *v[7]!=0 || (v[3][1]!=0 && v[3][1]!=0x18)) {
        return AUDIO_E_UNSUPPORTED;
    }
    for (size_t i=2; i<9; ++i) { if (v[3][i]) { return AUDIO_E_UNSUPPORTED; } }
    uint16_t size = (uint16_t)(v[6][0] | ((uint16_t)v[6][1] << 8));
    uint32_t rate=*v[1]==2?16000u:48000u;
    uint8_t channels=(uint8_t)(v[3][1]?2:1),bytes=(uint8_t)(*v[2]+1u);
    uint32_t frame_bytes=(uint32_t)channels*bytes;
    if(!size || size%frame_bytes)return AUDIO_E_UNSUPPORTED;
    uint64_t interval=(uint64_t)(size/frame_bytes)*1000000u;
    if(interval%rate || interval/rate>UINT32_MAX)return AUDIO_E_UNSUPPORTED;
    audio_pcm_format decoded={rate,(uint32_t)(interval/rate),size,(uint8_t)(bytes*8u),channels,1,1};
    uint8_t rate_code=0,depth_code=0;
    r=wire_format(&decoded,&rate_code,&depth_code);if(r!=AUDIO_OK)return r;
    *f=decoded;
    return AUDIO_OK;
}

audio_result audio_pcm_check_peer(const uint8_t *data, size_t length, const audio_pcm_format *f)
{
    const uint8_t *v[8] = {0}; uint8_t n[8] = {0};
    uint8_t rate=0,depth=0;
    audio_result r = wire_format(f,&rate,&depth);
    if (r != AUDIO_OK) { return r; }
    r = parse(data, length, v, n, 0x7e);
    if (r != AUDIO_OK) { return r; }
    if (n[1]!=2 || n[2]!=1 || n[3]!=1 || n[4]!=1 || n[5]!=1 || n[6]!=2) { return AUDIO_E_DATA; }
    if (!(v[1][rate/8u]&(1u<<(rate%8u))) || !(v[2][0]&(1u<<depth)) || *v[3]<f->channels || !(v[4][0]&2) ||
        (*v[5]!=1 && *v[5]!=2) || (uint16_t)(v[6][0] | ((uint16_t)v[6][1]<<8)) < f->sdu_bytes) {
        return AUDIO_E_UNSUPPORTED;
    }
    return AUDIO_OK;
}

audio_result audio_pcm_measure_layout(const audio_pcm_format *f,audio_pcm_layout *out)
{
    if(!f || !out)return AUDIO_E_ARGUMENT;
    if(!f->sample_rate_hz || !f->interval_us || f->signed_samples!=1 || f->little_endian!=1 ||
       (f->bits!=16 && f->bits!=24 && f->bits!=32) || (f->channels!=1 && f->channels!=2))
        return AUDIO_E_UNSUPPORTED;
    /* A valid frame has an exact integral number of interleaved samples.
     * Start with the 16-bit frame size so RV32 needs no wide division.
     * Verify both products, including the full source timebase. */
    uint32_t width=(uint32_t)f->channels*(f->bits/8u);
    uint32_t samples=f->sdu_bytes/width;
    if(!samples || samples*width!=f->sdu_bytes ||
       (uint64_t)samples*1000000u!=(uint64_t)f->sample_rate_hz*f->interval_us)
        return AUDIO_E_UNSUPPORTED;
    audio_pcm_layout p={samples,f->sdu_bytes,(uint8_t)(f->bits/8u),f->channels};
    *out=p;return AUDIO_OK;
}

static uint32_t sample_word(audio_pcm_pattern pattern,uint32_t seed,uint64_t sample,unsigned bits)
{
    static const int16_t sine[] = {0,12539,23170,30273,32767,30273,23170,12539,
                                  0,-12539,-23170,-30273,-32767,-30273,-23170,-12539};
    uint32_t x=0;
    switch(pattern) {
        case AUDIO_PCM_ZERO: break;
        case AUDIO_PCM_RAMP: x = (uint32_t)sample; break;
        case AUDIO_PCM_RANDOM:
            x = (uint32_t)sample ^ (uint32_t)(sample >> 32) ^ seed;
            x ^= x >> 16; x *= UINT32_C(0x7feb352d);
            x ^= x >> 15; x *= UINT32_C(0x846ca68b); x ^= x >> 16;
            break;
        /* Shift unsigned two's-complement bits, never a negative signed value. */
        case AUDIO_PCM_SINE: x=(uint32_t)(int32_t)sine[sample%16]<<(bits-16u);break;
    }
    return x;
}

/* A measured layout is mono or stereo. For stereo the last scalar
 * index is 2*sample+1, with the same sample limit as 2*sample. */
static inline uint64_t last_channel_sample(uint8_t channels)
{ return channels==1?UINT64_MAX:UINT64_MAX/2u; }

static audio_result frame_layout(const audio_pcm_format *f,audio_pcm_pattern pattern,
    uint64_t first,audio_pcm_layout *layout)
{
    if(pattern<AUDIO_PCM_ZERO || pattern>AUDIO_PCM_SINE)return AUDIO_E_ARGUMENT;
    audio_result r=audio_pcm_measure_layout(f,layout);if(r!=AUDIO_OK)return r;
    uint64_t maximum=last_channel_sample(layout->channels);
    if(first>maximum || layout->samples_per_channel-1u>maximum-first)return AUDIO_E_ARGUMENT;
    return AUDIO_OK;
}

/* Only use aligned word copies for complete LE16 ramp
 * pairs. The sample sequence wraps independently in each half, including
 * across UINT32_MAX. Do not type-pun the caller's byte buffer. */
#if defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__ && (defined(__GNUC__) || defined(__clang__))
#define PCM_RAMP_PAIRS 1
static inline uint32_t ramp_pair(uint32_t x)
{
    return (x&UINT16_MAX)|((x+1u)<<16);
}
#endif

audio_result audio_pcm_generate_frame(const audio_pcm_format *f,audio_pcm_pattern pattern,
    uint32_t seed,uint64_t first,uint8_t *out,size_t capacity)
{
    if(!out)return AUDIO_E_ARGUMENT;
    audio_pcm_layout p;audio_result r=frame_layout(f,pattern,first,&p);if(r!=AUDIO_OK)return r;
    if(capacity<p.frame_bytes)return AUDIO_E_QUEUE_FULL;
    uint64_t scalar=first*p.channels;
    /* The ramp is exactly the low sample_bytes of the interleaved index.
     * frame_layout has already checked the full 64-bit span. Advance only
     * the low word in the loop, including across 32-bit wrap. */
    if(pattern==AUDIO_PCM_RAMP) {
        uint32_t x=(uint32_t)scalar;
#ifdef PCM_RAMP_PAIRS
        if(p.sample_bytes==2 && !((uintptr_t)out&3u) && !(p.frame_bytes&3u)) {
            for(size_t i=0;i<p.frame_bytes;i+=4u,x+=2u) {
                uint32_t pair=ramp_pair(x);
                __builtin_memcpy(__builtin_assume_aligned(out+i,4),&pair,sizeof(pair));
            }
            return AUDIO_OK;
        }
#endif
        for(size_t i=0;i<p.frame_bytes;i+=p.sample_bytes,++x) {
            out[i]=(uint8_t)x;out[i+1]=(uint8_t)(x>>8);
            if(p.sample_bytes>=3)out[i+2]=(uint8_t)(x>>16);
            if(p.sample_bytes==4)out[i+3]=(uint8_t)(x>>24);
        }
        return AUDIO_OK;
    }
    for(size_t i=0;i<p.frame_bytes;i+=p.sample_bytes,++scalar) {
        uint32_t x=sample_word(pattern,seed,scalar,(unsigned)p.sample_bytes*8u);
        for(unsigned n=0;n<p.sample_bytes;n++)out[i+n]=(uint8_t)(x>>(8u*n));
    }
    return AUDIO_OK;
}

audio_result audio_pcm_verify_frame(const audio_pcm_format *f,audio_pcm_pattern pattern,
    uint32_t seed,uint64_t first,const uint8_t *pcm,size_t length,size_t *mismatch)
{
    if(!pcm || !mismatch)return AUDIO_E_ARGUMENT;
    audio_pcm_layout p;audio_result r=frame_layout(f,pattern,first,&p);if(r!=AUDIO_OK)return r;
    if(length!=p.frame_bytes)return AUDIO_E_ARGUMENT;
    uint64_t scalar=first*p.channels;
    if(pattern==AUDIO_PCM_RAMP) {
        /* RX and the sink each validate the whole frame. Keep byte loads for
         * unaligned views and report the first differing byte even on wrap. */
        uint32_t x=(uint32_t)scalar;
#ifdef PCM_RAMP_PAIRS
        if(p.sample_bytes==2 && !((uintptr_t)pcm&3u) && !(length&3u)) {
            for(size_t i=0;i<length;i+=4u,x+=2u) {
                uint32_t pair;
                __builtin_memcpy(&pair,__builtin_assume_aligned(pcm+i,4),sizeof(pair));
                uint32_t diff=pair^ramp_pair(x);
                if(!diff)continue;
                size_t at=i;
                while(!(diff&0xffu)){++at;diff>>=8;}
                *mismatch=at;return AUDIO_E_DATA;
            }
            *mismatch=SIZE_MAX;return AUDIO_OK;
        }
#endif
        for(size_t i=0;i<length;i+=p.sample_bytes,++x) {
            size_t at;
            if(pcm[i]!=(uint8_t)x)at=i;
            else if(pcm[i+1]!=(uint8_t)(x>>8))at=i+1;
            else if(p.sample_bytes>=3 && pcm[i+2]!=(uint8_t)(x>>16))at=i+2;
            else if(p.sample_bytes==4 && pcm[i+3]!=(uint8_t)(x>>24))at=i+3;
            else continue;
            *mismatch=at;return AUDIO_E_DATA;
        }
        *mismatch=SIZE_MAX;return AUDIO_OK;
    }
    for(size_t i=0;i<length;i+=p.sample_bytes,++scalar) {
        uint32_t x=sample_word(pattern,seed,scalar,(unsigned)p.sample_bytes*8u);
        for(unsigned n=0;n<p.sample_bytes;n++)if(pcm[i+n]!=(uint8_t)(x>>(8u*n))) {
            *mismatch=i+n;return AUDIO_E_DATA;
        }
    }
    *mismatch=SIZE_MAX;return AUDIO_OK;
}

audio_result audio_pcm_generate(audio_pcm_pattern pattern, uint32_t seed, uint64_t sample,
                                uint8_t *out, size_t bytes)
{
    if (!out || bytes % 2 || pattern > AUDIO_PCM_SINE || pattern < AUDIO_PCM_ZERO) { return AUDIO_E_ARGUMENT; }
    for (size_t i=0; i<bytes; i+=2, ++sample) {
        uint32_t x=sample_word(pattern,seed,sample,16);
        out[i] = (uint8_t)x; out[i+1] = (uint8_t)(x >> 8);
    }
    return AUDIO_OK;
}

typedef struct {
    audio_pcm_layout layout;
    uint32_t sample_mask,frame_mask,inverse;
    uint8_t shift;
} ramp_geometry;
static audio_result ramp_layout(const audio_pcm_format *f,ramp_geometry *out)
{
    ramp_geometry p={0};
    audio_result r=audio_pcm_measure_layout(f,&p.layout);if(r!=AUDIO_OK)return r;
    uint32_t odd=p.layout.samples_per_channel*p.layout.channels;
    /* frame_bytes<=65535 and sample_bytes>=2 bound this nonzero scalar count
     * to32767, hence at most14 loop iterations. Factor gcd(step,2^bits). */
    while(!(odd&1u)) { odd>>=1;++p.shift; }
    p.sample_mask=p.layout.sample_bytes==4?UINT32_MAX:
        (UINT32_C(1)<<(8u*p.layout.sample_bytes))-1u;
    p.frame_mask=p.sample_mask>>p.shift;
    /* Invert the odd part modulo2^32: five bounded Newton steps starting at
     * the one-bit inverse. Unsigned wrap is intentional and defined. */
    p.inverse=1;
    for(unsigned i=0;i<5;i++)p.inverse*=UINT32_C(2)-odd*p.inverse;
    *out=p;return AUDIO_OK;
}
audio_result audio_pcm_ramp_frame_mask(const audio_pcm_format *f,uint32_t *out)
{
    if(!out)return AUDIO_E_ARGUMENT;
    ramp_geometry p;audio_result r=ramp_layout(f,&p);if(r!=AUDIO_OK)return r;
    *out=p.frame_mask;return AUDIO_OK;
}
audio_result audio_pcm_ramp_identify(const audio_pcm_format *f,uint64_t base,
    const uint8_t *pcm,size_t length,uint32_t *out)
{
    if(!pcm || !out)return AUDIO_E_ARGUMENT;
    ramp_geometry p;audio_result r=ramp_layout(f,&p);if(r!=AUDIO_OK)return r;
    if(length!=p.layout.frame_bytes || base>last_channel_sample(p.layout.channels))return AUDIO_E_ARGUMENT;
    uint32_t first=0;
    for(unsigned b=0;b<p.layout.sample_bytes;b++)first|=(uint32_t)pcm[b]<<(8u*b);
    uint32_t delta=(first-(uint32_t)(base*p.layout.channels))&p.sample_mask;
    if(delta&((UINT32_C(1)<<p.shift)-1u))return AUDIO_E_DATA;
    uint32_t frame=((delta>>p.shift)*p.inverse)&p.frame_mask;
    uint64_t advance=(uint64_t)frame*p.layout.samples_per_channel;
    if(advance>UINT64_MAX-base)return AUDIO_E_ARGUMENT;
    size_t mismatch;
    r=audio_pcm_verify_frame(f,AUDIO_PCM_RAMP,0,base+advance,pcm,length,&mismatch);
    if(r!=AUDIO_OK)return r;
    *out=frame;return AUDIO_OK;
}
