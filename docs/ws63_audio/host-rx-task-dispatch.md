# 已准入公开 RX 的任务派发 v1

2026-11-06，接续 `105cfb4d9944811f04c3df1e5757ca30b6ec1193`。
goal/M0～M5及stereo5ms/1440B/4MHz/AUTO/≤30ms继续ACTIVE。
实验继续使用1440B/10ms mono、60ms缓存、100ms期限，保留320B/10ms和旧镜像。
本记录不是扩大无线能力、放宽交付门槛或重新计算时隙表。

## 证据与执行顺序

`channel-delivery-checkpoints.md` 的非观测候选已减少进入周期装配器后的部分等待，但
周期判定至正式应用入口仍分成两次工作：周期回调只复制到公开池，随后正常
`audio_ws63_host_poll → audio_session_backend_poll → audio_poll → rx_poll` 才正式派发。
保留的 RECEIVE_TIME 样本中，该段间隔约数百微秒至1.2ms；它不是所有帧的上界、
纯CPU或已证实某个callee的耗时。原完整帧Host late4和正式回调≥2ms587分别保留。
EventRead与切换观测反例见 `relay-event-boundary.md`，没有据其修改内核或任务优先级。

默认关闭 `--pcm-rx-task-dispatch`，SDK要求既有channel checkpoints和receive-budget链。
它不改 `audio_backend_receive()` 的复制/准入语义，新增独立后端入口
`audio_backend_poll_rx()`：

1. 原服务回调先按旧会话代次、长度、状态、安全和公开池所有权规则准入。
2. `session_rx_task_dispatch()` 只接受实际attach登记的Host任务，拒绝ISR/外任务直接派发。
   有活跃控制事务、未正式STREAMING时保留旧队列，等待正常完整poll。
3. 先走同一个 `audio_session_backend_poll()` 的稳态分支，复核parent/session/security及
   对端STOP。此处只有 `active=0 && STREAMING` 能进入，不推进配置/OPEN/START安装；
   对端STOP可接受异步core STOP，但不会在当前RX栈中派发其原生事务。
4. 再运行同一个core `rx_poll()`，保留每槽fresh clock、代次、状态、绝对播放机会、
   校准/本地期限检查，以及公开应用回调和缓冲借用契约。
5. 正常完整poll继续，负责控制/TX完成/提交、sink和播放时钟；没有用RX派发替代它。

新增入口不调用控制推进、TX、sink、播放调整、通知或分配。已有core poll/应用回调
正在运行时返回BUSY，槽仍归原池并由原RX阶段处理。ISR返回CONTEXT，不执行应用。
后端外任务/ISR入口仍可按旧规则复制，但新适配器不在该上下文立即派发；required-security
的原任务/安全入口仍独立核查。没有新增线程、PCM队列、credit或逐帧堆对象。

回调中允许非阻塞提交和异步STOP；它们只发布正常请求。poll重入继续拒绝。
当前RX副本占用至回调返回，再供正常sink使用；STOP后剩余RX由原流程取消。
借出的TX及credit只由真实退休/完成或quiescence证书回收，RX入口不碰它们。
慢回调后的下一槽重新读时钟，错过期限则按原规则过期，不挪后续播放时间。
回调已发生后若结束读钟无效，保留已交付事实并报错，不把该回调“撤销”或重试。

## 时间与证据契约

线上PCM、r1及其条件投影、A/R/FT/G/P、源相位、2ms cutoff、60ms缓存及播放轴不变。
`reference_us`仍只表示映射源生成时刻；本候选LOCAL/reference0，不能冒充r1或接收时刻。
更早派发不等于按时消费/校准端到端时延，完整帧越过原周期cutoff仍LOST，不救活旧帧。
应用逻辑移到原周期任务调用栈，会改变该段占用和TX之前的等待，必须核查TX截止、
source job及新的最大栈深度；不能只看正式RX计数。

`pcm_rx_task_dispatch_version=1`严格成对声明；版本0出现新行拒绝，不改旧判据。
quiet `RX_TASK_DISPATCH` 是core生命期统计：calls分为runs/busy/state/stale/context/errors；
delivered为同一RX阶段处理的副本子集，**不是独立的内容正确、无线或消费成功判据**。
它可能包含多个公开generation，first/last明确范围；打印的parent/generation用于当前报告
身份，不把累计计数伪装为单个新会话的全部收包。正式成功继续核对END、逐帧内容/序号
及RX_PUBLIC账，不能只凭此行通过。
max_us夹住新core入口，包括应用及抢占，不是纯CPU/未来WCET；没有逐帧打印。
ISR/外任务被适配器挡在入口之前时不进入这些core调用计数，不能据context0声称所有外部
调用均不存在。每次实际RX运行增加两个有界读钟，并复用正常会话检查，成本另测。

