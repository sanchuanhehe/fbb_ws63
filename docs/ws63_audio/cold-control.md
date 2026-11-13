2026-11-14增量：原加密timed COLD_CONTROL依赖/handler/版本保持。新增独立默认OFF
普通320B双周期baseline-journal仅复用固定控制记录及分批渲染，保留原父退休报告
门禁。详[stop-control-output.md](stop-control-output.md)，不可混同两种无线配置的
硬件结果；默认STOP历史过期仍FAIL。

# START 控制观察的冷输出与真实入口时间

接续05f7f832/b0e2966b。完整WS63 PCM goal ACTIVE；这是当前两段定时PCM的隔离候选，
不是M0～M5、AUTO、stereo5ms/30ms或新的无线能力。保留旧固件/失败及320B10ms、640B20ms
和1440B10ms mono对照。r1、2ms本地门槛、A/R/FT、PHY、B60ms、标准PCM字节均不改。

## 原问题与接入点

b0e2966b两映射的8次core完成入队→旧CYCLE_TIME.start_us观察14.959～15.467ms；后者
在event_inner START分支内，已晚于EVENT打印和栈检查输出，不是回调入口。两T第二流
首帧core完成比条件local r1早3429/3808us，派发却晚12155/11753us。实际ELF的
osal_printk→ConsoleVprintf→OsVprintf→UartPuts→uapi_uart_write有同步UART前沿；这些
证据支持优先移出观察开销，但没有把该整段或所有失帧归因UART，也不是物理时钟界。

新`--pcm-cold-control`必须显式搭配已批准的timed-restart候选，manifest
`pcm_cold_control_version=1`；缺省0保留b0旧行为。component.cmake对所有相关组件C施加
同一选择并链接ws63_control_journal.c。缺失依赖在创建构建目录前拒绝；对端版本必须
类型、值及前置START budget一致。不能用捕获到新文本反推已支持某无线档位。

## 所有权、范围与输出时机

- 只有实际Host任务，在已验证公开DISCONNECTED/parent attachment后begin，绑定core、
  parent、初始公开代次和任务。重复同一begin不清空；另一parent必须等旧记录已输出且
  严格更新。event/wire显式核parent，其他任务和ISR不能写/输出，重入不能修改记录。
- 只复制非SYNC正常完成事件、正常START/STOP的本地方法与SSAP请求/响应（含真实0c）、
  以及栈phase0～5。wire保存原始最多6B请求和6B响应，未触碰线上编码、标准PCM或密钥。
  immediate拒绝路径亦保留原始内容；未绑定stream的wire代次可为0，不能伪称正式媒体代次。
- 固定48槽；设计基数8完成事件+16栈phase+至多16条正常方法记录，留8条余量。每条48B，
  是控制观察值而非新增PCM队列。重试更多会饱和/丢观察，显式计数使证据无效；不阻塞
  协议、不分配堆、不覆盖前面的记录、不把返回失败改为业务成功。
- 保留既有steady phase6 first/last固定样本。故障/断链/恢复phase7～9及失败事件仍是
  原即时范围；本实验没有关闭故障或完整控制面的实时日志。其他CONFIGURE/OPEN等日志
  也不是本阶段宣称已全部消除的开销，更不能据此签Host最坏响应预算。
- flush必须同一任务、同parent、core实际DISCONNECTED、原生channel_released和原有
  timer_quiescent都成功。只检查，不取消/释放/伪造完成；不能在STREAMING/STOP过程中
  输出成功大报告。输出一次后保留值，新parent不能隐式丢弃未输出数据。
- 正常endpoint最终report先等待该真实媒体释放边界；保护条件仍不成立就不报告成功。
  发生业务故障则保留原故障汇总和未完成观察，不能为了dump强行释放资源或说账通过。

