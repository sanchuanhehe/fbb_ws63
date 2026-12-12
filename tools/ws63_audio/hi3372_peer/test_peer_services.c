/* Run the real candidate CM owner and SSAP client, with asynchronous API fixtures. */
#include <assert.h>
#include <stdio.h>
#include "peer_connect.h"
#include "peer_services.c"

enum scenario { NORMAL, REMOTE_PAIR, BOUND, WRONG_AUTH, PAIR_ERROR, MISSING, OVERLAP, DUPLICATE,
                WRONG_UUID, BAD_END, STALE_ONLY, DOWN, CALLBACK_REJECT, NO_DISCONNECT, PASSIVE_NO_OFFER };
static enum scenario mode;
static sle_connection_callbacks_t *cm;
static native_callbacks *ssap;
static sle_addr_t remote;
static const uint16_t connection = 0;
static const uint8_t client_id = 3;
static uint32_t registrations, pairs_sent, offers_accepted, disconnects, unregistrations, slept;
static bool ready;
unsigned int osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned int key) { (void)key; }
unsigned long osal_msleep(unsigned int ms)
{
    slept += ms;
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    if (mode == REMOTE_PAIR && ready && data.phase == PAIR && !offers_accepted)
        cm->pair_request_cb(connection, &remote);
#endif
    return 0;
}
void uuid_setu2(sle_uuid_t *u, uint16_t n)
{
    memset(u, 0x74, sizeof(*u));
    u->len = 2; u->uuid[14] = (uint8_t)n; u->uuid[15] = (uint8_t)(n >> 8);
}
errcode_t sle_connection_register_callbacks(sle_connection_callbacks_t *p) { cm = p; return 0; }
errcode_t ssapc_register_client(sle_uuid_t *owner, uint8_t *id)
{
    assert(owner->len == 16 && ++registrations == 1);
    *id = client_id;
    return 0;
}
errcode_t ssapc_register_callbacks(native_callbacks *p)
{
    ssap = p;
    return mode == CALLBACK_REJECT ? 7 : 0;
}
errcode_t ssapc_unregister_client(uint8_t id)
{
    assert(id == client_id && !data.active && ++unregistrations == 1);
    return 0;
}
errcode_t sle_connect_remote_device(const sle_addr_t *peer)
{
    assert(registrations && ssap);
    remote = *peer;
    cm->connect_state_changed_cb(connection, peer, SLE_ACB_STATE_CONNECTED,
                                 mode == BOUND ? SLE_PAIR_PAIRED : SLE_PAIR_NONE, 0);
#ifndef HI3372_NATIVE_INCOMING_CONTROL
    if (mode == REMOTE_PAIR) cm->pair_request_cb(connection, peer);
#endif
    if (mode == BOUND) {
        sle_auth_info_evt_t info = {0};
        cm->auth_complete_cb(connection, peer, 0, &info);
    }
    return 0;
}
errcode_t sle_set_pair_request_result(uint16_t conn, uint8_t confirm)
{
    assert(mode == REMOTE_PAIR && conn == connection && confirm == SLE_PARIR_REQUEST_CONFIRM_ACCEPT);
    ++offers_accepted;
    sle_auth_info_evt_t info = {0};
    cm->auth_complete_cb(conn, &remote, 0, &info);
    cm->pair_complete_cb(conn, &remote, 0);
    return 0;
}
errcode_t sle_pair_remote_device(const sle_addr_t *peer)
{
    assert(mode != REMOTE_PAIR && mode != BOUND && ++pairs_sent == 1 && !memcmp(peer, &remote, sizeof(remote)));
    sle_auth_info_evt_t info = {0};
    sle_addr_t other = remote; other.addr[5] ^= 7;
    cm->auth_complete_cb(connection, &other, 0, &info);
    cm->auth_complete_cb(connection + 1, peer, 0, &info);
    cm->pair_complete_cb(connection, peer, mode == PAIR_ERROR ? 1 : 0);
    if (mode != WRONG_AUTH) cm->auth_complete_cb(connection, peer, 0, &info);
    return 0;
}
errcode_t ssapc_exchange_info_req(uint8_t id, uint16_t conn, ssap_exchange_info_t *p)
{
    assert(id == client_id && conn == connection && p->mtu_size == 251 && p->version == 0x101);
    ssap->exchange(id, conn, p, 0);
    ready = true;
    return 0;
}
errcode_t ssapc_find_structure(uint8_t id, uint16_t conn, native_find *p)
{
    assert(ready && data.authenticated && data.auth_info_present && id == client_id && conn == connection);
#ifdef HI3372_PEER_CONTROL
    assert(!hi3372_control_authorized_locked(data.generation,conn));
#endif
    assert(p->type == SSAP_FIND_TYPE_PRIMARY_SERVICE && p->start == 1 && p->end == UINT16_MAX && !p->uuid.len);
    native_service svc = {.start = 1, .end = 11};
    uuid_setu2(&svc.uuid, 0x0605);
    ssap->found(id, conn + 1, &svc, 0);
    ssap->found(id + 1, conn, &svc, 0);
    native_completion done = {.type = p->type};
    if (mode == DOWN) cm->connect_state_changed_cb(conn, &remote, SLE_ACB_STATE_DISCONNECTED, 0, SLE_DISCONNECT_BY_REMOTE_USER);
    if (mode == STALE_ONLY) return 0;
    ssap->found(id, conn, &svc, 0);
    if (mode == DUPLICATE) ssap->found(id, conn, &svc, 0);
    svc.start = mode == OVERLAP ? 11 : 15; svc.end = 90;
    uuid_setu2(&svc.uuid, 0x0606);
    if (mode == WRONG_UUID) svc.uuid.uuid[0] ^= 1;
    if (mode != MISSING) ssap->found(id, conn, &svc, 0);
    ssap->complete(id, conn, &done, mode == BAD_END ? 5 : SSAP_ERRCODE_ATTRIBUTE_NOT_FOUND);
#ifdef HI3372_PEER_CONTROL
    assert(hi3372_control_authorized_locked(data.generation,conn)==(data.phase==FOUND));
    assert(!hi3372_control_authorized_locked(data.generation+1,conn));
    assert(!hi3372_control_authorized_locked(data.generation,conn+1));
    if (data.phase==FOUND) {
        data.auth_info_present=0;
        assert(!hi3372_control_authorized_locked(data.generation,conn));
        data.auth_info_present=1;
    }
#endif
    return 0;
}
errcode_t sle_disconnect_remote_device(const sle_addr_t *peer)
{
    ++disconnects;
    if (mode != NO_DISCONNECT) cm->connect_state_changed_cb(connection, peer, SLE_ACB_STATE_DISCONNECTED, 0, SLE_DISCONNECT_BY_LOCAL_HOST);
    return 0;
}
errcode_t sle_create_connection_cancel(void) { assert(0); return 1; }
int main(int argc, char **argv)
{
    /* Each process has the same once-per-boot ownership as the candidate. */
    assert(argc == 2 && argv[1][1] == 0);
    mode = (enum scenario)(argv[1][0] - 'a');
    hi3372_peer_connection_init();
    hi3372_peer_connect_after_scan(true, 0);
    enum service_phase expected = FOUND;
    if (mode == WRONG_AUTH || mode == STALE_ONLY || mode == PASSIVE_NO_OFFER) expected = TIMED_OUT;
    else if (mode == DOWN) expected = LOST_LINK;
    else if (mode >= PAIR_ERROR && mode <= BAD_END) expected = FAILED;
    else if (mode == CALLBACK_REJECT) expected = FAILED;
    assert(data.phase == (uint32_t)expected);
    assert(unregistrations == (mode != NO_DISCONNECT));
    assert(disconnects == (mode != DOWN && mode != CALLBACK_REJECT));
    assert((data.active != 0) == (mode == NO_DISCONNECT));
#ifdef HI3372_PEER_CONTROL
    assert(hi3372_control_authorized_locked(data.generation,connection)==(mode==NO_DISCONNECT));
#endif
    assert(offers_accepted == (mode == REMOTE_PAIR));
#ifdef HI3372_NATIVE_INCOMING_CONTROL
    assert(!pairs_sent && data.pair_rc == UINT32_MAX);
#else
    assert(pairs_sent == (mode != REMOTE_PAIR && mode != BOUND && mode != CALLBACK_REJECT));
#endif
    if (expected == FOUND) assert(data.completed == 1 && data.as_start == 1 && data.ap_start == 15 && data.mtu == 251);
    if (mode == WRONG_AUTH || mode == PAIR_ERROR) assert(data.find_rc == UINT32_MAX && !data.completed);
    if (expected == TIMED_OUT) assert(slept >= 10000);
    if (!data.active && mode != CALLBACK_REJECT) {
        native_completion late = {.type = SSAP_FIND_TYPE_PRIMARY_SERVICE};
        uint32_t stale = data.stale;
        ssap->complete(client_id, connection, &late, 0);
        assert(data.stale == stale + 1 && data.phase == (uint32_t)expected);
    }
    assert(fwrite(&data, sizeof(data), 1, stdout) == 1);
    return 0;
}
