# 默认PCM的退休报告生命周期

接续0d3becc2。69aec32f两角色短测均G RELEASE TIMEOUT；G305另有重复CLOCK_RETRY
记录。首事件map已取得真实见证，但不解决这些独立失败。旧控制结果/原UART及
first-parent-pcm320-hardware-evidence-20261113-r1全部保留。

## 已复核的直接路径

audio_service_session_channel_poll原先在处理deferred SSAP响应之前执行raw/radio/
ledger/map等同步批量输出。native退休只证明媒体引用已清理，不证明RELEASE响应
已经发送或正式应用完成。一个printk替换多次printk仍可能阻塞Host；本次不通过
延长2s、删检查或把响应提交当发送完成来消除失败。

## 默认非cold-control PCM的改变

1. 现有媒体/原生生命周期继续先正常poll。native CLOSED、TX/RX及owner引用确实
   退休时，只冻结现有四槽父map尾部和值对象身份，再输出原小型退休状态标记。
   不等待观察结果，不清owner故障，不改变提交/credit或协议返回。
2. raw/radio/ledger/map批量报告在正常流中暂存已有计数对象，不增加媒体队列或新
   任务。deferred响应走原SSAP respond→正常Host poll→native队列推进。
3. endpoint收到真正的公开RELEASE完成、进入DONE且core为DISCONNECTED后，才
   调用audio_service_session_reports_flush。它复用释放AP/媒体/操作队列/SSAP
   local_idle门禁，包括实际native pending/list/分片状态。BUSY只等待正常轮询；
   不执行协议，不移动时间目标，不释放资源，不把请求接受算完成。
4. 门禁通过后一次输出已有计数和冻结的map尾部，再打印完整endpoint报告。原
   STOP/RELEASE的完成时刻早于这些打印；原2s边界在实际完成回调中继续检查。
   观测失败以map/capture结果报告，不改已完成操作结果。永久缺证据不能判通过。
5. CLOCK_RETRY增加parent/native epoch范围的一次输出身份，防止正常退休后遇到
   真实父链故障时第二次打印同一不可变计数。新scope重置；API失败不标成功输出。
   不把两条旧count0解释为两次retry，旧重复行仍按原严格判据失败。

冷控制构建继续使用现有journal/后置出口；普通非PCM对照不改为本策略。新字段
pcm_retired_report_version=1仅声明默认正式PCM的上述报告契约，不是所有配置、
安全/恢复或实际空口能力验证。窗口、PHY、缓存、r1/2ms、credit、载荷均不变。

## 冻结父图而非延迟后重读

audio_channel_map_capture由所属Host在实际媒体退休边界执行，在一次IRQ排除区
复制原四槽native snapshot/timeline entry，保存generation、child epoch、installation、
task及本机TCXO。无print、应用回调、分配、无线clock latch或安装授权。独立
audio_channel_parent_snapshot属于该单通道会话报告，不扩充调度timeline。

延迟后的audio_channel_map_report_saved只读这份值快照，不借用旧LM指针，也不把
更新后的parent current map冒充媒体退休时的状态。初始首event见证仍来自native
slot；两者仍须通过完整版本链/转换/窗口/readback检查。capture失败保留错误，
不能以当前寄存器补造。若新OPEN越过未输出的旧快照，记录dropped而不阻止协议；
观察器不能判完整。全局静态存储由现有单Host/单channel所有者及代次门禁保护，
不是可重入、多连接日志服务。

## 独立核对与边界

channel_map_evidence.py在声明新版本时要求：公开成功RELEASE行早于四类批量报告，
且只有一条RETIRED_DETAIL_SCOPE，parent/child/role/handle/installation匹配；
0<captured_us<=begin_us<=end_us，capture/map结果0、dropped0、released/idle1。
观察器仍拒绝重复CLOCK_RETRY、旧map FAIL、真实故障和缺失证据，不重写原control。
打印墙钟时间可以超过2s，因为它不是公开操作的完成延迟；不能由此宣称最坏Host
响应/E2E指标已证明。跨端时钟不直接相减，单次本机最大值不充当上界。

