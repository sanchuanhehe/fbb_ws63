# 固定相位准入丢弃与同事件编号错误：独立复核及隔离验证

最新结论见文末N2硬件：新样本证实发布到Host取出存在3.947～4.892ms等待，且出现
诊断请求之前及远离控制副本的准入失败。N1相位关联保留，但不是唯一触发条件。

2026-11-07，接续30ms梯度已结束的安全边界。该梯度硬件提交9bc9254f，源码/构建
9821381b；未中断实验、烧录或修改旧UART。当前三文件audio_periodic.c、
ws63_service_channel.c、app/audio_parameter_exercise.c与7a407759逐字节同，具体SHA及
快照在artifacts/ws63-audio/admission-phase-audit-20261107-r1/source及summary。
原.gitignore和20个iso_probe文件未纳入本任务。

## 已复核的直接机制与边界

复用owner-v2、parameter_failure_joins和CYCLE_NATIVE的本地native/RX epoch映射。
只读重放旧八轮60/40，16份selected UART的SHA均等于已保存分析；原632索引完整。
每段约3s源、60s是观察窗。五条LATE_PUSH完整采样如下，单位均为同板TCXO微秒：

| 物理G/缓存/重复/流 | Host提前目标 | 准入晚于目标 | 距＋2ms余量 | 距本板首帧 | 距最近本地控制副本 | 同post LLCP墙钟 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 305/40/1/1 | 719 | 1385 | 615 | 583724 | 4524 | 47 |
| 305/40/1/2 | 669 | 1452 | 548 | 573584 | 4581 | 34 |
| 301/60/1/1 | 903 | 462 | 1538 | 582863 | 3834 | 41 |
| 301/40/1/2 | 705 | 194 | 1806 | 572441 | 3928 | 35 |
| 301/40/2/1 | 702 | 1361 | 639 | 573646 | 4538 | 40 |

push_timed()在now>=delivery即记录LATE_PUSH并返回TIMEOUT，后续＋2ms交付截止点未
用于此准入。这是五帧未进入正式回调的直接软件机制；delivery仍是条件投影，不是
已验证物理r1。不能据此擅改准入到delivery+2ms，或把过期策略变化称为同步修复。
这些post的LLCP仅34～47us，不能归因为已移除的17ms参数打印。例首行Host从3904834
到准入3906938，目标3905553；channel-check-before577us、channel-native-poll1049us
仍是嵌套调用/IRQ/抢占/等待的墙钟，不是纯CPU分解或根因证明。

诊断性主动请求在四个TX返回及四个periodic交付条件成立后，再延迟500000us。
实际本地请求接受在首帧后544880～565000us；最近控制副本是捕获时刻，不是空口
发送时刻。五帧相位接近是待验证关联。现有日志没有同帧原生入队时刻，无法判断
其进入Host前偏晚、Host内部顺序拖晚或时间投影/相位问题，cause继续UNKNOWN。

新的60/30八轮另行重放：8次准入失败，与旧五条不混用；本批首帧后精确范围
573855～592868us（完整八行见summary），
所在post LLCP28～50us。60/30本批错误60、UNKNOWN56，与旧53/51分开。两批C源码
相同不证明运行环境、缓存时长或所有时序相同，也不把关联推广成无线500ms固有故障。

## 底层错误独立分账

旧八轮nativeTX→RX入队UNKNOWN51、原生错误描述符53。完整签名分布0x8001×34、
0x8008×14、0xa000×5，DONE全置位、missing_done0。签名是status & (0x3b3f|0x8000)，
不同于原始状态；36条前四/端的有界错误样本中，11组同轮两端event编号碰撞，G原始
status均0x8081。完整协商wire一致，记录set/group/instant/周期及各端本地owner；
这加强同一协商ISO的归属，但仍不证明两端物理同时异常或同一信道受干扰。

60/30本批为60错误、56UNKNOWN、43条有界样本、13组event编号候选；签名0x8001×39、
0x8008×21，候选G原始status也均0x8081。没有逐SDU对应，描述符与SDU数量不机械相减
或互相命名；未知位不称CRC/MIC/flush。两批都没有错误当组实际信道或完整缺失序列，
不能判固定坏信道、周期故障或连丢长度；就绪map不是错误当组信道。

## 有界接续工作包

1. 增加默认关闭、版本明确的250/500/750ms诊断延时选择。保持正常OPEN、被动协议
   处理、PCM/缓存/无线/相位、r1/2ms、池与credit相同；显式报告配置、实际eligible/
   requested/finished及会话/流身份。默认OFF需以旧镜像逐字节对照；实际请求接受不
   命名空口发送。停止、取消、BUSY重试、超时及新父会话隔离保持。
2. 补同帧入队区间/Host取出/投影/准入的固定值记录，复用已有四条失败存储与退休
   输出。ISR只增加有界时间值，不做应用逻辑；不新增PCM队列、堆或放大credit。
   定义时钟异常、观测溢出与未覆盖，不能让观测问题改变协议结果。正式回调/消费
   仍沿用已有身份和时间记录，不按邻近时间猜配。
3. 固定缓存档，按250/500/750及反序重复、交换物理角色。观察缺口是否随实际请求
   移动；不移动则查源/组/Host定时相位，移动仍需区分控制处理、唤醒和队列机制。
   对观测ON/OFF先核对开销。主动关闭对照另设真实模式，只要求正常OPEN及被动处理，
   不伪造缺失runtime事务通过。
