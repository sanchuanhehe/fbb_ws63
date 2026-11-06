# 完整迟帧的剩余播放预算：组件及真实 owner 隔离接入

2026-11-06，接续`59001776d1b8f3d696a0354d91311009ade98f15`。完整goal ACTIVE；
M0～M5及已批准的stereo5ms/1440B/4MHz/AUTO/≤30ms目标均未取消。现有10ms/320B、
60ms/100ms、r40/16B/宽窗口及当前14f4be922隔离候选保留。本里程碑不烧录或复位。

## 行为与依据

上轮真实两板有27个已完整有效但Host超本地2ms的帧，另有191原生错误描述符。
它们不是同一根因；减少策略丢弃不能声称修复无线或时延。依据继续沿用
delivery-time-contract.md的标准页/哈希及receive-budget-timeline.md的绝对接收轴。
2ms仍是本地cutoff，未找到将其提升为标准统一容差的依据。

组件新增**显式可选**`audio_periodic_init_late_budgeted`。旧`init_budgeted`继续v2、
原push在now≥target时拒绝、完整帧在cutoff超时仍LOST；不放宽准入、分片收集、坏帧
或不完整帧，不移动r1/A/R/FT/G/P，不加PCM头、载荷队列或额外播放等待。

新策略只在原门槛前已完成并通过有效性检查的SDU、且派发已超cutoff时询问只读policy。
policy必须绑定当前会话、序号和accepted schedule epoch的既有绝对播放轴。没有轴、
重新预缓冲、STOP、旧epoch或无法证明当前状态，仍拒绝；不凭迟帧到达重建arrival+B。
H/E是调用者声明的处理/转换误差预算，不能从短测最大值或Hi3322字段推成WCET/物理界。

使用59001776的同一严格公式，`now + uint64(H) + E < play_target`。query返回后再fresh
读钟检查，恰好耗尽也拒绝。之后公开core复制前、正式回调前，均用当前序号cursor
重新计算，要求play_target仍相等。快照不是资源租约或跨回调授权；池满、状态/代次变化
或预算不足不能借用后续帧的时间，也不会改写下一次播放机会。

## 元数据与分账

`audio_rx_info.delivery`新增v3，status可为VALID，但reason固定保留HOST_LATE，原target、
cutoff、完整重组括号和投影身份不变。首个cutoff miss的原时刻保留于failure槽；v3
的observed是query后的最终fresh决策观察，偏差分布也使用它，不能让query/抢占开销
消失在原cutoff观察之后。新增独立playout字段：
play_us、response_us、clock_error_us。`reference_us`仍只表示映射后的源生成时刻；
此实验仍LOCAL，不把play/r1/接收时间塞进reference。C结构增加16B，组件全部源须重编译；
标准PCM、SSAP、LLCP和厂商ROM数据结构不因此改变。

公开core仅在显式`AUDIO_BACKEND_LATE_COMPLETE_EXPERIMENT`和RECEIVE_BUDGET同时存在时
接受v3；它不是无线能力位。单独late位初始化拒绝。v3只许任务上下文、core poll之外
准入；不能作为首帧或失步后重新预缓冲anchor，也不能用伪造/陈旧play_target延长机会。

- `dispatch_late`、`timing.late`仍记录原cutoff违反；`dispatch_valid`只保留原正常分类，
  不将保留迟帧混入该类。`late_kept`独立记录装配器实际保留内容。实际stats.delivered
  可以包含kept，不能用旧的delivered==dispatch_valid判断覆盖新语义。
- query尝试分为kept/budget/unavailable/errors；计数单位是尝试，不是空口丢失。正常
  TIMEOUT是本地预算拒绝，BUSY/STATE/STALE/CONTEXT/UNSUPPORTED是不提供授权。
  其它错误保留槽并返回给owner安全故障/停止，禁止伪造成功或强制清空资源。
- query失败也不能丢掉已知超cutoff事实。复用原首4失败槽新增kind4
  `AUDIO_PERIODIC_LATE_QUERY_ERROR`：保留原target/cutoff/observed及projection；其中
  VALID/length描述**仍持有的内容**，不代表派发或正式回调。未发生dispatch时不增
  dispatches/dispatch_late，kind4与late_errors单独保留；未知原因不归为空口丢包。
- core另记late_complete_accepted/dispatched（复制/正式回调分别计），ingress的
  late_complete_expired只记录已确认TIMEOUT；正式回调前refused_before包含所有
  当前轴拒绝，budget_before仅是其中TIMEOUT子集。其它身份/相位/状态拒绝不可命名为
  已证明的预算耗尽，更不能当RF错误。原rx_expire_before继续作为该阶段的副本退休账。

正式回调成功仍不等于按协议目标交付或数字消费。sink继续原绝对cursor：慢回调可能
跨过播放机会，旧帧被清退、补零且不计成功消费；不得把保留内容等同于同步/100ms或
新30ms通过。当前策略不改变consume调度或收紧/放宽原消费期限，仍独立报告tardiness。

## 可复现模型覆盖

新增`tests/test_late_complete.c`使用真实periodic、core、正式receive及数字sink代码，
仅设备时钟/调度边界由fixture控制。公共v2帧fixture提取到receive_budget_fixture.h，
原test_receive_budget复用，避免重复元数据构造；既有50000/301算术与交叉边界继续运行。

