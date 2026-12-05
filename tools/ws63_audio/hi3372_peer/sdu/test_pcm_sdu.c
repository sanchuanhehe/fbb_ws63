#include "pcm_sdu.h"
#include "pcm_path_native.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

void __wrap_hci_tl_gle_recv_icb_data_proc(void *, uint8_t, void *);
static unsigned int irq_depth, releases, foreign, offered;
static uint32_t generation;
static uint16_t expected_seq;
static bool in_irq, backpressure, stop_in_callback;
static uint8_t raw[4 + 5 + 8 + 320];
static uint8_t instance_marker;


/* These stubs replace only the pinned SDK's registry and asynchronous request
 * entry points. Completion is fed separately with the real slot 8/9 ABI. */
static const struct hi3372_pcm_link link = {{0x48a, 7}, 0, 14};
static uint16_t native_group = 0x562, native_member = 0x123;
static uint32_t lookup_rc, setup_rc, remove_rc, setups, removes;
static uint8_t native_dir;
static const uint8_t config[] = {0x12, 0x78};
static const struct hi3372_pcm_dli_codec test_codec = {
    .delay_us = 987, .company = 3, .vendor = 8, .format = 0xff,
    .config_bytes = sizeof(config), .config = config
};

static void check_identity(uint8_t type, uint8_t group, const struct hi3372_pcm_member *id)
{
    assert(type == link.type && group == link.group && id &&
           id->connection == link.id.connection && id->member == link.id.member);
}

uint32_t sle_iso_get_link_hdl(uint8_t type, uint8_t group, const struct hi3372_pcm_member *id,
                              uint16_t *group_hdl, uint16_t *member_hdl)
{
    check_identity(type, group, id);
    if (!lookup_rc) { *group_hdl = native_group; *member_hdl = native_member; }
    return lookup_rc;
}
uint32_t sle_iso_set_data_path(uint8_t type, uint8_t group, const struct hi3372_pcm_member *id,
                               const struct native_path_config *cfg)
{
    check_identity(type, group, id);
    assert(cfg && cfg->direction == native_dir && cfg->path_id == 0 &&
           cfg->format == test_codec.format && cfg->company == test_codec.company &&
           cfg->vendor == test_codec.vendor && cfg->delay_us == test_codec.delay_us &&
           cfg->config_bytes == sizeof(config) && memcmp(cfg->config, config, sizeof(config)) == 0);
    ++setups;
    return setup_rc;
}
uint32_t sle_iso_remove_data_path(uint8_t type, uint8_t group, const struct hi3372_pcm_member *id,
                                  uint8_t direction)
{
    check_identity(type, group, id);
    assert(native_dir == direction);
    ++removes;
    return remove_rc;
}

static enum hi3372_pcm_path_result result(struct hi3372_pcm_path *p, bool removing, uint8_t dir)
{
    return hi3372_pcm_path_result(p, generation, removing, link.group, link.type, &link.id, dir, 0);
}

