# 真实 START 完成通知延后：隔离覆盖实验

接续180f0575/71bd509c。完整PCM goal保持ACTIVE；本页不是M0～M5验收通过。
正常pending2两角色回归已恢复第二START/STOP/RELEASE，但368次pending查询全部BUSY，
arm/due为0，尚未覆盖早期RX唤醒。原control FAIL、21次APP超条件2ms和9次补零仍保留，
详[pending START记录](pending-start-rx.md)。本实验不代替稳态排障、正常参数更新及业务planner。

## 契约与实现

显式构建参数`--pcm-start-hold-node 2 --pcm-start-hold-us 25000`，依赖pending2、cold2、
timed-restart、guarded entry/channel due及R1观测。两个镜像都声明
`pcm_start_hold_version=1`、同一held-node/duration；node2实际25000us，node1实际0。
未选择时为0，不自动加入能力声明。CLI在创建输出目录前拒绝缺依赖或非1～50000us。

`audio_session_backend.c::start()`先经过原真实响应、parent/generation、native ready、
关联3、双向streaming、无冲突pending及security检查，再进入`start_hold_gate()`。首次
核实就绪后设置一次绝对until；失去就绪时不能完成，恢复后不重置until，每轮原检查
仍重新执行。到until才走原finish→audio_backend_complete；不制造响应，不修改线上
START，不提前改变公开READY，不忙等、不复位、不移动r1或延长原2s操作期限。
原期限到达、parent变化、取消/故障或坏时钟仍为失败，可能被底层引用的资源不强清。

core新增只读`audio_backend_start_snapshot()`：原锁下检查READY、准确START/token/
generation、未完成、无故障/失步，复制原操作deadline、累计accepted/delivered及最多
12槽中的首个queued sequence。错误不改输出，不交付PCM。backend请求真正被派发时
取before，完成调用前取after；两者差覆盖**backend接受该START至完成前**，不等于公开
API返回至完成，也不能把所有增量都归于首次ready之后的25ms。RX仍使用原固定池，
借用及任务回调契约不变，READY pending期间不得应用派发。

`ws63_native_deadline_fire_read()`只在真实Host任务/非ISR读取原锁保护的紧凑历史：
租约generation、最后fire的generation/token/due/time。不读完整relay/kernel统计，
不重编timer、不提供成功替代值。它是最后一次firing快照，不是所有IRQ的完整日志。
pending arm请求数也不等于硬件重编次数；不足证据应标未覆盖。

`CYCLE_START_HOLD version1`随原安全STOP/RELEASE后的冷记录输出，包含原parent、
stream generation、token、ready/until/deadline、polls、before/after计数、首个queued
sequence及紧凑timer结果。没有逐帧打印；失败而未到完整STOP的缺失行不能补造通过。
原`CYCLE_START`/`reference_us`/协议时间语义不变。scope名称指ready到完成的gate，
上述before/after计数基准仍明确是backend接受。所有时间为本机TCXO观察，非物理界。

## 独立验证判据

解析器分别返回`observation_pass`与`early_rx_covered`，不覆盖原control质量判据。
一致性要求完整预期两流、准确版本/parent/代次/token、真实响应≤ready≤until≤完成
<原deadline、until-ready等于实际配置、during-START delivered增量0。companion实际
0且无hold polls。held节点两流都必须额外具有：accepted增量>0、queued sequence、
pending arm/due均>0、当前租约和fire代次一致、token有效、firing位于ready→完成之间，
以及完成后同代次同sequence的正式`CYCLE_SAMPLE`见证，才算本实验早期RX覆盖。
缺timer/见证或没有早到帧只记未覆盖，不把未覆盖当正常PCM验收成功。

记录一致不代表内容/交付率/按时消费通过。held节点启动晚25ms会故意施压/造成APP迟到，
不得拿它与正常基线混作性能优化；继续逐项列正式内容、协议偏差、sink/补零、TX安全
退休/credit和最终资源。原2ms、B60ms、A/R/FT、PHY、载荷/队列及credit数量不变。
既有低时延目标不被本压力夹具取代。无新的LA、时钟校准或E2E上界结论。

## 软件证据与复现

正式源码/测试在`src/application/ws63/ws63_audio/`，构建/配对/独立解析复用
`tools/ws63_audio/{build_audio,pcm_profile,pcm_restart_evidence}.py`；不访问硬件的模型
通过`test_host.py`生成不可变source副本执行。硬件仍使用原serial_flash/control_campaign。
正式命令、源快照、镜像/map/ELF、原始输出及SHA见
`artifacts/ws63-audio/start-hold-evidence-20261107-r1/{proof,index,verification}.json`。

