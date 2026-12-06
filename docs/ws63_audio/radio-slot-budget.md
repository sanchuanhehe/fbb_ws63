# 双向时隙预算与参考控制器证据

## WS63 标准 OPEN 首事件相位初选（2026-12-07）

发起端 G 在发送 OPEN 提案前，从当前父连接读回两个事件占用字段并取较大值。
`ws63_service_channel.c::send_proposal()` 调用 `audio_ws63_pcm_initial_proposal()`，
复用对应报价的完整双向占用和 `audio_iob_parent_phase_bounds()`。后者与原生准入的
`audio_iob_parent_measure()` 共用同一预约边界，按 125 µs 向内取整。前界包含父事件
占用、T 的 4 tick 提前接收和 1000 µs 保护，后界留足完整双向预约和 500 µs 保护。
这些数值来自当前 WS63 适配策略。首选历史 20 tick，越界时选择最近的合法 tick。
结合当前父参考和已有 lead 计算标准 30 位 `instant`，超出投影上限或无合法相位时
拒绝发送。对端仍用实际父事件、身份、图和资源复核同一个 `instant`。

模型中父周期 80 tick、双向占用 48 tick、父事件占用 8 tick 时，范围为 20–28 tick。
同配置占用增至 11 tick 时，G 选择 23 tick；父周期内已无合法空间时在发送前返回
资源不足。主机测试覆盖 30 位回绕、仅连续时间可行但没有可编码粗时刻，以及实际
服务通道发包、拒绝时原生 OPEN 未调用。PCM、接收缓存、r1、2ms 门槛、credit、PHY
和槽长保持原配置。本次初选范围是已有支持档的相位。业务 AUTO 选档、运行中切换及
跨端安装读回继续单独验证。

方格 G／309 T 的原厂 B2 相位仍为已实测的 4 tick。原厂 `0x2810` 命令体只接受组、
标签和成员列表，B4 的更新时刻由蓝牙核计算。当前 WS63 初选作用于本机标准发起端，
方格原厂互通继续按 [Hi3372 实板和反汇编证据](hi3372-interop.md) 验收。

主机 Clang ASan／UBSan 通过 1762/1762，泄漏检测关闭。证据目录
`artifacts/ws63-audio/hi3372-phase-admission-20261207/` 保留 `host-ctest-verified.log`、
原失败和两次 SDK 构建的完整命令。沿用上次测量的 320B／10ms、60ms 缓存、加密周期
BODY、4MHz PSK、双代启动配方，双端签名和链接审计通过。初次精简构建的选项及链接
审计失败仍保留。最终 `sdk-linked-phase-edges.json` 在两个 ELF 的符号声明范围内各
核对三条实际调用或尾跳转，确认为 `send_proposal → initial_proposal → pcm_proposal
→ parent_phase_bounds`。两份构建清单核对 1386/1386 和 1286/1286 文件。

| 构建目录（`artifacts/ws63-audio/` 下） | `ws63-audio-sign.bin` SHA-256 |
|---|---|
| `build-standard-phase-admission-retained-node1-20261207-r1` | `aa382837e22faa03fe37ba3f6ba8fd6c7fbb059c2947a66f9eacf8d098b2189b` |
| `build-standard-phase-admission-retained-node2-20261207-r1` | `edfe6e781e18320ff32cc63a7b9e52dbf59d6fe9123f8cfc9f41bd71acd1228b` |

复现主机用例及核对候选文件的命令在仓库根目录执行。SDK 重建复用上述证据目录中的
`sdk-retained-node{1,2}-command.json` 参数，并使用新的构建目录名。

```sh
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-initial-phase-test \
  -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
CCACHE_DISABLE=1 cmake --build /tmp/ws63-initial-phase-test -j 8
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-initial-phase-test -j 8 --output-on-failure
for n in 1 2; do
  d=artifacts/ws63-audio/build-standard-phase-admission-retained-node${n}-20261207-r1
  python3 tools/ws63_audio/verify_evidence.py build "$d/manifest.json"
done
```

本次相位改动尚未上板，PCM 源运行 0 秒，RF 捕获 0 包。实板验收须核对发送的
`instant`、对端实际接收及原生安装并保留清退证据。

2026-11-05 更新准备增量见[iob-parameter-update.md](iob-parameter-update.md)：已补REQ/RSP
实际计数和接收者方向差异、旧组扩展ordinal及0x26参考点＋偏移，避免直接复制raw字段
造成预算少算或错anchor。224/225模型及两SDK通过；当前无生产调用、被GC，不宣称
真实参数交互/原生生效/AUTO。原有硬件失败、响应/持有界与M0～M5继续保留。

## 当前补齐范围与执行出口（2026-11-05）

3322／3372的机制继续作为参考，WS63需要交付的是业务驱动的真实初选、正常参数变更、
生效确认和失败回退。不能将当前受限候选的预算算术、影子review或可选观测当作完成。
本次复核参考30输入／24输出仍54/54匹配，见
`artifacts/ws63-audio/due-after-source-no-switch-reference-20261105-r1.json`；未重复提取库，
也未将参考ROM单位、私有位号或未解释的airtime增量移植到WS63。

| 预算／执行项 | 当前实际入口 | 已验证范围与剩余出口 |
|---|---|---|
| 完整包时长、方向间隔、槽对齐、NSE及父窗口 | `audio_iob_airtime`、`audio_iob_slots_measure`、`audio_iob_parent_measure`；proposal／peer／native共用 | 受限GFSK／PSK候选已有真机读回；旧46／23不再是通用常量，父周期整除与整段预约仍为适配器限制 |
| SDU周期、分片、新传机会与逐帧期限 | `audio_iob_business_measure`、`audio_iob_service`，正常OPEN中的`ws63_radio_planner_review` | 已执行真实输入的影子评估；不能用NSE替代新SDU／重传数；5ms双声道及多SDU供给未完成 |
| 收集／提交／接收任务服务 | collection、绝对source／RX wake、Host入口及源后有界due处理 | 1440B/10ms/mono两映射仍有r1迟到和native错误；3ms源job、2msgrace等政策不是经证明的未来响应界 |
| 跨组FT与所有权 | `audio_iob_tx_lease_measure`的native／public TX及`audio_iob_rx_lease_measure`的三层RX | 实际OPEN仍known0／UNKNOWN；须闭合安全退休、DONE→take、RX发布至回调返回的可靠界、全池快照和真实租约；瞬时空槽不足以放行 |
| 业务AUTO及在线切换 | query／catalog／selector及Host review已有 | 尚无生产AUTO安装；继续同一事务保存peer接受、instant、双向PHY／容量／NSE、安装回读、超时／拒绝／回退和代次隔离，不给未知输入补PROOF_ALL |

