# 完整 SDU 收集、实际组绑定与 r1 任务交付

2026-11-04，源码前基线 `9780bb14281b412d9126570b98fc397ac970ba05`。
本阶段属于 ACTIVE P0/P1；业务驱动实际 AUTO、运行中更新及 M0～M5 未完成。

## 本机接入与参考边界

复用 `hi3322-reference.md`、`radio-slot-budget.md`、`business-slot-budget.md`
及 `tx-sdu-collection.md` 的已核对证据，不重新套用参考芯片的私有字段。
编码帧/PCM 时长、SDU 周期、无线组/组内机会、收集与接收交付、播放缓存分开建模。
Hi3322/3372 表项不是 WS63 ABI，也不构成芯片实测或通用 airtime 公式。

前一轮真实日志已经证明，在原 A=R=0 与当前生成相位下，完整 SDU 接受位于目标组前，
而 Host RX 抵达晚于原 r1；单纯打开 timed RX 会把已有缺口隐藏成新丢包。
这次把模型接到实际服务，但仅准入一个显式、隔离的条件时间实验：

| 参数 | 本次配置与范围 |
|---|---|
| PCM | 加密 48kHz/24bit LE **单声道**，1440B/10ms，双向 |
| 无线 | 保留 PSK4M/MCS10、first1 的 14/13 ticks、event27、G80 ticks |
| 收集/交付 | 协商 A=8000us、R=6000us，N=F=BN=FT=NSE=1 |
| 源准备 | 初次由真实无线组和任务时钟决定，收集开口 latest+2000us；之后绝对 10ms 周期 |
| 装载保护 | 发布完整 SDU 必须在开口后且不晚于 min(组 earliest−1000us，下次开口 earliest) |
| 接收 | 完整 SDU 持有到 r1 latest；+2000us 为本地任务迟交付保护期限 |
| 播放 | 原 60ms 数字 sink 缓存，原计划+100ms 提交期限不变 |
| 时间质量 | offset-only，包含粗相位/读数窗口；**物理误差界未验证** |

A/R 是协议服务时间，未把 RF anchor 平移 8ms。实际 RF 几何继续走统一预算、父连接
相位/容量和发布前复核；translate 模型核对 RF start 未变。该实验不声明新能力，不能
作为 5ms/1440B stereo、30ms 时延、已校准同步或标准完整执行通过。

## 实现与所有权

- `core/audio_iob_collect.c` 从接受 wire、G counter 和真实时钟样本算不可变窗口，
  当前及随后最多两组搜索；开口严格、截止包含。超过当前合法窗口返回 TIMEOUT，
  不把该 SDU 悄悄改派下一组。失败不发布部分输出。
- `platform/ws63_service_timing.c` 是通道拥有的固定工作区，busy guard/代次隔离；
  无载荷池、无新 credit。读取真实原生 counter 和 fresh LLCP/task clock，不能假设
  原生 head 总在已发生的组，所以源初选按实际绝对 due 选择，而不是机械 head+1。
- `ws63_native_tx_submit_window` 在既有 IRQ 排除/安全/所有权内复制完整单 PDU，
  复制后与实际 QUEUED 发布后均复核同一窗口。失败在底层尚未观察节点前撤回；
  不欠 accepted/completion/credit。保留原 generated/deadline/ticket 和结果语义。
- `ws63_service_channel` 用真实 accepted instant+counter 映射 RX 的 r1，复用既有
  12 槽装配池，任务 `poll_timed` 交付；查询最早 r1 参与 endpoint 绝对定时器仲裁。
  STOP/故障继续原生静止及资源清理，没有 ISR 应用回调或新逐帧堆分配。
- 默认没有 `WS63_AUDIO_PCM_SERVICE_TIMING`，仍为 A=R=0、旧 FIFO、旧相位与 LOCAL RX。
  定时实验仅构建选中；其他 A/R、不匹配配置、分片/多 SDU 仍显式拒绝。

## 观测不能混作一层

前四个 TX 的 SERVICE_T_CAPTURE/REFERENCE/WINDOW、TX_ACCEPT、TX_COLLECT、TX_STARTUP
按 native owner、公开 stream generation、ticket 和实际 wire counter 关联。
origin 单独 kind=1，不用之后的诊断查询覆盖初次源 origin。

