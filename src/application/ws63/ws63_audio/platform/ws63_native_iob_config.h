#ifndef WS63_NATIVE_IOB_CONFIG_H
#define WS63_NATIVE_IOB_CONFIG_H
#include "ws63_audio.h"

/* PRIVATE, hash-pinned construction boundary, NOT standard ISO admission.
 * Explicit native ticks are 125us. Their mapping from standard first/second
 * airtime and gaps is still unverified. Only unencrypted GFSK/1MHz, shared
 * bidirectional PID/CRC24 and one new packet/flush=1 are supported here.
 * Caller supplies the validated future anchor/channel map in legacy80 and
 * serializes lifecycle work. Construction locks task scheduling; an optional
 * publication guard also locks IRQs across the scheduler call. map_valid opts
 * into installing the SED map before scheduling and restoring it on updates.
 * No radio-ready/established callback or PCM capability is implied by OK. */
/* Private publication guard: bounded, no waits/allocations/callbacks. Invoked
 * with IRQs locked immediately before and after the native scheduler call.
 * A post-publication failure MUST retain native resources, not unwind/free an
 * already published task. user is borrowed only until start returns. */
typedef audio_result (*ws63_native_iob_guard)(void *user,uint16_t handle,int published);
typedef struct {
    uint32_t generation, shared_pid, shared_crc24;
    uint16_t group_ticks, event_ticks, first_offset_ticks, reservation_ticks;
    uint8_t event_count, role; /* 0 G, 1 T */
    uint8_t map_valid,sed_map[10];
    ws63_native_iob_guard guard;
    void *guard_user;
} ws63_native_iob_config;

typedef struct {
    uint32_t generation, syncword;
    int native_status;
    audio_result admission;
    uint16_t handle;
    uint8_t installed, scheduler_called, retained;
} ws63_native_iob_build;
/* legacy80 is copied; never modified or retained. Result is initialized even
 * on rejection (handle=UINT16_MAX). A nonzero retained means native resources
 * remain possibly referenced: report fault, DO NOT free/reuse or call it stopped.
 * Native destruction/global deinit retire the private binding before free.
 * Late events remain the responsibility of the Host generation/owner gate. */
audio_result ws63_native_iob_start_configured(const void *legacy80,
    const ws63_native_iob_config *config, ws63_native_iob_build *result);

/* Overlay hooks. Unowned legacy construction/update retains original behavior. */
void evt_task_gle_iob_init_sed(void *env);
void evt_task_gle_iob_init_link_param(void *env);
void evt_task_gle_iob_update_sed(void *env);
int evt_task_gle_iob_create_es_task(void *env, const void *parameters);
int evt_task_gle_iob_destory(uint16_t handle); /* vendor spelling */
void evt_task_gle_iob_env_deinit(void);
#endif
