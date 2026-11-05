# 4MHz 业务驱动 PCM：P0/P1 实施记录

2026-11-05 [接收预算与绝对播放轴候选](receive-budget-timeline.md)已接实际装配/公开core/端点：
新模式以完整SDU软件确认区间扣算QoS缓存，协议投影跟踪与Host抖动分开，保留旧arrival对照。
默认关闭，2ms及无线参数不改；Host影子planner旧buffer→额外sink映射仍待下一里程碑修正，
不能把它当新时间预算证明。软件/构建和硬件分别记录，goal ACTIVE、M0～M5未完成。

5690dcc4硬件：G305/T301正式298/298、core消费293/294、内容/重复0，但Host迟到1、原生错3、
补零4，原FAIL保留。交换G301/T305两次分别建链前、安装后调度准入STALE失败，源均未开始，
未计角色互换通过。可见故障资源归零/credit2，仍需定位具体准入分支；实际源终端时刻与
全帧sink回调完成尚缺观测。详细数字、时间边界及原始证据见receive-budget-timeline.md硬件节。

2026-11-05 新增[周期交付/Host/播放时间合同](delivery-time-contract.md)进入当前goal，
顺序为时间语义及失败原因、播放绝对时间轴/缓存预算、实测调度优化、业务AUTO及正常更新。
首个里程碑只改元数据/原因账，2ms及现有丢弃不变；完整迟派发不再仅以LOST推断无线丢包。
最新48kHz/stereo5ms/30ms目标及全部M0～M5保留。前序70e1a68b标签交互为软件/构建通过、
未烧录；不能视为0x25/26运行切换。完整接入/测量/角色交换继续未完成。

2026-11-05 补齐范围已按实际入口整理到[radio-slot-budget.md](radio-slot-budget.md)首节：
共享完整PHY／父窗口／逐SDU／跨组TX与三层RX已存在，真实AUTO初选、正常更新事务及
可靠服务／所有权界仍未闭合。参考54/54哈希再核；task-switch观测关闭两映射正式1187／
消费1166，仍迟到1、native错15、补零12，不能靠去观测或多固定表宣布完成。正常资源0／
credit2，完整证据见[due-service.md](due-service.md)对照节；原FAIL及M0～M5目标均保留。

2026-11-04。工程根 `/home/sanchuanhehe/Documents/hispark/fbb_ws63`，以下路径均相对此根。
当前 goal **ACTIVE**。完整范围以 [批准方案](ws63-4mhz-adaptive-pcm-plan.md) 为准。
方案从 `artifacts/ws63-audio/roadmap-handoff-20261104/` 原样保存，SHA-256
`e7b7d161f7330aad7f9ff1c1cf20c4a61604797d6f3363bfa4c7230bb816efbe`。
目标工具只支持状态更新，不支持修改 active objective；没有删除、完成或另建 goal。
此文和 execution-plan 是当前目标范围的持久更新，旧 objective 中格式/时延仅作回归。

## 2026-11-05 最新增量

491820ae 的实际Host评估已完成两板交换：四端输入/完整时隙/父窗口/逐SDU条件预算独立
复算一致，仍执行0。实际回调297/297、297/300，G r1 late1/2，正常清理0/credit2，原FAIL
保留；stage栈峰3272/8192。完整结果见host-business-review.md，不计AUTO/30ms/M0～M5通过。

正常OPEN的Host所有者已接业务预算影子评估，输入来自当前正式PCM配置、接受wire、
父窗口、实际TX预留及RX占用。固定wire的PHY解析与几何复用；完整需求／期限组合已在
ELF调用链中，旧文GC结论保留为历史。本轮尚不安装评估候选，资源快照不是持有租约，
声明3ms／理想clock不是未来上界。验证与未完成项见[host-business-review.md](host-business-review.md)。
真正业务初选、正常切换／确认／回退、多SDU／跨组资源、stereo5ms／30ms及M0～M5仍未完成。

## 当前状态（2026-11-04 最新阶段摘要）

- 收集阶段：复用上一轮16条实际完整SDU/单PDU接受区间、wire counter和同板task capture，
  条件模型下共同R样本区间5235～12797us；R=0/2500不符，R5000仍3条过早，非未来安全界。
  native新增目标组等待/指定发送/错组TIMEOUT及任务退休，197/198主机组、149工具、两SDK通过；
  尚无正式collector调用，API被当前SDK GC，不计新硬件或A/R/AUTO完成。
  继续真正SDU收集与源相位、资源持有、r1及绝对wake联动，见[tx-sdu-collection.md](tx-sdu-collection.md)。

- 完整预算供给前置：原厂ACB的TX EM写复制→ROM checked API→候选ELF RAM libc链已核对；
  新隔离checked-copy保留IRQ所有权、发布前后过期复核及credit2，不改无线槽或60ms缓存。
  196/197主机组、140工具项、两SDK通过；尚不能计硬件、准备最坏界、SERVICE或AUTO。
  3322／3372排表30输入/24输出哈希再核一致；真实收集/A/R/r1、多SDU资源和生产切换继续未完成。
  见[native-tx-copy.md](native-tx-copy.md)，goal保持ACTIVE。
  d4ec3f5d两映射实测已补录：16条同ticket IRQ内区间98～107us（旧334～340us），
  正式RX301/300及293/291，内容/重复0；交换轮原生错误7/9、补零7/8，原总FAIL保留。
  两轮资源正常0/credit2、阶段栈峰3192/8192。source仅3s/观察45s，不证明最坏界、30ms或长期稳定；
  实际A/R、逐SDU服务预算、真实AUTO和切换继续未完成，不能把短测优化当完整时隙机制落地。

- 最新时钟增量：Host实际粗时钟／TCXO前后包围采样，共用原有界锁存，复用两份静止后报告。
  192／193主机组、122工具项、两SDK通过。4b97ccc6两映射8次真机采样，bracket7～13us、
  参考／投影自洽；正式RX300/299及297/300、内容／重复0，但RX错误0/1及4/0、补零0/1
  及3/0，原总FAIL保留。不是未来误差界、A/R交付或AUTO通过。
  见[radio-task-clock.md](radio-task-clock.md)。下一步按标准组／SDU原点接实际收集／交付窗口。
- 最新供给增量：源任务公开credit为0时先收集真实退休资源，再复核STOP／fault。
  默认192／大池193主机组、110工具项和两SDK通过；dbcafd50两映射短回归正式RX295/300、
  298/298，内容／重复0，RX错误5/0、2/2，补零4/0、2/2，原总FAIL保留。资源归零／credit2；
  零credit检查T301执行2次，实际take0，不能宣称已退休等待场景硬件修复通过。详见
  [source-credit-collection.md](source-credit-collection.md)。参考30输入／24输出哈希再核一致。
  统一budget已接固定正常路径，业务组合仍未接生产planner／A/R执行／AUTO；goal继续ACTIVE。
- 主目标保持48kHz/24bit/双声道、双向加密、4MHz、准备至消费≤30ms，以及业务驱动
  AUTO初选和运行中切换；这些仍未验收。以下历史分节保留当时边界，按本节及最新日期增量理解。
- P0业务契约/候选选择模型已在Git；运行镜像仍使用显式研究候选，尚未接入真实AUTO执行。
- 统一slot／parent预算已在固定正常路径实际运行，1440B/10ms/mono加密PSK4M具备两物理
  角色短测；非最终5ms/stereo。业务预算／逐SDU服务／selector／timed RX在最新ELF仍被GC，
  下一步实际时钟及收集交付、多SDU资源和生产planner／变更事务必须继续，不能只停留在表／模型。
  已有参考复核、真实调用和未完成边界见[business-slot-budget.md](business-slot-budget.md)。

## 历史阶段摘要（保留各阶段当时范围，最新状态见上及各专题末节）

- P1固定4MHz/MCS10在两种物理映射有320B/10ms/60ms正式PCM短测。大池轮次9e7e24b2
  G305/T301正式RX298/297；dfab39dd G301/T305正式RX299/300。两轮内容/重复0，
  原生错误/补零仍存在，原control总FAIL保留，不是每角色1h/24h、交付率或安全完整验收。
- P2紧凑24bit生成/校验及显式1440B固定池具备主机验证；两板仅测320B回归。
  1440B无线、多SDU/组、30ms及更短缓存尚未验证。下一步先隔离验证大SDU路径，
  再闭合组内多包的计数、flush、逐SDU期限及安全，随后接真实planner/变更事务/AUTO。
- PCM配置编解码补16/48kHz、LE16/24/32及规范单/双通道表示，真实CONFIGURE仍按本机子集
  拒绝未支持模式；本地能力未扩大。142大池/141默认主机组、两端SDK通过，未烧录该增量。
  详见[标准字段](pcm-wire-format.md)。
- 正式端点已改用紧凑布局产生/校验斜坡，uint32历史窗口支持24bit帧索引；旧16bit图样不变。
  143大池/142默认主机组、两端SDK通过，未烧录；高格式只测内部端点函数，不计正式建链。
  详见[端点增量](compact-pcm.md)。
- 显式1440B单SDU候选的能力/CONFIGURE/profile/公开core生命周期已接入隔离模型，
  143默认/144大池组通过。仅构建默认320B SDK对照；新模式的构建/采集入口与真机尚未接入。
  单声道10ms是尺寸中间步骤，主目标不变，详见[单SDU候选](pcm1440-single-sdu.md)。