1. 原cutoff恰好边界下旧策略LOST与新策略内容保留对照；原超差分布/原因仍在，正式
   回调字节与原PCM一致，正常消费按原轴，不附私有校验头。
2. query→fresh check、assembly→public ingress两处注入抢占，恰好耗尽拒绝；副本已
   入池但正式回调前过期也拒绝。独立测试当前轴改变时拒绝，但budget子计数为0。
   另注入仍可准入的100us query延时：failure原时刻保持，实际决策/回调metadata和
   分布必须包含这100us，不能把两个不同观察时刻混成一个。
3. 实际应用回调阻塞60ms：正式交付可成立但消费为0、跳过2个机会、旧副本退休并补零；
   不整体拖后后续时间轴。应用STOP先被接受时不放行旧grant。
4. 无初始anchor、不完整、毒化内容、late push、池满、旧/无效metadata、未启用cap、
   ISR、禁止v3重建anchor。query不占公开槽，池满不会虚报正式接收。
5. query未知错误、时钟读取失败、倒退、未来时间戳：保留槽、kind4保存已知cutoff miss、
   无私有/正式假交付；明确stop后资源静止、credit归还。

以上为主机协议/所有权模型，不是两板、硬件时延、安全负面或恢复验收。

## 正式owner接入前的必需工作

本阶段仅提交组件/正式core实现和模型；SDK仍走旧init_budgeted，WS63平台未设置late
cap，不能部署成“策略已启用”。必须先在后续独立小里程碑完成：

- 真实ws63_service_channel owner注册只读query；保留media_context、native epoch、
  security/parent/STOP和所有权复核，明确预算来源及不能证明的上界。
- 独立构建开关/成对manifest版本与campaign转发/验证，不允许两端语义混用。默认
  仍保留旧策略，不能仅改验收器或用现有legacy标志假装支持v3。
- archive/quiet报告新增计数，更新首4 R1 collector对kind4/实际status的区分，及endpoint
  对v3的callback偏差统计。旧collector只懂kind1..3，不能拿来收新策略硬件结果。
- 独立离线分账支持kept/实际丢弃/公开准入/正式回调/消费，保留旧判据结果和UNKNOWN。
  现有基于v2的causes/accounting工具不能当作新策略验收器。
- 目标ELF中确认实际owner→query→当前轴的调用及创建策略，复测8KiB/≤7KiB工程栈余量，
  两板交换角色重复/交替对照，记录源实际时长、内容、协议偏差、消费、TX退休/credit。

完成上述接入前，本阶段不能计入实际两板迟帧效果、AUTO正常更新、安全/SLE/恢复或长测。
业务planner的Host/物理clock上界仍UNKNOWN，原M0～M5全部验收继续有效。

## 最终软件证据与资源分账

- 普通池最终`late-complete-model-20261106-r7`265/265、大池`late-complete-pool-
  20261106-r6`266/266，ASan+UBSan通过；`late-complete-tools-20261106-r1.log`122项通过。
  原两轮真实14f4be922的PHY JSON按当前工具重放完全一致，不套用本策略改变历史结论。
- 两节点默认策略SDK最终`build-late-complete-default-node{1,2}-20261106-r5`成功，清单
  505/504项全部SHA匹配。最终两模型/两SDK各272份C/H及host/component CMake与当前
  完全一致，共用v2 fixture提取内容与59001776原函数逐字节一致。
- node1签名SHA256 `33c62e7b7880ce166e5adedaa59c99fa36fbca0b3dedc408dd51ba4a2d5bbbfe`；
  node2 `ea832d7725d872c61589c08b032921ae6c00d6e34a5af3e167ff16d6ceea66a0`。
  两份实际ELF的receive_init仍调用旧init_budgeted；init_late_budgeted与Host window
  query无生产调用者、已GC，平台不设置late cap。部分通用检查代码虽已链接，也不等于
  策略已注册。默认构建编译不是新策略ON构建/原生实际调用见证，更不是新硬件结果。
- SRAM输入156765/RW156737B，较59001776增加504B：control40、endpoint184、
  service_session48、platform232B（按map对象输入段）。这是内部元数据/计数与已有
  对象增量，不加载荷队列，不包含对齐、厂商全栈、动态/任务栈/EM。非SRAM代码RO
  207639/207777B，各+1322B；不能混作RAM。
- 初次r1实际ELF将罕用late_window内联，poll入口160B，原59001776为64B。拆出noinline
  并复用caller scratch后，最终poll128B、late_window48B、deliver240B（原224）、
  late_receive_window64B、core ingress80B、rx_poll64B、clock check/window16B。
  所选OPEN2736B保持。常见poll入口比r1少32B；罕见调用点仍保留128+48=176B，比
  原内联160B多16B，**不是整体峰值下降**，还未计间接query/callback、ROM、IRQ/context。
  不能把分支拆出当作栈安全证明；本轮未测实际水位，下一ON构建必须重新评估/测量。
- r1～r4 SDK、所有中间模型和栈结果全部保留。后续补了未知query错误的kind4超差记录，
  并将正式回调前一般拒绝与已确认预算TIMEOUT分开计数；不把早期版本当最终实现。
  r4后的复核又补了成功query开销的最终决策观察；先前证据r1已标superseded，原字节
  保留，未提交或冒作最终版本。最终证明为
  `artifacts/ws63-audio/late-complete-software-proof-20261106-r2.json`。

