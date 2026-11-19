# 接收期限失败现场与运行预算

2026-11-05，接续105e6a4b。当前 ACTIVE 的完整时隙／业务预算工程前置，不是AUTO、
最终stereo5ms/30ms或M0～M5完成。3322／3372参考与已执行PHY／slot／parent计算
复用 [radio-slot-budget.md](radio-slot-budget.md)，不再重复提取或新增固定档位。

## 要解决的实际盲点

499bbebf两映射共1210个源job都低于声明3ms，G301仍出现4次r1迟到及1次过期准入，
说明源job约束不能独立证明整个共享Host接收服务。原先first4 r1 dispatch和first16
timer仅覆盖前缀，运行后段失败缺少现场。原失败、补零、UNCONFIRMED和未校准结果保留，
见 [source-host-job-budget.md](source-host-job-budget.md)。

本阶段在实际错误分支冻结元数据：原2ms dispatch期限、push在delivery时拒绝、
不完整SDU丢弃、LOST及补零语义全部不变。没有从样本自动增加缓存／期限或调整RF。

## 实现、所有权与范围

1. `ws63_audio_periodic.h`／`audio_periodic.c`保存每个assembler epoch的前4次
   timing failure和全部计数，独立于成功dispatch前缀。kind1=晚到push，kind2=
   完整SDU超过dispatch期限，kind3=delivery时不完整。记录group、due、deadline、
   实际clock观察、长度和LOST状态；不从PCM读取私有序号，不调用应用／平台observer。
   仅有界元数据，无新PCM队列。计数饱和显式标记，后续遗漏数继续累计。
2. `--pcm-r1-failures` / `WS63_AUDIO_PCM_R1_FAILURES`要求实际source-jobs／source-
   budget／service-timing隔离构建，两端metadata显式同值bool。当前只允许既有
   secure1440B/10ms/mono/first1/3s候选，不增加公开能力。普通构建也有portable
   failure元数据，原有API／交付／所有权不变；结构布局由组件源码统一重编译。
3. `ws63_service_channel.c::receive_failures`在真实push和timed poll返回后收集新错误。
   raw前4条跨安全RX epoch重建保留在父连接Host所有者中，按parent／stream／epoch／
   epoch内ordinal记录，未覆盖的错误计入omitted。分别累计三种错误及当前epoch基线，
   不把重新初始化当成清除父代次失败历史。函数无堆、日志、通知或应用回调。
   assembler epoch单独保存；失步fencing可先推进native epoch，不能把保留的旧统计
   重标成新epoch。恢复重建只清当前基线，旧失败记录和父代次总数继续保留。
4. 每条可保存的失败在**同一IRQ排除区间**读取deadline与Host快照，随后恢复IRQ。
   前者保存当前arm及最后一次有效token触发，复用既有IRQ的时钟读数；后者保存当前
   post、enqueue开始／返回、callback入口、前一component callback退出及capture时刻。
   捕获发生在错误处理／回调之后，必须保留observed→capture间隔，不能伪装成原始
   失败瞬间的timer状态。getter失败保持输出不变；接收所有者的初始零值和错误码保留。
5. `source_host_enter/leave`复用已有采样保存前一post退出；显式诊断模式还在**所有**
   component enqueue前后采样，而非first16之后停止记录。额外每post两次TCXO读取，
   每个保存失败另一次capture读取，timer IRQ只增加常量字段存储。没有在ISR执行应用。
   这些操作会扰动时序，尚无完整开销／抢占上界；不能自动归因或从耗时里扣除。
6. `audio_service_session.c::r1_failure_report`在既有media／security静止后的冷报告边界
   输出冻结的scope及最多4组sample/host/timer。报告不重新读取现场，不逐帧打印，
   不参与正常控制决策、资源归还、STOP或故障恢复。

timer的armed_us是`deadline_at`已有TCXO采样点、早于native stop/start的请求时间，
不是已证明的硬件安装完成时间。active／armed／fault也是软件租约状态，不能凭它
推断成功空口或实际timer抖动上界。

