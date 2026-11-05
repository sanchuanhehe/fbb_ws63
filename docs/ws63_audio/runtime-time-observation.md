# 源实际运行与数字消费返回：本机观测 v1

2026-11-05，前序3526ec76。此里程碑补观测，不改变丢弃、周期、缓存或无线策略。
goal ACTIVE；48kHz/LE24/stereo/5ms/双向1440B/4MHz/AUTO/≤30ms及原M0～M5均未完成。
本次SDK沿用当前1440B/10ms mono、60ms缓存/100ms诊断候选，与批准目标分开。

## 边界及版本

`audio_pcm_endpoint.c`在实际PCM生成成功返回后，以现有`generate_done`更新SOURCE_RUN。
生成与公开提交接受分开：即使随后无credit/队满，已生成的一帧仍计generated；生成失败不计。
记录本端TCXO首末实际完成时刻、首末source index、stream generation和parent代次。
每次START清空该流记录；它是最后一个source stream的观测，不冒称core整个寿命或多次重启之和。
首末时刻之差是**实际生成观测跨度**，不是两点之间无间断运行的证明；index跳跃、提交拒绝、
source job和丢帧计数仍需独立核对。生成耗时/抢占已包含在完成后读钟位置，不拿计划origin代替。

首次source关闭边界另存`stop_observed_us`及`stop_kind`：1本地主动STOP决定、
2本任务观察到公开STOPPING、3接受应用停止请求、4故障出口、5STOP完成/终态回退。
只保存首次；后续清理、重复停止或45秒捕获结束不能延长此区间。这是**本端观察**，
不是对端STOP发出时间、硬件射频停发或资源退休时刻。未运行、未观察到关闭或时钟倒退
保持不可用；不以配置3秒或TRACE窗口补出未知的实际时长。

`audio_core.c::sink_poll`保留旧RECEIVE_CACHE决策时刻统计。固定槽被正式RX交付并选中消费后，
在consume调用前和返回后分别读本端时钟，在归还同一槽前更新CONSUME_RETURN：
完成区间起点→回调返回的min/max、超名义缓存次数、相对计划due的最大迟到，以及回调包围最大时长。
调用包围包含抢占、IRQ、读钟和调用开销，不是纯CPU执行时间；返回后的观察是实际回调完成的上包围。
前后时钟倒退/缺少consume回调计invalid，不能伪装成功。补零不计这些有效槽统计。
消费内容是否正确仍由正式endpoint验证及BAD_PCM/END独立判断，回调返回本身不证明内容正确。

CONSUME_RETURN与旧RECEIVE_CACHE均为core-lifetime；SOURCE_RUN为last-source-stream，
不能因同处一份日志就将二者当同一流的逐帧配对。新全帧返回账满足
`samples+invalid=RECEIVE_CACHE.samples`。旧决策、首4 RECEIVE_TIME内容验证后时刻与旧FAIL均保留。
无额外PCM队列、载荷副本、堆、逐帧打印或ISR应用回调；增加固定元数据和新模式每消费帧两次读钟。

公开结构内增加统计，组件须一起重新编译；不改变标准SDU或控制报文。
manifest/campaign以`pcm_time_observation_version=1`成对声明；历史缺字段为0，混用/错类型拒绝。
`audio_rx_info.reference_us`继续专指校准后的源生成时刻，此候选仍LOCAL，不填入到达/r1。
全部数值是本机软件边界，有限最大值不是WCET；不证明跨端100ms，更不能判新30ms通过。

## 验证与复现

主机模型扩展实际core/endpoint：慢sink 4ms/25ms、回调内异步STOP、缺回调、回调间时钟倒退、
归还槽/credit、后续绝对cursor不随慢回调整体移后；源生成延迟、跳过周期、重复关闭、
完整配置时长与对端STOP完成回退、原序号/样本回绕及重启模型继续运行。
源统计和接收预算不会将生成成功替代公开提交、空口结果或对端应用成功。

正式离线工具复用`service_timing_evidence.py`，Python3，无设备访问：

```sh
python3 tools/ws63_audio/service_timing_evidence.py runtime-time RUN/SERIAL.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_pcm_profile test_control test_stack_audit
```