复现（均无设备操作）：

```sh
python3 tools/ws63_audio/test_host.py NEW_LATE_MODEL --sanitize
python3 tools/ws63_audio/test_host.py NEW_LATE_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_STACK
```

精确默认SDK argv/cwd在对应driver-command.json；它没有新策略开关。源码/fixture/测试/
说明入Git；中间源快照、ELF/map/.su/签名固件、模型、工具及独立校验原始输出留artifacts。
统一哈希索引`late-complete-evidence-20261106-r2/index.json`，提交号另存commit-receipt。
设备仍14f4be922 G305/T301正常静止；无新的LA/GPIO或音频外设操作。M0～M5、真实owner
接入、角色交换效果、安全/恢复/SLE/长测及AUTO正常更新继续未完成。

## 真实 owner 软件里程碑（接续 cf8b1163，硬件尚未开始）

本节替代前文“接入前必需工作”的当前待办状态，不改写前阶段的实际结果。真实
`ws63_service_channel.receive_init` 在显式 ON 构建中安装 `receive_late_window`，平台
设置实验 cap。query 在任务上下文复核 media context、stream generation、native
schedule epoch、owner 活动/队列/在途状态、LINK_READY、STOP、radio 与父连接存活；
原外层安全检查及 session bridge 复制前的安全/STOP 检查仍保留。query 本身只读，
不分配、不延长时间轴，也不将 snapshot 当资源租约。core 复制与正式回调前继续重查。

`--pcm-late-complete` 默认关闭；两端必须共同声明。ON 强制 secure、receive-budget、
RX task dispatch、R1 failures，以及显式 H/E；本次 SDK H=3000us、E=0 仅是条件性
工程参数，**没有证明 3ms Host 上界，也没有证明物理 clock error=0**。现有源 job 已有
超 3ms 记录，必须继续报告。r1/原 2ms cutoff、无线参数、60ms/100ms 和 11/25 优先级
均不改。构建清单携带 typed version/H/E，campaign 完整转发并拒绝混搭/无效依赖。

ON 的 cause/R1 collector 升为 version2，archive 保存 5 类 policy 计数，quiet 输出
`PERIODIC_LATE_POLICY` 和 `LATE_COMPLETE_PUBLIC`，首 4 条复用已有 sample 槽输出 v3
play window。没有新载荷队列或逐帧输出。`PERIODIC_* host_late` 仍保留每个原 cutoff
违反；kept 是其中内容保留的子集，不会减少协议超差。kind4 是未知 query 错误且内容
仍由装配器持有，不计派发。应用偏差统计接受显式 v3，`reference_us` 语义不变。

离线工具按 manifest/唯一 boot marker 选择语义：旧 OFF cause version1 的结果保持；
ON version2 才使用新 ledger。query 分区、private dispatch/invalid/expired/cancelled、
public ingress/callback/sink 逐层对账；已退役 invalid SDU 也纳入账。账目可一致但内容、
交付率或时限仍失败。原 layered/总验收不被新 ledger 覆盖，`full_acceptance=false`。
捕获样本额外核对 play/H/E/epoch/序号及严格剩余预算；回调前抢占已耗尽的样本独立
报告，不伪造 Host 上界。协议 target/cutoff/LOCAL offset projection 的未校准边界保留。

验证与证据：

- `late-owner-model-20261106-r3` 266/266、`late-owner-pool-20261106-r1` 267/267，
  ASan+UBSan。新真实 owner 模型覆盖 G/T、保留/恰好预算耗尽/时钟 query 错误及正常
  异步 STOP/资源退休。首轮 fixture 将 STOP 接受误当已下发而失败，修正模型调度后
  通过，失败原日志保留；不是生产栈 STOP 修复或硬件故障结论。
- `late-owner-tools-20261106-r4.log` 231 项通过，含 paired manifest、实际 campaign
  转发、v3/kind4/invalid 退休、marker 的 PCM boot 归属及 ELF callback 绑定负面。
  两轮旧 14f4be922 实际 PHY JSON 重放保持完全一致。
- 四份 `build-late-owner-{on,off}-node{1,2}-20261106-r2` SDK 成功；对应
  `stack-late-owner-{on,off}-node{1,2}-20261106-r2` 静态审计。各 final model/SDK 的
  273 份 C/H 及两份 CMake 与本里程碑源码一致。精确 argv/cwd 留各 driver-command。
  首份 ON r1 编译/打包后旧 PCM 审计仍要求旧 init 而退出 1；保留失败，不计成功 SDK。
  分模式严格审计后旧/新 ELF 各只接受自己的 init，4 格对照见 audit-matrix-r1。
- ON node1 signed SHA256 `c6e4d749d057a04ecd764ecfc9ad4c179ef852905cb366a2de446151d7922644`；
  ON node2 `dc0b9315ba1d270111afcda86e64743d760dd61b04466bc421bcc8aa70967b2b`。
  OFF 两节点 bin/sign/app.fwpkg 与前阶段默认 SDK 逐字节相等，签名哈希见前节。