执行顺序继续是：定位并修复现有正式PCM的响应与原生RX失败，闭合实际资源与服务预算，
再将同一业务候选接入正常初选／更新事务。必要的协议入口审计可并行于这些缺口，不能
把一个尚未识别的TX结果位作为所有工程的前置阻塞，也不能以新增固定档位代替AUTO。
任务切换观测开／关的隔离对照及原FAIL见[due-service.md](due-service.md)，该对照不改变
无线槽、PCM内容、加密、期限、credit或60ms缓存。M0～M5、stereo5ms／30ms保持ACTIVE。

dbbbb840三层RX分账已两映射实测、保持UNKNOWN，正式RX280/300及295/299、消费274/295
及289/294；G dispatch迟到21/6、T301原生错1和原FAIL保留。正常资源0/credit2不计AUTO或
可靠上界；详见[cross-group-resource-budget.md](cross-group-resource-budget.md)硬件节。

2026-11-05 接续：除既有完整 PHY/slot/parent/service 和跨组 TX 外，同一 Host 候选新增
原生 RX queue、periodic 槽、公开 RX 播放池三层持有预算与 v3 分账。详见
[跨组资源预算](cross-group-resource-budget.md)末节。真实到达/响应界、完整快照仍 UNKNOWN；
不把模型、构建或瞬时空槽当业务 AUTO/正常在线更新完成，原 M0～M5 门槛不变。

88ea3de7跨组门槛已两映射实测：四端真实review保留known0/UNKNOWN、未执行AUTO；正式
295/296及295/300，正常资源0/credit2，但G各r1迟到2及native错/补零、原FAIL保留。
新task-switch四窗显示Host/BT/relay/部分FRW-SWT交错，不能统一归因SWT。见
[跨组资源](cross-group-resource-budget.md)硬件节与[schedule trace](schedule-response-trace.md)。
8644c4e5补了stereo5ms保守峰值4与NATIVE优先分类，仅主机验证，未烧录；goal ACTIVE。

最新跨组资源增量见[cross-group-resource-budget.md](cross-group-resource-budget.md)：复核参考
54/54哈希，新增有界周期占用/FT/退休/Host take/公开完成双池计算，并接入真实Host候选
资源拒绝。219/220模型通过；实际退休界仍UNKNOWN，不把瞬时两空credit或计算OK当可执行
准入，AUTO/运行更新和M0～M5继续ACTIVE。既有slot/parent共用几何与硬件证据保留。

共享响应预算接续：隔离task-switch trace已实现空槽安装/只卸载自身、16项ring和首次4份
有代次冻结。218/219模型、293证据与两SDK通过，尚未计硬件。stamp在实际切换前，
不把区间当纯CPU/callback时间。见[schedule-response-trace.md](schedule-response-trace.md)；
仍需真实IRQ/高优先级工作/Host FIFO及业务初选/正常更新，原验收保持ACTIVE。

8a727155内核快照三轮已执行：5次精确dispatch迟到，3次合法SWT头指向Wi-Fi FRW handler，
另2次当前入口为OsIdleTask，不能把所有间隔归为SWT持续运行。Idle样本分别有
notify→wait-return1393us与wait-return→enqueue1438us。三轮正式299/300、298/300、296/300，
仍有原FAIL和r1/首4点关联失败，正常资源0/credit2，栈峰3604/8192。详
[kernel-response-context.md](kernel-response-context.md)硬件节；继续IRQ退出/调度/Host FIFO、
跨组持有与真正业务初选/正常更新，不把新诊断当完整预算或AUTO完成。

服务预算继续接入隔离kernel-context候选：只读冻结真实deadline打断的task entry，
仅对当前SWT入口读取合法expiry头元数据；精确ELF布局门槛、216/217模型、两SDK通过。
软件阶段尚未硬件执行，不把队列头当完整callback时长。见[kernel-response-context.md](kernel-response-context.md)；
仍须解释完整响应/资源预算并执行真正业务初选与正常更新，goal ACTIVE。

491820ae 两映射真机接入已完成：四端实际业务review独立复算一致，真实TX容量1528B、
TX2/RX12，PSK完整预约G5875/T6375us；GFSK拒绝。snapshot→完成897～1357us，仍
UNKNOWN/proofs0/执行0。正式RX297/297、297/300，消费291/292、291/295；G r1 late1/2、
native错/补零与原FAIL全部保留，阶段栈峰3272/8192、正常资源0/credit2。见
[Host业务预算](host-business-review.md)硬件节；不是AUTO或完整服务预算通过。

2026-11-05 本轮接入增量：正常OPEN在真实TX预留／RX初始化后，由同一Host所有者执行
业务影子评估，使用正式AP配置、父连接快照与实际可用容量，重跑完整PHY／slot／父窗口／
逐SDU期限。它已进入ELF，不再只靠被GC的模型；仍不授权安装或AUTO，声明边界与验证
见[host-business-review.md](host-business-review.md)。后续初选与正常更新事务仍须继续。


## 2026-11-05 当前执行审计与剩余工程缺口

8ab0bf71两映射原基线回归：2652次实际PHY读回匹配、正常释放/资源0credit2；正式
292/300及297/297、消费286/296及291/292。仍有native错7/0及3/3、G301迟到1，
不计完整PCM或AUTO通过。新现场fire task18/priority5、enqueue→Host1098us，不能
只盯Swt_Task。详本页末节；继续完整响应/资源预算和真实业务初选/正常更新。

本轮P1原生接入修正：`audio_ws63_radio_resolve/airtime`统一解析已接受方向字段，
`ws63_native_iob_translate_owned`据解析结果生成实际native PHY，移除编译期唯一
`AUDIO_WS63_NATIVE_PHY`安装常量。详文末“按接受报文选择原生PHY”。默认能力、
固定服务peer子集和普通建链／安全／资源检查未放宽；业务AUTO仍未完成。

