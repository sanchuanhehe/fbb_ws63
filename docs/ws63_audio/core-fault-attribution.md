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

## 两角色实板与清理后复算

a75caca9冻结后实际执行预定D T305/G301、D T301/G305各一轮，零重试。原defer-arm
ABBA仍是1/4中止，B从未烧录；本次不是其补跑。固件未变更cache60ms、A3125/R6500、
本地2ms、credit2、setup1000、PSK4M/MCS10/event8ticks或F=B+4/D=F+3。

两轮均未发生端点/核心首次故障，CORE_FAULT诊断exercised=false。没有伪造空快照，
但也没有新硬件证据识别旧TIMEOUT的实际设置者：watchdog/backend/control首因仍未
结案，不能以这两次没有复现宣称恢复。两轮首8事件实际map/身份一致、无安装读回
故障，native事件全部正常结算；4端最终13项原生资源及公共池归零、credit2，安全
worker allocated=deleted=freed=1/pending0/fault0、CPU恢复。

| 计数（两方向合计） | T305/G301 | T301/G305 |
| --- | ---: | ---: |
| 公开提交 | 1208 | 1196 |
| 本地下交前过期 / 其它本地失败 | 488 / 28 | 498 / 30 |
| 原生安全退休（均UNCONFIRMED） | 692 | 668 |
| 原生TX→对端入队计数缺口UNKNOWN | 1 | 0 |
| RX blocked / BODY前其它 | 6 / 2 | 4 / 4 |
| RX时钟门槛拒绝 | 28 | 30 |
| Host准入迟到 / 派发迟到 | 18 / 2 | 23 / 2 |
| 正式有效交付 | 635 | 605 |
| 数字消费 / STOP取消已交付尾帧 | 623 / 12 | 595 / 10 |
| 补零 / 原生错误描述符 | 558 / 2 | 582 / 0 |

每轮提交=本地失败/过期+逐层拒绝/缺口+正式交付；正式交付=消费+STOP取消。
这只是阶段计数闭合，不是每次补零/UNKNOWN的逐帧归因，不把UNKNOWN称为空口丢包。
公共END content bad/duplicate/ISR均0，16份保留回调样本CRC独立核对正确；这不是全部
载荷的独立RF抓取。1360安全退休均UNCONFIRMED，不能改写为空口成功。源实际完成
跨度共8段2.988560..3.049956s，40s仅观察；不是1小时或24小时持续PCM。

原quality两轮仍FAIL，源跳过合计17，发送侧986过期/58其它失败仍是主要问题。
T端分别371/477过期，G端117/21，支持继续核Host/源下交责任，不证明所有损失都来自
同一个等待。RX时钟拒绝58、Host迟到45、native错误2、UNKNOWN1均独立保留。
两轮独立MEDIA更新观察为PASS，不等于AUTO/正常全配置更新已验收。

正常STOP/再次START/RELEASE过程已记录，T端即时取消尾帧22计入本地策略，不能算成功
消费；G端DRAIN均无非空尾帧。原formal tail_cancel覆盖及复合
periodic_restart_lifecycle_observed=false保留，不将安全停车/空排空当非空DRAIN通过。
有限Host水位最大4180/8192B，小于7168工程门槛；非IRQ/ROM/异常最坏上界。

当前实际安装D node1 T23121301 / node2 G23121305，正常停车/资源静止/CPU恢复；
下一preflight必须用readiness-fault-origin-20261120-r1/round-02.json的实际flash回执
及build-fault-origin-node{1,2}-20261120-r1，不能继续用旧A的ELF解释板内存。

原始control-fault-origin-{01-g301,02-g305}-20261120-r1、烧录回执、固定矩阵/快照见
artifacts/ws63-audio/readiness-fault-origin-20261120-r1；独立summary、observer源码、
9份清理前后相同输出与输入索引见fault-origin-hardware-20261120-r1。可复现命令：

