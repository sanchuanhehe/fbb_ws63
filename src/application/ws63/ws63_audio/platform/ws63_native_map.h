#ifndef WS63_NATIVE_MAP_H
#define WS63_NATIVE_MAP_H
#include "ws63_audio.h"
/* Private pinned Controller observation, not a child map installation or RF
 * success event. Protocol maps remain distinct from SED representation.
 * No native pointers are exposed to an application. One latest transaction
 * per bound parent; intermediate history is represented only by counters. */
typedef enum {
    WS63_MAP_QUEUED, WS63_MAP_REFRESH, WS63_MAP_PRE, WS63_MAP_EFFECTIVE,
    WS63_MAP_ACK, WS63_MAP_LATE, WS63_MAP_FAILED
} ws63_map_phase;
typedef struct {
    uint32_t generation,revision,instant;
    uint32_t queued,refreshed,pre,effective,acked,late,failed;
    uint8_t old_map[10],new_map[10],approved,seen_pre,seen_effective;
    audio_result fault;
} ws63_native_map_snapshot;
/* Internal hook publication: caller holds IRQ exclusion; payloads borrowed
 * only for this call. Actual native identities and the live Host generation
 * gate publication. token is compared only, never dereferenced or exposed.
 * A failed observation invalidates this transaction for future map consumers.
 * This does not change native signaling, map selection or task state. */
void ws63_native_llcp_map_record(uint16_t acb,void *env,void *lm,uintptr_t token,
    ws63_map_phase phase,uint32_t instant,const uint8_t *old_map,
    const uint8_t *new_map,int approved);
audio_result ws63_native_llcp_map_snapshot(uint16_t acb,uint32_t generation,
    ws63_native_map_snapshot *out);

void evt_task_gle_acb_add_instant_prog(uint16_t acb,const void *parameters);
void evt_task_gle_acb_refresh_map_instant(void *env,void *packet);
void lm_gle_acb_map_instant_prog_cbk(uint32_t fsm_id,uint8_t phase);
int lm_gle_map_ind_ack_act(void *message);
int lm_gle_map_ind_ack_instant_past_act(void *message);
int lm_gle_llcp_chnl_map_ind_act(void *message);
void lm_gle_acb_set_map(void *lm,uint16_t acb);
#endif
