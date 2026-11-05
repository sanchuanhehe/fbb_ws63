# 迟到窗口中的任务切换时间线

2026-11-05，接续 `02c57595ee4e85792e6448a7ec41b1cc51151291`，当前 goal ACTIVE。
该小里程碑为P0/P1真实响应预算收集执行依据，不宣称完整预算、AUTO或M0～M5通过。

## 已验证事实与本次选择

[kernel-response-context.md](kernel-response-context.md)保留8a727155三轮原始失败。
三份SWT头指向Wi-Fi FRW timer，但另两次被打断入口是Idle。后者分别有
notify返回→wait返回采样1393us，及wait返回采样→enqueue1438us；不能只归为SWT callback。
桥接循环实际只有kick/wait，没有额外相对sleep。wait-return采样还在IRQ保护内，之后的
restore/调度/真正函数返回尚未被单独测量。下一步应识别这些窗口中被选择的任务，并
与IRQ路径区分，而不是修改优先级、缓存或原2ms期限。

已有ROM计时器审计复用 `timer-packed-audit-20261101-r1`、`audit_timer.py`及
`deadline-wake.txt`。它核实本机index1有六个20B槽、回调前清run和实际打包补丁；共享
客户端回调/再运行循环仍无完整WCET。普通SDK timer.c的cycle布局与实际ROM不同，
没有拿泛型源码布局读设备，也没有重新开始已完成的整套ROM分析。

## 隔离实现与所有权

显式 `--pcm-schedule-trace` 要求既有kernel-context/relay/r1/source链；默认关闭。
本机 `LOS_TaskSwitchHookReg(void (*)(uint32_t,uint32_t))` 只有单槽，直接写
`g_pfnUsrTskSwitchHook`。当前ELF `OsTaskSwitchCheck`在栈检查后传**旧、新task ID**，
不是TCB指针，且在 `ArchTaskSchedule` 前调用。源/ELF一起审核，不能用不同内核头文件的
LosTaskCB大小代替实际108B stride、tid+20/priority+6/entry+24。

`platform/ws63_schedule_trace.c`：

- 正常native-work configure才尝试安装，IRQ保护下仅接受空槽；已有其它owner返回BUSY，
  原work配置和队列语义保持，诊断scope如实失败。实际启用与卸载次数、lost和错误均记录。
- hook只做固定TCXO读取、两份有界task identity读取及一条32B metadata发布。
  不读名字/栈/参数载荷，不做堆、队列、timer或应用调用；不设置task priority。
  使用模块拥有、IRQ保护和busy拒绝重入的scratch，不是无保护global临时对象。
- 固定16项滚动ring，sequence单调；首次4份R1失败复制至固定冻结槽，含parent/stream/
  RX epoch/ordinal/due/observed及捕获夹测。唯一handle不复用，返回的只读借用不会被
  后续安装、滚动写或父连接更新覆盖；满后报资源不足并计omitted。
- 旧TCB已删除/不合法则身份为unknown，不从复用task ID猜入口。新task不合法、时钟回退、
  重入、计数饱和都保留错误；不将缺事件补成完整时间线。
- 只卸载当前仍为本模块的hook，永不清除其他owner。静止后输出前先结束观测，另有
  work-stop清理兜底。内存为静态永久生命期，不会释放仍可能引用的槽。
- ISR/调度hook不打印。任务在原R1冷报告位置输出最多4×16行，标准PCM载荷保持。

getter `ws63_kernel_task_read`复用同一已核实内核布局，但不要求ID是current任务；这是
scheduler在旧/新任务转换前读两份身份所需的边界，不是通用跨版本内核API。

## 证据语义

`kernel_context_evidence.py`复用原R1 owner/计数/时刻检查，增加paired v1 manifest、
hook启停、唯一冻结集合、连续sequence/任务链、同一R1目标和捕获成本对账。只把
`[due, observed]`与切换stamp区间相交；若最旧项晚于due，明确报告缺失前缀。
空失败集合仍需真实安装/卸载计数，标为未触发，不把缺行当零失败。

**stamp在实际架构切换前**；两个stamp间包含IRQ、调度及上下文开销。`selected_tid`表示
内核当时选择的任务，不等于该任务执行了全部间隔，也不是某个callback的完整时长。
后续应结合原timer/relay/Host点和实际IRQ边界作定位。完整性通过不授予SERVICE、ALL、
资源租约、物理clock或AUTO执行权；旧控制/PCM/runtime失败保持独立。

## 软件验证和预算分账

- `host-schedule-trace-20261105-r2`默认218/218，pool版219/219 ASan+UBSan通过。
  覆盖外部hook保留、重复安装、滚动/冻结、错误clock/身份/重入、handle不污染旧代次、
  容量耗尽、失去owner时不卸载别人，以及真实native-work对诊断失败的边界。
- 293项evidence工具、36项profile、11项stack通过；kernel证据组为12项，新增完整/截短
  时间窗、错误epoch/owner/sequence/chain、重复/缺行、未触发和严格paired版本反例。
