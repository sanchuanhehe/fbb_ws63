# 首次核心故障与 RX 中断归因

2026-11-20，承接5a8e5f22的首轮A故障，goal ACTIVE。此前defer-source-arm ABBA仍只
执行1/4，B未烧录；本项是独立故障归因诊断，不续跑/重试/重标旧矩阵。

## 已复核的证据与未知项

原始 control-defer-arm-01-a-g305-20261120-r2、abort-review及5275输入索引保留。
G305端点TIMEOUT先于同板child SECURITY/CANCELLED393813us；后者不是已证MIC或map
根因。原recorded_fresh_reset及first_event_identity_match含复合失败，不能直接解释
成复位失败或实际map不同。两板故障退休/资源0/credit2/CPU恢复不等于正常lifecycle。

G305的RECEIVE_TIME明确记录第二代seq331/frame2、seq333/frame4的正式回调和消费；
APP_RX_DEVIATION first_generation1/last_generation2。不能称“第二代完全没有接收”。
源码START执行rx_epoch推进、periodic init、radio基线和native rx_resume；未发现直接
证据证明漏清paused/held。PRE_TX_INGRESS411次runs/0gated，RX_ENTRY2190 runs/0gated
只是调用范围累计，不能证明所有时刻/代次都可接收或消除队列问题。

现有FIRST_FAILURE只说明端点收到错误，不标实际核心设置者；故障后rearm已清
last_rx_us，FAULT_POOLS是后续快照。缺少故障前last有效接收/状态，尚不能确定
TIMEOUT来自receive_watchdog、控制最终结果还是外部backend通知。

## 实际责任层

私人backend边界新增audio_core_fault_observation和只读audio_backend_fault_snapshot。
它不暴露Controller地址，不改变标准报文/能力/句柄/缓冲契约，也不证明native清理。

core_fault_record在原有核心锁下、实际首次赋值前保存固定标量：generation/token、
origin/result、原状态/operation/pending、原有任务时间、last_rx_us/streaming_since、
RX accepted/delivered、最高/消费序号、pool/credit及同步/预缓冲标记。无PCM复制、
队列、堆、回调、重试或新增取钟。源为：

1. RX_WATCHDOG：receive_watchdog实际命中，沿用本次poll已有t；
2. BACKEND_NOTICE：audio_backend_fault首次设置；不额外取钟，observed0/clock_valid0，
   不假定调用来自任务还是ISR；
3. CONTROL_TIMEOUT：control_poll最终r为TIMEOUT且此前无backend_fault；沿用已有t，
   deadline_expired另记，不能把backend提前返回TIMEOUT都说成已超过本地操作期限。

同代后续错误不覆盖首因；rearm保留证据，到下一次成功START清空，或新代故障另存。
读接口任务上下文可用于拥有者回调，不清错、不ack、不回收；别名/ISR/空证据错误
不写输出。record的last_rx是“完整有效SDU进入公共core固定池”时间，不是RF、首次ISR
或正式应用回调。accepted、正式delivered与实际消费继续分别统计。

端点在FIRST_FAILURE首次冻结时通过只读接口复制到已有退休报告，输出CORE_FAULT/
CORE_FAULT_RX。输出irq0仅表示任务输出；BACKEND_NOTICE没有真实触发时钟/中断上下文。
如果端点在core设置故障之前失败，getter BUSY必须保留为origin不可用，不能补推watchdog。
没有发生故障的短测是未触发覆盖，不是证明恢复或故障归因通过。

当前receive_watchdog实际为1s无core有效接收，100ms是既定缺流检测策略目标，二者
不能混为同一门槛。本项不修改它们、不改2ms/r1/cache/credit/无线/源时序/旧质量判据。
原100ms检测、恢复及高格式低时延/AUTO/M0～M5要求继续保持，不能以记录代替实现。

## 软件与实板顺序

实际C测试覆盖full/tx-only poll的watchdog 999999/1000000us边界、有效RX更新时间、
首因不被后续取消覆盖、backend ISR通知不伪造时钟、控制超时早于/达到deadline、别名/
ISR只读、故障rearm及下一代START隔离。原test_audio完整生命周期同时执行。
编译初期字段宽度/测试枚举错误保留在fault-origin-software-20261120-r1/r2；r3最终
相关204项C Clang ASan/UBSan及完整核心测试通过。模型时钟/后端明确是夹具，非SDK/HIL。

工具fault_origin_evidence.py独立核查实际cause字段、同板时间与watchdog谓词，避免把
字段名当作根因；BACKEND_NOTICE保留未知时间。typed manifest
pcm_core_fault_diag_version=1在新PCM session构建声明，旧版本0回放不新增结果键。
链接审计仅实际FUNC setter→record、端点→snapshot、退休输出调用，非完整CFG/WCET。

接下来冻结两SDK，立即按pcm-fault-origin-diag.json做独立两角色诊断（T305/G301后
T301/G305），每端两段名义3s、40s观察、0重试。保持原策略/B默认OFF；所有原质量、
map、normal/fault lifecycle结果保留。继续条件是已知安全退休/资源静止、无例外/
安装readback损坏、首因记录完整；故障诊断不能计为正常验证。固件、UART、失败、
源实际时长、独立回放与SHA放artifacts/ws63-audio，代码/正式工具/测试/配置入Git。

软件最终：204相关实际C sanitizer与原test_audio完整核心模型（含1000次启停）通过，
1602工具测试通过；最新工具重放上轮首A故障control-result完整JSON相同，仍FAIL。
这些不证明硬件1000循环或任何故障已恢复。下一两SDK冻结后立即两角色诊断。

## SDK 冻结与两板就绪边界

源码1376d141，两份build-fault-origin-node{1,2}-20261120-r1均exit0，各76项实际
链接审计通过；复现命令、构建日志、manifest与哈希见
artifacts/ws63-audio/fault-origin-sdk-20261120-r1/{builds.json,freeze-summary.json}。
签名固件SHA-256：node1 902349132e4227a84d94725e3b60f912633dbd624c887450d45c02c5df9b854b；
node2 860e9d80b07b9f78b38c50184f2ef065daac760090b4547762e702c6813a0c4c。

两端所选组件SRAM输入段155816B，比此前A155464B增加352B；不含动态资源、任务栈、
Controller EM或对齐，不能当整机内存预算。core_fault_record/getter/endpoint_fault_set
入口各32B，first_failure_report80B；所选OPEN2912B、RX608/576B、submit192/224B未变。
这是实际指令选定路径，不是IRQ/ROM/异常上下文的完整峰值上界。

真实主机检查无活动构建/设备进程；当前板仍是旧A T301/G305故障退休态，下一preflight
只用defer-arm r2实际ELF和round01烧录回执。新固件不是现有板的身份。新诊断先T305/
G301后T301/G305，各一轮、零重试；D不是旧ABBA的B。故障记录/退休可用于下一轮调查
的安全依据，但不改写原正常质量、map或lifecycle判据，也不算恢复通过。
