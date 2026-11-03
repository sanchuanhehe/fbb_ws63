#ifndef WS63_PCM_GPIO_H
#define WS63_PCM_GPIO_H
#include "ws63_native_tx.h"
/* Explicit single-stream measurement fixture. No payload or native ownership. */
void ws63_pcm_gpio_bind(uint32_t parent,uint32_t epoch,uint32_t id,uint32_t instant);
audio_result ws63_pcm_gpio_start(unsigned node,uint32_t session,uint32_t parent,uint32_t stream);
void ws63_pcm_gpio_generated(uint32_t stream,uint32_t frame,uint64_t enter,uint64_t done);
void ws63_pcm_gpio_submitted(uint32_t stream,uint32_t frame,uint32_t ticket,audio_result result,
    uint64_t before,uint64_t after);
void ws63_pcm_gpio_native(uint32_t stream,const ws63_native_tx_result *result);
void ws63_pcm_gpio_received(uint32_t stream,uint32_t frame,uint16_t sequence,uint64_t at);
void ws63_pcm_gpio_consumed(uint32_t stream,uint32_t frame,uint16_t sequence,uint64_t enter,uint64_t done);
void ws63_pcm_gpio_end(audio_result endpoint_fault);
#endif
