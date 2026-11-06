# 当前PCM候选的桥接等待与调度分段

2026-11-06，接续4642942542ec4362434f5d6257f99b0f595b5b2d；完整goal ACTIVE。
本阶段继续M0～M5及批准4MHz/stereo5ms/AUTO/≤30ms，不宣称已支持/验收。当前隔离
候选仍加密1440B/10ms mono、60ms缓存/100ms期限、原2ms本地门槛及control_due1。

## 已有证据决定本阶段动作

e3a9ad80两有效映射已证明检查点实际执行，但完整Host迟派发24、原生错误描述符81、
正式回调超本地target+2ms345，仍失败。T301 group3435同token的timer在target+25us，
fire→enqueue_begin1601us、enqueue→Host131us、Host→失败301us。此时冻结wait_result
为TIMEOUT，wait返回**采样点**晚于fire；不能推断通知丢失或某个task/callback占满区间。

`schedule-response-trace.md`已有实现及88ea3de7短3s两映射结果：不同失败有Host、
relay、FRW、SWT、Idle交错；不能只看SWT头或Idle就定因。原机制不重建。本次只将
既有空槽独占的16项滚动ring接到**当前60s候选**，覆盖已有T端长等待的新证据，
不重烧旧3s固件，不提前提高relay25/Host11优先级，也不扩大2ms/缓存。

## 正常与实验构建契约

生产C/H与e3a9ad80相同；仅新增CMake组合主机模型和离线分析。本实验使用原有
`--pcm-schedule-trace`开关，要求kernel-context/relay/r1/source；构建两个节点必须串行。
完整当前参数（node2只改name及control-node）：

```sh
python3 tools/ws63_audio/build_audio.py NEW_NODE1 --control-node 1 \
  --service-db --service-properties --service-config --service-channel \
  --pcm-session --pcm-secure --pcm-psk4m --pcm-1440-pool --pcm-1440-session \
  --pcm-1440-first-margin-ticks 1 --parent-fresh-pair --pcm-layout-capture \
  --pcm-tx-align4 --pcm-tx-checked-copy --pcm-service-timing --pcm-source-budget \
  --pcm-source-jobs --pcm-r1-failures --pcm-relay-budget --pcm-kernel-context \
  --pcm-due-service --pcm-due-service-stage entry --pcm-due-priority \
  --pcm-due-after-source --startup-policy ready-gate --iob-open-lead-events 20 \
  --parent-timeout-ms 2000 --pcm-duration-ms 60000 --pcm-receive-budget \
  --pcm-post-phases --pcm-due-before-source --pcm-clock-failure-capture \
  --pcm-controller-clock-capture --pcm-controller-clock-use --pcm-channel-due \
  --pcm-rx-task-dispatch --pcm-host-stages --pcm-crypto-identity-cache \
  --pcm-due-guard-trace --pcm-control-due --pcm-schedule-trace
```

Host policy2/sites24、control_due1及schedule_trace1严格成对。原独占/卸载自己hook、
滚动/冻结最多4次、旧/新task ID及本机TCB布局检查全部复用。没有新队列、任务、
优先级、应用ISR、无线/PCM/同步参数或credit更改。已有hook非空则报告BUSY且不覆盖；
正常work保持原流程，不能将观测失败隐藏成无故障/安全通过。两TCXO/hook和最多
16条复制有扰动，必须保留max_hook/max_capture和未观测前缀，不当原固件无扰动证据。

## 离线分段语义

`kernel_context_evidence.py`复用原真实ELF、R1/relay/schedule解析，追加
`relay_schedule` v1：先验证现有owner/epoch/ordinal、post、handle和同token/due，再将
同一冻结ring的pre-switch区间裁切到各局部TCXO采样窗。并未直接相减两端时钟。

- target→fire、fire→enqueue只在同代次、token和due均相符时提供；其它最近timer不替代。
- fire→notify_return和notify_return→wait_sample须有真实同次括号；wait_begin要早于
  fire、wait_sample要在notify之后且在本post enqueue之前，否则UNKNOWN。
- wait_sample→enqueue、enqueue→Host、Host→失败使用实际同post元数据；没有Host
  entry、已入队在fire之前等情况不强行排序。TIMEOUT不证明notify丢失。
