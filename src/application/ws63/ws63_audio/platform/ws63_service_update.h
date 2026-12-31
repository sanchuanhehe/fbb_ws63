#ifndef WS63_SERVICE_UPDATE_H
#define WS63_SERVICE_UPDATE_H
#include "ws63_native_iob_update_install.h"
#include "ws63_service_tx.h"
#include "ws63_turn_trace.h"

/* Default-OFF empty-ISO integration experiment, NOT a PCM/AUTO capability.
 * Exactly two normally negotiated phase changes, bounded value-only evidence.
 * No packet/native pointers escape the single existing Host/LLCP owner. */
typedef struct {
    audio_iob_update_result result;
    ws63_iob_period_status native;
    ws63_update_progress progress;
    ws63_iob_update_identity before,after;
    ws63_first_map map;
    uint64_t completed_us,radio_us,origin;
    uint32_t rx_epoch,valid_before,valid_after;
    uint8_t label[52],old_wire[56],new_wire[56],indication[9],indication_length;
    uint8_t rx_held,tx_held,schedule_held;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    ws63_native_tx_prefix tx_prefix;
    ws63_native_rx_prefix rx_prefix;
    uint64_t formal_group,formal_us,native_next,native_tx,barrier_us;
    uint32_t source_generation,media_epoch,tx_before,tx_after,rx_before,rx_after;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    uint64_t formal_queued_us;
#endif
#endif
} ws63_service_update_record;
typedef struct {
    ws63_iob_update_install install;
    ws63_service_update_record record[2];
    ws63_iob_rx_phase_stats radio; /* fixed task scratch, not a media queue */
    audio_iob_wire label_trial;
    struct {
        audio_iob_wire wire;
        uint64_t received_us,deadline_us;
        uint32_t generation,epoch;
        uint16_t opcode;
        uint8_t valid;
    } deferred;
    uint64_t deadline_us;
    uint32_t label_sequence,seen_tags,deferred_count,overflow;
    audio_result fault;
    uint8_t used,radio_wait,label_pending,request_pending,reported,done;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    uint64_t formal_group,formal_us;
    uint32_t formal_generation,formal_epoch,sampled_sequence,tx_before,rx_before;
    uint8_t formal_valid;
#ifdef WS63_AUDIO_PCM_BODY_PERIODIC
    /* One value-only witness candidate, not a PCM queue or buffer loan. */
    struct {
        audio_rx_info info;
        uint64_t group,queued_us;
        uint32_t generation,epoch;
        uint8_t valid;
    } formal_pending;
    uint64_t formal_queued_us;
#endif
#endif
} ws63_service_update;
struct ws63_service_channel;
audio_result ws63_service_update_poll(struct ws63_service_channel *,int cancelling);
audio_result ws63_service_update_event(struct ws63_service_channel *,uint32_t,ws63_llcp_event,
    uint16_t,const audio_iob_wire *,audio_result);
audio_result ws63_service_update_report(struct ws63_service_channel *);
int ws63_service_update_quiet(const struct ws63_service_channel *);
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
audio_result ws63_service_update_submit(struct ws63_service_channel *,uint32_t,uint32_t,
    const uint8_t *,uint16_t,uint64_t,uint64_t);
#ifdef WS63_AUDIO_PCM_TX_RESERVE
#ifdef WS63_AUDIO_TURN_RX_GAP
int ws63_service_update_rejoined(struct ws63_service_channel *,uint64_t,uint64_t);
#endif
#ifdef WS63_TURN_OLD_AXIS
int ws63_service_update_old_turn(struct ws63_service_channel *,uint32_t,uint64_t);
#elif defined(WS63_AUDIO_PCM_BODY_PERIODIC)
int ws63_service_update_t_turn_live(struct ws63_service_channel *,uint32_t stream,
    uint32_t ordinal,uint64_t now);
int ws63_service_update_t_window_open(struct ws63_service_channel *,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now);
uint64_t ws63_service_update_t_claim_due(struct ws63_service_channel *,uint32_t stream,
    uint64_t origin,uint32_t ordinal,uint64_t now);
#endif
#endif
audio_result ws63_service_update_submit_periodic(struct ws63_service_channel *,const ws63_service_tx_sdu *);
/* Task-only after the real formal consumer returns; full group is obtained
 * from its borrowed owned periodic slot, never inferred from PCM bytes. */
void ws63_service_update_delivered(struct ws63_service_channel *,audio_stream_handle,const uint8_t *,const audio_rx_info *);
#endif
#endif
