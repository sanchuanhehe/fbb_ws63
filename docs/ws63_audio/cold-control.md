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
