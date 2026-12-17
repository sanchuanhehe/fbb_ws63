# 跨组资源与时隙执行预算

2026-11-05 RX 增量：已增加三层 RX 周期持有计算和同一候选的拒绝门槛，见文末
“三层 RX 持有预算”。这补上此前明确列出的 RX 算术缺口；真实到达/响应上界、完整
资源快照、租约、业务 AUTO 和正常在线更新仍未完成，不能将本阶段称为完整机制。

`dbbbb840` 已完成下文两映射短测：实际 v3 保留 UNKNOWN，正常释放/credit2；G301正式
280/消费274、G305正式295/消费289，累计G迟到27，原FAIL仍在。见文末硬件节，不以
观测分账通过代替PCM质量、未来时间界或AUTO完成。

2026-11-05，接续 `8e06e7bef3a6350ee05daba51e4d3f1274b4cf02`。本工作纳入当前
WS63 PCM goal；M0～M5、48kHz/24bit/stereo/5ms、4MHz双向加密、30ms和真实AUTO仍未完成。

## 固定参数审计与实际缺口

此前的46/23不是通用能力，已由共享完整PHY、方向间隔、125us对齐、双向交换、NSE和
父窗口预算替代，详见 `radio-slot-budget.md`。本次没有再写一张固定槽表，也没有复制
参考芯片的私有偏移、MCS或额外长度增量。

重新核对 `radio-schedule-reference-20261104-r4/result.json` 的30个输入和24个输出，
54/54哈希匹配；复核索引/结果保存为 `cross-group-budget-reference-input-20261105-r1.json`
和 `cross-group-budget-reference-20261105-r1.json`。复用已保存的参考反汇编，不再提取整库。

| 证据级别及内容 | WS63采用的位置 | 当前验证边界 |
|---|---|---|
| D/I：3322 4e324、3372 52598/52ab6将Host group乘2；所核DLI字段250us，内部125us | wire/native/Host单位分别解释，既有纠正保留 | 不是所有芯片Host字段的默认单位 |
| I：3322 4e3ae/4e40a、3372 52602/5265c：完整方向包时长＋跟随间隔，向上对齐，双向跨度相加 | `audio_iob_airtime`、`audio_iob_slots_measure`、`audio_iob_parent_measure` | 已有模型及受限候选真机；参考ROM精确airtime未知 |
| I：3322 4e4d2/4e500/4e6f4、3372 526fc/52726/528f0累计成员、选择间隔并安装 | 现有单成员proposal/peer/native共用几何 | 多成员及其排列没有开放 |
| D：SDU周期、group、NSE、BN、FT各自存在 | business/service按每向SDU、分片、新传机会及期限检查 | NSE不能直接当新SDU或重传数量，FT不能当端到端时延 |
| S：单组需求≤瞬时空槽并不足以保证下一组可供给 | 本次 `audio_iob_resource`、Host planner新增独立资源门槛 | 是本工程保守持有模型，不声称参考芯片使用同一公式 |
| U：WS63安全退休、DONE→Host take、公开完成退休的可靠上界 | 显式known位；实际OPEN保留UNKNOWN | STOP的2s保护、短测最大值及对端收到均不能填成上界 |

参考原镜像SHA保持：3322 `2f8226b9a9cc39e3282d312a9fc525f845b993c982e6e92cc507ad0f5b73b2da`；
3372 `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。
这是静态证据完整性，不是两款参考芯片硬件验收。

## 跨组峰值算法

`core/audio_iob_resource.h/.c`新增有界周期持有计算。每条记录有相对同一group时钟的
申请时刻a、最晚安全释放时刻b和资源数量u，每组G重复；允许负相位和跨多个组。
资源池总量和其它所有者的不可用量分别输入，不把本次租约再算一遍“已占用”。

占用区间采用闭区间[a,b]。未证明“先归还、后申请”的同刻顺序时，不能用恰好在t归还
的credit保证t的提交。此策略保守但可解释；没有通过排除边界让两credit看起来足够。

持续占用可分解为完整周期和一个环形残余区间。只在各申请相位计算峰值，时间复杂度
最多15×15，与持有跨越多少组无关。输出最坏占用、最长持有、见证相位、池容量及fits。
有效输入的计算返回OK，fits=0仍是资源不足，不能据返回OK报告准入通过。
非法输入不改输出；端点和计数范围有显式64位溢出预算。没有堆、时钟、设备、回调或
无保护static工作区。

`audio_iob_tx_lease_measure`把同一次业务service结果转换成两个独立池：

1. 原生TX：从SDU最早ready（减clock误差）起，保守预留其全部分片，直到该方向FT范围内
   最后保留的RF机会结束（加clock误差）、安全退休及DONE→Host take上界。不能只算首次
   新传结束，也不以ACK成功作为回收前提。
2. 公开TX：同一SDU占一个公开槽，持有到原生完成收集后公开完成退休的声明上界；与原生
   credit分别计算。慢应用/公开完成不会被当作仍然在占同一原生credit。

所有SDU共享一个保守最晚退休端点，可能高估能够提前退休的帧；没有以平均bitrate、单组
PDU数量或“有2个空credit”代替跨组峰值。完整FT/事件机会及方向偏移来自同一生成的wire。
这是资源需求模型，不是无线成功、重试次数或软件调度上界的证明。

三个known位分别表示安全退休、Host take、公开完成退休的上界已明确提供。数值0且位为1
才表示声明的零上界；位为0表示UNKNOWN，返回BUSY且不发布预算。超时保护不能保证
底层已停止引用，不能强制释放来满足预算。事务所有者仍需实际预留、代次隔离、生效前
复核及失败清理；本模块不取得资源、安装配置或返回执行许可。

## Host实际接入

`ws63_radio_planner`已有真实Host OPEN调用，本次在同一业务/peer/resource/config快照、
同一候选完整service结果后调用上述两池计算。完整已知策略且原生模式已支持时，任一池
fits=0将候选拒为RESOURCE，即使PHY、时隙和逐SDU期限计算都通过。未知或已知可行都不会授予PROOF_ALL，
现有native/peer/bench/时钟/服务/更新门槛保留。硬件原2ms期限、两credit、60ms缓存、
14/13、A8/R6、源相位、优先级和正式PCM内容未改。

实际OPEN读取原生总槽数及其FREE/QUEUED/INFLIGHT/DONE状态；DONE仍是未归还资源。
公开TX容量来自本构建固定池8槽。三个退休时间界目前均未知，known=0；公开池的占用
及其它层资源没有因此获得证明。观察版本升为2，冷报告 `RADIO_TX_LEASE` 明确记录
UNKNOWN或NOT_EVALUATED，不能用全零输出假称“零持有／峰值零／池已通过”。

`business_review_evidence.py`保留v1旧日志读取，v2强制每个候选有唯一、同slot的资源记录；
禁止伪造已知位、fits、峰值或成功结果。manifest两端版本必须同型同值，不能静默混用。
这一步真实调用了资源策略门槛；当前known=0的硬件路径会在未知门槛返回，不会执行
闭区间峰值运算，后者由已知声明策略模型验证。**不是可执行AUTO或硬件跨组上界通过。**

## 验证与重现

- 默认 `host-cross-group-budget-20261105-r2` 219/219，大池
  `host-cross-group-budget-pool-20261105-r1` 220/220，ASan+UBSan通过。
- 新资源C测试固定种子0x38633322，6000组负相位、非对称多条持有、跨多个周期和单位权重，
  与独立逐时间点/逐实例枚举对照。另测恰好周期边界、长持有、UINT32/UINT16极限、非法
  端点、失败不发布、FT、clock误差、慢Host take、慢公开完成、分片和双方向。
- 实际Host planner模型：几何仍可行而native不足、public不足分别拒绝；未知不等于零。
  既有双向不对称需求、逻辑/G-T角色映射、旧/新epoch、首次4份冻结与失败回滚继续测试。
- 首轮SDK通过编译/链接后被旧调用点审计拒绝，原始 `build-cross-group-budget-node1-20261105-r1`
  保留。原因是GCC把两次调用合并到一个局部尾跳入口，分别涉及真实容量读取和两个池。
  修复审计按实际ELF FUNC边界，只允许无分支/无SP或link写/无store的有界局部准备指令与
  精确tail目标，记录两个真实调用点；反例包括间接调用、SP/RA改写、store、分支及可fallthrough
  入口。没有把“符号存在”改成通过。完整CFG、间接planner调用及ROM仍不在静态证明范围。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_business_review_evidence test_pcm_profile
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/business_review_evidence.py RUN --phy PHY_JSON
```