4. 错误当组信道/双向反馈另立ABI审计与有界采样；未确认入口先记录未知，不猜寄存器
   位意义。这条支线不作为20ms、恢复、安全、普通SLE或协议/AUTO工作的长期前置。

20ms梯度与上述实验在设备静止边界协调，保留30/40/60对照，不同时改多个参数。
无论关联是否移动，原软件准入失败、Host迟派发仍交付、错误/UNKNOWN、STOP取消、
播放过期/补零、TX安全退休和credit/资源都分别报告；原FAIL与M0～M5/低时延/长测
要求保持，当前goal ACTIVE。当前未执行250/750或关闭主动请求硬件，不提前报成功。

## 工具与证据

在原parameter_evidence.py上新增--admission-phase，要求已有runtime/timing/retired
观察以及--g-build/--t-build，沿用严格boot输入。只读、不烧录/复位、不改数据或门槛。

```sh
python3 tools/ws63_audio/parameter_evidence.py G_SELECTED_UART T_SELECTED_UART \
  --runtime-exercise --parameter-timing --retired-trace --retired-render \
  --admission-phase --g-build G_BUILD --t-build T_BUILD
```

有界样本未覆盖所有准入决策时明确失败；无准入样本不代表排除控制因素。T不相减
远端G的请求时钟。23项相关工具测试包括epoch别名、错post、错流/时间、漏样本及
无邻近副本仍不排除原因。原始重放/输入SHA/3源快照及脚本在
artifacts/ws63-audio/admission-phase-audit-20261107-r1；index71/71为完整性而非根因
验收。新控制相位/入队观测尚待实现与硬件对照，不把本文件计划当实现完成。

相关工具组合120项本轮通过（仅主机/只读工具），原始日志artifacts/ws63-audio/admission-phase-tools-r3.log，
SHA256 2c915dd794f5a5ac823f500bde183be239714a5424e3b79ff169ebbfa513952e。


## N1：隔离诊断事务相位的软件入口（2026-11-07，接续5245458c）

已实现--iob-diagnostic-phase-ms250/500/750，正式配置phase250/phase500/phase750
复用cache60完整参数。该值是四个TX安全退休、四个periodic交付后到诊断请求可尝试
的等待，不是SDU/ISO事件周期、源首帧偏移或空口发送时刻。BUSY重试不重新武装；
运行事务的原2s期限、资格窗口、OPEN/被动处理和停止取消保持。未实现“关闭主动请求”
模式，不把T被动响应混称全被动对照。

明确未更改audio_periodic.c、ws63_service_channel.c、r1投影、准入规则/本地2ms截止、
PCM、无线时隙、缓存、队列或credit。默认未选该开关仍500ms，bin/sign/fwpkg在两端
分别与已留存cache60逐字节相同。显式选择包括500ms时均记录武装时间（复用poll已有
now，无新增时钟读取），只在现有资源静止后的任务输出头和两条G端arm记录；T端
配置头及0条arm。固定两条私有记录共增加16B静态SRAM；未增加媒体池、任务或ISR打印。
正常协议路径和观测失败分开，不用缺失记录冒充成功。

parameter_evidence的--diagnostic-phase-ms要求选择/两端配置一致，严格匹配本地父会话、
native epoch、流、事务序号，验证arm→eligible的实际差值；在实际源窗口内关联arm、
request/finish，不比较两板未校准时钟。历史无标记模式保持；显式标记未选对应观察
模式时拒绝通过。build/campaign manifest携带typed版本和延时，混合配置拒绝。

验证范围：ASan/UBSan主机模型640B池402/402、1440B池403/403；新增15场景覆盖三个
延时的精确准入边界、BUSY、停止、取消和溢出。相关工具124/124（其中参数25项），
另16对旧60/40及60/30UART只读重放兼容。八次SDK/栈审计均结束exit0；303份C/H/CMake
输入在八构建、两模型及当前源码间一致。两类主机模型、静态审计与SDK构建不等于
250/750硬件验证，更不证明等待原因。完整再现命令在各manifest/result.json和封存
build driver；CLI/config用法见tools/ws63_audio/README.txt及configs/README.md。

证据：artifacts/ws63-audio/diagnostic-phase-software-evidence-20261107-r1/index.json
5556/5556；validation-index.json4/4附最后源窗口边界回归，完整性不等于工程验收。
构建名build-diagnostic-phase-{0,250,500,750}-node{1,2}-20261107-r1；0为默认OFF。
显式配置SRAM164436B/RW164408B，较旧cache60+16B；代码/只读（非SRAM）node1/node2
235744/235882B，各+264B。poll/report入口帧仍64/80B，选定OPEN路径2736B；ROM/间接
调用/IRQ/上下文和其他路径完整峰值仍未知，不能称完整栈安全证明。

| 诊断延时ms | node1签名固件SHA-256 | node2签名固件SHA-256 |
| --- | --- | --- |
| 默认500 | 725848dde25667cc579d91fead761adb2004a0d06c648f6e06c8736af0cbd7f7 | 82c1cf0e730e1d1f047f39d4c233155c7055cbdf7784fbb1b53e995081d60f6e |
| 250 | f882be74c066bbc4d2ccd7ea1670bab2e93ef2d0bf2128c8dfdf8dc66011557c | 6952d969df96acff6cb88c3947513e2a1c5274c5a6032e6f6978b7b9b2e35709 |
| 500 | 3e911a667f409edf0a506c4ae832086fec61748863f79355d912985465575cab | c8dcc5256f336a4f1daece4ad5ef548a315ce4a16e55eb6a842c48f17dd1c0bf |
| 750 | e0dfb821e31f8e5ee15a435e6cee50aad659c38578f843bb967efc692611c155 | b9513f215b133be1708e3495aec1022b6c284a83621d3e9c5dd4a6aff6ae6eda |

