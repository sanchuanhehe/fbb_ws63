/* Shared native model fallbacks. Actual adapter definitions override the
 * weak gates in composed tests; none of this file enters SDK firmware. */
#include "ws63_audio.h"
#include <assert.h>
int ws63_test_crypto_parent_alive=1;
__attribute__((weak)) int ws63_native_llcp_parent_alive(uint16_t acb,uint32_t generation)
{(void)acb;(void)generation;return ws63_test_crypto_parent_alive;}
__attribute__((weak)) void lm_gle_acb_retrieve_sk(const void *p,uint32_t n,uint32_t tag)
{(void)p;(void)n;(void)tag;assert(0);}
__attribute__((weak)) audio_result ws63_native_crypto_tasks_quiescent(void) {return AUDIO_OK;}
__attribute__((weak)) audio_result ws63_native_aes_tasks_quiescent(void) {return AUDIO_OK;}
__attribute__((weak)) audio_result ws63_native_aes_quiescent(void) {return AUDIO_OK;}
__attribute__((weak)) audio_result ws63_native_crypto_worker_quiescent(void) {return AUDIO_OK;}
__attribute__((weak)) audio_result ws63_native_crypto_messages_quiescent(void) {return AUDIO_OK;}
