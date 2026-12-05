2026-11-24 首生效事件IRQ副本实板收尾（ff3574c7 / 冻结33535be2）

先核HEAD/status/AGENTS及真实进程；接续既有period_view复用、prepare SRAM、source-slot
交接，未覆盖其他改动。旧LATE88与第二笔0x25/26 lease2/origin88、parent1/installation1/
handle1/G精确关联仍成立；旧751us install→post-push墙钟不是根因证明。

默认OFF --native-period-irq-clock依赖原v2 cost/event-source，在原install mark0及
push-return mark各调用一次resident ws63_native_llcp_irq_clock_read，只复制已保存
ISR时钟。无额外radio/TCXO取钟、MMIO、分配、媒体队列、应用ISR回调或ISR打印。
原owner/generation/lease/原厂结果和6次TCXO保持；复制有界但非零扰动。退休任务
输出四条/板IOB_UPDATE_IRQ_CLOCK。缺行、重复、错身份/时点、旧代或无效副本失败；
同sequence必须raw相同，不能将两处读数称为同一个当前IRQ入口。原native/质量门
不变。typed版本1贯穿两SDK/真实CLI前置哨兵/正常capture，不用硬件试CLI字段。

已执行固定G301/T305→G305/T301各1轮，每端双代名义3s/40s观察/0retry；八段源
首末2.988024～3.039963s。16条新记录构成8对完整目标关联，八对均为同一驻留raw
sequence；coarse差7笔-10、1笔-9，install副本age79～137us、post-push654～890us。
原读取墙钟2～5us。不保证是本callback的IRQ入口，不将coarse差乘125当精确准备
余量、物理误差界或已知LATE机制。info4/node+20=1000未闭合语义，不命名提前量。

本批2548原生normal，LATE/skipped/cancel/fault0；旧LATE88和cancel238原因仍未关闭。
两轮原诊断完整性/资源/镜像门通过，PCM原质量门FAIL/FAIL：2394生成接受、1231
正式=消费、1127补零；内容/重复/ISR错误0，TX1373 UNCONFIRMED+938收集过期+
83 CLOCK_SAMPLE，公开HOST_LATE10。20个正常STOP尾帧均消费、retained START及
RELEASE有证。全部已跟踪资源/消息/watch退休、credit2、CPU恢复；最终T301/G305。
没有第三轮或额外重试，不将无复现、资源安静或记录完整写成调度/音频质量修复。

20定向实际C ASan/UBSan（LSan off）、142相关工具、两SDK/实际ELF调用审计通过。
full尝试在/tmp配额失败，未进ctest，保留失败/清理重现元数据，不记全量通过。
实际private状态扩展及SRAM+434/可写+360B、有限Host水位max3928/8192的分账见
source-host-job-budget.md，不以局部值宣称完整RAM/栈或异常路径上界。
证据period-irq-clock-hardware-20261124-r1/{hardware-closeout,hardware-accounting,
distribution-01,distribution-02,evidence-index}.json；索引9588文件330119990B，SHA
e9111b78c6f596e6176297d07481cf562ff2a47799915f53c2de042430a0599b。
复现命令、实际源时长、固件身份及旧FAIL保留见预算文档；此前6861文件封存全匹配。

此支线有界取证节点结束，保留probe用于后续必需协议实验。下一继续源/Host所有权
迁移及真实时延预算，不重复同配置短测、不删除有效性检查或更改r1/cache/2ms/credit/
PHY/slot来降低失败。标准空口、逐补零、校准E2E、安全恢复/普通SLE/长测、高格式
低时延/AUTO及完整M0～M5仍未完成；goal ACTIVE。

# First original non-normal native event witness

2026-11-21, implementation base8fe734f7. M0–M5/high-format/low-latency/AUTO
remain ACTIVE. This closes one missing diagnostic interface during continued
formal PCM testing; it does not repair the scheduler or grant qualification.

The frozen source-window ABBA stopped3/4 at G301:next639=settled639,
normal638+LATE1,all references/resources quiet,core fault0. Fourth A was not
executed. Evidence source-window-hardware-20261121-r1/gate-failure.json retains
that FAIL. Event number/time/phase were missing; no causal attribution is made.
At this milestone's start boards were revision2 B T305/G301. The independent
diagnostic below has since replaced both images; use its round02 actual flash
receipts/ELFs for the next quiescence preflight. Do not reuse old image offsets.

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

Frozen hardware protocol (now executed below): configs/pcm-native-event-diag.json two roles,0 retry,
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
SDK link/stack verification is complete below. The hardware trigger was NOT
exercised; the old LATE cause remains unknown.

SDK freeze from7675abc4: both node images passed78 actual linked audits,
including sized FUNC first-entry/getter/cold-report/unchanged-complete edges.
Static component SRAM inputs156136B (+224B metadata vs prior155912B),not full
system RAM. Selected OPEN2912B,RX608/576B,submit192/224B unchanged. Entry48B,
leave32B and main map_report528B match prior image; new rare capture16B,
cold report224B,getter32B. Token16B target assertion passed both SDKs. None of
these is a complete IRQ/ROM/exception/WCET bound. Signed/ELF/map/assembly hashes
and stack commands are in event-anomaly-sdk-20261121-r1/freeze-summary.json.
The fixed diagnostic used old round03 actual B2 receipt/ELF preflight; original
event/quality gates remained unchanged.

## Two-role hardware result and preserved failures

Source7675abc4,freeze3bf59819. Two predetermined rounds completed,zero retries:
T301/G305 then T305/G301. Each endpoint ran two nominal3s sources; measured
first-to-last generation spans were2.986084..3.050203s,NOT the40s observation
window. cache60ms/local2ms/A3125/R6500/credit2/radio/BODY3/F=B+4 stayed unchanged.
source-slack revision2 remained an explicit,unpromoted1625us candidate.

| Round | Public accepted | Local expired / other failed | Native retired UNCONFIRMED | Formal valid | Consumed / local STOP cancelled | Zero |
|---|---:|---:|---:|---:|---:|---:|
| T301/G305 |1207|559 /8|640|608|599 /9|555|
| T305/G301 |1205|443 /2|760|724|718 /6|465|

All four native fences settled normally; new evidence integrity passed with
seen0/unexercised. This neither reproduces nor fixes the earlier LATE/SKET.
All four core/channel fault records were unexercised. First-eight live maps and
short MEDIA install/readback observations passed. RELEASE resource snapshots
were zero,credit2,worker allocated=deleted=freed1,pending/fault0,CPU resumed.
Finite observed Host peak3912/8192B is not a complete stack/IRQ/ROM bound.

Both ORIGINAL quality results remain FAIL. Both strict restart-lifecycle
coverage results remain false: an empty tail on G does not exercise nonempty
DRAIN,so short control completion must not be called full lifecycle acceptance.
No content/duplicate/ISR-callback error was reported;16 bounded CRC samples
were independently checked,not a complete byte capture of every frame.
Eleven native-TX→peer-offered UNKNOWN gaps,20 native error descriptors,23 Host
admission-late and16 dispatch-late frames remain separate categories. UNKNOWN
is not air loss.15 formally delivered tail frames cancelled by local STOP are
not successful consumption. TX retirement1400 is still UNCONFIRMED.

At the end of those two rounds installation was D T23121305/G23121301,
RELEASE/quiet/CPU resumed. Later work below replaced it. Those receipts:
artifacts/ws63-audio/readiness-event-anomaly-20261121-r1/round-02.json.
ELFs and signed images:
- build-event-anomaly-node1-20261121-r1/ws63-audio-sign.bin SHA256
  7008d742a72bbf6e04e70225abc4e08b9a4c931731f13b7fed743cf321587bb6
- build-event-anomaly-node2-20261121-r1/ws63-audio-sign.bin SHA256
  60d3bc2170f700827e7f5f4407a1b3e77cc6723afe4a0bb21bad5335e3011f6b
Full ELF/map/assembly/source identities remain in freeze-summary.json and the
flash metadata. No309/RF,LA or ES8311 operation was performed.

## Return to source/Host/publication budget

The same four UARTs were analyzed using already-versioned primitive observers,
without new device operations. Exact parent/source-generation/post/index/ticket
joins found16 bounded attempts:10 native accepted,6 rejected,0 unmatched.
The old strict source-prefix/quality checks still fail; this cost decomposition
does NOT waive their empty-tail/lifecycle qualification requirements.
Evidence: event-anomaly-hardware-20261121-r1/source-prefix.json.

In round1 T301,three rejected samples reached complete-SDU receipt at2.733..
3.183ms after source due,then selection/native return at3.462..4.887ms; another
crossed cutoff during clock work. In round2 G301 one claim was already after
cutoff (producer entered2.274ms,receipt4.518ms); another had generated at2.023ms
but selection only4.549ms. These are local conditional-clock observations,not
physical timing bounds or a causal explanation for all1002 expirations.

Across all accepted public submissions, public-accept→backend-dispatch maxima
were2330/2019/2802/2735us for round1 T/G and round2 T/G respectively. Their wall
times include preemption/IRQ/wait/observer overhead. In an accepted round2 T305
sample,2276us of BODY_RX occurred AFTER native publication; charging the whole
Host return interval to pre-publication cost would be incorrect. No global
worst-case guarantee follows from these finite prefixes/maxima.

Next work returns to the existing source→Host ownership/handoff and actual
receipt→publication path. Reuse source-host-job-budget.md,post-phase-budget.md,
radio-math-cost.md and source-clock-continuity.md before changing scheduling.
Do not blindly resweep phase,raise credit/cache/poll priority,repeat unchanged
short LATE tests,or retest already rejected variants. Keep this witness enabled
for required protocol/security/recovery/long tests. Real data-plane/lifecycle
work and the high-format/low-latency/AUTO goal remain incomplete.

## Cleanup, replay and immutable evidence

Only completed own SDK cache src/output/ws63/acore/ws63-liteos-app and isolated
/tmp/ws63-event-anomaly-20261121-r1/build were removed after actual-host process,
cwd/FD-reference checks and retained-image SHA checks.207661860B persistent SDK
cache +42210838B tmpfs cache =249872698 logical bytes. Root free about230GiB.
Saved inventory,CMake/compile metadata and exact deletion recipe are under
event-anomaly-cleanup-20261121-r1. Raw failures/UART/firmware/vendor dependencies
and unrelated research or /tmp contents were preserved.

Offline reproduction from repo root (Python3; no flash/reset/device writes):
  python3 artifacts/ws63-audio/event-anomaly-hardware-20261121-r1/reproduce.py
It reuses pinned observer-source/external-readonly-deps and verifies10 original
JSON/UART outputs byte-identical after cleanup. seal.py also rechecks the prior
4846 retained inputs and frozen production/tool/foreign hashes. New2541-input
index SHA256:
87731f963ffc6e70f339b6ccc628043f15d84a31d69ab492363137dc382877f0.
Index,seal,summary,source-prefix,review/reproduction scripts and all raw evidence
are in event-anomaly-hardware-20261121-r1. Old FAILs and original gates remain.
No header-owner/standard air/RF/third-party/calibrated E2E/security/recovery/long
test or full PCM acceptance follows from this milestone. M0–M5 stays ACTIVE.

## First exercised hardware witness: Host-token safety regression

Subsequent sourcee9d66b19/freezea8902177 changed ONLY normal Host work publication
identity,not the scheduler/clock/PHY/media policy. Its fixed two-role regression
stopped after1/2,zero retries,at G305 LATE1. Second role NOT executed; original
all-normal/quality FAIL and safe=false remain. Current images are
build-work-token-node1/2-20261121-r1,T301/G305,both RELEASE/quiet/CPU resumed.
Next preflight MUST use readiness-work-token-20261121-r1/round-01.json receipts.
Software nonce red/green and actual SDK scope are in source-host-job-budget.md.

Exact first captured G305 identity (task-only retired output):
- parent1/child1/installation1/role0/handle1,kind LATE,event16=417,expandedgroup417;
- before:next418,settled417,pendingbitmap1,completed0,active1;
- original callback result0,active-after0; all642 references eventually settled,
  normal641+late1. Raw result0 is callback return,not TX/air/peer success;
- program_event417 MATCHED,local87460/fine0,remote87459,maprevision5,
  effective82960,reference564,reference_age_us1564;
- SED mapffffffc7ffffffefff0f,cooperative lease_sequence2/held0/intent0;
- seen1/capacity1/omitted0/saturated0,integrity checks pass;
  callback_CPU_time_available=false,all_native_events_normal=false.

