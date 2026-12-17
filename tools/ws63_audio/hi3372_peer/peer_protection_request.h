#ifndef HI3372_PEER_PROTECTION_REQUEST_H
#define HI3372_PEER_PROTECTION_REQUEST_H

#include <stdbool.h>
#include <stdint.h>

enum { HI3372_PROTECTION_MAGIC = 0x50525131, HI3372_PROTECTION_SIZE = 48 };
typedef struct {
    uint32_t magic, version, size, generation, handle, mode;
    uint32_t armed, calls, selected, returned, invalid, revoked;
} hi3372_protection_record;
extern hi3372_protection_record hi3372_pcm_protection_record;

/* The CM owner holds the IRQ lock. Arm once before initiating fresh pairing
 * with the sole selected peer. Revoke on loss, failure or retirement.
 * Submitted only records a return from AA. It cannot authorize a service
 * or establish that the Controller applied any protection mode. */
bool hi3372_protection_arm_locked(uint32_t generation, uint16_t handle, uint32_t mode);
void hi3372_protection_revoke_locked(void);
bool hi3372_protection_submitted_locked(void);

/* The connection task owns the matched scan slot and parent lifetime. */
bool hi3372_parent_protection_live_locked(uint32_t generation, uint16_t handle);

typedef struct {
    uint32_t state, protect_first, protect_last, selector_first, selector_last;
} hi3372_parent_protection_point;
typedef struct {
    uint32_t magic, version, size, generation, handle, mode, phase, active;
    uint32_t initial_pair, role_rc, role, pair_rc, paired, pair_status;
    uint32_t authenticated, auth_status, crypto, kdf, auth_mode, stale;
    uint32_t wait_ms, hold_ms, down, retired, issue;
    hi3372_parent_protection_point points[3];
} hi3372_parent_protection_record;
extern hi3372_parent_protection_record hi3372_pcm_parent_protection_record;

#endif