后续隔离对照保持cache60：先按250/500/750及反序重复、交换物理G/T，不与20ms梯度
同时改变因素。每轮正式回调、资源静止和真实诊断记录核查后才进行下一轮；原总FAIL
不更改。每段约3s源与60s观察窗继续分列。新同帧原生入队区间/Host取出记录尚未实现，
错误当组实际信道仍未知；相位移动即使成立也只能加强关联。20ms、恢复、安全、SLE、
业务AUTO和正常更新继续待做，M0～M5及低时延目标不变，goal仍ACTIVE。


## N2：同帧入队→Host准入观测（接续f36f8c75，软件阶段）

新增默认关闭--pcm-rx-admission-trace，phase500-rx-chain只在phase500上加此观测。
私有ws63_native_rx在已校验复制及layout capture之后、队列发布前后各读取一次本板
TCXO，记录实际发布区间；Host取出在现有IRQ保护区复用原1440候选的dequeue时钟。
这些不是首次RX中断、RF接收时刻或旧rx_flow.last_queue_us（旧聚合在layout之前）。
Host在既有radio_poll后、投影前的now作为preproject；投影完成至periodic_push前另
读取一次projected_us。因此新增每个有效队列条目两次ISR时钟调用和一次任务时钟调用，
次数有界，不等于已知墙钟最坏上界，仍须同配置观测OFF/ON实测扰动。

只向本次push新捕获、group/父会话/源代次/RXepoch全部匹配的LATE_PUSH样本附加值；
不把后续poll的失败与新队列条目关联。现有四条R1失败槽仍为父生命周期容量，保留
跨停止/重获同步的原拥有者；满则scope明确omitted，不加PCM池、credit、堆或任务。
原生queue仍12槽；新元数据24B/槽=288B，现有R1样本附加72B/条=288B，总静态增576B。
原始零值/倒退时钟保留time_valid=0且计invalid，不能改变准入、回调、取消或资源回收。
所有输出仍在既有资源退休后的任务入口，ISR无printk和应用逻辑。

独立参数工具--rx-admission-trace要求已有--admission-phase、显式phase、匹配两构建。
复用owner2、CYCLE_NATIVE的nativeISO/RX映射及child安装handle/epoch，而非直接比较
两个epoch。逐slot匹配父会话、源代次、RXepoch、ordinal及本次失败，检查时钟有效性、
覆盖及计数；给出发布相对条件目标的关系、queue等待区间、取出至preproject、投影
墙钟和到最终决定的尾段。event、SED计数、air_control、native_base为原始字段，不
推定同步编号就是物理同时。缺覆盖/时钟错仅使观测失败，不改媒体判据；无失败样本
不能排除控制因素，scope仍保留exercised=false。

本实现针对被软件拒收的同帧：它本来就没有后续正式应用回调或sink消费，不能补造
成功时间。成功帧继续用已有按代次/序号关联的正式RX/消费记录。没有原生入队的
UNKNOWN缺口不能靠邻近entry补配；首次IRQ→复制/发布之前的开销、错误当组实际信道
和原生错误逐SDU归属仍未知，底层支线继续独立。

验证：640/1440池ASan+UBSan404/404、405/405；新增真实queue所有权/借用期模型与
真实service失败关联模型，含坏观测时钟不改处理、恰好目标仍拒收、跨越目标、四槽
溢出、新RXepoch隔离及两role。相关工具130/130，其中参数29项，含别名epoch、坏
owner/handle/ordinal、遗漏、坏时钟、跨目标区间及空样本。前r1模型装配预处理错误、
r2缺planner链接、r3模型边界/原始control输入错误均保留在同一软件索引，不删记录；
最终r4通过，不能将模型问题或模型通过写成硬件失败/成功。

四次SDK及静态栈审计均结束exit0；303份输入在四构建、两r4模型及本小里程碑源码
一致。OFF两端bin/sign/fwpkg与N1显式phase500逐字节相同。ON组件SRAM165012B、
RW164984B，比同配置OFF各+576B；代码/只读非SRAMnode1/2为236766/236904B，各+1022B。
receive_descriptor128B、receive_failures80B、退休r1_failure_report128B入口帧不变，
Hostpoll64→80B、rx128→176B；选定OPEN2736B不变。保留间接回调、ROM、IRQ及上下文
未知边界，不能把这些入口帧相加称完整峰值；ON尚无板端栈峰值或观测耗时。

证据artifacts/ws63-audio/rx-admission-software-evidence-20261107-r1/index.json5079/5079，
包括失败/成功模型、四构建、ELF/静态审计、工具、冻结输入及再现命令。
ON固件SHA-256：
- node1: 2c8fe0ca000e753feef669ac1162cfd4d81f8a9446f9c7d291c0326fffd8ce06
- node2: 83b1e4b4fbaa235bdd912840a7eaf4a9633c5fb93f8fd57d0b12b56b995aefa2

当前12轮phase矩阵仍使用已封存N1固件，不因N2改源码而换入新观察器；未打断或重启
正在运行的实验。N2硬件留到设备静止边界，与20ms梯度协调，先有限OFF/ON核查，避免
成为长期前置。未改变任何r1/2ms门槛、无线或缓存；原FAIL、未知状态及M0～M5/新版
低时延目标继续有效。全被动主动请求OFF模式与错误信道采样仍未实现。