以上命令仅构建/分析，不烧录或复位。正式工具说明维护在 `tools/ws63_audio/README.txt`。
SDK/栈/固件SHA及本地源码commit由本阶段证据目录/receipt固定，硬件另行记录，不能混报。

两端SDK `build-cross-group-budget-node1-20261105-r2`、
`build-cross-group-budget-node2-20261105-r1`通过；manifest分别450/450、452/452，
各244个C/H与当前实现匹配。13项实际business/双池调用门槛、原17项kernel和12项hook
审核通过。295项evidence工具及64项reference/stack/profile/campaign测试通过。
signed SHA-256分别为：

- node1 `2936fa5d90c42c6bbfe9c715d04b00c272cf3de61d126220e80f1a5b28e27c7b`。
- node2 `fc449376b4971998d258e7d460bd91c6dd78f7dd0db525a58b5ead97e96429bc`。

音频组件SRAM输入144279B、RW144251B，比8e06e7be增加1184B；非SRAM代码/RO分别
181668/181802B。不是全机RAM，不含padding/堆/任务栈/厂商对象/Controller EM。
所选OPEN2720B、构造2880B保持；query288B、TX lease144B、周期池112B为各自入口帧。
跨池调用含编译器局部outline，静态工具保留未知的边沿保留量，不能把入口和544B
写成完整峰值。冷报告前沿208B；ROM、间接planner分发、IRQ上下文仍需另计。
完整源码/测试/工具/构建/命令索引位于 `cross-group-budget-evidence-20261105-r1/`，
receipt记录实际本地commit。软件提交时本候选尚未烧录。

### 双SDU回归与拒绝分类纠正

`88ea3de7`之后补充两个独立SDU/组的C helper与真实planner测试，区别于原有一个SDU/两
分片。目标48k24/stereo/5ms、10ms组、14/13、NSE2、新包2的几何/service条件模型仍
可行；在“各SDU从最早ready即预留、直到FT最后机会才释放”的政策下，即使把三个退休
时间故意声明为理想0，原生和公开池的计算峰值均为4，原生2槽fits=0、公开8槽fits=1。
这说明单组所需2个新PDU≤瞬时2空槽不充分；**不是硬件至少需要4槽的证明**。未来按
cutoff延后预留/提交可降低占用，必须同步验证截止时间和实际生产路径，不能只改预算数字。

补测同时发现原实现会以RESOURCE覆盖已知多SDU原生模式不支持的NATIVE分类。已修正
为保留NATIVE主拒绝，同时单独保留池峰值/fits记录；真正原生支持的单SDU路径仍独立
拒绝native不足或public不足。未因资源充足开放多SDU，也不把配置不支持伪装成重试可解
的暂时资源不足。`host-cross-group-budget-target-20261105-r2`及pool-r2分别219/220通过
ASan+UBSan；r1为分类纠正前模型，原始快照保留。

本段分类/测试增量仅经过主机编译与模型验证，**未重新SDK构建或烧录**。两板实验使用
`88ea3de71464d2d7e152c3ce249f6d31739dca9c`冻结固件；实际known=0，不会进入本段known=7
分支，硬件结果不能记成本段主拒绝分类已验收。证据及独立commit receipt位于
`cross-group-budget-target-evidence-20261105-r1/`。

## 88ea3de7 两板硬件执行

烧录并测试的是88ea3de7冻结的两个SDK候选，signed SHA与上文相同；四次flash/reset
退出码均0，原始metadata保存。随后8644c4e5仅修正已知策略下的拒绝分类并增加模型测试，
没有重烧，不能把以下结果算到该已知策略分支。两轮分别45.1888/45.1608秒完整观察，
源配置3秒；不是45秒持续PCM或长测。实际格式仍48k24/mono、1440B/10ms、加密、60ms sink，
不是最终stereo5ms/30ms。没有操作GPIO、逻辑分析仪、I²C或ES8311。

| 角色映射与端点 | 实际提交 | 正式RX回调 | 实际有效消费 | 补零 | native RX错 | r1 dispatch迟到 |
|---|---:|---:|---:|---:|---:|---:|
| G305/T301：G305 | 300 | 295 | 289 | 5 | 4 | 2 |
| G305/T301：T301 | 304 | 296 | 291 | 4 | 4 | 0 |
| G301/T305：G301 | 300 | 295 | 289 | 4 | 3 | 2 |
| G301/T305：T305 | 303 | 300 | 295 | 0 | 0 | 0 |

- 四端真实OPEN review各执行一次，输入与正式配置/accepted wire/父窗口一致；原生总量2、
  全部FREE，公开TX构建容量8。三个退休界known=0：GFSK条件几何不可行时NOT_EVALUATED，
  PSK条件可行时明确UNKNOWN。没有零持有或资源通过的假记录；selected/proofs/execute均0。
  实际snapshot→复核结束888/860/873/903us，只是有限样本，不能填成未来服务上界。