- ON 实际 ELF 的 10 项检查确认 owner→late init/只读 query→当前轴、core copy/formal
  重查，及 H/E 参数和 owner callback 入栈绑定。OFF 不链接 owner query。SRAM 输入
  ON 156813/RW156785B，OFF 156765/RW156737B：增加 48B（service session 的 policy
  archive/collector），不是完整全栈/RAM；代码 RO ON 209351/209489B，OFF 207639/
  207777B。selected OPEN 均 2736B；ON owner query 入口112B、periodic poll128B、
  late_window48B、core ingress80B、rx_poll64B。不能机械相加为峰值；ROM、间接回调、
  IRQ/context 未证明，实际 8KiB/≤7KiB 工程余量须本候选重新测量。

无设备操作的复现：

```sh
python3 tools/ws63_audio/test_host.py NEW_OWNER --sanitize
python3 tools/ws63_audio/test_host.py NEW_OWNER_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_late_complete_evidence test_service_timing_evidence test_r1_failure_evidence test_response_priority_evidence test_control test_pcm_profile test_relay_budget_evidence test_due_guard_evidence test_kernel_context_evidence test_relay_schedule_evidence test_phy_evidence
python3 tools/ws63_audio/verify_evidence.py build artifacts/ws63-audio/BUILD/manifest.json
```

final proof=`artifacts/ws63-audio/late-owner-software-proof-20261106-r1.json`，统一源/原始
输出/中间失败索引=`late-owner-evidence-20261106-r1/index.json`；提交号另存 receipt。
下一阶段按 G305/T301 OFF→ON、交换 G301/T305 ON→OFF 实施有限两板交替对照，实际
60 秒源与 100 秒观察分别记录。软件门槛通过不等于硬件通过；保留 native errors、
cutoff/正式交付/消费迟到、TX UNCONFIRMED 与安全退休/credit 分账。最终业务 AUTO
正常更新、物理时钟/LA、stereo5ms/30ms、安全/异常恢复/SLE/长测及 M0～M5 保持未完成。

### 首轮 ON 原始输出暴露的离线类型错误

软件提交 `800d2edfd433cedc880993bd9fca4c405197d2db` 后，同 G305/T301 的 OFF→ON 已
各完成一次正常控制/正式 PCM 生命周期。ON G305 的 2 个完整迟帧进入正式回调，原
HOST_LATE=2；T301 未触发。query 与 public ledger 均无预算/未知错误，资源正常退休。
这些计数不能证明这 2 个特定帧已经实际消费；现有首 4 样本多为开流早期 v2，尚缺晚期
v3 的逐序号消费见证。普通有效回调/消费总数与协议超差继续分开，尚不声称性能改善。

第一次 PHY 离线分析在 `LATE_COMPLETE_PUBLIC scope=local-policy-not-protocol-success`
上抛 TypeError：共享 `_row` 返回必需数字字段及额外文本，原代码错误地对所有 value
做数值范围比较。fixture 当时漏了固件实际输出的 scope。这不是固件异常、内容错误或
资源泄漏。修复为只验证明确数字列，并强制 scope 为原本的本地策略声明；fixture 补
真实文本及缺失/错误 scope、负计数负面。231 工具复测通过，两端新 ledger 可对账，
旧 layered 在 kept 非零时仍失败，不改成假通过。初次输出/traceback 复制保存在
`control-late-owner-on-g305-20261106-r1.analysis-before-scope-fix/`；原 UART、campaign
和 reset offsets 未修改。正式软件/硬件整体判据、runtime budget 的失败继续保留。

离线 kernel context CLI 的旧 version1 R1 scope 检查也不认识 ON 的 version2，导致首轮
两端报 missing/duplicate context。现在只按 campaign 已严格校验的 paired late revision
选择预期 scope（OFF1/ON2），所有 owner/counter/timer/ring 检查继续走原验证，不接受任意
混版；新增交叉拒绝测试。232 项工具通过，首轮 ON 重放 frozen context/schedule/relay
可对账，见 `.kernel-context-r1-version.json`。初次失败 JSON 保留；这只是工具语义接入，
不是缩短 Host 等待或放宽 runtime budget，后者原失败仍在。未改固件或原始 UART。

## 两板交替对照：策略可达，不构成性能通过

软件 owner 提交 `800d2edfd433cedc880993bd9fca4c405197d2db`，离线修复分别为
`6b2cf1ff`（scope 文本）与 `d8474932`（严格 R1 scope 版本）；后两项不改固件。
实际顺序为 G305/T301 OFF→ON，再交换实际镜像为 G301/T305 ON→OFF。8 次应用烧录
均 metadata reset_exit/flash_exit=0、无 timeout、包/签名哈希与所选 build 一致；没有
Hub 操作、LA/GPIO 或音频外设测试。基线仍是隔离加密 1440B/10ms、60ms/100ms、原
无线及 11/25，不把这组实验说成最终 stereo5ms/30ms 或320B基线的新验收。

每行源跨度为实际首末 PCM 生成完成，不是观察时长；4 轮观察实际分别100.204、
100.033、100.053、100.035秒。源无 submitted 拒绝或 skipped，首末跨度约59.989～
60.030秒，source-until-close 精确值另留 summary。环境未作干扰/距离/频谱标定。

