/* One directed CM attempt per test process. There are deliberately no SSAP,
 * group, ISO, media or secret-material fixtures to satisfy accidental calls. */
#include "peer_connect.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

static uint32_t marker(uint32_t address);
static uint16_t field(unsigned index);
#define HI3372_PARENT_PROTECTION_FIXTURE 1
#define P_BMIC8(a) marker(a)
#define P_BMIC32(a) marker(a)
#define P_SED16(i) field(i)
#include "peer_services.c"

enum case_id {
    NORMAL, ALREADY_PAIRED, WRONG_HANDLE, WRONG_ROLE, ROLE_ERROR, INCOMING_PAIR, EARLY_AUTH,
    BAD_MARKER, WRONG_BASE, WRONG_LIMIT, PREVIOUS_PROTECTION, PAIR_ERROR, PAIR_STATUS,
    AUTH_ERROR, MISSING_INFO, OTHER_PEER, WRONG_ALGORITHM, DUPLICATE, WRONG_AA, LOST_IN_CALL,
    TIMEOUT, INTERRUPT, BAD_FIRST, CHANGED_OWNER, CHANGED_SELECTOR, PARTIAL_PROTECTION,
    LOST_DURING_HOLD, LATE_AUTH, NO_DISCONNECT, DEFERRED, OTHER_TARGET, END
};
static enum case_id scenario;
static unsigned irq_depth, connects, disconnects, pairs, declines, calls, reads, elapsed;
static sle_connection_callbacks_t *cm;
static sle_addr_t remote;
static const uint16_t expected_mask = HI3372_PROTECTION_MODE ? 0x0c00 : 0x0f00;
static bool live;
extern void __wrap_gle_aa_enable_encryption(void *request);

unsigned int osal_irq_lock(void)
{
    assert(!irq_depth);
    return irq_depth++;
}

void osal_irq_restore(unsigned int key)
{
    assert(!key && irq_depth == 1);
    irq_depth = key;
}

int osal_in_interrupt(void) { return scenario == INTERRUPT; }

static uint32_t marker(uint32_t address)
{
    assert(!irq_depth && live && diag.handle == 1 && diag.generation == 1 && !diag.role_rc && !diag.role);
    switch (address) {
        case 0x3cd18: return scenario == BAD_MARKER ? 0 : 0x0c451503;
        case 0x3c54c: return scenario == CHANGED_OWNER && reads == 8 ? 0 : 0xd80395be;
        case 0x8a0: return scenario == WRONG_LIMIT ? 2 : 3;
        case 0x92c: return scenario == WRONG_BASE ? 0x3774 : 0x3778;
        default: assert(0); return 0;
    }
}

static uint16_t field(unsigned index)
{
    assert(!irq_depth && live && reads < 12);
    unsigned n = reads++;
    assert(index == ((n % 4 == 0 || n % 4 == 3) ? 2 : 7));
    if (index == 7) return scenario == CHANGED_SELECTOR && n == 10 ? 0x0003 : 0x1403;
    if (n < 4) return scenario == PREVIOUS_PROTECTION ? 0x0f45 : 0x45;
    assert(calls == 1 && diag.paired && diag.authenticated);
    if (scenario == PARTIAL_PROTECTION) return 0x0400;
    if (scenario == BAD_FIRST) return expected_mask ^ 0x0300;
    return expected_mask | 0x45;
}

static void lost(void)
{
    assert(live);
    live = false;
    cm->connect_state_changed_cb((uint16_t)diag.handle, &remote, SLE_ACB_STATE_DISCONNECTED,
                                 SLE_PAIR_NONE, SLE_DISCONNECT_BY_LOCAL_HOST);
}

static void auth(void)
{
    sle_auth_info_evt_t info;
    info.crypto_algo = scenario == WRONG_ALGORITHM ? 2 : 1;
    info.key_deriv_algo = 1;
    info.integr_chk_ind = 0;
    sle_addr_t peer = remote;
    if (scenario == OTHER_PEER) peer.addr[5] ^= 1;
    cm->auth_complete_cb(1, &peer, scenario == AUTH_ERROR ? 3 : 0,
                         scenario == MISSING_INFO ? NULL : &info);
}

void __real_gle_aa_enable_encryption(void *request)
{
    const uint8_t *p = request;
    assert(!irq_depth && ++calls == 1);
    assert(p[20] == (scenario == WRONG_AA ? 0 : HI3372_PROTECTION_MODE));
    if (scenario == LOST_IN_CALL) lost();
}

static void complete_pair(void)
{
    auth();
    if (scenario == DUPLICATE) auth();
    if (diag.issue) return;
    uint8_t request[22];
    request[0] = scenario == WRONG_AA ? 2 : 1;
    request[1] = request[18] = request[19] = request[20] = 0;
    __wrap_gle_aa_enable_encryption(request);
    if (live) cm->pair_complete_cb(1, &remote, scenario == PAIR_STATUS ? 5 : 0);
}

unsigned long osal_msleep(unsigned int ms)
{
    assert(!irq_depth && ms == 10);
    elapsed += ms;
    if (scenario == DEFERRED && elapsed == 30) complete_pair();
    if (scenario == LOST_DURING_HOLD && elapsed == 100) lost();
    if (scenario == LATE_AUTH && elapsed == 100) auth();
    return 0;
}