CONTROL_JOURNAL/CONTROL_RECORD/CONTROL_JOURNAL_END明确标识**延后输出**。每条有原发生
顺序seq、本机captured_us、parent、stream generation、类型及复制长度，后接原格式的
可读EVENT/方法/栈行。这是复制的观察文本，不是再次执行控制方法，也不是实时UART到达。
新独立解析必须验证整段、唯一序号、范围、父代次、文本类型与字节长度、无遗漏/重复/
live混入、最后真实RELEASE事件及无饱和/坏时钟；原线上事务/内容/迟到及质量检查保留。
不能把文本重排成成功，也不以该块的一致性替代实际协议成功或资源退休证据。

## START 时间点

保留旧CYCLE_TIME v2.start_us的**原赋值位置**；它仍是endpoint.origin，不重命名成入口。
新增CYCLE_START_HANDLER v1，只有显式cold版本读取：

| 点 | 源码/时钟语义 |
|---|---|
| entry_us | 实际event wrapper校验task/ISR后第一次TCXO读钟，在callback_depth及处理之前 |
| stack_before_us / stack_after_us | 原ws63_host_stack_checkpoint的调用前后；内含真实LOS_TaskInfoGet和固定快照复制，不输出UART |
| origin_us | 原endpoint.origin赋值，与CYCLE_TIME.start_us相等 |
| return_us | event_inner返回、callback_depth退出后的任务读钟 |

每条关联当前parent、START事件原generation和cycle。journal中真实EVENT复制须处于
entry→stack_before区间，phase3/point1快照须处于stack区间。另与CYCLE_START的真实
core完成入队点对照，分别报告core→入口、栈快照、入口→origin、处理返回观察跨度。
TCXO读钟和抢占仍有开销；没有物理H/E/WCET或跨端E2E证明。reference_us仍为映射后的
源生成时间，未借它保存这些新时刻。

## 验证与当前边界

复用test_host.py、stack_audit.py、verify_evidence.py及正常control_campaign，不另造
烧录/复位协议。新增模块所有权/复制/容量/坏时钟/重入/真实释放门禁测试、实际kernel
水位快照路由、实际core/endpoint两段流测试。源码模型不使用射频或真实SSAP陪测；不能
声称它完成GT-TE、normal SLE或物理交付。新增反例在冻结副本恢复热EVENT打印，两个
端点角色必须检出；不更改工作区或旧固件。

主机r2/r3 default304/pool305 ASan+UBSan通过；最终r4与SDK结果单独列入证据。r1因新测试
替身误加const不符合真实声明而编译失败，原源码/日志保留。第一次SDK编译链接完成后，
原source_job检查指出新增noinline改变了既有event内source-scope落点；已恢复既有回调
编译边界，仍核真实调用，不删source-scope检查。新冷输出边界单独核begin/event/stack/
wire/flush/实际released+timer+core guard以及render。GCC report.part.N等命名只在新冷
边界接受明确的源函数clone；旧PCM调用链判据保持不变。

软件/固件/静态审计/负例和工具结果将冻结在
artifacts/ws63-audio/cold-control-evidence-20261107-r1。新硬件未执行前保持未验证，不能
把304/305或文本解码通过当r1/时延/资源的真机通过。下一步两板交换角色，在同一无线与
播放基线下比较真正入口及超差；pending START的RX绝对deadline唤醒、正常参数更新/
在途代次、planner实测输入、安全负面/SLE/异常恢复与原长测继续未完成。

最终主机r4 default304/304、pool305/305通过，ASan+UBSan（ptrace环境LSan关闭），两端
实际core/endpoint模型均断言START/流中没有EVENT行，最后释放后恰好8条原完成事件。
冻结hot-output-negative-r1只恢复热EVENT输出、仍复制journal，两个角色均在首次START
检出event_lines非0而预期失败。模块另检出旧parent、ISR/其他任务/重入、复制后源改写、
容量超限/坏时钟，kernel水位模型仍按原7168/8192门槛失败；这些不是硬件执行结果。

