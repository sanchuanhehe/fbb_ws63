2026-11-19 923d6fda实际完整BODY先就绪ABBA四轮实板完成，goal ACTIVE
固定A301/B301/B305/A305，每端两代名义3s，实际首末2.989683..3.030290s，40s仅观察。
A2138正式=消费/246补零；B2168/223；全部4306/469，内容/重复/ISR应用错误0，64有界CRC。
B新分支2377投影/111晚绑/60实际完成迟拒/60撤销，非111帧挽回证明；A/B准入边界不同。
B149派发晚/A66及native B14/A3独立保留，有限ABBA不证明质量改善，四原FAIL及完整周期
双代关联缺口不改。72尾帧DRAIN/8端map/正常STOP保留再START及RELEASE、8份13字段0。
4812 native装载=安全退休=Host取回/credit2；公开4814差2在A，未逐ticket闭合，UNCONFIRMED。
Host记录峰4084/8192非上界；原所有缓存/r1/2ms/无线/credit/BODY/align4保持。最终A G305/
T301静止。下一核查晚重复/冲突分支target门控，再核查ready→poll的批量等待；当前隔离
候选不当默认支持，RF/E2E/完整周期/恢复/高目标/AUTO/SLE/长测/M0～M5未完。详见
 delivery-time-contract.md及ready-projection-hardware-20261119-r1的原始证据和复现。

# 2026-11-19 7c74e9d1：同成功TX前缀IRQ／任务驻留，固定四轮实板完成

Goal ACTIVE。本轮接续上一节07aa025d结果，已按冻结G301/G305/G305/G301执行4/4，
每板正常同通道两代名义3s。16段实际首末生成跨度2.989288..3.030396s，40s仅观察窗口。
第三轮复用第二轮同角色镜像及烧录回执；共6次应用烧录，无失败补跑或延长试到通过。
这是取证构建，不是性能A/B；不因正式数较前一批增加就宣称优化有效。

| 轮次 | G/T | 正式回调＝数字消费 G/T | 补零 G/T | 原结果 |
|---|---|---|---|---|
| 1 | 301/305 | 511 / 597 | 83 / 3 | FAIL |
| 2 | 305/301 | 467 / 595 | 126 / 5 | FAIL |
| 3 | 305/301 | 500 / 591 | 91 / 9 | FAIL |
| 4 | 301/305 | 470 / 594 | 129 / 6 | FAIL |

4821生成、4812公开接受、9公开拒绝；4325正式=4325消费，有效业务1384000B，452补零。
305 Host准入迟拒、126 Host派发晚、21原生错误独立报告，非452次补零的一一归因。
内容错误/重复/ISR应用回调未观察到；64有界正式callback CRC独立匹配，不是全流原始PCM
抓取。8端正式数据/内容、双代生命周期与live map观察完整，但原完整periodic_chain仍FAIL：
其owned_rx_projection/r1目标与callback关联、selected_RX_chain_metadata及单代控制/流wire
等检查尚未覆盖当前retained双代样本，quality_without_rejection也为false。不能把正式部分
观察完整升格为全链通过；原控制结果和逐项false完整保留，不修改观察器放行。

## 同板、同ticket的直接等待证据

实际内核输入los_hwi.c.obj的两个弱耗时钩子为空；诊断构建替换该入口，同时仅在空槽借用
task-switch hook。实际ELF确认原IRQ处理者仍在enter/exit之间，两个分支参数未改变，真实
TCXO及task hook槽/注册/调用链接一致（13项静态检查）。每端最后代前4个成功提交，共32条
均与原accepted/native/copy前缀精确关联；其他代、其他帧、未接受路径无相同覆盖。
钩子不输出、不分配、不调用应用；有界depth4/错误/溢出；原固定资源、媒体队列不增大。
观测本身有开销且未建立其严格上界，不能据此做性能改善或最坏延迟保证。

32条中24条有IRQ，23条最大外层IRQ为47，1条为46，8条未发生IRQ。IRQ总驻留0..842us，
最大单次777us；任务非Host驻留0..703us，最大单个任务区间283us。两个类别可能重叠，不能
相加为阻塞CPU时间，扣IRQ后的残差也不是纯CPU。实际未观察到嵌套/深度溢出/所有权错误。

实际ELF+芯片头文件将47绑定到BT_BB_GLE_IRQN、dts_osal_gle_isr(0x14d400)，46对应
BT_BB_BLE_IRQN/dts_osal_ble_isr(0x14d3f0)。init实际请求的IRQ/入口与记录相符；wrapper
后还有间接Controller回调，本轮未证明其具体函数。IRQ47最大区间确实覆盖：选窗中725us、
选窗后到native入口310us、native返回到publisher返回777us；不能把这些括号全部归为EM复制。
例如第2轮G305 ticket304：窗口1825us、IRQ总842us、最大IRQ47为777us且完全位于
publisher返回括号，另有274us非Host驻留；二者不可无条件相加。实际copy39..46us，
受保护live/security准入94..147us，仍保留必要检查，未改中断优先级或删安全复核。

最大驻留任务为6的23条、16的1条、无其他任务的8条。UART安全退休统计说明任务6在本轮
执行过Controller安全操作，不证明采样区间具体在做什么。第3轮T301 ticket304的703us是
多段非Host驻留总量，其最大单段任务16为244us；不能直接命名为加密计算。

在第4轮正常RELEASE后额外执行两次retired-only有界halt/read/resume：原13资源均0，
组件保留的worker.tid两端均11，serial/allocated/deleted/freed各1，pending/faults为0。
它证明该次boot所属worker的保存身份与退休账目，未读当前TaskCB/名字/栈/密钥；不能用
第4轮的ID倒填第3轮task16。该关联仍UNKNOWN，不因此继续无限增设软件前置。
正式工具新增显式--crypto-worker，仅允许精确IRQ-cost revision1的retained BODY资源模式，
附加8个固定组件标量；非零ID/serial不算资源，原13quiet门槛不变，不调用固件/复位/烧录。

## 生命周期、封装与资源边界

320B/10ms、周期BODY3/native323/MIC4/TXPD327、P₀=B+2/F=B+4/D=F+3、align4、EM重叠/
容量/原节点地址恢复、r1/2ms/60ms、credit2、无线和源优先级均未改；此前F=B的8轮单变量
已执行不重复。正式native RX→BODY标准头/身份/完整重组→周期交付→任务正式callback→
数字sink路径继续在两板执行；当前互传不能证明Controller线上唯一头生成者或第三方兼容。
72已交付尾帧按绝对轴全部排空，取消/过期0，STOP保留通道、START复用、最终RELEASE正常。
4809 native接受=装载=真实安全退休=Host取回，credit恢复2。4812公开与4809 native差3尚未
逐ticket闭合；TX已安全退休仍UNCONFIRMED，既不是空口成功也不是对端应用交付证明。
八端首8/current live map、父timeline/reservation/readback通过，八份原13标量快照0/CPU恢复；
只涵盖选定资源，非所有安全future producer引用证明。Host记录峰4484/8192，overflow0，
不是全部安全/异常/IRQ路径栈上界。最终G301/T305正常退休，无活动构建/设备实验。

## 复现、软件结果与后续

源码/冻结7c74e9d104dea63382375f1ac36f5b1abd481c9d；11相关实际C模型（普通主机默认
Clang ASan/UBSan/LSan）、1465工具、两SDK和13项实际ABI审计是此前软件结果。新增退休
reader的19相关/1467全工具通过，不重新构建或改变四轮镜像。SRAM输入131816B，增加的
840B是观察元数据，OPEN2912B/入口和2944B为选定静态量，均非完整内存或栈预算。
两签名SHA：node1 7fe5d408ec872cd89767dc35a67bf3da427a77c7b79d005645a5a21c54405247；
node2 da6d1a01864b011cfed13439956dbe7a1eba6ddfcead1ba9af18abadbcf579cc。
精确模型/SDK命令、源码tar、原初LSan环境与两批夹具失败均在tx-irq-cost-software-20261119-r1；
夹具仅纠正synthetic IRQ期望和TX-only范围，不改播放策略或实际门槛。

