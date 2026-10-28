#ifndef WS63_NATIVE_SSAP_H
#define WS63_NATIVE_SSAP_H
#include "audio_ssap.h"

/* Pinned libbth_gle ABI, Host FSM task ONLY. Not a second channel consumer.
 * Bind after normal channel establishment and verified initial information.
 * The caller supplies discovered method/access callbacks and actual security
 * checks. No private method handles or success stubs are created here.
 * Call/poll/close/detach must be marshalled onto the same Host FSM task as RX.
 * Poll periodically for TX/backpressure/timeouts even when no RX arrives.
 * Fault callback must tear down the actual native channel; never rebind it. */
typedef struct {
    uint32_t delegated, received, invalid, stale, send_accepted, send_failed;
    uint32_t native_deferred, native_resumed, queue_overflow, wrong_task;
} ws63_native_ssap_stats;
audio_result ws63_native_ssap_bind(uint16_t lcid,uint32_t generation,uint16_t mtu,
    int fragmentation,const audio_ssap_ops *application);
audio_result ws63_native_ssap_call(uint16_t lcid,uint16_t handle,int command,
    const uint8_t *data,uint16_t length);
audio_result ws63_native_ssap_poll(void);
audio_result ws63_native_ssap_close(uint16_t lcid);
/* Succeeds only after native channel has disappeared AND core is quiescent. */
audio_result ws63_native_ssap_detach(uint16_t lcid);
void ws63_native_ssap_get_stats(ws63_native_ssap_stats *out);
void __wrap_ssap_recv_tm_data_cbk(uint32_t type,void *borrowed_message);
void cs_task_send(void *link);
#endif
