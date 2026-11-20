最新实板接续：b6571a50 post-TX取证见post-phase-budget.md末节。固定4轮中前2轮正式
BODY双代PCM完成、1924正式=消费，第3轮prehost父连接失败、未OPEN/PCM，第4轮未执行。
原质量FAIL保留；16个post-TX样本区分已记录IRQ/任务等待与未归类墙钟，不当CPU/E2E。
失败退休后13资源0/CPU恢复，当前D r2 G305/T301已退休失败，无活动实验；未恢复旧A。
先查父连接失败与安全重试，再推进正常协议更新及planner，不重试抹除本轮FAIL。
地址/封装/时限/缓存/credit不改，4112输入SHA与精确边界见上述实板节，goal ACTIVE。

# 2026-11-19 source提交与整个Host回调预算的真实范围

2026-11-19 两代source预算范围核对及64前缀复核，goal ACTIVE（只读，无新硬件）
接3f879b40发现legacy source/post/flush observer按单代累计对账：JOB只属末代，SOURCE_TIMING/
END却累计两代，故16端source_flush旧视图False。原结果及原质量FAIL全保留，不改验收器
判据；新增host_failure_evidence --source-prefix-budget独立语义2，按真实两代STOP/source/
CYCLE累计差分和同parent/sourcegen/ticket/post关联。无新增设备记录/队列/源开销或时限变化。
最近八轮16份原始选定UART共64同owner前缀完整，CLI与库视图一致；1485工具测试通过，
未新构建SDK/烧录/复位。新测试上游lifecycle/native为模型，真实UART集成另列。两次
测试夹具前置scope/选择遗漏失败保留。源码C及两板状态仍3f所记A G301/T305正常静止。
G32样本原生发布中位1.731ms/最大3.034ms，仅1例超3ms；整个Host返回中位6.0645ms/
最大7.072ms，24例超，23例发布≤3ms但Host返回>3ms。T对应发布2例/Host返回22例超。
G一次BODY RX服务返回至Host返回中位2.9615ms、18例>2ms；T4例>2ms。这是同钟墙钟
前缀，不是纯CPU、无其它RX服务或相同对端SDU的证明，不能把后续SSAP/auth等都算源复制。
整轮SOURCE_JOB due→Host-return的旧超标值继续有效；不能将较短提交段替代共享Host
响应约束，也不能把有限max当上界。下一处理源提交后同一Host内控制尾部对及时RX的
影响，复用现有事件/任务所有者，保障控制继续推进及STOP/取消，不加检查点掩盖等待。
原7390有效/2137补零/381准入迟拒/1743派发晚/47native错、预算/完整周期join/RF/E2E/
安全恢复/SLE/高格式低时延/AUTO/长测/M0～M5仍未通过。详delivery-time-contract.md及
source-host-budget-20261119-r1（16原结果SHA保留，新独立视图不替换原FAIL）。

`SOURCE_JOB_SCOPE`由`ws63_native_work.c::source_host_leave()`更新，起点为计划
source due、终点为该次**整个Host callback返回采样**。source在前置priority路径运行时，
这个终点包含后续SSAP、LLCP、父安全轮询、channel、public及控制尾部；不是PCM生成结束、
公开API接受、原生发布或RX首次可服务的同义词。过去报告的whole-Host超标计数和max不变，
但不能据它直接断言3ms全部消耗在生成/复制或原生提交。`audio_iob_source_phase_measure`
又同时用source_work限制collection结束及source_end+handoff前的下一RX可服务条件；
因此必须分别核查提交关键段和共享Host响应，不能用任一较小数字掩盖另一约束失败。

本阶段先读已有证据，未改变协议目标或运行策略。发现旧source观察器的另一个独立范围
问题：末代JOB300与累计SOURCE_TIMING/END600相比较，导致source/flush完整性检查失败。
保留`source_job_observation`、`post_phase_observation`、`source_flush_observation`默认行为、
历史frozen observer、原始control-result及16端旧`source_flush=False`；新独立工具只给
显式retained BODY scope增加`source_prefix_review`语义2，不接管整体质量判据。

## 同一份数据的关联与分区

- 先按既有body lifecycle验证真实两代STOP、窗口、source计数、公开代次及退休收据；
  最后source范围来自`CYCLE_TIME/CYCLE_SOURCE`，公开提交/拒绝使用既有CYCLE累计差值。
  `SOURCE_TIMING`仍与所有代次总生成数/END累计对账，JOB只与末代生成数对账，不伪造END。
- 只分析末代前4次source尝试；按parent/source generation/ticket/post/index和完整
  时钟顺序关联原始SOURCE_JOB/POST/FLUSH。首次生成点及绝对index周期轴须与CYCLE_SOURCE
  一致，不能用数字较小或相邻记录代替代次归属。
- 原生接受复用已验证的`tx_accept_prefix_observation`。**按ticket关联而非zip**；
  首4次source尝试与首4次native接受可能不相同。缺少匹配就保留unmatched并使完整
  前缀观察失败，不能凭本地API接受补造原生发布。
- 从原始时刻分区：due→生成→公开提交返回→flush→session refresh→完整SDU收到
  before/after→原生发布→caller返回marker→TX阶段返回→BODY RX服务返回→flush返回
  →Host返回。所有相邻非负区间之和必须等于保留的whole-Host job时长；父/源代次及
  slot/index/post/ticket、时钟、phase输入、最大值或计数不一致均拒绝。
- 原生published采样是队列/描述符发布，caller finished是提交调用之后的任务marker；
  二者都不是空口确认。一次BODY RX服务返回也不证明同一个对端SDU已被处理，更不是
  之后没有其它RX服务的证明。所有值包含IRQ、抢占及观察，不是纯CPU/callee或WCET。

## 最近八轮原始数据的独立结果

输入是`rx-checked-copy-hardware-20261119-r1`对应8轮、两角色A/B，各端末代4条，
共16端/64前缀；不是全32源段的逐帧时间分布。无新设备实验，不把观察修复算性能改善。

| 末代前缀量 | G（32条） | T（32条） |
|---|---:|---:|
| due→原生发布，中位/最大µs | 1731 / 3034 | 2644 / 3159 |
| due→原生caller返回，中位/最大µs | 2534.5 / 3076 | 2687.5 / 3936 |
| due→BODY RX服务返回，中位/最大µs | 2943 / 5616 | 2876.5 / 5682 |
| due→整个Host返回，中位/最大µs | 6064.5 / 7072 | 3086 / 6720 |
| 原生发布>3000µs | 1 | 2 |
| 整个Host返回>3000µs | 24 | 22 |
| 发布≤3000但整个Host返回>3000 | 23 | 20 |
| 一次BODY RX服务返回→Host返回>2000µs | 18 | 4 |

实例：原第1轮A G301末代ticket301、post812、due6438084，原生发布6439836（+1752µs），
BODY RX服务返回6440524（+2440µs），Host返回6443521（+5437µs）。按全部相邻marker
对账，不能将5437µs全当复制，也不能以1752µs称共享Host的后续周期交付已可及时运行。
同端ticket304原生发布+2782µs，而BODY RX服务直到+5407µs，说明仅优化提交段仍不足；
下一需用已存在的R1/同post历史检查源提交之后的具体执行尾部及及时任务服务机会。
这些是本地同钟证据，不能与未校准对端时钟相减或视为物理r1/E2E上界。

1485工具测试通过（包含4组新范围/身份/时钟/边界测试），新测试的上游生命周期与native
接受checker是模型，实际16 UART调用链重放单独保存；CLI输出与直接库调用完全相同。
初始测试先遗漏accepted-prefix选择，随后遗漏flush scope字符串，原失败及夹具保存，
仅纠正夹具前置条件；未改设备、原始日志或放宽时序/质量要求。没有新增SDK构建或硬件
验收。源码C/固件沿用5f3b4924和c7a07086，不因Python观察器变更冒充新固件身份。

只读复现（输入必须是已由campaign_boot_epoch选出的单boot，工具不烧录/复位/访问设备）：

```sh
python3 tools/ws63_audio/host_failure_evidence.py \
  artifacts/ws63-audio/source-host-budget-20261119-r1/round-01-23121301.selected.uart.bin \
  --build artifacts/ws63-audio/build-host-history-body-node1-20261119-r1 \
  --parent 1 --source-prefix-budget
python3 artifacts/ws63-audio/source-host-budget-20261119-r1/summarize.py
```

本轮371输入文件SHA索引为 `71e71435c2a9a82611e8ef9ac219b24f7f52f879b5f90149e1c91d7451616985`，
input-sha256.json与冻结tools副本可独立复核；没有新设备或SDK实验。

原始输入及选择证明、16原result SHA、64前缀视图、初始失败、测试/CLI日志和汇总放
`artifacts/ws63-audio/source-host-budget-20261119-r1/`；正式解析器、测试及说明纳入Git。
原8轮全部FAIL、7390正式=消费/2137补零及381准入迟拒/1743派发晚/47native错误不变。
下一候选应针对**已有源提交/flush边界之后的Host控制尾部**保障任务服务，复用既有
事件/任务所有权并保证控制不饿死；不能删除父连接、安全、容量检查，不能仅提前结束
观测而丢弃应做的控制，也不能仅移动本地r1、增加缓存/credit或放宽2ms。需要真实两板
验证其控制进度、源/正式RX/数字sink、STOP/START/RELEASE和资源，未验证前不算修复。
完整周期时间join、按时交付、RF唯一封装/第三方、校准E2E、逐补零归因、安全恢复/SLE、
高格式低时延/AUTO及M0～M5保持未完成。

# 2026-11-19 5f3b4924：已有Host历史已用于四轮实际BODY，明确3ms模型超标

Goal ACTIVE，M0～M5与高格式低时延/AUTO等完整要求不变。承接软件小里程碑后直接实板，
固定G301/G305/G305/G301四轮全部执行，每端同通道两代名义3s，16段实际首末生成跨度
2.989436..3.030245s，40s仅为观察。6次应用烧录，第三轮同映射复用匹配且静止的镜像。
媒体代码/协议/wire/BODY、P₀/F/D、MIC/EM/align4、r1/2ms/60ms/credit/无线/源优先级均
保持。只启用原有marker/history，存在观测开销；无新媒体检查点、task/队列或放宽判据。

|轮次|G/T板号|正式回调＝数字消费 G/T|补零 G/T|原总结果|
|---|---|---|---|---|
|1|301/305|314 / 593|280 / 7|FAIL|
|2|305/301|292 / 583|298 / 17|FAIL|
|3|305/301|409 / 587|187 / 13|FAIL|
|4|301/305|245 / 595|344 / 5|FAIL|

4824产生、4816公开接受、8拒绝；3618正式有效回调=3618实际数字消费/1157760B，
1151次补零。64个有界正式callback CRC独立匹配，内容/重复/ISR应用错误未观察到。
305次实际完整完成迟拒、835次Host派发晚和25个native错误分列，未逐次配给补零或
归为空口丢失。四份原FAIL及原periodic_chain跨代关联缺口完整保留，冻结observer重放
逐项相同；新增明确归属的Host历史视图并不使原质量检查通过。未做同源码off/on性能
因果对照，不能把与前批的差异归因于观测，也不能宣称优化。

## 精确身份已足够区分等待拓扑

28个冻结失败前缀均有完整的本post首32点（没有截断），由现有两代CYCLE_TIME/SOURCE/
STOP资源收据确认parent、stream、epoch、ordinal、标准group与post，默认末代旧解析
保留在独立legacy视图。G16个（7准入、9派发）全部为CROSSED_TARGET_IN_HOST：Host在
条件target前进入，同一个callback里跨越target；9个派发样本具备精确generation/token/
due一致的timer callback，发生时该Host已运行。T12个均派发晚：8个Host内跨target、
3个进入时已过target、1个进入时已过cutoff，12个精确timer匹配、8个发生于已运行Host。
以上不是28次补零的逐帧结案，也不是全部1140次时序失败的覆盖。

G16个各自target→cutoff区间内，可见source-flush marker跨度合计8747us、SSAP4033us、
LLCP1416us、parent-auth5492us；其余区间见phase-review.json。这里按每个失败自己的
窗口分别相交，不能当全流时间总和或CPU分配；不同样本可有重叠。source-flush marker
还覆盖flush后的绝对重算和调用者尾部，不等于`audio_ws63_host_flush_submissions()`的
纯函数耗时。G示例source-flush为3.3..3.8ms；T的长跨度分散于source、SSAP、LLCP等，
都可能包含IRQ/抢占。没有因此删安全复核、重跑旧检查点变体或指认某个IRQ为根因。

`armed_us`准确含义是`ws63_native_deadline_at`内、调用旧timer_stop/start之前取得的
TCXO样本；不是硬件实际armed完成。`fire_us`是expired验证token并更新元数据后的读钟，
不是硬件到期边沿。上一节“arm晚354us”应理解为请求路径标记已晚于目标354us，不能
精确分出stop/start耗时。9个G匹配样本均在目标后才记录请求marker，旧timer/Host拓扑
因此值得继续核查，但不能将latest fire或其后快照回填成该SDU的IRQ入场时刻。

## 当前业务预算被实测否定，不能继续当作能力依据

最后一代SOURCE_JOB_SCOPE：G共1200已完成源任务、1180次超过3000us声明，最大7607us；
T1210任务、744次超过3000us，最大6900us。定义为计划源due→实际拥有者Host返回，包含
排队/IRQ/抢占/函数尾部，不是PCM生成耗时，也不是两代全流的WCET。
`ws63_service_timing::plan_source_phase`仍把声明的source_work_us=3000、handoff500及
条件RX earliest交给原source phase模型。例如G301选择phase875us、receive_slack110us，
模型valid并不证明执行满足；这批实际工作已大量超声明。不得把7607等有限max反向签为
可靠H上界，也不能只改一个source_work常数或移动r1消除计数。后续执行路径/业务planner
必须区分声明、观测超标和已证明的响应界，预算不足给出具体原因并经正常协商/安装。
本次没有实际0x25/26更新/AUTO成功，不能把静态选择/观测视图计入这些交付。

下一步以该预算冲突审查source/flush前后的重复遍历、必要操作和共享Host响应，保持
实时父/安全/资源复核，优先用现有阶段/源/IRQ证据选择最小可验证优化。旧auth-budget
仅有有限内部记录（queues约45..56us等），不足以因本次auth marker较长便删除安全检查。
SDK的gSysClock/TCXO设置也不能当CPU主频，当前没有据此改时钟/倍频。不要再把这个
问题变成扩展诊断框架或重试既有检查点的长期前置；要将修复及正常参数更新接回业务链。

## 正式链路与资源仍按原契约验收

59个已正式交付STOP尾帧全部按原绝对轴DRAIN消费，取消/过期0；STOP保留通道、再次
START复用和最终RELEASE均观察到。4815 native提交=装载=安全退休=Host取回，credit2，
UNCONFIRMED保留。公开接受4816与native4815差1仍缺逐ticket解释。8端首8/live map/
timeline/readback观察通过；8份退休13字段0/CPU恢复，另2份开局quiet。无强制清零。
Host144阶段样本最大4180/8192、overflow0，仍不是全安全/异常峰值界。

8端首native TX/RX共16条BODY独立拆码N320/BODY323；F=B+4/D=F+3、TXPD327/原地址恢复
保护不改，未向P₀−2盲写或做RX skip2。G/T首包和内容验证不能证明空口唯一封装/第三方。
37次更早timer替换/16前缀/21omitted、238晚绑/305完成迟拒及撤销分别保留，不是挽回帧。
E310仍接309，LA/GPIO/ES8311未动，无物理r1误差界/跨端E2E或真实模拟音频验收。

软件源码5f3b49242a1f5da13ea86ae906366c20ab7dc09c。node1签名SHA256
`8a9c2e505958a4e9b515ffa3e4cab066a4ff072c04967f517988954122687171`，node2
`682d54354e8e55459fd676aee867c8a7f4b71a6d0d5a91ffb0e2178727730036`。
精确build argv/ELF/map/源码冻结在host-history-body-software-20261119-r1及
build-host-history-body-node{1,2}-20261119-r1；21 C/1474工具/两SDK是软件验证，非质量通过。
原始UART/冻结解析器/原JSON在control-host-history-body-0*-p-g*-20261119-r1，固定次序/
烧录/quiet回执在readiness-host-history-body-20261119-r1。

独立只读复现（均不访问设备）：
`python3 artifacts/ws63-audio/host-history-body-hardware-20261119-r1/seal.py`；
`python3 artifacts/ws63-audio/host-history-body-hardware-20261119-r1/phase_review.py`及
`layout_review.py`。复用Git内原r1_failure/host_history、host_failure的窗口分区函数，
原始分析与输入SHA在同目录，范围与未知项有结构化字段。本批输入索引2418文件，
SHA256为`9c77d1e9d44288c9c1ad62ff1951aff47e14a4b9596c3b695687781ee0909f09`。当前质量、完整周期join、
安全/恢复、普通SLE、低时延高格式/AUTO、长测和M0～M5均未完成。

---

# 2026-11-19：复用现有Host历史定位G派发窗口（软件冻结，实板待执行）

Goal ACTIVE，接d627b0d2四轮失败，不新建计划。前一轮是有效进展：完成c9d0f139及四轮
实板，明确39次更早期限替换但质量仍FAIL。当前无活动实验，原.gitignore及20个iso_probe
未跟踪文件保留。旧控制检查点v1/v2已实测未证明整体改善，本次不重做或新增检查点。

## 已复核的具体窗口

