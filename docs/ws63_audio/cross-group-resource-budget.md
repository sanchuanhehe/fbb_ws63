# 跨组资源与时隙执行预算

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

本次只完成跨组TX池计算与Host拒绝接入。原生RX队列、周期重组槽、公开抖动缓冲仍须按
各自所有权/释放端点分别建账；不能把一个池的容量借给另一个。可靠处理/IRQ/时钟界、
多SDU原生身份/供给/加密计数、当前父窗口下5ms支持、资源真实租约、正常初选和在线更新
事务（接受/instant/确认/回退/迟到事件）继续未完成。业务最终要求不变；不得为允许更多
候选而删除保护或填入UNKNOWN的假值。后续硬件仍以正式回调、实际sink、独立时延校准、
资源回收、安全/恢复/SLE及原长测门槛分别验收，goal保持ACTIVE。