|顺序/策略|接收端|源跨度us|正式有效RX|数字消费|补零|native错误|push准入迟|完整Host迟派发|保留并正式回调|
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
|1 OFF|G305|59989123|5946|5940|54|54|0|0|0|
|1 OFF|T301|60029643|5901|5897|99|99|0|0|0|
|2 ON|G305|59989910|5932|5927|68|64|4|2|2|
|2 ON|T301|60029766|5892|5888|108|108|0|0|0|
|3 ON|G301|59990293|5941|5935|58|55|3|7|7|
|3 ON|T305|60019994|6000|5996|0|0|0|40|40|
|4 OFF|G301|59989927|5945|5940|54|54|1|0|0|
|4 OFF|T305|60020032|5986|5982|14|2|0|12|0|

源跨度是该板本地发送源、RX 是该板接收方向，表中两列不应当作同一单向分母。按
有效会话逐序号计算严格交付率仍须对应对端源边界，不能把观察100秒×100作为分母。
各类 descriptor/准入/派发/补零的统计窗口也不完全相同，不机械相加解释每一帧。

- ON 的49次 query 均 kept，公开 accepted/dispatched也均49；budget/unavailable/
  errors、ingress_expired、refused_before均0。原 HOST_LATE 全部保留，无 push 门槛
  放宽。两映射均实际触发，且正式应用逐帧校验没有内容/重复/乱序、ISR应用回调或
  缓冲溢出错误。新版本单PDU/静止 ledger 两端均一致，旧 layered 在 kept 非零的
  三端仍保持原失败，不将旧判据改造成通过。正常循环不覆盖未知 query/耗尽/STOP
  竞争的硬件负面，这些本轮只有模型覆盖。
- ON 总正式23765/消费23746，OFF23778/23759。不能据此归因策略优劣：native错误
  随轮次明显变化，同一板换角色也有不同等待。本轮只证明保留内容可以进入正式
  回调，不证明49帧逐序号实际消费；首4 RECEIVE_TIME 都是早期v2，没有晚期v3消费
  样本。正式内容成功不等于协议目标按时、数字消费按时或端到端达标。
- 回调超本地2ms按上述行依次37/37/168/54/167/347/48/248，分布完整保留，ON合计
  736、OFF370。原source job声明3ms超次数：OFF1797/11/1751/60，ON5224/1/5500/90；
  ON总10815、OFF3619，两映射G端均明显更多。job包含其边界内工作/抢占，不能直接
  等同于接收H或纯CPU；仍是不能授予Host可靠上界、也不能称性能改善的观察。ON最大
  job6361us、OFF6099us都只是有限max，不是WCET；预算不足不能靠扩大队列/缓存掩盖。
- 实际消费本地 completion-before→consume-entry 范围总体57279～62606us，超60ms
  目标的消费样本合计45488，计划消费迟到最大2017us。仅是本地软件完成括号与执行
  偏差，不能直接当作标准源生成→对端消费时延；physical_bound_verified始终0。
  未做外部LA校准，不能判100ms或30ms通过，也不改变reference_us的源生成定义。
- 四轮 TX 共48014项提交/原生装载/安全返回/Host收集完全相等，全部UNCONFIRMED，
  最终free=2、queue/inflight/done=0；正常终止有ACK或对端通知，公开RX残留及原生
  txpd/buffer均0。正式47543=消费47505+STOP后取消38；无callback前/后过期，停止后没有
  重复释放证据。正常4轮清理不替代1000次启停、故障恢复、安全负面或普通SLE回归。
- 实际Host峰按表顺序4004/4004/3812/3432/3432/3812/3432/3604B，size8192、overflow0。
  本候选正常阶段满足≤7KiB工程门槛；不是ROM/IRQ/context或异常/加密所有路径上界。
  SRAM/代码预算仍见软件节，不能用实际栈峰与静态组件数相加声称全机已核算。

原始运行分别为 `artifacts/ws63-audio/control-late-owner-{off,on}-g305-20261106-r1/`
及 `control-late-owner-{on,off}-g301-20261106-r1/`，保留所有 reset 前前缀和原
control-result FAIL。PHY按已记录reset偏移及唯一PCM boot选取，选后未见异常/FAIL；
这不删改原总体判据。原 runtime-budget 四轮仍失败，初次类型/旧版本工具失败也留存。
独立汇总=`late-owner-hardware-summary-20261106-r1.json`；每轮 `.analysis-commands.json`
与 `.runtime-time-summary.json` 保存离线命令/退出码/输入SHA。G305首轮ON的原kernel
失败JSON及修复后 `.kernel-context-r1-version.json` 均保留，不覆盖旧文件。

复现使用各 build driver-command.json 生成新目录，再执行（会写应用及复位，须沿用
已有设备授权；以下是本轮命令的重现模板，不冒称工具自动捕获的完整driver argv）：

```sh
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/iso_probe/serial_flash.py SERIAL artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_FLASH --entry ws63-audio
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build artifacts/ws63-audio/G_BUILD --node2-build artifacts/ws63-audio/T_BUILD --client-serial G_SERIAL --seconds 100 --full-window
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN
python3 tools/ws63_audio/kernel_context_evidence.py artifacts/ws63-audio/RUN
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json
```

当前设备为**OFF G301/T305**、正常停止，ON默认仍关闭。统一硬件/工具/说明哈希索引
`late-owner-hardware-evidence-20261106-r1/index.json`，提交号另存receipt。下一小里程碑
优先补有界的v3序号→实际消费/超差见证，再定位ON下源job及Host派发代价；不得把
3ms/E0条件签给业务planner。新旧时间轴/在途帧的0x25/26正常更新、物理时钟/LA误差、
最终AUTO与stereo5ms/30ms、安全/恢复/SLE/长测和原M0～M5全部继续未完成。

