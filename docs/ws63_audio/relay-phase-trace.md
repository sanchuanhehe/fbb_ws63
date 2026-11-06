# 当前PCM候选的桥接等待与调度分段

2026-11-06，接续4642942542ec4362434f5d6257f99b0f595b5b2d；完整goal ACTIVE。
本阶段继续M0～M5及批准4MHz/stereo5ms/AUTO/≤30ms，不宣称已支持/验收。当前隔离
候选仍加密1440B/10ms mono、60ms缓存/100ms期限、原2ms本地门槛及control_due1。

## 已有证据决定本阶段动作

e3a9ad80两有效映射已证明检查点实际执行，但完整Host迟派发24、原生错误描述符81、
正式回调超本地target+2ms345，仍失败。T301 group3435同token的timer在target+25us，
fire→enqueue_begin1601us、enqueue→Host131us、Host→失败301us。此时冻结wait_result
为TIMEOUT，wait返回**采样点**晚于fire；不能推断通知丢失或某个task/callback占满区间。

`schedule-response-trace.md`已有实现及88ea3de7短3s两映射结果：不同失败有Host、
relay、FRW、SWT、Idle交错；不能只看SWT头或Idle就定因。原机制不重建。本次只将
既有空槽独占的16项滚动ring接到**当前60s候选**，覆盖已有T端长等待的新证据，
不重烧旧3s固件，不提前提高relay25/Host11优先级，也不扩大2ms/缓存。

## 正常与实验构建契约

生产C/H与e3a9ad80相同；仅新增CMake组合主机模型和离线分析。本实验使用原有
`--pcm-schedule-trace`开关，要求kernel-context/relay/r1/source；构建两个节点必须串行。
完整当前参数（node2只改name及control-node）：

```sh
python3 tools/ws63_audio/build_audio.py NEW_NODE1 --control-node 1 \
  --service-db --service-properties --service-config --service-channel \
  --pcm-session --pcm-secure --pcm-psk4m --pcm-1440-pool --pcm-1440-session \
  --pcm-1440-first-margin-ticks 1 --parent-fresh-pair --pcm-layout-capture \
  --pcm-tx-align4 --pcm-tx-checked-copy --pcm-service-timing --pcm-source-budget \
  --pcm-source-jobs --pcm-r1-failures --pcm-relay-budget --pcm-kernel-context \
  --pcm-due-service --pcm-due-service-stage entry --pcm-due-priority \
  --pcm-due-after-source --startup-policy ready-gate --iob-open-lead-events 20 \
  --parent-timeout-ms 2000 --pcm-duration-ms 60000 --pcm-receive-budget \
  --pcm-post-phases --pcm-due-before-source --pcm-clock-failure-capture \
  --pcm-controller-clock-capture --pcm-controller-clock-use --pcm-channel-due \
  --pcm-rx-task-dispatch --pcm-host-stages --pcm-crypto-identity-cache \
  --pcm-due-guard-trace --pcm-control-due --pcm-schedule-trace
```

Host policy2/sites24、control_due1及schedule_trace1严格成对。原独占/卸载自己hook、
滚动/冻结最多4次、旧/新task ID及本机TCB布局检查全部复用。没有新队列、任务、
优先级、应用ISR、无线/PCM/同步参数或credit更改。已有hook非空则报告BUSY且不覆盖；
正常work保持原流程，不能将观测失败隐藏成无故障/安全通过。两TCXO/hook和最多
16条复制有扰动，必须保留max_hook/max_capture和未观测前缀，不当原固件无扰动证据。

## 离线分段语义

`kernel_context_evidence.py`复用原真实ELF、R1/relay/schedule解析，追加
`relay_schedule` v1：先验证现有owner/epoch/ordinal、post、handle和同token/due，再将
同一冻结ring的pre-switch区间裁切到各局部TCXO采样窗。并未直接相减两端时钟。

- target→fire、fire→enqueue只在同代次、token和due均相符时提供；其它最近timer不替代。
- fire→notify_return和notify_return→wait_sample须有真实同次括号；wait_begin要早于
  fire、wait_sample要在notify之后且在本post enqueue之前，否则UNKNOWN。
