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
