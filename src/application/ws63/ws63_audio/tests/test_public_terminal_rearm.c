/* Exercise the exported example with the real service-backed Host. Only the
 * service, time and security verdict use the existing Host test fixture. */
#define main retained_session_backend_models
#include "test_session_backend.c"
#undef main
#include "pcm_terminal.h"

static audio_result security = AUDIO_OK;
audio_result audio_service_session_security_ready(uint32_t generation)
{
    assert(!irq && !depth && tid == 15 && generation == observation.generation);
    return security;
}

static void turn(pcm_terminal *t, audio_state target)
{
    audio_result r = pcm_terminal_step(t, target);
    if (r != AUDIO_E_BUSY || !t->waiting)
        fprintf(stderr, "parent=%u state=%d target=%d result=%d waiting=%d tx=%u rx=%u\n",
                observation.generation, audio_get_state(context), target, r, t->waiting,
                t->tx.generation, t->rx.generation);
    assert(r == AUDIO_E_BUSY && t->waiting);
    poll();
}

static void connect_terminal(pcm_terminal *t)
{
    turn(t, AUDIO_STREAMING);
    if (observation.generation == 2) {
        assert(t->failure == AUDIO_E_DATA && !t->tx.generation && !t->rx.generation);
        assert(t->waiting && audio_get_state(context) == AUDIO_DISCONNECTED);
    }
    poll();
    assert(!t->waiting && t->failure == AUDIO_OK && audio_get_state(context) == AUDIO_DISCOVERED);
    turn(t, AUDIO_STREAMING);
    poll(); assert(remote_op == AUDIO_AS_CONFIGURE); respond();
    turn(t, AUDIO_STREAMING);
    poll(); assert(remote_op == AUDIO_AS_OPEN); respond();
    observation.ready = 1; observation.associated = 3; poll();
    turn(t, AUDIO_STREAMING);
    poll(); assert(remote_op == AUDIO_AS_START);
    observation.streaming |= 2; respond();
    assert(pcm_terminal_step(t, AUDIO_STREAMING) == AUDIO_OK && t->tx.generation && t->rx.generation);
}

/* The service posts its completion before the core applies its deadline.
 * Exercise both sides of that boundary, including a new DISCOVER which has
 * not yet been dispatched to the already released backend. */
static void release_edge(pcm_terminal *t, const char *edge)
{
    int early = !strcmp(edge, "release_early");
    int pending = !strcmp(edge, "pending_release");
    int rediscover = !strcmp(edge, "discover_deadline");
    int stale = !strcmp(edge, "retired_parent");
    assert(early || pending || rediscover || stale || !strcmp(edge, "release_deadline"));
    connect_terminal(t);
    uint32_t first = t->tx.generation;
    turn(t, AUDIO_READY); finish_stop();
    turn(t, AUDIO_STREAMING); poll();
    assert(remote_op == AUDIO_AS_START);
    observation.streaming |= 2; respond();
    assert(pcm_terminal_step(t, AUDIO_STREAMING) == AUDIO_OK && t->tx.generation > first);
    assert(remote_calls[AUDIO_AS_OPEN] == 1);
    turn(t, AUDIO_READY); finish_stop();
    turn(t, AUDIO_DISCONNECTED); poll();
    assert(remote_op == AUDIO_AS_RELEASE);
    observation.associated = observation.ready = 0;
    observation.retired = 1;
    now = context->operation_deadline - ((early || rediscover) ? 1u : 0u);
    reply_ready = (uint8_t)!pending;
    reply_result = AUDIO_OK;
    assert(audio_ws63_host_poll() == (pending ? AUDIO_E_BUSY : AUDIO_OK));
    if (early || rediscover) {
        assert(audio_get_state(context) == AUDIO_DISCONNECTED && !t->waiting && !aborts);
        if (early) {
            poll();
            assert(audio_ws63_host_rearm(1) == AUDIO_E_STATE && !aborts);
            return;
        }
        assert(pcm_terminal_step(t, AUDIO_STREAMING) == AUDIO_E_BUSY && t->waiting);
        now = context->operation_deadline;
        assert(audio_ws63_host_poll() == AUDIO_OK && !reuse_calls);
    }
    assert(t->host_fault && t->failure == AUDIO_E_TIMEOUT && !t->waiting);
    assert(audio_get_state(context) == AUDIO_FAULTED && audio_backend_failure(context) == AUDIO_E_TIMEOUT);
    assert(!context->stats.tx_used && !context->stats.rx_used && context->stats.credits == 2);
    assert(!aborts && audio_ws63_host_attach(0, 1) == (pending ? AUDIO_E_BUSY : AUDIO_E_STATE));
    if (stale) observation.generation = 2;
    ++now;
    assert(audio_ws63_host_poll() == AUDIO_E_TIMEOUT);
    assert(aborts == (stale ? 0u : 1u));
    ++now;
    assert(audio_ws63_host_poll() == AUDIO_E_TIMEOUT);
    if (stale) {
        assert(!aborts && audio_ws63_host_rearm(2) == AUDIO_E_STALE);
        return;
    }
    if (!pending) assert(aborts == 1);
    const unsigned prior_aborts = aborts;
    uint32_t gen = audio_backend_generation(context);
    assert(audio_ws63_host_rearm(1) == AUDIO_E_BUSY && audio_backend_generation(context) == gen);
    quiescent_result = AUDIO_OK;
    assert(audio_ws63_host_rearm(1) == AUDIO_OK && audio_get_state(context) == AUDIO_DISCONNECTED);
    assert(audio_backend_generation(context) == gen + 1 && audio_ws63_host_rearm(1) == AUDIO_E_STATE);
    poll();
    assert(aborts == prior_aborts && audio_ws63_host_attach(0, 1) == AUDIO_E_STALE);
    observation = (audio_session_observation){.generation = 2};
    assert(audio_ws63_host_attach(0, 1) == AUDIO_OK && audio_ws63_host_ready(2) == AUDIO_OK);
    turn(t, AUDIO_STREAMING); poll();
    assert(!t->waiting && !t->host_fault && t->failure == AUDIO_OK && audio_get_state(context) == AUDIO_DISCOVERED);
}

