# 周期判定与正式 PCM 回调的全帧偏差，观测 v1

2026-11-06，前序0b5c8401。goal ACTIVE；不改变原M0～M5及stereo5ms/30ms目标。
接续delivery-time-contract.md、receive-budget-timeline.md和due-before-source.md。
这一步补齐原首4条样本不能表示全帧分布的缺口，不修改r1、2ms、准入/派发/播放过期规则、
载荷、无线参数、credit或池容量，不授予业务AUTO执行许可。

## 两个不同的软件边界

| 记录 | 实际读钟/调用位置 | 范围和分母 |
|---|---|---|
| PERIODIC_DEVIATION | `audio_periodic_poll_timed`中原有fresh读钟，做出派发判定后计数 | 当前保留的单个装配epoch，所有派发，包括VALID/INVALID/LOST；等于RX_R1_SCOPE.dispatches |
| APP_RX_DEVIATION | `received_inner`通过callback_context后已有的callback_at读钟 | endpoint生命周期内，正式应用回调中通过原PCM内容/长度/身份验证的全部帧；等于同一END.received，重复仍沿原账另报 |

应用观察位于回调**内部**，不是core调用前时刻；包含函数入口/context检查至读钟的成本和可能
的抢占，仍不是精确入口的硬实时误差界。计数在验证后更新，但使用入口侧已捕获的时刻，
不把验证结束时间挪作入口。不额外读钟。内容失败不加入有效PCM分布，仍保留原bad_samples/
END.bad及整体失败。有效PCM的时间信息不可用/倒退则计invalid，不能从分母删除。

每个观察减去**各自SDU的本地执行target**。target由条件latest投影给出，不是已验证的物理r1；
协议tick/fine、earliest/latest、mapping/schedule epoch仍由原每SDU元数据保存，reference_us
继续只表示已校准源生成时刻。新计数不改写这些字段。无物理误差界就不据此判断标准精确r1
符合性、跨端100ms/30ms或源/无线漂移；physical_bound_verified固定0。

## 固定容量、所有权与版本

同一`audio_delivery_distribution_observe`实现供周期层和PCM端点复用，纯本机整数统计，无
分配、载荷复制、设备访问、等待、打印或额外队列。各自已有串行任务所有者独立更新。
周期统计跟随assembler init清零、STOP后保留当前epoch；**不冒称包括已被新init替代的旧epoch**。
旧epoch的原因累计账继续保留。应用统计随endpoint初始化清零，并随原两份退休报告完整复制；
first/last generation和最大值对应generation/16bit序号均保留，不能把多代历史最大值归给新会话。

样本精确分为invalid、early及8个非负偏差桶：0、1～249、250～499、500～999、1000～1999、
2000～3999、4000～7999、≥8000us。另有cutoff次数，按每个SDU的实际cutoff而非桶边界判断；
cutoff是非负样本子集，不另加到分母。桶边界是工程观测范围，不是标准容差。
min/max只含非负且有效时间信息的样本，最大值保留原target/observed及身份；空范围全0。
32bit样本满后冻结、saturated=1，不能回绕成小数或继续声称完整覆盖。没有sum和浮点均值，
也不从有限最大值推导WCET或未知Host/时钟界。

`pcm_delivery_distribution_version=1`在新receive-budget构建和成对campaign中声明；缺失按旧0。
版本必须成对且严格整型，必须有receive-budget。旧固件/manifest/原失败重放仍走旧0；
版本0却出现新行拒绝。周期行仅在receive-budget报告，不能污染其它服务配置的旧0记录。
正常静止后quiet输出两行，原失败样本/原因/源时长/资源与正式内容判据保留，不逐帧打印。

离线`delivery_distribution_observation`独立检查字段/范围/身份、桶分账、min/max与最大值身份、
周期epoch及dispatch计数、应用有效PCM计数，不强制cutoff为0来放行观测完整性；
complete_local_observations与full_acceptance分开，后者固定false。有invalid/early/saturated
不会悄悄当全部时间观察完整。业务planner的可靠界/执行许可不由新分布填入。