dabc638c入口候选三轮已实际执行1781次：G305两轮各dispatch late2，重复轮late push1；
G301该轮无迟到但native错4。正式297/299、296/297、295/300，消费291/294、290/292、
289/296；正常释放/资源0credit2，1813源job最高2599us、Host峰3668/8192。四次精确
失败的fire→enqueue仍1445～1564us，入口→检查226～256us；TIMEOUT/priority0只为
采样，不证明根因或响应上界。详[due-service.md](due-service.md)末节。继续完整IRQ/
FIFO干扰、跨组资源和真实业务planner/正常更新，不把本候选推广成完整时隙机制。

入口优先候选见[due-service.md](due-service.md)：held RX在Host bulk polls前执行一次
原正常channel/core，查询后重新读时钟，避免查询期间跨due却按旧时间漏处理；
正常endpoint仍独占源相位和绝对rearm。212/213模型、276证据和11栈工具通过，
软件候选不计硬件修复。参考3322/3372及实际几何继续复用；此改动不补造全局IRQ／
FIFO响应界、跨组资源租约、生产业务AUTO或更新证明，M0～M5全部未完成。

be5905fc RX独立供给两映射／重复已执行：1803发布＝1803通知，三轮late push0；
正式295/300、292/296、298/300，但G dispatch late5/5/1仍FAIL。1811源job最高2473us，
正常释放／资源0credit2，Host峰3620/8192。供给修复不等于完整服务预算，详
[rx-task-wake.md](rx-task-wake.md)硬件节。task1已停流只读确认Swt_Task/priority0，
但本轮失败fire还有31/5，不能当全部根因。实际FSM入口mutex(-1)及满页分配408B，
不得移入ISR。继续Host入口due优先候选、整个IRQ／FIFO／响应预算，再跨组资源、
多SDU、生产业务初选／正常更新；M0～M5、stereo5ms/30ms／长测不计完成。

下一供给修复见[rx-task-wake.md](rx-task-wake.md)：原生完整copy→queue publish→free后
才设置原固定event，不再仅依赖TX／timer／fallback。211/212模型、274证据工具与两SDK
通过，软件提交时硬件待测；IRQ成本／post干扰仍须实测，不提升SERVICE或AUTO证明。
due-service保留隔离对照但本候选关闭；原2ms／RF／priority／缓存保持。

dbb85283三轮到期服务：G305重复／G301交换，G dispatch late1/3/5、late push各1仍
失败，G tail runs全部0；T11次tail最大1718us，不能称G修复。1816源job最大2935us、
overrun0，但完整callback可3153us。priority0 task／timeout重叠的完整干扰仍未知。
正式290/290、292/294、290/300；正常释放／资源0credit2、Host峰3208通过，不是
时延或AUTO证明。详[due-service.md](due-service.md)硬件节。下一步独立RX唤醒及完整
Host响应预算，再跨组资源、多SDU与生产初选／正常更新，不扩大期限。

最新实际补齐候选见[due-service.md](due-service.md)：cdef2973实测发现RX due在Host
执行期间经过后才重新arm，额外relay轮使两次越过原2ms。源dispatch后已到期RX只做
一次正常channel/core服务并重算绝对wake；不改无线／priority／缓存／期限。211/212
模型、272证据及两SDK通过，软件提交时该修复硬件待测；完整业务AUTO／更新仍未完成。

下一服务预算候选见[relay-service-budget.md](relay-service-budget.md)：同一真实post冻结
EventRead与notify前后时间、实际kernel优先级；不盲调priority、不扩大期限或缓存。
这是补齐执行时间预算的前置，不把诊断或组合模型称为3322／3372同等完整AUTO。
210/211主机、270证据工具及两SDK通过；软件提交时本候选硬件待测，几何实现继续复用。

c018d5c8三轮（G301重复及G305交换）已捕获六次真实r1 dispatch迟到：总2064～2302us，
超原2ms64～302us。主要区间fire→enqueue开始1334～1537us，Host再420～442us；
不是已证明的优先级或纯调度器原因，继续拆notify/ISR/relay/wait/kick。1819个source
job最大2756us、overrun0仍不足以给SERVICE证明。原期限/缓存/原始FAIL保持，见
[r1-failure-budget.md](r1-failure-budget.md)真实硬件节；下一步修实际唤醒链，继而跨组
资源/多SDU及业务初选/正常更新，不重复已执行的几何或参考提取。

接续105e6a4b的下一执行候选见[r1-failure-budget.md](r1-failure-budget.md)：真实错误
分支独立保存first4，不再只观察运行前缀；Host任务原子冻结当前timer／post，精确
目标才能拆耗时。207/208主机、146工具和两SDK通过，软件提交时硬件待测。assembler
与native epoch分开，不重标旧错误；原期限／缓存／RF不变，未授予SERVICE或AUTO。

当前补齐项见[source-host-job-budget.md](source-host-job-budget.md)：实际源attempt直接
关联正在执行的Host post，全部job统计与端点总账相核对，避免同due的未来post掩盖
任务占用。499bbebf两物理映射全部1210次源job完整对账，最大2168us／overrun0，
Host峰3208/8192；但G301仍r1迟到4／过期准入1、native错3，源预算不足以证明整个
共享Host调度可行。136相关工具和两SDK通过，原FAIL／未知TX保留。这项不是全AUTO，
也不把3ms有限观测填为SERVICE上界；继续RX失败现场、跨组资源及业务初选／更新。
下文已完成几何／参考工作复用，不重做固定表。

下一预算接入已实现软件候选，见[source-phase-budget.md](source-phase-budget.md)：
从实际TX collection／对向r1和同次clock capture求源相位，声明源job／handoff放不下
则拒绝，旧2ms相位保留。203/204主机、158工具、两个SDK与实际调用检查通过。
4794bf3b两物理映射实际均250us，四端TX期限拒绝／本地r1 late均0；仍有native RX错
1/0及5/4、正式缺失／补零，原总FAIL保持。13条源生成不属于同due的后续deadline
post，3ms预算仍未验证，下一步直接关联源实际post；不是放宽匹配规则或完整AUTO。

本节优先于下文的历史进度描述。参考3322／3372已有按完整方向包时长、跟随间隔、
125us向上对齐、双向／多成员累计及排列方式计算并安装的机制；不是固定13／17槽表。
现有`radio-schedule-reference-20261104-r4`的30输入／24输出再次哈希匹配，保存于
`artifacts/ws63-audio/radio-schedule-reference-recheck-20261105-r1.json`，不重复提取。
Host组字段250us与内部125us的纠正保持；参考ROM精确airtime和硬件效果仍未知。

