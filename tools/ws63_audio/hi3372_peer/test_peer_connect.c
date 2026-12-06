/* Native API and scheduling fixtures, actual matcher and connection owner. */
#include <assert.h>
#include "peer_connect.c"

enum scenario { NORMAL, REFUSED, TIMEOUT, LATE, PEER_DROP, DISCONNECT_TIMEOUT };
static enum scenario mode;
#ifdef HI3372_NATIVE_PARENT_10MS
static unsigned parent_requests, reject_parent;
errcode_t sle_default_connection_param_set(sle_default_connect_param_t *p)
{
    assert(++parent_requests==1 && p->min_interval==80 && p->max_interval==80 && p->timeout==508);
    assert(p->scan_interval==32 && p->scan_window==32 && p->gt_negotiate==1 && p->initiate_phys==1);
    return reject_parent;
}
errcode_t sle_get_connect_role(uint16_t conn,uint8_t *role)
{ assert(conn==0);*role=SLE_LINK_ROLE_G;return 0; }
#endif
static unsigned int calls, cancels, drops, denied, registered, slept_ms;
static sle_connection_callbacks_t *observer;
static const sle_addr_t other = {.addr = {2,0x63,0,0,0,1}};
static const uint16_t channel = 0; /* A valid native connection ID. */
#ifdef HI3372_STOCK_PEER_SCHEDULE
static bool reject_schedule, finished_quiet;
static unsigned schedules, finishes, services_retired;

void hi3372_services_init(sle_connection_callbacks_t *callbacks) {assert(callbacks);}
bool hi3372_services_prepare(void) {return true;}
void hi3372_services_up(uint32_t gen,uint16_t conn,const sle_addr_t *peer,sle_pair_state_t pair)
{assert(gen==1 && conn==channel && peer && !pair);}
void hi3372_services_down(void) {}
void hi3372_services_observe(void)
{
    for (unsigned elapsed=0; elapsed<OBSERVE_MS && phase()==CONNECTED; elapsed+=POLL_MS) osal_msleep(POLL_MS);
}
void hi3372_services_retire(void) {++services_retired;}

bool hi3372_peer_schedule_register(uint32_t gen,const uint8_t address[6])
{
    assert(gen==1 && ++schedules==1 && !memcmp(address,target.addr,6));
    return !reject_schedule;
}
void hi3372_peer_schedule_finish(uint32_t gen,bool parent_quiet)
{
    assert(gen==1 && ++finishes==1);
    finished_quiet=parent_quiet;
}
#endif

