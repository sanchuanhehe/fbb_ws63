/* The headset SDK omits sle_ssap_client.h. These declarations cover the
 * primary-discovery ABI in the fingerprinted demo_bmic_rx libbth_gle only. */
#include "peer_services.h"
#include "sle_ssap_stru.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>
#ifdef HI3372_READ_CAPABILITIES
#include "peer_capabilities.h"
#endif
#ifdef HI3372_CONFIGURE_SOURCE
#include "peer_configure.h"
#endif
#ifdef HI3372_PUBLISH_SOURCE
#include "peer_source_identity.h"
#endif

typedef struct { uint16_t start, end; sle_uuid_t uuid; } native_service;
typedef struct {
    void (*found)(uint8_t, uint16_t, native_service *, errcode_t);
#ifdef HI3372_READ_CAPABILITIES
    void (*property)(uint8_t, uint16_t, native_property *, errcode_t);
#else
    void (*property)(void);
#endif
    void (*complete)(uint8_t, uint16_t, native_completion *, errcode_t);
#ifdef HI3372_READ_CAPABILITIES
    void (*read)(uint8_t, uint16_t, native_read *, errcode_t);
    void (*unused_rw[2])(void);
#else
    void (*unused_rw[3])(void);
#endif
    void (*exchange)(uint8_t, uint16_t, ssap_exchange_info_t *, errcode_t);
#ifdef HI3372_CONFIGURE_SOURCE
    void (*unused_async[3])(void);
    void (*method)(uint8_t,uint16_t,native_method *);
#else
    void (*unused_async[4])(void);
#endif
} native_callbacks;
_Static_assert(offsetof(native_find, start) == 2 && offsetof(native_find, uuid) == 6, "native SSAP request");
_Static_assert(offsetof(native_service, uuid) == 4, "native SSAP service result");
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(native_callbacks) == 44 && offsetof(native_callbacks, complete) == 8 &&
               offsetof(native_callbacks, exchange) == 24, "pinned headset SSAP callbacks");
#endif
extern errcode_t ssapc_register_client(sle_uuid_t *, uint8_t *);
extern errcode_t ssapc_unregister_client(uint8_t);
extern errcode_t ssapc_register_callbacks(native_callbacks *);
extern errcode_t ssapc_exchange_info_req(uint8_t, uint16_t, ssap_exchange_info_t *);

enum service_phase { IDLE, LINK, EXCHANGE, PAIR, FIND, FOUND, FAILED, TIMED_OUT, LOST_LINK };
typedef struct {
    uint32_t magic, version, size, generation, conn, active, phase;
    uint32_t callbacks_rc, register_rc, client, unregister_rc;
    uint32_t exchange_rc, exchange_events, exchange_status, mtu, ssap_version;
    uint32_t initial_pair_state, pair_rc, offers, confirm_rc, paired, pair_status;
    uint32_t authenticated, auth_status, auth_info_present;
    uint32_t find_rc, results, invalid, completed, complete_status, complete_type;
    uint32_t as_start, as_end, ap_start, ap_end, stale;
} service_record;
service_record hi3372_pcm_services_record;
#define data hi3372_pcm_services_record
static sle_addr_t target;
static sle_uuid_t as_service, ap_service;
static bool peer_owned(uint16_t conn, const sle_addr_t *peer)
{
    return data.active && conn == data.conn && peer && peer->type == target.type &&
           !memcmp(peer->addr, target.addr, sizeof(target.addr));
}
static bool client_owned(uint8_t client, uint16_t conn, enum service_phase expected)
{
    return data.active && data.client == client && data.conn == conn && data.phase == (uint32_t)expected;
}
#ifdef HI3372_CONFIGURE_SOURCE
bool hi3372_configure_link_locked(uint32_t gen,uint8_t client,uint16_t conn)
{ return client_owned(client,conn,FOUND) && data.generation==gen; }
#endif
#ifdef HI3372_PEER_CONTROL
/* Called under the same IRQ lock as services_up/down and CM callbacks.
 * The reverse service uses the existing authenticated peer, never a second
 * CM registration or the server ID as a connection or device ID. */
