# 接收缓存与绝对数字播放轴，隔离候选 v1

2026-11-05，前序b59f2dadd。goal ACTIVE，原M0～M5和stereo5ms/30ms目标均未完成。
本阶段接续delivery-time-contract.md的第二项：修正真实数据路径的缓存起点，保留旧策略。
不改A/R/FT/G/P、PHY、2ms准入/派发规则、PCM载荷、credit或池容量。

## 已实现的接入

新增默认关闭的`--pcm-receive-budget`，必须使用service-timing，排除旧arrival tracking和
尚未适配的period-switch实验。SDK将同一宏传给全部组件源，平台设置独立后端策略位。
`pcm_receive_budget_version=1`在两端manifest/campaign必须严格匹配，混用旧/新策略拒绝。
正式时间元数据v1保留；新模式交付v2，旧模式执行原逻辑。标准SDU和线上协商编码不变。

| 环节 | 新逻辑及依据 |
|---|---|
| 原生→任务装配 | ISR队列/所有权不变；原12个装配槽中，最后片append/有效性确认之前和之后各读真实任务时钟 |
| 接收缓存参数 | `receive_init`从当前已配置sink AP2的QoS读取buffer_ms×1000；经budgeted assembler附到v2元数据，不另造60ms常量 |
| 完成时刻 | completion_valid及complete_before/after包围软件完整SDU确认；不是RF到达，区间宽度含复制、验证、抢占/IRQ与读钟开销 |
| 首次播放 | `audio_receive_clock_begin`选complete_before+B。相对真实软件完成，计划缓存为[B−区间宽度,B]；区间不确定性不能授予额外等待 |
| 后续播放 | core原绝对序号/cursor推进；只在首帧或失步后预缓冲时建立新轴，不逐帧按到达+B改期 |
| 时钟跟踪 | 保留首次play−protocol target的相位差，使用后续条件协议投影区间作残差；预测已在区间内则不移动，区间外以1/64增益、每观察≤P/1000调整未来cursor |
| Host抖动 | 完成→周期判定→正式callback单独捕获；Host实际到达时间不进入新的相位误差，不据此声称源/无线漂移校准 |
| 恢复 | loss取消旧复制并清新clock状态，旧静音钟可继续；恢复首有效SDU建立新绝对轴，目标不再向旧静音节拍向后取整 |

首次准入时预算已用尽，返回TIMEOUT，不以now+B重置预算。缺失/旧版/坏完成信息、不同缓存参数
或调度epoch不会自动降级成旧策略；新配置/生效必须有正常生命周期隔离。clock读失败保留装配
所有权，实际服务进入现有fault/退休路径，不用0伪造完成时刻。完成但原2ms规则已拒绝的帧仍失败。
reference_us仍专指CALIBRATED源生成时刻；本候选仍LOCAL，不能计算校准的跨端E2E。

消费保留原绝对机会和有界追赶：错过一整个机会的旧帧不能挤占后续帧。实际任务消费可能迟于
名义due，接收缓存B是计划目标，**不是已证明实际最大值**。独立报告完成起点→实际消费的范围、
超过名义缓存的次数和最大消费迟派发，不将它们归为空口错误或假定标准给了统一容差。
原100ms校准/本地驻留保护仍在；本地驻留不能证明源生成→消费100ms，更不能证明新30ms目标。

新增状态均由同一个core/Host所有者持有，metadata/clock及首4旁路记录固定容量；无新PCM队列、
逐帧堆或ISR应用回调。首4 RECEIVE_TIME关联parent、stream、SDU序号及测试frame，保存完成区间、
周期判定、正式应用入口、计划消费、sink入口和内容验证后时刻。没有收到、补零、内容失败或
被停止取消的记录不能标成实际有效消费。此固定记录不随2^16序号回绕覆写旧样本。

## 模型、构建与审计

- 默认host-receive-budget-20261105-r4 230/230，大池r3 231/231，ASan+UBSan通过。
  包括旧全部模型、新core预算边界/慢Host/序号回绕/失步/停止与credit、新真实service初始化，
  以及复用同一端点/绝对timer的10ms与20ms唤醒模型。
