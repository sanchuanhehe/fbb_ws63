#ifndef WS63_SERVICE_CHANNEL_H
#define WS63_SERVICE_CHANNEL_H
#include "audio_service_owner.h"
#include "ws63_native_channel.h"
#include "ws63_audio_periodic.h"
/* One static Host-task object per Controller. Explicit partial backend:
 *320B/10ms duplex unencrypted profile only, no START/PCM capability yet.
 * Uses real native calls, never diagnostic injection or copied fake completion.
 * Caller owns the ordinary LLCP binding and routes its callbacks here exactly
 * once; caller must disconnect the actual parent when needs_parent_close is set.
 * Continue poll after errors until retired; never zero live native references. */
typedef struct {
    audio_as_owner *owner;
    ws63_native_channel native;
    audio_periodic_rx rx;
    audio_callbacks callbacks;
    audio_as_channel_request work;
    audio_iob_wire wire;
    long task;
    uint64_t deadline_us;
    uint32_t generation,logical_id,prestart_rx;
    uint16_t acb;
    uint8_t role,bound,io_registered,busy,working,sent,received,acked;
    uint8_t tx_open,ready,closing,needs_parent_close;
    uint8_t reject_pending,reject_sent,reject_acked;
    audio_result fault;
} ws63_service_channel;
audio_result ws63_service_channel_bind(ws63_service_channel *,audio_as_owner *,uint16_t acb,
    uint8_t role,uint32_t logical_id,const audio_callbacks *);
audio_result ws63_service_channel_event(ws63_service_channel *,uint32_t,ws63_llcp_event,
    uint16_t,const audio_iob_wire *,audio_result);
audio_result ws63_service_channel_poll(ws63_service_channel *);
audio_result ws63_service_channel_unbind(ws63_service_channel *);
#endif
