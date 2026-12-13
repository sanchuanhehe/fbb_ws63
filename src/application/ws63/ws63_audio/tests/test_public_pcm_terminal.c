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
    assert(pcm_terminal_step(terminal, AUDIO_READY) == AUDIO_OK && !terminal->stopped_generation);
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

        uint32_t generation = terminal.rx.generation;
        drive(&f, &terminal, AUDIO_READY, AUDIO_STOP);
        assert(terminal.waiting && audio_get_state(&f.core) == AUDIO_STOPPING && !terminal.stopped_generation);
        f.time += 60000;
        assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_READY) == AUDIO_OK);
        assert(terminal.consumed == cycle + 1 && terminal.play_peak == 32768 && !terminal.missing);
        assert(!terminal.tx.generation && !terminal.rx.generation);
        assert(terminal.stopped_generation == generation && terminal.tail_result == AUDIO_OK);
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

static void drain_timeout_then_restart(void)
{
    fixture f = {0};
    pcm_terminal terminal = {0};
    prepare(&f, &terminal);
    drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
    uint32_t generation = terminal.rx.generation;
    uint8_t frame[320] = {1};
    assert(receive_frame(&f, 1, frame, AUDIO_TIME_LOCAL) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && terminal.received == 1);
    f.hold_control = 1;
    drive(&f, &terminal, AUDIO_READY, AUDIO_STOP);
    f.time += AUDIO_STOP_DRAIN_LIMIT_US;
    assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_READY) == AUDIO_E_BUSY);
    audio_stop_status status;
    assert(audio_get_stop_status(terminal.context, &status) == AUDIO_OK && status.generation == generation);
    assert(status.phase == AUDIO_STOP_TAIL_DONE && !status.native_quiet && status.tail_result == AUDIO_E_TIMEOUT);
    assert(terminal.waiting && !terminal.stopped_generation);
    assert(audio_backend_complete(&f.core, generation, status.token, AUDIO_OK) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_READY) == AUDIO_OK);
    assert(terminal.stopped_generation == generation && terminal.tail_result == AUDIO_E_TIMEOUT);
    assert(audio_get_stop_status(terminal.context, &status) == AUDIO_OK && status.generation == generation);
    assert(status.native_quiet && status.channel_associated && status.eligible == 1);
    assert(status.cancel_after == 1 && !status.consumed && !terminal.consumed && !terminal.missing);

    /* The core keeps the previous STOP for diagnostics. The example starts fresh. */
    drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
    assert(terminal.waiting && !terminal.stopped_generation && terminal.tail_result == AUDIO_E_STATE);
    assert(audio_backend_complete(&f.core, f.core.generation, f.core.token, AUDIO_OK) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_STREAMING) == AUDIO_OK);
    f.hold_control = 0;
    assert(terminal.rx.generation != generation && !terminal.stopped_generation);
    assert(audio_get_stop_status(terminal.context, &status) == AUDIO_OK && status.generation == generation);
    assert(status.tail_result == AUDIO_E_TIMEOUT && status.restarted_us);
    generation = terminal.rx.generation;
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_STOP);
    assert(terminal.stopped_generation == generation && terminal.tail_result == AUDIO_OK);
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(pcm_terminal_step(&terminal, AUDIO_DISCONNECTED) == AUDIO_OK);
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

enum { SEND_COUNT = 5 };

typedef struct {
    audio_stream_handle stream;
    uint32_t ticket;
    audio_result result;
    bool seen;
} send_record;

static void record_retirement(void *user, audio_stream_handle stream, uint32_t ticket, audio_result result)
{
    send_record *records = user;
    for (unsigned i = 0; i < SEND_COUNT; ++i) {
        send_record *r = &records[i];
        if (r->ticket != ticket || r->stream.generation != stream.generation) continue;
        assert(ticket && !r->seen && r->stream.id == stream.id);
        r->seen = true;
        r->result = result;
        return;
    }
    assert(0 && "unexpected retirement");
}

