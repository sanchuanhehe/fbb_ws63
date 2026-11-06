# 完整迟帧的剩余播放预算：组件实现，尚未在设备启用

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