`audio_stats`与私有backend结构仅在本构建扩展，需所有组件源统一重编译；不与旧对象
混用，不改Controller/标准线上ABI。OFF保留原布局和路径。

## 模型、静态审计与构建

`host-rx-task-20261106-r5` 253/253、pool-r2 254/254，ASan+UBSan通过；
`rx-task-tools-20261106-r1.log` 179项通过。真实core/coordinator与既有完整模型覆盖：
早到START、follow/重配置、旧代次、序号/时钟边界、已准入立即派发、未发送TX与借用TX
不变、重入、ISR/外任务延后、慢回调、回调STOP及对端STOP、安全丢失、取消与回收。
服务/内核边界为模型，不是RF或安全硬件验收。
required-security queued-rx负例显式在已有core poll期间入队，随后丢失安全；它检验
“仍持有的副本不得派发”，没有将安全丢失之前已完成的回调改判为未发生。

保留失败：r1因复用旧测试的unsigned→int ISR shim在更严格告警下被拒绝，改为布尔返回；
r2新集成模型漏了一次正常异步STOP派发poll，断言失败保留，补齐真实两阶段事务后r3通过。
r4后将原完整session模型的ON编译加入正式CMake入口，r5/pool-r2为最终模型。
此host-only CMake目标在SDK快照之后添加；所有265个C/H及device component.cmake六份一致。
构建时含本任务未提交源码，最终receipt逐文件核对Git内容，不只依赖构建时HEAD。

两ON `build-rx-task-node1/node2-20261106-r1`，signed SHA256：

- node1 `18f64430dfd000e90aef87e242e65aa06d92577fa9d8c408b80d00a75a09525a`
- node2 `db1168b82d8dd6d9b5e00a3f8cd2af875da7afe176e75caddfe2971c5bf979e6`

实际ELF存在两个 `received` 符号；新审计按FUNC边界和helper调用，选择真正包含
`audio_backend_receive` 的服务桥接者，不拿endpoint同名函数或数据区凑证据。
实际准入支配helper，普通会话检查支配新core入口，后者调用同一个RX worker；
core入口无命名TX/control/sink/source/notify/alloc/print路径。
锁、时钟、应用回调仍有间接调用，完整CFG/ROM/应用耗时并未由这些选定调用边证明。

两OFF node1/node2 r1与aa8b4267对应已测固件逐字节相同，SHA256仍86690abb…10e12、
f24e8acb…01d80；四SDK清单完整性通过、四个旧PHY重放不变。精确结果见
`rx-task-software-proof-20261106-r1.json`，不把OFF资格当ON硬件通过。

`stack-rx-task-node1/node2-20261106-r1`：组件SRAM输入152601/RW152573B，
比检查点版增加400B；按对象为audio_control+80、ws63_platform+80、endpoint+240。
含计数/已有stats快照/私有owner布局变化，不是新PCM池；不含厂商、padding、动态堆、
任务栈或Controller EM。代码/RO201702/201824B另账。
OPEN选定2720B不变。独立前沿：session gate96B，RX派发128B；二者顺序执行不能相加。
局部frame：gate16、backend poll80、core RX入口48、RX worker64B。
外层同名回调、应用间接调用、ROM/IRQ/context及完整峰值仍未知，实际8KiB/≤7KiB门槛待测。

## 重现与接续

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_budget_evidence test_pcm_profile test_wake_budget_evidence test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK_DIRECTORY
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

完整构建参数在driver-command.json：复用检查点版并仅追加 `--pcm-rx-task-dispatch`，
没有schedule observer。普通构建/模型/分析不操作设备；serial_flash与control_campaign
才会烧录授权应用区、复位和运行。源码、原始模型/构建/工具失败、ELF/map/固件及哈希
冻结在 `rx-task-evidence-20261106-r1`，receipt关联本地源码提交。
软件提交时未烧录本候选，设备仍G305/T301切换观测版，正常静止。

随后用正常双向源、两种物理G/T映射检验真实正式回调/内容、协议偏差、按时消费、
TX接受/装载/退休/credit、Host水位及STOP账。继续原FAIL、完整帧Host late和底层RX错误
分别归因，不以派发变早替代可靠性。有限max不能签业务SERVICE/clock证明或开启AUTO；
可靠Host预算、正常参数更新/回退、多SDU、异常恢复、安全负例、完整SLE及1h/24h仍未完成。

## 07bf8b01后补查：待发同步通知优先

