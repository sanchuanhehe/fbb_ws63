Host callback wall and handler time (diagnostic BODY only)
  --pcm-host-wall uses the existing Host stages, paired deferred wakes and
  cumulative IRQ totals. Select either the retained secure 30 s normal STOP
  profile or its explicit 3 s observation, with the same watchdog hooks.
  host_wall.py BUILD_DIR FIRST.bin REPEAT.bin validates two separate 508 B
  post-retirement AP1 reads at host_wall_report against the pinned ELF layout
  (llvm-nm) and prints JSON. It neither opens a probe nor flashes or resets a
  device. Use runtime_image.ap1_read_command with record_range(BUILD_DIR)
  for the bounded range. Check the device and flash receipt independently.
  Counts cover 192 consecutive posts after a completed source job. Each
  interval belongs to its preceding marker. Wall minus bracketed IRQ time
  still includes preemption. An outstanding deadline is not proof that the
  subsequent post is unnecessary. Tests: python3 -B tools/ws63_audio/test_host_wall.py

Source accounting replay
  Source accounting revision 1 uses the Host snapshot bounds in the source,
  post and flush readers. Use source_distribution_evidence.py with
  --replay-current to replay a trusted local campaign with its frozen observer,
  compare the retained verdict, and save a separate current-reader report.
  This command reads UART and build evidence offline. See source-host-job-budget.md
  for commands, timing boundaries and results.

Source Host accounting finite hardware receipt (2026-11-24)
  c50b1fc2/c24d2f19, frozen configs/pcm-source-accounting.json: two role rounds
  completed,original quality FAIL/FAIL,zero retries. Source-note ownership and
  tracked resource/image/credit safety pass separately from media and timing.
  Current source/post/flush reader still applies the old producer accepted-time
  bound despite accounting1 declaration. Original source_flush/rx_chain and
  independent prefix association remain FAIL;do not ignore or silently widen.
  Next:explicitly version/propagate that reader contract and replay saved raw
  logs into NEW reports without changing original results or running new trials.
  See source-host-job-budget.md for exact gap,counts,times,hashes and read-only
  accounting/index commands. Hardware used existing authorized application
  flash/nRESET;no309/RF/LA/I2S. Model,SDK,hardware and full goal remain separate.

Source attempt -> owning Host accounting (still serialized)
  --pcm-source-owner now additionally declares pcm_source_accounting_version1.
  SOURCE_ACCOUNT_POLICY identifies post-handoff Host queue/credit/observed and
  accepted sample snapshots; original producer/generated/submit times remain.
  Missing/mixed/invalid typed declarations fail before/at evidence review;
  legacy version0 stays explicit. No wire change,PCM queue or credit increase.
  Same bounded work note survives cancellation; wrong identity prevents rearm.
  Existing snapshot checks pending0 using actual ELF addresses; snapshot retains
  its documented halt/resume scope and never frees a still-referenced object.
  Actual C targets test_source_owner_endpoint/test_source_owner_zero_endpoint;
  related Python: test_source_owner,test_pcm_profile,test_service_timing_evidence,
  test_control_campaign,test_stack_audit. No device actions in these tests.
  SDK/link and two-board acceptance are separate; see source-host-job-budget.md.

Period target IRQ-clock diagnostic and finite receipt (default OFF)
  --native-period-irq-clock requires --native-period-cost and its existing owners.
  Two bounded copies of the last stored native ISR clock at install/post-push;
  no new radio/TCXO read or ISR printing. Four cold task lines per board, typed
  owner/lease/event pairing; invalid/missing metadata fails observation without
  changing the original native/media result. Not necessarily current IRQ entry.
  configs/pcm-period-irq-clock.json: two fixed role rounds, two nominal3s sources
  per board,40s UART observation,0 retry; executed once each, quality FAIL/FAIL.
  16 clock records complete; old LATE88 is not reproduced or explained. See
  native-event-anomaly.md and source-host-job-budget.md for identities, finite
  results, exact commands, whole-job budget, memory, failures and remaining work.
  Host C: target test_native_period_irq_clock; ctest -R native_update_existing_IRQ_clock_
  Tools: PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_event_source test_pcm_profile test_service_timing_evidence test_control_campaign
  Software tests do not access devices. Existing flash/campaign tools DO program
  application/nRESET; snapshots/readback use their documented halt/resume or
  passive-read scope only after retirement. No factory AT or RF in this batch.
  Independent accounting/distribution/index replay commands are in the budget
  document; they do not flash/reset, change raw inputs or turn quality FAIL into
  PASS. Evidence: artifacts/ws63-audio/period-irq-clock-hardware-20261124-r1.

source-slot fixed hardware receipt (2026-11-24)
  source-slot-hardware-20261124-r1 is the retained pre-UART capture rejection;
  r2 contains two controlled slots, original quality FAIL/FAIL and G301 event88
  LATE in slot2. No extra trial. Whole-image/pool/source-borrow/custody receipts
  and accounting/32 saved PCM CRC checks are separate from quality/air proof.
  Read-only replay/index commands and boundaries: source-host-job-budget.md.

Capture metadata projects pcm_source_owner_version and pcm_source_slot_version
as one typed pair through coordinator_revisions. Missing/invalid/mixed declarations
remain rejected before device access. CLI sentinel preflight is software only;
source-slot-hardware-r1's rejected capture remains failed, not a PCM trial.

2026-11-24 source-slot finite regression recipe
  configs/pcm-source-slot.json pins dba18b18 SDK images and unchanged media/radio
  settings; G305/T301 then G301/T305 once each, two nominal3s streams/40s UART.
  New source slot identity and STOP borrows are private, not wire or concurrency.
  Reuses existing flash/campaign/snapshot/image/task/accounting tools below.
  SDK/static/model success is not hardware/air or quality acceptance; retain FAIL.

2026-11-24 source-slot v1 / source-attempt retirement
  --pcm-source-owner now declares pcm_source_slot_version=1 for the private
  atomic source stamp and terminal-control source-borrow barrier. No new wire
  fields,PCM queues,capability or concurrent mode. Old builds default to0.
  Existing link/stack audits follow the actual stamped/shared constructor;
  periodic_native_snapshot uses actual ELF layouts for source id/serial/borrows.
  A nonzero live borrow fails quiet; persistent registration serial is reported
  separately. Snapshot still halts/resumes only; no reset/free/application calls.
  Host proof: test_host.py NEW_NAME --sanitize --temporary-build. See
  source-host-job-budget.md for the final1667 tests,105 tool checks and limits.

2026-11-24 dispatch-expiry regression recipe
  configs/pcm-dispatch-deadline.json freezes exact b61c7ecf application images,
  unchanged build flags and two finite G/T slots; it is not a performance PASS.
  Existing build_audio/control_campaign, serial_flash, resource/readback and
  review tools were reused. Flash/reset actions stay in the declared hardware
  driver; accounting/verify commands below are read only. Full commands, raw
  results and the one-batch driver are retained under dispatch-deadline-* in
  artifacts/ws63-audio; source-host-job-budget.md records evidence and limits.

2026-11-24 source-owner finite batch accounting (read only)
  source_owner_accounting.py ROUND_DIRECTORY NEW_REPORT.json
  Use --round 1 or --round 2 to analyze only one slot with a complete capture
  and review. The report names the other frozen slot as outside its scope.
  An interrupted slot without those inputs cannot produce a report.
  Python standard library plus existing ledger readers; requires two completed
  SOURCE_OWNERv1 controlled-boot slots, matching source/owner/public/native/STOP
  counters. Reconstructs32 saved declared-pattern PCM CRCs independently in Python.
  No device access/reset/flash or raw-input mutation; refuses existing output.
  Accounting_consistent is not media PASS. Public validity UNKNOWN/HOST_LATE
  counters are not native-RX gap totals/admission-only losses. Queued expiry,
  UNCONFIRMED,air outcome and peer formal/consumer results stay distinct.
  Native gaps/per-zero closure,RF/MIC/unique association,E2E/throughput remain
  explicit unverified fields. See hardware-accounting-scoped.json and its equal
  read-only replay under source-owner-integration-hardware-20261124-r1.

2026-11-24 post-retirement runtime readback
  runtime_image.py SERIAL BUILD NEW_ARTIFACT_OUTPUT --flash-record FLASH/metadata.json
  --resource-snapshot POSTFLIGHT/SERIAL/snapshot.json
  Dependencies: pinned local OpenOCD, RISC-V ELF tooling and Python. Select
  --coupler-rf for 23121301/23121309 and a matching coupler flash receipt.
  Requires exact image/ELF and this flash-record's quiet/resumed snapshot before
  creating output or accessing USB. Reuses the old sequential2000kHz AP1 method;
  reads padded application, prepare SRAM, policy, IRQ table/registration and
  finish TCM. No flash/reset/halt/write or application calls. Stores raw bytes,
  config, command/PID/log and comparisons; image identity is not PCM acceptance.
  The first AP1 read error stops remaining reads and still attempts the final CPU
  state observation. A read error or incomplete byte range fails verification
  even if OpenOCD terminates normally. The tool does not retry.
  Use --application-only for a candidate without the IRQ/prepare audit profile.
  It requires the flash receipt to match the exact application start and padded
  end address. Its single dump verifies the signed application and erased padding.
  Full runtime checks remain the default. No factory AT commands.
  periodic_native_snapshot additionally checks SOURCE_OWNERv1 active/busy0 in
  its coherent post-retirement halt/resume snapshot. Lease matching, never
  started, and the prior stop result are reported separately; they do not
  replace actual quiescence or make a historical parked lease a resource leak.
  Native retirement/credit remain independent. Use only after the caller has
  verified its experiment is finished and owns the adapter; no timeout retry.
  periodic_native_snapshot.py SERIAL BUILD NEW_ARTIFACT_OUTPUT --flash-record
  FLASH/metadata.json --body-restart-resources checks two 32-byte signed-image
  witnesses through AP1 before halting. A mismatch or missing witness produces
  no ELF-addressed resource values and no halt request. Whole application and
  runtime code identity use runtime_image.py after a successful capture.
  review_pcm_round.py ROUND_DIRECTORY INDEX --output NEW.json consolidates the
  prior finite diagnostic safety review. Read-only inputs, no device action;
  never overwrites raw round state or promotes known media-quality FAIL. Replays
  on archived rounds must write outside sealed evidence. Runtime dispatch may
  come from this round's explicit runtime_paths or the original archived layout.

2026-12-06 held RX successor timer coverage
  With the existing bounded RX entry and separate source timer, the signed
  build now marks pcm_rx_cover_advance_version=1. The source timer link audit
  checks the call after timed dispatch separately from the older retry before
  dispatch. Pass rx_advance=False with archived pre-change ELF inputs. The
  DEADLINE_RX_ENTRY retry total includes the successor arm in this new build.
  Counters and link checks do not report application delivery or RF.

2026-11-24 source owner actual serialized-relay integration (default OFF)
  Add --pcm-source-owner to the exact retained normal-STOP/PSK4M BODY recipe.
  Same pending borrow, priorities, PCM/radio/deadlines/credit; not concurrency
  or performance proof. SOURCE_OWNER_POLICY/CYCLEv1 are cold task records.
  Build marker + actual sized call-site checks require owner generation/public
  copy, live alignment, close/read and the retained work admission guard.
  Paired owner revisions must match; formal BODY accounting validates monotonic
  leases and per-cycle source/copied/declined/skipped deltas independently of TX
  retirement and peer delivery. No missing-evidence waiver.
  Test: test_host.py NEW --sanitize; PYTHONPATH=tools/ws63_audio python3 -m unittest
  test_source_owner test_relay_source test_body_restart_evidence test_source_distribution_evidence
  test_normal_stop test_rx_wake_drain. Builds/tests do not flash/reset devices.
  With the retained timed BODY and RX wake drain profile,
  --pcm-rx-after-llcp checks the FIFO head once after LLCP. The same
  budget-one receiver handles a matching live stream. RX_AFTER_LLCP in
  the cold report counts ingress attempts and accepted assembler input.
  It does not count formal delivery. The named actual_BODY_RX_after_LLCP
  CTest cases and test_rx_wake_drain cover the host path and evidence.
  Add --pcm-source-after-llcp to the retained --pcm-host-source-early and
  --pcm-rx-after-llcp profile for one guarded prepared-source retry before
  properties and channel polling. The image audit checks ordering and the
  existing claim/flush calls. SOURCE_AFTER_LLCP records checks and actual
  priority polls after retirement. The paired observer validates scope and
  counts. Build and analysis do not access the boards. Deployment uses the
  separately frozen application-range preflight, flash and control trial.
  --pcm-claim-before-root-rx is a default-off comparison for the retained
  periodic BODY, early Host claim and RX custody options. It uses the existing
  claim guard before root RX and retains the normal receive-first retry when
  refused. SOURCE_BEFORE_ROOT_RX is a cold boot-level count of exercised
  priority polls; formal delivery is checked independently. The build and CTest
  test_control_before_root_claim do not flash or reset hardware.
  --pcm-rx-queued-wake-defer selects WORK_RX_DRAIN v4 with the existing
  RX wake drain and source preparation flags. It retains ordinary reasons
  for the same queued Host slot. Deadline wakes and available preparation
  keep immediate notification. The cold queued_deferred counter counts
  suppressed event writes in that stage. The host test and linked audit do
  not access, reset or flash a board.
  --pcm-source-after-auth adds a single guarded same-post source check after
  parent authentication and before CHANNEL. Requires the secure 320 B BODY
  restart profile, composed RX retention, existing post-LLCP claim, Host
  wall and TX cutoff. Do not mix it with the producer SUBMIT comparison,
  channel tail RX or a pre-root claim. Both manifests and signed images must
  match. build_audio.py produces source-after-auth-link-audit.json using
  ELF function call sites. It neither flashes nor resets. The existing
  control_campaign.py --periodic-body-capture resets both named boards.
  The offline reader checks CYCLE_AUTH_CLAIM and up to two CYCLE_AUTH_SAMPLE
  records per retired generation against CYCLE_TIME. Run from the repo root
    PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_rx_wake_drain
  A valid idle cycle is unexercised. A flush return does not prove delivery.
  --pcm-relay-submit-defer is an opt-in local comparison with RX last-good
  v2, queued drain v4, Host deadline deferral and the prepared source owner.
  Only the producer's own SUBMIT before enqueue can skip its event write.
  The usual Host slot consumes the reason. Cancellation still rearms it.
  build_audio.py records pcm_relay_submit_defer_version=1. The campaign
  checks that declaration against the signed image before device access.
  The cold RELAY_SUBMIT_WAKE record counts skipped writes and FSM-loss
  restores. It cannot quantify saved CPU time or successful PCM delivery.
  From the repository root, run the no-device tests with Python 3 using
  PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_relay_submit_defer test_rx_last_good
  Run the test_relay_submit_original and test_relay_submit_defer CTest
  targets with the normal host build. Neither test writes or resets boards.
  See docs/ws63_audio/native-tx-copy.md for the frozen two-end comparison.
  Add --pcm-channel-tail-rx to that same source profile to check the held
  receive target after the normal channel poll and before the public core.
  Only due work enters the existing held-RX guard. The signed image audit
  checks ordering and the call to that guard. CHANNEL_TAIL_RX records attempts
  after retirement. Formal callbacks and sink records carry delivery evidence.
  With secure periodic BODY and retained normal STOP, --pcm-duration-ms 30000
  selects the explicit 30s source declaration on each of the two streams.
  Build both nodes with the same duration. Use --periodic-body-capture with
  at least 75s to include both source windows and control setup/retirement.
  The observer reads the actual first and last source completion per stream.
  build_audio.py signs images only. control_campaign.py resets the selected
  boards for capture. It expects the pair already flashed and verified.
  Source/RAM owner and the next exact-parameter hardware gate are documented in
  docs/ws63_audio/source-host-job-budget.md. Prior inactive-module result below
  remains historical; full1667 model success is not SDK/radio acceptance.

2026-11-23 PCM源所有权（历史：当时尚未接活动固件）
  复用 test_host.py NEW --sanitize；依赖CMake/Clang/Python，输出源码快照、命令、
  构建日志和JUnit到artifacts/ws63-audio/NEW，不烧录/复位/修改设备。
  independent_pcm_producer_public_core_interleaving运行实际audio_core/PCM生成器，
  仅调度/时钟/native退休为夹具。1658全量及最终补充断言1/1见
  pcm-source-owner-software-20261123-r3。原/tmp配额和retained-header构建失败保留。
  /tmp空间/配额不足时不用--temporary-build；运行完成后可删除该轮可重建build，
  须保留源码/result/JUnit/log和明确cleanup记录。不能删活动构建或其他任务目录。
  运行入口/边界/后续两角色短测见docs/ws63_audio/source-host-job-budget.md。

显式core-dispatch版本1还有公开准入拒绝时，formal追加public_source_rejection_version1
及public_source_rejections，复用source_rejection_observation的原有界8条读者。
记录完整检查不等同于数据交付通过，native TX拒绝归档另行保留。旧版本/零拒绝报告
形状不改；不按文本猜旧source的时间契约。128相关工具测试及真实UART重放均保留
原总FAIL，无新SDK或硬件动作。说明见ssap-prebind-owner.txt。

BODY离线报告的失败分项（2026-11-23）
  body_restart_evidence保留严格source_core_dispatch失败，并返回其余实际解码分项。
  仅失败路径增加checks.source_core_dispatch=false和evidence_failure version1；
  不放宽完整population、不把保留的PCM/native/map事实升级为整轮通过，有效旧报告不变。
  analyze_control.py RUN --output NEW.json只读既有UART并另写新结果；原FAIL仍应退出1。
  依赖Python标准库，不访问/烧写/复位设备。--read-only不写结果；勿覆盖封存文件。
  定向测试：PYTHONPATH=tools/ws63_audio python3 -m unittest test_body_restart_evidence test_source_distribution_evidence test_channel_map_evidence test_pcm_observation_evidence test_source_prefix_budget
  模型/真实UART重放分开，完整记录见docs/ws63_audio/ssap-prebind-owner.txt。

2026-11-23 existing core TX dispatch boundary (default OFF)
  Add --pcm-core-dispatch to the exact retained normal-STOP BODY/source/core
  recipe. Requires paired normal STOP, native event/CANCEL evidence. Reuses
  core tx_poll dispatch clock before lending PCM, owned WS63 public context only, same source ticket/post
  first4 per stream. No new clock/queue/media policy; bounded record costs remain.
  Manifest pcm_core_dispatch_version1; CYCLE_CORE_DISPATCH v1 only after retire.
  Existing source_distribution_evidence dispatch_policy/dispatch_observation
  validate complete same-owner prefix against CYCLE_CORE_PREFIX; zero/missing
  stamps never become measured zero time or a budget/RF/quality pass.
  Run: PYTHONPATH=tools/ws63_audio python3 -m unittest test_source_distribution_evidence
  Build/link audit: build_audio.py NEW [existing recipe] --pcm-core-dispatch.
  Dependencies: existing SDK/compiler/Python as below. Inputs: frozen build,
  campaign/UART/core prefix. Outputs: manifest/ELF audit and normalized formal
  source_core_dispatch; raw artifacts stay under artifacts/ws63-audio/.
  Offline tests/builds do not operate devices. Existing serial_flash/control_campaign
  WILL flash/reset only authorized boards after quiet preflight; no new RF entry.
  Default-OFF old complete FAIL reports remain identical. See source-host-job-budget.md.
  Fixed 2fe75027/93b47b88 hardware receipt: two role rounds, zero retries;
  32 dispatch points and 16 exact last-stream claim joins complete. Both original
  quality verdicts remain FAIL. Read-only accounting/dispatch-accounting and
  indexed raw inputs: artifacts/ws63-audio/core-dispatch-hardware-20261123-r2/.
  Replaying those scripts writes same-value derived JSON only, never devices.

2026-11-21 exact update target prepare wall partitions (default OFF)
  build_audio.py current event-source BODY recipe + --native-period-cost.
  Requires normal BODY media updates; one owner/version across all component C.
  Only five TCXO samples at each first effective update START (two normal test
  transactions),no normal-frame clock/new radio latch/queue/ISR print. Observer
  cost remains in measurements; final wrapper time is BEFORE native EEQ push.
  Manifest native_period_cost_version1,retired IOB_UPDATE_COST v1. Reuse
  event_fence_evidence.period_cost and actual linked period_cost_linked;
  owner/group/lease/local identity,phase order and complete newline checked.
  Test: PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_event_source
  C tests: native_update_target_cost_* and native_period_effective_program_*.
  Offline tools/builds do not use devices; existing flash/reset/campaign WILL
  operate authorized boards only after quiet preflight. No new capability,
  air/latency/root-cause or quality waiver. See native-event-anomaly.md latest.

2026-11-21 single-PDU collection cutoff counters
  Reuse tx_acceptance_evidence.window_rejections(UART_bytes,parent_generation).
  Inputs: retired TX_WINDOW_SCOPE v1 and manifest native_tx_window_counter_version1;
  outputs: unique record/version/owner/task/saturation checks and receipt/pre-copy/
  post-copy/publication counts. Scope is native owner lifetime,not final deadline,
  air/MIC/peer reception or a performance verdict. Old acceptance readers unchanged.
  Run: PYTHONPATH=tools/ws63_audio python3 -m unittest test_tx_acceptance_evidence
  Python only; offline parser/tests do not flash/reset/access devices. SDK/normal
  authorized serial_flash/control_campaign actions retain their existing effects.
  Reproduction and distinction from TX_ACCEPT_SCOPE: source-host-job-budget.md.

2026-11-21 CANCEL trace hardware result
  Existing two-role diagnostic executed2/2,zero retries;2562 native normal,
  CANCEL/LATE0. Positive cancel record remains hardware-unexercised;old B
  CANCEL2/history not fixed. Do not append blind reproduction runs. Formal1292,
  consumed1275,zeros1030;both original quality FAILs retained. 32 bounded callback
  CRC checks pass,not all-payload capture. Resources/credit2/CPUs retired;current
  T305/G301 cancel-trace round02 real receipts/ELFs are required for next access.
  Native-event-anomaly.md gives exact source spans,failures and4 byte-identical
  offline reproductions. No309/E310/RF/LA use or full-goal success. Continue real
  source/Host/RX budgets with existing witness,not a new long prerequisite.

2026-11-21 bounded native CANCEL identity
  Service-channel builds now declare native_cancel_trace_version1. Existing
  event_fence_evidence.cancel_trace validates two separate program identities,
  owner/group/wrap/counters and explicit omitted records; no old all-normal or
  quality waiver. Shared context is last-program metadata,not callback CPU time.
  Run: unittest discover -s tools/ws63_audio -p test_native_event_anomaly.py
  Dependencies Python/Clang/CMake/SDK as before; tests/builds do not use devices.
  Inputs manifest/ELF/retired UART; outputs cancel-trace-link-audit and independent
  JSON. Existing native-event-diag recipe may flash/reset301/305 after retirement;
  no309/E310 use,not resumption of stopped ABBA. See native-event-anomaly.md.

2026-11-21 source diagnostic placement hardware result
  Fixed ABBA stopped at2/4 on original G305 native CANCEL2 all-normal gate;
  no LATE/fault or retry,reverse rounds not executed. A/B formal668/645,
  consumed661/635; opposite direction effects,no consistent benefit,no promotion.
  Whole job timings include moved diagnostics; shorter metadata interval is not
  a saving claim. Actual source2.988557..3.050714s/stream,not40s continuous media.
  Original quality FAILs/resources/three byte-equal replay outputs and current
  B T301/G305 receipt/ELF are in source-host-job-budget.md. Do not resume stopped
  ABBA. No309/E310 operation or RF result; full goal remains active.

2026-11-21 source diagnostic placement candidate (default OFF)
  --pcm-source-trace-defer moves existing source_clock_observe arithmetic after
  native result/timestamp metadata, still under the same task-owned busy flag.
  No new queue/task/copy/clock or protocol target. Requires the prepared PSK4M
  relay/source-slack2 recipe; conflicts with other scheduling candidates fail
  before SDK access. Build does not flash/reset. Inputs: normal recipe/typed
  paired manifest/ELF/UART; outputs: firmware and independent placement evidence.
  CMake targets test_service_source_clock{,_deferred} execute actual timing C
  with clock/group/native publisher fixtures; not native Controller execution.
  Python: unittest discover -s tools/ws63_audio -p test_source_clock_evidence.py
  Same SDK dependencies as build_audio.py; use parent-entry build arguments,
  add the flag for B only. configs/pcm-source-trace-defer.json fixes four ABBA
  rounds/roles, two nominal3s streams and0 retries. Existing hardware drivers
  WILL flash/reset authorized301/305 only after retirement. No309/E310 operation.
  Marker scope is declaration,not CFG/performance/air/media acceptance; source
  and whole job timing retained. Evidence: source-host-job-budget.md latest.

2026-11-21 first non-normal native event
  New service-channel builds declare paired native_event_anomaly_version1.
  Existing event_fence_evidence.py validates two cold metadata lines; exact
  owner/ordinal/pending/seen/zero/context checks are separate from allnormal.
  Normal callbacks add no clock/MMIO query/print. No actual callback CPU time.
  Test: python3 -m unittest discover -s tools/ws63_audio -p test_native_event_anomaly.py
  Dependencies Python/Clang/CMake/SDK as before. Tests/builds do not flash.
  configs/pcm-native-event-diag.json WILL flash/reset301/305 through existing
  drivers,after verified retirement; stop after first nonnormal,no retry.
  Inputs manifest/ELF/selected UART; outputs linked audit and independent JSON.
  Exact ABI,contract,limits and evidence: docs/ws63_audio/native-event-anomaly.md.

2026-11-21 preceding-window revision2 hardware result
  Fixed ABBA stopped3/4 at original G301 native LATE1 gate,0 retries; fourth
  not executed. All references retired/resources quiet does not mean allnormal.
  Candidate phase1625 matches the new exclusion; direction tradeoffs and all
  original quality FAILs remain. DefaultOFF,not promoted. Current B T305/G301
  receipt/ELF,missing event-time identity,exact commands/hashes and read-only
  review/reproduction are in docs/ws63_audio/source-phase-budget.md latest.
  No new RF/LA/peripheral or third-party claim. Do not resume aborted campaign.

2026-11-21 source-slack revision2
  Same flag, typed paired manifest2/cold marker2. Reuses the source-phase
  calculator with a bounded previous protocol-delivery exclusion; historical
  revision1 parser/results retained. Independent observation recomputes the
  interval and feasible grid; no current hint-kind/CPU/WCET/RF proof.
  Existing fixed ABBA recipe is version2. No queue/cache/credit/r1/radio change.
  Run: python3 -m unittest discover -s tools/ws63_audio -p test_source_slack.py
  SDK/HIL effects and exact recipe remain as documented below; builds do not
  flash, hardware drivers WILL flash/reset authorized301/305 after retirement.
  Evidence/constraints: docs/ws63_audio/source-phase-budget.md revision2.

2026-11-21 source-slack fixed ABBA result
  Four rounds/0 retries executed, all original quality FAIL. Candidate reduces
  total local expiry but increases source skips/other TX failures; no promotion.
  One assembler cancellation is separate from formal callback tail cancels;
  exact SDU/time unknown. Freeze/commands/hashes/review/reproduction and current
  A T305/G301 image receipts are in docs/ws63_audio/source-phase-budget.md.
  Read-only review/reproduce recipes preserve original results. Hardware driver
  flashes/resets301/305 and must start from verified retirement, not reused dirs.

2026-11-20 local source residual-budget objective
  --pcm-source-slack is a default-OFF isolated prepared PSK4M relay candidate.
  Reuses the collection/RX phase calculator; minimizes feasible local phase,
  keeps conservative READY envelope and A/R/r1/cache/credit/radio unchanged.
  Inputs: typed paired manifests, standard accepted OPEN and selected UART.
  Outputs: SOURCE_PHASE_POLICY and independent grid/owner/source-origin check
  in existing service_timing_evidence.py. No physical-bound or quality waiver.
  Tests: python3 -m unittest discover -s tools/ws63_audio -p test_source_slack.py
  SDK: build_audio.py NAME --control-node 1/2 with pcm-rx-pair-diag.json arguments;
  add --pcm-source-slack for B. Build does not operate devices. Frozen ABBA in
  configs/pcm-source-slack.json: campaigns WILL flash/reset authorized301/305,
  captures halt/read/resume only after verified retirement. Dependencies,
  formulas, limitations and evidence: docs/ws63_audio/source-phase-budget.md.

2026-11-19 source/native/Host前缀预算独立视图
  复用host_failure_evidence.py --source-prefix-budget；输入一个已选boot UART、对应build
  manifest及parent，输出JSON语义2（Host内生成）或3（relay先生成）：真实两代收据/累计差分、末代首4 source与首4native
  接受按ticket/post关联、相邻时刻预算分区，同时保留legacy单代失败。未匹配不造时刻。
  依赖Python与当前repo观察模块，无新增设备/SDK依赖，不烧录/复位/修改硬件。
  命令：python3 tools/ws63_audio/host_failure_evidence.py SELECTED_UART --build BUILD --parent N --source-prefix-budget
  测试：python3 -m unittest discover -s tools/ws63_audio -p 'test_source_prefix_budget.py'
  首4前缀不是完整时间分布，整Host返回不等于源提交/复制，native发布不等于空口结果；
  输出始终不授予质量、物理时钟或M0-M5通过。原验收/旧默认API保持，第三方/RF未执行。
  精确原始证据、SHA/固件身份及范围见docs/ws63_audio/delivery-time-contract.md最新节。
  语义3复用relay_source_evidence.producers，校验producer→公开接受→Host接手的真实
  次序和同代次所有者；不再要求Host进入早于生成。缺失/乱序/错代次仍拒绝，未匹配
  首4原生接受的源样本仍保留unmatched和原FAIL；不靠放宽生命周期或质量判据补齐。

2026-11-19 320B原生RX checked-copy
  --pcm-rx-checked-copy仅允许secure retained BODY，默认OFF；复用高SDU已存在的同步
  memcpy_s边界，所有descriptor/长度/EM/ownership/queue验证不变。manifest typed paired
  pcm_rx_checked_copy_version1与原pcm_native_rx_checked_copy bool一致；不改变数据或时限。
  rx-copy-link-audit.json核sized receive_descriptor到唯一ROM ABS10aeb4调用；静态边不是
  ROM执行/性能/空口证明。输入构建参数/ELF/manifest/UART，输出构建、审计和独立结果。
  无设备测试（依赖Python/既有Clang-CMake-SDK）：
    python3 -m unittest discover -s tools/ws63_audio -p 'test_body_restart_evidence.py'
    python3 -m unittest discover -s tools/ws63_audio -p 'test_rx_event_evidence.py'
  C目标test_native_rx_checked_320和test_body_pcm_retained_checked_application_secure复用
  当前真实FIFO/标准BODY/正式回调/sink实现，EM/ROM copy/时钟/Controller仍是夹具。
  configs/pcm-body-rx-checked-copy.json固定8轮A/B，build无设备，campaign/flash会烧录及
  复位授权301/305，snapshot仅正常退休后halt/read/resume；不操作309/RF或外设。
  真实结果及未完成项见post-phase-budget.md；原始输出保留artifacts，不覆盖旧FAIL。

2026-11-19 保留BODY身份memo组合
  复用--pcm-crypto-identity-cache，新增paired pcm_body_retained_identity_version1仅用于
  已有secure retained BODY。两个STOP静止边界CYCLE_IDENTITY仅冷复制计数/owner，正式
  生命周期、鉴权/SED/env/epoch/退休安全检查仍全部执行。输入manifest/UART/ELF，输出
  formal.retained_identity及retained-identity-link-audit.json；缺失记录拒绝观测，旧版本不倒填。
  依赖SDK/Clang/CMake/Python与下文既有工具。只读测试命令：
    python3 -m unittest discover -s tools/ws63_audio -p 'test_retained_identity_evidence.py'
  build无设备，campaign/flash会访问授权301/305及烧录/复位；snapshot仅正常退休后
  halt/read/resume。configs/pcm-body-retained-identity.json冻结8轮两角色A/B，原始输出在
  artifacts。counter hit不是逐PCM安全/发送/对端交付证明；不访问309/RF/LA/音频外设。
  精确模型/SDK/实板边界见docs/ws63_audio/crypto-identity-cache.md。

2026-11-19 保留BODY复用Host历史
  显式--pcm-host-stages --pcm-host-history，仅配合现有retained BODY task/source owner。
  新paired pcm_body_host_history_version1，输入manifest/UART，输出timing.host_history；
  复用原host_history_observation的真实两代收据，不改默认/旧判据。首32点/首4失败只是
  同post有界墙钟，不是CPU/IRQ归因。配置configs/pcm-body-host-history.json固定四轮。
  依赖与build/campaign/flash命令同下；build不访问设备，campaign/flash会烧录/复位
  授权301/305，资源快照只在正常退休后halt/read/resume，不得强制清理。测试无设备：
    python3 -m unittest discover -s tools/ws63_audio -p 'test_body_restart_evidence.py'
  CMake目标test_host_history/test_host_history_body复用真实work/marker，其余平台为夹具。
  精确身份/结果/未覆盖边界见delivery-time-contract.md及对应artifacts。

2026-11-19 flush后绝对期限重算
  当前BODY task-service + source-priority构建自动声明pcm_post_flush_rearm_version1；
  历史manifest保持0。复用既有timer和绝对source/RX/sink min，不增加媒体池/任务。
  parameter_evidence.post_flush_rearm_observation检查退休调用账/首4更早token与due；
  omitted明确，非timer触发或应用成功。build_audio实际ELF审核两条flush出口/同selector。
  依赖：现有SDK/Clang/CMake/Python环境。只读工具测试：
    python3 -m unittest discover -s tools/ws63_audio -p 'test_post_flush_rearm.py'
  输入为manifest及原始UART；输出为独立timing.post_flush_rearm审计。测试不访问设备。
  configs/pcm-post-flush-rearm.json冻结4轮新正式BODY回归；通用build/campaign/flash入口
  沿用下文依赖与命令，campaign/flash会访问301/305并烧录/复位，快照仅退休后halt/read/
  resume；不能用于未静止资源。源码/镜像/实测证据见delivery-time-contract.md最新节。

2026-11-19 单次同步字编码对照
  configs/pcm-body-identity-encoding.json复用同一标准BODY3s构建/采集入口，固定ABBA。
  B仅pure identity从validate+encode的重复算法改为一次checked encode；cache仍OFF。
  新manifest pcm_crypto_identity_encode_version1，原0保持；实际ELF的单次编码/约束/
  live_parent调用审核写crypto-identity-encoding-link-audit.json。缺失即拒绝新范围。
  依赖和烧录/复位/只读清点副作用同下方现有工具；不会操作309/RF/LA或音频外设。
  代码/测试不是硬件耗时或质量通过。精确冻结/复现见periodic-identity-cost.md最新节。

2026-11-19 BODY实际选图证据
  标准BODY新构建声明service_channel_selected_parent_version=2，复用MEDIA1原有最多8条
  CHANGE父transition快照和退休task出口；没有启用MEDIA参数更新或增大工作history。
  正式观察器仍校验连续联合历史/首事件/完整reservation/读回；旧BODY0截断FAIL保留。
  每份新ELF另存body-selected-parent-link-audit.json；依赖和构建/采集命令同下。
  该观测不能替代完整逐事件长测，满/缺/未settle必须FAIL，不支持无限历史保留。

2026-11-19 标准BODY3s正常连续供给
  configs/pcm-body-duration.json复用原构建/采集入口，只将显式源时长1s改3s；两代同一
  secure native通道，duration revision3。revision2/1s旧结果不改，故障capture仍只准1s。
  依赖、烧录与复位副作用同下方build_audio/control_campaign/periodic_native_snapshot。
  python3 tools/ws63_audio/build_audio.py NEW --control-node N [配置arguments]
  venv/python3 tools/ws63_audio/control_campaign.py NEW --node1-build BUILD1 --node2-build BUILD2 --client-serial SERIAL --periodic-body-capture --seconds 40 --full-window
  原有--periodic-body-capture显式选取标准BODY，不能改用opaque成功替代。观察器校验
  真实duration声明，记录实际源first/last；40s不等于持续40s，无RF或恢复通过声明。
  固件/原UART/冻结manifest/精确命令/结果留artifacts；先静止再执行下一轮，不重试掩盖失败。

100e48a0 fault hardware evidence
-------------------------------
Four fixed survivor-role faults observed; 204 formal=consumed,16 callback CRCs,
320 native submissions reconciled (318 programmed/returned,2 cancelled), all
survivor13fields0 and CPUs resumed. Original aggregate FAILs remain. Not auto
secure recovery/normal quality/RF/E2E/M5. Cold output3.48..4.03s is post-retirement.
See docs/ws63_audio/fault-recovery.txt for every failure, source span and hashes.

Frozen public completion inventory (read-only device operation)
-------------------------------------------------------------
periodic_native_snapshot.py SERIAL BUILD NEW_OUTPUT --flash-record FLASH_JSON

  --coupler-rf selects the 23121301/23121309 mapping for this snapshot.
  Optional --body-restart-resources --r1-epoch reads the existing LAST assembler
  failure prefix (four bounded entries), after retirement. Requires the exact
  ELF/signed image hashes, successful matching flash record and R1 audit build.
  Uses the same short halt/read/resume; no reset, flash, firmware calls, new
  media records or application writes. Output snapshot.json includes owner,
  failure count/overflow and local target/deadline deviations. It does not add
  fields to the original13 resource gate or alter any PCM quality verdict.
  This recovers a restarted stream's retained decisions when the parent-wide
  UART prefix was filled earlier. No native RX chain or on-air packet identity
  can be reconstructed merely from this prefix; overwritten epochs stay absent.
  Offline guards: python3 -m unittest discover -s tools/ws63_audio
    -p test_periodic_native_snapshot.py
 --body-restart-resources --fault-public
Requires matching callback-revision1 retained BODY and prior proven fault /
native/control retirement. DOES bounded halt/read/resume; NEVER reset, free,
write app memory, follow pointers or invoke firmware. Reads exact DWARF fields
from the existing frozen slot plus original13 resources. Default snapshots and
all13zero gate unchanged. Exit0 also requires frozen counts/pools self-consistent.
Match parent/session/node/source_generation/captured_us to original UART before
using it: self-consistency alone does not prove that association. No per-ticket
native mapping or RX/air success proof. Dependencies: existing venv, GDB/OpenOCD.
The last T305 snapshot65=62UNCONFIRMED+2cancelled+1failed; first3 partitions were
not read before reset. Do not infer the single missing native ticket from totals.

BODY fault detail/callback revision1
-----------------------------------
The fixed candidate exports existing TX ledger only after the exact fault /
source-job retirement gates, and first4 immutable formal callback CRC metadata.
body_fault_evidence independently reconstructs320B PCM by node/generation/frame;
missing/duplicate/stale/wrong-content records fail. This never changes normal
quality, RF, E2E or secure reconnect acceptance. Config version3 pins both new
images, unchanged parameters and four directed native-ready fault attempts.
Old untriggered/ledger-missing/closing1 FAILs remain, not rerun as replacements.
New candidate still requires all13 original resource snapshot fields0.
Software/build identities and limits: docs/ws63_audio/fault-recovery.txt.

BODY cold-EVENT fault trigger correction
---------------------------------------
The first bc23659d attempt completed normal PCM but NEVER injected the fault:
public START is cold output in BODY. Preserve its FAIL/unexecuted stimulus.
For the revised pinned plan use --periodic-body-fault-trigger native-ready.
This selects existing live matching OPEN READY records, NOT public START.
The250ms host delay is a minimum; polling adds waiting. No new firmware/hot log.
Version3 records mode and observed/requested/elapsed host times. Actual active
media is a separate retrospective source/formal-RX check; retirement unchanged.
Original public-start default and ordinary normal/FIFO scopes stay closed.

Standard BODY peer-reset retirement capture
------------------------------------------
configs/pcm-body-fault.json pins existing f9b28de1 images and four single-fault
attempts. No new firmware/C/frame/time/cache/credit/radio policy. Dependencies:
existing Python venv (serial/J-Link), OpenOCD; already-installed node1/2 images.
control_campaign.py NAME --node1-build BUILD1 --node2-build BUILD2
 --client-serial G --periodic-body-capture --periodic-body-fault-capture
 --reset-server-after-stream-ms 250 --seconds 30 --full-window
Use reset-client instead for the configured target. This DOES reset both boards
at setup and the one requested peer once after both fresh real START records.
No flashing by this tool; existing serial_flash.py separately DOES flash/reset.
Raw UART/reset logs/build references/fault manifest/control-result are saved in
artifacts. Ordinary aggregate remains FAIL; never retries automatically.
Verified reset markers and UART offsets are atomically checkpointed in
campaign.json after each completed setup reset. A remaining observation_active
marker means the capture has no terminal record. analyze_control rejects it
before producing a quality result. Only passively observed evidence survives
an interruption, and the tool does not attempt to restart either board.
python3 tools/ws63_audio/body_fault_evidence.py CAPTURE reads existing data;
exit0 means only exact survivor retirement observation, never RF/PCM quality/
automatic secure recovery. Missing evidence fails. Only after source-bound
survivor retirement may existing periodic_native_snapshot resource-only mode
halt/read/resume. No next attempt while old ownership is unresolved.
See docs/ws63_audio/fault-recovery.txt for scope, firmware identity and results.

Fault capture revision 2 accepts the paired 30 s BODY source builds with typed
fault callbacks and automatic recovery disabled. Select
--periodic-body-fault-trigger native-ready and a window of at least 75 s.
The existing checked reset path runs once after fresh matching native READY.
The paired trigger establishes OPEN and does not timestamp media start. The
retired map rejection, media receipt and resource result are reported separately.
A survivor reboot that invalidates the capture is reported as missing evidence.

f9b28de1 diagnostic-prefix hardware result: 4 attempts, 3 PCM lifecycle runs;
last A305 failed before PCM, never retried. B789 derived SDUs retained789 fresh
formal projections while reducing readonly diagnostics to16. Quality remains
FAIL; incomplete role A/B comparison. Eight retired resource snapshots quiet.
821 SHA-bound evidence files, original failure and replay: see latest
periodic-identity-cost.md. No RF/E2E/AUTO/security recovery/M5 success claim.

BODY RX diagnostic-prefix comparison
------------------------------------
configs/pcm-rx-diagnostic-prefix.json pins checked-copy A(full diagnostic)/
B(prefix4 diagnostic) and A301/B301/B305/A305, 2x1s source/30s observation.
The mandatory fresh task-clock projection remains per SDU, including failure
rejection. BODY emits RX_IDENTITY_DIAG version2; omitted diagnostics do not
mean missing mandatory projections. Legacy version1 requires no new marker.
Both peers must match. Only first4 phase samples exist in version2; no clock
accuracy or full-stream phase claim. No r1/cutoff/cache/radio/credit changes.
Use build_audio.py NEW_NAME --control-node 1/2 plus config arguments; existing
SDK/Python3, Clang/CMake for models. Build/tests/offline observers read files.
serial_flash.py and control_campaign.py DO flash/reset301/305; final retired
periodic_native_snapshot body_restart=True uses halt/read/resume. Artifacts
and exact evidence/limits: docs/ws63_audio/periodic-identity-cost.md.

5a4b375f fixed hardware result: A637/B684 formal=consumed, zeros150/104;
copy brackets92..98/41..47us in each board's last media generation prefix.
Original quality failures remain; do not promote this to WCET/product support.
579 SHA-bound evidence files and replay: docs/ws63_audio/native-tx-copy.md.

BODY checked-copy comparison (default OFF)
------------------------------------------
configs/pcm-body-checked-copy.json pins A byte/B original memcpy_s, exact
arguments/images and A301/B301/B305/A305. Both use retained BODY two-stream
normal STOP/START; no layout/header/time/radio/queue/credit change. Build with
build_audio.py NEW_NAME --control-node 1 or2 and its arguments array; each
output name must be new. Uses existing SDK/Python3 and Clang/CMake for models.
Tests/offline link/ROM observers only read local files. Existing serial_flash.py
and control_campaign.py --periodic-body-capture flash/reset301/305; only after
normal retirement use periodic_native_snapshot capture(...,periodic=False,
body_restart=True) for bounded halt/read/resume. Original FAILs stay intact.
Only checked builds emit TX_COPY_SCOPE=checked1; byte builds have no marker.
Use the pinned byte ELF load/store proof as well; absence alone is not backend
proof. This is neither timing nor RF/peer-delivery proof. Current
limits/evidence and exact commands: docs/ws63_audio/native-tx-copy.md.

Standard periodic BODY retained STOP/START (isolated SDK candidate)
----------------------------------------------------------------
configs/pcm-body-restart.json freezes both images, resolved build arguments,
four role mappings and2x1000ms sources per boot; observation is30s, not30s PCM.
Build: python3 tools/ws63_audio/build_audio.py NEW_NAME --control-node 1
plus the exact arguments array from the config; repeat with node2 and a new name.
Dependencies: existing Python3, SDK/RV32 toolchain; Clang/CMake for host models.
Build/tests/offline observers do not operate devices. Existing serial_flash.py
and control_campaign.py --periodic-body-capture DO flash/reset301/305.
The latter writes original UART/campaign/control-result under artifacts; the
new body_restart_evidence parser reuses formal CRC/cycle/retained/native/STOP
observations. Normal PCM/RF/E2E acceptance remains separate and never inferred
from these lifecycle observations. Other modes stay closed, including recovery.
Retired resource snapshots may explicitly pass body_restart=True,periodic=False
only for this typed build. They briefly halt/read/resume, do not reset/write/free;
require a normal retired UART marker before use. They do not prove current image
identity or mid-STOP retention; the four original task checkpoints prove the latter.
See docs/ws63_audio/sync-frame-contract.md for freeze, replay commands and limits.

BODY control checkpoints with read-only readiness v2 (default OFF)
-----------------------------------------------------------------
95facd5e four fixed trials: A367/B368 formal=consumed;1837 empty/future
prechecks deferred, but admission-late10/19 and all4 original FAILs remain.
No reliable net delivery improvement is established. Keep v2 OFF as a
reproducible comparison; it is not a supported latency/quality optimization.
813f523a fixed four-role trials did NOT establish net delivery improvement:
A365/B355 formal=consumed, G dispatch-late decreased but admission-late grew.
Keep OFF; retained for reproducible comparison, not a supported optimization.
See docs/ws63_audio/post-phase-budget.md for raw paths, scope and original FAILs.
configs/pcm-body-control-ready.json uses the SAME --pcm-body-control-service
flag, with explicit metadata/record v2. The older pcm-body-control-service.json
pins source813f/v1 and its failed images; rebuilding that version requires its
pinned source, not this newer flag implementation. Build v2 resolved args and
--control-node 1/2 in separate new output directories; do not append extras
twice. Existing Python3/SDK/RV32 dependencies apply. Builds/models/offline
observers do not access devices; the existing serial-flash, nRESET, campaign
and retired halt/read/resume procedures DO modify/operate the authorized pair.

The same task-owned BODY service gains boundary2 after LLCP and boundary3
after parent authentication. Those two boundaries skip native FIFO ingress,
retain all due/parent/STOP/security/radio checks, and dispatch the same public
RX worker. Complete held SDUs retain their original target/deadline; incomplete
held SDUs retain the existing LOST-at-deadline behavior. No new media queue,
source, rearm, time tolerance, credit or radio change. Entry/post-TX behavior
is unchanged. V2 first reads the SAME held delivery axis: empty/future defers
without a health verdict; due/exceptional states run the SAME fresh complete
guards. No cached readiness time authorizes a callback or bypasses ordinary
control. Six new scalar counters partition gated/empty/future/due/fallback/
error calls; the cold record and304-field snapshot are not SDU/quality proof.
Historical v1/two-field298 snapshots remain version-controlled. Overflow/
error/owner/missing evidence fails the
selected observer. The real-C test_body_task_control model reuses native FIFO,
periodic BODY, core callbacks/sink and STOP/START; clock/controller/security/
retirement remain fixtures. Two injected query errors exercise private-call
returns, not SDK fault recovery. ELF audit v3 adds the read-only query edges
and retains full-guard dominance, using the same bounded tail-thunk resolver;
its local paths are not full dataflow/WCET or hardware proof.
Raw outputs stay under artifacts/ws63-audio. Original FAILs and RF unique
framing, third-party, SDK restart/recovery/high-format/AUTO/M0-M5 gaps remain.

Due-source priority (default-OFF isolated BODY candidate)
--------------------------------------------------------
configs/pcm-source-priority.json pins the prior native-frontier recipe and
A301/B301/B305/A305. Its full arguments build with the same build_audio.py;
only --pcm-source-priority is added. Existing absolute source due/origin,
collection window/r1/cache/2ms/credit/radio/BODY fields remain unchanged.
At Host entry AFTER original BODY ingress/delivery but BEFORE bulk controls,
the endpoint gates startup/alignment/pending/STOP/fault/old parent and runs
its SAME public source poll only if the next absolute due has arrived. The
control helper then reuses the SAME guarded flush. The tail skips that source
poll/flush in this callback when ran=1; ordinary control, public polling,
clock observation and subsequent lifecycle handling still execute normally.
No producer task, ISR app callback, extra PCM queue or retarget/submit retry.

Cold SOURCE_PRIORITY comes from the original retired endpoint value snapshot:
checks=runs+gated+query_errors, with separate poll_errors and saturation.
Calls are not SDUs. Explicit paired manifest revision and selected ledger are
required by periodic evidence. The ELF audit checks the early call route,
existing producer and flush guards; it does NOT prove full once-per-Host
dataflow, timing bounds or hardware. Existing source-mark rejects, source
phase jobs, callbacks and resources remain independent runtime witnesses.

Python3/existing SDK/RV32 build outputs source, ELF/map/firmware/manifests under
new artifacts names; no device action. Models source_priority_*_owned_guards
reuse real endpoint/core and control helper; transport/timer/security/clock
boundaries are fixtures. Tests and failures remain separate from actual SDK
and role-swapped hardware evidence. Existing serial_flash writes app+nRESET,
control_campaign resets/captures both authorized301/305; retired snapshots
halt/read/resume only AFTER actual retirement. No309 RF or wiring change.

Native TX frontier on the existing pre-TX periodic BODY candidate (default OFF)
-----------------------------------------------------------------------------
configs/pcm-body-native-frontier.json contains resolved build arguments, pinned
parent recipe and fixed two role-swapped diagnostic runs. Pass its arguments
unchanged to build_audio.py NEW --control-node 1/2, serial builds. Only adds
--pcm-tx-native-frontier to the previous pre-TX BODY candidate; no PCM/BODY/
PHY/window/cache/r1/2ms/credit change. Existing native owner adds three task
TCXO reads per owned attempt, reuses its acceptance clocks, and copies only
its current scalar attempt into the existing first4 rejection ledger.
enter/locked/eligible/copied/published/finish are local wall observations;
unlock_us is the pre-restore finish sample, NOT the actual IRQ-unmask instant.
Prefix/view validation before owned entry is outside that inner bracket.
No active prints, new media queue, submit retry or resource retirement action.

Python3 + existing SDK/RV32 tools. Build output: new artifacts source/ELF/map/
firmware/manifest and linked native/acceptance audits, without device access.
The acceptance auditor now follows actual direct branches/local outlines when
GCC places the first clock block later in address order. External callees are
opaque; it does not prove branch feasibility, loop termination, ROM or timing.
Tests: native_tx_attempt_owner_and_clocks, single_sdu_frontier_*; existing
service_timing_evidence tx_frontier_observation and tool boundary tests.

service_timing_evidence.py selected BODY capture uses the typed paired frontier
revision and exact owner/ticket/result/reached-clock checks; missing data fails
observation, a zero-rejection run is unexercised. Read-only standalone replay:
python3 tools/ws63_audio/service_timing_evidence.py tx-frontier SELECTED_UART \
  --native --parent PARENT_GENERATION --generation STREAM_GENERATION
Raw logs and independent results remain under artifacts/ws63-audio/; preserve
original FAILs, omission counts, UNCONFIRMED and source runtime separately.
Device operations remain serial_flash(app+nRESET), control_campaign(two resets),
parked periodic_native_snapshot(halt/read/resume), authorized301/305 only.
No E310309/RF wiring change, air-loss, WCET or end-to-end timing claim.

Bounded pre-TX native ingress (default-OFF BODY candidate)
-------------------------------------------------------
configs/pcm-pre-tx-ingress.json pins the prior source-flush recipe SHA, A/B
images and A301/B301/B305/A305. Resolve original arguments then append
--pcm-pre-tx-ingress. This uses original native FIFO budget1 after session
refresh, before public TX poll; periodic/app dispatch stays after TX. No new
queue/payload/PHY/r1/cache/2ms/credit, no receipt timestamp fabrication.
Python3/existing SDK/RV32 build writes new artifacts only, no devices.
pre_tx_ingress_version must be copied/pair-matched and evidenced by the cold
PRE_TX_INGRESS owner ledger. SOURCE_FLUSH3clock segment2 now means preRX+TX
when selected; observer refuses unselected or mismatching tags. Counts are
calls, not SDUs or airtime/WCET/app delivery. Native/controller/crypto/clock
and retirement are still fixtures in host models. Actual2SDK separate.
Tests: existing host pretx CMake targets; unittest test_source_flush_evidence,
test_parameter_evidence, test_body_transport_profile. Output source/ELF/hash/
JUnit/logs under artifacts/ws63-audio/pre-tx-ingress-software-20261119-r1.
Hardware uses unchanged serial_flash(app+nRESET), campaign(two authorized
resets), parked snapshot(halt/read/resume), only23121301/23121305. No309 RF.

Source flush subphase observation (existing BODY POST selection)
--------------------------------------------------------------
No new queue/task/CLI mode: explicit POST+BODY-task builds emit metadata
pcm_source_flush_version1. Existing4 source and4 R1 snapshots add3 task clock
points; cold SOURCE_FLUSH_* output partitions the SAME flush bracket into
session/security refresh, TX, BODY RX and core-fallback/return. Includes IRQ,
preemption and observation costs; never CPU/WCET or per-peer-SDU causation.
Build recipe configs/pcm-source-flush-phases.json pins the prior budget recipe,
images and2 role-swapped rounds. Build only writes new artifacts, no devices.
Read-only parser: wake_budget_evidence.source_flush_observation, integrated in
service_timing_evidence periodic observer; explicit manifest revision required.
Tests: unittest discover -s tools/ws63_audio -p test_source_flush_evidence.py.
Dependencies Python3/existing RV32/SDK. Original logs/commands/JUnit/ELF/linked
proof under artifacts/ws63-audio/source-flush-phases-software-20261119-r1.
Hardware effects remain existing serial_flash(app+nRESET), campaign(two resets),
retired snapshot(halt/read/resume), authorized23121301/23121305 only. No309 RF.

Explicit periodic BODY Host budget comparison (no new transport)
---------------------------------------------------------------
Recipe: configs/pcm-body-host-budget.json pins parent recipe SHA, A/B images,
extra --pcm-body-host-budget-us2000, fixed4 role order and actual source trigger.
Resolve the existing pcm-body-rx-chain.json base arguments + extra_arguments,
then append this recipe extra_arguments to build_audio.py NEW --control-node1.
Use normal spaced CLI tokens (e.g. --pcm-body-host-budget-us 2000); node2 uses2.
Dependencies: Python3/existing SDK/RV32 tools. Build writes only new artifacts;
no flash/reset. Input is an UNVERIFIED RF-end->owned-complete-SDU model budget,
not target tolerance or a chip capability. Existing C solver negotiates A/R;
default policy1 stays historical. Manifest + cold BODY_BUDGET_CONTRACT + wire
must agree; source-job/clock assumptions remain unverified. Outputs/commands/
SHA/JUnit in artifacts/ws63-audio/body-host-budget-software-20261119-r1.
Tests: unittest discover -s tools/ws63_audio -p test_body_transport_profile.py;
-p test_periodic_body_evidence.py. Same existing host CMake host2000 targets.
Hardware ONLY via existing serial_flash.py (app write+nRESET), control_campaign
(resets both authorized23121301/23121305) and parked retirement snapshot
(halt/read/resume). The config/build/replay does not operate devices. No309 RF,
no third-party/WCET/M0-M5 approval inferred. See post-phase-budget.md contract.

IOB buffer contract audit (read-only)
-----------------------------------
Dependencies: Python3, repository RISC-V binutils, hash-pinned Controller/Host;
optional saved ROM and linked ELF. No USB, flash, reset or device mutations.
python3 tools/ws63_audio/audit_iob_abi.py NEW --rom SAVED_ROM --layout-elf ELF
Input: immutable local binaries. Output: new artifacts/ws63-audio/NEW with exact
members/disassembly/hashes and result.json.tx_buffer_contract version1. Fifteen
positive construction witnesses check address/length/MIC/flags/publication;
header owner and silicon fetch mechanism stay unproven. No standard head is
injected and no captured P-2 bytes are automatically classified as a frame.
Tests: python3 -m unittest discover -s tools/ws63_audio -p test_iob_tx_buffer_contract.py
Contract/known limitations: docs/ws63_audio/tx-alignment-evidence.txt,2026-11-16.

Actual C / original TXPD composition (QEMU only)
----------------------------------------------
Python3, local SDK RV32 binutils/compiler, a local WS63 strict-ROM QEMU and its
probe scripts (ws63_sle_vendor_probe.py, ws63_iob_txpd_probe.py,
ws63_iob_overlay.py). Explicit inputs; no download or external worktree writes.
python3 tools/ws63_audio/native_tx_contract.py NEW --qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS
Output: new artifacts/ws63-audio/NEW containing source snapshot, commands,
three ELF/map/disassemblies, original member/unchanged section hashes, per-case
register-entry/EM-access evidence, and result.json. No board flash/reset/USB.
The default ownership set has25 cases per profile (historical69/75-case runs
keep their original source identities). It executes actual ws63_native_tx.c
and original init/fill/prog/dataid in RV32. Allocator, clock, MIC query, native list and retirement are fixtures;
no cipher, modem, hardware timing or full lifecycle acceptance. Plain, secure
and secure+align4 cover1/319/320B, capacity/MIC, aliases, rejection, two credits,
descriptor chaining, queued expiry, pause/hold/retirement/restoration and resume.
The EM array is explicitly placed at0x49010000 only by configs/native_tx_contract.ld;
NEVER use that linker script or probe C for a board image. The driver freezes
probe dependencies under artifacts; the research inputs remain read-only.
Tests: test_native_tx_contract.py; actual QEMU execution is a separate command.
Original unaligned constructor execution does not make unaligned RF safe.

Isolated standard BODY over the existing native opaque transport (software candidate):
  python3 tools/ws63_audio/build_audio.py NEW --control-node 1 \
    --service-db --service-properties --service-config --service-channel --pcm-session \
    --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
    --pcm-duration-ms 1000 --pcm-body-transport
Use node2 for the other software role; secure adds BOTH --pcm-secure --parent-fresh-pair.
Builds only, no device flash/reset. Requires the normal local SDK/toolchain and pinned
libraries. Output artifacts/ws63-audio/NEW includes source snapshot, ELF/sign/map,
package, versioned manifest and actual linked call-site audits. Refuses other
experiments/formats. Standard BODY323 contains unchanged business PCM320; existing
negotiated PDU327, slots/cache/r1/credit are not adjusted. The flag selects an
explicit software boundary, NOT proven silicon header ownership or a supported
wire mode. Ordinary PCM campaigns refuse pcm_body_transport_version1; do not
use them to flash or qualify this candidate without dedicated scope/evidence.
Actual C service-channel model: standard_body_actual_service_channel_transport.
Full host ASan/UBSan: test_host.py NEW --sanitize --temporary-build [--pool-1440].
New FIFO/native API tests cover owned copy, expiry, EM-source rejection, cancel,
no targeted fallback and BN2 reverse retirement. No extra pool/queue/task.

To execute the same new FIFO and local standard decoder in the RV32 formal-core
composition below, add --formal-local-fifo. This requires formal-sdu + original
native counters, explicit plain/secure profiles, and independent evidence flag
formal_local_fifo_required=True; omitted/wrong/legacy scope never substitutes.
The local arrival is declared by the transport fixture; it is not protocol r1,
clock calibration or air delay. No USB/flash/reset. Ordinary formal-sdu without
this flag remains the original targeted/timed regression. Exact bytes and all
28 descriptor bytes are independently checked in BOTH scopes.

BODY capture version1 (isolated secure320 baseline; does NOT qualify a wire mode):
Add ALL --pcm-layout-capture --pcm-tx-envelope --pcm-rx-envelope to the secure
--pcm-body-transport build above; other mixed flags remain rejected. Reuses
existing first-TX/first-RX fixed captures and post-retirement task output; no
new PCM queue, large per-frame print or firmware C implementation added.

Readonly TX pressure version1 (same secure BODY capture only):
Add --pcm-tx-pressure to BOTH complete BODY/envelope build commands. Add
--tx-pressure-capture alongside --body-transport-capture to control_campaign.
This does not retry frames, collect completions, change credits/cache/timing,
or qualify RF. Four fixed metadata records per boot capture public/native slot
owners/tickets/generations and raw PD words AFTER a NO_CREDIT return. A local
before/after clock bracket measures sampling overhead; masked IRQs serialize
software, not hardware descriptor updates. Record overflow/query failure is
explicit and makes pressure observation incomplete. Output waits for actual
media/public-pool/timer retirement; no active-stream print or extra PCM queue.
The component adds <=2048B static trace only in this explicit build; no rearm
or trace reset API. Normal BODY/opaque builds reject this capture version.

python3 tools/ws63_audio/tx_pressure_evidence.py PATH_TO_UART
Python3 stdlib plus sibling modules, read-only; JSON stdout, exit0 only for
complete LOCAL observation (a zero-event run proves no rejection sample).
Joins exact source index and ticket for this one-PDU baseline, reports public
queued/completion-pending versus native queued/inflight/DONE-awaiting-Host.
Raw bits never imply ACK/flush; retirement result is valid only with its flag.
Missing/duplicate rows, ownership mismatch, overflow, bad brackets or unretired
resources fail observation. BODY capture reports content separately and always
keeps aggregate pass=false. No flash/reset from either evidence reader.
Models: native_readonly_tx_pressure, core_readonly_tx_pressure and
endpoint_bounded_tx_pressure; native owner/core/endpoint are real C, native
allocator/clock and endpoint native-query/scheduler remain explicit fixtures.

control_campaign.py NEW --node1-build BUILD1 --node2-build BUILD2 \
  --client-serial 23121301 --seconds 30 --full-window --body-transport-capture
This command DOES nRESET/run/capture the already installed authorized pair;
it does not flash. Requires Python3/pyserial, existing device mapping and local
OpenOCD. Strict paired version/config checks occur BEFORE session/device/output
access. It copies typed transport/observation revisions into campaign.json.
Ordinary campaigns still reject BODY; this opt-in gets dedicated analysis and
keeps aggregate pass=false. It cannot be used for fault injection/high formats.

python3 tools/ws63_audio/body_transport_evidence.py RUN
Read-only, Python stdlib and sibling evidence modules. Reuses held-reset/unique
boot selection, native layout/TXPD/SED/RXPD envelopes and credit accounting.
Independently checks header/N/SDU and all320 bytes, formal app CRC/counters and
local sink/resource counters; source first/last completion times stay separate
from capture length. Compares immutable first packets by full BODY hash, PCM
frame index, native counter and accepted wire; no adjacent-pulse guess, prettier
replacement packet or cross-board clock subtraction. Missing first-packet
association stays a failed/unknown witness, even if later callbacks succeeded.
Output JSON separates transport_content_observed from permanent full_acceptance,
standard_RF_proven and header_owner_proven=false; CLI exit0 means ONLY the scoped
content witness passed. The historical pcm_tx_success condition is reported as
legacy_pcm_tx_success_gate; UNCONFIRMED is never changed to air success. No loss,
latency/security/normal-PCM/M0-M5 gate is waived. Fixtures/models are not hardware.
Tests: test_body_transport_evidence.py, test_body_transport_profile.py and the
existing profile/control/layout/envelope tests. Board evidence additionally
requires flash receipts and unmodified UART/reset logs, not just synthetic JSON.

RV32 public PCM/core and original-constructor composition (software only):
python3 tools/ws63_audio/native_tx_contract.py NEW --qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS \
  --case-set formal-sdu --counter-functions native --profiles plain secure
Requires the same local inputs; builds/runs QEMU only, no USB/flash/reset.
Each of8 cases submits eight pure320B/10ms PCM frames through audio_submit and
audio_poll, production SDU/native preparation, original TXPD/counter functions,
declared transport, standard BODY identity/reassembly, audio_backend_receive,
formal application callback and absolute local digital sink. BN1/BN2 and raw
SED168=0/0x800 are explicit test inputs, NOT supported hardware modes or roles.
After eight frames STOP drains already delivered tails, then tests START state
reuse/old-generation rejection and RELEASE. No PCM frame is sent after restart.
Control/capability completion, allocator, clock/SED, MIC query, transport and
native-retirement indication remain fixtures; no cipher/ES/EEQ/RXPD/modem/RF.
The original code runs unchanged in its vendor bank. Only this isolated linker
script uses0xa30000..0xa50000 for public core code and0xa50000..0xa60000 for its
fixed test workspace; range assertions remain. NEVER use this layout on a board.
Output includes8x12 per-frame source/receive/consume hashes and time/retirement
records, exact BODY/28B TXPD snapshots for every PDU, original-helper calls/PCs
and strict independent byte checks. Formal evidence requires explicit
formal_core_required=True and counter_functions_required=True; no legacy fallback.
The source schedule spans80ms in a modeled clock, not physical streaming time
or calibrated E2E latency. Tests: test_native_pcm_contract.py; RF and normal
platform BODY-mode admission remain separate uncompleted work.

Explicit local-immediate standard BODY receive boundary:
audio_periodic_push_identified_local() shares the existing timed decoder and
identity/origin normalization, then uses the existing untimed fixed assembler.
Only untimed objects are accepted; its now/deadline are LOCAL assembly inputs,
not r1. Completed PCM may callback within push, under the existing task-only
borrow/reentry contract, with delivery.version=0/reference_us=0/local time quality.
No automatic mode detection, new pool, radio framing claim or ordinary SDK
mode switch. Timed objects keep the original explicit target/deadline API.
Use test_host.py NEW --sanitize --temporary-build (and --pool-1440 separately).
New CTests: periodic_local_body_formal_callback_digital_sink and
periodic_local_body_identity_and_timed_isolation. These are actual C host
models, not board results; they cover standard identity, nonzero native origin,
16bit sequence wrap, content through formal core/sink, stale/cross-mode/alias
rejection, immediate callback and incomplete expiry. No device writes.

Standard periodic BODY composition, explicitly NOT an enabled native mode:
python3 tools/ws63_audio/native_tx_contract.py NEW --qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS \
  --case-set periodic-body --profiles plain secure
Twenty cases per profile add the actual complete-SDU encoder/decoder to the SAME
owner and original constructors. Explicit test input is [B0,B1,SDU,N data],
not pure PCM; no extra sender or production mode switch. Fixed independent
heads/data slices check every byte, descriptor length and align4 start, MIC
capacity, empty tails, cancel/hold/resume and original-address restoration.
One selected fragment per fresh VM does NOT prove multi-PDU group installation.
Input contract2 separates the native opaque-byte maximum from the public SDU
pool:1440 business bytes encode to1443B, admitted in the1532B test block and
constructed with plain/MIC-query lengths1443/1447. Historical contract1 rejected
this at the old1440 API guard; saved reports keep that result. Pools/credits are
not enlarged. New cases explicitly compare SED168=0 and0x800; PD18 follows the
raw producer0/2, without assigning a header meaning. Output case_set, encoded_body,
sdu_length/body_length, decoded and restores distinguish this from PCM/RF.
The post-constructor bytes enter the actual decoder through a transport fixture;
no RXPD, modem, MIC computation, formal application delivery or sink is executed
by this suite. See docs/ws63_audio/sync-frame-contract.md for the separate
existing formal-core/sink tests and the still-open native header-owner boundary.

Current security HCI contract: parent-auth builds use instrumentation2 and
observer3, described at the end of this README. Four exact command classes
reuse the existing ticket pools; normal G START / T REPLY coverage is separate
from full security and Controller fencing. Legacy contract1 below remains for
reproducing saved bf1e captures and their original FAILs.

Legacy encryption HCI contract1 (saved parent-auth profiles)
--------------------------------------------------------------
Python3 + local SDK. the saved contract1 builds compile exact raw119c03/
normalized1c03 tracking in parent-auth builds; no new device command or queue.
security-hci-link-audit.json checks bounded FUNC call/literal sites, including
RV32 negative-offset compare and register clobbers; models test actual custody.
Matched build/capture security_hci_owner_version1 is required by read-only
python3 tools/ws63_audio/security_hci_evidence.py CAPTURE. Input: verified builds,
saved UART/reset offsets; output: JSON/exit0 only when encryption command AND
armed timer are actually observed and safely retired. Zero is NOT_EXERCISED.
Nonzero parent faults remain; this is not authentication/PCM/Controller fence
or secure-recovery acceptance. Secure+recovery CLI restriction remains.
Observer output2 treats a wholly empty selected-command ledger as a balanced
snapshot only with owner0/high0; it remains NOT_EXERCISED and exit1. Real G
coverage does not turn a T zero counter into coverage. Natural timeout execution
is separately reported; timer start/cancellation alone cannot prove that path.
Old output1/overall FAILs remain saved; no image change for this classification.
The SDK --parent-fresh-pair test removes the designated peer binding through
normal security APIs and may persist that removal. build_audio builds only;
serial_flash.py writes/resets and control_campaign.py resets/runs it ONLY when
separately invoked under device authorization. No keys/IV/payload logging added.
Tests: test_host.py NEW --sanitize --temporary-build [--pool-1440]; unittest
discover -s tools/ws63_audio -p test_security_hci_evidence.py. Exact libraries,
evidence/failures and remaining producers: docs/ws63_audio/security-command-queue.txt.

Controlled STOP slow consumer and complete tail dispositions (default OFF)
------------------------------------------------------------------------
Python3 + local SDK: add --pcm-stop-sink-node 1 (or2) to the normal paired
320B/10ms --pcm-session --pcm-restart build. Optional
--pcm-stop-sink-delay-us 120000 accepts101..500 whole milliseconds. Build only;
no device changes. Both builds must declare the same target/delay. This is an
explicit negative: one task-context consumer per stream yields while holding
the existing PCM borrow. No limit, playback axis, credit or queue is extended.
The original timeout/first-failure overflow and normal DRAIN FAIL are retained.

After safe retirement, bounded CYCLE_STOP_TRACE/ROW and CYCLE_STOP_SLOW records
describe all originally eligible tail frames. Metadata lives in the existing
12 RX slots, archived before START; no extra PCM pool. Read-only
python3 tools/ws63_audio/stop_slow_evidence.py CAPTURE verifies typed build/capture,
unique generation/token/sequence, original due times, actual consumer return,
every tail disposition, native/public reclamation and retained-channel START.
Exit0 means controlled_trial_pass only, never normal_drain_pass, RF or M5 pass.
Observer output version2 allows only the uninjected peer to have eligible0,
requiring an empty trace, original normal STOP and exact zero obligations. It
reports nonempty_control_tail_exercised=false. Target still needs multiple
frames and actual timeout; missing rows cannot become an empty success. Old
version1 FAIL is retained separately. The core trace getter also requires the
current operation token, so a later START/fault cannot revive historical slots.
Inputs: existing capture/verified manifests; output: JSON to stdout. Original
stop_tail_evidence.py verdict is embedded and unchanged. Missing/overflowed new
trace, wrong target/time/identity, unexpected expiry or orphan rows fail.
serial_flash.py writes firmware/resets; control_campaign.py resets/captures only
when separately invoked under existing device authorization. Test commands:
test_host.py NEW --sanitize --temporary-build [--pool-1440]; unittest discover
-s tools/ws63_audio -p test_stop_slow_evidence.py. See stop-tail-policy.md.

Standard discovery radio campaign (D1a, isolated)
----------------------------------------------
build_audio.py NEW --control-node 1/2 --service-db --service-properties
--service-config --service-channel --pcm-session --startup-policy ready-gate
--iob-open-lead-events 20 --parent-timeout-ms 5000 --device-discovery
builds only, requiring Python3 and the local SDK toolchain. The PCM flag selects
the retained service/8KiB Host build context; this explicit discovery-only entry
does NOT attach PCM, connect, pair or install ISO. Default fixed-peer behavior
remains separate. Node1 actively scans for3s, node2 announces for6s; requests
are not completion. Actual enable/disable/remove callbacks retire the campaign.

serial_flash.py and control_campaign.py perform their documented device writes
and resets only when invoked separately on the authorized pair. Reuse the
existing capture driver with --seconds 25 --full-window and role-swapped builds.
discovery_evidence.py CAPTURE is read-only: verified typed build/capture,
callback/resource scope, actual SDK payload TLVs and peer bytes/name/services.
Its success is radio discovery observation, never PCM capability confirmation,
pairing persistence, third-party interop or a complete M0-M5 result. All outputs
are under ignored artifacts; source snapshots and exact argv are retained.
Observer2 additionally requires verified held-reset assertion/release receipts
and one correct node boot. It preserves raw prefixes and rejects failures inside
the reset window; never picks a later good scope to hide a failed instance.

For a single D1a scanner observing an external advertiser, run:

  python3 tools/ws63_audio/discovery_evidence.py SELECTED.uart.bin --scanner-uart

Use --peer-address 0123456789ab only with the peer's independently known public
address in SDK display order. The Python 3 tool reads one supplied scanner
boot and prints JSON. Keep the raw UART, reset receipt and selected-window
hash alongside the result. Each retained address has its original announce
and response, display name, 0605/0606 membership, table 89 presence and the
existing local selection decision. The scanner can hear an advertisement
without table 89. Seeing the two service IDs supports a service-discovery
observation; PCM capability requires the connected SSAP reads. The result
covers retained entries within the local TTL and capacity and preserves any
drops. It establishes neither peer hardware identity nor formal PCM delivery.
This offline command never accesses, resets or flashes either device.

One campaign per callback-owner lifetime: this SDK has no scan request token.
Timeouts retain ambiguous state; the source refuses silent generation reuse.
Candidates are task-owned,4 slots,255B combined payload per slot (local policy),
2s processing-clock expiry. Ingress is8 bounded copied messages with2 reserved
for control, existing Host notification, no ISR application/parser/printing.
Query/selection yields an owned hint, not permission to connect or accept PCM.
See docs/ws63_audio/device-discovery.md; tests: test_discovery,
test_device_discovery_platform and test_discovery_evidence.py.

Candidate -> parent -> capability query (D1b1 software candidate)
--------------------------------------------------------------
Add --peer-discovery --device-connect to the above node1 build command only.
Python3/local SDK required. Builds only: no flashing, reset or USB access.
This explicit one-attempt client selects a fresh public-address candidate after
the real seek-disable callback and an empty ingress queue, installs the existing
peer watch, issues the normal SLE connection request, waits for the actual
matching connection callback, then uses the existing real SSAP capability reads.
It stops before CONFIGURE/OPEN/PCM. Name is not a filter or a codec claim.
Default fixed-peer and isolated D1a entries remain separate. Generic incoming
server connections, safe same-stack rearm, pairing/history and PCM are pending.
The request publication guard now distinguishes a prebound watch from the SDK
call window and an accepted request. Pre-request/refused same-address callbacks
quarantine the attempt; SDK-call reentrancy remains supported, but cannot report
parent handoff before SDK acceptance. No new queue or radio owner. Actual C
counterexample/fixed sanitizer tests: test_device_connect_control; raw evidence
device-connect-publication-software-20261123-r1. This is not PCM or hardware proof.
SDK receipt c175be00: node1 candidate build and ordinary PCM-off-control pass;
484 source C/H per build match Git; PCM signed bytes equal the installed2fe
node1 image. No new hardware/RF round. Identity/readiness gaps and sealed index:
device-connect-publication-sdk-20261123-r1. To rebuild the old-C reproducer,
copy the software evidence to a NEW /tmp directory first; never rewrite sealed
inputs. Its expected old-C abort is not the fixed test's passing result.

python3 tools/ws63_audio/discovery_evidence.py SAVED_CLIENT_UART --connection-uart
is read-only. It checks version2 radio retirement, exact selected address and
advertisement revision/freshness, actual parent identity, independently decoded
SSAP intersection and normal query retirement. Its input SHA is retained; this
single-file command has NO verified reset/campaign provenance and cannot grant
hardware/interop/PCM acceptance. Legacy discovery-only campaign checks remain
strict version1; a mixed or missing evidence scope fails closed.
Tests: test_device_discovery_selection, test_device_connect_control and
test_device_connect_evidence.py. Device/SSAP boundaries in C models and all
synthetic observer logs are fixtures, not physical execution evidence.

Plain320B STOP control-output comparison
---------------------------------------
build_audio.py NEW --control-node 1/2 --service-db --service-properties
--service-config --service-channel --pcm-session --startup-policy ready-gate
--iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart
--pcm-baseline-journal builds only (Python3 + local SDK toolchain), no flash/reset.
Default OFF; ON reuses the existing task-owned48-record control journal. It
preserves the normal parent-retired resource fence, is distinct from secure
COLD_CONTROL, and changes no PCM/radio/time/credit policy. Input: current source;
output: ignored build manifest, image/ELF/map, exact commands and link audits.
Existing serial_flash.py flashes/resets; control_campaign.py resets/captures the
authorized pair only when invoked. No new hardware driver.
stop_tail_evidence.py CAPTURE automatically requires matching typed baseline
version1 and complete journal2 when declared. Overflow, live/duplicate rows,
missing original ordering or invented timed START handler evidence fail.
Old captures/default JSON stay unchanged. Journal success is not RF acceptance.
New baseline builds declare retired report3: capture/emission/source scope and
typed manifest must agree. channel_map_evidence requires the complete copied
RELEASE identity/time before capture, and journal output after parent teardown.
Default OFF remains report2; old baseline report2 keeps its original ordering
FAIL. No relabelling of saved UART or original verdict. Parent-only journal
review proves copied control occurrences only, never media window coverage.
Models use test_host.py; tool tests: test_control_journal_evidence and
test_stop_tail_evidence. See docs/ws63_audio/stop-control-output.md.

Standard audio public-information D0 models
------------------------------------------
No new device tool or protocol owner. Python3 + CMake + clang run the shared
test_host.py NEW --sanitize --temporary-build entry; add --pool-1440 for storage
regression. Input: current component/SDK headers; output: ignored artifacts with
source copies, commands, logs, JUnit and hashes. No flashing/reset/USB access.
New core/audio_device_info code is only in host targets at D0; production
announce/seek and fixed-peer regression are unchanged. Tests independently pin
standard type/length/LE bytes and table89 STREAM TYPE bitmaps, capacity/rollback,
TLV order/truncation/duplicates/unknowns, UTF-8 and PCM-only baseline isolation.
D1 owner/candidate updates, D2 connected capability intersection and D3 third-party
verification remain pending. See docs/ws63_audio/device-discovery.md.

STOP tail local-policy review (version1)
---------------------------------------
stop_tail_evidence.py CAPTURE is read-only Python3; no new dependency or device
operation. Input: an unchanged control_campaign directory, verified firmware
manifest/campaign pcm_stop_tail_version=1 and selected UART. Reuses live-map,
TX/RX retirement and one-RX-drain-per-real-STOP checks. Output: JSON to stdout,
exit0 only for complete local STOP-tail observation; full_acceptance alwaysfalse.
Do not overwrite original control-result.json. Missing/duplicate/unknown records,
timeout/cancelled normal tail, incomplete retirement or release fail the review.
CANCEL is a distinct explicit local policy, not a successful normal drain.
Declared two-cycle restart builds additionally require both CYCLE_STOP_TAIL
records: first must retain association through the second START, final must
release. Reuses v2 cycle clocks/owned-copy ledgers and original normal-wire,
8 callback CRC witnesses and single native lifecycle checks. The original
restart pass and quality counters remain separately reported; RF gaps/zero fill
are not excused or promoted to M5. Single-stream JSON output stays unchanged.
Normal firmware emits bounded STOP_TAIL/CYCLE_STOP_TAIL only after retirement;
records never modify standard STOP or PCM payload. Unit checks:
PYTHONPATH=tools/ws63_audio python3 -m unittest test_stop_tail_evidence
Host core/session/endpoint models: test_host.py NEW --sanitize --temporary-build.
See docs/ws63_audio/stop-tail-policy.md for clock/ownership/retained-history
boundaries. This tool does not certify radio results or M0-M5 acceptance.

Original native group position for0x25/0x26 backend work
-----------------------------------------------------
audit_iob_abi.py NEW --schedule-position-only --rom SAVED_ROM --layout-elf ELF
is read-only, never flashes/resets devices. Dependencies: Python3 and the local
RISC-V ar/nm/objdump toolchain. Input: hash-pinned libbgtp/ROM and an actual ELF
whose exported ROM symbols match. Output: new artifacts/ws63-audio/NEW with
raw member, exact function/ROM excerpts, commands, hashes and result.json.
Checks scheduler-node counter0 -> event_info+8 and original START/CANCEL paths;
does not infer an SDU/nonce sequence, clock conversion or successful update.
The same mode also extracts actual owned0x83 type gate, EE/ES getters and ROM
initializer: EE type2 selects the initial125us/30bit branch. This is not proof
of every update-with-instant branch, runtime arm/readback or clock calibration.
Unit detectors: PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi
The real cursor C integration is exercised by test_host.py (models, no RF).
Runtime arm/readback/retirement and AUTO remain unimplemented; no success flag.
ws63_native_iob_update implements partial choose/resolve callbacks: uses the
real group cursor, immutable original wire and explicit bounded owner window.
Models include both independent cursor faults and actual native-cursor linkage;
it has no production update registration or default successful install backend.

Initial MAP preparation (declared policy1)
----------------------------------------
Configured-channel binds can request one normal parent MAP procedure without
changing the Host mask/classifier/PHY/instant or the56B IOB wire. The pinned map
member's sole request comparison is locally rebound; an explicitly armed live G
with no first transaction may send a freshly computed unchanged candidate via
native constructor/forward/ACK/effective paths. Other comparisons remain libc.
No fake timeline, fixed all-map, new wait, PCM queue/credit or admission bypass.
SDK link audit follows actual __wrap_memcmp -> libc instructions, not names/data.
INITIAL_MAP_PREPARE is emitted once per parent after retirement; forwarding is
ownership transfer, not a peer ACK. Explicit manifest version and first-parent/
actual-event evidence remain required. Overflow/missing/wrong evidence fails;
legacy results do not change. Native/action/queue ownership and ordinary SLE
regression stay distinct from new PCM hardware acceptance. No new device tool:
build/host/offline tools remain read-only to devices; existing serial_flash and
control_campaign flash/reset/run the authorized pair. Full contract, commands,
hashes and limits:docs/ws63_audio/initial-parent-map-contract.md.

Initial parent-map provenance audit (read-only)
----------------------------------------------
audit_iob_abi.py NEW --initial-map-only --rom SAVED_ROM writes a new artifacts/
ws63-audio directory. Requires pinned local Controller library/ROM and the SDK
RISC-V ar/nm/objdump toolchain. Retains no-op classification branches, native
MAP constructor ownership/return values, initial connection map/time inputs
and ROM message entry points. JSON records hashes/commands/15 instruction
witnesses and unresolved admission boundaries. It does not seed a timeline,
change classification, authorize initial-map installation, flash/reset devices
or certify conformance. Repeated same Host mask is not a guaranteed refresh.
Tests:PYTHONPATH=tools/ws63_audio python3 -m unittest test_initial_map_abi
See docs/ws63_audio/initial-parent-map-contract.md for exact function offsets,
standard comparison, raw evidence and the still-unresolved implementation gate.

Default PCM retired report lifecycle (typed version2)
----------------------------------------------------
The 55b46cad hardware FAIL proves public RELEASE + local SSAP idle is not
permission for blocking UART output while connected. V1 evidence/results remain
unchanged. V2 captures endpoint values on actual public completion, separately
from emission. It lets the normal Host/control path proceed, then reuses the
existing post-disconnect outlet. Bulk output requires inactive/unbound media,
actual SSAP teardown, native parent destruction, absent event/LM/HCI RX refs and
no pending LLCP work. This is not a per-response peer ACK. Both formal operations
must still succeed independently; original deadlines and failure results remain.
The unchanged four-row parent tail is frozen at actual media retirement. Endpoint
snapshots reuse the bounded two value slots (one for multi-cycle fixtures); no
PCM/native ownership, expanded media queues, tasks, added waits or credit changes.
Overflow is explicit and invalidates evidence, never blocks protocol. Clock retry
is printed once per parent/native epoch; cold-control keeps its prior outlet.
channel_map_evidence.py RUN (read-only, JSON stdout) preserves legacy0/v1 behavior
and validates v2 capture/emission identity, order, real disconnect, close and
RETIRED_DETAIL_SCOPE parent_retired. Missing/duplicate/dropped/bad-clock evidence
fails. Dependencies and existing flash/campaign device effects are unchanged.
Long post-teardown printing is not protocol latency, calibrated E2E or a proven
Host response bound. Details: docs/ws63_audio/retired-report-lifecycle.md.

First-event parent-map witness (declared version1)
------------------------------------------------
Configured-channel builds now retain one exact accepted native snapshot and
protocol transition at the first actual IOB event, before its native program.
FIRST_PARENT_MAP prints only at the existing retired task outlet. The four
working timeline slots, first8/event-change journal, media pools and wire stay
unchanged. Failed capture is explicit and does not change the native result.
channel_map_evidence.py RUN requires the typed matching manifest version1.
It preserves the old tail-only result separately, and requires the first-event
witness plus working tail to form a contiguous1..latest union, with approved
event maps, exact effective instants and independent protocol->SED conversion.
Gaps, conflicting duplicates, missing/wrong-version rows, readback differences
and journal overflow still fail. This cannot certify an unbounded map history;
six or more revisions generally exceed this facility. Legacy files/manifests
retain their old FAIL and are never reconstructed from current registers.
Dependency/input/output/device effects match the existing map CLI: Python3,
saved RUN/campaign/build/UART; JSON stdout, no device changes or result rewrite.
Details: docs/ws63_audio/first-parent-witness.md.

OPEN pre-close cause evidence (fault-only version1)
-------------------------------------------------
open_admission_evidence.py SELECTED_UART --manifest BUILD/manifest.json reads
the two named first-wait/terminal checkpoints and stage counters. Requires
Python3 and existing local parsers, no third-party package or device access.
Output is JSON on stdout; save to a NEW artifacts/ws63-audio/ path. Input must
be the one reset/boot-selected UART slice; retain full raw UART and offsets.
Missing, duplicate, overflowed, saturated or inconsistent records are incomplete.
Exit0 means diagnostic records are complete, including a genuine TIMEOUT;
it NEVER means OPEN/map/PCM success. It does not rewrite control-result.json.
Current task outlet is fault retirement, before explicit LLCP close. A normal
successful release need not emit these fault-only rows. This does not add hot
RELEASE printing, latch a radio clock, seed a map or change admission policy.
build_audio declares service_channel_open_admission_version=1; paired fixtures
require typed matching versions. Models and offline tools do not flash/reset;
serial_flash DOES write/reset, control_campaign DOES reset/capture.
Details: docs/ws63_audio/open-admission-diagnostics.md.

Controller native-clock TX/RX provider (default OFF, capture2/provider1)
--------------------------------------------------------------------
build_audio.py --pcm-controller-clock-use requires --pcm-controller-clock-capture.
Use only the admitted native pair for TX/RX projections; a cache miss, changed
reference or stale age fails without Host-latch fallback. Origin/constructor
and the two diagnostic control samples retain their old boundaries. The wire,
r1,2ms grace, sink, payload/pools/credit and AUTO proofs remain unchanged.
CONTROLLER_CLOCK_SCOPE version2 execute1 means clock use ONLY, not AUTO or
physical-bound verification. New retained SERVICE_T_CONTROLLER/RX_CONTROLLER_CLOCK
stamps link the actual async pair to each choice/RX identity. Old checks remain
strict for legacy task brackets; new provider interpretation requires matching
manifest versions and exact owner/reference/query stamps. No implicit fallback.
controller_clock_evidence.py BUILD --build --provider --output NEW.json audits
actual selected call sites; RUN --provider --output NEW.json validates metadata.
Existing phy_evidence/wake_budget_evidence read the explicit provider revision.
Python3/FP105, model/SDK/serial dependencies are unchanged. Offline tools/models
DO NOT operate devices; serial_flash DOES flash/reset, control_campaign DOES
reset/run/capture. Do not overwrite evidence outputs. Details and limits:
docs/ws63_audio/controller-clock-provider.md.

Controller native-clock paired observation (default OFF, capture1, execute=0)
-------------------------------------------------------------------------
build_audio.py --pcm-controller-clock-capture requires service-timing and
excludes clock-deadline. Preserve exactly one original clock call for every
caller; only pinned gle_isr+24 in ISR supplies a TCXO-bracketed private copy.
Final-ELF checks enforce the actual return PC, comparison and ROM0x136576 call.
Host TX/RX only OBSERVE this copy alongside the old clock: no selection/r1/
sink change, fallback, new radio request or capability claim. Parent/owner/
reference sequence, span and age checks fail closed. Report only after quiet.
controller_clock_evidence.py BUILD --build --output NEW.json audits final ELF;
controller_clock_evidence.py RUN --output NEW.json validates bounded UART
records and aggregate availability. Python3/FP105/readelf are required, as in
stack_audit. Outputs must be new paths under artifacts. Tools/models do NOT
operate devices; serial_flash DOES flash/reset and control_campaign DOES
reset/run/capture. Model, static, build and hardware results stay separate.
Exact evidence/commands, counter scope, timing and missing bounds:
docs/ws63_audio/controller-clock-capture.md. No PHY calibration or AUTO proof.

Clock readout comparison (default OFF, policy2/capture3)
-----------------------------------------------------
--pcm-clock-deadline now records the first-ready word and one separate final
read ONLY after the owning TX continuation exceeded256 status polls. This
matches a pinned ROM readout step; ordinary RX/startup/<=256 completion remain
legacy controls. A busy final read fails closed. No new request/SDU retry,
radio target, r1/grace, payload/queue/credit or capability change. Old policy1/
capture2 logs/images remain replayable; mixed declarations reject.
audit_iob_abi.py NEW --clock-only --rom SAVED_ROM also audits the post-ready
ROM instructions and compiles fixtures/clock_request_masks.c with the saved
clock_mask_flags.json (FP105 toolchain plus existing objdump/Python3 required).
It writes only artifacts, has no device effect. The model/build/offline tools
also have no device effect; serial_flash DOES flash/reset, control_campaign
DOES reset/run/capture. Native ready/readout differences are NOT physical
clock calibration, accepted SDUs or formal PCM success. Full commands,
versions, observations and limits: docs/ws63_audio/clock-readout.md.

TX clock acquisition within an absolute budget (default OFF)
-----------------------------------------------------------
build_audio.py --pcm-clock-deadline requires --pcm-clock-failure-capture and
service-timing. Paired capture2/policy1 distinguishes it from capture1's256
reads. Only the explicit owning TX path continues the SAME pending transaction;
no second request or SDU retry. Each extra read requires a monotonic TCXO guard
inside the original1000us span;4096 total reads are a finite-call fault guard,
not a measured wall-time/IRQ bound. RX/startup retain the legacy path. Quiet
policy and first4 usable-clock witnesses are checked by the existing PHY/wake
observers; usable clock is NOT successful SDU publication or formal PCM RX.
Python3/SDK/model dependencies and artifact-only offline behavior are unchanged.
serial_flash DOES flash/reset; control_campaign DOES reset/run/capture. Exact
inputs/outputs, commands and pending hardware: docs/ws63_audio/clock-acquisition-budget.md.

Clock failure capture (default OFF)
-----------------------------------
build_audio.py --pcm-clock-failure-capture requires --pcm-service-timing.
No extra latch-register access: record actual initial/last values and poll count,
preserving one request /256-poll budget. An admitted early failure adds one TCXO
after-read; timing perturbation is not assumed zero. Caller-owned phase capture
and existing first4 rejections are reported only at normal media quiet.
Use existing PHY rejection observer; paired pcm_clock_failure_capture_version1
requires TX rejection semantics1. No source retry, window shift or AUTO proof.
Stack audit also preserves leading allocation across leaf epilogues and follows
actual observed wrappers. Test/build/offline commands do not modify devices;
serial_flash/control_campaign DO flash/reset/run. Inputs/outputs, dependencies,
exact commands and remaining limits: docs/ws63_audio/clock-failure-capture.md.

TX admission result semantics v1
--------------------------------
Service-timing builds now declare pcm_tx_rejection_semantics_version=1; no new
mode/CLI switch. CLOCK-stage TIMEOUT before the separately observed SDU deadline
becomes real sent(CLOCK_SAMPLE), counted as tx_failed; raw_result remains -8.
At/past that deadline stays TIMEOUT. No retry, retarget, resource or RF changes.
The existing PHY rejection observer checks versioned stage/raw/public results,
public failed/expired lower bounds and the unchanged conditional SELECT model.
Legacy missing version=0 is replayable; mixed/unknown versions are rejected.
Use existing test_host, build_audio, phy_evidence and verify_evidence commands;
offline/build commands do not modify devices. serial_flash/control_campaign DO
flash/reset/run devices. Exact arguments, output schema and validation limits:
docs/ws63_audio/tx-admission-results.md. Original failure logs stay in artifacts.

Submission wake drain comparison (default OFF)
----------------------------------------------
build_audio.py --pcm-submit-drain requires the before-source comparison chain.
It consumes only submission reasons after an atomic public queued-copy check;
notified relay skips stale event bits, retaining initial/timeout polls and all
completion/RX/control/deadline notifications. It never returns credit or frees
a native buffer. Version1 declarations are paired; old missing stays0.
relay_budget_evidence.submit_drain_observation reads the one quiet
WORK_SUBMIT_DRAIN record; wake_budget_evidence.py RUN --phy RUN.phy.json uses
it only when declared. Linked-call audits use final ELF FUNC boundaries.
Python3 and existing SDK dependencies apply. Build/models/offline tools write
artifacts and do not access devices; serial_flash writes the authorized app
partition and resets; control_campaign resets/captures. No timing bound or
PCM acceptance follows from fewer posts. See submission-wake-drain.md.

Versioned service source duration
--------------------------------
build_audio.py --pcm-service-timing uses the existing explicit --pcm-duration-ms
with revision1 (3000..86400000ms,10ms aligned); no extra radio capability.
Older missing/0 manifests remain3s. pcm_profile.service_duration_ms enforces
strict types, pairing and explicit intent; capture_budget_ms requires the
existing source-duration+15s observation margin before device reset. It does
not guarantee successful connection or an actually continuous source window.
Build writes only artifacts; serial_flash writes the authorized app partition
and pulses nRESET; control_campaign resets/captures. Existing Python3/SDK/USB
requirements apply. Source/actual-runtime evidence stays separate from capture
length and from RF/E2E/long-test acceptance. See delivery-distribution.md.

Full local delivery distributions
---------------------------------
service_timing_evidence.py delivery-distribution RUN/SERIAL.uart.bin --parent P --generation G
reads existing UART and emits JSON; Python3 only, no flash/reset/device I/O.
PERIODIC_DEVIATION covers the retained assembler epoch; APP_RX_DEVIATION uses
an existing clock read inside formal content-valid PCM callbacks over the
endpoint lifetime. They have different denominators. Version1 is paired and
requires receive-budget; old missing manifests stay0. wake_budget_evidence.py
RUN --phy RUN.phy.json incorporates declared observations without changing
PCM acceptance or granting planner timing proof. Fixed bins, invalid/early,
cutoff and saturation are independently checked. See docs/ws63_audio/
delivery-distribution.md for clock semantics, models, input/output and limits.

IOB parameter/update preparation
--------------------------------
Core protocol preparation and its tests are documented in
docs/ws63_audio/iob-parameter-update.md. Run test_host.py NEW --sanitize
(and --pool-1440 for the larger pool). These are host models, not a live
parameter transaction. Raw wire codec ABI stays raw; the new count helpers
normalize only0x23/24 counts. Update preparation takes the source opcode for
receiver-relative direction, an expanded OLD group ordinal and0x26 offset.
The new helpers are currently GC in the firmware: no AUTO/install/switch
success is declared. Existing build/test/verify only write artifacts and do
not flash/reset; retained driver-command.json gives exact SDK reproduction.

Build invocation provenance
--------------------------
build_audio.py NEW_NAME [options] creates artifacts/ws63-audio/NEW_NAME and
records driver-command.json immediately after validating arguments and creating
the new directory. It contains the actual Python/driver argv and working
directory; the same record is in a successful manifest's driver_command field.
The existing manifest command field is the SDK build subprocess, NOT the full
build_audio.py invocation. Older manifests lack driver_command: a reconstructed
reproduction command must be labelled as such, not treated as captured argv.
No environment dump or device access is added. Python3 and the usual pinned SDK
dependencies apply; successful builds index/hash driver-command.json as well.

Fresh parent pairing experiment
--------------------------------
build_audio.py --parent-fresh-pair requires --pcm-secure on both boards. Build
only writes artifacts; executing this firmware uses normal SDK unpair for ONLY
the configured test peer before connection and may persist its key removal. It
then requires auth0 entry and normal fresh authentication; no native state edits.
control_campaign.py validates matching manifests before nRESET. Dependencies
and ordinary build/flash commands below are unchanged. Read
docs/ws63_audio/fresh-pairing.txt for ABI, ownership, commands and limitations.
Offline parent_auth_evidence.observe_fresh_pair(raw_uart_bytes) requires actual
fresh auth plus exercised SM retirement; it is not a PCM/M4/M5 verdict.
analyze_control.py RUN --output /tmp/fresh-reanalysis.json now includes this
observation and selected SM command retirement with manifest checks. Read-only:
Python3, existing campaign.json/UART inputs, separate JSON output; no device I/O.
Exit1 still means overall gates failed even if fresh pairing passed. Do not omit
--output when preserving an original campaign result. Integration tests:
PYTHONPATH=tools/ws63_audio python3 -m unittest test_control test_parent_auth_evidence

Selected SM timer final-link audit
-----------------------------------
build_audio.py invokes audit_timer.sm_timer_edges for parent-auth candidates.
It checks39 bounded functions and3 callback bindings, including the compiler
split add.part.N body, and emits owned-sm-timer-link-audit.json in the new build
artifact directory. Requires Python3 and pinned SDK/binutils; input is the final
ELF symbols/disassembly/map. It does not flash/reset or claim RF acceptance.
Run the existing test_timer_audit suite for positive and counterexample fixtures;
use test_host.py NEW --sanitize for actual owner C with modeled kernel/native SM.
No new standalone audit script or private protocol is introduced.
Offline parent_auth_evidence.observe_security_timers(raw_uart_bytes) separates
a quiet retirement snapshot from actual timer exercise; created=0 returns
NOT_EXERCISED/pass=false. It does not alter the original PCM verdict, equate
retirement with fresh authentication, or certify automatic recovery. Run
PYTHONPATH=tools/ws63_audio python3 -m unittest test_parent_auth_evidence.

Combined timer disposal and SM lifetime audit
-------------------------------------------
audit_service_abi.py NEW --security also retains security-record removal and
global cleanup objects/functions. Uses pinned local SDK/binutils, outputs
artifacts/ws63-audio/NEW with commands/hashes; no device/key access or reset.
audit_timer.py's owned_timer_edges checks the combined delete-and-free wrapper,
three actual SM consumers and original fallback in addition to existing HCI
ownership edges. build_audio runs this audit; failure rejects the candidate.
Test:PYTHONPATH=tools/ws63_audio python3 -m unittest test_timer_audit.
Ownership models:python3 tools/ws63_audio/test_host.py NEW --sanitize.
Neither tool flashes. Selected SM timer ownership is now implemented; see
docs/ws63_audio/security-timer-ownership.txt for scope and untested hardware limits.

Downstream encryption HCI lifetime audit (read-only)
--------------------------------------------------
python3 tools/ws63_audio/audit_service_abi.py NEW --security-hci
Requires the pinned SDK archives and bundled RISC-V nm/ar/objdump (same as the
other ABI selections). Writes artifacts/ws63-audio/NEW with 32 function extracts,
objects, relocations, library/driver hashes and extraction commands. Fresh names
only. No device access, flashing, reset, key reads or runtime changes. This is
static evidence for the outstanding secure-recovery producer fence, not proof
that HCI/event/hash producers are quiet. See security-command-queue.txt.

Selected native security command queue checks
--------------------------------------------
parent_auth_evidence.linked_security_queue(nm, disassembly) is called by
build_audio.py for parent-auth candidates;38 checks keep original10 native
producers/consumers, dispatch and retirement paths. Requires Python3 and pinned
SDK/binutils (usual build dependencies). Input:retained symbols.txt/linked.asm;
output:security-queue-link-audit.json under the build artifact directory.
Run PYTHONPATH=tools/ws63_audio python3 -m unittest test_parent_auth_evidence;
run python3 tools/ws63_audio/test_host.py NEW --sanitize for ownership models.
These tools/tests/builds do not flash/reset devices. The offline function
observe_security_queue(raw_uart_bytes) verifies a unique, exercised, balanced
selected-command retirement snapshot against the same parent generation; it
returns pass plus full_acceptance=False. Missing/corrupt/unbalanced rows fail;
original parent fault and PCM verdicts remain separate. No full security/timer/RF
pass follows from link, model or this bounded snapshot success. Details:docs/ws63_audio/security-command-queue.txt.

Isolated external audio hardware
--------------------------------
See peripheral/README.md for bounded DSLogic capture, saved/restored GPIO pulses
and ES8311 identity reads. These tools modify idle-board GPIO temporarily, but
do not flash/reset or start playback. Raw evidence stays in artifacts; mapping
and electrical limits are in docs/ws63_audio/peripheral-hardware.md. Current user-confirmed wiring is CH24=305/GPIO08 and CH25=301/GPIO08 with
common GND; keep pulse verification/results separate from presumed mapping.

Wrong child-key negative experiment
-----------------------------------
Add --pcm-wrong-key-role 0 (G) or1 (T) to the explicit secure aligned capture
build. Both boards must declare the same target. Only the child's installation
copy changes; the parent key is untouched and no key/IV bytes are logged.
Use the existing SDK build/flash/campaign dependencies below. Build is local;
flash and control_campaign modify/reset the authorized devices. Raw evidence
belongs under artifacts/ws63-audio/NAME, never overwrite an earlier run.
Offline inspection (reads only UART, prints diagnostic JSON):
  python3 tools/ws63_audio/secure_pcm_evidence.py UART --role 0 --target-role 0
Exit0 requires actual TX/RX errors, no payload delivery and resource retirement;
missing evidence or a failed observation returns1. full_acceptance is always
false. It does not edit control-result or certify isolated MIC corruption/M4.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_secure_pcm_evidence test_pcm_profile
Hardware status, hashes and limitations: docs/ws63_audio/secure-pcm-entry.txt.

TX address-layout experiment
----------------------------
Add --pcm-tx-align4 only with --pcm-secure --pcm-layout-capture to build_audio.py.
It validates the pinned ROM allocation layout, moves TX data forward within its
owned block to a4-byte boundary, preserves payload/MIC lengths, and restores
allocator metadata on rollback/retired close. Both campaign boards must match.
Build requires the same SDK/toolchain as the secure entry below; build alone
never flashes/resets. control_campaign resets both authorized boards and stores
raw UART/campaign/manifests in a new artifacts/ws63-audio/NAME directory.
This is a controlled diagnostic candidate, not a supported cipher ABI or RF
result. The default secure image is checked unchanged. Tests:
  python3 tools/ws63_audio/test_host.py NEW --sanitize
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_native_layout_evidence
No devices are accessed by those tests. See secure-pcm-entry.txt for hashes,
allocation assumptions, constraints and actual hardware status.

Native PCM layout capture (explicit diagnostic firmware)
-------------------------------------------------------
Add --pcm-layout-capture to the documented --pcm-secure single-session build.
Requires the same local SDK/binutils/Python3; rejects ordinary/plaintext entries.
build_audio only builds; serial_flash DOES overwrite the application partition,
and control_campaign DOES reset/capture the authorized boards. Both build
manifests must select the same flag. No per-frame logging or acceptance change.
Output: one immutable native TX and RX buffer per BOOT, up to648B each, printed
after retirement as PCM_LAYOUT/PCM_LAYOUT_DATA. Tail bytes are not assumed valid.
See secure-pcm-entry.txt for field units, firmware hashes and exact limitations.
Host tests: python3 tools/ws63_audio/test_host.py NEW --sanitize
Offline tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_layout_evidence test_pcm_profile test_control_campaign
Use pcm_session_evidence.native_layout_observation(raw_uart_bytes, receiving_node)
to reconstruct chunks and test offset0/2 ramp hypotheses. JSON is diagnostic
only, full_acceptance=False. Save raw logs/results in artifacts/. No device
access occurs in these tests or offline reconstruction.
The901b9547 hardware capture shows a truncated ramp: offset2 still misses its
last sample. The offline tests retain both actual CRC counterexamples.
`audit_iob_abi.py NEW --rom SAVED_ROM` now also disassembles the pinned GLE TX
buffer initializer/allocator/free routines (0x138182..0x13834a). It reads local
libraries and the saved hash-pinned ROM only; no device, flash or reset. Output
includes tx-buffer-allocation-rom.asm and result.json under artifacts/NEW.
The ROM's block+2 allocation is evidence to investigate, not proof that cipher
DMA rounds addresses or that changing alignment alone fixes encrypted PCM.
The native TX owner now reserves the ROM block's two-byte headroom when
checking capacity and limiting captures. `test_host.py NEW --sanitize` includes
plain/secure exact-capacity and adjacent-block regressions; no device access.
Boundary failures and SDK evidence: tx-block-capacity-evidence-20261103-r1.
This does not change radio slots, RX offsets or claim an encrypted PCM fix.

First invalid PCM observations
------------------------------
The existing PCM endpoint retains at most one RX and one consume failure per
endpoint session, emitting BAD_PCM only in the deferred/retired report. Reason
codes, CRC coverage, payload edges and limits: docs/ws63_audio/secure-pcm-entry.txt.
No application payload is changed, no live per-frame print, no ISR callback.
`pcm_session_evidence.bad_pcm_observation(raw_uart_bytes, node)` is an offline
probe for the first generation320B ramp's two-byte-prefix hypothesis. It checks
stored edges/full-buffer CRC, returns records and full_acceptance=False, never
repairs payloads or alters acceptance. node is the receiving endpoint1/2.
Test with PYTHONPATH=tools/ws63_audio python3 -m unittest test_bad_pcm_evidence;
raw input and JSON examples are in first-bad-pcm-hardware-evidence-20261103-r1.
Run test_host.py NEW --sanitize (Python3/CMake/Clang/SDK headers) for buffer,
identity, bounds and ownership models; PYTHONPATH=tools/ws63_audio python3 -m
unittest test_control verifies current BOOT policy labels without granting secure
acceptance. Outputs remain in artifacts/. Neither command accesses devices.
The existing serial_flash/control_campaign tools DO flash/reset/capture; use
only the authorized boards and fresh output directories. SDK builds do not
flash automatically. First-bad-pcm evidence records exact firmware hashes.

Secure PCM entry experiment
--------------------------
`build_audio.py NEW --pcm-secure` with the normal baseline PCM service flags
builds an explicit320B/10ms cipher/MIC candidate. Requires the local SDK/toolchain;
full command, limits and hashes: docs/ws63_audio/secure-pcm-entry.txt. No build
command flashes/resets. It excludes after-PCM authentication,20ms,recovery and
reuse fixtures until those security paths are implemented. Default PCM unchanged.
The linker audit checks private identities, admission, installer and TX health;
stack_audit follows actual selected wrappers, still not a complete peak bound.
`test_host.py NEW --sanitize` includes real pre-media guards and secure profile/TX
models. Required-security backend tests add request/RX/queued-RX/TX/poll loss
and completion/cleanup cases; the real service gate has separate identity/task
checks. These models do not verify encrypted payloads or MIC. The same commands
archive inputs and outputs, without touching devices.
`python3 -m unittest discover -s tools/ws63_audio -p 'test_*evidence.py'`
and `PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_stack_audit`
validate evidence/profile boundaries. All outputs go to ignored artifacts/.
control_campaign (DOES reset/capture boards) records/matches pcm_secure_experiment.
Its analyzer deliberately marks encrypted acceptance unimplemented until independent
secure wire/install/MIC observations are connected; raw PCM evidence is retained.
serial_flash (DOES modify app Flash) uses the existing authorized-device interface.
The completed first candidate capture has ZERO valid PCM on both boards; raw
bad counters combine callback/consume validation, not distinct air or MIC failures.
See secure-pcm-entry.txt for failure evidence and the unresolved public plaintext
policy in that historical firmware. The current explicit build now enforces
REQUIRED via live service/private-owner admission and rejects plaintext fallback;
BOOT says required-experimental. The262f5695 two-board run exercised this policy,
but formal PCM validation still failed on both boards; see the first-bad-frame
record above. Policy enforcement is not encrypted content acceptance.
Do not treat this entry or its profile as a supported secure release.
The existing secure_start host fixture also covers1920 actual reservation-window
cases (two roles, four parent occupancies, slot/fine boundaries). It is a model,
not device installation/decryption evidence; test_host archives inputs/results.
The shared test_ws63_profile fixture is compiled for default, fixed20ms, period
switch and secure builds. Each probes2.5/5/10/20ms admission, asymmetric/rejected
configurations, serialized peer-field mutations and full-frame byte boundaries.
Run with test_host.py NEW --sanitize; for an existing retained host build:
  ctest --test-dir BUILD -R '^(ws63_pcm_supported_radio_profile|two_row_profile_subset|fixed20_profile_subset|secure_profile_subset)$' --output-on-failure
These are host policy/airtime models, not new modes or hardware capacity results.

Parent reservation guard regression (host only)
----------------------------------------------
Run `python3 tools/ws63_audio/test_host.py NEW --sanitize` with Python3, CMake,
Clang and the existing SDK headers. It snapshots the current component/tests
and headers under artifacts/ws63-audio/NEW; commands, logs, hashes and JUnit
are retained. No flash, reset, device access or radio result is produced.
The existing test_native_start fixture now checks the actual T reservation
start (500us earlier than wire instant), full front/rear guards, both roles,
10/20ms, fine boundaries and unchanged failure output. For a configured host
build, select only these groups with:
  ctest --test-dir BUILD -R '^(native_iob_start_model|experimental_20ms_profile_native_translation)$' --output-on-failure
Do not equate these pure geometry/publication models with RF or secure profile
acceptance. Current evidence and historical correction: docs/ws63_audio/fixed-radio-profile-audit.txt.

Private secure-IOB installation audit (no device mutation)
=======================================================
`audit_service_abi.py NEW --security` also extracts both native key-derivation
callers, IOB SED/counter initialization, counter helpers and MIC RX length.
It includes ACB/IOB RX handlers, both HCI bridges and ACB MIC filtering to compare
buffer/length ownership. Static ACB buffer+2 is not an IOB payload-offset rule;
the unresolved secure two-byte-prefix evidence is in secure-pcm-entry.txt.
Inputs are pinned local libraries; dependencies are the existing WS63 GNU
binutils/Python3; output objects, relocations, disassembly and manifest live in
artifacts/ws63-audio/NEW. No keys are read from hardware and no flash/reset occurs.
`test_host.py NEW --sanitize` reuses the native constructor fixture with the
actual private material owner; Native/ROM/SM remain stubs. `build_audio.py` with
--parent-auth-after-pcm now requires9 private installation/retirement call edges
in addition to the parent-auth audit. Output private-iso-install-link-audit.json
is a static integration check, never a secure PCM or RF verdict. Existing switch
semantics remain plaintext PCM then parent authentication, NOT encrypted ISO.
`python3 -m unittest discover -s tools/ws63_audio -p 'test_*evidence.py'` includes
missing/foreign/duplicate call-edge negatives. See parent-crypto-material.txt
for commands, source/firmware hashes, original integration miss and open M4 work.

Playout rejection samples: the tracking core retains one value-only sample per
reason (eight maximum) and prints them after normal retirement. analyze_control
recomputes the first failed bound and checks full-width counts/coverage. It does
not infer RF or calibrated timing, or impute absent old samples. Existing Host
runner/dependencies cover first-sample retention, GAP pre-state, wrap, generation,
ISR/reentry and malformed records. Build/test/analyze do not access devices.
Commands, storage/stack cost and current hardware status:
docs/ws63_audio/playout-reject-samples.txt.

Consumption accounting: analyze_control.py reports consumption_observation only
when the final core-lifetime CONSUMPTION record is present. It checks full-width
RX-consumed/calibrated partitions and exposes skipped consumption separately
from zero fill; neither is successful PCM. Old records are not imputed as zero.
The record is emitted only in endpoint retirement reports, with no per-frame
printing or timing-policy changes. test_host.py and test_pcm*evidence.py use the
existing Host dependencies/outputs and do not touch devices. Candidate status,
commands and limits: docs/ws63_audio/consumption-accounting.txt.

Playout wake regression: test_host.py NEW --sanitize now also drives the real
endpoint through its selected source/playout absolute timer (100us modeled
latency), 10/20ms, both identities, +/-500ppm, jitter/loss, wrap and retirement.
It does not invent exact playout wakes and does not certify RF. Same host build
dependencies/snapshot/JUnit output as below; no flash, reset or device access.
PLAYOUT_REJECT is a bounded post-run reason partition: analyze_control checks
its total against ignored when present; old firmware reports remain unchanged.
SDK link audit checks endpoint -> deadline selection -> native timer, and the
tracking-only public playout query. See docs/ws63_audio/playout-clock.txt.

Digital playout tracking experiment: build_audio.py NEW --control-node N with
the normal service/PCM flags plus --pcm-playout-tracking enables a receiver-local
bounded phase follower. Omit the flag for fixed cadence. No new radio mode or
calibrated E2E capability; currently excludes period switching. Dependencies and
build artifacts are those of build_audio below; build/test/analyze do not access
devices. control_campaign records the selected policy; PLAYOUT_CLOCK counters are
checked separately by analyze_control and never replace PCM acceptance gates.
test_host.py NEW --sanitize covers independent clocks, jitter, loss, wrap, restart
and rebuffering in the real core. Details/commands/limits: docs/ws63_audio/playout-clock.txt.
Duration evidence accepts only known source/playout suffixes on the unique BOOT;
unknown, duplicate or detached tokens are rejected. This parsing support does not
waive loss/rejections, old overall gates, or turn local slew into calibrated E2E.

Local residence/deadline regression: test_host.py NEW --sanitize reuses test_audio
for LOCAL100ms/+1us, before/after callback ownership, calibrated uncertainty,
sequence wrap, STOP/START and independent producer/sink clocks (100ppm for a
modeled450s, 10/20ms). Dependencies and output snapshots/JUnit are the same Host
runner below; no flash/reset/device access. Large zero-fill in the drift model
remains a failure of clock discipline, not a latency or delivery acceptance.
See docs/ws63_audio/deadline-wake.txt for old negative controls and candidate builds.

Control deadline regression: test_host.py NEW --sanitize reuses test_audio for
STOP/RELEASE/READY CONFIGURE at before/exact/after deadline, early completion
processed late, slow synchronous backend/retirement callback, expiry before
dispatch, and fault plus quiescence certificate. It checks retained native loans
without proof and safe credit recovery with proof. Inputs/outputs/dependencies
are the same host runner below; no device access. Current behavior and retained
old negative replay are documented in docs/ws63_audio/deadline-wake.txt.

Slow callback/deadline regression: python3 tools/ws63_audio/test_host.py NEW --sanitize
uses the existing test_audio fixture with controlled local-clock advancement in
RX and TX completion callbacks (no real sleeps/device access). Covers10/20ms,
local/calibrated time, sequence wrap, exact playout boundaries, safe expiry and
STOP/START reuse. Dependencies: Python3, CMake, Clang and existing SDK headers.
Inputs: core and test sources; outputs: snapshots, commands, logs/JUnit and result
under artifacts/ws63-audio/NEW. Does not flash/reset or claim hardware latency.
The retained late-STOP negative and its separate control deadline repair are in
docs/ws63_audio/deadline-wake.txt. Media tests alone do not validate that budget;
control tests above cover it at host level, with hardware coverage reported separately.

Per-channel TX residency in reconfiguration observations
  pcm_reconfigure_evidence.py reuses tx_residency_observation inside each actual
  SERVICE_CHANNEL_SCOPE and uses that cycle's format. A longest-ticket sample
  must fit its own cycle origin/end; parent generation alone is not unique.
  Missing historical samples are not fabricated. Local queue/native-hold/DONE
  times do not prove air ACK, concurrent-credit occupancy or E2E latency.
  Inputs: retained UART/build metadata; output: channels[].residency in the
  independent JSON observation. Main quality/acceptance gates remain unchanged.
  Python3 stdlib. Run: python3 tools/ws63_audio/analyze_control.py RUN --output NEW_JSON
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_reconfigure_evidence
  No device access/reset/flash. Role-swap evidence and limitations:
  docs/ws63_audio/parent-update-owner.txt (latest section).

Normal parent-period switch observation
  parent_update_evidence.period_switch_observation checks two actual80/160/80
  update transactions, identities, fixed deadlines, native activation, public
  CONFIGURE/START ordering and retirement. It is read-only and does not run RF.
  analyze_control.py selects this scope for explicit period-switch metadata;
  existing single-update campaigns retain their original observer. Main PCM
  gates/FAIL remain unchanged. T poll is not a separate confirmed completion
  timestamp; no cross-clock latency is inferred.
  Python3 stdlib; input retained UART/build metadata, output independent JSON.
  Run: python3 tools/ws63_audio/analyze_control.py RUN --output NEW_JSON
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_parent_update_evidence test_control
  No flash/reset/device changes. Hardware results, evidence and limitations:
  docs/ws63_audio/parent-update-owner.txt, latest section.

Explicit period-switch fixture (experimental; default OFF)
  Add --pcm-period-switch to the --pcm-reconfigure build command below.
  Runs three normal streams10ms/320B ->20ms/640B ->10ms/320B on one retained
  parent. --pcm-duration-ms is PER stream, must be divisible by20. Uses normal
  CONFIGURE and actual parent activation; no debugger configuration injection.
  Requires Python3, local SDK/compiler; inputs component/SDK source; outputs
  source snapshots, ELF/map/signed image, hashes/link audits under artifacts/.
  Build/test commands do NOT access hardware. Existing same-format two-cycle
  and default fixtures remain separate. Runtime app-stop is unsupported in
  this fixed experiment; failure/recovery/fixed20 fixtures cannot be mixed.
  control_campaign.py resets/captures BOTH authorized devices, requires matching
  modes and at least3*duration+15s. It does not flash; serial_flash.py does.
  pcm_reconfigure_evidence.py reuses scoped retirement, per-cycle wire/PCM and
  pair checks; analyze_control.py keeps overall period-switch acceptance false.
  Local samples/retirement are not calibrated consumption or parent-update proof.
  Host models: python3 tools/ws63_audio/test_host.py NEW --sanitize
  Tool tests: PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
  Replay: python3 tools/ws63_audio/analyze_control.py RUN --output NEW_JSON
  Tests/replay are read-only on devices. Full commands/evidence/remaining work:
  docs/ws63_audio/parent-update-owner.txt (latest section).

Public RX rejection-state partition
  pcm_observation_evidence.rx_state_observation is used by analyze_control.py
  for manifests declaring pcm_rx_state_audit or logs carrying RX_STATE_REJECT.
  It requires one task record, mutually exclusive primary-reason totals and
  agreement with RX_PUBLIC. No record from old firmware means not observed.
  Gate order: backend fault, radio loss, STOPPING, READY without accepted START,
  other inactive states. STOPPING does not authorize reopening reception.
  Python3 stdlib; input UART/build metadata, output separate JSON observation.
  Run: python3 tools/ws63_audio/analyze_control.py RUN --output NEW_JSON
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_observation_evidence test_control
  No device I/O. build_audio.py checks the linked report and records the version
  flag; control_campaign.py copies it per board and DOES reset/capture devices.
  Multi-channel delivery ratios remain available on quality failures when their
  counter deltas are present; this never changes the failing quality verdict.
  See configured-session-channel.txt and host-stack-budget.txt for evidence.

Two-channel observation (not full reconfiguration acceptance)
  pcm_reconfigure_evidence.py is imported by analyze_control.py for explicit
  pcm_reconfigure_experiment manifests. It scopes actual native records by
  SERVICE_CHANNEL_SCOPE, reuses TX credit checking, verifies public generations,
  sampled callback PCM and local CYCLE_WINDOW, then compares peer wire/map and
  termination totals. Local epochs need not equal the peer's epochs.
  Dependencies: Python3 stdlib and existing sibling evidence helpers.
  Read-only input: raw UART plus expected build metadata under a campaign.
  Output: reconfiguration_observation per board and a separate pair observation.
  Run: python3 tools/ws63_audio/analyze_control.py RUN --output NEW_JSON
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_reconfigure_evidence
  No flash/reset/device access. Existing global gates and historical results
  remain unchanged; full_acceptance is false even when these observations pass.
  Complete multi-channel method/RX ownership and timed consumption remain open.
  Hardware evidence and precise limitations: configured-session-channel.txt.

Normal same-format reconfiguration fixture (experimental, default OFF)
  build_audio.py NEW --control-node NODE --service-db --service-properties
    --service-config --service-channel --pcm-session --pcm-reconfigure
    --pcm-duration-ms 3000 --parent-timeout-ms 2000 --iob-open-lead-events 20
    --startup-policy ready-gate
  Join the lines; NODE is 1 or 2. Use TMPDIR under the ignored artifacts tree as
  in the configured-session-channel.txt commands. Python3 and existing SDK/
  compiler are required. Inputs: component source/config/SDK; outputs: source
  snapshots, ELF/map, signed firmware, manifest and link audits under artifacts/.
  Build/test commands do NOT flash/reset. test_host.py NEW --sanitize adds real
  endpoint/core two-cycle models with mocked service/radio boundaries.
  Two 320B/10ms streams use normal READY CONFIGURE/passive follow on one parent;
  no20ms/5ms support, no reset between streams, no runtime app-stop support in
  this fixed fixture. --pcm-duration-ms is PER stream (default1000ms here).
  control_campaign.py resets/captures the authorized pair: matching new-mode
  builds only, at least twice the per-stream duration +15s. Fault/recovery/
  restart/20ms fixtures cannot be mixed. analyze_control.py deliberately marks
  reconfiguration evidence unsupported until the multi-channel ledger exists;
  raw capture is not acceptance. Existing baseline verdicts are preserved.
  Python checks (one line): PYTHONPATH=tools/ws63_audio python3 -m unittest
    test_pcm_profile test_control test_control_campaign
  Read-only inputs are synthetic/recorded logs; outputs are test results/JSON.
  Full scope, candidate hashes and limitations: docs/ws63_audio/configured-session-channel.txt.

Passive public follow: test_host.py NEW --sanitize covers same-parent held
RELEASE response, public RELEASE/DISCOVER, real retirement fences, cancellation
and deadlines at both ready and response submission. Models only; native radio
boundaries remain stubs. build_audio.py's PCM link audit checks coordinator ->
follow_ready -> reuse. Default endpoint does NOT enable audio_ws63_host_follow;
explicit --pcm-reconfigure enables a two-cycle candidate (not hardware-validated). Sources/SDK are inputs;
logs, snapshots and firmware go to artifacts/. These commands only build/test,
never flash/reset devices. Evidence, exact command and remaining endpoint work:
docs/ws63_audio/configured-session-channel.txt, passive follow section.

Profile-to-install integration: test_host.py NEW --sanitize runs fixed10/20ms
and a single switch build (10/20/10 on a reused native handle without reset).
All use the actual profile, wire codec, peer subset, native translation and
installer. Both roles check env/SED before scheduling; eight corruptions must be
rejected before publication. test_native_config.c reuses the existing constructor
model; parent/clock/RX binding/vendor functions remain stubs, not RF evidence.
Requires Python3, CMake, Clang and the existing SDK headers; source/headers are
inputs, source snapshot/commands/JUnit/logs/result.json are retained under
artifacts/ws63-audio/NEW. No flash, reset or device access. Scope and source/ABI
references: docs/ws63_audio/fixed-radio-profile-audit.txt, current audit section.

WS63 audio build and verification tools
======================================

Run from the repository root. New run names must not already exist. Generated
files go under artifacts/ws63-audio/<name>; no outputs belong in tools/.
Stage status, ABI notes and acceptance limits: docs/ws63_audio/.
RELEASE completion contract: firmware declares RELEASE_RESPONSE_CONTRACT with
its parent generation. service_channel_evidence.py and pcm_session_evidence.py
share strict declaration parsing and require matching deferred method epochs,
actual retirement before success, and existing termination/resource checks.
Historical unmarked logs keep their old interpretation and verdicts. This is
still a single-generation/channel analyzer, not reconfiguration acceptance.
Run PYTHONPATH=tools/ws63_audio python3 -m unittest
test_service_channel_evidence test_pcm_session_evidence (one shell line).
Dependencies: Python3. Inputs: recorded UART/profile; outputs: analyzer JSON.
Use analyze_control.py RUN --output NEW_JSON to preserve original results.
No device I/O. test_host.py also covers real SSAP deferred RELEASE and failure
ownership with a mocked radio boundary; SDK builds do not flash/reset devices.
Stack trace counting is scoped to HOST_STACK_PHASE: a RELEASE contract's
deferred=1 is not a stack sample. Tests combine both contracts and still reject
malformed, duplicate or wrong-phase stack rows. Preserve control-result.json;
write corrected replay to a new filename. 56fba734 hardware evidence and its
unchanged overall FAIL are recorded in configured-session-channel.txt.
READY configuration coordinator regression uses the same sanitized host runner:
normal peer RELEASE, actual retirement fence, CONFIGURE, new stream generation,
bounded2s/1s phases, negative responses and late completions in G/T initiators.
It retains one supported period per build. Passive coordination and endpoint
parent retention are not hardware-validated; see configured-session-channel.txt.
Inputs are C sources/SDK headers; outputs are retained host evidence under
artifacts/. No flash, reset or device access occurs in this runner.
Same-parent public reuse: test_host.py NEW --sanitize includes successful
RELEASE -> explicit DISCOVER -> CONFIGURE/OPEN/START, real service retirement
fences and stale media callbacks, in each fixed10/20ms model. It does not test
over-air rediscovery or enable same-build period switching. build_audio.py
requires linked backend_request -> session_reuse -> parent_alive checks.
Both commands use source/SDK inputs and write artifacts only; no device changes.
Evidence, candidate hash and remaining coordinator work:
docs/ws63_audio/configured-session-channel.txt (public reuse section).
test_host.py NEW --sanitize includes the real core/endpoint640B/20ms model,
wrap/content/backpressure/retirement tests and native source-phase10/20ms checks.
Default builds select320B/10ms. Only --pcm-20ms-experiment selects640B/20ms;
see the explicit candidate section below for its unvalidated boundaries.
See pcm-configuration.txt for actual build/hardware boundaries and memory costs.
Initial-parent update fixture: add --initial-parent-interval-us 20000 to the
normal service-channel PCM build command. Both initial public connection APIs
request20ms; the real session owner must update to10ms before baseline PCM.
Default remains10ms. Build only writes artifacts; serial_flash.py flashes and
control_campaign.py resets the authorized pair. Use matching node builds and
90s capture for60s PCM; initial20ms keeps the full capture even after failures.
parent_update_evidence.py is a read-only analyzer helper, requires Python3,
consumes declared build profile + UART and emits parent_update_observation in
analyze_control.py JSON. It never changes the PCM verdict. Test with
PYTHONPATH=tools/ws63_audio python3 -m unittest test_parent_update_evidence.
Details, ABI boundaries and evidence: docs/ws63_audio/parent-update-owner.txt.
Observed timestamps belong to cached native events and may precede Host poll;
the helper enforces their own freshness/deadline bounds, not poll<=observation.
Full-analyzer tests cover both roles and keep primary PCM checks unchanged.
For an older capture whose post-processing crashed, preserve its original
tools/console and use analyze_control.py RUN --output NEW_JSON; do not replace
raw logs or invent an original verdict. See parent-update-hardware.txt.
Campaign manifests also retain reset_events: host-monotonic process start/end,
exit status and both UART byte offsets. These diagnose sequential-reset overlap;
they are not timestamps of physical nRESET edges or calibrated radio clocks.
An early link failure followed by recovery must remain in the run result.
Use control_campaign.py ... --full-window --seconds 90 for a
complete observation even after normal END or FAIL. It changes only capture
duration, not device behavior, recovery policy or acceptance; original logs and
strict verdict remain. Fatal capture exceptions still terminate with evidence.
Configuration admission regression: test_host.py NEW --sanitize covers actual
service owner/session full and staged rejection/rollback, AP ordering and
reentrant policy guards. Requires CMake/Clang; outputs retained source, test
logs and result.json under artifacts/. No device access. build_audio.py also
checks the linked checked planner and backend configuration callback; this is
static integration evidence only. See fixed-radio-profile-audit.txt for the
radio subset, reproduction, hashes and hardware-unverified boundaries.
The shared ws63-pcm-gfsk1m-v1 profile adds complete-airtime/slot and unsupported
combination tests; native_start also compares its serialized output with the
independent historical baseline before translation. Firmware link checks cover
CONFIGURE/OPEN/peer profile consumers. OPEN_TIMING logs the profile identifier;
its presence is not proof of an installed or interoperable new radio mode.
commissioning.py parses both the historical OPEN_TIMING shape and the explicit
v1 marker, rejects unknown profiles, and retains every timing/count guard.
Run PYTHONPATH=tools/ws63_audio python3 -m unittest test_commissioning
 test_pcm_session_evidence (one shell line). No device I/O; use a new --output
path when replaying analyze_control.py so original campaign results stay intact.
Native radio supervision: docs/ws63_audio/radio-sync-watch.txt. Existing
test_host.py includes the watch policy and PCM/legacy native START/CANCEL
models. analyze_control.py adds radio_sync_observation from terminal RX_RADIO
records in captured UART input; output remains JSON alongside other scoped
observations. Missing records are not zero loss, and consistent records are
not RF reacquisition or formal PCM acceptance. Run its parser tests with
PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_observation_evidence.
These readers/tests require Python3; they do not flash/reset/modify devices.
The follow-up RX_RADIO_DELIVERY record accounts service loss drops and assembler
resync instances in pcm_session_evidence.py::rx_ownership_checks. Captured logs
with this record also require RX_PERIODIC_TOTAL and balance total retired epochs
against stream starts plus resyncs. Ledger agreement is not recovery success or
successful playback. Test with PYTHONPATH=tools/ws63_audio python3 -m unittest
test_pcm_session_evidence; input/output and device side effects remain as above.
Hi3322 continuous reference/review contract: docs/ws63_audio/hi3322-reference.md.
Latest lifetime/readiness model and build evidence: iob-lifetime-milestone.txt
in that directory. Its raw-RX observation never counts as application PCM.
Native indication conversion/publication model: native-negotiated-start.txt.
test_host.py now includes native_iob_start_model; no device access. The optional
audit_iob_abi.py --rom SAVED_DUMP also retains the pinned coarse clock latch ABI.

Host verification (no device access)
  python3 tools/ws63_audio/test_host.py host-example
  python3 tools/ws63_audio/test_host.py host-sanitized-example --sanitize
Needs Python 3, CMake, GCC; --sanitize uses /usr/bin/clang and ASan/UBSan.
Inputs: component source and tests. Outputs: source snapshot, compiler/test
logs, JUnit XML, result.json with source hashes and Git provenance. LeakSanitizer
is disabled for this environment's ptrace restriction. Tests exercise host
models, native ABI stubs and standard SSAP method wire/fragment/timeout cases;
passing them does not establish RF acceptance. The method engine now has a
single-owner native channel binding; service-discovery-milestone.txt records
typed discovery RF evidence. Positive audio-service dispatch remains incomplete.
The current21st group audio_service_standard_wire checks T/XS30003 capability,
group/AP, control-request and response envelopes; service-wire-milestone.txt
records scope and retained failure. Its pass does not establish native property
binding, positive configuration, ISO completion or radio PCM acceptance.

Configuration planner (host/core only; no positive native method yet)
The23rd host group audio_service_configuration_transactions checks single-step
and staged rollback, PCM/SLE recommendations, AP TLVs, truncation and explicit
320/640B admission. See docs/ws63_audio/service-config-milestone.txt for the
limited metadata/QoS policy and remaining service-owner/backend work. The
normal build includes this source; unreferenced code may be link-GC removed.
No configuration success, ISO establishment or latency is inferred from tests.

PCM close ownership regression (same host runner; no device access)
The22nd group pcm_fixture_close_ownership executes the actual PDU fixture and
periodic RX code with native TX/resource stubs. It feeds79/80 callback frames,
checks BUSY/resource/context rejection, unchanged verdict on failed close,
no generation during close, and no double TX close on RX-stop retry. It does
not model radio loss or prove all lifecycle failure paths.
New PCM builds record pcm_retirement_audit. The campaign preserves that flag;
analyze_control.py requires the explicit task-context verdict after PCM results
and before IOB/parent cleanup. A negative content verdict remains a failed run,
even when retirement order passes. test_control.py checks this distinction.
See docs/ws63_audio/pcm-close-milestone.txt for actual evidence and limits.

PCM property integration (explicit partial-service hardware candidate)
  python3 tools/ws63_audio/build_audio.py NAME --control-node 1 --iob-establish --pcm-pdu --service-db --service-properties --pcm-prefill --pcm-source-stall
Build node2 separately with --control-node 2.
--service-properties requires --service-db. It registers source/sink APs and
0606 PCM groups/capabilities/stream types, then discovers and reads eight actual
peer properties. Read authorization is serviced by a four-entry task mailbox;
only the active test connection and owned property handles are accepted. This
is not pairing/security acceptance or positive stream-configuration admission.
The pinned public ssaps_send_response wrapper drops error status; the bounded
native adapter calls audited uapi_ssaps_send_response to preserve it. Passing
the response-copy model does not prove denial/error behavior over radio.
audit_service_abi.py NAME now preserves original read/response function ABI.
Use `python3 tools/ws63_audio/audit_service_abi.py NEW --lifecycle` for queued
SSAP receive/cleanup and common FSM evidence before reconnect. Requires the
bundled RISC-V binutils and pinned Host/common archives; creates a fresh
artifacts/ws63-audio/NEW with objects, disassembly, commands and hash manifest.
Read-only with respect to SDK/devices: no flash, reset or device modification.
`--events` and `--lifecycle` are mutually exclusive. Interpretation and bounds:
docs/ws63_audio/ssap-rx-lifetime.md. Host tests use test_host.py NEW --sanitize.
test_host.py also retains the six existing SDK SSAP/errcode headers needed by
the real catalog/property lifecycle model, with hashes in result.json. Retained
CMake commands set AUDIO_SDK_HEADERS to that snapshot, so replays do not silently
read changed SDK headers. Native/SSAP operations in this model are mocked; it
does not flash, reset or prove RF recovery. See peer-cache-retirement.md.
control_campaign.py copies the property manifest flag; analyze_control.py checks
actual returned bytes, group references and cross-board handle correspondence.
test_control.py includes missing/duplicate/corrupt/ISR property counterexamples.
Build/audit/replay do not access devices. Existing serial_flash.py writes the
authorized application; control_campaign.py resets both boards and captures UART.
service-properties-milestone.txt records actual runs, hashes and remaining gaps.

Hi3322 static reference audit (read-only source; NO build/flash/reset/device access)
  python3 tools/ws63_audio/audit_hi3322_reference.py hi3322-reference-example
  python3 tools/ws63_audio/test_hi3322_reference.py hi3322-reference-tests-example
Needs Python3 and the local HS-FBB BiSheng llvm-ar/llvm-nm/llvm-objdump. Default
inputs: artifacts/hi3322-audio-reference-jv8358sr/manifest.json + extracted objects,
the four ORIGINAL libraries listed there, and ../hs-fbb/src headers. Optional
--reference, --sdk and --tool-dir select paths; reviewed archive hashes remain
pinned in the tool and require a new review to change. It does not execute shell
commands supplied in the manifest. Output: a NEW artifacts/ws63-audio/NAME with
result.json, object hashes, all replay commands, nine complete object disassemblies
and symbol tables, three raw group tables, header copies and repository provenance.
All182 retained objects must byte-match archive members; any mismatch exits1.
Optional --configuration on both audit/test entry points performs an incremental
review of saf_asm_commom.c.obj and saf_asm_server.c.obj only: verifies the pinned
SAF archive hash/member count and both object bytes, then saves full disassembly
and symbols. It does not re-extract the original178 objects or audit all four
libraries; result.review_scope records this distinction. Outputs remain under a
fresh NAME. Tests corrupt temporary manifest/object copies, never original files.
The test entry verifies a real matching audit and two negative cases (manifest
hash and retained-object corruption) using temporary copies; it never alters
the original artifacts/libraries. Outputs include per-case logs and results.
Audit PASS means pinned static identity/regeneration only, not semantic proof,
wireless acceptance, default active configuration, PCM support or latency.
Library80/40 values cannot inherit WS63's125us native unit without ABI evidence.

Firmware build (no flashing, reset or device access)
  python3 tools/ws63_audio/build_audio.py audio-example
  python3 tools/ws63_audio/build_audio.py native-rx-example --repair-probe
  python3 tools/ws63_audio/build_audio.py resource-example --repair-probe --resource-audit
Needs the installed SDK RISC-V compiler and /home/sanchuanhehe/.hs-fbb/venv.
Inputs: component, SDK, pinned libbgtp.a; repair mode also uses the preserved
iso_probe and IOB/IMB adapters. Outputs: source/config snapshot, ELF, map, signed
application, loader/app FWPKG, linked assembly, build log and SHA256 manifest.
The build shares src/output with SDK builds: do not run two SDK builds at once.
It invalidates generated application/CMake caches when changing entry points.
It never modifies the original Controller archive or original device backups.

prepare_overlay.py creates the hash-pinned Controller copy used by the builder.
make_repair_probe.py generates a diagnostic source copy; never edits r40.
provenance.py records base commit and dirty state for both test and build tools.
Full source snapshots/hashes, not the base commit alone, identify dirty builds.

The normal audio candidate still has incomplete SSAP/ISO backend integration.
The repair probe tests native RX task delivery using experimental anchors and
IB test payloads. It is not normal ISO negotiation or standard PCM acceptance.
Only <=640-byte native records are supported by this repair candidate.
--resource-audit selects r43resource and adds task-context read-only resource
snapshots to ISOSTAT after SLE is ready. Fields cover free TX buffers/TXPD,
allocated SED/event environments (not scheduled/running events), heap status/usage and native RX queue ownership. Heap and
Controller samples are separate observations, not an atomic combined snapshot.
This flag requires --repair-probe; the original r41 generated source remains
byte-identical when the option is omitted. No build command resets or flashes.
Resource clock_us is the low32bits of local TCXO microseconds, not RF time.
Retired r42resource used the radio latch while idle and triggered watchdog NMI;
do not use that image for resource campaigns. The failure evidence is retained.

Hardware regression uses existing tools/iso_probe/ entries (see its README):
  python3 tools/iso_probe/serial_flash.py SERIAL BUILD_DIR NEW_OUTPUT_DIR
  python3 tools/iso_probe/reset_pin.py SERIAL NEW_OUTPUT_DIR
  python3 tools/iso_probe/iob_pair.py RUN --firmware r41native --appnarrow
  python3 tools/iso_probe/iob_pair.py RUN --firmware r41native --appnarrow --master 23121305
  python3 tools/iso_probe/dual_baseline.py RUN --connect
Flasher writes the application at 0x230000 and resets; reset_pin pulses nRESET.
Pair/baseline tests change radio state and may reset on fault. UART mapping is
machine-specific, in versioned tools/iso_probe/devices.json. Override with
WS63_DEVICES after verifying a topology change. Only authorized
boards 23121301 and 23121305 are used. Do not interrupt a running flash/test.

Independent native RX audit (offline; no device access)
  python3 tools/ws63_audio/analyze_native_rx.py RUN
  python3 tools/ws63_audio/test_native_analyzer.py
Reuses the preserved 16B application CRC/sequence analyzer, then additionally
checks the NEW native queue's detach/release/occupancy counters and generation.
Writes native-rx-observations.json beside the raw pair logs. A missing frame
fails full-sequence acceptance even if ownership checks pass. Native counters
are cumulative since boot; the analyzer does not invent per-run counter deltas.
These checks do not prove PCM negotiation, encrypted RX or peer termination.

Resource attribution (ordinary SLE only, requires r43resource on both boards)
  python3 tools/ws63_audio/resource_campaign.py NEW_RUN --rounds 10 --settle 3
  python3 tools/ws63_audio/resource_campaign.py RELEASE_RUN --release-announcement-only
  python3 tools/ws63_audio/resource_campaign.py OBSERVE_RUN --observe-only
  python3 tools/ws63_audio/analyze_resources.py RUN
  python3 tools/ws63_audio/test_resources.py
The campaign opens the authorized UART pair exclusively, sets diagnostic node
addresses, exercises discovery then alternating ACB create/close, and captures
immediate/delayed/final idle resource counters. It does not flash or reset; on
fault, unexpected connection state or fewer than4 free TXPD before a new round,
it stops and preserves the state. Do not run alongside another board experiment.
hardware_session.py is the shared command/log collector. Raw UART, selected
mapping, source scripts, Git provenance, timeline and result.json are stored in
artifacts/ws63-audio/NEW_RUN. Campaign exit0 means operations completed, not
leak freedom. Offline audit writes deltas and separately checks stability after
the first ACB round, including final idle. First-round costs remain in the data.
Tests are host counterexamples; they never open devices. Stable counters alone
do not prove ownership, normal PCM, encrypted operation or1000-cycle endurance.

--release-announcement-only deletes the stopped diagnostic announce handle1 via
SDK AT+SLERMVADV=1, then observes delayed reclamation. It requires both ACBs
closed, does not start discovery/connections, and never resets. The AT OK only
acknowledges a request; the offline release criterion requires observed TXPD,
SED/env and heap reclamation. It does not assert full cold-baseline restoration.
--observe-only takes two ready-firmware idle snapshots10s apart without radio
state changes. The ACB stability analyzer has no acceptance criterion for this
mode; its deltas are observations only. r43resource must already be installed.

Native discovery-owner inspection (debugger, idle boards only)
  ../hs-openocd/output/openocd-linux-x64/openocd \
    -s ../hs-openocd/output/openocd-linux-x64 -f jlink.cfg \
    -c 'adapter serial 23121301; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0' \
    -f ws63.cfg -f tools/ws63_audio/native_resource_owners.tcl
Repeat for23121305. Requires local OpenOCD/libusb/J-Link. Save stdout/stderr in
artifacts/. This address-specific inspection is ONLY for the signed r43 image
SHA2566916401188233ac443ecd72cef685aec6ce2f9c36bf586a6b93603076d325772.
Check loaded firmware/build before use. Inputs: pinned ELF-derived addresses;
output: global env pointers, owned TXPD/common-buffer pointers, descriptor words.
It briefly halts/resumes the CPU (timing intrusive), never resets/flashes/frees
or modifies application memory. Do not run during any RF test or build/flash.
Read failures attempt resume before exit. Do not use it as real-time evidence.

Native SSAP bridge (formal audio build only)
  python3 tools/ws63_audio/test_host.py NEW_HOST_RUN --sanitize
  python3 tools/ws63_audio/build_audio.py NEW_BUILD
Dependencies: existing pinned WS63 toolchain/Host archive, SDK Python environment;
host tests additionally require Clang/CMake/CTest. No new Python package.
prepare_overlay.py also exposes prepare_host(): makes a separate hash-pinned
libbth_gle overlay with original sender alias and weak interposition point.
Build driver invokes it only for WS63_AUDIO, keeps snapshots/ELF/map/symbols and
checks actual receive registration + native queue call sites in final ELF.
host-link-audit.json is static evidence, never an on-air pass. No command here
opens USB/UART, flashes, resets or creates an actual SSAP channel. Archive input
is unchanged. Normal SDK/repair-probe configurations remove the Host cache hook.
The default idle entry does not bind a peer. The explicit --control-node entry
binds on the real Host task after normal SLE/SSAP setup; full audio-service
ownership remains open. See docs/ws63_audio/native-ssap-abi.txt.

The formal Host link audit also checks disconnect/global-cleanup routing and
initial-information request/response wrappers. The latter validates optional
field lengths, MTU and active task identity; it does not certify negotiation
success. These wrappers are excluded from ordinary SDK/repair-probe builds.

M0 normal control campaign (no PCM/ISO capability claim)
  python3 tools/ws63_audio/build_audio.py NODE1_BUILD --control-node 1
  python3 tools/ws63_audio/build_audio.py NODE2_BUILD --control-node 2
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/iso_probe/serial_flash.py \
    23121301 artifacts/ws63-audio/NODE1_BUILD artifacts/ws63-audio/FLASH1 --entry ws63-audio
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/iso_probe/serial_flash.py \
    23121305 artifacts/ws63-audio/NODE2_BUILD artifacts/ws63-audio/FLASH2 --entry ws63-audio
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py RUN \
    --node1-build artifacts/ws63-audio/NODE1_BUILD --node2-build artifacts/ws63-audio/NODE2_BUILD
  python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/RUN
  python3 tools/ws63_audio/test_control.py
Build only compiles/packages; explicit flash commands pulse nRESET and replace
application0x230000 using the existing authorized-pair flasher. The campaign
opens both UARTs exclusively and resets BOTH boards through J-Link. It observes
a one-shot automatic normal discovery/connect, bidirectional initial-info,
service discovery, invalid-handle method request/standard error response and
native disconnect. Node1 scans; node2 advertises. Both own a client/server role.
--client-serial 23121305 reverses the mapping, provided those node builds were
actually flashed to the matching boards.
Dependencies: pyserial in the existing venv, local OpenOCD/libusb and authorized
J-Link pair; no GT-TE equipment. Do not overlap with another UART/RF experiment.
Inputs/build hashes, source snapshot, reset commands/offsets, raw UART and
control-result.json stay in artifacts/. Build hash is expected identity backed
by flash logs, not claimed as a debugger readback. The offline analyzer checks
both formal method completion callbacks with actual DATA/error4, task context,
single boot and native owner cleanup; a firmware success flag alone is rejected.
The1000ms inter-phase pause is a controlled test pacing choice, not protocol
readiness, ISO synchronization or end-to-end latency evidence. There is no audio
service, PCM stream, encryption or full SLE-regression pass in this campaign.

Normal IOB wire/ABI audit (read-only; no device operation)
  python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI_RUN
  python3 tools/ws63_audio/test_host.py NEW_HOST_RUN --sanitize
Inputs: pinned original Controller archive and bundled RISC-V ar/nm/objdump/
objcopy; Python standard library. Output: artifacts/ws63-audio/NEW_ABI_RUN
with original object/relocation/table evidence, all46 LLCP descriptors,
required-opcode mapping, source provenance and result.json. Fails on changed
archive or contradictory baseline facts. facts_match_pinned_baseline means
the audit reproduced known gaps, NOT that ISO works; normal_iso_ready=false.
The host suite includes six-payload V2.2.0 IOB codec vectors/invalid lengths/
reserved/range/atomic-output tests. See docs/ws63_audio/iob-negotiation-milestone.txt
for exact scope, standard revision, native0x22 collision and remaining steps.

Formal native LLCP transport integration
Formal builds now use a version-selected0x22..26 table, bounded Host ingress,
actual-TXPD ACK ownership and ACB destroy/reset hooks. build_audio.py saves
llcp-link-audit.json with15 final-call-site checks; repair builds exclude these
new LLCP routes. No hardware success follows from this static audit.
The existing --control-node candidates additionally bind the real parent ACB,
log its native G/T role, and verify task-context invalidation on disconnect.
They send no ISO PDU. control_campaign.py copies llcp_binding_audit from each
build manifest; analyze_control.py requires the new binding/cleanup evidence
and opposite roles when that flag is true. Old control-r4 artifacts retain
their original scope and do not become LLCP-binding passes retroactively.
Input/output/dependencies and reset effects are unchanged from the M0 campaign
above. See docs/ws63_audio/native-llcp-abi.txt for ownership, ABI and limitations.

Live ACB time reference / startup audit
audit_iob_abi.py also saves individual IOB startup and ACB timestamp-consumer
disassemblies with manually interpreted pinned offsets in result.json. It is
read-only and does not generate a usable native configuration or start ISO.
The formal control entry now requires two advancing radio references a second
apart and rejects references after disconnect. T references come from real
native sync updates, not the predicted ready byte. Age uses local TCXO; the
projection is NOT a calibrated latency measurement or scheduler reservation.
build_audio.py records radio_reference_audit; control_campaign.py propagates
it so analyze_control.py requires this evidence only for matching new images.
Run the same documented build/flash/control_campaign commands; only the flasher
programs the application, and only the campaign pulses both nRESET pins. The
offline host/analyzer/ABI tools neither reset nor modify devices. Sources and
boundaries: docs/ws63_audio/native-startup-time-abi.txt. Original/r40 diagnostic
entry points remain unchanged for regression.

Typed IOB parameter plan (host-only validation)
The same test_host.py command now runs9 groups, including ESTABLISH parameter
normalization, role/order mapping, MIC/11bit capacity, geometry and freshness.
Its airtime callback is an explicit model, not a measured WS63 radio capacity.
The formal build emits iob-plan-link.json to distinguish linked compiler code
from installed native configuration (normal_iso_ready=false). No verified native
airtime provider is active. audit_iob_abi.py additionally extracts PHY converters,
get_time and its advertising/initiation callers, plus IOB crypto/MIC consumers.
Inputs/dependencies are unchanged: pinned archive, bundled RISC-V tools, Python,
Clang/CMake for host tests and local SDK for target build. Outputs are retained
under artifacts/ws63-audio/<run>; none of these commands flashes/resets devices.
See docs/ws63_audio/iob-parameters-milestone.txt for exact results and open gates.

Standard syncword / native helper ABI comparison
  python3 tools/ws63_audio/syncword_reference.py
The independent Python bit-list reference prints the expected digest for256
PIDs in standard GFSK/PSK formats (512 vectors), including boundary/one-hot/seeded
PRNG inputs. It does not access devices. test_host.py additionally checks the C
BCH/LFSR encoder, illegal sequences and plan rejection (10 groups total).
New --control-node builds call the pinned native helper on the same corpus and
log its digest, comparisons and task context once before normal discovery. Use
the existing explicit flash/control_campaign commands above; reset/flash effects
are unchanged. syncword_audit in each build/campaign manifest activates the
independent analyzer check; old logs do not gain this result retroactively.
The campaign retains syncword_reference.py with its analyzer. No SED programming,
normal IOB start or PCM payload success is implied by a local helper match.
See docs/ws63_audio/syncword-milestone.txt for source and on-board evidence.

Actual IOB establish/reject control transaction (still no ISO stream)
New --control-node builds also exercise one standard0x0022 ESTABLISH IND with
56-byte parameters, from the actual G to T parent ACB. T explicitly rejects with
standard0x0003/reason14 because native installation/admission is unavailable.
Both require actual TXPD ACK callbacks; G additionally requires the peer reject.
No IOB radio task or PCM data path starts. SSAP/reference/cleanup checks remain.
Use the same build/flash/control_campaign commands above; the flasher replaces
app0x230000 and the campaign resets both boards. iob_reject_audit in the manifest
activates exact56-byte independent field checks, cross-board payload matching,
actual ACK/reject/context checks and submitted=received=1 cleanup accounting.
Old manifests retain their old scope. test_control.py includes missing/wrong
ACK, reason, payload, direction and mismatched-instant counterexamples.
Optional read-only ROM audit:
  python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --rom SAVED_ROM_BIN
Input must be the original0x100000/0x4c000 backup with the pinned hash. The tool
reads the saved file only, never a live board; it saves crypto dispatcher and
flag-consumer disassemblies under artifacts/ws63-audio/NEW_ABI. No keys are
extracted. See docs/ws63_audio/iob-rejection-milestone.txt for scoped results.

Native configuration installer (private M1 prerequisite)
------------------------------------------------------
  python3 tools/ws63_audio/build_audio.py NEW --repair-probe --resource-audit --native-config-audit
The opt-in r44config variant replaces native constructor defaults before the
first scheduler call, using explicit native ticks and standard shared GFSK PID.
It keeps diagnostic paired anchors; it is not normal ISO or PCM. Without this
flag, r41/r43 generated source stays identical. Formal builds link the installer
but do not enable a supported ISO backend. No build command flashes or resets.
Inputs: preserved r40, component, pinned Controller library; dependencies same
as build_audio.py above. Output: ignored artifacts/ws63-audio/NEW, source/ELF/map,
signed image, package, manifest and config-link-audit.json (22 linked call checks).
Host model tests are included in test_host.py (11 CTest groups total).
See docs/ws63_audio/native-config-install.txt for fields, ABI evidence, errors and
unverified standard-to-native mappings. Existing serial_flash.py flashes0x230000
and resets the selected authorized board; existing iob_pair.py --firmware r44config
--appnarrow runs radio/AT tests and may reset on failure. Capture both role mappings
and analyze_native_rx.py; a successful native constructor is not RX evidence.

Native configuration evidence (offline)
  python3 tools/ws63_audio/analyze_native_config.py RUN
  python3 tools/ws63_audio/test_native_config_analyzer.py
Reads artifacts/ws63-iso/RUN raw UART and pair metadata, recomputes existing
application/RX checks, derives the expected r44 syncword independently, and writes
native-config-observations.json plus analyzer snapshot. No hardware access.
Constructor/cleanup, callback ownership and complete sequence verdicts are separate;
any missing frame keeps overall pass=false. Release/flash manifests establish the
binary hash; the log marker alone does not. Python3 standard library only.

Post-IOB ordinary SLE short regression on resource-enabled r44:
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/resource_campaign.py NEW --firmware r44config --rounds 2 --settle 3
The default remains r43resource. --firmware accepts only these two known resource
variants. Same dependencies/outputs and radio side effects as the resource campaign
above; no flash/reset. Two alternating ACB rounds are not full SLE regression.

Standard timing and GFSK airtime
------------------------------
Included in test_host.py (12 groups) and formal SDK component. No hardware access
from tests/build. See docs/ws63_audio/iob-timing-budget.txt for primary clauses,
offset-versus-frame correction, complete PHY byte contract, vectors and limits.
The standard calculator does not claim the native PHY/header mapping is verified.

Opt-in native timing profile (r45timing)
  python3 tools/ws63_audio/build_audio.py NEW --repair-probe --resource-audit --native-config-audit --native-timing-profile offset23
Uses native group80/event46/first23/reservation46/count1; payload remains16B
and anchors remain diagnostic. Build does not flash/reset. Requires the native
config audit flag. Default baseline still generates unchanged r41/r43/r44 source.
Input/dependencies/output/firmware side effects are the same as above; manifests
record native_timing_profile and generated C prints explicit TIMING parameters.
  python3 tools/ws63_audio/analyze_native_config.py RUN --baseline R44_RUN
For r45, requires an r44 baseline with the same G receiver and zero-fine anchor.
Computes local RX phase and differential shift; never subtracts remote clocks or
reports calibrated one-way latency. Writes timing checks into the existing JSON;
no baseline or wrong profile/phase prevents overall pass. Three analyzer unittest
groups cover timing counterexamples. See docs/ws63_audio/native-timing-milestone.txt.

Live parent ACB prerequisite (read-only tests/build)
--------------------------------------------------
  python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
  python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI
  python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node 1
Existing drivers/dependencies above; no additional one-off tool. Host tests cover
the pinned snapshot adapter using fake native objects/MMIO; the ABI audit now
retains LM identity/map and event scheduling consumers. SDK final-ELF checks
include native map conversion and parent revalidation. Inputs: tracked component,
pinned libraries and SDK; outputs: ignored artifacts/ws63-audio/NEW_* with source,
commands/logs/results and build hashes. None flashes, resets or accesses devices.
These commands alone cannot prove parent/IOB coexistence, actual ISO establishment,
termination or PCM. See docs/ws63_audio/live-parent-context.txt and execution-plan.txt.

Live-parent control campaign
  python3 tools/ws63_audio/build_audio.py NEW_NODE1 --control-node 1
  python3 tools/ws63_audio/build_audio.py NEW_NODE2 --control-node 2
After explicit application flashing with the existing serial_flash.py driver:
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build artifacts/ws63-audio/NEW_NODE1 --node2-build artifacts/ws63-audio/NEW_NODE2 --seconds 60
Swap the installed node images and add --client-serial 23121305 for reversed
physical roles. The campaign resets both authorized boards and runs normal SLE,
SSAP and an IOB rejection transaction; it does not flash or establish ISO.
It saves raw UART/reset logs, expected image hashes, driver snapshots and result
JSON. Build manifests enable parent_context_audit, so old evidence keeps its scope.
analyze_control.py independently selects the native map bits, checks two fresh
references and peer identity, and requires old-plan STALE iff captured configuration
changed. Dynamic maps are allowed; silently ignoring stale configuration is not.
Both snapshots must be valid currently; disconnect must retire the old context.
  python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/NEW_RUN
  python3 tools/ws63_audio/test_control.py
Offline analysis/tests have no device effects. Three test groups include changed
maps/fields, false success/staleness, wrong peer/generation/handle, malformed,
duplicate/missing records and absent retirement. See parent-control-milestone.txt.

Normal IOB lifecycle campaign (empty frames, opt-in)
--------------------------------------------------
  python3 tools/ws63_audio/build_audio.py NODE1 --control-node 1 --iob-establish
  python3 tools/ws63_audio/build_audio.py NODE2 --control-node 2 --iob-establish
Flash the two saved builds with the serial_flash.py commands above, then:
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py RUN --node1-build artifacts/ws63-audio/NODE1 --node2-build artifacts/ws63-audio/NODE2 --client-serial 23121305 --seconds 60
  python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/RUN
  python3 tools/ws63_audio/test_control.py
Dependencies: SDK toolchain/build prerequisites; Python3; hardware Session
requires the existing hs-fbb venv/serial package and local OpenOCD. Builds write
ELF/map/signed binary/package, source/config/tool snapshots and hash manifests
under artifacts/ws63-audio/. They do not flash or reset. The separate flasher
writes the application partition and resets; control_campaign resets only the
authorized23121301/23121305, opens their UARTs exclusively and stores raw logs.
Offline analysis/test_control have no device effects. A name must be new.

The opt-in app starts T only after normal0x22 receive and G only after actual
TX ACK. The candidate uses the live parent reference and map, standard56B IND,
320B SDU/327B PDU parameters,10ms group and a2.5ms parent-relative phase.
NO PCM SDU is submitted: the radio exchanges native empty frames. After a valid
observation, G requests asynchronous native termination; both retain bindings
until native event/LM teardown and real termination ownership release. Parent
ACB remains alive through this check, then the ordinary control path closes it.
This is a one-shot engineering campaign, not a production audio service/API.

lifecycle_evidence.py checks publication, descriptor status, G actual ACK/T RX,
peer termination, native teardown/SED0, task context, ordering and zero owned
queue use. analyze_control independently packs the standard candidate and
compares both peers' payload/map. test_control includes malformed/missing/
duplicate/retained/late/incorrect-role evidence; audit flags cannot silently
downgrade a lifecycle log to control-only. Existing no--iob-establish control
entry continues its standard rejection test. tools/iso_probe stays a separate
diagnostic baseline.

Limits: no PCM content/rate/deadline, production admission/rejection/cancel/
repeated-start state machine, dynamic parent-map application while running,
parent-disconnect cascade, stop-loss/timeout hardware cases, encryption, long
resource trends or full SLE regression are established by this campaign.
See docs/ws63_audio/normal-lifecycle-milestone.txt for actual measured scope.

Parent-disconnect cascade campaign
----------------------------------
Add --iob-parent-loss to BOTH --control-node N --iob-establish builds.
Flash the matching images and use the same control_campaign.py command.
The command resets/captures the authorized pair; the opt-in firmware then
disconnects the parent via the normal SLE API after valid IOB empty frames.
Native parent retirement queues a task-context local child stop. The formal
FSM accepts local stop in WAIT_ACK, cancels its timer, and leaves destruction
to native scheduler completion; repeated local stop in WAIT_STOP is a no-op.
The repair/iso_probe table remains original.

Independent checks require parent fault before child cleanup, SED0/unbind,
zero IOB peer-terminate/ACK counts and exactly one local cascade per board.
This is a controlled parent disconnect, not a remote hard-reset, dropped-ACK
or encrypted PCM test. Counterexamples are in test_control.py; native task
ownership/allocation/retry tests and the FSM model run through test_host.py.
audit_iob_abi.py retains and verifies the original state/event tables and
native stop actions, alongside the map-instant consumers still under study.
Inputs/outputs/dependencies and flashing/reset effects otherwise match the
normal IOB campaign above. See parent-loss-milestone.txt for measured results.

Event time and map ABI prerequisite
----------------------------------
test_host.py includes local->G time arithmetic and IRQ-safe parent-event-time
model tests (14 groups total). audit_iob_abi.py now extracts the map preinstall,
effective callback, TX refresh, ACK/late-T and IOB event-time consumers; offsets
are manually interpreted and hash-pinned, not a runtime map-switch proof.
Commands, inputs, evidence and boundaries: docs/ws63_audio/event-time-map-abi.txt.
Same existing CMake/Clang/GCC/RISC-V-toolchain dependencies. Outputs go only to
new artifacts/ws63-audio directories; these tools neither flash nor reset.

Native map transaction observation
---------------------------------
Formal builds include pinned map producer hooks; repair probes retain originals.
test_host.py now runs15 groups, including silent native allocation failure,
TX instant refresh, ACK and accepted late-T models. Dependencies are unchanged.
audit_iob_abi.py also pins the Host archive and extracts HCI/classification
consumers for the next controlled-trigger boundary.

build_audio.py --control-node N --require-map-transaction makes the campaign
require a completed actual native map transaction. It does NOT cause an update.
The default ordinary control regression retains its former acceptance scope.
map_evidence.py is shared by analyze_control.py and test_control.py; it compares
native records, committed parent maps and both peers' effective instants. It
never treats transaction observations as child SED updates or PCM reception.
Campaign snapshots include this dependency for independent offline replay.

Same commands/inputs/outputs as the control campaign above. Builds/tests/audits/
offline analysis do not touch devices; control_campaign resets the authorized
pair and captures UART, serial_flash writes firmware. The first map campaign
failed because no map changed; do not replace it with a weaker success flag.
Detailed hashes, exact role mapping and next boundary:
docs/ws63_audio/map-producer-milestone.txt.

Normal Host classification trigger
----------------------------------
build_audio.py NEW --control-node N --iob-establish --map-update enables one
normal Host0x0409 classification request on G, before IOB startup. The pinned
Host queue owns command/payload, credit, timer and release; only its actual
completion is collected. No debugger map writes or synthesized completion.
This option implies map-transaction acceptance; --require-map-transaction alone
still only requires evidence and does not trigger an update.

Run test_host.py NEW --sanitize (16 model groups), test_control.py (6 evidence
groups), build both nodes sequentially, flash via tools/iso_probe/serial_flash.py,
then control_campaign.py NEW --node1-build BUILD1 --node2-build BUILD2
--client-serial 23121301 --seconds 60; exchange images and use23121305 to swap
roles. Use each script --help for positional arguments. Dependencies and output
layout are unchanged. Builds/tests/offline analysis do not modify boards.
serial_flash writes the selected authorized application image and resets;
control_campaign pulses nRESET on BOTH authorized boards and captures UART.
Classification affects the entire local Controller, so this test is for the
isolated two-board setup, not an unrelated live connection.

The analyzer requires actual Host completion, requested channel exclusions, native
transaction approval/effective time, peer agreement and existing lifecycle
checks. This test does not update an already-running IOB map or deliver PCM.
See docs/ws63_audio/map-trigger-milestone.txt for exact evidence and limitations.

Offline replay can use analyze_control.py RUN --output NEW_RESULT.json to
preserve the original verdict. A classification map is further filtered by the
native air-use/scan logic; the strict test checks exclusions and peer agreement,
not equality to the Host hint. Minimum-count compensation remains untested.

Running IOB map and first-acquisition transition
-----------------------------------------------
build_audio.py NEW --control-node N --iob-establish --live-map-update performs
one normal Host classification WHILE the child IOB is alive. It excludes
--map-update (before-start experiment) and --iob-parent-loss. Build node1 and
node2 sequentially, flash with serial_flash, then use control_campaign as
above. Swap installed node images and --client-serial for the other mapping.
Dependencies/output conventions remain unchanged; only flashing/reset tools
modify boards. Classification affects the local Controller.

map_evidence.py requires the actual installed revision (not a newer pending
transaction), G completion/ACK, peer map/instant agreement, fresh event time,
continued error-checked RX, native release, and bounded startup timing evidence.
Exactly8 startup records verify deferred80us window activation and modulo30
hopping-clock continuity. ISR records bounded metadata; task code prints it.
It is an EMPTY-frame acquisition/map test, not a PCM application callback,
deadline/throughput/latency test, continuous drift or resynchronization proof.

test_host.py NEW --sanitize:17 model groups. test_control.py:8 evidence groups.
audit_iob_abi.py NEW preserves native first-RX, scheduler future-instant and ACB
clock-offset consumers. Build audit verifies the real scheduler trampoline.
Original failed campaigns and intermediate candidates remain in artifacts.
Use analyze_control.py RUN --output NEW_RESULT.json for a separate replay
verdict. Exact hashes, failure causes and next required work are recorded in
docs/ws63_audio/live-map-milestone.txt.

Bounded native periodic PCM PDU exercise
----------------------------------------
build_audio.py NEW --control-node N --iob-establish --pcm-pdu reserves two
native TXPD/EM buffers and sends80 raw320B LE16 mono PCM ramp PDUs per direction
at nominal10ms intervals. Build N=1 and N=2 sequentially. It excludes map-update,
live-map-update and parent-loss options to keep this initial boundary explicit.
Use serial_flash.py SERIAL BUILD OUT --entry ws63-audio --baud 921600, then
control_campaign.py NEW --node1-build BUILD1 --node2-build BUILD2
--client-serial 23121301 --seconds 60. Swap installed images and select23121305
for the other physical mapping. Flashing writes the authorized app partition;
the campaign resets BOTH authorized boards and captures UART. No other J-Link
is selected. Existing hardware dependencies described above apply.

Outputs retain sources, ELF/map/firmware/hashes, raw UART, actual TX/receive/pool
counts, task-callback content digest and strict result.json/control-result.json.
No raw PCM is printed per frame. lifecycle_evidence.py independently constructs
the peer ramp and verifies the callback FNV1a digest, counts, context, sequence
errors, submission span and pool restoration. Native flush/release is not ACK.
The reported span measures task submissions, not calibrated RF latency.
Older r1/r2 campaigns lack the digest and retain their original scoped verdicts;
the new analyzer deliberately does not upgrade them to the new digest criterion.

test_host.py NEW --sanitize now runs18 groups, including native fixed-pool
ownership/failure/reuse; test_control.py runs9 negative-evidence groups. Neither
accesses devices. audit_iob_abi.py NEW --rom SAVED_DUMP retains pinned original
TX consumer functions and ROM allocation/release evidence. Final ELF audits
verify the overridden real programming/free call sites and unbind guard.
Use analyze_control.py RUN --output NEW_RESULT.json for independent replay.
Read docs/ws63_audio/native-tx-milestone.txt for failure evidence and limits.
This is not complete PCM service/Host ISO DLI/security/latency/full SLE acceptance;
the public backend remains capability-gated until those contracts are integrated.

Periodic air SDU callback and metadata audit
-------------------------------------------
The same --iob-establish --pcm-pdu build now sets periodic_sdu_audit in its
manifest. No new hardware command or private payload header is introduced.
Use the build/flash/campaign commands immediately above, with fresh output
names; reset/flash effects and dependencies are unchanged. Campaigns retain
raw UART, per-board callback statistics,16 bounded metadata samples per board,
paired air-counter digests, firmware manifests and independent replay inputs.

The task-owned periodic assembler uses verified native base+air SN, not PCM
oracle bytes, to form SDUs and audio_rx_info.sequence. lifecycle_evidence.py
checks both directions against peer TX counters, validates bounded samples,
counts only typed SDU callbacks, requires empty assembly/TX pools, and checks
content digests independently. A successful80-frame run remains a short native
boundary test; public service admission, DLI and calibrated playout are open.
Old PCM runs without periodic_sdu_audit retain their previous limited scope.

test_host.py NEW --sanitize:19 model groups (including640B fragment ownership,
timeout, replay, overflow and callback reentry). test_control.py:10 evidence
groups, including counter/metadata corruption and mismatched peer rejection.
These tests and analyze_control.py RUN --output NEW_RESULT.json do not access
hardware. audit_iob_abi.py records actual native event/base consumers; final ELF
audits now include63 LLCP/TX/RX conditions.640B RF is not claimed from models.
See docs/ws63_audio/periodic-sdu-milestone.txt for exact source, raw evidence,
firmware hashes, reproduction and unverified boundaries.

Native typed service registration ABI audit
--------------------------------------------
python3 tools/ws63_audio/audit_service_abi.py NEW_ABI
Reads only the pinned Host archive using the bundled RISC-V nm/ar/objdump;
requires Python3 and the SDK toolchain. Preserves original builder, registered
item, UUID and cleanup functions, relocations, source revision and hashes in
artifacts/ws63-audio/NEW_ABI. Does not access, flash or reset devices.

prepare_overlay.py now also aliases/weaken cs_reg_character in the isolated
Host overlay. It never changes the vendor library. build_audio.py checks all
three final tree/adapter/original call relationships (now21 Host checks including discovery encoding).
test_host.py NEW --sanitize runs20 model groups including typed registration,
permission/data restrictions, native allocation failure, stale handles and
native-delete-before-forget. No remote service discovery is claimed by models
or ELF checks. Production service admission remains open; see
 docs/ws63_audio/service-db-milestone.txt for the exact next integration gate.

Typed remote discovery fixture (not a complete PCM service)
-----------------------------------------------------------
Build sequentially (shared SDK output):
  python3 tools/ws63_audio/build_audio.py NODE1 --control-node 1 --iob-establish --pcm-pdu --service-db
  python3 tools/ws63_audio/build_audio.py NODE2 --control-node 2 --iob-establish --pcm-pdu --service-db
--service-db requires a control node. It registers0605's1017/1018 native method/
event items, discovers both remotely before the absent-handle method test and
existing short periodic PCM exercise. No positive audio configuration or event
subscription/delivery is implemented. Incomplete fixture is explicitly opt-in.

Dependencies: Python3, bundled SDK toolchain/build prerequisites; hardware tools
also need the existing hs-fbb Python environment, pyserial, pinned OpenOCD and
access to the authorized J-Links/UARTs. Builds/audits/tests do not touch devices.
Images, ELF/map, exact source/tool snapshots and hashes go to artifacts/ws63-audio.
Install each matching node image using the existing tools/iso_probe/serial_flash.py
SN BUILD OUTPUT --entry ws63-audio --baud 921600 (WRITES app0x230000 and RESETS).
Wait for each flasher to exit; do not flash/reset concurrently on one device.
Then run (RESETS both authorized boards; no flash):
  python3 tools/ws63_audio/control_campaign.py RUN --node1-build artifacts/ws63-audio/NODE1 --node2-build artifacts/ws63-audio/NODE2 --client-serial 23121301 --seconds 60
Swap installed node images and use --client-serial 23121305 for the reverse role
mapping. Preserve each run directory.
Offline independent replay (no device effects):
  python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/RUN --output artifacts/ws63-audio/RUN/independent-replay.json
  python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
  python3 tools/ws63_audio/test_control.py
20 host model groups and11 evidence groups cover typed discovery, timeout,
queue ownership, independent wire vectors and counterexamples. The analyzer
requires actual native/remote handle agreement, canonical standard UUID and
captured standard primary response with method+event mask12, not merely logs
claiming success. Each test fixture captures at most4 primary request/reply PDUs
(up to80B), outside ISR; no PCM is printed. Normal builds have no capture hook.

prepare_overlay.py also aliases/globalizes/weakens the pinned private encoder
in its copied Host object; the original writer owns buffer/ranges/UUID encoding.
Only explicit live claimed services have their member mask repaired from actual
registered categories. Other services keep original behavior. audit_service_abi.py
preserves original discovery/UUID functions; final linked call sites are checked.
The new bounded type4/5 engine supports at most8 standard zero-operation,
descriptor-free members, one complete response fitting negotiated MTU. Custom
UUIDs, descriptor-bearing/multi-part discovery and full standard services are
not claimed. See docs/ws63_audio/service-discovery-milestone.txt for failures,
actual RF outcomes and open integration requirements.

Local TX timing and prebuffer comparison
-----------------------------------------
--pcm-pdu builds now retain8 bounded submit/program/native-return TCXO samples
per board. analyze_control.py decodes them and joins the actual native counter
samples; intervals are LOCAL queue/descriptor timings, never RF transmission
or cross-board/end-to-end latency. Counter discontinuities stay failures.

Optional source controls (both require --pcm-pdu):
 --pcm-prefill: first native payload eligible20ms after source epoch; source
 samples keep their10ms cadence and40ms local programming deadline. At most2
 due frames are attempted per Host poll; NO_CREDIT retries without consuming
 the sample or changing its generation time. No future PCM generation.
 --pcm-source-stall: test-only suppression of source submissions during the
 epoch+20ms..30ms window, after the first two samples; no Host sleep, radio
 reset, debugger parameter write or change to standard protocol bytes.
The analyzer requires the injection log when requested. A flag without evidence
is a failed test. Keep the no-prefill build as the queue-pressure comparison.

Example sequential builds (no device changes):
 python3 tools/ws63_audio/build_audio.py NODE1 --control-node 1 --iob-establish --pcm-pdu --service-db --pcm-prefill --pcm-source-stall
 python3 tools/ws63_audio/build_audio.py NODE2 --control-node 2 --iob-establish --pcm-pdu --service-db --pcm-prefill --pcm-source-stall
Omit --pcm-prefill for the unbuffered control, and --pcm-source-stall for normal
source operation. Flash/reset/capture/replay use the commands above; only the
explicit flasher and hardware campaign modify devices. Firmware/manifests and
raw logs remain in fresh ignored artifacts/ws63-audio directories.

ws63_native_tx_start_at is a task-only, one-shot local eligibility gate before
any submit, bounded to100ms future time. It does not move negotiated anchors.
Native allocation/completion/close ownership remains unchanged. At most two
TXPD/EM buffers are reserved; a programmed descriptor cannot be force-freed.
The new source logic is not a complete public service/backend integration,
a clock-calibrated sink, proof of99.9% RF delivery or full jitter tolerance.
20 host groups include eligibility/expiry/context/credit/stop/reopen behavior;
13 offline evidence groups include timing, early/future submission and missing
injection counterexamples. Historical pass/fail runs retain their original
scope. See docs/ws63_audio/tx-prefill-milestone.txt for actual outcomes.

Prior Hi3322 record freshness (no extraction, disassembly, build or device access)
  python3 tools/ws63_audio/audit_hi3322_reference.py NAME --check-record artifacts/ws63-audio/hi3322-reference-committed-r1/result.json
  python3 tools/ws63_audio/test_hi3322_reference.py TESTNAME --check-record artifacts/ws63-audio/hi3322-reference-committed-r1/result.json
Needs Python3 and all files referenced by that trusted prior audit; compiler tools
are only hashed, never executed. Also accepts a prior --configuration result.
Checks pinned archives, retained objects, recorded inputs and generated evidence;
outputs NEW artifacts/ws63-audio/NAME/result.json with prior-record hash, current
repository provenance, checked hashes and failures. Exit 1 on missing/changed
files or rejected record. Mutually exclusive with --configuration. This verifies
unchanged evidence, not authenticity of an arbitrary JSON or semantic/hardware
acceptance. Changed libraries/ABI require a new full review, not edited old hashes.
Tests cover matching evidence and six corrupt/missing/failed-record cases using
temporary copies. Existing original files and records are never modified.

Pre-channel PCM configuration owner (partial service; not ISO admission)
-----------------------------------------------------------------------
--service-config requires --service-properties and --service-db. It exposes
actual per-AP configuration on the existing Host SSAP owner, with partial
0614 media-source identity discovery, and runs11 standard method transactions
plus10 AP reads per board. OPEN/START/STOP remain explicit rejections; the
subsequent short PCM exercise is a separate fixture, not a configured stream.
Build each node sequentially with:
 python3 tools/ws63_audio/build_audio.py NODE1 --control-node 1 --iob-establish --pcm-pdu --service-db --service-properties --service-config --pcm-prefill --pcm-source-stall
Use --control-node 2 for NODE2. Existing serial_flash/control_campaign commands
above install the application partition and reset the authorized pair; builds,
host tests and replay do not touch devices. Fixed source-stall/prefill settings
retain the earlier diagnostic comparison, not a new buffering policy.
 python3 tools/ws63_audio/test_host.py HOST_RUN --sanitize
 python3 tools/ws63_audio/test_service_config_evidence.py
 python3 tools/ws63_audio/test_control.py
25 C host groups,4 configuration evidence groups and15 earlier evidence groups.
The Python independent checker requires actual per-AP bytes, serving, handle
correlation, task context, cleanup and cross-board matching. All evidence and
firmware remain in artifacts/ws63-audio; see docs/ws63_audio/service-owner-milestone.txt.
Dependencies and device effects match the preceding documented commands.

Bounded PCM callback and resource observations
---------------------------------------------
Current --pcm-pdu builds also emit PCM_CALLBACK_SET and four PCM_TX_POOL records
at retirement. The80-bit set comes only from content-validated task callbacks;
bit0 means diagnostic ramp frame1, bit79 frame80. It is sideband test evidence,
not a private PCM header, sequence source for reassembly or proof of RF failure.
No per-frame logging, allocation or radio-domain clock latch is added.
Pool stages0/1 are before/after local TX open; stages2/3 are before/after its
successful close, preserving snapshots across busy/retry and borrowed RX.
Each snapshot reads RAM pool totals and this TX path's actual reserved pointers
under one bounded IRQ guard. Global-plus-local changes remain unattributed:
these records do not identify ACB ownership and never relax the existing
whole-pool or content acceptance criteria.
 python3 tools/ws63_audio/test_pcm_observation_evidence.py
 python3 tools/ws63_audio/test_host.py HOST_RUN --sanitize
The build/campaign manifest requires the new records for new candidates, while
historical fixtures keep their original requirements. analyze_control.py saves
missing frame indices, reservations and residual totals; all normal commands,
input/output paths, dependencies and flash/reset effects are as documented above.

SSAP event notification foundation and ABI evidence
---------------------------------------------------
 python3 tools/ws63_audio/audit_service_abi.py NEW_EVENT_ABI --events
 python3 tools/ws63_audio/test_host.py NEW_EVENT_HOST --sanitize
The audit reuses the pinned Host archive/toolchain extractor, selects10 native
notification/indication functions, and retains objects, symbols, disassembly,
driver, extraction commands and hashes in a fresh artifacts/ws63-audio directory.
Default selection remains the existing property-builder audit. Dependencies:
Python3, pinned local RISC-V binutils/libbth_gle.a; tests also need CMake/Clang.
Inputs are local archive/source; outputs are static ABI and26 host test groups,
including table77 event-NTF vectors, queue/fragment/close and native routing.
These commands do not flash, reset or access devices. Existing build_audio.py
commands compile the new opt-in API but the audio service does not call it yet.
Do not label this as RF event delivery or ISO lifecycle completion. Event IND
requires shared native indication/ACK flow control; currently not implemented.
See docs/ws63_audio/service-event-notification-milestone.txt for evidence paths.

Standard1018 server-initiated release on two boards
--------------------------------------------------
New --service-config builds enable the event API through the actual local and
discovered1018 handles. They retain the earlier method release at step5, and
replace step10's method release with one server-initiated event per endpoint.
Current sequence:10 method transactions,10 AP readbacks,1 sent/received event.
The explicit commissioning harness waits for actual configured AP reads before
requesting local release; this test barrier is not required by the protocol.
Queue-full does not clear configuration. Task callback updates peer AP state;
ordinary native property reads independently confirm released configuration.
 python3 tools/ws63_audio/test_service_event_evidence.py
 python3 tools/ws63_audio/test_service_config_evidence.py
 python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
Build/flash/control_campaign commands above remain valid. Build manifests add
service_event_audit; old artifacts retain the11-method baseline and cannot be
silently reinterpreted as event runs. service_event_evidence.py checks canonical
event-bit NTF wire bytes, actual/discovered handles, task-context records,
cross-board TX/RX and read-after-event order. Campaign snapshots retain it.
The Python commands are synthetic, device-free tests. serial_flash writes the
authorized app partition and resets its chosen board; control_campaign resets
the authorized pair and captures UART. Build/replay do not touch hardware.
This is pre-channel release, not termination of an active configured PCM stream.
For actual results, hashes and open gates see service-event-hardware.txt in docs/ws63_audio.

Explicit native association owner
----------------------------------
Current --iob-establish builds use ws63_native_channel for native construction,
valid-frame acquisition, explicit stop and drained unbind. channel_owner_audit
requires OPEN-accepted/READY/CLOSED records in order, alongside the existing
LLCP, observation, data, ownership and cleanup checks. Old builds keep their
old manifest contract; marker-only success is not sufficient.
 python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
 python3 tools/ws63_audio/test_control.py
Inputs remain pinned native boundaries and component source.27 C groups include
copied requests, operation epochs, duplicate close, allocator backpressure,
native retained faults, acquisition/stop timeouts, delayed data retirement,
late cleanup preserving failure, parent cascade and async callback close.
The16 control evidence groups include owner-marker counterexamples. These host
commands do not access devices. Existing build/flash/campaign commands and
effects remain unchanged. The commissioning fixture still owns its automatic
short-test timer; the reusable native owner contains only failure deadlines.
This does not yet connect a positive SSAP OPEN to its negotiated configuration.
See docs/ws63_audio/native-channel-owner.txt for exact evidence and limits.

Release-method wire correction (2026-11-01)
-----------------------------------------
T/XS30003 table16 method RELEASE uses AP/indication pairs; table23 release
events use AP-only entries. Current service_config_evidence.py requires the
former. Older saved analyzers incorrectly accepted method05020102: preserve
their raw outputs as historical implementation observations, not conformance.
See docs/ws63_audio/release-indication.txt for pinned standards and reassessment.
python3 tools/ws63_audio/test_service_config_evidence.py
python3 tools/ws63_audio/test_service_event_evidence.py
These Python3 tests use synthetic transcripts, print unittest results and have
no device effects. analyze_control.py RUN --output NEW_JSON independently reads
retained UART/campaign metadata; it never flashes/resets. Write reassessment to
a new path, not over a historical result. Firmware build/flash/campaign commands
and effects are documented in the preceding sections.

Startup event maps (2026-11-01)
-----------------------------
The existing first8 event snapshots now include projected G time, map version/
effective instant and SED readback before/after the original native callback.
They are printed by the Host task after retirement. map_evidence.py reuses the
map evidence module; test_control.py covers malformed traces and30bit wrap.
 python3 tools/ws63_audio/test_control.py
 python3 tools/ws63_audio/analyze_control.py RUN --output NEW_JSON
Python3 inputs are synthetic records or saved UART/campaign metadata; outputs
are unittest results or an independent JSON verdict. Neither command touches
devices. New builds set event_map_audit, and missing evidence fails. Existing
construction-map equality remains required. Only the first8 groups are sampled,
not the whole stream; see docs/ws63_audio/startup-event-maps.txt for boundaries.

Configured channel work ownership (2026-11-01)
--------------------------------------------
 python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
The28th C test group exercises service OPEN/RELEASE admission and copied work
ownership, deferred completion/retirement, epochs, late failure, and cleanup
bypass prevention. Uses CMake/Clang/ASan/UBSan through test_host.py; inputs are
component source and native/backend stubs, outputs retained build/log/JUnit and
source hashes. No device effects. No production dummy backend is installed:
on-air OPEN stays rejected until the real native consumer exists. See
service-channel-work.txt in docs/ws63_audio for the exact unfinished bridge.

Native configured-channel consumer (2026-11-01)
---------------------------------------------
 python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
The29th C group tests the actual service owner/consumer with native device stubs,
including ACK-gated open, real rejection-call scheduling, bounded queue/stop
deadlines and retained failure resources. Same CMake/Clang/sanitizer dependencies,
retained source/build/log/JUnit output and no device effects as above. A normal
build compiles this source but the application does not install it yet; no new
hardware/PCM capability follows. See docs/ws63_audio/service-channel-consumer.txt
for supported profile, lifecycle responsibilities and pending session integration.

Configured service/native channel entry (2026-11-01)
--------------------------------------------------
The current positive OPEN/RELEASE path is documented in
 docs/ws63_audio/configured-session-channel.txt
Earlier dated descriptions of always-rejected OPEN describe retained historical
modes. This new mode uses one actual service/native owner; it does not enable
START/PCM or assert full M1/M2 acceptance.

Build each node sequentially (Python3, existing pinned SDK/toolchain; no devices):
 TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW_NODE1 --control-node 1 --service-db --service-properties --service-config --service-channel
Repeat for --control-node 2 with another output name. This excludes the old
--iob-establish/PCM fixture. Outputs include source, ELF/map/signed image and
service-channel-link-audit.json checking actual application-to-consumer calls.
Use the existing authorized serial_flash.py command above to install matching
node images; it writes only the application and pulses the selected nRESET.

After installation (pyserial venv/OpenOCD/USB access; resets both301/305, no flash):
 /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build artifacts/ws63-audio/NEW_NODE1 --node2-build artifacts/ws63-audio/NEW_NODE2 --seconds 60
With node1 on305, add --client-serial 23121305. Node1 alone initiates CONFIGURE,
OPEN and peer RELEASE; the1s hold is a test-driver timer. Raw UART/reset/build
identity and strict verdicts are retained, never treated as PCM samples.

Offline checks (Python3 only, no device effects):
 python3 tools/ws63_audio/test_service_channel_evidence.py
 python3 tools/ws63_audio/test_control.py
 python3 tools/ws63_audio/analyze_control.py RUN --output RUN/independent-replay.json
service_channel_evidence.py reuses independent standard vectors, requires real
served requests/responses, valid native RX, actual termination/ACK, retained
resource retirement, cross-board wire and constructor-map equality. The explicit
configured mode checks10 discovery property reads; old pre-channel mode still
requires its additional10 AP readbacks. No checks are disabled in the old mode.
First forward raw FAIL from this mode-selection bug remains preserved alongside
independent reassessment and verifier sources. No GT-TE/security/PCM claim.

Native TX retained-channel pause tests (2026-11-01)
--------------------------------------------------
The existing test_host.py command now covers pause/quiescent/resume ownership
and1000 modeled pause cycles in test_native_tx. Same dependencies and retained
outputs as above; no device effects. This is not a two-board START/STOP test.
See docs/ws63_audio/native-tx-pause.txt for standard semantics and remaining work.

Deferred SSAP method response tests (2026-11-01)
-----------------------------------------------
Existing test_host.py now covers opt-in deferred final responses in test_ssap
and test_native_ssap: bounded reservation, independent wire fragments, timeout,
backpressure, copied data and stale-token/context rejection. Inputs/dependencies
and retained source/JUnit/log outputs are unchanged; no device effects. See
docs/ws63_audio/deferred-method-response.txt for commands and unimplemented
service START/STOP integration. No third-party or hardware acceptance implied.

Service media integration (2026-11-01)
-------------------------------------
Existing test_host.py now tests the real SSAP/session/owner/consumer/assembler
chain for deferred START/STOP, copied320B callbacks, peer-ready TX, stop timeout
and restart RX barrier. Native device boundaries remain stubs: no RF claim.
Same CMake/Clang/sanitizer dependencies and retained source/log/JUnit outputs;
no device effects. Build --service-channel audit now includes defer/respond call
edges. The default boot application still does not register media callbacks.
See docs/ws63_audio/service-media-control.txt for source, exact build/evidence
paths, hardware regression scope and next public-engine integration. Existing
flash/campaign commands retain their documented application-write/reset effects.

Public session backend models (2026-11-01)
-----------------------------------------
Existing test_host.py now runs31 groups including the real public engine/WS63
platform/session coordinator against a modeled service boundary. It covers
explicit plaintext admission, copied buffers, duplex readiness, peer operations,
callback-safe stop and retained fault ownership. Same sanitizer dependencies and
source/log/JUnit outputs; no devices. See docs/ws63_audio/public-session-backend.txt
for build hashes and activation gap: the default entry still does NOT initialize
a plaintext PCM endpoint, so build success is not PCM hardware acceptance.

Explicit public PCM entry (short plaintext experiment, not accepted release)
-------------------------------------------------------------------------
build_audio.py NAME --control-node 1|2 --service-db --service-properties
 --service-config --service-channel --pcm-session
Uses the existing SDK/toolchain dependencies and archives source/tools/firmware
and ABI audits under artifacts/ws63-audio/NAME; builds only, no device writes.
The endpoint generates raw320B/10ms ramps through audio_submit and verifies
public receive/consume callbacks. Node1 stops after3 seconds; node2 follows
peer STOP. First four RX digests and bounded counters are sideband logs.
control_campaign.py resets/captures authorized devices and archives the verifier.
With pcm_session_audit, pcm_session_evidence.py requires actual standard control
transactions, public lifecycle events, native cleanup and task callback digests.
It independently regenerates peer PCM and compares both directions. This is a
short plaintext trial gate, not M5, encryption or calibrated latency acceptance.
Details/dependencies/evidence boundaries:docs/ws63_audio/public-pcm-endpoint.txt.

Public PCM evidence tools
-------------------------
Dependencies: Python3 standard library for analysis/tests; hardware_session and
control_campaign additionally require pyserial, the configured OpenOCD and the
already authorized board/UART mapping. No device access in the verifier/tests.
 python3 -m unittest discover -s tools/ws63_audio -p test_pcm_session_evidence.py
 python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/RUN --output artifacts/ws63-audio/RUN/independent-replay.json
Input: retained campaign.json and raw *.uart.bin. Output: separate JSON verdict,
per-board gates, callback counts/digests and cross-board transaction checks.
The analyzer neither flashes nor resets. control_campaign.py does reset both
boards; use serial_flash.py only with the matching authorized application images.
A partial trace remains failed; source/frame digest checks do not prove every
frame captured externally or provide a calibrated cross-device time mapping.

PCM Host stack budget
---------------------
--pcm-session pins libbt_host/libbg_common ABI and retains osdep/fsm object
disassembly in BUILD/host-stack-abi/. Only schedule_loop receives8192 bytes
(priority11 unchanged); other create_thread entries use the original function.
The short hardware verifier requires kernel HOST_STACK size/peak/overflow data
and at least1024B observed headroom. It does not claim a worst-case static bound.
Failure and retest evidence:docs/ws63_audio/host-stack-budget.txt. No new tool
entry or device action beyond the documented build/flash/reset commands.

Host stack and component SRAM audit (read-only; NO flash/reset/device access)
  python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_AUDIT
  python3 -m unittest discover -s tools/ws63_audio -p test_stack_audit.py
Requires Python3 and the bundled RISC-V readelf. Input: retained ELF/map/linked.asm,
manifest and component source. Output: new directory with hashes, ELF tables,
audit.json, archived tool. Recognizes push plus extra SP adjustment; reports
entry reservations, later adjustments, indirect calls/ROM boundaries and selected
OPEN call edges. FUNC bounds filter data; duplicate FUNC names fail path selection.
Optional compiler .su files are inventoried, not assumed available. This is NOT
whole-program peak analysis. SRAM input sections exclude padding, vendor objects,
heap/task stacks and Controller EM. See docs/ws63_audio/host-stack-budget.txt for
corrected historical undercount, measured candidate, copy ownership and limits.

Stack overlap candidate: same stack_audit.py command now follows constant-SP
branches to annotate actual call-edge reservations (including pop-before-tail),
and reports OPEN validation, proposal and construction separately. Unresolved
paths remain null. Compiler -fstack-usage is enabled only on component sources;
build_audio.py archives fresh .su reports under stack-usage. These reports do not
include callees, vendor stack or interrupt context. Six audit unit groups cover
false data/functions, split SP updates and tail/sequential call accounting.
PCM phase records are bounded task snapshots; normal completion phase coverage
is mandatory when BOOT advertises stack_phases=1. Fault/recovery RF execution must
still be recorded separately. The tool does not flash, reset or modify a device.

Controlled peer-reset observation (MODIFIES DEVICES by nRESET, NO flash)
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_FAULT --node1-build artifacts/ws63-audio/BUILD1 --node2-build artifacts/ws63-audio/BUILD2 --client-serial 23121305 --reset-server-after-stream-ms 100 --seconds 30
Requires installed corresponding public PCM images, pyserial in the existing
venv, bundled OpenOCD and access to both UART/J-Link devices. Normal initial reset
is followed by exactly one server reset after both actual public START records.
The optional delay is50..1000ms measured by host monotonic time after UART records,
not RF synchronization. Input image hashes are checked. Output includes raw UART,
reset command/offset/exit, full observation interval and strict normal verdict.
Untriggered requested injection errors; a fault does not become a PASS. Separate
raw cleanup/recovery assessment is required; see host-stack-budget.txt.
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 -m unittest discover -s tools/ws63_audio -p test_control_campaign.py
This trigger unit test does not access devices. stack_audit.py additionally compares
available .su entries with unique ELF functions, leaving duplicate symbols,
unlinked/renamed and dynamic rows explicit. Seven audit model groups now apply.

Fault-owned-pool evidence (existing analyzer; read-only replay)
  python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/FAULT_RUN --output artifacts/ws63-audio/FAULT_RUN/independent-replay.json
New PCM candidates emit three task FAULT_POOLS snapshots after public FAULTED.
For peer-reset campaigns the analyzer adds fault_pool_observation for the
surviving board, independently requiring actual injection, nonzero RX cancellation
and final public/native owned-pool retirement. It NEVER overrides normal pass.
This is not global heap/EM accounting, a strict2s bound, recovery or full PCM
acceptance. Missing older telemetry fails this narrow observation. Actual firmware,
source/ABI and reproduction limits are in docs/ws63_audio/fault-receive-ownership.txt.

Hi3322 TX / lifecycle reference extension (read-only)
  python3 tools/ws63_audio/audit_hi3322_reference.py NAME --lifecycle
  python3 tools/ws63_audio/test_hi3322_reference.py NAME-TESTS --lifecycle
Uses the same fixed archive hashes and local BiSheng llvm-ar/objdump/nm as the
reference audit. Reads the reference manifest, extracts ten selected Host/service
objects into a NEW artifacts/ws63-audio/NAME directory, and records commands plus
input/output hashes in result.json. Original reference/library files are untouched.
No build, flashing, reset or device access. A pass means extraction/provenance only;
function semantics, indirect callbacks and hardware behavior need separate review.
--check-record continues to apply to the original full/configuration audit records,
not this incremental lifecycle result format. See docs/ws63_audio/hi3322-reference.md.
Lifecycle follow-up now includes gle_manager_ui (11 objects total) and separate
.obj.relocations output for DATA jump tables; -dr alone does not show these.
H14 documents the completion registration/23-7 consumer and unregistered audio
send-completion slots. Extraction/tests do not certify callback behavior on hardware.

PCM native TX ledger: normal authorized control_campaign captures TX_LEDGER and
TX_DELAY after actual channel retirement, plus endpoint TX_REJECT. No extra device
control command is needed. Stage0=submit/program,1=program/native-return,2=return/
Host-collect; all local TCXO, not cross-device latency. Raw bit bins are not ACKs.
Counters are snapshotted before close; post-close pool evidence remains separate.
Missing ledger or invalid timing never implies success. See tx-credit-ledger.txt.
Offline analyze_control.py also emits tx_credit_observation per PCM board. It
checks one quiescent pre-close ledger and three local timing rows, independently
of the unchanged PCM pass/fail verdict. It is not an air-success interpretation.
Negative/parse checks: python3 -m unittest discover -s tools/ws63_audio -p test_pcm_session_evidence.py

Formal --pcm-session candidates enable fixed completion wake via the existing
bridge task; other build entries retain tick polling. No new run option. Capture
TX_WAKE (task-only final counters) alongside TX_DELAY, TX_OUTCOME and formal PCM
callbacks. A notification does not report air success; strict PCM verdict stays.
Static boot audit verifies opt-in, kernel wait and real native-return signal edges.
See docs/ws63_audio/tx-completion-notify.txt for concurrency and native queue limits.
Offline PCM results now include tx_notification_observation: explicit successful
wake enable, one task counter snapshot, native signal accounting and exclusive
public outcome counts. This does NOT alter PCM pass/fail and does not treat an
unconfirmed outcome as successful transmission. Old polling logs lack this proof.
Submission-wake candidates also emit submit_signals in TX_WAKE and one final
TX_PUBLIC_DELAY: local copied admission validation timestamp -> first backend
attempt, NOT native acceptance or air delivery. The optional private backend hook
only wakes the owner after unlock. Independent analysis checks these counts against
public submissions/native admission; failures remain failures. Legacy completion-
only logs remain parsable. Header/context layout changes require component rebuild.

Cadence diagnostic candidates also emit final SOURCE_TIMING, at most eight earliest
SOURCE_SKIP records, and RX_NATIVE counters. Long-run skip positions are bounded
by attempts+skipped (the source's final exclusive index), not a10s cutoff;
elapsed uses64-bit microseconds, while index/counter bounds remain32-bit.
Late valid failure records are observable; skipped/rejected frames still fail
explicit-duration acceptance. analyze_control.py adds the separate
cadence_observation only when markers exist; no PCM gate changes. Source phase/gap
uses local STREAM polling time; raw native frames/status are not application SDUs
or decoded CRC failures. No per-frame output/new capture command. Existing tests
above cover malformed/contradictory evidence. See docs/ws63_audio/cadence-observation.txt
for counter scope and reproduction. Building/analysis does not touch devices;
control_campaign resets the authorized pair and serial_flash replaces the app.

Absolute deadline candidate: formal PCM uses one owned timer1 lease and the same
Host event wake. Capture DEADLINE plus TX_WAKE deadline_signals. Offline analyzer
adds deadline_observation, separate from all PCM acceptance. Historical tick-only
and completion/admission-only images remain under their existing artifact paths.
Read-only audit: python3 tools/ws63_audio/audit_timer.py BUILD NEW
Inputs: build ELF/bin, pinned retained ROM (optional --rom), SDK patch config and
installed objdump/nm. Output: new artifacts/ws63-audio/NEW with hashes, commands,
ROM/patch disassembly and decoded packed timer remap. It does not alter or flash
devices. Failure rejects changed ROM/addresses/packing; success is static only.
Tests: python3 -m unittest discover -s tools/ws63_audio -p test_timer_audit.py
Ownership, cancellation, min50us correction and limits:docs/ws63_audio/deadline-wake.txt.

Fault deadline wake observation (existing campaign/replay, no new tool)
  PCM BOOT fault_deadline=1 requires three FAULT_DEADLINE task records alongside
  FAULT_POOLS. Existing --reset-server-after-stream-ms mode resets the peer;
  analyze_control.py RUN --output NEW_JSON is read-only. The separate
  fault_deadline_observation verifies same-generation START/fault, real nRESET,
  pool sample times, retired arms and unchanged deadline notification counters.
  Missing advertised records fail this observation. It does not waive normal PCM
  or pending-RX cleanup gates and does not claim automatic audio recovery.
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_session_evidence.py
  See docs/ws63_audio/deadline-wake.txt for source/firmware/raw evidence and limits.

Peer-reset trigger version2: campaign must see fresh PCM BOOT then CONTROL BOOT
within each board's reset-offset range before accepting complete public START.
New BOOT, STOP, fault or disconnect invalidates the prior streaming condition.
Recorded control_epoch_offsets and uart_offsets identify the actual trigger scope.
This avoids warm UART START bytes from post-flash operation triggering a fault
before the experiment's new startup. Invalid earlier runs remain retained failures.

Bounded RX phase evidence (existing campaign/replay)
  BOOT rx_error=1 additionally declares RX_ERROR plus the first4 RX_ERROR_ROW
  snapshots per owner, independent of periodic samples. Normal and faulted media
  retirement emit the report once after resource quiet; FAULTED stays FAULTED.
  Multi-session fault captures retain raw per-generation records; the existing
  single-session phase verifier must not be treated as a recovery verdict.
  Existing offline analyzer
  validates ownership/counts/omitted rows/status/bounds and explicitly marks all
  error RX clocks untrusted. Schedule mismatch is retained for investigation.
  No extra script/dependency/device access; current capture tools retain raw UART
  and archived replay modules. This integrity check does not change PCM verdicts.
  BOOT rx_phase=1 advertises RX_PHASE plus up to16 RX_PHASE_ROW records after
  normal retirement. analyze_control.py RUN --output NEW_JSON reads UART logs,
  checks native counter/sample accounting and reports relative parent projection
  across native clock/event wrap. It never derives time from bad RX timestamps.
  No extra hardware access or modifications; use the existing campaign/flash
  tools explicitly to run a new candidate. The separate observation cannot turn
  PCM FAIL into PASS or certify drift recovery/latency. Test with:
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_session_evidence.py
  Implementation, limits and evidence:docs/ws63_audio/rx-phase-observation.txt.

PCM replay boot scope
  analyze_control.py retains the manifest reset slice for failure/exception and
  boot-count checks. Formal PCM rows begin at the single complete PCM BOOT that
  precedes the single CONTROL BOOT. The absolute file offset is reported as
  pcm_epoch_offset. Delayed previous-shutdown bytes before that boundary cannot
  count as current close/callbacks; repeated, partial or reordered boots fail.
  Replays to a new --output file preserve original results. This changes no
  completion, delivery, content or cleanup criterion. Evidence tests cover old
  close tails and preserved TX_UNCONFIRMED failure (17 groups).

PCM T phase tracking observation
  BOOT rx_track=1 requires RX_TRACK accepted/applied/cancelled counters. Existing
  analyze_control.py reports rx_tracking_observation and correction_exercised
  separately from PCM. Missing data, invalid timestamps, future-instant mismatch or
  outstanding requests fail this observation; a G role must not track. It does
  not certify loss recovery or end-to-end latency. Same Python evidence tests;
  no new script or device access. See docs/ws63_audio/rx-phase-tracking.txt.

Fault-target coverage
  --reset-client-after-stream-ms 600 is mutually exclusive with the existing
  --reset-server-after-stream-ms flag. Both require two fresh public STARTs and
  reset exactly the selected authorized J-Link using the recorded command.
  Client reset leaves server/T alive, covering cleanup that server reset cannot.
  campaign.json records target_node, serial, actual command and UART offsets.
  This performs nRESET and interrupts the target device; it does not flash.
  Both use the unchanged strict analyzer; source resumption is not assumed.
  /home/sanchuanhehe/.hs-fbb/venv/bin/python3 -m unittest discover \
    -s tools/ws63_audio -p test_control_campaign.py

Deferred streaming trace
  pcm_session_evidence.py recognizes BOOT deferred_trace=1: fixed callback/stack
  records carry local capture timestamps and are emitted after release. Validates
  counts, generations, capture bounds and emission order without treating UART
  time as callback time or accepting UNCONFIRMED TX. Legacy logs keep old rules.
  Python3, no device access; analyze_control.py input is a campaign directory,
  output is its normal JSON evidence. Tests: python3 -m unittest discover
  -s tools/ws63_audio -p test_pcm_session_evidence.py. See
  docs/ws63_audio/deferred-stream-trace.txt for build/stack and hardware scope.

RX stop ownership accounting
  BOOT rx_ledger=1 opts into RX_SERVICE/RX_PERIODIC/RX_PUBLIC/SOURCE_STOP rows.
  Existing pcm_session_evidence.py cross-checks native->service->assembler->public
  callback->consume/cancel/expire counts at quiescence. Scope: initial320B/one-PDU
  stream; not a fragmented/multi-restart verifier. Drops stay drops, TX remains
  independently judged. Python3; same analyze_control.py input/output and evidence
  unittest command above, no device actions. See docs/ws63_audio/rx-stop-accounting.txt.

Restart admission guard models
  test_host.py NEW --sanitize runs the real service owner/session/consumer with
  modeled native boundaries, including premature peer START and callback rebinding
  blocked by uncollected TX DONE or borrowed RX. Python3/CMake/Clang; outputs under
  artifacts/ws63-audio/NEW, no flash/reset/device modification. Counterexample
  reproduction and limits:docs/ws63_audio/restart-admission.txt. Not RF recovery.

Two-cycle software restart experiment
  build_audio.py --pcm-session --pcm-restart selects two1s public PCM streams
  separated by real STOP/START. Default remains one3s stream. Build uses the
  existing SDK/toolchain; no device access until serial_flash/control_campaign.
  control_campaign.py uses existing reset/capture behavior (initial pair reset
  only); there is no reset between cycles. pcm_restart_evidence.py is a read-only
  Python3 observer invoked by analyze_control.py; input is the fresh PCM boot
  epoch, output restart_observation in normal JSON. It validates generation,
  callback content and STOP pool evidence, not full PCM/M5 or fault recovery.
  Tests: python3 -m unittest discover -s tools/ws63_audio -p test_pcm_restart_evidence.py.
  See docs/ws63_audio/pcm-software-restart.txt for unsupported multi-session gates.

Restart lifetime accounting
  pcm_restart_evidence requires RX_PERIODIC_TOTAL from the updated firmware:
  two retired assembler epochs, no active epoch/slot, whole-channel native ->
  service -> assembler -> public callback -> consume/cancel conservation. It
  also cross-checks final CYCLE/END/public totals. This is only320B/onePDU and
  two normal streams; no fragmented/automatic recovery or full PCM acceptance.
  Replay older evidence with its archived analyze_control.py and companion
  helpers in the artifact run directory: current checks intentionally reject
  old firmware missing lifetime totals. Do not overwrite historical verdicts.

Hi3322 Controller TX static evidence (extends existing reference audit)
  python3 tools/ws63_audio/audit_hi3322_reference.py NEW --controller-tx
  python3 tools/ws63_audio/test_hi3322_reference.py NEW_TEST --controller-tx
  Reads the pinned sibling hs-fbb/src/tools/pkg/bin/3322/bt_signed.bin, WS53
  reference segment7/ELF/disassembly, HSO XML and SDK BiSheng objcopy/objdump.
  Verifies image/segment/ELF bytes and instruction anchors; outputs four review
  spans, XML, original/tool hashes and commands to fresh artifacts/ws63-audio/NEW.
  .text is selected at offset addresses and displayed at load base0x4a98; do not
  reuse AP/NPU floating decoder flags for this Controller binary. Tests reject
  wrong images/segments. Neither command flashes,resets or writes original SDKs.
  Extraction/provenance PASS is not semantic/RF PASS. Read tx-outcome-contract.md
  for manual control-flow/XML inference, log-token low-bit caveat and boundaries.

WS63 raw TX bit13 observation
  Existing PCM builds now save program/retirement PD+8 bit13 transitions and
  native return PC in four bounded (PC,paused/live context) buckets. No writes
  to descriptor status and no change to result/credit policy. Task-only summary
  after native TX pool close (independent of outer owner retirement); missing
  closure means no complete observation.
  analyze_control.py RUN --output NEW.json includes tx_raw_observation when
  records exist; Python3 only, reads UART/campaign files, no device mutation.
  Pass means count/record integrity only, never TXPLD_FLUSH or ACK semantics.
  Resolve PC in the exact build ELF. Overflow is explicit and fails completeness.
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
  Real capture uses existing control_campaign.py (resets devices); optional
  --reset-server-after-stream-ms/--reset-client-after-stream-ms inject peer reset.
  See docs/ws63_audio/tx-outcome-contract.md for interpretation and limits.

PCM fault endpoint rearm
  Existing test_host.py now covers parked fault recovery and native timer health;
  CMake/Clang with --sanitize, no device writes. build_audio.py PCM link audit
  requires control->endpoint->Host->backend->core rearm and timer quiescence,
  plus serialized endpoint wrapper->owned work->public API edges.
  Existing serial_flash.py/control_campaign.py reset/flash authorized devices;
  no new tool or queue expansion. REARM_RETIRED/FAULT_ENDPOINT_PARKED mean safe
  retirement and no source activity, NOT new audio or <=5s recovery. SESSION
  labels per-session endpoint and lifetime core counters. See endpoint-rearm.txt.

Pre-binding SSAP owner
  test_host.py covers early native RX queued before typed audio binding, using
  the existing fixed native slots and original consumer. build_audio.py checks
  ingress->owned enqueue->native FSM/callback pointers and control watch/retire
  call edges; no additional device tool. PREBIND_RETIRED lifetime native-control
  counts do not establish PCM reception/recovery. Same build/flash/capture
  dependencies and effects as above. See docs/ws63_audio/ssap-prebind-owner.txt.

Reconnect ordering ABI extraction
  python3 tools/ws63_audio/audit_service_abi.py NEW --reconnect
  Reuses Python3 and pinned riscv32 nm/ar/objdump; verifies Host/common library
  and Controller hashes, unique definitions/function sections, retains objects/relocations and
  commands in artifacts/ws63-audio/NEW. No device writes/reset. Covers initial
  HCI/TM receive queues, native reassembly ownership, transport/ACB callback
  registration, native disconnect branch and registered callback dispatch;
  manifest pins the extraction driver as well as objects/function sections.
  no inferred C prototypes, offsets ported from Hi3322 or runtime pass. See
  docs/ws63_audio/reconnect-order-abi.txt for direct evidence and unknowns.

Owned TM receive queue
  Uses the existing SSAP fixed slots, pinned Host overlay, build_audio.py link
  audit and test_host.py models. No separate flashing/test script. The native
  producer transfers envelope+buffer; the adapter owns them until original
  consumer return or cancellation. TM_RETIRED is a task-only lifetime counter,
  not an application-delivery verdict. See ssap-prebind-owner.txt for ownership,
  ISR fault containment and reproduction. The earlier HCI queue has a separate
  PCM-only guard described below. Build/serial_flash/control_campaign dependencies and device
  effects are unchanged; test_host.py/audits alone never access devices.

HCI queue epoch guard
  Reuses test_host.py (actual adapter/model queue), build_audio.py
  (hci-rx-link-audit.json: native call sites and destructor ordering),
  audit_service_abi.py --reconnect, stack_audit.py and audit_timer.py.
  Inputs: pinned local libraries/source or saved candidate build. Outputs:
  artifacts/ws63-audio/NEW. Dependencies: Python3, CMake/host sanitizers and
  bundled RISC-V tools as above. These tools do not flash/reset devices.
  HCI_QUEUE_RETIRED reports global queue counters, not formal PCM delivery or
  full reconnect success. See docs/ws63_audio/hci-rx-owner.txt for ownership,
  unsupported-context containment and outstanding lifecycle proof.
  Single-link fragment cleanup uses the same guard/test/audit tools. The PCM
  build interposes original native link removal, clears retained native RX
  fragments before unlink and preserves global teardown. HCI_FRAGMENT_RETIRED
  counts links, not packets. Host models include independent-link, empty repeat,
  native-clear failure and context fault cases. Hardware evidence must state
  whether a nonempty native fragment list was actually observed; an empty list
  regression does not prove nonempty RF cleanup. No new standalone tool needed.

Retained native HCI fragment diagnostic
  Add --hci-fragment-probe to the existing --pcm-session build command. It
  requires PCM session configuration, retains one four-byte incomplete native
  first fragment AFTER real PCM RELEASE, and observes original payload/node
  free during parent removal. Normal builds exclude it. Build itself does not
  touch devices; flashing/running this explicit diagnostic uses the existing
  authorized serial_flash/control_campaign commands and does reset/modify the
  two boards' applications. It is not an RF packet or formal PCM success.
  python3 tools/ws63_audio/verify_fragment_probe.py artifacts/ws63-audio/RUN --output artifacts/ws63-audio/NEW_RESULT.json
  Python3 only; input campaign.json, original control-result.json, UART and saved
  build manifests/images. Output must be new, records scoped checks and SHA-256;
  verification has no device access. Raw/manifest probe markers prevent normal
  PCM acceptance. test_fragment_probe.py and test_pcm_session_evidence.py exercise
  missing/duplicate/free-order/context/diagnostic-exclusion counterexamples.

Native connection notification lifetime
  audit_service_abi.py NEW --reconnect now retains group12 registration,
  producer, dispatch and common service queue objects (read-only, no device IO).
  PCM builds interpose state notification send/consumer lifetime using fixed
  metadata, preserving native payload allocation/free. build_audio.py verifies
  actual registration/call-site wiring in connection-link-audit.json. Other
  messages/groups pass unchanged. The original local consumer is exported by
  the hash-pinned Host overlay; vendor archives remain unchanged.
  python3 tools/ws63_audio/test_host.py NEW --sanitize
  Host dependencies:Python3,CMake,Clang,SDK headers; outputs artifacts/ws63-audio/NEW.
  Models exercise preemption, synchronous dispatch, failed/full queue and context
  rejection. They do not prove radio recovery. Real PCM campaign/build commands
  above apply; flashing/campaign resets devices. CONNECTION_RETIRED reports
  connection-state-only lifetime, never an all-Host idle or recovery verdict.
  analyze_control.py adds connection_notification_observation only when its
  marker is present; validates exact record count, retirement accounting,
  Host/consumer contexts and preceding disconnect. It does not alter PCM gates.
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py

Post-fault PCM recovery candidate
  build_audio.py NEW --control-node N --service-db --service-properties
    --service-config --service-channel --pcm-session --pcm-restart --pcm-recovery
  Flag is off by default and excludes --hci-fragment-probe. It enables guarded
  reconnect after attached-session faults, not a recovery acceptance declaration.
  Connection-state and SSAP client/server native notifications are tracked through
  original callback/free completion; SERVICE_NOTIFICATIONS_RETIRED reports the
  latter separately. Models include retired-before-backoff,250/1000/4000ms,
  cancellation and original SSAP consumer/failed-queue lifetime. Test command is
  test_host.py NEW --sanitize; build requires the pinned SDK/RISC-V toolchain.
  See docs/ws63_audio/reconnect-manager.txt for early-attempt/cancel/queue-fault
  limitations. Neither building nor extracting touches devices; flashing and
  control_campaign reset/write only the explicitly selected authorized boards.
  Independent resumed-session observation (Python3, reads files only):
    python3 tools/ws63_audio/pcm_recovery_evidence.py RUN --output NEW.json
    python3 -m unittest discover -s tools/ws63_audio -p test_pcm_recovery_evidence.py
  Requires an executed peer-reset campaign with probe-free recovery manifest.
  Verifies survivor's old pools, new session/parent, START, formal PCM counters,
  sample CRC and final pools; emits separate zero-fill/local fault-to-RX measures.
  Does not change control-result.json; full_acceptance remains false, including
  when formal_rx_resumed is true. No peer-ready calibration or E2E claim.

Late parent close audit (recovery candidate)
  audit_service_abi.py NEW --reconnect also extracts the public disconnect,
  service wrapper and native queued release path; same dependencies/output as
  the existing reconnect audit, read-only, no device reset/write.
  test_host.py NEW --sanitize covers bounded close rejection retries, accepted
  but unretired requests and new/stale transition serials. build_audio.py adds
  three static native close call-site checks. Firmware fault polling issues
  normal disconnect requests on the Host task; it never substitutes synthetic
  completion or resource clearing. See docs/ws63_audio/reconnect-manager.txt.

Application-initiated active PCM stop (test fixture)
  Existing build command adds --pcm-stop-node 1 or2; requires --pcm-recovery,
  excludes --pcm-restart. Selected node's40th formal RX callback requests normal
  asynchronous stop. Default off, no altered standard SDU or native injection.
  build_audio.py records the target in manifest; control_campaign.py copies it.
  Existing analyze_control.py RUN --output NEW.json reads UART/campaign files
  and adds application_stop_observation without changing original PCM criteria.
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_stop_evidence.py
  Python3 parser/model checks do not touch hardware. Cross-build requires the
  pinned SDK/toolchain; serial_flash/control_campaign still flash/reset devices.
  Contract, evidence and remaining commissioning/cancellation cases:
  docs/ws63_audio/application-stop.txt.
  Stop observation also checks the selected initiator's discovered SSAP method
  handle, exact STOP request/response, peer deferred epoch and completion order.
  It does not alter historical node1-only method/response predicates; their
  failures remain visible in node2-initiated trials. All evidence outputs are
  read-only fresh replays, with original reports retained.
  New --pcm-stop-node builds also mark pcm_preinit_stop_probe and call the public
  stop API before initialization on the selected node. They require STATE, then
  continue normal initialization and the40th-RX stop test. Normal builds do not
  execute it; old logs without the manifest opt-in retain their prior checks.
  test_host.py now retains three additional SDK connection/discovery headers and
  runs the actual control init/stop/retry functions with modeled native boundaries.
  See application-stop.txt for the critical-section race and the limits of this
  host model. The public stop request performs no synchronous cleanup or wait.
  Builds with the pre-init fixture now audit audio_task direct calls in the ELF:
  selected node calls stop before init; other node omits it. Data/symbol mentions
  do not qualify. This catches overwritten CMake definitions before flashing.
  python3 -m unittest discover -s tools/ws63_audio -p test_stop_probe_link.py
  Static audit only; runtime probe and normal startup still require UART evidence.

Control wake accounting
  Existing TX_WAKE record adds control_signals for accepted application-control
  wake calls; no application callback executes in the notifier. The PCM parser
  requires exact total-source accounting and does not infer missing historical
  counters. Run python3 -m unittest discover -s tools/ws63_audio -p 'test_pcm*.py'
  and test_host.py NEW --sanitize for parser/native-event models; no device I/O.
  Existing build/flash/campaign commands produce real counters. Raw historical
  results remain unchanged; see application-stop.txt for the observed mismatch.

Partial connected-attempt retirement models
  test_host.py NEW --sanitize now exercises unbound property cache retirement,
  exact watched-peer/native-link/global HCI fences, pre-Host service cleanup and
  actual control manager acquisition-prefix rollback. Dependencies and output
  follow the existing host runner; no device access. Failed guard results retain
  resources, and cancellation prevents new generation publication. See
  docs/ws63_audio/reconnect-manager.txt for native/early-init boundaries still open.

Partial acquisition hardware fixture (default off)
  Add --pcm-fail-node 1 --pcm-fail-after 0 to BOTH existing recovery build commands
  (node1/node2 built serially).0 fails once after CONNECTED before MTU/LCID bind;
  1..6 fail after SSAP/catalog/property/LLCP/service/channel acquisition. Requires
  --pcm-session --pcm-recovery; excludes --pcm-stop-node and --pcm-restart.
  SDK/toolchain dependencies unchanged. Build emits ELF/map/signed image, exact
  sources, manifest and acquisition-probe-link-audit.json under fresh artifacts/.
  Build itself never accesses devices; serial_flash flashes/resets and the
  existing control_campaign command resets/captures. The injected local failure
  is diagnostic and cannot count as ordinary firmware acceptance. Raw failures,
  cleanup and formal post-retry PCM must be evaluated separately.

  Read-only independent partial recovery evidence:
    python3 tools/ws63_audio/pcm_recovery_evidence.py artifacts/ws63-audio/RUN --partial-attempt --output artifacts/ws63-audio/RUN/partial-observation.json
  Output must be new; requires selected acquisition fixture metadata, reads raw
  UARTs and records their hashes. Distinguishes partial retirement/new formal
  PCM from the existing attached-session peer-reset observer (default mode).
  Neither mode changes original verdicts or certifies M0-M5. Python3 standard
  library only, no device access. Unit tests use test_pcm_recovery_evidence.py.

  Acquisition-failure captures preserve the full --seconds interval after reset,
  including expected FAIL and later END; matching fixture manifests on both
  boards are mandatory. Normal runs keep fail-fast/end behavior. campaign.json
  records requested/observed post-reset seconds and termination_reason. This
  avoids counting a fail-fast truncated log as a completed recovery experiment.

  First attach after failed commissioning must log ATTACH with the exact backend
  parent before START. Partial observer requires it; SESSION parent0 or only a
  reconnected link cannot pass. Firmware first-attach and pre-Host down handling
  tests remain in the existing sanitized test_host.py suite. Original partial0
  r2 failure and its eventual actual PCM counts are preserved in docs/.

Sustained PCM duration (explicit fixture)
  Add --pcm-duration-ms 60000 to both standard --pcm-session --pcm-recovery
  builds, built serially. Range1000..86400000ms, multiple10; excludes restart,
  callback-stop, acquisition-failure and fragment fixtures. Existing SDK/tools
  dependencies; build outputs sources/ELF/map/image/hash/manifest and validates
  linked duration marker. Build never flashes or resets. Existing serial_flash
  writes authorized application partitions; control_campaign resets/captures.
  Use --seconds 90 for60000ms; capture requires run+15s minimum and supports
  up to90000s. This configuration capacity is not a long-duration hardware claim.
  analyze_control.py RUN --output NEW.json adds independent duration_observation;
  old aggregate short-test checks remain. Its nominal frame fraction is not a
  cross-peer delivery rate or calibrated E2E measure. See docs/ws63_audio/
  sustained-pcm.txt for waveform-period ambiguity and reproduction commands.
  test_host.py NEW --sanitize covers actual core/endpoint duration and wraps;
  python3 -m unittest discover -s tools/ws63_audio -p 'test_pcm*.py' checks evidence
  and counterexamples. These use models/files only, not devices.
  Current preflight extends the same test_pcm_duration.c fixture with a
  public_pcm_hour_clock_wrap CTest target:360000 frames per node identity,
  simulated monotonic time crosses2^32us,16-bit SDU sequence and PCM ramp wraps;
  retains the60s target. This is a fast Host model, not RF or an hour of wall time.
  Optional --day-model on test_host.py enables AUDIO_DAY_MODEL in the same
  fixture:8640000 frames/node, full24h simulated source time, >2^31 PCM byte
  accounting, multiple32-bit time/16-bit SDU wraps and final cancellation/pools.
  It takes roughly90s in the recorded sanitized run, not24h wall time. Default
  tests exclude this extended target; no new hardware capability is declared.
  Reproduce: python3 tools/ws63_audio/test_host.py NEW --sanitize --day-model
  Inputs use the existing compiler/CMake/SDK header dependencies; sources,
  commands, result JSON and JUnit are retained under artifacts/ws63-audio/NEW.
  The command never flashes, resets or opens a device.
  Duration evidence tests include synthetic1h/24h counts, truncated timestamps,
  too-short traces and recovery/fault refusal; they do not modify verdict gates.
  For real1h use --pcm-duration-ms 3600000 on both builds and --seconds 3700
  --full-window for capture. Flash only when both devices are unowned. Do not
  reset/restart a live campaign on observation timeout. Keep mutable raw logs
  out of a frozen evidence index until collection ends; a START event alone
  is not delivery, final retirement or duration acceptance. See sustained-pcm.txt.

Security ABI extraction (read-only, no firmware change or device access)
  python3 tools/ws63_audio/audit_service_abi.py NEW --security
  Uses existing pinned SDK Host/Common/Controller archives and bundled RV32
  binutils. NEW must be a fresh artifact directory name. Extracts pairing,
  authentication/encryption notifications and IOB crypto consumers, with full
  relocation tables for message dispatch, command list and SHA-256 manifest to
  artifacts/ws63-audio/NEW/. No runtime keys, flashing or reset. Archive identity
  or symbol/section mismatches fail closed. See docs/ws63_audio/security-abi.txt
  for verified offsets and unimplemented secure-PCM boundaries; extraction is
  not encryption/M4 acceptance. Other selection modes are mutually exclusive.

Native security notification fence
  test_host.py NEW --sanitize includes five security queue lifetime/context
  cases in test_native_connection; model passes are not pairing/crypto RF passes.
  PCM builds retain connection-link-audit.json requiring original auth/encryption
  producers to use the existing notification wrapper. Final Host reporting adds
  SECURITY_NOTIFICATIONS_RETIRED, independent of CONNECTION_RETIRED. Zero counts
  in plaintext do not validate real security processing. No standalone duplicate
  queue tool is needed; see docs/ws63_audio/security-abi.txt for coverage/gaps.
  Security audit also retains API caller-side failure, all five security objects,
  FSM queue and lightweight timer cancellation consumers. Native auth producers
  can legitimately be different task threads; security stats producer=-1 means
  mixed task producers, not corruption. ISR remains rejected. Updated host tests
  preserve modeled caller-side failure callbacks; they are not hardware OOM tests.

Parent parameter ABI / notification fence
  python3 tools/ws63_audio/audit_service_abi.py NEW --parameters
  Read-only; uses the pinned SDK Host/Common/Controller archives and bundled
  RV32 binutils. Input version/symbol mismatches fail closed. Saves63 selected
  functions, full object disassembly/relocations, hashes and commands under
  artifacts/ws63-audio/NEW. No flash, reset, runtime-memory read or parameter
  change. Selection is mutually exclusive with --security and other modes.
  test_host.py NEW --sanitize exercises four parameter queue ownership cases;
  build_audio.py PCM candidates verify both native producers use the wrapper
  and that retirement reports PARAMETER_NOTIFICATIONS_RETIRED. These checks
  cover group12/id1/id2 callback ownership, not interval activation or every
  outstanding Host/Controller command. See docs/ws63_audio/parent-parameter-abi.txt.

Parent-update Host request epoch guard
  Reuses test_host.py NEW --sanitize and build_audio.py PCM candidates.
  Native23B update requests share the existing20-slot HCI RX metadata pool and
  parent destruction epochs. Original run/free remain responsible for payloads.
  Three additional model cases cover old handle/peer reuse, callback preemption,
  cancellation, shared-pool exhaustion and wrong task. hci-rx-link-audit.json
  checks native request call sites and original cleanup in the final ELF.
  PARAMETER_QUEUE_RETIRED counts only this first Host request stage; the distinct
  PARAMETER_NOTIFICATIONS_RETIRED counts later service notifications. Neither
  proves downstream HCI/LLCP retirement or interval activation. The --parameters
  audit now includes HCI enqueue/remove/clear/timeout objects for the next stage.
  Inputs/dependencies as above; artifacts/ws63-audio/NEW outputs. These tools
  alone do not flash, reset, change intervals or read runtime device memory.

HCI command node retirement (PCM candidates)
  test_host.py NEW --sanitize now also builds the actual bounded node fence and
  tests remove/clear ordering, queued-vs-listed work, preemption and faults.
  build_audio.py uses pinned weak-symbol aliases in prepare_overlay.py and
  validates send/remove/clear/timeout/cleanup call sites in host-link-audit.json.
  Original SDK archives are unchanged. Optional classification entries are
  checked only when linked. Inputs: source and pinned SDK archives; dependencies:
  existing host CMake/sanitizers and RV32 toolchain. Outputs: same fresh artifacts
  directories, manifests/ELF/map/sources/logs. No flash, reset or device access.
  HCI_COMMANDS_RETIRED reports parent-update/reply/classification NODE ownership;
  it is not a timer/Controller-procedure fence or PCM/interval success. Details:
  docs/ws63_audio/parent-parameter-abi.txt.

Native event-counter carry regression
  See docs/ws63_audio/native-counter-carry.txt for pinned instruction offsets,
  ownership/timing limits and exact reproduction. audit_iob_abi.py retains
  cal_basecnt, START, CANCEL, judge_flush and software dispatch objects.
  test_host.py --sanitize includes the independent two-wrap/cancellation model;
  build_audio.py checks actual SED/increment/carry/TX order in the linked ELF.
  analyze_control.py records optional NATIVE_COUNTER observations from UART;
  pcm_observation_evidence.native_counter_observation validates only the native
  unit-step ledger, never substitutes for formal PCM reception or nonce safety.
  Inputs: pinned local archives, ELF/UART as applicable. Outputs: new ignored
  artifacts/ws63-audio directories/JSON. These tools do not touch devices;
  explicitly listed serial_flash/control_campaign commands do flash/reset them.

One-shot public-media starvation fixture
  Build with Python3 and the existing SDK toolchain; serial builds only:
    TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW --control-node N --service-db --service-properties --service-config --service-channel --pcm-session --pcm-recovery --pcm-duration-ms 5000 --pcm-media-loss-node 1
  N=1 then2, fresh names, identical selected injection node. Build does not flash
  or reset; manifests record selection, source/hash/ELF/link evidence. Selected
  node alone drops Host ingress after20 admissions, once per boot,1500ms maximum.
  Keep10ms/320B and60ms cache; no descriptor/status injection or PCM header changes.
  Default builds explicitly disable the probe. No restart/stop/acquisition/
  fragment/peer-reset injection mixing. Candidate contains diagnostic behavior.
  Existing serial_flash.py flashes authorized application partitions and resets;
  then control_campaign.py with --seconds90 (separate arguments) captures both
  boards and resets them initially, preserving the complete diagnostic interval.
  Use --node1-build/--node2-build and explicit --client-serial as usual.
  Read-only proof, Python3, raw UART/campaign -> fresh output JSON, no device I/O:
    python3 tools/ws63_audio/pcm_recovery_evidence.py RUN --media-loss --output NEW.json
  Return0 means directed fixture + safe retirement + new formal local PCM only;
  original aggregate acceptance remains separate. Missing evidence returns1.
  Unmeasured peer-ready timestamp and cross-device delay remain unverified.
  Formal tooling tests (venv supplies existing serial dependency, no hardware):
    PYTHONPATH=tools/ws63_audio /home/sanchuanhehe/.hs-fbb/venv/bin/python3 -m unittest test_stop_probe_link test_pcm_recovery_evidence test_control_campaign test_pcm_observation_evidence
  Fixture C models run via test_host.py --sanitize. See fault-recovery.txt for
  exact source gates, bounded counters, observation timing and hardware limits.

Fast fault retirement observability
  REARM_POOLS complements the existing0/2s/5s FAULT_POOLS snapshots when recovery
  retires resources before2s. One actual quiet snapshot per parent, Host only,
  before REARM_RETIRED; no cleanup decisions depend on logging. The existing
  pcm_recovery_evidence.py verifies identity/order and all owned-pool counts.
  Historical runs lacking quiet evidence remain failed, not retroactively fixed.

PCM startup supply observations
  PCM endpoint/channel retain four source admissions and four collected native
  results per latest successful START. SOURCE_SAMPLE/TX_STARTUP are Host reports
  after stop/fault/close, never per-frame IRQ logging. Metadata storage is fixed;
  no wire/status/credit policy changes. See docs/ws63_audio/startup-supply.txt.
  Existing analyze_control.py RUN --output NEW.json joins same-board ticket and
  generation timestamps and reports startup_timing_observation. Python3, reads
  original UART/campaign files, writes only JSON, no reset/flash. Four complete
  programmed records are required; partial/cancelled samples cannot certify the
  timing chain. Pass is capture integrity, never ACK, peer delivery or E2E.
  Test: python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py

  Initial source-origin candidates additionally report SOURCE_ORIGIN and retain
  the first-four SOURCE_SAMPLE records. analyze_control.py's optional
  source_origin_observation validates the local5ms preparation-lead arithmetic
  for the10ms SDU profile, without changing full acceptance gates. Negative
  predicted headroom is reported, not rewritten as a pass for airtime/latency.
  Same Python3 dependency, read-only input and JSON output, no device mutation.

Common archived-file integrity verification
  verify_evidence.py uses Python3 standard library only. It reads the specified
  JSON and streams each listed file through SHA-256; it never executes archived
  code, rewrites evidence, builds, flashes, resets, or accesses a serial port.
  Index format: files maps repository-relative or absolute paths to hash strings.
  Build format: files maps paths inside the manifest directory to records with
  sha256. Choose the mode explicitly; duplicate JSON keys, empty inventories,
  invalid hashes, missing/mismatched files and escaping build paths fail closed.
  Only SHA-256 is checked; unrelated metadata (including size) is not validated.
  Inputs may contain historical FAIL results: integrity PASS does not change
  their verdict, prove authenticity/completeness, or grant hardware acceptance.
  Exit0 means all listed hashes match; exit1 means invalid input or mismatch.
  JSON goes to stdout. Redirect to a NEW ignored artifacts path if retaining it.
    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/radio-delivery-build-evidence-20261102-r1/result.json
    python3 tools/ws63_audio/verify_evidence.py build artifacts/ws63-audio/build-pcm-radio-delivery-node1-20261102-r1/manifest.json
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_verify_evidence
  --root ROOT changes only repository-relative index resolution. Absolute index
  paths retain their recorded meaning; build paths always use manifest parent.
  Source-to-commit matching, archived analyzer replay and hardware criteria are
  separate checks. Do not treat this utility as a campaign acceptance analyzer.

Radio retirement snapshots
  RX_RADIO and RX_RADIO_DELIVERY are now emitted after safe native TX/RX
  retirement even when the outer service remains FAULTED. One report per bound
  generation, Host task only, before rebind. A nonzero result is missing/failed
  evidence, not zero loss. Existing radio_sync_observation checks each recorded
  generation and, when TX_RAW_SCOPE exists, requires the same retired-generation
  inventory. Missing old fault records cannot pass using only a clean new stream.
  Without that inventory, checks cover standalone records only. Cross-check
  campaign/session identities as well; missing both record types is not proof
  that a session never existed. Historical archived analyses remain unchanged.
  Existing control_campaign.py, analyze_control.py and host tests remain the
  entry points. No new firmware option or device command; see radio-sync-watch.txt.

Initial connection / termination timeout audit
  --parameters also extracts default-connect packing, native timeout get/set/check,
  terminate request/timeout/ACK and disconnect completion. audit_timer.py additionally
  pins btc_timer_set/cancel and dts_read_clock_in_10ms, saves btc-timer-rom.asm and
  btc-clock-rom.asm including its register-reading helper. Same Python3/RV32 tools,
  input versions, fresh artifact outputs and read-only behavior as above. No device
  writes, reset or flashing. Symbols/instruction evidence is not live timer proof.
  See reconnect-manager.txt for the500-unit baseline, standard units, reason13
  ambiguity and the proposed200-unit paired hardware comparison.

Explicit initial parent timeout comparison
  build_audio.py NEW --control-node 1 [existing PCM flags] --parent-timeout-ms 2000
  Repeat sequentially for node2. Only2000 and5000ms are supported; default5000ms.
  Uses normal initial announce/default-connect APIs, not live memory/timer writes.
  Build requires one exact linked profile marker; manifest records parent_timeout_ms.
  control_campaign.py requires matching checked profiles (historical both-missing
  manifests remain readable). It resets/captures the authorized pair but does not
  flash; install matching images first using the documented serial_flash command.
  The analyzer requires requested profile and two actual native PARENT samples
  per observed generation in each boot; request acceptance alone fails. Historical
  reports are unchanged. parent_timeout.py shares these checks, no device I/O.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_parent_timeout
  Evidence outputs remain in normal build/campaign artifact directories. A readback
  pass proves sampled values only, not deadline behavior or recovery acceptance.
  Keep5000ms baseline,320B/10ms,60ms buffer and2 credits for comparison. See
  reconnect-manager.txt for inherited IOB supervision and unit evidence.

Protocol-only PCM commissioning
  PCM builds now carry pcm_commission=protocol-only. Real service/Host attachment
  admits asynchronous configuration/OPEN/START; the one-second reference comparison
  and absent-handle method test no longer gate business startup. Control-only
  builds retain their diagnostic test. No fabricated diagnostic completion event.
  Reference sampling remains task-only, bounded to two samples; BUSY retries10ms,
  each sampling deadline2s, second sample due1s after first. Missing observations
  are logged and still fail their evidence checks, but do not fault business PCM.
  commissioning.py shares paired-build, linked marker/call and UART order checks.
  Requires Python3 only; no hardware I/O. Campaign archives this module and rejects
  mixed old/new commissioning policies before reset. Historical archive verdicts
  retain their old checks. Real PCM method/wire, callback, timing and retirement
  checks are unchanged; diagnostic method testing is explicitly 'not executed'.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_commissioning
  Existing test_host.py also exercises the actual control admission/observer helpers
  with BUSY, invalid reference, timeout and ISR inputs; models are not RF results.
  Build/capture/flash dependencies and device effects are the existing documented
  tools. Preserve the parent2s baseline for recovery comparison.
  Follow-up:PCM captures only two fixed records during media, then prints them
  after actual media quiescence. CLOCK_REPORT identifies deferred output; UART
  arrival is not capture time. Live sample disassembly must have no print calls.
  Errors are deferred as well; control-only map/reference diagnostics remain.
  Shared service discovery checker now selects the real PCM_COMMISSION boundary
  only for versioned protocol-only PCM, preserving historical diagnostic verdicts.

Deferred recovery phase observations
  pcm_recovery_evidence.py RUN --output NEW.json (Python3 standard library,
  read-only UART/campaign input; no flash, reset or device changes). Firmware
  TIMING_SCOPE/TIMING tags optionally add control_timing to the recovery report.
  CT point mapping, fixed2-generation capacity and missing-data boundaries are
  in docs/ws63_audio/reconnect-manager.txt. Output is local first-observation
  durations only, never peer-ready recovery, calibrated E2E or acceptance.
  Legacy logs retain existing results. Tests:
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_recovery_evidence

IOB OPEN future-instant comparison
  build_audio.py NAME --control-node N --service-db --service-properties
    --service-config --service-channel --pcm-session --pcm-recovery
    --pcm-duration-ms 60000 --parent-timeout-ms 2000 --iob-open-lead-events 20
  Requires the existing SDK/toolchain; builds only, no flash/reset. Omit the
  last flag for40-event baseline. Separate outputs, both campaign builds must
  share20/40 policy; mixed/unknown manifests are rejected before device access.
  commissioning.py (Python standard library) checks linked/pair identity and
  first-OPEN raw timing. analyze_control.py emits independent open_timing, not
  an acceptance waiver or proof of unobserved/reset-lost lifetimes. Capture is
  task-only/fixed metadata, printed after media retirement. Tests:
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_commissioning
  Hardware control_campaign.py still resets devices as documented above.

Deferred fault report integrity
  pcm_recovery_evidence.py RUN --output NEW.json uses Python3 standard library
  and existing campaign/UART files; it does not flash, reset or modify devices.
  Optional retired_reports output checks frozen old summaries and bounded
  AUDIOPCM_RETIRED blocks. Never combine these with live-session SAMPLE counts.
  Missing/overflow/truncated reports fail this independent evidence scope; they
  do not rewrite historical PCM verdicts or prove recovery/resource safety.
  Run:PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_recovery_evidence
  Firmware guards/capacity are in host test_pcm_endpoint; test_host.py NAME
  --sanitize builds/runs models only. See docs/ws63_audio/reconnect-manager.txt
  for two-slot capacity, reset loss, output timing and pending RF validation.

Boot prerequisite comparison (experimental, default unchanged)
  build_audio.py ... --pcm-session --startup-policy ready-gate waits real common
  Host completion plus calibrated systick before normal asynchronous SLE enable.
  Default legacy-delay keeps3s; never mix profiles in a pair. See
  docs/ws63_audio/boot-readiness.txt for pinned private ABI and limitations.
  startup.py validates selected ELF-sized call boundaries and UART prerequisite
  records; inputs are firmware/assembly/symbols or raw logs, output is JSON in
  existing build/campaign artifacts. Python3, no device mutation. Unit tests:
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_startup
  Build archive additionally includes SDK main.c. Startup checks neither bypass
  RF/PCM acceptance nor prove complete native readiness. Campaign/serial_flash
  retain documented reset/flash effects; these helpers do not access devices.

Host command timer lifetime audit (read-only)
  python3 tools/ws63_audio/audit_timer.py BUILD NEW --host-lifetime
  In addition to pinned ROM/remap checks, extracts pinned common fsm.c.obj with
  relocations and selected nm-sized ELF call edges. Needs bundled RISC-V ar/
  objdump/nm,Python3,saved ROM and build ELF. Outputs artifacts/ws63-audio/NEW/.
  No flash/reset/device access. PASS establishes only expected versions/edges;
  it does not establish safe timeout cancellation or parent parameter activation.
  Current normal expiry bypasses external --wrap while allocation-failure
  fallback reaches it. See docs/ws63_audio/parent-parameter-abi.txt. Test:
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_timer_audit
  --host-lifetime also snapshots local CMSIS/software-timer source and extracts
  osTimerDelete,LOS_SwtmrDelete,OsSwtmrTask from the actual ELF. Source config is
  not assumed to be the built configuration; inspect linked cancellation behavior.

Selected owned-HCI timer candidate audit
  python3 tools/ws63_audio/audit_timer.py BUILD NEW --owned-hci
  Extends the same read-only tool/dependencies/output conventions above. Requires
  final ELF and map; validates selected wrappers, original fallback, kernel/Host
  callback registrations and owner fence. Size-less native aliases use actual
  libbth_gle input text sections. Retains indirect-call sites as unproven. Outputs
  result.json, original object, kernel source and bounded/full disassembly under
  ignored artifacts. No device access, flash, reset or runtime parameter writes.
  build_audio.py applies these link checks automatically to PCM candidates only.
  --host-lifetime remains the historical UNWRAPPED timer profile, not an alias
  for --owned-hci: do not use its old check_send target for the new candidate.
  Unit tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_timer_audit
  ASan/UBSan adapter/ownership models: test_host.py NEW --sanitize.
  See parent-parameter-abi.txt for ownership/quarantine boundaries; final-link
  PASS is not native timeout cancellation, interval activation or hardwarePASS.
  control_campaign verifies the retained owned-HCI link audit hash when present
  and requires corresponding retirement counters in analyze_control. Existing
  pcm_observation_evidence reports actual timer creation/timeout coverage apart
  from idle-resource integrity; zero counts do not exercise the timer path.
  Parser tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_observation_evidence test_control test_commissioning test_startup
  Inputs build manifests/raw UART; output usual campaign JSON. Parser is read-only;
  control_campaign still resets both authorized boards as documented above.
Radio reference evidence (read-only, no build/flash/reset/device modification)
---------------------------------------------------------------------------
  python3 tools/ws63_audio/audit_radio_reference.py NEW
  python3 tools/ws63_audio/audit_radio_reference.py NEW --schedule
  python3 tools/ws63_audio/test_radio_reference.py

  --schedule rechecks pinned3322/3372 images, original library hashes and
  retained table outputs; persists3372 segment table, runtime-VMA RV32 ELF,
  bounded BiSheng Controller disassembly, raw static tables and DLI standard
  text under artifacts/ws63-audio/NEW. Requires both local SDKs/BiSheng Linux
  tools and pdftotext. Records exact commands/input/output hashes; existing
  output directories are rejected. Does not build, flash, reset or access USB.
  Extraction success is provenance/decoder coverage, never RF or ABI acceptance.
  Semantic review/corrections: docs/ws63_audio/radio-slot-budget.md.

  The shared C budget is exercised by test_host.py (default and --pool-1440).
  It is used by actual CONFIGURE/proposal, negotiated plan and native parent
  placement, with no device writes in the calculation. stack_audit.py records
  independent slots/parent/profile branches when linked, retaining unresolved
  outlined/indirect/ROM boundaries. See radio-slot-budget.md for exact test and
  build evidence; neither tool authorizes AUTO or proves every-SDU deadlines.
Inputs: pinned Hi3322 hs-fbb, Hi3372 demo_bmic_tx/rx and WS63 libraries;
retained hi3322-audio-reference-jv8358sr objects; local opensparklink standard
PDFs and reference/WS63 source. Dependencies: Python3, bundled Hi3322 LLVM and
WS63 GNU binutils, pdftotext. Uses the existing hash/version/provenance helpers.
Outputs: new ignored artifacts/ws63-audio/NEW, never overwrite; archive/tool/
source hashes, full selected objects/disassembly/data relocations, source and
standard text snapshots, exact commands and repository state. Same-byte TX/RX
archives checked separately, extracted once. Test corruptions are temporary.
PASS means extraction/provenance checks only, not semantic or hardware support.
Review matrix/work packages: docs/ws63_audio/radio-adaptation-reference.md.

Parent preparation / session integration
  test_host.py NEW --sanitize now covers the actual PCM session + parent manager
  with modeled SDK/native boundaries, plus the ordinary non-PCM session path.
  Requires CMake/Clang and pinned SDK headers; output artifacts/ws63-audio/NEW
  contains source, tests and raw results. No device writes or resets.
  build_audio.py's existing --pcm-session builds require10 additional parent
  call edges in pcm-session-link-audit.json (SDK request, callback copy, actual
  observation and retirement). Matching live10ms causes requested=0, not a
  completed update. Normal builds still use320B/10ms; no20ms capability claim.
  Existing build_audio.py and stack_audit.py commands archive firmware/static
  evidence without flashing. See docs/ws63_audio/parent-update-owner.txt for
  exact candidate paths, memory split, test history and missing RF coverage.

Explicit640B/20ms radio candidate (not validated production capability)
---------------------------------------------------------------------
Build with the existing SDK/toolchain and the normal PCM options, additionally:
python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db \
  --service-properties --service-config --service-channel --pcm-session \
  --pcm-recovery --pcm-duration-ms 60000 --parent-timeout-ms 2000 \
  --iob-open-lead-events 20 --startup-policy ready-gate --pcm-20ms-experiment
Repeat serially for node2 with a different NEW directory. Builds create retained
source/ELF/map/signed firmware/log/manifest in artifacts/ws63-audio/NEW; they do
not flash or reset. Default omission retains320B/10ms. Explicit candidate enables
only640B/20ms; its parent target and PCM endpoint are both20ms. CONFIGURE
rejects10ms before publishing AP state; the default build retains the10ms
regression row. Same-parent10↔20 reconfiguration is still unfinished. The
standard maximum-SDU field is a capacity ceiling, not a period list. Actual
parent-update/window checks remain mandatory. Duration
must be divisible by20ms. No encrypted or5ms mode is enabled.
Host reproduction: python3 tools/ws63_audio/test_host.py NEW --sanitize
(CMake/Clang required, no device access). Candidate models include channel,
actual native translation, public coordinator and prior20ms endpoint tests.
They also exercise the real CONFIGURE method rejecting the other deployed
period with QoS0x87/detail3, unchanged AP/native state, and public CONFIGURE
rejection before service requests. DISCOVER has no negotiated format yet and
must remain available in both builds. These are host models, not RF results.
Normal-session observation now uses explicit manifest period/size/experimental
fields through pcm_profile.py. Capture rejects mismatched pairs before reset;
old manifests retain10ms semantics.20ms supports normal-session capture and
explicit peer reset with two matching public recovery builds. Other fault,
restart, stop, pre-init and fragment fixtures remain rejected. Use
--reset-client-after-stream-ms 300 (or --reset-server-after-stream-ms 300),
--full-window --seconds 90 with the60s candidates. This DOES reset both boards
at startup and the selected peer once both formal STARTs have been observed.
Offline: python3 tools/ws63_audio/pcm_recovery_evidence.py RUN --output NEW.json.
It checks the surviving board only, requires the declared profile/reset byte
boundary and one fresh BOOT, and verifies640B generation-specific sample CRCs.
It reports local fault-to-callback time, not calibrated peer-ready/E2E timing
or M0-M5 acceptance. Original control-result.json is never replaced. Source/callback CRC, TLVs, parent target and complete
negotiated wire are checked, without changing unknownTX or acceptance gates.
Model tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile
(venv with existing serial/USB dependencies needed for capture-related tests).
Offline analyze_control.py RUN --output NEW.json does not access devices. See docs/ws63_audio/pcm-configuration.txt.

First rejected native START observation
--------------------------------------
New candidates advertise start_fault=1 and print one START_FAULT per retired
owner generation in the existing task report. analyze_control.py emits a
separate start_fault_observation: stage1..9 distinguish event-map, owner,
supervision, pending tracking, event step, coarse phase, map readback, counter
begin and input failures. Stage0 is not proof of success outside that boundary.
The observer checks generation/step and stage-specific modular arithmetic; its
pass means evidence integrity, not PCM acceptance. See rx-phase-observation.txt.
Dependencies: Python3; no device access for analyze_control.py RUN --output NEW.
Test: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_session_evidence.
Firmware model: test_host.py NEW --sanitize. Builds do not flash; serial_flash
and control_campaign retain their documented flash/reset effects. Use180s for
controlled recovery of60s sessions to reduce the previous post-recovery gap;
no finite window substitutes for a complete observed final retirement.

Same-ticket native TX residency (2026-11-03)
  Firmware BOOT tx_residency=1 emits TX_RESIDENCY only after native retirement,
  from the existing Host report task. No live per-frame printing. The longest
  observed submit->collect programmed ticket retains all four local timestamps;
  this is NOT the sum of independent stage maxima, air ACK, concurrent-credit
  occupancy, public completion latency, peer delivery or calibrated E2E.
  New parser lives in pcm_observation_evidence.py and analyze_control.py adds a
  separate tx_residency_observation. Original aggregate gates remain unchanged.
  Inputs: ordinary campaign manifest/raw UART; output: ordinary analysis JSON.
  Dependencies: Python3 standard library. Analysis/tests never access hardware:
    python3 tools/ws63_audio/analyze_control.py RUN --output RUN/NEW.json
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_session_evidence test_pcm_observation_evidence test_pcm_recovery_evidence test_pcm_profile
  An analysis exit1 may preserve the original failed trial; inspect the bounded
  observation separately. Build/flash/campaign commands retain their documented
  device effects above. No new control command or capability is introduced.
  Ownership, tests, budget and evidence: docs/ws63_audio/tx-credit-ledger.txt.

Duplex callback capture-window origin (2026-11-03)
  BOOT trace_origin=start means TRACE origin_us is the immutable local START
  callback time. SOURCE_ORIGIN origin_us remains the future TX source phase.
  A valid peer RX can precede that local TX phase; it must still follow START.
  No parser/gate was relaxed. Old trials retain their emitted origins and FAIL.
  Reproduce the endpoint/fault/restart models with test_host.py NEW --sanitize;
  default and explicit20ms build/capture commands above are unchanged. Only the
  flash/campaign commands access/reset devices. Analysis is read-only and local
  timing never establishes synchronized one-way latency. See
  docs/ws63_audio/deferred-stream-trace.txt for the exact failed trial and fix.

Controlled20ms source preparation phase
  Add --pcm-source-5ms-lead to the explicit --pcm-20ms-experiment PCM build
  command above. This means5ms BEFORE the next predicted producer, not a5ms
  SDU/radio period. Default builds and20ms without this flag retain half-period.
  The builder requires20ms and verifies the linked pcm_source_policy marker;
  manifests include pcm_source_lead_us and pcm_source_5ms_lead_experiment. Both
  capture inputs must match. Missing/mixed/invalid new metadata is rejected
  before device access; legacy manifests retain their documented half-period.
  Firmware SOURCE_ORIGIN lead_us and observed origin-producer phase are checked
  against that metadata, never inferred from UART. Marked builds add a strict
  pcm_source_policy consistency check; old delivery/cleanup gates are not relaxed.
  Dependencies/build/flash/capture effects are unchanged: build does not access
  devices; serial_flash writes app flash/resets; control_campaign resets/captures.
  Reproduce models: python3 tools/ws63_audio/test_host.py NEW --sanitize
  Reproduce tools: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_control_campaign test_pcm_observation_evidence
  Inputs/outputs are the existing build manifests/firmware and campaign logs/
  JSON. See startup-supply.txt for evidence and the initial-only alignment limit.

Duration evidence and source-policy BOOT suffix
  duration_observation accepts the legacy final pcm_duration_ms token, or that
  token followed by the known pcm_source_policy=half / lead5ms20 suffix (the
  latter only for20ms). Both belong to the unique PCM BOOT line; duplicate,
  unknown or detached markers are rejected. Manifest/source-phase identity is
  still checked separately. No delivery, timing, resource or TX gate changes.
  Python3 only; reads campaign manifest/UART, writes a NEW analysis JSON; no
  flashing, reset or device access:
    python3 tools/ws63_audio/analyze_control.py RUN --output RUN/NEW.json
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_session_evidence test_pcm_profile
  Retain original reports and archived analyzers. An exit1 remains expected
  when aggregate checks fail even if this bounded duration observation passes.

Parent update reuse model and native build audit
  test_host.py NEW --sanitize also exercises the private parent-update manager's
  alternating80/160 transaction revisions, native/Host/media drain fences and
  cancellation/failure retirement. Host models only; no device changes.
  build_audio.py's PCM audit follows begin -> parent_update_issue -> public SDK
  update, rather than treating the SDK symbol's presence as proof of a call.
  Build output includes .su and map/ELF evidence. Session preparation now reaches
  next; the audit also requires prepare -> next -> parent_update_issue. The
  outer parent_reconfigure entry still awaits public audio orchestration and
  is garbage-collected. Models cover epoch identity, retries, media fences,
  fixed deadlines, G requests, T observations and cancellation without local SDK
  work. These do not claim a complete or hardware-tested audio reconfiguration.
  See docs/ws63_audio/parent-update-owner.txt for remaining service integration.

Same-parent channel reopen model
  test_host.py NEW --sanitize includes real service/owner tests of configure,
  OPEN, RELEASE and another OPEN on the retained parent. It verifies that an
  old retirement report cannot close a new channel, and G/T OPEN timing follows
  the new native epoch (including T indication before Host take). Models only.
  SERVICE_CHANNEL_SCOPE marks native generation/epoch in candidate UART logs.
  Existing offline acceptance tools still expect one channel per parent; a
  future multichannel campaign needs scoped accounting, not removal of duplicate
  checks. Build/test commands above do not flash or reset devices.

Bounded source-rejection snapshots (candidate; no automatic flashing)
  Formal PCM endpoint captures at most8 rejected attempts in its existing Host
  owner context. SOURCE_REJECT_SCOPE/rows are printed after retirement, never
  per frame. Values retain the actual generation/period, original rejection,
  local source/observation times, subsequent public pool state and read-only
  native producer preparation reference. Failed reference queries remain errors
  with zero timestamps; they do not change stream state or source phase.
  Producer/due are not RF timestamps. Snapshots are not atomic with rejection;
  a delayed observation may legitimately exceed due. No retry, pool expansion,
  additional ISR work or acceptance-rule change. SRAM cost is1536B in the two
  audited10ms candidates including two deferred report copies; no heap/task added.
  analyze_control.py adds source_rejection_observation only for marked logs.
  Old reports remain unchanged. See docs/ws63_audio/startup-supply.txt for exact
  hashes, call edges, memory/stack evidence and limitations. Both SDK builds and
  tests are device-free; existing serial_flash/control_campaign commands flash/
  reset devices and must never interrupt a live campaign.
  Reproduce: python3 tools/ws63_audio/test_host.py NEW --sanitize
    python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
  Builds use the existing PCM session/recovery options above. Outputs remain
  under artifacts/ws63-audio/; no candidate hardware result is implied by build.

Parent authentication after PCM (explicit M4 integration experiment)
-------------------------------------------------------------------
--parent-auth-after-pcm requires --pcm-session and single default10ms profile;
it excludes recovery, restart, reconfiguration and fault fixtures. Builds need
the same local SDK/toolchain as other PCM targets; build_audio.py only writes
artifacts, never flashes/resets. See docs/ws63_audio/parent-auth-lifecycle.txt
for full command. Input: pinned local libraries/source. Output: archived source,
firmware/ELF/map/manifest, parent-auth-abi.json and actual linked call-edge audit.
Normal PCM is plaintext. Only after real RELEASE/native retirement does node1
issue SDK pairing; node2 listens. It does not install ISO key material.

parent_auth_evidence.py shares the build call-edge audit and strict raw-log
parent-only observation with analyze_control.py. It is copied into campaign
artifacts for independent replay. Test with:
  python3 -m unittest discover -s tools/ws63_audio -p 'test_parent_auth_evidence.py'
No device access in the evidence tools. control_campaign.py DOES nRESET boards
and capture UART as documented above; serial_flash.py DOES modify app Flash.
Do not interpret parent_auth_observation.pass as encryptedPCM/M4 acceptance;
no existing PCM verdict is waived. No keys are logged by the new adapter.

Post-authentication standard capability recheck
----------------------------------------------
The explicit --parent-auth-after-pcm candidate now also issues one normal SDK
UUID0x101a read per peer after authentication. Manifest parent_auth_ssap_recheck
and SECURITY_TRAFFIC select separate post-close request/response validation.
The default PCM build is unchanged. No new tools or device access mechanism:
parent_auth_evidence.py handles independent full32B value, native parent-state
and server-response checks; old manifests/replays retain their old scope.
Details and build/capture commands: docs/ws63_audio/secure-ssap.txt. Hardware
campaign still resets devices, flasher still modifies only authorized app Flash.
Use test_host.py --sanitize and test_*evidence.py as above. Tool outputs are
artifacts; models/builds never establish encryptedPCM or full SLE acceptance.

The versioned parent_auth_existing_key flag additionally requires one initial
PARENT_AUTH_INITIAL record. Existing native auth is separated from a new auth
callback; real encryption completion and final identity/state remain mandatory.
audit_service_abi.py NEW --security includes link_init and pairing_start_core
for read-only original-library reproduction. No key or NV mutation is performed.
Parent native session material (explicit --parent-auth-after-pcm only)
  Existing audit_service_abi.py --security also extracts retrieve_sk/set_iv and
  their derivation/enable callers; it reads local archives, never devices.
  build_audio.py preserves a hash-pinned native IV alias and audits actual G/T
  calls plus the ROM key setter wrapper. No ISO encryption is enabled.
  parent_auth_native_material in build/campaign manifests requires independent
  READY/RETIRED metadata checks in parent_auth_evidence.py. Keys/IV bytes never
  enter UART or evidence reports. See docs/ws63_audio/parent-crypto-material.txt.
  Build/test/audit tools do not flash/reset. control_campaign.py and the existing
  serial_flash.py retain their documented reset/Flash side effects.

ACB / IOB TX alignment evidence (read-only)
-----------------------------------------
python3 tools/ws63_audio/audit_iob_abi.py NEW --rom SAVED_ROM --layout-elf CANDIDATE_ELF
Requires the repository RISC-V binutils and Python standard library. Reads the
pinned Controller/Host libraries, optional pinned saved ROM and candidate ELF;
writes objects, relocations, individual ACB fragmentation/header/producer
functions, ROM message/TX allocation, EM layout functions and source hashes to
artifacts/ws63-audio/NEW. Refuses an existing directory or missing ELF function.
No device access, flashing, reset, key changes or live memory reads. ELF layout
extraction does not establish the active runtime configuration or cipher DMA
semantics. See docs/ws63_audio/tx-alignment-evidence.txt for interpretation,
existing hardware evidence and the separate, not-yet-run marker experiment.

Wrong-key fault exit (separate from a normal successful close)
-------------------------------------------------------------
python3 tools/ws63_audio/secure_pcm_evidence.py UART --role 0 --target-role 0 --fault-exit
Use role1 for T. Offline Python standard-library tool; no devices or writes.
Requires the explicit fault-retirement marker, parent-generation consistency,
actual TX/RX error evidence, no payload delivery, native/public pool zero,
control retirement, parked endpoint and private-copy clearing. Retains the
original normal-exit verdict and always full_acceptance=false. Missing records
or retained resources fail. Does not rewrite historical control-result.json.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_secure_pcm_evidence
Firmware gate and host counterexamples: test_host.py NEW --sanitize. See
secure-pcm-entry.txt for the correction to the prior missed REARM_POOLS record.

Parent snapshot report extension (2026-11-04)
  PARENT includes protection/map_pending copied with the original snapshot.
  analyze_control.py accepts either two old records or two complete new records;
  mixed/invalid fields fail, new fields participate in configuration comparison.
  Old unexplained STALE results remain failures. This is diagnostic evidence,
  not a change to native parent validation or a guarantee against a later race.
  Reproduction/dependencies are the existing build_audio.py, test_host.py and
  test_control suite; offline reanalysis does not operate devices.

Child crypto installation observation (read-only; no flash/reset):
  python3 tools/ws63_audio/secure_pcm_evidence.py UART --role 0 --child-install
Use role1 for T. Requires new CHILD_CRYPTO_RETIRED plus actual parent auth/material
and retirement records. Outputs JSON/exit0 only for one complete protected child
installation, exercised task/ISR guards and normal resource retirement. Counts
are calls, not packets or air ACK; no key/IV bytes are exposed. Missing historical
records fail observation; original control-result is never modified. This does
not establish encrypted PCM/MIC/recovery/M4 acceptance. Cannot combine with
wrong-key target/fault-exit options. Test_secure_pcm_evidence includes malformed,
missing, duplicate, partial-install, unexercised, stale identity and order cases.

Child observer campaign selection (read-only, no device operations):
  python3 tools/ws63_audio/secure_pcm_evidence.py artifacts/ws63-audio/RUN/23121301.uart.bin --role 0 --child-install --campaign artifacts/ws63-audio/RUN/campaign.json
Uses the existing pcm_boot_epoch helper and recorded serial reset offset. Requires
one PCM/control boot, matching node/role and no failure/exception in reset window;
never picks the last of several boots. JSON includes raw/campaign/selected SHA256
and offsets. Keep full UART and earlier observer/control results; write a separate
output for the selected observation. Without --campaign the complete input must
satisfy uniqueness. Explicit wrong-key --fault-exit accepts this option only
with verified matching encrypted fault-build/capture declarations; normal
wrong-key mode still rejects it. MATERIAL_READY
precedes AUTH_CONFIRMED in audio_control.c stage11; tests enforce that source
order. This correction does not waive any PCM/security/M0-M5 acceptance gate.

2026-11-04 P0/P1业务自适应起点（尚未实现AUTO生效）：
  python3 tools/ws63_audio/test_host.py host-business-contract-REPLAY --sanitize
    C业务契约/负载/112B规范编码、失败事务性及旧能力拒绝；输出source/日志/result。
    依赖Python3、CMake、Clang/ASan/UBSan；仅主机，不操作设备。
  python3 tools/ws63_audio/audit_iob_abi.py abi-high-rate-REPLAY --high-rate
    复用固定版本GNU RISC-V工具及Controller/Host库，增加MCS表与IOB/IMB写入函数。
    输出artifacts/ws63-audio/<新目录>/对象、反汇编、原始表及result.json/输出哈希。
    固定原库SHA，不访问设备，不烧录、不复位；静态事实匹配不代表高速IOB硬件通过。
  完整范围、能力矩阵及当前缺口见docs/ws63_audio/adaptive-pcm-progress.md。

业务候选试算模型（无设备动作）：
  python3 tools/ws63_audio/test_host.py host-radio-select-REPLAY --sanitize
  audio_radio_select使用C侧业务需求与planner契约，测试planner是合成oracle，
  不是WS63高速容量计算或自动切换。日志/source/result位于新artifacts目录。
  当前未接生产planner/Host/运行中事务，不能用模型通过宣称AUTO硬件通过。

PSK帧类型2完整airtime主机审计（仅标准算术，无设备操作）：
  python3 tools/ws63_audio/test_host.py host-psk2-airtime-REPLAY --sanitize
  python3 tools/ws63_audio/audit_airtime.py psk2-independent-REPLAY --host-build artifacts/ws63-audio/host-psk2-airtime-REPLAY
  依赖Python3标准库、前述CMake/Clang主机工具与本机固定SHA的V2.2标准PDF。
  输入为已成功的主机测试目录，运行其test_psk2_airtime --dump；最多294768条，
  独立Fraction复算全部记录/身份序列，输出压缩原始CSV、stderr、result与源/工具哈希。
  当前范围MCS5/6/7/9/10/11、整字节非空PHY数据1..2047B、CRC24/32、1/2/4MHz、
  4/8/16/无导频。不会加载J-Link、不烧录/复位、不会修改寄存器或启用固件能力。
  缺定义MCS不猜测，原生参数/父事件准入另验；详见docs/ws63_audio/psk2-airtime.md。

P1隔离MCS10/4MHz入口（默认关闭，固定320B/10ms作为PHY对照）：
  在既有secure + layout-capture + tx-align4构建命令后加 --pcm-psk4m。
  生成ws63-pcm-psk4m-mcs10-v5-experimental，候选提案/完整airtime/原生安装与回读同源；
  与20ms/period-switch不兼容，不宣称48k24或AUTO。缺安全或TX对齐时CLI/CMake拒绝。
  test_host.py新增PSK profile/constructor/crypto/真实wire-install模型；设备动作仍只由
  已有serial_flash.py/control_campaign.py执行（授权app烧录及复位）。
  PHY_OBSERVE为固定任务快照，原控制结果不改写；详见docs/ws63_audio/psk4m-installation.md。
  独立字段观察：python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN
  同时调用公共pcm_observation_evidence的单正常退休/单PDU分层对账，列出TX资源、原生RX、
  service、periodic、正式回调、消费及停止/过期丢弃。accounting_consistent只表示计数可解释；
  RX错误、补零、内容错误另列，TX空口结果仍UNCONFIRMED，不形成交付率或时延通过。
  direction_counts仅比较同wire双角色的总数，不能将差额与错误描述符一一对应。
  多会话/分片/异常退休不适用这组等式，会明确不通过对账；原control-result不变。
  audit_iob_abi.py NEW --high-rate还保留组内事件/新包/flush的独立函数和静态解释。
  参见docs/ws63_audio/radio-opportunities.md；多事件不是多新包容量，未启用多SDU/组。

EM块尺寸（仅停止实验后的已知空闲板，不能用于正在运行的PCM）：
  em_capacity.py读取当前ELF导出的配置全局，短暂halt/resume CPU，不复位、不烧录、不写应用内存。
  依赖Python3、本工具目录公共模块、已构建/已烧录候选及本机hs-openocd和授权J-Link。
  输入必须匹配实际安装镜像；历史flash/campaign哈希只能建立记录溯源，不是在线镜像证明。
  操作者先检查无活动实验；--halt-idle明确选择短暂停机。已有halt会保留，读失败仍尝试resume；
  resume后poll确认CPU running才接受结果。
  恢复失败时先检查日志和CPU状态，不自动复位或重新执行。
    python3 tools/ws63_audio/em_capacity.py NEW --serial 23121305 \
      --build artifacts/ws63-audio/build-psk4m-projection-node1-20261104-r1 \
      --idle-campaign artifacts/ws63-audio/control-psk4m-swap-20261104-r2 \
      --last-flash artifacts/ws63-audio/flash-psk4m-swap-305-20261104-r1 --halt-idle
  当前另一板23121301对应node2 build和flash-psk4m-swap-301；交换角色后必须更新输入。
  输出artifacts/ws63-audio/NEW/{request.json,capture.tcl,openocd.log,result.json,em_capacity.py}，
  有界配置值/暂停墙钟时间及块边界；数量不是空闲资源，不声明PCM/容量/期限通过。
    python3 -m unittest discover -s tools/ws63_audio -p test_em_capacity.py
  该测试只离线运行，不访问设备；源码/当前结果与后续1440B池预算见docs/ws63_audio/high-rate-memory.md。

1440B固定池研究（字节容量，不是新增无线/PCM能力）：
  test_host.py NEW --sanitize --pool-1440统一编译全部主机模型的容量ABI，含1440B复制/回收模型。
  build_audio.py的显式PSK4M命令追加--pcm-1440-pool；默认仍640B，服务仍320B/10ms/60ms。
  两者不烧录/复位；构建清单记录pcm_1440_pool_experiment和pcm_pool_capacity_bytes。
  构建核对pool字符串和实际getter常量；capture要求两端容量/flag一致，STORAGE任务行仅作观测。
  既有serial_flash.py会烧录应用并复位，control_campaign.py会复位/采集，仍须区分这些入口。
  完整命令、原始失败、逐层map增量和未验证范围见docs/ws63_audio/high-rate-memory.md。
  phy_evidence.py另报storage_pair_match，使用包含STORAGE的唯一reset/boot窗口。
  基础boot选择会保留失败标记，原成功child/PHY选择仍拒绝FAIL/异常；容量匹配不改变原总FAIL。
  仅读取明确PSK4M双端manifest及录制reset/boot窗口，核对精确wire、原生字段、PSK同步字、
  安全退休；不改control-result。register_pair_pass不是射频认证、吞吐或M4/M5。
  PUBLICATION_GUARD/PHY_OBSERVE失败退休也保留，STALE各分支只观测、不放宽或重试身份。
  精确投影修复后的独立观察还要求PUBLICATION_GUARD完成两次pre/post检查、
  expected/projected coarse/fine相同、reference不倒退、实际clock/anchor/lead可复算。
  reference_advance_exercised单独报告，避免偶然成功被误记为参考推进缺陷已覆盖。
  同时保留正式应用样本配对结果和原控制总结果；字段通过不覆盖原生RX错误/补零。
OPEN preflight clock-order regression (2026-11-04)
test_host.py NEW --sanitize [--pool-1440] exercises the real radio time projector
inside native_channel_lifecycle_owner, with parent capture advancing TCXO,
original-deadline crossing and genuinely future/old references. Host tools do
not touch devices. The service consumer/lead20 models additionally cover the
proposal layer's post-capture clock and original2s deadline in both G/T roles;
the native1.5s construction guard stays separate. build_audio.py/stack_audit.py remain the existing build/audit
entry points; outputs go to artifacts/ws63-audio/NEW, never source directories.
PSK4M firmware OPEN_PREFLIGHT is a bounded owner snapshot, reported once from
the terminal Host task path; checks0 means unexecuted. It is neither a radio
completion nor calibrated cross-board time. No new flashing/reset entry point.
See docs/ws63_audio/native-channel-owner.txt for scope, evidence and commands.
phy_evidence.py adds separate open_preflight/preflight_pair_pass observations,
bound to the existing selected child generation/OPEN epoch. Inputs are existing
campaign/UART files, output is JSON on stdout, with no device access. It checks
unique complete task rows, integer widths, sample>=entry/reference and the
current100ms reference age limit. Missing/unexecuted rows are not successful
zero-clock measurements. Legacy register/control verdicts are unchanged.
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
  python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
For an already indexed report, write a NEW output filename when replaying;
do not overwrite the historical report to insert the extra observation.
PCM标准配置表示层：
  test_host.py NEW --sanitize [--pool-1440]包含pcm_standard_wire_and_execution_policy。
  独立字节向量/位置布局/48组合/失败事务性及实际CONFIGURE拒绝策略，不访问设备。
  encode/decode可表示高格式不扩大本地能力；当前标准配置及ABI边界见
  docs/ws63_audio/pcm-wire-format.md。构建/原始日志仍由现有入口存artifacts/，无新烧录入口。
紧凑斜坡端点：
  同一test_host.py入口包含compact_pcm_ramp_identity和实际端点函数模型，检查16/24/32bit
  帧模数/交织/每字节损坏、旧图样一致及源数组容量。测试不访问设备、不启用高格式能力。
  复现、固定开销、源码/固件/模型边界见docs/ws63_audio/compact-pcm.md。
1440B单SDU准入模型：
  test_host.py现有入口包含pcm1440_explicit_service_and_native_translation，完整core按
  独立1440B/secure/PSK4M/session ABI编译，不链接默认640B core。真实配置、公开数据生命周期
  与translate来自源码，transport/parent仅模型；不运行ROM、烧录或复位。
  SDK/采集的显式开关及独立观察入口见下节，边界见docs/ws63_audio/pcm1440-single-sdu.md。

1440B单SDU受控SDK/采集（48k24 mono10ms，非最终stereo5ms/AUTO）：
  build_audio.py现有secure/PSK4M/pool/align4/layout/fresh-pair命令再加--pcm-1440-session。
  依赖SDK本机工具链；构建不访问设备。完整示例、两端镜像哈希及限制见pcm1440-single-sdu.md。
  manifest记录完整pcm_format和session flag；新构建默认清零该flag，不能由period或UART推断。
  control_campaign.py沿用既有烧录身份、串口和OpenOCD依赖，执行两板nRESET与录制，
  按完整格式/存储/安全依赖拒绝不一致；未适配GPIO/恢复/复用实验不能与该模式混用。
  analyze_control.py对此显式高格式写analysis_supported=false/pass=false及UART哈希，
  不运行未适配16bit假设，不丢失结果，也不改旧格式判据。综合M0-M5仍未覆盖。
  独立只读工具：python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > NEW.json
  输入campaign.json/两个UART及可选control-result；输出线包/原生/存储/正式回调观察JSON。
  pcm1440_pair_observed仅要求本epoch的正式计数/格式及4个独立CRC见证，不是逐包完整抓取、
  交付率/时延/安全/恢复验收。补零、原生错误、TX UNCONFIRMED、原总FAIL单列，不改标准PCM。
  formal_callback_bytes_per_s_local_tcxo按本机TRACE区间算，仅为未校准本地观察率。
  回归命令（均不访问设备）：
    python3 -m unittest discover -s tools/ws63_audio -p test_pcm_profile.py
    python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
    python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
    /home/sanchuanhehe/.hs-fbb/venv/bin/python3 -m unittest discover -s tools/ws63_audio -p test_control_campaign.py

1440B失败录制的分层诊断：
  phy_evidence.py仍拒绝含FAIL/异常的normal-child选择，register_pair_pass不放宽。
  若唯一reset/boot明确带失败，则另报failed_capture：已选boot的FORMAT、END/STATS及原始
  层次计数；即使TRACE/独立CRC缺失，也保留格式和应用字节对账，整体仍false。
  它不把原生入队当成正式回调，不把应用统计代替独立载荷抓取，不输出缺时基的吞吐或时延。
  旧报告保留，复放写新文件；test_phy_evidence.py含失败窗口CLI回归，均只读、不触设备。

1440B原生RX流向观察：
  显式--pcm-1440-session候选内启用RX_FLOW/RADIO/HOST，本机标量观测在退休后任务输出。
  不增加设备入口；build/test_host/stack_audit不操作设备，serial_flash烧录复位，campaign复位录制。
  phy_evidence.py读取明确manifest标志后另报native_rx_flow，失败boot也保留；检查本机时间/
  门控及队列分账。准入不等于正式应用回调；first-stale是原短路检查失败位置，不是根因。
  默认固件不启用；两份固定观察存储共288B。模型/字段和复现见pcm1440-single-sdu.md D节。
  test_host现有入口另含native_iob_rx_flow_observation_model；工具unittest discover命令不变。

1440B原生RX事件/环游标观察：
  rx_event_evidence.py由既有build_audio.py和phy_evidence.py调用，无独立设备入口。
  显式1440B session添加原库回调弱别名/强观察器，链接检查注册与8条精确text内指定边。
  任务报告最多48条，SM退休后输出；ISR不打印。每行包含前/后不同环项的原始header，
  不把快照差叫实际接收数量，不把回调跨度当RF/E2E或应用成功；缺flag不追认新观察。
  输入为既有ELF/map/nm/反汇编或campaign/UART；输出rx-event-link-audit.json及
  phy_evidence JSON的native_rx_events。缺行/overflow/所有者退休/缺字段都显式保留。
  依赖Python标准库及现有审计模块，overlay依赖SDK ar/objcopy/objdump；无网络需求。
    python3 -m unittest discover -s tools/ws63_audio -p test_rx_event_evidence.py
  构建/只读分析不操作设备，烧录复位入口不变。ABI/固定RAM/栈和验证边界见
  docs/ws63_audio/native-rx-events.md；原始输出均在artifacts/ws63-audio/。

1440B原生接收复制对照：
  同一显式session候选将私有RX载荷字段按4字节对齐，通过本机memcpy_s做有界同步EM复制；
  普通320B构建继续原字节循环。所有权/索引/长度验证在复制前，复制失败不发布队列项，
  先复制后释放PD，正式回调仍在任务上下文。没有新烧录/实验入口，不改无线预算或缓存。
  build_audio额外输出rx-copy-link-audit.json，按nm精确text边界检查receive_descriptor内
  是否实际调用memcpy_s；这不证明ROM执行、对齐/复制正确性或性能。manifest与campaign
  保存pcm_native_rx_checked_copy，profile检查两端模式一致；旧缺字段保留为false。
  现有test_host覆盖边界长度、源释放即覆写、源不同对齐和复制失败后的队列复用；
  test_rx_event_evidence.py覆盖链接边界/伪调用。依赖、命令、设备副作用与上节相同。
  ABI及原始失败/性能比较记录在docs/ws63_audio/native-rx-events.md；不能当作RF修复。

1440B事件预算判别实验：
  仅在上节完整session构建命令额外传--pcm-1440-wide-event，选择V7诊断行：每向17槽、
  event34槽（125us/槽）；不传则仍V6的13/26。group、PHY/MIC、载荷、缓存/credit均不变。
  两端manifest/campaign保存pcm_1440_wide_event_experiment，采集拒绝混用；phy_evidence
  只有该显式标志才检查17/34向量，不从实际wire猜测配置，不升级原FAIL/验收。
  主机模型同时构建独立baseline/wide core，验证提案、对端拒绝、原生翻译和父窗口资源拒绝。
  输入依赖与前述build/capture相同，输出仍是独立artifacts目录的固件/清单/UART/JSON。
  build/test/audit只写产物；serial_flash烧录复位，control_campaign复位两板。诊断不声明
  新支持能力或AUTO，细节及真实结果见docs/ws63_audio/native-rx-events.md。

  分离方向预算时，完整session命令追加--pcm-1440-event-margin first或second，
  分别选择17/13或13/17，两者event均30槽；与旧--pcm-1440-wide-event互斥。
  旧wide入口继续17/17，未选仍13/13。新manifest/campaign的pcm_1440_event_margin
  保存none/first/second/both，并与旧bool交叉检查；旧记录缺新字段仍按旧bool读取。
  同一profile的第一/第二时间分别进入wire、peer校验和native计划，数据格式仍对称。
  test_host复用同一测试源码独立构建四个core；PHY观察拒绝把等总长的两个配置混认。
  既有构建/烧录/采集副作用不变，固件/UART/JSON仍放新artifacts目录；不增加设备入口。
  判别方法、条件结论、实际证据及下一步边界见docs/ws63_audio/native-event-boundaries.md。

第一方向处理余量细分与原生时隙原值：
  在上述完整1440B session构建命令追加--pcm-1440-first-margin-ticks 1、2或3，
  分别为14/13、15/13、16/13槽；与wide和旧first/second参数互斥。默认及旧入口保持。
  依赖/输入/输出与build_audio一致：SDK/本机编译器，源码→新artifacts固件/ELF/map/
  manifest；构建不烧录、不复位。执行候选仍是10ms mono/60ms缓存的隔离诊断，不算
  5ms stereo、新支持能力或AUTO。正式刷写/采集按既有命令，仅授权的两块板。
  新large-session manifest显式pcm_native_radio_timing_observation=true，campaign要求
  两端一致。既有PHY观察边界附带复制原生env/SED时隙字段，退休后任务只输出一次
  RADIO_BUDGET。无逐帧打印、无新轮询/额外应用ISR回调、无计时准入政策改变。
  python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > /tmp/timing-result.json
  此命令只读campaign/UART并输出JSON，不操作设备；按明确margin选择核对请求wire、
  raw group/event/first、G/T预约、NSE和原生字段，缺失/重复/错配失败。旧manifest不
  追补新记录，历史JSON保持；不能把原总FAIL改成通过。运行上述host测试及
  python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
  具体ABI、存储开销、复现和边界见docs/ws63_audio/native-event-boundaries.md。
  首轮实测纠正：SED91仅保留原始u8并列入timing_uninterpreted_fields，不能将安装时
  等于NSE当成末次运行快照不变量。NSE仍比较env346/SED62。旧首轮误判JSON保留，
  修正后另存结果；不改原control总FAIL、固件、PCM指标或其他字段守卫。

周期SDU服务预算审计（host only）：
  python3 tools/ws63_audio/test_host.py NEW --sanitize
  python3 tools/ws63_audio/audit_service.py NEW_AUDIT --host-build artifacts/ws63-audio/NEW
  python3 -m unittest discover -s tools/ws63_audio -p test_audit_service.py

  用途：复用C核心audio_iob_service及完成的test_host binary --dump，独立离散事件模型
  核对2880个合成32B/350us场景的逐SDU准备/末片RF结束/交付/消费/期限坐标及拒绝原因。
  依赖：Python标准库、已通过的本机C测试构建、固定SHA的本地T/XS10002-2025 V2.2 PDF。
  输入：--host-build目录中result.json、测试binary和源码快照；不读取运行设备参数。
  输出：新artifacts/ws63-audio/NEW_AUDIT下C原始CSV.gz、stderr、哈希/命令/结果JSON；
  既有目录拒绝覆盖。没有USB、烧录或复位，不修改设备。不是Python设备决策引擎。
  模型声明的时钟/处理上界不算实测证据；本API当前未接正式planner，不能因PASS宣称
  多SDU、AUTO、原生执行或30ms通过。接口/标准时间轴纠正见periodic-service-budget.md。

原生TX组额度／计数窗口：
  实际固定池producer最多处理两个新PDU；正式profile仍new1/FT1/单SDU，不新增支持档。
  build_audio.py所有--pcm-session构建声明pcm_tx_counter_window_audit；control_campaign
  在操作设备前要求两端显式标志一致。原构建／烧录／复位副作用不变，无新增设备入口。
  退休后任务输出一次TX_COUNTER_SCOPE，不逐帧打印，不在ISR执行应用回调。
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
  python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
  python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > /tmp/counter-readback.json
  依赖：Python标准库／host C编译器；构建固件仍使用原SDK。输入：源码，或已保存的
  campaign/UART及明确profile；输出：新host artifact或只读JSON。以上测试／离线观察
  不烧录、不复位；不能覆盖旧control-result或提升其总FAIL。
  pcm_observation_evidence.native_tx_counter_observation(raw,new_packets,generation)
  要求明确所属代次，核对actual SED/descriptor两域、组额度、4个不同raw见证与安全
  退休账。新硬件目前期望new_packets=1；旧manifest不要求新行，历史JSON保持。
  C模型另覆盖双PDU、重复调用／credit回收、暂停恢复、32/39bit边界、错配、安全及
  停止／重配置回滚。模型不算多SDU RF、所有nonce或端到端验收。详见
  docs/ws63_audio/native-tx-counter-window.md；原始结果保存在artifacts/ws63-audio/。

PCM source timing: pcm_observation_evidence.py / phy_evidence.py validate four task-side SOURCE_SCHEDULE/SOURCE_SAMPLE/TX_ORIGIN/TX_STARTUP witnesses only when pcm_tx_origin_audit is explicit in both builds. Read-only offline UART/manifest input -> JSON; no flash/reset. See docs/ws63_audio/pcm-source-origin.md; generated_us is a post-generator local TCXO observation, never cross-board calibrated latency.

Business slot budget audit: audit_service.py NEW --host-build artifacts/ws63-audio/PASSING_HOST --business checks1080 compact-PCM/full-PSK2/slot/parent/per-SDU combinations against the C test binary. Requires Python3 and a passing test_host build (ASAN_OPTIONS is retained); outputs CSV.gz, JSON, commands/hashes and model copies under ignored artifacts/. Read-only analysis, no flashing/reset/device edits. Default32B service mode remains available. See docs/ws63_audio/business-slot-budget.md; model success does not authorize native/AUTO execution.

Timed periodic RX tests: test_host.py NEW [--sanitize] [--pool-1440] includes timed_sdu_task_delivery_and_slow_callback. Tests reuse fixed slots and cover local monotonic-clock errors/slow consumers, not protocol clock calibration or native scheduled delivery. Host-only, no flash/reset; retained source/tests/logs under artifacts/ws63-audio/NEW. SDK stack/build verification uses existing stack_audit.py and verify_evidence.py; see docs/ws63_audio/timed-receive.md.

Credit diagnosis: pcm_observation_evidence.retired_credit_gap_observation(data, native_generation, stream_generation, pcm_bytes) joins one same-device programmed-ticket return/take interval to bounded NO_CREDIT records; requires exact observed-source witnesses and normal retirement ledger. Explicit320/640/1440 dimensions, no air/PCM-success attribution. source_rejection_observation defaults to historical nominal timestamps; observed_origin=True requires SOURCE_ORIGIN and preserves actual generation jitter. analyze_control selects it only via pcm_tx_origin_audit, without changing overall gates. Both are offline library APIs; no flash/reset. Reproduce from the source/commands/hashes in timed-rx-hardware-evidence-20261104-r1 and docs/ws63_audio/timed-receive.md.

Source completion collection: test_host.py covers actual core/task collection with modeled late DONE, STOP/security/reentry; no device access. New PCM build manifests declare pcm_source_credit_audit; campaign requires paired flags (existing flash/reset behavior unchanged). Offline phy_evidence.py RUN -> JSON checks SOURCE_CREDIT/TX_RESIDENCY_ORIGIN only for explicit builds, distinguishes branch/take/credit observations, keeps UNCONFIRMED/full_acceptance=false. Python standard library and saved campaign/UART with exact profile required. stack_audit.py BUILD NEW_OUT separates native collection/public poll frontiers and preserves unknown outlined/ROM/callback bounds. Offline tools never flash/reset or overwrite control-result. See docs/ws63_audio/source-credit-collection.md; zero branch counts do not prove a hardware fix.

Radio/task clock audit: audit_iob_abi.py NEW --clock-only --rom SAVED_ROM pins the saved304KiB ROM and retains coarse/fine functions, raw bytes, symbols, commands and hashes under a new artifacts/ws63-audio directory. Requires Python3 and the local SDK objdump; no devices, flash/reset, full archive re-extraction or fine-phase interpretation. Host tests cover the actual bounded latch/LLCP owner and deferred production sampler. New PCM manifests explicitly pair pcm_radio_task_clock_audit; offline phy_evidence.py RUN -> JSON checks two CLOCK_TASK/reference brackets on the owned child lifetime. Requires saved campaign/UART; no devices or original control-result writes. Coarse125us phase and nominal TCXO quantization intervals are observations, not verified future oscillator/G synchronization or latency bounds. See docs/ws63_audio/radio-task-clock.md; ordinary build/flash/reset behavior is otherwise unchanged.

RX group/SDU identity: rx_identity_evidence.py is the bounded metadata reader used by phy_evidence.py RUN -> JSON only for paired pcm_rx_identity_audit manifests. It decodes the actual accepted56B IND and checks four owned RX_IDENTITY/TIME/PROFILE witnesses,39bit counters,30bit group targets, exact raw-fine125 carry and summary accounting. Event/phase mismatches reject the zero-origin hypothesis separately from record integrity; SED76 remains unknown. Requires Python3 and saved normal single-OPEN UART/campaign; no flash/reset or control-result writes. Current native observation supports BN1/FT1 only. test_rx_identity_evidence.py covers malformed/old/missing records and actual campaign dispatch; test_host.py additionally covers9720 wider periodic arithmetic vectors (not radio admission). Ordinary build/flash/campaign retain their documented device side effects. See docs/ws63_audio/rx-group-identity.md; no calibrated clock, A/R execution, AUTO or latency acceptance is implied.

Radio target/TCXO conditional windows: test_host.py NEW --sanitize [--pool-1440] covers820 rational physical-containment vectors (all coarse phases, past/future, wrap, slope/read/association terms), overflow and real RX consumer capture limits. New paired pcm_rx_task_window_audit requires RX identity and actual task-clock metadata. rx_identity_evidence.rx_task_window_observation, invoked by phy_evidence.py RUN, reads four RX_TASK_CAPTURE/REFERENCE/WINDOW records, checks actual accepted G delivery targets and produces conditional offset-only windows. Python3/saved normal single-OPEN campaign/UART required; offline input -> JSON, no flash/reset or control-result edits. Firmware captures only the first4 RX records on the Host owner and prints after media quiet. Default model explicitly has rate/association0, read1us; physical_bound_verified=false. This does not enable A/R/timed delivery or provide calibrated latency. See docs/ws63_audio/radio-target-window.md. Original build/flasher/campaign device effects remain as documented.

Native TX acceptance: tx_acceptance_evidence.py follows actual qualified ELF call targets for three clock observations around the single QUEUED publication store; it also reads four TX_ACCEPT records plus TX_ACCEPT_SCOPE/source-origin witnesses through phy_evidence.py RUN. Paired pcm_tx_acceptance_audit requires observed source origins; old manifests/results unchanged. Python3 and saved normal campaign/UART -> JSON, no device access or verdict rewrite. test_host.py includes pre-/post-copy expiry, tentative-publication abort, backwards/zero clock, no false completion/credit debt, neighboring queued copy retention and exact accepted brackets. Brackets mark native PDU acceptance, not original SDU collection, air success, peer delivery or calibration. Ordinary build/flasher/campaign effects unchanged. See docs/ws63_audio/native-tx-acceptance.md; raw data stays in artifacts/.

Checked TX copy: audit_iob_abi.py NEW --tx-copy-only --rom SAVED_ROM --layout-elf ELF retains one original ACB TX-write object (default retained abi-native-tx-r1 object, optional --acb-object), checked against the pinned archive, plus ROM memcpy_s and actual ELF veneer/libc. Requires Python3/local SDK binutils; writes only a new artifacts/ws63-audio directory, never flash/reset. build_audio.py --pcm-tx-checked-copy is limited to explicit secure aligned1440B sessions, preserves byte-copy default and retains linked-copy witnesses. Existing flash/campaign tools retain their documented device/reset effects; both manifests must agree. phy_evidence.py RUN checks quiet owned TX_COPY_SCOPE, keeps UNCONFIRMED/full_acceptance=false and original control result. Host tests model partial failures/canaries/ownership; not ROM/bus evidence. See docs/ws63_audio/native-tx-copy.md for exact commands, hashes and budget limitations.

Owned T-side TX clock timeout: append --pcm-tx-clock-fallback to the existing
retained-source, strict RX Controller-copy BODY build command. The default is
off and both board manifests must agree. The local SDK outputs ELF, signed
firmware, manifest and tx-timeout-clock-link-audit.json under artifacts.
The offline periodic BODY and round review tools check retired UART totals
and the T-only bounded copy prefixes. Local publisher acceptance and formal
peer delivery have separate results. Build and analysis have no device
effects. Use the existing documented flash and campaign commands for hardware.

SDU collection phase: audit_service.py NEW --tx-collection SAVED_NORMAL_RUN reuses accepted TX_STARTUP/TX_ACCEPT and real RX_TASK_CAPTURE/reference records, never builds/flashes/resets. Requires Python3, pinned local standard and immutable normal campaign/build snapshots from the audited d4ec3f5d single-SDU/PDU boundary. Verifies manifest/signed/source hashes and exact native/stream ownership, uses actual counter origin/accepted instant and deterministic preceding/following capture selection; outputs a new artifacts/ws63-audio JSON with conditional reference windows. evidence_integrity_pass is NOT clock calibration, actual collection/A-R/AUTO execution or PCM delivery acceptance; physical_bound_verified/execution_authorized/full_acceptance remain false. Existing --host-build [--business] modes retain their discrete-model checks. Host native_tx_exact_group_model covers the new private future/current/missed-target queue primitive; no production collector or new advertised mode. See docs/ws63_audio/tx-sdu-collection.md for commands, source pins and remaining resource/timing work.

Conditional complete-SDU collection / Host r1 experiment
------------------------------------------------------
build_audio.py --pcm-service-timing is an isolated checked-copy secure1440B/
10ms/PSK4M/first1/single3s fixture. A8/R6 and source phase2ms are experimental;
physical timing bounds remain unverified. Default behavior/capabilities do not
change. Build writes artifacts only; it does not flash/reset. Dependencies and
full commands/firmware hashes are in docs/ws63_audio/service-timing.md.
service_timing_evidence.py is a shared library invoked by build_audio.py for
actual final-ELF call witnesses and by phy_evidence.py RUN for saved campaign/
UART checks. Outputs service-timing-link-audit.json and per-board service_timing
plus service_timing_pair_observed in the separate PHY JSON. Offline audit has
no device I/O. It independently reconstructs task windows and joins actual
owner/ticket/counter, not adjacent records. Host dispatch is distinct from
formal app SAMPLE capture; PCM CRC and consumption stay independently checked.
Original control-result FAIL, TX UNCONFIRMED and all M0-M5 gates are preserved.
Test: PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence
Use existing control_campaign.py only on idle authorized boards; it nRESETs
and starts firmware. Do not run multiple SDK builds against shared output.

For failed normal-epoch selection, the explicit service-timing fixture also
keeps partial observations under failed_capture.service_timing. It never admits
the boot as a normal lifetime or changes aggregate FAIL. Missing fault-epoch
source/callback records stay missing. stack_audit.py now includes actual timing
adapter frontiers; unresolved local-thunk SP remains unknown, never an entry-sum
peak. Inputs are saved build/campaign artifacts; no device I/O.

Conditional timing builds now gate heavy raw/radio/ledger dumps until the
existing final security-retirement RX-event report hook and media_quiescent.
The default profile keeps its old reporting policy. build_audio.py additionally
checks six actual cold-return/terminal-setter witnesses with
service_timing_evidence.linked_deferred_reporting. Requires final linked.asm and
symbols.txt; emits deferred-report-link-audit.json, no device I/O.
LATE_REPORT_SCOPE measures this board's terminal printing interval, not PCM or
peer latency. Models/link success do not settle the prior RELEASE timeout.

Bounded runtime wake/rejection budget observations
------------------------------------------------
The isolated --pcm-service-timing build now records first16 actual timer firings
and first4 adapter rejections; new manifest pcm_wake_budget_audit is explicit and
paired. No new payload pool/credit or RF/clock/callback policy is introduced.
wake_budget_evidence.py is reused by build_audio.py (final call/jump witnesses)
and phy_evidence.py RUN (saved raw samples, stage accounting, nominal cutoff
recomputation). Requires Python3 and retained build/campaign/UART inputs; offline
steps do not flash/reset. Emits wake-budget-link-audit.json or separate PHY JSON
with wake_budget/rejection_pair_observed, leaving original control-result intact.
Run PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence.
Use test_host.py for the actual C work/deadline models; new behavior is not
verified by synthetic UART alone. Details/commands/hashes:docs/ws63_audio/wake-service-budget.md.

Pinned original/current radio math comparison
--------------------------------------------
audit_radio_math.py NEW independently compiles exact8fde50e6 and current radio/
collection/periodic sources with THEIR OWN complete original/current header trees.
Selected math type/prototype/constants/result declarations must match;199 compiled
size/alignment/member checks must pass before cross-calls. Unrelated public APIs
are explicitly outside this selected ABI claim. No shared current periodic parser
is used by the reference. The ASan+UBSan harness runs100000 radio vectors/500000
comparisons plus200000 periodic budget/identity vectors/400000 comparisons, using
full39-bit counters and encoded width/wrap/failure-output boundaries. Sources,
aliases, commands, outcomes and hashes stay in artifacts/ws63-audio/NEW.
Requires Python3, Git and Clang; no device I/O/reset. Failure returns1, archived.
linked_math retains RV32 radio/collection zero-rate witnesses. New
linked_periodic_math uses exact ELF FUNC ranges and the required-PDU load/BN1
branch to verify bypass of both64-bit helpers, full-width fallback arguments and
u32 normalization by125. Unsupported compiler forms fail closed. build_audio.py
invokes both for service-timing builds. These are instruction/CFG witnesses, not
cycles, physical clock calibration, native multi-SDU support or M0-M5 acceptance.
Python counterexamples: PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit
Current update:docs/ws63_audio/periodic-identity-cost.md; original radio benchmark
and its archived tools/results remain in docs/ws63_audio/radio-math-cost.md.

Exact runtime budget reconciliation (offline)
--------------------------------------------
wake_budget_evidence.py RUN --phy PHY_JSON joins the first4 exact source tickets
and first16 actual wake tokens on each board. It reports source generation,
public/native submission stages, remaining collection cutoff, local r1 deadline
decomposition and other callbacks crossing that due time. It never matches by
adjacent events or equates a local TX ticket with an RX SDU. Missing exact-prefix
matches remain null. Overlapping wall intervals are not added twice or called
CPU execution, RF collisions, cross-device latency or future worst-case bounds.
Requires Python3 and retained campaign/UART plus a phy_evidence.py report for the
same explicit service/wake builds. Campaign/selected-UART provenance and native
geometry must match. JSON goes to stdout; exit0 means bounded metadata integrity
only, not PCM/goal acceptance. No firmware build, flashing, reset or device I/O;
original control-result and PHY reports are unchanged. Example:
  python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > artifacts/ws63-audio/RUN.phy.json
  python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json > artifacts/ws63-audio/RUN.runtime-budget.json
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence
Evidence/limits: docs/ws63_audio/radio-slot-budget.md and radio-math-cost.md.

Conditional source phase budget experiment
-----------------------------------------
build_audio.py adds --pcm-source-budget ONLY with the existing isolated
--pcm-service-timing secure1440B/first1/3s configuration. Both nodes need the same
explicit version2 timing policy. It derives the local source phase from accepted
collection and opposite-direction RX deadlines plus DECLARED job/handoff inputs;
it does not select/advertise a new wireless mode or prove a Host/clock bound.
Source due->owning Host callback exit is the job interval, including wake/queue
and preemption, not pure PCM generation time. No cache/deadline/credit increase.
Build writes frozen source/ELF/firmware/map/link witnesses to artifacts; no device
I/O or reset. Existing serial_flash/control_campaign remain the explicit device
steps. Offline phy_evidence and wake_budget_evidence validate the receipt by
independent grid enumeration and exact source/token joins, retaining original
FAIL/UNCONFIRMED. The latter separately flags observed jobs above the declaration.
The historical audit_radio_math.py source-phase version allowed only pinned
additions and compiled both instances with original headers. Its frozen artifacts
remain reproducible. The current tool instead compiles independent header/source
families and checks the selected ABI plus actual compiled layouts, as documented
above. New phase APIs remain outside the original five-function comparison.
Dependencies/commands/hashes/boundaries: docs/ws63_audio/source-phase-budget.md.

Actual source/Host job budget (2026-11-05)
-----------------------------------------
build_audio.py --pcm-source-jobs requires --pcm-source-budget and all existing
isolated service-timing flags. Records EVERY source attempt on its executing
Host post (including ordinary/retirement-triggered work), aggregate job counts,
maxima/overruns, first4 metadata only. No per-frame UART, allocation or ISR app
logic; adds2 TCXO reads per post. Cold report waits for actual callback return.
The declared3ms is a policy, not a verified processing/clock bound or AUTO proof.
Same source/RF/cache/credit/deadlines; matching typed bool required on both builds.
Build freezes source/ELF/firmware/link audit under artifacts; no device access.
Existing serial_flash.py/control_campaign.py explicitly flash/reset/run devices.
wake_budget_evidence.py RUN --phy PHY_JSON adds direct_source_jobs only for the
explicit new pair. Reconciles ALL attempts with public totals; exact raw first4
join by stream/index/ticket, never adjacent IRQ. Integrity can pass while the
observed3ms budget fails, including overruns AFTER raw sample capacity. No change
to historical verdicts/missing wake joins. Uses Python stdlib, existing manifests
and raw UART only; does not change devices/files or historical result JSON.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence
Full commands, memory/stack boundaries: docs/ws63_audio/source-host-job-budget.md.
Same-due tokens are one callback ONLY with identical post+Host entry+Host exit.
Keep all token IDs; unique token/timer scalars remain null when ambiguous. RX
timer intervals are reported per-token, never pick the convenient one. Different
posts/intervals still fail closed. Preserve old failed JSON; write a new report.

R1 failure scenes after the prefix (2026-11-05)
---------------------------------------------
build_audio.py --pcm-r1-failures requires the actual source-jobs/service budget
candidate. Adds first4 real timing failures across the parent owner lifetime,
all counts/omission, atomic timer/current Host snapshots after failure. No new
PCM queue or changed expiry/LOST semantics. Explicit mode reads current enqueue
times after the original16-event prefix; adds2 TCXO reads/post and1 per captured
failure. Build/host tools write artifacts only, never flash/reset devices.
wake_budget_evidence.py RUN --phy PHY_JSON adds r1_failures for a matching typed
pair. Distinguishes empty/unexercised trace from valid failure evidence. Latest
timer is NOT its cause: derive stages only for exact stream/due/time matching,
retain snapshot gaps, enqueue-in-progress and foreign callback unknowns. Uses
Python stdlib, raw UART/manifest/PHY; leaves original result files unchanged.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_r1_failure_evidence
Device steps remain serial_flash.py/control_campaign.py and DO flash/reset/run.
Full ownership, constraints and commands: docs/ws63_audio/r1-failure-budget.md.

Relay service interval diagnostics (2026-11-05)
----------------------------------------------
build_audio.py --pcm-relay-budget requires the isolated --pcm-r1-failures pair.
Adds bounded actual kernel priorities, notify before/after and EventRead
before/after samples frozen into each owning post. No priority/timing/RF/cache
changes; diagnostic clock/getter overhead has no measured bound yet.
relay_budget_evidence.py is shared by build and wake_budget_evidence, not a
second campaign entry. Stdlib Python, original manifest/UART/linked asm only.
Ordered exact owner/due/post intervals do NOT prove wake cause or scheduler-only
delay. Timeout/old wake/later timer stay unknown; empty failure trace unexercised.
Commands: existing build command + --pcm-relay-budget; existing offline command
  python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy PHY_JSON > NEW_JSON
  python3 -m unittest discover -s tools/ws63_audio -p test_relay_budget_evidence.py
Build/host write artifacts, no device modification. Existing serial_flash and
control_campaign explicitly DO flash/reset/run devices. Historical verdicts are
untouched. Detailed memory, stack, evidence: docs/ws63_audio/relay-service-budget.md.

Due RX service in the owning Host (2026-11-05)
--------------------------------------------
build_audio.py --pcm-due-service adds one bounded normal channel/core due pass.
Default --pcm-due-service-stage tail retains the historical after-source comparison;
--pcm-due-service-stage entry services held due RX before bulk Host control polls.
Entry refreshes the clock AFTER the preemptable query and leaves timer rearm to
the normal endpoint poll later in the SAME callback, including source alignment.
Optional --pcm-due-priority requires entry and paired version1 manifests. It
uses the SAME native lifetime with RX queue budget0, then terminal/security/
sync/parent guards and original timed SDU delivery, followed by normal public
Host poll. The regular full queue/control/TX poll remains later in that callback.
No new RX borrow/free, TX collection, source generation or cold reports occur in
the priority pass. DUE_PRIORITY_SCOPE counts real attempts/valid/late/incomplete
separately; neither runs nor a metadata pass is audio success or a WCET bound.
2c18fbb0 two-role short tests still had G late12/10; this v1 remains isolated,
not a promoted default or proven latency fix. Read the retained hardware results.
The ELF audit retains actual zero-budget calls and shared lifecycle edges for
owned construction, live translation and crypto retirement. Isolated uncalled
helpers cannot satisfy those checks. See docs/ws63_audio/held-rx-priority.md.
Requires paired relay/source/service flags; entry also requires owned RX notification.
No source retry/loop/ISR application or
changed RF/deadline/cache/credit/priority; STOP/security/sync checks retained.
Uses existing build/serial_flash/control_campaign and wake_budget_evidence
commands. Build and offline analysis only write artifacts; serial_flash and
campaign DO flash/reset/run devices. Python stdlib/SDK dependencies unchanged.
The runtime report adds counters, not accepted frame counts or a bound proof.
Run: original complete relay build command + --pcm-due-service --pcm-due-service-stage entry
Test: python3 -m unittest discover -s tools/ws63_audio -p test_relay_budget_evidence.py
Detailed contract, evidence, memory, reproducibility: docs/ws63_audio/due-service.md.
Optional --pcm-due-after-source adds a SECOND bounded held-due check after
normal endpoint source work and actual flush. Requires the explicit entry+
--pcm-due-priority candidate; default off, paired typed manifest
pcm_due_after_source_version=1. Both passes call the SAME owned worker; no
source retry, wait, ISR application work or relaxed deadline. Entry still does
not rearm; after-source refreshes the absolute next source/RX/playout wake only
after completed initial alignment, and cancels on STOP. Failed cancellation
must not be reported as successful retirement.
DUE_SERVICE remains entry-only; DUE_AFTER_SOURCE carries separate counters,
and the private priority scope must reconcile with BOTH passes. No-attempt is
unexercised, not delivery. rearms/cancels count successful API returns, including
same-target/already-inactive idempotence; they are not hardware start/stop counts
or PCM success. The separate native deadline ledger retains arms/tokens/stops.
The existing wake_budget_evidence.py RUN --phy FILE
parser and stack_audit.py BUILD NEW_OUT reuse exact owner/generation and actual
ELF common-worker call edges; arm/cancel/private/public are separate stack
frontiers. Same Python/SDK/compiler/CMake dependencies and artifact outputs.
Tests: test_host.py NEW --sanitize [--pool-1440], unittest test_relay_budget_evidence,
test_stack_audit, test_pcm_profile and test_control_campaign with PYTHONPATH set
to tools/ws63_audio. These offline commands do not flash/reset; serial_flash
and control_campaign remain the device-mutating interfaces. Full firmware
flags/source/ELF/map/hashes and replay evidence are documented in due-service.md.

Accepted-wire radio catalog resolution (2026-11-05)
-------------------------------------------------
No new CLI/profile switch. Current build_audio service-channel builds use the
shared catalog oracle for profile geometry AND native translation; the accepted
fields choose the installed existing GFSK1M or opt-in PSK4M/MCS10 association.
Fixed service peer/configuration policy stays strict. This is not runtime AUTO
or arbitrary MCS negotiation. test_host runs the same-image PSK/GFSK/PSK native
installation model, both roles and corruption/mixed-direction rejection.
  python3 tools/ws63_audio/test_host.py NEW --sanitize
  python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
  python3 tools/ws63_audio/stack_audit.py BUILD NEW_AUDIT
Inputs: versioned accepted wire/catalog and existing build configuration.
Outputs: existing artifact manifests, stack/memory paths, ELF/map/firmware.
These commands only build/test/analyze files, using current CMake/Clang/SDK;
serial_flash/control_campaign remain the explicit flash/reset device tools.
See docs/ws63_audio/radio-slot-budget.md for exact tuple/ABI and untested limits.

Owned RX publication notification (2026-11-05)
---------------------------------------------
Formal component now signals the existing fixed event AFTER successful bounded
copy, queue publication and descriptor release. No new CLI capability switch.
No enqueue/heap/application ISR logic. RX_WAKE is a separate global signal
ledger, included in combined TX_WAKE total but never counted as TX completion.
Existing build_audio (manifest pcm_rx_notification_audit), serial_flash and
control_campaign entry points are reused. This revision is paired strictly.
  python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy PHY_JSON > NEW_REPORT
  python3 -m unittest discover -s tools/ws63_audio -p test_pcm_session_evidence.py
Parser checks raw queue/signal accounting and preserves old reports without the
new tag. Uses Python stdlib/current manifest/UART; offline only. Build/tests
write artifacts; serial_flash/campaign DO flash/reset devices. No quality or
latency acceptance from notification counts. Details: docs/ws63_audio/rx-task-wake.md.

Parked task identity and queue ABI investigation (2026-11-05)
-----------------------------------------------------------
Existing cross-GDB/stack_audit provide offline ELF FUNC and type evidence;
existing OpenOCD handles the one-off bounded read. No new capture entry point.
The retained per-ELF read.tcl checks the actual array/count and validated name
pointers, then reads three64B TCB headers and32B names. It HALTS and RESUMES the
selected idle board, with no reset/memory write; exclude the pause from PCM runs.
  openocd -s LOCAL_OPENOCD_DIR -f jlink.cfg -c 'adapter serial SERIAL; set WS63_FLASH 0' -f ws63.cfg -f NEW_READ.tcl
Use a NEW artifact directory and a matching running ELF; private kernel getters
here use108B/+52, unlike the unrelated96B DWARF/RTOS layout. No automatic RTOS
mode was enabled. Exact checked inputs, commands and raw output are retained in
task-identity-g301-20261105-r1/r2. Full interpretation and boundaries:
docs/ws63_audio/relay-service-budget.md. These are identities, not a time trace.

Host business review (v2; shadow only; v1 retained-log compatibility)
  Normal service-channel OPEN reads actual reserved native TX capacities and RX
  occupancy, freezes configured PCM/accepted wire/parent, then runs the shared
  business/PHY/slot/parent/service budget on its owning Host. First4 reviews are
  printed only after channel retirement. No candidate is installed by review.
  Dependencies: Python3; existing ELF build/disassembler; CMake/Clang for models.
  Models: python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
  Parser/oracle counterexamples:
    python3 -m unittest discover -s tools/ws63_audio -p test_business_review_evidence.py
  After the existing campaign and phy_evidence.py report:
    python3 tools/ws63_audio/business_review_evidence.py RUN --phy PHY_JSON
  Input: retained campaign/UART and matching PHY JSON. Output: JSON on stdout,
  independent full-PHY, slot, parent/advance/guard and per-SDU conditional budget
  comparison. Version2 adds mandatory RADIO_TX_LEASE records: native and public
  TX pools are distinct; unknown retirement/take/public-completion bounds are
  NOT zero holds or resource proofs. The C periodic closed-interval calculator
  covers cross-group/FT holds; known-policy model shortages reject the candidate.
  Its6000 deterministic cases use independent explicit instance enumeration.
  Version3 adds RADIO_RX_LEASE and exactly three ordered RADIO_RX_POOL records
  per candidate. Native queue (all declared per-event arrivals, including
  retry/duplicates), periodic SDU slots and public sink buffers are independent.
  Arrival/return/residence bounds and COMPLETE same-epoch pool snapshots remain
  UNKNOWN on current device input. Partial occupancy0 never proves a full
  snapshot. Missing/duplicate/mixed-version records or fake fits are rejected.
  Known-policy C models separately reject a shortage in any RX layer; no RF or
  AUTO capability follows. Current build driver requires v3 selected ELF call
  edges for all three pool calculations/reports; old v1/v2 observation replay is
  retained. Same stdlib/CMake/compiler dependencies, input/output paths and
  offline commands above; no new device-mutating command.
  Build driver also retains business-review-link-audit.json and explicit
  manifest revision; mixed or mistyped paired revisions are rejected.
  These commands do not flash/reset/write a device. The separate serial_flash
  and control_campaign tools DO flash/reset as documented. Observation integrity
  is not RF capacity, verified task/clock bounds, leases, AUTO or goal acceptance.
  The link audit uses exact ELF FUNC bounds and narrowly checked local tail
  thunks (two invocations may share one physical jump); store/SP/link/branch
  counterexamples are rejected. No whole-CFG/ROM/WCET proof follows.
  No queue/credit/cache/deadline increase; see host-business-review.md and
  cross-group-resource-budget.md under docs/ws63_audio/ for scope and unknowns.

Pinned kernel response context (isolated diagnostic, v1)
  Add --pcm-kernel-context to an existing --pcm-relay-budget build; this does
  NOT change priorities, radio slots, deadlines, queues or caches. Builds check
  actual ELF FUNC boundaries, object sizes and selected global-load/offset
  instructions before accepting this kernel ABI. Unknown versions fail closed.
  Readout: python3 tools/ws63_audio/kernel_context_evidence.py RUN
  Input: retained campaign/UART and the exact per-board build paths recorded in
  campaign.json. Output: JSON with exact firing identity, capture bracket, task
  entry and optional expiry-head handler symbolization. Zero failures is marked
  unexercised; outside-ELF (including ROM) addresses remain unresolved.
  The reader performs no device operations. Capture runs in the real deadline
  IRQ as constant bounded metadata reads; reports are quiet task-only first4
  failure records. Never dereferences handler arguments or calls the handler.
  Dependencies: Python3, pinned SDK readelf, retained ELF/asm; models additionally
  require Linux MAP_FIXED_NOREPLACE and Clang PIE/ASan/UBSan for an owned SRAM
  address fixture (no physical/device memory mapping).
  Tests: test_host.py NEW --sanitize (also --pool-1440); unittest discover -s
  tools/ws63_audio -p test_kernel_context_evidence.py. A head may be before or
  after callback execution: this is not a callback-duration/cause proof.
  See docs/ws63_audio/kernel-response-context.md. Flash/campaign remain the
  separate explicit device-mutating tools documented above.

Task-switch timelines for response budgeting (isolated v1)
  Add --pcm-schedule-trace to the checked --pcm-kernel-context baseline. Uses
  LOS_TaskSwitchHookReg only when its single existing slot is empty; never
  chains/replaces a foreign hook. STOP/quiet reporting unregister only our hook.
  One fixed16-event rolling ring, first4 immutable failure snapshots, explicit
  parent/stream/epoch/ordinal and monotonic handles. No heap, task creation,
  priority/radio/cache/credit/deadline change or application logic in the hook.
  Quiet SCHEDULE_SCOPE/R1_SCHEDULE/SCHEDULE_FROZEN/SCHEDULE_SWITCH records are
  parsed by the existing kernel_context_evidence.py RUN command. Exact ELF ABI
  and final call edges are checked by build_audio.py; paired manifest revision
  is mandatory. No-failure and clipped-prefix results remain explicit.
  Two TCXO samples per observed switch and bounded16-event copies at failures
  have overhead. Hook stamps PRECEDE the actual architectural context switch;
  intervals include IRQ/context costs, not pure task CPU or callback duration.
  Models: test_host.py NEW --sanitize, also --pool-1440; new ownership/immutable
  ring tests and actual native-work failure-boundary model are included.
  Evidence tests: unittest discover -s tools/ws63_audio -p test_kernel_context_evidence.py.
  Tool reading is offline and does not flash/reset; device commands remain
  serial_flash/control_campaign. See docs/ws63_audio/schedule-response-trace.md.

IOB parameter labels (wire exchange v1, runtime owner v1 / scope record v2)
  Add --iob-parameters to an existing --service-channel build. Default is OFF.
  Build with build_audio.py NEW using the retained driver-command.json argv;
  build both nodes SERIALly. Inputs: current accepted PCM/wire/parent and real
  LLCP RX/ACK. Output: firmware/manifest under artifacts and bounded control-only
  IOB_PARAMETER_PACKET/IOB_PARAMETERS_SCOPE records. Paired campaigns require
  matching typed exchange/runtime-owner revisions (old missing runtime revision
  remains0 and cannot mix with1). Runtime peer requests own fresh2s deadlines;
  normal Host poll advances them after PCM. The private G request/take interface
  retains one local terminal receipt, with no new task/heap/PCM queue. Passive
  T completion requires no application result drain. Scope/packet printing is
  bounded to8 records of each kind per parent. This prepares immutable labels, NOT 0x25/0x26
  update installation, business AUTO, radio airtime success or PCM delivery.
  Cancellation retains control ownership until native quiescence; at most16
  newly defined tags per parent. Dependencies: existing Python3/SDK/compiler;
  host tests additionally Clang/CMake and ASan/UBSan.
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_control
  Building/testing/offline verification does not flash/reset a device.
  serial_flash/control_campaign DO modify/reset devices as documented above.
  See docs/ws63_audio/iob-parameter-update.md for evidence and untested limits.

  Offline OPEN packet comparison (not runtime or ISO-update certification):
  python3 tools/ws63_audio/parameter_evidence.py G_SELECTED_UART T_SELECTED_UART
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_parameter_evidence
  Inputs must each contain one already selected reset/boot, from the existing
  pcm_boot_epoch flow. The reader reuses business_review_evidence.decode_wire
  with a local zero-instant/tag-to-slot4 decoding copy; device bytes are never
  changed. It compares exact52B opposite-endpoint REQ/RSP bytes, actual counts,
  receiver-relative order, local generation/epoch and scope2 acceptance/ACK
  counters. It rejects malformed/missing records, origin other than OPEN1,
  mismatched bytes/counts/directions, and emits bounded JSON plus input hashes
  to stdout. It does not observe physical ACK/quiet independently, prove PCM,
  measure cross-board time or alter control-result.json. No hardware access,
  flashing or reset; dependencies Python3 and the existing local evidence tools.

  --iob-runtime-exercise additionally requires --iob-parameters and --pcm-session.
  It uses the same Host owner, waits for4 native TX returns and4 periodic RX
  deliveries, then500ms, and requests one new same-geometry tag per stream,
  at most2/parent. Eligibility retries stop after1s; the actual accepted request
  owns its separate original2s deadline. STOP/retirement is not bypassed. It
  neither changes radio parameters nor installs0x25/26. Fixed value records
  IOB_PARAMETER_EXERCISE/RUNTIME print once after real retirement, no PCM dumps.
  Use configs variant runtime_labels for both nodes; paired typed exercise1
  and runtime-owner1 are required. Host tests include exercise PCM continuation,
  STOP with control borrowed, clock/context and non-extending BUSY eligibility.
  Explicit offline observation (the default OPEN-only mode remains strict):
  python3 tools/ws63_audio/parameter_evidence.py G_SELECTED T_SELECTED --runtime-exercise
  This mode requires one OPEN plus two matching live-flow runtime transactions,
  G receipts, passive T, unchanged geometry and original deadlines. Activity
  counters are local software evidence, not RF ACK or source-to-sink timing.
  The CLI also requires the existing validated cycle-time2 records and joins
  each G receipt to that stream's actual first/last source times. Missing or
  mismatched windows fail; this compares only one local TCXO domain. Reported
  request-to-receipt intervals include Host/protocol waiting, not air-only RTT.
  The analyzer is read-only; build/reset/flash effects remain as described above.

  --iob-parameter-timing (defaultOFF) requires runtime exercise and cold-control
  reporting. Variant parameter_timing adds only this observer to runtime_labels.
  Stage0 encloses actual packet encoding+header/hex/newline printing, stage1
  encloses terminal scope printing, stage2 encloses the full original validation.
  Six fixed buckets distinguish no local media from TX-or-RX enabled. They keep
  calls/valid/invalid/saturation, min/sum and one owned maximum interval each;
  this is neither all-call history nor a distribution/WCET/Host-response bound.
  Max samples retain ISO epoch, stream, procedure sequence, tag, opcode, origin,
  media mask and actual result. Clock errors invalidate only observation; the
  underlying request/result/deadline/ownership path remains authoritative.
  Recording uses fixed storage without tasks, PCM queues, heap allocation or
  ISR application logic. Rendering occurs once at the existing retired-detail
  hook; the linked vendor formatter may transiently allocate for lines over its
  256B stack buffer, outside active media. The measured
  interval includes preemption, IRQ and timer-read overhead. No logging policy,
  cache, credit, radio timing or deadline changes occur in this selection.
  Explicit offline validation (six buckets plus existing runtime/source checks):
  python3 tools/ws63_audio/parameter_evidence.py G_SELECTED T_SELECTED --runtime-exercise --parameter-timing
  Invalid clocks, missing stages, saturation or inconsistent totals fail the
  observation; a BUSY/failed validation result remains a measured real result.

Periodic delivery causes and time semantics (v1)
  Existing --pcm-service-timing builds now carry
  pcm_delivery_semantics_version=1; mixed paired revisions fail before capture.
  No new radio/tolerance/cache switch. LOCAL public metadata separately records
  execution target/cutoff/pre-dispatch observation; reference_us remains mapped
  source generation only when calibrated. New quiet PERIODIC_PUSH_CAUSES and
  PERIODIC_DISPATCH_CAUSES distinguish fragments from SDUs, archived totals
  from a still-active epoch. RX_DELIVERY_REJECTED partitions the existing public
  validity gate; LOST/invalid frames remain failures, not successful app delivery.
  Each SDU also retains protocol tick/fine, conditional earliest/latest, mapping
  sequence and schedule epoch; kind1 is NOT a physical clock bound. First4
  R1_FAILURE_CONTEXT records preserve the same identity for failed admissions.
  Offline API (Python3, no device access):
    from service_timing_evidence import periodic_cause_observation
    result = periodic_cause_observation(uart_bytes, actual_parent_generation)
  Input: one retained per-board UART byte stream and explicit parent generation.
  Output: JSON-serializable ledger_consistent, errors, fragment/SDU totals and
  raw rows; full_acceptance always false. Missing old records remain unavailable.
  Do not add rejected last fragments and incomplete SDUs into one loss count.
  Test with PYTHONPATH=tools/ws63_audio python3 -m unittest
    test_service_timing_evidence test_pcm_profile test_control
  Host boundaries: test_host.py NEW --sanitize [--pool-1440]. Same compiler/SDK
  dependencies as above. Outputs go under artifacts. These commands never
  flash/reset; serial_flash/control_campaign are the separate device writers.
  See docs/ws63_audio/delivery-time-contract.md for time ownership, unknown
  physical error/dispatch bounds, unchanged drop policy and the remaining
  playout/planner/update milestones. No overall analyzer acceptance was relaxed.

Completion-based receive budget (isolated v1)
  --pcm-receive-budget requires --pcm-service-timing and excludes the old
  --pcm-playout-tracking and period-switch fixtures. Default remains OFF.
  QoS receive buffer is read from the accepted sink AP. v2 delivery metadata
  brackets software SDU completion; first/rebuffer play target uses its BEFORE
  endpoint + budget. Later Host arrival jitter cannot rebase the absolute axis.
  Conditional protocol interval tracking is NOT physical clock calibration.
  Bounded first4 RECEIVE_TIME records link real app callback to validated sink
  consumption; missing/zero/cancelled frames are never marked successful.
  Offline service_timing_evidence.receive_budget_observation(uart_bytes,
    actual_parent_generation, actual_stream_generation, period_us=10000)
  returns local witnesses, exceptions and cache ranges; full_acceptance=false.
  Inputs: retained per-board UART. Output: JSON-serializable observations.
  Python3 only for replay; existing SDK/compiler for builds, Clang/CMake and
  ASan/UBSan for host models. Test commands are the same as the preceding section.
  Build/test/replay do not modify devices; serial_flash/control_campaign DO
  modify/reset devices as described above. Paired manifests require matching
  pcm_receive_budget_version. See docs/ws63_audio/receive-budget-timeline.md.
  Formal read-only CLI (Python3; stdout JSON, caller chooses artifacts output):
    python3 tools/ws63_audio/service_timing_evidence.py receive-budget UART \
      --parent ACTUAL_PARENT --generation ACTUAL_STREAM --period-us 10000
    python3 tools/ws63_audio/service_timing_evidence.py periodic-causes UART \
      --parent ACTUAL_PARENT
  Exit0=local witness/ledger integrity, exit1=missing/not-exercised/failed witness,
  exit2=input/argument error. None signifies full PCM/RF/E2E acceptance.
Native preconstruction reference revision (2026-11-05)
  build_audio.py emits native_reference_precheck_version=1 for the service
  channel; control_campaign/pcm_profile require matching typed revisions on
  both nodes (missing historical field=0). Existing build/capture dependencies
  and device effects apply. PRECONSTRUCT_REFERENCE/RETRY are bounded quiet
  task reports, not PCM success. The original strict publication guard remains.
  Reproduce models: python3 tools/ws63_audio/test_host.py NEW --sanitize
  and add --pool-1440 for the large-pool model. Neither accesses hardware.
  SDK manifests contain source snapshots, linked guard/precheck call audits and
  hashes. See docs/ws63_audio/receive-budget-timeline.md; output in artifacts/.

Actual source and consume-return observations (2026-11-05)
  service_timing_evidence.py runtime-time UART --parent N --generation N
  reads SOURCE_RUN (last source stream) and CONSUME_RETURN (core lifetime).
  Python3, read-only saved UART -> JSON; no flashing/reset/device access.
  Exit 0=exercised local ledger, 1=missing/not exercised/inconsistent, 2=input
  error. full_acceptance=false: no continuous generation, RF, PCM contents,
  calibrated E2E or whole-goal verdict follows. Old reports are not rewritten.
  build/campaign pair pcm_time_observation_version=1; no new wireless option.
  See docs/ws63_audio/runtime-time-observation.md. Models use test_host.py;
  raw logs, firmware, hashes and indexes stay in artifacts/ws63-audio/.

Strict periodic BODY business review v5 (2026-12-17)
  Python 3, standard library. From the repository root, set RUN to a saved
  periodic campaign directory with its original campaign, builds and UARTs.
    PYTHONPATH=tools/ws63_audio python3 -B -c 'from service_timing_evidence import periodic_body_capture as replay; import sys,json; print(json.dumps(replay(sys.argv[1])))' "$RUN"
    PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_business_review_evidence test_periodic_body_psk4m
  Output is JSON on stdout. Replay and tests neither reset nor program boards.
  Use this periodic entry for v5. It binds both typed builds to the accepted
  wire, map generation, roles and per-direction bounds. RADIO_TIMING_RESULT
  now separates model feasibility from the local RX deadline. A poll_result
  of -3 means unevaluated and -4 means the declared callback bound is
  insufficient. Zero is conditional on the model. None authorizes AUTO.
  For BODY, check each direction at the group period against the smaller
  of its negotiated PDU and live limit. A fragmented demand at the only
  matching period retains the native rejection even on early budget failure.
  This is a necessary condition. UART replay still expects one actual
  period per direction and does not validate a switch to an alternative.
  Preserve the original v1 to v4 dispatch and archived quality verdicts.

Completion-origin business review v4 (2026-11-05)
  business_review_evidence.py RUN --phy RUN.phy.json independently reads the
  schema2/origin1 timing inputs and one absolute-axis phase envelope. Missing
  specified response/clock bounds are UNKNOWN, never measured zero or a passed
  service budget. Old review1..3/calculations remain distinct. Python3, saved
  campaign/UART/PHY/build -> JSON; read-only, no flash/reset/device mutation.
  Build/campaign pair radio_business_review_version=4 only with receive-budget
  owners. test_host.py covers declared model boundaries/resources, not RF/WCET.
  See docs/ws63_audio/business-receive-budget.md; raw outputs in artifacts/.

Host source phase v1 (2026-11-05)
  build_audio.py --pcm-post-phases is default OFF and requires source-jobs /
  r1-failures. SOURCE_POST_* and R1_SOURCE_POST add bounded task-only records;
  no changed deadline, PHY, credit or PCM acceptance. Four extra clock reads
  per normal generated frame; wall time includes preemption and probe costs.
  Python3 read-only replay of saved campaign/build/UART/PHY -> stdout JSON:
    python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
  Existing dependency/build/flash/campaign rules apply; replay and host models
  do not touch devices, flash/campaign modify/reset devices. Paired manifests
  require matching pcm_post_phase_version; old missing field is version0.
  Tests: test_host.py NEW --sanitize [--pool-1440]; Python tests in
  test_r1_failure_evidence plus existing wake/control/profile tests. Never
  infer pure CPU time, a WCET bound or RX SDU identity from a local TX post.
  See docs/ws63_audio/post-phase-budget.md for commands, scopes and limits.
  R1 offline local_source_context v1 reuses the versioned SOURCE_RUN parser to
  label observations before/at/after the local close marker. It is NOT protocol
  STOP admission/completion, the failed RX SDU's source, or a failure exclusion.
  Wrong/missing owners, bad clocks and missing close remain explicit UNKNOWN /
  CLOSE_NOT_OBSERVED. Existing failure rows, totals and verdicts are preserved.

Formal STOP receive-admission fence v1 (2026-11-06)
  Formal backend binds the actual core/generation; STOPPING cancels only
  task-owned assembler copies. Native/SSAP STOP, TX retirement and credit remain
  separate. No new queue, changed r1/2ms policy or per-frame print.
  Paired pcm_stop_admission_version=1; historical missing=0. Quiet task output
  RX_ADMISSION_SCOPE is lifetime cancellation metadata, NOT delivery success.
  Python3, read-only UART -> stdout JSON, no device access:
    python3 tools/ws63_audio/service_timing_evidence.py receive-admission UART --parent N
  wake_budget_evidence.py RUN --phy PHY also checks declared v1 records.
  Exit0=local ledger, exit1=missing/inconsistent, exit2=bad input; no M0-M5 pass.
  Tests/dependencies: same test_host.py ASan/UBSan and service/wake/profile tests
  above. Existing build/flash/campaign effects apply. See
  docs/ws63_audio/stop-admission-fence.md for ownership and verification scope.

  Revision2 adds atomic core STOP acceptance brackets/identity, separate from
  cleanup time, plus bounded STOP_CANCEL samples and exclusive timing relations.
  STOP_ACCEPT is core-lifetime last-stop metadata, not parent/protocol completion.
  The same receive-admission CLI auto-detects v1/v2; campaigns enforce the paired
  declared revision. Invalid/cross-boundary clocks remain UNKNOWN; late_ready
  retains missed deadlines preceding STOP and is a subset of cancellations.
  Replay/tests stay read-only; no changes to PCM/r1/2ms/PHY/cache or device effects.

Before-source due service v1 (2026-11-06)
  build_audio.py --pcm-due-before-source is default OFF; requires the isolated
  after-source/entry/priority chain. One same-worker due pass after normal Host
  work and before producer/control-clock work; no new timer or source loop.
  Paired pcm_due_before_source_version; DUE_BEFORE_SOURCE counters are separate
  from entry/after and must reconcile actual priority calls. Never count runs
  as PCM delivery or finite wall-time maxima as future response bounds.
  Same Python3/SDK/host-model dependencies and device effects as above; read-only:
    python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
  Add test_relay_budget_evidence to the timing/profile model test group.
  See docs/ws63_audio/due-before-source.md for order, evidence and repro commands.
Task-only public RX dispatch v1 (2026-11-06)
  build_audio.py --pcm-rx-task-dispatch is default OFF; requires channel-due and
  receive-budget. After normal copy/admission, only the registered Host task in
  steady state reuses the session/security/STOP gate and the same core RX worker.
  No TX/control/sink/notify work in the new entry; normal full poll remains.
  pcm_rx_task_dispatch_version and RX_TASK_DISPATCH are strictly paired; counts
  are a core-lifetime subset, not successful content/RF/consumption or WCET.
  relay_budget_evidence audits the actual FUNC-bounded bridge (duplicate received
  names resolved by call); wake_budget_evidence consumes RUN+PHY and emits JSON.
  Dependencies: existing Python3/ELF tools, SDK; CMake/clang for host models.
  Audits/models/build do not access devices. serial_flash/control_campaign do
  flash/reset/run the authorized application partition. Inputs, outputs, repro
  commands and unfinished limits: docs/ws63_audio/host-rx-task-dispatch.md.

Host channel delivery checkpoints v1 (2026-11-06)
  build_audio.py --pcm-channel-due is default OFF and requires the existing
  entry/priority chain plus --pcm-controller-clock-use. It adds two bounded
  SAME-owner held-RX checks around normal native polling, before TX collection.
  No change to wire/r1/2ms/playout/credit. Typed paired pcm_channel_due_version
  and two separate quiet CHANNEL_DUE_SCOPE rows keep legacy due counters intact.
  relay_budget_evidence.linked_channel_due checks actual ELF FUNC/call/CFG order;
  wake_budget_evidence reads RUN and its PHY JSON and emits offline observations.
  Dependencies: existing Python3/ELF tools and SDK; host models use CMake/clang.
  These audits/tests do not flash/reset devices. build_audio builds only;
  serial_flash and control_campaign DO flash/reset/run the authorized devices.
  Repro commands, inputs/outputs and unfinished boundaries:
  docs/ws63_audio/channel-delivery-checkpoints.md.

Owning Host stage at actual R1 failures (default OFF)
----------------------------------------------------
build_audio.py --pcm-host-stages requires --pcm-r1-failures and keeps the same
four owned failure slots. One TCXO per phase boundary, current Host/post only;
no new PCM queue, notification, priority, r1/cutoff or playout change. Version1
must match in both manifests. wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
reuses actual failure identities; missing/late phase stays UNKNOWN, not RF loss
or callee CPU. No-failure policy alone is not exercised timing evidence.
Inputs: SDK/FP105, existing ELF/map/raw UART/campaign and Python3; outputs: new
build/analysis paths under artifacts. Build, models and offline analysis do not
operate devices; serial_flash DOES flash/reset, control_campaign DOES reset/run.
See docs/ws63_audio/host-failure-stages.md for commands, mappings and limitations.

Constructor-validated crypto identity cache (default OFF)
--------------------------------------------------------
build_audio.py --pcm-crypto-identity-cache requires secure PCM. It memoizes
only deterministic type1 syncword identity for one installed owner tuple;
every auth/cipher/native/SED check remains live. No key/IV/result caching.
Version1 pair declaration is required; phy_evidence.py RUN reads the quiet
same-parent CRYPTO_IDENTITY_CACHE ledger, not a security or PCM success flag.
Dependencies: existing Python3, SDK/FP105, raw campaign/ELF and host test tools.
Outputs: fresh artifacts build/analysis paths; no overwrite. Host tests wrap
actual identity entrypoints; target ELF also checks cold and live branches.
Build/models/offline tools do not operate devices. serial_flash DOES flash/
reset; control_campaign DOES reset/run. Commands, lifecycle and boundaries:
docs/ws63_audio/crypto-identity-cache.md.

Owning-Host due-guard timing (default OFF, version1)
--------------------------------------------------
build_audio.py --pcm-due-guard-trace requires --pcm-host-stages,
--pcm-r1-failures and --pcm-due-priority (and their existing dependencies).
It adds six TCXO boundaries only to an eligible, already-due held-RX guard:
after initial admission/query; after native control; after terminal query;
after security; after radio/parent gates; after periodic dispatch/callbacks.
The first boundary reuses the existing clock; the other five add one bounded
read each. IRQ/preemption, observer cost and callbacks remain in wall times.
No tolerance, r1, wireless, PCM, playout, credit or security gate is changed.

Quiet DUE_GUARD_SCOPE/R1_DUE_GUARD records retain at most the original first4
R1 failures, not every invocation. No hot printing, allocation or extra queue.
Clock/overflow errors remain visible. Missing, partial, older or differently
bracketed failures remain UNKNOWN, never matched by nearest time. Metadata is
strictly paired as pcm_due_guard_trace_version=1; undeclared rows are rejected.

due_guard_evidence.py is reused by wake_budget_evidence.py RUN --phy PHY_JSON;
it consumes existing selected-boot logs and emits separate guard observations.
It does not change old R1 verdicts or confer RF/E2E/steady-state acceptance.
Dependencies: Python3, existing build/analysis tools; SDK build requires vendor
compiler. test_due_guard_evidence.py supplies malformed/clock/ownership counter-
examples; test_due_guard_trace.c links the real service/assembler with modeled
device boundaries and retains legacy safety/STOP cases. Run test_host.py NEW
--sanitize and the corresponding Python unittest. All analysis/model commands
only write local evidence; build_audio.py builds but never operates hardware.
serial_flash.py/control_campaign.py are separate authorized device operations.
See docs/ws63_audio/due-guard-trace.md and held-rx-reacquisition.md for limits.

Control-phase held-RX checkpoints (default OFF, v1)
-------------------------------------------------
--pcm-control-due requires guarded entry due service/priority and Host stages.
Two calls run ONLY after complete LLCP polling and complete parent-auth polling,
while attached control stage8 is active. They reuse endpoint_due_pass and the
same session guard/public core. No new source generation, rearm, radio policy,
2ms cutoff, queue or credit. Idle/future targets do not run the core worker.
STOP/security/parent/sync gates remain; no checkpoint inside a partially
processed vendor operation or ISR. New CONTROL_DUE quiet rows (boundary0/1)
are per-endpoint generation and included in retired endpoint observations.

Matching pcm_control_due_version=1 requires pcm_host_stage_version=2; the
old first22 IDs remain, IDs23/24 identify after-LLCP/after-parent-auth checks.
Policy v1 remains sites22, v2 is sites24; R1_HOST_STAGE row layout stays v1.
Do not interpret a new site as an old SSAP/LLCP native callee or pure CPU.
Existing relay_budget_evidence.py and wake_budget_evidence.py parse paired,
bounded counts; undeclared CONTROL_DUE rows and policy mismatches reject.
The SDK audits real FUNC/CFG edges from completed phases to the shared guard.

Run test_host.py NEW --sanitize (also --pool-1440), and unittest
 test_control_due_evidence test_host_stage_evidence test_due_guard_evidence.
Models use real endpoint/core and modeled session/device timing; they do not
prove RF or deadlines. Builds/analysis do not operate devices. Authorized
serial_flash/control_campaign remain the separate reset/program/run steps.
See docs/ws63_audio/control-delivery-checkpoints.md for basis and evidence.

Relay phase intersections in the existing scheduler trace (analysis v1)
--------------------------------------------------------------------
Reuse --pcm-schedule-trace on the control-checkpoint candidate; no new kernel
hook, priority, PCM/radio parameter or ISR application logic. The existing
kernel_context_evidence.py RUN command now adds relay_schedule only when the
paired schedule version is declared. It joins exact R1 owner/post/timer and
same frozen ring; computes named local TCXO brackets for target/fire, fire/
notify, notify/wait sample, wait sample/enqueue, enqueue/Host, Host/failure.
Windows overlap and MUST NOT be summed. Wait return is the clock INSIDE wait()
before IRQ restore, not actual caller return. Timeout does not prove lost
notification; same event bit does not identify the wake cause. Selected-task
intervals include IRQ/context/observer cost, never pure task/callback CPU.
Wrong/other timer or unordered bracket stays UNKNOWN. A clipped16-event prefix
reports missing microseconds, never zero delay or a filled-in task identity.

No new command or devices: offline inputs are selected-boot UART, campaign and
exact ELF; JSON is stdout. test_relay_schedule_evidence.py covers full/clipped,
other timer, already enqueued, timeout, wrong owner/post and empty failure set.
The combined native_control_stage_with_busy_schedule_observer model reuses
real Host/context/lifecycle tests, preserving a foreign/busy observer boundary.
Build is read-only to devices; serial_flash/control_campaign remain separate
explicit reset/program/run operations. See docs/ws63_audio/relay-phase-trace.md
for exact paired build commands, observations and unverified boundaries.

Response-priority scheduling experiment (default OFF):
  build_audio.py --pcm-response-priority requires the existing secure control
  checkpoints and scheduler trace. Only schedule_loop and the audio relay are
  created at priorities2/3; default remains11/25. SWT0/BT1 and other task creation
  parameters are untouched. The existing coalesced slot, ISR notification,
  STOP/security checks, deadlines, buffers and credits are unchanged. Actual
  owner priority mismatches reject work, rather than silently using the policy.
  This is an experimental scheduler input, not an AUTO or latency guarantee.
  kernel_context_evidence.py RUN reuses exact ELF FUNC/argument CFG checks and
  initial/final RELAY_SCOPE priorities; synthetic counterexamples live in
  test_response_priority_evidence.py. Tools require Python3 plus the pinned
  SDK readelf for ELF checks. Outputs are JSON; these offline checks never flash,
  reset or change priority. build_audio.py builds only. Firmware deployment and
  control_campaign.py reset/experiment still use the separate documented tools.
  See docs/ws63_audio/response-priority.md for evidence and reproduction.

Remaining-playback budget models (no device access)
--------------------------------------------------
test_host.py NEW_NAME --sanitize [--pool-1440] compiles the existing
test_receive_budget/test_iob_service suites: strict reserve/equality, absolute
sequence windows, generation/epoch/STOP/radio/rebuffer/reentry and unchanged
ownership;50000 independent128bit vectors and301 service/cursor boundaries.
Dependencies: Python3, CMake, clang/ASan/UBSan. Inputs are checked-in C/H and SDK
headers; outputs/source/commands/tests.xml stay under ignored artifacts.
The private audio_backend_playout_window snapshot has no production consumer
yet and grants no lease or late-delivery permission. No new tool/CLI or paired
firmware policy flag is introduced; existing drop rules and acceptance stand.
See docs/ws63_audio/receive-budget-timeline.md for semantic and evidence scope.

Explicit complete-late component models (not installed on devices)
----------------------------------------------------------------
The same test_host.py command also runs test_late_complete: real periodic/core/
formal-RX/digital-sink code with modeled task clocks. Covers old-LOST comparison,
query-to-copy/dispatch races, slow callback, pool full, STOP, bad metadata, and
UNKNOWN query/clock errors retaining resources and cutoff evidence. v2 fixtures
are shared via tests/receive_budget_fixture.h. Dependencies/outputs are the same
as above; no flashing/reset/hardware acceptance. The default SDK still registers
the old receiver: production owner, paired flags and v3 quiet/evidence handling
must be added before enabling this policy in hardware campaigns. Existing v2
cause/clean/accounting tools must not be presented as new-policy acceptance.
See docs/ws63_audio/late-complete-policy.md for boundaries and reproduction.

Complete-late owner isolation (default OFF)
build_audio.py --pcm-late-complete requires --pcm-secure --pcm-receive-budget
--pcm-rx-task-dispatch --pcm-r1-failures and explicit --pcm-late-response-us H
--pcm-late-clock-error-us E. H is1..100000, E0..100000; declared budgets are not
WCET/calibrated clock bounds. Both manifests must match typed version/H/E;
control_campaign forwards and checks them before touching devices. Build/test
commands do not flash/reset. Actual deployment uses existing app-only
iso_probe/serial_flash.py and control_campaign normal reset/device operations.

service_timing_evidence.py receive-budget UART --parent P --generation G
--late-complete and periodic-causes UART --parent P --late-complete select v3 /
version2 cause semantics; no flag keeps old semantics. Read only, stdlib Python.
phy_evidence.py RUN reads manifests and the selected PCM boot epoch, adds a
separate late_complete local-policy ledger only for this mode. It never replaces
original content/deadline/overall acceptance. Single-PDU quiescent accounting is
not generic fragmentation, radio success or physical latency proof. Quiet logs
and existing first4 samples are required; no per-frame output/payload changes.

PYTHONPATH=tools/ws63_audio python3 -m unittest test_late_complete_evidence
covers typed pairing, campaign forwarding, ON/OFF parser boundaries, v3 windows,
kind4, invalid-SDU retirement and pinned ELF callback binding. No device access.
Details/commands/evidence/unknown bounds:docs/ws63_audio/late-complete-policy.md.

Late retained-copy retirement / split time witnesses
--------------------------------------------------
New --pcm-late-complete builds also declare pcm_late_retirement_version=1;
control_campaign requires a typed matching pair. No extra device flag or wire
capability is advertised. Quiet LATE_COMPLETE_RETIRE partitions actual core
copy exits; selected != actual consumer callback return != validated content
or timely playout. RECEIVE_TRACE_POLICY reserves the existing four time slots
as first2 ordinary / first2 v3 callbacks, with no per-frame printing. Parent,
generation, frame and sequence must match an actual nonzero-fill consumer.
phy_evidence reads these only when declared; old missing revision stays0.
service_timing_evidence receive-budget --late-complete reports captured late
consumption and actual-due minus grant-play differences without calling those
physical drift, E2E latency or all-frame upper bounds. Inputs/read-only outputs
and existing Python/SDK dependencies remain as above. audio_stats adds48B:
recompile all owners/callers together; do not mix old binary layouts.

Initial reset capture boundary (version1)
control_campaign now holds initial nRESET3s and drains/retains UART while an
assert marker is observed, before recording the new offset (>=0.5s observed
hold and>=0.2s observed quiet). Release/duplicate/missing/noisy evidence fails
closed; no automatic second reset. Logs, receipts and all pre-boundary bytes
remain in artifacts. This is a host collection boundary, not a physical edge
or USB latency bound. secure_pcm_evidence checks version1 receipts/reset logs;
old version0 and all post-boundary failures keep their strict predicates.
Fault-injection hold remains100ms. Campaign uses selected J-Link resets and
exclusive UART access, but does not flash. Python3/pyserial/OpenOCD and the
existing authorized pair are required. test_control adds no-device negative
models; details and the retained failed capture are in late-complete-policy.md.

Bounded late sink / frozen schedule association
kernel_context_evidence.py RUN adds late_sink_schedule only for declared
pcm_late_retirement_version=1. It reuses the validated same-input receive-time
and relay/ring observations, matching parent, generation, SDU low16 and exact
target; no nearest-time fallback. Missing first-four coverage stays UNKNOWN
(joined may be smaller than captured); a matching invalid record rejects.
Overlapping phase windows are not additive CPU/wake-causality/WCET/E2E bounds.
Read only, stdlib Python plus existing ELF inspection tools; no flash/reset.
test_kernel_context_evidence covers identity/target/status and invalid-input
counterexamples. Source models are not hardware timing acceptance.

Ready-aware TX source flush (default OFF)
build_audio.py --pcm-tx-only-flush requires secure PCM session, source budget /
jobs / post phases and task RX dispatch. Paired typed pcm_tx_flush_version is
forwarded by control_campaign. This retains normal session/security polling,
control/watchdog/TX ownership and ready RX/sink/sync fallback, with no retry,
retarget, extra queue or period/cache change. build/test only write artifacts;
existing serial_flash and control_campaign write app/reset the selected boards.

service_timing_evidence.linked_tx_flush audits the actual ELF mode (ON versus
legacy OFF); phy_evidence adds tx_flush only when declared or a stray marker
exists. Marker matching is not CPU/timing/quality acceptance. Stdlib Python and
existing ELF/SDK tools; test_tx_flush_evidence is offline. Details, source
failure classification and repro artifacts:submission-wake-drain.md and
 tx-outcome-contract.md under docs/ws63_audio.

Native RX error signatures (PCM session schema v1)
New PCM session builds declare pcm_rx_status_version=1 and BOOT rx_status=1.
No new flash/reset entry: existing build_audio / serial_flash / control_campaign
apply. Counter lives in two native slots, counts only owned scheduled descriptors,
retains 8 DONE+native-mask signatures and explicit spill/saturation, not PCM/RF PER.
No new ISR clock, payload copy, queue, allocator or application callback. The quiet
retirement report writes RX_STATUS / RX_STATUS_BIN, at most 9 lines per install.

pcm_session_evidence.rx_status_observation is offline and reused by phy_evidence;
inputs are selected single-child boot bytes plus declared revision/owned native
handle/parent generation. Output separates observation_consistent from complete
signature coverage and unnamed per-bit lower bounds. No CRC/MIC meanings, trusted
error timestamps, calibrated latency or hardware acceptance are inferred.
linked_rx_status audits exact ELF phase/record and quiet report/getter edges;
build_audio checks report presence for PCM versus non-PCM. Stdlib Python and the
existing ELF tools only; test_rx_status_evidence has no device access. Repro,
source/firmware hashes, original outcomes and limitations: native-rx-events.md.

Exact-post Host marker history (default OFF)
-------------------------------------------
build_audio.py --pcm-host-history requires existing --pcm-host-stages,
--pcm-source-jobs, --pcm-r1-failures and --pcm-post-phases owners. It retains the
first32 existing clock samples per current callback, copying into the original
four R1 failure slots. Typed paired pcm_host_history_version=1 is required.
wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON adds validated same-post
intervals; IRQ/preemption/observer/caller tails remain included, not pure CPU.
Truncation, invalid markers and non-running snapshots keep unknown coverage.
Inputs: existing SDK/ELF/map/raw UART/campaign; Python3 and host CMake/clang.
Outputs: new build/model/analysis directories under artifacts. No new clocks,
PCM queues or timing-policy change; bounded copy cost is not zero overhead.
Build/models/offline tools do not access devices. serial_flash DOES flash/reset;
control_campaign DOES reset/run. Reproduction, costs and unfinished boundaries:
docs/ws63_audio/host-post-history.md. Test: PYTHONPATH=tools/ws63_audio python3
-m unittest test_host_history_evidence test_host_stage_evidence.

Retained-stream failure review (read-only analysis owner revision2)
  host_failure_evidence.py SELECTED_UART --build BUILD --parent P
  Input: exactly one already selected endpoint boot, plus the matching build
  manifest (timed-restart1/cycle-time2/receive-budget1/host-history1/R1 enabled).
  Dependencies: Python3 and existing local evidence modules. Output: JSON to
  stdout with both original owner-v1 results and an explicit owner-v2 review.
  No flash, reset, device access or input-file writes. Select the boot with the
  existing campaign/epoch tools first; the review is not firmware provenance.
  Revision2 requires both completed STOP windows and copy-retirement receipts,
  exact parent/stream/epoch/ordinal/post identity and observed/capture bounds.
  Missing/aborted windows remain unverified; older numeric generation alone is
  insufficient. Timer and local source context use each failure's own stream.
  Marker intervals are partitioned before target/target-to-cutoff/after cutoff;
  unknown prefixes and truncated tails stay UNKNOWN. They include preemption,
  IRQ and observer effects, not pure CPU or a verified planner H/clock bound.
  Original wake_budget CLI/default APIs and control/PHY quality gates remain
  unchanged. Observation integrity is never successful PCM/E2E/M0-M5 acceptance.
  Test: PYTHONPATH=tools/ws63_audio python3 -m unittest
    test_retained_failure_evidence test_r1_failure_evidence test_host_history_evidence
  Evidence, correction and commands: docs/ws63_audio/host-post-history.md.

Absolute deadline replacement audit
----------------------------------
audit_timer.py BUILD NEW_NAME --absolute-rearm reuses the pinned ROM and packed
patch checks, then checks stop/refresh/start call sites inside the exact sized
ws63_native_deadline_at FUNC. Adjacent data/functions cannot supply a missing
sample; the old one-clock image is an expected negative. This is call-site
order evidence, not complete CFG/dataflow, install accuracy, IRQ/Host WCET or
hardware acceptance. State/ownership are tested by test_native_deadline.c.
Inputs: existing ELF/bin, pinned ROM/config, bundled nm/objdump and Python3.
Outputs: new artifacts/ws63-audio/NEW_NAME with commands, hashes, disassembly
and result.json. It does not flash, reset or modify devices or vendor files.
See docs/ws63_audio/deadline-rearm.md for the regression and remaining scope.

Timed STOP/START submodule integration model
-------------------------------------------
test_host.py NEW --sanitize [--pool-1440] includes
"timed_public_core_service_restart_generation_and_credit": actual core/service/
periodic and receive-budget code executes two streams on the same modeled ISO,
including sequence wrap, stale events/grants, STOP fences and credit retirement.
Peer/coordinator/clock/native boundaries remain modeled. It does not unlock the
still-incompatible service-timing+restart/recovery device fixture or certify RF.
Inputs: repository C fixtures, existing CMake/clang/ASan/UBSan. Outputs: new
artifacts model source snapshot, commands, logs, JUnit and result.json; no flash,
reset or device access. docs/ws63_audio/timed-restart.md records reproduction,
the legacy restart total-source-window budget fix and remaining integration.

Per-stream timing/source/retirement observation (schema1)
--------------------------------------------------------
No new radio calculator or device fixture. Actual core/endpoint host coverage:
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
includes pcm_per_stream_time_and_retirement_scope (two roles/two streams;
normal consumption versus deliberate starvation, rollover, stale handles,
original generation, sample shares and explicit counter rollback).

Read-only independent ledger on ONE selected boot/endpoint lifetime:
  python3 tools/ws63_audio/pcm_restart_evidence.py UART.bin --expected-cycles 2 --receive-budget
Dependencies: Python3 standard library and existing sibling evidence modules.
Input: raw selected UART bytes, expected count from actual paired build contract;
omit --receive-budget for legacy plaintext cycles without completion metadata.
Output: JSON stdout, exit0 means observation consistency ONLY. Nonzero late,
expiry, zero fill and UNKNOWN causes remain failures in their original quality
criteria; full_acceptance and physical_bound_verified remain false. The legacy
restart_observation/content/wire and overall acceptance functions are unchanged.
Missing, duplicated, unversioned, mixed-owner, unfrozen and corrupt ledgers fail
closed. A zero-source stream has no invented actual source duration. New build
metadata pcm_cycle_time_version is typed and paired; missing old versions stay0.
No flash, reset, USB, firmware parameter writes or device mutation. Does not
validate native TX retirement/credit, normal wire exchange, RF causes or E2E.
See docs/ws63_audio/timed-restart.md (per-START/STOP schema and remaining gates).

Secure timed STOP/START candidate (explicit version1; cycle semantics2)
--------------------------------------------------------------------
Build adds --pcm-restart --pcm-timed-restart to the existing explicit secure
1440B/service-timing/receive-budget/v3/source-budget+jobs configuration, with
--pcm-duration-ms 3000 (per stream). All prerequisite/fault-mode checks remain;
this does not enable timed recovery or reconfiguration. Duration/capture budget
counts both source windows, not their measured spans. Build does not touch USB.

New cycle semantics2 takes the public counter baseline after accepted START
request, before backend execution; covers valid ingress while START is pending.
request_us is a task observation after request return/snapshot, not an exact
API linearization clock. start_us keeps the completed START-event observation.
Old semantics1 and legacy restart checks remain readable/unchanged. New paired
builds advertise2; mixed/boolean versions reject. To read a new legacy snapshot:
  python3 tools/ws63_audio/pcm_restart_evidence.py UART.bin --expected-cycles 2 --cycle-semantics 2
For the secure timed candidate, use its ACTUAL paired build contract:
  python3 tools/ws63_audio/pcm_restart_evidence.py UART.bin --expected-cycles 2 --node 1 --timed-native-build artifacts/ws63-audio/BUILD/manifest.json
Use node2 for the other application role. Input must already be one selected
post-reset boot; keep full raw/reset receipts separately. The tool checks
original native/RX identities, TX pause/take, cumulative periodic causes, normal
wire START/STOP replies, selected per-stream formal PCM witnesses and final
retirement ledger. Child-key install observations remain a separate result,
not proof of air cipher/MIC, secure reuse, calibrated E2E or M4/M5 acceptance.
Nonzero Host late/expiry/UNKNOWN and the original1s plaintext verdict remain
reported; observation_pass is only scoped consistency, full_acceptance false.
No flash/reset, native writes, ISR application work or radio parameter changes.
See timed-restart.md for the START-ingress negative and hardware limitations.

Paired counts and RX custody closure
-----------------------------------
The timed observer now additionally checks native RX queued/delivered/released,
Host gate/attempt partitions, archived one-PDU assembler totals, public pools,
per-cycle deltas, final END counters and single selected boot. Unsupported
malformed/duplicate fragment paths remain unknown; not a fragmented verifier.
It does not equate descriptor error count to missing SDUs or an air result.

After producing the opposite-role JSON with the command above, append:
  --peer-observation PEER.observation.json
The result contains board and pair sections. Pairing is EXPLICIT caller-supplied
normal START/STOP ordinal aggregates, not per-frame association. Source clocks
provide only their OWN first-to-last and first-to-close intervals; translating
one source clock origin leaves metrics unchanged (tested). No two-board clock
subtraction or E2E number. Reports full formal callbacks, local-target cutoff
excesses, sink callbacks, zeros and cancellations without changing quality gates.
Byte rate = formal valid PCM bytes / peer-source first-to-close observation;
this includes stream edges and is not PHY throughput or a worst-case guarantee.
Preserve the original control verdict and full raw/reset/build evidence.

Reproduce this reporter/profile/ownership regression (118 tests at this stage):
  cd tools/ws63_audio
  python3 -m unittest test_pcm_profile test_pcm_restart_evidence test_secure_pcm_evidence test_pcm_session_evidence test_rx_status_evidence test_pcm_stop_evidence
All six modules are host-only; no USB access, flash or reset. Keep the explicit
command alongside its log; a passing model does not override hardware FAIL.

Normal START completion and bounded phase observation (version1)
----------------------------------------------------------------
Current coordinator consumes the normal successful result, re-observes actual
owner state, and may enqueue completion in the SAME Host turn. It preserves
parent/stream/fault/ready/association/both-directions/pending-operation/security
gates. BUSY or a real cannot-execute response does not become success.
No change to r1, delivery tolerance, PCM bytes, queues or playout budget.

Explicit timed-restart builds additionally emit cold CYCLE_START version1 and
pcm_start_budget_version=1; pcm_start_commit_version=1 identifies the new PCM
coordinator. The existing timed-native-build reader selects this from the
paired manifest. Old missing versions stay0; new rows need explicit version1.
Metrics separate backend request, polls, request attempts/rejections, service
result consumption, observed directional readiness, completion enqueue and
public START event. Poll gaps include work and scheduling; result consumption
includes source_start and is NOT wire arrival. Not physical clock bounds/E2E.

Host model commands (no device access), default298/pool299 tests at this stage:
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
New start_commit_role0/1 cases exercise ready, sink-wait, reject, clock, parent,
stream, fault, stop and not-ready with real core/platform/coordinator and modeled
service. Frozen negative restores only the historical yield; both ready cases
must fail. Neither suite nor observation consistency is hardware acceptance.
Reporter regression command in the preceding section now runs119 tests.
See docs/ws63_audio/timed-restart.md for ABI/time semantics and evidence paths.

START observer boundary clarification from b0e2966b hardware
----------------------------------------------------------
CYCLE_TIME.start_us is endpoint.origin assigned INSIDE event_inner's START
branch, after EVENT output and stack checkpoint output; it is NOT callback
entry. Keep historical values/schema and the existing JSON metric name
completion_to_public_start_observation_us: this interval includes core dispatch,
callback prefix/reporting and setup. Do not label it solely wire, scheduler or
printf delay. Two-role finite hardware observes14.959..15.467ms here; no WCET.
The next implementation needs separate true entry/prefix measurements and
safe deferred reporting with original event timestamps, not retiming r1.
Current private first-RX deadline may precede that point. Original hardware
FAIL and unknown physical clock/error/E2E remain in separate evidence. See
start-commit-hardware-evidence-20261107-r1 and timed-restart.md for raw results.

Cold control comparison: copied occurrences, not live UART or protocol replay
----------------------------------------------------------------------------
Build: append --pcm-cold-control ONLY to the explicit secure timed-restart
configuration. Missing prerequisite rejects before build output. No flash/reset
in build_audio.py. Paired pcm_cold_control_version1 requires START budget1;
legacy missing0 remains the b0 hot-output comparison.

ws63_control_journal stores48 task-owned value records, no PCM/keys/heap. It
copies normal complete events, phase0..5 kernel snapshots and actual local/SSAP
START/STOP bytes. Flush requires actual core DISCONNECTED, channel released and
timer quiescent, once; it never executes protocol operations or frees resources.
Fault/disconnect/steady scopes keep their original behavior. Overflow/invalid
clock/foreign owner invalidates observation, not the original media outcome.

New control_journal_evidence.py is a read-only decoder used by the existing
pcm_restart_evidence.py --timed-native-build ... reader. Manifest selects1;
new blocks without explicit selection reject. It checks contiguous occurrence
metadata and exact canonical rows, bytes, ordinal/time/owner and final RELEASE,
then correlates CYCLE_START_HANDLER entry/stack/origin/return with actual core
completion. No two-device subtraction, physical error/WCET/E2E or quality pass.
Input remains one selected post-reset boot plus its actual build manifest;
keep original raw/reset offsets/control-result untouched.

Host models: test_host.py NEW --sanitize [--pool-1440], six extra cold journal/
stack/two-endpoint cases (304/305 at this stage). Dedicated frozen negative
restores hot EVENT output; both endpoint roles must fail. No device access.
Tool regression adds test_control_journal_evidence to the previous module list
(122 tests at this stage). See docs/ws63_audio/cold-control.md for evidence,
source boundaries, dependencies, saturation and untested hardware/recovery.
Cold ELF layout validation additionally uses test_service_timing_evidence:
  python3 -m unittest test_control_journal_evidence test_service_timing_evidence test_pcm_profile test_pcm_restart_evidence test_secure_pcm_evidence test_pcm_session_evidence test_rx_status_evidence test_pcm_stop_evidence
This runs155 tests at this stage, host-only/no device access. Explicit cold scope
can recognize one real report FUNC after totals are folded; original scope
still requires its prior layout. Require the endpoint caller and real STOP
snapshot call INSIDE the ELF function bounds; adjacent data cannot supply it.

Cold-control v2 (current --pcm-cold-control; v1 history retained):
  Manifest now selects2, requires the same explicit timed restart/START budget1.
  ws63_native_ssap_local_idle is a read-only local-queue/native-CS fence, not
  DLI retirement/RF ACK/peer receipt. Ordinary Host poll sends deferred replies.
  Journal emits at most one header / one metadata+value pair / END per call;
  BUSY yields to ordinary control progress. Final END repeats error counters.
  v2 decoder permits unrelated control BETWEEN atomic pairs; all old global
  failure, content, local-cutoff and resource checks remain. No device access
  in decoder/models. Builder compiles/packages only; control_campaign.py and
  serial_flash.py retain their documented device/reset effects.
  Test modules above now include v1/v2 separation, strict actual clone-call
  evidence, malformed/partial pairs and interleaved normal control. Host model
  adds cold_control_service_progress_fence (305 default/306 with1440B pool at this stage).
  See docs/ws63_audio/cold-control.md for the two original RELEASE FAILs,
  snapshots, source-only/native boundaries and outstanding hardware validation.

Pending START RX wake candidate
-------------------------------
Append --pcm-pending-start-rx only to cold-control2/timed-restart with guarded
entry/channel due. Builder compiles/packages; no device/reset operation.
Manifest pcm_pending_start_rx_version1 explicitly selects this policy; absence0
keeps the previous candidate. Same radio/PCM/r1/cutoff/playout/pools/credits.
Actual pending START generation owns the timer; no app RX before completion.
CYCLE_PENDING_RX arm_requests are accepted calls, not native arms or RF events.
coordinator_revisions copies exact build values into capture paired inputs;
older capture metadata remains unchanged, never infer a revision from UART.
pcm_restart_evidence.py --timed-native-build selects the new read-only decoder,
requires complete counters and real request/completion times; original quality
and failures remain. See docs/ws63_audio/pending-start-rx.md for contracts,
modeled boundaries, retained fixture failures and unverified hardware cases.
Current pending-start flag selects version2; explicit version1 remains readable.
v2 waits BUSY for the normal accepted-request -> next bind_media transition,
then still requires exact installed generation. Pending guard BUSY suppresses
core dispatch but reaches the common elapsed epilogue. Original v1 two-role
hardware failures remain in pending-start-rx.md; neither version relaxes RF,
content, local cutoff, playout or M0-M5 criteria. Tests include a real second
START pre-bind query and frozen old bind-order / busy-clock counterexamples.
CYCLE_PENDING_RX.empty in v1/v2 counts BUSY returns, including not-yet-bound or
not-installed states and missing held targets; it is NOT a native queue-empty
sample counter. v2 normal hardware queries368/arms0 do not cover early-arm or
pending guard-BUSY timing. Preserve this boundary when consuming observations.

Controlled START completion hold (explicit pressure fixture, not normal capability):
  Add --pcm-start-hold-node 2 --pcm-start-hold-us 25000 to BOTH paired build_audio
  commands for the existing pending2/cold2/timed-restart/guarded-R1 configuration.
  Requires existing SDK/toolchain/Python dependencies; reuses build_audio outputs
  (frozen source, manifest, ELF/map/signed image and link audits). Build/model/
  pcm_restart_evidence commands do not flash, reset or modify a device. Existing
  serial_flash/control_campaign DO flash/reset boards under their documented
  contracts. node2 effective25ms, node1 effective0; paired manifests must agree.
  After real protocol/security readiness only local START completion is delayed;
  original deadline, PCM, r1/2ms, buffers, radio and credits are unchanged.
  Analyze using pcm_restart_evidence --timed-native-build <actual-build>; version
  and hold settings come from that manifest. CYCLE_START_HOLD rows are cold output.
  observation_pass != early_rx_covered != quality acceptance. No hardware/E2E
  claim follows from models. See docs/ws63_audio/start-completion-hold.md for
  baseline counter scope, firing/sequence witnesses, commands and artifact index.

Pending RX tail ownership follow-up:
  Explicit pending2 builds with --pcm-due-after-source retain the same fresh
  pending target through that tail. An empty/ineligible target still cancels;
  streaming source rearm is unchanged. Build audit requires the actual tail->
  arm_pending_start_receive edge only when that hook is selected. No new flag,
  capability, pool, wire parameter, r1 shift or device operation is added.
  Host endpoint models now compile and call the actual after-source hook.
  DUE_AFTER_SOURCE.rearms counts streaming-source actions; pending arm requests
  remain in CYCLE_PENDING_RX (accepted requests, not timer IRQ/reprogram count).
  See start-completion-hold.md and pending-tail-evidence-20261107-r1 for frozen
  old-policy/ELF rejection, test-fixture failure and current software evidence.

AUTH execution budget (isolated observer, not a timing/safety capability):
  Add --pcm-auth-budget to an existing --pcm-secure build_audio command. It
  preserves normal AUTH/r1/deadline/PCM/queue policy; no START hold is required.
  Uses existing Python/SDK/toolchain dependencies; build/model/analysis do not
  flash or reset. Existing serial_flash/control_campaign remain the explicit
  device-changing tools. Paired manifests must match pcm_auth_budget_version.
  Reports two cold selected records and parent-lifetime confirmed-phase8 bins;
  phase8 also includes setup/cleanup. Eight new clock reads and observer effects
  are not certified WCET. t7 is after restore, BEFORE accounting, not function
  return. Max outer may belong to a different recorded call than max interior.
  Read-only analysis, using one selected boot from existing epoch tooling:
    python3 tools/ws63_audio/auth_budget_evidence.py SELECTED_UART --build BUILD --parent N
  Outputs JSON consistency, selected stage intervals and timing_complete;
  none is PCM/RF/E2E/full acceptance. No device writes. Invalid observations stay
  unavailable. Formal tests: PYTHONPATH=tools/ws63_audio python3 -m unittest
  test_auth_budget_evidence test_parent_auth_evidence test_crypto_identity_evidence
  test_control_due_evidence. Evidence and limits: docs/ws63_audio/auth-execution-budget.md.

Bounded idle-slot scan comparison (default OFF)
  build_audio.py --pcm-core-scan requires secure PCM, task RX and Host history.
  Paired pcm_core_scan_version=1; boot CORE_SCAN marker declares quantum4 and
  the unchanged8 TX/12 RX pool sizes. No capability/PHY/period/cutoff changes.
  TX states1/3 and RX state1 enter original per-slot code with its original
  lock key; skip at most4 inactive states before restoring between groups.
  Backend/application callbacks remain outside the lock. Selected work can
  extend the interval beyond the state scan; quantum is not a time guarantee.
  core_scan_evidence.observation is read-only selection metadata only; linked
  checks actual FUNC/clone edges, finite cursor/group/pool branches and the
  pinned lock primitives. Neither is PCM quality/IRQ-WCET/E2E acceptance.
  Dependencies: existing Python3/CMake/Clang/SDK; use normal test_host/build and
  stack tools. They write artifacts, never flash or reset. Only existing
  serial_flash/control_campaign operate boards under the standing authority.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_core_scan_evidence
  See docs/ws63_audio/core-idle-scan.md for key/borrow/STOP/interruption models,
  exact commands, OFF comparisons and the unverified hardware boundaries.

  --iob-retired-trace (default OFF) requires --iob-parameters and
  --pcm-cold-control. It copies actual current encoded control bytes and
  terminal counters into16 parent-owned value records (at most8 packets and
  8 scopes), bounded to1424B total; no PCM pool/credit/cache changes or task.
  Active capture has no printk/allocation/borrowed buffer. Old synchronous
  output remains the explicit control build. After media/control retirement,
  the existing retired detail hook prints the copied bytes/results in capture
  order, plus TRACE/ROW identities and overflow/invalid/saturation counters.
  No record can change protocol results or extend a transaction deadline.
  More traffic than retained capacity is an observation failure, not media
  backpressure. This finite trace is not a continuous UART/DMA logger.
  The existing formatter may allocate transiently while rendering retired
  long lines; heap peak and output duration are not bounded by capture cost.
  config pcm-secure1440-timed.json variant retired_trace enables the same wall
  meter as parameter_timing, with output=retired: stage0 is encode/copy and
  stage1 scope copy, not printing; stage2 remains the full live validation.
  Offline (selected, single-boot UART inputs; no devices modified):
  python3 tools/ws63_audio/parameter_evidence.py G_SELECTED T_SELECTED \
    --runtime-exercise --parameter-timing --retired-trace --retired-render
  Missing rows, loss, stale identities, early reporting or policy mismatch
  cannot pass this observation. Original PCM/latency/resource acceptance stays
  separate and unchanged. Build dependencies and flash/reset caveats above
  apply. Compare at60ms before testing40/30/20ms; no new buffer capability.

  Retired rendering v1 is now selected by --iob-retired-trace and declared as
  pcm_retired_render_version=1 in paired manifests. It renders each packet/
  control value with one printk call using fixed13/105-byte hex text buffers.
  Capture schema remains trace1. Legacy trace images have missing/zero render
  revision and no render header; omit --retired-render only for those images.
  New images require --retired-render in the independent reader. Mixed build
  revisions fail pairing. Complete non-CTRL vendor lines between copied rows
  may coexist; a split/malformed owned line still fails without repair.
  This reduces fragments at the existing cold exit, not synchronous UART wait,
  and does not certify global atomic output or IRQ/HSO serialization. Existing
  UART/thermal compensation/error paths, media capture, pool sizes, deadlines
  and the60ms control profile are unchanged. Some other long retired lines
  still use the existing formatter extension; no global heap/output bound.

Receive-cache profile v1 (isolated experiment, not a supported latency mode)
  --pcm-receive-cache-ms {60,40,30,20} selects one common profile for standard
  SSAP configuration/recommendation/validation, native adapter checks, initial
  and rebuffer playout, legacy local follower and BOOT. Default flag absence
  retains60ms. Requires timed restart, receive budget and retired trace; excludes
  arrival tracking. Only cache60/cache40/cache30 config variants are currently supplied;
  30ms now has finite alternating role-exchange observations, not acceptance;
  20ms has host models only. No queue/credit/radio/r1/2ms
  changes, no runtime cache-switch API. Recheck actual runtime resources normally.
  Paired captures require the same typed profile revision/value. Experimental
  ingress rejects a first-frame cache value inconsistent with the profile.
  Build both nodes serially with build_audio.py and the retained config args;
  it records profile/revision and verifies actual linked BOOT/cache marker.
  Building has no device access; serial_flash/control_campaign do flash/reset.
  The40ms value is a receive budget, not a40ms E2E claim or a new clock bound.

  Independent read-only configuration/cache observation (Python3, local tools):
  python3 tools/ws63_audio/receive_cache_evidence.py G_SELECTED_UART \
    T_SELECTED_UART G_BUILD/manifest.json T_BUILD/manifest.json
  Inputs are already selected unique boot captures in node1/node2 order. Output
  JSON includes hashes, full standard two-AP CONFIGURE bytes, peer send/serve
  matching, BOOT/profile and both stream generations' bounded RECEIVE_TIME
  witnesses. Exact format/QoS is decoded independently of the C packer. Missing,
  wrong or mismatched records fail; old aggregate16bit acceptance stays FAIL for
  1440B candidates even if this narrowly scoped observation passes. It is not
  an all-frame, deadline, security, recovery, physical-clock or E2E acceptance.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_receive_cache_evidence \
    test_pcm_profile test_service_config_evidence
  Core/SSAP/periodic/absolute-axis boundary models also run via test_host.py.

Admission/control phase association (read-only, not a cause/latency verdict)
  Extend the existing parameter command with --admission-phase --g-build G_BUILD
  --t-build T_BUILD, together with --runtime-exercise --parameter-timing
  --retired-trace --retired-render. Inputs: selected single-boot UARTs plus
  paired manifests. Output: local source/request/copy-to-admission intervals,
  same-post LLCP walls, exact CYCLE_NATIVE native/RX epoch mapping and explicit
  sample coverage. Missing admission samples fail the extra observation; no
  sample/nearby control copy never excludes a cause. T never subtracts remote
  G timestamps. The current logs do not provide per-frame native enqueue time.
  No device access, payload changes, gate relaxation or acceptance promotion.
  See docs/ws63_audio/admission-phase-root-cause.md; dependency/tests as for the
  existing parameter observer, plus test_parameter_evidence.AdmissionPhase.

Diagnostic request phase v1 (default-OFF explicit policy, not ISO timing)
  build_audio.py --iob-diagnostic-phase-ms {250,500,750} requires the existing
  timed runtime exercise, parameter timing and retired trace. Config variants
  phase250/phase500/phase750 keep cache60/PCM/radio/2ms/pools/credits unchanged.
  Only the active G diagnostic request delay changes. T still processes normal
  passive requests; absence of active G requests is not yet a supplied mode.
  Fixed two-record owner stores actual armed_us; original eligibility/request/
  deadline/finish records remain. Report only at the existing retired task
  exit. No live printk, new task, queue, PCM copy or application ISR callback.
  Missing flag keeps historical500ms and omits extra policy/arm rows. Paired
  manifests must match typed version/value; UART text cannot choose the policy.

  For explicit images select the expected phase (two arguments below)
  to the existing independent parameter command:
  python3 tools/ws63_audio/parameter_evidence.py G_SELECTED_UART T_SELECTED_UART \
    --runtime-exercise --parameter-timing --retired-trace --retired-render \
    --diagnostic-phase-ms 250 --admission-phase --g-build G_BUILD --t-build T_BUILD
  Use500/750 for their builds; omit --diagnostic-phase-ms for historical images.
  Actual armed-to-eligibility must equal the selected value; incorrect/missing
  headers/arms, stream owners or paired policies fail. Request acceptance is
  not air time, nearby copied records are not proof of cause. Same read-only
  dependencies and device-operation boundary as the existing parameter tool.

Same-entry RX admission trace v1 (isolated, default OFF)
  build_audio.py --pcm-rx-admission-trace requires timed high-SDU session,
  service timing and bounded R1 failure records. phase500-rx-chain extends
  phase500 only with this observation. It does not move r1/2ms or alter media,
  cache, queue count, credit, ownership or callback context. Three TCXO reads
  are added per valid native RX entry: two around publication after checked
  copy/layout capture, one before periodic admission after time projection.
  Host dequeue reuses its existing clock read. ISR output/application work
  remain absent. Native publication bounds are not first IRQ or RF arrival.
  Fixed queue metadata and the existing four R1 failure slots retain values
  only. Newly captured LATE_PUSH records alone get that push's exact identity;
  later dispatch failures cannot borrow another entry. Raw bad clock values
  are retained, never used to accept/drop media. Retirement scope reports
  omitted/invalid samples; no record space blocks the protocol.

  Add --rx-admission-trace to the explicit phase independent command above.
  Both build manifests must declare the matching typed observation revision.
  parameter_evidence.py reuses owner2/CYCLE_NATIVE and verified child handles;
  output partitions queue wait, take-to-preprojection, projection wall and
  decision tail in the same board's TCXO domain. Missing/invalid coverage
  fails this observation; zero failures do not exclude a cause. Conditional
  target relation is not physical r1, RF success, CPU time or cause proof.
  Tests: test_parameter_evidence.AdmissionChain, test_pcm_profile, test_host.py
  NEW --sanitize (also --pool-1440). Offline tools never access devices;
  normal build/serial_flash/control_campaign retain their documented actions.
  Hardware observer ON/OFF comparison and actual per-frame RF/error channel
  are pending; this does not certify a root cause, lower latency or M0-M5.

Prepared cache20 / phase750-rx-chain specializations
  The shared configs/pcm-secure1440-timed.json now supplies both variants using
  the existing build_audio entry point. cache20 differs from cache60 only in
  receive-cache selection; phase750-rx-chain adds the same observer to phase750.
  Four SDK/static audits and identical303C inputs inherit404/405 host models.
  These are isolated candidates: no new hardware/20ms E2E or supported-mode
  claim. Reproduce with the command in configs/README.md; build is device-free,
  serial_flash and control_campaign retain their explicit device effects.

Normal SLE control / empty ISO regression recipes
  configs/sle-control.json uses the existing build/capture tools. ssap exercises
  normal discovery/properties/configuration/method/event traffic without ISO;
  iso_lifecycle adds actual empty ISO OPEN/RELEASE, without PCM. See the recipe
  README for dependencies/commands/inputs/outputs/device effects, and docs/
  ws63_audio/ordinary-sle-regression.md for frozen failures and build evidence.
  A shared owner can keep native RX report code linked while media is inactive.
  build_audio.rx_status_image_contract records code linkage independently of
  pcm_rx_status_version. Selected PCM still requires its report and endpoint;
  unselected runtime diagnostics still fail the existing offline evidence gates.
  Offline tools/build do not operate boards; serial_flash changes application/
  resets and control_campaign resets/captures. These are scoped regressions, not
  full ordinary SLE, security, recovery, PCM or M0-M5 acceptance.

Bounded Host-entry native RX admission candidate (default OFF)
  build_audio.py --pcm-rx-entry requires --pcm-rx-admission-trace, timed restart,
  control-due and Host stages. configs/pcm-secure1440-timed.json variant rx_entry
  extends phase750-rx-chain only with this flag. It admits at most one native
  queue record after existing held-due handling, before bulk SSAP/LLCP/auth;
  normal full polling still follows. Existing parent/security/time/STOP guards,
  r1/2ms, media pools/credit/cache/radio are retained. No new task/PCM queue.
  Typed pcm_rx_entry_version is distinct from observer selection. Retired
  RX_ENTRY_SCOPE counts calls/gates/errors, not SDUs or a scheduling guarantee.
  parameter_evidence.py adds --rx-entry to the explicit phase/rx-chain command;
  requires paired manifests and strict retired owner/counters. No flags are
  inferred from a favorable result. Negative/mixed/unsolicited evidence fails.
  Inputs: frozen builds/manifests and selected same-boot G/T UART. Outputs:
  build ELF/map/images/link witness/manifest, read-only JSON evidence. Builds
  and offline observers do not access devices. serial_flash modifies the
  application and resets; control_campaign resets/captures under existing
  explicit authorization. Dependencies remain SDK/compiler, Python3, J-Link/
  OpenOCD and pyserial for device operations. Test model: test_rx_entry.c;
  tools: test_parameter_evidence.RxEntry and test_pcm_profile.
  This is an isolated ordering candidate, not an r1/tolerance policy change,
  standard capability, root-cause closure or M0-M5 hardware acceptance.

Paired native-error metadata (read-only extension of Host failure review)
  python3 tools/ws63_audio/host_failure_evidence.py G_SELECTED --build G_BUILD \
    --parent G_PARENT --peer-uart T_SELECTED --peer-build T_BUILD
  Inputs must be one already selected control/PCM boot per side, G/node1 and
  T/node2 with explicit RX status1. Existing timed lifecycle, child install,
  CYCLE_NATIVE and full status/error parsers establish each LOCAL parent,
  native ISO epoch and handle. RX epochs may differ from ISO and each other.
  Require identical full normal READY wire/map; bounded raw status samples
  must fit the complete masked histogram. No new interpretation of status bits.
  Output adds native_error_pair with owned histograms, first-four samples and
  equal-event candidates. A candidate does not exclude counter wrap/alias,
  prove physical simultaneity, identify the actual error-group channel or
  establish per-SDU/RF cause. READY map is not actual error-channel capture.
  Empty intersection does not exclude a common cause. Keep UNKNOWN from
  independent SDU custody ledgers; descriptor count is not lost-frame count.
  Standard library/Python3; no flashing, reset, device access or verdict change.
  Tests: test_host_failure_evidence (upstream parser inputs modeled), existing
  parser suites and separate retained32pair real-UART replay. Manifests name
  supplied inputs; file integrity/provenance is separately verified by the
  existing verify_evidence tool. This is metadata observation, not acceptance.

Existing Host-post context in admission-chain output
  parameter_evidence.py --rx-admission-trace also exposes the matched R1_HOST
  post/previous-post, submission begin/end, previous exit and current entry.
  Signed publication-to-entry/previous-exit and entry-to-take intervals reuse
  existing local timestamps; no firmware, ISR or marker overhead is added.
  Zero/missing enqueue completion remains raw zero/unknown. Notification
  coalescing means the current post cannot be attributed to that RX record.
  These are wall-order facts, not pureCPU, continuous task residency, wake
  latency or receive-signal causation. Old reports/verdicts remain unchanged.

Per-zero decision/custody observer (default OFF, metadata only)
  build_audio.py --pcm-zero-trace requires timed same-entry RX/receive-budget/
  cold-control reporting. configs/pcm-secure1440-timed.json zero60-off/zero60/
  zero20 keep real PCM/radio/thresholds/pools/credit fixed; only observer/cache
  are explicit factors. Use the JSON build example in configs/README.md.
  Firmware:32zero rows,16rolling metadata histories,8TX-ticket metadata slots,
  32TX-failure rows. These are not PCM queues. Full/invalid observations remain
  explicit and fail evidence coverage; never block media for a full journal.
  Only normal media/deadline retirement prints ZERO_* in the Host task. No
  new ISR prints/application callbacks. Early faults lacking this normal
  flush remain incomplete evidence. See docs/ws63_audio/zero-fill-attribution.md.
  python3 tools/ws63_audio/zero_trace_evidence.py G_SELECTED T_SELECTED \
    --g-build G_BUILD --t-build T_BUILD > NEW_REPORT.json
  Python3/standard library; reads selected UART and paired manifests, writes
  stdout JSON, no device access/reset/flash. Existing flash/campaign commands
  retain their documented device effects. Report lists every zero's identity,
  local planned/decision/consume times/cache state, exact Host/native/formal/
  late witnesses, peer TX intended-window candidates and unknowns. Separate
  STOP cancellation/outcome ledgers remain in the reused cycle reports.
  Retired cold-report revisions1/2 are supported as exact integers; current
  builder emits2. Zero counts come from the real cycle timing records.
  Legacy four-slot R1/entry context coverage can still fail even when every
  new zero row is present: retain that FAIL and the raw push result, and leave
  any mechanism without its exact witness UNKNOWN. The observer completeness
  result never upgrades protocol/media quality or causal completeness.
  Missing history is not RF loss. Low16 peer-counter matches are candidates,
  not a proven wrap era or cause. No cross-board clock subtraction, original
  verdict edit, M0-M5 PASS or automatic causal closure. Tests:
  test_zero_trace_evidence, test_pcm_profile and test_zero_trace/service C models.


Standard IOB update-owner software and pinned native reference
  python3 tools/ws63_audio/test_host.py NEW_OWNER --sanitize
  python3 tools/ws63_audio/test_host.py NEW_OWNER_POOL --sanitize --pool-1440
  python3 tools/ws63_audio/audit_iob_abi.py NEW_UPDATE_ABI --update-only
  Core audio_iob_update_owner requires explicit real choose/resolve/validate,
  send+producer token, clock, asynchronous arm/retained, post-apply readback,
  cancel and retirement callbacks. No default successful implementation or
  production flag exists. Accepted label/control ACK is not radio application.
  test_iob_update_owner uses real label/wire logic with modeled native backend;
  it does not prove hardware switching, nonce ABI, latency or PCM delivery.
  --update-only extracts only two hash-pinned libbgtp members, exact stub/table/
  relocation and selected init/update/start sections; raw field writes are not
  named security meanings. Outputs object/assembly/data/checks/SHA/commands in
  a new artifacts directory. Unknown native application boundaries stay listed.
  These commands need Python3, Clang/CMake and installed SDK/compiler utilities;
  no device access, flashing or reset. SDK recipe remains sle-control.json
  iso_lifecycle; unreferenced ownerGC does not enable0x25/26. See
  docs/ws63_audio/iob-update-owner.md for source/ABI/tests and remaining work.


Native LLCP TX identity and OPEN control ownership
  ws63_native_llcp_send_owned/reject_owned capture generation/scope/procedure/
  serial only at actual native FSM publication. Deadline checks gate Host
  publication, not radio completion. release_owned is separate from TXquiet.
  delivery is a callback-only copied snapshot; a peer reject/unknown is at most
  an RX-enqueue candidate, never an invented exact on-wire transaction token.
  Production OPEN uses the lease and ACK stamp, with no standard payload,
  media queue/credit count or active PCM log changes. Failed unpublished
  allocation is returned by the native message-free function. Parent/LM and
  callback/queue fences remain distinct from ISO/resource/SM retirement.
  python3 tools/ws63_audio/test_host.py NEW_LLCP_TOKEN --sanitize
  python3 tools/ws63_audio/test_host.py NEW_LLCP_POOL --sanitize --pool-1440
  Existing sle-control.json and build_audio/control_campaign reproduce normal
  role tests. native_llcp_tx_identity_version=1 is a typed paired transport
  revision independent of PCM START flags, not UPDATE support. Actual build
  ELF audit requires llcp_event->delivery. See docs/ws63_audio/llcp-tx-identity.md.
  Tests cover real bridge + modeled devices and real service + stubbed native
  boundary separately. Dependencies/input/output/device effects remain those
  of existing build/test/capture/verify tools; no new script or device endpoint.

Configured-channel first-event map observation
  channel_map_evidence.py reads an existing control_campaign directory, paired
  expected manifests and recorded reset offsets; prints a separate JSON result
  and exits1 for missing/contradictory/overflowed live evidence. It never changes
  control-result.json or waives READY plan-map equality. No device access.
  python3 tools/ws63_audio/channel_map_evidence.py EXISTING_CAPTURE > NEW_REPORT.json
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_channel_map_evidence
  Current service-channel builds declare typed service_channel_live_map_version1;
  legacy logs remain unsupported/UNKNOWN rather than downgraded to success.
  PLAN_MAP, FIRST_EVENT_MAP/STARTUP_EVENT_MAP, CURRENT_MAP (last actual event),
  transition before/after and parent timeline snapshots print ONLY at existing
  retired Host outlet. Fixed first8 + last +8 change pairs; overflow/invalid/
  truncated/missing records invalidate observation. Native results/scheduling,
  standard wire, PCM, r1/cache/credit are unchanged. Scope is selected software
  event/SED readback, not calibrated RF/PCM/latency or UPDATE/AUTO acceptance.
  Reuse configs/sle-control.json iso_lifecycle and build_audio, then authorized
  serial_flash/control_campaign for hardware (these overwrite app/reset devices).
  Dependencies: Python3; existing CMake/Clang/SDK for models/builds. See
  docs/ws63_audio/channel-map-startup.md for inputs, evidence and remaining gate.

First-event map binding (same channel-map tools)
  New configured builds additionally declare service_channel_map_binding_version1.
  FIRST_MAP_BIND is compared to actual first event, plan, effective instant and
  local reservation; undeclared or missing records fail the observer. Native
  publication map failures are stage7/reason5, first-event rejection stage11,
  post-native readback fault stage12. Old observers may report an unknown new
  failure, never promote it to PASS. Old binding0 traces retain old semantics.
  Existing channel_map_evidence/test_host/stack_audit and sle-control.json are
  reused. No new device command: build/test/analyze are read-only; only existing
  serial_flash/control_campaign flash/reset authorized devices. Strict first
  OPEN currently rejects truncated4-entry parent history; no long-session or
  recovery/AUTO capability follows from the version. See first-event-map-binding.md.
  The final first-map gate also compares actual parent SED with the pinned
  native protocol-map converter, so a T late record before set_map finishes
  cannot authorize installation. Reference-retry counters exclude known map
  barrier rejections. No 500ms/1s settling delay or fixed/all-channel map is used.

Quiet first-map rejection evidence (same channel-map tools)
  CHANNEL_MAP_FAULT/FIRST_MAP_REJECT are emitted only by the existing serialized
  media-quiescent fault outlet, after actual resource retirement. The rejected
  selection is NOT installed/live SED evidence. The retained parent-history API
  reads metadata only before explicit LLCP close; it never admits a new event.
  Existing channel_map_evidence.py adds fault_evidence diagnostics, while the
  original control and successful first/live-map gates remain unchanged. A
  safely rejected OPEN remains FAIL, with missing first-event evidence UNKNOWN.
  No new tool/dependency/device operation. Reuse test_host, sle-control.json,
  build_audio and existing authorized serial_flash/control_campaign. Models/
  offline tools never operate devices; flash/reset behavior stays explicit.
  Inputs/outputs, commands and actual scope: docs/ws63_audio/map-fault-retirement.md.

OPEN/map native queue arbitration (same build/capture tools)
  Owned G OPEN holds new local native map requests through actual LINK_READY;
  existing native saved-message queue owns them. Normal release restores once.
  Deadline/full/cancel/parent-destroy paths preserve failures and ownership;
  no fixed wait, map suppression, larger queue or private wire. Existing first
  map and per-event gates remain. Typed service_channel_open_map_arbiter_version1
  requires map_binding1; retired OPEN_MAP_ARBITER checks ownership/release.
  OPEN_MAP_ENTRY additionally requires typed entry_version1; fixed counters and
  first/last task conditions distinguish actual entry, IRQ/Host-owner/identity/
  existing-service fallback and held-time MAP queueing. It does not change
  save admission, supply missing live evidence or promote faults to PASS.
  audit_iob_abi.py NEW --open-map-only --rom SAVED_ROM retains pinned native
  queue/dispatch/ROM evidence; no device I/O. build_audio checks the final ELF
  dispatch DATA word, not disassembled data. Read-only table fixture tests:
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_open_map_abi
  Model/build/analyzer never operate devices. Existing serial_flash DOES flash/
  reset; control_campaign DOES reset/run/capture authorized boards. Dependencies
  unchanged (Python3,FP105 SDK,CMake/Clang). Commands, inputs/outputs, actual
  results and remaining hardware gates: docs/ws63_audio/open-map-arbitration.md.
  Current builds declare arbiter2/entry2: pinned nonIRQ Controller event/dest
  +live G parent/peer/role admit native queue save from a different task; Host
  submit/read/release still require owner. Retired entry2 adds first native
  header fields. Tools keep entry1 semantics and reject mixed/missing evidence.
  No new command/dependency/device operation; native hardware save/restore and
  map matrix remain separate from host tests/build success and PCM acceptance.
  Owned G OPEN now waits for the existing trusted settled initial timeline
  BEFORE acquiring the hold. Missing/pending data returns BUSY without native
  allocation or token consumption; original request deadline stays unchanged.
  No fixed wait/default effective instant. Same commands, no new device I/O.
  service_channel_clock_retry_version1 additionally records bounded retired
  OPEN_CLOCK_RETRY metadata. Only safely unwound plaintext pre-scheduler CLOCK
  TIMEOUT may retry the full plan in a later Host poll/original deadline; no
  larger latch poll budget, wire change, crypto reinstallation or unsafe free.
  channel_map_evidence checks typed ownership/count/timestamps and preserves
  old FAILs; retry records never supply missing live-map evidence. Same tools/
  dependencies/device operations. Details: docs/ws63_audio/open-clock-retry.md.
  Completed emptyISO matrix: channel_map_evidence.py --matrix RECEIPT_JSON...
  reads receipt paths in execution order (default --per-role10). It replays
  raw control checks without writing control-result, checks first/live maps,
  protocol-to-SED conversion, real flash metadata/images, uniqueness, paired
  versions and alternating/nonoverlapping receipts. Missing/failed runs fail;
  this is NOT PCM/RF/E2E/full M0-M5 acceptance. analyze_control.py --read-only
  also recomputes without writing; legacy default/--output behavior remains.
  New counterexample tests: PYTHONPATH=tools/ws63_audio python3 -m unittest
  test_channel_map_matrix test_control test_channel_map_evidence. No device I/O
  or added dependencies (Python3 only). Reproduction/results: open-clock-retry.md.
  Optional --observer-review REVIEW_JSON narrowly records the initial-map
  refresh-revision observer correction; it never replaces an original result.
  Version1 JSON pins receipt/original_observer/corrected_observer paths+SHA256,
  tool_commit and reason; correction=initial-map-refresh-parent-revision-v1.
  The original must remain exit1/FAIL. Fresh raw replay must exactly match the
  corrected JSON. Only one initial_map_preparation False->True and derived
  board/pair verdicts may differ; unrelated changes, hashes, duplicate reviews,
  failed control/capture or missing live evidence still FAIL. Omit this option
  for ordinary receipts. Output retains original_exit/pass and correction
  provenance. Accepts source_commit or candidate_source_commit, rejects conflict.
  Same read-only command/dependencies, no flash/reset/device writes. Current
  20-run commands, receipts and limitations: initial-parent-map-contract.md.

Read-only default PCM dimensional review:
  python3 tools/ws63_audio/pcm_review.py CAMPAIGN_DIR > UNIQUE_REVIEW.json
  Python3 only; reads campaign/control/UART, replays legacy without writes, then
  reports declared post-parent v2 output, actual-source v1, formal callbacks,
  consumption/cancellation/zero, safe credit retirement and unknown TX separately.
  Explicit default plaintext320B/10ms/60ms single-stream profile only; unsupported
  or ambiguous inputs fail closed. No flash/reset/device access or report writes.
  Exit0/review_complete means review generated, NEVER PCM/M0-M5 pass. Original
  total FAIL and exact source clocks/nominal expiry stay unchanged; no new grace.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_review
  Contract, five real-data read-only replays and boundaries:
  docs/ws63_audio/pcm-evidence-contract.md. No new SDK/model/hardware acceptance.

Host model temporary build (explicit, default unchanged):
  python3 tools/ws63_audio/test_host.py UNIQUE_HOST --sanitize --temporary-build
  Add --pool-1440 for the other fixed-storage ABI. Source/SDK-header snapshot,
  commands, all logs/JUnit/result remain in artifacts/ws63-audio/UNIQUE_HOST.
  Only its new /tmp/ws63-audio-host-* build is removed on complete success;
  failed builds remain at result.build_directory for diagnosis. No device I/O.
  Dependencies unchanged: Python3, CMake/Clang and existing SDK headers.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_host_driver tests cleanup
  with mocked CMake, not model/hardware passes. Actual new C model results and
  pending SDK/default-zero profile: docs/ws63_audio/default-zero-observation.md.

Default320B zero witnesses (explicit isolated profile):
  Add --pcm-default-zero-trace to the existing single3000ms plaintext320B/10ms/
  60ms baseline build. Never combine with old --pcm-zero-trace (timed-v1), other
  formats/cache/security/restart. Typed zero_trace2/default_zero1 is checked in
  builds/campaigns; original media acceptance/timers/credits remain unchanged.
  python3 tools/ws63_audio/zero_trace_evidence.py --campaign CAPTURE_DIR
  Reads original UART/control/build-selected context, outputs independent JSON;
  no device operations or result rewrite. observation_pass means bounded raw
  metadata complete, NOT per-zero RF causation or PCM/M0-M5 acceptance. Default
  protocol target and TX window explicitly unavailable; missing evidence UNKNOWN.
  Old timed-v1 raw/build CLI stays unchanged. Python3 dependencies unchanged.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_default_zero_trace
  Build actually uses existing SDK/CMake/compiler; only serial_flash and
  control_campaign flash/reset devices. Contracts/results/limitations:
  docs/ws63_audio/default-zero-observation.md.

Native ISO update control bridge (software foundation, default not registered):
  Existing test_host.py NEW --sanitize --temporary-build [--pool-1440] runs
  native_update_control_publication_and_owner_fences: real LLCP FSM publication,
  stored token/owner-sequence mapping and cleanup, modeled channel/cursor and
  explicitly unsupported arm. No RF/update/AUTO acceptance is implied.
  Reuse build_audio.py with the manifest argv, stack_audit.py BUILD artifacts/NEW,
  and verify_evidence.py build BUILD/manifest.json; dependencies unchanged.
  No added CLI, device operation, queue or task. Only existing serial_flash.py
  and control_campaign.py burn/reset the authorized devices during regressions.
  Inputs: source/SDK and fixed model fixtures; outputs: retained commands,
  snapshots, JUnit, SDK/ELF/map/hash and separate static reports under artifacts/.
  Contract and exact commands/results: docs/ws63_audio/iob-update-owner.md and
  llcp-tx-identity.md. Real native arm/readback/old-resource fence remain open.

Native future-scheduler ABI / helper models (not ISO application):
  python3 tools/ws63_audio/audit_iob_abi.py UNIQUE --schedule-future-only \
    --rom SAVED_ROM --layout-elf ACTUAL_ELF
  Reads hash-pinned local Controller/ROM and actual ELF, extracts the native
  task lookup, future writer and early consumer into a new artifacts directory.
  Rejects mixed modes, missing inputs and wrong ROM before creating output.
  Python3 and existing RISC-V binutils only; no device access/flash/reset.
  pending=0 and native raw54 are not actual media-event/application evidence.
  test_host.py NEW --sanitize --temporary-build [--pool-1440] includes the real
  platform helper with explicitly modeled list/clock/native future branch.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi covers field,
  branch, fake-instruction and CLI rejection counterexamples. Existing SDK/
  stack_audit/verify_evidence commands retained; exact argv, inputs/outputs,
  failed attempts and unimplemented arbitration/install/fences are documented
  in docs/ws63_audio/iob-update-owner.md. Default firmware does not call it.

Cooperative native scheduler lease and actual cleanup edges:
  Existing test_host.py NEW --sanitize --temporary-build [--pool-1440] includes
  native_schedule_lease_acquisition_tracking_and_retirement with real config/
  future helper and modeled native scheduler/clock. No RF/AUTO/update pass.
  build_audio.py now requires actual end->scheduler-delete, acquisition gate
  and (selected channel only) channel->configured-reaper instruction edges.
  Python3 and existing SDK/binutils dependencies; no new CLI or device access.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi exercises fake
  data/instruction/missing-edge rejection. Reuse stack_audit.py BUILD NEW_OUTPUT
  and verify_evidence.py build BUILD/manifest.json; outputs stay in artifacts/.
  These tools do not flash/reset. Existing serial_flash/control_campaign do.
  Exact source/SDK results, retained earlier review gaps, commands, static memory
  and unverified hardware/live-retirement boundaries: scheduler-update-lease.md.

Actual native EEQ reference fence (not whole ISO resource retirement):
  python3 tools/ws63_audio/event_fence_evidence.py CAMPAIGN_DIR > NEW_REVIEW.json
  Python3 only; reads existing reset-selected UART/map/manifest and emits a
  separate receipt/identity/accounting review. Missing legacy evidence FAILS.
  No flash/reset/device access or control-result rewrite. observation_pass is
  EEQ receipt completeness only, never TX/RX/PCM/update/AUTO/M0-M5 acceptance.
  Existing audit_iob_abi.py --schedule-future-only --rom ROM --layout-elf ELF
  also extracts actual START/END/LATE/SKET/CANCEL and programmer arguments;
  same local pinned Controller/ROM/binutils dependencies, no device operation.
  build_audio audits enter/original/leave and actual dispatch instruction edges;
  optional RX sampling remains independently selected and checked.
  test_host.py NEW --sanitize --temporary-build [--pool-1440] includes real
  config/native-receipt ownership and bounded bitmap cases. Tests/tools:
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi test_event_fence_evidence test_rx_event_evidence
  Contract, source/firmware evidence, commands and unfinished installation/data
  fences: docs/ws63_audio/native-event-retirement.md. Existing serial_flash and
  control_campaign remain the only burn/reset entry points for this milestone.

Completed-build storage sharing (maintenance, not acceptance):
  python3 tools/ws63_audio/dedup_builds.py NEW_SCAN --prefix build-iob-event-fence-
  Add --apply only at a safe boundary with no build/evidence writer. Requires
  Python3, Linux FIDEDUPERANGE and a filesystem implementing that ioctl (tested
  on this Btrfs volume). Default scans only. Select explicit build-* prefixes;
  only manifest-listed, SHA-verified, owned regular files >=64KiB participate.
  --apply shares equal whole-file aligned extents with kernel byte comparison;
  it does not unlink, hardlink, replace files or change their bytes/inodes.
  Pre/post SHA, identity and full build-manifest checks fail closed. It writes
  a new artifacts/ws63-audio/NEW directory containing result.json, tool snapshot
  and operation journal. No device access, flash or reset. Logical duplicate
  bytes/kernel success do not measure reclaimed physical storage. Tests:
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_dedup_builds
  Exact prior runs and evidence-preservation limits: artifact-storage.md.

Exclusive native TX drain (local ownership, not air or PCM acceptance):
  python3 tools/ws63_audio/tx_drain_evidence.py PCM_CAMPAIGN > NEW_REVIEW.json
  Python3 only; verifies existing build manifests, reset-selected formal PCM
  UART, pool generation, explicit version1 drain and collected/free accounting.
  Legacy missing evidence fails. Original control-result stays unchanged.
  No device access/flash/reset; output is an independent JSON observation.
  build_audio.py includes real STOP/cleanup instruction-edge checks, not just
  symbol checks. Existing test_host.py NEW --sanitize --temporary-build
  [--pool-1440] covers the actual fixed pool plus mocked native boundary.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_tx_drain_evidence
  Exact ownership/cancellation/security/deadline limits, evidence and unfinished
  real runtime-update work: docs/ws63_audio/native-tx-drain.md. Existing
  serial_flash/control_campaign remain the burn/reset tools and change devices.

First acquisition-failure diagnosis (not first-live or PCM success):
  Reuse channel_map_evidence.py CAPTURE > NEW_REVIEW.json and the existing
  test_host.py NEW --sanitize --temporary-build [--pool-1440] workflow.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_acquisition_evidence test_channel_map_evidence
  Native first-failure fields are copied once, exported only at fault retirement
  and decoded as local rejection conditions. Legacy absence stays UNKNOWN;
  no new device tool or successful-link predicate. Dependencies unchanged.
  Commands above only read/build/model; serial_flash/control_campaign change
  devices. Exact raw-field/identity/lifecycle and unverified cause boundaries:
  docs/ws63_audio/acquisition-fault-diagnostics.md.

Acquisition canonical time observation (version2)
  Existing channel_map_evidence.py checks ACQUISITION_NORMALIZED against the
  build/campaign declaration and owner. accepted counts native API acceptance;
  programmed_event_observed requires a matching actual START/time/readback in
  the bounded first8 records, not EEQ END/RF/whole-update effectiveness. Missing
  records on declared builds fail; old manifests/logs retain their original
  semantics (including ACQUISITION_FAULT version1's fine>=125 condition).
  Read-only Python3 tool: python3 tools/ws63_audio/channel_map_evidence.py CAPTURE
  emits JSON, changes no device/files and neither flashes nor resets. Focused
  tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_acquisition_evidence
  Method, source boundaries, evidence and remaining limits:
  docs/ws63_audio/acquisition-time-normalization.md.

Acquisition timing source within the existing future ABI audit:
  audit_iob_abi.py NEW --schedule-future-only --rom SAVED_ROM --layout-elf ELF
  also extracts the hash-pinned original acquisition/RX/END sections. It verifies
  countdown-fine conversion, completed-event/step source and actual call
  relocations; data text or a zero-size alias is not used to invent executable bounds.
  Inputs/dependencies/output directory and no-device contract are unchanged.
  New result.acquisition_timing_checks are static source evidence only, not
  live rejection attribution, endpoint tolerance or media/update acceptance.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi

Native RX copy drain (same retirement evidence tool, declared version1)
  STOP now closes the native component copy/callback gate, drains its existing
  FIFO without new callback admission and awaits borrower return. Periodic slots
  are cancelled through the original stop. A token binds constructing Host,
  parent generation, binding cookie, drain sequence and paused stream epoch.
  START requires a newer epoch before opening a previously stopped gate. UPDATE
  resume is separate, cannot bypass STOP and is not registered as an updater.
  No extra PCM queue, larger credit, IRQ application callback or active printing.
  RX_DRAIN_SCOPE/RX_DRAIN_NATIVE print at the existing post-retirement outlet.
  The latter is lifetime aggregate cancellation, not per-SDU/RF error accounting.
  High-SDU RX_FLOW gate7 means component_admission_paused only with its explicit
  version1 cancellation extension; legacy gate0..6 semantics remain unchanged.
  python3 tools/ws63_audio/tx_drain_evidence.py EXISTING_PCM_CAPTURE > NEW_REVIEW
  Existing Python3 read-only tool now additionally requires RX version1 only for
  a paired declared new build, checks owner/quiet/cancellation and actual compiled
  STOP/query/end/START/cleanup edges. Old results retain their original output.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_tx_drain_evidence test_pcm_observation_evidence
  No device/flash/reset/write operations in the reviewer. Existing build/test
  tools retain dependencies and artifacts; serial_flash/control_campaign still
  flash/reset authorized devices. Details: docs/ws63_audio/native-rx-drain.md.

STOP transaction count extension (opt-in, same read-only reviewer)
  python3 tools/ws63_audio/tx_drain_evidence.py PCM_CAPTURE --stop-once
  Adds version1 proof of one completed RX drain per normal local/peer AP2 STOP
  for this component's two-AP service. Uses actual method request/completion,
  not adjacent samples or a guessed role. AP1-only STOP does not count as RX.
  A repeated begin/end while waiting for TX fails this additional check. Old
  no-option JSON/results remain unchanged; this cannot promote old failures.
  Same Python3 inputs, JSON output, no file/device mutation or flash/reset.

Restart observer semantic scopes (2026-11-14)
-------------------------------------------
For declared two-cycle restart captures, tx_drain_evidence.py CAPTURE --stop-once
--stop-scope-v2 validates STOP opcode identities only; rejected START epoch0 is
not an accepted STOP. Missing/repeated/unmatched STOP replies still fail. Default
v1 output remains byte-for-byte compatible. stop_tail_evidence automatically
selects this declared scope and callback witness v2: CRC/formal START window,
not the receiver's unrelated local TX-source origin. Original restart checks,
quality failures and raw counts remain in JSON. No new device operations.

Remote PCM capability/endpoint models (2026-11-14, D2a)
----------------------------------------------------
Reuse test_host.py NEW --sanitize --temporary-build [--pool-1440]. Requires
Python3, CMake, Clang and the pinned SDK headers copied by that driver. Tests
execute audio_service_peer plus the actual catalog/property client with baseline,
superset, too-small, truncated and no-pcm replies. Source/JUnit/commands/SHA in
artifacts/ws63-audio/NEW; task-owned temporary objects removed only after success.
No flash/reset/device operations. LSan is disabled for the ptrace runtime; ASan
and UBSan stay enabled. Peer views are bounded32/128B local policy and borrow
owner bytes; selection is not radio/configuration acceptance. Production still
uses fixed AP/catalog fixtures except semantic capability checks. SDK builds use
the existing build_audio.py NEW and exact argv in each manifest; build only, no
flash/reset. Hardware remains separate through authorized serial_flash and
control_campaign, whose actions and raw captures must be recorded independently.

Dynamic peer property discovery (2026-11-14, D2b1)
-----------------------------------------------
build_audio.py NEW --control-node 1 --service-db --service-properties
  --service-config --service-channel --pcm-session --startup-policy ready-gate
  --iob-open-lead-events 20 --parent-timeout-ms 5000 --peer-discovery
Builds only; use node2 for the other endpoint. Reuses native Host/DB build context
but executes real fixed-peer ACB + SSAP property discovery/read/PCM compatibility
selection only; no CONFIGURE/OPEN/PCM attachment. Never flash just by building.
The existing serial_flash helper flashes authorized application partitions;
control_campaign resets/captures the pair. Supply matching peer-only builds:
capture preflight distinguishes this request format from an audited PCM stream.
The1.5s close grace is bench policy, not proof of remote completion or an ACK.

python3 tools/ws63_audio/peer_discovery_evidence.py SAVED_CAPTURE
Read-only Python3 stdlib tool: verifies listed build hashes, matching typed
non-media scope, actual held-reset/unique boot, owned copied attributes, ranges,
group references, independent PCM set compatibility/endpoint selection, normal
retirement and absence of media actions. JSON/stdout and0/1 exit. No device,
flash/reset/write. Not authentication, configured ISO, PCM or third-party pass.
Dependencies/actual build/capture/firmware/UART hashes remain in artifacts.

PYTHONPATH=tools/ws63_audio python3 -m unittest test_peer_discovery_evidence

Selected peer identities in the formal session (2026-11-14, D2b2a)
---------------------------------------------------------------
Use the existing test_host.py UNIQUE --sanitize --temporary-build [--pool-1440].
Same Python3/CMake/Clang/pinned-SDK dependencies, artifacts source/commands/JUnit
and no flash/reset/device operations. Three selected_peer_formal_session tests
parse standard peer attributes and exercise the actual session/consumer using
AP91/42, AP255/128 and reversed AP42/91. Cover control requests/completions,
same-channel STOP/reSTART, copied identity/format, stale/wrong AP, inline native
completion/reentry, contradictory API results and multi-AP release events.
Native/SSAP boundaries are modeled; these are not discovery, RF or PCM delivery.
The selected binding is a formal internal API, not a new campaign/flash option.
The existing --peer-discovery entry still ends before CONFIGURE; it has not yet
adopted the selected session API. Media-instance discovery, cache handoff, live
AP readback, safe refresh, single-direction and generic catalog are unfinished.
See docs/ws63_audio/device-discovery.md D2b2a for exact contract and evidence.

Actual discovery -> formal selected-peer PCM (2026-11-14, D2b2b)
------------------------------------------------------------
build_audio.py UNIQUE --control-node 1 --service-db --service-properties
  --service-config --service-channel --pcm-session --startup-policy ready-gate
  --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart --peer-session
Use node2 and a different directory for the peer. Build/sign only, no device
operations. New mode retains fixed-peer ACB selection, actual0605/0606 discovery,
minimal0614/106f source identity and copied selected binding. The configuring
client reads actual configured AP handles before public CONFIGURE completes;
server-side role does not invent a remote configuring transaction. Plain baseline
320B/10ms only in this first opt-in. No new PCM queue/credit, private SDU header,
codec or simultaneous security/radio/reconfiguration experiment. Original
--peer-discovery still ends before CONFIGURE and is explicitly non-media.

python3 tools/ws63_audio/peer_session_evidence.py SAVED_CAPTURE
Read-only Python3 stdlib, JSON/stdout plus0/1 exit. Requires paired typed version1,
build/image hashes, existing held-reset/unique-BOOT provenance, real owned query,
independent source/AP/configuration decoding, bounded verification and normal
exit. handoff_observation_pass proves only that feature, NOT PCM quality, RF,
latency, retirement of all resources or third-party interoperability. Keep normal
PCM/callback/STOP/map/EEQ/credit/quality observers and original FAIL independently.
No flash/reset/file/device changes by this reader. Existing authorized flash and
control_campaign reset/capture remain separate, with matching versioned builds.

PYTHONPATH=tools/ws63_audio python3 -m unittest test_peer_session_evidence test_pcm_profile
test_host.py UNIQUE --sanitize --temporary-build [--pool-1440] also runs media
identity/actual AP readback boundary and public CONFIGURE-gate models. Same
Clang/CMake/SDK inputs and artifacts, no hardware operations. Exact source/budget
limits and untested role/security/refresh boundaries: device-discovery.md D2b2b.
test_host.py NEW --sanitize --temporary-build [--pool-1440] also runs actual
client callback/copy/reentry/native-quiet/retirement and1KiB arena limits. Source,
commands/JUnit/hash evidence retained; no per-frame heap or application ISR work.
Default fixed fixtures/PCM checks remain separate. Details: device-discovery.md.

Selected-peer pre-CONFIGURE revalidation (D2b2c)
-----------------------------------------------
--peer-session now declares peer_prepare_version1. The existing configuring
client rereads106f and originally discovered required AP/group/capability/
purpose handles before local/remote CONFIGURE, then retains the existing
configured-AP readback. One tokenless SDK owner, task context, original public
deadlines and a separate local1s job budget. Original identity cache is immutable;
a fixed core-cache workspace stages current control values transactionally.
No new media pool, credit, heap, TTL, second callback owner or private wire field.
Metadata/service topology rediscovery, security-epoch refresh and arbitrary
format changes are still separate incomplete work, not claimed by this gate.

Build/test commands and dependencies are the same --peer-session commands above;
these build only. Flash/reset/capture occur only via the separately documented
authorized tools. Output: build/source/ELF/map manifests, typed capture metadata,
and retirement-only PEER_PREPARE/MEDIA/PROPERTY values. Latest workspace only:
jobs>1 explicitly means earlier full reread evidence was superseded; the initial
single-CONFIGURE observer refuses to call that round complete. It does not block
protocol progress or silently extend evidence buffers. Existing version0 captures
keep their original no-preparation meaning and results.
peer_session_evidence.py CAPTURE independently decodes current values and source
identity and checks operation/budget/binding; no PCM quality, air outcome,
authentication, atomic remote reservation or calibrated E2E acceptance. Read-only
replay never changes old FAIL reports. Tests: test_service_peer_session and
formal_configure_readback_gate models; test_peer_session_evidence,
test_pcm_profile. All raw output remains in artifacts/ws63-audio/.

Private native period programmer (not registered0x25/0x26)
---------------------------------------------------------
The shared native config overlay now has a guarded period-only future backend:
exact expanded target START, old EEQ fence, preserved PID/CRC/PHY/cipher/packet
identity, actual native metadata readback, and scheduler-only live lease release.
It does not initialize/reset SED/link state, acquire media fences or advertise a
radio mode. The production update owner/planner is NOT wired to this backend;
there is no new hardware experiment flag or application-success stub.

Inputs remain the actual owned scheduler lease/view, native125us request tuple,
last old expanded ordinal and a retained internal guard context. No application
callbacks may be passed as guards. Full SSAP/LLCP acceptance, peer-time mapping,
TX/RX/reassembly/public lifetime and source/playout transitions are required
before a future full installer may register it. Default no-job START takes a
scalar fast branch; no native list walk/new queues/logging on that path.

Use test_host.py NEW --sanitize --temporary-build (and --pool-1440) for models;
new native_period_effective_program_* tests use modeled Controller boundaries,
not RF or standards acceptance. build_audio.py existing entries still only
build; config-link-audit.json includes real instruction call edges for the
private hooks and explicitly reports no protocol owner registration. Tools and
models require Python3/local CMake+compiler; SDK builds require local toolchain.
No devices are flashed/reset unless the existing separate authorized flash and
capture commands are explicitly run. Raw files/ELF/map/tests stay in artifacts.

Continuous update origin and image comparison
--------------------------------------------
The update owner/selector keep the global native event ordinal; current.instant
belongs to an explicit origin_group. A completed-owner handoff is metadata only,
not an installer or enabled0x25/0x26/AUTO path. Host tests include independent
literal multi-update times, both initiators, stale events and incomplete cleanup.
Use the existing sanitized test_host.py commands; no device mutation occurs.

firmware_equivalence.py OLD_BUILD NEW_BUILD is read-only Python3/stdlib. Inputs:
raw/sign/app packages and RV32 little-endian ELF. JSON stdout includes hashes,
allocated sections (including NOBITS/BSS), entry/ABI/load layout and PT_LOAD bytes.
Exit0 requires ALL strict checks equal; debug-only metadata can be ignored only
when outside allocated/load bytes. A load containing changed ELF-header file
pointers still returns false, even with identical flash packages. It neither
validates source coverage nor grants hardware/protocol acceptance. Verify the
build manifests separately with verify_evidence.py build before using the result.
test_firmware_equivalence covers altered BSS, entry, instructions, memory sizes,
packages, malformed files and header differences inside loads. Output belongs in
artifacts/ws63-audio/. The tool never flashes, resets, loads an ELF or edits files.

Empty-ISO normal update integration (default OFF)
------------------------------------------------
build_audio.py NEW --control-node 1 --service-db --service-properties
  --service-config --service-channel --iob-update-empty
Build node2 separately. This Python3/local SDK command BUILDS ONLY; it never
flashes/resets. Requires the existing toolchain, parameter label/control owner.
It rejects PCM/discovery/recovery/map experiment combinations. Inputs are the
accepted unchanged320B/10ms/PHY/geometry profile and normal52B labels. Two real
0x25/0x26 jobs request phase+125us then return, not a new period or AUTO capability.
The backend holds actual TX/RX/scheduler leases and verifies target START/map/
packet state before retirement. Reports are fixed2 value records emitted after
retirement; no active PCM queue/logging is added. Default builds keep it off.

update_install_evidence.py is a read-only instruction-link helper imported by
the build driver; it needs only Python3 and the existing stack_audit parser.
Input: actual linked RV objdump. Output: update-install-link-audit.json, requiring
real owning entry/guard/drain/install/readback/retirement edges. Missing or
ambiguous relevant functions/data/decoy calls fail; unrelated vendor duplicate
names are not treated as owner identities. This is compiled routing evidence,
not runtime/native/RF/PCM acceptance. test_update_install_evidence covers these
boundaries. Use sanitized test_host.py for the actual owner/installer models;
control/PHY/RX boundaries remain explicitly simulated. Outputs/firmware/logs
stay in artifacts/ws63-audio/. Hardware still uses the separate authorized
flash/capture tools and strict retirement checks. Details and uncompleted media
fences/timelines/AUTO are in docs/ws63_audio/native-update-install.md.

empty_update_evidence.py CAMPAIGN is read-only Python3/stdlib analysis. It does
not flash/reset or change an old verdict. Inputs: declared empty-phase build
manifests, exact post-reset UART and existing map/EEQ evidence. Output: JSON to
stdout; exit0 requires BOTH finite jobs, normal label exchanges, canonical
OPEN/IND/new-wire arithmetic, real target/map/packet readback, post-retirement
RX increase, safe final native retirement and pair agreement. Redirect output
under artifacts/ws63-audio/. Missing/duplicate/malformed/early-output/overflow,
old-event/map, unchanged phase or absent readback fails. It preserves the old
control result independently, and always reports PCM/AUTO/full acceptance false.
The receiver span stays role-specific; this is not cross-clock latency analysis.
test_empty_update_evidence uses synthetic fixtures and seven counterexample
families, not hardware logs or a standard test-system claim.

Empty update supervision wiring: the opt-in profile now compiles the SAME real
START/CANCEL watch advancement and valid RX observation as PCM, without enabling
PCM queues or forcing active. The label gate still requires actual supervision.
The new empty_iso_actual_event_rx_supervision_model exercises this non-PCM
configuration; compiled link checks require both producers. A failed original
OPEN is retained in empty-watch-open-failure-20261114-r1, not native update proof.
Default eight images remain strictly equal; enabled branches need new hardware
testing. Build/model tools still do not flash/reset.

The update installer previews the exact native guarded reservation beginning
one125us tick BEFORE requested START (including wrap), without changing the
START tuple. Map-prefix boundary models must remain BUSY/no publication. On
cancel it preserves the retained period status; the truly quiet FAULTED outlet
also reports the fixed update/label records. These are not fault-to-success
conversions. The11ab real IND trial failed final application and is retained;
new prefix/fault-output firmware still needs hardware validation.

Empty-update wait evidence (same empty_update_evidence.py CAMPAIGN command,
Python3/stdlib, read-only; JSON stdout, no flashing/reset/device writes): new
IOB_UPDATE_PROGRESS/WAIT rows describe ten fixed Host boundaries and the native
period checkpoint. first_us/last_us span retries/waits, NOT CPU time or a worst
case. Two fixed completed-job records; saturated counters or malformed/missing
rows make the new diagnostic observation incomplete. Original installation
checks and legacy UART remain independently reported; adding diagnostics never
makes a failed installation pass. Guard checkpoints are internal policy, not
Controller bit definitions. Source enum/version details: native-update-install.md.

Opt-in update firmware retains the real initial OPEN wire/plan snapshot on its
native channel owner. PLAN_MAP stays initial; CURRENT_PLAN_MAP is a distinct
runtime PLAN snapshot, not actual live SED readback (CURRENT_MAP is the latter).
The existing anchored first-map analyzer does not substitute CURRENT_PLAN_MAP
for missing/wrong initial evidence. Same CLI, no new device/tool dependency.

Empty-update PROGRESS v2 adds two fixed IOB_UPDATE_PARENT rows (publication and
actual START). The same empty_update_evidence.py command decodes the original
parent guard subcheck, current/expected map head and selected map. FSM2 means
not queried by the original short circuit, not idle. Missing/malformed/stale v2
rows fail diagnostic completeness; v1 historical UART stays separately valid.
Python3/stdlib, JSON stdout, no flash/reset/device writes. Details and internal
stage meanings: docs/ws63_audio/native-update-install.md.

Empty-update PROGRESS v3 adds IOB_UPDATE_END phase0/1 identity metadata. These
are actual original normal-END counter floors, NOT current Controller quiet,
TX/RX media outcomes or release permission. Newer live references may exist.
The observer requires the same parent/installation/lease and a target-after-END
receipt for positive v3 application. Legacy v1/v2 parsing stays separate; use
archived/source-matching instruction audits for old firmware. Same read-only
Python3 CLI, JSON stdout, no device operations or new dependencies.

Empty-update PROGRESS v4 adds one fixed IOB_UPDATE_MAP_ARBITER per job. The same
read-only empty_update_evidence.py command (Python3/stdlib, campaign input, JSON
stdout; no device writes) checks G's publication-token ownership, finite native
producer deferral and exactly-once restore after real target-END retirement.
T observed0 means no local G-producer ownership, not proof of the peer. Missing,
stale, saturated, bypassed, held or unrestored records cannot qualify a positive
v4 installation. Legacy v1-v3 logs retain their original semantics. Build tools
only build this default-OFF EMPTY profile; device campaigns still flash/reset
only via their explicit existing commands. Details: native-update-install.md.

Empty-update PROGRESS v5 adds ATTEMPT plus expected/current CURSOR value rows
from the original period/scheduler checks and reads. The same Python3/stdlib
empty_update_evidence.py CAMPAIGN command emits read-only JSON; it does not
flash/reset/write devices or grant retry permission. stage/seen/mismatch are
internal versioned diagnostics, not vendor bits, RF outcomes or timing bounds.
Positive v5 records must match the actual native installation; missing/stale
rows fail completeness. Failure diagnostics never change the original trial
verdict. Legacy v1-v4 retained. See native-update-install.md for stage/bit names.

Empty-update PROGRESS v6 retains the first supported pre-publication cursor
rejection and retry count, plus first/final ORIGINAL deadlines. The same
read-only empty_update_evidence.py CLI (Python3/stdlib, campaign input, JSON
stdout; no device action) requires exact0x120 forward cursor evidence and a
frozen target/deadline for a positive retried job. Count0 has zero first-record
values. Only the first rejection and count are stored, not an exhaustive retry
timeline. Legacy v1-v5 and all original failure gates remain separate.

Empty-update PROGRESS v7 keeps the fixed v6 rows but additionally qualifies
raw cfg54 preparation bookkeeping only when it advances forward to the owning
extended native PROGRAM cursor (not RF/END). Primary cursor advancement still
needs exact old-period arithmetic; identities/geometry/fine/pending and frozen
target/deadline remain strict. Same read-only Python3/stdlib CLI, campaign input
and JSON output, no device writes. v6 retains its old0x120-only policy; old FAIL
is not upgraded. First-record/count is not a complete per-retry timeline.

Radio anchor version1 (build_audio.py): accepted wire.instant names the native
channel's explicit GLOBAL origin_group, not necessarily group0 after a real
update. Source/collect/RX identities stay continuous. Existing link/math/stack
checks follow the actual *_origin / identify_at bodies; selected stack paths
include real legacy wrapper frames when called. Historical API audits default
to the old entry names; version1 is explicit in new build audits. Python3,
standard-library plus existing SDK/compiler dependencies; normal build_audio
commands and JSON/link/stack artifacts are unchanged. These audit operations
build/read files only; they do not flash, reset or modify devices. EMPTY stays
EMPTY; no running-media/AUTO capability or calibrated clock claim is added.
The deferred-report instruction audit permits only the exact early-return
normal_output_held call when its finite, forward-only body reads bounded owned
BSS with no stores/calls/MMIO. Other pre-gate work remains a hard failure.

The complete test_host.py suite now includes native_tx_continuous_prefix_active
and _stub. The former executes the real two-slot producer/retirement/Host-take
code with bounded native-list models; the latter proves the unregistered
media-update query is unsupported without pool/output changes. Same Python3,
CMake/compiler/sanitizer dependencies and source/JUnit artifacts; no device
operation. This is not a running PCM update or an EEQ/RX fence proof. The private
C header documents the SED counter namespace, no-lease snapshot semantics and
WS63_AUDIO_IOB_MEDIA_UPDATE build guard. Explicit RV32 feature-object commands,
headers and stack-use output are retained separately from deployable SDK and
hardware evidence; no new production capability is advertised.

Read-only RX prefix and accepted cutover collection (private software stage)
---------------------------------------------------------------------------
test_host.py NEW --sanitize --temporary-build runs the complete640B suite;
add --pool-1440 explicitly for actual1440B storage (a directory name alone
never selects it). Dependencies: Python3, CMake, clang and sanitizers. Outputs:
retained source/SHA, commands, logs and JUnit under artifacts/ws63-audio/NEW.
No flashing, reset or device writes. New tests native_rx_continuous_prefix_*
exercise the real FIFO/borrower lifetime, including newer/foreign copies and
cookie/epoch changes; accepted_phase_cutover_collection_window and
service_actual_submit_cutover_* exercise old/new accepted anchors at the real
timing submit entry, unpublished-new-target BUSY and error/reentry cleanup.
EM/ROM/Controller clock and publication boundaries remain models.

Production compilation follows the normal seven build_audio.py profiles;
exact commands are in rx-cutover-builds-20261114-r1/receipt.json. The separate
explicit-media RV32 object check retains compiler argv/cwd, generated headers,
dependencies and stack-use reports in rx-cutover-rv32-objects-20261114-r1.
Those objects are not a registered/linked media-update image. Default query
and new submit return UNSUPPORTED, the normal service caller and EMPTY gates
remain unchanged. Neither an empty RX prefix nor a calculator/submit model
proves native old-EEQ retirement, accepted LLCP installation, streaming AUTO,
air success, physical clock calibration or hardware PCM delivery. See
native-update-install.md before connecting the new private entry to its owner.

Running media phase-only experiment (isolated, not business AUTO)
---------------------------------------------------------------
Append --iob-media-update to the existing checked secure1440B/10ms/first1
service-timing/source-budget/source-jobs build_audio.py profile. It forces
normal label ownership and retired parameter tracing, excludes EMPTY and
mixed active fixtures. Default remains OFF. Python3/local SDK/compiler are
required. This command builds only; flashing/nRESET and capture are separate
explicit serial_flash.py/control_campaign.py operations on the authorized pair.
Exact final profiles/argv and failures: media-phase-builds-20261114-r1 receipt
plus build-media-update-node1-20261114-r6 manifest. Source/ELF/map/sign/hash and
raw logs stay under artifacts. The profile remains mono48k24/1440B/10ms,
not the high stereo5ms target and not an advertised general PCM capability.

media_update_evidence.py CAMPAIGN (Python3/stdlib) is READ ONLY; JSON stdout,
exit0 for its phase/prefix/formal-new-group observation only. It checks typed
builds, original UART hashes, normal labels/0x25/26, actual target/map/END,
exact SED/native counter namespaces, old Host-taken TX/RX borrower retirement,
continuous generation/epoch/cookie and full group from the real lent callback
slot. It reuses the old EMPTY verifier with an explicit distinct media profile;
old EMPTY verdicts/rules remain unchanged. It never writes/flashes/resets and
always reports pcm_acceptance/auto_acceptance/full_acceptance false. Use the
existing PCM/STOP/resource tools separately; native valid RX and safe TX take
are not application delivery/air ACK. No observer modifies the PCM payload,
clock, cache, thresholds, slots or credit. 536/537 host models and918 tools are
software evidence only. Production START guard, IRQ/ROM/context stack and
actual source duration, data integrity, retirement and recovery still need HIL.

2026-11-15 post-retirement witness revision:
New --iob-media-update builds/captures carry typed
iob_media_retirement_version=1 and MEDIA_PREFIX version2/barrier_us. The owner
discards pre-retirement formal witnesses (even if the group is already new),
waits for a subsequent actual borrowed consumer, and timestamps the receipt
after progress/readback. Original absolute timeouts remain. The read-only tool
requires completed<=barrier<=formal<=radio plus every existing phase/map/prefix
check. Legacy version0 inputs keep the old verdicts; they do not gain this new
guarantee. Do not add a version field to old captures. Missing/mismatched/bool
versions or missing records fail. No added PCM pool/task or changed payload,
cache/r1/threshold/credit/radio geometry. See native-update-install.md and
phase-retirement-software-20261115-r1 for red/green models/build evidence.


2026-11-14 running-media reader correction / actual first pilot:
media_update_evidence.py uses the same campaign_boot_epoch as map/resource/
PCM observers: recorded reset, one PCM BOOT preceding one control BOOT, typed
node. The complete reset slice is separately checked for failure prefixes;
selected bytes need not contain such a prefix. It never recuts at CONTROL
BOOT or replaces original FAIL. A boot-prefix exception remains FAIL even
when local phase checks are true. 919 tool tests; Python-only change, no flash.
Actual ac7 first media pilot remains FAIL: revision2/3/4 transition witnesses
aged out of the four-entry working history. Equal first8 live maps and6 map
change readbacks do not prove missing approved/effective timeline. See
media-phase-hardware-review-20261114-r1 for immutable inputs, local phase and
retirement facts vs whole failure, finite source spans and incomplete items.
Existing read-only CLI above reproduces this FAIL; source-to-sink E2E, AUTO,
all formats/security/long runs/third-party remain unverified. Source/firmware
SHA and all original receipts retained. Do not run role swap by bypassing the
failed whole-map gate; add bounded per-selected-map witnesses first.


2026-11-14 MEDIA selected-parent witness version1:
No new CLI or dependency. build_audio.py --iob-media-update emits typed
service_channel_selected_parent_version=1, default0; capture copies it via
pcm_profile.coordinator_revisions. Same bounded8 map-change records, one
snapshot/transition per actual selection (not every PCM frame), fixed1904B
metadata, working timeline4 and PCM pools/credit unchanged. Records are
retired task output only. First+selected+working-tail union must be complete,
contiguous, approved/settled and consistent with actual selected/live event
readbacks and whole half-open reservation. Missing/error/wrong identity or
overflow remains FAIL; old captures without version cannot use this proof.
channel_map_evidence.py and media_update_evidence.py CAMPAIGN are read-only
Python3/stdlib JSON stdout (exit1 if incomplete), never flash/reset/change
thresholds or upgrade legacy FAIL. The media reader also verifies matching
typed build/capture version and actual selected getter/report/IRQ routes in
the linked ELF. Instruction edges are static evidence, not live execution.
538/539 host models,928 tools and9 SDKs pass; new selected-witness hardware
not yet run. Source, immutable manifests, stack and strict default image
comparison: selected-parent-software-20261114-r1. No AUTO/full PCM/long-run
acceptance. Stop/cancel/recovery/security and high stereo5ms remain open.


2026-11-15 selected-parent first actual MEDIA pilot:
Source9ad52a5c G301/T305 map and phase observers pass with actual captured
revision2..7 witnesses, first pin1 and working tail5..8. Original whole
control/tail/gate FAIL remains; no MEDIA role swap yet. Typed1440B CRC/windows
use the existing pcm_restart_evidence.py --timed-native-build CLI and selected
PCM-boot inputs/manifest, not the baseline1s/320B cycle_sample checker.
Both content witnesses pass; G typed RX ledger still FAIL: released575 counts
freed RXPDs, queued571 counts copied records, and the retired RX_DRAIN_NATIVE
blocked_descriptors4 is separately recorded. Source receive_descriptor paused
path frees a PD without queueing. Existing strict native_queue verdict stays
false pending a versioned descriptor/copy custody contract and tests; no
numeric waiver or firmware change was made to pass this trial. Current tail
records alone account16/16 consumed, not entire restart/PCM acceptance.
The ac7 first-pilot narrative overclaimed nested restart checks based on top
level tail checks; source docs explicitly correct it and preserve raw FAILs.
Read-only evidence, commands, selections/hashes and actual finite source spans:
selected-parent-hardware-review-20261115-r1 (62 indexed inputs).1114 formal
callbacks/consumption,84 zeros,63 raw RX errors,1 public invalid stay separate;
no air-loss/CRC/MIC/flush or calibrated E2E claim. No hardware process running
at this checkpoint. Goal/scope/high target and all unmodified M0-M5 remain.


RX custody v1 / high-format STOP (2026-11-15):
rx_custody_evidence.py is a shared Python3/stdlib READ-ONLY module, used by
existing PCM/STOP/failure/parameter/zero observers; no device entry point.
The actual native RXPD and fixed-copy ledger adds144B fixed metadata, no
queue/credit/reset. Native getter/report/free routes and free-before-notify
are instruction-audited. See docs/ws63_audio/rx-custody.md for equations,
raw scopes, saturation/unknown limits, commands and9 SDK profiles.
stop_tail_evidence.py CAMPAIGN keeps legacy v2 unchanged; explicit new
1440B timed/custody builds use v3 with real format CRC/windows/child/native
proofs, preserve original_restart FAIL and always full_acceptance=false.
Old released-minus-queued arithmetic is never new proof without native row.
Host538/539,940 tool tests,9 SDKs are software only; current hardware absent.
Builds do not flash/reset; authorized serial_flash/control_campaign are separate.
All changed default images require new HIL; no AUTO/high target/M0-M5 closure.


2026-11-15 d759 actual MEDIA role swap: native RXPD/copy version1 closes on
both G/T mappings (2363 frees,2353 fixed-copy returns,10 paused PDs); all
borrowed/used/active bindings zero. High-format STOP v3 passes first mapping
and correctly FAILs G305 stream1:5 eligible/4 consumed/1 expired. Original
control and old restart verdicts unchanged. Full8 windows30/29/1;2324 formal
versus2323 consumed,67 zeros,33 raw errors and1 public invalid are separate.
See rx-custody-media-hardware-20261115-r1 (101 inputs), source/firmware hashes
and actual short source spans. No new320 run after failure; next capture the
actual tail-expiry decision/absolute axis and wait/arm evidence, then repair.
No deadline/cache/credit waiver, E2E/AUTO/high-target/M0-M5 acceptance.


First actual STOP failure evidence v1 (2026-11-15):
stop_tail_evidence.py CAMPAIGN remains Python3/stdlib READ-ONLY, no flash/reset.
Matching manifest/capture pcm_stop_failure_version=1 requires actual core first
failure rows, per-cycle historical identity and explicit overflow. Old captures
remain on their old contract; no retrospective proof. Reports the actual local
cursor/deadline/drain-limit/consume-return branch, preserving STOP policy FAIL.
Completion-time existing Host/timer snapshots are not decision/IRQ causality;
only exact local interval/identity matches produce wall-time components.
No PCM/cache/credit/deadline change or new queue/task. Output JSON includes
failure_evidence/evidence_complete and always full_acceptance=false. Missing,
duplicate, malformed, overflow or inconsistent samples cannot pass the new
observation. The actual same-format hardware reproduction is a separate step.
Run: PYTHONPATH=tools/ws63_audio python3 -m unittest test_stop_tail_evidence
Models/builds do not access devices. See docs/ws63_audio/stop-tail-policy.md.


STOP sink wake repair (after aa96b65a observation milestone):
The real core/endpoint model reproduces cancellation after STOP arm and the
peer WAIT_STOP/pending0 failure to rearm. The fix keeps the same absolute sink
timer through after_source and every WAIT_STOP turn; empty/CANCEL still cancels.
No source generation, queue/credit/cache/r1/deadline change. Failed red/partial
candidates retained separately. Full host538/539 pass is software, no timer IRQ
latency/RF proof. Five affected PCM SDKs plus old four non-PCM software controls
are reported separately. See stop-tail-policy.md; fresh two-board acceptance
must retain the new actual-failure rows and all original policy/PCM verdicts.

STOP failure metadata guard (2026-11-15, read-only Python3):
Cycle assembly now rejects every unconsumed HOST/TIMER row, including malformed
or foreign generation/token rows. It cannot drop an orphan while constructing
an apparently clean per-STOP view. A new negative fixture first fails against
the old observer, then passes with the guard;945 tool tests pass. The four real
ecb STOP campaign JSONs remain identical, including original whole FAILs. No
firmware/threshold/PCM or device operation. Evidence: stop-failure-orphan-review-
20261115-r1; normal stop_tail_evidence.py CAMPAIGN CLI unchanged.


Restored receive-budget wake (2026-11-15):
The real core/endpoint timer model now reproduces a restored target BETWEEN
old silence ticks, after formal RX and before normal STOP. It advances only
actually selected arms, never invents a wake at target. Query chooses existing
earliest old/recovery/drain deadline; no PCM/r1/cache/credit/axis rebase. The
previous ready-without-have hypothesis is not a state normal ingress publishes.
Run test_host.py NEW --sanitize --temporary-build [--pool-1440]; outputs source,
commands,logs/JUnit/SHA to artifacts, no devices. Cases cover10/20ms,both nodes,
no/prior axis,DRAIN/CANCEL,seq wrap and actual callbacks/resource retirement.
Model success is not RF re-sync,E2E,640B hardware capability or M0-M5 success.
SDKs do not flash/reset. Authorized hardware tools are invoked separately;
software evidence rebuffer-wake-software-20261115-r1; source contract and limits
in docs/ws63_audio/stop-tail-policy.md.

2026-11-15 application-return boundary correction:
retirement_version1/prefix2 established only a Host-return barrier; its old
verdicts remain, with application_return_witness=false. New MEDIA builds use
iob_media_retirement_version=2 / PREFIX version3. The existing core delivered
slot must match the exact timed SDU AFTER application return, and the current
periodic borrowed slot supplies the full group. Merely queued, borrowed,
rejected, cancelled, consumed or stale frames cannot grant a witness. This is
a read-only bounded query of the existing pool, not a new history/PCM queue.
formal_us is the observation upper bound AFTER return proof, not a precise
callback timestamp, sink time or E2E latency. media_update_evidence.py also
requires the actual compiled query edge; legacy versions do not inherit it.
See native-update-install.md; phase-app-return-software-20261115-r1 retains
red/green models, build hashes and limits. No change to standard PCM/LLCP,
cache/r1/deadline/credit/radio. This read-only observer never operates devices.

Explicit local CANCEL STOP/START exercise (default OFF)
------------------------------------------------------
Append --pcm-stop-cancel to a normal build_audio.py --pcm-session --pcm-restart
profile. Python3/local SDK required. Builds firmware/artifacts only, no devices.
The local initiating endpoint uses the existing public CANCEL API; peer STOP
keeps DRAIN. Recovery/reconfiguration/media-update fixtures are rejected. No
wire, PCM, cache/r1/credit/timer/radio change. Flash/nRESET are separate explicit
serial_flash.py/control_campaign.py commands under the existing authorization.
Build/capture pcm_stop_cancel_version1 must match the unique STOP_CANCEL_SCOPE
and both real nonempty tail policies. Read-only stop_tail_evidence.py CAMPAIGN
writes JSON to stdout and never operates devices. It preserves original normal
checks/reports; cancellation is not successful consumption or radio loss. See
stop-tail-policy.md / stop-cancel-software-20261115-r1 for commands/hash/limits.

CANCEL scope revision2: --pcm-stop-cancel now emits typed build/capture2 and
STOP_CANCEL_SCOPE version2/streams=2. The old version1 repeated restart=1 and
correctly failed the original BOOT uniqueness check; that source/capture/FAIL
remain. No observer relaxation or stopping behavior change. Only the new
explicit2 uses the isolated field; versions0/1 retain their old verdicts.
See stop-cancel-scope-software-20261115-r1 and stop-tail-policy.md.

Security HCI instrumentation2 / read-only observer3 (2026-11-15)
---------------------------------------------------------------
The existing build_audio.py parent-auth profiles now select the pinned four
WS63 raw command IDs119c03/1c05/1c06/1c07 and normalized timer IDs1c03/1c05/
1c06/1c07. The same eight command and eight timer metadata tickets are reused;
no key payload logging or added PCM queues. Build/capture version2 and compiled
link-audit2 must match. Retirement-only task output carries four class rows;
generation identifies the snapshot, NOT individual commands. Query is boot-
global. Python3 tools/SDK dependencies, build commands and inputs/ELF/map are
preserved in each manifest; build never flashes/resets. Device operations remain
separate serial_flash.py/control_campaign.py under existing authorization.

Read-only: python3 tools/ws63_audio/security_hci_evidence.py CAPTURE_DIR
Inputs: verified two-board manifests/audits and actual boot-selected UART.
Output: JSON/stdout, exit0 for nonvacuous normal-role custody evidence only.
G requires real START and started timer, T real positive REPLY and started timer;
all four classes are separately reported, zero is NOT_EXERCISED. No Controller
producer-fence, per-command parent binding, secure recovery, command success,
air ACK, PCM/E2E or certification inferred. Version1 captures keep their legacy
observer2 verdicts, including T START unexercised and combined FAIL. Never edit
old captures/thresholds to get a pass. Parent-auth+recovery stays prohibited.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_security_hci_evidence
Host actual custody and timer fixtures: test_host.py NEW --sanitize
--temporary-build [--pool-1440]. All outputs go to artifacts; no devices.
See docs/ws63_audio/security-command-queue.txt for pinned ABI/unknowns/results.

Internal HCI event envelope custody (parent-auth only, instrumentation1)
----------------------------------------------------------------------
Purpose: track the pinned type162 handoff through the original internal FSM,
consumer and nested payload/envelope retirement. Shares the existing20 SM
metadata tickets; does not add native/PCM queues or credits. Normal dispatch
stays native; valid cancellation uses the audited native NULL-instance branch
because plain fsm_free frees only the outer envelope. No key/PCM inspection.

Python3/local SDK: build_audio.py parent-auth profiles enable the gate; builds
and host models do not operate devices. Read-only:
 python3 tools/ws63_audio/hci_event_evidence.py CAPTURE_DIR
Input: typed matched event1/owner2 manifests, compiled audit, held-reset UART.
Output: JSON/stdout; exit0 is nonzero event execution and resource custody only.
Missing/zero/cancel-only coverage does not prove execution. Header generation
is a boot-stat snapshot, not per-event parent binding. No future/Controller
producer fence, secure recovery, air result, E2E or M0-M5 acceptance inferred.
Legacy HCI captures retain their original verdicts. Model/test dependencies:
 test_host.py NEW --sanitize --temporary-build [--pool-1440]
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_hci_event_evidence
compiled_evidence.py shares exact FUNC-range and direct-instruction evidence
with the existing HCI audit. See security-command-queue.txt for original ABI,
source/firmware/log bindings and limitations. Flash/reset remain separate
serial_flash.py/control_campaign.py actions under the existing authorization;
this observer never flashes/resets. Parent-auth+recovery stays prohibited.

Selected native FSM node retirement (parent-auth, node instrumentation1)
-----------------------------------------------------------------------
Shares existing20 metadata tickets. One checked24B native-format reservation
is consumed by the original internal queue; original free RETURN releases its
identity. No new PCM queue/credit or private wire fields. No key payload read.
Python3/local SDK; build_audio.py builds only, never flashes/resets. Existing
parent-auth/probe combination restriction remains: each entry separately tested.
Read-only hci_event_evidence.py CAPTURE_DIR emits output2 for matching node1,
event1,owner2 manifests/audits/UART, otherwise retains legacy output1. Requires
actual node allocation/issue/free counts, exact boot/identity and bounded
retirement; zero/missing is not execution coverage. all-native/future/Controller
fence and secure recovery remain false. Cancellation/OOM hardware is separate.
Timer link audits use explicit free_gate to verify wrapper→original release;
discarded exits need precise map proof and are not runtime coverage. Reproduce:
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_hci_event_evidence test_timer_audit
 test_host.py NEW --sanitize --temporary-build [--pool-1440]
Raw outputs/artifacts, read-only JSON stdout, ABI/hash/limits in security-command-
queue.txt. Flash/nRESET remain separate authorized serial_flash/control_campaign
operations; this observer never operates devices or revises original verdicts.

Node-address handoff refinement: begin transfers the pointer to native free;
NODE_FREEING/token/pending remain until original free returns and end runs.
NULL pointer alone is not quiet. This avoids claiming a recycled address as the
old node and preserves unrelated frees. Immutable end-token checks remain;
this is not an all-heap raw-pointer double-free detector. See the retained
red/green recycle models and source-specific results in security-command-queue.

Controller derivation/task/message ABI audit (read-only)
------------------------------------------------------
Python3 and the local SDK binutils; inputs are the pinned original Controller
archive, saved ROM and an actual saved ELF. No flash/reset/device access:
 python3 tools/ws63_audio/audit_crypto_producers.py NEW --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --elf artifacts/ws63-audio/build-hci-node-recycle-secure320-node1-20261115-r1/ws63-audio.elf
NEW must not exist under artifacts/ws63-audio. Output: four extracted members,
ten exact functions/relocations, fourteen bounded ROM functions/bytes, seven
selected saved-ELF functions/trampolines, actual initial KDF table/symbols and
result.json with commands/input/output SHA256. Nine archive, nine ROM,
thirteen retirement and seven saved-ELF binding witnesses are separate.
It fails on changed pinned inputs, missing instruction/layout or ambiguous/
non-file-backed table. The saved table is not a live pointer/branch observation.
No key or IV values are read.0xb004f owner notifications and self kicks are
separate; zero counters/API return do not prove task/message/engine retirement.
This tool does not authorize secure recovery. Existing hardware results and
original FAILs remain independent. Tests (no devices):
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_crypto_producers test_firmware_equivalence
Native archive tests use pinned SDK; ROM/table fixtures test the reader, while
the CLI checks actual saved ROM/ELF. Full reproduction and remaining work:
docs/ws63_audio/child-crypto-observation.txt and security-command-queue.txt.
Retirement witnesses distinguish the DM0xb0098 trigger, separate worker,
triggered-flag clear before execute, later deletion request, native task free,
owner0xb004f message and dispatcher result0 versus1/2. An empty list, zero
trigger flag or callback return is not a whole-lifecycle proof. The tag cancel
has no active+60 load in the pinned range; this is not an executed cancellation
race. Global SM3 clear is not an authorized per-parent cancellation mechanism.
Saved-ELF target checks do not prove OS task destruction or a live KDF branch.

AUTH-only Controller RAM hash publication repair
------------------------------------------------
Ordinary build_audio.py --pcm-secure / --parent-auth-after-pcm contexts include
ws63_native_crypto_publish.c through a hash-pinned weak Controller overlay.
Default/non-auth image stays unchanged. Build only, no device writes/resets.
crypto-publish-link-audit.json requires both real RAM callers to reach the
strong replacement and the selected allocation/message/list/send order.
No new CLI capability, queue, native task format or secure recovery is added.
Host reproduction, no hardware:
 python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
Add --pool-1440 for storage-ABI models. test_crypto_publish uses actual new C;
its --native-order-red mode intentionally aborts on a minimal transcription
of the original enqueue/failure order, not the native RISC-V binary. Raw red,
LSan-environment failure and stack-output-path rejection are retained, not
hardware faults. Detailed contracts, commands, actual3SDK boundaries and
remaining Controller cancellation/engine/message work are in
 docs/ws63_audio/child-crypto-observation.txt.
No hardware OOM injection performed; serial_flash.py/control_campaign.py only
write/reset/run devices when separately invoked under existing authorization.

Real never-CONNECTED fault fixture (intrusive, explicit capture only)
-----------------------------------------------------------------
Dependencies: Python3 (capture uses local pyserial venv), pinned SDK/binutils,
local hs-openocd and the authorized J-Links. First flash the paired node1/node2
images through the existing separately authorized serial_flash.py flow; this
capture DOES NOT FLASH. Inputs: verified software capsule, its two secure320
builds/current component source and correct physical role mapping.
 /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/prehost_failure_campaign.py NEW --client 23121301 --software artifacts/ws63-audio/never-connected-software-20261115-r1
Client is node1/G; use23121305 only after swapping the installed node images.
It resets/halts devices, installs a temporary HARDWARE breakpoint at the real
sle_connect_remote_device entry, then holds peer nRESET while the client makes
a real native request. No synthetic callback, parameter write or private wire.
Boot-ready/re-examine separates Debug Module recovery from breakpoint setup.
Both OpenOCD servers bind localhost only; commands and owned process exits are
saved, timed-out RPC channels are not reused for presumed cleanup. Bounded
operations512;45s observation after actual resume, not PCM source duration.
Output under ignored artifacts: raw UART, reset offsets, full RPC/PC/command
proof and server logs. Capture exit0 means completed window and known fixture
cleanup, NOT successful native cleanup or PCM. Failures preserve all data;
do not start another reset while a recorded debugger process is still live.
Separate READ-ONLY acceptance (no pyserial/device connection):
 python3 tools/ws63_audio/prehost_failure_evidence.py artifacts/ws63-audio/NEW
It requires the actual breakpoint/peer-reset/resume order, no later client
reset, verified images/UART, unique fresh boot, real connFFFF failure followed
by partial/pre-watch/notification/HCI retirement. Missing/UNKNOWN/queued debt
fails. controlled_cleanup_pass is never PCM, automatic/secure recovery or M5.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_prehost_failure_evidence
Actual C model variants are in test_service_cache, invoked by test_host.py.
Details/limits/initial tool failures: docs/ws63_audio/peer-cache-retirement.md.

Controller crypto-worker handle custody (AUTH-only production)
------------------------------------------------------------
Checked create/destroy use the original one-worker constructor. Ordinary tasks
keep native behavior; no added task/queue/heap allocation. Native kernel delete
(or checked UNUSED) precedes handle storage-free; faults retain independent
debt even after ROM clears globals. parent_auth_queues includes this class,
without enabling secure recovery or certifying future producers/AES/KDF work.
Each auth SDK must pass crypto-worker-link-audit.json17 witnesses and presence
checks. Original aliases preserve FUNC sizes; same-member bypasses reject.
Read-only models: test_host.py NEW --sanitize --temporary-build [--pool-1440].
PYTHONPATH=tools/ws63_audio python3 -m unittest test_crypto_worker_link test_crypto_producers
Existing audit_crypto_producers.py also handles checked worker ELFs. No device
actions in these commands. One task-context SECURITY_CRYPTO_WORKER_RETIRED v1
record reports bounded counts/results; zeros are NOT_EXERCISED. Details:
docs/ws63_audio/controller-worker-custody.md (commands, hashes, failures, bounds).

Read-only nonempty worker observation:
 python3 tools/ws63_audio/hci_event_evidence.py CAPTURE --crypto-worker
Requires matching typed worker1 in capture/build, all17 compiled witnesses,
unique complete quiet retirement counts, same-parent snapshot/order and clean
reset window. Allocated=deleted+already_gone=freed must be nonzero; zero or
creation-failure-only snapshots are NOT_EXERCISED. Unknown/malformed/overflow/
fault/debt does not pass. No key, address or live device reads. Default invocation
keeps the legacy JSON contract. control_campaign copies the manifest's typed
worker version; campaign_profile rejects mixed/unsupported pairs before devices.
Tests: test_crypto_worker_evidence (synthetic readers), existing hci/control
tests and legacy replay. Never counts this as worker computation, native KDF/
AES/message/future closure, software recovery or PCM delivery.

Controller RAM80 task custody (AUTH-only, software milestone)
The existing publisher now registers a producer before allocation; the fixed8
metadata tickets span task publication, callback return, actual dts_free return
and producer return. Active/callback cancellation is deferred. It does not fence
AES64, engine work, native owner-message dispatch or future producers. Secure
recovery remains prohibited. No PCM pool/credit/radio/cache/threshold changes.
Builds require crypto-tasks-link-audit.json12 witnesses, retirement presence and
crypto_task_custody_version1. audit_crypto_producers.py additionally extracts
six pinned queue/private-message ROM functions and the actual strong source
bindings. The CLI is read-only; no device programming/reset or key output.
Run models/tools with the documented test_host.py and unittest commands above;
test_crypto_tasks composes production publisher/custody with native lifecycle
models. test_crypto_tasks_link checks positive and counterexample witnesses.
Artifacts retain source snapshots, ELF/map, original refusals and audit JSON.
Details/commands/limits: docs/ws63_audio/controller-ram-task-custody.md.
Zero RAM allocations are NOT_EXERCISED, even when an ECC worker ran. A quiet
boot-global row is neither per-generation ownership nor a safe-reconnect fence.

Native AES queue/state gate (AUTH-only, not an engine/producer fence)
ws63_native_aes_quiet reads the original queue/state and pinned AES/ISR bindings
under single-core IRQ exclusion in task context. It adds no payload storage,
heap, task, credit, radio changes or algorithm execution. The finite snapshot
is deliberately not a full future-producer/callback/engine/message fence.
SDKs require crypto-aes-quiet-link-audit.json14 witnesses and retirement
snapshot presence. crypto_aes_quiet_version1 is typed/paired before devices;
old manifests preserve their old mode. No secure recovery guard is removed.
audit_crypto_producers.py now also extracts three exact AES init/global-clear/
ISR-registration ROM functions and verifies the actual saved-ELF IRQ path.
This audit only reads files, never programs/resets devices or observes keys.
Use existing test_host.py/unittest/audit CLI commands; outputs remain under
artifacts/ws63-audio. test_aes_quiet composes production C with native memory
models; test_aes_quiet_link includes binding, IRQ-chain and version negatives.
Details, known private-allocation gap, commands and limits:
 docs/ws63_audio/controller-aes-boundary.md.

AES64 native task custody (AUTH-only, snapshot2 + task1)
The source constructor and event13 wrapper bind after actual Controller crypto
init, with pinned preconditions/readback. Original AES algorithm, ISR/native
callback affinity, result/tag ABI and native completion function remain. Fixed8
metadata tickets span private producer through callback and native free return.
RAM/AES cancellation isolates both queues; active borrows defer. No media pool,
credit, radio, timing or extra task. Secure recovery remains prohibited until
engine/message/future-source and generation boundaries are actually closed.
SDK requires crypto-aes-tasks-link-audit.json20 witnesses, snapshot2, task1
presence; campaign rejects mixed/invalid pairs before touching devices.
Read-only audit_crypto_producers handles both old snapshot1 and new bindings;
platform IRQ storage uses exact relocatable ELF B20 symbol, ROM tables stay
pinned. The1B message witness also recognizes the exact checked PRIVATE1
callee-saved register reuse; this is not general CFG proof. No device writes.
Tests: test_aes_tasks composes actual RAM/AES/queue production C with native
heap/IRQ/FSM models; test_aes_tasks_link tests compiled witnesses/versions.
Use existing host/unittest/audit commands. Details and open boundaries:
 docs/ws63_audio/controller-aes-boundary.md (AES64 task section).

Controller crypto messages (AUTH-only; no future/recovery claim)
Production ws63_native_crypto_messages follows native FIFO and callback results;
20 metadata tickets are not a message/PCM pool. LOS_MemFree interception keeps
actual return status and address handoff; uncertain/failed objects are quarantined.
audit_crypto_messages.py NAME --rom PINNED_ROM --elf CANDIDATE_ELF
  Python3 + bundled RISC-V objdump/nm; reads pinned library/ROM/OSAL/kernel source
  and ELF; writes a fresh artifacts/ws63-audio/NAME with commands, bounded ROM,
  exact FUNC witnesses, source hashes and static result. Does not flash/reset or
  change devices. Use build_audio.py's normal AUTH configuration, not an alternate
  build entry. Default non-AUTH image remains unchanged. Tests: test_crypto_messages
  (production C + native models), test_crypto_messages_link, test_crypto_message_evidence.
crypto_message_evidence.py CAPTURE_DIRECTORY
  Read-only Python3, reuses verified build/HCI/worker campaign and boot selection;
  requires typed message1,14 compiled witnesses, one complete post-retirement row
  per board. Outputs JSON to stdout; no flash/reset/device mutation. Empty lifecycle
  is NOT_EXERCISED, failure is nonzero exit. Reports boot custody, NOT per-message
  parent identity, future-source closure, encryption correctness or secure recovery.
  Firmware/raw UART/waves/output remain artifacts/, tool and tests stay in Git.

Parent KDF epoch admission (AUTH-only; persistent closure, not native reuse)
ws63_native_crypto_epoch binds the private parent's acb/generation/Host owner;
exact native callback+tag gets ticket generation. Publication/callback recheck,
close after parent gone and known custody gates before retire. No extra media
pool/task/credit. Retired tombstone cannot reopen; recovery guard is unchanged.
audit_crypto_epoch.py NAME --elf CANDIDATE_ELF
  Python3 + bundled RISC-V binutils, reads pinned Controller archive and ELF;
  fresh artifacts/ws63-audio/NAME stores exact original owner/callback evidence,
  compiled FUNC witnesses, commands/hashes. No flashing/reset/device mutation.
crypto_epoch_evidence.py CAPTURE_DIRECTORY
  Read-only Python3; verified message/HCI/worker/build and selected boot epoch,
  requires paired crypto_parent_epoch_version1 and14 compiled witnesses. JSON
  stdout/nonzero on incomplete/failed/unexercised normal parent KDF lifetime.
  Does not prove closed-request hardware rejection, rebind, full producer or
  generation fence, secure recovery, PCM or M0-M5. Synthetic fixtures remain
  test_crypto_epoch_link/test_crypto_epoch_evidence; production-C models in
  test_crypto_epoch and six composed test_aes_tasks epoch-* cases.

RAM/AES actual kernel-free custody (AUTH-only, task_heap1)
ws63_native_task_heap shares layout/receipt/routing logic; receipt lives in each
existing task ticket. Kernel0 plus outer loans is required to retire; unknown/
failed frees stay pending/fault. Message hook routes only exact allocation bases.
audit_task_heap.py NAME --elf CANDIDATE_ELF
  Python3 + bundled RISC-V binutils; reads ELF and writes fresh artifacts/
  ws63-audio/NAME with exact FUNC witnesses/commands/hashes. No devices modified.
  Reuse audit_crypto_messages for pinned ROM/backend/pool evidence. In-FUNC
  move-only tail-thunk recognition is bounded, not a CFG/all-path proof.
task_heap_evidence.py CAPTURE_DIRECTORY
  Read-only Python3, verifies paired task_heap1/build/epoch/message/HCI/worker and
  selected boot rows, compares kernel counts with final RAM/AES loan retirement;
  JSON stdout, nonzero for failure or NOT_EXERCISED. No flashing/reset/device I/O.
  Does not certify negative kernel paths, future producers, generations or PCM.
  Tests: test_task_heap, eight composed RAM/AES heap-* cases, adjacent message
  free counterexample; test_task_heap_link/test_task_heap_evidence. Normal original
  verdicts and data/radio/cache/credit remain unchanged; recovery stays guarded.

Native ECC constructor/completion boundary (AUTH-only, ecc_boundary1)
ws63_native_ecc_boundary preserves original144B constructor,129B scratch and
RAM execution. Holds bounded call loans before private work and pop/callback,
checks native table/queue/state/scratch without reading keys or payloads.
Not allocator receipts, algorithm results, future sources or recovery proof.
audit_ecc_boundary.py NAME --elf CANDIDATE_ELF --rom ROM_BACKUP
  Python3 + bundled RISC-V binutils; pinned archive/ROM and actual ELF inputs.
  Fresh artifacts/ws63-audio/NAME contains function-only asm,JSON,commands,SHA.
  No device/flash/reset; debug constant region is excluded from FUNC evidence.
ecc_boundary_evidence.py CAPTURE_DIRECTORY
  Read-only strict paired ecc_boundary1/task_heap1 audit and boot rows; JSON
  stdout/nonzero for missing or failing evidence. Zero loans=NOT_EXERCISED;
  even observed loans do not establish ECC allocation/free or known answers.
  No device/flash/reset. Test_ecc_boundary has33 native model scenarios, three
  AES lifecycle debt models; test_ecc_boundary_evidence tests strict evidence.
  ABI/scope/current limits: docs/ws63_audio/controller-ecc-boundary.md.

SLE Host crypto reference (read-only extension to audit_service_abi --security)
  Same Python3/bundled-binutils extraction, now also pins libbt_host.a and
  extracts Host ECDH reserve/cache functions with the existing GLE/common/
  Controller references. Fresh artifacts/NAME records exact function owners,
  relocations, hashes and argv. No device, flash/reset or runtime key access.
  Controller144/129 zero counts do not measure SLE Host ECDH. Neither static
  call sites nor void mp_var_free return prove algorithm/kernel/recovery.
  Interpretation/evidence: docs/ws63_audio/sle-host-crypto-reference.md.

Host MP ROM / installed ELF / postprocessed BIN reference (2026-11-16)
  Reuses audit_service_abi.py; requires Python3 stdlib, pinned four SDK archives,
  bundled RISC-V binutils, the saved ROM and exact candidate ELF. Optional BIN
  must be the matching postprocessed application image, not a signed package.
  python3 tools/ws63_audio/audit_service_abi.py FRESH --security \
    --rom ROM_BACKUP --layout-elf CANDIDATE_ELF [--image-bin APPLICATION_BIN]
  Writes fresh artifacts/ws63-audio/FRESH:109 function extracts, owners/sections,
  relocations, commands/hashes, bounded ROM asm, two file-backed ELF veneers,
  selected linked routes/callers, metadata addresses and host-mp-reference.json.
  Exact .patch.text.on.flash is allowed only for mp_seckey_patch. All extracts
  remain unique FUNC/range bounded; ELF veneers beyond the saved ROM are not ROM.
  Optional BIN validates current Version1 long-patch tables and decodes the
  configured jump at its original ROM PC. An ELF zero template is not live state.
  No keys/scratch contents, device I/O, flashing or resets; no algorithm, actual
  kernel-free receipt, exhaustive caller/future-generation or recovery claim.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_audit_service_abi
  Boundary/negative fixtures cover ROM limits, changed witnesses, sized callers,
  signed patch jumps, truncation, wrong schemas/targets and malformed tables.
  Ordinary --events extraction is retained as a separate regression selection.
  See sle-host-crypto-reference.md for exact commands, input/output hashes and
  the separately archived, post-RELEASE halt/read/resume diagnostic snapshots.
  Their all-192-comparator literal mismatch remains FAIL; matching slot51 is
  narrower readback evidence and does not prove patch execution or crypto.

Wrong-child-key recorded fault boot (2026-11-15; offline only)
-----------------------------------------------------------
python3 tools/ws63_audio/secure_pcm_evidence.py artifacts/ws63-audio/RUN/23121301.uart.bin --role 0 --target-role 0 --fault-exit --campaign artifacts/ws63-audio/RUN/campaign.json
Role0/1 means actual G/T; target-role selects the existing one-bit child-key
fixture, not the serial. Requires the declared signed build and all manifest
files to match SHA, typed secure/target/node declarations, recorded reset and
one unique PCM/control boot. Keeps FAIL visible. Exceptions anywhere after
the reset, including before BOOT, fail the separate selection check. The
existing fault-exit-v1, normal-exit and successful-child predicates are unchanged.
No flash, reset, device access or original-result rewriting. This selects
evidence; it does not prove that PCM reached the wrong-key data path. Missing
actual TX/RX rejection remains a failed/unexercised data-negative observation.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_secure_pcm_evidence
Inputs/outputs and limits: docs/ws63_audio/secure-pcm-entry.txt, 2026-11-15 entry.

Fault source-time metadata (2026-11-15; default formal PCM owner only)
-------------------------------------------------------------------
The build/campaign declares paired typed pcm_fault_source_version=1 outside
cold-control. It emits at most one FAULT_SOURCE_RUN per existing retained fault
snapshot after parked rearm, actual media/timer and parent retirement; encrypted
control additionally waits for parent_auth_retired(). No new PCM pool, task,
queue, credit, ownership release, full-report bypass or recovery admission.

Use the existing read-only wrong-key command with --fault-exit --campaign.
When build+capture declare version1, secure_pcm_evidence.py also requires this
record and matching PCM period; historical version0 predicates stay unchanged.
The JSON fault_source member reports local first-to-last generation completion
and first-completion-to-observed-close spans. Neither is the 45s observation
window, configured duration, source CPU time or calibrated end-to-end latency.
Zero generated frames are NOT_EXERCISED with null duration, never a data pass.
Missing/duplicate/overflow, wrong parent/session, bad times or early output fail
this observation. It never edits original UART/control verdicts or any device.

Tests: python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
Host models: python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
Add --pool-1440 for storage-ABI models; those are not RF acceptance. SDK build,
flash/reset commands and interpretation are in docs/ws63_audio/secure-pcm-entry.txt.

Fault metadata readiness correction: normal reports_ready keeps dead LLCP
history, whereas the fault outlet requires actual closed LLCP and peer absence
through audio_service_session_fault_reports_ready. The old missing-row run
remains FAIL. Two role mappings now have real version1 source rows and safe
fault retirement; normal320B regression retains its original aggregate FAILs
and four unpaired zero/native-error counts. Evidence and reproduction:
docs/ws63_audio/secure-pcm-entry.txt, 2026-11-16 entry. No secure-reuse waiver.

Host MP custody1 (AUTH builds; kernel receipt, not recovery acceptance)
--------------------------------------------------------------------
The original ROM init/free and math stay in use. One IRQ-protected metadata
loan covers the shared2368B scratch; no new payload pool/task. Unsupported
void-init reentry/ISR/wrong owner fails fatally rather than returning apparent
success; failed kernel free retains a sticky loan. ROM-internal/future callers
and per-calculation parent generations remain unproved; secure reuse is guarded.

build_audio.py declares crypto_host_mp_version1 and saves host-mp-link-audit.json
using audit_service_abi.host_mp_linked, pinned ROM identities and sized FUNC
checks. Build only; does not flash/reset. Existing control_campaign.py copies
the typed version and, when separately invoked, resets/captures authorized boards.
python3 tools/ws63_audio/task_heap_evidence.py CAPTURE
  Python3 stdlib, saved verified build/capture+UART. Read-only JSON output and
  exit1 for missing/failed/NOT_EXERCISED evidence; no device writes/reset. Version1
  adds exact Host MP counters/loan/real kernel and cold-order checks; version0
  retains prior RAM/AES checks. It never declares algorithm/recovery/PCM success.
Tests: test_host.py NEW --sanitize --temporary-build [--pool-1440];
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_audit_service_abi test_task_heap_evidence
Inputs, limits, failure records and commands: docs/ws63_audio/sle-host-crypto-reference.md.

2026-11-16 First-TX envelope boundary (diagnostic, default OFF)
----------------------------------------------------------
build_audio.py --pcm-tx-envelope requires the existing secure <=640B PCM layout
entry. It adds a single per-boot owned-input and post-original-START snapshot,
not a new sender/header/queue. Build-only command; no device reset or flash.
Keep the original secure320 command and append only this flag. Paired campaign
manifest revisions must match. Legacy PCM_LAYOUT v1 and PCM acceptance remain
unchanged. Output after retirement: TX_ENVELOPE_SCOPE/OWNER/MEMORY/TIME/DATA.
SED offsets[38,62) are NOT read and are emitted as an explicitly marked zero
hole (key/IV); all other bytes retain the196B layout. No secret-key logging.

Offline checker (no probe/UART writes; reads raw saved UART and typed manifest):
  PYTHONPATH=tools/ws63_audio python3 - <<'PYCODE'
  import json
  from pathlib import Path
  from pcm_session_evidence import native_tx_envelope_observation
  # Replace saved.uart.bin, node1/2, and revision with the recorded manifest.
  print(json.dumps(native_tx_envelope_observation(Path('saved.uart.bin').read_bytes(),1,1),indent=2))
  PYCODE
Checks bounded geometry, SAME legacy-layout ticket/owner/counter, PCM edges,
PD byte offset and L+MIC, installed SED22, immutable prefix, copy brackets and
redaction. Missing/changed/malformed evidence fails; header_owner_proven and
full_acceptance stay false. No prefix-as-header decoding and no PCM repair.
The new SDK link audit uses actual ELF FUNC ranges and an exact9-instruction
GCC native-return outline recognizer, rejecting a bypass or unknown outline.

Reuse audit_radio_reference.py NEW --schedule for pinned3322/3372 signed-image
and complete main-segment identity, filler/caller/descriptor spans and decoder
anchors. Dependencies: existing local signed binaries, LLVM tools and retained
reference artifacts (same as schedule audit). Output only a NEW artifacts dir.
No device access/build/mutation of reference SDKs. H=2/5 mode mapping stays
unproven. Details, budget/ownership contract and verification limits live in
docs/ws63_audio/tx-alignment-evidence.txt; artifacts contain commands/hashes.

Completed first-envelope pair analysis (read-only, no device actions):
  python3 tools/ws63_audio/pcm_session_evidence.py --tx-envelope CAPTURE_DIR
Rechecks existing common OPEN/first-event/live-map evidence, selects the one
recorded reset boot, pairs the first native TX and peer RX by base+ordinal
(the actual receive_identity extraction), and checks full320B samples. It does
not equate native and RX epochs or search for a conveniently matching payload.
If first counters do not match, result stays UNKNOWN rather than pairing the
next packet. A captured prefix followed by truncated PCM is a content FAILURE,
even when observation_pass=true (valid observation, not PCM success).
Optional formal SAMPLE matching is separate: same receiver public-context
generation (its TX/RX handles share the core context generation), adapter16-bit
sequence and full-buffer CRC after callback validation. This is not decoding
the standard SDU number, and is restricted to this single-stream/no-restart
fixture; native/peer generations and RX epochs are not substituted. First sink
per-frame consumption is not proved by aggregate counts. CLI exit0 certifies
the bounded observation, never original control or M0-M5 acceptance. Inputs:
campaign.json, control-result.json, two saved UARTs; JSON to stdout. Redirect
to a NEW analysis file in artifacts. No firmware modification or device I/O.

Owned-TX storage policy v1 (2026-11-16)
------------------------------------
Normal component-owned TX now aligns forward to4 INSIDE each reserved block,
checks remaining payload+MIC capacity, and restores the allocator's original
block+2 node only on safe rollback/retired close. No header is inserted. This
is a component memory policy, not universal silicon/AES/PHY certification.
Formal build_audio.py PCM entries need NO layout/legacy-align flag for it.
The old --pcm-tx-align4 capture entry is retained as an explicit alias. Only
--pcm-tx-unaligned-probe selects the bad-address counterexample, requiring
fresh secure baseline envelope/layout and excluding legacy align/high session.
Build commands do not flash/reset. Existing serial_flash/control_campaign do.

Manifests/expected captures carry typed pcm_tx_storage_version/alignment/probe;
BOOT PCM_TX_STORAGE reports the selected policy, and analyze_control checks it
without changing old version0 results. This declaration is not a PD/RF/app
success. New normal entries have alignment4, no probe and may omit all captures.

native_tx_contract.py uses profile_contract_version2: default plain/secure now
compile actual owner WITHOUT component capture hooks. A post-producer-return
read-only fixture observes the still-owned node/PD/payload. Legacy alias/probe
uses the component hook. The original four vendor constructor sections remain
unchanged and executed. Allocator/MIC query/time/list/retire are still fixtures.
The1440B and dual1440B cases reserve nonoverlapping model EM; they are not a new
board EM configuration or proof of cipher, fragmentation, MAC airtime or RF.
Keep old frozen drivers for old profile meanings. Each case's exact length,
number of captures and fixed model node address are independently checked.
See docs/ws63_audio/tx-alignment-evidence.txt for source/budget/failure evidence.

Native input length accounting (radio_buffer_contract_version=1)
---------------------------------------------------------------
The existing plan/business/native adapter now distinguishes model PHY-data
PDU+MIC from the proven single-SDU native input SDU+MIC. The default generic
buffer contract remains COMPLETE_PDU; the WS63 adapter explicitly selects
SINGLE_SDU and rejects an unimplemented fragmented input mapping. This never
subtracts bytes from the PHY airtime oracle or installs a header.

build_audio.py records the typed subrevision; control_campaign.py copies it.
The frozen task-only RADIO_BUFFER_CONTRACT record is emitted after retirement,
one per review, with actual local usable capacity and separately calculated
native/PHY extents. No new per-frame capture, ISR callback, pool or task.

business_review_evidence.py (read-only --phy or --map workflow) requires the
matching declaration, recomputes capacity independently and keeps all timing,
lease, native/peer/proof gates. Old manifests retain the original semantics;
a marker with missing/old metadata cannot upgrade a report. The linked build
check verifies actual calls to the shared audio_iob_buffer_measure function.

Tests: test_iob_plan/test_iob_airtime/test_iob_business/test_radio_planner in the
host model suite and test_business_review_evidence.py cover exact capacity,
unchanged full airtime, mode refusal, pairing and malformed/missing records.
The analyzer does not operate hardware. build_audio.py builds only;
control_campaign.py still resets/captures the explicitly selected authorized
pair. These observations do not prove header generation, physical RF overhead,
end-to-end latency, a resource lease, automatic selection/switching or M0-M5.

Normal PCM map-bound replay (no device access):
  python3 tools/ws63_audio/channel_map_evidence.py COMPLETED_CAPTURE > /tmp/ws63-map.json
  python3 tools/ws63_audio/business_review_evidence.py COMPLETED_CAPTURE --map /tmp/ws63-map.json

--map independently reruns the complete map observer, requires exactly the same
saved map result and clean selected UART hashes/role/wire, and then checks the
frozen business/buffer records. It is usable for normal GFSK captures. It is
NOT a substitute PHY-register/airtime witness; physical_bound_verified and
execution_authorized stay false. The historical --phy path still requires its
explicit PSK candidate PHY evidence and retains its previous output semantics.


Parameter acceptance versus actual update scope (2026-11-16)
-----------------------------------------------------------
Current phase-only execution uses the shared core
 audio_iob_update_phase_match predicate at service label preview and final
native installation. Unknown shapes return UNSUPPORTED before label
publication; live resource/map/security checks remain separate. This is the
current execution boundary, not final AUTO capability or standard legality.
The original complete accepted wire identity, including old instant, is still
checked separately. test_iob_update exercises every encoded bit; actual
service-parameter scope tests exercise local and passive peer rejection with
explicit native translation/transport fixtures. Host tests never operate boards.

Read-only full-geometry ABI reference (no flash/reset):
 python3 tools/ws63_audio/audit_iob_abi.py NEW --schedule-future-only \
   --rom SAVED_PINNED_WS63_ROM --layout-elf SAVED_WS63_AUDIO_ELF
Existing pinned tools/library/ROM and cross-objdump are required. Outputs are
new artifacts/ws63-audio/NEW: original objects, function disassembly, commands,
hashes, and result.json. geometry_path separately witnesses the immediate
full update API and period/duration field moves; the four-word with-instant
path does not carry those durations. The original archive constructor is
extracted separately from the component's same-name wrapper. Real instruction
columns are required; substituted data/calls/fields fail tests. It does NOT
prove safe invocation at an effective event, complete argument initialization,
priority/timing cost, old EEQ exclusion, radio/nonce/map/security continuity or
full AUTO. Do not call that immediate API in an active stream from this report.
See native-update-install.md for evidence, remaining implementation and exact
software/hardware coverage. Existing build_audio builds only; board tools keep
their explicitly selected flash/nRESET effects and retirement guards.

Timed TX rejection frontier (version1; read-only)
-----------------------------------------------
Reuse the four SERVICE_REJECT records. SERVICE_REJECT_FRONTIER adds one task
clock after immutable collection selection, before native submission. The
SERVICE_TX_FRONTIER_SCOPE reports the exact final source generation, recorded
samples and omitted rejections. No new PCM queue/credit or send entry. New
build/capture metadata pcm_tx_frontier_version is1 only for timed PCM; compiled
record presence is checked. Legacy SERVICE_REJECT lines keep their old ABI.

 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier SELECTED_UART \
   --parent PARENT_GENERATION --generation SOURCE_GENERATION

Uses Python3 and saved UART only, outputs JSON with SHA to stdout; no device,
flash/reset or input mutation. Select a single boot from the campaign first.
Joins the exact slot/generation/ticket. Missing/duplicate/invalid clocks and
omitted-count inconsistencies fail. An empty ledger is NOT_EXERCISED. Omitted
samples remain explicit, so observation_pass never means all rejections are
attributed. Classification separates selection timeout, window already passed
before native, native interval crossing window and unknown timeout; intervals
include preemption/waits/checks and are NOT pure copy/CPU or calibrated timing.
It neither changes old capture results nor proves RF loss, TX ACK, application
delivery/consumption, AUTO or PCM quality. See native-tx-copy.md for evidence.

Native TX attempt bracket (isolated diagnostic, default OFF)
-----------------------------------------------------------
Add --pcm-tx-native-frontier to the existing explicit --iob-media-update
profile only. The normal send entry, PCM/window/credit/retirement rules stay.
No new task/PCM pool; one latest scalar native attempt is read by exact owner/
parent/source/ticket and copied into the existing first-four rejection ledger.
Three extra clocks perturb timing; neither zero overhead nor optimization is
claimed. Existing source buffers never become a diagnostic loan. Flags denote
reached acceptance clocks; tentative publication is not accepted or RF ACK.

Read-only saved single-boot observation, requiring Python3:
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier SELECTED_UART \
   --parent P --generation S --native

Outputs JSON/SHA; never flashes/resets/modifies inputs. Requires exact READY/
caller/native identities, serial, return and monotonic reached clock brackets.
Missing/alias/old fields or clocks fail; omitted samples remain incomplete.
Without --native the old v1 result remains identical. unlock_us is a timestamp
BEFORE restoring IRQ, not the restore instant. Entry/locked clocks bracket
operations with clock/prologue uncertainty, not a measured IRQ duration. Copy
interval includes checks/slot selection. See native-tx-copy.md for all points.

build_audio.py verifies typed pcm_tx_native_frontier_version, compiled record,
original three-clock acceptance audit and separate linked_native_frontier
witness. Tests reuse the existing native owner fixture, explicitly not ROM/RF.
Builder builds only; original serial_flash/control_campaign device effects and
strict authorized retirement gates are unchanged. Do not infer full AUTO,
PCM quality, calibrated E2E or M0-M5 from this diagnostic.

2026-11-16 同一选窗三投影：audit_radio_math.py NEW 仍从固定8fde50e6独立取原C/头
与当前C/头比较900000例；不访问/修改设备。build_audio实际ELF审计显式选择
shared_projection=True，必须collect→project3→task_project以及single→task_project、
worker→unproject各实际调用边和原非零rate除法/零rate旁路，不用符号存在替代。
stack_audit.py BUILD artifacts/ws63-audio/NEW 沿真实direct边纳入project3/worker及
MEDIA update/cutover入口，各同时驻留分支分开，缺边/边深度未知继续UNKNOWN。
模型、静态、构建不等于硬件提速或Host上界。原命令/依赖/输出和设备修改边界不变。

431db689共享投影候选8轮未证明收益，正式C已恢复原单点；build默认审计也回原模式。
shared_projection=True仍用于审计该历史B ELF，不能将其套到当前A源码/镜像。
405组件输入精确复用7d5，软件/硬件/撤回证据见native-tx-copy.md末节和artifacts。

First checked RX envelope (isolated diagnostic, default OFF)
----------------------------------------------------------
Build the existing secure320 first-TX profile with --pcm-layout-capture
--pcm-tx-envelope --pcm-rx-envelope. Builder produces firmware only; it does
not flash/reset. The existing serial_flash/control_campaign commands do affect
devices and retain their prior authorization/retirement gates. Both manifests
must carry typed pcm_rx_envelope_version=1. No extra media pool/task/credit.

 python3 tools/ws63_audio/pcm_session_evidence.py --rx-envelope COMPLETED_CAPTURE

Python3, saved paired campaign/UART only; JSON/SHA to stdout, no device access
or input changes. It validates first RXPD72/redacted SED196 BEFORE free, the
existing same-RX PCM sample, exact known fields/geometry/clock and paired TX
content. It rejects missing/duplicate chunks, truncation, old owner, wrong
profile and key-hole exposure. No header parsing/standard SDU/RF claim; unknown
RXPD fields stay raw. SED key/IV [38,62) are never read into the record. First
cohort only, overflow0 is not all-frame coverage. Invalid first capture is
never replaced by a later one. All output uses existing post-retirement task
report; ISR has bounded copies/clocks, no printing. No prefix before RX block
is read. linked_rx_envelope audits selected actual ELF call edges, including
only the exact two-instruction compiler-local release thunk; not a full DMA/
IRQ proof. Tests execute actual capture C plus the existing ownership fixture;
EM/clock/allocator/free are fixtures, not hardware. See tx-alignment-evidence.txt.

Selected upstream framing responsibility audit
---------------------------------------------
 Python3 + local pinned RV32 binutils, Controller017a, Hostb7f381 and savedROM:
 python3 tools/ws63_audio/audit_iob_abi.py NEW_NAME --framing-only \
   --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin \
   --layout-elf artifacts/ws63-audio/BUILD/ws63-audio.elf

--layout-elf is optional and binds the three ROM-outside callback veneers to
that actual ELF. Ten selected object sections plus relocation/call/store
witnesses reuse the TX construction audit. Outputs a new artifacts/ws63-audio
subdir with inputs/commands/objects/sections/ROM slices/linked callbacks and
result.json. No devices, USB, network, flash, reset, QEMU or input mutation.
A real ISO allocator is not a null stub; a sync-named API is not necessarily
an ISO codec. Selected Host ACL callees/indirect RX callbacks and silicon
framing remain explicit unknowns. Only three fixed zero-sized FUNC veneers
are resolved as one 4-byte jump in the actual AX callback section; ff padding
is not code and other zero-sized symbols are not guessed. ROM allocator calls
beyond the shorter retained dump are NEVER disassembled from empty bytes.
Header ownership/standard SDU/RF/full_acceptance remain false even when all
selected witnesses match. See tx-alignment-evidence.txt for actual two-board
observations and the outstanding standard-data-plane boundary.

Standard periodic adaptation C (software milestone, no native activation)
------------------------------------------------------------------------
core/audio_iob_frame.c encodes/decodes only the3B periodic adaptation body head
and N data bytes. audio_periodic_push_framed validates encoded SDU/segment and
uses the SAME existing fixed reassembly pool and task poll. It is not an
alternate IOB sender; native WS63 pure-PCM input is not automatically switched.
No type/PDU/group prefix, MIC, CRC or clock is silently fabricated. Unknown
aperiodic/SDU bit5 modes are rejected. See docs/ws63_audio/sync-frame-contract.md.

 python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
 python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --temporary-build --pool-1440
 python3 -m unittest discover -s tools/ws63_audio -p 'test_iob_frame_codec.py'

Host tests require CMake/clang/ASan; the independent vector test uses Python3
stdlib ctypes plus /usr/bin/gcc to compile the actual codec in a temporary
directory. Fixed standard vectors, malformed fields, alias/capacity/transaction
checks are independent of the C round-trip loop. Test_iob_frame C executes real
codec/reassembly/core/application/digital sink, with explicit transport/clock/
Controller identity/control fixtures. Outputs host logs/source/JUnit under
artifacts; no board, USB, network, reset or flash. No native SDU/RF/M0-M5 claim.

--framing-only now retains eleven selected sections, following the Host ACL
packet callee's actual ACB length/credit, HCI handle/length and payload copy.
New call/offset/selector counterexamples fail closed; hardware ownership and
unexpanded consumers remain explicit. The previous ten-section audit is
retained as historical evidence, not silently replaced.

Complete periodic SDU preparation (software follow-up)
----------------------------------------------------
audio_iob_periodic_sdu_encode takes a COMPLETE borrowed SDU plus explicit
business-byte geometry and selected fragment index. Shared shape supplies
count/offset/capacity/segment for TX and RX. Fixed max geometry retains empty
tail PDUs and SDU identity; no queue/cursor/credit, implicit native submit or
second reassembly implementation. Rejects overlaps with the ENTIRE actual SDU,
including an unselected tail. Body length excludes MIC/CRC/outer link fields.
Native input is unchanged until its actual responsibility/layout is proved.

Use the same test_host commands above. CTest now includes
periodic_complete_sdu_fragment_and_reassemble, and the independent Python C
vector test has8 methods. Final819/820 host suites include actual producer ->
existing receiver plus original formal core/sink tests; transport/clock/native
identity/control are fixtures. Counts1307/2748 are low-level model SDUs,
including zero SDUs, not application PCM hardware reception. No board or QEMU
execution occurs in these commands. Artifacts include immutable sources,
commands, JUnit, logs, builds and image/layout comparison.

--framing-only now retains12 sections. Exact IOB recv265 predicate/free/
MIC-failure-call/normal-forward witnesses describe ONLY that consumer; no
physical MIC identity, full producer map or adaptation selector is inferred.
Original r1 overbroad observation key is retained in evidence; final r2 uses
only the observed routing name. See sync-frame-contract.md for remaining gates.

Framing audit version2 (5c11b3c1 successor) now retains20 selected sections.
Same --framing-only command/ROM/ELF inputs; read-only, no device access.
It adds original create/init/init_sed/update_sed, an ACB RX-header comparison,
and the Controller-side HCI ICB input/allocator/no-op consumer. The HCI direction
is Host -> Controller, NOT air RX. Raw env60/61 -> SED168/154 instructions are
positive witnesses only; no hardware adaptation-mode or head-length enum is
inferred. Original ACB software subtraction/read does not authorize IOB skip2.
All exact witnesses have counterexamples; version2 still reports header owner,
actual standard SDU identity and full acceptance false. No alternate HCI sender
is installed. Limits, scope, initial counterexample corrections and output paths
are maintained in docs/ws63_audio/sync-frame-contract.md.

Native input contract2: ws63_native_tx_open takes raw INPUT bytes before any
Controller MIC, independent of AUDIO_MAX_SDU. Descriptor width2047, live block/
EM extent, allocator headroom, align4, MIC, generation/security, owner and actual
retirement still apply. This is storage admission, not service/airtime/mode
support. Public SSAP/PCM/configuration/planner gates are unchanged. Native
capacity.maximum_sdu retains its internal legacy name but counts INPUT bytes;
buffer_bytes is actual available space and may exceed the requested minimum.
Host capacity models now include public-pool+3 opaque input, both-block alignment
and preallocation width/MIC rejects. No implicit prepend or second sender.

Raw RXPD identity window (explicit --pcm-rx-envelope only; default OFF)
-------------------------------------------------------------------
No new entry/task/pool/credit or on-wire field. Same build/campaign commands,
plus manifest pcm_rx_identity_version1. The checked pre-free RXPD feeds a
480B per-boot scalar recorder: first checked copy and native events253..258,
capacity8, no rearm. Foreign epochs, filtering, duplicate, invalid, overflow and
saturation are explicit. RXPD word14 is UNCLASSIFIED, not a standard group/SDU.
Retired output uses RXPD_IDENTITY_* (distinct from existing RX_IDENTITY_*).
python3 tools/ws63_audio/pcm_session_evidence.py --rx-envelope CAMPAIGN
reports same-first-RX binding, complete window and raw covariance separately;
missing required records fail observation, never get replaced by a later boot.
Legacy metadata0 remains NOT_SELECTED and does not acquire window coverage.
The selected link audit version2 checks capture/copy/free and retired output
edges. Tests: test_pcm_rx_envelope_evidence.py, actual C/model cases30..37.
Dependencies are the existing compiler/Python/UART evidence tools. No hardware
operation occurs in the analyzer or unit tests; build_audio builds only.
control_campaign/serial_flash still reset/flash ONLY when explicitly executed
under the existing hardware workflow. See sync-frame-contract.md for budgets,
first rejected build/debug-section comparison and remaining ownership gap.


Owned-prefix canary (default OFF, software-verified 2026-11-17)
`build_audio.py --pcm-tx-prefix-marker` requires the existing fresh secure
aligned <=640B PCM TX-envelope entry; excludes unaligned/high-format captures.
It BUILDS ONLY. The image can write two owned4B NONBUSINESS canaries before
publication, then restore originals only after real retirement and Host take.
This is NOT a standard head or normal PCM data-path option. No rearm per boot.
Inputs: pinned SDK/Controller and build flags. Outputs: existing manifest/ELF/
map/bin/sign plus cold TX_PREFIX_* rows when firmware is deliberately exercised.
`tx_prefix_evidence.py` is a shared read-only analyzer, used by existing
`pcm_session_evidence.py --rx-envelope CAMPAIGN` / `--tx-envelope CAMPAIGN`.
It binds complete owner/geometry/restore rows to first actual TX_ENVELOPE;
reports prefix changes separately and never names a head, MIC or air result.
Missing selected evidence fails; legacy version0 stays unselected.
Tests: native_prefix_marker_cases.h (host+RV32), test_tx_prefix_evidence.py,
including actual C owner/cold reporter with explicit native fixtures.
`native_tx_contract.py NEW --case-set prefix-marker --profiles plain-prefix-marker
secure-prefix-marker --qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS` executes actual
C plus unchanged original constructors; allocator/clock/MIC/list/retirement
are fixtures. Its artifacts contain input hashes, disassembly, each case,
constructor EM accesses and independent prefix/payload/PD review. It never
flashes, resets or opens USB. See sync-frame-contract.md for exact commands,
ON/OFF image comparison, finite budgets and hardware/RF limits.


2026-11-17 prefix canary hardware follow-up: fixed four-trial ABBA plan,
raw/selected UART, pre-publication/constructed/START/retired/restored bytes,
source/firmware identities and original FAIL in
artifacts/ws63-audio/prefix-marker-hardware-20261117-r1/. Existing readers
remain read-only. count-accounting.json is COUNT reconciliation only, not
per-SDU zero/loss attribution; it keeps22 UNKNOWN/23 raw errors distinct.
No standard-head ownership, RF or end-to-end timing acceptance is inferred.
See sync-frame-contract.md for exact role order, finite source durations and
capture-driver for reproduction; executing that driver DOES flash/reset only
301/305 under the established hardware workflow. Do not run it as an analyzer.


Retained secure media rebinding (2026-11-17): current secure builds declare
pcm_secure_rebind_version1 and build_audio requires the selected media->child
health/storage/publication link edges. This is local admission-policy metadata,
not a new wire mode or a full security certificate. campaign_profile requires
matching typed policies; absent legacy metadata stays0, never relabels old FAIL.
Tests: test_secure_media_rebind.c (actual service C with explicit native/crypto
fixtures), secure backend normal restart and native TX counter continuation.
Dependencies/commands are the existing test_host.py, unittest and build_audio
workflows. These commands only test/build; no flashing or reset. Actual RF/AES,
secure320 restart entry, recovery and hardware rebinding remain unverified.
Evidence: artifacts/ws63-audio/secure-retained-rebind-software-20261117-r1/;
see secure-pcm-entry.txt for the original red, fixture/quota failures, selected
32B frames and exact scope. Do not use media-context idempotence as a fresh
child-security check or interpret released credit as confirmed transmission.


Retained secure320 restart version1 (2026-11-17): build_audio with full service
flags, --pcm-secure --parent-fresh-pair --pcm-restart --pcm-duration-ms 1000,
ready-gate and nodes1/2 enables
two normal START/DRAIN-STOP streams on one ISO/crypto owner. Other reuse/fault/
recovery modes remain guarded. Only four bounded task completion snapshots;
reported after retirement, not per-frame logging, RF/header/nonce proof.
retained_restart_evidence.py CAMPAIGN is read-only, standard-library Python,
inputs campaign.json/verified builds/raw UART/control-result and existing map/
STOP/timing/witness readers; JSON stdout and exit0 only for its stated scope.
Original PCM/control FAIL remains separate, full_acceptance always false.
It checks missing/duplicate/overflow/stale records, same ISO/resource identities,
continued counters and both formal callback/DRAIN windows; no device access.
Build-time seven-edge linked audit is saved in retained-restart-link-audit.json.
Tests/build commands above never flash/reset. Subsequent serial_flash and
control_campaign do modify/reset only the explicitly selected authorized boards.
Details, counts, budgets and remaining RF/standard-SDU gap: secure-pcm-entry.txt.


2026-11-17 retained restart HIL: fixed G301/T305 then G305/T301, each two
1000ms-configured sources,45s observation only. Raw/index/driver and independent
reproduction in retained-restart-hardware-20261117-r1; original two FAIL kept.
RX_PERIODIC is last RX epoch, CYCLE_RX per-stream, RX_SERVICE/CUSTODY/PUBLIC
component cumulative. Do not equate these different scopes. Formal804/825 TX
retired and21 STOP-boundary differences are count evidence, not standard SDU/RF
proof. One zero has no cumulative TX->offered loss and remains UNKNOWN. Reader
commands above are read-only; capture-driver re-execution DOES flash/reset the
selected301/305 under established authorization and quiet-boundary checks.


Native same-owner pair software (2026-11-17): native_tx_contract.py NEW
--case-set periodic-pair --profiles plain secure --qemu LOCAL_QEMU
--probe-dir LOCAL_SCRIPTS executes28 two-input cases and32 actual unmodified
original PD constructions. Core codec/reassembly and native queue are real C;
transport, native get_base/cal/flush/list/allocator/clock/MIC query/return are
fixtures. It does not flash/reset/open USB or prove standard RF framing. Old
ownership/periodic-body/prefix-marker sets remain regression entrances.
New local dependency: installed cc_riscv32_musl_fp/lib/gcc/riscv32-linux-musl/
7.3.0/libgcc.a (ilp32f) for64bit integer helpers; copied/hashed per profile,
strict linker ABI checks retained. Never substitute soft-float or suppress ABI
errors. Exact commands, source/ELF/runtime/vendor/probe hashes, raw cases and
independent byte/PD review are in artifacts. No SDK binary is added to Git.
Host test_native_tx_pair covers acceptance/credit/clock/copy/cancel/mode edges;
test_iob_pair_pipeline composes full SDU -> actual pair owner -> framed assembly
-> formal core RX/sink with explicit control/transport/constructor fixtures.
Tests/builds are device-free. New pair API is NOT a selected board mode, and
receiver head ownership/SDU identity, full collection and aggregation still need
real adapter integration. See sync-frame-contract.md/native-pair-software-20261117-r1.

Bound pair collection software (2026-11-17): use the SAME native_tx_contract.py
NEW --case-set pair-window --profiles plain secure --qemu LOCAL_QEMU
--probe-dir LOCAL_SCRIPTS. Dependencies/device effects/output follow the above
QEMU section: local RV32 compiler, matching ilp32f runtime, strict-ROM QEMU and
probe scripts; no USB, flash or reset. Sixteen cases/profile (both SED168 fixture
values) add future/missed exact PDU targets, copy/publication cutoff rejection,
STOP/START, last39bit counter and immutable receipt. Version1 pair_window records
requested target/opening/cutoff/receipt plus targets, wire counters and accepted
clock from BOTH collected results; independent review rejects missing/changed
fields, body bytes, PDs, constructor execution or retirement counts. No head
owner, crypto algorithm, modem, calibrated timing or board capability is proved.
Host test_iob_pair_collect uses explicit business geometry and independent
logical-group/native-PDU anchors. test_native_tx_pair_window uses actual owner;
test_iob_pair_pipeline adds delayed Host work -> fixed group window -> exact
counter pair -> framed assembly -> formal core RX/sink, with clearly identified
transport/control/clock/retirement/SDU-join fixtures. See sync-frame-contract.md.

SDU retirement join (2026-11-17): existing native_tx_contract.py pair/window
sets now execute the production ws63_service_tx metadata join. Versioned output
retirement_join_version=1/sdu_completed requires exactly one public-ticket/result
notice after all PDU takes (two after the explicit restart), independently
checked; it does not prove peer delivery or select a board framing mode. The
clock fixture is now eight entries; bounds/loop-UB warnings are errors. Prefix
builds compile only their root case family to retain the original code-bank
limit; all ten prefix cases remain. Old artifacts without join_version retain
their recorded scope, never upgraded to the new contract.
service_tx_link.py is shared by build_audio and service_timing_evidence: bounded
actual call target addresses resolve duplicate static submit names and require
prepare/publish/abort on the owning path. Tests: test_service_tx_link.py,
test_native_tx_contract.py, test_service_timing_evidence.py; no devices. Timing
link retirement_join=True is explicit for new builds; False is historical only.
The standard host commands also run test_service_tx, actual channel collection
and composed pair/core RX/sink; only transfer/control/return remain fixtures.
All these tools are device-free; control_campaign/serial_flash are NOT and keep
the existing authorized two-board safe-boundary requirements. Reproduce SDK
flags from its manifest/driver-command; do not assume host enum/struct sizes
match the pinned SDK ABI. See sync-frame-contract.md for known corrections.

Complete business SDU composition (2026-11-17, no devices): the SAME
native_tx_contract.py NEW --case-set direct-sdu --profiles plain secure
--qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS executes32 cases /32 original PDs
and20 local SDU retirement notices. Actual ws63_service_tx_submit_periodic,
shared codec borrowed views, native bounded prefix/DATA copy and join run in
RV32; allocator/clock/MIC query/native lists/flush/control/transfer/return remain
fixtures. Not RF, AES, RXPD, calibrated timing or a selected board framing mode.
New native PRIVATE input v3: length includes optional prefix<=3; data spans the
remainder. Prefix0 preserves flat semantics; no P-2 write or new native sender.
Case JSON direct_contract_version/direct_values/pair_window and exact bodies,
PDs/vendor execution/retirement are checked independently; missing captures
fail, never silently substituted. Direct builds use their own root case family
inside the SAME existing code-bank guard; all old case sets remain.
Dependencies/outputs/effects follow the QEMU section above, including pinned
ilp32f runtime and strict ABI checks. test_native_tx_contract.py checks evidence;
host test_service_sdu (13 cases/three profiles), test_iob_frame borrowed-view
case and test_iob_pair_pipeline direct mode execute the actual C path without
body staging. Inputs are complete business SDUs, geometry and immutable window;
output is owned native copies plus original SDU metadata, not application RX.
Standard helper mode is one SDU/group, two fragments, BN2/FT1 and ordinal0 only.
Normal board backend remains opaque/single-PDU with original credit count;
future activation requires verified framing/RX ownership, actual normal radio
admission and derived whole-SDU credits. See sync-frame-contract.md for scope,
source identities, failures, stack/memory and reproduction commands.

Standard SDU identity at the existing assembler (software evidence only)
----------------------------------------------------------------------
Host: test_host.py NEW --sanitize [--pool-1440] --temporary-build; six
periodic_standard_identity_[0-5] cases plus four direct-SDU core/sink cases.
QEMU: native_tx_contract.py NEW --qemu LOCAL --probe-dir LOCAL_SCRIPTS
  --case-set direct-sdu --profiles plain secure
Repeat with pair-window and periodic-pair for the retained contrasts. Same
existing tool/dependencies, no flash/reset/USB/RF. Version1 rx_identity records
native base/PDU origin/logical SDU/callback sequence:98/88/5/5,100/88/6/6.
Current runs require full typed fields (no fallback); independent_review with
rx_identity_required=True rechecks them. Default False is historical scope only.
No new wire mode, header-owner, cipher or hardware counter/timing proof.
New identity geometry changes selected internal declarations despite fitting
old padding: audit_radio_math.py MUST reject cross-calling its8fde50e6 reference
until a separately verified version bridge exists. Named struct tags parse,
member/prototype/result/macro checks remain exact; tests restore a historical
header only inside an explicit fixture, never in source trees. No device action.

Explicit periodic length layout (continued software contract)
------------------------------------------------------------
Same host driver and QEMU direct-sdu/pair-window/periodic-pair commands above.
Host adds periodic_explicit_layout_length_contract and
business_framed_lengths_and_fragment_demand; same codec, airtime, service and
resource calculators. No device/reset/flash/RF. Declared layout v1 selects the
complete-MAC-PDU model, linked/type-index/MIC; it is NOT inferred WS63 ABI.
QEMU direct framing_layout_version1 captures PDU limit/body/PDU/body+MIC/PHY
DATA/DATA quota/fragment count. independent_review(layout_required=True) must
have all seven typed values, alongside strict rx_identity_required=True.
Geometry identity/collect use the same DATA result, not SDU/wire-PDU division.
Review may reuse an older QEMU image ONLY with an explicit exact compile/header
input binding; uncompiled source differences must be listed, not ignored.
Historical software evidence layout-software-20261117-r1; docs/scope in
sync-frame-contract.md. Current board profiles still opaque. The subsequent
frame-planner milestone below adds explicit value-only planner layout inputs;
normal BODY negotiation/install and the silicon framing owner remain unproven.

Platform periodic-frame budgets (radio_frame_contract_version=1)
  ws63_radio_review_input.frame_layout[2] uses owned RADIO-order values, not
  borrowed pointers. All-zero is the unchanged opaque interpretation; v1 is an
  explicitly selected complete-MAC-PDU MODEL. The accepted PDU ceiling, codec
  DATA geometry, actual maximum body/PDU/MIC/PHY extents, service and both lease
  budgets use the same query. Unknown owner/proof/native/AUTO gates stay closed.
  No new build switch enables BODY on hardware. Regular profiles remain opaque.

  Run from repository root (Python3, CMake, host clang for --sanitize):
    python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_business_review_evidence
  The host suite adds host_owned_radio_frame_layout_{base,psk} and four
  iob_planned_sdu_pipeline_{plain,secure}_{0,1} cases. The latter consumes actual
  reviewer geometry through production codec/TX/reassembly/core/callback/sink;
  native allocation/constructor/retirement, transport and control remain fixtures.
  Neither command flashes, resets or accesses a device. Retained source, raw
  test output and JUnit are under artifacts/ws63-audio/NEW.

  build_audio.py marks the new report schema; control_campaign.py preserves it,
  pcm_profile.py rejects mixed/untyped board metadata. Retired owner reporting
  adds bounded RADIO_FRAME_LAYOUT and, only for feasible explicit-layout rows,
  RADIO_FRAME_EXTENT. Layout0's all-zero fields mean "uninterpreted", not a
  statement that the stream has no MIC. No active-flow/per-frame printing.
  business_review_evidence.py uses the same existing --map/--phy commands and
  manifest-selected schema. Its independent Python length/airtime/service
  replay rejects missing/duplicate/changed extents, hidden framing in layout0,
  mixed direction contracts and invented owner/execution proof. Old manifests
  retain their old meaning and cannot silently consume new frame records.
  Reported model feasibility never proves normal native installation or RF.

Initial source-query observation (version1)
  pcm_observation_evidence.source_alignment_observation(bytes) reads the bounded
  SOURCE_ALIGNMENT and FIRST_FAILURE retired rows. Python3 standard library;
  same unittest entry as other PCM observers. SOURCE_ALIGNMENT keeps the latest
  attempt per START, the first entry time, counts and original timeout; it is
  not a full attempt trace. wake_us=0 means no retry timer was armed by this
  query; arm_result covers retry wakes only. Origin-timer failures retain their
  separate first-error line and existing deadline evidence. An internally
  consistent failure row remains a
  failed decision. observation_pass is metadata validity only, never PCM/RF or
  resource acceptance. FIRST_FAILURE line requires the exact source/ELF identity.
  Example (read-only; no flash, reset, pause or device modification):
    PYTHONPATH=tools/ws63_audio python3 -c 'from pathlib import Path; from pcm_observation_evidence import source_alignment_observation; print(source_alignment_observation(Path("UART").read_bytes()))'
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_observation_evidence.SourceAlignmentObservationTests
  Keep source-origin-entry-race-20261117-r1 as the original failing same-witness
  comparison. The backend/clock in host endpoint tests are models, not IRQ/RF.

Native scheduler argument / immediate-geometry software contract (2026-11-17)
  python3 tools/ws63_audio/native_schedule_contract.py <new-artifact-name> \
    --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 \
    --probe-dir artifacts/ws63-sle-registers-research-20261028/qemu/worktree/scripts
Requires the existing strict-ROM local WS63 QEMU, pinned libbgtp.a and ROM,
installed ilp32f compiler/runtime, and existing RSP/instruction observer files.
Reuses native_tx_contract.py tool/runtime/ELF helpers; no second QEMU transport.
Outputs frozen source/tools/commands, ELF/map/disassembly, raw36-byte arguments,
ROM CFG stores and18 G/T/injected cases under ignored artifacts/ws63-audio/.
It executes actual ws63_native_scheduler.c, original IOB constructor, task
start/update and evt_sched_update_task, plus unchanged ROM check/update bytes.
The audio binding's capture wrapper/getter is separately tested by HOST models
and final SDK call-site audits; this minimal QEMU fixture does NOT execute that
whole config wrapper. ES insertion/list, clock/IRQ/barrier, priorities and native
es_dur_compute remain explicitly modeled. Check result.json scope and inputs.
No USB/device access, flash, reset, RF, cipher, complete Controller scheduling,
future-event safety or PCM acceptance. Full API is IMMEDIATE, not AUTO support.
Run `PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_schedule_contract`
for independent evidence-detector negatives; use test_host.py for C ownership,
stale/alias/context/failure handling. See docs/ws63_audio/native-update-install.md.

Add `--duration-mode rom` to the native_schedule_contract.py command above for
an explicit120-case shared-duration profile (default remains18 fixture cases).
It additionally executes unchanged ROM0x139A5A..0x139BA4 and list-first0x13471E,
plus the pinned original coex state getter/setter consumers. Old modeled task
state is primed through actual ROM before each API test. Record priming and
update separately: es_dur_params12B stores, RAW coex entry registers, original
consumer entry, adapter cache state, and three other modeled tasks'72B configs.
Fixture modes include native period25 boundary, aggregate short-task minimum/
maximum, independent0x47/0x82 counts,0x48 clamp, pre/post-call errors. These native
model task values are NOT supported audio periods/profiles or a hardware bound.
ES insertion/list search, clock/IRQ/barrier, priority lookup, logging and
coex_adapter_st_get/set cache/hardware/notification edges remain explicit
fixtures; no actual Wi-Fi coexistence, modem, RF or future installation proof.
Actual coex consumer uses state/count; observed a2=1 is a raw register value,
not a claimed third API argument. Complete raw records stay in artifacts.
fixtures/native-schedule-duration.json contains curated detector inputs with
original-case/result hashes, no hardware pass claim. Unit negatives require
all shared stores (including repeated clamps), original consumer coverage,
separate before/after states and no other-task writes. Default and ROM profile
outputs must not be mixed or interpreted as formal PCM callback delivery.

Add `--reference-matrix` (separate from --duration-mode rom) to execute22 cases
using actual geometry C and original es_create_elt_and_cpy_without_hdr. Its32B
allocation/28B copy includes the config pointer; this is not a deep config clone.
Trace active task byte7, native copy lists+44/+56/+68, same/other task identities,
guard-time changes, raw original node and shared config before/after. Allocation,
memcpy_s and retirement are labeled fixtures; the reference profile executes
original ROM list_locate/task-ID predicate against the raw model queue heads; no actual Controller
pool, radio event, complete accepted-instant or whole-update barrier is proven.
Pre-call BUSY has no native geometry write; post-call STATE retains resources.
Default18 and explicit ROM120 profiles remain separate regression scopes.
fixtures/native-schedule-references.json supplies curated detector inputs with
original hashes. audit_iob_abi.py --schedule-future-only now also emits the exact
copy/insert/advance order and native three-list deletion witnesses. All are
software/read-only operations, no USB/reset/flash. Do not count normal SDK
image equivalence (private function GC) as executing this path on hardware.

Single periodic SDU composition (continued software boundary)
  The existing ws63_service_tx_submit_periodic accepts one or two fixed
  fragments of ONE SDU/group (BN1/BN2, FT1, ordinal0), without another sender,
  PCM pool, queue or credit. Single prefix+DATA uses the same owned single
  submit/target/retirement path. A complete-SDU receipt bracket is frozen and
  checked with copy/publication clocks; data and head live inside align4 EM,
  never at P-2. The ordinary board profile still submits opaque PCM. This is
  not a silicon framing-owner proof or a new advertised capability.

  Same HOST command above adds27 single service boundary cases (plain/secure/
  checked-copy), one frontier IRQ-scope regression and four iob_single_sdu_pipeline cases through actual planner,
  codec, owner, standard identity, periodic receive, formal core and sink.
  Native allocation/clock/MIC/transport/return and async control are fixtures.
  Zero/short SDUs exercise the PRIVATE protocol boundary; they are not valid
  320B public PCM frames or a new PCM format claim.

  Existing function-level RV32 tool, Python3 + pinned local compiler/libgcc,
  local WS63 research QEMU and its RSP helper dependencies (no board access):
    python3 tools/ws63_audio/native_tx_contract.py NEW --case-set single-sdu \
      --profiles plain secure --qemu PATH_TO_QEMU --probe-dir PATH_TO_RSP_HELPERS
  Outputs sources/commands/ELF, raw per-case JSON/descriptor bytes/instruction
  EM accesses and independent results under artifacts/ws63-audio/NEW. It opens
  a private local Unix debugger socket and NEVER flashes/resets/uses USB/RF.
  Cases66..74 cover complete/short/empty SDU, capacity/EM-source/timeout reject,
  queued cancellation, in-flight retained stop and reuse. SED bit11 has two
  explicit fixture settings; these are not two hardware role measurements.
  single_contract_version1 requires native input v3, exact layout values,
  standard body bytes, native original entry/store evidence, logical RX identity,
  complete receipt/target/publication and SDU retirement/credit records. Bool,
  missing or modified values cannot silently satisfy integer identities.
  independent_review(...,rx_identity_required=True,layout_required=True) is an
  offline recheck; it does not turn local retirement into air ACK, nor the
  low-level receiver into a formal hardware PCM callback. The original
  constructor sections stay byte-identical; allocator/clock/MIC query/list and
  actual retirement are fixtures, no modem/cipher/whole Controller lifetime.
  Keep the first collector FAIL (unused pair arrays were GC) and raw rows;
  later runs avoid reading those in single mode without relaxing pair checks.
  The metadata lock is released before the shared submit; its fresh owner/live/
  security/profile/counter/resource/deadline checks close the handoff. Controlled
  HOST mutations cover five rejection paths without EM/publication changes.
  The existing optional frontier measures entry to the shared primitive AFTER
  wrapper validation, with its entry clock outside IRQ exclusion. A retained
  negative HOST fixture uses the earlier nested-lock source and must fail the
  same frontier assertion; neither result is a hardware concurrency/WCET proof.

Complete-SDU receipt / immutable collection identity (2026-11-17)
  The existing SERVICE_TIMING adapter now freezes a local complete-SDU claim
  bracket BEFORE acquiring the radio clock. collect_assign_received_origin/
  cutover reuse the existing projections; assignment is distinct from load
  admission. Host waiting cannot move an already claimed SDU to a newer group.
  No PCM/head/align4/cache/r1/credit/slot change or hardware capability claim.
  --pcm-service-timing remains the isolated checked1440B profile, not a newly
  enabled320B option; ordinary opaque320B builds remain regression controls.

  At retirement, SERVICE_SDU_RECEIPT_SCOPE v1 and up to4 accepted +4 rejected
  records reuse the existing ledgers. omitted is explicit; missing samples
  prevent all-attempt attribution. Boundary=controller-adapter-claim is local
  engineering semantics, not a calibrated standard access-layer/air boundary.
  Build metadata pcm_sdu_receipt_version=1 selects receipt-aware link/rejection
  checks. Historical no-receipt captures keep their original point-now model.

  Read-only offline command (Python3, no third-party dependencies):
    python3 tools/ws63_audio/service_timing_evidence.py sdu-receipt UART.bin \
      --parent PARENT_GENERATION --generation STREAM_GENERATION > receipt.json
  Input: one retired stream's raw UART; output: separate JSON with identity,
  window joins, entry-late/clock-work-late/native-refusal/UNASSIGNED classes,
  omission counts and input SHA. This command never flashes, resets, attaches
  to a device or modifies its input. Consistent bounded evidence is not RF,
  peer application, complete attribution, calibrated latency or PCM acceptance.
  Verify with test_service_sdu_receipt, test_service_timing_evidence and
  test_wake_budget_evidence; actual C tests cover delayed clock work, unchanged
  320B control, refusal, cutover, conservative boundaries, aliasing and wrap.

Original counter-source composition (2026-11-17)
  native_tx_contract.py --counter-functions native explicitly selects the pinned
  original cal_basecnt/get_base functions in the vendor bank; default remains
  fixture. Only single-sdu/direct-sdu with plain/secure profiles are accepted.
  Example (local research QEMU/probe dependencies as above):
    python3 tools/ws63_audio/native_tx_contract.py NEW --case-set direct-sdu \
      --counter-functions native --profiles plain secure \
      --qemu PATH_TO_QEMU --probe-dir PATH_TO_RSP_HELPERS
  This opens local Unix GDB sockets, executes isolated RV32 C/original functions,
  and writes source/ELF/raw traces/JSON in a NEW artifacts directory. No USB,
  hardware, network, flashing or reset. Counter inputs are declared env/SED
  fixtures, seeded before modeled producer steps, not a real START/scheduler.
  Allocator, time, MIC query, transport and retirement remain fixtures.

  The first positive case per mode/profile performs16 raw-counter boundary
  pairs (BN1/2 x eight values), verifies TX/RX39-bit extraction, post-increment
  software group arithmetic and unchanged inputs. Entry/return traces preserve
  raw env/SED bytes and explicit counter_functions_version=1; review requires
  counter_functions_required=True, exact calls/oracles and bound ELF PCs.
  This does not prove native event progression, frame/SDU field ownership,
  air success, cipher, calibrated clocks or complete hardware retirement.
  Standard BODY ordinal and native PD low5 remain separate; no automatic mode
  enablement or private header is introduced. Default/old evidence is not
  silently upgraded. Unit tests mutate records, counts, schema and results.

  audit_iob_abi.py --framing-only now reports proof v3 for the pinned Host164
  branch and its no-op ICB consumer. It still reports header_owner_proven=False.
  --layout-elf is optional and its separate allocator witness remains tied to
  its original RAM-list baseline. Newer ELF relocation can reject that witness;
  use the archive/ROM-only scope when auditing only these Host CPU functions,
  retain the rejection, and never claim a new allocator or live-layout result.


TX pressure offline identity checks also require the unique actual READY child
and SOURCE_RUN parent/source generation, including zero-event reports. Native
occupied indices/PDs must be distinct and follow the pinned28B TXPD stride.
Do not edit an old campaign/control-result after strengthening the reader;
retain its original verdict and write a separate offline review. No firmware
change is implied by a stricter reader. Cold hex UART interleaving remains
missing evidence; do not repair a line or select a later successful packet.


Ordinary PCM absolute playout wake contract1 (no new RF configuration):
New PCM builds declare pcm_playout_wake_version=1 and emit one cold
PLAYOUT_WAKE version=1 source=1 playout=1 record per normal report. Reuses
arm_stream_deadline/audio_backend_next_playout/native timer: min(next source,
next absolute playout), plus existing delivery when that policy is selected.
Does NOT enable the experimental arrival-phase/receive-budget follower, change
r1/cache/consumer expiry, generate PCM on early sink wakes, or grow a queue.
Historical version0 means undeclared legacy policy; inspect its pinned source
and existing tracking flags, do not infer that every old build was source-only.
A paired campaign rejects mixed/mistyped wake revisions before device access.
Ordinary/BODY observers require the matching cold marker and retain old verdicts.

Host regression reuses test_pcm_playout_wake.c at10/20ms with TEST_PCM_FIXED_WAKE:
no tracking capability, real core/endpoint, actual selected timer drives events,
modeled7471us Host wait, >one-period expiry, SDU wrap, DRAIN and resource checks;
450s simulated fixed clocks per identity. This is not hardware time or drift
support. Existing tracking/receive-budget +/-500ppm tests remain separate.
Run test_host.py NEW --sanitize --temporary-build [--pool-1440]; no devices.
Endpoint/duration fixtures now follow the actual normal Host-public pass before
producer and post-submit flush; assertions and deadlines are not relaxed.

stop_tail_evidence.stop_failure also returns at_stop_accept for validated first
cursor decisions: signed acceptance minus fixed frame due and whether its
one-period cursor deadline had ALREADY passed at STOP acceptance. Local axis
facts do not establish which IRQ/task/control work caused the wait. The old
STOP/expiry/zero/UNCONFIRMED verdicts remain; no deadline is moved to pass.


Cold layout/TX/RX hex records (2026-11-18):
The existing retired task outlet now formats each <=32B record into a local
65B hex string and submits header/hex/trailer in ONE synchronous osal_printk.
It remains blocking; this is not a UART/DMA or global atomicity guarantee.
No new runtime switch, payload, queue, task or device operation is introduced.
The existing strict readers still reject partial/corrupt records. External
lines between intact records are harmless; never repair an old broken hex row.

build_audio.py with --pcm-layout-capture automatically writes the bounded
compiled cold-record-link-audit.json; selected TX/RX reports must reach the
single shared formatter, whose function has one direct print call site.
Requires the ordinary SDK/compiler dependencies; outputs stay in its NEW
artifacts directory. Building does not flash, reset or attach to a device.
Evidence is limited to sized instruction edges, not a CFG, console latency,
hardware interleaving or standard RF proof. Ambiguous/missing code fails closed.

Tests (Python3, CMake, Clang/ASan+UBSan; no devices):
  python3 -m unittest discover -s tools/ws63_audio -p test_native_layout_evidence.py
  python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
  python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build --pool-1440
The real C capture tests inject foreign output BETWEEN printk calls and check
record completeness, snapshot immutability, seal/reentry, bounds and task-only
output. Clock/EM/console fixtures do not establish physical UART behavior.

The existing standard_body_actual_service_channel_transport CTest also crosses
the actual BODY channel -> public core -> application callback -> digital sink
seam over retained STOP/START (two generations per role). It rejects stale
public handles/completions/native RX epochs, crosses public16-bit sequence wrap, keeps an
absolute sink axis despite modeled arrival jitter, waits native TX retirement
and drains delivered tails before STOP completion. Native device/control/clock
boundaries are fixtures. This does not enable timed r1 delivery or prove RF,
secure software recovery, physical quiescence or hardware retained restart.
Run it through test_host.py above; no device is touched.


Queued pairing-start native identity (2026-11-18):
The existing20 SM/HCI tickets now snapshot pairing-start's native record,
parent, handle and an observed native-release epoch. The existing SM release
wrapper brackets the ORIGINAL call through return; requests captured before or
during release cannot run against a replacement context, including exact-address
reuse. Stale requests take the original NULL-instance argument cleanup. No key
bytes, PCM, queue capacity, credit, timing or radio configuration are changed.
This is NOT full SMP/HCI/cache fencing and does not enable secure recovery.

AUTH builds declare crypto_pair_context_version=1 and retain a bounded
security-pair-context-link-audit.json. The existing audit_service_abi.py
--security extracts the pinned original caller/lookup/release functions too.
These build/static tools write new artifacts; they never flash/reset hardware.
The task_heap_evidence.py CAPTURE reader requires paired typed versions, exact
compiled witnesses and the retired SECURITY_PAIR_CONTEXT_RETIRED row; rejects
missing/duplicate/malformed/unbalanced data. Zero local requests remain
NOT_EXERCISED (passive pairing need not issue a local request). Closed metadata
alone does not claim an actual stale-request rejection or native producer closure.

Host CTests native_security_pair_context_* reuse the real queue implementation
with modeled native records/FSM/free, plus the existing SM timer wrapper tests.
Run test_host.py NEW --sanitize [--pool-1440] and the normal Python unittest
suite. Native ABI/static, host models, SDK and hardware outcomes remain separate.
Current details and precise evidence: docs/ws63_audio/sle-host-crypto-reference.md.


2026-11-18 SM handle-context version2（接续version1，非另一个队列）
用途：audit_service_abi现有--security-hci提取固定库；AUTH构建以pair_context_linked(...,
version=2)保存13项selected FUNC/原生调用/元数据/擦除byte-store见证。它不是完整CFG、
算法或全部producer闭合证明。依赖本机固定库、RV32工具链、Python；只读审计/构建，
不会烧录、复位或修改设备。host模型复用test_host.py --sanitize及--pool-1440。

crypto_pair_context_version=2与SECURITY_PAIR_CONTEXT_RETIRED version=2同时声明；追加
handle_captured/checked/cancelled、secret_cleared，scope=SM-native-context-subset-not-all-SMP。
task_heap_evidence按声明严格选择v1/v2字段与compiled见证；不能混用或以缺行降级通过。
零检查/无release为NOT_EXERCISED，generation只关联报告，非逐请求generation证明。
输入：build manifest/linked.asm/symbols.txt、campaign/原UART；输出仍为原JSON/冷退休行。
无在线逐帧打印；key值不输出、不另存。取消只写已知自有16B copy，不能用于任意payload。

命令/全部argv、原生函数表及边界见docs/ws63_audio/sle-host-crypto-reference.md当日节和
artifacts/ws63-audio/security-handle-software-20261118-r1/review.json。1197/1198模型、1330
工具、3SDK为软件证据，无新硬件/RF/自动恢复验收。原HIL失败和E310接309状态保持。


2026-11-18 完整SDU timed BODY接入回归
复用test_host.py，无新工具/设备入口。test_iob_pair_pipeline_{plain,secure}的参数5/6/7
分别为timed完整链/编程前取消/Host等整周期后不重定向；角色参数0/1。正式CTest名为
 iob_timed_body_{pipeline,cancel,expired}_{plain,secure}_{0,1}
实际C包括timing/codec/native owner/periodic/core/sink；programmer、时钟、传输、MIC
query/退休是夹具。用--sanitize及--pool-1440两storage ABI验证，不扩展PCM能力。

native_tx_contract.py现有--case-set single-sdu --counter-functions native --profiles plain
secure验证下层原厂构造器/计数器，依赖已固定本地严格ROM QEMU、probe-support与RV32
工具链。它不执行新timing桥接、不运行modem/cipher，不把其结果提升为整条链或RF。
以上工具仅软件执行/构建，不烧录、复位、访问USB或改设备。输入/输出/完整argv见
sync-frame-contract.md当日接入节及timed-body-bridge-software-20261118-r1/review.json。
默认BODY仍LOCAL，新桥接没有SDK模式开关；现有时间/安全/native/资源guard继续保持。

固定事件A/R初选和定时BODY组合回归（2026-11-18）：
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
  python3 tools/ws63_audio/audit_service.py NEW_AUDIT --host-build artifacts/ws63-audio/NEW
  python3 tools/ws63_audio/audit_service.py NEW_BUSINESS_AUDIT --host-build artifacts/ws63-audio/NEW --business
  已构建test_iob_service --derive / test_iob_business --timing /
  test_iob_pair_pipeline_plain|secure ROLE 8亦可单独运行；ASan环境设detect_leaks=0。
  输入：源码、显式时序min/max/quantum、声明PHY/Host/时钟界；输出：新artifact源码/
  JUnit/日志，或C断言和明确MODEL标记。使用原service/business/airtime及原生适配器，
  不新增设备工具、协议所有者、队列或credit。无USB/烧录/复位；不是固件AUTO能力。
  固定映射最小A/R、未知/容量/期限拒绝、失败不发布与24场景88920网格点；BODY
  组合含条件时钟、构造器/传输/退休夹具，未证明空口或真实加密。详periodic-service-budget.md。

周期BODY正常服务consumer软件回归（非固件构建入口，2026-11-18）：
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
  python3 -m unittest discover -s tools/ws63_audio -p test_periodic_body_policy.py
  已构建test_body_periodic_channel_plain|secure ROLE和test_body_periodic_native_plain|secure
  可独立运行，ASan环境设detect_leaks=0。输入为实际C、声明预算和控制器/时钟/传输
  夹具；输出新host源码/日志/JUnit或C MODEL标记。4项Python测试调用clang编译真实
  头文件，验证owner/高格式/旧混合guard；依赖clang和Python标准库，无USB/烧录/复位。
  consumer C链执行owner OPEN/START、源相位、标准BODY/r1、正式core/sink、STOP/START
  和RELEASE；native执行translator及guard/constructor边界，不能称空口/加密通过。
  component.cmake仍拒绝WS63_AUDIO_PCM_BODY_PERIODIC=1；app/source/report与manifest
  尚未接好，禁止只改guard刷板。详sync-frame-contract.md当日consumer节。

周期BODY显式应用/SDK入口（2026-11-18，候选非硬件验收）：
  python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db \
    --service-properties --service-config --service-channel --pcm-session \
    --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
    --pcm-duration-ms 1000 --pcm-body-periodic
  secure候选另加 --pcm-secure --parent-fresh-pair；若需要现有冷capture，三项
  --pcm-layout-capture --pcm-tx-envelope --pcm-rx-envelope必须同时选，仅secure允许。
  输入：固定本机SDK/库/ROM及现有组件；输出NEW下source/tools、ELF/map/固件、manifest
  和静态链接审计。只构建，不访问USB、不烧录、复位或删除绑定；fresh-pair仅在未来
  明确运行该固件时执行原厂配对流程，当前没有执行设备动作。
  --pcm-body-periodic隐含原有timing/source-budget/jobs/receive-budget，严格1s/320B，
  拒绝混合高格式/恢复/重启/参数更新。普通BODY、旧1440和SLE入口保留；非已支持能力。
  service_timing_policy v3保存推导规则，实际A/R须从本次wire/新冷scope取得，不能猜8/6。
  service_tx_link使用nm范围的split direct+callback literal见证，不称完整间接CFG。
  新test_body_periodic_endpoint_plain|secure执行应用source-origin/绝对轴，后端为夹具；
  test_host.py NEW --sanitize [--pool-1440]保存全部回归。Python unittest同原入口。
  旧campaign_profile拒绝新候选版本，避免沿用旧硬件判据误通过。无两板/RF新结果；
  依赖与真实命令/hash/失败及未知边界详sync-frame-contract.md当日节与software/review。
  stack_audit.py BUILD NEW_OUTPUT按pcm_body_periodic_version选择新receipt路径，
  同步borrow派发/回调publisher分别报告，不伪造直接边；selected reservation为空
  时保持未知。仅分析ELF/map/manifest，无设备动作。旧r1审计保留，r2修订独立记录。

周期BODY离线时序/正式样本观测（2026-11-18，read-only）：
  python3 tools/ws63_audio/service_timing_evidence.py periodic-body UART \
    --build BUILD/manifest.json --parent P --generation S --epoch E --role 0
  role为实际G0/T1；应用node从build.control_node取，二者不可互相推断。UART必须是
  调用者独立选择的单一生命周期，工具不选最好启动、不写原control-result、不访问
  USB、不烧录或复位。依赖Python标准库和同目录现有工具，无额外服务/任务/设备。
  输入：显式periodic1/BODY2/timing-policy3 manifest、READY wire、原有有界receipt/
  native/identity/r1/正式SAMPLE/消费/SOURCE_RUN冷日志。输出stdout JSON及输入哈希；
  exit0仅表示这些有界观测一致，1为观测缺失/不一致，2为输入/配置错误。保留输出：
    ... > artifacts/ws63-audio/NEW-periodic-body-observation.json
  无新raw时不能借旧FIFO/1440日志伪造通过；普通campaign继续拒绝此候选。输出将
  native323B、PCM320B和MIC分别核对，按实际wire重算条件窗口；标准头生成者/完整
  PHY预算/真实安装/校准时钟不由日志常量证明。receipt先于clock/copy，不能换边界。
  正式CRC仅四条样本，本地消费仅总账；per_frame_consumption_correlated及full_acceptance
  保持false，不把观察完整当质量/空口/全量交付。SOURCE_RUN实际跨度独立报告。
  新test_periodic_body_evidence.py用明确合成向量验证，重现：
    python3 -m unittest discover -s tools/ws63_audio -p test_periodic_body_evidence.py
  完整工具回归仍用原unittest discover入口。无本轮C/SDK/HIL执行；详sync-frame-contract。

实际endpoint＋周期BODY组合回归（2026-11-18，host模型，无设备）：
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
  ctest --test-dir artifacts/ws63-audio/NEW/build -R 'body_pcm_application_' --output-on-failure
  已构建test_body_pcm_application_plain|secure ROLE NODE可独立运行；ROLE=0/1、NODE=1/2。
  ASan设ASAN_OPTIONS=detect_leaks=0。依赖原clang/cmake/CTest/SDK头，输入为实际C与
  有界设备夹具；输出host快照、JUnit/日志。SDK入口与产品能力不因此扩展。
  该模型编译真实endpoint/generator/core/channel/timing/codec，native/Host绑定/peer/
  clock/timer/security为夹具。单独WS63_TEST_TWO_NATIVE_CREDITS只控制test stub；
  未增固件credit。虚拟1s内100源/99正式/99consume/100UNCONFIRMED，STOP后1RX单列；
  source首末990ms，主机运行耗时不是实板持续时长。没有完整第二端、modem或MIC。
  复用已有接收预算记录，原始CTest stdout可只读分析：
    python3 tools/ws63_audio/service_timing_evidence.py receive-budget MODEL_LOG --parent P --generation 1
  P为模型40+ROLE；四条正式/消费匹配和CRC另有独立分析。它们不是campaign UART，
  不补写假SSAP/native/时钟证据来通过periodic-body或硬件验收。源码与准确范围见
  sync-frame-contract.md当日节；firmware/原始HIL结果不改写，无烧录/复位/USB动作。

周期BODY冷控制记录（2026-11-18）：
  上述 --pcm-body-periodic 构建现在复用原48项control journal；不必也不能借用
  --pcm-baseline-journal 的两次START测试策略。START/STOP、完成事件、常规栈水位
  只复制，实际父连接/媒体/SSAP/deadline静止后每次排出一条。满记录计dropped，
  不热打印、不改变协议结果，缺失证据的轮次不通过。无新增日志任务或媒体队列。
  manifest新增pcm_body_periodic_journal_version=1，缺省0只用于保留历史候选解释。
  同一periodic-body CLI对v1额外检查journal v2、六操作完整生命周期及实际START/
  STOP控制记录。仅endpoint模型的六个完成事件不能代替真实SSAP记录。
  build输出body-periodic-control-journal-link-audit.json为实际ELF调用见证；不是
  时延或完整间接调用证明。依赖、输入输出和只构建/只读边界均与上述命令相同，
  不访问设备、不烧录/复位。定向复现：
    ctest --test-dir artifacts/ws63-audio/NEW/build -R 'periodic_BODY_control_journal_no_hot_fallback|body_periodic_endpoint_|body_pcm_application_' --output-on-failure
    python3 -m unittest discover -s tools/ws63_audio -p test_periodic_body_evidence.py
  新实际service测试控制transport/journal失败边界；其余组合仍是clock/native/Host
  夹具，不是实板MIC/交付/调度证据。完整回归与五SDK及旧signed对照见
  docs/ws63_audio/sync-frame-contract.md当日节及body-periodic-journal-software/review。

实际会话协调器＋服务＋周期BODY组合（2026-11-18，host plain模型）：
  python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
  ctest --test-dir artifacts/ws63-audio/NEW/build -R actual_body_session_composition \
    --test-output-size-passed 16384 --output-junit /ABSOLUTE/ARTIFACTS/tests.xml
  ASAN_OPTIONS=detect_leaks=0 BUILD/test_body_session_composition ROLE PEER_STOP \
    > artifacts/ws63-audio/NEW.model.log
  ROLE为G0/T1；PEER_STOP=0本地STOP，1从实际SSAP server接收对端STOP。程序执行两次
  START、首轮START拒绝/重试、尾帧排空及最终RELEASE；每例只两个SDU，不是持续流。
  依赖原clang/cmake/CTest和本机SDK头；输入是生产coordinator/service/channel/core
  和明确的native/peer/clock/退休夹具，输出模型断言/原journal日志/JUnit，无USB、
  烧录、复位或其他设备操作。app endpoint/真实MIC/独立peer源/RF不在此模型里。
  原始日志可复用现有只读函数，无需新增解析器或修改硬件判据：
    PYTHONPATH=tools/ws63_audio python3 -c 'import json,sys; from pathlib import Path; from control_journal_evidence import control_journal_observation as check; r=check(Path(sys.argv[1]).read_bytes(),[],[],version=2,baseline=True,expected_parent=1); print(json.dumps(r)); sys.exit(0 if r["observation_pass"] else 1)' artifacts/ws63-audio/NEW.model.log
  baseline=True在此仅为原journal的parent-only审计，不启用另一个固件策略；该日志
  是两START，不能作为单START周期候选/两板campaign输入。默认CTest只留1024B会
  截断日志，必须显式保留16384B；截断时保持观察FAIL，禁止拼接修复原输出。

周期BODY配对采集（2026-11-18，显式候选，采集命令会nRESET两板）：
  构建：沿用--pcm-body-periodic的320B/10ms/明确1000ms/ready-gate/lead20/timeout5000
  参数，两端分别--control-node 1/2，并同时加：
    --pcm-secure --parent-fresh-pair --pcm-layout-capture --pcm-tx-envelope --pcm-rx-envelope
  输入为这两份已经按对应node烧录并独立核对的构建目录；工具只核对磁盘signed和
  manifest，无法单凭它们证明板内安装身份。当前提供的两个SDK尚未烧录/运行。
  实际采集复用原入口，不烧录，会用现有J-Link nRESET依次复位23121301/23121305：
    python3 tools/ws63_audio/control_campaign.py NEW \
      --node1-build artifacts/ws63-audio/build-body-periodic-capture-secure-node1-20261118-r1 \
      --node2-build artifacts/ws63-audio/build-body-periodic-capture-secure-node2-20261118-r1 \
      --client-serial 23121301 --periodic-body-capture --seconds 30
  反向映射用--client-serial 23121305；先确保两份node固件对应关系正确。依赖原
  pyserial、设备映射及本机OpenOCD。输出NEW下完整UART/复位边界/工具快照及SHA/
  campaign/control-result；不与FIFO BODY、压力、恢复或故障复位选项混合。至少
  16s观察预算；source实际跨度单独从SOURCE_RUN取得，不把观察窗当持续运行时长。
  沿用原held-reset/错误中止策略，不自动重试已中止实验或触碰RF/LA/I²S。

  配对只读重算（Python标准库；不访问设备、不复位、不覆写原control-result）：
    python3 tools/ws63_audio/analyze_control.py RUN --read-only > artifacts/ws63-audio/NEW-review.json
  或用RUN中冻结的analyze_control.py及其同目录模块重放。periodic_chain_observed为
  有界观察，整体pass/full_acceptance始终false，因此CLI保持非零退出；不得将其
  解释为完整PCM质量或认证通过。旧普通/FIFO入口和历史FAIL仍保留，不能自动降级。
  分别报告reset/expected image、first native BODY/map、receipt/r1、正式样本/消费及
  退休；RX epoch只与本RX捕获对账，不能拿child epoch替代；不比较未校准两端时钟。
  头部唯一责任、实际MIC/RF、全帧消费关联/内容、时延、安全恢复和长测仍需实测。
  新测试：python3 -m unittest discover -s tools/ws63_audio -p test_periodic_body_capture.py
  其中pair glue明确替代既有timing/map/envelope解析边界，不是完整硬件UART；真实
  SDK预检只到mock Session构造处，日志/目录均标preflight-model，未发设备命令。
实际endpoint周期STOP→START主机组合（2026-11-18；无设备操作）：
  复用test_body_pcm_application及原test_host，新增八例，两代各100模型SDU，实际
  endpoint/source/core/channel/BODY/r1/sink，native/Host/clock/peer/MIC仍为夹具。
  依赖clang/cmake/CTest及原SDK头；不使用USB、串口、烧录、复位或RF。
    python3 tools/ws63_audio/test_host.py NEW --sanitize
    python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --pool-1440
  输入/命令/源码快照、JUnit与输出保存在artifacts/ws63-audio/NEW；1440仅存储ABI。
  两轮输出超过test_host的默认16384B，原全量结果保留；对同一构建单独保留完整新例：
    ASAN_OPTIONS=detect_leaks=0 ctest --test-dir artifacts/ws63-audio/NEW/build \
      -R '^body_pcm_restart_application_' --output-on-failure --test-output-size-passed 30000 \
      --output-junit /ABSOLUTE/REPO/artifacts/ws63-audio/NEW/restart-complete.xml
  单例：NEW/build/test_body_pcm_restart_application_plain ROLE NODE（secure同名后缀）。
  ROLE=G0/T1，NODE=1本地主动STOP、2正常公开peer STOP；secure仅查询/准入夹具，
  非真实加密。不会开放build_audio/controller capture中的周期restart能力。
  复用现有journal/source_alignment/cycle_time/stop_tail只读函数审计完整stdout；
  已执行的组合命令与独立CRC审查保存在body-endpoint-restart-software-20261118-r1/
  review.py。截断不能补拼、缺失记录保持FAIL。所有结果仅为软件组合，不是两板或认证。

完整SDU回执/收集窗口/实际native/原厂构造组合（2026-11-18；QEMU软件核查）：
  python3 tools/ws63_audio/native_tx_contract.py NEW --qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS \
    --case-set timed-sdu --counter-functions native --profiles plain secure
  依赖原RV32编译器、固定Controller archive、本机strict-ROM QEMU及三个probe/RSP模块；
  当前可复用formal-core-native-20261117-r7/probe-support，不向参考工作树写文件。
  使用本机Unix socket；不访问网络/USB/串口，不烧录、复位或操作开发板。
  执行真实service_timing_submit_periodic/immutable receipt/collect→SDU owner/native
  copy→原厂TXPD/counter，六场景×两个MIC查询配置×两个原始SED168值，共24VM。
  覆盖正常、Host时钟获取迟到、未支持两片、旧父generation、排队取消、同owner下一
  source generation。没有本轮RX/r1应用回调/sink，不是实际SSAP STOP/START或真实MIC。
  输出NEW中的冻结源码/工具、参数、ELF/map/原厂section SHA、每例JSON/EM访问及结果。
  ELF采用隔离测试内存布局，绝不能烧板；actual C/native counters的执行不等于RF证明。
  --formal-local-fifo不得混用，缺少显式native counters在任何I/O前拒绝；旧入口不自动
  接受timed-sdu证据。Python独立检查所有BODY/PD字节、原计数器输入/返回、receipt/
  target/cutoff及资源退休；MIC查询、父clock/producer输入、分配与退休指示仍为夹具。
  测试（纯软件，无设备）：
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_timed_sdu_contract
  六场景/模型限制/最终ELF SHA及实际结果见sync-frame-contract.md当日节，以及
  artifacts/ws63-audio/timed-native-sdu-software-20261118-r1/review.json；不能把plain/
  secure或SED原始值称为已验证的无线角色/模式，不扩大SDK能力或改变PCM/r1/缓存。

候选客户端回调捕获时间契约（2026-11-18；软件/构建，不操作设备）：
  复用原D1b1客户端命令，依赖原SDK/RV32工具和现有build_audio环境：
    python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db \
      --service-properties --service-config --service-channel --pcm-session \
      --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
      --device-discovery --peer-discovery --device-connect
  输出artifacts/ws63-audio/NEW中的固定源码、工具、SDK日志、ELF/map/sign/manifest与
  静态真实调用边；只构建，不烧录、复位、连接或访问开发板。device_connect_version2，
  BUILD/REQUEST2声明callback-ingress；此时钟是原post的本地捕获，不是RF到达。
  原radio-only命令和同步cache继续处理时间策略，不能把历史v1追认为新时间契约。
  query-only没有PLAYOUT_WAKE/report，元数据按原media_session分类为0；普通媒体仍为1。
  复用原test_host NEW --sanitize [--pool-1440]，以及：
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_device_connect_evidence test_discovery_evidence
  主机实际C覆盖近2s排队、exact TTL、过期/旧片/重复/错误时钟、失效response和最终
  请求时过期；模型的radio/SSAP/调度边界仍是夹具，不能作为实板通过。
  同一份客户端UART只读分析：
    python3 tools/ws63_audio/discovery_evidence.py SAVED_UART --connection-uart
  版本1仍报告owner-processing和callback_ingress_age_observed=false；版本2要求
  精确时钟声明、配对版本和回调范围内的源时间。输出JSON及输入SHA，没有安装/复位
  选择证明，不推断配对/PCM/第三方互通。保存的新构建还没有实板运行，不新增支持能力。

实际原生RX到标准重组/正式PCM的RV32组合（2026-11-18；纯软件）：
  python3 tools/ws63_audio/native_tx_contract.py NEW --qemu LOCAL_QEMU --probe-dir LOCAL_SCRIPTS \
    --case-set formal-sdu --native-receive --counter-functions native --profiles plain secure
  依赖原RV32工具链、017a库、本机strict-ROM QEMU及已保存三个RSP/probe模块；可复用
  formal-core-native-20261117-r7/probe-support。只使用本地调试socket，不访问USB、
  UART、网络，不烧录或复位。输出NEW的冻结源码/驱动/依赖SHA、ELF/map、逐例JSON。
  显式模式执行actual raw RX内容ISR、复制/释放、任务FIFO借用/退休，原厂get_base，
  及标准assembler/public core/sink；传输RXPD/SED、ROM长度/MIC查询、释放/唤醒、
  时钟和control完成仍为夹具。测试桥不是整份service_channel，未执行原厂全RX ISR。
  八VM/64SDU/96PDU，完整/倒序双片、复制后销毁EM、借用重入、STOP静止/epoch恢复/
  解绑/credit对账；重启后未发新PCM。plain/secure仅MIC查询，不是射频/真实安全通过。
  本模式隔离EM32KiB、RX队列在formal银行；旧模式仍4KiB。ELF绝不能烧板。
  --formal-local-fifo与其他case-set不可混用；审查器需显式native_receive_required，
  旧oracle拒绝新记录，不能将拓展证据默默降级。逐字节头/长度、RXPD/计数器/借用/
  正式回调和消费由原工具独立核对。测试：
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_pcm_contract test_native_tx_contract
  全量主机回归沿用test_host NEW --sanitize [--pool-1440]；新RV32模式不是ASan镜像。
  若/tmp配额不足，可将TMPDIR设置到已创建的本任务artifacts/NEW/compiler-tmp，并用
  test_host默认artifact build（不选--temporary-build）；不得清理其他任务。沙箱拒绝
  QEMU socket与编译配额都应保留失败，本工具不会改变设备访问权限或自动重试。
  最终参数/原始失败/实际命令/限制见sync-frame-contract.md当日节及
  native-rx-formal-software-20261118-r1/review.json；不开放SDK多片/restart/恢复能力。

原厂RX长度与边界扩展（2026-11-18；本地软件，无设备动作）：
  在上述命令增加--native-rx-length，须保留--native-receive --case-set formal-sdu
  --counter-functions native --profiles plain secure；不能混用local FIFO或其他模式。
  使用相同依赖/输出，额外冻结原库comm对象及函数section SHA/弱化清单，实际执行
  evt_task_gle_get_rx_length，观察每次RXPD读、函数结果及MIC查询前后计数。MIC查询
  本身仍为夹具，不执行MIC或原厂全RX ISR，不是RF/ROM/加密认证。
  正常64模型SDU后独立RX-only绑定注入每VM14边界包，验证容量拒绝/任务拆头失败、
  借用及释放对账；不能将原生副本回调数当正式PCM数。ELF仍禁止烧板。
  输出额外rx_length_calls/records/custody/MIC查询数；审查需显式
  native_rx_length_required=True，旧模式和缺证据必须拒绝。测试沿用：
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_pcm_contract test_native_tx_contract
  原始SDK静态Flash函数及当前raw容量缺口详sync-frame-contract.md当日节和
  native-rx-length-software-20261118-r1/review.json。此命令保留整改前1440 raw上限，
  不能用其通过宣称1440业务+协议头已完整接通，也不改变SDK能力或保护条件。

周期BODY原生容量修复验证（2026-11-18；不操作设备）：
  原工具增加--native-rx-body，要求同时--native-rx-length --native-receive
  --case-set formal-sdu --counter-functions native --profiles plain secure。
  仅选择软件BODY编译契约；原生private raw字段=public存储上限＋codec头，仍使用
  固定池/原frame头，不增加PCM队列/credit或改变无线参数。依赖/输出沿用上节。
  当前RV32工具为1440存储ABI，rx_body_capacity必须[1440,1443]，新增严格版本字段
  native_rx_body_version=1；审查需native_rx_body_required=True，旧模式/缺字段拒绝。
  near-capacity包为0xa5负面数据，不能计正式PCM。有效最大SDU另由实际C主机入口：
    python3 tools/ws63_audio/test_host.py NEW640 --sanitize
    python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --pool-1440
  新test_native_body_capacity复用原native生命周期/队列夹具，再执行最大SDU编码→
  真native内容ISR/任务副本→标准assembler/core正式回调/sink，两次STOP/START、
  最终RELEASE及三类容量/EM拒绝。运行器保持源码/JUnit/命令，目标名
  native_maximum_body_formal_PCM_and_sink；640/1440仅存储/格式模型，不是新增空口能力。
  1376工具/两ABI/SDK及原厂组合、旧guard隔离FAIL、opaque local统计地址重定位和
  独立FNV/内存分析见native-body-capacity-software-20261118-r1/review.json及
  sync-frame-contract.md。不将时间夹具/静态SDK或mono10ms当用户stereo5ms目标通过。

真实native FIFO与完整service/endpoint组合（2026-11-18；只在本地主机执行）：
  python3 tools/ws63_audio/test_host.py NEW640 --sanitize
  python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --pool-1440
  依赖既有CMake/clang/CTest和本机SDK头；输出NEW的冻结source、命令、日志、JUnit、
  ASan/UBSan模型二进制，不烧录、复位、访问USB/UART或改动开发板。原始生产native
  内容ISR/FIFO/借用/退休/pause/drain/epoch代码与完整service_channel在同进程执行；
  init/epoch wrapper只观察并转发，Controller/peer/TX/时钟/查询/MIC仍为夹具。
  默认全量12个新增用例/ABI；完整stdout定向保存在新文件，不覆盖原JUnit：
    ASAN_OPTIONS=detect_leaks=0 ctest --test-dir artifacts/ws63-audio/NEW640/build \
      -R '(actual_native_RX_to_BODY_service|native_body_pcm_restart_application)' \
      --output-on-failure --test-output-size-passed 30000 \
      --output-junit "$PWD/artifacts/ws63-audio/NEW640/native-complete.xml"
  如/tmp配额受限，先创建本任务artifacts/NEW/compiler-tmp并设置绝对TMPDIR；不删除
  他人临时文件。4例检查坏头/SDU/重复和真实STOP竞态；8例两轮各100个320B SDU，
  正式198=消费、2 STOP后service拒收，200副本全退休，同路径重启/RELEASE池0。
  actual-native epoch由binding捕获，不把本地ticket当组内SDU编号。旁路日志仅核查
  正式回调/消费，不能代替线上身份。旧直接记录/任务桥模型保留为独立边界对照。
  640/1440是存储ABI；plain/secure不是实板加密认证，软件G/T不是两板角色交换。
  结果与实际native TX/原厂构造器RV32证据分开，不宣称RF唯一头或SDK多片已支持。
  独立复核复用control_journal_evidence/source_alignment/cycle_time/stop_tail及CRC，
  见native-service-rx-software-20261118-r1/review.json、review.py和sync-frame-contract.md。

BN1/BN2 producer快照边界（2026-11-18）：
  沿用test_host NEW --sanitize [--pool-1440]。原test_native_tx_pair_{plain,secure,
  secure_checked}入口20，CTest名native_tx_producer_BN1_BN2_*，无设备操作。新private
  query返回WIRE PDU base/stride，不创建或发送数据，老current_group仍仅BN1；
  同时验证错误输出不变、EM/资源不变、NSE/FT/period、年龄及39bit边界。
  当前SDK没有消费BN2 query，不能将其与已有pair窗口模型写成timed多片已完成。
  新SDK构建不操作设备；本轮硬件随后使用原serial_flash.py/control_campaign.py，
  具体计划/角色/次数见readiness-producer-body-20261118-r1/matrix-plan.json。

周期BODY候选退休后有界现场（2026-11-18）：
  python3 tools/ws63_audio/periodic_native_snapshot.py 23121301 BUILD NEW_ARTIFACT \
    --flash-record artifacts/ws63-audio/FLASH/metadata.json --periodic
  仅23121301/23121305，BUILD须显式BODY transport2且未开启SDK restart/recovery；
  ELF/sign哈希及成功烧录元数据必须一致。依赖本机SDK riscv GDB和相邻hs-openocd。
  只能在当前实验安全结束、该板没有活动流/烧录/其他调试器时使用。会短暂停CPU、
  同步D-cache、按实际ELF DWARF固定SRAM字段有界复制，最后resume；不复位/烧录/
  调用固件/释放资源/写应用内存，不跟随Controller指针。cache-sync会执行调试器的
  平台缓存操作，故不是无停顿在线测量。未加--periodic时只读取13项拥有资源字段。
  输出新artifacts目录：driver/layout/TCL/原OpenOCD日志/snapshot.json。quiet仅证明
  该13项为0且本次恢复running，不代表整Controller/堆/安全路径或整镜像readback。
  periodic附现有固定样本/脱敏TXPD/SED及retired report；冷输出后slot被清零，必须
  以frozen_endpoint_report_available判有效性，false时用原UART，不能把零解释成
  无正式交付。overflow/dropped、缺字段、错误/重复/截断必须保留，不能修补原日志。
  验证（离线，不访问设备）：
    PYTHONPATH=tools/ws63_audio python3 -m unittest -v test_periodic_native_snapshot
  新8项解析/范围/状态测试；硬件四轮的独立审查命令（只读原输入，不连接设备）：
    python3 artifacts/ws63-audio/periodic-body-hardware-20261118-r1/review.py
  该轮采用原serial_flash/control_campaign工具，预声明角色/次数/失败退休条件见
  readiness-producer-body-20261118-r1/matrix-plan.json。四轮均FAIL，未修改观察判据；
  细节见sync-frame-contract.md。E310仍309，未把该RF算成音频证据。

BODY320 Host入口准入（默认OFF，2026-11-18）：
  在原完整--pcm-body-periodic构建命令末尾增加--pcm-rx-entry即可。依赖与输出沿用
  build_audio.py；仅构建不会操作设备。BODY manifest pcm_rx_entry_version=2，普通
  BODY0及旧high-SDU1保持。复用原guarded worker，每Host入口最多一条既有native
  FIFO，正常bulk随后执行；没有新队列/ISR应用回调或放宽目标/截止。
  RX_ENTRY_SCOPE继续schema1；periodic-body-capture要求两端同策略与真实入口计数，
  缺失/错误/饱和仍失败。旧parameter_evidence的high-SDU流程不变，不把旧日志升级。
  periodic_native_snapshot.py在metadata2且--periodic时额外取5个固定入口计数；仍须
  实验退休后短暂停/同步cache/恢复，不把调用数当正式SDU或静态quiet当全资源证明。
  实际native/service C定向：test_body_periodic_native_rx_{plain,secure} ROLE entry，
  两角色；CTest bounded_BODY_entry_RX_*。复现全量仍test_host.py NEW --sanitize。
  Python命令仍unittest discover -s tools/ws63_audio -p 'test_*.py'。源码/结果/两SDK/
  静态调用链/签名/失败输入见body-entry-software-20261118-r1；不宣称硬件优化已通过。
  实际烧录/复位必须沿用serial_flash/control_campaign及两授权板、退休安全边界。

BODY RX入口首轮实板异常复核（2026-11-18；读取原证据，不接设备）：
  python3 artifacts/ws63-audio/body-entry-hardware-20261118-r1/review.py
  输入冻结matrix/campaign/UART/实际ELF的保留publication快照、源函数；输出review/
  input-sha256。只执行首轮原版A，0源帧，B/余7轮未执行。原驱动只认正常capture标签
  而停下；故障有RETIRED_REPORT_CAPTURE/parked，T最终MAPPING STALE与closing1另有
  coherent证据。不得删除quiet=false、重写原verdict或复用已消耗crypto身份。
  矩阵尚未恢复，不把本只读审查当作候选硬件效果或完整资源/安全证明。

原生安全发布顺序修复（2026-11-18）：
  正常secure构建自动携带native_crypto_publication_version=1；无需额外测试开关。
  原BODY A命令不带--pcm-rx-entry，B增加该旗标；两端必须同publication版本。仍
  仅软件构建，不自动访问/烧录设备；设备步骤沿用serial_flash/control_campaign。
  init_sed不再提前安装child crypto，纯guard后同一原生发布层完成setter/所有权/
  完整检查；不把纯guard失败与已经消耗后的失败混淆。wire/头长/MIC/align4不变。
  linked_iso_install(...,publication=True)显式检查11项实际指令边和安装后可达原
  调度路径；默认False保留旧镜像审查。报告不证明间接guard的全路径支配或RF安全。
  依赖/输出沿用build_audio.py，private-iso-install-link-audit.json含publication1。
  测试沿用test_host.py NEW --sanitize [--pool-1440]，test_native_config.c真实C安全
  所有权加native/clock夹具；新负面覆盖纯guard0写、部分enable/发布后失败，非硬件。
  Python沿用unittest discover。原库构造顺序/hash/失败/命令和四SDK见
  crypto-publication-software-20261118-r1，不将软件通过当两板恢复或安全验收。

共同crypto修复后的8轮A/B硬件复核（2026-11-18）：
  python3 artifacts/ws63-audio/crypto-publication-hardware-20261118-r1/review.py
  只读冻结plan/campaign/UART/正式endpoint固定快照/构造代码readback；依赖Python3。
  输出review.json/input-sha256.json，不连接设备或改原verdict。A/B各4轮，全部FAIL，
  B不因少量交付而成为默认。计数721正式=消费，51callback CRC、16首BODY配对；
  正式计数不取自原生payload快照。初始FAULT_POOLS和最终REARM_POOLS分别报告。
  原命令/已终止进程在readiness-crypto-publication-ab-20261118-r1；16次烧录/8次
  30s观察均实际执行，源首末跨度约0.989～1.280s，不算30s连续PCM。
  末态code-readback目录保留当次固定3函数的脚本/TCL/ELF符号/代码文件/匹配报告；
  该动作短暂停/cache-sync/恢复，不reset/写应用/调用固件/读取密钥。它不是全镜像
  readback或所有分支执行证明，也未对每个历史B镜像读回。不擅自重跑该有设备动作
  的artifact driver；新读回须先完成已有实验/资源检查并绑定当前实际固件。
  F=B、RF唯一头、周期重启/安全恢复/普通SLE/高目标/AUTO/长测等仍未通过。

Secure BODY320可显式--pcm-crypto-identity-cache（默认OFF），双方版本1；只复用既有
同步字编码缓存，不省略实时安全检查。周期观察器要求退休cache/child账和代次一致，
缺证据仍失败。build_audio编译不操作设备；control_campaign复位/运行、serial_flash
写授权应用。软件命令/结果body-identity-cache-software-20261118-r1，原数据留artifacts。

CHILD_CRYPTO_FAILURE v1为退休后首次本地安全拒绝记录；secure_pcm_evidence的
child_failure_observation核查owner/epoch/旧计数/有效reason/time，非MIC或RF结果。
child_crypto_failure_version=1时BODY观察器要求记录，0历史无新要求。采样仅失败
一次、无active打印；详情sync-frame-contract.md。构建/离线工具不操作硬件。

BODY320可显式--pcm-post-phases，自动启用既有R1/source observations，默认OFF。
periodic_native_snapshot据manifest额外读取固定source首4 post标量；实际ELF DWARF
定址、严格SRAM尺寸边界，250字段。只在已退休板halt/只读/resume，不reset/free/
写应用或追指针；source_phase_observation输出独立JSON（墙钟，非UART/CPU/E2E/PCM
成功）。参数/固件/计时范围和误差见docs/ws63_audio/post-phase-budget.md。

POST快照layout revision2在原250字段之外读取14个已保留首RX时间/owner/status
标量，总264。原250字段原件保留；追加读取须同一已退休固件/会话，不重烧、reset
或追live指针。first_rx_source_relation只给同板区间和显式RX身份匹配，不合成UART
或把本机反向TX ticket当对端SDU。旧布局无这些时间时仍保持缺证据。

BODY task media service（默认OFF，2026-11-18）：
  在已有secure --pcm-body-periodic --pcm-post-phases命令增加--pcm-body-task-service。
  自动选择RX entry2/public RX1/TX flush1，不能与旧DUE/CHANNEL其它实验混合。
  用途：同Host入口/post-TX有界FIFO→held周期→public任务回调，不改缓存/期限/队列。
  依赖/输入/输出沿用build_audio.py；编译不操作设备，实际ELF审计写
  rx-task-dispatch-link-audit.json。test_host.py/工具unittest只主机，不是实板或RF。
  periodic_native_snapshot按精确manifest额外27个固定计数，共296字段（含entry/post）；
  仅退休后halt/只读/resume，flash metadata绑定布局，不调用固件/写应用/释放资源。
  task_service_observation核对owner/core操作账，不将调用次数当SDU/有效交付/时延。
  serial_flash写应用/nRESET，control_campaign复位运行；仅既有授权301/305。
  重现命令/失败/软件及下轮硬件冻结矩阵见post-phase-budget.md与artifacts同名目录。

93ae4384 task-service固定八轮实板离线复核（无设备动作）：
  python3 artifacts/ws63-audio/body-task-service-hardware-20261118-r1/review.py
  python3 artifacts/ws63-audio/body-task-service-hardware-20261118-r1/compare.py
  输入固定plan/UART/ELF/flash metadata/已退休快照，输出review/comparison/154输入SHA。
  所有原FAIL保留；正式回调计数来自endpoint，原生快照仅作BODY/地址契约对照。
  源实际约0.989～1.280s，30s仅观察。八轮两角色已执行，未执行RF/重启恢复/长测。
  artifact round-driver会烧录/nRESET/运行；不能覆盖重跑旧轮次或省略资源静止检查。

  追加第三条离线命令：python3 artifacts/ws63-audio/body-task-service-hardware-20261118-r1/review-release-order.py
  用已提交journal2解析器复核8份B的原RELEASE发生时刻/代次与延迟文本；输出
  release-order-review.json，不替代旧v2退休契约、不修改原map FAIL，最终154输入SHA。

BODY退休发布v4：既有--pcm-body-periodic新构建自动声明；旧manifest/UART v2
判据不改，v3仍限baseline restart。输入为同次正式冷输出与精确构建manifest，
channel_map_evidence.retired_report复用journal2原始时刻/代次，不用UART延迟行序
代替发生顺序。仅单会话BODY及完整退休可用，能力/门槛/载荷均不变。
离线验证：PYTHONPATH=tools/ws63_audio python3 -m unittest test_retired_report_evidence test_periodic_body_capture test_pcm_profile test_channel_map_evidence test_control_journal_evidence
两SDK编译不操作设备；后续control_campaign会复位/运行、serial_flash会写应用，
仍仅授权301/305。软件原件及8个旧v2重放FAIL见body-report4-software-20261118-r1。

v4四轮实板离线复现：
  python3 artifacts/ws63-audio/body-report4-hardware-20261118-r1/seal.py
  依赖Python3/当前离线解析器，输入4轮固定manifest/UART/快照及既有旧B日志；
  输出review/comparison/prior-ingress-budget/96输入SHA，不连接设备。v4 map报告
  通过不覆盖原PCM FAIL；发生SIGTERM的部分刷写、PC/SP0非ROM证明及恢复命令
  均保存。硬件driver会烧录/nRESET，不得覆盖重跑旧目录或省略资源静止前置。

2026-11-19 F=B isolated periodic BODY storage comparison (default OFF)
  Append --pcm-tx-block-start only to the documented secure/fresh BODY/task-
  service/post-phase/layout/TX+RX-envelope build command. It builds firmware;
  it does NOT flash, reset or run a board. Applications still submit PCM320;
  the unchanged codec supplies BODY3. F=B versus old F=B+4 is the only address
  policy change; no linked identity guess, RX skip or relaxed media gates.
  native_tx_contract.py --block-start requires --profiles secure --case-set
  timed-sdu --counter-functions native and the existing QEMU/probe arguments;
  it executes actual owner/original constructor instructions with allocation,
  timing, MIC-query and retirement fixtures. No physical device or RF action.
  Typed paired pcm_tx_block_start_version1 requires exact boot policy and both
  safe-retirement/restored-P0 records. No inference from prefix bytes; overflow,
  missing, duplicated, wrong-owner records fail observation. Native packet
  bytes matching never certify RF uniqueness, app delivery or M0-M5 completion.
  Dependencies, exact commands/inputs/firmware and frozen hardware matrix:
  docs/ws63_audio/sync-frame-contract.md and artifacts/ws63-audio/body-block-
  start-software-20261118-r1/candidate-freeze.json. Standard flasher/campaign/
  snapshot keep their prior explicit device effects and two-board authorization.

2026-11-19 Same-entry BODY RX admission-chain observation
  Add existing --pcm-rx-admission-trace to the secure BODY/task-service/POST/
  layout/envelope baseline (F=B+4, no --pcm-tx-block-start). Builds only; it does
  not flash/reset. Current320B FIFO now stamps dequeue without ZERO_TRACE;
  the high-SDU path and old version1 format/legacy owner2 observer stay intact.
  service_timing_evidence.periodic_body_rx_chain_observation shares parameter
  RX-chain parsing/interval arithmetic. observation_pass is integrity of the
  first4 stored failures, NOT full cause coverage, PCM success, CPU or RF/r1
  calibration. See uncaptured_admission_failures/full_failure_coverage.
  Dependencies/inputs/commands/firmware/source identity and actual hardware
  scope: docs/ws63_audio/post-phase-budget.md latest section. Retirement-only
  output, no new PCM queue/credit, no ISR application work or per-frame print.

2026-11-19 Accepted native TX prefix (same existing --pcm-tx-native-frontier)
  Purpose: retain the existing same-ticket native record for only the first4
  accepted timed submissions, not only refusals. No new sender/PCM pool/queue.
  service_timing_evidence.tx_accept_prefix_observation(data,parent,stream,1)
  joins SERVICE_SDU_RECEIPT/T_CAPTURE, SERVICE_ACCEPT_FRONTIER/NATIVE and
  TX_ACCEPT. Requires explicit paired pcm_tx_accept_frontier_version1; legacy0
  rejects unexpected new tags. Returns local wall spans/integrity, not CPU,
  air result, whole-stream coverage or calibrated end-to-end latency.
  Dependencies: Python3 plus this existing tool group; input selected UART bytes
  and exact parent/stream identity; output structured observation/error dict.
  No device actions in this reader. Normal build/campaign effects and fixed4
  captures are in configs/pcm-tx-accept-prefix.json and configs/README.md.
  Records/counters print only at the existing actual-retirement task outlet.

2026-11-19 IRQ and task residence inside accepted TX prefixes
  --pcm-tx-irq-cost is isolated/default-OFF; requires the existing secure
  retained BODY/source-priority/native-frontier profile. It does not change
  PCM/framing/radio, deadlines, buffers or credits. Reuses the kernel cost
  callbacks only after auditing the actual empty weak input functions and
  linked original handler; borrows an empty task hook without replacing an
  existing/foreign owner. No ISR log/allocation/application callback.
  kernel_context_evidence.audit_irq_cost(build) copies/validates the actual
  input object and ELF call witnesses; it reads SDK/compiler outputs and writes
  artifacts, not devices. service_timing_evidence.tx_irq_cost_observation joins
  versioned selected UART prefixes with same-ticket accepted/native clocks.
  Output: IRQ residence/max outer IRQ, non-Host task residence/max task ID,
  bounds/errors/coverage; these classes may overlap and are not CPU/WCET/RF.
  Normal build/capture effects and frozen4 rounds: configs/pcm-tx-irq-cost.json.
  Optional retired-only identity association (no new image/flash/reset):
    python3 tools/ws63_audio/periodic_native_snapshot.py SERIAL BUILD NEW_ARTIFACT \
      --flash-record FLASH_JSON --body-restart-resources --crypto-worker
  Requires exact IRQ-cost revision1 retained BODY metadata and the successful
  matching flash record. Existing GDB/DWARF and OpenOCD dependencies apply.
  Brief halt/read/resume copies the original13 resources plus eight fixed
  component-owned worker ID/retirement scalars; no live task table, pointers,
  names/stacks/keys or firmware calls. Output snapshot.json/raw OpenOCD/layout.
  Nonzero retained ID/serial are metadata, not resource debt; original13 quiet
  check is unchanged. Match creation serial/counters with this boot UART and
  recorded task ID. This associates an owned worker, not its instantaneous
  kernel entry, all sampled CPU work, an air result or full security recovery.

2026-11-19 Complete BODY before live time projection (isolated/default OFF)
  --pcm-ready-project requires the retained BODY/source-priority/native-frontier
  profile. Pure PCM/application and standard BODY bytes do not change. Actual
  standard validation + owned assembly copy finish before fresh time projection;
  completion at/after r1 still rejects, original2ms dispatch cutoff is unchanged.
  No extra PCM pool/task or ISR application code. Multi-PDU geometry is refused.
  Build/control effects and dependencies remain those of build_audio.py and
  control_campaign.py; explicit paired pcm_ready_project_version=1 is required.
  ready_projection_observation(selected UART,parent,version) is a read-only local
  counter/owner reader in service_timing_evidence.py. Output includes projections,
  late bind, late completion, rollback and errors; no RF/quality/E2E inference.
  Fixed hardware recipe: configs/pcm-ready-projection-abba.json, two3s streams
  per board,40s observation only. Do not retry FAIL or change timing/credits.

Retained BODY existing-slot source/control handoff (default OFF)
---------------------------------------------------------------
configs/pcm-body-source-handoff.json freezes eight repeated/role-exchanged
A(old5f)/B(handoff only) attempts, each endpoint two nominal3s sources,40s capture.
Build: python3 tools/ws63_audio/build_audio.py NAME --control-node NODE ARGS
from recipe.arguments plus --pcm-source-handoff for B. Existing SDK toolchain,
Python and original native objects required; build does not access devices.
The candidate retains boolean wake (submit_drain=0), original source/flush/
absolute rearm and all media/ownership/security checks. No new media queue/task.
source_handoff_evidence.observation checks the unique cold retired CONTROL
continuation ledger; linked validates sized ELF call witnesses, not whole CFG,
WCET, PCM quality or RF. body_restart_evidence requires selected ledger evidence
and rejects an unexpected unselected marker. Existing capture/snapshot/flash
commands retain their documented device effects and retirement preconditions.
No new device tool/second owner; raw source, ELF, UART, failures and analyses in
artifacts/ws63-audio/source-handoff-*; see delivery-time-contract.md.
Handoff3627d323 hardware: all8 frozen attempts completed, two nominal3s sources
per endpoint, actual first-last2.989694..3.040059s. A3415/B4101 formal=consumed;
2019zero and all8 original quality/chain FAIL retained.2756 handoffs resumed
controls, no pending/stale/error;119 tails drained,9635 native accepted/retired/
collected, credit2,18 final quiet snapshots. Not per-frame/E2E/RF/AUTO proof.
source-handoff-hardware-20261119-r1/seal.py replays frozen tools and hashes5639
inputs; no device actions. Source budget still fails, see delivery-time-contract.

Bounded post-TX IRQ/task window (default OFF, diagnostic only)
-------------------------------------------------------------
configs/pcm-body-post-tx-cost.json freezes4 runs G301/G305/G305/G301,each two
nominal3s sources,40s capture. Build with recipe.arguments (includes source-
handoff/old TX IRQ). No build-time device access; existing authorized flash/
reset/capture/snapshot tools and retirement gates unchanged. No performance A/B.
post_tx_cost_evidence parses cold first4 SOURCE job owner/flush and POST_TX_COST
rows, shares irq_cost_integrity with the original accepted-TX validator, rejects
missing/mixed/stale/active/foreign-hook evidence. Cost covers guarded RX/rearm/
handoff, not memcpy alone; IRQ and non-Host task time can overlap, residual is
not CPU. Original TX window and all media/quality gates remain independent.
Actual IRQ dispatcher call edges checked against exact SDK ELF; kernel/clocks
in C models are fixtures. Raw results under artifacts/ws63-audio/post-tx-cost-*;
source/limitations/repro see docs/ws63_audio/post-phase-budget.md latest section.
Post-TXb657 hardware plan stopped after3/4 attempts:2 actual PCM lifecycle runs
with16 final-source cost records,then pre-OPEN parent failure(stage4/5) before
PCM/collector. Round4 unexecuted,not replaced.1924formal=consumed/458zero and
all original quality FAIL retained.IRQ/task classes overlap; unassigned time
is not CPU. Failure callbacks/HCI/timers retired before resource-only snapshot;
current D r2 G305/T301 failed-prehost-but-retired,13fields0/CPU resumed. Do not
assume previous A images. Repro index4112 inputs and scope:post-phase-budget.md.

HCI encryption-change queued context (native AUTH only)
------------------------------------------------------
Reuse audit_service_abi.py NAME --security-hci for pinned producer/bridge/table/
consumer evidence; read-only, no device/key access. hci_event_evidence adds
linked_context/observe_context/context_declared for crypto_hci_context_version1.
The new retired task row contains boot selected-event counters only; zero is
NOT_EXERCISED, not a future-producer/secure recovery fence. Existing20 tickets/
original internal queue/native dual disposal/free-return owner stay in place.
Host reproduction: cmake -S src/application/ws63/ws63_audio -B /tmp/NEW
-DCMAKE_C_COMPILER=/usr/bin/clang -DAUDIO_SANITIZERS=ON; build target
test_native_hci_event, then ctest --test-dir /tmp/NEW -R '^native_hci_'.
Host64 copied addresses/record/FSM/free are fixtures; sanitizer/SDK evidence is
separate from hardware. build_audio.py only builds, control_campaign.py retains
its explicit existing two-board nRESET/capture effects. Raw outputs in
artifacts/ws63-audio/security-event-context-*. The guard does not change PCM
encapsulation/layout/credits/timing; do not enable secure recovery on its basis.

HCI context reader accounting: captured-but-unchecked selected events must fit
original native cancellations after subtracting checked stale-context drops.
An impossible synthetic gap is rejected; retain its original reader result.
This is a stricter read-only counter invariant, not a firmware change or a
quality-verdict waiver. The four frozen e341f99c hardware images are unchanged.

Equivalent frame0 syncword word arithmetic
-----------------------------------------
audit_syncword_math.py BEFORE_C NAME saves both actual sources, ABI headers,
compiler argv/logs and results under artifacts/ws63-audio/NAME. Requires Python
and /usr/bin/clang; ASan/UBSan/default LSan. It runs every24bit frame0 PID through
old/new raw+validated C,512 unchanged-frame1 cases and independent-derived
vectors. No devices, RF, RV32 execution or performance verdict. Runtime ptrace
may require the normal host test executor; do not disable sanitizer checks.
linked() audits the exact frame0 ELF helper/caller, PN constant, direct jump
bounds and absence of calls/non-stack data access; not a whole CFG/WCET proof.
configs/pcm-body-syncword32-abba.json freezes eight repeated role-exchanged
A(oldE)/B(word math) comparisons, two nominal3s sources/40s observation. Existing
build_audio.py compiles only; authorized flash/control/snapshot tools retain
their own device effects and retirement guards. No new device entry or owner.
See docs/ws63_audio/crypto-identity-cache.md latest section for hashes/limits.

frame0 word-math3660597a hardware: all8 fixed A/B attempts completed, actual
source first-last2.989412..3.030352s,40s observation only. A3943/B4157 formal=
consumed, all original quality FAIL. G selected guard median131->103us but
source3ms overrun remains1190/1200 on BOTH arms. No whole latency/WCET claim.
127 tails drained,9643 safely retired/collected, credit2; no bad/duplicate/ISR
callback errors. Raw/frozen replay and5696 SHA index:syncword32-hardware-
20261119-r1. Current installed images are final A oldE G301/T305, NOT B current
source; use matching round08 flash metadata/oldE ELF for future snapshots.

Relay producer ownership foundation (not an enabled SDK/PCM candidate):
  The existing native work slot can serialize a task-only application producer
  before Host enqueue under WS63_AUDIO_PCM_RELAY_SOURCE. No new tool, task,
  PCM queue, native entry or hardware action. Actual work.c and four legacy
  sanitizer targets:5/5 host tests; kernel/FSM scheduling remains fixtures.
  Reproduce with CMake/CTest commands in delivery-time-contract.md latest section.
  Raw outputs:artifacts/ws63-audio/relay-source-ownership-20261119-r1/.
  Endpoint/wake-reason/timing-contract integration and real hardware are pending;
  neither the earlier8 FAILs nor the3ms due-to-Host budget are reclassified.

Relay endpoint integration (C implementation/model, not SDK selection yet):
  audio_entry registers the existing relay producer under the isolated macro;
  actual endpoint/public fixed pool/work.c tests cover copy ownership, queued
  cancellation, STOP in generation and before Host, credit exhaustion, READY
  START reuse and RELEASE.7 related sanitizer targets pass. Slow-source model
  retains100.5ms TOTAL versus0.5ms Host, so overrun is not hidden by task split.
  Source expiry at the unchanged scheduled+100ms boundary is rejected before
  the API, with no new deadline/copy; it is not a native flush or air result.
  SOURCE_JOB_SCOPE v2 and RELAY_JOB/R1 metadata require explicit matching
  manifest, reader and call/stack audits before SDK enabling; v1 stays strict.
  Two current SDK builds validate ONLY legacy Host BODY and ordinary SLE.
  Logs/source/builds:artifacts/ws63-audio/relay-endpoint-integration-20261119-r1/.
  No hardware operation this milestone; next fixed two-board matrix and limits
  are in delivery-time-contract.md. Existing tooling effect boundaries remain.

Relay SDK selection and v2 producer/Host replay
---------------------------------------------
--pcm-relay-source requires the exact retained secure BODY handoff/post-TX
profile. relay_source_evidence.py is a read-only helper: strict typed revision,
producer/Host and frozen R1 identity joins, two-START counter deltas, lifetime
balance, selected sized ELF call witnesses. It needs Python3 and existing
manifest/UART/ELF-tool outputs; no device access, RF or whole-CFG proof. Legacy
v1 readers and historical FAILs remain. Test with unittest discover; output
is existing campaign JSON, not a second media queue or acceptance waiver.
The new config pins four role-exchanged real hardware attempts after readiness.
Build --artifact-root may use a /tmp child while repository source/ABI stays
owned here; preserve raw failed and successful output under artifacts before
removing transient copies. Raw archive and per-file SHA ledger are in
relay-source-candidate-20261119-r1. New SDK hashes/static stack scope and fixed
matrix are documented in delivery-time-contract.md; hardware is not yet run.

2026-11-20 relay-handoff hardware evidence (not qualification):
  H matrix executed2/4: G301 thenG305, each endpoint2 nominal3s sources,40s
  observation.1613 formal=consumed,765 zeros, all original quality FAIL.
  Native1972 safely retired/collected; public441 expired and1 NO_CREDIT are
  separate. Final13 resource fields zero/CPU resumed on both. Third/fourth
  not run because one partial source flush lacks a per-job join, despite one
  rejection count on that endpoint. Do not reinterpret count equality as a
  causal trace or change original source_flush verdict. Frozen read-only
  review/repro and2154 SHA index in relay-handoff-hardware-20261120-r2.
  source_prefix_review remains legacy Host-only; v2 read-only cost analysis
  joins source_job_observation with exact flush owner fields. No RF/E2E claim.

Returned partial source witnesses (new relay builds only)
------------------------------------------------------
SOURCE_PARTIAL_SCOPE/SAMPLE use the original work owner and Host-return clock:
first4 same-job records, explicit overflow, cold Host-only read. No media queue,
credit, timer or active printing. pcm_source_partial_version1 must be declared
in both manifest and capture. relay_source_evidence.partials is read-only and
joins actual rejection identity and absolute plan, not count equality. An
accepted partial stays FAIL; legacy all_jobs_profiled/observation and old H
results remain. Observe proof is not media success. Tests: unittest discover
and existing relay_actual_endpoint_core_work_owner CTest; raw software outputs
in relay-partial-witness-20261120-r1. No new hardware execution this milestone.

TX BODY preparation revision1 (2026-11-20): existing tx_acceptance_evidence.py
preparation_observation partitions selected -> submit_input metadata exclusion /
IRQ restore -> same owned native entry. Requires exact manifest version and
parent/stream/ticket/slot, cold first4 accepted/rejected records. IRQ/restore
wall time includes preemption; not CPU/WCET or media success. build_audio saves
sized linked call-site audit; not whole CFG or pointer proof. No device writes
from reader/tests. Reproduce: python3 -m unittest discover -s tools/ws63_audio
-p test_tx_preparation.py. Original full tools discover remains unchanged.
Build/flash/capture have their previously documented separate device effects.

BODY Controller provider (2026-11-20): reuse paired existing
--pcm-controller-clock-capture --pcm-controller-clock-use only with retained
ready-project/pre-TX BODY. No new clock cache or fallback; origin unchanged.
Manifest body_controller1/capture2/provider1 mandatory. Prefix reader keeps
old ISR sample times distinct from current query wall interval; default remains
OFF. python3 -m unittest discover -s tools/ws63_audio -p test_body_controller.py
uses no devices. build_audio builds only; existing flash/campaign effects apply
separately to authorized301/305. SDK/hardware evidence must be separate.

Controller prefix REFERENCE contract correction (2026-11-20): actual
SERVICE_T_REFERENCE carries native generation/owner/slot/kind/reference, not
source_generation/ticket. Join those from same-choice SERVICE_T_CAPTURE and
Controller stamp token; keep exact reference, age and identity checks. Tests
now omit the nonexistent fields. Frozen failed captures are never rewritten;
posthoc output is a separate reader revision, not a new hardware run or pass.
BODY provider8-run matrix stopped after2; see controller-clock-provider.md.

Host continuation (2026-11-20): build_audio --pcm-host-continuation is an
isolated ordinary-clock retained relay/handoff BODY selection, default OFF.
No new task/PCM queue or ISR app work; original native FIFO, one urgent tail
per relay publication, immutable scalar token. host_continuation_evidence.py
reads cold boot counters and selected sized ELF call sites; not a timing/media
pass. Test: python3 -m unittest discover -s tools/ws63_audio -p
test_host_continuation.py. Readers/tests do not change devices. Build only
creates artifacts; existing flasher/reset/campaign effects apply separately.
Original native_work/relay regression executable and CTest names are retained.

2026-11-20 标准周期BODY本地CANCEL2
  build_audio.py原--pcm-stop-cancel扩展至当前retained relay/ready BODY，排除Controller
  clock、Host continuation、慢sink等混合实验；仅node1本地STOP选CANCEL，对端标准
  STOP仍DRAIN。报文/320B/10ms/时限/布局/credit不变。输入配方/manifest/UART，
  body_restart_evidence输出formal.stop_policy及显式tail_cancel，CANCEL版version2；
  原DRAIN保持version1/tail_drain。取消不计为消费或无线丢包，质量门槛不变。
  依赖现有Python/Clang/CMake/SDK。主机测试不访问设备：
    python3 -m unittest discover -s tools/ws63_audio -p test_body_stop_cancel.py
  CMake test_body_pcm_retained_cancel_application_secure沿真实FIFO/BODY/core/endpoint
  跑两角色/两应用节点，Controller/TX/时钟/peer/安全仍夹具；不是实板或RF。
  build不操作设备；固定campaign/flash仅沿授权301/305烧录/复位，资源snapshot
  仅正常退休后halt/read/resume，不能强制清理。证据范围见stop-tail-policy.md。

2026-11-20 --pcm-client-radio-role G/T（默认不选）
  仅在pcm-body-stop-cancel.json原参数上追加，使用正常广播SDK请求node2相反角色；
  node1连接字段仍1，真实bind不符则FAIL。依赖现有SDK/Python/C编译器。
  build_audio.py输入配方/角色，输出隔离固件/manifest，不操作设备；
  control_campaign.py --client-serial选择应用node1（不一定G），保留原设备副作用。
  application_radio_role.py输入manifest/selected UART/actual READY role，输出冷
  LLCP身份检查；native/retained/PCM/资源由既有观察器核。缺记录不能推断角色。
  python3 -m unittest discover -s tools/ws63_audio -p test_application_radio_role.py
  不烧录/复位；实际SDK头C验证与在线协商/空口/正式交付严格分开。
  Secure BODY MEDIA + normal DRAIN + independent source cadence v3 also
  accepts G as the explicit application client. Pair both nodes with the same
  mode. Frozen plans with client_radio_role use 0=G/1=T; retired_task_owners.py
  verifies both manifests and flash receipts before either TaskCB readback.

2026-11-20 retained BODY RX链独立诊断
  service_timing_evidence.periodic_body_rx_chain_observation(...,owner_revision=2)
  显式输入最后完成stream与实际child epoch/role；复用两段cycle-time/native档案及
  owner2失败校验。将parent/START RX epoch/native epoch分域，不将编号相等当身份。
  周期观察器另输出retained_rx_chain，不修改原rx_chain/质量checks或历史判定。
  输入selected UART/manifest，输出固定first4 prefix分项/omitted；不操作设备。
  python3 -m unittest discover -s tools/ws63_audio -p test_retained_body_rx_chain.py
  部分依赖测试用mock验证路由；实际22端旧UART的未mocked复放另留retained-rx-chain
  artifacts，不能由测试夹具或prefix推断完整逐帧原因、纯CPU、RF或校准r1。

2026-11-20 --pcm-body-due-first（默认OFF）
  在pcm-body-client-t.json原arguments追加，仅原retained relay/ready BODY允许。
  Host入口先服务到期held帧，再原native预算1/原派发，使用同一完整实时安全围栏。
  build_audio.py不访问设备；body_due_first_evidence读取POLICY/退休SCOPE/既有服务
  计数，输出pass执行与身份一致性，不是SDU成功、质量或时延证明。固定硬件仍沿用
  campaign/flash的301/305授权和正常退休后resource-only halt/read/resume。
  python3 -m unittest discover -s tools/ws63_audio -p test_body_due_first.py
  CMake test_body_task_held及test_body_due_first_{secure,held}执行真实FIFO/channel/
  core/数字sink；竞争等待500us和Controller/clock/crypto/TX退休是明确夹具。
  两SDK及固定A/B真实结果另行交付，不以模型替代实板。

Rejected TX residence (isolated BODY/MEDIA diagnostic, default OFF):
 Add --pcm-tx-reject-cost to the exact arguments in configs/pcm-body-media-update.json.
 Full fixed recipe: configs/pcm-body-tx-reject-cost.json (two role mappings, no retry).
 Requires existing secure BODY/MEDIA, IRQ-cost and Host-history owners. Builds compile
 actual task-entry reader and audit selected linked kernel FUNC extents/offsets.
 Existing service_timing_evidence periodic-body reads SERVICE_REJECT_IRQ/MAX/TASK and
 binds the original rejected ticket/frontier/native interval; missing/invalid records
 fail observation, explicitly unmeasured records never imply zero IRQ or CPU cost.
 Dependencies/inputs/outputs match build_audio.py and control_campaign.py above. Build
 and parsing do not touch devices; invoking serial_flash/control_campaign does flash/
 nRESET on the two authorized serials. Reports appear only after normal retirement.
 Prefix at most16 attempts plus original accepted prefix, first4 rejection records;
 no new queue/PCM pool/credit, no deadline/radio change. Residence classes overlap.

Input single-lock candidate (default OFF):
 configs/pcm-input-single-lock.json freezes same-source A/B builds and ABBA role
 diagnostics. B adds only --pcm-input-single-lock to the exact rejected-cost BODY/
 MEDIA baseline. No new pool/credit/header/sender; actual metadata pointer/range/
 EM exclusion and immutable receipt checks use one shared freeze implementation.
 Preparation record2 orders input_enter <= native enter <= locked <= input_exit
 <= eligible. Compare selected->eligible/publication, not an earlier entry marker
 alone. Native acceptance still differs from retirement/air result/formal RX.
 Dependencies/inputs/build commands remain build_audio/control_campaign above;
 build/analysis do not touch devices, flash/campaign commands do flash/nRESET the
 two authorized boards. Outputs remain artifacts/ws63-audio, no per-frame output.

Periodic BODY PSK4M (default OFF):
 --pcm-body-psk4m selects the existing secure PSK4M/MCS10 association for the
 standard320B/10ms BODY path. It requires explicit periodic BODY/secure and the
 declared Host2000 budget; the original input lock, clock and F=B+4 layout stay.
 It is not the old opaque PSK session, automatic selection, RF qualification or
 a new advertised format. The common full-airtime/service/source-window solver
 derives slots/A/R, transported by normal OPEN. MEDIA remains phase-only.
 build_audio.py builds only; control_campaign.py/serial_flash.py retain their
 documented two-board flash/reset effects. Inputs are existing candidate flags
 plus this selection; outputs are manifests/ELF/linked audits/UART in artifacts.
 Offline periodic BODY validation requires matching typed radio revisions and
 the same wire/A/R/child handle, actual PHY fields, syncword, publication guard
 and child retirement. Missing readback fails, even when PCM bytes match.

2026-11-20 RX-only时钟失败阶段诊断
  --pcm-rx-clock-trace默认OFF，仅显式PSK4M BODY ready/RX原策略候选；manifest
  pcm_rx_clock_trace_version1要求两端一致。固定工作区首4失败，原256poll、不重试，
  无新媒体池。RX_CLOCK_*只在既有退休task出口输出，overflow不伪称完整逐帧证据。
  输入：selected UART/manifest/parent；输出：timing.rx_clock_trace（阶段/原因/前缀）
  及原service-timing-link-audit中的真实observed/条件投影/静止报告调用边。
  无设备测试：python3 -m unittest discover -s tools/ws63_audio -p 'test_rx_clock_evidence.py'
  构建复用build_audio.py，把configs/pcm-rx-clock-trace.json的arguments传给两个
  --control-node 1/2。依赖既有Python、SDK/Clang/CMake；构建不操作设备。
  配方一轮T301/G305、两段标称3s/40s观察；沿用flash_app_only/control_campaign，
  会烧录/复位授权301/305。仅安全退休后snapshot读/恢复CPU，禁止强清旧引用。
  不改变r1/2ms/缓存/credit/PHY；不证明RF/校准/质量/M0～M5。详post-phase-budget。

2026-11-20 RX同请求取得预算候选
  --pcm-rx-clock-budget默认OFF，要求--pcm-rx-clock-trace和原PSK4M BODY ready配置。
  manifest budget1/trace2 paired；不启用旧TX deadline。复用原native continuation，
  原256pending的同一请求、1000us额外读取guard/4096状态poll+最终读；无SDU重试。
  输入selected UART/manifest/parent、输出timing.rx_clock_trace.budget；first4失败
  与first2可用clock、omitted分开，clock可用不是PCM交付/物理界。旧trace1不扩展。
  测试无设备：python3 -m unittest discover -s tools/ws63_audio -p 'test_rx_clock_budget.py'
  configs/pcm-rx-clock-budget.json固定ABBA两角色，arguments_A/B复用build_audio.py
  两node；依赖既有Python/SDK/CMake/Clang。build不访问设备，flash/campaign会写授权
  301/305应用及复位，snapshot仅静止后halt/read/resume。原始输出在artifacts。
  HIL故障不强清/重试，不影响309/RF/外设。详clock-acquisition-budget.md新节。
  4f9334bb实板结论：仅完成A/B T301/G305，B222续取全超时、没有可用clock；
  默认OFF且不推广，保留作负对照，不能继续盲加等待。因T非空STOP覆盖未满足，
  角色交换未执行；原质量/lifecycle FAIL保留，独立资源静止另证。详情见上述文档。

RX-only Controller copy (2026-11-20, default OFF):
  --pcm-rx-controller-clock requires the traced PSK4M ready BODY recipe, excludes
  RX budget/global provider. Uses existing ISR copy, no extra clock request;
  TX/source/guard remain Host clock. Typed rx_controller_clock/capture1+trace3.
  RX_CLOCK_PROVIDER/RX_PROVIDER_SCOPE are actual copy-query metadata, not MMIO.
  rx_clock_evidence.observation(...,version=3) reads retired UART bytes; no device
  actions. Overflow retained. Tests: test_rx_controller_clock.py; no devices.
  configs/pcm-rx-controller-clock.json freezes ABBA inputs/stop coverage handling.
  build_audio.py builds only; authorized flash/control_campaign reset/modify301/305.
  Dependencies/repro and strict reference/age/no-fallback boundary:
  docs/ws63_audio/clock-acquisition-budget.md. Not RF/calibrated timing/acceptance.

Prepared-source entry ordering (default OFF, 2026-11-20):
  --pcm-prepared-tx-first only selects the isolated strict RX-only Controller
  relay BODY candidate. Future held RX/sink deadlines must clear the shared
  Host+clock engineering lead; otherwise keep RX-first. Original pre/post RX,
  security, peer STOP, native timing and resource admission remain.
  prepared_tx_evidence.py reads final ELF/UART; no device access. Metadata is
  preference/count coverage, not TX completion or calibrated timing. Tests:
  python3 -m unittest discover -s tools/ws63_audio -p 'test_prepared_tx_evidence.py'
  configs/pcm-prepared-tx.json has frozen B/C commands/roles/counts. Build-only:
  build_audio.py NAME --control-node 1|2 ARGUMENTS. Authorized flash/campaign
  tools reset/write301/305; artifacts contain firmware/raw UART/replays.
  See post-phase-budget.md for actual paths, gaps, assumptions and acceptance.
  BC CB hardware result (c2ec84bb/b18239be, freeze4b830c36): preference exercised
  but aggregate media quality did not improve. Keep default OFF as a diagnostic
  control; not a supported low-latency mode. Inputs5587 and frozen offline replay
  under prepared-tx-hardware-20261120-r1. See post-phase-budget.md for increased
  PAIR rejection and missing producer-input/source-defer evidence; original FAILs
  and physical clock/RF/long-test limits remain.

RX PAIR input diagnostic (pcm_rx_pair_diag_version=1)
The RX-only Controller build now records original rejected producer arguments in
its existing first4 failed RX queries. No extra clock request/read, policy change
or ISR output. RX_PAIR_REJECT is unusable clock evidence. rx_clock_evidence.py
validates its first predicate and joins provider/stream/counter/seen/sequence.
Legacy manifests remain version0; undeclared/missing/forged records fail.
Offline tests: python3 -m unittest discover -s tools/ws63_audio -p test_rx_pair_evidence.py
Fixed hardware recipe: configs/pcm-rx-pair-diag.json (two mappings, no retries).
The recipe is input to build_audio.py/control_campaign.py under existing device
ownership/retirement checks: building changes no device; campaign/serial_flash
may program/reset the two authorized boards. Preserve original quality FAIL.

Source due/skip identity (pcm_source_due_diag_version=1, relay builds only)
SOURCE_DUE_SCOPE separates not-yet-due wakes from actual due defer decisions.
SOURCE_SKIP_ID reuses the existing first8 skip records and joins parent/source
session, origin, period and skipped ordinal range; optional first/last observed
defer metadata is not uninterrupted wait, sole cause, CPU cost or RF evidence.
relay_source_evidence.due_observation is offline/read-only; legacy0 remains
unchanged and undeclared/missing/forged metadata fails. Tests:
python3 -m unittest discover -s tools/ws63_audio -p 'test_source_due_evidence.py'
Reuse configs/pcm-rx-pair-diag.json for the fixed two-role hardware matrix; newer
relay build manifests declare this extra diagnostic automatically. No format,
clock query, deadline, gate, queue or credit change. SDK/build does not touch
devices; existing serial_flash/control_campaign may program/reset authorized
boards only after current-image retirement preflight. Original FAIL retained.

Internal mandatory control wake candidate (default OFF)
--pcm-internal-handoff separates local post-source control-resume reason32 from
external control8. RX16 and Host due hints still gate source generation; original
control_resume must finish normal controls even when a new source was prepared.
No new queue, clock request, wire field or timing parameter. Requires the exact
prepared relay/handoff build, excludes Host continuation. Retired-only policy
counter is source eligibility, never TX/peer success. Existing control ledger
must balance. source_handoff_evidence validates this and selected ELF reason
store/EventWrite/rollback. Host tests: test_internal_handoff.py; actual endpoint
model test_relay_pcm_endpoint_internal. configs/pcm-internal-handoff.json references
the existing PCM/clock/radio recipe for fixed ABBA hardware, no retries. Build
changes no devices; existing flash/campaign can program/reset only the authorized
boards after current-image quiet preflight. Preserve all original quality FAIL.

TX-only current Controller copy comparison:
  configs/pcm-tx-controller-first.json freezes same-source ABBA, both G/T mappings,
  two nominal3s source streams per endpoint;40s is only the observation window.
  build_audio.py NAME [base recipe arguments] --pcm-tx-controller-first builds the
  isolated default-OFF candidate. It builds files only; a hardware campaign later
  flashes/resets ONLY the authorized23121301/23121305 after quiet-resource checks.
  tx_clock_evidence.py imports observation(data,parent,version) and linked(asm,build)
  for offline route counts/same-prefix copy provenance and sized-ELF witnesses.
  Input UART bytes/explicit typed manifest; output JSON-compatible observations.
  No device writes. Original quality/clock/RX guards remain; no RF/E2E proof.

Finite publication transaction comparison (defaultOFF):
  configs/pcm-publish-atomic.json: same-source ABBA/both G-T mappings,2x3s source
  streams per endpoint;40s observation only. build_audio.py NAME [base arguments]
  --pcm-publish-atomic builds exact320B/PSK4M/prepared/strict RX candidate only.
  Codec/clock outside, original capacity/lease/native/commit inside one outer IRQ
  save/restore;400us inner bracket is a finite measurement gate, not IRQ/ROM WCET.
  publish_atomic_evidence.observation(data,parent,version) consumes UART and typed
  manifest; linked(assembly,build) checks actual ELF FUNC calls. Outputs JSON-like
  evidence. Both are offline/read-only. build does not flash/reset; hardware uses
  only the existing authorized23121301/23121305 with quiet-resource preflight.

Source-clock continuity diagnostic:
  configs/pcm-source-clock-diag.json resolves unchanged rx-pair base arguments;
  current PSK4M relay build implicitly declares pcm_source_clock_diag_version=1.
  No extra clock request/timer or timing-policy option. source_clock_evidence.py
  observation(UART,parent,stream,version) recomputes conditional projection and
  already-projected window differences; linked(assembly,build) checks sized FUNC
  edges. Offline/read-only, outputs JSON-like evidence; not drift calibration.
  Dependencies are the existing Python observer modules and SDK ELF tools.
  Build uses build_audio.py NAME --control-node N [base arguments]; no flash/reset.
  Two fixed roles use existing flash/control/snapshot commands on301/305 only,
  each2x3s source/40s observation; these DO flash/reset. Require quiet retirement.
  Raw outputs under artifacts; docs/ws63_audio/source-clock-continuity.md records
  scope, errors and reproduction. Three scalar extrema/latest records are not
  a full per-frame trajectory; original PCM quality/coverage failures remain.

Deferred source next-wake candidate (defaultOFF):
  configs/pcm-defer-source-arm.json resolves rx-pair base, A unchanged/B adds
  --pcm-defer-source-arm; build_audio.py builds only. Full endpoint lifecycle
  poll remains; only redundant pre-flush next-wake selector defers to the
  existing post-flush absolute source/RX/sink selector. source_clock_evidence.py
  arm_observation(UART,parent,stream,version) checks scalar deferred/settled/
  cancelled/pending ledger; arm_linked(asm,build) checks selected sized ELF edges.
  These are offline, no device writes. Missing epilogue/timer errors fail evidence.
  Hardware uses existing serial_flash/control_campaign/snapshot (can flash/reset
  only301/305) after quiet preflight; fixed ABBA/both roles,2x3s source/40s window,
  no retries. Same PCM/clock/r1/cache/credit/radio. Not a timer-fire/WCET/PCM proof.

Core first-fault diagnostic:
  New PCM session SDKs declare pcm_core_fault_diag_version=1 automatically.
  fault_origin_evidence.observation(UART,parent,version) independently checks
  watchdog, backend, control and pending TX order faults. Origin 4 requires
  poll context, an occupied TX slot, AUDIO_E_DATA and no new timestamp.
  linked(asm,build) preserves historical checks. Pass tx_order=True to
  require the tx_poll -> core_fault_record edge in current PCM timing builds.
  Run PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_fault_origin_evidence
  offline. Input is the retired UART and linked SDK directory. The returned
  diagnostics do not certify dispatch, retirement or RF. No device access.
  configs/pcm-fault-origin-diag.json resolves unchanged rx-pair arguments for two
  diagnostic role rounds,not a retry of aborted defer-arm ABBA. Build via
  build_audio.py NAME --control-node N [base arguments] (no flash/reset).
  Existing serial_flash/control_campaign/snapshot DO flash/reset301/305; require
  quiet retirement.2x nominal3s per endpoint/40s observation,0 retries; save raw
  under artifacts. docs/ws63_audio/core-fault-attribution.md defines evidence and
  unchanged gates. Core first fault never certifies native cleanup or RF loss.

First channel/backend failure sites and Controller predicate:
  New PCM session SDKs additionally declare paired pcm_channel_fault_diag_version1.
  channel_fault_evidence.observation(UART,parent,version) reads the two retired
  CHANNEL_FIRST_* rows; resolve_sites(result,build_dir) verifies saved source SHA
  and resolves actual fail()/fault() call lines. No hardware operations. linked
  checks actual sized setter/getter/abort edges and image markers, not full CFG.
  Zero/unavailable parent evidence is not resampled or classified as air failure.
  Tests (existing Python, CMake/Clang, sanitizer dependencies):
    python3 -m unittest discover -s tools/ws63_audio -p 'test_channel_fault_evidence.py'
    cmake --build BUILD --target test_native_llcp test_channel_first_failure
    ctest --test-dir BUILD -R 'native_parent_first_failure_|actual_channel_first_failure_site' --output-on-failure
  Build/control/snapshot workflows remain unchanged; build has no device side
  effect, control/serial_flash can flash/nRESET301/305 after real quiet preflight.
  No new production switch, timer, PCM storage, deadline or advertised capability.
  Exact software/SDK/hardware evidence is in docs/ws63_audio/core-fault-attribution.md.

First non-normal native event witness:
  New service-channel SDKs declare paired native_event_anomaly_version=1.
  configs/pcm-native-event-diag.json resolves unchanged rx-pair base plus explicit
  source-slack revision2 (not promoted). build_audio.py NAME --control-node N
  [resolved base arguments] builds only; it does not flash/reset.
  event_fence_evidence.anomaly(UART,parent,child,role,version) validates retired
  NATIVE_EVENT_ANOMALY/CONTEXT identity,capacity/omitted/wrap/ownership and explicit
  unexercised state. anomaly_linked(asm,build) checks sized actual ELF call edges.
  Python3 observers are offline, no devices; C tests require CMake/Clang/sanitizers.
    python3 -m unittest discover -s tools/ws63_audio -p 'test_native_event_anomaly.py'
  Existing serial_flash/control_campaign/snapshot DO flash/nRESET301/305 only,
  require exact installed-image quiet preflight. Fixed independent two-role
  diagnostic completed0 retries,2x nominal3s per endpoint,40s observation; see
  docs/ws63_audio/native-event-anomaly.md for retained FAILs,firmware SHA,receipts,
  readonly reproduction,cleanup and actual next installed-image identity.
  No new PCM queue,clock query,ISR output or callback. Capacity1 is explicit;
  seen0 cannot close the old LATE cause or grant media/recovery/air acceptance.

Normal/relay Host work publication identity:
  All native_work builds use a boot-lifetime scalar token, independently of the
  defaultOFF Host-continuation experiment. No new build/hardware switch.
  cmake --build BUILD --target test_native_work_token_normal test_native_work_token_relay
  ctest --test-dir BUILD -R 'native_(normal|relay)_work_publication_identity' --output-on-failure
  Dependencies: existing CMake/Clang,optional ASan/UBSan. These actual-C fixture
  tests do not access devices or flash/reset. Token exhaustion is test-only
  injection,not a production setter. See source-host-job-budget.md for pinned
  native callback ABI,retained red failure and software/hardware separation.

  e9d66b19/a8902177 hardware regression stopped after1/2 at native LATE1;
  second role unexecuted,0 retries. Matched first event417 metadata is valid,
  original normal-event/quality FAIL preserved. Use work-token round01 actual
  installed-image receipts for future preflight,not event-anomaly round02.
  Offline replay/cleanup and real bounds are in source-host-job-budget.md.

Future-timer empty-timeout guard (defaultOFF):
  --pcm-idle-timeout is restricted to the existing prepared PSK4M relay.
  With independent source cadence, queued RX deferral and post-LLCP source,
  it selects the paired lease revision 2. The one-tick wait and due/dirty
  fallback remain active. Both exact timer tokens and original deadlines are
  checked before an empty timeout post may be skipped. The paired ledger
  produced at retirement reports HOST_IDLE_TIMEOUT version=2.
  configs/pcm-idle-timeout.json fixes BAAB/roles/source duration and zero retries.
  Resolve its base recipe,then build_audio.py NAME --control-node N [base args]
  plus --pcm-idle-timeout for B only. Build does not flash/reset.
  relay_source_evidence.idle_observation(UART,parent,version) checks the retired
  scalar boot ledger; idle_linked(assembly,build) checks actual sized FUNC edges.
  Python3 observers are offline/read-only. No capture means no acceptance.
    python3 -m unittest discover -s tools/ws63_audio -p 'test_idle_timeout.py'
    cmake --build BUILD --target test_native_idle_timeout test_idle_pcm_endpoint test_idle_platform
    ctest --test-dir BUILD -R '(native_future_deadline_idle_timeout_fallback|idle_timeout_actual_)' --output-on-failure
  Existing CMake/Clang/sanitizer dependencies; tests use real C with named kernel,
  timer and service fixtures. Existing serial_flash/control_campaign DO flash/
  nRESET authorized301/305 after exact installed-image quiet preflight. Raw under
  artifacts; docs/source-host-job-budget.md distinguishes evidence and claims.
  skipped0 is unexercised; skip counters are not PCM delivery,latency or RF proof.

2026-11-21 idle-timeout实板：原固定BAAB已中止1/4、PCM源0s，禁止把复现命令当作
续跑/重试授权。9ecfbd1b源码/9daf54f5四SDK（A78/B79审计），首B在prehost_parent_down
退出；原收尾NoneType、FAIL和terminal未改，独立同boot补快照仅证明资源静止/CPU恢复/
offers0/skips0，无PCM收益。SDK/软测不冒充实板通过。只读复算命令：
  python3 artifacts/ws63-audio/idle-timeout-hardware-20261121-r1/reproduce.py
该命令读原始UART/冻结observer并重写分析，无烧录/复位/设备访问。原同boot补证的
supplement.py会短halt/resume，仅按对应receipt/ELF使用，不应当作普适探测或再次运行。
当前两板B node1 T301/node2 G305，原matrix后3轮未执行；资源补证与未触发不降原门槛。
详docs/ws63_audio/source-host-job-budget.md最新节。固件/原日志/失败保留，清理仅本轮
438016183B已完成可重建缓存；4输出重放相同、4500输入SHA及旧2406重核。

双端资源收尾API periodic_native_snapshot.capture_pair_resources(requests,output,
body_restart=True,fault_public=False,crypto_worker=False)：requests必须恰好包含301/305
两个serial/build/flash_record。先分别执行既有同步资源snapshot，再交回调用者解析
media owner/READY/时序；首端缺owner、终态读取异常或不静止不抑制另一端取证。
写pair-resources.json和两份快照，每步持久化。它会短halt/只读SRAM/resume，绝不
烧录、复位、释放、调用固件或重试；没有自设轮询超时，不杀活进程。取消仍向上传递。
complete表示两次快照返回，resources_quiet/CPU_resumed独立；不授予下一轮，不证明
PCM、credit池生命周期、全Controller fencing或正常协议通过。每端保留原candidate/
ELF/flash元数据、固定SRAM/大小白名单，输入授权范围不扩展。使用前核对无活动实验。
单测：python3 -m unittest discover -s tools/ws63_audio -p test_periodic_native_snapshot.py
24项离线测试覆盖首端缺owner/读取失败/不静止、取消、错误设备/参数在访问前拒绝。
2026-11-21全工具1630项通过；硬件待在下一正常安全边界复用，未因此重跑中止BAAB。

父连接入口PARENT_ENTRY_SCOPE/ENTRY v1：当前audio_control的首8条本机任务记录，
请求/返回、匹配peer连接回调、当前INFO回调、prehost失败决定；退休后输出，溢出和
0时钟显式。未来PCM构建有pcm_parent_entry_timing_version=1及实际marker核对。
非空口时间、不是完整连接追踪或新建链控制。6相关actual-C sanitizer/1630工具通过，
SDK/硬件未测；旧冻结A未包含此hook。见source-host-job-budget.md最新节及
parent-entry-software-20261121-r1。RF耦合器新条件不把旧厂测脚本当正常IOB入口。

正常IOB+定向耦合器RF首批预注册：configs/pcm-coupler-rf.json。它是待执行计划，
不是设备命令/成功证据；需单独309音频烧录授权、OEM2R2T RX2唯一owner及恢复就绪。
默认301/305授权名单不变，不运行参考ws63_rx2_capture.py的factory main/AT类。
只复用其Remote.capture/读回/原样IQ及恢复原语，源码hash见rf-coupler-readiness-
20261121-r1/reference-identities.json。其他工作树只读；正常IOB接入不能靠厂测发射。
现有A signed/Controller/同ROM及309精确恢复已核对，实际RF执行0。细节和包关联/
有限带宽/加密未知边界见docs/ws63_audio/sync-frame-contract.md最新节。
既有临时RX2/生产恢复FIT、PL、kernel/DTB、RAM加载器及ps7入口11项身份已核对，
见同证据目录recovery-verification.json及扩展索引；真实UART稳定by-id为Digilent
210279851331 if01。历史加载器不是可直接执行的当前owner授权，旧boot-ID不可复用。
本配置不切镜像/不采样；实际被动采集需先取得309授权并完成唯一owner/RAM恢复交接。

passive_rx2.py：正常IOB实验的接收端薄适配，复用已固定hash的参考Remote SSH参数、
RX2 iio_readdev原语与原样ADC summarize；不运行参考factory main/SerialAT。依赖Python3、
numpy、ssh，及已启动的资格化OEM2R2T/远端iio_readdev。没有WS63串口或命令入口，
不烧录、不复位、不加载镜像；会修改E310文档化IIO接收属性并在同boot/DMA空闲时恢复。
需要外部已交接的唯一owner；shell boot/owner/buffer检查不是原子内核锁。

接入：Receiver(remote,reference,output,fresh_boot_id).prepare(plan['iq'])，正常IOB
观察器在已冻结的真实触发处调用capture(label,samples)，最后restore()；不得重试失败
label，同实例最多4个窗口。prepare在任何属性写入前保存恢复数据，检查kernel/真实
RX2/loopback0/80MHz/ADC12bit/DDS0及双buffer空闲；使用固定2441MHz/16MS/s/10MHz/
0dB/TX LO down，逐次读回。写属性/启动DMA均带本boot及生产owner不存在的检查。
控制/媒体窗口只接受1048576/8388608样本；配置或实际读回不匹配则拒绝。

独立单窗口入口（不自动启动IOB，不等于首批四轮编排或同包关联）：
  python3 tools/ws63_audio/passive_rx2.py --plan tools/ws63_audio/configs/pcm-coupler-rf.json \
    --reference-tool <只读sparklink-hw>/scripts/hardware/ws63_rx2_capture.py \
    --identity <既有SSH私钥路径> --known-hosts <既有OEM主机pin文件> \
    --boot-id <本次OEM实际boot-id> --label first-media --samples 8388608 \
    --output artifacts/ws63-audio/<本次唯一接收目录>
输出reference/adapter/plan身份、receiver.json、ssh.jsonl、pending-process.json、时钟及
原始iq16。下载退出/完整长度/ADC格式均满足后才删除本工具远端临时IQ；否则保留远端
原始与本地partial。无自设SSH终止超时/自动重试；中断留下非终态PID，未确认该进程
结束前拒绝后续命令/恢复，不能另起一次采样。未恢复/重启/忙DMA不得写旧配置。
完整下载或ADC摘要不代表无采样丢失/CRC正确/封装责任/PCM成功；RF计数仍0，后续
正常IOB编排和独立解码另给证据。不会绕过默认301/305设备名单或授予309烧录权限。
离线测试：python3 -m unittest discover -s tools/ws63_audio -p test_passive_rx2.py -v
命令/所有权/恢复/失败夹具13项；初始软件阶段的pinned摘要只在合成ADC运行，不是E310实测。

2026-11-21实机就绪补充：同一适配器已在临时OEM RX2运行一个1048576复样本control，
实际16MS/s/10MHz/2441MHz/manual0dB，完整原样IQ、属性恢复及生产RAM/owner恢复见
artifacts/ws63-audio/rf-rx2-handoff-20261121-r1与sync-frame-contract.md。它不是正常
IOB/封装/PCM验收；四轮正常通信仍待309明确应用写入授权。新的OEM boot可能更换
host key，须用独立物理UART核对公钥并保存本次pin，禁止关闭严格校验或覆盖参考pin。
原生产镜像重启默认RF值不同；恢复须走其唯一owner既有prepare/stop并核对最终值，
不在生产owner旁直接操纵IIO。不得拿本次已结束的OEM boot或历史脚本作为新授权。

父连接首前缀独立解码（纯文件，不操作设备，不改变原prehost/PCM验收）：
  python3 tools/ws63_audio/prehost_failure_evidence.py <selected.uart.bin> --parent-prefix
返回complete仅表示版本1固定前缀完整、无溢出/非法/零时钟。记录采样在任务上下文、
IRQ复制前；index不证明事件/空口次序，回调可早于API同步返回。仅唯一匹配的同代
本机事件计算间隔；缺少/歧义/逆向为null，incoming端不伪造本地连接请求。没有
跨板时间计算、Controller原因重命名或连接/PCM成功结论。全1649工具/15相关夹具和
4份实板选定UART解码通过，硬件整体质量仍FAIL；详source-host-job-budget.md最新节。

rx_custody_evidence.py 的周期边界计数入口（纯文件，无设备效果）：
  python3 tools/ws63_audio/rx_custody_evidence.py <本端selected.uart.bin> \
    <同轮对端selected.uart.bin> --parent <本端父代次> --peer-parent <对端父代次>
依赖Python3和本目录已有wire/clock/periodic读器，无额外包。输入须先按原campaign
唯一启动窗口选定；不会自行挑成功窗口。只支持已退休、单binding的320B/10ms、
周期BODY323/MIC4、每组单SDU/单PDU档，不将该换算外推到分片/多SDU/多连接。
输出JSON和输入SHA，退出0仅表示计数边界一致；缺失/重复/旧代次/不支持geometry、
对端wire不一致、未退休、负差额或时钟账与OTHER不对应则退出1。不改原control-result。
分别给出TX→RX offered的UNKNOWN、本地围栏拒收、复制取消、BODY前未分类、RX时钟
拒收、Host准入/派发迟到和正式交付；不把mapped差额全部叫空口丢失，也不把BODY前
汇总自动叫prestart。两端的本地代次编号不要求相等，不比较native epoch和RX epoch。
计数闭合不证明逐帧或逐补零原因、RF包身份、校准时延或质量通过；时钟前缀溢出保持
all_clock_failure_details_complete=false。相关13项夹具命令：
  python3 -m unittest discover -s tools/ws63_audio -p test_rx_custody_evidence.py -v

RX last-good/SPAN隔离候选（默认OFF，当前未认定硬件支持）：
在原pcm-rx-pair-diag.json arguments + --pcm-source-slack上仅增加--pcm-rx-last-good。
build_audio.py CLI、component.cmake和成对manifest共同要求strict RX-only/prepared/
source-slack2，排除TX copy-first、内部续办、atomic、idle/defer等混合实验。公开PCM、
封装、缓存/r1/2ms/credit及原TX时钟不改。正常参考更新仍使旧副本不合格，不能重标。
新采样仅SPAN坏时可保留旧valid对象；任务getter通过coarse连续性和全部原守卫后
才返回旧对象。原1000us/15ms/100ms门槛不变，旧bracket不刷新，坏bracket不用来投影。

RX_RETAIN_SCOPE/CAUSE及最多2条RX_RETAIN_POINT仅在原退休任务出口打印，记录满
omitted明确。considered不是usable，usable也不是投影/正式交付/消费。零usable保持
exercised=false；有omitted时不宣称全部逐条证据。原RX/PAIR与质量判据不修改。
rx_clock_evidence.observation显式last_good_version=1，profile/manifest缺失或未声明
记录失败；无此参数的历史结果不变。rx_custody_evidence.py --rx-last-good只显式允许
该计数契约，不豁免旧质量FAIL。CLI构建会烧录前生成固件，但本身不烧录或复位设备。
SDK追加rx-last-good-link-audit.json，以真实有尺寸ELF函数核对task-only连续性检查、
无ISR调用该helper、无新clock/print/分配及原退休报告入口，不将其当WCET证明。
配置pcm-rx-last-good.json固定ABBA、两物理角色、4轮每端两段名义3s/40s观察/0重试；
A复用已冻结CANCEL原版，B仅新开关和元数据。首个原安全门禁失败就停止，不盲目补跑。
离线工具测试：python3 -m unittest discover -s tools/ws63_audio -p test_rx_last_good.py -v。

上述配方为独立 v1。保留源 timer、成对空闲、TX 严格回退、Host 截止和原
CANCEL 观察的组合以同一 --pcm-rx-last-good 生成 manifest v2。v2 只有 RX
入口可以使用合格的保留样本，TX 回退只读取当前有效样本。允许单侧应用 v2，
在本端所选启动记录上使用 rx_custody_evidence.py --rx-last-good 2。
原启动记录保持原命令。build_audio.py 生成固件和链接审计，离线证据工具读取
UART；两者均不写设备或复位。

RAM CANCEL来源隔离诊断：build_audio.py --native-cancel-source，依赖现有strict RX/
prepared/source-slack2 MEDIA基线，默认OFF；构建本身不烧录或复位。只在Controller副本
重绑三个RAM对象五处原生入队引用，保留ROM原调用及旧CANCEL回调，ROM内部路径不
经过新入口。退出后才由原退休报告输出4条定容记录；无匹配/重复保持UNKNOWN。
event_fence_evidence.cancel_source_trace为纯文件分析，caller解释另需实际ELF；不把
raw word12/16当CPU时间。SDK的cancel-source-link-audit.json检查真实有尺寸函数、
原ROM尾转移和五处接入，非完整CFG/IRQ/WCET证明。固定两角色0重试计划见configs/
pcm-cancel-source.json；实际设备操作仍通过既有301/305授权工具及资源静止门禁。
测试：python3 -m unittest discover -s tools/ws63_audio -p test_cancel_source.py -v；
原库身份/模型边界/复现命令及证据在docs/ws63_audio/native-event-anomaly.md最新节。
Control-wire codec equivalence (offline, no flash/reset/device changes):
  python3 tools/ws63_audio/wire_codec_equivalence.py artifacts/ws63-audio/NEW
Requires Python3, local Git history at45b810103, /usr/bin/clang and its sanitizers.
Compares the actual current C with that pinned original C, namespaced only in
generated artifacts; no second maintained codec. Inputs: current codec/header/
test and exact original SHA. Output: source/header snapshots, compiler argv and
identity, process terminal status, ASan/UBSan/default-LSan logs, binary hash and
field/boundary/alias comparison counts. Requires a new directory; no overwrite,
retry or process timeout. A restricted ptrace sandbox may reject LSan: retain
that failure and run through the normal authorized host executor, not disable it.
This concerns control opcodes1e/22..26, NOT the periodic3B media BODY. The448→73
ESTABLISH loop count is algorithmic work, not measured CPU time or a WCET bound.

Authorized normal-IOB coupler scope (2026-11-21 explicit user reply):
  control_campaign.py NEW --node1-build OLD_FROZEN_NODE1 --node2-build OLD_FROZEN_NODE2
    --client-serial 23121301 [or23121309] --coupler-rf --periodic-body-capture --seconds40 --full-window
Uses the SAME normal session/control/observers; --coupler-rf explicitly selects
301/309 and verified physical by-path UARTs. Default301/305 scope is unchanged;
no fault/reset-injection mode is allowed in this scope. Campaign DOES nRESET
the pair; no flash, no factory commands. Pair resource snapshot has the matching
explicit coupler_rf=True option, halt/read/resume only, never freeing resources.
coupler_rf.program_309(image,NEW_OUTPUT,restore=False) uses the existing WS63
OpenOCD flash driver, ONLY0x230000..0x3d6000 with exact frozen image digests.
restore=True accepts only the original whole-range restore digest. It DOES
flash/nRESET309 and requires exclusive ownership/old native resources quiet;
full-range readback is mandatory. Never bypass a failed retirement gate.
Dependencies: existing Python/pyserial/OpenOCD, pinned old SDKs and backup. Raw
backup/readback remains0600 in artifacts, never Git. tools/iso_probe defaults
and other worktrees are unchanged. Receiver and RF verdict remain separate;
normal samples use passive_rx2, never factory SLERST/SLETX. Offline scope tests:
PYTHONPATH=tools/ws63_audio python3 -m unittest test_coupler_rf test_control test_control_campaign test_periodic_native_snapshot test_periodic_body_capture

Fixed RF round execution (requires already handed-over OEM RX2, explicit
experiment authorization/backup/boot/pin receipts, and old resources quiet):
  python3 tools/ws63_audio/coupler_round.py artifacts/ws63-audio/EXPERIMENT 1
Then2/3/4 only if preceding result safe_for_next_round=true. Uses the frozen
9ecfbd1b SDKs and pcm-coupler-rf order, no retries. DOES flash/nRESET301/309;
passively samplesRX2(pre/media1/media2/post) through existing passive_rx2,
restores same-boot attributes after each round, and captures both resources.
External passive triggers use existing canonical held-reset UART offsets
published after each reset; old BOOT/READY bytes never qualify. Missing media
trigger or ADC clipping stops later rounds after observing the same running
campaign to terminal/retirement. Original full quality FAIL remains. Final
309 app restoration and production E310 restore are mandatory outer steps,
not supplied by a successful per-round result. Input/output identities and
raw IQ/UART/status go to the given existing experiment directory. No factory
AT, expected-payload synchronization, force-free or hardware-success synthesis.

Coupler provisioning correction: periodic_body_capture_profile and replay reader
require explicit coupler scope too; default301/305 unchanged. serial_flash.py
now accepts --coupler-rf ONLY for301/309 ws63-audio with both exact candidate
and exact matching original FWPKG hashes. Other serial profiles remain denied.
Future coupler_round provisioning reuses this normal ROM-loader flasher; raw
SWD program_309 remains exact-range restoration/fallback, never in parallel.
--prepared-from SETUP_ROUND is restricted to round1's preserved pre-UART
exit2 fixed-pair admission failure, no campaign/triggers and quiet resources.
It reuses the verified firmware/precontrol into a fresh acquisition directory,
not a retry of a radio trial. It is rejected for an attempted media window;
records the nonadjacent quiet-control limitation. Default execution never
resumes or overwrites an existing round directory.

Offline normal-IOB RF review (no device access or mutation):
  python3 tools/ws63_audio/coupler_rf_analysis.py NORMAL_ROUNDS MODEL_CHECKOUT NEW_SYNC_OUTPUT
  python3 tools/ws63_audio/coupler_phy_review.py NORMAL_ROUNDS NEW_SYNC_OUTPUT NEW_PHY_OUTPUT
Dependencies: Python3, NumPy, SciPy and the explicit reference nearlink_sdr model.
The first command copies/hashes the model's Python sources before import, records
Git identity, and freezes actual paired SED sync observations. It searches four
explicit serialization hypotheses at seven offsets within the frozen limited
bandwidth, using energy/known-sync correlation without expected PCM or CRC.
Outputs raw input hashes, all acquisition hypotheses and acquired .npy symbols.
The second deduplicates by sync score BEFORE CRC, then tests the64 standard
event-slot whitening seeds (SLE6.10.4). It reuses model Polar/demapper/data CRC,
cross-checks control CRC and uncoded data CRC with a separate scalar register,
and checks actual paired wire CRC24/pilot16:1. Seed enumeration is a diagnostic,
NOT actual event/channel identity. Ciphertext CRC is not decryption/MIC/PCM or
unique TX/RF/RX association. Empty control-only frames have no data CRC verdict.
All input/output directories are explicit; no WS63/E310 reset/flash/SSH/factory
AT, gain/LO changes or hardware retry. Existing acquisition/failed hypotheses
are retained. Tests (synthetic symbols are not RF validation):
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=FROZEN_SYNC_OUTPUT/model:tools/ws63_audio python3 -m unittest test_coupler_rf test_coupler_phy_review test_passive_rx2

Trigger limitation found in the actual frozen BODY run: EVENT/START generation2
is rendered from the control journal after media/parent retirement. Receiving
that text is NOT an active second-stream trigger. coupler_round now records
this evidence boundary explicitly; historical IQ/round results are unchanged.
Do not reuse its media-two predicate as a live source assertion. A subsequent
RF matrix needs an actual bounded online generation signal or prearmed capture;
the saved labels/file completeness do not establish active-media coverage.

Per-PDU PHY candidate (default OFF, no new supported profile):
  build_audio.py NEW [original secure PSK4M BODY restart/envelope arguments] --pcm-tx-mcs
This BUILD command adds a pinned native fill alias and actual C owner hook. The
existing original constructor prepares address/length/MIC/dataid; the owning
slot copies admitted SED rate/polar into TXPD18 low4 before original queue
publication. Original producer/retirement/align4/EM ownership remain. Output
manifest pcm_tx_mcs_version=1 and retired TX_PHY counts; build does NOT flash.
Original default mode remains the comparison. No RF/throughput/AUTO claim.
Actual C + ORIGINAL RV32 constructors, local test only:
  python3 tools/ws63_audio/native_tx_contract.py NEW --case-set periodic-body --tx-mcs --profiles plain secure --qemu LOCAL_STRICT_ROM_QEMU --probe-dir LOCAL_FROZEN_PROBES
20 selected periodic vectors; original function bytes are compared, actual
2→11 writes and queue-time assertion checked. Allocator/clock/MIC/list/retirement
are fixtures. No target reset/flash or cipher/airtime/real restart proof.

tx_mcs_evidence.linked(BUILD) reuses final ELF call witnesses and checks
fill-before-original-queue order plus the pinned alias/manifest/image.
observation(UART,MANIFEST,ENVELOPE) separately checks retired TX_PHY counters,
one owned final TXPD and MCS execution version; mixed/default policies cannot
inherit selected evidence. No device access or change to original quality FAIL.
configs/pcm-tx-mcs.json freezes the finite ABBA experiment; serial_flash and
control_campaign remain the only existing flash/reset/capture entry points.

BODY multi-stream fault source history (read-only observation, version1):
  python3 -m unittest discover -s tools/ws63_audio -p test_fault_stream_history.py
  PYTHONPATH=tools/ws63_audio python3 -c 'from pathlib import Path; from secure_pcm_evidence import fault_stream_observation; import json; print(json.dumps(fault_stream_observation(Path("SELECTED_UART").read_bytes(),10000),indent=2))'
Dependencies: Python standard library; selected immutable single-boot UART,
matching frozen build/campaign identity must be checked by the existing capture
entry. No flash, reset, device write or modification of control-result.
Inputs: old FAULT_SOURCE_RUN/END/retirement plus new FAULT_STREAM_SCOPE/RUN/
CALLBACK. Output: separate history verdict, unchanged legacy source verdict,
per-STOP-boundary source/submission/RX/consume deltas and callback CRC metadata.
Missing/duplicate/truncated/old-owner/overflow/rollback evidence fails closed.
Metadata CRC values are not content validation, per-frame loss attribution,
RF packet identity, automatic recovery or E2E proof. Historical v1 counts remain.
configs/pcm-fault-stream.json fixes the next distinct two-role observation run:
same B media/MCS settings, nominal two3s streams,40s UART observation, zero retry,
stop later rounds on first fault. Actual image hashes are frozen separately in
artifacts/ws63-audio/readiness-fault-stream-20261121-r1/matrix-plan.json. Existing
serial_flash/control_campaign are the device mutation entries; this JSON and
fault_stream_observation are not flash/reset commands or an AUTO recovery test.

Pre-cleanup fault diagnostic (intrusive; no new firmware/flash):
  python3 -m unittest discover -s tools/ws63_audio -p test_core_fault_watch.py
  PYTHONPATH=tools/ws63_audio python3 -c 'from core_fault_watch import prepare; prepare("23121301","FROZEN_NODE2_BUILD","NEW_AUDIO_ARTIFACT_DIR","MATCHING_FLASH_METADATA")'
  python3 tools/ws63_audio/core_fault_watch.py PREPARED_AUDIO_ARTIFACT_DIR
Dependencies: existing compiler GDB, hs-openocd, Python; Tcl8.6 for local tests.
Prepare is offline: verifies signed/ELF/flash binding, DWARF scalar bounds and
watchdog call edge. Run briefly halts the authorized CPU, verifies code bytes,
arms one hardware breakpoint before media, resumes, waits <=20s, copies fixed
SRAM scalars, removes its breakpoint and resumes its own halt. No reset, flash,
application memory write, dynamic pointer following or key/payload read.
Never invoke during another OpenOCD owner. Coordinate after both normal held
resets and before media; late arming rejects without retry. Unknown halt stays
halted for explicit investigation. Timeout removes only the owned breakpoint.
Output: watch.cfg/json, offline GDB layouts, OpenOCD log and scalar snapshot.
Run is one-shot; watch.json PID/terminal and command hash prevent rerun/change.
An exact PC hit proves a fault boundary snapshot, not PCM quality, air delivery,
causality or normal recovery. Read registers/PC and owner identities separately.

Prearmed normal-IOB RF follow-up (receiver only, no WS63 commands):
  passive_rx2.py --output NEW --plan FROZEN_RF_PLAN --identity LOCAL_SSH_KEY --known-hosts PINNED_HOSTS --boot-id FRESH_OEM_BOOT --prearmed-train
Reuse the original qualified OEM handoff/RX2 configuration, never production
owner or a stale boot. New opt-in mode collects precontrol,16x8388608 complex
samples and postcontrol, then restores same-boot attributes. Original single
capture CLI/count limit is unchanged.16 chunks total8.388608s IQ/512MiB plus
controls; only one32MiB remote file is retained at a time. Independent guard,
SSH startup, capture return and download create explicit gaps. This is neither
continuous coverage nor a source-activity or synchronized-time assertion.
RX2_TRAIN_LAUNCH is a HOST launch notice for the first acquisition request;
normal IOB campaign must start afterwards while the receiver process is live.
Receiver performs no UART/AT/flash/reset and cannot start a source. Caller must
freeze/record source spans, launch overhead, all gaps and missed evidence.
Failure stops without chunk retry. Partial local/remote originals are retained;
restore refuses live SSH/changed boot/owner. No decoder is told an expected
payload or modulation. Original quality and RF CRC/MIC boundaries remain.
The pending followup_repaired section of configs/pcm-coupler-rf.json is NOT
permission and is not consumed by the old candidate/range flash guards. It
requires fresh explicit309 authorization, then normal fixed-matrix integration;
never run the old coupler_round against new images by changing its constants.

Authorization follow-up: user approved exact8db/3d8000 and retaining the audio
application on301/305/309. New serial_flash --coupler-rf-repaired requires
--coupler-rf and only the new two exact image/package pairs. Old scope remains.
Existing coupler_round.py EXPERIMENT INDEX --repaired [--installed-receipts JSON]
uses the frozen repaired plan and explicit authorization receipt. Exact receipt
reuse avoids duplicate first-round flashing; each role's image must match. It
checks resources before normal campaign, runs existing capture_train in one
exclusive worker before campaign, retains all16 chunks/gaps, joins the worker
before restore and retains original quality FAIL. No second IOB stack or source
trigger API is created. Scope/config/boot/owner/readback checks remain required.

Offline repaired capture review, no device access:
  python3 coupler_rf_analysis.py EXPERIMENT PRIOR_OFFLINE_SYNC NEW_OUTPUT --frozen-model --rounds 1 --labels prearm-02 prearm-04 prearm-06 prearm-08
  python3 coupler_phy_review.py EXPERIMENT SYNC_OUTPUT NEW_PHY_OUTPUT
Use Python with numpy/scipy and the hash-inventoried exact earlier model; no
reference-tree edits/import writes. --frozen-model checks complete old source
inventory; --rounds/--labels record explicit subsets before search. Default
search includes all media/prearm chunks. Selected subsets must not hide the
remaining captures; actual batch used round1 4+12 chunks,round2 all16. Header
selection stays sync-only with original threshold/offsets; MCS comes from actual
CRC-valid LQI. Post-FEC scalar CRC audit observes unchanged model output, restores
its function immediately and never changes CRC/decoder result. Synthetic3cases
prove plumbing only. RF actual event/channel, MIC/decrypt and exact TX/RX join
remain independent requirements. Read raw carrier/candidate and failure data.

FAULT task metadata (default OFF; no new media queue):
  build_audio.py OLD_MATCHING_BODY_ARGS --pcm-fault-live
Requires retained secure PSK4M BODY restart and existing Host stage/history/RX
admission trace. Paired typed pcm_fault_live_version1; no policy/wire changes.
Captures existing native FIFO/TX/Host metadata once on FAULT before logging,
after public core RX clear; reports only through parked retirement output.
See docs/ws63_audio/endpoint-rearm.txt for ownership and evidence boundary.
  python3 tools/ws63_audio/fault_live_evidence.py SELECTED_UART NEW_JSON
Input raw UART; creates new JSON only, SHA and per-check results; no devices,
flash, reset, UART writes, keys or PCM extraction. Exit1 if absent/truncated/
wrong identity/ring/incomplete or missing parent-retired output evidence;
snapshot_complete can still distinguish a complete value without that output
receipt. No root-cause/RF/recovery/media acceptance is inferred.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_fault_live_evidence test_fault_stream_history
Actual C targets test_native,test_native_rx_flow,test_fault_live; last exercises
real endpoint/core with native/Host getter fixtures, not hardware. Build tool
creates firmware but does not flash/reset; hardware remains explicit campaign.

First original LATE source, default OFF --native-event-source:
  build_audio.py EXACT_FAULT_LIVE_BODY_ARGS --native-event-source
Requires existing fault-live retained secure PSK4M BODY with RX Controller clock.
Adds no radio clock transaction. Reads first owned LATE's live8B EM IRQ entry
only after pinned caller/allocator/span/index checks; copies last already-read
ISR clock bracket, one rare TCXO observation, native info and exact owner.
Same task-only native map retirement report; old anomaly/allnormal gate retained.
  PYTHONPATH=tools/ws63_audio python3 -c 'from event_fence_evidence import event_source; from pathlib import Path; print(event_source(Path("SELECTED_UART").read_bytes(),PARENT,CHILD,ROLE,1))'
Input one reset-selected UART and exact identities; returns independent raw
records/checks/time differences, not root/RF/media acceptance. Missing,wrong
caller/type/label or truncated records fail evidence. Wide native clock brackets
remain raw diagnostic evidence, never admission. Standard service_timing reader
includes timing.native_event_source only for declared/new data.
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_event_source test_native_event_anomaly test_controller_clock_evidence
Actual C targets test_native_event_source/test_native_controller_clock_source.
This audit/parser does not access devices. Build creates firmware, not flash.
Hardware uses existing serial_flash/control_campaign and prior authorization.
Docs native-event-anomaly.md records pinned addresses, scope and artifact paths.

2026-11-21 --native-period-cost v2 retains the five exact-update wall marks
and adds one TCXO after the original ROM EEQ push plus bounded six-byte EEQ
readback. Uses the existing build_audio/control_campaign/serial_flash flow and
normal IOB firmware; WILL flash/reset selected authorized boards when those
hardware commands are run. No RF sampling. Raw firmware/UART go to artifacts/;
IOB_UPDATE_EEQ is retired-only control evidence, not PCM framing or RF success.
Dependencies remain the pinned Controller/ROM, compiler and existing Python
modules. Version1 remains readable; mixed peers or incomplete v2 records fail.
See native-event-anomaly.md for exact paths, inputs/outputs and reproduction.

--native-prepare-sram is an isolated build-only placement candidate requiring
--native-period-cost v2. It places selected existing prepare C functions in the
SDK's existing SRAM boot-copy section; no loader, protocol or timing-policy edit.
Build dependencies are unchanged. Outputs include native-prepare-placement.json
and native-prepare-code.bin with exact ELF/load bounds and function hashes for
independent live code readback. native_prepare_evidence.py never flashes/resets.
Existing serial_flash/control_campaign DO flash/reset authorized selected boards;
use a frozen matrix after quiet preflight. Raw images/UART/readbacks stay in
artifacts/. Host option AUDIO_NATIVE_PREP_SRAM exercises the same C attributes,
not actual MCU placement or a performance/PCM acceptance result.
After the frozen hardware round retires, dump the SRAM_code range from
native-prepare-placement.json through the existing OpenOCD ws63_ap1_dump.
python3 tools/ws63_audio/native_prepare_evidence.py BUILD AP1-DUMP
recomputes selected function bytes from the actual ELF without rewriting it;
JSON/exit status verifies only those code bytes. CPU-running/serial/provenance
must be retained separately in OpenOCD/campaign metadata. It does not flash,
reset,halt or contact devices. The SRAM dump range contains code,not PCM/keys.

--pcm-submit-sram is an isolated extension of --native-prepare-sram: nine existing
complete-SDU submit/collection functions use the same SDK SRAM boot-copy section.
It changes code placement only, not PCM, collection windows, guards or policy.
Both peers must declare pcm_submit_sram_version=1; missing/false remains the old
profile. native_prepare_evidence.py reuses the same ELF/copy-bound and actual
runtime-byte checks and includes all nine functions when this revision is set.
The CLI reads BUILD and a previously captured complete .text_sram DUMP; it never
flashes, resets or accesses hardware. A valid code dump is not PCM/RF acceptance.
Host exercise: cmake -S src/application/ws63/ws63_audio -B HOST_BUILD
  -DAUDIO_SANITIZERS=ON -DAUDIO_NATIVE_PREP_SRAM=ON -DAUDIO_SUBMIT_SRAM=ON
Then build and run the relevant existing CTests; clocks/Controller remain fixtures.

Initial ACB reason28 original-operand diagnostic (2026-11-23)
---------------------------------------------------------
Reuses the prehost campaign's exclusive UART/Tcl process owner; does NOT flash.
Only T301/G305 with the frozen existing c2945a1a A images is admitted. It uses
nRESET, briefly halts to verify exact native Flash bytes, then places hardware
breakpoints at T's real CON_IND parser and G's original disconnect entry. T is
held before CON_IND handling; G's unchanged timeout can then be inspected.
One attempt/zero retries; fixed boot15s/trigger20s/retirement20s windows. It reads
original a0..a6/ra/pc/mstatus and five bounded native scalars, not security keys.
No fresh radio clock, firmware observer, application-memory/register write or
cache/r1/2ms/credit/airtime change. Breakpoints perturb scheduling and radio:
this is NOT spontaneous-failure reproduction, PCM/RF or recovery acceptance.

READ-ONLY static contract (Python3 + SDK objdump already used by build audits):
 python3 tools/ws63_audio/prehost_failure_evidence.py artifacts/ws63-audio/build-prepare-sram-node2-20261121-r1 --initial-timeout-link
INTRUSIVE, after exclusive ownership/quiet-resource preflight:
 /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/prehost_failure_campaign.py NEW --initial-acb-binding tools/ws63_audio/configs/pcm-parent-timeout.json
Output NEW/campaign.json, exact-code .bin, raw UART, device mapping, OpenOCD logs
and captured driver. Always take both final resource snapshots separately with
periodic_native_snapshot.capture_pair_resources; no retry/reset on an observation
timeout, preserve any unexpected halt/live server without a safe control channel.
READ-ONLY operand JSON must contain record and exact linked contract:
 python3 tools/ws63_audio/prehost_failure_evidence.py operands.json --initial-timeout-operands
That command proves consistency only; it cannot prove the capture's provenance.
Details and limits: docs/ws63_audio/peer-cache-retirement.md.
Read-only complete controlled-capture review (requires Git/ELF audit tools, no
serial access and no device dependencies):
 python3 tools/ws63_audio/prehost_failure_evidence.py artifacts/ws63-audio/control-parent-initial-timeout-20261123-r1 --initial-timeout-capture
It independently checks frozen tool/config source, actual Flash bytes, bounded
operation allowlist/order, original registers and AP1 bytes before/after cache
sync, clean own-BP release, terminal process records and fresh UART identity.
Only controlled_original_branch_observed can pass; spontaneous failure, PCM/RF
and automatic/secure recovery remain false. Resource snapshots are separate.

Normal parent/PCM disconnect watch (2026-11-23; no forced peer failure)
------------------------------------------------------------------
Same prehost capture entry and five-field/compare-operand reader, selected by
configs/pcm-parent-observe.json. One attempt/zero retries, same c2945a1a A images.
Both reset; release G305, require clean READY with T301 still held in reset,
verify original G Flash code and arm its disc-entry hardware BP, resume G, then
release T. T is NEVER halted after reset and has no breakpoint. The normal
firmware may discover/configure/run its two nominal3s 320B/10ms streams.
40s is a host observation window, not actual source duration. A real G native
disconnect decision triggers the original operand reader; otherwise the full
window is retained with native_disconnect_not_observed. Neither outcome alone
proves natural root cause, quality, latency, safe reconnect or standards/RF.

INTRUSIVE authorized301/305 only; nRESET and owned G hardware BP, no flash:
 /home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/prehost_failure_campaign.py NEW --acb-binding tools/ws63_audio/configs/pcm-parent-observe.json
No source/cache/r1/2ms/credit/slot changes or retry. The original actual Tcl reset
responses are retained in serial.reset.log; held_reset_boundary verifies live
UART drain while reset is asserted. Metadata includes actual builds and bounded
reset events for the EXISTING periodic_body_capture observer; its strict quality
result is preserved and never replaced by a debugger-completion pass.
If no trigger fires, G is briefly halted only after40s to remove its hardware BP,
then resumed. A real trigger delays teardown after the already-made native
decision, so its post-trigger times cannot be normal performance evidence.
Read both final resource inventories separately; unexpected PC/live poisoned
server is preserved, not forced resumed/reset/killed. No309/E310 operation.
Read-only normal-watch provenance and UNCHANGED periodic-result replay:
 python3 tools/ws63_audio/prehost_failure_evidence.py artifacts/ws63-audio/control-parent-observe-20261123-r1 --parent-observe-capture
Requires captured Git tool/config, verified A metadata, actual original G code,
G arming before peer release, NO active-window explicit halt/peer reset, exact
owned cleanup PC, terminal processes, real held-reset UART and byte-equivalent
JSON replay of periodic_body_capture. A complete observation may retain
original_periodic_result_pass=false. It never closes the old spontaneous cause.
Selected-boot count partitions reuse rx_custody_evidence.py; do not create a new
RX/PCM analyzer or turn count closure into per-zero/per-air-packet attribution.

Stopped TX rejection archive, schema1 (2026-11-23)
------------------------------------------------
No new device command or per-frame observer. ws63_service_channel_stopped copies
existing per-stream service-stage/result/receipt counters into the original two
CYCLE snapshots; CYCLE_TX_REJECT prints only through the existing retired report.
No media/clock/credit/slot change. Manifest pcm_cycle_tx_reject_version1 selects
these additional rows for real timed/BODY restart; absent0 keeps old evidence.
Build_audio and control_campaign carry the same typed revision. No extra flag.
Read-only Python: pcm_restart_evidence.cycle_tx_reject_observation; the existing
body_restart_evidence.observation/periodic_body_capture require it for version1.
The generic timed_restart_observation and its timed-native CLI, parameter,
zero-trace, Host-failure and STOP-tail readers propagate the same manifest
revision. Typed0 legacy reports remain unchanged; typed1 missing/inconsistent
rows or unexpected unversioned rows fail observation, never waive quality.
Inputs: original CYCLE_TIME/CYCLE_TRANSPORT plus exactly two CYCLE_TX_REJECT rows.
Output: typed owner/count consistency and original stage/code marginals; never
per-SDU/cross-product/RF proof or a waiver of original PCM quality FAIL.
Deps: Python3 for readers, normal C/SDK toolchain for producer. Tests:
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_restart_evidence test_body_restart_evidence test_periodic_body_capture
Actual C getter/STOP/ownership tests are test_timed_restart in the host suite.
Readers never flash/reset; ordinary firmware build/campaign/flash effects retain
their existing README contracts. Raw firmware/UART/analysis belongs in artifacts.

Isolated submit compiler candidate (2026-11-23)
----------------------------------------------
--pcm-submit-o2 defaults OFF. Requires existing retained PSK4M periodic BODY,
prepare SRAM and original submit placement. Pinned GCC optimize("O2") on exactly
three marked submit/collection functions; no whole-SDK options or SRAM move.
Manifest pcm_submit_o2_version0/1 is typed and peer-matched by pcm_profile.
Purpose: test execution-cost effects with unchanged source algorithms/windows.
No speed/quality/WCET/capability claim from compilation alone. Ordinary build/
flash/campaign side effects are unchanged; readers/tests never touch hardware.
Deps/outputs: existing SDK GCC/build inputs; ELF/map/signed app/manifest and
original audits in artifacts. Related read-only profile test:
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_prepare_evidence
Exact baseline arguments and frozen candidate identities are recorded per
campaign; do not combine with --pcm-submit-sram in this isolated comparison.
Completed frozen ABBA e1993a5b:4/4,zero retries; A/B formal1350/1396 but mixed
per-direction results and all original quality FAIL. DefaultOFF/unpromoted;
kept only for exact comparison reproduction,not a supported low-latency mode.

Checked RX + serialized source handoff composition (2026-11-23)
--------------------------------------------------------------
Reuse --pcm-rx-checked-copy in the existing retained MEDIA/relay/handoff recipe.
Build_audio derives pcm_rx_handoff_copy_version1,not a new protocol/CLI flag.
Typed paired0/1 and all original controls apply; missing0 keeps old exclusion.
CMake requires actual copy/handoff/relay/MEDIA flags before permitting it.
Native ROM checked-copy and handoff link audits remain independently required.
No new device entry or queue. Build/flash/campaign side effects remain as above;
profile readers and tests do not touch devices. Model/repro commands:
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_source_handoff test_body_media_update
 ctest --test-dir BUILD -R checked_native_RX_during_source_and_Host_handoff --output-on-failure
The latter uses actual native FIFO/work code but modeled ROM/kernel/Controller;
its callback is native,not formal PCM. Formal upper-pipeline models and hardware
results are separate. Raw evidence/config identities live in artifacts.

configs/pcm-rx-handoff-copy.json freezes current source0250 RX/handoff composition
against exact e83 baseline: ABBA4,two G/T roles,2x3000ms sources,40s observation,
zero retries. This file itself is inert. Rebuild using frozen image manifest
argv; build_audio has no device side effects. Archived one-shot round drivers
under artifacts/rx-handoff-copy-* DO flash/reset301/305 in application scope;
read-only use stack_audit/evidence replayers instead. Checked-copy/owner tests
are not hardware or causal speed proof; all original quality gates remain.
RX/handoff frozen ABBA completed4/4,0 retries; default remainsOFF,all4 original
quality FAIL retained. Formal A1316/B1324 with opposing directional changes;
no measured per-copy latency/consistent gain. Actual ownership/resources/code
readback pass; see source-host-job-budget.md and rx-handoff-copy-*/aggregate.json.
Use frozen observer replay/integrity checks for review,not archived flash drivers.

source_distribution_evidence.py is a read-only module used by the existing BODY
observer. New retained BODY+relay+post-phase builds derive source distribution1;
no new CLI switch. Six per-STOP local wall histograms reuse existing stamps;
2 budgets+12 phase rows are emitted only by retired CYCLE reports. Missing/partial/
overflow are explicit; not pure CPU/IRQ,per-refusal or calibrated latency evidence.
Reproduce Python boundaries: PYTHONPATH=tools/ws63_audio python3 -m unittest test_source_distribution_evidence
C model: ctest --test-dir BUILD -R source_return_exhaustive_phase_population
Neither command flashes/resets. Full SDK/device evidence follows source-host-job-budget.md.
Source distribution5c4f678d/freezebdaab09c completed2 fixed hardware roles,0 retries:
2422/2422 complete jobs,all48 per-STOP phase rows reconcile;two original quality
FAIL retained. Weighted local generation102us,flush2215us;not CPU/per-refusal or
future bounds. Source-populations/result-summary and frozen observers retained
under artifacts/source-distribution-*. Do not execute archived device drivers
for read-only reproduction. All QoS/security/RF/long-test requirements remain.

The same module also provides an EXPLICIT offline critical-path command:
  PYTHONPATH=tools/ws63_audio:artifacts/ws63-audio/wire-codec-hardware-20261121-r1/external-readonly-deps python3 tools/ws63_audio/source_distribution_evidence.py CAMPAIGN --output NEW.json
Add --tx-expiry --replay-current to reconcile the two STOP populations with the
last stream's receipt, selection freshness, native and IRQ records. The JSON
contains board-local source/parent/ticket results and strictly after-cutoff
offsets. Mixed failure populations retain separate result/stage totals rather
than guessing a joint count. Add --tx-stage-bounds to output, for each STOP,
the minimum and maximum number of expired SDUs compatible with each stage's
count, total expiry and the independently known SELECT expirations. Neither
endpoint of a range assigns any individual ticket or an RF result. Without
the option the JSON shape is unchanged. Unmeasured residency stays null. The command
reads files and creates only the requested JSON. It does not open devices,
flash or reset. Use the same source-distribution tests below.
For the two-lock, retained BODY Host wall build, add --pcm-tx-cutoff-trace to
build_audio.py with --pcm-host-wall --pcm-body-periodic --pcm-restart and
--pcm-tx-native-frontier. Build only, no flash/reset. The on-board trace
classifies existing pre-copy window rejects. It uses no new clocks. Two
paused owner totals are printed after retirement. In the offline command
above add --tx-expiry --tx-cutoff to require these records and compare the
two stopped streams with the last owner's saved ticket prefix. Unclassified
publication errors stay separate. A missing profile, an unknown crossing or
inconsistent totals fail this observation, without changing the media result.
Add --rx-expiry --replay-current to reconcile admission, late dispatch and
incomplete dispatch across the two STOP populations. For the saved RX prefix,
the command reports the first recorded admission boundary at or past conditional
r1, and the stage containing the local dispatch cutoff when marker identity
and coverage are complete. A previous Host exit does not identify the task
that handled the publication. Only a timer with the matching stream and target
supplies an arm offset. The original quality verdict remains intact.
Dependencies: Python3,the existing BODY evidence modules and their pinned local
wire-codec read-only dependencies. Inputs are an existing source-distribution1
campaign,its raw UART/build inputs,frozen observer copies and original result.
It verifies frozen tool hashes and requires serialized normal-reader replay to
equal the retained result (including FAIL),then joins ONLY identical parent,
source generation,ticket and source post. No flash/reset/device access or SDK
build. Existing output is refused; missing intersections remain explicit.
Outputs: source/flush/receipt/clock/selection/native/return wall intervals,
signed margins to the ORIGINAL conditional cutoff,and saved maximum IRQ/task
overlaps. A maximum overlap0 is NOT zero IRQ/task residence in that phase.
IRQ and away-task residence can overlap;do not add them or call the residual CPU.
Coverage is LAST-source first4 jobs intersected with separate bounded TX prefixes,
not all jobs or marginal-histogram reconstruction. Unmeasured cost stays null.
Source-prefix completeness,local native acceptance,RF result,formal application
delivery and quality remain separate. No legacy normal-observer output changes.
Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_source_distribution_evidence test_source_flush_evidence test_tx_accept_prefix test_service_timing_evidence
Actual two-role replay/16 exact joins is documented in source-host-job-budget.md;
it adds0 hardware rounds and preserves both original full-quality failures.

2026-11-23 syncword word constraints: audit_syncword_math.py retains its old
frame0-encode proof/output and adds linked_validation(),used by secure SDK
builds to emit syncword-validation-link-audit.json. It inspects the actual sized
pure word helper's direct graph,no cycles/external calls/runtime data,and the
real validation edge. Independent C differential evidence is still required;
this is not the full caller/IRQ CFG,CPU time,RV32 execution or WCET proof.
Existing CLI compares supplied hashed before.c/current C over all24-bit PIDs,
unchanged-frame1/invalid ABI and transactional outputs;no device access:
  python3 tools/ws63_audio/audit_syncword_math.py BEFORE.c NEW_ARTIFACT_NAME
The new production-C arbitrary-word model uses a serial oracle,edge/run/transition
thresholds and fixed-seed inputs. Run CTest iob_syncword_parallel_word_constraints
or the full existing sanitizer suite;neither flashes/resets. Real A/B role
campaigns are separate,see crypto-identity-cache.md and frozen config. No PCM,
security check,period/r1/cache/credit/PHY or expected payload is changed.

27209004/5c513cb4 word-validation A/B completed exactly8 rounds,0 retries.
All8 full-quality FAILs remain:formal A2643/B2649 with opposite role changes,
zeros A2033/B2092;guard-prefix samples lower,not a QoS or WCET pass. Source9670
jobs and16 resource/code/full-app terminal readbacks/128 callback CRCs reconcile.
Use comparison.json and crypto-identity-cache.md for exact scopes. Original
failure-inputs/logs preserve the one-shot stage recipe's cancelled-subset error;
the existing rx_custody_evidence.observe correctly treats copy_cancelled as a
SUBSET of copy_retired. No production reader/statistics/quality gate changed.
Final installed images are A G301/node2,T305/node1;do not use B ELF for its live
addresses. Archived hardware/round scripts flash/reset,not read-only reproduction.

2026-11-23 source core entry (private version1)
source_distribution_evidence.core_policy/core_observation adds strict paired metadata and
CYCLE_CORE_ENTRY/PREFIX per STOP to the existing BODY reader. No new command/framework.
Input: selected complete UART + frozen build manifests. Output: two interval populations,
first4 exact source identities, explicit missing/invalid/saturated coverage. Version0 keeps
old reader outputs. No flash/reset/device writes in readers/tests. build_audio emits a
selected actual FUNC/call witness (not whole CFG/WCET). Build/flash/control_campaign keep
their documented device effects. Dependencies and commands: existing Python/native ELF
utilities and host CMake/Clang; details in docs/ws63_audio/source-host-job-budget.md.

source-core-entry-20261123-r1 terminal result: two fixed G/T mappings executed,
original quality2/2 FAIL. Existing core stamp coverage2408jobs/32 bounded prefixes,
16 exact last-source receipt joins; no new clocks. Official reader outputs and
same124 frozen tools replay identically. See source-host-job-budget.md for counts,
remaining unknowns and seal. Archived raw drivers are one-shot recipes: NEVER
rerun them in their original artifact root; use fresh paths and a newly frozen
fixed device plan. Read-only core_policy/core_observation/core_linked and tests
have no device effect. No RF/latency/quality or M0-M5 completion claim.

2026-11-23 explicit normal STOP on retained BODY MEDIA
--pcm-normal-stop selects existing bounded DRAIN for the current secure retained
T-client relay/ready MEDIA configuration, excludes --pcm-stop-cancel and injected
fault/slow modes. DefaultOFF; no wire/header/clock/cache/credit change. Same
build_audio/control_campaign commands and dependencies; they DO flash/reset/run
only via the previously documented device tools. Version1 metadata is paired;
NORMAL_STOP_SCOPE is a cold declaration,not completion. Existing CYCLE_STOP_TAIL,
retained identity/source/formal/sink/native resource readers remain authoritative.
Read-only tests/readers: PYTHONPATH=tools/ws63_audio python3 -m unittest test_normal_stop
Actual C/reproduce/fixture boundaries: docs/ws63_audio/stop-tail-policy.md.

normal-stop-20261123-r1 closeout: first fixed attempt failed before parent LLCP/
IOB READY; no PCM or STOP,second unexecuted,zero retries. Do not count this as
DRAIN failure or PCM0-delivery. Frozen124 tools replay original FAIL unchanged.
SDK/17 actual C tests/175 tools remain their own scopes. Existing parent-entry
reader uses complete+checks (not observation_pass); one-shot caller KeyError is
preserved. initial_timeout_linked is only static proof until original natural
operands are captured. 309 read-only image/stage98/seek-stopped snapshot is current
state,not retrospective RF innocence or a new PCM test. See stop-tail-policy.md.
Do not rerun archived hardware drivers in-place or append retries to old plans.

2026-11-23 passive native ACB pre-cleanup reason28 prefix (default OFF)
  build_audio.py NEW [the frozen normal-STOP PSK4M BODY arguments]
    --native-acb-timeout
  Reuses the existing pinned same-object overlay. Builds only; this command
  does NOT flash/reset. Device actions remain explicit serial_flash/campaign.
  One first-attempt owner,4 fixed records,raw registers and five non-secret env
  fields. No clock,heap,ISR output or timeout/media-policy change. Original
  decision executes first; original cleanup always runs after capture. Output
  only through the existing retired control prefix. Overflow/invalid is failure
  of evidence,not a native protocol result. No new PCM queue/task/framework.
  Read-only (Python3,local pinned RV32 binutils,matched build/ELF/archive inputs):
    python3 tools/ws63_audio/prehost_failure_evidence.py BUILD --passive-timeout-link
    python3 tools/ws63_audio/prehost_failure_evidence.py SELECTED_UART --passive-timeout-uart --build BUILD
  Outputs JSON to stdout; no USB,halt,reset,flash or input mutation. A zero-record
  complete prefix is UNEXERCISED,not proof of a fix. Operand consistency is not
  natural-trigger/RF/PCM proof; campaign provenance and actual readback required.
  Old intrusive tool refuses an image with this new entry. Captured PC is the
  linked trampoline address,not independently sampled PC. Do not combine traces
  from different images/generations or compare uncalibrated peer clocks.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_acb_timeout test_prehost_failure_evidence test_normal_stop test_application_radio_role test_body_media_update test_body_restart_evidence test_body_stop_cancel test_periodic_body_psk4m
  Actual C target test_acb_timeout/CTest native_ACB_pre_cleanup_bounded_copy;
  same clang ASan/UBSan configuration as normal STOP. Host memory/IRQ are fixtures;
  assembly entry/native cleanup are audited separately,not executed in this C test.
  Evidence/failed fixture logs and scope: reconnect-manager.txt latest section,
  artifacts/ws63-audio/acb-timeout-passive-20261123-r1. No hardware success yet.

2026-11-23 maximum-outer IRQ GLE head metadata (default OFF)
  build_audio.py NEW [the current normal STOP PSK4M BODY arguments] --pcm-irq-queue
  Build only,no board action. Typed paired pcm_irq_queue_version1. Requires the
  existing TX IRQ/rejected/frontier owner. Reuses its maximum clock bracket,
  stores one EM head before/after plus its bounded25-slot table pointer. No new
  clock,dequeue,IRQ policy,PCM pool,credit or Controller alias. All output retired.
  Index is modulo: even delta1 does NOT prove one dispatch or no ring wrap.
  Head readiness/reuse/nesting preserve uncertainty. Entire IRQ wall is never
  one callback's CPU time. Guard failure is evidence failure,not protocol result.
  Read-only (Python3,local pinned RV32 binutils,matched final build inputs):
    python3 tools/ws63_audio/irq_queue_evidence.py BUILD
    python3 tools/ws63_audio/irq_queue_evidence.py BUILD --uart SELECTED_UART --dispatch-file ACTUAL_100B_TABLE
  JSON stdout; no USB,flash,reset,halt,input mutation or RF. Build audit checks
  actual code/table and original clock count,not full CFG/WCET/native execution.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_irq_queue_evidence
  C target test_irq_queue / CTest native_IRQ_head_metadata_without_extra_clock;
  same clang ASan/UBSan config and explicit fixture boundaries as original IRQ.
  Evidence/scope: source-host-job-budget.md latest section; host-tx-budget-20261123-r2.

  IRQ dispatch table is a ROM-initialized RAM/NOBITS export in this ELF. The
  link audit proves its actual25-slot extent,not its contents. UART analysis
  REQUIRES matching100B runtime readback plus campaign/image provenance; raw
  binary parser alone explicitly does NOT prove hardware origin. GCC emits
  one bounded28B scratch memset; exact owner/range/short libc path audited,
  without fabricating a whole unsized libc FUNC or allowing arbitrary calls.

  Runtime callback outside the pinned ROM must be an exact sized executable
  FUNC entry of the matching ELF,including TCM; arbitrary SRAM/Flash addresses
  and mid-function pointers are rejected. This classification is not instruction
  readback. Hardware provenance must independently match physical code bytes,
  whole application,selected SRAM,registration and CPU state. The first IRQ
  campaign's old classifier failure is preserved; continuation of only its
  unexecuted original round is SHA-bound in configs/pcm-irq-queue.json.

  In builds also selecting --native-period-irq-clock, the same observer copies
  the existing native entry clock pair after the selected IRQ exits. The typed
  manifest adds pcm_irq_entry_clock_version1 and the retired log adds one
  SERVICE_IRQ_ENTRY_CLOCK per existing queue record. The same BUILD/UART/table
  command verifies the owner and splits outer wall time around the native
  clock bracket. Missing, stale or nested evidence yields no split. A zero
  duration is used only for a qualified same-tick pair. There is no new TCXO
  call or PHY clock request. The suffix still includes several possible native
  operations and cannot identify one dispatch or prove worst-case latency.

2026-11-23 same-population source budget partition (read-only Python3)
  Requires the original campaign/frozen reader inputs and matching retained
  SDK/build evidence used by the normal periodic report; not a bare UART parser.
  python3 tools/ws63_audio/source_distribution_evidence.py CAMPAIGN --output NEW.json --budget-partition

  Replays the complete normal report and checks it equals the original JSON;
  requires two complete source/core STOP populations,exact owners/counts/sums.
  From 2026-12-16 budget_partition.version 2 preserves the exact whole-job
  sum and the combined flush_before_backend_plus_after_TX_return interval.
  Step 0 follows session refresh. The former TX_drain_to_flush_return sum
  included that refresh. Use due_to_TX_drain_return_bounds and
  TX_drain_return_to_Host_exit_bounds for population sums and means.
  Only the last STOP can use a validated matching SOURCE_FLUSH_SCOPE and
  sample prefix to tighten these complementary ranges. A missing profile
  leaves broad bounds. Invalid selected evidence fails the observation.
  TX drain includes refusals and proves neither publication nor retirement.
  No per-job deadline verdict or joined extrema are inferred from marginals.
  Bounded saved cost intersections also report IRQ/away set-overlap bounds;
  outside-recorded-IRQ-and-away includes hook/observer tails,not pure CPU.
  Residency version2 also bounds additional overlap by unsaved IRQ/task totals;
  recorded_intersection_exact means equality of those recorded-set bounds,
  never exact CPU time or proof that all physical IRQ work was bracketed.
  Unmeasured is UNKNOWN,not zero. No USB,flash,reset,halt or input mutation.
  Without this opt-in the original command/result schema remains unchanged.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_source_distribution_evidence test_irq_queue_evidence test_wake_budget_evidence
  See native-tx-copy.md under flush timing for replay of the three retained
  campaigns. Earlier version 1 results in source-host-job-budget.md and
  source-budget-partition-20261123-r1 retain their original field names.

Add --preclaim --replay-current to locate the first sampled crossing of an
original collection cutoff before the complete SDU receipt. Uses the
existing per-STOP core dispatch, TX receipt and local timer records. A
matched timer is an independent witness. Unmatched source records and
unassigned windows are reported explicitly. Needs the campaign directory,
its immutable build manifests and raw UART. NEW.json must be absent. The
command only reads saved evidence and writes the new report. It does not
flash or reset a device.

If a fault prevents the STOP owner record, the replay preserves the frozen
quality verdict and reports the preclaim join as unavailable. A null source
span means the normal STOP reader supplied no complete source span. The
fault-stream reader can still prove a partial source span independently.

Build with --pcm-preclaim-trace on the retained secure BODY MEDIA profile
with --pcm-source-owner and --pcm-core-dispatch. This diagnostic switch
adds five timestamps on up to four matching source jobs per stream. The
SDK records its linked boundary checks in source-preclaim-trace-link-audit.json.
The ordinary restart observer validates CYCLE_PRECLAIM after retirement.
Use the same --preclaim replay command to join complete rows to the original
receipt boundary. These build and offline analysis commands do not flash
or reset hardware.

Add --pcm-preclaim-irq to the same diagnostic build when --pcm-tx-irq-cost
is active. CYCLE_PRECLAIM_SCHED v3 uses one serialized kernel observer
through receipt, geometry and entry to the timing submission. The same
clock read ends the prefix and begins the existing TX-cost window when
handoff=1. Handoff=0 reports closure without a shared timestamp. Replay
--preclaim verifies the same-ticket receipt, both timestamps at the handoff
and the order relative to the clock observation. Historical v1 origin
windows and v2 at_receipt records remain readable. The IRQ and task times
can overlap. Build and replay use local files. The normal hardware campaign
tools perform any separately requested flash and reset.

For timed BODY with TX IRQ-cost enabled, the existing collector can begin
at complete SDU receipt. An active preclaim session keeps its existing
handoff, and an unavailable hook stays unmeasured. SERVICE_BODY_PREPARED
records the end of preparation for the retained samples only. Run
source_distribution_evidence.py CAMPAIGN --body-preparation --replay-current
--output NEW.json to join the stamp to the receipt, clock observation, cutoff
and the same ticket's IRQ and task brackets. It requires the raw UART and
frozen evidence, writes a new JSON report, and uses no board or reset.
If the frozen campaign reader stops at a board error before formal source
timing exists, the join emits that error for the board and exits 1. The
source span stays unknown. Use a separate identity-bound fault capture for
recoverable counters. Failure output still requires an unchanged observer
replay and never reports a successful timing join for that board.

Add --pcm-system-nmi to the explicit 30000 ms secure BODY NORMAL STOP
firmware pair. This adds three bounded progress witnesses and enables the
existing WS63 application NMI entry to capture raw, masked and enabled
registers before LiteOS dumps its task table. The fatal handler outputs the
snapshot through the existing crash UART and labels the fallback entry
separately. The SDK keepalive call and scheduler policy are unchanged.
The build records system-nmi-link-audit.json with the actual owner call sites.

  python3 tools/ws63_audio/system_nmi_evidence.py CAPTURE.uart.bin
  PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p test_system_nmi_evidence.py

Use the recorded UART reset boundary and firmware identity to choose the
input window. The tool reads that window only and prints JSON. An old crash
with no raw record exits 1. No NMI in the window is reported as not_observed.
The RTC fields use the 32-bit native tick domain. Neither a sampled Idle
kick return nor a reported interrupt source proves why progress stopped.
Decode and build do not access a board. The separate hardware campaign
performs the authorized application write, reset and readback.

For a running image built with the NMI and Host stage witnesses, read the
watchdog and progress independently of crash UART output:

  python3 tools/ws63_audio/watchdog_progress.py SERIAL BUILD_DIR NEW_ARTIFACTS_DIR

Before any deployment that needs online watchdog/CPUP evidence, run the
same command for both builds with --check-build and the final --samples,
--interval-ms and --cpup settings. This only reads the manifest and ELF,
validates the same observation batch, and leaves the device and output
directory untouched. For CPUP, pass only an ELF whose layout was audited.

This uses the local WS63 OpenOCD and llvm-nm. Confirm board ownership and
installed image readback before starting. The tool matches the ELF hash to
the build manifest and checks the local SRAM symbol sizes. It emits the
OpenOCD configuration, raw log and structured result. The J-Link operation
leaves the CPU running and performs no Flash programming, nRESET, watchdog
kick or clear. To observe a normal campaign, wait for both exclusive nRESET
processes to finish before opening the J-Links. The fixed 90-second watchdog
comparison used --samples 360 at the default 250 ms sleep. Read time adds
to that interval. AP1 transport errors are recorded as gaps and yield a
nonzero exit. The RAM and MMIO reads are sequential and share a local RTC
bracket. They cannot establish cross-board timing or exclude short stalls
between samples. The active debugger may affect the power or bus state.

Pass --parent-map-rx on a matching ELF to add the bounded T-side parent-map
journal. Run --check-build with the same option. This reads two SRAM sequence
words per watchdog sample and a slot's fixed 260 bytes only when its sequence
changes, with a sequence recheck. The result keeps original LLCP ingress,
LM action entry and accepted settled timeline evidence separate. A raw
point is not RF decoding or the controller's map installation readback.
Reboot boundaries, overwritten ordinals, missing samples and torn reads
are visible in the capture. The output is limited to diagnostic SRAM and
existing watchdog observation registers. This option never writes, resets,
halts or grants access to another fixture. The board must already run the
manifest-matched image and the capture directory must be new.

Pass --parent-rx-batches on a matching ELF to collect the native ACB RX
descriptor counters for each bound T parent. It reads two sequence words
and a 60-byte sample only for changed slots. Each report separates the
pinned firmware's clean, early-release, error-mask and unclassified
descriptors. A clean descriptor passed the native status check. It may
have zero content. Cumulative accounting can span short AP1 gaps within
one verified boot; it does not identify a missing frame or classify RF.
This option can accompany --parent-map-rx and --irq-totals on the same
read-only session. Use --check-build before deployment.

Pass --host-deadline with a --pcm-host-deadline-defer build to sample the
three Host-only timer counters every fourth watchdog sample. Local GDB
resolves the fields from the manifest-matched ELF with auto-loading and
debuginfod disabled. No device attachment is used for that check. The
read-only AP1 capture checks two adjacent reads, preserves gaps, and reports
counts per observed boot. The deferred counts refer to immediate event
writes, while any required exit/cancel wake uses the existing event. The
record does not measure CPU time, media latency or dropped frames.

Pass --cpup with an audited 30-second RX wake ELF to retain older completed
LiteOS history entries. Every fourth sample
reads two consecutive completed entries for Idle and task IDs 11 and 12,
with the CPUP table pointer and ring cursor checked before and after.
Verify IDs 11 and 12 from the same boot's relay/Host UART markers before
attributing CPU time. CPUP gaps appear separately in result.json. The
interval source is the LiteOS tick timer, and these builds account IRQ time
under the scheduled task. Treat percentages as accounted time, with the
base watchdog trace retained independently.

On the two audited retired-output-pacing ELFs, add --cpup --scheduler to
sample the selected kernel task, ready-priority bitmap, IRQ nesting and
Idle, relay and Host status and priority. Run --check-build with the same
options first. The tool checks the live task array, task limit and selected
TCB identity, brackets reads with repeated scheduler state and local RTC,
and keeps changed or inconsistent snapshots separate. The scheduler output
is sampled state. It provides neither an IRQ-time total nor a continuous
record of runnable tasks. The additional reads use the same read-only AP1
capture and perform no reset or application write.

Build the same 30-second secure BODY candidate with --pcm-runtime-irq-totals
and its existing --pcm-tx-irq-cost and --pcm-system-nmi options. This adds one
cumulative SRAM record enabled by the first valid Host work entry. The
existing LiteOS handler hooks reuse the per-ticket TCXO reads where present
and read once at each outer edge otherwise. GLE (47), timer1 (27) and other
outer handlers account for the total, including nested time only once.
Version 2 copies the live counters to the AP1 record once per 100 ms of
normal interrupt progress at most, with an RTC timestamp at publication.
The legacy version 1 live record remains readable. No new task, timer,
interrupt owner, output or watchdog policy is added.

Add --irq-totals to watchdog_progress.py and its --check-build preflight.
The reader brackets the record's sequence, checks modulo-32-bit accounting
and retains unavailable or torn samples. Compare deltas only within a single
boot. Use version 2 publication timestamps as interval boundaries and count
repeated reads of the same publication once. This measures the linked handler brackets, including any preemption
within them. It omits IRQ entry/exit outside those hooks and costs of the
observer itself. The SDK build, preflight and AP1 reader do not flash or
reset. The separate serial installation and campaign do so on the authorized
pair. Firmware, raw AP1/UART and manifests belong under artifacts/.

For the retained secure BODY profile above, add --pcm-source-timer to arm
the absolute source and the Host RX/sink deadlines independently on two
leases from the existing timer1 pool. The build needs the same local SDK
and emits source-timer-link-audit.json plus pcm_source_timer_version=1 in
manifest.json. Building does not access hardware. The normal campaign still
resets the pair. Its DEADLINE_SOURCE row is required, and the UART reader
reconciles both timer lanes with the existing deadline notifications.
The resource-only AP1 snapshot resolves both handles from the matching ELF
and checks they are distinct and unarmed. It halts and resumes the target,
without flashing or resetting it. Offline parser test: PYTHONPATH=tools/ws63_audio
python3 -m unittest test_pcm_session_evidence test_periodic_native_snapshot

Add --pcm-source-wake-once to --pcm-source-timer for timer profile version 3.
Current builds also prearm the next source before flush when the immediately
preceding prepared-TX decision matches the actual Host arm. The final ELF
audit verifies this task-owned path and the retained paired selector. The
source timer advances on the absolute grid when production misses an older
target. DEADLINE_SOURCE v3 adds cadence_arms, a subset of installed source arms.
Old v1/v2 capture records retain their original format and source/manifest identity.
An already-fired absolute source target keeps the existing task wake and
tick fallback, with one conditional reoffer when Host debt clears. The
observer requires DEADLINE_SOURCE version=2 with the skipped-rearm counter.
The original timer profile and the normal campaign command remain available.
Run the C regression with ctest --test-dir BUILD -R source_deadline_suppresses_fired_target.

生产任务就绪对照（2026-11-23，默认OFF）
  build_audio.py EXISTING_FLAGS --pcm-relay-ready-priority
  依赖：normal-stop/body-psk4m/relay-source/irq-queue；与response-priority互斥。
  只改现有producer25→10，Host11/原生BT不变。构建本身不烧写/复位。
  输出仍是标准ELF/签名应用/FWPKG/manifest及最终调用审计；冷日志实际getter
  由relay_source_evidence读取，service_timing_evidence强制与双端声明一致。
  control_campaign会复位并运行设备；烧录仍使用既有serial_flash并核对具体冻结配置。
  回归：PYTHONPATH=tools/ws63_audio python3 -m unittest test_response_priority_evidence
  实际C：ctest --test-dir BUILD -R 'test_relay_ready|test_response_priority|native_relay_source'
  详docs/ws63_audio/source-host-job-budget.md；尚未证明响应时间或实板改善。

独立首因解释（只读，不修改设备/旧报告）
  python3 tools/ws63_audio/host_failure_evidence.py SELECTED.uart.bin \
    --build EXACT_BUILD --parent PARENT_GENERATION --core-origin
  输入必须是已按campaign reset选中的唯一PCM/control boot；build显式
  pcm_core_fault_diag_version=1。输出JSON到stdout；需要保存时用新路径。
  根据原core setter/pending/FAULT判断RX_WATCHDOG、BACKEND_NOTICE或
  CONTROL_TIMEOUT_RESULT。无pending时FAULT opSTOP是通知回退，不是STOP请求。
  不与source-prefix-budget/peer模式混用，不改旧JSON/验收；缺证据失败/UNKNOWN。
  依赖Python3标准库和现有本地观察器；单板时刻不推导跨板时间或空口原因。

周期BODY phase形状直接检查（2026-11-23）
  同一wire schema逐字段验证/比较，替换数据热路径两次ESTABLISH序列化。
  不是跨帧验证缓存；原accepted56参数/安装检查及全部运行资源检查继续执行。
  构建无新增开关，build_audio对新SDK审计cutover_shape→direct matcher；旧审计
  linked_service_timing默认保持旧边，仅显式direct_shape=True选新边。
  ctest --test-dir BUILD -R 'iob_establish_direct_phase_schema|standard_BODY_cutover'
  输入为实际C/固定种子；测试不操作设备。日志和SDK/实板阶段分开，详
  docs/ws63_audio/source-host-job-budget.md。软件等价不证明板端时序收益。
Source release-to-producer diagnostic (2026-11-23):
  Relay+source-jobs+service-timing builds declare pcm_source_release_version1;
  with the existing TX_IRQ_COST collector they now declare version2 (below).
  Existing timer IRQ observations retain first firings for eight distinct local
  (generation,absolute due) keys. Repeated overdue arms do not replace the first.
  Eviction count and an evicted-due watermark prevent claiming an earlier fire
  was retained when it may have been lost. This is metadata, not a PCM queue.
  The first4 source attempts copy the matching note before generation and carry
  it through the existing relay job/cancel/Host path. No extra clock, timer arm,
  task, callback, credit or media policy; bounded IRQ scan/copy has real overhead.
  Cold SOURCE_RELEASE v1 output joins SOURCE_JOB_SAMPLE/RELAY_JOB_SAMPLE by full
  parent/stream/index/ticket/post. Other-generation/deadline, after-entry IRQ,
  absent, possibly evicted and saturated notes stay separate and have no claimed
  due-to-fire/fire-to-producer attribution. Old WAKE first16 prefix is unchanged.
  Offline: relay_source_evidence.release_observation(bytes,parent,stream,1) and
  release_linked(assembly,build); default version0 preserves old build behavior.
  For the optional release prefix the reader must reach the public copy along
  local branches. A return from an out-of-line block may jump to a lower PC.
  The reverse path and repeated sites fail the check. Direct calls are assumed
  to return. The audit has no device access and does not establish timing.
  Run: PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_source
  Actual C: source_release_actual_work_custody, relay_actual_endpoint_core_work_owner,
  prepared_TX_readonly_deadline_eligibility, internal_control_reason_actual_endpoint.
  Models use kernel/FSM/timer fixtures, not RTOS timing proof. Offline readers and
  builds do not access devices; existing flash/campaign tools burn/reset the
  authorized boards only after current-image resource retirement preflight.

Stopped-media TaskCB readback:
  python3 tools/ws63_audio/retired_task_owners.py ROUND_JSON PLAN_JSON NEW_OUTPUT
  Inputs are an existing301/305 round's exact frozen build/flash identities,
  quiet13-resource receipt and full-image/runtime-code readback. Requires the
  unthrottled retained relay and paired actual108B TaskCB ABI audit. Uses two
  fixed coherent halt/read/resume snapshots per board; no reset, flash, memory
  patch, firmware calls, polling-until-idle or media restart. Output readback.json
  and raw logs keep native/public media stopped, exact task entries/IDs/priorities,
  immutable identities and progress of empty work. pending/producing may be0/1
  only while endpointDONE/PARKED, coreDISCONNECTED, pools0/credit2 and all13 native
  resources0. Active media, no progress, wrong layout/owner/priority or missing
  evidence fail. This is not retrospective scheduling cause or PCM acceptance.
  For an explicitly declared idle/CANCEL build only, add --retired-idle. The
  default continues to reject idle builds. This mode retains every original
  image/resource/TaskCB/progress gate and additionally reads the actual idle
  token, invalid/saturated counters, deadline active/armed/fault: all six must
  be zero in both snapshots. It does not disable the firmware guard, write a
  token, retry until quiet or convert a prior failed round into a passing one.
  A same-boot supplemental report must remain separate from the original
  process exit/phase/safe flag; it cannot establish active-stream performance.
  Tests: PYTHONPATH=tools/ws63_audio python3 -m unittest test_retired_task_owners

Source dispatcher entry (SOURCE_RELEASE v2, 2026-11-23):
  Existing relay/source-release + TX_IRQ_COST builds automatically retain a
  64B source-release record, with SOURCE_DISPATCH emitted by the original cold
  task reporter. No new IRQ registration, timer adaptation, task or PCM queue.
  OsIntHandle's existing hook takes one extra TCXO sample only for IRQ27 outside
  an active cost window; an active window shares its original sample. This is
  a handler-dispatch boundary, not hardware assertion, early ISR entry or WCET.
  source_irq_binding(build) in audit_timer.py checks pinned ROM/main/priority
  bytes. release_observation(data,parent,stream,2) requires four owned records;
  dispatch_evidence_complete separately requires all four containing timer1
  dispatches. UNKNOWN metadata cannot substantiate a timing-cause claim.
  Dependencies: existing SDK ELF/ROM tools and Python stdlib; no new package.
  Offline tests: python3 -m unittest discover -s tools/ws63_audio -p test_relay_source.py
  and -p test_timer_audit.py; CTest source_dispatch_actual_hooks_work_custody.
  These commands never flash/reset/access a device. Normal SDK build is via
  build_audio.py; hardware remains a separately frozen, explicitly run campaign.

Final selection freshness (2026-11-23):
  service_timing_submit reuses its existing selected timestamp to reject a
  window that closed DURING selection, before calling any publisher. Native
  time/resource/security/copy checks remain. No new clock, queue, retry or
  payload; exact cutoff remains inclusive for this gate, not a send guarantee.
  New service-timing builds declare pcm_selection_freshness_version1 and emit
  SERVICE_SELECTION_FRESHNESS v1 at the original retired task report. Counters
  reconcile checked=accepted+publish_refused+late+invalid; saturation is explicit.
  service_timing_evidence.selection_freshness_observation(...,version=1) checks
  this ledger. sdu_receipt_observation preserves old output for old logs, and
  joins new same-ticket final timestamps when the new scope is present.
  Tests: CTest selection_freshness_before_publisher and
  service_sdu_collection_and_r1_task_delivery; Python unittest discovery
  test_service_sdu_receipt.py and test_service_timing_evidence.py. These are
  offline, standard-library/host-C tests, no flash/reset/device writes. SDK and
  hardware use existing build/campaign tools and a separately frozen config.
2026-11-23 source timer arm/dispatch diagnostic
  Existing relay+source-jobs+service-timing+IRQ-cost builds now declare
  pcm_source_arm_version=1. SOURCE_RELEASE v2 and SOURCE_DISPATCH v1 retain
  their original meanings. New SOURCE_ARM v1 joins the exact generation,
  timer token/due and source ticket/post, not a nearby timer or frame.
  Two TCXO reads bracket the original successful uapi_timer_start; relative
  wait, absolute target, token, callback, IRQ ownership and retry policy do
  not change. This adds observer cost; it is not a zero-cost measurement.
  The fixed first-fire cache and original first4 source records retain the
  start metadata. Output uses the existing retired task reporter only.
  release metadata is now88B; both9fec SDK ELFs independently verify source
  job248B at all three endpoint/report/work locations. No PCM queue/pool,
  timer/task or second scheduling path.
  Read-only Python3 entry: relay_source_evidence.arm_observation(
  uart_bytes,parent,stream,1). It requires complete old release/dispatch
  evidence and four same-token arm records. observation_pass validates
  encoding/identity; arm_evidence_complete separately requires usable pairs.
  Missing/invalid/other timer evidence stays UNKNOWN. Signed margins and
  requested relative-wait residuals are software observations, not hardware
  install time, physical IRQ latency, clock calibration or WCET guarantees.
  Default version0 keeps old logs free of new requirements; extra new tags
  in a version0 input reject. release_linked(...,irq_entry=True,arm=True)
  explicitly audits the new timer-start/observer edges; default arm=False
  preserves historical ELF audits. All APIs above only inspect inputs;
  build_audio constructs firmware and does not flash/reset boards.

2026-11-23 idle fallback/CANCEL observation composition
  Existing --pcm-idle-timeout may retain --native-cancel-source only with
  normal STOP, native event-source and source release2/arm1. The new manifest
  pcm_idle_cancel_observation_version1 is typed and paired, not a wire field.
  All other strict RX/prepared/source-slack and policy exclusions remain.
  CANCEL stays passive and the original native cancellation is unchanged;
  no event fault or resource gate is waived. Default0 historical behavior
  remains unchanged. Tests: test_idle_timeout/test_cancel_source plus existing
  test_native_idle_timeout/test_idle_pcm_endpoint/test_idle_platform C targets.
  These tests use kernel/timer/service fixtures, not hardware timing evidence.
  The fixed 2026-11-23 ABBA has now completed its four captured communications;
  the original CLI/owner-tool refusals and quality FAILs remain separate. The
  idle guard skipped0 in both role mappings: no benefit or promotion is proven.
  See docs/ws63_audio/source-host-job-budget.md and the sealed
  artifacts/ws63-audio/idle-resume-evidence-20261123-r1 evidence. Verify offline:
    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/idle-resume-evidence-20261123-r1/idle-resume-evidence-index.json
  This command never accesses devices. Do not rerun completed artifact hardware
  coordinators as verification; they flash/reset and intentionally require fresh
  destinations and the exact pre-reviewed fixed plan and retirement receipts.

RX FIFO wake consumption (--pcm-rx-wake-drain, default OFF):
  Requires retained relay/BODY, normal STOP and existing event/CANCEL observers;
  excludes idle/submit-drain and other lock/clock/continuation comparisons.
  Entry preserves RX reason16 until the actual global FIFO poll confirms used0
  and no borrowed callback under the same IRQ exclusion. It clears no other
  reason. A stale event with no reasons skips enqueue; bootstrap/TIMEOUT keep
  the original full kick. No PCM queue/credit/header/clock/priority change.
  Version 3 retains RX, retirement, submission and normal control reasons
  while the Host callback owns the slot. The normal exit signals remaining
  work. An already-published source preparation and deadline notifications
  still signal immediately, as does the explicit control handoff. The
  retired WORK_RX_DRAIN row separates deferred RX and non-RX EventWrite
  attempts and checks the subset against boot wake totals. An avoided write
  is not necessarily an avoided task release. The reader retains versions
  1 and 2 for archived pairs and requires matching pair manifests.
  Build adds only this option to the exact source-arm baseline argv; normal
  build_audio.py builds but never flashes/resets. Read-only evidence helpers:
  rx_wake_drain_evidence.policy/observation/linked; input manifest/UART/ELF,
  output bounded ledger and selected-call witnesses, no device writes.
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_rx_wake_drain
    cmake --build /tmp/ws63-normal-stop-clang --target test_rx_wake_drain
    ctest --test-dir /tmp/ws63-normal-stop-clang -R '^RX_wake_ack_actual_native_FIFO_and_work_lease$' --output-on-failure
  The existing CMake host build must enable AUDIO_SANITIZERS. Actual C uses
  kernel/ROM/EM fixtures; cleared/empty_wakes are boot notification counters,
  not SDU success or proven timing benefit. Hardware is a separately frozen
  campaign with ordinary authorized flash/reset tools and retirement receipts.

Overdue source wake with the retained PCM owner (--pcm-source-owner):
  Build manifests carry pcm_source_overdue_wake_version. The current v2 cold
  report counts deadline reasons retained for the existing Host release wake.
  The archived v1 report counts early task EventWrite calls separately from
  timer1 IRQs. Keep the distinction when comparing UART reports.
  Read-only replay uses source_owner_accounting.py with the frozen run
  directory and a new output JSON. That tool requires both completed roles.
  The build and offline reader do not flash or reset a board. The hardware
  configuration and reproduction commands are in source-host-job-budget.md.

Standard known-peer server (DEVICE_SERVER v1, discovery radio scope v3):
  build_audio.py NAME --control-node 2 --service-db --service-properties
    --service-config --service-channel --pcm-session --startup-policy ready-gate
    --device-discovery --peer-discovery --device-server
  Build only; no flashing/reset. Requires SDK/compiler and writable build output.
  Companion node1 uses --device-connect instead of --device-server.
  discovery_evidence.py UART --server-uart reads one supplied file, emits JSON;
  no device writes, reset/provenance, pairing, PCM or third-party pass inferred.
  For a designated public peer, append --device-server-peer 12HEX to the build,
  in SDK address-array order. Use --peer-address 12HEX with --server-uart to
  require that same address. Omitting the option retains the node1 fixture.
  The server still admits one exact public address and its original generation.
  control_campaign.py reuses actual reset/capture ownership and preserves aggregate
  checks; metadata records DEVICE_CONNECT/DEVICE_SERVER separately. Query-only
  source runtime is zero, UART observation duration is not PCM runtime.
  See docs/ws63_audio/device-discovery.md for fixed-peer and retirement limits.

Explicit query capture admission:
  control_campaign.py NAME --node1-build CLIENT --node2-build SERVER
    --client-serial 23121301 --seconds 40 --full-window --discovery-query-capture
  Requires the frozen DEVICE_CONNECT v2 / DEVICE_SERVER v1 non-media pair;
  DOES nRESET301/305 and capture UART, does not flash. Ordinary PCM admission
  remains strict. Compiled frame modules are not claimed installed by this scope.
  discovery_evidence.py CAPTURE_DIR --query-campaign is read-only and verifies
  build hashes/reset scope, both query logs and the actual selected advertisement.
  It never changes the old aggregate verdict or claims PCM/authentication/interop.

Known TM handoff counterexample (no hardware/device actions):
  cmake --build HOST_BUILD --target test_native_ssap
  ctest --test-dir HOST_BUILD -R '^native_ssap_known_tm_handoff_exhaustion$'
  Executes the real adapter with an original-TM-consumer fixture. Expects the
  known four-slot QUEUE_FULL and safe cleanup, NOT successful SSAP/PCM delivery.
  See device-discovery.md and R2 ssap-counters-01 for real failed board evidence.

Same-slot native TM -> indication handoff (current implementation):
  cmake --build HOST_BUILD --target test_native_ssap
  ctest --test-dir HOST_BUILD -R '^native_ssap_(abi_model|four_slot_tm_handoff|tm_handoff_edges)$'
  No device access. Current positive four-slot regression replaces the explicit
  known-failure entry above, which is retained only at513bb75c/archived evidence.
  Original TM consumer/allocator/FSM are still fixtures; production adapter is C.
  SDK emits ssap-handoff-link-audit.json and typed native_ssap_handoff_version1;
  query observer requires matching typed builds and same-generation retired
  TM_HANDOFF/PREBIND/TM counters. These prove local custody only, not media/RF.
  See docs/ws63_audio/ssap-prebind-owner.txt for exact lifetime/overlap contract.

Deferred known-peer server diagnostics (server observation v2):
  Same --device-server build entry; radio/control protocol unchanged. DISC
  values and parent snapshot are printed only after real parent/watch retirement.
  callback_us/handoff_us are occurrence times; report_us/deferred=1 identify a
  retrospective record, never an RF/source trigger. v1 logs retain original gates.
  Native handoff observation v2 adds indication_full/tm_full/core_full at the
  original failure branches; no queue/credit/window increase or new consumer.
  discovery_evidence --query-campaign requires matching typed build/record versions.
  Readers/tests do not access devices; build/flash/campaign effects as documented.

Independent source timer custody evidence

With cadence v3 and Host stages selected, retired UART reports include
SOURCE_IRQ_CUSTODY and nonempty SOURCE_IRQ_STAGE counts. From the repo root:

  PYTHONPATH=tools/ws63_audio python3 -c 'import json,sys; from pathlib import Path; from source_distribution_evidence import irq_custody; r=irq_custody(Path(sys.argv[1]).read_bytes(),json.loads(Path(sys.argv[2]).read_text())); print(json.dumps(r,indent=2)); raise SystemExit(not r["observation_pass"])' SELECTED_UART BUILD_MANIFEST

This offline command reads one boot's selected UART and the matching build
manifest. It prints JSON and exits nonzero on inconsistent or missing declared
evidence. It does not connect to, flash or reset a board. Stages are the last
checkpoint of the matching Host item. The output gives timer IRQ population
coverage without establishing CPU residence or frame-specific expiry causes.

PCM preparation while the Host item holds custody

Add --pcm-source-prepare to the retained --pcm-source-owner and
--pcm-source-wake-once build. It uses the same relay task and scratch, and
keeps the public copy on the existing serialized path. SOURCE_PREPARE in
retired UART reports counts offered calls, completed preparation and consumed
preparations for the boot. The build command emits the normal signed app and
manifest under artifacts/ws63-audio. Building does not flash or reset.

Formal callback and digital consumption accounting

  python3 tools/ws63_audio/source_owner_accounting.py ROUND_DIRECTORY NEW_REPORT.json [--round N]

Reads the declared rounds in matrix-plan.json, selected UART, original control
results and diagnostic review. --round N chooses a declared round. The receipt
must match its frozen row. Version 2 verifies public receive retirement
against END and both CYCLE_RX generations. JSON reports consumption,
cancellation after callback, and expiry after callback. The original quality
and diagnostic verdicts are carried in each round. The command reads files
and creates one report. It does not access devices, flash or reset boards.

2026-12-05 SLE-only startup task roster

  python3 tools/ws63_audio/boot_task_roster.py SERIAL BUILD RUNTIME_RESULT OUTPUT

  SERIAL is 23121301 or 23121305. BUILD is the exact verified candidate directory.
  RUNTIME_RESULT is the successful runtime_image.py receipt from the same retired
  boot. OUTPUT is a new directory under artifacts/. Requires the SDK RV32 GDB,
  the existing WS63 OpenOCD configuration and exclusive use of the board adapter.
  Reads the pinned TaskCB layout and bounded SRAM roster while the media resources
  are quiet, then resumes the CPU. Performs zero flash writes, resets or firmware
  calls. Writes ABI evidence, original OpenOCD logs, raw task data and summary.json.
  An SLE-only boot requires live BT service tasks and no live Wi-Fi, TCP/IP, or
  Radar workers in the snapshot. The result covers that observation point.
  For version 2, the control runner records the verified build's boot policy in
  campaign.json. The analyzer correlates READY, SSAP BOUND and LLCP_BOUND task
  IDs within the selected boot. Hardware validation additionally checks that
  the live TaskCB entry at that ID points to the linked schedule_loop. Legacy
  campaign replays keep their original task ID check.

2026-12-05 Physical PCM role contrast

  python3 tools/ws63_audio/pcm_role_contrast.py FORWARD_DIR REVERSE_DIR NEW_REPORT.json

  Python 3. Inputs are two terminal and sealed single-round directories with
  capture and matrix plans, installed-image readbacks, original PCM control
  results, and selected UART. The same signed applications exchange physical
  boards. The tool checks the observed role, negotiated profile excluding the
  session instant, source duration, and recorded control result before it
  joins rows by physical board and radio role. Receiver counts retain the
  tested peer's submission count. Adapter expiry and native queued expiry
  remain separate. Output is a new JSON file. It reads files and performs no
  device access, flash or reset.

Hi3372 对端发现的 WS63 广播固件
使用 configs/device-server-query.json 中已在两块 WS63 验证过的 f4cd0eae node2。
下列命令会用 nRESET 和独占串口烧写耦合板 23121309 的应用区 [0x230000,0x3b0000)。
依赖 pyserial、已配置的 OpenOCD、hisiflash 及该构建的原签名镜像与 FWPKG。新输出目录
保存固件与下载器哈希、设备映射、复位及串口烧写回执。烧写前核对现装应用和备份。
实际广播发布 0605/0606 和用途位图；此固件的接入策略仍限定已知对端，媒体源时长为零。

python3 tools/iso_probe/serial_flash.py 23121309 artifacts/ws63-audio/build-server-retired-output-node2-20261123-r1 NEW_OUTPUT --entry ws63-audio --peer-announcer --baud 230400 --flasher PATH_TO_HISIFLASH

Normal periodic BODY retirement output pacing
  Add --pcm-retired-output-pacing to an existing normal periodic BODY build.
  It requires PCM session plus periodic BODY and excludes the older cold
  control outlet. The usual build inputs and artifacts are unchanged. The
  manifest records pcm_retired_output_pacing_version and the deferred-report
  link audit checks the ordered quiet gates and the kernel delay call.
  During normal retirement AUDIOPCM RETIRED_OUTPUT_PACING reports per-parent
  line, delay and error counts. This is UART-side scheduler evidence. Review
  Idle, WDT raw status and reset history with watchdog_progress.py. Building
  and offline review do not access devices. The existing control campaign and
  documented serial installer retain their normal reset and flash behavior.

方格 Hi3372 G 与 23121309 T 的对端音频控制发现
  --query-peer-control 默认关闭，仅可叠加到下列已鉴权的空 ISO 安装查询。
  使用本机 WS63 SDK、RISC-V 工具链及 ~/.hs-fbb/venv。在仓库根目录执行，
  NEW_BUILD 需为 artifacts/ws63-audio/ 下尚未使用的子目录名。仅构建和
  离线检查，不访问设备、不烧录、不复位。该配置不发 START，不运行 PCM 源。

  python3 tools/ws63_audio/build_audio.py NEW_BUILD \
    --control-node 2 --service-db --service-properties --service-config --service-channel \
    --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
    --device-discovery --peer-discovery --device-server --device-server-peer eeef339b8d5c \
    --device-server-address 026300000309 --query-responder --query-responder-passive-mtu \
    --query-source-config --query-peer-source --query-native-parent --query-native-auth \
    --query-native-open --pcm-secure --query-vendor-context --query-vendor-install --query-peer-control

  manifest.json 的 query_peer_control 字段标记选用此路径。query-responder-link-audit.json
  核对最终 ELF 中从对端音源查询到控制目录解析、从控制任务到远端音源绑定、
  从该绑定到 SSAP 事件注册的调用。链路关联、对端响应和 PCM 交付仍需实板核实。
  本地主机测试可运行 PYTHONPATH=tools/ws63_audio python3 -m unittest test_device_server_evidence。
  启用反向控制还要求同一 0605 范围中可读的 1016。PEER_SOURCE_REQUEST
  的阶段顺序为 1、2、5、6、3，新增 5 是 0605 属性发现，6 是音宿 AP 读。
  PEER_SINK_VERIFIED 必须与 PEER_CONTROL_BOUND 及 PEER_SOURCE_VERIFIED
  同代。仅本次方格对照接受未配置的组 2、AP2。不能将该记录当作 START 完成。

  需要验证媒体时，在上面的原命令末尾追加 --query-media 并使用新的构建目录名。
  仅允许方格 G 和 23121309 T 这一对。保留父链鉴权及加密安装检查，沿用
  320 B/10 ms、原生对齐发送、既有播放和供给策略。不开启 BODY、改参、
  重启或恢复实验，不另传 --pcm-duration-ms。端点编译默认时长为 3000 ms，
  T 端由 G 请求 STOP，原有额外 7000 ms 为等待保护。两端实际运行时长及帧数
  需分别从运行记录核对。此命令仍只构建，不操作设备。

  manifest.json 中 query_media 和 query_media_link_audit 标记本次专用构建。
  query-responder-link-audit.json 增查音宿核验、父链准备、Host 和端点绑定、
  任务轮询及提交路径。secure-pcm-link-audit.json 核对共享后端安全检查及原生
  安装。普通双 WS63 协调器的 pcm_session_audit 保持
  关闭。静态调用检查不能证明 START、加密收发、正式交付、数字消费或清退。

方格 G／23121309 T 的 E310 同缓冲双路入口（passive_rx2.py）
-------------------------------------------------------------

单路和旧 --prearmed-train 沿用原配置。新 profiles 互斥，不能把旧 301/309
轮次当成方格窗口。依赖 Python 3、NumPy、SSH、已确认独占的 OEM 2R2T 接收机、
iio_info、iio_readdev、sha256sum。只读参考工具须匹配 REFERENCE_SHA256。
调用者提供此次实际 BOOT_ID、已核实的连接参数和全新 OUT，不在项目内保存私钥。
从仓库根运行。首先只读检查，失败时不得切镜像、改增益或用旧 inventory 补证。

  python3 tools/ws63_audio/passive_rx2.py --dual-inventory \
    --plan tools/ws63_audio/configs/hi3372-dual-iq.json --reference-tool "$REF" \
    --host "$HOST" --identity "$IDENTITY" --known-hosts "$KNOWN_HOSTS" \
    --boot-id "$BOOT_ID" --output "$OUT"

下一轮另行冻结后才用 --dual-window 替换 --dual-inventory，并换空输出路径。
每次只申请一个共享缓冲的有界采集，不能同时使用 --samples、--label 或列车。
也可在正常控制观察器中使用 Receiver(...,dual=True).prepare(plan['iq'])、
capture('transition',DUAL_SAMPLES)，最终必须在 finally 中 restore()。
工具不操作音频板或射频接线，不烧录、不切镜像、不发 AT，不控制 OPEN/START。
窗口模式修改并回读接收参数、停发 TX LO、按同一启动和空闲状态恢复原配置及
扫描使能与缓冲长度。RX1 保留 slow_attack，保存的增益仅代表读取时刻。
RX2 保留手动 0 dB 和原 2441 MHz、16 MS/s、10 MHz 接收方案。两路要求
B_BALANCED，验证四个扫描序位、符号扩展和实际 ADC 速率，拒绝未知布局或降采样。

一次 iio_readdev 采集四个扫描分量共 33554432 组，标称 2.097152 s。
需要接收机 /tmp 为 tmpfs、可用至少 320 MiB、MemAvailable 至少 384 MiB，
本机输出卷可用至少 576 MiB。一次采完再下载，输出 transition.iq16（256 MiB）
和按实际索引拆分的 transition.rx1.iq16、transition.rx2.iq16（各 128 MiB）。
每路 I,Q 小端 int16、原始 12 位有符号，未缩放。receiver.json 保存读回、哈希、
削顶字数、单调时钟和接收机 uptime 调用边界。保留 SSH 日志与缺证说明。
DUAL_HOST_LAUNCH 为主机请求。无样本序号时丢样和实际源重叠均未证实。
独立离线复核可调用 split_dual(新路径下的原始交织文件, 记录的 columns,
33554432, 16000000)。输出文件必须不存在。不得将两路的时间或相似信号当作包身份。
仅运行主机测试，无设备操作：
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_passive_rx2 test_coupler_rf
双路模式还要求远端 sh、支持 0.02 秒参数的 sleep 和可读的 /proc/uptime。
接收机首次观察到临时文件非空后读取 DMA 与四个扫描使能，全部为 1 才认可该记录。
first_output_delay_s 包含进程启动、缓冲填充和轮询等待，未校准成采样时延。
即使没有有效记录也等待原读取进程退出，禁止追加窗口或据此推断对端没有发射。

方格 FAULT G／309 PARKED T 上电后的单次过渡采样
  python3 -B tools/ws63_audio/passive_transition.py "$TRIAL" --identity "$IDENTITY"
  PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_passive_transition test_passive_rx2 test_coupler_rf

复用上一节工具与依赖。TRIAL 是 artifacts/ws63-audio 下已冻结 plan.json 的新目录。
要求与 powered 预检相同的启动、公钥、设备、ADC 和初始配置，已有合法 SSH 身份。
独立进程先准备接收机，见 passive-transition/armed.json 后启动两板观察器，
observe_309.py 增加 --label-status-parent-window。接收机准备失败不重试、不阻止板测。
触发仅依据本轮已落盘的广播与父连接上线标记，连接后 450 ms 发起采集请求，
超过 150 ms 迟差、连接已断或超过 45 s 则放弃。不得用退休日志触发。
工具改动并恢复接收机配置，不发射、不操作两板。等待原进程完成和恢复再检查
receiver.json、trigger.json、result.json 及分路文件。若 SSH 未接通，检查 ssh.jsonl，
此时未修改接收机。该进程与端点验收分开，采集成功也不证明源时段覆盖、无丢样或同包。

TX_WIRE 复用已退场的 HANDOFF G 和 TX_PD T。以新窗口冻结的 plan.json 为输入，
双路接收机必须在两板启动前就绪。--inventory-only 只读检查启动、内核、占用、
容量和扫描布局，写 passive-inventory/，不调谐或采样。默认使用上面的公钥入口。
已获授权的仪器操作员可改用 --operator-login，由本机 OpenSSH 直接认证一次，
保持物理串口核实的主机公钥，关闭转发。此工具不接收或记录口令，不修改登录配置。

  python3 -B tools/ws63_audio/passive_transition.py "$TRIAL" --operator-login --inventory-only
  python3 -B tools/ws63_audio/passive_transition.py "$TRIAL" --operator-login

第二条仅在执行该轮时用一次。任一端观察器启动前均检查独占文件锁、计划摘要、
设备、启动标识及 40 秒内的 armed.json。未就绪不启动两板。采集中断的结果保留，
不能用第二次采样覆盖。端点固件回放的 rf_samples=0 与本工具独立计数。

coupler_ft1.py 只读分析已封存的方格 HANDOFF G 和 309 TX_PD T 单次双路 ADC。
依赖 Python 3.11+、NumPy、SciPy、现有 hi3372_peer 回放及配套 ELF、原始证据。
不登录仪器，不开串口，不烧录、复位或解密。输入为包含 plan、双路 IQ、
原始 UART、AP0 回显与控制记录的同一 TX_WIRE 修正目录，输出为 stdout JSON。
缺少证据或身份不符时拒绝分析。进程成功只表示完成分析。历史协议 FAIL 不变。

  export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
  t=artifacts/ws63-audio/hi3372-tx-wire-gated-window-20261213
  python3 -B -m unittest test_coupler_ft1
  OPENBLAS_NUM_THREADS=1 python3 -B tools/ws63_audio/coupler_ft1.py "$t" | cmp - "$t/ft1-review.json"

只在固定的 6 个中心频点，以本次安装的 FT1 同步字做相关。程序先选相位，
再检验 §6.4.1.4 A3 和 64 个事件加扰初值，不按业务字节、长度或 CRC 选同步。
只合并同扫描、同信道、同有效头和同数据摘要的双路 CRC24 有效记录。不同信道图
模型和角色分配用同一 ADC 上的相对时差检验。无解或多解保留全部结果。
事件候选不能代替具体 PD、MIC、正式回调、校准时钟或实际接收窗证据。

可选 --edge-review 仅读同一窗口的封存 IQ、ft1-review.json 和 SHA256SUMS。
在 ±7 MHz 数字频率另外跑一次完全相同的同步和 CRC。2434/2448 是数字中心，
不能排除 16 MHz 的整数倍折叠或通带衰减。仅当原数据解、合并数据解和合并控制
解一致时才列出条件事件。coverage 中装载和归还分别按候选信道统计，不能验证
某个 TXPD 已经发射。补充结果写在另一个目录，禁止覆盖原 ft1-review.json。

  OPENBLAS_NUM_THREADS=1 python3 -B tools/ws63_audio/coupler_ft1.py "$t" --edge-review

可选 --rx2-envelope 与 --edge-review 分开执行。以封存主结果中通过数据 CRC 的
G 点拟合 ADC 网格，按 50 µs 列出同一 RX2 宽带记录的交流幅度。仅对主结果内
两路一致的 T 包检查 1 µs 功率边沿。输出是 ADC 计数，不能补判未收到的包、
更改方向、归属 TXPD、断定静默或判断方格开窗。仍为纯离线操作。

  OPENBLAS_NUM_THREADS=1 python3 -B tools/ws63_audio/coupler_ft1.py "$t" --rx2-envelope

--slot-review 复用 TX_WIRE 原始 IQ、主结果与带边 alias.json。固定全部起点和
方向候选，用前导及同步字训练三符号模型，另列每个视图的两种判决、A3 后的分歧
位号和 100 µs 幅度分段。末段可短于 100 µs。首位按 A3 的 bit 0 编号。
不择优合并 CRC，不重估接收时刻。不连接设备、改板、读取会话密钥或写原结果。
输入 SHA 与安装证据均受检。仅用于这次已结束的窗口。

  e=artifacts/ws63-audio/hi3372-b2-map-candidate-20261213/edge/alias.json
  OPENBLAS_NUM_THREADS=1 python3 -B tools/ws63_audio/coupler_ft1.py "$t" --slot-review "$e"

--tx-coverage 仅离线读上述 TX_WIRE 窗口及 TX_PD 构建，使用相同的 Python、
NumPy、SciPy 和原始双通道 IQ。核对 309 ELF 与源码清单、签名和整区读回、
装载计数、首四笔 TXPD 和最长驻留收据。输出 JSON，列出按事件模型推算的
频点覆盖和 RX2 时隙分段幅度。缺失原始记录、计数不连续或非唯一主扫描
T 参考时报错。不连接设备，不为未观察到的包分配 TXPD 或判决发射与否。

  b=artifacts/ws63-audio/build-fangge-media-309-tx-pd-20261213
  OPENBLAS_NUM_THREADS=1 python3 -B tools/ws63_audio/coupler_ft1.py "$t" --tx-coverage "$b"

2026-12-13  Host 业务评审候选目录
  build_audio.py 按 WS63_AUDIO_QUERY_VENDOR_CONTEXT 声明 radio_review_catalog_version。
  历史版本 1 只接受 [1] 或 [1,2]。版本 2 接受 [1,3] 或 [1,2,3]。1 为
  GFSK 1 MHz，2 为既定 PSK 4 MHz，3 为方格 GFSK 2 MHz。ID 不是数组位置。
  control_campaign.py 沿用构建版本。离线 business_review_evidence.py 的
  --phy / --map 入口沿用原输入输出，逐方向核对 frame、bw、pilot、crc_type。
  缺少已用 PHY 的旧目录返回缺证。source_setup 只报告条件预算，不能代替实发。
  仅回放，无设备操作，使用仓库根目录和 Python 3。
    PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_business_review_evidence
  对应 C 验证为 CTest host_owned_radio_review_vendor，运行不需要板卡。

周期接收等待的可选离线拆分
  Python 3 的 service_timing_evidence.periodic_body_rx_wait_observation
  输入同一启动段 UART、构建信息、父连接、流代次、原生代次和角色。
  输出逐样本时间区间与 Host 前次退出、当次进入的关系。边界相交、
  跨代或缺证时保留不确定性，不能认定该帧触发了对应任务。
  在仓库根运行 python3 -B -m unittest discover -s tools/ws63_audio -p test_service_timing_evidence.py
  两轮 301/305 证据重放命令见 docs/ws63_audio/native-tx-copy.md。
  仅解析和单测，不写板、不复位、不修改旧报告或交付判据。

周期接收的通知与取出
  service_timing_evidence.periodic_body_rx_wake_observation 使用与上项相同的六个输入。
  仅核对周期 BODY 迟准入留存槽的通知分支、预占与实际宿主投递，缺行或身份冲突
  时 observation_pass 为假。共享事件和合并计数不能证明某帧触发了一次唤醒。
  使用上述 Python 命令和 CTest periodic_rx_wake_receipt_binds_owner_and_publication。
  两者均为离线测试，独立记录见 docs/ws63_audio/native-tx-copy.md。
  启用 --pcm-host-wall 的新构建在签名应用中带 R1_RX_GAP version=2 和
  R1_IRQ_PART version=1。保留 GAP v1 读取，两板版本必须相同。control_campaign.py
  检查两份构建清单及镜像。上次退出 x 和本次预约 r 在原任务锁内读取，
  47、27、o 分别是 IRQ47、IRQ27 和其余最外层中断的累计微秒，n 为完成数。
  间隔内的嵌套时间计入外层。冷输出按槽、父、流和两个发布令牌绑定。
  periodic_body_rx_wake_observation 在每条保留的通知记录下返回 interpost，
  含上次退出至预约的累计中断差、入队后所占范围或无法定界的原因。
  GAP v2 的 bounds.outer 给出三类各自的区间。各区间端点不可直接相加。
  completed_mod32 仅表示计数的无符号差，不能据此给包或单次中断分摊用时。
  离线验证用 CTest periodic_rx_interpost_irq_custody 和同目录 Python 单测。
  无须启动会复位设备的 control_campaign.py。历史记录不增加该字段。
  离线传入 periodic_body_rx_wake_observation(..., irq_windows=True) 另查 GAP v2。
  irq_windows.rows 仅关联同流、同 token 的 STREAM 设置与触发，null 表示缺证。
  matched_posts 要求同一父、流、RX epoch、发布令牌与 post 的预约和退出。
  将两端内的 FIFO 等待取并集，再计算外层中断边际区间。计数只在排除额外整圈
  回绕时给出单次峰值下界。见 native-tx-copy.md。原判据、原报告和设备不变。
  仓库根下运行 PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_service_timing_evidence.InterPostIrq
  新的 --pcm-host-wall 构建还声明 pcm_rx_entry_irq_version=1。沿用 GAP v2 和
  R1_IRQ_PART，要求签名镜像与两端清单一致。两代模式下在 timing.retained_entry_irq
  查看每条保留的准入拒绝。若标记缺失、计数矛盾或归属错误，观测失败。
  当前预约用 reserve 到当前 Host 入口，上一活动持有者用入口到上一 Host 退出。
  window.marginal_us 给出发布尾至该边界各外层编号的独立时长范围。嵌套归外层。
  零条、无持有者、跨代和进入当前 Host 后才发布均未证明目标等待段的实际归因。
  未完整观察的准入拒绝查 omitted。旧固件不推算入口，无设备操作或额外验收。

2026-12-14  WS63 双端 GFSK 2 MHz 加密对照（诊断）
在仓库根目录使用与现有 build_audio.py 相同的工具链。先运行
python3 -B tools/ws63_audio/test_gfsk2m_build.py
在普通或 1440 池的 CMake 主机目录执行 ctest -R secure_pcm_gfsk2m_diag_model。
SDK 两次构建必须串行，将 n 设为 1 或 2，输出目录必须不存在。

~/.hs-fbb/venv/bin/python3 tools/ws63_audio/build_audio.py build-gfsk2m-control-node${n}-20261214 \
  --control-node "$n" --service-db --service-properties --service-config --service-channel \
  --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
  --pcm-duration-ms 1000 --pcm-secure --parent-fresh-pair --pcm-layout-capture \
  --pcm-tx-envelope --pcm-rx-envelope --pcm-gfsk2m

只构建及审计，自有输出在 artifacts/ws63-audio/，不刷机或复位。固件若实装启动，
会经现有 SDK 更新指定夹具对端的配对记录，恢复应用区不还原绑定。固定 1 秒源，
仅用两块 WS63 的标准 ESTABLISH 控制路径。媒体仍为不加软件 BODY 的 320 B，
实测时须分别核对 56 B 提案、真实 PHY 和保护、首事件父图及每次变化、退场后
PCM_GFSK2M_MAP 和 PCM_GFSK2M_CRC。缺失不能判通过。禁止混用原厂 B2、
运行期变参、非对齐、错误密钥、PSK4M 和标准 BODY 候选。不发布为产品能力。

2 MHz 实验采集与离线复核
现有 control_campaign.py 新增 --gfsk2m-capture，要求 --full-window、
两个已回读的匹配构建和指定的 301/305 实验对。会独占串口、各复位一次，
不执行烧写。禁止混用其他采集开关或故障注入。首次窗口与次数以
docs/ws63_audio/hi3372-interop.md 的冻结记录为准，不能自动重试。
已有 periodic_native_snapshot.capture_pair_resources 仅在该配置显式传入
body_restart=False, gfsk2m=True 时核对两张镜像的标记与角色，沿用已退休
现场的限时停核、只读和恢复，读取 13 个公共资源字段。不得在活动媒体中调用。
原 BODY、重启、故障统计与耦合器选项不适用。退场快照不能证明启动前完整回读。

离线只读命令（不启动会话或操作设备，Python 3，在根目录执行）
python3 -B tools/ws63_audio/gfsk2m_evidence.py artifacts/ws63-audio/<已结束的本轮目录>
读取原判据、campaign.json、两端 UART、构建清单和签名镜像。输出 JSON 到 stdout。
按原始身份检查 2 MHz 计划、父图、实际安装、收发记录、正式回调及归还，
仅 strict_pass 为真才退出 0。observation_pass 是更窄的本地诊断项，
不抵消原始控制失败、帧差或 UNCONFIRMED。pd22_minus_slot 为本端相对已选
方向槽起点的 16 位余数，没有确定的跨芯片硬件语义。

  另可加入 --receive-phase，用同一归档的 RX_IDENTITY_TIME、RX_TASK_*、
  RX_PHASE_ROW 和 map 启动行复算有符号相位。Python 3.10+，纯离线。
  receive_phase.replayed 只检查记录完整、时标及算术一致。保留负相位、
  原始 origin 判定及 strict_pass。完整执行但原判据失败时仍退出 1。
  原始描述符细计数为倒计时，身份记录已经转换。输出分开列出前四个有载
  身份与稀疏描述符。两者没有逐帧对应关系。仅支持两块 WS63 的上述窗口。

2026-12-16  双 WS63 的 AC1 套件对照
沿用上面的两个 1 秒 GFSK2M 构建，各换新目录名并追加 --pcm-gfsk2m-ac1。
两份清单均须有 pcm_gfsk2m_ac1_version=1 和 gfsk2m-ac1-link-audit.json。
只有节点 2 在原厂查询、指定测试对端清除及队列静止后、广播前设置一次。
节点 1 仍按原生交集优选。混配、错角色、缺少完整保护、旧密钥回连均不接受。
构建不接触设备。control_campaign.py 必须同时显式指定 --gfsk2m-capture
--gfsk2m-ac1 --full-window，独占两板并复位，固件会更新两端夹具绑定。
离线分析命令不变。suite 分离 CM 回执、原生 setter 行和任务期选位。
envelopes.first_selection 分开记录 TX 与 RX 的脱敏控制位，缺包不补值。
原始门槛不变。此分支没有 E310 或单包 MIC 验算，也不验证标准封装。
主机用例可从根目录用 PYTHONPATH=tools/ws63_audio python3 -B -m unittest
test_gfsk2m_build test_gfsk2m_evidence test_periodic_native_snapshot 运行。

同一离线命令加 --first-native 可额外检查双 WS63 直交付模式的首帧。
输入仍为同次结束后的记录，仅重读本地制品，不接触设备，不写 UART。
first_native.directions 以发送节点 1 或 2 为键，给出两端脱敏描述符字段、
本地组基准、有效 320 B 与方向斜坡的全字节比较、回调序号和 CRC32。
不将尾部作为 MIC，不建立空口包身份。matched 不证明其余帧、相位或消费合格。
缺任一证据时该选项退出非零，原 strict_pass 为假时始终退出非零。

AC1 单次 STOP 观测对照
  仅给上面的节点 2 构建追加 --pcm-gfsk2m-stop-journal。节点 1 仍用原 AC1
  镜像。相同 control_campaign.py 命令另加 --gfsk2m-stop-journal，限 G301
  和 T305，两板复位和重新配对。不要用于方格或 309。构建及离线分析不操作设备。
  STOP 两条 SSAP 报文在原调用位置各复制一次，父连接退出、定时器静止后输出。
  日志的原先后和 legacy_pcm_checks 保留。只有封存的请求、回复、代次、事务、
  控制时钟和前后生命周期均吻合，stop_journal 才给出实际服务顺序。用原
  gfsk2m_evidence.py 读取，另查 tail 和原始 control-result.json。记录完整
  不代表排空成功。运行 test_control_journal_evidence、test_stop_tail_evidence
  及上述 GFSK2M 测试可复核边界。

309 RXPD transition, isolated FangGe G media
  Use build_audio.py --vendor-rxpd-window only with the pinned
  --vendor-tx-retire --query-media follower and its protected prerequisites.
  SDK build outputs are new application artifacts. No reset or programming.
  All three legacy modes omit the RX_EDGE block. In the new mode the retired
  RX_EDGE_SCOPE and up to 11 RX_EDGE_ROW records follow RX_EVENT_BLOCK.
  Order by descriptor n, validate the binding/cookie, DONE and extent first.
  Control and length words on errors can be stale. These are observations,
  never application deliveries. Run CTest query_media_rx_descriptor_transition
  on the host without devices. Deployment and the paired proof are separate.

Protected suite diagnostic on 309 T
  Append --vendor-ac1 only to the protected --vendor-rxpd-window query
  profile above. Same build_audio.py inputs, SDK and output bundle. Build only,
  no flash, reset or capture. The one-boot T policy comparison keeps both
  encryption and integrity enabled. It restricts the diagnostic capability
  subset before discovery and checks actual AC1/HA1 before media. It is not
  a product profile. Require the independent G indication too. See
  docs/ws63_audio/hi3372-interop.md and test_native_ac1/test_parent_auth_ac1.

CDC1 限一组方格 G 和 309 T，运行脚本只在同一已冻结窗口使用。
passive_transition.py TRIAL --operator-login --inventory-only 只读 E310。
正式窗口去掉 --inventory-only，临时改变接收频率、带宽及增益并恢复，
收双通道 IQ，不发射、不操作串口或复位板。需要原设备、固定启动、已核对的
SSH 主机身份、IIO 和同一授权的正常登录。TRIAL/passive-transition 保存原始
交织 IQ、两路拆分、回执和恢复结果。离线 python3 -B tools/ws63_audio/coupler_ft1_cdc.py
TRIAL --workers 4 依赖 NumPy/SciPy、同轮已封存应用回读、UART、IQ 与控制记录，
不访问设备。输出条件解码、独立 CRC 与缺证字段。未封存时拒绝执行。

CDC1 离线复核（只读，Python 3.11+、NumPy、SciPy，仓库根目录）
  PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B tools/ws63_audio/coupler_ft1_cdc.py artifacts/ws63-audio/hi3372-ccm-dual-window-20261216 --packet-evidence --diagnose-agc --workers 4
只读已封存的双路 IQ、回执、安装和 UART，标准输出为 JSON。默认仍要求前后
快照完全相等。--diagnose-agc 另查原接收器恢复条件、主动采集期两路增益、
扫描掩码和缓冲长度，保留自动增益瞬时读数及原相等判据。--packet-evidence
增加逐路触顶计数、直接和混叠候选及依次留出检验。无配准时保留空集。
不访问设备，不导出安全材料，不把模型归属或 CRC 当作 MIC。
CDC1 两路固定时相交叉核对，使用上条输出 air.json。
  a=artifacts/ws63-audio
  PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B tools/ws63_audio/coupler_ft1_interval.py "$a/hi3372-ccm-dual-window-20261216" "$a/hi3372-ccm-dual-result-20261216/air.json" --diagnose-agc
输入只读，依赖同上，JSON 输出两极的条件事件、留出和混叠候选。完整硬判符号
只在主机内存中比较。原始结果、方向与内容判据保持独立。不访问设备。

CDC1 允许丢样的时隙复核。在仓库根目录使用上述依赖、固定的 air.json 和原始 IQ。
  a=artifacts/ws63-audio
  PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B tools/ws63_audio/coupler_ft1_gaps.py "$a/hi3372-ccm-dual-window-20261216" "$a/hi3372-ccm-dual-result-20261216/air.json" --diagnose-agc
只读离线 JSON 到标准输出，不访问设备。求每对观测允许非负空洞时的所有候选，
独立检查两路控制头，最后列出前导与同步区频偏。未证明实际丢样量或物理发送方向。
无归档时用 PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_coupler_ft1_gaps
执行合成测试。包含旧 PHY 评审的全套回归还要按前文提供冻结的 nearlink_sdr 路径。

2026-12-16  原生业务上限复算
  build_audio.py 和 control_campaign.py 在服务通道构建和两侧清单中保留
  radio_native_review_version。v1 用于不带周期 BODY 所有者的评审，v2 用于
  新周期 BODY 构建。v2 只对本地 TX 比较软件封装后、MIC 前的实际输入长度。
  两端版本必须一致。旧 v1 记录按当时仅比较业务长度的判据回放。
  business_review_evidence.py 对实测 wire
  复核事件数下界、FT、业务周期及完整 PDU 预算。无此字段的旧记录沿用旧模型。
  周期 BODY v2 的短业务候选要同时检查实际片长与协商上限。若上限加 MIC
  和相应方向间隔无法装进候选时隙，reasons 必须保留 NATIVE 位。旧封存
  结果按原工具重放，当前工具会拒绝漏报，不会改变原记录和主拒绝原因。
  评审在安装之后，不能据此判定已执行切换。离线测试不接触设备。
    PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_business_review_evidence test_pcm_profile
  v5 MCS10 另核本地两份 TX 额度、BODY 容量、提交截止及失败位置。
  test_business_review_evidence.DueRadioReplay 需要 artifacts/ws63-audio/ 中
  control-relay-due-g305-20261217-r1 及对应两套清单。无原始目录则跳过。
  只读回放不连接设备、不启动更新。结果和重现见 docs/ws63_audio/host-business-review.md。
  输入、输出和单声道容量对照见 docs/ws63_audio/cross-group-resource-budget.md。

CDC1 带边补充复核（单次旧采样，离线）
仓库根目录，Python 3.11+、NumPy、SciPy、已封存双路 IQ、两端观测和上文 air.json。
命令均只读，不连接或操作板子和 E310。标准输出是 JSON，不导出密钥、帧正文或标签。
  a=artifacts/ws63-audio
  t="$a/hi3372-ccm-dual-window-20261216"
  air="$a/hi3372-ccm-dual-result-20261216/air.json"
  ref=../../opensparklink/sparklink-hw/tb/phy/ft1_reference.py
  export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
  python3 -B tools/ws63_audio/coupler_ft1_edges.py "$t" "$air" --diagnose-agc --workers 2
  python3 -B tools/ws63_audio/coupler_ft1_edges.py "$t" "$air" --diagnose-agc --workers 3 --cross-reference "$ref"
  python3 -B -m unittest test_coupler_ft1_edges
第一条复用原六个数字频点的固定观察，另查 ±7 MHz。逐项列直接和折叠匹配、
允许丢扫描的备选、留一预测、本地 PD 持有区间与有效任务快照。第二条使用
摘要固定的本机标准模型独立复算相同位置的白化和多项式余数。双路分区相等
只比较两个接收视图。两项都不执行独立 MIC 验算，不修改原方向或交付判据。

同一 CDC1 窗口的互相复查（仅离线）
沿用上一节的 Python、NumPy、SciPy、t、air 和 PYTHONPATH。无需连接设备。
  python3 -B tools/ws63_audio/coupler_ft1_edges.py "$t" "$air" --diagnose-agc --workers 3 --cross-channel
  python3 -B -m unittest test_coupler_ft1_edges.ExactAdc
--cross-channel 与 --cross-reference 分开调用。每个原始起点、数字频点都在
两个 ADC 各自复核同步、频偏、控制头和 CRC。标准输出为 JSON，不打印帧数据、
标签或敏感材料。original 表示该通道在原表有此扫描读点。installed_324
要求非空 324 B 并通过已安装初值的 CRC。只有双路同时满足才比较控制头、
前 320 B 和末 4 B。任一通道不满足时比较值为 null。paired_positions
按原位置去重，两种起点都保留。额外检查不能追加到原 CRC 计数。

similarity 仅描述同一数字频点两路 IQ 同段和错段的归一化相关性，不选择
发送方。全常数分块记 null。未确认 ADC 连续性、唯一描述符或 MIC。
固定输入和独立复算见 docs/ws63_audio/coupler-rf-evidence.md 末节。

CDC1 数据 CRC 失败的两条独立时隙预测
-----------------------------------
沿用同一 $t、$air、Python、NumPy、SciPy 和上文 PYTHONPATH。只读原始
双路 IQ 和已封存的本机材料，不接触设备或调用密码服务。
  python3 -B tools/ws63_audio/coupler_ft1_edges.py "$t" "$air" --diagnose-agc --workers 2 --rejected-data
与 --cross-reference 和 --cross-channel 分开运行。此入口仅处理 CDC1 的
RX1、A3 长度 324、TX 序号 0、控制通过而数据 CRC 失败的原始视图。
无此读数或超出约定范围时报错。两种采样起点分别保留所有全窗口路径，
先按扫描点时间列出每条路径中可插入的空槽，再与该行控制字段和数字频点
比较。candidates 为空的路径也保留。JSON 不输出正文或标签。即使两项
相符也不增加有效包，不认定方向、同包或完整性结论。

双 WS63 的两次 START 方向分账
--------------------------------
body_direction_ledger.py 只离线读取 301/305 的完整归档、UART、构建清单、
签名应用和对应源码。依赖 Python 3.10+ 与本目录的控制验收模块。无硬件访问，
不更改原判据。仅接受已核对的加密 PSK 4 MHz、320 B/10 ms 单片周期 BODY、
READY_PROJECT、60 ms 缓存、2 ms 派发期限和每次 START 一个 RX 代次。
父连接 clock_errors_total 同时计入本机 RX 和 TX。仅对已核对的时序源码，
在同板、同代 CLOCK 拒绝数等于 CLOCK_SAMPLE 数且 STOP 计数一致时，
从父累计差扣除此项，若非零则另报 local_tx_clock_errors。剩余量必须同时
匹配周期准入和全程 RX 取时记录。该字段是反向发送的子集，不再加进丢帧。
--tx-frontier 仅在拒绝能完整分摊时生成，CURSOR 的两段第二代仍无法细分。

    a=artifacts/ws63-audio
    w=tools/ws63_audio
    python3 -B -m unittest discover -s "$w" -p 'test_body_direction_ledger.py'
    python3 -B "$w/body_direction_ledger.py" "$a/control-rammap-g305-20261217-r1" \
      --candidate "$a/control-relay-claim-g305-20261217-r1"

单轮可省略 --candidate。stdout 的 JSON 按发送方→接收方分段列出源计划点、
过期、原生受理、复制截止拒绝、回调、消费及 STOP。每板先绑定本地代次，
两端按同一建链上的 START 顺序对齐。回调超差是回调子集，补零和跳过的播放
时刻独立记录。总量差不能给单包定因。两轮输入必须为不同 UART 且角色和
时限一致。退出 0 只表示可复核，仍需读取 original 和原始 control-result.json。

上述命令可加 --tx-frontier。只对审过选时与原生提交源码的构建，按同一
发送板的两次 STOP 差分原生累计计数。boards 下的 tx_frontier 分代列出
首次观测到超过本地收集时限的位置。无组和取时拒绝、全部发布拒绝均有
对应超期检查、仅有的其他拒绝为未分配的 BUSY 时，才能由余数求 selected。
最后一代再与选时有效性计数比对。混合故障、来源不符或缺证时退出非零。
分项包含中断和调度时间，不提供逐票据、空口或 MIC 结论。只读本地归档，
不连接设备。

309 T 独立父链保护观测
在受保护 AC1 309 T 的构建参数中选择 --parent-protection-probe，
与 --vendor-parent-iv、--vendor-ccm-selector 互斥。完整 build_audio.py
参数见 docs/ws63_audio/hi3372-interop.md 的父链对照。仅构建和签名。
T 在真实 CM 交接后只读同一代次的父 SED 控制位，保留原密钥材料所有者
和实际断开后的回收屏障。PARENT_MODE 与 PARENT_MODE_END 只报告有限观测，
未进入服务、子链或播放阶段，不作正式媒体入口。

E310 双通道父链窗口
passive_transition.py TRIAL --parent-protection --operator-login --inventory-only
使用固定开机身份、主机公钥及本机常规 OpenSSH 登录，只读核对 IIO。移除
--inventory-only 后会暂时配置并恢复接收器、采集一次、保存 IQ 与回执。
需要本机参考工具、Python 3、SSH、已冻结的计划、观测入口摘要及预检回执。
不写串口，不发射，不复位板子。只接受指定 G1、G0 的新目录。前一轮完成后
必须有双端与接收器退场证据。触发参考是真实 T 公告和本次 G 启动，
延后 4 秒采集的目标是 CM 过渡，是否覆盖另查。离线复核运行
PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_passive_rx2 test_passive_transition test_mode_transition
只使用合成信号和模拟时钟，不操作设备。

MEDIA_STAGES 双路 IQ 复核
------------------------
从仓库根使用 Python 3.11+、NumPy、SciPy、pyserial。输入为已封存
artifacts/ws63-audio/hi3372-media-stages-20261217/。固定核对清单、计划、
观察脚本和原始应用身份，核对本地双路交织、拆分、触轨和配置恢复。
不访问 SSH 日志、不连板、不复位、不操作 E310，无需实验派生分析文件。

  python3 -B tools/ws63_audio/coupler_ft1_media.py --workers 3
  python3 -B tools/ws63_audio/test_coupler_ft1_media.py -v

标准输出为 JSON。primary 保留全窗口六个主频格的严格解。
supplement 单列时间上界、界外位置、允许缺样与留一预测、带边格点。
仅在首个非空观测的角色和事件均满足对应模型时进行条件比对。
模型冲突、无有效硬件时间、未验证 MIC 和正式交付分开报告。
复现摘要 2ba908751eb5ddb7023c680673b0caed983cba864691c60c633b6d671b9c0d3b。

原厂默认 AC2/HA2 的 309 响应端
-----------------------------
在现有 309 加密媒体构建上将 --vendor-ac1 替换为 --vendor-ac2，
保留 --vendor-ccm-selector 和完整依赖。只允许原厂能力、设备端、
节点 2、受保护 MEDIA_STAGES 观察。与父链模式探针、父 IV、
错误密钥及 AC1 互斥。沿用唯一的 1c07 查询，不能发出策略收窄命令。
READY 的 03030302 是管理器的回填值，原始 HCI 完成仍须是 03030300。
从仓库根复用已核对的 AC1 命令重建到新目录，不接设备。

  a=artifacts/ws63-audio
  jq -r '.argv[3:][]' "$a/build-fangge-media-309-ccm-stages-20261217/driver-command.json" |
    sed 's/^--vendor-ac1$/--vendor-ac2/' |
    xargs "$HOME/.hs-fbb/venv/bin/python3" tools/ws63_audio/build_audio.py BUILD_NAME

BUILD_NAME 为未占用的构建名。输出含命令、ELF、镜像、FWPKG、指令审计和
manifest。--vendor-ac2 只接受原厂已经实际协商并可读回的 AC2/HA2、
完整保护和有效的父子所有者，不能据零值或版本号宣告选择成功。

2026-12-17  方格 G / 23121309 T 原厂 AC2 对照
passive_transition.py 的媒体分支现只识别两份指定计划，新增 AC2 使用本次固件、
Tcl、程序摘要与独立接收租约。保持原 J-Link 复位和方格实际在线启动触发。
操作顺序、写入范围及退出核验见 hi3372_peer/README.md 的 AC2/HA2 条目。
旧 AC1 仅供离线核对。不可将只读 inventory、空闲快照或接收 arm 当作已采样。

301/305 历史发送期限分账可显式加 --tx-frontier --split-clock-sample。
两个选项须同用。Python 3 在本机只读归档和已核对的构建源，不访问板卡。
原 --tx-frontier 仍在取时失败与过期混杂时拒绝；新选项要求组分配前的
CLOCK 数恰好等于独立 CLOCK_SAMPLE、其余拒绝穷尽且无不明项，JSON 每代输出
clock_sample_unassigned 和 legacy_frontier_compatible。未赋组样本不进 first_late。
示例见 docs/ws63_audio/native-tx-copy.md 的 ENTRY_IRQ 取时分账。

MEDIA_AC2 固定的双路证据重放
------------------------------
与 MEDIA_STAGES 使用同一个离线入口和依赖。默认仍核对旧 AC1。
输入为 hi3372-media-ac2-20261217 的固定 plan、SHA256SUMS、读回、启动、
成员记录及原始双路样本，方格沿用旧窗口实装及当前启动代码标记。不接设备。

  w=tools/ws63_audio
  python3 -B "$w/coupler_ft1_media.py" --ac2 --workers 2
  python3 -B "$w/coupler_ft1_media.py" --ac2 --rf-only --workers 2
  python3 -B -m unittest discover -s "$w" -p 'test_coupler_ft1*.py'

首项保留 RXPD 全覆盖门槛，事件 134 详细记录无效时拒绝。第二项必须明确指定
AC2，独立核对原始双路、CRC 与接收记录缺口，输出 JSON。它不认证描述符归属、
首包、MIC 或交付。严格位置与原始双通道观测数量均不等于独立包数。

方格 AC2 两对相邻视图与同频后发窗口（独立补充）
  w=tools/ws63_audio
  python3 -B "$w/coupler_ft1_media.py" --ac2 --rf-only --two-pairs --workers 2
  python3 -B -m unittest discover -s "$w" -p 'test_coupler_ft1*.py'

沿用上述 Python、NumPy、SciPy 和已封存输入。只读本地档案，标准输出为
JSON，不联网、不控制设备、不发送数据。需同时指定 --ac2 --rf-only。
supplement.two_pairs 是独立解释，原 primary 和原单对模型保留。每个相邻
区间在两路的两个原始起点重解整个码字。indices 指全体 packets 中的位置，
包含其它控制视图。00、01、10、11 分别选择各区间早或晚端，交叉直接和
折叠预测。following 只对主频格作连续条件预测，另需所有 RX1 空头与数据
方向一致，按 G 起点 +13 tick ±125 µs 在 RX2 搜索同频前导。记录所有匹配、
削顶字数和 8 µs 分块峰值。无命中不证明未发射，未提供真实设备归属或 MIC。

GUARD 同步 IQ 离线重解（2026-12-17）
  在仓库根目录使用已有 FT1 Python 环境（含 NumPy、SciPy）。只读已封存的
  hi3372-media-guard-20261217，不访问仪器、不写板、不复位。stdout 为 JSON。
  w=tools/ws63_audio
  python3 -B "$w/coupler_ft1_media.py" --guard --workers 2
  python3 -B "$w/coupler_ft1_media.py" --guard --workers 2 --rf-only --two-pairs
  PYTHONPATH="$w:$w/hi3372_peer" python3 -B -m unittest test_coupler_ft1_cdc test_coupler_ft1_edges test_coupler_ft1_gaps test_coupler_ft1_identity test_coupler_ft1_interval test_coupler_ft1_media

  --guard 与 --ac2 互斥。前者核对本轮签名、309 整区回读、方格复用和上轮
  退场身份、接收入口保留记录及采样清单。严格结果和两处一采样间隔的敏感性
  分析分别保留。--rf-only 不能用来跳过档案身份或用 IQ 证明交付。不可用的
  区间模型保留 unavailable。采集、标准 MIC 和正式应用结果各自验收。

coupler_ft1_receipt.py (offline, local files only)
  Python 3 and NumPy, same FT1 replay dependencies as coupler_ft1_media.py.
  Supply the independently pinned trial, seal, plan and channels. It never
  opens a device, modifies a board or makes a second selection. No payload,
  MIC or comparison digest on stdout. Exit 1 means no eligible sample or
  insufficient evidence. A conditional role is not a same-packet proof.

  t=artifacts/ws63-audio/hi3372-media-guard-20261217
  p="$t/passive-transition"
  python3 -B tools/ws63_audio/coupler_ft1_receipt.py --trial "$t" \
    --rx1 "$p/transition.rx1.iq16" --rx2 "$p/transition.rx2.iq16" \
    --seal-sha256 26ef7daeffcb8bc2fc7a125bf8210f71663820994965673c736bd63c67a83cce \
    --plan-sha256 e63a232eb7dd9ebfa5e1813fd5b903e84bf026211b695422be63ea95e98ed4fe
  python3 -B tools/ws63_audio/test_coupler_ft1_receipt.py

RX_LABEL encrypted interoperability archive
  From the repository root run python3 -B tools/ws63_audio/coupler_ft1_labels.py
  for the original local verdict, bounded A4 prefix, RX labels and per-event
  retirement checks. Add --phy --edge-bins for the two simultaneous E310
  channels and supplemental digital bins. Requires the sealed RX_LABEL trial
  and operator inputs referenced in docs/ws63_audio/hi3372-interop.md, Python
  3.11+, NumPy, SciPy and the media_observe dependencies. Writes JSON to
  stdout only. No device access, firmware write, reset or comparison request.
  Interval endpoints use full codeword equality. Schedules are conditional
  and never establish MIC, hardware packet identity or delivery. The original
  media failure stays in the output even if the local prefix is readable.
  Run the focused regression with
  PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_coupler_ft1_labels

2026-12-28 MEMBER_EVENTS 离线复核。用上节同一 Python / NumPy 环境在仓库根目录运行
python3 -B tools/ws63_audio/coupler_ft1_labels.py --member-events --phy --edge-bins
读取固定实板清单、UART、方格记录与同缓冲 IQ，输出 JSON 到 stdout。全窗匹配
与 recorded_span 候选分列。没有射频控制、串口、复位、刷写或板端比较操作。
未指定 --member-events 时仍复核 RX_LABEL。条件位置不等于硬件同包或 MIC 结论。

AC2_ORDER 公开元数据
coupler_ft1_first.select 供已核验窗口调用，输入计划、两端原生记录、
完整主频格和控制帧观测、信道时间表、退休和计时记录，输出单个条件位置
或首个否决原因。不读写设备。沿用 FT1 工具的 Python 依赖，从仓库根运行
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer OPENBLAS_NUM_THREADS=1 python3 -B -m unittest test_coupler_ft1_first test_coupler_ft1_labels test_constant_map_witness

309 同一成员二次 START 诊断
  仅构建。使用 build_audio.py 的受保护 query-media / vendor-bmic-input 选项组，
  将单窗 --vendor-flush-first 替换为 --query-restart。不能叠加 --pcm-restart。
  每窗 300 帧，正常 STOP 后等原成员新 START。两窗的逐帧向量起点相差 4。
  回执 QUERY_WINDOW 按实际源代次，TX_RETIRE_TRACK v2 按首次 START、二次 START
  分界，不能用固定第 300 行切分。轨迹有缺口时独立报告。该命令不接触设备。
  主机复查用 ctest --test-dir <host-build> -R query_restart --output-on-failure
  和 PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_device_server_evidence。

309 与方格的启动任务对照

仅在已鉴权的 --query-vendor-install 单段 --vendor-bmic-input
--vendor-flush-first 配置中允许额外选择 --sle-only-boot。A 保留正常任务，
B 只加此开关。两者都使用原 build_audio.py 及其 SDK 依赖。
重放上一轮已冻结 v9 的 driver-command.json 时替换 argv[2] 为未使用的
输出目录名，B 再向末尾追加 --sle-only-boot。构建不操作设备。

boot-tasks-link-audit.json 校验 ELF 中实际 g_app_tasks 和共享初始化调用。
B 的后台任务实现仍须可链接，但从启动表删除。仅凭 ELF 或 API 返回不能判
运行隔离。回归使用 PYTHONPATH=tools/ws63_audio python3 -B -m unittest
test_device_server_evidence test_startup。

309 启动隔离 ELF 和 Host 身份
-----------------------------
boot_task_309.py 依赖 build_audio.py 同版 SDK 的 nm、GDB 与 readelf。
在仓库根目录用 PYTHONPATH=tools/ws63_audio python3 -B -m unittest
test_boot_task_309 test_startup 复测。linked(构建目录) 复算启动表、IRQ
分派槽和 TaskCB 布局，pair_table(a,b) 对比两个产物。review(profile,uart,words)
接收单次复位后的 UART 切片和同一时刻的 88 个 32 位公开字，逐个按
函数入口、运行任务号及优先级核对。三项返回独立证据，不操作板或采集 IQ。
两个头指针相同不保证快照一致。实装和暂停期间的读数由运行工具单独验证。

E310 固定增益 A/B
-----------------
passive_fixed.py 继承 passive_rx2 的接收、单次 DMA 和恢复流程。
hi3372_peer/boot_ab_iq.py 只由已核实 A/B 启动、空闲与唯一采样权限的
主操作入口调用。需要原厂 E310、已固定的设备身份和本机管理入口、SSH、
受控的参考脚本，以及约 600 MiB 可用主机空间。run 仅临时设置接收机，
不接触开发板。对照结束恢复两个 AGC、接收配置、扫描掩码和缓冲长度。
输入为已核验的 trial 和本轮计划的 SHA-256，输出位于该轮 passive-transition/。
recorded(trial) 核查同一次四路扫描和恢复，结果不推断发端、同包或交付。
离线运行 PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B -m unittest test_boot_ab_iq test_passive_transition test_passive_fixed
test_passive_rx2（合为一行）。原 RX2、旧双路自动增益入口均保持不变。

固定增益窗口离线复核
---------------------
在仓库根目录使用 Python 3.11+、NumPy 和原 coupler_fixed_levels 依赖。
需要封存的两组 IQ、plan、板端记录和原始 levels.json。B 另需保留原
slots.log 和归档的 prefix.json。以下命令仅离线读文件，不访问或复位设备。
输出是附加的条件投影和电平，不能替代原始结果或推断未发射。

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
    python3 -B -m unittest test_coupler_boot_slots test_coupler_boot_b_prefix
    d=$(mktemp -d)
    a=artifacts/ws63-audio/hi3372-boot-a-result-20261228
    read -r t s p l < "$a/rf-inputs.txt"
    python3 -B -m coupler_boot_slots --trial "$t" --seal "$s" --plan "$p" --initial-sha256 "$l" > "$d/a.json"
    python3 -B -m coupler_boot_b_prefix > "$d/b.json"
    python3 -B -m coupler_boot_b_prefix --bracket > "$d/interior.json"

A 的全组合复算保留原始六处歧义上限失败。B 的原始 prefix binding
失败需单列。B 补充入口保留各条未指派记录，以严格通过的两个前后锚点
独立取中间时隙电平。--bracket 读取固定摘要的原始 prefix.json，不会读取
临时输出。复现对照见 docs/ws63_audio/coupler-rf-evidence.md。

309 retained-member turn evidence (offline build and tests)
  --vendor-turn is an opt-in addition to the existing FangGe G query-restart build.
  Only the authenticated bmic follower, RXPD window, TXPD and two-window TX ledger are
  accepted. Build with build_audio.py using the recorded retained-start driver-command.json
  arguments, a fresh output name and --vendor-turn. This builds firmware and never flashes
  or resets a device. Do not install solely on build success. Check the final call targets,
  both clock return offsets, stack and storage, image range and rollback evidence first.
  From the project root, using Python 3.12, clang, cmake, ninja and the existing SDK tools
    PYTHONPATH=tools/ws63_audio:tools/iso_probe python3 -B -m unittest test_device_server_evidence
    tmp=$(mktemp -d)
    CC=clang cmake -G Ninja -S src/application/ws63/ws63_audio -B "$tmp" -DCMAKE_BUILD_TYPE=Debug -DAUDIO_SANITIZERS=ON
    cmake --build "$tmp" --target test_vendor_turn test_query_tx_retire test_vendor_flush_first test_vendor_tx_retire test_vendor_tx_pd
    ASAN_OPTIONS=detect_leaks=1 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir "$tmp" -R 'vendor_turn|vendor_first_flush|query_restart_retire|vendor_tx_(pd|retire)' --output-on-failure
  RX_TURN and RX_TURN_BLOCK are retirement-only UART evidence. See hi3372-interop.md
  for fields, scope and limits. No RF measurement or new media acceptance is implied.

309 原厂互通的 FT2 P0 隔离构建
  使用与 --vendor-turn 相同的完整受保护 T 端命令，追加
  --pcm-retired-output-pacing --vendor-ft2-p0。依赖现有 SDK Python、交叉工具链
  和匹配库。只构建、签名及检查 ELF，不连接或写入设备。候选名必须未使用。
  输入限定 309 T 且对端为方格 G 的两段重启配置。保留 FT1 父链，FT2 子链
  使用双向 2 MHz QPSK MCS6、Polar 3/4、导频 4:1、单次机会，禁止混用
  4 MHz BODY 开关。manifest.json 中 vendor_ft2_profile 记录完整预约条件。
  在工具目录运行 python3 -B -m unittest test_tx_mcs_evidence test_periodic_body_psk4m。
  tx_mcs_evidence.linked(build) 只核原厂写入钩子和最终 ELF。
  TX_PHY 与独立 PD 记录均须匹配。没有完整 envelope 时不得据此判空口生效。

  P1 提前准备试验复用 build_audio.py。在 IDLE 两份构建 argv 上分别换空输出名并追加
  --pcm-tx-reserve，要求两端都为 v3。仅构建 SDK 和离线证据，不连接、复位或写设备。
  在工具目录运行 python3 -B -m unittest test_source_slack test_service_timing_evidence。
  预约和 QUEUE_SLACK 的读法见 docs/ws63_audio/native-tx-copy.md。
