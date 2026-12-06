#include "peer_connect.h"
#ifdef HI3372_DISCOVER_SERVICES
#include "peer_services.h"
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
#include "peer_iso_group.h"
#endif
#include "audio_device_info.h"
#include "sle_connection_manager.h"
#include "soc_osal.h"
#include <string.h>

enum { READY, REGISTER_FAILED, SCAN_INCOMPLETE, NO_MATCH, CONNECTING, CONNECTED,
       CANCELLING, DISCONNECTING, REQUEST_REJECTED, DISCONNECTED };
enum { POLL_MS = 10, CONNECT_WAIT_MS = 5000, OBSERVE_MS = 1000, CLEANUP_WAIT_MS = 2000 };

typedef struct {
    uint32_t magic, version, size, generation, phase, slot, register_rc, connect_rc;
    uint32_t cancel_rc, disconnect_rc, connect_timeout, cleanup_timeout, connected, disconnected;
    uint32_t conn_id, connected_generation, pair_state_at_connect, disconnect_id, disconnect_reason;
    uint32_t unmatched_callbacks, pair_requests_rejected, pair_reject_rc;
    uint8_t address_type, address[6], reserved;
} peer_connection_record;
peer_connection_record hi3372_pcm_connection_record;
#define record hi3372_pcm_connection_record
_Static_assert(sizeof(record) == 96, "connection record v1");
_Static_assert(offsetof(sle_connection_callbacks_t, connect_state_changed_cb) == 0, "state callback slot");
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(sle_connection_callbacks_t) == 72 &&
               offsetof(sle_connection_callbacks_t, pair_request_cb) == 12, "sle_srv_cm callbacks (18 pointers)");
#endif

#ifdef HI3372_NATIVE_PARENT_10MS
static struct {
    uint32_t magic,version,size,generation,set_rc,role_rc,connection,role;
    uint16_t min_interval,max_interval,supervision,scan_interval,scan_window;
    uint8_t gt_negotiate,initiate_phys;
} parent_record __asm__("hi3372_pcm_native_parent_record") __attribute__((used));

static bool configure_native_parent(void)
{
    /* Keep the controller's observed initiator scan, supervision and role
     * negotiation policy. Change only its requested connection interval. */
    sle_default_connect_param_t params={.initiate_phys=1,.gt_negotiate=1,.scan_interval=32,.scan_window=32,
        .min_interval=80,.max_interval=80,.timeout=508};
    parent_record.magic=0x50434d50;parent_record.version=1;parent_record.size=sizeof(parent_record);
    parent_record.generation=record.generation;
    parent_record.connection=parent_record.role_rc=parent_record.role=UINT32_MAX;
    parent_record.min_interval=params.min_interval;parent_record.max_interval=params.max_interval;
    parent_record.supervision=params.timeout;parent_record.scan_interval=params.scan_interval;
    parent_record.scan_window=params.scan_window;parent_record.gt_negotiate=params.gt_negotiate;
    parent_record.initiate_phys=params.initiate_phys;
    parent_record.set_rc=sle_default_connection_param_set(&params);
    return parent_record.set_rc==0;
}

static void observe_native_parent_role(void)
{
    unsigned key=osal_irq_lock();
    bool live=record.phase==CONNECTED && record.connected_generation==parent_record.generation;
    uint16_t conn=(uint16_t)record.conn_id;
    osal_irq_restore(key);
    if(!live)return;
    uint8_t role=UINT8_MAX;
    errcode_t status=sle_get_connect_role(conn,&role);
    key=osal_irq_lock();
    if(record.phase==CONNECTED && record.connected_generation==parent_record.generation && record.conn_id==conn) {
        parent_record.connection=conn;parent_record.role_rc=status;parent_record.role=role;
    }
    osal_irq_restore(key);
}
#endif

/* This product's SDK reports the address in array order. One local attempt per boot;
 * callbacks have neither attempt IDs nor the peer's local generation. */
