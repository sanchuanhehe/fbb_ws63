#ifndef AUDIO_IOB_LIFECYCLE_H
#define AUDIO_IOB_LIFECYCLE_H
#include "ws63_native_llcp.h"
/* Opt-in real-signaling lifecycle campaign; no PCM payload or public backend
 * capabilities. Runs on the existing Host owner task, no debugger parameters. */
audio_result audio_iob_lifecycle_init(int parent_loss,int live_map,int pcm_pdu);
void audio_iob_lifecycle_bind(uint16_t acb,uint8_t role,uint32_t generation);
audio_result audio_iob_lifecycle_event(uint32_t generation,ws63_llcp_event event,
    uint16_t opcode,const audio_iob_wire *value);
int audio_iob_lifecycle_poll(void); /*2 request parent drop once,1 complete,0 pending,negative failure*/
int audio_iob_lifecycle_expects_parent_loss(void);
void audio_iob_lifecycle_abort(void);
#endif