- 两轮v2 business独立报告均通过完整性；PHY actual readback2644次无mismatch，仍14/13、
  event27/group80/NSE1。runtime、kernel及task-switch观测完整性均通过，**不是PCM质量通过**。
- 四端正常TERM/释放，已列native/RX/TXPD/buffer/public池均0，credit恢复2。1207个TX的
  submitted/programmed/returned/collected一致，结果仍UNCONFIRMED。历史字段tx_error包含
  未确认结果，不能说1207次空口都失败；资源回收也不证明接收。
- 正式回调1186帧，应用内容/重复/乱序/越界及ISR回调错误记录0；独立工具按旁路序号
  重建期望模式，复算每端4个正式回调保存的全帧CRC，共16份见证匹配。这不是16份原始
  全帧payload捕获，没有独立保存全部载荷。实际消费1164帧，另22帧在STOP后清理取消，
  13次补零不算成功。没有拿“CPU快照里有PCM”作正式接收。
- 实测Host峰值最高3620/8192B、overflow0；1207个source job最大2552us、overrun0，
  完整callback样本最大2888us。它们含调度/抢占且不覆盖未来异常路径，不能据此填SERVICE。
- 四次真实G r1迟到均保留：G305 group284/316，分别超原2ms5/162us；G301 group148/313，
  分别超33/1us。group316/313没有同due实际timer firing记录，保持UNKNOWN，不拿最近一次
  source timer替代。G的旧分层unfragmented对账诊断仍失败，原control-result两轮FAIL/exit1
  及aggregate_format_coverage=false均未改变。
- physical_bound_verified仍false、消费calibrated=0。本机约62ms驻留不是已校准跨端时延；
  不据此判≤100ms或≤30ms。恢复、安全负面、完整普通SLE及长测本轮未执行。

实际任务切换证据及解释限制见 `schedule-response-trace.md` 硬件节。两轮原始UART和
campaign位于 `control-cross-group-budget-g305-20261105-r1`、
`control-cross-group-budget-g301-20261105-r1`；同名前缀phy/business-review/runtime-budget/
kernel-context JSON为正式工具独立分析。源码88ea3de7、命令、固件SHA、分析退出码与
原始索引固定于 `cross-group-budget-hardware-evidence-20261105-r1/`；便捷汇总JSON不是
新增验收器。当前G301/T305已正常结束，无本轮采集；goal保持ACTIVE。

## 仍需继续补齐

本节保留 TX 阶段当时的边界；三层 RX 算术已由下节接续，真实边界仍待验证。
该阶段只完成跨组TX池计算与Host拒绝接入。原生RX队列、周期重组槽、公开抖动缓冲仍须按
各自所有权/释放端点分别建账；不能把一个池的容量借给另一个。可靠处理/IRQ/时钟界、
多SDU原生身份/供给/加密计数、当前父窗口下5ms支持、资源真实租约、正常初选和在线更新
事务（接受/instant/确认/回退/迟到事件）继续未完成。业务最终要求不变；不得为允许更多
候选而删除保护或填入UNKNOWN的假值。后续硬件仍以正式回调、实际sink、独立时延校准、
资源回收、安全/恢复/SLE及原长测门槛分别验收，goal保持ACTIVE。

## 三层 RX 持有预算：模型与接入

本阶段接续 `5d1e117b678b9d88a268cb25847da3f471020896`，没有重新还原参考镜像或
照搬其字段。已有 3322/3372 参考的 30 输入、24 输出再次 54/54 匹配，结果保存在
`artifacts/ws63-audio/rx-lease-reference-20261105-r1.json`。另直接复读两份已保存反汇编：
3322 `4e324..4e32c`、3372 `52598..525b8` 的组单位转换，以及 `4e3be..4e3f0` /
`52610..52642` 的两次包时长调用、加125、商/余数进位与双向相加。它们支持既有
“完整方向包时间→间隔→对齐→跨度→成员排列/安装”的结构；参考 ROM 函数体和真实
运行效果仍未知。本次 RX 持有公式是 WS63 工程设计，**不是还原出的参考芯片算法**。

`audio_iob_rx_lease_measure` 复用同一个 `audio_iob_resource_measure` 闭区间算法、
业务 service 结果、wire、方向映射及 channel 所有的 scratch，顺序计算三个独立池：

| 池 / 当前所有权依据 | 保守申请端点 | 安全释放端点 / 必需证据 |
|---|---|---|
| 原生 RX queue：ISR 完成有界复制、发布并释放 EM 描述符；任务回调返回后才推进 tail/used | 每个事件的该方向机会起点减 clock 误差，数量为明确声明的 records/event | 该机会完整包结束加误差及 native hold，覆盖 ISR 延迟/复制/发布、任务等待和借用回调返回。只测 publish→return 不够；每个机会都计算，不能只按 BN/新包数推断重复/重传到达 |
| periodic RX：push_timed 组装并持有至 delivery；deliver 虽先减 used，busy 仍保护借用存储 | 每个 batch SDU 保守从本组首个该方向机会即占槽 | 同一 service 的 delivery（含 FT）加误差及 periodic release，覆盖晚调度、缺片/过期和回调返回；2ms grace 不是任务响应上界 |
| 公开 RX：core 复制，正式 receive 回调后仍为 state2；sink consume/expiry 回调返回才释放 | delivery 减误差，不提前假设正式接收成功 | delivery 加误差、periodic release 和 public hold；后者至少覆盖同一候选的 sink delay，并包括播放调整、慢回调及回收 |

三层复制分别承担“先归还 EM”“片段/交付时刻”“正式回调后持有至消费”的职责；
目前没有删除任一层、扩大队列/credit/播放缓存，或把一个池的空位加给另一池。
Controller EM、其它连接、停止故障后的保留引用仍须另算，不含在这些容量中。

到达、native hold、periodic release、public hold、完整三池同 epoch 快照分别设 known 位。
缺任一位返回 BUSY，输出不发布；零数值不代表零上界。当前 OPEN 只取得原生/periodic
的部分实时占用，公开 RX 占用及全部可靠时间界尚未提供，因而 known=0。不能把公开
unavailable 的占位0写成“已核实没有占用”。配置清零也不证明底层引用已停止。

每条租约用 [acquire,release] 闭区间。此次补充 acquire==release 的单瞬间租约：仍需
一个资源，不是空租约。未证明同刻先释放再申请时，不能用该资源支付新申请。
错误/溢出只改变 caller-owned scratch，不发布部分三池结果；无堆/设备/时钟访问。

### 候选、拒绝和观测的一致性