#ifndef HI3372_TARGET_309_BYTES
#define HI3372_TARGET_309_BYTES 2, 0x63, 0, 0, 0, 2
#endif
_Static_assert(sizeof((uint8_t[]){HI3372_TARGET_309_BYTES}) == 6, "SLE peer address is six bytes");
static const sle_addr_t target = {.type = SLE_ADDRESS_TYPE_PUBLIC, .addr = {HI3372_TARGET_309_BYTES}};

static bool target_address(uint8_t type, const uint8_t *address)
{
    return type == target.type && address && memcmp(target.addr, address, sizeof(target.addr)) == 0;
}

bool hi3372_peer_candidate(uint8_t type, const uint8_t address[6], uint8_t status,
                           const uint8_t *data, size_t length)
{
    audio_device_info report;
    audio_device_stream_types local = {.supported = 1, .transmit = 1, .receive = 1};
    return !status && target_address(type, address) &&
           audio_device_info_decode(data, length, &report) == AUDIO_OK &&
           audio_device_info_candidate(&report, &local) &&
           (report.streams.transmit & 1u) && (report.streams.receive & 1u);
}

static void disconnect_target(void)
{
    uint32_t rc = sle_disconnect_remote_device(&target);
    unsigned int irq = osal_irq_lock();
    record.disconnect_rc = rc;
    osal_irq_restore(irq);
}

static void state_changed(uint16_t conn_id, const sle_addr_t *address, sle_acb_state_t state,
                          sle_pair_state_t pair, sle_disc_reason_t reason)
{
    bool close_late = false;
    unsigned int irq = osal_irq_lock();
    bool pending = record.phase == CONNECTING || record.phase == CANCELLING;
    bool owns_link = record.phase == CONNECTED || record.phase == DISCONNECTING;
    if (address && target_address(address->type, address->addr) && state == SLE_ACB_STATE_CONNECTED && pending) {
        close_late = record.phase == CANCELLING;
        ++record.connected;
        record.address_type = address->type;
        memcpy(record.address, address->addr, sizeof(record.address));
        record.conn_id = conn_id;
        record.connected_generation = record.generation;
        record.pair_state_at_connect = pair;
        record.phase = close_late ? DISCONNECTING : CONNECTED;
#ifdef HI3372_DISCOVER_SERVICES
        if (!close_late) hi3372_services_up(record.generation, conn_id, address, pair);
#endif
    } else if (address && target_address(address->type, address->addr) && state == SLE_ACB_STATE_DISCONNECTED &&
               (pending || (owns_link && conn_id == record.conn_id))) {
        ++record.disconnected;
        record.disconnect_id = conn_id;
        record.disconnect_reason = reason;
        record.phase = DISCONNECTED;
#ifdef HI3372_DISCOVER_SERVICES
        hi3372_services_down();
#endif
    } else {
        ++record.unmatched_callbacks;
    }
    osal_irq_restore(irq);
    /* A completion can arrive even after the timeout task returned. Submit one
     * normal asynchronous disconnect from this native Host task callback. */
    if (close_late) disconnect_target();
}

static void decline_pair(uint16_t conn_id, const sle_addr_t *address)
{
    unsigned int irq = osal_irq_lock();
    bool owned = address && target_address(address->type, address->addr) &&
                 (record.phase == CONNECTED || record.phase == DISCONNECTING) && conn_id == record.conn_id;
    osal_irq_restore(irq);
    if (owned) {
        uint32_t rc = sle_set_pair_request_result(conn_id, SLE_PARIR_REQUEST_CONFIRM_REJECT);
        irq = osal_irq_lock();
        ++record.pair_requests_rejected;
        record.pair_reject_rc = rc;
        osal_irq_restore(irq);
    }
}

void hi3372_peer_connection_init(void)
{
    static sle_connection_callbacks_t callbacks = {.connect_state_changed_cb = state_changed, .pair_request_cb = decline_pair};
#ifdef HI3372_DISCOVER_SERVICES
    hi3372_services_init(&callbacks);
#endif
    record.magic = 0x434d4350u;
    record.version = 1;
    record.size = sizeof(record);
    record.slot = record.conn_id = record.disconnect_id = record.pair_state_at_connect = UINT32_MAX;
    record.connect_rc = record.disconnect_rc = record.cancel_rc = record.pair_reject_rc = UINT32_MAX;
    record.register_rc = sle_connection_register_callbacks(&callbacks);
    if (record.register_rc != ERRCODE_SUCC) record.phase = REGISTER_FAILED;
}

