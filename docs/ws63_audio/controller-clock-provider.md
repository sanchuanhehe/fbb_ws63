# Controller 原生时钟接入 TX/RX 投影 v1

2026-11-06，前序f857d80a，goal ACTIVE。复用7b6049de已实现的ISR副本和两角色查询覆盖
证据，而非重建时隙计算器。新增默认关闭的`--pcm-controller-clock-use`，要求原
`--pcm-controller-clock-capture`；清单声明capture2/provider1，scope version2/execute1。
execute只表示**用于数据面时钟投影**，不是业务AUTO授权或物理时延证明。

## 实际改变与保留边界

`ws63_service_timing_submit/project`仅通过`controller_observe`取父连接所属副本，成功后
复制到执行工作区。TX继续用同一`audio_iob_collect_select`及实际current_group选择窗口，
RX继续用同一`audio_radio_task_project`计算已接受协议目标的条件投影。失败返回原结果，
不更新执行时钟或RX投影、不调用旧Host读钟、不重试SDU/换组。具体原因来自同一次getter。

沿用既有owner/live/父代次、**完全相同的当前ACB参考序号**、capture span≤1000μs、
getter处age≤15000μs及参考≤100ms检查。它们是工程准入门槛，不是标准容差、物理误差
或未来时延上界；之后的选择/提交仍须各自检查时间及原生资源，不能把getter通过当发送成功。

初始源origin、原生构造/发布保护和每次boot最多两个控制诊断CLOCK_TASK仍用旧入口。
源origin确定后仍按绝对origin+k×P生成，未跟随新样本移动源时间轴。没有宣称所有Host
读钟都已删除，也没有改变电源/强制唤醒。正常运行的**TX/RX投影路径**不再发读钟请求。
同一原生gle_isr读钟仍执行恰一次，原生ROM等待的未知上界保持；没有新的ISR应用逻辑。

标准线上PCM、LLCP/SSAP参数、A/R/FT/G/P、父连接占用、时隙、MIC、队列/credit、
周期交付r1、本地2ms门槛、60ms接收基线和数字播放策略均未调整。
本地投影的数值会随实际采样来源改变，因此新旧分布需注明provider版本；不能称为
通过移动协议r1消除迟到。协议目标tick、投影区间、本地执行target与实际回调仍分开。

旧3ms source job声明已被硬件223次overrun否定，本候选不把它重新写成有效上界。
业务planner的物理/Host/时钟证明仍UNKNOWN/execute0；不拿短测max作为最坏保证。
后续仍须修复持续源/组身份、Host等待、原生RX、正常更新/回退及恢复等工程缺口。

## 时间合同及来源证明

`audio_radio_task_sample`的字段布局不变：before/after包围**实际coarse读取**，现在可来自
ISR并早于当前生成或Host RX入口。名字中的task不是采样上下文保证。
remote仍由该点和其冻结的ACB参考投影得到，不是Host到达、源生成或r1。
RX转换使用getter的实际query now进行样本有效性检查，不把旧after伪装为当前处理时刻。
`audio_rx_info.reference_us`仍只允许映射后的源生成时刻；本配置LOCAL/reference0不变。
rate0/association0/read1仍是明确条件模型，不是已验证物理界；CALIBRATED/AUTO不因此启用。

新增有界私有元数据，随**已保留的实际选择/RX身份**复制，不依赖最早4次查询刚好成功：

- `SERVICE_T_CONTROLLER`：kind0，parent/stream/token=TX ticket；对应同slot的
  SERVICE_T_CAPTURE/REFERENCE/WINDOW，保留实际使用点的copy序号、当前参考及query now。
- `RX_CONTROLLER_CLOCK`：kind1，parent/stream/token=原生OPEN epoch；对应同slot的
  RX_IDENTITY、RX_TASK_CAPTURE/REFERENCE/WINDOW。OPEN epoch与装配器rx_epoch不能混用。
- 原`CONTROLLER_CLOCK_POINT kind2`仍保存TX拒绝时同一次副本；CLOCK-stage失败区分
  getter原因，SELECT/PUBLISH失败仍保持独立，不能将getter成功当SDU救回。

getter处now属于本机TCXO域，是准入快照，不是函数返回/生成/提交/正式回调时刻。
SOURCE参考事件时刻仍来自原生事件，observed_us仅记录参考的观测年龄。
只有匹配新清单版本，分析器才接受异步pair早于Host；还必须核对parent/stream/OPEN或
票据、copy序号、当前参考、原始coarse/参考、age/span、query先后和完整投影算术。
旧模式继续要求task读钟的旧时间先后。缺失新stamp、参考改变、错误token及旧/新模式
混配均失败，不靠放宽旧解析器通过。getter失败不伪造SERVICE_CLOCK_FAILURE的原始寄存器，
其旧schema可以保留未采样UNKNOWN，同时新Controller元数据给出已知本地原因。

私有结构扩展通过所有组件源的统一编译开关启用，非公开/线上ABI改变。ISR仍固定2个
binding；新增576B SRAM输入为保留样本的来源证明，无新增PCM队列、逐帧分配或回调。
Host/ISR栈分开审计，回调仍任务上下文。查询计数跨parent生命周期，逐条另存实际流代次。

## 验证与重现

软件模型242/242、1440B池243/243 ASan+UBSan通过；新真实service_timing模型验证
异步时间、双向选择、无Host请求/回退、无credit绕过、失败输出不变和保留旧origin。
工具及反例141项通过，覆盖新来源join、拒绝与参数版本、返回PC/ROM单次调用、无直接
旧读钟路径及错误/缺失/过期证明。主机测试不是硬件验收。

两ON：`build-controller-provider-node1/node2-20261106-r1`，签名SHA-256：

- `7c455e8b1555650c53f7e0c4125dbd4a7d1a1e56d0d1ebafd15ee82d4e5a7d4c`
- `3047b3bfc08c352d8501a11f0919dc53978b67fe8bd1d504c38ffc3021fbffc1`

最终ELF同时证明gle_isr返回PC=函数+24、wrapper比较同一ra、恰一次ROM136576调用，
TX/RX→controller_observe→getter，所选数据面函数无旧task_clock/latch/continue调用，
初始origin入口仍在。该审计是选定调用边及literal证据，不是全CFG/ROM/WCET证明。

`stack-controller-provider-node1/node2-20261106-r1`：组件SRAM输入152121/RW152093B，
非SRAM代码/RO200154/200276B，非全机内存总账；OPEN2720/构造2880不变。
所选TX取钟368/RX取钟528/RX投影512B，native复制112B，未知跳板/ROM/上下文仍排除，
entry sum不当峰值。8KiB/≤7KiB工程门槛保持，软件提交时本候选硬件水位尚未测。

