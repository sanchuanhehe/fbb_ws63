#ifndef AUDIO_IOB_RESOURCE_H
#define AUDIO_IOB_RESOURCE_H
#include "audio_iob_service.h"
#include "audio_submit_credit.h"

#define AUDIO_IOB_LEASES AUDIO_IOB_SERVICE_PDUS
/* Repeated reservations on ONE pool and ONE group clock. Capacity is the
 * pool's actual total, unavailable covers other owners, not these leases.
 * [acquire, release] is deliberately CLOSED: without a proven ordering, a
 * release at the same instant as a new acquire cannot supply that acquire.
 * An acquire==release lease occupies one instant; it is not an empty lease.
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
    uint8_t known; /* timing bits only; known zero is different from UNKNOWN */
    audio_submit_credit submit; /* same stream as these leases; frozen by the owner */
} audio_iob_tx_lease_policy;
typedef struct {
    audio_iob_resource_budget native, public_tx;
    /* Independent public submit gate, valid on a successful measurement.
     * BUSY if the snapshot is missing, RESOURCE for a known shortage. */
    audio_result submit_result;
} audio_iob_tx_lease_budget;
/* Conservative per-SDU reservations: all fragments may be held from earliest
 * ready through the last reserved event in FT, not just the first new event.
 * Native credits and public TX buffers are DIFFERENT pools. Uses the matching
 * immutable output of service_measure (not unrelated cached service records).
 * Unknown timing bounds return BUSY without publishing. On OK both pool
 * summaries and the submit gate are available. The planner rejects a known
 * shortage even if a different pool fits. No timing or capacity is implied.
 * Caller owns scratch; no shared/global work area or deep large stack copy. */
audio_result audio_iob_tx_lease_measure(const audio_iob_service_request *,
    const audio_iob_service_budget *,unsigned direction,const audio_iob_tx_lease_policy *,
    audio_iob_resource_request *scratch,audio_iob_tx_lease_budget *);

enum { AUDIO_RX_LEASE_ARRIVALS=1u, AUDIO_RX_LEASE_NATIVE=2u,
       AUDIO_RX_LEASE_PERIODIC=4u, AUDIO_RX_LEASE_PUBLIC=8u,
       AUDIO_RX_LEASE_SNAPSHOT=16u, AUDIO_RX_LEASE_ALL=31u };
typedef struct {
    /* Declared maximum records per RF opportunity, including duplicates and
     * retries. NSE/new-PDU/BN alone cannot prove this arrival envelope. */
    uint16_t records_per_event;
    /* From this opportunity's RF completion through ISR delay/copy/publish,
     * queue wait and native callback RETURN/release. Publish->return alone
     * cannot bound retirement relative to the RF group clock. */
    uint32_t native_hold_us;
    /* From standard delivery through periodic callback RETURN, including a
     * late/incomplete expiry. A dispatch grace is not a scheduling bound. */
    uint32_t periodic_release_us;
    /* From public core admission through consume/expiry callback RETURN;
     * includes cache, timing adjustment, slow callbacks and reclamation.
     * Must cover the SAME service result's consume-return minus delivery,
     * and legacy sink_delay_us. Completion-origin B is not added again. */
    uint32_t public_hold_us;
    uint16_t native_capacity,native_unavailable;
    uint16_t periodic_capacity,periodic_unavailable;
    uint16_t public_capacity,public_unavailable;
    uint8_t known; /* includes an actual same-epoch snapshot of ALL pools */
} audio_iob_rx_lease_policy;
typedef struct {
    audio_iob_resource_budget native,periodic,public_rx;
} audio_iob_rx_lease_budget;
/* Three independent RX pools; never add their capacity or borrow between them.
 * Native: reserve records_per_event over EVERY opportunity, not just new PDUs.
 * Periodic: conservatively allow every SDU in the batch to arrive at its first
 * group opportunity, and hold through standard delivery + release bound.
 * Public: earliest admission is delivery; latest retirement additionally covers
 * periodic release and public residence. Clock uncertainty expands both ends.
 * The caller must bind the service result to this immutable request, as for TX.
 * Arrival/processing/ownership bounds and fresh pool occupancy are explicit
 * evidence inputs; UNKNOWN returns BUSY without publication. No timers, queue
 * mutations, callbacks, leases or execution permission. Caller-owned scratch is
 * reused sequentially; failure leaves output unchanged, scratch unspecified. */
audio_result audio_iob_rx_lease_measure(const audio_iob_service_request *,
    const audio_iob_service_budget *,unsigned direction,const audio_iob_rx_lease_policy *,
    audio_iob_resource_request *scratch,audio_iob_rx_lease_budget *);
#endif
