# TX取钟：同一次请求的绝对预算候选

2026-11-06，起点2a4099f4。goal保持ACTIVE，M0～M5及批准的stereo5ms/30ms不变。
接续clock-failure-capture.md的真实两条T301现场：256次末读仍忙，包围76/71μs，远小于
本适配器既有1000μs采样跨度。不是硬件卡死或未来完成时间上界，不推广到未捕获的14次。

## 改变和不变的边界

新`--pcm-clock-deadline`默认关闭，要求显式clock-failure-capture/service-timing。
宏统一应用整个组件；capture升级到2，独立`pcm_clock_deadline_policy_version=1`必须两端
配对。旧capture1仍最多256次，policy0；没有版本2+policy1不能解释更长轮询记录。
不改PCM/SSAP/LLCP线上格式、SDU/r1/A/R/FT/G/P、源相位、2ms门槛、播放轴、队列或credit。

- 仅service_timing的TX显式调用`ws63_native_llcp_task_clock_budgeted`。普通RX投影、
  source origin、控制观测及启动guard继续普通接口，即使候选开启也不继续等待。
- `task_clock_owned`共用原parent/Host/代次/新鲜参考门控，在同一个IRQ排除范围采样。
  先完整执行原256次事务，只有实际TIMEOUT且调用者持有这次捕获才调用continue。
- `ws63_native_clock_continue`复核initial非忙、requested1、polls256、最后请求位仍置位。
  不写请求寄存器、不重发/取消、不释放IRQ、不切任务/组；只继续这次仍未完成的事务。
  每个额外MMIO读取之前都读取TCXO，要求非零、不倒退且距原before严格小于1000μs。
  恰好1000μs时不再读MMIO。输出仅在请求实际清位时产生，不能虚构coarse/fine。
- 时钟停滞等异常另以4096次**总**MMIO读取作有限调用数保护，最多额外3840次。
  4096是故障回退的工程计数上限，不是正常完成门槛或物理等待上界。TCXO读/总线访问及
  锁内开销尚无完整墙钟界；guard后至下次guard/退出仍有实际指令开销，不能称严格1ms
  IRQ阻塞保证。候选可能延长IRQ排除，必须真机量化，不能先提升默认或授予AUTO。
- 零值/倒退/溢出风险为STALE，时间或硬上限为TIMEOUT；不主动清掉仍忙的请求。
  失败不发布时钟，不修改在途资源。旧原始码及CLOCK_SAMPLE/SDU期限分账保留。
- 请求最终清位之后，仍读取原after、检查非零/顺序/跨度≤1000μs、重新检查参考年龄并
  逆投影。随后使用fresh observed执行原收集窗口选择和原生提交前校验。完成不等于
  采样可用，采样可用不等于SDU下交成功，更不等于对端正式应用交付。

1000μs仍是历史本地拒绝策略，不是标准容差、实测最坏值或业务planner的可靠Host/clock界。
未把2ms换另一个常数；未移动r1、重试SDU、切换参数或丢掉收集/资源守卫。

## 所有权和可解释的证据

原40B工作区/first4拒绝副本各增加16B continuation，按值保存末次guard、原256次末读、
额外guard次数及终止原因。没有共享mutable scratch、逐帧堆、载荷池或ISR应用逻辑。
channel拥有七个聚合计数、最多四条可用采样的副本；晚于四条不追加样本，聚合计数仍更新。

静止报告：

- `SERVICE_CLOCK_FAILURE version=2`保留最终phase/result/原始latch及时间；每个保留CLOCK
  拒绝对应唯一`SERVICE_CLOCK_CONTINUATION kind=0`，未继续则valid0/其余事实0。
- `SERVICE_CLOCK_POLICY version=1`对账calls、continued以及completed/timed/invalid/limited；
  completed仅表示锁存清位，usable须通过完整采样校验，samples=min(4,usable)。
- `SERVICE_CLOCK_RESCUE version=1`及同slot的continuation kind1保存最早四个可用采样。
  “rescue”只指本地采样可用；随后SELECT、credit或native发布仍可能拒绝，不记PCM成功。

复用PHY/rejection观察器核对声明、代次/ticket/slot、原始位/次数、绝对guard及计数。
时间/硬上限的终止谓词可按保留数据核验；INVALID只留最后guard，无法由此复原中间
每次TCXO的倒退，所以单独标为CLOCK_INVALID_REPORTED，不称物理时钟故障已证明。
最终ROM边界必须是`acore.sym`的`uapi_tcxo_get_us=0x10d34a`真实调用；不要求应用ELF
含ROM函数体，也不从调用指令推断ROM栈或耗时。

## 软件验证

最终默认host-clock-deadline-20261106-r3为239/239，大池pool-r3为240/240，ASan+UBSan。
复用真实MMIO/LLCP模型，新增同一写请求后的第257/4096次完成、恰好1000μs不得继续读、
零/倒退/停滞/溢出、4096总上限、最终SPAN/参考老化拒绝、旧接口仍256次及输出不变。
真实service adapter模型还验证采样可用后native拒绝、first4上限、按值副本及跨工作区不变；
既有停止/取消/旧代次/池与credit模型继续运行，不把模型称两板硬件通过。

