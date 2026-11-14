#ifndef WS63_NATIVE_IOB_UPDATE_INSTALL_H
#define WS63_NATIVE_IOB_UPDATE_INSTALL_H
#include "ws63_native_iob_update.h"
#include "ws63_native_tx.h"
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
#include "audio_iob_collect.h"
#endif

/* First native execution profile: unchanged PCM/PHY/geometry/period and a
 * normally negotiated phase change. Mandatory internal resource guard must
 * prove EMPTY media (associated paths may exist, but TX is paused/free and
 * public/reassembly/sink have no frames) plus manager/parent
 * serialization. This is NOT the future streaming/AUTO admission boundary.
 * No application callback may be supplied. phase0 publication,1 actual START;
 * other calls pass0 on the Host. Bounded, no waits/allocation/printing. */
typedef audio_result (*ws63_iob_empty_guard)(void *,unsigned);
typedef enum {
    WS63_UPDATE_TX_QUIET, WS63_UPDATE_RX_QUIET, WS63_UPDATE_IDENTITY,
    WS63_UPDATE_RESERVE, WS63_UPDATE_REFRESH, WS63_UPDATE_TARGET,
    WS63_UPDATE_PUBLISH, WS63_UPDATE_READBACK, WS63_UPDATE_AFTER_IDENTITY,
    WS63_UPDATE_CONTROL_QUIET, WS63_UPDATE_WAIT_COUNT
} ws63_update_wait_step;
typedef struct {
    uint64_t first_us,last_us; /* first entry / last return, NOT CPU duration */
    uint32_t calls,busy;
    audio_result result;
} ws63_update_wait_record;
typedef struct {
    ws63_update_wait_record wait[WS63_UPDATE_WAIT_COUNT];
    ws63_iob_identity_receipt ended[2];
    ws63_parent_guard_trace parent[2]; /* last original guard call in each phase */
    ws63_open_map_status map_control;
    ws63_period_attempt attempt,first_cursor_retry;
    uint32_t cursor_retries;
    audio_result map_result;
    uint8_t map_observed;
    uint64_t armed_us;
    /* 1 identity,2 resources,3 post-resource identity,4 parent/map,
     * 5 parent budget,6 passed. One retained last call per phase0/1. */
    uint8_t guard_checkpoint[2],saturated;
    audio_result guard_result[2];
} ws63_update_progress;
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
    ws63_update_progress progress; /* fixed evidence, reset only for a new retained job */
    ws63_iob_empty_guard resource_guard;
    void *resource_user;
    uint32_t *rx_epoch; /* same serialized service owner, borrowed through cleanup */
    uint64_t deadline_us;
    uint32_t sequence,old_revision,new_revision,progress_sequence;
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
    /* Fixed owner workspace, not another media pool. Cookie pins RX copies;
     * source generation and RX epoch stay unchanged during this cutover. */
    ws63_iob_schedule_position media_position;
    ws63_native_tx_prefix media_tx;
    ws63_native_rx_prefix media_rx;
    uint32_t media_generation,media_epoch;
    uint8_t media;
#endif
#ifdef WS63_AUDIO_IOB_UPDATE_ENABLED
    uintptr_t retry_environment,retry_node,retry_configuration;
    uint32_t retry_task;
#endif
    uint8_t bound,rx_held,tx_held,schedule_held,published,cancelling,epoch_advanced,retired;
} ws63_iob_update_install;

/* No native resources are acquired by bind. Use the existing single LLCP
 * callback/control_event and core request/poll/take; successful completion
 * still requires selector_commit BEFORE take. Continue polling fault cleanup.
 * No production caller may use this profile while PCM/media is enabled. */
audio_result ws63_native_iob_update_install_bind(ws63_iob_update_install *,ws63_native_channel *,
    audio_iob_labels *,const ws63_iob_update_window *,ws63_iob_empty_guard,void *,uint32_t *rx_epoch);
/* Distinct continuously supplied BN1/FT1 phase-only profile. No global drain
 * or epoch change. guard must check the live media owner even in native START
 * context. Successful retirement also requires actual old EEQ END/readback,
 * old TX Host-take and RX copy/borrower prefixes, never these snapshots alone.
 * Default build returns UNSUPPORTED; no private header grants capability. */
audio_result ws63_native_iob_update_install_bind_media(ws63_iob_update_install *,ws63_native_channel *,
    audio_iob_labels *,const ws63_iob_update_window *,ws63_iob_empty_guard,void *,uint32_t *rx_epoch,uint32_t source_generation);
#ifdef WS63_AUDIO_IOB_MEDIA_UPDATE
/* Serialized Host-only accepted views; no caller may retain them past a Host
 * call or mutate them. TX readiness is actual native publication, while RX
 * new-group identity requires a fresh verified native readback. */
audio_result ws63_native_iob_update_timeline(ws63_iob_update_install *,audio_iob_collect_cutover *);
audio_result ws63_native_iob_update_rx_axis(ws63_iob_update_install *,uint64_t counter,
    const audio_iob_wire **,uint64_t *origin);
#endif
#endif