- 两端点×三种显式模型漂移（−500/0/+500ppm）、每次模型源450秒，叠加Host准入抖动与
  确定性缺帧，正式模型回调、补零、timer选择及池回收均检查。是模型持续时间，不是真机长测。
  单独协议投影跟踪模型5000次/档；零漂移不会因Host抖动移动播放轴。
- 工具88项通过。新增receive_budget_observation只做接收端本地顺序/身份/消费账检查，
  full_acceptance固定false；原control整体判据不放宽，旧arrival观察器在新策略上不适用。
- node1 build-receive-budget-node1-20261105-r3、node2 r1串行构建通过；清单462/462及463/463，
  两端各255份C/H与当前源码一致。signed SHA256分别
  `b9effa2b9863c3b22b1ab1fcd6b84073941ee3b5964f47b27be1662d1187295f`、
  `9d9b603c359c8254587086131be91069b008d90ad3bd388713defc5ed4ad27d3`。
- node1 r1保留为调用边界审计失败：playout_poll被编译器内联进audio_poll，已核对最终ELF
  的真实调用并要求该边存在；没有仅搜索函数名字放行。r2保留GCC缩进Werror，r3修正后通过。
- 两端组件SRAM输入146345B、其中RW146317B；不是整机RAM。相对b59f增加1666B元数据，
  原载荷池未扩容。代码/RO与完整分项见stack报告，动态、厂商全栈、EM另账。
- 所选OPEN/构造2720/2896B非完整峰值；RX128B、deliver224B、core ingress80B、audio_poll112B、
  clock begin48B/adjust32B、quiet sample report112B。间接/ROM/IRQ/context未知，真机水位另测。

## 仍需闭环

现有Host影子planner仍把整份buffer_ms作交付后的额外sink_delay。这是明确的旧模型语义缺口，
不能将其成功/失败直接当新接收预算的执行证明；实际AUTO仍执行0。本次先修真实接收/消费轴，
下一独立里程碑将软件完成区间与Host处理界接到audio_iob_service/business、资源租约和planner，
同时保留旧模型对照、具体拒绝原因及正常协商/0x25/26生效边界。不得靠移动r1修饰计数。

完成时间戳仍受Host处理位置影响，并非硬件RF时间。投影还是offset-only条件模型，没有
可靠物理误差界、WCET或端到端时延证明。后续需实测调度等待/不可抢占区、两角色交替对照，
并用已有GPIO/逻辑分析仪按会话/序号关联校验；此阶段不碰音频外设。
数字PCM有效率、原生RX错误、协议交付超差、实际消费、TX_UNCONFIRMED/安全退休、credit和
所有资源分别验收。加密/SLE/恢复/长测/5ms多SDU/新配置支持保持未完成。