正式配置configs/pcm-tx-irq-cost.json；每轮命令/安全前后条件在readiness-tx-irq-cost，原UART/
冻结观察器/四原FAIL在control-tx-irq-cost-0*；flash和snapshot对应目录保存全部操作回执。
独立重放/逐条括号/IRQ和任务区间/字段身份/哈希索引/结果commit回执：
artifacts/ws63-audio/tx-irq-cost-hardware-20261119-r1/{summary,residence-review,irq-identity}.json。

```sh
python3 artifacts/ws63-audio/tx-irq-cost-hardware-20261119-r1/seal.py
```

该命令只读冻结observer和原始数据并生成离线分析，必须逐结构重现四原FAIL；不操作设备。
下一实际整改优先处理标准完整SDU就绪→周期准入/任务派发这个已具体定位的边界，区分真实
无线缺失与Host晚处理；不得把ISR时间当完整SDU证明或回填时间，只能在已完成标准验证的
真实边界建立就绪证据。先核对已有实现，再做最小策略/接口修复及同条件角色交换实板，
不再把增加另一批组合测试或盲降Controller优先级当作默认下一步。
RF仍接309未动；完整周期链/物理r1误差界/校准E2E/逐次补零/安全新父恢复/高格式低时延/
0x25/26实际更新和AUTO/普通SLE/第三方/1h/24h/1000启停等独立要求及M0～M5仍未完成。

---

# 2026-11-19 07aa025d成功TX前缀：固定4轮实板已完成

Goal ACTIVE。按冻结G301/G305/G305/G301执行4/4，每板正常同通道两代名义3s；
16段实际首末生成跨度2.988735..3.040470s，40s仅为每轮观察窗口。第3轮按预案复用
第2轮相同角色/镜像与烧录回执，只做新捕获；共6次应用烧录，不补跑/删失败。
未修改320B/10ms、BODY3/native323/MIC4/TXPD327、P₀=B+2/F=B+4/D=F+3、align4/EM保护、
r1/2ms/60ms、credit2、无线或源优先级；只有现有成功前缀的观察记录扩展。

| 轮次 | G/T | 正式回调＝实际数字消费 G/T | 补零 G/T | 原总结果 |
|---|---|---|---|---|
| 1 | 301/305 | 478 / 594 | 117 / 6 | FAIL |
| 2 | 305/301 | 493 / 592 | 100 / 8 | FAIL |
| 3 | 305/301 | 460 / 590 | 132 / 10 | FAIL |
| 4 | 301/305 | 482 / 559 | 113 / 41 | FAIL |

4823生成、4808公开接受、15公开拒绝，4248正式=4248消费，有效业务1359360B；
527补零、214 Host准入晚、263派发晚、48原生错误分别记账。内容错误/重复交付/ISR
应用回调未观察到；64有界正式回调CRC独立匹配，不是全流原始PCM捕获。未将计数
闭合写成逐次补零/空口丢失归因，不把UNKNOWN命名为MIC/CRC/flush。
本批不是A/B性能对照；不能因4248较前一批4066多就宣称调度或传输改善。全体原FAIL
及retained两代完整periodic_chain缺口保持，未放宽原质量、期限或M0～M5门槛。

## 新的直接实板证据：等待发生在哪个括号

八端各保存最后一代的前4条成功提交，共32条；每条均核对parent/source generation、
ticket、native serial、实际copy/publication时刻和原TX_ACCEPT一致。不是仅把日志中
相邻条目拼在一起，不跨端相减时钟，也没有将本地ticket当作线上标准SDU编号。
这是固定前缀，不代表第一代/全流、CPU最坏耗时、物理时钟误差或空口成功。

| 同板墙钟括号 | 32条中的观测范围 μs |
|---|---:|
| 完整SDU receipt结束→task clock入口 | 85～530 |
| task clock before→after | 7～22 |
| clock.after→外层observed | 8～747 |
| observed→选窗结束 | 83～852 |
| 选窗结束→native入口 | 116～883 |
| native入口→IRQ锁后记录点 | 1～10 |
| 锁后→符合复制条件 | 113～156 |
| 实际复制括号 | 40～45 |
| 复制结束→检查及发布后 | 35～59 |
| 发布后→native结束记录点 | 5～7 |
| native结束记录点→上层publisher返回后 | 9～1119 |

native结束时间是在恢复IRQ之前采样；最后一个括号包含实际恢复IRQ、同步返回、
SDU元数据publish及成功样本复制，可能包含中断/抢占，不能标成纯CPU或某个指定IRQ。
复制后括号也含必要的live/security复核，不能只叫单条发布指令时间。
G的16条中，publisher返回括号4条超过500us，最大1119us；T的16条中，选窗后至
native入口7条超过500us，最大883us。另有G clock返回747us、T选窗852us。
锁存/复制没有覆盖这些等待；不能再把整个1～2ms统称为锁存或EM复制耗时。
必要的容量、时间、父连接和安全检查均保留。尚未证明长等待由哪个IRQ、任务切换
或ROM例程造成；下一定位已明确落在这些具体的IRQ外括号，接续现有Host/内核追踪，
不盲删检查、扩大队列或用更大缓存/本地r1门槛掩盖它，也不重复上一轮BCH计算对照。

## 生命周期与资源结果

4轮正常STOP保留通道、再次START复用同native/crypto身份、最终RELEASE均有真实
异步证据。66已正式交付尾帧全部按原绝对播放轴消费，尾帧取消/过期0。
4804 native接受=4803装载/真实退休+1装载前过期，4804完成均被Host取回；
过期发生在首轮G301，单独报告，不把它记成空口失败或该轮全部补零的原因。
4808公开接受与4804 native差4未按ticket完整解释，保留UNKNOWN。4803已装载后的TX安全退休仍
为UNCONFIRMED，不能据对端部分交付统一改为成功；原生credit2及公开池恢复。
八端首8/current live map、父map timeline/reservation及实际读回检查通过。
八份正常退休后13固定资源标量均0、CPU恢复；只证明选定资源，不证明所有安全future
producer引用完整闭合。Host观测峰3924/8192、overflow0，非全加密/异常/IRQ路径栈界。
最终仍是本候选G301/T305，已正常RELEASE；进程核查无活动构建/设备实验。

## 复现及交付边界

实现/冻结提交07aa025d817e94c9c6bb3b02188919041f7a888a，10项相关Clang ASan/UBSan、
1460工具及两SDK是此前软件结果，与上述实板分开。两签名镜像SHA/ELF/map/源码和
精确模型/构建命令见tx-accept-prefix-software-20261119-r1/candidate-freeze.json，
正式配置configs/pcm-tx-accept-prefix.json。原始UART/冻结观察器/原FAIL在四个
control-tx-accept-prefix-0*-p-g*-20261119-r1；烧录、retired-only快照及每轮命令在
flash/snapshot/readiness-tx-accept-prefix对应目录。独立分析、每条括号、角色分布、
索引和结果commit回执在tx-accept-prefix-hardware-20261119-r1。

```sh
python3 artifacts/ws63-audio/tx-accept-prefix-hardware-20261119-r1/seal.py
```

只读重放各轮冻结observer，结构化结果必须与四份原FAIL完全相同，检查32条native
前缀/实际copy记录、源码/固件/输入SHA；不操作设备。首次封存脚本误将继承的crypto
审计文件名一并替换，原脚本/log保存为seal-input-name-error；仅纠正离线文件路径，
不改正式观察器或原结论。source-07aa025d.tar保存可复现源码/工具/docs。

RF仍接309未动，两WS63互传不能证明线上唯一头生成者、无重复头或第三方兼容。
此前F=B单变量8轮已执行，此处保留F=B+4对照不重复。没有自动安全重连/新父恢复、
物理r1误差界、校准E2E/LA测量、逐次补零归因、0x25/26实际更新/AUTO、既定高格式
低时延、普通SLE/第三方/1h/24h/1000启停验收；上述与M0～M5继续未完成。

---

# 2026-11-19 48871a63：单次同步字计算固定ABBA实板已完成

Goal ACTIVE，M0～M5、既定高格式低时延/AUTO要求仍未完成。承接下节两SDK冻结，
未追加软件前置：A301/B301/B305/A305四轮全部执行，无失败补跑或延长试到通过。
A为原6b64ebd8，B为48871a63；仅合并同一公开ID的纯同步字编码/校验计算，cache仍OFF，
保留实时parent/child、鉴权/加密、owner/epoch、env/SED及全部正常检查。没有改变锁范围、
标准BODY/PCM、F/D地址、r1/2ms、60ms缓存、credit2、无线参数或源优先级。

