/* A separate Host target receives its storage ABI from ws63_audio_core. */
#include "ws63_audio_media.h"
#include "ws63_audio_periodic.h"

int pcm_host_pool_matches(void)
{
    const uint16_t capacity = audio_pool_capacity();
    return sizeof(((audio_reassembly *)0)->bytes) == capacity &&
           sizeof(((audio_periodic_slot *)0)->bytes) == capacity;
}