SDK r2未进入设备：编译链接成功，旧admission审计要求report_totals或唯一report.part.N，
本候选保留了真实独立report FUNC。新增显式cold scope才允许该明确布局，仍从sized ELF
FUNC取指令，核pcm_endpoint_poll_owned→report→audio_backend_stop_snapshot；默认旧scope
不接受。单元反例覆盖缺少caller、缺少真实snapshot及把call放进函数尺寸以外的数据区。
对未修改的r2 ELF重查admission13项和PCM112项均有效，原失败记录保留。新的正式r3
构建使用更新审计器，不修改或覆盖r2；最终SDK/哈希/栈/内存以证据proof为准。

最终工具回归155项通过（含service_timing_evidence的新cold布局反例）；缺少显式cold
构建选择、跨版本/类型、重复/遗漏/乱序metadata、live混入、错误长度/phase时刻/释放
事件均不能取得观察一致性。不会据此更改原control-result或M0～M5质量门槛。

正式SDK r3两端完成，528/528及530/530文件哈希匹配；290份组件C/H/CMake与当前源码、
default/pool主机r4冻结输入逐字节一致。signed SHA-256 node1：
3be2dde2e42628c319842348932f0a034e614447cfefac7b6a127f6d6de7052b，node2：
3eb71dcbc7203e887131d8714b2f66a2b0b8d3eea0e4c6628c37a462d139ffde。
复用stack_audit核选定OPEN驻留2752B；入口event48、stack_snapshot80、journal event32/
stack16/wire64/flush64、冷report144/render32B，ROM/间接调用和上下文保存仍独立未知。
组件SRAM输入159308B、RW159280B，较b0增加2440B；非SRAM代码/只读222819/222957B。
不把这些数混为整机RAM、动态资源峰值或完整栈界。软件阶段尚未新烧录，板仍b0 G305/T301；
新硬件及水位/正式callback、原判据结果将在独立hardware证据中记录，完整goal ACTIVE。

## 66069291 真机：热输出减少，但 RELEASE 回归失败

上述“尚未烧录”只指软件阶段。随后使用r3两端镜像、实际66069291源码，在
control-cold-control-g301-20261107-r1、control-cold-control-g305-20261107-r1执行角色交换；
每端两次配置3000ms源窗口，窗口之间没有复位/调试器注入；每轮60s是捕获窗口。
两轮原control均FAIL：两个G端RELEASE超时-8/FAULTED，两个T端本地释放正常。
因此两板软件启停/正常释放整体**不通过**，不能只报告T端journal解析成功。

| 观察（两轮合计） | 实际结果 |
|---|---|
| native接受/装载/安全退休/Host取回 | 2411，各账相等，全部TX UNCONFIRMED |
| 内容正确正式应用回调 | 2375；零内容错误、零重复；非99.9%验收 |
| 实际数字sink返回 / 回调后STOP取消 | 2339 / 36，合计2375；无回调后播放过期 |
| 补零 / 应用超过条件本地r1+2ms | 20 / 62，分别保留，不改成功判据 |
| native异常描述符 | 20条（8001:13、8008:5、a000:2），非逐SDU空口丢包结论 |
| native已入队总数 | 2391；源−队列20仍UNKNOWN，与20异常记录数相等也不证明因果 |
| 真实每源首末跨度 | 2.989991～3.029113s，不是持续60s或长测 |
| Host实测峰值 | 四端3448/8192，overflow0；不是全路径上界 |

实际源范围另以proof逐方向为准：最短2989991us，最长3029113us。最终公开TX/RX/native
RX/TXPD/缓冲占用0、credit2；G故障清理仍需与正常RELEASE分开。原生安装/密钥退休
检查G端因故障状态不通过，不能把资源为0改称M4正常清理。无新LA、跨端物理误差界或E2E。
两个T端完整journal分别34条，丢观察/坏钟/非法0；实测START入口→origin189～538us，详
独立观察。两个G端故障后未输出journal，不能重排或合成UART补齐证据。