## 实际硬件结果（不是主机模型或RF验收）

| 固定轮次 | G/T映射 | 正式回调＝数字消费 G/T | 补零 G/T | 原总结果 |
|---|---|---|---|---|
| 1 A旧版 | 301/305 | 468 / 578 | 126 / 22 | FAIL |
| 2 B单次编码 | 301/305 | 464 / 575 | 127 / 25 | FAIL |
| 3 B单次编码 | 305/301 | 458 / 538 | 138 / 60 | FAIL |
| 4 A旧版 | 305/301 | 454 / 531 | 142 / 69 | FAIL |

每端每轮经正常协商/真实安装与读回、标准BODY拆头/身份/完整重组、周期交付、正式任务
回调和数字sink，两代源名义各3s。16段实际首末生成跨度2.989676..3.040124s，40s仅为
每轮观察窗口。源停止与对端跟随边界不同，不把累计值除以观察窗作为持续吞吐/稳态丢包率。
累计4822生成、4812公开接受、10公开拒绝；4066正式=4066实际消费（有效业务1301120B），
709补零。内容错误/重复交付/ISR应用回调未观察到，64有界正式callback CRC样本独立匹配，
不等于逐帧原始PCM抓取。原retained两代的完整periodic_chain仍未闭合，四份原FAIL保留。

A合计2031正式/消费、359补零；B2035正式/消费、350补零。两臂源/公开接受数、原生错误
和时序均有差异，这个有限ABBA不证明因果改善或交付率达标。A/B的Host准入迟拒156/94、
派发晚198/236、原生错误8/20，分别报告；不把后两者变化改称空口/MIC/CRC结论。
合计250准入晚、434派发晚、28原生错误不是709次补零的逐次归因，UNKNOWN仍保留。

正常STOP排空、保留通道再次START、最终RELEASE均有真实两代异步证据；67已正式交付
尾帧全部按原播放轴消费，尾帧取消/过期0。4810 native提交=装载=安全退休=Host取回，
原生两credit恢复；4812公开接受与4810 native差2仍未按ticket闭合，不抹平差额。
公开TX结果仍为UNCONFIRMED，不能用资源退休/对端部分接收改写成空口成功。
八端首8/current live map、完整reservation与transition读回检查通过，联合history覆盖
revision1..6或1..7；实际选图witness分别5/6个，不能假定所有轮次必有6个切换。
八份正常退休后13固定标量全0、CPU恢复；只涵盖所观察资源，不是全Controller/安全
future producer引用证明。Host本轮记录峰4052/8192、overflow0，非全路径/IRQ最坏栈界。

## 剩余等待与归因边界

实际ELF的七项调用检查和原始A函数确认重复纯计算已消除；硬件未证明CPU/WCET收益。
第二代SOURCE_JOB_SCOPE的G过3ms预算：A301 298/300、B301 299/300、B305 290/300、
A305 300/300；对应max_job7520/7410/7318/7298us。仍有明确Host预算问题，不能因为
B的T预算超限较少就认定G的主要等待已修好。墙钟包含IRQ/抢占/等待，不是纯CPU耗时。

B305同一第二代、ticket301的既有计时：flush_enter6579921、backend6580021、
TX阶段结束6581893，native copy_begin6581719、native接受6581763、after6581818，
其后RX阶段结束6582348。它只将这一次TX括号分成接受前/接受附近/返回三段；没有
足够阶段信息进一步认定1.7ms属于某个具体函数。不得从有界前4条推广为所有帧根因。
接续优先查该实际source flush/backend.transmit括号的必要运行检查和Host等待，复用
已有计时/所有者链，不先改r1/缓存/credit，也不重新试已完成的缓存/检查点变体。

## 源码、固件与独立复现

- 实现48871a6352e8ab0f82ce37119679b064338cd087；冻结49c8a5cf4f3afe8613718590be0521364e11de23。
- B node1签名SHA256：54d417db8bae54dabef8a58ca56a6ffab7465bcd8256a0b742350d83412ff3fb；
  node2：67b66e14f99715f8a89954bf4ce4e7d99960cf7c764e7f498627c8b16525cdb0。
- A/B完整ELF/manifest/签名哈希及精确命令：configs/pcm-body-identity-encoding.json、
  artifacts/ws63-audio/readiness-identity-encoding-20261119-r1/{matrix-plan,round-01..04}.json。
- 模型5/5、工具1457/1457、两SDK及静态SRAM130496B/OPEN2912B为此前软件结果，
  详identity-encoding-software-20261119-r1/candidate-freeze.json，不写成实板质量通过。
- 四份control-identity-encoding-*保存全UART/reset边界/冻结观察器/原FAIL，配套flash和
  snapshot保存设备/镜像/正常退休资源身份；分析identity-encoding-hardware-20261119-r1。

```sh
python3 artifacts/ws63-audio/identity-encoding-hardware-20261119-r1/seal.py
```

只读捕获、独立重放各轮冻结observer并逐字典匹配原FAIL、验证A/B固件与当前生产源码
冻结SHA，再封存input-sha256.json；不烧录/复位/暂停设备。source-48871a63.tar提供
组件/工具/docs源码，SDK命令/模型输入/实际FUNC审计另保留。结果提交号及索引SHA见
commit-receipt.json。封存脚本最初误假定每轮6个witness，随后误读不存在的audit pass字段，
两次原脚本/log已保留；只修正离线输入契约，不改正式观察器、原日志、失败或实验轮数。

最终安装A G305/T301，已正常RELEASE/资源静止，进程核查无活动构建/硬件实验。
F=B+4/D=F+3、P₀=B+2、BODY3/native323/MIC4/TXPD327保留；此前F=B已完成固定8轮
隔离实板（见tx-alignment-evidence.txt、280953fb），本轮没有重复或叠加布局研究。
唯一线上封装/链接态身份/条件type-index责任和第三方兼容仍未闭合；RF仍接309未动。
本轮不是校准E2E/物理r1界、逐次补零、自动安全恢复、0x25/26实际更新/AUTO、高格式
低时延、普通SLE、第三方互通或1h/24h/1000启停验收，以上继续未完成。

---

# 2026-11-19 48871a63单次同步字候选冻结

两SDK已通过实际FUNC调用核查：identity仅一次checked调用；checked只一次raw encode
及同一validate_words；原validate独立编码/校验保留，live_parent/identity仍逐次检查。
A两份旧实际ELF确认identity→validate→encode和identity→encode，基线并非只凭源码。
B没有打开cache，没有更改锁范围、PHY/BODY/PCM/时间/radio/credit。组件SRAM输入仍
130496B，选定OPEN2912/入口累计2944B；identity32、checked32、raw encode48、纯约束0B
入口。不是全路径/IRQ栈界或耗时保证。

B build-identity-encoding-node{1,2}-20261119-r1签名SHA256：
node1 54d417db8bae54dabef8a58ca56a6ffab7465bcd8256a0b742350d83412ff3fb
node2 67b66e14f99715f8a89954bf4ce4e7d99960cf7c764e7f498627c8b16525cdb0
实际源码/模型/SDK/函数指令及固件身份见identity-encoding-software-20261119-r1/
candidate-freeze.json；先前所有失败/质量门槛保持。正式ABBA配置已冻结两臂镜像。
首A可复用上一轮相同G301/T305安装，仅在既有正常RELEASE/13字段0证明与flash元数据
哈希匹配之后执行新的campaign reset；不把旧媒体计入本轮，不以reset作为退休证明。
新B随后烧录。当前没有此对照的硬件结果，随后直接实板，无新增软件前置。

# 2026-11-19 单次同步字编码/校验接续（硬件尚待执行）

接续a3afebac四轮3s正式BODY：220次Host准入晚、459派发晚、713补零，原FAIL不改。
原有R1_SOURCE_POST/FLUSH与R1_RX_CHAIN样本显示部分决策发生在同一源post的flush内；
TX结束前已存在原生RX排队。例G301 round1 group15原生enqueue3290730..3290737、
Host take3291881、projected3292449、目标3292899、决策3292967；group35更晚取出。
墙钟含IRQ/抢占，不认定全部2.2..2.9ms为TX纯CPU；派发晚亦不推为空口丢包。
静态collection预算已是有界整数计算，未以无测量依据新增缓存或删实时复核。

