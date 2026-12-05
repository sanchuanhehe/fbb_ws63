#include "pcm_sdu.h"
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
    audio_pcm_format invalid = fmt; invalid.interval_us = 5000;
    input(HANDLE, 0, 320, 324, 328, false);
    assert(!hi3372_pcm_sdu_bind(&b, &invalid));
    assert(hi3372_pcm_sdu_bind(&b, &fmt));
    assert(!hi3372_pcm_sdu_bind(&b, &fmt) && !hi3372_pcm_sdu_retired(generation));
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
    assert(hi3372_pcm_sdu_retired(generation) && !hi3372_pcm_sdu_bind(&b, &fmt));
    input(HANDLE, 2, 320, 324, 328, false);
    b.generation = ++generation;
    assert(hi3372_pcm_sdu_bind(&b, &fmt));
    expected_seq = 8000;
    input(HANDLE, expected_seq, 320, 324, 328, true);
    assert(hi3372_pcm_sdu_retired(generation));
    puts("Hi3372 periodic single-member SDU ingress and ownership checks passed");
}
