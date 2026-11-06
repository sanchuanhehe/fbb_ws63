# 定时 PCM 软件启停：子链路集成与源窗口总预算

2026-11-07，接续0c3878f2。完整 WS63 PCM goal ACTIVE，M0～M5和已批准的
4MHz/AUTO/stereo5ms/1440B/≤30ms目标未完成。保留320B/10ms、640B/20ms及现有
1440B定时候选；不把本模型列成新的无线能力或加密/恢复/互通验收。

最新状态（2026-11-07）：933b907a已完成两种物理映射的正常加密定时两流短测，不是M0～M5完成。软件门禁现按显式版本开放timed STOP/START；异常恢复/重配置仍独立未接入。最新硬件分账与剩余T端重启初期可交付预算见文末，以下早期“仍禁止/待实施”叙述保留其历史范围。

## 已有工作与本阶段接续

已有receive_init在新START推进native RX epoch、停止旧装配器并重建定时接收。
source_start要求新stream generation及TX安全静止，再resume；源origin依照新鲜native
counter/任务时钟重新选择，不把已接受wire instant或原生计数器归零。core STOP完成
清空旧接收/播放轴，后续有效完整SDU按新的完成时刻+已配置预算预缓冲。

但原测试未把这些真实子模块串成两个流：legacy restart只有320B/LOCAL路径，late-owner
测试的STOP最终关闭native通道，没有在同一ISO上再次START。当前builder仍明确禁止
service-timing+restart/recovery；本阶段先验证正确性和补预算，**没有直接解除构建门禁**。

## 新集成模型的边界

`tests/test_timed_restart.c`复用service/native边界夹具，链接实际core、service-channel、
service-timing、periodic、接收预算/迟帧和radio/business模型。两个无线角色分别执行
正常public START、owner方法、RX重建、source resume、public STOP及第二次START。
backend请求桥接和native/peer/clock/retirement由夹具提供；不是实际协调器/SSAP对端、
ROM定时器、射频或密码学实现验证。正式模型回调仍只由core在任务上下文调用。

| 场景 | 检查的实际契约 |
|---|---|
| 第一次和第二次START | 公共generation1→2，native RX epoch单调推进，已接受wire/原生组计数保留 |
| 重新选择源窗口 | 当前组收集已关闭，选择下一组；第二流从65535附近继续，不回到0或旧origin |
| 正常完整SDU | assembler在r1前持有，周期派发到正式core RX，再由绝对sink消费 |
| 完整迟派发 | 现有v3剩余播放预算，HOST_LATE保留；正式回调和实际消费分别计数 |
| 长虚拟暂停和SDU序号回绕 | 65535→0，使用新流播放轴；虚拟约655秒不是硬件运行时长/漂移证明 |
| 旧代次事件 | 拒绝旧TX完成、旧RX句柄、旧native epoch，credit不被旧完成重复增加 |
| 旧许可/旧空口counter | 旧v3许可不能建立新播放轴；新queue epoch不能救活陈旧空口身份 |
| 两种陈旧时刻 | 超1秒条件投影范围的counter按映射无效拒绝；近期但r1已过的counter按准入迟到拒绝，不把二者都称无线丢包 |
| STOP仍有在途TX | public credit保持占用；只有模拟native真实退休边界后Host take，再归还credit并完成STOP |
| STOP仍有未派发RX | 取消装配槽、归档统计，回调静止后允许新START；未将取消计交付成功 |
| 最后关闭 | 同一native通道完成两个流后退休，无公开/装配/模拟native资源残留 |

每角色两流共4个有效RX及4次sink返回；其中2个v3迟帧保留超差。每流一个TX经过public
复制、真实timed submit、模拟native退休及实际Host取完成，public credit从2→1→2。
这是一组确定性模型场景，不是双向100 SDU/s、1000次硬件启停、长测或99.9%指标。
定时器快照/调度及物理clock界未由这些模型证明，也没有移动r1/2ms/60ms。

## 修复控制层重启总源窗口预算

`audio_pcm_endpoint_duration_ms()`供audio_control的应用阶段预算使用。原实现只为
RECONFIGURE乘cycle数，普通STOP/START重启仍只返回一个源窗口。现改为已有
MULTI_CYCLES判定，计入两个重启窗口；单流及原重配置结果保持。

例如legacy fixture实际提交两轮各100个10ms SDU，总计划源窗口2秒；原helper返回1秒。
`test_pcm_restart.c`新增断言对照两轮实际模型提交数×周期，旧生产代码失败。控制层的
独立协议/建链余量仍另计；这个helper是**计划源窗口之和**，不是首末实际生成跨度或
STOP/START包含等待的整个墙钟时长，不能用来替代CYCLE实际时刻记录。

没有变更标准PCM报文、wire instant、A/R/FT/G/P、PHY、缓存、credit/队列、实际STOP
期限或资源静止门控。最大配置86400000ms×3仍在uint32范围。未用总预算增加来延长
逐操作2秒保护期限或吞掉已有超时/失败。

## 软件结果与失败纠正

- host-timed-restart-integration-20261107-r4：279/279 ASan+UBSan，先验证两角色两流的
  组合；此时尚未加入回绕/新预算回归。最终r5默认279/279、pool-r1为280/280，包含
  长虚拟暂停/65535→0、旧完成/epoch/许可及两类陈旧时刻，ASan+UBSan通过。
- host-timed-restart-duration-before-20261107-r1保留2个失败。public_pcm_software_restart
  对照200个真实模型提交的预算断言是生产缺陷负例；另一个新夹具错误地把超投影范围的
  古老counter期待成准入迟到，是夹具原因误分类，不能算第二个生产缺陷。
- integration-r1编译失败来自把receive_clock.valid误写成anchored；r2链接漏了共享
  radio-planner目标补充。将新目标放入已有公共target处理之前以复用配置，未重复维护
  一份planner实现。r3断言错误地要求已关闭的当前窗口可选；按既有strict collect规则
  修正为下一组，并使虚拟clock/收集/SDU时刻一致；没有放宽生产门槛。
