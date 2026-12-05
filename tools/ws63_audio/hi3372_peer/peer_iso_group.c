#include "peer_iso_group.h"
#include "soc_osal.h"
#include <stddef.h>

/* Pinned demo_bmic_rx libbth_gle.a. These wrappers observe the original Host
 * calls. They never retain or modify a vendor group pointer. */
extern uint32_t sle_iso_init_group(uint8_t, uint8_t, uint8_t *, uint8_t *);
extern uint32_t sle_iso_deinit_group(uint8_t, uint8_t);
extern const uint8_t *gle_dm_iso_get_group_info(uint8_t, uint8_t);
extern uint8_t *__real_gle_dm_iso_create_group_info(uint8_t, uint8_t, uint8_t, uint8_t);
extern void __real_gle_dm_iso_rmv_group_info(uint8_t, uint8_t);

enum { GROUP_NEW, GROUP_RESERVING, GROUP_READY, GROUP_RETIRING, GROUP_RETIRED, GROUP_FAULT };
enum { GROUP_UNICAST = 0, RESERVE_WAIT_MS = 500, POLL_MS = 10 };
static struct {
    uint32_t magic, version, size, generation, conn, phase;
    uint32_t init_rc, deinit_rc, creates, removes, wrong, host_new, host_gone;
    uint32_t set, group, host_set, host_member;
} record __asm__("hi3372_pcm_iso_group_record") __attribute__((used));
_Static_assert(sizeof(record) == 68, "group receipt layout");

static bool iso_set(uint8_t set) { return set >= 8 && set <= 10; }

static bool group_matches(const uint8_t *node, uint8_t set, uint8_t member)
{
    /* gle_dm_iso_create_group_info writes the identity at 0..3 and the
     * first native member label at +16. Reserved origin=0 is local Host. */
    return node && node[0] == set && node[1] == GROUP_UNICAST && node[2] == 0 &&
           node[3] == 1 && node[16] == member;
}

uint8_t *__wrap_gle_dm_iso_create_group_info(uint8_t set, uint8_t count, uint8_t type, uint8_t origin)
{
    bool selected = iso_set(set) && count == 1 && type == GROUP_UNICAST && origin == 0;
    bool preexisting = selected && gle_dm_iso_get_group_info(set, type) != NULL;
    uint8_t *node = __real_gle_dm_iso_create_group_info(set, count, type, origin);
    if (selected) {
        bool published = !preexisting && group_matches(node, set, 0) &&
                         gle_dm_iso_get_group_info(set, type) == node;
        unsigned irq = osal_irq_lock();
        if (record.phase == GROUP_RESERVING && !record.creates) {
            record.creates = 1;
            record.host_set = set;
            record.host_member = node ? node[16] : UINT32_MAX;
            record.host_new = published;
        } else if (record.generation && record.wrong != UINT32_MAX) {
            ++record.wrong;
        }
        osal_irq_restore(irq);
    }
    return node;
}

void __wrap_gle_dm_iso_rmv_group_info(uint8_t set, uint8_t type)
{
    unsigned irq = osal_irq_lock();
    bool selected = record.phase == GROUP_RETIRING && type == GROUP_UNICAST && set == record.set;
    osal_irq_restore(irq);
    bool existed = selected && group_matches(gle_dm_iso_get_group_info(set, type), set, 0);
    __real_gle_dm_iso_rmv_group_info(set, type);
    if (selected) {
        bool gone = existed && gle_dm_iso_get_group_info(set, type) == NULL;
        irq = osal_irq_lock();
        if (record.phase == GROUP_RETIRING && !record.removes) {
            record.removes = 1;
            record.host_gone = gone;
        } else if (record.wrong != UINT32_MAX) {
            ++record.wrong;
        }
        osal_irq_restore(irq);
    }
}

static void wait_host(bool retiring)
{
    for (unsigned elapsed = 0; elapsed < RESERVE_WAIT_MS; elapsed += POLL_MS) {
        unsigned irq = osal_irq_lock();
        bool observed = (retiring ? record.removes : record.creates) || record.wrong;
        osal_irq_restore(irq);
        if (observed) return;
        osal_msleep(POLL_MS);
    }
}

bool hi3372_peer_iso_group_reserve(uint32_t generation, uint16_t conn)
{
    unsigned irq = osal_irq_lock();
    if (!generation || record.phase != GROUP_NEW) { osal_irq_restore(irq); return false; }
    record.magic = 0x47504350;
    record.version = 1;
    record.size = sizeof(record);
    record.generation = generation;
    record.conn = conn;
    record.phase = GROUP_RESERVING;
    record.init_rc = record.deinit_rc = UINT32_MAX;
    osal_irq_restore(irq);

    uint8_t set = UINT8_MAX, member = UINT8_MAX;
    uint32_t rc = sle_iso_init_group(GROUP_UNICAST, 1, &set, &member);
    if (!rc) wait_host(false);

    irq = osal_irq_lock();
    record.init_rc = rc;
    record.set = set;
    record.group = member;
    bool ok = !rc && iso_set(set) && member == 0 && record.host_new &&
              record.host_set == set && record.host_member == member && !record.wrong;
    record.phase = ok ? GROUP_READY : GROUP_FAULT;
    osal_irq_restore(irq);
    return ok;
}

bool hi3372_peer_iso_group_ids(uint32_t generation, uint16_t conn, uint8_t *set, uint8_t *group)
{
    if (!set || !group) return false;
    unsigned irq = osal_irq_lock();
    bool ready = record.phase == GROUP_READY && record.generation == generation &&
                 record.conn == conn && !record.wrong;
    if (ready) {
        *set = (uint8_t)record.set;
        *group = (uint8_t)record.group;
    }
    osal_irq_restore(irq);
    return ready;
}

bool hi3372_peer_iso_group_retire(uint32_t generation, uint16_t conn)
{
    unsigned irq = osal_irq_lock();
    if (record.phase != GROUP_READY || record.generation != generation || record.conn != conn) {
        osal_irq_restore(irq);
        return false;
    }
    uint8_t set = (uint8_t)record.set;
    record.phase = GROUP_RETIRING;
    osal_irq_restore(irq);

    uint32_t rc = sle_iso_deinit_group(GROUP_UNICAST, set);
    if (!rc) wait_host(true);

    irq = osal_irq_lock();
    record.deinit_rc = rc;
    bool ok = !rc && record.host_gone && !record.wrong;
    record.phase = ok ? GROUP_RETIRED : GROUP_FAULT;
    osal_irq_restore(irq);
    return ok;
}