工具clock-deadline-tools-20261106-r4共219项通过，含新旧版本、计数/身份/时间/原始请求
反例、真实调用链与错误ROM地址。r1模型夹具把完成时的时钟推进错误施加于初始读取，
导致新SPAN场景失败；修正夹具后通过，未放宽生产采样门槛。SDK首轮审计器误要求ROM
函数体，拒绝记录及原ELF精确地址的离线重核保留；正式构建结果另列。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_service_timing_evidence test_pcm_profile test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

以上模型/构建/离线命令不操作设备。完整SDK参数沿用上一候选driver-command.json加
`--pcm-clock-deadline`，使用新输出目录；两个节点串行构建，关闭时不加该参数。
`serial_flash`会烧录应用区/复位，`control_campaign`会复位并运行；尚未对本候选执行。
原始模型/工具/构建/固件/失败与索引统一放artifacts/ws63-audio/clock-deadline-*，正式工具
仍在tools/ws63_audio，来源与提交号由冻结receipt记录。

## 下一验收边界

两角色重复并与OFF交替比较，实际60秒源/100秒观察分别报告：真实继续事务/可用采样、
后续下交拒绝、正式PCM内容/交付、周期及应用回调偏差、数字消费/补零、原生RX错误、
正常TERM/ACK/资源与credit/阶段栈。没有实际触发就保持未执行，不仅凭失败数减少通过。
时钟采样跨度/锁内开销、完整Host等待、持续源相位及SELECT收集拒绝仍独立核查；不以本
候选解释RX错误/Host迟派发。跨端物理误差、可靠预算、业务AUTO/正常更新/回退、多SDU/
重传、软件启停恢复、安全/SLE和长测继续未完成。

## 构建与静态内存/栈（提交时的范围）

ON定稿build-clock-deadline-node1-20261106-r2和node2-20261106-r1串行SDK通过，
清单469/469、471/471；每端260份组件C/H与最终239/240模型及当前源码匹配。
签名镜像SHA256分别：
`6806925f1fe25a8948ad9da16198bf5ef78730b765fd3d6f5809f26c5325bfc3`、
`367488c5366b3a00edbc2ba9a98edadd5a039648491359835e61009e03c6222f`。
精确argv/cwd保存在各driver-command.json；首个node1-r1拒绝及离线重核另存，不烧录。

ON组件SRAM输入149753B/RW149725B，比上一capture1镜像增加376B元数据，不含新载荷
队列、padding、厂商全栈、堆、Host栈/任务栈或Controller EM；代码/RO198725/198847B
另账。所选OPEN2720B、构造2880B不变；TX首段锁存前沿384B、continuation前沿432B
分别审计，不能把顺序首段与继续阶段机械相加。owner144B、continue48B、service submit
160B、quiet rescue64B/continuation32B为局部入口，均非完整ROM/IRQ/context峰值。
ROM取钟调用指令已核对，但函数体、内部栈和耗时仍是独立边界。新硬件水位未测，
不借用旧3400/8192B或模型有限性充当本候选的物理安全上界。

最终工具r5仍219项通过；对两个已有capture1硬件日志只读重放，完整layered PCM对象、
原CLOCK寄存器记录/样本与旧输出一致，原正式5917/5936、5935/5970及FAIL未改。
新增加的“policy disabled”一致性检查不升级原通过范围，比较见clock-deadline-legacy-
replay-comparison-20261106-r1.json。采样与first4副本写入有实际开销，未声称零扰动。

同一C/H关闭候选的off-node1/off-node2-r1串行重建也通过：签名镜像分别逐字节等于
上一capture1已测镜像314ca5ac…ddc36、761deb4e…cead0。清单537/537、471/471，四份
构建各260份C/H均匹配；最终工具对四份ELF重新审核通过。精确字节比较与哈希在
clock-deadline-off-equivalence-20261106-r1.json，模型/CLI依赖/新旧重放与构建摘要同前缀。
OFF等价只保护旧对照，不算ON硬件通过或普通SLE回归。冻结软件源、固件、原始失败、
静态审计/模型/工具输出和旧硬件索引在clock-deadline-evidence-20261106-r1；receipt对应
本次软件提交。提交时没有烧录/复位，设备仍G301/T305 capture1正常静止。

## 76042316 两角色实测：采样恢复后仍错过收集窗口

使用上述两ON镜像，先G305/T301再G301/T305；四次应用区烧录reset_exit/flash_exit0，
镜像SHA匹配。每次交换前原生正常TERM/ACK、TX/RX/描述符及公开池归零、credit2。
当前G301=node1-r2、T305=node2-r1已正常停止。前文“未烧录”是软件提交时的历史状态。

| 端点 | 公开提交 | 原生接受/装载/退休/取回 | 正式有效RX | 有效消费 | 原生RX错误 | 完整帧Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|
| G305首轮 | 6000 | 6000 | 5923 | 5918 | 52 | 21 | 77 |
| T301首轮 | 6004 | 6000 | 5935 | 5931 | 65 | 0 | 65 |
| G301交换 | 6000 | 6000 | 5970 | 5965 | 28 | 2 | 30 |
| T305交换 | 6004 | 6004 | 5981 | 5977 | 19 | 0 | 19 |

