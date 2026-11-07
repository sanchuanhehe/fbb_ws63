# Host 输出与接收缓存梯度

本工作包属于当前 PCM goal，接续 `84b538ae` 软件及 `c1afb822` 观察器。
当前实施先后为：活动流输出迁移 → 同配置重复交替、角色交换 → 退休证据出口完整性 →
缓存一致性修改及 60/40/30/20ms 对照。缓存梯度尚未实施或烧录。

最新目标仍是 4MHz、加密、双向 48kHz/24bit/双声道，5ms/1440B 为候选，数字准备
完成至消费的工程目标 ≤30ms、优化目标20ms；都不是已测能力。本阶段控制实验使用
既有 48kHz/24bit **单声道**、1440B/10ms/60ms，不把它当最终双声道目标，也不把旧
16kHz/320B/60ms/100ms 回归对照提升为新版最终目标。

## 已实现与保留边界

`--iob-retired-trace` 将当次编码报文与终态复制至父会话16条固定记录（1424B），从
既有静止入口输出。没有新增 PCM 队列、credit、任务或修改 r1/2ms/缓存/无线配置。
记录包含本地捕获时刻（非空口发送时刻）、native epoch、已绑定的 stream、控制
sequence、tag、来源、媒体开关和结果。记录满、坏时刻或饱和只使观测失败，不反压
协议。OPEN 已绑定 stream1 但媒体关闭；不能以 media0 推断 stream0。

同步输出对照仍可构建且镜像等于旧候选。复制阶段的墙钟与旧编码/打印墙钟分别
解释；完整 parent/资源/时间/安全预检仍在实际生效前执行。实测最大值不构成 H 的
最坏上界，offset-only/E0 也不构成时钟误差界；不能据此开启本应拒绝的 SERVICE/AUTO。

退休报告仍通过同步 Console/UART，不宣称 DMA/异步输出或纯 CPU 性能。2026-11-07
`control-retired-trace-retired-g305-20261107-r2` 中，旧 CONTROL_JOURNAL seq24 的
SERVICE_MEDIA_REPLY 多次输出之间被 `xo update temp...` 插入。源记录40、dropped0，
严格文本解析39，该轮观察保持失败。实际入口在
`src/drivers/chips/ws63/porting/xo_trim/xo_trim_porting.c` 的 SW_UART_DEBUG 路径。
不得删掉温补行、拼接坏文本或省略失败轮来伪造完整观察。后续应评估退休文本每条
有界完整渲染及实际 Console 锁路径；即便合为一调用，也只是退休证据出口优化，
不是对活动流同步等待的替代解决方案。保留温补功能及错误输出。

## 缓存一致性审计（尚未修改）

| 位置 | 当前语义与后续要求 |
| --- | --- |
| `core/audio_ws63_profile.h/.c` | BUFFER_MS=60，profile 精确限制 QoS；增加隔离实验值时必须在配置阶段明确支持范围，不等到 OPEN 发现可提前检测的不匹配。 |
| `core/audio_service_config.c` | recommended、编码及服务端校验均有60ms；必须与 SSAP 实际线上 QoS、对端选择、重配置回滚一致。 |
| `platform/ws63_service_channel.c` | budgeted periodic 已读已接受 AP 的 buffer_ms；business.playout_target 同源，资源 lease 的 public_hold 也须核对实际持有周期；不得只改上层 BOOT。 |
| `core/audio_receive_clock.c` | 首锚为完整 SDU 的 complete_before + 接受的 receive_buffer；后续绝对序号轴及映射调整，不逐帧 arrival+cache；缓存/调度epoch变化必须按正常停止/新会话或 radio fence 处理。 |
| `core/audio_core.c` | budgeted 首次/重获同步使用上述轴；旧非budgeted分支、near-UINT64 溢出预检仍有60000。审查选择依据和边界，不能让新缓存被旧预检或另一条路径覆盖。 |
| `core/audio_playout_clock.c` | 旧 arrival+60000 跟踪与 receive-budget 互斥；保留60ms旧策略对照。候选应明确排除旧跟踪或一致参数化，不能声称到达抖动跟随就是同步。 |
| `app/audio_pcm_endpoint.c`、工具 | BOOT 中60ms及部分证据匹配固定；改为显式版本、实际构建值与双端匹配，不仅修改验收器预期。接收元数据、消费观测和旁路样本必须一致。 |

公开 `audio_qos` 虽有 buffer_us，当前 `audio_request` 配置入口只带 format；不能因为
类型存在就声称公开运行期可改缓存。第一步可以是明确的隔离构建档，经正常 SSAP
配置传递，默认60ms不变；通用动态接口和业务更新属于后续正常协商工作，不能私写
环境或只移动本地 r1。接受的 budget 不能重复叠加协议交付后的完整缓存。

## 执行与判据

1. 修正必要观测出口后，保持同一业务、PHY/时隙、2ms本地门槛、R/A/FT/G、队列/池、
   credit及期限。两映射重复交替，输出策略先独立对照。
2. 为60/40/30/20ms建立同源实验输入：配置编码/对端校验、periodic、首次及重缓冲、
   absolute sink、漂移跟踪、business/planner/lease、元数据与BOOT共同核对。
   已知不支持组合在配置阶段拒绝；运行资源在生效前仍实时重查。
3. 主机先覆 r1前/等于/后、完整迟派发/不完整/慢回调/连续迟到、缓存期限等于及前后、
   帧不能推动后续轴、16bit序号及长时钟回绕、失步/新会话/旧事件、正常切换及回滚、
   停止/取消/credit。检测 buffer 不一致与超小预算；不能依靠增池通过。
4. 两板先60对照，再40、30、20，各轮独立配置、重复及交换角色；可以交替回60检查
   环境变化，不同时改 SDU 周期/无线参数。10ms缓存、5ms周期不提前加入能力。
5. 每轮列真实源首末时间和持续时间、正式内容回调/有效字节、协议偏差与原因、按时
   消费/过期/补零、STOP取消、TX退休/credit及资源。完整观察失败独立报告，不能算
   通过；来源未知仍 UNKNOWN。公开失败前后、原生错误描述符和缺回调不机械对应。

20ms缓存不是20ms端到端。源生成、提交、正式RX与sink消费按会话和SDU关联；跨端
时钟未经校准不得直接相减。本地完整前沿→consume只报本地指标。外部 LA 仍按
CH24=305/GPIO08、CH25=301/GPIO08、已确认共地的记录，使用同会话/序号与标记误差；
本阶段未做新的波形采集或物理误差界。原 M0～M5/99.9%/安全、恢复、SLE及长测继续
未完成；输出优化本身不替代它们。
