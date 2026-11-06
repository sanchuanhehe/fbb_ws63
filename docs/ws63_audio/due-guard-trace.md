# 到期接收守卫分段时间 v1

2026-11-06，接续72d5e082的重获同步守卫修正；goal ACTIVE。
现有时间合同、2ms、本轮1440B/10ms mono隔离候选及60ms/100ms对照不变。
批准stereo5ms/1440B/4MHz/AUTO/≤30ms及M0～M5继续未完成。

## 为何继续收窄，而非增加缓存/容差

0586faf5身份缓存候选两映射正式RX共23885，完整帧Host迟派发22，原生错误描述符93；
这三类不同单位，不用总丢包掩盖Host失期。133687e4保存8个首4失败快照，G305其中三次
在before-source-held-due边界后的1428～1495us才观察到失败。粗边界不能区分查询、
原生控制、安全、同步或周期回调，也包括IRQ抢占；不能断言哪一函数慢或与同一TX关联。

独立审查`audio_iob_periodic_identify()`没有发现逐帧完整配置编码；它只做范围检查和
计数换算。因此本轮没有为它新增缓存。不要为了优化假定的重复工作改变已接受参数验证。

## 可选观测及所有权

默认OFF `--pcm-due-guard-trace`，要求已有R1/source/Host stages/held-RX配置。
同一个service channel的Host忙锁内保留一个当前小记录和既有4个失败槽的冻结副本，
不保存载荷/Controller指针，不增队列，不在ISR调用应用。全部组件同定义重编译。

| 相位 | 源码边界 | 解释 |
|---|---|---|
| p1 | due_owned完成早期准入/next_delivery，实际now≥due | 复用原本读取的TCXO；此前查询开销仍在粗Host stage→p1中 |
| p2 | ws63_native_channel_poll_control返回 | p1→p2包含原生生命周期工作、抢占和观测开销 |
| p3 | ws63_native_iob_terminal返回 | 终止状态检查；不是空口状态 |
| p4 | ws63_native_iob_secure返回 | 保留原实时安全检查；失败仍原返回，不用观测授予安全通过 |
| p5 | radio_poll及最终parent检查之后、periodic之前 | 同步/生命周期门控；失败可只有短前缀 |
| p6 | audio_periodic_poll_timed返回 | 包含私有桥接/回调；在receive_failures采集之前 |

仅已到期且具备原资格的guard开始记录，其余查询不增时钟读取。p2～p6各一次TCXO。
私有begin/stamp helper只写有界元数据；begin序号按parent owner生命周期递增。
时钟0/倒退保留错误/已知前缀并停止进一步观测读钟，不能改变原协议结果；饱和不回绕。
任何退出清除active，ISR/外来任务/重入在进入private guard前拒绝，不覆盖活跃记录。
同一次receive_failures IRQ区间冻结current、timer和Host；其他路径采集默认全零UNKNOWN。
R1快照仍只有首4，所有失败总计/omitted仍来自原计数，不能将8个样本外推到所有失败。

quiet `DUE_GUARD_SCOPE`和`R1_DUE_GUARD` v1包含serial、steps、active、clock_error和6时刻，
不逐帧打印。严格成对build metadata，旧日志不添加假值/改判据。离线关联要求原R1 owner、
Host同post、stage/entry≤p1、p5≤实际失败观察≤p6≤快照；不符为UNKNOWN。相位墙钟包含
IRQ、任务抢占、日志元数据及私有回调，不能当callee纯CPU、同帧TX因果或未来上界。

## 验证及复现

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_due_guard_evidence test_host_stage_evidence
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

模型保留真实service/assembler及既有STOP、安全、代次、忙锁、截止边界断言；另覆盖六段
精确模型时间、守卫跨截止但仍LOST、快照active与返回清除、外来/ISR不覆盖、未到期不
新增读钟、0/倒退观测时钟不改变协议结果、终止/安全错误短前缀和计数饱和。
新增联合R1/held-RX恢复目标属于72d5e082，避免重复列成两次恢复功能完成。
工具覆盖缺/重行、错误版本/owner/时钟/顺序、旧观测/不完整前缀及无失败未实际覆盖。
ELF检查限于真实FUNC、begin、5个stamp命名调用及helper时钟/无动态操作，不是全CFG/WCET。

旧失败完整保留于due-guard-model-20261106-r1/r2/r3：先是嵌套main测试组织，再是新目标
补全link依赖；r3进一步暴露原恢复守卫缺口，已独立复现/修正。不能将构建失败叫硬件故障。
原始输出/固件/精确命令/哈希/独立分析放artifacts，正式源码/工具/本文入Git。
观测本身有额外开销；后续两板结果单独报告，不凭短测最大值声明预算上界。

## 烧录前软件里程碑

259/259（普通池）及260/260（1440池）ASan+UBSan通过，工具227项通过。
四个最终SDK和两份模型的268个C/H及host/device CMake一致；四份构建manifest哈希
均验证通过。八轮旧PHY分析回放完全不变，未重写历史接收/资源/内容判据。
精确证明：`artifacts/ws63-audio/due-guard-software-proof-20261106-r1.json`。

