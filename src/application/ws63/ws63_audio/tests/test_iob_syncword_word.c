/* Exercise the production pure word helper against a serial bit-list oracle.
 * Arbitrary words include values unreachable through the24-bit PID encoder.
 * No Controller, security state, clock or hardware performance is simulated. */
#include "../core/audio_iob_syncword.c"
#include <assert.h>
#include <stdio.h>

static audio_result serial(uint32_t word)
{
    if(word==0x5a2bda62u)return AUDIO_E_DATA;
    unsigned previous=word&1u,run=1,transitions=0;
    for(unsigned bit=1;bit<32;bit++) {
        unsigned current=(word>>bit)&1u;
        if(current==previous){if(++run>=7)return AUDIO_E_DATA;}
        else{++transitions;previous=current;run=1;}
    }
    return transitions>=26?AUDIO_E_DATA:AUDIO_OK;
}
static void check(uint32_t word)
{ assert(validate_frame0_word(word)==serial(word)); }

int main(void)
{
    check(0);check(UINT32_MAX);check(0xaaaaaaaa);check(0x55555555);
    check(0x5a2bda62);check(0x39555552);
    for(unsigned length=1;length<=32;length++)for(unsigned offset=0;offset+length<=32;offset++) {
        uint32_t mask=length==32?UINT32_MAX:((UINT32_C(1)<<length)-1u)<<offset;
        check(0xaaaaaaaau|mask);check(0x55555555u&~mask);
        check(mask);check(~mask);
    }
    /* Exactly25 and26 transitions,plus all single-bit perturbations. */
    unsigned found25=0,found26=0;
    uint32_t state=0x38636301u;
    for(unsigned i=0;i<200000;i++) {
        state^=state<<13;state^=state>>17;state^=state<<5;check(state);
        unsigned transitions=0;
        for(unsigned bit=1;bit<32;bit++)transitions+=((state>>bit)^(state>>(bit-1u)))&1u;
        found25+=transitions==25;found26+=transitions==26;
        if(transitions==25 || transitions==26)for(unsigned bit=0;bit<32;bit++)check(state^(UINT32_C(1)<<bit));
    }
    assert(found25 && found26);
    puts("production word helper / serial oracle: edges,runs6/7,transitions25/26,200000 fixed-seed words PASS; HOST ONLY");
    return 0;
}
