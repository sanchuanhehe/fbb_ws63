#ifndef AUDIO_PDU_EXERCISE_H
#define AUDIO_PDU_EXERCISE_H
#include "ws63_native_iob.h"
/* Control-candidate fixture for the real bounded TX/RX boundary. It does not
 * advertise public PCM service support or bypass the production backend gate. */
audio_result audio_pdu_exercise_begin(uint16_t handle,uint32_t generation,uint8_t role);
void audio_pdu_exercise_receive(const ws63_native_rx *rx);
audio_result audio_pdu_exercise_poll(uint64_t now_ms);
/* Return value describes ownership cleanup ONLY. On OK all fixture resources
 * are retired and *verdict reports content/accounting success or failure.
 * A bad verdict must not prevent native unbind/parent cleanup. On any other
 * result verdict is unchanged; BUSY retains resources and permits retry. */
audio_result audio_pdu_exercise_close(audio_result *verdict);
void audio_pdu_exercise_report(void);
#endif
