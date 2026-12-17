# 从实际收集与接收期限选择源相位

后续499bbebf已直接绑定实际源Host post，补齐本页13条未知归属的观测方法，未改旧
报告。两映射1210次job全部对账、最大2168us且无超过声明3ms；仍有G301 r1迟到4及
原生错3，不能升级完整SERVICE／AUTO。见[source-host-job-budget.md](source-host-job-budget.md)
最新硬件节；本页4794结果及其有限前缀／未知记录继续作为历史保留。

2026-11-05，基线22be9392。本阶段是运行预算的一项实际接入，不是完整业务AUTO、
无线模式更新或M0～M5完成。保持1440B/10ms **mono**、加密4MHz、14/13、A8/R6、
1ms装载保护、2ms本地r1保护、60ms缓存和原始失败；原固定2ms源相位保留为对照。

## 动机与不变的边界

f5e4a064两物理映射的G侧仍有8/6次收集拒绝和27/23次r1迟到。
同token G305首个LOST为275+1377+485=2137us，上一源Host回调跨due1438us。
这是实际源与接收共享串行Host的期限冲突见证，不是全部失败的唯一根因或CPU最坏界。
详radio-slot-budget.md、radio-math-cost.md及其保留原始数据。

不能仅把固定相位2ms替换成另一个固定相位。本实现使用已接受IND、同一个真实
radio/TCXO采样、TX收集截止与相反方向的周期r1，求解能容纳声明源任务预算的位置。
不改无线组／event／方向槽、标准PCM线上数据、播放缓存、优先级、credit和原期限。
不会按载荷字节线性缩放CPU成本，也不从短测最大值制造可靠的处理上界。

## 算法与实际调用

`core/audio_iob_collect_next_receive`复核单SDU/PDU、两向BN1/FT1和一致的group identity，
读取相反方向的周期／交付参数，从TX收集opening推导下一周期r1。使用与collect_at
相同的冻结采样投影，不相减两板时钟，也不把A/R变成RF起点偏移。
counter0时用虚拟前一周期保持后续重复相位约束；它不是一个虚构的RX载荷或应用交付。
该API要求choice是相同wire/capture下collect_at的不可变结果，不能用它替代正常事务／
原生支持／安全／当前资源复核。仅为内部模型，不扩展芯片能力。

`core/audio_iob_source_phase_measure`接收绝对opening_latest、cutoff、rx_earliest及
应用声明的周期、最小／首选相位、对齐步长、source_job与handoff。选择不晚于首选的
最晚可行相位，必须同时满足：

```
phase >= ceil(minimum / quantum) * quantum
phase % quantum == 0
source_due = opening_latest + phase
source_due + source_job <= collection_cutoff
source_due + source_job + handoff <= next_rx_earliest
```

下一RX必须在一个周期内；不能后移到周期之外掩盖持续任务积压。
不可行返回TIMEOUT，参数错误返回ARGUMENT；所有失败保持整个输出不变。
先用减法证明范围再相加，包含接近UINT64_MAX时刻；无堆、无全局scratch、无设备访问。
输出是模型可行，不写任何AUDIO_PROOF_*。

`platform/ws63_service_timing.c::ws63_service_timing_origin`在新构建开关
`WS63_AUDIO_PCM_SOURCE_BUDGET`／`--pcm-source-budget`下真实调用上述两项；由原Host
所有者与会话代次持有试算、接收投影和已选receipt。选择origin前重新读取本地时间，
保留至少1ms启动提前量；太近则检查后续组，不降低门槛。没有安全窗口不退回伪成功。
后续每包仍走原收集选择、copy／QUEUED之后复核、目标组绑定及credit生命周期。

新开关必须同时启用原隔离service timing／secure1440／first1／3s配置，不增加公开
能力。旧开关关闭时仍执行原`opening.latest+2000`，其Host测试及原固件保留。

## 明确的候选政策，而非已验证上界

当前实验输入：minimum250us、preferred2000us、quantum125us、source_job3000us、
handoff500us。source_job从**计划源due到所属Host回调退出**计，包括timer／桥接、
排队、源准备／提交／同步处理及抢占；不是裸PCM生成循环或纯CPU成本。
handoff是源回调结束到下一r1的额外政策余量，不扩大原r1的2ms保护。
这些数值是待硬件检验的声明，不是从上一轮最大样本推导的可靠上界。

使用完整投影区间：约束TX opening的latest与RX r1的earliest，不取中点抹除125us
量化／读取宽度。当前仍offset-only，physical_bound_verified=false；未证明真实
rate、关联或处理误差。若声明放不下或实际工作超预算，保持失败，不把实测自动反馈成
更宽松的门槛。以后业务planner须为相应格式／实现版本提供有依据的政策，不能把本例
常量宣称为通用支持，也不能把本模型与正式执行授权混淆。

独立例：opening9994006、cutoff9998874、opposite r1 earliest9997874，单位us。
250+3000+500后剩118us；下一对齐相位375会超出7us，故选择250。
改变处理预算或窗口可以改变选择／拒绝，不是按业务标签返回固定相位。

## 观测、验证与复现

