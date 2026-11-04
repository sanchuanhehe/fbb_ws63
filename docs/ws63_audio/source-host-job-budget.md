# 源帧与实际 Host 回调的运行预算

2026-11-05，接续 f386a4ca / 4794bf3b。属于当前 ACTIVE 的 WS63 完整时隙／业务预算
工程，不是完整 AUTO、stereo5ms/30ms 或 M0～M5 完成声明。

## 参考与实际缺口

3322／3372 的完整方向包时长、跟随间隔、向上对齐、双向／多成员累计、排列和安装
路径已有独立复现；Host 250us 和内部 125us 的单位纠正及精确地址见
[radio-slot-budget.md](radio-slot-budget.md)。复用 `radio-schedule-reference-20261104-r4`
与 `radio-schedule-reference-recheck-20261105-r1.json` 的 30 输入／24 输出核验，
不重复拆库；参考 ROM airtime 函数体和参考硬件效果仍未证明。

WS63 当前 proposal／peer／native 已共享完整 PHY／slot／父窗口计算，不能再描述为
所有参数仍固定 46／23。仍须补齐的预算执行链是：

| 预算环节 | 当前状态 | 下一验收边界 |
|---|---|---|
| 每向业务、SDU/PDU、PHY、方向槽、NSE及父相位 | 固定支持子集真实执行，组合业务模型已测 | 生产所有者的一致业务／peer／安全／资源快照，候选真实初选 |
| 源准备、Host 串行占用、收集 cutoff、对向 r1 | A8/R6 与相位 solver 已执行；3ms job 仅声明 | 本阶段直接测实际所属 post，不能仅测生成循环或猜同 due |
| FT、跨组引用、两个原生 credit、多 SDU 连续供给 | 单 SDU/new1/FT1，正常退休有账 | 最坏持有、分片身份和异常静止／资源租约；不能用平均速率替代 |
| 候选接受、生效、回读、失败回退 | 固定配置正常协商／安装已有 | 业务 AUTO 与完整运行更新事务，双向参数一起生效，保留代次隔离 |

历史 4794bf3b 的 16 条源明细中，只有 3 条被同 due 的 deadline post 实际包含；
另 13 条生成早于那个未来 post。旧观测保留未知，不能调整匹配规则制造通过。
原因见 `ws63_native_work::execute`：pending 在回调执行中保持占用，此时新 IRQ
属于未来 post；当前普通／退休触发的 Host 回调仍可能已经执行源生成。

## 隔离实现与所有权

新增 `--pcm-source-jobs` / `WS63_AUDIO_PCM_SOURCE_JOBS`，要求原 source-budget、
service-timing 和 wake 诊断同时开启。两端 metadata 必须为显式、同值 bool。
关闭开关时保留原行为、旧报告格式和固定相位对照，不增加公开支持模式。

- `platform/ws63_native_work.c` 在真正执行注册 callback 前后各读一次 TCXO，保存
  实际 post 编号、入口和返回后采样点。只在注册 Host 任务、执行中、正确 parent＋
  stream 代次接受源标记；同代次不能清证据或修改预算，陈旧代次／重复 index 拒绝。
- `app/audio_pcm_endpoint.c` 在 START 设置诊断 scope；每次生成／提交尝试后直接
  标记当前执行 post，包括提交失败的尝试。诊断返回值不改变协议提交结果，错误
  单独累计；不能让观测失败变成成功或改 credit 生命周期。
- 所有尝试累计 marks/completed、超预算、拒绝、时钟错误、峰值和饱和标志；仅
  保存前四条固定容量元数据，无载荷复制、分配、通知、ISR 应用调用或逐帧打印。
- `audio_service_session_rx_events_report` 在既有 media／security 静止边界读取；
  当前回调若还持有源标记则返回 BUSY，等待下一次真实 Host post。避免把退休后
  冷 UART 输出的约秒级耗时算进源 job。重入／BUSY／失败不改调用方输出。
- `ws63_pcm_source.h` 提供同一 3000us 声明，供相位计算、scope 与 receipt 使用；
  没有从实测最大值自动扩大预算，没有调整14/13、A8/R6、1ms setup、2ms r1
  保护、60ms缓存、优先级、credit、PCM长度或内容。