- 最终host-start-hold-20261107-r3：327/327；pool对应r3：328/328，ASan+UBSan。
  两无线角色覆盖READY pending入池、65535/0/1序号、正常到期、第二START代次、暂失就绪、
  parent变化、原期限超时、backend取消故障及坏时钟。timer/service边界为模型。
- r1夹具误选R1宏而未启用source-jobs依赖导致编译失败，完整保留；r2的325项通过是
  中间版本，不能代替包含deadline/第二START用例的最终r3。未放宽生产依赖。
- 冻结原即刻完成策略两个角色均被新BUSY断言检出（预期abort -6），不是硬件结果。
- 正式工具159项通过；缺依赖CLI被拒绝且不创建构建目录。
- 两SDK通过，实际hold相关调用边node1六项/node2七项；所有原PCM审计保留。
  选定OPEN2752B（不含未知间接/ROM/上下文完整界）；组件SRAM输入159724B，比71bd
  增加312B固定观测，非整机RAM。具体函数帧和代码/只读分账见stack-start-hold-node{1,2}。

软件提交时尚未新硬件验收。后续按两角色映射各两段3000ms实际源记录，60s只为捕获窗，
原控制/资源及压力失败均保留；硬件覆盖结果另追加，不能由上述模型或哈希匹配替代。
正常0x25/26更新、新旧在途时间轴、持续供给/Host排队、planner共同预算、自动恢复、
安全负面、普通SLE、1000启停、100恢复、角色长测和物理时延均仍未完成。


## 6eeb1c7b 两角色压力真机失败（保留）

control-start-hold-g{301,305}-20261107-r1均终止，原control/四端两流观察均FAIL。
G301映射在第一START失败；G305映射先完成一流，在第二START失败。held节点均报
`pcm_due_entry code=0xfffffffc`：实际枚举是BUSY(-4)，不是STATE(-3)。之前即时状态
描述曾称状态错误，现以源码枚举和原日志更正。对端因父链退出报service_channel_event。
没有正常最终RELEASE，也没有完整两流覆盖，不把缺失CYCLE行补零或记通过。

根因已可在冻结6eeb源码模型复现：endpoint_due_pass成功处理原生/装配器后调用
正常audio_ws63_host_poll；后者虽完成了原audio_poll，backend仍合法pending START
因而返回BUSY。endpoint把这个等待结果作为错误上报。原endpoint桩只返回audio_poll
的OK；START-hold模型又在service边界以上注入，漏掉该两层组合。新冻结负例仅让
Host桩返回真实pending BUSY，两node均被旧“due返回OK”断言检出，预期abort -6。
这不说明无线/加密故障或需要移动r1。下一修复只让pending due负责RX复制，实际
START推进/完成留给后续原正常Host poll；不能将全部BUSY/其他错误统一改成功。

四端部分END实际提交5/0/305/300，正式0/0/295/298，sink0/0/290/294，补零0/0/1/1。
这不是完整配对统计，配置3000ms不是失败源实际时长；两轮60s仅采集。原TX账总接受/
取回610，装载/安全退休608，另2排队取消；608结果全UNCONFIRMED，不等同RF ACK。
四端最终FAULT_RETIRED均native_retired1、native/RX/TXPD/缓冲/队列0，credit2；该故障
退休不是正常RELEASE成功。最初FAULT_POOLS仍保留在途2项，不能代替最终快照。

证据start-hold-hardware-evidence-20261107-r1原index103/103；partial-index补充原故障
退休、END、TX账和两个BUSY负例，完整配对统计明确null。首版临时补充脚本误读不存在
的completed字段导致KeyError，脚本/日志保留，改为实际tx_queued/inflight/done字段；
未改设备数据或正式验收器。无早期arm/timer/完成后序号覆盖通过结论。设备当前6eeb
G305/node1、T301/node2，源/捕获已终止并故障退休。M0～M5/低时延目标均仍ACTIVE。


## pending due只搬RX的修复候选（软件）

接续ed97013a。endpoint_due_pass在已验证的pending START分支令core_allowed=0，原
channel poll_due的parent/security/radio/terminal/STOP检查、有界装配和公开池复制不变。
该次due不再额外调用audio_ws63_host_poll，正常控制轮继续实际START/原操作期限；
STREAMING分支仍使用原public poll。guard BUSY照旧保留共同elapsed收尾，其他错误
照旧传播，不把未知BUSY改成功。保持pending2/hold1计数及解析语义，source commit区分
此bug修复与原失败；不重解释旧失败或将其缺失行补齐。