结束全部采集后只对G305作一次halt/cache-sync/AP1读取/resume取证，读取ELF实际journal
地址0x00a22608、2360B，SHA256 a444983b57b1988e5bea1cb516793705b4c26e458adb0d0990bd1dcb6c0b5be4。
结合该ELF DWARF的32位指针/短枚举布局解出36条、flushed=0，末条phase5/point0，
没有RELEASE完成；解码结果不是正式回调或正常journal成功。取证无复位/烧录，位于性能
测量窗口之外；OpenOCD已发resume，未另证恢复健康，不声称运行状态完全未受影响。
首轮G301没有保留RAM，明确未采到。随后设备仍660r3 G305/node1、T301/node2。

可复现入口：cold-control-hardware-evidence-20261107-r1/proof.json、index.json及verification.json
（103/103完整性匹配），链接原始campaign/flash/selected UART、独立解码、两角色原FAIL及
cold-control-fault-journal-305-20261107-r1；其中driver保存命令和原始输出，软件镜像哈希
沿用上节。独立分析不把失败观察改成通过，physical_bound_verified/full_acceptance均false。

### 新缺口与下一小里程碑

本机core/audio_ssap.c的respond仅修改保留TX槽，真正send在下一次正常audio_ssap_poll。
实际audio_service_session_channel_poll在退役时先输出ledger/radio大报告，后respond；
同轮公开RELEASE完成后endpoint又一次性输出整个journal。媒体已释放门禁未包括本地
SSAP待发送响应，允许观察输出阻塞必要控制进度。两G缺RELEASE响应且超时与此一致；
UART捕获timeline为空，没有物理输出时长证明，也不排除其他并发原因。

下一补丁增加独立的**本地控制队列空闲**查询（不是RF确认，也不替代full quiescent），
等待真实respond被正常Host poll下交；把媒体退役大报告移到该门禁后，将journal分成
每Host轮一个有界记录。保留正常poll/2s超时、真实资源与任务/parent门禁，不递归泵栈、
不强制清队列。新输出版本显式区别v1，允许普通Host控制在记录间正常前进，旧失败和
旧解析保留。然后复测两角色正式回调/启停，后续pending START RX唤醒/正常更新/planner/
物理时延及原M0～M5继续未完成。

## 接续修复：cold-control v2，本地控制进度与有界日志

现有--pcm-cold-control构建入口现在选择manifest pcm_cold_control_version=2；v1固件、原始
FAIL和解析保留，缺省0仍是历史热输出。不得把v2规则自动套到v1或只从文本推断版本。
配对版本必须类型/数值相同且保留START budget1/timed-restart所有既有依赖。

平台ws63_native_ssap_local_idle只读核对真实Host任务、LCID/generation/native指针、
连接状态及上下文故障；逐项检查core本地/对端事务、TX/RX、保留响应、通知/三类重组、
原生委托/FSM信封、CS事务/任务链/active位。respond被接受后仍BUSY，只有后续正常poll
真正下交且本地状态空闲才OK；NO_CREDIT仍保留队列。OK不是DLI安全退休、RF确认或对端
收到。原ws63_native_ssap_quiescent完整退役规则未放宽，仍拒绝活绑定。

服务audio_service_session_report_ready按原parent、任务/工作/回调、AP/media释放、follow/
保留响应/本地请求/fault以及该local-idle查询给出门禁。正常父连接已实际关闭时还要求
旧媒体完整静止及SSAP真实detach。只检查，不递归poll、不提前回应、不取消对象、不改
计时器或代次。原2s期限不变，失败仍失败。媒体退役小摘要继续即时；大段admission/due/
radio-review移至既有最终media/security静止报告钩子，旧非cold构建输出时点保留。

journal每次调用最多输出一个header、一个metadata+原始值行的完整配对或一个END；
进度中返回BUSY，由正常Host轮次继续poll SSAP/LLCP/媒体与应用。48条容量不增，记录
输出开始后冻结，不追加覆盖；重复/非法写入、饱和、坏时钟必须让观察失败。每个批次
重新检查core DISCONNECTED、report_ready和原timer静止；不是单次授权后不再查。
版本2的END重复完整损坏计数，防止输出中异常被早期header掩盖。一次有界记录仍可能
同步等待UART，未宣称printk时间上界或清除了所有不可抢占工作。

