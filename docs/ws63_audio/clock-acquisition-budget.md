# TX取钟：同一次请求的绝对预算候选

2026-11-06，起点2a4099f4。goal保持ACTIVE，M0～M5及批准的stereo5ms/30ms不变。
接续clock-failure-capture.md的真实两条T301现场：256次末读仍忙，包围76/71μs，远小于
本适配器既有1000μs采样跨度。不是硬件卡死或未来完成时间上界，不推广到未捕获的14次。

## 改变和不变的边界

新`--pcm-clock-deadline`默认关闭，要求显式clock-failure-capture/service-timing。
宏统一应用整个组件；capture升级到2，独立`pcm_clock_deadline_policy_version=1`必须两端
配对。旧capture1仍最多256次，policy0；没有版本2+policy1不能解释更长轮询记录。
不改PCM/SSAP/LLCP线上格式、SDU/r1/A/R/FT/G/P、源相位、2ms门槛、播放轴、队列或credit。

- 仅service_timing的TX显式调用`ws63_native_llcp_task_clock_budgeted`。普通RX投影、
  source origin、控制观测及启动guard继续普通接口，即使候选开启也不继续等待。
- `task_clock_owned`共用原parent/Host/代次/新鲜参考门控，在同一个IRQ排除范围采样。
  先完整执行原256次事务，只有实际TIMEOUT且调用者持有这次捕获才调用continue。
- `ws63_native_clock_continue`复核initial非忙、requested1、polls256、最后请求位仍置位。
  不写请求寄存器、不重发/取消、不释放IRQ、不切任务/组；只继续这次仍未完成的事务。
  每个额外MMIO读取之前都读取TCXO，要求非零、不倒退且距原before严格小于1000μs。
  恰好1000μs时不再读MMIO。输出仅在请求实际清位时产生，不能虚构coarse/fine。
- 时钟停滞等异常另以4096次**总**MMIO读取作有限调用数保护，最多额外3840次。
  4096是故障回退的工程计数上限，不是正常完成门槛或物理等待上界。TCXO读/总线访问及
  锁内开销尚无完整墙钟界；guard后至下次guard/退出仍有实际指令开销，不能称严格1ms
  IRQ阻塞保证。候选可能延长IRQ排除，必须真机量化，不能先提升默认或授予AUTO。
- 零值/倒退/溢出风险为STALE，时间或硬上限为TIMEOUT；不主动清掉仍忙的请求。
  失败不发布时钟，不修改在途资源。旧原始码及CLOCK_SAMPLE/SDU期限分账保留。
- 请求最终清位之后，仍读取原after、检查非零/顺序/跨度≤1000μs、重新检查参考年龄并
  逆投影。随后使用fresh observed执行原收集窗口选择和原生提交前校验。完成不等于
  采样可用，采样可用不等于SDU下交成功，更不等于对端正式应用交付。

1000μs仍是历史本地拒绝策略，不是标准容差、实测最坏值或业务planner的可靠Host/clock界。
未把2ms换另一个常数；未移动r1、重试SDU、切换参数或丢掉收集/资源守卫。

## 所有权和可解释的证据

原40B工作区/first4拒绝副本各增加16B continuation，按值保存末次guard、原256次末读、
额外guard次数及终止原因。没有共享mutable scratch、逐帧堆、载荷池或ISR应用逻辑。
channel拥有七个聚合计数、最多四条可用采样的副本；晚于四条不追加样本，聚合计数仍更新。

静止报告：

- `SERVICE_CLOCK_FAILURE version=2`保留最终phase/result/原始latch及时间；每个保留CLOCK
  拒绝对应唯一`SERVICE_CLOCK_CONTINUATION kind=0`，未继续则valid0/其余事实0。
- `SERVICE_CLOCK_POLICY version=1`对账calls、continued以及completed/timed/invalid/limited；
  completed仅表示锁存清位，usable须通过完整采样校验，samples=min(4,usable)。
- `SERVICE_CLOCK_RESCUE version=1`及同slot的continuation kind1保存最早四个可用采样。
  “rescue”只指本地采样可用；随后SELECT、credit或native发布仍可能拒绝，不记PCM成功。

复用PHY/rejection观察器核对声明、代次/ticket/slot、原始位/次数、绝对guard及计数。
时间/硬上限的终止谓词可按保留数据核验；INVALID只留最后guard，无法由此复原中间
每次TCXO的倒退，所以单独标为CLOCK_INVALID_REPORTED，不称物理时钟故障已证明。
最终ROM边界必须是`acore.sym`的`uapi_tcxo_get_us=0x10d34a`真实调用；不要求应用ELF
含ROM函数体，也不从调用指令推断ROM栈或耗时。

## 软件验证

