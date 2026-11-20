# First original non-normal native event witness

2026-11-21, implementation base8fe734f7. M0–M5/high-format/low-latency/AUTO
remain ACTIVE. This closes one missing diagnostic interface during continued
formal PCM testing; it does not repair the scheduler or grant qualification.

The frozen source-window ABBA stopped3/4 at G301:next639=settled639,
normal638+LATE1,all references/resources quiet,core fault0. Fourth A was not
executed. Evidence source-window-hardware-20261121-r1/gate-failure.json retains
that FAIL. Event number/time/phase were missing; no causal attribution is made.
Current boards are revision2 B T305/G301,RELEASE/quiet/CPU resumed; next hardware
must use readiness-source-window.../round-03 actual flash receipts and ELFs.

## ABI and capture boundary

Pinned libbgtp.a SHA256
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f,
object evt_task_gle_iob.c.obj,evt_task_gle_iob_late_cbk+0x1e reads info+8 and
stores event to env+148; native code decrements active byte7, sends its existing
FSM message, checks rescheduling and returns0. This does not identify its
upstream late cause or any air result. Source disassembly is the already
retained abi-secure-rx-layout-20261103-r1/evt_task_gle_iob.c.obj.asm.
No unverified other info bytes are read as timestamps, and no Hi3322 offsets
or time units are transplanted.

Existing event_enter validates the live task/parent/installation and ledger.
Only LATE/SKET enters a cold noinline helper under that existing IRQ exclusion.
It copies resident scalars: exact16-bit native event,64-bit ordinal expanded
against the pending bitmap/settled frontier,original next/frontier/active,
parent/installation/role/handle,latest programmed local/fine/remote/map snapshot
and native cooperative lease sequence/held/intent. A valid expansion must name
an actual outstanding reference within32. The first record is immutable;
subsequent non-normal calls only increment a saturating seen counter. Overflow
is explicit. Original callback runs exactly once. The original leave path
records its raw result/active-after only for the first token,then performs the
unchanged original completion/fault logic. Duplicate/stale-generation tokens
cannot overwrite the first result or a new installation.

Token adds a flag in old padding: WS63 token remains16B (compile-time checked).
Metadata <=128B per existing binding,2 slots, outside large binding construction
assignments. There is no new PCM queue,task,allocation,notification,MMIO/clock
query,ISR printk or application callback. The normal path adds only the branch;
no fresh timestamp is generated. latest-program context applies to the event
ONLY if its matching flag is set. Otherwise program/map fields are explicitly
unmatched snapshots. Even matched scheduled time is not actual callback CPU
time,RF time or end-to-end latency. Parameter lease identity can aid correlation
but does not alone prove which control transaction caused a non-normal event.

## Ownership and reporting

ws63_native_iob_event_anomaly_read() is task-only,exact constructing Host,
handle,parent generation and installation; failure leaves output unchanged.
Captured metadata survives actual native retirement until slot reuse; it never
reads a freed Controller object. New installation clears it with the existing
ledger. STOP reuse does not erase it. One small noinline cold report avoids
adding the struct to the main report frame; it emits NATIVE_EVENT_ANOMALY and
CONTEXT only through the existing task/retired map-report outlet.

native_event_anomaly_version1 is typed and paired in new service-channel SDK
manifests/captures. event_fence_evidence.anomaly() validates exact owners,
first ordinal/event/pending identity,seen vs original LATE/SKET counts,explicit
unexercised zeros,context-match flag and no invented CPU timestamp. It reports
evidence integrity separately from all_native_events_normal. Valid LATE
metadata must NEVER grant the original allnormal campaign gate. Historical
version0 logs/results remain unchanged; undeclared/missing metadata fails
observation. The linked call-edge audit checks capture has no clock/print/
allocator/Controller query and original event completion remains connected;
it is not an IRQ WCET or semantic execution proof.

## Verification and next hardware boundary

Commands/logs: artifacts/ws63-audio/event-anomaly-software-20261121-r1.
Clang ASan/UBSan executes real event/config/report code with native scheduler,
MMIO,clock,original callbacks and allocation supplied by existing fixtures.
Coverage: first LATE,subsequent SKET without overwrite,out-of-order completion,
16-bit wrap to ordinal65537,wrong Host/ISR/generation/installation,failure
no-output,retired read,slot reuse,raw callback failure and unchanged fence fault.
Model callbacks are not hardware success. Python tests cover missing/duplicate/
wrong-owner/impossible ledger fields,unmatched context,legacy/paired versions
and forbidden linked calls. Full output and exact CMake/CTest commands saved.

Reproduce no-device checks:
  python3 -m unittest discover -s tools/ws63_audio -p test_native_event_anomaly.py
  python3 -m unittest discover -s tools/ws63_audio
Use saved CMake/CTest command arrays with a fresh isolated /tmp build dir.

Next: two SDKs,then configs/pcm-native-event-diag.json two roles,0 retry,
2 nominal3s sources/endpoint,40s observation. source-slack rev2 remains explicit
and unpromoted; cache60ms,r1/local2ms,credit2,A/R,PHY/event/BODY/storage unchanged.
Actual first non-normal event stops further rounds after safe retirement;
non-reproduction in two short runs is not root/recovery proof and is not grounds
for repeated unchanged tests. Keep the witness for later required protocol,
security/recovery/long tests. Hardware drivers WILL flash/nRESET authorized
23121301/23121305 only,with real current-image quiescence preflight. No309/RF,
LA or ES8311 operations. No third-party,calibrated E2E or full audio claim.

Software milestone:5 relevant actual-C Clang ASan/UBSan tests passed (four
CTest cases plus original native-config executable),1618 tool tests passed;
three old complete source-window results replay identically and remain FAIL.
The initial full suite's two64-bit consumer-header assertion failures are
retained in tools-header-initial-failure.log; only the target guard was corrected,
not the WS63 token-size requirement. Capacity1/omitted/saturation are explicit;
additional non-normal events are counted but not all individually captured.
SDK link/stack verification and hardware trigger evidence are still pending.

SDK freeze from7675abc4: both node images passed78 actual linked audits,
including sized FUNC first-entry/getter/cold-report/unchanged-complete edges.
Static component SRAM inputs156136B (+224B metadata vs prior155912B),not full
system RAM. Selected OPEN2912B,RX608/576B,submit192/224B unchanged. Entry48B,
leave32B and main map_report528B match prior image; new rare capture16B,
cold report224B,getter32B. Token16B target assertion passed both SDKs. None of
these is a complete IRQ/ROM/exception/WCET bound. Signed/ELF/map/assembly hashes
and stack commands are in event-anomaly-sdk-20261121-r1/freeze-summary.json.
Next immediately execute the fixed independent diagnostic (old round03 actual
B2 receipt/ELF preflight); original event/quality gates still apply.