- wait_sample仍在wait()内部、IRQ restore之前，不把它改名为函数已经返回。
- named windows重叠（fire→enqueue包含若干细窗），不能全部相加为预算。选择某任务
  的区间包含IRQ、上下文和观测开销，不是纯CPU、callback完整时间或同通知唤醒因果。
- ring最早项晚于窗口起点时报告PARTIAL/UNKNOWN和unobserved_us，不外推丢失前缀，
  不用相邻记录猜任务/同一SDU。无失败标未覆盖，不算未来响应上界。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_schedule_evidence test_kernel_context_evidence
python3 tools/ws63_audio/kernel_context_evidence.py EXISTING_RUN > NEW_REPORT.json
```

新组合模型复用真实native-work/source/Host阶段测试及原legacy生命周期断言，同时
验证可选schedule observer BUSY/STALE不越权改变工作/卸载外部owner。原独立真实ring
模型继续覆盖成功安装、滚动/冻结、handle及错误时钟；组合模型不是实机调度证明。
新离线反例覆盖完整、截短、已经入队、异due、TIMEOUT、错误post/owner、无失败。
262项普通池模型及251项工具已通过；旧cross-group G305/G301轨迹按新分段重放完整性
通过，原始输出/旧结论保留，新报告为relay-schedule-historical-*-20261106-r1.json。
它们的旧code/3s源不能替代当前候选的实测，固件尚需构建及两映射执行。

## 烧录前软件证据

最终普通池262/262、1440池263/263 ASan+UBSan，工具251项通过。两SDK、两模型的268个
C/H及host/component CMake一致；与e3a9ad80两个已测镜像的C/H、component.cmake完全
相同，只有主机测试CMake增加组合目标。没有修改生产调度/队列实现来制造更短等待。
两轮旧kernel/schedule真实轨迹重放通过，新分段只丰富解释；两个最新PCM PHY重放不变。
`artifacts/ws63-audio/relay-schedule-software-proof-20261106-r1.json`保存精确验证与哈希。

签名固件：

- node1 `build-relay-schedule-node1-20261106-r1`：
  `528a84c5bb25085db3206e69a10f41c2224a72db36aa15d779cf0cfdcec2e372`。
- node2 `build-relay-schedule-node2-20261106-r1`：
  `816730f067ff77643b94f231805eef57e8f44c23ac5503e879eb34b724100ac9`。

实际kernel17项、schedule12项及原control_due/guard调用审核通过；旧/新task ID参数、
global hook登记/空槽/清理调用、freeze/quiet借用均按同版ELF核对。声明profile成对
版本不是只看有个符号。已有observer失败不影响正常work的边界另由组合模型覆盖。

组件SRAM输入156261/RW156233B，较e3a9ad80+2968B；code/RO206277/206415B另账，
不含厂商、padding、动态资源、任务/IRQ栈或Controller EM，不是整机预算。
所选OPEN2736B保留；hook80B、freeze80B、receive_failures80B、r1_report112B均为
指令入口保留，不能顺序机械相加为整条峰值。未知ROM/间接调用/上下文另列。
`stack-relay-schedule-node{1,2}-20261106-r1`保存独立实际ELF审计。

固件/构建/模型/工具/旧重放和正式配置冻结到
`artifacts/ws63-audio/relay-schedule-evidence-20261106-r1/index.json`及commit receipt。
软件阶段尚未部署；当前实际安装e3a9ad80 G301/T305已正常停止。后续必须先匹配每块
J-Link镜像/BOOT，再各记录源实际跨度、正式PCM、原生错误、Host迟到、回收与观测扰动。
保持M0～M5、安全/SLE/正常更新/AUTO/校准E2E及长测未完成，不以分析完整性授予成功。

## 7078b300：当前60秒源两映射硬件结果

本节取代上节“尚未部署”的当时状态。2026-11-06，先G305/T301，后G301/T305；
四次应用区烧录/nRESET均exit0，signed哈希与上文一致，实际BOOT节点/实验版本另由
campaign及selected-boots独立核对。最终G301/T305，两端正常停止、释放，无后台PCM源。
两轮观察100.054/100.067秒；实际首末PCM生成完成跨度如下，不把观察窗口当持续运行。
配置仍加密1440B/10ms mono，60ms接收缓存/100ms期限和2ms本地交付门槛，非已批准
stereo5ms/30ms能力声明。原320B基线及所有历史证据未覆盖。

| 接收端/角色 | 本端源跨度us | 正式有效RX/对端原生提交 | 数字消费 | 原生错误描述符 | 完整Host迟派发 | 补零 | 正式回调超本地2ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| G305 | 59988590 | 5988/6004 | 5983 | 5 | 1 | 12 | 66 |
| T301 | 60029775 | 5962/6000 | 5958 | 5 | 33 | 38 | 431 |
| G301 | 59990100 | 5927/6003 | 5922 | 59 | 13 | 72 | 79 |
| T305 | 60020037 | 5971/6000 | 5967 | 28 | 1 | 29 | 82 |

正式有效23848帧/34341120B，实际有效数字消费23830帧/34315200B，差18帧均有
公开STOP后取消账。所有正式内容错误、重复、乱序、公开溢出及ISR应用回调均0；只指
本轮已见正式回调，不泛化为全栈正确。97个native错误描述符、48个完整Host迟派发、
7次准入迟到尝试、151个补零及658次正式回调超本地门槛分别报告，单位/重叠不同，
不得相加为“空口丢包”。没有完整槽的缺失仍不从补零推断原因。

整会话RX比率依次99.733511%、99.366667%、98.733966%、99.516667%，含停止尾部，
不是稳态、含校准误差的按期限交付率，不满足M5。原整体control因LE24聚合格式覆盖
不足仍exit1；原layered clean/accounting false保留。独立分区账验证装配accepted=
有效+完整迟派发+STOP取消、公开有效=消费+STOP取消，不把分区一致改成质量通过。
原runtime-budget总observation_pass也仍false：due_priority检查未满足其原exercised条件；
新的control检查点先服务held RX后，此轮旧入口路径没有deferred。原判断不放宽，
本次只分别使用有证据的独立观测，不宣称全部预算检查通过。

周期判定相对本地target范围依次6..2002、153..2308、325..2220、126..2010us；
内容验证后正式回调观察依次470..2304、452..2449、629..2653、392..2397us。
全帧固定直方图仍在各`.delivery-distribution-<SN>.json`/`.runtime-budget.json`，
不是精确物理r1偏差或回调入口误差界，判定至正式回调间增加的时间不能忽略。
16个保留有效消费样本的完整重组→消费入口本机包围59.831..60.958ms；所有时间质量
仍LOCAL/reference0/physical_bound_verified0。未采GPIO/LA、未校准跨端误差，不能据此
宣布端到端100ms或30ms通过，更不能当ES8311模拟播放测量。

### 同owner调度分段改变了哪些判断

13个保留R1失败都有同窗口ring，first4上限未增加；总55次失败中的42次未保存详细
调度窗口，不能外推。hook安装/卸载各1，最终installed/active0，invalid/clock/reentry/
saturated/lost/omitted均0。四端calls=161492/186884/157801/183059，max_hook=30/26/31/27us，
max_capture=15/17/15/17us。有限观察值含测量扰动，非无扰动原固件、更不是WCET。

- T301的group871/1173/1324/1626均为真实同token/due，fire→enqueue完整1671/1460/
  1563/1484us；relay25被选择35/37/38/29us，其余为FRW4、task18/priority5、tcpip5、
  BT1及少量SWT0。group871可复算501+216+850+69+35=1671us。notify返回后至wait
  内部采样仍有1610/1405/1502/1424us（原区间逐项见JSON），不是通知函数本身占用。
  TIMEOUT不证明通知丢失；任务状态/通知因果仍未知。证据支持继续核查高优先级竞争
  和IRQ返回响应，不支持只归因relay函数慢或某一个SWT回调。
- G305四条为准入迟到，当前post未对应同次timer，fire→enqueue保留UNKNOWN；
  Host→失败1232..1540us中Host被选择1128..1275us、BT98..265us。不能找最近timer
  补齐、不能与T301窗机械相加，也不能用kind1准入失败套held guard原因。
- G301四条Host在timer触发前已入队/执行，fire→enqueue顺序不成立，保留UNKNOWN。
  Host→失败2369..2438us，Host选中1854..1926us，BT505..555us。guard p1已在
  target+1884/1899/2018/1968us，所留时间不足以完成原安全/父连接/时钟复核。
  跨过cutoff的间隔分别security/terminal/进入前/native-control，均是墙钟位置，
  不是callee CPU根因。仅提高relay优先级不会消除本Host内前序工作。
- T305唯一保存group848：timer已晚1363us，fire→enqueue200us，enqueue→Host131us，
  Host→失败316us。target→fire中选择Idle933us及BT430us，不能把Idle标签解释成
  CPU空闲/定时器无IRQ延迟，也不能把当前样本推广为全部中断上界。

四个原始ROM的SHA表与两块完整ROM内容重新核对，完整ROM SHA均
`22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
当前两ELF的ABS符号`00128d80 A frw_task_thread`与ROM入口实际短循环相互佐证，
支持给task18入口添加**ROM符号参考**；不将ABS改成ELF FUNC、不推导其CPU时长/调用
参数。离线工具原`executable_in_exact_elf=false`不修改。命令/指令/哈希另存
`relay-schedule-rom-task-20261106-r1`。不得移植3322/3372位号或任务/时间单位解释。

