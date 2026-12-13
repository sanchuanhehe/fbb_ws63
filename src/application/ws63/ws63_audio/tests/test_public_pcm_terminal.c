/* The owner supplies the clock, backend, opaque context and sole worker.
 * Reuse the existing host fixture without linking it into the example. */
#define main retained_audio_tests
#include "test_audio.c"
#undef main
#include "pcm_terminal.h"

static void setup_terminal(fixture *f, pcm_terminal *terminal)
{
    f->time = 1000000;
    audio_backend backend = {f, AUDIO_BACKEND_REQUIRED, 2, take, give, irq, clock_now,
                             request, transmit, notify_submit};
    audio_callbacks callbacks = pcm_terminal_callbacks(terminal);
    assert(audio_core_init(&f->core, &backend, &callbacks) == AUDIO_OK);
    terminal->context = &f->core;
}

static void drive(fixture *f, pcm_terminal *terminal, audio_state target, audio_operation expected)
{
    unsigned calls = f->request_calls;
    assert(pcm_terminal_step(terminal, target) == AUDIO_E_BUSY && terminal->waiting);
    assert(pcm_terminal_step(terminal, target) == AUDIO_E_BUSY && f->request_calls == calls);
    assert(audio_poll(&f->core) == AUDIO_OK);
    assert(f->request_calls == calls + 1 && f->core.operation == expected);
}

static void prepare(fixture *f, pcm_terminal *terminal)
{
    setup_terminal(f, terminal);
    drive(f, terminal, AUDIO_READY, AUDIO_DISCOVER);
    drive(f, terminal, AUDIO_READY, AUDIO_CONFIGURE);
    drive(f, terminal, AUDIO_READY, AUDIO_ENABLE);
    assert(pcm_terminal_step(terminal, AUDIO_READY) == AUDIO_OK);
}

static void retained_channel(void)
{
    fixture f = {0};
    pcm_terminal terminal = {0};
    prepare(&f, &terminal);
    f.hold_control = 1;
    drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
    uint8_t frame[320] = {0x63};
    uint32_t ticket = 0;
    assert(pcm_terminal_send(&terminal, frame, sizeof(frame), f.time, &ticket) == AUDIO_E_STATE);
    assert(audio_backend_complete(&f.core, f.core.generation, f.core.token, AUDIO_OK) == AUDIO_OK);
    assert(terminal.waiting && !terminal.tx.generation);
    assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_STREAMING) == AUDIO_OK);
    f.hold_control = 0;

    audio_stream_handle old_tx = terminal.tx;
    for (unsigned cycle = 0; cycle < 2; ++cycle) {
        if (cycle) {
            drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
            assert(pcm_terminal_step(&terminal, AUDIO_STREAMING) == AUDIO_OK);
            assert(terminal.tx.generation != old_tx.generation);
            assert(audio_submit(&f.core, old_tx, frame, sizeof(frame), f.time, &ticket) == AUDIO_E_STALE);
        }
        memset(frame, 0x63 + (int)cycle, sizeof(frame));
        uint8_t expected[sizeof(frame)];
        memcpy(expected, frame, sizeof(frame));
        assert(pcm_terminal_send(&terminal, frame, sizeof(frame), f.time, &ticket) == AUDIO_OK);
        memset(frame, 0, sizeof(frame));
        assert(audio_poll(&f.core) == AUDIO_OK && f.last_ticket == ticket);
        assert(!memcmp(f.copied, expected, sizeof(frame)));

        /* A distinct peer sample can outlive both the input and RX callback. */
        frame[319] = 0x80;
        assert(receive_frame(&f, 7, frame, AUDIO_TIME_LOCAL) == AUDIO_OK);
        memset(frame, 0, sizeof(frame));
        assert(audio_backend_tx_done(&f.core, terminal.tx.generation, ticket, AUDIO_E_TX_UNCONFIRMED) == AUDIO_OK);
        assert(terminal.tx_unconfirmed == cycle && terminal.received == cycle);
        assert(audio_poll(&f.core) == AUDIO_OK);
        assert(terminal.received == cycle + 1 && terminal.receive_peak == 32768);
        assert(terminal.last_ticket == ticket && terminal.tx_unconfirmed == cycle + 1);
        assert(!terminal.tx_completed && !terminal.tx_cancelled && !terminal.tx_failed);
        assert(terminal.consumed == cycle);

        drive(&f, &terminal, AUDIO_READY, AUDIO_STOP);
        assert(terminal.waiting && audio_get_state(&f.core) == AUDIO_STOPPING);
        f.time += 60000;
        assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_READY) == AUDIO_OK);
        assert(terminal.consumed == cycle + 1 && terminal.play_peak == 32768 && !terminal.missing);
        assert(!terminal.tx.generation && !terminal.rx.generation && terminal.tail_result == AUDIO_OK);
        audio_stop_status status;
        assert(audio_get_stop_status(&f.core, &status) == AUDIO_OK);
        assert(status.native_quiet && status.channel_associated && status.consumed == 1);
    }
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(pcm_terminal_step(&terminal, AUDIO_DISCONNECTED) == AUDIO_OK && f.request_calls == 8);
    audio_stats stats;
    audio_get_stats(&f.core, &stats);
    assert(stats.credits == 2 && !stats.tx_used && !stats.rx_used);
    assert(stats.submitted == 2 && stats.tx_unconfirmed == 2 && !stats.tx_completed);
    assert(stats.rx_delivered == 2 && stats.consumed == 2 && !stats.zero_filled);
}

static void silence_and_gap(void)
{
    fixture f = {0};
    pcm_terminal terminal = {0};
    prepare(&f, &terminal);
    drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
    uint8_t silence[320] = {0};
    assert(receive_frame(&f, 1, silence, AUDIO_TIME_LOCAL) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK);
    f.time += 60000;
    assert(audio_poll(&f.core) == AUDIO_OK && !terminal.play_peak);
    assert(terminal.consumed == 1 && terminal.missing == 0);
    f.time += 10000;
    assert(audio_poll(&f.core) == AUDIO_OK && !terminal.play_peak);
    assert(terminal.consumed == 1 && terminal.missing == 1 && terminal.received == 1);
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_STOP);
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(pcm_terminal_step(&terminal, AUDIO_DISCONNECTED) == AUDIO_OK);
}

static void rejected_start(void)
{
    fixture f = {0};
    pcm_terminal terminal = {0};
    prepare(&f, &terminal);
    f.control_result = AUDIO_E_SECURITY;
    drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
    assert(pcm_terminal_step(&terminal, AUDIO_STREAMING) == AUDIO_E_SECURITY);
    assert(!terminal.waiting && !terminal.tx.generation && f.request_calls == 4);
    f.control_result = AUDIO_OK;
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(pcm_terminal_step(&terminal, AUDIO_DISCONNECTED) == AUDIO_OK);
}

int main(void)
{
    retained_channel();
    silence_and_gap();
    rejected_start();
    return 0;
}