- wait_sample→enqueue、enqueue→Host、Host→失败使用实际同post元数据；没有Host
  entry、已入队在fire之前等情况不强行排序。TIMEOUT不证明notify丢失。
- wait_sample仍在wait()内部、IRQ restore之前，不把它改名为函数已经返回。
- named windows重叠（fire→enqueue包含若干细窗），不能全部相加为预算。选择某任务
  的区间包含IRQ、上下文和观测开销，不是纯CPU、callback完整时间或同通知唤醒因果。
- ring最早项晚于窗口起点时报告PARTIAL/UNKNOWN和unobserved_us，不外推丢失前缀，
  不用相邻记录猜任务/同一SDU。无失败标未覆盖，不算未来响应上界。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_schedule_evidence test_kernel_context_evidence
python3 tools/ws63_audio/kernel_context_evidence.py EXISTING_RUN > NEW_REPORT.json
```

新组合模型复用真实native-work/source/Host阶段测试及原legacy生命周期断言，同时
验证可选schedule observer BUSY/STALE不越权改变工作/卸载外部owner。原独立真实ring
模型继续覆盖成功安装、滚动/冻结、handle及错误时钟；组合模型不是实机调度证明。
新离线反例覆盖完整、截短、已经入队、异due、TIMEOUT、错误post/owner、无失败。
262项普通池模型及251项工具已通过；旧cross-group G305/G301轨迹按新分段重放完整性
通过，原始输出/旧结论保留，新报告为relay-schedule-historical-*-20261106-r1.json。
它们的旧code/3s源不能替代当前候选的实测，固件尚需构建及两映射执行。

## 烧录前软件证据

最终普通池262/262、1440池263/263 ASan+UBSan，工具251项通过。两SDK、两模型的268个
C/H及host/component CMake一致；与e3a9ad80两个已测镜像的C/H、component.cmake完全
相同，只有主机测试CMake增加组合目标。没有修改生产调度/队列实现来制造更短等待。
两轮旧kernel/schedule真实轨迹重放通过，新分段只丰富解释；两个最新PCM PHY重放不变。
`artifacts/ws63-audio/relay-schedule-software-proof-20261106-r1.json`保存精确验证与哈希。

签名固件：

- node1 `build-relay-schedule-node1-20261106-r1`：
  `528a84c5bb25085db3206e69a10f41c2224a72db36aa15d779cf0cfdcec2e372`。
- node2 `build-relay-schedule-node2-20261106-r1`：
  `816730f067ff77643b94f231805eef57e8f44c23ac5503e879eb34b724100ac9`。

实际kernel17项、schedule12项及原control_due/guard调用审核通过；旧/新task ID参数、
global hook登记/空槽/清理调用、freeze/quiet借用均按同版ELF核对。声明profile成对
版本不是只看有个符号。已有observer失败不影响正常work的边界另由组合模型覆盖。

组件SRAM输入156261/RW156233B，较e3a9ad80+2968B；code/RO206277/206415B另账，
不含厂商、padding、动态资源、任务/IRQ栈或Controller EM，不是整机预算。
所选OPEN2736B保留；hook80B、freeze80B、receive_failures80B、r1_report112B均为
指令入口保留，不能顺序机械相加为整条峰值。未知ROM/间接调用/上下文另列。
`stack-relay-schedule-node{1,2}-20261106-r1`保存独立实际ELF审计。

固件/构建/模型/工具/旧重放和正式配置冻结到
`artifacts/ws63-audio/relay-schedule-evidence-20261106-r1/index.json`及commit receipt。
软件阶段尚未部署；当前实际安装e3a9ad80 G301/T305已正常停止。后续必须先匹配每块
J-Link镜像/BOOT，再各记录源实际跨度、正式PCM、原生错误、Host迟到、回收与观测扰动。
保持M0～M5、安全/SLE/正常更新/AUTO/校准E2E及长测未完成，不以分析完整性授予成功。
