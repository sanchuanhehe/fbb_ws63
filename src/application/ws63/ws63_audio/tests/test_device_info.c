#include "audio_device_info.h"
#include "audio_service_wire.h"
#include <assert.h>
#include <string.h>

static const uint8_t expected[]={1,1,1,2,1,2,7,4,5,6,6,6,3,14,6,6,
    1,0,0,0,1,0,0,0,1,0,0,0};
static void bad(const uint8_t *p,size_t n,audio_result error)
{
    audio_device_info got,saved;memset(&got,0xa5,sizeof(got));saved=got;
    assert(audio_device_info_decode(p,n,&got)==error);
    assert(!memcmp(&got,&saved,sizeof(got)));
}
static void encoding(void)
{
    const audio_device_stream_types types={1,1,1};
    uint8_t announce[30],response[132];size_t a=88,r=99;
    memset(announce,0xa5,sizeof(announce));memset(response,0xa5,sizeof(response));
    assert(audio_device_info_encode(&types,(const uint8_t *)"WS63AUDIO",9,
        announce+1,28,&a,response+1,11,&r)==AUDIO_OK);
    assert(a==28 && r==11 && !memcmp(announce+1,expected,28));
    assert(response[1]==0x0b && response[2]==9 && !memcmp(response+3,"WS63AUDIO",9));
    assert(announce[0]==0xa5 && announce[29]==0xa5 && response[0]==0xa5 && response[12]==0xa5);
    uint8_t prior_a[30],prior_r[132];memcpy(prior_a,announce,30);memcpy(prior_r,response,132);
    for(unsigned i=0;i<2;i++) {
        a=88;r=99;
        assert(audio_device_info_encode(&types,(const uint8_t *)"WS63AUDIO",9,
            announce+1,i?28:27,&a,response+1,i?10:11,&r)==AUDIO_E_QUEUE_FULL);
        assert(a==88 && r==99 && !memcmp(prior_a,announce,30) && !memcmp(prior_r,response,132));
    }
    uint8_t longest[128];memset(longest,'a',sizeof(longest));
    assert(audio_device_info_encode(&types,longest,128,announce+1,28,&a,response+1,130,&r)==AUDIO_OK);
    assert(r==130 && response[131]==0xa5);
    assert(audio_device_info_encode(&types,longest,129,announce+1,28,&a,response+1,130,&r)==AUDIO_E_ARGUMENT);
    assert(audio_device_info_encode(&types,longest,0,announce+1,28,&a,response+1,130,&r)==AUDIO_E_ARGUMENT);
    assert(audio_device_info_encode(&types,longest,1,announce+1,28,&a,response+1,130,&a)==AUDIO_E_ARGUMENT);
    audio_device_stream_types invalid={1,2,1};
    assert(audio_device_info_encode(&invalid,longest,1,announce+1,28,&a,response+1,130,&r)==AUDIO_E_ARGUMENT);
}
static void decoding(void)
{
    audio_device_info info;audio_device_stream_types local={1,1,1};
    assert(audio_device_info_decode(expected,sizeof(expected),&info)==AUDIO_OK);
    assert(info.services==3 && !info.services_complete && info.level==1 && info.access==2);
    assert(info.streams.supported==1 && audio_device_info_candidate(&info,&local));
    /* Independent oracle bytes, arbitrary order, unknown field and service. */
    const uint8_t reordered[]={0xe1,3,8,7,6,0x0b,3,'P','C','M',3,14,6,6,
        1,0,0,0,1,0,0,0,1,0,0,0,7,6,0x99,6,6,6,5,6};
    assert(audio_device_info_decode(reordered,sizeof(reordered),&info)==AUDIO_OK);
    assert(info.unknown==1 && info.name_complete && info.name_length==3 && !memcmp(info.name,"PCM",3));
    assert(audio_device_info_candidate(&info,&local));
    const uint8_t nonaudio[]={7,2,9,6,0x0b,9,'W','S','6','3','A','U','D','I','O'};
    assert(audio_device_info_decode(nonaudio,sizeof(nonaudio),&info)==AUDIO_OK);
    assert(!audio_device_info_candidate(&info,&local));
    uint8_t neither[28];memcpy(neither,expected,28);neither[20]=neither[24]=0;
    assert(audio_device_info_decode(neither,28,&info)==AUDIO_OK);
    assert(!audio_device_info_candidate(&info,&local));
    neither[16]=0;assert(audio_device_info_decode(neither,28,&info)==AUDIO_OK);
    assert(!audio_device_info_candidate(&info,&local));
    bad(NULL,1,AUDIO_E_ARGUMENT);bad(expected,0,AUDIO_E_ARGUMENT);bad(expected,256,AUDIO_E_ARGUMENT);
    /* Every non-boundary truncation fails transactionally. A prefix ending at
     * an exact TLV boundary is valid but never fabricates a complete candidate. */
    for(size_t n=1;n<sizeof(expected);n++) {
        if(n==3 || n==6 || n==12) {
            assert(audio_device_info_decode(expected,n,&info)==AUDIO_OK);
            assert(!audio_device_info_candidate(&info,&local));
        } else bad(expected,n,AUDIO_E_DATA);
    }
    uint8_t data[255];memcpy(data,expected,28);data[13]=13;bad(data,28,AUDIO_E_DATA);
    memcpy(data,expected,28);data[20]=2;bad(data,28,AUDIO_E_DATA);
    memcpy(data,expected,28);data[19]=0x80;bad(data,28,AUDIO_E_DATA);
    const uint8_t zero[]={7,0};bad(zero,sizeof(zero),AUDIO_E_DATA);
    const uint8_t odd[]={7,3,5,6,6};bad(odd,sizeof(odd),AUDIO_E_DATA);
    const uint8_t level[]={1,1,5};bad(level,sizeof(level),AUDIO_E_DATA);
    const uint8_t access[]={2,1,4};bad(access,sizeof(access),AUDIO_E_DATA);
    memset(data,0,255);for(unsigned i=0;i<254;i+=2) { data[i]=0xe1;data[i+1]=0; }
    assert(audio_device_info_decode(data,254,&info)==AUDIO_OK && info.unknown==127);
    data[254]=0;bad(data,255,AUDIO_E_DATA); /* no padding/end marker */
}
static void duplicates_and_names(void)
{
    audio_device_info info;
    const uint8_t lists[]={7,4,5,6,6,6,5,6,6,6,9,6,5,6,7,2,5,6};
    assert(audio_device_info_decode(lists,sizeof(lists),&info)==AUDIO_OK);
    assert(info.services==3 && info.services_complete && info.duplicates==3);
    const uint8_t missing[]={7,2,5,6,5,2,6,6};bad(missing,sizeof(missing),AUDIO_E_DATA);
    const uint8_t extra[]={5,2,5,6,7,2,6,6};bad(extra,sizeof(extra),AUDIO_E_DATA);
    const uint8_t inconsistent[]={5,4,5,6,6,6,5,2,5,6};bad(inconsistent,sizeof(inconsistent),AUDIO_E_DATA);
    uint8_t twice[56];memcpy(twice,expected,28);memcpy(twice+28,expected,28);
    assert(audio_device_info_decode(twice,56,&info)==AUDIO_OK && info.duplicates==5);
    twice[48]=0;bad(twice,56,AUDIO_E_DATA);
    const uint8_t names[]={0x0a,2,'P','C',0x0b,3,'P','C','M',0x0b,3,'P','C','M'};
    assert(audio_device_info_decode(names,sizeof(names),&info)==AUDIO_OK && info.name_complete && info.duplicates==2);
    const uint8_t reverse[]={0x0b,3,'P','C','M',0x0a,2,'P','C'};
    assert(audio_device_info_decode(reverse,sizeof(reverse),&info)==AUDIO_OK && info.name_length==3);
    const uint8_t conflict[]={0x0a,2,'P','C',0x0b,3,'X','C','M'};bad(conflict,sizeof(conflict),AUDIO_E_DATA);
    const uint8_t fullnames[]={0x0b,1,'P',0x0b,2,'P','C'};bad(fullnames,sizeof(fullnames),AUDIO_E_DATA);
    const uint8_t equalshort[]={0x0a,1,'P',0x0b,1,'P'};bad(equalshort,sizeof(equalshort),AUDIO_E_DATA);
    const uint8_t utf[]={0x0b,9,0xe6,0x98,0x9f,0xe9,0x97,0xaa,0xe9,0x9f,0xb3};
    assert(audio_device_info_decode(utf,sizeof(utf),&info)==AUDIO_OK);
    const uint8_t invalid[][6]={{0x0b,1,0},{0x0b,2,0xc0,0x80},{0x0b,3,0xed,0xa0,0x80},
        {0x0b,4,0xf4,0x90,0x80,0x80},{0x0b,2,0xe6,0x98},{0x0b,2,0xc2,'A'}};
    const size_t sizes[]={3,4,5,6,4,4};
    for(unsigned i=0;i<sizeof(sizes)/sizeof(sizes[0]);i++)bad(invalid[i],sizes[i],AUDIO_E_DATA);
}
static void capability(void)
{
    audio_pcm_format f;audio_device_stream_types streams;uint8_t cap[32];size_t n=0;
    assert(audio_device_pcm_baseline(&f,&streams)==AUDIO_OK);
    assert(f.sample_rate_hz==16000 && f.interval_us==10000 && f.sdu_bytes==320 &&
        f.bits==16 && f.channels==1 && f.signed_samples==1 && f.little_endian==1);
    assert(audio_device_pcm_admit(&f)==AUDIO_OK);
    assert(audio_device_pcm_capability(cap,sizeof(cap),&n)==AUDIO_OK);
    assert(n==32 && cap[0]==1 && !cap[1] && !cap[2] && !cap[3] && !cap[4] && !cap[5]); /* PCM only */
    assert(audio_as_check_capability(cap,n,&f,streams.supported)==AUDIO_OK);
    audio_pcm_format candidate=audio_pcm_16k(20000);
    assert(audio_device_pcm_admit(&candidate)==AUDIO_E_UNSUPPORTED);
    assert(audio_as_check_capability(cap,n,&candidate,1)==AUDIO_E_UNSUPPORTED);
    candidate=f;candidate.interval_us=5000;candidate.sdu_bytes=160;
    assert(audio_device_pcm_admit(&candidate)==AUDIO_E_UNSUPPORTED);
    candidate=f;candidate.sample_rate_hz=48000;
    assert(audio_device_pcm_admit(&candidate)==AUDIO_E_UNSUPPORTED);
    candidate=f;candidate.little_endian=0;assert(audio_device_pcm_admit(&candidate)==AUDIO_E_UNSUPPORTED);
    assert(audio_device_pcm_admit(NULL)==AUDIO_E_ARGUMENT);
}
int main(void) { encoding();decoding();duplicates_and_names();capability();return 0; }