RX_TASK_WINDOW 是实际用于装配的条件转换；RX_R1_SAMPLE 是装配任务进入其私有 Host
交付回调前的读数，**不是公开应用回调的精确入口，也不是数字消费或跨端时延**。
既有 SAMPLE 是公开应用接收并校验后的本地读数，按 stream+SDU 序号另行关联；
其 CRC/内容由原 PCM 观察器独立验证。RX fence epoch 与 OPEN epoch 分开，不能碰巧
同为 1 就当作相同语义。只输出固定少量元数据，静止后打印，不逐帧打印 PCM。

`service_timing_evidence.py` 独立从原始 capture/reference 重算窗口和严格接受边界，
核对实际编程 counter、源绝对计划、Host r1 及后续正式回调读数；同时保留 rejection、
late/incomplete/clock error。结果 `full_acceptance=false`。旧 control FAIL、TX
UNCONFIRMED、正式回调/按时消费/资源退休分别报告，不能用窄观察修改总验收。

## 软件验证与复现

- ASan+UBSan：`host-service-timing-20261104-r5` 200/200；
  `host-service-timing-pool-20261104-r3` 201/201。原生窗口边界、发布后过期撤回、
  stale/代次/回绕、真实服务 OPEN/START/定时持有/查询、时钟失败均有模型。
  厂商时钟/EM/RF 为模型边界，不算硬件验收。
- Python 工具：`service-timing-tools-20261104-r2.log` 135 项通过；六份旧硬件 JSON
  重放完全相同，见 `service-timing-legacy-replays-20261104-r2.json`。
- SDK node1 `build-service-timing-node1-20261104-r4`：414/414 哈希；
  node2 `build-service-timing-node2-20261104-r1`：416/416；
  不启用新模式基线 `build-service-timing-baseline-node1-20261104-r1`：473/473。
  第一端 r1/r2/r3 被旧 marker/直接调用路径审计拒绝的产物原样保留，未烧录；
  修正为显式新策略检查，并额外验证新模块真实调用边，而非跳过检查。
- node1 signed SHA256 `8469fb4283c1696e8f5fc8bcd465c4e26bbe0575b914a4c38dc13c6fbee68214`；
  node2 `934739167d5854fb85fa90c39c0817da6012ec5e04891a0e725f745c8bc8d653`。
- 静态 SRAM 输入127578B、可写127550B，排除厂商/堆/任务栈/EM/对齐填充；
  非 SRAM code/RO node1 156256B、node2 156386B，不能混作 RAM。
  OPEN2720B、构造2880B；native publication96B/channel304B，copy112B/channel320B。
  collect select224→at272 仍有深层投影调用，入口帧不能当完整峰值。
  `stack-service-timing-node1/2-20261104-r1` 保留真实调用地址、额外 SP 调整、
  tail frame、compiler `.su` 与未知 ROM/dispatch/IRQ 开销；硬件水位待测。