unsigned int osal_irq_lock(void) {return 0;}
void osal_irq_restore(unsigned int irq) {(void)irq;}
unsigned long osal_msleep(unsigned int ms)
{
    slept_ms += ms;
    if (mode == PEER_DROP && phase() == CONNECTED) {
        observer->connect_state_changed_cb(channel, &target, SLE_ACB_STATE_DISCONNECTED, 0, SLE_DISCONNECT_BY_REMOTE_USER);
    }
    return 0;
}
errcode_t sle_connection_register_callbacks(sle_connection_callbacks_t *c)
{
    observer = c;
    assert(++registered == 1);
    return 0;
}
errcode_t sle_connect_remote_device(const sle_addr_t *addr)
{
#ifdef HI3372_STOCK_PEER_SCHEDULE
    assert(schedules==1 && !reject_schedule);
#endif
#ifdef HI3372_NATIVE_PARENT_10MS
    assert(parent_requests==1);
#endif
    assert(++calls == 1 && !memcmp(addr, &target, sizeof(target)));
    if (mode == REFUSED) return 1;
    if (mode == TIMEOUT || mode == LATE) return 0;
    observer->connect_state_changed_cb(channel, &other, SLE_ACB_STATE_CONNECTED, 0, 0);
    observer->connect_state_changed_cb(channel, addr, SLE_ACB_STATE_CONNECTED, 0, 0);
    observer->connect_state_changed_cb(8, addr, SLE_ACB_STATE_DISCONNECTED, 0, 0);
    observer->pair_request_cb(8, addr);
    observer->pair_request_cb(channel, addr);
    return 0;
}
errcode_t sle_set_pair_request_result(uint16_t conn_id, uint8_t answer)
{
    assert(conn_id == channel && answer == SLE_PARIR_REQUEST_CONFIRM_REJECT);
    ++denied;
    return 0;
}
errcode_t sle_create_connection_cancel(void)
{
    ++cancels;
    if (mode == LATE) observer->connect_state_changed_cb(channel, &target, SLE_ACB_STATE_CONNECTED, 0, 0);
    return 0;
}
errcode_t sle_disconnect_remote_device(const sle_addr_t *addr)
{
    assert(++drops == 1 && !memcmp(addr, &target, sizeof(target)));
    if (mode != DISCONNECT_TIMEOUT) {
        observer->connect_state_changed_cb(channel, addr, SLE_ACB_STATE_DISCONNECTED, 0, SLE_DISCONNECT_BY_LOCAL_HOST);
    }
    return 0;
}
static void setup(enum scenario m)
{
    calls = cancels = drops = denied = registered = slept_ms = 0;
    mode = m;
    memset(&record, 0, sizeof(record));
#ifdef HI3372_STOCK_PEER_SCHEDULE
    schedules=finishes=services_retired=0;
    reject_schedule=finished_quiet=false;
#endif
#ifdef HI3372_NATIVE_PARENT_10MS
    memset(&parent_record,0,sizeof(parent_record));
    parent_requests=reject_parent=0;
#endif
    hi3372_peer_connection_init();
}
int main(void)
{
    uint8_t bytes[] = {1,1,1,2,1,2,7,4,5,6,6,6,3,14,6,6,1,0,0,0,1,0,0,0,1,0,0,0};
    assert(hi3372_peer_candidate(0, target.addr, 0, bytes, sizeof(bytes)));
    const uint8_t default_address[] = {2, 0x63, 0, 0, 0, 2};
    const uint8_t isolated_address[] = {2, 0x63, 0, 0, 3, 9};
    assert(hi3372_peer_candidate(0, default_address, 0, bytes, sizeof(bytes)) ==
           (memcmp(target.addr, default_address, sizeof(default_address)) == 0));
    assert(hi3372_peer_candidate(0, isolated_address, 0, bytes, sizeof(bytes)) ==
           (memcmp(target.addr, isolated_address, sizeof(isolated_address)) == 0));
    assert(!hi3372_peer_candidate(1, target.addr, 0, bytes, sizeof(bytes)));
    assert(!hi3372_peer_candidate(0, other.addr, 0, bytes, sizeof(bytes)));
    assert(!hi3372_peer_candidate(0, target.addr, 1, bytes, sizeof(bytes)));
    assert(!hi3372_peer_candidate(0, target.addr, 0, bytes, sizeof(bytes)-1));
    assert(!hi3372_peer_candidate(0, target.addr, 0, bytes, 12)); /* No Table 89. */
    bytes[8] = 4;
    assert(!hi3372_peer_candidate(0, target.addr, 0, bytes, sizeof(bytes)));
    bytes[8] = 5;
    bytes[24] = 0;
    assert(!hi3372_peer_candidate(0, target.addr, 0, bytes, sizeof(bytes)));

    setup(NORMAL); hi3372_peer_connect_after_scan(false, 0); assert(phase() == SCAN_INCOMPLETE && !calls);
    setup(NORMAL); hi3372_peer_connect_after_scan(true, UINT32_MAX); assert(phase() == NO_MATCH && !calls);
    setup(NORMAL); hi3372_peer_connect_after_scan(true, 3); hi3372_peer_connect_after_scan(true, 3);
    assert(phase() == DISCONNECTED && record.slot == 3 && record.connected_generation == 1 && !record.conn_id);
    assert(record.connected == 1 && record.disconnected == 1 && drops == 1 && denied == 1 &&
           record.unmatched_callbacks == 2 && slept_ms == OBSERVE_MS);
#ifdef HI3372_STOCK_PEER_SCHEDULE
    assert(schedules==1 && finishes==1 && finished_quiet && services_retired==1);
#endif
#ifdef HI3372_NATIVE_PARENT_10MS
    assert(parent_record.generation==1 && parent_record.connection==0 && parent_record.role==SLE_LINK_ROLE_G);
    assert(!parent_record.set_rc && !parent_record.role_rc && parent_requests==1);
    setup(NORMAL);reject_parent=5;hi3372_peer_connect_after_scan(true, 3);
    assert(parent_record.set_rc==5 && parent_record.role_rc==UINT32_MAX && calls==0 && phase()==REQUEST_REJECTED);
#endif
#ifdef HI3372_STOCK_PEER_SCHEDULE
    setup(NORMAL); reject_schedule=true; hi3372_peer_connect_after_scan(true,3);
    assert(phase()==REQUEST_REJECTED && !calls && schedules==1 && finishes==1 && finished_quiet && services_retired==1);
#endif
    setup(REFUSED); hi3372_peer_connect_after_scan(true, 0); assert(phase() == REQUEST_REJECTED && !drops && !slept_ms);
    setup(TIMEOUT); hi3372_peer_connect_after_scan(true, 0);
    assert(cancels == 1 && !drops && record.connect_timeout && record.cleanup_timeout && phase() == CANCELLING);
#ifdef HI3372_STOCK_PEER_SCHEDULE
    assert(finishes==1 && !finished_quiet && !services_retired);
#endif
    observer->connect_state_changed_cb(7, &target, SLE_ACB_STATE_DISCONNECTED, 0, SLE_DISCONNECT_BY_CONNECT_TIMEOUT);
    assert(phase() == DISCONNECTED && !record.connected && record.cleanup_timeout);
    setup(LATE); hi3372_peer_connect_after_scan(true, 0);
    assert(record.connect_timeout && cancels == 1 && drops == 1 && phase() == DISCONNECTED && !record.cleanup_timeout);
    setup(PEER_DROP); hi3372_peer_connect_after_scan(true, 0); assert(phase() == DISCONNECTED && !drops);
    setup(DISCONNECT_TIMEOUT); hi3372_peer_connect_after_scan(true, 0);
    assert(phase() == DISCONNECTING && record.cleanup_timeout && record.disconnected == 0);
    return 0;
}
