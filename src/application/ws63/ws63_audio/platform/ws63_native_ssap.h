#ifndef WS63_NATIVE_SSAP_H
#define WS63_NATIVE_SSAP_H
#include "audio_ssap.h"

/* Pinned libbth_gle ABI, Host FSM task ONLY. Not a second channel consumer.
 * Bind after normal channel establishment and verified initial information.
 * The caller supplies discovered method/access callbacks and actual security
 * checks. No private method handles or success stubs are created here.
 * Call/poll/close/detach must be marshalled onto the same Host FSM task as RX.
 * Poll periodically for TX/backpressure/timeouts even when no RX arrives.
 * Fault callback must tear down the actual native channel; never rebind it. */
typedef struct {
    uint32_t delegated, received, invalid, stale, send_accepted, send_failed;
    uint32_t native_deferred, native_resumed, queue_overflow, wrong_task;
    uint32_t native_disconnect, detach_failed;
    uint32_t info_rejected, info_unsolicited, info_validated;
    uint32_t native_queued,native_delivered,native_discarded,native_cancelled,native_alloc_failed;
    uint32_t detach_deferred;
    uint32_t prebind_queued,prebind_delivered,prebind_discarded;
    uint32_t tm_queued,tm_delivered,tm_discarded,tm_cancelled,tm_rejected;
    uint32_t tm_quarantine_overflow;
    /* One exact-envelope TM -> indication transition in the same custody
     * slot. Pending counts both allocations' lifetimes during the overlap;
     * high is per binding, not a global pool/heap or media measurement. */
    uint32_t tm_handoffs,tm_handoff_rejected,native_pending_high;
    uint32_t indication_slot_full,tm_slot_full,core_rx_full;
} ws63_native_ssap_stats;
#ifdef WS63_AUDIO_QUERY_RESPONDER
/* Synchronous, non-owning observation of the sole watched generation after native framing checks. */
void ws63_query_responder_ingress(uint32_t generation,uint16_t lcid,const uint8_t *p,uint16_t length);
#endif
/* Reserve an owner before initiating/accepting this peer connection. Guards
 * pre-bind native RX using the same fixed packet slots as bound RX. Unwatched
 * peers keep the original native path. Host-only; exact generation required. */
audio_result ws63_native_ssap_watch_peer(const uint8_t address[6],uint32_t generation);
audio_result ws63_native_ssap_watch_status(const uint8_t address[6],uint32_t generation);
/* Read-only exact watched generation: no bound adapter, native TL or queued
 * TM/SSAP envelopes. Keeps watch ownership; caller also fences native callbacks. */
audio_result ws63_native_ssap_watch_quiescent(const uint8_t address[6],uint32_t generation);
audio_result ws63_native_ssap_watch_retire(const uint8_t address[6],uint32_t generation);
audio_result ws63_native_ssap_bind(uint16_t lcid,uint32_t generation,uint16_t mtu,
    int fragmentation,const audio_ssap_ops *application);
/* Host-only peer lookup avoids treating public conn_id as a native LCID. */
audio_result ws63_native_ssap_bind_peer(const uint8_t address[6],uint32_t generation,
    const audio_ssap_ops *application,uint16_t *lcid);
audio_result ws63_native_ssap_catalog(uint16_t lcid,const audio_ssap_member *,uint8_t,audio_ssap_found,void *);
audio_result ws63_native_ssap_discover(uint16_t lcid,uint8_t type,uint16_t first,uint16_t last);
/* Same single Host owner and borrowed-RX copy path as methods. Event NTF only;
 * properties/IND/ACK are not intercepted by this partial event extension. */
audio_result ws63_native_ssap_events(uint16_t lcid,const uint16_t *,uint8_t,audio_ssap_event,void *);
audio_result ws63_native_ssap_notify(uint16_t lcid,uint16_t handle,const uint8_t *,uint16_t);
int ws63_native_ssap_handle_exists(uint16_t handle);
audio_result ws63_native_ssap_call(uint16_t lcid,uint16_t handle,int command,
    const uint8_t *data,uint16_t length);
/* Same sole protocol owner. defer only inside its method callback; respond
 * outside callbacks on the Host task. See audio_ssap response-token contract. */
audio_result ws63_native_ssap_defer(uint16_t lcid,audio_ssap_response_token *);
audio_result ws63_native_ssap_respond(uint16_t lcid,audio_ssap_response_token,uint8_t error,
    const uint8_t *,uint16_t);
audio_result ws63_native_ssap_poll(void);
audio_result ws63_native_ssap_close(uint16_t lcid);
/* Requires native channel gone, core quiescent and all delegated FSM messages
 * consumed/cancelled. The caller retries BUSY after native event dispatch. */
audio_result ws63_native_ssap_detach(uint16_t lcid);
/* Read-only absence check, after this generation's actual service close.
 * Requires no native TL or extension binding; active/new bindings are rejected.
 * Caller retains the LCID/generation identity; this does not detach anything. */
audio_result ws63_native_ssap_quiescent(uint16_t lcid,uint32_t generation);
/* Read-only LOCAL progress fence on a live exact-generation binding. No
 * extension RX/TX/assembly/reserved response or native CS task/transaction.
 * OK means handed to native transport, NOT DLI retirement/RF ACK/peer receipt.
 * Never pumps callbacks, closes, detaches, resets timers or clears ownership. */
audio_result ws63_native_ssap_local_idle(uint16_t lcid,uint32_t generation);
void ws63_native_ssap_get_stats(ws63_native_ssap_stats *out);
void __wrap_ssap_recv_tm_data_cbk(uint32_t type,void *borrowed_message);
/* Native owned-envelope producer; not an application/test injection API. */
void gle_tm_data_recv(void *owned_message);
void cs_task_send(void *link);
void __wrap_gle_ssap_delete_tl_link_by_addr(const uint8_t *address,uint32_t length,uint32_t reason);
void __wrap_ssapc_exchange_info_rsp_handle(void *link,const uint8_t *pdu,uint32_t length);
void __wrap_ssaps_exchange_info_req_handle(void *link,const uint8_t *pdu,uint32_t length);
#endif