真实endpoint/core模型的Host桩现在返回“backend仍pending时BUSY”，不再只返回core
OK。pending due应仅留下已拥有的RX、零正式回调、零额外Host poll；后续正常真实完成
才交付同新代次。两node安全错误仍返回SECURITY并保持零RX/回调。原guard125us计时、
旧代次/取消/原deadline及hold模型继续覆盖。最终默认329/329、大池330/330 ASan+UBSan
通过；恢复旧public-pump策略的两个冻结负例均预期abort -6。不是硬件或射频成功。

软件证据pending-copy-evidence-20261107-r1，主机host-pending-copy[-pool]-20261107-r1，
SDK build-pending-copy-node{1,2}-20261107-r1。SDK和新硬件结果分别核实后记录；构建
使用原25ms held-node2/0ms companion，所有r1/期限/安全/PCM/无线/缓存参数不变。


## b9027f68 压力真机：BUSY修复，timer覆盖仍未通过

control-pending-copy-g{301,305}-20261107-r1两映射已终止。四端实际两次START/STOP及最终
RELEASE事件、fault0/正常wire及最终native/TXPD/缓冲/队列0、credit2均存在，未复现
早期due把pending BUSY判故障。但G301的cold journal第17条canonical线上被
`xo update temp:3,diff:0,xo:0x3083c`插入，解析保持FAIL；其余三端独立观察一致。
不能据端点fault0把完整观察改通过；该轮完整配对统计仍null，原control两轮仍FAIL。

可独立读取的数据面部分合计：正式内容2359＝sink2324＋回调后STOP取消35，补零14、
APP超条件2ms9、内容/重复0；TX接受/装载/安全退休/取回2397相等，全UNCONFIRMED。
每端配置两段3000ms，实际记录的源首末2.969254～2.999365s，60s仅采集。Host峰
3448/3448/3620/3448，非最坏界；不由这些压力样本推断正常性能或物理E2E。

held T305第二流arm6/due3；held T301两流arm1/3、due1/3，均errors0。可是四个held
窗口accepted增量均0，没有完成前入池及随后同sequence的正式回调见证；timer快照
为尚无timer/尚无firing或旧generation1，不构成当前generation2的firing。早期覆盖
仍为false，不能仅凭arm/due>0宣告成功。

源码和冻结模型补查发现另一个确定缺口：正常endpoint poll已经为pending START设置
绝对RX target，随后同一Host轮的service_after_source因phase!=STREAM取消该timer。
该候选确实启用了after-source，而旧pending endpoint模型未编译/调用此尾钩子。
新增冻结模型在future target后调用真实尾钩子，两node均检出arm被取消（预期abort -6）。
这是可复现的软件路径；尚无每次硬件cancel调用栈，不能把全部迟到都归因于此。
下一修复在尾钩子按同一fresh pending查询/当前代次保留或重设原绝对target；无target、
STOP、故障仍取消，不改变普通STREAM源重设、r1/2ms、原期限或队列/credit。

证据pending-copy-hardware-evidence-20261107-r1原index103/103，followup-index另保存
尾钩子负例和正常71bd基线的同SDU复核。基线G301 generation1/seq52/target3635376：
Host enter3635153，AUTH marker3635342→CONTROL_AUTH3637180跨1838us；同目标timer
fire3637100（晚1724us），private决策3637451（晚2075us），正式回调3637844（晚2468us）。
Host已在目标前223us运行，不能称为整段Host入队等待；AUTH点间包含IRQ/抢占/观察，
非鉴权纯CPU成本。其余20个APP超差缺同样完整关联，根因仍UNKNOWN。
既有host_history总观察器还会将归档gen1 history与当前scope gen2硬比，保持其FAIL，
本次仅按同boot/parent/gen/epoch/ordinal/target核对原单记录，未修改正式工具使之通过。

当前b902 G305/node1、T301/node2正常释放，源/捕获终止。M0～M5/低时延、安全/SLE/
更新planner/异常恢复及长测仍未完成。UART输出完整性、归档history工具边界另留待办；
先修实测覆盖所需的尾钩子，再继续稳态Host预算和正常参数切换。


## pending after-source保留绝对RX目标（软件）

接续752a0abe。service_after_source在START+pending+无STOP/故障时调用原
arm_pending_start_receive，fresh核对准确generation及held target；同代次ensure和
同due的native_at原本幂等，不重置token或顺延deadline。查询为空/未就绪仍取消，
STALE/安全/时钟等错误保留；普通STREAM源重设和source-alignment流程不变。尾钩子
只增加原pending查询/arm的次数，不新增队列、源帧、public poll或应用回调。
`DUE_AFTER_SOURCE.rearms`仍只计普通STREAM源重设，新增pending请求由原
`CYCLE_PENDING_RX.arm_requests`计数（API接受，不等于硬件重编程）；不重解释旧数据。