解析v2允许正常控制行出现在完整记录对之间；metadata和值中间插入其他AUDIO行、缺失/
重复/乱序/跨版本/损坏计数/热EVENT混入仍失败。所有原全局FAIL/逐流/内容/协议超差及
资源判据保留，局部journal一致不覆盖control结果。CYCLE_START_HANDLER/源origin/
reference_us/标准PCM字节/r1/2ms/B60ms/无线和credit数均不变。

新增测试单列真实native_ssap的defer→respond入槽→分配不足→正常poll下交、本地空闲与
完整quiescent区别；服务门禁用真实服务源码及受控已释放状态检查任务/旧代次/跟随/
响应/资源/fault/关闭父连接，非射频证明。已有journal/栈/两角色endpoint模型改为逐轮
输出，控制待发时不得输出；冻结负例继续检出缺门禁。默认305、1440池306项ASan+UBSan
通过（最终r3）；r2相同功能结果保留。SDK r1编译链接完成但helper内联产生重复ledger
调用，使既有terminal顺序审计失败，未烧录；固定冷报告函数边界后r2只因callee实际
GCC .isra.0克隆而失败，亦未烧录。新审计仅对cold边检查真实直接/尾跳指令、已定义目标
地址及明确命名clone，不把注释/数据/未知间接跳转当见证；默认旧边不改。

新版软件冻结、SDK和硬件结果在后续独立证据记录，尚未通过的M0～M5、AUTO预算/正常
更新、pending START RX唤醒及物理时延均继续未完成。不得把本次本地控制调度修复当作
r1容差、传输质量或30ms低时延已经解决。

最终control-progress软件证据：host-control-progress[-pool]-20261107-r3分别305/306通过，
工具control-progress-tools-r2.log为157通过。冻结no-fence-r2仅保留媒体释放检查、去掉
本地control gate，实际在控制待发/零输出断言预期失败；r1较早在媒体释放检查失败，
两者作用点分开保留。link-fixture-r1误将call和定义地址同时替换，反例未生效；改为仅
错call地址后反例检出，保留原夹具/日志，不是硬件问题。

正式SDK build-control-progress-node{1,2}-20261107-r3通过（前两失败SDK未烧录），每端
116项PCM调用链和原延后报告/其他构建审计通过；signed SHA256分别为
45261468430ed6da4610f30f06df4ac8cdd80b18adf9539f0dae989af23940c6、
628139cb0983eb2eab8f6a73cb05c16b1e324920388a6a074436a45d35a885f4。
选定OPEN仍2752B，新增report_ready32/local_idle16/retired_detail48B入口，journal flush64B。
组件SRAM输入159316B、RW159288B（较v1+8B控制观察游标/状态对齐）；非SRAM代码/只读
223397/223535B。不是整机RAM、完整调用链/ROM/中断上下文上界。

可复现入口control-progress-evidence-20261107-r1，保存源码/命令、两端manifest/哈希、
静态审计、原失败SDK和模型、负例、工具及完整性索引。该软件里程碑尚无新硬件通过，
下一步用此提交做同参数双角色回归；原v1 RELEASE失败不撤销。

## 4c0ea0de v2真机：两映射正常释放，质量仍FAIL

使用上述r3两镜像，control-control-progress-g301-20261107-r1与
control-control-progress-g305-20261107-r1分别G301/T305、G305/T301。两次采集/烧录全部
正常终止；按实际reset_offset选择唯一boot，不取“最后一个看起来成功的boot”。每端
两段配置3000ms源窗口，中间无复位/调试器改状态，源首末2.989816～3.029172s。捕获
60.199/60.018s不等于连续PCM时长。每方向100SDU/s、48kLE24mono1440B10ms、4MHzMCS10、
原A8/R6/FT1、双向14/13槽、B60ms/r1+2ms及v3声明H3000/E0均不改；这些声明不是已证
Host/物理误差上界，也不替代320B基线或stereo5ms≤30ms目标。