`build-controller-provider-observe-node1/node2-20261106-r1`关闭USE保留capture1观测，
签名逐字节等于7b6049de两份已测观测固件（5138bc90…1756、e7737f6c…548b）。
这是接管开关的对照，不冒充本轮普通SLE全回归。两个模型与四构建263份C/H一致，四个
旧硬件PHY对象及上轮Controller观测对象重放不变。精确结果见
`controller-provider-software-proof-20261106-r1.json`，失败工具夹具保留r2输出。

Python3、FP105 SDK、CMake/clang/ASan依赖与已有工具一致。普通工具只读既有输入并写
新artifacts路径；serial_flash会应用区烧录/nRESET，control_campaign会复位/运行。
完整SDK参数在各driver-command.json，无依赖临时脚本的正式构建入口。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_controller_clock_evidence test_rx_identity_evidence test_service_timing_evidence test_wake_budget_evidence test_pcm_profile test_stack_audit
python3 tools/ws63_audio/controller_clock_evidence.py BUILD --build --provider --output artifacts/ws63-audio/NEW-link.json
python3 tools/ws63_audio/controller_clock_evidence.py RUN --provider --output artifacts/ws63-audio/NEW-clock.json
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

本软件提交前未烧录，设备仍G301/T305上轮7b6049de，正常静止且资源已退休。
下一步先60s实际源/100s观察、正常资源退出后交换G/T物理板映射；并非穷举应用角色交叉。
验证选窗/原生下交、正式内容/消费、CLOCK/SELECT、Host派发和RX错误，保留原FAIL。
Cache MISS/负路径的模型结果不冒充硬件故障覆盖。若新来源与初始轴/窗口不一致，保存
实际协议目标、点、组身份和源时刻，不回退旧读钟、挪r1或改2ms掩盖失败。
随后才闭合可靠预算及业务选择/正常更新，恢复、安全、SLE和1h/24h仍待验收。
源码/工具/说明与原始模型/构建冻结到controller-provider-evidence-20261106-r1，receipt记录
本地源码提交；本小里程碑不能关闭M0～M5或stereo5ms/30ms目标。

## ca1addcd 两种G/T板映射：实际接管结果

四次应用区烧录reset_exit/flash_exit0，固件SHA与软件节一致。先G305/T301，正常TERM/
ACK及资源退休后交换为G301/T305。两轮均为原1440B/10ms mono双向加密4MHz配置，
60ms缓存/100ms期限及本地2ms判据保持。当前G301=node1、T305=node2，均正常停止/释放；
没有运行中的构建或实验。本次仅交换物理板G/T映射，不穷举应用角色交叉。

| 端点 | 源实际首末跨度/μs | TX查询/可用 | TX max age/span μs | RX查询/可用 | RX max age/span μs |
|---|---:|---:|---:|---:|---:|
|G305首轮|59990165|6000/6000|3941/15|5971/5971|1401/13|
|T301首轮|60019383|6003/6003|5577/11|5956/5956|1710/14|
|G301交换|59989057|6000/6000|3997/15|5945/5945|1433/15|
|T305交换|60019077|6003/6003|4256/13|5970/5970|1706/14|

观察窗口分别100.0516031/100.0513605s，不能记为源持续时长。
TX24006/RX23842次查询全部可用；本轮CLOCK/SELECT/GROUP/PUBLISH拒绝及CLOCK_SAMPLE均0，
不只是把旧-15换名为别的错误。四端保留的实际TX choice/RX identity stamp、冻结参考、
条件窗口、真实targeted原生下交一致；初始origin仍匹配旧入口，绝对源时间轴检查通过。
这证明本轮实际使用了副本，不再只是旁观原Host读钟。没有重发SDU、旧读钟fallback、
重定向r1或放宽2ms。查询max不是所有ISR的峰值、未来上界或物理时钟误差界；MISS/
reference-change/age等负路径未在本轮硬件触发，不能用模型结果替代。

| 端点 | 公开提交/原生装载/安全退休/取回 | 正式有效RX | 有效消费 | 原生RX错误 | 完整帧Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
|G305|6000|5930|5925|29|40|69|
|T301|6003|5956|5952|44|0|44|
|G301|6000|5942|5937|55|2|57|
|T305|6003|5952|5948|30|18|48|

正式23780/消费23762，18差额为STOP后cancel_after（5/4/5/4），expire_before/after0。
正式已交付内容错误、重复、乱序、原生/公开overflow及ISR应用回调0，范围是这两次实际源。
全部24006原生TX仍为UNCONFIRMED，不是RF ACK；公开failed/expired/cancelled0。
正常TERM/ACK/peer-term，所列TXPD/buffer、原生与公开TX/RX占用0，credit2，fault/
owner_fault0。安全退休与对端正式回调分开报告。原生RX错误158、Host迟派发60、补零218
是不同边界/单位；即使总数巧合也不推断同一批无线丢包，未关联的根因仍UNKNOWN。
原control两轮FAIL/exit1保留，不将独立观察器exit0改称M0～M5通过。

每接收端全会话正式PCM字节8539200/8576640/8556480/8570880，消费字节8532000/
8570880/8549280/8565120；按对应对端源实际跨度除得名义有效载荷速率约1.13819/
1.14374/1.14050/1.14299Mbps。包含建流/STOP边界，不是空口吞吐或稳态验收率，未相减
跨板时间。精确计数和计算口径在controller-provider-session-accounting-20261106-r1.json。
旧7b观测有6次CLOCK_SAMPLE、本轮0，不能跨会话证明“救回原6个票据”；正式总交付反而
低于那轮，不能据读钟失败消失就宣称业务质量改善。未做重复交替A/B或干扰受控归因。

| 端点 | 周期判定 min/max μs（样本） | 正式回调 min/max μs（样本） | 正式回调≥本地cutoff | source job max/超过旧3ms次数 |
|---|---|---|---:|---:|
|G305|2/2445（5970）|527/2761（5930）|243|3310/53|
|T301|1/1844（5956）|482/2239（5956）|50|3183/3|
|G301|4/2056（5944）|434/2347（5942）|118|5727/491|
|T305|98/2248（5970）|531/2513（5952）|442|3009/1|

全部bins/最差帧身份在各runtime-budget/delivery-distribution原结果。以上相对条件
投影的本地执行target，不是精确r1或标准规定2ms容差。853次正式回调超cutoff与60次
完整帧Host迟派发是不同边界。548个source job超过旧3ms，尤其G301 max5727μs、491次；
不能用其它较好端点或平均值掩盖该异常，旧预算仍无效。callback最大3870/3578/5351/
3058μs是不同起点/样本，不能和job max相加或相减构造峰值。