`control-post-flush-rearm-02-p-g305-20261119-r1/23121305.uart.bin`，第一代epoch1、
group18的kind2记录：条件due3332939us/cutoff3334939us，实际决策3335089us。
该代timer token21的armed3333293us、fire3333373us，generation/token/due匹配；
Host post197早在3329411us进入，捕获3335285us，说明触发时这个Host callback已在运行。
相对目标：arm晚354us，fire晚434us，决策晚2150us；Host进入→决策5678us，
fire→决策1716us。后者是同一已运行callback的墙钟跨度，不能当作fire→Host调度延迟，
更不能归纯CPU或某IRQ。快照在失败后196us，不能回填到失败/原生RX时间。

现有`r1_failure_observation(owner_revision=2,expected_cycles=2)`已用两代真实CYCLE_TIME/
SOURCE/资源收据校验前一批全部8份日志通过；默认末代解析不能替代该身份核查。结果只读
保存于`host-history-body-software-20261119-r1/prior-retained-owner-review.json`。原四个
control-result和原FAIL未改；这不是修订质量门槛或宣称完整periodic_chain已通过。

## 选择已有观测，不改媒体行为

给当前保留BODY构建显式启用现有`--pcm-host-stages --pcm-host-history`，沿用同一Host
owner、每post首32点、现有首4失败快照和退休输出。原代码已有ENTRY(1)，随后ROOT_RX(5)、
SOURCE/FLUSH、SSAP/LLCP、CHANNEL等边界；没有创建新marker站点、媒体队列、task或
callback。history复用各marker已读取的时刻，拷贝历史本身不新读时钟；启用marker本身
仍有观测开销。墙钟区间含IRQ/抢占/调用者尾部，不能当单个函数CPU时间或因果证明。

新增成对`pcm_body_host_history_version=1`只允许明确的保留BODY/task/source/R1/post-phase
组合，且原host_stage/history版本同时为1。历史BODY版本0不回填。使用现有retained
owner解析关联第一/第二代窗口，原R1/Host-history解析器默认语义未变。新BODY observer
增加独立视图，保留原单代periodic_chain/准入等历史失败；记录缺失或截断仍明确显示，
不因新视图可解释就宣布原失败通过。完整观测要求同parent/stream/epoch/ordinal/post
及单调point，不能按最近timestamp或相邻脉冲关联。此处不改变wire、标准BODY、P₀/F/D、
MIC/对齐/EM保护、r1/2ms/60ms/credit/时隙、绝对源/播放轴或STOP策略。

21项相关实际C模型（含同post32点/截断/代次/原时钟读取/两种编译profile）及1474项工具
测试通过；两节点SDK及实际FUNC审核通过。SRAM输入135640B，较c9d0f139增加3352B
有界观测对象，不是完整RAM预算；OPEN所选入口分配和2912B不变。栈、镜像和精确命令见
`artifacts/ws63-audio/host-history-body-software-20261119-r1/`。这些不是硬件根因或质量结果。

配置`tools/ws63_audio/configs/pcm-body-host-history.json`固定G301/G305/G305/G301四轮，
每端同通道两代名义3s、40s只观察。源码冻结/提交、正常资源quiet后直接实板；保留全部
失败，无补跑到通过。若选择的历史缺证据/截断或正常生命周期/退休失败则停止，不强制
清零。观测目的在于决定下一最小优化，不能把这条分析扩成长期前置阻塞。
原高格式低时延/AUTO/安全恢复/普通SLE/长期验收/唯一RF封装/第三方及M0～M5未完成。

---

# 2026-11-19 c9d0f139：flush后绝对重算已完成固定四轮实板，质量仍FAIL

Goal ACTIVE。源码c9d0f139ce46a69f3a69d0de1d8ebd46e22953a0（包含599ad2de晚重复门控），
两SDK签名镜像与前节candidate-freeze一致。G301/G305/G305/G301四轮全部执行，没有补跑；
每端同通道两代名义3s，16段实际首末生成跨度2.989347..3.030168s，40s只是观察。
6次应用烧录，第三轮复用匹配且已静止的镜像。baseline缓存/r1/2ms/credit/无线/PCM/BODY/
EM布局保持。它是最新候选有限功能回归，含两项软件修复，不是单变量AB因果或长测。

|轮次|G/T板号|正式回调＝数字消费 G/T|补零 G/T|原总结果|
|---|---|---|---|---|
|1|301/305|344 / 596|248 / 4|FAIL|
|2|305/301|344 / 592|248 / 8|FAIL|
|3|305/301|340 / 592|248 / 8|FAIL|
|4|301/305|298 / 598|291 / 2|FAIL|

累计4819产生、4814公开接受、5拒绝；3704正式有效回调=3704实际数字消费，1185280B
有效PCM；1057次补零。内容错误/重复交付/ISR应用回调未观察到，64个有界正式callback
CRC独立匹配；不是全流原始PCM捕获。正常STOP保留数据路径、再次START复用和最终
RELEASE均观察到，57个已正式交付尾帧全部DRAIN消费、取消/过期0；不是异常恢复验收。

170次实际完整完成迟于本地target拒收、885次Host派发超过原2ms截止、21个native错误
分开保留。G接收1326/补零1035，T接收2378/补零22；Host派发G872/T13，准入迟拒均G。
该角色相关现象跨板重复，不足以归因特定IRQ、RF或硬件。不得把170+885或21强行逐次
配给1057次补零，逐帧UNKNOWN与旧补零关联缺口仍未闭合。比此前有限候选观察更差，
不得宣称性能改善、通过质量验收或据此发布支持能力；也不据不同批次建立单变量因果。
四份原control-result FAIL独立冻结重放完全一致，完整periodic_chain两代时间/样本关联
缺口继续保留，不仅靠新增计数更改判定。

## 期限重算确实上板，但只是选择证明

POST_FLUSH_REARM共11045检查/601门控/10444原timer请求接受/错误0；10444不是10444
次新arm，其中39次同代已armed期限被更早的绝对期限替代，other10405。4端G均有更早
替换，T为0；固定前4共16条，另23条明确omitted，快照错误/饱和0。每条保留真实stream
代次/前后token/due/source_next，不能把归档前缀的第一代当作末代，也不按相邻脉冲猜帧。
该证据确认新代码实际执行并选入更早期限；不是39次按时触发/挽回/正式交付，也没有
区分每次新min来自RX或sink。仍缺arm→精确fire token→Host服务→该SDU消费的完整关联。

prepared路径4759投影/294晚绑定/170实际完成迟拒及170撤销；294不是294帧挽回。
PERIODIC_DEVIATION仅最后RX epoch共2302决策/469达到cutoff，条件目标偏差73..2622us；
不代表两代全流、物理r1误差界或最坏保证。core全生命周期的软件完成→消费回调返回
59893..63944us，是本地软件起止点，不能当源生成→对端消费E2E或新版低时延通过。

## 实际标准BODY、发送起点与前置区

8端各首个native TX/RX的独立BODY解码均为N=320、周期完整单段、组内ordinal=0，
BODY323B。当前一SDU/组的ordinal0不是跨会话音频序号；真实native组/会话身份参与原
接收拆头/重组/交付，旁路样本只是审计。两端对应首BODY SHA/业务CRC匹配；正式PCM仍
由任务回调验证及绝对sink消费，未修改期望载荷/跳过2B/缩短业务。首样本不能证明全空口。

以下B/P₀/F/D均为EM字节偏移，不是CPU物理地址，也不是Hi3322描述符的四字节单位。
8份有界实际EM记录一致：B=29412/0x72e4，P₀=29414/0x72e6，F=29416/0x72e8，
D=29419/0x72eb；stride1532，F起可用1528，native323B，TXPD长度327B（含适用MIC4）。
TXPD字节偏移直接回读F，SED头与该PD一致，分配器原地址恢复检查通过。合法前缀采集
起于B、长F−B=4：B..F−1为`48 00 0a 00`，原生安装前后不变。所以本次P₀−2位置为
`48 00`，F−2位置为`0a 00`；二者不是同一地址。它不是2026-11-03旧故障同次发送，
不能回推当年48 00来源或把这四个TXPD输入范围之前的字节命名为有效同步帧头。

```text
B=0x72e4    [48 00][0a 00]      本批所编程TXPD输入范围前的合法4B前缀
P₀=0x72e6          ↑ 原始allocator地址，退休归还时恢复
F=0x72e8                    [00 0a 00][320B PCM][适用MIC]
                             B0 B1 SDU
D=0x72eb                              ↑ 业务起点
```

图中MIC表示独立容量/描述符预算，不声称本快照已读取其字节或识别实际生成阶段。

软件周期BODY责任仍在`ws63_service_sdu`/`audio_iob_frame`，原厂IOB构造器直接使用已
准备好的F；RX按标准BODY解析再进入原组/分片/周期交付。没有为利用P₀−2引入第二套
发送入口或链接态假头。ACB/IMB回退2B填头和Hi3322/Hi3372按H回退/计长/换算地址
继续作为契约参考，不把其私有字段或H=2/5含义移植到本机。实际硬件长度不等于完整
PHY长度；链接态身份/条件类型索引的silicon唯一生成与剥离、是否重复封装及第三方
仍未闭合。E310仍接309，未接音频板RF，不能用本次内容正确结案唯一空口封装。

## 资源、身份与证据

4810 native提交=装载=安全退休=Host取回，credit最终2；UNCONFIRMED保留，不改为空口
成功。公开接受4814与native4810差4尚未逐ticket解释。8端正常退休的原13字段0且CPU
恢复，另2份开局quiet；没有强制清零或跨未退休资源复位。8端首8/live map/timeline与
readback观察通过，不替代全流长期跟踪。144个Host栈阶段样本最大4228/8192，overflow0；
不当全路径峰值或安全/异常的界。LA/GPIO08/ES8311/309未操作。

原始轮次：`artifacts/ws63-audio/control-post-flush-rearm-0{1..4}-p-g{301,305}-20261119-r1/`
（精确对应见readiness-post-flush-rearm-20261119-r1/matrix-plan.json及round-*.json）。
软件/冻结/两个SDK命令：`post-flush-rearm-software-20261119-r1/`；两固件目录为
`build-post-flush-rearm-node{1,2}-20261119-r1/`。独立重放、首包/布局解释、哈希、统计位于
`post-flush-rearm-hardware-20261119-r1/{review,summary,boundary-review,layout-review}.json`。
只读复现：
`python3 artifacts/ws63-audio/post-flush-rearm-hardware-20261119-r1/seal.py`
及同目录`layout_review.py`；不会访问设备。原观察器及其SHA随各campaign冻结。本批最终输入索引2341文件，SHA256为
`66f020fe1109be470c809fb461222849d096f891b789b7aee94e2d9144283f72`。

下一节点继续G角色Host派发预算，先复用精确token/代次/组身份核查真实timer触发与
任务服务等待，不移动r1/2ms、不扩大缓存/credit，也不将正确重算称为质量修复。
其后仍推进安全/故障退休恢复、SLE/高格式低时延/AUTO/长期门槛。M0～M5保持未完成。

---

# 2026-11-19：source flush 后补查同一绝对期限（软件阶段，待本批实板）

Goal ACTIVE，接599ad2de晚重复target门控，包含该修复。活动进程核对无旧实验，原21项
无关工作树保留。先复现实际endpoint C：source poll已将下一源帧定时器设为origin+60ms，
随后模拟flush提供更早RX目标，旧路径仍保留源期限。原真实断言失败保存于
`artifacts/ws63-audio/post-flush-rearm-software-20261119-r1/before-fix-executable.log`。
`before-fix.log`是第一次误写CTest名称而没有执行测试的记录，不把它计为失败复现或通过。

实际源码窗口：`audio_control.c::pcm_priority_pass`/尾部endpoint先poll并arm，之后
`audio_ws63_host_flush_submissions`可经pre-TX ingress和BODY task service发布未来RX目标。
当priority_ran=1时，本轮跳过尾部source poll，未保证新增最早目标进入现有timer。
这是代码和可控实际C复现支持的缺陷；不是历史所有Host迟到或补零的因果结案。

修复仅对同时选中BODY_TASK_SERVICE与SOURCE_PRIORITY的构建生效：两个现有source/flush
出口在flush_end之后，且flush结果属于原接受集时，调用同一个
`audio_pcm_endpoint_rearm_after_flush(parent)`。函数验证owner/ISR/重入/parent/stream代次、
状态和绝对源算术，复用`arm_stream_deadline`合并源、完整RX、sink的绝对期限。
不再次生成或派发PCM，不改origin/next/协议target/cutoff、队列或任务优先级。STOPPING
复用原sink drain期限；READY/RELEASE/未对齐/故障不会取消或重占其他生命周期timer。
真实timer错误向控制层传播；快照失败仅污染观测账，不能改变协议结果或假造成功。

manifest新增成对整数`pcm_post_flush_rearm_version=1`，在上述构建由源码自动选择；历史
同名flags旧镜像仍为0，不回填。SOURCE_PRIORITY原version1计数契约不变，新语义独立记录。
原BODY_TASK_SERVICE_POLICY的timers=unchanged保留该旧功能标签，其含义不是新组合构建
没有重新选期；本版本明确增加一次已有timer的绝对重算，没有新增timer或相对延迟循环。

退休后POST_FLUSH_REARM保存调用/门控/接受/错误账；POST_FLUSH_TIMER保存同代已armed
期限被更早期限替代的次数及other/snapshot错误。最多4条POST_FLUSH_EARLIER包含本端
parent、真实stream代次、源next、前后timer token/绝对due和当时source_due。超过前缀
明确omitted；不声称保存全部替换或全部帧。它不是timer已触发、Host响应时间、物理r1、
正式交付或空口成功证明；新期限可能来自RX或sink，未按来源逐次标注时不得统称RX。
新观察器要求选择、所属代次、计数分区、真实更早关系及完整声明前缀，不放宽原质量检查。

软件：19项相关Clang ASan/UBSan/默认LSan C模型及1473工具测试通过（测试时序/Controller/
RX可用性/timer是明确夹具，真实endpoint/planner/控制helper/已有native BODY组合是实际C）。
真实SDK两角色均构建通过，实际FUNC调用证据确认priority及tail两条flush之后到同一个
绝对selector，以及receive/playout/原native timer入口。仅有调用点/局部顺序证明，不称全CFG
数据流证明。原型/工具测试初始失败原日志保留。SDK/ELF/源码冻结、栈与原始结果位于同目录。

SDK补充：两节点已分配SRAM输入段各132288B，较923d6fda增加400B元数据；不是整机RAM
预算。OPEN所选入口分配和2912B不变。新增priority绝对arm路径入口和608B、tail592B、
前/后快照分支192B分别记录，未知间接/ROM/上下文及其他被调函数不在局部和内，不能当
完整峰值；helper本身160B。栈工具18测试通过。精确ELF/镜像SHA及C/H冻结见
`candidate-freeze.json`，实际node1签名镜像SHA256为
`21c4e6762704bf70b51ffea621df7c909eb6717344128d23b5eecc38675c00f6`，node2为
`ab63d3445346725fea51c0157b6c353b80c0ae6ea153af6bd4309d9e5d9fe9a3`。

硬件冻结方案：`tools/ws63_audio/configs/pcm-post-flush-rearm.json`，G301/G305/G305/G301
固定4轮，每端同通道两代名义3s，40s只是观察。该批包含晚重复与重算两项修复，属于最新
正式链路有限功能回归，不与旧固件比较因果。若正常STOP保留/START复用/RELEASE或资源
静止失败则停止，不强制清零/复位凑下一轮。完成两SDK/静止/源码冻结后直接实板，不再
默认追加纯软件组合。所有旧FAIL、完整双代时间关联缺口及M0～M5门槛保持。

GLE布局保持P₀=B+2，F=B+4，D=F+3，软件周期BODY=[B0 B1 SDU]后跟320B PCM，native
323B，适用MIC4B独立计入TXPD327B；CRC/PHY不混入PCM。已完成的F=B固定对照不重复。
align4、MIC/块界、EM源重叠拒绝、原节点地址恢复、真实退休及credit保护全保留。
不向P₀−2盲写；软件BODY是唯一已实现的周期适配层，链接态身份/类型索引的silicon生成/
剥离仍须独立RF/本机证据，不能从两板内容正确宣布唯一线上封装或第三方互通。
E310仍接309，本批不碰RF/LA/ES8311。高格式低时延/AUTO/安全恢复/SLE/长测保持未完。

---

# 2026-11-19：待派发槽的重复／冲突target门控修复（软件阶段）

接b0d19ff7，goal ACTIVE。实际C复现：先接收并完整复制一个SDU，再在本地target恰好
到达时提交重复，旧prepared分支直接append而返回STALE；迟到冲突还能把原VALID槽改为
INVALID。原16模型只覆盖target前冲突，不能当作该时序已通过。保留新增边界测试的原FAIL：
artifacts/ws63-audio/ready-duplicate-software-20261119-r1/target-gate-before-fix.log。

修复在原push_ready的已持有槽分支，不创建新入口/池：先核对现存条件投影及协议tick/fine
与当前标准SDU身份一致，再读取实际同板单调时钟。observed>=held.delivery拒绝TIMEOUT，
保留原payload、状态、完整括号、target/cutoff及资源；读钟失败/倒退也不碰原槽。
仅在target之前调用同一append：相同重复STALE，冲突仍INVALID。已派发历史只返回STALE，
不为历史虚构投影；未投影旧API槽或不同协议target不能被新入口冒领。这里恢复的是本地
target准入契约，不宣称标准给出了统一2ms容差。

晚重复计入push_late/rejected_late尝试及原首4失败记录；ready_rejected/rollbacks仅保留
新复制失败含义。晚重复被拒绝不等于该SDU丢失：先前已持有的VALID仍可在原cutoff前交付；
cutoff达到则由原poll记HOST_LATE/LOST。不得把该尝试计数直接加入补零或无线丢包。
未移动r1/2ms、缓存、credit、无线、BODY/SDU身份、align4、MIC或原地址恢复契约。

