# EventRead 返回边界与当前候选的切换观测

2026-11-06，基于 `e79144e8a7301e218cff76128d7d2ffe4c320c13` 的实际固件源码。
本记录接续 `channel-delivery-checkpoints.md` 的4次 T301 迟入 Host，不重复旧观测器实现。
goal/M0～M5、stereo5ms/≤30ms/AUTO继续ACTIVE；当前候选仍1440B/10ms mono、60ms缓存、
100ms期限、2ms本地门槛。没有修改优先级、EventRead行为、无线或播放时间轴。

## 精确内核边界

对 `build-channel-due-node1-20261106-r2` 的 ELF FUNC 边界重新提取：
`LOS_EventRead` 0x24bff8/262B、`OsEventWrite.part.5` 0x24bf1e/156B、
`ws63_native_work_wait` 0x27acae/198B、`audio_entry` 0x255f16/68B。
没有把函数之后的数据反汇编纳入调用关系；指令/ELF哈希在
`relay-event-boundary-20261106-r1/selected.json`，源/头哈希在同目录 inputs.json。

- 实际调用 mask=1、mode=3（OR|CLR）、timeout=1个内核tick。
  最终wait映射以 raw `0x02001c01` 进入 AUDIO_E_TIMEOUT(-8)；本机内核源/头一致。
  behavioral fake 的超时常量不承担目标ABI证明，不能据其数字解释设备。
- EventRead 在 `OsSchedWait` 返回后，若任务状态 bit6 为 TIMEOUT，清该状态并选定超时
  返回值；该分支不再次 poll event ID。正常唤醒分支才再次读/清事件位。
- 选定结果之后先 `ArchIntRestore`，再执行函数尾声返回调用者。调用者保存返回值后
  才再次关中断并采 wait_return。因此外围采样包含中断恢复、调度及抢占窗口。
- EventWrite 先保留事件位，再按实际等待列表唤醒；若等待已因超时撤出，后来的事件
  不会把已经选定的超时返回值改为成功。它仍可能留给下一次read。

所以“notify时间位于外部wait_begin/wait_return之间而wait返回-8”不自动证明丢事件、
错误清位或该通知唤醒了本次等待。四个旧样本的 ordered_partition=false 保持。
当前普通relay不论成功还是超时都会继续kick；仅改返回分类不会消除已经发生的等待。
本轮未为正在使用的内核tick时长建立最终链接/运行证明，不把模板/生成配置或旧注释中
的1ms、10ms直接代入上述区间。固定的是1 tick调用，不是已认证响应上界。

## 复用已有 observer，单映射60秒源

仅在该源码的原完整构建命令追加 `--pcm-schedule-trace`，没有新增探针或hook所有权规则。
两 SDK、原 ABI/空槽/调用审核通过，55项相关工具测试通过；两份263个C/H与 e791 源码核对。
node1 signed SHA256 `c6b9872037814e0ece1898601b922fff8717594cdd3940b48343f09f3a892acd`；
node2 `509934174f3149562a0244903cee8cb9b4c5d9998ab02b9643fc5efca7fabe85`。
两次烧录/reset exit0、哈希逐一匹配，G305/T301，源跨度59990142/60029021μs，观察
100.031505s。实验开始后未中断、重新烧录或改固件；并行开发的RX派发候选不在这两份镜像中。

| 端点 | 正式RX / 有效消费 | native RX错误描述符 | 完整帧Host late | 补零 | 正式回调≥本地2ms | source job max/超旧3ms |
|---|---|---:|---:|---:|---:|---|
|G305|5872/5867|45|83|128|637|3233μs/14|
|T301|5946/5942|54|0|54|60|5907μs/52|

正式内容错误/重复/乱序/公开与原生overflow/ISR应用回调0；12004个TX提交、装载、退休、
取回对账，仍UNCONFIRMED。正常TERM/ACK及资源归零，credit2，fault/owner_fault0，
已报告Host峰3400/8192、overflow0。原control FAIL/exit1保留。
本轮仅一个G/T映射，不借用其它版本角色交换、恢复/SLE或长测验收。

两个hook各安装和卸载一次；calls/seen=141297/171188，invalid/clock/reentry/saturated/
lost/omitted均0。hook夹测max31/30μs，freeze max15/0μs。成本发生在频繁任务切换路径，
不能当无扰动观察，或把max当所有路径成本/纯CPU时间；没有按次数乘max宣称实耗。

G305保留四个窗口如下。区间按pre-switch stamp关联的“被选择任务”相加，包含IRQ、
调度、上下文及观测开销；不是对应任务实际CPU或callback时长，更不是归因证明。

| group | Host | 蓝牙线程 | SWT | FRW | TCP/IP | 未解析 | 缺失前缀 |
|---|---:|---:|---:|---:|---:|---:|---:|
|101|1347|222|126|230|248|35|0|
|147|1649|542|0|0|0|0|0|
|151|1235|125|113|482|133|84|117|
|247|1777|396|0|0|0|0|0|

单位μs，group151缺失前缀保持UNKNOWN；T301没有失败冻结，明确未触发。
数据不支持只由FRW解释所有迟到，也不能拿本轮窗口解释旧非观测固件的四个 T301 样本。
相比无hook候选，本轮G迟派发变多；不是受控交替A/B，不能只归因观测成本，也不能把
该镜像晋升为性能基线。observer默认关闭继续保留。

原始/独立证据：`control-channel-schedule-g305-20261106-r1` 及同前缀 phy/runtime-budget/
kernel-context/periodic-causes/runtime-time JSON；紧凑窗口汇总
`channel-schedule-intervals-20261106-r1.json`。构建参数在各 driver-command.json；
所有读取与分析不操作设备，serial_flash/control_campaign才会烧录/复位/运行。
硬件索引 `relay-event-boundary-evidence-20261106-r1/index.json` 与receipt关联本记录提交。

接续改进以正常公开RX链为重点：已有非观测记录的周期层至正式回调还有数百微秒到
约1.2ms保留间隔，先测试任务上下文立即派发已准入RX能否减少后续轮询等待，保留相同
会话/安全/STOP及过期检查、正常完整poll、旧候选和失败。此处不提前宣称新实现支持、
WCET、物理误差界或端到端时延。Host入场前等待、底层RX错误和可靠业务预算仍需独立解决。