int main(int argc, char **argv)
{
    pcm_terminal t = {0};
    audio_callbacks cb = pcm_terminal_callbacks(&t);
    assert(audio_ws63_init(&cb, &context) == AUDIO_OK);
    t.context = context;
    if (argc == 2 && !strcmp(argv[1], "retired_follower")) {
        assert(audio_ws63_host_attach(0, 0) == AUDIO_OK);
        assert(audio_ws63_host_follow(1) == AUDIO_OK && follow_enabled);
        observation.fault = AUDIO_E_DATA;
        assert(audio_ws63_host_poll() == AUDIO_E_DATA && audio_get_state(context) == AUDIO_FAULTED);
        assert(audio_ws63_host_rearm(1) == AUDIO_E_BUSY);
        quiescent_result = AUDIO_OK;
        assert(audio_ws63_host_rearm(1) == AUDIO_OK && audio_get_state(context) == AUDIO_DISCONNECTED);
        const unsigned prior = aborts;
        observation = (audio_session_observation){.generation = 2, .follow_epoch = 7};
        assert(audio_ws63_host_poll() == AUDIO_OK && aborts == prior && !follow_acknowledged);
        assert(audio_ws63_host_attach(0, 0) == AUDIO_OK && audio_ws63_host_follow(1) == AUDIO_OK);
        return 0;
    }
    assert(audio_ws63_host_attach(0, 1) == AUDIO_OK && audio_ws63_host_ready(1) == AUDIO_OK);
    if (argc == 2) {
        release_edge(&t, argv[1]);
        return 0;
    }
    assert(argc == 1);
    connect_terminal(&t);
    audio_stream_handle old_tx = t.tx, old_rx = t.rx;
    audio_callbacks old_media = media;
    uint8_t pcm[TEST_PCM_BYTES] = {0x63};
    uint32_t ticket = 0;
    assert(pcm_terminal_send(&t, pcm, sizeof(pcm), now, &ticket) == AUDIO_OK);
    poll(); assert(native_ticket == ticket && native_generation == old_tx.generation);

    /* A fault is not a completed STOP or a retirement. */
    observation.fault = AUDIO_E_DATA; now += 1000;
    assert(audio_ws63_host_poll() == AUDIO_E_DATA && aborts);
    assert(audio_get_state(context) == AUDIO_FAULTED && !t.stopped_generation);
    assert(pcm_terminal_step(&t, AUDIO_STREAMING) == AUDIO_E_DATA && !t.waiting);
    uint32_t rejected = 0;
    assert(pcm_terminal_send(&t, pcm, sizeof(pcm), now, &rejected) == AUDIO_E_DATA);
    quiescent_result = AUDIO_OK;
    assert(audio_ws63_host_rearm(1) == AUDIO_E_BUSY && context->stats.credits == 1);
    media.sent(media.user, old_tx, ticket, AUDIO_E_TX_UNCONFIRMED);
    assert(audio_ws63_host_rearm(1) == AUDIO_E_BUSY);
    now += 1000;
    assert(audio_ws63_host_poll() == AUDIO_E_DATA && t.tx_unconfirmed == 1 && t.last_ticket == ticket);
    assert(audio_ws63_host_rearm(1) == AUDIO_OK && audio_get_state(context) == AUDIO_DISCONNECTED);
    assert(!context->stats.tx_used && context->stats.credits == 2);
    assert(audio_ws63_host_attach(0, 1) == AUDIO_E_STALE);
    observation = (audio_session_observation){.generation = 2};
    security = AUDIO_E_SECURITY;
    assert(audio_ws63_host_attach(0, 1) == AUDIO_E_SECURITY);
    security = AUDIO_OK;
    assert(audio_ws63_host_attach(0, 1) == AUDIO_OK && audio_ws63_host_ready(2) == AUDIO_OK);
    assert(pcm_terminal_step(&t, AUDIO_DISCONNECTED) == AUDIO_OK);
    assert(t.failure == AUDIO_E_DATA && !t.waiting && !remote_op);
    assert(pcm_terminal_send(&t, pcm, sizeof(pcm), now, &rejected) == AUDIO_E_DATA);
    connect_terminal(&t);
    assert(t.tx.generation > old_tx.generation && t.rx.generation > old_rx.generation);

    audio_rx_info info = {.sequence = 1, .status = AUDIO_RX_VALID, .length = TEST_PCM_BYTES,
        .reference_us = now, .time_quality = AUDIO_TIME_LOCAL};
    old_media.sent(old_media.user, old_tx, ticket, AUDIO_OK);
    old_media.receive(old_media.user, old_rx, pcm, &info);
    poll(); assert(!t.received && !t.tx_completed && t.tx_unconfirmed == 1);
    assert(pcm_terminal_send(&t, pcm, sizeof(pcm), now, &ticket) == AUDIO_OK);
    poll(); assert(native_ticket == ticket && native_generation == t.tx.generation);
    media.sent(media.user, t.tx, ticket, AUDIO_E_TX_UNCONFIRMED);
    info.reference_us = now; media.receive(media.user, t.rx, pcm, &info); poll();
    assert(t.received == 1 && t.tx_unconfirmed == 2 && t.receive_peak == 0x63);
    now += 60000; poll(); assert(t.consumed == 1 && t.play_peak == 0x63);
    const audio_stream_handle released_tx = t.tx, released_rx = t.rx;
    const audio_callbacks released_media = media;
    turn(&t, AUDIO_READY); finish_stop();
    assert(t.stopped_generation > old_rx.generation && t.tail_result == AUDIO_OK);
    turn(&t, AUDIO_DISCONNECTED); poll();
    observation.ready = 0; observation.associated = 0; observation.retired = 1; respond();
    assert(pcm_terminal_step(&t, AUDIO_DISCONNECTED) == AUDIO_OK);
    assert(!context->stats.tx_used && !context->stats.rx_used && context->stats.credits == 2);

    /* An orderly RELEASE still permits same-parent DISCOVER. Losing
     * authentication before dispatch must leave a recoverable fault. */
    assert(audio_ws63_host_rearm(2) == AUDIO_E_STATE);
    const uint32_t released_gen = audio_backend_generation(context);
    const unsigned reuses = reuse_calls, aborted = aborts;
    security = AUDIO_E_SECURITY;
    turn(&t, AUDIO_STREAMING);
    assert(!t.waiting && t.host_fault && t.failure == AUDIO_E_SECURITY);
    assert(aborts == aborted + 1 && reuse_calls == reuses);
    assert(audio_get_state(context) == AUDIO_FAULTED && audio_ws63_host_attach(0, 1) == AUDIO_E_STATE);
    quiescent_result = AUDIO_E_BUSY;
    assert(audio_ws63_host_rearm(2) == AUDIO_E_BUSY);
    assert(audio_backend_generation(context) == released_gen && audio_ws63_host_rearm(1) == AUDIO_E_STALE);
    quiescent_result = AUDIO_OK;
    assert(audio_ws63_host_rearm(2) == AUDIO_OK && audio_get_state(context) == AUDIO_DISCONNECTED);
    assert(audio_backend_generation(context) == released_gen + 1 && audio_ws63_host_rearm(2) == AUDIO_E_STATE);
    released_media.sent(released_media.user, released_tx, ticket, AUDIO_OK);
    released_media.receive(released_media.user, released_rx, pcm, &info);
    assert(t.received == 1 && !t.tx_completed && t.tx_unconfirmed == 2);
    assert(!context->stats.tx_used && !context->stats.rx_used && context->stats.credits == 2);
    assert(audio_ws63_host_attach(0, 1) == AUDIO_E_STALE);
    observation = (audio_session_observation){.generation = 3};
    assert(audio_ws63_host_attach(0, 1) == AUDIO_E_SECURITY);
    security = AUDIO_OK;
    assert(audio_ws63_host_attach(0, 1) == AUDIO_OK && audio_ws63_host_ready(3) == AUDIO_OK);
    assert(t.host_fault && t.failure == AUDIO_E_SECURITY);
    connect_terminal(&t);
    assert(!t.host_fault && t.tx.generation > released_gen && t.rx.generation > released_gen);
    turn(&t, AUDIO_READY); finish_stop();
    turn(&t, AUDIO_DISCONNECTED); poll();
    observation.ready = 0; observation.associated = 0; observation.retired = 1; respond();
    assert(pcm_terminal_step(&t, AUDIO_DISCONNECTED) == AUDIO_OK);
    assert(!context->stats.tx_used && !context->stats.rx_used && context->stats.credits == 2);
    return 0;
}