### 资源、对照与下一动作

24007个原生提交全部programmed/安全退休/Host collected，最终free2，所列native/TX/
RX/TXPD/buffer/公开池占用0，无fault；公开结果全部UNCONFIRMED，另行对账公开提交
在底层前过期等结果。不以资源退休证明空口或对端应用成功，不因UNCONFIRMED改判
正式PCM未传通。四端实际正常阶段Host峰3416/3416/3476/3416B、8192栈overflow0；
旧3ms源due→Host退出声明超4338次、max6169us。栈门槛满足只说明本轮正常工程余量，
不是异常/安全/恢复/IRQ/ROM的完整边界，也不赋予planner可靠响应上界。

与未开schedule ring的前序e3a9ad80有限两轮相比，正式RX少44、native错误多16、
Host迟派发多24、正式回调超差多313、旧3ms超预算多2013。它们不是重复交替控制实验，
无线环境、相位、调度与观测扰动均未隔离，不能宣布性能改善或把全部变差归因hook。
不以这轮结果批准优先级策略、增大缓存/credit或把2ms改4ms。

后续分开处理真实桥接响应和本Host前序工作，先建立可证伪的小范围优化及旧策略对照；
安全/父连接/资源复核和peer STOP顺序不能省略。planner沿用同一服务/资源模型，
Host及物理clock上界仍UNKNOWN，短测最大值只作measured，不转成guarantee。
参数初选/正常0x25/26更新、在途帧/旧新时间轴、恢复、安全、普通SLE及长测继续未完成。
完整目标ACTIVE，不使用当前隔离mono/10ms替代批准stereo/5ms/≤30ms。