接续313c3aab：phase750-rx-chain两个候选也已SDK/静态审计完成，与500ms观测ON相同
303源码/内存/选定OPEN；继承404/405模型非重跑。用于后续相同750ms下的观测OFF/ON，
不改正在运行的12轮N1矩阵。cache20同时准备以避免根因支线长期阻塞梯度。固件哈希、
命令及软件2534索引见receive-cache-gradient.md；此处没有新增硬件通过结论。


## N1硬件隔离对照：十二轮已结束（f36f8c75固件）

先等待旧60/30实验及全部SDK任务真实结束，再执行固定60ms、250/500/750正序及
750/500/250反序，在G305/T301、G301/T305各重复两遍，共12轮/24份板端UART。每轮
两段名义3s源；实际源首末2.988702～3.039522s，60s只是观察窗。实际PCM仍48kHz、
LE24单声道、1440B/10ms/每方向100SDU/s，不是最终5ms双声道目标。正常OPEN、PCM、
cache60、本地r1/2ms、队列/credit及A8/R6保持；全部控制canon和142B实际配置相同，
实际arm→eligible分别精确250/500/750ms，接受请求/完成另记，不冒充空口时刻。
SOURCE_FIRST是本板源起点，用于关联本板事务，不是收到该帧的对端生成时刻。

全部12轮正常控制、两代正式流、参数/计时/退休、credit与资源观察完整，原总结果
仍12个FAIL。9次软件准入样本全部覆盖并均在G侧（两物理G均出现）：

| 诊断延时ms | 准入丢弃数 | 本地首帧→丢弃us | 同一流G请求接受→丢弃us（范围） |
| --- | ---: | ---: | ---: |
| 250 | 2 | 332918～394142 | 26521～97429 |
| 500 | 3 | 572774～604029 | 26136～37915 |
| 750 | 4 | 801561～842738 | 7482～27701 |

所有9帧Host提前197～1008us进入，准入晚268～1815us，但还余185～1732us至本地＋2ms。
最近本地控制副本距丢弃3487～4930us，其中一条是packet副本，其余为terminal副本；
不能一概称事务完成时刻。8条相同post的LLCP墙钟35～45us，另一条508us；均不是
17ms打印，仍不代表纯CPU。全部具体slot/post/代次/目标/请求/副本在summary.admissions。

结论：改变主动诊断延时后，丢弃位置随之移动；样本不再全部位于固定0.57s附近，
加强控制事务/Host相位关联。并非每段都发生，也非严格按延时增量平移（如250ms一条
请求到失败97429us），不能据此认定事务是唯一根因、无线固有周期故障或某函数纯CPU
阻塞。原准入拒收直接机制仍now>=delivery，目标仍条件投影；本批没有同帧原生发布
记录，Host前已偏晚、队列等待、处理顺序或投影问题继续UNKNOWN。N2观测尚未上板。

按阶段分账（每档4轮、8个板端、每端两段有限源；切勿当稳态可靠率）：

| 延时ms | 产生 | 正式有效回调 | 满足本地截止 | 有效数字消费 | 正式后STOP取消 | 补零 | 原生错误 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 250 | 4817 | 4750 | 4526 | 4678 | 72 | 35 | 30 | 29 |
| 500 | 4823 | 4767 | 4456 | 4694 | 73 | 23 | 17 | 17 |
| 750 | 4820 | 4773 | 4547 | 4700 | 73 | 15 | 6 | 4 |

合计14460产生、14290正式内容回调、13529满足本地截止、14072有效sink；761正式交付
超差、73补零、218正式后STOP取消、0正式后播放过期，内容/重复/公开乱序溢出0。
68次private迟派发保留交付，但不改旧超差记录；不能与761机械相加。14445nativeTX全
安全退休UNCONFIRMED，另15公开提交先过期；不能把退休或两端收到数据改判空口成功。
14395nativeRX入队分解为71个Host STOP、1个Host invalid（原因未知，非PCM内容错误）、
9个准入晚、24个assembler STOP及14290正式交付。此候选一PDU/SDU，不能把该数值等式
泛化到分片或将不同层计数机械相减成无线丢包。

53错误DONE全置位、missing_done0，掩码签名8001×30、8008×20、a000×3；50个
nativeTX→RX UNKNOWN尚无逐帧对应。41条有界错误样本出现7组同轮两端event候选，
G原始status均8081。每对READY完整wire相同、ISO set/group/instant及本地owner保留；
仍不证明物理同时异常、共同干扰、反馈依赖或实际错误信道。24个就绪map有10种，
正常自适应未关闭，map不等于错误当组信道；不能据各档错误数量比较优劣或宣称750ms
改善无线。无完整缺失序列，连丢长度/固定坏信道未知，未知位不命名CRC/MIC/flush。

本地complete→consume57.795～64.276ms不是E2E；实际消费tardiness最大5350us，不冒充
两板校准或最终≤30ms目标。正常路径Host栈3432～4004/8192B，未溢出且≤7KiB门槛；
仍不是异常/加密/IRQ/ROM完整峰值证明。资源/公开池使用回0、credit2，未增池。
活动参数copy96次墙钟66～1187us、scope48次15～24us、完整验证121次92～1556us；
调用数含必要重查，均含IRQ/抢占/等待，有限max不作H最坏上界。

