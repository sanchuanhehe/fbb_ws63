/* WS63 mesh controller diagnostic, opt in with environment WS63_ISO_PROBE=1.
 * This is a measurement harness, NOT an implementation of IOB/IMB.
 * Internal ABI evidence: output/sle-mesh-research-20261027/ws63-controller/asm/
 * gle_isr_ram.c.obj.asm; evt_prog_ram.c.obj.asm. Callback table is 100 bytes,
 * i.e. 25 RV32 pointers, not 64 entries despite a six-bit hardware event ID.
 */
#ifdef WS63_ISO_PROBE
#include <stdint.h>
#include <stddef.h>
#include "soc_osal.h"
#include "ws63_iob_rx.h"
#include "ws63_imb_rx.h"
#include "los_memory.h"
#include "app_init.h"
#include "at.h"
#include "sle_device_discovery.h"
#include "sle_connection_manager.h"

#define PROBE_ID "ws63-iso-probe-fedora-r40-20261028"
#define PROBE_ADV_HANDLE 1
#define EM_BASE 0x49010000u
#define SED_BYTES 196u
#define IRQ_SLOTS 25u
#define TRACE_COUNT 64u
#define GOOD_SAMPLES 32u
#define APP_PACKETS 240u

extern uint32_t g_em_size;
extern uint16_t g_em_comm_sed_offset;
extern uint16_t g_em_comm_txpd_desc_offset;
extern uint16_t g_em_gle_rx_desc_offset;
extern uint16_t g_em_gle_int_queue_offset;
extern uint16_t g_em_eeq_normal_offset;
extern uint16_t g_em_eeq_urgent_offset;
extern uint8_t g_em_comm_sed_count_extra;
extern uint8_t g_max_nb_active_link;
extern uint8_t g_em_gle_int_queue_cnt;
/* ABI from lm_gle_iob_create_desc and lm_gle_img_create_desc call sites. */
extern uint8_t em_alloc_head_sed_id(uint8_t kind, uint16_t *id);
extern void em_free_sed_id(uint16_t id);
extern uint8_t em_get_sed_type(uint16_t id);
extern int lm_gle_iob_start_master(uint16_t *id, void *parameters);
extern int lm_gle_iob_start_slave(uint16_t *id, void *parameters);
extern void lm_gle_iob_disc_without_terminate(uint16_t id, uint32_t source, uint8_t reason);
extern void *evt_task_comm_env_get(uint16_t id);
extern uint32_t dts_gle_read_cur_clock(void);
extern uint8_t em_get_gle_rx_desc(void);
extern uint8_t em_get_gle_next_rx_desc(uint8_t id);
extern uint8_t g_em_gle_rx_desc_count;
extern uint16_t g_em_gle_tx_buff_data_size, g_em_comm_rx_buff_size;
extern uint16_t dm_gle_hci_get_max_tx_octets(void);
extern uint8_t encrypt_is_tx_mic_en(uint16_t handle);
extern void *em_alloc_gle_pri_tx_buff(void);
extern void em_free_gle_pri_tx_buff(void *buffer);
extern void *hw_em_get_gle_tx_buff_free_list(void);
extern void *hw_em_tx_desc_get_txpd_free_list(void);
extern uint32_t list_size(const void *list);
extern void *dts_malloc(uint32_t size);
extern void dts_free(void *ptr);
extern int evt_task_gle_iob_send_iob_data(void *node);
extern int evt_task_gle_imb_send_imb_data(void *node);
extern uint16_t em_get_rx_buff_offset(uint8_t index);
extern uint16_t evt_task_gle_get_rx_length(uint16_t id, uint8_t rx);
extern int evt_sched_update_acl_param_with_instant(const void *parameters);
/* IMB native ABI recovered from local objects; see imb-lifecycle-notes.txt. */
extern int lm_gle_img_fsm_create(uint8_t group, uint8_t role, uint32_t *fsm);
extern int lm_gle_img_setup(const void *parameters, uint16_t *members, uint32_t unused);
extern void *lm_gle_get_img_desc(uint8_t group);
extern int lm_gle_imb_create_tnode_desc(uint8_t group);
extern void lm_gle_tnode_imb_desc_param_init(uint8_t group, const void *parameters);
extern void lm_gle_delete_img_desc(uint8_t group);
extern void lm_gle_imb_sub_interval_calc(uint8_t group, uint8_t member);
extern void lm_gle_imb_max_tx_time_set(uint8_t group, uint8_t member, const void *order);
extern void lm_gle_imb_init_task_param(uint8_t group, void *env, uint32_t delta, uint16_t fine);
extern int evt_task_gle_imb_create(uint16_t id, void *env);
extern void evt_task_gle_imb_init_sed(void *env, uint16_t id);
extern void evt_task_gle_imb_param_set_valid(uint16_t id, uint8_t member, uint8_t valid);
extern void evt_task_imb_sed_nextptr_update(uint16_t id);
extern void evt_task_gle_imb_set_sed_update_flag(uint16_t id, uint8_t valid);
extern void evt_task_gle_imb_txpd_alloc(void *env);
extern int evt_task_gle_imb_create_es_task(void *env);
extern void evt_task_gle_imb_destory(uint16_t id);
extern int lm_gle_img_disc_active_imb_act(void *message);
extern void fsm_trans_state_ext(void *fsm, uint16_t state, uint32_t source_line);
extern uint8_t g_es_env[];
extern int list_contain(const void *list, const void *node);
extern void evt_sched_remove_intv(void *interval);


/* gle_isr passes (entry, clock); its caller discards the return register. */
typedef void (*probe_irq_cb)(const volatile uint32_t *entry, uint32_t clock);
extern probe_irq_cb g_gle_isr_process_tbl[IRQ_SLOTS];
static probe_irq_cb g_original[IRQ_SLOTS];
static volatile uint32_t g_irq_count[IRQ_SLOTS];
typedef struct { uint32_t id, clock, word0, word1; } probe_trace;
static volatile probe_trace g_trace[TRACE_COUNT];
static volatile uint32_t g_trace_written;
static volatile uint32_t g_enable_done, g_enable_status;
static volatile uint32_t g_adv_start_done, g_adv_start_status;
static volatile uint32_t g_adv_stop_done, g_adv_stop_status;
static volatile uint32_t g_request;
static uint32_t g_hooked;
static volatile uint32_t g_seek_start_done, g_seek_start_status;
static volatile uint32_t g_seek_stop_done, g_seek_stop_status;
static volatile uint32_t g_seek_count, g_seek_matches;
typedef struct {
    sle_addr_t addr;
    uint8_t length, data_status, rssi, match;
    uint8_t data[24];
} probe_rx_record;
static probe_rx_record g_rx[16];
static uint32_t g_adv_sequence;
static sle_addr_t g_peer, g_connected_peer;
static volatile uint32_t g_peer_valid, g_connected, g_connect_count, g_disconnect_count;
static volatile uint32_t g_conn_id, g_disconnect_reason;
static uint32_t g_iob_needs_reset;
static uint32_t g_app_mode;
/* Native event callback ABI from evt_task_gle_iob_isr_cbk and its dispatch.
 * Preserve its return and arguments. Only bounded RAM/EM snapshots in ISR. */
typedef int (*probe_event_cb)(uint32_t event, void *env, const uint16_t *info);
static probe_event_cb g_iob_original;
static volatile uint32_t g_iob_events[11];
typedef struct { uint16_t id, status, fields, length, sed_rx; } probe_iob_rx;
static volatile probe_iob_rx g_iob_rx[8];
static volatile uint32_t g_iob_rx_written;
static volatile uint32_t g_rx_sample_counts[3], g_good_written;
static volatile uint8_t g_good_data[GOOD_SAMPLES][32];
static volatile uint16_t g_good_length[GOOD_SAMPLES], g_good_native_length[GOOD_SAMPLES];
static volatile uint32_t g_good_clock[GOOD_SAMPLES];
static volatile uint8_t g_good_desc[GOOD_SAMPLES][72];
static volatile uint32_t g_good_empty, g_good_payloads;
static uint32_t g_center_enabled;
static volatile uint32_t g_center_count, g_center_before[4], g_center_after[4];
static volatile int g_center_status;
static volatile uint32_t g_rx_empty, g_rx_invalid_count, g_anomaly_written, g_hw_written;
static volatile uint16_t g_anomaly_status[8], g_anomaly_length[8];
static volatile uint8_t g_anomaly_data[8][32], g_anomaly_desc[8][72];
static volatile uint8_t g_hw_sed[4][196], g_hw_txpd[4][28];
static volatile uint16_t g_hw_txhead[4];
static volatile uint32_t g_hw_pending[4], g_hw_programmed[4], g_hw_stage[4];
static volatile uint32_t g_acb_config[21];
static volatile uint32_t g_acb_capture_count;
static volatile uint16_t g_acb_native_id;
static uint32_t g_sync_valid, g_sync_role, g_sync_delta, g_sync_fine, g_sync_time, g_sync_capture;
static uint32_t g_pair_anchor;
extern int __real_evt_task_gle_acb_create(uint16_t id, const void *configuration);

int __wrap_evt_task_gle_acb_create(uint16_t id, const void *configuration)
{
    int result = __real_evt_task_gle_acb_create(id, configuration);
    if (result == 0) {
        unsigned int key = osal_irq_lock();
        const uint32_t *p = (const uint32_t *)configuration;
        for (unsigned int i = 0; i < 21; ++i) { g_acb_config[i] = p[i]; }
        g_acb_native_id = id;
        g_acb_capture_count++;
        osal_irq_restore(key);
    }
    return result;
}

/* Snapshot only the descriptors the original callback will consume. RX callback
 * uses SED+4 high nibble; completion uses SED.byte85 minus env.byte46. */
static void probe_iob_rx_snapshot(void *env, uint32_t count, uint16_t sed_rx)
{
    if (count == 0) { g_rx_empty++; return; }
    if (count > g_em_gle_rx_desc_count) { g_rx_invalid_count++; return; }
    uint8_t id = em_get_gle_rx_desc();
    (void)env;
    for (uint32_t k = 0; k < count; ++k) {
        uint32_t offset = g_em_gle_rx_desc_offset + 72u * id;
        if (id >= g_em_gle_rx_desc_count || offset + 72 > g_em_size) { g_rx_invalid_count++; break; }
        const volatile uint16_t *rx = (const volatile uint16_t *)(uintptr_t)(EM_BASE + offset);
        uint16_t status = rx[1];
        /* Native code additionally clears bit6 after applying0x3b7f. */
        unsigned int category = (status & 1) ? 1 : ((status & 0x3b3f) ? 2 : 0);
        g_rx_sample_counts[category]++;
        uint32_t n = g_iob_rx_written;
        if (n < 8) {
            g_iob_rx[n].id = id; g_iob_rx[n].status = status;
            g_iob_rx[n].fields = rx[2]; g_iob_rx[n].length = rx[13];
            g_iob_rx[n].sed_rx = sed_rx; g_iob_rx_written = n + 1;
        }
        uint32_t good_index = g_good_written, anomaly = g_anomaly_written;
        uint32_t payload_length = rx[13] >> 5;
        if (category == 0) {
            if (payload_length == 0) { g_good_empty++; }
            else { g_good_payloads++; }
        }
        if ((category == 0 && payload_length != 0 && good_index < GOOD_SAMPLES) || (status != 0x8081 && anomaly < 8)) {
            uint8_t buffer_id = *((const volatile uint8_t *)rx + 34);
            uint32_t buffer_offset = em_get_rx_buff_offset(buffer_id);
            if (g_em_comm_rx_buff_size >= 32 && buffer_offset + 32 <= g_em_size) {
                const volatile uint8_t *data = (const volatile uint8_t *)(uintptr_t)(EM_BASE + buffer_offset);
                if (category == 0 && payload_length != 0 && good_index < GOOD_SAMPLES) {
                    for (unsigned int i = 0; i < 32; ++i) { g_good_data[good_index][i] = data[i]; }
                    g_good_clock[good_index] = dts_gle_read_cur_clock();
                    for (unsigned int i = 0; i < 72; ++i) { g_good_desc[good_index][i] = ((const volatile uint8_t *)rx)[i]; }
                    g_good_native_length[good_index] = evt_task_gle_get_rx_length(*(const uint16_t *)((const uint8_t *)env + 40), id);
                    g_good_length[good_index] = rx[13] >> 5; g_good_written++;
                }
                if (status != 0x8081 && anomaly < 8) {
                    for (unsigned int i = 0; i < 32; ++i) { g_anomaly_data[anomaly][i] = data[i]; }
                    for (unsigned int i = 0; i < 72; ++i) { g_anomaly_desc[anomaly][i] = ((const volatile uint8_t *)rx)[i]; }
                    g_anomaly_status[anomaly] = status; g_anomaly_length[anomaly] = rx[13] >> 5;
                    g_anomaly_written++;
                }
            }
        }
        id = em_get_gle_next_rx_desc(id);
    }
}

