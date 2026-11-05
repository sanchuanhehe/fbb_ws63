# 已到期RX的有界Host服务

`fc4e97b2`组合候选已完成两映射：源后237次尝试/成功wake刷新请求，计数对账成立；正式
1182、消费1161，但仍有3次G迟到、16个native RX错误描述符及17次补零，原FAIL保留。
该候选继续隔离。见下方“组合候选硬件结果”；源后runs/rearms不等于成功交付。

## 入口与源后组合候选（2026-11-05）

起点 `863bb8f77f9be2df053684e29aedecc29c76b193`。前两轮RX预算硬件G迟到21/6，之前
priority v1两轮为12/10，全部保留；两者due开关不同，不能当单变量对照。此前已保存的
精确失败中存在前一Host post跨过due的情况。入口检查只能处理当时已经到期的持有帧，
不能覆盖同一个callback后续源生成/提交期间才跨过due的帧；这不说明所有失败都在源内。

新隔离 `--pcm-due-after-source` 必须同时启用 `--pcm-due-service --pcm-due-service-stage
entry --pcm-due-priority`，保留原relay/source/service依赖。默认关闭；不改变无线14/13、
A8/R6、250us源相位、r1 2ms硬期限、60ms缓存、两credit或任务优先级，不开放5ms/stereo。

1. 入口和源后复用同一个 noinline `endpoint_due_pass`，保留所属Host、代次、STREAMING、
   STOP/fault/busy/callback及查询后实际时钟检查，private-channel的生命周期/parent/sync/
   terminal/加密检查和RX预算0全部保留。周期RX仍按真实时钟与原deadline决定VALID/LOST。
2. 第二次调用位于正常endpoint poll和实际flush_submissions之后，每个Host callback
   最多一次；不循环、等待、生成/提交第二份PCM，不在ISR处理应用。formal应用回调仍走
   原Host/session/core链。已有正常完整RX/TX poll保持，零队列预算不取消后来排空的责任。
3. 只有第二次确实尝试了held due处理、且源首次对齐完成、状态仍STREAMING时，复用
   arm_stream_deadline取绝对next source/RX/playout最早值。未完成对齐不使用旧trace origin；
   已停止则cancel。offset加origin显式检查64位溢出。取消/重装失败保留故障与可能仍活动
   的timer/资源，不能报告已停止；后续时钟坏值不覆盖先出现的安全/状态错误。
4. 源job已有的“计划due→实际Host返回”计量包含新增处理，3ms声明不放宽。源后计量的
   TCXO起点在owner/context前置检查后，终点在查询/交付/rearm后；max只是采样区间，
   不含全部外层/IRQ成本，也不是WCET或未来响应保证。
5. DUE_SERVICE仍只记入口；新增DUE_AFTER_SOURCE version1分别记calls/checks/runs/busy/
   errors、pass max、wrapper bracket max、rearms/cancels/alignment_waits。private
   DUE_PRIORITY_SCOPE检查数必须等于两处runs之和，deferred等于两处busy之和。runs和
   rearm都不是有效交付；零runs明确unexercised，不伪报覆盖或把补零算成功。

### 主机、工具和SDK结果

- `host-due-after-source-20261105-r1`默认223/223，大池对应224/224 ASan+UBSan通过。
  actual endpoint/core模型执行真正的source generate延迟跨due，再由正常public callback
  收到载荷，确认next/提交次数/绝对相位不重复；另覆盖查询延迟、STOP、首次对齐、
  context/reentry、安全/时钟双故障、重装/取消失败及计数/时间溢出。它是fake正常session、
  320B主机模型；不能与另一个secure1440 backend模型拼成硬件证明。
- 302项evidence工具与75项stack/profile/relay/campaign测试通过。工具测试首轮的栈fixture
  缺少函数地址处的实际入口指令，保留深度为UNKNOWN/None；补NOP入口后通过，没有将
  静态工具的unknown改成默认0。r1/r2测试日志均保留。
- ELF审核沿public wrapper的实际调用，选中同一个endpoint_due_pass（含编译器clone处理），
  不靠未被调用的符号满足。新增5项源后顺序/共同worker/rearm/cancel见证、原6项入口和
  11项priority见证通过。完整普通poll、zero-budget实参及所有安全/生命周期原门槛保留。
  生产用真实FUNC边界；旧直接函数路径继续支持。所选边不是完整CFG/间接/ROM证明。