```sh
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 artifacts/ws63-audio/fault-origin-hardware-20261120-r1/review.py
python3 artifacts/ws63-audio/fault-origin-hardware-20261120-r1/seal.py
```

封存2514输入，input-sha256.json SHA-256
9fa8be073782957ad0af1cd167f34d8663577035202f8e8a3e60c5729d61ab14；上一轮5275输入
全部重核一致。仅清理已完成且无进程引用的src/output/ws63/acore/ws63-liteos-app和
/tmp/ws63-fault-origin-20261120-r1/build，合计543651489B；CMake配置/清单保存到
fault-origin-cleanup-20261120-r1，源码、厂商依赖、固件、失败/raw与ROM/Flash未删。
根分区约230GiB可用；清理后两份完整control-result与其余7份输出逐字节相同。

不再以重复短故障观测作为前置。保留首次故障记录供后续优化/恢复实验，下一接回
既有源→公开接受/Host receipt→native预算与default-OFF defer-source-arm候选的
同源码隔离对照，重新冻结后实板，不续跑旧ABBA、不推广未测B，不放宽门槛。
高格式低时延、AUTO、唯一空口封装/RF、校准E2E、安全恢复、SLE、逐补零及长测/
M0～M5全部仍ACTIVE，未验证项保持未完成。

后续2e42fa0f的defer-arm r3末轮A首次实际触发本记录器：T305 origin2/STATE(-3)，
G301 origin2/CANCELLED(-9)，均无触发时钟，明确本轮不是watchdog/control设置。
T child SECURITY(-10)/LIVE_PARENT20/PARENT_GONE10不是STALE(-7)，也不能直接归因
MIC或真实父链空口故障；controller_live多项谓词/原始STATE返回点尚未闭合。child
拒绝先于同板endpoint回调，不能据无时钟core记录倒推其先于最初控制FAIL。
完整原FAIL、部分源跨度、故障退休和不能公平完成两角色ABBA的边界见
source-clock-continuity.md末节；不把这轮backend来源推广成旧r2 TIMEOUT的根因。

## 首次 STATE 站点与父存活原谓词

承接42305ed9。最新代码的controller_live将7个原谓词合成bool，现有core记录只能到
BACKEND_NOTICE。新增ws63_parent_live_failure仍属于每个LLCP binding（最多2个）：
在原IRQ排斥/原short-circuit调用处仅第一次false复制标量，不增加TCXO、Host查找、
硬件读取、循环、分配、打印或应用回调，不更改原返回值。原因分别为dead、closing、
binding fault、event env身份、LM身份、SED类型、role。observed=255表示SED/role
未执行到；getter只有任务owner可读，旧代/ISR/无记录错误不写输出，close才清空。
它是“本父绑定首次Controller谓词失败”，不保证恰好属于某个PCM或物理父链死亡。

现有channel fail改为fail_at，调用处宏传__LINE__，首次错误在ready/closing等字段
修改前保存固定记录及已存在的parent假值副本；getter失败明确保留错误/空数据，
不在清理后重新采样补填。已有backend fault同样冻结自己的调用行号，经原abort
传入exact parent/stream的值记录；即使元数据身份不匹配，原abort仍执行。
backend_at_first是channel首次错误时已知的backend站点（可为0），backend_abort是
后续首个backend abort站点，二者不能倒置因果。原fault结果、cleanup→core notice
顺序、资源退休和credit契约不变，无新数据路径或监督任务。

只在原SERVICE_CHANNEL_FAULT_RETIRED安全退休出口输出两行CHANNEL_FIRST_FAILURE/
CHANNEL_FIRST_PARENT，普通活动流不打印；没有新增触发时钟。site分别对照该固件
source/platform/ws63_service_channel.c与source/app/audio_session_backend.c；不能
用更新后的工作树行号解读旧记录。静态记录上限parent20B、channel56B已经编译期
约束；全组件静态增量、实际栈与SDK结果下一单列，不把局部大小当完整内存预算。

