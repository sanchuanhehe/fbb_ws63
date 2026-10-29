#ifndef WS63_NATIVE_HCI_H
#define WS63_NATIVE_HCI_H
#include "ws63_audio.h"
/* Private hash-pinned Host classification command, NOT ISO admission.
 * G parent owner task only; global Controller classification can affect all
 * links on that Controller. One outstanding request. Input copied; native
 * Host queue owns node/payload after submission and manages credit/timers.
 * OK=accepted, not command complete or map effective. No synchronous waiting,
 * cancellation/free of native-owned memory, or user callback from the hook. */
typedef struct {
    uint32_t generation;
    uint16_t native_status,controller_status,response_length;
    audio_result result;
} ws63_native_hci_result;
audio_result ws63_native_hci_classify(uint16_t acb,uint32_t generation,const uint8_t map[10]);
/* Owner task consumes a completed result. BUSY leaves resources/results owned;
 * wrong generation never consumes. Completion can be collected after parent
 * disconnect; only a real native remove/clear callback retires this request. */
audio_result ws63_native_hci_take_result(uint16_t acb,uint32_t generation,ws63_native_hci_result *out);
void gle_hci_cmd_send_proc_cbk(void *node,const void *response,uint16_t length,uint16_t status);
#endif