硬件证据artifacts/ws63-audio/diagnostic-phase-hardware-evidence-20261107-r1/index.json
878/878；保留12原总FAIL、24原UART/选中SHA、正式回调/资源/owner2独立结果、实际
SSAP/LLCP配置、原生错误、烧录元数据及三个重现driver。六份构建303输入逐项匹配
Gitf36f8c75，镜像哈希见N1表。当前源码后续N2为独立默认关闭开关，未更换本批固件。
原60/40、60/30失败与本批分别保存，不改历史判据。M0～M5、业务AUTO/正常更新、
安全恢复/SLE、校准低时延及长测未完成，goal保持ACTIVE。

下一安全边界继续60/20ms梯度，N2只做有界同相位观测OFF/ON，不以未识别错误位或
未证明等待根因作为长期前置。全被动主动请求OFF对照仍未实现；其观察模式须真实
区分不能伪造缺失runtime事务通过。

## N2硬件：同750ms、60ms缓存的观测OFF/ON（四轮结束）

源码基准4c5dc435，四构建303份C/H/CMake均与该Git快照匹配；不是当前RX入口候选。
先完成60/20梯度及SDK任务，再执行OFF→ON、交换物理G/T，各一次；有限次数不足以
证明观测无扰动或效果。正常OPEN、48kHz LE24单声道1440B/10ms、A8/R6、cache60、
条件r1/本地2ms、池及credit不变，实际142B配置和无线canon均相同。两份新750ms OFF
镜像与N1旧750ms的bin/sign/fwpkg逐字节相同；软件索引1211/1211。

所有四轮正常协商、两段源、诊断事务、正式回调及资源观察完整，原总结果仍四个FAIL。
每段实际源2.988331～3.019563s，60s仅观察窗。两物理G各捕获两条LATE_PUSH，全部
元数据有效、遗漏0；T没有准入失败样本，不把空样本称排除原因。所有四条记录均通过
owner2、CYCLE_NATIVE、父连接、流/RXepoch及实际child handle关联：

| G/流/事件组 | 发布前后us | Host取出us | 条件目标us | 准入决定us | 队列等待us | 投影墙钟us |
| --- | --- | ---: | ---: | ---: | --- | ---: |
| 305/1/62 | 3720136～3720139 | 3724155 | 3724489 | 3724831 | 4016～4019 | 591 |
| 305/1/152 | 4620134～4620136 | 4624083 | 4624494 | 4624691 | 3947～3949 | 149 |
| 301/1/95 | 4049943～4049946 | 4054835 | 4054326 | 4055811 | 4889～4892 | 149 |
| 301/2/409 | 7189933～7189936 | 7193974 | 7194317 | 7194697 | 4038～4041 | 643 |

这些是复制/layout之后的队列发布，不是RF/首次IRQ，也不是通过正式PCM校验的时刻。
四条均在条件目标之前发布；第一条在本板首帧后512644us被拒，而该流G请求接受在
首帧后806373us，故拒收发生于诊断请求之前且无最近本地控制副本。第二条最近副本
早562048us，也不属于靠近事务的样本。**N1相位移动仍是直接实验观察，但不能解释
全部准入丢弃，控制事务不是已证明的唯一根因。** 原历史结果不删除。

G305两条Host进入至取出分别652、631us；投影/尾段另有149～782us墙钟。整个发布至
取出的3.947～4.892ms包含原生中断后剩余处理、通知/relay、Host唤醒和队列/阶段工作
等未知部分，不能全算CPU或Host内部执行。四条均没有正式应用回调/数字消费，不能
补造后续时间；目标仍条件投影，无物理r1误差界。保持now>=delivery拒收及原＋2ms。

分账如下（每列两轮、四板端，各端两段有限源；不是稳态可靠率）：

| 观测 | 产生 | 正式有效回调 | 本地截止内 | 有效消费 | 超本地截止 | 补零 | 正式后STOP取消 | 原生错误 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| OFF | 2407 | 2378 | 2322 | 2342 | 56 | 13 | 36 | 9 | 9 |
| ON | 2406 | 2379 | 2303 | 2342 | 76 | 11 | 37 | 3 | 3 |

两列播放过期、内容错、重复、乱序、overflow均0。原生RX2395/2398分别等于
Host STOP12/12＋push晚1/4＋assembler STOP4/3＋正式2378/2379；迟派发但保留2/4，
它们和超截止计数不能重复相加。nativeTX2404/2401均UNCONFIRMED，另公开提交过期3/5；
资源退休后credit2、各层占用0。公开RX高水位OFF6、ON6～7，容量未变；Host正常采样
峰值OFF3432、ON3432～4004/8192，不是异常/加密全路径完整上界。
本地完整帧→消费57.903～63.432/57.324～66.044ms，不是跨端E2E；消费迟到最大
3877/4267us。不能据两列波动宣称观测改善无线或观察器无扰动。

底层支线本批12错误，签名8001×7、8008×4、a000×1，12条有界样本、3组同event候选。
完整READY wire和本地安装身份匹配，实际错误当组信道仍未知；UNKNOWN12另立，数量
偶合不等于逐SDU对应。未知位不命名CRC/MIC/flush，不推定物理同时异常。

证据：artifacts/ws63-audio/rx-admission-hardware-evidence-20261107-r1/index.json
395/395；summary保存四条完整时间链、全部方向/端点分账、SHA、构建manifest、烧录
记录、原始UART、原FAIL及独立命令；控制软件索引
artifacts/ws63-audio/rx-admission-control-software-evidence-20261107-r1/index.json1211/1211。
复现先按sequence中的flash/campaign命令，退休后使用parameter-independent.json所存
argv（ON附--rx-admission-trace）；只读重放不烧录/复位。误差/覆盖不足仍失败。

