# 2026-11-19：既有历史用于保留标准BODY（5f3b4924，质量仍FAIL）

复用默认OFF的原Host-stage/history，新增explicit paired BODY版本1与真正两代STOP收据
解析；无新媒体检查点/task/queue。21实际C/1474工具/两SDK之后，固定两角色重复4轮，
每端两代3s，28首失败均有完整本post首32点。G16个全跨target、9个精确timer callback
位于已运行Host中；T12个拓扑分列，墙钟不是CPU/IRQ根因。最后代源G1180/1200任务
超过声明3ms、max7607us，T744/1210/max6900us，模型valid不能当执行保证。

正式回调=数字消费3618/补零1151，305准入迟拒/835派发晚/25native错分别保留，四份
原FAIL重放不改；59尾帧DRAIN/STOP保留再START及RELEASE和4815 native安全退休通过。
原13字段8+2quiet/CPU恢复。完整两代periodic_chain关联、安全恢复、SLE、AUTO/高格式
低时延及长期门槛继续未完成；RF未接音频板、E2E未校准。精确阶段分区、固件SHA/
首末源时长与复现见delivery-time-contract.md最新节及
artifacts/ws63-audio/host-history-body-hardware-20261119-r1/phase-review.json。

---

# 同一次 Host 调用的阶段历史与周期交付预算

2026-11-07，接续98e5f430。完整 WS63 PCM goal ACTIVE，M0～M5和已批准的
4MHz/AUTO/stereo5ms/1440B/≤30ms目标未完成。复用delivery-time-contract.md、
receive-budget-timeline.md及late-complete-policy.md；不重复建立时间合同、播放轴或时隙计算器。
原10ms/320B、60ms/100ms、r40/16B/宽窗口及当前隔离候选继续保留。

## 86fcfbc4之后：保留失败记录的流代次校验纠正

上一轮AUTH候选固件仍为671ba437，未新编译、烧录、复位或改变正在执行的协议。
复核了当前capture均已终止后，只读分析现有两轮日志，发现分析器把父连接生命周期
内的R1历史都要求为最终stream generation。源码`receive_failures()`及冷报告明确保存
每条原parent/generation/assembler epoch/ordinal；STOP/第二START没有重标旧记录。
因此G301/T305首轮的generation1失败在最终scope generation2下被旧校验拒绝，不能
据此称为缺少硬件历史、观测零失败，或把它们当成第二流失败。固件保存逻辑无需改动。

新增显式**分析归属版本2**，与固件HOST_HISTORY version1/R1_SCOPE version2区分：

- 既有`r1_failure_observation`、Host阶段及历史API默认仍用owner_revision1，旧CLI及
  原control/PHY质量判据不变。新只读`host_failure_evidence.py`同时保留完整旧结果与
  owner_revision2结果，不能用新完整性覆盖旧FAIL或称为质量通过。
- v2必须提供预期完成的周期数，并复用`cycle_time_observation`核查所有CYCLE_TIME2、
  SOURCE/RX/REJECT/LATE及APP分布。当前正式入口只接真实timed-restart1/两流、
  receive-budget1/history1配置。父/会话一致、窗口不重叠、最新流匹配，缺任一回执
  即保持不可验证；不以数值小于当前代次就认定历史合法。
- 每个失败必须属于某个确切冻结流，从请求接受观察到完成STOP之间包含其observed及
  Host capture；epoch不能同时属于两个流，当前epoch不能重标为旧流。历史header再与
  该失败的generation/epoch/ordinal及同post精确绑定。取消/失败而没有完整窗口的轮次
  不在此入口覆盖范围，继续保留未完成状态，不猜测归属或恢复成功。
- timer只与失败自身的generation/due匹配，不能拿最终流timer解释旧失败。局部source
  context也使用该流CYCLE_SOURCE，而非最后一流SOURCE_RUN；它仍是同板TX上下文，
  不是该RX帧源时钟，也不从交付失败分母剔除任何帧。
- 新预算分区只在上述校验通过后构造。逐段分为target之前、target至本地cutoff及
  cutoff之后；缺前缀/截短尾部为UNKNOWN，不能给未知区间贴callee标签。分区和恰等于
  边界的算术不改变准入、晚帧保留、LOST或播放策略，不生成物理误差/WCET证明。