static void admission_and_retirement(void)
{
    fixture f = {0};
    send_record sends[SEND_COUNT] = {0};
    pcm_terminal t = {.retired = record_retirement, .retired_user = sends};
    prepare(&f, &t);
    drive(&f, &t, AUDIO_STREAMING, AUDIO_START);
    for (unsigned i = 0; i < 4; ++i) sends[i].stream = t.tx;
    uint8_t frame[320] = {1};
    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time, &sends[0].ticket) == AUDIO_OK);
    frame[0] = 2;
    assert(audio_poll(&f.core) == AUDIO_OK);
    const uint8_t *first = f.borrowed;
    f.time += 10000;
    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time, &sends[1].ticket) == AUDIO_OK);
    frame[0] = 3;
    assert(audio_poll(&f.core) == AUDIO_OK && first[0] == 1 && f.borrowed[0] == 2);

    /* The second completion is pending. No credit is reusable until the worker runs. */
    assert(audio_backend_tx_done(&f.core, t.tx.generation, sends[1].ticket, AUDIO_OK) == AUDIO_OK);
    uint32_t rejected = 0;
    f.time += 10000;
    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time, &rejected) == AUDIO_E_NO_CREDIT);
    assert(!sends[1].seen && f.submit_wakes == 2);
    assert(audio_poll(&f.core) == AUDIO_OK && sends[1].seen && sends[1].result == AUDIO_OK);
    assert(!sends[0].seen && first[0] == 1);

    /* An immediate deadline rejection has no callback. A queued expiry has one. */
    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time - 100000, &rejected) == AUDIO_E_TIMEOUT);
    f.time += 10000;
    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time, &sends[2].ticket) == AUDIO_OK);
    assert(audio_backend_tx_done(&f.core, t.tx.generation, sends[0].ticket, AUDIO_E_TX_UNCONFIRMED) == AUDIO_OK);
    f.time += 100000;
    assert(audio_poll(&f.core) == AUDIO_OK && f.transmit_calls == 2);
    assert(sends[0].seen && sends[0].result == AUDIO_E_TX_UNCONFIRMED);
    assert(sends[2].seen && sends[2].result == AUDIO_E_TIMEOUT && t.tx_expired == 1 && !t.tx_failed);

    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time, &sends[3].ticket) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && !sends[3].seen);
    drive(&f, &t, AUDIO_READY, AUDIO_STOP);
    assert(sends[3].seen && sends[3].result == AUDIO_E_CANCELLED);
    drive(&f, &t, AUDIO_STREAMING, AUDIO_START);
    sends[4].stream = t.tx;
    assert(t.tx.generation != sends[3].stream.generation);
    assert(audio_backend_tx_done(&f.core, sends[3].stream.generation, sends[3].ticket, AUDIO_OK) == AUDIO_E_STALE);
    f.transmit_result = AUDIO_E_NO_CREDIT;
    assert(pcm_terminal_send(&t, frame, sizeof(frame), f.time, &sends[4].ticket) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && sends[4].seen && sends[4].result == AUDIO_E_NO_CREDIT);
    drive(&f, &t, AUDIO_DISCONNECTED, AUDIO_STOP);
    drive(&f, &t, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    audio_stats stats;
    audio_get_stats(&f.core, &stats);
    assert(stats.submitted == 5 && stats.credits == 2 && !stats.tx_used && f.submit_wakes == 5);
    assert(t.tx_completed == 1 && t.tx_unconfirmed == 1 && t.tx_expired == 1);
    assert(t.tx_cancelled == 1 && t.tx_failed == 1);
    assert(stats.tx_completed == t.tx_completed && stats.tx_unconfirmed == t.tx_unconfirmed);
    assert(stats.tx_expired == t.tx_expired && stats.tx_cancelled == t.tx_cancelled && stats.tx_failed == t.tx_failed);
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
    drain_timeout_then_restart();
    silence_and_gap();
    rejected_start();
    admission_and_retirement();
    return 0;
}