合计公开24008、原生24004安全取回、正式23809、消费23791。18个回调→未消费差额
为STOP的cancel_after（5/4/5/4），expire_before/after0，不计成功消费。正式内容错误、
重复、乱序、公开及原生overflow、ISR应用回调0，仅覆盖已交付内容。所列原生TX/RX、
公开池、TXPD/buffer、queued/inflight/DONE均0，credit2，fault/owner_fault0。
TX仍UNCONFIRMED，不能由安全退休推空口结果。41→23等跨轮数值差异没有同帧/相同
外部条件证明，不能作为质量改善的因果结论；本轮没有新重复ON或返回OFF交替验收。

### 关键票据关联：4次可用取钟没有变成原生SDU下交

T301 calls6004、continued/completed/usable均4，timed/invalid/limited0；另三端continued0，
分支未触发。四个可用采样全部保留，均仅一次原始请求，第256次仍忙，最后请求清位：

| ticket | 总poll/额外guard | 原before→after / μs | 最后guard / μs | 后续结果 |
|---|---|---|---:|---|
| 1327 | 446/190 | 16810172→16810542（370） | 16810540 | SELECT TIMEOUT |
| 1876 | 358/102 | 22300304→22300542（238） | 22300540 | SELECT TIMEOUT |
| 3078 | 451/195 | 34320152→34320541（389） | 34320539 | SELECT TIMEOUT |
| 3279 | 331/75 | 36330346→36330544（198） | 36330540 | SELECT TIMEOUT |

这直接验证本次请求继续、最终采样可用以及后续窗口守卫都实际执行；**不是救回4个
业务SDU**。同票据恰好对应本轮全部4个最终拒绝（stage2/result/raw_result−8），CLK阶段
拒绝及公开failed0，但公开expired4沿用泛化结果，不能写成4次SDU总期限到期。
观察时仍各有98.730～98.809ms SDU余量，没有换组重试、移动r1或把结果改报成功。

按当次条件offset模型，generation时间已经比所选窗口through晚1248/1314/1266/1251μs；
不是仅仅continue新增的198～389μs把原本充足的业务窗口消耗完。through本身依赖当前
radio/TCXO投影，尚无独立物理校准，所以这也不是物理收集截止已精确测出的证明。
下一步需联合核对实际生成相位、source index→SDU/IOB group身份、current/next组语义及
持续参考/投影，而不是先断言某一种漂移或提前移动源/本地r1。4条并未进入原生TX，
更没有这些票据的对端正式交付成功证据；聚合正式RX另账。

第一版硬件crosschecks只关联时钟计数，后补同票据关联的r2为最终权威；两份旧输出
保留。不能看到usable4就得出持续供给已修复。超时/无效/硬读取上限本轮未触发，仅有
模型覆盖；198～389μs是4次实际采样包围，不是完整IRQ排除或未来时钟响应上界。

### 时间预算与未通过项

| 同上端点 | 实际源首末跨度 / μs | 周期判定 min/max / μs（样本） | 正式有效回调 min/max / μs（样本） | 应用回调≥本地2ms cutoff | 源job max / μs（超旧3ms次数） |
|---|---:|---|---|---:|---|
| G305 | 59990058 | 161/2507（5944） | 577/2731（5923） | 405 | 2978（0） |
| T301 | 60029949 | 259/1750（5935） | 607/2346（5935） | 25 | 2944（0） |
| G301 | 59990107 | 0/2170（5972） | 438/2528（5970） | 175 | 3050（2） |
| T305 | 60029289 | 1/1885（5981） | 458/2256（5981） | 51 | 3339（1） |

偏差仍相对条件offset投影的本地target，不是精确r1或标准2ms容差。周期23次丢弃和
应用656次超cutoff是两个边界；保留的Host迟派发均在实际公开STOP接受前，仍算失败。
原生错误164、补零191、SELECT4与上述计数单位/身份不同，不因总和巧合就认定同一因果链。
同板完整Host callback最大3153/3909/3322/3434μs与source job不同，3次超旧3ms声明
继续否定它作为可靠界；有限最大值不填进planner。clock policy没有新增SERVICE/clock
proof，真实business review仍TIMING_UNKNOWN/execute0。

两轮观察100.024358/100.038064秒，源实际约59.990～60.030秒，不能当100秒持续PCM。
整会话按对端公开提交分母的正式比例98.6509%、98.9167%、99.4337%、99.6833%，包含
下交前拒绝和STOP尾部，不是稳态按期限交付率，更没有99.9%通过。

接收共同绝对播放轴不改。完整确认→消费验证返回的本地范围为60001..60865、
59235..61911、60014..60905、59859..61759μs；消费相对计划最大迟到907/1905/971/1654μs。
装配完成前后包围最大61/1024/62/480μs；其中1024μs属于另一软件边界，不能混成
取钟1000μs采样门槛被违反或物理时钟误差。CALIBRATED0，没有GPIO/LA/I2S测量或跨端
100ms/30ms结论，不减两板TCXO。补零和取消不计有效消费。

正常配置/OPEN/START/稳态/STOP/RELEASE阶段栈峰3400/3400/3400/3972B（8192B，overflow0），
不是全部ROM/IRQ/context/安全异常/恢复界。静态预算沿软件节；没有因更大可用栈或正常
资源回收忽略质量失败。两轮原control均FAIL/exit1；四组独立观察exit0只是账/记录一致，
不覆盖这些失败。本候选继续默认OFF，不以本轮有限采样声称业务传输或时延修复。

