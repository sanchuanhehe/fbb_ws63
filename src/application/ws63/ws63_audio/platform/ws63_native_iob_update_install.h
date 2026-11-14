#ifndef WS63_NATIVE_IOB_UPDATE_INSTALL_H
#define WS63_NATIVE_IOB_UPDATE_INSTALL_H
#include "ws63_native_iob_update.h"
#include "ws63_native_tx.h"

/* First native execution profile: unchanged PCM/PHY/geometry/period and a
 * normally negotiated phase change. Mandatory internal resource guard must
 * prove EMPTY media (associated paths may exist, but TX is paused/free and
 * public/reassembly/sink have no frames) plus manager/parent
 * serialization. This is NOT the future streaming/AUTO admission boundary.
 * No application callback may be supplied. phase0 publication,1 actual START;
 * other calls pass0 on the Host. Bounded, no waits/allocation/printing. */
typedef audio_result (*ws63_iob_empty_guard)(void *,unsigned);
typedef struct {
    ws63_native_iob_update select; /* ops.user points to this initial member */
    audio_iob_update_owner core;
    ws63_native_iob_start_plan plan;
    ws63_iob_parent parent;
    audio_iob_update_preparation prepared;
    ws63_native_schedule_view view;
    ws63_native_schedule_request request;
    ws63_iob_schedule_lease lease;
    ws63_native_rx_drain rx;
    ws63_native_tx_drain tx;
    ws63_first_map first;
    ws63_iob_update_identity before,after;
    ws63_iob_period_status programmed;
    ws63_iob_empty_guard resource_guard;
    void *resource_user;
    uint32_t *rx_epoch; /* same serialized service owner, borrowed through cleanup */
    uint64_t deadline_us;
    uint32_t sequence,old_revision,new_revision;
    uint8_t bound,rx_held,tx_held,schedule_held,published,cancelling,epoch_advanced,retired;
} ws63_iob_update_install;

/* No native resources are acquired by bind. Use the existing single LLCP
 * callback/control_event and core request/poll/take; successful completion
 * still requires selector_commit BEFORE take. Continue polling fault cleanup.
 * No production caller may use this profile while PCM/media is enabled. */
audio_result ws63_native_iob_update_install_bind(ws63_iob_update_install *,ws63_native_channel *,
    audio_iob_labels *,const ws63_iob_update_window *,ws63_iob_empty_guard,void *,uint32_t *rx_epoch);
#endif