- 两SDK `build-schedule-trace-node{1,2}-20261105-r1`通过，各241个C/H与工作区逐字节一致，
  manifest510/449项匹配。原17项kernel ABI及新增12项hook/call审核通过；包括实际global
  load/store、旧/新ID参数寄存器与tail、两次identity/clock、configure/stop/failure/report调用。
  这些是selected FUNC/call证据；空槽与生命期还由真实C模型核对，不是完整CFG证明。
- signed SHA-256：node1 `b0cf074e5f98db494f2d509224b71c4534af56b62ac46ac1d7bf231e52252a38`；
  node2 `3de679174b664ff80b2d69519e596a6da0ffe650e4ebc5cf8e18ef9410c21e5d`。
- 音频组件SRAM输入143095B、RW143067B，比8a727155增加2968B。非SRAM代码/只读
  179812/179946B；不含全机padding、堆、任务栈、厂商栈或Controller EM。
- OPEN selected2720B、构造2880B保持。kernel间接调用前沿48B与observer identity前沿
  80B分开记录，不能机械相加；R1 freeze selected144B、quiet report selected192B。
  hook自身80B、identity getter0B、freeze80B、report176B为当前指令入口保留量，不是含
  ROM clock、异常保存和所有任务上下文的完整峰值。诊断可能扰动任务/IRQ时间，硬件耗时另记。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_kernel_context_evidence.py
# 既有完整3s/kernel-context构建命令追加 --pcm-schedule-trace
python3 tools/ws63_audio/kernel_context_evidence.py RUN
```

上述读取/模型命令不访问设备；烧录/复位由单独的serial_flash/control_campaign执行。
软件索引与完整构建命令见 `artifacts/ws63-audio/schedule-trace-evidence-20261105-r1/`，
receipt记录精确源码commit。软件提交时硬件未执行；随后必须观察实际被选择任务、IRQ/
恢复执行区间、仪器成本、正式PCM和回收，不能用模型/构建完成本goal。

## 88ea3de7 组合候选首次硬件执行

实际烧录的是88ea3de7跨组资源候选，包含8e06e7be观测器实现；不是上文旧软件镜像
的同一次烧录。两端signed SHA、3s源/45s观察、正常释放、正式PCM缺失/补零和所有失败
见 `cross-group-resource-budget.md` 硬件表。无线14/13、A8/R6、60ms及原2ms期限未改。
两物理映射的原始/独立报告位于 `control-cross-group-budget-g305-20261105-r1`、
`control-cross-group-budget-g301-20261105-r1`，冻结于同名hardware evidence目录。

四端observer均成功独占空hook一次并卸载自身一次，共58115次seen/calls，无非法task、
clock/reentry/saturation/lost/omitted；最多一次hook夹测28us。两个G各冻结2份真实失败，
捕获各14us；两个T没有失败，明确failure_exercised=false，不当成恢复或未来界证明。
独立工具全部通过元数据完整性，四个冻结的最早stamp均早于due，未观察前缀0。

下表为同一失败的[due,observed]内，**pre-switch stamp之间被选择任务区间的总和**，
含IRQ/调度/上下文和观测器成本；不是纯任务CPU或某callback完整时长，不作因果归因。

| 物理端/G group | 总窗口us | Host schedule_loop | bt_thread_handle | relay audio_task | SWT | FRW | Idle | 未解析入口 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G305/284 | 2005 | 1343 | 203 | 125 | 94 | 240 | 0 | 0 |
| G305/316 | 2162 | 1771 | 112 | 177 | 37 | 0 | 0 | 65 |
| G301/148 | 2033 | 267 | 459 | 847 | 0 | 0 | 460 | 0 |
| G301/313 | 2001 | 1763 | 107 | 131 | 0 | 0 | 0 | 0 |

本固件明确读到Host tid15/prio11、relay14/25、bt_thread_handle6/1、FRW16/4、SWT1/0。
这不是旧固件task18/5身份的追认；未解析入口保持UNKNOWN，不用其它版本符号猜测。

group284精确同due：timer迟435us，fire→enqueue145us，enqueue→Host76us，Host→失败
1349us，总2005us。group148同due：33＋621＋1177＋202=2033us。两者并非同一种
迟到分区。group316/313冻结的最近timer属于其它due，分解相应项保持null；上一Host
post分别跨due1256/1292us，是重叠占用见证，不能再加到总窗口上。

四次enqueue_end尚为0：relay在enqueue开始后可被更高优先级Host抢占，不能用缺少return
采样声称完整enqueue耗时或把整个区间都归到mutex。实际时间线证实Host与其它任务交错，
仅观察被打断SWT头或Idle无法解释全部响应。下一步继续真实Host工作/IRQ返回/旧post/唤醒
和截止时间仲裁预算，不盲升relay优先级或扩大2ms期限。没有因此授予SERVICE、资源上界、
clock或AUTO证明，原PCM失败及完整goal继续ACTIVE。