static uint32_t phase(void)
{
    unsigned int irq = osal_irq_lock();
    uint32_t value = record.phase;
    osal_irq_restore(irq);
    return value;
}

void hi3372_peer_connect_after_scan(bool scan_complete, uint32_t matched_slot)
{
    unsigned int irq = osal_irq_lock();
    if (record.phase != READY) {
        osal_irq_restore(irq);
        return;
    }
    if (!scan_complete || matched_slot == UINT32_MAX) {
        record.phase = scan_complete ? NO_MATCH : SCAN_INCOMPLETE;
        osal_irq_restore(irq);
        return;
    }
    record.slot = matched_slot;
    record.generation = 1;
    record.phase = CONNECTING;
    osal_irq_restore(irq);
#ifdef HI3372_NATIVE_PARENT_10MS
    if(!configure_native_parent()) {
        irq=osal_irq_lock();
        record.phase=REQUEST_REJECTED;
        osal_irq_restore(irq);
        return;
    }
#endif
#ifdef HI3372_DISCOVER_SERVICES
    if (!hi3372_services_prepare()) {
        irq = osal_irq_lock();
        record.phase = REGISTER_FAILED;
        osal_irq_restore(irq);
        return;
    }
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
    if (!hi3372_peer_schedule_register(record.generation,target.addr)) {
        irq=osal_irq_lock();
        record.phase=REQUEST_REJECTED;
        osal_irq_restore(irq);
        hi3372_services_retire();
        hi3372_peer_schedule_finish(record.generation,true);
        return;
    }
#endif
    uint32_t rc = sle_connect_remote_device(&target);
    irq = osal_irq_lock();
    record.connect_rc = rc;
    if (rc != ERRCODE_SUCC && record.phase == CONNECTING) record.phase = REQUEST_REJECTED;
    osal_irq_restore(irq);
    for (unsigned t = 0; t < CONNECT_WAIT_MS && phase() == CONNECTING; t += POLL_MS) osal_msleep(POLL_MS);
    irq = osal_irq_lock();
    bool cancel = record.phase == CONNECTING;
    if (cancel) {
        record.phase = CANCELLING;
        record.connect_timeout = 1;
    }
    osal_irq_restore(irq);
    if (cancel) {
        rc = sle_create_connection_cancel();
        irq = osal_irq_lock();
        record.cancel_rc = rc;
        osal_irq_restore(irq);
    } else {
#ifdef HI3372_NATIVE_PARENT_10MS
        observe_native_parent_role();
#endif
#ifdef HI3372_DISCOVER_SERVICES
        hi3372_services_observe();
#else
        for (unsigned t = 0; t < OBSERVE_MS && phase() == CONNECTED; t += POLL_MS) osal_msleep(POLL_MS);
#endif
        irq = osal_irq_lock();
        bool drop = record.phase == CONNECTED;
        if (drop) record.phase = DISCONNECTING;
        osal_irq_restore(irq);
        if (drop) disconnect_target();
    }
    for (unsigned t = 0; t < CLEANUP_WAIT_MS; t += POLL_MS) {
        uint32_t state = phase();
        if (state != DISCONNECTING && state != CANCELLING) {
#ifdef HI3372_DISCOVER_SERVICES
            if (state == DISCONNECTED || state == REQUEST_REJECTED) hi3372_services_retire();
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
            hi3372_peer_schedule_finish(record.generation,state==DISCONNECTED || state==REQUEST_REJECTED);
#endif
            return;
        }
        osal_msleep(POLL_MS);
    }
    irq = osal_irq_lock();
    record.cleanup_timeout = record.phase == CANCELLING || record.phase == DISCONNECTING;
    osal_irq_restore(irq);
#ifdef HI3372_STOCK_PEER_SCHEDULE
    hi3372_peer_schedule_finish(record.generation,false);
#endif
}
