/* Local WS63 controller ABI adapter. This is a task-context delivery path,
 * independent of iso_probe's diagnostic snapshots. See iob-host-abi-notes.txt.
 * Native callbacks retain sole ownership of RX descriptors and EM buffers.
 * We copy accepted content before the native content stub releases it, then
 * deliver owned copies from a bounded queue. No allocation/application work
 * occurs in the controller callback. No foreign SDK struct layout is reused. */
#include "ws63_iob_rx.h"
#include "soc_osal.h"
#include <stddef.h>

#define EM_BASE 0x49010000u
#define SED_BYTES 196u
#define RX_BYTES 72u
#define MAX_LINKS 16u

typedef int (*native_event_callback)(uint32_t event, void *env, const uint16_t *info);
typedef struct {
    void *env;
    native_event_callback original;
    uint32_t generation;
    uint8_t attached;
    uint8_t tracking, have_reference, pending_window;
    uint16_t reference_counter, reference_fine, sample_counter, sample_fine;
    uint16_t last_update, apply_counter, desired_window;
    uint32_t reference_coarse, sample_coarse;
    ws63_iob_sync_stats sync;
    uint32_t schedule_coarse;
    uint16_t schedule_counter, tracking_width;
    uint8_t have_schedule, inject_phase, inject_timestamp;
    uint32_t trace_count;
    ws63_iob_sync_trace trace[80];
} rx_binding;

extern int evt_sched_update_acl_param_with_instant(const uint32_t *parameters);
extern void *evt_task_comm_env_get(uint16_t handle);
extern uint8_t em_get_sed_type(uint16_t handle);
extern uint8_t em_get_gle_rx_desc(void);
extern uint8_t em_get_gle_next_rx_desc(uint8_t index);
extern uint16_t em_get_rx_buff_offset(uint8_t index);
extern uint16_t evt_task_gle_get_rx_length(uint16_t handle, uint8_t index);
extern uint32_t g_em_size;
extern uint16_t g_em_comm_sed_offset, g_em_gle_rx_desc_offset, g_em_comm_rx_buff_size;
extern uint8_t g_em_gle_rx_desc_count, g_em_comm_rx_buff_count, g_max_nb_active_link;

static rx_binding g_bindings[MAX_LINKS];
static ws63_iob_rx_message g_messages[WS63_IOB_RX_CAPACITY];
static ws63_iob_rx_stats g_stats;
static uint32_t g_head, g_tail, g_generation;
static osal_semaphore g_wake;
static osal_task *g_worker;
static ws63_iob_rx_callback g_callback;
static void *g_context;
static void (*g_idle_callback)(void *);
static uint8_t g_idle_pending, g_idle_busy;

static uint32_t rx_guards(const ws63_iob_rx_message *message)
{
    if (message->guard_before != 0x63b17a5u || message->guard_after != 0xc0feba5eu ||
        message->length > WS63_IOB_RX_MAX_PAYLOAD) { return 1; }
    for (uint32_t i = message->length; i < WS63_IOB_RX_MAX_PAYLOAD; ++i) {
        if (message->payload[i] != 0xa7) { return 1; }
    }
    return 0;
}

static int rx_worker(void *unused)
{
    (void)unused;
    for (;;) {
        if (osal_sem_down(&g_wake) != 0) { continue; }
        unsigned int key = osal_irq_lock();
        if (g_stats.used == 0) {
            void (*idle)(void *) = g_stats.attached && g_idle_pending ? g_idle_callback : NULL;
            g_idle_pending = 0;
            g_idle_busy = idle != NULL;
            osal_irq_restore(key);
            if (idle) { idle(g_context); }
            key = osal_irq_lock(); g_idle_busy = 0; osal_irq_restore(key);
            continue;
        }
        const ws63_iob_rx_message *message = &g_messages[g_tail];
        osal_irq_restore(key);
        /* used includes this in-flight slot, so an ISR cannot overwrite it. */
        uint32_t guards = rx_guards(message);
        int in_irq = osal_in_interrupt();
        if (!in_irq) { g_callback(message, g_context); }
        guards += rx_guards(message);
        key = osal_irq_lock();
        g_stats.guard_errors += guards;
        if (in_irq) { g_stats.callback_in_irq++; }
        else { g_stats.delivered++; }
        g_tail = (g_tail + 1) % WS63_IOB_RX_CAPACITY;
        g_stats.used--;
        osal_irq_restore(key);
    }
    return 0;
}