- 两份旧priority ELF复核通过；四份旧priority/RX-budget runtime报告除工具SHA外完全
  相同，保留原FAIL和质量结论。新manifest两端必须同型同值after_source_version1，
  依赖priority1；缺行、重复、假rearm计数、未知版本或未声明的运行标签均拒绝。
- node1/node2 `build-due-after-source-node{1,2}-20261105-r1`串行SDK通过，515/515、453/453
  manifest匹配；两端245份C/H都与本候选完全相同。signed SHA256：
  `e699b809575f750715248c36ca1d39a7f06ed2e65b0150904179c960f7be1727` /
  `07b80575ecc5fe820ddaad6e1dd0df9256249be3e6520181571a2dab568b6ffc`。
- 组件SRAM输入145815B、可写145787B，非SRAM代码/RO184286/184422B；厂商对象、堆、
  padding、任务栈、EM另算。公共worker入口48B，after wrapper32B；所选held交付前沿
  entry144/after176B，public poll176/208B，after rearm96B/cancel64B是另外的顺序分支，
  不相加。OPEN2736/构造2912B仅所选驻留，不是整个Host/ROM/IRQ/异常的峰值上界。

软件索引/精确命令/源码/ELF/map/固件/测试和原工具失败位于
`artifacts/ws63-audio/due-after-source-evidence-20261105-r1/`，receipt记录实际本地源码
commit。提交时该候选尚未上板。正式工具依旧由tools/ws63_audio/README.txt说明；
build/test/离线分析不烧录，serial_flash/control_campaign仍是明确的设备操作入口。
下一步两板交换角色、完整观察45秒，分账入口/源后尝试、实际正式RX/消费、丢帧/迟到、
新成本、TX退休/UNCONFIRMED与停止回收。不能放宽期限或把观测完整性当业务质量。
可靠全Host/IRQ/FIFO响应、时钟误差、实际全池租约、多SDU供给、安全/恢复/普通SLE、
业务AUTO/正常在线更新和M0～M5仍未完成，goal ACTIVE。

### 组合候选硬件结果：接入真实触发，质量仍未通过

源码 `fc4e97b2c50ece8b7604cb20b54334ecb7c6f242`，上文两份精确SDK镜像。先G305/T301，
再G301/T305，完整观察45.175986s / 45.186512s；配置源窗口3s，T跟随正常STOP有额外
3/4个提交，不是45s持续发送。四次烧录/复位退出0后才开始采集。仍为48k/LE24/mono、
1440B/10ms、双向PSK4M加密；不是stereo5ms/30ms验收或原320/640档的完整回归。

| 角色/板 | TX提交 | 正式RX | 有效消费 | 补零 | native RX错误 | r1 dispatch迟到 | entry/after runs | after wake刷新请求 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G305 | 300 | 296 | 290 | 4 | 3 | 2 | 290/7 | 7 |
| T301 | 304 | 293 | 288 | 7 | 7 | 0 | 293/0 | 0 |
| G301 | 300 | 294 | 288 | 5 | 5 | 1 | 277/17 | 17 |
| T305 | 303 | 299 | 295 | 1 | 1 | 0 | 32/213 | 213 |

- 入口892次＋源后237次等于private checks1129，deferred/errors都0；private delivered1128/
  late1，另外正常路径交付54、迟到2，正式1182。private结果是两处的聚合，未逐帧保存
  pass标签，不能把237个runs/rearms写成237份对端正式成功交付。T301源后未触发，明确
  unexercised；首次对齐等待/错误恢复的分支仍只有模型覆盖。
- rearm计数是arm_stream_deadline返回OK的绝对wake刷新请求，可能为同目标幂等；不是
  uapi_timer_start次数。cancel计数也包括原本已inactive的幂等成功。硬件arm/stop/token仍
  由原native deadline账记录；这些计数不能代替生命周期或交付证据。
- 四端phy/business/kernel/runtime观测完整性通过，2644次PHY/槽读回mismatch0。v3三层
  RX/TX持有界继续known0/UNKNOWN，proofs/selected/execute0；本轮不执行已知界的峰值
  计算，也不证明业务AUTO/正常更新或未来响应。
