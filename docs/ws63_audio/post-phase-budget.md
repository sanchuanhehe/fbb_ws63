最新接续：2026-11-19 3627d323既有Host槽交接已固定8轮实板，7516正式=消费，B2756次
交接全续办。G有界BODY_RX→Host尾部中位从A2969至B202us，但最后源代3ms超标A1183/
1200、B1191/1200，质量仍全部FAIL。完整分段、源/Host范围、原始证据和下一flush/RX/
重查排障见delivery-time-contract.md末节；不要据旧单代observer覆盖新结果，goal ACTIVE。

# Host 源任务阶段观测 v1

2026-11-05，接续573b00b0及business-receive-budget.md。goal ACTIVE；本增量先定位
Host响应耗时，不改变2ms门槛、r1、A/R/FT、无线参数、60ms缓存、credit或任务优先级。
原10ms/320B对照及stereo5ms/1440B/30ms目标均保留。最新硬件判定见后续追加记录。

## 边界和所有者

`--pcm-post-phases`为默认关闭的隔离观测，要求已有source-jobs及r1-failures所有者。
PCM生成入口取样，生成完成沿用原时间；公开提交前沿用原submit_before时间；
`ws63_native_work_source_inputs`在API返回后登记这些边界，登记本身不插入生成/API区间。
source_mark补采API返回上界；control poll在真实同步`audio_ws63_host_flush_submissions`
前后各取一次样。正常每帧增加四次TCXO读取，不在ISR执行应用回调，不申请堆、不加队列。
测得的是含IRQ/抢占及观测成本的本机墙钟区间，不是纯CPU时间或未来WCET。

固定source所有者包含parent、stream generation、endpoint index、ticket和Host post。
`phase_mask`为0（没有调用API）、1（API已返回）、3（进入flush但尚未返回）、7（flush已返回）。
“调用后失败”仍属于API返回，不能按ticket0推断没有调用；无效/零/回退的时钟独立报invalid。
flush返回不证明空口成功、对端交付或所有资源安全退休；原TX UNCONFIRMED与退休账不变。
scope累计attempts、submit_returns、flush_returns、invalid和各段最大值，first4样本保留细节。

R1失败仍只冻结原first4现场；新快照kind0无关联，kind1关联当前已标记source post，
kind2只关联精确的上一个**本组件已返回的source callback**，不是最后一个厂商Host工作。
后者保留host_exit/valid，不把快照之后才完成的阶段补写回失败现场。按值复制，无活动指针。
同post可解释局部等待，但本机TX序号不是对端失败RX的序号，不能称同一SDU传输测量。
旧SOURCE_JOB_SCOPE/SAMPLE、R1_FAILURE及原验收语义保持；新manifest/campaign字段
`pcm_post_phase_version=1`成对检查，缺字段按历史0，版本0出现新行则拒绝。

## 输出与独立核对

quiet任务输出SOURCE_POST_SCOPE、SOURCE_POST_SAMPLE、R1_SOURCE_POST，正常PCM不逐帧打印。
既有wake_budget_evidence读取原UART、manifest和实际ELF FUNC边界，核对真实flush调用前后
的标记顺序、四个计时点、无新增分配/通知、scope/旧源样本/失败现场身份与时间一致性。
current_partition仅在失败现场flush已完成时分解：control_prefix、generation、prepare_submit、
submit、before_flush、flush、after_flush之和必须等于entry到失败观测。partial保持未知。
previous只报告确证callback尾部及与本次target的时间重叠，不把其它间隔归给未知函数。
各区间有限最大值不变成planner的响应上界；新业务review仍TIMING_UNKNOWN/execute0。