bool hi3372_control_authorized_locked(uint32_t generation,uint16_t conn)
{
    return generation && data.active && generation==data.generation && data.conn==conn &&
        data.phase==FOUND && data.authenticated && !data.auth_status && data.auth_info_present &&
        (data.paired ? !data.pair_status : data.initial_pair_state==SLE_PAIR_PAIRED);
}
#endif

static void pair_offer(uint16_t conn, const sle_addr_t *peer)
{
    unsigned irq = osal_irq_lock();
    bool owned = peer_owned(conn, peer) && data.phase >= LINK && data.phase <= PAIR && !data.offers;
    if (owned) ++data.offers; else ++data.stale;
    osal_irq_restore(irq);
    if (owned) {
        errcode_t rc = sle_set_pair_request_result(conn, SLE_PARIR_REQUEST_CONFIRM_ACCEPT);
        irq = osal_irq_lock();
        data.confirm_rc = rc;
        if (data.active && rc) data.phase = FAILED;
        osal_irq_restore(irq);
    }
}

static void paired(uint16_t conn, const sle_addr_t *peer, errcode_t status)
{
    unsigned irq = osal_irq_lock();
    if (peer_owned(conn, peer) && data.phase >= LINK && data.phase <= PAIR) {
        ++data.paired;
        data.pair_status = status;
        if (status) data.phase = FAILED;
    } else ++data.stale;
    osal_irq_restore(irq);
}

#ifdef HI3372_MEMBER_AUTH
#if HI3372_MEMBER_AUTH != 1 || HI3372_MEMBER_QUEUE != 1 || \
    HI3372_PEER_CONTROL != 1 || defined(HI3372_NATIVE_INCOMING_CONTROL)
#error "Parent metadata requires the G member queue profile"
#endif
_Static_assert(offsetof(sle_auth_info_evt_t,crypto_algo)==16 && offsetof(sle_auth_info_evt_t,integr_chk_ind)==18 &&
               sizeof(((sle_auth_info_evt_t *)0)->crypto_algo)==1 && sizeof(((sle_auth_info_evt_t *)0)->integr_chk_ind)==1,
               "pinned CM metadata fields");
extern void hi3372_member_auth_locked(uint32_t,uint16_t,uint8_t,uint8_t);
#endif

static void authenticated(uint16_t conn, const sle_addr_t *peer, errcode_t status, const sle_auth_info_evt_t *info)
{
    unsigned irq = osal_irq_lock();
#ifdef HI3372_MEMBER_AUTH
    uint8_t algo=0,mode=0;
#endif
    if (peer_owned(conn, peer) && data.phase >= LINK && data.phase <= PAIR) {
        ++data.authenticated;
        data.auth_status = status;
        data.auth_info_present = (info != NULL);
        if (status || !info) data.phase = FAILED;
#ifdef HI3372_MEMBER_AUTH
        else if (data.authenticated==1 && data.generation && conn==1) {
            /* Only these two public byte loads. Never copy the callback object. */
            const volatile sle_auth_info_evt_t *fields=info;
            algo=fields->crypto_algo;
            mode=fields->integr_chk_ind;
            if (algo<SLE_CRYTO_ALGO_AC1 || algo>SLE_CRYTO_ALGO_EA2 ||
                mode>SLE_ENCRYPTION_DISABLE_INTEGRITY_CHK_DISABLE) algo=0;
        }
#endif
    } else ++data.stale;
#ifdef HI3372_MEMBER_AUTH
    hi3372_member_auth_locked(data.generation,conn,algo,mode);
#endif
    osal_irq_restore(irq);
}

static void exchanged(uint8_t client, uint16_t conn, ssap_exchange_info_t *p, errcode_t status)
{
    unsigned irq = osal_irq_lock();
    if (client_owned(client, conn, EXCHANGE) && !data.exchange_events) {
        ++data.exchange_events;
        data.exchange_status = status;
        if (p) { data.mtu = p->mtu_size; data.ssap_version = p->version; }
        if (status || !p || !p->mtu_size || !p->version) data.phase = FAILED;
    } else ++data.stale;
    osal_irq_restore(irq);
}

