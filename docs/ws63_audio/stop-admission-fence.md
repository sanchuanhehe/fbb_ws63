# 公开 STOP 与本地周期 RX 的准入栅栏

2026-11-06 接续v2：下面v1硬件缺少公开STOP接受区间的问题已补齐；两角色有限硬件核对见
文末a4e269ea记录。质量/完整M0～M5仍未通过。
core在实际发布STOPPING前/后各读一次本机时钟，保存代次/token；原请求截止时间不变。
`audio_backend_stop_snapshot`在同一锁内返回最后接受记录及当前state/generation/active。
拒绝/重复请求不覆盖原记录；STOP完成、RELEASE和rearm不把历史时间改成新代次。
零/回退时钟显式无效，不撤回已经接受的STOP，不伪造时间或完成。

正式接收栅栏使用这一原子快照，替代先后两次读取代次/状态；正常帧不新增读钟。取消时
两次原清理时钟仍独立保留。`RX_ADMISSION_SCOPE version=2`及manifest
`pcm_stop_admission_version=2`与历史0/1区分；新旧版本不能成对混用。
`STOP_ACCEPT version=1`冷报告是core-lifetime最后一次真正接受记录，既不归到某个父连接，
也不表示协议停止/退休；只可按实际代次/token与同板记录关联。T侧即使没有触发本地栅栏，
也能报告其公开STOP接受记录。`reference_us`等音频源时间字段未挪用。

每个取消副本相对接受区间[L,U]和本地目标D/截止E独立分为：

- U<D：停止确定早于该目标。
- L>=D且U<E：停止位于本地交付窗口[D,E)。
- L>=E：截止时间在停止之前已经到达；`late_ready`另外保留其中已完成装配/状态VALID的数目。
- 跨越边界、无效时钟或非timed装配器：UNKNOWN。

恰好E采用原本地now>=deadline规则，落入第三类；区间跨E不能强行选一侧。
这只是同板软件边界和条件投影的比较，不是物理时钟误差界/标准统一容差；装配VALID也
不证明业务PCM内容已通过正式回调校验。四类之和等于本地取消数，`late_ready`是第三类
的子集，不能再相加成新的丢包分母。原periodic dispatch/Host late计数保持原单位；
取消发生后不会伪造一次回调来增加这些计数，取消也不会变成成功交付。

固定首4个`STOP_CANCEL`保存各自parent、stream generation、token、closure、SDU group、
目标/截止、接受区间及ready/status/分类；未采到的副本只计总数，不冒称全量逐帧关联。
样本预写到该channel拥有的固定元数据区，只有原rx_stop成功且取消数一致才发布计数。
失败/活跃借用仍保留资源并走fault，不能发布取消成功。无新载荷副本、队列、堆或ISR应用逻辑。
冷报告拆成独立小函数，避免大printf参数栈框抬高整个OPEN路径。

离线receive-admission命令自动识别1/2；campaign要求匹配声明版本。工具独立重算分类、
取消分账、首4样本子集和最后接受记录，检查代次/token及时间一致性。R1失败旁路解释
仅在存在新STOP_ACCEPT时新增BEFORE_PUBLIC_STOP/AFTER_PUBLIC_STOP/BRACKET_BOUNDARY，
不同代次或坏时钟为UNKNOWN，原失败、计数、判据不变；旧日志不增加虚构新记录。
新API/记录不提供AUTO、可靠响应界、空口结果或端到端时延证明。

v2软件验证：host-stop-clock-20261106-r1 231/231、大池pool r1 232/232（ASan+UBSan），
stop-clock-tools-20261106-r6.log 165项通过。真实core模型检查发布前后3次读钟的位置、
重复请求不覆盖、完成后历史代次不变、新STOP覆盖为新身份、ISR/参数拒绝及回退时钟；
真实装配器模型覆盖目标之前/恰好目标/截止前/恰好截止/已过截止、跨两边界、完整/残缺、
零时钟、借用失败不发布、代次/credit/正常启停，公开STOP接受后仍不伪造TX退休。
工具独立复算、拒绝错身份/分类/分账/时钟/重复/未声明版本；v1日志保留旧字段语义。