测量区间为**计划源 due → 实际所属 callback 返回后的 TCXO 样本**，包含排队、
源准备、提交、回调内其他工作及抢占；不是纯 CPU 成本、RF 时长或跨板时延。
入口样本在解 IRQ 锁之前，返回样本在恢复锁后，含该包装的一部分开销；不包含后续
wake trace／rearm／厂商分发退出。新增每 post 两次 TCXO 读取和常量元数据开销
会扰动时序，尚无其硬件误差／最坏抢占上界。有限样本全部低于3ms也不构成未来界，
仍不设置 physical_bound_verified、AUDIO_PROOF_SERVICE 或 PROOF_ALL。

原生 FSM 队列可能分配内存，且实际承载源／RX／完成工作。本阶段没有证明整个
稳态数据链无堆；已纠正旧头文件“不是PCM数据路径”的过强注释，后续须独立核查。

## 独立校验和静态调用

复用 `wake_budget_evidence.py`，显式新开关才增加 `direct_source_jobs`，旧同 token／
ticket 报告和未知值不变。核对 scope、任务上下文、唯一索引、真实 post、有序时刻，
与正式源采样／schedule／拒绝明细精确关联；全部 marks/completed 必须与端点
attempts、submitted+rejected 对账。原 control/PHY FAIL 不改。

元数据完整与预算达标分开：后296条中的超预算也必须计入总数，即使前四条全满足；
`observation_pass` 可为真而 `observed_jobs_within_declared_budget` 为假。
全部统计仍不等同对端正式接收、按时消费或未来上界证明。

SDK最终 ELF 审查实际 execute→enter/callback/leave、endpoint→scope/mark、
冷报告→owner read，活动观测函数无打印／分配／enqueue／间接回调。r1曾被旧审计
拒绝：GCC 将两处旧 wake trace_clock 合并成一个以 `jal s3`／`jr s3` 返回的共享
代码块，event_inner 则内联到 event。现按真实控制流验证**两次逻辑 clock 调用**及
其直线 helper、唯一时钟调用、正确返回寄存器，再验证包围唯一 callback；不把
任意内部跳转当成证据。保留错误寄存器、跳过读取、错误回调／打印的拒绝测试。
原非 outline 固件的报告不增加新字段，两份历史 PHY 回放逐字段相同。

## 软件验证与复现

原始输出均在 `artifacts/ws63-audio/`，软件索引为
`source-jobs-evidence-20261105-r1/index.json`，含冻结源码、命令、失败及哈希。

- `host-source-jobs-20261105-r1`：204/204 ASan+UBSan；大池 `host-source-jobs-pool-20261105-r1`：205/205。
  新模型覆盖无 deadline 的普通 post、回调中 IRQ 属于未来 post、失败提交、代次／
  重复索引、读 BUSY 不改输出、超过四条继续统计、后续超预算和新父代次重启。
- `source-jobs-tools-20261105-r5.log`：135 项通过。r1/r2 是新反例误改了同名旧记录
  的 fixture 失败，保留；改为限定新段，未放宽生产校验。错误 scope／时刻／ticket／
  总账、删行、重复行、截掉后续 overrun、版本／类型／配对错误均拒绝。
- 两 SDK 和实际调用审计通过：node1 `build-source-jobs-node1-20261105-r2` 清单432/432，
  node2 `build-source-jobs-node2-20261105-r1` 425/425；各231份 C/H 与当前实现相同。
  signed SHA256 分别为 `234a1e30b48ec8c0fb0d404ca5f414f7f270e895891fece7d953a1bf12015dd4`、
  `a6e40406db7f7d81d04eb98270b3b2ef52bb823f5045c496428c4556833c1000`。