- 1207份TX提交=装载=安全返回=Host collected，全部UNCONFIRMED，不作为空口成功/失败。
  正式1182和有效消费1161之间的21份由正常STOP的cancel_after对账；补零17不计成功。
  四端正常TERM_RX或TERM/ACK、STOP/RELEASE、所列native/RX/TXPD/buffer/public池0、
  credit2，原始control仍退出1/pass=false（1440B legacy aggregate未实现）。G严格periodic
  质量分支false；不能以完整性或安全回收把总体FAIL改为通过。
- endpoint bad/duplicate/ISR为0，16份正式回调CRC见证与重建值一致，不是16份独立原始
  全载荷捕获。native错误独立保留，不能将RXPD状态位套用TXPLD_FLUSH或未经证据命名
  CRC/MIC；各端error_or分别0x8081、0xa0c9、0x8089、0xa080。
- 1207个源job都完成、overrun0，最大2711us；Host callback采样最大2759us。after pass
  max2507us、wrapper bracket max2577us包含抢占和应用工作，不是纯CPU/未来上界，
  更不能据该max给单帧r1结果分类。已记录各阶段栈水位overflow0，最高3700/8192B；
  只满足当前7KiB工程余量策略，不构成所有安全/故障/IRQ路径的完整峰值。
- 消费calibrated0、physical_bound_verified=false；本轮没有GPIO/LA E2E、加密负例、
  受控异常/软件重启/自动恢复、完整普通SLE、5ms多SDU或长测。原M0～M5继续未完成。

剩余三次真实失败没有以平均指标隐藏：

| 板/group | 总late相对delivery/us | 可解释的局部现场（均非纯CPU） |
|---|---:|---|
| G305/253 | 2156 | 精确due firing：timer本身377，fire→enqueue78，enqueue→Host98，Host→失败1603；选中区间Host1055、BT241、Idle295、relay77、SWT129、FRW188、tcpip126、未解析45 |
| G305/315 | 2519 | 无精确due firing，禁止补造timer分区；前post跨due1832是重叠量，不能再加到总数；选中Host1840、BT231、SWT122、FRW186、relay102、未解析38 |
| G301/314 | 2394 | 无精确due firing；前post跨due683也是重叠量；选中Host1734、BT214、SWT123、FRW177、relay106、未解析40 |

后两条发生在本板标称源3s结束后的约6.3/6.1ms，但缺少当时精确STOP状态快照，不能
据此断言是已停止流的预期取消，也不能从原质量指标中排除。任务区间包含IRQ/context，
没有把Host区间全归给PCM计算或把tcpip/FRW删掉来过关。

原始campaign与同名前缀正式JSON为control-due-after-source-g305/g301-20261105-r1。
便捷聚合due-after-source-hardware-summary-20261105-r1.json不是验收器。精确命令、
原始UART、固件/软件索引链、源码提交及独立分析固定于
due-after-source-hardware-evidence-20261105-r1/index.json和receipt。当前此两轮均正常
结束；G301/T305保留该镜像，无本轮采集运行。

下一步先用同一PCM/安全/时序/内容/生命周期校验，仅关闭可选高频task-switch诊断做
独立对照，量化观测本身是否影响；不得把去除正常协议守卫或放宽期限当优化。native
RX原始状态另线核对，既有历史0x8081/0xa080记录继续参考，避免重复取库。若仍有未解释
区间，已只读核对本机OsIntHandle/weak consume hooks实际ELF，但它们不覆盖全部异常
入口/IRQ排除时间，也未证明外部hook空闲；没有注册/覆盖hook或修改kernel。证据为
due-after-source-next-context-static-20261105-r1.json，不是新IRQ测量或修复。

### 可选任务切换观测开／关对照：未闭合剩余预算

2026-11-05，组件源码仍为`fc4e97b2c50ece8b7604cb20b54334ecb7c6f242`。
`build-due-after-source-no-switch-node{1,2}-20261105-r1`均已串行构建；各245份C/H
与原候选逐字节相同。manifest除文件哈希／Git记录外唯一声明差异是
`pcm_schedule_trace_version:1→0`。实际bin无SCHEDULE_SCOPE且仍有DUE_AFTER_SOURCE。
kernel-context／relay／r1／source-job观测及全部协议、内容、安全、期限和生命周期守卫
保留；这不是零探针的生产构建，也没有修改kernel hook、Host／relay优先级或无线参数。