原始control-clock-deadline-g305/g301-20261106-r1保存UART/campaign/原FAIL；
flash-clock-deadline-301/305-20261106-r1/r2保存烧录。权威聚合为clock-deadline-hardware-
summary-20261106-r1.json，最终逐票据/资源校验为crosschecks-20261106-r2.json。
工具、argv、实际源码提交76042316、固件哈希、原始数据、软件索引和本阶段文档冻结到
clock-deadline-hardware-evidence-20261106-r1，提交receipt另存。
接续源相位/SDU组身份/收集窗口模型，分别处理Host内跨due和原生RX；真正业务初选、
0x25/26生效/回读回退、多SDU/重传、可靠时钟/响应预算、软件启停恢复、安全/SLE和长测
均继续未完成。M0～M5、320B/10ms与stereo5ms/30ms目标保持ACTIVE，不改验收条件。

## 2026-11-20：显式 RX 同请求续取候选

承接aaef1a23的正式PSK4M BODY单轮：T201次取得失败均LATCH，首4直接记录256poll
仍pending/69..77us；不是后续数学投影失败。原FAIL、197详情溢出及其它独立缺口保留。
重新执行audit_iob_abi.py --clock-only，固定ROM22d92f…5f39db/库017a77…dc7f再次
核对请求掩码、ready轮询、独立最终读和同版编译器对照，证据abi-rx-clock-budget-20261120-r1。
这不是硬件完成时限或IRQ安全界。

新增默认OFF `--pcm-rx-clock-budget`，只允许原显式secure PSK4M BODY ready/RX trace。
复用同一个task_clock_owned及native_clock_continue，不复制实现、创建任务或重试SDU。
唯一调用者为RX project_rx_owned的新私有API；普通/TX/source/启动guard仍256poll。
只有自己发起的同一次256pending请求才继续，IRQ所有权不释放/重获，不写/取消/重发
寄存器，不改SDU的标准目标。延续原before_us+1000的严格额外读取guard、4096状态
poll故障上限及ROM对应的单次最终读。完成之后仍校验TCXO顺序、≤1000us跨度、同一
parent/generation、新鲜参考和逆投影；失败不发布样本，收据/准入/周期交付策略不变。

这是工程候选，不是把1000us说成允许阻塞IRQ的产品预算：parent门控、guard/读出/
退出仍有开销，不能声明整个IRQ≤1ms。增加等待也可能影响下一原生事件，须看真实
event fence/map/native错误和正式交付。reference/provider不回退、不放宽guard，
不移动r1/2ms、缓存/credit/PHY或正常协商；没有新增公开能力/安全恢复许可。

typed pcm_rx_clock_budget_version1配pcm_rx_clock_trace_version2，两端必须一致；
原trace1/budget0仍完全256poll语义。RX_CLOCK_SCOPE2仍是parent累计失败账和first4
失败，overflow明确。新增RX_CLOCK_BUDGET/STOP计数，completed与usable分开；最多
first2可用续取样本另存RX_CLOCK_RESCUE及同slot/kind的native/continuation/reference。
clock usable不等于条件投影通过、PCM准入、正式应用接收或播放。工作区1888B（主机
sizeof；RISC实际map待核），仍≤2KiB，仅元数据、不占PCM槽或credit。输出只在原静止
退休出口。复用原continuation位/次数/guard校验器及conditional_task_window独立复算，
raw RX counter仅作这次接收身份，不能称TX ticket或跨会话全局序号。

67项实际C ASan/UBSan及1554工具测试通过；覆盖普通/RX-only/TX-only区分、单请求、
最终读不同/再次busy、时钟零/倒退、1000边界/4096cap、SPAN/参考拒绝、未变输出、
原因与资源账、标准BODY/FIFO→正式回调/sink、两代隔离。MMIO/时钟/Controller/SSAP/
EM/MIC及退休仍夹具，不是硬件。初始复用夹具漏开新宏导致编译失败保留。命令/日志
在rx-budget-software-20261120-r1。接下来冻结同源码四SDK，按
configs/pcm-rx-clock-budget.json固定ABBA：A/B T301G305，B/A T305G301，各两段标称3s、
40s观察，no retry；对照仅换RX取得策略与必要元数据。原质量/正常退休/读回/map条件
保持，任何资源/CPU/读回故障停止后续轮次，不能以平均值掩盖。未做前不得宣称有效。
RF仍接309，标准唯一封装、互通、校准时延、高格式低时延/AUTO及M0～M5未完成。