static void path_transactions(struct hi3372_pcm_path *rx_path)
{
    struct hi3372_pcm_path tx_path = {0};
    struct hi3372_pcm_member foreign_id = link.id;
    foreign_id.connection++;
    lookup_rc = 1;
    assert(!hi3372_pcm_path_setup(rx_path, generation, &link, HI3372_PCM_RX, &test_codec));
    assert(setups == 0);
    lookup_rc = 0;
    native_member |= 0x1000;
    assert(!hi3372_pcm_path_setup(rx_path, generation, &link, HI3372_PCM_RX, &test_codec));
    assert(setups == 0);
    native_member &= 0xfff;
    native_dir = HI3372_PCM_RX;
    setup_rc = 8;
    assert(!hi3372_pcm_path_setup(rx_path, generation, &link, HI3372_PCM_RX, &test_codec));
    assert(rx_path->state == HI3372_PATH_EMPTY);
    setup_rc = 0;
    assert(hi3372_pcm_path_setup(rx_path, generation, &link, HI3372_PCM_RX, &test_codec));
    assert(!hi3372_pcm_path_setup(rx_path, generation, &link, HI3372_PCM_RX, &test_codec));
    assert(!hi3372_pcm_path_current(rx_path, generation, HI3372_PCM_RX));
    assert(!hi3372_pcm_path_remove(rx_path, generation));
    assert(result(rx_path, true, native_dir) == HI3372_PATH_UNRELATED);
    assert(result(rx_path, false, HI3372_PCM_TX) == HI3372_PATH_UNRELATED);
    assert(hi3372_pcm_path_result(rx_path, generation, false, link.group, link.type, &foreign_id,
                                  native_dir, 0) == HI3372_PATH_UNRELATED);
    assert(hi3372_pcm_path_result(rx_path, generation + 1, false, link.group, link.type, &link.id,
                                  native_dir, 0) == HI3372_PATH_UNRELATED);
    assert(hi3372_pcm_path_result(rx_path, generation, false, 0, 0, NULL,
                                  native_dir, 0x0c) == HI3372_PATH_UNATTRIBUTED_ERROR);
    assert(rx_path->state == HI3372_PATH_SETTING);
    assert(result(rx_path, false, native_dir) == HI3372_PATH_CONFIRMED);
    assert(!hi3372_pcm_path_current(rx_path, generation, HI3372_PCM_TX));
    ++native_group;
    assert(!hi3372_pcm_path_current(rx_path, generation, HI3372_PCM_RX));
    --native_group;
    native_dir = HI3372_PCM_TX;
    assert(hi3372_pcm_path_setup(&tx_path, generation, &link, HI3372_PCM_TX, &test_codec));
    hi3372_pcm_path_cancel(&tx_path, generation);
    assert(result(&tx_path, false, native_dir) == HI3372_PATH_CONFIRMED);
    assert(!hi3372_pcm_path_current(&tx_path, generation, HI3372_PCM_TX));
    assert(hi3372_pcm_path_remove(&tx_path, generation));
    assert(result(&tx_path, true, native_dir) == HI3372_PATH_CONFIRMED);
    assert(tx_path.state == HI3372_PATH_REMOVED && removes == 1);
    tx_path = (struct hi3372_pcm_path){0};
    assert(hi3372_pcm_path_setup(&tx_path, generation, &link, HI3372_PCM_TX, &test_codec));
    native_member++;
    assert(result(&tx_path, false, native_dir) == HI3372_PATH_FAILED);
    assert(tx_path.state == HI3372_PATH_FAULT);
    native_member--;
    native_dir = HI3372_PCM_RX;
}

