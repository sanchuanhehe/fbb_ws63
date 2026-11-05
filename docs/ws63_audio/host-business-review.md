# Host 业务快照与完整无线预算评估

2026-11-05，起点 `bffca069e185e43aa5f042fa194793530248841c`。纳入当前 ACTIVE goal，
这是 P0/P1 的实际调用接入小里程碑，**不是可执行 AUTO 初选或运行中切换完成**。
原 M0～M5、最终 48kHz/LE24/stereo/5ms/1440B/4MHz/双向加密/≤30ms 不变。
仍保留 320B/10ms、640B/20ms、1440B/10ms mono/60ms 对照。测试未改变无线时隙、
credit、优先级、r1期限或播放缓存，也不把未知 TX 结果改为成功。

## 固定参数及参考复核

旧 `proposal()` 的 46/23 已在先前提交由完整 PHY 与统一 slot/parent 计算替换。
`8ab0bf71` 又把原生 PHY 安装改为解析接受 wire；不能据此称业务自适应已完成。
本次不重复参考反汇编。既存 `radio-schedule-reference-20261104-r4/result.json` 的
30输入/24输出逐项 SHA 再核一致，记录 `business-review-schedule-recheck-20261105-r1.json`。
完整参考与纠正保留在 [radio-slot-budget.md](radio-slot-budget.md)：

| 证据级别及事实 | WS63 选择 | 实现/验证边界 |
|---|---|---|
| D/I：3322/3372 Host组字段250us，控制器×2成125us；逐方向完整包时长＋间隔后取整，累计双向/成员跨度 | PCM周期、组周期、NSE、方向offset、A/R、FT及sink分开计算 | 复用 `audio_iob_business_measure` 与既有独立 PHY oracle；不复制私有偏移/MCS数值 |
| D：WS63 接受wire、实际预留TX块及当前RX占用可由所有者读取 | 正常 OPEN 在TX预留/暂停、RX初始化后冻结输入 | `review_business`、`ws63_native_tx_capacity_get`；两者仍在Host上下文 |
| S：1000us前保护/500us后保护、T提前4槽、父周期整除与完整间隙模型 | 保留且分别计入预算 | 是当前适配器政策/本机安装约束，不宣称通用芯片极限 |
| U：参考ROM完整airtime/运行切换效果；WS63全Host响应界、时钟误差界、跨组租约 | 预算结果不获得执行权 | `proofs=0`、`selected=0`、`execution_authorized=0`；不能代替正式协商、安装及确认 |

没有把载荷字节数除裸速率作为airtime，也没有把接受的14/13线性缩放成其它档位。
保留的头部容量政策为“接受PDU−接受SDU”差额；重新推导PDU上限后完整计算MAC/PHY
相关模型。该政策不是所有PHY、加密模式及分片的普适ABI。参考额外+4仍不贸然命名。

## 实际接入与所有权

`ws63_service_channel.c::work_open → review_business → ws63_radio_planner_review →
audio_radio_review → evaluator → ws63_radio_candidate_query → audio_iob_business_measure`。
这是正常 OPEN 的影子评估，不参与本轮的原服务提案或设备安装选择；当前固定配置仍需
原 CONFIGURE/peer/native 检查。没有返回虚假的AUTO/更新成功。

- 业务需求由正式 AP 的 rate/bits/channels/SDU周期和buffer_ms生成，逐方向重算PCM字节。
  本轮显式使用旧基线100ms observer期限；不能把它当成最终stereo5ms/30ms请求。
- 正式接受wire、父连接duration/interval、实际preflight phase、T提前量、安全状态一并冻结。
  不用已经过去的30bit instant做无符号模运算推phase；2^30不是父周期整数倍。
- TX容量在IRQ锁内只读两节点，区分FREE/QUEUED/INFLIGHT/DONE，DONE在take前仍占用；
  `buffer_bytes`取对齐后两块实际容量的较小值，含MIC容量检查。失败输出不变、不消费credit。
- RX native PDU槽与周期重组SDU槽分别计数；这只是当前本机容量必要条件，不是对端credit。
- 评估后重新检查原父连接、TX容量/状态和RX占用；期限不超过原OPEN期限与100ms快照寿命。
  计数前后相等不能排除ABA，也不是跨组持有租约，不能由此得到RESOURCES证明。