pending endpoint模型现在同时编译真实DUE_AFTER_SOURCE：设置future held target后
经过尾钩子仍保持同一绝对目标；取走后取消；尾部STALE保留错误与原timer所有权，不
强清资源；ZERO额外Host poll/源帧/正式回调，真实完成后才交付。默认333/333、大池
334/334 ASan+UBSan通过。恢复旧尾钩子策略两node均预期abort -6；新ELF审计在旧b902
两镜像均仅拒绝pending_tail_preserves_absolute_target，全部其他所选边仍匹配。

扩大工具回归初次199项有1个ERROR：旧late-complete AST夹具未绑定实际main新用到的
coordinator_revisions，NameError在任何设备操作前发生。只补真实helper到夹具namespace，
未修改生产capture/验收规则；源码原版及r1失败保留，r2 199/199通过。双SDK通过，新增
实际尾钩子调用边使PCM link130/131项全通过，OPEN选定2752B、SRAM输入159724B不变，
仍非完整峰值/整机RAM。signed SHA256：node1
85aca8677341f165edba7f06783057d67b9df4e2f502c6a374b22dcb57857e2c，node2
6238fa4c6bdfd9c815fc0fef2513f190c2beec5cc090984d0c3751a18dfb6712。

证据pending-tail-evidence-20261107-r1，完整模型/工具失败和负例、精确SDK命令、ELF/
map/源快照与审计均保留。此软件阶段无新硬件结果；下一步仍用同25ms压力、两角色
实际arm/firing/入池/完成后序号见证，未覆盖仍false。原BUSY故障和日志插入记录保留，
稳态AUTH墙钟跨度/APP迟到、正常参数更新/业务planner及全部M0～M5目标继续未完成。


## 422cf60f 首轮：实际早期链路局部覆盖与ENABLE失败

两映射control-pending-tail-g{301,305}-20261107-r1均已终止。G301/T305两端完整独立观察
一致，正常第二START/STOP/RELEASE、资源0/credit2；T305第二START实际before/after
accepted299→302、delivered299→299、queued seq325，新timer generation/fire_generation
均2，fire target9715197/fire9715246（该单个本机执行目标晚49us）。backend完成发布观察
9717265，同gen2 seq325正式采样9717883且内容正确；seq326/327也在完成后正式交付。
该流满足既定联合覆盖条件，未提前应用回调。第一流未出现held RX，仍未覆盖；
整个node的early_rx_covered因要求两流均覆盖而保持false，不改判据。

紧凑timer保存最后firing，seq325保存首个queued帧，两者不是同一个SDU目标的因果
证明。本结果只证明同次START内当前代次timer通路与入池/完成后正式交付分别运行，
不是逐帧IRQ触发、RF成功、协议物理r1精度或E2E延迟。原APP超差仍记录。

第一映射部分统计：实际源1199、正式1183＝sink1165＋STOP取消18，补零8、APP超
条件2ms11、内容/重复0；1199TX接受/装载/退休/取回一致且全UNCONFIRMED。源首末
2.969804～3.000177s，60s为采集。不是正常稳态交付率或M5通过。

G305/T301交换映射却在ENABLE（op2）失败：T301 service_channel_poll -7/STALE，
未出现SERVICE_CHANNEL_READY/START，二端source submitted0、timer arm/fired0。
T301最终native_fault=-7/native_retired0，native/TXPD/缓冲/队列0；加密child安装记录
不等于原生媒体完整ready。G305随父链退出fault -3。确切STALE返回边界尚UNKNOWN，
不把它归为尾钩子、空口丢包或已解决的旧故障，也不绕过父连接/时间复核。
完整两映射配对统计保持null，原control均FAIL。不能用第一映射覆盖失败。

证据pending-tail-hardware-evidence-20261107-r1/index105/105，含原始UART、复位/烧录/
镜像清单、逐流/成对独立结果和首版临时冻结脚本失败。首版错误地要求故障前未完整
ready的RX状态观察也必须一致，AssertionError原样保留；修正仅允许记录其false原值，
不改正式解析器、不把失败变成功。下一次同镜像/参数仅正常复位重试交换映射，结果
与本次分开；即使成功也不消除本次ENABLE失败或取得稳定性结论。所有goal仍ACTIVE。


## 同镜像复位重试：保留原失败，补齐另一块板的局部见证