2026-11-20 实现4f9334bb：同源码A/B四SDK均通过，每份原72审计集合通过；
精确命令/固件身份在rx-budget-sdk-20261120-r1/builds.json和对应manifest。
签名SHA A1/A2：082192955e125bf91f59c78f9830c3fa1e6d2a915d086957aa02f68133f59ec4、
7d48f346ad484ea5e96bad375d54b10c766592a10bc9b3280d5cfb12ebb80ca4；
B1/B2：19ef46395b2deff7387b7d8fbe09403b708ce441631b05b9113e1d260cf8a4bf、
460d2782d1915806137e63e530a418b99108c3f6089b2fab3cd76e7027f79767。
实际ELF核到RX专用入口/共享owner/continue/ROM TCXO，以及普通wrapper；不是符号
存在或全CFG证明。栈审计rx-budget-stack-20261120-r1 / stack-rx-budget-*显示A/B
组件SRAM输入151704/152328B，增加624B（不能拿主机sizeof替代RISC预算）；OPEN2912B
不变，RX capture608/projection576/新增continuation688B为分别选定前沿，非完整峰值。
四SDK后的当前工作区仍仅原.gitignore及20个iso_probe改动。此静态/软件节点不当硬件
通过；下一按冻结ABBA直接实板，监控事件/map/资源，不追加新的纯软件前置矩阵。

## 2026-11-20：RX同请求预算A/B实板未支持扩大等待

源4f9334bb、冻结e10aa1e0。固定ABBA只完成前两轮A/B（均T301/G305），第2轮因
T本地CANCEL在两个STOP均无可排尾帧，未满足冻结的非空覆盖条件而停止；B交换角色
及A交换角色未执行，不补跑、不改变gate，不写成完整ABBA/角色交换通过。
原数据readiness-rx-budget-20261120-r1 / control-rx-budget-{01-a,02-b}-g305-20261120-r1，
独立复算rx-budget-hardware-20261120-r1；原control-result JSON/driver FAIL保留。

关键判别：A的T RX400次中254取得成功、146在LATCH失败；G494全成功。
B的T RX377次中155取得成功、222在LATCH失败；222次均确实进入同请求continuation，
全部TIME_BUDGET，completed=usable=0。G509全成功且没有续取。前4个B直接记录：
- 已经持有同一次请求，initial非busy、requested1，最后bit31仍置位；
- 总status polls859/859/866/854，guard checks604/604/611/599，未碰4096cap；
- 最后guard距before1000/1000/1001/1001us，失败after跨度1003/1004/1007/1007us；
- ready/post_reads均0，没有实际就绪或最终读，更不存在成功的clock rescue。
四条失败详情与总222时间退出分开；218条详情溢出显式，不能称全逐帧寄存器捕获。
这不支持“只因256轮不够”的简单解释，不能继续提高轮数/等待或把span_over改为成功。
同样不能由此单独证明IRQ屏蔽、时钟门控/省电或某个寄存器位是根因。A/B场景数有限，
没有相同干扰/相位的重复对照，不能将所有质量差异都归因此候选。默认仍OFF且不推广。

|范围|公开接受|原生编程/安全退休UNCONFIRMED|正式有效|数字消费|STOP取消|补零|
|---|---:|---:|---:|---:|---:|---:|
|A，两端累计|1206|904|729|725|4|458|
|B，两端累计|1205|901|645|645|0|541|

两个组件累计计数闭合（不是逐SDU/逐补零或空口归因）：
A：1206=302本地过期+4native TX→peer offered UNKNOWN+2native暂停阻挡+4BODY前记录
+146RX时钟拒绝+10Host准入晚+9Host派发晚+729正式。
B：1205=304本地过期+7UNKNOWN+6暂停阻挡+2BODY前记录+222RX时钟拒绝+11准入晚
+8派发晚+645正式。本地其它failed0；source skipped/序号区间holes A1/B2单列，不
进入已提交载荷的空口缺口。无native队列满/拷贝取消。native原始错误描述符A4/B10
另记，未逐帧对应UNKNOWN，不命名CRC/MIC/flush。内容/重复/ISR回调错误均0，16条
正式回调CRC独立复算；不是RF或全部帧独立内容证明。1805退休全部UNCONFIRMED，
两端各轮credit2，不能把成功退休等同于空口结果。

实际四源段首末跨度A 2.989166/2.989939/3.030023/3.020017s，
B 2.990168/2.990289/3.029963/3.020260s；40s仅观察窗口。个别source序号区间有跳过，
不能强求generated=last-first+1后改数据凑通过。有限Host水位两轮最高4116/8192，
overflow0，relay4KiB仍未测。两板event fence A635/635、B637/637均normal/settled，
late/skipped/fault0；first8 live-map身份和正常phase事务实际安装/读回均通过，但不
代表全时钟误差或未来native时序安全界。r1/2ms/60ms/credit/PHY均保持。

A原保留通道生命周期判据通过。B原lifecycle=false、formal tail_cancel=false保留；
独立核对其控制/journal、两代同native epoch/RX epoch变化、TX退休/公开池、两次
STOP及再次START/最终RELEASE均完成。T CANCEL eligible0/0（取消0），G DRAIN2/3
实际消费；这是未覆盖非空T尾帧，不是已交付帧凭空丢失或本地fault。不能将独立静止
证明改写为原验收通过。两轮四端postflight13字段全0，worker各allocated/deleted/
freed1、pending/fault0、CPU恢复；没有强清/额外复位。current为B T301/G305、RELEASE。
round-02-independent-handoff.json仅证明可在后续新诊断安全边界接续，不恢复旧矩阵。

本轮强化独立checker：成功续取sample的local_tick必须等于最终读低30位，reference
sequence必须与捕获相同；新增反例，1554工具重跑通过。没有成功续取的实板样本，
强化不是把本轮改成通过；原冻结observer及JSON不改。C源码/固件仍4f9334bb。