同一次 ws63_radio_candidate_query 在完整 PHY/geometry/parent/service 后计算 TX 和 RX，
两者复用同一 workspace，RX 对应 1-first_direction。已知策略下任一 RX 池不 fit 则拒绝
RESOURCE；原生多 SDU/分片/NSE 不支持仍为主拒绝 NATIVE，分账保留所有池结果。
无论已知策略可行还是 UNKNOWN，本阶段均未增加 proof 位或授予安装/执行许可。

冷报告版本3为每个候选保留 RADIO_RX_LEASE 和依次为 native/periodic/public 的三份
RADIO_RX_POOL。旧版本1/2继续读取；版本3不得缺层、重复、乱序或混用两端 manifest。
工具区分 UNKNOWN / NOT_EVALUATED，拒绝伪造 fits、零持有证明和完整快照。
SDK 链接审核增加真实 query→RX helper、三个 pool 计算和三份冷报告的调用点；仍是
所选 ELF FUNC 边界/有界局部尾跳证据，不是完整 CFG、ROM、IRQ 或 WCET 证明。

### 验证和剩余边界

模型新增两方向、同组两个5ms SDU、分层不足、慢任务/借用回调、额外重传机会、FT、
时钟误差、31种缺失 known 组合、零时长、溢出、非法输入及失败不发布。峰值另用独立
逐时间点/逐实例枚举对照，保留原6000个固定种子通用区间反例。

一组条件例子：10ms组、两个5ms SDU、1404us完整方向包、27槽事件间隔、14/13槽、
100us时间误差、native hold500us、periodic release2000us、public hold60000us。原生峰值1，
periodic 依第一/第二方向为4/3，公开 RX 峰值13，大于12槽。它是所声明保守策略的模型
结果，**不是硬件至少需要13槽的证明**；必须核查实际生产、释放顺序和时钟/播放调整，
不能仅扩大缓存或删边界来开放5ms。第三个重传机会增加 native 需求，不增加新 SDU 数。

首次测试的手写预期把上述 periodic/public 峰值写为3/14，断言失败；原始
host-rx-lease-20261105-r1、host-rx-lease-pool-20261105-r1 保留。独立实例枚举确认应为
4/3及13后纠正预期，没有放宽预算或验收器。public hold 小于配置 sink delay 也被拒绝，
不能用矛盾配置制造 fit。

当前工作区含先前尚未完成的 after-source due 候选。为防混报，另从上述提交导出组件，
只叠加本 RX 里程碑文件，最终为 rx-lease-stage-20261105-r3/source。该独立源码快照及其
CMake/ASan/UBSan 命令和结果是本阶段主机证据；working-tree 模型另存，不混为固件。
本阶段 SDK 不启用 due-service/priority/after-source，不凭其构建推广未完成候选。

复现（从本里程碑提交检出后使用新名称；不烧录/复位）：

```sh
python3 tools/ws63_audio/test_host.py NEW_RX_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_RX_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_business_review_evidence test_pcm_profile
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/rx-lease-evidence-20261105-r1/index.json
```

最终独立快照默认222/222、大池223/223 ASan+UBSan通过；300项 evidence、66项
business/profile/stack/reference工具测试通过。working-tree另一次223项包含未完成的
after-source模型，不能据此把该候选写成已发布。

最终SDK为 build-rx-lease-node1-20261105-r3、build-rx-lease-node2-20261105-r2；17/17
所选真实预算调用/报告门槛通过，manifest分别456/456、452/452匹配。signed SHA-256：

- node1：799f024eac365c6d9d84ec9854bcf212696be546d7003b6d211a7e2501b7395e。
- node2：c4e6acdadeec844497b92968a30169775dd2eb6a2098458077ca5cd94ead3f58。

SDK完整保存了当时工作区源码：245个C/H中241个与独立里程碑快照相同，四份不同为
audio_control.c、audio_pcm_endpoint.c/.h、test_pcm_due_service.c（另有CMake测试项差异）。
这些是已保留的after-source在制文本；本SDK未启用三个due宏，实际bin无DUE_SERVICE、
DUE_PRIORITY_SCOPE、DUE_AFTER_SOURCE标记。**固件以完整保存的dirty源码/manifest识别，
不能只凭本地commit重述成245份源码完全相同**。本阶段只提交RX相关文件。

两端组件SRAM已分配输入145567B、可写145539B，非SRAM代码/RO为182261/182391B；
不是全机RAM，不含padding/动态堆/Host任务栈/厂商对象/Controller EM。RX汇总从深层局部
移到同一channel所有的workspace，首次原型query入口400B降为304B；RX helper176B、
pool计算112B，冷report48/32B。OPEN/构造所选驻留2736/2896B；新RX计算/报告均有实际
边，但编译器outline处保留SP仍未知，整体前沿输出null，不机械将全部入口相加。
这不是8KiB任务完整峰值证明，硬件仍须分阶段水位验证。

源码/工具/独立快照/测试/构建/栈及早期输出的SHA索引保存于
rx-lease-evidence-20261105-r1/index.json，receipt记录实际本地commit。提交时新版本硬件
未执行；此前 v1/v2 原始
FAIL/UNCONFIRMED 和正式回调/补零/资源分账不改写。完整响应/时钟界、真实租约、多 SDU
身份/安全计数及供给、早期业务准入和正常在线更新（接受/instant/确认/回退/迟到隔离）、
两板角色交换/外部时延/长测/安全/普通 SLE 均继续按原 goal 验收，未完成不计通过。

### dbbbb840 两板硬件结果：预算分账成立，PCM 质量未通过

两轮都是48kHz/LE24/mono、1440B/10ms、PSK4M/MCS10双向加密候选，源3秒，完整观察
45.168936s / 45.203540s。最终目标 stereo/5ms/30ms、原320B/10ms和640B/20ms的完整
回归均不能由本轮替代。due-service/priority/after-source都关闭；保留原14/13、A8/R6、
源相位、r1 2ms、60ms缓存、两个native credit和原优先级。本轮不是与2c18fbb0的单变量
比较，不能把质量差异归因于新RX预算，也不能据短样本推广改动。

| 角色/板 | TX提交 | 正式RX | 有效消费 | 补零 | 原生RX错误 | r1 dispatch迟到 |
|---|---:|---:|---:|---:|---:|---:|
| G301 | 300 | 280 | 274 | 20 | 0 | 21 |
| T305 | 304 | 300 | 295 | 0 | 0 | 0 |
| G305 | 300 | 295 | 289 | 5 | 0 | 6 |
| T301 | 304 | 299 | 294 | 1 | 1 | 0 |

- 四次flash/reset都退出0，之后才开始对应campaign；两轮原始control退出1、pass=false，
  仍明确1440B legacy aggregate unsupported。G层级严格质量/periodic交付检查false；
  没有通过修改判据把迟到、缺帧、补零或TX未知改成成功。