T301 counterpart reported seen0,normal642. This is one local matched scheduled
snapshot,not proof that peer used the same map in event417. First-eight pair map
checks passed separately; do not extend them to all later events. Lease0 only
excludes an active recorded cooperative lease at capture; it does not exclude
prior control work,IRQ contention or indirect scheduler effects. No exact
callback CPU time,caller PC,upstream native predicate or event417 RF capture is
present. Map effective/remote fields share a recorded timeline,but must not be
subtracted from TCXO/source clocks as if they were physical callback timestamps.
Do not label the event air loss,MIC/CRC,Host late,PCM or STOP cause from this data.

Evidence now closes the missing **which native event** interface. It does NOT
close why the native scheduler invoked LATE. Old G301 LATE and other historical
faults remain independent; neither board dependence nor role-only causation is
proved by these few rounds. Original gates stop new rounds; resources being
safe does not waive the gate. Do not rerun the same image just to seek a clean
sample. Keep the recorder with future required protocol/recovery/data-path work;
if more diagnosis is needed,target the upstream call/predicate rather than
adding another full timing sampler or changing cache/r1/credit/radio.

Raw UART,original replay,first witness and final independent resource snapshots:
work-token-hardware-20261121-r1 / readiness-work-token-20261121-r1. Software,
SDK,hardware and original FAIL remain separate. New2406-file SHA index and exact
reproduction/cleanup record are documented in source-host-job-budget.md.
M0–M5/high-format/low-latency/AUTO remain ACTIVE.

## 2026-11-21 Program CANCEL identity, separate from completion anomalies

After d7d25ced the stopped diagnostic-placement trial is NOT resumed. Its
G305 normal639+cancelled2/next641 has no CANCEL identity; seen0 in the old
LATE/SKIPPED record remains valid. Do not call these LATE,TX failures,STOP-tail
cancels or air loss. Existing all-normal/quality FAILs are retained.

The current native CANCEL wrapper now records its first TWO actual original
calls per installation in a separate fixed trace. It shares the last-program
context copier with first-LATE/SKIPPED,without consuming/replacing that record.
Capture is under the existing owner exclusion,does not query a new clock/MMIO,
print,allocate,queue or call application code. It leaves the original callback,
counter carry,supervision,EEQ receipt and return paths intact. Metadata includes
expanded program group,event16,parent/installation/role/handle,before bitmaps and
active refs,raw info word0/raw env80,original result and final adapter result.
The two results are distinct because adapter counter/supervision failure can
change the final return. Captured pointers are not exposed or followed later.
The task-only generation/installation/owner getter survives retirement until
slot reuse; new installation clears the trace. seen/used/omitted/saturated are
explicit; overflow cannot count as complete observation. A separate cold
report runs from the existing retired channel outlet,not during media.

The native ABI proof is the pinned libbgtp.a SHA256
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f.
abi-secure-rx-layout-20261103-r1/evt_task_gle_iob.c.obj.asm CANCEL+0x16/+0x18
reads info+8/word0; +0x3c/+0x42 copies them to env150/env152,then advances env164.
This proves the read locations,NOT an upstream cancellation reason or CPU-time
unit. The software SW callback can also forward into CANCEL when its first
argument is zero; caller/queue cause still needs independent proof. Do not
interpret raw word0 or last-program snapshot as a calibrated callback time.
The map belongs to this event only with the explicit program-event match.

Validation:2 actual native-config/EEQ C tests under Clang ASan/UBSan,including
CANCEL group65538/event2,capacity/omission,slot reuse,wrong owner/IRQ/stale output
no-write and preservation of first-LATE/SKIPPED. Native list/environment/clock/
Controller are still fixtures,not real ROM execution.9 related Python tests
and the full1658-tool suite pass. New paired typed native_cancel_trace_version1
adds independent NATIVE_CANCEL_* checks; old anomaly/all-normal rules remain.
Exact logs are cancel-trace-software-20261121-r1. No new hardware success yet.

Next freeze node1/2 using the existing A parent-entry arguments (diagnostic
placement OFF),then immediately use existing pcm-native-event-diag.json two
fixed mappings,T301/G305 thenT305/G301,two nominal3s streams/40s observation,
zero retries. This is new CANCEL evidence,not an extension of aborted ABBA.
Original native/core/map/resource gates stop further rounds; metadata integrity
alone never grants all-normal/media/latency acceptance. Current installed B
T301/G305 requires source-trace-defer round02 real receipt/ELF preflight. No309/
E310/reference-tree write. All high-format/low-latency/AUTO and M0-M5 goals stay
active,incomplete. Do not turn this witness into a long RF prerequisite.

## 2026-11-21 CANCEL trace SDK freeze and historical audit compatibility

Source e7959814 produced node1/2 SDKs,79 linked checks each. Media/native manifest
inputs differ from original A only by native_cancel_trace_version1; diagnostic
placement remains OFF. Audio SRAM inputs156964B (+544 fixed CANCEL trace),OPEN
selected path2912B unchanged. Selected frames: capture32,leave16,sharedcontext16,
CANCEL wrapper48,getter32,cold report384,event-anomaly report224,timing submit224.
These are selected static frames/input sections,not total RAM/IRQ/ROM/WCET bounds.
Actual sized FUNC call audits preserve the original native CANCEL edge and find
no new clock/dispatch/native call in capture helpers. No runtime overhead bound
or upstream cancellation cause follows from those static edges.

Signed images:
- node1 881ad12f330ecf748e00f798961ee11a74c7cbcee9b4252f4a5b7338857c7282
- node2 0a331df5502a1189dcef7a31671138dbe8bfa39a828418651dfd186c97a8836c
Commands,full ELF/map/source/hash/call proofs and selected stack results:
cancel-trace-sdk-20261121-r1/{builds.json,freeze-summary.json,freeze.py} and
stack-cancel-trace-node{1,2}-20261121-r1. Freeze script is read-only to devices.

The official linked anomaly auditor also accepts historical inline-context v1
ELFs. When a shared helper exists it is required and checked; no missing-helper
fallback can bypass that boundary. New CANCEL audit always requires the helper.
Three actual old/new ELF audits reproduce their saved JSON exactly after JSON
normalization; the initial tuple-versus-JSON-list comparison assumption failure
is retained,not a changed binary or protocol result. Full tools1659 pass after
this backward-compatibility change; current firmware C/source snapshots remain
e7959814. No recompile is needed for this tool-only compatibility correction.

Next immediately run existing two-role native-event diagnostic,not a new ABBA,
from current B trace-defer T301/G305 real round02 receipts/ELFs. Check both
resources before parsing owner results. Original CANCEL/LATE/core/map/resource
and full quality gates remain; no retry after a failing native gate. Nominal
source3s x2 per endpoint,40s observation only. No309/E310 operation; complete goal
continues active/incomplete.

## 2026-11-21 CANCEL trace two-role hardware result: no occurrence, quality FAIL

C source e7959814,SDK/tool freeze628ab5ad. Existing native-event-diag recipe ran
T301/G305 thenT305/G301,2/2 rounds,zero retries,not the stopped ABBA. No309/E310,
reference SDK,logic-analyzer or ES8311 operation. Media/wire/PCM/BODY/F/P0/D/MIC/
align4/EM/clock/r1/cache/2ms/credit/PHY inputs stayed at original A values;
source diagnostic placement OFF. Each endpoint had two nominal3s sources;40s
was observation only. Actual measured first→last generation spans:

|round/receiver|local source counts|formal RX|digital consumption|zero fill|delivered STOP cancels|source spans/s|
|---|---|---:|---:|---:|---:|---|
|1 T301|299+287|437|428|161|9|2.990230 / 2.987856|
|1 G305|305+304|177|177|404|0|3.040375 / 3.030640|
|2 T305|294+295|409|401|188|8|2.988526 / 2.991577|
|2 G301|304+304|269|269|277|0|3.049959 / 3.029958|

All four CANCEL headers have seen/used/omitted/saturated0;native fences normal
640/640/641/641,total2562,late/skipped/cancelled/fault0 and references retired.
Header/read/owner checks pass,but the positive CANCEL capture path was NOT
exercised on hardware. All-cancellations-captured at zero is empty coverage,
not an observed cancel or a cause diagnosis. Neither previous B CANCEL2 nor
historical LATE was reproduced or fixed. This was an A-config diagnostic;it
cannot rule out effects correlated with the previous B experiment. Do not
resume ABBA or append more unchanged short reproduction rounds. The bounded
trace remains enabled for the continuing real protocol/security/recovery tests.
Internal display kind3 is a program CANCEL identifier,not a standard packet
field,segment type or completion kind.

Both original full control/quality results remain FAIL. Existing retained
formal callback CRC checks passed32 bounded samples;END reported bad/duplicate0.
Those32 independent checks are not a full capture of every payload. The legacy
single-lifecycle timing checks,including sampled_formal_business_content,remain
false separately;we did not replace their expectations or edit the old result.
Formal1292=consumed1275+17 local delivered-tail STOP cancels;1030 zero fill remains
separate and not completely attributed per frame. G-side DRAIN tails and local
T STOP_CANCEL are recorded separately;do not count either as radio loss.

Count boundaries,not packet/air-loss or zero-fill attribution:
-2392 public/source accepts=1441 native accepts+951 native submission rejects.
-951 final nonnative outcomes=891 expired+60 failed;native accepted1441 retire
 UNCONFIRMED1441,not air/peer success,with completed/cancelled0.
-1441 native accepts−1344 peer periodic mappings=97 UNKNOWN count gaps. This is
 not specifically the RX FIFO boundary and must not be called97 air losses.
-1344 mappings=1292 formal+44 Host admission-late+8 Host dispatch-late.
-Raw native RX error-descriptor counts6/3/1/2,total12,first4/3/1/2 samples saved.
 Their raw status bits are not named CRC/MIC/flush,and they have not been joined
 one-to-one to97 UNKNOWN gaps or1030 zeros. Normal EEQ completion is compatible
 with these RX failures;absence of CANCEL does not imply media delivery.

Full last-stream source job maxima T/G were15203/6201us then14601/6433us;
overruns285/121 and292/217 against declared3000us. These are finite wall-clock
measurements including preemption/IRQ/waits/observers,not pure CPU or worst-case
bounds. Substantial source/Host and RX-delivery failures exist even with every
native event normal. Return to these actual data-plane budgets,not another
phase sweep or waiting for CANCEL as a prerequisite. Before optimizing repeated
static geometry work,use existing stage measurements and the current actual
service_timed_sdu→service_sdu path;do not remove live time/parent/security/resource
rechecks or assume cached runtime state remains valid.

Both first-eight live-map checks passed. Short STOP/reSTART retained the same
native epoch,then RELEASE retired each stream's TX/RX/reassembly/public pools.
Four paused ledgers per role pair show free2/queued0/inflight0/done0. Final13
audio fields0,workers allocated=deleted=freed1,pending/fault0,and CPUs resumed.
Fault-only frozen_public zeros mean unused snapshots,not zero public credits.
Host finite peak4180/4084/3608/4084B in8192B,overflow0,is not full IRQ/ROM/stack
qualification. No claim of1000-cycle,no-leak,ordinary-SLE,security-negative,AUTO,
calibrated E2E,RF or long-run acceptance follows from this finite diagnostic.

Evidence:readiness-cancel-trace-20261121-r1 contains frozen matrix/commands,
four actual terminal flash receipts,both pre/postflight snapshots,UART selections,
original safety reviews and terminal-state.json. control-cancel-trace-* contains
original FAILs and frozen observer modules. cancel-trace-hardware-20261121-r1
contains summary,raw selected UART,bounded-ledgers,review.py,ledgers.py and
reproduction.json. Reproduce OFFLINE into a new artifacts directory:
  python3 artifacts/ws63-audio/cancel-trace-hardware-20261121-r1/review.py NEW_DIR
  python3 artifacts/ws63-audio/cancel-trace-hardware-20261121-r1/ledgers.py NEW_DIR
Summary,two complete original-result replays and bounded ledgers (4 outputs)
were reproduced byte-for-byte. Original UART/FAILs were not rewritten. 3289 inputs sealed;exact original callback object matches the archive
and both SDK overlay input identities (callback-object-provenance.json). Input
index hash: 32d0557227ee7c7e6b469758f720ae187e7e0ed8c63ac4c459c1d775e62d9072 (see input-sha256.json).

Current installed node1 T305/node2 G301 uses build-cancel-trace-node{1,2} and
flash-cancel-trace-02-{serial}-20261121-r1 metadata. Future hardware access must
preflight those actual ELFs/receipts,not earlier B/parent-entry images. Do not
add more diagnostic runs merely because the positive record was unexercised.
RF309 normal IOB application-write confirmation still pending per the user's
explicit scope restriction;candidate,backup/restore and RX2 RAM assets remain
ready,no request to change the coupler wiring. No new RF or unique encapsulation
owner conclusion. Full high-format/low-latency/AUTO and M0–M5 remain active.

