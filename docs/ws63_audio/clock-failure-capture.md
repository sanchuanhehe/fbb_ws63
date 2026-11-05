# 本地取钟失败的有界现场，默认关闭

2026-11-06，起点23cce4d4。当前goal ACTIVE，原M0～M5、320B/10ms、60ms/100ms和
批准的stereo5ms/30ms均未取消。本增量取得失败子阶段证据，不预先增加256次轮询或
1000μs限制，不改r1、2ms、无线参数、PCM、credit、队列、任务优先级或正常启停流程。

## 为什么需要直接证据

ec9e28d8两板结果见tx-admission-results.md：T301真实CLOCK_SAMPLE12，保留first4在
SDU期限前98.6～99.4ms失败，generation→observation仅365～415μs。静态调用顺序加
同板单调TCXO假设优先指向latch轮询耗尽；这不是失败寄存器捕获或全部12次的根因证明。
本机ROM0x136576..0x1365a6及既有0x49001500粗时钟事务依据沿用radio-task-clock.md。
不从Hi3322 Host单位、TXDONE/flush或空口状态推导本机时钟失败含义。

## 执行和所有权

隔离开关`--pcm-clock-failure-capture`要求已有service-timing；默认关闭。对应组件宏
统一应用于所有ws63_audio C文件，内部结构必须共同重编译，不改变标准线上报文。

- `ws63_native_clock_latch_observed`复用同一个有界事务，初始读取一次；仅初始不忙才
  写一次请求，随后最多256次读取。输出复用已读的initial/last、polls、requested/valid。
  没有额外访问latch寄存器或读取所谓fine字段。普通接口在开关启用时委托同一实现，
  capture=NULL；关闭时保留原实现。
- `ws63_native_llcp_task_clock_observed`保留真实Host/parent/代次/新鲜参考和IRQ排除。
  非法参数、ISR、错误所有者或无活parent时，时钟输出及capture不改；调用方先清自己
  的工作区，不能沿用旧值。获准后保存REFERENCE/LATCH/SPAN/PROJECT/COMPLETE阶段、
  原始result、参考sequence和同板before/after。时钟输出仍仅在OK时发布。
- 成功路径复用原有两个TCXO读取；显式capture在提前失败时补一次after TCXO读取，
  得到完整本地包围。普通NULL接口失败不增加该读取。time_valid/span_over分别记录
  零/倒退与>1000μs事实；latch先失败且span也过宽时保留两者，不互相覆盖。
- 没有共享mutable scratch、堆或新队列。一个channel拥有40B工作区，按值复制进原有
  first4拒绝记录，每条40B；不扩大记录容量。正常源/ISR不打印。只有原media静止后的
  rejection报告输出SERVICE_CLOCK_FAILURE，身份为parent/stream generation/ticket/slot。
  GROUP/SELECT/PUBLISH拒绝不借用上次clock现场，未知/未获准capture保持valid0。

探针改变了编译路径、少量指令/固定存储，提前失败还增加TCXO读取；不能先声称零时序
扰动。raw initial/last是当次CPU已读值，不表示报告时寄存器状态。256次仍忙只证明本次
软件轮询预算耗尽，不证明硬件永不完成或时钟卡死。两端TCXO仍不能直接相减。

## 版本与审核

manifest/campaign声明`pcm_clock_failure_capture_version=1`，要求成对整数1及TX拒绝
语义1；旧缺字段为0，混合/布尔/未知版本拒绝。CLK_SAMPLE结果契约继续沿用ec9e28d8。
PHY复用原rejection_observation，额外核对恰好每个保留CLOCK拒绝的唯一现场、原始码、
parent/stream/ticket、时钟有效性、实际请求和poll数；旧版出现新行拒绝。未触发或未知
现场不计MMIO失败分支通过，不将元数据完整性当正式PCM交付。

SPAN/PROJECT失败要求latch确实完成；LATCH预算耗尽必须initial bit31清、requested1、
polls256、last bit31仍置位；入口已忙则不得再次请求/轮询。只解释既有request位及低30bit
粗时钟，不解释bit30或移用TX描述符位。生存期、原生接管/资源退休、credit及应用回调
仍走原路径；不会自动重试或换目标组。

