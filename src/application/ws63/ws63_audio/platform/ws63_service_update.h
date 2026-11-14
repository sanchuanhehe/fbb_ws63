#ifndef WS63_SERVICE_UPDATE_H
#define WS63_SERVICE_UPDATE_H
#include "ws63_native_iob_update_install.h"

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
} ws63_service_update;
struct ws63_service_channel;
audio_result ws63_service_update_poll(struct ws63_service_channel *,int cancelling);
audio_result ws63_service_update_event(struct ws63_service_channel *,uint32_t,ws63_llcp_event,
    uint16_t,const audio_iob_wire *,audio_result);
audio_result ws63_service_update_report(struct ws63_service_channel *);
int ws63_service_update_quiet(const struct ws63_service_channel *);
#endif
