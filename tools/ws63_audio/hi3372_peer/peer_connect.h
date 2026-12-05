#ifndef HI3372_PEER_CONNECT_H
#define HI3372_PEER_CONNECT_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

void hi3372_peer_connection_init(void);
bool hi3372_peer_candidate(uint8_t type, const uint8_t address[6], uint8_t status,
                           const uint8_t *data, size_t length);
void hi3372_peer_connect_after_scan(bool scan_complete, uint32_t matched_slot);

#endif
