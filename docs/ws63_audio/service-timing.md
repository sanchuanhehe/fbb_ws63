# 完整 SDU 收集、实际组绑定与 r1 任务交付

2026-11-04，源码前基线 `9780bb14281b412d9126570b98fc397ac970ba05`。
本阶段属于 ACTIVE P0/P1；业务驱动实际 AUTO、运行中更新及 M0～M5 未完成。

## 本机接入与参考边界

复用 `hi3322-reference.md`、`radio-slot-budget.md`、`business-slot-budget.md`
及 `tx-sdu-collection.md` 的已核对证据，不重新套用参考芯片的私有字段。
编码帧/PCM 时长、SDU 周期、无线组/组内机会、收集与接收交付、播放缓存分开建模。
Hi3322/3372 表项不是 WS63 ABI，也不构成芯片实测或通用 airtime 公式。

前一轮真实日志已经证明，在原 A=R=0 与当前生成相位下，完整 SDU 接受位于目标组前，
而 Host RX 抵达晚于原 r1；单纯打开 timed RX 会把已有缺口隐藏成新丢包。
这次把模型接到实际服务，但仅准入一个显式、隔离的条件时间实验：

| 参数 | 本次配置与范围 |
|---|---|
| PCM | 加密 48kHz/24bit LE **单声道**，1440B/10ms，双向 |
| 无线 | 保留 PSK4M/MCS10、first1 的 14/13 ticks、event27、G80 ticks |
| 收集/交付 | 协商 A=8000us、R=6000us，N=F=BN=FT=NSE=1 |
| 源准备 | 初次由真实无线组和任务时钟决定，收集开口 latest+2000us；之后绝对 10ms 周期 |
| 装载保护 | 发布完整 SDU 必须在开口后且不晚于 min(组 earliest−1000us，下次开口 earliest) |
| 接收 | 完整 SDU 持有到 r1 latest；+2000us 为本地任务迟交付保护期限 |
| 播放 | 原 60ms 数字 sink 缓存，原计划+100ms 提交期限不变 |
| 时间质量 | offset-only，包含粗相位/读数窗口；**物理误差界未验证** |

A/R 是协议服务时间，未把 RF anchor 平移 8ms。实际 RF 几何继续走统一预算、父连接
相位/容量和发布前复核；translate 模型核对 RF start 未变。该实验不声明新能力，不能
作为 5ms/1440B stereo、30ms 时延、已校准同步或标准完整执行通过。

## 实现与所有权

- `core/audio_iob_collect.c` 从接受 wire、G counter 和真实时钟样本算不可变窗口，
  当前及随后最多两组搜索；开口严格、截止包含。超过当前合法窗口返回 TIMEOUT，
  不把该 SDU 悄悄改派下一组。失败不发布部分输出。
- `platform/ws63_service_timing.c` 是通道拥有的固定工作区，busy guard/代次隔离；
  无载荷池、无新 credit。读取真实原生 counter 和 fresh LLCP/task clock，不能假设
  原生 head 总在已发生的组，所以源初选按实际绝对 due 选择，而不是机械 head+1。
- `ws63_native_tx_submit_window` 在既有 IRQ 排除/安全/所有权内复制完整单 PDU，
  复制后与实际 QUEUED 发布后均复核同一窗口。失败在底层尚未观察节点前撤回；
  不欠 accepted/completion/credit。保留原 generated/deadline/ticket 和结果语义。
- `ws63_service_channel` 用真实 accepted instant+counter 映射 RX 的 r1，复用既有
  12 槽装配池，任务 `poll_timed` 交付；查询最早 r1 参与 endpoint 绝对定时器仲裁。
  STOP/故障继续原生静止及资源清理，没有 ISR 应用回调或新逐帧堆分配。
- 默认没有 `WS63_AUDIO_PCM_SERVICE_TIMING`，仍为 A=R=0、旧 FIFO、旧相位与 LOCAL RX。
  定时实验仅构建选中；其他 A/R、不匹配配置、分片/多 SDU 仍显式拒绝。

## 观测不能混作一层

前四个 TX 的 SERVICE_T_CAPTURE/REFERENCE/WINDOW、TX_ACCEPT、TX_COLLECT、TX_STARTUP
按 native owner、公开 stream generation、ticket 和实际 wire counter 关联。
origin 单独 kind=1，不用之后的诊断查询覆盖初次源 origin。

