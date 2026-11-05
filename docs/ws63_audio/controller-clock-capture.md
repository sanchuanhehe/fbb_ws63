# 原生 Controller 时钟副本：隔离观测 v1

2026-11-06，前序 d3542ca5。goal ACTIVE；M0～M5、已批准的 stereo5ms/1440B/
4MHz/AUTO/≤30ms目标继续有效。此小里程碑只验证接入边界及时间副本可用性，
**不替换**现有TX选窗、RX投影、源初始轴、周期交付或数字播放策略。

## 证据与缺口

ROM、libbgtp哈希及此前反例保留在 `clock-readout.md`。a0899e64两角色硬件中，
T301的4条保留采样在独立最终读后仍同票据SELECT拒绝；ready==final，未支持“少一次最终
读取导致这4条异常”的解释。不能再靠移动源/r1或延长容差掩盖它。Host临时发起的radio
latch可用性、采样边界、持续组身份/相位仍需分别核实；live ACB不证明任意Host时刻适合读钟。

只读检查原最终ELF确认：`gle_isr()`入口已有一次`dts_gle_read_cur_clock()`，其返回值
之后传入原中断队列回调。原生回调的其他`event_info`仍是指针，不能拿它当这个数值。
旧ELF中调用为 gle_isr+0x14，下一指令为+0x18；`jal16`在这里占4B，不能按名字当2B。
只对该原生直接调用配对TCXO，可以在不新增radio请求的情况下核查实际读值与新鲜度。
这不是厂商可移植接口，也不证明该原生调用有有限等待上界。

## 接入、所有权与失败语义

`--pcm-controller-clock-capture`默认关闭，要求service-timing，排除clock-deadline。
此候选的正式收发仍用原capture1/256读策略；不与policy2混比为单变量实验。
最终ELF必须证明原生调用进入wrapper、返回PC恰为gle_isr+24、wrapper比较同一PC，
且恰调用一次ROM 0x136576。return-PC或指令松弛变化使构建审计失败。

`platform/ws63_controller_clock.c`只在该PC并且ISR上下文时读取两次TCXO包围原调用；
其他调用者仍调用一次原函数，没有新TCXO或发布副本，但仍增加wrapper调用/栈开销；
不能声称其时序完全等价。原调用结果原样返回。
不另发radio请求、不访问fine、不改变电源/唤醒、不分配内存、不入队或调用应用。
ISR新增TCXO与复制的开销不能视作零；原ROM无界等待仍保留原有性质。

`ws63_native_llcp.c`在两个现有binding内各保存一个固定元数据副本：

- 检查原生env/LM/SED身份、父连接代次、closing/dead/fault；不在ISR查询Host链表。
- 只接受非零、单调且≤1000μs包围，合法30bit coarse以及≤100ms真实ACB参考。
- 复制当时参考及其序号；无效新点会使旧副本失效，不静默复用旧值。
- Host getter只允许同一owner及活父连接；必须与**当前**原生参考序号完全相同，
  now在after之后且age≤15000μs。参考更新后，必须等后续原生读钟重新发布。
- 1000/15000μs是本阶段工程观测门槛，不是标准容差、物理误差界或全模式能力。
- get失败不改输出；前置准入失败也不改trace。无Host latch fallback，无重试或换组。
  关闭/销毁的已有binding栅栏阻止读取；新bind清零副本，旧代次不能复活。

副本`before_us/after_us`属本机TCXO域，包围实际原生读钟，可能早于本PCM生成；
`now_us`是Host getter内部的准入快照，**不是**函数返回、提交、RX或交付时刻。
`sequence`是本binding副本发布序号；`reference/current_reference`是ACB观测序号，
两者不能混用。getter仅在任务内运行现有offset unproject，未提供频偏或物理误差上界。
`audio_rx_info.reference_us`仍只允许映射后的源生成时刻；本路径LOCAL/reference0不变。

## 配对观测及对账

`ws63_service_timing`在原TX读钟之前、原RX投影读钟之前各取一次副本，**只记录**。
原函数仍执行；任何副本成功/失败都不影响原结果、credit、载荷、时隙、r1/grace或播放。
既有first4 TX拒绝额外持有同一次副本，按parent/stream/ticket关联，不重新读取。
增加的是有界元数据，无新增PCM队列、缓冲持有或应用回调。

媒体静止后任务输出：

- `CONTROLLER_CLOCK_SCOPE kind=0/1`：TX/RX getter次数，usable/empty/reference/age/
  pair/project/admission完整分账。统计跨本parent生命周期，generation是报告时最后源代次；
  逐条记录另存实际代次，不能把累计数冒称单流。