### 原始证据与复现

- `control-relay-schedule-{g305,g301}-20261106-r1/`：实际BOOT、UART、reset、campaign、
  工具版本和原始FAIL；`.preflight.json`与四份`flash-relay-schedule-*`为设备/镜像对应。
- 同名前缀`.phy/.kernel-context/.runtime-budget/.business-review.json`、
  `.runtime-time/.receive-budget/.periodic-causes/.delivery-distribution-<SN>.json`为独立结果。
- `relay-schedule-{hardware-summary,accounting,totals,frontier,phase-summary,selected-boots}-20261106-r1.json`
  为明确本次commit/run集合的汇总，保留原失败而不改验收器。
- 第一次离线helper误传缺少artifacts前缀的目录，只发生文件输入错误，原输出留
  `relay-schedule-input-error-20261106-r1`及两个driver.log；修正后报告另存，未重启设备。
- 软件索引和两份已构建镜像不变；本次硬件、独立工具、文档及原始日志冻结于
  `artifacts/ws63-audio/relay-schedule-hardware-evidence-20261106-r1/index.json`，提交回执另存。

以下只读重放，不烧录、复位或改变设备；分别替换RUN/SERIAL，完整argv也存相邻JSON：

```sh
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN
python3 tools/ws63_audio/kernel_context_evidence.py artifacts/ws63-audio/RUN
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/service_timing_evidence.py periodic-causes artifacts/ws63-audio/RUN/SERIAL.uart.bin --parent 1
python3 tools/ws63_audio/service_timing_evidence.py delivery-distribution artifacts/ws63-audio/RUN/SERIAL.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/relay-schedule-hardware-evidence-20261106-r1/index.json
```
