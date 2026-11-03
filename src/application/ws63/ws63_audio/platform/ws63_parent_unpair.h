#ifndef WS63_PARENT_UNPAIR_H
#define WS63_PARENT_UNPAIR_H
#include "ws63_audio.h"
#include "sle_connection_manager.h"
/* One boot-scoped, explicitly requested SDK removal of one disconnected peer.
 * The SDK may persist key removal. No key bytes or native field writes here.
 * Completion includes native command and notification drains, not merely the
 * API return/callback. Never reuse storage for another request. */
typedef struct {
    sle_addr_t peer;
    long task;
    uint64_t deadline_us,last_us;
    errcode_t api_status,callback_status;
    audio_result fault;
    uint32_t foreign;
    uint8_t state,issuing,seen,initial_record;
} ws63_parent_unpair;
audio_result ws63_parent_unpair_begin(ws63_parent_unpair *,const sle_addr_t *,uint64_t);
audio_result ws63_parent_unpair_poll(ws63_parent_unpair *,uint64_t);
void ws63_parent_unpair_notify(ws63_parent_unpair *,const sle_addr_t *,errcode_t);
#endif