- `POINT kind=0/1`：每方向最早4次；kind2是既有最早4个TX拒绝的同票据副本。
- 有效点对应一条`REFERENCE`。seen/stored/invalid是**该次getter时**producer累计，
  不是最后一次ISR/整机启动总数。最大age/span只针对成功getter，在其now处测量。

ERROR保留在本地层：EMPTY、参考改变/失效、age、pair、投影、准入。不能推断空口损失。
有副本也不是SDU下交、RF ACK、正式RX或按时消费；旧判据、FAIL、原始错误全部保留。
有限短测max不是WCET，条件offset投影也不是r1物理校准。

## 重现与验证边界

依赖本机FP105编译器、Python3、CMake及测试用clang/ASan/UBSan。新增工具只读ELF/UART，
输出必须新路径；不烧录、复位或修改设备。完整SDK参数保存于各driver-command.json。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_controller_clock_evidence test_pcm_profile test_stack_audit
python3 tools/ws63_audio/controller_clock_evidence.py BUILD --build --output artifacts/ws63-audio/NEW-link.json
python3 tools/ws63_audio/controller_clock_evidence.py RUN --output artifacts/ws63-audio/NEW-observation.json
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

模型覆盖：其他调用者原调用恰一次/无TCXO，ISR/owner/live/generation门控，参考变化、
0/coarse回绕、包围边界、过期/倒退、无效新点使旧点失效、关闭/新bind隔离、输出不变，
以及副本结果不绕过真实NO_CREDIT/原选窗。最终ELF审计与模型分别记录；二者都不等于
硬件可用性、IRQ开销上界、PCM验收或普通SLE回归。

接续顺序：先验证两角色副本覆盖、实际原生span/age和旧失败的同票据对应；不足则明确
原因，不放宽守卫。证据支持后以**另一个明确版本**让TX/RX使用副本，并移除该路径的
Host自主latch，而初始建链/保护检查保留旧边界；新旧输出校验分开，不修改旧解析器
允许缺证数据通过。随后核查持续源/组身份、Host派发和RX错误，接回同一业务预算及
正常协商/生效/回退；不以本观测替代AUTO、恢复、安全、SLE和长测。

## 本小里程碑软件结果

最终C/H相同的 `host-controller-clock-20261106-r4` 241/241、
`host-controller-clock-pool-20261106-r2` 242/242 ASan/UBSan通过。
工具及反例126项见 `controller-clock-tools-20261106-r4.log`；初始模型中的测试夹具错误
（占用credit时误期望第二次成功）保留在r3/pool-r1，不改生产credit条件。

两ON SDK：`build-controller-clock-node1-20261106-r3`、`node2-20261106-r1`。
签名SHA-256分别：

- `5138bc9056a5753e0a32da2849689ea851d2d9d3d6803e7f91dab93f7a3a1756`
- `e7737f6c0a3663f2da2562c531fdcbc0c8fa24e4707cfabcfa500927d4ef548b`

各目录有driver-command.json、manifest、ELF/map/linked.asm、controller-clock-link-audit.json。
首个SDK r1未完成归档，r2未通过初版审计器的“已折叠literal”假设，均保留失败目录。
最终ELF实际是base literal→addi24→比较incoming ra；工具按相邻真实指令核查，
未放宽return PC或callee条件，新增反例覆盖错offset/错误ROM/重复调用/缺失旧路径。

`stack-controller-clock-node1/node2-20261106-r1`：SRAM输入151545B/RW151517B，
非SRAM代码/RO199590/199712B；这是音频源对应输入段统计，非全机内存或峰值。
所选TX观察368B、RX观察544B、native ISR复制112B，wrapper32B、producer48B、getter96B
仅各自入口。ROM函数无ELF FUNC大小，相关路径明确unknown；TCXO、厂商分发、间接
调用和上下文不在所选界内，不能相加Host和ISR栈宣称完整上界。OPEN/构造预算不变。

软件提交时没有烧录；设备仍为G301/T305上轮a0899e64，正常停止且资源退休。
新候选没有硬件副本覆盖率、IRQ开销、角色交换或普通SLE结果。两OFF与旧capture1
逐字节核验、最终索引与提交对应由本阶段receipt记录。后续硬件另外提交，历史描述保留。

两OFF构建已通过，签名逐字节等于已测capture1：node1 `314ca5ac…ddc36`、node2
`761deb4e…cead0`。四构建manifest列出文件全部SHA匹配；两个模型及四固件的262份C/H
均与当前源一致，精确记录为controller-clock-software-proof-20261106-r1.json。
源/工具/文档、构建、原始失败、模型及静态结果索引冻结到
controller-clock-evidence-20261106-r1，提交号由commit-receipt.json记录。
