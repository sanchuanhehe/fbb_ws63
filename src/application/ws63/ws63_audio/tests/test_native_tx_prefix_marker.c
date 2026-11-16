#define main unused_ownership_model
#include "test_native_tx.c"
#undef main
#include <stdlib.h>
#ifdef WS63_AUDIO_PCM_SECURE
audio_result ws63_native_iob_secure(uint16_t h,uint32_t g)
{ assert(depth && h==1 && g==11);return AUDIO_OK; }
#endif
#include "native_prefix_marker_cases.h"
int main(int argc,char **argv)
{
    assert(argc==2);
#ifdef WS63_AUDIO_PCM_SECURE
    mic=1;
#endif
    prefix_case((unsigned)strtoul(argv[1],NULL,10));
    puts("Owned prefix marker lifetime model PASS; no RF/head-owner claim");return 0;
}