模型覆盖：SSAP BUSY/AP未释放禁止输出；同scope一次打印；真正RELEASE完成后
保持原完成时间/原deadline、允许等待控制idle；真正late RELEASE仍故障。实际C
报告测试证明工作map不可再读后冻结尾部不变，错安装/任务/上下文失败。独立
Python反例覆盖缺行/重复/先打印后完成/错误身份、时序和dropped。主机结果不是
硬件通过，也未量化IRQ复制/后置打印的完整抢占开销。

此默认诊断出口并非通用异步UART/DMA日志服务；持续流与任意新控制并发、长期
有界导出仍须独立工程验证。没有增加逐帧日志，也不扩大PCM池来掩盖等待。
本阶段验证及固件/日志/提交在后续记录；原M0～M5、安全、SLE、恢复、AUTO、
时延和长测要求保持未完成。

## 软件验证，硬件待执行

- host-retired-report-20261113-r2：410/410；pool-1440的r1：411/411，ASan+UBSan。
  r1初版模型也通过，r2另加入“公开RELEASE按时完成但后续控制idle等待超过原期限”
  反例，证明保留原完成时间/期限且不伪造late失败；原真正late RELEASE测试仍通过。
- retired-report-tools-r1.log：125项通过。retired-report-legacy-replay-r1.json
  记录20轮旧空ISO成功及6轮旧PCM失败/观察的26份对象重放一致，不是26轮新硬件。
- build-retired-report-node1/2-20261113-r1：SDK exit0，315项组件C/H/CMake与两份
  模型及当前源码SHA一致，业务argv仍来自pcm320-baseline.json。
- 两签名SHA：cba8c28beecfdbb7c997b92e53558e9a86fc509e4776c815a02bd12e3ad5ff53、
  eb3a7206e53f70bc3b0fae6582e8e15e55dbf5d2bf4a49478e44533f40d39c57。
- stack-retired-report-node1/2-20261113-r1保留静态指令/调用边/未知ROM及上下文项。
  selected OPEN2816B不变，capture入口32B、reports_flush64B、parent_maps256B；
  不构成全栈峰值或IRQ时长上界。原Host8192B及检测不变。
- 同配置组件SRAM输入段104693→105149B，+456B均来自会话的值快照/标志；不是
  完整Host/Controller/EM/动态峰值，不能与Flash代码/只读数据混算。未增加媒体池。

软件完整性包retired-report-software-evidence-20261113-r1保存模型、构建、原始
输出、工具、源码、静态分析及命令；索引完整性不等于硬件通过。先本地提交，再
分别验证G301/T305和G305/T301。原2s、缓存、r1/2ms、credit与无线均不改变。

## 55b46cad 首轮实板：local_idle门禁不足，保留FAIL

只执行G301/T305一轮，完整45s窗口；两个签名SHA及flash/reset exit均与软件包
一致。目录control-retired-report-pcm320-g301-20261113-r1。原control及完整map
观察FAIL。发现更强反证后暂停角色交换，不把重复执行当前已知不充分门禁当修复。
没有中断在运行进程，未重置、篡改这轮结果。

T305实际顺序为SERVICE_MEDIA_REPLY RELEASE提交→公开EVENT op5成功→
RETIRED_DETAIL_SCOPE→END。门禁所读local_idle确实为OK；捕获9339596us，批量
输出9373832→11491520us，本机TCXO墙钟2117688us，含IRQ/抢占/串口等待，
不是纯CPU或已校准物理时间。同时G301实际EVENT op5 TIMEOUT，未收到正式
SERVICE_REMOTE_REPLY opcode5。不能把T本地公开成功解释为G已收到响应，不能
跨端直接相减上述时刻。G仍沿用原期限失败，无修改验收门槛。

独立复核源码：ws63_native_ssap.send_packet()把分配的PDU交给
cs_protocol_send_pdu_cbk_get(1)返回的send，返回0只累加send_accepted；该处没有
Controller数据包退休/空口ACK/对端应用完成身份。local_idle检查SSAP/core/TL
及native_pending状态，native_idle只检查link+4/+8和+31 bit0，不提供逐包的
Controller发送完成证明。当前尚未静态穷尽这些TL字段的下层时序；实测已经足以
证明这个门禁不能授权在仍连接时执行阻塞批量输出。不是由模型通过推导硬件。