接收端软件完整→数字校验本地范围依次58053..61181、58908..61823、57400..61187、
59377..61957μs；消费tardiness max998/1730/1044/1694μs。
绝对播放时间轴未按每帧到达重置；局部完整时刻抖动会改变剩余缓存时间，不代表配置
改成了57ms。软件完整包围max61/560/61/585μs，与Controller采样包围是不同测量。
完整→协议派发wait max5086/7284/5430/7436μs包含等待协议目标，不能全部当无用Host排队。
LOCAL/CALIBRATED0、无可靠跨端校准误差界，无GPIO/LA或模拟音频测量，端到端100ms/
30ms仍未验证。Host阶段报告size8192、peak3400/3620/3588/3588、overflow0；不是IRQ/
ROM/安全/异常全部路径的完整峰值。1h/24h、恢复、安全负面、普通SLE全回归继续未完成。

### 后续Host调度入口已有具体证据

保留的10条Host晚帧均发生在实际公开STOP接受前。按同一设备同一失败的
`failure-target`与`failure-HostEntry`相减，G305前4条Host进入在target前495～585μs，
G301两条在前494/506μs，T305一条在前1090μs；另3条T305已到target后1740～1774μs
才进入Host。不能把它们统一归为timer或空口问题。

ca1addcd的普通work顺序为：ws63_service_channel.c:989完整native_channel_poll →
:994 tx_completions → :998 periodic_poll。Host入口的held-only due pass若尚未到target，
正常返回是正确的，但后续批处理可能跨过target。代码顺序与本地时刻支持优先核查
**批处理之前/之中的受保护周期队列检查点**，复用due_owned的父连接、安全、终止、
STOP和资源守卫；尚未证明某一被调函数就是原始阻塞根因，也没有证明一个检查点能解决
全部晚帧。另3条已迟到入Host，仍须独立查timer/relay/FIFO等待。

派生表和对应提交源码行、SHA、单条post/group保存在
controller-provider-host-frontier-20261106-r1.json。它不是匹配对端SDU、CPU/WCET或根因
证明。下一阶段先做有界调度改动及生命周期/credit/回调重入测试，再重复两角色；不增加
无依据队列/credit、不放宽判据、不把min/max自动交给planner当已验证上界。

原始control-controller-provider-g305/g301-20261106-r1、四份flash-controller-provider-
301/305-r1/r2及各原UART/固件/argv保留。权威汇总controller-provider-hardware-summary-
20261106-r1.json、独立crosschecks同前缀；原始FAIL和历史索引不改写。代码ca1addcd、
固件SHA、正式工具/分析、本节文档冻结到controller-provider-hardware-evidence-20261106-r1，
receipt记录本地文档提交。数据时钟接管小里程碑有真实正向证据；M0～M5及批准的
stereo5ms/30ms、正常AUTO更新/回退、多SDU、资源恢复和长测均不能据此关闭。

## 2026-11-20 周期BODY接入：复用原机制，待SDK/实板

上一周期BODY候选840aee0c/P未启用该机制，每SDU TX/RX仍发起Host原生无线锁存。
P四轮失败的既有R1/阶段历史在host-role-cause-20261120-r1只读复核；旧timed-only
review入口明确拒绝该BODY清单，保留其拒绝日志后按已有BODY及owner-v2模型读取，
未篡改manifest。G既有first4失败多在target后约1.7..2.2ms才进入Host；另有源flush
跨目标，均不能把所有迟到称成无线/纯CPU，也不能将提优先级当作已证明修复。

显式复用--pcm-controller-clock-capture + --pcm-controller-clock-use，只开放
retained/ready-project/pre-TX的BODY组合，manifest capture2/provider1/body_controller1
严格配对。原生ISR仍只执行一次原厂读钟，既有返回PC校验、冻结ACB参考、snapshot年龄
15ms/span1ms/当前reference一致性保留；getter失败既不发布旧数据也不回退Host latch。
初始origin仍旧来源。time quality仍LOCAL/physical_bound_verified0，当前条件投影
不是可靠物理误差界；协议tick/A/R/FT/G等不改变。本地投影数值可能因采样来源变化，
必须分别报告，不将丢弃减少自动称为同步/传输修复。

实际C组合复用normal BODY的双角色OPEN/START、纯PCM→323BODY→正式回调/数字sink、
STOP保留通道再START、迟到旧事件隔离及RELEASE，增加provider拒绝不分配/不读Host
latch断言；再复用真实native RX FIFO组合。独立native getter测试核对真实实现的
身份/reference/age边界；这些C模型仍有时钟/Controller/安全/EM/调度夹具。8项
ASan/UBSan/default LSan、1516工具通过，未新SDK或实板。

accepted-prefix新Host墙钟用同票SERVICE_T_CONTROLLER.now_us到原observed_us，保留
原clock.before/after为真实ISR副本；两者不能混淆。IRQ窗口也按query窗口匹配，不以
旧采样时间伪造当前ISR排除区间。旧provider0路径判据保留，provider1缺stamp/错代、
错reference/过龄/重复全部FAIL。工具test_body_controller.py覆盖这些反例。

软件证据artifacts/ws63-audio/body-controller-software-20261120-r1/；提交号见回执。
下一冻结P/U/U/P×G301/G305，固定旧P字节与新U候选、3s×2源/40s观察，不改原验收。

## 2026-11-20 BODY首轮P/U：止于观察器缺陷，候选不推广

固件U源码ce531133、冻结11ca14ab。原P为840aee0c原字节。8轮计划实际只完成
P G301/T305及U G301/T305两轮；U交换角色和剩余ABBA没有执行。第2轮两端均完成
正常保留通道STOP/START/RELEASE和资源退休，但accepted-prefix读取器要求了实际
`SERVICE_T_REFERENCE`不存在的source_generation/ticket，按固定规则停止。原JSON、
driver FAIL及frozen工具全部保留，不修改后声称原轮通过。

实际REFERENCE含slot/kind/generation/owner/sequence等，source/ticket在同slot的
SERVICE_T_CAPTURE及SERVICE_T_CONTROLLER.token中。修复仍核对generation、owner、
current reference、slot/kind、CAPTURE source/ticket及stamp token/年龄/包围，未删除
所有权或时效检查。回归夹具不再虚构两个字段，新增缺失/重复/错owner/generation
反例。1516工具通过。posthoc.py对同原始字节独立重放，prefix/IRQ关联可闭合，
原结果SHA不变，新的全质量仍FAIL。新工具SHA见posthoc-receipt，非新硬件尝试。

|组/物理映射|生成|公开接受|正式有效/消费|补零|native RX错误|Host准入迟拒/派发晚|
|---|---:|---:|---:|---:|---:|---|
|P G301/T305|1204|1204|834|350|0|87/188|
|U G301/T305|1208|1206|822|371|10|82/97|

