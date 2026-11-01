/* Independent table vectors. No radio, service registration or backend success
 * is simulated by these codecs. Native service integration remains separate. */
#include "audio_service_wire.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static const uint8_t capability[]={
    1, 0,0,0,0,0, 20, /* table28: one PCM codec, no vendor extension */
    1,2,4,0, 2,1,2, 3,1,1, 4,1,2, 5,1,1, 6,2,0x40,1,
    1, 1,0,0,0 /* unicast, undefined stream type */
};
static const uint8_t pcm_item[]={
    1, 0,0,0,0,0, 30, /* table10 config item (NOT a generic TLV header) */
    1,1,2, 2,1,1, 3,9,1,0,0,0,0,0,0,0,0,
    4,1,1, 5,1,1, 6,2,0x40,1, 7,1,0
};
static void capabilities(void)
{
    uint8_t out[64];memset(out,0xa5,sizeof(out));size_t n=777;
    audio_pcm_format f=audio_pcm_16k(10000),longer=audio_pcm_16k(20000);
    assert(audio_as_encode_capability(320,1,out,sizeof(out),&n)==AUDIO_OK);
    assert(n==sizeof(capability) && !memcmp(out,capability,n) && out[n]==0xa5);
    assert(audio_as_check_capability(out,n,&f,1)==AUDIO_OK);
    assert(audio_as_check_capability(out,n,&longer,1)==AUDIO_E_UNSUPPORTED);
    assert(audio_as_check_capability(out,n,&f,2)==AUDIO_E_UNSUPPORTED);
    for(size_t i=0;i<n;i++)assert(audio_as_check_capability(out,i,&f,1)!=AUDIO_OK);
    assert(audio_as_check_capability(out,n+1,&f,1)==AUDIO_E_DATA);
    memset(out,0xa5,sizeof(out));n=777;
    assert(audio_as_encode_capability(320,1,out,sizeof(capability)-1,&n)==AUDIO_E_QUEUE_FULL);
    assert(n==777 && out[0]==0xa5);
    assert(audio_as_encode_capability(160,1,out,sizeof(out),&n)==AUDIO_E_UNSUPPORTED);
    assert(audio_as_encode_capability(640,1,out,sizeof(out),&n)==AUDIO_OK);
    assert(audio_as_check_capability(out,n,&longer,1)==AUDIO_OK);
    /* Skip an unknown codec with zero capability bytes, then find PCM. */
    uint8_t mixed[64]={2,7,0,0,0,0,0};
    memcpy(mixed+7,capability+1,sizeof(capability)-1);
    assert(audio_as_check_capability(mixed,sizeof(capability)+6,&f,1)==AUDIO_OK);
    mixed[7+1]=1;assert(audio_as_check_capability(mixed,sizeof(capability)+6,&f,1)==AUDIO_E_DATA);
    memcpy(out,capability,sizeof(capability));out[27]=2;
    assert(audio_as_check_capability(out,sizeof(capability),&f,1)==AUDIO_E_UNSUPPORTED);
    memcpy(out,capability,sizeof(capability));out[6]=255;
    assert(audio_as_check_capability(out,sizeof(capability),&f,1)==AUDIO_E_DATA);
    uint8_t duplicate[64]={2};
    memcpy(duplicate+1,capability+1,26);memcpy(duplicate+27,capability+1,26);
    memcpy(duplicate+53,capability+27,5);
    assert(audio_as_check_capability(duplicate,58,&f,1)==AUDIO_E_DATA);
    assert(audio_as_encode_group(1,0x1234,0x5678,out,sizeof(out),&n)==AUDIO_OK);
    const uint8_t group[]={1,0x21,0x34,0x12,0x78,0x56};
    assert(n==6 && !memcmp(out,group,n));
    assert(audio_as_encode_group(0,1,2,out,sizeof(out),&n)==AUDIO_OK); /* table26 permits0 */
    assert(audio_as_encode_group(1,2,2,out,sizeof(out),&n)==AUDIO_E_ARGUMENT);
    assert(audio_as_encode_unconfigured_ap(1,2,out,sizeof(out),&n)==AUDIO_OK);
    const uint8_t ap[]={1,2,0,0};assert(n==4 && !memcmp(out,ap,n));
    assert(audio_as_encode_unconfigured_ap(0,2,out,sizeof(out),&n)==AUDIO_E_ARGUMENT);
}
static void requests(void)
{
    uint8_t wire[100]={1,2,1,sizeof(pcm_item),0};
    memcpy(wire+5,pcm_item,sizeof(pcm_item));size_t offset=5+sizeof(pcm_item);
    wire[offset++]=2;wire[offset++]=sizeof(pcm_item);wire[offset++]=0;
    memcpy(wire+offset,pcm_item,sizeof(pcm_item));size_t n=offset+sizeof(pcm_item);
    audio_as_request req;audio_as_iterator it;audio_as_entry ap;
    assert(audio_as_decode_request(wire,n,&req)==AUDIO_OK && req.count==2);
    audio_as_iterate(&req,&it);
    for(unsigned i=1;i<=2;i++) {
        assert(audio_as_next(&it,&ap)==AUDIO_OK && ap.id==i && ap.length==sizeof(pcm_item));
        audio_pcm_format format;size_t used=777;
        assert(audio_as_decode_pcm_item(ap.configuration,ap.length,&format,&used)==AUDIO_OK);
        assert(used==sizeof(pcm_item) && format.sdu_bytes==320 && format.interval_us==10000);
    }
    assert(audio_as_next(&it,&ap)==AUDIO_E_STATE && !it.remaining);
    audio_as_request untouched=req;
    for(size_t i=0;i<n;i++) {
        assert(audio_as_decode_request(wire,i,&req)==AUDIO_E_DATA);
        assert(!memcmp(&req,&untouched,sizeof(req)));
    }
    assert(audio_as_decode_request(wire,n+1,&req)==AUDIO_E_DATA);
    wire[offset-3]=1;assert(audio_as_decode_request(wire,n,&req)==AUDIO_E_DATA);
    wire[offset-3]=0;assert(audio_as_decode_request(wire,n,&req)==AUDIO_OK); /* unknown AP to result04 */
    wire[3]=255;wire[4]=255;assert(audio_as_decode_request(wire,n,&req)==AUDIO_E_DATA);
    for(uint8_t op=2;op<=4;op++) {
        uint8_t ids[]={op,2,1,2};assert(audio_as_decode_request(ids,sizeof(ids),&req)==AUDIO_OK);
        audio_as_iterate(&req,&it);assert(audio_as_next(&it,&ap)==AUDIO_OK && ap.id==1 && !ap.length && !ap.configuration);
    }
    /* Table16 is AP/indication pairs, unlike table23 release-event APs.
     * Keep literal vectors independent of the commissioning request builder. */
    uint8_t release[]={5,2,1,0,2,1};
    assert(audio_as_decode_request(release,sizeof(release),&req)==AUDIO_OK);
    audio_as_iterate(&req,&it);
    assert(audio_as_next(&it,&ap)==AUDIO_OK && ap.id==1 && ap.release_indication==0 && !ap.length);
    assert(audio_as_next(&it,&ap)==AUDIO_OK && ap.id==2 && ap.release_indication==1 && !it.remaining);
    untouched=req;
    for(size_t cut=0;cut<sizeof(release);cut++) {
        assert(audio_as_decode_request(release,cut,&req)==AUDIO_E_DATA);
        assert(!memcmp(&req,&untouched,sizeof(req)));
    }
    const uint8_t legacy[]={5,2,1,2},duplicate[]={5,2,1,0,1,1};
    assert(audio_as_decode_request(legacy,sizeof(legacy),&req)==AUDIO_E_DATA);
    assert(audio_as_decode_request(duplicate,sizeof(duplicate),&req)==AUDIO_E_DATA);
    for(unsigned reserved=2;reserved<=255;reserved++) {
        release[5]=(uint8_t)reserved;
        assert(audio_as_decode_request(release,sizeof(release),&req)==AUDIO_E_DATA);
    }
    uint8_t all_release[512]={5,255};
    for(unsigned i=0;i<255;i++) { all_release[2+2*i]=(uint8_t)i;all_release[3+2*i]=(uint8_t)(i&1u); }
    assert(audio_as_decode_request(all_release,sizeof(all_release),&req)==AUDIO_OK);
    uint8_t all_ids[257]={4,255};for(unsigned i=0;i<255;i++)all_ids[i+2]=(uint8_t)i;
    assert(audio_as_decode_request(all_ids,sizeof(all_ids),&req)==AUDIO_OK); /* bounded 32B duplicate bitmap */
    const uint8_t empty[]={1,0},unknown[]={0x10,1,1};
    assert(audio_as_decode_request(empty,sizeof(empty),&req)==AUDIO_E_DATA);
    assert(audio_as_decode_request(unknown,sizeof(unknown),&req)==AUDIO_E_UNSUPPORTED);
}
static void codecs_and_responses(void)
{
    audio_pcm_format f=audio_pcm_16k(20000),before=f;size_t consumed=999;
    for(size_t i=0;i<sizeof(pcm_item);i++) {
        assert(audio_as_decode_pcm_item(pcm_item,i,&f,&consumed)!=AUDIO_OK);
        assert(!memcmp(&f,&before,sizeof(f)) && consumed==999);
    }
    uint8_t invalid[sizeof(pcm_item)];memcpy(invalid,pcm_item,sizeof(invalid));invalid[1]=1;
    assert(audio_as_decode_pcm_item(invalid,sizeof(invalid),&f,&consumed)==AUDIO_E_UNSUPPORTED);
    memcpy(invalid,pcm_item,sizeof(invalid));invalid[7]=0xff;
    assert(audio_as_decode_pcm_item(invalid,sizeof(invalid),&f,&consumed)==AUDIO_E_UNSUPPORTED);
    const uint8_t stop[]={4,2,1,2};audio_as_request req;
    assert(audio_as_decode_request(stop,sizeof(stop),&req)==AUDIO_OK);
    const uint8_t reason=2;audio_as_result results[]={{0,NULL,0},{5,&reason,1}};
    uint8_t reply[32];memset(reply,0xa5,sizeof(reply));size_t used=999;
    const uint8_t expected[]={4,2,1,0,2,0x85,2};
    assert(audio_as_encode_response(&req,results,2,reply,6,&used)==AUDIO_E_QUEUE_FULL);
    assert(reply[0]==0xa5 && used==999);
    assert(audio_as_encode_response(&req,results,2,reply,sizeof(reply),&used)==AUDIO_OK);
    assert(used==sizeof(expected) && !memcmp(reply,expected,used) && reply[used]==0xa5);
    results[1].length=0;assert(audio_as_encode_response(&req,results,2,reply,sizeof(reply),&used)==AUDIO_E_ARGUMENT);
    results[1]=(audio_as_result){12,NULL,0};
    assert(audio_as_encode_response(&req,results,2,reply,sizeof(reply),&used)==AUDIO_OK && reply[5]==12);
    results[1]=(audio_as_result){1,NULL,0}; /* don't fake success-with-recommendation */
    assert(audio_as_encode_response(&req,results,2,reply,sizeof(reply),&used)==AUDIO_E_ARGUMENT);
    const uint8_t metadata[]={2,1,3};results[1]=(audio_as_result){9,metadata,sizeof(metadata)};
    assert(audio_as_encode_response(&req,results,2,reply,sizeof(reply),&used)==AUDIO_OK && reply[5]==0x89);
}
int main(void)
{
    capabilities();requests();codecs_and_responses();
    puts("audio service standard envelopes, truncation and result-info checks passed (host only)");return 0;
}