| 板端 | 公开提交 | 正式有效回调 | 数字消费 | 补零 | END fault |
|---|---:|---:|---:|---:|---:|
| G301 | 300 | 298 | 292 | 2 | -8（RELEASE） |
| T305 | 305 | 300 | 297 | 0 | 0 |

内容错误/重复0，正式回调共598帧/191360B，589次有效消费。G失败路径没有输出
正常重报告，因此native RX错误/逐SDU TX对账、CRC样本、实际源跨度和公开取消
明细缺失，不能补造0或归因两次补零。其SERVICE_CHANNEL_RETIRED与REARM_POOLS
确认最终本组件native/TXPD/buffer/队列/公开池为0、credit2，但不代替逐SDU计数。
T305 native提交/装载/退休/Host取回305，credit2、inflight/queue/DONE0；RX native
queued/delivered/released300、错误0，公开300=consume297+cancel_after3。T源实际
首末6147742→9187754us，跨度3040012us，305帧；45s不是源时长。仍TX UNCONFIRMED，
消费时间质量unverified，未完成跨端时延/LA校准。G失败不能表述成PCM未传通。

T的冻结父图、首event及REPORT v1观察完整，但G缺正常重报告，整对map观察FAIL。
T的旧版本观察通过不代表v1成为安全策略；保存原格式和结果，不事后改判。G
没有正常输出这一新缺证据出口也须修正，不能以日志关闭后忽略旧失败。

证据包retired-report-pcm320-hardware-evidence-20261113-r1保存这一轮全部原始
UART、选中偏移/SHA、固件/烧录、命令、只读control重放、map/OPEN独立结果及
软件索引。没有第二轮或新普通SLE硬件结果。

下一步改为真正控制链路/Controller引用全部静止后的诊断导出：正常Host/SSAP
继续推进，公开完成时只冻结有界值，不在连接活跃期间打印重报告。复用已有
媒体/SSAP/父连接实际quiescent出口，严格分离“报告已捕获”和“已输出”，保留
本机完成时间、旧失败、容量/溢出和代次，不能用固定新增延时或私有ACK代替正常
协议。必要时继续追踪native数据发送完成边界；不先扩大2s期限、池或credit。
v1目前是不充分的失败候选，不宣称修复RELEASE或整体goal。

## 接续51e4d6ef：v2捕获／输出分离，验证中

v1源码和实板FAIL保留。新的默认非cold PCM不再以local_idle授权重输出：
公开RELEASE按原期限实际完成后，report只冻结endpoint/stats/deadline的值和实际
capture时间，标记report_captured；report_emitted仍为0。正常Host可继续已有
stage9→disconnect→stage10，不等待UART。没有增加固定等待；原测试夹具的1500ms
not_before保持原值，不将它当成响应完成证据。

在现有stage10出口，先通过媒体和deadline静止，再由会话检查owner inactive、
channel unbound、无deferred/follow/peer pending、SSAP实际quiescent，以及新增
只读ws63_native_llcp_parent_retired：同owner/generation、native销毁已发生、无
pending/未消费ACK/入站工作/OPEN map hold，event及LM都已不存在，HCI RX无引用。
此时保留扩展binding的历史值，输出完以后原流程才close，避免丢失map证据。
不把parent_alive=false或local idle单独当成退休；该门禁不证明特定响应被对端
收到，两端正式RELEASE成功和原所有检查仍独立要求。

单流复用原两个metadata快照槽；非cold multi-cycle配置使用一个槽，保存最终报告，
不扩容PCM/RX/credit或工作map timeline。槽满只记录dropped，不改变协议结果或
回收资源；缺报告不能判通过。失败仍有即时故障/池概要，重报告使用独立
AUDIOPCM_RETIRED命名；正常成功值使用AUDIOPCM，REPORT_CAPTURE与REPORT_EMIT
明确关联session/parent/captured_us。输出值来自实际公开完成时刻，不将断开后的
打印时间当源运行时长、交付或播放时刻。当前活core的播放样本仅在同一最终
DONE、不rearm的静止出口读取；旧故障值不借用新会话core。冷控制出口不改。