8段源实际first-to-last2.989976..3.040289s，40s只为观察窗口；不是持续40s或完整
ABBA比较。内容/重复/ISR应用回调错误0。两组有限数据不能证明因果改善/恶化，也不能
将查询失配/本地准入和native错误相加为逐帧无线丢包。协议A/R、无线、BODY/PCM、
F/D、cache60ms、2ms、credit2均不变，投影来源分别记录，LOCAL/物理误差未验证。

U Controller累计TX查询1206，可用1125、reference拒绝81(T305)，RX查询1009、
可用1001、reference拒绝8(G301)，没有Host锁存fallback。这些是查询次数，不是独立
空口丢包数量。两个scope跨保留通道的两代累计，POINT保存各自原generation1，当前
scope打印source generation2；不能把这组scope误称末代计数。实际每SDU选择stamp
仍保存自己的source generation/ticket/current reference。拒绝说明正常时序下并非
总有可用的同reference副本；不能为提高可用率放宽guard或将旧副本重新标成新reference。
这也是当前不推广U、保留P默认的理由，尚未验证U的G305/T301映射。

合计2136原生接受=编程=安全退休=Host收取，均UNCONFIRMED；native cancel/expired0。
公开2136 UNCONFIRMED+193expired+81failed=2410，另2次API NO_CREDIT拒绝；failed81
没有原生接受，不得当成空口结果。只在最后service scope分类的expired89另账，
其它104不由这些scope解释。所有27 STOP正式尾帧排空消费，取消/过期0。四端最后
13资源全0/CPU恢复/credit2；当前物理U G301/T305已退休，flash/ELF身份见terminal-state。

U音频组件已分配SRAM输入140472B，相对P137728增2744B，非厂商/堆峰值/EM/任务栈
完整预算。getter自身96B/observer32B，native submit192/112B不变；72个有限Host
checkpoint最高4372/8192、overflow0，不是全安全/ROM/异常上界。U T305 maxjob11512us、
末代305job中302超3ms，保留该异常，不以其它最大值或均值掩盖。relay4KiB水位未测。

证据索引2251文件，SHA256 `f7b83f554234d9ef8bfcf8aa2936313f904d5e705c1eafe9029431d9e64a2ba9`。
原始命令、固件、采集器、UART和匹配退休快照在readiness/control/build/flash/snapshot-
body-controller-20261120-r1系列；分析在body-controller-hardware-20261120-r1。
posthoc.py明确使用修复reader且保留原FAIL。源码提交见同目录commit-receipt。
本项只完成BODY入口选择与失败判别，未解决Host调度/失步/校准E2E/高格式/AUTO/
普通SLE/安全恢复/1h或24h及M0～M5；后续仍按正常P链路处理已测等待，不扩大缓存
或后移r1/截止来消除失败。RF唯一封装及第三方互通仍未执行。

## 2026-11-20 当前正式PSK4M BODY的接续边界

RX同请求延长到原1000us采样预算的候选4f9334bb已作A/B各一轮T301/G305。B的222
次续取全部时间耗尽，无ready/可用采样；不能再只因256poll约70us而增加等待。角色
交换因预定T非空STOP覆盖未满足而未执行，资源安全静止和原FAIL分账，详clock-acquisition-budget。

下一优先复用现有副本，隔离“只替换RX来源”，TX/source/启动guard保持原接口；
保留当前same-reference、parent/generation、age/span、原始coarse/TCXO及条件投影的
检查，失败关闭且不fallback。须重新核当下320B/4MHz正式链路，不能用旧1440B结果
替代。旧BODY U的81拒绝是T的TX，8是G的RX，不能反写成T的RX故障证据。

静态直接事实（当前ws63_native_llcp.c / ws63_controller_clock.c）：gle_isr开头的
唯一原ROM读取被按真实return-PC包围；clock_observed保存该时刻的reference.sequence。
而evt_task_gle_acb_save_time_info在原处理后只对真实新事件更新reference.sequence，
getter要求copy与current sequence完全相同。因此“capture之后reference正常前进，
直到下一copy之前查询”的条件路径会明确REFERENCE拒绝；这不是允许复标旧副本的理由。
当前尚未按同ISR/同父事件逐次证明本轮Host LATCH失败的电源或唤醒机制，不新增
未经验证的ISR request，也不把observed_us改成接收/源生成/r1。先复用并核真实RX
入口与副本版本，再据必要证据完善生产/参考顺序，不重建另一套监督框架。

2026-11-20 已落地独立RX-only版本（525a7e20 / f0b301f5），非旧global provider：
严格getter只用于正式RX，TX/source/guard仍Host；native producer/reference无改写。
ABBA两角色共4轮，T的RX取得拒绝从A156/139降到B2/1 PAIR，reference/age拒绝0，
但T TX过期85/83升到307/254，整体正式交付A1501、B1463，候选不推广。PAIR具体
producer子原因、供给退化及Host/ISR/相位贡献仍未知；不是根因全部解决或空口成功。
实际原始日志、独立复算、严格资源/原判据和下一步见clock-acquisition-budget.md
末节。旧U81 TX/8 RX结果、旧预算失败及原标准/RF/同步边界继续保留，goal ACTIVE。

2026-11-20 prepared-source局部排序BC CB已实板（c2ec84bb/b18239be/4b830c36）。
严格RX-only来源未变，C偏好实际触发2352次；T RX拒绝却从B2/2到C19/25，全部
PAIR/BUSY，非reference/age。当前getter的零字段为占位，未保存原ISR失败输入，
不能声称TCXO返回0或锁存硬件已坏。下一用原producer已有coarse/before/after补
定点子原因/身份，不新增ISR请求，不放宽校验或伪装成功。源过期局部改善但整体
正式交付C1404/B1421，仍默认OFF，完整证据/边界在post-phase-budget.md末节。

2026-11-20 原 PAIR guard 输入判别（独立观测小里程碑）
--------------------------------------------------
承接5336aef80的BC CB四轮，不将getter零占位解释为ISR输入。仅在已有RX-only
Controller构建增加pcm_rx_pair_diag_version=1；legacy manifest缺省0仍可离线重放。
clock_observed的原OR校验、失效旧副本、strict reference/age/span及返回值均不变。
失败分支保存原调用参数coarse/before/after、seen、最后有效sequence及首个失败条件：
1 before=0；2 after<before；3 span>1000us；4 coarse超30bit；5 sequence耗尽。
这些是输入拒绝条件，不是TCXO、电源、ROM锁存或无线故障根因结论。

