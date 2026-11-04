# 运行期服务预算：同次唤醒及提交拒绝

2026-11-05，前基线52525a00。上一轮是实际进展：17e7aca2两映射消除了本轮
RELEASE超时，重诊断移到最终退休后；运行期G侧r1 late44/53、拒绝16/19仍失败。
本阶段不调整priority、A/R、相位、空口几何、缓存、credit或验收器。

## 把执行时间纳入预算的证据边界

Hi3322/3372的完成通知、任务处理及分层调度继续作为参考，沿用hi3322-reference.md、
radio-slot-budget.md、business-slot-budget.md中已核对来源。本次不新增参考芯片ABI
猜测。WS63要从真实工作队列、时钟和accepted wire测自己的运行时间，之后供业务
初选/运行更新预算使用；有了采样不等于获得未来最大执行时间或AUTO准入证明。

`WS63_AUDIO_PCM_SERVICE_TIMING`隔离构建新增：

- native_deadline的真实有效timer回调，在原有TCXO读取之后、原notify之前记录
  public stream generation、不可重用token、absolute due和IRQ观测。ISR只作O(1)
  有界元数据写入，不增加原生入队、分配、打印或应用回调。
- native_work在同一永久工作项中保留系统生命周期首次16个firings，满后不覆盖。
  记录领取工作项/调用enqueue之前、enqueue返回、Host callback进入/返回及取消。
  记录不接管PCM、描述符、credit或timer；错误只影响诊断，不影响操作结果。
- queued后、Host尚未进入时的新IRQ可以合并到本次post，joined=1。其enqueue读数
  可早于fired，不能报告负的bridge等待。Host已在回调内时的新IRQ属于后续post；
  不能把当前回调进入时间算到未来唤醒上。
- Host优先级11高于bridge25，允许Host在enqueue返回前已经运行甚至完成，所以
  enqueue_end可晚于host_enter/exit。不能用host_enter−enqueue_end直接当排队时间。
  enqueue_begin是领取工作项时、实际函数调用前的读数，包含随后解锁及抢占窗口，
  不是某个精确的硬件/原厂队列插入指令时间。
- 同步取消、实例变化、上下文错误、停止、尚未处理的WAIT/POSTED状态分别保留。
  configure不清空这些系统生命周期样本；单次3s fixture只使用一代。未来重用或
  多连接必须按代次过滤/改造，不能推广为无限历史。

getter一次只复制一条固定记录。16条中的多个timer可以共用一个post。离线按
`generation+token/post`和实际`due_us`关联r1，只有Host区间确实包含该r1观察时刻
才配对，不使用相邻日志或相邻帧。LOST样本仍可测任务时序，但不算PCM成功。

## 拒绝必须按阶段、原因和拥有的证据解释

service_timing保留adapter内部尝试的四阶段计数：实际group读取、task clock、
collection选择、native发布；13类结果分别统计，不能把所有拒绝称为NO_CREDIT。
仅保留前4个失败ticket的生成/原始deadline、选择前已有观察时刻、失败结束读数及
实际已取得的数据。flags1表示group有效、2表示clock有效、4表示choice成功。
失败输出未发布的choice保持零，不能拿上一成功请求的workspace冒充本次窗口。

SOURCE/公开池、adapter、native接受/安全退休、空口和对端正式交付继续分开。
`TX_TARGET_SCOPE`单列等待、错过counter及原生target拒绝；不重命名硬件位或
把UNKNOWN/UNCONFIRMED改成成功、失败或超时。新增缓冲全是元数据，无新载荷队列。

`wake_budget_evidence.py`独立重算A8/R6/G10ms/N1的SELECT拒绝及其原始时钟/窗口；
PUBLISH阶段保持原始结果，不凭时间猜测credit/空口情况。scope的阶段/原因和sum
对账，采样计数、owner、部分快照及flags须一致。所有时间均为本板TCXO/条件radio
投影，物理误差界未知，不相减两端时钟，也不宣称30ms或标准整体通过。

## 软件验证及重现

- `host-wake-budget-20261105-r3` 202/202 ASan+UBSan；
  `host-wake-budget-pool-20261105-r1` 203/203。包含原通知/生命周期模型，及新增
  pending合并、回调内新IRQ、同步取消、Host抢占enqueue、满容量、重配置不覆盖、
  错误上下文、真实timer/token通知顺序。厂商IPC/timer/RF仍是模型。
- `wake-budget-tools-20261105-r2.log` 145项通过，含新观测反例、显式成对manifest
  选择、漏失scope拒绝。八份历史硬件JSON重放完全相同，见
  `wake-budget-legacy-replays-20261105-r1.json`。
- node1 `build-wake-budget-node1-20261105-r2` 418/418；
  node2 `build-wake-budget-node2-20261105-r1` 420/420哈希匹配。各230份C/H与当前
  源码相同；node1 r1是新增manifest/auditor前的预备构建，不烧录。
- signed node1 `22b8d9e6790fb69b569edb071de8d476dd941cbaf682385e5e4f28466a5f8698`；
  node2 `1ec8e3b1accc221b5b12d450af9d5959c16dd5ec83f571071bf00010b4ecf257`。
- 静态组件SRAM输入129687/可写129659B，较17e7aca2增加2108B；非SRAM代码/RO
  node1 159243/node2 159373B。排除厂商、heap、任务/ISR栈、EM及对齐，不是总RAM。
  OPEN2720/构造2880保持；native publication96/channel320、copy112/channel336B，
  TX collection算术768/捕获352，投影中SP仍unknown。IRQ expired入口16、observer48，
  Host execute32、rejection report96/wake report80B；这些入口不含ROM/上下文保存，
  不可相加当完整峰值，8KiB/≤7KiB门槛仍需硬件观测。