unsigned int osal_irq_lock(void) { return irq_depth++; }
void osal_irq_restore(unsigned int key) { assert(key + 1 == irq_depth); irq_depth = key; }
int osal_in_interrupt(void) { return in_irq; }
void fsm_free(void *instance, uint8_t event, void *buf)
{
    assert(!irq_depth && instance == &instance_marker && event == 77 && buf == raw);
    if (stop_in_callback)
        assert(!hi3372_pcm_sdu_retired(generation));
    ++releases;
}
void __real_hci_tl_gle_recv_icb_data_proc(void *instance, uint8_t event, void *buf)
{
    assert(!irq_depth && instance == &instance_marker && event == 77 && buf == raw);
    ++foreign;
}
static bool offer(uint32_t gen, uint16_t seq, const uint8_t *data, uint16_t size)
{
    assert(!irq_depth && !in_irq && gen == generation && seq == expected_seq && size == 320);
    for (unsigned int i = 0; i < size; ++i)
        assert(data[i] == (uint8_t)(i * 11u + 37u));
    if (stop_in_callback) {
        assert(hi3372_pcm_sdu_stop(gen));
        assert(!hi3372_pcm_sdu_retired(gen));
    }
    ++offered;
    return !backpressure;
}
static void put(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void input(uint16_t flags, uint16_t seq, uint16_t status_len, uint16_t dli_len,
                  uint16_t extent, bool owned)
{
    put(raw, 5 + extent);
    put(raw + 2, 5);
    uint8_t *dli = raw + 9;
    put(dli, flags); put(dli + 2, dli_len); put(dli + 4, seq); put(dli + 6, status_len);
    for (unsigned int i = 0; i < 320; ++i)
        dli[8 + i] = (uint8_t)(i * 11u + 37u);
    unsigned int before = releases, old_foreign = foreign;
    __wrap_hci_tl_gle_recv_icb_data_proc(&instance_marker, 77, raw);
    assert(releases == before + 1 && foreign == old_foreign + (unsigned)!owned);
}
int main(void)
{
    enum { HANDLE = 0x123 };
    generation = 1;
    struct hi3372_pcm_sdu_binding b = {generation, HANDLE, offer};
    const audio_pcm_format fmt = {16000, 10000, 320, 16, 1, 1, 1};
    struct hi3372_pcm_path path = {0};
    assert(!hi3372_pcm_sdu_bind(&b, &fmt, &path));
    path_transactions(&path);
    b.member_handle ^= 0x100;
    assert(!hi3372_pcm_sdu_bind(&b, &fmt, &path));
    b.member_handle ^= 0x100;
    audio_pcm_format invalid = fmt; invalid.interval_us = 5000;
    input(HANDLE, 0, 320, 324, 328, false);
    assert(!hi3372_pcm_sdu_bind(&b, &invalid, &path));
    assert(hi3372_pcm_sdu_bind(&b, &fmt, &path));
    assert(!hi3372_pcm_sdu_bind(&b, &fmt, &path) && !hi3372_pcm_sdu_retired(generation));
    input(HANDLE+1, 0, 320, 324, 328, false);
    input(HANDLE, 0, 320, 324, 1, false);
    input(HANDLE, 0, 320, 324, 7, true);
    for (unsigned pb = 1; pb <= 3; ++pb)
        input(HANDLE | (pb << 12), 0, 320, 324, 328, true);
    input(HANDLE | 0x4000, 0, 320, 324, 328, true);
    input(HANDLE, 0, 320, 324 | 0x4000, 328, true);
    input(HANDLE, 0, 319, 324, 328, true);
    input(HANDLE, 0, 320, 324, 327, true);
    for (unsigned status = 1; status <= 3; ++status)
        input(HANDLE, 0, (uint16_t)(320 | status << 14), 324, 328, true);
    in_irq = true;
    input(HANDLE, 0, 320, 324, 328, true);
    in_irq = false;
    assert(offered == 0);
    expected_seq = 65535;
    input(HANDLE | 0x8000, expected_seq, 320, 324, 328, true);
    input(HANDLE, expected_seq, 320, 324, 328, true);
    expected_seq = 0;
    backpressure = true;
    input(HANDLE, expected_seq, 320, 324, 328, true);
    backpressure = false;
    input(HANDLE, expected_seq, 320, 324, 328, true);
    input(HANDLE, 65534, 320, 324, 328, true);
    stop_in_callback = true;
    expected_seq = 1;
    input(HANDLE, expected_seq, 320, 324, 328, true);
    input(HANDLE, 2, 320, 324, 328, true);
    struct hi3372_pcm_sdu_counts c;
    assert(hi3372_pcm_sdu_counts(generation, &c));
    assert(c.delivered == 3 && c.refused == 1 && c.duplicate == 1 && c.stale == 1 &&
           c.invalid_length == 3 && c.wrong_context == 1 && c.unsupported_fragment == 3 &&
           c.short_header == 1 && c.timestamped == 1 && c.stopping == 1 &&
           c.status[1] == 1 && c.status[2] == 1 && c.status[3] == 1);
    assert(hi3372_pcm_sdu_retired(generation) && !hi3372_pcm_sdu_bind(&b, &fmt, &path));
    input(HANDLE, 2, 320, 324, 328, false);
    remove_rc = 12;
    assert(!hi3372_pcm_path_remove(&path, generation) && path.state == HI3372_PATH_READY);
    remove_rc = 0;
    assert(hi3372_pcm_path_remove(&path, generation));
    assert(!hi3372_pcm_path_current(&path, generation, HI3372_PCM_RX));
    assert(result(&path, true, native_dir) == HI3372_PATH_CONFIRMED);
    assert(path.state == HI3372_PATH_REMOVED);
    b.generation = ++generation;
    assert(!hi3372_pcm_sdu_bind(&b, &fmt, &path));
    path = (struct hi3372_pcm_path){0};
    assert(hi3372_pcm_path_setup(&path, generation, &link, HI3372_PCM_RX, &test_codec));
    assert(result(&path, false, native_dir) == HI3372_PATH_CONFIRMED);
    assert(hi3372_pcm_sdu_bind(&b, &fmt, &path));
    expected_seq = 8000;
    input(HANDLE, expected_seq, 320, 324, 328, true);
    assert(hi3372_pcm_sdu_retired(generation));
    puts("Hi3372 periodic single-member SDU ingress and ownership checks passed");
}
