# 原生 Controller 时钟副本：隔离观测 v1

2026-11-06，前序 d3542ca5。goal ACTIVE；M0～M5、已批准的 stereo5ms/1440B/
4MHz/AUTO/≤30ms目标继续有效。此小里程碑只验证接入边界及时间副本可用性，
**不替换**现有TX选窗、RX投影、源初始轴、周期交付或数字播放策略。

## 证据与缺口

ROM、libbgtp哈希及此前反例保留在 `clock-readout.md`。a0899e64两角色硬件中，
T301的4条保留采样在独立最终读后仍同票据SELECT拒绝；ready==final，未支持“少一次最终
读取导致这4条异常”的解释。不能再靠移动源/r1或延长容差掩盖它。Host临时发起的radio
latch可用性、采样边界、持续组身份/相位仍需分别核实；live ACB不证明任意Host时刻适合读钟。

只读检查原最终ELF确认：`gle_isr()`入口已有一次`dts_gle_read_cur_clock()`，其返回值
之后传入原中断队列回调。原生回调的其他`event_info`仍是指针，不能拿它当这个数值。
旧ELF中调用为 gle_isr+0x14，下一指令为+0x18；`jal16`在这里占4B，不能按名字当2B。
只对该原生直接调用配对TCXO，可以在不新增radio请求的情况下核查实际读值与新鲜度。
这不是厂商可移植接口，也不证明该原生调用有有限等待上界。

## 接入、所有权与失败语义

`--pcm-controller-clock-capture`默认关闭，要求service-timing，排除clock-deadline。
此候选的正式收发仍用原capture1/256读策略；不与policy2混比为单变量实验。
最终ELF必须证明原生调用进入wrapper、返回PC恰为gle_isr+24、wrapper比较同一PC，
且恰调用一次ROM 0x136576。return-PC或指令松弛变化使构建审计失败。

`platform/ws63_controller_clock.c`只在该PC并且ISR上下文时读取两次TCXO包围原调用；
其他调用者仍调用一次原函数，没有新TCXO或发布副本，但仍增加wrapper调用/栈开销；
不能声称其时序完全等价。原调用结果原样返回。
不另发radio请求、不访问fine、不改变电源/唤醒、不分配内存、不入队或调用应用。
ISR新增TCXO与复制的开销不能视作零；原ROM无界等待仍保留原有性质。

`ws63_native_llcp.c`在两个现有binding内各保存一个固定元数据副本：

- 检查原生env/LM/SED身份、父连接代次、closing/dead/fault；不在ISR查询Host链表。
- 只接受非零、单调且≤1000μs包围，合法30bit coarse以及≤100ms真实ACB参考。
- 复制当时参考及其序号；无效新点会使旧副本失效，不静默复用旧值。
- Host getter只允许同一owner及活父连接；必须与**当前**原生参考序号完全相同，
  now在after之后且age≤15000μs。参考更新后，必须等后续原生读钟重新发布。
- 1000/15000μs是本阶段工程观测门槛，不是标准容差、物理误差界或全模式能力。
- get失败不改输出；前置准入失败也不改trace。无Host latch fallback，无重试或换组。
  关闭/销毁的已有binding栅栏阻止读取；新bind清零副本，旧代次不能复活。

副本`before_us/after_us`属本机TCXO域，包围实际原生读钟，可能早于本PCM生成；
`now_us`是Host getter内部的准入快照，**不是**函数返回、提交、RX或交付时刻。
`sequence`是本binding副本发布序号；`reference/current_reference`是ACB观测序号，
两者不能混用。getter仅在任务内运行现有offset unproject，未提供频偏或物理误差上界。
`audio_rx_info.reference_us`仍只允许映射后的源生成时刻；本路径LOCAL/reference0不变。

## 配对观测及对账

`ws63_service_timing`在原TX读钟之前、原RX投影读钟之前各取一次副本，**只记录**。
原函数仍执行；任何副本成功/失败都不影响原结果、credit、载荷、时隙、r1/grace或播放。
既有first4 TX拒绝额外持有同一次副本，按parent/stream/ticket关联，不重新读取。
增加的是有界元数据，无新增PCM队列、缓冲持有或应用回调。

媒体静止后任务输出：

