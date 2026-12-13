# PCM terminal

This C11 example sends and meters signed 16-bit little-endian mono PCM at
16 kHz. Each 10 ms frame contains 320 bytes. Its only SDK header is
`ws63_audio.h`. The existing firmware keeps its own endpoint.

1. Zero-initialize a persistent `pcm_terminal terminal = {0}`. Give
   `pcm_terminal_callbacks(&terminal)` to the Host for its single initialization.
   Set `terminal.context` to the resulting opaque context. The Host retains its
   normal security checks, connection setup and sole worker.
2. Outside callbacks, on that same task, call
   `pcm_terminal_step(&terminal, AUDIO_STREAMING)` once per Host turn until
   `AUDIO_OK`. On `AUDIO_E_BUSY`, return to the worker. Other errors stop setup.
3. On each source period, call
   `pcm_terminal_send(&terminal, pcm, 320, generated_us, &ticket)` with the
   original generation time in the Host's monotonic microsecond clock. On
   acceptance the input can be reused. A sent callback retires the ticket.
   `AUDIO_E_TX_UNCONFIRMED` leaves delivery unknown. Avoid late retries.
4. Request `AUDIO_READY` to drain and stop. Once READY, a nonzero
   `terminal.stopped_generation` identifies the stopped stream. Only then
   read `terminal.tail_result`. A local drain timeout (`AUDIO_E_TIMEOUT`)
   can leave the channel READY. For the same generation, check
   `audio_get_stop_status(terminal.context, &status)` for `AUDIO_OK` and
   compare `status.generation` with `terminal.stopped_generation` before
   reading `status.eligible`, `status.consumed` and `status.cancel_after`.
5. Request `AUDIO_STREAMING` again to reuse the channel with new stream handles.
   Accepting START or a new DISCOVER clears the example's STOP result.
   Finish with `AUDIO_DISCONNECTED` to stop and release. Let the Host handle
   faults. Keep the terminal alive through all outstanding callbacks.

The receive and consume callbacks compute peak magnitudes while the PCM bytes
are borrowed. The sink counts valid silence and synthesized gap fill separately.

## Track individual sends

Set `terminal.retired` and `terminal.retired_user` before initialization to
receive each result on the Host task. Keep the callback short and return
to the worker. Match the stream generation and ticket saved on `AUDIO_OK`.
Several tickets may retire in one turn or out of submission order.
`last_ticket` identifies only the most recent callback.

If `pcm_terminal_send` rejects a frame, ignore the ticket output. No callback
is due for that attempt. On `AUDIO_E_NO_CREDIT`, `AUDIO_E_QUEUE_FULL` or
`AUDIO_E_TIMEOUT`, skip the frame and keep the next period on schedule.
The backend can also return an error after acceptance. That ticket still
retires through the callback. A timeout here increments `tx_expired`.
Keep tracking accepted tickets through STOP, including cancellations.
The counters accumulate across restarts.

## Host check

Run from the repository root. The `pcm_terminal` object target compiles
independently. The test links it to the real core and an existing simulated
backend and clock. This check has no radio or device coverage.

```sh
build=$(mktemp -d)
cmake -S src/application/ws63/ws63_audio -B "$build"
cmake --build "$build" --target test_public_pcm_terminal
ctest --test-dir "$build" -R '^public_pcm_terminal_lifecycle$' --output-on-failure
```