07bf8b01尚未烧录。在扩展审查中发现原模型漏了两个有实质影响的顺序边界：
loss和restore都在完整poll之前到达，或loss已经报告但restore通知仍待处理。
`audio_backend_radio()`会立即清理旧接收/更新lost/rebuffer标志，但应用同步通知由正常
`radio_poll()`稍后发送。因此radio_lost已为0不代表所有状态通知都已交付；旧快速入口
可能先调用新PCM接收回调，绕过应用在LOST事件里请求STOP的机会。

`host-rx-task-sync-red-20261106-r1`保留对旧入口的新反例：只有core RX任务测试的新增
断言失败，整体exit8，其他原检查保留。此为模型证明的覆盖缺口，不是硬件故障记录。
修正后，sync_notice_loss/restore任一待发时返回BUSY并记入state延期，不派发、不丢弃
已有槽、不在新入口发送状态事件；正常完整poll仍先处理控制/同步通知，再决定RX。
应用在LOST中接受STOP会阻止该批后续PCM；单独restore也先通知应用再走原RX阶段。

修正不改API/schema v1字段含义、radio参数、r1/2ms、buffer、credit或sink时间轴；
state是延期计数，不能当无线丢包。失步与恢复的物理硬件验证仍未执行，未据两个模型
宣布重同步通过。原r1镜像和软件验证保留，新候选需使用后续r2构建和独立哈希/源码receipt。

修正后的 `host-rx-task-sync-20261106-r1` 253/253、sync-pool-r1 254/254 ASan+UBSan通过；
工具179项通过。两ON r2、两OFF r2完成构建及最终链接检查；四SDK/两模型的265个C/H、
host CMake和device component.cmake一致，四个旧PHY重放不变。OFF逐字节仍等于aa8对照。
精确结果在 `rx-task-sync-software-proof-20261106-r1.json`。

新ON r2 signed SHA256：

- node1 `a4a414eebbdb56f2760d31b0963dd71cacc0328cd5dfd29157aad4604dbc655c`
- node2 `e78d71d31710518697279613298d708ad9e46a57cbfba3c8d5fa79ea566a0177`

两份stack-rx-task-node1/node2-r2：SRAM仍152601/RW152573B、OPEN2720，顺序gate96/RX128
前沿不变；code/RO201712/201834B，非全栈或全机RAM预算。软件源、RED、绿测、构建、
哈希与重现命令冻结在 `rx-task-sync-evidence-20261106-r1`，receipt关联修正提交。
新r2候选仍未烧录；旧r1也从未进行硬件PCM测试，不借用模型或旧切换观测结果为其验收。

## 1fa5bd63 r2 两板硬件结果：保留为隔离候选

上述“未烧录”为软件提交时的历史状态。此后仅烧录修正后的r2，源码
`1fa5bd6392d8ff381d7bdd503cf74254a7481038`；先G305/T301，再G301/T305。
四次烧录核对上述完整signed哈希；07bf的r1从未用于硬件PCM验收。
仍为加密4MHz、1440B/10ms mono、60ms缓存/100ms期限、原2ms cutoff；没有schedule
observer，没有修改A/R/FT/G/P、源/播放轴、无线槽或credit。

原始目录均在 `artifacts/ws63-audio/`：

- `control-rx-task-g305-20261106-r1`，观察100.022896s。
- `control-rx-task-g301-20261106-r1`，观察100.060795s。
- 四个 `flash-rx-task-{g305,g301}-{23121301,23121305}-20261106-r1`。
- 两个 `build-rx-task-{node1,node2}-20261106-r2`。

下表按接收板列出；源跨度为该板首次至末次实际生成完成，不能把观察窗口当持续PCM。
各微秒最大值均为有限观测，包含抢占，不是物理误差界或未来WCET。

| 接收角色/板号 | 本板源实际跨度us | 正式有效RX | 数字消费 | 原生RX错误描述符 | 完整SDU Host late | 补零 | 正式回调≥本地目标+2ms | source job>旧3ms / max us |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G305 | 59989948 | 5954 | 5949 | 43 | 3 | 46 | 80 | 395 / 5863 |
| T301 | 60030208 | 5942 | 5938 | 58 | 0 | 58 | 27 | 0 / 2849 |
| G301 | 59990114 | 5935 | 5930 | 52 | 12 | 64 | 80 | 433 / 6024 |
| T305 | 60019193 | 5965 | 5961 | 20 | 15 | 35 | 238 | 0 / 2819 |

