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

## 71bd509c v2真机：过渡修复通过，早期arm尚未覆盖

两映射control-pending-start-g301-20261107-r2、control-pending-start-g305-20261107-r2均已
完成。四端正常第二START/STOP/最终RELEASE、完整journal/逐流/资源独立观察一致，未
复现v1的接受→bind STALE。每端仍两段配置3000ms，源首末2.990234～3.029260s；
60.174/60.194s仅采集窗口。镜像为上述r2 SHA；同1440B/10ms mono、4MHzMCS10、A8/R6/
FT1、14/13槽、2ms本地门槛及B60ms，未改变标准PCM或无线协商参数。

| 方向（两流合计） | 实际生成 | 正式有效 | sink返回 | 回调后STOP取消 | 补零 | APP超条件2ms |
|---|---:|---:|---:|---:|---:|---:|
| T305→G301 | 604 | 596 | 586 | 10 | 0 | 9 |
| G301→T305 | 600 | 600 | 592 | 8 | 0 | 3 |
| T301→G305 | 606 | 595 | 585 | 10 | 3 | 6 |
| G305→T301 | 600 | 594 | 586 | 8 | 6 | 3 |
| 合计 | 2410 | 2385 | 2349 | 36 | 9 | 21 |

TX接受/装载/安全退休/取回2410相等，全部UNCONFIRMED。2410源＝2401 native入队＋9
队前UNKNOWN；2401＝Host STOP门控12＋装配器STOP取消4＋正式2385；2385＝sink2349＋
回调后STOP取消36，过期0。9条masked异常（8001:6/8008:3）、9差额及9补零数相等，
仍无逐帧因果证明。仅1个装配器迟派发沿用原v3保留，正式APP超差21仍保留，不能把
余项归为无线。内容/重复0、最终公开/native RX/TXPD/缓冲0、credit2。两轮原control
仍FAIL；全源有限观察正式比约98.96%，非稳态99.9%、长测或安全/SLE验收。

**早期arm硬件未覆盖：**8条CYCLE_PENDING_RX version2，queries合计368，eligible/
arm_requests/due_passes/guard_busy/errors全部0。此版本的`empty`字段实际是API返回BUSY
的聚合（接受但backend未派发、未bind/未安装、状态不符或无held target等），不是逐次
采到native/装配器队列空的计数。不能从368次BUSY断言没有早期帧或定位了哪个门禁。
本轮只证明正常查询/二次START过渡不再误报STALE，不能将零arm当早期timer路径通过。
同代次租约、guard BUSY计时及START前仅入池的分支目前仍以模型/静态证据为限。

四端Host peak3448/3448/3448/3620，overflow0。8次真实START core完成→入口77～404us、
入口→origin196～217us、栈快照119～143us，总回调227～246us；是本机有限样本，非H/
WCET。完整重组前沿观测complete_before_us→消费回调返回59.923～63.239ms、最大tardiness2345us，不是
源生成→sink E2E，也不能把2349全部称为在计划播放时刻前完成。无新GPIO/LA/物理校准。

证据pending-start-hardware-evidence-20261107-r2/proof.json、index/verification，108/108
完整性匹配，包含真实flash/manifest回执、原始UART、逐流独立校验及v1失败引用。本次
配对expected_boards实际携带START/cold/pending2版本；没有重写旧capture。两板当前
71bd509c G305/node1、T301/node2，源/采集已终止，正常释放。

下一步先用明确隔离的受控Host完成延后场景，保持真实协议就绪/原2s期限/正常取消，
验证有held RX时的pending arm和“完成前无正式回调”，按负面/压力结果单独报告；不
用移动r1、增加缓存或伪造成功来制造覆盖。随后继续稳态APP/Host入口墙钟等待的序号
关联，正常0x25/26更新/新旧在途时间轴及业务planner预算。M0～M5、AUTO/低时延新目标、
失步/远端复位/安全负面/普通SLE/1000启停/100恢复及长测仍未完成。

隔离早期RX覆盖接续：实际协议ready后仅node2延后本地START完成25000us，原期限/正常
检查/r1/2ms/B60ms不变。显式hold1、before/after计数及同代次timer/正式sequence见证
分别判一致和已覆盖，不伪报正常质量通过。实现/软件证据详start-completion-hold.md。

6eeb1c7b受控完成延后两映射已结束且FAIL：held端pcm_due_entry -4是正常pending START
BUSY被早期due误当故障，冻结旧模型两node复现；不是STATE或无线失败。四端最终故障
退休资源0/credit2，不等于正常RELEASE。详start-completion-hold.md及103项原硬件索引/
partial-index；完整两流统计null。下一修复pending due仅搬RX，原正常poll推进完成，
保留其他错误和原期限。未完成goal/旧质量失败不变。

接续ed97013a：pending due只执行原channel RX搬运，不额外pump public core；真正
START完成留在后续正常Host轮。其他错误/guard计时/期限不变，未把BUSY统一改成功。
真实backend BUSY桩的默认329/大池330模型及两个恢复旧策略负例通过；SDK/硬件另验，
详start-completion-hold.md修复候选，完整goal继续ACTIVE。

b9027f68压力两映射完成：未复现early-due BUSY故障，四端RELEASE事件/资源0存在；
G301冷journal第17行被xo日志插入，独立观察保持FAIL/完整pair null。正式2359、sink2324、
STOP取消35、补零14、APP超差9，2397TX全UNCONFIRMED。early arm10/due7但held accepted0/
无当前timer firing，覆盖未通过。实际after_source会取消pending arm，冻结两node复现；
下一修尾钩子保留同一绝对target。详start-completion-hold.md；goal ACTIVE。

接续752a0abe：after_source按fresh pending查询保留同代次原绝对RX target，不再因
未STREAMING直接取消；空target/STOP/故障仍取消，STREAM源重设不变。模型333/334、
旧策略两node反例、旧ELF准确缺边拒绝及新SDK130/131 link通过，工具199通过（初次
AST夹具NameError及修正保留）。详start-completion-hold.md；新硬件覆盖尚待验证。

422cf60f同镜像G305/T301 reset-only重试r2正常释放/独立账一致，原ENABLE STALE失败及
质量FAIL保留。T301第一流实际入池2/发布前回调0，新代次firing+完成后同seq；与首轮
T305第二流合为两板各一流见证，整node两流覆盖仍false。1201源/1185正式/1167sink/
18STOP取消/8补零/26APP超条件2ms，1201TX全UNCONFIRMED；非连续60s或E2E。backend
完成发布和正式START回调已分开，两个选中RX入口晚于START回调返回77/70us。证据
repeat index70/70+局部时间补充4/4，详start-completion-hold.md；下一细分ENABLE STALE
返回点及AUTH IRQ排除区间，再正常更新/planner，完整goal ACTIVE。
