#ifndef WS63_NATIVE_IOB_UPDATE_INTERNAL_H
#define WS63_NATIVE_IOB_UPDATE_INTERNAL_H
#include "ws63_native_iob_update.h"
/* Shared private backend guards, not public audio or Controller ABI. */
audio_result ws63_iob_update_enter(ws63_native_iob_update *);
audio_result ws63_iob_update_live(ws63_native_iob_update *,const audio_iob_wire *,
    uint32_t,ws63_iob_schedule_position *);
/* Final publication guard: bounded scalar/identity/native-position checks,
 * no wire encoding or clocks. Wire is Host-owned and validated before entry. */
audio_result ws63_iob_update_position(ws63_native_iob_update *,ws63_iob_schedule_position *);
#endif