## 2026-11-21：首次实际 program CANCEL 详细记录，原 ABBA 停止

在RX last-good四轮矩阵的首轮**原A** T301/G305上，T636 normal；G634 normal+
LATE1+CANCEL1，原all-normal门禁失败。1/4后中止、B0轮、0重试；该诊断不是另起
盲复现，原A固件/e7959814及双方正常协议/资源结果均保留。新增记录来自原CANCEL
trace，而非本次未烧录候选的时钟逻辑。

G305首次LATE为event/group98：next99、settled_before98、pending1、active_before1，
原native返回0、active_after0。CANCEL为event/group368：next=settled_before368、
pending0、active_before/after0，group_valid/valid/completed均1。info_word0=82660、
env80原始0，original_result/adapter_result均0；seen/used=1、omitted/saturated0，
该条完整捕获。kind3是内部program CANCEL，**不是**标准分段类型或应用STOP。

其context.program_event=367、local82580/fine0、remote82579、map revision4/
effective74880/reference513/age945us、lease_sequence2且held/intent0。context.matched=0，
因此它是上一实际编程快照，不能给取消的368赋予此map、anchor或reference。info0是
原info的字，不是回调CPU时刻；没有新时钟采样，不用82660减上一快照推断CPU延迟。
返回0只证明原回调返回值，不证明空口成功，也未证明编程前expired1由此CANCEL造成。

对实际有尺寸ELF函数补查：evt_task_gle_iob_sw_cbk在其第一个参数为0时尾跳到
包装CANCEL入口，非零时返回0，说明存在native SW派发入口；本次没有记录调用者，
不能断言该静态分支就是现场唯一来源。native_evt_task_gle_iob_cancel_cbk在链接ELF
为size0 FUNC别名，不为它猜一个size；独立文件只选择有尺寸SW/包装器。原库017a773c...
和原对象4413bd86...与此前固定来源重新核hash一致。没有移植Hi3322偏移或改native结果。

实际指令/符号和原库对象身份、原UART/结果/资源及四文件字节相同重放保存在
artifacts/ws63-audio/rx-last-good-hardware-20261121-r1。此记录关闭“CANCEL trace
尚未硬件正向触发”边界，**没有**关闭上游调度原因或既有LATE/CANCEL故障。
当前A T301/G305已RELEASE且资源/credit/worker/CPU核对，使用flash-rx-last-good-01-*
真实回执和原CANCEL对应node1/node2 ELF继续；旧round02映射不能再当当前设备状态。
下一沿SW/EEQ派发身份和正常预留判别，不放宽all-normal、移动r1/缓存/credit或追加
自动重试。完整PCM、RF/互通/校准E2E、高格式低时延/AUTO和M0～M5继续未完成。

## 2026-11-21 RAM CANCEL 入队来源：隔离软件节点

承接772e12fab中event368的正向CANCEL及51f365d8的RX2实机就绪，不续跑已停止的
RX last-good ABBA。当前仍T301/G305原A、资源已退休；309写入授权待答，RF无正常
IOB包。本节点不改MEDIA更新事务、PCM/BODY/地址、cache/r1/2ms/credit、回调或门禁。

本机原库017a773c...的实际未定义重定位证据在abi-cancel-dispatch-20261121-r2：

| 原对象 | 实际调用函数／重定位偏移 |
|---|---|
| evt_sched_util_ram.c.obj | es_finetimer_get_first_target_time +0x168 |
| evt_sched_mgr_ram.c.obj | es_elt_cancel +0x58；es_task_insert +0xa2；es_refresh_eeq_ready_list +0x6e |
| evt_prog_ram.c.obj | evt_prog_program_eeq +0x78 |

五处均为R_RISCV_CALL es_move_to_cancel_list、目标为UND。prepare_overlay仅在显式
--native-cancel-source下重绑三份副本的这些引用到ws63_native_cancel_enqueue，
不改原库或ROM、不对原对象指令打字节补丁；链接器按新重定位生成调用目标。
隔离开关默认OFF；保留原strict RX/prepared/
source-slack2完整MEDIA基线，不混入last-good/defer/idle等候选。最初新选择器误将
基线已经启用的BODY MEDIA排除，模型明确拒绝后已纠正，未删旧协议/参数复核。

新入口只在既有IRQ/owner约束内，从当前有效32B节点复制首4条raw元数据：调用者RA、
node+12/+16、event/fine及28..31原字节。node+4只与本组件env比较，不能跟随未知
任务指针；复用原owned验证（含现有SED type检查）。每安装独立定容、seen/omitted/
saturated明确，元数据不并入binding的大构造栈。恢复原IRQ状态后，完整委托原
es_move_to_cancel_list一次。未加时钟采样、原生DFX开关、队列、打印或应用ISR调用。
最终SDK必须证明原ROM0x139f00尾转移、RA/参数恢复及五处真实接入；目前尚未构建，
不能把C模型或重定位检查当作目标指令执行、完整栈界或硬件根因。

现有退休出口才输出NATIVE_CANCEL_SOURCE_SCOPE和NATIVE_CANCEL_SOURCE，旧
NATIVE_CANCEL v1保留。独立分析仅按同parent/child/installation和精确event、
word12==callback.info_word0关联；重复或无匹配保持UNKNOWN。word16仍是原生raw
字段，不套用125us/30bit单位。ROM内部直接调用不经过此入口，所以无RAM记录不
证明某条ROM路径；es_elt_cancel的尾委托保留上游RA，不能把任意地址直接标成该函数。
观察完整不等于已解释全部CANCEL，更不是空口或PCM成功。

验证：2个实际C模型（原event-owner及新增owner/有界容量/原参数与IRQ状态/停止快照/
新安装清除/旧代次隔离）在真实主机ASan/UBSan/LSan过；7相关Python及全1678工具过。
原厂三对象五个调用函数的指令section逐字节不变。初始ccache只读、沙箱LSan/ptrace、
负测偏移替换未实际改变输入及过严选择器FAIL均保留。新native原函数/时钟/分配器等
仍是模型夹具；没有新SDK或实板结果，不能解释旧event368或证明消除了LATE。

源码/二进制/日志/输入身份在artifacts/ws63-audio/cancel-source-software-20261121-r1。
复现（不烧录/复位；LSan须在无ptrace限制的环境执行）：

```sh
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-cancel-source/build -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
CCACHE_DISABLE=1 cmake --build /tmp/ws63-cancel-source/build --target test_native_cancel_source test_native_event_owner
ctest --test-dir /tmp/ws63-cancel-source/build -R 'native_cancel_ram_enqueue_owner_and_retirement|native_actual_eeq_receipts_and_owner_fences' --output-on-failure
python3 -m unittest discover -s tools/ws63_audio -p test_cancel_source.py -v
```

下一两SDK实际审计/冻结后，直接按configs/pcm-cancel-source.json两角色各1轮、每端
2×3s/40s观察/0重试执行；仍用原all-normal和安全退休门禁。没有新的CANCEL时不盲
追加复现，不把本支线设为完整协议/RF主线的长期前置。M0～M5及高目标保持ACTIVE。

### e87529c2 两份 SDK 实际冻结（尚未烧录）

两SDK各80项真实链接审计过，源码副本与本工作树参与文件相同。相对旧CANCEL原A，
仅native_cancel_source_version=1；新出现的rx_last_good_version=0明确关闭，原MEDIA/
strict RX/slack2等协议和时间参数不变。实际wrapper18B代码为push{ra,s0}/a1=原ra/
s0=原node→capture→a0=s0/pop{ra,s0}→j16 ROM0x139f00；新原函数调用未替换原结果。
五处RAM接入均核实；es_elt_cancel为尾委托，其记录RA属于上游，不能强贴该函数标签。

node1 sign ef435829303bce3161921494885328cc92f798e87ea4f03297f613a9514c1b10；
ELF ade04fbe2f3f2ecfd7100e74ad141e15a2849fee7a637957901d6d6962d9768e。
node2 sign 5301573ae2359ea72b59541deb10fbd702fb5e6bce4ac5029109e183b989e658；
ELF ac6ef26679ecab0277f1711d3b60c8979497cfe34f8389948d781f8e22b14267。
实际SRAM组件输入157148B（比旧原A+184B），非全RAM/堆/Controller EM预算。所选OPEN
2912B不增，capture32/wrapper16/getter32/source_report160B，旧cancel_report384/
map_report528/submit224不增；是实际入口帧，不是完整ISR/ROM/异常调用链或WCET界。
继续保留8KiB/峰值≤7KiB工程余量门禁，须看实板水位而非靠静态数字宣称根因已解。

实际参数/地址/全部hash/命令/有尺寸FUNC与指令/调用返回位点在cancel-source-sdk-
20261121-r1/{builds.json,freeze-summary.json,node*-source-entry-instructions.json}及
stack-cancel-source-node{1,2}-20261121-r1。矩阵在readiness-cancel-source-20261121-r1。
本次已经按当前rx-last-good round01真实receipt和旧A ELF验证两板资源静止/CPU恢复；
当前仍T301/G305旧A，尚未烧录新候选。下一立即固定两角色0重试诊断，不追加模型矩阵。

### 固定两角色实际完成：来源记录完整，但没有正向 CANCEL 样本

e87529c2/冻结35c46afa候选按pcm-cancel-source.json完成2/2、0重试：T301/G305之后
T305/G301。每端两段名义3s，实际first→last生成跨度2.988532～3.061346s/段，40s
仅每轮观察窗。两端正常SSAP、OPEN/实际PHY读回、首8事件live-map和短STOP/START
复用及RELEASE均由原观察器检查；非完整协议/安全/恢复/长测验收。原两份质量FAIL
保留，不因新观测完整或资源安全提升为通过；空尾仍不覆盖nonempty DRAIN。

| 轮次 | T／G | 正式交付 | 数字消费 | STOP取消已交付尾帧 | 补零 | IOB normal |
|---|---|---:|---:|---:|---:|---:|
| 1 | 301／305 | 635 | 635 | 0 | 518 | 1280 |
| 2 | 305／301 | 631 | 624 | 7 | 556 | 1276 |

四端原生fence总2556 normal，LATE/SKET/CANCEL均0，source seen/used/omitted/saturated
均0。新Scope/owner/版本完整，**只验证了安装和零样本退休出口**；RAM入队正向采样/
匹配来源仍未在实板触发，不能由此关闭旧CANCEL368或LATE，也不能认定旧CANCEL来自
ROM。all_cancel_sources_matched在空集合时为真，必须同时读exercised=false；它不是
根因结案。按冻结轮数结束，不为追到一个样本继续追加复现或阻塞协议主线。

本批总公开提交2418：1030本地expired、31其它下交失败、1357 native接受且编程。
1357全部安全退休且credit归还，TX仍UNCONFIRMED，原生编程前expired0；不把旧END的
sent=0/tx_error=全部提交解释成空口全部失败。下交后91帧差额=8 nativeTX→RX offered
UNKNOWN+7本地rx_paused+7 BODY前UNCLASSIFIED+14 RX时钟拒收+45 Host准入迟到+10
Host派发迟到。1266正式=1259消费+7 STOP取消；1074补零没有全部逐帧归因，不能用
上述计数闭合冒充一一对应。另有10个原生错误描述符，不命名CRC/MIC/flush，也未与
8个UNKNOWN逐包配对。本批全normal仍低于质量门槛，不能将全部缺口归因旧CANCEL。

32条有界CYCLE_SAMPLE的独立callback CRC检查过，应用END bad/duplicate/ISR均0；
没有完整逐帧RF载荷或外部时延测量。Host有限peak为3620/3912/3764/3912（各8192），
非CANCEL正向嵌套、异常或所有路径上界。每轮两端13资源计数0、credit2、crypto worker
退休、CPU恢复，未强制清零。当前实际装机T305=node1 ef435829...、G301=node2 5301573a...；
下一必须使用flash-cancel-source-02-*真实receipt/ELF，不复用旧A或round01映射。

原始UART、固件/命令/实际配置在control/flash/readiness-cancel-source-*及SDK目录。
独立报告artifacts/ws63-audio/cancel-source-hardware-20261121-r2/summary.json，SHA
2bdcd60653295bf401a96853ff798789866a5275d755799c0ba47564bdfd278b。
两原完整结果用各自冻结observer重放相同；新鲜目录再执行review.py后，summary、两份
完整重放及四份selected UART共7输出逐字节相同，见reproduction.json。2840输入索引
SHA0ddec3b7c56ab93ddbf2883fae593ab962b5c24523248e97b083fe5a15d35ec2。
初始分析r1将RX_STATUS.errors误写为rx_error，在完成两份重放后KeyError；脚本/原始
失败及部分输出均保留，r2仅改正确字段，没有重跑硬件或改变数据/验收。