最终ON固件signed SHA256：

- node1 `build-due-guard-node1-20261106-r3`：
  `068981c95791ced239e9b73d7fae5d9ad460a59290581b29bf8c47f6a568a5c0`。
- node2 `build-due-guard-node2-20261106-r1`：
  `322ca38bb468a277c4c5ebc171a85eff7a0f417bd4fc0a005047bb0a04b17dc8`。

OFF节点均为`build-due-guard-off-nodeN-20261106-r1`，元数据0、遥测字串和两个helper
均不在镜像内。它们包含72d5e082 initialized修复，因此**没有声称与0586faf5逐字节等价**。
初始node1-r1因调用形态审计失败未烧录；r2完成初步调用形态审计但尚缺一个审计反例，
同样未烧录。最终r3加入对不可达残留跳转的拒绝；编译器将四次含返回值调用共用短跳板，
第五处进入已证明直线跳板的后半段。只接受该已证明suffix，不接受任意内部标签、写sp/ra、
存储、额外调用或不可达的尾跳。原失败及审计反例均保留，不通过减少检查项让镜像过关。

实际ELF/map：组件SRAM输入153149B，RW153121B，较前版增加336B；code/RO分别
203433/203561B，不计入RAM。不是整机内存预算，仍不含厂商、对齐、动态资源、栈与EM。
due_owned入口64B、begin32B、stamp16B、receive_failures48B；所选OPEN路径2736B不变。
顺序helper不同时叠加，含调用路径的独立审计在两个`stack-due-guard-node*`目录。
ROM、间接调用、异常/IRQ上下文及实际执行峰值继续未知，不将入口帧当完整上界。

源码、模型、最终/失败构建、分析工具与重现命令冻结于
`artifacts/ws63-audio/due-guard-evidence-20261106-r1/index.json`及commit receipt。
此软件提交尚未部署；下一阶段两角色应独立记录实际源时长、正式交付/LOST/补零、
分段时间、资源及栈水位。不得把模型精确时间当成设备WCET或已验证物理校准。

## 8781cb88 两板结果：可分段归因，预算尚未闭环

两有效轮分别为`control-due-guard-g305-20261106-r2`及
`control-due-guard-g301-20261106-r1`。100.183113/100.189402s是观察窗口；下表为实际
首/末PCM生成时刻之差，不能写成持续100s。两次有效轮的4份flash回执均reset/flash0、
signed哈希与上述同版候选相符；之后实际BOOT node也独立符合campaign。默认2ms、
60ms/100ms、1440B/10ms mono及加密均保留，没有任何PHY、窗口或播放策略调参。

| 本端角色 | 实际源跨度s | 正式RX | 数字消费 | 原生错误描述符 | 完整帧Host迟派发 | 补零 | 正式回调≥target+2ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| G305 | 59.990182 | 5954 | 5949 | 45 | 1 | 46 | 52 |
| T301 | 60.029643 | 5936 | 5932 | 64 | 0 | 64 | 41 |
| G301 | 59.990153 | 5942 | 5937 | 48 | 9 | 57 | 75 |
| T305 | 60.018667 | 5970 | 5966 | 26 | 4 | 30 | 80 |

共23802次正式有效回调、34274880B PCM；23784次数字消费、34248960B。
差18为公开RX的STOP后取消5/4/5/4，expire_before/after及used均0。原生错误183、
完整Host迟派发14、补零197、正式回调超本地target+2ms为248，单位及软件边界不同，
不能互作同一类空口丢失。全帧内容校验bad/duplicate、乱序、RX队列溢出、ISR应用回调
均0。原有layered clean/accounting在G305/G301/T305仍为false；独立资源分区对账
没有改写这些质量判据或删去失败。正确分区见`due-guard-accounting-20261106-r2.json`。

整会话正式RX/对端实际native提交为99.167222%、98.933333%、98.983841%、99.500000%，
含START/STOP尾部；不是稳态或已校准按期限交付率，更没有达到原M5≥99.9%验收。
原生TX共24007次接受/编程/退休/Host收取，全部保留UNCONFIRMED；不能当空口成功。
真实TERM/ACK及正常关闭后所有native、TX/RX、TXPD、buffer、公开池占用归0、credit2。
这是本次正常停止，不是1000启停、远端复位/失步硬件恢复或普通SLE回归。

22355次eligible guard观测，clock_errors/saturated0。14次完整帧迟派发保留9个首4样本，
遗漏5个仍计入原R1总数；不能用样本替代全部失败。9个均满足同Host post、同活跃guard
及观测时间包围：3个在security区间跨截止、3个radio/parent、1个native control、
1个periodic/callbacks、1个p1时已经过期。这是**墙钟区间定位**，不是函数纯CPU根因。