两份signed SHA256分别为：
`cc58ad3e90d12a8b6adf9f2d7bc285f1023c785225a8798ddd2f76c0be6d7a2d`、
`193d95e67ff9b45713a3bb3c1778b7afe6314130e23a3fc9bf4db9f9fe365e88`。
manifest514/514、452/452匹配。四次烧录／复位返回0后，先G301/T305再G305/T301，
源均3s，完整观察45.003790438／45.188073508s；原control仍FAIL/exit1，未改验收器。
保持1440B/10ms/mono、双向PSK4M加密、14/13、A8/R6、250us源相位、2ms grace、
60ms sink和两credit；不是最终stereo5ms/30ms配置。

| 实际角色 | TX提交 | 正式RX | 有效消费 | 补零 | native RX错误 | r1迟到 | entry／after runs |
|---|---:|---:|---:|---:|---:|---:|---:|
| G301 | 300 | 297 | 291 | 3 | 3 | 1 | 294／3 |
| T305 | 304 | 300 | 295 | 0 | 0 | 0 | 298／2 |
| G305 | 300 | 296 | 291 | 3 | 5 | 0 | 289／7 |
| T301 | 304 | 294 | 289 | 6 | 7 | 0 | 293／1 |

- 1174次入口＋13次源后＝1187 private checks，deferred/errors/late0，private有效1187；
  这是合计结果，不提供逐帧pass归属。13次rearm均为成功刷新请求，仍可能幂等，不当作
  13个物理timer重启或13次成功消费。唯一r1迟到来自另一正常periodic路径，未从统计中删除。
- 正式1187／有效消费1166，差额21由正常STOP后的cancel_after对账。G各另有1次公开
  READY/state拒绝，G301周期过期1／取消1，G305周期取消1；原严格layered分支false保留，
  不把bad0改写成所有帧均按期交付。12次补零不是成功消费，native错误数也不是丢包数。
  四端bad／duplicate／ISR为0，16个正式回调全帧CRC与独立重建匹配；不是原始全payload捕获。
- 1208个TX提交＝programmed＝returned＝collected，credit2，结果全部UNCONFIRMED。
  四端正常TERM_RX或TERM/ACK、STOP／RELEASE；所列native／TXPD／buffer／RX／public池
  均0。没有借发送成功判断安全退休，也未将正常一轮回收扩大为异常或跨轮验收。
- 四端phy／business／kernel／runtime完整性均通过，2644次PHY／slot读回mismatch0。
  无SCHEDULE记录时只分析保留的kernel快照，不虚构任务区间。v3业务review依然known0、
  UNKNOWN、proofs/selected/execute0，未将观测完整性变成SERVICE、资源租约或AUTO许可。
- 1208个source job都完成、3ms overrun0，最大2554us；完整Host callback最大3240us，
  两个起点不同，不能用前者覆盖后者或把其中抢占当纯CPU成本。源后pass最大1822us、
  wrapper bracket最大2284us，都只是本轮观测跨度，不是未来响应上界。
- 静态组件SRAM输入142847B、可写142819B，分别比开关开启时少2968B；非SRAM代码／RO
  node1/2为181838/181974B。厂商对象、padding、动态堆、任务栈、EM另算，不称全机RAM。
  所选OPEN2736／构造2912B不变；阶段水位均overflow0，最高3508/8192B，只满足本轮
  7KiB工程余量政策，不能证明所有IRQ、安全、恢复和异常路径的上界。

唯一r1失败为G301 group315：due→检查2154us，超过原2ms期限154us。缺少精确同due
firing，不能补造timer/relay分区；enqueue→Host68us、Host→检查647us，前post跨due
1315us为重叠量，不能再相加。发生于本板source origin后3,005,884us，但没有那一刻的
精确STOP状态，不能以“源已结束”排除该失败。继续保留native原始error_or：G301和G305
均0x8081，T305为0，T301为0xa0c9；不将其位号命名为CRC/MIC或TXPLD_FLUSH。

此前开启switch观测的两轮为3次r1迟到／16个native错误／17次补零，本次为1／15／12。
每映射只有一轮，次序不同、无随机化且未控制全部射频干扰，移除观测也改变代码／内存
布局；不能据此量化单次探针CPU成本、证明质量改善或宣称其为主要根因。关闭后仍能
复现迟到和错误，故“只关闭switch trace就解决完整预算”的解释不成立。两组原FAIL均保留。