RX_TASK_WINDOW 是实际用于装配的条件转换；RX_R1_SAMPLE 是装配任务进入其私有 Host
交付回调前的读数，**不是公开应用回调的精确入口，也不是数字消费或跨端时延**。
既有 SAMPLE 是公开应用接收并校验后的本地读数，按 stream+SDU 序号另行关联；
其 CRC/内容由原 PCM 观察器独立验证。RX fence epoch 与 OPEN epoch 分开，不能碰巧
同为 1 就当作相同语义。只输出固定少量元数据，静止后打印，不逐帧打印 PCM。

`service_timing_evidence.py` 独立从原始 capture/reference 重算窗口和严格接受边界，
核对实际编程 counter、源绝对计划、Host r1 及后续正式回调读数；同时保留 rejection、
late/incomplete/clock error。结果 `full_acceptance=false`。旧 control FAIL、TX
UNCONFIRMED、正式回调/按时消费/资源退休分别报告，不能用窄观察修改总验收。

## 软件验证与复现

- ASan+UBSan：`host-service-timing-20261104-r5` 200/200；
  `host-service-timing-pool-20261104-r3` 201/201。原生窗口边界、发布后过期撤回、
  stale/代次/回绕、真实服务 OPEN/START/定时持有/查询、时钟失败均有模型。
  厂商时钟/EM/RF 为模型边界，不算硬件验收。
- Python 工具：`service-timing-tools-20261104-r2.log` 135 项通过；六份旧硬件 JSON
  重放完全相同，见 `service-timing-legacy-replays-20261104-r2.json`。
- SDK node1 `build-service-timing-node1-20261104-r4`：414/414 哈希；
  node2 `build-service-timing-node2-20261104-r1`：416/416；
  不启用新模式基线 `build-service-timing-baseline-node1-20261104-r1`：473/473。
  第一端 r1/r2/r3 被旧 marker/直接调用路径审计拒绝的产物原样保留，未烧录；
  修正为显式新策略检查，并额外验证新模块真实调用边，而非跳过检查。
- node1 signed SHA256 `8469fb4283c1696e8f5fc8bcd465c4e26bbe0575b914a4c38dc13c6fbee68214`；
  node2 `934739167d5854fb85fa90c39c0817da6012ec5e04891a0e725f745c8bc8d653`。
- 静态 SRAM 输入127578B、可写127550B，排除厂商/堆/任务栈/EM/对齐填充；
  非 SRAM code/RO node1 156256B、node2 156386B，不能混作 RAM。
  OPEN2720B、构造2880B；native publication96B/channel304B，copy112B/channel320B。
  collect select224→at272 仍有深层投影调用，入口帧不能当完整峰值。
  `stack-service-timing-node1/2-20261104-r1` 保留真实调用地址、额外 SP 调整、
  tail frame、compiler `.su` 与未知 ROM/dispatch/IRQ 开销；硬件水位待测。

上述路径均在 `artifacts/ws63-audio/`，源码提交收据见
`service-timing-evidence-20261104-r1/`。两板测试在软件提交后另行记录，不挪用前轮。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_phy_evidence test_pcm_observation_evidence test_rx_identity_evidence test_tx_acceptance_evidence test_service_timing_evidence test_stack_audit
```

SDK 普通正式 PCM 构建命令及依赖不变，完整候选选项在两份 manifest 中，新增：
`--pcm-service-timing --pcm-tx-checked-copy --pcm-1440-first-margin-ticks 1`。
仅 single3s/checked-copy/secure/PSK4M/1440/session 准入，禁 fault/reuse/GPIO fixture。
构建仅写 artifacts，不烧录；`control_campaign.py` 会 nRESET/自动运行，只有在两板
空闲及选择性本地提交之后执行。离线 `phy_evidence.py RUN > NEW.json` 只读原始
campaign/UART，新增 service_timing_pair_observed，不覆盖 control-result。

下一阶段仍需：两角色真实条件定时与回收、时钟误差及外部测量、多 SDU/flush/RX
服务、业务初选器生产接入与正常协议更新/回退；安全/异常恢复/SLE/长测和原 M0～M5
门槛不放宽。
