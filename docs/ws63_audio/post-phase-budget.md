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