- OPEN本地/服务层旧取时顺序分别由实际投影器复现并修复；两轮正常建链仍不能定因历史失败。
  M0～M5剩余安全、恢复、普通SLE和长测门槛均保持。详情见native-channel-owner.txt、
  high-rate-memory.md与radio-opportunities.md。

## 接收时的进展及证据保留

接收基线已从交接方案的34d4推进至 `c740b9b56`，安全队列只读审计在
`37e1de5c12661601a5bb7c0b287bc55b415e0027` 完成安全小里程碑。
初查沙箱进程视图有范围限制；后续在宿主机只读核查，只有本轮SDK构建和已有USB后台服务，
未见WS63采集/烧录进程。未停止任何进程，本轮未操作硬件，没有覆盖旧日志。
既存 `.gitignore` 和20个未跟踪 `tools/iso_probe/` 文件保持原状，不纳入本里程碑。

已完成事实沿用，不重复实验：

- `0e69e1815` 候选 G301/T305 正常协商、3秒计划 PCM、STOP/释放；正式回调299/300，
  实际有效消费293/297，内容/重复错误0，credit恢复2。原控制总结果FAIL继续保留，
  不是完整安全、持续供给或M5通过。细节、两固件哈希见 `child-crypto-observation.txt`。
- 子链各一次加密安装/退休，身份消耗禁止重试；安全生产者静止/异常恢复仍需闭合。
- GPIO CH24=305、CH25=301独立确认；两角色小样本外部时延名义68.654～73.557ms，
  不能通过新30ms目标，也没有足够时基误差证据。见 `external-pcm-timing.md`。
- Hi3322/Hi3372既有分析不重拆：`radio-reference-20261102-r2/result.json` 的7个原库、
  83个输出重新逐一校验SHA-256，零不匹配，记录在本轮证据目录。

## P0 验收契约 v1

主配置：每方向48kHz、24bit有效、紧凑有符号LE、双声道，双向同时、加密、4MHz高速IOB。
每方向2.304Mbps、合计4.608Mbps纯业务；优先5ms/1440B，2.5ms/720B为探索。
32bit DMA存储不计入线上24bit PCM。数字实际准备完成→同帧正式sink有效消费≤30ms
（含校准/标记/仪器误差），20ms为优化目标。10～20ms播放缓存仅候选，不是已验证能力。
旧16kHz/LE16/mono、320B/10ms/60ms继续回归；没有更改其镜像及原始验收器。

同一最终候选同时验证安全、容量、内容、时延与资源，不能混用不同固件结果拼接通过。
保留M0～M5协议、普通SLE、每角色1小时/最终24小时、>=99.9%按期有效交付/消费、
零内容/重复/越界/重复释放/ISR应用回调错误、1000启停、每角色100故障恢复目标5秒；
另需1000次成功动态切换，取消/失败/回滚单独统计。第三方未执行保持未执行。
AUTO初选及业务/链路变化后的真实正常协议切换是完成条件，PINNED只用于诊断。

## P0 已实现：业务需求准备

实现 `include/audio_business.h`、`core/audio_business.c`，加入主机及SDK构建。
业务输入按两个逻辑方向描述，与G/T映射分离：采样格式、允许周期集合、首选周期、
期限、播放目标、中断预算、突发SDU上限；全局带宽约束、安全要求、质量锁定、版本与修订号。

`audio_business_prepare()` 验证并归一化，计算每周期整数采样/紧凑SDU、每方向bit/s、
最大突发字节；有界循环、无堆、无设备访问。失败不修改输出。v1禁止隐式降采样/降位深。
`audio_business_encode()` 输出112B固定小端规范表示，显式保留字段为零、忽略C填充，
排序周期、禁用方向归零，供配置摘要和旁路记录使用，不是标准线上报文或事务授权。

这是**业务可表示性**，不是标准/本机/对端/资源/期限准入。当前正式音频能力仍拒绝
48k24等未实现配置；未将计算成功映射成CONFIG/OPEN成功。输入输出不得重叠；将来由
会话所有者保存一致快照，不能逐字段并发读取应用业务结构。

测试：`host-business-contract-20261104-r1`，134/134 ASan+UBSan通过（LSan因ptrace限制关闭）；
覆盖双向/非对称/角色交换/单向、1440/720/2880B、规范化、非法版本/周期/格式/截止期、
分数采样和溢出、失败输出不变、当前能力仍拒绝高格式。
`business-contract-evidence-20261104-r1/demand-independent.json` 独立Python解码C输出并复算，
两个方向均2.304Mbps，5ms1440B/2.5ms720B正确。它不参与运行时选择。

## P1 能力矩阵与入口核查

| 组合/能力 | 标准依据 | 本机静态/适配现状 | 已有实际结果 | 准入结论 |
|---|---|---|---|---|
| 1MHz GFSK、320B/10ms、双向 | 既有PCM/IOB编码 | profile固定表、完整低速模型、原生安装/回读 | 短测正式回调、加密对齐修复；总验收仍FAIL | 回归候选，非M5通过 |
| 640B/20ms明文 | PCM周期可描述 | 实验profile，父20ms、44/44slot；安全20ms未实现 | 不以编码通过当容量证明 | 仅已有实验开关，不扩充通用能力 |
| 4MHz GFSK主目标 | 原始4Mbps | airtime模型可算不等于原生支持 | 无本轮硬件 | 纯负载4.608Mbps已超过，不能满足主目标 |
| 4MHz PSK高速帧型/MCS | T/XS10002 V2.2 §6.3/6.9/6.10 | 转换表存在；IOB速率字段不完整，原生wrapper仍限制低速 | 未验证 | 研究候选，不声明支持、不发起OPEN |
| 5ms1440B/2.5ms720B | 业务计算通过 | 公共640B池、TX路径、父周期整除/相位模型尚不支持 | 未验证 | 不支持，不借删除检查强行接受 |
| 运行中更新与AUTO | 方案要求 | wire UPDATE编码不等于完整原生事务；选择/监控/回滚尚未接入 | 未验证 | 未完成 |

