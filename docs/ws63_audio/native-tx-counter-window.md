# 原生TX组额度、载荷编号与资源退休

2026-11-04，前序05418b1ef。当前4MHz/48k24双声道/5ms与业务AUTO goal继续ACTIVE。
本阶段把有界组内新PDU分配接入实际owned TX生产器，不以此开放双SDU服务或判M0～M5完成。

## 本机证据与纠正

固定WS63库libbgtp.a SHA256
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
复用`artifacts/ws63-audio/abi-psk4m-opportunities-20261104-r1/`，独立核对原库及以下四个
函数输出哈希与旧result.json，未重新拆参考全库：prog_hci_data、cal_basecnt、set_basecnt、
config_tx_flush_time。Hi3322的顺序计数和共同资源退休仅作行为参考，不移植其偏移。

| 证据 | 实现决定／尚未证明 |
|---|---|
| cal_basecnt读取env164及232/236，计算`max(E+1-FT,0)×BN`，没有逐调用递增 | 它是事件状态的函数，不能当新PDU编号分配器 |
| 原厂prog_hci_data+0x98..0xbe给每个新输入复制env224/228并逐输入加一 | owned路径必须显式提供不同的新载荷编号；不能循环调用同一cal_basecnt重复赋值 |
| START先配置SED基数，再递增env164；owned counter_finish补16bit进位 | 保留前增SED和后增软件两种域；当前FT1/step1下差BN，不能把软件值直接叫空口nonce |
| set_basecnt+0x36..0x7a写TX64/66/68及RX70/72/74低7位 | 当前实际载荷编号域39bit；检查完整新PDU组及描述符值，不截断回绕 |
| update_dataid以aux编号减后增cal_basecnt，取低5位；实际SED基数可读 | 第j个新PDU用软件基数+j，正常原生PD序号应为j，记录实际SED基数+PD序号并核对 |
| 原厂逐输入调用config_tx_flush_time第三参均0 | 仍传0；它不是已证明的组内SDU序号，本阶段不声称第二个SDU期限执行完成 |
| 已有14/13、15/13短测的TX_STARTUP里packet与wire相差1 | 交叉支持已运行BN1域差，不证明BN2 RF执行或每次硬件取数 |

审计纠正：旧`tests/test_native_tx.c`的cal_basecnt stub每调用一次counter++，与原函数不符，
会掩盖同一组重复装载时得到同一编号的风险。现在stub为纯函数，测试驱动显式推进组，
空组也推进；另有不推进组的重复生产调用。原测试结果保留，不将其称为旧nonce证明。

## 实际生产路径的改变

`platform/ws63_native_tx.c`仍保留原厂描述符reconfiguration、init/program/flush/退休入口，
所有新状态属于一个受IRQ锁、句柄、代次和Host所有者约束的path；不新增无保护共享static。

1. OPEN在分配之前和发布之前检查FT1/step1、BN在1..实际2个credit内、NSE≥BN；
   分配期间改变BN则STALE并完整回滚。正式native binding仍只接受BN1/FT1，未删准入限制。
2. 生产器最多扫描／处理2个已复制的QUEUED PDU，按提交顺序选择；无逐PDU堆分配。
   cal_basecnt和实际SED基数分开读取；39bit、整组范围、BN2对齐、域差及历史单调性
   在写新描述符前检查。BN仅1/2，用bit检查对齐，不引入64bit除法到IRQ。
3. 同一组保留used，给新PDU分配ordinal0/1，软件基数+ordinal放aux；原生填PD后
   检查实际PD序号及SED+序号与预期一致。编号在发布前烧记，void原生函数没有安全回滚信号。
4. DONE→FREE、Host取完成、pause/resume均不重置used。同组重复生产只报告quota等待，
   不因为收回credit就再次使用编号；下一组可使用新的基数，回退／错配则故障。
5. 未下交的过期副本按原TIMEOUT释放，不占新PDU编号。读取／安全状态出错后停止继续
   装载，取消尚未下交的副本；已INFLIGHT对象继续保留，等待真实底层退休及任务取完成。
   计数故障、竞争生产器及重复释放故障显式通知Host工作任务；`ws63_native_iob_fail`
   本身只锁存错误，不提供唤醒，不能据它存在便假定故障回收会立即执行。
