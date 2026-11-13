#include "audio_device_info.h"
#include <assert.h>
#include <string.h>
int main(void)
{
    audio_pcm_format f,prior;audio_device_stream_types s,before;
    memset(&f,0xa5,sizeof(f));prior=f;memset(&s,0xa5,sizeof(s));before=s;
    assert(audio_device_pcm_baseline(&f,&s)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&f,&prior,sizeof(f)) && !memcmp(&s,&before,sizeof(s)));
    assert(audio_device_pcm_admit(&f)==AUDIO_E_UNSUPPORTED);
    uint8_t cap[32];memset(cap,0xa5,sizeof(cap));size_t n=99;
    assert(audio_device_pcm_capability(cap,sizeof(cap),&n)==AUDIO_E_UNSUPPORTED);
    for(unsigned i=0;i<sizeof(cap);i++)assert(cap[i]==0xa5);
    assert(n==99);return 0;
}
