/* Differential actual-C check against a supplied, hashed legacy source.
 * It is not an independent standard/RF reference or a timing benchmark. */
#include "audio_iob_syncword.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
extern audio_result old_encode(uint32_t,uint8_t,uint32_t *);
extern audio_result old_checked(uint32_t,uint8_t,uint32_t *);
static uint32_t digest=2166136261u,rejected;
static void equivalent(uint32_t pid,uint8_t frame)
{
    uint32_t a[2]={1,2},b[2]={1,2};
    assert(old_encode(pid,frame,a)==audio_iob_syncword_encode(pid,frame,b));
    assert(!memcmp(a,b,sizeof(a)));
    /* Show injectivity of the FT1 selector across all public PID values.
     * This alone cannot exclude an equal parent selector or prove engine state. */
    if(frame==0 && pid<=0xffffffu)
        assert((((b[0]^UINT32_C(0x0dd4259f))>>2)&0xffffffu)==pid && b[1]==0);
    for(unsigned n=0;n<2;n++)digest=(digest^a[n])*16777619u;
    a[0]=b[0]=0x12345678u;a[1]=b[1]=0xabcdef01u;
    audio_result x=old_checked(pid,frame,a),y=audio_iob_syncword_encode_validated(pid,frame,b);
    assert(x==y && !memcmp(a,b,sizeof(a)));
    if(frame==0 && y==AUDIO_OK)
        assert((((b[0]^UINT32_C(0x0dd4259f))>>2)&0xffffffu)==pid && b[1]==0);
    if(x!=AUDIO_OK){assert(a[0]==0x12345678u && a[1]==0xabcdef01u);++rejected;}
}
int main(void)
{
    for(uint32_t pid=0;pid<0x1000000u;pid++)equivalent(pid,0);
    printf("frame0 all16777216 PID values: raw words, constraints and transactional output equal; rejected=%u digest=%08x\n",rejected,digest);
    uint32_t state=0x38636301u;
    for(unsigned n=0;n<512;n++) {
        state^=state<<13;state^=state>>17;state^=state<<5;
        equivalent(n==0?0:n==1?0xffffffu:n<26?1u<<(n-2):state&0xffffffu,1);
    }
    for(unsigned frame=0;frame<3;frame++)equivalent(0x1000000u,(uint8_t)frame);
    equivalent(1,2);
    assert(old_encode(1,0,NULL)==audio_iob_syncword_encode(1,0,NULL));
    assert(old_checked(1,0,NULL)==audio_iob_syncword_encode_validated(1,0,NULL));
    puts("512 unchanged-frame1 vectors and invalid ABI boundaries equal; HOST C ONLY, not RV32 execution or hardware performance");
    return 0;
}