static void found(uint8_t client, uint16_t conn, native_service *p, errcode_t status)
{
    unsigned irq = osal_irq_lock();
#ifdef HI3372_CONFIGURE_SOURCE
    if (hi3372_configure_active_locked() && client_owned(client,conn,FOUND)) {
        osal_irq_restore(irq);
        return;
    }
#endif
    if (!client_owned(client, conn, FIND)) {
        ++data.stale;
    } else if (status || !p || !p->start || p->end < p->start) {
        ++data.invalid;
        data.phase = FAILED;
    } else {
        ++data.results;
        uint32_t *range = NULL;
        if (!memcmp(&p->uuid, &as_service, sizeof(sle_uuid_t))) range = &data.as_start;
        if (!memcmp(&p->uuid, &ap_service, sizeof(sle_uuid_t))) range = &data.ap_start;
        if (range) {
            if (*range) { ++data.invalid; data.phase = FAILED; }
            else if (range == &data.as_start) { data.as_start = p->start; data.as_end = p->end; }
            else { data.ap_start = p->start; data.ap_end = p->end; }
        }
    }
    osal_irq_restore(irq);
}

static void complete(uint8_t client, uint16_t conn, native_completion *p, errcode_t status)
{
    unsigned irq = osal_irq_lock();
#ifdef HI3372_READ_CAPABILITIES
    if (client_owned(client, conn, FOUND)) {
#ifdef HI3372_CONFIGURE_SOURCE
        if (hi3372_configure_active_locked()) hi3372_configure_complete_locked(client,conn,p,status);
        else
#endif
        hi3372_caps_complete_locked(client, conn, p, status);
        osal_irq_restore(irq);
        return;
    }
#endif
    if (client_owned(client, conn, FIND)) {
        ++data.completed;
        data.complete_status = status;
        if (p) data.complete_type = p->type;
        bool end = !status || status == SSAP_ERRCODE_ATTRIBUTE_NOT_FOUND || status == ERRCODE_SSAP_ENTRIES_NOT_FOUND;
        bool separated = data.as_end < data.ap_start || data.ap_end < data.as_start;
        bool valid = p && p->type == SSAP_FIND_TYPE_PRIMARY_SERVICE && end && !data.invalid &&
                     data.as_start && data.ap_start && separated;
        data.phase = valid ? FOUND : FAILED;
    } else ++data.stale;
    osal_irq_restore(irq);
}

void hi3372_services_init(sle_connection_callbacks_t *callbacks)
{
    data.magic = 0x44534350u;
    data.version = 1;
    data.size = sizeof(data);
    data.conn = data.client = data.register_rc = data.unregister_rc = data.callbacks_rc = UINT32_MAX;
    data.exchange_rc = data.exchange_status = data.pair_rc = data.confirm_rc = data.pair_status = UINT32_MAX;
    data.auth_status = data.find_rc = data.complete_status = data.complete_type = UINT32_MAX;
    callbacks->pair_request_cb = pair_offer;
    callbacks->auth_complete_cb = authenticated;
    callbacks->pair_complete_cb = paired;
}

bool hi3372_services_prepare(void)
{
#ifdef HI3372_PUBLISH_SOURCE
    if (!hi3372_source_identity_start()) return false;
#endif
    static native_callbacks callbacks = {.found = found, .complete = complete, .exchange = exchanged
#ifdef HI3372_READ_CAPABILITIES
        , .property = hi3372_caps_property, .read = hi3372_caps_read
#endif
#ifdef HI3372_CONFIGURE_SOURCE
        , .method = hi3372_configure_response
#endif
    };
    sle_uuid_t owner = {.len = 16, .uuid = {0x33,0x72,0x50,0x43,0x4d,0x2d,0x53,0x53,0x41,0x50,1,0,0,0,0,1}};
    uint8_t client = UINT8_MAX;
    uuid_setu2(&as_service, 0x0605);
    uuid_setu2(&ap_service, 0x0606);
    data.register_rc = ssapc_register_client(&owner, &client);
    if (!data.register_rc) {
        data.client = client;
        data.callbacks_rc = ssapc_register_callbacks(&callbacks);
    }
    if (data.register_rc || data.callbacks_rc) {
        data.phase = FAILED;
        if (!data.register_rc) hi3372_services_retire();
        return false;
    }
    return true;
}
void hi3372_services_up(uint32_t generation, uint16_t conn, const sle_addr_t *peer, sle_pair_state_t pair)
{
    data.generation = generation;
    data.conn = conn;
    target = *peer;
    data.initial_pair_state = pair;
    data.active = 1;
    data.phase = LINK;
#ifdef HI3372_PUBLISH_SOURCE
    hi3372_source_identity_up_locked(generation,conn);
#endif
}
void hi3372_services_down(void)
{
#ifdef HI3372_PUBLISH_SOURCE
    hi3372_source_identity_down_locked();
#endif
#ifdef HI3372_READ_CAPABILITIES
    hi3372_caps_down_locked();
#endif
#ifdef HI3372_CONFIGURE_SOURCE
    hi3372_configure_down_locked();
#endif
    data.active = 0;
    if (data.phase >= LINK && data.phase <= FIND) data.phase = LOST_LINK;
}

