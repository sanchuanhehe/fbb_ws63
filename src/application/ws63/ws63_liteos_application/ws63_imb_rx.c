/* Opt-in local WS63 ABI repair, not a standard Host ISO API.
 * IMB ISR queues a six-byte FSM payload. Its task handler calls
 * hci_gle_rx_icb_data(msg, SDU_length+4) and returns2 (ownership transferred).
 * Local pack_msg_ptr does not support type0xa4: it frees the FSM message but
 * leaves its RX descriptor held. Intercept only our explicitly attached IMB.
 * Copy payload, release descriptor/EM and FSM message once, then deliver the
 * owned copy on a separate bounded worker. Never forward this message twice.
 */
#include "ws63_imb_rx.h"
#include "soc_osal.h"
#include <stddef.h>
#define EM_BASE 0x49010000u
extern int __real_hci_gle_rx_icb_data(void *message, uint16_t length);
extern void *evt_task_comm_env_get(uint16_t head);
extern uint16_t em_get_rx_buff_offset(uint8_t index);
extern uint16_t evt_task_gle_get_rx_length(uint16_t head, uint8_t index);
extern void em_free_gle_rx_desc(uint8_t index);
extern void fsm_msg_buf_free(void *payload);
extern uint32_t g_em_size;
extern uint16_t g_em_gle_rx_desc_offset, g_em_comm_rx_buff_size;
extern uint8_t g_em_gle_rx_desc_count, g_em_comm_rx_buff_count;
static ws63_imb_rx_message g_slots[WS63_IMB_RX_CAPACITY];
static ws63_imb_rx_stats g_stats;
static osal_semaphore g_wake;
static osal_task *g_worker;
static ws63_imb_rx_callback g_callback;
static void *g_context;
static uint32_t g_head, g_tail, g_generation;
static uint16_t g_handle;