build-stop-clock-node1-20261106-r2、node2-r1串行SDK通过；清单463/463、465/465，
各255份C/H与上述模型和定稿相同。signed SHA256分别
`f1e61d8963a6c245f9f8e4008cc085af98f7d87adc5e3587b2cc8ad6ac17acca`、
`bd4bd9b54496a97dd7ab4696c6f50a8bda2c36180be1f9fff407338de6456887`。
node1-r1编译成功后被旧priority审计拒绝：结构体偏移跨页后，GCC将两次parent检查折成
一个5指令只读参数准备tail helper。已用真实ELF FUNC边界/调用点确认两次调用，工具仅
将原4指令限额扩为5，仍拒绝store/branch/间接/SP/RA修改及6指令未知路径，反例保留。
不是删除第二次检查或据函数名放行。最终两节点所有接入审计通过。
组件SRAM输入148681B/RW148653B，较eb6b4b8d增加336B元数据，不含全厂商栈/padding/
动态/任务栈/EM；node1代码RO194994B另账。所选OPEN2720/构造2880B不变，非完整峰值；
局部request48B、snapshot64B、gate128B、quiet report96B，各自顺序/并发关系不能机械相加。
冷报告拆分保持channel_poll入口272B。8KiB/7KiB策略不变，硬件水位及异常路径另测。
软件源码/固件/map/原始中间失败/命令与索引在stop-clock-evidence-20261106-r1；
本软件里程碑未烧录/复位，不能把以上通过写成两板验收。

2026-11-06，基线4dc50b94，接续post-phase-budget.md。goal ACTIVE，M0～M5及stereo5ms/
30ms目标不变。本改动不改变r1、原2ms准入/派发门槛、无线参数或60ms接收缓存。

## 证据与实际缺口

ba1f7043两角色短测中，两个G的group315完整帧分别在本地源关闭标记后4838/4636us
被旧周期任务判成Host迟派发，原失败均保留。该标记本身不证明公开STOP已接受；
新修复以实际`audio_get_state(core)==AUDIO_STOPPING`为准，不根据时间邻近猜测状态。

直接源码顺序：公开`audio_request(STOP)`接受即将core变为STOPPING，源端点取消自己的
deadline。服务端装配器原先直到后续正常音频服务STOP的work_media才清理；期间普通channel
poll仍可能派发之前持有的副本，而公开core早已拒绝新的PCM准入。这个生命周期间隔是
明确的工程缺口；不能据此解释所有历史运行期迟到、原生RX错误或声称无线性能已修复。

## 实现与所有权

正式session backend使用`pcm_bind_context`，经service到同一channel的media_context绑定。
core指针仅为内部不透明所有者，生命周期覆盖回调；不暴露Controller指针。确切的同一core、
代次和全部回调身份可幂等验证；新代次仍要求旧RX、TX及借用资源已静止，不能只按流号跳过。
原不带context的私有诊断绑定保留，用于旧对照；不是正式backend的可选绕过路径。

正常work、新native RX任务回调及held-due入口读取实际core代次/STOPPING状态。只有所属
Host任务、非ISR、无重入时，才调用原audio_periodic_stop/rx_stop取消装配器拥有的完整或
残缺副本，并归档原cancelled/epoch账。`local_receive_closed`阻止后续准入/周期派发及
next_delivery查询；后续原生RX仍由原队列所有者正常释放，service将其计为stopped。

栅栏**不**更改owner.streaming、native RX epoch、原生TX pause、完成通知、credit、协议
STOP/RELEASE结果；channel.receiving保留其既有协议状态，另用closed区分本地准入。
正常SSAP方法、STOP完成、TX安全退休和RELEASE仍必须发生，超时仍保留底层可能引用的资源。
新代次只在原安全media绑定成功后清除closed；不会用memset/reinit跳过旧资源清理。

守卫额外读取core状态/代次，不增加载荷池或队列；取消时仅增加两次本机读钟。零/回退时钟
标记clock_valid0，不影响已经由状态/所有权确定的取消，也不伪造时间见证。错误代次或不能
安全取消的活跃借用进入原fault/清理路径，不强制释放。应用回调仍只经正式任务链路执行。

## 版本、记录与复现

manifest/campaign使用`pcm_stop_admission_version=1`，历史缺字段按0；两端类型/版本必须
匹配。正常退休后的RX_ADMISSION_SCOPE v1记录parent、最后关闭的stream generation、
是否guarded/closed、累计closures/cancelled、实际观测状态及取消前后时间。计数归channel
所有者生命周期，generation/时间仅归最后一次关闭，不能把它们当全部重启帧的逐帧记录。
state5对应本版本公开枚举STOPPING；不是原生协议状态码。未触发栅栏可能是服务STOP已先
完成，应报告未触发，不能伪造closures1。关闭后已安全重新绑定也允许closed0而保留历史账。