## 接续：迟帧副本退休与有界消费见证（软件候选）

接续硬件结论 `175960e98c1abd93c3e014c4f445ba13ce3dd9ba`。上一轮49帧正式回调已被证明，
但没有晚期逐序号消费样本。本候选不改变r1/2ms、准入、剩余预算判定、播放时间轴、
无线参数或60ms/100ms；不把ON源任务超预算更多解释成已定位的单一根因。

公开 core 在原固定 RX 槽的实际退出点新增6个64位子计数，不增帧池或指针：

- `late_complete_sink_selected`：数字sink选中非缺失v3副本；单独不证明回调存在。
- `late_complete_sink_returned`：实际consume回调已返回；没有回调则为0。它本身不证明
  回调内容、播放按时或物理输出，仍需endpoint的逐帧内容校验/有界序号见证及独立时限。
- `late_complete_cancel_before/after`：原clear_receive中按正式回调前后分别退休。
- `late_complete_expire_before/after`：rx_poll或sink清理过期副本，保持原到期/补零策略。

正常静止时须同时对账 `accepted=dispatched+cancel_before+expire_before`，以及
`dispatched=selected+cancel_after+expire_after`，`returned<=selected`。原refused_before
只统计原正式派发前的拒绝，保留语义；新expire_before覆盖全部副本过期出口，不能
将其与RF错误或budget_before混为同一计数。live有在途槽时不能套静止等式。

ON复用原4个RECEIVE_TIME槽，首2个普通、首2个v3正式回调各保留自己的身份；不覆盖
尚待消费的旧样本。消费匹配增加parent约束，并沿用generation、frame、16位SDU序号；
仅有效非补零实际consume回调才记consume_enter/validated/due。跨parent、代次、序号及
补零不能冒认消费。样本保留原metadata/projection epoch及play grant快照，实际due另
存。时钟跟踪可能改变后续轴，因此输出actual due与grant的差，不能把差直接叫时钟
漂移或静默要求两个观察必定相等；快照仍不是资源租约。

`audio_stats` C结构增加48B，整个组件及调用者必须一起重编译，不可混用旧布局。
内部元数据和标准线上PCM不改。ON清单新增typed `pcm_late_retirement_version=1`，两端
必须匹配并依赖已启用late policy；旧ON缺字段仍按0解释。campaign完整转发，PHY仅按
声明验证新quiet `LATE_COMPLETE_RETIRE`及`RECEIVE_TRACE_POLICY`，拒绝未声明的新行。
旧4轮PHY JSON在新工具下重放逐项一致，不把旧无退休证据重新解释成消费成功。

新`test_late_endpoint_trace.c`使用真实core、正式endpoint校验和数字sink，复用既有
native/time fixture；覆盖两应用角色、65535→0序号回绕、晚期采样、消费、任务失期清退、
跨身份及补零。原late_complete pipeline模型增加取消前后、过期及无消费回调分区。
这些是主机模型；尚不能计为新硬件、异常恢复或M0～M5验收。首轮因模型误写匿名类型
名而编译失败、工具fixture误改通用取消计数而失败，原输出保留，修正的是测试。

软件候选验证冻结：普通 `late-retire-model-20261106-r3`267/267、大池
`late-retire-pool-20261106-r2`268/268，ASan+UBSan；`late-retire-tools-20261106-r3.log`
233项通过。四份 `build-late-retire-{on,off}-node{1,2}-20261106-r1` SDK成功，清单
575/508/574/507项SHA全部匹配；两最终模型及四SDK各274份C/H和两份CMake与当前一致。
ON实际ELF沿用10项owner/current-axis链接检查，并核对新quiet marker实际存在；旧4轮
PHY重放不变，见late-retire-historical-replay-20261106-r1.json。未将旧固件结果算作本候选。

ON签名SHA256 node1=`0269f16a7b5d7a67ba643af49f1388e37c0e3189ead600a72dc0babb9285b6ea`，
node2=`1e01a6eb38440f0dad801febc599948bcfe0e1c75727a9ff3683a95d39287507`；OFF分别
`9c05868d7f4f0741df6b8fbf7ddfd6b7fd69a54256699c36a8c8e0bc69360b61`、
`de0b41e2f4b7e75b3bea796204fabf6a57e6313debd2cbe9c7c773167ebac9b7`。精确构建argv/cwd
在各driver-command.json。OFF因C结构/core计数布局改变，与上一固件不再逐字节相等；
旧对照固件及证据全部保留，不把新编译等同旧硬件验收。

组件SRAM输入ON157055/RW157027、OFF157005/RW156977B，较同模式上一候选分别+242/
240B：control+48、platform+48、endpoint+146/+144（已有统计快照及两个采样quota字节）。
代码RO ON210057/210195、OFF207937/208075B另账；不是厂商全栈/动态/任务栈/EM预算。
所选OPEN仍2736B，clear_receive入口16B，periodic poll128、late_window48、owner query112、
core rx_poll64B保持。它们不是完整峰值，需本候选硬件重测8KiB/≤7KiB工程余量。