Host快照的running0表示当前在已知Host任务、但不在注册component callback内，
不能为它编造callback入口；enqueue_end0表示Host可能抢占了尚未返回的enqueue。
前一个component post不是整个厂商Host事件循环的全部工作；ROM及其他分发占用仍未知。
不得把pending时间、前一callback重叠及同一等待再相加。

## 独立校验规则

复用 `wake_budget_evidence.py`。只有新显式配对开关才添加`r1_failures`报告，保留旧
control／PHY／source verdict。元数据完整与“没有失败”分开；seen0可以通过完整性，
但failure_exercised=false，不能声称测到了迟到路径。

- scope seen＝三类错误总数，samples＝min(4,seen)，omitted＝seen-samples；当前
  epoch计数与正式RX_R1_SCOPE交叉核对，保留跨epoch总数和所有代次。
- 精确一组sample／host／timer对应每个slot；检查所有者、epoch／ordinal、真实
  deadline、LOST状态、时间顺序、getter错误码及零值、未返回enqueue和计数饱和。
- 最新timer可能属于其他due、其他stream，甚至在原失败之后触发。只有
  **fire_generation＝stream、fire_due＝失败due、fire_time≤observed** 才给出同due
  timer迟到。它是共享timer的同目标触发，不凭它宣称唯一的RX触发来源。
- 再有callback包含原observed、fire≤Host入口，才分解fire→Host。enqueue若在fire
  之前已发生则bridge分段未知；fire发生时callback已运行也不把它当成该callback
  的启动原因。已明确的Host→failure、观察→快照间隔独立报告。
- 调用审计验证实际rx／work→capture→两个getter及冷报告；活动capture无间接
  回调／分配／打印／enqueue，timer getter不修改timer。不是整个CFG或CPU最坏界证明。

kind1是没有入队的PDU准入失败；kind2/3以LOST交付，不计为有效PCM接收。没有改动
原标准PCM载荷、生成器、credit、14/13、A8/R6、源相位、60ms缓存或验收门槛。
本工具不证明失败组的实际radio↔TCXO误差界，不能拿当时“最新”投影冒充该组投影。

## 软件验证

原始路径均在`artifacts/ws63-audio/`，冻结源码、命令、失败和哈希见
`r1-failures-evidence-20261105-r1/index.json`及提交收据。

- `host-r1-failures-20261105-r5`：207/207 ASan+UBSan；
  `host-r1-failures-pool-20261105-r3`：208/208。portable模型覆盖成功前缀之后才失败、
  late push／dispatch／不完整、后续遗漏、饱和和64bit边界。真实consumer模型两角色
  在成功前缀后连续5次过期，保留4现场／1遗漏；getter模型覆盖早触发、陈旧token、
  失败停止、跨代次、未返回enqueue及输出不变。r1较早快照为206项，非最终集成覆盖。
  后加恢复反例的r4/大池r2曾把旧epoch的输入拿去测新epoch clock错误，原栈正确地
  先丢弃陈旧输入；保留失败。r5明确先验旧epoch被挡，再用新epoch测clock错误，
  没有删除原clock判据；同时确认恢复前后历史失败不改代次且总数不清零。
- `r1-failures-tools-20261105-r5.log`：146项。空trace、四条之后继续失败、无关或
  晚于错误的timer、预先排队／执行、缺快照保留未知、坏所有者／时刻／类型／总账
  等反例。r1新增fixture将Host入口移至enqueue之前而失败；修正fixture真实顺序，
  未放宽生产规则，原失败日志保留。
- 两SDK均构建且实际调用／原生安装／安全／wake／source／R1审计通过：
  `build-r1-failures-node1-20261105-r2`，signed
  `c4d7a866fd3aca79cb3d651f535b933fbf680b6119dfe9fa06db6581acdd01c8`；
  node2同名r2，signed `6c489d56eae3bd334be80cef1b69ccb5904ebae87734670ea99e95e604262fbb`。
  清单430/430及427/427匹配，各230/231份C/H与当前完全相同；唯一差异为后加恢复
  反例的`tests/test_service_timing.c`，它不在SDK组件源列表／map中。实际应用C/H相同，
  最终host快照保存新测试。r1 SDK在补齐assembler/native epoch区分后重建，均未烧录。
  独立离线分析工具另有其哈希，不能用较早build工具快照声称包含后加的parser测试。
  四份旧运行报告除工具哈希外逐字段相同，见r1-failures-replay-summary-20261105-r1.json。