下一优先复用现有Controller副本、先隔离仅RX来源，保持TX/source/启动原路径和
严格same-reference/age/parent代次校验、失败关闭无Host读钟fallback。先读并区分
旧BODY U实板：81 reference拒绝为T305的TX；8 reference拒绝为G301的RX，不是
“T的RX81次失败”。旧U也未完成角色交换，不能拿1440B旧结果或旧U局部结果直接
证明当前320B/4MHz路径可用。必要时再查生产时刻与T/G参考更新的身份，不能先加
额外ISR读钟/唤醒或放宽guard。此候选留作明确的负对照；不再盲加等待/队列/credit。
原FAIL、高格式低时延/AUTO/安全恢复/普通SLE/校准E2E/RF/互通及M0～M5长测继续未完。

复现与封存：独立review.py只读两轮原始campaign，9个输出（两原判据重放、两phase
复核、四选定UART及summary）逐字节重现；删除缓存后再次一致。命令在仓库根目录：
python3 artifacts/ws63-audio/rx-budget-hardware-20261120-r1/review.py /tmp/ws63-rx-budget-fresh-review
目标目录须不存在，不访问设备。构建/软件命令分别见rx-budget-sdk-20261120-r1/builds.json
及rx-budget-software-20261120-r1/commands-r2.json；冻结HIL完整脚本/命令在readiness目录。
DWARF实际工作区A1208/B1832B，结果actual-workspace-size.txt在rx-budget-stack目录；
用同版riscv32-linux-musl-gdb加载相应ELF后执行
p sizeof('audio_service_session.c'::channel.timing.rx_clock)
即可复算，不能把主机1888B当作RISC实际值。

input-sha256.json覆盖4419输入，SHA256
b221de63b1c55d47e06e18ae75d5634841d7443bfdcef07fb070e8ecd340e852；逐项重核，旧RX
clock证据4037输入亦匹配原b08bb60d…d8e3b7。原日志/失败/固件/ELF/map/源码/ROM均保留。
实验终止后仅清理无进程/cwd/fd引用的本轮SDK app输出和/tmp主机CMake缓存，保存
清单/配置/脚本于rx-budget-cleanup-20261120-r1，逻辑427805760B（约408MiB），根分区
可用约230GiB。未提交仍仅原.gitignore及20个iso_probe文件。M0～M5保持ACTIVE。

2026-11-20 RX-only Controller-copy candidate（默认OFF，接26d237df负结果）

先核对当前工作树/活动进程：无活动音频构建或HIL，外来.gitignore及20个iso_probe
未覆盖。旧RX budget矩阵停止、不重跑。复用原native gle_isr一处既有读钟的副本，
不新增ISR读钟、MMIO唤醒或引用刷新；getter及其严格parent/current reference/
15ms年龄/1ms跨度限制不变。正式resolve_receive→project_rx_owned只改时钟来源为
ws63_native_llcp_controller_clock，再以查询时的now_us做同一条件投影。成功副本
时间早于RX不违规，但不代表物理校准。失败无Host latch fallback，不挪r1/门槛。
TX提交、源时刻选择、普通project和guard保持原Host256poll；不在TX额外查副本。

唯一新开关--pcm-rx-controller-clock，要求traced PSK4M ready BODY；编译native
CAPTURE但抑制旧service级TX/RX观察器，排除global USE和RXbudget。manifest显式
pcm_rx_controller_clock_version1、pcm_rx_controller_capture_version1、trace3；
旧global capture/provider仍0，不能将两个capture作用域混读。配置及配对校验必须
一致。生产默认不推广；原封装BODY3、F=B+4/D=F+3、320B/10ms、A3125/R6500、
60ms/2ms/credit2、PHY和STOP/START语义均不变。无任何无线能力或恢复声明。

沿原parent-lifetime RX trace记录每次getter原因、成功年龄/跨度最大值、first4
失败实际查询stamp及sample_valid，再由资源退休后的任务出口打印。trace3不伪造
Host MMIO记录，不输出RX_CLOCK_NATIVE/PHASE；RX_PROVIDER_SCOPE和RX_CLOCK_PROVIDER
有独立version1。详情溢出明确保留。正向RX的原first4身份/clock/reference增加实际
Controller stamp，普通TX仍按原验证；查询失败和后续条件投影失败分别对账。
工作区主机1368B（限制2048，元数据非PCM队列），RISC实际值需SDK DWARF复算。

初次必要软件验证75 C ASan/UBSan通过，覆盖原模式、实际native RX FIFO→BODY→
正式PCM回调/sink、两个角色、重启/旧事件/退休，并新增查询失败无Host调用、输出
不发布、忙/空identity拒绝、新stream不重置parent记录；Controller真实getter边界
仍由native_controller_clock实际C覆盖。Controller/调度/安全/分配器等夹具边界不变，
不等于ROM实际时序/两板/RF。工具1558项初跑通过；补充stage2样本反例后另留日志。
命令/原始结果在artifacts/ws63-audio/rx-controller-software-20261120-r1。