正式有效23796帧、消费23778帧；差18为STOP后的cancel_after（5/4/5/4），
expire_before/after均0。消费终点是数字内容校验，不是扬声器输出。
内容、重复、乱序、公开/原生队列溢出及ISR应用回调错误均0。全会话正式有效RX除以
对端实际native提交数分别99.1672%、99.0333%、98.8672%、99.4167%；包含建链/STOP尾部，
不是稳态按期限有效交付率，不能证明99.9%验收已过。
173个原生错误描述符、30个完整Host late SDU、203次补零及425次正式回调超目标
属于不同层次，不能简单相加，亦不能把描述符错误全部命名为空口CRC错误。

原周期判定相对本地目标min/max分别0/2105、232/1826、3/2070、6/2236us；正式应用
入口分别327/2887、500/2126、407/2257、370/2301us。两套直方图保留，不能将周期
判定按时等同正式应用入口按时。完整但迟判定的帧仍按旧策略输出LOST，没有移动目标。

RX_TASK四组calls=runs=delivered分别5954/5942/5935/5965，与独立END/RX_PUBLIC一致；
busy/state/stale/context/errors均0，core入口max1271/1105/1255/1743us。这里只证明新入口
确实执行，不证明救回了本可丢失的帧。state0说明本轮未触发pending sync notice延期，
LOSS/RESTORE先于PCM的新增守卫仅有前述RED/绿模型覆盖，不算硬件失步恢复通过。

24007次native提交/装载/退休/Host收集对账，结果仍UNCONFIRMED，不改成空口成功。
正常STOP/RELEASE、对端TERM ACK、各池/RX副本归零，credit回到2；不覆盖断链、超时、
远端复位、1000次循环或异常保留资源。Host阶段记录覆盖phase0～6及8，四组均
peak3400/8192、overflow0，包含流运行期有界延迟输出；不是安全/异常/ROM/IRQ完整界。
组件静态152601B与共享Host栈分账，未新增PCM池。

对照aa8两映射：正式RX23814→23796、消费23796→23778、完整Host late4→30、
正式回调超目标587→425、source job超旧3ms从367→828；原生错误182→173、补零185→203。
这是不同轮有限观测，未做交替重复和置信估计，不能因425减少便宣称整体改善。
应用工作前移改变源任务路径：G305/G301各395/433次job超过旧预算，最长6024us。
该指标夹住源计划due至所属Host返回，包括其他工作，不等于实际生成错过空口机会。
本轮TX全获接受并退休，但旧3ms预算仍无效，不能给业务planner提供可靠上界。
候选继续默认OFF且不晋升；原两轮控制验收FAIL/exit1原样保留。
该控制工具对本候选LE24格式的旧聚合检查标记analysis_supported=false，不能把此退出码
全部归因为无线/Host迟到；采用独立显式格式的回调/CRC/资源观察，同时保留未达预算事实。

`rx-task-host-frontier-20261106-r1.json`保留11个失败样本（非全部30个）：10个在本次
Host入场时尚早于目标约0.55～1.07ms，后续路径跨过cutoff；1个入场已晚1.793ms。
普通work仍依次为held-RX checkpoint、native完整poll、第二checkpoint、TX completion、
periodic poll。不能把当前工作段总长归因某个未测callee，亦未证明样本与某个source job
为同一SDU。native RX队列high1，不据此先扩大队列或将批量槽数判为根因。
接续按事务/SDU身份核查Host工作前沿及截止期仲裁，再实施有证据的调度调整；
原生错误、协议迟派发和消费期限继续分别处理。

接收侧软件完整至消费判定区间约57.612～62.019ms，至消费回调返回约57.878～62.307ms；
不是跨端生成至播放。clock仍LOCAL/reference0/physical_bound_verified0，Controller副本
可用不证明offset-only投影精确。本轮无逻辑分析仪测量，没有≤100ms或批准≤30ms物理
时延验收，也不签发SERVICE/clock预算或开启AUTO。

独立分析为 `rx-task-hardware-summary-20261106-r1.json`、
`rx-task-hardware-crosschecks-20261106-r1.json`、`rx-task-host-frontier-20261106-r1.json`、
`rx-task-session-accounting-20261106-r1.json`，及每轮phy、business-review、kernel-context、
runtime-budget、runtime-time、receive-budget、periodic-causes、delivery-distribution输出。
原始记录、分析命令、固件及模型父证据冻结在
`rx-task-hardware-evidence-20261106-r1/index.json`，本地提交receipt逐文件核对。
当前G301=node1/T305=node2安装r2，正常静止。M0～M5/stereo5ms/30ms/AUTO继续ACTIVE；
可靠预算、正常更新/回退、多SDU、异常恢复、安全负例、完整SLE及1h/24h仍未完成。