3个既有默认API×6个场景共18个输出与86fcfbc4逐字段/JSON一致，原main的AST相同。
239项工具测试通过，包括9个新增保留代次、缺回执/错父/重叠/跨STOP/错epoch/错历史/
timer代次/本地源context/未知区间/单boot只读CLI反例；两项恢复“只认最终流”的独立
负例均按预期exit1。此前238项是尚未加预算分区用例的中间轮，日志原样保留。
本轮不跑未受修改影响的C模型/SDK，不把上轮342/343模型通过归为本轮新硬件证据。

### 原五条完整Host迟派发的准确范围

原始输入仍为`control-auth-budget-g301/g305-20261107-r1/independent-r1/`选定boot；
源码671ba437、固件哈希/源窗口/正常资源账见auth-execution-budget.md。下表的时间均为
同板TCXO墙钟，target是offset-only投影的本地执行目标，cutoff=target+2000µs；二者
不冒充精确物理r1或标准统一容差。gen指失败流代次，不是最终scope标签。

| 组/接收板 | gen/post/group | Host入口−target µs | Host→判定 µs | 判定−cutoff µs | 精确timer可用 |
|---|---|---:|---:|---:|---|
| G301/T305：G301 | 1/894/261 | -2117 | 4157 | 40 | 否 |
| G301/T305：G301 | 1/1011/301 | -2100 | 4118 | 18 | 否 |
| G301/T305：T305 | 1/901/150 | 1504 | 720 | 224 | 是 |
| G301/T305：T305 | 1/1198/250 | 1518 | 742 | 260 | 是 |
| G305/T301：G305 | 2/1155/350 | -93 | 2295 | 202 | 是，已在Host中触发 |

五条history均完整，入口未知前缀分别9/19/31/23/14µs，未借用其他post或最近timer。
G301两条在channel-periodic-poll区间跨target，之后public-core区间1366/1337µs、
control-rest105/100µs，再before-source-held-due209/227µs才判定，最后40/18µs超本地
cutoff。前面的parent-auth区间1052/943µs发生在target前，不能因其较长便忽略整个
同post后续工作，也不能据marker把它全部叫安全纯CPU或关中断。

T305两条入Host时仅余496/482µs，入口未知31/23µs及entry-held-due689/719µs后判定。
同due timer迟到613/1273µs、fire至Host891/245µs；前者fire→enqueue772µs，后者133µs，
enqueue→Host119/112µs。enqueue_end均未返回，不能再加一个虚构的返回后等待，timer/
relay/IRQ各段也不能与Host处理重复计时。G301的最新timer不属于这两条due，保持UNKNOWN。
G305的SSAP marker区间1946µs，其中1901µs位于target之后；LLCP56µs和control-after-llcp
245µs后判定。已有Host在目标前执行，不能把该timer的fire→Host写成负延迟。

这些都是含IRQ/抢占/observer及调用者尾部的区间，**不是单个callee CPU、唯一根因或
未来响应上界**。完整帧迟判定5仍为失败；109次正式回调超本地目标、原生错23、队前
差额21、补零20独立保留，不能用这五条解释全部差额。零失败端只是该失败路径未触发。

AUTH联合复核亦修正说明：前一index中的空join在G301/T305实际是旧归属校验拒绝后
未执行，不是通过前置校验的零匹配。新版本用合法五条现场与每端last/max-interior
记录逐一比较，共10对、匹配0；仍不能排除其他未选中AUTH调用或抢占。旧文件/结论
收据保持原样，新分析与纠正另存，未改写旧日志或质量结果。

### 下一实施边界及复现

先依据不同拓扑处理：同post批工作跨target、入Host前剩余预算不足、SSAP区间跨target
分别需要响应预算和取消/STOP安全门禁。不能仅再次添检查点、移动r1或增大容差；如果
拆分公共poll或控制批量，必须保留配置/START完成、回调异步STOP、资源/credit顺序，
再做模型和真实重复交替验证。正常0x25/26及业务planner仍需同一可靠预算和新旧在途
时间轴，没有借此开放AUTO或把有限max升为支持能力。