下一安全边界：同源码A/B四SDK审计，固定ABBA两角色（每端2段标称3s，40s仅观察，
不重试），配方tools/ws63_audio/configs/pcm-rx-controller-clock.json。新矩阵预先
区分合法空STOP尾帧的非空覆盖失败与运行安全：仅nonempty_tail_exercised为false，
其余状态/策略/对账/重启/静止均成立时可接下一轮；原tail/质量FAIL不改。map身份、
安装读回、资源、CPU或其他协议失败仍停止。不是恢复旧预算矩阵，也不是放宽M0～M5。
当前尚无新候选实板；不拿1440B opaque或旧U结果替代。高格式/低时延/AUTO、安全恢复/
SLE/长测/RF/校准E2E继续未完成，goal ACTIVE。

525a7e20软件候选冻结：补充stage2副本/样本错误反例后工具1559项通过；C75项不变。
同源码四SDK均成功，A各72、B各73链接审计。B额外检查原gle_isr+24唯一ROM调用与
同一TCXO副本发布，RX直接getter且无Host fallback，TX/source原入口；不是完整CFG/
ROM/IRQ最坏时序证明。命令/哈希在rx-controller-sdk-20261120-r1/builds.json及
freeze-summary.json；A signed hashes与旧预算A一致，重新构建未改业务。
A1 082192955e125bf91f59c78f9830c3fa1e6d2a915d086957aa02f68133f59ec4
A2 7d48f346ad484ea5e96bad375d54b10c766592a10bc9b3280d5cfb12ebb80ca4
B1 550c497d7db4c5358fa1b8a493de3250daa799eee7fcae1dad434c49c38e0cdb
B2 c2f7cc4977c6b33d5d3c11209d9a68acd8e5a0a74552181f0501a2a430cacf3a
RISC DWARF RX元数据A1208/B1328B；组件已分配SRAM输入段A151704/B152272B，
增568B（非整机/厂商/动态/栈/EM预算）。四ELF选定OPEN2912、RX capture608、projection
576B，只是选定路径驻留，非完整Host/ISR/ROM峰值。脚本与输出在rx-controller-stack-
20261120-r1；不能把主机1368B当RISC值。接下来按新冻结矩阵做两板，硬件尚未执行。

2026-11-20 RX-only Controller ABBA实板与独立复核（525a7e20 / f0b301f5）

固定顺序全部执行且0重试：A T301/G305、B T301/G305、B T305/G301、A T305/G301。
两端每轮两段标称3s；16段实际首末生成跨度2.987510..3.040967s，stop_observed_us
逐段保留，40s仅观察窗口。没有改BODY3、F=B+4、业务PCM、A/R、2ms、60ms、credit或
无线参数；未接入RF、外设或其他板。当前已装回A T305/G301，正常RELEASE/CPU运行。

|轮次|T RX取得成功/尝试（拒绝）|G RX取得成功/尝试|正式交付|数字消费|STOP取消|补零|
|---|---|---|---|---|---|---|
|A T301/G305|267/423（156 LATCH）|514/514|735|730|5|451|
|B T301/G305|451/453（2 PAIR）|284/284|708|699|9|481|
|B T305/G301|435/436（1 PAIR）|337/337|755|747|8|439|
|A T305/G301|276/415（139 LATCH）|511/511|766|761|5|423|

A295拒绝全为取得阶段LATCH，后续数学投影失败0；first4详情各4且溢出152/135，不能
倒填所有细节。B3拒绝全为getter的PAIR/BUSY，不改名为无线错误或超时；全部3条有
查询身份，seen/stored/invalid可对账，但未记录producer具体拒绝子原因。B没有
REFERENCE/AGE/ADMISSION或后续数学投影拒绝，T可用副本最大年龄2076/2224us、跨度
11/10us，G最大年龄4593/2806us、跨度7/8us；只是本轮观测，不是物理误差或最坏界。
严格same-reference未放宽，没有Host读钟fallback、新ISR读钟或唤醒。

不能据此推广：两角色映射T发送过期A85/83，B307/254；T安全退休A514/513，B289/339，
对端G正式交付A471/493，B261/320。反向T正式交付从A264/273升到B447/435，但A合计
1501正式/1491消费/874补零，B1463/1446/920，整体未改善。A/B同时改变了native副本
发布是否启用和RX取得方式；新增有效RX处理负担、原ISR发布开销、调度/相位及环境
的影响尚未拆分。不能直接归因某个函数CPU耗时或射频，也不把有限ABBA当统计保证。
B继续默认OFF、保留诊断对照；原Host时钟电源/门控机制没有被这轮证明。

全部四轮原quality=false不改。B第2轮G DRAIN尾帧eligible0/1，原tail_cancel=false、
原periodic_restart_lifecycle_observed=false保留，非空覆盖不足；其他状态/策略/账目
及实际STOP/START/RELEASE成立，按事先冻结规则允许下一轮，不是修改原验收。其他
3轮原保留通道生命周期判据成立。四轮正常OPEN、同native epoch双START、RX epoch
变化、phase事务真实安装/读回、first8 live-map身份和event fence均有证据。fence
635/635/635/634各端normal=settled，无late/skipped/fault。8端postflight13资源字段
均0，worker各allocated=deleted=freed=1、pending/fault0、公开池0/credit2，CPU恢复；
无强清或故障复位。有限Host水位最高3912/8192、overflow0，不是全路径峰值证明。