- `CONTROLLER_CLOCK_SCOPE kind=0/1`：TX/RX getter次数，usable/empty/reference/age/
  pair/project/admission完整分账。统计跨本parent生命周期，generation是报告时最后源代次；
  逐条记录另存实际代次，不能把累计数冒称单流。
- `POINT kind=0/1`：每方向最早4次；kind2是既有最早4个TX拒绝的同票据副本。
- 有效点对应一条`REFERENCE`。seen/stored/invalid是**该次getter时**producer累计，
  不是最后一次ISR/整机启动总数。最大age/span只针对成功getter，在其now处测量。

ERROR保留在本地层：EMPTY、参考改变/失效、age、pair、投影、准入。不能推断空口损失。
有副本也不是SDU下交、RF ACK、正式RX或按时消费；旧判据、FAIL、原始错误全部保留。
有限短测max不是WCET，条件offset投影也不是r1物理校准。

## 重现与验证边界

依赖本机FP105编译器、Python3、CMake及测试用clang/ASan/UBSan。新增工具只读ELF/UART，
输出必须新路径；不烧录、复位或修改设备。完整SDK参数保存于各driver-command.json。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_controller_clock_evidence test_pcm_profile test_stack_audit
python3 tools/ws63_audio/controller_clock_evidence.py BUILD --build --output artifacts/ws63-audio/NEW-link.json
python3 tools/ws63_audio/controller_clock_evidence.py RUN --output artifacts/ws63-audio/NEW-observation.json
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

模型覆盖：其他调用者原调用恰一次/无TCXO，ISR/owner/live/generation门控，参考变化、
0/coarse回绕、包围边界、过期/倒退、无效新点使旧点失效、关闭/新bind隔离、输出不变，
以及副本结果不绕过真实NO_CREDIT/原选窗。最终ELF审计与模型分别记录；二者都不等于
硬件可用性、IRQ开销上界、PCM验收或普通SLE回归。

接续顺序：先验证两角色副本覆盖、实际原生span/age和旧失败的同票据对应；不足则明确
原因，不放宽守卫。证据支持后以**另一个明确版本**让TX/RX使用副本，并移除该路径的
Host自主latch，而初始建链/保护检查保留旧边界；新旧输出校验分开，不修改旧解析器
允许缺证数据通过。随后核查持续源/组身份、Host派发和RX错误，接回同一业务预算及
正常协商/生效/回退；不以本观测替代AUTO、恢复、安全、SLE和长测。

## 本小里程碑软件结果

最终C/H相同的 `host-controller-clock-20261106-r4` 241/241、
`host-controller-clock-pool-20261106-r2` 242/242 ASan/UBSan通过。
工具及反例126项见 `controller-clock-tools-20261106-r4.log`；初始模型中的测试夹具错误
（占用credit时误期望第二次成功）保留在r3/pool-r1，不改生产credit条件。

两ON SDK：`build-controller-clock-node1-20261106-r3`、`node2-20261106-r1`。
签名SHA-256分别：

- `5138bc9056a5753e0a32da2849689ea851d2d9d3d6803e7f91dab93f7a3a1756`
- `e7737f6c0a3663f2da2562c531fdcbc0c8fa24e4707cfabcfa500927d4ef548b`

各目录有driver-command.json、manifest、ELF/map/linked.asm、controller-clock-link-audit.json。
首个SDK r1未完成归档，r2未通过初版审计器的“已折叠literal”假设，均保留失败目录。
最终ELF实际是base literal→addi24→比较incoming ra；工具按相邻真实指令核查，
未放宽return PC或callee条件，新增反例覆盖错offset/错误ROM/重复调用/缺失旧路径。

`stack-controller-clock-node1/node2-20261106-r1`：SRAM输入151545B/RW151517B，
非SRAM代码/RO199590/199712B；这是音频源对应输入段统计，非全机内存或峰值。
所选TX观察368B、RX观察544B、native ISR复制112B，wrapper32B、producer48B、getter96B
仅各自入口。ROM函数无ELF FUNC大小，相关路径明确unknown；TCXO、厂商分发、间接
调用和上下文不在所选界内，不能相加Host和ISR栈宣称完整上界。OPEN/构造预算不变。