control-pending-tail-g305-20261107-r2仅对已核对同一422cf60f镜像执行正常nRESET，未
重新烧录、改参数或调整r1。两端完整独立观察和正常第二START/STOP/RELEASE、资源账
均一致，未复现上一轮ENABLE STALE；该失败仍保留且根因UNKNOWN，不能据一次重试
声称可靠建立/自动恢复已通过。原control质量仍FAIL，第三方/安全负面/SLE/长测未执行。

T301第一START：accepted0→2、delivered0→0、queued seq11；timer generation/fire均1，
due6519625/fire6519836。本地hold ready6491397，until6516397，backend完成发布观察
6521431，即配置25ms门槛后又过5034us才观察到发布；绝不是精确25ms完成或Host界。
随后正式START callback entry6521504/return6521722，receive_inner入口6521792、同seq11
正式摘要6522048。该流联合覆盖通过，第二流无held RX/新代次firing，保持未覆盖。
受控延后只选择应用node2，在这些映射中均为无线T；设备交换不能替代无线G早期通路
或应用client/server全排列的硬件覆盖。结合首轮T305第二START，两个J-Link各有一条
真实早期通路见证；没有一个held节点在
本轮的两流都满足覆盖，因此整个node early_rx_covered仍false，不修改旧判据。

本轮单独统计（不与失败映射混合平均）：源1201，正式1185＝sink1167＋回调后STOP
取消18，补零8、APP超条件2ms26、内容/重复0。1193 native入队＝6 Host STOP门控＋
2装配STOP取消＋1185正式。队前差额8仍UNKNOWN；8条8001 masked异常数相等不证明
逐帧因果。1201TX接受/装载/安全退休/取回一致，全部UNCONFIRMED，最终池0/credit2。
每端两段配置3000ms，实际源首末2.980023～3.009740s；60s仍仅采集窗。Host峰3448/3448。
本机complete_before→消费回调返回59.731～62.940ms、最大返回tardiness2292us；不是
源生成→sink E2E，也不能把1167全称按时消费。无新GPIO/LA或物理时钟误差校准。

**时间语义纠正/收窄：**旧CYCLE_START.completed_us在finish()成功调用
`audio_backend_complete`后取样，是backend完成的发布观察；此时公开状态仍须由随后
control_poll提交并执行正式START成功回调。它不是公开状态提交的精确时刻，更不是
无线响应时刻。旧hold解析中的before-completion计数截至backend发布前，不能仅靠
该时间比较声称已经核实公开START回调顺序；原始v1日志/判据/结果不改写。

本次另以既有CYCLE_START_HANDLER及RECEIVE_TIME字段核对两个选中见证，语义版本1
的补充分析保存在public-start-witnesses.json：T305 gen2/seq325的正式START回调返回
9717555，RX入口观察9717632（之后77us）；T301 gen1/seq11返回6521722，RX入口观察
6521792（之后70us），摘要又在RX入口之后。两者都是同boot/parent/gen/seq的局部
本机软件顺序，并结合真实core模型的“START成功事件→rx_poll”约束；不是逐帧全量
入口覆盖、物理误差界或IRQ因果证明。reference_us仍为原源生成映射，不挪作这些时刻。

证据pending-tail-repeat-evidence-20261107-r2/index70/70、public-start-index4/4；包含
reset-only复现argv、旧flash回执/镜像哈希引用、原始UART、完整独立账和原r1失败索引。
当前设备422cf60f G305/node1、T301/node2正常静止，所有本轮源/采集均已结束。

接续顺序：先为ENABLE STALE的具体返回点/父时间与原生安装阶段补有界故障证据；
同步细分AUTH真实IRQ排除区间和各native调用的墙钟成本，不删安全复核或用1838us短测
样本冒充最坏界；维护日志插入及归档history工具边界。再以同一预算接正常0x25/26
更新/旧新在途轴和业务planner，继续安全/普通SLE/恢复/启停/角色长测。
完整M0～M5/已批准4MHz AUTO及低时延目标仍ACTIVE，不能以局部覆盖或重试收尾。

接续8c61a517的复核：原ENABLE STALE日志已定位为publication stage2/REFERENCE，
ref123→124，同instant coarse53112/fine120→121，构造前通过、clock/lead未执行；
crypto_consumed1/scheduled0，禁止同身份重试正确。1us变化机制仍UNKNOWN，不放宽
精确guard。证据auth-guard-review-20261107-r1（14/14）；接下来测AUTH IRQ包围区间
与原子调用阶段，详auth-execution-budget.md，完整goal仍ACTIVE。