独立核对当前未启用cache路径：ws63_parent_crypto::identity调用validate再encode，
而validate内部已encode一次。当前实际旧ELF保留两个命名调用；重复的是相同公开ID的
BCH/LFSR纯函数，不是Host/Controller时钟、key/IV或资源状态。既有crypto-identity-cache
为不同已测方案，本轮保持OFF，不重建/叠加该缓存或新调度变体。

新增audio_iob_syncword_encode_validated只算一次，再执行与原validate共用的完整序列
约束，成功才写output，非法序列/参数/帧型不修改output。原raw encode语义不变；
原validate仍独立编码校验。私有identity仍拒绝ID0/不支持ID并保留UNSUPPORTED语义。
parent/child存活、鉴权/加密、owner/generation/epoch/id、env、SED类型/保护/同步字
实时检查与原查询顺序完全保留，仍在原锁范围；不扩大安全重用或cache生命周期。
没有增加BSS/PCM队列/credit，也不改PCM/BODY/地址/MIC/无线/r1/2ms/60ms/源优先级。

5相关Clang ASan/UBSan通过：512既有独立导出BCH/LFSR字向量、原FNV/reject数不变，
新增checked结果/非法output保持；真实parent crypto及cache/两个错误child-key模型。
cache模型分别计数外部checked API与原validate/raw encode，不虚增内部调用计数；
cached live仍无纯计算且任务鉴权/加密查询逐次执行。1457工具测试通过，含缺失/重复/
绕过校验或live_parent调用的反例。新SDK须通过实际FUNC单次encode+同一约束调用见证，
manifest pcm_crypto_identity_encode_version1与legacy0成对隔离；这些不是耗时/IRQ或
硬件性能证明。源/模型/工具/精确命令保留identity-encoding-software-20261119-r1。

configs/pcm-body-identity-encoding.json冻结A301/B301/B305/A305、每端两代名义3s/40s
观察，候选构建后直接实板。A沿用6b64ebd8已测同参数镜像，B仅此纯计算修改。
所有质量FAIL、代次/首捕获/真实map/STOP/START/RELEASE及资源门槛保留，不改旧报告；
无完整恢复/校准E2E/高格式低时延/AUTO/SLE/第三方/长测或M0～M5完成声明，goal ACTIVE。

# 2026-11-19 f9b28de1：固定实板4轮尝试，3轮完成PCM，最后A在PCM前失败

完整goal ACTIVE。承接下节的软件冻结，未修改任何封装、F/D布局、PCM、r1、2ms、
缓存、credit、无线或源优先级；不重烧/重跑任何失败样本，不新增控制检查点变体。

## 固定顺序与原始结果

| 轮次 | 诊断/角色 | 实际PCM源 | 正式回调＝数字消费（G/T） | 补零（G/T） | 原结果 |
|---|---|---|---|---|---|
| 1 | A每帧反算/G301 T305 | 每板2代，名义各1s | 153 / 198 | 39 / 2 | 质量FAIL，生命周期/退休通过 |
| 2 | B前4条/G301 T305 | 每板2代，名义各1s | 169 / 200 | 25 / 0 | 质量FAIL，生命周期/退休通过 |
| 3 | B前4条/G305 T301 | 每板2代，名义各1s | 166 / 198 | 30 / 1 | 质量FAIL，生命周期/退休通过 |
| 4 | A每帧反算/G305 T301 | **未开始** | 未执行 | 未执行 | prehost父连接失败，保留原FAIL |

12段实际源首末生成跨度989529..1030690us，30s只是每轮观察窗口，不是持续PCM时长。
A只有一轮完成PCM而B有两轮；本批缺少A305媒体样本，不能用总量/简单平均宣称完整
角色交替改善、99.9%交付或因果结论，也没有把第4轮假记成0丢失的PCM。

前三轮实际走标准BODY拆头/身份/重组→周期交付→正式任务PCM回调→绝对数字sink。
总计1214生成=1210公开接受+4拒绝（本轮均NO_CREDIT），正式=消费1084，补零97，
内容错误/重复交付/ISR应用回调均未观察到。48个有界正式回调独立CRC样本通过；不是
全流原始PCM抓取。Host准入晚39、派发晚54、原生错误描述符11分别保留，不把它们与
97次补零一一对应，不把UNKNOWN命名为CRC/MIC/空口丢包。

B四端共有789个派生SDU，诊断反算16次/省略773次，**正式新鲜投影789次，失败0**；
A两端388个派生SDU均做诊断，旧版没有独立正式投影计数，不能把缺字段填成0执行。
实际计数证明诊断前缀限制生效，软件负例证明正式投影失败仍拒绝；不证明物理时钟
误差界、CPU最坏耗时或已消除Host迟到。B仍有56次补零、准入晚18/派发晚38/native错6。

1210公开接受均完成原生装载/安全退休/Host回收且仍为UNCONFIRMED，公开TX过期/
取消/失败0，原生两credit恢复。资源退休不是空口成功或对端交付。两代媒体/RX代次
隔离、正常8事件、同native句柄/crypto/资源保留、24个保留检查点通过；51个STOP已
正式交付尾帧全部按原播放轴消费，STOP取消/过期0。三轮首8/current live-map、正常
STOP后再次START、最终RELEASE和公开池0/credit2通过。Host检查点峰4228/8192，
未越7KiB工程门槛，但不是加密/异常/ROM/上下文全路径栈上界。

## 第4轮失败与最终安全状态（未补跑）

同一个原A 5a4b375f镜像：G305出现id65535/state2，在stage4报
`prehost_parent_down 0xfffffffd`；T301曾连接id0，信息交换status2后reason28断开，
在stage5报相同失败。没有IOB OPEN/PCM绑定/源运行，不把这个阶段失败归为BODY数据
传输失败、诊断前缀回归或确定的RF根因。原观察器缺完整生命周期/live-map而FAIL；
原driver没有REPORT_CAPTURE，按冻结规则中止，round04 safe_for_next保持false。

两端随后各一次`PARTIAL_CONTROL_RETIRED generation1 acquired0 pcm_attached0`。
复用`prehost_failure_evidence.observe()`：G严格never-CONNECTED本地退休检查通过；
T是connected-then-disconnected，不能套G的never-connected结论。T只采用同一工具的
notification/prewatch/TM/HCI/command/timer/no-PCM/no-exception等独立quiet字段。
核对实际`audio_control.c::retire_prehost_control()`，标记发生在实际DISCONNECTED、
队列静止、native peer缺席和HCI fence/retire_pcm_watch之后，非简单配置清零。

两端部分退休证据都确认后，才复用resource-only snapshot对13个固定字段做有界
halt/read/resume，不复位、不写应用内存、不调用清理函数、不探查活动PCM。均为0、
CPU恢复。加前三轮6份最终快照共8份quiet。此结果只证明选定音频资源，非整个原厂
Controller/security所有潜在引用的完整证明；不把本轮写成自动/安全故障恢复通过。
当前安装A G305/T301，已在失败出口静止，进程核查无运行中的构建/硬件实验。

离线安全脚本首次误读正常campaign不存在的uart_sha256键，在任何设备操作之前终止；
原脚本/log另存input-error，改为实际reset-boundary选中UART并封存SHA。它只修正
离线输入读取，不改变原FAIL或扩大快照范围，不补刷设备。

## 可复现证据与后续边界

完整四轮control/flash/snapshot原目录前缀`*-rx-diagnostic-prefix-*20261119-r1`；
`readiness-rx-diagnostic-prefix-20261119-r1/`保存冻结matrix/driver/每轮命令/原失败/
未改写round04状态/failed-attempt-proof及snapshot。`rx-diagnostic-prefix-hardware-
20261119-r1/`保存冻结observer-tools、review/seal、summary及821个输入SHA。复现：

```sh
python3 artifacts/ws63-audio/rx-diagnostic-prefix-hardware-20261119-r1/seal.py
```

此命令只读已有捕获并写派生artifact，不操作设备；正式捕获入口/依赖/危险动作见
README.txt和冻结config。软件、固件SHA、ELF/map/实际指令、SDK命令见下节。源码为
f9b28de14c0f0e05d5cf9db201afd5f2edd9d4e2；本结果提交号见同目录commit-receipt.json。