每binding仅一个32B最新拒绝记录；有效pair只清condition。getter在同父代次锁内
复制，且仅PAIR时发布该记录；所有错误仍保持out不变。沿既有first4 RX失败metadata
保存，退休任务输出RX_PAIR_REJECT version1，与RX_CLOCK_PROVIDER按slot/parent/
stream/counter/seen/sequence一致关联。provider原零占位不变，禁止用原失败输入投影。
没有新增读钟、ISR请求、动态分配、ISR打印、PCM队列或协议报文。后续有效采样、
父代次变化不能泄露旧拒绝记录。超过first4的失败详情仍缺证据，不等同全ISR记录。

实现：platform/ws63_native_llcp.c、ws63_controller_clock.h、app/audio_service_session.c。
独立工具：rx_clock_evidence.py按首个失败谓词重新计算，不相信打印的condition；
typed profile/control manifest必须显式同版本，缺失/重复/错身份/错谓词失败。
组合验证：test_native_rx_pair_diag执行实际native C原guard/getter/owner路径；
ROMclock、TCXO、native event/reference仍是既有主机夹具，不是硬件精度证明。
sequence耗尽仅工具合成覆盖，未通过实际C运行到UINT32_MAX。
首次GCC构建在未修改audio_ssap.c既有conversion告警处失败，保存r1；使用既有Clang
sanitizer配置r2。新增Controller/RX trace组合曾触发Host独立夹具硬编码reference6；
隔离两夹具，旧Host测试独立保留，不改变运行时代码以迁就夹具。
证据：artifacts/ws63-audio/pair-diag-software-20261120-r{1,2}/。

预冻结实板recipe：tools/ws63_audio/configs/pcm-rx-pair-diag.json，固定两轮交换G/T、
每端两个名义3s源、40s观察、0重试。先核当前B prepared-r2 T305/G301真实静止与
固件身份，再烧录；保留全部原质量/覆盖FAIL，独立核map/实际安装/资源安全退休。
本阶段只回答PAIR输入，尚非修复供给/迟到/交付或物理时钟边界；高目标/AUTO/M0～M5
继续ACTIVE。SDK、实板、实际时长与资源结果后续独立记录，未执行不得算通过。

软件最终结果：Clang ASan/UBSan相关81/81、工具1566/1566通过；final-1/2/3.log及
commands.json/inputs.json保留可复现输入。尚无本版本SDK或两板结果，不作硬件声明。

SDK冻结（源码d8838d22）：两份build-pair-diag-node{1,2}-20261120-r1各74审计通过，
ROM/Controller库SHA仍与固定身份一致。signed SHA256分别：
node1 461a18d5d86c3e7835304aa5db9f267e0b53faf429b2527be685ed282f7813b9
node2 e9634826bf91671ba33d601b78758816315047a32161e127c6d229159b05e715
完整ELF/manifest/asm哈希、命令与审计见pair-diag-sdk-20261120-r1/freeze-summary.json。
DWARF实际pair记录32B、trace88B、RX trace1488B（<=2048）、native binding1480B。
组件已分配SRAM输入152992B，相较C152624增368B（包括布局差异），不是全栈内存；
选定OPEN2912、RX608/576，producer/getter入口48/96B，未计全Host/IRQ/ROM/异常峰值。
旧四轮8份RX日志以新工具按legacy0逐结构完全复算一致（legacy-rx-replay.json）。
下一执行已冻结两轮角色交换，不扩大矩阵；本条仍非硬件验收。

2026-11-20 原PAIR输入两板结果（固定2轮，0重试，未改变校验）
---------------------------------------------------------
执行源码d8838d22、冻结f98cd4cd；recipe pcm-rx-pair-diag.json，C prepared-source
候选仅作诊断，未推广。第一轮T301/G305、第二轮T305/G301。两端各两个名义3000ms源，
40s仅观察窗口；8个实际首末生成跨度2988423～3049967us，见summary逐源记录。
E310 RX2未改接，仍23121309；没有音频板RF或第三方封装互通结论。

| RX查询端 | calls/usable/PAIR | 保留的原始PAIR跨度us | 其余详情 |
|---|---|---|---|
| T301 | 497/490/7 | 3908,3881,3875,3879 | 3次未保留 |
| G305 | 287/287/0 | 无 | 无PAIR |
| T305 | 492/465/27 | 3602,3578,3606,3578 | 23次未保留 |
| G301 | 230/230/0 | 无 | 无PAIR |

8条均独立复算为condition3（after-before>1000）；coarse/before非零且时序正向，
seen/sequence/parent/stream/counter均与provider对应，8个不同publication。只是已有
first4失败查询前缀，不是完整producer记录；34次PAIR中26次仍没有具体输入。不能把
8条样本外推为全部34次，不能把previous getter的0占位当作TCXO返回0。
reference/age/project/admission拒绝0，未放宽strict reference、15ms age或1000us span。

固定ROM 0x136576..0x1365a6确有发起请求后检查0x49001500 bit31的循环，所查函数
无软件超时（coarse-clock-rom.asm）。目前wrapper跨度包含原ROM事务、TCXO调用开销、
中断/抢占等墙钟，未分离这些贡献。可支持“长采样括号触发拒绝”的直接机制，不支持
“全部在ROM轮询耗CPU”“确定电源未醒”或“把span上限改到4ms即可修复”。仍不得将
返回时刻直接冒充已校准的采样时刻，也不复标旧reference、增加读钟或静默fallback。

| 轮次 | public/本地过期/其它TX失败/native退休 | 正式/消费/STOP取消/补零 | Host准入/派发迟到 |
|---|---|---|---|
| T301/G305 | 1201/401/6/794 | 743/734/9/449 | 26/8 |
| T305/G301 | 1205/448/23/734 | 678/667/11/512 | 15/2 |

2406提交=849本地过期+29其它失败+1528native安全退休（全部UNCONFIRMED）。
1528=4 native TX到对端入队UNKNOWN+8 RX blocked+10 BODY前其它+34时钟拒绝+
41 Host准入迟到+10 Host派发迟到+1421正式有效交付；1421=1401消费+20 STOP取消。
计数闭合不等于961次补零逐帧结案。6个native错误描述符与4个UNKNOWN未逐帧证明对应，
不命名CRC/MIC/flush。应用内容/重复/ISR回调错误0，16个有界CRC样本独立比对一致；
不是完整空口捕获。两轮原质量FAIL及G空DRAIN非空覆盖/lifecycle FAIL全部保留。

两轮正常控制、同native epoch的STOP/START/最终RELEASE、首8事件live map、正常phase
协商和实际安装/读回成立。4个postflight的13项native资源0，公开池0/credit2，worker
分配/删除/释放各1、pending/fault0，CPU resumed；未强制清空引用资源。有限Host栈水位
3912/8192且未触发越界，不是全部安全/异常路径上界。当前装C诊断node1 T305/node2 G301，
已RELEASE并静止；下次必须用这份实际ELF/flash metadata检查，不能误用旧B布局。