static uint32_t guards(const ws63_imb_rx_message *message)
{
    if (message->guard_before != 0x63b17a5u || message->guard_after != 0xc0feba5eu ||
        message->length > WS63_IMB_RX_MAX_PAYLOAD) { return 1; }
    for (uint32_t i = message->length; i < WS63_IMB_RX_MAX_PAYLOAD; ++i) {
        if (message->payload[i] != 0xa7) { return 1; }
    }
    return 0;
}
static int worker(void *unused)
{
    (void)unused;
    for (;;) {
        if (osal_sem_down(&g_wake) != 0) { continue; }
        unsigned int key = osal_irq_lock();
        if (!g_stats.used) { osal_irq_restore(key); continue; }
        const ws63_imb_rx_message *message = &g_slots[g_tail];
        osal_irq_restore(key);
        uint32_t errors = guards(message);
        int irq = osal_in_interrupt();
        if (!irq) { g_callback(message, g_context); }
        errors += guards(message);
        key = osal_irq_lock();
        g_stats.guard_errors += errors;
        if (irq) { g_stats.callback_in_irq++; } else { g_stats.delivered++; }
        g_tail = (g_tail + 1) % WS63_IMB_RX_CAPACITY;
        g_stats.used--;
        osal_irq_restore(key);
    }
    return 0;
}
int ws63_imb_rx_init(ws63_imb_rx_callback callback, void *context)
{
    if (!callback || g_worker || osal_in_interrupt()) { return -1; }
    g_callback = callback; g_context = context;
    if (osal_sem_init(&g_wake, 0)) { return -2; }
    g_worker = osal_kthread_create(worker, NULL, "imb_rx_host", 0x1000);
    if (!g_worker) { osal_sem_destroy(&g_wake); return -3; }
    return 0;
}
int ws63_imb_rx_attach(uint16_t head)
{
    if (!g_worker || osal_in_interrupt()) { return -1; }
    unsigned int key = osal_irq_lock();
    const uint8_t *env = evt_task_comm_env_get(head);
    if (g_stats.attached || g_stats.used || !env || env[6] != 0x91) {
        osal_irq_restore(key); return -2;
    }
    ws63_imb_rx_stats empty = {0}; g_stats = empty;
    g_handle = head; g_generation++; g_head = g_tail = 0; g_stats.attached = 1;
    osal_irq_restore(key);
    return 0;
}
int ws63_imb_rx_detach(uint16_t head, uint32_t timeout_ms)
{
    if (osal_in_interrupt() || head != g_handle || evt_task_comm_env_get(head)) { return -1; }
    for (uint32_t elapsed = 0; elapsed <= timeout_ms; elapsed += 10) {
        unsigned int key = osal_irq_lock();
        if (!g_stats.used) { g_stats.attached = 0; osal_irq_restore(key); return 0; }
        osal_irq_restore(key); osal_msleep(10);
    }
    return -2;
}
void ws63_imb_rx_get_stats(ws63_imb_rx_stats *stats)
{
    if (!stats) { return; }
    unsigned int key = osal_irq_lock(); *stats = g_stats; osal_irq_restore(key);
}
int __wrap_hci_gle_rx_icb_data(void *message, uint16_t transport_length)
{
    uint8_t *msg = message;
    uint16_t head = *(uint16_t *)(msg + 12);
    if (!g_stats.attached || head != g_handle) {
        return __real_hci_gle_rx_icb_data(message, transport_length);
    }
    uint8_t index = msg[24];
    uint16_t length = *(uint16_t *)(msg + 22);
    uint32_t offset = g_em_gle_rx_desc_offset + 72u * index;
    uint32_t queued = 0;
    unsigned int key = osal_irq_lock();
    g_stats.messages++;
    if (index < g_em_gle_rx_desc_count && offset + 72 <= g_em_size) {
        const volatile uint16_t *rx = (const volatile uint16_t *)(uintptr_t)(EM_BASE + offset);
        uint16_t status = rx[1];
        uint8_t buffer = *((const volatile uint8_t *)rx + 34);
        uint32_t data_offset = buffer < g_em_comm_rx_buff_count ? em_get_rx_buff_offset(buffer) : g_em_size;
        uint32_t valid = (status & 0x8000) && !(status & 0x3b3f) &&
            buffer < g_em_comm_rx_buff_count && length <= WS63_IMB_RX_MAX_PAYLOAD &&
            (uint32_t)length + 2 <= g_em_comm_rx_buff_size && data_offset + length + 2 <= g_em_size &&
            transport_length == (uint32_t)length + 4 &&
            evt_task_gle_get_rx_length(head, index) == (uint32_t)length + 2;
        if (!valid) { g_stats.malformed++; }
        else if (g_stats.used == WS63_IMB_RX_CAPACITY) { g_stats.overflow++; }
        else {
            ws63_imb_rx_message *copy = &g_slots[g_head];
            copy->guard_before = 0x63b17a5u; copy->guard_after = 0xc0feba5eu;
            copy->generation = g_generation; copy->handle = *(uint16_t *)(msg + 20) & 0xfff;
            copy->length = length;
            const volatile uint8_t *data = (const volatile uint8_t *)(uintptr_t)(EM_BASE + data_offset + 2);
            for (uint32_t i = 0; i < WS63_IMB_RX_MAX_PAYLOAD; ++i) {
                copy->payload[i] = i < length ? data[i] : 0xa7;
            }
            g_head = (g_head + 1) % WS63_IMB_RX_CAPACITY;
            g_stats.queued++; g_stats.used++;
            if (g_stats.high < g_stats.used) { g_stats.high = g_stats.used; }
            queued = 1;
        }
        /* ROM release also returns the descriptor's EM buffer. A cleared owned
         * bit indicates an invalid/double-release case: count, never free again. */
        /* Corrupt buffer indices cannot safely be passed to the ROM allocator.
         * Retain that descriptor and report the release mismatch for recovery. */
        if ((status & 0x8000) && buffer < g_em_comm_rx_buff_count) {
            em_free_gle_rx_desc(index); g_stats.released++;
        }
    } else { g_stats.malformed++; }
    osal_irq_restore(key);
    /* Native pack_msg_ptr calls this on exactly msg+20. Its caller returns2,
     * so the FSM dispatcher will not also free this transferred allocation. */
    fsm_msg_buf_free(msg + 20);
    key = osal_irq_lock(); g_stats.freed_messages++; osal_irq_restore(key);
    if (queued) { osal_sem_up(&g_wake); }
    return 0;
}
