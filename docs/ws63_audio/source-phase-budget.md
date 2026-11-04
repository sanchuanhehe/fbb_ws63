# 从实际收集与接收期限选择源相位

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

上述软件／离线工具不烧录、复位。两板硬件待源码提交后执行，先同G301/T305再交换，
核对实际origin、任务job、credit／资源、期限、正式内容与数字消费；不能挪用f5e4a064
结果。若仍有原生RX错、拒绝／迟到或预算超限，保留失败并继续处理。
实际业务初选／无线更新、多SDU／flush、物理校准、stereo5ms/30ms、安全恢复、
普通SLE和长测及全部M0～M5继续ACTIVE；本实现不替代3322／3372完整排表／自适应机制。