| 方向（两流合计） | 源实际生成 | 正式有效 | 数字sink返回 | 回调后STOP取消 | 补零 | APP超条件本地2ms |
|---|---:|---:|---:|---:|---:|---:|
| T305→G301 | 604 | 587 | 577 | 10 | 9 | 5 |
| G301→T305 | 600 | 597 | 589 | 8 | 3 | 5 |
| T301→G305 | 606 | 595 | 585 | 10 | 3 | 4 |
| G305→T301 | 600 | 597 | 589 | 8 | 3 | 94 |
| 合计 | 2410 | 2376 | 2340 | 36 | 18 | 108 |

四端真实正常RELEASE完成(state0/gen4)、END fault0、journal完整无损、两个START/STOP/
同一ISO与最终资源账的独立观察均一致；本候选两G未复现v1的RELEASE -8。但只有每映射
一次有限回归，不是1000次启停或故障恢复可靠性证明，也不宣称已排除所有超时原因。
原control-result两轮仍FAIL，原质量验收器未改。四端journal分别40/34条，应用内容错/
重复0；最终公开池/native RX/TXPD/缓冲0、credit2。原生安装/安全私有状态正常退休观察
亦通过，但不是完整M4安全、MIC负面或普通SLE验收。

源2410＝native入队2392＋队前差额18 UNKNOWN；2392＝Host STOP门控12＋装配器STOP
取消4＋正式2376；2376＝sink返回2340＋正式回调后STOP取消36，回调后过期0。
TX native接受/装载/退休/取回2410相等、无残留，全部仍UNCONFIRMED。18条native异常
签名8001:15/8008:3，与队前差额18相等也不能证明逐SDU因果或把它们改名空口丢包。
补零18同样不是这18条异常的逐帧关联证明。所有这些分账与质量判据分开。

6个装配器迟派发按既有v3剩余播放预算保留并正式交付；没有更改策略、缓存或门槛。
APP超差108（T301两流50/44）继续保留，不能因为装配器迟派发只有6就把其余计数推断
为空口丢包或某个唯一Host原因。各指标时钟/投影/观察边界不同，尚需序号关联核对
原生RX→完整SDU→公开派发→正式回调的实际等待；本轮没有解决这个质量问题。
全源计数的正式比约98.59%，是含启停边界的有限观察，不是稳态99.9%测试；不以减少
某项丢弃或恢复RELEASE来宣称交付达标。

8次真实START入口→origin188～360us，core完成→入口69～105us，栈快照120～291us，
回调总观察217～394us；比原热输出前缀缩短只是本机有限样本，不是WCET/H误差界。
四端Host peak3448/8192、overflow0。CONSUME_RETURN观测的**本机软件完成→消费回调返回**
为59821～63030us，tardiness最大2303us；不是源生成到消费的跨端延迟，也不代表所有
2340帧都在计划播放时刻前完成。无新LA波形/物理校准，E2E100ms/30ms仍未证。

证据control-progress-hardware-evidence-20261107-r1/proof.json及index.json，102/102
完整性匹配，连原flash/manifest回执/原始UART、独立逐流/内容/资源/签名与真实源跨度。
复现命令保存于该目录campaign/analyze/freeze驱动及各run campaign.json；均以正常
控制/应用接口判断，图像SHA与软件节相同。当前两板为4c0ea0de G305/node1、T301/node2，
源及采集已终止，正常释放，无新GPIO/音频外设/逻辑分析仪操作。

下一安全小里程碑：关联尚未解释的APP交付超差和pending START已安装RX的绝对唤醒
门禁（当前next_receive/due pass仍只允许STREAMING）；保留真实parent/security/状态/
代次/取消复核和旧对照。然后继续正常更新/在途过渡与业务planner共同预算，不能仅
改r1/2ms、增缓存或把本轮样本最大值作为H/E保证。M0～M5、安全负面/普通SLE、失步/
远端复位恢复、长测及新增低时延业务目标继续ACTIVE。