6. 无应用ISR回调、无逐帧打印。新增`TX_COUNTER_SCOPE`只在已有任务退休报告处输出一次，
   包含groups/quota_waits/faults/BN/used/batch_high及两种基数。统计回绕不授权重用编号，
   真正授权状态是独立的have_counter、wire_base和used。

credit语义没有改：接受、停止引用、安全退休、空口结果和正式对端交付仍分账；
真实活跃链上的退休仍TX_UNCONFIRMED。失败／未知不阻止已安全退休资源被Host收集后归还。

## 范围和重要未知

这是**新PDU分配和资源所有权**实现，不是双SDU服务或完整nonce/RF证明。
实际plan/native/config/source/接收映射仍限制单SDU/组、new1、FT1，5ms stereo没有入能力。
私有接口的双PDU模型不会旁路这些正式守卫；不能通过直接改两端env启用业务。

两个已生成PDU的顺序队列不自动说明它们属于同一标准收集窗口。仍要补：
SDU源相位／收集cutoff、每片时限与数据ID的关系、原生flush实参、双机会实际消耗、
空批次／缺片映射、RX两SDU序号与时间关联、非零A/R的交付执行和有限重传。
本阶段对同组新PDU编号作保护；跨组原厂reconfiguration、硬件重传／ACK抑制及旧描述符
实际取数行为没有全量捕获，不能据四帧或本算法宣称所有空口nonce、MIC或重传已验证。
长时间INFLIGHT原始观察和两credit模型保留，不以未知描述符位强制归还或假装已发成功。

## 验证与证据

```
python3 tools/ws63_audio/test_host.py host-tx-counter-batch-20261104-r4 --sanitize
python3 tools/ws63_audio/test_host.py host-tx-counter-batch-pool-20261104-r3 --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
```

默认177/177、大池178/178 ASan+UBSan通过。新24项plain/secure实际C生产器模型覆盖
双PDU、同组重复调用／credit收回、pause/resume保留额度、过期不分配、32bit进位、
39bit边界、基数回退、配置错配、原生读回错配、安全状态中途变化、停止保留资源及
分配期间重配置回滚；stub不再每次cal调用递增。其余单包／容量／对齐及长持有回归保持。
98项相关工具测试通过：39 observation、11 PHY、33 profile、8 campaign、7 stack。
同一修正后的重复组fixture独立编译前序05418b1ef生产器，触发断言失败(SIGABRT)；
当前生产器通过，日志及两条精确编译／执行命令保存在`negative-control/result.json`。
这是模型对真实缺失守卫的反例，不是前版硬件nonce捕获或射频事故结论。
旧14/13和15/13四份硬件观察JSON与原报告逐对象相同；新字段只由显式manifest启用。

`pcm_tx_counter_window_audit`要求两端一致并属于正式PCM应用构建；`phy_evidence`
仅对新声明的构建要求TX_COUNTER_SCOPE、相同child代次的TX_LEDGER及4个不同编号的
原始TX_STARTUP见证。逐项核对两种域、范围、分配组上限和正常资源收支；本轮实际
正式profile期望BN1。缺失／跨代次／重复／错误拒绝，不从UART推断新能力，不改原
control-result总判据。旧报告不追补新字段，也不把提交／controller统计当对端交付。

源码／主机快照／原库哈希／工具日志／SDK和静态审计的索引为
`artifacts/ws63-audio/tx-counter-window-evidence-20261104-r1/`。SDK／硬件后续结果另记，
模型通过不作硬件通过；原安全、恢复、SLE、30ms/99.9%、角色长测与M0～M5均保留。

两端正式SDK（不含烧录）：node1 `build-tx-counter-node1-20261104-r3`，signed SHA256
`80fb59eb12110dbe2b4f6915f542a8c24de2a46cb63d23bc2d81f8d2b39f64ad`，387项清单；
node2 `build-tx-counter-node2-20261104-r2`，signed SHA256
`c61b3197dfb3ff5d16335c77b065f402a97a43187fcc4e693bb9b764a383999c`，388项清单。
逐项哈希一致。较早r1/r2为补OPEN提交复核／显式故障唤醒之前的中间构建，保留未烧录。
精确构建参数与上一14/13诊断相同，包括3s源、fresh配对、secure PSK4M、align4及60ms缓存；
本次不改变无线参数来掩盖计数故障。

