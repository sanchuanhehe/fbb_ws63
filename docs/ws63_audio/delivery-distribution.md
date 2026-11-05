# 周期判定与正式 PCM 回调的全帧偏差，观测 v1

2026-11-06，前序0b5c8401。goal ACTIVE；不改变原M0～M5及stereo5ms/30ms目标。
接续delivery-time-contract.md、receive-budget-timeline.md和due-before-source.md。
这一步补齐原首4条样本不能表示全帧分布的缺口，不修改r1、2ms、准入/派发/播放过期规则、
载荷、无线参数、credit或池容量，不授予业务AUTO执行许可。

## 两个不同的软件边界

| 记录 | 实际读钟/调用位置 | 范围和分母 |
|---|---|---|
| PERIODIC_DEVIATION | `audio_periodic_poll_timed`中原有fresh读钟，做出派发判定后计数 | 当前保留的单个装配epoch，所有派发，包括VALID/INVALID/LOST；等于RX_R1_SCOPE.dispatches |
| APP_RX_DEVIATION | `received_inner`通过callback_context后已有的callback_at读钟 | endpoint生命周期内，正式应用回调中通过原PCM内容/长度/身份验证的全部帧；等于同一END.received，重复仍沿原账另报 |

应用观察位于回调**内部**，不是core调用前时刻；包含函数入口/context检查至读钟的成本和可能
的抢占，仍不是精确入口的硬实时误差界。计数在验证后更新，但使用入口侧已捕获的时刻，
不把验证结束时间挪作入口。不额外读钟。内容失败不加入有效PCM分布，仍保留原bad_samples/
END.bad及整体失败。有效PCM的时间信息不可用/倒退则计invalid，不能从分母删除。

每个观察减去**各自SDU的本地执行target**。target由条件latest投影给出，不是已验证的物理r1；
协议tick/fine、earliest/latest、mapping/schedule epoch仍由原每SDU元数据保存，reference_us
继续只表示已校准源生成时刻。新计数不改写这些字段。无物理误差界就不据此判断标准精确r1
符合性、跨端100ms/30ms或源/无线漂移；physical_bound_verified固定0。

## 固定容量、所有权与版本

同一`audio_delivery_distribution_observe`实现供周期层和PCM端点复用，纯本机整数统计，无
分配、载荷复制、设备访问、等待、打印或额外队列。各自已有串行任务所有者独立更新。
周期统计跟随assembler init清零、STOP后保留当前epoch；**不冒称包括已被新init替代的旧epoch**。
旧epoch的原因累计账继续保留。应用统计随endpoint初始化清零，并随原两份退休报告完整复制；
first/last generation和最大值对应generation/16bit序号均保留，不能把多代历史最大值归给新会话。

样本精确分为invalid、early及8个非负偏差桶：0、1～249、250～499、500～999、1000～1999、
2000～3999、4000～7999、≥8000us。另有cutoff次数，按每个SDU的实际cutoff而非桶边界判断；
cutoff是非负样本子集，不另加到分母。桶边界是工程观测范围，不是标准容差。
min/max只含非负且有效时间信息的样本，最大值保留原target/observed及身份；空范围全0。
32bit样本满后冻结、saturated=1，不能回绕成小数或继续声称完整覆盖。没有sum和浮点均值，
也不从有限最大值推导WCET或未知Host/时钟界。

`pcm_delivery_distribution_version=1`在新receive-budget构建和成对campaign中声明；缺失按旧0。
版本必须成对且严格整型，必须有receive-budget。旧固件/manifest/原失败重放仍走旧0；
版本0却出现新行拒绝。周期行仅在receive-budget报告，不能污染其它服务配置的旧0记录。
正常静止后quiet输出两行，原失败样本/原因/源时长/资源与正式内容判据保留，不逐帧打印。