- 组件SRAM输入131407B／其中RW131379B，较上一版+1048B；node1/2代码／RO164515/164645B。
  按对象，session所有者+1000B、deadline+32B、native_work+16B，均为元数据，非新PCM池。
  所选OPEN2720／构造2880保持。dispatch64、push176、task capture clock128／
  timer112、rx capture clock176、冷报告160B为**分开的**所选frontier，不机械相加。
  这些不含完整厂商分发／ROM／中断上下文、全机堆／Controller EM或完整栈峰值。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_r1_failure_evidence test_wake_budget_evidence
# 上一source-jobs构建选项增加 --pcm-r1-failures；两个SDK串行，完整命令见软件索引。
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json > artifacts/ws63-audio/RUN.runtime-budget.json
```

软件提交时尚未烧录本候选，随后先G301/T305复现再交换；没有失败发生就只报告未触发，
不注入虚假硬件成功。原生RX错误、完整运行预算／资源租约／多SDU／业务初选与正常
更新、stereo5ms/30ms、安全恢复、普通SLE、长测和M0～M5继续未完成，goal ACTIVE。

## c018d5c8 实际失败现场、重复与角色交换

使用上文两份r2签名镜像，四次应用烧录/nRESET均exit0；输入镜像哈希已核对，未
独立回读Flash。先G301/T305，再同固件正常复位重复一轮，最后交换为G305/T301。
每轮源请求3s、完整观察45.188270484／45.181931544／45.167713510s，不是45s持续
PCM，不是stereo5ms或长测。RF／SDU／周期／缓存／原2ms期限与软件提交相同。

| 原始目录后缀／本板 | 正式RX／消费 | native RX错／补零 | r1 dispatch late／late push | 源job最大us | Host峰B |
|---|---:|---:|---:|---:|---:|
| g301-r1：301 | 300／294 | 0／0 | 0／2 | 2618 | 3208 |
| g301-r1：305 | 300／297 | 0／0 | 0／0 | 2434 | 3236 |
| g301-r2：301 | 298／292 | 0／2 | 2／1 | 2756 | 3208 |
| g301-r2：305 | 300／297 | 0／0 | 0／0 | 2442 | 3780 |
| g305-r1：305 | 295／289 | 1／5 | 4／1 | 2599 | 3208 |
| g305-r1：301 | 295／292 | 5／5 | 0／0 | 2523 | 3208 |

目录全名为`artifacts/ws63-audio/control-r1-failures-g301-20261105-r1`、同名g301-r2、
g305-r1；每个有独立`.phy.json`及`.runtime-budget.json`。所有正式回调内容错误、
重复、乱序、公开池溢出0，各端四个正式回调CRC独立匹配；没有全量外部载荷捕获。
补零、LOST、过期准入及native错误均保留，不计为成功PCM。

三轮全部1819次源attempt/marks/completed对账，source skip／提交拒绝／overrun／
诊断拒绝／时钟错／饱和0，最大2756us低于声明3ms；这仍是有限观测。六端正式
STOP/RELEASE异步result0，TERM/ACK成对安全退休，所列native／公开池／TXPD／buffer／
队列归零、credit2。每轮两向提交＝programmed＝returned＝collected分别300/307、
300/306、300/306；这是资源退休，不是确认空口或对端应用交付。Host峰值不超过
3780/8192、overflow0，未证明所有安全／异常／中断路径的完整上界。

### 六次真实dispatch迟到的同due分解

下表均满足timer generation/due精确匹配，fire不晚于Host入口且enqueue开始晚于fire。
每行各段相加与原observed-due完全一致。enqueue_end均为0：Host在enqueue返回前
抢占执行，不能计算一个虚假的“enqueue返回后排队”。

| 物理G／group | timer迟到 | fire→enqueue开始 | enqueue开始→Host | Host→failure观察 | 总us／超2ms |
|---|---:|---:|---:|---:|---:|
| G301／138 | 137 | 1437 | 100 | 433 | 2107／107 |
| G301／289 | 193 | 1365 | 99 | 441 | 2098／98 |
| G305／78 | 168 | 1390 | 93 | 442 | 2093／93 |
| G305／128 | 222 | 1537 | 103 | 440 | 2302／302 |
| G305／278 | 226 | 1360 | 80 | 423 | 2089／89 |
| G305／279 | 220 | 1334 | 90 | 420 | 2064／64 |

主要未解释区间是fire→enqueue开始的1334～1537us。它包含notify执行、ISR剩余／
嵌套、relay等待／运行及kick前段，**不是已证明的纯调度器等待或优先级根因**。
六条的前一component post均没有跨due；source满足3ms并不能替代这段的预算。
Host→failure420～442us也在同一2ms期限内，不能漏算；failure→snapshot另132～157us，
发生在原过期处理／回调之后，不再加到前面的cause总和中。

G305累计5次失败，但raw容量4已被4次dispatch迟到占满，后一次late push只有计数、
omitted1。这是硬件真实触发了容量边界，不伪造第五条现场。T侧三轮均seen0，明确
failure_exercised=false，不把空trace算成该角色错误分支的硬件验收。

### 准入失败与前缀覆盖边界

G301首轮两条late push的最新timer都与该due无关，分解保持null：

- group15：due3308792、deadline3310792、observed3315729，晚于due6937us；
  最后timer due3314983（本地首个source due），不是该帧的timer。Host入口3315145，
  之前component退出3310488。原RX_FLOW第一条generation/handle/event与RX_IDENTITY
  group15一致，copy-complete stamp3304268、dequeue3315523，间隔11255us；其中还
  包含发布／元数据尾部与等待，不能全部命名为队列或调度延迟。
- group317：due6328736、observed6330296，迟1560us但未超过hard deadline；push规则
  仍在delivery处拒绝，保持失败。snapshot时timer active0，最后due6314983，不靠
  相邻旧timer猜配。没有用剩余440us延长已关闭的准入窗口。

源码START分支先打印EVENT、检查栈，再保存TRACE origin（本轮3309891）；该值不是
回调入口，更不是严格的业务起点。同步日志和RX缺少独立唤醒是需核查的线索，不能
据这一采样把group15从业务分母剔除、宣布它在正式START之前，或声称已证明全部根因。

首轮旧runtime总完整性仍FALSE：其`rx_targets`要求first4 RX投影与first4 r1 dispatch
全匹配；group15被真实拒绝后，两组前缀分别15..18及16..19，末条缺少同组capture。
这是旧有限前缀覆盖不足，不由新failure快照填成成功。保留原FALSE与全部原始字段；
新R1 failure元数据完整性两端均TRUE。另两轮runtime完整性TRUE仍不等同质量通过。
G侧旧layered要求无push失败／过期／取消的谓词仍FAIL；原control总FAIL、TX UNCONFIRMED、
physical_bound_verified=false和未校准消费均不改。native错误描述符不直接当业务
SDU丢失数，更不能与软件过期混为同一原因。

### 下一实际修复边界

优先拆清fire→notify返回→relay wait返回→kick及实际任务优先级，再以相同期限做
可回退的唤醒／调度候选对照；需要判断等待缩短还是移到Host队列，不能只看总PASS。
本机源码`audio_entry.c`请求relay priority25；本版OSAL setter直接调用LOS_TaskPriSet，
但目前没有读取本轮实际relay优先级，不能把源码请求当运行观测。共享Host原优先级
及8KiB保护保持，普通SLE仍须独立回归。不得用延长r1、扩大grace/cache或TX假成功补门槛。
另查START同步输出与native RX队列唤醒，但它们不能自动解释上述六次已持有SDU的迟到。

软件／硬件、计数完整性／交付质量分账；预算时钟上界、跨组credit/FT与多SDU、
生产业务初选和正常更新／失败回退、安全恢复／SLE／长测、30ms及M0～M5继续ACTIVE。
证据`r1-failures-hardware-evidence-20261105-r1/`保存summary、冻结分析源码、精确命令、
签名哈希、原日志索引、验证及提交收据。当前G305/T301完成正常释放，无本轮实验在跑。

2026-11-20 retained周期BODY所有者诊断纠正与下一优化边界

当前53942452，无活动实验，T305/G301正常RELEASE、13字段0/CPU运行。旧周期BODY
rx_chain沿单流owner1读取parent最终generation2的R1 scope，却遇到首次START的
generation1 prefix，因此诊断失败；不能把它解释为实际native/RX身份错或新增丢帧。
复用已有r1_failure_observation(owner_revision2,expected_cycles2)、cycle_time2及
cycle_native_observation，按每条failure的stream查CYCLE_NATIVE，将同一保留child
native epoch与逐START RX epoch明确关联。新增显式owner2参数和独立retained_rx_chain
诊断，不替换原rx_chain、任何checks/quality门槛、历史control-result或STOP覆盖结果。
错parent/最终stream、缺档案/epoch交叉、缺两段时窗仍拒绝；只证明有界prefix。

复放现有P四轮、S/CANCEL四轮、T-client前三轮共22端：16条捕获准入失败全部经实际
未mocked owner2/native档案核对；原11份质量FAIL不变。15/16的对应Host post已经在
本帧入队前运行，不能当作本帧通知后的Host唤醒延迟。入队至取出1,233..2,597us，
取出至现有preproject34..854us、projection272..2289us，均同板
墙钟含IRQ/抢占。旧SOURCE/host stage支持部分发生在source-flush marker内，不把整段
当PCM复制CPU。投影仍条件offset-only，不是物理r1误差界；complete_after与preproject
不是同一边界，不能凭本字段确定全部BODY复制时刻。

另53条已捕获kind2派发失败中50条Host进入时尚未到截止；其中31条最后marker在
root-native-rx span。例T-client第3轮G301：Host距cutoff197/254us进入，最终晚42/1us；
T305一例距cutoff183us进入、晚60us。当前body_task_service在服务已held且到期的帧
前先执行native RX预算1及其父/安全/STOP检查。marker包含整段服务及IRQ，不能将所有
差额直接归因native ingress；但该执行依赖确实让旧held截止工作等待新输入处理。

下一最小隔离优化候选：默认OFF，仅在原Host/body owner入口，若已有held帧到期，
先走同一完整due/public/STOP围栏再处理native ingress，之后仍走原派发路径。无到期
帧维持原路径；最多增加一次有界held服务，不加队列/任务/credit/时限、不缓存父/安全
判断。应用回调仍任务上下文，若回调请求STOP必须立即关闭准入。测试须以真实FIFO/
channel/core验证到期帧与慢native ingress竞争、未来/空帧、callback STOP/重入及资源。
实际收益只能由冻结候选两板A/B判定，不以31条prefix或模型宣称修复全部357派发晚，
也不改r1/2ms/缓存，其他准入/无线/UNKNOWN/安全/AUTO及M0～M5继续未完成。

只读证据artifacts/ws63-audio/retained-rx-chain-20261120-r1/review.py、review.json、
admission-parts.json及dispatch-parts.json，复用原固件/UART，无烧录/复位/暂停。正式
service_timing_evidence.py函数新增owner_revision2；原默认owner1及判据完整保留。

本小里程碑1528工具测试通过（含新增2项所有者域反例）；58输入SHA核对匹配，
input-sha256.json SHA256：50db17026225895cb7966239ec83e0704e00be945ad3bfa7297072e4760977ae。
这是使用旧固件的诊断工具纠正，未新增SDK或硬件验收，不重算原FAIL为通过。
