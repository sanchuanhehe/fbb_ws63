#include "peer_iso_group.h"
#include "soc_osal.h"
#include <assert.h>
#include <string.h>

extern uint8_t *__wrap_gle_dm_iso_create_group_info(uint8_t, uint8_t, uint8_t, uint8_t);
extern void __wrap_gle_dm_iso_rmv_group_info(uint8_t, uint8_t);

static enum { OK, NO_EVENT, FOREIGN, REJECT_INIT, REJECT_REMOVE, LIVE_AFTER_REMOVE } mode;
static uint8_t node[68];
static bool exists, create_pending, remove_pending;
static unsigned requests, retires, waits;

unsigned osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned irq) { assert(!irq); }
const uint8_t *gle_dm_iso_get_group_info(uint8_t set, uint8_t type)
{
    return exists && node[0] == set && node[1] == type ? node : NULL;
}
uint8_t *__real_gle_dm_iso_create_group_info(uint8_t set, uint8_t count, uint8_t type, uint8_t origin)
{
    node[0] = set;
    node[1] = type;
    node[2] = origin;
    node[3] = count;
    exists = true;
    return node;
}
void __real_gle_dm_iso_rmv_group_info(uint8_t set, uint8_t type)
{
    assert(set == 8 && type == 0);
    if (mode != LIVE_AFTER_REMOVE) exists = false;
}
uint32_t sle_iso_init_group(uint8_t type, uint8_t count, uint8_t *set, uint8_t *member)
{
    assert(type == 0 && count == 1 && ++requests == 1);
    if (mode == REJECT_INIT) return 1;
    *set = 8;
    *member = 0;
    create_pending = mode != NO_EVENT;
    return 0;
}
uint32_t sle_iso_deinit_group(uint8_t type, uint8_t set)
{
    assert(type == 0 && set == 8 && ++retires == 1);
    if (mode == REJECT_REMOVE) return 1;
    remove_pending = true;
    return 0;
}
unsigned long osal_msleep(unsigned int ms)
{
    assert(ms == 10);
    ++waits;
    if (create_pending) {
        create_pending = false;
        __wrap_gle_dm_iso_create_group_info(mode == FOREIGN ? 9 : 8, 1, 0, 0);
    }
    if (remove_pending) {
        remove_pending = false;
        __wrap_gle_dm_iso_rmv_group_info(8, 0);
    }
    return 0;
}

int main(int argc, char **argv)
{
    const char *cases[] = {"ok", "no-event", "foreign", "reject-init", "reject-remove", "live-after-remove"};
    assert(argc == 2);
    unsigned i = 0;
    while (i < sizeof(cases)/sizeof(cases[0]) && strcmp(cases[i], argv[1])) ++i;
    assert(i < sizeof(cases)/sizeof(cases[0]));
    mode = i;
    uint8_t set = 0xff, group = 0xff;
    assert(!hi3372_peer_iso_group_reserve(0, 1));
    assert(!hi3372_peer_iso_group_ids(7, 1, &set, &group) && set == 0xff && group == 0xff);
    bool ready = mode == OK || mode == REJECT_REMOVE || mode == LIVE_AFTER_REMOVE;
    assert(hi3372_peer_iso_group_reserve(7, 1) == ready);
    assert(requests == 1);
    assert(!hi3372_peer_iso_group_reserve(8, 1));
    assert(!hi3372_peer_iso_group_ids(8, 1, &set, &group));
    assert(!hi3372_peer_iso_group_ids(7, 0, &set, &group));
    assert(hi3372_peer_iso_group_ids(7, 1, &set, &group) == ready);
    if (ready) assert(set == 8 && group == 0);
    else assert(set == 0xff && group == 0xff);
    assert(!hi3372_peer_iso_group_retire(8, 1) && !retires);
    assert(hi3372_peer_iso_group_retire(7, 1) == (mode == OK));
    assert(retires == (unsigned)ready);
    assert(!hi3372_peer_iso_group_ids(7, 1, &set, &group));
    assert(!hi3372_peer_iso_group_retire(7, 1));
    if (mode == NO_EVENT) assert(waits == 50);
    if (mode == OK) assert(waits == 2 && !exists);
}