```sh
python3 tools/ws63_audio/host_failure_evidence.py \
  artifacts/ws63-audio/control-auth-budget-g301-20261107-r1/independent-r1/23121301.selected.uart.bin \
  --build artifacts/ws63-audio/build-auth-budget-node1-20261107-r3 --parent 1
PYTHONPATH=tools/ws63_audio python3 -m unittest test_retained_failure_evidence test_r1_failure_evidence test_host_history_evidence
```

依赖Python3及既有本地解析模块；仅读一个选定boot和构建manifest，无设备、烧录、复位
或文件修改。原始/中间/最终重放在retained-failure-review-20261107-r1/r2，旧输出等价
及负例在retained-failure-regression-20261107-r1；完整哈希及复现脚本冻结于
retained-failure-evidence-20261107-r1。新工具提交号见其commit-receipt，源固件仍671ba437。
没有新增硬件测量、LA/跨端校准、普通SLE/安全负例/故障恢复/长测验收，完整goal ACTIVE。

## 当前缺口与实施顺序

1. 时间语义和原因分账已有v1/v2/v3实现。协议r1、投影区间、本地target和target+2ms
   保持分开；reference_us仍只存映射后的源生成时刻。2ms不是已查明的标准统一容差，
   offset-only投影没有已验证物理误差界。既有完整迟帧的剩余播放预算策略也不抹去超差。
2. 502efc92的T305在native错误0、正式6000帧时仍有53次Host迟派发。精确样本2213/
   2630从Host入口至首次失败3980/3481us；source_kind2来自前一个已返回的post，不能
   归因本次PCM生成。旧快照只保留最后一个stage，无法定位前段。见native-rx-events.md
   及rx-status-host-frontier-20261107-r1.json；这是本阶段要补的证据缺口。
3. 下一步用同一次post的阶段区间，结合原timer/relay/kernel上下文分离实际工作和等待。
   再优化有证据的重复工作/不可抢占段，保留原2ms、缓存和无线参数。不先扩大队列、升
   优先级、移动r1或将有限最大值当WCET。已完成的TX/control flush仍默认OFF作对照。
4. 播放轴和business planner继续使用同一预算，尚不能将声明H/E或样本最大值升级为
   SERVICE证明。Host/clock可靠界、正常参数更新/在途轴切换、自动初选及运行中切换
   继续未完成。标准/本机能力/工程策略/实测样本/未知上界分别记录，不改原验收门槛。

## 本阶段实现（默认关闭）

`build_audio.py --pcm-host-history`要求原Host-stage、source-jobs、R1和post-phase所有者；
两端typed `pcm_host_history_version=1`必须一致。普通构建和OFF候选不启用。

- `ws63_native_work_stage`沿用原marker的同一次TCXO样本，追加当前post的前32个
  stage/time/mark。每次Host入口只重置标量，不逐post清空数组；seen继续累计，截短和
  marker错误显式报告。没有新增读钟、PCM队列/载荷复制、通知或调度行为。
- 原前4个R1 failure槽各保存一份有界历史，与parent/stream generation/assembler epoch/
  ordinal及精确post绑定；不引用会被下一post覆盖的全局数组。非当前callback则发布空
  历史，不借用旧post。主机测试验证ISR/外任务拒绝、跨post清空、不可变副本及容量边界。
- 冻结时复制至已拥有的槽，仍在原IRQ排除区间。只有已用前缀可见；snapshot手工初始化
  旧字段，避免在共享Host栈构造新增528B临时副本。复制会增加有界执行及IRQ关闭时间，
  不能因没有新增读钟就声称零成本；真实开销尚待硬件观察。
- 原quiet报告新增HOST_HISTORY/R1_STAGE_HISTORY/R1_STAGE_POINT，最多4×33行。
  不逐帧打印、不执行ISR应用回调，不改变r1/2ms/LOST、v3迟帧、播放轴、无线、credit、
  载荷或资源回收。停止/归档沿用原failure owner，不创建额外长期资源。

`wake_budget_evidence.py`复用原R1身份、计数和paired profile，检查唯一记录、顺序、时钟、
容量、末marker与原快照一致。只分解失败观察时刻之前的连续区间；捕获之后的marker不
倒算至失败。截短、非运行快照、marker错和未知前后缀保持UNKNOWN。无失败只算未触发。