下一小步只测试有界Host入口RX准入，放在原held-due之后、批量SSAP/LLCP/auth之前，
全量正常poll仍跟随。保留原父连接、安全、状态、停止栅栏和时间门槛；不将4ms等待
全部归因于入口顺序，也不扩大队列、credit或缓存。该候选独立OFF/ON验证，不能以
它阻塞正常SLE、协议更新、安全/恢复及长期M0～M5工作。全被动对照、实际错误信道、
UNKNOWN逐SDU链和可靠E2E测量仍未完成，goal保持ACTIVE。

## N3软件：默认关闭的有界Host入口准入候选

依据N2中Host入口后仍有631～652us到取出、后续投影跨目标的具体样本，新增独立
--pcm-rx-entry；不是假定整个4ms都可消除。保持原held-due在先，然后仅在附着PCM且
stage8时，经正式session/platform封装调用原ws63_native_iob_poll_budget(1)，再继续
原SSAP、LLCP、auth、channel和全部正常poll。原生队列最多取一条，不新增PCM队列、
任务、池或credit，不改优先级、r1/2ms、无线或60ms缓存。

入口检查Host所属上下文/非ISR及busy，要求ready、media、receiving、timed、owner
active、无queued/inflight操作、parent update、关闭/fault/工作或native stop。
再走既有receive_admission公开异步STOP栅栏；原native callback_gate检查父连接/
child/安全/流代次，真实service RX继续radio/身份/epoch/描述符/时间/容量复核。
入口仅把有界原生记录交给既有assembler，正式PCM应用回调仍由原任务交付，不在ISR
或入口直接执行；收到STOP/取消和错误仍经原生命周期，不强清仍被引用的资源。

固定计数checks/runs/gated/errors/saturated20B（布局实际SRAM增加24B），只在原退休
出口打印RX_ENTRY_SCOPE。计数溢出不阻塞媒体，但独立观察拒绝通过；runs是poll调用数，
不是接收帧数。复用stage5原native RX身份，不增加stage编号；Host-stage v2只描述
身份集合，新的执行顺序由独立typed pcm_rx_entry_version、源码、ELF调用边及实际
历史共同解释，不能仅凭stage版本证明顺序。原held-due及后续控制复核不删除。

模型640/1440池ASan/UBSan405/405、406/406；真实service RX/assembler验证两角色：
同帧先准入再经历4500us建模控制工作仍按原＋2ms交付，保留旧顺序则同门槛拒收。
覆盖queued操作、父更新、本地关闭、busy/ISR/外任务、native错误与计数饱和；底层
队列/IRQ耗时为模型，不将4500us当真实CPU或硬件结果。既有STOP/资源模型继续通过。
143项相关工具通过，检查typed依赖、混用/漏记录、owner和计数异常；不改原FAIL判据。

四次SDK及静态栈审计完成exit0；304份C/H/CMake在四构建、两模型和此候选源码一致。
OFF两端bin/sign/fwpkg与N2观测ON750ms逐字节相同。ON组件SRAM165036B、RW165008B，
比OFF各增加24B；代码/只读非SRAMnode1/2为237253/237381B（增加487/477B）。原control
入口352B、nativepoll80B，新增platform入口32B、session封装尾调用0B；选定OPEN2736B。
ROM/间接回调/IRQ/上下文完整峰值仍未知，不机械相加入口帧。ELF三条实际调用/尾调用
边均存在，但不将这些边当完整CFG支配或墙钟保证。

软件证据artifacts/ws63-audio/rx-entry-software-evidence-20261107-r1/index.json3179/3179；
源码、模型、manifest、ELF/map、静态审计、工具与完整命令均保留。构建
build-rx-entry-{phase750-rx-chain,rx_entry}-node{1,2}-20261107-r1。
ON签名SHA-256：node1 0bae9f740fab8bea1fed242fe807e255ede46666133e22fef2cae9713aa062ba；
node2 3890b9865d0996182e8a50bf89d360bb5832a498964644be203b4ba21d8c5798。
当前仅软件候选，尚不声称准入/交付/时延改进。下一步固定观测ON并仅切换入口OFF/ON，
交替重复和交换物理角色，仍分别报告正式有效/截止/消费、Host准入/派发、底层错误/
UNKNOWN、STOP/补零及资源；可靠E2E、普通SLE、安全/恢复、AUTO/正常更新和长测仍待做。

## 正式只读工具：双端原生错误身份核查

将临时批次汇总中可复用的逻辑纳入既有host_failure_evidence.py，原单板review行为
保持；可选--peer-uart/--peer-build，主输入必须G/node1，peer必须T/node2。先核对
各端完整timed lifecycle/child install、CYCLE_NATIVE的父连接/native ISO epoch和
实际handle，再核对RX_STATUS完整分布及RX_ERROR前四条。RXepoch和nativeepoch分别
处理，不要求两端本地代次相同；原始status与status&0xbb3f签名分开，采样签名计数
不能超过完整分布。两端完整READY wire和map必须相同，方列同event编号候选。

输出明确event回绕/别名未排除、物理同时未证明、逐SDU对应未证明、实际错误信道
为空。READY map不是错误当组信道；空交集不排除共同原因。UNKNOWN继续由独立SDU
账目统计，不由描述符或采样条数推导。此工具只读，不烧录/复位，不改原FAIL；具体
依赖/输入输出/命令见tools/ws63_audio/README.txt。输入清单完整性和来源真实性仍
另核，不以JSON校验通过代替来源认证。