## 验证与接续

模型复用原r1准入/恰好target/cutoff、不完整、连续迟到、慢回调、clock错误/倒退、停止/重建/
旧事件/所有权和credit对账。新增桶边界/uint64极值/uint32饱和、所有周期回调计数对应，
及真实core+PCM端点模型：两个内容有效帧的私有判定都早于cutoff，但正式回调因慢前帧
均超cutoff；仍按原剩余播放预算处理，不挪后播放轴。无有效元数据及坏PCM分别保留旧失败。
10/20ms、两角色、−500/0/+500ppm的每轮450秒是模型时间，不是真机长测。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_pcm_profile test_control test_wake_budget_evidence
python3 tools/ws63_audio/service_timing_evidence.py delivery-distribution RUN/23121301.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
```

以上均不访问设备，依赖Python3和已有主机/SDK工具。实际SDK argv/cwd和ELF/map/固件及
源码快照写入独立artifacts目录。下一步先核对最终SDK函数与内存/栈，再两板交换角色用
同代次/序号旁路验证完整本地分布；没有仪器误差说明则不从两板TCXO相减得到E2E。
之后继续更长实际源、正常软件启停/故障恢复、安全/SLE和业务初选/协商/正常更新，
不能用持续新增探针替代完整协议及长期验收。

早期node1-r1保留为**未烧录的开发候选**：它采core调用前时刻，不能冒称实际应用入口，
虽然其主机/构建通过也不选为本里程碑最终固件。最终版本复用端点内部已有读钟，删除该
core探针及其额外stats/读钟；早期源码/模型/固件原样保留，不改写为最终验证。

## 最终软件证据（尚未烧录）

- `host-delivery-distribution-20261106-r3`默认232/232，pool-r3为233/233，ASan+UBSan通过。
  261份模型源码文件与本里程碑一致；r1/r2保留为开发时core调用前观察版本，不挪用为最终结果。
  新增实际端点断言覆盖450秒/档模型中的全部有效PCM，不只首4条，所有桶总数精确对账。
- `distribution-tools-20261106-r2.log`193项通过。新增8组反例测试包括缺失/重复/错owner/坏
  分账/未知元数据/错误极值/范围/作用域/混合代次/版本声明及CLI原始输入哈希。
- SDK串行构建node1-r2、node2-r1成功，清单531/531及469/469匹配，各258份C/H与定稿
  逐字节一致。signed SHA256分别为
  `50c168c5020c2318d7d2d50d17f7841fc8d565a98ad8eda71bd37f8fcfdd9b3e`、
  `6c3bc279478049fe33840de4fc0b906db8f734fedebe0058f7abead1c094e4e8`。
- 最终ELF真实FUNC边界内，恰有周期poll和端点received调用共用统计函数；不是另一个同名
  SSAP received或反汇编数据区。端点原TCXO调用在统计调用之前，core/audio_poll未增加
  调用前探针。helper无直接外调/未知间接调用；这些调用证据不是完整控制流/时间上界证明。
- 组件SRAM输入149169B、RW149141B，相比52384ddb增416B：单个assembler104B及
  活动endpoint/原两份退休快照各104B。公开audio_stats/PCM池和逐帧读钟未增加。
  代码/RO196371/196493B另账，不含厂商栈/对齐/动态资源/任务栈/Controller EM。
  OPEN/构造选定2720/2880B不变；helper32B、periodic64B、实际端点received96B、冷报告
  printer128B均是局部入口，不机械相加成完整峰值，ROM/IRQ/上下文仍未知，硬件水位待测。

精确函数/调用/内存分账及源校验见
`artifacts/ws63-audio/distribution-software-summary-20261106-r1.json`，完整索引在
`delivery-distribution-evidence-20261106-r1/index.json`，提交后receipt记录实际源码号。
本软件里程碑没有烧录/复位，设备仍上轮G301/T305 OFF、正常静止；下一步两映射验证。