- G305 group3346：Host在target前600us进入；stage11→p1为77us，p1已target+1914us，
  只剩86us。control69、terminal14、security29、radio21us，观察在target+2048us。
  不把“在security区间跨截止”说成安全校验根因，前序任务等待已经消耗大部分余量。
- G301 group446：p1在target+10us，native control1749、terminal11、security36、
  radio/parent468us，观察在target+2284us。此例证明不能把所有失败都归为进入前等待；
  原生控制区间及其IRQ/抢占需继续细查，不能据此将1749us命名为控制代码CPU成本。
- G301 group1946：p1已target+2090us，不能靠缩短后续几个检查复活已错失的期限。
- G301 group1346：p5仍在本地cutoff前4us，periodic内部到实际判定跨截止；回调/判定
  自身也需要预算。原始LOST保留，不把已完整等同于已正式应用交付。

周期判定范围分别5～2048、171～1841、246～2289、3～2097us；正式回调404～2373、
473～2133、526～2542、370～2369us。均相对本地投影target，physical_bound_verified0；
不是精确r1物理偏差。16个所选完整重组软件包围→实际消费区间59.787～60.973ms，
CONSUMPTION verified0/unverified23784；未操作GPIO/逻辑分析仪，不能判定100ms或30ms
生成→消费E2E通过，也未量化独立观测器扰动。公开池expired0不是校准E2E证明。

源任务旧3ms预算仍有1049/1/1187/3次超出，共2240；最大4030/3060/3409/5031us。
这是计划源due→所属Host返回，含其他工作/IRQ，不等于该SDU实际RF期限失败；3ms
声明仍不能视为可靠预算。与上轮cache候选的488次不能作受控因果对照。本轮仅各一轮，
没有交替ON/OFF、环境/相位控制；不能宣称观测提升吞吐/同步或把最大值当最坏上界。
栈峰3416/3796/3416/3604B，8192B栈overflow0，仅本轮正常路径满足≤7KiB工程门槛，
不是全部安全/异常/加密/ROM/IRQ路径上界。

## 台架和派生分析错误保留

首次`control-due-guard-g305-20261106-r1`实际烧成G301/T305，但campaign声明G305/T301。
既有actual control node检查正确拒绝，4个原分析exit1完整保存。该轮未计入上述两映射。
原始BOOT/flash回执及`fixture-error.json`说明我的编排错误；正常资源账目核对后重烧。
r2与G301有效轮在启动前增加镜像/flash回执角色核对，再由原有BOOT/child规则独立验证。
没有修改失败campaign元数据或放宽分析器。总计6次应用烧录，含该不合格轮2次。

有效G305-r2的305原始UART还含reset_offset886之前byte179的FAIL；正式PCM boot为1744。
原有固定reset/boot选择规则确认选定新轮没有FAIL/异常。该前缀和两映射原始字节均保留，
不是一次合格受控故障恢复测试，不能将它当新轮故障或宣称已复现/修复其根因。

临时独立accounting重放最初错误读取上一cache摘要，其明确run名暴露错误；
`due-guard-accounting-20261106-r1.json`标为排除。修正输入后断言source_commit和两有效
run名，输出r2。原错误输出及`due-guard-analysis-corrections-20261106-r1.json`保留，
不将旧样本当新验收，也没有改写正式工具/原始数据/判据让当轮通过。

## 接回业务预算的下一边界

保持`audio_iob_service`/`audio_iob_business`、租约和`ws63_radio_planner`同一模型。
本轮未提供物理时钟、Host完成/派发/消费的可靠上界，既有接收起点预算review仍是影子
UNKNOWN/BUSY，不将短测最大5031/1749/468us塞成保证，不授予AUTO或已支持低时延能力。

下一优化先分别核查原生control内部和Host control各阶段的不可抢占/批量处理；评审
阶段间再检查held RX的安全性，尤其父/安全状态变动、回调STOP及资源静止，不能删除
守卫。对比时保留本候选及OFF，采用重复交替；若再细分观测必须有界且分账其扰动。
之后才能决定调度/容差策略并通过正常协商/生效流程接回初选及运行更新；不移动r1掩盖
失败，不提前启用stereo5ms/AUTO。失步/新会话、旧事件、停止、取消和credit回收仍依原
契约；72d5e082恢复修正目前只有RED/GREEN模型，本轮没有触发该失步路径的硬件验收。

汇总/原始证据：`due-guard-hardware-summary-20261106-r1.json`、`due-guard-totals-20261106-r1.json`、
`due-guard-frontier-20261106-r1.json`、`due-guard-selected-boots-20261106-r1.json`及每轮的
phy/runtime-budget/runtime-time/receive-budget/periodic-causes/delivery-distribution/commands。
完整冻结索引及commit receipt：`artifacts/ws63-audio/due-guard-hardware-evidence-20261106-r1/`。
仍未完成校准E2E、物理时钟界、受控恢复/1000启停、安全负面/SLE、正常更新/AUTO、
1h/24h长测及M0～M5整体。最终安装为G301/T305同版候选，已经正常停止、资源静止。