原始run前缀`control-due-after-source-no-switch-g301/g305-20261105-r1`，独立报告同前缀
`.phy/.business-review/.kernel-context/.runtime-budget.json`；冻结索引、精确设备命令、
参考哈希、堆栈审计和源快照见`due-after-source-no-switch-evidence-20261105-r1/`。
历史manifest的command仅是SDK子命令，完整driver复现命令在补充JSON中明确标为按实际
执行转录，未冒充原始argv。工具提交`edcf08b7`已让未来构建自动记录driver-command.json
及manifest.driver_command，本批固件生成于该修正之前，不倒改旧manifest或索引。

本轮没有新的外部时钟校准／LA测量，消费calibrated=0、physical_bound_verified=false；
不判30ms或100ms通过。没有本配置的长测、软件重启循环、异常回收／自动恢复、安全
负面或完整普通SLE回归。当前G305=node1／T301=node2，已正常结束，无本轮采集运行。
下一步继续原生RX原因与完整响应／安全资源持有、正常业务初选／更新／确认／回退，
不靠扩大槽、队列或播放缓存掩盖失败。目标及M0～M5保持ACTIVE。

## 此前入口priority v1及单处对照（保留历史结果）

2c18fbb0 priority v1已两映射实测，G迟到12/10、正式286/300和291/300，未改善原质量，
原FAIL保留；1191次路径与资源0/credit2只证实执行/正常回收。该候选仍隔离，详见
[held-rx-priority.md](held-rx-priority.md)硬件节；后续须覆盖工作期间跨due及完整响应。

最新候选见[held-rx-priority.md](held-rx-priority.md)：将已持有due SDU放在新RX排空和TX
完成之前，复用同一native生命周期并明确RX预算0，随后仍走正式Host回调与常规完整poll。
原2ms期限/缓存/RF保持；222/223模型通过，硬件另记，不以此授予完整响应界或AUTO。

## 2026-11-05 入口优先候选：软件验证

前序b588003a，复用已有RX发布通知和完整几何预算，不重新实现参考控制器排表。
be5905fc的三轮仍有G dispatch late5/5/1；tail候选三轮G runs均0。
本候选将一次已经到期的held RX正常处理放在所属Host回调入口，减少SSAP／LLCP等
控制前缀等待；它不是完整IRQ／全局FIFO响应界，也不是业务AUTO或正常在线更新。

- 构建原relay完整命令增加`--pcm-due-service --pcm-due-service-stage entry`。
  未给stage时仍选择历史tail对照；未启用due-service时不编入额外处理。
  两端manifest／campaign必须同stage，entry必须匹配本轮RX通知版本。
- 只有attached、stage8、STREAMING、所属任务、无STOP／fault／busy／callback重入
  才查询。一次正常channel poll后走正常Host/core poll，保留parent、sync、退休、
  STOP／RELEASE与实时鉴权检查，不调用裸periodic RX，不在ISR投递应用。
- entry不重装timer：第一次源相位可能尚未从旧trace origin完成对齐；同一callback
  后面的正常endpoint poll仍独占对齐、生成、停止及绝对source/RX/playout重装。
  tail原有重装行为保留，两个模式不会在同一callback重复调用helper。
- 新增确定性反例：查询期间目标由未来变为到期，原判断使用查询前时间而漏处理。
  `host-due-entry-20261105-r2`仅public_pcm_due_entry断言失败，完整保留。
  entry现使用查询后的新TCXO决定，0／倒退拒绝；耗时仍从查询前计，模型100us
  查询＋150us正常路径累计250us。此反例不是旧硬件失败的根因证明。
- quiet DUE_SERVICE明确stage1。工具严格区分旧tail记录，计数是运行次数，不能
  计作有效交付；空分支不算已触发。链接检查入口在bulk polls前、正常channel/core
  保留、helper无rearm且正常endpoint仍有rearm。

默认212／212、大池213／213 ASan＋UBSan；276证据工具、11栈工具通过。
模型fake session为320B，仅证明顺序／上下文／所有权；不把它与其它secure1440
backend模型拼成硬件结果。8份历史runtime报告除工具SHA外完全相同，包括原FAIL。
SDK初次链接审计错误地要求正式service-channel未编入的standalone IOB poll，原拒绝
保留；现仅此controller调用可选，SSAP／LLCP及helper正常channel/core仍强制校验。

