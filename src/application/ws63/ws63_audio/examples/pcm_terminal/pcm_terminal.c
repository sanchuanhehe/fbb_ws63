#include "pcm_terminal.h"

static void on_event(void *user, const audio_event *event)
{
    pcm_terminal *terminal = user;
    if (event->type == AUDIO_EVENT_SYNC) return;

    terminal->waiting = false;
    /* A busy reuse check leaves no request pending. Only the next explicit
     * step may retry DISCOVER, through the same Host admission checks. */
    if (event->type == AUDIO_EVENT_FAILED && event->operation == AUDIO_DISCOVER &&
        event->state == AUDIO_DISCONNECTED && event->result == AUDIO_E_BUSY) return;
    if (event->type != AUDIO_EVENT_COMPLETE) {
        /* FAULT may carry STOP as a fallback. No stopped stream was
         * confirmed. In-flight tickets still retire via on_sent. */
        terminal->host_fault = event->type == AUDIO_EVENT_FAULT;
        if (terminal->host_fault) terminal->tx = terminal->rx = (audio_stream_handle){0};
        terminal->failure = event->result;
        return;
    }
    if (event->operation == AUDIO_START) {
        /* A retained channel still gets new stream handles after STOP. */
        terminal->failure = audio_get_streams(terminal->context, &terminal->tx, &terminal->rx);
    } else if (event->operation == AUDIO_STOP) {
        audio_stop_status status;
        audio_result result = audio_get_stop_status(terminal->context, &status);
        /* STOP advances the context generation. Match the retiring stream. */
        if (result == AUDIO_OK && (status.version != AUDIO_STOP_STATUS_VERSION ||
            status.phase != AUDIO_STOP_TAIL_DONE || status.generation != terminal->rx.generation))
            result = AUDIO_E_STALE;
        terminal->stopped_generation = result == AUDIO_OK ? status.generation : 0;
        terminal->tail_result = result == AUDIO_OK ? status.tail_result : result;
        terminal->tx = terminal->rx = (audio_stream_handle){0};
    } else if (event->operation == AUDIO_RELEASE || event->operation == AUDIO_DISCOVER) {
        /* An orderly RELEASE closes a rejected setup. After a Host rearm
         * there is no RELEASE event. Wait for a new completed DISCOVER. */
        terminal->host_fault = false;
        terminal->failure = AUDIO_OK;
    }
}

/* Signed little-endian 16-bit mono. Finish reading borrowed bytes here. */
static uint16_t peak(const uint8_t *pcm, uint16_t length)
{
    unsigned maximum = 0;
    for (unsigned i = 0; i + 1 < length; i += 2) {
        unsigned word = pcm[i] | ((unsigned)pcm[i + 1] << 8);
        unsigned magnitude = word < 0x8000u ? word : 0x10000u - word;
        if (magnitude > maximum) maximum = magnitude;
    }
    return (uint16_t)maximum;
}

static void on_receive(void *user, audio_stream_handle stream, const uint8_t *pcm,
                       const audio_rx_info *info)
{
    pcm_terminal *terminal = user;
    if (stream.generation != terminal->rx.generation || stream.id != terminal->rx.id ||
        info->status != AUDIO_RX_VALID) return;
    terminal->receive_peak = peak(pcm, info->length);
    ++terminal->received;
}

static void on_consume(void *user, const uint8_t *pcm, uint16_t length,
                       uint16_t sequence, uint64_t due_us, int missing)
{
    pcm_terminal *terminal = user;
    terminal->play_peak = peak(pcm, length);
    if (missing) ++terminal->missing;
    else ++terminal->consumed;
    if (terminal->play)
        terminal->play(terminal->play_user, terminal->rx, pcm, length, sequence, due_us, missing);
}

static void on_sent(void *user, audio_stream_handle stream, uint32_t ticket, audio_result result)
{
    pcm_terminal *terminal = user;
    terminal->last_ticket = ticket;
    switch (result) {
    case AUDIO_OK: ++terminal->tx_completed; break;
    case AUDIO_E_TX_UNCONFIRMED: ++terminal->tx_unconfirmed; break;
    case AUDIO_E_CANCELLED: ++terminal->tx_cancelled; break;
    case AUDIO_E_TIMEOUT: ++terminal->tx_expired; break;
    default: ++terminal->tx_failed; break;
    }
    if (terminal->retired) terminal->retired(terminal->retired_user, stream, ticket, result);
}

audio_callbacks pcm_terminal_callbacks(pcm_terminal *terminal)
{
    return (audio_callbacks){.event = on_event, .receive = on_receive, .consume = on_consume,
                             .sent = on_sent, .user = terminal};
}

audio_result pcm_terminal_step(pcm_terminal *terminal, audio_state target)
{
    if (!terminal || !terminal->context) return AUDIO_E_ARGUMENT;
    if (target != AUDIO_STREAMING && target != AUDIO_READY && target != AUDIO_DISCONNECTED)
        return AUDIO_E_ARGUMENT;
    if (terminal->waiting) return AUDIO_E_BUSY;
    audio_state state = audio_get_state(terminal->context);
    /* Only the Host can rearm a faulted context. An ordinary failed setup
     * still needs orderly RELEASE, even if DISCOVER failed while idle. */
    if (terminal->failure != AUDIO_OK && target != AUDIO_DISCONNECTED &&
        !(terminal->host_fault && state == AUDIO_DISCONNECTED)) return terminal->failure;
    if (state == target) return AUDIO_OK;
    if (state == AUDIO_STOPPING) return AUDIO_E_BUSY;
    if (state == AUDIO_FAULTED || state == AUDIO_RECOVERING) return AUDIO_E_STATE;

    audio_operation op;
    if (state == AUDIO_STREAMING) op = AUDIO_STOP;
    else if (target == AUDIO_DISCONNECTED) op = AUDIO_RELEASE;
    else if (state == AUDIO_DISCONNECTED) op = AUDIO_DISCOVER;
    else if (state == AUDIO_DISCOVERED) op = AUDIO_CONFIGURE;
    else if (state == AUDIO_CONFIGURED) op = AUDIO_ENABLE;
    else op = AUDIO_START;

    audio_pcm_format format = audio_pcm_16k(10000);
    audio_result result = audio_request(terminal->context, op, op == AUDIO_CONFIGURE ? &format : NULL);
    if (result != AUDIO_OK) return result;
    if (op == AUDIO_DISCOVER || op == AUDIO_START) {
        terminal->stopped_generation = 0;
        terminal->tail_result = AUDIO_E_STATE;
    }
    terminal->waiting = true;
    return AUDIO_E_BUSY;
}

audio_result pcm_terminal_send(pcm_terminal *terminal, const uint8_t *pcm, size_t length,
                               uint64_t generated_us, uint32_t *ticket)
{
    if (!terminal || !terminal->context) return AUDIO_E_ARGUMENT;
    if (terminal->failure != AUDIO_OK) return terminal->failure;
    if (terminal->waiting || !terminal->tx.generation) return AUDIO_E_STATE;
    /* The core checks the exact negotiated frame size after this conversion. */
    if (length > UINT16_MAX) return AUDIO_E_ARGUMENT;
    return audio_submit(terminal->context, terminal->tx, pcm, (uint16_t)length, generated_us, ticket);
}
