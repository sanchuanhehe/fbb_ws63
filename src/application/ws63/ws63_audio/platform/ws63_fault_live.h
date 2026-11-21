#ifndef WS63_FAULT_LIVE_H
#define WS63_FAULT_LIVE_H
#include "ws63_native_iob.h"
#include "ws63_native_tx.h"
#include "ws63_native_work.h"
#if !defined(WS63_AUDIO_PCM_R1_FAILURES) || !defined(WS63_AUDIO_PCM_HOST_HISTORY) || !defined(WS63_AUDIO_PCM_HOST_STAGES)
#error Fault live snapshot requires existing bounded Host/R1 history
#endif
/* Copied once on the first FAULT task callback BEFORE logging/cancellation.
 * Public core is already FAULTED/RX-cleared. Native state may already be faulted
 * for a backend-origin notice: do not label this the core's exact fault instant.
 * One endpoint-owned value, then the existing retirement slot owns its copy. */
typedef struct {
    uint64_t before_us,after_us;
    uint32_t seen,parent,stream,core_generation,event_type,operation,public_state;
    audio_result result,channel_result,rx_result,host_result;
    uint32_t native_epoch,rx_epoch,owner_queued,owner_inflight,owner_streaming,owner_associated;
    uint32_t rx_seen,rx_pushed,rx_failed,rx_stopped,rx_stale,rx_invalid;
    uint8_t ready,busy,working,receiving,transmitting,receive_closed,map_pending,radio_lost;
    ws63_rx_fault_state rx;
    ws63_native_tx_stats tx;
    ws63_host_snapshot host;
} ws63_fault_live;
_Static_assert(sizeof(ws63_fault_live)<=2560,"bounded fault metadata, not a media queue");
audio_result audio_service_session_fault_live(uint32_t parent,uint32_t stream,ws63_fault_live *);
#endif