不以本批局部省略773次readonly反算宣布时延/质量通过。接续仍优先同身份Host等待/
前处理和当前标准BODY异常退休/恢复，保留本次prehost失败调查；下批对照需另行明确
冻结，不改写本批矩阵或延长试到通过。当前没有因为此诊断节省开启新无线能力。
链接态身份/条件type-index及唯一封装owner/RF仍未闭合；E310仍309，本轮未操作。
安全负面/MIC/重放/错误密钥、普通SLE、真正0x25/26安装/readback/AUTO、既定高格式
低时延、校准E2E、逐帧补零归因、第三方及1h/24h/1000循环/M0～M5均继续未完成。

---

# 2026-11-19：BODY诊断反算限于前4条，正式投影仍逐帧

接`8a8eec9e`；当前goal ACTIVE，当前小里程碑先冻结软件，随后执行固定实板。
本节不是r1迟到策略修改，不新增能力声明，也不把诊断UNKNOWN作为长期硬件前置阻塞。

## 核查结论与最小修改

实际`ws63_service_channel.c::receive_identity()`先按原生计数/接受的wire生成标准
周期身份，再做两种时间处理。第一种`ws63_native_llcp_event_time()`只用于首4条
`RX_IDENTITY_TIME`及phase统计；`ws63_native_llcp.c::reference_locked_at()`仅复制
reference，event_time做readonly unproject。它不更新原厂save_time/reference，也不
决定正式准入。第二种`ws63_service_timing_project()`重新取得本机task clock及有效
reference，是每个SDU的正式投影和准入依赖，保留不变。不能拿原生ISR入队时间替代
Host追加/完整重组后的completion bracket；否则会把尚未完整的帧倒签成完整帧。

仅BODY构建将第一种诊断反算限制为native owner生命周期前4条，STOP/START不重置。
每帧标准身份、event/sed计数、安全/epoch/父连接复核和正式投影仍执行；正式投影失败
依然拒绝该帧。不缓存真实时钟/运行状态、不改协议载荷或任何迟到策略。非BODY保持
原每帧诊断。新增4个饱和计数占16B，退休后一次输出`RX_IDENTITY_DIAG version=2`：
attempted+omitted=derived，mapped+clock_errors=attempted，projections=derived。
projection_failures独立记录，不能因为诊断已满而默认为成功。

旧manifest缺字段为诊断版本1：必须无新标记且mapped+errors=derived。新BODY为版本2：
必须存在且唯一标记、parent/capacity/计数一致。两端必须同版本。phase只代表前缀，
`full_phase_attempt_coverage=false`；不能用4条当成全流phase或物理时钟误差证明。
观测完整与PCM质量分离，历史FAIL、2ms工程门槛、r1/缓存与所有M0～M5判据保留。

## 软件结果（不等于两板验收）

- Clang ASan/UBSan 20/20相关模型；另2/2既有非BODY consumer/lead20回归。
  后两项第一次在受限主机的LeakSanitizer ptrace环境报错，原日志保留；相同二进制在
  普通主机运行通过，未禁用sanitizer、未改测试或数据面。
- 新secure负例在诊断满4条之后注入task-clock失败：实际native FIFO出队后仍拒绝，
  正式projection失败计数+1；恢复fixture后再注入同PDU。该模型derived199、诊断4、
  省略195、正式投影199/失败1、正式=消费198。重注是fixture，不是空口重传证明。
- 1444/1444工具测试，缺标记、混合版本、缺投影计数均拒绝；当前观察器重放上批8端
  历史UART，生命周期保持通过而全部原PCM质量FAIL保留，无重烧/重跑历史轮次。
- 两SDK构建及原有link审计通过。实际ELF FUNC中两种调用仍存在；源码分支和实际C
  模型证明只有诊断被限制，不能只用静态调用存在性当执行次数证明。
- 音频组件SRAM输入段128592B（+16B），选定OPEN2912B/含入口2944B，非整机RAM/
  全路径栈峰值；动态堆、Controller EM、共享Host栈另计。

## 冻结硬件条件和复现

`tools/ws63_audio/configs/pcm-rx-diagnostic-prefix.json`：A=原`5a4b375f`checked-copy
镜像，B=本候选；两臂均原厂checked memcpy_s，只有诊断范围变化。固定A301/B301/
B305/A305四轮，每轮同通道2次START、2×名义1s源、30s观察；实际源时长读SOURCE_RUN/
CYCLE_TIME，不能称30s持续PCM。正常STOP排空、保留再START，最终RELEASE后才做
13字段退休halt/read/resume。新故障或资源不静止则保留该轮并停止后续，不强制清零。

仍是16k/LE16/mono、320B/10ms，BODY3/native323/MIC4/TXPD327，P₀=B+2/F=B+4/
D=F+3、60ms缓存/r1/2ms/credit2/无线/源优先级不变，不向P₀−2盲写、不做RX skip2。
标准分段/长度/SDU编号经现有正式BODY路径拆头/重组/周期交付/任务回调和数字sink；
单SDU/PDU/组BN1/FT1范围，非多片或未实现模式。两块WS63内容匹配不证明链接态身份
由谁生成或线上无重复头。RF仍接309，本轮不操作，不借用其结果，不宣称第三方互通。

- node1 signed SHA-256：`f4edcdc10246781af0db6752b4a2251778abdccd6bde6e1b9c657f49cb728414`。
- node2 signed SHA-256：`7496f8379cb3e0b96e756b6db08797c94c902a1b9fb804913a59e67d2c192699`。

原始证据/命令/软件快照：`artifacts/ws63-audio/rx-diagnostic-prefix-software-20261119-r1/`
的`candidate-freeze.json`、`sdk-node{1,2}-command.json`、`models.log/xml`、
`negative-model-output.txt`、`opaque-models*.log`、`tools-final.log`和`legacy-replay.json`。
冻结脚本最初relative_path/absolute_path混用报错已保留在运行记录；修正只影响离线
artifact索引，不改源码/固件。两个build-rx-diagnostic-prefix及stack同名目录保留ELF/
map/签名镜像/实际指令/审计。只读复现工具：`python3 -m unittest discover -s
 tools/ws63_audio -p 'test_*.py'`；C模型按保存CMake配置，SDK按两个JSON命令。
正式工具职责及会修改设备的入口见tools/ws63_audio/README.txt。

本节冻结时尚无该候选硬件改善结论。Host等待/迟到、UNKNOWN/补零、UNCONFIRMED、
安全负面和故障恢复、普通SLE、真实参数更新/AUTO、高格式/低时延、校准E2E、第三方/
长测与原M0～M5均未完成；后续实板记录独立追加，不覆盖历史失败。

---

# 周期身份热路径：保留39位语义的有界数学优化

2026-11-06，接续2e1fb9098e2561c8fcf84f481562b8a6ee86947e。完整goal ACTIVE；原M0～M5及
4MHz/48kHz/LE24/stereo5ms/1440B双向/≤30ms要求不变。本隔离验证仍使用1440B/10ms
mono、60ms缓存/100ms期限和2ms本地门槛，保留320B/10ms/r40/16B/宽窗口等对照。

## 证据与实际选择

2e1fb909的优先级对照未证明总体改善，已恢复11/25，设备正常静止。G端仍有Host已经
在运行时跨过本地target的失败，不能只提高relay或移动r1。检查当前正式RX链发现：
`receive_identity`每SDU调用`audio_iob_periodic_identify`，后者对BN做39位商余数，再对
实际受限的交付偏移做64位125us归一化。

已从`build-response-default-node1-20261106-r2`实际ELF FUNC核对，原identity入口
0x25758a/348B，有4个逻辑软件64位商余数调用，末尾两个共享tail分别去
`__wrap___udivdi3`和`__wrap___umoddi3`。不能把相邻常量池当函数、不能凭静态调用数
称它占满了1.8ms，也没有证明它是全部根因。本阶段只消除可以证明等价的重复宽运算，
不删安全/父连接/资源复核，不加缓存或改deadline/数据内容。

## 数学边界及实现

仅`core/audio_iob_plan.c::audio_iob_periodic_identify`的运算方式变化：