| WS63链路 | 最新实际状态 | 补齐要求 |
|---|---|---|
| 标准PCM需求→每向SDU／分片→完整PHY→方向槽／event／NSE | 计算模块已实现；受限profile的proposal、peer及native实际使用共享几何，46／23已不写死 | 由实际业务query选择候选并贯穿提案／对端接受／原生安装，不能止于模型或编译期开关 |
| 父周期、相位、T提前及前后保护 | 实际OPEN复核；保留整除、窗口和容量限制 | 新模式逐项取得正常调度证据，不删除检查获得5ms支持 |
| 收集／装载／r1交付 | 隔离A8/R6已真实执行，仍单SDU/new1/FT1，质量失败 | 同时预算源准备／提交、任务串行占用、timer→Host、RX处理与交付；A/R不是RF起点偏移 |
| 跨组资源／credit／flush | 本轮正常退休有账；原生两credit，未知TX结果仍UNCONFIRMED | 证明最坏持有／连续供给、多SDU身份及异常清退，不能拿平均速率或安全退休当发送成功 |
| `audio_iob_business_measure`／`audio_radio_select` | 有界组合／dry-run已测，生产planner尚未接入 | 接入Host所有者持有的业务、peer、安全和资源一致快照；不凭现有几何填PROOF_ALL |
| 初选→运行更新→生效确认／失败回退 | 固定候选正常建立已有；完整业务AUTO未完成 | 一个事务维护双向容量、NSE、PHY／MCS／导频、预算及actual readback；实时复核、迟到事件和代次隔离 |

源代码位置：`core/audio_iob_budget.c`、`audio_iob_airtime.c`、`audio_iob_service.c`、
`audio_iob_business.c`、`audio_radio_select.c`、`audio_ws63_profile.c`；实际执行在
`platform/ws63_service_channel.c`、`ws63_service_timing.c`、`ws63_native_iob_start.c`。
前两行已经执行的部分不再重做。业务组合模型被GC不是实现完成；本任务仍以补齐执行链为目标。

### 实测揭示的运行预算缺口

f5e4a064只降低有范围证明的算术成本，不改14/13、A8/R6、2ms源相位、1ms装载保护、
2ms本地dispatch期限、priority或60ms缓存。两物理映射均有正式内容正确和安全退休，
但G侧仍有收集拒绝／r1迟到，完整目标没有通过。具体表格、固件哈希及原始路径见
[radio-math-cost.md](radio-math-cost.md)硬件节。

新增`wake_budget_evidence.py::runtime_budget_observation`把现有记录按**同ticket**串起
计划→生成完成→公开接受→选组→copy→发布，并按**同token及due**拆r1时延。
每端最多4条源／r1与16个实际wake；缺少精确匹配保持未知，不按相邻事件猜配，
不把同板TX ticket与本地RX group说成同一端到端帧。

G305首个LOST r1：timer迟275us＋fire→Host1377us＋Host→dispatch485us=2137us，
超过原2ms保护137us。同一Host上一源回调跨过due，直到due后1438us才退出，
留下562us；这是与上述等待**重叠**的占用见证，不能再加到2137us上。四向16条源
记录中，源计划→生成完成887～1747us；G305 ticket1发布后距cutoff仅82us。
这些都含抢占／排队，不是纯CPU生成成本或最坏界。只有完整运行预算可行才可将
几何可行升级为可执行候选；不能通过放宽迟到判据、增加缓存或换一个固定标签代替。

后续P0/P1实施顺序保持：用实际所有者／业务快照接预算；处理源与RX共享Host的期限
冲突并核对父相位；补跨组资源及多SDU执行；正常初选／更新事务。预算输出必须贯穿
本地选择、对端校验、安装及观测，且在生效前复核资源。未知物理误差／处理上界保持
未知，不把本轮最大样本当通用准入界。保留原基线及M0～M5、stereo5ms／30ms、
持续供给、恢复、安全、普通SLE与长测要求；goal ACTIVE。

最新执行前置见[native-tx-copy.md](native-tx-copy.md)：3322／3372参考30输入/24输出再次一致，
沿用已实现完整PHY/slot/父窗口计算，不重做固定表。d4ec3f5d本机checked EM-copy两角色短测
缩短了IRQ内实际准备区间，但RX错误仍有；真实收集/A/R、FT持有、生产planner/AUTO及运行切换
仍未补齐，不能只凭几何或短样本宣称已有3322／3372同等完整预算机制。

> 后续时间轴纠正见[周期SDU服务预算](periodic-service-budget.md)：标准同步锚点时延
> 不应平移RF组起点。旧非零private模型说明保留为历史，正式已测A=R=0候选不受影响。

2026-11-04，复核源码基线 `87b3ce813`。纳入 ACTIVE 的4MHz业务自适应PCM goal；
不替代 M0～M5、双向48kHz/24bit/stereo/5ms目标、安全、恢复、普通SLE和长测。
本页先记录参考审计，再记录WS63实现，二者不能互作硬件验收。

## 参考证据复现

```
python3 tools/ws63_audio/audit_radio_reference.py radio-schedule-reference-20261104-r4 --schedule
python3 -m unittest discover -s tools/ws63_audio -p test_radio_reference.py
```

输出目录 `artifacts/ws63-audio/radio-schedule-reference-20261104-r4/`。
`result.json`保存原库/原镜像/工具/标准/旧产物哈希、全部提取命令及指令锚点；
`static-tables.json`保存字节和解码字段。两款原控制器SHA与用户材料匹配：