这些是**调用点之间的墙钟区间**，包含IRQ、抢占、观测成本和调用者尾部；不是纯CPU、
某callee独占时间或根因证明。不把上一post source、当前marker和timer区间重复相加。
Actual ELF审计只验证所选FUNC和调用边；完整CFG、ROM及上下文开销仍不在证明范围。

## 软件验证

- 最终host-history-model-20261107-r3默认278/278、pool-r2为279/279，ASan+UBSan。
  保留r1测试入口编译失败和工具r1错误mutation的日志；修正测试fixture，不放宽生产校验。
- host-history-tools-20261107-r3.log：189项通过，包括缺行/重复/错owner/clock/跨post/
  容量截短/错误marker/失败之后marker/空trace及typed pair反例。旧结果和整体验收不改。
- 最终SDK：build-host-history-{off,on}-node{1,2}-20261107-r2，四份串行完成；
  两次模型和四SDK的280份C/H/CMake逐字节一致。OFF两端bin/sign/package与502efc92
  已部署基线相同；ON实际ELF通过marker→history、snapshot→copy及helper无额外clock
  调用审计。中间r1四构建保留，未部署；r2增加防御性copy容量夹限。
- ON node1 signed SHA256：1a6d4b5dc9b83e479a6e0c87ed935635986a8a9d714f8a505a5f24a804157caf。
  ON node2：7888d98629a5e42cc1cf7086f9a57538e294ec624ae34e6bbc9c2481619b68a6。
- SRAM输入ON159879B/RW159851B，OFF157239B/RW157211B；差2640B＝当前528B+
  四个failure副本2112B。没有增加PCM池。代码/RO及最终栈见proof；不含padding、厂商
  完整内存、动态资源、共享Host栈/IRQ/context和Controller EM，不能当全机预算。
- ON selected OPEN2752B；stage32B、mark/copy各16B、snapshot32B、receive_failures80B、
  quiet report128B。OFF OPEN2736B、snapshot160B、report112B。各入口预约量不机械
  相加为峰值；未穷尽间接调用、厂商分发、ROM或IRQ路径。8KiB/≤7KiB仍只作工程门槛。