node1 r3／node2 r2串行SDK构建通过，各232份C/H均与本候选一致。signed SHA256为
`006ca046be3dcb53d931c407f0ee5b6419cbd95e0f334829917a52b03aa79107`／
`ff9abab98764a912f46032a09260ec526d65b93430677cbfdd7cfa181aeab281`。
组件SRAM输入131927B／RW131899B（相对RX通知基线+72B）；所选OPEN2720／构造2880B，
entry channel736／public512B，正常rearm含outlined SP未知，保留null，不机械相加。
这些不是厂商整体RAM或完整Host峰值，ROM／间接调用／上下文仍分列未知。
两份manifest核434／433项全部匹配。源码／ELF／map／签名固件／
原失败／软件结果与精确命令将冻结到`artifacts/ws63-audio/due-entry-evidence-20261105-r1/`。
提交时未做本候选硬件验收。源job3ms、r1 grace2ms、RF14/13槽、A8/R6、60ms缓存、
priority25/11和credit2均保持；新增Host成本必须由真实source exit计入。
下一步两物理映射比较正式回调、消费／缺失、entry实际触发、全部源job和清理，
再推进跨组资源、多SDU、真实业务初选及正常更新；M0～M5和stereo5ms／30ms未完成。

## 历史tail候选（以下保持原验证范围）

2026-11-05，前序cdef2973。完整时隙预算／生产AUTO／M0～M5继续ACTIVE。
几何已执行，不重做3322／3372排表；本次补Host执行期间到期任务的处理，不能将其
当作最终服务上界、5ms/stereo能力或完整运行切换。

## 依据与实现

实测group135/235的RX due在前一Host回调期间经过，timer却在due后1772/1941us才
重装；再次IRQ／relay／Host处理后变成2496/2679us，超原2ms期限。详
[relay-service-budget.md](relay-service-budget.md)。此前fire→enqueue约1.4ms的失败
继续保留，不声称本次已证明全部相同根因。

隔离`--pcm-due-service`要求原relay/source/service完整候选：

1. `audio_control.c`在真实源submissions flush之后调用一次endpoint服务入口。
2. 仅所属Host、无busy／callback重入、STREAMING且无已请求停止／fault时查询原通道
   最早RX交付时刻。未到期或无帧直接返回，不改变无线参数／源相位。
3. 已到期则执行一次原`audio_service_session_channel_poll`和`audio_ws63_host_poll`。
   父连接、失步／超时、STOP／RELEASE、原生退休、session鉴权和core故障检查保留，
   不直接调用周期RX函数绕过通道。
4. 保留原due／hard deadline、过期／缺失语义及正式任务回调，原arm函数重算绝对
   最早source／RX／playout；状态已停止则取消。不重复生成／提交，无循环追赶。
5. 有界checks/runs/busy/errors/max_us静止后报告；runs只是尝试，不能算成功帧。

额外处理增加当前callback成本，源job3ms仍按真实退出计算，不放宽门槛。
不增加credit／queue、不延长r1或60ms缓存，默认固件不启用。不保证复活已过期帧，
不自动解决native坏包、late push或全部失步。

## 软件验证

- 默认211／211、大池212／212 ASan＋UBSan；新增实际endpoint/core模型覆盖任务／ISR／
  callback重入、未来due、空队列不循环、正式RX、STOP不重装、安全／stale错误、BUSY
  和绝对rearm。fixture为320B fake session service，仅证明控制／所有权；secure1440
  periodic已有独立integration，不能把两者拼成硬件验收。
- 272证据工具、11栈工具通过，新模式bool必须双端一致。链接检查实际flush之后
  走正常通道→公开poll→rearm，没有源重试或直接周期RX绕过。
- node1 r2/node2 r1 SDK通过，清单431/432 SHA匹配，各232份C/H与工作区一致。
  signed：3f51294b1657053490e618d589c3b29238429dd239b9c5d7db7c4f619a0b68c3、
  5f21f9e747210e5f783e01f07e57a805eff0f4dee857c0e42a4cb4957f556de8。
- 组件SRAM输入131915／RW131887B，比relay增加72B计数／报告副本；非SRAM代码／RO
  166135／166267B。OPEN2720／构造2880保持；分开tail frontier：channel736、public512、
  rearm448B，不相加，不包含全部厂商栈／ROM／上下文。
- 保留host r1错误使用隔离profile的fixture编译失败，修正测试配置；生产profile守卫未删。
  SDK r1证据器误解最后函数后的format数据，按入口可达CFG严格过滤后r2通过；补真实
  call拒绝与return后data反例，不忽略可达错误。

