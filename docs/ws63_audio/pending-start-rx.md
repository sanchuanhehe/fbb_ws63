# Pending START 的绝对 RX 唤醒候选

接续4aedc460/4c0ea0de，完整goal ACTIVE。本阶段保留10ms/320B、640B20ms、r40、宽窗口、
1440B10ms mono对照及既有低时延目标。只修启动期间Host唤醒接入，不改变协议r1、2ms
工程门槛、A/R/FT/G/P、PHY、标准PCM、60ms缓存、队列或credit数量，不新增支持能力。

## 证据及范围

已核对4c两映射原始UART/独立账。T301两流正式APP超差50/44，装配器总迟派发6；
group574同一目标12168572us，装配判定12170935、正式回调12171286，相差351us。
这只是同SDU本机边界差，不能把全部APP超差推断成空口错误或某个单一Host原因。
group121的Host enter7638774、stage1=7640223、guard p1=7640345，入口前沿也有1449us
墙钟跨度；execute源码在source_host_enter之后恢复IRQ才进入callback，不能据此确定
具体IRQ或把整个跨度称为CPU成本。既有guard/Host/原生事件观测仍持续参考。

独立确认启动门禁：audio_backend_receive已允许READY+已接受START复制入公开池，
正式rx_poll仍只允许STREAMING；但audio_ws63_host_next_receive、endpoint_due_pass及
arm_stream_deadline都只在STREAMING工作。STOP后公开代次已更新，而endpoint.tx/rx
只在START完成后更新。不能用旧endpoint句柄查询新START的RX，或提前宣布START成功。
该缺口不自动解释上一轮稳态108次APP超差，后者仍独立未解决。

## 实现契约

显式--pcm-pending-start-rx，manifest pcm_pending_start_rx_version=1；依赖cold-control2、
timed-restart及guarded entry/channel due路径。缺省0保留既有对照，缺依赖在输出目录
创建前拒绝。当前仍是隔离候选，不扩展普通配置/重新协商或恢复的已验证能力。

- platform::audio_ws63_host_pending_start_receive只读核对实际Host任务、公开READY、
  pending START、无故障/失步/同步通知、真实backend active START及实际新generation。
  再核原parent、实际媒体generation、native sink已installed/streaming、关联和状态，
  读取现有装配器的绝对target。BUSY/error不修改输出。未做协议或安全成功的替代判断。
- endpoint在pending START时为该新generation租用/设置原native deadline。已有活跃同
  generation的ensure只读返回，保留原arm/token；另一代次拒绝，sticky fault拒绝。
  普通严格begin契约不变。START正式完成时复用同代次租约，不因第二次begin而失败。
- 已到期RX仍经过原channel_due的parent/控制/terminal/security/radio/STOP/资源复核。
  guard BUSY时不能pump public worker抢在正常控制前面；后续普通SSAP/Host poll继续。
  原生/装配器可将完整新SDU复制进已有公开池，应用回调仍由正常START完成后任务派发。
  不在ISR执行应用逻辑，不生成新PCM，不新增队列、堆或私有载荷头。
- 绝对target不重算为now+某常数；held槽为空就取消该早期arm，实际START完成后按原
  source/RX/playout规则继续。STOP/失败/旧代次沿用现有取消、timer token和资源静止。
  没有强制回收仍被底层引用的资源。

CYCLE_PENDING_RX version1按真实parent/stream/index冷输出，固定每流计数查询/eligible/
空队列/arm请求/到期pass/guard BUSY/错误，及首个arm返回观察和其原target。arm_requests
是API接受的请求数，不等于硬件重编程数或timer IRQ次数；first_arm_return不是精确arm
写寄存器时刻。query为条件读取，实际下交前仍必须fresh复核。没有逐帧打印或时钟界。
旧due/control累计范围在此显式版本可包含pending START，不能套到旧0版本重新解释。

独立解析要求新版本由manifest选择、完整两流、真实请求→START完成区间、正确新代次、
计数闭合及无错误。无arm的真实观察允许为0，不能强称真机已覆盖了早期arm路径。
它不覆盖原control/内容/迟到/资源判据，full_acceptance始终false。

