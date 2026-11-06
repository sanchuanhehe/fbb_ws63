# Controller 原生时钟接入 TX/RX 投影 v1

2026-11-06，前序f857d80a，goal ACTIVE。复用7b6049de已实现的ISR副本和两角色查询覆盖
证据，而非重建时隙计算器。新增默认关闭的`--pcm-controller-clock-use`，要求原
`--pcm-controller-clock-capture`；清单声明capture2/provider1，scope version2/execute1。
execute只表示**用于数据面时钟投影**，不是业务AUTO授权或物理时延证明。

## 实际改变与保留边界

`ws63_service_timing_submit/project`仅通过`controller_observe`取父连接所属副本，成功后
复制到执行工作区。TX继续用同一`audio_iob_collect_select`及实际current_group选择窗口，
RX继续用同一`audio_radio_task_project`计算已接受协议目标的条件投影。失败返回原结果，
不更新执行时钟或RX投影、不调用旧Host读钟、不重试SDU/换组。具体原因来自同一次getter。

沿用既有owner/live/父代次、**完全相同的当前ACB参考序号**、capture span≤1000μs、
getter处age≤15000μs及参考≤100ms检查。它们是工程准入门槛，不是标准容差、物理误差
或未来时延上界；之后的选择/提交仍须各自检查时间及原生资源，不能把getter通过当发送成功。

初始源origin、原生构造/发布保护和每次boot最多两个控制诊断CLOCK_TASK仍用旧入口。
源origin确定后仍按绝对origin+k×P生成，未跟随新样本移动源时间轴。没有宣称所有Host
读钟都已删除，也没有改变电源/强制唤醒。正常运行的**TX/RX投影路径**不再发读钟请求。
同一原生gle_isr读钟仍执行恰一次，原生ROM等待的未知上界保持；没有新的ISR应用逻辑。

标准线上PCM、LLCP/SSAP参数、A/R/FT/G/P、父连接占用、时隙、MIC、队列/credit、
周期交付r1、本地2ms门槛、60ms接收基线和数字播放策略均未调整。
本地投影的数值会随实际采样来源改变，因此新旧分布需注明provider版本；不能称为
通过移动协议r1消除迟到。协议目标tick、投影区间、本地执行target与实际回调仍分开。

旧3ms source job声明已被硬件223次overrun否定，本候选不把它重新写成有效上界。
业务planner的物理/Host/时钟证明仍UNKNOWN/execute0；不拿短测max作为最坏保证。
后续仍须修复持续源/组身份、Host等待、原生RX、正常更新/回退及恢复等工程缺口。

## 时间合同及来源证明

`audio_radio_task_sample`的字段布局不变：before/after包围**实际coarse读取**，现在可来自
ISR并早于当前生成或Host RX入口。名字中的task不是采样上下文保证。
remote仍由该点和其冻结的ACB参考投影得到，不是Host到达、源生成或r1。
RX转换使用getter的实际query now进行样本有效性检查，不把旧after伪装为当前处理时刻。
`audio_rx_info.reference_us`仍只允许映射后的源生成时刻；本配置LOCAL/reference0不变。
rate0/association0/read1仍是明确条件模型，不是已验证物理界；CALIBRATED/AUTO不因此启用。

新增有界私有元数据，随**已保留的实际选择/RX身份**复制，不依赖最早4次查询刚好成功：

- `SERVICE_T_CONTROLLER`：kind0，parent/stream/token=TX ticket；对应同slot的
  SERVICE_T_CAPTURE/REFERENCE/WINDOW，保留实际使用点的copy序号、当前参考及query now。
- `RX_CONTROLLER_CLOCK`：kind1，parent/stream/token=原生OPEN epoch；对应同slot的
  RX_IDENTITY、RX_TASK_CAPTURE/REFERENCE/WINDOW。OPEN epoch与装配器rx_epoch不能混用。
- 原`CONTROLLER_CLOCK_POINT kind2`仍保存TX拒绝时同一次副本；CLOCK-stage失败区分
  getter原因，SELECT/PUBLISH失败仍保持独立，不能将getter成功当SDU救回。