channel_fault_evidence.py接入typed paired pcm_channel_fault_diag_version=1，新PCM
构建自动声明；旧构建默认0/结果结构保持。独立检查首次站点、原谓词short-circuit
形状、无证据和无故障；resolve_sites只接受manifest SHA匹配的保存源码。缺少真实
站点/谓词保持未知，不把UNKNOWN解释为空口/MIC，不增加成功或放宽旧质量判据。

验证：实际C首次编译发现测试误用不存在的__wrap_* hook，r1失败日志保留；改为本机
已有evt_task_gle_acb_destory。r2实际七种原谓词/Getter/owner/新代以及通道首次失败
模型通过；r3相关216 C Clang ASan/UBSan及原test_audio完整核心模型、1608工具通过。
四份旧defer-arm r3 control-result用当前工具重放，完整JSON相同且原FAIL保留。
命令/日志在artifacts/ws63-audio/channel-fault-software-20261120-r{1,2,3}。
原厂env/LM/SED、时钟和退休仍是模型夹具，不是实际硬件根因。

下一两份基线SDK（defer/publication/TX-copy/internal均OFF），冻结后立即沿既有两角色
fault-origin诊断取证，不重跑旧ABBA。当前A T305/G301的真实r3 round04 receipt/ELF
先静止preflight；不盲改parent_alive、原错误、r1/cache/2ms/credit/无线。实际故障
若有site，先按保存源码和第一谓词判断修复点；无复现不算根因关闭，M0～M5 ACTIVE。

25495812两SDK已冻结：build-channel-fault-node{1,2}-20261120-r1各77实际链接审计通过，
完整命令/签名/ELF哈希在channel-fault-sdk-20261120-r1/{builds,freeze-summary}.json。
签名SHA256 node1 da8fd47dee2eecb541c581f8c2e155ff2c92b2fc0c7b4b84c846f64a969cee94；
node2 b725caceea9c537d3b5f1eb0eecc678db0e81719c82430089e9822e48ebeedde。
实际所选组件SRAM输入段155912B，较旧A155816B增加96B；非全RAM/动态/栈/Controller EM。
所选OPEN2912、RX608/576、submit192/224B未变；新增cold fail_at80B、fault_at16B，
controller_live48B，不能把这些局部帧当完整IRQ/异常或调用峰值。下一固定两角色
诊断（T305/G301后T301/G305，名义每端2×3s/40s观察/0重试），defer仍OFF。正常门槛
原样，故障只按已安全退休/原生settled/首站点证据完整作为调查推进条件；cancelled
事件不算normal，原map/quality/lifecycle FAIL均保留，不是放宽产品验收。

### 站点版本两角色实板：未触发，不关闭旧故障

冻结16ae9259后，T305/G301、T301/G305各执行1轮，0重试；两轮END fault0，core及
channel诊断均exercised=false，没有填造site或parent原因。两个原PCM quality仍FAIL；
旧STATE/CANCELLED和旧TIMEOUT首因仍未结案，不能因本轮没复现宣称修复。

两轮实际first8 live map/身份、MEDIA更新观察和原复合STOP/再START/RELEASE短轮观察
均true；四端native fence全部normal/settled。原生13资源及公共池最终0、credit2，
安全worker allocated=deleted=freed=1/pending0/fault0、CPU恢复。它不是1000次启停、
100次故障恢复或自动恢复通过。16个保留应用样本CRC独立核对，END内容/重复/ISR均0；
有限Host peak最大3912/8192B，不是IRQ/ROM/异常上界。实际controller_live入口从16B
到48B，cold fail从16B到80B、backend fault从0到16B，这些增量明确保留，不称零开销。

