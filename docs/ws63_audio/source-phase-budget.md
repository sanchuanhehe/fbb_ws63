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
