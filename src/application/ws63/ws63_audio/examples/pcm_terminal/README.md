# PCM terminal

This C11 example sends and receives signed 16-bit little-endian mono PCM at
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
   `pcm_terminal_send(&terminal, pcm, bytes_read, generated_us, &ticket)` with the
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
6. After a successful RELEASE, request `AUDIO_STREAMING` to run DISCOVER
   through START again on the same context. This also works after a rejected
   START if the Host permits an orderly RELEASE. Its completion clears the
   setup error. The Host still checks the parent session, resources and
   security. It owns any new radio connection.
   If DISCOVER completes with `AUDIO_E_BUSY` while disconnected, the previous
   channel may still be retiring. Return to the worker. The next explicit
   step toward READY or STREAMING requests DISCOVER again. The callback never
   retries on its own. Bound setup time according to application policy.
7. On a fault, park the terminal. Its stream handles expire immediately.
   Keep tracking the original tickets through their retirement callbacks.
   Wait for the Host to quiesce the old session, rearm the context, attach
   a newer authenticated parent and confirm readiness. Only then explicitly
   request READY or STREAMING again. The fault stays visible through
   DISCONNECTED until the new DISCOVER completes successfully. Do not
   reinitialize the terminal or treat a FAULT carrying STOP as a normal STOP.

## Supply and play PCM

Supply one complete 320-byte frame, including any zero samples. Pass the actual
`size_t` byte count. Check for read errors first and split larger blocks into
frames before calling. During streaming a wrong size returns `AUDIO_E_ARGUMENT`
without issuing a ticket or taking a credit. Rebuild example callers for the
`size_t` parameter. The core `audio_submit` API is unchanged. Keep timing and
sequence metadata outside the PCM. No test pattern or in-band header is
required. The Host must supply a compatible monotonic clock for `generated_us`.

Set `terminal.play` and `terminal.play_user` before initialization. The
existing consume callback forwards the current RX handle, borrowed bytes,
length, sequence, local due time and `missing`. Process the bytes immediately
or copy them into application storage before returning. Never block the
worker. See `copy_pcm` in the [host test](../../tests/test_public_pcm_terminal.c).

A valid silent frame has `missing == 0`. A synthesized gap has `missing == 1`.
The callback can still run during STOP for a queued frame. Track the stream
generation as well as the sequence, which can wrap or repeat after restart.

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
backend and clock. Two fixtures exchange actual TX copies and compare every
playout byte on first START, restart after STOP and reopen after RELEASE.
The rearm tests use the real WS63 Host coordinator with modeled service
and security responses. They check credit return before rearm, a fresh
stream on the same context, RELEASE and rediscovery deadlines, and stale
parent isolation. Continue polling through fault handoff. A successful
RELEASE reply at the deadline can still produce a core timeout event.
Rearm only after the old service is quiescent. A new follower must attach
and enable follow for its own parent. These tests run without a radio.

```sh
build=$(mktemp -d)
cmake -S src/application/ws63/ws63_audio -B "$build"
cmake --build "$build" --target test_public_pcm_terminal test_public_terminal_rearm
ctest --test-dir "$build" -R '^public_pcm_terminal_' --output-on-failure
```

## Link from a separate C11 host project

Link the executable directly to the existing CMake object target
`pcm_terminal`. It supplies `pcm_terminal.h`, `ws63_audio.h`, the matching pool
definition and the host core at link time. Let CMake propagate these settings.
The target exports only these two headers. The Host still owns the opaque
context, initialization and worker.

A separate Host module that uses core headers should link privately to
`ws63_audio_core`. Both targets then receive the same pool setting, including
when `AUDIO_POOL_1440=ON`. Set that option once for the build.

Run this link check from the repository root. It checks the callback table,
format and compiled pool in both modules without opening a session. The
lifecycle test above exercises both PCM directions, including stale completions
and RX after RELEASE.

```sh
client=$(mktemp -d)
sdk="$PWD/src/application/ws63/ws63_audio"
cmake -S "$sdk/tests/pcm_consumer" -B "$client" -DAUDIO_DIR="$sdk"
cmake --build "$client" --target client
"$client/client"
```