| 两方向合计 | T305/G301 | T301/G305 |
| --- | ---: | ---: |
| 公开提交 | 1202 | 1205 |
| 本地过期 / 其它失败 / 公共TX取消 | 496 / 16 / 1 | 512 / 8 / 0 |
| 原生安全退休（全UNCONFIRMED） | 689 | 685 |
| TX到对端入队计数缺口UNKNOWN | 1 | 6 |
| RX blocked / BODY前其它 | 3 / 2 | 0 / 4 |
| RX时钟拒绝 | 36 | 7 |
| Host准入 / 派发迟到 | 29 / 5 | 23 / 4 |
| 正式有效交付 | 613 | 641 |
| 实际消费 / STOP取消已交付尾帧 | 610 / 3 | 637 / 4 |
| 补零 / 原生错误描述符 | 572 / 1 | 544 / 7 |

总计2407提交、1008本地过期、24其它失败、1公共TX取消，1374安全退休全UNCONFIRMED；
正式1254=消费1247+STOP取消7。UNKNOWN7/native错误8/补零1116独立未结案。逐层计数
闭合不是逐次补零或UNKNOWN帧的一一归因，仍不命名为空口丢包。8段实际源跨度
2.986068..3.059940s，40s只是观察窗口，未做长测/第三方/RF/校准E2E。

首份独立review原先假设正常公共TX cancelled必须为0，触发exit1，原脚本/失败说明
保留。首轮T305的TX_OUTCOME为252 UNCONFIRMED+325 expired+16 failed+1 cancelled
=594；原生ledger取消0，两个CYCLE_TRANSPORT发送入口合计593。复核将这1次公共
本地取消单列，并保持原quality FAIL；未更改正式验收器、期望PCM或固件。当前元数据
没有该取消的精确SDU/发生时刻，不能直接叫作某一帧STOP取消或断言具体空口状态。

原始control-channel-fault-{01-g301,02-g305}-20261120-r1、实际烧录回执/静止快照和
固定计划见artifacts/ws63-audio/readiness-channel-fault-20261120-r1；独立结果及
冻结观察器在channel-fault-hardware-20261120-r1。清理后复现：

```sh
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 artifacts/ws63-audio/channel-fault-hardware-20261120-r1/reproduce.py
python3 artifacts/ws63-audio/channel-fault-hardware-20261120-r1/seal.py
```

仅清理无进程引用的本轮SDK app与/tmp CMake缓存563437178B，CMake配置/清单在
channel-fault-cleanup-20261120-r1，所有固件/UART/初始失败/备份保留。9输出清理后
逐字节相同、两份完整control-result仍相同FAIL；封存2538输入，索引SHA256
455758a74e40860a49ad3730abe9cff3ea63df19928302b9ab8ad9633aa84e24，上一4845输入全部
重核。原foreign .gitignore和20个iso_probe未跟踪文件不动。

当前实际D channel-site node1 T23121301/node2 G23121305已正常停车/资源0/CPU恢复。
下一preflight用readiness-channel-fault-20261120-r1/round-02.json实际回执和
build-channel-fault-node{1,2}-20261120-r1 ELF，不能继续用旧A解释新内存。记录器保留
到后续协议/恢复实验，不反复跑同两角色短测当长期前置。下一接回源/Host下交预算
及持续供给，按真实完整SDU接受/原生发布语义核模型，先消除实测重复等待；不盲改
r1/cache/2ms/credit或降低高格式/低时延目标。M0～M5仍ACTIVE，所有未验证项保留。

## 2026-11-23：纠正33897784对第三轮的“STOP超时”命名

接续producer就绪对照，不执行其已停止的第4轮。HEAD33897784、仅原有.gitignore/
20个iso_probe外来文件；无活动音频构建、campaign、OpenOCD或烧写进程。复核原
`source-ready-priority-20261123-r1/evidence-index.json`6344/6344，原UART/FAIL不变。

对第三轮T305，原有CORE_FAULT已经足够判别，不需要再加测量或重烧：

| 原字段 | 实际值与含义 |
|---|---|
| origin/result/state | 1/-8/4：receive_watchdog在STREAMING直接设置TIMEOUT |
| pending/operation | 0/3：没有待处理请求；operation仍是上次START |
| last_rx_us/observed_us | 8549397/9552178：同板相减1002781us，命中原1s规则 |
| deadline_expired | 0；7490015是已结束操作的旧deadline，不是活动STOP期限 |
| 公共FAULT通知 | type3/op4/result-8/state7/generation2 |
| 原因 | core/control_poll没有pending时使用AUDIO_STOP作为FAULT通知回退值 |

