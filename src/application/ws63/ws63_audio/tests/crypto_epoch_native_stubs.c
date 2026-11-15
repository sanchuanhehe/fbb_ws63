/* Shared native model fallbacks. Actual adapter definitions override the
 * weak gates in composed tests; none of this file enters SDK firmware. */
#include "ws63_audio.h"
#include "ws63_native_task_heap.h"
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

__attribute__((weak)) uint32_t g_macro_cfg_flags;
static uint32_t task_model_pool;
__attribute__((weak)) uint8_t *m_aucSysMem0=(uint8_t *)&task_model_pool;
__attribute__((weak)) int ws63_aes_task_heap_claim(void *pool,void *p,ws63_crypto_task_token *out)
{(void)pool;(void)p;(void)out;return 0;}
__attribute__((weak)) int ws63_aes_task_heap_finish(ws63_crypto_task_token t,void *p,uint32_t result)
{(void)t;(void)p;(void)result;assert(0);return 0;}

__attribute__((weak)) audio_result ws63_native_ecc_quiescent(void) {return AUDIO_OK;}
__attribute__((weak)) audio_result ws63_native_ecc_lifecycle_ready(int cold) {(void)cold;return AUDIO_OK;}

__attribute__((weak)) audio_result ws63_native_host_mp_quiescent(void) {return AUDIO_OK;}
