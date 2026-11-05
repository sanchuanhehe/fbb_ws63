# 已到期RX的有界Host服务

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
