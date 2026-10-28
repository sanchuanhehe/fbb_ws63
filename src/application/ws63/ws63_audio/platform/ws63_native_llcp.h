#ifndef WS63_NATIVE_LLCP_H
#define WS63_NATIVE_LLCP_H
#include "audio_iob_wire.h"
#include "audio_radio_time.h"
/* V2.2.0 control transport, NOT ISO establishment. Bind on the Host task after
 * normal ACB connection. Upper lifecycle owns admission/instant/procedure rules.
 * Generation must strictly increase across this module's successful binds.
 * Two bounded bindings, four ingress slots each, ONE outstanding native TX.
 * PCM/data/credit are separate. Callback data is borrowed until return. */
typedef enum { WS63_LLCP_RX, WS63_LLCP_TX_ACK, WS63_LLCP_PEER_REJECT,
               WS63_LLCP_FAULT, WS63_LLCP_PEER_UNKNOWN } ws63_llcp_event;
typedef void (*ws63_llcp_callback)(void *user,uint32_t generation,
    ws63_llcp_event event,uint16_t opcode,const audio_iob_wire *value,audio_result result);
typedef struct {
    uint32_t received,delivered,acked,submitted,invalid,overflow,destroyed;
    uint32_t unsupported,security_rejected;
    uint16_t queued,high_water;
} ws63_llcp_stats;
audio_result ws63_native_llcp_bind_peer(const uint8_t peer[6],uint32_t generation,
    ws63_llcp_callback callback,void *user,uint16_t *acb,uint8_t *role);
audio_result ws63_native_llcp_send(uint16_t acb,uint16_t opcode,const audio_iob_wire *value);
audio_result ws63_native_llcp_reject(uint16_t acb,uint16_t request_opcode,uint8_t reason);
/* Close cancels queued ingress, prevents new submissions; BUSY until outstanding
 * native TX ACK or parent destruction. No forced release of Controller-owned TX.
 * Reentrant close is asynchronous: BUSY while poll callback is active. */
audio_result ws63_native_llcp_close(uint16_t acb);
audio_result ws63_native_llcp_poll(void);
void ws63_native_llcp_get_stats(ws63_llcp_stats *out);
/* Host-owner snapshot, from a NEW native event after bind, never the initial
 * predicted T fields. Returns BUSY until observed, STALE after100ms. Does not
 * latch the radio clock (unsafe while idle) or claim an E2E timing bound. */
audio_result ws63_native_llcp_reference(uint16_t acb,uint32_t generation,
    audio_radio_reference *out);
/* Original native sync update still runs exactly once, including unbound ACBs.
 * Adds only a bounded observation; no application callback or allocation. */
void evt_task_gle_acb_save_time_info(void *env,const void *event_info);
/* Called only with the actually ACKed packet, before its native TXPD is freed.
 * Returns1 iff this binding owns that exact packet; never calls application. */
int ws63_native_llcp_ack(void *env,uint16_t acb,const volatile uint8_t *packet,size_t available);
const void *__wrap_evt_task_gle_acb_get_llcp_desc_tbl(uint16_t *count);
void evt_task_gle_acb_recv_llcp(void *env,const uint8_t *packet,uint16_t length);
int evt_task_gle_acb_destory(uint16_t acb);
void evt_task_gle_acb_env_deinit(void);
#endif