- 静态组件 SRAM 输入130359B／其中RW130331B，比旧版+536B；node1代码/RO162081B。
  所选 OPEN 驻留2720、构造2880保持。新增 entry/return clock frontier 各80B，
  不是同时相加；endpoint mark/scope/cold read 的部分SP保留未知。ROM／间接调用／
  中断保存仍未知，不写成完整栈或全机RAM上界。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_service_timing_evidence test_radio_math_audit test_phy_evidence test_control_campaign test_stack_audit test_pcm_profile test_tx_acceptance_evidence test_rx_identity_evidence test_secure_pcm_evidence
# 同 source-phase-budget.md 的构建选项增加 --pcm-source-jobs；两 SDK 串行，完整 argv 见索引。
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json > artifacts/ws63-audio/RUN.runtime-budget.json
```

上述测试／构建／离线核验不操作设备。软件小里程碑提交时两板尚未烧录新候选；
随后两种物理角色结果另记，不挪用4794bf3b。完整业务初选／更新、多SDU／资源峰值、
native RX错误、物理校准、stereo5ms/30ms、持续PCM、安全恢复／SLE／长测继续未完成。

## 499bbebf 首轮揭示：多个 timer token 可以属于一个真实 post

`control-source-jobs-g305-20261105-r1` 已结束。最初离线输出
`control-source-jobs-g305-20261105-r1.runtime-budget.json` 保留 observation FAIL：
T301 的 ticket2/index1/due3660200 同时匹配两个 token，旧代码一律视为歧义。
原 control-result、PHY、固件和原始 UART 均不修改。

直接记录：token2/3 fired3660217/3660385，enqueue3660512..3661922，均属于
post218，Host entry3660560/exit3661814 完全相同；源生成3661218 位于其中。
两次 IRQ 都在 enqueue 之前，joined 原值均0，不能依赖 joined=1 才识别共同所有者。
这是两次真实 timer 观测、一个串行 callback，不是两个可任选的源回调。

`_one_host_owner` 现在只在 **post＋Host entry＋Host exit 三者全部相同** 时合并
所有者；保留全部 token。任一 post 或区间不同仍拒绝，绝不靠相邻、同 due 单独或
新 direct 记录覆盖矛盾证据。原唯一-token字段在这种情况下保持 null；RX 每个
token 的 timer迟到／fire→Host分别列出，不挑较早／较晚 token 制造一个数值。
同一真实 callback 的 Host→生成／dispatch 与源job耗时仍可计算。

使用新工具生成独立 `...runtime-budget-r2.json`，首轮两端 metadata核验均通过；
这只纠正本地归属模型，不改变任何正式PCM／期限／质量判据。直接计数仍为300/305，
未超3ms，最大1890/1609us；这是有限运行观测，不是处理上界。
136项相关工具测试通过，`source-jobs-owner-tools-20261105-r2.log`；包含相同post的
两token、RX双timer值分账，以及不同post／区间必须拒绝的反例。两份4794bf3b的
旧runtime板报告逐字段相同。独立软件索引`source-job-owner-evidence-20261105-r1/`。
两种物理角色的完整硬件结果另记，不以该离线修正宣称硬件验收通过。

## 499bbebf 两板与角色交换结果

使用上文两份已核验签名镜像，四次应用分区烧录／nRESET均exit0，记录输入镜像哈希，
不是独立Flash回读。G305/T301先测，再交换为G301/T305；没有改变固件、RF、标准PCM、
source policy或验收器。每轮请求3s音源，完整观察45.173383533／45.191881383s，
不是45s持续业务或最终48k24/stereo5ms。当前仍1440B/10ms **mono**、60ms缓存。

| 映射／本板 | 实际源job数／最大due→return，us | 最大整个callback，us | 正式RX／消费 | native RX错／补零 | r1迟到／过期准入拒绝 |
|---|---:|---:|---:|---:|---:|
| G305/T301：305 | 300／1890 | 1869 | 299／293 | 0／0 | 0／0 |
| G305/T301：301 | 305／1609 | 2319 | 299／296 | 1／1 | 0／0 |
| G301/T305：301 | 300／1867 | 1888 | 292／286 | 3／7 | 4／1 |
| G301/T305：305 | 305／2168 | 2242 | 300／297 | 0／0 | 0／0 |

全部1210次源attempt＝marks＝completed，source skip／提交拒绝／观测拒绝／时钟错／
overrun／饱和均0。16条源原始记录的任务、代次、index、ticket及实际时间与端点精确
匹配；两种映射的直接观测均完整。旧唯一timer token匹配仅1/2及1/1，另有同post
双token及无deadline普通post；这些不足没有被填成虚假唯一token，新的直接链路
独立补齐了实际源任务归属。

source callback有时在计划due之前进入，因此整个callback可比due→return更长；
T301的2319不能与1609相减后称为生成或排队上界。6条同时拥有旧wake及新direct
区间的记录中，direct入口晚3～14us，direct返回样本早13～20us。这只是具体样本的
两套采样点差，包含元数据操作，不是新增观测的完整成本或未来误差上界；不从任何
耗时中减掉这些数字。未测仪器、真实oscillator误差、频漂或外部同帧端到端时延。

四端均fault0，正式STOP／RELEASE异步result0，TERM／ACK成对退休；公开TX/RX池、
native引用、TXPD、buffer及队列在所列最终快照归零、credit2。每轮两向公开提交＝
native提交＝programmed＝returned＝collected为300/305，不把资源退休当空口确认。
Host四端峰3208/8192B、overflow0；比4794的3192多16B，是本轮样本，不是完整峰值。

所有正式回调内容检查／重复／乱序／公开溢出均0，各端四个正式回调CRC见证独立
匹配。全量PCM未逐帧捕获，不能把四个CRC当成每帧独立外部校验。两个G侧旧layered
“无取消／无过期”严格谓词仍FAIL：G305 periodic接受301、有效交付300、STOP取消1；
G301接受297、有效交付293、过期4并以LOST投递，公开侧reject_invalid4。它们没有
作为内容正确的正式PCM计数；相应公开停止状态拒绝各1、已交付后STOP取消各6，
T侧各3。原始字段及未通过谓词保存在summary，不修改旧谓词掩盖失败。

新直接预算没有消除所有RX失败。特别是G301的源job均低于3ms，但仍4次r1迟到，
说明只约束源due→return不足以证明完整Host执行／接收期限。当前first4 r1与first16
wake是前缀，不能自动解释运行后半段的所有迟到；后续需要有界失败现场，分开timer、
bridge、其他Host工作／厂商分发及RX处理，保留原2ms门槛，不扩大缓存或晚移r1。
新增每post两次clock读会扰动时序；两种物理映射各一轮，RF条件也可能变化，不能
把新增4次迟到全部归因于观测、也不能宣称源相位已解决全部调度根因。

原control总FAIL、TX UNCONFIRMED、physical_bound_verified=false及未校准消费保持；
未达到99.9%、30ms、长测或完整AUTO。下一执行预算仍按任务与RF分账，补RX失败
现场、跨组资源／多SDU安全持有、生产业务快照／初选、正常更新／回退；3ms有限观测
不是给PROOF_ALL的授权。旧基线、安全恢复、普通SLE和M0～M5全部未通过项继续。

原始目录前缀 `artifacts/ws63-audio/`：

- `control-source-jobs-g305-20261105-r1/`、`control-source-jobs-g301-20261105-r1/`：UART、复位、campaign和原control结果。
- 各自`.phy.json`；首轮`.runtime-budget.json`原失败与`.runtime-budget-r2.json`修正报告均保留，交换轮`.runtime-budget.json`完整。
- `flash-source-jobs-g305/t301/g301/t305-20261105-r1/`：每次独立烧录日志及metadata。
- `source-jobs-hardware-evidence-20261105-r1/summary.json`、`index.json`、提交收据：精确版本／哈希／复现命令／计数／未通过谓词。

复现：同一两份build，`serial_flash.py SERIAL BUILD NEW --entry ws63-audio`按角色
写入；必须等待flash_exit/reset_exit0及进程结束。运行
`control_campaign.py NEW --node1-build NODE1 --node2-build NODE2 --client-serial SERIAL --seconds 45 --full-window`，
再执行上文phy／wake工具。烧录和campaign会修改／复位设备，离线工具只读。
当前G301/T305完成正常释放，无正在运行的本轮采集。