无设备操作复现：test_host.py NEW --sanitize；另加--pool-1440跑大池，现有工具unittest、
stack_audit.py和verify_evidence.py沿用前节。final proof为
`artifacts/ws63-audio/late-retire-software-proof-20261106-r1.json`，统一
`late-retire-evidence-20261106-r1/index.json`及提交receipt保存所有中间失败和原始产物。
本软件freeze未烧录或复位。后续两ON角色验证晚期样本实际消费，再返回OFF做正常控制；
不挪r1、扩大缓存或承诺Host/clock可靠界，M0～M5及最终业务目标保持未完成。

### 消费见证第二映射的失败采集与复位边界修复

首轮新ON G305/T301已得到40个retained副本的真实sink返回（1/39），并捕获3个晚期v3
消费样本；它们不是上一版49帧的补录。第二映射 `control-late-retire-on-g301-20261106-r1`
被严格正常分析拒绝：301的reset_offset=0，raw偏移101含被复位截断的旧`[AUDIOCTRL]
FAIL`，PCM BOOT在1108。选后有真实应用/退休日志，但不能据此豁免整段reset window，
本轮保持“采集窗口含失败，正常成对验收未通过”。原数据及失败JSON完整保留。

实际源码证实原offset记录在Popen前，OpenOCD初始化至assert前旧实例仍能输出；这与
本片段一致，但不能据此把任意FAIL都叫旧实例。改进的是下一次采集的实际操作/证据：
initial nRESET assert后echo一次，保持3秒；Host继续原样收集两端UART，观察assert至少
0.5秒且目标UART至少静默0.2秒、尚未观察release，才记录新offset及边界receipt。若
marker缺失/重复、先release、持续有字节或超2.5秒，停止本轮且不自动再复位。旧字节
不删除；这不是物理USB传输延迟或nRESET边沿误差上界，后续窗口有FAIL仍原样失败。

正常复位完成另核对assert/release唯一、有序和进程exit0。新manifest记录boundary
version1、每板receipt及原host process起止/所有UART偏移；严格child replay要求新receipt
和reset log一致。旧version0按原方式重放，不变更旧失败。故障注入保留历史100ms hold，
不把initial长保持变成新的故障失联时长。campaign自身异常不能因独立analyzer的结果
而返回0。此调整不是协议成功条件放宽，没有改固件、r1、PCM播放时间或本轮失败记录。

`held-reset-tools-20261106-r3.log`237项通过；新增边界模型涵盖延迟旧字节、真实新FAIL、
缺失/重复/提前release/noisy marker、receipt/offset不符和fault hold保留。测试不操作设备。
该工具里程碑提交后先用已烧录OFF跑正常控制，再以新ON固件重做G301/T305，分别记录
新采集证据，不复用或覆盖r1结果。M0～M5及所有性能/物理时钟门槛不变。

## 消费见证硬件阶段：50次返回、5个有界晚期样本，仍非总体通过

固件源码提交 `a1fca2dfa042c2be25d4222bf2293f7f309acea3`；采集工具修复
`06468b178e759b05e017ba8dfbe5eda5c3718eb8` 不改固件。正常证据为ON G305/T301 r1、
OFF G301/T305 r1、ON G301/T305 r2；中间ON G301 r1因上述失败前缀被拒绝，**排除正常
汇总**。观察分别100.038、100.049、100.047秒，实际源跨度另列，不能说连续PCM100秒。
均为48kHz/LE24/mono/1440B/10ms隔离档、原无线与11/25、60ms/100ms、2ms cutoff。

|运行/端点|实际源跨度us|正式RX|实际sink|补零|native错误|push迟到|Host迟派发|v3 sink返回|v3消费样本|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|ON G305 r1|59989781|5956|5951|44|41|4|1|1|1|
|ON T301 r1|60029627|5921|5917|79|80|0|39|39|2|
|OFF G301 r1|59988690|5940|5934|60|56|4|0|0|0|
|OFF T305 r1|60028719|6000|5996|0|0|0|0|0|0|
|ON G301 r2|59990658|5880|5875|120|117|1|10|10|2|
|ON T305 r2|60040365|5999|5995|1|1|0|0|0|0|

源跨度为该板本地发送源，RX为该板接收方向，不互作单向分母。descriptor/准入/消费
窗口有边界差，不能将几列强行相加逐帧归因。50次kept/公开accepted/dispatched/sink
selected/真实consume returned一致，取消/过期子计数均0；3条正常run的所有副本退休
分区成立。正常ON T305未触发v3，仍缺其有效正常采集下的该分支见证；被拒绝r1中的
20次仅保留为失败捕获诊断，不借它补足此边界。预算耗尽、未知query、慢消费/STOP
竞争本轮仍只有模型覆盖，不以正常退出代替异常验收。

5个v3样本由正式内容校验后的callback捕获，并在实际非补零consume中按parent、gen、
frame、seq匹配；原metadata的epoch、mapping、grant及实际due分别保留：

|端点/源frame/SDU seq|派发−本地target us|正式callback−target us|consume进入−实际due us|实际due−grant us|completion-before→validated us|
|---|---:|---:|---:|---:|---:|
|G305/5229/5243|2086|2423|377|0|58325|
|T301/101/116|2285|2611|1611|−3|60529|
|T301/252/267|2293|2603|1070|−1|60926|
|G301/731/746|2285|2611|994|0|60598|
|G301/2531/2546|2139|2452|1053|0|60631|