- phy/business/kernel/runtime四组正式离线工具的观测完整性都通过；2648次PHY/槽读回
  mismatch0。四端每个可行PSK行都有独立三层RX记录，known0/UNKNOWN、fits0/proofs0/
  selected0/execute0；GFSK不可行行NOT_EVALUATED。已编译的三个pool调用不等于这轮
  执行过已知界的峰值运算：当前helper在unknown输入处返回BUSY，正向计算仍由模型覆盖。
- 1208份TX提交=装载=安全返回=Host collected；全部仍为UNCONFIRMED，不是空口失败
  或ACK成功。正式1174帧，实际有效消费1152帧，剩余22份已交付公开帧在正常STOP后
  cancel_after，补零26不计成功。正常TERM_RX或真实TERM/ACK、STOP/RELEASE均已记录；
  已列native/RX/TXPD/buffer/public资源归零、credit2。没有由此证明异常回收/重启安全。
- 正式endpoint bad/duplicate/ISR为0；16份正式回调CRC见证与确定性PCM重建相符，
  **不是16份独立原始全载荷捕获**。没有从汇总中新增未单独记录的乱序/CRC硬件语义。
- 全1208个源job记录配对，最大2856us、overrun0；观测callback最大2976us。所有已记录
  配置/OPEN/START/STOP/RELEASE与稳态栈水位overflow0，最高3796/8192B；<=7KiB只是
  当前工程余量门槛，不是所有IRQ、安全、故障或未来任务服务上界。
- physical_bound_verified=false，消费calibrated0；约60ms本地驻留不能当跨板E2E，
  本轮无GPIO/LA测量、5ms多SDU、在线AUTO/更新、受控恢复、加密负例、完整SLE或长测。

两份历史v2 campaign重放的旧结果在忽略新null RX可选字段及工具SHA后相同，输出为
rx-lease-legacy-replay-20261105-r1；没有改写历史FAIL。248份独立组件文件已与软件提交
逐字节复核，结果在software evidence的postcommit-source-verification.json；SDK仍按
上文dirty快照识别。此次另澄清native_hold输入从RF完成开始，必须包含ISR延迟/复制/
发布，单独publish→return的测量不能作为这个上界；只是注释澄清，计算/固件未改，
实际known始终0。public hold也必须包括真实core缓存/播放调整/应用借用返回；当前
core60ms不会因影子业务写入10ms目标而自动改变，生效前仍需真实配置与证明。

原始campaign为control-rx-lease-g301-20261105-r1、control-rx-lease-g305-20261105-r1。
同名前缀.phy/.business-review/.kernel-context/.runtime-budget.json由正式工具生成；
rx-lease-hardware-summary-20261105-r2.json仅为便捷聚合，不是验收器。硬件/源码/完整命令/
原日志/双向结果/软件索引链保存于rx-lease-hardware-evidence-20261105-r1/index.json，
receipt固定本地文档提交。

设备操作重现（先按已有serial_flash接口烧录对应node，并确认两路退出0）：

```sh
python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build BUILD_NODE1 --node2-build BUILD_NODE2 --client-serial 23121301 --seconds 45 --full-window
python3 tools/ws63_audio/phy_evidence.py RUN > NEW_PHY_JSON
python3 tools/ws63_audio/business_review_evidence.py RUN --phy NEW_PHY_JSON > NEW_BUSINESS_JSON
python3 tools/ws63_audio/kernel_context_evidence.py RUN > NEW_KERNEL_JSON
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy NEW_PHY_JSON > NEW_RUNTIME_JSON
```

第一条会复位、配对和运行无线业务；后四条只读已有文件。交换角色需将node1烧录305、
node2烧录301并改client-serial。当前两端已正常结束，停留G305/T301，无本轮采集或构建。
下一层继续工作期间跨due与绝对唤醒/真实Host响应、全池同epoch快照/实际预留和退休、
多SDU身份/持续供给/安全计数，再接业务驱动初选与正常更新/确认/回退。原M0～M5和
stereo5ms/30ms继续未完成，goal ACTIVE，不移除任何原失败或放宽门槛。

## 2026-12-14 双声道 5 ms 的公开提交额度

要按时发出每个方向的 48 kHz、24 bit 双声道 PCM，每 5 ms 需要一个独立的
1440 B SDU，两个方向共 4.608 Mbit/s。当前 WS63 有八个公开 TX 槽，但每次
公开提交复制成功即扣一枚额度。两份被接收后，即使底层还没被调度，也无法
接收第三份。仅当底层已安全退休且公开完成处理交还额度才可复用。主机
`test_source_credit` 在现有已准入的 10 ms 模式验证了这个限制。

条件模型采用加密 PSK 4 MHz、MCS10、单段 BODY 1443 B、另计链接态及索引
4 B、MIC 4 B，PHY 数据为 1451 B，含编码的单向时间上界 1404 µs。实际
封装与每种控制器的可用模式须另验。10 ms 组含两次双向机会、FT1，
13/13、14/13、15/13 tick 按方向分配。按 30 ms 期限和父窗口筛出 966 组
时序条件，共 146034 个含重复权重的 A/R 组合。当前单 SDU 路径全部拒绝。
输入上界未知时租约模型返回 BUSY。以下是有意给定乐观界的灵敏度计算。

|公开层占用假设|G 峰值|T 峰值|双方均在两枚内|
|---|---:|---:|---:|
|最早准备至整组结束，归还处理用时取零|4|4～5|0|
|推到最晚准备，仍等整组结束|3～4|3～4|0|
|假设每事件末能独立归还，最晚准备|2～3|3|0|

14/13 的测试点使用 A=5500、R=6500、Host 预算 2000、目标缓存 10000 µs。
两端八个槽放得下四份，但若原生额度和公开提交额度各为二，均不足。把两份
原生预留推迟到整批临近截止时才扣，只能给 T 的准备、退休和 Host 取回合计
1970 µs，1971 µs 时闭区间已重叠。即便原生约束成立，早先提交的两份公开
PCM 仍占用额度。另按 5 ms 绝对相位约束工作结束，24549 个候选中 T 的首份
独立归还与下组首次提交仍无法错开，14/13 至少相差 655 µs。上述缺口以现有
所有权及假定边界为条件，不能外推为芯片上限。未增加队列或额度。

`phase/ticket.py` 重新核对 20261116 两轮单声道 1440 B/10 ms 的四份 UART。
2137 笔 UNCONFIRMED 可按同票关联提交、装载、退休与取回。最长本地驻留
18486 µs，归还到取回的单项最大值 7322 µs。未覆盖每票公开扣减和归还时刻，
不同峰值不可相加。这些记录仅用于说明既有路径存在等待，原始 FAIL 保留。