- 工作区归通道所有，显式busy、parent代次和配置epoch隔离；无无保护全局scratch、堆分配
  或ISR应用逻辑。前4次OPEN评估保留完整输入与结果，其余计omitted，不逐帧输出。

评估器对缺少peer/bench证据的候选仍计算条件容量和期限，便于定位拒绝原因，证据门槛不变。
当前源码目录表 v1 仅有默认GFSK1M及显式PSK4M/MCS10实验元组；不同PHY/SDU/周期仍缺
peer范围，多SDU/多fragment/NSE不等于当前native支持。声明source≤3ms、Host≤3ms、
ready250us、clock_error=0只是模型输入，没有以有限短测填成未来上界。条件可行仍为UNKNOWN，
必要时明确NATIVE/PEER/RESOURCE拒绝；不会填入ALL证明。

## 可复现验证

以下目录均在忽略的 `artifacts/ws63-audio/`，源码/工具/本说明入Git：

- `host-business-review-20261105-r4`：214/214 ASan+UBSan；
  `host-business-review-pool-20261105-r4`：215/215。覆盖容量、对齐后剩余空间、DONE持有、
  陈旧epoch、只读输入、先验证后窄化、快照过期、方向互换和历史有界保存。
  stereo5ms模型确实得到每组两个1440B、NSE2/new2，再由NATIVE门槛拒绝执行。
  更改业务和单向不对称输入会改变计算，不能把它当新的固定档支持。
- `business-review-tool-tests-20261105-r1.log`：281个证据工具用例；另36 profile、11 stack用例通过。
  新5个用例包含重复/缺失/错代次/假证明、错槽、错字节、漏T提前量、容量不足及错误调用链。
- `build-business-review-node1-20261105-r2`、`build-business-review-node2-20261105-r1` 两端SDK成功，
  各235个C/H与工作区逐字节一致，438/439项manifest完整性匹配。ELF selected-edge audit确认
  新业务预算真实链接并由OPEN调用；间接planner dispatch和完整CFG不由该审计独自证明。
  signed SHA-256分别为
  `f2a62b42784961fe9b3050a73938c23a62744f00a521d6346a9fba33b5370680`、
  `6eee3d387cec7828acbb393a1fcc499b42ed8675b7eb4732ca8ad5f373850800`。
- 原始失败保留：host r2两项仅因新测试把wire encode非法参数错误误期望成DATA；
  依据既有encode契约修正为ARGUMENT，没有放松wire检查。node1 SDK r1因
  `-Werror=jump-misses-init`失败，修正失败分支作用域后重建；没有关闭警告。

静态分账（所选map输入段，不含对齐/任务栈/堆/Controller EM/全厂商栈）：
音频组件SRAM139767B，其中可写139739B，较起点增加7840B，主要为独占工作区和有界历史。
非SRAM代码/只读176478/176612B。所选OPEN2720B、构造2880B保持；review到evaluator
直接路径2080B，query→service前沿896B，quiet wire report前沿464B。不能把这些分支机械
相加或称完整峰值；evaluator和业务airtime仍有间接调用、ROM和上下文开销。
SDK `.su`/指令：review_business384B、review208B、evaluator720B、query256B、
business272B、service368B。8KiB栈/7KiB工程余量策略保持，硬件水位另记。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_business_review_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/business_review_evidence.py RUN --phy PHY_JSON
```

`business_review_evidence.py` 读取完整冻结wire和真实业务/资源记录，独立重算编码、导频、
MCS10、CRC/MIC、ceil槽、NSE、父窗口/advance/guard和逐SDU期限，输出条件预算JSON。
所有这些命令均不烧录/复位。固件构建命令、原始日志、源码冻结及索引位于
`business-review-evidence-20261105-r1`；提交receipt记录精确本地源码commit。

## 后续执行门槛

本次软件里程碑提交时尚未烧录。继续两板交换角色，验证真实输入/调用/耗时、正常释放、
栈水位及正式PCM回调，失败记录独立于预算计算通过。正式业务请求与候选初选安装、
约定生效/完成/失败回退、跨组资源租约、多SDU原生执行、真实服务/clock界仍未完成。
短测的有限最大值不能授予SERVICE/ALL或稳定性结论。安全负面、自动恢复、普通SLE、
外部数字时延与原长测门槛仍需继续，不以本轮影子评估代替M0～M5验收。