复现（仅处理本地文件，不烧录或复位）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_r1_failure_evidence test_wake_budget_evidence test_business_review_evidence test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK
```

SDK构建沿用build_audio，增加`--pcm-post-phases`；完整argv保存在两构建driver-command.json。
烧录/控制campaign仍使用既有工具且会修改/复位设备。本地观察器输出JSON不代表PCM验收。

## 软件验证

默认host-post-phases-20261105-r5 231/231、大池pool r3 232/232（ASan+UBSan）；
post-phase-tools-20261105-r10.log 156/156。覆盖当前/精确前一post、迟到/未返回、错误scope/
IRQ/线程、重入、API跳过与拒绝、时钟0/回退、计数重置和冻结快照；反例不能混成观测通过。
中间失败夹具及旧候选保留，不改写成定稿通过。

build-post-phases-node1-20261105-r5、node2-r2串行SDK通过，各255份C/H与定稿一致；
清单474/474、464/464。signed SHA256分别：
`6d523cc568e659f9bfb77673c36e21d5368e43baa64954a0b6022986668fd8c2`、
`d1f0150e1b4f2c444b11243aa9096b618973ccba3f917007cf7ed94cbc3783e1`。
组件SRAM输入148297B（RW148269B），比cf08f2ed增加864B固定元数据，不含整套厂商栈/
动态/任务栈/EM；代码RO两节点192594/192726B另账。所选OPEN/构造路径2720/2880B，
不是全栈峰值；局部snapshot128B、source_mark80B、phase_finish32B。8KiB/7KiB余量策略不变。

原始构建、日志、分析、源码及哈希索引在post-phase-evidence-20261105-r1。曾重复调用已存在
的node1栈输出目录，工具正确拒绝、audit原件未变；shell提前截断其driver stdout日志，
细节独立记入duplicate-attempt JSON。不能声称该stdout仍完整；原audit/固件不受影响。
本软件里程碑未上板，后续以阶段实际耗时选择优化，保留所有RF/Host迟到和原总FAIL。

## ba1f7043 两映射短测与停止时刻关联

4次应用分区烧录/nRESET均退出0，signed哈希与上表一致。依次G301/T305、G305/T301，
当前安装后者且已正常STOP/RELEASE；无本轮实验在运行。未操作GPIO/分析仪或真实音频模块。
本次仍是隔离1440B/10ms **mono**，不能称已通过stereo5ms能力。完整观察窗口45.165589/
45.169573秒，源实际首末跨度见表，不把观察窗口当连续PCM运行。

| 接收端/轮次 | 正式有效RX/对端原生提交 | 有效数字消费 | 原生RX错误 | 完整帧Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|
| G301/首轮 | 300/304 | 295 | 0 | 1 | 0 |
| T305/首轮 | 300/300 | 296 | 0 | 0 | 0 |
| G305/交换轮 | 300/304 | 295 | 0 | 1 | 0 |
| T301/交换轮 | 299/300 | 295 | 1 | 0 | 1 |

会话总数包含停止尾部，不能据某一端300/300声明99.9%稳态验收。四端正式内容bad、重复、
乱序、公开溢出、ISR回调记录0。正式有效字节分别432000/432000/432000/430560，实际
选中消费字节424800/426240/424800/424800；补零不计成功。原生错误仍未细定位。
原control-result保持FAIL/exit1（旧1440总分析未覆盖），G原layered accounting/content
判据仍false，T为true；新观测账通过不能覆盖这些失败，也不是逐包捕获完整载荷的证明。

| 本机有限观测，us | G301 | T305 | G305 | T301 |
|---|---:|---:|---:|---:|
| 实际源首末跨度 | 2990020 | 3028498 | 2990120 | 3029363 |
| 生成最大包围 | 141 | 786 | 139 | 737 |
| 公开提交最大上包围 | 97 | 581 | 347 | 811 |
| 提交返回后→flush入口最大 | 75 | 356 | 325 | 672 |
| 同步flush最大包围 | 1312 | 1097 | 1319 | 1496 |
| 计划源due→Host回调返回最大 | 2858 | 2876 | 3028 | 3009 |
| 整个已标记Host callback最大 | 3086 | 2880 | 3160 | 2786 |
| 源作业超过旧3000声明次数 | 0 | 0 | 3 | 1 |
| 软件完成起点→sink返回min/max | 60472/60841 | 60857/61449 | 60365/61285 | 60547/61302 |

全部attempts=submit_returns=flush_returns，分别300/304/300/304，invalid0。各段最大值来自
不同帧，**不能相加为一条实际路径**。首4源样本control prefix为G约1172..1372us、T约
788..1284us；flush不是已证明的唯一/主要根因，包围仍含抢占/IRQ/探针。交换轮已直接违反
旧source job 3ms的声明条件，不得把原数字或3028us实测最大值变成可靠上界。
业务review仍version4/TIMING_UNKNOWN，四项输入未指定、execute0，没有据新样本授予证明。

两次失败均为group315、完整帧Host派发迟到，条件target偏差2316/2225us，超过原2ms
316/225us；未移动r1或更换常数。当前post入口→失败636/451us，前一post返回跨target
1454/1586us；最新timer不是同一due，不能拼成同目标timer/relay完整因果链。
R1_SOURCE_POST kind0：没有当前或精确前一source callback，不能拿任意旧source补齐。

进一步用**同板**SOURCE_RUN核对：G301本机源首次关闭观察6274963us，失败6279801us，
晚4838us；G305分别6255262/6259898us，晚4636us。stop_kind1表示本地决定STOP前的标记，
不是STOP已被接口接受、对端接受、协议完成或资源退休时刻。这里可以明确称“发生在本地
源关闭标记之后”，**不能自动改成取消、剔除统计，或证明稳态没有迟到**。
上一个cf08f2ed的其它失败仍各自保留，不能用本轮尾部位置解释所有历史失败。

工具复用runtime_time_observation的版本化SOURCE_RUN解析，为r1_failure_observation增加
local_source_context v1旁路解释。按parent/stream和同板时钟校验；缺失、错代次、时钟错误、
重复行、未关闭或发生在首次生成之前均保留独立状态。仅比较本机时刻，不关联本地TX和
失败RX为同一SDU。原故障行、计数、失败判据不变。新增三个测试覆盖前/恰好/后、未知及
未关闭边界，相关工具159/159通过；没有为这个纯离线修订重新构建或刷写固件。

四端TX原生接受=装载=安全退休=Host取回，分别300/304/300/304，共1208；TX结果均
UNCONFIRMED。公开/native队列、在途/DONE、关联、RX槽、TXPD/buffer释放后0，credit2；
正式RX后取消G5/T4/G5/T4，与未消费数对账。Host阶段峰3400/8192、overflow0，非完整上界。
正式有效RX总1199、实际有效消费1181，两者不能混算；消费返回样本
逐端295/296/295/295，无invalid。尚无物理校准或外部波形，不作跨板时间相减或100ms/30ms证明。

权威原聚合post-phase-hardware-summary-20261105-r1.json及原runtime-budget保留；新增
runtime-budget-context.json只补生命周期解释，不覆盖旧报告。全部UART/argv/flash/固件/
分析/源码哈希及提交回执见post-phase-hardware-evidence-20261105-r1。

接续顺序：先细分停止请求至停止完成的在途RX/周期交付与deadline取消所有权，再处理
运行中的已测Host等待和重复排队；保留2ms及原失败对照。只有可靠的响应/时钟条件及真实
资源租约闭合后，才能用同一service/business结果授权初选与正常0x25/26更新、生效/回退。
完整协议交付分布目前仍只有计数和有界前缀，全部帧分布/长窗口、稳态与异常恢复需要继续
补证，不把首4样本说成总体分布。恢复/安全/普通SLE/长测、外测及M0～M5均继续未完成。

## 2026-11-18 接续25e5a808：BODY分项计时复用与退休快照

四轮G正式0、T356的失败仍保留。现为BODY320开放显式--pcm-post-phases，自动要求
既有R1/source jobs；默认OFF。复用原4个source post及相同四次额外TCXO读取、首4
失败元数据，不增加PCM池/credit/任务，不改调度、r1/2ms/60ms/PHY/F=B+4。所有
223生产C/H与514一致，只改变构建组合和正式取证工具。原高SDU实现及历史结果不改。

故障出口没有完整SOURCE_POST打印，不能把缺失行假造为正常UART。periodic_native_
snapshot新增按实际manifest选择250个字段（旧152/入口157不变），仅为已静止板在
已有halt/cache-sync/AP1只读/resume过程中复制source_jobs.stats及sample[0..3]的
显式标量、标记与channel owner；不追指针、不读key/IV、不写应用RAM/调用函数。
地址/尺寸仍严格SRAM白名单；实际两ELF的全部250个DWARF地址/尺寸已验证。

source_phase_observation单独JSON核查owner/epoch、marked0、completed=marks、计数
分区、时钟/溢出及phase_mask7、有序边界；不完整保持complete=false。当前非source
Host post running不使已返回首4样本失效，marked或未完成则不接受。七个相邻区间之
和严格等于该post的Host墙钟。不会生成冒充UART的行，不把快照当正式PCM成功。
可将同板真实首RX复制时间定位到某个明确post的prefix/生成/提交/flush/尾部，不能
称本地TX index就是对端RX SDU，不能把含IRQ/抢占/探针的区间当CPU或未来WCET。

1399工具/56聚焦通过；复用当前实际C的source job、POST_PHASES relay及work/deadline
R1四个ASan+UBSan模型通过，不为未改C重复建立全量构建。首轮直接ctest误漏canonical
ASAN_OPTIONS=detect_leaks=0，5个LSan/ptrace环境失败保留；按test_host相同环境运行
四个原二进制通过。上一514的1265/1266完整结果仍是此前验证，不写成本次重跑。
两SDK及7项实际ELF POST边界审计/静态栈通过；OPEN选定2896B，SRAM输入125957B，
相对观测OFF增加2584B，均为有界R1/source元数据，非PCM池/总RAM或栈峰值。

软件证据body-post-phase-software-20261118-r1/review.json及sdk-nodeN-command.json，
GDB布局与初次环境失败另留。下一冻结4轮G301/G305/G305/G301，源1000ms/观察30s，
cache0/entry0/publication1/child failure1不变，仅增加此观测。安全退休/已知父失效
围栏沿用，观测缺失也不能计通过；所有原PCM/时延/安全/恢复/长测门槛不放宽。

2026-11-18 990b4957四轮已按原250字段完成，原snapshot/driver/FAIL不覆盖。为闭合
末轮first RX复制→source post的同板时序，退休工具revision2再选读14个已有
rx_envelope标量（used/valid/reason、begin/end、两次原始status和counter/generation/
epoch/handle/event/length/index）。总264字段，仍无指针/应用写/新固件时钟；两真实
ELF DWARF及原SRAM尺寸白名单验证。此epoch仅同两份RX记录匹配，不与native
channel epoch直接比较。只将相同owner/计数/descriptor的时间区间嵌入首4 source
post，不能把反向本地TX index当该RX SDU，更不生成假的UART行。新工具选型字段
source_phase_layout_revision=2，旧缺省为原1；原4轮不倒填first RX时间。
下一仅对仍停留末轮同固件/同retained记录的两板追加一次只读捕获，不复位/烧录，
其余三轮仍缺first RX精确时间。13快照单测及新增反例通过；原固件/数据面不改。

## 2026-11-18 990b4957四轮BODY实板：分离准入与迟派发，末轮闭合现有时间记录

固定G301/G305/G305/G301四轮全部执行，仍为320B/10ms/60ms、原r1/2ms/credit/
PHY/F=B+4，cache0/entry0。新增只有原POST_PHASES/R1元数据，所有223生产C/H不改。
8次应用烧录/复位、8份250字段原快照保留；四轮original pass/periodic_chain均
FAIL/false，configured_channel_pair_matches均true。16份有界正式callback CRC重算
一致、8方向首BODY及TXPD几何一致，不能以G的native快照代替其正式交付0。

| 轮 | G/T | G正式=消费 | T正式=消费 | G push late | T dispatch late | G max flush us | T max flush us |
|---|---|---:|---:|---:|---:|---:|---:|
|1|301/305|0|88|100|12|2747|1924|
|2|305/301|0|66|99|34|2603|2308|
|3|305/301|0|64|100|36|2619|1918|
|4|301/305|0|86|99|13|2605|1876|

合计304正式=304有效数字消费，bad/duplicate0，补零34/57/57/35独立保留；末轮
T另1次push late，不和dispatch late混为一个包数。8个source phase observation
均完整：4个first post有序、同owner、phase_mask7、计数分区/时钟无错。正常每帧
4次额外时钟和首4失败快照可能影响墙钟，不能用这4轮较旧计数变化声称质量改善。

源first→last实际G989650/989721/989823/989610us，T1289842/1289971/1289424/
1280554us；1000ms是本地触发，30s仅观察，不是持续源时长。观察到generation最大
G79/453/81/444us、T73/73/75/76us，submit最大98/457/102/96及108/107/905/103us。
这些含IRQ/抢占，不能当CPU；各项最大来自不同帧，不相加。Host作业最大4082..
4922us，旧source_work3000声明仍未获可靠上界支持，不把有限最大值喂planner当WCET。

矩阵全终止且两板park后，工具e6f8e1da仅追加同末轮264字段只读捕获，无烧录/复位，
与原250共同标量完全一致。它核对两份RX记录的counter/generation/epoch/handle/
event/length/index及原始status稳定，未把RX epoch拿去与native ISO epoch比较。
另一次固定57标量只读命令读取channel既有tx_startup[0..3]，按本地parent/stream/
ticket与四个source post逐个唯一关联；命令/ELF地址/TCL/原日志均保留，不新增通用
读取或监督框架，不跟指针/读密钥/调用固件。

末轮G301可核查同板样本（固定BN1/NSE1，RX counter/group11；反向本机TX另为ticket2、
下一target12，不能说它们是同一音频帧）：
- Host post191进入3329352，生成3330519..3330592，公开submit3330596..3330689us。
- flush3330785..3332966us；原生TX copy_begin3331469、QUEUED接受上界3331605us。
  flush前段684、native接受包围136、接受后至flush返回1361us，总和严格2181us。
- RX复制观察3332008..3332088us，位于同post的flush；它先于本地投影目标3332870
  结束782us。该post返回3332984us，已超过目标114us；准入决定3335358us，晚2488us。
- 复制观察结束→决定3270us仍含ISR尾部/入队/桥接/Host处理，并非已证完整FIFO驻留
  或某个函数纯CPU。数据确已复制，不能把本例准入丢弃称空口未收到。准入还晚于
  目标+2ms达488us，简单把push门改到+2ms也救不回这个样本。

同末轮T305首RX counter/group11复制6591366..6591447us，嵌入post498的control
prefix（Host6590204..6593182us），本地目标6595455；复制结束早于目标4008us，
该source post也在目标前2273us返回。该帧已准入而周期派发于6598211us输出LOST，
晚目标2756us（超本地2ms756us），与G的准入拒绝分开。原始目标为条件投影latest，
非物理精确r1/零漂移误差界，以上不作跨板减法或E2E/30ms/100ms证明。前三轮
没有额外first RX时间，不倒填此末轮数据为其逐帧原因。

全部8个endpoint走故障路径，G-8、T-10/-3/-3/-3；首次child crypto拒绝均留同版
边界记录。每轮实际退休后owned字段0/CPU运行，REARM_POOLS各public/native/
TXPD/buffer/queued/inflight/done0、credit2，初始故障占用另留。本轮没有正常
STOP/再次START/自动安全恢复通过，TX UNCONFIRMED与资源退休分层保持。
当前R G301=node1/T305=node2，末次只读后均恢复running、endpoint parked。

固件源码990b4957：signed node1 7f166a433c686bd0713f1ffdfe5dafdd6680054ce97bc75ad7728ad3e5ca05ab，
node2 a67f38ae5484f25a8f640d26cd8a9a6d1420d32f1feb54a57c4c47b31ee0f4a4。取证工具
revision2为e6f8e1da；软件1399后增为1400工具/13快照单测，两SDK复用未重构。
全部原记录在readiness-body-post-phase-20261118-r1及control/flash/snapshot同名目录。
独立复现python3 artifacts/ws63-audio/body-post-phase-hardware-20261118-r1/review.py；
91输入SHA、same-board-stage-budget.json、57字段一次性GDB/TCL/命令都在同目录。
末轮重复读取不产生新的源帧/验收轮数，两个结构化时间输出不是伪造UART。

下一实现优先级已由样本区分：让既有FIFO准入和已缓存周期帧的到期派发进入明确
有界Host任务服务点；处理source post在native已接受之后仍占有pending callback的
阶段顺序。保留同一所有者、STOP/父map/安全/资源与生效前复核，不能提前清pending
引入重入、在ISR跑应用或机械移动r1。旧RX-entry只提前native取出、不解决held派发；
旧TX-only在1440B+late模式有对照且T迟派发增加，不能盲重复当通用修复。后续采用
当前标准BODY数据/期限验证必要的调度组合及正常更新，避免再添加泛化观测或将旧
微优化无收益试验重新算进展。高格式低时延/AUTO/实际0x25/26、RF唯一封装/F=B/
第三方、UNKNOWN/补零逐帧归因、恢复/SLE/长测/M0～M5仍未完成，goal ACTIVE。

## 2026-11-18 BODY 同一 Host 有界接收服务候选（59bbce1799 后）

上一节两个本机样本分别证明“FIFO复制早于目标而准入迟到”和“已准入但held派发迟到”。
新 `--pcm-body-task-service` 默认关闭，仅secure BODY320 + POST_PHASES隔离构建开放。
同一Host的入口0与source TX核心返回后1复用同一个service_channel函数：最多取一条
native FIFO，调用既有zero-new-RX native control/terminal/security/radio复核及held
周期派发，再调用现有 `audio_backend_poll_rx` 的固定公开槽。没有等待、重试、新任务、
新PCM队列或提前清pending；正常SSAP/LLCP/full channel/public TX/sink仍按原轮询执行。
BUSY不触发应用回调，STOP/parent update/control owner queued/inflight优先；回调可
请求异步STOP，返回后立即关闭assembler准入。旧bridge内session_rx_task_dispatch在
此模式关闭，避免两套urgent分发和第二次全session遍历；旧模式保持。

复用TX-only primitive是本次成套调度候选的一部分，与旧1440+late对照不同，不能据
软件通过声称已修复；同一边界保留正常full fallback、提交结果和底层退休/credit账。
软件模型实际执行native FIFO→周期BODY→正式public回调→sink及两轮STOP/START；
Controller/crypto/时钟/TX/退休完成仍为夹具，不能当SDK重启已开放或安全/硬件成功。
八个新增场景：双角色×明文/安全ABI×回调STOP/普通STOP，包含重复、budget1、ISR/
错线程拒绝、pending/queued延后、恰好due、慢回调、原绝对播放轴、RELEASE等待退休。

1273/1274主机模型（ASan+UBSan，LSan按既有ptrace限制关闭）、1403工具测试和两SDK
通过；r1漏control-only声明编译失败、r2错误同步RELEASE夹具失败原件保留。两个
实际ELF核对11项选定边/局部CFG：入口及post-TX共owner，ingress→held due→public
RX顺序及不可绕过，旧安全/terminal/STOP围栏、正常控制/全poll、无新分配/打印/源
发送。不是完整CFG/ROM/IRQ/WCET证明。生产223C/H逐哈希等于冻结源码；actual DWARF
296字段固定白名单含27个owner/core操作计数，退休后只读，不合成UART或应用成功。

组件SRAM输入126437B（较R+480，含既有RX-only统计及类型对齐，非新增PCM载荷池）；
不含厂商/EM/动态/任务栈/填充。OPEN所选静态路径2896B，非共享Host峰值；8KiB/7KiB
工程门槛和检测保持，本轮软件不声称硬件水位。source_work3000仍非可靠上界。
两signed SHA256：node1 `c4ab5d99cb0751f2e5255226c537df7c407bd546c1b77eebc57d4eb5455f03cc`；
node2 `40bc84e866d8e64af1ab1441df528cdfd5d07c2603897d826481473101166a32`。
证据body-task-service-software-20261118-r1/review.json、driver-command、两host目录、
stack-body-task-service-node{1,2}-20261118-r1，全部在artifacts/ws63-audio。

硬件下一安全边界冻结八轮A/B对照，A复用990b4957 R，B为本候选；顺序A301、B301、
B305、A305、B301、A301、A305、B305。每轮node1本地1000ms STOP触发/30s观察；源
首末跨度另报，不能将30s当源时长。G/T映射各两次每arm。维持60ms/r1/2ms/credit2/
无线/加密/fresh-pair/F=B+4/D=F+3；只改成套task service，非单独某函数的因果证明。
见readiness-body-task-service-ab-20261118-r1/matrix-plan.json；硬件尚未执行的轮次
不得写通过。终态未park/资源非零/未知新故障即停止，不以强制清零推进。

## 93ae4384 八轮 A/B 两板实测（2026-11-18）

冻结计划全部执行，16次授权应用烧录/nRESET退出0，无安全中止或选择性重试。A为
990b4957 R镜像，B为93ae4384 task-service镜像；两组POST均开启、其余冻结参数同上。
源实际跨度见表；30s为完整观察窗口，各轮实际观察约30s，不算持续PCM时长。
表内G/T“正式=消费”来自正式endpoint UART或同owner退休快照，不来自原生载荷。

|轮|组|G/T板号后3位|G正式=消费|T正式=消费|G准入迟拒|T周期迟派发|G/T源首末跨度µs|
|---|---|---|---:|---:|---:|---:|---|
|1|A|301/305|0|89|99|8|990106/1280459|
|2|B|301/305|7|99|92|1|989343/1019971|
|3|B|305/301|2|93|95|7|988892/999470|
|4|A|305/301|0|77|97|22|989560/1279969|
|5|B|301/305|11|95|88|5|989410/1020200|
|6|A|301/305|0|66|98|34|989292/1279528|
|7|A|305/301|0|61|99|39|989328/1279373|
|8|B|305/301|9|95|87|5|988770/989253|

A首轮T另3次准入迟拒；G四轮周期派发迟到均0，因为未准入，不能称无接收问题。
A合计293正式=293消费、B411=411，所有已正式交付PCM的endpoint内容bad/重复0；
独立重生并核对46份有界callback CRC（A16/B30）全部匹配。16方向首native BODY
与对端同counter/owner/完整323B及已知首帧模式匹配，16份TXPD都为F=B+4、PCM320、
BODY323、安全描述符327、容量/MIC足够。它们不替代G的正式交付，也不是RF唯一头
或逐帧全量导出。标准线上身份/软件拆头重组已在正式入口执行，不改期望内容/skip2。

A全为G-8 watchdog、T-3故障退出；B四轮两端fault0，STOP尾部eligible共19帧均
按原轴实际消费（G0/0/1/2，T4/4/4/4），本次B取消前/后和STOP期限过期0。八份B
STOP_TAIL完成在RELEASE之前；最终associated0是已RELEASE状态，不能据此额外
证明STOP中间关联读回。没有再次START，SDK周期重启/安全恢复仍未开放/未通过。

全部16末态固定owned字段0、CPU恢复，公开tx/rx_used0、credit2；B八份TX_LEDGER
均valid1、submitted=programmed=returned=collected、free2/queued/inflight/done0。
B逐SDU结果仍全部UNCONFIRMED（G各100，T103/101/103/100），不改成空口OK/超时。
A故障轮没有完整TX_LEDGER UART，只有既有退休/末态资源证据，不能冒充相同逐包
结果覆盖。资源退休归还credit不依赖成功；32位原始条件不擅自命名MIC/CRC/flush。

B八份task service操作账均完整、无errors/reentry/saturation，入口及post-TX均实际
执行；公开RX-only计数仍是操作/回调子集，不是另外收到的SDU。B实测共享Host peak
3732..4164B、overflow0，来自已报告phase，满足本轮8KiB/7KiB工程余量；A故障轮
缺同等HOST_STACK输出，不倒填。不是全部异常/加密/未来任务的栈峰值保证。

全部八轮原control-result仍FAIL。READY的56B wire/plan map成对一致；B首事件身份
和live map判据true，但完整first8/transition证据判据仍false/UNKNOWN；A故障缺完整
冷报告。未删除、放宽或用第一包收到替代任何map判据。本轮不是map全链验收。

A补零192、B307分别保留：A的G没有建立有效播放轴，不能因其零补零就称丢帧少；
B的G在极少有效帧后按轴持续补零。不同STOP/故障时长、预缓冲和轴起点意味着不
能用两个总数声称稳态改善/恶化，亦不把补零与缺口做计数相减就当逐帧闭合。
所有补零非有效接收，历史UNKNOWN、发送过期/STOP取消和旧逐帧归因任务仍保留。

### 剩余已证等待，不通过修改门槛“修复”

B四个G首RX记录均与first admission failure的标准counter明确同一组（非随便相邻
脉冲）。RX复制结束先于本地条件投影target分别830/989/978/895µs；准入决定却
晚397/140/1246/523µs，复制结束→决定1227/1129/2224/1418µs。这证明这些帧
已在本地复制而被Host准入拒绝，不证明其它缺口为空口正常/异常。时间区间包括
ISR尾部、入队、桥接、投影、安全/同步复核、IRQ/抢占，不全部算CPU或FIFO等待。
目标是offset-only条件投影latest，不是已校准物理r1；这些样本尚未超过原本地
+2ms截止，但push仍按原now>=delivery拒绝。保留原失败及语义，不擅自放宽准入。

有界Host job最大A3.646..5.337ms，B4.948..6.630ms；flush最大A1.836..3.271ms、
B3.637..5.249ms。没有证据称成套策略降低了所有Host长等待，source_work3000
声明继续未获可靠上界支持；有限最大值不写成WCET，不喂planner虚假保证。

当前B仅隔离候选、默认OFF，不升格能力/验收通过。下一按已定位的RX取出→身份/
时钟投影→准入与source flush内重复遍历处理，保留实时父身份、安全/STOP及deadline
检查；优化必须用同条件实板复验，不再泛化增加软件组合替代实板。F=B前置空间
单变量对照仍独立待实施，本次未改布局，不把RF未接变成生命周期验证的长期阻塞。

重现（仅下面离线命令不连接设备）：
`python3 artifacts/ws63-audio/body-task-service-hardware-20261118-r1/review.py`，再
`python3 artifacts/ws63-audio/body-task-service-hardware-20261118-r1/compare.py`。
review/comparison/input-sha256(154输入)、plan/commands/UART/flash metadata/退休
快照都在同名artifacts目录。硬件driver会烧录/复位，重跑须新输出及原资源前置检查，
不能重复覆盖本矩阵。当前B G305=node1/T301=node2，均已RELEASE、CPU running，
无本轮进程在运行。两signed身份仍为上节c4ab5d99/40bc84e8；源码93ae4384。
E310/LA/GPIO未操作，RF唯一封装/互通、物理E2E、SDK重启/恢复、安全/SLE/高格式
低时延/AUTO/长测/M0～M5继续未完成，goal ACTIVE。

### 本轮 map UNKNOWN 的具体证据契约缺口

8份B正常报告均只在 `retired_report_after_public_release` 检查失败，其余单板map
检查为true。沿用已有control_journal_observation(version2,baseline=True,
expected_parent=1)独立读取完整25条实际CONTROL_RECORD：唯一成功RELEASE的
public generation3、原始captured_us早于REPORT_CAPTURE，且与延迟EVENT文本
generation一致；但文本行在REPORT_CAPTURE之后。native parent/stream1不能拿来
冒充public RELEASE generation3。8份均通过这些独立事实核查。

这解释了旧retired-report v2按UART行序检查为何失败，**没有**把原map结果改成PASS，
也没有证明T时钟投影零误差或其它长期map路径。本次不改原验收器。后续应给BODY
延迟控制日志明确版本契约，以原始RELEASE发生时刻、代次、完整无溢出journal及
资源静止证明来验证输出顺序；保留旧v2判据/原FAIL，不仅替换一个布尔条件。
解决此发布证据契约也不会消除本轮362个G Host准入失败。

第三条离线重现：python3 artifacts/ws63-audio/body-task-service-hardware-20261118-r1/review-release-order.py，
输出release-order-review.json（8份、all_checks=true、full_acceptance=false）；
按review.py→compare.py→review-release-order.py顺序重现最终154输入SHA。

## 2026-11-18 BODY 退休发布契约 v4（9b76c879 后）

上一轮8份B均仅失败retired_report_after_public_release，独立journal2证明公开
generation3 RELEASE原始发生早于REPORT_CAPTURE，而UART EVENT延后。现在在
既有BODY配置显式选择AUDIO_WS63_RETIRED_REPORT_VERSION4；原默认2、restart
journal3不变。REPORT_CAPTURE/DETAIL/EMIT三处与manifest使用同一版本，不能
给旧v2 UART换标签后算新固件通过。纯输出/证据契约，不改变数据面或STOP语义。

v4仅明确单会话周期BODY+journal1，复用完整48条上限/单次批量1条的journal2
原解析器；要求公开完成操作0..5各一次、合法状态/公开代次顺序、唯一成功RELEASE、
原始captured_us不晚于冻结报告、全部记录不晚于capture、同parent/session/身份、
无丢失/溢出/时钟错误、真实父断开/配置关闭后才输出bulk及完整EMIT。公开代次
与native parent/stream代次分开，不用延后UART行序当实际发生顺序。双START、
缺journal、旧版本、混合格式、错时钟/代次/退休和重复/缺失行均拒绝。

1406工具测试（其中124相关）及8个复用实际C端点/core/journal用例ASan+UBSan
通过：新BODY plain/secure及原v2/v3/cold门槛分别覆盖；Controller/传输/时钟/退休
完成仍是夹具，不是硬件。未再次扩增QEMU/构造器组合测试。两SDK逐文件hash及223
生产C/H冻结通过，仅core/audio_ws63_profile.h与上轮B不同；SRAM输入126437B、
OPEN选定2896B保持，非全RAM/Host峰值，8KiB/7KiB原义不变。

证据body-report4-software-20261118-r1/review.json、host-result/host-tests.xml、
legacy-replay.json、两build-body-report4-node{1,2}-20261118-r1/manifest及
stack-body-report4-node{1,2}-20261118-r1，均在artifacts/ws63-audio。signed SHA：
node1 255d31eb6dccee19aef627184877587793bdbd1ecf03c1ad6f306d40cc25a063；
node2 24f8c6e4dcabd69d4e1c171edbada9c21edbb7e943997e86e7fa070168a31ab5。

下一安全边界固定四轮G301/G305/G305/G301，仅版本契约变化，沿用B同Host任务
服务、320B/10ms/secure/fresh-pair/F=B+4/60ms/r1/2ms/credit2/无线全部保持。每轮
node1本地1000ms STOP触发、30s观察，仍另报实际源跨度。观察器不能因map发布
契约补全就让PCM总判据通过；G侧大量已复制但准入迟到及TX UNCONFIRMED独立保留。
当前尚无v4实板结果，原8轮FAIL及154输入原件不改，M0～M5 goal仍ACTIVE。

## 42c8b20b v4 四轮真实退休发布验证（2026-11-18）

固定G301/G305/G305/G301四轮全部执行；数据/调度沿用B，只有报告版本契约变化。
首次矩阵驱动收到SIGTERM/exit143，终止来源未确定：305刷写成功，301仅到下载
握手、没有成功metadata，PCM campaign尚未启动。只读进程核查证实子进程已结束，
305启动态owned字段0/CPU恢复；301 PC/SP读0不能证明ROM身份。原会话已在刷写
前安全退休、未启动新媒体，因此沿既有刷写恢复授权仅重烧未完成301，复用305
成功镜像；恢复后才开始冻结首轮。中断不当成PCM通过/失败，也未抹掉原件。
共9次刷写尝试、8份成功metadata、4次正式PCM campaign；不是9次成功刷写。
interruption-01中保留exit/原状态/PC命令与日志，部分flash目录和恢复专用目录
分别保存；没有因观察超时直接重启活进程、强制清空资源或重新挑选测试帧。

|轮|G/T|G正式=消费|T正式=消费|G准入迟拒|T迟派发|G/T源首末产生完成跨度µs|
|---|---|---:|---:|---:|---:|---|
|1|301/305|10|100|89|0|988886/1009666|
|2|305/301|4|99|95|1|989044/1020326|
|3|305/301|24|100|74|0|989279/1019976|
|4|301/305|6|98|93|2|989395/1019435|

每轮node1本地1000ms STOP触发、30s完整观察；上表首末跨度不是30s持续源运行。
正式441=实际有效数字消费441、endpoint bad/重复0；32个有界callback CRC独立
重生全部匹配，8方向同次首BODY与对端内容/counter及8份实际TXPD几何一致。
F=B+4/D=F+3、原P₀=B+2、native323/PCM320/MIC4/描述符327均保持；未写P₀−2、
未测试F=B，不添加私有头/skip2，原始发送地址恢复/所有权保护仍在。

新固件4轮两种角色的完整v4退休报告和map证据检查均通过：相同56B协商wire/
plan map、首事件身份/live map、前8事件map相同；8板各实际记录1次父map切换，
两端transition关联一致、reservation无跨界、安装/readback fault0。原v2八份
UART重放仍FAIL，未改标签或覆盖原结果。本次只解决已定义的退休发布证明，
不是全部map/异常/长期路径或业务PHY参数AUTO更新验收。

4轮PCM原总判定仍全部FAIL：G准入迟拒351，T完整帧迟派发3；零填充308不算接收，
未做逐帧全部归因。不能从441与上轮411的累计差声称协议或Host时延改善。全部
8个endpoint fault0，正常STOP尾部20 eligible全部实际消费，取消前/后/过期0；
最终RELEASE而非STOP中间状态读回，未执行再次START/自动安全恢复。

全部8板最终owned字段0/CPU恢复、公开池0/credit2，TX_LEDGER valid1且每板
submitted=programmed=returned=collected，free2/queued/inflight/done0；811个
TX结果仍UNCONFIRMED，不当成空口成功。Host实际峰值3748..4212B、overflow0，
只覆盖本轮路径；工程8KiB/7KiB门槛保持，非全部ROM/IRQ/异常上界。Host作业有限
最大仍达6.633ms，旧3ms声明没有变成可靠预算。

### 复用旧实测进一步分账，无新增探针

prior-ingress-budget.py对上轮93ae4384 B的四份原UART按既有SHA核对，并关联
同一个first native RX/标准组身份/first failure。区间依次为复制结束→接收身份
入口、身份入口→task clock before、锁存包围、clock after→准入决定（µs）：

|旧轮/板|前段|身份前段|锁存|后段|入口相对条件target|
|---|---:|---:|---:|---:|---:|
|2/301|953|118|8|148|+123|
|3/305|874|108|6|141|−115|
|5/301|1515|81|6|622|+537|
|8/305|1153|111|5|149|+258|

四段严格相加等于对应复制结束→准入的1227/1129/2224/1418µs。三例在接收身份
入口已晚于条件target，一例只剩115µs；据此不优先把锁存当作1ms主因。第一段
仍含ISR尾部/发布/Host等待及原接收/同步前置检查，不能直接称FIFO驻留或某函数
CPU；后段也含投影/解析/抢占。物理r1误差界与跨板E2E未证明。下一定位这些实际
边界的排队/重复工作，保留安全/STOP/父map/时限检查，不简单移动r1或把+2ms当
标准容差。F=B前置空间单变量对照仍独立待实施，不等RF改接才推进具备条件的验证。

离线唯一复现入口（不操作设备）：
`python3 artifacts/ws63-audio/body-report4-hardware-20261118-r1/seal.py`。
输出review/comparison/prior-ingress-budget及96输入SHA，包含中断/部分刷写/恢复
原件、原始UART/快照/ELF/metadata。烧录/复位命令在readiness-body-report4-20261118-r1；
不得覆盖重跑旧目录。当前v4 G301=node1/T305=node2，均RELEASE、CPU running、
无本轮进程。signed哈希与前节255d31eb/24f8c6e4一致，源码42c8b20b。
E310仍309，未操作LA/GPIO/ES8311；RF唯一封装/第三方、物理E2E、SDK重启/安全
恢复、普通SLE/高格式低时延/业务AUTO/长测/M0～M5继续未完成，goal ACTIVE。

## 2026-11-19 标准BODY复用逐帧准入追踪（软件候选，goal ACTIVE）

接续ebd5bf6f八轮地址实验：F=B与F=B+4分别415/417正式=消费，均有大量G准入迟拒。
原结果/FAIL/前置区证据保留；本次回到F=B+4，保持BODY3/PCM320/native323/MIC4/
TXPD327、10ms、60ms/r1/本地2ms、credit2/PHY，不将地址试验混为Host修复。

既有R1_RX_CHAIN仅允许high-SDU，且非1440接收分支只在ZERO_TRACE填写dequeued_us；
单独RX_ADMISSION_TRACE会缺出队时间，tcxo声明也仅由旧两个模式带入。已修正这两个
条件，允许显式secure周期BODY+同Host服务+POST复用原追踪，不开放其他组合。
ISR仅记录已有队列发布包围时刻，任务取出时记录dequeued_us；同一失败槽记录
投影前后及现有准入决定。保持4失败槽、原固定FIFO/borrow/free/STOP/epoch检查，
无应用ISR回调/逐帧打印/PCM池/credit增加，不变更媒体判定。原gate导致的首轮构建
FAIL及测试夹具node身份错误均保留，不冒充硬件失败或软件通过。

沿用--pcm-rx-admission-trace，typed版本1和旧线上/日志格式；BODY只新增可选配置。
参数工具共用RX链记录解析/墙钟区间计算，旧owner-v2/CYCLE_NATIVE流程保持；新单
会话BODY从实际child install、READY wire、原生origin0/BN1/FT1及RX epoch核对，
不构造虚假的CYCLE_NATIVE。periodic_body_rx_chain_observation只验第一4个失败的
有界前缀，明确uncaptured_admission_failures/full_failure_coverage，缺项/错代次/
时钟倒退/重复拒绝；不能因前缀有效宣称所有迟到原因已闭合或降低原PCM门槛。
发布区间在复制/首包layout捕获之后，不等于RF到达；take→preproject含STOP/sync/
身份前段；投影/派发均为含IRQ和抢占的墙钟，非CPU/WCET/物理r1误差界。

软件：两池各3项实际native320字节复制、原1440路径及同帧service失败身份模型
ASan/UBSan通过；1411工具通过（旧参数链解析复用）；2SDK通过。静态SRAM输入
127109B，相对原v4 126437B增672B=service记录288B+native队列结构/对齐384B，
不是新增队列数量；选定OPEN驻留2896B，非完整RAM/任务栈/异常峰值。
223生产C/H在两SDK源码快照一致，candidate-freeze.json冻结；最终signed SHA：
node1 3a151d81a5d019eb1e40467e18affed554eb1ea61b2ab07b1c06047978f72667
node2 0616bf4fe63a0c23cd966872d2bc3c83eaaa2c21039c7976bf9893e4d95516fe
证据artifacts/ws63-audio/body-rx-chain-software-20261119-r1/与build/stack-body-rx-
chain-node{1,2}-20261119-r2/r1。无新QEMU或重复构造组合；本节提交时尚未新实板。

下一固定两轮G301/T305、G305/T301，每轮G本地1000ms触发/30s观察，实际源跨度
另计。先验证上一F=B两板资源静止再烧录；每轮静止/CPU恢复后继续，不强清。正式
RX/消费/STOP/RELEASE/credit保留原FAIL；只用新链区分发布晚、队列等待、取后前置/
投影/决定，不声称这一步已改善交付。新探针有每包2次IRQ内和1次任务时钟读取
开销，有限对照不能自动上升为运行时上界。SDK再START、安全恢复/普通SLE、RF唯一
封装/第三方、AUTO/高格式低时延/长测/M0～M5继续未完成。

## d9ff9b8e 两角色逐帧 RX 链实板（2026-11-19）

固定G301/T305、G305/T301均执行，4次应用烧录metadata/image SHA匹配，均正常
STOP/RELEASE/资源静止后继续；F=B+4/BODY323/PCM320/10ms/加密/60ms/r1/本地2ms/
credit2/PHY不变。G正式=消费8/9，T98/99，总214、bad/重复/ISR应用回调0；16份
有界callback CRC独立重算匹配，4个方向首BODY及TXPD长度327一致。两原PCM FAIL
保留，不能将新追踪结构有效当交付改善。live map/first8/实际transition检查通过。

G侧175次准入晚，仅采到8条失败前缀（4/端）；其余167条无逐次新链证据。T侧
准入晚0，完整帧迟派发2，G301另迟派发1。151次补零不等于175+3或RF缺失计数，
未做本轮全部补零逐帧结案。记录容量仍4，overflow/omitted分开报告；不扩大池或
把缺证据自动判通过。此前不填320出队时间的bug已在本源码实际分支中修正。

|G板/组|发布完成早于条件target µs|FIFO wait最小..最大 µs|取出到身份前 µs|身份/投影墙钟 µs|BODY到准入决定 µs|准入晚 µs|
|---|---:|---:|---:|---:|---:|---:|
|301/13|885|834..838|37|199|98|283|
|301/14|969|922..924|49|169|85|256|
|301/15|1008|855..859|40|172|90|149|
|301/16|1049|996..1000|42|188|91|268|
|305/13|955|1157..1160|49|183|91|525|
|305/14|1111|1186..1189|42|189|81|387|
|305/15|1082|792..795|40|172|89|11|
|305/16|1071|1032..1035|37|179|71|248|

这些8帧都已在条件target前发布，不是这8帧无线未收到或重组缺段。取出到准入
总计287..334us，足以消耗其中一些剩余预算；全部准入仍早于target+2ms，但现有
push门槛在target，没有擅自改成+2ms。target来自offset-only条件投影，非已校准
物理r1/标准统一容差。身份/投影区间含identify、诊断事件映射与task_clock，不能
将整段称纯投影/锁存CPU；发布前还存在ISR复制/layout捕获，本表不测RF时刻。

按同一个R1_SOURCE_POST/Host snapshot加入：4例发生于当前源flush尚未返回时，
4例在随后Host回调取出。后4例中3例在前一源Host仍运行时发布，另1例在前Host
结束380us后发布。已明确不能统一归因为“唤醒/relay慢”，也不能将当前flush期间
所有墙钟归给native TX CPU或把其它方向源票据当同一RX。该分账支持下一步检查
安全事务边界处的Host服务机会、回调尾部与实际解析成本，非完整根因结案。

只读当前候选ELF还证实push_identified/push_framed/push_timed共4处64bit除/余
wrapper调用；当前单片fragments1也走通用算术。没有实测各call CPU耗时，不能用
这条静态发现解释FIFO~1ms或提前宣称优化有效；后续保留全部参数/错误/别名/回绕/
多片约束，仅在安全单片等价分支优化，并沿同一追踪/两角色硬件核查，不重复无收益
优先级/时钟旧实验或以r1/缓存变化掩盖失败。

4终态owned13字段0、公开池0、credit2/FREE2/CPU恢复；402 TX均安全退休/Host取回，
仍全UNCONFIRMED。10个eligible STOP尾帧全实际消费、取消0；未SDK再次START/恢复。
源真实首末跨度G301989674/T3051009223/G305989459/T301998970us，30s为观察。
Host有限checkpoint3620..3896/8192B、overflow0，非完整ROM/异常/安全路径上界。
RF唯一封装/第三方/校准端到端、正常参数更新AUTO、高格式低时延、安全恢复/SLE/
长测及M0～M5继续未完成，不改E310309接线，不混入ES8311/LA结果。

复现：tools/ws63_audio/configs/pcm-body-rx-chain.json继承SHA固定的原配置公共
arguments，只加既有rx-admission-trace（不加block-start），保存真实源码/两固件
哈希及两轮顺序；build不操作设备，serial_flash/campaign/snapshot原设备效果不变。

```sh
# 仅读原始2轮输入并重新计算CRC/同帧区间/资源/全部原FAIL；不操作设备
python3 artifacts/ws63-audio/body-rx-chain-hardware-20261119-r1/seal.py
```

原始control/flash/snapshot-body-rx-chain-*-20261119-r1、readiness-body-rx-chain-
20261119-r1；独立review/summary/热路径指令证据/input-sha256均位于body-rx-chain-
hardware-20261119-r1。软件d9ff9b8e，2signed SHA沿前节。原构建r1 header gate
FAIL和profile测试夹具FAIL保留；两SDK223生产C/H与提交核对。不将新观测当修复
性能，下一步按这些分段证据做必要实现并优先返回实板，goal ACTIVE。

## 2026-11-19 单片周期接收算术等价优化（软件冻结，goal ACTIVE）

承接f126f571的8条真实入队/取出/身份/准入分段。当前普通BODY为一个PDU一个
SDU，core/audio_periodic.c仍在push_identified/push_framed/push_timed执行通用
64bit除/余。仅对已验证fragments==1分支直接用组counter/片0、沿用已检查39bit
SDU上界；多片保留原64bit算术与溢出检查。没有截断counter/SDU，没有合并编号
作用域；正文头/分段/长度/SDU编号、别名/代次/投影/边界和重复/乱序检查都保留。
observe和now>=delivery判断仍在原位置，不提前采样时间规避解析超时；未改r1/
2ms/PCM320/10ms/缓存60ms/F=B+4/credit/PHY/调度。默认通用核心不新设实验开关，
实际A/B由已冻结源码/镜像区别，不伪造协议能力或版本变化。

两池各24项相关ASan/UBSan模型通过：39bit最大及32/16bit边界、恰好target前/等于/
之后准入、原多片身份/重组/冲突/缺失/超时/STOP/重启、完整原生FIFO→service→
正式PCM回调/数字sink。测试驱动r1在枚举未构建目标时缺command退出，未运行测试；
保留原件，修正枚举后r2实际通过。没有新增QEMU/原厂构造组合或重复全工具测试，
原1411工具结果按已有源码范围复用。两个SDK成功，223个生产C/H快照一致；相对
对照d9ff9b8e只有audio_periodic.c生产改动。SRAM输入127109B/OPEN选定2896B不变，
不是全RAM/Host或异常峰值。实际ELF四处通用除/余调用均有fragments==1跳过分支，
多片仍保留helper；这是选定函数指令证据和C等价边界，不是ROM/WCET证明。

证据artifacts/ws63-audio/periodic-single-fragment-software-20261119-r1/、两个
build/stack-periodic-single-fragment-node{1,2}-20261119-r1；checks-r2.json/两池
JUnit、source快照、选定push*.asm、candidate-freeze.json保存命令/输入与ELF/map。
最终signed SHA256：
node1 5d048e0f2833432cbb409f3aea9ad5aa845a96332968ff5c7a7b4fa7c60ce429
node2 1e80f5fd5b5fc3c4334e7fb5f39120cbb673e309a14c228cca2e86964549f1d2

下一固定A301/B301/B305/A305四轮（A=d9ff9b8e原trace镜像，B本等价核心），每轮
G1000ms本地STOP触发/30s观察，实际源跨度另计。相同追踪、格式、无线和原验收；
不因模型或跳过helper就声明减少FIFO等待/整体迟到改善。队列包含ISR尾部/Host
前序/桥接等待，不将8个前缀推广为175帧根因，旧FAIL/167未采样及UNCONFIRMED
保留。先选择性提交、确认两板静止再运行；无RF/LA/ES8311操作。协议更新/AUTO、
安全恢复/SDK再次START、普通SLE、高格式低时延/长测和M0～M5仍未完成。

## 17712a80 单片核心四轮实板：有界改动保留，不能解决整体迟到

固定A301/B301/B305/A305已全部执行（A=d9ff原核，B=17712单片等价分支），8次
应用烧录都有成功metadata和冻结signed hash；每轮正常STOP/RELEASE/静止后才进入
下一轮。两臂生产C/H只有core/audio_periodic.c不同，均F=B+4/BODY323/PCM320/10ms/
加密/fresh pair/相同trace1与Host服务/60ms/r1/本地2ms/credit2/PHY。旧FAIL不改。

|轮|臂|G板|G正式=消费|T正式=消费|G准入迟拒|G/T补零|
|---|---|---|---:|---:|---:|---|
|1|A|23121301|7|99|92|83/1|
|2|B|23121301|12|100|87|74/0|
|3|B|23121305|8|100|91|79/0|
|4|A|23121305|8|100|93|84/0|

A合计214正式=消费、168补零、185准入晚/1迟派发；B220正式=消费、153补零、
178准入晚/1迟派发。全部bad/重复/ISR应用回调0，32个有界callback CRC独立重算
一致，8个方向首BODY同包内容/identity及TXPD327检查通过。4轮首/前8 live map和
实际transition检查通过。4份原PCM总FAIL仍保留，6帧总数差不能称稳态改善/99.9%。

A的8个G失败前缀BODY解析到准入墙钟96/96/92/86/102/87/78/73us；B前缀64/82/71/80/74/75us
以及342/497us长样本均保留，不筛除抢占/IRQ长样本，不把不同实际失败组当逐帧配对。
新的单片跳过分支在ELF存在是确定事实，但有限失败前缀不能度量全帧CPU收益/WCET。
两臂仍有0.8ms以上FIFO驻留，B样本最高最小驻留1474us；这个区间还含ISR尾部/Host
前序/bridge，不把所有等待叫某函数CPU或统一归给relay。取出后的单片数学优化不能
解释或修复这些既已存在的等待。未扩大记录容量/队列、未放宽门槛/更改期望载荷。

当前候选Host交付输入AUDIO_WS63_PERIODIC_HOST_US=1000仍是工程模型值；实际单板
FIFO驻留本身已有超过1ms的反例，尚不含发布前接收/复制和取后处理，不能作为已验证
响应上界。source_job_us3000指向整段Host返回，也不能混同生成完成或Controller
adapter完整SDU receipt；必须分别对齐这几个真实边界再使用预算。不能再靠少量
算术微优化把未闭合的预算解释成通过。

下一优先接续既有audio_iob_service/business/source phase/planner：核对完整SDU
receipt、native publication、radio结束、Host准入/正式回调/消费各输入语义和所需
工程余量。若需要改变A/R，必须让同一预算结果贯穿标准OPEN协商、对端合法/支持/
资源校验、安装与观测，明确模型/实测/未知上界；不得只移动本地target、改2ms或
把未校准偏移称精确r1。运行期仍走正常更新及旧/新轴/资源生效流程，不绕过0x25/26
未完成边界，也不以换静态常数冒充业务AUTO。保留policy1/这四轮作为原对照。

815 TX安全退休/Host取回，仍全UNCONFIRMED；8终态owned13字段0、公开池0、credit2/
FREE2、CPU恢复。16 eligible STOP尾帧全消费、取消0，没有SDK再次START/安全恢复
的新验收。真实源完成跨度0.988945..1.039834s，1000ms为G本地STOP触发、30s是
观察窗口，非持续1h/24h或已校准端到端。RF唯一封装/第三方仍未测，E310309接线不改，
无LA/ES8311结果。原UNKNOWN/补零逐帧缺证、M0～M5/高格式低时延/AUTO/SLE/恢复
及长测全部继续未完成，不降低已批准目标。

复现：tools/ws63_audio/configs/pcm-periodic-single-fragment.json固定源/两臂固件
SHA/实际顺序，复用先前recipe的相同arguments，无新开关/框架。build不操作设备，
serial_flash/campaign/退休snapshot保持原设备效果与两板授权。仅读离线复核：
`python3 artifacts/ws63-audio/periodic-single-fragment-hardware-20261119-r1/seal.py`。
原始control/flash/snapshot-periodic-single-fragment-*-20261119-r1及readiness同名目录；
review/summary/输入SHA/初次离线分析错误在periodic-single-fragment-hardware-20261119-r1。
复制旧分析脚本曾误以为“B”为旧F=B布局；原报错保留，现按两臂冻结manifest0核对
F=B+4，不更改固件、UART、控制结果或正式观察器/质量判据以让当前轮通过。
软件/模型/两SDK见上一节，实际B固件signed SHA保持5d048e0f/1e80f5fd，不将旧软件
或本局部结果计为M0～M5完成，goal ACTIVE。

## 2026-11-19 显式 Host 完整 SDU 预算与正常 OPEN（软件冻结）

接续92fc379a8/17712a80，不能将“FIFO驻留已超过1ms”继续套入已满足的Host1000us
假设。增加默认关闭的`--pcm-body-host-budget-us 2000`隔离候选，版本2，125us步长
1000..4000仅是模型输入可编码范围，不是实板能力声明或已证明WCET。默认未选时
保留policy1/1000us和历史判据。配置入口仍使用原`audio_ws63_pcm_periodic_timing()`，
不另建求解器；同一`AUDIO_WS63_PERIODIC_HOST_US`同时进入提案/对端严格校验、
service预算、radio planner影子复核。不能将影子feasible或请求接受称AUTO安装。

|输入/记录|实际边界|证据及限制|
|---|---|---|
|ready phase/jitter|PCM实际生成完成，相对收集阈值|SOURCE_SCHEDULE.generated_us；声明250..5000us仍非物理上界|
|submit bound500us|生成完成→Controller adapter完整SDU entry/owned复制|SERVICE_SDU_RECEIPT入口括号与TX_ACCEPT复制括号分开；公开池接受不替代它|
|Host budget|最后NEW PDU完整RF帧结束→owned完整SDU，含native/Host排队及重组|原模型输入；FIFO发布之后测得驻留只能构成子区间，不是完整RF到完成时延|
|dispatch grace2000us|协议条件投影目标→正式任务回调|保持原目标/准入策略与2ms门槛，未称标准容差|
|source_job3000us|source due→整个Host callback返回|保留未验证假设；6ms以上实测反例不消失，不能等同生成完成或SDU receipt|
|clock250us|模型时间转换输入|offset-only投影无已验证物理误差界，非精确r1|
|数字消费|按既有绝对序号轴实际sink消费|60ms完整SDU-origin，不重复新增缓存；非已校准源到消费E2E|

新增BODY_BUDGET_CONTRACT只在既有退休报告任务出口输出，声明上述责任边界和
source_job_verified/host_verified/clock_verified均0；不新增逐帧日志或队列。
A/R经现有完整PHY/slot/service/source-window模型推导：加密331B PHY data、2754us
模型帧时长、双向各24tick/125us，A由7125推到8125us，R由7125推到6500us。
R改变是原source-window可行性搜索的结果，不是手改本地目标。新值必须通过双方
56B标准OPEN、原生安装和观测；不能只修改RX投影/r1，2ms/cache/credit/无线时隙
不变。求解的3ms源作业、250us钟差等输入依然未证，因此本候选是判别实验，不能
据模型通过宣布时间闭环、低时延/AUTO/标准互通。

组合验证复用原normal BODY service/native RX/周期拆头及正式回调链：新增host2000
编译模式，两池各9项ASan/UBSan（含原secure对照），测试正常OPEN双角色、实际RX
消费者、首次BODY/identity、原策略拒绝、STOP/START模型/退休；Controller时钟/
传输退休仍为夹具，非板端重启验收。工具测试见body-host-budget-software-20261119-r1/
tool-tests-final.log；新增输入边界、误选/混合构建、预算/线上A/R不一致及伪造verified
负测。独立Python预算回放仅限定当前GFSK1M行，不是替代C airtime引擎或RF证明。
两SDK构建成功，223份生产C/H冻结；相对17712只3份生产文件变化（profile头、
service_channel版本输出、退休时间契约输出），另有构建定义/工具/测试变更。
两ELF音频SRAM输入127109B、选定OPEN入口栈保留和2896B，非全RAM/实际栈峰值。

复现配置`tools/ws63_audio/configs/pcm-body-host-budget.json`固定recipe SHA、
额外参数、两臂ELF/signed hash及四轮A301/B301/B305/A305。A为17712已优化单片
核心，B为本候选；不重跑旧未优化核。冻结生产SHA/命令/JUnit/SDK/栈输出在
artifacts/ws63-audio/body-host-budget-software-20261119-r1/，构建路径见配置。
B signed SHA：node1 f6d8dc2997572f96954deab9b3933622177ba84fba2bf2037b4f3f658f126f1e；
node2 67dcc65171db57ece5c0d3644cc2a00c58f42a8bad4df04cd27f889462d7d73b。

硬件就绪：无活动实验，两板仅读296字段与上轮正常退休快照一致、CPU已恢复；
证据readiness-body-host-budget-20261119-r1/preflight.json。软件提交后立即按固定
四轮执行，每轮1000ms本地STOP触发/30s观察，实际源跨度另计。此处尚未执行新
候选实板，不写通过。保留F=B+4/D=F+3、P₀=B+2/align4/MIC预算/EM重叠拒绝/
真实退休恢复P₀；不混入F=B对照。F=B此前已8轮验证可运行但未改善迟到，保持
默认OFF。标准周期BODY已有软件/两板正式链，链接态身份/类型索引唯一空口责任层
仍缺音频板RF；E310接309不变，无第三方互通结论。

### 715ce7a2 四轮结束后的观察器版本接续纠正

预定四轮在同一715ce7a2观察器/固件冻结下全部结束后，才修改工具；不打断或
中途改变采集。发现`parameter_evidence.rx_entry_observation(revision=2)`仍检查
字面`BODY_PERIODIC_POLICY version=1`，因此显式预算policy2的四个板端均出现
“BODY RX entry requires explicit periodic transport records”。这不是RX计数失败
或固件没有执行entry的证据，但原control-result.json和全部总FAIL完整保留。

现由已验证manifest的timing_budget传入独立typed body_timing_revision，缺省1
完全保持旧解释；显式2必须匹配唯一的parent/policy2/transport2记录及原entry
owner、stage5、counter、IRQ、overflow检查。不能从UART猜新版本、接受任意版本
或把计数检查去掉。新增直接负测及实际public observer传播测试，全部1415项工具
通过；没有生产C/构建配置变更，不重建固件或重复硬件。

原RED、35项entry/15项BODY专项、全工具、8板端离线重放见body-host-budget-
hardware-20261119-r1/observer-entry-red.json、entry-tests.log、observer-tests.log、
tool-tests-entry-final.log、observer-replay-r2.json及replay-entry-r2.py。
独立重放只改变四个policy2板端的bounded_RX_entry_policy这一位，全部原结果SHA
保持。G的首次4个native target与首次4个有效dispatch组不全覆盖，r1_matches_rx_target
继续失败/缺证，不按相邻记录配对；第3轮T的首4 dispatch中有迟派发LOST，
owned_r1_dispatch及callback对应检查也保留失败。未放宽准入/2ms/质量或补写缺失证据，
修正观察器不将原PCM失败变成验收成功。

## 715ce7a2 正常 OPEN Host 预算四轮实板（全部原 FAIL 保留）

原定顺序A301/B301/B305/A305全部完成，无临时补跑或调参；A=17712单片优化核/
policy1 Host1000us，B=715ce7a2相同核/policy2 Host2000us。两臂均原F=B+4、BODY3/
PCM320/native323/MIC4/TXPD327，16kHz LE16 mono/10ms/双向/加密/fresh pair/
相同trace1/60ms接收缓存/本地2ms/credit2/双向各24tick无线时隙。B通过原service/
source-window求解及标准56B OPEN协商A8125/R6500；A为A7125/R7125。source相位也
由同一既有求解结果生成，不是额外改本地target或伪造r1。两端wire/READY计划一致、
原生安装观测、首/前8事件live map/transition与TXPD回读通过；A/R是Host/协议时序
字段，不声称SED有独立的同名A/R硬件寄存器或已校准物理交付目标。

|轮|臂/G板|G正式=消费|T正式=消费|G/T补零|G/T准入迟拒|G/T迟派发|
|---|---|---:|---:|---|---|---|
|1|A/301|6|99|82/1|91/0|0/0|
|2|B/301|73|100|25/0|21/0|4/0|
|3|B/305|68|98|28/1|22/0|7/2|
|4|A/305|6|100|86/0|95/0|0/0|

A正式=消费211（67520B业务）、169补零、186准入晚/0迟派发；B339（108480B业务）、
54补零、43准入晚/13迟派发。8板端固件逐帧内容错误/重复/ISR应用回调均0，32份
有界正式callback CRC独立重算一致，8个方向首BODY内容/原生同包identity一致。
不是全帧导出或逐次补零归因；停止边界、UNKNOWN/native错误仍单独保留，不按
TX总数减RX总数命名空口丢包。结果支持“当前模型预算不足影响正式交付”的判别，
但没有持续交付率/吞吐提升保证，也不证明旧失败均由同一原因造成。原4份control-
result.json总FAIL不修改；r2观察器更正与仍缺首4target关联详上一小节。

Host2000us仍被实际反例否定为响应上界：B G301/305的失败前缀FIFO驻留下界各
最高2331/2308us，尚未包含发布前RX复制和取后处理；仅靠native队列这一子区间
已超过模型2ms。8条B失败前缀均保留，解析/投影长样本也保留IRQ/抢占，不称纯CPU。
32份生成→完整SDU入口括号中2份超过500us声明（B301同轮两端1423/1131us），
不能继续把submit500视为已验证上界。整段source due→Host返回每端有限max为
3.073..6.641ms，A314/B198次超过旧3000us声明；marks是作业次数，不直接充当
SDU或空口丢包数。模型source ready、source job、submit、Host、clock均仍待工程闭环，
不能从一次预算增加后回调变多便放行AUTO或宣布满足r1/时延。有限max不是WCET。

8终态13 owned字段均0、公开池0、FREE/credit2，CPU恢复；812 TX安全退休并由
Host collected，812 UNCONFIRMED，未改为空口成功。正常STOP eligible尾帧25/25
实际消费，取消0；最终RELEASE正常。本轮没有STOP之后中间数据路径独立读回或
SDK再次START，不能把末态关联0误写成STOP本身释放了路径，或声称复用建链通过。
Host有界checkpoint最高4468/8192B、overflow0；满足本阶段≤7KiB工程门槛，
不是所有异常/加密/ROM/上下文的峰值上界。静态预算仍见软件小节，分账不变。

实际源首末完成跨度0.988817..1.039726s；1000ms是G本地STOP触发、30s只是观察。
这不是连续30s/1h/24h，亦非≥99.9%按期有效交付。没有校准跨端时钟、LA或音频板
RF，不能报告源到数字消费的绝对时延上界。E310仍309，未操作309/外设/接线。
软件、构建、实板和第三方分账：两池各9模型/2SDK为715ce软件结果；四轮为本节
实板；观察器bd23fecf/1415工具及原日志离线重放为独立修正；第三方未执行。

原始证据：artifacts/ws63-audio/readiness-body-host-budget-20261119-r1/固定计划/
preflight/每轮driver状态；control/flash/snapshot-body-host-budget-*-20261119-r1；
body-host-budget-hardware-20261119-r1/review-original-observer.json、summary.json、
observer-replay-r2.json、118输入SHA和冻结工具副本。候选源码715ce7a2（manifest
构建时为92fc+未提交候选，提交后223份C/H与Git逐一匹配），signed全SHA见上一节
及正式pcm-body-host-budget.json。最终板上留A/17712原预算，G305/T301，资源已释放，
不是悄悄把未验收B设为产品默认。

```sh
# 仅离线，冻结依赖；重核原FAIL、头/PCM/CRC、两臂wire和资源/全部输入SHA
python3 artifacts/ws63-audio/body-host-budget-hardware-20261119-r1/seal.py
# source/build/flash/campaign完整命令分别保存在同名software/readiness目录及正式配置
```

下一优先按真实边界处理Host等待：先解释source flush内4.9ms左右的长墙钟和native
publication→Host take等待，再在已有任务/安全服务入口减小不可抢占段或重复排队；
不直接将Host/submit/source预算改成新常数冒充修复。若预算确需改变，继续使用同一
业务/service/资源求解与正常协商；无法满足时给出具体拒绝原因，保留未证明的界限。
随后接实际0x25/26更新/读回、旧轴事件隔离、SDK正式周期START复用/安全恢复等原
优先项。当前build_audio.py隔离BODY允许列表仍不开放pcm_restart/recovery，模型
两循环不等于SDK通过；解除需接续实际owner/代次、停止静止与新会话时间轴/安全
绑定，不能换opaque固件代替。F=B可运行的旧8轮不重复研究，唯一空口头/第三方仍
待条件具备，但不把RF未知变成这些可推进工作的前置阻塞。
M0～M5/原失败/高格式低时延/AUTO/普通SLE/安全/恢复/长测继续未完成，goal ACTIVE。

## 2026-11-19 source flush 分项取证软件（未改变调度）

接990173ba的Host2000/submit500/source3000反例。现有flush括号覆盖会话/安全刷新、
TX drain、BODY RX guarded pass、可选core RX/sink及返回，不能把整个4.9ms当TX复制。
复用已有PCM_POST_PHASES+BODY_TASK_SERVICE组合（无新CLI选择），增加显式manifest
pcm_source_flush_version1；旧缺省0不推断新记录。原SOURCE_JOB/POST/R1消息保持，
新增SOURCE_FLUSH_SCOPE/SAMPLE、R1_SOURCE_FLUSH，只在既有退休出口任务输出。

每个被标记源作业在原flush内加3个TCXO任务采样：会话刷新返回、TX返回、BODY RX
服务返回；与原begin/end组成4段闭合。没有被标记的Host post不读取额外时钟。
同一四份source prefix及四份R1冻结快照携带标记，聚合继续覆盖所有完成作业；
profiled/partial/invalid与completed对账，明确samples/capacity/omitted，不增队列或
逐帧输出。当前SOURCE_FLUSH作用域是含IRQ/抢占/采样成本的墙钟，不是纯CPU；
R1当前source与精确前一source仍由既有post/owner区分，不把本地TX源当成收到的SDU。

正式分析在wake_budget_evidence.source_flush_observation：显式版本、parent/stream/
post/index/ticket、单调标记、总区间闭合、聚合max、遗漏/重复/未知源/未来标记和
partial均校验；新scope缺失不通过，不从新UART自动激活。partial源观测保持不全；
即使记录完整也无causation/WCET/时延保证。正式service_timing观察器与campaign
转抄同一metadata；原2ms/缓存/credit/PHY/PCM/BODY/标准OPEN A8125/R6500保持。

实际C模型：原native Host work/scope/stop/context/read借用与source快照，加3标记
次序/重入/ISR拒绝；原public platform+core+session验证标记返回BUSY不改变提交、
安全失败、RX/sink/STOP/credit结果。服务/传输/计时仍为夹具，未模拟硬件时序。
两池各14相关ASan/UBSan通过，1418项Python工具通过；主机首两次编译定义/完整
BODY核心配置缺漏及第三次旧RX夹具元数据错误均保留，按真实v2契约修正夹具，
未放宽生产guard或RX准入。最终source-r5/checks-r5/JUnit给出实际通过范围。

两SDK通过，223份生产C/H冻结，相对715ce仅work C/H、platform、session报告4文件
变化；SDK snapshot的host CMake早于夹具配置修正，生产C/H提交前逐项核对。
音频SRAM输入127557B，比前候选+448B，为原记录/快照内字段及聚合，非媒体队列；
选定OPEN入口栈保留和2896B不变，非全RAM/实际峰值。ELF证明flush内3个实际调用
（GCC共享尾跳转thunk已展开），各经原trace_clock一次TCXO；不是调用频次/WCET证明。
初次静态脚本误读返回tuple及未追trace_clock包装层的错误也保留，未改生产指令。

正式配置pcm-source-flush-phases.json固定父recipe SHA、两镜像和G301/T305、G305/
T301各1轮。signed SHA：node1 a08cc5749f2ecac90ca4a7727ce5d8665ae3d70006c2dbad8632b55e8a924ff3；
node2 9f444d1f544f92c1db36b0dbc633ef3e00b69297f1e4d898f4579c172b391994。
原始source/r2/r4/r5、主机失败和通过日志、SDK命令/固件/ELF/linked-proof/栈及
candidate-freeze在source-flush-phases-software-20261119-r1。preflight已确认上轮
17712两板296字段一致/资源静止/CPU恢复，见readiness-source-flush-phases-20261119-r1。
软件提交后立即执行固定2轮1000ms源STOP触发/30s观察，不重跑旧布局/预算A/B；
本段还没有新实板成功声明。增加采样有扰动，不据与旧短测差异作性能提升判断。
所有原FAIL/高目标/AUTO/安全恢复/SLE/长测/M0～M5继续未完成，goal ACTIVE。

## 1f3e1b82 source flush 两角色实板：已有 RX 被 TX 次序拖后

固定G301/T305、G305/T301各1轮均完成；同一1f3e1b82候选、H2000正常OPEN
A8125/R6500、F=B+4、BODY3/PCM320/native323/MIC4/TXPD327、10ms/60ms缓存/
本地2ms/credit2/PHY均不变。两端wire/READY、原生安装/首8 map/transition、TXPD
及4个方向首BODY匹配。软件、模型、构建见上节；本节为新增实板，非原轮重放。

|轮/G板|G正式=消费|T正式=消费|G/T补零|G/T准入晚|G/T迟派发|
|---|---:|---:|---|---|---|
|1/301|28|98|63/2|71/0|0/0|
|2/305|1|93|39/7|93/0|4/0|

合计220正式=实际消费（70400业务字节），4端内容错误/重复/ISR应用回调0，13份
有界callback CRC独立重算一致（G305只有1个，未补成4个样本）。111补零不能
视为111空口丢包，2个原生error descriptor的原始状态0x8081也不命名CRC/MIC。
总结果2/2原FAIL保留，未因观测完整或少量内容正确改成成功。观察版本改变指令/
记录布局并增加3时钟采样；不能将与上一无分项版本的28/1对73/68差异归为确定的
采样影响、性能改善/恶化或无线变化，更不筛除G305差结果。

406 source jobs全部profiled、partial0/invalid0/saturated0；4份prefix/端、16份
合计与原SOURCE_JOB/POST的post/index/ticket/owner及flush begin/end逐项闭合。
原生RX失败快照仍只前4/端；8条G失败均source_kind1，捕获时steps2/rx_return0，
即当前本地source的TX已返回、BODY RX guarded pass尚未返回。不是把本地TX与
接收的对端PCM当成同一帧，也不把scope=BODY_RX_GUARD当成纯CPU根因。

新增join.py以同板时间、R1 slot/post/owner关联原生入队与当前source分段：

|已证时间关系|样本数|TX drain开始距当前条件交付目标|TX返回相对目标|
|---|---:|---|---|
|RX在TX drain开始前已入队|5|提前1031..1419us|已晚117..536us|
|RX在TX drain期间入队|3|提前2464..2613us|仍提前400..605us|

全部8条原生入队完成时仍提前目标1900..2177us。前5条说明存在一个具体可改的
调度次序：当RX已经在FIFO且仍有~1ms准入余量，当前代码先执行TX，之后才进入
BODY RX准入。后三条则需另查TX内到达及RX guard耗时，不能用一个前置检查自动
结案。原生入队到目标和本地目标是条件投影，不是精确空口r1/物理时延上界。

逐段墙钟（含IRQ/抢占/观测，max来自不同作业，不能把四个max相加称峰值）：
G301/G305的aggregate max会话刷新1139/1247us、TX2688/2666us、BODY RX2581/
2011us、core fallback/return1300/1220us。前4作业G的TX886..2064us、BODY RX81..
1455us；T的TX1308..1651us、BODY RX94..115us。使用已存在的SERVICE_SDU_RECEIPT/
TX_ACCEPT还可继续拆分TX窗口/原生copy，不因此将TX drain全称为memcpy。

公开提交406次=397 UNCONFIRMED+9 TIMEOUT，cancel/failed0；native ledger实际
submitted/programmed/returned/collected均397，native expired0，最终FREE2。
这9次本地TIMEOUT发生于未成功下交原生的路径，不能说397安全退休等于406空口
成功，也不能直接定为100ms业务期限耗尽。正常STOP eligible尾帧9/9实际消费、
取消0，最终RELEASE/4端13 owned字段及公开池0/credit2/CPU恢复；没有SDK再次
START或安全恢复新结果。Host有界检查点峰值4084/8192B、overflow0，非完整上界。
实际源首末跨度0.989366..1.019806s；1000ms为G本地STOP触发、30s仅观察。
无LA/校准E2E/音频板RF/第三方结果，E310仍309，未修改接线。

原始数据：artifacts/ws63-audio/readiness-source-flush-phases-20261119-r1/预冻结
计划/两轮driver，control/flash/snapshot-source-flush-phases-*-20261119-r1；独立
review.json、failure-flush-joins.json、summary.json、observer-tools冻结及293输入
SHA在source-flush-phases-hardware-20261119-r1。候选C/H已与提交1f3e1b82逐项匹配，
固件full SHA见上节和正式pcm-source-flush-phases.json。复现（只读离线）：
`python3 artifacts/ws63-audio/source-flush-phases-hardware-20261119-r1/seal.py`。
最后板上G305/T301均1f3e1b82取证固件，已退休；不是将取证版设为产品能力。

下一最小实现选择：优先在公开TX drain之前复用原有有界native RX ingress，
保留TX后的周期派发/正式回调。前置阶段不能执行应用逻辑或绕过父/角色/安全/
STOP/同步/资源检查；不改2ms/r1/缓存/credit、不用RX skip、不过期重标记身份。
需要验证core正在/尚未polling的上下文、peer/应用STOP及慢RX情况下TX提交失败/
资源归还，保持实际adapter完整SDU receipt与原采集窗口语义，不以新顺序伪造更早
receipt或掩盖原生拒绝。先用相同1f观测配置做冻结A/B与角色交换，再考虑TX期间
入队3条及RX guard其余开销；不要先叠加cache/预算/PHY等其他变量。该项尚未
实现/硬件通过，原FAIL/补零逐帧未知/UNCONFIRMED/M0～M5/高格式低时延/AUTO/
恢复/安全/SLE/长测继续未完成，goal ACTIVE。

## 2026-11-19 TX 前原生 RX 准入候选软件冻结

依据1f两角色中5/8失败的RX已经在TX前排队，新增默认OFF的明确实验选择
`--pcm-pre-tx-ingress`。只允许既有secure BODY task/POST/trace/envelopes、显式
正常OPEN预算及F=B+4组合。它不是第二套IOB入口：在原session/security刷新后、
public TX poll之前，调用同一个`ws63_service_channel_poll_rx_entry()`，预算仍1。
原FIFO custody、标准BODY拆头、父/角色/安全/同步/STOP/owner检查都保留。

前置helper检查相同Host任务、无ISR/服务重入、core尚未polling、stream代次及
pending owner/map事务；STOP/非STREAMING或不适合的状态只gate。它仅在原timed
assembler准入，不调用periodic/core/app/sink poll。之后TX走原control/deadline/
resource和native live security复核，仍由原TX后BODY task pass执行周期交付及
正式回调。没有改r1/2ms/cache/credit/PHY/载荷/封装，未伪造较早的adapter receipt。
BUSY/错误保留已接受的公开TX副本；后续正常取消/退休归还credit，不强清。

新增每个既有channel owner的PRE_TX_INGRESS调用账，checks=runs+gated+errors，
预算1、代次/epoch、saturation及dispatch=deferred在原退休报告输出；是调用次数，
不是SDU/应用交付次数。原RX_ENTRY计数还包含这些调用，stage5仍为native ingress
逻辑阶段，不能再把全部runs当成Host入口次数。SOURCE_FLUSH三时钟位置不动，
显式pre_tx_ingress选择使第2段解释为“前置RX+TX drain”，避免继续叫纯TX时间。
manifest/campaign/配对校验及scope新字段必须一致，缺证据/误选/错owner不能通过。

组合验证两池各26相关ASan/UBSan通过：实际native FIFO→BODY→assembler的budget1、
即使到交付时刻也不派发应用、core polling/ISR/异任务/旧代次/parent pending拒绝；
原正常STOP/START两循环/慢回调及资源夹具继续。公开platform/core/session验证
前置STOP、100001us慢处理导致新鲜期限拒绝、BUSY/错误不下交原生、保留副本后
原正常fault/取消回收及credit回2，已有completion/callback-submit回归保留。
初次测试错误地认为公开已接受副本仍有2 public credit，实际应为1个reserved；
断言已纠正并额外验证槽仍QUEUED，未改生产credit语义。原失败日志保留。
Controller/传输/crypto/clock/退休仍是夹具；模型不算SDK重启/硬件回归通过。
1421项工具通过；两SDK通过，223生产C/H冻结且相对1f仅platform、channel C/H、
session C/H共5文件变化。SRAM输入127573B（+16，段内padding不等于struct大小），
选定OPEN2896B不变，非全RAM/栈峰值。ELF有唯一前置helper调用及原TX调用，
source/model证明顺序；静态callsite不是实时性/频次/硬件执行证明。

固件signed SHA node1 c364185e604dfce1a87a2408794bb46d9caf55aee254936ee28257e0603c2c4d；
node2 3d9c792a251635aa9ca4d47aa0d612bac7719d5621fb48ae847d22389a9df2d4。
源码/命令/JUnit/初次断言失败/两SDK/栈/linked-pre-tx/candidate-freeze在
artifacts/ws63-audio/pre-tx-ingress-software-20261119-r1。主机selected targets使用
仓库native_stubs，不能把未使用的SDK header hint当ABI验证；实际SDK另行构建。
正式配置pcm-pre-tx-ingress.json冻结A=1f同三时钟观测、B=当前候选，以及A301/
B301/B305/A305四轮；1000ms G本地STOP触发/30s观察，实际源跨度单独报告。
上轮1f两板296字段一致/资源静止/CPU恢复，见readiness-pre-tx-ingress-20261119-r1。
软件提交后立即按冻结顺序实板，不以新模型替代；当前尚未宣称硬件改善或M0～M5。

## 272d6256 TX 前 RX 准入四轮实板：接收改善与发送过期分开

预先固定的A301/B301/B305/A305全部执行，没有中途改代码、重试或筛除失败。
A=1f3e1b82同三时钟观测，B=272d6256前置原native FIFO budget1；两臂均正常
OPEN H2000/A8125/R6500、BODY3/native323/PCM320/MIC4/TXPD327、F=B+4/D=F+3、
10ms/60ms缓存/本地2ms/credit2/PHY不变。两端wire、正常安装/首8事件map、
TXPD和8传输方向首BODY内容一致。软件/构建是上一节，不重跑/冒充新硬件。

|轮/臂/G板|G正式=消费|T正式=消费|G/T补零|G/T准入晚|G/T迟派发|G/T本地TX过期|
|---|---:|---:|---|---|---|---|
|1/A/301|56|97|33/3|40/0|0/3|0/0|
|2/B/301|86|95|13/5|12/0|0/0|5/0|
|3/B/305|78|92|18/8|17/0|2/0|7/0|
|4/A/305|32|99|60/1|67/0|0/0|1/0|

A合计284正式=消费（90880业务字节），B351（112320字节）；内容错误/重复/ISR
应用回调0，32份有界callback CRC独立重算一致。A准入晚107/B29，A补零97/B44，
迟派发A3/B2。两种角色下B的G侧拒收较本轮A少，但有限短轮、指令/布局扰动及
跨轮变化不能当持续性能证明，更不能以此通过>=99.9%或完整实时预算。四轮原
总FAIL都保留，G的r1首4身份覆盖仍失败；B/T301还有分项观测FAIL。

B的405次PRE_TX_INGRESS checks=runs、gated/errors/saturated=0、budget1、
dispatch=deferred，均绑定正确parent/stream/epoch。它是调用账，不是405次收到帧。
与源码/实际C模型一致，应用仍在post-TX派发；没有将TX前RX准入等同于正式回调。
B两轮实际公开提交405=393安全退休UNCONFIRMED+12本地TIMEOUT，A403=402+1。
这12次未下交原生不能命名空口失败，也不能说只是“没有RX证据”；pre-RX排在
TX前会占用本地准入窗口，需要继续验证这一权衡，不能只优化接收统计。
native ledger795次submitted/programmed/returned/collected逐端闭合、native
expired/cancel/security0、终态FREE2。UNCONFIRMED未改为OK；795退休不是795对端
应用交付。B原生RX error descriptor3，原始状态0x8081，A0；未核实位义，不叫
CRC/MIC/flush或无线丢失，也不与44补零做未经逐帧关联的全归因。

source_flush A403/403完整，B406 completed中405 profiled、1 partial、invalid0。
具体是第3轮T301 completed103/profiled102/partial1，公开submitted102；只能
确认有一个源作业未具备完整flush标记，现有前4记录不能证明是哪条停止路径。
原selected_source_flush_evidence=false保留，不因STOP或计数吻合豁免。B每次
实际执行过的pre入口账完整，不等于整轮source分项完整，两者分开报告。

已有前4失败/R1_RX_CHAIN按同板post和slot关联16条G失败：A7条在TX段内发布、
1条发布早于TX开始；B8条都在“pre-RX+TX”混合段内发布，捕获均steps2/BODY RX
guard。B的FIFO等待1316..1627us、取出至决定698..1025us；A相应1361..2334us及
287..736us。没有pre-RX返回单独时钟，不能将B8条武断称为“都在TX期间到达”，
也不能把local TX的源ticket当成收到的对端SDU；全部是含IRQ/抢占的本地墙钟。
这说明单次前置检查未覆盖混合段内新增RX，不能通过准入晚减少即宣布问题消失。
旧submit500us预算仍有7条明确反例（receipt区间下界>500us）；另1条448..777us
跨门槛仅为未决区间，不计已证反例。source3000/Host2000也未得到上界证明。

正常STOP eligible尾帧33/33实际消费、取消0。8端最终RELEASE后13 owned字段、
公开TX/RX池全部0、credit2、CPU已恢复；无强清或仍借用资源重烧。STOP报告是
本地最后状态，未新增中途关联读回/再次START证据。SDK正式周期restart/recovery
仍未开放，不把模型两循环或终态0当成其已通过。Host有界检查点最大4212/8192B、
overflow0，非完整安全/异常栈上界。实际源首末0.989293..1.019413s；G1000ms是
本地STOP触发，30s只是观察，未执行1h/24h/1000轮/100次恢复。

独立重核保留所有原控制FAIL、manifest/签名/烧录身份、原始UART及退休snapshot：
`artifacts/ws63-audio/pre-tx-ingress-hardware-20261119-r1/`内冻结observer-tools、
review.json、summary.json及329项input-sha256.json。计划/driver/静止检查在
readiness-pre-tx-ingress-20261119-r1；4轮control/flash/snapshot-pre-tx-ingress-*
目录保存原件。B源码272d6256、A源码1f3e1b82逐项冻结；signed全SHA见上一节、
pcm-pre-tx-ingress.json及matrix-plan.json。离线复现不访问设备：

```sh
python3 artifacts/ws63-audio/pre-tx-ingress-hardware-20261119-r1/seal.py
```

最终板上G305/T301均留A/1f3e1b82取证镜像，资源静止/CPU运行；没有将未验收B
设为默认产品路径。未改RF/E310309接线，无LA/校准E2E/跨芯片互通新证据。
F=B前置区旧8轮不重复，唯一空口封装仍未闭合但不阻止软件/两板协议推进。
下一沿现有Host工作入口分析混合段内RX等待与本地TX准入，不先增加队列、credit、
时钟预算或改r1/缓存/2ms。继续接续正常更新/SDK正式START复用及安全恢复，原
高格式低时延/AUTO/安全/SLE/长测/M0～M5全部未完成，goal ACTIVE。

## 2026-11-19 将原 native TX frontier 接入正式周期 BODY 候选

接8f731632原四轮。B的12次本地TX过期，scope示G301 publish5；G305 publish6/
select1，entry_late0、clock_late1。前4拒绝样本中，选择已成功且完成SDU receipt
仍在窗口内，随后publish返回TIMEOUT；大多数不是100ms业务deadline耗尽。
现有记录不能继续分清view/调用等待、IRQ进入、live/security guards、copy或
publication哪一段越过不变的collection cutoff。不是因为对端没收到而猜发送失败。

复用已存在的`--pcm-tx-native-frontier`，增加严格允许的secure pre-TX BODY分支，
不是新发送入口。现有native owner在每次owned attempt额外3个任务TCXO时刻，
复用原acceptance三钟；只有同一个当前scalar attempt及原四份rejection冻结记录。
原cold `SERVICE_REJECT_NATIVE version=1`任务输出，不加活动流print/PCM池/队列。
现有geometry/receipt/counter/security/EM overlap/align4/容量/MIC/失败零副作用/
真实退休/恢复P₀/credit保护不动。223份生产C/H相对8f逐项相同，仅SDK编译配置
显式启用已有条件分支；F=B+4、BODY3/native323/PCM320/TXPD327、正常OPEN H2000
A8125/R6500、10ms/60ms/本地2ms/credit2/PHY均与上一B一致。

边界：enter_us在owned entry、locked_us在IRQ排除调用返回、eligible_us在原
copy_begin、copied_us/published_us用原三钟；unlock_us历史名仅为finish采样、
仍在真正restore之前，不能当实际IRQ恢复或masked区间完整上界。BODY prefix/view
检查及调用准备在inner entry之前；用selection→entry括号观察，不把它叫memcpy。
记录为含IRQ/抢占/观测的墙钟，增加时钟会扰动，不是未扰动性能A/B或CPU/WCET。
未能按精确owner/ticket取回attempt仍FAIL/UNKNOWN，不编造未到达时刻。

manifest/campaign已有native_frontier_version1现用于严格BODY准入和两端一致性。
必须pre-TX/flush/timing2/secure及原布局，不能混F=B/opaque/其他新策略。正式
periodic observer接已有tx_frontier_observation，要求scope/四份有限拒绝、原始
结果/serial/身份/到达位/钟序；缺证据或未选择却出现native tag均失败。0拒绝只
能证明记录作用域完整而分支未触发，不能说所有失败已验证或TX成功。

SDK第一次未准许烧录：链接审计原用地址递增判断“三钟→发布”顺序，GCC将首
clock块放在函数后部，实际通过跳转先执行。保留失败ELF/日志；未改C或删检查。
审计改为对实际反汇编指令构造direct branch/local outline graph，跟踪有界返回栈
和C,C,P,C顺序，所有可达publication出口必须有最后clock。缺钟/重复/错序、
条件旁路、未知间接/外部跳转或图上限均拒绝；正常早拒绝不要求publication。
external callees为opaque returning calls，不证明可行性、循环终止、ROM/硬件。
新增非线性布局及破坏分支反例；旧1f/pre-TX两个真实ELF也保留全部核查通过。

两池各8相关ASan/UBSan模型通过，复用native owner和实际service SDU/BODY路径：
前置metadata/EM别名拒绝、内容/长度边界、copy失败、pause/resume、在途取消及
metadata→owned handoff重新复核；分配器、clock/security/constructor/退休仍为
夹具。首轮LeakSanitizer受ptrace限制失败，按现有test_host.py约定detect_leaks=0
重跑，ASan/UBSan保留，未修改生产所有权断言。首工具测试对先命中的原布局guard
错误期望字符串已纠正，原失败保留。最终1425工具通过；两SDK r2通过、实际ELF
native observer和接受顺序审计通过。静态音频SRAM输入127941B，相对127573增加
368B（session288/native_tx80，非PCM缓存），不含全厂商栈/堆/Controller EM等。
选定OPEN retained2896B、入口reservation和2928B，与原路径相同，非栈峰值证明。

signed SHA node1 2cd6e501ec580dc00b8f1f7d86cacd4b5bf7b34332d32463725b5d044d8f601f；
node2 600ec6c984c0570ab2036db5b1c65d2b6cd70e36e3f14af5a3b66cd38904353d。
原始source/初次LSan/CLI和链接拒绝/最终JUnit、工具、两SDK命令、静态指令与
candidate-freeze在artifacts/ws63-audio/body-native-frontier-software-20261119-r1，
最终SDK build-body-native-frontier-node1/2-20261119-r2。正式配置
pcm-body-native-frontier.json保存完整resolved arguments、父recipe SHA及两角色
各1轮预定计划。软件提交后立即实板；1000ms为G STOP触发、30s仅观察，实际源
首末另计。preflight两板旧A镜像296字段不变/资源静止/CPU恢复，见
readiness-body-native-frontier-20261119-r1；当前没有本候选硬件成功声明。
原FAIL、唯一RF封装/第三方、SDK再次START/安全恢复、高目标/AUTO/SLE/长测及
M0～M5继续未完成，goal ACTIVE。

## 7d19d116 native frontier 两角色实板：窗口耗尽不是单一复制问题

固定G301/T305、G305/T301各1轮均完成，未重试。仍为上一节冻结的secure pre-TX
BODY候选，标准OPEN A8125/R6500、F=B+4、native323/业务320、10ms/60ms/2ms/
credit2/PHY不变。三个额外native时钟是诊断扰动，不将与上一observer-OFF轮的
数量差异归因于确定性能变化；本轮不是另一个缓存/时隙/phase试验。

|轮/G板|G正式=消费|T正式=消费|G/T补零|G/T准入晚|G/T迟派发|G/T本地TX过期|
|---|---:|---:|---|---|---|---|
|1/301|64|75|31/24|35/0|0/0|25/0|
|2/305|58|81|40/16|40/0|1/3|15/0|

合计278正式=数字消费、88960业务字节；endpoint逐帧内容错误/重复/ISR应用回调
计数0，16份有界callback CRC独立重算一致。正式API及标准BODY组内SDU身份/
完整重组/周期交付实际执行，不拿native capture当正式回调。两轮正常wire/真实
安装/首8事件map与4方向同包BODY323及TXPD一致。仍111补零、75准入晚、4迟派发，
3原生error descriptor原始0x8081不叫CRC/MIC/flush/空口丢失；UNKNOWN/STOP分开。
两轮原总FAIL保留，没有因新的诊断完整而改变PCM质量结论。

410公开提交=370安全退休UNCONFIRMED+40本地TIMEOUT，native submitted/programmed/
returned/collected逐端闭合370、native expired/cancel/security0、终态FREE2。
外层scope计数为selection8/publish32，无group/clock失败；不能把40称为100ms
业务deadline到期或空口失败。内层仅G前4/端共8条有精确ticket/owner/serial/
reached clocks，omitted共32；T无拒绝样本，只证明记录完整而分支未触发。

|8条已捕获的实际拒绝位置|数量|证据含义|
|---|---:|---|
|选择失败，未到native submit|1|attempt字段为0/read为负，不伪造内层时刻|
|native入口采样时窗口已过|1|selection→entry墙钟781us；不能全部称prefix编码CPU|
|locked→eligible期间越过窗口|1|fresh guard区间142us，copy尚未执行|
|owned copy期间越过窗口|2|copy区间88/89us，未发布|
|publication期间越过窗口|3|copy仍在窗口内，publication采样越界，原tentative QUEUED回滚|

七条publish样本中，6条selection→entry为125..138us，另1条上述781us；进入IRQ
排除后的eligible guard为127..166us，copy达成的样本88..90us，publication达成
样本57..60us。全部是局部墙钟、含采样成本及允许的抢占，不是纯CPU、IRQ最坏
占用或未来上界。finish到外层返回另含lease abort/调度等待，不能把整个
`native_interval_wall_us`945..1158us称为memcpy。8条外层finished都早于100ms
deadline；具体拒绝为不变collection窗口，保留原TIMEOUT契约，未统一改OK或
UNKNOWN。剩32条只有外层阶段计数，不能套用这8条比例完成逐帧归因。

两G第一源ticket1/frame0分别在selection或copy检查被拒；第一真正下交的native
包为ticket2、SOURCE_SCHEDULE index1，BODY仍000a00+原320B frame1，TX/RX的
完整323B SHA一致。独立first-source-join.py按冻结首包/原ticket/source index
核对，不挑后续“更好包”或改payload。原“首包是frame0”检查仍false；原
owned_acceptance/absolute_source_schedule检查失败也全部保留，不以补充解释
豁免验收或把所有旧检查都认定误报。组内SDU ordinal0仍是协议输入，index1
只是源PCM模式的审计标识；旁路join不参与接收/重组或业务判定。

410 source jobs分项均profiled、partial/invalid0，pre-TX owner账完整/无错误。
11个正常STOP eligible尾帧全部数字消费、取消0；4端最终RELEASE后owned13字段/
public TX/RX池0、credit2、CPU恢复，无强清借用资源。Host有界检查点峰4468/
8192B、overflow0，非全部安全/异常/加密路径上界。SDK正式再次START/断链安全
恢复仍无新通过。实际源首末0.988293..1.039475s，不是30s持续PCM；未执行
1h/24h/1000次启停/100次故障恢复或外部校准E2E/RF/第三方互通。

冻结source=7d19d116，固件signed SHA见上一节及pcm-body-native-frontier.json。
计划/driver/烧录/30s采集/retired snapshot保存在readiness/control/flash/snapshot-
body-native-frontier-*-20261119-r1；独立观察器冻结、review、first-source-joins、
summary及298输入SHA位于body-native-frontier-hardware-20261119-r1。离线复现：

```sh
python3 artifacts/ws63-audio/readiness-body-native-frontier-20261119-r1/freeze.py
python3 artifacts/ws63-audio/body-native-frontier-hardware-20261119-r1/seal.py
```

这两个命令只重读冻结输入，不访问设备。最终G305/T301均留7d取证候选、已退休，
不是把instrumented构建宣布产品默认。E310仍309，未动接线/ES8311/逻辑分析仪。

下一实际优化优先核查现有Host中已到期source的执行顺序：目前source位于原
SSAP/LLCP/属性/鉴权/完整channel/public遍历之后，随后还有session refresh和
pre-RX。目标是在已知安全状态下优先有界生成/接受，并在下交前保持新鲜的
session/STOP/parent/security/credit/collection检查；必须处理旧事件/慢回调及
credit尚未退休的情况，不能先删live guard。RX继续正式任务交付，不能为TX
丢掉已有RX或在ISR执行应用。不单移source phase、r1/2ms/cache/credit，也不
把过期SDU重定向到下一组。保留本候选和旧基线作对照，再按原优先级推进SDK
START复用/恢复、正常参数更新与AUTO。原失败、高格式低时延/安全/SLE/长测/
M0～M5继续未完成，goal ACTIVE。

## 2026-11-19 到期源优先调度候选软件冻结

接1c91341b。原source在完整SSAP/LLCP/属性/鉴权/channel/public后才运行，随后
session/pre-RX又消耗collection余量。新增默认OFF `--pcm-source-priority`，仅
接受既有secure pre-TX BODY/native-frontier观测组合；不是新源任务或发送入口。
在原Host入口BODY service之后、bulk control之前，仅当相同parent、端点STREAM、
公共STREAMING、无pending/fault/STOP、startup对齐完成且绝对next due已到时，
调用同一个audio_pcm_endpoint_poll。它继续收集真实退休credit、重复检查peer
STOP/状态/时间，并生成原PCM；不提前生成、不重选origin或已接受SDU目标。

control的pcm_priority_pass复用原flush：session/peer STOP/security刷新、bounded
pre-RX、public TX及新鲜native guards/collection、post-TX正式RX均保留。若本次
ran=1，当前Host尾部跳过第二次source poll/flush；原bulk控制/public poll/时钟
观测仍继续。启动对齐、未到期、本地时长结束、STOP/故障/代次不匹配等场景不
从该候选生成帧，原正常尾部负责生命周期。处理期间收到STOP仍由原credit/
core/session栅栏阻止新提交；中途回调改变阶段不强清资源。晚到源仍按原index/
跳帧规则和nominal+100ms期限，不通过移phase、r1/2ms/cache/credit或下一组重试
隐藏过期。标准BODY3/320B/10ms、F=B+4/MIC/正常OPEN A8125/R6500/PHY不变。

固定24B端点调用账随原endpoint快照退休输出SOURCE_PRIORITY：checks=runs+gated+
query_errors，另有poll_errors/saturated；parent/session/stream明确。Calls不是
SDU，未早执行的正常tail仍可能产生帧；不能把runs等同交付。显式metadata/两端
选择/冷记录必须一致，缺失、误选、owner错误、溢出或错误计数不通过。source
作业mark拒绝/重复、原phase/R1、正式回调/消费和资源继续独立检查。

实际C模型复用原endpoint/core全生命周期及control stop/init模型，再覆盖due前/
恰好due、重复query、startup、context/ISR/回调重入/旧parent、collect时STOP、
主动STOP、本地结束、慢生成跨周期、时钟/溢出/旧stream及credit查询失败。实际
control helper验证原flush/mark先后，BUSY/no-credit/full容许，producer失败不
flush，security失败保留结果。backend/clock/timer/native退休为夹具，控制辅助
边界模型不等于完整SDK Host调度。两池各8相关ASan/UBSan通过；首轮control夹具
缺BODY宏和SDK头而编译拒绝，已按真实边界补齐，原失败/源快照保留，无删guard。
1427工具通过。SDK实际ELF验证早期route在bulk前、原producer/tail及session/
pre-RX/TX/post-RX复用；静态审计明确未证明整个once-per-Host dataflow/WCET，
该部分还需运行期source job账及实板验证，不能仅因callsite存在宣布成功。

223份生产C/H冻结，较1c仅audio_control.c、audio_pcm_endpoint.c/.h三文件变化。
两SDK通过；音频SRAM输入128013B（+72，为24B端点账及两份原退休快照），非PCM
池增容/全厂商RAM。选定OPEN retained2912B（+16）、入口reservation和2944B，
增量在control入口，非栈峰值。signed SHA node1
5dc07929438e16280fa166a43719b4ab7a2afd19dc19e9fdf00816b419fa269c；node2
77c581d1f92e0ef7295fe04819df0d3a8eba9f3c48863b938ad5bc3d5e4d15c8。

原始source/source-r2、初次编译拒绝、最终checks-r3/JUnit、tool-tests-r3、两SDK
命令/ELF/link audit/栈和candidate-freeze位于artifacts/ws63-audio/source-priority-
software-20261119-r1；正式pcm-source-priority.json保存完整resolved参数、父
recipe SHA、A7d/B新镜像及A301/B301/B305/A305四轮。G本地STOP触发1000ms，30s
是观察，实际源首末另计。readiness-source-priority-20261119-r1已核对上轮7d
两板296字段不变/资源静止/CPU恢复。软件提交后立即实板，不继续模型替代。
当前未声明本候选硬件改善；所有原FAIL、高目标/AUTO、SDK再次START/安全恢复、
RF唯一封装/第三方、SLE/安全/长测/M0～M5继续未完成，goal ACTIVE。

## fffe72df 到期源优先调度：四轮角色交换实板

冻结顺序A301/B301/B305/A305全部执行且无重试。A为7d19d116，B为fffe72df；
两臂均原pre-TX ingress/native-frontier/BODY路径，仅B优先执行已到期源。同一
320B/10ms/60ms/2ms、正常OPEN A8125/R6500、credit2、PHY、F=B+4、BODY3/MIC
及验收器，未追加前置区新布局、RF或其他板操作。两轮B的正式路径仍为真实
native FIFO→标准BODY解析/SDU身份/完整重组→周期交付→任务应用回调→数字sink。

|轮/臂/G板|G正式=消费|T正式=消费|G/T补零|G/T准入晚|G/T迟派发|G/T本地TX过期|
|---|---:|---:|---|---|---|---|
|1/A/301|80|65|16/31|17/0|3/0|35/0|
|2/B/301|81|100|17/0|11/0|8/0|0/0|
|3/B/305|93|99|7/1|2/0|6/1|0/0|
|4/A/305|87|68|11/32|10/0|2/0|32/0|

A合计300正式=消费/96000业务字节、90补零，B373/119360字节、25补零。endpoint
内容错误/重复/ISR回调计数0，32份有界正式callback CRC独立重算一致；有界样本
不等于导出了全部PCM。四轮原总FAIL及旧owned_acceptance/absolute_source等
失败均保留，不据B的单向100/100宣布持续99.9%或端到端时延通过。A1第一实际
native包对应后续源frame而非frame0，原首包模式检查false仍保留；8方向同一
首包BODY323的TX/RX SHA关联一致，不选更好包替换。BODY头仍000a00，组内SDU
ordinal0不等于全局源序号；旁路关联不参与运行期接收或业务判断。

408次A公开提交=341安全退休UNCONFIRMED+67本地TX TIMEOUT；409次B全部进入
原生路径并安全退休UNCONFIRMED、本地TX过期0。此处改善是有限样本collection
准入结果，不改成空口OK，也不证明以后不会过期。native submitted/programmed/
returned/collected逐端闭合；最终FREE2/queued/inflight/DONE/cancel/security0。
A有8条bounded frontier拒绝样本、omitted59，B没有拒绝样本；不能把没有拒绝
解释成新硬件状态语义。原生RX error A1/B0，原始位语义及UNKNOWN不改。

B的四端SOURCE_PRIORITY调用账分别checks/runs/gated=278/100/178、365/8/357、
280/100/180、356/1/355，query/poll/error/saturation0。209次early endpoint调用
不是409个SDU；T大部分帧仍由原正常tail产生。817 source jobs全部profiled，
partial/invalid0。B G的生成最大包围75/76us，但整个源标记Host callback仍可
超过3ms，源job有限最大7127us；18个有界生成→底层完整接收包围下界已超过
500us模型，不能用更早的生成位置授予Host2000/source3000/handoff500可靠上界。

B保留13准入晚、15迟派发。前4/端的9条失败现场中，2条在post-TX BODY guard，
5条flush step3（core fallback或flush返回之后），1条无同源post、1条精确前一
source post；不是都在bulk控制，也不能继续归因于已经取消的17ms打印。当前
部分完整帧在早期检查时尚未到交付目标，随后完整core/control遍历越过deadline
的具体耗时仍需按现有边界辨认，不先改r1、2ms或播放缓存。记录区间含IRQ/
抢占/探针，不能叫纯CPU。8个bounded同板RX入队/失败join及未知情况原样保存。

34个正常STOP eligible尾帧全部实际消费，取消0。八端最终RELEASE后owned资源/
public TX/RX池0、credit2、CPU恢复；STOP_TAIL的associated=0不证明中间保留
通道或再次START成功，restarted_us=0。SDK正式再次START/安全恢复仍未开放，
不能以这些终态资源或模型结果替代。Host有界检查点峰4180/8192B、overflow0，
不是完整峰值或所有异常路径上界。实际源首末跨度0.988267..1.039514s，30s仅
观察，不是持续PCM；未执行1h/24h、1000启停、100故障恢复或校准E2E/第三方。

完整source/固件SHA与参数见pcm-source-priority.json及上一节；实际A source7d、
B sourcefffe。readiness-source-priority-20261119-r1保存冻结计划、每轮命令及
安全终态；control/flash/snapshot-source-priority-*保存所有原UART/失败/烧录/
296字段退休读数。source-priority-hardware-20261119-r1保存冻结观察器、review、
summary及328个输入SHA。复现只读离线分析：

```sh
python3 artifacts/ws63-audio/source-priority-hardware-20261119-r1/seal.py
```

seal检查门控账checks=runs+gated+errors，不把门控误写成每次必须执行；原正式
观察器及质量判据不变。最终两板为A7d候选G305/T301且已静止，不设为产品默认。
下一按上述已有失败阶段核查完整RX交付在Host中的服务边界，优先复用现有有界
入口；不盲增队列/credit或引入新封装。前置区F=B已完成的单变量硬件对照不重跑。
RF唯一封装责任/第三方兼容未闭合，E310仍309。高格式低时延/AUTO、SDK启停恢复、
安全/普通SLE/长测及M0～M5仍未完成，goal ACTIVE。

## 2026-11-19 接4ec73f16：已持有BODY的控制边界交付候选

复核上一轮B的5条kind2/current/flush step3现场，按同板R1 slot/Host post关联：
post-TX服务结束时距本地条件目标184..785us，后来派发均错过原target+2000us。
其中4条在flush返回时已越过target，距deadline仍387/455/1491/1532us，另一条
距target仍747us。只证明前一次检查尚未到期、后续遍历没有及时交付；不把它
全部归因于LLCP、CPU或空口。原5条FAIL与source-priority-hardware原始UART、
先前328输入索引保留；本增量prior-deferred-delivery-join/rationale-sha256明确
引用原件。没有改变r1投影/2ms含义，也没有将latest_us当作已校准物理时刻。

新增默认OFF --pcm-body-control-service，只允许原source-priority/pre-TX/native-
frontier/BODY隔离组合。复用同一个audio_service_session_body_task_service，
boundary0入口、1post-TX保持原义；2在LLCP之后/属性之前、3在父鉴权之后/
普通channel之前，跳过native FIFO入口，仅对已经持有的SDU执行原due_owned。
没有第二个RX队列、source/定时器/信用或新的周期交付器；绝对目标/截止点不变。
完整SDU才可成为有效正式交付；不完整SDU仍沿原deadline输出LOST，计入失败，
检查点不制造缺失片段或把补零算接收。最多沿用AUDIO_RX_SLOTS个SDU的有界遍历。

原parent/代次、接收STOP admission、native control/terminal、安全、radio与状态
复核全部保留。BUSY只记录deferred，不执行应用回调。成功后仍通过同一固定
public RX slots/任务worker及回调后的STOP栅栏；不拉取更多FIFO，不推迟后帧。
故障/STOP/旧generation等仍走现有门控/退休，不借机清零资源。源优先次序、
F=B+4/标准BODY3/native323/MIC4/PCM320、10ms/60ms、2ms、正常OPEN A8125/R6500、
PHY和credit2保持相同。额外安全检查可能自身消耗预算，实板对照才判断净效果。

只新增2个32位owner lifetime计数（calls[2]/[3]），cold BODY_CONTROL_SERVICE
输出after_llcp/after_auth；原BODY_TASK_SERVICE保持version1，四类calls之和与
gated+deferred+dispatch_runs对账。显式paired metadata及scope/owner/epoch、零
errors/reentry/running/saturated、两检查点均执行和298字段退休快照独立校验；
选中但缺记录不通过。Calls不是SDU，observed=true不改变原质量/时限判据。

实际C组合复用native FIFO/BODY解析/重组/周期交付、public callback/digital sink
与两次START/STOP模型。两角色/回调异步STOP及慢3ms回调、due-1/due、父更新、
控制队列/旧代次、ISR/foreign task/reentry及最终credit/资源保留原检查。新增
断言保证boundary2/3即使FIFO有两条合法记录也不取出，只有原入口可取得；
检查点在due时正式交付，STOP后门控。clock/Controller/crypto/TX退休仍是夹具，
模型STOP/START不证明SDK已有此能力。两池各8相关ASan/UBSan模型通过，最终
1429工具通过；source/source-r2、原输入和checks-r2/JUnit均保存。

首个SDK编译成功但链接审计拒绝：GCC将3个BODY调用合为局部单跳尾调用，且
startup/auth共用另一个只含寄存器设置的尾调用。复用已有logical_tail_sites
受限解析（<=5条只读设置、无store/branch/SP/RA改写、非fallthrough、显式jal-ra）
找到真实3处BODY调用与唯一进入stream checkpoint的auth路径；不放宽成任意
跳转/符号存在即可通过。保留首ELF/拒绝日志和重放；第二轮两SDK及实际ELF
审计通过。新的version2检查允许中间两处略过ingress，但所有app路径仍需经过
原held due guard；完整参数数据流、所有CFG/IRQ/WCET不由此证明。

223份生产C/H冻结，较4ec仅audio_control.c、audio_service_session.c、
ws63_service_channel.c/.h四文件变化。音频SRAM输入128021B（+8，仅两计数）；
selected OPEN retained2912B/entry和2944B不增，均不是完整RAM/运行峰值上界。
node1 signed SHA 693d080644549da29a950e8d5cf4c572526d3ada103302d81198b89711e11295；
node2 40867b3fc0557b2f292454a4b453b29928d36088e288c669a15b279b4f569a1e。
正式pcm-body-control-service.json保存父recipe SHA、resolved argv、A=fffe/B本
候选镜像和A301/B301/B305/A305。G本地STOP触发1000ms、30s只观察，实际源时长
另算。两板旧A7d终态296字段不变/静止/CPU恢复；提交冻结后立即实板，不再
追加无关模型。软件/两SDK/初始失败/独立栈/命令/candidate-freeze位于
artifacts/ws63-audio/body-control-service-software-20261119-r1；硬件前安全记录
在readiness-body-control-service-20261119-r1。本节尚未声称硬件改善。

历史准入晚/迟派发/UNKNOWN、TX UNCONFIRMED、两字节错位/源重叠仍独立保留。
E310仍309且未动接线。前置区F=B旧对照不重跑；RF唯一封装/第三方、SDK正式
STOP通道保留/再次START/安全恢复、正常更新/AUTO、高格式低时延、安全/SLE/
长测和M0～M5继续未完成，goal ACTIVE。

## 813f523a 控制边界四轮实板：迟派发与准入迟到的权衡

A=fffe72df、B=813f523a，预定A301/B301/B305/A305全部执行，无重试、无参数混改。
仍为业务PCM320B/10ms、BODY3/native323/MIC4/F=B+4、60ms缓存、原r1/2ms、credit2、
正常OPEN A8125/R6500与原PHY。两臂都优先处理已到期source，仅B增加两个held-SDU
控制检查点。没有启用前置区新布局或将E310/其他板的RF结果移作音频证据。

|轮/臂/G板|G正式=消费|T正式=消费|G/T补零|G/T准入晚|G/T迟派发|G/T公开提交|
|---|---:|---:|---|---|---|---|
|1/A/301|83|99|15/1|7/0|7/0|100/102|
|2/B/301|82|95|12/4|14/0|1/5|100/101|
|3/B/305|79|99|17/1|14/0|1/0|100/100|
|4/A/305|83|100|13/0|3/0|13/0|100/103|

A合计365正式=数字消费/116800业务字节、29补零，B355/113600字节、34补零。
有限对照中G迟派发7/13降到1/1，同时G准入晚7/3升到14/14；T首B轮另有5迟派发。
这不足以支持总交付改善，不能只展示20→7的迟派发或某个单向100/100。原四轮
总FAIL、各旧判据和观察器FAIL全部保留；候选继续默认OFF、只作可复现对照，
不升级为已支持能力，也不把该短测当稳态交付率。不同STOP尾部/源实际长度、
原生错误与未知缺口独立报告，不把上述计数相加为无线丢包。

B四端新检查点after_llcp/after_auth分别276/276、366/366、284/284、343/343，共
2538次；每端entry+post_tx+两检查点=gated+deferred+dispatch_runs，errors/reentry/
running/saturated0，298字段退休读取独立确认。不是2538个SDU或2538次成功回调。
新边界确实走同一个原有due/安全/STOP/public RX路径，无新增FIFO入口。所有
有效接收仍由标准BODY拆头/SDU身份/完整重组/周期交付进入正式任务回调和sink；
8方向首BODY323同包SHA与frame0模式一致、最终TXPD/SED/正常wire及首8事件map
观察一致。endpoint内容错误/重复/ISR应用回调计数0，32份有界callback CRC独立
重算一致；未导出每一帧完整载荷，不据此宣称唯一RF封装或第三方兼容通过。

806公开接受全部进入native，submitted/programmed/returned/collected逐端闭合，
安全退休均UNCONFIRMED，本地TX TIMEOUT/cancel/failed0；不是空口确认。808次
实际生成比公开接受多2：A1的T305源index19、B3的T301源index71分别有原始
SOURCE_REJECT result=-5/AUDIO_E_NO_CREDIT、tx_used2/credits0；各计1次公开拒绝，
不属于已下交native后丢失，不能通过增credit或伪报成功抹掉。安全退休后credit
仍恢复2。A的原生RX error2、B3，原始状态不命名为CRC/MIC/flush或无线丢失。

源flush计时A completed406/profiled405/partial1，B402/401/1；两个partial恰在上述
两端，但没有逐job现场证明就是相同拒绝，不能仅凭计数结案。SOURCE_POST返回
账及source-phase静止快照可完整，不代表缺少的backend/TX/RX子阶段可以补造；
两个source_flush原观察FAIL保留。4个已捕获完整接收包围下界仍超过500us模型，
源作业仍有超过3ms声明的实测；未将有限最大值升级成Host/source/handoff保证。

34个正常STOP eligible尾帧全部实际消费、cancel0；八终态RELEASE后owned资源/
public池0、FREE2/credit2、CPU恢复。restarted_us仍0，associated=0是最终记录，
不据此证明STOP期间保留关联或SDK再次START。Host检查点峰4228/8192B、overflow0，
不是全栈/异常/加密峰值。实际源首末跨度0.989339..1.021491s，30s仅观察；没有
执行1h/24h、1000启停、100故障恢复、校准E2E、独立RF或第三方测试。

固件SHA/软件边界见上一节与pcm-body-control-service.json，source身份明确为
A fffe/B813f。readiness-body-control-service-20261119-r1保存预先冻结矩阵、每轮
命令/安全终态；control/flash/snapshot-body-control-service-*保留全部UART、原
FAIL、镜像与296/298字段读取。body-control-service-hardware-20261119-r1保存
冻结观察器、review、summary及328输入SHA。只读离线复现（不操作设备）：

```sh
python3 artifacts/ws63-audio/body-control-service-hardware-20261119-r1/seal.py
```

最终G305/T301留A fffe固件，均已静止；没有清零借用资源或改接RF/分析仪/ES8311。
这一候选没有被确认为修复。下一步优先审查新边界的无效遍历：当前due_owned在
查询是否有held due前已经执行receive_admission/parent_alive；这是直接源码事实，
不是其造成28次准入晚的计时证明。只在新边界做只读就绪预检有可能减少无效工作，
但必须保证真正交付前仍重新执行原STOP/parent/security/radio/代次校验，不能用
缓存状态许可回调、跳过故障或移动r1。另有receive_identity与task projection的
两次参考获取，是否可使用同一可信参考仍需独立核对，未修改生产路径。
保持有限实板反馈与正常SDK启停/恢复、参数更新/AUTO衔接，不把RF未知或内部
所有字段逆向当长期前置阻塞。高格式低时延、原安全/SLE/资源/恢复/长测及M0～M5
验收不变，goal ACTIVE；本次结果不构成完成声明。

## 2026-11-19 接2baf008f：BODY控制检查点只读就绪预检v2软件冻结

上一v1四轮A365/B355、准入晚10/28和迟派发20/7全部保留。当前无活动实验，
两板仍为fffe G305/T301并正常退休。源码显示due_owned在查看held target前已
调用receive_admission/parent_alive；这不是所花微秒或28次失败的逐帧因果证明。
本增量只调整新boundary2/3的空闲路径，不动普通入口/post-TX或旧due_priority。

原--pcm-body-control-service默认OFF，当前编译实现升级为显式v2：
body_control_ready只读原audio_periodic_next_delivery，空队列或now<原due只能
defer；有到期帧才进入同一个ws63_service_channel_poll_due/due_owned，重新读取
STOP/父身份/代次/时间/security/radio/terminal并执行原周期poll/public RX。
预检的时刻不作为交付/安全许可，不缓存新目标、不移动r1或期限、不接管FIFO。
普通channel/public/control仍在同一Host turn继续，空闲返回不证明父连接健康。
fault/接收关闭/未初始化等特殊状态回到原完整路径处理，非BUSY查询错误及零
时钟仍返回错误；不是用旧状态掩盖故障。未到期期间的STOP/父更新由原普通
路径及下一次实际交付前的新鲜复核处理，不从只读就绪结果执行应用。

320B业务PCM/10ms、BODY3/native323/MIC4、F=B+4及所有align4/容量/唯一所有者/
原地址恢复/安全退休保护不变。正常OPEN A8125/R6500、r1/2ms、60ms、credit2、
PHY/时隙和绝对source轴均未改。完整SDU才有效回调，不完整SDU仍按原deadline
输出LOST；没有加入IB头、RX skip2、聚合、重发或新队列/任务。预检只是减少
无效工作候选，不以本节的软件结果宣称调度或端到端时延已经修复。

6个新增32位计数分为ready_gated/empty/future/due/fallback/errors，和等于两个
control边界calls之和；empty+future不超过原deferred，gated不超过原gated。
实际full due检查数还须覆盖due+fallback。cold BODY_CONTROL_SERVICE version2
及304字段退休快照明确记录这些调用分区，不把ready_due当正式SDU数量；任何
error/溢出/owner错误或缺字段不通过。旧v1/298字段、未选中0/296字段仍独立
校验，不能把旧v1日志解释成新v2已执行。复用旧flag不等于可在当前源码重建
旧v1；pcm-body-control-service.json固定813f源/旧镜像，新recipe明确分离。

实际C组合复用既有test_body_task_control/native FIFO/BODY解析/重组/public/core/
sink和两个START/STOP周期，两角色、异步回调STOP、慢3ms回调、due-1/due等
保持。新断言验证空/未到期不推进full due checks、不取FIFO；到期仍读取实时
child secure。人为rx.busy和clock0各注入1次，私有调用明确返回CONTEXT/DATA、
计数/错误保留，只有测试夹具随后恢复输入；这不是SDK容错重启或错误计数0的
生产运行。两池各8相关ASan/UBSan通过，1431工具通过；旧两个实际ELF审计及
四份v1实板调用账重放不变。Controller/clock/crypto/退休仍为模型边界，不冒充RF。

两SDK/实际ELF通过；链接审计v3核对只读query/clock边、禁止预检中的callback/
native健康许可/发送/分配/日志/通知，并保留原full-guard对app路径的支配检查。
复用已有受限GCC尾调用识别，不宣称完整数据流/全部CFG/IRQ/WCET证明。223份
生产C/H冻结，较2baf只改audio_service_session.c和ws63_service_channel.c/.h。
音频SRAM输入128045B（较v1+24，只是6个计数），selected OPEN retained2912B/
entry和2944B不变，均不是完整RAM/运行峰值上界。
node1 signed SHA 7856b6176ed2cfd632e824fb40f3400847bada56b9b5b1faa5f69e261caf6557；
node2 1ef9878f9a43ea1f3251ca71967fbda465715576c7589e6bf8c366433a3c1430。

软件源/模型/命令/JUnit/1431工具/legacy replay/两ELF和stack/candidate-freeze
保存在artifacts/ws63-audio/body-control-ready-software-20261119-r1。正式
pcm-body-control-ready.json记录完整resolved argv（与v1相同flag、语义2）、父
recipe SHA、A=fffe control-OFF/B=v2镜像和A301/B301/B305/A305固定次序。
G本地STOP触发1000ms、30s仅观察，实际源首末另算。readiness-body-control-ready-
20261119-r1已比对旧fffe两板296字段不变/资源静止/CPU恢复。提交后立即执行
此矩阵，不以继续堆软件测试替代实板。旧v1保持默认OFF，本候选也尚未硬件通过。
旧FAIL/两字节错位/EM源重叠/TX UNCONFIRMED/UNKNOWN各自保留；RF/第三方、
SDK再次START/安全恢复、正常更新/AUTO、高目标/安全/SLE/长测/M0～M5均未完成。

## 95facd5e 就绪预检v2四轮实板：空闲工作减少，质量仍未达标

预定A301/B301/B305/A305四轮全部执行，无重试。A为fffe72df/control OFF，B为
95facd5e/v2；PCM320B/10ms、BODY3/native323/MIC4/F=B+4、60ms、原r1/2ms、
credit2、正常OPEN A8125/R6500/PHY/时隙全部相同。没有同时改封装布局、缓存
或播放目标，也没有把其它设备RF结果当作本轮音频证据。

|轮/臂/G板|G正式=消费|T正式=消费|G/T补零|G/T准入晚|G/T迟派发|G/T公开接受|
|---|---:|---:|---|---|---|---|
|1/A/301|82|99|16/1|5/0|10/0|100/102|
|2/B/301|83|99|16/1|15/0|2/1|100/104|
|3/B/305|87|99|12/1|4/0|4/0|100/102|
|4/A/305|87|99|13/1|5/0|6/0|100/103|

A367正式=数字消费/117440业务字节、31补零，B368/117760字节、30补零。1帧
总量差不能证明交付改善或稳态质量；源/STOP边界和原生错误不同，不作显著性
或归一化稳态丢失率推断。B迟派发合计7对A16，但准入晚19对A10；G301仍15次
准入晚，交换G305为4次。原四轮总FAIL及各旧判据均保留，本候选继续默认OFF、
只留可复现比较，不升级为支持能力。不能把减少调用/迟派发直接写成M2/M3通过。

B四端after_llcp/after_auth为276/276、372/372、279/279、373/373，共2600调用：
ready_gated598、empty1406、future431、due165、fallback/errors0，分区和闭合。
1837次在空/未到期预检结束，未进入full due；165次到期继续走原新鲜校验，
不是165个正式SDU。304字段退休快照与cold v2记录/原gated/deferred/public账
独立一致，reentry/running/saturated/errors0。确证了共同路径减少无效遍历，
没有测得其纯CPU节省、WCET或因果归因到某个准入失败。v1历史结果不重写，
跨两批短测也不把v1 B355→v2 B368当作严格单因素性能证明。

有效正式回调仍来自native FIFO→标准BODY拆头/SDU身份/完整重组→周期交付→
public任务回调→数字sink。8方向首BODY323同包SHA/frame0匹配；真实安装/读回、
正常56B wire及首8事件live map观察完整。endpoint内容/重复/ISR回调计数0，
32份有界正式callback CRC独立一致，不等于每帧独立载荷导出、RF唯一封装或
Hi3322/Hi3372互通。P0=B+2、F=B+4、D=F+3及容量/MIC/地址恢复保护保持。

811次公开接受全部native submitted/programmed/returned/collected闭合，安全
退休均UNCONFIRMED、TX TIMEOUT/cancel/failed0，不能换成空口OK。814次生成
另有3次明确NO_CREDIT公开拒收：A1 T305/index42、B3 T301/index57、A4 T301/
index70，原SOURCE_REJECT result=-5、tx_used2/credits0；不属于下交后的无线
丢失，不扩大credit掩盖。A/B原生error descriptor各4，位含义/UNKNOWN不改。
39个正常STOP eligible尾帧全部实际消费、cancel0；八终态RELEASE后owned资源/
public池0、FREE2/credit2且CPU恢复。restarted_us仍0/最终associated0，不证明
SDK STOP期间保留关联或再次START。没有强清仍可能借用的资源。

source flush：A completed407/profiled405/partial2，B407/406/1；三个partial
各在上述有拒收的端，但没有对应非首4 job的现场，不能只凭计数作逐帧归因。
保留三个原观察FAIL，不补造缺少的子阶段。source-phase静止/返回账完整是另一
证据边界。3个有界生成→完整接收包围下界仍超过500us模型；有限最大值不授予
Host2000/source3000/handoff500的可靠上界。Host检查点峰4484/8192、overflow0，
非全任务/异常/加密栈峰值。实际源首末0.989624..1.030577s，30s只是观察窗口，
未做1h/24h/1000启停/100故障恢复/校准E2E或第三方。

source A=fffe/B95facd，完整签名SHA见上一节与pcm-body-control-ready.json。
readiness-body-control-ready-20261119-r1保存冻结计划、命令与每轮安全终态；
control/flash/snapshot-body-control-ready-*保存所有UART/原FAIL/固件及296/304
字段读取。body-control-ready-hardware-20261119-r1保存冻结观察器、review、
summary、public-source-rejects及328输入SHA。只读离线复现，不访问设备：

```sh
python3 artifacts/ws63-audio/body-control-ready-hardware-20261119-r1/seal.py
```

最终两板为A fffe G305/T301，均已退休，无活动构建/烧录/实验进程；E310仍309，
ES8311/逻辑分析仪接线未动。v2只闭合了空闲预检机制，不能扩大成时延/同步/
持续PCM修复。停止叠加更多检查点变体；接续正式BODY的SDK STOP保留通道→再次
START生命周期缺口，保留本轮Host失败作为并行验收项。两次时间参考获取的
一致性/必要性仍是独立待核查，不以未知内部机制长期阻塞其它协议面。
安全/恢复/正常参数更新与AUTO、高格式低时延、普通SLE/第三方/长测及原M0～M5
要求继续未完成，goal ACTIVE。

## 2026-11-19 320B RX同步checked-copy单变量候选

2026-11-19 320B RX原生checked-copy接入（软件节点，实板待执行），goal ACTIVE
接2d73351f八轮：source预算仍未闭合；不重跑旧控制checkpoint或宣称cache修复。
核对当前320B实际receive_descriptor是volatile byte loop，1440路径已有ROM memcpy_s；
原厂em_rd@137c5e也调用10aeb4。仅新增默认OFF --pcm-rx-checked-copy，复用该现有边界。
全部owner/PD/SED/长度/EM区间/queue-full检查先行；固定RAM槽同步完整复制成功才publish，
随后释放PD/通知Host。失败即使部分写入也不前进head/used、不回调，owned PD释放一次；
不能将释放当应用成功。无额外PCM池/任务/逐帧打印/早解锁，3B BODY和N/SDU身份不改。
字段pcm_rx_checked_copy_version1显式成对，现有native checked bool也须匹配；旧1440
原契约和byte-copy默认保持。新private payload4B对齐施加于全部组件C，非Controller ABI。
复用实际native.c EM/队列/borrower/STOP/退休模型及端到端C retained BODY正式回调/sink；
新增clone只替换copy边界，覆盖地址mod4=0..3、1/2/3/4、319..323及容量/EM末边界、
partial-failure后无发布和恢复。memcpy/clock/Controller等仍夹具，非ROM实际执行或RF。
普通主机13/13相关Clang ASan/UBSan/default LSan、1481工具通过。首轮沙箱LSan/ptrace
错误及误选未构建TX目标保留；补建相关两个TX目标后同检测通过，未关闭LSan。两SDK
及实际FUNC→唯一ROM10aeb4读回审核待最终冻结；不拿静态边/模型当硬件时延证明。
固定8轮A301/B301/B305/A305/A305/B305/B301/A301，每端两代名义3s，40s仅观察；
A=5f3b4924原字节复制，B仅Rx checked-copy、identity cacheOFF，其他参数/热路径不变。
构建和必要审核/静止边界完成后直接实板，不继续叠加不相关模型。F=B+4/D=F+3/P0=B+2、
320PCM/323BODY/MIC、r1/2ms/60ms/credit/无线及原资源恢复保护不改。不称复制优化已
解决Host迟到；RF唯一封装/第三方/完整周期join/E2E/恢复/SLE/高目标/AUTO/长测/M0～M5未完。
证据rx-checked-copy-software-20261119-r1、recipe pcm-body-rx-checked-copy.json；详细
接入与结果并入post-phase-budget.md，不另起计划。

软件最终冻结补充：两份SDK r1及唯一ROM10aeb4调用审核通过，450份C/H/CMake与冻结源码
相同。组件SRAM输入135640B、OPEN选定2912B，两端一致，非整机RAM/栈峰值上界。
B signed node1 fcaa758f9ac08bfcc799e77dc575065ac557f6073e0d2aeb0522b52e6e22ef73，
node2 87da6c6454699f58f336f4e0c02f0263acaeaf8536c25159071b24ce37319b8e。
模型13/13及工具1481已通过；所有最初失败保留。尚无本批硬件结论，软件提交后立即
在严格正常退休/quiet边界执行recipe的八轮；不以静态审计或模型代替实板。

## 2026-11-19 `c7a07086` RX checked-copy八轮实板结果

软件13项相关实际C模型（Clang ASan/UBSan/default LSan）、1481工具及两SDK通过。
初始沙箱LSan/ptrace及误选尚未构建TX模型的失败保留；没有关闭检测或更改生产门槛。
B模型中的ROM memcpy、Controller/EM、时钟和退休边界仍是替身；SDK实际FUNC审核确认
唯一ROM ABS10aeb4调用，两B固件只在授权301/305执行正向收发，没有注入ROM部分写失败。
源码c7a07086、450个C/H/CMake/两构建一致、签名SHA和正式参数见上一软件节及
rx-checked-copy-software-20261119-r1/candidate-freeze.json。软件提交后直接实板，未追加
无关模型。以下新硬件不替换以前任何FAIL、F=B对照或参考芯片静态/RF边界。

### 固定对照与实际范围

按预冻结矩阵8/8执行，没有重试或筛除失败。第1轮复用先前静止A G301/T305，第5轮
复用第4轮同映射A；其余12次应用区烧录/nRESET全部保留metadata。A为5f3b4924字节复制
旧镜像，B仅`--pcm-rx-checked-copy`，identity cacheOFF；r1/2ms/60ms/credit2/PHY/时隙、
源相位、标准PCM及BODY不变。每端两代名义3s；32段实际源首末跨度2.989324..3.040211s，
每boot40s仅观察，不是40s持续PCM或长测。没有操作309、E310物理连接、LA、GPIO或ES8311。

| 轮次 | 组 | G板号 | 正式回调且消费 | 补零 | 原始质量判据 |
|---|---|---|---:|---:|---|
| 1 | A | G301 | 939 | 254 | FAIL |
| 2 | B | G301 | 978 | 215 | FAIL |
| 3 | B | G305 | 942 | 248 | FAIL |
| 4 | A | G305 | 867 | 324 | FAIL |
| 5 | A | G305 | 869 | 320 | FAIL |
| 6 | B | G305 | 880 | 307 | FAIL |
| 7 | B | G301 | 1004 | 191 | FAIL |
| 8 | A | G301 | 911 | 278 | FAIL |

A4823产生/4818公开接受，3586正式=消费/1176补零；B4822/4810，3804/961。总7390帧/
2364800B有效PCM，128条有界callback CRC独立匹配，内容/重复/ISR应用回调错误0。
实际G角色A1228/B1429，T A2358/B2375。八个原质量及完整周期chain全FAIL；有界短测
不能以差值218帧宣称因果改善、99.9%或满足期限/高格式。没有放宽原准入、派发或消费
检查，也没有将补零计为接收。只测320B完整SDU，不据本次宣布全部分段/负路径支持。

### 真实复制链及所有权

```text
Controller RXPD / checked EM source (length323; raw327含MIC4)
  → 原owner/状态/长度/EM边界/队列容量校验
  → B: ROM memcpy_s(slot.payload,643,source,323) 同步完成
       A: 原volatile byte loop
  → 成功后发布固定RAM记录 → 释放原owned PD → 原任务通知
  → native FIFO → 标准3B BODY/组内SDU身份 → 完整SDU
  → 原周期准入/交付 → 正式PCM callback → 原绝对数字sink