软件提交时没有烧录；设备仍为G301/T305上轮a0899e64，正常停止且资源退休。
新候选没有硬件副本覆盖率、IRQ开销、角色交换或普通SLE结果。两OFF与旧capture1
逐字节核验、最终索引与提交对应由本阶段receipt记录。后续硬件另外提交，历史描述保留。

两OFF构建已通过，签名逐字节等于已测capture1：node1 `314ca5ac…ddc36`、node2
`761deb4e…cead0`。四构建manifest列出文件全部SHA匹配；两个模型及四固件的262份C/H
均与当前源一致，精确记录为controller-clock-software-proof-20261106-r1.json。
源/工具/文档、构建、原始失败、模型及静态结果索引冻结到
controller-clock-evidence-20261106-r1，提交号由commit-receipt.json记录。

## 7b6049de 两角色硬件观测

四次应用区烧录reset_exit/flash_exit均0，签名与软件节SHA一致。
先G305=node1/T301=node2，再正常TERM/ACK、资源静止后交换；当前G301=node1/T305=node2，
已正常停止/释放，没有运行中的构建或实验。两轮观察100.0299795/100.0261227秒；
下表是源首末**实际生成跨度**，不是把观察窗口记为持续PCM时长。
当前格式仍48kHz/LE24/mono/1440B/10ms双向加密4MHz隔离配置，60ms缓存/100ms期限。
没有改成批准目标的stereo5ms，也没有宣称该目标通过。

| 端点 | 实际生成跨度/μs | TX查询/可用 | TX最大age/span μs | RX查询/可用 | RX最大age/span μs |
|---|---:|---:|---:|---:|---:|
|G305首轮|59990116|6000/6000|3992/10|5954/5954|893/10|
|T301首轮|60030124|6004/6004|6064/11|5943/5943|1624/14|
|G301交换|59990037|6000/6000|3701/11|5996/5996|868/11|
|T305交换|60030039|6004/6004|3570/12|5998/5998|1687/14|

合计TX24008、RX23891次getter均通过当次owner/代次/当前refseq/age/span检查；
EMPTY/REFERENCE/AGE/PAIR/PROJECT/ADMISSION查询计数0。这是本配置和两次60s源运行的
查询覆盖率，不能证明所有原生ISR发布都有效、所有边界硬件已覆盖或未来无miss。
最大age/span只来自查询时成功使用的副本，**不是**整个ISR成本/物理不确定度/WCET。
副本在Host开始PCM生成之前已采集属预期异步语义，不将其时间改写成生成时刻。

T301仍有6次原capture1 CLOCK_SAMPLE。保留前4条的同票据原生副本如下：

| ticket | 原失败 raw/public | 副本age/span μs | 副本序号/ACB参考序号 | 原SDU尚余 μs |
|---|---|---:|---:|---:|
|4662|-8/-15|3807/5|45471/4517|99299|
|5092|-8/-15|4249/3|49657/4920|99243|
|5096|-8/-15|3931/2|49692/4923|99237|
|5444|-8/-15|3842/3|53095/5248|99209|

这些副本当时可用，但仍执行旧读钟，4条都没有下交原生SDU。其余2条没有逐条原始
副本保留；聚合查询全可用不代替它们的完整现场。不能计为“救回6帧”，也没有证明
这些副本代入collect_select后就一定可发送或对端交付。新getter接管是下一独立版本。
两角色SELECT拒绝0，也不能用单轮未复现证明历史相位/组身份问题已解决。

| 端点 | 公开提交 | 原生接受/装载/退休/取回 | 正式有效RX | 有效消费 | 原生RX错误 | 完整帧Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|
|G305|6000|6000|5942|5937|41|11|58|
|T301|6004|5998|5943|5939|57|0|57|
|G301|6000|6000|5958|5953|5|37|42|
|T305|6004|6004|5998|5994|2|0|2|

正式合计23841、消费23823，18帧差额均是STOP后cancel_after（5/4/5/4），
expire_before/after0；取消和补零不计成功。所列内容错误、重复、乱序、原生/公开overflow、
ISR应用回调0，仅证明已交付内容。原生安全取回24002均为UNCONFIRMED，不是RF ACK；
另6次本地读钟拒绝未持有原生TXPD。正常TERM/ACK/peer term、公开与原生TX/RX占用0，
TXPD/buffer0、credit2、fault/owner_fault0。原生错误105、Host迟派发48、补零159和
未交付差额不按总和巧合跨单位归因为空口丢包。保留两轮原control FAIL/exit1，未改验收器。