- 上述过程失败、旧C、JUnit/命令/日志均保留，不能将它们描述成无线或硬件失败。
  新模型不改变既有late-owner/service timing测试的默认入口、ABI或边界。

复现（均不访问设备）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
# 已生成的主机build可只执行新场景；不把主机结果当硬件成功
ctest --test-dir artifacts/ws63-audio/NEW/build -R timed_public_core_service_restart_generation_and_credit --output-on-failure
```

SDK验证使用已有明文320B/10ms两流重启入口，仅构建/审核，不烧录或复位。最终源码快照、
ELF/固件/预算及哈希另在阶段proof列出。设备仍21314125 G305/T301正常静止；不把它们
的旧单流加密结果作为新源码或timed restart的硬件结果。

## 接下来的完整接入（仍未完成）

1. 以明确版本接入timed+restart候选，保留旧模式；逐流保存真实源首末、origin选择、
   正式RX/消费及统计的原始代次，解决当前单流quiet报告在新START覆盖旧上下文的问题。
   不能仅解除builder限制或重标旧记录，然后把单流验收器的失败改成通过。
2. 复用正常协调器/SSAP START、STOP及成功响应的顺序，完成两板加密定时两流和角色交换；
   不重置Controller时钟/计数/nonce或注入anchor，不以core模型的backend完成代替真实响应。
3. 继续异常回收/断链自动恢复和取消；旧队列、许可、时间轴及未安全退休TX必须隔离。
   当前正常同通道重启模型不是父链重新建立或受控故障恢复。
4. 参数改变仍走正常协商/约定生效与在途过渡，再接业务planner。Host/clock可靠界、
   新deadline替换分支的硬件覆盖、RX根因、物理E2E、安全/SLE、1000启停/100恢复和
   1h/24h验收全部保持未完成。原goal不收缩为本里程碑。

最终SDK与审核证据（本轮没有设备操作）：

- build-restart-duration-node{1,2}-20261107-r2均成功；完整argv/cwd与源码快照保留。
  两模型与两SDK的281份C/H/CMake逐字节一致，新主机fixture不在firmware map中。
  SDK为明文320B/10ms、两轮各1秒；不是timed+restart，也没有用它冒充加密重启验证。
- 两端实际FUNC `audio_pcm_endpoint_duration_ms`均为`li a0,2000; ret`，控制流程有真实
  调用点；不只核对源码表达式。node1 signed SHA256：
  d95bbbbd724910c802785d329b04140bcf462b936eca729ad3e042c2ecd7bbf2；node2：
  c9599ee407a900857747650978349e3ddca5c5bd56d798182952f8de3891b994。
- 早期node1 r1完成SDK产物但外层驱动在link审核拒绝，manifest未完成，记作驱动失败。
  此多流配置的GCC把report_totals/full内联到真实`report.part.10`。补充限定的审核分支：
  原report_totals不存在时，仅接受唯一numeric report.part.N FUNC及真实
  pcm_endpoint_poll_owned→该report的调用，仍检查其stop snapshot调用、所有原RX门控
  及frozen admission报告边界；没有为报告符号人为修改固件noinline或跳过安全检查。
- 新审核按实际FUNC地址/大小读指令，反例覆盖缺调用、错误caller、相邻text/data样式
  指令不能补函数内调用，以及重复folded FUNC。无actual ELF的旧合成入口不授予折叠
  例外；独立report_totals路径结果保持。r1失败及独立复核保留，r2重新完成正式驱动。
- timed-restart-tools-20261107-r2.log为108项service timing/restart/profile/control回归，
  包含新增反例；r1的33项初测也保留。ROM/packed timer及现有absolute-rearm审核均通过，
  这是静态/模型证据，不是其未覆盖分支硬件执行。
- 此**明文320B重启配置**的组件SRAM输入94905B、RW94877B、代码/RO155656/155788B；
  所选OPEN2688B、endpoint poll112B、folded quiet report144B、duration helper0B。
  它与已部署1440B/加密/观测候选的特性配置不同，不据差额宣称节省内存。仍不含全机
  padding、厂商完整内存、动态资源、Host栈/IRQ/context或Controller EM；没有完整峰值。

子链路模型沿用late-owner夹具的late response1000us、clock error100us条件输入，不是
已部署候选的3000us/0配置，更不是可靠物理界或服务保证。本文结果限所有权/代次/
绝对轴的组合场景，不据它升级任何H/E、SERVICE、时延或能力声明。

完整旧失败、源码、模型、SDK/ELF/map/固件、工具及独立proof/哈希校验在
artifacts/ws63-audio/timed-restart-integration-evidence-20261107-r1；commit-receipt记录
最终源码提交。原始数据不入Git。下一小里程碑按上文1～4接续，完整goal保持ACTIVE。

## 2026-11-07 接续：按 START/STOP 冻结时间与原因账 v1

本次重新核对 HEAD f5cc295a、未提交修改和全局进程；没有 WS63 构建或实验在运行。
保留原有 .gitignore 与 tools/iso_probe 的无关修改。10002 §6.5.3.2.2/图21及30003表6
复用已核实页面和完整抽取，再核对两个原 PDF/全文 SHA256，均与时间合同中的版本一致。
证据为 artifacts/ws63-audio/cycle-time-standards-r1.json，不重复建立时隙计算器。

最新源码已具备时间合同 v1、完成区间 v2、绝对接收播放轴和 v3 剩余预算；
review_business 的 receive-budget 分支也已使用 FROM_COMPLETION，不再把完整缓存重复
赋给交付后 sink_delay，timing_specified 仍为0/UNKNOWN。不能按旧文档将这些列为未实现，
也不能把声明的 H/E 或有限最大样本升级为可执行 AUTO 证明。

目前真正缺口及接续顺序：

1. 先保存多流时间/失败原因的原始身份。本阶段完成该软件观察接入；构建门禁保留。
2. 接入正常协调器的加密定时 STOP/START，逐流核对源、回调、消费、原生退休、credit，
   然后两板交换角色。已有子链路模型不替代正常 SSAP 请求/响应或硬件验收。
3. 根据可关联的任务等待/不可抢占/重复排队证据优化；不先换2ms、移动r1或加大缓存。
4. 同一预算继续贯穿业务选择、协商、安装与观测；正常更新需明确旧/新时间轴、在途帧、
   代次、失败回退和资源静止。安全、普通 SLE、恢复及长测保持原门槛和未完成状态。

### 记录契约与实现

实现位于 app/audio_pcm_endpoint.c。已有 CYCLE 的累计语义、SOURCE_RUN 的末流语义、
APP_RX_DEVIATION 的 endpoint-lifetime 语义全部保持；新增记录不重标这些旧记录。
只有已有 MULTI_CYCLES 构建产生下面的 v1 记录，均在最终静止报告中输出，不逐帧打印。

| 记录 | 身份、单位和边界 |
|---|---|
| CYCLE_TIME | 原 START 的 parent/session/stream generation、格式、观察 START 至完成 STOP。本地TCXO；不是源持续时间、native epoch或精确协议r1 |
| CYCLE_SOURCE | 将原 source_run 在 STOP 保存到所属流；生成返回后实际首末、索引、首次源关闭观察及原因。零生成不虚构跨度，不用观察窗口或配置时长代替 |
| CYCLE_RX | 在已接受 START 读取计数基线，完成 STOP 用既有静态 scratch 求差；accepted/delivered、消费、取消、过期、补零/跳过和消费返回各自分账。不会将 core lifetime max 相减来制造每流最大值 |
| CYCLE_REJECT | 同一期间公开有效性门控的尝试数，保留UNKNOWN/内容无效/不完整/Host迟派发。不是空口失包计数，不能与周期装配器的SDU/片段数直接相加 |
| CYCLE_LATE | 每流v3拥有副本的接受、正式派发、sink选择/返回、取消及过期。保留HOST_LATE超差，资源退休不等于消费成功 |
| CYCLE_APP_DEVIATION | 每流内容校验有效的正式任务回调入口相对本地target分布，保留原generation；epoch=0明确不是native/assembler epoch。原累计分布仍继续记录 |

valid=0表示计数发生倒退/观察不可用，不做无符号回绕；frozen只表示 STOP 后公开核心 READY、
公开池0、credit2，不声明 native TXPD 已释放、原生静止或整条生命周期已完成。
START/STOP 的新计数读取使用原有 static cycle_snapshot；不在共享 Host 栈放另一份完整
stats。没有新 PCM 池、堆、时钟读取或应用调用，固定元数据与额外计数/复制仍有非零成本。
每回调额外更新一个有界分布，不把它的有限最大值称为上界。

同一四条 RECEIVE_TIME 样本改为按计划流数预留，不能由第一流用尽或覆盖仍待消费的身份。
两流v3模式各预留一条普通和一条迟帧；未出现的类别保持缺测，不偷用后流份额。三流份额
为2/1/1，后两流没有额外迟帧份额；单流原2普通+2迟帧策略不变。每条实际消费关联仍使用
parent+generation+sequence+frame，补零和过期不标成成功消费。四条只作见证，不代表全量。

构建记录 pcm_cycle_time_version=1，两端 campaign 显式同版/同多流边界才接受，旧缺字段
视0；0/1混合、bool冒充版本、无正式多流配置均拒绝。这没有解除service-timing+restart/
recovery现有门禁，也没有增加无线能力或改变线上PCM、A/R/FT/G/P、2ms/60ms策略。

独立只读入口复用 tools/ws63_audio/pcm_restart_evidence.py：

```sh
python3 tools/ws63_audio/pcm_restart_evidence.py SELECTED_BOOT.uart.bin --expected-cycles 2 --receive-budget
```

输入必须是单次选定启动/endpoint lifetime，期望流数取自实际构建。observation_pass只表示
完整记录/原代次/公开副本账和局部分布一致；非零迟到、过期、补零依然逐项保留，
full_acceptance/physical_bound_verified永远false。原restart_observation及总验收器不放宽。
该工具不核实RF丢失位置、TX native账/credit、完整内容、正常线上协商或物理E2E；这些仍需
原独立验收与正式回调/外部同序号测量。两端未校准TCXO不能直接相减。

### 新主机边界与过程失败

新增 test_pcm_cycle_time 运行实际 core/endpoint，两角色各两流，每流12次内容有效正式
回调，序号65535→0。实际源首末跨度均112000us，不把配置1秒或170ms STOP窗口当源跨度。
正常第一流12次sink返回；第二流刻意停止任务轮询后仅8次返回、4次过期/跳过，v3四帧
中3帧过期，保留未消费标记及绝对轴。第二流4种公开无效原因各1次，第一流保持0；
旧句柄拒绝、旧快照冻结、样本份额和计数倒退显式覆盖。

过程记录不覆盖：r1新夹具reason窄化缺显式uint8_t导致编译失败；r2错误期待一次170ms
轮询仍消费全部帧，修正为正常/故意饥饿两组；r3给非零length传NULL先被参数门控拒绝，
应提供合法缓冲才能测试有效性门控。这些是新测试错误，不是三项生产根因。
工具r1错误要求所有记录一致换parent也应失败；应测试单处错代次，不能固定合法板号。
直接运行ASan二进制的初次独立导出未禁用LSan，ptrace限制使进程非零；旧stdout虽可解析
也不计进程通过。r2导出使用与正式host驱动相同的detect_leaks=0，并保留命令/exit/stderr。
最终模型、工具、SDK、内存及哈希结果见本节后续证据记录；均不冒充硬件结果。

最终软件证据：

- host-cycle-time-20261107-r4 默认280/280、host-cycle-time-pool-20261107-r1 大池281/281，
  ASan+UBSan通过（LSan按已有ptrace限制关闭）。新增测试之外的r1边界、播放期限、
  失步/新流、旧事件、停止取消、credit和资源模型继续通过；不是本轮硬件复测。
- cycle-time-tools-r3.log：112项相关工具测试通过；覆盖新记录缺失/重复/版本/范围、
  错身份/未冻结/坏账/假源时长/分布重标、typed成对配置；原legacy验收函数源码完全相同。
  原HOST_LATE、播放过期和UNKNOWN非零可以与观察对账一致共存，不转成质量通过。
- 独立导出cycle-time-model-node{1,2}-r2.uart.bin及JSON，从实际C模型打印解析每流信息；
  两角色各有第一流12回调/12消费，第二流12回调/8消费/4过期，不隐藏故意失败。
  每流12次实际源生成，首末112000us；这不是无线持续100 SDU/s或配置1秒的硬件结果。
- build-cycle-time-node{1,2}-20261107-r1成功，分别489/489、488/488 manifest文件匹配；
  最终两模型及两SDK各282份C/H/CMake与冻结源码逐字节一致。固件仅使用已开放的
  明文320B/10ms、两轮各1秒restart入口，未将未开放的timed+restart组合偷偷编入。
  node1 signed SHA256 fa27dc1c6f5090d4cb77ac6f6060c61f9f8820d92f46c30e9cab7ac4ddf27f3c；
  node2 ce3e4f3dd19d60fde2d0b2db409874ac4181bba515f48bd273c00c7c3a534e3a。
- 此相同CLI特性配置相对f5的restart-duration基线，组件SRAM输入95465B/RW95437B，
  增加560B静态观察元数据；非SRAM代码/RO158989/159121B，各增加3333B。
  timed receive+restart额外每流分布的真实设备内存/执行成本尚未由本SDK测得，不能
  将560B套用到未来组合。仍非全机RAM/动态峰值/Controller EM/完整Host栈预算。
- 实际ELF所选OPEN预约仍2688B，event入口32B、endpoint poll112B、audio_get_stats16B；
  quiet report.part.10为144B并真实调用report_cycle_time.constprop.15（96B）。
  这些是函数入口/所选路径静态证据，不包含全部间接调用、ROM、IRQ/context或printf，
  不能当完整峰值或8KiB/7KiB硬件门槛通过。本轮没有新设备栈水位。

完整命令、源快照、标准哈希复核、原始模型/工具/SDK日志、固件、stack审计及独立proof：
artifacts/ws63-audio/cycle-time-evidence-20261107-r1。index/verification与提交后的
commit-receipt记录来源；正式源码/工具/本说明入Git，原始数据保留在artifacts。
SDK完整argv/cwd另见两个build目录的driver-command.json，复现需使用新输出名。

本轮没有烧录、复位、逻辑分析仪或ES8311操作。硬件保持21314125 G305/node1、T301/node2
静止。下一里程碑先完善原生侧逐流快照/正常协调器接入，再按正常协议执行两端加密
定时启停和交换角色；该项、参数正常更新/自动初选切换、Host/clock可靠界、外部E2E、
安全负面/异常恢复/SLE及1h/24h、1000启停/100恢复全部仍未完成，goal保持ACTIVE。

## 2026-11-07 定时加密重启候选与 START 准入边界 v2

接续92241bbf。当前无WS63实验；唯一未识别Python进程经/proc核对属于另一个工程，
未中断。新增显式 --pcm-timed-restart / pcm_timed_restart_version=1，要求既有secure/
1440B service-timing、receive-budget、v3 late、source-budget/jobs及显式每流时长。
普通legacy入口保留；没有该版本的secure+restart仍拒绝，recovery/reconfigure/故障注入
等门禁不因本候选解除。首次使用两流各3000ms，配置总源窗口6000ms；不是实际源时长。

平台只读 ws63_service_channel_stopped 要求原Host所有者、原stream、通道ready、无
working/streaming/装配槽、native TX暂停且无queued/inflight/DONE，Host take后free2。
不满足时输出不变。快照保存原parent/stream/native OPEN epoch/RX epoch、实际选择的
source counter、逐流TX attempts/accepted/rejected及parent累计RX/原因；STOP后调用，
不是ISR回调或Controller指针接口。ISO仍安装，两个TX描述符/缓冲可继续保留；native RX
仍能产生有epoch的记录，不能把该快照叫ISR/RF静止或整个ISO已释放。最后RELEASE另核
原生TXPD/缓冲、队列、TERM ACK及crypto退休账。记录失败结果保留，不能清零后报成功。

实际core/service组合模型补充：有在途TX时BUSY且输出逐字节不变；实际取完模拟原生
完成后快照可用，两个流保留同native身份、递增RX epoch和source counter；旧代次/ISR
拒绝。native/时钟/peer仍是夹具，没有用模拟完成冒充正常协调器/加密硬件结果。

构建r1两端均完成但未部署。期间补查发现上轮v1观察存在真实漏账：核心正常允许
READY/pending START先接受有效RX，而endpoint在START完成event才取计数基线。
负例实际得到accepted=0、delivered=1、cancel_after=1，valid/frozen仍1。证据为
artifacts/ws63-audio/timed-restart-start-ingress-before-r1.{log,json}；不是空口丢包、
重复释放或credit丢失，不能只放宽验收器消除。独立负例句柄两个字段用位置初始化且
第二代刚好均为2；正式回归改为显式.generation/.id，保留原负例及后续编译窄化失败。

修复在audio_request(START)已接受、尚未返回Host worker/执行backend之前，使用原有
静态scratch读取基线并保存当前core generation。START完成event只验证该基线身份，不
再次覆盖；没有相应请求观察则valid0，不编造已知起点。没有改公共预START准入、播放
时钟、停止策略或任何协议响应。正式测试两种角色均在待完成START中注入有效帧，之后
完成START/STOP，核对accepted1=delivered1=cancel_after1，实际消费0。

此覆盖语义使用 pcm_cycle_time_version=2。CYCLE_TIME/SOURCE/RX/REJECT/LATE全部明确
version2；request_us是接受请求返回后、计数快照之后的本任务TCXO观察，不是精确API
线性化时刻。原start_us仍是成功START event观察，end_us仍是完成STOP观察，不挪用为
request或RF时刻。request_us≤start_us；CYCLE_RX等delta现在包含待完成START的拥有副本。
原v1原始记录/判据保留，解析器显式选择1或2，mixed/boolean版本拒绝；APP分布及
RECEIVE_TIME的自身v1/v2/v3语义保持，不重标已有流或source reference_us。

新增CYCLE_NATIVE/TRANSPORT/PERIODIC v1是上述暂停边界的原值和parent累计原因。
离线timed_restart_observation复用旧正常wire START/STOP顺序检查和最终native ledger；
另按两流真实generation/格式核对所选4+4条正式PCM CRC见证，不把控制器退休当对端收到。
周期cause分别求差，原Host late/UNKNOWN/过期与旧1秒明文判据仍保留。整体M3/M4/M5、
时钟界/物理E2E/质量指标和完整安全不由observation_pass授权。

过程中还保留：错误将320B endpoint夹具编译为1440B radio profile，被原guard拒绝，
未放宽guard；工具夹具缺relay依赖、缺AUDIOCTRL前缀的错误已修正。r2临时构建驱动曾
误替换基线目录而在启动前失败，未重启或打断任何活实验。最终模型/工具/SDK、后续设备
操作与实际结果在下文续记；此前所有r1/2ms/60ms/无线/池/credit配置保持原有对照。

最终软件阶段（尚未新烧录）：

- host-timed-restart-native-20261107-r5：280/280，pool-r3：281/281 ASan+UBSan；
  含真实service STOP快照和两角色pending-START首帧回归。r4/pool-r2因新夹具误用句柄
  位置初始化触发-Wconversion，保留失败；生产句柄契约未改，改为显式字段后通过。
- timed-restart-native-tools-r5.log：116项通过，typed版本/依赖/工作前拒绝、v1/v2
  区分、暂停资源/计数/RX epoch/源码选择/CRC见证及坏账反例；旧1秒明文验收函数未改。
- node1/2 r2 SDK成功：两端283份C/H/CMake与最终两模型及冻结源码逐字节一致；
  manifest分别522/522和521/521文件哈希匹配。实际event→session_stopped→
  service_channel_stopped→native quiescent/capacity调用均在对应ELF FUNC内存在。
- node1 signed d0765e38fe36ea253ffd01834d194d51ac7c18f439a1f493c999cd96fc47004d；
  node2 a90f3baa4889578cd5fa5ef8523192eed913118ea5b39564048dc7481550c536。
- 当前完整特性配置组件SRAM输入156396B/RW156368B，非SRAM code/RO218082/218220B。
  所选OPEN2752B；event32B、endpoint poll128B、stopped getter48B、桥接0B、冷报告
  144B+stream report128B，各自是函数入口/选定路径，不是全栈/全RAM或7KiB硬件门槛。
  不与明文/单流的不同特性配置直接相减来声称优化或整体预算已验证。
- 新语义v2独立解析实际endpoint C输出，两角色各两流的112000us真实模型源跨度、
  第一流12消费、第二流8消费/4过期全部保持。source跨板时间、物理漂移/E2E仍未证明。

源码/原失败/构建/固件/命令/静态审计/独立proof位于
artifacts/ws63-audio/timed-restart-native-evidence-20261107-r1，提交后receipt标记源码版本。
两端各3000ms的加密定时重启、正式callback/sink、角色交换和最终资源账接下来才做。
本软件结果不关闭M0～M5、AUTO/正常参数更新、恢复/安全负面/SLE及1h/24h/循环验收。

## 2026-11-07 933b907a 两角色正常协议硬件短测

固件源码933b907ad928365a333562a83d9c6fb95db6402e，使用上节两个r2 signed固件；仅授权应用分区
烧录和nRESET。先G301/T305，再G305/T301，镜像node1/node2随角色交换。每端两轮
显式3000ms源窗口，通过实际协调器/SSAP START与STOP成功响应，不使用调试器写anchor、
原生counter、核心状态或假完成。每端仅一套ISO OPEN/最终RELEASE，两个流public代次
1→2，原native epoch保留、RX epoch1→2、实际source origin counter递增，counter faults0。
这是有限的正常重启/保护安装及资源观察，不是完整安全/nonce审计或故障恢复。

| 映射 | PCM方向 | 源实际生成SDU | 正式内容有效回调 | 数字sink有效消费 | RX异常描述符记录 |
|---|---|---:|---:|---:|---:|
| G301/T305 | 301→305 | 600 | 596 | 592 | 2 |
| G301/T305 | 305→301 | 609 | 593 | 583 | 3 |
| G305/T301 | 305→301 | 600 | 596 | 588 | 3 |
| G305/T301 | 301→305 | 603 | 595 | 585 | 0 |

实际格式48kHz/LE24/mono、1440B/10ms、每方向100SDU/s；4MHz/MCS10，已接受14/13
槽、A8ms/R6ms/FT1、接收目标缓存60ms、原2ms工程门槛和v3声明response3000/E0均不变。
不把mono10ms当成已批准但尚未通过的stereo5ms/≤30ms，也不替代320B/10ms旧对照。

两轮观察窗口分别60.174081s、60.204574s，**不是60秒连续PCM**。各源流实际生成首末
观察跨度：G301 2.990161/2.990297s，T305 3.029089/3.039637s；G305 2.990119/
2.990405s，T301 3.029703/2.979599s。T的停流由正常对端控制到达，不能假设每流严格
300帧或两端同时停止。source first/last均为生成函数返回后的任务观察，仍含读钟/抢占误差。

### 分层对账及保留的失败

- 2412生成=2412 native接受/装载/安全退休/Host取回；公开TX_OUTCOME为2412
  UNCONFIRMED，completed/failed/expired/cancelled0。没有把对端收到了就改报TX成功。
- 原生RX排队、任务取出及释放均2405。源生成与原生排队计数相差7，位置仍UNKNOWN。
  RX异常描述符8条，完整签名8001:3、8008:4、a000:1，overflow/saturated/missing_done0。
  8条异常并非7个缺SDU的逐帧说明，更不能命名成CRC/MIC或WS63 TXPLD_FLUSH。
- 2405进入队列后=17停止期Host拒收+2388装配尝试；2388=2387准入成功+1准入迟到。
  2387=2383周期派发+4装配器停止取消；2383=2378原本有效+5完整迟派发。
  5迟派发中2在既有播放预算内保留并正式消费、3仍LOST；正式有效2380=2378+2。
  这些是当前单PDU模式的记录/SDU分层账，未把停止取消或被拒绝载荷当正式收到。
- 2380正式有效=2348有效sink返回+32正式回调后停止取消；公开过期0、返时观察无效0。
  补零8不计有效消费。正式回调相对条件local target+2ms超差40，原counter/FAIL全部保留。
- 内容校验bad0、重复交付0、源跳过/公开提交拒绝0，原生/公开队满0、ISR应用回调计数0。
  独立CRC检查32条正式CYCLE_SAMPLE见证；没有独立捕获全部2380份完整载荷。
- 最终四端公开池0/credit2、native queued/inflight/DONE0、实际TXPD/缓冲0、正常TERM
  及材料退休均可对账。每个STOP的native TX free2/paused1，保留安装中ISO；最后RELEASE
  才结束安装。Host峰3448/3620/4020/3448B，size8192、overflow0；非所有路径峰值证明。

队列后分账使用新timed_restart_rx_balance，复用原始行解析与已有周期cause契约；明确
只支持已核实单PDU、无非法/重复内部片段分支，未覆盖路径返回UNKNOWN/不一致而不造账。
新timed_restart_pair按调用者指定的同次正常START/STOP序列做两方向**计数**关联，保留
source/receiver各自代次，不假设两端代次号是全局身份。仅在发送端自己的时钟上作
first→last/first→close差，绝不相减两板时钟，不用于同帧延迟/脉冲关联。

有效PCM共3427200B；每流“正式有效字节/对端源first→close观察时间”为139818～143998B/s，
包含启动/停止边缘，不是PHY峰值或长期保证。源生成到正式回调总缺额32仍保留：队前
UNKNOWN7、停止拒收17、装配取消4、准入迟到1、迟派发LOST3；不将其全部叫无线丢包，
这是计数差额分解，不是逐SDU归因；停止期丢弃记录未全量复核内容/身份。也不为了达到99.9%擅自删掉停止边缘的分母。原两个control-result均FAIL；观察账一致
不是传输质量、标准时限或M0～M5通过。

本地软件完整重组→sink回调返回观察约59936～67736us；这不是跨端生成→消费。
没有新LA波形、物理clock error界或校准E2E，不能判定≤100ms/≤30ms。E0只是原声明，
2ms仍为本地工程门槛；每流APP分布与累计消费分布保持各自范围，不拿累计max作每流界。

### 恢复开始时的具体时间缺口

两种物理映射的T端第2流均见对端所选首组counter336的完整迟派发。T305的成功START
事件观察比该条件local target晚9084us，判定晚9572us；下一组337准入晚3006us。
T301同两组336/337的START事件分别晚15984/6016us，判定晚4899/6508us。3个迟派发
LOST的v3结果均为unavailable，不能建立不存在的首帧播放轴；另2迟帧已有轴并消费。
丢弃后的SAMPLE length0/statusLOST是输出语义，不能据此说没有完成重组。以上是同一T本地时钟比较及正常counter关联，非跨板时间差、物理r1误差或已证明CPU根因。
原生BEGIN/周期目标可早于合并后的public START完成；“接收路径已安装”和“正式应用可
运行”不能视为同一时刻。源正运行时coordinator的待完成START、任务服务机会及初始
时间轴仍需进一步核查；不能只改4ms或移动r1消除这组失败。证据resume-availability.json。

下一优先在不变baseline下追踪T恢复START的正常协调器步骤、RX装配/派发及Host等待，
将首次可交付预算与稳态响应分开，再接正常参数更新/在途代次及business planner。
当前timing_specified/Host/clock证明仍UNKNOWN，不提升AUTO。timed异常恢复/取消仍有
独立门禁；错误密钥/MIC、普通SLE完整回归、1000启停/每角色100恢复、1h/24h均未完成。
没有用本次STOP取消数推断deadline替换刷新分支已在硬件覆盖，也未触碰ES8311/GPIO/LA。

原始源码/固件与软件索引沿用上节；本轮flash metadata、完整raw UART、reset offsets及
边界收据、timeline、原control FAIL、初始观察、加强后的independent-r2/paired结果、
RX owned签名与独立proof/index保存在
artifacts/ws63-audio/timed-restart-native-hardware-evidence-20261107-r1。
最初status审计缺owner而拒绝，不是硬件失败；按child的真实generation/handle复核后
分布完整。初次临时分析的空RX_EVENT_BUCKET列表不是RX_STATUS_BIN统计，后者单独核验。
最终118项工具测试涵盖异常boot、未释放队列、错源/代次/格式、坏账、最终END不匹配，及
平移一端源时钟原点不影响配对计数/源本地速率；原旧1秒明文验收函数未改。
复现命令见tools/ws63_audio/README.txt；r6日志和command.json明确模块清单，先前117项
日志仍保留，不将工具模型通过写成硬件质量通过。
当前G305/node1、T301/node2为933b907a r2，源与捕获正常结束，完整goal保持ACTIVE。

## 2026-11-07 START 同轮提交与阶段预算 v1（软件候选）

接续cdc58b14/933b907a，未重跑或覆盖上一轮两映射raw/FAIL。当前正常协调器有一处明确的
额外Host等待：`audio_session_backend::start`消费成功remote_result、设step2后无条件BUSY，
必须下一轮完整Host poll才读到source_start修改后的owner状态。初次s快照在消费响应前，
不能直接复用，也不能自行把streaming置3。这是源码与模型可复现的等待，不是已测出的
9.084/15.984ms全部原因；两条旧T端日志均另有真实START cannot-execute(0c)和重试。

现在仅在成功remote_result（含实际source_start）后重新调用真实service observe。核对
parent、stream generation、fault、ready、associated=3、streaming=3、无pending opcode/
follow；安全构建再核正确已鉴权子链。满足才向实际core排入完成，core原token/代次与
任务应用事件/RX阶段照旧；另一方向未就绪、STOP/释放正在排队或资源暂忙仍BUSY，负响应
仍用新正常请求重试。没有伪造对端响应、提前发送PCM或调试器状态写入。

新增固定大小value-only `ws63_start_observation`，只在START操作记录，不逐帧统计/打印，
不申请堆、不新增任务/credit/队列。平台getter验证真实Host任务、精确parent/stream，
错误不改输出。定时两流端点在实际START事件取值，媒体结束后每流输出CYCLE_START v1。
观察者的坏时钟/饱和使证据无效，不改变正常协议结果；它不替代操作超时或安全检查。

| 字段 | 实际边界、限制 |
|---|---|
| request_us | core worker调用backend_request接受START；不同于公开API返回后CYCLE_TIME.request_us |
| first/last_poll_us，polls0/1/2 | start函数入口；0准备/发请求、1取响应、2等实际就绪 |
| gap0/1/2_us | 进入相应阶段这次poll距上次start poll的最大间隔；含任务工作及调度，非CPU独占/WCET |
| request_first/last_us，attempts | 正常remote请求API接受后；不是空口发送完成 |
| reject_last_us，rejections | 消费真实cannot-execute结果后；保留重试，不能改成成功 |
| response_us | remote_result成功返回，已经包括source_start；不是SSAP报文到达时刻 |
| sink_us/source_us | 首次读到本代次owner对应streaming位；不是最初ISR、收包或精确安装瞬间 |
| completed_us | 成功排入core完成之后；不同于CYCLE_TIME.start_us的应用START事件观察 |

以上均本机TCXO任务观察，含读钟/抢占误差，不相减两板时钟；没有证明物理误差上界。
`pcm_start_commit_version=1`标明新正常提交语义；只有显式timed-restart输出
`pcm_start_budget_version=1`。paired工具检查类型、版本、依赖和两端一致；旧缺省0仍能
复核933原结果。新CYCLE_START行必须配对显式版本，不能依UART自行宣称支持。新只读
解析保留已有晚交付/UNKNOWN/资源与原质量FAIL，full_acceptance始终false。

ASan+UBSan模型：host-start-commit-20261107-r2 298/298、pool-r2 299/299。
新增两无线角色×9模式覆盖同轮正式RX/START事件、sink未就绪、真实负响应、observer单次
坏时钟不使协议故障、消费结果过程中parent/stream/fault变化、pending STOP及not-ready；
旧模型同时继续验证STOP/RELEASE、回调异步停止、旧事件、credit和安全状态。
start-yield-negative-20261107-r1只在冻结副本恢复无条件BUSY，两个ready模型均按预期失败，
证明旧额外等待能被新断言检出；非硬件延迟或根因证明。第一轮host/pool-r1各8个新模型
失败是夹具误把首帧START完成+同步两事件仅算1，GDB核实r=OK、STREAMING、received=1、
6事件对原4；已按类型核两事件。原失败源码/log保留，未修改旧产物或放宽协议质量门槛。

正式工具测试119项，复现与输出见tools/ws63_audio/README.txt。SDK/ELF/内存及新硬件结果
独立记录在start-commit-evidence-20261107-r1；没有完成的层次不能拿模型通过替代。
下一步保持1440B10ms/原PHY、A/R/FT、r1+2ms、B60ms及原对照，用两板角色交换观察
START各阶段与首次r1之间的实际可用预算。首帧无既有播放轴、长时间待响应、Host不可
抢占前缀仍须定位；本改动不允许迟首帧凭空建轴，也不授权更改r1、容差或双算缓存。
物理LA/E2E、正常参数更新/在途时间轴、AUTO、安全负面/SLE、异常恢复与长测仍未完成。

本候选两个SDK构建完成，分别526/526、523/523文件哈希匹配，285份组件C/H/CMake与
当前源码及主机冻结副本一致。signed固件SHA-256：node1
89b9a06eda0c6aec4656f16a772a6fe88123b4962405b7cb0a531bec2a368311，node2
e92a9c3108f60d1a9f58e901e001a6606d39dc49830ddd31f8dac5cb4d49f535。
复用stack_audit核选定OPEN驻留2752B；coordinator poll入口144B、getter16B、平台getter16B、
冷report_cycle_time176B，编译器.su与ELF入口对照留存。组件SRAM输入段156868B/RW156840B，
较933增加472B（固定观察存储及布局），非SRAM代码/只读219462/219600B；不是整机RAM、
动态峰值或含ROM/间接调用/上下文保存的最坏栈上界。软件阶段没有新设备烧录或实测栈水位；
当前板仍是933的G305/T301。原2ms/60ms、无线参数、PCM标准载荷和旧失败均未改变。

## 2026-11-07 b0e2966b 两角色硬件 START 分段复核

固件源码b0e2966bd2166effa0ef60291c8ed929c7cdeb0e，使用上节两个signed image。
顺序G301/T305、G305/T301，每端两段显式3000ms源窗口，正常SSAP START/STOP、一次
ISO OPEN/最终RELEASE；4MHz/MCS10、14/13槽、A8/R6/FT1、1440B/10ms mono LE24、
B60ms、r1+2ms及v3 H3000/E0均未改。不是stereo5ms/30ms或普通320B能力验收。
四个flash metadata与image/package均核对，reset后单boot由保留offset选择，未复位两流
之间或调试器写入控制状态。两份原control-result均FAIL，独立观察/账一致不覆盖它。

| 映射 | 方向 | 实际生成 | 正式有效回调 | 有效sink返回 |
|---|---|---:|---:|---:|
| G301/T305 | 301→305 | 600 | 597 | 589 |
| G301/T305 | 305→301 | 603 | 591 | 581 |
| G305/T301 | 305→301 | 600 | 590 | 582 |
| G305/T301 | 301→305 | 603 | 590 | 580 |

每源首末生成任务观察跨度：G301 2.990485/2.990385s，T305 3.020388/2.990306s；
G305 2.990614/2.991047s，T301 3.018991/2.989890s。采集窗口60.018328/60.004972s，
不是60秒持续PCM。总有效PCM3409920B，正式字节/源本机first→close观察时间
140310～143500B/s，含流边缘且非PHY容量、持续速率或两个时钟相减。

- 2406生成=2406 TX接受/装载/安全退休/Host取回=2406公开UNCONFIRMED；其他TX结果0。
- 原生RX排队/交付/释放2388；队前计数差18仍UNKNOWN。异常描述符21条，完整签名
  8001:12、8008:7、a000:2，不与18个缺SDU一一对应，不改名为CRC/MIC/flush。
- 2388=12停止期Host拒收+2376装配尝试；2376=2374准入+2准入迟；
  2374=2370派发+4装配停止取消；2370=2367原有效+3迟派发。
  3迟派发中1已有播放轴并保留消费、2仍LOST。正式2368=2367+1。
- 2368正式有效=2332数字sink返回+36正式回调后停止取消。zero18不计有效接收；
  APP超条件local2ms32仍失败，公开过期及consume_return_invalid0。内容bad/duplicate0，
  源跳过/公开提交拒绝0；32条CYCLE_SAMPLE独立CRC见证，不是2368份完整独立载荷抓取。
- 每STOP native TX free2/paused1，保留同ISO与原native epoch、推进RX epoch与source
  counter；最终公开池/native TXPD/缓冲均0、credit2、正常TERM/材料退休可对账。
  Host phase峰四端均3448/8192、overflow0，仅本轮路径；无新LA/物理误差/E2E界。

进入队列后的计数分账按现有单PDU边界闭合；队前差额、停止取消载荷没有逐SDU完整
归因证据。本地软件重组完成→消费回调返回观察58162～62294us不是跨端生成→消费。
不能因APP cutoff32少于上一轮40就宣称质量改善：无线错误/源数量/阶段相位不同，原
FAIL及未通过99.9%保留；本轮不是重复交替受控A/B，更不是1h/24h或异常恢复。

### START时序与时间字段的纠正

8个CYCLE_START均精确parent/stream/token、正常操作、无观察clock error/saturation。
6次正常成功result消费到core完成入队39～46us，polls2=0；两次G第二流仍在收到实际
result后等待本地sink就绪16.266/16.424ms，polls2=1。前者核实已去除无条件额外Host轮，
后者是保留真实双向就绪门禁；不能把等待一律抹掉。两T第二流仍各一次真实0c/重试。
backend请求→首次start poll 9.806～11.704ms，尚须与正常control通知及整轮工作分账。

**纠正旧start_us的名称解释，原值/版本/旧结果保留：** CYCLE_TIME.start_us/trace_start
在event_inner的START分支、`endpoint.origin=uapi_tcxo_get_us()`才赋值，此前已输出EVENT
并调用会输出HOST_STACK_PHASE的stack_checkpoint。它是事件函数中的端点origin观察，
不是回调入口，也不是core刚完成时刻。8次core完成→该观察14.959～15.467ms，包含core
事件派发、该回调前缀打印/栈检查及端点初始化；尚无独立入口/各段读钟，不把15ms全部
归因某一个函数或当作wire/调度延迟。参考实际ELF链osal_printk→ConsoleVprintf→OsVprintf
→UartPuts→uapi_uart_write；最后有hal间接前沿。对应本机uart.c轮询TX FIFO且忽略timeout，
不是“printf天然无开销”的路径。没有外推所有运行条件下的阻塞上界。

T305第二流首组334：core完成9780156、条件local target9783585、端点origin9795207、
迟派发判定9795740us；core完成早于目标3429us，但origin已晚11622us、派发晚12155us。
T301首组333相应早3808us、晚11232us、判定晚11753us。两者timer快照generation2 /
active1/armed0、fire_generation1及上一流due；不能把旧fire history当当前帧已定时唤醒。
下一组均是完整SDU准入晚4975/4572us；仍分别记录Host准入和派发原因，不叫空口丢包。
以上只在接收端同一任务时钟计算，目标投影仍有未知物理误差；2ms是工程门槛。

后续优先：给真正callback入口、栈快照及日志前后建立独立时间点，将控制/水位输出移到
安全冷阶段并保留真实事件时间、顺序、版本和历史判据；然后完善pending START时只为
已安装RX的绝对deadline唤醒，不能在未正常完成START前执行应用逻辑或发PCM、破坏
父链/安全/取消/代次检查、用50us重臂死循环掩盖忙状态。`host_next_receive`目前公开
STREAMING门禁与事件内deadline_begin的边界已静态记录；source ws63.config的100Hz
不能替代活动kernel验证。再接正常更新/在途时间轴和business planner。H/E/WCET保持
UNKNOWN，不将本轮max签保证或提高AUTO能力。

原始raw、完整reset收据、timeline、正常线上事务、原FAIL、初步/最终独立分析、owned
RX签名、START/失败/定时器关联、flash固件匹配和proof/index在
artifacts/ws63-audio/start-commit-hardware-evidence-20261107-r1。软件证据沿用
start-commit-evidence-20261107-r1；新设备当前G305/node1、T301/node2，均b0e2966b。
源与采集正常结束。timed异常恢复/取消、安全负面/完整SLE、正常参数更新、物理LA/E2E、
1000启停/每角色100恢复和1h/24h仍未完成，完整goal ACTIVE。