上述路径均在 `artifacts/ws63-audio/`，源码提交收据见
`service-timing-evidence-20261104-r1/`。两板测试在软件提交后另行记录，不挪用前轮。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_phy_evidence test_pcm_observation_evidence test_rx_identity_evidence test_tx_acceptance_evidence test_service_timing_evidence test_stack_audit
```

SDK 普通正式 PCM 构建命令及依赖不变，完整候选选项在两份 manifest 中，新增：
`--pcm-service-timing --pcm-tx-checked-copy --pcm-1440-first-margin-ticks 1`。
仅 single3s/checked-copy/secure/PSK4M/1440/session 准入，禁 fault/reuse/GPIO fixture。
构建仅写 artifacts，不烧录；`control_campaign.py` 会 nRESET/自动运行，只有在两板
空闲及选择性本地提交之后执行。离线 `phy_evidence.py RUN > NEW.json` 只读原始
campaign/UART，新增 service_timing_pair_observed，不覆盖 control-result。

下一阶段仍需：两角色真实条件定时与回收、时钟误差及外部测量、多 SDU/flush/RX
服务、业务初选器生产接入与正常协议更新/回退；安全/异常恢复/SLE/长测和原 M0～M5
门槛不放宽。

## 9f868d41 条件定时真机：两角色失败结果保留

实际源码9f868d41136f413274c13ef2dc83056881946b1b，两份signed哈希与上表一致。
G305/T301与G301/T305分别完整观察45.171/45.156s，请求3s源，实际T源均提交307次，
不能把整段观察称为45s持续PCM，也不能将提交与空口或正式应用交付混同。

| 映射/本端 | native尝试/接受/拒绝 | 正式回调/有效消费/补零 | 条件r1 late/rejected_late | 应用结束 |
|---|---:|---:|---:|---|
| G305 | 300/287/13 | 254/248/45 | 45/0 | TIMEOUT(-8) |
| T301 | 307/307/0 | 282/280/17 | 1/0 | 0 |
| G301 | 300/284/16 | 256/251/42 | 39/2 | TIMEOUT(-8) |
| T305 | 307/306/1 | 282/280/18 | 1/0 | 0 |

四端应用报告bad/duplicate=0，公开late/duplicate/reordered/overflow=0；native错误
描述符依次3/4/6/1，不能直接等同r1迟交付或给每个缺帧归因。T各四帧由既有PCM
观察器独立校验；G故障短报告未保留完整TRACE/SAMPLE/初始SOURCE_ORIGIN，独立全链
观察失败，不能把应用bad=0写成所有字节已经独立核验。新工具只在failed_capture
保留G的部分原始见证，原正常epoch拒绝及总FAIL完全不变。

两映射的T端首次四帧实际counter/收集/发布/源绝对计划/r1/后续正式回调观察匹配，
但quality_without_rejection=false，全轮依然未通过。G首次五个原始时钟点/窗口及
目标发布绑定也匹配，整体缺失元数据/迟交付保留。四条任务dispatch−条件due分别：
G305[2231,1870,1461,1574]us，T301[1533,1578,1651,1580]，
G301[2263,1857,1790,1605]，T305[1542,1659,1681,1597]；是本地名义读数，
不是空口时延或经物理校准的端到端值。G timer ISR late_max1261/1588us，
T545/1219us；不能把这些不配对的极值相减当作bridge或Host排队时延。

每端native ledger submitted=programmed=returned=collected，分别287/307/284/306，
free2、queued/inflight/done0；列出的公开池0/credit2，原生RX used0、TXPD/buffers0。
所有TX结果仍UNCONFIRMED，不解码WS63 bit13。每轮T真实TERM queued1/ACK1，G收到TERM1，
term_failed0。G STOP(op4)完成result0，但随后RELEASE(op5)事件type3/result-8；
之后故障控制退休/parked，不是正常应用RELEASE完成。安全timer/command/private-copy
退休记录保留，不提升为全部安全或自动恢复通过。

Host四端8192B，最大水位分别3192/3192/3192/3380B，overflow0；仅本轮路径观察，
不代替完整异常/加密栈上界。独立stack工具r2补真实service_timing层：TX收集算术
选定752B、捕获336B，RX捕获480/投影464B；收集投影边存在内部编译器跳板，SP
驻留仍unknown，不能把entry sum816/496B冒称峰值。原r1缺失两条RX边的输出保留。
10项栈工具及更新后137工具项通过，均不算硬件协议通过。

原始日志/完整命令/复位与固件输入：
`control-service-timing-g305/g301-20261104-r1/`、
`flash-service-timing-g305/g301-23121301/23121305-20261104-r1/`。
各flash reset_exit=flash_exit=0且输入哈希相符，不是独立Flash回读。
G305 `.phy.json`初版保留；`.followup.json`添加失败epoch诊断，不改变原control-result。
G301 `.phy.json`同新工具；`service-timing-hardware-evidence-20261104-r1/summary.json`
集中记录原始计数/哈希。复现：用本节两build和`--client-serial`相应G板运行既有
control_campaign.py NEW（指定本节两build、对应`--client-serial`和`--seconds 45 --full-window`），再
`python3 tools/ws63_audio/phy_evidence.py RUN > NEW.json`，返回1，保持FAIL。

下一步先定位两个独立问题：
1. 不扩大2ms本地dispatch期限，补有界、可关联的timer→bridge→Host→r1观测及
   backend拒绝分类，核查G侧运行时间预算。现有同轮flush_submissions已经存在，
   不能重复增加一个同义flush来宣称解决排队。
2. 源码确认channel_poll在处理待发送SSAP响应前同步打印大量radio/ledger元数据；
   新实验增加约数千字节，可能占用控制时限，但尚无同轮打印耗时证明。应复用已有
   最终security/transport退休诊断入口后移重日志，并在相同参数下实测RELEASE。

现在安装G301=node1/T305=node2；完整窗口已结束，两端资源静止，G故障parked。
这不是可发布的稳定候选。实际业务AUTO、多SDU/flush、校准/外部测量、安全恢复、
普通SLE与长测及M0～M5全部未通过项继续保持ACTIVE。

## 控制应答路径的诊断输出后移：软件候选

2026-11-05，前基线9cce07c0，尚未烧录此修正。保持A8/R6、2ms源相位、
1ms装载保护、2ms本地dispatch期限、14/13空口几何、1440B/10ms mono/60ms缓存。
修复仅移交诊断输出时机，不把上一轮时序失败改成通过。

`audio_service_session.c` 新增1字节、通道Host拥有的cold gate，在bind/新OPEN epoch
清零；raw_report_once、radio_report_if_quiet、ledger_report_once在cold时返回。
仍正常处理真实native关闭、owner状态、SSAP响应/ACK及公开STOP/RELEASE，门控不参与
这些结果。复用原`parent_auth_retired → audio_service_session_rx_events_report`最终
入口，在真实安全队列/timer退休、media_quiescent校验task/generation/原生资源及
owner静止后释放输出。仅本隔离single-session构建启用，无堆、无新payload池。
旧默认配置的输出时机保留。T/slot/调度选择和所有失败语义不修改。

TX数据来自channel持有的tx_final/tx_startup，PHY读静态phy_observed，RX phase读
本代保留的config/phase数组（解绑清used/env，未在下一绑定前清这些代次数据），
不延后解引用已释放的Controller payload。该实验禁止重配置/复用，不能自动推广
到未来多会话或新OPEN覆盖前代观测；扩展时必须重新设计有界快照/发布所有权。
新增LATE_REPORT_SCOPE记录本板打印前后TCXO及elapsed，观测不驱动状态、放宽计时器
或清除故障；其耗时不是PCM时延，也不能自动证明上一固件同样耗时。

- host-service-report-20261105-r1：200/200 ASan+UBSan（Host模型，未执行真实console）。
- service-report-tools-20261105-r2.log：138工具项，含冷分支返回、BSS宽度、最终
  setter/实际调用顺序、漏失媒体quiet和绕过wrapper的反例。不是完整CFG证明。
- build-service-report-node1-20261105-r1、node2对应r1：474/474及417/417哈希；
  各230份C/H快照与当前源码相同。node1在新增工具检查前构建，
  service-report-node1-link-postbuild-20261105-r1.json是之后独立审计；node2由构建
  自动生成deferred-report-link-audit.json，六个实际门控/调用见证匹配。
- signed node1 `a4dd4abb012623225d37c4c8afeb79e36ccafc4c76ffec2cee9d17c97c636aea`，
  node2 `7f44104d085039f9f5aacbcd667f4e187aa9aee4201a06b2f9946e95504d7d87`。
- stack-service-report-node1/2-20261105-r1：静态SRAM输入127579/可写127551B，
  比前版+1字节；非SRAM代码/RO156510/156640B，排除项不变。OPEN2720/构造2880B，
  其它栈未知分支仍保留，不将诊断后移当成内存安全证明。

证据前缀均为artifacts/ws63-audio/；新收据service-report-evidence-20261105-r1。
软件提交后同参数至少先做G301/T305，核对RELEASE、最终诊断次序/实际耗时、正式
PCM、迟交付/拒绝与资源；不能期待日志后移自动解决运行期r1或收集失败。两角色
完整回归及业务AUTO/原M0～M5保持未完成。

## 17e7aca2 诊断后移两角色硬件结果

2026-11-05，实际源码17e7aca26c82c166235a52f8e2a4b1e679aa3a6d，签名镜像哈希同
上一软件节。G301/T305、G305/T301完整观察45.111/45.162s，请求3s源；T均公开提交
307次，仍不能表述成45s持续PCM或把提交数当空口/应用分母。

| 映射/本端 | native尝试/接受/拒绝 | 正式回调/有效消费/补零 | 条件r1 late/rejected_late | 最终诊断打印 |
|---|---:|---:|---:|---:|
| G301 | 300/284/16 | 253/247/46 | 44/2 | 1695222us |
| T305 | 307/306/1 | 282/280/17 | 2/0 | 1660669us |
| G305 | 300/281/19 | 242/238/55 | 53/0 | 1709186us |
| T301 | 307/307/0 | 273/271/25 | 1/0 | 1718041us |

四端正式STOP(op4)、RELEASE(op5)均完成result0，RELEASE进入state0/public generation3，
应用END fault0。原生TERM/ACK仍真实完成，所列公开池0/credit2、native free2、
queued/inflight/done0，TXPD/buffers/RX used0。输出中的TX_RAW_SCOPE/OPEN_TIMING/
SERVICE_TIMING_SCOPE/TX_LEDGER/LATE_REPORT_SCOPE均在正式RELEASE完成及
PARENT_AUTH_RETIRED之后，顺序由原始UART独立核对。最终打印1.66～1.72s是本板
实际TCXO壁钟观察，包含本次打印路径，不是PCM端到端时延。

与9f868d41相比，协议参数/期限未变，控制关键路径重打印被后移，两物理G板的
RELEASE TIMEOUT本轮均未复现，支持日志阻塞控制时限是一个实际问题；还不是全部
异常/长期控制回归证明，不能抹去原两次失败或对旧轮逐指令归因。

两轮wire/安装PHY窄观察与正式应用首四帧CRC独立比对均匹配，且应用报告内容错误、
重复及公开重排/溢出0；不等于每帧已经保存并独立校验。G端首四个公开提交ticket与
首四个native实际接受ticket不同（前者包含被拒绝的ticket），独立接受源连接观察
正确保持失败/覆盖不足，不能按slot拼成同一帧。每端目标窗口/发布counter原始见证
仍单列。全轮service_timing_pair_observed=false、原control FAIL不变，所有TX仍
UNCONFIRMED，不能声称交付率/30ms/物理时钟误差/实际AUTO或M0～M5通过。

Host四端size8192，G301/T305峰3192/3460，G305/T301峰3192/3192，overflow0；
这是本轮路径观测，含迟后诊断分支，不能当所有安全/异常/中断保存的完整峰值。
code/静态SRAM及模型验证沿用上一软件节；没有新增硬件通过的主机模型项目。

原始证据：`control-service-report-g301/g305-20261105-r1/`及各自`.phy.json`，
`flash-service-report-g301/g305-23121301/23121305-20261105-r1/`；flash/reset_exit0
且输入镜像哈希匹配，未做独立Flash回读。集中计数、顺序、哈希在
`service-report-hardware-evidence-20261105-r1/summary.json`与index/提交收据。

下一优先项仍是运行期：按同一次deadline/token绑定due→timer ISR→bridge实际post
→Host enter/exit→r1，区分被合并/取消/迟到；以及按阶段、ticket记录collection选择、
native复制/发布拒绝类别。保持ISR有界固定记录、任务输出，不直接排队任意应用回调。
源码已确认bridge任务priority25、Host schedule_loop11；这只是待测调度关系，
不先盲调优先级或扩大缓存/credit。已有源前credit收集和源后flush路径继续复用，
不能重复增加同义入口。完成CPU/队列时间核查后，再将其纳入实际业务初选与更新
预算，不把临时A/R/相位写成通用能力。

现在安装G305=node1/T301=node2，完整窗口结束，正常STOP/RELEASE及资源静止。
真实业务AUTO/运行切换、多SDU/flush、校准/外部时延、安全恢复、普通SLE及长测与
所有原M0～M5未通过项保持ACTIVE。
