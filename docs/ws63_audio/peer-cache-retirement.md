# Peer state retirement before automatic PCM recovery

2026-11-01. Companion to `fault-recovery.txt` and `ssap-rx-lifetime.md`.
The complete automatic recovery and M0–M5 acceptance remain unfinished.

## Problem and actual ownership

The catalog kept discovered ranges/method/event handles and its completed phase
when binding another generation. A stale typed callback also marked the current
catalog wrong. Property state similarly retained discovered handles, read data,
media identity and copied server request IDs. A disconnected property poll could
call the native response API with an old request ID. That API does not take a
connection/generation argument; disconnected state cannot make the old ID safe.

Local registration and peer errors shared flags. Clearing all state to reconnect
would lose the registered local DB or erase an actual local registration error.
The normal control service callback forwarded results to the peer caches before
checking the callback's connection. Property discovery completion could also
overwrite the primary-service discovery completion mailbox.

## Implementation and limits

- `audio_service_catalog_retire(lcid,generation)` requires its exact prior owner,
  owning Host task and `ws63_native_ssap_quiescent`. Only peer fields are reset;
  local registered handles, local failure state and generation history survive.
  Repeated retirement is idempotent. New binding requires a strictly newer
  generation; failed native catalog registration does not publish new ownership.
  Closed/old-generation typed callbacks are ignored; malformed current-generation
  callbacks still fault the peer transaction.
- Property ownership begins on the actual connected callback, before primary
  discovery. `audio_service_properties_bind` then records the actual SSAP LCID.
  Repeated connected notification is idempotent only for the same live peer;
  it cannot resurrect a disconnected generation or reset its pending reads.
- `audio_service_properties_retire(conn,lcid,generation)` requires that exact
  recorded peer, disconnected state, owning Host task, no response callback
  executing and native SSAP quiescence. It cancels copied request metadata without
  sending it, then clears peer discovery/read/media fields. Local services and
  local failures remain. Read queues carry generation as well as connection ID.
  Foreign/disconnected callbacks are ignored before they can poison current
  discovery. A disconnected poll never responds through retained request IDs.
- Normal stage10 calls both retirement APIs after real SSAP teardown. Its new
  `PEER_CACHE_RETIRED` record means peer-cache retirement, not successful recovery.
- Fault stage99 previously returned before closing the LLCP binding. It now
  continues cleanup after parent disconnect **only for a previously attached
  PCM session**. `audio_service_session_media_quiescent` checks actual constructor,
  owner, descriptors, queues, callback activity and bindings before control
  teardown. The manager then closes/checks LLCP, checks complete service/control
  quiescence and retires peer caches. `FAULT_CONTROL_RETIRED ... state=faulted`
  explicitly preserves the failed session; no new connection or success event
  is emitted. BUSY/error never forces resource release.

The media-only witness is intentionally insufficient for core rearm: it excludes
public PCM pools and control transports. The original complete witness still
checks both native transports. Faulted endpoint/core state, source timer and
cached PCM generation must be handled before the approved reconnect/backoff flow.
The new manager path does not call rearm or reset application state speculatively.

The normal SDK property callback lacks a generation. Current connection admission
and the bound-native RX guard work together; connection ID alone is **not** proof
of old-event isolation. Pre-binding callbacks, aborted establishment before the
recorded SSAP binding, multi-peer control ownership, endpoint reset and fresh
PCM pattern/session identity remain explicit integration work. The early-failure
case is not silently certified by these retirement APIs.

## Validation and reproduction

`host-peer-cache-20261101-r2`:36 ASan/UBSan host models pass, including a new test
compiling the actual catalog and property sources with the SDK's public SSAP
types. The test tool retains six SDK headers plus hashes in its evidence output;
it does not introduce replacement protocol structs into production.

The final pre-hardware host run `host-peer-cache-20261101-r3` also passed36.
Its same-task connection model was insufficient: first hardware candidate
ed28522a (`build-pcm-peer-cache-node{1,2}-20261101-r2`) failed on BOTH boards at
stage4 with `property_response=-12` (AUDIO_E_CONTEXT), before PCM. The property
owner had been captured in the native connection callback, not the task running
the SSAP Host poll. Preserve `control-pcm-peer-cache-normal-20261101-r1` as a
failed run; neither normal PCM nor fault cleanup was verified by that image.

Correction: native connection callbacks now only post one of four bounded
connection transitions. The Host drains them in order, including during stage99,
before applying peer ownership. ISR/foreign-task producers never run property
logic. Queue overflow is explicit, retirement waits for pending transitions, and
`CONNECTION_CONTEXT` records the actual producer TID for hardware confirmation.
The model now uses producer42/Host15, ISR posting, four queued duplicates/full
queue, and pending stale disconnects before retirement. Context checks remain
strict; a timer delay or relaxed task ownership is not the repair.

The new model drives asynchronous service starts, complete typed discovery and
ten property reads, then faults/disconnects, waits for modeled native quiescence,
retires, and discovers a second generation with different remote handles/media.
It checks local registration occurs only once; current peer faults are reset
while local registration failures remain sticky; pending old request IDs are not
sent; old typed completions do not poison the new catalog; same-generation rebind,
wrong LCID, wrong task, ISR and response reentry cannot retire resources.
The service-channel model separately distinguishes media quiescence from still
bound control transports. All are models, not hardware recovery evidence.