```

B四轮八端native copied=queued=copy_retired4759，copy_cancelled0；invalid/full/
quarantined/stale均0，STOP已关闭接收的17个描述符仅blocked/released，未冒充复制或交付。
所offered4776均freed4776，末态used/borrowed/active_bindings0。A对应copied4787、blocked16、
offered=freed4803，其他所有权错误同为0。每端首RXPD、原生载荷及对端PCM样本独立
匹配；不是所有空口PDU的逐帧原始捕获。实际硬件没有触发ROM copy失败或队列满，
相关失败后的不发布/单释放/恢复仅有C模型证据，不冒充硬件负例通过。

private payload对齐仍按统一构建宏施加全部C；当前trace配置下SRAM输入135640B不变，
并非新增PCM池。实际ELF receive_descriptor边唯一指向10aeb4；仅静态调用边不能单独
证明运行时间、完整ROM CFG或所有地址/容量组合。已有IRQ观测是首4个接受TX窗口，不是
RX copy专用括号；首RX envelope钟括包含快照/复制等步骤，enqueue时间位于复制之后。
因此`copy-review.json.copy_timing_directly_measured=false`，不得把这些值当单次复制耗时。

### 资源与失败归因

16端正常STOP保留ISO、再次START复用及最终RELEASE、live map/readback通过。113帧
正式交付尾帧全按原绝对时间轴DRAIN，cancel_before/after/expire0；16份终态快照加最终
2份复核均13资源字段0/CPU恢复，最终credit2。288有界Host栈样本max4356/8192，overflow0，
不是安全/异常全路径上界。OPEN选定2912B、静态SRAM135640B另账，不能混作总RAM/峰值。

native submitted9627，programmed=returned9626，expired1，cancelled/security0，collected9627。
第6轮G305 ledger提交599、装载/描述符退休598、本地原生队列过期1、Host取回599；
仅证明该已安全释放项正确归还credit，不证明空口成功。expired的具体deadline/window
细因和ticket未保留，不命名TXPLD_FLUSH。描述符正常退休的空口状态继续UNCONFIRMED。

公开submitted9628比native多1。已验证的CYCLE_TRANSPORT将其定位到第6轮G305公开source
代次1：tx_attempts300、accepted299、rejected1；代次2是300/300/0。16端这些传输层计数
与公开接受及native接受均数量闭合，但首代具体拒绝原因/逐ticket完成未保存，最终
SERVICE_REJECT_SCOPE只属于代次2，不能用其全0冒领首代。`TX_count_accounting`明确
`count_closed=true/per_ticket_proven=false`，不将计数闭合或两项本地失败称无线丢包。

准入迟拒A292/B89，Host派发晚A893/B850，native错误A15/B32，合计381/1743/47分别保留；
2137次补零尚未逐次关联，不能将上述计数相加当逐帧结案。原生状态仍只报告原始位/
掩码，不凭静态参考命名CRC/MIC/flush。普通SLE、安全故障恢复和第三方没有在这8轮执行。

### 执行预算仍未解决

SOURCE_JOB_SCOPE仅最后源代：G A1188/1200、B1178/1200超过声明3000us，max7616/7516us；
T A700/1208、B874/1209超，max7038/6851us。本轮T B超标次数更多，不能据局部G计数改善
就宣称优化成功。墙钟含IRQ、抢占、观察和调用者尾部，不能全记为纯CPU或某callee成本。
首失败窗口、同post历史、原timer身份及分项原件见phase-review/copy-review.json。

后续须对齐模型与执行边界：`audio_iob_budget.c::audio_iob_source_phase_measure`将
source_work_us放进collection cutoff及source_end+handoff≤next RX可服务约束；当前实际
`source_host_leave()`的job却截至整个Host callback返回，包含提交之后的SSAP/LLCP/auth/
channel/public等处理。保留这条整体响应度量，但应复用已有generation/submit/flush/native
时间分别核对关键提交段和共享Host可用性；既不能仅用较短提交段冒称Host预算通过，
也不能机械把有限7.5ms最大值写成新的可靠source_work上界。当前3ms/500us/Host2ms
仍非实测可靠保证。下一优先闭合这个预算与执行缺口及正常协议更新，不叠加旧checkpoint
变体，不删实时鉴权/SED/父连接检查，不通过移动本地r1、改缓存/credit或改验收器遮盖失败。

### 布局、身份与复现

16端首TXPD/首native TX/RX BODY均一致：B=29412/0x72e4、P0=B+2、F=B+4=29416、
D=F+3=29419，stride1532、capacity1528；PCM320/BODY323、TXPD327含MIC4。合法前4B
48000a00在安装前后相同，原节点地址恢复；不把P0−2的4800或F−2的0a00当标准同步头，
不倒填旧两字节错位来源，不修改头/期望内容或RX skip2。F=B已有独立对照不重复。
链接态/类型索引的唯一空口生成者仍缺音频板RF；E310仍309，两板内容一致不证明互通。

B signed node1 `fcaa758f9ac08bfcc799e77dc575065ac557f6073e0d2aeb0522b52e6e22ef73`，
node2 `87da6c6454699f58f336f4e0c02f0263acaeaf8536c25159071b24ce37319b8e`；A为原5f3b4924
的8a9c2e50…687171及682d5435…730036，完整manifest/ELF/镜像SHA在预冻结matrix-plan。
B构建发生在软件提交前，SDK manifest原base2d73351f；冻结450个C/H/CMake逐个与
c7a07086提交一致，source归档/哈希见readiness-rx-checked-copy-20261119-r1/software-commit.json。
每轮命令、复用条件、原FAIL、UART、烧录metadata及snapshot都保留，无强清或隐藏重试。

只读重现（不访问设备）：

```sh
python3 artifacts/ws63-audio/rx-checked-copy-hardware-20261119-r1/seal.py
python3 artifacts/ws63-audio/rx-checked-copy-hardware-20261119-r1/phase_review.py
python3 artifacts/ws63-audio/rx-checked-copy-hardware-20261119-r1/copy_review.py
python3 artifacts/ws63-audio/rx-checked-copy-hardware-20261119-r1/layout_review.py
```

逐轮按原campaign冻结observer与原始boot选择独立重放，与原control-result逐字段一致，
没有替换原判据。4838文件输入SHA见input-sha256.json；索引SHA `f3d7eb2d55402cf623c88ecc9e513d3f594785fd712c316afbf2ddead7e032cc`。
设备重跑须使用原matrix/round命令和新目录，先确认退休/quiet，不覆盖已保存实验。
当前A G301/T305正常RELEASE、最终CPU运行。候选默认OFF，不发布为新支持能力；
完整周期join/按时交付、校准E2E、逐补零归因、RF/第三方、安全恢复/普通SLE、高格式低
时延/AUTO/长测及全部M0～M5继续未完成，goal ACTIVE。

## 2026-11-19 post-TX IRQ/task 窗口补证（软件节点，硬件待执行）

承接c238abe7，不重复8轮，不更改r1/2ms/60ms/credit/无线/标准BODY/align4或节点恢复。
先核对旧证据：G301第2轮ticket304的native发布→调用者返回1450µs，其接受TX窗口
记录807µs外层IRQ、473µs非Host任务residence；最大IRQ47/handler0x14d400区间721µs，
最大非Host task6区间241µs。这是既有原始记录，不需要新固件。精确r2 ELF FUNC将该
handler解析为dts_osal_gle_isr，不把task6编号当作已证明的任务名称；类间可能重叠，
807+473不能直接从整个窗口或某个子区间双重扣除后叫CPU时间。旧unattributed仍原义。

同条source前缀随后pre-RX TX返回→BODY RX服务返回2574µs；第6轮G305类似2541µs。
现有IRQ collector仅包围TX提交，不能解释这两个RX区间。新增默认OFF
`--pcm-post-tx-cost`只补这个缺口：原flush_step(1)取样后，复用同一ws63_irq_cost_begin/
end，在原TX收集器已结束后借用原task hook；source callback正常退出时结束并归还。
不新增ISR hook/注册槽、任务、PCM池、Controller入口、队列或deadline。不在ISR执行
应用或print。每个source scope只保存同一first4源job，parent/sourcegen/index/ticket/
Host post完整保留；与native ISO epoch/对端SDU编号不混用。后续源job不重复注册。

窗口包含原guarded RX、public RX/sink、post-flush最早deadline重查及handoff检查，
不是RX copy独立耗时；Host-return包含end observer收尾。IRQ时间只覆盖原kernel hook
pre/post，不含硬件IRQ入口/出口、observer自身及可能的非kernel IRQ；task residence也
含其期间IRQ。保存总量与最大区间，不声称完整IRQ时间线、纯CPU时间或物理误差界。

POST_TX_COST_OWNER/POST_TX_COST/MAX/TASK只在原正常退休source_job_report冷输出。
源marked/collector active时读BUSY且输出不变，已结束源的同Host冷报告可读；foreign
hook拒绝借用并保留，不将观测失败改成协议成功。新parser与旧TX parser共用
irq_cost_integrity，仍独立校验各自真实边界；不构造假TX时间来复用解析，不双扣away/IRQ。
typed paired pcm_post_tx_cost_version1只允许现有保留BODY/source-handoff/TX-IRQ/history
配置；unselected出现新tag或缺记录/错owner/未归还均观察失败。quality门槛不改。

4项相关实际C模型（source/Host窗口及原IRQ collector、旧IRQ、原交接和控制helper）
Clang ASan/UBSan/default LSan通过；1490工具测试通过。TCXO、kernel调度/IRQ触发和
native数据仍夹具，非芯片时间证明。专门cold_tick回归先复现初版错误：把running Host
等同活动源导致冷报告BUSY；改为marked源/active collector后通过。初版两SDK正常结束，
但未烧板，r1及冷回归exit134/初夹具缺accepted-frontier错误原样保留；r2两SDK及实际入口检查通过，组件全部源码与两个构建副本逐字节相同。
实际C模型不替代MCU IRQ证据。所有权/失败无副作用、外部hook和正常Host冷读取独立验证。

证据及复现命令在artifacts/ws63-audio/post-tx-cost-software-20261119-r1。正式配置
`tools/ws63_audio/configs/pcm-body-post-tx-cost.json`冻结4轮诊断D：G301/G305/G305/G301，
每端两代名义3s，40s只观察。相同3627d323媒体实现上加observer，不当A/B性能实验；
r2构建/ELF入口/源码一致性和当前A G301/T305静止复核后直接实板。任一正常退休、旧TX
或新post-TX取证缺失即停，保存失败不重试、不清零借用资源；RF仍309，不改接。
下一以实际IRQ/任务记录区分RX墙钟，不能将2.5ms笼统归因封装、memcpy或无线丢包。
完整goal ACTIVE；原8个FAIL、补零/Host迟到/native错误/UNCONFIRMED及M0～M5全边界保留。

最终r2签名SHA-256：node1 d143c14594ed85274c22143a5064d258aad3688ced01b069dd5ca94f84ecad5b，
node2 21b001f778e5ec91076dc9efdf318853450911194f3c2f44ac25521f8e553743。
实际ELF私有post_tx_cost616B+冷报告cost_row152B=768B静态metadata，不是完整SRAM/
栈预算或新媒体缓存。模型/SDK argv、候选源码指纹及初版cold失败在同一software目录。
构建完成后直接固定4轮取证，结果另节点提交；不以软件节点结案或替代实板。

## 2026-11-19 b6571a50 post-TX实板：2轮媒体＋1轮prehost失败，按计划停止

固定4轮G301/G305/G305/G301，实际执行前3个尝试。前2轮完成正式BODY双代PCM，
第3轮同G305映射在OPEN前失败，第4轮未执行、不补跑。所有原control-result和失败UART
保留，独立重放3份结果完全一致，未将失败轮从attempts中删除。此为诊断，不是A/B性能。
源码b6571a50b8e2392c8ea6311a4348aec4d1c069b6，r2两固件及哈希见上节/正式recipe。

### 新窗口的直接证据

仅前2轮4端的最后source代次2各first4，共16条，按parent/sourcegen/ticket/Host post与
真实SOURCE_JOB/FLUSH记录关联；两代完整媒体数量另列，不把这16条说成全周期覆盖。

| post-TX区间（µs，最小/中位/最大） | G，8条 | T，8条 |
|---|---:|---:|
| 整窗墙钟 | 233/1277.5/2878 | 242/245.5/273 |
| kernel外层IRQ驻留 | 0/375.5/1045 | 0/0/0 |
| 非Host task驻留 | 0/172.5/343 | 0/0/0 |

G的6条最大IRQ均为47，实际r2 ELF精确FUNC入口0x14d400对应dts_osal_gle_isr；6条
最大非Host任务编号均6，尚未冻结该task入口，不按编号命名为加密/Controller任务。T
这些短前缀未记录到上述驻留，不等于整段没有中断/抢占或给出了T的上界。IRQ钩子不含
硬件进入/退出/observer，task驻留可能与IRQ重叠；不能双扣两类后叫CPU时间。

第1轮G301 ticket304/post815：pre-RX TX返回→BODY RX服务返回2693µs，新整窗2878µs，
IRQ总979µs、task away305µs；最大IRQ及最大task区间在RX内的并集只证明753µs。
整窗至少2878−979−305=1594µs未由这两个已计数类覆盖（真实并集可能更小）。该剩余量
包含Host自身、未覆盖的IRQ边界/observer等，仍非纯CPU。不能继续把整段2.5ms全部当作
memcpy、标准封装或无线等待。已有R1 first-failure窗口主要位于更早source代次/Host post
（该端post207..219，而本记录post815/source2），没有同一次缺帧的因果join，不能把这条
最大RX直接解释为某条丢帧。后续复用实际rx/投影/guard/周期交付入口和owner-v2，区分
完整SDU服务、deadline重查及未覆盖等待；不叠加旧checkpoint或改时限以消除失败。

### 前两轮媒体、资源及质量

8段实际源首末2.989749..3.040307s，各名义3s；每轮40s只是观察。产生2413，公开接受
2409，公开拒绝4；原生接受2406=装载=描述符安全退休=Host取回，expired/cancelled0。
公开到原生差3由第2轮T301 CYCLE_TRANSPORT定位：source1拒绝1、source2拒绝2；
计数与两端native ledger闭合，但不据此声明逐ticket或具体拒绝原因闭合，更不称无线丢失。
TX仍UNCONFIRMED，credit最终2。

1924正式有效回调=数字消费（615680业务字节），内容/重复/ISR应用错误0；32有界callback
CRC、4端首TX/RX标准BODY及327B TXPD独立匹配。28个已交付STOP尾帧全DRAIN，tail
cancel/expire0。458补零、143Host准入迟拒、315派发晚、11native错误分开报告；补零逐帧
映射仍未闭合。前两轮正常STOP保留通道/再次START/最终RELEASE及live map/readback
观察通过，原质量和完整周期chain均FAIL，不将post-TX取证成功算作PCM验收通过。
P0=B+2/F=B+4/D=F+3、业务320/BODY323/MIC4/align4/EM拒绝/原地址恢复均保持。

### 第3轮失败与当前设备状态

G305：CONNECTION id65535/state2/reason0，在stage4报prehost_parent_down；T301曾
id0/state1，随后state2/raw reason28，在stage5报同失败。未执行OPEN、native READY、
PCM或post-TX窗口；原始reason28保留，未确定触发根因，不命名为MIC/CRC/无线干扰。
这不是受控故障注入，也不算故障恢复通过。不能因observer尚未开始便排除编译布局、
时序或其它本机问题的间接影响。

两端PARTIAL_CONTROL_RETIRED generation1/acquired0/pcm_attached0，通知队列/HCI命令/
定时器、prebind/TM均退休。G复用既有never-CONNECTED证据检查；T保留实际connected→
down分支身份，独立核对stage5/conn0/相同所有者和通用quiet检查，不伪装never-connected。
基于这些明确的pre-OPEN退休证据，才用原有resource-only工具短暂halt/read/resume：两端
原13项资源均0、CPU恢复；没有复位、强制释放/清零或补跑第4轮。前2轮4份正常终态及
本次2份失败终态资源核查分别保存。76个栈样本max4180/8192、overflow0，非完整上界。

当前实际装载仍是D b6571a50/r2，G305/T301停在已退休prehost失败状态，CPU运行，无
活动实验；不是上一节点A G301/T305。后续工作必须从此状态/匹配flash metadata核对，
不能沿用旧板号/固件假设。先解释此父连接失败和安全重试/取消边界，再继续正式协议
与业务planner正常更新/实际安装，避免只做Host微调而长期搁置恢复/AUTO。原4轮计划
已经终止，第4轮始终标记未执行，后续新的实验不替换本轮失败。

证据：artifacts/ws63-audio/post-tx-cost-hardware-20261119-r1中的summary、cost-review、
phase-review、transport-review、layout/boundary-review；control/flash/snapshot-post-tx-cost-*；
readiness-post-tx-cost-20261119-r1中的失败UART选择、failure-inventory和terminal-state。
`python3 artifacts/ws63-audio/post-tx-cost-hardware-20261119-r1/seal.py`只独立重放/分析，
不访问设备。4112个输入SHA匹配，索引自身SHA-256：
cd288270de131143da2f675c67ab9c140db7a1e9f5761167bbb77be03bf1461f。

4项C/1490工具、两r2 SDK、2轮实际媒体与1轮prehost失败分别记录；默认OFF。RF仍309、
唯一空口封装/第三方、完整周期/逐补零归因、校准E2E、恢复/安全/SLE、高格式低时延/
正常更新AUTO、长测及M0～M5未完成，goal ACTIVE，不放宽任何门槛。


## 2026-11-19：e341f99c安全事件保护后的四轮原预算回归

新HCI保护只在parent事件边界，不改媒体/无线/时限；四轮已实际完成，并非继续
扩充软件组合替代硬件。4098正式=消费、4轮质量仍FAIL，176准入迟拒/488派发晚/
18native错/673补零分账。G末源代共1189/1200超声明3ms，max6548us；有限观测
不能变成WCET。两端最后source2 first4共32个post-TX窗：G16样本wall min/median/
max239/975/2936us、IRQ0/269/1035、away0/149/363；T16样本wall202/244.5/2605us、
IRQ0/0/1020、away0/0/476。IRQ47及task6仍只按既有证据身份，不将所有剩余归CPU
或仅归打印/crypto；IRQ/away可重叠。没有同帧全覆盖/因果修复或E2E结论。

固定条件、原始FAIL、HCI子集、STOP/再START/RELEASE、资源及布局独立结果详
sle-host-crypto-reference.md最新节与security-event-context-hardware-20261119-r1。
首/8事件live map检查通过不替代质量；现继续source/flush/RX/控制任务预算闭环，
不移动r1/2ms/缓存或扩大credit来消除失败。原高格式低时延/AUTO/M0～M5未完成。

## 2026-11-20：有界held截止工作优先候选（默认OFF）

接b0ae44f2实际22端/16准入prefix与53派发prefix，先不改任何协议时刻。当前Host入口
先native RX预算1再服务已有held到期帧；50条捕获派发失败进入Host时尚未到cutoff，
31条最后marker在root服务span，提示可移除该执行依赖，不能证明全部CPU/IRQ根因。

新增--pcm-body-due-first，仅原retained relay/ready BODY，排除U/C提供器；CMake全组件
一致编译。入口boundary0只读查询现有assembler最早delivery，空/未来保持原序；到期
则先走原poll_due→公开RX任务回调→receive_admission，同一完整parent/security/radio/
STOP围栏，再走原native入口及原派发。查询只决定顺序，不授权交付，不复用陈旧状态。
共用always_inline的原dispatch函数，避免两份安全/STOP逻辑；非入口boundary不增加
前置pass。每次最多两次既有有界dispatch、native预算仍1，无新任务/PCM池/credit。
应用回调可异步STOP；若已关闭准入或退出STREAMING，前置pass后直接返回，不取新RX。

新增3个32bit计数，仅候选编译布局；queries/due/completed表示入口pass非SDU成功，
由任务在原退休报告输出。cold POLICY/SCOPE与实际role/代次/原BODY_TASK_SERVICE
交叉核对；饱和/中断/不匹配/未实际执行均不算观察完成。实际RAM/栈以SDK map/ELF
另算，不能直接把12B字段大小当最终分配增量。源码不动320PCM/323BODY/MIC4/F/D/
无线/60ms/r1/2ms/credit及绝对播放轴，不把late内容改成成功。

16个相关实际C模型ASan/UBSan/default-LSan通过：原secure4、held候选4（两G/T×
callback STOP/慢callback/未来/空/重入等原场景）及OFF/ON竞争8。竞争显式注入native
入口500us任务等待，并在原cutoff前250us请求服务；同一真实FIFO旧帧竞争时OFF输出
LOST并被公开层拒绝，ON正式回调/消费1；STOP回调关闭准入且后续RELEASE归还全部
RX/TX/credit。该wait、Controller/时钟/crypto/TX退休均夹具，不是WS63实测时延或
安全上界。首轮竞争夹具错误地要求LOST可接收及未设sink due，两处测试修正后重跑，
原失败日志留body-due-first-software-20261120-r1；生产策略没有因此放宽。

下一直接两SDK冻结后实板：A复用已验证T客户端9ee429b3/r2，B是本候选/T客户端；
固定8轮A301/B301/B305/A305/A305/B305/B301/A301（数字为应用client/T串号尾部，
G为对端）。两轮同角色次序AB/BA交替重复，每端两代名义3s、40s观察。不得将观察窗
作PCM时长。保留原质量/非空STOP覆盖FAIL，合法空DRAIN的安全退休与未覆盖单独报告，
不通过放宽旧观察器把它改成通过；只有真实控制/retained/native/公开资源及13字段
静止证明完整，才允许下一轮。实际角色/安装/map错、父连接异常、超时或不安全退休
立即停止固定矩阵，无重试/强清。收益由原正式/按时消费、迟拒/迟派发、补零、TX退休
及实际源时长比较；有限对照仍非WCET/E2E/完整根因。SDK/硬件尚未执行，默认不提升。

软件工具1531项通过；16个实际C sanitizer如上。仅候选实现及软件验证里程碑，
未宣称实板收益/持续100SDU/s通过；高格式低时延/AUTO/安全恢复/SLE/长测仍未完成。

首次bedd29c6 SDK node1在原linked_body_task_service的严格“ingress在先”检查处失败，
未烧录。这是新候选故意改变的顺序，不能删掉检查。原默认模式继续旧检查；候选
显式held_first/version4，核查询→前置同guard dispatch→native预算1→原dispatch及
原due_owned全部实时围栏。GCC曾把inline后的busy写入/参数准备合并成内部thunk，
通用只读thunk解码器有意拒绝写内存，因此没有放宽该通用解码器。候选改为显式
noinline的单一body_dispatch_owned函数边界，默认模式仍always_inline保持原逻辑；
两个候选调用都进入此同一有界函数。新局部CFG检查核前/后两调用、due→公开RX→
STOP、禁止绕过due，不替代实际C分支/所有权测试或完整数据流证明。中间控制检查点
与此候选暂不混用，build/manifest均拒绝。16实际C sanitizer重新通过，原r1失败
留档，新SDK用r2；没有为满足审计改r1/门槛/载荷或把模型当实板。
修订后1532工具通过（新增候选局部CFG与绕过反例）；原默认链接顺序检查未删除。

2026-11-20 2b0a3ade r2两SDK冻结：各71项链接审计通过，含显式version4及共享guarded
函数顺序。457源文件与提交及两构建source一致；与A的生产源差异仅channel C/H、
session/endpoint冷元数据及component.cmake五份，其他源、无线/时间参数完全一致。
A复用9ee429b3已验证T客户端r2镜像，B为本候选r2。pcm-body-due-first.json冻结八轮
ABBA/ABBA、独立应用client/T与G串号、两臂镜像及源码身份。合法空peer DRAIN可按
冻结安全规则单列覆盖不足，原formal/总FAIL不改；其余缺证据/真实异常立即终止，
不重试或强清。下一旧A/T305/G301匹配ELF退休预检后直接执行，不增加纯软件批次。

## 2026-11-20：held-first固定八轮实板闭环，B不提升

实现bedd29c6、边界/严格链接修订2b0a3ade，矩阵冻结4b74cfc6。A为9ee429b3/r2，
B为2b0a3ade/r2；A301/B301/B305/A305/A305/B305/B301/A301全部执行一次，无重试。
数字为应用node1/client/T的J-Link尾部，node2/server/G为对端。两臂各4轮、每物理
G/T映射各2轮；通过正常SDK协商，真实LLCP/READY/native/retained身份及live map
观察均匹配。未改变无线/PCM/封装/缓存/r1/2ms/credit；E310仍309，未操作RF接线。

**决策：B保持默认OFF，不提升。** 模型中的顺序收益没有成为本机实板收益；不能将
新增pass计数、C测试或局部函数拆分称为质量修复。以下均是有限3s源段、环境非受控
RF的描述性比较，不证明纯CPU、IRQ、单因或最坏界。

| 固定臂（各4轮） | 源产生 / 公开接受 | 正式有效 | 实际消费 / STOP取消 | 补零 | Host准入迟拒 / 派发晚 | native RX错误 |
| --- | --- | --- | --- | --- | --- | --- |
| A原顺序 | 4834 / 4830 | 3903 | 3863 / 40 | 867 | 165 / 412 | 17 |
| B held-first | 4822 / 4817 | 3243 | 3203 / 40 | 1513 | 275 / 693 | 12 |

八轮原质量全部FAIL，内容/重复/ISR应用回调错误0。正式业务字节A1,248,960、
B1,037,760；不是稳定吞吐或长期验收。128有界callback CRC独立再生、16端首BODY
与最终TXPD/SED/合法前后字节匹配。按实际接收方向，G正式A1549/B886、G补零
829/1480；T正式2354/2357、T补零38/33。对端T原生提交A2101/B1839亦下降，不能
把G少收663帧全归Host派发，更不能把native错误17→12称RF改善。UNKNOWN/软件准入/
派发/播放/STOP分账继续保留，全部补零尚未逐帧闭合。

B前置pass确实执行：G queries多轮均正、held_due共1125，T共26，completed等于各自
held_due；其定义仅是经过同guard服务返回，不是SDU成功。已过截止或无有效数据的
服务也不能因此计入正式交付。新旧root服务marker均包含整个service span，B还含前置
pass；不能把stage5名字当作纯native ingress或把额外full guard耗时直接当全部根因。
本支线到此收口，保留OFF回归入口及所有失败，不继续盲加检查点或改时限取得通过。

### 生命周期、资源与时间范围

- 32个STOP尾帧窗口合计eligible107=27实际DRAIN消费+80本地CANCEL；cancel_before/
  expired0。16次T本地CANCEL均非空，各臂40帧；G对端STOP实际策略均DRAIN。
  A第4轮G301第二段eligible0，原formal.tail_cancel/非空覆盖判据仍FAIL。新矩阵事先
  冻结了合法空peer DRAIN与安全退休分账；该轮正常控制/journal/retained/native/
  公开资源及13字段静止证据完整后才继续。没有修改原观察器或追认非空覆盖完成。
  上一T-client矩阵第4轮仍未执行，未被本矩阵替代。STOP保留通道、再次START和
  最终RELEASE均有真实协议证据，不包含故障/远端复位自动恢复。
- native接受8790=Host取回8790=真实已编程退休8788+未编程前软件过期2，cancelled0；
  已编程8788=退休8788，结果全部UNCONFIRMED。两过期在B第2轮G305：native_tx.c
  的QUEUED deadline/target-missed分支在init/prog TXPD前置DONE/TIMEOUT，不代表空口
  超时/flush。无法仅凭该汇总区分两具体分支或逐ticket；保持范围。公开完成8788
  UNCONFIRMED+857expired+2failed=9647接受；expired含这2个native队列过期，其他
  本地下交前过期另计。2failed不改称空口失败或成功，未有全逐票归因。
- 原transport_review复用“unconfirmed==native submitted”的零过期假设，遇此2帧
  独立分析断言失败；初始日志保留。已按实际源码状态机复算collected=returned+
  software expired+queued cancelled，并分别报告hardware retired/public outcomes。
  该修正只在本轮只读分析，不改生产完成语义、原control-result或质量验收器。
- 16端终态13项资源全0，公开TX/RX池0、credit2，CPU均恢复。最后为A T301/G305
  正常RELEASE；B未安装为最终基线。没有强制释放/清零、其它设备操作或进程重启。
- 每端两段名义3s，32段实际源首末2,988,913..3,041,281us，合计96,268,154us跨端
  源段；40s是每轮观察窗，不是持续PCM时长。末段source job A2414/2367超3ms、
  max6682us；B2409/2397超3ms、max6665us。有限墙钟含IRQ/等待，不是CPU/WCET，
  原3ms声明仍被大量超出，不将有限max反填为保证或将本候选当planner预算完成。
- 290有限Host水位记录max4484/8192、overflow0；relay4KiB水位未测。组件SRAM输入
  A137728/B137744B（+16含对齐），非完整RAM/堆/EM/厂商栈。A service本体32B，
  B48B+独立dispatch16B；control_poll352、endpoint48、clear_receive32、source report96
  均不变。所列是本体帧/输入段，非完整ROM/IRQ/上下文峰值上界。

### 可复现证据及后续

artifacts/ws63-audio/body-due-first-software-20261120-r1保留初次夹具断言及修正后
16 C sanitizer/1532工具；body-due-first-sdk-20261120-r1保留原顺序审计失败，未烧录。
r2两SDK各71链接审计、457源身份通过。固定配方tools/ws63_audio/configs/pcm-body-due-first.json及readiness-body-due-first-20261120-r1保存预检、八个原驱动/命令/结果与
最终state；control/flash/snapshot-body-due-first-*保存全部UART/镜像/ELF绑定和读回。

body-due-first-hardware-20261120-r1的review.py使用每轮冻结观察器重放，八份原结果
完全相等；summary、held/transport/boundary/context/cost/layout/preparation/tx_reject/
cancel/memory各自分账。seal核4018输入SHA及旧T-client/C原UART/FAIL锚点全部匹配，
并确认原T-client矩阵round04仍不存在。索引input-sha256.json SHA256：
75a1d6d0c9d327ce6e4d47dd9a1ebe681c3ca1aa53db809aebda7628b2fbae74。
B signed node1：1262324ad69c66de98b205b098414b832bd129e61f759b927a491bbeb56ccd6d；
node2：c3c92368b5a86b14e7804ffa17a9c7d00b1056f12aa01c7f335a3f26c94ab24f。
只读重现（不操作设备）：
 python3 artifacts/ws63-audio/body-due-first-hardware-20261120-r1/summarize.py
 python3 artifacts/ws63-audio/body-due-first-hardware-20261120-r1/held_review.py
 python3 artifacts/ws63-audio/body-due-first-hardware-20261120-r1/seal.py

下一回到现有正常参数协商/0x25-0x26实际安装读回、业务预算运行反馈及恢复链，不将
额外Host检查点变成长前置。保留G RX入队/Host/投影的实际等待证据，但不以移动r1、
放宽2ms、扩大缓存/credit或重跑好样本掩盖问题。完整协议交付/逐补零、可靠时钟界/
外部LA、RF唯一封装/第三方、高格式低时延/AUTO、安全恢复、普通SLE完整新回归、
长测及M0～M5均未完成，goal保持ACTIVE。

## 2026-11-20 BODY正常phase更新：两角色本地时间预算证据

9d7677f1固件，两种物理G/T映射（首轮验证+另一次相反角色诊断，非凑通过）。
T301 native接受265/公开598，本地333过期；换T305为267/596、329过期。G305为
593/607、14过期；换G301为591/607、16过期。问题在这两个有限样本随角色移动，
尚不证明完整根因。RX差额亦主要在Host：T301265原生发送对应G305265 native mapped，
正式85=265-35准入晚-145派发晚；只闭合计数，不是逐SDU对应或RF证明。

T末代四条SERVICE_REJECT/FRONTIER/NATIVE记录表明，在当前条件投影的immutable
collection窗口内，部分observed尚早而selected或native entry/eligible已越界。
本地窗口不是已校准物理误差界；不能直接归为空口或用“latest”叫精确r1。既有
接受prefix有显著IRQ47和非Host task6 residence，但不同ticket不能移植归因。
正常退休后仅用旧snapshot crypto_worker选项读取同boot创建ID，两端均worker_tid11、
allocated/deleted/freed1、fault0。记录Task6并非该保存的worker ID；不命名Task6，
也不据此排除所有加密开销或声称pure CPU/WCET。

下一优先复用同一IRQ collector，在仍有原采样窗口的拒绝分支保留已经计算的结束
记录，补足同票抢占身份/时间关联。保持固定容量、未采到明确未知、任务冷输出，
不添第二hook/新队列/新时限；必要软件节点之后直接硬件判别。先校正证据，再决定
任务等待/计算优化，不能因phase安装和应用返回功能通过就放宽供给、质量或时延。

证据body-media-update-hardware-20261120-r2（summary、worker-review、各source
first-last/同票窗口）及对应readiness/flash原始数据，SHA与复现见native-update-install.md。

## 2026-11-20 同票拒绝提交的IRQ／任务驻留观测v1（默认OFF）

承接9d7677f1两角色BODY正常phase更新及72af0776记录，不重跑原中止矩阵，也不把
原有接受prefix的IRQ47/task6套给拒绝帧。本改动只修复拒绝分支丢弃已有collector
结束结果的观测缺口，未修复T侧本地过期或G侧Host迟到。

- `--pcm-tx-reject-cost`只可用于显式BODY/MEDIA/IRQ-cost/Host-history组合；编译定义
  作用于整个组件，保持结构ABI一致。版本元数据、二板选择、镜像冷记录必须一致。
- 复用唯一IRQ/task-switch collector及原四条拒绝ledger。保留前四个接受prefix，
  另在前16次submit且拒绝ledger未满时尝试采集；拒绝结果先冻结，再结束并保存
  同parent/source-generation/ticket窗口，结束点早于native attempt诊断读取。没有
  新PCM池、线程、hook槽、retry、调参或逐帧输出。观测扩展本身有有界开销，不称零影响。
- task switch-in时只复制现有108B布局中已检查的ID/state/priority/entry字段；不保留
  TaskCB指针、不读name/key/stack。最大非Host驻留对应同次switch-in身份；可选读取
  失败时identity=0并清零身份字段，不能猜任务名称。actual ELF审计核对原内核任务
  stride/offset、全局对象和reader调用，源码/夹具不替代实际链接ABI核查。
- SERVICE_REJECT_IRQ/MAX/TASK只在既有退休输出入口打印。未采样(-2)或foreign hook
  busy(-4)保留零storage并标记未测量，不能解释为零IRQ/CPU。记录错误/溢出不判观测
  通过。IRQ与away-task区间可以重叠，绝不双扣后宣称纯CPU或WCET。
- 工具绑定原SERVICE_REJECT/FRONTIER/NATIVE的唯一slot/ticket、时钟、结果和native
  IRQ排除区间；新增解析不改变原business result、TX状态或PCM质量门槛。

软件证据：artifacts/ws63-audio/tx-reject-cost-software-20261120-r1；15项实际C
ASan/UBSan（原/新collector、可选身份、两向真实adapter BODY取消/过期组合）及
1540项工具检查通过。task helper另有实际C布局模型，pipeline中TCXO/allocator/
IRQ/retirement为夹具，不是硬件实时性或RF/MIC证明。SDK/硬件待本候选冻结后单独记录。

固定硬件诊断配方configs/pcm-body-tx-reject-cost.json：两种角色各一轮，逐端两段
名义3s源、40s观察、无retry；质量/持续供给原FAIL保留。只有正常协议终态和独立
静止资源证明满足才进入下一诊断角色。相同320B/10ms、BODY323、F=B+4、align4、
60ms、r1、本地2ms、credit2、phase/radio均不变。此轮不承诺覆盖第16次之后才出现的
拒绝，不扩大采样直至挑到样本。未知任务由同一ELF/ROM再核，不拿不同boot tid命名。

首SDK r1编译完成但链接审计失败，未烧录：LOS_TaskPriGet被GC，原日志保留于
tx-reject-cost-sdk-20261120-r1/node1.log。仅更正新分支为同ELF实际保留的
LOS_TaskInfoGet，核stride108、state+4/priority+6、g_osTaskCBArray/g_taskMaxNum
读入口；并保留OsTaskEntry/CurTaskID及task reader的独立核查，没有强拉入死函数。
同一已构建ELF的26项实指令检查均通过，见tx-reject-cost-link-repair-20261120-r1。
媒体C/H不变；下一r2完整双SDK，r1失败不覆写、不作为硬件成功。

首硬件诊断T301/G305已运行，原driver在旧固定IRQ审计check-set处停止，第二角色
未执行。原control-result保留FAIL/actual IRQ provider proof missing，不重跑替换。
遗漏的是新显式rejected-cost元数据与26检查集的观察器接入，非已证map安装故障。
现统一版本/精确key集合验证：旧13检查不变，新选项额外13项必须全部True；
错类型、缺项、混合版本仍拒绝。并收紧新raw记录的负unsigned/多余字段反例。

同轮独立重放见tx-reject-cost-observer-review-20261120-r1，live map/两次正常
phase更新、正常控制/原生退休通过，G合法空DRAIN仍保留非空覆盖FAIL、质量仍FAIL。
独立正常退休证明后才对同boot两板只读快照，13静止字段0且CPU恢复；没有强清或
重刷。T四个拒绝ticket均采到有效cost；其中三个最大away任务同次switch-in记录
entry=0x14d368/priority1/state16，匹配本候选ELF bt_thread_handle，不能推成具体
内部消息或CPU耗时；IRQ47与该任务驻留可交叠。其余任务/未采样部分仍未知。
下一仅接预定第二角色，需原失败独立review和静止证明交接，不把第一轮改判通过。

## 2026-11-20 拒绝同票观测：固定两角色实板完成，质量仍FAIL

实现be508202，SDK/实际内核审计62f1c1d5，观察器接入7fba76fc。r2两SDK各72份
链接审计，新增同票内核检查26项；15实际C sanitizer、1541工具分别成立，不写成
硬件验收。签名固件node1 SHA256：
956205349a0bd70f616a67d58e6abeae3617a91c3d5894710d1593720cc46930；node2：
99de27793264392fe0c14118d4df348de5076fecbcd5bd0621612251cb216459。

冻结配方pcm-body-tx-reject-cost.json的T301/G305、T305/G301各1次已执行，无retry。
第一轮原结果因旧观察器13项检查集而FAIL；原文件及原观察器重放不改。独立26项
版本核查证明其真实map/控制正常后，13资源静止字段0、CPU恢复，才用单独交接
记录执行预定第二角色。第二轮直接正常完成；两个原control-result均FAIL。
旧body-media-update验证round2..4继续未执行，本诊断没有替代或补跑。

两角色真实路径仍为纯业务SDU→原公开固定池→标准周期BODY/同group身份→
原生TXPD323B/align4/F=B+4→原生RX FIFO→标准拆头/完整SDU→周期交付→任务正式
回调→绝对轴sink。四个方向首BODY/最终descriptor/接收内容观察匹配、首事件和
前8事件live map证据通过；这不是RF唯一封装、MIC效果或第三方互通证明。每种
映射两次正常phase-only更新有实际安装/读回/返回屏障；全几何和AUTO仍未实现。

|本轮发送角色|公开接受|native接受/安全退休|本地下交前过期|本地其它拒绝|对端正式回调|对端消费|
|---|---:|---:|---:|---:|---:|---:|
|T301|593|291|300|2|170|170|
|G305|608|601|7|0|559|549|
|T305|596|383|213|0|120|120|
|G301|612|602|10|0|578|568|

汇总2409=530本地过期+2本地其它拒绝+14 native-TX→peer-native-RX UNKNOWN+
69 Host准入晚+363 Host派发晚+4重组/周期STOP取消+1427正式交付；这只是计数
闭合，不是逐SDU丢失/补零归因。1427正式=1407消费+20已正式交付尾帧CANCEL。
954补零独立报告；内容错误/重复/ISR应用回调和原生RX错误均0，不等于达到交付率
或时延。1877 native接受=编程=安全退休=Host收回，全UNCONFIRMED；credit最终2。
独立分析初版复制旧“其它拒绝0”假设而断言失败，保留review-initial-failed.py及
failure说明；改为按真实公开failed2单列，没有改固件、结果或把它改为空口失败。
末代T301拒绝汇总明确有busy1；另一个其它拒绝缺逐票证据，不笼统命名clock失效。

### 同票事实与适用边界

只覆盖末代source-generation2的前4拒绝，共8条，全部cost有效/无溢出；两G末代
均无拒绝，不能据此说全程无拒绝。7条同switch-in最大away entry=0x14d368、
priority1/state16，对应各自固定ELF bt_thread_handle；同票最大IRQ47 handler
对应dts_osal_gle_isr。不再用不同ticket或另一次boot给Task6猜名。入口身份不说明
具体内部消息/回调，也不说明全部加密开销或纯CPU；IRQ/away总量可交叠。

- T301 ticket294：adapter claim时已晚本地不可变cutoff1699us，collector内IRQ/
  task驻留均0；未知等待在本观测起点之前，不能归因同窗口IRQ。
- T301 ticket295：claim尚余548us，选择完成时已晚658us；同票outer IRQ572us、
  away239us，最大IRQ556us/最大task185us都落在selection墙钟区间。
- T301 ticket297：选择完成余303us，native入口已晚632us；最大IRQ531us落在
  selected→native入口区间。该区间935us，非纯封装/复制CPU或禁止IRQ区间。
- T301 ticket298：claim余424us，clock-observed已晚551us；同窗口IRQ541us/
  away174us，不能将clock-observed墙钟直接称时钟锁存CPU。
- 换T305，四票选择完成分别余322/357/359/362us，而native入口分别晚
  684/579/689/679us；同票outer IRQ975..1017us、away474..560us。说明多个
  样本在真实native接受之前越过装载窗，不是看到TX退休才推断超时/空口失败。

所有cutoff/时间投影仍属当前条件模型，未证明物理误差上界；本表仅同板TCXO差值，
不是两板时钟直接相减或E2E。没有移动r1/2ms、扩大缓存/credit、重选旧票目标组、
改变payload/无线/对齐或改UNCONFIRMED。有限样本不能排除其它瓶颈、不能把最大值
直接当最坏预算。下一复用原source/prepare/clock/native顺序及业务planner，优先
解决准入前供给和最后下交前排队；保留所有现场复核，不盲降bt线程优先级或加队列。

四次T主动CANCEL各5帧；G三个合法空DRAIN仍保留原非空覆盖FAIL，唯一非空DRAIN
排空3帧，记录max tardiness4577us，不能叫按时消费保证。STOP保持通道、再次START
复用nativeepoch1/RXepoch2及最终RELEASE有证据；没有覆盖故障/远端复位恢复。
4份13字段资源快照全0、CPU恢复；不强清、不以当前计数替代全部动态资源上界。
8段实际源首末跨度2,988,830..3,051,051us，跨端合计24,136,080us；40s仅每轮
观察窗，不是持续PCM时长/长测。72有限Host水位max4084/8192、overflow0，
relay4KiB水位未测；组件分配SRAM输入150488B，比前候选+760B，selected OPEN
保留2912B。均非完整RAM/heap/EM/ROM/IRQ/安全路径峰值上界。

### 证据与复现

artifacts/ws63-audio/tx-reject-cost-hardware-20261120-r1保留summary、same-ticket-
review、memory-review、原观察器精确重放与新只读复核、初始分析失败及重现receipt。
readiness-tx-reject-cost-20261120-r1保存固定plan/镜像与工具身份、两轮实际命令、
第一轮独立静止交接及terminal-state；control/flash/snapshot-tx-reject-cost-*保存
UART、实际镜像绑定和资源读回。当前node1/T305、node2/G301，正常RELEASE/CPU运行。
只读重现（新输出目录，不操作设备）：
 python3 artifacts/ws63-audio/tx-reject-cost-hardware-20261120-r1/review.py /tmp/NEW_EMPTY_OUTPUT
9份JSON与独立输出完全相同，原FAIL/旧观察器结果完全重放。最终SHA索引及提交
绑定见同目录input-sha256.json、seal.json、commit-receipt.json。

本小里程碑完成同票IRQ/任务归因的有界证据接入；没有完成根因全部修复、逐补零、
可靠时钟界/LA、RF唯一封装/第三方、安全恢复/完整SLE、高格式低时延、AUTO或长测。
M0～M5和goal继续ACTIVE；不把局部计数/两板内容一致当完整目标完成。

本轮最终索引核对2313项，input-sha256.json SHA256：
893fb9971944fa44b5b1adab9d7ff0721f8fc0460e3840b7e8aabc86c79baaf9。
独立9份JSON重放相等，旧BODY更新r2索引SHA仍为
836d49541cbecd46c39419c8a7207574ac7356ffcf9036919268cb33585e6e71；旧FAIL未改。

## 2026-11-20 输入单锁候选：移除原生元数据恢复／重锁交接

上一轮8拒绝票进一步按原SERVICE_TX_PREPARE分项：T301 ticket297及T305
299/301的长等待在service_prepare（901/966/898us）；T305 304/305则在
input_check_restore（950/934us），handoff各5us。不是全部由BODY编码或一个
IRQ引起。现只处理第二类可证多余锁交接，不宣称解决前一类或所有本地过期。

`--pcm-input-single-lock`默认OFF，显式BODY/MEDIA/reject-cost基线才可启用：
submit_input只准备栈上borrowed metadata→原ws63_tx_submit_owned锁一次→
同一个ws63_tx_input_freeze验证并冻结prefix/data/window→原live/security/profile/
capacity/counter/deadline→原EM copy→原发布前/后检查→IRQ恢复。默认路径仍保留
原两次锁，二者复用同一输入验证函数，不缓存运行期资源状态。没有第二发送入口、
新PCM池、credit或载荷改动。元数据指针不进入slot，不跨返回借用；align4/MIC容量/
EM重叠、原地址恢复和安全退休保护不变。

v2显式时间顺序为selected→input_enter→native enter→locked→input_exit
(freeze完成)→eligible/copy/publication；旧v1 input_exit在第一次IRQ恢复之后。
不能仅比较“native入口提前”便称改善：主要对照selected→eligible/实际接受及
IRQ排除区间，记录新临界区开销。所有截止/不可变目标仍按原值检查。

96相关实际C ASan/UBSan通过（原路径/新路径、长度/EM/容量、两种copy、单/双片、
截止边界、接受前零副作用、接受后取消/真实take、正式回调/sink及phase切换）。
1544工具检查通过。首次C构建缺BODY配套宏及8个测试的未触发模拟IRQ却恒加20us
假设失败都保留；修正为真实触发计数，并对原IRQ分支一同复测，非修改业务时间。
模型allocator/TCXO/安全查询/构造器退休仍是夹具，非实板MIC/RF/实时性。

下一冻结同源码A(双锁)/B(单锁)四SDK，按configs/pcm-input-single-lock.json的
ABBA、每角色A/B各一次，两段3s/端、40s观察，无retry。质量/非空DRAIN原FAIL保留，
只在正常协议退休+独立资源静止后继续；不以另一arm救回未解决的安全故障。保留
上一8票证据，继续原M0～M5/高格式低时延/AUTO/恢复/SLE/长测，goal ACTIVE。

首SDK集合A两份通过、B/node1编译完但acceptance图审计FAIL，未烧录。B实际
`ws63_tx_submit_owned`中0x292F9E和0x293154以jal s3调用0x29315A，内含普通
__wrap_memset ABI调用并以0x2931A2的jr s3返回；旧分析器只认识ra返回，不能
将此误称已证明的数据路径故障。现对既有直接指令图增加有界(saved-register)
link/resume跟踪；不接受任意JR，link覆盖、错寄存器、非保存寄存器、未跟踪返回
仍FAIL。外部ABI保存s寄存器为显式假设，图限额/CCPC时钟次序/发布叶store不变。
同函数clock调用还共享单条tail thunk，复用已有logical_tail_sites识别实际三次
调用，不将一处共享跳转当一次或四次。

同一未改B ELF上的acceptance6/frontier8/preparation9检查通过，24项相关工具
反例通过，证据input-single-lock-link-review-20261120-r1；原B构建失败保留。
本修正仅工具/docs，复用已通过的A SDK，不重复构建A；B另建r2。四选定镜像
component C/H/component.cmake必须逐字节相同并绑定fb577ee0，分别记录构建时
Git/tool身份；不冒称整个repo提交相同。后续候选仍需完整B SDK及实板验证。

## 2026-11-20 输入单锁固定ABBA实板结论：B不提升，质量仍FAIL

组件源码fb577ee0、审计工具937aa25f；选定A/node1、node2为r1，B/node1、node2
为r2。457份组件C/H/component.cmake输入SHA逐字节相同；四SDK各72项链接审计
通过。96相关实际C sanitizer通过，工具最终1545项通过，分别是主机/构建证据。
原B/node1-r1的图审计FAIL、原ELF与日志继续保存，没有用该失败镜像烧录。

按configs/pcm-input-single-lock.json冻结ABBA，无硬件retry：

| 轮次 | arm | 实际角色 | 公开接受 | 正式正确交付 | 数字消费 | 补零 |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 | A双锁 | T301/G305 | 1208 | 798 | 788 | 398 |
| 2 | B单锁 | T301/G305 | 1207 | 719 | 709 | 473 |
| 3 | B单锁 | T305/G301 | 1207 | 733 | 723 | 461 |
| 4 | A双锁 | T305/G301 | 1199 | 714 | 707 | 472 |

每端两代nominal3s源、每轮40s观察；16段实际first-last跨度为
2,990,130..3,051,113us，跨端合计48,215,017us。这个合计不是连续48秒、40秒也
不是源运行时长。四份原control-result均FAIL；没有筛除失败轮次或降低原门槛。

| 独立分类 | A | B |
| --- | ---: | ---: |
| 源实际产生 | 2409 | 2414 |
| 公开提交拒绝 | 2 | 0 |
| 公开接受 | 2407 | 2414 |
| 本地backend拒绝 | 339 | 480 |
| 其中本地expired / 其它failed | 329 / 10 | 480 / 0 |
| 原生编程/安全退休/Host收取 | 2068 | 1934 |
| peer原生RX入队 | 2046 | 1918 |
| 原生TX到peerRX的UNKNOWN差额 | 22 | 16 |
| Host准入迟拒 | 94 | 58 |
| Host派发迟丢 | 436 | 404 |
| 组装器STOP取消 | 4 | 4 |
| 正式有效交付 | 1512 | 1452 |
| 实际数字消费 | 1495 | 1432 |
| 正式交付后STOP取消 | 17 | 20 |
| 补零 | 870 | 934 |

4821公开接受=819本地backend拒绝+38原生UNKNOWN+152 Host准入迟拒+
840 Host派发迟丢+8组装STOP取消+2964正式；2964=2927消费+37正式后取消。
另有A第4轮T305产生598/公开接受596的两次公开拒绝，不能归到backend或空口；
缺少逐票原因，保持UNKNOWN。1804补零仅计数分账，未完成逐次因果对应。内容/
重复/ISR应用回调错误均0，但交付失败仍是失败，不能据此宣称稳定传通。
4002原生退休全为UNCONFIRMED，未编程过期/取消0；不是空口ACK。原生错误描述符
A共11、B0，仅原始观察，未核实位义，不称CRC/MIC/flush或候选改善的因果证明。

末代接受前缀每arm/角色仅8样本，选择→eligible中位数/最大值(us)：
A G255.5/1540、T1044/1184；B G248/264、T269.5/1104。部分样本变短，不能用
已经移动的native入口直接证明优化；全程正式交付/消费反而没有一致改善。
相同样本locked→unlock记录中位数/最大值：A G190.5/216、T187/214；
B G213.5/230、T223.5/250。该括号从锁后采到实际restore前，不包括全部IRQ关闭
边界，更不是纯CPU或WCET。B增加锁内验证开销；拒绝样本还有约1ms等待，service
prepare、选择前和native前的独立问题仍在。A末代T305有3条/G301有1条拒绝cost
未覆盖；未测不当作0 IRQ/0抢占。有限、接受偏置前缀不能推导全流或最坏上界。
因此B默认OFF且不提升；此单锁微优化支线收口，不追加同类矩阵追求挑中好轮次。

### 正常协议、布局、STOP与资源边界

四轮正常协商wire/首事件身份/live map及首8事件检查均通过；每轮两笔正常phase-only
0x25/26更新，两端分别实际安装/readback及退休后正式返回确认。仍不是全geometry
切换或业务AUTO。每方向有界首包BODY323/PCM320的SHA/CRC/TXPD/RX身份一致，
详layout-direction-review.json；这是两板数据面证据，非RF唯一封装/第三方互通。
align4、F=B+4/D=F+3、容量/MIC、EM源重叠、原地址恢复和安全退休保护都保留。
没有新写P0−2，也没有改PCM、缓存、r1、2ms、credit、PHY或验收器门槛。

T四轮各两次本地CANCEL尾帧17(A)+20(B)；G DRAIN共11帧消费。第2轮G有一次
合法空DRAIN，原非空覆盖FAIL保留。DRAIN有限max tardiness为0..4937us，不是尾帧
按时保证。STOP保留通道、再次START复用nativeepoch1/RXepoch2、最终RELEASE均
实际执行；没有覆盖断链/远端复位/STOP超时/安全恢复或精确共同SDU停止。

8份13字段原生资源快照均0且CPU恢复；正式退休报告公开credit2，无强清/强制释放。
144有限Host阶段checkpoint峰值4116/8192、overflow0；不是所有ROM/IRQ/加密/异常
路径上界，relay4KiB栈水位未测。四ELF组件已分配SRAM输入均150488B，非全RAM/
heap/EM/任务栈。局部入口帧：freeze48/timing_submit224，两者相同；A native112/
input192，B native128/input160。顺序分支不能机械叠加当峰值，ROM/上下文仍未知。

第1轮实板已正常完成，但编排器从timing.body_policy而非timing.profile读新字段，
因此原round-01/run-01留下retirement-review/异常。只读独立重放原JSON、实际静止
快照及正式版本后，形成有SHA身份的handoff再继续2～4；未覆盖原失败、未重跑第1轮。
分析初稿误假设generated==public accepted，实际第4轮有两次公开拒绝；原分析失败
保留，现按generated=accepted+rejected对账，没有修改板端数据或放宽PCM验收。

### 固件、重现与下一步

选定签名镜像SHA256（ELF/manifest/源码输入另见provenance.json与matrix-plan.json）：
- A node1 bb85997a9bbbe41f2bc8caa08b179c6ea1cd67f52a51963e23143200aeb1d465
- A node2 0022cd576d11ac594d326e926adcf168d68e37407fc80d795d422b69b37c0ddb
- B node1 8e40fd702fa5542dd9f21be1e7ca1ecee478c716cba4d7f06f0ed70503463051
- B node2 e23b5010c7ff1fcf8b58a0ec9d6182bd86064355687050a4f01f273287ea1b11

artifacts/ws63-audio/input-lock-hardware-20261120-r1保存summary/timing/memory/
layout/provenance与frozen observer；readiness-input-lock-20261120-r1保存冻结矩阵、
原编排异常、独立handoff、全部执行命令及终态。control/flash/snapshot-input-lock-*
保存四轮原UART/原FAIL/实际镜像绑定/资源读回。只读重现（仓库根目录，新目录）：
 python3 artifacts/ws63-audio/input-lock-hardware-20261120-r1/review.py /tmp/NEW_EMPTY_OUTPUT
 python3 artifacts/ws63-audio/input-lock-hardware-20261120-r1/timing-review.py /tmp/NEW_EMPTY_OUTPUT
10份JSON独立重现完全相同，原观察器也逐字段重放原FAIL。SHA索引/提交绑定见同目录
input-sha256.json、seal.json、commit-receipt.json。前轮2313输入索引仍保留，SHA为
893fb9971944fa44b5b1adab9d7ff0721f8fc0460e3840b7e8aabc86c79baaf9。

依空间整理授权，当前无活动实验/构建时，只删除已完成的/tmp/ws63-relay-source-
20261119/build（217675441字节，约208MiB内存盘）；CMake/CTest配置、测试末日志、
删除前完整文件SHA清单和receipt已落入本轮temp-build-cleanup。96项原结果及所有
固件/失败/UART/源码均保留；该删除不增加根分区空间。根分区现约344GiB可用，
不再因空间不足阻塞持久证据，不为整洁删除其它任务或历史原件。

当前安装A node1/T305、node2/G301，正常RELEASE/CPU运行，未继续烧录。接续原
source/prepare/clock/native预算，定位已测的准入前供给/Host等待，保留最终实时
parent/security/time/resource守卫，不盲降bt优先级或扩大队列；再接正常参数预算、
业务初选/AUTO、同步恢复及协议回归。旧RX copy候选已有失败对照，不重复无依据
实验。逐补零、RF唯一头责任/第三方、时钟误差/LA/E2E、安全恢复/完整SLE、高格式
低时延、AUTO及长测继续未完成。M0～M5和goal仍ACTIVE，不以本小里程碑结案。

本轮最终输入索引5500项全部匹配，SHA256：
c598704c766d11d794b70504b7fed398744b0f28104f3224435e40ad243e597c。
上轮2313项也重新逐字节匹配；索引完整性不等于PCM/RF/协议工程验收。

## 2026-11-20 P1接续：正式周期BODY的显式PSK4M入口

0b59b7bb四轮已证明单锁没有一致收益。核查实际clock_owned只在IRQ排斥内执行
有界MMIO锁存，不能把service_prepare/input_forward近1ms墙钟统一归到它或纯CPU。
不再追加相同单锁/检查点矩阵；接续已批准4MHz P1及完整正式SDU数据面。

此前PSK4M/MCS10已有独立native路径及opaque实验，但周期BODY在profile/channel/
CLI/CMake四处明确排除PSK4M。不能把旧opaque结果冒充标准BODY→周期→回调/sink。
现增加默认OFF的--pcm-body-psk4m及typed pcm_body_psk4m_version=1，唯一复用
原PSK4M构造/PHY setter/每事件读回复核、原BODY SDU入口与正常OPEN，不另建队列、
任务、发送器或旁路身份。直接--pcm-psk4m混入BODY仍拒绝；新选择要求secure和原
Host2000声明，排除未提升单锁、Controller clock候选及F=B布局候选。

本机已核实的标准PSK2 airtime C引擎与独立Python表20/24计算用于相同331B PHY data
输入（BODY323/MIC4及现有模型outer4，定义见sync-frame-contract.md）。MCS10/
pilot16/4MHz得349.25us向上取整350us，加125us gap后每向4tick，共8tick；原GFSK
对应2754us/24tick/向。没有以裸速率或PCM320线性缩放。原service/source-window
求解器在Host2000、clock250等声明下得A3125/R6500us；原GFSK同模型A8125/R6500。
这些是条件模型，不是物理时钟界/测得WCET。A/R通过正常56B OPEN进入对端严格
proposal比较、原生plan与周期交付，不单独修改本地r1。60ms缓存、本地2ms、credit2、
10ms/320B、F=B+4/D=F+3、对齐/MIC/重叠/退休/地址恢复及STOP语义不变。

49项相关实际C sanitizer通过（含14个新PSK4M/ready模型、原35个GFSK/Controller
模式回归），另4项已有PSK airtime/实际PHY/crypto/native installer检查通过。
新模型实际经过normal owner/CONFIGURE/OPEN、160种G/T父相位准入/构造边界、原生
RX FIFO→标准BODY拆头→完整SDU→周期→正式应用回调/数字sink、两代START/STOP/
RELEASE和credit/旧代拒绝。native translator检查PSK association、4/8tick及A/R。
Controller构造器/真实RF、时钟、MIC查询、传输与退休仍是夹具；没有把这些模型
叫SDK实板安装或PCM硬件通过。首次编译漏第二处channel排除，以及测试把GFSK
catalog row0当唯一可行项的失败保留；现在按实际选定PHY row核对，proofs仍0。

工具沿现有periodic capture、phy_evidence.field_observation演进：默认历史输出
不变；新radio revision必须两端显式一致，未声明PSK/混合构建/错误预算拒绝。
独立完整airtime/A/R与actual PHY_OBSERVE、child handle/gen/epoch、syncword、原
publication guard和真实child退休共同验收；不是只比较requested寄存器。新scope
保存完整PSK原生结果，缺失/错handle/坏SED/错wire/错误publication都有反例。
旧opaque PHY观察器默认A/R=0仍保留原严格行为，不自动适配新模式或冒认互通。

软件证据artifacts/ws63-audio/body-psk4m-software-20261120-r1保存命令、首次失败、
49+4实际C日志、工具结果及源码输入SHA。正式重现：用该commands-final.json的
cmake/ctest命令在新/tmp目录构建；PYTHONPATH=tools/ws63_audio python3 -m unittest
test_periodic_body_psk4m。此软件节点后直接冻结两个新SDK，使用既有recipe的A参数
只追加--pcm-body-psk4m；先最终ELF/新字段身份审计，再原两板固定角色/源时长验证。
不以继续累加软件矩阵长期替代实板。当前物理仍A T305/G301已静止，未烧录此候选。

本节点补齐P1正式周期路径接入条件，不是业务AUTO或全geometry切换；高格式/
30ms与20ms目标、安全恢复/普通SLE、校准E2E/RF唯一封装/第三方、逐补零与长测
仍未完成。旧1MHz质量FAIL、UNCONFIRMED、UNKNOWN和M0～M5门槛全部保留，goal ACTIVE。

## 2026-11-20 P1首轮PSK4M正式BODY实板FAIL：接通后第二代故障

a32f93d2两SDK均完成、各72项最终ELF链接检查通过。正常OPEN实际wire为320B/
10ms、BODY323、MIC4、PSK4M/MCS10、4tick/向、event8、A3125/R6500；两端PHY_OBSERVE
实际format2/BW4、SED及PSK syncword均匹配、mismatches0，分别检查1322/1327次。
这不是只在内存写头或只跑opaque路径；实际标准BODY拆头、完整SDU周期交付、正式
回调及sink已运行。但首轮T301/G305第二代发生故障，原整体FAIL，矩阵2～4未执行，
不补跑、不重试、不提升候选或发布4MHz支持能力。没有执行RF/第三方或角色交换。

| 板/角色 | 公开接受 | 正式内容正确交付 | 实际消费 | 补零 | 本地expired |
| --- | ---: | ---: | ---: | ---: | ---: |
| 301/T | 582 | 201 | 201 | 373 | 225 |
| 305/G | 634 | 347 | 347 | 270 | 146 |

内容/重复/ISR回调错误计数0；8个实际FAULT_CALLBACK_SAMPLE的CRC另按固定PCM模式
独立重算一致，仅是有界样本，不是548份原始PCM全部离线采样。源第二代的实际
first-last跨度T2,827,599us/G3,289,946us；首代完整first-last未落盘，保持未知。
nominal3s及40s观察窗均不冒称实际持续时长，也不拿跨端跨度之和当连续长测。

### 失败分账与已知边界

组件生命周期计数可闭合，尚非逐SDU/逐补零对应：

1216公开接受 = 371本地过期 + 1其它本地failed + 1原生未编程取消 +
10原生TX→peer RX offered的UNKNOWN差额 + 28原生RX队列满 + 1 RX暂停阻止 +
12 RX副本取消 + 1进入BODY前的prestart/其它拒绝 + 233投影OTHER +
6 Host准入迟拒 + 4 Host派发晚 + 548正式有效。

原生accepted844=programmed/returned843+未编程取消1，Host collected844；已编程
退休仍全UNCONFIRMED，不是ACK。833 RX offered=804副本+28 full+1 blocked；
804=792任务回调+12取消，792=791 BODY准入尝试+1前置拒绝；791=552准入成功+
233 OTHER+6迟拒，552=548有效+4迟派发。原生错误描述符T5/G0另报，不与差额重复
相加，不凭位义命名CRC/MIC/flush。643补零不据这些总数逐次结案；UNKNOWN不称空口丢包。

T共享SERVICE_TIMING_SCOPE.clock_errors为234、G0。该计数源码同时覆盖TX采样、
RX采样/投影和source-origin查询，不能将234全部称RX锁存超时。明确的RX准入
OTHER有233、G0，且T ready-projection有234次rollback（含1次迟到拒绝）。缺少失败
当次latch/reference/project阶段与结果码，尚不能区分radio busy、reference失效、
投影拒绝或其它原因，更不能统一归因空口。下一复用该入口和原有clock capture，
补有界失败原因/阶段证据，而非再改锁、r1、缓存、credit或PHY margin来掩盖。

T FIRST_FAILURE为generation2/phase STREAM/line814/result TIMEOUT。line814是
事件消费点，不是最初故障指令。core receive_watchdog存在1s未接受媒体便FAULT的
规则；本轮缺原last_rx冻结值，不能仅据这个规则断言已证明触发原因。T后续native
MAP/crypto reason20 STALE发生在本地first failure后403847us，不能倒置为最初根因；
G的相应DATA记录在其本地端点故障前62615us。两板时钟未经校准，这些仅各板内部
顺序，禁止跨板直接相减。G断链原始reason16保留，不擅自赋会话级原因。

后读core固定字段发现两端已由正常故障退休后的backend_rearm推进至generation3、
DISCONNECTED，last_rx_us和backend_fault已清零；该读数不能反推generation2原现场。
保留core快照和脚本作为证据边界，不删除失败或将当前零状态冒充原轮无故障。

### 协议、map与安全退休

可见两代媒体START、相同nativeepoch1和第二代RXepoch2，但缺最终完整正常STOP/
RELEASE证明，整体生命周期仍FAIL。两笔正常0x25/26的实际目标/读回、旧事件退休、
新RX和正式BODY返回见证都存在；原update观察器仍因output_after_retirement不满足
正常CLOSED出口而FAIL，不因这些子事实放宽它。此处不是AUTO或全geometry完成。

原map结果initial_plan_map_match/first_event_live_map_match为true，
first_event_identity_match为false，后续完整transition/退休证据不足。首次T begin
条件投影加500us后与G begin尚差2us；这不是校准物理偏差或放宽身份判据的依据。
两端首图内容相同不等于首事件身份/整个reservation验收通过；原first8/map FAIL保留。

不再运行下一角色前已独立短暂停核/恢复读取：两端13字段原生资源全0，冻结公开
TX/RX used0、credit2；加密worker各allocated/deleted/freed1、pending/fault0，CPU
恢复。是固件故障取消/退休，不是正常RELEASE、自动重连或安全恢复通过。未强清、
未复位、未再烧录。当前仍a32f93d2 PSK候选T301/G305，静止/停放，无活动HIL。

组件已分配SRAM输入150496B（比前轮+8B），非全RAM/heap/EM/任务栈；选定OPEN
保留2912B、construction2608B。6个有限Host水位记录max3912/8192、overflow0，
不是所有ROM/IRQ/安全/异常路径峰值；relay4KiB水位仍未测。PHY报告局部208B在
退休出口；不将选定函数帧或有限短测最大值当全系统上界。

### 可复现证据与接续

body-psk4m-hardware-20261120-r1保存原观察器重放、只读summary/count ladder、
phase-update-review、源码/固件身份和独立重现；readiness-body-psk4m-20261120-r1
保存冻结矩阵、旧资源预检、首轮编排原FAIL、故障资源/core快照及terminal-state。
control/flash/snapshot-body-psk4m-*保存两次实际应用烧录、原UART和固定读回。
两个签名镜像SHA256：
- node1 d64765b465d91637b5a2566e358ca87f76f8ed696a1358c8d5a87e1bc9f92c78
- node2 1ef0271d302778c7f4f48fe59b17f8963225ab3b3ba81648f44848d48cf2802a
离线重现（仅review脚本，无设备操作，新目录）：
 python3 artifacts/ws63-audio/body-psk4m-hardware-20261120-r1/review.py /tmp/NEW_EMPTY_OUTPUT
原JSON、summary、phase review及两份选定UART共5文件独立重现字节相同。原FAIL不改；
SHA索引/提交回执在同目录。snapshot脚本会短暂停核/恢复，不属于上述离线重现。

本轮改变了下一排障动作：先核清T RX投影OTHER及原故障触发边界，再解除该具体
故障后继续原冻结角色验证。保留已接通的4MHz正式数据面和旧GFSK对照，不退回
无限低带宽微优化；不把548正确交付、当前资源零或软件53项通过冒称M0～M5、
高格式低时延、AUTO、安全恢复/普通SLE、校准E2E/RF/第三方或长测完成。goal ACTIVE。

本轮最终硬件/SDK证据索引2292项匹配，SHA256：
089fdd31a85e8a9afec768ab347549f42f278b7514f5621fbc5d05e6fd69591d。
软件489项和前轮5500项另行复验匹配；这是字节完整性，不是PCM/生命周期通过。

## 2026-11-20：正式 PSK4M BODY 的 RX 时钟失败分层（软件节点）

承接实现 a32f93d2d / 实板记录 4bdb4088f。旧实板第二代故障、548 正式有效交付/
548 消费、643 补零及原 FAIL 不变。T 的共享 clock_errors=234 还包含 TX/源起点；
RX projection OTHER=233 仅证明完整 BODY 后的投影入口拒绝，原记录没有原始结果和
阶段，不能断言 233 次均为锁存超时，更不能命名为空口丢包。故障后 gen3 安全重置
已清掉 gen2 last_rx；不能用当前快照倒推原 watchdog 触发点。

默认 OFF 的 `--pcm-rx-clock-trace` 仅允许显式 secure320B/10ms、PSK4M/MCS10、
Host2000、ready projection/RX admission 原候选。沿同一个 project_identity →
ws63_service_timing_project_rx → project_rx_owned → task_clock_observed →
audio_radio_task_project 分开取得任务时钟与条件投影结果。原包装器仍返回同一个
结果；不重试、不延长256次MMIO轮询，不启用旧TX CLOCK_CAPTURE、continuation 或
Controller provider，不调整 F=B+4、BODY3、PCM320、MIC4、credit2、60ms、r1/2ms。

所有者为既有 service_timing 的 parent-lifetime 固定元数据工作区，编译期限制≤2KiB；
无新媒体池/任务/借用载荷。仅前4失败保存 parent、stream/RX/native epoch、标准
counter/SDU/group、原生event、入队/取出/Host时刻、目标、原始结果、原生reference/
latch/span阶段和原已读取寄存器。task取得失败时 sample_valid=0，禁止复制上次成功
的旧 s->clock；仅取得成功而条件投影失败才保存可追溯 sample。失败阶段/类别/phase
全量计数饱和报告，首4之外显式 overflow。START不清掉旧代失败；记录不进入建链决策。

原生采样复用已存在的 observed 实现：成功路径不新增时钟读取；已准入的早期失败
相对普通调用增加一次TCXO读取，用于失败括号，仍在原IRQ排除区，不增加MMIO。
观测成本及抢占会影响墙钟，结果不是纯CPU时间、物理时钟界或修复。输出只接既有
静止退休 service_timing_report，禁止活动流逐帧打印。旧非选中构建不增加该工作区。

独立 rx_clock_evidence.py 校验 typed paired manifest、阶段/原因/phase与总账、首4
前缀、原始结果关联及溢出。observation_pass 仅表示分层计数/前缀有效；存在overflow
时 all_failure_details_complete=false，不能称全部失败逐帧结案。不能替代原PCM
质量、map身份、正常退休、安全/恢复或RF判据。库寄存器的忙与轮询结果也不是空口状态。

验证：artifacts/ws63-audio/rx-clock-software-20261120-r1，commands.json 为实际命令。
58个 ASan/UBSan C 测试（原BODY49、新模式7、原/新原生observed2）及1551工具测试
通过。新模式实际执行服务适配/条件数学/正式BODY回调/sink；Controller、SSAP传输、
EM、外部时钟/MIC/退休依旧夹具。失败模型覆盖初始busy/256pending/reference/span/
条件投影、旧样本隔离、失败输出不变、溢出、旧源代身份、busy及饱和。最初缺少测试
构建的R1 owner定义导致编译失败的日志保留；改用不携带队列时间的普通模型，生产
CLI仍强制已有RX admission时间观测。不是硬件通过。新SDK和硬件尚未执行。

下一：本节点提交后，两SDK冻结，核实际指令/静止报告边/栈/静态内存；按
configs/pcm-rx-clock-trace.json 仅一轮 T301/G305、每端两段标称3s/40s观察，无retry。
先核旧资源静止和当前固件身份。保留旧4轮计划剩余三轮未执行；诊断非原失败补跑。
若正常退休失败，只走已有安全故障退休快照，不以新轮追认旧FAIL。RF仍接309，不计
为音频证据；高格式低时延/AUTO/安全恢复/SLE/长测与M0～M5继续ACTIVE未完成。

SDK首构建 r1 已实际链接，但严格 quiet_RX_report 调用边检查拒绝：GCC将仅被固定
owner调用的 rx_clock_report 专化为 .constprop 变体，原审计要求唯一固定函数名。
原ELF、sign和失败日志保留于 build-rx-clock-node1-20261120-r1 / rx-clock-sdk-20261120-r1；
该候选未烧录。仅给新报告边加既有 noinline/noclone 属性保持可审核函数边界，不删除
或放宽 quiet 调用检查，不改变报告入口/数据/时序。修订后另建 r2 两节点候选。

r2 的新 quiet/observed 调用审计已通过，继续触发旧 pcm-session 审计的三条固定
legacy RX/clock 边拒绝；该候选同样未烧录。为新 typed opt-in 显式核对 resolve →
project_rx → owned → observed → bounded latch，以及 owned → 条件投影；普通/TX
wrapper另核，旧构建仍使用原边。用r2真实ELF离线重审108边全通过，不拿函数存在
替代调用。栈路径也沿真实helper而非未被RX调用的旧wrapper。1551工具重跑通过。
加入链接图中RX_CLOCK marker与选项一致性检查，下一 r3 为相同C源码的完整构建。

2026-11-20 r3 两SDK已完成，每节点72原审计集合全通过。C源码仍为15a9cf28报告边界
修订（工具构建提交f2b38de6），标准BODY/PSK/时限/池策略未变。ELF SHA：
node1 1d167372fbf2fdfc2a70f0731362eea513b666a29c9aa1433972f06b6abfbd1f；
node2 cc1574e91836a6cf50b0a7e0620d360e4447dba8ffd301523cb3a113d6b029e0。
证据rx-clock-sdk-20261120-r3；正式固件build-rx-clock-node{1,2}-20261120-r3。

独立栈审计rx-clock-stack-node{1,2}-20261120-r2：SRAM已分配组件输入151704B，
比原150496增加1208B，非完整RAM/heap/EM/栈预算。RX resolver336B、owned128B、
原生observed144B；wrapper尾调用前已恢复，选定capture608B/条件投影576B，不机械
加两个顺序分支。完整prepare/Host/IRQ/ROM/context仍不在此局部界内。最初工具仅
检测已被GC移除的旧project入口，导致整组service_timing_paths缺席，原r1输出保留；
已改为识别两种真实入口，18栈工具测试通过，r2两条RX路径实际边全在，不是完整峰值。
不因此增加另一轮软件矩阵；下一直接按已冻结单轮配方实板，旧失败不重试。

## 2026-11-20：RX时钟分层单轮实板结论（原质量FAIL保留）

构建f2b38de6（报告边界15a9cf28），冻结/栈工具4bd6abee；配方
pcm-rx-clock-trace.json，仅一轮T301/G305、无重试/角色交换。旧13字段静止、CPU
恢复和flash metadata身份核对后才写两份应用固件。运行与日志：
`readiness-rx-clock-20261120-r1`、`control-rx-clock-01-g305-20261120-r1`，独立证据
`rx-clock-hardware-20261120-r1`；原FAIL完全保留，原body-psk4m计划后三轮未补跑。

直接结果：T RX attempts439=成功238+取得时钟失败201；条件数学投影失败0。
全201的native phase均为LATCH，原始返回200×-8/TIMEOUT、1×-4/BUSY；与该板
PERIODIC_PUSH OTHER201及ready rollback201对账。不是父reference/SPAN或后续数学
投影错误。G481次取得/投影全部成功，OTHER0。T共享clock_errors204、G1仍包括TX/
源起点，不能用共享值代替RX201/0，更不能称为201无线丢包。

前4条直接寄存器证据，T stream1 SDU/counter/group117、120、122、125：
- 都从非busy initial发起请求，requested1/polls256，last bit31仍为1；
- TCXO失败括号73、77、75、69us，span_over0，没有达到原1000us跨度检查上限；
- reference sequence266、269、271、274，sample_valid0，没有借上次成功样本；
- 已保存对应native入队/取出/Host、标准目标、parent/stream/RX/native epoch。

这直接确认这4条因256poll仍pending被本地拒绝；全量phase+raw返回说明本轮主要
失败集中在该取得预算。剩余197条没有逐条寄存器前缀，overflow197明确，不能称每条
机制都逐帧实测。更不能回填成旧233OTHER的逐条证据。无数据证明延长轮询必然安全
或能治全部丢失；不能简单扩大poll或取消参考/IRQ所有权检查。下一修复应先复核ROM
请求完成语义、同一次pending请求的有界完成/不重发，以及Controller同步参考生产
时刻；现有1000us括号上限不是允许占用IRQ的性能保证，需保留native事件前沿与预算。
本轮不启用旧clock continuation/provider，也不移动r1、增加credit或缓存。

实际正式结果：T received236/consumed234/zero355；G457/457/141，bad/duplicate/
ISR回调均0。693正式=691实际消费+2本地STOP CANCEL尾帧，补零496独立。8条正式
回调CRC按对端pattern独立复算；非所有帧独立外部内容证明。G两次DRAIN各3帧真实
消费；T两次CANCEL各1帧，STOP仍关联、同通道再次START及最终RELEASE正常。原
formal两代检查和periodic_restart_lifecycle_observed=true；总体periodic链质量仍FAIL。

组件累计计数可闭合（不是逐SDU/逐补零/空口归因）：
1209公开接受 = 271本地过期 + 4本地其它失败 + 6native TX→peer offered UNKNOWN
+ 5native RX暂停阻挡 + 3prestart/其它BODY前记录 + 201RX clock拒绝
+ 22Host准入迟到 + 4Host派发迟到 + 693正式有效。
934原生接受/编程/退休/Host收回完全对账，全部UNCONFIRMED；credit最终2。原生错误
描述符T3/G4另记，未逐帧对应UNKNOWN，不命名CRC/MIC/flush。该轮没有native队列
满/拷贝取消；不能将与旧轮的差异写成未做交替/重复对照的优化效果。

四段实际源首末跨度：T2.986043/2.989959s，G3.039959/3.029969s，生成300/300及
305/304；40s仅观察，不是持续PCM时长。没有本轮角色交换、校准E2E或长测。
plan/首事件/首8事件live map身份及transition判据均通过，phase正常事务实际安装/
读回独立review通过；它们不是AUTO成功或永久排除map竞态。有限水位记录峰值最大
4116/8192、无overflow，relay4KiB栈仍未测，非所有路径最坏界。

两端独立postflight13字段全0、credit2，crypto worker allocated/deleted/freed各1、
pending/fault0，CPU运行；当前安装为node1 T301/node2 G305的r3取证候选、正常RELEASE，
没有活动构建/实验。保留旧故障及本轮FAIL。原标准唯一封装/RF/第三方、高格式低时延、
业务AUTO、安全/异常恢复/普通SLE及M0～M5长测仍未完成。

按释放无用构建产物授权，在实验和软件验证结束后，仅删除已确认无进程/cwd/fd引用
的两个可重建缓存：本轮src/output/ws63/acore/ws63-liteos-app和/tmp对应主机build。
删除前SDK签名镜像与node2归档一致，tracked文件0；保存CMake配置、逐文件清单与
精确脚本于rx-clock-cleanup-20261120-r1。逻辑总量419807599B（约400MiB）；保留
全部artifacts固件/ELF/map/源快照/原始UART/失败记录/ROM及Flash，根分区可用约230GiB。
离线复算5输出逐字节一致，缓存删除后再复算核对，不能删除原始证据换干净目录。

封存：rx-clock-hardware-20261120-r1/input-sha256.json覆盖4037输入，SHA-256
b08bb60d5930edd6f8e014405267484a5aa8c441e983c1b15255474567d8e3b7；逐项重核，
旧body-psk4m-hardware2292输入也再次匹配原index089fdd31…69591d。5个独立输出
（原判据重放、summary、phase更新、两选定UART）逐字节一致，删除缓存后再重放仍
一致。复现命令，在仓库根目录：
python3 artifacts/ws63-audio/rx-clock-hardware-20261120-r1/review.py /tmp/ws63-rx-clock-fresh-review
目标目录须不存在；仅离线读/写分析，不访问设备、不替换control-result.json。
完整构建命令在rx-clock-sdk-20261120-r3/builds.json，HIL冻结/精确命令在readiness
目录matrix-plan/round-01/driver，清理清单与脚本独立保留。当前未提交仅原有.gitignore
和20个iso_probe文件，不隐藏/删除/混入提交。后续依据LATCH证据实施安全取得修复，
保留全部原质量门槛；此取证节点不能关闭当前goal。

2026-11-20 接85e2b46a：已准备SDU与入口RX的局部排序候选，默认OFF

先复核HEAD/status/无活动HIL，保留原.gitignore/20个iso_probe，上一轮为实质进展。
四轮RX-only Controller证据仍原样封存。两映射B的T发送过期307/254，A85/83；现有
最新代first4源记录显示，B源开始生成可晚于绝对due约1.7..1.9ms，公开接受后还有
Host等待。部分发布拒绝选定时尚有几百us，原生入口已越截止；同ticket IRQ/task
区间包含抢占，不能当CPU耗时或直接解释全部丢弃。CYCLE_TRANSPORT是逐代TX账，
SERVICE_REJECT_SCOPE仅最新代；未把后者混作两代累计。生产推迟的具体原因仍未证明，
不直接删除relay的urgent RX/control保护。

代码直接事实：relay已复制PCM到原公开池后，Host根入口先跑BODY task service0，
才pcm_priority_pass（原flush），而flush本身保留session/peer STOP/security刷新、
TX前有界native ingress和TX后BODY task service1。对已经排队的完整SDU，入口RX
处理可能占用剩余收集预算。这条候选只减少其中有充分未来期限时的重复前置等待，
不是完整原因闭合，更没有把SourceJob3ms/Host2ms变成实测最坏界。

新--pcm-prepared-tx-first（typed version1），只用于当前PSK4M ready、retained relay、
RX-only Controller路径；排除held-first、Host continuation、mid-control入口实验。
原生产者准入/调度/绝对相位不改。实际Host读取当前parent/stream/core state、成功
relay_job/ticket、held receive due和sink due；以查询后的NOW比较共享业务模型的
Host2000+clock250=2250us工程lead。没有已准备SDU、合法入口内STREAM/副本代次不符，或已到期/
临近deadline/期限查询异常/零时刻/溢出，保持原RX-first；入口parent/任务所有者
等参数错误沿原异常出口失败关闭，不以偏好替代合法性。无截止点的BUSY只表示没有
已持有的期限，不证明没有新到native数据；原TX前有界接收仍重复完整准入。

确有准备副本且已知期限均远于lead时：原pcm_priority_pass/flush→原入口service0。
否则：原入口service0→原priority/flush。入口service0每个成功分支一次，原TX前
native ingress、TX后service1、正常control/STOP/security/resource检查全部保留；
不移动r1、2ms、本地sink轴、A/R、PHY、池、credit或BODY。偏好不是提交/交付授权，
发送时仍做原生时刻/资源复核；中途STOP仍取消已有副本。无新任务/队列/ISR应用逻辑。

只在资源退休后的原任务报告中输出PREPARED_TX_ORDER及first4偏好点，含parent/stream/
ticket、query NOW/receive due/sink due，记录满计omitted。计数为偏好，不冒充每次
都已完成TX；仍用原receipt→native→正式RX/消费和生命周期/资源证据独立判定。
这版未预知所有新到RX的deadline，也无全IRQ上界；需实板验证是否将TX迟到转移到RX。
仅memory中偏好/主机顺序测试不算双向交付改善。

80相关C ASan/UBSan通过：既有正式BODY/native RX链、实际endpoint/core/work和实际
control helper分支，覆盖lead边界、sink/RX紧迫、未知query、溢出、新/旧代次、STOP、
取消与原所有权；native/时钟/无线仍有夹具，非硬件结果。1562项工具测试通过，SDK/硬件另行保存。
artifacts/ws63-audio/prepared-tx-software-20261120-r1保存命令、原始输出；此前FAIL不变。
下一仅按configs/pcm-prepared-tx.json冻结同源码B/C四SDK与BC CB两角色四轮0重试，
每端两段标称3s/40s观察，保持旧原判据和安全门槛。收集正式交付、消费、过期、补零、
Host迟到、TX退休/credit，先测排序机制是否实际运行。候选未推广，高目标/AUTO/
安全恢复/SLE/RF/校准E2E与M0～M5继续ACTIVE。

c2ec84bb首个C SDK编译成功，但原RX-entry审计仍要求root直接调用service0，因新
入口函数而正确失败，原失败目录build-prepared-tx-c-node1-20261120-r1保留，不算
已完成SDK。修正工具显式验证root→pcm_prepared_source_entry→原service0，同时
保留后续native ingress边界；栈审计也加入真实入口层，不省略驻留。对该失败构建
的实际ELF另行核对prepared/source-priority/BODY dispatch三组审计均过，保存于
prepared-tx-link-review-20261120-r1。生产C无修改；完整SDK仍须通过全部剩余审计，
不能以这三组局部结果代替。尚未烧录新候选，当前仍旧A T305/G301静止。

b18239be完成四SDK（prepared-tx-sdk-20261120-r2），B各73、C各74审计全过；C原
入口helper/偏好查询/同guarded flush及原pre/post RX边界已在实际ELF核对。80 C/
1562工具仍为软件结果。B也按同源码重编，不能把它当成上轮二进制完全相同的镜像；
本轮四SDK统一来源，不混用旧B替代。完整命令/ELF/map/哈希在该SDK目录及各build。
B1 signed e466fe9b8b09316cd90c3dd1992e91cd4f726d553638d5afb1bfb91b08464782
B2 signed 4fb28dd622e5e761a19c9e340309b0ab0c9f3c296a48dcec83b43742b76c6fa1
C1 signed aa43f0ac88eb40eb12f874ec296863d6efd3eb8815e4d70a10ae73b0e2260127
C2 signed a3adb64922c9401e5eaff4f1822a6becd3b7e4ea36150a453cebfd2167e9d3d5
RISC endpoint B2968/C3144B，新增私有tx_order168B、含对齐增长176B；两份私有静态
存储使组件SRAM输入段152272→152624B（+352），非总RAM/EM/堆/栈预算。选定原
OPEN2912/RX608/576不变，priority rearm实际路径624→656B计入32B新入口；非完整
上下文/ROM/ISR峰值证明。脚本及DWARF输出在prepared-tx-stack-20261120-r1。

现在冻结新BC CB四轮，安全预检对应旧A T305/G301和round04 flash metadata，
不得用旧B节点布局读内存。合法空STOP尾帧仍仅是覆盖不足；C偏好次数0只作未覆盖，
不伪造机制已运行，记录原FAIL后可在其他检查通过时继续另一映射。缺失/畸形/错误
parent或lead元数据、map/安装/资源/CPU/原正常协议异常必须停止。硬件尚未执行。

2026-11-20 prepared-source BC CB实板完成与负结果（c2ec84bb / b18239be / 4b830c36）

事先冻结4轮全部执行，0重试，B/C均同源码r2 SDK、严格RX-only Controller；本轮没有
改变标准BODY/PCM、F=B+4、A/R、r1/2ms/60ms、credit或PHY。每端每轮2段标称3s，
16段首末生成跨度2.987825..3.050120s（逐段stop_observed_us另保留），40s仅观察。

|轮次|公开提交|本地过期|其它TX失败|原生安全退休|正式交付|数字消费|STOP取消|补零|
|---|---|---|---|---|---|---|---|---|
|B T301/G305|1208|461|5|742|703|691|12|490|
|C T301/G305|1192|435|21|736|676|668|8|514|
|C T305/G301|1204|413|9|782|728|718|10|462|
|B T305/G301|1207|455|2|750|718|707|11|474|

C确有执行偏好：T301/G305为550/607次，T305/G301为591/604次；共2352偏好、44次
sink临近而保留RX-first，gated5558，checks7954闭合；receive_urgent/unknown/
clock_invalid/saturated均0。16条first4偏好点的parent/stream/ticket与未来2250us
边界独立校验；偏好仍不等于该帧实际完成下交，后者沿原receipt/native账判定。
记录省略546/603/587/600明确，不能把first4当成全程逐次排序证明。

局部有作用但不能推广：两映射T发送过期B389/330→C325/323，T安全退休B204/267→
C236/266；整体过期B916→C848，安全退休1492→1518。但C其它TX失败30（B7）、
源序号跳过22（B6）、RX取得拒绝44（B4）、Host准入晚48（B29）；正式交付合计
C1404低于B1421，消费C1386/B1398、补零C976/B964。两映射正式总数一降一升，有限
BC CB不是稳态/最坏界或统计因果证明。C保持默认OFF、仅诊断对照，不替换主线。
不能只据过期减少宣布供给或音频问题解决，也不能反称本项毫无局部效果。

RX拒绝均T侧：B2/2、C19/25，全部getter PAIR/BUSY，数学投影失败0、REFERENCE/
AGE/ADMISSION拒绝0。C有效副本最大年龄1659/2215us、跨度26/26us，G各0取得拒绝。
C first4 PAIR各4、其余15/21详情未保存；B2/2均有详情。seen/stored/invalid与原因
只是直接证据：getter在最新采样无效时不拷贝原始pair，日志before/after/coarse0
是占位，不证明原ISR获得零时间。原producer PAIR分支含before0、逆序、跨度超限、
coarse超30bit、sequence耗尽等检查，现有记录不能区分具体触发项。此前“可能是
电源/唤醒/TCXO重入/硬件取数”的解释仍为假设，不据此加ISR读钟或修改状态位。

下一优先在原Controller producer已有输入上补有界无效pair原因/raw coarse/
原before-after与seen/sequence关联，不新增读钟，不借此放宽same-reference/age或
将未知值当有效。先关闭这个具体诊断缺口，再决定生产/查询策略。保留T源生成与
Host等待支线：最新流SourceJob超3ms B292/278次、C280/280次，观察到的job max为
B14235/11736us、C14232/8920us，含IRQ/抢占/等待，非CPU或未来上界；当前3ms+500us
声明尚未形成可靠执行预算。C入口重排也没有修复生产者本身的延后。

C T301源跳过18次，原SOURCE_SKIP只保留first8，gap_max22967us；源记录sample6
出现较小index，表明存在跨START记录解释风险。原字段没有明确generation/origin，
不能仅按index或elapsed把每条正式归属到某个stream，更不能逐帧结案补零。应复用
源现有观测补代次/绝对源due和实际时刻，并将“实际到期源因RX/control或host_due
而被推迟”与未来未到期唤醒分开。不要把RELAY_SOURCE_SCOPE的deferred_host总数
直接当成丢掉的音频帧数，也不凭局部首4推断所有发送过期原因。

原验收保留：4轮quality=false，4轮原periodic_restart_lifecycle_observed=false，
原因均包含G侧正常DRAIN的非空尾帧覆盖不足（原tail_cancel=false），未改判据。
独立原正常控制/journal、同native epoch双START及RX epoch1/2、STOP/START/RELEASE
和资源账成立，按事先规则安全接续。first8 live-map身份、phase事务真实安装/读回
均通过；fence每端641/640/633/639 normal=settled，late/skipped/fault0。8端postflight
13资源字段均0，worker各allocated/deleted/freed1、pending/fault0，公开池0/credit2，
CPU已恢复；没有强清或额外恢复复位。当前B T305/G301已正常RELEASE。

公开4811=1764本地过期+37其它失败+3010原生安全退休；3010全UNCONFIRMED，不推断
空口成功。原生到peer offered UNKNOWN12、RX blocked14、BODY前16、RX clock48、
Host准入晚77、派发晚18、正式2825可闭合到3010。正式2825=消费2784+STOP取消41，
另补零1940；仍不是逐次补零归因。原生错误描述符13与UNKNOWN12未逐帧对应，不
命名CRC/MIC/flush。正式内容/重复/ISR回调错误计数均0，32条采样CRC独立重算一致，
并非独立捕获全部载荷。有限Host水位B最高3912、C4116/8192，overflow0，不是全峰。

重现：在仓库根执行
python3 artifacts/ws63-audio/prepared-tx-hardware-20261120-r1/review.py /tmp/ws63-prepared-tx-new-review
目标须不存在，纯离线无设备操作。四原判据重放/phase复核、8份selected UART与
summary共21文件（含4空stderr）新目录字节一致；缓存删除后再跑仍一致。冻结计划、
每轮flash/campaign和pre/postflight在readiness-prepared-tx-20261120-r1；源码/
固件/原始UART及原FAIL全部保留。input-sha256.json覆盖5587输入，SHA256
b2507fde86ad2c84a69a4ba670ddb2028114a273dac9c5e4eaa8547994462ed2；旧4697及4419输入
也全量匹配原索引。实际固件源码c2ec84bb，审计b18239be，硬件冻结4b830c36；r1
失败SDK没有烧录。库/ROM身份不变，重现命令/配置/哈希均可追溯。

实验与独立重放终止后，只清无进程/cwd/fd引用的SDK app和本轮/tmp CMake缓存，
保存清单/配置/脚本到prepared-tx-cleanup-20261120-r1，逻辑470856255B（约449MiB），
根分区约230GiB可用。失败构建、固件、ROM/Flash、原始日志/源码没有删除。仍仅
原.gitignore及20个无关iso_probe文件未提交，未推送。RF唯一封装/前置区F=B对照、
校准E2E、第三方、高格式低时延/AUTO、安全恢复、普通SLE和M0～M5长测继续未完成。

2026-11-20 原Controller PAIR输入已实板判别（d8838d22/f98cd4cd）
----------------------------------------------------------------
固定两角色各1轮、每端两段名义3s源、40s仅观察、0重试。T301 PAIR7/T305 PAIR27，
保存8个不同publication均span>1000us（3578～3908），26查询无详情；G PAIR0。
旧getter0是占位，不能解释成原TCXO0。原ROM存在请求/bit31轮询，但墙钟尚不能拆成
纯轮询或抢占。不要直接放宽span、挪r1、复标旧reference或加读钟；下一用既有IRQ
和任务观测拆括号，源到期延期与skip身份独立补齐，不再盲调入口顺序。

实际正式/消费/STOP取消/补零743/734/9/449及678/667/11/512；原质量/空尾覆盖FAIL
不变。2406提交=849过期+29其它失败+1528安全退休UNCONFIRMED，native到RX缺口4仍
UNKNOWN，不能称空口丢包。正常协商/首8live map/实际phase读回及4端资源0/credit2/
worker回收/CPU运行有独立证据；有限Hostpeak3912不是全上界。当前C诊断T305/G301
已RELEASE，下一使用pair-diag实际镜像及round02 flash metadata做preflight。

81 C sanitizer、1566工具、两SDK各74审计，与两轮实板分账。完整命令、实际首末
生成跨度（2.988423～3.049967s）、固件身份和2453 SHA索引见controller-clock-provider
末节与pair-diag-hardware-20261120-r1。11输出独立及清理后逐字节复算一致，旧5587/
4697/4419证据重核保留。清可重建491482393B（root207136876/tmp284345517），未删
证据。未推广C，高格式低时延/AUTO、安全恢复/SLE/RF/校准E2E/M0～M5仍ACTIVE。

2026-11-20 到期源让行与SOURCE_SKIP身份（承接2baac10c）
--------------------------------------------------
当前已直接判明8条PAIR的长采样条件，但既有IRQ成本前缀不是同一窗口，不能拿它
证明ROM纯等待。发送侧另一实际缺口是RELAY_SOURCE_SCOPE.deferred_host混合了
未到期与到期调用；旧SOURCE_SKIP缺generation/origin，无法跨START逐帧关联。
本小里程碑先修复该证据接口，不改变原让行分支、原SRC绝对轴、生成/提交/STOP、
PCM、封装、无线、r1、缓存或credit。旧历史记录不逆向猜测代次，旧FAIL继续保留。

仅现有relay构建pcm_source_due_diag_version=1：用原先已读取的now/reasons与Host
hint进行分类，未新增TCXO、Host/native查询、task/queue或PCM副本。SOURCE_DUE_SCOPE
区分pre_origin/closed/not_due/due；due分allowed与deferred，后者再分raw dirty24、
Host hint到期、两者同时。other是未到期/关闭等仍走旧让行分支的计数，deferred+
other必须等于旧deferred_host。让行查询数不是不同SDU数，Host hint不是RX准入授权。

当前预期source ordinal只有一个private wait：保存同parent/source generation、
origin和next的首末实际让行时刻、查询数、首末reasons/Host hint。生成尝试开始时
关闭episode（attempted，不宣称生成成功）；STOP/故障/远端停止关闭为cancelled。
同代次/next/origin不一致、逆时或计数饱和只报观测invalid，不改变媒体结果。
复用原8条SOURCE_SKIP，另输出SOURCE_SKIP_ID，把[旧next,index-1]和当次observed/
origin/period/generation绑定。发生skip且已有同ordinal让行episode才复制其metadata；
没有则queries0，其原因保持UNKNOWN，不能称为Host让行或空口丢包。
首末跨度不是连续阻塞时间、纯CPU成本或唯一根因，中间抢占/等待仍可能存在。

实现app/audio_pcm_endpoint.c，实际endpoint/core/work测试同时覆盖旧让行不生产、
下一次生产不移动due、同代次跳2帧的让行记录、无让行跳帧、STOP取消和旧代次隔离。
工具复用relay_source_evidence.due_observation与原formal profile，核原计数闭合、
CYCLE_TIME身份、SOURCE_TIMING前8前缀、代次内不重叠范围及首末条件；未声明/缺失/
伪造信息失败。legacy版本0结构不变，不能靠新工具改写历史结果。

软件：相关81/81 Clang ASan/UBSan、1570/1570工具通过，证据source-due-software-
20261120-r1/{commands.json,2.log,tools-final.log,inputs.json}。内核/时钟/底层仍是
主机夹具，非实板结果。新静态存储/栈须以SDK实际DWARF/map复核，尚不报预算通过。
下一复用pcm-rx-pair-diag.json完全相同两角色/2段3s/40s观察/0重试矩阵，唯诊断版本
增加。先核当前pair-diag C T305/G301实际ELF/metadata静止，不用旧B。构建冻结后
尽快实板读该接口，不追加无关纯软件前置，不把本项当传输性能修复或M0～M5完成。

02d81163首个SDK在source_due_observe的goto跨局部初始化处触发原厂GCC
-Wjump-misses-init，失败build-source-due-node1-20261120-r1保留，未烧录。已改
等价早返回，原分桶与媒体决定不变；5项受影响relay/control sanitizer复测通过。
既有2轮pair-diag control-result经新工具按JSON归一（tuple/array表示）完全相同，
没有重判旧结果。SDK第二次构建前单独提交该编译兼容修正，不将主机通过称为SDK过。

源due SDK r2已冻结（实现02d81163、兼容37782b92，r1失败未烧录）：两SDK各74审计过。
node1 signed e4db9db799c1f381dea1b4dd0ef195900ce73a70ff1f30feb86beac64e9aa115
node2 signed 390cbd345e0e3100acc5b016479d0b1b03105dbe727d60b8f30f031693efadd6
实际DWARF wait64B、due trace136B、skip120B、endpoint4048B；两份常驻/退休端点
合计使组件SRAM输入152992→154800（+1808B），不是厂商栈/堆/EM/总RAM预算。
选定OPEN2912/RX608/576未变，native clock入口48/96B；不作全峰值保证。
实际有尺寸ELF中producer直接TCXO调用点前后都是1个，两个新cold/count helper无
直接读钟/radio/notify/alloc/打印；其作用域只是选定直接调用，不是完整CFG/IRQ成本。
详source-due-sdk-20261120-r2/{freeze-summary.json,source-due-call-sites.json}及stack
证据。下一按既有固定两轮实板，先用pair-diag C T305/G301镜像核资源静止。

2026-11-20 源due身份两角色实板结果（02d81163/37782b92/361e1578）
----------------------------------------------------------------
复用固定两轮矩阵T301/G305、T305/G301，0重试，r2固件；每端两个名义3000ms源，
40s仅观察。8个实际首末生成跨度2987326～3049932us。当前两板已正常RELEASE，
装source-due r2 C诊断node1 T305/node2 G301；未推广该排序/诊断配置。

| 端点 | checks | not_due | due allowed/deferred | 非due等旧让行other | due episodes/skip episodes |
|---|---:|---:|---:|---:|---:|
| T301 | 1697 | 1056 | 582/56 | 998 | 28/17 |
| G305 | 1888 | 1276 | 610/2 | 987 | 2/0 |
| T305 | 1668 | 1028 | 589/49 | 952 | 28/11 |
| G301 | 1950 | 1340 | 608/1 | 1009 | 1/0 |

合计旧deferred_host4054=到期让行108+非due等3946；108=dirty-only74+Host-hint-only6+
两者28。所有59个已观察episode最终进入生成尝试，cancelled/active/invalid/saturated0。
checks不是全部relay kicks，episode不是帧数或对端交付。总28个skip事件丢29个源
ordinal，计数均在skip决定时有匹配wait；只有前缀16个事件/17个缺失ordinal保留了
逐项身份与首末让行，剩余12个缺失ordinal不能逐帧结案，更不能据此断定唯一根因。
T301前8条均源代次1，T305前7条代次1、第8条代次2，不能再按相同index混作一帧。
T301前缀首个让行到生成尝试观察跨度6024～19559us、T305为6733～11729us，
首个让行本身已比该ordinal到期晚582～4320/1344～4370us；不是连续阻塞/CPU耗时。
last到真正源尝试又有2553～3228/2417～3763us未分解等待，不能只怪一个guard。

直接源码补充：work.dirty bit0=retirement，bit1=submit，bit2=deadline，bit3=control，
bit4=RX。ws63_native_work_defer_control()也把适配器内部“源flush后必须续办控制”
写为bit3，与外部真实控制通知合并；源码pcm_handoff_enter/try保留下一Host回调必须
完成正常控制的防饥饿语义。因此样本中的bit8不能直接命名为对端参数事务。
下一应区分内部续办身份与真实外部控制，核查能否在不跳过正常control_resume、不
推迟RX/sink、不增加队列的条件下提前准备纯PCM。不能简单删除mask24或控制续办，
不能把所有source skip归因于该合并；须独立候选、正常状态重检和两角色实板对照。

| 轮次 | public/本地过期/其它失败/native退休 | 正式/消费/STOP后取消/补零 |
|---|---|---|
| T301/G305 | 1192/453/32/707 | 646/637/9/517 |
| T305/G301 | 1197/384/26/787 | 706/698/8/483 |

2389提交=837本地过期+58其它本地失败+1494安全退休UNCONFIRMED。
1494=2 native到peer offered UNKNOWN+9 RX blocked+1 copy STOP取消+6 BODY前其它+
77 RX clock拒绝+40 Host准入晚+7 Host派发晚+1352正式交付。1352=1335消费+17 STOP
取消，补零1000未全逐次归因。2个native错误与2个UNKNOWN数相同不代表一一对应。
正式内容/重复/ISR应用回调错误0，16个有界CRC样本独立校验一致，非完整RF捕获。
新PAIR T37/40，保留8条仍span3579～3722us，69次无原始详情；不是通过新trace修复。
该轮不是有控制的前后性能对照，不能从更差/更好的计数推断诊断开销或策略因果。

保留两轮原质量FAIL与G空DRAIN非空覆盖FAIL。独立复核新增发现第一轮G305的
NATIVE_EVENT_FENCE normal640+late1=settled/next641；其余3端全normal。原全normal
判据该端仍FAIL，不能以正常回收遮盖事件迟到。首次review的全normal断言失败保留
review-attempt.py/log；完成负面复核只区分“计数安全退休”与“所有事件按时”，新增
original_native_fence_pass=false，原控制验收器及control-result未改。无该次late的
具体event时间，不能强行与某个UNKNOWN/补零对应。

两轮首8 live map、同native epoch的STOP/START/最终RELEASE、正常phase协商和实际
读回成立。4端13项native资源0，公开池0/credit2，worker分配/删除/释放各1、无pending/
fault，CPU resumed；未强清或恢复复位。有限Host峰3912/8192；producer入口144B不变、
source_due_cancel/count16/0B，静态组件154800B，不是ROM/IRQ/异常/堆/EM完整上界。
IRQ47在该ELF实际符号是0x14d400 dts_osal_gle_isr（通过0x183924间接调用），
gle_isr_init_ram静态将0x35b990 gle_isr写入该slot；运行slot未新读回，不把静态
初始化当运行现场。OsIntHandle对47路径调用ArchIntUnlock，需考虑嵌套IRQ；这些是
当前ELF静态证据，仍不能将PAIR墙钟全部归为原ROM忙等。

证据：artifacts/ws63-audio/source-due-hardware-20261120-r1/summary.json及readiness-
source-due-20261120-r1全部UART/flash/pre-postflight，SDK r1失败与r2身份均保留。
纯离线复现（目标新目录）：
python3 artifacts/ws63-audio/source-due-hardware-20261120-r1/review.py /tmp/ws63-source-due-recheck
11文件独立和缓存清理后逐字节一致。3213输入索引SHA256：
3239ec34ec5c72b2b7ff5a46edf50966aea0f43e6df0577ce71b660297f33c97
旧2453/5587/4697/4419输入全量重核。仅删无引用的SDK/host CMake cache475273308B，
其中root207219813、tmp268053495，清单/配置见source-due-cleanup-20261120-r1。
当前仍仅原.gitignore及20个无关iso_probe未提交，无push。RF/第三方、校准E2E、
高格式低时延/AUTO、安全恢复、普通SLE、逐帧补零及M0～M5长测继续ACTIVE未完成。

2026-11-20 内部控制续办原因位隔离候选（接8568ea22，默认OFF）
---------------------------------------------------------
直接源码确认：源flush后ws63_native_work_defer_control()原先置dirty bit3，与真正
外部控制notify(3)共用。producer mask24同时阻止两类原因，源到期可能因内部续办
无法先准备纯PCM。控制owner的pcm_handoff_enter()记录resume；pcm_handoff_try()
对resume始终禁止再次yield，即使该Host回调已有新源帧，也必须进入正常控制。
因此本候选不删正常控制、RX/sink门槛或mask24，仅用独立私有工作位32标记内部
mandatory follow-up。外部control仍8、RX仍16、原Host到期hint仍生效。这是本地
调度原因，不是标准帧字段、并非新增协议命令，也不是新提交或空口成功授权。

--pcm-internal-handoff/WS63_AUDIO_PCM_INTERNAL_HANDOFF，仅准入既有prepared relay
/source handoff、strict RX-only路径，排除Host continuation等不同入口实验。默认
OFF代码仍置bit8；开启只改defer_control的dirty位，原单槽预留、真实EventWrite、
失败rollback、一次post一次续办、原状态/parent/security/STOP及control_resume均保留。
没有新task/queue/时钟请求/PCM字段/时间目标/缓存/credit/PHY参数。
SOURCE_DUE_SCOPE原语义保留；任务退休输出INTERNAL_HANDOFF_POLICY与到期且只带内部
位时允许准备的计数。该计数不是提交/发送/应用交付；0只表示未覆盖，不能冒充通过。
正式验收仍要求原SOURCE_HANDOFF yields=resumes=controls，pending/stale/errors0。

实际endpoint/core/work组合验证内部续办可提前准备下一纯PCM，实际外部control、
RX及Host到期仍阻止；同一队列/原due/credit不变。原控制resume helper禁止再次yield
测试独立保留，完整Host防饥饿仍须实板复核。84相关Clang ASan/UBSan+1旧continuation
模型通过，1574工具通过；两个旧source-due完整JSON结果复算一致。
工具source_handoff_evidence独立核ledger、私有位/urgent mask及启用覆盖；ELF审计
要求实际OR32→同word store→原EventWrite，并保留旧word rollback，不以marker代替。
证据internal-handoff-software-20261120-r1，暂非SDK/硬件或性能改善。

下一固定ABBA四轮、两角色，A旧混合位/B分离位；每端两段名义3s、观察40s、0重试。
配置pcm-internal-handoff.json引用原pcm-rx-pair-diag.json参数，不复制另一套时隙表。
两个arm同源码重建（条件编译会改变__LINE__及诊断地址，不能假设旧image逐字节同一），
冻结4SDK后实板。先按当前source-due r2 C T305/G301实际ELF/metadata核静止。
保留全部原质量FAIL；event late仍时序FAIL，fault/skipped/cancelled/未退休引用阻止
后续轮次。候选没触发只记录覆盖不足，不能伪造通过。高目标/AUTO/M0～M5仍ACTIVE。

内部续办候选四SDK冻结（源码dc9cc257）：A关闭/B开启，两角色各74审计过。
A node1 4ba038029ff4fa9fb7b06c84ef9243bf0359c610c1435e6b6342a71703ae4cd5
A node2 5e3d67f95ef8dd9555944b5bb20b6726983266d3fd32988d7f8fc63b2d471041
B node1 70e5b580469314eabde0defbfcf663cfd5577e75be869985e27e2fadcea5ef43
B node2 9feef9892981b3c998602c0afb3949fd8ba112809d94d647ce5a04e368b0621e
以上为signed SHA256，完整ELF/manifest/asm身份、命令、审计和DWARF见internal-handoff-
sdk-20261120-r1/freeze-summary.json。B原work word OR32/store/EventWrite/rollback
指令检查成立；A仍旧分支。组件SRAM A154800/B154816（+16B计数/对齐，两份端点），
选定OPEN2912/RX608/576不变；producer入口144、handoff_try16、defer_control32B，两arm
相同。不是全Host/IRQ/ROM/异常/堆/EM预算。ROM/Controller lib SHA与固定身份一致。
下一先核当前source-due r2 C T305/G301静止，再固定ABBA两角色，0重试，不改原门槛。

2026-11-20 内部续办位同源码ABBA实板（dc9cc257 / 81c3ac8b）
--------------------------------------------------------
固定A关闭/B开启，A-T301/G305、B-T301/G305、B-T305/G301、A-T305/G301，0重试，
只写两块授权板应用。每端两个名义3s源，40s仅观察，16个实际首末生成跨度2986379～
3039960us；实际source/cycle首末和停止观察记录均保留，不把观察窗当连续PCM时长。
所有PCM、标准BODY3/F=B+4、MIC、PHY、A/R、r1、本地2ms、缓存、credit不变。

| 轮次 | public/本地过期/其它失败/native退休 | 正式/消费/STOP取消/补零 |
|---|---|---|
| A T301/G305 | 1185/440/28/717 | 638/631/7/544 |
| B T301/G305 | 1198/421/16/761 | 703/695/8/487 |
| B T305/G301 | 1196/407/26/763 | 692/682/10/501 |
| A T305/G301 | 1194/459/28/707 | 637/627/10/548 |

| 有限对照合计 | A | B |
|---|---:|---:|
| source skipped ordinal | 40 | 22 |
| 本地TX过期/其它失败 | 899/56 | 828/42 |
| native安全退休UNCONFIRMED | 1424 | 1524 |
| 正式有效交付/消费 | 1275/1258 | 1395/1377 |
| STOP取消/补零 | 17/1092 | 18/988 |
| RX clock拒绝/Host准入晚/派发晚 | 59/64/12 | 50/40/12 |
| native到peer offered UNKNOWN | 0 | 12 |
| native错误描述符 | 0 | 15 |

B正式交付和供给计数较好，但新增12个UNKNOWN与15个错误描述符，二者未逐帧证明
对应；未核实的状态位不命名CRC/MIC/flush。不能只看平均交付增加就推广，也不能
据4轮将差异定为新位策略单一因果或受控RF性能。候选保持默认OFF，原4个质量FAIL
全部保留。原lifecycle覆盖第1轮A因G空DRAIN未满足，后3轮原判据通过；不能泛称
4轮生命周期验收全部通过。所有8端原native event fence normal=settled=next，无
late/skipped/fault；这不能覆盖RX描述符错误，也不能代替完整时延/安全/长测验收。

B内部原因位确实触发：T301/G305允许到期准备5/1次，T305/G301为8/3次，共17次。
B2394次public提交无拒绝，SOURCE_HANDOFF yields/resumes/controls均2377，差17；
A2379次提交与3个控制账本均2379。原control_resume未饥饿、pending/stale/errors0。
该闭合说明17次源准备与已有续办合并，不证明17帧空口成功、也不等于少17次实际
Host队列分配（RX/完成等仍会合并唤醒）。正常SSAP/LLCP事务及phase协商、实际安装/
读回另有独立证据，不仅凭controls入口计数推定所有控制响应时延有界。

总4773提交=1727本地过期+98其它本地失败+2948native安全退休，全UNCONFIRMED。
2948=12 UNKNOWN+17 RX blocked+12 BODY前其它+109 clock拒绝+104 Host准入晚+
24派发晚+2670正式交付；2670=2635消费+35 STOP取消。2080次补零未全逐次归因，
62个源ordinal跳过不是空口丢包。正式内容/重复/ISR应用回调错误0，32条有界CRC
独立重算一致，不是完整RF载荷捕获。109个PAIR中保留16条原输入均condition3、
span3623～4001us，其余93无输入详情，仍不能把括号全解释为ROM纯忙等。

4轮同native epoch STOP/START/最终RELEASE、首8 live map、正常phase实际安装/读回
成立；8端13项native资源0、公开池0/credit2，worker分配/删除/释放各1，无pending/
fault，CPU resumed。没有强清引用或恢复复位。有限Host峰A4180/B3912（8192栈），
不是全部ROM/IRQ/安全/异常路径峰值。当前装A混合位baseline node1 T305/node2 G301
（build-internal-handoff-a-node{1,2}-20261120-r1），已正常RELEASE；下轮必须用这份
实际ELF及readiness-internal-handoff round04 flash metadata做preflight，不能用旧
source-due或B布局。B保持独立后续对照，不作为支持能力或合格固件发布。

源码/SDK/测试/参数/工具在dc9cc257，冻结81c3ac8b；证据根internal-handoff-hardware-
20261120-r1，summary/comparison/provenance及readiness全部原始日志、固件、快照。
纯离线复现（新输出目录）：
python3 artifacts/ws63-audio/internal-handoff-hardware-20261120-r1/review.py /tmp/ws63-internal-recheck
python3 artifacts/ws63-audio/internal-handoff-hardware-20261120-r1/comparison-driver.py
21项原验收器回放/phase/选定UART/summary输出独立及缓存删除后逐字节一致。
4756输入索引SHA256：ea18a7401da96523e679142f455d691f5236e32178808cdb48fe06ae1472e1f6
旧3213/2453/5587/4697/4419输入全量重核；没有删除旧FAIL、修改原判据或重写control-
result。仅清无引用的SDK/host CMake缓存486879985B（root207269717/tmp279610268），
保存清单/配置到internal-handoff-cleanup-20261120-r1。根可用约230GiB。

下一继续优先拆TX进入期限与Host新锁存等待，核对是否可合法利用既有、当前reference
匹配的Controller有效副本，不能复标旧reference、使用坏pair或擅改strict RX来源。
不得重复旧global Controller失败配置。B新增底层异常独立按event/phase/owner身份
追踪，不把它长期作为其它协议工作的前置阻塞，也不以更少发包规避。高格式低时延/
AUTO、同步/校准E2E、原生RX错误/UNKNOWN、逐次补零、安全恢复、普通SLE、RF/第三方
及M0～M5长测仍未完成；goal ACTIVE。

### 2026-11-20 TX 当前 Controller 副本优先：隔离候选，尚未实板

承接 4083beae，不推广内部续办位 B（15 native errors/12 UNKNOWN）。当前实际装机为
A mixed-reason T305/G301，已正常 RELEASE；新候选使用同一 A 源码/参数，只有显式
`--pcm-tx-controller-first` 打开 TX 路由。strict RX-copy、source origin/guard 原 Host
取钟、原 receipt→唯一 collection target、PSK4M/MCS10/A3125/R6500/F=B+4、60ms/
2ms/credit2/所有原质量门槛不变。原失败和每轮原生错误继续保留。

直接代码证据：完整 SDU receipt 在 TX 取钟前冻结；SELECT 过期同时有 entry_late 和
clock_late，不能一概叫取钟慢。上一 A1 T301 首拒绝 clock bracket 13us，receipt 已在
临界窗口，说明本项仅判别一个机制，不能承诺解决所有过期。Host task_clock 把原
256poll 锁存放在 IRQ exclusion 中；native ROM 0x136576 又无所见软件超时。不能将
Controller 的 3.6..4ms 括号都算为纯 ROM busywait，也不能先断言二者因果。

唯一责任层仍为 `ws63_service_timing_submit`：调用原 getter，只有当前 reference/
parent/role/age<=15ms/span<=1ms 全通过才取副本。EMPTY/PAIR+BUSY、REFERENCE/AGE+
STALE 才调用一次原 Host task_clock；ADMISSION/CONTEXT/PROJECT 等不掩盖、不重试。
原 strict RX getter 失败关闭，不获得 fallback。无新增读钟 ISR、任务、PCM 队列或
credit。绝不把旧 sample 改写成新 reference；副本失败时 getter 的 out 不变。

accepted/rejected 原有 first4 各加值类型路由/trace，scope 为 parent lifetime；后续
START 仍重置原 prefix，但 route 账本不清。只在既有资源退休后报告。`TX_CLOCK_ROUTE`
区分 COPY/HOST/BLOCKED/未取钟，`TX_CLOCK_COPY` 保存真实 query 与 reference；离线
prefix 对 COPY 用 query-now→observed 描述本次 task 等待，同时保留更早的实际采样
括号，不能把副本年龄叫取钟耗时。HOST 保留原 receipt→Host bracket 单调检查。
同原 offset-only 投影，零漂移并非物理误差上界，不是改 r1 或校准 E2E。

实际 C 测试执行 service_timing/collection/projection，覆盖双向、四类可回退缺样本、
硬错误不回退、原 Host TIMEOUT 分类、10ms 延迟保持旧 group/receipt、NO_CREDIT 不
重试、group 失败不借旧 route、原 source-origin Host、RX fail-closed、重入拒绝。
时钟生产、Controller TX/退休仍为夹具，不是实板或 RF。证据目录
`artifacts/ws63-audio/tx-copy-software-20261120-r1/`；主机结果不替代 SDK/HIL。
下一必要检查后同源码 A/B 四 SDK 冻结、ABBA 两角色，每端两代 nominal3s/40s 观察，
0重试；独立正常安装/map/退休仍须通过，原质量和空 DRAIN 非空覆盖 FAIL 不删。
高格式低时延/AUTO/安全恢复/SLE/RF/第三方/逐补零/校准 E2E/长测/M0～M5 ACTIVE。

首 SDK r1 编译/链接后，新增审计要求精确名 tx_clock_report，被 GCC合法
constprop.14 改名而拒绝冻结；未烧录。审计改为只接受唯一同名或 constprop FUNC，
仍按最终 ELF address/size 切指令，不放宽未知对象或扫描数据段；同一 r1 实际镜像
六检查通过。保留原 r1 与 traceback，新四 SDK 使用 r2，不覆写失败产物。

四 SDK r2 冻结完成（源码7f00be84/审计c9cb265c）：A每个74、B每个75链接检查，
SHA/复现命令在 `artifacts/ws63-audio/tx-copy-sdk-20261120-r2/freeze-summary.json`。
A1/A2 signed 分别4ba038029ff4fa9fb7b06c84ef9243bf0359c610c1435e6b6342a71703ae4cd5 /
5e3d67f95ef8dd9555944b5bb20b6726983266d3fd32988d7f8fc63b2d471041，逐字节同上一A。
B1/B2 signed 为4f1691b794c718542733d8f28dbe0d56dbdb2da552b8c078d82c049f4a6888cd /
24b67e3ac8961ec4af7ead6f7f16a6644965bc6bf3d8658712c8a8b9d598c7d1。
组件SRAM输入A154800/B155816B（+1016固定trace，不含厂商/堆/EM/任务栈）；OPEN2912、
选定RX608/576B、TX submit224、copy helper16B，均不是完整上下文/ROM/IRQ/最坏峰值界。
下一直接执行pcm-tx-controller-first.json固定ABBA，不以软件/SDK通过代替硬件质量。

### TX copy-first ABBA：四轮真实双角色完成，候选不推广

实现7f00be84/审计c9cb265c/SDK冻结c4d091cc。按预先冻结 A T301、B T301、
B T305、A T305 执行四轮，0重试；每端两代源 nominal3s，16个 first-last 实际跨度
2.987346..3.050079s，40s/轮仅观察，不是持续长测。当前最后A T305/G301已正常
RELEASE/CPU恢复；下次preflight必须用 build-tx-copy-a-node1/2-20261120-r2 和
readiness-tx-copy-20261120-r2/round-04.json 的实际烧录回执。

| 全程计数（两轮/arm） | A 原Host TX | B current-copy-first |
|---|---:|---:|
| 公开接受 |2373|2410|
| 源跳过ordinal |47|8|
| 本地TX expired |810|879|
| 其它本地失败 |40|0|
| 原生接受/编程/安全退休/收取（全UNCONFIRMED）|1523|1531|
| native TX→peer RX入队UNKNOWN |13|4|
| 原生错误描述符 |15|4|
| RX时钟拒绝 |53|19|
| Host准入晚 / 派发晚 |90 / 9|42 / 13|
| 正式有效 / 数字消费 |1343 / 1323|1439 / 1417|
| 本地STOP取消已交付尾帧 |20|22|
| 补零 |1037|937|

B的2410次TX时钟选择=2197有效COPY+213原Host回退，全部213为REFERENCE缺样本，
host_failed/blocked均0。回退仅沿旧Host入口，未改变原getter的reference/age/span
限制，RX仍失败关闭。路由和实际clock/receipt的first4成功/失败前缀完整，保持各自
query时刻与较早采样括号；这不是2197次发送成功或对端交付。T两板COPY分别487/497、
Host108/102；G COPY608/605、Host1/2。结果说明普通reference错配并不必然成为TX
失败，但有限实验不证明所有fallback路径的最坏界。

B正式/消费总数增加、补零减少，仍然所有原质量FAIL，不能据此推广。尤其本项主要
TX expiry目标未改善（879对810），角色分项也不一致：T301 A271/B366，T305 A337/
B311；G305 A129/B97、G301 A73/B105。native错误/UNKNOWN非一一对应，也不是本项
直接识别的空口、CRC、MIC或flush。B两轮G端尾部为空，原非空DRAIN覆盖/原lifecycle
仍FAIL；A两轮原lifecycle通过。不得以独立退休成功覆盖原判据。

四轮正常OPEN/PSK字段实际安装读回、首8事件live map及每轮两笔正常phase更新安装/
读回/安全退休后的正式返回有证据；8端native fence均next=settled=normal，late/
skipped/cancelled/fault均0。独立最终13项原生资源0、公开池0/credit2、worker分配/
删除/释放各1、pending/fault0、CPU恢复；没有强制清零或用异常复位替代退休。
32个有界正式回调CRC样本独立一致；所有正式回调内容/重复/ISR错误0。不是RF或第三方
互通；TX资源退休保持UNCONFIRMED，不能当ACK。有限Host峰A3912/B4116B（8KiB），
不是完整峰值证明。未重跑全普通SLE、安全负例或高格式/恢复/长测。

全4783公开接受=1689本地expired+40其它失败+3054原生接受。3054=17UNKNOWN+
13native阻塞+16启动/其它pre-BODY+72RX时钟+132Host准入+22Host派发+2782正式；
2782=2740消费+42STOP取消。1974补零没有逐次全归因，不能据计数闭合结案。
last-stream receipt scope与B拒绝前缀已在route-timing-review.json区分：未assigned的
SELECT拒绝不存在有效cutoff，不能用零cutoff计算巨大超差。B部分PUBLISH拒绝在
observed时仍提前约0.4..0.5ms，随后才错过下交期限；同票IRQ47与高优先级任务证据
保留。这里只是前缀，墙钟含IRQ/抢占，不能外推所有过期，更不直接归因ROM忙等。
下一沿现有receipt→query→observed→native eligible/publish/IRQ链追T路径预算与等待，
不继续盲改clock常数/优先级或扩大credit、PCM池、cache、r1。COPY候选保持默认OFF。

证据/复现：
- artifacts/ws63-audio/tx-copy-hardware-20261120-r2/summary.json、comparison.json、
  route-timing-review.json；同目录review.py/comparison-driver.py/route-timing-review.py。
- python3 artifacts/ws63-audio/tx-copy-hardware-20261120-r2/review.py /tmp/UNUSED-DIR
  新独立输出21文件逐字节一致，删除cache后再次复算21文件仍一致；原control-result
  全JSON完整回放不变。独立脚本从保存的observer-source读取，不依赖后续活动工具版本。
- readiness-tx-copy-20261120-r2：固定matrix-plan/驱动/每轮原判据和8份退休快照。
  control-tx-copy-*：原始UART/原判据；flash-tx-copy-*：真实回执。
- tx-copy-sdk-20261120-r2/：全部构建SHA/审计/栈；r1失败原ELF/traceback保留未烧录。
- tx-copy-cleanup-20261120-r2/：确认无进程引用、保存配置/完整清单后，只删本轮SDK
  src/output/ws63/acore/ws63-liteos-app与/tmp/ws63-tx-copy-20261120-r1/build，合计
  502419432B可重建缓存。根约230GiB可用；未删artifacts/依赖/源码/ROM/Flash/旧FAIL。
- 5651输入SHA索引03982035a10659c0c0c73bc1095570cc38911ce3c1ba34943ce4996f32e04807；
  上轮4756输入全部重新逐文件校验无变化。seal/provenance记录精确路径/命令/身份。

本次未验证E310音频RF（仍23121309）、唯一空口头生成者/第三方互通/校准E2E、
安全恢复/完整SLE、高格式低时延、AUTO和M0～M5长测；goal继续ACTIVE，不关闭。

### 2026-11-20 有界容量至发布事务候选，默认OFF、尚未硬件验证

承接a175f81a，不推广TX-copy或既有input-single-lock。现有实板T前缀证明：例如
B/T301 ticket300在selected6431834us之后，input_enter1957→input_exit2861，
包含已知IRQ47区间1991..2630；ticket302 selected6451878→input_enter2850，
最大IRQ1981..2622在中间。这不是整个1ms的CPU成本证明，也不能全部归因BODY编码。
旧input-single-lock仅合并输入冻结与最终native锁，容量检查/lease之间的交接仍在。

隔离 `--pcm-publish-atomic`：仅当前exact320B单PDU/PSK4M/prepared/strict RX基线，
排除copy-first/internal-handoff/input-single-lock/continuation；默认OFF。BODY编码及
几何、全部取钟/投影留在临界区外；只有原容量检查→原metadata lease→原native
输入冻结/最终live/security/profile/counter/resource/三个时间检查→原publish/abort，
使用一次外层IRQ保存/恢复，内部锁仍原样嵌套。不删除重复有效性检查、不缓存陈旧
资源、不改PCM/窗口/PHY/credit/r1/2ms/cache，不新增sender/payload池。

IRQ恢复以后才更新现有service_tx所有者内的标量诊断；不持有native引用。记录全
parent lifetime calls/超400us/invalid及最大括号的parent/stream/ticket/result。括号
从外层lock后TCXO到restore前TCXO，不含两端调用和lock/restore尾开销，不能当完整
IRQ延迟。400us是有限实板工程门禁，非已证明最坏界；超限或native late/fault即停止
剩余矩阵并保留原结果，不能为了通过改门槛。原native接受结果不被诊断改写；接受
后IRQ到来只能正常取消/退休，不能伪称零接受或强清资源。

静态边界：容量扫描和metadata lease最多2槽，复制固定3+320B，原native使用已预留
资源，不进行alloc/Controller程序/时钟请求/等待事件/应用回调。但既有安全状态检查
仍包含原厂认证/加密状态的列表查询，尚无全部ROM/列表/异常路径的硬最坏界；本项
不能宣称所有安全或多连接情况下的IRQ实时性。后续必须测真实括号与parent/child事件，
不能只凭源码“固定长度”授予AUTO/支持能力。

实际C新增两复制方式下14项边界，覆盖待处理动作在外层restore后才发生、标准BODY/
原地址、metadata/credit/取消再START/安全退休、copy失败和期前/期后检查、外来owner/
ISR/FIFO/未实现几何拒绝、600us观测超限保持真实接受结果。加原实际C回归共200项
Clang ASan/UBSan通过；1587工具及旧TX-copy四轮完整JSON逐字段一致。原main复用宏
冲突的首编译失败保留，修复仅测试夹具入口命名；模型时钟/分配器/安全查询/原厂
执行及退休是夹具，不是硬件时限或RF证明。证据publish-atomic-software-20261120-r1。
下一同源码A/B四SDK→固定ABBA两角色，每端2×nominal3s/40s观察/0重试；不继续追加
无依据软件矩阵。原FAIL/高格式低时延/AUTO/安全恢复/SLE/长测/M0～M5继续ACTIVE。

首SDK r1编译/链接完成但新增审计只查osal_irq_lock函数名，漏认实际
__wrap_osal_irq_lock/restore跳板，冻结失败未烧录。已按真实ELF的唯一FUNC与固定
NOTYPE stub分别检查：14cea8/14ceb8跳到真实OSAL；ArchIntLock保存mstatus并清MIE，
ArchIntRestore恢复原mstatus。只接受完整12B/6B架构stub及4B跳板，不把无大小label
泛化成任意函数范围。两个gle_sm状态查询经gle_dm_secu_link_find_by_handle直接
遍历列表、没有自行unlock/事件等待；列表深度/损坏异常仍不是已证明WCET。
同r1实际ELF16检查通过，改restore为csrs、lock为csrs、外层callee错误三反例均拒绝。

增加只读硬件MIE诊断：保存的入口key须原本enabled，lock后及restore前MIE须为0，
否则既有invalid门禁失败；不改业务结果、IRQ或时间策略。主机仅建模嵌套depth，
硬件CSR和实际嵌套恢复另由ELF及实板检查。200C/1587工具重跑通过，旧r1仍保存，
新四SDK使用r2，不覆写失败构建。本修正没有把有限门禁说成硬时延界。

9791abcd/32b96d8f四SDK r2全部冻结：A每个74、B每个75检查；B实际submit_periodic
有两次只读mstatus，固定IRQ stub与安全查询16检查通过。A signed逐字节同旧基线：
4ba038029ff4fa9fb7b06c84ef9243bf0359c610c1435e6b6342a71703ae4cd5 /
5e3d67f95ef8dd9555944b5bb20b6726983266d3fd32988d7f8fc63b2d471041。
B1/B2 signed：c0a1bf29e024c88a11a43fe552c8945243a9f64b1526758e20956136909d422f /
cef4824922a0684735606b3743f2e2c845e33bfdaa81360e95de1043fcfb17f2。
component SRAM输入A154800/B154864B（+64B含布局变化），OPEN2912、RX608/576、
submit_periodic192、timing_submit224B均为选定静态分账/帧，不是全栈/内存/IRQ界。
冻结文件/命令在publish-atomic-sdk-20261120-r2/freeze-summary.json；下一按
pcm-publish-atomic.json固定ABBA真实硬件，不追加模型。当前仍tx-copy A T305/G301
正常静止，必须用该旧ELF/round04回执预检。

### Publication IRQ事务固定ABBA实板：有限门禁通过，整体变差，不推广

实现9791abcd、MIE/ABI审计32b96d8f、冻结7910bec1；A T301/B T301/B T305/A T305
四轮全部执行，0重试。16段源first-last实际2.986213..3.040195s，每端2×nominal3s，
40s/轮仅观察。最后A T305/G301已正常RELEASE/资源静止/CPU恢复；以后preflight用
build-publish-atomic-a-node1/2-20261120-r2及readiness-publish-atomic-20261120-r2/
round-04.json的实际ELF/烧录回执，不能只看当前Git猜装机版本。

| 两轮/arm的原始全程计数 | A原IRQ交接 | B publication事务 |
|---|---:|---:|
| 公开接受 |2377|2386|
| 源跳过ordinal |39|29|
| 本地TX expired / 其它失败 |819 / 57|888 / 55|
| 原生接受=编程=安全退休=收取，均UNCONFIRMED |1501|1443|
| native TX→peer RX入队UNKNOWN |15|1|
| 原生错误描述符 |23|3|
| RX投影拒绝 |78|61|
| Host准入迟到 / 派发迟到 |45 / 6|36 / 10|
| 正式有效 / 数字消费 |1344 / 1325|1319 / 1299|
| STOP取消已正式交付尾帧 |19|20|
| 补零 |1028|1062|

B真正执行1685次事务：T301255/G305589、T305255/G301586。最大括号分别367/341、
370/337us，均over_gate=invalid=0。两次硬件MIE采样与保存key检查未报异常，最大
记录具parent/stream/ticket/result。这里只证明有限四端样本的400us**内部括号**门禁，
不含lock/restore/TCXO端点尾开销，不能声称完整IRQ延迟<=370/400us或ROM/异常/
多连接硬上界。外层事务没有生成空口ACK，所有2944次资源退休仍UNCONFIRMED。

四份原quality均FAIL；第2轮原lifecycle通过，第1/3/4轮G空DRAIN未满足原非空覆盖，
原FAIL不改。8端native fence全部next=settled=normal，late/skipped/cancelled/fault0；
正常OPEN、PSK实际安装/读回、首8事件live map及每轮两笔正常phase更新安装/readback/
退休后的正式返回有证据。8份独立终态13项原生资源0、公开池0/credit2，worker分配/
删除/释放各1、pending/fault0、CPU恢复，没有强制清零/故障重置来继续矩阵。
32个有界正式回调CRC独立一致，正式内容/重复/ISR回调错误0；仍非RF/第三方互通。
有限Host checkpoint峰A3972/B4084B，8KiB，非完整栈上界。未重跑全安全负例、普通
SLE、高格式/恢复/长测；正常PCM控制交互不等于完整SLE回归。

**收口决定：B不推广/default OFF，不继续拓宽IRQ，也不直接与copy-first叠加。**
T两板全程expiry A316/313→B406/394，G A74/116→B42/46；不是总路径修复。
第二段流的独立同作用域分账（不能当全程）：
- T：A取钟44/SELECT169/PUBLISH144，B35/273/122；T发布阶段拒绝少22，但SELECT多104。
- T receipt entry_late99→158、clock_late70→115；G SELECT20→7、PUBLISH40→22。
- T第二段原生接受227→155，G546→578。各attempt/accepted/rejected原方程保持。
这些有限数据说明改善一个锁交接不足以闭合源/Host响应预算，不能把全部总过期仍
归因于原多锁，也不能把IRQ/任务墙钟都算CPU。last-stream-stage-split.json及同目录
stage-split-review.py保留原scope；不是每次补零/无线缺失的逐帧根因证明。

全4763公开接受=1707本地expired+112其它失败+2944原生接受。
2944=16UNKNOWN+17native阻塞+12启动/其它pre-BODY+139RX clock+81Host准入+
16Host派发+2663正式；2663=2624消费+39STOP取消。2090补零尚未逐次全部归因。
原生错误与UNKNOWN没有逐一对应，不能命名CRC/MIC/flush或无线丢包。

下一回到完整SDU进入前的源/Host响应和标准时间预算，核对既有setup=1000us的来源、
实际native producer/program边界与source预算，以同一结果接回业务planner和正常
参数流程；有证据前不降低setup、不挪r1、不扩大cache/credit或放宽2ms。不再追加
同一IRQ微优化矩阵。高格式低时延/AUTO、正常全参数更新、RF唯一封装/第三方、
校准E2E、逐补零、安全恢复/普通SLE和M0～M5长测继续ACTIVE。

证据及复现：
- artifacts/ws63-audio/publish-atomic-hardware-20261120-r2/summary.json、comparison.json、
  last-stream-stage-split.json；同目录review.py、comparison-driver.py、stage-split-review.py。
- python3 artifacts/ws63-audio/publish-atomic-hardware-20261120-r2/review.py /tmp/NEW-EMPTY-DIR
  21输出与独立目录逐字节相同，删除缓存后第二次21输出仍逐字节相同；4份原完整
  control-result JSON与原冻结observer全结构一致。未覆写任何原FAIL。
- readiness-publish-atomic-20261120-r2保存matrix-plan/源码工具冻结/驱动/8端资源快照；
  control-publish-atomic-*保存原始UART/原判据，flash-publish-atomic-*保存实际回执。
- publish-atomic-sdk-20261120-r1/r2及build/stack目录保留原失败SDK、原ELF/map/sign、
  所有审计、栈/内存分账与构建命令/固件SHA；软件200 sanitizer/1587工具单列主机结果。
- publish-atomic-cleanup-20261120-r2：确认无进程引用、保存配置/完整清单后，只删本轮
  src/output/ws63/acore/ws63-liteos-app及/tmp/ws63-publish-atomic-20261120-r1/build，
  522881215B可重建缓存。未删固件/日志/ROM/Flash/依赖/旧FAIL，根约230GiB可用。
- 5683输入索引SHA5c186c13d32b1eb6e833b7e01c9ea573e0dd01280424b4d559d71c31f54572fa，
  上轮5651输入全部逐文件重核无变化。seal/provenance记录命令、实际身份和未知项。

E310 RX2仍23121309，未更改物理接线，本轮没有音频RF证据或校准端到端时延。
以上是已结束的有限候选实验，不是PCM完整工程或支持能力验收完成，goal不关闭。

## 2026-11-21：纠正 CANCEL 回归的 RX 计数边界，保留原 FAIL

承接ff24b07c及其真实e7959814/628ab5ad固件，不重跑两轮硬件。之前的97是
native TX accepted到对端成功周期投影的差额，不是到RX FIFO offered的差额。
复用同轮已选启动窗口、原input SHA与原control-result SHA，四个方向分别核账：

| 原轮/接收端 | 对端native TX | RX offered | RX mapped | TX→offered UNKNOWN | 本地rx_paused拒收 | BODY前未分类 | RX时钟拒收 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1/T301 | 513 | 508 | 457 | 5 | 4 | 3 | 44 |
| 1/G305 | 184 | 184 | 184 | 0 | 0 | 0 | 0 |
| 2/T305 | 462 | 461 | 422 | 1 | 4 | 3 | 32 |
| 2/G301 | 282 | 281 | 281 | 1 | 0 | 0 | 0 |
| 合计 | 1441 | 1434 | 1344 | 7 | 8 | 6 | 76 |

因此旧97的**计数分解**为7+8+6+76。native RX offered在receive_descriptor入口
记录，8次blocked来自该函数rx_paused分支并实际释放RXPD；不能算空口丢失。
6是copy delivered减BODY push attempts，缺逐条退出路径证据，保留UNCLASSIFIED，
不一概命名prestart。76与独立RX_CLOCK_SCOPE的task_failed及RX_PROVIDER_SCOPE
PAIR44/32分别一致；所保留的8条PAIR输入仍为>1000us采样括号，另68条详情溢出。
这些是同作用域计数关系，不是同包逐帧证明；7也仍是边界UNKNOWN，不命名无线丢包。
12个原生错误描述符和1030次补零没有据此取得一一对应关系。

完整分账仍为公开2392=本地下交expired891+failed60+上述97+Host准入晚44+
派发晚8+正式1292；正式1292=实际数字消费1275+STOP尾帧取消17。无新增成功帧，
没有减少补零、修复PAIR、变更源时长或将TX UNCONFIRMED改成空口成功。两轮每端
两段名义3s，已记录首末生成跨度2.987856～3.049959s，40s仍仅观察窗口。

实现位于tools/ws63_audio/rx_custody_evidence.py的periodic_pipeline及同文件CLI，
复用已有标准wire解码、custody、RX clock和periodic原因读器，不另建数据面或采样框架。
只接受已退休单binding、同轮唯一wire/相反角色、周期320/10ms、BODY323/MIC4、
每组单SDU/单PDU档；不外推到多分片或多连接。对端本地generation/epoch不需与
本端数值相同；各自必须匹配其真实owner，不比较native ISO epoch与RX admission epoch。
缺失、歧义、未退休、负差额或OTHER与时钟账不对应则观察失败。退出0只表示此账
一致，per_frame_attribution/RF_proven/full_acceptance始终false，旧验收器及原结果不改。

验证：13项相关工具夹具通过，全1664项Python工具测试通过；没有新C改动、SDK
构建或硬件轮次。这是读已完成实板证据的工具验证，不是新增硬件验收。
证据artifacts/ws63-audio/rx-pipeline-boundary-20261121-r2，summary.json、四方向
JSON、tools.log及独立observer-source；冻结源码实际执行重放四JSON逐字节一致。
28输入verification-index.json SHA
3b88453e49d8aad2b7e489ed1e0aeda8cdb6e9e88bef17635e3859baf1e06420。
早期r1及原两完整FAIL、补零/停止/内容记录均保留。复现例如：

```
python3 tools/ws63_audio/rx_custody_evidence.py \
 artifacts/ws63-audio/cancel-trace-hardware-20261121-r1/01-23121301.selected.uart.bin \
 artifacts/ws63-audio/cancel-trace-hardware-20261121-r1/01-23121305.selected.uart.bin \
 --parent 1 --peer-parent 1
python3 -m unittest discover -s tools/ws63_audio -p test_rx_custody_evidence.py -v
```

本步没有修改封装、F/D/P0、align4、EM保护、缓存、r1/2ms、credit或无线参数。
下一步仍是具体的RX时钟拒收与Host实际等待修复、正常协议/生命周期，以及已有
coupler正常IOB/RF计划；不把更细计数或新软件测试当作完整封装与互通结果。