复算要求对应e87529c2工具及封存输入；命令（只读实验结果并写新分析目录，不操作设备）：
python3 artifacts/ws63-audio/cancel-source-hardware-20261121-r2/review.py artifacts/ws63-audio/<新的复算目录>。
下一回到已有source/Host接手→native窗口的实际预算和正式协议：先核查1061下交拒绝，
不通过扩大cache/credit、移动r1或放宽本地2ms门槛掩盖。旧CANCEL记录保留作为故障支线，
不要求等待再次出现才推进。RF309临时应用授权仍待答，正常IOB RF/IQ/同包关联本批均0；
E310保持上轮已恢复生产状态。高格式低时延/AUTO及全部M0～M5仍ACTIVE、未完成。

## 2026-11-21 upstream first-LATE queue and native clock observation

Current source base321824a6, original G301 RX0 and latest LATE81 remain open.
Previous turn was progress (new task-fault metadata,SDK/hardware/readback/seal),
not a wait or acceptance. Current only foreign modifications are .gitignore and
20 untracked iso_probe files. No active experiment/build/device owner found.

Direct pinned evidence under abi-late-upstream-20261121-r1/: original Controller
017a773c...6ddc7f, ROM22d92fbb...75f39db, actual5e node2 ELF b8c7fd64...eddca9f.
- gle_isr reads queue word0, requires bit31, extracts bits30:25 as dispatch type;
  advances/clears entry only after the callback returns. Type7 is not generated
  by the public core no-RX timeout or our Host observer. Its upstream cause is
  still unknown, not automatically RF/CRC/MIC or CPU lateness.
- evt_prog_init registers types6/7/8/9 to evt_prog_finish_eeq_isr_ram; ROM139302
  uses original match/pop, copies node info through139eee, calls selected task
  callback at13932e and resumes at139330. IOB dispatch tail-jumps type7 to late.
- get_info copies node+12->info0,+20->info4,+24->event,+26->fine. It does not
  supply actual callback CPU time. Original matching compares queue byte2 with
  low8 of task+4 label; its first full match also compares queue byte1 with
  node+16 low8, with later fallback paths. Do not conflate info4 with node16.
- ROM13fba0 sets GLE IRQ head=EM_BASE+g_em_gle_int_queue_offset and capacity=
  g_em_gle_int_queue_cnt. Successful AP1 read of ONLY8B fixed metadata at182800
  found head49011090,index9,capacity16,CPU running before/after. Earlier direct
  AP0 read failed while running; log preserved, no halt/reset/write followed.
  This establishes EM allocation, not a captured LATE queue event. Initial
  uncommitted SRAM-only observation assumption was corrected BEFORE SDK/flash.

Implementation is default-OFF --native-event-source, requires existing5e
fault-live BODY/strict RX Controller clock owner. No second data path. First
owned LATE only copies info0/info4/event/fine/native caller PC, exact parent/
installation/handle/role, native task label and current live ISR queue words.
Native caller must be139330 before following the queue. Validate exact EM
start/count against configured allocator, entire span against g_em_size,4B
alignment and index<capacity; read two volatile32-bit WORDS (8 bytes total).
No control-register read, IRQ queue modification, descriptor clearing, native
clock request, allocation, ISR print or application callback. Existing first
anomaly joins only exact parent/installation/event; otherwise explicit joined0.
All getter/queue failures remain evidence failures and never change media result.

The old exact-PC native gle_isr clock wrapper already brackets ONE original
radio read with TCXO. Copy those existing raw arguments into one32B-or-smaller
boot-lifetime stamp under its existing IRQ exclusion; retain even wide/invalid
pairs, not a usable clock-provider replacement. First LATE adds one TCXO read
for adapter observation. The last native entry bracket is NOT an exact callback
entry time; elapsed includes IRQ/queue processing and preemption. No cross-end
subtraction, physical error bound, air-time or cause conclusion follows. The
original native unbounded latch itself is unchanged. Added diagnostic work may
affect later events; no zero-overhead claim. First-failure records are bounded,
immutable until native slot reuse, same Host getter/retirement outlet as before.
Old NATIVE_EVENT_ANOMALY/CONTEXT and all-normal FAIL stay unchanged. New optional
NATIVE_EVENT_SOURCE v1 has independently typed paired manifest admission.

Software evidence event-source-20261121-r1:4 actual C clang22 ASan/UBSan/LSan
checks pass (existing native config/clock regressions plus exact first-LATE
identity and resident clock copy). Native IRQ/queue allocation/original callback
and clock arguments are modeled, not silicon. Negative caller/pointer/index/
capacity/valid-bit, missing clock, wrong task/generation, retirement and frozen
record tests execute real adapter C. Native clock getter separately exercises
actual LLCP/clock wrapper; no extra original clock/TCXO reads,wide1001us retained.
24 Python checks pass including strict complete-line/duplicate/typed revision,
raw queue type/label, old owner and wide-bracket evidence. Initial test fixture
used abbreviated serials/provider0 and parser accepted incomplete EOF; corrected
without changing media checks, failures retained in tools.log/tools-final.log.

Reproduce (no device): same /tmp/ws63-fault-live-clang sanitized CMake; targets
test_native_event_source,test_native_controller_clock_source,test_native_event_owner,
test_native_controller_clock. ctest -R 'native_first_LATE_live_queue_and_clock_identity|native_controller_irq_clock_resident_copy|native_actual_eeq_receipts_and_owner_fences|native_controller_clock_copy_owner_reference_age'.
PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_event_source test_native_event_anomaly test_fault_live_evidence test_controller_clock_evidence
SDK adds only --native-event-source to frozen fault-live argv. New final-ELF
audit checks sized actual capture/getters/reporter, original callback and one
rare TCXO read/no new radio request plus pinned ROM return instruction. Not
whole CFG,WCET or hardware path proof. Target SDK and fixed hardware still NOT
executed at this source milestone. Next build/measure/freeze finite two-role
normal320B/10ms run with all existing parameters; stop first safety/native fault
and preserve every round. Keep original RX0,LATE/UNKNOWN/quality and M0-M5 active.

Target freeze5ae27f4a (two SDKs actually built): same prior5e command plus
only --native-event-source. Both9 selected source/ROM link checks and all
existing build audits pass. Target static new event_sources176B+irq_clock32B
=208B; selected audio SRAM inputs161604B (not full device RAM/heap/EM). Frames
capture32/getter32/clock-copy16/retired reporter208B; OPEN selected2912B and
8KiB Host stack unchanged. Not an IRQ/context/ROM/whole-program peak bound.
SDK-final-ELF.json,manifests,map/.su/linked audits under event-source-20261121-r1.
Signed1:3573d9a43fea7966a4a51a84a09e74fe7c72dfbccb1a3d92d78f86351c9b0232
Signed2:5dba6742707251599a2ad3f5e784d7a0d5992fad8b553c011042c16823689515.

configs/pcm-native-event-source.json freezes NEW distinct two-role run: first
G301/T305 then G305/T301,each nominal2x3s source/40s UART observer,0 retries,
no RF or breakpoint. Source completion spans reported from each actual cycle.
Stop all later rounds on first prehost/core/native/map/content/MCS/resource
failure,including a well-captured LATE. No trigger in two rounds is unexercised,
not a reason to repeat. Old gate and FAILs retained. Existing current5e ELFs/
flash receipts preflight both301/305 quiet,crypto workers retired,CPUs resumed.
309/E310 not used. Next immediately authorized application flash via existing
serial_flash and original periodic control_campaign,then both resource reads
before interpretation; hardware NOT yet run at freeze. Original RX0/LATE,
formal loss/UNKNOWN/zero/timing/STOP safety and high-target/AUTO/M0-M5 ACTIVE.

2026-11-21 fixed source-observer hardware actually completed2/2 (zero retries):
  Source5ae27f4a,freeze4cf8893a. G301/T305 then G305/T301,each two nominal3s
  streams/40s observer. All four original safety/owner/map/crypto/retirement
  receipts pass,but original quality FAILs remain; frozen tool counts are recorded
  per campaign in hardware-summary.json. Both frozen readers replay exactly.
  2558 native events normal,LATE/SKET/CANCEL0; four NATIVE_EVENT_SOURCE records
  explicitly valid0. No core FAULT or FAULT_LIVE snapshot. Positive first-LATE
  source path and original G301 generation2 RX0 remain UNEXERCISED/UNRESOLVED.
  Do not append identical trials merely to seek a trigger or clean quality.

  Per local source first-last,8 segments:2.989688/2.989961s(T305),3.051248/
  3.040720s(G301),2.990613/2.989943s(T301),3.039899/3.030304s(G305);40s only
  UART observation. Source generated counts differ from accepted submits and
  include source skips: preserve each CYCLE_SOURCE and END separately.
  Formal1327=consumed1320+normal STOP-tail cancellation7;zero1052 independent.
  Formal bad/duplicates/ISR counters0;32 formal callback samples independently
  reconstructed as320B PCM ramp and CRC matched,not fullRF or MIC verification.
  Public2407=1395UNCONFIRMED+990expired+22other failed,completed/cancelled0.
  Native submitted/programmed/returned/collected1395,not air success. All pools/
  queues/TXPD/buffers0,credit2,workers retired/CPUs resumed. Native RX FIFO
  high1/full0 on all4 observations,not explanation of old Gfull18. Normal
  STOP/START/RELEASE observed per role; automatic fault recovery NOT exercised.
  Observed Host peaks G3912B,T3780/3748B of8192,overflow0; first-LATE/capture
  exception paths unmeasured,not complete peak bound. No RF/CRC/unique joins.

  Evidence event-source-20261121-r1/hardware-summary.json, original-replay-01/02,
  independent-review.log, selected UART, round/review/terminal-state, SDK-final-
  ELF.json; source/header/driver identities in each campaign/flash receipt.
  CurrentT301node1/G305node2 applications independently AP1 read[230000,3d9000)
  match signed candidate+erased padding,CPUs remained running;309/E310 untouched.
  ReadbackSHA301938080ced105689cca0c2a9047e9df721c25d18e73aef5a30142a24ea38284b9,
  30539528da40d828927e2bde2cbadb283471b27fe9870861f804d901e611b0f22f2.
  Do not rewrite old reader installed_image_proven=false; this is separate proof.
  Sealed2546 files/246521564B,indexc0e3a510bcfa0faa80891f8ad8f4477073ed53fcb79c71da0a390c0437f3c509,
  sums82d1c2d094ec3f23d58883e5b8499a7b2594a3880506f318b5824ebe8a2263c4,
  independent second pass0. Post-seal timing-frontier summary explicitly binds
  that index instead of changing sealed inputs. All high-target/AUTO/M0-M5 active.

  Next safe work: retain this observer for subsequent REQUIRED protocol tests,
  not another unchanged LATE campaign. Prioritise existing per-stream source/
  receipt/frontier and completion supply evidence for poor formal delivery:
  public TX_EXPIRED combines core-final-deadline and backend collection-window
  TIMEOUT. Native final-deadline reject counter0 does NOT exclude collection
  lateness; native credit-reject0 does NOT exclude upstream waiting. Last-stream
  job observed max7.606..14.523ms versus declared3ms,wall time includes IRQ/
  waiting,not pureCPU/WCET. Need correct reason/phase classification before
  strategy changes; do not widen window/cache/credit/r1 or retag UNCONFIRMED.
  Secure periodic BODY automatic recovery also remains a concrete SDK entry
  gap: current builder excludes pcm_recovery with secure/BODY and existing
  recovery loop is separate. SDK guard alone is not a hardware limitation;
  require full new-generation crypto/native/resource retirement before enabling,
  not just removal of that guard. No protocol capability or recovery passed here.


## 2026-11-21 首个LATE live EEQ来源正向硬件证据（954af78b）

source5ae的event-source观测代码未改，本次只增加native发送窗口拒绝counter；实际
生产C/H差异限native_tx.c/.h与session退休报告，见tx-window-20261121-r1源身份。
固定2轮执行到第1轮G301/T305，在G301原all-normal FAIL后停后续角色，0重试。
G fence633 NORMAL+2 LATE+2 CANCEL=next/settled637，fault/pending/completed0；
T637全normal。第一异常event80/group80、seen2/omitted1。故第二个LATE具体现场仍缺。

