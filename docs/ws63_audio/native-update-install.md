# 空 ISO 正常参数更新的安装接入

2026-11-14，基于 b2a0a0d7。单对单、无压缩 PCM 终端 goal 保持 ACTIVE。
最新范围矩阵已在16b2c50d提交并持续维护于execution-plan.txt，不重复重建goal；
原FAIL、STOP尾帧过期、UNKNOWN及TX UNCONFIRMED保留。开始无活动构建/采集，
继续原未提交实现，不覆盖原.gitignore、.agents/、openspec/及20个iso_probe文件。

## 实际接入范围

新增默认关闭 `--iob-update-empty`，仅正式服务的空ISO，禁止PCM、发现、恢复及
map分类实验混用。沿用同一SSAP服务、52B参数标签、0x25/0x26及native LLCP回调，
不增加私有报文、调试器参数注入或恒成功guard。

第一笔由G发0x26，offset81；第二笔由T发0x25、G回复0x26，offset79。
原组周期80×125us、SDU320B/10ms、PHY/双向几何不变：实际native相位先移125us
再返回。这不是改变SDU周期、扩容、运行AUTO或完整业务参数更新。10→20ms而BN
仍1不能承载原10ms业务，改变几何还需正常调度时长更新，不能借period-only原语
冒充。PCM状态下仍明确拒绝，旧320B回归入口保留。

## 实现与资源契约

| 边界 | 实现 | 证据及限制 |
|---|---|---|
| 父连接最终复核 | ws63_native_llcp_update_guard | Controller身份/PHY/timeout/占用/安全、conn/map FSM、fresh reference及完整map区间；ISR不查询Host。不是父资源租约或物理时钟误差界 |
| 空媒体策略 | ws63_service_update内部guard | 通道关联、TX暂停且2个credit真实空闲、RX装配为空，无公共媒体/方法队列/父更新。空ISO已有TX池和RX装配器，不能误判为未分配；不是应用回调 |
| 实际安装 | ws63_native_iob_update_install | 同一core owner、TX独占drain、RX UPDATE drain和真实scheduler lease；用actual primary view扩展event/fine推导目标，保留T当前收敛相位，不套初始500us捕获提前量 |
| 发布及target START | period_arm和原native programmer | 两处IRQ有界guard、完整实际预留重新做父占用/map验证；目标tuple、旧EEQ前缀、packet/cipher连续性及原程序后读回。pending清零不是完成 |
| 目标map读回 | period_status固定元数据 | 保存目标事件真实revision/effective/SED、native前后/LM一致性，不拿后来CURRENT_MAP充当目标证据；本轮所选SDK增加32B控制SRAM，不是PCM队列 |
| 数据身份 | update_identity_read | 必须所有旧EEQ及目标事件结束；双读SED39bit RX base及已有TX counter，不伪造逐SDU成功或重置nonce |
| 成功交接 | retired→selector_commit→take | 等真实旧引用静止，推进RX epoch、恢复RX而TX保持暂停；完整wire/plan/parent先提交，再交接revision/origin；不重绑旧事件/ACK |
| 失败取消 | native close/END/destroy和drain | 发布后不能重试或强清资源，租约等实际END/销毁/静止；控制歧义要求父清理，安全退休不代表空口成功 |
| 后续RX观察 | 原生RX phase计数 | 成功core及目标END后先记valid基数，再等新valid增加；仅空ISO合法描述符观察，不是PCM应用交付、加密验证或校准RF时刻 |

控制事务可能早于上一Host回执被take。仅一个固定容量RX暂存槽，在原回调检查实际
delivery provenance（无scope/procedure/serial、无owned ACK），复制wire、代次、
收到时刻及原绝对期限。任务后续不再查询失效的回调身份，重复不延期，冲突明确
overflow/fault。ACK/reject由原producer token立即匹配，不暂存/合成。下一标签REQ
早到也延后至安全交接，不能丢弃已收到的REQ或用固定睡眠规避竞态。

仅2份固定退休记录：52B标签、旧/新56B canonical、9B IND、目标/时间/map、原生
身份、代次、结果、资源持有和后续RX观察。满则显式overflow；输出在资源退休后的
原任务入口，ISR/活动流不打印。实验TX STOP-kind只是保持已有paused池的资源
租约，不发送标准STOP；关联通道仍由正式RELEASE撤销。

## 验证分账

主机默认519/519、真正1440B池520/520通过ASan+UBSan。实际installer/core/selector
覆盖两角色、两次相位、T主动REQ、16bit/30bit回绕、目标未执行不算完成、真实静止
前持有、发布前后取消及guard重入篡改。frontend联合模型控制/PHY/RX边界明确模拟，
验证owner接线/有界记录/延后RX/原deadline，不宣称本机RSP/ACK或无线更新通过。
LeakSanitizer因ptrace限制关闭，ASan/UBSan保持开启；一次直接ctest遗漏该环境的
LSan限制输出保留，不将其解释为无泄漏证明。

工具895项通过，其中6项新link/隔离配置边界。update_install_evidence.linked检查真实call/
jump指令，只追本模块、相关函数必须唯一；数据/别处decoy不能补边。r2 SDK驱动
因无关重复strtox被拒的原记录保留，修正仅限定函数范围，相关歧义负例仍失败。
指令接线不等于运行或间接回调全路径证明。最终十份SDK同355输入构建及manifest通过，
不追认旧e5兼容为新安装器通过。默认元数据/初始化路径改变后必须比较新镜像和
做适用兼容回归；新空ISO两角色先看实际协商、目标读回、后续RX及最终资源。

证据在artifacts/ws63-audio/host-update-empty-20261114-r2、
host-update-empty-pool1440-20261114-r2、update-empty-builds-20261114-r2及
各build-update-empty-*；原始输出/固件与最终软件封存索引分开，不覆盖旧失败。