离线`delivery_distribution_observation`独立检查字段/范围/身份、桶分账、min/max与最大值身份、
周期epoch及dispatch计数、应用有效PCM计数，不强制cutoff为0来放行观测完整性；
complete_local_observations与full_acceptance分开，后者固定false。有invalid/early/saturated
不会悄悄当全部时间观察完整。业务planner的可靠界/执行许可不由新分布填入。

## 验证与接续

模型复用原r1准入/恰好target/cutoff、不完整、连续迟到、慢回调、clock错误/倒退、停止/重建/
旧事件/所有权和credit对账。新增桶边界/uint64极值/uint32饱和、所有周期回调计数对应，
及真实core+PCM端点模型：两个内容有效帧的私有判定都早于cutoff，但正式回调因慢前帧
均超cutoff；仍按原剩余播放预算处理，不挪后播放轴。无有效元数据及坏PCM分别保留旧失败。
10/20ms、两角色、−500/0/+500ppm的每轮450秒是模型时间，不是真机长测。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_pcm_profile test_control test_wake_budget_evidence
python3 tools/ws63_audio/service_timing_evidence.py delivery-distribution RUN/23121301.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
```

以上均不访问设备，依赖Python3和已有主机/SDK工具。实际SDK argv/cwd和ELF/map/固件及
源码快照写入独立artifacts目录。下一步先核对最终SDK函数与内存/栈，再两板交换角色用
同代次/序号旁路验证完整本地分布；没有仪器误差说明则不从两板TCXO相减得到E2E。
之后继续更长实际源、正常软件启停/故障恢复、安全/SLE和业务初选/协商/正常更新，
不能用持续新增探针替代完整协议及长期验收。

早期node1-r1保留为**未烧录的开发候选**：它采core调用前时刻，不能冒称实际应用入口，
虽然其主机/构建通过也不选为本里程碑最终固件。最终版本复用端点内部已有读钟，删除该
core探针及其额外stats/读钟；早期源码/模型/固件原样保留，不改写为最终验证。

## 最终软件证据（尚未烧录）

- `host-delivery-distribution-20261106-r3`默认232/232，pool-r3为233/233，ASan+UBSan通过。
  261份模型源码文件与本里程碑一致；r1/r2保留为开发时core调用前观察版本，不挪用为最终结果。
  新增实际端点断言覆盖450秒/档模型中的全部有效PCM，不只首4条，所有桶总数精确对账。
- `distribution-tools-20261106-r2.log`193项通过。新增8组反例测试包括缺失/重复/错owner/坏
  分账/未知元数据/错误极值/范围/作用域/混合代次/版本声明及CLI原始输入哈希。
- SDK串行构建node1-r2、node2-r1成功，清单531/531及469/469匹配，各258份C/H与定稿
  逐字节一致。signed SHA256分别为
  `50c168c5020c2318d7d2d50d17f7841fc8d565a98ad8eda71bd37f8fcfdd9b3e`、
  `6c3bc279478049fe33840de4fc0b906db8f734fedebe0058f7abead1c094e4e8`。
- 最终ELF真实FUNC边界内，恰有周期poll和端点received调用共用统计函数；不是另一个同名
  SSAP received或反汇编数据区。端点原TCXO调用在统计调用之前，core/audio_poll未增加
  调用前探针。helper无直接外调/未知间接调用；这些调用证据不是完整控制流/时间上界证明。
- 组件SRAM输入149169B、RW149141B，相比52384ddb增416B：单个assembler104B及
  活动endpoint/原两份退休快照各104B。公开audio_stats/PCM池和逐帧读钟未增加。
  代码/RO196371/196493B另账，不含厂商栈/对齐/动态资源/任务栈/Controller EM。
  OPEN/构造选定2720/2880B不变；helper32B、periodic64B、实际端点received96B、冷报告
  printer128B均是局部入口，不机械相加成完整峰值，ROM/IRQ/上下文仍未知，硬件水位待测。

精确函数/调用/内存分账及源校验见
`artifacts/ws63-audio/distribution-software-summary-20261106-r1.json`，完整索引在
`delivery-distribution-evidence-20261106-r1/index.json`，提交后receipt记录实际源码号。
本软件里程碑没有烧录/复位，设备仍上轮G301/T305 OFF、正常静止；下一步两映射验证。

## ef9f1797 两板与角色交换：实际硬件结果

两端使用上节最终固件，4次应用区烧录/复位均退出0、signed哈希与清单匹配；未操作GPIO、
逻辑分析仪或音频外设。先G301/T305，再G305/T301，均正常STOP/RELEASE，第二轮结束后设备
保持G305/T301、正常静止。原control-result **FAIL/exit1**及各层原账/失败完整保留。

| 本机接收端 | 周期判定偏差min/max us | 周期cutoff次数/全部判定 | 正式内容有效回调偏差min/max us | 应用观察cutoff次数/全部有效回调 |
|---|---:|---:|---:|---:|
| G301 | 294/1792 | 0/296 | 678/2330 | 30/296 |
| T305 | 229/1764 | 0/300 | 1386/2146 | 3/300 |
| G305 | 225/1906 | 0/297 | 594/2369 | 33/297 |
| T301 | 103/1734 | 0/299 | 572/2112 | 1/299 |

四端完整计数均与各自RX_R1_SCOPE/END.received对齐，invalid/early/saturated均0。
全部桶保存在对应`.delivery-distribution-SERIAL.json`及`.runtime-budget.json`。
两个分布的样本范围恰好在这些单epoch轮次一致；不能推广到恢复/多epoch。
**周期层零迟派发不等于正式应用观察在2ms内**。这里67个回调cutoff超差仍是内容有效交付，
时间超差独立保留；没有改为“空口没收到”，也没有将它们从时间指标分母移除或宣布标准允许。
缺乏统一标准容差和可靠投影误差界，2ms仍是本机工程标尺，不自动变成标准符合性结论。

G301轮T305的最大周期与应用观察恰好属于同代次/seq267、同target6129623us，二者实际
观测间隔为382us；G301两种最大值属于不同seq143/297，不能相减最大值来推断该帧排队。
G301轮首4正式样本的周期判定→回调内部观察分别1069/1153/1066/1203us，T305分别
1167/1170/1140/1228us。它们不是全帧Host交接分布或纯CPU成本，含原安全检查、公开准入/
复制、Host/session及core顺序处理、可能的抢占；不能先归因某一函数。

已只读核对接续源码：periodic的deliver进入session backend received后执行原security_ready
及audio_backend_receive；endpoint due pass随后走audio_ws63_host_poll，其中session控制/
security检查在audio_poll之前，core仍按control→radio→tx→rx→sink→playout执行。
这些保护不能为降时延删除；`tx_poll`还交错完成、credit返还、失败通知和新下交，直接把
整个tx_poll挪到RX之后会改变故障/回调顺序，尚无证据允许。下一优化须用同帧目标/观察
拆分并保持STOP/安全/完成优先约束，不因私有派发计数为0就略过正式交接。

| 轮次 | 正式有效RX G/T | 有效数字消费 G/T | 原生RX状态错误 G/T | 补零 G/T |
|---|---:|---:|---:|---:|
| G301/T305 | 296/300 | 292/296 | 3/0 | 2/0 |
| G305/T301 | 297/299 | 292/295 | 3/1 | 3/1 |

合计1192帧正式有效PCM、1175帧有效数字消费；内容错、重复、乱序、公开溢出和ISR应用回调
在本次两短轮均0，不能称99.9%或完整质量通过。端点与core/Controller的单位及取消尾部独立：
原生TX两轮G300/T303和G300/T304，共1207个accepted/programmed/retired/collected对账；
所列公开池/queued/inflight/DONE/RX/TXPD/buffer均正常0、credit2。结果均UNCONFIRMED，
资源退休不是空口ACK或对端接收。所有17个回调后取消与RX−有效消费差额保留。
本轮没有新的异常恢复、加密负面、普通SLE或1000次启停/1小时/24小时验收。

源配置每轮3秒；实际首末生成跨度依G301/T305/G305/T301为2990189/3018806/2990113/
3028674us。观察45.178552/45.011414秒不算源持续时间。source job最大2824/2600/3248/
3192us，overrun0/0/12/2；整source callback最大2982/2840/3251/3130us是另一包围。
新的14次反例继续否定旧3ms声明，不将3248us加余量后冒称已证明上界，business v4仍
TIMING_UNKNOWN/execute0。helper纯统计有新增成本，但这两轮不是其开/关因果对照，
也不能把全部调度/原生错误归因它。

软件完成→core消费决策本机范围G30160124～60949us、T30559378～61694us、G30560093～
60945us、T30160226～61200us。完整sink返回另有原CONSUME_RETURN账；上述数值不等于
全帧sink完成或跨端E2E。阶段Host峰均3400/8192B、overflow0，仅这些正常短测，不证明
全部ROM/IRQ/安全/异常峰值；未新增校准/外部波形，100ms/30ms目标仍未验收。

原始目录为`artifacts/ws63-audio/control-delivery-distribution-g301-20261106-r1`及g305对应目录。
独立汇总`distribution-hardware-summary-20261106-r1.json`引用正式phy/layered、全帧分布、
runtime-time、receive-budget、periodic-causes和runtime-budget结果；冻结索引及复现argv在
`delivery-distribution-hardware-evidence-20261106-r1/`，提交后receipt关联真实源码号。
新增工具也对旧before-source G301 version0原轮独立重放通过，原文件未改写，见
`distribution-legacy-replay-20261106-r1.json`。全部观测完整性通过仍不改变原整体FAIL。

下一步：保持本轮有界统计和对照，核实同帧交接/重复处理及任务等待，再实施有依据的优化；
同时推进可复现的更长实际源窗口与正常软件启停/恢复。可靠Host/时钟/持有界、实际多SDU和
业务驱动初选/0x25-26更新仍未闭合，原M0～M5/stereo5ms/30ms保持ACTIVE。

## 版本化的实际源窗口，接续60秒隔离候选

2026-11-06，前序4965abb2。继续保留原3秒/45秒对照。源码/最终ELF只读核查显示安全查询
是原Host链表查找和状态读取，尚无同帧证据把交接约1ms全部归因它；不删除安全检查或贸然
重排交错完成/错误/新下交的tx_poll。为推进持续供给和停止回收，先纠正工具层人为固定3秒的
实验范围：固件已有1000～86400000ms源时长参数，service-timing驱动和成对校验却只允许3000。
这不是无线SDU/PDU或组周期能力，扩大源窗口不应改变它们。

新增`pcm_service_duration_version=1`，复用`--pcm-duration-ms`，要求明确3000～86400000ms、
10ms整数单位。缺失/0维持旧3秒；两端版本、实际请求时长必须严格匹配，bool/float/string/
未知版本/非法范围拒绝。服务格式、checked copy、first1、保护/配置、故障与GPIO混用限制
继续保留。新revision并不表示已完成24小时硬件验收，也不是放开恢复/重配置路径。

源代码逐项核查：SOURCE_DURATION_US在乘1000之前转uint64；生成按绝对周期逐帧重装
短timer，不一次等待完整24小时。control stage8已将源时长加入自身deadline，公开STOP/RELEASE
的2秒保护不随源窗口扩大。各固定观察环/首4样本容量不变；32bit计数与原拒绝饱和保护不删。
真实RF/TCXO/事件序号回绕及全部异常路径仍须单独验收，不能据这些算术检查宣称长期稳定。

campaign复用已存在的`capture_budget_ms`，必须覆盖请求窗口加15秒采集准备/清理余量，否则
在复位前拒绝。它是采集工程余量，不是连接成功/停止时延保证。60秒候选计划采集100秒，
源实际首末、关闭时刻、生成/提交/消费/丢弃和资源独立报告；提前故障不能凭配置60000或
观察100秒算持续60秒。若接收错误仍发生，保留全部失败，不靠延长窗口稀释或平均掉。

本里程碑没有修改组件C/H、无线协商、r1、2ms门槛、缓存、队列、credit或优先级；
只扩展有版本的构建/采集合同，后续镜像只把源结束常量改为60000ms。沿用ef9f1797最终
模型的261份组件源码逐字节匹配及既有两角色/10和20ms/漂移/450秒模型，未重复冒称新
主机测试；新测试覆盖版本和端点时长/捕获预算边界。新的SDK、固件及真机结果另行记录。

复现既有SDK driver-command.json的argv，将新目录名及`--pcm-duration-ms 60000`替换后串行
构建两角色；build不操作设备。烧录仍用serial_flash.py，100秒采集用既有control_campaign.py
并传两个绝对build路径、相应client-serial、`--seconds 100 --full-window`，会复位授权两板。
不得修改旧manifest来让旧固件冒充长源。正式观察器/判据及原失败不改写。

### 60秒候选的软件核验

工具`service-duration-tools-20261106-r2.log`197项通过；原g305全帧分布轮用新工具重放
observation_pass=true/full_acceptance=false，原UART/判据未改。组件261份源码与已通过
232/233 ASan+UBSan模型的最终快照匹配，复用已有450秒端点模型，未声称新硬件长测。

两SDK分别为`build-service-duration60-node1/node2-20261106-r1`，串行成功；清单470/470、
469/469文件哈希匹配，各258份C/H与ef9f1797组件源一致。两ELF的真实FUNC
audio_pcm_endpoint_duration_ms分别位于0x25b414/0x25b48c，均执行`l.li a0,0xea60; ret`
返回60000，最终raw镜像唯一duration marker也是60000；不只检查请求manifest。
signed SHA256：node1 `05b12dcc87f94359361ffad3dece333d2ee95797c3497214b1177eef6c90a243`；
node2 `7626f5e4a19487e6d1351abddd7b5bae453e97d0a78464196821a5c82badd5bd`。

组件SRAM149169B/RW149141B、所选OPEN2720/构造2880B保持相同；代码/RO196372/196494B，
比3秒候选各多1B。不据这些有限静态路径推完整栈或长期资源上界，厂商/堆/栈/EM另账。
软件冻结索引在`service-duration-evidence-20261106-r1/index.json`，提交后receipt记录本机
源码号；此软件阶段未烧录/复位。下一步按G305/T301、交换G301/T305分别执行60秒源，
记录完整实际运行/全帧分布/供给/停止和资源；失败提前退出照实保留。

### 615a8c6a：两映射60秒源、100秒观察的实际结果

4次烧录/复位退出均0、signed哈希与上节匹配。先G305/T301，再G301/T305；正常STOP/RELEASE，
当前G301/T305保持正常静止，无本轮采集/烧录运行。未操作GPIO/逻辑分析仪/音频外设。
两次原control-result均保持FAIL/exit1，新的观察完整性通过没有改写整体结论。

| 接收端 | 正式有效RX / 对端原生接受SDU | 整段会话比例 | 有效数字消费 | 原生RX状态错误 | 周期Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
| G305 | 5963/6003 | 99.3337% | 5958 | 32 | 4 | 37 |
| T301 | 5958/6000 | 99.3000% | 5954 | 42 | 0 | 42 |
| G301 | 5973/6003 | 99.5002% | 5968 | 26 | 0 | 26 |
| T305 | 5981/6000 | 99.6833% | 5977 | 14 | 5 | 19 |

分母是本轮对端实际原生接受的完整SDU，含启停尾部；不是预先裁出的稳态窗口或已校准的
按期限交付率。每方向原始分子/分母都保留，不用合并平均数宣布99.9%通过。合计正式23875/
有效数字消费23857，回调后取消18；内容错、正式重复/乱序、公开溢出及ISR应用回调均0。
114个原生错误、9个周期迟派发、124个补零口径不同，不能相加为丢包总数或定位为RF CRC。
完全缺失或其位置缺证据时仍UNKNOWN；5个T305周期失败仅留首4现场，遗漏第5现场不丢总数。

| 本机观察，单位us | 周期偏差min/max | 周期cutoff/判定数 | 正式回调偏差min/max | 应用cutoff/有效回调数 |
|---|---:|---:|---:|---:|
| G305 | 190/2127 | 4/5967 | 566/2583 | 273/5963 |
| T301 | 0/1904 | 0/5958 | 449/2152 | 18/5958 |
| G301 | 189/1961 | 0/5973 | 556/2660 | 202/5973 |
| T305 | 163/2095 | 5/5986 | 542/2375 | 231/5981 |

四端invalid/early/saturated均0，范围和两套不同分母分别对账，完整桶在原JSON。
724个有效回调仍超本地cutoff，不能因私有周期0迟到而忽略；本地target还是条件latest，
没有统一标准2ms容差或新物理误差界。本次没有外部波形/校准，不能验证跨端100ms或30ms。

| 实际源（G/T），单位us | 首末生成跨度 | 首次生成至观察关闭 | 生成/公开提交数 |
|---|---:|---:|---:|
| G305 | 59990195 | 60000016 | 6000 |
| T301 | 60029461 | 60047073 | 6004 |
| G301 | 59989976 | 59999972 | 6000 |
| T305 | 60018874 | 60026516 | 6003 |

各源first_index0、last_index=generated−1、clock_errors/skip/reject均0；T以收到正常STOP
关闭，略长于本地G计划窗口。100.202044/100.015254秒只是采集窗口，不计为源持续时长。
公开提交共24007；T301其中1个公开TX下交前过期，原生接受6003而非6004。四端原生
accepted/programmed/retired/collected合计24006严格对账，queued/inflight/DONE及所列公开/
原生RX/TXPD/buffer正常0，credit2；结果均UNCONFIRMED，不能称空口确认或发送成功。

source job最大依G305/T301/G301/T305为3292/3370/3320/2835us，overrun263/12/255/0，
合计530次反例继续否定旧3ms声明；完整source callback最大3299/3630/3388/2696us是另一包围。
T305源作业没有超声明而周期迟派发5次，G301源作业超255次却无周期迟派发，不能把二者
简单等同为因果。有限最大值仍不填业务可靠界，v4继续TIMING_UNKNOWN/execute0。

G305四个失败group646/746/1045/2446均在实际公开STOP前，观察target+2060/2127/2056/
2044us；前3个当前Host post已在target前进入，timer fire位于该post之内，fire→Host为
不适用/不可直接相减，不能伪造为排队耗时。它们精确前一源post尾部已在target前返回，
未跨该target；第4个没有相应源post记录。其它细分及T305首4失败保存在原runtime-budget。
只读核对ws63_native_deadline_at已存在同due且armed时的去重、绝对时刻重算及50us最小
重臂等待；不能重复实现已有去重或误称其为1ms软件定时器。接续须核实任务/实际触发/重臂
与Host末段的同目标关联，未知处理时长/抢占不武断归为源生成、FIFO或某个安全查询。

软件完成→core消费决策范围依G305/T301/G301/T305为59875～61114、60016～61206、
60074～61131、58879～61926us；sink返回另按原CONSUME_RETURN报告。阶段栈最高3972/8192B、
overflow0，仅正常两轮，非全ROM/IRQ/异常/安全峰值或全机RAM预算。

原始目录`control-service-duration60-g305-20261106-r1`及g301对应目录，独立汇总
`service-duration60-hardware-summary-20261106-r1.json`，完整固件/源码链、UART、清单、
独立JSON与实际复现命令冻结到`service-duration-hardware-evidence-20261106-r1/`。
60秒两映射是持续窗口进展，**不是1小时/24小时、1000次软件启停、100次故障恢复、加密
负面/普通SLE或M0～M5完成**。接续保留旧3秒与新60秒对照，处理真实Host响应/交接及原生
RX错误，再推进业务初选、正常0x25-26更新与实际多SDU/重传机会；不先扩大缓存/credit或移动r1。