getter处now属于本机TCXO域，是准入快照，不是函数返回/生成/提交/正式回调时刻。
SOURCE参考事件时刻仍来自原生事件，observed_us仅记录参考的观测年龄。
只有匹配新清单版本，分析器才接受异步pair早于Host；还必须核对parent/stream/OPEN或
票据、copy序号、当前参考、原始coarse/参考、age/span、query先后和完整投影算术。
旧模式继续要求task读钟的旧时间先后。缺失新stamp、参考改变、错误token及旧/新模式
混配均失败，不靠放宽旧解析器通过。getter失败不伪造SERVICE_CLOCK_FAILURE的原始寄存器，
其旧schema可以保留未采样UNKNOWN，同时新Controller元数据给出已知本地原因。

私有结构扩展通过所有组件源的统一编译开关启用，非公开/线上ABI改变。ISR仍固定2个
binding；新增576B SRAM输入为保留样本的来源证明，无新增PCM队列、逐帧分配或回调。
Host/ISR栈分开审计，回调仍任务上下文。查询计数跨parent生命周期，逐条另存实际流代次。

## 验证与重现

软件模型242/242、1440B池243/243 ASan+UBSan通过；新真实service_timing模型验证
异步时间、双向选择、无Host请求/回退、无credit绕过、失败输出不变和保留旧origin。
工具及反例141项通过，覆盖新来源join、拒绝与参数版本、返回PC/ROM单次调用、无直接
旧读钟路径及错误/缺失/过期证明。主机测试不是硬件验收。

两ON：`build-controller-provider-node1/node2-20261106-r1`，签名SHA-256：

- `7c455e8b1555650c53f7e0c4125dbd4a7d1a1e56d0d1ebafd15ee82d4e5a7d4c`
- `3047b3bfc08c352d8501a11f0919dc53978b67fe8bd1d504c38ffc3021fbffc1`

最终ELF同时证明gle_isr返回PC=函数+24、wrapper比较同一ra、恰一次ROM136576调用，
TX/RX→controller_observe→getter，所选数据面函数无旧task_clock/latch/continue调用，
初始origin入口仍在。该审计是选定调用边及literal证据，不是全CFG/ROM/WCET证明。

`stack-controller-provider-node1/node2-20261106-r1`：组件SRAM输入152121/RW152093B，
非SRAM代码/RO200154/200276B，非全机内存总账；OPEN2720/构造2880不变。
所选TX取钟368/RX取钟528/RX投影512B，native复制112B，未知跳板/ROM/上下文仍排除，
entry sum不当峰值。8KiB/≤7KiB工程门槛保持，软件提交时本候选硬件水位尚未测。

`build-controller-provider-observe-node1/node2-20261106-r1`关闭USE保留capture1观测，
签名逐字节等于7b6049de两份已测观测固件（5138bc90…1756、e7737f6c…548b）。
这是接管开关的对照，不冒充本轮普通SLE全回归。两个模型与四构建263份C/H一致，四个
旧硬件PHY对象及上轮Controller观测对象重放不变。精确结果见
`controller-provider-software-proof-20261106-r1.json`，失败工具夹具保留r2输出。

Python3、FP105 SDK、CMake/clang/ASan依赖与已有工具一致。普通工具只读既有输入并写
新artifacts路径；serial_flash会应用区烧录/nRESET，control_campaign会复位/运行。
完整SDK参数在各driver-command.json，无依赖临时脚本的正式构建入口。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_controller_clock_evidence test_rx_identity_evidence test_service_timing_evidence test_wake_budget_evidence test_pcm_profile test_stack_audit
python3 tools/ws63_audio/controller_clock_evidence.py BUILD --build --provider --output artifacts/ws63-audio/NEW-link.json
python3 tools/ws63_audio/controller_clock_evidence.py RUN --provider --output artifacts/ws63-audio/NEW-clock.json
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

本软件提交前未烧录，设备仍G301/T305上轮7b6049de，正常静止且资源已退休。
下一步先60s实际源/100s观察、正常资源退出后交换G/T物理板映射；并非穷举应用角色交叉。
验证选窗/原生下交、正式内容/消费、CLOCK/SELECT、Host派发和RX错误，保留原FAIL。
Cache MISS/负路径的模型结果不冒充硬件故障覆盖。若新来源与初始轴/窗口不一致，保存
实际协议目标、点、组身份和源时刻，不回退旧读钟、挪r1或改2ms掩盖失败。
随后才闭合可靠预算及业务选择/正常更新，恢复、安全、SLE和1h/24h仍待验收。
源码/工具/说明与原始模型/构建冻结到controller-provider-evidence-20261106-r1，receipt记录
本地源码提交；本小里程碑不能关闭M0～M5或stereo5ms/30ms目标。