## 复现及未完成

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_BIG --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio
python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node 1 --service-db --service-properties --service-config --service-channel --iob-update-empty
```

node2独立同源构建。上述仅模型/构建，不烧录/复位。实板沿用授权和严格退休门禁。
未调r1、2ms、缓存、credit或PCM字节。流中PCM组合fence、native/重组/public/
source/sink绝对轴、全参数安装、业务AUTO、高目标负载、校准端到端、安全/恢复、
普通SLE完整矩阵、第三方和M5长测/循环仍未完成；范围延期项不恢复，全部原门槛
继续有效。此小步不能替代WS63 PCM终端交付。

最终软件封存：artifacts/ws63-audio/update-empty-software-20261114-r1，
review.json列出十份raw/sign/app SHA、355输入及命令来源；index.json的8490文件
已由verify_evidence独立核验。源码提交号在提交后的release-binding.json绑定，
不把构建时带dirty的基准HEAD冒充完整源码版本。最终模型均为上述r2，大池确为1440。
r1完整模型/SDK先行快照保留；r2仅补“完成后第三笔RX不能接受后无人轮询”的边界。

选定默认PCM组件SRAM输入112202/RW112174B，非SRAM代码/只读202755B；相对b2
静态SRAM增32B。空ISO更新候选分别98590/98562/157900B，不能与不同功能的默认
PCM作内存差额。仅音频源对应已分配输入段，不含对齐、厂商Host/Controller、堆、
共享Host8KiB/其他栈或Controller EM。空ISO/所选PCM OPEN路径2848/2832B，非峰值。
真实链接入口帧：guard112、parent guard144、identity112、arm48、readback176、
retired16、service poll80/event96、channel bind96B；间接guard/ROM/IRQ/context未知
边界仍显式保留，不机械相加。8KiB/<=7KiB阶段工程门槛不变，尚无这些分支实板水位。

2026-11-14 3acd9703默认入口六轮硬件兼容（空ISO更新开关OFF）：
G301/T305及G305/T301的空ISO、基本SSAP原控制PASS；所选320B10ms双START两角色
正式797/消费797、内容/重复/ISR/补零0，35/35已交付尾帧排空，同native通道复用及
最终资源0/credit2，818 TX安全collected但全UNCONFIRMED。原两轮PCM控制总FAIL
和17项/板失败保留。818→正式差21仅计数分为13入队前UNKNOWN+8服务STOP，2个
原生错误另账，不逐帧结案或命名空口丢失。8段实际源first→last0.989722～1.050232s，
45s只是观察；本地尾帧due偏差最大9345us，不是校准E2E/最坏界。Host阶段最高
3400/8192B，无本轮overflow，不覆盖新安装/ISR/故障全路径。
源提交3acd97032272b07c1b098b7a3c6468556e4b8ce1；281文件索引/独立重放、固件完整
SHA、实际复现命令和所有失败在artifacts/ws63-audio/update-empty-compat-hardware-
20261114-r1/{summary,index,verification}.json；每板signed_sha256绑定flash/manifest。
当前两板普通SSAP已终态。该兼容不等于实际0x25/26已安装，更不等于PCM/AUTO、
安全/恢复/第三方/M5或高目标通过。下一新开关空ISO正向更新，先G301再按严格资源
门禁交换；失败保留、先复核真实退休，不自动绕过。范围合同及goal ACTIVE继续。

独立观察器empty_update_evidence.py只读解码三笔真实标签、两笔9B IND/旧新56B、
扩展组origin与目标读回、两端实际event/map及退休后新RX；保持原control verdict。
七项合成反例及全部902工具通过，默认OFF旧兼容被正确拒绝为正向更新证据。
新观察器不是硬件通过，也不把NULL描述符观察当正式PCM。最终源码/工具提交及
硬件索引在本地Git和release-binding分别绑定，原895工具软件索引不被改写。

## 2026-11-14 首次启用失败与监督编译接线修复

3acd9703/工具0b650018首次G301/T305启用入口失败，原capture为
control-update-empty-positive-g301-20261114-r1，原control/map/update观察仍FAIL。
两端尚未SERVICE_CHANNEL_READY，未绑定更新owner、未发0x25/26，不能归因native
安装失败或空口问题。T在OPEN stage9原2s期限超时，父清理使G随后STATE故障。

直接源码/ELF证据：parameter_validate必须sync.active；config安装清零sync_watch，
但START/CANCEL推进及有效RX观察只在PCM_SESSION编译。该空ISO ELF没有event/
observe写入函数，故active门槛一直不成立，标签没有发出。旧3acd实际config源与
新非PCM正例夹具独立编译，在sync_closed断言确定失败，原失败保存在
empty-watch-regression-20261114-r1；是本机配置接线反例，不是RF仿真证明。

修复仅扩展既有真实监督分支到默认OFF的IOB_UPDATE_EMPTY：原START/CANCEL事件
推进同一watch，只有通过原生状态、父连接/停止及时间窗检查的RX才观察；仍由
同一sync_track执行原有T跟踪，UPDATE scheduler lease仍阻止跟踪竞争。没有手动
置active、删标签门槛、启用PCM数据队列、放宽32事件/1s失步策略或延长2s请求。
新增非PCM native配置模型覆盖真实监督激活、失步/恢复、旧RX、CANCEL超时、停止
后冻结及代次，原PCM与普通空ISO行为保留。指令审计要求实际START→watch event、
描述符→sync_track，不能只检查getter存在。该修复不保证下一层安装已正确。

最终520/521 ASan+UBSan模型、902工具和十SDK同355输入；7621文件软件索引见
empty-watch-software-20261114-r1，完整固件SHA及命令在review/receipt，源码提交
号在提交后release-binding。空ISO组件SRAM98590/RW98562B不变，非SRAM代码/只读
159222B、OPEN所选静态路径2848B；不是完整堆/栈/EM或IRQ水位保证。两份新启用
候选尚未实板；八默认raw/sign/app及完整ALLOC/BSS/PT_LOAD严格比较均true，复用
3acd六轮默认兼容，不重跑，也不借其3400B水位证明新监督/安装分支。

旧失败后两端实际FAULT_RETIRED记录native_retired1、native/TX/RX/关联/队列/
TXPD/buffer/parent_alive全部0，无异常/越界，采集已终态，更新资源从未取得。
独立只读证据在empty-watch-open-failure-20261114-r1。原receipt.boundary_safe和
validation_gate继续false；另列“已授权故障重烧边界”，不改写为普通STOP/RELEASE/
SDK退休通过。下一只按此边界重烧修复候选再测，不能把复位当作本轮资源正常完成。
PCM组合fence/绝对轴、真实全参数/AUTO、安全/恢复/第三方/高目标/M5仍未完成。

## 2026-11-14 真实IND失败、完整预留前缀与故障输出补齐

11ab1448修复监督后，G301/T305这轮两端实际READY，初始tag0、运行tag1均完成正常
52B交换；G收到0x26原生ACK，T收到9B IND(tag1,instant50900,offset81)。仍未完成
安装验收：G在event32/local50981的PERIOD最终检查BUSY(-4)，未取得verified；T
返回STALE(-7)。原control/map/update均FAIL，第二笔T发0x25及交换角色未执行。
不将ACK、future发布或一次NULL RX当作Controller安装、应用PCM或AUTO完成。

真实失败索引：empty-watch-phase-failure-20261114-r1（原capture为
control-empty-watch-positive-g301-20261114-r1）。采集结束后按授权仅短暂halt/read/
resume两板，不复位/烧录/写内存，读取固定4128B更新owner。原始内存、匹配ELF SHA、
地址/命令/日志及类型解码在empty-watch-fault-memory-20261114-r1。为GDB打包的
ELF core只是只读内存容器，没有CPU寄存器，不是崩溃转储或新的无线测量。

已直接确认：两端core.active/finished0、结果已take、rx/tx/scheduler held0、控制
owned0、retired1且applied0；现场FAULT_RETIRED的native/父连接/TXPD/buffer/关联/
队列均0。故障重烧边界成立，但原receipt.boundary_safe/validation_gate仍false，
不把它改写为普通STOP/RELEASE或M0～M5成功。G的记录保留在内存used1，但FAULTED
输出入口没有调用更新/标签报告，故UART缺失不等于后台从未清理。

T保存的quiet identity.next_group=33，scheduler view.event=36，已晚于协议首新组32；
它没有发布本地future。为何等待到此时仍需逐阶段见证，不能直接归因纯CPU或无线。
G同时出现未来父map revision3/effective51440 queued/ACKed但未settled；该切换点
在目标后，不能仅凭接近认定BUSY必定来自map FSM。还需区分内部guard、原生列表
读和Host/END/跟踪等待；不删map_pending或增加固定延时让该轮通过。

另有可独立复现的静态区间不一致：install_target原先从request.START选map，而
原生START hook明确从START-1粗tick、span=reservation+250us选map。预检遗漏了
前125us。现统一使用同一完整区间，保留原请求/无线tuple不变；使用真实audio_map_
select的G/T跨边界模型必须BUSY且不发布，正常tuple/回绕模型保持。该修正不解释
本轮G BUSY或T目标过期，也不宣称标准物理时钟误差为125us。

同时在取消释放租约前有界复制原生period状态；在真正静止的FAULTED输出口补发
原有固定更新/标签记录，仍不把FAULTED改CLOSED，既有原始FAIL和缺证据结果不改。
新增指令审计要求该故障输出路由，所有打印在任务退休阶段，ISR不打印。

当前前缀/输出候选：520/521 ASan+UBSan模型、902工具、十SDK同355输入通过，7628
文件索引在update-prefix-software-20261114-r1；完整固件SHA/命令见review/receipt，
提交后release-binding绑定源码。八默认部署文件和完整ELF严格与3acd相同，不重复
烧录六轮默认兼容；新候选未烧录。空ISO静态音频SRAM98590/RW98562B，代码只读
非SRAM159296B、OPEN2848B非峰值；不借旧3400B水位覆盖新分支。

更正一项证据脚本问题：早期empty-watch-open-failure-r1误把nm symbols.txt按
readelf FUNC格式筛选。保留原r1；r2改查实际t/T/w/W及clone，独立确认旧空ISO确无
watch写入函数，并有旧源反例和新实板READY佐证。该更正不改写任何旧硬件FAIL。

下一安全边界优先：有界保存控制ACK→drain/quiet identity→scheduler reserve→目标
START各等待及PERIOD子检查，确认实际原生列表可见性、END/Host唤醒相位和map
procedure。未取证前不改lead20、r1、2ms、缓存、credit或时隙；不随机重复挑成功。
还要分清首次OPEN plan与更新后current plan：成功更新会改c->wire/plan，原MAP
报告读取这两者，必须保留历史身份再验首事件，不能以新快照覆盖或放宽原检查。
随后按正常协议修复并先本映射、再交换角色。当前goal ACTIVE，0x25/26真实安装、
PCM轴/流中全参数/AUTO、安全/恢复/高目标/普通SLE完整矩阵/第三方/长测仍未完成。

## 2026-11-14 等待与最终检查的有界判别（软件候选）

在a07be3f2安全边界接续，无活动构建/采集或自有未提交；原.gitignore/.agents/
openspec及tools/iso_probe未跟踪文件保留。没有复位、烧录或新硬件结论；旧11ab
G BUSY/T STALE、FAULT_RETIRED及此前全部FAIL继续有效。

新增诊断不修改原控制/准入谓词或顺序：
- 同一update owner记录十个固定Host边界：0 TX quiet、1 RX quiet、2原生完整身份、
  3 scheduler reserve、4 refresh、5目标/map选择、6原生future发布、7 period状态读取、
  8更新后身份、9控制quiet。每项first_us为首次进入、last_us为末次返回，calls/
  busy为饱和计数、result为末次API返回。未执行项全部0；READBACK的API OK仅说明
  读到了状态，必须另看configured/verified/fault。它不是安装完成通知。
- progress_sequence仅在新core请求代次清零，取消/重试不清除旧等待；armed_us是
  arm取得TX租约前的本地观测，不等于原生ACK时刻。控制quiet含正常ACK退休和取消
  清理，不能由该值推断逐包空口结果。first→last包括多次调用之间调度/IRQ等待，
  不是纯CPU或最坏界；尚无实际END→Host唤醒完整时序，继续UNKNOWN。
- 原生period状态checkpoint只在默认OFF的EMPTY和显式原生模型写入：1身份、2旧
  EEQ、3时钟/计数、4内部guard、5guard后复核、6安全、7再次EEQ/时钟、8实际主
  调度列表读取、9布局、10写入、11字段回读、12原生返回、13原生字段、14实际map、
  15verified。0为未观察，不能推断已进入START。仅固定标量赋值，不打印/分配/等待。
- guard0/guard1分别保存发布/实际START最后一次检查：1事务身份、2资源、3资源后
  身份、4父身份/时钟/map、5父占用预算、6通过，另保留原结果。尚未将父map FSM
  内部各分支拆开，checkpoint4失败仍须后续核查，不能直接叫作AFH故障。
- 两笔完成/失败记录复制这些值，保持现有quiet退休输出口；IOB_UPDATE_PROGRESS/
  WAIT输出始终Host任务上下文，活动流无打印/额外PCM队列。计数饱和显式标记，
  独立工具拒绝完整观测；没有逐事件无限日志或覆盖首失败。未到完成出口仍缺证。

源码复核纠正先前候选假设：ws63_native_scheduler.c的read_locked/read当前返回
ARGUMENT/UNSUPPORTED/STATE/STALE/DATA/OK，没有BUSY出口。模型隐藏真实列表节点
得到STATE；不能继续把旧G BUSY直接解释为列表不可见。period_install旧EEQ的BUSY
亦映射STATE，内部guard是应优先定位的BUSY来源，但旧UART没有checkpoint，仍不
给旧轮具体根因盖章。guard-busy和list-hidden反例保持不同原返回/检查点，均不写
配置、不进入原生程序；列表可见性与实际环境状态仍须硬件证明。

早期焦点构建因新waits未接到一模型入口被-Werror拒绝；第二轮新list-hidden断言
误期待BUSY，被真实scheduler实现驳回，已修正测试期待为STATE，没有修改生产
返回值。原失败日志留update-wait-focus-20261114-r1。取消/静止后各租约仍归零。
正式全模型、十SDK、工具与内存审计结果在下文最终证据补记，不能预写硬件通过。

保留单独已知报告缺口：成功更新会修改c->wire/plan；首次PLAN_MAP必须独立冻结
原OPEN身份并与current plan分报。该项尚未修复；本诊断候选即使未来安装成功，
仍须先通过原首图严格检查，不能混用新plan与原FIRST_EVENT_MAP。此后继续正常
安装/实际更新、流中PCM时间轴/fence及AUTO，不缩小完整M0～M5或高目标。

最终软件证据：默认522/522、真实1440B配置523/523（ASan+UBSan，LSan因运行环境
限制关闭）、903工具、十SDK与355同源输入通过。结果及全部命令/固件SHA/源码绑定
见artifacts/ws63-audio/update-wait-software-20261114-r2/{review,index,verification,
release-binding}.json；正式复现工具仍为test_host.py、build_audio.py、stack_audit.py、
empty_update_evidence.py，完整参数在receipt/result。两个模型命令分别是：
`python3 tools/ws63_audio/test_host.py NAME --sanitize --temporary-build`
与额外`--pool-1440`；构建/分析命令不操作设备。所有固件均未在新分支实板执行。

执行更正：早期名为host-update-wait-pool1440-20261114-r1的命令遗漏--pool-1440，
元数据明确为640B/522项；先前口头523项结论撤回。首次软件封存断言拒绝该记录，
保留软件r1/failure.json及原模型。真实1440B以-r2明确加开关重跑，容量和JUnit
523均独立核查；不把目录名称当配置证据，不覆盖原记录。

新空ISO组件输入SRAM99598B/RW99570B、非SRAM代码/只读160320B，较a07 SRAM
+1008B。DWARF直接核对新旧period_status均88B，checkpoint位于86，未增加该对象
大小；新增progress每份336B，当前owner及两份记录有界持有。所选OPEN静态路径
2848B不变，均不是全栈峰值/IRQ开销、全机RAM、动态峰值、Controller EM或WCET。
新诊断时钟读取和标量保存的实际开销/水位尚未实板测量。

八默认部署raw/sign/app包及全部ALLOC段/BSS地址大小、执行布局相同，保留3acd
六轮实际部署结果，避免重复同一镜像。严格完整ELF比较为false（PT_LOAD载荷不同），
不改工具判据、不写成完整ELF等价true；仅声明上面明确成立的部署/运行段一致，
不借旧默认水位或PCM结果证明本隔离新分支。未烧录、未更新硬件FAIL，无0x25/26
成功安装/PCM/AUTO新验收。首次OPEN/current plan历史身份修复后才安排下一实板。

## 2026-11-14 首次OPEN与运行plan独立留存

接续a1355a9d：原安装成功出口会更新c->wire/plan，旧退休报告随后把新plan输出为
PLAN_MAP，却配上首次OPEN的FIRST_EVENT_MAP/first_map证明。该静态缺口会混淆
历史身份，不能靠重命名READY、移动时间目标或放宽初图检查消除。

现在仅隔离EMPTY配置在实际start_into返回成功/retained时，把当时已完成的协商
wire、plan SED图、reservation及map installation复制到该native channel自己的
initial_plan。没有完整plan第二副本/共享无保护static，初始快照为196B（ELF
DWARF）；随commit_open新epoch清零，构造前BUSY/STALE/CLOCK重试不采快照。
取得真实底层引用后失败仍保存当时构造身份；它不是成功安装/RF/PCM证明。

运行期更新仍依原readback/退休流程修改current wire/plan，并保留原first_map；
新的初始快照不会被更新、STOP或取消重写。退休/故障报告PLAN_MAP从初始快照读，
CURRENT_PLAN_MAP另报当前计划；实际live map仍为既有FIRST_EVENT_MAP/CURRENT_MAP
读回。快照缺失或installation不符直接STALE，不回退到当前plan。版本1 PLAN_MAP
原“首次OPEN计划”含义及原wire/首事件/span/readback门槛不变，不把计划当实装。

主机新增两模型：实际native channel经历ready→计划变更→关闭→新epoch、构造前
BUSY以及retained失败；实际report在当前wire/map变化后输出原初图及独立当前图，
缺快照/错安装不输出首事件。既有模型继续覆盖取消/迟到/资源退休。Python增加
反例保证CURRENT_PLAN_MAP不能补齐缺失PLAN_MAP或首事件，原FAIL不自动通过。

初版新report target漏声明IOB_PARAMETERS，被编译保护拒绝，未执行的测试如实
保留；补齐模型的真实labels/LLCP配置。初版通用指针重构还改变了默认部署包，
虽两模型通过也不算兼容通过：initial-plan-equivalence-20261114-r1的false全部
保留；随后把新增报告逻辑放回编译开关内，默认实现/部署包恢复。修正后模型与
四SDK分别以-r2保存，不用第一版结果冒充最终来源。

完整软件证据及源码commit/固件SHA/全部命令见
artifacts/ws63-audio/initial-plan-software-20261114-r2/{review,index,verification,
release-binding}.json。当前无新硬件完成结论。下一只在故障退休已确认、没有其他
活动实验时用同源候选做一次正常空ISO更新判别；保留G BUSY/T STALE，先核查新
检查点/等待及安全退休，再决定修复。不能把该隔离phase实验当流中全参数、PCM
或AUTO，全部M0～M5/高带宽低时延/安全/恢复/长测原边界继续。

该历史身份候选最终524/524默认与525/525真实1440B ASan+UBSan模型、904工具和四
SDK（默认空ISO/启用更新各两板）通过，355同源输入。两默认空ISO的部署包/ALLOC
执行布局已恢复与a135一致，严格完整ELF仍false；没有为其他默认入口补写本阶段
构建结果或重复原硬件验证。新启用分支尚未实板，源码提交在release-binding。
静态音频SRAM99798B/RW99770B，较a135增加200B；非SRAM代码/只读160735B，所选
OPEN路径2848B，仍非全栈峰值/整机RAM或ISR开销界。没有稳态堆申请或新的媒体池。

## 2026-11-14 a959实际两板判别：父连接/map guard失败

同源a9599299仅执行一次G301/T305空ISO更新；先核对主机活动进程，无其他硬件
实验，按上一11ab已证故障退休边界重烧，两端sign SHA与已校验manifest/flash
metadata一致。原capture为control-initial-plan-positive-g301-20261114-r1，完整
45s观察已终态；没有PCM source，不把45s计作持续PCM。没有执行G305角色交换、
第二笔T0x25或PCM。原control、map、update总FAIL及boundary_safe/validation_gate
false全部保留，不拿一次NULL RX、native ACK或future发布当安装成功。

这次直接证据：
- 两端READY，初始及运行tag1正常标签和IND/ACK；两边均取得真实调度租约并发布。
- 两边实际START均到event34，原阶段13 PERIOD失败。G的native_checkpoint=4，
  guard0=6/result0=0，guard1=4/result1=-4；T相同检查点而result1=-7。
  因而已经排除本轮“还未到目标/资源guard/主列表读取”作为直接失败位置，准确
  定位为ws63_native_llcp_update_guard调用返回。该函数内部父身份、FSM、时钟/
  map选择及first_map_check尚未分项，不能进一步断言具体哪条谓词或AFH硬件故障。
- 两边configured=verified=0，没有新Controller参数读回成功；TX/RX/身份/预留/
  refresh/目标/发布七个Host边界各调用一次且返回OK。G从首次TX quiet到发布返回
  1008us，T624us，是包含抢占/IRQ的本地墙钟区间，不是CPU纯耗时/WCET。
- control quiet统计包含取消清理，不能当ACK时延。READBACK API连续OK只是成功
  读取“未verified”状态，G17次/T16次，不把API OK当安装完成。
- T本轮已发布且到目标，因此未重现上一轮“等到next_group33/目标32”的直接
  症状，但未修改相关调度策略且只是一次观测，旧STALE/等待问题并未被证明修复。
- 退休保留的父timeline最新revision3/effective53680：G approved但未settled，T
  late/settled。协商首新粗时为53541；这些是相关线索，缺少guard内部在当刻的
  FSM/头revision/选择记录，不能仅由退休后时间线给具体根因定论。
- PLAN_MAP及CURRENT_PLAN_MAP与原READY相同，因更新失败尚未修改current plan；
  这不算“真实成功更新后历史plan保持正确”的硬件正例，仅主机模型覆盖了该场景。

两端真正FAULT_RETIRED明确native_retired1、native/TX/RX/关联/队列/TXPD/buffer/
TX queued/inflight/done及parent_alive全部0，没有异常/栈越界标记；更新记录的
三held均0。独立故障安全重烧边界成立，但不是正常STOP/RELEASE、SDK整机泄漏
长期对账或原pair gate通过。观察器每板event证据可读不等于原pair总判据通过。
不改写原receipt，不以复位制造本轮释放结果，也未再复位/烧录来挑成功样本。

独立62文件SHA索引、选定UART、工具命令、固件源commit及真实检查点见
artifacts/ws63-audio/initial-plan-hardware-20261114-r1/{review,index,verification}.json。
完整软件工具在对应source commit及initial-plan-software-20261114-r2/tools，
硬件目录tools只是相关脚本子集；复现分析用原Git工具：
`python3 tools/ws63_audio/empty_update_evidence.py artifacts/ws63-audio/control-initial-plan-positive-g301-20261114-r1`
其预期退出非0（原安装FAIL），但boards.progress.complete两端true；不是把诊断
完整改成安装通过。channel_map_evidence/event_fence_evidence结果另存，原始不改。

下一有证据的修复边界：补父guard内部原判定/FSM/所选map身份的固定见证，再给
正常更新事务加入有限父map/控制流程仲裁与失效取消，复用OPEN已有机制核查真实
约束。不得永久禁用分类、固定全图、放松revision/map_pending/原身份条件，或
增加固定等待/lead/cache/credit来绕过。新旧运行时间轴和真正流中PCM/AUTO仍须
继续完成；STOP尾调度、D1/D2/历史、安全/恢复/SLE/第三方/高目标/M5不删不降。

## 2026-11-14 父guard分项见证（接续011da159，尚未实板）

不修改父身份/容量/安全/map准入政策，在原ws63_native_llcp_update_guard后加入
共用的可选内部值记录入口。原接口继续同一检查；observe入口仅把本次原始检查
点、结果、本地采样时刻、真实/预期父map头、tail、所选map及引用复制到调用者
所有的固定对象。失败时参考时间输出保持不变；记录对象不得与输入/输出重叠。
没有Controller指针、密钥、应用回调、分配或等待，仍在原IRQ生命周期排他内检查。

原顺序编号：1参数、2Controller live、3代次/角色身份、4父实际字段、5原支持
限制、6连接FSM0x49、7map FSM0x4b、8EM范围、9保护字段、10真实参考时间、
11完整事件map选择、12原first_map_check、13通过。FSM值0/1为原查询结果，2为
原短路路径尚未查询；不为观测补做额外FSM查询。first_map_check内部仍包含
first_map_ready及头/所选map比较，step12不能在缺少字段时自动叫作头版本变化。

两阶段各104B最后调用快照留在既有progress，随本请求代次复位、退休后复制到
原两条完成记录；不是无限日志或另一媒体队列。PROGRESS version2保持旧字段，
增发两条IOB_UPDATE_PARENT（phase0发布、phase1目标START）任务退休输出；未到
该检查的对象observed0，其余0，不能当作通过。协议wire与PCM/时间/缓存/credit/
lead/时隙没有改变。version1历史诊断仍独立可解析；version2缺行、错代次、
错阶段/结果或非法FSM值不算诊断完整，不用补记录让旧FAIL通过。

主机直接运行原LLCP/模型Controller边界，覆盖两种FSM BUSY、父字段变化、所选
map不匹配、头变化但所选map不变、父死亡/错误参数，验证失败不写参考输出及
没有radio latch读写。原安装/前端模型使用显式Controller模型，不包装成RF成功。
指令审计要求observe确实到达原FSM、事件map及first-map检查，不只看符号存在。

最终524/525真实池ASan+UBSan模型、905工具、四相关SDK/355同源输入通过；3478
文件软件证据见parent-guard-software-20261114-r1/{review,index,verification,
release-binding}.json，命令/源commit/固件SHA在其中。两默认空ISO部署包及ALLOC
运行布局同a959；严格完整ELF/PT_LOAD比较仍false，未改工具。新分支未实板。
静态音频SRAM100422/RW100394B，比a959+624B；非SRAM代码/只读161705B，OPEN
所选静态路径2848B，不是整机RAM/峰值栈/EM/IRQ时间上界。真实测量开销尚未证明。
下一先按已证故障退休边界做一次G301/T305判别；依原门禁决定后续修复，不盲目
重复挑成功，不固定全图或禁用正常自适应，不把诊断齐全当安装/PCM/AUTO通过。

## 2026-11-14 c85实板：G单端安装、T身份等待19次BUSY

一次同源G301/T305空ISO根因轮已终态，原capture为control-parent-guard-positive-
g301-20261114-r1（45s仅观察窗口，无PCM source）。两端实际READY/正常标签/IND，
本轮没有复现旧父guard错误：G两阶段均step13通过，head/first_head/selected均2，
原连接及map FSM查询均0。不能据此宣布旧map竞态修复，或用重试成功覆盖旧FAIL。

G取得真实event32/local50821 period/native/map/计数读回：published/configured/
verified1，packet_before=packet_after32，原生函数返回及SED/LM回读通过，Host随后
applied1、committed revision2、origin32、RX epoch1并释放三租约。它是真实**单端**
0x26安装/版本交接证据，尚无退休后新有效RX：valid_after0，未满足本轮双端验收。

T完整身份API调用20次，前19次BUSY，约190605us（本地首调用进入到末次返回，
含调度/IRQ，非CPU耗时）。TX/RX drain均已静止，但scheduler lease直到身份API
成功后才申请；随后目标选择STALE，未发布future，两个父guard对象observed0。
T因此未安装，不能把G单端native成功或同一全信道图当作双端正常更新成功。
原身份接口内部position/EEQ/RX计数哪个条件BUSY尚缺逐项记录，不把19次全部
命名为无线错误或单一tracking原因。T失败后正常终止/父清理使G之后STATE，原
G event32安装记录仍保留，不反向抹成“从未安装”。第二笔T0x25、角色交换和PCM
没有执行。两板三held及FAULT_RETIRED的native/父/TXPD/buffer/队列等归零，
原control/map/update/pair门禁false，不改写为正常RELEASE通过。

58文件SHA索引及同源sign/flash、原UART、选定UART、独立progress v2见
parent-guard-hardware-20261114-r1/{review,index,verification}.json；source及文档
commit另存release-binding。原G BUSY/T guardSTALE、T错过目标历史结果全部保留。

接续实施：当前“先等待Host恰好落入完整静止空隙，再持有调度槽”的顺序可能
长期重复等待；单纯交换两调用仍可能错过END空隙。实现有明确代次/租约身份的
调度intent，允许已知旧tracking pending按原生路径自然消费、禁止新纠偏竞争；
只在真实原始normal END且完整EEQ证明成立时锁存计数身份，Host取得的是已证明
过去事件的快照，而非声称当前Controller静止。保留旧live身份API严格语义，目标
安装/旧引用/安全/父map等检查不删除；快照不能当TX退休或resource release许可。
这会同时改善安装前/后的Host空隙依赖，不增加lead/超时、队列或credit。父map
有限仲裁仍单独保留，不因本轮G guard通过而删除该工作。

## 2026-11-14 调度intent与原始END身份回执（接续53eff018）

针对本轮T身份等待，先改变所有权顺序而不削弱旧接口：TX/RX drain后先claim
同一个调度pending-slot token，再等正常END回执。claim只适用于已经周期锁定的
子链；已知T纠偏pending必须逐字段匹配原先记录的周期/event/tick/fine，允许它
沿原生START自然消费，未知pending/初始acquisition/错误父/资源状态仍拒绝。
持有期间原机制抑制新的T纠偏，保留RX监督；refresh及真正publication仍使用原
严格live/pending/安全/时间/租约检查，没有清pending、覆盖旧future或延长期限。

真实native normal END调用返回后，只有原EEQ检查已证明全部当次引用完成、
active0、低16 event等于该扩展组、原计数/安全状态有效及RX39位双读稳定时，才
将TX/RX身份和完整next_group复制到固定每slot记录，绑定parent generation/
installation/lease sequence及本地捕获时刻。late/skipped/CANCEL/错误native
返回不能生成normal END证明。没有申请堆、打印、任务应用回调、强制取消或
新定时循环。过去回执可在后续事件活跃时读取，但当前cursor、EEQ一致性、安全/
生命周期仍必须有效；新租约清旧回执，代次/取消/超时保持原有故障清理。

重要语义：旧update_identity_read仍是严格当前live静止读取，条件不改。新
update_checkpoint是“已证明过去normal END的计数下界”，不是读取当下Controller
静止，不是应用收帧、TX空口结果或释放新EEQ引用许可。安装前用持有之后的回执；
安装后必须取得next_group>=last_old+2的真实回执，即包含首个新事件normal END。
实际目标START/原生program/map/39位计数读回及旧EEQ释放检查全部保留，成功退休
才更新origin/wire/plan。若没有足够normal END证明，继续BUSY/原期限失败，不能
退回任意双读或把旧回执当新完成。last_old接近uint64溢出提前拒绝。

固定progress增加两份32B元信息，v3任务退休输出IOB_UPDATE_END；normal0全部0
代表未取得，不能解释成计数0或成功。独立工具对v3要求前/后各一行，核对原租约/
父/installation、event回绕、目标后END和捕获/编程/完成时序；v1/v2原记录保留，
原判据与FAIL不改。原生回调和源码真实END→计数锁存→Host读取的指令路径有审计，
不是仅有helper或影子计算。旧固件分析需使用对应提交/归档工具，不把新后端
指令要求强加给旧镜像以伪造旧结果。

新增模型在真实组件Controller边界执行：active期间旧live API BUSY而过去回执
可读；目标后回执未到则BUSY；已知pending自然消费、未知pending拒绝且无副作用；
旧lease、上下文、超时、损坏cursor拒绝且不改输出；late/skipped/native错误不
生成回执。65538次模型事件跨低16及coarse30回绕，保留RX监督和计数连续性；
它不等于自然硬件长测。安装前后真实最终门槛、取消及资源模型继续执行。

开发初版提取helper漏slot索引导致编译拒绝，随后新模型漏链接原scheduler/EEQ
源，未执行不算通过；日志保留end-receipt-focus-20261114-r1。初始r1全模型/构建
保留为历史，最终r2增加当前cursor与计数下界复核后另行验证，不混用源码。
最终525/526真实池ASan+UBSan模型、906工具、四相关SDK/355同源输入、6791索引
通过；完整SHA/命令/源码commit见end-receipt-software-20261114-r2/{review,index,
verification,release-binding}.json。两默认ISO部署包/ALLOC运行布局同c85，严格
完整ELF仍false；该隔离新逻辑尚未实板。静态音频SRAM100806/RW100778B，比c85
+384B，非SRAM代码/只读163095B；OPEN所选2848B，不是全栈峰值/整机RAM/EM或
IRQ开销保证。没有修改标准wire、PCM、r1、2ms、缓存、credit或无线时隙/lead。
下一在安全退休边界实测；父map有限仲裁仍未完成，不因本轮G guard通过删除。

## 2026-11-14 9216实板锁定父map竞态

一次同源G301/T305空ISO已终态，control-end-receipt-positive-g301-20261114-r1。
两板都真实claim调度槽，并在目标前取得normal END15/next16回执，身份读取各
2次/1BUSY，均随后发布future；没有重现T等19次后错过目标。但该单轮只覆盖本
场景，不宣称消除全部Host等待。安装仍FAIL，configured/verified/applied均0。

本次分项直接证据（不再仅凭退休后timeline猜测）：
G发布guard通过时head2；目标START的原map FSM查询真实返回1（connection0），
step7/BUSY，head3/effective51840、settled0，而首事件预检head2。T目标处两个
FSM均0，head=tail=3/effective51840、approved/settled1、truncated0；完整事件
选出的仍是first_revision2/effective43840，SED字节与expected完全一致，但
step12/STALE。依据未改的first_map_check：first_map_ready不能在这些正常tail
条件下返回STALE，所选图也相同，因此实际拒绝来自头revision3不等于冻结头2。

这证明新的父map procedure/头变化发生在更新发布与目标之间，G/T路径表现不
对称；不是目标旧图字节本身不同，也不是当前主调度列表不可见或身份回执缺失。
原保护应保留，不能通过忽略head/map_pending/FSM或替换初始plan消除FAIL。
两端三held及实际FAULT_RETIRED的native/父/TXPD/buffer/队列全部归零；原control/
map/update/pair gate均false。未继续角色交换/第二笔0x25/PCM。原失败及全部先前
数据保留。58文件同源SHA/原UART/分项数据在end-receipt-hardware-20261114-r1。

接续修复：复用已核实OPEN原生请求保存/恢复机制，为G的实际正常IND发布原子
取得独立的有限map仲裁；等待已有map正常settled再发布，期间只延后新的分类
producer请求，既有procedure不能被清除/重写。目标读回/资源交接后或安全取消
后恢复原请求；原OPEN证据单独保留。故障/超时/父死亡/重复释放/令牌代次及
终止控制必须能收尾；不新增私有wire、不固定全图、不永久关AFH、不延长期限。

## 2026-11-14 有限UPDATE父map producer仲裁（接续b1299523，实板待验证）

直接依据为9216的实际目标guard：G因新map FSM BUSY，T因冻结head2/实际head3
STALE，即使T的目标窗口所选旧图字节相同。保留全部原guard，不把这一竞态解释为
无线能力不足、map字节坏或PCM没有传通。本修改仅启用在默认OFF的EMPTY更新
构建；不改变标准0x25/26报文、OPEN快照、PCM、缓存、r1/2ms、credit、无线时隙、
lead或超时。它不是永久禁用AFH，也不宣称全参数更新/AUTO完成。

发布和所有权：G的真实IND提交在原IRQ publication fence内，先复核父连接FSM及
可信settled map；分配消息、最终guard后再复核一次。BUSY不消耗token/serial或
发布消息。通过后在同一临界区、原fsm_send_msg之前取得独立update_map记录，
绑定parent generation/scope/procedure/serial和原始deadline。OPEN的open_map
证据不复用、不覆盖。T的REQ不取得G producer仲裁。

原生producer仍经过已核实的OPEN请求入口及同一资格检查，Controller任务可与
Host owner不同；只保存新请求到原生有限队列，容量20前拒绝并故障，不能触发
原队列的淘汰行为。已有map/connection procedure必须自然完成后才可发布IND，
不清FSM、不改timeline、不猜effective instant。持有期间若仍观测到MAP_QUEUED，
记录bypass并故障，不能带歧义继续。终止控制0x1e不经该扩展提交入口，不被禁用。

LLCP ACK/transport释放与map租约释放分开。全局control_idle仍BUSY；更新owner
只可用精确原token核对自身租约。正常完成在真实目标program/读回、目标后normal
END、TX/RX/scheduler退休之后，恢复原请求一次，再交接plan/origin。没有新堆、
轮询循环或PCM队列。重复精确释放幂等；旧token/代次不能释放新租约。预ARM失败
也必须释放map租约：core.negative才表示失败/取消，cancel_requested仅表示曾
调用底层armed取消，不能用后者漏掉尚未ARM的出口。

取消与故障：控制消息仍被底层引用时不能归还map租约。到原deadline则保留故障
和所有权，等待原父销毁/真实引用消失，不延长期限。父死亡时记录ended2，必须
确认event/LM都已消失才允许结束本地所有权；不通过已释放LM恢复消息。恢复队列
失败、bypass或饱和仍保留FAIL。接收/发送数据资源有独立原退休证明，map lease
结束本身不证明TX安全退休、空口结果或应用接收。

progress v4每个固定job多一条IOB_UPDATE_MAP_ARBITER，仅在原任务退休出口
输出。G成功必须有精确token、held0/ended1/fault0、queued_held0、无饱和及
start→program→目标后END→release→completed<deadline链；有deferred则恰好
restore一次。T observed0只是本端不拥有G producer，不能证明对端租约。v1～v3
历史UART及原FAIL仍按对应版本解析；新v4缺行、错代次/次序、未恢复或证据溢出
不得通过。原installation/map/资源门禁保持独立，不因观察完整就改为成功。

新增真实LLCP边界模型覆盖：已有connection/map FSM、分配后新map、无publication
副作用、ACK与map租约分离、Controller异任务保存、初始OPEN证据不变、队列满
不淘汰、bypass、超时/父死亡/LM滞留、旧token、精确重复释放及T的0x25不持有G
仲裁。installer增加预ARM取消对账；工具增加v4正反例及实际指令路由要求。
主机模型不是原厂队列硬件、真实map时序或长期恢复证明。先完成软件冻结验证与
本地提交，再在已经FAULT_RETIRED的两板安全边界进行新候选空ISO判别。

最终r3软件封存：526/527真实池ASan+UBSan、907工具及四SDK/355输入通过，
update-map-software-20261114-r3的10090文件SHA索引独立验证通过。r1/r2虽模型/
构建通过，但默认判断顺序/入口代码生成不同，不能复用旧镜像硬件证据，比较结果
保留；r3原默认判断顺序/入口复原，两ISO原raw/sign/app及ALLOC运行布局同9216，
完整ELF严格仍false。音频静态SRAM101390/RW101362B，比9216新增584B元数据，
非SRAM代码/只读164677B。所选OPEN2848B不是整体峰值或IRQ/ROM/EM预算。
本阶段仅软件，不把旧default实板或本模型当新有限仲裁成功。下步同源候选G301
空ISO；通过后交换角色，保留全部失败，完整更新/PCM/AUTO/M0～M5仍未完成。

## 2026-11-14 da64首笔实际更新/恢复producer，第二笔仍FAIL

control-update-map-positive-g301-20261114-r1，G301/T305，45s完整观察，无PCM源。
同源sign镜像/烧录metadata均核对。首笔两端normal IND/ACK、programmed/verified/
applied均1、origin33/rx_epoch1，event33、period80、map revision2/effective44320
及SED字节相同；两端目标后normal END，valid_before35→after36。G仲裁deferred1/
restores1、held0/ended1/fault0/queued_held0，release严格在目标后END及资源交接
之后、completed之前、原deadline内。两个阶段原parent guard均通过、head2且
connection/map FSM0。说明本轮有限仲裁真实延后并恢复原分类请求，首笔不是只
编码/请求接受/影子计算。但它仍是单笔专项观察，不改写整轮门禁。

恢复后父map正常前进，第二笔T正常REQ/收到IND。G等待identity2次/1BUSY、
取得END55/next56，refresh与target成功，period-arm/publish(step6)返回STALE，
尚未进入原publication parent guard(observed0)，未发布future。T本地发布，
publication guard通过head3/settled1，但之后STATE，configured/verified0。
目前只能证明拒绝在G原生前置/调度发布边界，具体是哪个原谓词未知；不能凭旧
map故障、计数或任务墙钟猜定新原因。下一安全边界补有界原始子阶段，不先加
lead/延时或删检查。未尝试第二角色或PCM，不能掩盖这一重复更新失败。

两板最终SERVICE_CHANNEL_FAULT_RETIRED均native_retired1，其native/tx/rx/
associated/queued/inflight/rx_used/TXPD/buffers/txqueued/inflight/done/parent_alive
及三个update held均0；G第二map租约ended2表示父死亡收尾，不是正常restore成功。
无异常/SP错误日志。原control/map/event/update与pair结果仍false，boundary_safe/
validation_gate不改。独立authorized_fault_reset_boundary仅为后续授权诊断复位
的实际资源证明，不等于正常STOP/RELEASE成功或原验收通过。

58文件索引update-map-hardware-20261114-r1/{review,index,verification}.json包含
本轮原/选UART、实际本轮flash metadata及sign/ELF、原独立FAIL。与source da64及
文档commit的关联另存release-binding。旧9216失败review的58文件索引不改，新增
release-binding补收实际end-receipt flash证据10文件；旧driver误索引上一轮flash
目录不冒充新轮次烧录证据，原receipt/sign对照本身仍匹配。主机、SDK、硬件分账；
未执行PCM/高配置/加密/恢复/时延/M5，goal ACTIVE。

## 2026-11-14 原生发布前拒绝子阶段（接续1b5a68a2，观测修改）

当前只证明da64第二笔G在period-arm/publish返回STALE、未进入parent guard或
发布future。refresh到target跨越约0.6ms只是本地墙钟关联；未证明原生cursor
已在其间正常前进。保留失败策略，不把全部STALE改BUSY，不延长deadline/lead、
不移动目标，不绕过map/身份/时间检查。增加的记录只服务于原判断根因判别。

仅EMPTY构建的新observe入口复用同一函数体/原始read_locked、原lease_live、
原guard和native publication，无新Controller读取/TCXO采样/任务/队列。固定
attempt归属于原job进度对象，失败也保留，不能被清空的period_program状态
抹掉。原期望与原函数读到的实际cursor为值拷贝，不输出指针/密钥。输出只在原
任务退休出口；IRQ/原生回调无printk、应用逻辑或堆申请。普通构建保留原入口，
本观测不授予重试、重置或释放权限；retained1后原安全取消/退休规则不变。

原period-arm阶段（observed1才有意义）：
1输出排除；2重入；3本租约已发布；4lease_live；5原period identity；
6last_old/低16 event/已完成组界；7period/布局；8无变化拒绝；9调度publication；
10本次原调用OK。lease查找、上下文或非法输出未得到可安全记录对象时，保持
observed0/旧值契约，由外层原WAIT结果报告失败，不虚构细分原因。

调度publication阶段：1查找租约；2retained排除；3publication重入；4已发布；
5lease_live；6原deadline一致；7调用原future函数。future阶段：2原首次读取；
3原首次精确比较；4输出排除；5pending；6未来event/tick范围；7原首次TCXO；
8原guard；9原guard后读取；10第二次精确比较；11原deadline；12native调用；
13原native后读回；14本次原调用OK。stage是内部诊断，不是厂商状态位。首次
原读取不可用/输出冲突时future保持未观察，不新增读取填补证据。

cursor mismatch低16位按顺序为：environment、node、configuration、task、
period、tick、duration8、duration12、event、fine、processed_event、pending、
pending_event、pending_period、pending_tick、pending_fine。比较值仅来自原
函数已读快照；seen位1/2/4对应原首次/guard后/native后读取。末次current可为
native正确安装的pending tuple；成功的mismatch0相对于原期望staged tuple，
不能将pending1解释为实际事件已执行。请求event/tick/period/fine另存，不能
用本地tick跨端直接相减。observed0或stage0是缺证据，不是检查通过。

progress v5要求每job一条IOB_UPDATE_ATTEMPT和两条IOB_UPDATE_CURSOR。与
v4仲裁、v3 END及v2 parent行同时绑定index/sequence。正向安装必须是原观察
stage10、publication7/future14、seen7、mismatch0、retained1，并将请求与实际
native安装身份对齐。失败可以完整记录但绝不因此变通过。v1～v4旧数据/FAIL
继续按对应语义解析；源码指令审计必须跟随observe→原owned函数→native真正
入口，数据字/旁路decoy不能计调用。没有修改原whole-trial门禁。

新增真实模型区分period event错误与future游标比较错误，验证两个精确比较
位置、发布前retained0/原生后retained1、错误/消失/输出冲突、成功正常目标
执行及原生退休。首次新增目标构建需CMake重新生成；开发夹具遗漏将observer
归为正常目标导致assert，已修正夹具判别，未改生产检查；旧日志单列保留。
软件/SDK/实板分账；若新硬件只因时序扰动未复现，不能反推旧STALE已修复。

最终527/528真实池ASan+UBSan、908工具、四SDK/355输入及5426文件SHA索引通过。
publish-trace-software-20261114-r2封存命令/源/ELF/map/sign/工具/原失败审计与最终
调用链；source/docs commit另存release-binding。原vendor调用实际经
__wrap_evt_sched_update_acl_param_with_instant(0x14cbe8)直接跳原0x14e1fa，
初轮SDK在指令审计处拒绝，已补精确wrapper遍历及错误目标反例，未删native要求。
组件源码不变，原同源模型保留；工具/SDK另跑最终r2，不复用失败构建判通过。
静态音频SRAM101774/RW101746B(较da64+384)，代码/只读非SRAM166603B；
OPEN所选2848B不是全调用峰值、EM或IRQ预算。两默认ISO raw/sign/app及ALLOC
运行布局同da64，完整ELF严格false仍保留。尚未实板；原策略/全部门禁未放宽。

## 2026-11-14 8872交换角色：取得发布前cursor竞争证据

同源两组control-publish-trace-positive-g{301,305}-20261114-r1均终态，每组45s
观察、没有PCM源。G301两笔实际program/readback/applied与目标后normal END、
新事件有效RX均通过；原map/eight-startup/event-retirement/update专项true。
G305首笔同样两端成功，第二笔失败。因此6/8本地应用观察不是4/4配对事务通过；
配对第二角色整轮专项仍false。未继续PCM或宣称AUTO/全参数安装通过。

直接失败证据：G305轮T301/index1/sequence2的period-arm stage9，publication7，
future3/result-7、retained0、seen1、mismatch288=0x120。原首次精确比较前期望
period80/tick80041/event58/fine124/processed56，原实际读取period80/tick80201/
event60/fine124/processed56，duration8/12均6250、pending0；身份/pointer/task/
period/duration/fine/pending字段均未触发差异位。实际主调度游标准备推进2个
position，coarse增加160=2×80，而底层已完成组是57、last_old72，request
event73/tick81240仍在未来。未调用guard/native publication，不能归为空口坏包、
map FSM竞争或资源已经下交。这个原始精确比较应保留，其STALE仍有明确意义。

G305本地已经发布并收到原native接受，但因对端失败最终STATE，不能计第二笔
生效。两端三update held归零、实际FAULT_RETIRED parent_alive/native/TXPD/
buffer/queued/inflight等0。T301还输出一条fault=-3的SERVICE_CHANNEL_RETIRED，
随后最终FAULT_RETIRED，两条是不同清理阶段，不可因有“RETIRED”字样就当正常
成功。review初版假设故障也有LLCP_END、后版假设只有一类退休行，两次拒绝和
脚本原样保留；最终以真实最终fault资源/父缺席证明核验，不篡改原工具门禁。

G301原综合control的三个失败检查也已核对：analyze_control.py固定按单OPEN
统计LLCP总数，而本profile还真实发送/收到三组参数和两笔0x25/26；实际G
LLCP_END为close0/destroyed1/queued0/submitted6/received4、T为4/6，唯一原
parent故障通知及PARENT_RETIRED均在。parent_count使用data.count('PARENT ')，
误包含四条IOB_UPDATE_PARENT诊断。这里记录原静态计数适用范围，未改旧FAIL、
没有把它改写为综合control通过；新的参数/安装/资源专项证据单列。后续若修订
综合契约，须另设版本/正反例和原始对照，不只变更当前轮计数使其通过。

115文件索引publish-trace-hardware-20261114-r3/{review,index,verification}.json
含源sign/ELF/实际flash、原/选UART、两轮独立工具结果及失败review；source8872
和本结论文档commit另存release-binding。G301未重现历史STALE不算修复；交换
角色证明的一条具体cursor竞争可以作为窄化重试设计依据，无细分的旧G失败仍
不追认为逐次结案。下一在同一协议事务、冻结目标和原deadline下完整刷新/复核，
仅允许已证无publication的正常主cursor前进；不能对全部STALE一律重试，不能
带着retained1覆盖旧future，不能改父map/phase/安全门槛或延时掩盖。新策略仍需
单独模型、构建、原错误对照和两角色硬件验证；完整M0～M5继续未完成。

## 2026-11-14 已证cursor竞争的原事务重取快照（接续1fc9f60b）

软件候选只处理实板取证的窄分支：原period-arm stage9/result STALE/retained0、
publication7/future首次比较stage3、seen1/mismatch恰为0x120；period/duration/
fine/processed/pending保持一致，主event向前不足半圈，tick增量精确等于event
增量×旧period且处于原1s算术域，协议目标仍在未来。它不是泛化STALE容错；
processed变化、其他身份/几何/细相位变化、guard后变化、后退或不相干tick、
任何可能publication都保留原错误/安全取消。无新增Controller读取或空口成功
推断，也不把primary提前准备当已完成媒体事件。

原primitive仍返回STALE，原WAIT保留该调用结果。只有上述分支，外层原core
readback暂回BUSY：不创建新事务/代次、不重发IND、不释放再偷换租约、不覆盖
pending、不移动last_old/目标/期限、不新增wait循环。下次正常Host poll重新
执行TX/RX静止、真实END checkpoint、实际主快照、目标/map时间线、父预算/
身份/安全及原精确publication全部复核。native guard/比较/读回代码未放宽。
若错过目标或期限，按原失败清理，不能选择一个更晚事件冒充旧事务。

首次允许重取快照时冻结请求period/tick/event/fine/deadline和私有实际主node/
configuration/environment/task身份；后续刷新必须完全保持它们。新的map/time
合法性仍由原真实guard和完整reservation检查负责。尤其不能用新的本地r1/相位
来抵消迟到。STOP/父死亡/安全变化仍通过原owner否定/取消及真实资源退休处理；
retained1从不走本重取分支。

每job固定保存首个合格拒绝的完整值和有界计数，末次原调用仍保留。progress v6
增加RETRY和首条RETRY_ATTEMPT/CURSOR，记录最终/首次原deadline；未重取时首
记录全部未观察/零。任务退休输出，不逐帧打印/增加PCM池。多次重取只保留首条
和总数，不声称逐次完整时间线；计数饱和明确故障/观测无效。独立工具逐项核对
资格和首末请求/期限一致；原whole-control、map、资源及安装门禁不被计数替代，
历史v1～v5及FAIL仍按原语义保留。

定向模型覆盖双角色、event16/coarse30回绕、同目标再次完整发布/安装/退休、
连续两次竞争、目标fine或node身份变化拒绝、非合格六类错误不重试、retained1
必须等待真实模型END/destroy才能释放、取消和原期限超时。开发测试发现setup
未清全局programmed使上场verified残留，已修正夹具隔离；此前断言/受限ptrace
调试日志保留，未把它冒充实板内存破坏，也未改生产安全退休检查。新策略尚需
完整冻结模型/构建/两角色硬件及原错对照；不因此声称历史无细分G失败结案。

最终527/528真实池ASan+UBSan、909工具、四SDK/355同源输入及3497文件索引
通过，cursor-retry-software-20261114-r2/{review,index,verification,release-binding}
保存命令、源/ELF/map/sign、工具与模型失败对照。两个默认ISO部署包及完整
ELF/ALLOC布局确与8872相同；审计初版驱动错误比较同一路径，随后封存脚本
预设严格ELF应false，均排除并保留，最终r2独立旧/新路径及实际结果才入门禁。
新增400B固定元数据，音频静态SRAM102174/RW102146B，非SRAM代码/只读
167377B；OPEN所选2848B不当全栈/IRQ/EM/整机RAM界。新策略尚未实板，不
扩大为全参数/PCM/AUTO能力；下一安全退休边界的同源两角色结果另行报告。

## 2026-11-14 2997两角色及有界重复：raw54原比较竞争

control-cursor-retry-positive-g301/g305各一轮、随后相同G305最多3次无重烧复测，
第二次重复失败即按约定停止。共4个45s观察窗口，无PCM源。前3轮正常map/
first-eight/event-retirement/update专项均true，共6笔配对phase更新、12次本地
program/readback/commit和新事件接收观察；原whole-control计数/parent子串门禁
全部FAIL保留。第四轮首笔失败，第二笔未执行。没有把观察窗口算成PCM时长，
没有输出第三方/安全/全参数/AUTO或长期验收通过。

全部v6 count0，首拒绝记录全未观察，所以新0x120重取路径仍只有真实组件
模型覆盖，没有实板触发证明。两角色普通成功不能代替该分支验收。

第四轮原始失败定位：control-cursor-retry-repeat-g305-20261114-r2的G305，
index0/sequence1，period-arm9、publication7、future3/result STALE、seen1、
retained0，mismatch1024=0x400。原expected/current的primary event17/tick49780、
period80/fine0、duration5750/5750及pending0和身份均相同，仅raw processed
14→15；groups16/last_old30/request event31/tick50901。未到parent guard，也未
发布future。当前严格0x120策略明确不允许processed变化，故原错误继续上报。
T301本地已发布，因配对失败最终STATE，不能计单边通过或回退成功。

两端actual FAULT_RETIRED native_retired1、parent_alive/native/TXPD/buffers/
队列与三个update held全0；原map/event/update/boundary_safe失败不更名，独立
资源缺席只用于后续已授权诊断复位边界。没有将safe retirement当正常RELEASE
成功或空口确认。最后两板均停在故障退休/父缺席，无仍运行的构建/采集。

复核现有abi-iob-scheduler-pending-20261113-r1/manifest.json中的原ROM/ELF
输入SHA均匹配。ROM139ed6..139eec的es_set_processed_sn读取node24、cfg54，
经模16差值条件才把node SN写到cfg54；evt_prog_program_eeq的0x14eb70调用它，
之后0x14eb9c调用es_set_cbk_param。直接证据只支持这是原生程序准备时的raw
记账，不能证明RF/ACK或normal END。该记录不是Hi3322位号/单位推测。完整
片段/命令/哈希在本轮raw54-reference.json中，保留静态与实板的不同证据类型。

183文件索引cursor-retry-hardware-20261114-r1/{review,index,verification}.json
覆盖原/选UART、两角色真实flash及后续同部署reset继承、四轮原工具输出、源
sign/ELF与raw54参考。source2997和本阶段文档commit另存release-binding。
下一必须在原精确比较STALE/retained0的边界，针对已证raw54正常前进给出窄化
准入/反例和同目标/原期限/私有node身份冻结；不能从same()删processed或让
任何STALE重试。已完成的普通两角色观察不重做成长期前置，随后继续流中PCM
fence与绝对轴、全参数实际program/readback/AUTO，以及STOP、安全、恢复、
发现历史及高配置/M5未完成项。本轮不提前发布任何新PCM能力。

## 2026-11-14 raw54记账竞争：同事务重取候选（接续eb442b73）

依据真实0x400字段差异，以及重新校验SHA的本机ROM139ed6..139eec/原program_eeq
调用链，保留原first exact compare返回STALE。仅在已证明retained0、原首次
比较(stage3/seen1)、身份/period/geometry/fine/pending不变、原目标仍未来时，
由原调用方延后到下一Host poll重新完成全部admission。

将允许变化的准备字段统一处理，而非删除same()的比较字段：
- primary event/tick若前进，两个差异位必须成对，模16向前不足半圈，tick增量
  恰为旧period×event增量并位于原1s算术域；不变时两值必须都不变。
- raw54若前进，必须模16向前不足半圈，其新值等于本组件扩展原生编程游标
  groups-1的低16位，且旧值可以无负数地映射到同一个扩展历史。初始哨兵、
  后退、半圈歧义、跳到本机未编程组、groups0均拒绝。
- 两者可同时正常前进；其他差异位一概拒绝，不能因此接受node/configuration/
  task、PHY/period/几何、fine、安全或pending变化。

这里groups字段沿用旧C名completed_groups，但其来源是group_finish在原
START/CANCEL程序成功返回后的扩展编程cursor，**不是RF完成/normal END**。
raw54的锚定只用于原native准备状态一致性，不授予TX/RX/EEQ释放许可。现有真实
normal END回执与目标后原EEQ/TX/RX/资源退休证明继续独立执行。

相同冻结target/原deadline、私有node/config/environment/task身份、唯一控制
owner/map租约及原资源/crypto/parent/map/reservation检查全部保留。没有多建
事务、重发IND、移动r1/目标、清pending、延长lead/期限或扩大队列。未取得对应
证据时继续原错误；guard后变化及retained1不走此分支。统一数学约束还覆盖
primary与raw54同时变化，但它是本机受控实现策略，不宣称标准容差或WCET界。

progress v7使用原v6固定首拒绝/计数格式（不新增池或逐次日志），独立解析器
仅对v7采用新规则；v6仍只接受原0x120策略，历史FAIL不重算为通过。只保存首条
和计数，不能宣称逐次完整时间线。主机模型覆盖单独raw54/组合准备前进、双角色、
SN16/coarse30回绕、同一冻结目标的真实组件发布/安装/退休；反例覆盖后退、
跳到编程游标之前/之后的错误锚点、groups0、启动哨兵及已有身份/fine/guard后/
retained/STOP/期限约束。软件通过、构建、真正硬件触发分别报告。

最终527/528真实池ASan+UBSan模型、910工具、四SDK/355输入及3486文件SHA索引
通过。raw54-software-20261114-r1/{review,index,verification,release-binding}.json
记录精确源、命令、ELF/map/sign、工具/模型及原生ABI输入。默认两ISO raw/sign/
app和完整ELF/ALLOC布局均同2997，未重跑相同部署兼容。新增策略无静态RAM增量：
音频SRAM102174/RW102146B，代码/只读非SRAM167491B；OPEN所选2848B仍非
全栈/IRQ/ROM/EM或全系统内存上界。新策略未实板，不把模型当真实RF或PCM交付。

## 2026-11-14 8396新策略实际触发及两角色专项

control-raw54-positive-g301/g305-20261114-r1均终态，每轮45s完整观察、无PCM
源，软件source83965a8d；两端各两笔native configured/verified/map_verified/
applied均1，origin/rx_epoch按实际成功交接递进，目标后normal END及新事件
valid计数上升。两角色map/first-eight、event-fence/退休和update独立专项true。
4笔配对phase事务/8次本地实际安装，不扩大为full parameters/流中PCM/AUTO。

G301首笔确触发count2，同一scope/procedure/lease/原deadline；固定首拒绝是
period-arm9/publication7/future3/result STALE、retained0、seen1、mismatch
1312=0x520：primary event16/tick51780→18/51940、period80、raw54 13→14，
原扩展program cursor groups15，fine/geometry/pending/身份不变。此后完整重取
所有原admission，最终publication stage10/future14、seen7/mismatch0、retained1。
首末last_old30、request event31/tick52981/fine0/period80与deadline8107943
完全一致；最终实际目标program/map读回和normal END/资源交接才提交revision。
因此不是把旧STALE改成成功，也没有平移目标/延长期限或重复发布future。

计数2只锁存首条，第二次拒绝的具体子类型/独立时刻未逐条保留，明确未知；不因
源码限定就把它写成第二条0x520实板证据。G305和其他job count0，不声称各个
分支都独立实板触发。纯raw54/pure-primary当前模型覆盖与历史FAIL保留，新正向
直接执行证明是上述组合路径。每方向全参数切换/安全/M5仍需以后完整矩阵。

每端正常SERVICE_CHANNEL_RETIRED fault/owner_fault0、native/TX/RX/associated/
queues/used/TXPD/buffers0、三个update held0，原终止ACK或对端终止真实记录在。
parent随后LLCP_END close0/destroyed1/queued0。新独立对账逐opcode/方向统计
实际LLCP事件：G为OPEN1、参数REQ ACK3/参数RSP RX3、IND ACK2/REQ RX1，
T为反方向；末尾唯一父故障/销毁通知。实际submit/receive为G6/4、T4/6，两轮都
一致。它证明Host没有因重取另发IND或新事务，不是无线控制PDU零重传证明。

原综合control继续FAIL：旧工具按单OPEN统计，并把四条IOB_UPDATE_PARENT
计入PARENT子串；既有失败JSON未覆盖。上面逐opcode/方向、terminal及安装/
map/资源证据单列，不以改变旧计数门槛代替协议修复。初版实验review误把header
列表当dict而拒绝，脚本/日志保留为工具开发，不是生产失败。

111文件SHA索引raw54-hardware-20261114-r2/{review,index,verification}.json包含
源sign/ELF与实际flash、原/选UART、全部旧FAIL关联、独立时序/资源对账；source
和本结论文档commit在release-binding。两窗实际PCM源时长0，端到端数字消费/
模拟输出/吞吐/加密/长期均未测，不给空ISO有效PDU冠以正式PCM应用交付。

### 后续接入边界（继续完整goal，不能继续缩成EMPTY诊断）

此阶段已验证正常0x25/26的真实phase更新入口。下一先审查运行PCM的所有者和
绝对轴，再落地持续流中的phase-only更新作为组合接入步：
- 当前ws63_service_update内部resource guard、install_shape和TX STOP-kind
  drain仅证明EMPTY，不能直接删media_enabled拒绝或假装运行流资源静止。
- 发布future可持有旧EEQ引用；真正改共享native配置前仍需旧prefix真实退休，
  queued/accepted PCM与credit必须有各自归属。不能为了等待约160ms切换而
  无区别暂停数据/ source，导致有界池积压并将失败掩盖为正常更新。
- radio revision、RX装配epoch和公开stream generation不同。EMPTY当前成功
  后RX epoch+1不能直接套给有旧已交付/抖动帧的运行流；须逐项核查实际RX
  队列/周期交付/公开callback/sink的序号和旧新radio参考映射。
- 格式/SDU周期不变的phase步应保持源SDU序号和绝对播放轴，不重置会话、
  不按arrival再加缓存；标准reference_us仍为映射源生成时刻。参数换挡后
  旧事件不得污染新revision，STOP/断链/取消仍能按原deadline安全收尾。

上述首步不是最终业务AUTO或全参数更新的替代。后续还必须把完整PHY/几何/
PDU/SDU周期/安全/重组预算与正常参数事务、实际program/readback、流中fence
和同一业务planner结果贯通。320B10ms、60ms对照及高带宽低时延新目标同时保留；
全部正式接收成功仍来自任务应用回调。M0～M5、安全/恢复/普通SLE/第三方/长测、
STOP/发现历史未完项继续ACTIVE。

## 运行媒体接入步1：无线锚点组号与连续SDU身份（2026-11-14）

基准54f99cbe7818ca67b3c7cdb76c17953cf0ddf500。开始仅原有.gitignore、.agents/、
openspec/和20个iso_probe未跟踪文件，无活动构建/设备采集。本步不重新开展已完成
的原目标重取根因实验，保留raw54两角色专项和原综合FAIL；goal仍ACTIVE。

直接源码证据：原install_retired在实际安装/readback、目标END及安全资源交接后
将prepared.establish复制到channel.wire；selector/core已有origin_group，但channel
及媒体计算没有对应字段。receive_identity把连续native_base交给旧identify，TX
收集/源相位使用旧collect_at/select。两者均以wire.instant对应全局组0计算。因此
若直接开放运行流，更新后的instant会再次加上所有旧组数。这是可复现的算术缺口，
不是既有硬件失帧、Host迟到或TX UNCONFIRMED的已证根因。

时间契约：
- counter_origin是PDU计数原点；本机BN1/FT1正常安装沿用0，不能在START/首PCM重置。
- group_origin是本次已接受wire.instant对应的全局组号；初始OPEN为0，成功更新为
  last_old_group+1。radio revision、RX装配epoch、公开PCM generation三者不等同。
- 全局group/SDU/39bit counter保持原值。仅无线时间使用
  instant + (global_group - group_origin) * group_interval（coarse30bit模运算）。
- 举例初始instant1000、period80，last_old32、offset81：新instant3641对应group33；
  group35从3800变为3801，不能计算为3641+35*80=6441，后者额外330ms。
- 标准A/R/FT、协议目标和源reference_us的含义不变。此处不是物理时钟校准，也
  不允许逐帧arrival+缓存、重启源序号或移动播放轴来补偿无线更新。

实现位置与提交语义：

| 位置 | 行为 | 证据/边界 |
|---|---|---|
| core/audio_iob_plan.c identify_at | 独立PDU原点和radio组锚点；只对无线时间减锚点 | 旧identify包装为锚点0，保留9720原向量及编码最大值 |
| core/audio_iob_collect.c *_origin | 同一锚点贯穿收集窗口、全局publication counter和反向r1预算 | 原3组搜索、strict opening、原截止和时钟条件投影不变 |
| platform/ws63_native_channel | 每个现有序列化owner保存一个uint64锚点，OPEN明确0 | 不新增全局共享scratch/堆/PCM池/任务/clock读取 |
| native_iob_update_install install_retired | 仅actual readback/目标END及资源退休成功后，与wire/plan一并提交新锚点 | pending、readback完成但尚未退休及取消不得提前发布 |
| native_iob_update select/live/commit | 初始binding拒绝已更新锚点；live与selector一致；commit核对实际channel与core锚点 | 不偷偷重建revision1或覆盖旧事务 |
| service_channel receive_identity/submit、service_timing、audio_service_session | 实际RX、TX收集和START源相位入口传递同一accepted锚点 | 正式任务callback、原native counter/SDU/stream generation/RX epoch保持 |
| build_audio及link/stack/math审计工具 | 新构建iob_radio_anchor_version=1；实际call证据选择显式origin入口 | 历史默认0入口及旧FAIL不升级；选定栈路径保留实际wrapper帧 |

模型覆盖连续两次锚点、两个方向、16/30bit回绕与39bit末端、非零PDU原点、全局
SDU不归零、收集/反向r1预算、旧锚点之前STALE/失败输出不变、提交与实际任务
RX callback（同一stream generation和RX epoch），以及取消/未退休时旧锚点不变。
通用N/分片算术只是模型；本机接入仍BN1/FT1，未声明新的native多SDU能力。

### 本步不开放运行流切换

EMPTY准入和RX/TX原有安全fence全部保留。此算法对早于新锚点的counter明确
STALE，不猜旧wire；EMPTY保证无此媒体积压，但运行流尚须保留旧接受timeline以
解释切换前已入native RX队列的帧。未来目标之前的TX收集窗口也须选择旧/新
接受边界，不能把旧period计算出的next_opening无条件跨越phase切换。

运行流还必须以真实旧EEQ prefix退休为界，保持可安全持续供给的TX credit所有权；
不能照搬EMPTY的STOP-kind drain在等待目标期间全局停供，也不能直接套用成功后
RX epoch+1清除旧装配帧。公开已交付/抖动帧已有独立绝对时间，不随radio锚点重排。
本步只是这一真实组合接入的必要修复，不能算PCM流中更新、全参数或业务AUTO通过。
源码/模型/SDK和以后两板结果分列；原320B10ms回归与48k24双声道加密/低时延目标、
STOP/发现历史/安全/恢复/普通SLE/第三方及M0～M5均保持未完成要求。

### 本步软件验证与重现

640B/1440B两份完整ASan+UBSan模型527/527、528/528，真实--pool-1440独立构建；
各355文件SHA与七份SDK来源完全一致。工具910项通过。正式命令：

```sh
python3 tools/ws63_audio/test_host.py host-radio-origin-20261114-r1 --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py host-radio-origin-pool1440-20261114-r1 --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
```

SDK完整命令见radio-origin-builds-20261114-r1/receipt.json中前六条和
radio-origin-timed-build-20261114-r3/receipt.json。两ISO、两EMPTY、两selected320及
一timed1440入口成功，实际ELF的RX identify_at、收集*_origin、BN1绕过64bit除法、
保留通用分支和周期125us归一化都有选定指令证据。旧冷日志检查拒绝新增于既有
源码的normal_output_held读取；审计现在仅允许实参地址匹配、无store/call/MMIO、
有界BSS读取且forward-only提前return。编译器对两处通用除法打包参数提取同一
FUNC内四move+ret leaf；审计核实真实target/body和a2=BN、a3=0，不以存在符号
或任意调用替代。对应两次SDK审计拒绝/开发工具测试日志完整保留，未覆盖成PASS。

原SDK签名/ELF/map/汇编、模型source/JUnit、原拒绝和最终日志、独立审计及工具
快照在radio-origin-software-20261114-r1的6790文件SHA index，verification通过。
source commit/固件SHA通过同目录release-binding关联。source模型成功后临时
build已删除；焦点开发日志（含fixture/未构建目标及LSan ptrace限制的拒绝）保留，
不当作硬件失败或最终完整模型失败。最终模型统一显式detect_leaks=0边界不变。

EMPTY音频静态SRAM输入102182B、RW102154B，较raw54各+8B；所选OPEN2848B、
RX身份路径560B。selected320为112210/RW112182B、OPEN2832/RX560B；timed1440
为167625/RW167597B、OPEN2880/RX576B。对应代码/只读非SRAM167617/202797/
250397B单列，不把它们算进RAM。输入段求和不含全部对齐、厂商Host/Controller、
任务栈、动态峰值、EM；所选调用路径不是完整IRQ/ROM/异常/加密栈峰值证明。
两默认ISO部署包/完整ELF与raw54不同，原equivalence=false保留，必须实板回归。
此软件封存hardware_execution=false；无320B实际PCM或流中切换结果，不冒充验收。


### 936cac3b两角色硬件验证（2026-11-14，非完整验收）

先只读核对宿主机实际进程及串口，未发现活动WS63实验。使用既有J-Link301/305
烧录/nRESET授权；不碰Hub或其他板。来源936cac3b466dff81aae95a7c7e4802a747090b71，
源355文件与模型/SDK/当前Git逐一匹配。顺序为EMPTY G301、EMPTY G305、selected320
G301、selected320 G305；每次仅在前轮已终态且资源安全退休的边界进入下一步。
每窗45s，原控制综合结果均FAIL，原JSON/门槛未改。

两EMPTY：4笔配对phase+125us/返回事务、8次本地实际安装/readback和新目标END，
map/first-eight、normal事件与资源退休及update专项通过。两端接受的全局origin
G301/T305为34→73，交换角色为31→68；实际commit2→3通过了新channel/core原点
一致检查，尚不是调试器独立采集该字段。原生安装/资源proof和完整56B接受wire
留档。两端正常SERVICE_CHANNEL_RETIRED fault0/native、TX、RX、associated、
队列/TXPD/buffer与三held归零，原0x1e ACK或对端终止，父LLCP_END0/1/0。
本轮重取计数按日志原值，不把此前8396正向分支重复列成新触发；EMPTY无媒体。

两正式selected-peer回归：16kHz/LE16/mono/320B/10ms、60ms对照，明文，各端两次
START，在STOP保留路径后再次START，最终RELEASE。实际严格既有能力查询、选中AP
配置/值重读、提交前准备及任务应用回调证据通过。总815产生、814提交；G301轮
T305有1次公开NO_CREDIT，拒绝后有界本地快照credits0/tx_used2，但不是原生槽位
原子根因证明。798入native RX队列，790正式交付且790消费；bad/duplicate/ISR
callback均0。36正式已交付STOP尾帧全消费，cancel/expire均0。每个接收端尾帧
迟消费的本地最大值合计最大9239us，只是实际sink-due，不能称校准源到消费时延。

814→790差额24仅计数闭合为16 native TX到RX入队UNKNOWN、8服务STOP本地拦截。
4原生错误未逐一对应，不命名CRC/MIC/flush或无线丢包。另有5次补零，本轮默认
入口不具逐次补零全链关联，不能写成逐帧结案。公开RX无迟到/满队列拒收、取消或
过期，native无overflow/invalid/stale/missing-done；这些不代替完整质量/同步验收。
814 TX安全退休、credit归还，结果全UNCONFIRMED；不能据正式RX将其改为空口OK。
public池/原生队列/TXPD/buffer、native/Host/父连接/SSAP/HCI资源最后各按实际
账本归零，free2；没有强制清零或重置后伪装退休。原始端点/队列/credit/周期
CYCLE_SOURCE/RX/STOP、SDK retired与stack行均留在独立review。

8段源首末实际生成跨度（us）：[989712,989704]、[1030087,1020328]、[989677,
989743]、[1030020,1029722]；产生帧数分别[100,100]、[104,103]、[100,100]、
[104,104]。这是首末生成间隔，未把观察窗口当持续媒体时长，也不把首末间隔当
整个源生命周期的精确时长。仅有限短测；无1h/24h、99.9%或最坏上界证明。每板
所录Host阶段峰值3400/8192、overflow0；不是全部IRQ/ROM/安全/异常路径的界。

原FAIL另账：control的固定对称服务/属性次数/句柄、单START完成/旧trace窗口、
输出顺序与TX确认等检查仍假，原具体字段按板保留。当前声明selected-peer和prepare
v1，使用原有严格peer_session_evidence对实际查询/PCM配置/AP读回独立核查；没有
修改原验收器来令当轮PASS。不能称第三方互通、普通SLE完整回归或PCM整体通过。

封存：radio-origin-empty-hardware-20261114-r2（96文件）、radio-origin-pcm-hardware-
20261114-r3（123文件），合并radio-origin-hardware-20261114-r1/index.json（387
文件）均SHA校验通过；包含完整/选定UART、reset及实际flash元数据、sign来源、
原综合FAIL、独立结果、全部运行命令和分析脚本。初版review误用PCM boot选择空
ISO、旧对称fixture与Python/JSON tuple差异的分析拒绝也保留，最终复用既有最新
compatibility驱动规范化并执行完整资源对账，不改固件或原实验。上述目录保存
source936cac3b和本结论文档提交的release-binding。

两个已执行路径须分开：EMPTY验证实际更新后锚点提交；PCM验证初始锚点0的正式
收发/STOP复用。**尚未执行运行PCM同时更新**，也未支持待切换前后的旧RX队列/
TX收集/持续credit EEQ fence。不能组合两项成功而宣称该路径通过。下一沿现有
planner与接受事务落实这条组合链，不再以空ISO重复替代目标。高带宽/低时延、
全参数/AUTO、加密/负面/恢复/普通SLE/第三方/耐久和M0～M5继续ACTIVE未完成。

## 运行媒体接入步2：TX旧前缀账本快照（2026-11-14，软件/对象证据）

基准42e88ab55688979f7546330885904e7309acb014；开始仅原有无关改动，无活动宿主机
WS63构建/采集/烧录。上一阶段936cac3b/42e88ab5的实板及原FAIL全部保留，不重复
以相同固件运行EMPTY来代替流中协议接入。本步不烧录/复位设备。

现有install_validate/arm/progress要求TX paused且全部FREE，随后持有STOP-kind
全局drain及RX UPDATE drain，退休后RX epoch+1。这只能证明EMPTY。若直接开放
PCM，会在约160ms目标等待期间停供并令池积压；不能仅删media_enabled门禁。

新增private ws63_native_tx_prefix_read用于继续运行时的**瞬时资源账本**：
- 入参through_wire_counter明确为原SED/PDU域，不能把descriptor_base、扩展
  START/CANCEL组号或应用SDU序号直接传入。当前BN1中descriptor=wire+1；
  相应原生日志/完整group mapping仍由上层接受事务和安装身份提供。
- 同一构造任务、父generation/handle、有效source generation与live/security检查；
  只接收有完整collection上下界和接受时间证据的BN1/FT1定组模式。FIFO或仅group
  而没有有界collection的模式明确拒绝，不将其假定为正式SDU窗口。
- 全部IRQ排除期间扫描现有2槽，分别统计旧/后续QUEUED、INFLIGHT、DONE和FREE。
  INFLIGHT须与其不可变target及实际packet/wire身份一致。原生待发送240列表必须
  空；已编程252列表的count/head/next必须精确对应这两个自有INFLIGHT节点。
  遇未知指针先拒绝、不解引用，重复/循环/数量不符拒绝；遍历至多2次。
- old_collected仅在实际SED base已经越过through且所有旧QUEUED/INFLIGHT/DONE
  已由Host take后为1，允许后续INFLIGHT仍存在。原生回调将旧槽置DONE尚不归还
  credit，不能因其TX UNCONFIRMED而阻止正常take，也不能把take当作空口OK。
- 不暂停、不取消、申请/释放资源，不变更计数/组quota/credit，不提交Controller
  参数，不执行应用回调。所有失败输出不变；成功只是有效快照，绝不是独占lease、
  防止未来准入的barrier、EEQ/RX退休、对端交付或安装许可。

源码在platform/ws63_native_tx.[ch]；新test_native_tx_prefix.c复用原有EM/分配/
producer/回收/take模型。模型原生next链接通过测试边界表示：RV32 next在+0占4B，
64bit主机指针若写同一node会覆盖+4 index，测试不能伪称真实内存ABI执行。
生产代码读取的是自有真实node+0；原库prog_tx_node对env+252调用list_insert_back，
prog_hci_data遍历next+0；保存ROM list_head0x13471e读取head+0，list_size0x134726
读取+8。重新ar提取对象与原abi-native-tx-r1完全匹配，控制器库017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f
与ROM22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db均重新SHA校验。完整对象/四函数反汇编/ROM片段/命令在
abi-tx-prefix-list-20261114-r1；这是布局证据，不证明所有运行路径安全或无线结果。

开启后的真实模型展示：旧组99、后续100两个PD同时INFLIGHT；旧PD回调DONE时
old_collected仍0，Host take后为1且后续PD仍INFLIGHT；新101继续提交和编程，
后续2个PD仍可并存，分配次数/暂停/全局drain/取消均不增加。另覆盖旧组相等尚未
越界、非有界提交、source/任务/IRQ/代次错误、未知/重复/cyclic原生链、39bit边界、
安全变化、STOP取消、关闭及失败输出不变。不是RF/原生EEQ/实际0x25/26安装模型。

### 未注册状态、编译开关与验证范围

该边界只在WS63_AUDIO_IOB_MEDIA_UPDATE或native模型编译，默认实现返回
AUDIO_E_UNSUPPORTED且输出/池不变；没有注册生产caller，没有广播/能力声明或
流中更新入口。默认负面分支单独测试。保持原EMPTY安装器、原pause/drain及所有
协议/资源/父map/安全门禁，不修改缓存、r1、2ms、时隙或credit。

完整最终模型为529/529（640B）、530/530（真实1440B），ASan+UBSan；356来源
SHA与七SDK一致。原910工具测试通过。host-tx-prefix-20261114-r2及对应pool1440
目录保留source/JUnit/命令，temporary成功build已删除。r1是加独立开关前的开发
候选，528/529模型、七SDK及其非等价检查保留，不混入最终来源验证。

tx-prefix-builds-20261114-r2为两默认ISO、两EMPTY、两selected320及一timed1440
SDK。七入口构建/原严格链接审计通过，所有与936候选的精确镜像/allocated ELF
比较仍false，tx-prefix-audits-20261114-r3原值保留；不为了报告干净而覆盖结果，也
不把同大小/BSS不增解释为镜像等价。本轮不将旧936实板移作新候选通过证据。

另从最终timed1440 SDK的真实compile_commands条目，以相同include/宏/ABI选项
显式增加WS63_AUDIO_IOB_MEDIA_UPDATE=1编译单个RV32对象：生产分支（非NATIVE_TEST）
通过，保留101实际依赖及生成配置、命令、对象、反汇编、compiler .su。prefix_read
自身176B（static），非整体调用链/IRQ/ROM或WCET界。该对象不是已链接/注册的
固件，更不是硬件验证；见tx-prefix-rv32-object-20261114-r1。当前默认构建此API
未被应用调用，未因接口存在宣称流中资源所有权已完成。

### 接续真实组合链

本快照只能是现有正常协商/安装所有者的一项输入。下一必须保存接受过的旧/新/
待生效时间线，使旧RX队列和目标前后TX收集各选所属配置；在同一generation、
installation、安全epoch、LLCP/原生调度租约下核对实际old EEQ END。对于原资源
不释放、几何不变的phase更新，应区分旧native引用与仍待Host take的完成记录，
不能在native START中同步等应用/Host回收或要求后续PD也全空。最终提交和STOP/
取消仍须对账旧资源，不能把本快照单独当成已退休。后续全PHY/SDU/几何更新
另需真实预算/资源过渡，不从phase-only模式推导支持。RX epoch、公开stream代次
和绝对播放轴保持各自语义。上述组合链与业务AUTO、高格式/低时延、安全/恢复/
普通SLE/第三方/长测及M0～M5全部继续未完成。


本步最终封存为tx-prefix-software-20261114-r1，11068文件SHA index/verification通过，
source commit与7份firmware SHA、独立production-object SHA由release-binding关联。
复现模型：test_host.py host-tx-prefix-20261114-r2 --sanitize --temporary-build；真实
1440B加--pool-1440，输出名host-tx-prefix-pool1440-20261114-r2。SDK七完整命令见
相应builds-r2/receipt.json；显式对象的argv/cwd、101依赖及编译生成配置与su保留，
读库/ROM命令见abi-tx-prefix-list-20261114-r1/manifest.json。初版未注册函数候选、
非等价结果、焦点构建修正及只读审计脚本Path拼接错误均保留，不算硬件失败。
此软件里程碑不是运行媒体更新验收，不缩减完整goal。

## 运行媒体接入步3：RX旧前缀与切换边界收集（2026-11-14，软件里程碑）

基准9d2448f31d9a9bbf0eab506fc0b9e369b9adf2a8；开始仅既有无关改动，宿主机
只读进程检查无WS63构建/采集/烧录，未停止任何进程。本步没有烧录、复位或新实板
通过声明。16b2c50d单对单无压缩PCM终端范围契约继续有效；当前goal ACTIVE。

### 已实现的边界及直接证据

1. platform/ws63_native_iob.[ch]新增private RX prefix_read：在同一构造Host任务、
   parent generation/handle、RX epoch和binding cookie下，IRQ排除期间最多扫描原
   12槽FIFO的元数据。native_base明确是RX SED/PDU域，不是descriptor、SDU序号
   或未经核对的扩展START组。旧/后续/其他binding分别计数；借用中的tail在回调
   返回前仍在used中，不能因正在交付便把旧前缀记空。返回cookie0查询仅捕获身份，
   后续必须带捕获cookie；同handle/generation/epoch重建也不能沿用旧cookie。
2. 核对ring head/tail/used一致性，当前owner条目的generation/epoch/metadata与
   39bit范围。未知元数据、错误代次、暂停/持有drain、故障/父断链明确拒绝；输出
   不变，拒绝覆盖native状态和借用payload。其他binding的记录不阻止本owner旧
   前缀为空。**没有**暂停接收、dequeue、释放、callback、RX epoch递增或credit
   变更。所有快照都不是lease，也不证明老EEQ/RXPD、未来迟到帧、重组或公开sink
   已静止。必须由同一事务最终安装/退休屏障组合，不能独立授权释放。
3. core/audio_iob_collect_cutover.c复用原at_origin与radio_task_project，新增
   accepted before/after两个不可变借用视图。只计算等周期BN1/FT1 phase边界，不
   接受/发送协议、不安装Controller，也不提供通用格式/PHY准入。全局group/SDU
   不重置；最后旧组的next_opening取**新**instant减其source_span，不能仍按旧
   周期外推。所有投影使用同一冻结clock sample；through取原装载截止与新opening
   较早者。重叠/无预算拒绝，严格opening、原setup及最多搜索3组规则保留。
4. platform/ws63_service_timing.[ch]新增实际submit_cutover入口，使用同一原生
   current-group、Controller clock、submit_window、reject分类及有界观测路径。
   未发布/armed的新目标返回BUSY，不调用TX提交；旧目标仍可按所属窗口提交。
   私有视图只借用到函数返回，错误、NO_CREDIT和重入均不留下pointer。没有移动
   r1、源reference_us、生成周期、播放轴、2ms门槛、缓存、slot或credit。

RX query与实际submit扩展只在WS63_AUDIO_IOB_MEDIA_UPDATE编译；默认query/新
submit返回UNSUPPORTED。纯收集算术可供主机模型，但**生产service_channel尚未
调用新入口**，也尚未开放MEDIA构建/能力声明。new_tx_ready由模型模拟实际arm，
不能以此反推生产已完成真实publication。原EMPTY安装器、全局drain和全部门禁
原样保留；本步不是删除EMPTY限制、流中0x25/26安装或AUTO完成。

### 验证、内存与可复现证据

- 主机最终完整640B为534/534、显式1440B为535/535，ASan+UBSan；同一360文件
  source SHA与7 SDK一致。新模型复用真实RX queue/callback/ISR copy和实际timing
  submit函数，ROM/EM/clock/native submit仍是模型边界，不称无线或安全实板通过。
  覆盖借用旧tail期间后续入队、后续copy不空、3轮ring回绕、foreign owner、cookie
  重用、epoch/任务/IRQ/元数据错误、暂停/故障、失败输出不变；两方向、非零/大
  group origin、30bit时间回绕、±125us和大相移边界、旧窗口截止、新目标未armed、
  NO_CREDIT与错误后解除借用。39bit边界测试不是完整39bit自然回绕支持证明。
- 原910项正式工具测试通过。七SDK为两ISO、两EMPTY、两selected320、一隔离
  timed1440；完整命令及source/ELF/map/固件SHA在rx-cutover-builds-20261114-r1。
  默认候选三个烧录文件均与9d候选逐字节相同，allocated section和execution
  layout相同；**ELF load bytes仍不等价，严格整体equivalence仍false**，原JSON
  保留，不删除该门槛、不将旧936实板改标为此新源版本通过。
- rx-cutover-rv32-objects-20261114-r1以末个真实SDK compile_commands逐条开启
  MEDIA宏，编译native_tx/native_iob/service_timing/collect_cutover四个生产对象，
  不是NATIVE_TEST；分别保留101/96/24/13依赖与生成配置、argv/cwd、反汇编和su。
  自身静态frame为TX prefix176、RX prefix96、submit_cutover48、submit176、
  select_cutover224、at_cutover288B。后几层真实嵌套，不能把单个288B当总预算；
  也不能把所有顺序/分支函数机械相加。对象未组成注册的固件，整体Host/IRQ/ROM/
  调用上下文和墙钟开销仍待接入后实测。未新建任务或扩大媒体池。
- 实际默认EMPTY静态SRAM输入102182B/RW102154B/非SRAM代码只读167617B，所选
  OPEN链2848B；timed1440为167625/167597/250397B，OPEN2880B，均与9d相同。
  不含完整vendor、动态峰值、共享栈、Controller EM或IRQ，不是整机RAM预算；
  MEDIA对象的frame不是硬件栈水位。8KiB/7KiB工程门槛保留。
- host-rx-cutover-pool1440-20261114-r1名称有误：该次遗漏--pool-1440，receipt
  实际640B/534项，只按重复默认模型保留；r2才是显式1440B/535项。焦点模型初次
  缺测试clock_capture宏的编译拒绝、后续修正及旧FAIL均保留，不改判为硬件失败。

重现（以下仅构建/主机测试，不烧录、不复位设备）：

    python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
    python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --pool-1440 --temporary-build
    python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'

SDK七完整命令见builds receipt；生产对象的compiler命令、实际依赖和生成配置见
各.c.command.json，driver仅是留档的本次命令编排，不另建重复正式工具。原始输出
及独立完整性review/index在rx-cutover-software-20261114-r1，source commit/固件
hash由release-binding关联。旧资料和错误名称r1不混入最终通过输入。

### 接下来的实际接线仍未完成

下一步由既有唯一服务/LLCP owner保留已接受old/current/pending视图；将RX按实际
目标前后归属旧/新配置，新RX还须检查实际period verified/readback。TX用本步窗口
并核实native组→SED域mapping，不能单靠ready布尔值授权。MEDIA安装器须保持
原PD/queue持续运行，以旧EEQ真实END、TX Host take、RX旧copy/borrower三个条件
联合退休；新PD仍在途/新RX仍排队应被允许，不继承EMPTY约160ms停供或RXepoch+1。
完整shape/父连接map/资源租约/安全epoch/STOP取消及迟到事件检查均须保留。组合
链未完成前不开放应用或业务AUTO，不做伪成功。STOP负面/恢复、标准发现/历史持久
绑定、安全/普通SLE/第三方/长测、高48k24双声道双向加密/低时延及M0～M5仍未完成。

## 运行媒体接入步4：正式所有者、安装屏障与独立媒体入口（2026-11-14，软件阶段）

基准11ead47bb6ebef5559b0d223f66b770fa04c98e3。开始只有原有无关修改，宿主机进程
清单无活动实验；本节首先封存软件，不把后续硬件结果提前记为通过。此前936的
有限实板/原FAIL及16b2c50d单对单无压缩范围契约保留，M0～M5仍ACTIVE未完成。

### 真实接线及不变量

- 新WS63_AUDIO_IOB_MEDIA_UPDATE与EMPTY互斥；私有profile头仅派生共同ENABLED，
  不为媒体定义EMPTY。共用原LLCP/标签/ACK token/map仲裁/原生0x25/26调度、
  目标不动的cursor重取和真实readback，没有第二个协议处理者或私有wire字段。
- install_bind_media固定source generation、RX epoch及RX binding cookie。只允许
  原PCM/PHY/几何/G/A/R等不变的phase-only。每次Host prefix检查在同一IRQ排除
  区间读取真实native position和TX/RX快照：要求当前构造零原点BN1/FT1下
  native tx_counter==next_group==SED wire+1，打印各域原值。其他偏置/BN/版本
  不据此泛化，未知返回UNSUPPORTED/错误，不将descriptor或SDU序号直接代用。
- MEDIA arm保留真实scheduler lease，不开始TX STOP drain或RX UPDATE drain，不
  暂停供给、取消后续帧、改credit或递增RX epoch。native START仍先核对旧EEQ、
  父连接/完整map预留、精确目标、crypto及资源guard，再原生写入/调用/读回；
  旧PD仍由原池持有，几何不变时不要求Host在ISR同步take它们。
- readback必须有实际目标START/map验证和目标normal END；随后TX旧QUEUED/
  INFLIGHT/DONE全经Host收回、RX旧copy/借用tail为0才可提交。新PD/RX可继续
  存在。最终再复查三种边界，释放调度及map租约，再共同发布wire/origin/plan。
  失败沿原取消/父清理，资源可能被引用时继续持有；没有强制清零、超时成功或
  把安全退休当空口ACK。部分取消可能关闭ISO并进入故障，不能算正常STOP复用。
- 正式service submit调用所属owner，再用上一阶段的两时间线收集入口；未接受
  IND的REQ/提案不是新axis，未真正published+armed的新目标不装载。实际RX先
  选旧/新axis，新组额外读取实际native verified/configured/map及完整lease/目标
  身份，避免只依赖上次Host poll的缓存。全局SDU、source reference_us和绝对播放
  轴不重置；SOURCE重新定原点在active更新期间返回BUSY。
- 正式periodic接收包装器先执行原consumer，再从这次借用的固定slot地址匹配
  full64-bit group，保存有限标量。没有通过16bit序号近邻展开或PCM私有头猜组。
  第二笔事务必须等新origin后的正式callback完成，不能只依赖empty/native RX。
  应用CRC/实际数字消费/交付率仍由原独立PCM工具验收，不由该计数替代。
- 最终native START资源guard检查公开core状态/代次，能看到尚未派发服务STOP的
  AUDIO_STOPPING。生产core lock已核对为同一IRQ锁；只做有界状态读取，不执行
  应用逻辑、等待或打印。正常源/工作/周期回调仍在Host任务上下文。

### 隔离构建、审计和未完成边界

build_audio.py增加显式--iob-media-update，只接受现有checked/align4/secure1440B
/first1 timed service、source budget/jobs，排除EMPTY、主动旧runtime exercise、
恢复/发现/map/GPIO混合实验；强制标签与固定retired trace。当前为48kHz/24bit/
单声道、1440B/10ms的隔离候选，不是48k24双声道5ms高目标完成，不替代320B基线，
不加入公共能力声明。每boot仅2笔正常phase(+125us、回退)事务，不称业务AUTO或
全PHY/周期/SDU切换。缓存、r1、2ms门槛、队列、credit、无线预算都沿用原候选。

输出仅在媒体/native资源退休后：IOB_UPDATE_MEDIA与MEDIA_PREFIX独立于EMPTY，
保留实际SED/native counter、旧/后续资源、同一epoch/cookie、供给/交付前后计数
及正式callback full group。新media_update_evidence.py复用严格wire/标签/ACK/
目标/map/END证明，并额外核对前缀、连续代次和正式新group。旧EMPTY默认规则
不改，历史FAIL不升级；该工具即使专项true也明确pcm_acceptance/auto/full=false。

最终主机536/536(640B)、537/537(显式1440B) ASan+UBSan，364组件输入SHA一致；
918工具测试通过。实际installer/frontend模型覆盖两角色、两笔正常事务、原EMPTY
回归、新PD/copy仍存在、旧DONE未take/旧borrower未返回、错误map readback、代次
变化、native START前STOP、故障取消后真实END及销毁再交还lease。模型的Controller/
EM/原生调用/consumer边界明确受控，不算实板。正式SDK为7回归入口+2MEDIA，
node1已验证r6复用、node2与其余7条见media-phase-builds-20261114-r1 receipt；
初始r1～r5失败原样保留。新private控制identity曾与安全栈同名导致ELF审计拒绝，
已改为update_control_identity，未放宽符号唯一性。新call链审计通过显式media
版本，旧直连审计不改；不能把同名LLCP submit当正式音频submit。

实际音频组件SRAM输入：MEDIA179425B/RW179397B/非SRAM代码只读289429B，
同源default timed167625/167597/250397B，增11800B固定控制/租约/有界观测，PCM池
和2credit不增加；EMPTY102182/102154/167617B。所选OPEN仍2880/2848B。这不是
整机RAM，未包含完整vendor/heap峰值/共享栈/Controller EM/IRQ。新caller的真实
嵌套和间接资源guard须另测；compiler自身frame不当整体峰值或WCET。7默认镜像
严格比较全部非等价，旧936实板不改标为新源版本通过；后续按实际候选复测。

原始软件/失败/源码/固件/工具/JUnit及SHA在media-phase-software-20261114-r1；
source commit、9个固件hash由release-binding关联。重现：test_host.py NEW --sanitize
--temporary-build，1440B另加--pool-1440；unittest discover -s tools/ws63_audio -p
 'test_*.py'；SDK具体argv见receipt及node1r6 manifest。构建不烧录/复位。

下一在软件封存后做两板试验：先回归当前普通/EMPTY/320B入口的真实生命周期及
退休，再试MEDIA首轮；若失败保留现场，安全退休后排障，不盲目换角色。正常
更新/旧事件/取消、应用CRC与正式回调、TX take/credit、RX/native/public资源、
软件STOP/再START等分别报告。任何短测不替代安全负面、校准E2E、99.9%、恢复/
SLE/第三方、长测及全部高目标；业务自动初选/运行切换仍未完成。

补充栈证据：增量SDK只为实际重编译对象保留.su，未生成的报告明确UNKNOWN，非0。
media-phase-active-frames-20261114-r2列出实际ELF入口帧与缺失原报告；另按末个
真实MEDIA SDK compile_commands单独重编8生产对象补.su，见media-phase-rv32-
frames-20261114-r1，非替换已链接固件。资源guard32、update poll80、submit128、
正式callback包装32、RX identity272、install_prefix48、install_guard128、readback192B
均自身帧，真实嵌套/ROM/IRQ/间接边界不机械合计为完整峰值。
证据维护纠正：上步rx-cutover-software索引曾列入4个工作区docs路径；本步合法维护
后当前路径校验会失配。旧索引和结果不改，单独用11ead47b提交的对应Git blob验证
原SHA，原始artifact保持逐文件校验。本步改存不可变docs副本再索引，避免后续文档
维护破坏旧证据路径。该纠正不升级任何协议/硬件FAIL。


## ac7 同源回归、首轮MEDIA及失败分类（2026-11-14）

这是软件提交ac7f96e62后的独立实板记录，不回写该提交的软件通过项。范围契约
16b2c50d继续有效：单对单无压缩PCM，48k24双声道双向加密/5ms高目标、业务自动
选参与运行切换、全部未修订M0～M5仍未完成。没有做ES8311/I²S/模拟音频验证。

### 默认回归与实际时长

四轮依次为control-media-compatible-update-empty-g301/g305-20261114-r1及
control-media-compatible-selected320-g301/g305-20261114-r1，固件hash、flash、
reset、45秒观察、独立map/EEQ/drain/STOP尾帧/真实query及资源退休逐项保存。
EMPTY共4笔跨端正常更新/8次本地安装，无PCM。320B两角色合计819实际生成/提交、
805原生入队、797正式回调=数字消费，内容错/重复/ISR回调0，2补零；37/37正常
STOP尾帧消费、无尾部取消/过期，再START复用通道、最终RELEASE/公开/原生/SDK
退休专项成立。旧control-result总FAIL原样保留，包括旧固定夹具/单START规则及
真实未知TX/数据差额，不将专项通过写成整体通过。819→797的22差额仅计数闭合：
14原生入队前UNKNOWN+8本地service STOP，不是逐帧/空口归因。

8个实际source first→last跨度为989770/989748/1030026/1030245/989708/989968/
1030021/1059959us；45秒只是观察窗口。Host有限峰3400/8192、overflow0。尾帧最大
receiver-local tardiness8616us不是跨端E2E。完整独立106文件索引在
artifacts/ws63-audio/media-phase-default-pcm-hardware-20261114-r1/。

### 首轮真正运行媒体更新：已证事实与未通过项分开

control-media-phase-g301-20261114-r1用源ac7 G301/T305，G固件sign SHA
1f87368575963bf22754c3bef750e352f09af46ec63df3ea0d9f45884dff6030，T固件
2e19c7dd37900f5b34e5bdc6f550d3ddfd00ba1ea1d01250c0a6e57738bf37dd。
这是48k24mono1440B/10ms、原60ms候选的phase-only隔离实验，不是高stereo5ms，
不替代320B回归、公共能力或业务AUTO。整个原capture/control/receipt均保留FAIL，
未交换MEDIA角色，未调整缓存/r1/2ms/credit/无线时隙。

两端完成正常G-IND(+125us)、T-REQ→G-IND(回退)两笔，actual START/map/readback/
normal END及旧前缀检查通过，第一/第二new origin为47/83，正式callback的full
 group亦47/83；source generation、RX epoch、cookie保持1。旧through46/82，
Host检查时SED wire48/84，native next=tx49/85。旧queued/inflight/DONE和RX旧
borrower均0、old_collected1；T的新PD在两笔结束时仍INFLIGHT1。没有全局停供/
清空才能更新或重置RX epoch；提交/正式交付前后都有增长。此为当前phase链的
局部实证，不推广至全部参数/AUTO、长时性能或任何空口ACK。

合计1207公开提交、1138正式应用有效回调=消费、56补零，内容错/重复/ISR0；
分板G600提交/575回调消费/20补零，T607/563/36。1189原生submitted=programmed=
returned=Host collected，全部UNCONFIRMED；另17公开TX expired及1failed，与1207
闭合，不能把它们改成成功或全部计作原生UNCONFIRMED。原生RX35错误只保留raw
签名，不命名CRC/MIC/flush/空口丢包；service停止/准入拒收/UNKNOWN仍待逐帧关联。
四段实际生成first→last为2990926/2990884/2999527/3049195us；不是45秒持续PCM。

【2026-11-15纠正】两端顶层event_fence/drain/单条STOP tail checks真，不能概括为
restart checks全部真：旧tail工具的内嵌1s/320B重启检查在两端均false，原始文件
一直保留FAIL。此前57967493文字过度概括，不修改原结果；详后续复核节。最终
fault/owner_fault/native/TX/RX/associated/queue/inflight/RXused/TXPD/buffers均0，credit2。Host最高
3464/8192、overflow0，仅有限实测。原receipt boundary_safe=false保留，其全局
map依赖未通过；另报告local_resource_retirement_observed，不悄悄覆盖旧结果。

### 真正的证据缺口与独立工具缺陷

原media_update观察器再次切到AUDIOCTRL BOOT，而map/PCM/resource共同读者选PCM
BOOT，导致同一UART的selected SHA不同，旧r1输出“UART changed between reviews”。
原UART没变。修正为复用campaign_boot_epoch：仍按明确reset offset、唯一PCM+
control boot选段，并单独保留整个reset区间的故障前缀标记及raw SHA；不扩大选段
或隐藏失败。test含boot前SP error保持失败标记、typed node拒绝bool。919工具通过，
r1/r2开发测试失败保留；该Python修正不重建C固件或移用软件模型作硬件结果。

修正后的update-independent-r3所有本地phase/prefix检查及跨端phase/map pair真，
整体仍false。真正未闭合是父map witness：两端工作timeline latest8/count4/
truncated1，保存的revision仅1(固定首事件)+5/6/7/8，缺2/3/4。首8个真实事件
counter0～7/effective23120/live map相同；6个变图counter56/156/256/356/456/556、
revision2～7/effective32160/40160/48160/56160/64160/72160亦逐条literal相同。
但缺失对应approved/settled/old/new有效timeline，不满足完整reservation合法性
复核；不能因此删除严格first_parent/完整历史检查、补造transition或认为原FAIL
只是验收器误报。也没有据此证明实际持续map不同或这些缺口就是无线损失。

下一最小修复复用ws63_native_llcp_map_witness，在每次实际选中不同map时立即将
现有可信transition复制到固定容量记录，绑定parent/child/installation/事件身份、
span与结果，记录溢出/失败，资源退休后任务输出。保持原工作timeline大小和协议/
安全选择规则，不能禁用AFH、固定map、扩大PCM池/credit或改变播放准入来过关。
旧版本严格规则不变；新版本必须证明实际选中每个map及完整预留边界，记录缺失
或overflow继续FAIL。模型/SDK通过后再实板，首轮证据充分前不盲目交换角色。

全部原始capture、四回归receipt、工具重分析及SHA索引见
artifacts/ws63-audio/media-phase-hardware-review-20261114-r1/summary.json/index.json；
原receipt不改。可重现只读命令（Python3/stdlib，不烧录/复位）：

    python3 tools/ws63_audio/media_update_evidence.py artifacts/ws63-audio/control-media-phase-g301-20261114-r1
    python3 tools/ws63_audio/channel_map_evidence.py artifacts/ws63-audio/control-media-phase-g301-20261114-r1
    python3 tools/ws63_audio/event_fence_evidence.py artifacts/ws63-audio/control-media-phase-g301-20261114-r1
    python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'

这些命令应仍报告整轮FAIL/UNKNOWN；原始短测/补零/Host迟到/资源退休分别计量。
没有校准跨端时钟或逻辑分析仪本轮测量，无E2E上界；不据receiver-local时间作
端到端时延。软件536/537模型、9SDK/364同源仅ac7软件结果。本轮未覆盖MEDIA角色
交换、全参数/AUTO、STOP故障/慢sink、恢复、安全负例、历史持久化、第三方/全
普通SLE、99.9%及1h/24h/耐久。goal保持ACTIVE而非完成或暂停。


## 实际选图witness补齐（2026-11-14，软件阶段；实板待复验）

基准57967493，开始核对无活动硬件/构建、原有无关改动保留。ac7首轮FAIL与所有
UART/原判据不改。不是重做16b2c50d范围契约；当前goal仍为单对单无压缩PCM，
高stereo5ms双向加密/AUTO及M0～M5继续未完成。

仅MEDIA opt-in：每次actual native START选择不同revision/effective/map、通过原
map admission/readback-before-program检查后，立即用已有LLCP map_witness复制
snapshot+transition到原8个change记录对应的固定槽。首次仍用原独立first witness。
每个proof112B，2个owner×8槽1792B，加退休任务工作区112B，共1904B；不增加
工作timeline4项、PCM队列/credit，不改变map选择、wire、无线时隙、播放/缓存/r1
或2ms门槛。witness失败只记录真实result，不拿当前寄存器重建，也不改变协议
结果；第9次以后沿原change overflow继续明确FAIL。不是小时级完整记录方案。

新selected_parent_read要求handle/generation/installation/index，禁止IRQ输出/读出，
错误不修改调用方对象，退休后保留至slot重用。记录与实际change index关联，
包括原有parent/child/role/installation和event的remote/span。任务序列化的既有退休
出口打印SELECTED_PARENT_MAP；不在ISR printk或执行应用逻辑。ISR仅已有IRQ锁内
做bounded4+4历史查找/元数据复制，没有新任务/等待；其WCET仍未证明。

显式manifest/capture service_channel_selected_parent_version=1仅MEDIA，其他0。
旧first-parent及完整历史判据原样保留。新读者先保存旧判据结果，再要求first pin+
每个actual change proof+4项工作尾部构成完整连续revision1..latest，重复部分的
instant/old/new/approved/settled必须一致。每个实际选中revision必须批准且settled，
与相同event的selected/live读回吻合，完整half-open span处于该生效点及下一切换
点之间。每条记录的typed版本/身份/编号/顺序/shape/结果均检查，缺失或overflow
不自动降级。旧ac7没有该版本和记录，依然FAIL，不能追认其缺失transition。

最终ASan+UBSan模型640B538/538、1440B539/539、928工具通过。定向生产源模型
覆盖实际capture/保持/error/8项overflow/错误代次或安装/IRQ/slot重用，退休任务
输出；Python覆盖两角色、缺记录/重复/冲突/未批准/未settled、错误生效时刻、
完整span边界和30bit回绕，整板日志shape与声明必须一致。边界native/ROM/map
供应仍是模型，不是实板结果。

9SDK/364组件输入一致并通过，actual MEDIA两个ELF再次独立审计：真实START调用
map_witness、retired map_report→selected_parent_report→任务getter及原生产IRQ
wrapper；只按实际指令，不认字符串/decoy。首版新审计误以为直接调用osal_irq_*
而拒绝实际__wrap_osal_irq_*，已按真实生产wrapper纠正，原诊断保留。SDK构建
中旧审计结果不覆盖，另存独立selected-parent-link-r1.json。不是硬件执行证明。

静态MEDIA SRAM输入181329/RW181301B、非SRAM代码只读290229B，相对ac7增加
1904B元数据/800B代码只读；timed167625/167597/250397B、EMPTY102182/102154/
167617B不变。所选OPEN仍2880/2848B；非整机RAM/动态/栈/EM预算。实际ELF自身帧：
START208、map_witness64、getter48、retired输出192B，与真实compiler .su一致，
不是嵌套/IRQ/ROM/context峰值。共享Host8KiB/7KiB工程余量不变，本新路径尚无实板。

7默认回归烧录bin/sign/pkg及allocated ELF段/执行布局完全相同，但ELF PT_LOAD
bytes严格比较仍不同；equivalent=false保留，不借旧硬件覆盖新source路径。新
MEDIA只完成软件，不宣称已补齐实板证据。模型、SDK、raw开发失败、审计、SHA和
不可变文档副本见artifacts/ws63-audio/selected-parent-software-20261114-r1，source
commit及9固件hash另以release-binding关联。构建/主机测试本身不操作设备。

重现沿用test_host.py NEW --sanitize --temporary-build（1440加--pool-1440），
unittest discover及build_audio.py --iob-media-update原argv（见builds receipt）。
新增观察读者同原channel_map_evidence/media_update_evidence命令，不烧录/复位。
下一封存软件后先复核新MEDIA首轮，证据完整及实际资源退休后再交换角色；不因
本步修复放宽真实交付/消费、丢帧/补零/Host迟到、TX UNCONFIRMED或校准时延门槛。
STOP故障/取消/恢复、安全、发现历史持久化、普通SLE、第三方、长测及高目标继续。


## 9ad新选图witness首轮实板与STOP证据边界（2026-11-15）

范围16b2c50d不变，goal仍ACTIVE。9ad52a5c软件封存、无其他活动进程后，沿用
授权运行control-selected-parent-g301-20261114-r1（跨午夜结束，保留起始目录名）。
G301/T305各新MEDIA签名镜像仅应用分区烧录/nRESET；没有改缓存/r1/2ms/credit/
无线预算或打断其他实验。前轮整体FAIL仍保留；允许本次诊断重烧的依据单独登记
为原capture已结束且局部native/public/EEQ/队列资源退休，不升级旧boundary或质量。

本轮实际新增map观测通过：first8及6个变图真实selected/live一致，首pin1+实际
SELECTED_PARENT_MAP revision2～7+工作尾5～8形成完整1～8连续链，所有选中图的
approved/settled、完整reservation、生效边界、原生读回、相同事件身份及无overflow
均满足新显式版本。两个旧first-only检查仍false并单列保留。工作timeline仍4项且
truncated1，没有扩大或禁用自适应。仅这一轮新MEDIA角色映射的证据，不是全部
10×角色矩阵、所有模式或无线无损证明；未执行新MEDIA角色交换。

两笔actual正常phase更新及旧前缀退休专项通过：new origin44/80、through43/79，
检查时SED wire45/81与native next/tx46/82；实际正式回调第一笔两端group44，第二笔
G group81/T group80（不强行声称两端该次回调是同一帧），均为新配置实际交付。
source generation/RX epoch/cookie1不变，T新INFLIGHT1继续存在；没有停供清空后续
帧才能切换。map/event/drain/media专项true，原control整体FAIL，原receipt中tail/
validation_gate=false保持不变，boundary_safe=true只表明该轮实际资源可安全退出。

实际4段source first→last跨度2991140/2990716/3029202/3059322us，45秒是观察窗口。
1211产生/提交，1114正式有效回调=数字消费（G559/T555），84补零，正式内容错/
重复/ISR回调0；另G有1次public invalid拒收，不能被bad0掩盖。1191原生接受/退休/
Host回收全部UNCONFIRMED，20公开TX expired，failed0。63原生RX错误保留raw名称。
两板最终native/TX/RX/关联/队列/inflight/RXused/TXPD/buffer均0、credit2，Host
有限峰G3636/T3464B、overflow0，不是所有IRQ/ROM/异常/安全路径上界或校准E2E。

STOP真实尾帧16/16按原绝对播放轴消费，正常策略无尾取消/过期，首STOP保持通道、
再START，最终RELEASE。这里仅报告实际尾记录及有界正式CRC见证，不将旧重启
观察器失败改成通过。对原ac7的tail-independent-r1重新只读核对，内嵌advertised/
time_bounds/two_owned_time_windows/callback_witnesses_v2四项两端本来就false：
stop_tail_evidence.campaign将1s/320B固定夹具用于3s/1440B。57967493曾只看顶层
board checks而写“restart全真”，该文字错误在上节明确纠正；原FAIL/UART/SHA/
summary文件不覆盖。不能再将那个顶层局部checks作为整个嵌套验收通过。

本轮复用已有pcm_restart_evidence.py --timed-native-build（不是新写验收器），按
冻结manifest的48k24mono1440B/10ms/实际source窗口独立复核。两端selected PCM
CRC见证及有界时间窗口有效；T305专项true，G301仍false，唯一剩余检查为
native_queue：RX_NATIVE queued=delivered=571，而released=575。

本机源码直接证据：platform/ws63_native_iob.c receive_descriptor()的released是
已释放RXPD描述符计数；rx_paused分支先free descriptor、released++而不入队。
该轮G的RX_DRAIN_NATIVE blocked_descriptors=4、discarded_copies=0，invalid/
stale/overflow=0，故575-571=4；T released=queued=555且blocked0。这解释当前
计数差，不能将released称固定副本回收数，也不能未经新版本边界测试就把旧
native_queue=false改成true。后续应将RXPD与固定副本的所有权账本分开，覆盖
STOP阻止入队、取消copy、无效/隔离PD、队列满及未知分支；未知保留FAIL/UNKNOWN。
现阶段不因该解释而宣布资源验收完成或已修复全部STOP/恢复。

1211→1114的97差额仅汇总分类：20发送过期、65原生TX接受到对端RX入队前UNKNOWN、
4服务STOP、5Host准入失败、2周期取消、1public invalid。该计数闭合不是逐帧映射，
84补零也尚未逐次结案；UNKNOWN不命名为空口丢失，raw错误不命名CRC/MIC/flush。
不凭两次不同环境短测数值比较推断新元数据使质量改善/恶化。未测外部LA或校准
两端时钟，receiver-local期限偏差不是E2E；高stereo5ms/≤30ms、99.9%、安全负例/
恢复/普通SLE/发现历史持久化/第三方/长测仍未通过。

独立输出/固件/hash/flash/UART/原FAIL及纠正说明封存在
artifacts/ws63-audio/selected-parent-hardware-review-20261115-r1/summary.json/index.json。
新typed重分析的输入选段与raw SHA另存capture/timed-independent-r1，命令清单可重现：

    python3 tools/ws63_audio/channel_map_evidence.py artifacts/ws63-audio/control-selected-parent-g301-20261114-r1
    python3 tools/ws63_audio/media_update_evidence.py artifacts/ws63-audio/control-selected-parent-g301-20261114-r1
    python3 tools/ws63_audio/stop_tail_evidence.py artifacts/ws63-audio/control-selected-parent-g301-20261114-r1
    python3 tools/ws63_audio/pcm_restart_evidence.py SELECTED_UART --expected-cycles 2 --timed-native-build BUILD/manifest.json --node 1

均为只读；raw control和旧tail仍FAIL，G typed ledger仍FAIL。source固件9ad52a5c，
软件538/539模型、928工具、9SDK不重复当硬件证明。下一在此安全边界补STOP格式
观测与描述符/副本独立退休契约/测试，再完成角色交换和最新320B回归；不绕过
当前失败开启长测或AUTO。全部M0～M5及高目标保持未完成。


2026-11-15 后续STOP／RXPD与副本退休软件：新增实际RX_CUSTODY版本1和高格式
STOP观测版本3，旧FAIL不改。538/539模型、940工具、9SDK软件通过；144B元数据，
无PCM队列/credit/时隙变化，尚无新实板。精确定义、各分账和复现命令见
[rx-custody.md](rx-custody.md)，不以该软件小里程碑关闭goal或放宽任何M0～M5要求。


## 2026-11-15 退休后继续交付的见证边界（goal ACTIVE）

b427d434 的新轮 MEDIA G305/T301 保留原 control/phase FAIL；不继续盲跑相反角色。
`control-rebuffer-wake-media-g305-20261115-r1/update-independent-r1.json` 中 G 第二笔
completed_us=4206482，radio_us=4205424（倒退1058us）；formal_us=4204076。
第一笔 G 和第一笔 T 的 formal 也早于 completed。实际安装/readback/map/旧前缀退休
和STOP尾帧专项通过不能代替“退休后正式回调”的证据。源码直接机制：poll入口的
now 被用于较晚的 radio_us；update_finished 未清除已有 formal_valid，新group的
历史回调可通过origin检查。这不证明RF或原生安装失败，也不能删掉原时序检查。
三轮原始证据及独立计数封存 rebuffer-wake-hardware-20261115-r1/index.json（144项）；
selected320两角色794正式=消费、0补零、36/36尾帧；MEDIA1169正式=消费、26补零、
16/16尾帧，均原control FAIL。源各约1s/3s，45s只是观察窗；非质量/校准E2E或
真实radio恢复→STOP验收。MEDIA G301未执行；不得写成两角色新phase通过。

修复只影响默认关闭的EMPTY/MEDIA phase试验owner：progress/readback后重读TCXO，
重查原绝对deadline，禁止入口时间倒记；超时不延长。MEDIA在commit/take及native
valid baseline后清除旧formal标志，记录barrier_us。必须等随后真实任务消费者返回、
代次/epoch一致且完整group>=新origin，才发表continuation。清标志还区分同1us内的
先后调用，不能只比较时间。tx_after/rx_after仍是退休时快照，不改称新callback时刻。
不改标准0x25/26、PCM内容、播放轴、r1/2ms、缓存、credit或无线几何，也不增加队列。

新构建/捕获显式 iob_media_retirement_version=1，MEDIA_PREFIX version=2增加
barrier_us；要求 completed<=barrier<=formal<=radio、原valid增长/holds0/实际readback/
map/前缀/双边wire条件同时成立。旧version0观察器路径及旧FAIL保留，不给旧firmware
补新字段或追认“退休后交付”。未知版本、bool伪整数、双端版本不同或记录缺失拒绝。

模型分别覆盖退休前真实借用slot返回、新回调前必须等待、同us先后、progress内部耗时、
过期readback不能续预算、时钟倒退、两角色/两笔更新和原取消路径。原时序模型不能
复现的第一尝试（538通过）同样保留，不冒充red；新clock-red EMPTY真实owner失败
于radio_us>=completed_us，新stale-red MEDIA失败于旧见证仍有效。所有均为native/
consumer边界受控的主机模型，不是硬件协商。软件目录 phase-retirement-software-
20261115-r1将列出最终模型、四个受影响SDK、栈/静态内存及原始开发失败。
当前安全重连还缺下游HCI/Controller/internal event完整producer fence，见
security-command-queue.txt；不解除secure+recovery保护。全参数/AUTO、M0～M5、
高stereo5ms/校准低时延、安全负例/普通SLE/发现历史/长测均继续未完成。


### 后续边界纠正：Host-return 不等于 application-return

c3c8e641 的时间刷新/退休屏障软件有效，但上节“随后真实任务消费者”表述过强。
新源码复核：ws63_service_channel.update_receive 调用的实际 consumer 是
app/audio_session_backend.c::received，它先 audio_backend_receive，再有条件执行
session_rx_task_dispatch。准入可拒绝，或polling/活动操作/安全/peer STOP可使正式
派发延后；返回本身不能证明同一帧应用callback已执行。这一静态缺口是原有hook
就存在的问题。c3空ISO两角色实际map/安装/退休通过，原control FAIL保留；MEDIA
在下一安全边界、任何烧录前HOLD，未执行。不能将其旧formal_us解释成已证明的
应用返回，也不修改b427/ecb原始结果或追认旧记录的新保证。

新候选复用core既有RX槽：audio_backend_rx_returned只读扫描固定12槽，要求真实
state2（rx_poll在已注册应用callback返回后发布），核对generation/id、sequence和
绝对软件完整时间/映射代次等身份。仅入队、尚在callback借用、STOP取消、已消费、
旧代次均不能授予见证；不保存新历史、不新增PCM/元数据池。消费者不在当前周期
借用窗口内完成时可以继续等待/超时，不能用总计数或邻近16bit序号猜成功。
只有当前实际periodic借用slot的full group与该core返回身份同时成立，hook才保留
formal记录。完整group仍来自原owner，不从PCM字节或16bit序号展开。

formal_us是返回见证查询后的本地上界时刻，不是准确callback入口/返回时刻，也
不是sink消费或端到端延迟。新iob_media_retirement_version=2 / PREFIX version3
具有此返回检查，build linked-call审计要求真实getter调用；version0/1保留各自旧
判据但application_return_witness=false，不获得新的保证。实际应用内容正确/消费
仍由独立正式端点工具验收。缓存/r1/2ms/credit/时隙及原绝对deadline保持。

模型分开：真实core执行应用callback，验证入队/借用BUSY→返回OK→消费/取消拒绝、
序号回绕/代次/ISR/错完成时间/映射身份及只读性；MEDIA有限driver的消费者仍是
明确受控边界，补入队不能触发witness。旧c3 Host hook在新模型red复现，初版模型
缺ISR stub及旧代次预期错误的开发失败保留，不归为硬件失败。软件、三构建及SHA
另见phase-app-return-software-20261115-r1；未烧录前不宣称此修复实板通过。

该返回见证候选源码提交171c43851d52af72e603564d565f5a032964f74a：538/539双池
ASan+UBSan、947工具、两MEDIA及一默认selected320对照SDK通过。MEDIA组件静态
输入183713B/RW183685B、代码只读294259B；较c3不增静态对象。getter32、hook48、
poll64B自身帧，OPEN选定路径2880B，均非整机/IRQ/安全异常的完整峰值保证。
默认node1刷写bin/sign/pkg相同且未链接getter，但严格ELF/PT_LOAD等价false保留；
不据此升级旧实板为新路径通过。主机模型、构建、默认镜像比较和实板各自报告。

最终软件索引为 phase-app-return-software-20261115-r1/index-r2.json（3853项），
release-binding-r2.json绑定171c4385与固件hash。r1把尚在写入的review驱动stdout按
空文件列入索引，首轮在任何设备操作前被校验拒绝；原索引/原binding/拒绝日志保留。
r2只冻结驱动退出后的终态日志hash，源码/测试/固件未改，其余3852项相同；不是
放宽校验。c3两轮EMPTY原始UART/实际安装/map/退休封存phase-retirement-empty-
hardware-20261115-r1/index.json（98项）；MEDIA-HOLD亦有记录，不伪称已执行。


### 171c4385 两角色新实板结果（有限专项，不关闭goal）

control-phase-app-return-media-g305/g301-20261115-r1：两个方向各两笔更新都满足
已退休屏障→匹配core应用返回→新观察完成，retirement2/prefix3真实编译路径、原生
实际安装/readback/map、原origin/代次/cookie及后续供给仍一致。两端formal_group
可以不同；各自用真实借用slot归属和core timed身份，不按邻近16bit序号凑配对。
八个本地barrier到返回见证上界6.723～17.042ms，见证到radio观测0.129～3.075ms，
仅本地等待/上界分布，不是精确应用时间、物理r1、空口或E2E时延，更不是WCET。

2411提交；2377 native退休UNCONFIRMED+29公开过期+5failed=2411，不假称对端收到
即TX已ACK。2334正式回调=数字消费、bad/duplicate/ISR0；50补零和7raw错误单列，
UNKNOWN/差额不能命名CRC/MIC/flush或统一归为空口丢失，也没有逐次归因完成声明。
32/32 eligible尾帧按原绝对轴消费，expire/cancel0；原STOP两种本地策略/标准语义不变。
RXPD2370 offered=freed，copy2358 copied=retired，另12blocked，所有最终池/借用/
队列/EEQ/credit安全退休。两份原control总FAIL仍保留，专项通过不覆盖质量门槛。

源的8段first→last为2990005～3059411us，first→source_closed为3000033～3077087us；
各capture45s只是观察窗。Host峰3464/8192B
是有限实测，不包含全部IRQ/ROM/安全/异常上界。没有LA/跨板校准E2E或真实radio
恢复→STOP测试；不是48k24stereo5ms、全参数、AUTO、安全负例、全普通SLE或长测。

复现（只读独立分析，不烧录/复位）：
    python3 tools/ws63_audio/media_update_evidence.py artifacts/ws63-audio/control-phase-app-return-media-g305-20261115-r1
    python3 tools/ws63_audio/media_update_evidence.py artifacts/ws63-audio/control-phase-app-return-media-g301-20261115-r1
另复用channel_map_evidence.py、event_fence_evidence.py、stop_tail_evidence.py及
 tx_drain_evidence.py --stop-once --stop-scope-v2；各精确命令在receipt保存。
flash/control原始驱动明确会烧录应用分区/nRESET，完整argv和已核对SHA封存capture。
原始及独立汇总：phase-app-return-hardware-20261115-r1/summary.json/index.json，
100项输入SHA通过；release-binding另记源码171c4385和本说明后续本地提交号。

下一仍按范围16b2的数字PCM优先级：STOP负面/超时/慢sink/远端故障、恢复和安全
producer fence，正常全参数更新/自动初选/运行切换、通用发现和历史设备持久化、
单向实际consumer，以及全M0～M5质量/校准时延/普通SLE/第三方/长测。未知保持未完成。


### 2026-11-16：参数标签准入必须匹配当前实际安装能力

承接b300ef41，先复核既有实现：171c4385已在两角色MEDIA执行正常0x25/0x26，
包含实际安装/readback、old EEQ、map/prefix退休及core应用返回见证。不能再把它
列为“仅编码/未执行”。但它保持周期、PCM、PHY、槽形不变，只改变相位；这不等于
完整参数更新或AUTO。原2334有效消费/50补零、全部总FAIL与UNCONFIRMED结果保留。

新实际C反例：仅将first_max_time和event_interval各增加1个125us槽，旧服务
parameter_validate在通用native预览通过后仍发布0x23标签；当前install_shape却只
允许除instant外完全相同的56B参数。这是配置接受与执行边界不一致，不是容量暂缺。
red使用实际service C，native translation/transport明确为夹具，日志显示
published=1/sends从2变3；不是两板或标准非法参数证明。原red和一次新测试误把
异步负面结果当成立即可take的开发失败均留在artifacts，不修改生产异步契约。

当前修复：core/audio_iob_update.c::audio_iob_update_phase_match为唯一、无副作用的
当前phase-only范围判据。canonical ESTABLISH56B中仅新instant的bytes2..5可变，
其余全部比较；tag/非IND字段不伪装为安装字段。service在接受/发布参数标签之前
调用，native安装器再次调用；未知形状明确UNSUPPORTED，而map pending等真实
运行期条件继续单独BUSY。当前旧wire还须完整编码后等于owner冻结accepted缓存，
包含旧instant，变化返回STALE；不能因为candidate忽略新instant而丢失旧事务身份。
原parent、security epoch、资源、map、最后旧组/新组时刻与退休复核均保留。
本次不改无线时隙、r1、2ms门槛、缓存、credit、PCM内容或正式应用判据。

这是消除错误接受的当前实现边界，**不是永久缩小全参数/AUTO目标**。协议合法、
本机当前支持、运行资源可用及实际安装完成仍为四层。默认无参数诊断的320B不增
能力声明；不将UNSUPPORTED重命名为标准非法，也不把新负面模型写成运行切换通过。

后续完整几何更新已有可追踪的原厂入口，不以“预编译”停止推进：
audit_iob_abi.py --schedule-future-only新增独立geometry_path证据。绑定本机
libbgtp.a SHA017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f、
ROM SHA22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db，
旧97ed secure320 ELF仅用于可复现原生符号/指令提取，不冒称新固件执行。
- 已有with-instant4word路径只带task/period/tick/event+fine，不带两个duration。
- evt_task_comm_task_update→evt_sched_update_task先实际list_locate/es_check_param，
  后调用ROM es_update_elt_by_param并es_dur_compute；wrapper失败返回-1。
- ROM0x139DD4..0x139E24：参数+8/+12/+16/+20分别写primary configuration
  +4/+8/+12/+16；0x139CEC检查+12/+16非零。字段是此版本静态见证，不套参考芯片。
- 原archive create_es_task单独提取，避免把同名音频wrapper当成原厂constructor。
- 此API立即生效；完整参数初始化/priority、duration重算与日志代价、旧EEQ/新START
  排斥、父map/安全/租约、nonce/cursor及radio字段更新均尚未闭合。安全生效点
  safe_at_effective_event_proven=false，不将这些偏移直接用于生产私写。

下一在原selector/installer/period owner中补正常协商目标的完整更新事务、原生
调用与readback，保持唯一owner和失败资源义务，再将同一业务预算接回AUTO。
不能仅放宽本判据或改本地r1冒充通用切换。Hi3322/3372完整封装/预算契约、头部
生成未知、SINGLE_SDU分片边界及高stereo低时延目标继续独立推进，M0～M5 ACTIVE。

本候选软件终态：789/789（640B）与790/790（1440B真实池）ASan+UBSan通过；
LeakSanitizer按已有ptrace限制关闭，不声明泄漏全面证明。1166工具测试通过。
六个SDK为secure320/EMPTY/MEDIA各node1/2，404组件输入逐项与两模型/当前源相同。
EMPTY/MEDIA ELF中parameter_validate和install_shape确实调用同一个phase_match，
保留真实原生安装链，不用名称出现代替call边。所选自身帧分别176/80/80B，
install_validate32B；不机械相加顺序预览和运行期安装，也不当成全部栈峰值。
默认secure320静态SRAM输入111409B（可写111381B）、OPEN选定2864B；
EMPTY102646B（可写102618B）、OPEN2848B；MEDIA185920B（可写185892B）、OPEN2880B。
这些不含厂商全栈、动态峰值、任务栈/IRQ/EM，不与旧171配置直接作增量归因。
默认secure320两节点bin/sign与已实板97ed完全相同，元数据/ELF分别保存，不能
将这次软件审计说成重新执行了默认硬件。软件胶囊update-scope-software-20261116-r1
保存red/初次异步测试失败/最终模型/构建/ABI/栈/精确SHA及复现命令；源码提交号
由提交后release-binding绑定。新候选尚未运行两板，下一固定EMPTY→MEDIA每种
两角色各一次，前轮资源/首事件map/更新门禁不通过则停止后续设备操作，无选择性
重试；MEDIA为既有隔离mono1440B/10ms，不能替代320B或高stereo5ms目标。

### 94a7c932 固定四轮实板终态：专项通过，PCM质量未通过

update-scope硬件计划在首轮前冻结：EMPTY G301/T305、EMPTY G305/T301、MEDIA
G301/T305、MEDIA G305/T301，各一次，无额外重试。四轮均正常STOP/RELEASE并通过
首事件/运行map、native事件/资源安全退休以及各自phase安装观察。每板两笔更新，
共16条本地applied记录；EMPTY和MEDIA各8条，不把两端记录算成16次独立双端事务。
MEDIA还通过现有逐帧core application-return见证、fresh parent/child及HCI事件/
crypto message/epoch/task-heap/ECC的限定观察。不是完整安全、恢复或第三方互通。
当前最终设备是G305/node1、T301/node2的94a7MEDIA固件，已正常释放，无活动实验。

原四份control总FAIL不改，专项pass绝不等于PCM达标。MEDIA仍是既有隔离
1440B/10ms加密单声道配置，不代替320B/10ms基线，也不是高stereo5ms目标。
两轮合计：2410提交=2137原生安全退休UNCONFIRMED+265公开过期+8失败；不把
归还credit当作空口ACK。2041正式内容正确回调=2041数字消费，bad/duplicate/ISR0。
333补零、24原生错误分别保留，不能据总计将每次补零归为空口丢失，尚未逐帧关联。
29/29 eligible STOP尾帧沿原绝对轴消费，expire/cancel0；RXPD2114 offered=freed，
2103副本=retired，另11blocked，全部最终借用/队列/池/credit门禁安全。

逐板（G/T为无线角色，不替换应用角色）：
- G301：600提交，555有效消费/33补零；483UNCONFIRMED/115expired/2failed，raw RX错误10。
- T305：602提交，471有效消费/124补零；597UNCONFIRMED/5expired，raw RX错误6。
- G305：600提交，562有效消费/32补零；460UNCONFIRMED/136expired/4failed，raw RX错误5。
- T301：608提交，453有效消费/144补零；597UNCONFIRMED/9expired/2failed，raw RX错误3。
G角色公开过期115/136、T角色5/9是继续排查持续供给/控制停顿的角色相关线索，
不是新predicate、无线错误或某块板的根因证明。与旧171不是单因素A/B；不能将
差额自动归因本次修复，也不能用本专项通过掩盖显著的持续PCM质量问题。

8段实际源first→last为2989927～3059640us，first→source_closed为
3000102～3077219us；45s仅观察窗。有限Host栈峰4052/8192B，低于当前7KiB工程
门槛，不是全异常/加密/ROM/IRQ峰值上界。没有LA或校准跨板E2E，本次正式回调
内容与本地sink消费不能证明端到端30ms/100ms、99.9%或长期稳定性。

原始固件/命令/精确SHA由软件index及release-binding绑定；四轮UART、选定启动、
独立安装/map/事件/尾帧/安全观察和资源账封存：
artifacts/ws63-audio/update-scope-hardware-20261116-r1/index.json（214项），
SHA f8f05c046457326c680781e5058918fc90ae03d14b200078318582e6939c0b45。
summary.json保留逐板/逐源/逐更新身份和时间，不仅汇总。归档器首轮混用相对和
绝对路径导致索引前拒绝，原driver/失败日志保留；修复仅统一路径，同一summary
逐字节一致后核验214SHA，未重复设备操作、未改UART或任何判据。

只读复现（不烧录/复位；完整flash/nRESET命令已在各receipt/campaign保存）：
 python3 tools/ws63_audio/empty_update_evidence.py artifacts/ws63-audio/control-update-scope-update-empty-g301-20261116-r1
 python3 tools/ws63_audio/empty_update_evidence.py artifacts/ws63-audio/control-update-scope-update-empty-g305-20261116-r1
 python3 tools/ws63_audio/media_update_evidence.py artifacts/ws63-audio/control-update-scope-media-g301-20261116-r1
 python3 tools/ws63_audio/media_update_evidence.py artifacts/ws63-audio/control-update-scope-media-g305-20261116-r1
 python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/update-scope-hardware-20261116-r1/index.json

当前修复只关闭“支持范围错误接受”，不关闭完整geometry/PHY/period安装与AUTO。
后续仍应复用原业务预算和native owner，补即时full API的安全生效事务及实际读回，
同时独立追踪本轮G供给过期、UNKNOWN/补零/Host迟到；不改r1/cache/credit兜底。
安全恢复producer fence、封装头生成/物理开销、单向服务、发现/绑定持久化、
普通SLE完整回归/第三方、高目标和M5全部原门槛继续未完成，goal保持ACTIVE。

## 2026-11-17：原始参数捕获与立即 geometry API（源码842084e4）

这是正常0x25/0x26全几何生效事务的一个软件接入步骤。已有phase-only安装、读回和
有限硬件结果保持原范围；本次没有重新把它们列为缺失，也没有启用全几何/AUTO。
设备仍为source34568ba0 G305/T301正常STOP/RELEASE后空闲，E310 RX2仍接309。

核对固定库发现，原IOB构造器不是仅传period/duration的六个word，而是完整36B参数。
`evt_task_comm_task_start/update`属于`evt_task_fsm.c.obj`；full update通过
`evt_sched_update_task`调用ROM检查及写入，立即改变主配置。它与已有future tuple的
四word入口不同，不含一个可直接当作安全生效边界的未来事件安装保证。

固定WS63版本的实际字段（不是标准线上格式，也不是跨芯片公开ABI）：

| 参数偏移 | 原构造器来源／行为 | 本适配责任 |
|---|---|---|
| 0 | env+0 native task id | 原样保留及身份复核 |
| 4 | prepared native参数+80 anchor | 原样保留；full更新不据此重置游标 |
| 8 | env+100，125us ticks | 唯一请求修改的周期字段 |
| 12／16 | env+108／+104乘125，us | 独立命名、独立请求与读回，不猜相等 |
| 20／24 | 构造器清零的raw word／halfword | 保留实际捕获值并复核当前配置 |
| 26 | prepared native参数+84 fine | 原样保留，不发明未来生效时刻 |
| 28／29／30／31 | 0x83／角色相关flag／EE2／priority5 | 保留、版本核对；0x83不是同步头帧格式 |
| 32..35 | 原构造器清零的raw flags | 原样保留，不从邻接RAM重建 |

封装不借用PCM缓冲：原构造器的栈上36B参数 → 唯一已拥有IOB binding的固定36B副本
及seen状态 → 当前Host租约只读getter → 栈上工作副本（只换8/12/16） → 原厂full API
→ ROM主配置 → 独立实际读回。原音频DATA/头/MIC/TXPD契约没有变化。

实际实现：`platform/ws63_native_iob_config.c`在原厂task_start入口有界捕获，恢复IRQ后
以相同参数及原厂返回值转发；非本组件任务不建立新owner。重复／不合版本的捕获只让
getter拒绝，不更改启动结果。getter要求当前租约、owner、generation/installation/
sequence、存活及输出不重叠，失败不写输出。overlay只在normal LLCP+native_config启用
该捕获；legacy诊断入口仍保持原函数。最终四SDK均检查实际constructor→ROM redirect
→capture→原始start→ES insert及不递归边，不能只凭strong symbol存在下结论。

`platform/ws63_native_scheduler.c::ws63_native_schedule_geometry`是PRIVATE IMMEDIATE
原语：检查旧快照、pending、template/raw flags、时钟期限；在IRQ排斥下调用两次有界
内部guard并重新读取。只替换period、duration8、duration12；原厂API返回后必须核对
实际主几何、cursor、owner及输入未被改写。原厂会重置自己的优先级aging，不能用旧
aging值当不可变字段。调用前拒绝没有原厂写入；一旦调用，retained=1，即使RESOURCE/
DATA/STATE/TIMEOUT也不能盲目回滚、释放或重复安装。没有加public成功能力。
当前125us时长对齐、非零/不超过period及2s deadline horizon属于适配器策略，不是对
星闪标准或全部硬件模式的通用限制。guard必须由内部真实owner提供，不能执行应用逻辑。

仍缺的是：正常协议接受事务 → 有效时刻的old EEQ/new START排斥与真实双方向预留 →
full API → Controller/SED/nonce/Host/source/sink统一读回及旧资源退休。该原语不会凭空
创建这个屏障；不能在ISR里直接调用它并把寄存器改变当作正常未来更新。原生duration
重算、任务表遍历和IRQ/WCET仍有未知项。本次没有注册到normal installer/radio planner，
普通SDK的full geometry函数及template getter仍被GC；仅原始参数捕获hook进入候选。

验证及可复现证据：

- HOST最终`geometry-native-models-20261117-r6`1061/1061、
  `geometry-native-1440-models-20261117-r2`1062/1062，ASan+UBSan；424组件源相同。
  覆盖fresh/pending/alias/context、输入及guard变化、原厂错误、后置读回、取消/超时
  后保留责任；捕获getter的stale/输出不变、异常捕获、原始转发和非owner回退。
- 工具1241项；`test_native_schedule_contract.py`对原始参数、执行路径、每个ROM写入、
  重复/缺失写入及调用后资源责任做独立反例。不可仅以fixture status=1判通过。
- `geometry-native-qemu-20261117-r9`固定18例（两种G/T×9种正常/故障）：实际scheduler C、
  原厂构造器/start/update、evt_sched_update_task及ROM 0x139CEC/0x139DD4的原字节被执行。
  保存构造参数、调用参数、9处ROM CFG store与前后72B配置。只做链接重定位，原厂执行
  section字节未改；ROM地址及固定补丁目标保持。ilp32f严格ABI不关闭。
- 此最小QEMU组合中，ES插入/列表、TCXO、IRQ/调用方屏障、priority查询/表及es_dur_compute
  明确是夹具；其延迟/破坏也是注入，不是原厂真实耗时或算法。capture binding wrapper
  由HOST和SDK实际调用边单独验证，不能说整个原生config/create在QEMU执行。没有调制器、
  加密器、射频、真实未来事件或端到端PCM成功证明。
- 四个`build-geometry-native-{secure320-node1,secure320-node2,timed1440-node1,
  plain-restart-node1}-20261117-r1`构建及manifest校验通过。222生产输入与842084e4完全
  一致；SDK中的`test_native_config.c`是测试继续完善前的快照，其差异单列，不能声称
  全部424源逐字节一致。四SDK未烧录，不拿34568实板结果算本版通过。
- 现有direct-SDU/window/pair三组共92条原厂TX/RX软件组合的9个实际执行C输入全部相同，
  只做哈希复核并复用，未重复执行。它们仍不证明标准封装头的硅片生成者或板端BODY。

中间失败原样保留：HOST入口命名shadow、pending夹具无效、测试变量同名；后加捕获
测试未释放租约，后续用例被正确拒绝（修正测试释放，不放宽生产退休）。QEMU链接脚本、
重复符号/错误soft-float incbin、固定helper被GC、沙箱Unix socket、断点继续/关闭句柄及
捕获后故意改priority的独立校验错位分别保留；没有把这些重命名为硬件FAIL/通过。

只读／纯软件复现（在工程根目录；不烧录、不复位）：

```sh
python3 tools/ws63_audio/test_host.py <新目录> --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py <另一新目录> --sanitize --pool-1440 --temporary-build
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/native_schedule_contract.py <新QEMU目录> --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 --probe-dir artifacts/ws63-sle-registers-research-20261028/qemu/worktree/scripts
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/geometry-native-software-20261117-r1/index.json
```

完整编译/链接/构建命令、库/ROM/固件SHA及初始3b089d13工作树身份在上述原始目录和
`geometry-native-software-20261117-r1`索引／release-binding。原库PIN仍为017a773c…c7f，
ROM PIN仍为22d92fbb…f39db；完整值保存在inputs.json。本提交只关闭“猜全量参数”接口
缺口，不关闭正式封装、线上SDU身份、几何安全生效、AUTO或任何M0～M5硬件门槛。

最终封存：`geometry-native-software-20261117-r1/index.json`共11520项逐项SHA核对通过，
index SHA-256 `750da3bbb37653c1146bdda08242ce7aa7f0eb836901c8842d14a7d602e40e69`。
源码提交完整身份`842084e4b0a64937e65a1c0fa31e2dabfe8b4f20`；以下是候选sign.bin的
SHA-256（未烧录）。完整ELF/map/源码哈希在同目录release-binding及各build manifest。

| SDK候选（20261117-r1） | ws63-audio-sign.bin SHA-256 |
|---|---|
| geometry-native-secure320-node1 | f682bef3e401813369f3137bc39045e511ca9ba8867eb75638b98ee5d65e9816 |
| geometry-native-secure320-node2 | 5bdb1098a4851fe76dc13ba3dd8d1fdebbf9f978df8ad12dac703197c297dc8a |
| geometry-native-timed1440-node1 | ec6cb9c35fbbc94e75789275b3c223177deea06fd424baaf592f68ca3f049e42 |
| geometry-native-plain-restart-node1 | 7168e944972a0bab8a978ed83eafda19d478f892794c5a7ab1951e50598354e8 |

## 2026-11-17：关闭 full API 的共享重算夹具缺口（源码f4d6b202）

在842084e4的private立即原语之后继续核查，未接入normal installer或改设备。新工具
复用同一RSP、链接布局和原始对象；显式`--duration-mode rom`现可执行原始
`es_dur_compute`及原厂共存消费者，原18例默认夹具模式保留。

真实WS63固定库/ROM调用链是：

```text
evt_task_comm_task_update → evt_sched_update_task
  → es_check_param / es_update_elt_by_param（本任务主配置）
  → es_dur_compute@0x139AFA
     → 原ROM初始化/共享任务表遍历/限值算术
     → es_dur_params@0x1827CC（12B共享状态）
     → coex_if_btstate_set@0x14CA60
        → 原厂get/set BLE/GLE状态处理器
        → coex_adapter_st_get/set（本组合的缓存/硬件边界夹具）