第一LATE实际记录：parent1/installation1/handle1/role0/event80/fine0，
info0=59620、info4=1000、caller=0x139330（已固定ROM实际任务callback返回地址）；
EEQ index9/capacity16，word0=0x8e01e4e5，word1=0x3003f601，label1，queue_result0；
valid1/joined1。原判别器确认valid bit/type7/label与exact callback owner匹配；不是
普通native错包状态或其他板的RF。未写队列/ACK、没有新增latch/ISR print/应用调用。

既有ISR clock记录seq1261/coarse59621，TCXO before7199478/after7199482、adapter
capture7199538（均该板本地）。因此记录区间4us、after到capture56us，coarse相对
scheduled info0差1tick。这不是精确callback入口、完整CPU耗时、物理误差上界或
“确定晚125us”；coarse相位、IRQ驻留/任务调度、上游选择/节点匹配仍须核查。
当前只证明这次type7来源在场、既有clock这次短区间有效，不证明所有LATE根因，
不按这组时刻推算跨板时延，也不把type7自动命名无线故障。

last-program snapshot匹配event80，map revision2/effective57440、reference228、
age1410us、lease_sequence2/held1/intent1。它是原program快照，不是callback时刻
live map；不能凭此与T对齐或归因map不一致。两端首8live map/正常协商观察通过，
不代替event80实际信道或完整空口证据。

CANCEL2是event206/group206和266/group266，info_word0=69700/74500、env80=0；
两条有界program记录完整，RAM enqueue来源seen0，原分类均UNKNOWN，既有工具
不将未覆盖的ROM内部调用伪造为已捕获。与event80不是同一身份，不能合并成原因链。
此次没有CORE_FAULT，两端两段正式PCM均非0；旧gen2 G301 RX0仍未复现/关闭。

原始control-tx-window-01-g301-20261121-r1及tx-window-20261121-r1保存完整UART、
冻结工具逐字段重放、actual ELF/ROM身份、positive record与首异常/取消输出。
16个正式回调CRC匹配；709正式、698消费、11 STOP取消、480补零；资源安全退休，
原质量FAIL与native安全门禁FAIL均保持。RF包/CRC/唯一TX-RF-RX关联本批均0。
后续先复核此exact EEQ/ROM matcher和调度时间，再安排新有区分度工作；不追加同
固件短测、不重启已停止的两轮矩阵，不让该支线阻止其它协议闭环。

本节点2332输入封存见tx-window-20261121-r1/seal-r2，索引SHA
2b442c3f0f432157c1de6a71edef729d2956a30fa5b9137002f1334c273449c7，二次核验全部匹配。
装机AP1完整应用独立读回匹配且CPU运行；详细哈希/实际源时长/未知项见
source-host-job-budget.md末节。封存后保留原FAIL和第2轮未执行状态，不将正向观测
描述成LATE根因修复、双角色本批通过或完整PCM目标完成。


## 2026-11-21 更新首事件与LATE的精确同一身份

继续15f3ce506，未活动实验，未修改原dirty文件。对954封存UART追加只读关联，
第一次LATE group/event80 = 第二笔0x25/26更新的origin80/last_old79/lease2/local59620。
同一parent1/installation1/handle1/roleG，snapshot lease2/held1；不是只按邻近时间。
旧fault-live轮的first LATE event81也对应第二笔更新的first event81，但不能由两个
有限样本推出全部LATE同根因。CANCEL206/266与这些身份不同，仍单列UNKNOWN。
直接行和原SHA/封存绑定在period-cost-20261121-r1/prior-observation.json。

原period_install的programmed_us取自最后检查完成、CPU period字段写入之前；其后
还要执行字段复核、正常map选择/读回和原厂native start callback。原厂callback返回
之后还有wrapper观测；最终evt_prog_push_eeq是在wrapper返回后才执行。
因此原IOB_UPDATE_NATIVE.verified是配置/原厂准备回读，不是EEQ按期commit或空口成功。
原type7 entry最低8位和word1仍未知；不得因0xe5与后来的coarse低8恰好一致而命名。
ROM/本机库/参考研究的合法字段范围与原hash已复用，不复制其它芯片字段。

新增默认OFF --native-period-cost，严格要求当前event-source及正常BODY media更新。
只在同一原生status内保存first effective event的五个有界任务/IRQ墙钟采样：安装入口、
安装返回、原厂准备入口/返回、wrapper返回。五次额外TCXO及有界owner复核会扰动
该临界路径；不宣称纯CPU/最坏界，不新增radio latch、任务、PCM池或ISR输出。
普通事件不采样。原programmed_us/返回值/guard/安全、map、旧EEQ前缀、cipher/PID/
资源检查及实际native调用均不变。marker不完整/时钟反向置invalid，不改协议结果。

仅两条既有transaction退休报告增加IOB_UPDATE_COST v1，显式parent/child/installation/
handle/lease/full update origin(event借现有APPLIED关联)、tick/fine及阶段mask。
原有行不改，不能将wrapper返回当EEQ commit。状态只随同一已拥有transaction清除，
重入/复用不得补造旧阶段；guard失败仅保留已到入口，取消且未START没有cost采样。
封存/新SDK各自版本分离。TRANSPORT版本双端显式匹配，旧版本不增加新结果字段。

复用event_fence_evidence.period_cost与既有update/native/anomaly解析：逐个目标的五段
时间按原顺序、不跨代次或16-bit回绕误关联；scope/版本/缺行/截断/重复/非法字段拒绝。
新结果只用于原有证据完整性，不放宽all-normal/媒体/内容/资源门槛，root_cause_proven
和full_acceptance始终false。实际SDK审查唯一TCXO helper、1个install及4个wrapper
mark调用点、原厂callback保留和退休输出；仅选定FUNC边，不是全调用图/WCET证明。

软件复现（不接触设备）：
 cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-fault-live-clang
 cmake --build /tmp/ws63-fault-live-clang --target test_native_period_cost test_native_period_install -j4
 ctest --test-dir /tmp/ws63-fault-live-clang -R '^native_update_target_cost_|^native_period_effective_program_' --output-on-failure
 PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_event_source test_pcm_profile test_service_timing_evidence test_empty_update_evidence test_control_campaign test_stack_audit
五个新实际C边界模型和29个原有回归=34/34 ASan/UBSan/默认LSan通过。时钟、原厂
callback/Controller/allocator仍为原fixture，不冒充真实ROM/无线。新Python的首次运行
误把既有capture_profile的tuple当dict，失败r2保留；修正测试调用契约，不放宽生产检查。
SDK/栈/两板结果另录。原954矩阵保持停测，不继续其未执行role；新候选冻结后新建
两角色各一轮、0重试/首安全失败停止，仍两段名义3s源，40s只作UART观察，不改cache/
r1/2ms/credit/PHY或控制phase选择。本次不是性能优化或完整goal完成。

软件小里程碑：168项相关Python测试通过，含混合版本/错owner/lease/event/时刻/错返回/
缺重复截断、16bit同值但global group不同，以及链接假符号/多时钟/打印/缺调用反例。
当前仍无新SDK或硬件结果；原始输出period-cost-{host,tools,build,configure}-20261121-*。

SDK r1停在新增链接审查，未烧录：GCC把wrapper的四次mark合并为本地2/3指令片段
（可从第二条进入以保留a2），旧直接site计数只有1。实际指令独立重读确认四个
li a1,1..4与对应返回JAL、片段只搬运参数/尾跳marker、阶段2<原厂callback<阶段3。
审计扩展仅接受这类完整直线片段；错a1、片段中JAL破坏返回、缺edge、伪数据、额外
时钟/打印均拒绝。新增r1-actual-shared-thunk-audit.json全部见证通过；不改固件C、
不跳过检查。r1失败与r5/r6工具日志保留；下一r2两SDK完整审计后才冻结。

73085dbb两SDK冻结：唯一新增--native-period-cost，其余参数与954逐项相同；实际生产
C/H变化仅native_iob_config.c/.h和service_update.c，加统一component宏控制私有status
布局。两份SDK通过82项原有/新增链接审查，Controller/Host所有ar成员载荷保持一致，
各最终ELF/签名/包哈希和完整命令见period-cost-20261121-r1/SDK-final-ELF.json及builds。
node1 sign04427fb82753504363aafebee06806dcea0eb44679d6897bbc9821bc3c09db40；
node2 sign1ba7eef25daab68f0455a3cf3bf56d0a2421c61f77e2387053844a101eb7f0f4。
组件SRAM输入161716→161996（+280，现有status多份复制），不是全机RAM；OPEN所选
2912保持，period_install128/start_cb208/update_report144入口不增，新增marker32B。
保留8KiB/7KiB工程策略和未知ROM/IRQ/context峰值，当前尚无新板端水位。
固定pcm-period-cost.json：G301/T305再G305/T301各一轮，2×名义3s源/端、40s仅观察，
0重试/首原安全门禁失败收双端资源后停；这不是恢复已停止的954矩阵或性能比较。
当前954 G301/node2 T305/node1静止、资源0/CPU恢复的fresh preflight已保存，309/E310
不操作。本段冻结时尚未烧录，实际结果另录，所有原门槛和完整goal保持。


### 73085dbb固定两角色实板完成：首次新事件准备预算接近1ms

按9f118ac2固定2/2执行，0重试；第1轮G301/T305的原生事件全normal，第2轮G305/T301
G侧LATE3，首事件40，原all-normal/总质量FAIL保持，不追加轮次。两端成本元数据
均完整、mask31/invalid0、callback_irq1；正式方法/正常更新/安装读回、生命周期及
资源独立检查通过，不改写LATE失败。32条有界正式回调CRC独立重生匹配。

|角色/板号、更新|安装us|正常map等pre-native us|原厂prepare us|返回检查us|总墙钟us|
|T305,1|435|165|125|115|840|
|T305,2|451|165|130|106|852|
|G301,1|414|166|269|123|972|
|G301,2|407|161|266|123|957|
|T301,1|455|175|280|115|1025|
|T301,2|418|179|270|113|980|
|G305,1|422|178|269|140|1009|
|G305,2|421|182|266|125|994|

五个新增TCXO和owner复核成本在数值中，未扣除。callback_irq1是实际中断上下文，
不由MIE锁推定；这仍是有限墙钟，非WCET/纯CPU或全路径误差界。该计时不包括随后
ROM EEQ push/寄存器commit，不能将wrapper终点误标“空口已发”。

G305的first LATE与首笔更新origin/event40、lease1、local56101/fine0精确相同。
install entry6758478、programmed6758881、native entry6759078、native return6759347、
wrapper return6759487；后续原ISR clock6759775..6759780/coarse56102，adapter观察
6759831。344us是wrapper返回到adapter观测的本板间隔，非硬件生成时间。raw EEQ
仍type7、owner/label一致；低位/word1不命名。第一次+125us相位更新也LATE，所以
“只有第二笔-125us提前造成”的必要原因假设不成立；不是已证明的根因。

公开2411，正式1485=消费1476+STOP取消9，补零894，bad/duplicate/ISR应用错误0。
实际每段源首末跨度保存在hardware-summary，40s只观察，非持续业务。所有检查资源
归零、credit2、worker退休、CPU恢复；Host有限峰3748/3912/3700/3912（8192、溢出0）。
当前T301/node1/G305/node2；AP1整段独立读回候选+填充匹配，CPU始终running。
RF包/CRC/唯一关联本批0。旧gen2 RX0、安全/恢复、AUTO、高格式低时延、普通SLE/
第三方/长测均未通过，本次不扩大支持能力或完成完整goal。

原始目录period-cost-20261121-r1、control/flash-period-cost-*；每轮双端snapshot在
postflight-01/02，原冻结observer重放逐字段相同。SDK/C/脚本/实际配置/固件及回读
哈希均保存，legacy-reader-replay-r2为旧954结果完全相同；初次直接比较Python tuple
与JSON list失败保留，比较完整序列化报告后无任何字段差异，不放宽旧判据。

下一已有证据支持的最小优化：period_install在同一IRQ排除区内、最终guard后读取
一次primary scheduler view，经过只读TCXO/PHY检查和CPU period赋值后又经period_fields
重复遍历同一只读primary list。可在本次调用内复用已验证view并重新执行全部字段/
SED identity条件；原厂callback之后的fresh read必须保留。不能跨调用缓存，也不能
删除动态parent/security/resource/time/old-EEQ检查或移动deadline。优化收益与是否
消除LATE均待新证据，不能凭减少一次查表宣布问题解决。

封存：2450输入/245787293B，period-cost-20261121-r1/seal逐文件二次SHA校验全部匹配；
索引SHA a9130ea2407ab6a082436cb32dce2db04d129102fc026ba9a32d1394d0923ab2。
实际8段源跨度2.987417～3.040603s，当前301/305 AP1整应用读回SHA分别
6f6270f5a1269ba2834445e3abf402150182e7247ec6020dae98bb7b8f112b31、
1f2bfab39000b1ced11c6bf5ffb013f9b9f56199d0e5869a456d379e50bd78bd，均匹配已冻结候选
和擦除填充，首尾CPU running。封存只证明列举输入完整性，不授予原FAIL通过。

