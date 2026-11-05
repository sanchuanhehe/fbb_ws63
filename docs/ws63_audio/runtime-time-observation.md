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