证据在 `artifacts/ws63-audio/stereo-periodic-budget-20261214/`，源码
`2276fb9cd` 加 `tests.patch`，70 项 SHA256SUMS 摘要
`a87d5d70318c81f0a64bb8f4980033f8bfd8f5a269de4347fa416a8c195d84c2`。
按该目录 README 在副本运行两组探针。14 份结果与先前独立复算逐字节相同。
`host.sh` 的 ASan／UBSan／LSan 全套为 1824/1824、1825/1825。
此次无 SDK 构建、实板或 RF。双声道能力、真实多 SDU 排程、可证明的租约、
校准消费时延及 AUTO 仍未通过。

### 公开提交额度接入 OPEN 影子评审

`audio_backend_submit_credit` 从真实媒体所有者取代次、上限、本代持有数。与
`audio_backend_tx_pressure` 共用锁内的票据、状态、占用和归还一致性检查。
票据明细仍限活动流，评审可在 ENABLE 未完成时取数。评审前后代次、上限或
占用不一致会使快照过期，两次一致也无法排除中间等量周转。没有真实 owner
或没有可证明的退休时限，均不授予执行权。评审不发包、不改业务参数。

周期内每个 SDU 的公开拷贝与一枚提交额度同生同退，分片不重复扣费。
预算从公开槽峰值中扣除无关物理占用，再与本流配置上限比较，不用瞬时 free
重复扣减同代拷贝。适用范围为单一 TX 流，跨代混用由快照拒绝。新字段
`lease.submit_result` 分开表示未评估、时限或额度证据不足、可容纳与不足。
若原生模式本身不支持，仍保留 NATIVE 首因。结果保存在影子记录中，未增加
活动串口行，也未把固件中现有的未知时间界改成零。

- 源码基线 `a2ac0691e` 加 `owner.diff` 和私有 `audio_submit_credit.h`，
  以 `changes.sha256` 为准。主机 1824/1824 与 1825/1825，均含泄漏检查。
  离线 14/13 双向各得原生 4/2、公开槽 4/8、提交 4/2，独立不足 -13，
  主因 NATIVE，execute=0。另测原生充足而提交独自不足、缺快照及同代重复计费。
- 沿用 T301 RX_WAKE 配置构建 `build-submit-review-t301-20261214`，
  ELF `8646072442ebe302d98e09581c68ddf63b0ba10a5f3bc560cab4e698c6ec8847`，
  签名 `3d4ce811b9a1f7b1b0360a9778e4ed44fe1b998f50e307b2284579743774a92e`。
  最终链接有两次实际快照调用及候选租约计算。相较旧 RX_WAKE 的 channel
  静态对象增加 136 B，review_business 仍 400 B，候选查询静态帧 352→368 B。
  无完整调用栈或在板耗时结论。签名长度 1786240 B，超出原 T301 回读覆盖
  384 B。本构建仅验证链接，未安装，不沿用旧区间作新固件验证。
- 在仓库根执行 `python3 -B artifacts/ws63-audio/stereo-submit-review-20261214/proof.py`
  复核 SDK 快照。该目录还含 host.sh、limit.sh、sdk.py 及原始结果，应在
  副本和新输出目录重建。24 项 SHA256SUMS 的摘要为
  `1e4d8670f39df7ee75da62e2ffca6f27a3382eec455ea1f9d7d52eb6e976492a`。

### 2026-12-16　业务评审保留已协商机会和原生缓冲限制

旧评审先把每组事件数写回 1。多 SDU 或非单次 FT 的组合可能先因时限未知返回，
没有同时标记执行适配层缺口。另一反例是有充足 EM 的短帧。当前帧能放下，
按协商上限保留的完整 PDU 却超过安装器的固定预算。见原版断言
`artifacts/ws63-audio/host-capacity-review-20261216/ceiling/red-ON.ctest.log`。

现在以协商事件数作下界，按两个方向的新包需求再增加事件。多一次机会不会
自动证明重传。当前执行链每向要求一组一个 SDU、一次事件、FT=1，若任一方向
没有与组周期匹配的备选周期，独立保留 NATIVE 缺口。若存在可选周期，仍须
逐组合检查。本约束仅描述现有服务和适配层，不能扩展为硬件限制。

周期帧的 COMPLETE_PDU 以每向 min(协商 PDU 上限, max_pdu) 加 MIC 做容量检查，
采用安装器的 AUDIO_WS63_NATIVE_BUFFER_BEFORE_MIC，真实 EM 另验。历史单声道
10 ms 的 SINGLE_SDU 语义保留。两种策略都不把业务长度当成完整空口长度。

| 1440 B 业务例 | 受保护本地预算 | 结论 |
|---|---:|---|
| 旧单声道单 SDU，MIC4 | 1444 B | 只验本地 SDU 容量 |
| 链接周期模型、带索引、PDU 上限 1447、MIC4 | 1451 B | 1450 仍不足，原生 1444 更不足 |
| 5 ms 双声道装入 10 ms 组 | 每向两个独立 SDU | BN、时限和公开额度仍需分别准入 |

**证据层级。** 历史四份板端记录只实见 1528 B EM、PDU 1447、MIC4 和 tx_max
1440。uart-replay.json 保留摘要及路径。没有据此增加新能力。公开 PCM 及实际
周期路径仍有限制。48 kHz、24 bit 双声道 5 ms
的正式建链与运行未验。本次为安装后的候选评审，主拒绝和 UNKNOWN 保留。
不改变当前安装、收发、加密、credit 或调度。

上述证据目录的 82 项清单摘要为
`e0d98154381f24732e422bf4ff37f70c0e9a80546217e062982eba3c4e60d5f0`。
合入前基线 777255e6f。host/host.sh 的两套 Clang 消毒器测试 1838/1838、
1839/1839。paired.log 为 118 项工具测试。未为这项评审单独烧录。

```sh
k=artifacts/ws63-audio/host-capacity-review-20261216
(cd "$k" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$k/ceiling/check_uart.py" "$PWD" | cmp - "$k/uart-replay.json"
PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_body_transport_profile \
  test_control_campaign test_gfsk2m_build test_host_wall test_pcm_profile test_business_review_evidence
```

### 2026-12-16　周期输入限额与完整 PDU 容量分开检查

**源码复核。** 服务的 `work_open` 用 `extent.body_bytes` 打开原生 TX。
`ws63_service_sdu.c` 准备发送时核对同一上限。此前业务评审拿裸 PCM 比较，
差了实际软件生成的分段／长度和组内编号。只在已明确采用周期 BODY 的构建把
所有者传入评审。选择本机发射的无线方向（G 第一、T 第二）并复用该方向
的 `frame_extent`。不能从几何布局推断软件所有者。原生执行能力的拒绝仍
优先于临时额度不足。离线 v2 复核相同规则，保留旧 v0、v1 的原结论。