审计复现：`python3 tools/ws63_audio/audit_iob_abi.py abi-high-rate-20261104-r1 --high-rate`
（重跑必须换新的输出目录名）。工具只读，固定Controller SHA-256
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`、Host
`b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0`。
输出独立对象、函数反汇编、原始表、哈希及静态结论，未烧录/复位。

直接字节证据：`evt_task_gle_comm.c.obj .data.g_mcs_coef` 为
`04 04 08 0c 00 06 0a 0e 02 07 0b 0f 03`。转换函数取低2bit及右移2后低2bit；
索引0/1重复04，函数没有自行范围检查。不能把表索引直接宣称为全部标准MCS能力。

人工反汇编推导（对象内函数偏移，SED偏移为十进制字节）：

- IOB `update_sed+0x38/+0x4c`：env62/63低3bit写SED92[10:8]/[2:0]；后者还清SED92[14:13]。
- `+0xba/+0xce`：env60/61低2bit写SED168[11:10]/SED154[14:13]；检查format=2后写固定PSK同步字。
- IMB `config_mcs+0x40/+0x5a`：调用共享转换后写SED92[14:13]与SED126[3:2]，后续还有配对字段归一化。
  这是对照路径，不是已验证IOB移植方式。init、start/per-event及加密写入均须共同核对。
- 当前 `ws63_native_iob_config.c` 在初始安装强制env60..63为0并按固定值回读；
  `ws63_native_iob_start.c` 的frame/bandwidth/pilot掩码及父周期/相位准入也需版本受控扩展。

标准文本证据复用 `radio-reference-20261102-r2/T-XS-10002-2025_V2.2.0_.txt`：
§6.2.1.2的4MHz PSK符号0.25us；§6.3.3帧型2含前导/同步/控制/导频；§6.9.1.2与
§6.10.5表22～24有Polar块及编码要求。4MHz、8PSK、rate1的12Mbps只能作理论粗筛，
不能替代包含头/CRC/MIC/分块填充/导频/反馈/间隔/重传/双向/父事件占用的完整airtime。

**第一个可执行高速候选尚不存在。** 优先审查帧型2/4MHz及表22高速MCS的本机映射，
在所有字段及airtime可证明之前不选择某个MCS作为已支持档位。不能把125us调度单位
直接套到Host字段，或把23/46、保护1500us等旧实验值线性缩放。既有检查保留。

## 选择器与执行器契约、后续实施顺序

业务修订→一致快照→候选枚举→标准/本机/对端交集→完整airtime/期限/资源准入→排序。
排序只能在所有硬约束满足后进行，负载变化必须重新计算；不能只按业务名称选固定档位。
输出含业务修订、候选版本、方向映射、准入原因及依据；请求/候选/协商/安装/实际状态分开。
PCM会话代次、无线配置代次和安全代次独立；未确认实际安装不得发布新配置生效。

执行器唯一所有者提交正常SSAP/IOB/LLCP事务，保留旧配置至新配置验证，预留新旧重叠资源，
约定生效时刻、读取实际字段、验证交付、失败回滚。在线变更与撤销重建明确区分。
运行期按方向统计期限损失/队列/credit/同步/时间质量，过期指标拒绝；业务变更及链路事件
触发重评估，有迟滞/驻留/冷却。阈值无证据只运行shadow，不宣称已执行自动切换。

下一批小里程碑：

1. P0继续：候选/能力/策略结构及准入原因、版本与实际状态查询；C端选择模型及负面测试。
2. P1继续：原生字段从初始化到每事件/加密的所有写入与回读、标准MCS/本机编码映射；
   完整高速airtime和容量/父占用准入，再形成隔离的PINNED硬件候选。
3. P2/P3：紧凑24bit双声道发生/校验/池/标准分片、持续双向供给与外部30ms测量。
4. P4～P6：真实事务与回滚，然后AUTO初选、业务及链路驱动切换；不以shadow替代最终交付。
5. P7与原M0～M5：角色交换、安全负面、异常静止、恢复、普通SLE和完整长测。

当前未完成：高速硬件、AUTO初选/运行中生效、安全完整静止及恢复、30ms校准验收、长测。
本轮业务模块尚未接入服务会话；没有通过改大池或放宽宏制造支持声明。

## 重现与版本

```
python3 tools/ws63_audio/test_host.py host-business-contract-REPLAY --sanitize
python3 tools/ws63_audio/audit_iob_abi.py abi-high-rate-REPLAY --high-rate
```

修改源码以本文件所在提交为准；测试时基线37e1de5c并含保留源快照，不能只用该基线重建新增代码。
原始测试/ABI输出在上述artifacts目录，证据索引在
`artifacts/ws63-audio/business-contract-evidence-20261104-r1/`。
构建、固件哈希和对应提交回执另存该目录；本轮未作新硬件验收。

SDK构建增量：`build-business-contract-node1-20261104-r1` 成功，未烧录；
签名固件SHA-256 `1502d0ccdae6cbd218fc2840c00497222220fffc553fea1985b7bf931d591199`，
与已安装0e69候选逐字节相同。新增纯业务模块尚无运行时调用，链接GC未将其保留到固件；
这证实未改变当前基线，不是固件已具备AUTO能力。复现完整命令在构建manifest。
`stack-business-contract-node1-20261104-r1/audit.json` 选定OPEN入口帧合计2512B、
按尾调用驻留2480B（不是峰值上界）；音频SRAM输入段83164B（非整机内存预算）。
后续真正接入选择器必须重新审计其驻留栈、静态池与运行时水位，不能沿用本次数字。


## P0 第二小里程碑：业务驱动候选 dry-run

前一小里程碑提交 `bc4f85472`；新增 `audio_radio_select.h/.c` 和主机测试。
输入业务契约、不可变候选目录（id/版本→平台ABI与证据记录）、策略版本/允许带宽、
同一父/资源/配置快照及有界planner；每次根据实际两个方向需求重新枚举允许周期，
至多8候选×4×4组合。低负载、增加反向、升采样/位深/声道都需要重算，未采用业务名称档位。

标准、本机、对端、台架验证分别检查；默认排除未验证候选，显式shadow可允许缺台架证据，
仍不得跳过标准/本机/对端约束。planner必须针对精确业务/周期/候选/资源纪元给出完整
airtime、逐帧及突发服务机会、父事件时间轴、资源和安全证明的版本/证据号；缺少任一项
结果为UNKNOWN。纯名义bitrate不构成planner，当前没有生产WS63高速planner。

外层复核规范SDU/周期、快照和业务修订、逐方向数字时延界、总预约边界，明确分离
STANDARD/NATIVE/PEER/UNVERIFIED/BANDWIDTH/CAPACITY/DEADLINE/RESOURCE/STALE等原因。
在全部硬约束成立后按预约比例、首选周期、最差方向时延界、稳定id排序；不靠降格式获得可行解。
没有可行候选也输出有界拒绝记录。试算返回OK只代表计算完成，必须检查selected。
任何试算结果 `execution_authorized` 都为0；它不是实际事务接受、配置生效或硬件准入票据。

测试 `host-radio-select-20261104-r2`：135/135 ASan+UBSan通过。新增覆盖业务变化引起候选改变、
低能力拒绝双向高负载、硬带宽约束、单向/双向、方向突发不足、候选次序稳定、逐项证据缺失、
过期/未来/不匹配纪元、错误大小、缺airtime证明、资源不足、期限超出、非法planner结果、
无候选、失败输出不变及128次调用上界。测试planner是明确标注的合成oracle，其600kbps等值
不是WS63标准/容量依据；未验证候选未加入固件能力。

本模块尚未连接Host任务、运行中观测、迟滞/冷却或正常变更事务；P4～P6保持未完成。
接入前须使用已核实airtime/相位planner替换模型，复核所有者快照寿命和Host驻留栈。
动态业务输入的试算已经具备，真实运行中AUTO切换仍不能据此宣布完成。

第二里程碑SDK：`build-radio-select-node1-20261104-r1` 成功，362构建清单文件哈希复核通过，
签名固件仍为 `1502d0ccdae6cbd218fc2840c00497222220fffc553fea1985b7bf931d591199`。
模型、构建及编译器栈报告索引保留在 `radio-select-evidence-20261104-r1/`。
编译器报告select自身736B、prepare.part.0为384B，调用相加1120B；encode为320B，
与prepare相加704B。尚未含实际planner、厂商分发/ROM/上下文；未接入Host时不能据此
保证未来完整路径峰值。后续planner需有明确工作区，不能在深层叠加完整plan副本。
本轮无新硬件运行，选择器及业务模块未保留到当前运行镜像，不需要为了这项纯模型改动重刷板。


## P1续进：标准高速帧计算

新增完整的帧类型2 Polar分段、调制填充、导频、MIC/CRC时间计算，标准MCS5/6/7/9/10/11。
136主机组与294768组独立算术核对通过，未替换低速原生profile；仍无已验证高速硬件候选。
本机原生init经过LM staging重新打包；set_param空实现，不能算运行中更新成功。
范围、原PDF页、公式、编译器/SDK及真实未完成项见[PSK2记录](psk2-airtime.md)。


## P1硬件增量：精确投影与首个4MHz正式PCM窗口

bb9c786ce第一候选和18498105分支诊断保留两轮OPEN失败；923adaa2以精确投影复核修复
正常父参考推进造成的拒绝。第三轮实际覆盖125→126并正常发布；两端同一4MHz/MCS10
加密320B/10ms候选，正式回调297/300、有效消费291/299、内容及重复0。
G原生错误3/补零3未消除，资源退休/正常终止有证据；不能升级为容量/时延/M4/M5完成。
首个可运行高速研究候选现已存在；仍只验证320B/10ms和这一物理角色映射。
详细哈希、原始失败、分层计数、guard证明及未完成项见[安装记录](psk4m-installation.md)。

## P1续进：相同高速候选的物理角色交换

923adaa21同镜像交换到G305/T301，两轮3s源/45s观察均正常建立/终止及可观测资源回收，
正式回调分别294/291和299/298，内容及重复0；原生RX错误8/10和0/2，补零7/9和0/2。
第一轮前4条双端错误事件号一致，第二轮仅T出现2条；原因尚未隔离，不能按物理板或角色归因。
完整原control总FAIL保留；这只是两种物理映射短测，不是长测/交付率/低时延通过。
公共只读观测补单epoch分层计数对账，43个工具测试通过，6个端点均对账平衡；
平衡不提升TX UNCONFIRMED、不把停止丢弃或补零计入成功。证据/哈希及命令见安装记录。
高速容量、真实AUTO初选/运行中切换和原M0～M5剩余项继续未完成。

## P1续进：组内机会与多SDU边界

复用标准§6.5.2/6.5.3及固定库，补齐独立描述符链选择/重配函数提取：事件上限、新包上限、
组计数/flush与SDU周期分开。标准允许多SDU/组，当前source_origin及注入仍是单新包/组；
不能通过增加事件数或简单循环复用base计数来扩容。215份输出哈希一致，无新硬件或能力声明。
具体偏移、5ms容量的父时间轴计算与后续实现次序见[机会审计](radio-opportunities.md)。

周期适配需求现在接入真实plan_build：分方向核对分片/SDU数、新包及事件最低预算，
并保存标准时间跨度，避免只过几何就接受供给不足的计划。独立需求测量可算目标高格式，
实际原生单SDU/组限制保留。139主机组和node1 SDK通过，未烧录；不是高格式或AUTO完成。
栈/静态内存变化、固件哈希及未覆盖边界见机会审计的实现节。

## P2准备：实际EM块尺寸

在正常退休后的已知空闲两板分别短暂halt/read/resume，运行值均32KiB EM、6个TX和6个共享RX
1532B块。对齐实验的块内MIC4后尺寸界1524B，足够放1440B；仅尺寸证明，未开放高格式链路。
四个工具测试、记录溯源/块范围核对通过；源码、原始读数及各层SRAM载荷预算见
[内存边界](high-rate-memory.md)。本轮无新PCM，原RX错误、30ms和AUTO仍未完成。

P2新增紧凑整数帧布局、生成及逐字节校验，明确每声道索引、3字节24bit交织及错误定位，
旧16bit图样与能力保持。140主机组和node1 SDK通过；高格式API尚未接入正式会话，
没有48k24硬件结果。编译器栈、镜像哈希和边界见[数据端点](compact-pcm.md)。

显式1440B固定池已实现且统一所有组件源码ABI，默认640B保留；仍只协商/发送320B。
141/140大池/默认主机组及34工具测试通过，两端大池和随后默认SDK通过；组件SRAM输入
119364B，四处载荷增量合计36000B，所选OPEN驻留2624B。旧失败及测试注入格式边界见
[内存记录](high-rate-memory.md)，提交后再进行同参数硬件回归；不提前计1440B能力或AUTO。

大池首轮实际OPEN失败：G构造前STALE且发布guard未执行，T随后取消；PCM全0。
两端storage匹配1440仅为容量报告，原control/PHY成功仍FAIL；资源排空/credit2、Host失败阶段
峰2936/3096有记录。竞态候选需模型和更直接时序证据，不能把本轮说成已确定RAM或guard原因。
## OPEN时间顺序修复：主机复现与构建

大池首轮的构造前STALE仍保留；独立模型已证明poll先取now、后刷新父参考的顺序缺陷。
100→105µs案例在实际投影器中复现-7；修复改为父快照后取时并重查原始绝对期限，
真正未来/陈旧参考继续拒绝。增加40B有界owner快照，任务终端报告，不修改无线准入。
141大池/140默认ASan+UBSan组及两端SDK通过，选定OPEN2624B、组件SRAM119404B。
尚不能证明历史硬件失败由此导致；新候选尚待320B回归。详见native-channel-owner.txt。
业务驱动真实AUTO、多SDU/组、高格式、30ms及M0～M5剩余项仍未完成。
9e7e24b2两板大池320B回归：G305/T301正式回调298/297、有效消费292/295，内容/重复0；
原生RX错误2/3、补零2/3，正常终止、可观测资源归零/credit2。45.181903s观察含3s源，
不是持续45s/1440B/48k24/AUTO。OPEN快照checks1/result0，未撞到参考刷新竞态；旧失败未定因。
Host峰3172/3096、overflow0；原control FAIL保留。详见high-rate-memory.md新增硬件节。

提案层独立复现相同取时顺序缺陷，但发生在IND发送前，不能与历史ACK后的失败合并归因。
work_open父快照后取时，重查原始2s服务期限；G/T过期均不得发送/构造，未来/陈旧检查保留。
141大池/140默认ASan+UBSan组、两端SDK通过，选定OPEN2608B、SRAM119404B不变。
尚未烧录该增量；下一轮以新构建交换物理角色。详见native-channel-owner.txt日期节。

dfab39dd新候选已交换至G301/T305：45.144224s观察含3s源，正式RX299/300、有效消费293/299，
内容/重复0，原生错误1/0、补零1/0；TX300/306全部退休/取出但仍UNCONFIRMED。
正常终止且所列资源归零/credit2，Host峰各3080、overflow0。独立preflight观察两端通过，
没有撞到快照更新竞态，不定因旧失败；原control FAIL保留。详见high-rate-memory.md。


P2显式1440B中间候选的软件入口已接入：48k24 mono10ms/100SDU/s保持new1/flush1，
V6双向13槽，完整FORMAT/manifest依赖校验；76工具模型、两端SDK及随后关闭开关的320B
回归构建通过。独立观察核对正式回调计数及四条24bit CRC，旧综合覆盖明确unsupported/FAIL，
不运行未适配16bit假设；旧320B原结果完全相同。静态OPEN2608B/SRAM119404B，未测新水位。
这只是单SDU尺寸中间步骤，未计最终stereo5ms/30ms或真实AUTO。提交后才开始两板验证。
构建哈希、原始失败、复现及未覆盖项见pcm1440-single-sdu.md的B节。

2026-11-04 P2真机1440B中间候选失败保留：fa2acb9f后G301/T305两轮正式RX0/99、消费0/99；
交换相同镜像至G305/T301后为1/99、消费1/99，内容/重复0，但持续双向均未通过。
三轮45s完整观察中约1s业务后故障，不计3s/45s持续。最终所列资源0/credit2、Host峰3080/
8192B且overflow0；不是正常TERM/恢复验收。G原生RX提取/入队/Host门控需本机时间拆分。
工具失败旁支保存真实应用字节数与原始分层计数，严格正常child仍拒绝FAIL；缺TRACE/CRC/
校准不报告吞吐/跨端时延。78工具测试通过不等于硬件通过。证据、镜像哈希及未覆盖边界
见pcm1440-single-sdu.md C节和pcm1440-hardware-failure-evidence-20261104-r1。
最终48k24 stereo5ms/30ms、真实AUTO与原M0～M5继续未完成，goal ACTIVE。


1440B有界RX观测0cc11f4f真机G305/T301：正式RX/消费1/1与100/100，内容/重复0，但
G持续故障、补零93；最终所列池0/credit2。G两条原生队列记录都在约955/1682us内出队
并通过Host准入，服务同步门控丢1条；不是Host积压/stale造成此轮持续接收失败。
优先追进队列前的RX事件/描述符及同步/调度，不删门控、不因对账一致升级硬件PASS。
Host实测峰G3364/T3080、overflow0；仍缺独立CRC/校准时延。详见pcm1440-single-sdu.md D真机节。

2026-11-04 G持续RX续进：在显式1440B候选补三原生回调的有界原始前/后快照，first20/
every32最多48条，cookie防复用，重日志等真实控制/安全退休后输出。144/145主机组及
88工具测试、两端SDK/关闭开关的320B回归通过，默认signed仍原SHA；真实注册与8条跳转
均核对，首个旧审计拒绝原样保留。SRAM增3296B、OPEN2608B未变；尚未新硬件，不计
故障修复或AUTO。提交后烧录G305/T301核查原生回调/环，不更改wire/缓存/超时/credit。
详见native-rx-events.md和pcm1440-rx-events-evidence-20261104-r1。goal ACTIVE。

2026-11-04 bbd250d3 RX_EVENTS真机：G305/T301正式接收/消费1/1与97/97，补零93/3，内容/重复0；
45.181s观察但约1s业务后故障，持续双向FAIL。G END116次/RX16次，事件14长帧后直到115才
再次RX，中间采样SED累计/软件processed0；无DONE的旧长度不计新帧。采样最大跨度G522/
T517us含观测和嵌套，非纯复制；Host峰3080/8192、overflow0，所列资源归零/credit2。
接着核查ROM EM复制ABI，保持wire/槽/缓存/credit不变做复制开销对照；长TX与G缺RX
仅相关性假设。原FAIL、未知TX、CRC/校准缺口及最终stereo5ms/30ms/AUTO、M0～M5保留。
详见native-rx-events.md真机节及pcm1440-rx-events-hardware-evidence-20261104-r1，goal ACTIVE。

2026-11-04 接收复制候选：本机ROM em_rd→memcpy_s及ELF trampoline/flash memcpy已核对，
显式1440B私有payload偏移35→36且结构/总池不增，受检同步复制失败不发布。默认144/大池
145 ASan+UBSan组、91工具测试和两端SDK通过，SRAM122988B/OPEN2608B保持；旧结果复放
完全相同，未把静态路径/模型当成ROM性能。下一步提交后同配置G305/T301短测，仍保留
13槽/向、60ms缓存、credit2及原FAIL；最终stereo5ms/30ms/业务AUTO和M0～M5未完成。
ABI、固件哈希与失败测试桩记录见native-rx-events.md接收复制节；goal ACTIVE。

2026-11-04 847957ab受检复制真机G305/T301：正式接收/消费0/0与99/99，仍FAIL；45.157s
观察内约1s业务。T长RX事件15～19跨度由498～517降为258～279us，但G仍在自身长TX
退出后114附近才再有长RX；清理时10条全因fault拒绝、首条Host等待113852us，另记而非
归因初始缺RX。所列资源0/credit2、Host3080/8192且overflow0。复制开销改善不算故障
修复；继续独立核对空口事件边界与ES预留，保留V6/父连接保护和原验收。证据见
native-rx-events.md真机节及pcm1440-rx-copy-hardware-evidence-20261104-r1，goal ACTIVE。

2026-11-04 V7事件预算判别软件阶段：显式--pcm-1440-wide-event选择17/17与34槽，V6
13/13与26槽保留；标准airtime1404us不变，父连接/整除/相位/保护/容量及安装readback
守卫全留。默认145/大池146 ASan+UBSan组、93工具测试与两端SDK通过，OPEN2608B/
SRAM122988B未增长；旧硬件结果复放相同。不算新支持或业务AUTO，待提交后同G305/T301
真机判别；wire变更的静态/设计/未知边界见native-rx-events.md V7节。goal ACTIVE。

2026-11-04 548842f7 V7真机G305/T301：请求3s双向正常结束，正式回调295/291、有效消费
289/289、内容/重复/乱序0，原生错误4/9与补零5/9保留。独立首4帧/端24bit CRC与明确
wire/原生PHY/正常child观察通过，原综合仍unsupported/FAIL，非全量离线载荷或验收。
Host3080/8192、所列池0/credit2；trace48行上限导致12条采样overflow，显式记录。
仅支持事件边界相关假设，未定第一偏移/总跨度/相位根因；V6保留，接着交换角色。
未达99.9%/30ms/真实AUTO/M0～M5。见native-rx-events.md V7真机节和
pcm1440-wide-event-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 同548842f7两镜像交换至G301/T305：请求3s短流正常结束，正式回调299/300、
有效消费293/298、内容/重复/乱序0，原生错误2/0、补零1/0。首4帧/端独立CRC及
wire/PHY/正常child观察一致，原总unsupported/FAIL不变；Host3108/3080、池0/credit2。
45.170s完整观察不计45s持续；6/2未消费差额及trace12条采样overflow均保留。
V7不是新能力/AUTO，接着分离first_offset/event跨度及服务预算，再补多SDU/组安全计数、
flush/期限和实际业务planner初选/运行切换；原99.9%/30ms/恢复/安全/SLE/长测未完成。
详见native-rx-events.md角色交换节及pcm1440-wide-event-swap-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 独立方向预算诊断：V8=17/13、V9=13/17，两者event30及G/T预约30/34相同，
用于分离first_offset与总跨度，不开放支持/AUTO能力。CLI与原V7 wide互斥且保留旧语义；
单一FIRST/SECOND配置贯穿提案、peer/plan/native，父保护及失败不发布保持。默认147/
大池148 ASan+UBSan组、96工具测试、四端诊断SDK及三份基线SDK通过，旧V7/V6/320B
signed哈希及三份旧硬件JSON均不变。OPEN2608B/SRAM122988B未增加；未烧录新诊断。
先提交后当前G301/T305分别短测，主目标仍双声道5ms/30ms/业务AUTO及完整M0～M5。
详见native-event-boundaries.md及pcm1440-direction-margins-evidence-20261104-r1，goal ACTIVE。

2026-11-04 只读更正V7消费差额：既有RX_PUBLIC与layered_pcm已经将两种映射正式回调
减消费6/2对账为cancel_after6/2，expire_before/after及used0。无需再实现计数器；
之前将聚合差额留未知的记录保留并显式纠正。取消不计有效消费，不事后改验收分母；
逐帧取消身份、原生错误、补零与时延仍保留。摘要/输入哈希/既有工具复现见
pcm1440-playout-cancel-review-20261104-r1和native-event-boundaries.md纠正节。未改固件
或打断方向预算烧录，goal ACTIVE。

2026-11-04 ad9002ca V8真机G301/T305：17/13、event30正常完成请求3s短流，45.148s观察。
正式回调296/300、消费290/297、cancel_after6/3对账，内容/重复0，原生错误3/0、补零2/0，
提交拒绝0；独立首4 CRC/端及wire/PHY/正常child一致，原总unsupported/FAIL不变。
Host3156/3080、所列资源0/credit2。仅本轮有限结果，下一V9同30槽交换方向预算；
不把跨轮信道图/anchor变化下的单轮差异当严格RF因果，不计99.9%/30ms/AUTO达标。
详见native-event-boundaries.md及pcm1440-first-margin-hardware-evidence-20261104-r1，goal ACTIVE。

2026-11-04 ad9002ca V9真机G301/T305：13/17、同event30再次持续G缺RX，正式0/99、
消费0/99，约1s业务后fault，45.166s观察不计3s持续。明确wire/PHY/发布字段匹配，
正常child仍拒绝/原总FAIL；G END124/RX25，直到114才再有长RX。所列池0/credit2、
TX退休/取消分账，Host3080/3540，未删fault/同步门控。两相同总长方向预算的差异支持
first_offset/转向处理相关而非单纯总跨度；未证精确ABI/根因。正在恢复同V8镜像做
A–B–A重复，RF/map跨轮变化保留；原99.9%/30ms/AUTO/M0～M5仍未完成。
详见native-event-boundaries.md及pcm1440-second-margin-hardware-evidence-20261104-r1。

2026-11-04 A–B–A最后恢复原V8两镜像（未重建）：G301/T305正式297/300、消费291/298、
cancel_after6/2对账，原生错误4/0、补零4/0、内容/重复/乱序0，正常结束；45.123s观察
仍只是请求3s源。三轮V8→V9→V8为296/300→0/99故障→297/300，支持第一方向位置/
转向服务相关而非总event30即可准入；RF/map/anchor不同和未测14/15/16边界明确保留。
Host3316/3080，池0/credit2，独立首4 CRC/端及wire/PHY/正常child一致，原总FAIL不变。
下一步收窄服务余量并进入既有PROOF_SERVICE/TIMELINE等准入，不造新证明；随后双SDU
计数/flush/供给/映射与实际AUTO事务。详见native-event-boundaries.md和
pcm1440-direction-margins-aba-evidence-20261104-r1；99.9%/30ms/恢复/安全/SLE/长测及M0～M5未完成，goal ACTIVE。

2026-11-04 参考调度补查：独立核验3322/3372原控制器SHA、四个3322原库及旧增量表，
正式保存3372段表/0x7540主段/实际VMA ELF/匹配BiSheng有界反汇编。两版Host组字段
250us及控制器×2已确认；方向airtime+gap对齐、成员累计和安装路径复核，纠正旧单位U。
9工具测试通过，r4静态提取通过；r1映射重复加签名头的边界拒绝保留。没有设备操作。
静态表不是实际运行/WS63 ABI或吞吐证明；正式AUTO、30ms、多SDU及M0～M5仍未完成。
下一步统一WS63方向/交换/事件/父预算计算，保留V8与历史失败；详见radio-slot-budget.md。

2026-11-04 统一时隙预算实现：完整PHY+各向gap对齐、额外处理余量、精确peer偏移、
NSE/新包分别检查、event跨度、整组及真实父相位/提前/保护预算归一。实际CONFIGURE、
正常proposal、plan及native安装使用同一核心，去掉重复固定slot字段；不开放新模式。
默认148/大池149 ASan+UBSan与112工具项通过，两端SDK清单389/382哈希匹配。
音频SRAM122988B不变，OPEN/构造所选驻留2720/2880B，PHY outlined/ROM仍非完整上界。
尚未操作设备，随后提交并做两板参数/正式回调短回归。实际业务AUTO、逐SDU服务证明、
多SDU计数/供给和正常切换未完成；详见radio-slot-budget.md，goal ACTIVE。

2026-11-04 8066c924硬件短回归：统一计算保持V8 first17/second13/event30，两个物理G/T
映射均正常协商/正式PCM/TERM/释放，wire/PHY/发布及4CRC/端窄观测一致。G301/T305
正式299/300、消费293/297、RX错误1/0、补零1/0、cancel_after6/3；G305/T301正式
296/292、消费290/290、RX错误5/8、补零5/8、cancel_after6/2。四端内容/重复/乱序0、
池/TXPD/buffer0、credit2、Host3192/8192无越界。每轮源3s/完整观察45.14/45.18s，
不是长测，原control unsupported/FAIL和TX UNCONFIRMED保留；未校准、不计30ms。
实际AUTO/逐SDU服务、多SDU供给计数/更新事务/恢复安全SLE长测仍未完成。当前安装
G305=node1、T301=node2。见radio-slot-budget.md及slot-budget-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 周期服务时间轴纠正：本机标准§6.5.3.2.2/7.3.2.37确认同步锚点delay属于
交付关系，不能平移RF组起点。通用plan/publication只投影instant；未实现非零A/R的
原生入口明确UNSUPPORTED，保留T fine/回绕/guard。已有正式profile全A=R=0不改值；
但其内容收到不证明按标准r1定时交付。148默认/149大池主机组通过，node1 SDK404哈希
一致，SRAM122988及OPEN2720/构造2880不变；未烧录。下一步逐SDU准备/机会/交付/
消费预算，不能把当前0delay和60ms sink算协议时序完成。详见periodic-service-budget.md；goal ACTIVE。

2026-11-04 逐SDU服务必要条件C核心：按收集窗口/源抖动/批次cutoff、每PDU新传event、
最后分片RF结束、标准交付和sink期限逐帧核对；复用周期需求及slots，不给proof位。
默认149/大池150 ASan+UBSan组及5工具测试通过；独立离散事件核对2880合成32B/350us
配置零差异（284满足模型必要条件，其余按窗口/准备/交付/期限分别拒绝）。
node1 SDK384清单哈希通过，但函数尚无正式planner调用者，链接GC；signed与7cd1f389
组起点修正相同，未烧录。本地声明上界不是测量，不计实际AUTO或多SDU执行。
下一步真实业务planner/时间执行、多包安全计数及持续供给；详见periodic-service-budget.md；goal ACTIVE。

2026-11-04 第一方向余量细分/实际时隙原值软件里程碑：复用8066c924统一budget，诊断
1/2/3额外处理槽对应14/13、15/13、16/13，不自动声明能力。新增既有PHY边界raw env/
SED快照与退休后任务单行输出，新manifest要求独立核对，旧A–B–A JSON重放完全相同。
参考调度r4的54个input/output哈希匹配；默认153/大池154 ASan+UBSan与72工具项通过。
first2两端SDK394/387项哈希通过，静态SRAM123052(+64)B、OPEN2720/构造2880B。
尚未烧录本候选；接着保持G305/T301短测及交换角色，不能据几何关闭多SDU供给/计数、
实际A/R时间执行/业务AUTO/30ms/安全恢复SLE长测。详见native-event-boundaries.md，
证据first-margin-sweep-evidence-20261104-r1；goal ACTIVE。

2026-11-04 cf44e9c2 first2(15/13,event28)真实两板：G305/T301及交换G301/T305均正常
完成请求3s源/45.144与45.172s完整窗口，正式回调300/299及298/300，消费294/297及
292/297，内容/重复/乱序0，补零0/1及2/0、原生错误1/2及2/0保留。cancel_after全部
解释回调→消费差额，所列资源0/credit2，Host3192及3220/3192无越界。真实raw时隙
匹配；首版误用SED91运行不变量的FAIL保留，a6a6b8ab仅将该u8标未知，不改原control
unsupported/FAIL或PCM验收。不是5ms stereo/30ms/AUTO/99.9%/完整M0～M5通过。
正在按同条件测14/13；详见native-event-boundaries.md及first2-hardware-evidence-20261104-r1，goal ACTIVE。

2026-11-04 cf44e9c2 first1(14/13,event27)两板两角色短测：G301/T305正式300/300、消费
293/298、补零2/0、原生错误2/0；交换G305/T301正式300/297、消费294/294、补零1/3、
原生错误2/4。每轮请求3s/完整观察45.193/45.177s，内容/重复/乱序0、cancel_after
解释全部差额、所列资源0/credit2、Host3316/3192和3192/3192无越界。wire/raw/正常
child/4CRC每端窄观察匹配，原总FAIL与TX UNCONFIRMED保留。SED91仍未知，不改报1。
两构建428源快照等cf44、哈希441/387通过；静态OPEN2720/构造2880B。70.942ms本地
消费最大值保留，未校准/未算30ms通过。已安装G305/T301 first1且正常停机；没有外设
或LA测量。本阶段不证明14最小或AUTO；下一步双SDU顺序载荷/安全计数/flush/credit/
供给、标准A/R执行及真实planner/切换。见native-event-boundaries.md和
first1-hardware-evidence-20261104-r1；原M0～M5及全部未完成验收继续，goal ACTIVE。

2026-11-04 原生TX计数窗口软件：纠正cal_basecnt stub逐调用递增，实际producer明确
SED/后增软件两域、最多2个新PDU的组内ordinal、39bit整组边界、重复调用及回收/暂停
不重用额度；错配保留INFLIGHT并唤醒Host，OPEN分配中配置变化回滚。正式native/plan/
source/RX仍只准入单SDU/new1/FT1，不假称5ms双声道已支持。177默认/178大池ASan+
UBSan及98工具项通过，旧四份14/13/15/13报告重放相同。两端SDK387/388哈希匹配，
静态SRAM123268B(+216)、OPEN2720/构造2880B，producer入口128B而非完整峰值。
待提交后在同14/13单包配置做真实计数/PCM/释放及角色回归。多SDU收集/映射/flush、
标准A/R执行、真实AUTO和原M0～M5未完成。证据tx-counter-window-evidence-20261104-r1，
详见native-tx-counter-window.md；goal ACTIVE。

2026-11-04 7c3f3802计数窗口硬件正常回归：同14/13、新包1、1440B/10ms/mono/60ms
两映射均正常协商/正式回调/TERM/ACK/回收。G305/T301正式298/296、消费292/293，
交换G301/T305正式299/300、消费293/298；内容/重复/乱序0，补零2/4与1/0、原生
错误2/4与1/0保留。TX接受/装载/退休/取回300/304及300/305，groups同数、quota/
counter faults0；两域差1/4原始计数及4CRC每端独立核对。所列资源0/credit2，Host
3220/3192及3192/3192无越界；每轮源3s/完整观察45.150/45.137s，不算长测。原总
FAIL/TX UNCONFIRMED不变。已安装G301=node1/T305=node2且PCM正常停止。新双PDU/
故障路径仍仅模型，未真机开放；下一步标准收集/交付时间、两SDU/RX/flush及实际
planner/AUTO。见native-tx-counter-window.md和tx-counter-window-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 PCM源时间输入修复：区分绝对计划与生成后TCXO观测，保持计划+100ms旧期限；真实Host dispatch按ticket/流代次传到原生结果，旧诊断unknown。默认178/大池179 ASan+UBSan及121工具测试通过，两SDK与实际新路径/安全门审计通过；尚未烧录。标准A/R执行、逐业务预算与AUTO仍未完成，详见pcm-source-origin.md；goal ACTIVE。

2026-11-04 6000f318生成元数据真机两角色：G301/T305正式294/300、消费288/298，交换G305/T301正式295/295、消费289/293；四端内容/重复0但RX错误和补零保留，T301源index63有1次NO_CREDIT。每端4条源计划/生成观察/原生结果精确对应，原截止不变，所列资源0/credit2、正常TERM/ACK。3s源与45.167/45.149s观察分开，原总FAIL及TX UNCONFIRMED不改，不计跨端时延/完整标准时间/AUTO。见pcm-source-origin.md与pcm-origin-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 业务候选预算组合：新增audio_iob_business_measure，从实际业务query重新推SDU/周期/分片/事件，统一完整PHY、父窗口、当前槽与每SDU服务期限；逻辑方向显式映射，失败不发布。默认179/大池180 ASan+UBSan、1080独立组合零差异（仅26模型可行）及两SDK编译通过。模型无生产planner调用且被链接GC，signed与6000f318相同，不挪用其硬件结果；A/R定时、多SDU/flush、实际AUTO事务和全部未通过M0～M5继续。详见business-slot-budget.md，goal ACTIVE。

2026-11-04 有界定时RX原语：复用12槽及分片逻辑，持有完整SDU到delivery，缺片／hard-deadline报告LOST；任务逐回调重读时钟、错误保留、绝对目标查询和停止回收。默认180/大池181 ASan+UBSan、两SDK与7栈工具测试通过，SRAM+144B、OPEN2720/构造2880B保持。timed函数未在生产调用且被GC；G instant/载荷原点/本地时钟映射、真实wake仲裁、A/R与多SDU执行及AUTO/M0～M5未完成。见timed-receive.md；goal ACTIVE。

2026-11-04 a68952e8共享legacy装配真机回归：G305/T301正式291/291、消费287/289、T拒绝4；交换G301/T305正式294/300、消费288/298、拒绝0，内容/重复0但RX错误与补零保留。3s源/45.177与45.162s观察，资源0/credit2、正常TERM/ACK；timed API仍GC，原总FAIL及TX未知。T301 index298有ticket294退休782us后仍未Host取回的交叠证据（DONE等待1446us），下一步优先有界完成收集与新生成顺序，不能据此解释其它3次或扩大credit。修正显式observed_origin拒绝观察语义，52工具测试通过，不改整体门槛。见timed-receive.md及timed-rx-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 RX counter→group／SDU身份接入真实Host：固定4份自身OPEN/profile／raw radio记录，静止后输出，非法ordinal不回调；时间投影失败仍保留LOCAL基线。默认193/大池194 ASan+UBSan、126工具、两SDK通过，SRAM124756B、OPEN2720／构造2880B，RX分支496／480B独立。零原点关系待两板观察，SED76未知；A/R、多SDU、AUTO、30ms及M0～M5未完成。详见rx-group-identity.md与rx-identity-evidence-20261104-r1；goal ACTIVE。

2026-11-04 483dc457 RX身份两角色硬件：G301/T305有效原生302/300、正式301/300、消费295/298、原生错/补零均0；交换G305/T301有效299/295、正式298/295、消费292/293，原生错/补零2/5保留。共1196有效记录event/phase匹配、每端4metadata/CRC独立见证，源拒绝0，分层账/所列资源0credit2、正常TERM/ACK。Host均3192/8192无越界；源3s/完整观察45.158/45.146s，原总FAIL/TX未知保持。这里只支持BN1/FT1原点关系；未执行A/R/timed、多SDU/AUTO/30ms，M0～M5未完成。现安装G305/T301且正常停止。见rx-group-identity.md与rx-identity-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 G目标→TCXO条件窗口：audio_radio_task_project覆盖完整125us相位、前后读数、显式rate/association/read扩展，真RX首次4条已调用并保留自身参考/owner。当前设备offset-only，physical_bound_verified=false，不启用A/R或timed。默认194/大池195 ASan+UBSan、129工具、两SDK/128生产源及426/402哈希通过；SRAM125236(+480)B、OPEN2720/构造2880B，RX分支528/512/480/464独立。尚未烧录；实际业务AUTO与M0～M5未完成，见radio-target-window.md及radio-target-window-evidence-20261104-r1；goal ACTIVE。

2026-11-04 4f75eaa8两映射硬件窗口：G305/T301正式300/298、消费294/296、原生错/补零0/2；交换G301/T305正式300/300、消费294/298，错/补零0/0；内容/重复/乱序/公开溢出0。16实际capture宽4～12us、offset-only窗口131～139us独立匹配，但物理误差界未验证；同板host-target条件3897～4517us表明A=R=0当前r1已过，不能直接开timed。资源0credit2/正常TERM/ACK、Host3192/8192，3s源/45.123与45.137s观察，原总FAIL/TX未知保留。现安装G301/T305并正常停止；下一步实际MAC接入t0/复制过期/收集/r1/绝对wake，实际AUTO和M0～M5未完成。见radio-target-window.md与radio-target-window-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 native接受事务：EM复制后及实际QUEUED发布后复核clock/期限；失败在IRQ排除内撤回尚未交Controller的临时节点，无accepted/完成/credit债。每实际接受PDU保存copy_begin/发布before-after，原generated/deadline不变。默认194/大池195 ASan+UBSan及135工具、两SDK403/405清单通过；SRAM125492(+256)B、OPEN2720/构造2880B，publication80/channel160选定路径。尚未烧录；这是native PDU接受输入，未完成原始SDU收集/标准t0绑定/A/R/多SDU/AUTO。见native-tx-acceptance.md及tx-acceptance-evidence-20261104-r1；goal ACTIVE。

2026-11-04 37adc3c5接受守卫两映射：G301/T305正式295/300、消费289/298、原生错误描述符5/0、补零5/0；交换G305/T301正式297/295、消费291/293、原生错4/6、补零3/5（分别记录，不能混用）。16真实接受区间/源/期限/装载独立匹配，copy_begin→before322～325us、publish11～16us，同ticket全段334～340us；仍位于IRQ排除区，下一优先缩短该临界区并核查EM写ABI/所有权租约，不能认定已是RX错误根因。拒绝/回滚硬件计数均0，故障仅主机模型；资源0credit2/正常TERM/ACK，Host3380/3220及3588/3192无越界。源3s/观察45.180/45.147s，原总FAIL/TX未知保持。现G305/T301且正常停止；MAC SDU收集/A/R/AUTO及M0～M5未完成。见native-tx-acceptance.md及tx-acceptance-hardware-evidence-20261104-r1；goal ACTIVE。

2026-11-04 条件A/R服务时间软件候选：在真实完整单SDU入口和原生counter上接收集
选择/不可变窗口，owned复制和QUEUED后复核并绑定目标G；RX复用池持有到实际映射r1，
最早r1加入绝对wake仲裁。隔离A8/R6/source phase2ms、保留1440B/10ms mono/60ms/
14/13空口几何，offset-only物理误差界未验证，不自动宣告能力或AUTO。200/201 ASan+
UBSan、135工具、两SDK及legacy基线通过；六旧JSON重放相同，OPEN2720/构造2880保持。
正式PCM/资源/时序硬件尚待提交后两映射验证，不能挪用前轮。见service-timing.md及
service-timing-evidence-20261104-r1。业务planner/运行更新、多SDU/flush、时延校准、安全
恢复/SLE长测与原M0～M5继续，goal ACTIVE。

2026-11-04 9f868d41条件r1两映射真实失败：G305/T301正式254/282、消费248/280，
交换G301/T305为256/282、251/280；G拒绝13/16、r1 late45/39，T late各1，G均STOP
完成后RELEASE TIMEOUT。两端资源所列0credit2/正常TERMACK，Host峰3192～3380无越界。
T四帧绑定与r1见证匹配但全轮质量失败，G故障缺完整trace，不能补造。原总FAIL/TX
UNCONFIRMED/物理误差未知保持。先查有界wake/拒绝分类，并将重诊断移出控制应答
关键路径作同参数判别；既有flush不重做。见service-timing.md及service-timing-hardware-
evidence-20261104-r1。业务AUTO/切换/多SDU/全部M0～M5未完成，goal ACTIVE。

2026-11-05 控制关键路径诊断后移软件：cold gate阻止原生退休到公开RELEASE之间的
重raw/radio/ledger打印，复用已存在的安全/媒体最终静止入口释放；+1静态字节，不动
A8/R6/1ms装载/2msdispatch/60ms缓存及状态结果。200主机、138工具、两SDK/实际门控
见证及474/417哈希通过，尚待提交后真实对照，不能预判解决TIMEOUT/r1。见service-
timing.md与service-report-evidence-20261105-r1；M0～M5/业务AUTO ACTIVE。

2026-11-05 17e7aca2最终诊断后移真机两映射：G301/T305、G305/T301四端STOP/RELEASE
正式完成result0/ENDfault0，重日志在RELEASE/安全退休之后，耗时1.66～1.72s，原超时
本轮未复现。资源所列0credit2、Host峰3192～3460/8192无越界。正式253/282及242/273，
消费247/280及238/271，G本地r1 late44/53与拒绝16/19保留；总体FAIL/TX未知不改。
下一步有界token绑定timer→bridge→Host→r1及拒绝分类，不能盲调prio或加大缓存；
之后接实际业务预算/更新。详service-timing.md与service-report-hardware-evidence-
20261105-r1。现安装G305/T301且正常静止，原M0～M5/最终stereo5ms/AUTO ACTIVE。

2026-11-05 运行期预算埋点软件：真实token/due/IRQ→bridge enqueue bracket→Host enter/exit，
pending合并与callback内未来IRQ分开，固定16条；adapter四阶段/13原因及前4失败原始
快照，部分证据flags严格，不复用上次choice。202/203 ASan+UBSan、145工具、八旧JSON
重放相同，两SDK418/420哈希通过，SRAM输入129687(+2108元数据)B/OPEN2720保持。
未调整prio/A-R/相位/队列/缓存/credit；硬件待提交后实测，下一步用同次事件找G侧
运行时间缺口再改实际业务预算/更新。见wake-service-budget.md。M0～M5/业务AUTO ACTIVE。

2026-11-05 8fde50e6单映射G305/T301预算实测：wake16×2/token/r1和拒绝分类独立匹配，
G8拒绝=SELECT2+PUBLISH6，T1=PUBLISH1，全为实际TIMEOUT而非credit；首G迟帧由同token
1228+678+404=2310us组成，32个Host均抢占enqueue返回。正式268/289、消费264/287，
r1late32/1仍FAIL；STOP/RELEASE/资源0credit2、Host3192无越界。Host hot math有64bit
商余数，下一步保持全校验的有界数学等价优化及真实对照，非盲调priority/扩大缓存。
本候选尚未交换角色。详wake-service-budget.md与wake-budget-hardware-evidence-
20261105-r1。实际业务AUTO/更新/全部M0～M5 ACTIVE。

2026-11-05 radio hot math软件：仅在已有±1s/encoded bounds证明之后用signed32商余数，
零率跳过恒零64bit ceil；全校验/窗口/priority/缓存/credit保持。原版独立实例100000
向量/500000调用零差异、失败输出不变；202/203 ASan+UBSan、147工具、两SDK424/424
及实际RV32除法/零分支见证通过，SRAM129687不变/OPEN2720，硬件尚待提交后AB/交换。
见radio-math-cost.md及radio-math-evidence-20261105-r1；业务AUTO/M0～M5 ACTIVE。

2026-11-05 f5e4a064 radio数学两角色实测：G305/T301正式268/286、消费262/284，交换
G301/T305正式273/293、消费267/291；内容/重复/乱序/公开溢出0，但G r1late27/23、
收集拒绝8/6，原生错6/6与3/0、补零31/14与26/7保留，总FAIL/TX未知不改。正常
STOP/RELEASE、资源0credit2，Host3192/3192与3220/3192无越界。每轮源3s/观察45.174
和45.180s，非长测。新增独立运行预算核验（152工具通过）取得16源/16r1精确关联；
G305首LOST由275+1377+485=2137us组成，上一源Host跨due1438us与其中等待重叠，
不能重复相加。数学不是全部根因，继续真实业务planner/父相位/任务期限与跨组资源，
再正常AUTO更新；3322/3372的30/24参考哈希仍匹配，不重做几何模型。详radio-slot-
budget.md最新审计、radio-math-cost.md及radio-math-hardware-evidence-20261105-r1。
当前G301/T305正常静止；最终stereo5ms/30ms、安全恢复SLE长测及全部M0～M5 ACTIVE。

2026-11-05 source相位预算软件接入：实际accepted wire＋同次clock capture导出对向r1，
在TX cutoff与下次RX任务余量内求125us对齐相位，不再在新候选固定+2ms。旧相位保留
对照，原A8/R6/14-13/60ms/credit不动。3ms源due→Host退出和500us handoff仅声明，
无物理上界证明；放不下拒绝，actual前缀超预算单独报告。203/204 ASan+UBSan、158工具、
500000旧接口比较零差异、两SDK425/424清单与各231份C/H一致、实际调用见证通过。SRAM
129823(+136)B、OPEN2720/构造2880保持；硬件待提交后G301/T305及交换，不能挪用
f5e结果。见source-phase-budget.md及source-phase-evidence-20261105-r1。业务AUTO/更新、
多SDU/资源/校准与M0～M5继续ACTIVE。

2026-11-05 c018d5c8 r1现场三轮完成：G301-r1/r2正式300/300与298/300，交换G305正式
295/295；native错0/0、0/0、1/5，补零0/0、2/0、5/5。六次dispatch迟到在两物理G
复现，总2064～2302us，timer168等+fire→enqueue1334～1537+enqueue→Host80～103+
Host420～442明确，前一component未跨due；不是优先级/ISR根因已证明。G3054现场+1
遗漏真实触发容量，T错误分支未触发。1819源job对账/最大2756/overrun0，STOP/RELEASE/
TERMACK/资源0credit2，Host最高3780/8192无越界。三次各3s源/45.188、45.182、45.168s
观察非长测；首轮rx_targets前缀不足FALSE、旧无过期谓词及总FAIL/TX未知不改。
新失败现场完整性三轮全部TRUE。继续拆notify返回/relay wait/实际优先级，再对照
实际唤醒修复，不扩大r1/cache；业务预算/AUTO、资源、多SDU、正常更新/M0～M5 ACTIVE。
见r1-failure-budget.md及r1-failures-hardware-evidence-20261105-r1，当前G305/T301静止。

2026-11-05 r1失败现场软件候选：portable第一4真实失败+全计数；真实push/poll返回后
同IRQ区间取timer及当前Host快照，当前回调外/未返回enqueue/无关或后触发timer都保留
未知。跨RX重建保留父代次历史，assembler与native fence epoch分开；原2ms判据不变。
207/208 ASan+UBSan、146工具、两SDK通过，清单430/427；应用C/H相同，仅1个未链接
host测试后加恢复反例。SRAM+1048B/OPEN2720/构造2880不变；四旧报告重放相同。
软件提交时未烧录；后续G301/T305先复现再交换，没有迟到只记未触发。详r1-failure-
budget.md及r1-failures-evidence-20261105-r1；完整预算/业务AUTO/资源/更新及M0～M5 ACTIVE。

2026-11-05 499bbebf实际源Host job两映射完成：1210次直接对账，最大2168us、overrun0；
正式RX G305/T301为299/299，G301/T305为292/300；消费293/296及286/297。内容/重复/
乱序/公开溢出0、每端4正式CRC匹配，但native错0/1与3/0、补零0/1与7/0；G301仍r1
late4/过期准入1，源job预算不能证明完整Host服务。STOP/RELEASE和TX退休均有账、
所列资源0credit2、Host3208/8192无越界；源3s/窗口45.173及45.192s，非长测。旧G侧
layered无取消/过期谓词FAIL、总FAIL及TX未知保留。b8bb7459仅修正同post/entry/exit
完全相同的双timer归属，保留原失败报告；136工具通过，旧两报告相同。见source-host-
job-budget.md及source-jobs-hardware-evidence-20261105-r1；当前G301/T305静止。
下一步有界r1失败现场、跨组持有/多SDU、生产业务初选及正常更新；3ms不是未来界，
不授予PROOF_ALL，不替代3322/3372完整机制、stereo5ms/30ms或M0～M5，goal ACTIVE。

2026-11-05 实际源Host job软件接入：从执行处绑定真实post而非同due未来IRQ，全部attempt
与公开提交/拒绝对账，前4明细+有界总量/峰值/overrun；同代次不得清证据，静止后输出。
204/205 ASan+UBSan、135工具及两SDK通过；清单432/425，各231 C/H一致；SRAM+536B，
OPEN2720/构造2880保持。GCC共享clock helper/内联event按真实调用校验，r1拒绝保留；
两旧PHY重放相同。硬件待本软件提交后，3ms仍声明且物理bound0，不升级SERVICE/AUTO。
见source-host-job-budget.md/source-jobs-evidence-20261105-r1。继续跨组资源/实际业务初选/
正常更新与native RX错，不以补观测完成3322/3372同等完整预算；M0～M5 ACTIVE。

2026-11-05 4794bf3b source相位预算两物理映射：实际均250us，四端TX期限拒绝/本地r1
late均0；G301/T305正式298/300、消费292/297，交换G305/T301正式295/297、消费289/294。
内容/重复/乱序/公开溢出0，native错1/0及5/4、补零1/0及4/3、G301过期准入1仍保留。
STOP/RELEASE/TERMACK和所列资源0credit2，Host均3192/8192无越界。源3s/观察45.143
及45.159s，原总FAIL/TX未知/物理bound0不改。16源中仅3条实际deadline post包含生成，
due→Host exit1824/1572/2244us；其余13条生成早于同due后续post，真实源post未知，
不能放宽匹配把3ms变绿。下一步在源执行处直接关联当前Host post/聚合job成本，同时
排查native缺失并接业务planner/资源峰值/正常AUTO更新。当前G305/T301正常静止；
详source-phase-budget.md及source-phase-hardware-evidence-20261105-r1，M0～M5 ACTIVE。

2026-11-05 dbb85283到期服务三轮：G305重复及G301交换，正式290/290、292/294、
290/300，消费284/287、286/291、284/297；G late1/3/5、late push各1，native错
8/10、5/6、4/0，补零9/10、8/6、9/0仍FAIL。G tail0，T11次最大1718us，不记G修复。
1816源job全部对账最大2935us/overrun0，完整callback可3153us，不能漏出Host预算；
STOP/RELEASE/所列资源0credit2、Host3208/8192无越界。三次各源3s/45.173、45.165、
45.005s观察，非长测；TX未知/时钟物理界false/普通SLE完整回归未测均保留。精确raw
看到fire时task1 priority0与TIMEOUT返回重叠，名称/完整干扰未知，不盲调25/11。
下一步独立RX入队唤醒和整个Host响应/原生错，再跨组资源、多SDU及真实业务AUTO/
正常更新；M0～M5/stereo5ms/30ms ACTIVE。详due-service.md及对应hardware evidence。

2026-11-05 be5905fc RX发布事件供给三轮：G301/T305、G305/T301重复，1803发布与
通知完全对账，late push均0；正式295/300、292/296、298/300，消费289/295、286/291、
292/295，G dispatch late5/5/1仍FAIL，native错1/0、3/4、0/0，补零5/0、8/4、1/0保留。
1811源attempt最大2473us/overrun0，正常STOP/RELEASE/所列资源0credit2，Host最高
3620/8192无越界。各源3s/观察45.195、45.199、45.180s，非长测，未外部时延校准。
停流核实task1=Swt_Task0，但本轮fire多31另有5，不当全因；实际TCB108/+52，拒绝
其它CU/工具96类型。FSM入口会mutex(-1)、满页btos_new408，不能直接放ISR。继续
Host入口due优先与完整IRQ/FIFO响应预算、跨组资源、多SDU和真实业务AUTO/更新；
全部M0～M5/最终stereo5ms/30ms ACTIVE。详rx-task-wake.md与rx-notify-hardware证据。

2026-11-05 dabc638c入口due三轮：G305重复各late2/0，另late push1；交换G301该轮
late0但native错4。正式297/299、296/297、295/300，消费291/294、290/292、289/296；
1781次入口服务、1802发布通知、1813源job最高2599us/overrun0，正常STOP/RELEASE/
所列资源0credit2，Host峰3668/8192。源各3s/45.146、45.162、45.191s观察，原总FAIL、
中间runtime false、G layered false均保留；不是长测、外部时延或AUTO通过。仍需完整
IRQ/FIFO响应、跨组资源、多SDU和实际业务planner/正常更新，M0～M5继续ACTIVE。
详due-service.md及due-entry-hardware-evidence-20261105-r1；已装G301/T305正常静止。

2026-11-05 8ab0bf71改原生PHY安装为接受wire经统一受控catalog解析；默认服务能力/
peer严格子集不放宽，MCS10依赖既有版本关联。212/213 ASan+UBSan、276证据、11栈
工具和两SDK通过，SRAM不增，OPEN2720/构造2880。两物理映射同PSK基线回归2652次
PHY读回匹配，正式292/300及297/297，消费286/296及291/292；native错7/0及3/3、
G301迟到1仍FAIL。1208源job最大2552us，无3ms超限，正常释放/资源0credit2、Host
峰3604/8192。各源3s、45.168/45.174s观察；不算另一PHY已真机协商、在线切换或AUTO。
新失败fire task18/priority5且enqueue→Host1098us，不能全归Swt_Task；需原现场入口/
IRQ/FIFO预算。软件timer私有布局已只读核6函数，无新kernel探针。继续真实业务query/
peer/安全/资源快照和正常更新；stereo5ms/30ms、M0～M5 ACTIVE。详radio-slot-budget.md
及radio-resolve两份冻结证据；已装G305/T301正常静止。

2026-11-05：时间闭环已接续b59f2dadd原因/身份、5690dcc4接收完成起点及绝对消费轴、
8ae7501f真实硬件记录。G305/T301短测正式RX各298、消费293/294；1个完整帧Host迟派发仍失败，
交换G301/T305两轮未运行PCM；原总FAIL保留。3526ec76补构造前相同instant参考复核，
未放宽发布检查/重用child身份；旧失败已由guard精确定位coarse相同、fine102→101。
当前新增源实际生成首末/关闭边界及consume返回全帧本机账：主机230/231、工具91与两SDK通过，
未将其冒充硬件成功。参见runtime-time-observation.md及receive-budget-timeline.md。
仍需先两板交换角色/停止及真实时间观测，再修service/business中整份buffer重复算sink_delay的
影子预算；AUTO仍0，正常0x25/26生效/切换、物理校准、30ms、恢复/SLE/安全/长测均未完成。

2026-11-05 719f6f5b硬件：四次烧录/复位0，两轮G301/T305与G305/T301均正式PCM后正常STOP/
RELEASE；每端原生退休/取回对账、池/TXPD/buffer0、credit2，TX均UNCONFIRMED。
正式RX295/297和296/297、实际数字消费290/293和291/293，内容bad0；G两轮各4个完整帧
因Host派发>2ms丢弃，T均0。新全帧consume-return缓存60.464～61.982ms，全部超过60ms名义
目标；LOCAL/no外部校准，不能证明100ms或30ms。源实际首末跨度约2.990～3.030s，观察各45s，
不冒称45s持续PCM；原control整体FAIL及G分层失败保留。precheck重试均0，偶发OPEN根因
未在硬件复现关闭；完整资源/故障恢复/安全/SLE/长测均未完成。详runtime-time-observation.md及
runtime-time-hardware-evidence-20261105-r1；当前G305/T301已正常停止。接续修正模型缓存起点及
同一Host内长工作/重臂与响应预算，不改变2ms来伪装修复。

2026-11-05 cf08f2ed已将接收完成起点接入service/business/Host planner及RX租约，schema1旧模型
保留，schema2共同相位不随每帧arrival重建；缺失响应/时钟界为UNKNOWN，仍execute0。
两映射实际记录v4完整，但正式RX283/289和297/300、消费278/285及292/296，原生错14/11及2/0、
G迟派发4/1仍FAIL；不择优或平均坏轮。可见正常释放0/credit2、Host峰3400，源真实首末约3s、
观察45s分账。详business-receive-budget.md；当前G301/T305已停止。继续Host同post时间拆分/
优化与软件启停、真实业务/peer音宿合同、多SDU及正常更新；M0～M5、AUTO、30ms未完成。
