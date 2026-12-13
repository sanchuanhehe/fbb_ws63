#include "audio_iob_syncword.h"

static uint64_t polynomial_remainder(uint64_t dividend,uint64_t generator,unsigned degree,unsigned highest)
{
    for(unsigned bit=highest+1;bit-- > degree;)
        if(dividend&(UINT64_C(1)<<bit)) dividend^=generator<<(bit-degree);
    return dividend;
}
static uint64_t sequence(unsigned width,unsigned tap)
{
    unsigned mask=(1u<<width)-1u,state=mask;
    uint64_t result=0;
    /* Figures5/7: shift0->...->width-1, output last stage, all-one seed;
     * feedback is output XOR stage1 (five stages) / stage0 (six stages). */
    for(unsigned bit=0;bit<mask;bit++) {
        unsigned output=(state>>(width-1))&1u;
        result|=(uint64_t)output<<bit;
        state=((state<<1)|(output^((state>>tap)&1u)))&mask;
    }
    return result;
}
/* frame0 has exactly26 input bits and degree5 parity: the dividend fits31
 * bits. Keep this frequently revalidated identity calculation in RV32 words.
 * The fixed all-one (width5,tap1) sequence is0x0dd4259f, independently checked
 * against the bit-list reference. No parent/key/state/result is cached. */
static __attribute__((noinline)) uint32_t encode_frame0(uint32_t pid)
{
    uint32_t input=1u|(pid<<2),parity=input<<5;
    for(unsigned bit=31;bit-- >5;)
        if(parity&(UINT32_C(1)<<bit))parity^=UINT32_C(045)<<(bit-5u);
    return (input|(parity<<26))^UINT32_C(0x0dd4259f);
}
audio_result audio_iob_syncword_encode(uint32_t pid,uint8_t frame,uint32_t words[2])
{
    if(!words || pid>0xffffffu) return AUDIO_E_ARGUMENT;
    uint64_t code;
    if(frame==0) {
        words[0]=encode_frame0(pid);words[1]=0;return AUDIO_OK;
    } else if(frame==1) {
        uint64_t parity=polynomial_remainder((uint64_t)pid<<39,UINT64_C(017323260404441),39,62);
        code=((uint64_t)pid|(parity<<24))^sequence(6,0);
    } else return AUDIO_E_UNSUPPORTED;
    words[0]=(uint32_t)code;words[1]=(uint32_t)(code>>32);return AUDIO_OK;
}
/* The31 adjacent bit pairs contain a zero in 'equal' for each transition.
 * Six consecutive equal pairs mean seven equal bits. Parallel pair/four/six
 * masks inspect exactly the same32-bit word,including runs at either edge.
 * Count the equal pairs in32-bit lanes: >=26 transitions iff <=5 equal pairs.
 * No identity/liveness result or word is cached; every caller revalidates. */
static __attribute__((noinline)) audio_result validate_frame0_word(uint32_t word)
{
    if(word==0x5a2bda62u)return AUDIO_E_DATA;
    uint32_t equal=~(word^(word>>1))&UINT32_C(0x7fffffff);
    uint32_t two=equal&(equal>>1),four=two&(two>>2);
    if(four&(two>>4))return AUDIO_E_DATA;
    equal-=(equal>>1)&UINT32_C(0x55555555);
    equal=(equal&UINT32_C(0x33333333))+((equal>>2)&UINT32_C(0x33333333));
    equal=(equal+(equal>>4))&UINT32_C(0x0f0f0f0f);
    equal+=equal>>8;equal+=equal>>16;
    return (equal&63u)<=5u?AUDIO_E_DATA:AUDIO_OK;
}
/* Pure constraints on the just-encoded words; no identity/liveness cache. */
static __attribute__((noinline)) audio_result validate_words(uint8_t frame,const uint32_t words[2])
{
    if(frame==1) return words[0]==0x6d226540u && words[1]==0x7de7585cu ? AUDIO_E_DATA:AUDIO_OK;
    return validate_frame0_word(words[0]);
}

audio_result audio_iob_syncword_validate(uint32_t pid,uint8_t frame)
{
    uint32_t words[2];audio_result result=audio_iob_syncword_encode(pid,frame,words);
    return result==AUDIO_OK?validate_words(frame,words):result;
}
audio_result audio_iob_syncword_encode_validated(uint32_t pid,uint8_t frame,uint32_t out[2])
{
    if(!out)return AUDIO_E_ARGUMENT;
    uint32_t words[2];audio_result result=audio_iob_syncword_encode(pid,frame,words);
    if(result==AUDIO_OK)result=validate_words(frame,words);
    if(result==AUDIO_OK){out[0]=words[0];out[1]=words[1];}
    return result;
}