新增实际C覆盖：相同/冲突×target前/恰好/之后/cutoff前/恰好/之后，原projection已跨target
的槽，时钟失败/倒退、目标身份改变、旧API未投影槽、STOP取消。断言未再次投影/复制，
原数据和时间不被覆盖；合法槽仍按原目标派发。新与默认两角色实际native FIFO→service→
BODY→正式回调及原timed路径共16个Clang ASan/UBSan/默认LSan模型通过。其时钟/Controller
边界仍为夹具，不是硬件重复注入或RF验收。SDK/后续实板须记录包含此修复的实际源码与镜像；
前一批923d6fda四轮结果不回填成此修复已上板。原A/B FAIL及全部M0～M5要求保持。

---

# 2026-11-19 923d6fda：完整BODY先就绪候选ABBA已执行，仍未达标

Goal ACTIVE。固定A301/B301/B305/A305四轮全部执行，每端同通道两代名义3s；16段实际
首末生成跨度2.989683..3.030290s，40s仅观察。A是7c74e9d1原镜像，B是923d6fda/r3，
参数相同且两者均有IRQ观测；首轮复用已独立读取静止的匹配A镜像，共6次应用烧录。
未补跑、延长试到通过或删除失败。此处报告有限对照，不宣称性能因果、最坏界或互通。

| 轮次 | 版本及G/T | 正式回调＝数字消费 G/T | 补零 G/T | 原结果 |
|---|---|---|---|---|
| 1 | A 301/305 | 475 / 599 | 118 / 1 | FAIL |
| 2 | B 301/305 | 523 / 534 | 73 / 66 | FAIL |
| 3 | B 305/301 | 520 / 591 | 75 / 9 | FAIL |
| 4 | A 305/301 | 468 / 596 | 123 / 4 | FAIL |

A：2409产生、2408公开接受、2138正式=消费、246补零；183旧路径准入迟拒、66派发晚、
3原生错误。B：2411产生、2406公开接受、2168正式=消费、223补零；60实际完成晚于目标
拒收、149派发晚、14原生错误。两臂准入发生在不同实现边界，不得把183−60算成挽回帧。
B多30正式/消费、少23补零，但产生/拒绝/原生错误与等待均不同，有限ABBA不证明质量改善。
B第2轮T305的66派发晚及对应66补零是本轮分项事实，仍缺逐次关联，不归为空口丢包。

累计4820产生、4814公开接受、6公开拒绝，4306正式=消费/有效业务1377920B，469补零。
243准入迟拒、215派发晚、17原生错误分别保留；不是469次补零的逐帧结案。
内容错误/重复交付/ISR应用回调未观察到；64有界正式callback CRC独立匹配，非全流原始PCM。
8端正式观察/两代正常生命周期/live map通过，原完整periodic_chain的双代时间/样本关联
缺口与质量失败继续保留，四份原JSON独立重放完全一致，不改旧检查或把counter当上层接收。

## 新边界的实际执行范围

B四端合计2377次prepared projection、111 late_bind、60 completion_late和60 rollback。
其中G301 late_bind41/G305为70，T两端0；实际完成迟拒分别25/35，投影/clock/其它错误未
观察到。111是“原槽已完成并有真实TCXO括号，随后处理跨过条件投影target”的分支计数，
不是111次按时协议交付或挽回的正式帧。没有逐late_bind保存时间和派发配对，不能逐帧结案。
实际代码/镜像调用及实际C测试证明其使用标准BODY/SDU身份、真实append后读钟，再fresh
投影，不取IRQ/queue时间；公开v2 completion字段参与原接收预算和绝对消费轴，不只做日志。
实际完成>=target仍拒绝；所有派发仍按原target+2000us判断，故B仍有149次派发晚。

PERIODIC_DEVIATION仅保留每端最后RX epoch：A1082个决策/46次cutoff，条件目标偏差
0..2296us；B1164/85，28..2692us。它不是两代全流，也不是物理r1误差界。原完整跨代
时间join缺证不能用该分布替代。核心全生命周期的本地软件完成→消费回调返回：A59936..
64356us、B59902..63920us；不同起点/队列范围，不是源生成→对端消费E2E，也不证明100ms
或新版30ms目标。未做未校准跨端相减，E310仍接309、GPIO/LA/ES8311均未动。

正常STOP保留数据路径、再次START复用同ISO/crypto身份、最终RELEASE均有实际证据；
72正式尾帧全部按原轴排空，尾帧取消/过期0。4812 native接受=装载=安全退休=Host取回，
credit恢复2。公开4814差2全部在A臂，仍未逐ticket闭合；B公开2406/native2406只是计数
对账，不是每个ticket结果或空口成功。TX退休保持UNCONFIRMED。八端首8/current map、
完整父timeline/reservation/readback通过；八份退休快照原13标量均0并恢复CPU，首轮前
另两份就绪快照同样通过。Host记录峰4084/8192、overflow0，不是全路径/IRQ/异常栈上界。
最终A G305/T301正常退休；没有活动构建或设备实验，未强清或复位仍持有资源的设备。

## 固件、复现及继续整改

软件提交923d6fda2befe1f189fdb742c5ad0faa05d3b3f4：16相关实际C模型、1469工具、最后
修改栈工具18项、两SDK r3及实际ABI审计通过；与上述硬件结果分开。SRAM输入131888B
(+72元数据)，OPEN选定2912B/入口和2944B；RX准备与resolver是同步间接调用，驻留帧/
ROM/context未完全求界。A/B均保留BODY3/native323/MIC4/TXPD327、P₀=B+2/F=B+4/D=F+3、
align4/EM/容量/原地址恢复、320B/10ms、60ms、r1/2ms、credit2、PHY/无线和源优先级。
不向P₀−2盲写，既有F=B8轮证据保留；此处不重复布局实验或宣称线上唯一封装已证明。

B node1签名353bf58f8a4326dde7eb99eec8c0b6fc4d8c2952bec5cdc69fea180f8adac64c；
node2 df7bb83ad4b046f41cdd7d3aaf4eeace311ea587da41a540287acfad4d08c93f。
A node1 7fe5d408ec872cd89767dc35a67bf3da427a77c7b79d005645a5a21c54405247；
node2 da6d1a01864b011cfed13439956dbe7a1eba6ddfcead1ba9af18abadbcf579cc。
精确配置configs/pcm-ready-projection-abba.json；源码/输入SHA/模型与SDK命令/所有初始失败
在ready-projection-software-20261119-r1及已知缺陷未上板的r1/r2构建。每轮操作命令、安全
前后条件与源/固件绑定在readiness-ready-projection；UART/冻结观察器/原FAIL在四个
control-ready-projection-0*；flash/snapshot保留所有回执。独立summary/boundary-review、
输入索引与结果commit回执在artifacts/ws63-audio/ready-projection-hardware-20261119-r1。

```sh
python3 artifacts/ws63-audio/ready-projection-hardware-20261119-r1/seal.py
```

该命令只做冻结观察器重放、原FAIL结构比对、源/镜像/输入哈希与有限账目检查，不操作设备。
下一小里程碑先核查同组重复/冲突在target前/恰好/之后的时序：新路径当前在重复分支直接
沿用append，尚未在该分支读取已有slot target；需要明确晚重复是否可改变未派发槽，不能
把“复制/新帧门槛不变”扩大为全部重复边界等价。新增路径仍隔离/default OFF，当前实板
没有重复/冲突，不能据此豁免该边界。之后处理ready→poll派发等待，复用现有one-RX/due
检查点核查是否仍有批量排队，先读实际调用，不盲改优先级、r1/2ms、缓存或扩大queue。
本轮未达到99.9%/校准时延/长测；完整周期join、逐次补零、TX结果能力、安全新父恢复、
真实0x25/26更新/AUTO、高格式低时延、普通SLE/第三方/1h/24h/1000启停及M0～M5均仍未完成。

---

# 2026-11-19：实际完整BODY先于投影的显式候选（尚未实板验收）

接0438a40d固定4轮IRQ/任务实板，保持原goal ACTIVE。此前的执行顺序为：derive/projection
（其中可能发生IRQ/任务等待）→标准BODY拆码→实际复制/append ready→准入；软件把投影
等待全部算在完整SDU准入之前。本次不是把enqueue/IRQ时间当完成，也不把门槛改成r1+2ms。

显式--pcm-ready-project/default OFF接入同一个audio_periodic_rx池：
parent/stream/native/RX owner及STOP检查→正常接受的wire/事件PDU身份→标准3B BODY的
segment/N/组内SDU校验→选原空槽→真实append复制并ready→采前后TCXO→fresh parent/
radio task-clock投影→检查真实complete_after<原target→发布该槽→原poll目标/cutoff→正式
任务回调→原绝对数字sink。complete_before/after是实际代码执行的本地括号，含抢占与
读钟开销，不是RF完成或物理误差界；未使用外部输入时间戳、旁路ticket或原生enqueue时间。

- ready slot在同步projector返回前尚未发布，busy保护重入；不加池、工作线程或ISR逻辑。
  失败撤销该未发布槽，STOP/旧代次按原owner处理；不能碰仍由底层引用的资源。
- 当前只有budgeted timed、单PDU的完整周期BODY可用；多分片明确UNSUPPORTED，不伪报
  已完成高格式分片或标准所有模式。原接口和默认旧门槛保持；候选通过独立成对版本选择。
- 实际复制完成恰好target或更晚仍TIMEOUT。若只是随后实时投影/Host处理跨target，记录
  ready_late_bind并保留真实完成括号；派发到原target+2000us仍LOST，迟到不得移目标。
  原协议交付偏差/本地派发late/消费过期仍独立，late_bind不等于按r1交付或补零根因闭合。
- standard身份、保留位、分段、长度、陈旧/重复历史仍先检查；冲突重复沿用append的
  INVALID语义，不交付两份冲突数据。投影的STALE/TIMEOUT归push_other，不冒充duplicate/
  已证SDU完成迟到。未知投影错误返回给原owner，未发布副本计ready_rollbacks。
- 原stats.accepted是实际append片复制次数，可含随后撤销的副本；push_accepted是最终准入，
  ready_rollbacks说明此差别，不把副本复制次数说成正式交付或从账中抹去。
- 正式v2 completion字段仍指实际append完整时刻；buffer仍60ms，时间轴不会为了本次
  Host等待再额外加一份60ms。reference_us不挪作r1/接收时间；当前仍LOCAL/条件投影。

SDK保持现有P₀=B+2/F=B+4/D=F+3、BODY3/native323/MIC4/TXPD327、标准320B业务、
align4、EM重叠/容量/恢复原地址、无线、r1/2ms/60ms和credit2。只读诊断仍固定容量并于
退休任务出口打印PERIODIC_READY_PROJECTION，含归档projections/late_bind/completion_late/
rollbacks。原cause账与所有旧FAIL保留。新reader核对owner/版本/账，不将新增记录算质量通过。

9项实际C/默认Clang ASan+UBSan+LSan通过，包括真实标准decode、复制前后、投影跨target、
恰好target/dispatch cutoff、时钟/投影错误回滚、冲突毒化、STOP、两角色native RX FIFO→
完整service→BODY→正式回调与有界入口。Controller、parent时钟、MIC查询和退休仍是各
组合测试声明的夹具；不是RF/两板成功。保留ccache沙箱环境失败、最初未启用zero trace时
unused变量构建失败、GCC命名clone审计失败、冲突用例真实FAIL及r2已知缺陷未上板镜像。
只修复实际问题和唯一FUNC clone识别，不关sanitizer、删检查或修改期望PCM。

最终软件：新路径9项＋默认旧路径7项实际C模型全部通过，1469工具及随后修改的栈工具
18项通过；两SDK最终输出build-ready-projection-node{1,2}-20261119-r3完成所有编译/实际ABI
审计。SRAM输入131888B，比7c74e9d1多72B元数据；OPEN选定2912B/入口和2944B不变。
新RX prepare链选定入口和640B，resolver读钟/投影链432/416B；二者经间接同步callback
连接且prepare帧仍驻留，报告分开列示，retained/ROM/context未知不能当完整峰值。
node1签名SHA353bf58f8a4326dde7eb99eec8c0b6fc4d8c2952bec5cdc69fea180f8adac64c；
node2 df7bb83ad4b046f41cdd7d3aaf4eeace311ea587da41a540287acfad4d08c93f。
原始命令/日志/失败/源码冻结在artifacts/ws63-audio/ready-projection-software-20261119-r1。
构建时工作区尚未提交，manifest原有base/dirty记录不回填；以最终冻结commit、全部C/H
SHA、实际ELF/签名及源码tar关联该候选，不把后来工具/docs变更说成已重新编译过固件。

硬件预案configs/pcm-ready-projection-abba.json固定A301/B301/B305/A305，每端两代
各名义3s，40s只观察。A=7c74e9d1原镜像、B=本候选；两边同IRQ观察。SDK冻结和normal
quiet完成后直接执行，不先追加下一批软件组合；资源/正常生命周期/新观测缺失则停止，
不能强清、补跑直到通过。每段记录源实际跨度、正式回调/内容/数字消费、补零/STOP取消、
协议偏差/Host late/UNKNOWN、TX安全退休/credit与资源，有限ABBA不保证因果或最坏时延。
当前尚无本候选硬件结论。完整periodic_chain、RF唯一封装、校准E2E、安全新父恢复、
高格式低时延/AUTO、普通SLE/第三方/长测及M0～M5保持未完成。新时间契约不替代标准认证。

---

# 周期交付、Host调度与播放预算：时间合同 v1

2026-11-05，前序70e1a68b。当前goal ACTIVE，M0～M5及批准的
48kHz/LE24/stereo/5ms/1440B/双向加密/4MHz/AUTO/≤30ms目标均未取消。
320B/10ms、60ms缓存/100ms期限和当前1440B/10ms mono隔离候选继续作对照，
不是用旧格式覆盖新目标。本文首期仅更正语义、原因与观测，不改变丢弃/播放/无线策略。

## 标准与软件边界

复核本机T/XS10002 V2.2.0 §6.5.3.2.2及图21，PDF第56/57页（印刷50/51）；
T/XS30003 V1.1.0表6，PDF第18页（印刷12）。全文复用radio-reference-20261102-r2，
本次重新核对PDF/全文哈希并渲染、检查整页，证据与精确路径见
`artifacts/ws63-audio/delivery-time-contract-20261105-r1/standards.json`。
10002 PDF SHA256 `2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`；
30003 PDF SHA256 `618658ad50cc9fd7ebf6ac1553c32dfcabc6ee8e84e90869ef557f6cf430924d`。

令组周期G、SDU周期P、A为同步锚点时延、R为同步参考点时延，n=G/P。
发送收集阈值为t1−(n−1)P−R；t0是阈值之后收到高层SDU的时刻，并非PCM生成时间。
接收r0是对应组起点，首SDU协议目标r1=r0+A+(FT−1)G，随后r1+kP。
图21区分组装、R、组时长、A及重传等时段，不能混成同一个10ms。
这些条文/表6没有提供当前实现采用的统一2ms派发容差依据；本地2ms只作工程门槛，
不由此宣称标准允许或禁止某个具体偏差，也不声称已穷尽所有相关配置/认证规则。

表6的接收缓存是接入层收到音频帧至播放，发送缓存是产生至交给接入层。
本工程拟将接收“收到音频帧”的可解释边界绑定到**有效完整SDU重组完成**：
`append()`确认全部分片、顺序/填充有效、设置ready。这是本机软件边界选择，
不是首次PDU中断、公开池接受或应用回调；其完整时刻尚无逐SDU实测时间戳。
接收缓存起点的正式接入与应用配置对应仍待下一里程碑实现/验证，不能先计为标准已满足。
PCM配置参照既有PCM能力/TLV；T/XS30022相关媒体角色的L2HC要求及未认证边界不变。

| 时刻 | 实际源码入口/拥有者 | 时钟、身份、现有证据及误差 |
|---|---|---|
| PCM实际生成完成 | `audio_pcm_endpoint.c` source中的generate返回后`generate_done`；源任务 | 本端TCXO；stream generation+source index；GPIO/首4 SOURCE_SAMPLE/SCHEDULE。读取在返回后，含抢占，不把绝对计划时刻当完成 |
| 公开提交接受 | `audio_core.c::audio_submit_before`固定池复制/发布；公开池所有者 | 同端单调时钟；generation+ticket；调用前/返回后包围，非底层接受、非空口成功 |
| 底层接受完整SDU | `ws63_service_timing_submit`→`ws63_native_tx_submit_window`原生节点发布 | generation+ticket+stream及目标组；已有TX_ACCEPT前后区间。完整SDU当前单PDU候选成立，不把首次分片/多次公开接受泛化为标准t0；多SDU/分片适配接入仍受门控 |
| 原生RX | `evt_task_gle_iob_process_rx_content_isr`→原生有界队列，任务取出 | Controller coarse/fine及本机处理观察是不同量；parent generation+stream_epoch+native counter。RX_FLOW_DESCRIPTOR/QUEUE/DEQUEUE为本地软件观察，非精确RF到达 |
| 完整重组 | `audio_periodic.c::append`置ready；Host装配槽所有者 | 扩展group/分片counter+stream generation；尚无完成时刻包围。push前clock读不能命名为完成后时刻 |
| 协议目标 | `audio_iob_periodic_identify`的delivery | G无线参考coarse/fine、扩展group及接受wire/ISO epoch，r1+kP；不是TCXO、不是源生成reference |
| 投影与执行目标 | `ws63_service_timing_project`→`audio_radio_task_project`→`audio_periodic_push_projected`；同一Host | 采样before/after、父reference sequence、earliest/latest；每SDU绑定协议tick/fine、投影区间、mapping sequence及schedule epoch。当前offset-only、声明漂移0没有已验证物理误差界。实际执行target=latest，cutoff=target+2000us |
| 周期交付判定 | `audio_periodic_poll_timed`→私有backend bridge | 新`audio_rx_info.delivery` v1：target/deadline/observed；observed为判定前fresh读钟，非实际回调入口，抢占误差未知 |
| 正式应用回调 | `audio_core.c::rx_poll`→`audio_pcm_endpoint.c::received` | 公开池另一道状态/长度/期限/容量门控；stream+16bit SDU序号/旁路frame；首4 callback_at，非全部帧采样。周期私有桥接不算正式应用成功 |
| 计划播放/实际消费 | `audio_core.c::sink_poll`及endpoint consumed | 本端绝对cursor+序号，consume_enter/旁路GPIO；due是计划，入口/标记是观察，含抢占/标记偏差。缺帧补零不能算收到或消费成功 |

