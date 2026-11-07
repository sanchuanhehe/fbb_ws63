#ifndef AUDIO_RECEIVE_CACHE_PROFILE_H
#define AUDIO_RECEIVE_CACHE_PROFILE_H
/* Isolated build policy, not universal support or a runtime reconfiguration
 * API. The accepted SSAP QoS is still authoritative at the channel boundary. */
#ifdef WS63_AUDIO_PCM_RECEIVE_CACHE_MS
#if WS63_AUDIO_PCM_RECEIVE_CACHE_MS != 60 && WS63_AUDIO_PCM_RECEIVE_CACHE_MS != 40 && WS63_AUDIO_PCM_RECEIVE_CACHE_MS != 30 && WS63_AUDIO_PCM_RECEIVE_CACHE_MS != 20
#error Unsupported receive cache experiment
#endif
#define AUDIO_RECEIVE_CACHE_MS WS63_AUDIO_PCM_RECEIVE_CACHE_MS
#else
#define AUDIO_RECEIVE_CACHE_MS 60
#endif
#define AUDIO_RECEIVE_CACHE_US (AUDIO_RECEIVE_CACHE_MS * 1000u)
#define AUDIO_CACHE_STR_(value) #value
#define AUDIO_CACHE_STR(value) AUDIO_CACHE_STR_(value)
#define AUDIO_RECEIVE_CACHE_BOOT "buffer_us=" AUDIO_CACHE_STR(AUDIO_RECEIVE_CACHE_MS) "000"
#endif