证据均在`artifacts/ws63-audio/`，索引/源码收据`wake-budget-evidence-20261105-r1/`。
`stack-wake-budget-node1/2-20261105-r1`保留最终ELF、调用边、SP与.su比较。
最终call-site auditor发现编译器将Host时钟冷分支放在callback指令之后，已改为跟随
真实局部跳转得到所选路径；保留反例，不用地址顺序假装执行顺序或全CFG证明。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_service_timing_evidence
```

C模型由test_host运行；完整实际命令在各result.json/工具日志。普通SDK命令沿用service-timing.md及两份manifest，新增
编译模式没有改变：`--pcm-service-timing`。构建不接触设备，SDK共享输出必须串行。
新manifest声明`pcm_wake_budget_audit=true`，campaign成对校验；phy_evidence读取
保存日志时增加wake_budget/service_rejections，不覆盖原control FAIL。

软件提交后先G305/T301，再交换角色。所有运行期结果仍待本候选实测；采样开销可能
影响首次16个事件，需要明确它是带埋点候选，不能拿来声称未埋点最坏时延。保持
真实M0～M5、业务AUTO、持续PCM、安全/恢复/普通SLE/长测和外部测量未完成项。

## 8fde50e6 首次真实运行预算：G305/T301

2026-11-05，源码8fde50e69743be492b0372abf59bd31152638780、签名哈希同上一节。
`control-wake-budget-g305-20261105-r1`请求3s源、完整观察45.177s；本候选目前只测
这一映射，尚未交换角色，不计为双角色完成或长测。

G305正式回调268、有效消费264、补零29，T301为289/287/10；应用bad/duplicate0，
公开duplicate/reorder/overflow0，首四帧独立CRC/角色校验匹配。原生错误描述符1/2；
条件r1 late32/1。不能将带埋点样本改善直接当成无埋点性能改善或交付率分母。
四项真实阶段形成新证据：

1. 两端wake16条均完整、token唯一且代次/阶段顺序匹配，无invalid/clock error；
   seen601/611、overflow585/595是固定前缀截断，非丢失PCM。32条全部出现Host在
   enqueue返回前执行的情况，证明不能用enter−enqueue_end作为队列延迟。
2. 两端各四个实际r1与对应due/token、Host区间配对，不按邻接日志。G首个LOST样本
   token2：timer晚1228us、fired→Host678us、Host→r1404us，同次三段相加2310us，
   确实超过2ms本地期限。LOST仍不计PCM成功。另三个G Host→r1为383/1094/1017us，
   T为400/1043/1021/1082us。说明不能把全部迟交付归因于bridge或全部归因于timer。
3. G adapter尝试300/接受292/拒绝8，其中SELECT2、PUBLISH6；T307/306/1，仅
   PUBLISH1。全部实际结果为AUDIO_E_TIMEOUT，没有NO_CREDIT，阶段/13原因总数对账；
   G已采SELECT原始时钟独立重算截止匹配。PUBLISH的前3个样本observed→失败出口
   839/853/883us，选择时离cutoff仅192/202/312us；不能将全段耗时都归给native复制。
4. 同ticket的选择前观察→copy_begin：G[678,195,186,668]us，T[181,212,211,434]us；
   copy_begin→发布前G94～97/T94～100us。都是本板区间，可能含抢占，非纯CPU或
   memcpy最坏时延。最终ELF在unproject和collect_at仍有__divdi3/__moddi3，
   task_project有__wrap___udivdi3。实际callee见division-call-witnesses.json；
   这提示保持全校验的有界算术优化，不等于已证明每个拒绝都由除法造成。

初步父窗口关联也保持证据等级：上一17e7aca2的四个RX_TASK_REFERENCE上，
accepted instant相对父remote anchor相位均20ticks=2500us，A8ms后的r1相位均
4ticks=500us；PARENT两次实际duration88/92均8ticks=1000us。r1条件名义相位落在
下一父预留内，可能影响执行预算，但预留不等于CPU一直占用，更不是实测IRQ全宽。
未据此修改A/R或删除父相位/保护检查。

本轮两端正式STOP/RELEASE result0、ENDfault0、真实TERM/ACK；native ledger
submitted=programmed=returned=collected292/306，free2/queued/inflight/done0，
公开池0/credit2、RX used/TXPD/buffers0。Host峰均3192/8192、无overflow；仅本轮
路径观测。TX仍UNCONFIRMED。wire/PHY、前四PCM、wake/rejection窄观察均匹配，
service_timing_pair_observed=false和原control FAIL保持，物理误差、30ms/AUTO与
M0～M5仍未通过。正常停止后现在安装G305=node1/T301=node2测量候选。

原始目录及各`.phy.json`、`flash-wake-budget-g305-23121305/23121301-20261105-r1`
中reset/flash_exit0且输入哈希一致；无独立Flash回读。
`wake-budget-hardware-evidence-20261105-r1/summary.json`保存完整计数、同token分解、
同ticket区间、源码/固件及原始UART哈希；索引有确切分析工具快照与提交收据。

下一小里程碑：保留generation/freshness/horizon/overflow及发布后复核，优化经过
±1s证明后的32位商余数、collection内部有界shift，以及rate_error_ppm=0的零项
分支；先用原版独立编译实例做边界/随机等价比较，再查最终ELF、同参数真机及
交换角色。不能直接改窗口常量让失败消失；实际业务初选/更新、持续负载及所有
安全/恢复/普通SLE/长测继续保持ACTIVE。