构建metadata增加配对的`pcm_source_budget_experiment`；timing policy显式版本2，
保存政策而非编造未执行的实际相位。任务静止后的`SOURCE_PHASE_BUDGET`保存已选
phase、due、source_end、rx_ready和两种剩余量，原始clock／wire仍保存。
原`SERVICE_TIMING_SCOPE`版本1与固定相位保留，版本2必须由显式构建声明选择。

`service_timing_evidence.py`从同一origin capture和接受wire独立投影对向r1，再穷举
所有合法相位核对receipt／源绝对周期／原100ms期限，不照抄C的clamp算法。
最终ELF检查origin→plan_source_phase→实际solver／opposite RX projection的调用。
旧报告没有新开关时不改变结果；三份历史PHY JSON重放相同。

`wake_budget_evidence.py`继续精确ticket／token关联，并单独报告前4个源due→Host exit
是否满足声明3000us；缺少精确wake保持未知。即使metadata完整而实际耗3500us，
预算前缀仍失败，绝不据此确认真实物理上界或完整PCM通过。

本阶段软件验证：

- host-source-phase-20261105-r4：203/203 ASan+UBSan；
  host-source-phase-pool-20261105-r2：204/204。新增实际owner集成、不可行／回绕／
  失败原子性及1000组独立逐点枚举；默认固定相位仍通过。
- source-phase-tools-20261105-r7：158项，含错政策类型／版本、缺失／伪造receipt、
  对向r1重算、原1ms启动提前量、joined去重及实际job超过声明的反例。
  r2的新增fixture早于选定due不足1ms而失败；修正fixture提前采样，未放宽启动门槛。
- source-phase-radio-equivalence-20261105-r2：原版／新版100000向量、500000次旧五
  接口调用零差异。两者均使用原版头文件；仅允许严格原前缀之后的两份已审查新增声明
  和精确的新模式guard，未知前缀／suffix拒绝。新增API由自己的测试证明，不混入旧
  等价结论。r1因新guard未列入审查而拒绝，保留原输出。
- build-source-phase-node1/2-20261105-r2分别425/425、424/424清单匹配、各231份C/H与当前相同。
  首个r1候选后补上下一RX不得超过一周期的验证再重建，r1未烧录且保留。
  r2增量构建的`.su`覆盖不全，r1较完整报告保留；最终帧／调用以r2 ELF为准，
  不把旧编译器报告当新增检查的完整覆盖。
  两候选SDK、实际调用／冷报告／RX／定时器／安全安装与原算术ELF检查通过。
  signed SHA256：node1 `3ce8144bc264cf264c6dd1dea019f2950e587b2da2d25fcdee6dd414d3623fb2`；
  node2 `ecc0c9a5ec23cd7b075419b5499942625e82c4e1b5042e9158902fa9d82d75e0`。
- stack-source-phase-node1/2-20261105-r2：SRAM输入129823/RW129795B，较前版各+136；
  代码／RO160471/160601B。OPEN2720／构造2880保持；新入口帧solver80、receive96、
  helper96、origin128B，未把顺序分支机械相加。ROM／间接调用和上下文边界仍未知，
  不是整机RAM或完整栈峰值。新增独立frontier的所选驻留为cost304、
  projection432、periodic368B，不能把顺序调用相加。