最终ELF见证选择实际wrapper→observed入口→同一个latch事务，普通RX/启动guard仍
使用NULL接口。栈路径按真实调用边展开，不靠同名未调用函数。不是完整CFG、ROM、IRQ
或未来响应上界。

## 栈审计纠正

新调用路径测试暴露通用漏洞：原analyze_function在首次分支前累计SP净变化，直线
叶函数的退栈会抵消真实入口分配，即使中间有数据访问也可能记0。现保留该前沿的最大
累计分配，call-edge深度仍独立计算，尾调用归还不能混入子调用驻留。
模型覆盖push16+额外addi32+数据读取+完整退栈，入口必须48，不能以退栈抵消。

用新工具只读重算原失败build-pcm-session-node2-20261101-r1：所选OPEN3920B，构造
路径仍UNKNOWN/null；音频SRAM输入61303B/RW61289B，原数据保留。不是完整峰值或
原越界指令证明，原4KiB栈失败及自由堆约193KiB解释不变。当前ec9e28d8基线重算
OPEN2720/构造2880B，没有借工具修正伪称硬件改善。

## 软件结果和复现

- 最终host-clock-failure-capture-20261106-r3默认237/237、大池r3为238/238，ASan+
  UBSan通过；含真实LLCP/MMIO模型、255轮忙后第256次成功、256轮仍忙、入口BUSY、
  SPAN/PROJECT/参考失败、零/倒退/超宽时钟、所有者拒绝、NULL读取次数不变、两个事实
  同时成立、按值复制及旧现场不被后续工作区覆盖。各260份组件C/H与定稿一致。
- 工具clock-failure-capture-tools-20261106-r5.log共213项通过。原版v1日志重放仍保留
  G305/T301正式5936/5935及原FAIL；没有改写旧日志/报告。模型r2不支持noclone的Clang
  编译拒绝、工具r2/r3暴露的叶帧低估均保留；r3模型及r5工具才是最终结果。
- ON SDK node1-r2/node2-r1串行通过，清单469/469及471/471；signed SHA256为
  `314ca5ac6d527e96c02e61ec3bbca6a604d579e1b1c373410487fd0efd0ddc36`和
  `761deb4eb2e0ef281971b791f4de2fe2138dd22f85df72e4b46adfbc4fccead0`。
  node1-r1因审核器仍要求旧submit→普通clock边而被拒绝，未烧录；修正为实际观测
  调用边并加入反例，不改变固件来绕过检查，原ELF重核也保留。
- 同源码关闭开关的off-node1/node2-r1串行重建，清单537/537及471/471；signed分别
  逐字节等于ec9e28d8已测镜像，SHA为d57766c8…d0b17、db522bf3…a8813。旧OFF两
  映射仍可比较，不把字节等价当ON硬件通过。精确结果clock-failure-capture-off-equivalence-
  20261106-r1.json。所有构建目录前缀均build-clock-failure-capture-。
- ON组件SRAM149377B/RW149349B，比OFF增加200B固定元数据；代码/RO197354/197476B
  另账，不含厂商/padding/动态/任务栈/EM。所选OPEN2720/构造2880B；TX capture前沿
  384B，observed LLCP144B、两个wrapper/latch入口0B、quiet rejection printer96B；
  不是完整ROM/IRQ/上下文峰值，新硬件水位尚未测。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_pcm_profile test_service_timing_evidence test_stack_audit
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/clock-failure-capture-evidence-20261106-r1/index.json
```

仅离线/构建，不修改设备。完整SDK argv在各driver-command.json；烧录/复位继续使用
serial_flash/control_campaign。冻结软件源、固件/ELF/map/模型/工具/原失败/静态报告在
clock-failure-capture-evidence-20261106-r1，receipt对应实际commit。本软件里程碑未烧录，
设备仍G301/T305 ec9e28d8正常静止；下一步优先T301实际失败，再交换角色，核对正式
PCM、实际源时长/交付/消费、两处偏差、原生RX、TX与credit、正常停止。未触发必须
记未执行分支，不能加大期限或伪造成功以取得好结果。

当前不增加AUTO证明，不移动r1/源相位，不改变已批准低时延目标。后续修复须依据直接
失败数据，连同Host响应、持续源时钟跟踪、正常业务初选/参数更新、多SDU/重传、恢复、
安全、普通SLE和长测一起闭合，原失败和M0～M5未完成项继续保留。