int ws63_iob_rx_set_idle_callback(void (*callback)(void *))
{
    if (osal_in_interrupt()) { return -1; }
    unsigned int key = osal_irq_lock();
    if (g_stats.attached || g_stats.used || g_idle_busy) { osal_irq_restore(key); return -2; }
    g_idle_callback = callback; g_idle_pending = 0;
    osal_irq_restore(key);
    return 0;
}

int ws63_iob_rx_init(ws63_iob_rx_callback callback, void *context)
{
    if (!callback || g_worker || osal_in_interrupt()) { return -1; }
    g_callback = callback;
    g_context = context;
    if (osal_sem_init(&g_wake, 0) != 0) { return -2; }
    g_worker = osal_kthread_create(rx_worker, NULL, "iob_rx_host", 0x1000);
    if (!g_worker) { osal_sem_destroy(&g_wake); return -3; }
    return 0;
}

/* 30-bit native coarse clock wraps at125us ticks; convert signed difference
 * before multiplication/modulo, as with the paired ACB clock measurement. */
static int32_t sync_elapsed_us(uint32_t newer, uint16_t fine, uint32_t older, uint16_t old_fine)
{
    int32_t ticks = (int32_t)((newer - older) << 2) >> 2;
    return ticks * 125 + (int32_t)fine - old_fine;
}
static void sync_observe(rx_binding *binding, uint32_t coarse, uint16_t fine, uint16_t counter)
{
    if (!binding->tracking) { return; }
    if (fine > 125) { binding->sync.invalid_time++; return; }
    if (binding->have_reference) {
        uint16_t delta = counter - binding->reference_counter;
        if (delta < 1024) {
            int32_t innovation = sync_elapsed_us(coarse, fine, binding->reference_coarse, binding->reference_fine) -
                (int32_t)delta * 10000 - (int32_t)delta * binding->sync.drift_ppm / 100;
            /* Reject stale/inconsistent timestamps for the anchor as well as
             * the rate estimate. Never replace a trusted reference on outlier. */
            if (innovation < -1000 || innovation > 1000) {
                binding->sync.invalid_time++; binding->sync.innovation_us = innovation; return;
            }
        }
        uint16_t periods = counter - binding->sample_counter;
        if (periods >= 16 && periods < 256) {
            int32_t nominal = periods * 10000;
            int32_t error = sync_elapsed_us(coarse, fine, binding->sample_coarse, binding->sample_fine) - nominal;
            binding->sync.innovation_us = error;
            if (error >= -nominal / 1000 && error <= nominal / 1000) {
                /* <=1000ppm outlier gate. Low-pass rate; anchors still use
                 * every newly accepted packet, including empty controller PDUs. */
                int32_t ppm = error * 100 / periods;
                binding->sync.drift_ppm = (binding->sync.drift_ppm * 3 + ppm) / 4;
            } else { binding->sync.invalid_time++; }
            binding->sample_coarse = coarse; binding->sample_fine = fine; binding->sample_counter = counter;
        } else if (periods >= 256) {
            binding->sample_coarse = coarse; binding->sample_fine = fine; binding->sample_counter = counter;
        }
    } else {
        binding->sample_coarse = coarse; binding->sample_fine = fine; binding->sample_counter = counter;
    }
    if (binding->sync.state == 3) { binding->sync.reacquired++; }
    binding->have_reference = 1;
    binding->reference_coarse = coarse; binding->reference_fine = fine; binding->reference_counter = counter;
    binding->sync.observations++;
    binding->sync.state = binding->sync.observations >= 8 ? 2 : 1;
    binding->sync.last_counter = counter;
}
static void sync_event(rx_binding *binding, uint32_t event, uint8_t *env, const uint16_t *info)
{
    if (!binding->tracking || !info) { return; }
    uint16_t counter = info[4];
    if (event == 5) {
        uint32_t coarse = *(const uint32_t *)info;
        uint16_t handle = *(const uint16_t *)(env + 40);
        volatile uint16_t *sed = (volatile uint16_t *)(uintptr_t)(EM_BASE + g_em_comm_sed_offset + handle * SED_BYTES);
        binding->sync.scheduled_events++;
        if (binding->have_schedule) {
            if (counter < binding->schedule_counter && (uint16_t)(counter - binding->schedule_counter) < 1024) {
                binding->sync.event_counter_wraps++;
            }
            uint32_t expected = (binding->schedule_coarse + (uint16_t)(counter - binding->schedule_counter) * 80u) & 0x3fffffff;
            int32_t shift = (int32_t)((coarse - expected) << 2) >> 2;
            /* Native ACB refresh_clkoff_according_ts and IMB next-time path
             * compensate a coarse-anchor change with the opposite clock-offset
             * change. Keep env and hardware SED coherent before native TX setup. */
            if (shift) {
                uint32_t offset = (*(const uint32_t *)(env + 84) - shift) & 0x3fffffff;
                *(uint32_t *)(env + 84) = offset;
                sed[80] = (uint16_t)offset;
                sed[81] = (sed[81] & 0xc000) | (uint16_t)(offset >> 16);
                binding->sync.clock_adjustments++;
                binding->sync.clock_shift += shift;
            }
        }
        *(uint16_t *)(env + 72) = info[5] % 125;
        binding->schedule_coarse = coarse; binding->schedule_counter = counter; binding->have_schedule = 1;
    }
    if (event == 5 && binding->pending_window && (uint16_t)(counter - binding->apply_counter) < 0x8000) {
        uint16_t handle = *(const uint16_t *)(env + 40);
        volatile uint16_t *window = (volatile uint16_t *)(uintptr_t)(EM_BASE + g_em_comm_sed_offset + handle * SED_BYTES + 20);
        *window = (*window & 0x4000) | 0x8000 | (binding->desired_window / 125); /* preserved coarse window encoding */
        binding->sync.window_us = binding->desired_window;
        binding->pending_window = 0;
    }
    if (event == 5 && counter >= 16 && binding->trace_count < ((binding->sync.phase_injections || binding->sync.stale_injected) ? 80u : 12u)) {
        ws63_iob_sync_trace *trace = &binding->trace[binding->trace_count++];
        uint16_t handle = *(const uint16_t *)(env + 40);
        trace->event = event; trace->counter = counter;
        trace->coarse = *(const uint32_t *)info; trace->fine = info[5];
        trace->rx_coarse = binding->reference_coarse; trace->rx_fine = binding->reference_fine;
        trace->rx_counter = binding->reference_counter;
        trace->window_word = *(const volatile uint16_t *)(uintptr_t)(EM_BASE + g_em_comm_sed_offset + handle * SED_BYTES + 20);
    }
    if ((event != 8 && event != 9) || !binding->have_reference) { return; }
    uint16_t gap = counter - binding->reference_counter;
    if (gap > binding->sync.max_gap) { binding->sync.max_gap = gap; }
    if (gap >= 32 && binding->sync.state != 3) {
        binding->sync.state = 3; binding->sync.losses++;
        binding->inject_phase = 0; /* recovery re-centers from last trusted timestamp */
    }
    if ((uint16_t)(counter - binding->last_update) < 16 || binding->pending_window) { return; }
    uint16_t width = binding->sync.state == 2 ? binding->tracking_width : 1000;
    uint16_t instant = counter + 4;
    uint16_t periods = instant - binding->reference_counter;
    if (periods >= 1024) { return; } /* bounded holdover10.24s; needs fresh acquisition */
    int32_t advance_us = periods * 10000 + (int32_t)periods * binding->sync.drift_ppm / 100 - width / 2;
    if (binding->inject_phase) { advance_us += 1500; }
    int32_t fine = binding->reference_fine + advance_us;
    uint32_t coarse = (binding->reference_coarse + fine / 125) & 0x3fffffff;
    fine %= 125;
    if (fine < 0) { fine += 125; coarse = (coarse - 1) & 0x3fffffff; }
    uint32_t update[4] = {*(const uint32_t *)env, *(const uint32_t *)(env + 100), coarse,
                         (uint32_t)fine | ((uint32_t)instant << 16)};
    if ((binding->sync.phase_injections || binding->sync.stale_injected) && binding->trace_count < 80) {
        ws63_iob_sync_trace *trace = &binding->trace[binding->trace_count++];
        trace->event = 9; trace->counter = instant; trace->coarse = coarse; trace->fine = fine;
        trace->rx_coarse = binding->reference_coarse; trace->rx_fine = binding->reference_fine;
        trace->rx_counter = binding->reference_counter; trace->window_word = width;
    }
    int status = evt_sched_update_acl_param_with_instant(update);
    binding->last_update = counter;
    if (status == 0) {
        binding->sync.updates++;
        binding->apply_counter = instant; binding->desired_window = width; binding->pending_window = 1;
    } else { binding->sync.update_errors++; }
}