## 2026-11-21 同调用调度视图复用：首次新事件安装去一次CPU链表读取

承接6795fc6f的407～455us安装墙钟，不以观测最大值当上界。仅修改
ws63_native_iob_config.c：把原period_fields的完整判据提取period_view_fields；
period_install使用同次最终guard后成功读出的v，写CPU period后执行同一判据和
fresh period_identity/PHY/SED读取。period_programmed仍经period_fields重新遍历
primary软件调度表，原厂native callback后的状态不能沿用先前v。

复用边界：外层START IRQ排除仍持有。v来自post-guard、post-crypto、post-old-EEQ、
post-time检查的ws63_native_schedule_read。此后无应用/native writer调用，只调用
原TCXO getter、PHY/SED/scalar getter和本owner的CPU period/phase/status写入。
ws63_native_scheduler.c/read_locked遍历CPU SRAM g_es_env+32，不是异步硬件寄存器。
不跨调用存储view，不在guard之前缓存，不改变任何predicate、返回/清退语义、时间
点或deadline。后续若插入可重入writer/解IRQ操作必须重新取得v，不能机械沿用本优化。

证据period-view-20261121-r1/tcxo-{ROM,HAL-ROM}.asm钉住既有ROM SHA22d92f...，
uapi_tcxo_get_us 10d34a→10d2f4取得计数、10d4a8取得除数；count经原函数表间接调用
HAL getter，正常v150 getter10d42c只刷新/轮询TCXO并10d488读取计数，不写调度表。
这不是完整ROM/异常回调无副作用证明，不把源码getter当所有未知运行配置的验证；
保持原版本/固定Controller接入与全部IRQ/身份约束。原厂callback之后必须fresh read
也是为不将opaque外部调用错误纳入这个局部无writer范围。

实际C/原scheduler适配组合：normal和phase在首事件从before_native=2/after_native=1
变为1/1。fixture仅统计原list_locate调用；不往生产数据面加计数/日志。新增native
回调隐藏primary项和改period两类反例，均在NATIVE_FIELDS拒绝，并走原END/destroy
后安全释放，证明没有把pre-native快照误用到回调后。原read-expire/read-clockback、
reentrant guard/destroy/security/parent/stop/nonce/old-EEQ/cancel/repeat/16及30bit回绕
保持，未删除重验证。38项选定和1626项完整实际C回归（clang ASan/UBSan/default
LSan）通过；时钟、allocator、Controller/originalcallback仍为fixture，不是硬件。
原baseline/candidate stdout、完整命令/日志/source SHA见period-view-20261121-r1。

本节点尚未SDK/烧录或证明LATE根因消除，旧LATE/第二代RX0/正式交付缺口不结案。
下一构建同baseline双SDK，保留五mark observer及其扰动，固定两角色各一轮、两段
名义3s、40s仅UART观察、0重试/原安全门禁首失败停。与上一批只作有限描述对照，
非随机配对性能结论；不改BODY/align4/EM保护、cache/r1/2ms/credit或无线参数。

254ba9b2双SDK构建成功，各82项既有/新增链接审查通过。生产C/H相对73085dbb仅
native_iob_config.c变化，完整build argv相同；Controller/Host ar各成员载荷一致。
组件SRAM输入161996B不变，所选OPEN2912B，period_install128/start_cb208/report144
入口不变，新共用predicate16、fresh period_fields80；不把它们当IRQ/ROM/context全峰。
actual-view-reuse-links.json在两ELF的sized FUNC中核实安装只读一次、共用完整判据、
原厂之后仍fresh read。node1 sign4614f6c79de01dca4183658ef8a6a3a10c625fdc72b1e422ed0c7c7645823af4；
node2 sign084ea8f3398007a24943b0d9b8fc1f6ff66095e8e6357904ea34c2c54a4b3c02。
配置pcm-period-view.json冻结G301/T305再G305/T301各一轮、0重试/首原安全FAIL停止，
两段名义3s源/端、40s仅观察，保持全部原无线/媒体/生命周期参数和五mark观测成本。
当前fresh preflight双端资源静止/CPU恢复，具备立即烧写条件；此段尚非硬件结果，
旧RX0/LATE/质量FAIL及完整goal不变。全部输入/命令见period-view-20261121-r1。


### 254ba9b2实板：重复读取已减少，LATE根因未关闭

按616c8f2e固定矩阵执行首轮G301/T305，0重试；G301 LATE1触发原all-normal门禁，
第2轮交换角色保持未执行，不追加尝试。原control-result质量FAIL保留，122冻结
observer文件哈希匹配且完整重放逐字段相同。资源回收、两笔正常0x25/26实际安装/
读回、首事件live map、正式方法、STOP/允许的reSTART/RELEASE等既有独立检查通过；
无新CORE_FAULT。旧第二代G301 RX0本轮未复现，不等于根因修复。

|角色、更新|安装us|pre-native us|原厂prepare us|返回检查us|总墙钟us|
|T305,1|381|164|150|127|822|
|T305,2|408|160|297|165|1030|
|G301,1|376|150|274|129|929|
|G301,2|434|141|155|116|846|

与上一批同角色对应更新的安装差为-54/-43/-38/+27us、总墙钟差-18/+178/-43/-111us。
这是不同时间的有限描述对照，不是随机/配对统计，不能声称稳定降低总耗时，更不能
凭其中三个更短数值判根因解决。五个新增TCXO marker成本仍计入，非纯CPU/WCET。
回调后fresh read和原guard均保留，单调用CPU视图复用没有扩大能力或移动时刻。

G301首次LATE与首笔更新origin/group/event42、parent1/installation1/handle1、lease1、
local56901/fine0精确匹配，继续否定“只在第二笔负相位才发生”的必要原因假设。
安装入口6858388→programmed6858741→安装返回6858764→native入口6858914→
native返回6859188→wrapper返回6859317。其后原IRQ clock6859559..6859563/coarse56902，
adapter capture6859603，差286us仅为本板wrapper返回到观测，非硬件生成时间。
原type7现场raw0=0x8e014546/raw1=0x3003f601、label1/cap16/index0、caller0x139330。
低8位/word1继续未知，coarse差1不是已校准“晚125us”。

实际SDK evt_prog_program_eeq（14eae8）单EEQ分支在task callback JALR返回0之后才
调用ROM evt_prog_push_eeq（139104）；其内部em_wr后仍有list_insert_back/寄存器路径。
因此当前最后marker不包含真实EEQ提交窗口。下一根因判别应针对这个已定位边界，
复用已有精确task/event身份确认准备到实际安装的时间/顺序，不重跑不变固件碰碰运气，
不把完整参考芯片逆向或不断追加主机模型作为当前PCM主线的长期前置。

本轮公开1208=UNCONFIRMED688+EXPIRED520；688 native已安全退休/回收，不等于688
空口成功。正式657=数字消费656+STOP本地取消1，补零532，bad/duplicate/ISR应用错误0。
16有界正式callback样本CRC独立重生匹配；它不是全部载荷/线上封装/MIC的独立证明。
发送窗口拒绝T52/G302与最终public过期分开，UNKNOWN/空口结果不得由计数差命名。
四段源首末跨度T 2.988607/2.989943s、G 3.059907/3.039917s；40s只是观察窗口。
资源字段最终0、credit2、worker退休、Host栈峰T3608/G3912B（8KiB、溢出0）。

当前G301/node2和T305/node1保留254候选；AP1[230000,3d9000)不暂停读回均匹配签名
镜像+擦除填充，首尾CPU running，SHA分别
42fd130a3c65f4c05a22bea054f7871e42846e7aadaf9874f554f38821e3637d、
115813d3afb6f377cd4adc72508994547646927f2314b35ae3a2b556234fcb91。
309/E310/LA/ES8311本批未操作，RF捕获/CRC/唯一TX-RF-RX关联0。未用模型代替实板，
也未用本次实板代替标准唯一封装、第三方互通或高配置验收。

period-view-20261121-r1保存命令、固件、UART、资源/读回、原observer完整重放及
finite-cost-comparison（非性能保证）。2290输入/240584625B二次SHA全部匹配；索引
SHA e6497a5c5bf7fba991f528e5c8d19d0a10b9828f6dfa916866a06a64261072f4。
这只证明列举输入完整性。保留全部原FAIL和未执行role；LATE、旧第二代RX0、标准
封装同包/唯一责任、UNKNOWN/补零/Host迟到、校准E2E、安全BODY恢复、AUTO、普通
SLE、高格式低时延、第三方与长测均继续未完成。完整M0～M5 goal保持ACTIVE。

## 2026-11-21 计时v2：接通原厂EEQ push返回及6字节实际读回

承接19a2a088，未活动实验，保留原dirty文件。当前Controller017a773c...和ROM22d92f...
已重新核对SHA；eeq-push-20261121-r1保存原evt_prog_ram对象/重定位、ROM139104..139200
及入口/调度刷新反汇编。精确RAM UND调用为es_prog_multi_eeq+0x8a和
 evt_prog_program_eeq+0xf8；后者单EEQ在IOB START callback返回0后才调用push。
prepare_overlay在原副本上只重命名这两处UND目标，和旧cancel alias组合，原库不改。
ROM内部其它调用不在观察范围，不声称全Controller截获。

实际ROM139104读取node+16低8写EEQ byte1，node+28低7写byte0，SED偏移按
 g_em_comm_sed_offset+196*lhu(env+4)，末word来自config+27低2/config+32低4。
写6字节EM后list_insert_back，queue+13=(old+1)%queue+12，再走49000444寄存器RMW。
该6字节是本机EEQ控制项，不是标准同步封装、PCM头或空口载荷。config EE2时实际
es_refresh_clkn_and_usoffset把node+12低27位复制到+16、fine写+28；不套用参考芯片单位。
info0来自node12，EEQ使用node16，先核对两者，不能继续混名。node20含义不强命名。

复用默认OFF --native-period-cost，显式版本从1到2：五个旧mark和原行保持，加一
次原ROM push返回后TCXO，仅同一generation/installation/lease、完整groups_completed
和event/localtick/fine的首个新事件。保存node/config指针值、12/16/20/28原值、SED
index/base、合法EM内6B、queue容量/前后index和原寄存器读回。非匹配事件无额外时钟，
仍增加薄wrapper/owner检查；此成本必须纳入实际硬件观察，不能称零开销。
原函数参数不变且转发一次，恢复incoming IRQ状态后才调用原函数，不扩展其锁范围。
无新radio latch、队列、PCM池、任务、ISR输出或应用回调；不修改deadline/phase/
cache/r1/2ms/credit/PHY。观察失败只置invalid，不改原协议结果。固定槽重复显式
overflow、首次记录保留，回收后的原两条transaction报告输出IOB_UPDATE_EEQ。

return_us是原函数返回后TCXO读完成的观测点，不是瞬时寄存器提交、更不是RF时刻；
包括新增observer成本。EM/control读取稍后发生，硬件可能已前进，不把未知bit7等
命名成成功/失败。工具仅检查已核实字段及原队列推进、所有者、次序、完整性；
旧质量/all-normal/M0～M5全部不变。version1原日志完整序列化报告重放与原FAIL完全相同；
version2缺失/重复/截断/错误owner/时刻/读回/overflow不通过，新行不能假报成v1。

实际C+原scheduler适配fixture已验证normal/phase、非目标、重复、容量非法、index异常、
时钟反向及原guard/cancel/retirement路径；ROM写EM/原函数回调仍fixture，不能当ROM
指令执行或真实硬件。所选43项、全1631项clang ASan/UBSan/defaultLSan通过，178工具
测试通过，含实际原archive与cancel改名叠加；所有原始日志在eeq-push-20261121-r1。
下一双SDK实际指令/栈审查后立即冻结两角色各1轮（两段名义3s、40s仅观察、0重试/
首原安全FAIL停），不重跑已停止的view矩阵。当前尚无本v2新SDK或实板结果，根因/
质量/完整goal均未完成，不修改无线来使本观察通过。

7c1dd1f6的双SDK已实际构建并通过原82份链接审查（计时审查新增原ROM单次delegate/
单次post-push TCXO/无打印分配radio调用）。首次冻结停在工具通用TRANSPORT_REVISIONS
仍只准0/1，虽专用parser已有v2；SDK未烧录，失败日志SDK-freeze-review-r1-failure
保留。仅给native_period_cost_version显式加2，仍要求双端相同整数、v1/v2混合/布尔/
未知3拒绝，其它字段版本集合不变；新增both-v2正例和混合/错误版本反例。178工具
测试再次通过。没有改固件C或SDK产物来匹配工具，仍冻结源7c的原ELF/签名，工具
修复作为另一个提交钉住；不重复已完成SDK，也不放宽原媒体/native/安全门槛。