复现：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_pcm_profile test_control test_stack_audit
```

SDK复用两个build目录driver-command.json实际argv/cwd，换新输出名、串行运行。
以上命令不访问设备；serial_flash.py会覆盖已授权应用区并复位，control_campaign会复位/捕获。
源/配置/工具/日志/固件/独立校验与提交回执保存在receive-budget-evidence-20261105-r1，
硬件结果单独追加，不用上述主机/构建记录冒充真机通过。

## 5690dcc4 两板硬件记录

实际固件为上表node1/node2，4次应用区烧录及nRESET退出均0，镜像哈希一致；未修改外设或GPIO。
当前安装G301=node1、T305=node2，最后一轮已故障退休并parked，未启动新的源。
三轮原control-result均保持FAIL/exit1，完整原始日志保留，**不能计角色互换或M0～M5通过**。

| 轮次 | 正式有效RX（G/T） | 有效core消费（G/T） | 原生RX状态错误 | Host派发迟到 | 补零 |
|---|---:|---:|---:|---:|---:|
| G305/T301 r1 | 298/298 | 293/294 | 1/2 | 1/0 | 2/2 |
| G301/T305 r1 | 未开始 | 未开始 | 未执行PCM | 未执行PCM | 未执行PCM |
| G301/T305 r2 | 0/0，ENABLE失败 | 0/0 | 0/0，未执行PCM | 0/0，未执行PCM | 0/0，未执行PCM |

正常运行轮内容错误、重复、乱序、公开溢出和ISR应用回调均0；这些数字不证明99.9%。
两端正式有效PCM各429120字节，core有效消费G421920/T423360字节；精确吞吐暂不由观察窗口推算。
G公开提交300，原生接受/装载/安全退休/Host取回均300；T公开提交304，原生均303，
另有1个公开TX过期（非取消、非空口失败）。实际TX结果300/303均UNCONFIRMED，不能叫ACK成功。
正常停止后公开池、原生队列/在途/DONE、TXPD和buffer均0，credit2；TX高水位G1/T2、RX均6。
回调后取消G5/T4，与298−293/294对账；G另有1个STOPPING状态拒绝。

新原因账显示G派发299次=有效298+完整帧Host迟到1；T派发298次全部有效。
该Host迟到为group315，target6247739us、deadline6249739us、观察6249886us，即target+2147us，
比本地2ms门槛多147us。仍计正式交付失败；没有将其改称无线丢包或删除为停止尾部样本。
3个原生RX错误也不据状态聚合推断为已定位的RF CRC/MIC根因，缺帧差额不能仅靠相加归因。

| 接收端本机指标，单位us | G305 | T301 |
|---|---:|---:|
| 完成区间最大宽度（实测最大，非未来界） | 62 | 522 |
| 完成后→周期交付判定最大等待 | 5185 | 6910 |
| 完成区间起点→core消费决策 min/max | 60179/60510 | 59214/61698 |
| core决策超过名义60000us次数 | 293/293 | 274/294 |
| core消费决策相对due最大迟到 | 495 | 1430 |
| 首4正式callback相对周期判定等待 | 1006～1228 | 1072～1129 |
| 首4sink内容验证完成的缓存时长上界 | 60480～60581 | 60808～61174 |

这里的全帧cache统计在core选择帧时读钟，早于consume callback返回；不能冒称全帧
sink完成的最大时延。RECEIVE_TIME首4记录另含sink入口与验证完成，二者分别报告。
下一观测里程碑须补每帧回调返回后的有界统计。全部仍为本机软件时长，CALIBRATED计数0；
没有新外部波形/时钟校准，不能从这些数字判定跨端100ms/30ms通过。60ms是计划目标，
未假设标准容忍上述超差，也未通过移动r1/加宽2ms降低失败计数。

正常轮各自anchor1、预算无效/耗尽0；协议区间跟踪G/T各298次，初次无增量观察各忽略1，
总前移32/6us，后移0。只是条件模型的跟踪观测，不是物理漂移或稳定性证明。
阶段栈水位报告峰值3320/8192B、overflow0；交换失败轮分别最高1904/1904和3224/3796B。
没有把这些有限阶段观测当全部ROM/IRQ/安全/异常路径上界。

观察窗口分别45.186、45.159、45.137秒，不是源持续运行时间。正常轮源配置3秒，G/T有
300/304次生成作业、公开提交300/304；按计划周期的首末跨度为2.99/3.03秒。
**缺少终端实际生成时间戳，实际源运行时长尚未完整测得**，不据TRACE或45秒声称持续PCM时长，
也暂不据这些窗口计算精确业务吞吐。交换两失败轮SOURCE_ORIGIN均无记录，实际未产生PCM。

### 两个交换失败分别保留

- `control-receive-budget-g301-20261105-r1`：两端prehost_parent_down，stage4/5，尚无源或
  ISO/PCM运行。不是缓存/接收交付实验成功，也不能据此归因新播放逻辑；根因未知。
- 同固件仅复位重试r2：父连接鉴权成功，T305 OPEN_PREFLIGHT检查1/result0；随后
  CHANNEL_BUILD_RETIRED为installed1、scheduled0、admission−7、native_status−1、
  retained_at_return0。G301已scheduled1，随后父链reason16断开，事件−3。
  接收预算轴尚未开始工作。初次报告未检查完整PUBLICATION_GUARD，具体分支当时记为未知；
  下文补查纠正此判断，原日志和FAIL保留。不将preflight成功当最终安装成功。
- r2两端SERVICE_CHANNEL_FAULT_RETIRED、FAULT_CONTROL_RETIRED及REARM_RETIRED保留；
  可见公开/原生池、TXPD/buffer、关联/队列均0、credit2，child私有资源退休。
  这仅证明本轮可见资源对账，不是所有异常安全状态或自动恢复通过。

下一步先细分native_start_admit的父快照/参考更新/相位/lead等失败证据，补源实际首末和
sink回调完成统计，再把修正的时间合同接回service/business/planner。原交付率、同步/恢复、
安全/SLE及长测均保持未完成，普通建链偶发失败不能被正常轮平均数掩盖。

硬件原始目录均在artifacts/ws63-audio；独立派生结果以同名`.receive-budget-SERIAL.json`、
`.periodic-causes-SERIAL.json`、`.runtime-budget.json`等保存，未改写原control-result。
可复现离线命令（不访问设备，失败/未执行的轮次会返回1）：

```sh
python3 tools/ws63_audio/service_timing_evidence.py receive-budget RUN/23121305.uart.bin --parent 1 --generation 1 --period-us 10000
python3 tools/ws63_audio/service_timing_evidence.py periodic-causes RUN/23121305.uart.bin --parent 1
```

formal CLI参数/缺失文件/错代次及原工具共88项通过。固件源码仍5690dcc4，不因离线工具/文档
提交改变设备程序。硬件证据索引/复现命令/完整输入哈希见receive-budget-hardware-evidence-20261105-r1。

## OPEN参考时间复核：补查与最小修复

2026-11-05，前序8ae7501f。重新检查同一r2原日志：T305的PUBLICATION_GUARD明确记录
result−7、checks1、stage2、published0，expected_ref127/current_ref128，
expected_coarse/projected_coarse均30042，expected_fine102/projected_fine101。
这是**发布前参考投影严格相等检查失败**的直接证据，纠正上述早期“具体分支未知”。
clock/lead尚为0，不能把本次失败归为lead不足或latch超时；不能把1us差异视为已获标准容差。
原日志、固件、control-result及历史失败均不改写。

`start_owned`原先在translate后验证父快照，却只在构造/消耗child crypto身份后的guard复核
其时间映射。现在复用同一个reference_check，在构造前检查父代次/参考回退、同一已接受wire
instant的重新投影及coarse/fine严格一致性。已知变化返回STALE，由原owner使用新完整快照
重建本地plan；保持wire instant、事务epoch和原deadline，不移动r1或本地已安装anchor。
新检查失败时不构造、不绑定、不消耗子链路身份，admission和precheck分别保留同一失败。
构造前/发布前/发布后的检查全部保留；构造后才变化仍可能安全中止，不能宣称本修复覆盖了
原硬件事件的发生窗口，更不能盲目重用已消耗的key/IV。

未保留资源且未消耗crypto时，原BUSY/STALE重试分支继续生效；首次已知reference失败及
重试次数由会话owner持有，PRECONSTRUCT_REFERENCE/RETRY只在静止任务报告。
无大队列、IRQ内应用逻辑或新增长临界区。新manifest/campaign成对声明
native_reference_precheck_version=1；旧缺字段为0，混用和非整数拒绝。

模型验证先知102→101时构造次数0、无绑定/读硬件钟/身份消耗，下一次同wire成功；
也覆盖构造后变化仍被原guard拒绝、回退/父断开、lead及发布后资源保留。
channel模型验证旧deadline/epoch/wire未改变、重试账保留。默认主机230/230、大池231/231
ASan+UBSan通过；最终默认host-preconstruct-reference-20261105-r3，池r1。
node1最终build-preconstruct-reference-node1-20261105-r2 SDK通过；先前r1保留。
相关工具89项通过，最终SDK清单462/462、255份C/H与工作区一致。
signed SHA256 `2c925938214417cf4e38ff3a122d117ec4cc9c6b9738cb479b066b4332223922`。
组件SRAM输入146401B（RW146373B），增加56B元数据；所选OPEN/构造2720/2880B，
只是选定路径，未覆盖ROM/间接调用/IRQ和硬件峰值。代码/RO188090B不计为RAM。
本小里程碑**未烧录、未复位、未运行两板PCM**，不计交换角色或恢复通过。
其源码/工具/模型/SDK、原失败行、栈审计和独立哈希索引保存在
artifacts/ws63-audio/preconstruct-reference-evidence-20261105-r1；提交号另存commit-receipt。
后续先补实际生成首末及sink返回后的全帧本机统计，再构建成对候选验证交换失败与正式PCM。

## 2026-11-06：统一剩余播放预算，先保留原迟到策略

接续`0612a86197d2af82c0e25d82cec6c70bd91024e5`。原v1原因分账、v2有效完整重组
括号及绝对播放轴已实现，未重复建立时隙计算器。最近14f4be922两板证据见
periodic-identity-cost.md：完整Host迟派发27、原生错误191和有效回调超本地2ms514
是不同证据。24006安全退休/资源0credit2不代表质量或时延通过。

### 同一公式用于service模型和本机时间轴

新增内部`audio_receive_response_slack`：令可用时长D、声明的处理预算H和时钟转换
误差预算E，只有`D > uint64(H)+E`才有正余量；相等也拒绝。两个uint32预算之和用
64位计算，不因溢出变成更小预算。0只表示显式理想/本地模型输入，不产生WCET或
物理校准证明，也不补齐planner的SERVICE/clock proof。

- `audio_iob_service_measure`继续按同一会话绝对轴的最早completion相位包络判断。
  `D = completion_phase_min + receive_buffer`可能为负，先拒绝非正值再转无符号；
  使用同一公式扣除delivery_response和clock_error，保留原PLAYOUT拒绝和事务性输出。
  这与原代数判据等价，不把receive_buffer再作为交付后的整份sink等待。
- `audio_receive_clock_begin`的首帧/失步后重新预缓冲也复用严格零额外预算判定，
  目标仍是complete-before+B，不是应用到达+B。原时钟/metadata/overflow检查和先验证
  后发布保留；本次不更改此策略的任何接受边界。
- 新纯函数`audio_receive_clock_window`将指定序号映射到已有cursor：
  `play = next_due + uint16(sequence-next_sequence)*P`。旧/半圈歧义序号拒绝；乘加
  检查64位溢出。即使sink还没追赶，也只查询该序号原有机会，不移动cursor。
  准入的排他边界是`admit_before = play-H-E`，查询时刻必须严格早于它。

### 任务所有者的只读查询及边界

私有backend新增`audio_backend_playout_window(ctx, rx_handle, schedule_epoch,
sequence, response_us, clock_error_us, out)`，输出独立`audio_playout_window` v1：
observed/play/admit-before/slack、generation、schedule epoch、mapping sequence、
序号和声明预算。它不是`audio_rx_info.delivery`新版本，旧v2/`reference_us`语义不变，
没有新的线上参数或能力位。

查询在同一core锁下核对当前RX句柄/会话代次、已接受schedule epoch、实际状态和时钟
floor，再使用已有序号/播放cursor。任务外、poll/应用回调重入拒绝；STOP、失步、
待同步事件或重新预缓冲期间不提供窗口；无已建立时间轴返回BUSY，不能凭查询制造
首帧arrival+B。旧代次/epoch/已播放序号不能取得新会话窗口。时钟检查使用最后poll/
已接受RX的floor；查询不记住前一次查询时钟，更不构成新的时钟跟踪或物理校准。

输出失败不变，查询不申请/借用载荷、不改池、credit、状态或cursor，也不是资源租约。
成功只表明该条件模型下的剩余时间，不能据此绕过push门槛、正式RX门控、PCM有效性、
容量、security/父连接、accepted transaction或原native所有权检查。未来使用者必须在
发布前重新核对完整协议身份/时间/资源，不能把快照当成跨回调持久授权。

### 软件验证及实际安装范围

新边界复用`test_receive_budget`和`test_iob_service`，未新增重复工具：

- 50000组固定种子、独立128位oracle对照，覆盖16位序号回绕、半圈歧义、已过期限、
  64位绝对时间溢出、两个32位预算求和和输出失败不变；另有明确边界前1us/恰好边界/
  边界后1us、0与非法周期。它不模拟真实TCXO校准。
- 301组service最早完成包络与绝对播放窗口交叉检查，包括负/零可用时长及恰好耗尽。
- 实际core查询模型覆盖无anchor、错误handle/代次/epoch、ISR/正式回调重入、过期前驱
  与未来帧、尚未追赶的sink、radio loss/restore与重新预缓冲、STOP/START的新旧事件，
  核查context/池/credit完全不变及最终资源清空。既有慢回调/连续迟到/取消模型继续运行。
- 最终普通池`playout-window-model-20261106-r2`264/264，大池`playout-window-pool-
  20261106-r1`265/265，ASan+UBSan通过。早期model r1只差随后补充的header契约注释，
  不作为最终270份C/H逐字节一致证据。工具日志`playout-window-tools-20261106-r1.log`
  为53项通过；不是硬件/空口或新的安全负面验收。
- 两节点`build-playout-window-node{1,2}-20261106-r1`SDK构建成功，清单509/502项SHA
  全匹配，最终两模型/两SDK各270份C/H及host/component CMake与当前完全一致。
  node1 signed SHA256为`ec639bb2fa28696c8ded0f9619b73e3ce80641d566a803f78f1a4f1298263460`，
  node2为`cb8867536bcec8a89dcae9894a7604fd4011ffde6a7c57c4f84db2df58fe5731`。
  两端实际ELF FUNC内`audio_iob_service_measure`调用共享slack，first-anchor检查由编译器
  内联严格判定。尚无生产调用者的window query被GC，最终ELF不含这两个查询函数；
  不把模型中的调用当真实固件已执行，更不能声称迟帧可用策略已安装。
- 组件静态SRAM输入156261/RW156233B不变；非SRAM代码RO206317/206455B，较14f4
  各+50B。实际service入口栈384→400B、begin48B保持、slack0B，所选OPEN2736B保持。
  node1编译器报告未链接的query112B、纯window16B，只是入口报告，不是完整调用峰。
  ROM/间接调用/IRQ/context/其它异常不在此界内；8KiB/≤7KiB仍需实际策略接入后测量。

本里程碑**未烧录、未复位**。两板仍为14f4be922的G305/T301正常静止；旧两轮PHY用
当前工具重放与原JSON一致。旧`push now>=target`拒绝、完整帧`now>=target+2000`输出
LOST、v2拒绝HOST_LATE/超cutoff metadata、公开正式回调及绝对sink执行规则全部保持。
没有把2ms改成另一常数、移动r1或准许过期帧挤占后续播放。

下一步在此预算接口上设计**显式隔离**的完整迟派发策略：必须保留协议超差、完整状态
及独立原因；超播放预算不得交付、不能在每帧到达后重置时间轴。先完成相应版本化、
check→publish间钟推进/慢回调/资源满/新旧代次负面，再接真实owner调用和两板交替对照。
Host/时钟可靠上界仍UNKNOWN，AUTO正常0x25/26协商、生效/回退及M0～M5全部未完成。

复现（编译与只读审计，不访问设备）：

```sh
python3 tools/ws63_audio/test_host.py NEW_WINDOW_MODEL --sanitize
python3 tools/ws63_audio/test_host.py NEW_WINDOW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit test_service_timing_evidence test_stack_audit
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_STACK
```

精确SDK argv/cwd、ELF/map/签名固件与SHA、.su、实际FUNC/call、全部中间模型/源快照、
主机/工具输出及独立证明`playout-window-software-proof-20261106-r1.json`均在artifacts。
统一索引`playout-window-evidence-20261106-r1/index.json`，提交号另见同目录commit-receipt；
源码/测试/说明按本地小里程碑提交，原无关.gitignore和tools/iso_probe文件未混入。

2026-11-06 接续59001776：组件v3完整迟派发策略及真实periodic→core→正式callback→
sink的主机模型已实现，独立playout字段保留HOST_LATE/原cutoff，复制及正式回调前
均按当前轴重查。过期/队满/停止/旧phase不放行，未知query错误保留槽和kind4超差。
265/266 ASan+UBSan、122工具及两节点默认SDK成功，尚未注册WS63 owner或成对构建/
观测版本。不能把模型或默认SDK称作已启用新策略；旧设备/旧判据不变。具体语义、
栈/SRAM增量、固件SHA和下一接入条件见late-complete-policy.md，完整goal仍ACTIVE。