runtime-time返回0仅代表实际运行且本机账完整，1表示未运行/缺失/账不符，2为输入错误。
始终`full_acceptance=false`，不修改旧验收器，不从无效/缺失时钟计算吞吐，不跨板相减。
单个source时长不代表对端source时长；第三方、逻辑分析仪和物理校准需独立证据。

下一步仍为完整的时间预算闭环：按已记录的Host等待/不可抢占/重复排队定位迟到，
将接收完成起点、Host响应与缓存共享关系接回service/business/planner，替换旧“全部buffer
作为交付后sink_delay”的影子语义。保持正常协商及0x25/26实际生效门控，不用移动r1、
换2ms常数或增加队列掩盖问题。主机/SDK与两板、外部测量、AUTO切换、恢复/SLE/长测分别验收。

## 本次软件证据

- 默认host-runtime-time-20261105-r1 230/230、大池host-runtime-time-pool-20261105-r1
  231/231，均ASan+UBSan通过；runtime-time-tools-20261105-r1.log为91项工具通过。
- build-runtime-time-node1/node2-20261105-r1串行构建通过，清单525/525与463/463，
  两端各255份C/H与本次源一致。node1 signed SHA256
  `403f20c94bf5e6dacfca65dd34b898fc725421aa8fb975bdeb73f6f1160dc053`；node2
  `4312901e682cb4268d8ecad476e440c6ba95f0da6c601f3fb618a05b8d86c88f`。
- node1组件SRAM输入146825B（RW146797B），比3526ec76增加424B固定统计/报告快照；
  不是整机RAM。代码/RO189170B另账。所选OPEN/构造2720/2880B、audio_poll入口112B，
  选定路径及局部入口不能替代ROM/IRQ/间接调用/所有异常路径峰值；硬件水位另测。
- 源快照、工具/模型/SDK、ELF/map/固件、栈审计、复现命令与哈希索引保存在
  artifacts/ws63-audio/runtime-time-evidence-20261105-r1，源码提交回执另存commit-receipt。
  本软件提交本身尚未烧录/复位；随后硬件记录单独追加，不能把上述通过写成两板验收。

## 719f6f5b 两板短测：结果与仍失败的边界

4次应用区烧录/复位均退出0，signed哈希与上述两固件一致。先G301/T305，再交换为G305/T301；
最终安装后者、两端正常STOP/RELEASE，源已停止。本次不操作GPIO/逻辑分析仪或音频模块。
两轮分别保留于control-runtime-time-g301-20261105-r2、control-runtime-time-g305-20261105-r1。
最初g301 r1命令使用不完整build路径，在读取manifest前失败、未操作设备；另存驱动错误记录，
没有将它记为硬件轮次。两轮完整观察45.191056/45.182240秒，**不是持续PCM时长**。

| 接收端及角色 | 正式有效RX/对端原生提交 | 会话总比例 | 实际数字消费 | 原生RX错误 | 完整帧Host派发迟到 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
| G301（第一轮） | 295/304 | 97.0395% | 290 | 2 | 4 | 5 |
| T305（第一轮） | 297/300 | 99.0000% | 293 | 3 | 0 | 3 |
| G305（交换轮） | 296/303 | 97.6898% | 291 | 0 | 4 | 3 |
| T301（交换轮） | 297/300 | 99.0000% | 293 | 3 | 0 | 3 |

这些是整轮实际计数（包含停止尾部），**不是稳态按期限交付率**。不删除尾部以凑99.9%；
所有交付率/时延/长测门槛保持未通过。正式应用内容校验错误、重复、乱序、队满和ISR回调均0，
仅指本轮正式回调已见内容，不能推导全栈没有无效帧。原生错误位仍不能定位为RF CRC/MIC根因。
正式有效字节第一轮G/T为424800/427680，交换轮426240/427680；实际数字消费字节
分别417600/421920和419040/421920。未从接收端自身source跨度推导对端吞吐。

