#ifndef HI3372_PEER_CONFIGURE_H
#define HI3372_PEER_CONFIGURE_H
#include "peer_capabilities.h"
#include "audio_service_peer.h"

typedef struct { uint16_t handle, length; uint8_t *value; } native_method;
void hi3372_configure_source(uint32_t gen,uint8_t client,uint16_t conn,
    uint16_t as_first,uint16_t as_last,const audio_as_peer_endpoint *source);
void hi3372_configure_sink(uint32_t gen,uint8_t client,uint16_t conn,const audio_as_peer_endpoint *sink);
bool hi3372_configure_active_locked(void);
bool hi3372_configure_link_locked(uint32_t,uint8_t,uint16_t);
void hi3372_configure_down_locked(void);
#ifdef HI3372_NATIVE_MEDIA
/* Serialized AS task, after hi3372_peer_run_open returns, IRQ lock held.
 * True establishes only local control closure on a disconnected parent.
 * Member, data paths, RX borrows and credits require separate evidence. */
bool hi3372_configure_fault_closed_locked(uint32_t gen,uint16_t conn);
#endif
void hi3372_configure_property_locked(uint8_t,uint16_t,native_property *,errcode_t);
void hi3372_configure_complete_locked(uint8_t,uint16_t,native_completion *,errcode_t);
void hi3372_configure_read_locked(uint8_t,uint16_t,native_read *,errcode_t);
void hi3372_configure_response(uint8_t,uint16_t,native_method *);
#ifdef HI3372_NATIVE_CONTROLLER_GROUP
bool hi3372_configured_duplex_qos(uint32_t,uint8_t,uint16_t,audio_as_sle_qos *);
#endif
#ifdef HI3372_NATIVE_OPEN_CONTROL
void hi3372_peer_run_open(uint32_t,uint8_t,uint16_t);
#endif
#endif