证据根：artifacts/ws63-audio/pair-diag-hardware-20261120-r1/，summary.json、
pair-input-review.json、provenance.json、全部raw/冻结observer索引。
复现（新输出目录，纯离线）：
python3 artifacts/ws63-audio/pair-diag-hardware-20261120-r1/review.py /tmp/ws63-pair-recheck
11项输出独立重放及清理后重放逐字节一致。2453输入索引SHA256：
a3806676c068d227ff4449fb52c703c3d24ff931e83ca9f7a84edb42f50e0a63
旧5587/4697/4419输入全部重新核SHA一致，未删除原FAIL。
安全清理仅本轮无进程引用的SDK cache及两个host CMake cache：491482393B，其中
根分区207136876B、/tmp284345517B；保留配置、所有固件/ELF/map/UART及失败记录。
详pair-diag-cleanup-20261120-r1/inventory.json与cleanup.json；根可用约230GiB。

下一优先：复用既有IRQ/任务观测拆分长括号的等待/抢占/调用边界，独立补到期源延期及
SOURCE_SKIP代次身份；不因定位到condition3就放宽clock guard或改缓存/r1/credit。
高格式低时延/AUTO、正式交付率、资源恢复、安全、普通SLE、补零逐帧、校准E2E、
RF/第三方及M0～M5长测仍未完成；本项只关闭8条查询的直接拒绝条件，goal ACTIVE。

2026-11-20 后续source-due r2两轮（02d81163/37782b92/361e1578）继续使用原strict
RX-only/PAIR版本1，未改采样或容差。T301/T305 PAIR37/40，保留8条仍condition3、
span3579～3722us；其它69次未保留输入，不外推。新诊断不是性能对照或时钟修复。
本次从实际ELF将IRQ47 handler0x14d400命名为dts_osal_gle_isr，静态通过0x183924
slot间接调用，gle_isr_init_ram写入gle_isr；该slot未新读回。OsIntHandle对47调用
ArchIntUnlock，不能排除嵌套抢占，PAIR总括号仍不可等同ROM纯轮询成本。
第一轮G305事件late1为原严格时序失败，安全退休与时序分账；当前source-due r2 C
T305/G301已RELEASE，4端资源0/credit2/CPU运行，原FAIL保留。完整计数、3213证据
索引、原失败review及源等待下一改进边界见post-phase-budget末节，goal ACTIVE。

2026-11-20 dc9cc257内部续办位同源码ABBA（冻结81c3ac8b）未改任何读钟/strict RX
策略。PAIR A59/B50，共109；保留16条均span3623～4001us，93次缺输入详情。供给
稍好不能宣称锁存或同步修复，B另有native错误15/UNKNOWN12，未推广。下一按TX路径
核查已有当前ref有效副本与Host新锁存的接入边界，不复标旧reference、不接受坏pair，
不重复旧global provider。当前A混合位T305/G301已RELEASE，8端资源/credit2/CPU运行
正常；实际镜像与4756证据索引及全FAIL见post-phase末节，goal ACTIVE。

2026-11-21：默认关闭的 RX last-good/SPAN 候选，首个实现节点
-----------------------------------------------------------
承接55624a10/1a5c5061的最新工作树与已退休CANCEL两角色证据。原97映射差额中76
属于本地RX时钟PAIR拒收，而不是76次无线丢包。当前producer在任何坏新采样后都
清除旧有效副本的valid；即使先前副本仍有相同父参考/短龄，也不能供完整SDU投影。
这里只实现可验证的私有候选，不扩大支持能力、物理时钟保证或M0～M5通过范围。

WS63_AUDIO_PCM_RX_LAST_GOOD默认未定义，只能依附RX-only Controller owner：
- 新采样仅SPAN超限、其coarse合法、旧对象已valid且序号未耗尽时，保留原对象。
  ZERO/REVERSED/COARSE/SEQUENCE或reference采集失败仍原样失效，不接受坏新采样。
- Host getter增加有界整数连续性拒绝检查：旧有效bracket与新坏bracket时间顺序、
  30bit coarse差值及125us量化区间必须可能相容，反跳/过大跳跃/区间不相交拒绝。
  这是必要条件，不是TCXO/G时钟速率校准或物理误差上界。ISR不新增clock/MMIO/轮询。
- 旧对象的reference不重标、before/after不刷新、sequence不递增；原owner/live/
  generation/current-reference精确相等、interval/T同步标志、100ms参考龄、15ms副本龄
  和投影检查全部保留。超限采样不被拿来投影，旧对象不能跨一次原生参考更新。
- out在任何错误时不变。两字节错位、EM重叠、封装、r1/2ms/cache/credit及TX Host
  clock不变，不在ISR交付应用或持有借用RX指针。新参考或正常有效capture可结束该状态。

真实native C/包装器的四项Clang ASan/UBSan模型通过：新旧策略、原LLCP、原PAIR。
新增case覆盖两次连续SPAN、30bit回绕、15ms/15001us、错时间区间、coarse反跳/过跳、
interval变更、实际reference publication、其它invalid条件和任务/代次误用。原生
时钟、硬件与OS响应仍为夹具，不是实板；完整SDU/服务/sink组合和SDK未在本节点执行。
首次失败来自测试新发布reference后把fixture时钟倒退，已修复夹具而非放宽生产检查，
原失败和复测日志都保留于rx-last-good-software-20261121-r1。

实现：platform/ws63_native_llcp.c、ws63_controller_clock.h及原CMake/native LLCP测试。
SDK CLI/manifest、任务退休观测及两板对照尚未接入，不在产品或当前板上启用本候选。
下个节点只补必要的选择/观测与真实C组合，冻结后接既有两板固定次数对照；若当前
reference变化使候选始终不合格，记录零rescue，不靠放宽reference/age取得通过。

同日第二节点：--pcm-rx-last-good接入原build_audio/component/profile及成对观察器，
默认OFF，明确排除其它隔离优化；没有更改周期或信道/时隙。新固定≤384B的任务
metadata只保存前2次可用旧副本（含标准counter/流代次、好/坏bracket、coarse、
reference及投影结果），记录considered/usable/投影失败和原因/omitted；无新PCM池、
任务或ISR输出。原退休出口输出RX_RETAIN_*，usable不是应用交付，零次不是成功覆盖。
原观测契约不自动接受新记录，manifest匹配才解析；两板本地代次仍各自核验。