## 成对构建输入修正

发现control_campaign曾未复制pcm_start_commit_version/pcm_start_budget_version/
pcm_cold_control_version至expected_boards，导致该环节将缺失当0。以往两端独立分析
使用实际manifest，镜像/源码一致且所选版本相同；不改写旧campaign或FAIL，不声称旧
capture已经执行了这项成对校验。现在coordinator_revisions从manifest原样传递上述值
及pending-start版本，保留类型，交由同一campaign_profile拒绝跨版本/布尔冒充整数等。
新flag仍只声明实验选择，不是无线支持能力或硬件读回证明。

## 验证边界

新平台模型使用真实platform/coordinator/core、受控service边界；覆盖实际pending START
query、不同无线角色、旧代次/不同任务/ISR/重入/STOP/空队列，以及正式完成前无应用回调。
endpoint模型实际完成STOP令公开generation更新，再持有真实START；旧endpoint handle
保持上一代，验证新generation绝对arm、guard BUSY不pump core、RX先入池、正常完成才
回调。native timer模型验证ensure同代次保留arm/token、旧begin仍BUSY、跨代次/上下文
拒绝。两个冻结旧策略负例取消pending arm，均在新代次/实际alarm断言预期失败。

原r1夹具引用不存在的operation_token编译失败；r2夹具没有设置相应服务角色、且新流
PCM仍用了旧代次模式；r3剩余角色赋值遗漏。修正夹具，未放宽真实角色/载荷/代次检查，
源码/日志与失败均保留。最终主机r4 default313/pool314 ASan+UBSan通过；工具158通过。
缺依赖CLI明确拒绝且未创建构建目录。模型不是原生射频、安全负面、GT-TE或M5硬件。

SDK/实际烧录与两角色验证另列后续证据；未测前不得宣称第一帧、稳态APP超差或端到端
延迟改善。后续继续逐序号确认private→public→APP等待、pending失效/故障出口、正常
参数更新/在途时间轴及业务planner共同预算。未知Host/物理误差仍UNKNOWN，有限样本
不写成保证；M0～M5/低时延目标、安全/SLE、故障恢复、启停和长测保持未完成。

正式SDK build-pending-start-node{1,2}-20261107-r1均通过，123项PCM调用链（含7个新增
实际pending查询/arm/ensure边）通过；其他既有构建审计不放宽。signed SHA256分别为
3f85eda1fef2e0e8c280e3ac387a724ac9fd5fc8dc3bee3543e1eedb5f661564、
7bc4e656c1ab73039062d1d76e7edf0524341aa421f262402e731a5bc3db7897。
选定OPEN2752B，pending query入口112B、pending helper32/arm helper48、due pass48、
ensure32B；ROM/IRQ/未知间接调用仍非完整栈界。组件SRAM输入159412B、RW159384B（较4c
增加96B固定两流计数），非SRAM代码/只读224608/224746B，不能混作整机RAM或动态峰值。
软件冻结pending-start-evidence-20261107-r1含构建、模型r1～r4、原夹具失败、两个旧策略
预期失败、工具/CLI拒绝及完整性索引；本软件提交尚无新硬件结论。

## 80bc1110 v1真机失败与下一修复

两映射control-pending-start-g301-20261107-r1、control-pending-start-g305-20261107-r1
均已实际完成捕获；四端第一流完成STOP，第二START在pcm_due_before_source返回
0xfffffff9（STALE），随后END fault=-3。两轮原control及四端两流观察全部FAIL，没有
正常RELEASE成功，也没有真机证明pending arm有效。已输出的第一流记录四端均
queries34/eligible0/arm_requests0；第二流没有完成，不能用缺失记录当零查询或通过。

实际完成的第一流总生成/接受/装载/退休/取回1206，全TX UNCONFIRMED；正式内容正确
1192、sink1174、STOP取消18、补零6，内容/重复0。每源首末2.990458～3.020070s，
60s仍仅是采集。四端最终SERVICE_CHANNEL_FAULT_RETIRED保留fault=-3/native_fault=-9，
native_retired1、所有媒体/native RX/TXPD/缓冲/队列占用0，credit2；最初FAULT_POOLS
仍保留txpd2/buffer2，不能拿这一个早期快照冒称最终泄漏或正常RELEASE成功。
安全live_failures1发生于父连接退出，保留原记录，不声称安全负面测试已通过。
Host实测峰3448/3636/3448/3448，overflow0，仅此故障路径观察，非完整栈界。

