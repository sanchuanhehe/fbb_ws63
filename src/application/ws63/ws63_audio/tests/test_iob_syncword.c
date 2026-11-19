#include "audio_iob_syncword.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
int main(void)
{
    /* Independent bit-list reference: tools/ws63_audio/syncword_reference.py.
     * These are derived vectors, not claimed alliance certification vectors. */
    static const uint32_t cases[][4]={
        {0,0x19d4259e,0x92dd9abf,0x0218a7a3},
        {1,0x49d4259a,0xb3dd9abe,0x748265aa},
        {0xffffff,0x5a2bda62,0x6d226540,0x7de7585c},
        {0x123456,0x199cf4c6,0x34cfaee9,0x531017c3},
        {0x654321,0x2441291a,0x0fb8d99e,0x2a6c074d}};
    for(unsigned n=0;n<sizeof(cases)/sizeof(cases[0]);n++) {
        uint32_t out[2];assert(audio_iob_syncword_encode(cases[n][0],0,out)==AUDIO_OK);
        assert(out[0]==cases[n][1] && !out[1]);
        assert(audio_iob_syncword_encode(cases[n][0],1,out)==AUDIO_OK);
        assert(out[0]==cases[n][2] && out[1]==cases[n][3] && !(out[1]&0x80000000u));
    }
    uint32_t out[2]={1,2},unchanged[2]={1,2};
    assert(audio_iob_syncword_encode(0x1000000,0,out)==AUDIO_E_ARGUMENT);
    assert(!memcmp(out,unchanged,sizeof(out)));
    assert(audio_iob_syncword_encode(1,2,out)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(out,unchanged,sizeof(out)));
    assert(audio_iob_syncword_encode(1,0,NULL)==AUDIO_E_ARGUMENT);
    assert(audio_iob_syncword_validate(0xffffff,0)==AUDIO_E_DATA);
    assert(audio_iob_syncword_validate(0xffffff,1)==AUDIO_E_DATA);
    assert(audio_iob_syncword_validate(14,0)==AUDIO_E_DATA);
    assert(audio_iob_syncword_validate(0,0)==AUDIO_OK);
    /* Exactly26 transitions, with no long equal-bit run: independent rejection
     * reason from PID14 and broadcast alias above. */
    assert(audio_iob_syncword_encode(0x205c33,0,out)==AUDIO_OK && out[0]==0x39555552u);
    assert(audio_iob_syncword_validate(0x205c33,0)==AUDIO_E_DATA);
    uint32_t state=0x38636301u,hash=2166136261u;unsigned rejected=0;
    for(unsigned n=0;n<256;n++) {
        state^=state<<13;state^=state>>17;state^=state<<5;
        uint32_t pid=n==0?0:n==1?0xffffffu:n<26?1u<<(n-2):state&0xffffffu;
        for(uint8_t frame=0;frame<2;frame++) {
            assert(audio_iob_syncword_encode(pid,frame,out)==AUDIO_OK);
            for(unsigned word=0;word<2;word++) for(unsigned byte=0;byte<4;byte++)
                hash=(hash^((out[word]>>(byte*8))&255u))*16777619u;
            audio_result valid=audio_iob_syncword_validate(pid,frame);
            uint32_t checked[2]={0x12345678u,0xabcdef01u};
            assert(audio_iob_syncword_encode_validated(pid,frame,checked)==valid);
            if(valid==AUDIO_OK)assert(!memcmp(checked,out,sizeof(out)));
            else assert(checked[0]==0x12345678u && checked[1]==0xabcdef01u);
            if(!frame && valid!=AUDIO_OK) ++rejected;
        }
    }
    assert(hash==0x7aa2d5c7u && rejected==43);
    for(unsigned n=0;n<4;n++) {
        out[0]=1;out[1]=2;
        audio_result expected=n==0?AUDIO_E_ARGUMENT:n==1?AUDIO_E_UNSUPPORTED:AUDIO_E_DATA;
        assert(audio_iob_syncword_encode_validated(n==0?0x1000000u:n==1?1u:n==2?0xffffffu:14u,
            n==1?2u:0u,out)==expected && !memcmp(out,unchanged,sizeof(out)));
    }
    assert(audio_iob_syncword_encode_validated(1,0,NULL)==AUDIO_E_ARGUMENT);
    puts("512 derived BCH/LFSR vectors and invalid PID constraints PASS; no RF proof");return 0;
}