static void rx_copy(uint16_t handle, rx_binding *binding, uint32_t count, uint16_t counter)
{
    if (count > g_em_gle_rx_desc_count) { g_stats.malformed++; return; }
    uint8_t index = em_get_gle_rx_desc();
    for (uint32_t n = 0; n < count; ++n) {
        uint32_t offset = g_em_gle_rx_desc_offset + RX_BYTES * index;
        if (index >= g_em_gle_rx_desc_count || offset + RX_BYTES > g_em_size) {
            g_stats.malformed++; break;
        }
        const volatile uint8_t *rx = (const volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
        uint16_t status = *(const volatile uint16_t *)(rx + 2);
        /* Exact local process_rx_desc predicate, including ignored bit 6. */
        if (!(status & 0x8000)) { g_stats.malformed++; } /* ROM-owned RXPD required */
        else if (status & 0x3b3f) { g_stats.errors++; }
        else {
            uint32_t coarse = *(const volatile uint16_t *)(rx + 18) |
                ((uint32_t)(*(const volatile uint16_t *)(rx + 20) & 0x3fff) << 16);
            uint16_t fine = 125 - (*(const volatile uint16_t *)(rx + 16) & 0x3ff);
            if (binding->inject_timestamp) {
                binding->inject_timestamp = 0;
                ws63_iob_sync_stats *s = &binding->sync;
                uint32_t before_invalid = s->invalid_time, before_observations = s->observations;
                uint16_t before_fine = binding->reference_fine;
                s->stale_injected++; s->stale_counter = counter;
                s->stale_actual_coarse = coarse; s->stale_fault_coarse = (coarse - 1280) & 0x3fffffff;
                s->stale_before_coarse = binding->reference_coarse; s->stale_before_counter = binding->reference_counter;
                sync_observe(binding, s->stale_fault_coarse, fine, counter);
                s->stale_after_coarse = binding->reference_coarse; s->stale_after_counter = binding->reference_counter;
                if (s->invalid_time == before_invalid + 1 && s->observations == before_observations) { s->stale_rejected++; }
                if (s->stale_before_coarse == s->stale_after_coarse && s->stale_before_counter == s->stale_after_counter &&
                    before_fine == binding->reference_fine) { s->stale_preserved++; }
            } else { sync_observe(binding, coarse, fine, counter); }
            uint16_t length = evt_task_gle_get_rx_length(handle, index);
            if (length == 0) { g_stats.empty++; }
            else {
                uint32_t buffer_offset = rx[34] < g_em_comm_rx_buff_count ? em_get_rx_buff_offset(rx[34]) : g_em_size;
                g_stats.accepted++;
                if (length > WS63_IOB_RX_MAX_PAYLOAD || length > g_em_comm_rx_buff_size ||
                    buffer_offset + length > g_em_size) { g_stats.malformed++; }
                else if (g_stats.used == WS63_IOB_RX_CAPACITY) { g_stats.overflow++; }
                else {
                    ws63_iob_rx_message *message = &g_messages[g_head];
                    message->guard_before = 0x63b17a5u;
                    message->guard_after = 0xc0feba5eu;
                    for (uint32_t j = length; j < WS63_IOB_RX_MAX_PAYLOAD; ++j) { message->payload[j] = 0xa7; }
                    message->generation = binding->generation;
                    message->handle = handle;
                    message->length = length;
                    message->status = status;
                    message->event_counter = counter;
                    message->coarse = *(const volatile uint16_t *)(rx + 18) |
                        ((uint32_t)(*(const volatile uint16_t *)(rx + 20) & 0x3fff) << 16);
                    message->fine = 125 - (*(const volatile uint16_t *)(rx + 16) & 0x3ff);
                    const volatile uint8_t *payload = (const volatile uint8_t *)(uintptr_t)(EM_BASE + buffer_offset);
                    for (uint32_t j = 0; j < length; ++j) { message->payload[j] = payload[j]; }
                    g_head = (g_head + 1) % WS63_IOB_RX_CAPACITY;
                    g_stats.used++;
                    g_stats.queued++;
                    if (g_stats.used > g_stats.high_water) { g_stats.high_water = g_stats.used; }
                    osal_sem_up(&g_wake);
                }
            }
        }
        index = em_get_gle_next_rx_desc(index);
    }
}

static int rx_event(uint32_t event, void *env, const uint16_t *info)
{
    const uint8_t *e = env;
    uint16_t handle = *(const uint16_t *)(e + 40);
    if (handle >= MAX_LINKS) { return -1; }
    rx_binding *binding = &g_bindings[handle];
    native_event_callback original = binding->original;
    unsigned int key = osal_irq_lock();
    if (binding->attached && binding->env == env && e[6] == 0x83 &&
        (event == 10 || ((event == 8 || event == 9) && e[7] != 0))) {
        uint32_t offset = g_em_comm_sed_offset + SED_BYTES * handle;
        if (offset + SED_BYTES <= g_em_size) {
            const volatile uint8_t *sed = (const volatile uint8_t *)(uintptr_t)(EM_BASE + offset);
            uint32_t count = event == 10 ? *(const volatile uint16_t *)(sed + 4) >> 12 :
                (uint8_t)(sed[85] - e[46]);
            rx_copy(handle, binding, count, info ? info[4] : 0);
        } else { g_stats.malformed++; }
    }
    if (event == 5 && binding->attached && binding->env == env) { sync_event(binding, event, env, info); }
    osal_irq_restore(key);
    /* Original handler advances/frees RX exactly once, including overflow and
     * malformed application-copy cases. Never retain an EM pointer in queue. */
    int result = original ? original(event, env, info) : -1;
    key = osal_irq_lock();
    if (event != 5 && binding->attached && binding->env == env) { sync_event(binding, event, env, info); }
    /* Wake task-side timeout processing during silence. Never run it in IRQ. */
    if (event == 9 && binding->attached && g_idle_callback && !g_idle_pending && !g_stats.used) {
        g_idle_pending = 1;
        osal_sem_up(&g_wake);
    }
    osal_irq_restore(key);
    return result;
}

int ws63_iob_rx_attach(uint16_t handle)
{
    if (!g_worker || handle >= MAX_LINKS || handle >= g_max_nb_active_link) { return -1; }
    unsigned int key = osal_irq_lock();
    uint8_t *env = evt_task_comm_env_get(handle);
    rx_binding *binding = &g_bindings[handle];
    if (!env || env[6] != 0x83 || em_get_sed_type(handle) != 9 || binding->attached ||
        !*(native_event_callback *)(env + 8)) { osal_irq_restore(key); return -2; }
    rx_binding empty = {0};
    *binding = empty;
    binding->env = env;
    binding->original = *(native_event_callback *)(env + 8);
    binding->generation = ++g_generation;
    binding->attached = 1;
    g_stats.attached++;
    g_stats.generation = g_generation;
    *(native_event_callback *)(env + 8) = rx_event;
    osal_irq_restore(key);
    return 0;
}

int ws63_iob_rx_detach(uint16_t handle, uint32_t timeout_ms)
{
    if (handle >= MAX_LINKS || osal_in_interrupt() || evt_task_comm_env_get(handle)) { return -1; }
    for (uint32_t elapsed = 0; elapsed <= timeout_ms; elapsed += 10) {
        unsigned int key = osal_irq_lock();
        if (g_stats.used == 0 && !g_idle_busy) {
            g_idle_pending = 0;
            if (g_bindings[handle].attached) { g_stats.attached--; }
            g_bindings[handle].attached = 0;
            g_bindings[handle].env = NULL;
            g_bindings[handle].original = NULL;
            osal_irq_restore(key);
            return 0;
        }
        osal_irq_restore(key);
        osal_msleep(10);
    }
    return -2;
}

int ws63_iob_rx_reset_stats(void)
{
    unsigned int key = osal_irq_lock();
    if (g_stats.used || g_stats.attached || g_idle_busy) { osal_irq_restore(key); return -1; }
    ws63_iob_rx_stats empty = {0};
    g_stats = empty;
    osal_irq_restore(key);
    return 0;
}

void ws63_iob_rx_get_stats(ws63_iob_rx_stats *stats)
{
    if (!stats) { return; }
    unsigned int key = osal_irq_lock();
    *stats = g_stats;
    osal_irq_restore(key);
}

int ws63_iob_rx_enable_tracking(uint16_t handle, uint16_t tracking_window_us)
{
    if (handle >= MAX_LINKS || tracking_window_us < 250 || tracking_window_us > 1000 || tracking_window_us % 125) { return -1; }
    unsigned int key = osal_irq_lock();
    rx_binding *binding = &g_bindings[handle];
    const uint8_t *env = binding->env;
    if (!binding->attached || !env || env[42] != 1 || *(const uint32_t *)(env + 100) != 80) {
        osal_irq_restore(key); return -2;
    }
    binding->tracking_width = tracking_window_us;
    binding->tracking = 1; binding->sync.state = 1; binding->sync.window_us = 1000;
    osal_irq_restore(key);
    return 0;
}
void ws63_iob_rx_get_sync(uint16_t handle, ws63_iob_sync_stats *stats)
{
    if (handle >= MAX_LINKS || !stats) { return; }
    unsigned int key = osal_irq_lock();
    *stats = g_bindings[handle].sync;
    osal_irq_restore(key);
}

int ws63_iob_rx_get_sync_trace(uint16_t handle, uint32_t index, ws63_iob_sync_trace *trace)
{
    if (handle >= MAX_LINKS || !trace) { return -1; }
    unsigned int key = osal_irq_lock();
    if (index >= g_bindings[handle].trace_count) { osal_irq_restore(key); return -2; }
    *trace = g_bindings[handle].trace[index];
    osal_irq_restore(key);
    return 0;
}

int ws63_iob_rx_inject_phase_loss(uint16_t handle)
{
    if (handle >= MAX_LINKS || osal_in_interrupt()) { return -1; }
    unsigned int key = osal_irq_lock();
    rx_binding *binding = &g_bindings[handle];
    if (!binding->attached || !binding->tracking || binding->sync.state != 2 || binding->inject_phase) {
        osal_irq_restore(key); return -2;
    }
    binding->trace_count = 0;
    binding->inject_phase = 1;
    binding->sync.phase_injections++;
    osal_irq_restore(key);
    return 0;
}

int ws63_iob_rx_inject_stale_timestamp(uint16_t handle)
{
    if (handle >= MAX_LINKS || osal_in_interrupt()) { return -1; }
    unsigned int key = osal_irq_lock();
    rx_binding *binding = &g_bindings[handle];
    if (!binding->attached || !binding->tracking || binding->sync.state != 2 ||
        binding->inject_timestamp || binding->sync.stale_injected) { osal_irq_restore(key); return -2; }
    binding->trace_count = 0;
    binding->inject_timestamp = 1;
    osal_irq_restore(key);
    return 0;
}