真实C service_timing RX投影/固定记录/原TX Host路由和原native/PAIR四项sanitizer
回归通过（与首节点去重共6模型）；5新工具case及全1669工具通过。最初Python夹具
使用a/b非法设备键被原授权guard正确拒绝，已换为301/305，不放宽guard；失败说明
保留。证据rx-last-good-integration-20261121-r1，当前仍无SDK/硬件候选通过结论。
新linked审计将从有尺寸ELF验证helper只由任务getter调用、ISR/热路径不输出、
冷报告仍原退休入口。配置pcm-rx-last-good.json已预注册A/B/B/A各物理映射，复用
CANCEL原A，两B SDK冻结/实际栈内存核对后即接两板，不继续追加泛化软件测试。

首个B SDK C编译完成，但新审计因冷函数实际命名rx_retention_report.constprop.16
停止，未生成可用manifest或烧录。只修工具允许唯一的真实有尺寸FUNC/constprop
克隆，仍按ELF地址/size取指令，拒绝歧义/非法调用；不更改C策略或跳过审计。
实际失败ELF六函数路线重新核对通过，6项相关工具测试含边界外假调用、真实边界内
禁用调用与重复克隆拒绝。原SDK失败日志保留于rx-last-good-sdk-20261121-r1，下一
新目录重建两份候选；不把本次离线ELF复核写成完整SDK或实板通过。

078226f0两份r2 SDK已完整构建，各80链接审计通过；相对CANCEL原A唯一pcm/native
manifest变化为pcm_rx_last_good_version absent→1，所有原媒体/无线策略字段相同。
Controller库仍017a773c...。实际组件SRAM输入157252B，较A156964B增加288B，
非整机RAM/动态峰值；选定OPEN路径仍2912B。helper16、getter96、producer48、
冷report144、service report96、TX submit224；RX project240B较A128B增加112B，
硬件阶段仍执行8192B栈/峰≤7168B工程余量门禁，不把选定帧当完整调用链上界。

node1 sign2a1f9e3a3a10e6642c8153bddcf6d48d3d188d007f743c18edd2b50bd35cd08f；node2
signb95d641e082a274db4237d5e7eb579d1d0065b857690ea279358437e0c8afda1。
freeze-summary/builds/实际命令、ELF/map/源码与静态审计见rx-last-good-sdk-20261121-r2
和stack-rx-last-good-node1/node2-20261121-r2。r1失败ELF/日志保留，不覆盖原FAIL。
当前两板以CANCEL round02实际receipt/ELF核查13资源静止、worker退休且CPU恢复；
preflight及冻结矩阵在readiness-rx-last-good-20261121-r1。下一直接执行预注册四轮，
本记录时尚未烧录B或新增PCM轮次；RF309授权等待不作为301/305验证的前置。

首轮A完成后的安全边界修正一个采集工具缺口：control_campaign.py原expected-board
显式字段表漏传pcm_rx_last_good_version，B固件声明1会被记录为缺失/默认0，导致
新观测无法正确解释。已先用真实两份B manifest在Session之前停止的模型入口重现，
此时没有打开设备；A仍按原固件/契约完成，未在活动采样中改工具。仅在A结束并
双板退休后补一个显式字段、回归默认0/候选1的实际采集元数据路径。缺mandatory
journal的首个测试夹具被原guard拒绝，改为复用现有synthetic journal夹具，未放宽guard。
7相关/1671全部工具测试通过，真实B manifest的同一无设备入口现在完整保留两个1。
metadata-model-before/after证据在readiness-rx-last-good-20261121-r1；不改固件或原A
campaign/结果，不重建C来冒充新固件。原四轮已在A的原生LATE/CANCEL门禁停止，
修工具不授权恢复剩余轮次；B硬件效果仍未验证。

2026-11-21 预注册 ABBA 实板中止：只执行 A，B 未烧录
----------------------------------------------------
6018370a冻结后，按已授权301/305执行第1轮A T301/G305（原e7959814固件），
每端2段名义3s源/40s观察。G305原生LATE1、CANCEL1触发原all-normal门禁，剩余
3轮未执行，0硬件重试。没有为取得B数据新开另一矩阵；候选未提升，实际沿用次数
及性能收益均未实测，不能把本次A正式收包当作last-good成功。

| 本端 | 生成 | native接受/编程 | 正式/消费/STOP取消/补零 | 源首末跨度us | Host峰/8192 |
|---|---:|---:|---:|---|---:|
| T301 | 582 | 212/212 | 430/422/8/166 | 2990236、2990254 | 4180 |
| G305 | 605 | 490/489 | 201/201/0/367 | 3039935、3010524 | 3912 |

公开1187=下交拒绝485+native接受702；下交拒绝为公开expired460+其它failed25。
native接受702=实际programmed并安全退休UNCONFIRMED701+编程前本地expired1；后者
公开完成计入failed1，故公开TX_OUTCOME其它failed合计26。不得把接受702、program701
和对端正式631互相替代。因存在该native expired，严格pipeline工具在T方向的
peer_native_retired（原专用“全部接受均编程”范围）保持false；未为本轮改成通过。
仅编程边界计数为701=RX offered前UNKNOWN7+本地paused拒收2+BODY前未分类4+
RX时钟拒收26+Host准入迟24+派发迟7+正式631；631=消费623+STOP尾帧取消8。
7个原生错误描述符、533次补零和上述缺口没有逐帧对应证明，UNKNOWN不命名空口丢包。

应用报内容/重复/ISR回调错误0，16条有界callback CRC样本独立检查通过；完整原质量
FAIL保留。正常控制/phase实际读回/首8 live map、两代STOP/START保留ISO及RELEASE/
资源退休成立，但不表示本轮原生事件全部正常、非空DRAIN覆盖或完整协议验收通过。
两板13资源0、两次暂停各credit2、worker已删除/释放、CPU resumed，未强制清零引用。
有限栈水位未溢出，不是B新增RX栈帧或全部异常路径的硬件验证。

真正新增的CANCEL正向证据见native-event-anomaly.md：G305事件368的一条完整记录，
上一编程快照367不匹配，原始info0=82660/env80=0，原native及adapter返回均0；没有
CPU时刻/上游调度原因，不据此把CANCEL解释为应用STOP或原因已修复。后续先沿真实
SW回调/EEQ派发与事件预留路径判别原因，不追加盲复现或放宽原native门禁。

证据rx-last-good-hardware-20261121-r1及readiness-rx-last-good-20261121-r1，原
control-rx-last-good-01-g305-20261121-r1、实际flash-rx-last-good-01-*回执全部保存。
summary、原冻结observer的完整FAIL JSON及两selected UART四输出独立重放字节相同。
3941输入封存索引SHA ef57767d1483c74bf714414d41915fcdc782b113609d78fea925c8ef8789d3d9。
复现：python3 artifacts/ws63-audio/rx-last-good-hardware-20261121-r1/review.py NEW_ARTIFACT_DIR。
当前安装A T301 node1/G305 node2，今后用本轮回执/原CANCEL ELF预检，不用先前round02
或未烧录B的布局。RF309/IQ0、校准E2E/高格式低时延/AUTO/安全恢复/SLE/长测及完整
M0～M5保持未完成，goal ACTIVE。