独立观察器复用service_timing_evidence.py，不增加重复脚本：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_r1_failure_evidence test_wake_budget_evidence test_business_review_evidence test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/service_timing_evidence.py receive-admission UART --parent N
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
```

上述模型/离线命令不访问设备；SDK构建也不刷机。既有serial_flash与control_campaign会
写应用分区/复位，继续使用既有授权。源码/正式工具/本说明入Git，原始输出在artifacts。
selected ELF FUNC审计核对真实context绑定、generation/state读取、原rx_stop取消和普通/
native RX/priority三入口守卫；不是完整CFG、ROM、并发、WCET或硬件验收证明。

当前软件验证：默认host-rx-stop-fence-20261106-r2 231/231、大池pool r2 232/232，
ASan+UBSan通过；rx-stop-fence-tools-20261106-r2.log为162项通过。包括实际公开STOP接受、
完整/残缺副本、已过期帧仍只取消、重复检查、ISR/错误任务/代次、活跃借用保留、零时钟、
安全重新绑定及回调身份；在途TX保持state2、credit未归还、pending未完成。
中间r1模型/源码保留，定稿对应上述r2快照，不将旧快照冒充最新实现。

build-rx-stop-fence-node1-20261106-r2、node2-r1串行SDK通过，清单463/463、465/465，
各255份C/H与定稿相同。signed SHA256分别：
`c6506459231ee32ecedfeed062bafe2f6c3e39959d9035374e9d898d9060132c`、
`031a1c51a675128f508b4060ffa1f0d3f901f6f84c96881ae6e833d84f8c79e0`。
node1初次r1已编译/链接，但审计只认源码函数原名，拒绝GCC的bind_media.isra.1；保留该失败，
已按实际ELF FUNC唯一边界和调用目标验证，并只允许唯一的已知GCC后缀，拒绝重复/歧义。
反例测试及node1-r2/node2-r1的10项接入见证通过，不靠符号存在或数据区反汇编放行。
两端组件SRAM输入148345B（RW148317B），较ba1f7043增加48B元数据，非全机RAM；
node1代码/RO193279B另账。所选OPEN/构造2720/2880B，局部栅栏32B、media32B、rx_stop16B，
不是完整栈峰值；8KiB/7KiB余量策略继续，ROM/间接/IRQ/异常上界仍未证明。
源、固件、map/ELF、测试、审计及命令索引在rx-stop-fence-evidence-20261106-r1；
本软件里程碑尚未烧录/复位，硬件结果另行追加，不以构建和模型替代。

新版本取消的帧仍是丢弃，不能计正式交付或成功消费。旧失败和旧验收器不改写；必须同时
报告新的cancelled、剩余Host迟到、原生错误、应用回调、消费/补零和最终资源账。原生停止
完成前，本地取消不证明空口静止。后续继续运行期等待/全帧分布、可靠响应/时钟和租约，
再授权业务AUTO初选及正常更新生效/回退；不把生命周期分类修复当传输/同步/时延已通过。

## eb6b4b8d 两映射硬件证据及未通过项

四次应用区烧录/nRESET退出0，signed哈希与上表一致。先G305/T301，再G301/T305；当前
安装后者、已正常STOP/RELEASE。完整观察45.172831/45.118415秒，不是持续PCM时长；源
配置3秒，实际首末跨度见下。仍为1440B/10ms mono隔离候选，未操作GPIO/分析仪或音频外设。

| 接收端/轮次 | 正式有效RX/对端原生提交 | 有效数字消费 | 原生RX错误 | Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|
| G305/首轮 | 290/304 | 285 | 7 | 3 | 10 |
| T301/首轮 | 291/300 | 287 | 9 | 0 | 9 |
| G301/交换轮 | 295/304 | 290 | 1 | 4 | 5 |
| T305/交换轮 | 300/300 | 296 | 0 | 0 | 0 |

整会话总数含停止尾部，不作为稳态交付率；合计1176有效回调、1158有效消费，不能把取消/
补零当成功。四端正式bad/重复/乱序/公开溢出/ISR回调计数0，但原control-result仍FAIL/exit1，
G原layered accounting/formal-content判据仍false，T为true。没有改写验收器；新局部账通过
不覆盖这些失败。原生RX状态尚不能细归因为RF CRC或MIC。新轮质量不优于旧有限短测，
不能以栅栏正常触发宣布运行期优化成功，也不能凭非重复对照断定RF/调度差异的唯一原因。

两G的RX_ADMISSION_SCOPE均guarded1/closed1/closures1/cancelled1/state5，取消前后
6259910..6259937us、6239526..6239553us；27us只是该次本机包围，非WCET。
两T均guarded1而closures0，正常协议STOP已先处理接收关闭，本轮没有触发本地栅栏。
G的periodic账分别294=有效290+Host迟到3+取消1、300=295+4+1；T为291=291、300=300。
这些是本轮单片SDU的独立单位对账，不能套用到分片/多SDU。取消仍是丢弃，不计回调。

**记录的before/after是实际观测STOPPING后的清理区间，不是公开STOP被接受的精确区间。**
目前尚缺core接受STOP时的独立时钟记录，也缺硬件取消副本的逐SDU时间记录，因此不能
证明这1个副本是在其交付目标/截止时间之前停流，更不能断言它就是旧group315。
停止相关的细因果关系保持UNKNOWN；下一步补实际接受时刻/区间，再与取消、协议STOP和
退休关联。不得将本地源的预请求标记或取消时钟挪用为这个缺失的软件边界。

本轮7次迟派发全部发生在本地源关闭标记之前，是真实保留的运行期交付失败：
G305 groups44/136/145相对条件target为2161/2051/2019us；G301 groups47/108/247/288为
2028/2132/2054/2095us。没有用2→4ms改门槛、移动r1或扩大缓存清除它们。

G305两次有界现场：当前post269/547在target前1061/656us进入；精确前一source post268/
546分别在target前1295/891us返回，**没有跨target占用**，其flush尾部仅51/61us。
当前post尚未标记新源帧。相同generation/due/token的timer记录却在target后1823/685us
才重新武装，随后338/1366us记录交付失败。真实调用顺序支持继续检查常规Host处理后、
源端点之前的到期服务点；这些时间不是纯CPU，也未证明每个字段区间都由某个函数造成。
其它失败包含timer/relay延迟，不能统一归给flush或这个入口。

| 本机有限观测/us | G305 | T301 | G301 | T305 |
|---|---:|---:|---:|---:|
| 源实际首末跨度 | 2990080 | 3028145 | 2990038 | 3029567 |
| 源due→回调返回最大 | 3078 | 3086 | 2918 | 2599 |
| 超旧3000声明次数 | 2 | 1 | 0 | 0 |
| 整个已标记callback最大 | 3239 | 3219 | 3151 | 3622 |
| 完成起点→消费返回min/max | 60323/61091 | 60803/61598 | 60355/60807 | 60881/61787 |

两个最大值是不同语义/不同样本，不能混成同一上界；旧3ms声明再次被实测反驳，不以3086
或3622us替换为保证。消费观测samples285/287/290/296、invalid0，只是本机软件完成至
回调返回；没有校准误差或外部波形，不能判跨端100ms/30ms通过。60ms仍是名义目标。
业务review保持version4/TIMING_UNKNOWN、specified0、execute0；没有因为局部账绿灯授权AUTO。

原生TX接受=装载=安全退休=Host取回，分别300/304/300/304，共1208，结果仍UNCONFIRMED；
公开/native队列、在途/DONE、关联、RX槽、TXPD/buffer最终0，credit2。公开接收后取消
5/4/5/4，与未消费数对账；栈阶段峰3400/8192、overflow0，不证明所有异常/加密/IRQ峰值。

旧两轮ba1f7043用新工具重放，除tool_sha256按实际工具版本变化，其余观测/判定完全相同；
没有修改旧UART、失败或分母。第一次脚本误要求连工具哈希也相同而assert失败，其原输出
及原因记录保留，第二次明确只排除工具哈希比较，不能称整份JSON字节相同。
权威聚合rx-stop-fence-hardware-summary-20261106-r1.json，完整UART/命令/固件/flash/
派生账/重放/证据和提交回执在rx-stop-fence-hardware-evidence-20261106-r1。
恢复/安全负面/普通SLE/长测、完整分布、实际业务初选与正常更新仍未完成。

## a4e269ea 实际接受区间：原调度两映射

四次flash/nRESET退出0，依次G301/T305、G305/T301，均正常STOP/RELEASE；signed与v2
软件表一致。本节是新before-source开关关闭的基线；后续当前源码OFF重建两节点signed
逐字节相同，见due-before-source.md。不得将该事实说成调度候选ON已验证。

| 接收端/轮次 | 正式有效RX/对端原生提交 | 有效消费 | native RX错 | Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|
| G301/首轮 | 291/303 | 286 | 8 | 1 | 8 |
| T305/首轮 | 297/300 | 293 | 2 | 1 | 3 |
| G305/交换轮 | 298/303 | 293 | 0 | 1 | 1 |
| T301/交换轮 | 299/300 | 295 | 1 | 0 | 1 |

合计1185有效回调/1167有效消费、native错11、Host迟到3、补零13，整会话含停止尾部，
不是稳态按期限交付率。正式bad/重复/乱序/公开溢出/ISR回调记录0。原control-result
FAIL/exit1及G原layered失败保留；T原layered账一致也不等于M0～M5通过。全部观察器
时间/资源/记录完整性通过，只是独立局部见证。

| 本机STOP接受及取消/us | G301 | T305 | G305 | T301 |
|---|---:|---:|---:|---:|
| core接受区间L | 6438927 | 6762801 | 6309077 | 6644975 |
| core接受区间U | 6438928 | 6762803 | 6309079 | 6644977 |
| 本地栅栏清理前/后 | 6439524/6439570 | 未触发 | 6309829/6309875 | 未触发 |
| 捕获取消SDU group | 313 | 无 | 314 | 无 |
| 该副本本地target/deadline | 6437572/6439572 | 无 | 6307756/6309756 | 无 |

四端STOP_ACCEPT均last generation1/token5、查询时generation3/DISCONNECTED/active0，
历史身份在STOP和RELEASE之后仍保持，观测区间宽1/2/2/2us。这是软件采样包围，不是
物理误差界或跨板校准，不能直接相减不同板上的这些时间来测协议响应。

两个G均取消1个完整装配/状态VALID副本，独立重算为kind1（接受位于本地交付窗口）。
G301清理返回时距deadline仅2us，G305清理发生于deadline后73..119us；**不能据清理
时刻将后者归为STOP接受前就已超时**，其实际接受区间仍在deadline前。两者都没有正式
应用交付，仍计取消/丢弃，不计成功。T的本地栅栏未触发，实际公开STOP区间依然可读。
本轮before-target、deadline-before-STOP/late_ready及UNKNOWN都0，未在硬件覆盖这些类，
不能用主机边界模型替代。没有用这些新解释改写任何旧失败。

| 其余本机有限观测/us | G301 | T305 | G305 | T301 |
|---|---:|---:|---:|---:|
| 实际源首末生成跨度 | 2989980 | 3018846 | 2990080 | 3018682 |
| source job最大/旧3ms超限次数 | 2818/0 | 2462/0 | 2828/0 | 2795/0 |
| 已标记完整callback最大 | 3048 | 2711 | 3093 | 2851 |
| 完成起点→消费返回min/max | 60393/61183 | 60019/62051 | 60396/60834 | 60483/61616 |
| 阶段Host栈峰/8192B | 3400 | 3588 | 3400 | 3620 |

完整观察45.141942/45.124413秒，源配置3秒；上表是实际首末跨度，不是45秒持续PCM。
source job未超3ms不能证明全Host响应界，既有eb6b4b8d反例3078/3086仍有效；callback
另有3048/3093us超3ms，其定义不同。全部消费返回样本286/293/293/295、invalid0，
仍只有本机软件延迟；无新LA波形、物理时钟误差或100ms/30ms端到端证明。

三次运行期Host迟到target偏差分别G3012118us、T3052060us、G3052055us，新实际STOP
区间旁路核对均在接受之前。计数/失败保持；不同映射native错误8/2与0/1不平均掩盖。
原生TX接受/装载/安全退休/取回分别300/303/300/303，共1206，全部UNCONFIRMED；
所列native/public/在途/DONE/RX/TXPD/buffer/关联最终0、credit2，公开回调后取消5/4/5/4。
阶段栈overflow0仅属本轮正常路径，安全/异常/IRQ完整上界仍未证明。预算review仍UNKNOWN/
specified0/execute0，不因记录正确或当轮source job未超限授权AUTO。

完整UART/固件/flash/argv/独立报告及源版本见stop-clock-hardware-summary-20261106-r1.json
和stop-clock-hardware-evidence-20261106-r1；软件a4e269ea，观察工具为52384ddb中冻结版本。
剩余时间预算、运行期调度、恢复/安全/SLE/长测及业务初选/更新继续ACTIVE。