static void probe_iob_hw_snapshot(const uint8_t *env, uint32_t stage)
{
    uint32_t n = g_hw_written;
    if (n >= 4) { return; }
    uint16_t sed_id = *(const uint16_t *)(env + 40);
    uint32_t offset = g_em_comm_sed_offset + SED_BYTES * sed_id;
    if (offset + SED_BYTES > g_em_size) { return; }
    const volatile uint8_t *sed = (const volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
    for (unsigned int i = 0; i < 196; ++i) { g_hw_sed[n][i] = sed[i]; }
    uint16_t txhead = *(const volatile uint16_t *)(sed + 22);
    g_hw_txhead[n] = txhead;
    for (unsigned int i = 0; i < 28; ++i) { g_hw_txpd[n][i] = 0; }
    if (txhead >= g_em_comm_txpd_desc_offset && txhead + 28u <= g_em_size &&
        (txhead - g_em_comm_txpd_desc_offset) % 28u == 0) {
        const volatile uint8_t *pd = (const volatile uint8_t *)(uintptr_t)(EM_BASE + txhead);
        for (unsigned int i = 0; i < 28; ++i) { g_hw_txpd[n][i] = pd[i]; }
    }
    g_hw_pending[n] = list_size(env + 240);
    g_hw_programmed[n] = list_size(env + 252);
    g_hw_stage[n] = stage; g_hw_written++;
}

static int probe_iob_event(uint32_t event, void *env, const uint16_t *info)
{
    if (event < 11) { g_iob_events[event]++; }
    const uint8_t *e = env;
    uint16_t sed_id = *(const uint16_t *)(e + 40);
    uint32_t offset = g_em_comm_sed_offset + SED_BYTES * sed_id;
    if (!g_app_mode && (event == 10 || event == 8 || event == 9) && offset + SED_BYTES <= g_em_size) {
        const volatile uint8_t *sed = (const volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
        uint16_t rx = *(const volatile uint16_t *)(sed + 4);
        uint32_t count = event == 10 ? rx >> 12 : (uint8_t)(sed[85] - e[46]);
        probe_iob_rx_snapshot(env, count, rx);
    }
    uint32_t was_established = e[118];
    int result = g_iob_original(event, env, info);
    if (g_center_enabled && e[42] == 1 && !was_established && e[118] && g_good_written) {
        /* Native connection_established schedules a future instant. Reissue
         * that same instant before it can apply, advancing the80us RX window
         * by40us. Local scheduler disassembly confirms future-instant updates
         * replace pending fields56/60/64/68; no allocation or waiting here.
         * Controlled first-acquisition correction,not continuous drift tracking. */
        uint32_t update[4];
        update[0] = *(const uint32_t *)(e + 0);
        update[1] = *(const uint32_t *)(e + 100);
        update[2] = *(const uint32_t *)(e + 144);
        uint32_t fine = *(const uint16_t *)(e + 142);
        uint32_t instant = *(const uint16_t *)(e + 140);
        update[3] = fine | (instant << 16);
        for (unsigned int i = 0; i < 4; ++i) { g_center_before[i] = update[i]; }
        if (fine < 125) {
            if (fine < 40) { update[2] = (update[2] - 1) & 0x3fffffff; fine += 125; }
            update[3] = (fine - 40) | (instant << 16);
            g_center_status = evt_sched_update_acl_param_with_instant(update);
            if (g_center_status == 0) {
                *(uint32_t *)((uint8_t *)env + 144) = update[2];
                *(uint16_t *)((uint8_t *)env + 142) = (uint16_t)update[3];
            }
        } else { g_center_status = -2; }
        for (unsigned int i = 0; i < 4; ++i) { g_center_after[i] = update[i]; }
        g_center_count++;
    }
    if (event == 5) { probe_iob_hw_snapshot(e, g_iob_events[5]); }
    return result;
}

static void probe_irq(unsigned int id, const volatile uint32_t *entry, uint32_t clock)
{
    uint32_t n = g_trace_written;
    g_irq_count[id]++;
    /* Capture the first 64 entries. Never print, allocate, or wait in ISR. */
    if (n < TRACE_COUNT) {
        g_trace[n].id = id;
        g_trace[n].clock = clock;
        g_trace[n].word0 = entry != NULL ? entry[0] : 0;
        g_trace[n].word1 = entry != NULL ? entry[1] : 0;
        g_trace_written = n + 1;
    }
    g_original[id](entry, clock);
}
#define IRQ_WRAPPER(n) static void probe_irq_##n(const volatile uint32_t *p, uint32_t t) \
    { probe_irq(n, p, t); }
IRQ_WRAPPER(0) IRQ_WRAPPER(1) IRQ_WRAPPER(2) IRQ_WRAPPER(3) IRQ_WRAPPER(4)
IRQ_WRAPPER(5) IRQ_WRAPPER(6) IRQ_WRAPPER(7) IRQ_WRAPPER(8) IRQ_WRAPPER(9)
IRQ_WRAPPER(10) IRQ_WRAPPER(11) IRQ_WRAPPER(12) IRQ_WRAPPER(13) IRQ_WRAPPER(14)
IRQ_WRAPPER(15) IRQ_WRAPPER(16) IRQ_WRAPPER(17) IRQ_WRAPPER(18) IRQ_WRAPPER(19)
IRQ_WRAPPER(20) IRQ_WRAPPER(21) IRQ_WRAPPER(22) IRQ_WRAPPER(23) IRQ_WRAPPER(24)
#define IRQ_REF(n) probe_irq_##n
static const probe_irq_cb g_wrapper[IRQ_SLOTS] = {
    IRQ_REF(0), IRQ_REF(1), IRQ_REF(2), IRQ_REF(3), IRQ_REF(4),
    IRQ_REF(5), IRQ_REF(6), IRQ_REF(7), IRQ_REF(8), IRQ_REF(9),
    IRQ_REF(10), IRQ_REF(11), IRQ_REF(12), IRQ_REF(13), IRQ_REF(14),
    IRQ_REF(15), IRQ_REF(16), IRQ_REF(17), IRQ_REF(18), IRQ_REF(19),
    IRQ_REF(20), IRQ_REF(21), IRQ_REF(22), IRQ_REF(23), IRQ_REF(24)
};

static void probe_hook(void)
{
    unsigned int key = osal_irq_lock();
    if (g_hooked == 0) {
        for (unsigned int i = 0; i < IRQ_SLOTS; ++i) {
            g_original[i] = g_gle_isr_process_tbl[i];
            if (g_original[i] != NULL) {
                g_gle_isr_process_tbl[i] = g_wrapper[i];
            }
        }
        g_hooked = 1;
    }
    osal_irq_restore(key);
}

static void probe_status(void)
{
    uint32_t counts[IRQ_SLOTS];
    uint16_t sed[64][3];
    uint32_t count = (uint32_t)g_max_nb_active_link + g_em_comm_sed_count_extra;
    osal_printk("[ISO] ID=%s ready=%u enable_status=0x%x hooked=%u\r\n",
                PROBE_ID, g_enable_done, g_enable_status, g_hooked);
    if (g_enable_done == 0 || g_enable_status != 0) {
        osal_printk("[ISO] SKIP EM: SLE not ready\r\n");
        return;
    }
    osal_printk("[ISO] EM size=%u sed=0x%x count=%u txpd=0x%x rxpd=0x%x\r\n",
        g_em_size, g_em_comm_sed_offset, count, g_em_comm_txpd_desc_offset, g_em_gle_rx_desc_offset);
    osal_printk("[ISO] EEQ normal=0x%x urgent=0x%x IRQ offset=0x%x count=%u\r\n",
        g_em_eeq_normal_offset, g_em_eeq_urgent_offset, g_em_gle_int_queue_offset, g_em_gle_int_queue_cnt);
    if (count > 64 || g_em_size > 65536 || count == 0 ||
        (uint32_t)g_em_comm_sed_offset + count * SED_BYTES > g_em_size) {
        osal_printk("[ISO] FAIL layout bounds; no EM reads\r\n");
        return;
    }
    unsigned int key = osal_irq_lock();
    for (unsigned int i = 0; i < IRQ_SLOTS; ++i) {
        counts[i] = g_irq_count[i];
    }
    /* Short snapshot; hardware can still update EM while CPU IRQs are masked. */
    for (uint32_t i = 0; i < count; ++i) {
        const volatile uint16_t *p = (const volatile uint16_t *)(uintptr_t)
            (EM_BASE + g_em_comm_sed_offset + SED_BYTES * i);
        sed[i][0] = p[0];
        sed[i][1] = p[0x16 / 2];
        sed[i][2] = p[0x5c / 2];
    }
    osal_irq_restore(key);
    for (uint32_t i = 0; i < count; ++i) {
        osal_printk("[ISO] SED id=%u ctrl=0x%04x mode=%u txhead=0x%04x phy=0x%04x\r\n",
                    i, sed[i][0], sed[i][0] & 31u, sed[i][1], sed[i][2]);
    }
    for (unsigned int i = 0; i < IRQ_SLOTS; ++i) {
        if (counts[i] != 0) {
            osal_printk("[ISO] IRQ id=%u count=%u hook_live=%u\r\n",
                        i, counts[i], g_gle_isr_process_tbl[i] == g_wrapper[i]);
        }
    }
    osal_printk("[ISO] PAYLOAD_VALIDATION=SEE_PER_COMMAND_RESULTS PROPRIETARY_SLE_ISO_API=NOT_IMPLEMENTED\r\n");
}

static void probe_dump_trace(void)
{
    for (unsigned int i = 0; i < g_trace_written && i < TRACE_COUNT; ++i) {
        unsigned int key = osal_irq_lock();
        probe_trace t = g_trace[i];
        osal_irq_restore(key);
        osal_printk("[ISO] TRACE %u id=%u clock=%08x words=%08x,%08x\r\n",
                    i, t.id, t.clock, t.word0, t.word1);
    }
}

static void probe_resources(void)
{
    if (g_enable_done == 0 || g_enable_status != 0) {
        osal_printk("[ISO] RESOURCE SKIP: SLE not ready\r\n");
        return;
    }
    /* No FSM registration, SED mode writes, radio programming or payload.
     * Types 9/10 are SOFTWARE allocator kinds observed at IOB/IMG call sites;
     * they must not be confused with SED hardware modes 4/5 and 25/26.
     * Serialize with the single-core controller while changing its ID pool.
     */
    for (uint8_t kind = 9; kind <= 10; ++kind) {
        for (unsigned int round = 0; round < 3; ++round) {
            uint16_t id = 0xffff;
            unsigned int key = osal_irq_lock();
            uint8_t status = em_alloc_head_sed_id(kind, &id);
            if (status == 0) { em_free_sed_id(id); }
            osal_irq_restore(key);
            osal_printk("[ISO] RESOURCE %s round=%u status=0x%x id=0x%x released=%u\r\n",
                kind == 9 ? "IOB" : "IMG/IMB", round, status, id, status == 0);
            if (status != 0) { break; }
        }
    }
    osal_printk("[ISO] RESOURCE END; allocation is not hardware execution or stream support\r\n");
}

static void probe_enable_cb(errcode_t status)
{ g_enable_status = status; g_enable_done = 1; }
static void probe_adv_start_cb(uint32_t id, errcode_t status)
{ (void)id; g_adv_start_status = status; g_adv_start_done = 1; }
static void probe_adv_stop_cb(uint32_t id, errcode_t status)
{ (void)id; g_adv_stop_status = status; g_adv_stop_done = 1; }
static void probe_seek_start_cb(errcode_t status)
{ g_seek_start_status = status; g_seek_start_done = 1; }
static void probe_seek_stop_cb(errcode_t status)
{ g_seek_stop_status = status; g_seek_stop_done = 1; }
static void probe_seek_result_cb(sle_seek_result_info_t *r)
{
    static const uint8_t prefix[] = {0x0b, 12, 'I','S','O','P','R','O','B','E'};
    if (r == NULL || r->data == NULL) { return; }
    unsigned int key = osal_irq_lock();
    uint32_t n = g_seek_count++;
    uint32_t match = r->data_length == 14 && r->data_status == 0;
    for (unsigned int i = 0; match != 0 && i < sizeof(prefix); ++i) {
        if (r->data[i] != prefix[i]) { match = 0; }
    }
    if (match != 0) {
        g_seek_matches++;
        g_peer = r->addr;
        g_peer_valid = 1;
    }
    if (n < 16) {
        g_rx[n].addr = r->addr;
        g_rx[n].length = r->data_length;
        g_rx[n].data_status = r->data_status;
        g_rx[n].rssi = r->rssi;
        g_rx[n].match = match;
        for (unsigned int i = 0; i < sizeof(g_rx[n].data); ++i) {
            g_rx[n].data[i] = i < r->data_length ? r->data[i] : 0;
        }
    }
    osal_irq_restore(key);
}

static uint32_t probe_wait(volatile uint32_t *done)
{
    for (unsigned int i = 0; i < 100; ++i) {
        if (*done != 0) { return 1; }
        osal_msleep(50);
    }
    return 0;
}

static void probe_connection_cb(uint16_t id, const sle_addr_t *addr,
    sle_acb_state_t state, sle_pair_state_t pair, sle_disc_reason_t reason)
{
    (void)pair;
    unsigned int key = osal_irq_lock();
    g_conn_id = id;
    if (addr != NULL) { g_connected_peer = *addr; }
    if (state == SLE_ACB_STATE_CONNECTED) {
        g_connected = 1;
        g_connect_count++;
    } else if (state == SLE_ACB_STATE_DISCONNECTED) {
        g_connected = 0;
        g_disconnect_reason = reason;
        g_disconnect_count++;
    }
    osal_irq_restore(key);
}

static void probe_connection_status(void)
{
    unsigned int key = osal_irq_lock();
    sle_addr_t addr = g_connected_peer;
    uint32_t connected = g_connected, id = g_conn_id, up = g_connect_count;
    uint32_t down = g_disconnect_count, reason = g_disconnect_reason;
    uint32_t capture_count = g_acb_capture_count, cfg[21];
    uint32_t native_id = g_acb_native_id;
    uint32_t role = 0xff, sync_ready = 0, remote_clock = 0, local_clock = 0, fine = 0;
    uint32_t interval = 0, last = 0, now = 0, env_valid = 0;
    if (connected && capture_count != 0) {
        const uint8_t *env = evt_task_comm_env_get(native_id);
        if (env != NULL && (*(const uint32_t *)env >> 16) == 0x2d) {
            env_valid = 1;
            role = env[46];
            sync_ready = env[103];
            interval = *(const uint32_t *)(env + 84);
            remote_clock = *(const uint32_t *)(env + 104);
            local_clock = *(const uint32_t *)(env + 108);
            fine = *(const uint16_t *)(env + 112);
            last = *(const uint32_t *)(env + 124);
            now = dts_gle_read_cur_clock();
            for (unsigned int i = 0; i < 21; ++i) { cfg[i] = g_acb_config[i]; }
            if (role == 0 || (role == 1 && sync_ready && fine < 125)) {
                g_sync_valid = 1;
                g_sync_role = role;
                g_sync_delta = role == 1 ? (remote_clock - local_clock) & 0x3fffffff : 0;
                g_sync_fine = role == 1 ? fine : 0;
                g_sync_time = now;
                g_sync_capture = capture_count;
            }
        }
    }
    osal_irq_restore(key);
    osal_printk("[ISO] LINK connected=%u id=%u up=%u down=%u reason=0x%x peer=%02x:%02x:%02x:%02x:%02x:%02x\r\n",
        connected, id, up, down, reason, addr.addr[0], addr.addr[1], addr.addr[2],
        addr.addr[3], addr.addr[4], addr.addr[5]);
    if (env_valid) {
        osal_printk("[ISO] ACB_SYNC capture=%u native_id=%u role=%u ready=%u interval=%u remote=%08x local=%08x fine=%u last=%08x now=%08x\r\n",
            capture_count, native_id, role, sync_ready, interval, remote_clock, local_clock, fine, last, now);
        for (unsigned int i = 0; i < 21; i += 3) {
            osal_printk("[ISO] ACB_CFG word=%u values=%08x,%08x,%08x\r\n", i, cfg[i], cfg[i+1], cfg[i+2]);
        }
    }
}

static void probe_pair_prepare(void)
{
    uint32_t now = dts_gle_read_cur_clock();
    osal_printk("[ISO] PAIR_PREP valid=%u role=%u capture=%u current_capture=%u connected=%u local_now=%u master_now=%u age=%u delta=%u fine=%u\r\n",
        g_sync_valid, g_sync_role, g_sync_capture, g_acb_capture_count, g_connected,
        now, (now + g_sync_delta) & 0x3fffffff, (now - g_sync_time) & 0x3fffffff,
        g_sync_delta, g_sync_fine);
}

/* Formal receive validation runs only in the adapter worker task. */
static uint32_t g_app_anchor, g_app_role;
static uint32_t g_app_unique, g_app_duplicate, g_app_reorder, g_app_invalid, g_app_last;
static uint8_t g_app_seen[1201];
static uint32_t probe_crc32(const uint8_t *data, uint32_t length)
{
    uint32_t crc = 0xffffffffu;
    for (uint32_t i = 0; i < length; ++i) {
        crc ^= data[i];
        for (uint32_t bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}
static uint32_t probe_read32(const uint8_t *p)
{
    return p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
/* Business v1:12byte header, variable content,4byte CRC32. All lengths
 * include framing. No sender timestamp is subtracted from a peer clock. */
static const uint16_t g_business_lengths[] = {
    16,17,31,32,63,64,127,128,251,252,255,256,257,259,260,511,512,1023,1024,1527,1528,1531,1532
};
static uint32_t probe_app_packets(uint32_t mode)
{
    if (mode == 13) { return 76; }
    if (mode == 10 || mode == 17) { return 1000; }
    if (mode >= 8) { return 240; }
    return mode >= 6 ? 2 * sizeof(g_business_lengths) / sizeof(g_business_lengths[0]) : APP_PACKETS;
}
static uint16_t probe_business_length(uint16_t sequence)
{
    if (g_app_mode == 14) { return 92; }
    if (g_app_mode == 13) { return (sequence - 1) % 19 == 18 ? 96 : 256; }
    if (g_app_mode >= 8) { return 80; }
    return g_business_lengths[(sequence - 1) % (sizeof(g_business_lengths) / sizeof(g_business_lengths[0]))];
}
static void probe_put32(uint8_t *p, uint32_t value)
{
    for (uint32_t i = 0; i < 4; ++i) { p[i] = (uint8_t)(value >> (8 * i)); }
}
static void probe_put16(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value; p[1] = value >> 8;
}
static uint32_t probe_app_delay(uint32_t mode)
{
    if (mode == 17) { return 700; }
    return mode == 6 || mode == 7 ? 400 : (mode == 9 || mode == 15 ? 250 : (mode == 13 ? 100 : 50));
}
static uint32_t probe_app_duration(uint32_t mode)
{
    if (mode == 17) { return 740000; } /* Real16bit event counter wrap at655.36s. */
    return probe_app_packets(mode) * (mode == 6 || mode == 7 ? 500u : (mode == 9 ? 100u : (mode == 15 ? 120u : 80u))) + 1500u;
}
#define FRAGMENT_RECORD_BYTES 4096u
#define FRAGMENT_CHUNK_BYTES 224u
#define FRAGMENT_COUNT 19u
#define FRAGMENT_TIMEOUT_TICKS 24000u /* 3seconds, from first fragment */
typedef struct {
    volatile uint32_t before;
    uint8_t data[FRAGMENT_RECORD_BYTES];
    volatile uint32_t after;
    uint32_t started, bytes;
    uint16_t record;
    uint32_t bitmap;
    uint8_t active;
} probe_reassembly;
static probe_reassembly g_reassembly[2];
static uint32_t g_frag_allocated, g_frag_freed, g_frag_completed, g_frag_timeout, g_frag_stop;
static uint32_t g_frag_full, g_frag_duplicate, g_frag_invalid, g_frag_guards;
static uint8_t probe_record_byte(uint32_t record, uint32_t role, uint32_t offset)
{
    return (uint8_t)((offset * 37u) ^ (offset >> 3) ^ (record * 19u) ^ (role * 0x55u));
}
static uint32_t probe_record_crc(uint32_t record, uint32_t role)
{
    uint32_t crc = 0xffffffffu;
    for (uint32_t i = 0; i < FRAGMENT_RECORD_BYTES; ++i) {
        crc ^= probe_record_byte(record, role, i);
        for (uint32_t bit = 0; bit < 8; ++bit) { crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u))); }
    }
    return ~crc;
}
static void probe_fragment_release(probe_reassembly *slot, uint32_t reason)
{
    if (slot->before != 0x63b17a5u || slot->after != 0xc0feba5eu) { g_frag_guards++; }
    osal_printk("[ISO] BIZ_FRAGMENT_RELEASE record=%u reason=%u bytes=%u bitmap=%u irq=%u\r\n",
        slot->record, reason, slot->bytes, slot->bitmap, osal_in_interrupt());
    slot->active = 0; g_frag_freed++;
    if (reason == 1) { g_frag_timeout++; }
    if (reason == 2) { g_frag_stop++; }
}
static void probe_fragment_poll(void *context)
{
    (void)context;
    if (g_app_mode != 13) { return; }
    uint32_t now = dts_gle_read_cur_clock();
    for (uint32_t i = 0; i < 2; ++i) {
        probe_reassembly *slot = &g_reassembly[i];
        if (slot->active && ((now - slot->started) & 0x3fffffff) >= FRAGMENT_TIMEOUT_TICKS) {
            probe_fragment_release(slot, 1);
        }
    }
}
static void probe_fragment_reset(void)
{
    /* Only after adapter reset_stats proves there are no old callbacks. */
    for (uint32_t i = 0; i < 2; ++i) { g_reassembly[i].active = 0; }
    g_frag_allocated = g_frag_freed = g_frag_completed = g_frag_timeout = g_frag_stop = 0;
    g_frag_full = g_frag_duplicate = g_frag_invalid = g_frag_guards = 0;
}
static void probe_fragment_receive(const uint8_t *p, uint32_t length)
{
    probe_fragment_poll(NULL);
    if (length < 32) { g_frag_invalid++; return; }
    uint16_t record = p[12] | ((uint16_t)p[13] << 8);
    uint32_t index = p[14], count = p[15];
    uint32_t total = p[16] | ((uint32_t)p[17] << 8);
    uint32_t offset = p[18] | ((uint32_t)p[19] << 8);
    uint32_t chunk = p[20] | ((uint32_t)p[21] << 8);
    if (count != FRAGMENT_COUNT || index >= count || total != FRAGMENT_RECORD_BYTES ||
        offset != index * FRAGMENT_CHUNK_BYTES || offset + chunk > total || chunk != length - 32 ||
        chunk != (index == FRAGMENT_COUNT - 1 ? 64u : FRAGMENT_CHUNK_BYTES) || p[22] || p[23]) { g_frag_invalid++; return; }
    probe_reassembly *slot = NULL, *free_slot = NULL;
    for (uint32_t i = 0; i < 2; ++i) {
        if (g_reassembly[i].active && g_reassembly[i].record == record) { slot = &g_reassembly[i]; }
        if (!g_reassembly[i].active) { free_slot = &g_reassembly[i]; }
    }
    if (!slot) {
        if (!free_slot) { g_frag_full++; return; }
        slot = free_slot; slot->active = 1; slot->record = record;
        slot->bitmap = 0; slot->bytes = 0; slot->started = dts_gle_read_cur_clock();
        slot->before = 0x63b17a5u; slot->after = 0xc0feba5eu; g_frag_allocated++;
    }
    if (slot->bitmap & (1u << index)) { g_frag_duplicate++; return; }
    for (uint32_t i = 0; i < chunk; ++i) { slot->data[offset + i] = p[28 + i]; }
    slot->bitmap |= 1u << index; slot->bytes += chunk;
    if (slot->bitmap == (1u << FRAGMENT_COUNT) - 1u) {
        uint32_t crc = probe_crc32(slot->data, FRAGMENT_RECORD_BYTES);
        uint32_t valid = slot->bytes == FRAGMENT_RECORD_BYTES && crc == probe_read32(p + 24);
        for (uint32_t i = 0; valid && i < FRAGMENT_RECORD_BYTES; ++i) {
            if (slot->data[i] != probe_record_byte(record, 1 - g_app_role, i)) { valid = 0; }
        }
        /* Final record delivery remains in the same application worker task. */
        osal_printk("[ISO] BIZ_RECORD record=%u length=%u crc=%08x valid=%u irq=%u\r\n",
            record, slot->bytes, crc, valid, osal_in_interrupt());
        if (valid) { g_frag_completed++; } else { g_frag_invalid++; }
        probe_fragment_release(slot, 0);
    }
}
static void probe_fragment_finish(void)
{
    /* Called only after successful native stop and adapter drain. */
    for (uint32_t i = 0; i < 2; ++i) { if (g_reassembly[i].active) { probe_fragment_release(&g_reassembly[i], 2); } }
    osal_printk("[ISO] BIZ_REASSEMBLY allocated=%u freed=%u active=%u completed=%u timeout=%u stop=%u full=%u duplicate=%u invalid=%u guards=%u\r\n",
        g_frag_allocated, g_frag_freed, g_reassembly[0].active + g_reassembly[1].active,
        g_frag_completed, g_frag_timeout, g_frag_stop, g_frag_full, g_frag_duplicate, g_frag_invalid, g_frag_guards);
}

static uint32_t g_rtt_sent_clock[1201], g_rtt_peer_clock;
static uint8_t g_rtt_sent[1201], g_rtt_acked[1201];
static uint16_t g_rtt_peer_seq;
static uint32_t g_rtt_samples, g_rtt_bad;
static void probe_rtt_reset(void)
{
    for (uint32_t i = 0; i < 1201; ++i) { g_rtt_sent[i] = g_rtt_acked[i] = 0; }
    g_rtt_peer_seq = 0; g_rtt_peer_clock = 0; g_rtt_samples = g_rtt_bad = 0;
}
static void probe_rtt_receive(const uint8_t *p, uint32_t sequence, uint32_t clock)
{
    uint32_t ack = p[80] | ((uint32_t)p[81] << 8);
    uint32_t echoed = probe_read32(p + 84);
    if (sequence > g_rtt_peer_seq) { g_rtt_peer_seq = sequence; g_rtt_peer_clock = probe_read32(p + 76); }
    if (!ack) { return; }
    uint32_t valid = ack <= probe_app_packets(g_app_mode) && g_rtt_sent[ack] && g_rtt_sent_clock[ack] == echoed;
    if (!valid) { g_rtt_bad++; }
    else if (g_rtt_acked[ack]) { return; }
    else { g_rtt_acked[ack] = 1; g_rtt_samples++; }
    osal_printk("[ISO] BIZ_RTT sequence=%u ack=%u sent_clock=%u now=%u rtt_us=%u valid=%u irq=%u\r\n",
        sequence, ack, echoed, clock, ((clock - echoed) & 0x3fffffff) * 125u, valid, osal_in_interrupt());
}
static void probe_business_build(uint8_t *p, uint16_t length, uint32_t role, uint32_t session, uint16_t seq, uint32_t transmit)
{
    p[0] = 'I'; p[1] = 'B'; p[2] = 1; p[3] = (uint8_t)role;
    p[4] = (uint8_t)seq; p[5] = seq >> 8;
    p[6] = (uint8_t)length; p[7] = length >> 8;
    probe_put32(p + 8, session);
    uint32_t random = 0x063b17a5u ^ seq ^ (role << 24);
    for (uint32_t i = 12; i < length - 4u; ++i) {
        random ^= random << 13; random ^= random >> 17; random ^= random << 5;
        p[i] = seq & 1 ? (uint8_t)((i - 12) ^ seq ^ (role * 0x55)) : (uint8_t)(random >> 24);
    }
    if (g_app_mode >= 8 && g_app_mode != 13) {
        p[2] = 2;
        for (uint32_t j = 0; j < 4; ++j) {
            uint32_t index = (seq - 1u) * 4 + j;
            uint8_t *sample = p + 12 + j * 16;
            probe_put32(sample, index * 10000u);
            probe_put16(sample + 4, index);
            probe_put16(sample + 6, 1950 + index % 101);
            probe_put16(sample + 8, (int32_t)(index % 201) - 100);
            probe_put16(sample + 10, (int32_t)((index * 3) % 201) - 100);
            probe_put16(sample + 12, 995 + index % 11);
            probe_put16(sample + 14, 4500 + index % 401);
        }
    }
    if (g_app_mode == 13) {
        uint32_t record = (seq - 1) / FRAGMENT_COUNT + 1, index = (seq - 1) % FRAGMENT_COUNT;
        uint32_t offset = index * FRAGMENT_CHUNK_BYTES, chunk = length - 32;
        p[2] = 3; probe_put16(p + 12, record); p[14] = index; p[15] = FRAGMENT_COUNT;
        probe_put16(p + 16, FRAGMENT_RECORD_BYTES); probe_put16(p + 18, offset);
        probe_put16(p + 20, chunk); probe_put16(p + 22, 0);
        probe_put32(p + 24, probe_record_crc(record, role));
        for (uint32_t i = 0; i < chunk; ++i) { p[28 + i] = probe_record_byte(record, role, offset + i); }
    }
    if (g_app_mode == 14) {
        p[2] = 4;
        uint32_t clock = transmit ? dts_gle_read_cur_clock() : 0;
        probe_put32(p + 76, clock);
        probe_put16(p + 80, transmit ? g_rtt_peer_seq : 0); probe_put16(p + 82, 0);
        probe_put32(p + 84, transmit ? g_rtt_peer_clock : 0);
        if (transmit) { g_rtt_sent_clock[seq] = clock; }
    }
    probe_put32(p + length - 4, probe_crc32(p, length - 4));
}
static uint32_t probe_business_capacity(uint16_t handle)
{
    uint32_t size = g_em_gle_tx_buff_data_size;
    uint32_t mic = encrypt_is_tx_mic_en(handle) ? 4 : 0;
    if (size <= mic || g_em_comm_rx_buff_size <= mic) { return 0; }
    size -= mic;
    if (size > g_em_comm_rx_buff_size - mic) { size = g_em_comm_rx_buff_size - mic; }
    if (size > dm_gle_hci_get_max_tx_octets()) { size = dm_gle_hci_get_max_tx_octets(); }
    if (size > 2047 - mic) { size = 2047 - mic; }
    if (size > WS63_IOB_RX_MAX_PAYLOAD) { size = WS63_IOB_RX_MAX_PAYLOAD; }
    return size;
}
static void probe_business_receive(const ws63_iob_rx_message *message)
{
    const uint8_t *p = message->payload;
    uint32_t clock = dts_gle_read_cur_clock();
    uint32_t length = message->length;
    uint32_t seq = length >= 6 ? p[4] | ((uint32_t)p[5] << 8) : 0;
    if (g_app_mode == 12 && seq <= 20) { osal_msleep(400); }
    uint32_t valid = length >= 16 && length <= WS63_IOB_RX_MAX_PAYLOAD && seq >= 1 && seq <= probe_app_packets(g_app_mode);
    uint32_t crc_ok = valid && probe_crc32(p, length - 4) == probe_read32(p + length - 4);
    uint8_t expected[WS63_IOB_RX_MAX_PAYLOAD];
    if (valid) {
        valid = length == probe_business_length(seq);
        if (valid) {
            probe_business_build(expected, length, 1 - g_app_role, g_app_anchor, seq, 0);
            if (g_app_mode == 14) {
                /* Dynamic echo metadata is checked against our own saved TX
                 * clock below and independently against both callback logs. */
                for (uint32_t i = 76; i < 88; ++i) { expected[i] = p[i]; }
                expected[82] = expected[83] = 0;
                probe_put32(expected + 88, probe_crc32(expected, 88));
            }
            for (uint32_t i = 0; i < length; ++i) { if (p[i] != expected[i]) { valid = 0; break; } }
        }
    }
    uint32_t fresh = valid && !g_app_seen[seq];
    if (!valid) { g_app_invalid++; }
    else if (g_app_seen[seq]) { g_app_duplicate++; }
    else {
        g_app_seen[seq] = 1; g_app_unique++;
        if (seq < g_app_last) { g_app_reorder++; }
        if (seq > g_app_last) { g_app_last = seq; }
    }
    if (valid && g_app_mode == 14) { probe_rtt_receive(p, seq, clock); }
    if (valid && g_app_mode == 13) {
        if (fresh) { probe_fragment_receive(p, length); } else { g_frag_duplicate++; }
    }
    int32_t delivery_us = ((int32_t)((clock - message->coarse) << 2) >> 2) * 125 - message->fine;
    osal_printk("[ISO] BIZ_RX generation=%u length=%u sequence=%u valid=%u crc_ok=%u irq=%u coarse=%u fine=%u callback_clock=%u delivery_us=%d event_counter=%u\r\n",
        message->generation, length, seq, valid, crc_ok, osal_in_interrupt(), message->coarse, message->fine, clock, delivery_us, message->event_counter);
    /* Full bytes originate only from this formal callback. Independent host
     * checker reconstructs the packet; no diagnostic EM snapshots are used. */
    static const char hex[] = "0123456789abcdef";
    for (uint32_t offset = 0; offset < length; offset += 128) {
        char line[257];
        uint32_t count = length - offset; if (count > 128) { count = 128; }
        for (uint32_t i = 0; i < count; ++i) { line[2*i] = hex[p[offset+i] >> 4]; line[2*i+1] = hex[p[offset+i] & 15]; }
        line[2*count] = 0;
        osal_printk("[ISO] BIZ_DATA sequence=%u offset=%u hex=%s\r\n", seq, offset, line);
    }
}

static void probe_app_receive(const ws63_iob_rx_message *message, void *context)
{
    (void)context;
    if (g_app_mode >= 6) { probe_business_receive(message); return; }
    const uint8_t *p = message->payload;
    uint32_t seq = p[5];
    if (g_app_mode == 5 && seq <= 20) { osal_msleep(400); } /* deliberate task backpressure */
    uint32_t valid = message->length == 16 && p[0] == 'I' && p[1] == 'O' && p[2] == 'B' &&
        p[3] == 'A' && p[4] == 1 - g_app_role && p[6] == 1 && p[7] == 0 &&
        probe_read32(p + 8) == g_app_anchor && seq >= 1 && seq <= APP_PACKETS &&
        probe_crc32(p, 12) == probe_read32(p + 12);
    if (!valid) { g_app_invalid++; }
    else if (g_app_seen[seq]) { g_app_duplicate++; }
    else {
        g_app_seen[seq] = 1; g_app_unique++;
        if (seq < g_app_last) { g_app_reorder++; }
        if (seq > g_app_last) { g_app_last = seq; }
    }
    osal_printk("[ISO] APP_RX generation=%u length=%u sequence=%u valid=%u irq=%u coarse=%u fine=%u crc=%08x session=%u role=%u\r\n",
        message->generation, message->length, seq, valid, osal_in_interrupt(), message->coarse,
        message->fine, probe_read32(p + 12), probe_read32(p + 8), p[4]);
}

/* Only this gate may allocate/copy a data frame. Rejection has no ownership
 * side effects; native send owns both node and buffer after acceptance. */
static int probe_queue_frame(uint16_t id, const uint8_t *payload, uint32_t length)
{
    if (length < 16 || length > probe_business_capacity(id)) { return -5; }
    if (!payload) { return -6; }
    uint8_t *node = dts_malloc(32);
    if (!node) { return -1; }
    void *buffer = em_alloc_gle_pri_tx_buff();
    if (!buffer) { dts_free(node); return -2; }
    uint32_t offset = *(const uint16_t *)((const uint8_t *)buffer + 4);
    if (offset + length > g_em_size) {
        em_free_gle_pri_tx_buff(buffer); dts_free(node); return -3;
    }
    for (uint32_t i = 0; i < 32; ++i) { node[i] = 0; }
    volatile uint8_t *data = (volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
    for (uint32_t i = 0; i < length; ++i) { data[i] = payload[i]; }
    *(uint16_t *)(node + 12) = id;
    *(uint16_t *)(node + 22) = length;
    *(void **)(node + 28) = buffer;
    return evt_task_gle_iob_send_iob_data(node);
}
static int probe_queue_payload(uint16_t id, uint32_t role, uint32_t anchor, uint16_t sequence)
{
    /* Missing fragments are intentional, separately reported from RF loss:
     * record2 loses middle fragment; record4 is stopped before completion. */
    if (g_app_mode == 13 && (sequence == 29 || (sequence >= 58 && sequence != 74))) { return 2; }
    uint32_t length = g_app_mode >= 6 ? probe_business_length(sequence) : 16;
    if (length > probe_business_capacity(id)) { return -5; }
    struct { volatile uint32_t before; uint8_t bytes[WS63_IOB_RX_MAX_PAYLOAD]; volatile uint32_t after; } guarded;
    guarded.before = 0x63b17a5u; guarded.after = 0xc0feba5eu;
    uint8_t *payload = guarded.bytes;
    for (uint32_t i = 0; i < sizeof(guarded.bytes); ++i) { payload[i] = 0xa7; }
    const uint8_t base[16] = {'I','O','B','P', (uint8_t)role, 0xa5, 0x5a, (uint8_t)sequence,
        (uint8_t)anchor, (uint8_t)(anchor >> 8), (uint8_t)(anchor >> 16), (uint8_t)(anchor >> 24),
        0x10,0x20,0x30,0x40};
    for (uint32_t i = 0; i < 16; ++i) { payload[i] = base[i]; }
    if (g_app_mode >= 6) { probe_business_build(payload, length, role, anchor, sequence, 1); }
    else if (g_app_mode) {
        payload[3] = 'A'; payload[5] = (uint8_t)sequence; payload[6] = 1; payload[7] = 0;
        probe_put32(payload + 12, probe_crc32(payload, 12));
    }
    if (guarded.before != 0x63b17a5u || guarded.after != 0xc0feba5eu) { return -7; }
    for (uint32_t i = length; i < sizeof(guarded.bytes); ++i) { if (payload[i] != 0xa7) { return -7; } }
    int result = probe_queue_frame(id, payload, length);
    if (g_app_mode == 14 && result == 1) {
        g_rtt_sent[sequence] = 1;
        osal_printk("[ISO] BIZ_TX_STAMP sequence=%u clock=%u queued=1\r\n", sequence, g_rtt_sent_clock[sequence]);
    }
    return result;
}

static int probe_imb_queue_payload(uint16_t id, uint32_t role, uint32_t anchor, uint8_t sequence)
{
    /* Native input queue node: handle+12, payload length+22, EM buffer node+28.
     * send_imb_data transfers ownership; prog_hci_data frees this32byte node,
     * and tx_node_free or teardown releases the EM buffer. */
    uint8_t *node = dts_malloc(32);
    if (node == NULL) { return -1; }
    void *buffer = em_alloc_gle_pri_tx_buff();
    if (buffer == NULL) { dts_free(node); return -2; }
    uint32_t offset = *(const uint16_t *)((const uint8_t *)buffer + 4);
    if (offset < 2 || g_em_gle_tx_buff_data_size < 16 || offset + 16 > g_em_size) {
        em_free_gle_pri_tx_buff(buffer); dts_free(node); return -3;
    }
    for (unsigned int i = 0; i < 32; ++i) { node[i] = 0; }
    volatile uint8_t *data = (volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
    const uint8_t payload[16] = {'I','M','B','P', (uint8_t)role, 0xa5, 0x5a, sequence,
        (uint8_t)anchor, (uint8_t)(anchor >> 8), (uint8_t)(anchor >> 16), (uint8_t)(anchor >> 24),
        0x10,0x20,0x30,0x40};
    for (unsigned int i = 0; i < 16; ++i) { data[i] = payload[i]; }
    *(uint16_t *)(node + 12) = id;
    *(uint16_t *)(node + 22) = 16;
    *(void **)(node + 28) = buffer;
    return evt_task_gle_imb_send_imb_data(node);
}

static void probe_heap_snapshot(uint32_t stage)
{
    LOS_MEM_POOL_STATUS heap = {0};
    uint32_t status = LOS_MemInfoGet(m_aucSysMem0, &heap);
    osal_printk("[ISO] APP_HEAP stage=%u status=%u used=%u free=%u used_nodes=%u free_nodes=%u\r\n",
        stage, status, heap.uwTotalUsedSize, heap.uwTotalFreeSize, heap.uwUsedNodeNum, heap.uwFreeNodeNum);
}

static void probe_iob_candidate(uint32_t paired, uint32_t stream, uint32_t wide, uint32_t center, uint32_t app)
{
    if (g_enable_done == 0 || g_enable_status != 0 || g_connected != 0 ||
        (!paired && g_peer_valid == 0) || g_iob_needs_reset != 0) {
        osal_printk("[ISO] IOB_CANDIDATE SKIP ready=%u connected=%u peer=%u reset=%u\r\n",
            g_enable_done, g_connected, g_peer_valid, g_iob_needs_reset);
        return;
    }
    /* Experimental native-IOB lifecycle only, not a recovered standard IOB link.
     * The first 60 bytes are the shared copied prefix observed at native ACB
     * creation (acb-abi-r4-force/g-create-config.bin). Field transfers and the
     * distinct IOB extension are verified against lm_gle_iob_start. Remaining
     * semantic assumptions make this a CANDIDATE, not a validated ISO config.
     * Paired mode queues a diagnostic payload; actual reception must be measured.
     */
    static const uint8_t prefix[60] = {
        0x30,0x33,0x38,0x00,0xa5,0x34,0x00,0x50,0x00,0x50,0x00,0x7d,0x00,0x00,0x00,0x01,
        0x02,0x63,0x00,0x00,0x00,0x02,0x08,0x00,0x00,0x20,0x7a,0x26,0x90,0x7a,0x26,0x90,
        0x00,0xff,0xff,0x3f,0x14,0x28,0x3c,0x70,0x00,0x4c,0x3c,0x70,0x00,0x4c,0x00,0x00,
        0xf4,0x01,0xfe,0xff,0xbf,0xff,0xff,0xff,0xff,0xff,0xff,0x3f
    };
    uint32_t parameters[20] = {0};
    uint8_t *p = (uint8_t *)parameters;
    for (unsigned int i = 0; i < sizeof(prefix); ++i) { p[i] = prefix[i]; }
    if (paired) {
        if (!g_sync_valid || g_sync_capture != g_acb_capture_count) {
            osal_printk("[ISO] PAIR SKIP no matching clock capture\r\n"); return;
        }
        for (unsigned int i = 0; i < 15; ++i) { parameters[i] = g_acb_config[i]; }
    }
    p[4] = 0; p[5] = 0; p[6] = 0; /* zero extra anchor delay */
    sle_addr_t peer = paired ? g_connected_peer : g_peer;
    p[61] = peer.type;
    for (unsigned int i = 0; i < 6; ++i) { p[62 + i] = peer.addr[i]; }
    /* ROM latches and reads 0x49001500. 0x490014fc is the fine scheduler
     * target, not the current clock (the r5 candidate used it incorrectly). */
    uint32_t now = dts_gle_read_cur_clock();
    uint32_t anchor = (now + 800) & 0x3fffffff; /* 100 ms ahead, 125 us coarse ticks */
    uint32_t role = paired ? g_sync_role : 0;
    uint32_t master_anchor = paired ? g_pair_anchor : anchor;
    if (paired) {
        anchor = (master_anchor - g_sync_delta) & 0x3fffffff;
        /* Controlled acquisition candidate: center the initial1000us RX window
         * around the predicted packet time. SED0x8008 means8*125us; subtract
         * half-window only on T. Native ACB predicts center by adding half its
         * window, and native IMB subtracts half-window for first scheduling.
         * This adaptation passed r12 single-packet exchange; subsequent timing
         * remains owned by native connection_established. */
        if (role == 1) { anchor = (anchor - 4) & 0x3fffffff; }
        uint32_t lead = (anchor - now) & 0x3fffffff;
        if (((now - g_sync_time) & 0x3fffffff) > 80000 || lead < 800 || lead > 24000) {
            osal_printk("[ISO] PAIR SKIP stale clock or invalid lead=%u\r\n", lead); return;
        }
        *(uint16_t *)(p + 72) = g_sync_fine;
        osal_printk("[ISO] PAIR role=%u master_anchor=%u local_anchor=%u fine=%u capture=%u age=%u payload_candidate=1 rx_advance_us=%u\r\n",
            role, master_anchor, anchor, g_sync_fine, g_sync_capture, (now-g_sync_time)&0x3fffffff, role == 1 ? 500 : 0);
    }
    parameters[0] = master_anchor;
    parameters[17] = anchor; /* IOB p+68 coarse; ACB uses p+72 instead. */
    uint16_t id = 0xffff;
    unsigned int key = osal_irq_lock();
    uint32_t buffers_before = list_size(hw_em_get_gle_tx_buff_free_list());
    uint32_t descriptors_before = list_size(hw_em_tx_desc_get_txpd_free_list());
    for (unsigned int i = 0; i < IRQ_SLOTS; ++i) { g_irq_count[i] = 0; }
    g_trace_written = 0;
    osal_irq_restore(key);
    osal_printk("[ISO] IOB_CANDIDATE BEGIN clock=0x%x anchor=0x%x interval=80 paired=%u\r\n", now, anchor, paired);
    /* Do not interleave controller thread work during native construction.
     * The scheduled anchor is in the future; interrupts remain enabled. */
    if (app) { probe_heap_snapshot(0); }
    g_app_mode = app; g_app_role = role; g_app_anchor = master_anchor;
    if (app) {
        if (ws63_iob_rx_reset_stats() != 0) { g_iob_needs_reset = 1; return; }
        if (ws63_iob_rx_set_idle_callback(app == 13 ? probe_fragment_poll : NULL) != 0) { g_iob_needs_reset = 1; return; }
        if (app == 13) { probe_fragment_reset(); }
        if (app == 14) { probe_rtt_reset(); }
        g_app_unique = g_app_duplicate = g_app_reorder = g_app_invalid = g_app_last = 0;
        for (uint32_t i = 0; i < sizeof(g_app_seen); ++i) { g_app_seen[i] = 0; }
    }
    int app_attach = -1;
    osal_kthread_lock();
    g_center_enabled = center; g_center_count = 0; g_center_status = -1;
    int status = role == 0 ? lm_gle_iob_start_master(&id, parameters) : lm_gle_iob_start_slave(&id, parameters);
    if (status == 0) {
        key = osal_irq_lock();
        uint8_t *created = (uint8_t *)evt_task_comm_env_get(id);
        if (created != NULL && created[6] == 0x83 && em_get_sed_type(id) == 9) {
            for (unsigned int i = 0; i < 11; ++i) { g_iob_events[i] = 0; }
            g_iob_rx_written = 0;
            g_good_written = 0; g_good_empty = 0; g_good_payloads = 0;
            g_rx_empty = 0; g_rx_invalid_count = 0; g_anomaly_written = 0; g_hw_written = 0;
            /* Controlled comparison only: prevent native first-RX transition,
             * retaining the1000us window and ACB-derived fixed periodic anchor.
             * This is not drift tracking or a production synchronization fix. */
            if (wide && role == 1) { created[118] = 1; }
            probe_iob_hw_snapshot(created, 0);
            for (unsigned int i = 0; i < 3; ++i) { g_rx_sample_counts[i] = 0; }
            if (app) {
                app_attach = ws63_iob_rx_attach(id);
                if (app >= 2 && app != 7 && role == 1 && app_attach == 0) { app_attach = ws63_iob_rx_enable_tracking(id, app >= 3 ? 500 : 1000); }
            }
            g_iob_original = *(probe_event_cb *)(created + 8);
            *(probe_event_cb *)(created + 8) = probe_iob_event;
        }
        osal_irq_restore(key);
    }
    if (app >= 6 && status == 0) {
        osal_printk("[ISO] BIZ_CAP tx=%u rx=%u hci=%u mic=%u adapter=%u effective=%u\r\n",
            g_em_gle_tx_buff_data_size, g_em_comm_rx_buff_size, dm_gle_hci_get_max_tx_octets(),
            encrypt_is_tx_mic_en(id), WS63_IOB_RX_MAX_PAYLOAD, probe_business_capacity(id));
    }
    if (app >= 6 && status == 0) {
        const uint32_t rejected[] = {0, 15, probe_business_capacity(id) + 1, 2048};
        for (uint32_t i = 0; i < 4; ++i) {
            uint32_t before = list_size(hw_em_get_gle_tx_buff_free_list());
            int rc = probe_queue_frame(id, NULL, rejected[i]);
            uint32_t after = list_size(hw_em_get_gle_tx_buff_free_list());
            osal_printk("[ISO] BIZ_REJECT length=%u result=%d buffers_before=%u after=%u\r\n", rejected[i], rc, before, after);
            if (rc != -5 || before != after) { g_iob_needs_reset = 1; }
        }
    }
    int queued = (status == 0 && paired && app != 13) ? probe_queue_payload(id, role, master_anchor, 1) : 0;
    osal_kthread_unlock();
    osal_printk("[ISO] IOB_CANDIDATE start=%d id=%u\r\n", status, id);
    osal_printk("[ISO] IOB_ACQUISITION wide_fixed=%u role=%u\r\n", wide, role);
    osal_printk("[ISO] IOB_TX queued=%d length=%u role=%u anchor=%u\r\n", queued, paired ? 16 : 0, role, master_anchor);
    if (status != 0) { return; }
    if (app) { osal_printk("[ISO] APP_CONFIG packets=%u delay_ms=%u mode=%u\r\n", probe_app_packets(app), probe_app_delay(app), app); }
    if (app) { osal_printk("[ISO] APP_ATTACH status=%d diagnostics_payload_disabled=1\r\n", app_attach); }
    if (stream) {
        /* Keep native scheduling/synchronization unchanged after acquisition.
         * Only this task enqueues; the ISR consumes/frees native nodes. */
        osal_msleep((((anchor - now) & 0x3fffffff) + 7) / 8 + 500);
        if (app == 13) {
            osal_kthread_lock();
            int first = probe_queue_payload(id, role, master_anchor, 1);
            osal_kthread_unlock();
            osal_printk("[ISO] BIZ_FRAG_CONFIG chunk=224 count=19 record=4096 frames=76 timeout_ms=3000 warmup_ms=500 stop_tail_only=1\r\n");
            osal_printk("[ISO] IOB_STREAM_TX sequence=1 queued=%d clock=%u\r\n", first, dts_gle_read_cur_clock());
            if (first != 1) { g_iob_needs_reset = 1; }
            osal_msleep(100);
        }
        for (uint16_t sequence = 2; sequence <= (app ? probe_app_packets(app) : 16); ++sequence) {
            if ((((app == 4 || app == 11) && sequence == 80) || (app == 16 && sequence == 120)) && role == 1) {
                int injected = ws63_iob_rx_inject_phase_loss(id);
                osal_printk("[ISO] APP_INJECT phase_us=1500 status=%d sequence=%u clock=%u\r\n", injected, sequence, dts_gle_read_cur_clock());
            }
            if (app == 17 && role == 1 && sequence == 960) {
                ws63_iob_sync_stats sample = {0};
                ws63_iob_rx_get_sync(id, &sample);
                int injected = sample.event_counter_wraps ? ws63_iob_rx_inject_phase_loss(id) : -4;
                osal_printk("[ISO] APP_INJECT phase_us=1500 status=%d sequence=%u clock=%u\r\n", injected, sequence, dts_gle_read_cur_clock());
                osal_printk("[ISO] APP_WRAP_FAULT sequence=%u wraps=%u events=%u status=%d\r\n",
                    sequence, sample.event_counter_wraps, sample.scheduled_events, injected);
            }
            if (app == 17 && sequence % 100 == 0) { probe_heap_snapshot(100 + sequence / 100); }
            if (app == 16 && role == 1 && sequence == 80) {
                int injected = ws63_iob_rx_inject_stale_timestamp(id);
                osal_printk("[ISO] APP_STALE_ARM delta_us=-160000 status=%d sequence=%u clock=%u\r\n", injected, sequence, dts_gle_read_cur_clock());
            }
            if (app >= 2 && role == 1 && sequence % 8 == 0) {
                ws63_iob_sync_stats sample = {0};
                ws63_iob_rx_get_sync(id, &sample);
                osal_printk("[ISO] APP_SYNC_SAMPLE sequence=%u state=%u window=%u observations=%u updates=%u losses=%u reacquired=%u drift_ppm=%d counter=%u\r\n",
                    sequence, sample.state, sample.window_us, sample.observations, sample.updates,
                    sample.losses, sample.reacquired, sample.drift_ppm, sample.last_counter);
            }
            osal_kthread_lock();
            uint8_t *active = evt_task_comm_env_get(id);
            int sent = -4;
            if (active != NULL && active[6] == 0x83 && em_get_sed_type(id) == 9) {
                sent = probe_queue_payload(id, role, master_anchor, sequence);
            }
            osal_kthread_unlock();
            osal_printk("[ISO] IOB_STREAM_TX sequence=%u queued=%d clock=%u\r\n",
                sequence, sent, dts_gle_read_cur_clock());
            if (sent != 1 && !(app == 13 && sent == 2)) { g_iob_needs_reset = 1; break; }
            if (app == 15 && sequence % 4 != 0) { osal_msleep(10); }
            else if (app != 9 || sequence % 4 == 0) { osal_msleep(app ? probe_app_delay(app) : 500); }
        }
        if (app == 13) {
            osal_msleep(400);
            osal_printk("[ISO] BIZ_FRAGMENT_END elapsed_ticks=%u stopped_partial_record=4\r\n", (dts_gle_read_cur_clock() - anchor) & 0x3fffffff);
        } else if (app) {
            /* A shared absolute end avoids treating the faster logger's normal
             * shutdown as a peer synchronization failure on the other board. */
            uint32_t finish = (anchor + (probe_app_duration(app)) * 8u) & 0x3fffffff;
            for (;;) {
                int32_t remaining = (int32_t)((finish - dts_gle_read_cur_clock()) << 2) >> 2;
                if (remaining <= 0) { break; }
                osal_msleep(20);
            }
            osal_printk("[ISO] APP_SHARED_END local_deadline=%u local_now=%u duration_ms=%u\r\n",
                finish, dts_gle_read_cur_clock(), probe_app_duration(app));
        } else { osal_msleep(700); }
    } else {
        osal_msleep(paired ? (((anchor - now) & 0x3fffffff) + 7) / 8 + 1200 : 1200);
    }
    key = osal_irq_lock();
    const uint8_t *env = (const uint8_t *)evt_task_comm_env_get(id);
    uint32_t type = em_get_sed_type(id);
    uint32_t event_kind = env != NULL ? env[6] : 0;
    uint32_t flags = env != NULL ? env[7] : 0;
    uint32_t good = env != NULL ? *(const uint16_t *)(env + 172) : 0;
    uint32_t syncerr = env != NULL ? *(const uint16_t *)(env + 174) : 0;
    uint32_t othererr = env != NULL ? *(const uint16_t *)(env + 176) : 0;
    osal_irq_restore(key);
    osal_printk("[ISO] IOB_CANDIDATE live kind=%u event=0x%x flags=0x%x env=%p\r\n",
        type, event_kind, flags, env);
    osal_printk("[ISO] IOB_NATIVE_RX noerr=%u syncerr=%u othererr=%u\r\n", good, syncerr, othererr);
    if (env != NULL) {
        osal_printk("[ISO] IOB_SYNC role=%u ready=%u offset=%u fine=%u window=%u window_max=%u captured=%u captured_fine=%u captured_counter=%u\r\n",
            env[42], env[138], *(const uint32_t *)(env+84), *(const uint16_t *)(env+72),
            *(const uint32_t *)(env+88), *(const uint32_t *)(env+92),
            *(const uint32_t *)(env+128), *(const uint16_t *)(env+132), *(const uint16_t *)(env+136));
    }
    probe_status();
    if (env == NULL || type != 9) {
        g_iob_needs_reset = 1;
        osal_printk("[ISO] IOB_CANDIDATE FAIL unexpected ownership; RESET REQUIRED\r\n");
        return;
    }
    /* Native LM transition to wait_sched_stop precedes its event-end message.
     * Completion frees the environment and software SED via acknowledgement. */
    lm_gle_iob_disc_without_terminate(id, 0x200000u | id, 0x16);
    for (unsigned int i = 0; i < 100; ++i) {
        key = osal_irq_lock();
        env = (const uint8_t *)evt_task_comm_env_get(id);
        type = em_get_sed_type(id);
        osal_irq_restore(key);
        if (env == NULL && type == 0) { break; }
        osal_msleep(50);
    }
    osal_printk("[ISO] IOB_CANDIDATE released=%u kind=%u env=%p\r\n", env == NULL && type == 0, type, env);
    if (env != NULL || type != 0) { g_iob_needs_reset = 1; }
    if (app) {
        int detached = ws63_iob_rx_detach(id, 2000);
        if (app == 13 && detached == 0) { probe_fragment_finish(); }
        if (app == 14) { osal_printk("[ISO] BIZ_RTT_SUMMARY samples=%u invalid=%u\r\n", g_rtt_samples, g_rtt_bad); }
        ws63_iob_sync_stats sync = {0};
        ws63_iob_rx_get_sync(id, &sync);
        osal_printk("[ISO] APP_SYNC mode=%u state=%u observations=%u updates=%u update_errors=%u invalid_time=%u losses=%u reacquired=%u window=%u last_counter=%u max_gap=%u drift_ppm=%d innovation_us=%d\r\n",
            app, sync.state, sync.observations, sync.updates, sync.update_errors, sync.invalid_time,
            sync.losses, sync.reacquired, sync.window_us, sync.last_counter, sync.max_gap, sync.drift_ppm, sync.innovation_us);
        osal_printk("[ISO] APP_CLKOFF adjustments=%u coarse_shift=%d injections=%u\r\n", sync.clock_adjustments, sync.clock_shift, sync.phase_injections);
        osal_printk("[ISO] APP_EVENT_COUNTER scheduled=%u wraps=%u\r\n", sync.scheduled_events, sync.event_counter_wraps);
        if (app == 16) {
            osal_printk("[ISO] APP_STALE injected=%u rejected=%u preserved=%u counter=%u actual=%u fault=%u before_coarse=%u before_counter=%u after_coarse=%u after_counter=%u\r\n",
                sync.stale_injected, sync.stale_rejected, sync.stale_preserved, sync.stale_counter,
                sync.stale_actual_coarse, sync.stale_fault_coarse, sync.stale_before_coarse,
                sync.stale_before_counter, sync.stale_after_coarse, sync.stale_after_counter);
        }
        for (uint32_t i = 0; i < 80; ++i) {
            ws63_iob_sync_trace trace;
            if (ws63_iob_rx_get_sync_trace(id, i, &trace) != 0) { break; }
            osal_printk("[ISO] APP_TIMING index=%u event=%u counter=%u coarse=%u fine=%u rx_coarse=%u rx_fine=%u rx_counter=%u window_word=%04x\r\n",
                i, trace.event, trace.counter, trace.coarse, trace.fine, trace.rx_coarse, trace.rx_fine, trace.rx_counter, trace.window_word);
        }
        ws63_iob_rx_stats stats;
        ws63_iob_rx_get_stats(&stats);
        osal_printk("[ISO] APP_SUMMARY unique=%u loss=%u duplicate=%u reorder=%u invalid=%u last=%u\r\n",
            g_app_unique, probe_app_packets(app) - g_app_unique, g_app_duplicate, g_app_reorder, g_app_invalid, g_app_last);
        osal_printk("[ISO] APP_QUEUE detach=%d accepted=%u empty=%u errors=%u malformed=%u overflow=%u queued=%u delivered=%u irq=%u used=%u high=%u attached=%u\r\n",
            detached, stats.accepted, stats.empty, stats.errors, stats.malformed, stats.overflow,
            stats.queued, stats.delivered, stats.callback_in_irq, stats.used, stats.high_water, stats.attached);
        osal_printk("[ISO] APP_GUARDS errors=%u\r\n", stats.guard_errors);
        if (stats.guard_errors) { g_iob_needs_reset = 1; }
        if (detached || stats.used || stats.attached || stats.queued != stats.delivered || stats.callback_in_irq) { g_iob_needs_reset = 1; }
    }
    key = osal_irq_lock();
    uint32_t buffers_after = list_size(hw_em_get_gle_tx_buff_free_list());
    uint32_t descriptors_after = list_size(hw_em_tx_desc_get_txpd_free_list());
    osal_irq_restore(key);
    if (buffers_after != buffers_before || descriptors_after != descriptors_before) { g_iob_needs_reset = 1; }
    osal_printk("[ISO] IOB_POOL buffers_before=%u after=%u descriptors_before=%u after=%u\r\n",
        buffers_before, buffers_after, descriptors_before, descriptors_after);
    osal_printk("[ISO] IOB_RX_SAMPLES good=%u syncerr=%u othererr=%u\r\n",
        g_rx_sample_counts[0], g_rx_sample_counts[1], g_rx_sample_counts[2]);
    for (unsigned int i = 0; i < g_good_written; ++i) {
        osal_printk("[ISO] IOB_RX_GOOD index=%u raw_length=%u data=", i, g_good_length[i]);
        for (unsigned int j = 0; j < 32; ++j) { osal_printk("%02x", g_good_data[i][j]); }
        osal_printk("\r\n");
        osal_printk("[ISO] IOB_RX_TIME index=%u clock=%u\r\n", i, g_good_clock[i]);
        osal_printk("[ISO] IOB_RX_DESC index=%u data=", i);
        for (unsigned int j = 0; j < 72; ++j) { osal_printk("%02x", g_good_desc[i][j]); }
        osal_printk("\r\n");
    }
    osal_printk("[ISO] IOB_RX_COUNTS empty=%u invalid=%u\r\n", g_rx_empty, g_rx_invalid_count);
    osal_printk("[ISO] IOB_RX_CONTENT empty_frames=%u payload_frames=%u captured=%u\r\n", g_good_empty, g_good_payloads, g_good_written);
    osal_printk("[ISO] IOB_CENTER enabled=%u count=%u status=%d before=%08x,%08x,%08x,%08x after=%08x,%08x,%08x,%08x\r\n",
        center, g_center_count, g_center_status, g_center_before[0], g_center_before[1], g_center_before[2], g_center_before[3],
        g_center_after[0], g_center_after[1], g_center_after[2], g_center_after[3]);
    for (unsigned int i = 0; i < g_anomaly_written; ++i) {
        osal_printk("[ISO] IOB_RX_ANOMALY index=%u status=%04x raw_length=%u data=", i, g_anomaly_status[i], g_anomaly_length[i]);
        for (unsigned int j = 0; j < 32; ++j) { osal_printk("%02x", g_anomaly_data[i][j]); }
        osal_printk(" desc=");
        for (unsigned int j = 0; j < 72; ++j) { osal_printk("%02x", g_anomaly_desc[i][j]); }
        osal_printk("\r\n");
    }
    for (unsigned int i = 0; i < g_hw_written; ++i) {
        osal_printk("[ISO] IOB_HW stage=%u pending=%u programmed=%u txhead=%04x txpd=", g_hw_stage[i], g_hw_pending[i], g_hw_programmed[i], g_hw_txhead[i]);
        for (unsigned int j = 0; j < 28; ++j) { osal_printk("%02x", g_hw_txpd[i][j]); }
        osal_printk(" sed=");
        for (unsigned int j = 0; j < 196; ++j) { osal_printk("%02x", g_hw_sed[i][j]); }
        osal_printk("\r\n");
    }
    for (unsigned int i = 0; i < 11; ++i) {
        if (g_iob_events[i]) { osal_printk("[ISO] IOB_CALLBACK event=%u count=%u\r\n", i, g_iob_events[i]); }
    }
    for (unsigned int i = 0; i < g_iob_rx_written; ++i) {
        probe_iob_rx r = g_iob_rx[i];
        osal_printk("[ISO] IOB_RX_RAW id=%u status=%04x fields=%04x length_word=%04x sed_rx=%04x\r\n",
            r.id, r.status, r.fields, r.length, r.sed_rx);
    }
    probe_dump_trace();
    probe_status();
    osal_msleep(2000);
    probe_status();
    if (app) {
        probe_heap_snapshot(1); osal_msleep(500); probe_heap_snapshot(2);
        osal_msleep(1500); probe_heap_snapshot(3);
    }
    osal_printk("[ISO] IOB_CANDIDATE END reset_required=%u; acceptance=%s\r\n", g_iob_needs_reset, app ? "APP_RX_AND_QUEUE" : "DIAGNOSTIC_ONLY");
}

static probe_event_cb g_imb_original;
static volatile uint32_t g_imb_events[11];
static volatile uint8_t g_imb_first_sed[196];
static volatile uint32_t g_imb_cb_written, g_imb_cb_trace[16][4];
static int probe_imb_event(uint32_t event, void *env, const uint16_t *info)
{
    if (event < 11) { g_imb_events[event]++; }
    const uint8_t *e = env;
    uint32_t offset = g_em_comm_sed_offset + SED_BYTES * *(const uint16_t *)(e + 40);
    if ((event == 10 || event == 8 || event == 9) && offset + SED_BYTES <= g_em_size) {
        const volatile uint8_t *sed = (const volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
        uint16_t rx = *(const volatile uint16_t *)(sed + 4);
        /* IMB completion tracks consumed RX at byte43, unlike IOB byte46. */
        uint32_t count = event == 10 ? rx >> 12 : (uint8_t)(sed[85] - e[43]);
        probe_iob_rx_snapshot(env, count, rx);
    }
    uint32_t pending_before = e[7];
    int result = g_imb_original(event, env, info);
    uint32_t n = g_imb_cb_written;
    if (n < 16) {
        g_imb_cb_trace[n][0] = event;
        g_imb_cb_trace[n][1] = pending_before;
        g_imb_cb_trace[n][2] = ((const uint8_t *)env)[7];
        g_imb_cb_trace[n][3] = info ? info[4] : 0;
        g_imb_cb_written = n + 1;
    }
    if (event == 5 && g_imb_events[5] == 1) {
        uint16_t id = *(const uint16_t *)((uint8_t *)env + 40);
        uint32_t offset = g_em_comm_sed_offset + SED_BYTES * id;
        if (offset + SED_BYTES <= g_em_size) {
            const volatile uint8_t *sed = (const volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
            for (unsigned int i = 0; i < SED_BYTES; ++i) { g_imb_first_sed[i] = sed[i]; }
        }
    }
    return result;
}

static void probe_imb_dump(void)
{
    for (unsigned int i = 0; i < 11; ++i) {
        if (g_imb_events[i]) { osal_printk("[ISO] IMB_CALLBACK event=%u count=%u\r\n", i, g_imb_events[i]); }
    }
    for (unsigned int i = 0; i < g_imb_cb_written; ++i) {
        osal_printk("[ISO] IMB_CB_TRACE event=%u before=%u after=%u counter=%u\r\n",
            g_imb_cb_trace[i][0], g_imb_cb_trace[i][1], g_imb_cb_trace[i][2], g_imb_cb_trace[i][3]);
    }
    osal_printk("[ISO] IMB_RX_SAMPLES good=%u syncerr=%u othererr=%u empty=%u nonempty=%u invalid_count=%u\r\n",
        g_rx_sample_counts[0], g_rx_sample_counts[1], g_rx_sample_counts[2], g_good_empty, g_good_payloads, g_rx_invalid_count);
    for (unsigned int i = 0; i < g_iob_rx_written; ++i) {
        osal_printk("[ISO] IMB_RX_RAW id=%u status=%04x length_word=%04x sed_rx=%04x\r\n",
            g_iob_rx[i].id, g_iob_rx[i].status, g_iob_rx[i].length, g_iob_rx[i].sed_rx);
    }
    for (unsigned int i = 0; i < g_good_written; ++i) {
        osal_printk("[ISO] IMB_RX_GOOD index=%u raw_length=%u native_length=%u data=", i, g_good_length[i], g_good_native_length[i]);
        for (unsigned int j = 0; j < 32; ++j) { osal_printk("%02x", g_good_data[i][j]); }
        osal_printk(" desc=");
        for (unsigned int j = 0; j < 72; ++j) { osal_printk("%02x", g_good_desc[i][j]); }
        osal_printk("\r\n");
    }
    osal_printk("[ISO] IMB_FIRST_SED data=");
    for (unsigned int i = 0; i < 196; ++i) { osal_printk("%02x", g_imb_first_sed[i]); }
    osal_printk("\r\n");
    probe_dump_trace();
}

static uint32_t g_imb_rx_ready, g_imb_app_role, g_imb_app_anchor;
static void probe_imb_application(const ws63_imb_rx_message *message, void *context)
{
    (void)context;
    uint8_t expected[16] = {'I','M','B','P',0,0xa5,0x5a,1,0,0,0,0,0x10,0x20,0x30,0x40};
    expected[4] = 1 - g_imb_app_role;
    for (uint32_t i = 0; i < 4; ++i) { expected[8 + i] = (uint8_t)(g_imb_app_anchor >> (8 * i)); }
    uint32_t valid = message->length == 16;
    for (uint32_t i = 0; valid && i < 16; ++i) { valid = message->payload[i] == expected[i]; }
    osal_printk("[ISO] IMB_APP length=%u valid=%u irq=%u generation=%u hex=",
        message->length, valid, osal_in_interrupt(), message->generation);
    for (uint32_t i = 0; i < message->length; ++i) { osal_printk("%02x", message->payload[i]); }
    osal_printk("\r\n");
}
static uint32_t probe_rx_owned(void)
{
    uint32_t count = 0;
    for (uint32_t i = 0; i < g_em_gle_rx_desc_count; ++i) {
        uint32_t offset = g_em_gle_rx_desc_offset + i * 72 + 2;
        if (offset + 2 <= g_em_size && (*(volatile uint16_t *)(uintptr_t)(EM_BASE + offset) & 0x8000)) { count++; }
    }
    return count;
}
static void probe_imb_candidate(uint8_t role, uint32_t paired)
{
    if (!(g_adv_start_done && !g_adv_start_status) && !(g_seek_start_done && !g_seek_start_status)) {
        osal_printk("[ISO] IMB_CANDIDATE SKIP ordinary RF activation required before native clock read\r\n"); return;
    }
    if (!g_enable_done || g_enable_status || g_connected || g_iob_needs_reset || lm_gle_get_img_desc(0)) {
        osal_printk("[ISO] IMB_CANDIDATE SKIP ready=%u connected=%u reset=%u\r\n",
            g_enable_done, g_connected, g_iob_needs_reset); return;
    }
    if (!g_imb_rx_ready) {
        int init = ws63_imb_rx_init(probe_imb_application, NULL);
        if (init) { osal_printk("[ISO] IMB_APP_INIT error=%d\r\n", init); return; }
        g_imb_rx_ready = 1;
    }
    uint8_t kinds[16];
    unsigned int key = osal_irq_lock();
    uint32_t rx_owned_before = probe_rx_owned();
    uint32_t buffers_before = list_size(hw_em_get_gle_tx_buff_free_list());
    uint32_t descriptors_before = list_size(hw_em_tx_desc_get_txpd_free_list());
    uint32_t intervals_before = list_size(g_es_env + 20);
    g_imb_cb_written = 0;
    g_iob_rx_written = g_good_written = g_good_empty = g_good_payloads = 0;
    g_rx_empty = g_rx_invalid_count = g_anomaly_written = 0;
    for (unsigned int i = 0; i < 3; ++i) { g_rx_sample_counts[i] = 0; }
    uint32_t free_seds = 0;
    for (unsigned int i = 0; i < 16; ++i) {
        kinds[i] = i < g_max_nb_active_link ? em_get_sed_type(i) : 0xff;
        if (kinds[i] == 0) { free_seds++; }
    }
    for (unsigned int i = 0; i < IRQ_SLOTS; ++i) { g_irq_count[i] = 0; }
    for (unsigned int i = 0; i < 11; ++i) { g_imb_events[i] = 0; }
    for (unsigned int i = 0; i < 196; ++i) { g_imb_first_sed[i] = 0; }
    g_trace_written = 0;
    osal_irq_restore(key);
    if (g_max_nb_active_link > 16 || free_seds < 2 || descriptors_before < 3) {
        osal_printk("[ISO] IMB_CANDIDATE SKIP resources seds=%u txpd=%u\r\n", free_seds, descriptors_before); return;
    }
    uint32_t parameters[10] = {0}, fsm = 0;
    uint8_t *p = (uint8_t *)parameters;
    p[0] = 0; p[1] = 1; /* group0,one member */
    p[5] = p[6] = 0; /* native convert -> basic PHY0 */
    p[9] = p[10] = 0; /* native convert -> basic frame0 */
    p[13] = p[14] = 1; /* native convert -> pilot0 */
    p[21] = 1; /* one subevent */
    *(uint16_t *)(p + 24) = 8000; /*1s diagnostic interval: avoid overlapping events */
    uint16_t member_id = 0xffff, head = 0xffff;
    uint8_t *group = NULL, *member = NULL, *env = NULL;
    void *interval = NULL;
    uint32_t env_size = role ? 300 : 600;
    int create_status = -1, start_status = -1;
    uint32_t rx_attached = 0;
    uint32_t now = dts_gle_read_cur_clock();
    uint32_t anchor = (now + 1600) & 0x3fffffff;
    if (paired) {
        role = g_sync_role;
        uint32_t lead = (g_pair_anchor - g_sync_delta - now) & 0x3fffffff;
        if (!g_sync_valid || g_sync_capture != g_acb_capture_count || role > 1 ||
            ((now - g_sync_time) & 0x3fffffff) > 80000 || lead < 800 || lead > 24000) {
            osal_printk("[ISO] IMB_CANDIDATE SKIP stale clock or invalid lead=%u\r\n", lead); return;
        }
        anchor = g_pair_anchor;
        env_size = role ? 300 : 600;
    }
    osal_printk("[ISO] IMB_CANDIDATE BEGIN role=%u anchor=%u interval=8000 member_count=1\r\n", role, anchor);
    g_imb_app_role = role; g_imb_app_anchor = anchor;
    osal_kthread_lock();
    int status = lm_gle_img_fsm_create(0, role, &fsm);
    if (status != 0) { goto construction_done; }
    group = lm_gle_get_img_desc(0);
    if (group == NULL) { status = -2; goto construction_done; }
    head = *(uint16_t *)(group + 58);
    if (role == 0) {
        status = lm_gle_img_setup(parameters, &member_id, 0);
    } else {
        status = lm_gle_imb_create_tnode_desc(0);
        if (status == 0) {
            /* Native packed T descriptor input, recovered from the local object.
             * Identical timing/PHY/lengths to G; standalone uses local anchor.
             * This creates one shared head/member SED, not a G member array. */
            uint32_t packed_words[12] = {0};
            uint8_t *t = (uint8_t *)packed_words;
            t[4] = 0;
            for (unsigned int i = 0; i < 4; ++i) { t[5 + i] = (uint8_t)(anchor >> (8 * i)); }
            t[11] = (uint8_t)8000; t[12] = 8000 >> 8;
            t[13] = (uint8_t)634; t[14] = 634 >> 8;
            t[18] = 1;
            t[26] = 0x5a; t[27] = 0x63; t[28] = 0x12;
            t[29] = 0x5a; t[30] = 0x63; t[31] = 0x35;
            t[33] = 0x50; /* PHY0/pilot1 in both directions */
            t[42] = 16; t[43] = 16 << 3;
            /* Two 9-bit TX slots, 317 each, packed after two 11-bit lengths. */
            t[44] = (317 & 3) << 6;
            t[45] = (317 >> 2) | ((317 & 1) << 7);
            t[46] = 317 >> 1;
            t[47] = 0x11;
            lm_gle_tnode_imb_desc_param_init(0, t);
            member_id = head;
        }
    }
    group = lm_gle_get_img_desc(0);
    if (status != 0 || group == NULL) { goto construction_done; }
    member = *(uint8_t **)(group + 68);
    if (member == NULL || member_id >= g_max_nb_active_link || head >= g_max_nb_active_link ||
        em_get_sed_type(head) != 10 || em_get_sed_type(member_id) != 10 || evt_task_comm_env_get(head)) {
        status = -3; goto construction_done;
    }
    if (paired) {
        *(uint32_t *)(group + 64) = 0x12635a;
        *(uint32_t *)(member + 60) = 0x35635a;
    }
    /* Explicit experimental one-member configuration. Native setup omits
     * burst counts/lengths; fill recovered fields then use native time calculators.
     * This bypasses air negotiation and is NOT an established peer IMB link. */
    member[12] = member[13] = 1;
    *(uint16_t *)(member + 16) = *(uint16_t *)(member + 18) = 16;
    *(uint32_t *)(member + 48) = anchor;
    if (role == 0) {
        lm_gle_imb_sub_interval_calc(0, 0); /* native raw timing 634 */
        lm_gle_imb_max_tx_time_set(0, 0, NULL); /* native raw slots 317/317 */
    }
    env = dts_malloc(env_size);
    if (!env) { status = -4; goto construction_done; }
    for (unsigned int i = 0; i < env_size; ++i) { env[i] = 0; }
    lm_gle_imb_init_task_param(0, env, paired ? g_sync_delta : 0, paired ? g_sync_fine : 0);
    osal_printk("[ISO] IMB_TIMING role=%u anchor=%u fine=%u reference=%u window=%u subinterval=%u slot=%u count=%u\r\n",
        role, *(uint32_t *)(env + 248), *(uint16_t *)(env + 252), *(uint32_t *)(env + 276),
        *(uint16_t *)(env + 72), *(uint16_t *)(env + 232), *(uint16_t *)(env + 238), env[230]);
    create_status = evt_task_gle_imb_create(head, env);
    /* With no prior env under task lock, native create owns/frees this allocation
     * even on registration failure. Never free it a second time. */
    if (create_status != 0) { env = NULL; status = create_status; goto construction_done; }
    status = ws63_imb_rx_attach(head);
    if (status) { goto construction_done; }
    rx_attached = 1;
    evt_task_gle_imb_init_sed(env, head);
    if (role == 0) { evt_task_gle_imb_init_sed(env, member_id); }
    evt_task_gle_imb_param_set_valid(head, 0, 1);
    if (role == 0) { evt_task_imb_sed_nextptr_update(head); }
    evt_task_gle_imb_set_sed_update_flag(head, 1);
    evt_task_gle_imb_txpd_alloc(env);
    if (!*(void **)(env + 216) || !*(void **)(env + 220) || !*(void **)(env + 224)) {
        status = -5; goto construction_done;
    }
    g_imb_original = *(probe_event_cb *)(env + 8);
    *(probe_event_cb *)(env + 8) = probe_imb_event;
    /* Match local native add_active bookkeeping without fabricating a forwarded
     * controller message or advertising a negotiated link to the host. */
    group[39] = 1; group[57] = 1; member[56] = 2; member[54] = 0x16;
    /* This fixture already accounts for one active LM member. Mark the matching
     * event notification as delivered so first RX cannot add the same member
     * again. This suppresses a duplicate b008e notification only; timestamp
     * capture and refresh_next_peripheral_time remain entirely native. */
    env[84] = 1;
    if (role == 0) { env[300 + 84] = 1; }
    fsm_trans_state_ext(group, 0x86, __LINE__);
    /* Call staged scheduler creator: full native start can free env on failure,
     * while its LM wrapper also frees it. Here ownership remains explicit. */
    start_status = evt_task_gle_imb_create_es_task(env);
    if (start_status != 0) {
        *(void **)(env + 264) = NULL; /* creator removed its failed interval */
        status = start_status; goto construction_done;
    }
    interval = *(void **)(env + 264);
    status = 0;
construction_done:
    if (start_status != 0) {
        if (env) { evt_task_gle_imb_destory(head); env = NULL; }
        if (rx_attached) { (void)ws63_imb_rx_detach(head, 0); }
        if (lm_gle_get_img_desc(0)) { lm_gle_delete_img_desc(0); }
    }
    osal_kthread_unlock();
    osal_printk("[ISO] IMB_CANDIDATE status=%d create=%d start=%d head=%u member=%u interval_ptr=%p\r\n",
        status, create_status, start_status, head, member_id, interval);
    if (start_status != 0) { g_iob_needs_reset = 1; osal_printk("[ISO] IMB_CANDIDATE END reset_required=1 construction_failed\r\n"); return; }
    if (paired) {
        osal_kthread_lock();
        int queued = probe_imb_queue_payload(head, role, anchor, 1);
        osal_kthread_unlock();
        osal_printk("[ISO] IMB_TX queued=%d length=16 role=%u anchor=%u\r\n", queued, role, anchor);
    }
    osal_msleep(paired ? 4400 : 1400);
    key = osal_irq_lock();
    env = evt_task_comm_env_get(head);
    uint32_t event = env ? env[6] : 0;
    uint32_t pending = env ? env[7] : 0;
    uint32_t intervals_live = list_size(g_es_env + 20);
    osal_irq_restore(key);
    osal_printk("[ISO] IMB_LIVE event=%u pending=%u env=%p head_kind=%u member_kind=%u intervals=%u\r\n",
        event, pending, env, em_get_sed_type(head), em_get_sed_type(member_id), intervals_live);
    if (!env || event != 0x91) { g_iob_needs_reset = 1; osal_printk("[ISO] IMB_CANDIDATE END reset_required=1 ownership_changed\r\n"); return; }
    probe_status();
    osal_printk("[ISO] IMB_LM state=%u active=%u member_state=%u notified=%u\r\n",
        *(uint16_t *)(group + 18), group[39], member[56], env[84]);
    uint32_t message[6] = {0};
    *(uint16_t *)((uint8_t *)message + 12) = head;
    *(uint16_t *)((uint8_t *)message + 20) = member_id;
    /* Native handler does not retain the synthetic request; it transitions group
     * to wait_sched_stop then allocates/sends its own end message. */
    osal_kthread_lock();
    int stop_status = lm_gle_img_disc_active_imb_act(message);
    osal_kthread_unlock();
    uint32_t stopped = 0;
    for (unsigned int i = 0; i < 100; ++i) {
        key = osal_irq_lock();
        env = evt_task_comm_env_get(head);
        group = lm_gle_get_img_desc(0);
        stopped = env == NULL && group && group[39] == 0 && member[56] == 0 && *(uint16_t *)(group + 18) == 0x84;
        osal_irq_restore(key);
        if (stopped) { break; }
        osal_msleep(50);
    }
    osal_printk("[ISO] IMB_STOP request=%d acknowledged=%u env=%p\r\n", stop_status, stopped, env);
    osal_printk("[ISO] IMB_LM_AFTER state=%u active=%u member_state=%u\r\n",
        group ? *(uint16_t *)(group + 18) : 0xffff, group ? group[39] : 0xff, member[56]);
    if (!stopped) { probe_imb_dump(); probe_status(); g_iob_needs_reset = 1; osal_printk("[ISO] IMB_CANDIDATE END reset_required=1 stop_timeout\r\n"); return; }
    int detached = ws63_imb_rx_detach(head, 2000);
    ws63_imb_rx_stats rx_stats;
    ws63_imb_rx_get_stats(&rx_stats);
    osal_printk("[ISO] IMB_APP_QUEUE detach=%d messages=%u queued=%u delivered=%u overflow=%u malformed=%u released=%u freed_messages=%u used=%u high=%u attached=%u irq=%u guards=%u\r\n",
        detached, rx_stats.messages, rx_stats.queued, rx_stats.delivered, rx_stats.overflow,
        rx_stats.malformed, rx_stats.released, rx_stats.freed_messages, rx_stats.used,
        rx_stats.high, rx_stats.attached, rx_stats.callback_in_irq, rx_stats.guard_errors);
    if (detached || rx_stats.malformed || rx_stats.guard_errors || rx_stats.callback_in_irq ||
        rx_stats.messages != rx_stats.released || rx_stats.messages != rx_stats.freed_messages ||
        rx_stats.used || rx_stats.attached || rx_stats.queued != rx_stats.delivered) { g_iob_needs_reset = 1; }
    key = osal_irq_lock();
    uint32_t intervals_after_native = list_size(g_es_env + 20);
    int retained = interval ? list_contain(g_es_env + 20, interval) : 0;
    if (retained) { evt_sched_remove_intv(interval); }
    lm_gle_delete_img_desc(0);
    uint32_t intervals_after = list_size(g_es_env + 20);
    uint32_t buffers_after = list_size(hw_em_get_gle_tx_buff_free_list());
    uint32_t descriptors_after = list_size(hw_em_tx_desc_get_txpd_free_list());
    uint32_t rx_owned_after = probe_rx_owned();
    uint32_t kinds_restored = 1;
    for (unsigned int i = 0; i < g_max_nb_active_link; ++i) {
        if (kinds[i] != em_get_sed_type(i)) { kinds_restored = 0; }
    }
    uint32_t released = !lm_gle_get_img_desc(0) && !evt_task_comm_env_get(head) && kinds_restored;
    osal_irq_restore(key);
    if (!released || intervals_after != intervals_before || buffers_after != buffers_before || descriptors_after != descriptors_before) { g_iob_needs_reset = 1; }
    if (rx_owned_after != rx_owned_before) { g_iob_needs_reset = 1; }
    osal_printk("[ISO] IMB_RX_OWNED before=%u after=%u\r\n", rx_owned_before, rx_owned_after);
    osal_printk("[ISO] IMB_RELEASE released=%u sed_types_restored=%u head_kind=%u member_kind=%u\r\n",
        released, kinds_restored, em_get_sed_type(head), em_get_sed_type(member_id));
    osal_printk("[ISO] IMB_INTERVAL before=%u live=%u native_after=%u retained=%d repaired_after=%u\r\n",
        intervals_before, intervals_live, intervals_after_native, retained, intervals_after);
    osal_printk("[ISO] IMB_POOL buffers_before=%u after=%u descriptors_before=%u after=%u\r\n",
        buffers_before, buffers_after, descriptors_before, descriptors_after);
    probe_imb_dump(); probe_status();
    osal_msleep(2000); probe_status();
    osal_printk("[ISO] IMB_CANDIDATE END reset_required=%u peer_payload=INSPECT_RAW_CAPTURE\r\n", g_iob_needs_reset);
}

static void probe_connect(void)
{
    if (g_peer_valid == 0 || g_connected != 0) {
        osal_printk("[ISO] CONNECT SKIP peer_valid=%u connected=%u\r\n", g_peer_valid, g_connected);
        return;
    }
    sle_default_connect_param_t p = {0};
    p.gt_negotiate = SLE_ANNOUNCE_ROLE_G_CAN_NEGO;
    p.initiate_phys = 1;
    p.min_interval = 80;
    p.max_interval = 80;
    p.scan_interval = 400;
    p.scan_window = 400;
    p.timeout = 500;
    errcode_t r = sle_default_connection_param_set(&p);
    osal_printk("[ISO] CONNECT set_param=0x%x\r\n", r);
    if (r != 0) { return; }
    sle_addr_t peer = g_peer;
    r = sle_connect_remote_device(&peer);
    osal_printk("[ISO] CONNECT request=0x%x\r\n", r);
    if (r != 0) { return; }
    for (unsigned int i = 0; i < 200 && g_connected == 0; ++i) { osal_msleep(50); }
    probe_connection_status();
    if (g_connected != 0) { osal_msleep(3000); probe_connection_status(); probe_status(); }
    /* Also request cancellation on timeout; if the API does not cancel a pending
     * initiation, host must reset before starting a subsequent experiment. */
    r = sle_disconnect_remote_device(&peer);
    osal_printk("[ISO] CONNECT disconnect_request=0x%x\r\n", r);
    for (unsigned int i = 0; i < 100 && g_connected != 0; ++i) { osal_msleep(50); }
    probe_connection_status();
}

static void probe_listen(void)
{
    if (g_enable_done == 0 || g_enable_status != 0 || g_connected != 0) { return; }
    sle_announce_param_t p = {0};
    errcode_t r = sle_get_local_addr(&p.own_addr);
    if (r != 0) { return; }
    p.announce_handle = PROBE_ADV_HANDLE;
    p.announce_mode = SLE_ANNOUNCE_MODE_CONNECTABLE_SCANABLE;
    p.announce_gt_role = SLE_ANNOUNCE_ROLE_T_CAN_NEGO;
    p.announce_level = SLE_ANNOUNCE_LEVEL_NORMAL;
    p.announce_channel_map = 7;
    p.announce_interval_min = 800;
    p.announce_interval_max = 800;
    p.conn_interval_min = 80;
    p.conn_interval_max = 80;
    p.conn_supervision_timeout = 500;
    r = sle_set_announce_param(PROBE_ADV_HANDLE, &p);
    osal_printk("[ISO] LISTEN set_param=0x%x\r\n", r);
    if (r != 0) { return; }
    static uint8_t name[] = {0x0b, 12, 'I','S','O','P','R','O','B','E','L','I','N','K'};
    sle_announce_data_t data = {0};
    data.announce_data = name;
    data.announce_data_len = sizeof(name);
    data.seek_rsp_data = name;
    data.seek_rsp_data_len = sizeof(name);
    r = sle_set_announce_data(PROBE_ADV_HANDLE, &data);
    osal_printk("[ISO] LISTEN set_data=0x%x\r\n", r);
    if (r != 0) { return; }
    g_adv_start_done = 0;
    g_adv_stop_done = 0;
    uint32_t previous_down = g_disconnect_count;
    r = sle_start_announce(PROBE_ADV_HANDLE);
    uint32_t done = r == 0 ? probe_wait(&g_adv_start_done) : 0;
    osal_printk("[ISO] LISTEN start=0x%x callback=%u status=0x%x\r\n", r, done, g_adv_start_status);
    if (done != 0 && g_adv_start_status == 0) {
        for (unsigned int i = 0; i < 400 && g_disconnect_count == previous_down; ++i) {
            if (i % 20 == 0) { probe_connection_status(); }
            osal_msleep(50);
        }
    }
    if (g_connected != 0) {
        r = sle_disconnect_remote_device(&g_connected_peer);
        osal_printk("[ISO] LISTEN disconnect=0x%x\r\n", r);
        for (unsigned int i = 0; i < 100 && g_connected != 0; ++i) { osal_msleep(50); }
    }
    r = sle_stop_announce(PROBE_ADV_HANDLE);
    done = r == 0 ? probe_wait(&g_adv_stop_done) : 0;
    osal_printk("[ISO] LISTEN stop=0x%x callback=%u status=0x%x\r\n", r, done, g_adv_stop_status);
    probe_connection_status();
}

static void probe_baseline(void)
{
    if (g_enable_done == 0 || g_enable_status != 0) {
        osal_printk("[ISO] BASELINE SKIP: SLE not ready\r\n");
        return;
    }
    sle_announce_param_t p = {0};
    errcode_t r = sle_get_local_addr(&p.own_addr);
    if (r != 0) {
        osal_printk("[ISO] BASELINE FAIL get_addr=0x%x\r\n", r);
        return;
    }
    p.announce_handle = PROBE_ADV_HANDLE;
    p.announce_mode = SLE_ANNOUNCE_MODE_NONCONN_NONSCAN;
    p.announce_gt_role = SLE_ANNOUNCE_ROLE_T_NO_NEGO;
    p.announce_level = SLE_ANNOUNCE_LEVEL_NORMAL;
    p.announce_channel_map = 7;
    p.announce_interval_min = 800; /* 100 ms, 125 us units */
    p.announce_interval_max = 800;
    p.conn_interval_min = 80;
    p.conn_interval_max = 80;
    p.conn_supervision_timeout = 500;
    p.announce_tx_power = 0;
    r = sle_set_announce_param(PROBE_ADV_HANDLE, &p);
    osal_printk("[ISO] BASELINE set_param=0x%x\r\n", r);
    if (r != 0) { return; }
    /* AD type 0x0b: complete local name, as defined by SDK speed sample. */
    static uint8_t payload[] = { 0x0b, 12,
                                'I','S','O','P','R','O','B','E','0','0','0','0' };
    static const char hex[] = "0123456789abcdef";
    uint32_t sequence = ++g_adv_sequence;
    for (unsigned int i = 0; i < 4; ++i) {
        payload[10 + i] = hex[(sequence >> ((3 - i) * 4)) & 15];
    }
    osal_printk("[ISO] TX sequence=%u addr=%02x:%02x:%02x:%02x:%02x:%02x\r\n",
        sequence, p.own_addr.addr[0], p.own_addr.addr[1], p.own_addr.addr[2],
        p.own_addr.addr[3], p.own_addr.addr[4], p.own_addr.addr[5]);
    sle_announce_data_t data = {0};
    data.announce_data = payload;
    data.announce_data_len = sizeof(payload);
    r = sle_set_announce_data(PROBE_ADV_HANDLE, &data);
    osal_printk("[ISO] BASELINE set_data=0x%x\r\n", r);
    if (r != 0) { return; }
    unsigned int key = osal_irq_lock();
    for (unsigned int i = 0; i < IRQ_SLOTS; ++i) { g_irq_count[i] = 0; }
    g_trace_written = 0;
    osal_irq_restore(key);
    g_adv_start_done = 0;
    g_adv_stop_done = 0;
    r = sle_start_announce(PROBE_ADV_HANDLE);
    osal_printk("[ISO] BASELINE start_request=0x%x\r\n", r);
    if (r != 0) { return; }
    uint32_t done = probe_wait(&g_adv_start_done);
    osal_printk("[ISO] BASELINE start_cb=%u status=0x%x\r\n", done, g_adv_start_status);
    if (done != 0 && g_adv_start_status == 0) {
        osal_msleep(2000);
        probe_status();
    }
    /* Stop even after a callback timeout; never leave a test running silently. */
    r = sle_stop_announce(PROBE_ADV_HANDLE);
    done = r == 0 ? probe_wait(&g_adv_stop_done) : 0;
    osal_printk("[ISO] BASELINE stop_request=0x%x callback=%u status=0x%x\r\n",
                r, done, g_adv_stop_status);
    probe_dump_trace();
    osal_printk("[ISO] BASELINE END; announce events do not prove IOB/IMB or air reception\r\n");
}

static void probe_scan(void)
{
    if (g_enable_done == 0 || g_enable_status != 0) { return; }
    sle_seek_param_t p = {0};
    p.seek_phys = 1;
    p.seek_type[0] = 0;
    p.seek_interval[0] = 800;
    p.seek_window[0] = 800;
    errcode_t r = sle_set_seek_param(&p);
    osal_printk("[ISO] SCAN set_param=0x%x\r\n", r);
    if (r != 0) { return; }
    unsigned int key = osal_irq_lock();
    g_seek_count = 0;
    g_seek_matches = 0;
    g_seek_start_done = 0;
    g_seek_stop_done = 0;
    osal_irq_restore(key);
    r = sle_start_seek();
    osal_printk("[ISO] SCAN start_request=0x%x\r\n", r);
    if (r != 0) { return; }
    uint32_t done = probe_wait(&g_seek_start_done);
    osal_printk("[ISO] SCAN start_cb=%u status=0x%x\r\n", done, g_seek_start_status);
    if (done != 0 && g_seek_start_status == 0) { osal_msleep(8000); }
    r = sle_stop_seek();
    done = r == 0 ? probe_wait(&g_seek_stop_done) : 0;
    osal_printk("[ISO] SCAN stop_request=0x%x callback=%u status=0x%x\r\n",
        r, done, g_seek_stop_status);
    osal_printk("[ISO] SCAN reports=%u matches=%u\r\n", g_seek_count, g_seek_matches);
    for (uint32_t i = 0; i < g_seek_count && i < 16; ++i) {
        key = osal_irq_lock();
        probe_rx_record record = g_rx[i];
        osal_irq_restore(key);
        osal_printk("[ISO] RX addr=%02x:%02x:%02x:%02x:%02x:%02x length=%u status=%u rssi=%d match=%u seq_hex=%02x%02x%02x%02x\r\n",
            record.addr.addr[0], record.addr.addr[1], record.addr.addr[2],
            record.addr.addr[3], record.addr.addr[4], record.addr.addr[5],
            record.length, record.data_status, (int)(int8_t)record.rssi, record.match,
            record.data[10], record.data[11], record.data[12], record.data[13]);
        osal_printk("[ISO] RX_DATA %02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x\r\n",
            record.data[0], record.data[1], record.data[2], record.data[3], record.data[4],
            record.data[5], record.data[6], record.data[7], record.data[8], record.data[9],
            record.data[10], record.data[11], record.data[12], record.data[13]);
    }
    osal_printk("[ISO] SCAN END; matching payload is ordinary SLE, not ISO\r\n");
}

/* Fixed, bounded controller-ROM range only. No arbitrary memory access command.
 * Includes evt_prog_push_eeq/start/RX and scheduler code needed for stage 2 ABI.
 * Explicit AT request only; dumping is performed by the worker, outside IRQ.
 */
static void probe_rom(void)
{
    osal_printk("[ISO] ROM BEGIN 00138000 00002000\r\n");
    for (uintptr_t a = 0x138000; a < 0x13a000; a += 16) {
        const volatile uint8_t *p = (const volatile uint8_t *)a;
        osal_printk("[ISO] ROM %08x %02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x\r\n",
            (unsigned int)a, p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7],
            p[8], p[9], p[10], p[11], p[12], p[13], p[14], p[15]);
        osal_msleep(2);
    }
    osal_printk("[ISO] ROM END\r\n");
}

static at_ret_t probe_request(uint32_t command)
{
    unsigned int key = osal_irq_lock();
    if (g_request != 0) { osal_irq_restore(key); return AT_RET_PROGRESS_BLOCK; }
    g_request = command;
    osal_irq_restore(key);
    return AT_RET_OK;
}
static at_ret_t probe_stat_cmd(void) { return probe_request(1); }
static at_ret_t probe_base_cmd(void) { return probe_request(2); }
static at_ret_t probe_trace_cmd(void) { return probe_request(3); }
static at_ret_t probe_rom_cmd(void) { return probe_request(4); }
static at_ret_t probe_res_cmd(void) { return probe_request(5); }
static at_ret_t probe_scan_cmd(void) { return probe_request(6); }
static at_ret_t probe_listen_cmd(void) { return probe_request(7); }
static at_ret_t probe_connect_cmd(void) { return probe_request(8); }
static at_ret_t probe_node1_cmd(void) { return probe_request(9); }
static at_ret_t probe_node2_cmd(void) { return probe_request(10); }
static at_ret_t probe_iob_cmd(void) { return probe_request(11); }
static at_ret_t probe_prep_cmd(void) { return probe_request(12); }
typedef struct { uint32_t para_map; int32_t anchor; } probe_pair_args;
static const at_para_parse_syntax_t g_pair_syntax[] = {
    { .type = AT_SYNTAX_TYPE_INT, .last = 1,
      .attribute = AT_SYNTAX_ATTR_AT_MIN_VALUE | AT_SYNTAX_ATTR_AT_MAX_VALUE,
      .offset = offsetof(probe_pair_args, anchor), .entry.int_range = {0, 0x3fffffff} }
};
static at_ret_t probe_pair_request(const void *arg, uint32_t command)
{
    const probe_pair_args *p = arg;
    if (p == NULL) { return AT_RET_PROGRESS_BLOCK; }
    unsigned int key = osal_irq_lock();
    if (g_request) { osal_irq_restore(key); return AT_RET_PROGRESS_BLOCK; }
    g_pair_anchor = (uint32_t)p->anchor;
    g_request = command;
    osal_irq_restore(key);
    return AT_RET_OK;
}
static at_ret_t probe_pair_cmd(const void *arg) { return probe_pair_request(arg, 13); }
static at_ret_t probe_stream_cmd(const void *arg) { return probe_pair_request(arg, 14); }
static at_ret_t probe_wide_cmd(const void *arg) { return probe_pair_request(arg, 15); }
static at_ret_t probe_center_cmd(const void *arg) { return probe_pair_request(arg, 16); }
static at_ret_t probe_imb_cmd(void) { return probe_request(17); }
static at_ret_t probe_imb_t_cmd(void) { return probe_request(18); }
static at_ret_t probe_imb_pair_cmd(const void *arg) { return probe_pair_request(arg, 19); }
static at_ret_t probe_appwide_cmd(const void *arg) { return probe_pair_request(arg, 20); }
static at_ret_t probe_apptrack_cmd(const void *arg) { return probe_pair_request(arg, 21); }
static at_ret_t probe_appnarrow_cmd(const void *arg) { return probe_pair_request(arg, 22); }
static at_ret_t probe_apprecover_cmd(const void *arg) { return probe_pair_request(arg, 23); }
static at_ret_t probe_appoverflow_cmd(const void *arg) { return probe_pair_request(arg, 24); }
static at_ret_t probe_bizlength_cmd(const void *arg) { return probe_pair_request(arg, 25); }
static at_ret_t probe_bizwide_cmd(const void *arg) { return probe_pair_request(arg, 26); }
static at_ret_t probe_bizsensor_cmd(const void *arg) { return probe_pair_request(arg, 27); }
static at_ret_t probe_bizburst_cmd(const void *arg) { return probe_pair_request(arg, 28); }
static at_ret_t probe_bizsustain_cmd(const void *arg) { return probe_pair_request(arg, 29); }
static at_ret_t probe_bizrecover_cmd(const void *arg) { return probe_pair_request(arg, 30); }
static at_ret_t probe_bizoverflow_cmd(const void *arg) { return probe_pair_request(arg, 31); }
static at_ret_t probe_bizfragment_cmd(const void *arg) { return probe_pair_request(arg, 32); }
static at_ret_t probe_bizrtt_cmd(const void *arg) { return probe_pair_request(arg, 33); }
static at_ret_t probe_bizburstpaced_cmd(const void *arg) { return probe_pair_request(arg, 34); }
static at_ret_t probe_bizstale_cmd(const void *arg) { return probe_pair_request(arg, 35); }
static at_ret_t probe_bizwrap_cmd(const void *arg) { return probe_pair_request(arg, 36); }
static const at_cmd_entry_t g_probe_commands[] = {
    { .name = "ISOSTAT", .cmd_id = 0x7e10, .cmd = probe_stat_cmd },
    { .name = "ISOBASE", .cmd_id = 0x7e11, .cmd = probe_base_cmd },
    { .name = "ISOTRACE", .cmd_id = 0x7e12, .cmd = probe_trace_cmd },
    { .name = "ISOROM", .cmd_id = 0x7e13, .cmd = probe_rom_cmd },
    { .name = "ISORES", .cmd_id = 0x7e14, .cmd = probe_res_cmd },
    { .name = "ISOSCAN", .cmd_id = 0x7e15, .cmd = probe_scan_cmd },
    { .name = "ISOLISTEN", .cmd_id = 0x7e16, .cmd = probe_listen_cmd },
    { .name = "ISOCONNECT", .cmd_id = 0x7e17, .cmd = probe_connect_cmd },
    { .name = "ISONODE1", .cmd_id = 0x7e18, .cmd = probe_node1_cmd },
    { .name = "ISONODE2", .cmd_id = 0x7e19, .cmd = probe_node2_cmd },
    { .name = "ISOIOB", .cmd_id = 0x7e1a, .cmd = probe_iob_cmd },
    { .name = "ISOPREP", .cmd_id = 0x7e1b, .cmd = probe_prep_cmd },
    { .name = "ISOPAIR", .cmd_id = 0x7e1c, .syntax = g_pair_syntax, .set = probe_pair_cmd },
    { .name = "ISOSTREAM", .cmd_id = 0x7e1d, .syntax = g_pair_syntax, .set = probe_stream_cmd },
    { .name = "ISOWIDE", .cmd_id = 0x7e1e, .syntax = g_pair_syntax, .set = probe_wide_cmd },
    { .name = "ISOCENTER", .cmd_id = 0x7e1f, .syntax = g_pair_syntax, .set = probe_center_cmd },
    { .name = "ISOIMBG", .cmd_id = 0x7e20, .cmd = probe_imb_cmd },
    { .name = "ISOIMBT", .cmd_id = 0x7e21, .cmd = probe_imb_t_cmd },
    { .name = "ISOIMBPAIR", .cmd_id = 0x7e22, .syntax = g_pair_syntax, .set = probe_imb_pair_cmd },
    { .name = "ISOAPPWIDE", .cmd_id = 0x7e23, .syntax = g_pair_syntax, .set = probe_appwide_cmd },
    { .name = "ISOAPPTRACK", .cmd_id = 0x7e24, .syntax = g_pair_syntax, .set = probe_apptrack_cmd },
    { .name = "ISOAPPNARROW", .cmd_id = 0x7e25, .syntax = g_pair_syntax, .set = probe_appnarrow_cmd },
    { .name = "ISOAPPRECOVER", .cmd_id = 0x7e26, .syntax = g_pair_syntax, .set = probe_apprecover_cmd },
    { .name = "ISOAPPOVERFLOW", .cmd_id = 0x7e27, .syntax = g_pair_syntax, .set = probe_appoverflow_cmd },
    { .name = "ISOBIZLENGTH", .cmd_id = 0x7e28, .syntax = g_pair_syntax, .set = probe_bizlength_cmd },
    { .name = "ISOBIZWIDE", .cmd_id = 0x7e29, .syntax = g_pair_syntax, .set = probe_bizwide_cmd },
    { .name = "ISOBIZSENSOR", .cmd_id = 0x7e2a, .syntax = g_pair_syntax, .set = probe_bizsensor_cmd },
    { .name = "ISOBIZBURST", .cmd_id = 0x7e2b, .syntax = g_pair_syntax, .set = probe_bizburst_cmd },
    { .name = "ISOBIZSUSTAIN", .cmd_id = 0x7e2c, .syntax = g_pair_syntax, .set = probe_bizsustain_cmd },
    { .name = "ISOBIZRECOVER", .cmd_id = 0x7e2d, .syntax = g_pair_syntax, .set = probe_bizrecover_cmd },
    { .name = "ISOBIZOVERFLOW", .cmd_id = 0x7e2e, .syntax = g_pair_syntax, .set = probe_bizoverflow_cmd },
    { .name = "ISOBIZFRAGMENT", .cmd_id = 0x7e2f, .syntax = g_pair_syntax, .set = probe_bizfragment_cmd },
    { .name = "ISOBIZRTT", .cmd_id = 0x7e30, .syntax = g_pair_syntax, .set = probe_bizrtt_cmd },
    { .name = "ISOBIZBURSTPACED", .cmd_id = 0x7e31, .syntax = g_pair_syntax, .set = probe_bizburstpaced_cmd },
    { .name = "ISOBIZSTALE", .cmd_id = 0x7e32, .syntax = g_pair_syntax, .set = probe_bizstale_cmd },
    { .name = "ISOBIZWRAP", .cmd_id = 0x7e33, .syntax = g_pair_syntax, .set = probe_bizwrap_cmd }
};

static int probe_task(void *arg)
{
    (void)arg;
    osal_msleep(3000);
    osal_printk("\r\n[ISO] BOOT %s\r\n", PROBE_ID);
    osal_printk("[ISO] commands ISOSTAT ISOBASE ISOTRACE ISOROM ISORES ISOSCAN ISOLISTEN ISOCONNECT\r\n");
    errcode_t r = uapi_at_cmd_table_register(g_probe_commands,
        sizeof(g_probe_commands) / sizeof(g_probe_commands[0]), 0);
    osal_printk("[ISO] register_at=0x%x\r\n", r);
    osal_printk("[ISO] APP_RX_INIT status=%d\r\n", ws63_iob_rx_init(probe_app_receive, NULL));
    static sle_announce_seek_callbacks_t cb = {
        .sle_enable_cb = probe_enable_cb,
        .announce_enable_cb = probe_adv_start_cb,
        .announce_disable_cb = probe_adv_stop_cb,
        .seek_enable_cb = probe_seek_start_cb,
        .seek_disable_cb = probe_seek_stop_cb,
        .seek_result_cb = probe_seek_result_cb
    };
    r = sle_announce_seek_register_callbacks(&cb);
    osal_printk("[ISO] register_sle=0x%x\r\n", r);
    static sle_connection_callbacks_t conn_cb = { .connect_state_changed_cb = probe_connection_cb };
    errcode_t conn_r = sle_connection_register_callbacks(&conn_cb);
    osal_printk("[ISO] register_connection=0x%x\r\n", conn_r);
    if (r == 0) {
        r = enable_sle();
        osal_printk("[ISO] enable_request=0x%x\r\n", r);
        if (r == 0) { (void)probe_wait(&g_enable_done); }
    }
    if (g_enable_done != 0 && g_enable_status == 0) { probe_hook(); }
    probe_status();
    /* Remain idle after boot; active RF baseline is an explicit command. */
    for (;;) {
        if (g_enable_done != 0 && g_enable_status == 0 && g_hooked == 0) { probe_hook(); }
        uint32_t command = g_request;
        if (command == 1) { probe_status(); }
        if (command == 2) { probe_baseline(); }
        if (command == 3) { probe_dump_trace(); }
        if (command == 4) { probe_rom(); }
        if (command == 5) { probe_resources(); }
        if (command == 6) { probe_scan(); }
        if (command == 7) { probe_listen(); }
        if (command == 8) { probe_connect(); }
        if (command == 11 || (command >= 13 && command <= 16)) { probe_iob_candidate(command != 11, command >= 14, command == 15, command == 16, 0); }
        if (command >= 20 && command <= 36) { probe_iob_candidate(1, 1, 1, 0, command - 19); }
        if (command == 12) { probe_pair_prepare(); }
        if (command >= 17 && command <= 19) { probe_imb_candidate(command == 18, command == 19); }
        if (command == 9 || command == 10) {
            sle_addr_t addr = { .type = 0, .addr = {0x02, 0x63, 0x00, 0x00, 0x00, 0x00} };
            addr.addr[5] = command - 8;
            errcode_t status = sle_set_local_addr(&addr);
            g_peer_valid = 0;
            osal_printk("[ISO] NODE=%u set_addr=0x%x\r\n", command - 8, status);
        }
        if (command != 0) {
            osal_printk("[ISO] COMMAND %u DONE\r\n", command);
            g_request = 0;
        }
        osal_msleep(50);
    }
    return 0;
}

static void probe_entry(void)
{
    /* app_run executes before osKernelStart. PriSet can reschedule even here;
     * use the same create/set-priority critical section as main_initialise. */
    osal_kthread_lock();
    osal_task *task = osal_kthread_create(probe_task, NULL, "iso_probe", 0x1800);
    if (task != NULL) {
        (void)osal_kthread_set_priority(task, 25);
        osal_kfree(task);
    }
    osal_kthread_unlock();
}
app_run(probe_entry);
#endif