pcm_retired_report_version=2声明新的日志语义。工具保持legacy0/v1结果不变；v2
另要求实际CONNECTION state2、对应PCM_CONFIG_CLOSE早于bulk，scope包含
parent_retired=1，capture/emit身份及顺序完整、overflow0。原configured plan图
检查、首event live图检查和正式PCM验收不删除、不降级。此阶段未证明完整
Controller发送完成ABI、最坏Host响应或E2E；不宣称修复无线错误/迟到/UNCONFIRMED。

初版host-post-parent-report-r1 ASan+UBSan 404/410：6个失败均为测试仍期待公开
完成即同步打印；保留原结果。r2把模型明确拆成“完成仅capture”和模拟真实
退休后的flush，增加原完成时间/原2s期限冻结、BUSY无输出和代次/容量断言。
Python初版缺失disconnect/close反例发现bool/list TypeError，已修正并保留初始
输出。最终软件、构建和实板结果在验证后另记，不以这些中间结果计硬件通过。

### v2软件结果（非硬件验收）

- host-post-parent-report-20261113-r2：410/410，ASan+UBSan。
  pool-20261113-r1：411/411。标准r2与最终仅两份公开内部头注释不同，已独立
  比较去注释后字节相同；pool及两SDK全部314项C/H/CMake与最终逐字节相同。
- post-parent-report-tools-r3：111项通过；legacy-replay-r1的27份对象完全一致，
  包括v1真实FAIL。此前r2工具命令包含一个不存在模块，保留ImportError输出；
  最终命令使用实际存在模块，不计那次失败为通过。
- build-post-parent-report-node1/2-20261113-r1 SDK exit0。签名SHA分别：
  35d491b2597d37924609d208949bc05856de92dbf5f8088d4f068011e63e50a2、
  1eb36ba050eefa19efd164a060bf686e5dbf2d4f4a873a6043b73a28f3f735cf。
  全部baseline argv不变，仍320B/10ms、60ms缓存、名义源3s。
- stack-post-parent-report-node1/2-20261113-r1：选定OPEN2816B不变，报告入口64B、
  endpoint flush144B、service flush64B、parent_retired32B。组件SRAM输入段
  105149B不变，单流复用既有metadata槽；不是整机RAM/动态峰值或完整栈上界。
  multi-cycle新增一个值快照槽由主机模型覆盖，未构建其新SDK/新硬件预算；
  不将本次单流的SRAM值套用到multi、安全或其他配置。

软件包post-parent-report-software-evidence-20261113-r1归档命令、原输出、两版
模型、pool、SDK、栈分析、工具、文档及复核。索引只证明列出文件的完整性；
本地源码提交后才安排两角色实板。没有新安全/SLE/恢复/AUTO/长测通过结果。

## cf3f071f两角色实板：首轮RELEASE通过，交换角色受初始图门禁阻塞

使用同两份签名，仅交换G/T身份：control-post-parent-report-pcm320-g301及g305-
20261113-r1，完整45s窗口，flash/reset及固件SHA均匹配。没有中断进程或变更
媒体/无线/时限。原control-result均FAIL，独立map观察分别PASS/FAIL，原文件保留。

G301/T305正式两端RELEASE成功，无endpoint fault；报告仅capture后进入正常
断开，真实parent退休后才输出，两端scope结果0/dropped0，首8事件、plan/live及
完整父图证据全部通过。旧local_idle候选的G RELEASE TIMEOUT在这轮未复现；
只证明本轮正常路径，不是全部异常出口或长期可靠性结论。

| 板端 | 提交 | 正式有效回调 | 数字消费 | STOP后取消 | 补零 | native原始错误 |
|---|---:|---:|---:|---:|---:|---:|
| G301 | 300 | 299 | 294 | 5 | 0 | 1（0x8081） |
| T305 | 304 | 299 | 297 | 2 | 0 | 1（0x8081） |

内容错误/重复0，正式回调598帧/191360B、591有效消费；四个有界CRC样本/端独立
校验通过。不能从样本宣称独立重算了全部载荷。原始0x8081不命名为CRC/MIC/
flush，不把两个方向计数差直接归为空口丢失。G native RX queued303中4帧stopped，
T queued299；公共598=consume591+STOP cancel_after7，不是7次播放失败。
本轮零补零不代表>=99.9%长期期限交付通过。