源代码定位：backend::request先设置active START/new generation，下一正常poll的
start()才调用bind_media。STOP完成后service仍是已停止的旧generation/streaming0。
v1查询把stream_generation不等于current的检查放在native sink安装检查之前，误将
这个正常短窗口作为STALE。新endpoint的两个角色模型已模拟新句柄，但平台模型只测
第一次START，未覆盖真实第二START的“接受→bind”间隙。这是候选自身的可复现错误，
不是据此证明RAM耗尽、射频故障或需要移动r1。

下一补丁：先检查同parent和真实安装状态，未安装返回BUSY且输出不变；已经安装后
仍强制当前generation完全相同，未来/旧流均不可被arm。用真实coordinator/core完成
STOP后立即接受START、在下一bind前查询来复现，保留old-v1负例。另核出pending guard
BUSY的early return漏过共用elapsed/max epilogue：回调抑制正确，时间观测范围不完整。
改为禁止pump core但继续共用收尾，模型注入125us BUSY检查不能漏计；不是增加容差。
下一版本显式区分v1，原源码/固件/FAIL保留。当前设备80bc G305/T301，源/采集已终止。

证据pending-start-failure-evidence-20261107-r1/proof.json及index/verification，100/100
完整性匹配。最初复用“完整两流”汇总脚本，在pair directions为空时误当source0，
pending-start-hardware-evidence-20261107-r1/proof.json出现-1200差额；该派生计数明确
排除，不是实测。原输出/索引保留，修正报告从实际第一流CYCLE_SOURCE及端点分别取数，
paired_two_cycle_statistics=null，不将不完整两流改成通过。原始UART/元数据不变。

## v2过渡窗口修复（软件阶段）

当前--pcm-pending-start-rx产生pcm_pending_start_rx_version=2/CYCLE_PENDING_RX version2，
解析仍保留v1，明确拒绝成对1/2混合。先核同parent/故障，再核真实sink安装与控制状态；
未安装时BUSY且不改输出，安装后stream_generation仍必须与公开current完全相同。
没有将所有STALE改为BUSY，也不允许旧/未来的已安装流取得新timer租约。

平台模型现在真正完成一次STOP，再接受新START，**尚未运行下一bind_media poll**时
直接查询：旧停用代次/streaming0只能BUSY；下一普通poll绑定、sink真实就绪后才可取得
新generation/target。旧已安装未来代次、parent/任务/ISR/重入检查保留。pending guard
BUSY改为禁用core pump但继续共同elapsed/max收尾；注入125us的模型必须计入maximum，
同时保持零应用回调。旧v1的这一分支未被完整计时，旧结果不重解释。

默认313/大池314 ASan+UBSan、工具158通过；冻结bind-order旧顺序负例在两个无线角色
均复现新二次START断言失败，busy-clock旧early-return负例在两个端点均检出漏计125us。
这些4个预期失败是模型反证，不是已修复真机或物理Host界。正式SDK
build-pending-start-node{1,2}-20261107-r2通过，123项PCM link及全部原构建审计通过；
signed SHA256分别198eaba9219bc1629994c17e6ad6cb15fb6b40ae4d89f03b41a18091895f9dea、
9197dfcda72fbd1d874f22b984b8d097bbaf5e80ffdb6e14b809b97ff2ce9a05。
OPEN选定2752B、组件SRAM输入159412/RW159384B、非SRAM代码RO224608/224746B，与v1
相同规模；不因此宣布任何完整栈/内存或时延上界。软件冻结
pending-start-transition-evidence-20261107-r1包含负例、模型r5、新构建与v1失败引用。
本软件阶段尚未新烧录；下一步仍必须两映射实际第二START/STOP/释放及早期arm覆盖验证。
