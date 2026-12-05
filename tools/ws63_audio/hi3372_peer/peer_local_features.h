#ifndef HI3372_PEER_LOCAL_FEATURES_H
#define HI3372_PEER_LOCAL_FEATURES_H

#include <stdint.h>

enum { HI3372_LOCAL_FEATURES_MAGIC = 0x464c4350, HI3372_LOCAL_FEATURES_SIZE = 84 };
typedef struct {
    uint32_t magic, version, size, started, allocated, queue_returned;
    uint32_t send_calls, send_returns, send_rc, ingress_events, recorded;
    uint32_t retired, retire_reason, window_ended, malformed;
    uint8_t command[5], event[18];
} hi3372_local_features_record;

extern hi3372_local_features_record hi3372_pcm_local_features_record;
void hi3372_peer_read_local_features(void);

#endif