软件提交时尚未烧录本候选。完整命令、冻结源码、失败／成功产物和基线硬件日志见
`artifacts/ws63-audio/due-service-evidence-20261105-r1/`。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*evidence.py'
```

原完整relay构建命令增加`--pcm-due-service`。设备步骤仍由serial_flash／control_campaign
明确烧录／复位。离线wake_budget_evidence读取原UART/manifest/PHY，分列due_service、
r1_failures及正式质量；空trace／runs0未触发，不填SERVICE证明。
下一步同G305/T301对照并交换角色，保留源／RX期限、资源及全部原FAIL；之后继续真实
业务planner、跨组持有／多SDU和正常更新，不停留在诊断候选。

## dbb85283 三轮硬件：未解决G侧预算

同一对签名映像，加密1440B／10ms单声道、14/13槽、A8/R6、60ms缓存，源3s；
不是最终stereo5ms。run前缀`control-due-service-`，依次g305-20261105-r1、
g305-20261105-r2、g301-20261105-r1，观察45.172818754／45.164575105／45.005007082s。

| 实际映射／轮次 | 正式RX G/T | 消费 G/T | 补零 G/T | native错误描述符 G/T | r1 dispatch迟到 G/T | late push G/T | tail次数 G/T |
|---|---|---|---|---|---|---|---|
| G305/T301 r1 | 290/290 | 284/287 | 9/10 | 8/10 | 1/0 | 1/0 | 0/5 |
| G305/T301 r2 | 292/294 | 286/291 | 8/6 | 5/6 | 3/0 | 1/0 | 0/5 |
| G301/T305 r1 | 290/300 | 284/297 | 9/0 | 4/0 | 5/0 | 1/0 | 0/1 |

1816源attempt全部对账，source job最大2935us／overrun0；T完整callback最大3153us
（可在source due前进入），不能漏出整个Host预算。11次tail最大1718us，均在T；G
从未进入新增分支，不能把迟到数波动解释成G修复。G301 failures6／raw4／omitted2
保留，不伪造其余现场。T空failure trace不算错误分支验收。

各端有效PCM的bad／duplicate／reorder／公开溢出0，独立1440B observer各有4份正式
回调CRC见证；G的layered formal_content_clean复合判据仍FALSE，不用bad0覆盖LOST／
拒绝。原control aggregate仍FAIL，单独observer完整性TRUE不是质量通过。TX仍
UNCONFIRMED，补零不是有效交付，native错误描述符也不直接当业务丢失数。

六端STOP/RELEASE正式result0、TERM/ACK配对；TX submitted/programmed/returned/
collected分别300/305、300/306、300/305相等，所列native／TXPD／buffer／queue／公开
pool最终0、credit2；Host峰3208/8192无越界。仅三次短测，没有无复位重启、故障恢复、
安全负面、普通SLE完整回归、长测或外部校准端到端验收。

前两轮四条dispatch raw均fire时task1／priority0，relay25、Host11；wait在fire前开始、
返回TIMEOUT，可能fire时已由tick超时变ready。以下只是同板采样区间相加，共享bit
不能证明通知唤醒，也不能把notify返回→wait返回叫作纯scheduler等待：

| G group | timer late | fire→notify | notify span | notify返回→wait返回 | wait返回→enqueue | enqueue→Host | Host→failure | 总计 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 134 r1 | 63 | 19 | 22 | 616 | 20 | 808 | 453 | 2001us |
| 92 r2 | 133 | 16 | 15 | 1254 | 21 | 106 | 462 | 2007us |
| 242 r2 | 235 | 16 | 23 | 1262 | 20 | 127 | 457 | 2140us |
| 288 r2 | 251 | 18 | 22 | 1376 | 15 | 123 | 490 | 2295us |

原ordered_partition=false保留，不将TIMEOUT改OK。task1名称、嵌套IRQ及完整运行者
未核实，priority0只是fire瞬间观测，不证明整个区间由它占用；不盲调relay或共享Host。

入口继续作为隔离对照，**不推广为生产支持／完整预算通过**。下一步补真实RX入队后
有界任务唤醒（目前靠其它事件／fallback），保留copy→publish→release所有权；再处理
整个Host干扰／响应时间、父相位／期限和native坏包。跨组FT/credit、多SDU、业务初选／
正常更新、30ms外测和M0～M5仍未完成，不因几何可行授予PROOF_ALL。
冻结日志、固件哈希、工具和命令见`artifacts/ws63-audio/due-service-hardware-evidence-20261105-r1/`。

## dabc638c入口候选三轮硬件：仍未满足完整服务预算

两份上列signed映像，RX发布通知保持；源3s、完整观察45.145654630／45.162062826／
45.191235298s。run前缀`control-due-entry-`，后缀依次g305-20261105-r1、g305-20261105-r2、
g301-20261105-r1。无线14/13槽、A8/R6、250us源相位、2ms grace、60ms sink、两credit
及priority25/11未改。仍是加密1440B/10ms单声道中间诊断，不是最终stereo5ms。

| G/T物理映射 | 正式回调 G/T | 实际消费 G/T | 补零 G/T | native错误 G/T | dispatch迟到 G/T | late push G/T | entry runs G/T |
|---|---|---|---|---|---|---|---|
| G305/T301 r1 | 297/299 | 291/294 | 3/1 | 1/1 | 2/0 | 0/0 | 299/299 |
| G305/T301 r2 | 296/297 | 290/292 | 4/3 | 2/3 | 2/0 | 1/0 | 297/297 |
| G301/T305 r1 | 295/300 | 289/296 | 4/0 | 4/0 | 0/0 | 0/0 | 289/300 |

1781次entry均明确stage1，最大观察跨度1892us；1813次源attempt全部归属真实Host
post，最大due→exit2599us、3ms overrun0。1802次RX发布＝通知。它们是有限观测，
不是未来界或成功消费数；G301无dispatch迟到不能覆盖其4个native错误／4次补零。
六端bad／duplicate／reordered／公开overflow均0，每端四帧独立CRC witness匹配。
这些内容计数不能替代原layered composite：G三轮仍false，交换轮仅periodic取消1帧
已使其严格无取消条件不成立；其它轮另有late分支。原工具和判据没有修改。

六端正常STOP／RELEASE result0；T TERM/ACK与G TERM_RX成对。所列native／TXPD／
buffer／队列／公开pool均0、credit2，submitted=programmed=returned=collected。
正式回调→消费差额分别6/5、6/5、6/4，均记录为停止后的公开cancel_after，不算消费。
Host阶段峰最高3668/8192B，overflow0；只限本轮正常路径，不是安全／恢复的完整上界。

G305四次精确同due现场（group141/292、144/295）仍在目标后2007～2171us检查失败。
timer late188～272us，fire→enqueue1445～1564us，enqueue→Host117～132us，
Host入口→失败检查226～256us；notify本身13～21us。fire均为task1/priority0，
EventRead返回TIMEOUT。停流读到的task1为Swt_Task，但这不证明完整期间都运行它，
也不能证明EventWrite失效：超时可能已将任务置为ready，EventRead的实测括号不是
内核pend区间。原ordered_partition=false保持，未把采样片段称成纯调度延迟或根因。
重复轮另有group15在Host接入时已晚2555us，单列late push，不归因入口查询旧时钟。

三次原control均unsupported/FAIL、进程exit1；离线runtime为true／false／true，
中间false包含真实rx_targets失败，未修验收器让它通过。TX全部UNCONFIRMED，
physical_bound_verified=false，无外部时延测量，不能判30ms／100ms或99.9%通过。
没有长测、异常重启／恢复、安全负面或完整SLE回归。最终已装G301=node1、T305=node2，
正常静止；本轮没有改外设／GPIO／LA。

冻结源码提交、固件哈希、四次烧录、三次原UART／原FAIL、独立报告和精确命令：
`artifacts/ws63-audio/due-entry-hardware-evidence-20261105-r1/`。
复用前节serial_flash／control_campaign命令，build改为node1-r3／node2-r2两个目录，
然后`phy_evidence.py RUN`和`wake_budget_evidence.py RUN --phy PHY_JSON`分别输出新报告。
这些工具的烧录／复位副作用和纯离线边界见正式README；不运行新并行栈。

下一步为真实timer/IRQ／relay／全局Host FIFO干扰与跨组资源持有预算，并将已有业务
query／组合预算接入同一候选快照和正式事务。IOB成员运行参数更新仍只有wire编解码基础，
必须补对端接受、instant生效、双向容量/PHY/NSE同步更新、完成回读和失败回退。
不以更多固定表、提高队列/credit、延长期限或一次无迟到样本替代这些执行工作。
3322/3372同等完整机制、生产AUTO和M0～M5保持ACTIVE／未完成。
