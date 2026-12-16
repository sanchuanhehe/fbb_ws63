/* Consumer outside the SDK directory. No Host fixtures or private headers. */
#include "pcm_terminal.h"
#ifdef __has_include
#if __has_include("ws63_audio_backend.h")
#error "Backend headers leaked into the PCM application"
#endif
#endif

int pcm_host_pool_matches(void);

int main(void)
{
    pcm_terminal terminal = {0};
    audio_callbacks cb = pcm_terminal_callbacks(&terminal);
    audio_pcm_format pcm = audio_pcm_16k(10000);
    return !cb.event || !cb.sent || !cb.receive || !cb.consume || cb.user != &terminal ||
           !pcm_host_pool_matches() || audio_pool_capacity() != AUDIO_MAX_SDU ||
           pcm.sdu_bytes != 320 ||
           audio_pcm_validate(&pcm) != AUDIO_OK;
}