## 2026-12-09 当前加密 PCM 的收发取钟隔离

G305／T301 的上一轮 320 B／10 ms 正式链路保留原质量 FAIL。T301 的
`RX_PROVIDER_SCOPE` 为 5760 次查询，5100 次可用，623 次采样对拒绝和 37 次
父参考拒绝。首四个失败采样对跨度为 2816、3408、2836、2832 µs，均超过
1000 µs。其余拒绝仍按汇总类别报告。原始 UART 在
`artifacts/ws63-audio/control-iob-rx-owner-unbind-g305-20261209/23121301.uart.bin`。

当前主线的 T 端 TX 超时回退也读取 Controller 采样。启用旧样本直接共用原
getter 会把 RX 对照扩散到 TX。现保留原接口为严格读，只有正式 RX 投影
可从独立入口读取 SPAN 后保留的有效采样。非法输入、父代次、同参考、
前后两对的连续性、15 ms 副本龄及原投影检查保持。TX 仍只接收有效的当前
采样，超限新采样也仍不参与 RX 投影。ISR 没有新增时钟、日志或应用回调。

`--pcm-rx-last-good` 仍默认关闭。当前带独立源 timer、成对空闲租约、
原 CANCEL 观察、TX 严格回退和 Host 截止入口的组合声明 manifest
`pcm_rx_last_good_version=2`。允许单侧接收候选，旧 v1 对照仍需双侧声明。
复用 v1 退休记录格式。可用旧样本次数、成功投影、正式交付和消费分别计账。
无射频、校准时延或长期交付推论。

#### T301 单侧实板对照

固件源码 `3520c7b3c`，采集器修正 `57502e6c`。沿用原
G305 应用，仅写 T301 `[0x230000,0x3e4000)`。两板写前读回与前任
逐字节一致，T301 写后独立读回 1,785,856 B，与签名及擦除尾部逐字节
一致。签名 SHA-256
`f76c179751f37c6be5ad337dbebb1b97fc0de059e02c20fc19353e8d346f8a39`，
整区读回 SHA-256
`53686c215a086115b160363d0918800326018828a7bb80dab3e09052913bf9d9`。
构建参数和 `pcm_*/native_*` manifest 唯一政策变化是 T301
`pcm_rx_last_good_version` 从 0 到 2。ELF 审计核实 RX 和 TX 调用不同的
入口，以独立常量选择保留或严格读。组件 SRAM 输入增加 288 B。
指定 RX 投影路径栈保留量从 608 B 到 736 B，选定 OPEN 路径仍为
2944 B。实板 Host 栈最高为 G305 3656 B、T301 3960 B，容量均 8192 B。
这些是指定路径和一次运行的证据。

第一次采集在打开设备前因未从 manifest 传递 v2 必需的源字段而退出。
修正后使用冻结固件验证真实采集准入，设备会话在离线测试中替换为夹具。
恢复时再次确认原写回身份及两板静止，把采集器修正和原计划哈希一起冻结。
沿用已写入的同一固件，只执行原定一轮，无重刷、附加对照、在线 AP1 或 RF。
该轮实际观察 115.064845 秒，G 源两段为 29.989845、29.989959 秒，
T 源两段为 30.029929、30.029915 秒。

| 方向 | 对端正式交付／源产生 | 实际消费 | 补零 | 退场后仍为 UNCONFIRMED 的安全退休 |
|---|---:|---:|---:|---:|
| G305 → T301 | 5619／6000（93.65%） | 5619 | 378 | 5709 |
| T301 → G305 | 4943／5979（82.67%） | 4943 | 1055 | 5149 |

两边内容、重复和 ISR 应用回调错误记录均为 0，16 条正式回调 CRC 样本
全部独立复算匹配。相同 OPEN、双端两段源及正式回调有日志，T301 收到真实
终止 ACK，G305 记录对端终止。两端退场 credit 均为 2，受查资源归零，CPU
已恢复运行，两端各一次预期启动，未观察到新增看门狗历史位。原整体 FAIL、
严格链路重启判据 FAIL 保留。首个事件图及身份一致，首八事件完整判据仍失败，
两端各 60 次图变化只保留首 8 条变化记录。源生成到消费的校准时延尚无证据。

T301 共考虑 33 次保留样本，32 次满足原保护并完成投影，1 次仍拒绝。
有界前缀保留其中 2 次，计数器 119、120 对应异常跨度 2826、2827 µs，
使用的旧副本龄 4127、4584 µs，均通过离线连续性核查。剩余 30 次仅有计数。
退场记录未逐帧关联这 32 次投影与正式回调。相较上一轮 T301 的 660 次
取钟拒绝，本轮为 1 次，直接观察到的保留收益限于 32 次成功投影。两轮
运行的总差异不能全部归因于该选项。T301 本地 TX 过期仍有 829 次。
两侧计数另有 Host 准入迟到 54／155、G 端派发迟到 1 和 native TX 至 RX
入队前 UNKNOWN 35／44。保留原质量、逐帧归因、安全恢复和 M0～M5 条件。

原始证据在 `artifacts/ws63-audio/rx-retention-t301-20261209/` 及
`artifacts/ws63-audio/control-rx-retention-t301-20261209/`。
`trial-comparison.json` SHA-256
`5dc2ce33a1d56e4d81af3ace7412401a2ff3709468a2b1c22ef4f3065320319c`。
1766 项主机 ASan／UBSan、1973 项本机工具测试、SDK 和链接审计分别通过。
恢复后的日志、首次准入失败、签名、全区读回、前任恢复包和原 FAIL 均保留。
52 项证据哈希全部匹配。独立对照报告逐字节重放一致。原验收器重放退出 1，
JSON 结构与原结果完全相同，序列化键顺序有差异。

```sh
d=artifacts/ws63-audio/rx-retention-t301-20261209
c=artifacts/ws63-audio/control-rx-retention-t301-20261209
python3 tools/ws63_audio/verify_evidence.py build artifacts/ws63-audio/build-rx-retention-t301-20261209/manifest.json
PYTHONPATH=tools/ws63_audio python3 "$d/review-one.py"
PYTHONPATH=tools/ws63_audio python3 "$d/compare-trials.py" | cmp - "$d/trial-comparison.json"
python3 "$c/analyze_control.py" "$c" --read-only
```