跨端只用已校准映射及其误差，或同一分析仪按会话+序号关联GPIO。当前新候选没有新的
物理误差界或外部测量；不能直接相减两个TCXO。CH24=305普通板GPIO08、CH25=301音频板GPIO08、
共地已确认，沿用已完成的映射/测量记录；本轮未操作GPIO或外设。

## 首个里程碑：不改变丢弃策略的原因分账

原逻辑保留：push的now≥target拒绝；未完整的拥有槽在target输出LOST；完整帧在
now≥cutoff输出LOST；坏内容在cutoff前输出INVALID。2ms、A/R/FT/G/P、无线时隙、
credit、缓冲容量及播放时钟均未修改。target之后且cutoff之前的完整帧仍可按原策略交付，
但不能把小于2ms当精确r1已达标。

新增公共结构`audio_rx_delivery`，内部ABI需所有组件源重新编译，不改变标准PCM/控制报文。
version0=无信息；version1的三个时间均属接收端单调域，reason为本地证据。
`assembly_status`保存截止判定前状态，完整有效帧因派发迟到变LOST后仍可辨识；
完整但无效且又迟到的两项事实均保留。`reference_us`仅在CALIBRATED时表示映射后的
源生成时刻，含`time_error_us`；本路径仍LOCAL/reference0，绝不拿它装r1或到达时刻。
`delivery.projection.kind=1`明确标记条件offset模型，分别保存协议30bit/125us tick及fine、
本地earliest/latest、映射序号及调度epoch。kind0为不可用。它们与执行target/cutoff/observed
一起经同一原有12槽和公开池复制，跟随同一个SDU回调；不只依赖首4诊断快照。
`push_projected`要求latest等于执行target、字段范围正确，分片期间整份身份不可变；
不同映射不能静默覆盖已有槽。原`push_timed`保留kind0、旧丢弃规则，支持旧主机/回放。
没有新增PCM队列或堆；完整重组完成时刻、真实回调入口的误差界仍未由这些字段给出。

| 分类 | 证据与计数 | 不能推出的结论 |
|---|---|---|
| Host准入迟到 | `push_late`，片段尝试单位；原rejected_late保留 | 无法据此判空口丢失；最后一片拒绝与随后incomplete不能算两次SDU丢失 |
| Host派发迟到 | `dispatch_late`，已有完整槽且到cutoff；reason HOST_LATE | 未知首次唤醒/抢占根因；不能据LOST声称无线没传到 |
| 重组不完整 | `dispatch_incomplete`，至少有一片、目标时仍缺片 | 缺片可能发生在无线/原生队列/Host门控；其位置UNKNOWN |
| 内容/身份不一致 | `push_invalid`和/或`dispatch_invalid`；后者SDU单位 | 是结构/分片一致性证据，不自动等同无线CRC或MIC错误 |
| 队列不足 | `push_full`，与既有原生overflow、公开rx_reject_full分层报告 | 不把三层缓存错误混成无线容量不足 |
| 完全没有SDU | 装配器不虚构槽；由会话/源序号/消费时间轴发现缺失 | 未知根因保留UNKNOWN，不能凭补零推断无线丢包 |
| 播放过期/慢应用 | 原rx_expire_before/after、consumer_skipped、zero_filled及callback捕获 | 不是协议交付成功；单帧不能挤占后续绝对播放机会 |

`causes`只在timed模式计数，合法当前代次尝试分为accepted/late/full/invalid/duplicate/stale/
clock/other，正好对账；非法API参数、外代次、重入/状态拒绝不混入本流计数。
每个周期回调分为valid/invalid/incomplete/host_late，也与dispatches对账。
旧accepted是分片数，旧delivered是有效SDU数，均保留，不能跨单位相加。
新push_accepted明确指本次API返回OK；旧accepted在复制/处理过程中累加，最终一致性判坏的
片段可能已计入旧accepted，不能强制要求这两个不同语义计数相等。
资源静止后归档至父所有者累积，报告archived=1；仍活跃epoch独立archived=0，防止重复相加。
报告的stream/epoch是快照上下文，归档总数可能跨多个流/失步epoch，不冒称同一会话。
64bit新计数不逐帧输出；旧32bit计数及其历史结果不改写。

公开核心继续拒绝非VALID，不将LOST递为成功PCM；`rx_delivery_rejected[]`仅将原
rx_reject_invalid有效性门控分成已知原因与UNKNOWN。长度错/旧接口/未知版本保留UNKNOWN，
更早状态/代次拒绝继续由原账分类。因此正式应用未收到有效帧仍计交付失败。
静止报告新增PERIODIC_PUSH_CAUSES、PERIODIC_DISPATCH_CAUSES、RX_DELIVERY_REJECTED。
原首4失败槽另保留投影身份，包括准入迟到未建槽的片段；R1_FAILURE_CONTEXT与原
parent/stream/epoch/ordinal绑定，便于区分协议目标、条件区间及本地门槛。没有增加失败槽容量。
离线`service_timing_evidence.periodic_cause_observation`只核对账/身份/版本，不修改旧验收器。
campaign成对核查`pcm_delivery_semantics_version`，旧manifest缺失视0，混合0/1明确拒绝。

## 播放与planner已确认的缺口，按此顺序接续

1. 本文v1先落语义/原因；首次4条捕获不能给完整分布或最坏界，未来须补有界分布与
   重组/正式回调/消费的同序号关联。旧r1失败和原总FAIL一并保留。
2. `audio_backend_receive`首次和重缓冲，LOCAL仍从公开接受t+60ms；CALIBRATED从
   source reference+60ms；`audio_playout_adjust`跟随arrival+60ms。这三者起点不同，
   不能等同标准接收缓存，更不能把协议前等待后再完整加60ms当总缓存已正确。
   现有sink是按cursor追赶，不是每帧任意到达后播放；但arrival跟踪混入Host抖动，
   不证明源/无线时钟漂移。下一阶段用会话/序号绝对轴和独立接收起点纠正，保留旧策略对照。
   已过播放期限不得挪后时间轴；完整迟交付是否可用，须先核算剩余预算且保留协议超差。
3. 优先对照测得的Host等待、不可抢占区和重复排队。2/4ms可交替重复比较；
   减少本地丢弃不等于修复无线、同步或端到端时延。有限最大样本不是WCET。
4. 复用`audio_iob_service`（host_bound覆盖RX处理/重组/交接，sink_delay只表示交付后
   额外等待）、`audio_iob_business`、资源租约及`ws63_radio_planner`。
   当前Host影子输入的host/clock为声明条件，不能转换为SERVICE证明。需要使源生成→提交、
   完整PHY/分片/新传与重传、父占用/收集、Host响应、时钟误差、接入缓存及最终期限同账，
   防止将playout_target整份重复作sink_delay。统一预算贯穿初选/对端协商/安装/readback。
   不支持与暂时资源不足分别拒绝，必要的建链前重新核查保留。

   已核对具体映射：`ws63_service_channel.c::review_business`由AP的buffer_ms×1000赋
   business.playout_target_us；`audio_iob_business.c`再直接赋service.sink_delay_us。
   当前影子诊断的100ms deadline、submit/host各3000us也是声明输入，非新30ms业务合同、
   非实测最大值或已证明上界。下一阶段必须修正这条重复计时风险与消费轴，不能只换常数。

A/R/FT/G/P或PHY变化必须走正常协商和约定生效。0x23/24标签软件里程碑不是0x25/26安装。
更新必须定义旧/新轴、扩展计数/安全身份、在途资源与代次隔离、错过生效点/失败回退；
仅移动本地r1不成立。5ms/stereo和2.5ms探索不因此进入已支持能力。
最终分别报告内容/正式交付、协议偏差与原因、有效按时消费/补零、含校准误差E2E、
TX安全退休/UNCONFIRMED/credit/回收；源运行时间与45s观察窗口分开。
M0～M5交付率/时延/恢复/安全/SLE/长测要求全部保留。

## 验证记录

本阶段原始标准页/摘录、模型、SDK、固件和独立校验均在artifacts；不烧录/复位。
主机边界覆盖r1−1/等于r1/r1+1、完整帧迟派发、坏内容兼迟到、不完整、慢回调/连续迟到、
队满、clock失败/倒退、16bit序号及64bit时钟边界、停止/重建与旧事件。
另覆盖每SDU协议/投影身份复制、错映射/epoch和旧API混用不能覆盖在途槽、非法投影不发布。
公开核心验证原因拒绝仍无正式成功、元数据复制不改变LOCAL语义、停止后资源/credit归还。
已有播放期限/失步/切换/取消模型继续运行，不能将模型当硬件恢复验收。
最终软件证据如下；硬件、外部误差、角色交换及正常更新仍未验证。

- `host-delivery-causes-20261105-r5`默认226/226、`host-delivery-causes-pool-20261105-r4`
  大池227/227，ASan+UBSan通过。r1～r4为过程中不同元数据版本的模型结果，全部保留；
  不把早期未绑定projection的版本当最终版本。新增断言验证归档10次派发=5有效+5派发迟到，
  radio loss/recovery后新epoch计数0、旧账保留。公开有效回调与资源退休仍独立。
- `delivery-tools-20261105-r3.log`，87项通过：包含版本成对拒绝、旧缺记录不可用、
  分片/SDU独立账、错代次/重复/负数/溢出/坏账、真实函数边界和旧/新接入链分开核查。
  原整体control/PCM判据未修改，未用新计数让历史轮通过。
- 最终SDK为node1 r4、node2 r3，串行构建；清单464/464、460/460文件哈希匹配，
  两端各252份C/H与本次源码逐字节一致。ELF确认rx→push_projected→push_timed，
  原绝对wake/collection/poll链仍存在。两个构建均关闭标签实验，不把两个新策略混作一轮验证。
- node1 signed SHA256 `f469c52165a477880326ac7e3c98fdbc32e8cbd262bd8a3226f4c3e69ea6a039`；
  node2 `acb011ec93b9c56573574663c386a5bfcabfb4c762574637f51315ab9cc4df14`。
  本轮**没有烧录/复位**。设备仍G305/T301、此前observer-off固件、PCM正常静止。
- 最终组件SRAM输入144679B，其中RW144651B；非SRAM代码/RO node1/2为184070/184206B。
  对同配置observer-off对照，SRAM增加1832B：channel元数据864B、公开context808B、
  公开stats及保留报告副本160B；未新增载荷池或逐帧堆。不含对齐、厂商全栈、动态资源、
  共享Host栈/IRQ/context或Controller EM，不能当整机RAM预算。
- 所选OPEN/构造预约2720/2896B，仅静态选定路径。RX入口112B、push_timed112B、
  projected wrapper16B、periodic poll64B、deliver208B、quiet causes96B、failure report80B。
  deliver由原64B增加为208B，需后续真机阶段栈水位确认；不能据OPEN下降16B声称峰值优化。
  间接callback/reader、ROM、IRQ/context和其它路径仍是未知边界，7KiB工程门槛尚无本轮硬件复测。
- 初次node1 r1 SDK日志有target/packet success，但外层会话exit143、manifest缺失，
  原因未知，保留为**驱动未完成**，不计构建验证成功。确认无残留进程后用新目录重试。
  中间r2/r3构建/旧未含最终失败上下文的固件全部保留，不覆盖或挪用它们的证据。