98项相关工具通过，新增6个pair-join测试组覆盖本地异代次、错native/RX别名、父连接、
不完整上游、角色/typed版本、重复boot、坏/不等wire/map、样本超分布及空交集/零错误。
新join测试的上游解析结果为模型；另对32对/64份原始selected UART实际只读重放：
60/40八轮53错误/36样本/11候选，60/30八轮60/43/13，N1十二轮53/41/7，N2四轮12/12/3，
均复现既有数目而非新增硬件结果。未修改设备、固件、日志或旧判据。
证据artifacts/ws63-audio/native-error-pair-replay-20261107-r1/index.json153/153，包含
逐对JSON/命令、原输入SHA、manifest引用、工具/测试快照及再现driver。实际错误当组
信道、双向反馈依赖及缺失SDU逐帧对应仍未知，不阻塞入口对照或后续普通SLE/协议工作。

## 已有Host post时间拆分：不增加固件观测

复用与同一slot已匹配的R1_HOST及owner2检查，在rx_chain输出增加host_post_context。
保存原post/previous_post、enqueue begin/end、previous_exit与entry，并提供带符号的
发布→入口、发布→上次退出、入口→取出区间。当前样本enqueue_end=0原样保留，不
把它当完成时刻；通知合并使当前post无法归属于某一条RX，明确attributable=false。
Host已先进入再被RX中断时可出现负值，不把符号截成0或改变媒体判据。

| N2 G/事件 | 发布后至本次入口us | 入口至取出us | 发布后至上次Host退出us | 本post提交begin至入口us |
| --- | ---: | ---: | ---: | ---: |
| 305/62 | 3364 | 652 | 2329 | 808 |
| 305/152 | 3316 | 631 | 2270 | 800 |
| 301/95 | 3802 | 1087 | 3504 | 85 |
| 301/409 | 3454 | 584 | 3159 | 95 |

这些表明当前入口顺序只占发布→取出的部分；上一个Host调用在发布后仍未退出，但
不是证明它持续运行/独占CPU，也不能从最后退出倒推出中断发生时其具体stage。
提交begin不是提交结束，begin→入口不是本帧被唤醒的完整延迟。保留IRQ、抢占、
合并通知及先前调用内部工作未知项；不能把所有等待统一归因打印、LLCP、relay或CPU。

仅修改只读观察器，无固件/C/时隙/门槛变化；99项相关工具通过，新增正负区间与
未知completion测试。四对N2 UART重新计算均通过，原有395索引和旧JSON未改；新结果
artifacts/ws63-audio/rx-post-context-evidence-20261107-r1/index.json25/25。当前入口
隔离实验继续使用冻结447218f8固件，不因此重启或换包；实际效果待完整矩阵报告。

## N3第七轮：OPEN发布前STALE，保留失败并停止矩阵

447218f8冻结候选按OFF/ON及反序、两物理G/T计划八轮。前六轮正常完成；第七轮
control-rx-entry-e1-g301-20261107-r2（入口ON，G301/T305）未启动PCM。原脚本已在60s
采集结束后退出1，不执行第八轮；正常双流观察器失败及其原始AssertionError均保留，
不能把缺少双流记录解释成零丢包或把故障退休代替正常通过。

同板直接证据：T305的OPEN_PREFLIGHT result0；PRECONSTRUCT_REFERENCE result0，
expected/current reference123、投影coarse52481/fine45。随后PUBLICATION_GUARD stage2
在published0时发现current_ref124，projected coarse仍52481而fine44，返回STALE(-7)，
final_reason4。CHANNEL_BUILD安装1、scheduled0、retained_at_return0、crypto_consumed1。
本机guard要求投影完全一致，且该key/IV identity已消费，原native_channel拒绝本地
同身份重装并进入父连接关闭；本轮未删除或放宽该保护。不是空口缺帧、Host准入丢弃
或2ms门槛问题。G301随后收到父链断开event3/result-3，native START记录security-9；
只比较各板本地事件顺序，不相减未校准的两板时钟确定精确先后。

两端RX_ENTRY_SCOPE runs0，checks/gated分别G34、T30；错误/饱和0。原生RX描述符0、
公开submitted/received0，证明本轮没有执行早期原生poll或PCM数据；但不能据此完全
排除新增门控调用/代码布局的时序扰动，也不能把1us变化未经验证容忍掉后称修复。

两端SERVICE_CHANNEL_FAULT_RETIRED记录native/TX/RX/associated/queued/inflight/
rx_used/TXPD/buffers/tx_queued/tx_inflight/tx_done均0，parent_alive0、owner_fault0；
REARM_RETIRED公开池0、credit2、state=parked。T native_retired0表示未拥有已调度ISO，
不是强行改成成功；其TX_LEDGER valid0/free0是未初始化，不能称两个原生credit已收回。
G native_retired1。正常Host栈采样3224/8192、overflow0；不推广成完整异常峰值上界。
自动重连记录reconnect=not_started，仍是未完成项，不能以复位恢复替代自动恢复验收。

先封存失败artifacts/ws63-audio/rx-entry-open-failure-20261107-r1/index.json59/59，
含原UART/selected、烧录哈希、原驱动退出与状态、失败观察器输出及独立故障账目。
原固件和门槛不改。确认日志故障退休后另用独立last-control sequence只执行尚未运行
的第八个OFF/G301对照，不重试覆盖第七轮。该延续结果与主矩阵分账后再汇总，当前
尚未完成；入口ON不提升为基线，M0～M5/自动恢复/安全/普通SLE/长测保持未完成。

## N3硬件完整尝试记录：八次，七轮PCM＋一次OPEN失败