`stack-tx-counter-node1-20261104-r2`：所选OPEN驻留2720B／构造2880B不变；
TX producer入口由80增至128B，OPEN自身48B；不是IRQ或整机峰值证明。
组件SRAM输入123268B、RW123254B、非SRAM代码/RO144285B；比14/13旧候选增加216B，
分别audio_control40B、session120B、TX56B（窗口状态及受控统计副本）。
不包含厂商全栈、Host栈/堆/对齐/Controller EM，未冒用旧固件实际水位为新候选通过。

## 7c3f3802实际单包硬件回归与角色交换

仅在无其他运行实验时刷写上表两份镜像，四次nRESET/flash均exit0；角色交换不重建。
两轮各请求3s、1440B/10ms、48k24mono双向、secure PSK4M、14/13、60ms缓存，
不是本期最终5ms stereo，也不是45s连续源。目录前缀artifacts/ws63-audio：

| 完整采集 | 物理G/T | 正式RX回调G/T | 有效消费G/T | 补零G/T | 原生RX错误G/T |
|---|---|---|---|---|---|
| control-tx-counter-g305-20261104-r1，45.149736s | 305/301 | 298/296 | 292/293 | 2/4 | 2/4 |
| control-tx-counter-g301-20261104-r1，45.136756s | 301/305 | 299/300 | 293/298 | 1/0 | 1/0 |

四端END fault0，正式内容错误／重复／乱序／公开溢出0，源拒绝／跳过0。
正式RX减消费6/3与6/2均由cancel_after对账，expire_before/after0；补零不计有效接收。
G的公开ingress299/300=正式298/299+停止状态拒绝1，service STOP均丢3。
各端分层守恒检查true；独立4帧CRC witness/端一致，不是全量外部载荷捕获。

新counter观察的实际结果：

| 端／轮次 | 接受=装载=退休=Host取回 | groups | quota_waits／faults | 末次descriptor／wire base |
|---|---|---|---|---|
| G305首轮 | 300 | 300 | 0／0 | 314／313 |
| T301首轮 | 304 | 304 | 0／0 | 318／317 |
| G301交换 | 300 | 300 | 0／0 | 315／314 |
| T305交换 | 305 | 305 | 0／0 | 320／319 |

四端new_packets=used=batch_high=1；实际原生PD回读守卫未报错，明确处于单包路径。
新`native_tx_counter_observation`检查所属child代次、窗口／范围、4个不同原始TX见证、
两域差1及正常退休账，`tx_counter_pair_observed=true`；wire／PHY／发布／正常child／
正式1440观察也true。没有将两个域改为相等，也没有依赖实验载荷的私有编号。
raw group80/event27/first14、预约G27/T31、NSE1一致；SED91仍保留0并标未知。

T TERM得到ACK、G收到TERM，父／子正常退休；public TX/RX、native RX、queued/
inflight/done、TXPD及buffer均归0，free/credit回到2。原controller返回的逐包空口结果
仍UNCONFIRMED；两轮原control-result unsupported/FAIL、campaign exit1完整保存。
独立窄观察不提升其总结果，更不能把资源退休当对端交付。

共享Host峰首轮3220/3192B、交换3192/3192B，容量8192、overflow0；phase0..6及8，
未覆盖故障／恢复7/9或所有IRQ上下文。native callback有界采样最大271/312us及
267/308us，采样策略不完整，不能作为执行上界。未校准本地RX→消费最大60696/61719us
及60650/61269us；无外部LA，不判端到端30ms/20ms通过。

完整固件／源提交／烧录元数据／原UART／原FAIL／独立结果／文档快照索引：
`tx-counter-window-hardware-evidence-20261104-r1/`，引用本节软件5710项哈希索引。
本轮结束已安装G301=node1(`80fb59eb…`)、T305=node2(`c61b3197…`)，PCM正常停止。
没有外设、GPIO标记、I²S或模拟音频操作。

通过范围是**新分配守卫的单包硬件正常回归**。双PDU／重复生产／边界及异常回收的
新路径目前只在主机模型执行，未硬件注入；24项模型不可写成24项真机通过。
下一阶段继续标准收集cutoff／A/R交付执行、两SDU数据ID与RX时刻映射、flush／供给／
39bit组进位边界的实际多包准入，再接业务planner和正常切换。不得直接删new1限制。
原M0～M5及30ms/99.9%、安全负面、恢复、普通SLE和长测仍未完成，goal ACTIVE。
