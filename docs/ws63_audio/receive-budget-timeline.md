# 接收缓存与绝对数字播放轴，隔离候选 v1

2026-11-05，前序b59f2dadd。goal ACTIVE，原M0～M5和stereo5ms/30ms目标均未完成。
本阶段接续delivery-time-contract.md的第二项：修正真实数据路径的缓存起点，保留旧策略。
不改A/R/FT/G/P、PHY、2ms准入/派发规则、PCM载荷、credit或池容量。

## 已实现的接入

新增默认关闭的`--pcm-receive-budget`，必须使用service-timing，排除旧arrival tracking和
尚未适配的period-switch实验。SDK将同一宏传给全部组件源，平台设置独立后端策略位。
`pcm_receive_budget_version=1`在两端manifest/campaign必须严格匹配，混用旧/新策略拒绝。
正式时间元数据v1保留；新模式交付v2，旧模式执行原逻辑。标准SDU和线上协商编码不变。

| 环节 | 新逻辑及依据 |
|---|---|
| 原生→任务装配 | ISR队列/所有权不变；原12个装配槽中，最后片append/有效性确认之前和之后各读真实任务时钟 |
| 接收缓存参数 | `receive_init`从当前已配置sink AP2的QoS读取buffer_ms×1000；经budgeted assembler附到v2元数据，不另造60ms常量 |
| 完成时刻 | completion_valid及complete_before/after包围软件完整SDU确认；不是RF到达，区间宽度含复制、验证、抢占/IRQ与读钟开销 |
| 首次播放 | `audio_receive_clock_begin`选complete_before+B。相对真实软件完成，计划缓存为[B−区间宽度,B]；区间不确定性不能授予额外等待 |
| 后续播放 | core原绝对序号/cursor推进；只在首帧或失步后预缓冲时建立新轴，不逐帧按到达+B改期 |
| 时钟跟踪 | 保留首次play−protocol target的相位差，使用后续条件协议投影区间作残差；预测已在区间内则不移动，区间外以1/64增益、每观察≤P/1000调整未来cursor |
| Host抖动 | 完成→周期判定→正式callback单独捕获；Host实际到达时间不进入新的相位误差，不据此声称源/无线漂移校准 |
| 恢复 | loss取消旧复制并清新clock状态，旧静音钟可继续；恢复首有效SDU建立新绝对轴，目标不再向旧静音节拍向后取整 |

首次准入时预算已用尽，返回TIMEOUT，不以now+B重置预算。缺失/旧版/坏完成信息、不同缓存参数
或调度epoch不会自动降级成旧策略；新配置/生效必须有正常生命周期隔离。clock读失败保留装配
所有权，实际服务进入现有fault/退休路径，不用0伪造完成时刻。完成但原2ms规则已拒绝的帧仍失败。
reference_us仍专指CALIBRATED源生成时刻；本候选仍LOCAL，不能计算校准的跨端E2E。

消费保留原绝对机会和有界追赶：错过一整个机会的旧帧不能挤占后续帧。实际任务消费可能迟于
名义due，接收缓存B是计划目标，**不是已证明实际最大值**。独立报告完成起点→实际消费的范围、
超过名义缓存的次数和最大消费迟派发，不将它们归为空口错误或假定标准给了统一容差。
原100ms校准/本地驻留保护仍在；本地驻留不能证明源生成→消费100ms，更不能证明新30ms目标。

新增状态均由同一个core/Host所有者持有，metadata/clock及首4旁路记录固定容量；无新PCM队列、
逐帧堆或ISR应用回调。首4 RECEIVE_TIME关联parent、stream、SDU序号及测试frame，保存完成区间、
周期判定、正式应用入口、计划消费、sink入口和内容验证后时刻。没有收到、补零、内容失败或
被停止取消的记录不能标成实际有效消费。此固定记录不随2^16序号回绕覆写旧样本。

## 模型、构建与审计

- 默认host-receive-budget-20261105-r4 230/230，大池r3 231/231，ASan+UBSan通过。
  包括旧全部模型、新core预算边界/慢Host/序号回绕/失步/停止与credit、新真实service初始化，
  以及复用同一端点/绝对timer的10ms与20ms唤醒模型。
- 两端点×三种显式模型漂移（−500/0/+500ppm）、每次模型源450秒，叠加Host准入抖动与
  确定性缺帧，正式模型回调、补零、timer选择及池回收均检查。是模型持续时间，不是真机长测。
  单独协议投影跟踪模型5000次/档；零漂移不会因Host抖动移动播放轴。
- 工具88项通过。新增receive_budget_observation只做接收端本地顺序/身份/消费账检查，
  full_acceptance固定false；原control整体判据不放宽，旧arrival观察器在新策略上不适用。
- node1 build-receive-budget-node1-20261105-r3、node2 r1串行构建通过；清单462/462及463/463，
  两端各255份C/H与当前源码一致。signed SHA256分别
  `b9effa2b9863c3b22b1ab1fcd6b84073941ee3b5964f47b27be1662d1187295f`、
  `9d9b603c359c8254587086131be91069b008d90ad3bd388713defc5ed4ad27d3`。
- node1 r1保留为调用边界审计失败：playout_poll被编译器内联进audio_poll，已核对最终ELF
  的真实调用并要求该边存在；没有仅搜索函数名字放行。r2保留GCC缩进Werror，r3修正后通过。
- 两端组件SRAM输入146345B、其中RW146317B；不是整机RAM。相对b59f增加1666B元数据，
  原载荷池未扩容。代码/RO与完整分项见stack报告，动态、厂商全栈、EM另账。
- 所选OPEN/构造2720/2896B非完整峰值；RX128B、deliver224B、core ingress80B、audio_poll112B、
  clock begin48B/adjust32B、quiet sample report112B。间接/ROM/IRQ/context未知，真机水位另测。

## 仍需闭环

现有Host影子planner仍把整份buffer_ms作交付后的额外sink_delay。这是明确的旧模型语义缺口，
不能将其成功/失败直接当新接收预算的执行证明；实际AUTO仍执行0。本次先修真实接收/消费轴，
下一独立里程碑将软件完成区间与Host处理界接到audio_iob_service/business、资源租约和planner，
同时保留旧模型对照、具体拒绝原因及正常协商/0x25/26生效边界。不得靠移动r1修饰计数。

完成时间戳仍受Host处理位置影响，并非硬件RF时间。投影还是offset-only条件模型，没有
可靠物理误差界、WCET或端到端时延证明。后续需实测调度等待/不可抢占区、两角色交替对照，
并用已有GPIO/逻辑分析仪按会话/序号关联校验；此阶段不碰音频外设。
数字PCM有效率、原生RX错误、协议交付超差、实际消费、TX_UNCONFIRMED/安全退休、credit和
所有资源分别验收。加密/SLE/恢复/长测/5ms多SDU/新配置支持保持未完成。

复现：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_service_timing_evidence test_pcm_profile test_control test_stack_audit
```

SDK复用两个build目录driver-command.json实际argv/cwd，换新输出名、串行运行。
以上命令不访问设备；serial_flash.py会覆盖已授权应用区并复位，control_campaign会复位/捕获。
源/配置/工具/日志/固件/独立校验与提交回执保存在receive-budget-evidence-20261105-r1，
硬件结果单独追加，不用上述主机/构建记录冒充真机通过。