以上产物均位于`artifacts/ws63-audio/`；`source-phase-evidence-20261105-r1/`保存索引、
源码快照与提交收据。命令：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 tools/ws63_audio/audit_radio_math.py NEW_EQUIVALENCE
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_wake_budget_evidence test_radio_math_audit
# build_audio.py沿用两份manifest完整选项，增加 --pcm-source-budget；两SDK必须串行
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json > artifacts/ws63-audio/RUN.runtime-budget.json
```

上述软件／离线工具不烧录、复位。软件提交时硬件待执行；随后4794bf3b的真实结果见
下节，不挪用f5e4a064结果。仍有原生RX错、拒绝／迟到或预算未验证时保留并继续处理。
实际业务初选／无线更新、多SDU／flush、物理校准、stereo5ms/30ms、安全恢复、
普通SLE和长测及全部M0～M5继续ACTIVE；本实现不替代3322／3372完整排表／自适应机制。

## 4794bf3b 两物理映射硬件

源码提交`4794bf3b3b547d333ea67bae9bb6ac1daeb3f2c9`，使用上文两个r2签名镜像；
四次应用烧录／nRESET均exit0，记录的是输入镜像哈希，不是独立Flash回读。
每轮源请求3s，完整观察45.143／45.159s，不是45s持续PCM。

| 映射／接收板 | 正式RX／数字消费 | 补零 | native RX错 | 本地r1 late／过期准入拒绝 | TX期限拒绝 |
|---|---:|---:|---:|---:|---:|
| G301/T305：301 | 298／292 | 1 | 1 | 0／1 | 0 |
| G301/T305：305 | 300／297 | 0 | 0 | 0／0 | 0 |
| G305/T301：305 | 295／289 | 4 | 5 | 0／0 | 0 |
| G305/T301：301 | 297／294 | 3 | 4 | 0／0 | 0 |

四端均实际求得250us（不是manifest预写的实际相位），同次capture／opposite r1／
完整相位穷举与已选receipt匹配。16条实际TX源／发布记录和16条同token r1记录的
模型窗口关联有效。全部正式回调的内容检查、重复／乱序／公开溢出0，每端4个正式
回调CRC独立匹配；错误原生描述符与补零没有计成成功。

STOP／RELEASE正式异步result0，TERM／ACK成对退休，所列native／公开池／TXPD／
buffer归零、credit2。每轮两向accepted=programmed=returned=collected分别300/305，
等于公开提交；原先6/8次G侧adapter期限拒绝本轮未复现。Host四端峰均3192/8192B，
无越界。G305的timed周期池另有1个STOP取消槽，保持记录，不混作完成交付。

与同f5e4a064两映射相比，G侧6/8次拒绝、23/27次本地r1迟到本轮均为0；正式RX由
273/293及268/286变为298/300及295/297。保留跨轮信道图／ID／RF条件变化，只有
每种映射一轮，不能据此宣布全部根因解决、稳定交付率≥99.9%或最终stereo5ms/30ms。
native错误1/0、5/4及G301一次过期准入拒绝仍未解释；原总FAIL和TX UNCONFIRMED不改。

### 3ms任务预算仍未知：发现真实post观测缺口

4端各前4个源记录中，只有3条能匹配“相同source due且包含生成时刻”的deadline post，
测得due→Host exit为1824、1572、2244us。其它13条的**同一due**定时器记录进入的Host
post已经晚于实际生成；它们不是源工作所属的post，退出时间保持未知。不能把这些
post的结束时间、邻近post或表面更好的交付数拿来填预算。

这符合`ws63_native_work.c::execute`的真实规则：callback运行时pending保持，期间IRQ
归后续post，trace_host只覆盖入口时固定的range。原生／常规工作触发的当前Host回调
可以已经完成源生成，deadline记录随后才进入另一个post。
原`declared_source_job_observed_prefix_pass=false`表示覆盖不足，未观察到的13条既不是
已经通过，也不是已证实超过3ms。physical_bound_verified仍false。

下一观测必须从**源实际执行处**关联当时正在执行的Host post，记录due、生成、提交、
该post退出，覆盖普通、完成及deadline触发路径；采用固定metadata／聚合计数并在静止
后输出，不在ISR执行应用逻辑，不按邻近事件猜配，也不改本轮验收器让预算变绿。
同时用标准SDU身份排查剩余native错误／正式缺失；主线业务planner、正常更新与资源
峰值的实现继续，不将这次源相位求解称为完整AUTO。

原始目录`artifacts/ws63-audio/control-source-phase-g301-20261105-r1/`及
`control-source-phase-g305-20261105-r1/`，相邻`.phy.json`、`.runtime-budget.json`
保存独立结果；`source-phase-hardware-evidence-20261105-r1/`保存summary／索引／提交
收据。复现烧录／采集沿用现有serial_flash.py与control_campaign.py，build选项见两份
manifest，仅对授权23121301/23121305应用分区操作。原始失败、备份及旧对照均保留。
当前安装G305=node1、T301=node2，已正常停止；本轮没有操作GPIO／ES8311／LA。


WS63 local source residual-budget objective (2026-11-20)
======================================================

Status: isolated candidate, defaultOFF. M0–M5 and high-format/low-latency/AUTO
remain ACTIVE. Initial evidence is the exact relay-prefix UART review in
 delivery-time-contract.md (implementation base4009c3b0); this is not a new
wireless slot calculator, RF/header-owner result or measured WCET guarantee.

Observed problem and responsibility
-----------------------------------
Latest channel-site hardware:2407 public submissions,1008 local expiries,
1254 formal deliveries=1247 consumed+7 STOP cancels. All original quality
FAILs remain. Of16 bounded source attempts,11 native accepts and5 local
refusals join exactly. Some sources already miss their immutable collection
cutoff before Host entry; other failures occur later. Do not extend that
sample to every expiry or call local expiry an air loss. Existing whole
source-job due→Host-return includes RX/sink/timer work after publication;
it is not the source→native publication processing cost.

Pure model: core/audio_iob_budget.c audio_iob_source_phase_measure().
Let O be conservative opening-latest, C actual load cutoff, E next RX
obligation-earliest, W declared work, H declared handoff and q phase grid.
Feasible phase p must satisfy p>=minimum, p<=preferred, p divisible by q,
O+p+W<=C and O+p+W+H<=E. Existing LATEST(0) maximizes p. New MAX_SLACK(1)
minimizes p within this SAME feasible set: both C-(O+p+W) and E-(O+p+W+H)
monotonically decrease with p, so earliest feasible maximizes their minimum.
No feasible phase returns TIMEOUT without publishing an output; unknown
objective returns ARGUMENT.64-bit endpoint arithmetic and wrap constraints
remain. Default-zero callers preserve the old objective.

One responsibility, existing source path
----------------------------------------
--pcm-source-slack / WS63_AUDIO_PCM_SOURCE_SLACK is only admitted for isolated
prepared PSK4M retained relay BODY. Defer-arm/publication/TX-copy/internal/
continuation candidates are excluded. Both manifests must declare typed
pcm_source_slack_version1. No new queue/task/clock/credit or data entry.
core/audio_ws63_profile.c source_window() and platform/ws63_service_timing.c
plan_source_phase() select the same objective. Actual origin is still the
absolute TCXO base plus ordinal*10000us. Every existing freshness, owner,
parent, security, resource and cutoff check remains, including live rechecks.
The minimum250us and quantum125us are existing engineering model inputs,
not newly claimed standard values or hardware capabilities.

READY phase2625us/radius2375us remains the conservative envelope admitting
all supported local phases and declared work; choosing an earlier point
inside it does NOT shrink this envelope or alter the service solver's wire.
A3125/R6500, SDU period/bytes, r1/local2ms,cache60ms,setup1000,credit2 and
PHY/slots remain fixed. A different wire or installed radio value is a test
failure, not an optimization. Earlier generation may INCREASE measured
source-generation→consumption latency; no E2E benefit is inferred. Work3000us
and clock250us remain unverified declarations, not guarantees.

Observation and validation
--------------------------
Only the existing retired task report adds SOURCE_PHASE_POLICY version1 with
parent/source generation,objective=max-slack,window=unchanged,absolute_period1,
bound_verified0. No active media printk or ISR callback is added. Existing
SOURCE_PHASE_BUDGET fields/time meanings are unchanged. Independent observer
enumerates all feasible grid values and requires their minimum for candidate,
maximum for original; requires exact paired marker and actual source origin.
Absence/wrong owner/duplicate marker/false physical bound are rejected. Old
version0 output semantics and original quality gates remain unchanged.

Reproduce:
  python3 -m unittest discover -s tools/ws63_audio -p test_source_slack.py
  python3 -m unittest discover -s tools/ws63_audio
  python3 artifacts/ws63-audio/source-slack-software-20261120-r1/driver.py
Last command is the frozen build/test recipe; output directory must be a new
isolated run if repeating. Dependencies: Python, Clang, CMake/CTest and normal
SDK build toolchain. Host commands do not flash/reset. Model initial failures
and corrected runs are retained; devices, allocator/radio clocks and native
hardware remain fixtures in C tests, even when actual source/channel/RX/core
code executes. Exact commands and logs are in the artifact directory.

SDK/HIL next (not yet executed)
------------------------------
configs/pcm-source-slack.json freezes ABBA4 rounds, both G/T mappings,0 retries,
2 nominal3s source sessions/endpoint,40s observation. Build all4 same-source
SDKs before installing either policy. Pin source/firmware/hash/audits and use
current channel-fault round02 actual flash receipt/ELF for preflight. Only
23121301/23121305 existing authorization. Normal native events, maps, actual
readback, safe retirement/credit/worker closure are required before another
round; first fault stops the matrix. Preserve empty-DRAIN coverage FAIL.
Report actual source spans, formal valid delivery/content, consumption/zeros/
STOP, local refusal stages and native retirement separately. UNCONFIRMED is
not air success. No RF change: E310 still on23121309. No third-party or
calibrated E2E, safety/recovery or long-run completion from this experiment.

Software milestone:10 related actual-C Clang ASan/UBSan CTests passed (budget,
original/candidate normal two-role channel, actual native RX→BODY service,
bounded RX entry, native install model), plus1613 Python tool tests. The
independent budget oracle enumerates1000 cases for both objectives. Newly
added policy-marker fixture initially supplied string names to a numeric-
fields parser; corrected without loosening its exact marker comparison and
retained the initial failure. No new SDK/HIL result yet.

SDK freeze (source212c1d49): all4 same-source A/B node1/2 builds passed77 linked audits each. Full manifests/ELF/map/sign/linked.asm and hashes are retained in source-slack-sdk-20261120-r1/freeze-summary.json and build-source-slack-*. Component SRAM input sum155912B, selected OPEN2912B; selected RX capture/projection608/576B, submit192/224B. A/B source_window128B,plan_source_phase112B,source-phase model80B. These are selected static paths, not complete task/ROM/IRQ/context bounds. Two current-tool whole-JSON replays of old channel-site runs match exactly and retain FAIL (source-slack-software.../legacy-replays.json). Hardware not yet executed; next frozen ABBA is immediate, subject to actual old receipt/ELF quiet preflight.


Frozen ABBA hardware results, completed 2026-11-21
-------------------------------------------------
Source212c1d49, SDK freeze b0fd116c. Four fixed rounds attempted/completed,
zero retries. Firmware construction started2026-11-20; artifact path dates
remain frozen20261120. This is a finite source-placement experiment, not PCM
qualification, source WCET proof or RF/third-party interoperability.

Each endpoint ran2 nominal3s sources. Sixteen actual first→last generation
spans were2.987535..3.050017s;40s is only the observation window. Do not combine
these separate sources into one continuous run. Both normal OPEN/MEDIA actual
readback and first8 event map identities passed each round. Candidate marker,
independent feasible-grid minimum250us, and absolute source origin agreed.
Original selected phase was2000us. Recorded conditional collection slack
~0.35ms→~2.1ms is arithmetic over the current projection, not a physical bound.
All A/R/r1/cache/local2ms/credit/PHY/event/PCM/BODY/storage settings stayed
fixed. The actual56B OPEN agrees between endpoints per round; instant values
naturally differ across rounds.

| Round | Policy, T/G | Public SDUs | Local expired | Other TX failed | Formal valid | Consumed | STOP after-callback cancel | Zero |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | A, T301/G305 | 1199 | 464 | 14 | 611 | 601 | 10 | 577 |
| 2 | B, T301/G305 | 1171 | 360 | 54 | 632 | 623 | 9 | 553 |
| 3 | B, T305/G301 | 1195 | 312 | 41 | 715 | 706 | 9 | 466 |
| 4 | A, T305/G301 | 1193 | 446 | 27 | 616 | 610 | 6 | 571 |

A totals: public2392,expired910,other failed41,skipped23,formal1227=consumed1211
+STOP16,zeros1148. B: public2366,expired672,other failed95,skipped52,
formal1347=consumed1329+STOP18,zeros1019. These are finite aggregates with
unequal actual production, not a stable delivery-rate or latency guarantee.
Same T301/G305 pair: expiry T394→325,G70→35; formal611→632.
Other mapping (B round3 then A round4): T305 expiry259 vs242 (worse for B),
G30153 vs204 (better); formal715 vs616, but G301 receives260 vs266.
Do not hide these direction-specific tradeoffs behind the totals.

Unknown native-TX→peer-offered gaps: A22/B25; raw native error descriptors
A26/B34, not proven one-to-one with those gaps or particular PHY causes.
RX clock/other rejects A90/B111, Host admission late A63/B88, dispatch late
A26/B10 remain independent. Source skipped23→52 and other TX failures41→95
must be explained before any promotion; do not rename them NO_CREDIT, RF
loss, MIC, flush or timeout without their own evidence. Public TX_REJECT
credit/full/state/busy/expired counters were0 in these eight terminal reports;
that does not classify every asynchronous failed completion.

New accounting boundary (original FAIL and initial review retained): round3
T305 PERIODIC_PUSH accepted459,dispatch458. CYCLE_TRANSPORT explicitly has
rx_cancelled1; audio_periodic_stop() increments cancelled for each active
assembler slot before clearing it. Classify as one assembler slot cancelled
before formal callback, separately from nine already-delivered STOP tail
cancels in that round. Exact SDU/decision time/which stop occurrence remain
unknown. It is neither air loss nor successful formal delivery/consumption.
The initial review incorrectly assumed every accepted slot had dispatched;
its assertion/log and recipe are saved in source-slack-sdk.../review-initial.py
and hardware-review-initial.log. Corrected offline accounting uses the existing
parent-cumulative cancelled counter; production code, original control JSON,
verdicts and thresholds were not changed. Count closure is not per-frame
zero or cancellation attribution.

All four original quality results remain FAIL. G's empty-tail/nonempty-DRAIN
coverage fails each round; original periodic_restart_lifecycle_observed stays
false. Standard STOP/START and RELEASE control/resource observations are not
complete drain-policy coverage,1000-cycle or fault recovery qualification.
All eight endpoints have normal native fences,final resource fields0,credit2,
crypto worker allocation=deletion=free1,pending/faults0 and CPU resumed.
3040 safely retired native TXs are UNCONFIRMED, not confirmed air success.
Reported application content-error/duplicate/ISR counters0;32 retained callback
CRC samples independently match the deterministic peer source. Full on-air
content/header ownership is not proved by these samples. Finite measured Host
peak4116/8192B is below the7168 engineering gate, not an IRQ/ROM/exception bound.
Cold first-core/channel-fault diagnostics were not exercised; old faults are
still open. No claims of calibrated end-to-end or improved playback latency.

Current installed images: A original latest-feasible phase, node1=T23121305,
node2=G23121301. Both normal RELEASE/quiet/CPU resumed. Use actual
readiness-source-slack-20261120-r1/round-04.json flashes[*]/metadata.json and
build-source-slack-a-node1/2-20261120-r1 ELF for next preflight; do not reuse
older channel-site receipts. Signed firmware SHA-256:
  A node1: bb45a9163b11d0fea7fff9b8e07109aff1eb3c337344e362223572227e5594a3
  A node2: 24d37a3439184781eede9f3b4e6e191d1e7776f867bd3ace501a9a75265b5a78
  B node1: 86aad04c25607601752caeb772845ac07bed544a2849e57534d77adf41bdf057
  B node2: f47ee8bc88b50a6d24ea75a15212c2a252132fb49e41ef6c25f6d7e41a305d08

Evidence and reproduction (read-only unless the hardware driver is invoked):
  readiness-source-slack-20261120-r1/matrix-plan.json,candidate-freeze.json,
    driver.py,launch.py,round-01..04.json,terminal-state.json and selected UART.
  source-slack-hardware-20261120-r1/summary.json,review.py,observer-source/,
    external-readonly-deps/,01..04-original-replay.json,phase-update.json.
  python3 artifacts/ws63-audio/source-slack-hardware-20261120-r1/review.py
  python3 artifacts/ws63-audio/source-slack-hardware-20261120-r1/reproduce.py
The frozen campaign module hashes and all4 whole JSON results are independently
verified; original FAILs are identical.17 output hashes remain byte-identical
after cache deletion. Hardware driver WILL flash/reset only authorized301/305;
it is a fixed campaign recipe, not an invitation to retry existing output dirs.

Cleanup: 261974383 logical bytes from exact completed untracked
SDK output and own /tmp CMake cache only; active-reference checks empty, build
cache sign hash matched the retained A/node2 image. Inventory/CMake settings
are in source-slack-cleanup-20261120-r1. All firmware/raw/failed evidence/vendor
libraries and unrelated /tmp RX research retained. Root free space~230GiB.
Input index has5000 files, SHA-256 8857f0892507aac72dcd8bf1ec7d79cbef90d7e1f781762c9c220c878a204393;
all2538 previous-index files were rehashed unchanged.

Decision/next safe boundary: do not promote; default remains LATEST. Local
phase placement alone is insufficient and shifts failures between stages/
directions. Preserve the candidate as a controlled diagnostic. Next use these
same source/native/Host records to explain increased source skips and failed
submissions, then address measured waits rather than move r1 or enlarge any
queue/cache/credit. Follow normal negotiation for any future A/R/period/radio
change. High-format/low-latency/AUTO, continuous supply, STOP drain/zero-frame
attribution, recovery/security/SLE,RF/third-party/calibrated E2E and long tests
remain ACTIVE/incomplete under the existing M0–M5 goal.

Static stack correction for this candidate: compared with the prior frozen
channel-site image, source_window112→128B and plan_source_phase96→112B;
audio_iob_source_phase_measure remains80B. A/B match each other, but the shared
request's objective field costs16B at each of those caller frames. Do not read
A/B equality as zero overhead relative to the old firmware.


Revision2: preceding protocol-dispatch exclusion (2026-11-21)
------------------------------------------------------------
Base f4b83b81. No active build/device process and no new task changes at audit
entry; original .gitignore/20 unrelated iso_probe files preserved. Installed
A T305/G301 remains quiet until the new SDK/HIL safe boundary.

Evidence: source-window-audit-20261121-r1/summary.json,audit.py and pinned
observer-source/. All8 selected revision1 UARTs revalidated by the existing
same-generation source-defer observer, not adjacent pairing or count inference.
T301 A→B: deferred40→329,host_only0→198; T305 B vsA:263 vs33,135 vs5.
A first/last observed defer is not an uninterrupted wait or a sole skip cause.
Last-stream CLOCK_SAMPLE counters total A14/B41; those scopes are not lifetime
TX_OUTCOME, so the first-stream portion of41/95 failed completions remains
unclassified by this audit. Do not infer all95 are clock failures, increase
poll limits, or conflate CLOCK_SAMPLE with SDU expiry. Existing clock-provider/
continuation experiments are retained; no such experiment is repeated here.

Code evidence: audio_iob_collect_next_receive_origin() returns the NEXT
protocol delivery window; plan_source_phase() previously constrained only that
future obligation. MAX_SLACK rev1 admitted earliest250us even if its job interval
overlapped the preceding delivery's original local dispatch window. Runtime
source_due_observe()/audio_pcm_endpoint_produce() still defers to pending RX/
control or the existing Host deadline hint. Thus the arithmetic could forecast
slack while omitting a legitimate serialized-Host obligation. The hint merges
RX and sink; existing records cannot identify its exact kind at each defer.
This is a model/actual-admission inconsistency, not proof of every hardware
failure or of a physical clock phase. Do not delete the runtime priority gate.

The same bounded source-phase request now optionally carries one half-open
blocked interval [begin,end). Zero/zero preserves all original callers. The
job INCLUDING existing handoff must finish at/before begin or start at/after
end. One interval splits the feasible phase grid into at most two intervals;
LATEST chooses the latest feasible, MAX_SLACK the earliest. No unbounded search,
new clock, queue, task, retry or deadline extension. Bad interval/unknown policy
returns ARGUMENT; no feasible point returns TIMEOUT; failed output unchanged.
A64-bit bound is checked before alignment; no wrapping exclusion arithmetic.

Only the explicit defaultOFF source-slack candidate supplies this interval:
  preceding.begin = projected_next_r1.earliest - SDU_period
  preceding.end   = projected_next_r1.latest   - SDU_period + local_response
The response remains the existing2000us ENGINEERING gate, not a standard
allowance or callback WCET. Current path is BN1/FT1/oneSDU per10ms group; it does
not authorize other aggregation/period modes. Shared cold configuration precheck
uses its conservative clock interval; live origin uses the actual accepted
wire and current owned projection. Source remains absolute origin+k*period;
there is no per-frame r1 shift, retargeting, or local phase change during MEDIA.
READY envelope/A3125/R6500/cache60/2ms/credit2/PHY/event/BODY/F/D remain unchanged.

Manifest pcm_source_slack_version2 and SOURCE_PHASE_POLICY version2 record the
original preceding interval/grace and exact owner. Independent observer derives
it from the same pinned raw reference and NEXT window and enumerates the
feasible grid. Historical version1 still uses its old no-exclusion semantics;
missing/incorrect rev2 interval cannot fall back to rev1. Paired mismatched
versions are rejected. No physical bound or proof bit is granted.

Limits: excluding protocol-dispatch admission does NOT bound application callback
execution, sink work, vendor/ROM work, IRQ or preemption. Unknown current Host
work and source response can still cause defer/skip or late submission; the
existing runtime gates and original FAILs remain. This one correction is not
a completed service/WCET/AUTO budget or proof of end-to-end latency improvement.
Any apparent improvement must retain per-direction source duration/production,
clock/native/result categories and local/external timing boundaries.

Validation: source-window-software-20261121-r1 contains10 actual-C Clang
ASan/UBSan CTests and1614 Python tool tests. Independent budget oracle enumerates
1000 grids for both objectives, including absent/overlapping exclusion, exact
boundaries and failure-no-output. Actual C service/profile/native/RX/core paths
are exercised in the existing two-role combination; radio, clock and native
hardware remain fixtures. Software does not qualify hardware or RF behavior.
Revision2 updates the existing configs/pcm-source-slack.json; next step is
same-source4 SDKs, frozen ABBA4/0retry/bothroles/2 nominal3s sources/40s observation,
with current round04 real receipt/ELF quiet preflight. No new long prerequisite
or repeated unchanged hardware campaign; original quality/map/resource/fault
and empty-tail coverage gates remain unchanged. M0–M5/high goals remain ACTIVE.

Revision2 SDK freeze: source1ba6f82a, four same-source A/B node1/2 SDKs each
passed77 linked audits. Artifacts source-window-sdk-20261121-r1 and build-source-
window-* retain all manifests/ELF/map/sign/linked.asm and hashes. A/B component
SRAM inputs155912B,selected OPEN2912/RX608/576/submit192/224B. Model96B,
source_window144B,plan_source_phase128B: each+16B versus revision1, not zero
cost; selected paths are not a full Host/IRQ/ROM/context bound. Original four
whole-JSON results (including rev1 candidate) replay unchanged with current
tools and retain FAIL. Immediately proceed to frozen ABBA only after current
revision1 A round04 actual receipt/ELF quiescence; no qualification claim.


Revision2 hardware, stopped3/4 at original native-LATE gate (2026-11-21)
------------------------------------------------------------------------
Source1ba6f82a,SDK freeze9f7414b4. Frozen ABBA4,zero retries: round1 A and
round2 B T301/G305 completed normal safety gates; round3 B T305/G301 captured
and safely retired but failed the all-native-events-normal gate. Fourth A
was NOT executed. Do not treat the aborted matrix as a completed two-role
performance comparison or compare round3 to an older different-source A.
Current images are B revision2 node1=T23121305/node2=G23121301, unpromoted,
RELEASE/quiet/credit2/CPU resumed. Next preflight MUST use the actual
readiness-source-window-20261121-r1/round-03.json flashes[*]/metadata.json and
build-source-window-b-node1/2-20261121-r1 ELF, not the preceding A receipts.

| Round | Policy,T/G | Public SDUs | Source skipped | Local expired | Other TX failed | Formal valid | Consumed | STOP after-callback cancel | Zero |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | A,T301/G305 | 1207 | 4 | 471 | 10 | 659 | 653 | 6 | 533 |
| 2 | B,T301/G305 | 1206 | 2 | 442 | 14 | 698 | 693 | 5 | 487 |
| 3 | B,T305/G301 | 1206 | 7 | 436 | 5 | 716 | 711 | 5 | 472 |

The only same-role paired comparison is round1→2. Actual selected phase
2000→1625us; preceding interval/cold marker/source origin independently match.
T301 deferred20→21,host_only1→0; G3051→3,host_only0→0. This does not reproduce
rev1's large Host-due deferral spike, but different runs cannot prove those
old individual skips were rescued. Source skipped4→2, formal659→698,
consumed653→693,expiry471→442. Direction tradeoff persists: T301 expiry407→183,
G30564→259; received T497→315,G162→383. Other failed10→14. Not a uniform
throughput/latency win or a qualification result. This matrix keeps application
client=node1/T; it swaps physical G/T board mapping, not application roles.

Third-round native G301 record:
  parent1,child1,role0,handle1,installation1,result0;
  next639=settled639=normal638+late1; skipped/cancelled/active/fault/pending/
  completed all0. T305 normal639/639. The ORIGINAL strict matrix predicate
  requires every event NORMAL, so it aborted before round4 even though all
  references retired and public/native resources were quiet. Keep that FAIL.
Token/leave code in the exact SDK confirms LATE comes from the wrapper around
native evt_task_gle_iob_late_cbk (not Host r1 dispatch lateness). Valid fence0
also requires successful native return and matching event identity. It does
not reveal why the original scheduler chose that callback or any air outcome.

No first non-normal event/time witness exists in this image. Only first8
startup map records are kept; the existing END receipt intentionally captures
normal, lease-owned checkpoints, not this arbitrary LATE. Exact event number,
parent-map transition, whether during START/MEDIA/update/STOP, and causality
remain UNKNOWN. Do not claim source-window policy or RF caused it, associate
it with one of the native RX errors/UNKNOWN gaps, or lower the normal gate.
Original terminal-state.json has aborted=true,rounds_attempted3,finished2;
round03 remains retirement-review/safe_for_next_round=false. gate-failure.json
records the exact predicate/raw board record and explicit missing evidence.

All three original PCM quality results remain FAIL. In these three short
captures, retained STOP/START/RELEASE control observations and actual MEDIA
wire/readback are true, and first8 event identities/live maps match. These
observations do not override round3's native event failure,1000-cycle/long-run
requirements or earlier empty-tail/other failures. Core/channel first-fault
recorders did not trigger; old STATE/TIMEOUT issues are still open.

Six endpoints/twelve separate source spans were2.987405..3.060415s;40s remains
observation only. Do not concatenate them into a continuous test. Reported
content/duplicate/ISR counters0,24 retained formal callback CRC samples match
the independent deterministic peer data. No every-air-PDU capture or calibrated
end-to-end validation. Finite Host peak4180/8192B,overflow0,below7168 gate;
not a full IRQ/ROM/exception/WCET bound. Six final resource snapshots quiet,
credit2,worker allocated=deleted=freed1,pending/faults0,CPU resumed.2241 native
retirements are UNCONFIRMED,not air success. All three formal counts separately
close against consumption+STOP cancels; there are no extra assembler cancellations
in these runs. Native-TX→peer offered UNKNOWN6/8/6 and native RX error10/16/6
are distinct, not per-frame paired. Source/Host/protocol/sink clocks and local
2ms remain conditional, not physically calibrated standard tolerances.

Evidence/reproduce:
  source-window-sdk-20261121-r1/freeze-summary.json,driver.py,builds.json,
    hardware-review.log; all4 SDK images/sign/ELF/map/linked.asm retained.
  readiness-source-window-20261121-r1/matrix-plan.json,candidate-freeze.json,
    driver.py,launch.py,round-01..03.json,selected UART,terminal-state.json.
  source-window-hardware-20261121-r1/summary.json,gate-failure.json,
    observer-source/,external-readonly-deps/,original-replay/phase-update JSON.
  python3 artifacts/ws63-audio/source-window-hardware-20261121-r1/review.py
  python3 artifacts/ws63-audio/source-window-hardware-20261121-r1/reproduce.py
These last commands are read-only. Hardware driver WILL flash/reset authorized
301/305 and was stopped by its original gate; it must not be rerun as a retry
in the same output directory. All3 full original JSON replays are identical
and remain FAIL. No E310/LA/audio-peripheral action or third-party test occurred.
Signed SDK SHA-256:
  A node1: 931b6b933d119f1a8f7dff1a0091c3664c9c8f95297edc12abefea0f6728467e
  A node2: 548a0d982d9852a10806eabdb4e7ef852e5c7e2c1c4397ae7de44164cfef33a6
  B node1: 3fc8e360e9831d4bc983cc5c0ed67fd69bb9613570ce06ab744a329840e5c5b9
  B node2: a561731d868de28c98b84327a9d231823a2245378dc894766ded39f1cd4f28aa

Cleanup262133977 logical bytes: exact completed own SDK and /tmp
CMake caches only, after actual process/descriptor checks and retained image
hash checks. All firmware/UART/failed evidence/vendor dependencies/unrelated
files retained.13 analysis outputs reproduced byte-identically after cleanup.
Input index4846 files SHA-256 434a46d95ffa4bc0d43b3728e6be32c0e5f73d7980bdcbfaf15534acc602562a;
all5000 previous-index files independently rehashed unchanged.
Root free space~230GiB. Source/model/test code is committed; raw artifacts stay
ignored, not hidden by a new broad gitignore rule.

Decision: keep default LATEST and source-slack OFF. The model now expresses a
real preceding serialized delivery obligation, but this operating point has
not passed hardware qualification. Next safe step is a bounded first-non-normal
native-event witness in the EXISTING fence/token path, carrying the original
event/owner/scheduling identity before cleanup, then correlate it during the
next required protocol/data test. Reuse existing counters/source records;
no new queue,ISR printk,phase sweep or repeated unchanged ABBA. Native-LATE
investigation and shared Host response/publication budget remain open; no
cache/r1/credit/radio change or promotion is authorized by these results.
High-format/low-latency/AUTO,per-zero identity,STOP drain/security/recovery/SLE,
RF unique header ownership/third-party/calibrated E2E and all M0–M5 acceptance
remain ACTIVE/incomplete. A correct model is not a working full audio system.

### 2026-12-17　双向 PSK 4 MHz 的 Host 时间约束

在 SOURCE_SLACK 的单任务串行模型下，上一份 RX 最晚投影加 2000 µs 到下一份
RX 最早投影之间，必须能连续容纳 3000 µs 生成和 500 µs 交接。若按本地
±250 µs 预算取满，两份 RX 的周期至少要 6000 µs。边界等于只说明宽度足够，
仍须查具体相位、量化、父链、预留、无线和截止时间。零投影宽度下 5 ms
仍少 500 µs。这是当前实现的限制，不能由此断言芯片不支持 5 ms。

在平台业务预评审中，仅对已评估、双向、软件 BODY 的 4 MHz 档，当本地 RX
的所有备选周期均短于上述预算时增加 AUDIO_ADMIT_DEADLINE 原因。G/T 的本地
RX 都是逻辑方向 1。保留原先的第一拒因、物理层报价、资源判断及执行权限。
该位是附加诊断，未启用实际 AUTO。已有较长备选时不以单个短周期否决整档。
不能据此将 10 ms 现有失败归因为这个必要条件。

主机验证用实际 C 评审和相位函数，覆盖 320 B、48 kHz/24 bit/双声道、非对称、
多个备选、5875/6000 µs 和 6000/5999 µs。两个池配置各 23/23 通过。
证据在 artifacts/ws63-audio 下的 gfsk4-host-gap-20261217（含旧实现各两项失败）
和 psk4-host-budget-integrated-20261217，后者 SHA256SUMS 摘要为
461ecf577f5d86fb812aa3672088ee1e9a8504baa8c9250c01473003621845bf。
在仓库根将后者 verify.sh 复制到新的临时目录后用 bash 执行，可重建两组验证。
未用本改动构建 SDK 或另做板测。此前 READY 不含本补丁。