| 本机观测，单位us | G301 | T305 | G305 | T301 |
|---|---:|---:|---:|---:|
| 本源实际首末生成跨度 | 2990136 | 3029696 | 2990038 | 3018757 |
| 首次生成→首次本机关闭观察 | 2999993 | 3047158 | 2999938 | 3036513 |
| 实际生成数 | 300 | 304 | 300 | 303 |
| 完成区间最大宽度 | 55 | 153 | 56 | 158 |
| 完成后→周期决策最大等待 | 5081 | 6981 | 5154 | 6909 |
| 旧core消费决策缓存max | 60501 | 61725 | 60527 | 61193 |
| sink返回缓存min/max | 60495/60769 | 60973/61982 | 60464/60792 | 60878/61474 |
| sink返回相对due最大迟到 | 756 | 1804 | 918 | 1573 |
| consume调用包围最大时长 | 234 | 1247 | 233 | 725 |

源关闭kind分别1/2/1/2，时钟错误0；源生成跨度是实际首末观察，仍不证明完全连续或代表空口占用。
返回观测样本290/293/291/293、invalid0，与旧消费决策账逐轮总数相符；全部高于名义60000us，
这暴露任务/回调开销，不能只凭新起点把缓存超差写成已解决。以上是有限实测最大值，非上界。
CALIBRATED计数0，无新外部波形或物理时钟误差界，不作跨板相减或100ms/30ms验收。

两轮G均出现4个已完整帧因本地2ms派发门槛被丢弃，T均0。G301相对条件target的偏差
为2317/2250/2125/2493us，G305为2324/2149/2181/2605us，分别比2ms多
317/250/125/493和324/149/181/605us。投影区间仍是条件模型，不是物理r1误差界。
原原因账各为有效295/296+Host迟到4；公开门控另有3次invalid和1次STOPPING拒绝，
是这些报告的下游分流，不能再与4相加成新的丢包总数。G305原生错误0仍有Host迟到4，
直接说明本轮缺交付不能全部称无线丢包。

第一类失败的同due timer分别晚2053/2107us才触发，而Host已在当前post运行到失败观察
3409/3352us；另外样本含timer较早触发、后续Host才处理的情形，最后样本的timer并非同due。
这些冻结快照含采样间隔、抢占/IRQ等，**不能把全部间隔命名为纯调度等待或某个函数WCET**。
后续优先定位同一Host工作内的不可抢占工作/重臂时点及重复排队，再给planner有依据的响应预算；
本轮没有将2ms改4ms、移动r1、加大队列或修改原验收器。

正常停止后，每轮原生submitted/programmed/returned/collected分别G300、T304/303，
原生queued/inflight/DONE、公开TX/RX池、关联、TXPD和buffer均0，credit2。
全部TX结果仍UNCONFIRMED，安全退休不等于空口确认或对端交付。正式回调后未消费取消
G5/T4，与有效RX−消费逐轮相符；没有旧帧在释放后再次交付的本轮记录，但不当1000次循环证明。
Host栈峰第一轮3320/3320B、交换轮3320/3684B（G/T），容量8192、overflow0；不是完整上界。

两端均完成严格发布guard；构造前参考重试计数均0。即使本轮建立成功，也**未在硬件上复现并
证明3526ec76的precheck重试修复有效**；构造后变化与原偶发OPEN/父链失败仍保留调查。
原control-result依旧FAIL/exit1（1440B旧总分析未覆盖）；原layered observer的G侧
accounting_consistent/formal_content_clean仍false，T侧true，全部保留。新本机时间账通过
不覆盖这些结果，也不将G侧有效性拒绝误写为正式回调载荷损坏。

权威聚合为runtime-time-hardware-summary-20261105-r1.json，直接复用正式phy/layered、
runtime-budget和新时间/原因工具；早期临时聚合的三个不匹配字段null仅保留为过程输出，
未用于以上资源结论。完整原始UART/campaign、烧录/固件、工具argv/退出、派生JSON、
源码版本和索引见runtime-time-hardware-evidence-20261105-r1。可复现工具命令不访问设备：

```sh
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/service_timing_evidence.py runtime-time artifacts/ws63-audio/RUN/SERIAL.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/service_timing_evidence.py periodic-causes artifacts/ws63-audio/RUN/SERIAL.uart.bin --parent 1
```

下一里程碑：修正service/business接收预算起点和Host响应输入，保留旧影子对照；继续按
接受事务→正常协商/生效→安装/readback→消费轴过渡推进AUTO，而非只增加固定档位。
短测两映射都完成PCM/正常停止仅是阶段证据，恢复/安全负面/SLE/长测及完整M0～M5均未完成。