v2双SDK正式冻结（固件源7c1dd1f6、工具修复a2691f64）。每份82项原/新增链接审查通过，
实际强wrapper只有一次原ROM139104调用、前面已恢复incoming IRQ，三个参数来自原
保存寄存器；一处post-push TCXO，无ISR输出/分配/radio-latch。实际窗口保存为
original-call-arguments.json，非完整CFG/时间证明。相对254，Controller仅evt_prog_ram
对象两UND目标改变，旧cancel别名保留；其它成员及Host对象载荷一致。GNU ar目录/
符号索引是容器元数据，已与成员载荷分开，不能将变更索引算成所有对象变化。
组件SRAM输入162316B（+320），OPEN所选2912B不变，新增push wrapper入口48B，原
period_install128/start_cb208/report144不变；这些不机械相加为峰值，push在start_cb
返回后调用。仍无全机RAM/IRQ/ROM/context/WCET上界。
node1 sign5ea6d7871ed35e413ff5b1e94c856bd7acd112e8239916e59892011c7fe98db1；
node2 signa483ebae09f226768400642142c724b752ca04f4ef4835efac5e33c468fc977e。
两候选擦除上界仍3d9000，设备授权范围不扩展。复用pcm-period-cost.json记录v2两角色
各1轮、0重试/首原安全FAIL停；旧v1冻结仍在9f118ac23和封存artifacts，不覆写。
fresh preflight当前G301/T305旧资源0/CPU恢复；当前具备立即烧写条件。尚无本批
新实板或RF结果，下一直接执行有限正式PCM，不以更多软件模型延期。

### v2实板闭合EEQ提交边界：四个实际项正确，G首轮仍LATE1

按b4ec8e81只执行首轮G301/T305，0重试；G第二笔更新event82 LATE1触发原门禁，
第2轮未执行。T636 normal，G635 normal+1LATE；所有原FAIL保留，122冻结observer
逐文件SHA和原完整序列化重放一致。两笔正常更新/安装/readback、首事件live map、
正式方法及STOP/reSTART/RELEASE资源检查独立通过，不能将这些代替all-normal/质量。

|角色/更新|event|node12/16|node20|node28|queue index|6B EEQ|wrapper→post-push us|install→post-push us|
|T305/1|47|32080|1500|99|4→5|6350b4130e00|39|870|
|T305/2|82|34879|1500|94|10→11|5e3fb4130e00|42|887|
|G301/1|47|57781|1000|0|0→1|00b5b4130e00|30|823|
|G301/2|82|60580|1000|0|9→10|00a4b4130e00|34|1027|

四条都seen/done1、invalid/overflow0、真实callback_irq1、retired irq0；capacity16，
normal queue基址EM3584，SED base4848/index1→5044，control原值257，不赋未知位语义。
原node/config身份与完整group/installation/lease匹配，EM clock/fine/SED/type已核对。
只关闭“这四个目标是否已正确经过原push并写入所指EEQ项”的缺证据；不能证明其它
事件、精确硬件执行时刻、实际信道/空口封装/MIC或第三方互通。没有发现这四次node16
沿用旧时刻或错误SED指针；不为了利用前置区改PCM、加头或RX skip。

G第二笔入口7318182，安装返回7318609，native entry7318754/return7319033，wrapper
return7319175，原push返回后TCXO7319209。后续既有native IRQ clock7319463..7319471/
coarse60581，adapter7319518；live type7/label1、event82、local60580/fine0、caller139330
精确匹配lease2，同一EEQ index9/cap16，raw0=0x8e01a4a5/raw1=0x3003f601。
309us仅为post-push观测到adapter的本板间隔。原push硬件/链表处理在wrapper后额外
30～42us（包括observer/时钟成本），大部分已测墙钟在此前准备阶段；不能称此为
物理late误差界、纯CPU、全部延迟或因果证明。旧无该observer的LATE仍保留。

另核查原厂真正的调度提前参数：post-lifecycle AP1不暂停读取180348..18034f，双板
均06140a0105ffffff，对应cancel_margin6/process_range20/start_latency10/stop_latency1/
timer_prog_delay5。精确ELF es_finetimer_get_first_target_time的EE2分支用node12减
 g_es_start_latency；es_calc_first_allowed_ts用fresh GLE coarse加start_latency和
 timer_prog_delay。该版本SLE coarse为125us，10对应名义1250us，但这是当前配置
和程序的关系，不是每次callback实际都有1250us可用的上界/保证；该读数不冒充event82
瞬时采样。没有修改任何全局值，不能直接增大共享提前量影响其它SLE/BLE任务。

node20则在es_elt_insert_done的静态分支取configuration+36/+44的较小值（其它模式有
其它分支），当前profile的最终word20生产路径尚未完整闭合。不能因实测1000/1500
就命名成此准备提前量；已确认的IOB start主路径也
没有以info4当CPU预算。后续不得用word20做错误“1ms越界”归因。本次关闭这个混名
风险，而非宣称已证明全部native字段/调度机制。

本轮1208公开=UNCONFIRMED662+EXPIRED541+FAILED5（原结果不改，不将5归为空口错）；
662 native接受/安全退休/回收，正式625=消费624+STOP本地取消1，补零559，内容bad/
duplicate/ISR应用错误0；16个有界正式callback CRC独立重生匹配。计数闭合不等于
缺帧逐次归因，更不把UNKNOWN命名为空口丢包。四段源T2.988318/2.989986s、G3.049904/
3.029939s；40s仅观察，未达到持续业务/交付率验收。旧gen2 RX0未复现/关闭。

资源最终0/credit2/worker退休、Host峰T3608/G3912B/8192（overflow0）；当前保留
G301/node2、T305/node1的7c候选。AP1[230000,3d9000)无暂停整段读回匹配，CPU首尾
running，SHA分别a483ebae09f226768400642142c724b752ca04f4ef4835efac5e33c468fc977e、
dc8606f4027c6da55995aa2bad682fe000e304ce3d8fec8e7ea85a4da404fc3a。309/E310/LA/外设
未操作，RF包/CRC/唯一TX-RF-RX关联本批0。

eeq-push-20261121-r1保存全部实际C/工具/SDK/固件/UART/EEQ/独立重放、政策原始8B/
完整读回及命令；2332输入/241169327B二次SHA全部匹配，索引
7f5222ec4b0311d856e3dc844885cf39aaeb576ea8575942d834e19111b365a5。
封存仅是列举输入完整性，不授予原FAIL通过。后续优先减小/拆清实际prepare工作及
进入该回调前的调度等待，不继续把末端ROM push当未测黑箱、不盲增共享提前量，
不重跑不变短测。旧LATE/第二代断档、UNKNOWN/补零/Host迟到、标准空口唯一封装/
同包身份、校准E2E、安全BODY恢复、AUTO、普通SLE、高格式低时延/第三方/长测仍
未完成；完整M0～M5继续ACTIVE。

## 2026-11-21 隔离prepare SRAM代码驻留候选

承接f8cfebea，无活动实验，原dirty文件不动。当前精确ELF的12个独立prepare函数合计
6544B，均在plat_text_flash（详prepare-sram-20261121-r1/baseline-placement.json）。
不是已证明Flash导致LATE：墙钟包含原厂调用/IRQ及观测，不能把全部耗时算取指。
现用可证伪的单变量候选检验，不增全局start_latency、不改无线或媒体时间目标。

默认OFF --native-prepare-sram，仅允许现有v2 period-cost/正式BODY候选，双端显式
native_prepare_sram_version1必须匹配。沿SDK已有.patch.text.on.sram输入节和text_sram
启动复制，不改loader/linker脚本，不新增运行期代码缓存。只给iob_config、native_llcp、
iob_update_install中选定prepare函数加节属性；source-contract.json核对移除属性与
新头include后，三份生产C与f8cfebea逐字节相同。全部parent/map/security/时间/资源/
原厂callback及退休保护保持。辅助函数仍可能在Flash/ROM，不能称完整调用闭包驻RAM。

实际SDK已有text_sram位于A0c000，启动LMA在应用内；ITCM余量不足以承载整个候选，
不改TCM边界。新工具native_prepare_evidence以sized ELF FUNC/AX物理地址检查选择，
核对既有load/copy范围与heap起点，导出该节原始只读字节及选定函数hash供实板AP1
独立比对。内存里的代码正确不替代正式PCM/无线结果，链接heap arena也不是实时
可用SysHeap或完整RAM峰值。最终增量以新ELF为准，不能将旧6544B当新测预算。

主机AUDIO_NATIVE_PREP_SRAM=ON独立构建复用既有实际C模型：43 target/period加3项
map/installer/media-owner=46项ASan/UBSan/defaultLSan通过；Controller/时钟/分配器
仍为fixture，主机节名不证明芯片驻留。160工具测试含错节/错物理区/权限、缺失/重复
FUNC、ELF截断/表范围和混合元数据拒绝。原始日志在prepare-sram-20261121-r1。
当前尚无新SDK或硬件结果。下一双SDK和内存审查通过后，固定G301/T305再G305/T301
各1轮、0重试/首原安全FAIL停，两段名义3s/40s仅观察；源时长/EEQ/正式回调/消费/
补零/STOP及资源分别报告。历史7c/v1/v2失败、旧gen2 RX0及全部M0～M5保持未完成。

c2945a1a双SDK构建成功（新增placement审查、原82份链接审查通过）。实际12函数在SRAM
合计6542B，component SRAM输入162316→168858（+6542代码；可写输入不变），链接
heap arena196544→190000（对齐后减少6544）。不当作实时SysHeap/全RAM峰值。旧
OPEN所选2912B、period_install128/start_cb208/report144入口保持，未知IRQ/ROM峰值
仍保留。Controller/Host全部ar成员载荷一致，生产C/H只变3份节属性和新macro头；
完整命令、ELF/签名、静态预算见prepare-sram-20261121-r1/SDK-final-ELF.json。
新增只读验证入口native_prepare_evidence.py BUILD DUMP从新ELF重算选定函数字节，
不改ELF、不操作设备；代码外区域不作保证，输入来源/CPU状态/Flash身份另证。
161工具测试通过，包含截断/错字节/错范围拒绝和明确不覆盖的区间。SDK仍用已冻结
c294生产C，后续工具CLI未改C，无需重复已完成构建。原7c实板完整报告在当前parser
应保持原FAIL/字段不变；新实板后另录。当前fresh preflight G301/T305资源0/CPU恢复。
冻结复用pcm-period-cost.json，新两角色各1轮/0重试/首原安全FAIL停；退出后必须
实际SRAM代码比对才允许下一轮。保持320B/10ms/60ms/r1/2ms/credit2/PHY/BODY与
原启停策略不变，309/E310不操作。此时尚未烧录，不提前宣称性能或LATE修复。

## 2026-11-21 prepare SRAM候选：两角色有限实板结果

生产代码c2945a1a9540b43d724ddaa314bf9550964c98cd，冻结4b4eee21f6ceea25968f863035c51d334b70dda1。
沿用pcm-period-cost.json，执行G301/T305、G305/T301各1轮（2/2，0重试）；每端两段
名义3s源，40s只为UART观察。未追加失败重试；309/E310/逻辑分析仪/音频外设未操作。
用户已允许上述板直接烧写并保留应用，本轮最终T301/node1、G305/node2保留冻结固件。
缓存60ms、r1、本地2ms门槛、credit2、无线时隙/PHY、BODY3、align4/MIC/EM重叠、
原节点恢复和STOP策略均不变，没有增大共享start_latency。

两个原control-result.json仍为FAIL；冻结observer全部文件SHA匹配，完整JSON独立重放
逐字段相同，未改原判据。有限诊断安全检查、live map、真实更新/读回、MCS描述符、
正常STOP/reSTART/RELEASE及资源检查独立通过，不能据此把正式质量判为通过。
四端合计2546个原生事件NORMAL（第1轮633/端，第2轮640/端），LATE/SKIP/CANCEL均0、
CORE_FAULT未触发；仅是这两轮结果，不证明历史LATE根因已消除或所有故障路径通过。

8目标均由完整owner/installation/lease/event身份关联原push，实际读回clock/fine/
SED/type及queue index一致。以下本板墙钟含六个observer时钟、IRQ和等待，不是CPU/
WCET/硬件瞬时提交时间。node20仍分别G1000/T1500，不能命名为准备提前预算。