四轮有界独立账目：4829公开提交=1393本地过期+17本地其它失败+3419原生安全退休，
3419全UNCONFIRMED，无空口成功推断。原生到peer offered UNKNOWN20、RX blocked15、
BODY前11、RX clock拒绝298、Host准入迟到89、派发迟到22、正式2964可闭合到3419。
正式2964=消费2937+STOP取消27，另有补零1794；只是计数闭合，不是补零逐帧归因。
原生错误描述符24与UNKNOWN20未逐帧对应，不命名为CRC/MIC/flush。正式应用内容/
重复/ISR回调错误计数均0，32条回调采样CRC另行重算一致，未独立捕获全部载荷。

每轮（公开提交，本地过期，其它失败，原生退休，UNKNOWN，准入晚，派发晚）为：
A301 (1205,261,1,943,0,39,7)
B301 (1209,448,3,758,14,21,6)
B305 (1209,418,9,782,2,15,2)
A305 (1206,266,4,936,4,14,7)
最新流的SERVICE_REJECT_SCOPE不能当成两代累计分类；逐流CYCLE_TRANSPORT及其余
首4拒绝/源处理/IRQ/Host历史需按代次关联后再分析，不把发送过期称为空口丢包。

后续优先在现有Host/source/IRQ和每代CYCLE记录上拆分T发送接受→选择→下交期限，
先解释上述角色一致的退化，再决定最小修复/隔离对照。保留正常原生时序、父参考、
安全、资源、停止重启复核，不先扩大credit/缓存或移动r1。PAIR3条的producer子原因
可独立补查，不阻塞主要供给问题。Host迟到、native UNKNOWN/原始状态、补零逐帧、
安全恢复、普通SLE、长期稳定性各自未完成；低时延/高格式/AUTO和M0～M5不降门槛。

可复现证据：
- readiness-rx-controller-20261120-r1：冻结计划、驱动、四轮命令、pre/postflight及终态。
- control-rx-controller-01-a-g305、02-b-g305、03-b-g301、04-a-g301-20261120-r1：
  原始campaign/UART/原判据（前述各目录均带完整日期后缀）。
- rx-controller-hardware-20261120-r1：summary.json、review.py、冻结observer源码/
  依赖、四个原判据重放、四个phase复核和8份selected UART，保留所有失败。
在仓库根执行
python3 artifacts/ws63-audio/rx-controller-hardware-20261120-r1/review.py /tmp/ws63-rx-controller-new-review
目标须不存在；纯离线不访问设备，21文件（含4个空stderr）在新目录逐字节重现。

4697输入的input-sha256.json SHA256
c4768a4bd20f858606a0a68d0d415a125cffac24cf2c55aa249d3123305331ee；旧4419输入也全量
重核匹配原b221de63…e852。ROM/Controller库哈希未变。无活动构建/HIL且无cwd/fd引用
后，仅删除本轮SDK app输出和/tmp/ws63-rx-controller-20261120-r1/build，保存清单/
配置/脚本到rx-controller-cleanup-20261120-r1，逻辑451330646B（约430MiB）。缓存删除
后21文件仍一致，原固件/ELF/map/源码/原始UART/旧FAIL/ROM/Flash未删除；根分区约
230GiB可用。未提交保持原.gitignore及20个iso_probe文件，未推送。Goal ACTIVE。

本节点证明两角色下RX-only副本在当前正式BODY路径有实际作用，未证明全面可用：
端到端时延未校准，RF唯一封装/重复头及第三方互通未执行，F=B前置区对照未执行，
高格式低时延/AUTO/安全恢复/SLE及M0～M5长测继续未完成。

2026-11-20 TX-only copy-first（7f00be84/c9cb265c/c4d091cc）同源码ABBA四轮已完成。
2197有效副本+213REFERENCE缺样本回退Host均成功，RX严格边界不变；正式B1439/A1343、
消费1417/1323，但TX expired B879/A810未改善，四轮原quality FAIL，B两轮空DRAIN覆盖
FAIL，候选不推广/default OFF。40s是观察，源每段first-last2.987346..3.050079s。
8端正常退休资源0/credit2/CPU恢复独立证实，非TX空口ACK或完整验收。实板分账、
同票前缀/固件SHA/5651输入索引/缓存清理/复现见post-phase-budget.md最新小节及
artifacts/ws63-audio/tx-copy-hardware-20261120-r2。不要把副本年龄当本次同步取钟等待，
也不能将未assigned SELECT的零cutoff计算为超差。下一沿原完整receipt/IRQ/native
publish链定位T期限缺口，不放宽r1/cache/2ms/credit或冒称最坏界。

2026-11-20 publication候选不是取钟修复：9791abcd/32b96d8f/7910bec1固定ABBA已完成，
1685次真实IRQ事务max370us、over_gate/invalid0，8端原生事件全normal/资源0/credit2。
但B正式1319/A1344、消费1299/1325、TX expired888/819，原quality全FAIL；不推广、
不再扩大IRQ或直接叠加copy-first。T第二段PUBLISH144→122而SELECT169→273，必须
回到完整SDU进入前的源/Host响应及统一预算。原setup1000us未因此获准降低；当前
时间模型仍非物理误差界，source/clock/guard原策略保持。详细原始分账/固件身份/
5683索引/复现/清理见post-phase-budget.md最新节，所有高目标/M0～M5继续ACTIVE。
