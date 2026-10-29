#ifndef AUDIO_SSAP_H
#define AUDIO_SSAP_H
#include "ws63_audio.h"

/* Private method engine, T/XS 20001-2025 7.4.2 / 7.4.4.2 / 7.4.4.8.
 * One instance belongs to ONE SSAP channel and its single protocol owner.
 * All calls must run on the same serialized Host task, never ISR. receive()
 * only copies; application callbacks run from poll(). Not a second SSAP stack.
 * Discovery, non-method transactions and negotiated feature flags must be
 * coordinated by that owner. This module does not advertise service handles.
 * Base control format only: extended control/transaction IDs not advertised.
 * Ordered fragmentation is bounded; no silent truncation or heap allocation. */
#define AUDIO_SSAP_MTU 256u
#define AUDIO_SSAP_MESSAGE 1024u
#define AUDIO_SSAP_QUEUE 4u
#define AUDIO_SSAP_REQUEST_MS 30000u
#define AUDIO_SSAP_FRAGMENT_MS 1000u

enum { AUDIO_SSAP_CMD=0x12, AUDIO_SSAP_REQ=0x13, AUDIO_SSAP_RSP=0x14 };
typedef struct {
    void *user;
    int (*in_task)(void *user); /* true only on the one owning Host task */
    /* Copies PDU before returning OK. BUSY/NO_CREDIT retains no references.
     * OK is transport acceptance, not peer method completion. */
    audio_result (*send)(void *user, const uint8_t *pdu, uint16_t length);
    /* Return standard SSAP error (0 means permitted). Must check actual
     * handle type and current authentication/authorization/encryption state. */
    uint8_t (*access)(void *user, uint16_t handle);
    uint8_t (*method)(void *user, uint16_t handle, int command,
        const uint8_t *data, uint16_t length, uint8_t *reply, uint16_t *reply_length);
    void (*complete)(void *user, uint32_t generation, uint16_t handle,
        audio_result result, uint8_t peer_error, const uint8_t *data, uint16_t length);
    /* Owner must tear down the channel after timeout/ambiguity or send failure.
     * Base responses have no handle/transaction ID: reopening the same channel
     * after a timeout would allow a late response to complete the wrong call. */
    void (*fault)(void *user, audio_result result);
} audio_ssap_ops;

#define AUDIO_SSAP_MEMBERS 8u
typedef struct { uint16_t handle,uuid; uint8_t category; } audio_ssap_member;
typedef void (*audio_ssap_found)(void *user,uint32_t generation,uint8_t type,
    audio_result result,uint8_t error,const audio_ssap_member *members,uint8_t count);
typedef struct { uint16_t length; uint8_t data[AUDIO_SSAP_MTU]; } audio_ssap_packet;
typedef struct {
    uint8_t active, opcode; uint16_t handle, length;
    uint64_t deadline_ms; uint8_t data[AUDIO_SSAP_MESSAGE+2u]; /* logical handle + parameters */
} audio_ssap_assembly;
typedef struct {
    uint8_t active, opcode, error, request_opcode;
    uint16_t handle, length, offset; uint8_t data[AUDIO_SSAP_MESSAGE];
} audio_ssap_tx;
typedef struct {
    audio_ssap_ops ops;
    audio_result transport_error; /* latched; callbacks only from poll */
    uint32_t generation;
    uint64_t now_ms, request_deadline_ms, peer_deadline_ms;
    uint16_t mtu, pending_handle;
    uint8_t active, closing, faulted, polling, fragment_supported;
    audio_ssap_member members[AUDIO_SSAP_MEMBERS];
    audio_ssap_found found;
    void *found_user;
    uint16_t discovery_end;
    uint8_t member_count,discovery_type,pending_opcode;
    uint8_t pending, request_sent, peer_pending, rx_head, rx_count, tx_head, tx_count;
    audio_ssap_packet rx[AUDIO_SSAP_QUEUE];
    audio_ssap_tx tx[AUDIO_SSAP_QUEUE];
    audio_ssap_assembly assembly[3]; /* CMD, REQ, RSP can interleave */
    uint8_t reply[AUDIO_SSAP_MESSAGE];
} audio_ssap;

/* Standard type4/5, single-complete-response discovery of zero-operation,
 * descriptor-free method/event items. Immutable catalog while channel is live;
 * owner must close before deleting native items. Other discovery stays native. */
audio_result audio_ssap_catalog(audio_ssap *,const audio_ssap_member *,uint8_t,
    audio_ssap_found,void *);
audio_result audio_ssap_discover(audio_ssap *,uint8_t type,uint16_t first,uint16_t last,uint64_t now_ms);
int audio_ssap_owns(const audio_ssap *,const uint8_t *,uint16_t);
audio_result audio_ssap_init(audio_ssap *, const audio_ssap_ops *);
/* A new generation requires a freshly established transport channel; peer
 * fragmentation is the result of real initial information exchange. */
audio_result audio_ssap_open(audio_ssap *, uint32_t generation, uint16_t mtu,
    int peer_fragmentation, uint64_t now_ms);
audio_result audio_ssap_close(audio_ssap *); /* deferred; allowed in callbacks */
audio_result audio_ssap_call(audio_ssap *, uint16_t handle, int command,
    const uint8_t *, uint16_t length, uint64_t now_ms);
/* Non-method PDUs return UNSUPPORTED for the sole owner's existing dispatcher.
 * Owned malformed methods are consumed and rejected by poll(), never delegated.
 * QUEUE_FULL requires transport backpressure or channel teardown, not drop. */
audio_result audio_ssap_receive(audio_ssap *, uint32_t generation, const uint8_t *, uint16_t);
audio_result audio_ssap_transport_failed(audio_ssap *, audio_result);
audio_result audio_ssap_poll(audio_ssap *, uint64_t now_ms);
#endif