最后OFF/G301/r2已完成且正常退休；原七轮主sequence/退出1与独立last-control/退出0
均保留，combined为派生清单，不改原状态。源码/冻结固件447218f8，后续工具文档提交
不改C；四构建304份输入与该Git快照匹配。按OFF/ON再ON/OFF、两物理G/T完成计划的
八次尝试：OFF四轮正常PCM，ON三轮正常PCM＋一轮上节OPEN失败。不能把失败轮当
空流成功、从尝试分母移除或补一轮ON替换。正常七轮的原aggregate也均FAIL，1440B
仍是独立正式回调观察，不冒充legacy16bit aggregate或完整M0～M5覆盖。

实际配置继续48kHz LE24单声道1440B/10ms，名义每方向100SDU/s、cache60、750ms主动
诊断、A8/R6、G80/27/14+13、本地r1/2ms，观测ON不变；唯一执行选择为入口OFF/ON。
正常七轮的142B实际配置和无线canon均同。源实际2.988116～3.039101s/段，60s只是
观察窗；失败轮源0，不计进PCM质量统计但单列为建链失败。

| 入口 | 尝试/正常PCM/OPEN失败 | 正式有效回调 | 本地截止内 | 有效消费 | 截止超差 | 补零 | 正式后STOP取消 | 原生错误/UNKNOWN |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| OFF | 4/4/0 | 4757 | 4593 | 4685 | 164 | 25 | 72 | 17/17 |
| ON | 4/3/1 | 3555 | 3442 | 3500 | 113 | 37 | 55 | 32/32 |

表中质量计数只描述各自正常源，数量不同且无线map/环境不是固定不变，不能据此
宣称ON改善/恶化RF，或只以准入丢弃2→1判修复。七轮内容错误、重复、乱序、overflow、
正式后播放过期均0。OFF产生4816=nativeTX4809＋公开过期6＋公开failed1；ON正常产生
3616=nativeTX3612＋公开过期4。公开failed1原因缺逐帧采样，保持未知，不改作成功。
所有nativeTX安全退休结果仍UNCONFIRMED，不等同对端正式交付。

OFF原生RX4792=Host STOP26＋Host invalid1＋push晚2＋assembler STOP6＋正式4757；
ON正常RX3580=Host STOP19＋push晚1＋assembler STOP5＋正式3555。invalid1原因仍未知，
不推为空口损坏。Host迟派发但保留12/6，与截止超差重叠不重复相加。公开正式后STOP
72/55与补零另立。资源退休后公开占用及native/队列/TXPD/缓冲均0、公开credit2，正常
TX高水位2、RX6～7；正常Host峰值OFF3432～3604、ON3432～3476/8192，overflow0。
本地完整帧→消费OFF57.115～66.390、ON57.512～65.679ms，消费迟到最大4155/4192us；
不是源生成→消费E2E或物理r1误差界，不能判低时延通过。

三条准入失败均G305、元数据有效且无遗漏：OFF事件95和409，ON事件406；均早于条件
目标发布，队列等待分别4983～4985、4136～4138、4467～4470us。ON事件406 Host已经
晚目标10us进入，入口至取出116us，但投影后到决定仍1193us墙钟；距＋2ms还506us
仍被原严格准入拒收。其上次Host在发布后4044us才退出，当前入口顺序无法解释或
消除全部等待。该尾段包含IRQ/抢占，不能算纯CPU；未改门槛。三条中两个OFF的相同
post LLCP分别40/35us；ON本次失败早于该post LLCP，无对应已完成LLCP跨度，不能
补造为0耗时。入口ON正常计数runs合计两端均大于0、errors/saturated0，失败OPEN轮
runs0另列；没有ISR应用回调记录。

底层本批49错误，签名8001×23、8008×23、a000×3，25条有界错误样本、3组同event
候选。新正式双端工具逐轮核对本地native/RX代次、child handle、完整READY wire/map
及raw样本与masked分布，复现同3候选。UNKNOWN49另立，数量相等没有逐SDU对应证明；
实际错误信道、物理同时、位含义和反馈链仍未知，不命名CRC/MIC/flush。

证据artifacts/ws63-audio/rx-entry-hardware-evidence-20261107-r1/index.json613/613，
含七轮全部方向/端点、正式内容与资源账目、所有原FAIL、实际源时长、三条完整链、
新旧只读结果/命令、flash哈希、304源码关联及失败59索引；summary.attempted_matrix
明确八次而非“八轮正常”。所有构建/sign哈希见N3软件3179索引，未用新固件替换。
三项参数操作墙钟范围：活动packet复制62～641us、terminal复制10～20us、完整复核
460～1431us，非纯CPU或最坏上界；没有恢复逐字节活动打印。

决策：**入口ON保留为默认关闭的隔离候选，不提升基线，不宣称根因修复。** 当前设备
最终为OFF/G301/T305且正常退休。本支线形成了具体等待证据和有限对照，先收口，避免
成为长期前置；后续优先正常协议更新/业务AUTO、普通SLE、安全、故障回收与自动恢复。
需要继续定位时复用已有post/队列链，针对发布时上个Host调用所在阶段及调度/IRQ做
有限观测，不反复盲改常数/优先级。OPEN精确投影guard失败独立跟踪并保留安全约束。
原FAIL、60/40/30/20梯度、原320B基线及当前低时延目标、M0～M5全部门槛继续有效，
1h/24h、1000启停、100故障恢复、可靠E2E及完整普通SLE仍未验收，goal保持ACTIVE。