| 单片 PCM | 原生输入要求 | 含 4 B MIC 的 BODY | 链接态且含类型索引的完整 PHY 数据预算 |
|---:|---:|---:|---:|
| 320 | 323 | 327 | 331 |
| 1440 | 1443 | 1447 | 1451 |

**主机验证。** 原决策在新增非对称用例失败，见 red-ON.ctest.log。两种角色、
有无 MIC、长短两个本地方向及两侧清单版本均已覆盖。额外大池用例生成
48 kHz、24 bit、双声道 5 ms 的单个 SDU，两个 1532 B 模拟块对齐后可用
1528 B。1442 B 限额拒绝且 EM 不变，1443 B 提交、逐字节解码、原地址
恢复与额度归还通过。运行真实 C 所有者，分配器、时钟、安全查询及硬件
退休用夹具。没有模拟空口成功或提高服务能力，公开格式仍拒绝该高档。
本项没有解决安装前的 1451 B 容量担保、每组两份 SDU、调度和 AUTO。
与方格的 opaque 互通和 CDC1 单包 MIC 证据分开。

基线 830435147，完整变更和身份见 applied.patch、source.sha256。
目录 `artifacts/ws63-audio/native-input-20261216`，清单 20 项，SHA-256
`ec8225934be12ce3cde3ea067754f3fc8badc96be4bc783990312aa115784a07`。
Clang ASan／UBSan／LSan 的小池 1838/1838、大池 1840/1840，工具 139/139。
此节点未单独构建 SDK 或操作设备。验证时从仓库根运行下列命令，
两份主机 CMake 配置见 host/host.sh，重新构建使用新的输出目录。

```sh
b=artifacts/ws63-audio/native-input-20261216
(cd "$b" && sha256sum --quiet -c SHA256SUMS)
bash "$b/paired.sh"
```

### 2026-12-16　原生 TX 首次发布前的队列复核

`ws63_native_tx_open` 首次检查旧队列后解锁，分配两个 TXPD 和数据块。
在最后一次分配时模拟 env+240 或 +252 出现其他任务的新工作，原代码仍发布。
旧主体配新用例在第 190 行断言失败。修正后在原发布锁内先验绑定、保护、
参数，再复核两条队列。占用时返回 AUDIO_E_BUSY，只退本次申请的两个描述符
和数据块，恢复节点地址，保留外部队列。占用尚在的下一次 OPEN 不再申请。
没有在 ISR 分配、增加额度或更改包长。未证实板上发生过此竞争。

前置核算单列。固定历史 ELF、ROM 的 285 条指令和四份旧 UART 支持公共池及
分配器约束。主机 12 项预算场景与 4 项 RX 长度夹具分别重放。即使 1532 B
步长可容纳本地提交，也不能把观测到的空闲块作为首装生效前的容量担保。
RX 夹具假设非空扣 4 B，在 1443 B 上限接受 1447、拒绝 1448 和 1451，
均只归还一次。更高档仍需同一实际所有者保留所需资源并复核父链、双向容量
及调度。未增加任何能力。这与 CDC1 的拒因和 T301 发布过期分开验收。

父提交 f9940bce0。Clang ASan、UBSan、LSan 全量小池 1838/1838、大池
1840/1840。此修改未单独跑 SDK、板测或 RF。证据 `native-open-recheck-20261216`
共 552 项，SHA256SUMS 摘要
`b50866e3077a076f0b68fa9580243655cc7a856539ac66faf0e94c41771f2c8d`。
lease/base 为旧模型输入，源身份按 source.sha256 与 support.sha256 核验。
重放时不写原证据目录。

```sh
r=artifacts/ws63-audio/native-open-recheck-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/lease/audit.py" | cmp - "$r/lease/audit.json"
s=src/application/ws63/ws63_audio
d=$(mktemp -d)
bash "$r/quick.sh" "$s" "$s" "$d/open"
cp -a "$r/lease" "$d/"
for m in model rx; do sh "$d/lease/run_$m.sh" | cmp - "$r/lease/$m.log" || exit 1; done
```

### 2026-12-17　周期候选与单片能力

**复现。** 基于 `334980310`。双向 48 kHz、24 bit 双声道的 5/10 ms 备选分别
需要 1440/2880 B。旧初筛只看到了匹配组周期的 10 ms。若存储或资源预算先
失败，后续服务检查没有机会补报需要分片的原生限制。保留 `old-test.log`
和仓内回归 `regression.log`。两种构建原本均拒绝执行。

**修订。** ws63_radio_planner.c 从已验证的周期布局取得每方向可用数据宽度，
按实际 PDU 上限收紧。MIC 在 PDU 之外，不能再扣一次。用每方向唯一匹配
组周期的归一化业务量判断是否必须分片。若必须分片，单事件、单片 BODY
适配器保留 NATIVE 位。其它周期的失败不否定可用组合。v5 离线入口独立重算。
不改变调度、额度和执行权限。320 B 在本例 PDU 327 B 时可单片，临时压至
326 B 后需要分片，恢复后旧拒因清除。16 行和含对照的 32 行复算中各只有
6 行变化，均只补 0x4。小池 0x50→0x54、大池 0x150→0x154。其余原因、
调用次数和 execute=0 保留。

**4 MHz 条件模型。** 对应 PSK MCS10、链接态、带类型索引的周期布局，
1440 B 单片需 BODY 1443 B、PDU 1447 B、含 MIC 的 PHY 数据 1451 B。
5 ms 组不满足 80 tick 父周期约束。即使假设父周期 40 tick、占用仅 1 tick，
T 单片和分片分别至少需 5375 和 5625 µs。10 ms 组下沿用 80/8 tick 父周期和
占用、相位 20、T 提前 4 tick 及原保护。枚举两向 PDU 额度各 103..1440 B
共 1,790,244 对。282,260 对新包数超界，1,500,177 对总占用超界，7,078 对
不满足 T 相位，729 对仅几何可行。两向额度均需 727..753 B，每 SDU 两片，
每组每向至少 4 个新包，T 相位余量为零。增加 1 tick 时即使合计正好 10 ms
也越过 T 端边界。额度 727 B、30 ms 期限、10 ms 缓存、A=5625、R=6500 µs
的条件模型给出 G/T 分别 26974/27849 µs。即使退休、取回和回调耗时均假设
为零，现有保留策略的原生峰值为 8/2，公开槽 4/8，提交额度 4/2。没有
可执行的高格式，也没有实测延迟保证。

**验证。** 两种池各 5 项定向测试，Clang ASan/UBSan/LSan 全量 1842/1842
与 1844/1844，Python 401 项通过。旧重放和 v5 合成对照逐字节不变。
本次没有 SDK 构建、刷写、实板或 RF。证据目录清单 176 项，摘要
`c788b096444efd23851a93ada4245cc6e776628b18848d3c15011486c67c4843`。
在仓库根目录执行，原材料中的临时目录名以本次封存位置为准。

