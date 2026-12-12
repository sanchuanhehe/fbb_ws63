#ifndef HI3372_PEER_SOURCE_IDENTITY_H
#define HI3372_PEER_SOURCE_IDENTITY_H
#include <stdbool.h>
#include <stdint.h>

bool hi3372_source_identity_start(void);
void hi3372_source_identity_up_locked(uint32_t generation,uint16_t conn);
void hi3372_source_identity_down_locked(void);
/* Keeps the verified one-shot parent available for the reverse SSAP read. */
void hi3372_source_identity_wait(void);
uint8_t hi3372_source_identity_observed(uint32_t generation,uint16_t conn);
#ifdef HI3372_PEER_CONTROL
/* Implemented by the connection owner. Caller holds its IRQ lock. */
bool hi3372_control_authorized_locked(uint32_t generation,uint16_t conn);
/* Read the real server-assigned handles for this authenticated parent.
 * Caller holds the connection lock. On failure both outputs are unchanged. */
bool hi3372_control_handles_locked(uint32_t generation,uint16_t conn,uint16_t *method,uint16_t ap[2]);
#endif
#endif