这些消费有正的执行偏差，不能称严格按计划时刻执行。它们的本地差值不等于源生成
到对端消费，physical_bound_verified仍0；没有LA/跨板校准或模拟音频测试。grant到due
的−3/−1us单独呈现，不将其叫已测物理漂移，不按实际到达重新锚定，也不移动r1抹掉超差。
固定有界样本不是50帧逐包时延分布/上界；50次真实回调返回是独立的全体子计数。

3条正常run正式35696=消费35668+STOP后取消28。所有正式内容、重复、乱序、缓冲溢出、
ISR应用回调错误均0；36010 TX原生装载/安全返回/Host收集相等，仍UNCONFIRMED；公开提交36013中另1过期、2失败在未下交前终结，最终free2、
queue/inflight/done和公开/原生RX/txpd/buffer均0。8次flash metadata reset/flash exit0、
无timeout，签名与选定build一致。Host峰按表顺序3604/3796/3604/3432/3432/3432B，
size8192、overflow0，正常阶段满足≤7KiB工程门槛；并非ROM/IRQ/context/安全异常全路径界。

原控制总判据及runtime-budget三条均失败；ON G301 r2的PHY总观察也保留exit1，原因是
`r1_matches_rx_target`：identity/窗口首4为SDU15～18，正式R1派发首4为16～19；16～18
的三个target完全相等，19没有窗口快照。它是**有界观察覆盖缺口**，不是已有证据证明
19的时间错误或无线丢包，也不能只把“四条全匹配”门槛改成三条让本轮通过。后续应在
未来固件复用槽按相同业务身份采样，不能扩成无界日志；当前旧结果保持。所有新v3副本
与消费账、格式/正式CRC样本/资源观察各自报告，不覆盖该失败。

源job超声明3ms次数按表顺序2888/0/2198/96/2734/444，正常ON同G301/T305映射仍高于
OFF，不能宣称本候选优化了CPU。最大job按表6320/2839/6200/5342/6337/5997us都是有限
观察，不签Host上界。本地completion-before→消费入口总体57110～62922us，计划消费
迟到最大2604us，仍不是校准E2E。本轮未改A/R/FT/G/无线/SDU周期或播放期限，不签
3ms/E0给业务planner，也没有完成0x25/26正常切换或M5交付率/时延。

复用既有kernel/relay冻结窗，通过同parent/gen、16位SDU序号及**完全相同target**，将
5个v3消费样本与R1失败槽关联，未按邻近脉冲或最近时间猜测。原始首个failure观察与
query后的派发观察另记；窗可重叠，不求和冒充CPU或唤醒因果。T301/frame101的同一
SDU有target→timer75us、timer→enqueue1689us、enqueue→Host112us、Host→首failure339us；
notify-return→wait无完整同票据依据仍UNKNOWN。它支持继续核查relay/Host等待，不能
据此直接认定关中断、WLAN或某优先级是唯一原因。ad-hoc join初版误写VALID=1而断言
失败，已按本机头文件的VALID=0纠正，初版保留；未改原始输入或标准状态定义。

原始 `control-late-retire-*` 及 `.selected-timing/` 保存完整UART、严格复位/唯一boot
选择依据、原判据、命令/退出码和独立JSON；r1拒绝记录未覆盖。汇总为
`late-retire-hardware-summary-20261106-r1.json`，同帧冻结关联为两ON正常run的
`.late-frozen-join.json`。统一索引 `late-retire-hardware-evidence-20261106-r2/index.json`，
提交号另存receipt。当前设备为**隔离ON G301/T305正常停止**：OFF回归后为重做采集再次
部署了ON；软件构建默认仍OFF，旧对照固件/备份都保留。

下一里程碑：先消除首4身份观察的错位，并审计timer/relay→Host的真实可接入路径，
在本机ABI/任务与资源约束得到证据后减少重复等待；不重做时隙计算器，不靠扩大队列
或单改2ms隐藏问题。Host/物理clock可靠界、业务自动初选/正常更新、最终stereo5ms/
30ms、安全/异常恢复/普通SLE/长测及原M0～M5继续未完成，goal ACTIVE。

上述同帧冻结关联已复用到正式`kernel_context_evidence.py`，仅在paired
pcm_late_retirement_version=1时增加late_sink_schedule。它重新使用同输入的有效消费时间
与relay/ring结果，以parent/gen/SDU低16位/exact target匹配；没有首4覆盖时明确UNKNOWN，
不挑最近时间，匹配到错误status/kind或倒退时间则拒绝。`joined`与`captured`分别报告，
不能把input可解释当成所有帧都有冻结窗。238项工具测试通过，两正常ON的新增
`.kernel-context-joined.json`分别关联3/3、2/2样本，旧JSON及原PHY/runtime失败不覆盖。
本项只读，无新固件、复位或设备操作，正式工具/测试/README随阶段结果纳入Git。

独立冻结前的范围校验首先把公开提交36013误写成原生退休总数并断言失败，原脚本/失败说明留r1。复核TX_OUTCOME与TX_LEDGER后，原生为36010、公开另expired1/failed2，逐层总账成立；这3次不是空口未确认，也不是下交成功，触发路径尚待进一步核查。没有改固件或完成状态让其通过，最终证据索引为r2，r1不计成功冻结。