Exploratory `build-pcm-peer-cache-node1-20261101-r1` compiled and passed existing
checks; five added PCM link checks were also applied to that ELF (37 total).
The final committed build/hardware results must be recorded separately. The
control connection callback received a subsequent narrow error-handling change;
do not call the exploratory image an exact final-source release.

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node N --service-db --service-properties --service-config --service-channel --pcm-session --pcm-restart
```

These commands build/test locally without flashing or resetting. For device
commands use the existing documented tools and the authorized301/305 pair.
Raw outputs belong under `artifacts/ws63-audio/`; normal/fault results, original
combined FAIL, formal callbacks, resource retirement and automatic recovery
must remain separate verdicts. No PCM capacity/credit/timing or TX classification
change is part of this repair.

## Corrected hardware result (5a37abd2)

Source `5a37abd2168529aeb794ef0ccf50dcf0da9d8f52`;
`build-pcm-peer-cache-node{1,2}-20261101-r3`. Both123-file source snapshots match
the commit. Both39-check PCM link audits, other linked audits and timer audits
pass; application flash exits0. G/node1 is23121305; T/node2 is23121301.

Signed image SHA-256:

- G: `b6b0c25638f31dc8f6cd28e12df7b7ebae7bcb1dbfdd424707d9b387a7982a90`
- T: `13961d366fea05664804ecf8a1afb5bc07c286f462a424a9145af560a29d0df0`

`control-pcm-peer-cache-normal-20261101-r2` directly records native connection
producer TID9 and Host TID15 on both boards. This confirms the cause of the
ed28522a context failure; the corrected image marshals those transitions instead
of relaxing the check. Both peers report `PEER_CACHE_RETIRED` after disconnect.
The two1s streams use320B/10ms and60ms cache; both restart observers pass.
Formal application callbacks197/200, digital consumption184/194, content errors,
duplicates, zero fill and ISR callbacks0. Final public pools0/credit2; native
TXPD/buffers/RX queue0. TX200/207 safely retired/collected, still UNCONFIRMED.
Normal peak stack2936/8192B on both devices, overflow0. The60s capture includes
setup/teardown; it is not60s sustained PCM. Combined PCM remains FAIL.

Two separate fault campaigns use the same images and reset one peer400ms after
both fresh official START records, with command exit0:

| Run under artifacts/ws63-audio | Reset peer | Surviving owner |
|---|---|---|
| control-pcm-peer-cache-reset-server-20261101-r1 | T23121301 | G23121305 |
| control-pcm-peer-cache-reset-client-20261101-r1 | G23121305 | T23121301 |

Both survivors emit exactly one `FAULT_CONTROL_RETIRED generation=1 ...
state=faulted` after the actual failure, disconnected callback and
`PCM_CONFIG_CLOSE`. Snapshots1/2 at about2s/5s after initial fault observation
show public TX/RX, native RX, TXPD, buffers and queued/inflight/completed counts0,
credit2, and source deadline active=0/armed=0. Initial T snapshot has two public
TX slots still owned (one queued, one completion), credit0; those are genuinely
drained on later polls, not cleared to manufacture the later result.

The retirement marker falls between snapshots1 and2; it has no independent
timestamp. This does not prove a complete two-second stop upper bound. There is
no new START or fresh PCM after the marker. Original fault results stay FAIL;
core/endpoint remain faulted. These tests verify safe old control/cache retirement,
**not** automatic reconnect/rearm or the five-second audio recovery target.
The reset peer's lost in-flight RAM counters cannot be treated as reclaimed
resource evidence. Pending server request cancellation was modeled, not forced
on hardware during these steady-stream faults.

Evidence inventory `artifacts/ws63-audio/peer-cache-evidence-20261101-r1/release.json`
pins244 files: failed and corrected builds/flash metadata, normal/fault original
UART/campaign/results, independent analyzer replays, host results/SDK headers,
and static stack/timer reports. All four analyzer replays equal their original
results; none changes the combined acceptance. Fault inventory additionally
checks reset execution, failure/disconnect/close/retirement ordering, later zero
pool snapshots and inactive deadlines, and explicitly records no recovery.

Use `control_campaign.py NEW --node1-build BUILD_G --node2-build BUILD_T
--client-serial 23121305 --seconds 60` for normal capture; add either
`--reset-server-after-stream-ms 400` or `--reset-client-after-stream-ms 400` for
the respective fault. These commands reset the authorized devices. Replay with
`analyze_control.py RUN --output RUN/independent-replay.json`; its nonzero exit
is expected while overall PCM acceptance fails. Never waive this exit globally.

Next integration: retire the endpoint/source/report state, invoke guarded core
rearm, clear connection-manager mailboxes only after producers/old callbacks are
accounted for, then apply250ms/1s/4s backoff and rebuild the session. The current
restart test pattern depends on local stream generation; a reset peer's local
counter differs, so cross-peer generation equality cannot be assumed for future
recovery content validation. Preserve the existing restart comparison and define
the recovery test pattern/session evidence explicitly; do not add private PCM
headers or accept stale payload to make the run pass.