1. 原`audio_iob_periodic_measure`及BN相等检查保留，证明BN为1..15。BN=1时relative
   就是完整group，不执行64位取模/除法；BN>1仍使用完整39位相对counter对齐与商，
   不将counter或group截为32位。原39位范围、整批overflow、ordinal、instant及失败
   输出不变。id.counter/sdu/group仍是uint64，不是只保留低位。
2. 仅用于30位无线coarse输出的`instant+group*group_interval`可先用uint32模2^32
   计算，再掩码模2^30；2^30整除2^32，保留低30位与原uint64乘加完全一致。
3. 交付偏移只在已有编码/周期检查之后归一化。保守上界
   `0xffffff + 254*65535*125 + 14*0xfffff = 2112193515`，小于UINT32_MAX，故用
   uint32除/余125不截断。fine/coarse carry与回绕结果不变。这是此标准字段/当前
   校验的数学边界，不是Hi3322/3372 Host/HCI单位，也不是无线/Host时间保证。

r1、A/R/FT/G/P、实际空口参数、投影策略、所有队列/池/credit、11/25、应用回调上下文
及版本全部保持。此处没有新的线上语义，未增加“5ms/多SDU已支持”或planner proof位。
更宽周期模型成功仍只是模型，不是正常协商/原生调度能力。

## 独立旧实现与审计工具修复

原`audit_radio_math.py`已无法用于当前公共头：运行在ws63_audio.h前置校验失败，
其旧单元还在audio_ws63_profile.h失效，原失败输出保留。原策略要求几乎全部头文件
字节相同，并让两实例共用原periodic parser；公共结构已扩展，本次也确实修改了该
parser，不能绕开guard后继续声称独立等价。

现在复用同一正式工具，固定原始8fde50e69743be492b0372abf59bd31152638780，分别保存、
编译其原radio/collect/plan C及完整原头文件树，当前实例用完整当前树；reference的
measure/identify/plan也独立重命名、编译，不调用当前periodic parser。编译器/命令/
源文件/头文件/aliases/哈希均留artifacts，无设备操作。

比较范围明确为选定数学ABI：9种结构、7个原接口、4个宏、选定返回码的声明必须
一致；运行前分别由两套头编译并比较199项真实size/alignment/member offset/width
（90成员，各offset+size）及结果类型宽度。未知成员语法、缺/重复/改变选定声明拒绝，
不把无关公共context新增字段等同于本组选定ABI改变，也不宣称全公共ABI兼容。
每实例显式`-fno-short-enums`并静态确认结果宽度；布局比较先于任何跨实例调用。

原100000无线向量/500000比较保留；新增200000组周期budget/identity输入、400000
比较，固定同一随机种子。覆盖BN1/多BN、双方向、非零origin、39位边界、整批溢出、
30/32位回绕、最大编码A/FT/周期、分片/SDU序号、不支持字段、NULL和失败输出不变。
成功identity37588，其中BN1=12653、多BN=24935。全部900000比较零差异；199项编译
布局一致，ASan+UBSan通过。成功只比定义字段，失败用sentinel核对未写输出，不比较
成功struct padding。原C identity模型9720向量保留，另加最大编码与近39位整批边界。

新增随机stratum最初把最大counter所在的不完整末批当合法，成功覆盖断言失败；修正
为最后完整批，不放宽有效性。初次布局计数预估>200错误，实为9类型/90成员等共199；
改为精确199项，未忽略布局不一致。中间所有输出保留：最终独立比较为
`periodic-math-equivalence-20261106-r4`，原500000比较的分离实现早期结果亦保存。

## 实际ELF验证与复现

`audit_radio_math.linked_periodic_math`用实际ELF FUNC范围，追踪measure的栈输出参数、
required_new_pdus+18的load、BN1分支、两个宽运算的参数以及32位125归一化。要求BN1
目标无法到达两宽helper、两helper由同一分支支配、参数高字0/低字BN，且寄存器无
中间改写；一般BN路径保留完整商余数。未知编译形式拒绝，不用只出现divu或某个符号
证明优化成功。`receive_identity`实际调用边也核对；不是全程序CFG/ROM/周期界证明。

首实际候选`build-periodic-identity-node1-20261106-r1`已核对：新函数338B，BN1 branch
0x2575f8→0x25761a绕过0x257602/0x257612两宽call；32位125归一化为0x25769c/0x2576ac。
原版4宽逻辑调用在新BN1路径变为0，BN>1保留2个。生成r1时新自动审计尚未接入builder，
另存独立实际ELF报告；最终两节点构建会含自动审计。均不由指令数推导CPU、Host/WCET、
时钟物理误差或实际PCM提升。

```sh
python3 tools/ws63_audio/audit_radio_math.py NEW_EQUIVALENCE
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit test_pcm_profile test_control
```

以上只读源码/编译主机模型，不烧录或复位。实际SDK参数沿用response-default节点，
不启用`--pcm-response-priority`；保留精确driver-command.json并串行构建。正式工具及
说明入Git，固件、日志、源快照、独立校验在artifacts。新的主机模型、SDK/静态分账、
硬件结果与后续重复对照分开记录。M0～M5/校准E2E/AUTO/正常生效/恢复/安全/SLE/长测
仍未完成，不以本数学等价里程碑收缩或关闭goal。

## 烧录前最终软件结果

- 普通池`periodic-identity-model-20261106-r2`264/264、大池对应pool r2为265/265，
  ASan+UBSan通过；`periodic-identity-tools-20261106-r2.log`218项通过，含选定ABI/
  actual FUNC分支/错误字段偏移/寄存器clobber/错误宽参数/错误125等反例。
- 最终SDK：node1 r2、node2 r1，均`build-periodic-identity-*`；清单500/502项全部
  SHA匹配，270份C/H及host/component CMake与当前/两模型一致。两份实际ELF都含
  新identity自动审计，response-priority版本0/实际创建实参11/25未变。
- node1 signed SHA256：
  `6c75f60ac991aa8a1a2a125879cc7c527c95f510da8e7b7f483ef0e41f090337`；
  node2：`61ebe3687e1e1d172419375d3200ff4c7f4367839e56a2f0ccdb1d0fb26996e9`。
- 两map组件SRAM输入156261/RW156233B不变；非SRAM代码/RO206267/206405B，较默认
  对照各少10B。所选OPEN2736B、identity入口128B均不变；不是整机RAM、完整ROM/
  IRQ/间接调用或异常安全栈峰值，8KiB/≤7KiB实际工程门槛待新固件测量。
- 前序两priority ON和返回OFF共3个真实PCM run按当前PHY工具重放与原JSON相同，
  不把本数学优化套到旧硬件或改写旧FAIL。原64位数学固件、原失败及参数均保留。

独立证明`artifacts/ws63-audio/periodic-identity-software-proof-20261106-r1.json`。
源/工具/旧新独立编译/模型/SDK/实际ELF/map/固件/栈与全部中间失败统一冻结于
`periodic-identity-evidence-20261106-r1/index.json`，本地commit回执另存。
本软件阶段无烧录或复位；实际仍上轮11/25默认G301/T305且正常静止。
后续按同参数两角色/重复对照区分native错误、Host准入/派发迟到、正式回调偏差及数字
消费，验证正常停止和credit/资源。有限最大值不升格为planner Host/clock可靠上界。

## 14f4be922两板硬件接续：数学成立，周期交付仍未闭环

2026-11-06，软件提交`14f4be9221e98b114e8b15c490c02d47a7c5c331`。实际顺序为先
G301/T305、再交换为G305/T301；两次均使用上述最终node1 r2/node2 r1签名镜像，
flash receipt、manifest及镜像SHA逐项一致。采集前确认无其它WS63构建/采集，未中断
其它实验。当前两板为G305/T301，已正常停止静止；未操作LA、GPIO或音频外设。

| 运行/接收端 | 源实际生成跨度us | 正式有效RX | 数字消费 | 原生错误描述符 | 完整Host迟派发 | 补零 | 有效回调超本地2ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| G301 | 59990851 | 5945 | 5940 | 54 | 0 | 54 | 14 |
| T305 | 60019435 | 5960 | 5956 | 31 | 9 | 40 | 200 |
| G305 | 59990140 | 5947 | 5942 | 49 | 3 | 52 | 43 |
| T301 | 60019529 | 5928 | 5924 | 57 | 15 | 72 | 257 |