TX300/304均programmed→returned→Host collected对账，free/credit2，queued/
inflight/DONE和RX used0；结果仍UNCONFIRMED，没有凭对端回调改TX成功。源
实际首末跨度2989792/3039925本机名义us，非45s持续PCM；不跨端相减、未完成
LA/E2E误差校准。打印重报告本机墙钟分别2139527/2148991us，不计为RELEASE延迟。

原总结果的失败项均保留：pcm_tx_success，以及旧pcm_ordering/deferred_trace/
rx_ownership的输出顺序、source_policy的计划与实际生成时刻判据。
v2现在故意在实际close/控制退休后输出，仍保存实际capture时间；这解释诊断布局
不一致，不是删除协议检查或宣布原结果通过。后续应按显式版本独立核对新的
输出顺序，保留旧判据值，不能改UART/移动行造顺序。当前完整PCM总验收仍FAIL。

G305/T301在PCM之前失败：两端EVENT type3/op2/TIMEOUT，提交/RX均0，没有IOB
installation或首事件。首次OPEN probe中两端revision0、count0、pending0，图为
native初始图；G94次map-ready等待、T94次等待OPEN。末次周期probe仍BUSY；
退休记录已有revision1/effective30560，G approved1/settled0、T late1/settled1。
不能据此确定revision首次queued/settled相对公开超时的精确时刻；没有逐阶段
原始时间证据时保持UNKNOWN，不能说“必定在超时后才出现”。没有授予revision0、
固定all-map、额外延时或强制启动，资源最终0/credit2。

该失败复现已知“没有真实首次map transition时OPEN无法在正常上层事务期限内
完成”的边界，不是首事件安装了不同图的证据，也不能以20轮旧空ISO通过掩盖。
下一优先项仍是初始父map可信时序来源/正常procedure与上层事务时序闭环，保留
当前fail-closed屏障及原deadline，不通过重复挑成功轮放行。先核查native初始图
及正常MAP producer入口，以本机ABI为准；所有安全/资源/首窗口检查继续。

post-parent-report-pcm320-hardware-analysis-r1.json及两个admission-independent-r1
保存正式计数、源跨度、原因和原始SHA；硬件包post-parent-report-pcm320-hardware-
evidence-20261113-r2保存固件引用、UART/偏移、烧录、原control、只读重放和独立
map/OPEN证据。无新普通SLE/安全/恢复/AUTO/长测通过，完整goal继续ACTIVE。

硬件证据正式索引为r2，重新核验119/119。r1冻结器误把尚在写入的自身stdout
纳入索引，打印FROZEN后该项SHA变化；保留r1及freeze-attempt-r1的独立失败，
r2排除活动stdout后重建并再次校验。未修改任何UART、固件、control或硬件结果。

### 补充复核：不能把SOURCE_POLICY失败一并归为日志布局

在2fa777b2空ISO矩阵等待期间，只读复核cf3f071f G301/T305的各子检查，保存
post-parent-output-layout-review-r1.json。deferred_trace仅emission_order失败，
其capture_bounds/bounded_records均通过；Host栈样本在真实RELEASE后、bulk前由
原最终栈出口输出，因此旧“stack必须在END之后”的条件失败。rx_ownership仅
ordering失败，其native/service/periodic/public分账和quiescent均通过。

SOURCE_POLICY不同：selected_phase/完整性均通过，first_source失败是旧工具要求
actual generated_us==planned origin_us。原始G第一帧生成完成比计划晚824us，T晚
701us；提交前又分别8/10us。实际生成时刻不能改为计划时刻，不能因此平移时间轴
或称已证明准时/E2E。此前把这项也概括为pre-close日志布局不准确，现明确纠正；
旧FAIL和原JSON/UART均不改。

后续工具适配必须由构建显式时间/报告版本选择，分别保留原条件、实际生成偏差
和新契约；先核查捕获与播放期限，不简单清除错误使验收通过。当前没有改工具
或固件行为，也不影响正在运行的空ISO矩阵及其原判据。
