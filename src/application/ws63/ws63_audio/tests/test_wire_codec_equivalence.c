/* Compare the actual current codec against a pinned, namespaced Git baseline.
 * No Controller, clock, allocator, radio, scheduler or PCM fixtures are used. */
#include "audio_iob_wire.h"
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

extern size_t legacy_audio_iob_wire_size(uint16_t);
extern audio_result legacy_audio_iob_wire_encode(uint16_t,const audio_iob_wire *,uint8_t *,size_t,size_t *);
extern audio_result legacy_audio_iob_wire_decode(uint16_t,const uint8_t *,size_t,audio_iob_wire *);
extern audio_result legacy_audio_iob_parameters_encode(uint16_t,const audio_iob_wire *,uint8_t *,size_t,size_t *);
extern audio_result legacy_audio_iob_parameters_decode(uint16_t,const uint8_t *,size_t,audio_iob_wire *);
/* Metadata comes from the actual baseline's private tables, not a copied
 * schema or the candidate's implementation. Reserved bits use sizeof(w). */
extern unsigned legacy_codec_field(unsigned,size_t *,unsigned *,uint32_t *);
extern unsigned legacy_codec_steps(uint16_t,unsigned);

static uint32_t seed=0x6d2b79f5u;
static uint64_t encodes,decodes,aliases;
static uint32_t random32(void)
{ seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed; }
static audio_iob_wire value(uint16_t op)
{
    audio_iob_wire v={0};size_t offset;unsigned bits;uint32_t maximum;
    for(unsigned n=0;legacy_codec_field(n,&offset,&bits,&maximum);n++) {
        (void)bits;
        if(offset==sizeof(v))continue;
        uint32_t x=maximum==UINT32_MAX?random32():random32()%(maximum+1u);
        memcpy((uint8_t *)&v+offset,&x,sizeof(x));
    }
    if(op!=AUDIO_IOB_PARAMETERS_RSP) {
        if(!v.first_max_time)v.first_max_time=1;
        if(!v.second_max_time)v.second_max_time=1;
        if(!v.first_new_packets)v.first_new_packets=1;
        if(!v.second_new_packets)v.second_new_packets=1;
    }
    if(op==AUDIO_IOB_ESTABLISH) {
        if(!v.first_flush)v.first_flush=1;
        if(!v.second_flush)v.second_flush=1;
    }
    return v;
}
static void decode(uint16_t op,const uint8_t *bytes,size_t n,unsigned actual)
{
    audio_iob_wire a,b;memset(&a,0xa5,sizeof(a));b=a;
    audio_result x=actual?audio_iob_parameters_decode(op,bytes,n,&a):audio_iob_wire_decode(op,bytes,n,&a);
    audio_result y=actual?legacy_audio_iob_parameters_decode(op,bytes,n,&b):legacy_audio_iob_wire_decode(op,bytes,n,&b);
    assert(x==y && !memcmp(&a,&b,sizeof(a)));++decodes;
}
static void encode(uint16_t op,const audio_iob_wire *v,size_t n,unsigned actual)
{
    uint8_t a[80],b[80];memset(a,0xa5,sizeof(a));memcpy(b,a,sizeof(a));
    size_t an=0xdeadbeefu,bn=an;
    audio_result x=actual?audio_iob_parameters_encode(op,v,a,n,&an):audio_iob_wire_encode(op,v,a,n,&an);
    audio_result y=actual?legacy_audio_iob_parameters_encode(op,v,b,n,&bn):legacy_audio_iob_wire_encode(op,v,b,n,&bn);
    assert(x==y && an==bn && !memcmp(a,b,sizeof(a)));++encodes;
    if(x==AUDIO_OK) {
        assert(an==audio_iob_wire_size(op));decode(op,a,an,actual);
        for(size_t bit=0;bit<an*8;bit++) {
            a[bit/8]^=(uint8_t)(1u<<(bit%8));decode(op,a,an,actual);
            a[bit/8]^=(uint8_t)(1u<<(bit%8));
        }
    } else {
        assert(an==0xdeadbeefu);
        for(unsigned i=0;i<sizeof(a);i++)assert(a[i]==0xa5);
    }
}
static void alias(uint16_t op,const audio_iob_wire *v)
{
    union aligned { audio_iob_wire wire;uint8_t bytes[512]; } a,b;
    for(unsigned offset=0;offset<=32;offset+=4) {
        memset(&a,0xa5,sizeof(a));a.wire=*v;b=a;size_t an=99,bn=99;
        audio_result x=audio_iob_wire_encode(op,&a.wire,a.bytes+offset,80,&an);
        audio_result y=legacy_audio_iob_wire_encode(op,&b.wire,b.bytes+offset,80,&bn);
        assert(x==y && an==bn && !memcmp(&a,&b,sizeof(a)));++aliases;
        if(x==AUDIO_OK) {
            x=audio_iob_wire_decode(op,a.bytes+offset,an,&a.wire);
            y=legacy_audio_iob_wire_decode(op,b.bytes+offset,bn,&b.wire);
            assert(x==y && !memcmp(&a,&b,sizeof(a)));++aliases;
        }
    }
}
int main(void)
{
    const uint16_t ops[]={AUDIO_IOB_TERMINATE,AUDIO_IOB_ESTABLISH,AUDIO_IOB_PARAMETERS_REQ,
        AUDIO_IOB_PARAMETERS_RSP,AUDIO_IOB_UPDATE_REQ,AUDIO_IOB_UPDATE_IND};
    for(unsigned op=0;op<=UINT16_MAX;op++)assert(audio_iob_wire_size((uint16_t)op)==legacy_audio_iob_wire_size((uint16_t)op));
    size_t offset;unsigned bits;uint32_t maximum;unsigned fields=0;
    while(legacy_codec_field(fields,&offset,&bits,&maximum))++fields;
    for(unsigned oi=0;oi<sizeof(ops)/sizeof(ops[0]);oi++) {
        uint16_t op=ops[oi];size_t n=audio_iob_wire_size(op);audio_iob_wire base=value(op);
        assert(legacy_codec_steps(op,0)==n*8 && legacy_codec_steps(op,1)<n*8);
        encode(op,NULL,n,0);decode(op,NULL,n,0);
        for(size_t size=0;size<=n+1;size++)encode(op,&base,size,0);
        for(unsigned field=0;field<fields;field++) {
            assert(legacy_codec_field(field,&offset,&bits,&maximum));
            if(offset==sizeof(base))continue;
            unsigned cases=bits<=9?1u<<bits:8u;
            for(unsigned i=0;i<cases;i++) {
                audio_iob_wire v=base;uint32_t x=i;
                if(bits>9) {
                    const uint32_t edge[]={0,1,maximum-1u,maximum,maximum==UINT32_MAX?maximum:maximum+1u,
                        UINT32_MAX,0x80000000u,random32()};x=edge[i];
                }
                memcpy((uint8_t *)&v+offset,&x,sizeof(x));encode(op,&v,n,0);
            }
        }
        for(unsigned i=0;i<512;i++) {
            audio_iob_wire v=value(op);encode(op,&v,n,0);
            if(i<16)alias(op,&v);
            if(op==AUDIO_IOB_PARAMETERS_REQ || op==AUDIO_IOB_PARAMETERS_RSP) {
                ++v.first_flush;++v.second_flush;
                if(op==AUDIO_IOB_PARAMETERS_RSP) {
                    ++v.first_max_time;++v.second_max_time;++v.first_new_packets;++v.second_new_packets;
                }
                encode(op,&v,n,1);
            }
        }
        for(unsigned i=0;i<4096;i++) {
            uint8_t raw[64];for(unsigned j=0;j<sizeof(raw);j++)raw[j]=(uint8_t)random32();
            decode(op,raw,i%3? n:random32()%(n+2),0);
            if(op==AUDIO_IOB_PARAMETERS_REQ || op==AUDIO_IOB_PARAMETERS_RSP)decode(op,raw,n,1);
        }
    }
    printf("{\"opcode_count\":6,\"all_65536_sizes_equal\":true,\"field_descriptors\":%u,\"encode_cases\":%" PRIu64
        ",\"decode_cases\":%" PRIu64 ",\"alias_cases\":%" PRIu64
        ",\"establish_bit_steps\":%u,\"establish_byte_steps\":%u}\n",fields,encodes,decodes,aliases,
        legacy_codec_steps(AUDIO_IOB_ESTABLISH,0),legacy_codec_steps(AUDIO_IOB_ESTABLISH,1));
    return 0;
}