每轮源配置60000000us；完整观察分别100.037300/100.050825s，不是100s持续PCM。
源直到本地关闭的跨度及首末生成见各`runtime-time-SERIAL.json`；node1提交6000，
node2各6003。正式内容错误、重复、公开乱序/溢出及ISR应用回调均0，但这不是交付率
或按时消费通过。按整个会话、含尾部停止的对端原生提交分母，四端原始正式比率为
99.033816%、99.333333%、99.067133%、98.8%；不是已校准稳态期限交付率。

两轮共23780正式有效帧/34243200B，数字消费23762帧/34217280B，18帧为正常STOP后
取消。另有27完整Host迟派发、191原生错误描述符、218补零、514正式有效回调晚于
本地target+2ms。原生错误不是已定位的RF CRC/MIC计数；Host迟派发不是空口丢失。
本轮准入迟到/不完整/内容无效为0；装配器另有2个STOP取消槽，不能混入无线丢包。
原有整体control、旧layered clean/accounting及runtime-budget失败全部保留，新增分账
只解释所有权/原因，不修改验收器、PCM或r1。通用control聚合器仍不支持本LE24格式。

### 协议偏差、播放与资源分别报告

所有时间仍是本端TCXO、条件offset投影和接受wire对应目标；`reference_us`保持原义，
capture2/provider1、LOCAL/physical_bound_verified=0不变。完整Host迟派发27次占用的是
LOST分支；有效正式回调514次超本地2ms是另一层观察，不能把两者相加当不同丢失SDU。
实际分布/最大值/桶保存在`delivery-distribution-SERIAL.json`和runtime报告，2ms不是
标准统一容差。没有标记输出/外部校准，也没有证明100ms或新30ms端到端目标。

播放仍使用重组完成起点的60ms预算、会话序号绝对轴，未变成实际到达+60ms。四端各
anchor1、无预算invalid/expired；全部消费观察的completion-before→consume区间为
57575..62479us，超过60ms目标的保守本地观察共22496次，实际计划消费迟到最大1978us。
该上界只是本轮样本最大，含完成括号/调度观察误差，不是物理误差界或最坏保证。
16个逐帧首样本的完成包围→consume入口区间为59.821..61.236ms，仅是子集，不能拿
子集的较小最大值代替全部消费分布。正式回调排队/生成及提交等仍使用独立时间字段。
未产生公开expire_before/after不等于每次都在计划播放时刻执行；消费23762不能改写为
23762次严格按时消费。正常零填充不计成功接收或有效PCM消费。

24006次原生提交全部programmed/returned/collected，各流free2、queued/inflight/done0；
公开完成仍全部UNCONFIRMED，安全退休不等于空口确认或对端成功。正常TERM/对端ACK、
STOP/RELEASE后所列native/tx/rx/associated/TXPD/buffer/公开池均0，credit2。四端实际
Host峰3604/3988/3416/3604B，size8192、overflow0。这里只覆盖正常有限生命周期，不是
异常/安全/重连/ROM/IRQ完整峰值或1000次启停验收。

### 当前失败链与对照结论

11/27完整迟派发保留了原有首4失败窗口，全部按同一R1 owner/post/token关联；不是全
失败逐帧CPU追踪。`frontier`和`phase-summary`中named windows可能重叠，不能相加：

- G305的3个窗口在timer前Host已执行，Host→failure2428/2602/2614us；被选Host墙钟
  1813/2330/2273us，其余有BT/SWT/FRW，含IRQ/context。p1到target+1465/1835/1893us；
  跨cutoff处分别在security或periodic区间，不证明这些函数自身是全部根因。
- T301首4中timer自身晚82..1251us，fire→enqueue423/1498/1575/1486us；relay被选
  仅37/27/27/33us，其余FRW、task18/19、BT/SWT等。Host开始后309..339us才判失败。
  task18仍按原ELF规则UNKNOWN，不把ROM地址臆造成新函数定义或CPU因果。
- T305的前三个样本Host已在timer之前运行，Host→failure3223/3140/2683us；第四个
  timer+209us、fire→enqueue1484us、enqueue→Host112us、Host→failure360us。
  第一类不能强行关联同通知等待，保留UNKNOWN。G301该轮无保留R1失败样本。

hook最大26..27us、冻结0..18us，有扰动；旧声明3ms源job预算超1141次、样本最大
5987us仍不满足可靠Host界。数学等价没有消除前序工作、全局任务等待或底层错误。

同默认11/25旧数学G305/G301/返回G301的正式总数分别11950/11898/11992，Host late
34/14/7、native错10/87/1；新数学G301/G305为11905/11875、Host late9/18、native错
85/106。新源job超旧3ms次数814/327，不能只选这个较低计数宣布传输或时延改善。
这些是不同时间的有限会话，未作严格随机/重复交替，不证明因果改善。保留优化的依据
是900000数学等价、选定ABI和实际指令减少；本轮硬件只补真实内容/时间/资源证据。
不调整默认优先级、2ms/4ms、A/R/FT/G/P、60ms缓存、队列、credit或能力声明。

### 当前缺口与接续顺序

1. 已完成的v1原因分账、v2完成括号/绝对播放轴和模型不重复重建；先保留当前失败归因，
   按新窗口区分Host前序工作、timer/桥接等待和底层缺失。未知指令/物理误差保持UNKNOWN。
2. 完整迟交付策略变更必须先给出同会话/序号的绝对播放剩余预算，覆盖r1/期限边界、慢
   回调、连续迟到、回绕/新代次/取消及资源静止；显式新语义、旧策略对照和协议超差分账。
   本轮没有实现或启用这种策略，不能只把2ms换4ms、移动本地r1或降低验收门槛。
3. 再实施测量支持的任务等待/重复排队优化。有限最大值是观测，不作为Host/clock proof；
   保留安全/父连接/资源复核、正常STOP次序及任务回调，不能直接ISR调用应用。
4. 复用既有business/service/资源租约/planner，绑定同一业务、能力、安全、父相位和资源
   epoch预算，贯穿选择/协商/安装/readback。真实AUTO正常0x25/26更新、生效点、新旧
   时间轴和在途退休/失败回退尚未完成；模型表或0x23/24交换不算正常安装通过。

原M0～M5、stereo5ms/≤30ms、安全负面、恢复、普通SLE、角色长测均未完成。当前正常
停止不等于异常回收/远端复位恢复验收，未通过项继续ACTIVE。

### 原始证据与复现

原始运行分别为`artifacts/ws63-audio/control-periodic-identity-g301-20261106-r1/`和g305
同名目录，包含完整UART、reset、campaign及原control-result。对应前缀`.preflight.json`
绑定烧录回执；签名镜像SHA及软件源码/构建/ABI证明沿用本页前节，不覆盖历史失败。
当前正式工具可只读重放（不会烧录、复位或修改设备）：

```sh
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/control-periodic-identity-g305-20261106-r1
python3 tools/ws63_audio/kernel_context_evidence.py artifacts/ws63-audio/control-periodic-identity-g305-20261106-r1
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/control-periodic-identity-g305-20261106-r1 --phy artifacts/ws63-audio/control-periodic-identity-g305-20261106-r1.phy.json
```

g301同理。原始源码/正式工具均已入Git，独立time/receive-budget/causes/distribution的
精确命令复用冻结的`ws63-distribution-time-analyze.py`。单轮汇总临时脚本和输出置于
artifacts，不新增重复正式入口；首个comparison脚本误套return-summary字段的KeyError
及当时脚本保留为`periodic-identity-comparison-input-error-20261106-r1.*`，修正为其实际
schema后生成新比较JSON，原正式工具/原结果未修改。

汇总分别为`periodic-identity-{hardware-summary,selected-boots,accounting,frontier,
phase-summary,totals,comparison}-20261106-r1.json`，包括本地源时长、同身份分布、分层账
及保留的原失败。所有工具快照、固件、原始日志/哈希、派生结果和这四份docs冻结于
`periodic-identity-hardware-evidence-20261106-r1/index.json`，提交回执在同目录。
本索引只证明完整性，不代表质量、互通或认证通过；软件与本硬件文档分别小里程碑提交。

## 2026-11-19 接6392f078：成功TX前缀分段证据候选（硬件待执行）

不重复上一轮同步字ABBA，也不试新的缓存/调度常数。上一轮实际成功ticket301的
clock.after6580337、observed6580359、native copy_begin6581719之间仍有未分段等待。
同轮ticket303另有clock.after6600603→observed6601637的1034us返回墙钟；不能据此
把剩余全部归为collection计算、锁存或复制，尤其不能把IRQ/抢占算纯CPU。