复现（均不操作设备）：

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/delivery-time-contract-20261105-r1/index.json
```

SDK实际argv/cwd在`build-delivery-causes-node1-20261105-r4/driver-command.json`及node2 r3对应文件；
换新输出名后串行执行。源快照、命令、模型/工具日志、标准页、ELF/map/固件、独立账及
哈希校验索引在`delivery-time-contract-20261105-r1/`，提交后另留commit-receipt。
未做本轮两板正式回调、源实际持续时间/交付率、偏差分布、消费/校准E2E、自动更新、
安全负面/恢复/SLE/长测验收；不会拿本轮软件通过关闭goal或原M0～M5。

2026-11-07 后续进展索引：本页是v1初始里程碑记录，其“尚未采集/未执行”描述限当时。
后续完整SDU完成v2、按完成起算的绝对接收预算、v3迟派发剩余播放预算和消费退休见
receive-budget-timeline.md、late-complete-policy.md。44422e06的TX source flush四轮
两角色对照见submission-wake-drain.md：区分native错误、Host准入/派发、APP偏差及数字
消费，原2ms/r1/60ms不变，不以少丢弃改变原判据。保留有限结果/clock未知，无端到端
校准、标准容差或AUTO保证的新声明，原M0～M5及新业务目标仍ACTIVE。

2026-11-07 同post进一步接续见host-post-history.md：复用本时间合同/v2完成起算/v3预算，
默认OFF的有界marker历史已完成两角色有限观察。唯一T305 seq746本地target→失败2008us
分解为timer1413+bridge184+enqueue96+Host315；旧长post未重现，不据此优化或放宽2ms。
原生RX318错、正式23683、consume23665/STOP18及TX24008安全退休UNCONFIRMED独立，
原FAIL保留。Host/clock可靠界、外部E2E、AUTO及正常更新等仍未完成，goal继续ACTIVE。

2026-11-07 当前请求的复核/接续：本合同、v2完成起算播放轴与v3剩余预算已经实现，
不重新建立模型或以另一常数替换2ms。radio业务影子的FROM_COMPLETION接入已存在，
Host/clock/timing_specified仍UNKNOWN，未授予AUTO。最新安全边界是同ISO多次START：
新小里程碑按原parent/session/generation冻结CYCLE_TIME/SOURCE/RX/REJECT/LATE和
每流APP偏差，区分末流、累计与每流差值，原4条时间见证按流预留。原LOST/迟帧策略、
绝对sink轴、reference_us源生成语义及旧验收全部保持。完整契约、实测源跨度与模型/SDK
结果在timed-restart.md的“按START/STOP冻结时间与原因账v1”节。仍先完成逐流正常协议
启停硬件接入，再按证据优化并走正常协商更新/业务选择；未证明的H/E、校准E2E、安全/
恢复/SLE/长测及原M0～M5/已批准stereo5ms≤30ms目标不因观察一致而完成。

2026-11-07 接续92241bbf：READY/pending START的有效RX可早于成功START event，
首帧负例复现旧cycle基线漏账（accepted0/delivered1）。现周期观察v2从公开请求接受后、
backend worker前取基线；新增request_us的本任务观察，原start_us/event与source reference
语义不变。显式v1/v2解析及paired拒绝保留历史，未修改RX准入/丢弃/r1/缓存。新暂停TX/
归档装配器快照仍保留ISO/native RX，不称整个Controller静止；正常协议两流与角色交换
继续作为后续硬件证据，见timed-restart.md“START准入边界v2”。H/E、物理E2E与AUTO未知。

2026-11-07 933b907a正常定时加密重启两映射完成：共2412生成/native安全退休取回
UNCONFIRMED，2380正式内容有效=2348有效sink返回+32回调后停止取消。进入RX队列后
2405条的Host停止拒收17、准入迟1、装配取消4、迟派发LOST3及正式2380完整对账；
队前缺额7仍UNKNOWN，RX异常8不能当7个无线丢帧。原控制FAIL、APP超local2ms40、补零8
均保留，未改r1/缓存/PHY或旧判据。两T角色的第二START完成观察晚于首个条件本地r1
9.084/15.984ms，首次可交付的Host可用性需与稳态H分开；不据两次max签上界、移动r1
或宣称标准容差。正常协调器待完成START/RX/初始播放轴是接下来具体核查点，详
 timed-restart.md硬件节及resume-availability.json。物理clock/E2E/LA、正常更新/AUTO、
异常恢复/安全/SLE和M0～M5长测仍未完成；当前933 G305/T301正常静止。

2026-11-07 START预算接续：正常成功remote_result会实际提交source_start，旧协调器仍
无条件留到下一Host轮；候选改为重新读取owner并完整复核parent/stream/fault/ready/
associated/两方向/待处理操作/安全后同轮向core提交完成。只消除已识别额外等待，不把
它当9～16ms硬件根因或保证。新增CYCLE_START v1分开公开API观察、backend请求、
Host poll、正常请求/负响应/成功结果消费、首次读到source/sink就绪、core完成入队和
应用START事件。所有点是任务观察，不是wire arrival或原生安装精确时刻；阶段poll gap
含工作和调度，不是WCET。新版本、旧对照、模型负例及未验证硬件边界见timed-restart.md
“START同轮提交与阶段预算”。r1、2ms、播放预算及无首帧轴的现有处置均未修改。

2026-11-07 b0e2966b两映射证据：6次result成功→core入队39～46us，另两次G第二流因
本地sink未就绪继续等16.266/16.424ms；未绕开就绪检查。纠正CYCLE_TIME.start_us旧简称：
它是event_inner START分支的endpoint.origin读钟，此前已EVENT输出及水位检查打印，
不是回调入口。core入队→该点14.959～15.467ms不能全归为wire、调度或某个单函数。
两T第二流core入队比首条件local r1早3429/3808us，origin晚11622/11232us、派发判定
晚12155/11753us，仍LOST；此前observer输出/初始化及pending START绝对RX唤醒需优先
闭环。已安装RX与公开STREAMING的门禁不能混用。原v2字段值、旧FAIL及2ms工程门槛均
保留，下一阶段新增真正入口/分段时间语义，不挪用reference_us或移动r1。详timed-restart.md
硬件节，跨端物理误差/E2E和AUTO预算未证明。

2026-11-07 冷控制候选：旧CYCLE_TIME.start_us保留赋值位置和旧记录，不借它宣称入口。
显式pcm_cold_control_version1新增event wrapper入口、原stack_checkpoint前后、原origin
及inner返回时间点，并与同parent/代次的CYCLE_START core入队和固定控制journal发生时间
关联。正常完成/phase0～5/STARTSTOP报文只复制，core DISCONNECTED+实际channel RELEASE
+timer静止才输出；phase6/故障/断链范围保留原义。不是线上协议重放或UART到达时刻。
所有掉观察/饱和/坏时钟/重复/跨代次使证据无效，不改业务结果、r1/2ms或B60ms。详
cold-control.md；尚不改变pending START的RX唤醒门禁，不签物理时钟/Host/WCET或E2E界。

2026-11-07，66069291 cold-control-v1两映射已真机复现G端RELEASE超时，T端完成。
媒体静止不等于SSAP响应已正常下交。下一步在媒体释放后增加只读本地控制队列门禁、
每Host轮有界冷输出，防止观察妨碍协议进度；不移动r1/2ms，不延长2s，不把RF结果或
G故障清理改成正常成功。原FAIL、2411安全退休/2375正式/2339消费/36取消/20补零/62本地
超差及103文件证据见cold-control.md末节。无新物理误差/E2E证明，完整goal ACTIVE。

接续b8fca0fa，cold-control-v2把观察开销纳入正常Host进度：新本地SSAP空闲查询与完整
退役分开；回应入槽仍BUSY，正常poll下交后才可按轮输出一个控制记录。retired大段
admission/due/radio-review移至既有最终静止钩子。原2s/r1/2ms/B60ms、radio/credit及
reference_us语义不变；只减少有证据的重复排队/阻塞，不签任意Host响应或物理误差界。
保留v1两G超时，当前模型305/306通过，SDK/两角色硬件结果见cold-control.md后续证据。
该补丁不等于修复pending START绝对RX唤醒，后者及正常更新/业务planner闭环继续待办。

4c0ea0de v2两映射硬件已完成，四端正常RELEASE/资源观察一致，旧G端-8本轮未复现；
两轮原control仍FAIL。2410 TX退休全UNCONFIRMED；2376正式=2340消费+36STOP取消，18
补零、108 APP超条件本地2ms（其中T301两流50/44）保留。native队前18 UNKNOWN、Host
STOP12、装配器STOP4分账；18异常描述符不能凭计数相等解释队前差额。6迟派发按旧v3
保留，但不能据此把其余APP超差归因无线/Host某唯一环节。下一步按会话/序号关联
完整SDU→公开派发→应用及pending START RX绝对唤醒；不改r1/2ms/60ms。软件完成→消费
返回59.821～63.030ms是本机边界，非源到sink E2E；无新LA/物理误差界。详cold-control.md
真机节及control-progress-hardware-evidence-20261107-r1（102/102）；原M0～M5保持ACTIVE。

接续4aedc460，pending-start-rx.md记录启动门禁矛盾与隔离候选：公开READY+pending START
可以收副本，但原绝对RX唤醒只认STREAMING，旧endpoint handle在第二START尚未更新。
新版本只按实际新generation唤醒既有held RX，保留原guard/正常完成再正式callback。
不移动r1、不改2ms/B60ms或wire；不自动解释T30194次/累计108次稳态APP超差。新增
平台/endpoint/native timer模型313/314与工具158通过，SDK/真机证据单列，完整goal ACTIVE。

80bc1110 pending-v1两映射硬件FAIL：四端第二START在正式bind前把旧停用流代次当STALE。
第一流1206TX退休全UNCONFIRMED/1192正式/1174消费，18取消/6补零，不是完整两流通过。
最终故障退休资源0但保留fault -3/-9；无正常RELEASE。下一修正未安装BUSY/安装后严格
代次，模型覆盖实际接受→bind窗口；同时补pending BUSY的共用elapsed观察收尾，不改r1。
失败证据100/100，最初-1200派生差额因不完整pair错误聚合明确排除，详pending-start-rx.md。

pending-v2软件修正安装前BUSY/安装后严格代次，不泛化接受旧事件；pending guard BUSY
继续elapsed共同收尾但不pump core。真实二次START接受→bind模型与四个恢复旧策略的
反例闭环，313/314及158工具、两SDK通过；v1硬件FAIL保留，新真机仍需验证，详
pending-start-rx.md末节。原r1/2ms/60ms与M0～M5目标不变，稳态超差/物理时间仍未解决。

71bd509c v2两映射实际二次START/STOP/RELEASE及资源观察一致，原v1 STALE未复现；原
control仍FAIL。2410TX全UNCONFIRMED，2385正式=2349sink+36STOP取消，9补零/21APP超2ms；
队前9UNKNOWN与9masked异常不能凭数相等建立因果。pending查询368次BUSY、arm/due0，
此empty字段是未就绪/无target等BUSY聚合，非队列空采样，早期arm硬件未覆盖。下一步
受控真实完成延后覆盖，再正常更新/planner；本机complete_before前沿→消费返回59.923～63.239ms非E2E。
证据108/108，详pending-start-rx.md真机节。无新LA/物理界，完整goal ACTIVE。

受控START完成延后夹具详start-completion-hold.md：在真实ready/security后延后单端本地
完成25ms，测试pending入池/timer/完成前无应用回调；不重定义reference/r1或延长原
2s期限。计数before始于backend接受，timer为最后firing快照；覆盖与正常质量分开。

6eeb1c7b受控完成延后两映射已结束且FAIL：held端pcm_due_entry -4是正常pending START
BUSY被早期due误当故障，冻结旧模型两node复现；不是STATE或无线失败。四端最终故障
退休资源0/credit2，不等于正常RELEASE。详start-completion-hold.md及103项原硬件索引/
partial-index；完整两流统计null。下一修复pending due仅搬RX，原正常poll推进完成，
保留其他错误和原期限。未完成goal/旧质量失败不变。


START控制时刻补充（422cf60f，观测解释版本1，不改原日志）：CYCLE_START.completed_us
是backend audio_backend_complete发布后取样；公开状态提交与正式START事件在随后
control_poll发生，CYCLE_START_HANDLER提供其真实任务入口/返回。不能把前者直接
称为公开完成或将v1 before-completion计数延伸至后者。复用RECEIVE_TIME的实际
receive_inner入口观察，在两个same-parent/gen/seq见证中确认其分别晚于正式START
回调返回77/70us；仅是选中软件顺序，不提供物理/E2E界。详start-completion-hold.md
末节及pending-tail-repeat-evidence-20261107-r2/public-start-witnesses.json。原r1/2ms/
B60ms/标准PCM和源reference未改，goal继续ACTIVE。

671ba437 AUTH区间两映射补充：t0..t7是同一父owner的局部软件观察点，t1/t6在原
OSAL IRQ排除区间内，t0/t7包围lock/restore；t7在观察整理之前，绝非函数实际返回。
本轮内部max163～183µs、外部max796～1598µs是有限观察，不是纯CPU或可靠Host上界；
未保存outer峰完整记录，也没有与保留失败post的严格匹配，不给109次APP超条件2ms
或5次完整Host迟派发统一归因AUTH。2373有效正式/2337sink/36STOP取消/20补零与原
FAIL分别保留；资源安全退休2410及credit2不等于RF或对端交付。58.305～66.176ms软件
前沿至消费返回不是源生成至sink E2E；无校准/LA界。详auth-execution-budget.md真机节。

## 2026-11-19 源提交后交还现有 Host 槽（默认 OFF，实板待执行）

承接422030c2的16端/64前缀范围修正，不将due→native publication较短区间替代
原due→整个Host-return预算。G侧23个样本虽发布≤3ms但Host返回>3ms，提示原提交后
SSAP/LLCP/auth等尾部仍可能占住同一串行Host；墙钟含IRQ/抢占、期间也可能有其它RX
服务，不宣称已经证明全部迟到原因。原八轮质量FAIL和所有已通过生命周期证据保留。

唯一候选`--pcm-source-handoff`：原source priority→同一guarded flush（含前RX/TX/
后BODY RX）→同一最早绝对deadline重查→fresh endpoint phase/STOP/父generation及
当前Host借用槽复核→LOS_EventWrite(existing wake,CONTROL)成功→返回。work.pending
仍由原execute持有，原execute返回后清pending并按dirty重新唤醒；生产任务仍用原kick。
同一parent只保留一个待续办标记；下一次Host调用消费该标记，即使又有源到期也必须
走正常SSAP/LLCP/安全/channel/public/control尾部，禁止连续handoff饿死控制。
STOPPING、endpoint pending/fault/stop、source alignment、父down、旧parent、错误task/
ISR、未标记源或未完成flush均不获准；failed EventWrite恢复旧dirty，不发布待续办。
不直接调用回调、不释放借用槽、不增任务/媒体池/定时器、不改变优先级及底层资源所有权。

注意最新BODY基线submit_drain=0，使用原boolean dirty。初SDK预检误要求另一分支的
按原因清除模式而拒绝（未访问设备）；已更正为沿用原模式，不开启submit-drain实验。
同API在已有bitmap模式下保留旧reason，实际候选仍boolean。工作请求计数并非PCM成功。
SOURCE_HANDOFF冷记录只在原parent/LLCP/auth正常退休后输出，yields/resumes/controls
必须一致，pending/stale/errors=0；记录不完整则本次选定观测失败，不伪造调度时间上界。

软件边界：5项实际C模型（work槽/execute/EventWrite；control helper；实际endpoint/
public core；旧source/flush回归）Clang ASan/UBSan/default LSan通过。时钟、kernel等待/
enqueue、native media等仍夹具；不是实际芯片调度或RF。首次沙箱LSan ptrace失败、控制
模型遗漏BODY编译定义/错误context入口的编译失败以及SDK前置条件失败均保留。1487项
工具测试通过；typed/paired manifest、独立冷ledger失败闭合，旧quality判据不改。
证据：artifacts/ws63-audio/source-handoff-software-20261119-r1；模型配置/日志、SDK命令
及原失败另列。两SDK及真实ELF call witnesses已通过（实际FUNC→checked EventWrite入口），
组件全部源码逐字节与两构建副本一致，冻结后直接进固定8轮实板，
不追加无关模型作为前置。A为原5f3b4924，B只选handoff；identity cache/RX checked-copy
均OFF，body/320B/323B/MIC/align4/EM源重叠/节点恢复、60ms、r1、本地2ms、credit和
无线参数不变。A301/B301/B305/A305/A305/B305/B301/A301，每端两代名义3s；40s仅观察。
固定计划见tools/ws63_audio/configs/pcm-body-source-handoff.json，任一真实正常退休或
选定证据债务未闭合即停，不强制清零、不重试挑成功。正式应用内容、周期交付、实际sink、
补零/STOP、资源安全退休/credit和UNCONFIRMED仍独立报告。F=B/P0−2布局研究已做，
此次保持P0=B+2、F=B+4、D=F+3；不盲写两字节，不新增未知头、不RX skip2。
RF仍接309，唯一空口owner/第三方、完整周期时钟join、E2E、逐次补零归因、异常安全
恢复/SLE、高格式低时延/AUTO/长测及M0～M5未完成，goal ACTIVE。

本候选签名固件SHA-256：node1 f57bb2c78fa00d724853daf674c8c241cdb2734f58b1c4426f60c37da21f846d，
node2 12c9f9d3606b85f9edbae0b04c9994336ff6be0a23284891ebf4af81a922f259；
build-source-handoff-node{1,2}-20261119-r2（初r1失败完整保留）。可复现全部命令及
candidate-freeze.json在source-handoff-software-20261119-r1，recipe含ELF/manifest哈希。
模型未替代SDK或硬件；实板结果另提交，goal保持ACTIVE。

## 2026-11-19 3627d323 固定8轮实板与交接账目（仍未达到质量门槛）

软件commit `3627d3236b123e6cb067728b62617eb8aa0aed98`，上述两个r2签名镜像，A为
5f3b4924原镜像。按冻结A301/B301/B305/A305/A305/B305/B301/A301执行全部8轮，没有
替换/补跑；32段源首末实际跨度2.989694..3.040059s，各名义3s，40s仅观察窗口。只操作
301/305；先前RELEASE/固件身份/13资源字段静止后才进入下一轮，无强制清零、无RF改接。

原始UART及工具逐份独立重放与原control-result完全一致。8个原质量和完整周期chain
结果均为FAIL，不能将新增交接ledger成功写成PCM验收成功。

| 本批计数（非稳态丢包率） | A原版 | B交接候选 | 合计 |
|---|---:|---:|---:|
| 源产生 | 4823 | 4825 | 9648 |
| 公开接受=原生接受 | 4814 | 4821 | 9635 |
| 正式有效回调=数字消费 | 3415 | 4101 | 7516 |
| 补零 | 1345 | 674 | 2019 |
| Host准入迟拒 | 248 | 154 | 402 |
| Host派发晚 | 1091 | 522 | 1613 |
| 原生错误描述符 | 29 | 12 | 41 |

有效业务字节2,405,120，内容/重复/ISR应用错误0。128个有界callback CRC及16端首
native TX/RX BODY独立拆码匹配。13次公开提交拒绝发生在原生接受之外，未将其命名为
无线丢失；拒绝及原生错误/Host迟到/补零并非互斥的一一映射。2019次补零尚未逐次闭合。
119个正式交付尾帧均正常DRAIN消费，tail cancel/expire0，不能将STOP取消或补零算有效
消费。本批正常STOP保留通道/再次START/最终RELEASE、16端真实live map和安装/读回
观察通过；不能替代异常安全恢复、运行期参数更新或AUTO验收。

B两个源代次合计2756次yield（G2387/T369），全部resumes=controls=yields，pending/
stale/errors0，无新增工作所有者或media存储。ELF中private handoff状态28B和最后post4B
合计32B，非完整RAM预算；root入口帧352B/try16B/defer32B/eligibility16B，不是调用链
峰值。288个实际栈样本最大4484/8192、overflow0，非所有加密/异常路径上界。

原生9635接受=装载=描述符退休=Host取回，expired/cancelled0；公开接受同数，仅为计数
闭合而非逐ticket对端交付。credit恢复2，16份轮后端侧快照及2份末态快照13字段全0、CPU均
resume。TX空口结果继续UNCONFIRMED，回收不等于确认。最终设备恢复A G301/T305正常
RELEASE，没有活动构建/硬件实验。原地址恢复/align4/容量/MIC/EM源重叠拒绝继续保留。

64份末源代first4前缀按同parent/sourcegen/ticket/post关联，不按相邻记录猜测：

| G侧有界前缀（每臂16条，同钟墙钟） | A | B |
|---|---:|---:|
| due→native publication 中位/最大 µs | 1575/2575 | 1498/3120 |
| due→BODY RX service返回 中位/最大 µs | 3025/5567 | 3222.5/5530 |
| due→整个Host返回 中位/最大 µs | 5966.5/6994 | 3445/5742 |
| BODY RX service→Host返回 中位/最大 µs | 2969/3351 | 202/1066 |

这是实际交还借用槽之后的Host返回，并非只修改计数起止点。B确实减少了本批G有界
前缀中的原控制尾部，但没有修复整个源预算：最后源代G A1183/1200、B1191/1200超
声明3ms，max7662/6345us；T A605/1208、B482/1210超，max7148/5790us。原预算超标
照旧失败，不能用native发布较短替代共享Host可用性，更不能将这些有限max当WCET。
A/B有效交付和错误数差异只作为本批对照现象，不归因为排除了无线环境等所有因素。

有界first-failure区间进一步区分：A G16样本均在Host内跨目标；B G16中8个在Host内
跨目标、8个进入Host时已晚。B G这些样本的target→cutoff重叠主要在source-flush3965µs、
root-native-rx1164µs等，没有原SSAP/auth尾部覆盖；这只属于本批前缀，不能推广至全部
失败。标记含子调用/IRQ/抢占，source-flush还含post-flush rearm、handoff检查及采样，并非纯CPU耗时；T侧
仍有SSAP/auth重叠。下一节点优先沿现有flush三段、native enqueue→Host取出→投影/
正式交付记录，定位完整SDU服务/期限重查及Host晚入，不再把旧控制尾部当唯一根因。
不通过移动r1、改2ms、加缓存/credit或重跑旧checkpoint掩盖失败。B继续默认OFF。

布局16端一致：B=0x72e4、P0=0x72e6、F=0x72e8、D=0x72eb，stride1532/capacity1528。
合法B..F−1前缀48000a00安装前后不变，TXPD地址F/长度327，BODY323/PCM320；只证明本批
软件/描述符布局及内容链路，不回推旧48 00来源，也不证明链接态/类型索引空口唯一owner。
不盲写P0−2、不新增链接态私有头、不RX skip2；F=B既有对照保留，不重复执行。
E310仍309，RF唯一封装/第三方兼容未执行/未闭合，不能凭两板一致宣称标准互通通过。

证据/复现：`artifacts/ws63-audio/source-handoff-hardware-20261119-r1/`中的review/
summary、handoff-review/summary、phase-review、failure-arm-review、layout/boundary-review，
原始control/flash/snapshot-source-handoff-*；软件/构建/冻结记录如前节。执行
`python3 artifacts/ws63-audio/source-handoff-hardware-20261119-r1/seal.py`仅独立读取/分析/
封存，不访问设备。最终5639个输入SHA匹配，input-sha256.json自身SHA-256：
`408e063486a3b3eb0cf887af348f1f70f0622ed978134d03874ecea76246a36d`。

主机5项C/1487工具、两SDK和实际8轮分别验收。正式交付质量、完整周期时间join、逐补零
归因、校准E2E、异常/安全恢复、普通SLE、高格式低时延、正常更新/AUTO、长测与M0～M5
继续未完成；goal ACTIVE，旧失败全保留。


## 2026-11-19：frame0等价算术后的完整Host预算仍失败

3660597a八轮固定A/B已实际执行。A3943/B4157正式=消费，全部原质量/完整周期
chain仍FAIL；G末源代次各1190/1200超3ms，A最大6506/B6567us。小范围guard
墙钟中位G131→103us、T137.5→114us（每组16个末source first4），不能上升为
完整预算/最终时延保证。数据和复现详crypto-identity-cache.md最新节。

当前`source_host_enter/leave`围住借用Host槽的整个callback；`pcm_priority_pass`
在同一回调执行`audio_pcm_endpoint_poll_priority`后同步session refresh/pre-RX/
TX/post-RX/rearm，root BODY RX还发生在它之前。故source job wall不等于
`source_pcm_frame`CPU；`max_callback`还可能包含未标记source的控制回调。
继续保留这两个旧范围及全部失败，不通过移动结束打点制造达标。

已只读核查另一个实际接入点：`audio_entry.c`现有relay线程本就在
`ws63_native_work_wait → kick`之间；公开`audio_submit_before`复制到固定TX池、
允许非ISR任务调用，而实际`platform_transmit`与原生操作仍限定Host任务。这只是
可考虑的应用产生/Host职责拆分边界，不是已经实现或验证的多任务流水线。
下一需把实际源生成完成、public接受、Host完整SDU接受/原生提交分开，核查新旧
代次、STOP取消与退休、同一绝对周期及唯一timer owner；能复用现有relay时
不先增task/PCM队列，不能用旁路日志代替线上SDU或用统计范围变更掩盖等待。

本轮保持320B/10ms、60ms/r1/2ms/credit2/无线不变，无跨板未校准相减。
1445补零、509准入迟拒、943派发晚、21native错并未逐次对应；普通SLE本轮只
构建，RF仍309、唯一封装/第三方/校准E2E/安全恢复/高目标/AUTO及长测仍未完成。

## 2026-11-19：现有relay/Host槽的生产者借用边界

接cab169e7；当前Host仍产生PCM。本小里程碑只为将应用产生接回现有relay建立
实际C所有权边界，尚未启用SDK构建入口或接入endpoint，不宣称完成任务拆分或3ms修复。
`ws63_native_work.c/.h`在隔离的`WS63_AUDIO_PCM_RELAY_SOURCE`下允许configure调用者
在首次kick前登记一个生产者。生产者在原relay任务执行，进入前先占住原pending槽，
返回后才用同一槽enqueue原Host工作；不新增任务、PCM缓存、队列、定时器或Controller入口。

边界是IDLE→PRODUCING→QUEUED→EXECUTING→IDLE。生产者执行时IRQ正常开放：
- 重入kick/configure/再次登记不能复用该槽；通知仍只置已有事件。
- 生产者期间到达的陈旧execute/cancel被拒绝，不得清除pending或执行Host应用逻辑。
- stop在生产者/已排队Host期间仍为BUSY；生产者返回后若disabled或FSM指针改变，
  不enqueue。调用者仍需按原安全退出收尾，不能由该返回值推断PCM/Controller已退休。
- producer_owned查询仅用于当前登记者的任务上下文借用/取消检查，不是父连接、
  安全、会话代次或资源的授权。未改跨端时钟、标准报文、SDU/PCM长度、F/D/MIC、
  缓存/r1/2ms、credit2、无线参数或任何现有原生安全守卫。

实际`work.c`的clang ASan/UBSan/默认LSan测试覆盖：生产者先于enqueue，Host仍在
不同任务执行；IRQ/错误任务、递归、陈旧回调、队列取消、生产者内stop、FSM变化、
重配置及未登记生产者的旧路径。新增测试与原work/source-job/handoff/post-TX四项
合计5/5通过。FSM、事件内核与调度仍为夹具；未执行新SDK、实板或WCET验证。

证据：`artifacts/ws63-audio/relay-source-ownership-20261119-r1/`保存tests/configure/
build日志、source.patch、源码SHA与结果；源码身份以本节所在提交及commit-receipt为准。
重现（只构建/运行主机测试，无烧录/复位）：
```sh
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-relay-source-20261119/build -DCMAKE_C_COMPILER=/usr/bin/clang -DAUDIO_SANITIZERS=ON
cmake --build /tmp/ws63-relay-source-20261119/build --target test_native_relay_source test_native_work test_native_source_jobs test_native_source_handoff test_source_post_tx_cost -j4
ctest --test-dir /tmp/ws63-relay-source-20261119/build -R '^(native_host_work_model|native_actual_source_job_model|native_source_handoff_existing_slot|source_post_TX_owned_IRQ_cost|native_relay_source_single_slot_ownership)$' --output-on-failure
```

接续原预算工作，而非第二份长期计划：正式endpoint接入前必须把产生/公开提交与
Host完整SDU接受/原生提交分开；保持绝对周期、STOP/START代次和旧事件隔离，且不能
让relay产生阻塞已到期的RX/sink/控制。当前work.dirty在未启用submit-drain时仅为
布尔值，不能据它推断唤醒原因；需复用已有理由位或明确Host优先的边界。新计时必须
标明两个任务的真实起止，保留due→Host完成总预算及原Host callback范围，不用截短
打点宣称达标。只有这些接通并构建冻结后才具备新候选硬件就绪条件；当前物理仍为
旧A G301/T305，沿用八轮FAIL及全部M0～M5未完成项，无新增复位、烧录或RF操作。

## 2026-11-19：实际端点/public pool/work 的relay交接实现

接cc4364e6。隔离的`WS63_AUDIO_PCM_RELAY_SOURCE`现已贯穿`audio_entry`登记、
`audio_pcm_endpoint_produce`、纯PCM产生、`audio_submit_before`固定池复制、原work
enqueue和Host优先flush。应用输入仍是320B PCM；本提交不改变BODY/SDU编号、F/D、
MIC、原生退休、credit2、缓存60ms、r1/2ms或无线配置。默认Host产生路径保留。
源产生复用同一inline helper和endpoint_pcm；原pending槽的独占借用覆盖该scratch、
端点计数与一个元数据note。没有新增PCM队列、任务或定时器。

责任分工与取消：
- relay只做纯PCM及公开池提交，不调用Host专用时钟查询、native take、原生TX、
  RX分发或timer API；公开复制后立即可复用scratch。
- Host继续处理控制/安全、原生收发、完整SDU、周期交付、正式回调、sink和唯一
  timer。发送完成结果仍来自安全退休；没有把UNCONFIRMED改成成功。
- 当前work理由位对该隔离模式保留retirement/submit/deadline/control/RX五类，
  包括原CONTROL handoff，不再将布尔dirty误作唤醒原因。CONTROL/RX待处理，或
  上次Host发布的RX/sink目标已到时，relay先让Host执行。该目标只是defer提示，
  不是新的准入、精确r1、调度上界或安全授权；真实执行仍走原完整守卫。
- note保留到实际Host接收；已排队Host被取消后不能覆盖note或重复产生该SDU。
  Host接收时复核parent/stream、单调index、真实producer/submit时间及原scope。
  STOP在产生期间和公开复制后分别由核心状态门槛及原取消路径处理。旧generation
  不产生；START遇到旧未接收note明确失败，不能静默清空。

时间语义v2：SOURCE_JOB_SCOPE只在该模式输出version=2，旧模式仍version=1。
`RELAY_JOB_SAMPLE`关联parent/stream/index/ticket/实际Host post，给出取得借用后
首个TCXO读数至产生/提交完成后的producer_exit；Host enter/exit仍包围原Host
回调。`max_job_us`和3ms门槛仍是绝对due→Host返回，包含产生、排队、IRQ/抢占、
原生工作与交接；另报producer区间及producer退出→Host进入，均为本板时钟。
R1快照另有同身份RELAY记录，原POST/FLUSH记录保留，不以Host较短宣称总预算通过。

测试暴露并修复共用helper的发送侧过期分类：若生成完成已达到原scheduled+100ms，
不调用必然产生generated>=deadline参数错误的公开API，明确记source TIMEOUT。
没有延长期限、重试、重定向SDU或接管过期数据；该attempt标记API未调用，不能
混为公开接受后的TX过期、硬件flush或空口缺失。

实际C组合结果：clang ASan/UBSan/默认LSan下，新增endpoint+public core+work.c
与六项旧/所有权回归合计7/7。覆盖node1/2端点身份、复制后scratch重用、排队取消、
CONTROL/RX/消费到期优先、旧stream、产生中及Host前STOP、实际credit耗尽、保留
READY后再次START和最终RELEASE。注入100ms产生等待+0.5ms Host的模型仍报告
总100.5ms及overrun1，Host区间0.5ms不替代总预算。测试中的时间、FSM、内核、
timer和native transport为夹具，不是实测CPU、Controller指令、两板或时延验收。

SDK回归：当前默认Host路径的加密BODY/node1和普通SLE/node1均构建及既有链接审计
通过，456个冻结源码/头/构建文件未变；这两份构建没有启用relay。固件SHA256：
- build-relay-integration-baseline-node1-20261119-r1：
  b763e6dd77fbc9ce6ddb5b2a19994af94ba8e49b523306e6a3f32e2e1d8b848e
- build-relay-integration-sle-node1-20261119-r1：
  255c42bac3f7537a73ef18cbff116f945b169ddbc6691eea9e8945a1f48e64d1
后者与此前SLE签名镜像相同，仍不是本轮SLE实板结果。命令、SDK/测试日志、源码
冻结、ELF/map/固件和校验结果在relay-endpoint-integration-20261119-r1及上述构建。

硬件就绪复核：本轮没有烧录/复位，最后物理确认仍旧A G301/T305。新relay尚不
是可烧录SDK候选：build_audio/component.cmake还未开放该选择；旧source_job/
post-phase读取器要求generation发生在Host enter后，不能用来通过v2。最小解除
条件是同一版本受控manifest/编译选择、对应call/stack审计及v2端点+producer+
Host身份/区间核验，保留v1和所有旧FAIL；不能仅改UART版本或跳过检查。
接续本小里程碑后直接完成这些接入、两板候选SDK与固定四轮G301/G305/G305/G301
（各端两代3s，40s仅观察）的就绪/实板验证，不追加与此接口无关的纯软件清单。
RF仍309且未改接；它不阻塞具备条件的两板PCM/生命周期测试，唯一空口封装、
第三方、原八轮FAIL、3ms/周期交付、逐补零、校准E2E、安全恢复、高格式/AUTO、
普通SLE实板和长测/M0～M5均继续未完成。

## 2026-11-20：relay SDK、分代计数契约与固定四轮就绪

接5b3854d2的实际端点/work实现，开放精确保留BODY候选的
`--pcm-relay-source`，不开放其他组合。manifest必须relay revision1与source-job
version2一致；旧v1继续原规则。工具验证producer先产生/公开复制、Host随后接收
同一parent/stream/index/ticket/post，实际Host enter/exit仍包住原回调。
R1当前/前次源快照单独关联producer，Host分区不含另一个任务的产生时间；总3ms
仍计算绝对due→Host返回。没有移动标记以缩短总预算。

明确修正新v2的计数作用域：端点END/SOURCE_TIMING/RELAY_SOURCE_SCOPE是生存期
累计，work SOURCE_JOB_SCOPE在每次START重置。新读取器要求恰好两代CYCLE/CYCLE_TIME、
parent一致、单调generation、320B/10ms与时间顺序，分别以增量核对末代work和累计
END；SOURCE_RUN仍只代表末代真实产生区间。拒绝样本独立RELAY_REJECT_PLAN保留原
绝对计划时刻，不把不可用Host查询的due=0改名为有效来源。重复/缺失/冲突/错序
或旧代不接受。旧v1历史`complete_owned_scope=false`及旧质量FAIL均保留，不反向
改写为新v2通过。

最新1502项工具测试及2项实际endpoint/core/work测试通过，后者clang ASan/UBSan/
默认LSan，内核/FSM/时钟/native仍为夹具。两个真正启用relay的SDK与全部链接审计
通过，454份组件源/头/构建文件与构建前冻结一致。两次node1工具审计失败也保存：
r1错误传入无关函数关键字，r2仍查询被链接器移除的旧source_mark，均不是硬件
失败；修正后r3成功，不删除旧结果。最终签名镜像SHA256：
- node1：e35f3f1e58548aa42fbf100c2da6604aaf7d916de9fd89be5497d6112ab1564c
- node2：26b91dfde08859e32508eee3dfa25988e0398ae9eddc8efc0d9be2cf94575c33

两个ELF局部栈审计：producer入口144B、公开submit_before64B、submit内层96B，
work kick32B；不把relay和Host顺序/异任务路径相加，也没有漏算push之后的addi。
relay创建栈4KiB、Host8KiB不变；间接回调/ROM/IRQ上下文仍非完整上界，真实水位待测。
音频组件已分配SRAM输入段137192B，其中可写137164B，不含对齐填充、厂商栈/动态
峰值、EM和任务栈，不是整机RAM预算。

证据：`artifacts/ws63-audio/relay-source-candidate-20261119-r1/`内含最终测试、
两次失败与r3构建命令、源码SHA、两ELF栈审计、persistent-builds.json。临时根分区
不足时构建到/tmp；现已逐文件SHA复制到artifacts，manifest原路径保持不变，
所有失败/成功原始文件也精确归档为relay-candidate-builds.tar.xz，SHA256
48279c9072af06fc1588a1b0e6a35ba0436733fa7e401128ff7422404f5d0a30。
重现使用configs/pcm-body-relay-source.json的arguments加--control-node1或2，
build_audio仅构建，`--artifact-root`仅允许仓库音频artifacts或/tmp子目录；临时产物
必须持久化。archive/hash只证明原始字节完整，不证明硬件或质量成功。

下一立即进行四轮R301/R305/R305/R301，冻结在上述JSON，不另加无关软件测试。
每端两代nominal3s，40s仅观察；先旧E匹配ELF与round08 flash身份做retired-only
13字段预检，再授权应用烧录/nRESET。正常STOP保留→START→RELEASE及资源静止后
才允许快照/下一轮，不能强制清零。保持320B纯PCM、BODY323、F=B+4、D=F+3、MIC4、
60ms缓存/r1/2ms/credit2/无线时隙及原验收器。首事件map/真实安装、标准BODY到正式
任务回调和数字sink、补零/取消/UNKNOWN、TX退休分别报告。RF仍309未改接，因此
唯一线上头/重复封装及跨芯片互通继续未知；不阻塞本次具备条件的两板验证。

## 2026-11-20：3ef92899首轮实板及已证实的Host提前下交

真实执行新relay第1轮G301/T305；严格`periodic_restart_lifecycle_observed=false`，
原四轮立即停止，2/3/4未执行，不重跑刷过。原control-result.json及冻结读取器的
独立重放完全相同。两板首事件/live map、安装/读回和原生BODY/描述符均有证据。
1203产生且公开提交接受；272正式应用内容正确且数字消费，898补零；403次Host
准入迟拒、383次Host派发晚，native错误0，不将它们称作空口丢包。16个有界正式
回调CRC样本与模式独立核对；没有逐次补零结案或RF证明。4段真实首末产生跨度
2.988881..3.020667s，40s仅观察窗口。2个已正式交付尾帧正常DRAIN消费。

TX1066次native提交=编程=退休=取回，全部UNCONFIRMED；公开另137 expired与native
expired0分账。公开1203=1066+137，不等于逐ticket或空口结果证明。末源代次G109/300、
T298/300超3ms，总budget最大5402/6431us；不要把这些600个末代job当成全1203个。
36个Host栈checkpoint有限最大4116/8192，无overflow，不证明完整栈或relay4KiB上界。

严格生命周期观测false具体含T post-TX owner证据缺失。其标准控制、STOP保留/再次
START、最终RELEASE、native/public回收各自直接检查均通过；先保存单独退休审查，
再用匹配本轮ELF与flash元数据做资源-only停核读取，2×13字段全0且CPU恢复，未强制
释放、清零或复位。原false不改，也不借此执行原矩阵第2轮。实际当前固件为R G301/
T305，并非后续修复版本。

发现第一个明确接口不一致：relay在Host之前公开复制PCM，而Host STREAM仍调用
原“产生前取回credit”helper。该helper在credit0时会调用完整`audio_ws63_host_poll`
（session poll+audio_poll），能够实际发送已排队副本。因此随后标记的显式flush
有时已经没有queued数据；G末代300只有30、T只有27完整profile，T first4中后三个
steps0/post-TX全0。它不是硬件缺少头的证据，更不是可通过观测放宽解决的问题。

最小修复只在relay模式移除这个旧预产生pass；默认Host仍原样保留。显式flush继续
正常`audio_session_backend_poll`→有界pre-RX→`audio_backend_poll_tx`→原guarded RX/
sink及重设绝对deadline，普通Host poll继续收退休、处理STOP/security/control/credit。
没有删除Controller生效前守卫、扩大credit/池、改缓存/r1/2ms或无线时隙。公共输入
和F=B+4/D=F+3/BODY323/MIC4不变；P0−2没有新写入。

实际endpoint/core/work测试现在模拟旧collection helper的full-poll副作用，要求
Host导入note后，在显式flush前不能发送或调用旧collection。两实际C回归clang
ASan/UBSan/默认LSan通过。新relay phase/flush显式复用已有owner-v2完整两代窗口
（不是只把旧generation编号视为合法）；新增完整收据/缺失/重复/错parent测试。
1503工具测试通过，旧v1仍原解析。对本FAIL做独立posthoc owner-v2可闭合两个source/
phase身份，但flush仍因partial/steps缺失FAIL；原采集结果不替换。

两修复SDK和全部link审计通过，454组件与构建前一致。旧预产生helper可被移除，
对应链接审计改为实际flush的session刷新、guarded public TX及原service owner退休
调用边界，不保留无效函数来凑符号。新镜像SHA256：
- node1：022eef80d7474a325077e97a2c374fb26a655890cb3657b3674a7f00c7948737
- node2：e419202db46a08b3fc8a267c5219ed5a1a5e19cb37950e87e52c7f6089d7ab58
本节发布时新镜像未实板，`configs/pcm-body-relay-handoff.json`单独冻结H301/H305/
H305/H301，各端两代nominal3s/40s观察。保留原停止矩阵，不将H当成补跑或改判。

证据：relay-source-hardware-20261120-r1的177输入SHA索引
b21d597fb6471a6bf109195a394a28ed0a865c2a828e2e903181d3f6ab4612c7；
readiness-relay-source-20261120-r1保存原计划、停止驱动、独立退休审查和实际终态。
relay-handoff-fix-software-20261120-r1保存修复构建命令/454源码SHA/日志，两个
build-relay-handoff-node*-20261120-r1保存ELF/map/固件/审计。索引只证字节完整，
不代表质量通过。按用户空间整理授权，已将本次两失败构建的精确原始字节存入并
完整复验tar.xz后，删150MB重复展开副本与322MB临时副本，永久r3和所有旧证据保留；
cleanup-receipt.json明确路径/哈希，未清理其他任务。

下一立即执行H新四轮的安全预检/真实两角色验证；若仍有缺失或不安全按原规则停止。
本局部修复不关闭旧两字节错位、EM重叠、TX状态未知、正式交付缺口、RF/互通、
逐补零、物理r1误差、E2E校准、安全恢复、普通SLE、高格式/AUTO及长测/M0～M5。

## 2026-11-20：H就绪编排错误及烧录工具存在性守卫

`readiness-relay-handoff-20261120-r1`未开始H PCM：生成器误读旧R recipe，实际仅
把旧R node2重新烧入305；301在nRESET已assert后，启动外部hisiflash进程失败，因为
原`target/debug/hisiflash`路径已不存在。reset.log证实随后deassert，未开始301编程。
没有H镜像烧入，也没有PCM采集。该目录的错误plan、命令、305成功metadata及301
失败日志全部保留，并用orchestration-error.json解释；不将它计为新H四轮或补跑。
不推断外部工具删除者，也未修改其他会话仓库。

修正共享serial_flash：显式`--flasher`、缺少image/hisiflash/OpenOCD时在映射USB和
复位之前失败，并记录flasher SHA256。三个无设备测试覆盖缺失/不可执行/目录、
缺image以及显式选择和元数据；Popen/USB均为夹具。实际已安装1.0.0-beta.1冻结为
`artifacts/ws63-audio/host-tools-20261120-r1/hisiflash`，SHA256
27d051eeefca072824837f659b84486fae336161c4ed003efc0c3f1e24c906be，
其version和FWPKG info仅离线核查，不是烧录或协议验收。
下一就绪记录使用既有H canonical JSON，必须在任何设备操作前验证arm/build及两
镜像/source与本次454组件冻结一致；不再只检查文件SHA而允许配错固件。原R停止
矩阵和H编排失败均保留。新H候选仍未完成实板验证，goal ACTIVE。

## 2026-11-20：H真正两角色实板、预算与停止边界

固件组件c7d08eb1、编排工具907e2dd2；corrected readiness-r2在设备操作前检查
canonical H配置、454份实际SDK/source/提交、ELF/镜像和冻结flasher SHA一致，
匹配R旧镜像的2×13字段预检全0并恢复CPU。实际执行H1 G301/T305、H2 G305/T301，
每板两代nominal3s，40s只是每轮观察。原3ef92899单轮FAIL及H readiness-r1错误计划/
错误旧R重烧/缺工具失败均保留，没有作为H成功样本或忽略的重试。

| 实板检查 | 实际证据／边界 |
|---|---|
| 来源/接收 | 2414生成，2413公开接受+1 NO_CREDIT；1613正式应用正确并数字消费，765补零；内容/重复/ISR应用回调0 |
| 按角色接收 | H1 G301收到165、T305收到596；H2 G305收到259、T301收到593。是两次有限角色线索，不足以证明板号/角色或干扰的唯一根因 |
| 原生/公开TX | 1972 native接受=编程=退休=Host取回，全部UNCONFIRMED；native expired/cancel0。公开另441 expired，不冒充空口结果；逐ticket全链未证明 |
| 交付失败 | 88 Host准入迟拒、252 Host派发晚、3原生错误；UNKNOWN/每次补零关联仍不完整 |
| STOP/资源 | 31已正式交付尾帧DRAIN、取消/尾过期0；两轮正常STOP关联/START复用/RELEASE，通过4个最终13字段快照，全0、CPU恢复 |
| 实际时间 | 8段源first→last2.989946..3.040969s；不是40s连续PCM，不把并发两端源时长相加当墙钟连续运行 |
| 栈 | 72个Host checkpoint有限最大4116/8192，无overflow；未测relay4KiB实际水位，不是完整IRQ/ROM/异常/加密上界 |
| 标准BODY/布局 | 4端native BODY及TXPD/RXPD、32个正式回调CRC样本校验；P0=B+2、F=B+4、D=F+3、320PCM/323BODY/4MIC/327TXPD、原地址恢复和合法prefix前后不变。只覆盖有界首包/样本，不是唯一空口头或第三方互通 |
| map/安装 | 两轮首事件/前8事件身份与live map观测完整一致、readback无fault；不是全部运行期AUTO或长期map边界验证 |
| 安全上下文 | 4个正常入站加密状态context身份检查通过；不是错误密钥/重放/安全自动恢复验收 |

固定矩阵停止在H2：source_job和post_phase身份/时序均完整，post-TX first4也有效；
T301末代304个源job中303完整flush、1 partial。同端SOURCE_REJECT明确给出generation2/
index54/NO_CREDIT，发生时公开池used2/credits0、未接管新PCM。不能仅由1=1就断言
它对应partial：拒绝的当前SDU仍可能恰逢前一份已排队副本被flush，现有有限记录
没有逐job覆盖。原source_flush观察仍FAIL，原质量FAIL不改，H3/H4未执行。没有为凑
四轮修改验收器或强制回收；实际物理停在H G305/T301，匹配两轮flash metadata。

交接修复的有限证据：H1末代G300/T302全部profiled；H2末代G300/T304中唯一partial
保留。相对旧R“G30/T27完整、其余partial”的提前完整poll问题，实际端点已在显式
flush前保持新副本，不再通过旧credit helper抢先下交。但这不是性能A/B结论，
没有同条件重复足以排除相位/环境；重复角色测试因停止规则未完成。

预算仍FAIL：四端末代合计1201/1206超过due→Host返回3ms，观察最大11107us；
不是全部2414个生存期源的统计。16个accepted native prefix中guard97..143us、copy
41..45us，均有限样本；不能用它们解释整个Host回调。16个post-TX窗口G端wall
268..3083us、T318..2117us，IRQ总时长分别0..1130/0..712us；任务away可能与IRQ重叠。
所采最大IRQ47/46的ELF入口分别dts_osal_gle_isr/dts_osal_ble_isr，IRQ27未定；只定位
入口，不证明哪个内部处理或某次无线事件导致全部迟到，不把残差当纯CPU时间。

本地TX拒绝再按真实计数作用域拆分：SERVICE_REJECT/SDU_RECEIPT在START后重置，
当前日志仅末代。其227次expired=SELECT128+PUBLISH99，和该代CYCLE_TRANSPORT
逐端计数相符；group/clock分类0。仅计数/有界前4样本，不是全生存期逐ticket；
441总公开expired的另外214次不能由这份末代scope归类。receipt/observed超过
已选through属于本地窗口门槛，不等于原100ms应用期限，也不是TXPLD_FLUSH或空口
丢包。下一用既有receipt/select/publish及IRQ/task分项核查T方向的窗口与Host等待。
保留所有fresh parent/security/map/资源检查，不移动r1、2ms、绝对轴、60ms缓存、
credit2或无线参数来消掉失败。

独立复现：relay-handoff-hardware-20261120-r2的review.py用每轮冻结observer模块
重放，结果与原control-result逐字典相同；summarize/layout/transport/boundary/
context/cost/tx_reject脚本核对各自范围。cost的旧Host-only source_prefix读取器
不支持v2，初次失败源码/日志另存；只在只读分析中用已验证v2 jobs+同身份flush
连接首4样本，未修改原结果/业务/验收。
seal.py要求所有正常控制/实际退休/内容/资源等不变量，并显式保留H2 partial与
3/4未执行。2154个输入SHA索引：
750004656d959dc0f8c43408fe8e78942e50dd541ed61f06b1f9e6f307c2df35。
该SHA验证只证明文件字节完整。软测试1506、实际C2、两SDK通过分别属于软件证据，
不覆盖本轮实际失败。所有源/ELF/固件/原UART/合法EM字节/静止快照/失败记录在
artifacts，正式工具与配置在Git。H镜像SHA仍022eef80…/e419202d…，未再次改固件。

该节点使真实纯PCM→公开池→唯一Host flush→BODY/PDU→原生RX→标准身份/重组→
周期交付→正式任务回调→数字sink有可复查的实板数据；仍不能把native opaque
BODY收发当成标准RF唯一封装。E310仍309未改接，F=B前置空间单变量对照未执行；
重复头/互通、逐补零、物理r1误差/校准E2E、持续稳定、安全恢复、普通SLE、高格式/
低时延/AUTO和M0～M5继续未完成，所有原门槛有效。

## 2026-11-20：partial必须来自同一个已返回源任务

接cb39ff68的真实H2缺证据，不能由一个partial和一个NO_CREDIT总数相等关闭问题。
新增仅relay+原flush profile启用的固定4条`ws63_source_partial`（每条不超过72B）及
两个32bit计数；报告用72B静态借用副本，最终SRAM输入段/填充待SDK map核查，不能
只用工作区288B当总增量。它是原work source_jobs的metadata，没有PCM池、额外任务、
定时器、信用或重新发送入口。

`source_flush_finish`在同一个current源任务结束点，重用已经采到的Host exit，保存
parent/stream/index/ticket/post/result/flush_result、due/generated/Host bracket、
steps/mask/valid；first4以后记overflow，不覆盖证据。无新增TCXO读取/热路径打印。
原end marker之后本来还有元数据更新；本次有限复制的额外返回尾开销未实测，不把
marker到指令返回当零成本。cold Host任务读取禁止ISR/错任务及marked活跃任务，
仅退休报告输出SOURCE_PARTIAL_SCOPE/SAMPLE，失败read不修改输出。

新manifest/capture/profile `pcm_source_partial_version=1`显式声明；旧源/旧H缺字段
仍revision0。新独立解析必须先通过v2源生存期/两代窗口，再验证完整partial覆盖、
无overflow、身份/时间顺序、唯一样本、SOURCE_REJECT及RELAY_REJECT_PLAN的同一
代次/index/generated/result/绝对due；不能按slot相邻或总数猜对应。API拒绝必须
无ticket，才可称“没有接管这一次新PCM”；即便这个任务flush了旧副本，也不冒充
当前拒绝SDU下交/发送。已接受任务partial仍使source-flush观察FAIL。第一前缀缺乏
必要分项时也不跳过；overflow或缺记录继续FAIL/UNKNOWN。

SOURCE_FLUSH_SCOPE原version1和`all_jobs_profiled`不改变；新报告另保留
`legacy_observation_pass`，并区分完整记录的拒绝任务与仍缺分项的已接受任务。
新的观测完整不代表交付/预算成功。原H2没有新runtime身份，继续保留partial FAIL、
原四轮的3/4未执行；用新读取器replay四端旧数据得到true/true/true/false不变。
原质量、所有旧FAIL、deadline/r1/2ms/缓存/credit/无线参数及M0～M5不变。

实际C endpoint/core/work测试新增真实public pool两份INFLIGHT占满场景：拒绝索引
逐条与同任务partial记录一致；第5条明确overflow。另验证拒绝时旧queued仍能完整
flush，不把所有拒绝都自动判为partial；以及已接受副本被提前full poll下交的
反例，记录result0/ticket1而不能作为拒绝豁免。原work/source/handoff/IRQ成本及
relay所有权共6项clang ASan/UBSan/默认LSan通过；内核/native/时钟仍为夹具。
Python1510项含缺失/重复/错代/错parent/错计划/overflow/已接受partial反例通过。

证据`artifacts/ws63-audio/relay-partial-witness-20261120-r1/`保存源码SHA/patch、
C/工具日志和旧H重放；提交身份见同目录commit-receipt。尚无新SDK/实板，不据模型
证明硬件记录或消除765补零/441公开过期。接下来复用已有TX frontier，补齐已有
PUBLISH样本中“selected尚有预算，进入native前已超窗且未copy”的准备区间，再
直接构建冻结实板；不将纯软件证明扩展为长期硬件前置阻塞。

## 2026-11-20 输入准备分区：沿用实际BODY提交，不改变策略

已提交的partial逐任务记录见987e1feb；本次另在现有submit_input前后取得两个任务
TCXO样本。布局仍B/P0=B+2/F=B+4/D=F+3，BODY323/PCM320/MIC4，元数据验证后
仍进入同一ws63_tx_submit_owned并执行实时身份、安全、容量、时间及资源检查。
无新增发送入口/池/credit，EM重叠、align4、原地址恢复、失败回滚及退休保护不变。

`SERVICE_TX_PREPARE version=1`只在资源退休后的现有任务出口打印，kind0为前4个
accepted，kind1为前4个rejection。以parent/stream/ticket/slot匹配原native记录；
SELECT等未进入native者明确NO_NATIVE_PUBLICATION_CALL，无时间不得补造。
PUBLISH必须有同一attempt；native前超窗仍原样拒绝。新的pcm_tx_prepare_version
严格0/1，历史缺字段为0，不回填旧样本。selected→input_enter→input_exit→native_enter
拆分墙钟，IRQ restore可被抢占，不能将其当纯CPU、误差上界或已证明的根因。
新增采样自身可能扰动短窗口；硬件固定配置结果单独保存。

实际C测试复用checked-copy的真实适配实现，配置/EM/分配器/时钟/退休为夹具；
composed单元输入317B+3B前缀以适配该夹具320B native上限，不声明正式PCM能力。
覆盖copy前截止、EM源重叠、拒绝时无EM副作用和原资源退休；旧raw路径回归保留。
四项clang ASan/UBSan/default LSan及1513工具通过。源码SHA/日志在
`artifacts/ws63-audio/tx-prepare-observation-20261120-r1/`，提交号见commit-receipt。
尚无本候选SDK/硬件结果；紧接构建与固定四轮硬件，不扩展软件长期前置。

两板SDK补记：840aee0c的两节点构建均通过；新`tx-prepare-link-audit.json`使用
ELF FUNC界限，确认两个输入读钟分别在元数据锁前/IRQ恢复后，随后仍进入同一
owned primitive。只验证调用点顺序，不证明全CFG/pointer或时钟准确性。454组件
文件与提交及两构建快照一致。正式四轮P配方保存固件/ELF/manifest哈希，源3s×2，
40s只为观察窗口。尚未实板，当前物理仍旧H G305/T301。

## 2026-11-20 P四轮准备分区实板：证据闭合，媒体质量仍失败

源码`840aee0c0a938f36d9e8f5b50fe12c99f90c4c17`，冻结配方提交`d3ccc4b6`，
`tools/ws63_audio/configs/pcm-body-tx-prepare.json`的四轮按301/305/305/301全部执行，
没有重跑到成功。两板均16kHz/LE16/mono/320B/10ms，加密BODY323/MIC4/TXPD327，
F=B+4/D=F+3，60ms缓存、原r1/本地2ms、2原生credit及无线参数均保留。每轮每端
两代3s触发源，16段实际first-to-last为2.989944..3.040809s；40s是观察窗口。
这不是长测，也不是标准空口/第三方互通或物理时钟误差校准。

|轮|G/T|G端正式/消费|T端正式/消费|G/T补零|
|---|---|---:|---:|---|
|1|301/305|307|598|282/2|
|2|305/301|363|598|231/2|
|3|305/301|251|569|341/30|
|4|301/305|294|598|300/2|

总4828生成=4825公开接受+3 NO_CREDIT拒绝；3578正式有效交付=实际数字消费，
内容错误/重复/ISR应用回调错误0。1190补零不算成功；不能由上述有限源累计数据推稳态
交付率或把未消费数量全部命名为空口丢失。334准入迟拒、713派发晚、12原生错误
分别保留，未逐帧对应所有UNKNOWN/补零。155公开发送过期不等于native超时；末源
SERVICE scope仅覆盖72(SELECT8/PUBLISH64)，另83不由这些末源scope分类。

4670 native接受=编程=退休=Host取回，全部UNCONFIRMED；native cancel/expired0。
公开4670 UNCONFIRMED+155expired=4825，资源退休不证明空口/对端成功。53 STOP
正式交付尾帧按原轴排空并消费，无尾取消/过期。8端均正常保留通道STOP、再次START及
最终RELEASE，首事件live map/安装readback证据完整；最终每端13资源字段0且CPU恢复。
当前物理为P G301/T305，匹配flash回执与最终状态见readiness-tx-prepare-20261120-r1。

新partial末源scope共1条：第1轮T305 generation2/index226/post2098/ticket0/result-5，
逐次匹配SOURCE_REJECT和RELAY_REJECT_PLAN，分类PUBLIC_REJECTED_NO_NEW_COPY。
旧`all_jobs_profiled/legacy_observation_pass`仍false，新增accepted-job指标不把拒绝算发送
成功。第3轮T301首代index33/106另两次NO_CREDIT有应用拒绝证据，work partial记录
已随新代scope重置，不能宣称该两次flush已逐条关联。旧H第二轮缺证FAIL原样保留。

准备分区45条为末源first4 accepted/reject固定前缀：32 accepted、13 PUBLISH拒绝，
非完整逐包采样。G accepted selected→input最大1295us，input检查/IRQ恢复最大1435us，
后续handoff4..6us；T accepted相应最大893/35/9us，T拒绝最大897/748/774us。
第1轮G301 ticket303的1435us区间与同票GLE IRQ716us、最长任务离开293us相交，
两区间并集1009us；余426us仍非纯CPU上界。另一1310us样本已知并集1006us。
同板同TCXO观测不涉及跨端相减，读钟本身和抢占可能扰动短窗口。不能因计数改变就
宣称这次观测是调度修复；本轮质量全部FAIL，角色相关差异仍待沿Host/投影/原生事件
处理顺序验证。下一使用已有预算模型检查实际准备/唤醒相位，再实施有证据优化；
不移动r1、准入门槛、播放期限或增加credit/缓存来消除失败。

末源2412job/2406超原3ms，max6739us，Host callback max6246us；源→Host预算仍FAIL。
145个有限Host checkpoint max4180/8192、overflow0，不覆盖全部异常/ROM/上下文。
relay4KiB水位仍未测。组件已分配SRAM输入两板均137728B，相对H137192B增536B；
包含新固定标量/partial元数据，不是厂商/堆峰值/EM/任务栈总和。submit_input入口
192B(+16)，owned112B不变，冷报告32B；静态帧不能当全调用链或运行峰值保证。

独立复现：按SDK证据build-driver.py或已提交recipe.arguments运行build_audio两个node；
设备操作沿已有serial_flash.py的显式冻结--flasher，应用分区0x230000，仅301/305；
control_campaign.py --periodic-body-capture --seconds 40 --full-window；每轮先正常退休，
匹配该次ELF/flash metadata调用periodic_native_snapshot.capture(body_restart=True)。
原始命令/冻结来源在readiness-tx-prepare-20261120-r1，不能用新ELF读取旧映像。
结果重放：`python3 artifacts/ws63-audio/tx-prepare-hardware-20261120-r1/summarize.py`
和同目录preparation_review/transport_review等只读脚本；正式reader为已提交的
tx_acceptance_evidence、relay_source_evidence及service_timing_evidence，捕获也冻结副本。
证据索引2444文件，SHA256 `bb5fb2fd09fbe699d2a21d863ba6dac7d98f50c42794cb829289dee8294cf37f`，verify_evidence验证通过；
含旧H原始UART/control-result六个保持不变的锚点。提交身份见同目录commit-receipt。

无RF唯一封装、Hi3322/3372或GT-TE互通结论；没有校准端到端/逐补零/自动安全恢复、
普通SLE新回归、高格式/低时延/AUTO/长测通过。原M0～M5持续ACTIVE。

## 2026-11-20 时钟提供器对照的负结果

ce531133 BODY Controller提供器经8项C/1516工具/两SDK后，只执行P/U G301/T305
两轮，因accepted-prefix reader误要求REFERENCE不存在字段停止，剩余6未执行。
按实际CAPTURE+REFERENCE+CONTROLLER字段修复并独立重放，原FAIL不改。
U有真实TX81/RX8次reference查询拒绝，正常失效关闭；候选不推广，保持P默认。
P/U正式消费834/822、补零350/371，观察不足以证明改善；U T305 maxjob11512us
仍否定原3ms预算。正常27尾帧排空、2136原生资源退休/取回UNCONFIRMED、所有最终
资源0，不证明空口或端到端。原始与修复reader结果/哈希/阶段及跨两代计数范围见
controller-clock-provider.md最新节，2251输入索引。下一仍处理P的source-flush跨目标
及Host到期等待；没有标准容差/物理误差/最坏上界新结论。

## 2026-11-20 单次Host接续：省去已通知工作的relay往返

原P失败的timer已在Host退出前触发、下一Host仍在目标后约1.7ms才进入，是需要区分的
一类等待；另有source-flush跨目标，不能据此解释全部迟到。此前U时钟提供器未改善，
本次使用普通P读钟，显式排除Controller provider，不改变r1/2ms/60ms/credit/PHY。

复用现有native_work单槽与原生functional FIFO。当前用户回调、source_host_leave和
原trace退出之后，若有已通知deadline/control/RX且owner/实例/上下文仍有效，最多发布
一个Host接续；新回调仍走原ws63_audio_control_poll的安全、父连接、STOP、接收等守卫。
接续不执行producer、不调用应用或Controller RX/TX于ISR，不占用新PCM池或任务。
每次普通relay发布仅给一个预算，接续自己不能恢复预算；后续urgent保留原dirty唤醒，
不形成无限Host循环或假称普通SLE公平性已被证明。

原生fsm_event_func_external的已查输入对象确认成功路径经fsm_q_buf_write，未初始化
分支直接取消借用参数。为避免原调用返回前的新发布与旧取消别名，隔离构建把参数改为
单调32bit发布token；native只原样传回，不是Controller指针。token不重置，0无效、
UINT32_MAX拒绝后续发布。旧token的执行/取消均不触碰新pending槽。取消立即发生时
安全回原relay；若不匹配的队列实现同步执行接续，阻止应用递归，报告inline并保留唤醒。
正常默认未启用，不改普通SDK行为。

boot计数HOST_CONTINUATION记录posted/executed/cancelled/queued及重叠原因；不逐帧
print，不把counts当响应上界。实际C模型包含实现本体，可模拟token末值而不导出固件
测试setter；新增端点/公开core/work组合在原生后续回调确认同一PCM不被再生成/发送。
6项sanitizer与1519工具通过；队列/内核/时间/native边界为夹具，不是实板或ROM调度
证明。原ABI及新调用顺序由下一两SDK独立检查，随后直接固定两角色4轮硬件。
证据artifacts/ws63-audio/host-continuation-software-20261120-r1，提交号见回执。

2026-11-20 selected continuation SDK audit correction (before devices)
The first candidate compiled, but its legacy wake call-site audit rejected GCC's
shared trace_post_begin / trace_post_end.part.3. The actual node1 ELF has one
trace_clock in each exact helper, bracketing the original native enqueue; no
extra indirect/allocator call. Audit now accepts this bounded form only after
checking both helper bodies, preserving old direct-clock checks and rejecting
missing/replaced/extra calls. 29 focused tool tests and actual candidate ELF
wake + continuation witnesses pass. This corrects a tooling assumption, not
media quality or queue semantics. Failed build remains at
artifacts/ws63-audio/build-host-continuation-node1-20261120-r1/ and the original
SDK driver/log at host-continuation-sdk-20261120-r1/. No device was accessed.
Two complete SDK builds will use fresh r2 outputs before hardware freezing.

2026-11-20 C candidate hardware freeze
Both r2 SDKs and 71 selected linked audits per image completed. Component
source 455 files matches 08e13410 and both build snapshots. Recipe
tools/ws63_audio/configs/pcm-host-continuation.json freezes G301/G305/G305/G301,
two 3s source streams per board, 40s observation, strict retirement and selected
observers before next attempt. The source contract is unchanged 320B/10ms
ordinary P clock, F=B+4/D=F+3, 60ms buffer, r1/2ms, two native credits.
Node1 signed SHA c8ee25c107c9d486218cb7bf62d6b7107dd67822056ac156dbdc1c940cbb13b1;
node2 0cf45f54febea87c0d7212a1f0939a2c4141e70a8b15b24f2c86a65afa5fce3d.
Build commands/source/failed r1 are preserved in host-continuation-sdk-* under
artifacts/ws63-audio. Before flash use U-installed exact ELF/receipts from
body-controller round2; never interpret old RAM with the new candidate ELF.
No hardware result, RF, temporal bound or promotion yet.

2026-11-20 C bounded Host continuation: all four hardware attempts, not promoted

Source implementation 9762784c9253a7d6c4b4d2d1eabc3a37a03bcd39; selected exact
clock-helper audit 08e134108350ab588e4d74c804f41055cabf63cd; matrix freeze
66fbf27f (full commit in readiness/matrix-plan.json). Both r2 SDKs and link
witnesses passed. Six actual-C ASan/UBSan/default-LSan tests and final 1519
Python tool tests pass separately; kernel/FSM/time fixtures remain fixtures.
The failed first SDK audit is retained, not overwritten or flashed.

Fixed rounds G301/T305, G305/T301, G305/T301, G301/T305 all executed once.
Each endpoint ran two source streams. Sixteen first-to-last generation spans
are 2,989,956..3,037,592us (sum48,024,373us across endpoint streams). This is
finite source evidence, not a 40s or continuous long-run PCM qualification.
40s is each campaign observation window only. The third round reused exactly
the installed role-matching images; others flashed only authorized301/305 app.

| Counter | Preserved P four rounds | C four rounds |
| --- | ---: | ---: |
| Generated | 4828 | 4519 |
| Public accepted | 4825 | 4515 |
| Formal valid PCM = consumed | 3578 | 1984 |
| Zero fills | 1190 | 2739 |
| Public expired | 155 | 2051 |
| Public failed before native acceptance | 0 | 7 |
| Native accepted = programmed = safely retired = Host collected | 4670 | 2457 |
| Host admission late rejects | 334 | 169 |
| Host dispatch late | 713 | 290 |
| Native error descriptors | 12 | 5 |

C also has four public NO_CREDIT refusals (all four have same-task partial /
SOURCE_REJECT identity in the final-stream scopes); valid PCM content errors,
duplicate deliveries and ISR callbacks are0. Public outcomes close separately:
2457UNCONFIRMED+2051expired+7failed=4515. Native expired/cancelled are0; native
resource retirement never implies ACK/air success or peer delivery. Last-stream
scopes classify1005expired and five other refusals (2BUSY/3STALE); these scopes
cannot classify every first-stream failure. Preserve unknowns, no TX bit renaming.

All four normal retained STOP -> START -> final RELEASE lifecycles passed their
strict observer. Thirty-six eligible formally delivered STOP tails were consumed;
no tail cancellation/expiry. Each of eight terminal snapshots has all13 resource
fields0, public credit2 and CPU resumed. Current physical state is C G301/T305,
retired after round4; no lingering build/OpenOCD/flash/campaign process. A sample
of valid RX or content equality does not prove unique standard framing on air.

Cold boot continuation records: posted8409=executed8409, deferred5078, queued/
cancelled/stale/inline-refused/overflow0. Deadline6009, RX1489, control4519 are
overlapping reason counts across both streams/control startup and retirement,
not notification-to-frame latency. Each normal relay publication still permits
at most one tail. Scalar tokens, context checks and normal fallback remained.
Counter integrity is a passed local property; media/response quality remainsFAIL.

The C G source produced2399, T2120; T underproduction is distinct from losses of
already submitted PCM. Last-source2252 jobs include2004 over the original3ms
budget, max12598us (max original Host callback6165us); neither extra FIFO work
nor fewer counted Host late frames establishes improvement. Preserved P versus C
was not concurrent randomized P/C, so do not claim a universal causal mechanism.
This finite result rejects promotion of C; default staysOFF. Next use existing
source/flush/deadline/control-handoff observations on P to distinguish producer
waiting from Host response and pre-native select/publication expiry. Do not
blindly repeat extra full Host passes or priority changes. No deadline, r1,
cache, credit, radio, F/D or payload changes were made to hide this result.

145 finite Host stack checkpoints: max4180/8192, overflow0. Relay4KiB waterline
remains unmeasured. Component allocated SRAM inputs137844B versus P137728B
(+116); not total RAM/heap/Controller EM/task-stack budget. Own frames execute48,
host_continue32, kick48(vsP32), getter32, begin/end clocks16, source_job_report96.
These selected entry frames and watermarks are not whole ROM/IRQ/security bounds.

Artifacts root: artifacts/ws63-audio/host-continuation-hardware-20261120-r1/.
- review.py replays every frozen observer and requires exact original result
  JSON equality; all four original quality FAILs are unchanged.
- summarize.py, transport_review.py, boundary_review.py, context_review.py,
  cost_review.py, layout_review.py, preparation_review.py, tx_reject_review.py,
  continuation_review.py, compare.py preserve scopes/reasons and local timing.
- memory_review.py compares actual allocated inputs/selected frames of P/C ELF.
- seal.py verifies exact counts, safe retirement, source/image identities and
  old P/U original UART/FAIL anchors, then hashes3405 files. Index SHA256:
  1876f51214f43a1efade17712a691a1838fe0361cf0435092b897cecb3388284.
Commands (offline analyses; do not operate devices):
  python3 artifacts/ws63-audio/host-continuation-hardware-20261120-r1/summarize.py
  python3 artifacts/ws63-audio/host-continuation-hardware-20261120-r1/seal.py
Frozen hardware commands/config/device effects are recorded per round in
readiness-host-continuation-20261120-r1/round-driver.py, matrix-plan.json and
round-01..04.json; normal strict retirement is required before any halt/read.
Images/source hashes and signed SHA remain the frozen recipe values above.

M0–M5/high-format/low-latency/AUTO remainACTIVE. Still unproven: per-zero frame
attribution, physical R1/clock error bound, calibrated E2E, RF unique header
owner/F=B comparison/Hi3322-3372 or GT-TE interoperability, all fault/security
recovery, latest complete ordinary SLE, load/long runs. This is not completion.


2026-11-20 relay source/native prefix semantics correction
-------------------------------------------------------
Implementation base: 8f85128ad; firmware source 25495812 / freeze 16ae9259.
This is read-only analysis of the already completed channel-fault two-role
runs, not another hardware campaign or a delivery-policy change. Root free
space is now 230GiB; no active build/device process was found. No raw evidence
or unrelated /tmp RX research was removed in this milestone.

The current source owner is the existing relay slot. It generates and copies
PCM into the public pool BEFORE Host enters. The older source-prefix review
assumed generation inside Host and rejected this valid version2 ordering.
Semantic3 now reuses the existing producers parser and checks exact parent,
stream generation, ticket, post/index/slot and monotonic producer/Host clocks.
Semantic2 remains unchanged. Missing ownership, wrong generations, duplicate
or missing records and time inversions still fail. Unmatched first4 source vs
first4 native accepts remain explicit; no quality/lifecycle gate is relaxed.

Evidence: artifacts/ws63-audio/relay-prefix-audit-20261120-r1/summary.json,
01/02-23121301/23121305.json, audit.py and frozen observer-source/. Selected
UART/build manifest SHA-256 are in each summary board; every observer SHA is
recorded. Reproduce the formal accepted-prefix view, for example:
  python3 tools/ws63_audio/host_failure_evidence.py artifacts/ws63-audio/readiness-channel-fault-20261120-r1/02-23121301.selected.uart.bin --build artifacts/ws63-audio/build-channel-fault-node1-20261120-r1 --parent 1 --source-prefix-budget
The saved audit.py joins remaining bounded samples to existing receipt and
TX frontier observers by exact ticket and source/parent generation. It is an
offline evidence recipe, not a second device entry or a new quality checker.

16 bounded source attempts: 11 exact native accepts and5 exact refusals;
zero unmatched in the combined offline review. These are NOT a random sample
or a full-stream time distribution. Original quality FAILs remain unchanged.
Four refusals are ADAPTER_CLAIM_AFTER_LOAD_CUTOFF / NOT_SUBMITTED. One is
NATIVE_OR_LATER_REFUSAL / WINDOW_PASSED_BY_ENTRY_OBSERVATION. All five return
TIMEOUT, but this is local submission timing, not an air timeout classification.

Local same-board examples (microseconds relative to absolute source due):
  round1 T305 ticket295: generation4149, Host4369, receipt5911, cutoff3466.
  round2 T301 ticket299: generation4076, Host4336, receipt5859, cutoff3315.
  round2 T301 ticket300: generation2031, Host2838, receipt4272, cutoff3348.
  round2 T301 ticket301: generation1767, Host1949, receipt4023, cutoff3351.
  round1 T305 ticket297: generation1189, Host1389, receipt1954, cutoff3378;
    later native entry observation already passed its immutable window.
Thus some jobs are already late before Host, while other failures occur in
Host/publisher stages. These records do not isolate IRQ/CPU/wait costs or
prove all1008 expiries have the same cause. For the11 accepted samples,
due→native publication1984..3296us while due→Host return3234..5875us;
whole Host-return duration is not a source-to-publication service budget.

Existing source phase arithmetic chooses the latest feasible phase (2000us
in these snapshots) within minimum250us/quantum125us, work3000us/handoff500us.
The recorded initial collection slack359us is a declared conditional budget,
not measured WCET or a physical error bound. Next implementation candidate:
select the earliest feasible phase to maximize residual collection AND RX
budget, within the same accepted wire window; keep absolute period, all live
checks, A/R, r1,60ms cache, local2ms gate, credit2 and PHY unchanged. This is
an isolated local generation policy, defaultOFF until tested. Earlier source
generation can increase generation-to-consumption latency; no E2E gain claim.

Validation:6 source-prefix unit tests and1610 tool tests passed. Unit upstream
lifecycle/receipt inputs are modeled; original UART parsing above is separate.
No SDK build, flashing, reset, HIL or RF was performed in this milestone.
M0–M5/high-format/low-latency/AUTO/security/recovery/SLE/long-run goals remain
ACTIVE/incomplete; UNCONFIRMED retirement is not air or peer application success.
