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

static void open_channel(fixture *f, pcm_terminal *terminal)
{
    drive(f, terminal, AUDIO_READY, AUDIO_DISCOVER);
    drive(f, terminal, AUDIO_READY, AUDIO_CONFIGURE);
    drive(f, terminal, AUDIO_READY, AUDIO_ENABLE);
    assert(pcm_terminal_step(terminal, AUDIO_READY) == AUDIO_OK && !terminal->stopped_generation);
}

static void prepare(fixture *f, pcm_terminal *terminal)
{
    setup_terminal(f, terminal);
    open_channel(f, terminal);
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

static void last_tail_play(void *user, audio_stream_handle stream, const uint8_t *data,
                           uint16_t bytes, uint16_t seq, uint64_t due, int missing)
{
    fixture *f = user;
    audio_stop_status s;
    assert(!missing && bytes == 320 && seq == data[0] && f->time == due);
    assert(audio_get_stop_status(&f->core, &s) == AUDIO_OK && s.generation == stream.generation);
    assert(s.phase == AUDIO_STOPPING_DRAIN && !s.tail_done_us && !s.native_quiet);
    if (seq == 15) f->time += f->rx_delay_us;
}

static void last_tail_before_native_stop(unsigned cost)
{
    fixture f = {0};
    pcm_terminal t = {.play=last_tail_play, .play_user=&f};
    prepare(&f, &t);
    drive(&f, &t, AUDIO_STREAMING, AUDIO_START);
    const audio_stream_handle rx = t.rx;
    uint8_t data[320] = {11};
    uint32_t ticket;
    assert(pcm_terminal_send(&t, data, sizeof(data), f.time, &ticket) == AUDIO_OK);
    assert(receive_frame(&f, 11, data, AUDIO_TIME_LOCAL) == AUDIO_OK && audio_poll(&f.core) == AUDIO_OK);
    ++f.time;
    data[0] = 15;
    assert(receive_frame(&f, 15, data, AUDIO_TIME_LOCAL) == AUDIO_OK && audio_poll(&f.core) == AUDIO_OK);
    f.hold_control = 1;
    drive(&f, &t, AUDIO_READY, AUDIO_STOP);
    f.rx_delay_us = cost;
    f.time = 1060000;
    assert(audio_poll(&f.core) == AUDIO_OK && t.consumed == 1);
    audio_stop_status s;
    assert(audio_get_stop_status(&f.core, &s) == AUDIO_OK && s.eligible == 2 && !s.tail_done_us);
    f.time += 40000; /* Last committed copy is due one microsecond before the drain limit. */
    assert(audio_poll(&f.core) == AUDIO_OK && t.consumed == 2 && !t.missing);
    assert(audio_get_stop_status(&f.core, &s) == AUDIO_OK && s.drain_deadline_us == 1100001);
    assert(s.phase == AUDIO_STOP_TAIL_DONE && s.tail_done_us == f.time && s.last_consume_us == f.time);
    assert(!s.native_quiet && !s.completed_us && t.waiting && !t.stopped_generation);
    assert(audio_get_state(&f.core) == AUDIO_STOPPING && !f.core.stats.rx_used);
    assert(f.core.stats.tx_used == 1 && f.core.stats.credits == 1);
    audio_stop_failure failure;
    assert(audio_backend_stop_failure(&f.core, rx.generation, s.token, &failure) == AUDIO_OK);
    assert(failure.seen == (cost != 0));
    if (cost) assert(failure.reason == AUDIO_STOP_FAILURE_CONSUME_RETURN);
    f.time = s.drain_deadline_us; /* No intervening poll to discover the empty queue. */
    assert(audio_backend_complete(&f.core, rx.generation, s.token, AUDIO_OK) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&t, AUDIO_READY) == AUDIO_OK);
    assert(t.stopped_generation == rx.generation && t.tail_result == (cost ? AUDIO_E_TIMEOUT : AUDIO_OK));
    assert(t.tx_cancelled == 1 && t.last_ticket == ticket && !f.core.stats.tx_used && f.core.stats.credits == 2);
    assert(audio_get_stop_status(&f.core, &s) == AUDIO_OK && s.native_quiet && s.channel_associated);
    assert(s.tail_done_us == 1100000 + cost && s.completed_us == s.drain_deadline_us);
    assert(!s.cancel_after && !s.expired && s.consumed == 2);
    f.hold_control = 0;
    drive(&f, &t, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(pcm_terminal_step(&t, AUDIO_DISCONNECTED) == AUDIO_OK);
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

typedef struct {
    uint8_t data[320];
    audio_stream_handle stream;
    uint64_t due_us;
    uint16_t sequence;
    int missing;
    unsigned calls;
} playback;

static void copy_pcm(void *user, audio_stream_handle stream, const uint8_t *pcm, uint16_t length,
                     uint16_t sequence, uint64_t due_us, int missing)
{
    playback *out = user;
    assert(length == sizeof(out->data));
    memcpy(out->data, pcm, length);
    out->stream = stream;
    out->sequence = sequence;
    out->due_us = due_us;
    out->missing = missing;
    ++out->calls;
}

/* Feed the actual mock TX copy into the peer. Reuse both source buffers
 * immediately after each corresponding copy is accepted. */
static void transfer(fixture *from, pcm_terminal *t, fixture *to, const uint8_t *data, uint16_t seq)
{
    uint32_t old_generation = from->last_generation, old_ticket = from->last_ticket;
    uint8_t frame[320];
    memcpy(frame, data, sizeof(frame));
    uint32_t ticket;
    assert(pcm_terminal_send(t, frame, sizeof(frame), from->time, &ticket) == AUDIO_OK);
    memset(frame, 0, sizeof(frame));
    assert(audio_poll(&from->core) == AUDIO_OK && from->last_ticket == ticket);
    if (old_generation && old_generation != t->tx.generation) {
        /* Replay the old completion, then isolate each part of its identity. */
        assert(audio_backend_tx_done(t->context, old_generation, old_ticket, AUDIO_OK) == AUDIO_E_STALE);
        assert(audio_backend_tx_done(t->context, old_generation, ticket, AUDIO_E_DATA) == AUDIO_E_STALE);
        assert(audio_backend_tx_done(t->context, t->tx.generation, old_ticket, AUDIO_E_DATA) == AUDIO_E_STALE);
    }
    assert(receive_frame(to, seq, from->copied, AUDIO_TIME_LOCAL) == AUDIO_OK);
    memset(from->copied, 0, sizeof(frame));
    assert(audio_backend_tx_done(&from->core, t->tx.generation, ticket, AUDIO_OK) == AUDIO_OK);
}

static void reopen(fixture *f, pcm_terminal *t, audio_stream_handle old_rx, uint16_t sequence)
{
    audio_stop_status old;
    assert(audio_get_stop_status(t->context, &old) == AUDIO_OK && old.released_us);
    assert(old.generation == old_rx.generation && !old.channel_associated);
    open_channel(f, t);
    f->hold_control = 1;
    drive(f, t, AUDIO_STREAMING, AUDIO_START);
    uint32_t generation = f->core.generation, token = f->core.token;
    assert(generation != old.generation && token != old.token);
    assert(audio_backend_complete(t->context, old.generation, old.token, AUDIO_OK) == AUDIO_E_STALE);
    assert(audio_backend_complete(t->context, old.generation, token, AUDIO_E_DATA) == AUDIO_E_STALE);
    assert(audio_backend_complete(t->context, generation, old.token, AUDIO_E_DATA) == AUDIO_E_STALE);

    /* START can queue an early frame. An old stream must not claim the
     * first sequence of the new stream, even when it is exactly the same. */
    uint8_t stale[320] = {0x5a};
    audio_rx_info info = {.sequence = sequence, .length = sizeof(stale), .status = AUDIO_RX_VALID,
                          .time_quality = AUDIO_TIME_LOCAL, .reference_us = f->time};
    assert(audio_backend_receive(t->context, old_rx, stale, &info) == AUDIO_E_STALE);
    assert(audio_poll(t->context) == AUDIO_OK && t->waiting && t->failure == AUDIO_OK);
    f->hold_control = 0;
    assert(audio_backend_complete(t->context, generation, token, AUDIO_OK) == AUDIO_OK);
    assert(audio_poll(t->context) == AUDIO_OK);
}

static void binary_duplex(void)
{
    fixture f[2] = {0};
    pcm_terminal t[2] = {0};
    playback out[2] = {0};
    const uint16_t seq[2][2] = {{UINT16_MAX, 0}, {0x24bc, 0x24bd}};
    for (unsigned i = 0; i < 2; ++i) {
        t[i].play = copy_pcm;
        t[i].play_user = &out[i];
        setup_terminal(&f[i], &t[i]);
    }

    /* First setup, same-channel restart, then reopen after RELEASE. */
    for (unsigned cycle = 0; cycle < 3; ++cycle) {
        uint8_t expected[2][2][320];
        audio_stream_handle rx[2];
        for (unsigned i = 0; i < 2; ++i) {
            if (cycle == 2) {
                reopen(&f[i], &t[i], out[i].stream, seq[1 - i][0]);
            } else {
                if (!cycle) open_channel(&f[i], &t[i]);
                drive(&f[i], &t[i], AUDIO_STREAMING, AUDIO_START);
            }
            assert(pcm_terminal_step(&t[i], AUDIO_STREAMING) == AUDIO_OK);
            rx[i] = t[i].rx;
            assert(rx[i].generation && rx[i].generation != out[i].stream.generation);
        }

        uint64_t start_us = f[0].time;
        for (unsigned n = 0; n < 2; ++n) {
            f[0].time = f[1].time = start_us + n * 10000;
            for (unsigned i = 0; i < 2; ++i) {
                /* Equal peaks, embedded zeros and distinct binary tails. */
                uint8_t *data = expected[i][n];
                for (unsigned j = 0; j < sizeof(expected[i][n]); ++j)
                    data[j] = (uint8_t)(j * 73u + i * 19u + cycle * 23u + n);
                data[0] = 0;
                data[1] = 0x80;
                transfer(&f[i], &t[i], &f[1 - i], data, seq[i][n]);
            }
            for (unsigned i = 0; i < 2; ++i) {
                assert(audio_poll(&f[i].core) == AUDIO_OK && out[i].calls == 2 * cycle);
                assert(t[i].received == 2 * cycle + n + 1 && t[i].tx_completed == t[i].received);
            }
        }

        for (unsigned i = 0; i < 2; ++i) {
            /* Play the first frame while streaming, then drain the second. */
            unsigned peer = 1 - i;
            for (unsigned n = 0; n < 2; ++n) {
                f[i].time = start_us + 60000 + n * 10000;
                assert(audio_poll(&f[i].core) == AUDIO_OK);
                assert(out[i].calls == 2 * cycle + n + 1 && !out[i].missing);
                assert(out[i].stream.id == rx[i].id && out[i].stream.generation == rx[i].generation);
                assert(out[i].sequence == seq[peer][n] && out[i].due_us == f[i].time);
                assert(!memcmp(out[i].data, expected[peer][n], sizeof(out[i].data)));
                if (!n) drive(&f[i], &t[i], AUDIO_READY, AUDIO_STOP);
            }
            assert(pcm_terminal_step(&t[i], AUDIO_READY) == AUDIO_OK && t[i].tail_result == AUDIO_OK);
            assert(t[i].stopped_generation == rx[i].generation);
            if (cycle) {
                drive(&f[i], &t[i], AUDIO_DISCONNECTED, AUDIO_RELEASE);
                assert(pcm_terminal_step(&t[i], AUDIO_DISCONNECTED) == AUDIO_OK);
            }
            audio_stats stats;
            audio_get_stats(t[i].context, &stats);
            /* Three stale TX completions per restart. Reopen also tests three control events and one RX. */
            assert(stats.stale_events == 3 * cycle + (cycle == 2 ? 4 : 0));
            assert(stats.rx_reject_stale == (cycle == 2) && !t[i].tx_failed);
            assert(stats.credits == 2 && !stats.tx_used && !stats.rx_used);
        }
    }
}

static void silence_and_gap(void)
{
    fixture f = {0};
    playback out = {0};
    pcm_terminal terminal = {.play = copy_pcm, .play_user = &out};
    prepare(&f, &terminal);
    drive(&f, &terminal, AUDIO_STREAMING, AUDIO_START);
    uint8_t silence[320] = {0};
    assert(receive_frame(&f, 1, silence, AUDIO_TIME_LOCAL) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK);
    f.time += 60000;
    assert(audio_poll(&f.core) == AUDIO_OK && !terminal.play_peak);
    assert(terminal.consumed == 1 && terminal.missing == 0);
    assert(out.calls == 1 && !out.missing && !memcmp(out.data, silence, sizeof(silence)));
    f.time += 10000;
    assert(audio_poll(&f.core) == AUDIO_OK && !terminal.play_peak);
    assert(terminal.consumed == 1 && terminal.missing == 1 && terminal.received == 1);
    assert(out.calls == 2 && out.missing && !memcmp(out.data, silence, sizeof(silence)));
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
    /* Byte counts from a file or capture API must survive the example boundary.
     * A whole block can have exactly one frame in its low sixteen bits. */
    const size_t bad_sizes[] = {0, sizeof(frame) - 1, sizeof(frame) + 1,
#if SIZE_MAX > UINT16_MAX
                                (size_t)UINT16_MAX + 1 + sizeof(frame),
#endif
                                SIZE_MAX};
    for (size_t i = 0; i < sizeof(bad_sizes) / sizeof(bad_sizes[0]); ++i) {
        uint32_t untouched = 42;
        assert(pcm_terminal_send(&t, frame, bad_sizes[i], f.time, &untouched) == AUDIO_E_ARGUMENT);
        assert(untouched == 42 && !f.transmit_calls && !t.tx_completed);
    }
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

static void busy_rediscovery(void)
{
    fixture f = {0};
    pcm_terminal t = {0};
    prepare(&f, &t);
    drive(&f, &t, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    f.control_result = AUDIO_E_BUSY;
    drive(&f, &t, AUDIO_STREAMING, AUDIO_DISCOVER);
    assert(audio_get_state(t.context) == AUDIO_DISCONNECTED && !t.waiting);
    unsigned calls = f.request_calls;
    assert(audio_poll(&f.core) == AUDIO_OK && f.request_calls == calls);
    assert(pcm_terminal_step(&t, AUDIO_DISCONNECTED) == AUDIO_OK);

    f.control_result = AUDIO_OK;
    open_channel(&f, &t);
    drive(&f, &t, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    f.control_result = AUDIO_E_STALE;
    drive(&f, &t, AUDIO_READY, AUDIO_DISCOVER);
    assert(pcm_terminal_step(&t, AUDIO_READY) == AUDIO_E_STALE && !t.waiting);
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
    f.hold_control = 1;
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(terminal.waiting && terminal.failure == AUDIO_E_SECURITY);
    assert(audio_backend_complete(&f.core, f.core.generation, f.core.token, AUDIO_OK) == AUDIO_OK);
    assert(audio_poll(&f.core) == AUDIO_OK && pcm_terminal_step(&terminal, AUDIO_DISCONNECTED) == AUDIO_OK);

    /* A fresh setup is explicit and still subject to Host admission. */
    f.hold_control = 0;
    assert(terminal.failure == AUDIO_OK && f.request_calls == 5);
    drive(&f, &terminal, AUDIO_READY, AUDIO_DISCOVER);
    drive(&f, &terminal, AUDIO_DISCONNECTED, AUDIO_RELEASE);
    assert(pcm_terminal_step(&terminal, AUDIO_DISCONNECTED) == AUDIO_OK);
}

int main(void)
{
    retained_channel();
    binary_duplex();
    last_tail_before_native_stop(0);
    last_tail_before_native_stop(1);
    drain_timeout_then_restart();
    silence_and_gap();
    busy_rediscovery();
    rejected_start();
    admission_and_retirement();
    return 0;
}
