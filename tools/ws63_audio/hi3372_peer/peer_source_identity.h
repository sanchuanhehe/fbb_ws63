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
#endif