```

`es_dur_compute`并非“给两个本任务duration字段再赋值”。原始指令遍历`g_es_env+32`
链表，读取任务+4所指env的type，以及+8所指配置的period/duration。初始化共享12B，
分别计数type0x47和0x82，记录短周期条件及max，再按分支更新两个共享halfword；type
0x48还触发另一组clamp。查到ELF原始符号名`es_dur_params`，不是自行猜名的新硬件寄存器。
在执行的原ROM片段中未见写回其他任务配置；实际矩阵也检查三个模型条目的72B配置
前后不变，且对原始执行期间非栈、非预期共享/观察区写入独立报错。这是所执行路径
证据，不替代异常内存破坏、所有native类型、完整调度器或RF证明。

原始ROM的两次调用入口寄存器为`a0=15/a1=n47`和`a0=25/a1=n82`，`a2=1`只作为原始
寄存器保存。原厂消费者实际使用state/count，不能把a2自行命名为第三个API参数。
此次还执行原厂coex getter/setter和各类型处理器，验证在模型状态已正确时，更新期
虽然再次进入消费者，底层缓存并没有再写。适配器、日志、真实硬件/跨核通知仍是明确
夹具，不能据此声称Wi-Fi共存通过或调用全程无等待。

固定矩阵为6种操作（正常、capture失配、guard前拒绝、native查找失败、guard后失败、
输入后变）×2种G/T×10种共享任务场景，共120例。每例先用旧模型任务表执行原ROM
prime，再执行真正的C更新；prime属于显式fixture准备，不声称完整原ES插入已执行。
共180次原ROM重算、360次原厂coex消费者；调用后失败仍按原责任retained=1。

部分共享状态结果（是原始整数值，不附会为协议deadline、播放缓存或通用us单位）：

| 模型场景 | es_dur_params[0..1] | [6..7] | n47/n82 |
|---|---:|---:|---:|
| 仅现有0x83条目，period160→80 | 22500→22500 | 1755→1755 | 0/0 |
| 增加type0x82、period80条目 | 22500 | 1755 | 0/1 |
| type0x47、period16、duration2000 | 7500 | 1755 | 1/0 |
| type0x48条目 | 1250 | 1130 | 0/0 |
| 两个0x47短周期条目，聚合min/max | 3750 | 1755 | 2/0 |
| 0x83本任务period160→16、duration1250/1875 | 22500→7500 | 1755→1755 | 0/0 |

还覆盖原始period24/25分支边界、clamp fallback、混合类型及逐次重复clamp。这里所有
额外任务都由软件构造，没有执行真实ACB建链；不能把type0x82样本称为实测父连接。
period16等也不是支持的音频配置：无SDU业务、空口或正常协商，不添加到能力声明。
共同coex算法中的period/625运算不能直接解释为所有EE类型统一时间单位或应用预算。

新实际执行：`geometry-duration-rom-20261117-r6`120/120；
默认入口回归`geometry-duration-fixture-20261117-r1`18/18；工具1246项通过。独立校验
要求每一条原始共享store的PC/offset/width/value（含中间计数/重复clamp），不是仅验
最终12B或fixture PASS。要求prime/update分开、原coex消费者真正进入、adapter前后状态
及其他任务配置不变；curated detector夹具有原case/result SHA，不算新硬件证据。

本轮222个生产输入与842084e4逐字节相同。既有1061/1062 HOST及四SDK仅复核执行输入
后复用，**本轮未重跑HOST、未新构建SDK**；唯一组件源变化为不参与HOST CMake/板端的
RV32组合fixture。无生产RAM/任务/池/credit增量，无设备/RF/烧录/复位。全control旧FAIL、
TX UNCONFIRMED、正式交付/消费、补零和M0～M5门槛保持原义。

对下一步的实际约束：full API不能按“只改本任务三个word”审查，正常生效事务应覆盖
共享任务表/预算/coex身份及真实old-EEQ/new-START屏障。此次证明部分副作用机制，尚未
证明真实coex_adapter行为、Host时延/IRQ上界、原生事件预留或完整原子安装；不因此启用
AUTO、标准BODY或修改r1/cache/credit。头生成/剥离责任与正式线上SDU身份仍独立推进。

复现（纯软件，在工程根目录）：

```sh
python3 tools/ws63_audio/native_schedule_contract.py <新目录> --duration-mode rom --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 --probe-dir artifacts/ws63-sle-registers-research-20261028/qemu/worktree/scripts
PYTHONPATH=tools/ws63_audio python3 -m unittest test_native_schedule_contract
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/geometry-duration-software-20261117-r1/index.json
```

原库/ROM仍为017a773c…c7f／22d92fbb…f39db固定版本，完整SHA、每个原始执行section、
共享地址、ELF/输入/源码及重现命令见inputs/commands/release-binding。早期GC绝对状态、
移除夹具后仍读其计数器的失败保留；r3仅ROM+coex记录、r4有prime、r5/r6原厂coex消费
者的阶段分别保存，不将旧阶段写成执行了新消费者。设备保持34568 G305/T301空闲。

最终仅修正fixture注释和工具帮助中的旧“coex仅记录”描述；与r6执行快照相比，RV32
预处理输入及去模块docstring的工具AST逐字节等价（review中的comment-only-equivalence）。
没有据注释修正重复宣称新测试或构建；执行源码仍按f4d6b202及各冻结快照追溯。

最终索引`geometry-duration-software-20261117-r1/index.json`：5036项SHA核对通过；
SHA-256 `7a880f93adb458ea9909a1c90fc39e01c64a0dce84ef7dfcf54fc35d1ef6186c`。执行源码提交`f4d6b202f7ca7614967f7f0ee3470ea139897819`；
隔离ROM组合contract.elf SHA-256 `632674bdc38315365fea096857ee83195dedc6d92813d48d02dbb51303536d4e`。
该ELF禁止烧录；本轮没有新板端固件，沿用842084e4候选的精确绑定及其未烧录范围。

## 2026-11-17：共享副本引用门禁（源码3ee4b9e3）

正常full geometry接入前又核到一处真实责任边界：原厂
`es_create_elt_and_cpy_without_hdr()`只申请32B，将源节点+4的28B复制到目标+4，目标+0
清零。目标+8仍是同一个72B配置指针；不是每事件独立的几何快照。
`es_task_insert()`先复制/插入当前事件，然后才调用`es_calc_next_sn_and_timestamp()`
推进主节点并消费pending。因此，pending消费/清零既不是旧副本退休，也不能单独作为
full参数写入屏障。不能仅在消费点调用立即API后，假定刚插入的旧副本与其配置无关。

固定库的task删除路径按task-ID处理`g_es_env+44/+56/+68`三条副本链，ROM cancel入口
使用+68。新的`audit_iob_abi.py --schedule-future-only`同时保存原始copy/insert/delete/
cancel指令、确切顺序及检查；不为+44/+56发明未核实的协议状态名。该证据也不穷尽
Controller、EM、TX/RX、公有池、应用或其他上下文的全部引用。

实际C修改在`platform/ws63_native_scheduler.c::geometry_references()`及原有private
`ws63_native_schedule_geometry()`：

- 在同一IRQ排斥内，检查实际env byte7和三条副本链的task-ID引用。
- 初次检查及guard返回后再查；调用前有引用返回BUSY，不进入原厂full API、不写几何，
  不接管新资源，不清除旧引用或pending，不重启原deadline。
- 原厂调用后若出现新引用则STATE，retained仍为1；不伪回滚、释放或重试。
- 同ID不同环境/配置的旧条目保守拒绝；不同task-ID的条目不冒充本owner引用。
- 保留原始身份/配置/时间/输入不变与新鲜读回复核；没有新池、任务、全局生产状态，
  没有给normal full geometry/BODY/AUTO新增成功能力。真实协商时刻、native event fence、
  map/security/nonce、共享coex及整条资源生命周期仍须由完整owner事务证明。

同条件负对照`geometry-reference-baseline-20261117-r2`：使用f4d6b202原语、同一请求和
旧配置、同一原厂clone及实际ROM查找。故意不完整的guard未排除+44副本，旧原语返回
OK/retained1，共享副本看到的配置发生变化；fixture保留FAIL，不能改为通过。此前
private契约已经要求调用方排除引用，本反例证明的是原语本身缺少此检查时，错误接入
会造成什么，不证明旧normal phase-only固件已发生该故障，更不解释历史PCM缺口。
新候选对应同一场景BUSY/retained0，原厂几何写入未发生、副本配置保持原字节。

最终验证分账：

| 范围 | 实际结果 |
|---|---|
| HOST ASan+UBSan | `geometry-reference-models-20261117-r1`1061/1061、`geometry-reference-1440-models-20261117-r1`1062/1062 |
| 工具 | 1253项，包括指令/引用证据缺失、错误指针、错误结果与重复/缺失字段反例 |
| SDK | 四个`build-reference-gate-{secure320-node1,secure320-node2,timed1440-node1,plain-restart-node1}-20261117-r1`通过，全部424组件源相同 |
| 新引用矩阵 | `geometry-reference-qemu-20261117-r4`22/22；实际C、原厂32B clone、ROM list_locate@0x13492A与predicate@0x139C36，168次查找/90次比较 |
| 独立回归 | `geometry-reference-default-20261117-r2`18/18、`geometry-reference-duration-20261117-r2`120/120 |
| 两板/RF | 本轮未执行；仍source34568ba0 G305/T301正常STOP/RELEASE空闲，E310接309 |

引用矩阵中14例调用前BUSY、4例调用后STATE保留责任、4例无本任务引用时成功；额外
原厂clone共14次。分配、原始测试队列构造、memcpy_s、ES插入、时钟/IRQ、优先级、
默认duration和真实退休仍是明确夹具。list查找和task-ID比较本身已改为实际ROM执行，
保存进入地址、指针身份和比较返回，不把早期r2查找夹具结果改称实际ROM结果。
这些都不是实际Controller池或空口、正式PCM回调成功；本轮新正式回调数为0。

四SDK flash/sign/package及allocated ELF sections/layout与842084e4候选一致，private
geometry及新gate普通SDK仍GC，未为新路径烧录相同镜像。严格ELF/PT_LOAD比较仍FALSE：
逐字节定位为ELF `e_shoff`和首个PT_RISCV_ATTRIBUTES的`p_offset`，属性内容相同；保留
严格结果，不修改验收器降级。相同flash不能证明新private源路径已经在硬件执行。
各SDK完整ELF/sign SHA、逐字节差异、source/manifest和复现命令均在review/软件索引。

测试ES backing由64扩为132B覆盖已核查链头，这是隔离fixture的固定地址范围，不是
生产新增RAM或完整厂商预算。生产已分配SRAM/可写输入和所选live frames均不变；
geometry自身320B、新gate自身32B，不能机械相加成全链/IRQ/ROM上界。无硬件新水位，
8KiB/7KiB工程余量不变。新门禁沿用原厂list遍历，其完整WCET仍未证明。

早期fixture注入的node2缺少合法env指针导致HOST exit139、首个引用ELF的优先级表重名
链接失败、ABI检测器误将反汇编注释计入操作数等记录保留。它们不算硬件或库失败。
参考矩阵r2的mock查询、r3实际查询及r4更严格指针核验也分别保存，不混淆执行范围。

只读／软件复现：

```sh
python3 tools/ws63_audio/native_schedule_contract.py <新目录> --reference-matrix --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 --probe-dir artifacts/ws63-sle-registers-research-20261028/qemu/worktree/scripts
python3 tools/ws63_audio/audit_iob_abi.py <新ABI目录> --schedule-future-only --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --layout-elf artifacts/ws63-audio/build-reference-gate-secure320-node1-20261117-r1/ws63-audio.elf
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/geometry-reference-software-20261117-r1/index.json
```

下一正常安装边界要在写入前同时确认：已接受的target、旧事件/fence、共享副本链、
map/security/coex及真实预留，再安装/读回Controller字段。不能用pending0、env7=0、
只看主配置或固定等500ms替代。这里没有实现这个完整协议事务；参数预算、标准封装/
线上SDU身份、正式消费、安全恢复/SLE、低时延高格式、AUTO及M0～M5继续未完成。

最终软件索引`geometry-reference-software-20261117-r1/index.json`：10263项SHA核对通过；
SHA-256 `c3e390fb6dba8b7c7c6589d14214b6faab25e8a71d3d8c733f7a1a213e2ea2da`；源码`3ee4b9e3f838427b77ccc41612bcd919db462fea`。
各sign.bin与842084e4候选相同，完整ELF/sign SHA及源码绑定见release-binding；
不是新硬件执行。完整负对照与所有中间记录均在该索引内。
secure320-node1 ELF SHA-256 `f983acc9dceb7a7429ee1f4b0bb7aa00ab98846febbfdb2d1f41b5274755c154`；sign `f682bef3e401813369f3137bc39045e511ca9ba8867eb75638b98ee5d65e9816`。
secure320-node2 ELF SHA-256 `e835a92a569d46c0863625516da819a91fa9ad8345d02f76bbb24c5888897e96`；sign `5bdb1098a4851fe76dc13ba3dd8d1fdebbf9f978df8ad12dac703197c297dc8a`。
timed1440-node1 ELF SHA-256 `0698bc34aeedb69bda58870deb5a89ca13cc193fcd7c1e04074b563fe334d6e8`；sign `ec6cb9c35fbbc94e75789275b3c223177deea06fd424baaf592f68ca3f049e42`。
plain-restart-node1 ELF SHA-256 `d711b6b3405a812b6d0daaa0204a00c939a14eb4486996b399d0bd46c54e0c23`；sign `7168e944972a0bab8a978ed83eafda19d478f892794c5a7ab1951e50598354e8`。
# 2026-11-20：标准周期 BODY 接入现有 phase-only collection owner

本节接续940e78b2，不重做171c4385/94a7c932已完成的opaque MEDIA phase-only实板。
旧实板已经验证正常0x25/0x26安装、读回和prefix退休，但不是标准BODY交集通过。
本次独立核查发现，BODY的body_submit直接进入timing_submit_periodic；该桥显式拒绝
cutover，未调用已有update_submit。即使已有RX轴选择和实际installer，TX仍缺这条连接。

实际C修复保持唯一数据面：

```
纯320B SDU / 原公开池
  → body_submit → service_update_submit_periodic
  → 已有native_iob_update_timeline（只有接受的IND，不采用REQ猜测）
  → timing_submit_periodic_cutover
  → 同一完整SDU receipt / collect_assign_received_cutover
  → 同一borrowed publisher / service_tx_submit_periodic
  → 标准3B BODY + 320B PCM / 原align4及native TX owner