因此这是**核心有效RX缺口看门狗，不是STOP请求/STOP期限超时**。端点FIRST_FAILURE
记录时仍phase4/STREAM，与该快照一致。FAULT本身不会变成正常STOP成功，不能加长
STOP保护期限、放宽watchdog或把补零算接收来解决。本机实际C测试进一步确认：
watchdog边界前后backend.request次数没有增加，首因operation=START/pending0，
对外仍发FAULT/opSTOP。旧wire/API枚举/运行行为保持，仅补接口注释及独立读者解释。

G301首因是BACKEND_NOTICE/result-3，clock_valid0/observed0，不能与T的本地TCXO直接
比较。其channel site2037由parent_alive失败进入，FIRST_PARENT dead1；后续backend
site505读取channel故障。T的backend site501则是看到core已FAULTED后清理，而非原始
STOP操作处理。原日志的FAIL_CLEANUP request0、G连接reason16/T reason17，与本机
`sle_connection_manager.h`的REMOTE0x10/LOCAL0x11相符，支持“看门狗故障后T按现有
清理主动断链、G报告远端退出”的代码/回调因果链；不构成校准的跨端时间顺序、
真实终止报文/ACK抓包或空口故障原因。旧结论原文/提交/FAIL保留，本节明确纠正。

接收缺口的上游仍须继续修复，不能把看门狗当根因全部结案：G301末代
SERVICE_TIMING_SCOPE attempts304/accepted48/rejected256，说明大量载荷在本地收集
路径被拒绝；其首批拒绝包含stage2未分配目标和stage3native cutoff已过。T305末代
正式40帧，最终core highest527/next622；看门狗时native FIFO used0，core rx_used0，
不是当前证据可见的缓存积压。256拒绝不能等同256个空口丢包，也不能据前4样本
把1s每个缺口逐包归因。最近native成功提交/编程/RX完整SDU的时间覆盖仍不足。
下一优先追持续供给/收集预算，而非先修改STOP状态机或延长超时；原18尾帧DRAIN、
安全退休、credit、旧UNKNOWN/CANCEL477/协议与M0～M5要求保持。

新`host_failure_evidence.py --core-origin`独立输出cause和通知语义，不改变原
fault_origin.observation或control-result结构。要求显式diagnostic1 manifest、唯一
选中boot、同代首因/FAULT结果、pending和operation一致；截断/重复FAULT、错误代次/
operation、缺证据继续UNKNOWN/失败。BACKEND_NOTICE不编造时钟；CONTROL_TIMEOUT_RESULT
另保留deadline_expired，提前返回TIMEOUT不能改名为已超过deadline。

验证：实际C first-fault边界模型及完整audio_host_contracts两项ASan/UBSan/LSan通过；
19项相关工具测试通过，含真实CLI及不支持manifest拒绝。两份原第三轮UART用新CLI
分别得RX_WATCHDOG/BACKEND_NOTICE，均无pending STOP/控制deadline过期；原质量FAIL
未改变。本轮无SDK、烧写、reset或新增硬件/RF轮次。证据在
`artifacts/ws63-audio/watchdog-origin-20261123-r1/`，含命令、输入SHA、分类和源码/SDK
枚举哈希；输入固件仍21bac67e的B。软件/解释修正不代表交付率或恢复修复。

本次独立证据索引`watchdog-origin-20261123-r1/index.json`共28文件/1672425B，
SHA256 `1a76c1d9ce9cb464a5a5de52ff1a889743ab9c960d09f2fd080d2935fcb3f3a4`，28/28
复核通过；旧6344文件索引再次全量复核。AST复核证明原observation函数完全未改，
新增解释仅由显式CLI选择。实际C测试/模型不等于本轮新硬件或持续交付验证。