复现（均不操作设备）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_host_history_evidence test_host_stage_evidence test_late_complete_evidence
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/host-history-evidence-20261107-r1/index.json
```

完整SDK argv/cwd在各driver-command.json，换新输出名串行执行。原始模型/ELF/map/固件/
工具/前序失败及哈希索引在host-history-evidence-20261107-r1；receipt记录源码commit。
本软件里程碑提交时未新烧录/复位。下一步先G301/T305，再交换；每板60秒源/100秒观察，
分别核对正式有效PCM、协议偏差/原因、数字消费/补零、TX安全退休/credit/资源。观察窗口
不作持续源时长。既有OFF只作历史上下文，不据单次前后变化宣称性能因果。
无新LA/E2E误差界或安全/恢复/SLE/长测验收，goal保持ACTIVE。

## 6f7ac2d6 两角色硬件观察

软件提交后先G301/T305、再G305/T301，两对应用烧录/nRESET共4次均exit0，镜像及package
哈希匹配以上ON r2清单；未独立回读Flash。每端源配置60s，完整观察100.014403/100.070645s。
未改无线/PCM/r1/2ms/60ms策略或操作GPIO/音频外设，TX flush保持OFF。

| 轮次/接收端 | 实际源首末跨度us | 正式有效RX | 实际消费 | 补零 | native错误 | Host迟派发 | late push | Host峰/8192B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G301轮/301 | 59988860 | 5918 | 5913 | 82 | 81 | 0 | 0 | 3448 |
| G301轮/305 | 60028892 | 5913 | 5909 | 87 | 87 | 1 | 0 | 3448 |
| G305轮/305 | 59990055 | 5943 | 5938 | 57 | 58 | 0 | 0 | 3448 |
| G305轮/301 | 60030389 | 5909 | 5905 | 91 | 92 | 0 | 0 | 3448 |

源跨度是该本板真实生成完成首末之差，不是观察窗口，亦不独立证明其间完全连续。
正式23683＝实际consume返回23665＋STOP后取消18，消费后过期0；内容bad、duplicate、
reorder、队列overflow和ISR应用回调计数0。零填充317不计收到/成功消费。APP回调相对条件
target超2ms总245，分别51/37/107/50；它与周期决策Host迟到1的边界不同，不能互相替代。

公开TX24008＝native提交/装载/安全退休/Host取回24008，全部UNCONFIRMED，没有将其
改称空口ACK成功。本轮无公开接受但未下交结果；不撤销旧CLOCK STALE等独立失败。
正常STOP/RELEASE及TERM/ACK后，所列公开/原生TX/RX、在途/DONE、关联、TXPD/buffer
和队列归零、credit2，阶段栈overflow0且峰3448；仅本轮正常路径，非异常/全栈上界。
原两轮control及runtime-budget仍FAIL/exit1，观察器/账完整不能抵消原失败。

### 唯一触发的同post期限现场

T305，parent1/stream1/epoch1/ordinal0、group/seq746，Host post2668。协议本地target
13826783us，cutoff13828783us，首次失败观察13828791us：相对target晚2008us。
恰好同due的timer fire为13828196，enqueue13828380，Host入口13828476。
四段1413＋184＋96＋315＝2008us，未把enqueue_end0伪装成已返回的排队时长。

阶段历史完整且无截短/marker错。Host入口至首marker23us保留未知，stage1(entry held-due)
至失败292us，合计315us；后者包括IRQ/抢占/观测，不是callee纯CPU。原生未到/Host派发
在同一计数中仍独立。该帧通过v3剩余预算正式交付并实际consume返回，协议超差仍保留：
完成区间13822736～13822779、最终派发13828862、正式callback13829413、播放计划
13881849、sink入口13882799、校验后13883010us。计划→入口迟950us，不宣称精确播放；
这些接收端时间不能与对端未校准TCXO直接相减成E2E。

精确kernel join在target→fire的1413us中，pre-switch stamp所选Host tid15区间979us、
bt tid6区间434us；并非纯任务CPU、IRQ关闭长度或timer根因证明。Host→failure的315us
均选中Host，但仍包含IRQ/context/observer。failure→snapshot961us在首次失败之后，不能
加到之前的2008us原因分解，也不能当新增history复制成本。copy完整硬件开销界仍未知。

其它三端无R1失败，只是未触发。原502efc92的T305两条3.5～4ms同post前段本轮没有重现；
新记录不能反推出它们已解决。source job超声明3ms仍1751/204/3780/201次，有限最大
6304/5517/6101/6687us；job包括绝对due等待、其它Host工作和抢占，不是PCM计算时长。
Host迟到减少与native/APP指标变化均未作交替因果性能结论，不提升默认策略或证明planner
输入H/E有效。本轮不据低失败次数改优先级、r1、2ms、缓存或调度。

### RX新证据与未完成项

318个错误签名完整分为8001:131、8008:175、a000:11、a006:1，spill/saturated/missing-DONE0。
其中T305也有8008/a000；因此前两轮“非bit0只在配置305→301”限当时观察，不能推广为
固定物理链路/板卡故障。签名不是CRC/MIC/flush语义，a006的硬件含义仍UNKNOWN。
RX错误描述符318、补零317、正式回调与STOP尾部的单位/窗口不同，不机械一对一归因。
没有因此证明实际坏帧发送者，亦不将错误增加归因history或外部干扰。

原始两目录control-host-history-g301-20261107-r1、control-host-history-g305-20261107-r1，
同名phy/runtime-budget/kernel-context及selected-timing保留原raw、严格boot选择、旧判据。
独立host-history-hardware-summary-20261107-r1.json和frontier列全量账、唯一失败及同序号
消费见证；hardware-evidence的proof/index/verification/commit-receipt冻结源码、固件、命令
和哈希。这里没有新外部LA测量/物理误差界，不能判100ms/30ms端到端指标通过。

继续顺序：复用同post记录定位旧长区间的复现条件，结合timer实际服务/IRQ返回边界，
查有证据的等待与重复排队；原生RX错误独立排障。随后软件启停/异常回收/自动恢复、
正常协商更新与旧/新轴在途过渡，并回到业务初选。未取得可靠Host/clock界前继续保留
UNKNOWN和具体拒绝，不制造SERVICE证明。M0～M5、安全/SLE/长测及最终业务目标仍ACTIVE。

2026-11-07 21314125后续：两角色正常运行新记录8个同post失败现场（总29、遗漏21仍计），
实际marker/kernel交叉定位见deadline-rearm.md硬件节。T305 public-core2511us只有Host
被选中204us、未知221us，其余可见任务区间；properties2081us中Host81us。G端另有
public-core1742us/Host1397us及periodic1559us/Host1237us，不把不同形态合成纯callee成本。
没有据此提升优先级、增宽2ms或宣称根因闭环。27保留迟帧正式且consume返回、4关联样本，
262 native错误及原FAIL独立。新deadline替换分支cancelled0未触发；normal回归不冒充其
硬件覆盖。原始日志和有界投影见deadline-rearm-frontier-20261107-r1.json及hardware-evidence。

2026-11-07 参数输出墙钟分解（源码8d9b162889c89cc0d8307d8624be9b2f47ffa58e）

两个物理角色映射、每端两个约3s有限PCM源，原60ms缓存/2ms本地门槛不变。
活动期packet编码+打印16调用11916～17172us，scope打印8调用15656～16384us，
完整预检16调用472～1487us。包含IRQ、抢占、等待及观察成本，不是纯CPU/WCET，
也未作计时开关交替对照。当前packet仍头+52次hex+换行共54次osal_printk。
实际ELF/本机源链osal_printk→ConsoleVprintf→OsVprintf→UartPuts，后者可走HSO或
uapi_uart_write；UART实现忽略timeout、锁后轮询FIFO至写完，配置锁可无限等待。
未单独采运行期HSO分支，不据此声称全部17ms关中断或全部迟到由打印造成。
OsVprintf有256B局部缓冲及堆扩展；265～274B退休计时行可能临时分配，记录器自身
固定内存无堆。暂不改全局UART/OSAL，优先把活动流输出移到既有安全退休入口。

epoch纠正：timing.epoch是native ISO，R1.epoch是RX。初版分析直接相等，漏掉第二
stream；r2经已验证CYCLE_NATIVE和CYCLE_TIME连接各自身份。T301 stream1 packet
17172us包含于同post675 llcp18287us；T305 stream2 packet17096us包含于post1561
llcp18188us，native1/RX2。只说明时间相交，不是独占根因；无匹配不排除原因。
三项新增回归覆盖不同epoch、旧stream档案、错误所有者/窗/生命周期及无相交。
14项parameter工具测试通过，旧91工具/369和370模型/四SDK保持原证据，不混称新测。

两轮合计2382生成、2289正式内容回调、2092满足本地交付门槛、2226有效sink，内容/
重复错误0但总体仍FAIL。正式后36 STOP取消、27播放过期；197超本地2ms、105补零。
2324原生入队=12Host STOP+19Host准入晚+4装配STOP+2289正式；17完整帧Host迟派发
保留仍超差。2369nativeTX全安全退休UNCONFIRMED，另13公开TX过期；TX→RX队差45
UNKNOWN和47错误描述符另账。不能将生成→消费差156全部归为空口丢失。四端正常
TERM/资源0/credit2，实测栈峰3508/3492/3828/3448B（8192，overflow0），非全路径界。
本地完整前沿→consume57.535～69.801ms，迟到最大9914us，不是跨端E2E。
源首末差2.990246～3.029329s，60s只是观察窗；未做LA/时钟物理界/I2S/安全负面/
异常恢复/SLE套件/长测。原control失败与独立质量失败均保留。

证据artifacts/ws63-audio/parameter-timing-hardware-evidence-20261107-r2/index.json
263/263；旧r1 255/255及其漏关联结果保留，r2没有重跑硬件或改raw/质量计数。
console-path-evidence.json冻结四份源及11条实际ELF边；summary列逐方向、时长、
签名固件哈希、账本及join。软件parameter-timing-evidence-20261107-r2 3394/3394。
复现只读：python3 tools/ws63_audio/verify_evidence.py index <上述index.json>；
原烧录/复位命令与驱动在冻结目录，不为复核重复操作设备。

接续顺序：固定容量复制真实报文字节及终态，不保存借用指针；退休输出，溢出只使
观察无效不阻塞媒体/改变协议结果。先同配置重复交替角色交换验证，再60对照→40/
30/20ms缓存梯度，统一初始/重获同步/绝对播放轴/planner/协议预算，不只改一个常数。
10ms缓存、5ms周期仍候选。20ms接收缓存不等于20ms E2E，旧60/100不覆盖已批准的
低时延目标。保留本地2ms、截止丢弃、完整预检和UNKNOWN，不增加PCM队列或移动r1。

## 活动参数输出迁移的两角色重复对照（2026-11-07）

固件源码84b538ae，分析修正c1afb822，方案审计db07dfb0。四份SDK输入各300个C/H/
CMake与Git84b538ae归档逐文件一致；构建时基点776c37b0的dirty清单与哈希仍保留，
不靠后来干净HEAD替代来源。签名哈希、命令及源码见软件索引和iob-parameter-update。
两物理映射各live/retired/live/retired，共8次60s观察；每端每轮两个有限源，源首末差
2.988499～3.039374s。不是连续480s或连续PCM长测。保持48k LE24 mono1440B/10ms、
PSK4M/MCS10、B60ms、A8ms/R6ms、原2ms本地门槛、2s控制期限和所有池/credit。
wire group80/event27、方向max_time14/13，除标准tag外本轮几何一致；未安装0x25/26。

7轮完整原始观察通过，原控制质量判据8轮均FAIL。G305退休r2因XO温补文本插入旧
CONTROL_JOURNAL seq24，40条源记录/dropped0却只能严格解析39条，仍列INCOMPLETE；
未删行拼接、修复raw或改判。两个自动暂停都在完整capture结束，未在活动源中复位：
首次为OPEN已绑定stream1的观察器错误（已依据源码修正），第二次为真实证据出口交错。
复用已完成轮次，另验安全/媒体/控制资源静止后才接续未执行映射。所有旧状态和失败
输出保留，不能把事后复核或资源静止当原失败观察通过。

| 独立证据组 | 轮次 | 生成 | 正式内容回调 | 满足本地交付门槛 | 有效sink消费 | STOP后取消 | 正式后播放过期 | 补零 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| live完整 | 4 | 4765 | 4632 | 4244 | 4504 | 73 | 55 | 157 |
| retired完整 | 3 | 3612 | 3546 | 3361 | 3491 | 55 | 0 | 42 |
| retired不完整，仅描述性计数 | 1 | 1205 | 1178 | 1060 | 1160 | 18 | 0 | 19 |

完整两组正式回调率97.2088%/98.1728%，本地门槛率89.0661%/93.0509%；均未达99.9%。
样本数/角色权重不同，有STOP边界和非同一连续无线环境，不以这些比率宣称统计因果
或稳态保证。无内容/重复错误只是这些有限回调的结果，不能补齐缺失回调/播放/长测。
retired完整正式有效字节5,106,240、sink有效字节5,027,040；live为6,670,080/6,485,760。
失败轮1,696,320/1,670,400另列，不隐去也不并作完整验收。

活动期独立函数计时（min～max，均含IRQ/抢占/等待/观测）：

- live：packet32次11920～17118us；scope16次15270～16384us；完整validate32次473～1569us。
- retired完整：packet encode/copy24次66～1006us；scope copy12次19～25us；完整validate
  24次462～1569us。INCOMPLETE轮独立计时8/4/8次仍齐，分别68～149、20～27、474～623us，
  不能据计时齐备将其整轮观察改为通过。
- G本地request→take8个/策略：live76338～87093us，retired24843～32427us，均在同源
  实际运行窗内。不是空口RTT或E2E，不相减两板时钟。没有改变完整预检或原2s期限。

这证明指定活动输出迁移后被测长等待缩短；不是全机所有输出消失、纯CPU成本、
Host H/WCET或时钟E的上界。XO首4s/后2s查询及实际任务/IRQ/输出成本仍需另测，
不能删除温补寄存器更新来改善PCM。退休文本每条有界完整渲染/Console串行化应先
补测，保留温补和错误输出；不是通过扩大PCM队列/缓存或移动r1来掩盖失败。

分账（完整组/失败轮分别可在summary中逐端对账）：live原生TX4737全退休UNCONFIRMED，
另28公开过期；retired完整3605退休、5公开过期、2公开失败（尚无逐包原因），失败轮
1203退休、2公开过期。全描述性9582生成=9545原生安全退休+35公开过期+2公开失败。
credit各恢复2、native/队列/在途/完成、TXPD/缓冲/安全等终态0，不等于空口成功。

9461原生RX入队=48Host STOP+1Host invalid+41Host准入晚+15装配STOP+9356正式；其中
1 invalid在最后retired G301端，具体原因UNKNOWN，不命名为内容/CRC/MIC/时钟错误。
89完整帧Host迟派发经v3保留，超差仍计；APP共691超本地2ms，补零218不计成功。
TX→RX队差84 UNKNOWN与86错误描述符另账，不一一对应。临时聚合脚本先漏公开failed，
后漏Host invalid而断言停止；已依据原全分项账修正，失败脚本和输出保留，未改原计数
或判据。这些是离线聚合错误，不能当固件新错误或通过删断言掩盖资源不平。

完整live本地完整前沿→consume58.054～69.940ms，retired完整58.147～64.274ms，后者
consume计划迟到最大3787us，非全部按时消费；失败轮58.337～64.429ms另列。缓存超
60ms的返回4418/3396/1141次与绝对播放过期55/0/0是不同量，不能互换。没有新LA/
校准或物理E2E界，不能判30ms/20ms/原100ms跨端指标。正常阶段栈峰live3448～3492，
retired3432～4004B（8192，overflow0）；非异常/安全负面/ROM/IRQ全路径界。

证据artifacts/ws63-audio/retired-trace-hardware-evidence-20261107-r2/index.json 633/633，
软件retired-trace-software-evidence-20261107-r1/index.json 3074/3074；均为文件完整性，
不等同验收。r1部分freeze及失败说明保留，r2含8轮原UART/镜像来源/烧录及复位metadata/
严格boot选择/独立复核、旧脚本失败和XO源码快照。工具在tools/ws63_audio及冻结副本，
复现离线命令：python3 tools/ws63_audio/verify_evidence.py index <上述index.json>；
参数原始事务用parameter_evidence.py G_SELECTED T_SELECTED --runtime-exercise
--parameter-timing，retired另加--retired-trace。镜像构建/烧录命令在每轮driver-command/
state及config的parameter_timing、retired_trace变体，不为验证完整性重复操作硬件。

当前设备G301/node1、T305/node2，最后retired候选正常结束，无构建/实验子进程。
下一先处理退休证据文本交错和实际其它活动输出，再按receive-cache-gradient.md统一
参数及边界测试，做60对照→40/30/20ms梯度；10ms缓存/5ms周期仍候选。之后继续真实
协议更新/业务初选、异常回收/自动恢复、安全/SLE及长测。所有未验项目继续ACTIVE，
不以日志优化或正式PCM部分传通标记整个goal完成。

2026-11-07 8900cfb2退休整行出口两映射有限源验证已结束，详情receive-cache-gradient.md。
两轮控制/参数/计时/资源证据完整，原质量仍FAIL。首轮G305有一条XO更新真实插在
cold块的完整行间，全部8条XO行都未拆值；不是只在无竞争条件下观察。旧r2坏行保持
失败，未改原始日志。2413生成/2381正式/2344sink、160本地交付超差/16补零/37STOP取消，
0正式后过期；9完整Host迟派发保留仍超差。2410TX安全退休UNCONFIRMED+3公开过期，
原生队差13UNKNOWN与13错误描述符不机械对应。源实际2.990442～3.039238s，不是60s长测。
当前packet复制67～1099us、scope14～28us、完整预检507～1008us均为墙钟非上界；
新退休日志非DMA、非全局原子保证。本地57.408～64.419ms非E2E；水位3432～3444/8192
非所有路径界。硬件254/254、软件3145/3145，源码301项与Git8900一致。下一直接做缓存
一致性/边界模型及60→40入口，随后30/20；XO实际活动时刻另查，不替代主线业务目标。