- Hi3322：`2f8226b9a9cc39e3282d312a9fc525f845b993c982e6e92cc507ad0f5b73b2da`。
- Hi3372：`79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。

复用原178对象及11月2日增量对象；重新核验四个3322原库和增量记录中的原库、
所引用的三个增量表/反汇编输出哈希。没有重新拆完整音频栈。
3372此前仅内存中的控制器反汇编现已正式落盘：签名头后0x300处count=11，
0x308起11条20B段记录；第7条主代码运行 `0x24000..0x7da10`，
image-space load=`0x90214540`，此版本映射减`0x9020d000`，文件偏移`0x7540`。
保存完整段表、主段字节、带实际VMA的RV32 ELF及两个有界反汇编区间。
使用3372自身BiSheng25.09.1、3322自身26.03.1 LLVM，显式启用M/C/B0p92/Linx扩展，
不启用会重叠压缩整数操作码的F/D。每款检查关键指令/目标地址锚点；不是全段函数边界恢复。
`r1`曾错误地将签名头重复加到映射，边界校验拒绝，保留失败输出；r2/r3为中间提取，
r4为当前正式范围。工具不会覆盖已有目录，不访问、烧录或复位设备。

证据级别：D=直接字节/标准/符号；I=指令数据流推导；S=本工程设计；U=未知。

| 证据与级别 | WS63设计/实现位置 | 验证及边界 |
|---|---|---|
| D/I：3322 `4e324..4e32c`，3372 `52598..525b8`及`52ab6..52abc`将Host组字段左移1；Host打包路径保留字段，DLI T/XS10003-2025 §9.1.49的事件组字段（印刷p213）为N×0.25ms | Host字段250us；WS63线上IND/native125us分开命名 | 纠正旧H6“组单位仍全未知”；这是所核版本，不表示所有产品运行周期固定 |
| I：3322 `4e3ae`/3372 `52602`逐向调`4e40a`/`5265c`，加125、整数除法及余数进位，再相加 | 方向完整PHY耗时→间隔→槽对齐→双向交换跨度；不复制参考偏移或私有枚举 | 已复核两方向；125常量用于参考算法说明，WS63须用自身选定间隔/slot |
| I：`4e4d2`/`526fc`累计成员，`4e500`/`52726`排列分支选择累计跨度或单成员跨度，`4e6f4`/`528f0`安装方向偏移/间隔 | 首期只做单成员有界模型；前后方向时长、事件间隔分别记录 | 多成员偏移可能包含他人占用；当前不开放组播或多成员 |
| D/I：包时长进入3322 ROM `c16b6`、3372 ROM `aede0`（符号evt_task_gle_get_time） | `audio_iob_airtime.c`使用本地标准完整帧模型；非裸速率估算 | 未取得两款参考ROM函数体，不能恢复每表精确airtime或宣称真机效果 |
| I/U：非零PDU额外+4、运行期增量、安装时更多调整 | SDU、PDU、存储/MIC、PHY实际输入分开 | 不将参考+4直接命名MIC，不照抄给WS63 |
| D：静态SDU间隔、group、NSE、BN分别存在 | `audio_iob_periodic_measure`已有逐方向需求；新包、事件、重传不能混算 | 3372 5ms SDU/10ms组/BN1仍需核对聚合、供给、动态修改，不据表推吞吐或断言错误 |
| S：WS63 V8 17/13与V9 13/17同30槽实测不同 | PHY最小偏移和处理余量分账；模型不能自动补齐AUDIO_PROOF_SERVICE | 三次A–B–A硬件保持原结论/FAIL，见native-event-boundaries.md；不是参考算法失效或17槽最小界证明 |

## 重新解码的静态初始表

组表（SDU单位us、Host group原值×250us；FT是组数，不是实测端到端时延）：

| 表 | G/T SDU | group原值 | group | FT G/T |
|---|---|---|---|---|
| 3322 music | 20000/20000 | 80 | 20ms | 5/5 |
| 3322 tele | 20000/20000 | 80 | 20ms | 3/3 |
| 3322 adaptive | 10000/10000 | 40 | 10ms | 15/15 |
| 3372 1v2 | 5000/5000 | 20 | 5ms | 1/1 |
| 3372 1v8 | 5000/5000 | 40 | 10ms | 1/1 |

成员表（maxSDU=maxPDU；带宽/帧/MCS/导频为原始枚举，0/1/2带宽对应1/2/4MHz的
解释仍需具体转换版本；BN全部1/1；0字节方向仍不能删掉反馈/转向预算）：

| 表 | G/T字节 | NSE | BW raw | frame raw | MCS raw | pilot raw |
|---|---|---|---|---|---|---|
| 3322 music | 168/0 | 4 | 0 | 0 | 0 | 3 |
| 3322 tele | 168/168 | 3 | 0 | 0 | 0 | 3 |
| 3322 L0 | 85/0 | 2 | 0 | 0 | 2 | 2 |
| 3322 L1 | 165/0 | 2 | 0 | 0 | 0 | 3 |
| 3322 L2 | 325/0 | 3 | 1 | 1 | 7 | 2 |
| 3322 L3 | 645/0 | 3 | 2 | 1 | 7 | 2 |
| 3322 L4 | 1445/0 | 2 | 2 | 1 | 16 | 2 |
| 3372 L0 | 0/40 | 3 | 1 | 0 | 0 | 3 |
| 3372 L1 | 0/75 | 2 | 0 | 0 | 0 | 3 |
| 3372 L2 | 0/132 | 2 | 1 | 0 | 0 | 3 |
| 3372 L3 | 0/300 | 2 | 2 | 1 | 6 | 2 |
| 3372 L4 | 0/720 | 2 | 2 | 1 | 8 | 3 |
| 3372 1v4 | 0/80 | 3 | 1 | 0 | 0 | 3 |
| 3372 1v8 | 0/80 | 2 | 2 | 0 | 0 | 3 |

3372会筛选并重新编号模板，L0～L4不是实际接受标签；未证明全部启用。
静态选择、更新、原生安装和实际运行仍须逐级关联，以上不是参考硬件验收。

## WS63缺口与落地顺序

已有：完整GFSK/部分PSK2 Polar airtime、标准周期需求、严格固定profile、线上448bit IND、
父时间新鲜度/保护/相位、原生字段安装回读、计数及正式PCM回调。
缺口：由业务需求推导单成员机会/方向预算的统一入口；完整每SDU服务/期限证明；
多SDU安全计数/供给；生产AUTO planner；正常更新事务及运行期切换。

实施顺序：先统一最小方向/交换/事件/父窗口计算，并保持固定候选回读不变；
继而接入实际业务查询和资源快照，对不可执行组合拒绝；再完成对端接受、生效instant、
回读确认、失败回退、代次隔离及资源退休。不能先给PROOF_ALL或只换码率标签。
周期、聚合、缓存或调度变更须复核本页约束，保留实际固件/原始日志/参数与失败。
30ms、99.9%、多SDU、安全/恢复/SLE/长测及实际AUTO仍未通过，不以本页完成goal。

## WS63统一计算核心（本页所在实现提交）

新增 `core/audio_iob_budget.h/.c`，125us单成员预算，固定容量、无堆/设备操作：

1. 每方向由完整PHY帧模型得到`frame_us`，加各自跟随间隔，向上对齐到125us槽。
2. 将额外处理/转向余量单独以`extra_ticks`输入；收到对端精确offset时只校验，不修改。
3. 双向offset相加是一次exchange；event间隔可显式给定，或从exchange紧凑推导。
4. 整组占用=`(NSE-1)×event间隔+exchange`，保留最后跟随间隔一次。
   所需新PDU来自既有周期/分片计算，与NSE、新包额度分别比较。
5. 先核对组内几何与父占用/保护总量，再在原生入口核对真实父周期整数关系、
   相位、双向完整占用和T提前500us的实际起点；保持前1000us/后500us保护。

这套计算已接入运行源码：

| 路径 | 实现 | 生效行为 |
|---|---|---|
| CONFIGURE静态拒绝 | `audio_ws63_pcm_configuration`→`profile_budget` | 用完整帧模型及周期需求先算时隙；当前未支持的格式仍在配置阶段拒绝 |
| 正常本地提案 | `audio_ws63_pcm_proposal`→同一budget | 不再从表取固定first/second/event槽数；原PHY/周期/容量模板不变 |
| 对端接受/事务 | `audio_ws63_pcm_peer_supported`调用同一提案；`audio_iob_plan_build`校验精确IND | 保持选定支持子集和接受事务一致性，不把标准合法等同于本机支持 |
| 安装前 | `ws63_native_iob_translate_owned`→`audio_iob_parent_measure` | 同一计算规则输出reservation_ticks；实时父身份/安全/map/新鲜度复核全部保留 |
| 安装/观测 | 既有`ws63_native_iob_config`及PHY/SED回读 | group/event/first_offset/NSE/预约来自已校验提案与plan，独立工具继续逐项比对 |

删除头文件中重复的23/24/44/4/13/17槽定义，以及模板中的相同固定时隙值。
已有模式的计算结果保持：明文320为23/23，secure320 GFSK为24/24，640/20ms为44/44，
secure320 PSK4M为4/4，1440为13/13；V7/V8/V9分别额外加4槽于两向/第一向/第二向。
它们是版本受控的支持范围与诊断策略，不自动产生新业务能力。
未复制3322/3372的MCS枚举、私有地址、PDU增量或Host250us字段。

预算API输出事务性发布，64bit中间运算避免大值回绕；参数错误、容量/组合不支持、
运行资源不足分别返回错误。公开池、ISR复制、回调线程、credit、PCM内容及验收器未改。
新增按0/1等方向参数试算的能力不代表原生允许非对称模式或feedback-only会话。
单SDU/组、new=flush=1、父整数关系、全部guard继续在原生入口执行。

## 本轮软件验证

```
python3 tools/ws63_audio/test_host.py host-slot-budget-20261104-r3 --sanitize
python3 tools/ws63_audio/test_host.py host-slot-budget-pool-20261104-r2 --sanitize --pool-1440
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/build-slot-budget-first-node1-20261104-r2 artifacts/ws63-audio/stack-slot-budget-first-node1-20261104-r4
```

默认148/148、大池149/149 ASan+UBSan通过。新增逐向已知airtime向量、所有槽余数的最小性
不等式、511槽界、溢出、非对称预算、显式偏移、事件/新包分别不足、父相位及保护、
失败不发布输出；既有四个1440诊断、10/20ms配置及原生模型继续通过。
两事件13/13的10ms几何6500us可放在当前相位，但不是SERVICE证明；
两事件17/13的7500us在当前父相位被正确拒绝。NSE不能代替新包额度。
112项相关工具测试通过，完整结果在`slot-budget-evidence-20261104-r1/tool-tests.log`；
曾误用不存在的test_campaign_profile.py模式导致0项/exit5，改用实际test_control_campaign.py，
不将那次调用算验证通过。

两端正式SDK均通过（均为1440/10ms/mono中间诊断、secure PSK4M、first-margin）：

| 构建目录，前缀artifacts/ws63-audio/ | signed SHA256 | 清单复核 |
|---|---|---|
| build-slot-budget-first-node1-20261104-r2 | `909a62397fd1103bb4ac130d3acd591f3eb65455279452d5b7dd578f03cd1994` | 389/389 |
| build-slot-budget-first-node2-20261104-r1 | `26e6176490f5e0d32498bfed9458193697744a8ab4edd48adc71f7b262891a64` | 382/382 |

SDK精确命令/构建日志/源快照/ELF/map/signed及哈希位于对应目录和evidence复现记录。
没有将构建成功写成硬件通过，也没有把10ms mono改名为最终5ms stereo。

静态分账：音频组件SRAM输入段122988B、其中RW122974B不变；非SRAM代码/RO143036B，
不含整套厂商栈、对齐、堆、任务栈、Controller EM。所选OPEN驻留2720B、构造2880B，
不是全峰值；共享slots分支2656B，parent分支1968B，profile配置slots分支1664B。
profile PHY分支入口和1776B，但compiler outlined helper边上的SP无法完整恢复，
`selected_path_reservation=null`，未填伪上界；ROM除法/拷贝及中断保存继续未知。
`stack_audit.py`增加这些独立分支，不把顺序wire编码/PHY/slots机械相加；7项审计工具测试通过。

## 本轮之后仍要完成

统一预算核心补上了从完整PHY/周期需求生成与校验时隙的实际入口。
业务候选枚举、逐SDU准备相位/突发/期限的完整SERVICE证明、多SDU安全计数与持续供给、
实时资源预留、对端参数标签更新、生效instant、完成回读、回退/代次隔离及实际AUTO仍未完成。
不会把本轮几何成功填为AUDIO_PROOF_ALL；V8/V9历史差异、所有原始FAIL和未知TX保持。
后续硬件结果另记；外部校准时延、30ms/99.9%/长期稳定性和M0～M5保持未完成。

## 8066c924c 两板真实回归与角色交换

已完成两次授权烧录/正常协议实验，原始目录前缀`artifacts/ws63-audio/`：

- `control-slot-budget-g301-20261104-r1/`，完整观察45.140645s。
- `control-slot-budget-g305-20261104-r1/`，完整观察45.178694s。

每轮仅请求3s音源，不是45s持续业务。相同两份上表固件，第二轮交换物理板装入的node角色；
软件未重建，始终为48kHz/24bit/mono、1440B/10ms、60ms缓存中间诊断。
未改变载荷、标识、时隙、PHY、播放缓存或验收器。两轮四端均正常END/fault0，
源提交拒绝/跳过0。不是独立于G/T的全部应用角色排列验收。

| G/T映射 | 正式RX回调 G/T | 有效sink消费 G/T | 原生RX错误 G/T | 补零 G/T | 回调后取消 G/T |
|---|---|---|---|---|---|
| G301/T305 | 299/300 | 293/297 | 1/0 | 1/0 | 6/3 |
| G305/T301 | 296/292 | 290/290 | 5/8 | 5/8 | 6/2 |

四端正式内容错误、重复交付、乱序、公开RX溢出均0；独立工具每端四帧CRC witness匹配。
完整接收内容计数由固件正式任务回调逐帧校验，只有四帧有独立载荷CRC见证，不能写成
外部抓获全部载荷。公开pool cancel_after解释全部回调→未消费差额，不计成功消费。

逐层账均一致：第一轮G的300入公开池=正式299+停止状态拒绝1；服务STOP丢3。
第二轮G为297入池=296+状态拒绝1，服务STOP丢4。原生错误与这些停止边界分别保留，
不按源总提交直接计算稳态交付率，不从聚合计数虚构逐帧丢失身份。
第一轮G/T提交=programmed=资源退休=Host取回300/304；第二轮300/306。
四端全部TX仍UNCONFIRMED，失败/未知不影响已安全退休后的credit回收。
各轮所观测公开TX/RX、原生队列、inflight/done、TXPD、buffer均归零，credit回到2；
T发起TERM且收到ACK、G收到TERM，子链正常退休，不是仅父断链强清后假装完成。

既有`phy_evidence.py`逐项核对原线上IND、PSK/同步字/安装回读、发布投影/lead与正常child：
两轮`register_pair_pass`、`pcm1440_pair_observed`、storage/preflight均true，
四端`layered_pcm.accounting_consistent=true`。计算后值保持first17/second13/event30，
G/T预约30/34、组80tick/NSE1，未用debugger写参数。源码严格peer子集仍未放宽。
原始`control-result.json`两轮都为unsupported/FAIL、campaign进程exit1，完整保存；
独立窄观测exit0不覆盖或提升原总结果。

四端阶段Host栈峰均3192/8192B、overflow0；覆盖日志中的配置/OPEN/START/稳态/STOP/释放，
不代表所有异常/加密/中断路径上界。采样native callback最大跨度第一轮293/295us、
第二轮270/315us，只是有界采样，不将它等同于PHY airtime或自动取作安全余量。
未校准的本地RX→消费最大60677/61740us与60658/62976us；无跨端相减、无外部波形，
不判生成→消费30ms通过，仍保留60ms对照。

硬件复现：

```
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/iso_probe/serial_flash.py SERIAL BUILD NEW_FLASH_DIR --entry ws63-audio
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build artifacts/ws63-audio/build-slot-budget-first-node1-20261104-r2 --node2-build artifacts/ws63-audio/build-slot-budget-first-node2-20261104-r1 --client-serial G_SERIAL --seconds 45 --full-window
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/NEW_RUN
```

SERIAL仅23121301/23121305；G板烧node1，另一板node2；仅在无实验占用时按原授权执行。
烧录工具含指定板nRESET，不应在刷写已经开始后额外复位。
源码提交/两份固件哈希/精确命令/四次烧录记录/原UART/原FAIL/独立结果和源文档快照索引：
`artifacts/ws63-audio/slot-budget-hardware-evidence-20261104-r1/`。
最终已安装：G305=node1(`909a6239…`)、T301=node2(`26e61764…`)，无外设引脚或LA测量变更。

结论只限统一计算与正常协议/原生安装、任务交付及回收的两角色短回归。
RX错误/补零仍在，方向处理余量的最小界未知，未完成逐SDU SERVICE、持续高目标、多SDU供给/
安全计数、实际AUTO初选与在线切换、恢复/安全/SLE/长测；goal继续ACTIVE。

后续：`native-event-boundaries.md`第一方向细分节记录1/2/3额外处理槽及运行期原值观察。
本次使实际env/SED预算在任务日志中可独立核对，不仅由线上请求推断安装值；不新增
PHY能力或AUTO准入，不改变本页的统一计算公式及父保护。`periodic-service-budget.md`
仍明确逐SDU模型尚未接实际planner/原生时间执行，多SDU及A/R时钟缺口不因几何可行关闭。

2026-11-04 后续业务组合预算见business-slot-budget.md：audio_radio_query驱动SDU/分片、新机会、完整airtime、slots、父窗口和每SDU期限统一评估；暂时资源与静态容量分开。模型输出尚未进入生产planner/native执行，不给proof位、不放开A/R或多包。旧固定参数审计和真机结果保持；实际AUTO及M0～M5未完成。

## 按接受报文选择原生PHY：P1接入基础

2026-11-05，前序e45ab185。核对最新源码后发现：尽管方向时长已使用完整标准oracle，
native translate仍按`WS63_AUDIO_PCM_PSK4M`替换整个oracle／mask，并把编译期唯一
`AUDIO_WS63_NATIVE_PHY`写入config。它使同一映像不能评估已有低速组合，是后续真实
业务planner的接入限制。本轮修此入口，不另造一套时隙模型。

`core/audio_ws63_profile.c/.h`增加catalog v1：

| 受控组合 | 已接受字段（两个方向独立解析） | 预算 | 本机安装 |
|---|---|---|---|
| GFSK1M | frame0、BW0、pilot3、CRC type0 | 原完整A3 GFSK oracle | `WS63_IOB_PHY_GFSK1M` |
| 显式PSK4M/MCS10 | frame1、BW2、pilot2、CRC type0；仅PSK构建可用 | 原标准frame2/MCS10 oracle | `WS63_IOB_PHY_PSK4M_MCS10` |

这张表只约束已核实本机映射，没有固定方向时长／事件间隔。完整包长、MIC、编码块、
导频、CRC仍由原oracle计算，再由同一slots／parent引擎处理间隔、125us取整和保护。
frame/BW/pilot并不能自行协商任意MCS；第二行依赖既有版本绑定的MCS10关联，不能
从ESTABLISH字段猜MCS或宣布其它档位已支持。将来peer/catalog事务必须绑定同一版本。

实际调用链：profile_budget→共享catalog oracle→完整PHY；native translate→原标准
codec/plan→分别解析TX/RX→确认同一受控PHY→生成config.phy_profile→原native安装／
读回。当前installer仅一个对称PHY关联，混合方向即使各自可计算也拒绝；所有失败
不发布部分plan。默认构建仍拒绝PSK；显式PSK构建可在私有native入口处理两已有组合。
固定服务的CONFIGURE／proposal／peer严格比较仍保持；不会因此接收未经协商的替代档。
未增加线上字段、私有PCM头、proof位或新的诊断开关。

软件验证：最终host-radio-resolve-20261105-r2及pool-r2，212/212与213/213 ASan＋UBSan；
276证据工具、11栈工具通过。catalog测试对192种frame/BW/pilot/CRC组合逐项拒绝未支持
项并保留失败输出，核对327B及MIC的2722/2754us GFSK、344/350us PSK独立向量。
真实profile→wire→translate→config→legacy→env/SED安装模型在同一主机测试程序、同一handle
正常退休后执行PSK→GFSK→PSK，覆盖两角色、原8种损坏拒绝；同时核对实际MCS nibble、
调制／带宽字段与SED掩码，不只核标签。不同方向组合拒绝且无constructor副作用。
这些是主机模型，不能写成硬件动态切换／自动恢复或认证结果。

node1/node2均为build-radio-resolve-nodeN-20261105-r1，串行SDK构建通过；各232份C/H
与本候选一致，manifest核443/433项全部匹配。signed SHA256：
`09aaca686c7c88dcdb140f20b3810c8ce4bcc3f5eac595f74921215f55fc517e`／
`a6104e43cba53780df0db4aff52a756b1ec310a9afabb8ecc02af99f8097b383`。
所选OPEN2720B／构造2880B不变；新增native解析路径与完整PHY分支分开审计，不将
顺序callee机械相加。完整oracle分支含outlined SP，保持null；ROM／上下文未知不变。
组件SRAM输入131927B／RW131899B不变；非SRAM代码／RO166502／166636B，较前序
各增144B，不把代码或只读数据混作总RAM，也不含厂商堆／任务栈／Controller EM。
本候选软件提交时未烧录，不能借用e45ab185硬件结果。

源码、模型、SDK/map/ELF、哈希及复现命令：
`artifacts/ws63-audio/radio-resolve-evidence-20261105-r1/`。使用现有test_host／build_audio／
stack_audit，无新入口；serial_flash／control_campaign才会烧录和复位。
下一步先按原1440B/10ms基线回归实际安装，然后把真实业务query、peer关联、安全及
跨组资源快照接到候选选择；补完整响应界和IOB更新instant／确认／回退。
本轮不证明同一真机映像已正常协商两种PHY，更不证明生产AUTO、stereo5ms/30ms或M0～M5。

### 8ab0bf71两板固定基线回归

run前缀`control-radio-resolve-`，后缀g301-20261105-r1、g305-20261105-r1；同一对上列
signed映像交换物理角色，均源3s、分别45.167767253／45.173797815s完整观察。
实际仍PSK4M/MCS10、14/13槽、A8/R6、250us源相位、1440B/10ms mono、60ms sink。
没有使用调试器改参数，没有用模型中的GFSK替代行绕过服务协商。

| G/T映射 | 正式RX G/T | 消费 G/T | 补零 G/T | native错误 G/T | dispatch迟到 G/T | late push G/T | PHY读回 G/T |
|---|---|---|---|---|---|---|---|
| G301/T305 | 292/300 | 286/296 | 7/0 | 7/0 | 1/0 | 0/0 | 664/664 |
| G305/T301 | 297/297 | 291/292 | 3/3 | 3/3 | 0/0 | 0/0 | 662/662 |

共2652次profile1的实际env/SED读回均mismatches0，原register_pair_pass与wire／安装
geometry一致；证明本轮已有PSK接受值仍正确进入新解析器和实际安装，不证明另一PHY
已通过真机协商或在线切换。正式内容bad／duplicate／reordered／overflow均0，各端
4帧CRC witness符合模式；G两轮原layered gate仍false，不拿这些窄计数覆盖复合失败。

1208源attempt全部归属执行Host post，最大due→exit2552us、3ms overrun0；1195次
RX发布/通知对账。entry服务最大2103us，不将其藏在源job数据之外或当作2ms服务界。
四端正常STOP/RELEASE result0，TERM/ACK对应，所列native/TXPD/buffer/queue及公开
pool0、credit2，submitted=programmed=returned=collected。回调→未消费差额6/4及6/5
均为停止后的公开cancel_after，不计成功消费。Host峰最高3604/8192B、overflow0。

G301 group235精确due现场：总迟到2009us，timer late44us、fire→enqueue605us、
enqueue→Host1098us、Host→检查262us。fire task18/priority5；原ordered_partition=false
及TIMEOUT保留。这次大区间在enqueue之后，不可把此前Swt_Task/priority0线索推广到
所有现场，也不能在交换后的另一映像/角色里查到tid18就冒充该次任务身份。
后续需要精确冻结当时任务/执行入口与全局FIFO等待，结合IRQ余段；本轮没有改优先级。
软件timer6函数静态布局核对另见relay-service-budget.md，尚未增加运行期kernel探针。

两次原control为unsupported/FAIL、exit1；离线runtime两次true仅证明日志/阶段观测，
不是质量或M0～M5通过。TX仍UNCONFIRMED、physical_bound_verified=false，无外部
时延标记或校准；无1小时/24小时、异常恢复、安全负面及完整普通SLE回归。
最终已装G305=node1、T301=node2，正常静止；没有外设/LA/GPIO变更。

源码提交、哈希、四次烧录、原UART/FAIL、独立结果、命令和静态ABI证据：
`artifacts/ws63-audio/radio-resolve-hardware-evidence-20261105-r1/`。
复现仍使用README中的serial_flash／control_campaign（会烧录/复位），然后分别执行
phy_evidence.py与wake_budget_evidence.py（纯离线）。本次入口基础可以提交，完整
响应与跨组资源、生产业务planner/peer关联及IOB运行更新继续未完成，goal ACTIVE。