void hi3372_services_observe(void)
{
    enum { BUDGET_MS = 10000, STEP_MS = 10 };
    for (unsigned t = 0; t < BUDGET_MS; t += STEP_MS) {
        enum { WAIT, SEND_EXCHANGE, SEND_PAIR, SEND_FIND } action = WAIT;
        unsigned irq = osal_irq_lock();
#ifdef HI3372_READ_CAPABILITIES
        if (data.active && data.phase == FOUND) {
            hi3372_caps_begin_locked(data.generation, (uint8_t)data.client, (uint16_t)data.conn);
            osal_irq_restore(irq);
            hi3372_caps_query((uint16_t)data.as_start, (uint16_t)data.as_end,
                              (uint16_t)data.ap_start, (uint16_t)data.ap_end);
#ifdef HI3372_PUBLISH_SOURCE
            hi3372_source_identity_wait();
#endif
            return;
        }
#endif
        if (!data.active || data.phase >= FOUND) { osal_irq_restore(irq); return; }
        uint8_t client = (uint8_t)data.client;
        uint16_t conn = (uint16_t)data.conn;
        if (data.phase == LINK) {
            data.phase = EXCHANGE;
            action = SEND_EXCHANGE;
        } else if (data.phase == EXCHANGE && data.exchange_events) {
            data.phase = PAIR;
#ifndef HI3372_NATIVE_INCOMING_CONTROL
            if (data.initial_pair_state == SLE_PAIR_NONE && !data.offers && !data.paired && !data.authenticated)
                action = SEND_PAIR;
#endif
        } else if (data.phase == PAIR && (data.paired || data.initial_pair_state == SLE_PAIR_PAIRED) &&
                   data.authenticated && data.auth_info_present) {
            data.phase = FIND;
            action = SEND_FIND;
        }
        osal_irq_restore(irq);

        errcode_t rc = ERRCODE_SUCC;
        if (action == SEND_EXCHANGE) {
            ssap_exchange_info_t info = {.mtu_size = 251, .version = 0x0101};
            rc = ssapc_exchange_info_req(client, conn, &info);
        } else if (action == SEND_PAIR) {
            rc = sle_pair_remote_device(&target);
        } else if (action == SEND_FIND) {
            native_find req = {.type = SSAP_FIND_TYPE_PRIMARY_SERVICE, .start = 1, .end = UINT16_MAX};
            rc = ssapc_find_structure(client, conn, &req);
        }
        irq = osal_irq_lock();
        if (action == SEND_EXCHANGE) data.exchange_rc = rc;
        if (action == SEND_PAIR) data.pair_rc = rc;
        if (action == SEND_FIND) data.find_rc = rc;
        if (rc && data.active) data.phase = FAILED;
        osal_irq_restore(irq);
        osal_msleep(STEP_MS);
    }
    unsigned irq = osal_irq_lock();
    if (data.active && data.phase < FOUND) data.phase = TIMED_OUT;
    osal_irq_restore(irq);
}

void hi3372_services_retire(void)
{
    if (data.client != UINT32_MAX && data.unregister_rc == UINT32_MAX)
        data.unregister_rc = ssapc_unregister_client((uint8_t)data.client);
}