errcode_t sle_connection_register_callbacks(sle_connection_callbacks_t *p)
{
    assert(!irq_depth && p && !cm);
    cm = p;
    return 0;
}

errcode_t sle_default_connection_param_set(sle_default_connect_param_t *params)
{
    assert(!irq_depth && params->min_interval == 80 && params->max_interval == 80);
    return 0;
}

errcode_t sle_get_connect_role(uint16_t handle, uint8_t *role)
{
    assert(!irq_depth && live && handle == diag.handle);
    *role = scenario == WRONG_ROLE ? SLE_LINK_ROLE_T : SLE_LINK_ROLE_G;
    return scenario == ROLE_ERROR ? 7 : 0;
}

errcode_t sle_connect_remote_device(const sle_addr_t *peer)
{
    assert(!irq_depth && !live && ++connects == 1);
    assert(!memcmp(peer->addr, (const uint8_t[]){2, 0x63, 0, 0, 3, 9}, 6));
    live = true;
    remote = *peer;
    cm->connect_state_changed_cb(scenario == WRONG_HANDLE ? 2 : 1, peer, SLE_ACB_STATE_CONNECTED,
                                 scenario == ALREADY_PAIRED ? SLE_PAIR_PAIRED : SLE_PAIR_NONE, 0);
    if (scenario == INCOMING_PAIR) cm->pair_request_cb(1, peer);
    if (scenario == EARLY_AUTH) auth();
    return 0;
}

errcode_t sle_pair_remote_device(const sle_addr_t *peer)
{
    assert(!irq_depth && live && ++pairs == 1 && !memcmp(peer->addr, remote.addr, 6));
    assert(hi3372_pcm_protection_record.armed && reads == 4);
    if (scenario == PAIR_ERROR) return 7;
    if (scenario != TIMEOUT && scenario != DEFERRED) complete_pair();
    return 0;
}

errcode_t sle_set_pair_request_result(uint16_t conn, uint8_t confirm)
{
    assert(!irq_depth && conn == 1 && confirm == SLE_PARIR_REQUEST_CONFIRM_REJECT && ++declines == 1);
    return 0;
}

errcode_t sle_disconnect_remote_device(const sle_addr_t *peer)
{
    assert(!irq_depth && live && ++disconnects == 1 && !memcmp(peer->addr, remote.addr, 6));
    assert(hi3372_pcm_protection_record.revoked && !hi3372_pcm_protection_record.armed);
    if (scenario != NO_DISCONNECT) lost();
    return 0;
}

errcode_t sle_create_connection_cancel(void) { assert(0); return 1; }

int main(int argc, char **argv)
{
    assert(argc == 2);
    scenario = (enum case_id)atoi(argv[1]);
    assert(scenario < END);
    hi3372_peer_connection_init();
    hi3372_peer_connect_after_scan(true, 0);
    hi3372_peer_connect_after_scan(true, 0);
    assert(!irq_depth && diag.magic == 0x50525031 && diag.size == 160 && diag.version == 1);
    if (scenario == OTHER_TARGET) {
        assert(!connects && !pairs && !reads && !calls && !disconnects);
        return 0;
    }
    assert(connects == 1 && declines == (scenario == INCOMING_PAIR));
    assert(disconnects == (scenario != LOST_IN_CALL && scenario != LOST_DURING_HOLD));
    assert(!hi3372_pcm_protection_record.armed && hi3372_pcm_protection_record.revoked);
    if (scenario == NO_DISCONNECT) {
        assert(live && diag.active && !diag.down && !diag.retired && elapsed == 2500);
        return 0;
    }
    assert(!live && !diag.active && diag.down == 1 && diag.retired == 1);
    if (scenario == NORMAL || scenario == DEFERRED) {
        assert(!diag.issue && diag.phase == P_COMPLETE && calls == 1 && reads == 12);
        assert(diag.wait_ms == (scenario == DEFERRED ? 30u : 0u) && diag.hold_ms == 500);
        assert(!diag.auth_mode && !diag.auth_status && !diag.pair_status);
        for (unsigned i = 0; i < 3; ++i) {
            const hi3372_parent_protection_point *p = &diag.points[i];
            assert(p->state == 1 && p->protect_first == (i ? expected_mask : 0));
            assert(p->protect_last == p->protect_first && p->selector_first == 0x1400 &&
                   p->selector_last == p->selector_first);
        }
    } else {
        assert(diag.issue && diag.phase != P_COMPLETE);
        if (scenario <= WRONG_LIMIT || scenario == INTERRUPT) assert(!reads && !pairs);
        if (scenario == PREVIOUS_PROTECTION) assert(reads == 4 && !pairs);
        if (scenario == TIMEOUT) assert(diag.phase == P_TIMEOUT && !calls && elapsed == 10000);
        if (scenario == CHANGED_OWNER) assert(diag.points[1].state == 2);
        if (scenario == CHANGED_SELECTOR) assert(diag.points[2].state == 3);
        if (scenario == LOST_DURING_HOLD) assert(diag.phase == P_LOST && reads == 8);
    }
    return 0;
}