```

新桥仅借用旧/新wire到同步调用返回，所有退出清除borrow；没有第二发送入口、队列、
任务、credit或重试。新轴必须已由实际安装owner arm；未arm返回BUSY。BODY桥在任何
clock/native提交前用现有canonical phase_match复核两轴除instant外的全部56B字段，
几何变化仍UNSUPPORTED；不能以collector算术可处理就扩大native安装能力。完整SDU
receipt在该复核/时钟之前取得。原生成时刻、收集窗口、deadline及协议投影不改。

service wrapper复核parent/stream/handle，活动事务额外复核media_generation与RX epoch；
已经commit/take的更新仍使用native.wire和origin_group，不重置PDU origin或标准SDU身份。
SOURCE/STOP/START路径尚需新SDK组合及两板检验；本节不宣称重启交集完成。

默认周期BODY与MEDIA互斥保护保留。仅新显式内部
WS63_AUDIO_PCM_BODY_MEDIA_UPDATE与两原有owner同时存在时允许该交集；不自动增加
广播、能力或支持配置。现有SDK CLI/CMake及链接审计仍未开放此组合，下一小里程碑
按精确保留BODY配置接入、构建冻结，再做两角色实板；不能拿本节模型替代它。

验证入口复用原CMake和test_iob_pair_pipeline：新增plain/secure×双方向×旧末组/新首组
8例，执行实际timing/标准编码/native owned TX/拆头重组/周期交付/core正式回调/sink及
credit退休。另用实际service_update/install的前端模型检查active owner轴及旧epoch拒绝。
native分配器、时钟、producer constructor、退休和传输仍为既有夹具；本轮没有执行
原厂ROM指令或两板，更没有RF证据。原实际C+原厂构造器/align4/EM重叠证据继续有效，
但不把其旧结果冒充本轮线上封装通过。

原始开发失败均留body-update-software-20261120-r1：最初两次构建被既有配置保护拒绝，
首次运行4个新轴模型错误地将anchor origin当PDU origin。修正仅在测试调用中区分
两个参数；生产derive_identity早已正确使用PDU origin0和独立anchor origin，未修改
其判据或期望PCM。保留该错误，不能将修正夹具写成发现了生产身份bug。

本问题独立于Host迟到、native UNKNOWN、TX UNCONFIRMED、旧298/300、STOP尾帧和
长期质量。高格式/低时延/AUTO及M0～M5仍未完成；E310仍接309，未更改物理连接。

### 首轮BODY/update实板：真实安装完成，正式返回见证接线缺失

冻结21866a2b，两节点SDK各72个最终链接audit。首轮T301/G305两端正常完成第一笔
更新的实际安装/readback、old EEQ/prefix/map退休和commit：revision1→2，origin44。
但radio_wait一直看不到formal_group/formal_us，原2s期限到达后故障关闭。四轮批次
只执行第一轮，后三轮未执行；没有追加重试、放宽判据或把API接受当作更新通过。

END分账404提交、299正式有效/内容正确、287消费、103补零，bad/dup0。两个源实际
first→last分别2010097/2029975us，不是名义3s或40s观察期。未消费12帧须按故障
退出独立分析，不称STOP尾帧或空口丢包。公开完成冻结362 UNCONFIRMED+42expired，
没有逐ticket空口结果证明。任务FAULT_RETIRED后，用匹配ELF/flash receipt只读
halt/resume快照确认两板13项原生资源及公开池静止、credit2、CPU恢复；没有强制清零。

证据body-media-update-hardware-20261120-r1/summary.json、input-sha256.json；2979项
索引SHA483b677bf857aa6b016c551325dc58e897c60594d09cd1be7a7e0ae639ae696a，
含两SDK、UART、原control-result、冻结计划、flash及快照。原FAIL保持，未把正常
STOP/START/RELEASE当成通过，native/map的故障结尾也没有删掉。

核查实际C：receive_init选update_receive；session backend在BODY_TASK_SERVICE下
只audio_backend_receive复制，稍后body_dispatch_owned/public poll才执行应用回调。
旧update_receive在复制返回时就查audio_backend_rx_returned，状态仍pending，因此
不会保存full group；应用稍后返回没有再次查询。旧opaque MEDIA采用即时任务派发，
此前硬件结果不能证明新BODY交集。新实际C red使用真正公开池和audio_poll运行注册
回调，确认rx_returned已OK而update仍radio_wait，未给core slot赋值state2。最初重现
夹具残留模拟slot/未来observed以及初始化位置错误均保存，不能当成生产缺陷。

修复在原service update owner保存一个值类型audio_rx_info/full group/generation/
RX epoch候选，不借用PCM或公开slot。仅在已commit/take后的barrier之后，当前代次
的标准重组槽才能登记候选；任务用原audio_backend_rx_returned精确匹配完成括号、
目标、序号和epoch等字段，真实state2后才记录formal。未返回、取消、旧代次或已经
消费掉而无法再证明的帧都不能造成功；后一有效候选可替换值，既无payload debt也
不回收/改写core资源。取消只清有效位，原native/公开池退休不变。

新IOB_UPDATE_BODY_RETURN版本1在退休后输出：queued_us是候选登记边界，checked_us
是精确core返回查询成功之后的观测上界；都不是精确callback时间或延迟校准。原
PREFIX版本3、barrier/正式返回判据保留，新metadata pcm_body_media_return_version=1
要求两端一致并额外检查两条完整见证；旧版本0失败可继续如实重放。

修复24项相关C sanitizer及1535项工具通过；尚未编译/烧录这个后续修复，不把首轮
的安装成功写成完整协议、正常生命周期、质量、AUTO、RF或第三方互通通过。

9d7677f1后续构建已完成：r3两SDK各72链接审计通过，body_return版本1要求实际
poll→body_formal_returned→core rx_returned及原native prefix/map/readback；并无
再烧录/复位。编译器.su自身帧helper48/poll64/submit48/delivered64B，不是全部
Host/ROM/IRQ峰值。新镜像/输入/命令封存body-update-repair-20261120-r1；下一为
新源码候选的两角色有限实板批次，首个旧FAIL和其未执行轮次保持原样。

### 9d修复首轮：正式返回闭合，持续供给与整体质量仍失败

新r2矩阵首轮T301/G305确实执行两笔双端正常phase更新；两端used2/done1/fault0，
并有两个IOB_UPDATE_BODY_RETURN精确core返回查询。正常两代STOP/START/最终RELEASE
及独立静止快照通过。原FAIL和2～4未执行保留，不以单端applied或补零算通过。
END合计1205提交、612正式有效、602消费、575补零，内容/重复0；TX858退休/取回
UNCONFIRMED、347expired。T301333expired远高于G30514，不能归因为空口。

原map工具仅scope判定仍把BODY2限制为phase0，未接续2c30dd5c明确允许的BODY/MEDIA
交集。UART实际保留first pin、selected2..7及working tail4..7，形成完整revision1..7
批准/settled连续链，实际event spans/readback/两端身份均可检查。本次工具修复只
让scope来自同一个严格periodic_body_profile；未更改所有union、span、容量、错误
及身份方程，也未删除READY plan检查或覆写原结果。新声明缺失、错代次、不settled、
缺revision、错误map、跨界span仍失败，新增模型与1536工具全部通过。只读复核写入
round-01-corrected-control.json及map-review，新map通过；原control-result.json保持FAIL，
新整体control也仍FAIL。固件/无线/缓存/r1/2ms/credit不变。

不能据此把update整体改为通过：G首笔rx_before=rx_after=2，原media_prefix_and_supply
仍失败；post-retirement的真实group51返回成立，但不证明安装期间供给连续。剩余
三轮因既定门禁停止。T末代的155次本地拒绝=25select+130publish过期，已有四条
完整receipt/clock/selected/native frontier，显示同一不可移动窗口内Host工作完成
越界；墙钟含IRQ/任务抢占，尚不证明纯CPU热点。必须分别修复持续供给及质量，
不能通过忽略rx_before/after、增大credit/缓存或移动r1取得阶段通过。

### 9d候选两种映射：正式BODY与正常phase生命周期闭合，质量保持FAIL

本轮固定验证矩阵只执行T301/G305第一轮：G首笔更新rx_before=rx_after=2，按原
持续供给门槛停止，后续2～4仍未执行。独立486d5988冻结一次T305/G301根因观察，
同9d固件/数据/无线/缓存/r1/2ms/credit，无重试；它不是重新命名验证矩阵的第二轮。
两种映射均有两笔0x25/26真实安装/readback、old prefix/map/EEQ退休及BODY精确
core应用返回查询，第一代完成更新后，第二代复用同一个ISO及安全绑定正常START。
仅这两笔第一代phase更新，不能声称无限运行更新、全几何安装或AUTO已完成。

两种映射都正常STOP/START/RELEASE；独立快照13项原生/通道资源清零、CPU恢复，
公开池/credit2来自同轮正常退休报告。T的本地
CANCEL两板各10帧；G305两次DRAIN各消费1尾帧，G301诊断两次均空，保留原非空覆盖
FAIL，不能以空DRAIN证明非空排空。故障/远端复位/慢sink/超时恢复仍另行验收。

当前source2.989930..3.050900s×8段，合计first-last24.077883s；每轮40s是观察窗。
2408公开接受，1279正式有效（内容/重复0），1259实际消费，20正式后STOP取消，
1091补零。native1716全部安全退休/取回UNCONFIRMED，公开另692本地过期；同RX
侧计数闭合：nativeTX到peerRX的16 UNKNOWN、69准入晚、348派发晚、4 assembler
STOP取消，均不冒称逐帧对应或空口丢包。补零逐帧归因/校准端到端时延未完成。

根因方向跨板随T角色重复：T301333/T305329本地过期，G30514/G30116；末段T分别
25select+130publish、57select+90publish过期。四条prefix已保存receipt、条件
投影窗口、observed/selected及native entry/eligible；墙钟包含IRQ/抢占，不能将
剩余全叫CPU。原generation/epoch核查和不可移动窗口保留，不增池/credit或改r1。

6e7d0c75只读map修正仅接续显式BODY/MEDIA scope，完整批准/settled revision链、
事件完整span与readback等方程不变。旧frozen observer重放与原control-result逐
字段相同；独立新review和新目录复现一致。两个原整体FAIL保留；首轮min供给仍FAIL，
相反角色一次min供给通过不代表持续质量。1536工具回归与旧24 C/两SDK门禁分开报告。

全部证据在artifacts/ws63-audio/body-media-update-hardware-20261120-r2；2285项
输入索引SHA836d49541cbecd46c39419c8a7207574ac7356ffcf9036919268cb33585e6e71。
同目录summary/review.py、frozen observer-source、两种原始campaign/flash/快照
以及readiness计划记录精确源码/固件/命令。只读复现（从repo运行，输出新目录）：
python3 artifacts/ws63-audio/body-media-update-hardware-20261120-r2/review.py /tmp/NEW_REVIEW
不接触设备；原flash/campaign明确有烧录/nRESET，snapshot仅正常退休后halt/resume。
不访问309/RF或修改物理接线。当前实际G301/T305，修复固件9d，已正常释放。
