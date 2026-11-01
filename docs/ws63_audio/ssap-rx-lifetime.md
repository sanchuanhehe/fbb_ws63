# SSAP queued RX lifetime before PCM recovery

2026-11-01. This is a WS63 native ABI repair, not an automatic-recovery or
ordinary-SLE hardware acceptance claim. M0–M5 remain incomplete.

## Independently checked native evidence

Reproduce with `python3 tools/ws63_audio/audit_service_abi.py NEW --lifecycle`.
The tool extracts objects, symbols and function-section disassembly, retaining
commands, source provenance and hashes in `artifacts/ws63-audio/NEW/manifest.json`.
It reads local archives only, with no flash, reset or device access.

Pinned libraries:

- `src/protocol/bt/host/gle/ws63-liteos-app/libbth_gle.a`:
  `b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0`.
- `src/protocol/bt/host/bg_common/ws63-liteos-app/libbg_common.a`:
  `c81835b9afd169ce619e09626478714a627ee82efa609035345829adf1a835e5`.
  Formal Host-overlay builds now reject a different common FSM archive too.

Offsets below are within the named original function section, not linked PCs.

| Direct evidence | Consequence |
|---|---|
| `gle_ssap_manager_ui.c.obj`, `ssap_recv_tm_data_cbk`: +0x4a allocates a 10-byte envelope; +0x98 allocates size+4 for the buffer; +0x126 checks event type7; +0x136/+0x13c select cancellation/consumer; +0x144 posts `fsm_event_func_external` | Ordinary SSAP input is copied and consumed later. Borrowed transport input cannot be retained. |
| `gle_ssap_manager.c.obj`, `ssap_recv_data_ind_cbk`: +0..+0x10 reads LCID and looks up the current link; +0x1a rejects NULL instance; +0x42 loads the current transaction | The original queued envelope has no audio generation check. A reused LCID may select another connection. This is a static hazard, not a captured hardware corruption. |
| Same consumer +0xa0..+0xc4 frees buffer and envelope on common exit | Passing stack/fixed-pool storage to this consumer is invalid. Keep its allocator ownership. |
| `gle_manager.c.obj`, `gle_fsm_free_arg` +0..+0xc frees only the third argument | Its cancellation does not visibly release the nested RX buffer. This is a static cancellation-path ownership gap, not a measured system-wide leak rate. |
| `gle_ssap_server.c.obj`, delete-link +0x50 removes the link, +0x5c calls `cs_tl_done`, +0x84 frees the link allocation | Link disappearance alone does not prove the global FSM queue has drained. |
| `cs_ui.c.obj`, `cs_tl_done` +0x1e clears the transaction; +0x2a..+0x3c drains its task list | This is a per-link task list, not cancellation of all pending copied receive events. |
| `fsm.c.obj`, `fsm_event_func_external` +0x74..+0x7e calls cancellation synchronously if the scheduler is unavailable | A slot must already be owned before enqueue; do not touch it after enqueue returns on the assumption it is still live. |
| `schedule_loop` +0x4a..+0x7c chooses one execution or cancellation callback; `fsm_q_buf_done` +0x30..+0x3c cancels queued items | Completion and cancellation are alternate ownership exits. No assumed time-delay or FIFO barrier is used. Internal events are prioritized ahead of the external queue. |

Extraction history: `ssap-lifecycle-abi-20261101-r1` retained the failed attempt
to locate the common FSM function in the Host archive; r2/r3 completed the
separate-library investigation. Use the final tool for a complete manifest.

## Implemented ownership boundary

`platform/ws63_native_ssap.c` retains the existing single-consumer routing:
extension methods/events go to their fixed ingress queue; unbound links keep
the original native producer. For **already audio-bound** links, ordinary SSAP
PDUs now use a bounded native-event owner with four slots per binding.

Each slot records binding, generation, FSM instance and the two allocated
copies. It does not implement another SSAP parser. The original
`ssap_recv_data_ind_cbk` remains the sole consumer for these PDUs, and receives
the same envelope/buffer ABI. It is called only on the owning Host task, while
the binding is active, neither closing nor faulted, in the recorded generation,
and still references the same actual native TL and FSM instance.

Stale input/cancellation frees both copies without a protocol or application
callback. Queue exhaustion/allocation failure faults the bound transport through
its next normal Host poll; no fabricated response or successful submission.
The pending count remains held until the original consumer and any callbacks
return. Detach/quiescence cannot succeed while a native event still owns a slot.
Link deletion may defer detach; subsequent Host polls retry after actual drain.
BUSY is counted as deferred rather than falsely reported as an unsafe detach.

This retains native **control-plane** allocations, bounded to four pairs per
binding (at most 10+1504 bytes per pair before allocator overhead). It does not
add PCM per-frame allocation, enlarge media credit, queues or playout delay.
FSM storage and allocator overhead are separate; this is not a total RAM budget.
The native shared FSM queue can itself allocate additional blocks, and its
allocation-failure behavior is not repaired by this change.

## Verification and remaining boundaries

- `host-ssap-epoch-20261101-r2`: all 35 ASan/UBSan host-model tests pass.
  New cases retain native messages across disconnect and exact TL-address/LCID
  reuse, reject rebind before drain, deliver fresh-generation input, cancel both
  asynchronously and inside enqueue, exhaust the four slots, fail either
  allocation, and attempt detach from inside the original callback. Allocations
  and frees balance; stale/cancelled input never reaches the protocol mock.
- `build-pcm-ssap-epoch-node1-20261101-r1` cross-build passed. This exploratory
  build predates the final additional link checks; it is not a source-commit or
  hardware release claim. Final ELF checks additionally verify that both queued
  callbacks reach the owner, the owner reaches the original consumer/free, and
  borrowed ingress installs the guarded callbacks on the native FSM.
- Main connection-manager recovery, per-peer catalog/property/endpoint reset,
  and fresh formal PCM delivery after reset are still unfinished. A safely
  drained SSAP binding alone is not proof that every old control callback or
  media resource has retired.
- Messages queued **before audio binding**, initial information exchange,
  native discovery/application callback identity, and ordinary unbound SLE keep
  their original path. Their lifetime must be checked before claiming a general
  reconnect contract. This change must not be described as global Host queue
  isolation or full ordinary-SLE regression.
- No TX outcome classification or bit13 interpretation changed. Cross-build,
  model, on-device normal control, forced cancellation and automatic recovery
  remain separately reported scopes.

Hi3322 comparison: its copied control-message/task handoff motivates separating
ownership from protocol results. The offsets, allocator ownership and guard here
are established from the pinned WS63 archives above; no Hi3322 internal ABI or
latency claim is imported.
