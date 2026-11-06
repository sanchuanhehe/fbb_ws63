#ifndef RECEIVE_BUDGET_FIXTURE_H
#define RECEIVE_BUDGET_FIXTURE_H
#include "ws63_audio.h"
/* Host-only v2 completion/projection metadata; not calibrated air evidence. */
static audio_rx_info frame_info(uint16_t seq,uint64_t complete,uint64_t target)
{
    audio_rx_info i={.sequence=seq,.length=320,.status=AUDIO_RX_VALID,.time_quality=AUDIO_TIME_LOCAL,
        .delivery={.version=AUDIO_RX_RECEIVE_BUDGET_VERSION,.reason=AUDIO_DELIVERY_VALID,
            .assembly_status=AUDIO_RX_VALID,.target_us=target,.deadline_us=target+2000,
            .observed_us=target+500,.completion_valid=1,.complete_before_us=complete,
            .complete_after_us=complete+10,.receive_buffer_us=60000,
            .projection={.earliest_us=target-10,.latest_us=target,.protocol_tick=200,
                .mapping_sequence=8,.schedule_epoch=3,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION}}};
    return i;
}
#endif