最终默认host-clock-deadline-20261106-r3为239/239，大池pool-r3为240/240，ASan+UBSan。
复用真实MMIO/LLCP模型，新增同一写请求后的第257/4096次完成、恰好1000μs不得继续读、
零/倒退/停滞/溢出、4096总上限、最终SPAN/参考老化拒绝、旧接口仍256次及输出不变。
真实service adapter模型还验证采样可用后native拒绝、first4上限、按值副本及跨工作区不变；
既有停止/取消/旧代次/池与credit模型继续运行，不把模型称两板硬件通过。

工具clock-deadline-tools-20261106-r4共219项通过，含新旧版本、计数/身份/时间/原始请求
反例、真实调用链与错误ROM地址。r1模型夹具把完成时的时钟推进错误施加于初始读取，
导致新SPAN场景失败；修正夹具后通过，未放宽生产采样门槛。SDK首轮审计器误要求ROM
函数体，拒绝记录及原ELF精确地址的离线重核保留；正式构建结果另列。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_service_timing_evidence test_pcm_profile test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

以上模型/构建/离线命令不操作设备。完整SDK参数沿用上一候选driver-command.json加
`--pcm-clock-deadline`，使用新输出目录；两个节点串行构建，关闭时不加该参数。
`serial_flash`会烧录应用区/复位，`control_campaign`会复位并运行；尚未对本候选执行。
原始模型/工具/构建/固件/失败与索引统一放artifacts/ws63-audio/clock-deadline-*，正式工具
仍在tools/ws63_audio，来源与提交号由冻结receipt记录。

## 下一验收边界

两角色重复并与OFF交替比较，实际60秒源/100秒观察分别报告：真实继续事务/可用采样、
后续下交拒绝、正式PCM内容/交付、周期及应用回调偏差、数字消费/补零、原生RX错误、
正常TERM/ACK/资源与credit/阶段栈。没有实际触发就保持未执行，不仅凭失败数减少通过。
时钟采样跨度/锁内开销、完整Host等待、持续源相位及SELECT收集拒绝仍独立核查；不以本
候选解释RX错误/Host迟派发。跨端物理误差、可靠预算、业务AUTO/正常更新/回退、多SDU/
重传、软件启停恢复、安全/SLE和长测继续未完成。

## 构建与静态内存/栈（提交时的范围）

ON定稿build-clock-deadline-node1-20261106-r2和node2-20261106-r1串行SDK通过，
清单469/469、471/471；每端260份组件C/H与最终239/240模型及当前源码匹配。
签名镜像SHA256分别：
`6806925f1fe25a8948ad9da16198bf5ef78730b765fd3d6f5809f26c5325bfc3`、
`367488c5366b3a00edbc2ba9a98edadd5a039648491359835e61009e03c6222f`。
精确argv/cwd保存在各driver-command.json；首个node1-r1拒绝及离线重核另存，不烧录。

ON组件SRAM输入149753B/RW149725B，比上一capture1镜像增加376B元数据，不含新载荷
队列、padding、厂商全栈、堆、Host栈/任务栈或Controller EM；代码/RO198725/198847B
另账。所选OPEN2720B、构造2880B不变；TX首段锁存前沿384B、continuation前沿432B
分别审计，不能把顺序首段与继续阶段机械相加。owner144B、continue48B、service submit
160B、quiet rescue64B/continuation32B为局部入口，均非完整ROM/IRQ/context峰值。
ROM取钟调用指令已核对，但函数体、内部栈和耗时仍是独立边界。新硬件水位未测，
不借用旧3400/8192B或模型有限性充当本候选的物理安全上界。

最终工具r5仍219项通过；对两个已有capture1硬件日志只读重放，完整layered PCM对象、
原CLOCK寄存器记录/样本与旧输出一致，原正式5917/5936、5935/5970及FAIL未改。
新增加的“policy disabled”一致性检查不升级原通过范围，比较见clock-deadline-legacy-
replay-comparison-20261106-r1.json。采样与first4副本写入有实际开销，未声称零扰动。

同一C/H关闭候选的off-node1/off-node2-r1串行重建也通过：签名镜像分别逐字节等于
上一capture1已测镜像314ca5ac…ddc36、761deb4e…cead0。清单537/537、471/471，四份
构建各260份C/H均匹配；最终工具对四份ELF重新审核通过。精确字节比较与哈希在
clock-deadline-off-equivalence-20261106-r1.json，模型/CLI依赖/新旧重放与构建摘要同前缀。
OFF等价只保护旧对照，不算ON硬件通过或普通SLE回归。冻结软件源、固件、原始失败、
静态审计/模型/工具输出和旧硬件索引在clock-deadline-evidence-20261106-r1；receipt对应
本次软件提交。提交时没有烧录/复位，设备仍G301/T305 capture1正常静止。