```sh
set -eu
r=artifacts/ws63-audio/native-period-demand-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS && sha256sum --quiet -c results.sha256)
python3 -B "$r/compare.py" | cmp - "$r/compare.log"
d=$(mktemp -d)
cp -a "$r"/. "$d/"
bash "$d/run.sh" | cmp - "$r/out2.txt"
bash "$d/new/review.sh" -DEXPECT_PRESERVED_NATIVE=1 | cmp - "$r/new/review.log"
CONTROL=1 bash "$d/new/review.sh" -DEXPECT_PRESERVED_NATIVE=1 | cmp - "$r/new/control.log"
```

### 2026-12-17　周期 BODY 短业务与安装所需的整片时隙

基于 323a15b02。主机可复现同一条候选报价按真实最大 DATA 片得到可行预算，
但交给 `audio_iob_plan_build` 时拒绝。原生安装在两个方向分别校验
完整协商 PDU 上限加 MIC 的帧时长，再计入各自的收发间隔。切换业务时仍
保留这个上限。只有实际业务片长参与估算会漏报已知的安装限制。

| 4 MHz PSK 加 MIC4 的主机对照 | 业务计算 | 保留上限的安装检查 |
|---|---|---|
| 160 B DATA，PDU 上限 327 | 167 B 加 MIC，197 µs，含 125 µs 间隔需 3 tick | 327 B 加 MIC，350 µs，需 4 tick |
| 320 B DATA，PDU 上限 727 | 327 B 加 MIC，350 µs，需 4 tick | 727 B 加 MIC，724 µs，需 7 tick |
| 48 kHz/24 bit 双声道，5 ms，1440 B，PDU 上限 727 | 2 片/SDU，每 10 ms 每向 4 PDU | 本地额度 2，原资源与原生拒绝保留，未获执行许可 |

对照采用带类型索引的链接态周期布局假设。两个短业务例均为测试输入。
该表不发布新能力或证明实际空口封装。`ws63_radio_planner.c` 的
`slot_margin` 复用相同 PHY 计时，保留业务报价、原主拒绝原因与单独的
NATIVE 位。按本次评审和 PHY 汇集，重新评审会清空，不能用第一方向的余量
补第二方向。显式 BODY v2 离线按同一上限独立复算。缺 NATIVE 位的负样本
原观察器误接受，现拒绝。未修改标准报文、已装时间、credit 或 AUTO。

G/T、MIC 0/4、方向不对称、完整/短片、恢复足额时隙、GFSK 与 PSK
主机对照 28 组。18 组增加 NATIVE，10 组保持原结果。C 初始缺位断言和
Python 原误报均保留。10 次定向程序、两池 Clang ASan/UBSan 与泄漏检查
1849/1849、1851/1851 及 407 项工具回归通过。此节点无 SDK 部署或实板结果。

证据 `artifacts/ws63-audio/short-body-ceiling-20261217` 清单 33 项，摘要
`9e164357358dd315668910ef7aa46cc3a76569f03a7eb2cc58f7b2db66c0ba3d`。
基线、实际补丁及源码指纹分别见 baseline、applied.diff、source.sha256。
复算从本地 Git 取基线，在临时目录构建。

```sh
set -eu
r=artifacts/ws63-audio/short-body-ceiling-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
bash "$r/tools.sh"
```

## 2026-12-17 同组两份 SDU 的时刻和期限

这是 4 MHz 高格式的内部主机模型。基于 83db3481b，未发布能力、未在板上
启用。48 kHz、24 bit、双声道的 5 ms 产生 1440 B，净双向 4.608 Mbit/s。
当前公开格式和 5000 µs 会话准入仍拒绝。模型条件下 1443 B 是每份周期 BODY，
1451 B 是该封装假设下的容量下界，不能替代真实空口读回。两份完整 SDU 与
同一 SDU 的两片需要不同的生成、期限和收件区间。

* 在 10 ms 组、R=6500 µs、Host=2000 µs、缓存 10 ms 的模型中，六组几何共
  34 种合法 A。T 的第二份最迟就绪均越过首份派发截止。14+13、A=5500 时，
  等齐再派发在 Host=970 µs 时首份仍可用，971 µs 时触及 7500 µs 截止即失效。
  单独派发在 2000 µs 的这组样例仍有两份。此处未改 r1 和 2 ms 条件。
* `ws63_native_tx_submit_dual_window` 在原所有者内共用两份额度及一次发布。
  两票分别检查生成时间、期限、收件和目标。按较早期限与共同截止检查复制、
  发布，后续按各自身份判过期。依旧要求安全、PSK4M、大池、正确关联和
  BN2。与原单 SDU 两片、单票及 FIFO 不混用。预检拒绝不写 EM。复制后拒绝
  可改变未发布的私有 FREE 内容和诊断计数，不增加票据、额度债务或可见描述符。
* `tests/test_native_tx_dual.c` 运行真实提交代码，分配、时钟、MIC、调度和
  退休由主机夹具提供。逆序取回时两票生成 9600/14600，期限 39600/44600，
  归还 22100/21100、收集 22500/21200 µs，结果均 UNCONFIRMED。同 OPEN
  再用、计数边界、取消、过期、容量、别名与第二次复制失败独立检查。
  未接入业务或正式接收。两张独立时间记录不足以证明两份载荷符合标准。

证据在 `artifacts/ws63-audio/4mhz-target-followup-20261217/result.log`、
`4mhz-dual-sdu-review-20261217/` 和 `4mhz-dual-sdu-host-20261217/`。
初版强化断言触发 -Wshadow 的日志保留在 covered。修正局部变量名后 merged
使用项目实际 CMake，Clang ASan/UBSan，185/185、207/207。未验证 LSan。
最终清单 86ecc447dce7c0cba08d994cb7d28c3f8e7916c704804ed1d4199d39017247ff。
在根目录用 Bash 重现，输出在独立临时目录。

```bash
set -eu
export CC=clang ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1
for m in OFF ON; do
    b=$(mktemp -d)
    cmake -G Ninja -S src/application/ws63/ws63_audio -B "$b" -DAUDIO_POOL_1440="$m" -DAUDIO_SANITIZERS=ON
    cmake --build "$b" -j6 --target test_{native_tx_pair,native_tx_pair_window,native_tx_dual,service_sdu}_{plain,secure,secure_checked}
    ctest --test-dir "$b" --output-on-failure -R '^(native_tx_(pair_|dual_|producer_BN1_BN2_)|service_sdu_checked_second_BODY_copy_failure|native_input_1443_vs_complete_pdu_1451|direct_sdu_(plain|secure_))'
done
```