|轮/角色/更新|event|install us|pre-native us|原native us|post-native us|wrapper us|入口→post-push us|
|---|---:|---:|---:|---:|---:|---:|---:|
|1/T305/1|44|241|85|263|100|689|727|
|1/T305/2|80|252|90|268|95|705|738|
|1/G301/1|44|250|92|261|79|682|715|
|1/G301/2|80|255|87|251|98|691|730|
|2/T301/1|45|256|88|139|80|563|600|
|2/T301/2|80|250|92|125|76|543|578|
|2/G305/1|45|250|89|250|90|679|719|
|2/G305/2|80|268|83|256|95|702|745|

wrapper扣除原native段后观测418～446us，原v2首角色675～714us。相同物理角色/逻辑
更新索引的未配对对照见finite-comparison.json；事件不同，旧v2反向未执行，不能
称同包AB、因果证明或最坏时延上界。代码位置和指令/调用对齐都变化，不将收益唯一
归因Flash取指；辅助callee及原厂函数仍可能在Flash/ROM。默认OFF隔离候选不自动
升级为正式能力；8目标改善不替代持续交付率或生产不带诊断observer的后续验证。

各轮退休后均用AP1不暂停读回实际.text_sram，对12个有界FUNC的ELF字节逐一比对。
四次读回全部匹配；180348处共享策略8B均06140a0105ffffff，CPU首尾running。
地址/原始字节/独立只读工具报告在runtime-code-01/02，不以链接节名代替实机证据。
SRAM静态代码+6542B、链接heap arena少6544B，含义沿用前节，不宣称完整RAM峰值。
实测Host峰T3053620/G3013912/T3013608/G3053912B/8192、overflow0，仅覆盖有限路径。

正式接收1343=实际数字消费1333+本地STOP取消尾帧10；补零1028，内容bad/duplicate/
ISR应用回调错误0。32个有界正式callback样本独立重生PCM并校验CRC匹配，其余依赖
正式逐帧内容校验计数，不称完整无线包逐包独立解码。public2413=UNCONFIRMED1395+
EXPIRED1012+FAILED6；1395个native接受/安全退休/Host收集，credit最终2，各队列/
描述符/buffer/worker退休。空口结果仍UNCONFIRMED，资源回收不能代替对端交付。
native窗口计数receipt0/pre-copy365/post-copy9/publication10，不等于全部1012次
public过期或逐次补零归因，不将其余差额命名为空口丢包。

8段源实际生成first→last：T305 2.986964/2.991915s，G301 3.041426/2.998612s，
T301 2.989978/2.990454s，G305 3.040391/3.040727s。first/last/stop时刻及序号见
hardware-summary.json和finite-comparison.json；不能将40s观察写为持续PCM时长或
跨端直接相减时间。未证明校准E2E/100ms、稳态99.9%、高格式低时延或长测。

最终AP1非暂停整段[0x230000,0x3d9000)读回等于签名镜像加擦除padding：
T301 node1签名SHA 8f8d2084fca73ad73661cce02a2813d832d0a8d51c5aef91b15cacb853cb86ef，
整段SHA 4bbd5c7d82eed7f846988b8d725643ed425d2dadaa3710e2b6a84df3c551f48a；
G305 node2签名及整段SHA 7dae012ad6a0d172c0ae9d763d127384fcacf5910a82ce735dabf741aa028c2b。
本轮不涉及boot/calibration/NV/eFuse，CPU读回首尾running；见current-readback。

复现构建使用matrix-plan.json所指manifest完整命令，仅新增--native-prepare-sram。
实际C用AUDIO_NATIVE_PREP_SRAM=ON复用既有46项针对性ASan/UBSan/defaultLSan检查，
161工具测试、两个SDK原82份链接审查及placement审查通过；主机/SDK不作为硬件验收。
control_campaign完整命令/退出状态见round-01/02.json，实际资源/代码/Flash命令及
原始输出均保留。hardware-review.py、finite-comparison-driver.py是当轮派生脚本，
输出已封存；前者使用新建输出，不能在原证据目录直接重复执行。以下只读检查不改证据：

```
python3 tools/ws63_audio/native_prepare_evidence.py artifacts/ws63-audio/build-prepare-sram-node1-20261121-r1 artifacts/ws63-audio/prepare-sram-20261121-r1/runtime-code-02/23121301.bin
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/prepare-sram-20261121-r1/seal/input-sha256.json
```

完整冻结observer重放可用以下命令（同法替换为第1轮g301目录）；输出pass仍为false：

```
PYTHONPATH=artifacts/ws63-audio/wire-codec-hardware-20261121-r1/external-readonly-deps python3 - <<'PY'
import json,sys
from pathlib import Path
p=Path('artifacts/ws63-audio/control-prepare-sram-02-g305-20261121-r1').resolve()
sys.path.insert(0,str(p))
from service_timing_evidence import periodic_body_capture
r=json.loads(json.dumps(periodic_body_capture(p)))
assert r==json.loads((p/'control-result.json').read_text())
print({'frozen_report_identical':True,'original_pass':r['pass']})
PY
```

prepare-sram-20261121-r1包含2489输入/246456804B，二次SHA全部匹配，索引
73b4a8e6dc157b5f5c30b8a1bc3c5d599bf2a04722984a79fbf1d8b0e17f827f。
仅证明列举文件完整性，不提升原FAIL；本批RF捕获/CRC/唯一TX-RF-RX关联均0。

后续保持当前参数，先处理实际源→Host→native窗口过期及正式交付缺口，不重复不变
短测、不盲增共享提前量或队列/缓存/credit。旧第二代G301 RX0本批未复现而非关闭；
标准空口唯一封装/同包身份、UNKNOWN/补零逐次归因、Host迟到、TX状态、安全恢复、
AUTO、普通SLE、第三方、高格式低时延及M0～M5长测继续未完成，goal ACTIVE。

## 2026-12-05 普通媒体组 LATE 与事件信道图路径

接 `381f08ff` 的 G305／T301 轮次。G305 首个源帧的 TX 留存记录给出
父代次 1、源代次 1、句柄 1、组 14，实际异常回调和最后编程上下文均匹配
安装 1 和组 14。该组的 `lease_held=0`，正常参数更新留档组为 44、80。
因此组 14 未匹配到这两次变更，仍独立于更新首事件 LATE 统计。T301 的首个
RX 留存是组 15。实际 type7 原生入口与读取粗钟差 4 ticks 的记录仍保留，
组 14 的发送、对端丢弃或各子调用用时尚无独立证据。
独立复算为 `artifacts/ws63-audio/event-map-reuse-software-20261205/group14-baseline.json`，
SHA-256 `8d56f1fd1863fbcdb9cf0581a285e66a7151e91b41f14da1b036a89e96c38639`。

`a9070132` 将 `ws63_native_llcp_event_time()` 和现有每事件选图入口的共用
取时拆成同一个锁内函数。选图已有父连接锁和查找，直接借用该父连接。仍按实际
generation、Controller 身份、参考序号/年龄、局部时间和同一跨度选图，两个原
TCXO 观测点保留。事件选图后只复用同一父连接下输入逐字节相同的转换结果。
原厂 `lm_gle_acb_llcp_map_to_sed_map` 的 124 B 本机函数体在两份链接镜像中逐字节
匹配，SHA-256 `0e76774a08b571fab7862d51b6a8458a48e9042f21e441b10bff4bd376bb0c27`。
该函数只读 10 字节输入、写对应 10 字节输出，局部跳转保留在同一函数内。
缓存随父连接绑定初始化，非法转换不会更新。每个 native START 的信道图选择、
有效时间确认、LM／SED 写入和回读继续执行，原厂编程以及控制、加密和组身份
保护继续按原路径。非媒体时的选图也共享同一基础实现。

上轮同票 TX 只读留存括号为 3297635～3297669 µs，原生 START 后的同票实际
描述符/SED 留存为 3297801～3297864 µs。合计 97 µs 的本板墙钟属于两段
有界诊断操作。它们位于既有编程与 EEQ 提交路径，尚无组 14 的实际 EEQ
提交时刻，不能确定它们是否使此组越过预约边界。

主机 ASan／UBSan 1734 项、工具 1913 项通过。覆盖相同 MAP 但新事件/参考时间、跨
更新时间边界、末尾字节不同、非法输出及未更新缓存。两份签名 SDK 的配置、
启动任务和原厂 Host／Controller 有序档案成员与对照相同。两端原生起始回调到
事件投影的选定静态栈仍为 512 B；独立事件取时的 wrapper 指令保留一个 48 B
入口帧，由运行路径与共享锁内函数的栈另行计入。两份父连接记录合计 2992→3024 B。
node1 map 同一对象的 SRAM 输入段中，可写段增加 32 B，代码段增加 148 B。
静态计量不提供实际调用墙钟、ISR 占用或最坏时延。软件与 SDK 索引 2368／2368 项，
SHA-256 `1b795ab7d1c259be355f535acc062665c8214246374670cf672057616d1ed59b`。
构建命令见 `artifacts/ws63-audio/event-map-reuse-sdk-20261205/processes.json`。
node1 签名 SHA-256 `1d4474a252fa318af969c5f5dea087969f2cf48b50a24d2d6d7e2116d3a17a34`，
node2 为 `581f6a505f1734e8bba20ae084bf964ec7bc69307860ae383d4ce168b38182f3`。

冻结 `3c719fbe` 执行 G305／T301 一轮加密双向 320 B／10 ms，每端两段名义 3 秒，
40 秒 UART 观察，零重试。应用区 `[0x230000,0x3e0000)`，先确认上轮已退休、CPU
运行和已装签名身份。保持原始 LATE、首包和诊断判据及本轮退场检查。

两端正常协商、首次事件地图及前 8 个实际读回一致。运行中在组 50、150、250、
350、450、550 切换了 6 次实际信道图，双端保留的有效时刻和地图读回一致。
PSK 周期实验中的参数更新组为 41、77，
两端原更新事务与 EEQ 观察通过。G305→T301 首组窗口留存为组 15、帧 1，T301→G305
为组 14、帧 0；两条均通过原同组、帧号、BODY、wire 的配对检查。原配对生命周期
判据通过。本轮 635 个／端原生事件全部正常，LATE/SKIP/CANCEL 均为 0。首个 G305
业务 TX 从上一轮组 14 变为本轮组 15，本轮没有重复上次同一组的首次负载条件。
无异常轮不能证明历史 LATE 根因或处理时限已关闭。两段诊断留存继续启用，
本轮 G305 首个包的两个墙钟括号合计 98 µs，和上一轮的 97 µs 接近。

两端各两段实际源首末跨度 2.989877～3.029999 秒。以下是各板本地计数。

| 本端 | 公开 TX 接受 | 正式交付并消费 | 补零 | TX 本地过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 599 | 453 | 145 | 237 | 9 | 362 |
| T301 | 607 | 351 | 245 | 120 | 8 | 487 |

合计 1206 帧提交、804 帧正式交付并消费、390 次补零、17 次 RX Host 迟到拒绝。
357 次 TX 本地过窗分为收件已迟 204、取钟后已迟 90、其他选窗 20、发布时间
越过截止 43。内容错误、重复交付、ISR 应用回调和公开提交拒绝均为零；16 个
正式回调载荷 CRC 独立重算匹配，一次源序号跳过另计。诊断 51 项通过，原总体质量
FAIL 并逐字节重放一致。同角色前轮正式交付并消费 836 帧，单轮差异无法量化 MAP
处理变化的交付影响。时间戳仍为各板本地计数，未判定校准消费时延。

两板 STOP 后在关联通道再次 START，最后 RELEASE；13 个已交付 STOP 尾帧均消费。
849 次安全退休保留 UNCONFIRMED，credit 每端恢复 2。两板任务、资源、完整应用区
及擦除尾各 1,769,472 B 已核对，CPU 运行并保留候选。未操作 309/E310，本轮无 RF
解码或同包关联。反向物理映射、普通 SLE 共存、安全恢复和长测仍需独立证据。

原始证据与复算在 `artifacts/ws63-audio/event-map-reuse-hardware-20261205/` 和
`artifacts/ws63-audio/control-event-map-reuse-g305-20261205/`。硬件索引 252／252 项，
SHA-256 `4160bc756ac694fc65b20062e4b738594fd75adebce2f1874700a65a33bb038e`。

```sh
b=artifacts/ws63-audio/event-map-reuse-hardware-20261205
s=artifacts/ws63-audio/event-map-reuse-frozen-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$s/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-event-map-account.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-event-map-reuse-g305-20261205 \
  --budget-partition --preclaim --body-preparation --replay-current \
  --output /tmp/ws63-event-map-distribution.json
```
