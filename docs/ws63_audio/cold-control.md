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
