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
4. Request `AUDIO_READY` to drain and stop. Check `tail_result` separately.
   Request `AUDIO_STREAMING` again to reuse the channel with new stream handles.
   Finish with `AUDIO_DISCONNECTED` to stop and release. Let the Host handle
   faults. Keep the terminal alive through all outstanding callbacks.

The receive and consume callbacks compute peak magnitudes while the PCM bytes
are borrowed. The sink counts valid silence and synthesized gap fill separately.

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
