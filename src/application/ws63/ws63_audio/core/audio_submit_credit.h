#ifndef AUDIO_SUBMIT_CREDIT_H
#define AUDIO_SUBMIT_CREDIT_H
#include "ws63_audio.h"

/* Private Host snapshot. One backend, one TX stream. All owned copies
 * belong to this stream generation, including completions awaiting poll.
 * Generation zero means no snapshot. No reservation or dispatch authority. */
typedef struct { uint32_t generation; uint16_t capacity,owned; } audio_submit_credit;
audio_result audio_backend_submit_credit(audio_context *,uint32_t generation,audio_submit_credit *);
#endif