复用既有WS63_AUDIO_PCM_TX_NATIVE_FRONTIER及tx[4]前缀：selected已逐帧采样，
仅成功前4条保存它，并在正常出版返回后取finished、读取同owner/source/ticket的
既有native attempt。读取失败保留错误及零记录，绝不改变已接受的业务返回值、credit
或资源引用。后续提交不加诊断读/时钟；无新PCM池/队列、ISR应用回调或逐帧输出。
SERVICE_ACCEPT_FRONTIER_SCOPE/FRONTIER/NATIVE仅在已有真实退休报告出口打印，
记录accepted/samples/omitted和容量4，明确只是前缀、不是全流/最坏界或空口结果。
当前单片BN1正式入口public ticket=part ticket；通用组合若不同，观察应STALE/不完整，
业务提交仍可成功，不以假ticket匹配修补观察。原拒绝记录及所有旧版本保留。

新manifest pcm_tx_accept_frontier_version1与原native-frontier1成对，旧0必须没有
新增记录。工具将receipt、实际task clock、selected、native enter/lock/eligible/
copied/published/finish及TX_ACCEPT按完整代次/ticket逐项关联。native的unlock_us
是恢复IRQ之前的记录点，不是ISR运行边界。copy括号以eligible→copied为界；
publication括号还包含复制后的live/security检查，不能当作单条发布指令耗时。
finished在诊断getter之前；getter额外开销尚未实测，不能从该时间戳宣称零开销。
缺记录、错owner/ticket、失败读取、逆序时间及与原TX_ACCEPT不一致均不能判证据通过。

10项Clang ASan/UBSan相关模型通过：实际timing→标准BODY→native owned-submit，
含两角色、取消、原窗口到期、不同ticket读取STALE而不改业务结果，以及旧无frontier
回归；allocator、时钟、MIC、原厂构造/退休仍为夹具，不是RF执行。1460工具测试通过，
新增负例检查代次/字段/丢记录/逆序时间/版本混用；两SDK构建、原实际FUNC审计通过。
组件静态SRAM输入130976B，较上轮+480B，仅同型sample的4条TX与1个origin元数据
保留空间；非PCM载荷、全RAM或动态峰值。选定OPEN2912B/含入口2944B保持，非全栈界。

B node1签名SHA256 b772d8e90c4e35cb5c36f18433e9cd39217891ea81eb87ba8971fa1f581d81e3；
node2 2ce8010dbe04dfa4a70a24b7ffd4fa8ced2e142e4776cf1966a4225b5018f673。
模型/SDK精确命令、实际源/头、map/ELF/栈见tx-accept-prefix-software-20261119-r1
及对应build/stack目录，candidate-freeze.json冻结生产源码与镜像SHA。
正式配置configs/pcm-tx-accept-prefix.json：G301/G305/G305/G301四轮，每端两代3s、
40s观察；同映射同镜像仅在前轮真实退休和flash metadata一致时复用，不能把reset
当作退休。缺生命周期/资源或新前缀证据时停止，不强制清理或重试到通过。

目前该新候选硬件尚未执行，软件提交后直接按上述矩阵实板；不以增加下一批组合模型
替代硬件。仍F=B+4/D=F+3、BODY3/native323/PCM320/10ms/MIC4、60ms/r1/2ms/credit2/
无线/优先级不变。goal ACTIVE、所有原FAIL及RF/高目标/AUTO/安全恢复/普通SLE/长测
M0～M5要求不变，不将这一观测版本称为已修复Host等待。

## 2026-11-19 接c66e6cba：同一TX前缀IRQ／任务驻留候选（硬件待执行）

上一轮32条只界定墙钟区间，不能认定747～1119us都是CPU、锁存或复制。当前候选
复用已有成功tx[4]，不另建媒体队列或监督任务。仅在这些同步调用的短窗口内记录：
1. 实际内核InterruptHandle耗时入口之间的IRQ驻留，总量对嵌套只计一次；保存最长
   外层IRQ的编号、内核传来的handler值和起止时刻。深度最多4，超限/不匹配/逆序
   或计数饱和使观测无效，不改变业务提交返回值。
2. 空槽独占的原有任务switch hook，记录Host离开期间的驻留及最长单个非Host任务
   ID区间。只在槽为空时安装，仅在仍持有时移除；外来占用/替换保留，不覆盖或清零。
   未用私有TCB偏移解读任务入口，不把退休时的任务表倒填成当时的任务身份。
3. IRQ与非Host驻留可重叠，不相加当CPU耗时。IRQ只覆盖这一个原生分发器的handler
   pre/post范围，不含完整中断进出、其它可能绕过该入口的路径或hook自身误差。
   未被解释的墙钟仍为unattributed，不由“没记录到IRQ”推导CPU根因。

已核对实际libbase.a(los_hwi.c.obj)：两个原OsIntConsumeTime入口均为WEAK、12B、仅
保存恢复s0/sp并ret，无业务动作。新隔离构建提供同签名强入口，保留原handler和参数。
每份SDK保存实际输入对象/反汇编/SHA，并在实际ELF核查13项：空原入口、同kernel输入、
真实handler两条分支仍被包围、实参、TCXO、无IRQ日志/分配/排队、任务槽4B/实际读写、
空槽注册和结束、真实owner调用begin/end。不是仅凭源码中存在API便声称实际接入。
不修改kernel源码、不接管pre/post注册槽。非该显式构建仍保留原弱空入口。

新独立开关--pcm-tx-irq-cost默认OFF，仅允许原secure retained BODY/native-frontier/
source-priority基线。manifest pcm_tx_irq_cost_version1两端成对，缺记录/失败/溢出/
错误owner/ticket/与原native IRQ排除时间冲突均不能判观测通过。SERVICE_ACCEPT_IRQ、
IRQ_MAX、TASK只在已有真实退休任务出口输出。结束在原publisher返回后的观测点冻结
finished；不移动标准r1/2ms或播放时间轴。观测代码会产生开销，未给出其最坏上界，
不能把本候选与上一轮简单相减称为性能收益。

11项相关Clang ASan/UBSan/默认LSan模型通过，包括实际C timing→BODY→native链、
两角色、取消/过期、错误观察不改接受、IRQ嵌套/深度溢出、旧owner/时钟、外来task
hook占用/替换保留。allocator、clock/MIC/IRQ注入/原厂构造及退休仍是夹具。
1465工具测试通过；两SDK/实际13项link审计通过。最早受限单独LSan在ptrace环境
失败，同一二进制普通主机默认sanitizer通过；两批组合各7/11、4旧夹具断言失败已保存：
先是copy_begin未计合成20us，再是TX测试IRQ误注入RX时钟。仅纠正夹具注入范围和
精确预期，未更改PCM/播放策略或生产门槛；最终11/11用普通主机默认sanitizer。

静态SRAM输入131816B，较前候选+840B观测元数据/工作区（非PCM池）；选定OPEN2912B/
含入口2944B保持，不是整机RAM/动态峰值/全IRQ栈上界。原8KiB/7KiB余量策略不改。
两build-tx-irq-cost-node{1,2}-20261119-r1签名SHA256：
node1 7fe5d408ec872cd89767dc35a67bf3da427a77c7b79d005645a5a21c54405247；
node2 da6d1a01864b011cfed13439956dbe7a1eba6ddfcead1ba9af18abadbcf579cc。
源/模型/命令/输入对象/原失败/ELF/map/审计见tx-irq-cost-software-20261119-r1及同名
build/stack目录，candidate-freeze.json冻结身份。

configs/pcm-tx-irq-cost.json预定G301/G305/G305/G301四轮、每端两代名义3s、40s观察；
保持PCM320B/10ms、标准BODY/native/MIC、P₀/F/D、缓存/r1/2ms/credit/无线和优先级。
上一轮已正常退休才开始本轮；缺生命周期/资源或新增观测证据则停止，不强清/重跑。
当前新候选尚无硬件结论，软件提交后直接实板，不追加下一批无关模型。Goal ACTIVE；
全部历史FAIL、质量/时延/RF/恢复/高格式低时延/AUTO/普通SLE/长测/M0～M5仍未完成。