| 端点 | 周期判定 min/max μs（样本） | 正式回调 min/max μs（样本） | 回调≥本地2ms cutoff | source job max/超旧3ms次数 |
|---|---|---|---:|---:|
|G305|96/2305（5953）|444/2585（5942）|459|3203/128|
|T301|173/1800（5943）|560/2179（5943）|41|3275/6|
|G301|0/2456（5995）|436/2800（5958）|774|3164/84|
|T305|3/1888（5998）|464/2243（5998）|41|3678/5|

偏差相对原条件offset的本地执行target，不是精确r1或标准2ms容差。
正式有效回调1315次超本地cutoff与完整帧48次迟派发是不同边界；保留的8条Host晚帧
均在实际公开STOP接受前。分布全部bins、最差帧身份与原始记录见各runtime-budget/
delivery-distribution JSON，不只保留min/max。223次source job超过旧3ms，四端都否定
该声明是上界；callback最大3438/4455/3413/4299μs是不同起点，不能机械相加。
本候选同时保留旧读钟又新增ISR/Host观测，开销不为零；没有同条件交替ON/OFF，不能
将丢帧/迟到/overrun的变化归因于新副本，也不能把较好单端结果外推系统通过。

接收端软件完整→数字校验本地范围依次59879..60952、59465..61693、60107..61142、
59237..61579μs；消费tardiness最大923/1668/1015/1476μs。
旧软件完整包围max64/161/63/544μs与Controller读钟包围是不同测量；完整→正式派发
wait max5128/6873/5126/7076μs，仍需拆分等待/阻塞。
全部LOCAL/CALIBRATED0，无可靠跨端校准误差界，无GPIO/LA测量或模拟音频验证，
不能据此判端到端100ms/30ms通过。没有相减未校准两板时间。

Host各阶段记录size8192、报告时已见peak3400、overflow0；不是所有IRQ/ROM/异常或
安全路径的完整峰值。普通SLE全回归、软件反复启停、异常恢复、安全负面、1h/24h长测、
5ms目标/正常AUTO更新及所有M0～M5未完成项继续保留。

原始目录：`control-controller-clock-g305/g301-20261106-r1`，四份
`flash-controller-clock-301/305-20261106-r1/r2`。汇总及独立交叉核验为
`controller-clock-hardware-summary-20261106-r1.json`与`…crosschecks-20261106-r1.json`；
各分析CLI argv/exit和UART哈希在旁路文件。旧a089两轮PHY对象重放完全不变，见
`controller-clock-old-replay-20261106-r1.json`，没有改写旧FAIL。
代码7b6049de/固件SHA/原始日志/正式工具/分析及本节文档冻结到
`controller-clock-hardware-evidence-20261106-r1`，commit-receipt关联本地文档提交。

下一实施边界明确：以独立声明让TX/RX投影只取原生副本，失败不fallback，保留初始
建链/构造保护及诊断原路径；异步before/after在该新版本中显式解释，旧解析器判据不变。
不移动源/r1，不凭本轮max给业务planner签发已验证时延预算；随后继续源/组身份、Host
等待和原生RX独立问题及正常协议更新/回退。此处仅建立了值得进入下一候选的硬件覆盖证据。

## 独立接管版本

默认OFF的capture2/provider1实现及软件边界见[controller-clock-provider.md](controller-clock-provider.md)。
它才使TX/RX实际使用副本，明确拒绝旧Host latch fallback；本文件capture1/execute0
的原始观测、失败与固件结果不改写，不能据接管软件测试追认上轮已救回SDU。

ca1addcd接管版本已完成两板G/T交换：实际TX/RX投影使用副本、全查询可用且CLOCK/
SELECT拒绝0；正式23780/消费23762，60个Host晚帧及548个超旧3ms job等仍在，原FAIL保留。
这不是对本文件7b旁观结果的追认，旧6个票据没有跨会话救回证据。精确范围和下一Host
批处理前沿见controller-clock-provider.md硬件节，当前G301/T305正常静止。
