#ifndef AUDIO_IOB_RESOURCE_H
#define AUDIO_IOB_RESOURCE_H
#include "audio_iob_service.h"

#define AUDIO_IOB_LEASES AUDIO_IOB_SERVICE_PDUS
/* Repeated reservations on ONE pool and ONE group clock. Capacity is the
 * pool's actual total, unavailable covers other owners, not these leases.
 * [acquire, release] is deliberately CLOSED: without a proven ordering, a
 * release at the same instant as a new acquire cannot supply that acquire.
 * Negative phases and holds spanning many groups are supported. Time bounds
 * are explicit caller contracts; this arithmetic cannot establish them. */
typedef struct { int64_t acquire_us, release_us; uint16_t units; } audio_iob_lease;
typedef struct {
    uint32_t group_us;
    uint16_t capacity, unavailable;
    uint8_t count;
    audio_iob_lease lease[AUDIO_IOB_LEASES];
} audio_iob_resource_request;
typedef struct {
    uint64_t peak_units, longest_hold_us;
    uint32_t witness_phase_us;
    uint16_t capacity, unavailable;
    uint8_t fits;
} audio_iob_resource_budget;
/* Bounded O(count^2), independent of hold/group ratio; no unbounded timeline
 * expansion. OK means the calculation completed; fits distinguishes a pool
 * shortage. Invalid input leaves output unchanged. No heap/device/callback,
 * lease acquisition, TX result, service/evidence proof or execution authority. */
audio_result audio_iob_resource_measure(const audio_iob_resource_request *,audio_iob_resource_budget *);

enum { AUDIO_TX_LEASE_RETIRE=1u, AUDIO_TX_LEASE_TAKE=2u,
       AUDIO_TX_LEASE_CALLBACK=4u, AUDIO_TX_LEASE_ALL=7u };
typedef struct {
    /* Maximum after the LAST reserved RF opportunity through FT: native stop
     * referencing, then DONE->Host take, then public completion retirement.
     * Timeout/STOP protection limits are NOT bounds on safe retirement. */
    uint32_t retire_us, take_us, callback_us;
    uint16_t native_capacity, native_unavailable, public_capacity, public_unavailable;
    uint8_t known; /* explicit bits; known zero is different from UNKNOWN */
} audio_iob_tx_lease_policy;
typedef struct { audio_iob_resource_budget native, public_tx; } audio_iob_tx_lease_budget;
/* Conservative per-SDU reservations: all fragments may be held from earliest
 * ready through the last reserved event in FT, not just the first new event.
 * Native credits and public TX buffers are DIFFERENT pools. Uses the matching
 * immutable output of service_measure (not unrelated cached service records).
 * Unknown bounds return BUSY without publishing. OK publishes BOTH complete
 * pool summaries, including fits=0; the planner must reject that shortage.
 * Caller owns scratch; no shared/global work area or deep large stack copy. */
audio_result audio_iob_tx_lease_measure(const audio_iob_service_request *,
    const audio_iob_service_budget *,unsigned direction,const audio_iob_tx_lease_policy *,
    audio_iob_resource_request *scratch,audio_iob_tx_lease_budget *);
#endif
