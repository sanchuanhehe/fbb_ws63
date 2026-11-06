# 同一次 Host 调用的阶段历史与周期交付预算

2026-11-07，接续98e5f430。完整 WS63 PCM goal ACTIVE，M0～M5和已批准的
4MHz/AUTO/stereo5ms/1440B/≤30ms目标未完成。复用delivery-time-contract.md、
receive-budget-timeline.md及late-complete-policy.md；不重复建立时间合同、播放轴或时隙计算器。
原10ms/320B、60ms/100ms、r40/16B/宽窗口及当前隔离候选继续保留。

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
