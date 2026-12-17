# STOP、接收尾帧与 RELEASE（语义版本1）

## 2026-11-15 scope2 两角色实板：CANCEL 与 DRAIN 分账

源码3e61b1f6，control-stop-cancel-scope-g301/g305-20261115-r1均终态：正常发现/
所选peer交接、首事件live map、本地主动CANCEL、对端DRAIN、同一IOB再次START、
最终RELEASE与资源专项通过。两份原control总FAIL继续保留，083首轮FAIL未重写。
本轮仅明文16k16mono320B/10ms、60ms基线，不是安全/高格式CANCEL或全STOP负面验收。

| 本地策略 | 实际窗口 | eligible | 消费 | 正式交付后取消 | 过期 |
|---|---:|---:|---:|---:|---:|
| node1主动CANCEL（两物理板分别作为G） | 4 | 25 | 0 | 25 | 0 |
| node2 peer STOP默认DRAIN | 4 | 12 | 12 | 0 | 0 |

818提交，TX818安全退休均UNCONFIRMED，expired/cancelled/failed0，不伪报空口ACK。
798正式应用交付=773实际消费+25本地取消；zero/bad/duplicate/ISR均0。818 RXPD全部
释放，8个STOP-paused PD未入副本；810副本全部返回，其中12个由RX_SERVICE stopped
门槛拒绝，余798进入周期/公开正式回调。故本轮接收侧计数为818=8+12+798，798=773+25；
这是计数闭合，不是TX/RX每序号配对或全局丢包率证明。尤其原生descriptors含非载荷
观测，不与SDU混算；所有UNKNOWN/历史缺口不因本轮闭合而追认。

CANCEL的尾帧清空后仍等后端安全确认：四窗口tx_retired_us在tail_done后52.041～
52.892ms，STOP completed不早于该确认；本地复制缓冲取消不提前归还底层credit。
tx_retired_us是后端STOP完成后的安全确认上界，包含对端协议等待，不是硬件精确
释放时刻、纯CPU耗时或空口ACK。
DRAIN窗口则native已quiet，等原轴消费完后再完成。第一STOP后associated=1、同一
native实例再次START；最后RELEASE后各used/borrowed/active/EEQ归零，credit恢复2。

8段生成跨度first→last=989416～1059858us，first→source_closed=999306～1067922us；
各capture45s只是观察窗。Host有限峰3972/8192B（7KiB工程门槛内），不是IRQ/ROM/
安全异常的完整上界；没有LA或跨端时钟校准，不判E2E/99.9%/长测通过。

原始UART/固件hash/flash及独立报告：stop-cancel-scope-hardware-20261115-r1/
summary.json/index.json（99项）；accounting-supplement.json及accounting-index.json
单列RX_SERVICE/periodic/public三层计数（2项）。软件539/540模型、949工具、两个新
SDK另列stop-cancel-scope-software-20261115-r1（2614项）。源码3e61b1f6，后续文档
提交号与哈希由release-binding记录；083旧首轮失败另有50项索引，原报告保持。

复现只读分析（不会烧录/复位）：
    python3 tools/ws63_audio/stop_tail_evidence.py artifacts/ws63-audio/control-stop-cancel-scope-g301-20261115-r1
    python3 tools/ws63_audio/stop_tail_evidence.py artifacts/ws63-audio/control-stop-cancel-scope-g305-20261115-r1
另复用channel_map_evidence.py、peer_session_evidence.py、event_fence_evidence.py和
 tx_drain_evidence.py --stop-once --stop-scope-v2；逐条argv在各receipt中。烧录/nRESET
仍是单独显式操作，原始命令及设备/image校验在flash metadata，不靠调试器改变协议。

该小里程碑完成“非空CANCEL+peer DRAIN+再次START/RELEASE”的有限实板要求。下一
优先慢sink/尾帧超时与安全回收（原100ms/2s不改），然后断链/远端复位/恢复、安全
producer fence、全参数/AUTO/发现历史和高stereo5ms/低时延、全普通SLE/第三方/长测。
不把零填充或取消当成功消费；未覆盖项及所有M0～M5原门槛继续未完成，goal ACTIVE。

## 2026-11-15 CANCEL scope 与 BOOT 声明隔离（保留原FAIL）

08327235首轮G301/T305正常结束，map/Native退休/peer交接通过；G两段分别取消6/7
个已正式回调尾帧，T每段消费3个，无过期。但新scope也打印restart=1，旧严格广告
检查要求选中BOOT仅有一处该声明，故两端advertised=false，原tail/stage/control
FAIL保留。不是CANCEL引擎或无线失败，也不能删除该检查后追认本轮通过。

新构建pcm_stop_cancel_version=2 / STOP_CANCEL_SCOPE version2改用streams=2，不
污染BOOT的restart=1。停止调用、PCM、时钟/期限/缓存/credit/无线及所有校验门槛
不变。工具按显式版本选择字段，旧1保留旧判据/FAIL，新2拒绝旧字段/未知/重复声明。
真实endpoint打印唯一性模型在旧source red复现，539/540双池、949工具通过；六份
旧JSON（含本轮FAIL与旧尾帧FAIL）全部保持。仅重建两个受影响CANCEL SDK，默认
关闭路径未再重编或追认旧实板。失败50项SHA见stop-cancel-scope-failure-20261115-r1；
新软件/red/固件/命令另见stop-cancel-scope-software-20261115-r1，硬件仍须新轮。

## 2026-11-15 显式本地 CANCEL 与对端 DRAIN 复用入口（软件，goal ACTIVE）

基准a02347f4，无活动WS63实验，原有无关改动保留。正常DRAIN已有实板；CANCEL/
慢sink/超时仍欠实板。本步先复用正式audio_request_stop(..., AUDIO_STOP_CANCEL)，
仅改变现有端点node1主动STOP的本地策略；node2被动peer STOP仍默认DRAIN。不是
标准报文新增字段，不强制对端丢弃，不创建新通道，不解除secure-recovery保护。

build_audio.py既有正常--pcm-session --pcm-restart配置可显式追加
--pcm-stop-cancel。只构建，不烧录/复位。版本pcm_stop_cancel_version=1须在两端
build/capture一致，BOOT的STOP_CANCEL_SCOPE明确node及local/peer策略；最终两段
STOP_TAIL必须实际匹配。新compiled-call审计要求端点调用真实public CANCEL API。
恢复/重配置/运行媒体参数更新及其他故障夹具不可混用，不改变PCM/缓存/r1/2ms/
credit/无线时隙或原100ms/2s限时。普通构建不选此开关，原DRAIN不变。

stop_tail_evidence.py复用原policy0/1、资源和同通道再START规则，另要求显式CANCEL
scope与两段实际非空tail。node1每段eligible>0，全部计cancel_after、consumed/expired0、
result=CANCELLED；node2每段非空且原DRAIN要求通过。仅空队列/请求接受/改计数不算
取消行为验收。被取消的正式交付帧不算消费或无线丢失，保留原control/PCM质量结果。
没有显式开关的旧捕获不获得这项新保证；错误/缺失/重复scope及bool版本拒绝。

真实core+现有endpoint模型执行两段源、CANCEL/peerDRAIN、STOP→START→RELEASE、
公开旧代次拒绝及池/credit恢复；native/peer/时钟仍受控，不是RF。539/540两池
ASan+UBSan、949工具、两CANCEL和一默认SDK通过；首版新模型字段名错误的构建失败
保留。五旧报告（含d759尾帧FAIL）整个JSON逐字典复核不变。软件/精确命令/固件SHA
封存stop-cancel-software-20261115-r1，后续release-binding绑定提交；实板另验。
高stereo5ms/AUTO、安全、慢sink/超时、异常恢复、普通SLE/第三方/长测与M0～M5
继续未完成。本步不是扩大已发布PCM配置或结束goal。

## 2026-11-15 恢复播放目标与旧静音节拍之间的唤醒

基准78b123143，先核对无活动实验、未提交内容仅原有无关文件。上一阶段的待查
“rebuffer_ready但have_playout0”经源码复核需更正：正常receive在同一锁内发布
ready后会设置have_playout，clear_receive同时清两者，sink转轴设置have_playout1；
正常公开入口没有发布该组合。本轮保留其为入口约束，不声称修复了一个已证实的
“无轴”故障，也不为不可达状态虚构新的播放时刻。

实际可达缺陷是：已有静音轴保留时，receive-budget恢复目标可落在两次旧tick之间；
sink已规定在该原目标切换，next_playout查询却只返回下一旧tick。STOP关闭新媒体
及本地源后，最后尾帧可失去恰当唤醒。真实core/endpoint模型按当前公开API完成
原帧消费→radio loss/restore→新正式回调→正常STOP，之后仅推进端点实际选择的
定时器，10ms/20ms旧版均在“应唤醒原恢复目标”的断言FAIL，证据rebuffer-wake-red-
20261115-r1。不用测试直接跳到新due掩盖缺失唤醒；不声称这是已测到的无线故障。

修复仅使audio_backend_next_playout返回既有旧tick、已ready且未radio_lost的新
rebuffer_due、本地STOP drain deadline中更早的合法值。getter仍为只读、无新时钟
读取，不提交/重建任何轴；sink在原目标按原seq切换。have_playout门槛、generation/
ISR/poll/fault检查及CANCEL不变，不按arrival或now重排，不改r1/缓存/2ms/credit/
slot或原100ms/2s保护。正常STREAMING和DRAIN均覆盖，失步未ready仍保留原静音
节拍；没有恢复目标就不制造新目标。

模型覆盖两端点身份、10/20ms、失步前有/无播放轴、DRAIN/CANCEL、65535→0、
正式回调/原due实际消费/逐次timer选择、只读状态不变及资源/credit清空。原450s
漂移/抖动/回绕模型继续，均为模型时间，不是450s硬件。完整两池538/539、945工具
通过；共用core改动重建9个SDK，先5个PCM成功复用，再追加4个ISO，364输入一致，
未重复重建已成功配置。模型、SDK、硬件分账，20ms模型不等于640B无线配置可发布。

本机时间与Hi3322参考约束继续：PCM/SDU/无线组/接收及播放目标分开；无Hi3322完整
播放算法证据，不套Host125us单位。本步只是本机既有绝对时刻的选择，不是标准
新增容差、物理时钟校准或E2E上界。软件包rebuffer-wake-software-20261115-r1保存
red、完整模型/工具/9SDK、.su/ELF预算、精确命令及SHA，源码commit另写release-binding。
当前修复边界尚无实板radio restore→STOP的直接证明，正常回归另列；不会把旧72/72
结果移作新路径通过。高stereo5ms/低时延/AUTO、安全恢复、负面STOP、SLE/第三方/
长测和M0～M5继续未完成，goal ACTIVE。

## 2026-11-15 ecb417d8 两角色实板：本轮正常STOP专项通过

软件源ecb417d8（观测先以aa96b65a提交）；随后仅只读工具7ec60366补拒绝游离
HOST/TIMER，945工具测试通过，四轮真实STOP JSON逐字典完全不变。旧d759实际
G305尾帧5/4/1 FAIL保留，不补造旧seq或宣称全部旧21ms等待根因已经证明。

沿原应用分区/nRESET授权，按MEDIA G305→G301、selected320 G301→G305顺序，
每轮先核对上轮真实map和资源退休。未调整PCM、缓存/r1/2ms/credit/时隙。四轮
原control-result仍全部FAIL；以下为独立专项，不能覆盖原控制失败或M0～M5。

| 实际配置 / 两角色合计 | 正式回调 / 数字消费 | STOP尾帧 | 其他结果 |
| --- | --- | --- | --- |
| MEDIA隔离48kHz/24bit/mono，1440B/10ms，加密，保持60ms | 2330 / 2330；内容/重复/ISR错误0 | 8窗口35/35消费，过期/取消0 | 2419产生/提交，67补零，31原生raw RX错误；2393 TX安全退休UNCONFIRMED+25公开过期+1failed |
| 所选peer回归16kHz/16bit/mono，320B/10ms | 796 / 796；内容/重复/ISR错误0 | 8窗口37/37消费，过期/取消0 | 816产生/提交，补零0、raw RX错误0；816 TX退休UNCONFIRMED |

16个STOP窗口72个正式尾帧均沿原计划轴消费，首STOP保留关联并再次START，最终
RELEASE。各本地所选能力交接/CRC/窗口、实际map和资源专项通过；MEDIA两笔实际
phase更新继续通过，不是全参数/AUTO。全部新STOP_FAILURE版本1均seen0/overflow0，
表示本轮没有触发所记录失败分支，不能冒充硬件上已测到的失败时刻Host/IRQ原因。
故障/CANCEL/超时/慢消费者/远端复位/恢复等硬件矩阵仍未在此轮执行完。

MEDIA八段首末生成跨度2.990022～3.060240s，首次生成至源关闭2.999189～3.077914s；
320八段分别0.989632～1.050000s、0.999534～1.068167s。45s是每轮观察窗口；
不是持续45s PCM，也不是每角色1h/24h。未作逻辑分析仪/跨端校准/时延上界验证。
不把补零或TX资源退休算交付；全部TX空口状态仍UNCONFIRMED。所列raw错误不命名
CRC/MIC/flush/空口丢包；提交差额含启停边界等，尚未逐帧归因，不作稳态无线丢包率。

RXPD总offered=freed3179，其中copied=copy_retired3156、blocked23。8个板端boot
绑定/解绑各1，最终used/borrowed/active0，公共池/2个credit/EEQ/原生资源均安全退休。
这仍是两本资源账，非空口ACK/逐SDU重复释放证明。实际RX_PUBLIC补充记录均无公开
invalid/state/late拒绝；更早的周期/服务拒收仍须分别追踪，不能由此归零。
Host有限峰MEDIA3636/8192、320为3400/8192，overflow0；非IRQ/ROM/全异常路径上界。

复现命令与所有5固件hash在stop-wake-software-20261115-r1/release-binding.json；
每轮driver.py/flash metadata/campaign/原始UART与独立工具JSON均保存。硬件汇总
`artifacts/ws63-audio/stop-wake-hardware-20261115-r1/`索引195项；public-rx.json补充
原汇总误查可选RX_LEDGER的null，实际固件RX_PUBLIC行完整保留。只读工具补充在
stop-failure-orphan-review-20261115-r1，文档副本及补充证据另有documentation-index。

当前仅关闭“已有播放轴正常STOP专用唤醒被取消/peer不续设”这一软件缺陷及本轮有限
专项；仍保持scope16b2c50d、高stereo5ms/双向加密低时延/AUTO与未修订M0～M5未完成。
下一先核对重预缓冲ready但have_playout0的STOP唤醒，并扩展CANCEL/超时/故障安全
回收和受控恢复；之后继续持续PCM、逐帧补零/Host迟到、安全、普通SLE、发现/历史、
正常全参数与AUTO/第三方/长测。不以本轮72帧尾部或bad0替代交付率/校准时延门槛。

## 2026-11-15 STOP sink 唤醒保留（后续独立修复）

观测先以aa96b65a提交，未修改媒体策略。随后核对正常调用顺序：audio_control
在同一Host turn执行endpoint_poll→flush→after_source。WAIT_STOP的前者按已有
next_playout设置绝对定时器，后者却因phase!=STREAM取消，是真实源码缺陷。
新回归使用实际core和endpoint，先正式交付尾帧，再严格执行该顺序；修复前3个
宿主变体after/before/control均在“应仍有同一due”的断言失败（stop-wake-red-20261115-r1）。
这证明唤醒被取消，不能单独把旧21ms墙钟完全归因于此或排除其他Host/IRQ等待。

修复仅让健康STOPPING的after_source调用原arm_stop_deadline，保留既有sink绝对
目标；tail版due_pass在回调接受STOP后也改用同一helper。没有新source生成、RX
准入、相对等待、额外排空时间或旧帧补放。原timer同generation/same due幂等保留；
无有效轴/完成/显式CANCEL仍按原路径取消，失败仍上报而不伪称定时器已停止。
after_cancels只在实际取消成功时累计，after_rearms仍表示原流供给路径，未把STOP
保留动作改报新的PCM供给。STOP仍保留数据通道，最终资源条件与RELEASE不变。

模型覆盖SDU65535→0尾部、连续两次原计划消费、再次after_source保留后续due、正常
应用停止、无轴/空尾/立即取消及arm失败；旧入口、任务/回调防重入、未完成native
资源保持等现有回归继续。首个局部修复仍在两个池的3个变体失败：peer STOP进入WAIT_STOP而pending0，
原poll只为pending1续设，初次sink机会后仍可失去下一wake。现将WAIT_STOP续设移到
pending分支外；无新媒体、无重建轴。首个候选源码/538及539项中的3项FAIL及9个
SDK编译成功分别保留，不把构建成功写成该候选软件通过。最终r2完整538/539双池
ASan+UBSan模型通过。5个受影响PCM SDK、工具与预算审计、精确命令、原始开发
失败和SHA收于stop-wake-software-20261115-r1，源码commit另写release-binding；
4个非PCM ISO仍引用aa96软件对照，不冒充本次5个之外的新编译覆盖。硬件另列。
未解决/未证明：所有STOP负面/重获同步边界、Host迟到/IRQ原因、native RX错误、
逐帧补零、TX空口结果、校准E2E、AUTO/安全/SLE/第三方和长测。重预缓冲但尚未
建立have_playout的唤醒需要单独审查，不由本次已有播放轴修复冒充覆盖。
所有原FAIL与高目标、scope16b2c50d及M0～M5门槛继续，goal ACTIVE。

## 2026-11-15 实际尾帧失败的只读决策记录（软件里程碑）

基准05fa38c64，范围契约16b2c50d继续有效，goal ACTIVE。d759两角色实板的
G305首段eligible5/消费4/过期1/result=-8为真实FAIL；skipped1与21,437us消费间隔
只支持追查游标跳过，旧记录没有该帧seq、原due或实际拒绝分支，不能追认根因。
本步**只补证据，不修改**缓存/r1/2ms/播放轴/credit/时隙、STOP或RELEASE线上语义。

`audio_core.c::stop_failure_record()`在实际worker分支保存首个失败：1=游标已跳过
正式交付尾帧，2=原`rx_past_deadline`拒绝，3=100ms本地排空上限取消，4=已经消费但
回调返回超限。4不能改报丢弃；故障/显式立即取消仍独立计数，不冒充期限失败。
记录含历史generation/token、SDU seq、schedule epoch、原游标seq/due、保留轴上的
逐帧due（有独立有效位）、实际decision/poll/上次sink/上次尾consume、arrival、原
source reference及quality/error、missed、原drain deadline。所有时刻为同板单调域；
不把reference改成接收时刻，不推断无线错误或跨端时延。

容量为**每次接受STOP的一条首样本**；后续实际失败只递增seen/overflow且饱和，
不覆盖首样本。新STOP在原锁内初始化；同一STOP的CANCEL合并不重置。START/
RELEASE后按历史身份可读，错误身份或ISR不改输出。标准STOP及公开status版本1
不变，私有`audio_backend_stop_failure()`为独立版本1。record没有额外时钟读取、
PCM副本、指针借用、任务或队列；额外开销与SRAM/函数自身帧另行核算，非WCET界。

端点在实际STOP完成回调读取并随既有周期快照归档；退休后任务出口输出
STOP_FAILURE/CYCLE_STOP_FAILURE。R1构建仅在存在真实失败时复用既有Host及定时器
getter，使用静态scratch避免共享Host大局部。所保留HOST/TIMER是**STOP完成时**的
投影，可能晚于失败，明确不是决策当刻/IRQ因果。分析工具只有在Host entered≤core
poll≤decision≤captured且running/post有效时才列出同post的墙钟分项；最后一次timer
firing须匹配原axis due及generation，才列匹配项。仍不能把墙钟等同CPU或证明IRQ根因。

`stop_tail_evidence.py`复用原观察器，manifest/capture须显式匹配
`pcm_stop_failure_version=1`才启用新证据要求；无新版本的旧JSON判据不变。新记录缺失、
重复、错误身份/投影、UNKNOWN分支或溢出保持证据不完整；失败记录有效不等于STOP
策略通过，更不等于PCM质量/时延/M5通过。先完成主机/SDK与预算审计，再同配置隔离
复现G305与角色交换，不能直接以仪表软件通过宣布尾帧修复。原始FAIL及高格式/
320B对照继续保留；下一在实证分支基础上优化STOP唤醒/Host处理，随后最新320B回归。

完整640/1440池538/539 ASan+UBSan模型、945工具及9个SDK/364同源组件输入通过。
新增用例覆盖实际分支、SDU回绕、首样本不覆盖/溢出、新STOP与历史身份、错误输出
不写；旧两轮d759 STOP JSON逐字典相同。7个默认镜像严格非等价，旧硬件不能移用。
静态SRAM与函数自身frame详host-stack-budget.txt，不等于完整RAM/栈峰/IRQ/ROM界。
开发工具首轮失败是负例未实际删到cycle行，修正夹具后通过，原日志保留。
名为pool1440-r1的模型漏带开关，实际result明确640B，仅计重复640；r2才为1440B。

还找到一个独立源码缺陷：audio_control正常调用endpoint_poll后继续after_source；
WAIT_STOP内前者arm_stop_deadline，后者因phase!=STREAM无条件cancel。现有无RX的
STOP模型覆盖不到有待播放尾帧的此顺序。本观测里程碑不混入修复；下一用实际core/
endpoint回归先复现取消，再修复绝对sink唤醒的保留，不能因此认定旧21ms全部根因。

软件/构建/开发失败/精确命令/固件及逐文件SHA收于
`artifacts/ws63-audio/stop-decision-software-20261115-r2/`，源码提交另写release-binding；
不对d759补造逐帧证据。范围修订和全部未修订M0～M5门槛持续，硬件未验证项保持未完成。

## 2026-11-14 实板接续：控制输出对照

代码ac851335已完成8组OFF/ON、角色交换和反序复测，均通过严格map/EEQ/正常退休
与STOP尾帧独立观察：3197正式交付/实际消费、155/155合格尾帧消费，尾帧过期/取消0。
每板先STOP保留通道再START、最终RELEASE，未重新创建首段native通道。原总FAIL
保留，3273TX仍UNCONFIRMED；1次补零与1个native原始错误未逐帧对应，不算成功。
源仅两段约1s/板/轮，无长测/E2E结论，旧T301过期未唯一归因。默认journal未晋升；
CANCEL/超时/慢消费者/断链/远端复位与恢复硬件矩阵仍未完成。完整配置、逐轮数字、
固件SHA、原始证据、重复/反序方法及边界见[stop-control-output.md](stop-control-output.md)
最新节；report-contract-hardware-20261114-r1/index.json核验393项，旧失败不重判。

2026-11-13；实现基线3730c8b7。本增量属于当前仍ACTIVE的WS63 PCM M0～M5，
不替代交付率、时延、恢复、安全、普通SLE、AUTO或长测要求。当前源码提交用
`git log -1 --format=%H -- docs/ws63_audio/stop-tail-policy.md`定位；软件证据记录
提交前基线与逐文件SHA，不将模型、构建写成硬件通过。

## 独立核对的证据与边界

| 性质 / 证据 | WS63选择与实现 | 证明范围 |
|---|---|---|
| 标准：本机T/XS30003-2025 V1.1.0 §8.2.6、§8.2.7，印刷页46/47；STOP停止传输但保留关联，RELEASE移除关联，可按参数清配置 | 公开STOPPING→READY表示本地STOPPED且仍可START；RELEASE→DISCONNECTED。SSAP标准STOP字节不变 | 未发现指定尾帧排空/丢弃、最后序号、共同停止时刻或drain字段；本地策略不冒充协议字段 |
| D/I：Hi3322 `libsle_service.a::ssf_as_client.c.obj`，`bs_sle_stop_audio_stream`0x10a重定位调用`saf_asmc_stop_stream`；返回后的0x11c调用`sle_update_ep_state`；另有异步`sle_as_asmc_operation_result_callback` | 请求接受、协议结果、资源退休、播放尾帧完成分账 | 静态调用/状态路径，不是DSP队列策略或Hi3322硬件结果；不能由API返回值推断异步完成 |
| D/I：同一结果分发函数中release0x61a、remove-path0xd5e及独立remove-path回调；另有`bs_sle_release_audio_stream` | STOP不调用RELEASE替代停止；保留原通道/父连接/安全与资源复核 | 仅支持STOP/RELEASE分离，不证明所有异常出口都已分析 |
| D：Hi3372 `ssf_as_stru.h`有OPENED/STARTING/STREAMING/STOPED/CLOSED；`ssf_as.h`有独立stop/release接口 | 保留再次START及异步状态转换 | 头文件契约不是无线/播放硬件证据。已找到的UX STOPPING/STOPPED在`ux_api_bt_audio.h`，属于BT；不能称作SLE专属实现。SLE wrapper有STOPED，通用UX音频有STOPPED，尾帧策略仍未知 |
| 本机直接源码：3730中STOP立即STOPPING；rx_poll/sink_poll仅STREAMING；成功STOP的clear_quiescent清公开RX | 新增本地STOPPING_DRAIN，区分未回调副本与已交付尾帧；故障/断链仍立即取消 | 原策略可以解释“正式回调后、消费前”的本地STOP取消，不能据此命名无线丢包 |

参考原库四个SHA与182对象的已有审计完整性重新核查，`hi3322-stop-reference-check-20261113-r1/result.json`通过。
标准PDF、四库、五份Hi3372头文件、五段Hi3322反汇编的路径/SHA/提取命令在
`artifacts/ws63-audio/stop-reference-20261113-r1/result.json`；同目录保留原文、摘录、
复制头文件与重现脚本。它们是本机版本证据，不是可直接套用的WS63 ABI。

## 本地策略与所有权

- `audio_request(STOP)`默认`AUDIO_STOP_DRAIN`；显式
  `audio_request_stop(ctx,AUDIO_STOP_CANCEL)`用于抢占或立即停止对照；已在排空时可
  合并到同一个STOP，保持原token、期限和单次完成，不再发送第二次STOP。公开状态仍
  AUDIO_STOPPING；`AUDIO_STOPPING_DRAIN`只是本地phase，不改标准报文/访问点状态。
- 接受STOP的同一锁内关闭提交/RX准入，绑定generation/token，并标记最多12个尾槽。
  已进入正式receive回调但尚未返回的借用也纳入尾帧；它必须先返回。已选择的consume
  借用允许返回，但不重复计为新增尾帧。其余回调尚未开始的副本取消为cancel_before。
  Worker/回调重入保护不变，不在ISR执行应用逻辑，不在回调借用中释放槽。
- 正常STOP仅消费标记的、已正式交付副本，沿原会话/序号绝对播放时间轴。没有新接收
  回调，不生成新PCM，不为尾部缺口补零，不按到达或STOP时刻重设播放。已排定的
  重新预缓冲时刻可继续生效；新帧不能建立新时间轴。过期/错过原消费机会仍记expired。
- 排空上限为接受请求开始的100000us，属于本地工程策略，不是标准容差或调度WCET。
  原2秒底层退休期限不变。慢sink不可被同步API抢占；返回后记录真实时间及超限，
  不回填为按时消费。无consume回调不能伪称排空，取消并记UNSUPPORTED。
- 本地尾帧已空（消费/取消/过期之一）且底层成功静止后才报告STOP完成/READY。
  尾帧超时可安全取消组件自己的副本，`tail_result=TIMEOUT`保留；随后协议STOP可完成，
  但“正常尾帧全部消费”验收失败。底层未静止且2秒超时仍FAULTED并保留在途资源，
  不能因本地队列空而归还仍被借用的TX credit。
- backend故障、安全失效、断链/复位在任务边界立即取消尾帧，独立记录取消及原因。
  `audio_backend_radio(lost)`在STOPPING只可关闭，不允许恢复重开准入。软件不能抢占
  正在执行的应用回调；该借用返回前不得清理。安全退休不等于空口成功或对端交付。
- STOP保留数据通道；公开stream generation仍按既有规则前进，旧公开句柄无效，
  START获取新句柄并重置媒体序号/播放轴。generation改变不是创建新ISO。只有RELEASE
  才走路径撤销/会话清理；真正同一路径再次START还需原生/两板证据。

核心实现：`core/audio_core.c`、`core/audio_internal.h`、`include/ws63_audio.h`。
`audio_get_stop_status`返回单次STOP有界快照，不借出PCM指针。端点
`app/audio_pcm_endpoint.c`复用既有绝对定时器，在WAIT_STOP只唤醒sink；不增加任务、
PCM池、credit或相对delay循环。任务上下文、媒体/父连接退休后输出STOP_TAIL，
多周期保存CYCLE_STOP_TAIL；容量沿用既有周期/退休报告上限，无逐帧打印。

## 记录与验收

STOP_TAIL版本1保存generation/token、policy/phase、接受（即关闭新提交）时间、
排空deadline、TX安全退休时间、尾帧完成、最后实际consume返回/计划时刻/最大偏差、
STOP完成、再次START、RELEASE；eligible/consumed/cancel_before/cancel_after/expired
和tail_result分别报告。native_quiet是backend介质引用证书；associated是核心依据
backend契约的状态，不是额外寄存器回读。路径实际关联仍由服务/native证据核对。
所有时间在该板单调时钟；不相减两端时钟，不据此认证端到端100ms。

尾帧账：eligible = consumed + cancel_after + expired；未进入回调的cancel_before
单列，不进入这条尾帧等式。公开RX lifetime账及旧计数含义不改。新工具
`tools/ws63_audio/stop_tail_evidence.py CAPTURE`叠加既有live-map及TX/RX安全退休、
每次真实STOP仅一次RX drain检查，要求新manifest/capture显式版本1；缺证、重复、
超时、尾帧丢弃不能判正常排空通过。它不改旧control-result或M0～M5总判据。

历史18帧保留为**本地STOP策略取消的已交付尾帧**，不是空口丢包、补零或成功消费：
`initial-map-refresh-media-evidence-20261113-r1`的1192正式回调/1174消费/18取消；
acquisition-normalize阶段另有1200/1182/18，属于另一批实验，不能合并为同一批。
此前d970的597/589/8、native错误4、补零3也保持原结果，不由新策略追认。
3730修复RX drain重复进入后的候选尚未烧录；本次在该安全边界接续，无实验中断。

## 软件验证与后续硬件边界

- ASan+UBSan：`host-stop-tail-20261113-r9`422/422，pool配置
  `host-stop-tail-pool-20261113-r9`423/423。主机1000启停仍是模型，不是1000次实板。
- 新真实核心模型覆盖正常/立即停止、后端早/晚完成、未静止TX保留、排空/操作超时、
  缺口/过期、慢sink/缺sink、回调内STOP、重新预缓冲、序号/32位边界及故障取消。
  session_backend真实协调模型覆盖远端STOP、不重复发STOP及同关联再次START。
  端点模型按真实绝对deadline查询消费尾帧；旧即停所有权夹具显式选择CANCEL。
  r1～r8中间验证/失败/编译记录原样保留，旧固件/硬件FAIL不改。
- 工具回归`stop-tail-tool-tests-r2.log`852/852。标准及参考静态核查不计硬件通过。
- 最终r9两组模型与r4七SDK均匹配331项组件输入；review为
  `stop-tail-software-review-r3.json`。两组ISO、PCM320、普通SSAP及一个high
  compile-only构建成功。相对3730，PCM组件静态SRAM+488B、代码/只读+约2.3KiB，
  ISO/SSAP静态+128B；不是整机RAM。selected OPEN仍2816B（high2864B），
  request_policy80B、control_poll48B、audio_poll112B、stop timer32B入口帧；
  间接/ROM/中断保存及全路径峰值未知，不机械累加所有函数。
  七个完整固件SHA、各输入/ELF/map/反汇编及审计命令均在review与各manifest。
  当前新候选尚未开始实板；不预先宣称完成。
  待两角色320B/10ms正常停止对照、同ISO再次START、立即取消、慢sink/超时、
  远端STOP/断链/复位、安全及RELEASE credit完整回收。整机RAM/异常栈上界未知。

重现（均先确认当前设备/构建安全边界；下列命令不烧录/复位）：
```
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440 --temporary-build
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/audit_hi3322_reference.py NEW_REF --check-record artifacts/ws63-audio/hi3322-reference-audit-r1/result.json
python3 tools/ws63_audio/stop_tail_evidence.py artifacts/ws63-audio/CAPTURE
```

最终320B/10ms候选签名镜像（r4，软件验证，尚未烧录）：

| 角色构建 | SHA-256 |
|---|---|
| build-stop-tail-pcm320-node1-20261113-r4 | `63899678ec17ca0db15676ec186cc308e4d3aa66a36d342b146fc19a172ebf39` |
| build-stop-tail-pcm320-node2-20261113-r4 | `c90d17ddc13cfe86e103df861f8d53ad0737536736dc6e90caf3114a8e2b6231` |

## 6857f38c 两角色正常STOP硬件结果

2026-11-13；固件为上文r4，两板应用分区烧录及nRESET均exit0，SHA与manifest一致。
六类正常边界取得证据，但实际共有**七次尝试**：空ISO三次（一次失败）、PCM两次、
基础SSAP两次。不能把它写成六轮全部通过或完整普通SLE回归。

- G305/T301首个空ISO尝试在父连接阶段失败：G无有效connection complete，随后id65535；
  T exchange-info错误2、断链reason28、stage5超时。未出现IOB绑定/READY/事件。
  原FAIL保留于`control-stop-tail-iso-g305-20261113-r1`。终止采集后一次halt→dcache
  同步→只读SRAM导出→resume，两板exit0、prior running、resume成功，调试墙钟
  2018/2022ms（不是精确暂停误差界）。离线ELF显示channel/native/TX/父绑定未建立、
  TX/RX drain held0、配置槽未安装、LM表0；T event env索引8仍非零，不称全radio静止。
  证据在`stop-tail-discovery-postmortem-g305-20261113-r1`；独立诊断复位边界记录后，
  同镜像冷复位重做r2正常通过。原receipt.boundary_safe=false不改；这不是软件恢复成功，
  也未证明偶发父链故障根因。普通SLE/自动恢复仍未完成。
- G301/T305空ISO及G305/T301重做均通过原控制、首8/live-map、reservation/readback、
  EEQ和资源退休；正常分类保持。基础SSAP两角色均原控制PASS，只计基础冒烟。
- 正式16kHz/LE16/mono、320B/10ms、60ms缓存、两个credit，仍为明文隔离候选；
  无缓存/r1/2ms/无线时隙更改。每轮45s完整观察不等于45s持续PCM。

| 映射 / 接收板 | 实际源首末间隔us（本板） | 正式正确回调 / 消费 | 补零 | 本地STOP尾帧 / 消费 | 取消/过期尾帧 |
|---|---:|---:|---:|---:|---:|
| G301 / 23121301 | 2989702 | 300 / 300 | 2 | 7 / 7 | 0 / 0 |
| T305 / 23121305 | 3059656 | 300 / 300 | 0 | 3 / 3 | 0 / 0 |
| G305 / 23121305 | 2989867 | 292 / 292 | 9 | 6 / 6 | 0 / 0 |
| T301 / 23121301 | 3049826 | 296 / 296 | 4 | 3 / 3 | 0 / 0 |

本板源时间只说明该板实际发送源，不能用作表中接收帧的跨端单向时延。
合计1188正式正确回调与1188消费，19/19本地尾帧在STOP阶段通过真实sink回调返回；
后回调STOP取消0、排空过期0、内容/重复/ISR回调错误0。最大尾帧返回相对原本地
计划消费时刻偏差分别2441/9043/2315/9185us；没有把时间轴移动到到达/STOP之后。
这只是有限观察，不是按时/E2E100ms/30ms、校准误差或最坏调度时延证明。

仍有15次补零和14个native错误描述符；没有逐帧补零关联，不能一一配对或命名为
空口丢包/CRC/MIC。service stopped4、RX paused descriptors6单列，后者可含空描述符，
不能当6个PCM丢包。T301源生成306帧，1次无credit拒绝（SOURCE_REJECT index92、
result-5、tx_used2/credits0），本板下交305；不是TX成功或无线丢失。总1212个TX安全
退休及Host收集仍全部UNCONFIRMED；四板端最后free2、queued/inflight/done0。
RX drain每次正常STOP仅1次，四端started=ended=1、held0、公开/periodic/native队列0。
当前路径Host实测peak3384/8192，不是安全/异常/加密全路径上界。

两份PCM原总结果均继续FAIL，保留`pcm_tx_success/pcm_ordering/pcm_deferred_trace/
pcm_rx_ownership/pcm_source_policy`；已有独立review区分原诊断顺序/输出和源时间语义，
RX gate7需声明的组件pause扩展，未删除原检查或以尾帧通过抵消它们。四份正式应用
接收与19尾帧结果不能宣称M0～M5、持续交付率、安全/恢复/AUTO通过。

独立重放：`artifacts/ws63-audio/stop-tail-hardware-review-r1.json`，保存全部七次尝试、
固件/flash/UART SHA、原控制与map/event/drain/tail/review结果；software索引8827项
重新核验通过。`all_six_normal_boundaries_observed=true`仅表示每类正常资源边界均有
观察；`complete_six_run_matrix=false`和原三份总FAIL保持，不选删失败样本。
所有原始数据与封存索引在`stop-tail-hardware-evidence-20261113-r1/`。

接续：同ISO通道重复START/STOP的两份1s×2隔离候选已同源构建；尚未实板执行。
CANCEL、慢sink/超时、断链/复位、安全及长测仍未实板完成；主机正反例不能替代。


## 双周期观察契约（先定义，硬件尚未执行）

正常STOP两角色结果已随238b044a提交，代码仍6857f38c。只读tail工具现在还可验证
明确声明的320B/10ms、1000ms×2 restart构建：第一份CYCLE_STOP_TAIL必须仍关联、
无RELEASE且有下一次START时刻；第二份才RELEASE，并逐字段等于最后STOP_TAIL。
两份STOP的generation/token、原消费轴、100ms尾帧界及native静止证书分别核对。
复用原CYCLE_TIME语义2的真实源/公开池账、原8个内容CRC见证、正常双向START/STOP
响应先后及单一native生命周期；端点bad/duplicate/ISR/fault必须0。

旧restart_observation完整结果不修改，包含零填充/其他质量失败；新观察只核查
本地尾帧、正常重启身份和资源，不宣称RF、逐帧E2E、持续质量或全M0～M5通过。
两份既有单周期硬件tail JSON经独立重放逐字段不变。
855工具测试通过；两份restart镜像与331组件输入同源、均仍是6857f38c源码，
签名SHA在stop-tail-restart-software-review-r1.json；1000ms是每段源配置，
不能把45s观察窗口当连续PCM运行时间。还未烧录这两个镜像，不用模型替代实板。

## 2026-11-14 双周期首轮：原FAIL与观察语义2

`control-stop-tail-restart-g301-20261113-r1`已实际运行（沿用批次命名）。同6857f38c
源码，烧录后一个选定boot，两端各完成START/STOP两次、仅一个native绑定/READY/
RELEASE生命周期，未在两段之间复位。395个正式正确回调及395消费、17/17尾帧消费，
无尾帧取消/过期，407个安全退休仍UNCONFIRMED；G端1次补零、交付缺口仍未结案。
初始control-result及drain/tail-independent-r1均FAIL，不能重写为新硬件PASS。

逐项解耦证据（`stop-tail-restart-sample-review-r1.json`）：16个CRC逐字节生成后
独立核算全部一致；3个回调比该板本地TX源起点早5737/3390/1908us，但都在
CYCLE_TIME语义2的公开START→STOP窗口内。接收允许先于本地TX源对齐，旧复合
`digests`同时检查本地TX origin，因时间边界不同失败；不是修改载荷或CRC公式。
新`cycle_sample_observation`版本2保留CRC、角色/代次/序号、样本数量/唯一性及
公开START窗口约束，错误CRC/旧代次/公开窗口外回调仍失败。旧digests不改。

TX账本与drain owner实际均generation1，未发现所怀疑的代次混淆。G端另收到
一次`030102` START，被按标准以`0301020c`拒绝，epoch0；随后epoch4 START正常完成。
源码`audio_service_session_method`仅在owner.operation_epoch真实前进时赋deferred.epoch，
未接受的START留0是该入口的直接行为。旧rx_once在检查opcode之前要求所有媒体
消息epoch>0，因而把非STOP拒绝错误纳入STOP身份。版本2明确只审查opcode04的
请求/响应/唯一epoch和资源计数；STOP的epoch0、重复、失配/遗漏/孤立响应仍失败。
START由原正常线上请求/响应及重启检查独立验证，不伪造重试成功。

`tx_drain_evidence --stop-once`默认版本1不变；新显式`--stop-scope-v2`要求声明的
双周期构建。tail审查仅对该模式使用scope2和callback witness2，完整原restart结果
（含质量失败）仍输出。859工具测试通过；两份旧单周期drain/tail报告和首轮双周期
旧drain报告逐字段重放一致，原tail/总FAIL保留，另存r2解释，不是再次执行设备。
固件、r1/r2原UART SHA均不变，无缓存/r1/容差/时隙/credit/波形更改。

scope2的原生/EEQ退休、公开两代资源池0/credit2及正常RELEASE证据闭合后，在
`stop-tail-restart-boundary-review-g301-20261114-r1.json`记录允许下一角色；不改原
receipt.boundary_safe=false。G305/T301仍待执行；安全/异常/校准时延/长测未通过。


## 2026-11-14 交换角色双周期：真实尾帧过期，保持FAIL

`control-stop-tail-restart-g305-20261113-r1`已终态；源码仍6857f38c，观察器9a8ac73c。
两板各两段1s源，共一次native建立/最终RELEASE；两段间未重建数据路径。
G305正式回调196/消费196、补零1、两次STOP尾帧各6/6；T301正式回调200/消费199、
补零0，第一段STOP尾帧3个仅消费2个、过期1个，第二段3/3。内容/重复/ISR回调错误0。
407个TX安全退休均UNCONFIRMED；最终公开池、原生队列、drain持有归零，credit2。
map、EEQ和STOP-only身份/资源检查通过，不抵消尾帧策略失败或原control-result FAIL。

T301首STOP accepted=7111489us、原尾帧界7211463us；tx_retired=7117599us。
最后一次成功消费返回7119885us，原due=7119616us；tail_done=7139857us，
expired=1、tail_result=-8。已交付帧错过原播放机会后按既有策略过期，不能计为空口
缺失或成功消费。当前记录没有逐次sink准入/唤醒时间，尚不能把等待归因于Host、
定时器或控制事务，也不以移动播放轴、缓存、r1、2ms或credit消除此FAIL。
第二段返回相对原due可达10118us，含回调返回时间，不是精确调度起点或WCET界。

实际源首末间隔：G305两段989636/989538us，T301两段1050002/999445us；每轮45s
只是采集窗口。首次G301角色双周期与本次均保留原control FAIL；语义2只分离已证
CRC/公开START窗口及STOP身份，不放宽尾帧过期要求。本次tail-independent-r1明确
失败，receipt仅boundary_safe=true、validation_gate=false，无复位掩盖。

只读重放`python3 artifacts/ws63-audio/stop-tail-restart-results-20261114-r1/review.py`
核验两角色map/EEQ/drain/tail共8份JSON逐字段一致（7个工具exit0、交换角色tail exit1
为预期真实失败），固件和原UART哈希保存在同目录result.json。未再次烧录/复位/采集。
接续保持STOP调度排障优先；新广播发现工作包先做隔离的标准/主机模块，不将其当成
修复尾帧或第三方互通。CANCEL、慢sink/故障超时、异常恢复、安全及长测仍未实板通过。


2026-11-14软件接续：已定位默认START/STOP控制路径仍有热printk的风险，复用控制
journal建立普通320B/10ms的同源OFF/ON隔离入口；不改变播放轴或过期规则。详细
实现、模型/SDK及后续硬件判别见[stop-control-output.md](stop-control-output.md)。
历史T301尾帧过期原因仍未唯一证明，不以编译/模型或打印移走宣布硬件修复。

## 2026-11-15 完整尾帧处置与受控慢消费者：软件契约

接续 `5213ccd7`，范围仍以 `16b2c50d` 的单对单无压缩 PCM 终端为准，goal ACTIVE。
现有首失败 v1 只保留第一项、其余明确 overflow，不能用总数闭合冒充逐帧证据。
现在在原有12个公开 RX 槽中增加处置元数据：序号、原绝对计划消费时刻、实际
决策时刻、consumed/cancelled/expired及原因。标记只在真实分支执行，复用既有时钟
读取，不增加 PCM 队列、credit或载荷副本。借用中的数据不能被观测器提前退休。

`audio_backend_stop_trace()` 为任务只读接口，generation/token严格匹配；回调仍
借用时返回 BUSY，错误调用不改输出。下一 START/配置/RELEASE被接受后不再可读；
它不是永久历史。端点在 STOP 完成事件中、有下一 START 前归档到固定元数据空间，
仅资源退休后输出 `CYCLE_STOP_TRACE/ROW`。元数据不足、fault或缺行不得判通过。
原 `STOP_FAILURE` 的 seen/overflow/result 和正常 DRAIN 判据完全保留。

隔离夹具 `--pcm-stop-sink-node 1|2 [--pcm-stop-sink-delay-us 120000]` 默认关闭。
两板镜像声明相同目标节点；每流仅首个非补零 DRAIN 尾帧，在现有任务消费回调内
调用一次 `osal_msleep()`（101～500整毫秒）。记录实际进入/返回和原due，不能用请求
的睡眠长度代替实际返回。该调用会延迟共享 Host 的任务工作，正是有意注入的故障，
不是纯CPU耗时、无线性能或产品优化。无 ISR 应用逻辑、无活动流打印。100ms尾界、
2s操作保护、60ms缓存、r1/2ms门槛、PCM/无线/credit均不改。其他故障/更新夹具互斥。

新只读工具 `stop_slow_evidence.py` 在设备运行前定义以下独立判据：

| 判据 | 目标慢消费节点 | 另一节点 |
| --- | --- | --- |
| 标准STOP/通道保留/再次START/最终RELEASE | 原协议及资源检查全部保留 | 同左 |
| 尾帧 | 至少2帧；首帧实际消费返回超原界，其余以drain-limit取消 | 全部正常消费 |
| 逐帧处置 | 每个eligible恰一条、原轴/序号/代次/计数一致 | 同左 |
| 原首失败 | reason4，seen=N、overflow=N−1，如实失败 | seen/overflow均0 |
| `controlled_trial_pass` | 仅证明受控超时被准确处理及安全回收 | 证明本轮对照 |
| 原 `normal_drain_pass` | **必须保持false** | 保留正常原判据 |

旧失败不重写。慢消费者试验不能证明 IRQ/抢占因果、空口结果、端到端时延、连续
质量、安全恢复或 M5。停止取消不是空口丢包，消费返回超界也不是按时消费成功。

软件证据：`artifacts/ws63-audio/host-stop-slow-20261115-r1/` 541/541、
`host-stop-slow-pool1440-20261115-r1/` 542/542，均 ASan+UBSan；关闭LeakSanitizer
的 ptrace 限制仍在。覆盖实际core/endpoint四种目标/节点组合、回调借用BUSY、
16bit序号回绕、输出不变、重复/陈旧键、正常CANCEL及下一START失效。
`stop-slow-model-replay-20261115-r1/` 保留真实主机执行输出和独立逐帧解析，明确
backend/时钟是假件，不是 RF。工具反例覆盖缺行/重复/孤立行、错轴/代次/目标/
实际返回、无效长度/构建选择；原正常验收器未改。

静态 SRAM 与栈分账：相对同 profile 的 rebuffer-wake selected320，正式core
instance从16776增至16968B，即+192B（12槽各16B）。默认端点/两周期/退休副本
均不增。仅慢消费诊断构建另加1376B元数据（端点344、两周期688、退休副本344），
不是PCM池。已分配组件SRAM输入段：默认113186B、慢消费114562B；前版112994B。
这不含填充、厂商栈/堆、任务栈、EM或完整平台峰值，不写成整机预算。
`stack-stop-slow-{selected320,trial320}-20261115-r1/audit.json` 保留ELF FUNC范围、
push后额外调整、未知间接/ROM及编译器报告：所选OPEN路径2832B（入口相加2864B）
不变；getter48B、delay32B、capture16B为自身帧，绝非全调用链/IRQ峰值保证。
Host仍8KiB/7KiB工程余量策略；需要实板水位，不以静态结果冒充硬件通过。

复现：`python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build`
及 `--pool-1440`；`python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'`；
正式工具用法、输入输出及设备影响见 `tools/ws63_audio/README.txt`。
本节定义时尚未新增实板慢消费结果；构建/软件索引和实际硬件结果分别追加，不能
把前版普通DRAIN/CANCEL的通过结果移植到此候选。加密恢复producer fence仍未证明，
原安全禁止项不解除；48k24立体声双向加密/低时延/AUTO及原M0～M5继续未完成。

2026-11-15软件终态：953工具测试及11个SDK构建通过（9个普通/空ISO/更新/高格式
回归、2个慢消费候选），同一组件输入与541/542模型快照一致。软件证据索引为
artifacts/ws63-audio/stop-slow-software-20261115-r1/index-r2.json，发布提交见同目录
release-binding.json。归档器首版误用build式SHA记录创建index，独立验证拒绝，
index.json及index-format-failure-r1.json保留；r2仅修正索引schema，未修改源、
固件、日志或判据，设备尚未执行。旧3份tail JSON逐字段重放相同（含原FAIL）。

## 2026-11-15 同源普通回归、首个慢消费原FAIL及后继修订

2aa530af源码的G301/T305与G305/T301普通320B/10ms两轮均已终态：802正式有效
回调/802消费，39个尾帧全排空、0尾帧过期/取消/补零/内容/重复/ISR错误。821个
TX安全退休全UNCONFIRMED，非空口成功。资源、live map及通道复用通过；两份
原control-result总FAIL保留。每端两段约1s，45s只是采集窗口；不是长期质量通过。

同源码首个慢消费G301/T305原负例门控FAIL，保存在
control-stop-slow-slow320-g301-20261115-r1/slow-independent-r1.json及原receipt。
目标G301两STOP共12尾帧：2个回调超原界返回、10个drain-limit取消，实际任务
睡眠墙钟129534/130114us。完整原序号/轴/实际决策已存档。原首失败各seen6/
overflow5不改，原正常DRAIN判据始终FAIL。对端STOP到达时eligible0，正常原
STOP通过、无注入/无处置行；新解析器误要求对照端非空，导致负例总门控失败。

观测语义2只修正这一错误要求：目标端仍须eligible>1、确实超界、一条late-return
及N−1个原期限取消；对端eligible0时须records/计数/消费时刻均0、无孤立行、
无注入，且原正常STOP/通道复用/资源全部通过。输出独立
nonempty_control_tail_exercised=false，不能冒充完成非空尾帧覆盖。新增空集合、
缺行伪空、孤立行和目标端伪空反例。固件/capture的仪器版本1不变，分析输出
version2。另存slow-independent-r2.json与boundary-review-r2，不覆盖原FAIL或
normal_drain_pass=false；只是有证据的受控超时/安全实验边界，不提升质量。

此负例共397正式回调、387消费，其中2次超界消费不能计按时成功，10本地取消，
20次补零。G301原生固定队列满2次，233 offered=223 copied+8 STOP blocked+2 full，
233均freed，223副本均return；不扩大队列或隐藏丢弃。原生错误0不能解释全部差额
为空口丢包。初始汇总遗漏full项而标链不闭合的原记录保留，
native-accounting-supplement.json补全方程。三轮原UART/固件/报告147SHA索引见
stop-slow-initial-hardware-20261115-r1/；该同源负例尚未交换角色，不记为双角色完成。

后继修正还处理独立只读API缺陷：STOP后新START已被接受，后来STREAMING故障
进入FAULTED时，仅检查历史stop_status键可能重现旧观测。新增真实START→
backend fault→旧键反例在2aa核心断言失败（stop-trace-key-red-20261115-r1）。
getter改为同时核对当前单调operation token，接受新操作后永久失效该旧键，
不增加RAM/时钟调用、不改状态转换/播放/资源/原首失败。失败输出不变。
该反例不是原生资源故障复现，也不是安全恢复producer fence证明。
后继541/542 ASan+UBSan与954工具测试通过，构建/源码绑定见后续软件索引。
本段硬件源码仍2aa，后继源码的实际硬件结果单独记录；所有旧FAIL及M0～M5保留。

后继软件已终态：541/542 ASan+UBSan、954工具、11SDK及4份真实模型输出独立
解析通过，stop-trace-key-software-20261115-r1/index.json核验8204SHA，提交绑定
见release-binding.json。9普通配置部署bin/sign/pkg及ALLOC布局相同，但严格
ELF/PT_LOAD false完整保留；这不是新硬件执行。静态SRAM/OPEN与前版相同。
新源码慢消费双角色尚未执行，安全恢复producer fence/高目标/AUTO及M0～M5仍未完成。

## 2026-11-15 c8da37b8 慢消费交换板号：受控结果与质量严格分报

新源码两轮control-stop-trace-key-slow320-g{301,305}-20261115-r1均已终态。
每轮两端两段真实START/STOP，在两段之间不复位、不RELEASE；终段才RELEASE。
实际live map、正常协议/通道复用、native/public资源及credit检查通过。两份原
control-result、原stop_tail观察均FAIL，保留；独立语义2的controlled_trial_pass
通过、normal_drain_pass=false，不能改称正常按时DRAIN或质量通过。

目标始终应用node1/G：两块物理板各注入两次，实际task延迟129272～130085us，
没有把120000us请求值当作实际值或纯CPU耗时。25个已交付尾帧逐条关联原代次、
STOP token、SDU序号、绝对计划due及实际决策：4个已借用回调超界返回(reason4)，
21个原100ms drain-limit取消(reason3)，0尾帧过期；每个STOP原首失败seen=N、
overflow=N−1及result−8保留。已经返回的4帧虽进入consumed统计，不能计按时消费。
对端4个STOP均eligible0，明确nonempty_control_tail_exercised=false；非空正常
尾帧对照为前驱2aa的39/39，不能把空集合充当该覆盖。

两轮正式有效回调792、消费771（含上述4次迟返回）、回调后取消21；内容/重复/ISR
错误0，补零39。TX865全安全退休UNCONFIRMED，非空口确认。原生RX offered864、
freed864，其中copied844、STOP blocked16、full4；844副本全return，52次服务STOP
取消，792正式，即864=16+4+52+792、792=771+21。原生错误1和TX→RX入队之前差额
继续UNKNOWN，不能用计数相近逐帧定因。39补零未在本轮全部逐帧结案，不归为39
次无线丢失，也不扩大原生队列。Host有限水位最高3400/8192B、overflow0，不是
所有加密/异常/IRQ路径的栈上界。

真实源首末：node1四段989475～989723us、首帧至源关闭999376～999624us；node2
四段1130019～1189510us、首帧至源关闭1139808～1199595us。远端等待STOP时源
仍运行，不能宣称每段精确1秒，更不能把每轮45秒观察窗算持续PCM时长。
时间差仅使用同一板TCXO；未做跨板校准或逻辑分析仪E2E，不能据此判30/100ms
端到端门槛。此为100ms本地tail TIMEOUT，不是2秒整个操作超时FAULT的硬件覆盖。

实板原UART、构建/烧录/reset命令、软件manifest引用、完整结果及独立逐帧校验见
artifacts/ws63-audio/stop-trace-key-hardware-20261115-r1/summary.json和index.json
（99项SHA）；固件源码c8da37b8ca3f900c488cd5cab3c9fd36915b795b，文档发布提交见
同目录release-binding.json。固件签名镜像如下，ELF/map/原始bin在同目录构建manifest：

| 应用节点 | 构建路径（artifacts/ws63-audio下） | sign.bin SHA-256 |
| --- | --- | --- |
| 1 | build-stop-trace-key-slow320-node1-20261115-r1 | `70e96bf9f5a7277293dc71e9986f1796cda7b33663a6dc75a208d10fe1f9042e` |
| 2 | build-stop-trace-key-slow320-node2-20261115-r1 | `fc5f5fdcc55bb8ff9be823e81f812a7538f03b6f736d9cdae59008d2daabad52` |

只读复现（不访问设备）：
```sh
python3 tools/ws63_audio/stop_slow_evidence.py artifacts/ws63-audio/control-stop-trace-key-slow320-g301-20261115-r1
python3 tools/ws63_audio/stop_slow_evidence.py artifacts/ws63-audio/control-stop-trace-key-slow320-g305-20261115-r1
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/stop-trace-key-hardware-20261115-r1/index.json
```
重新构建用README原baseline参数加 `--pcm-stop-sink-node 1`，
精确argv见两构建manifest.driver_command；烧录/复位/采集argv见各receipt.flash/
capture.command及保存driver.py。重做须新输出目录、核对设备及安全退休边界，不能
覆盖旧证据。两板目前完成RELEASE、资源静止，无活动采集；不为整理再次复位。

未覆盖：node2/T实际慢回调、远端STOP时仍有尾帧的慢消费组合、2秒操作超时仍
引用的硬件故障、断链/远端复位/安全异常恢复、加密慢消费及完整普通SLE。旧键
START后故障失效目前是实际core主机反例/修复，不能称已注入硬件故障。原补零
逐帧归因、窗口/漂移/播放预算、0x25/26真实更新/AUTO、高配置立体声加密/低时延、
发现/配对历史持久化、第三方及长测门槛继续未完成，范围16b2c50d和goal ACTIVE。


2026-11-17 接续：保留ISO的加密媒体重绑定发布前门禁已补齐。旧队列为空不能独立
证明child/crypto仍有效；media更换回调/代次前复核LINK_READY/owned/未退休/未停止、
父代次及private crypto健康，失败保留旧状态。最初pre-OPEN仍走父鉴权，不要求尚未
存在的child；TX路径按实际关联检查，不把RX-only门禁模型声明为单向硬件支持。
20×2角色实际service C模型、公开core/native跨STOP→START与旧事件隔离、868/869
ASan+UBSan、1213工具、四SDK通过；无新硬件，不解除secure320 restart/恢复限制。
详细证据及失败/夹具边界见secure-pcm-entry.txt最新节。STOP仍保留通道，RELEASE才
解除；原DRAIN/立即取消语义、历史尾帧FAIL及M0～M5/高格式低时延门槛均不变。


## 2026-11-18 普通PCM播放唤醒接入：修正STOP前已逾期的归因

承接3f9d89d8保留的轮5/T305失败，重新读取同一份原始UART的STOP_FAILURE，而非只看
STOP_TAIL计数。独立复核确认first_decision_proved/evidence_complete=true、原STOP仍FAIL：

| 本板TCXO事实 | us |
|---|---:|
| 前一次sink进入 |7608934|
| 失败帧seq109的固定计划播放 |7611022|
| STOP接受 |7623880|
| 第一次core poll / 过期决定 |7623903 / 7624055|

本地cursor的帧期限是原due+10000，不是STOP后的新期限。STOP接受比due晚12858us，
已经越过一帧边界；第一次决定只在接受后175us。前次sink到决定15121us。该事实说明
尾帧被计入DRAIN时已经逾期，不能把整段等待归给排空、误称无线丢包，或通过延长尾帧
期限“修复”。stop_tail_evidence在旧分类之外增加at_stop_accept独立字段，保留原FAIL。
它没有给出此前等待属于哪个任务/IRQ/控制步骤，也没有完整源端时间或E2E时延证据。

实际源码的独立缺口：arm_stream_deadline只有PLAYOUT_TRACKING/RECEIVE_BUDGET实验
才读取audio_backend_next_playout；本轮BODY固定播放轴也存在，却只用source绝对周期
唤醒，源相位和播放相位不同就会增加可避免的等待。该缺口有直接C模型反例，不等同于
证明它独自解释15121us墙钟。普通Host调度、不可抢占工作和RX/重组缺口继续独立排查。

最小修复：普通PCM也复用已有next_playout查询，从source和现有绝对播放目标取min；
原定时交付模式仍纳入已有receive目标。STOP仍走原arm_stop_deadline；无axis继续source，
取消/FAULT/旧代次仍走原保护。仅增加早唤醒，早到的源任务不生成额外PCM；不移动播放轴、
r1、2ms、缓存、100ms消费/STOP界、credit、PHY/时隙/标准SDU或安全策略。没有启用
实验性漂移跟踪/接收预算，也没有新增队列/任务/PCM池。有限Host等待仍可能导致过期。

新增pcm_playout_wake_version=1与冷PLAYOUT_WAKE version=1声明，用于绑定编译策略。
0为历史无专用声明，不能据此推断所有旧固件都source-only（旧tracking模式已有min）。
捕获器在I/O前核对两端同版本、准确复制构建字段；普通/BODY分析独立核查marker，
拒绝缺失、重复、未知/错误类型、混合代次和静默降级。marker不是响应上界或时钟校准。

验证：复用test_pcm_playout_wake，新增10/20ms固定轴模式，实际core/endpoint及其选中
定时器驱动450s模拟，双身份、无漂移跟踪、序号回绕、丢失和DRAIN。先在旧源码上
2/2红测复现source-only arm，再修复通过；建模7471us Host等待能消费，>一周期等待
仍过期，绝不放宽原判据。原±500ppm tracking/receive-budget模型独立保留，不能说固定
模式已支持漂移跟踪。传输/时钟/定时器仍是模型，不是450s或小时硬件运行。

最初完整模型两项duration/hour按旧“先源、后public”驱动顺序断言source-only timer；
按实际Host public→producer→flush顺序修正测试驱动，计数/期限断言不删不松。完整
ASan+UBSan最终640池1128/1128、1440池1129/1129通过，工具1308/1308。LSan因ptrace
限制关闭。保留旧红测、最初失败和/tmp配额导致的编译失败；按授权仅清理已结束的本任务
临时对象，保留原源码/日志/JUnit、失败duration/hour二进制及cleanup receipt。

SDK：新BODY node1/2和普通opaque PCM node1共3个SDK/原有链接检查通过，普通固定
策略也要求实际arm_stream_deadline→audio_backend_next_playout→native timer边界。
固件/C/头文件/配置与最终候选一致；SDK快照唯一差异是未编入固件的tests/test_pcm_duration.c
在构建后补了上述Host驱动顺序，具体旧/新SHA写入review，不冒充全部432文件完全一致，
不为无固件输入变化重复3次构建。最终模型432输入一致；提交后绑定所有生产输入。

组件已分配SRAM输入115002B（可写114974B）不变；非SRAM BODY node1/2为239171/
239301B，opaque node1为234242B，含TCM不是纯Flash。不是厂商/堆/EM/任务栈总预算。
arm_stream_deadline32B、next_playout32B入口帧，原8KiB Host栈和7KiB工程门槛不变；
不把静态帧或软件模型当作异常/安全/ROM/IRQ峰值界。本软件小里程碑尚无新HIL。

证据根artifacts/ws63-audio：fixed-playout-wake-software-20261117-r1（red/、green-test.log、
focused-test.log、original-failure-review.json、review.json及编译/cleanup证据）；
host-fixed-playout-wake-640-20261118-r3、host-fixed-playout-wake-1440-20261118-r1；
build-fixed-playout-wake-{body-node1,body-node2,opaque-node1}-20261117-r1；
stack-fixed-playout-wake-node1-20261117-r1、node2-20261118-r1。准确argv/sign/ELF哈希
见manifest，命令/依赖/非设备模型说明见tools README的ordinary wake段。

下一安全边界对照既有f78源相位BODY与新固定轴wake候选，固定轮数/角色互换。继续分别
统计正式交付、实际消费、补零、过期、STOP取消、TX退休/credit和UNKNOWN，不以没有
一次STOP过期就宣布所有调度根因解决。冷hex记录完整性、NO_CREDIT真实现场、BODY
保留通道再START、正式r1/同步预算、真实更新/AUTO、安全/恢复/SLE/高格式/长测仍未完成。
原M0～M5和新版目标不降级，完整goal仍ACTIVE。

软件证据索引fixed-playout-wake-validation-20261118-r1/index.json共4206项，复核通过；
SHA256 `b38d555511b5c1c4983333f61deab4c3b4c7eef6a16441a1838a1c3f653fb7b0`。
提交后release-binding.json记录生产输入逐blob核对及唯一未编译测试快照差异。


## 2026-11-18 e9e7608c 两板有限验证：矩阵在旧固件第4轮中止

预定8轮而非事后挑样：legacy G301、fixed G305、fixed G301、legacy G305、fixed G301、
legacy G305、legacy G301、fixed G305。legacy为f78c9fa3 BODY候选，fixed为
 e9e7608cd2e88057eda00dc0dc378268ee796a9c 的普通source/playout min唤醒候选。
两端320B/10ms、60ms、2credit、secure fresh-pair及相同无线配置；1000ms配置源、30s
观察窗。沿用应用分区烧录/nRESET授权，无E310/LA/I²S或Hub操作。

实际完成3段媒体窗口；第4轮旧固件父连接阶段FAIL，保护规则停止整个矩阵，无自动
重试或额外复位，5～8未执行。不能把本次写为8轮通过或完整A/B实验：

| 媒体分组 | 轮次 | 生成/提交/拒绝 | 正式交付/消费 | 补零 | native错误 | eligible尾帧/消费/过期 |
|---|---:|---|---|---:|---:|---|
| legacy G301 |1|206/205/1|195/195|7|7|11/11/0|
| fixed 两角色各一次 |2|405/403/2|387/387|10|9|20/20/0|

六个正常媒体端内容/重复/尾帧取消/消费cursor跳过均0，池归零、两credit恢复；
24个抽样正式callback CRC独立复核。三段first-TX/RX BODY字节、ordinal/N/内容关联
通过，仍不是唯一RF封装证明。新固件20个正式已交付尾帧全按原轴消费、两端各一角色，
是有限正面证据，不证明历史调度等待全部解决。两组曝光不等、样本短，不能推断新固件
降低丢包/NO_CREDIT或达到99.9%；所有原control aggregate仍false，TX608提交仍
UNCONFIRMED，不改为空口ACK。native错误、STOP后RX及补零不做一一空口归因。
源实际first→last989341..1049887us，不是30s持续PCM；无端间时钟直接相减或E2E认证。

新固件4端计时器fired为214、109、198、124（合645），legacy两端108、110；
配合version1声明、精确ELF调用和C模型支持“实际启用更早的播放wake”，不把数量当
逐帧调度或响应上界。记录Host checkpoint最大3860/8192、overflow0，非峰值安全界。
无缓存、r1/本地2ms、credit、PHY/时隙或内容校验放宽。

第4轮：两端均legacy。G305仅CONNECTION id65535/state2/reason0，stage4的
prehost_parent_down；T301先id0/state1，再id0/state2/raw reason28、INFO status0x2，
stage5失败。不能把T称为never-CONNECTED，也不照搬Bluetooth的reason解释。
两边均未附着PCM/创建IOB，无SOURCE_RUN/START；这是普通SLE启动失败，不是本轮
PCM期限/播放错误。G305复用prehost_failure_evidence.observe的never-CONNECTED
局部退休检查全通过；T保留其真实connected→disconnected路径，未套用错误的通过语义。

两边PARTIAL_CONTROL_RETIRED acquired=pcm_attached=0、HCI queue pending0、command
submitted=retired=1/pending=fault0、timer created=deleted=1/pending=failures0。
这些是已观察的局部清理，不等于已证明整个Controller或自动安全重连。

序列复位是待查线索，未定根因：reset命令的host/UART边界显示T的CONNECTED字节
是在两条reset命令结束后才收集；USB/调度延迟及物理edge无界，无法确认旧对端在复位
窗口中实际连接，也无法排除别的首次建链异常。未据猜测改夹具、加延时或重新跑成功样本。
原FAIL/原始UART/上下文/过程边界保持。最终板端停在第4轮legacy候选的prehost故障后，
没有新的活动PCM或IOB，也未额外装回新候选。

证据：artifacts/ws63-audio/fixed-playout-wake-hardware-20261118-r1/matrix.json与driver，
control-fixed-playout-wake-01..04-*、8份flash receipt。独立回放
fixed-playout-wake-hardware-review-20261118-r1/result.json（只聚合3段）、prehost-failure.json
分别记录正常媒体与第4轮真实失败；不在媒体分母中把未启动窗口当作收到0帧。
硬件证据索引fixed-playout-wake-hardware-validation-20261118-r1/index.json共177项复核，
SHA256 `bf87ff441eceb2fba72e975391f51151e229c3d508f6ef10ce76b106d69ece86`；绑定4206项
软件索引及source commit，复现命令/固件SHA见各manifest/flash receipt。

当前结论：普通固定轴唤醒缺口的软件修复及两角色有限数据面成立；整矩阵、首连接/
自动恢复、STOP完整负面/长测、同步r1、校准时延、高格式、AUTO、安全/SLE/第三方与
M0～M5仍未完成。下一核查首次连接失败及旧资源静止后的连接管理恢复，再以独立
campaign接续角色/重复验证，不改写本次中止矩阵、不把问题转成新的长期前置阻塞。

2026-11-19 标准周期 BODY SDK 两代正常流（有限硬件）
-------------------------------------------------
源码65283b17，观察器feedee9e；四轮两角色各两次START/STOP共16段1s源。
同一native/crypto/节点的32实时检查点确认中间STOP保留关联、第二START新媒体代次
和RX epoch、计数继续；64个eligible尾帧全消费、取消0，最终8次RELEASE资源0/
credit2/CPU恢复。不是opaque路径，不是1000循环/故障恢复/完整安全证明。
正式=消费1328但补零236、Host迟到及12个原生错误仍FAIL；首轮退休观察器6→
严格声明8事件的纠正保留原失败和SHA独立重放，未改变尾帧策略/时序/无线。
完整按轮/按代记录、命令、固件和边界并入sync-frame-contract.md最新实板节及
artifacts/ws63-audio/body-restart-hardware-20261119-r1/。旧18帧/取消与历史FAIL不变。

2026-11-20 标准周期BODY CANCEL软件入口（与旧opaque实板分开）
先核对HEAD1eddb994与活动进程：无构建/设备实验；两板C正常退休。不覆盖原
.gitignore/20无关文件。旧P的少量同板R1_RX_CHAIN显示入队到Host取出及取出到
投影均可能等待；这不是新优先级/超差容差的根因依据。C四轮质量负面保持。
为继续M3正式协议闭环，复用已有本地AUDIO_STOP_CANCEL，开放到exact periodic
BODY retained relay/ready；不重写STOP，不新增线上标志。两端声明CANCEL2，
只有应用node1为本地CANCEL，应用node2接收标准STOP仍DRAIN。STOP关联保留、
再次START与RELEASE分工不变。排除Controller提供器/Host接续/慢sink混合。
body_restart_evidence显式检查策略：mode0要求两代DRAIN且无CANCEL标志，保留
version1/tail_drain；mode2复用cancel_observation核本地取消/对端DRAIN、非空尾帧
及代次，报告version2/tail_cancel。未声明/重复/不匹配仍FAIL，不改质量判据。
真实C端点/core/service channel/周期BODY/native RX FIFO组合新增CANCEL目标，
两无线角色×两应用节点加原DRAIN共8 sanitizer通过。每代100完整SDU，99正式，
最后一帧为STOP准入关闭；本地CANCEL时已交付但未播放的尾帧单独取消，正式
交付=消费+取消，DRAIN仍99消费/取消0。再START使用同native path，旧代API和
完成被拒，RELEASE归还全部池/credit。Controller/TX/时钟/peer/安全仍夹具。
1522工具回归通过，含精确build范围/匹配pair/错版本/无真实取消/错对端策略拒绝。
初次测试编译字段名及旧DRAIN-only末态断言错误均保留在body-stop-cancel-software-
20261120-r1，未烧录这些测试输出。两SDK/新硬件待执行，不能追认旧opaque结果。
下一固定4轮G301/305/305/301、两代名义3s，40s仅观察；原P所有媒体/无线/时限/
F/D/credit不变。以当前C匹配旧ELF/Flash先读退休13字段，安全后立即实板，不追加
无关软件前置。源实际时长/正式/消费/取消/补零/原生错误/UNCONFIRMED及资源分账。
仅软件里程碑，不扩大能力，不关闭M0～M5/high format/low latency/AUTO目标。

2026-11-20 BODY CANCEL SDK冻结
组件41f55098，455文件匹配提交及两构建source，两个SDK和各70项链接审计通过。
配方tools/ws63_audio/configs/pcm-body-stop-cancel.json冻结四轮及镜像/manifest/ELF
哈希，构建命令/源身份在body-stop-cancel-sdk-20261120-r1；这不是实板或质量通过。
先匹配当前C旧ELF/回执做退休预检，再立即执行固定301/305/305/301。终态必须
保持正式周期BODY、实际本地CANCEL与对端DRAIN、再START和RELEASE资源证据。

2026-11-20 标准周期BODY CANCEL固定四轮实际结果

实现41f550983450a66cacf656496a21c491b04ed7e1，矩阵88779522，正式配方
 tools/ws63_audio/configs/pcm-body-stop-cancel.json。
G301/T305、G305/T301、G305/T301、G301/T305均执行一次，无重试。每端两代名义
3s源；16段实际首末产生2,989,961..3,060,739us，合计48,218,160us跨端源段时长。
40s只是每轮观察窗口，不称持续40s PCM。C/U提供器均OFF，普通P时钟/源调度及
320PCM/323BODY/MIC4/TXPD327、F=B+4/D=F+3/P0=B+2、60ms/r1/2ms/credit2/无线不变。

本轮通过的局部性质：
- 四轮正常标准协商、真实安装/读回、正式native RX→周期BODY→应用回调/数字sink。
- 八次应用node1本地CANCEL、八次对端标准STOP/DRAIN，声明与实际策略相符。
  16个尾帧窗口eligible47：本地28全部cancel_after、消费0；对端19全部消费，取消0；
  cancel_before/expired均0。首次STOP保留关联、同native路径再次START，最后RELEASE。
- 3550正式有效帧=3522实际消费+28本地取消；内容/重复/ISR回调错误0。64份有界
  正式回调CRC独立再生匹配，8端首TX/RX BODY及最终TXPD/SED/合法前后字节匹配。
  取消不计成功消费，不当无线丢失；没有新增STOP报文标志、共同最后SDU或同步停止。
- 4555native接受=编程=安全退休=Host取回，均UNCONFIRMED。公开完成另282expired/
  1failed=4838公开接受，源4838产生，无公开拒绝。1failed在第2轮T301最后source
  scope归为clock_sample；没有该次完整first4逐票错误快照，具体内部原因仍UNKNOWN。
  它未原生接受，不当空口失败、超时或硬件flush。native cancelled/expired0。
- 八个终态匹配ELF/flash快照全部13字段0、公开credit2、CPU恢复，无活动设备进程。
  从STOP接受到本地尾帧处置1,634..3,745us、STOP完成59,663..72,494us；对端DRAIN
  对应10,127..23,198us与10,146..23,215us。均为同板有限墙钟，包括IRQ/抢占，
  不是纯CPU、跨端延迟、共同停止时刻或最坏保证。CANCEL完成仍等TX安全退休。

保留的失败/未覆盖：
- 四轮原总结果全部FAIL。1216补零、337Host准入迟拒、622派发晚、7原生错误分账；
  没有逐帧将全部缺口归为空口丢包或逐补零结案。全周期时间join/按期限交付未通过。
- 最后source scope共2418job，2406超原3ms预算，max10358us；不能用平均值掩盖。
  144有限Host水位记录max3924/8192、overflow0，relay4KiB水位未测；不是完整栈界。
  组件SRAM输入137728B与P相同，入口pcm_endpoint_poll_owned48B、clear_receive32B、
  source_job_report96B、audio_request_stop本体0B；不含完整ROM/IRQ/厂商/堆/EM/任务栈。
- 物理板各交换G/T两轮，但应用node1始终G且是CANCEL发起者，node2始终T/DRAIN。
  没有独立交换应用角色与无线G/T；T端主动CANCEL未执行。8个C组合模型中的两角色/
  两节点覆盖不能替代SDK实板。后续用正常SDK G/T协商并核对真实role，禁止调试器
  改env角色。当前audio_control.c普通连接gt_negotiate=G_CAN_NEGO、广播=T_CAN_NEGO，
  此模板导致混杂；本机sle_device_discovery.h声明独立的G/T可协商与不可协商枚举。
  下一在原计划内解耦并实测，亦用于判别原G/node1迟到关联，不盲加轮询/改优先级。
- 唯一空口封装/RF（E310仍309）、Hi3322/3372或GT-TE互通、校准E2E、异常/安全
  恢复、普通SLE新完整回归、高格式低时延/AUTO/长期运行与M0～M5继续未完成。

证据与复现：
 artifacts/ws63-audio/body-stop-cancel-hardware-20261120-r1/
 review.py用各campaign冻结的实际观察器重放，与四份原control-result.json完全相等；
 summarize/transport/boundary/context/cost/layout/preparation/tx_reject/cancel_review保存
 各自范围与分账。memory_review对实际ELF/map复算；seal核四轮安全终态和计数、
 镜像/455源文件身份，并核旧P/C原UART/FAIL锚点。2563文件SHA全部匹配。
 input-sha256.json自身SHA256：
 71751f8c69cc445e61f0284e4cc62baf2b849dfcb4065cf6f85dd705d9959467

只读重放（不操作设备）：
 python3 artifacts/ws63-audio/body-stop-cancel-hardware-20261120-r1/summarize.py
 python3 artifacts/ws63-audio/body-stop-cancel-hardware-20261120-r1/cancel_review.py
 python3 artifacts/ws63-audio/body-stop-cancel-hardware-20261120-r1/seal.py

构建/烧录/复位/采集实际命令与串号在body-stop-cancel-sdk-20261120-r1/build-driver.py、
readiness-body-stop-cancel-20261120-r1/{matrix-plan.json,round-driver.py,round-01..04.json}；
flash/control/snapshot-body-stop-cancel-*保留镜像、UART、ELF绑定、原FAIL和资源读回。
Signed SHA256 node1：585b1009f219f904d70341be5e23a070808c32e2641beeab3af090a6b82b1cc9；
node2：d7481e42d40a56e46eafb4980b8c639570085f9bf6f4e1720e636413859dbef3。
主机8实际C ASan/UBSan/default-LSan、1522工具、两SDK/各70链接审计，与以上四轮
实板分别成立。仅有限正常CANCEL/复用实板里程碑，不推广新无线/格式/恢复能力。

2026-11-20 应用角色与无线G/T解耦：软件契约

复核HEAD960770f2及既有S四轮：物理板虽交换，node1/client始终G且本地CANCEL，
node2/server始终T且对端DRAIN。不能据此声称T主动CANCEL已实板验证，或把G迟到
直接归因无线角色。本阶段保留S全部FAIL，不改BODY/PCM、F/D、缓存/r1/2ms/credit。

本机SDK sle_device_discovery.h的announce_gt_role明确有0T可协商、1G可协商、
2T不可协商、3G不可协商。connection_manager.h对gt_negotiate只注释是否进行G/T
交互，不是该enum的类型声明；前文将gt_negotiate=G_CAN_NEGO称为固定请求G过强。
实际值1保持原样，不把2/3写入这个字段。旧S node1 ELF：
 sle_default_connection_param_set 0x38801a将结构+2原值打包后传private API；
 evt_task_gle_initiate_gt_nego 0x34ab3c、evt_task_gle_adv_gt_nego 0x346f78
 有两端0..3协商分支，支持继续通过正常API做判别，不能只凭API接受声称结果。
证据对象为build-body-stop-cancel-node1-20261120-r1/linked.asm及原ELF，后续
candidate-freeze记录哈希。不是Hi3322/3372 ABI移植，也不是RF/第三方证明。

build_audio.py新--pcm-client-radio-role G/T默认不选；仅原retained secure relay/
ready BODY CANCEL允许。只令node2正常广播T_NO_NEGO/G_NO_NEGO，node1连接字段1
不变。audio_control_radio_role.h集中选择；LLCP真实bind后、鉴权/IOB前在Host任务
一次报告APPLICATION_RADIO_ROLE，并核真实role，不符走既有fail/断开退休，绝不
改Controller/env角色。标记不是协商报文，不参与媒体时限或热路径调度。
manifest/campaign显式版本1和client G0/T1配对；版本0角色-1不声称请求G成功。
application_radio_role.py核声明、实际LLCP/代次/ACB、冷边界顺序及READY角色；既有
observer再核native TX/RX、首BODY、retained安装身份及STOP/START。缺证据FAIL。

1526工具测试通过，含真实C头文件配本机SDK enum的默认/G/T三种编译执行，冷日志
两应用节点×两无线角色、错误READY/代次/中断/重复/缺失及build/pair准入。初次
fixture少include与缺少原relay依赖，随后复用selected_relay修正；不是硬件失败。
不重新跑未修改的core组合而冒充新硬件。原8个ASan/UBSan/default-LSan BODY
DRAIN/CANCEL结果保持原范围。输出application-radio-role-software-20261120-r1。

下一立即构建两个client=T候选，冻结node1物理序号301/305/305/301四轮，每端两代
名义3s，观察40s。node1实际应T且本地CANCEL，node2实际G且DRAIN；仍用正式应用
PCM内容/消费/资源检查，保持所有质量FAIL。client-serial选的是应用node1而非G。
角色不符或未安全退休则停，不以调试器改角色/强清资源重试。SDK、硬件尚未执行。

首次801c07dd SDK node1在新compiled-marker检查失败即停止，未烧录。CMake后续
统一设置audio_control/entry定义覆盖了提前的per-source append，导致选择未进入
固件；已改入既有AUDIO_CONTROL_DEFINITIONS单一列表。失败构建/日志保留r1，
新两SDK使用r2；不能将这次编译选择遗漏当在线协商失败或悄悄复用旧镜像。

2026-11-20 client=T候选冻结
r2组件9ee429b3，456个C/H/component文件与提交及两SDK source逐项一致；两个
SDK及各70项既有链接审计通过，manifest显式角色版本1/client1、CANCEL2、U/C OFF，
compiled角色标记匹配。配方tools/ws63_audio/configs/pcm-body-client-t.json冻结
完整镜像/ELF/manifest哈希、四轮client301/305/305/301；G为对端，非client别名。
证据application-radio-role-sdk-20261120-r2；r1失败保留。仅构建，不是在线协商或
实板T主动CANCEL结果。下一执行旧S资源预检及固定矩阵，不追加其他纯软件前置。

2026-11-20 T应用发起端实际硬件结果（固定4轮，执行3轮后按规则停止）

实现801c07dd，CMake修复9ee429b374680fa29faef1e42d21dc5aee4d64e5，冻结7b4537b6。
配方pcm-body-client-t.json原四轮client301/305/305/301；实际执行前三轮，无重试。
node1/client真实T分别301/305/305，node2/server真实G为305/301/301。正常SDK协商、
冷LLCP角色、READY及native TX/RX/retained身份均一致。连接gt_negotiate保持1，
未写Controller角色。旧S与本轮OPEN除正常instant外字段相同；PCM320/BODY323/
MIC4/TXPD327、P0=B+2/F=B+4/D=F+3、60ms/r1/2ms/credit2及无线参数均未改变。
本机正常SDK能够得到T应用客户端/G应用服务端；显式--pcm-client-radio-role G
新分支仅C头边界验证，未单独SDK/实板。旧S的G客户端结果保持原范围。

前三轮正式RX/数字消费/本地取消/补零：
  1 T301(node1):579/569/10/18；G305(node2):443/443/0/156。
  2 T305(node1):577/568/9/20； G301(node2):433/433/0/161。
  3 T305(node1):600/590/10/1； G301(node2):271/271/0/322。
这些是各板接收侧计数，交付率分母应取对端对应源/代次，不能拿同板产生数相除。
合计2903正式有效=2874实际消费+29本地STOP取消，内容/重复/ISR回调错误0。
48份有界正式回调CRC独立再生一致，6端首BODY与真实TXPD/SED/合法前后字节匹配。
678补零、111Host准入迟拒、357派发晚、7原生错误分别保留，未逐补零归因，
UNKNOWN不改称空口丢包。三轮质量均原FAIL，完整周期时间join/交付率仍不通过。
较多迟拒仍在G（现为node2）：G push25/52/34、dispatch125/114/77；T push0、
dispatch18/22/1。旧S的G是node1，本轮G为node2，缩小了应用/无线角色混杂；
批次并非交替A/B、无线环境未受控，不能据此宣称G角色或某单一阶段就是根因。

STOP局部性质：六次T本地CANCEL均有非空尾帧，29帧全部cancel_after，消费0；
六次G对端STOP实际策略均DRAIN，13帧实际排空消费，cancel_before/expired0。
全部12次STOP→READY/关联/再次START或最终RELEASE的正常控制、retained ISO、
原生停止、journal及公开资源检查有直接证据。没有添加共同最后SDU或标准报文标志。
第3轮G301第一段eligible=0：这是合法空尾帧STOP，但不满足冻结矩阵要求的每段
非空DRAIN覆盖。原formal.tail_cancel/periodic_restart_lifecycle_observed因此FAIL；
不修改观察器/原结果。第4轮按stop_rule未执行，也没有临时补轮挑成功样本。
主驱动在判据处退出，未halt/强清/复位。独立coverage-stop-retirement.py先要求
仅该非空覆盖检查失败，且全部正常STOP/START/RELEASE、原生退休与公开资源已
证明，再用匹配镜像/ELF/flash回执读13字段。六端终态全部0、credit2、CPU恢复。
该补充只证明安全退休，不追认第3轮矩阵通过或非空DRAIN已执行。

资源与预算分账：
- 源3622产生=3621公开接受+1API拒绝；源首末跨度12段为2,989,798..3,040,976us，
  合计36,134,515us跨端源段。每端两段名义3s，40s只是观察窗口，不算持续PCM时长。
- 3403native接受=编程=安全退休=Host取回，均UNCONFIRMED；native取消/到期0。
  公开完成3403UNCONFIRMED+213本地expired+5failed=3621。最后源scope记录197
  expired、5busy（本地下交前），另16expired未由末段scope逐票覆盖；first4错误
  样本不能证明全部内部失败位置。failed/busy不是空口失败，TX未确认不伪报成功。
- 末段source job1808，1768超原3ms预算，max11441us；这是有限同板墙钟，包含IRQ/
  抢占，不是纯CPU/WCET。较小角色元数据/镜像变化没有解决Host等待或PCM质量。
- 109有限Host水位点max4484/8192B、overflow0；relay4KiB水位未测。组件分配SRAM
  输入137728B不变，control_poll本体352B、endpoint poll48、clear_receive32、
  source_job_report96、audio_request_stop本体0B不变。不是完整RAM、ROM/IRQ栈界。

证据/复现：
 artifacts/ws63-audio/application-radio-role-software-20261120-r1：1526工具、真实
 SDK头C、SDK ABI固定函数及输入哈希；初始fixture修正独立于固件/实板。
 application-radio-role-sdk-20261120-r1及build-...node1-...r1保留compiled-marker
 构建失败，未烧录。r2两SDK各70链接审计与456源身份冻结均通过。
 readiness-application-radio-role-20261120-r1保存预检、固定矩阵、逐轮驱动/flash
 回执及coverage-stop-retirement、terminal-state（T305/G301，已RELEASE）。
 application-radio-role-hardware-20261120-r1中review.py以各campaign冻结观察器
 重放三份原结果完全一致；各*_review保存实际范围/分账，cancel_review另列原
 formal失败和每个窗口是否非空，不替换原判据。3159输入SHA全部匹配，并保留旧
 S/C原UART与FAIL锚点。input-sha256.json SHA256：
 8a9b12003d36c8b87844a20d9086a572ea90161e495b59aad546b6a2ca78307e
 r2 signed SHA node1：4b9f8884baa2bcbcfa4d3c101adaf03f45b1c45d769f352ae09d2e78f753894e；
 node2：753e259d5bf96ded9fb2a771ab8f4b8f6641e4bb84cf9c56b4e60d08e78534a2。
只读复现，不操作设备：
 python3 artifacts/ws63-audio/application-radio-role-hardware-20261120-r1/summarize.py
 python3 artifacts/ws63-audio/application-radio-role-hardware-20261120-r1/cancel_review.py
 python3 artifacts/ws63-audio/application-radio-role-hardware-20261120-r1/seal.py

后续：原矩阵第4轮保持未执行；不能放宽旧判据补成4/4。继续现有G侧原生RX入队→
Host取出→条件投影/准入→派发→sink链的等待与相位判别，保留U/C失败且不盲加
轮询/改优先级/缓存/r1/2ms/credit。正常STOP空队列与非空覆盖在后续版本可分别
报告，但不回改本轮FAIL。RF唯一封装/E310仍309、Hi3322/3372/GT-TE互通、校准
E2E、安全/异常自动恢复、普通SLE完整新回归、高格式低时延/AUTO、长测及M0～M5
均未完成。当前不是工程目标完成声明。

## 2026-11-23 当前 PSK4M MEDIA 的显式正常 STOP 入口

接续 d44e6f77。原1635主机与source-core-entry两角色实板结果保留：1266正式=
1250消费+16本地CANCEL尾取消，原总体2/2 FAIL。不能把取消帧改作排空或成功消费。
复核历史后，project3去重已实测撤回，不重新实现/重复其矩阵；当前仍没有证据可删掉
live父连接/安全/资源核查。Host等待、UNKNOWN、RF/身份和高格式/AUTO问题继续保留。

这次缺口是**构建策略耦合**，不是缺少DRAIN算法：现有core默认audio_request(STOP)
已是有界DRAIN，正常peer STOP也保持DRAIN；T客户端的当前retained/relay/PSK4M/MEDIA
组合却被build_audio、component.cmake及paired profile强制要求CANCEL2，不能从同一
正式入口运行正常本地主动DRAIN。此前G服务端13尾帧实测排空的范围不能移植到该T
客户端。新增默认OFF `--pcm-normal-stop`，显式选择这个原有正常路径；应用仍提交纯
PCM、正常标准STOP报文不变，不改r1/缓存/2ms/credit、源相位、无线或控制优先级。

入口仍只允许原secure fresh-pair/T-client/retained BODY MEDIA/relay/ready owner；
与CANCEL、slow sink、错误密钥及故障注入互斥。原--pcm-stop-cancel及旧DRAIN构建
保持原范围。CMake重复检查且endpoint编译拒绝NORMAL+CANCEL或无BODY_RESTART。
没有再造STOP状态机/队列/SDU头，也没有把STOP当RELEASE。构建metadata/成对选择新增
`pcm_normal_stop_version=1`；冷NORMAL_STOP_SCOPE只声明两端policy0及两个流，实际
DRAIN、期限/消费、native quiet/关联、再次START和最终RELEASE仍由原独立记录证明。
版本0缺该marker/输出，4个原端点formal JSON用新读者重放逐字段完全相等，原FAIL不变。

验证：17项实际C ASan/UBSan/defaultLSan通过，其中新增4种应用节点×无线角色的
完整 endpoint→native RX FIFO→拆头重组→周期→正式回调→sink→非空DRAIN→复用START
→RELEASE组合；另保留原CANCEL、普通DRAIN、慢sink/超时及credit测试。时钟、peer、
Controller/TX、timer/security/retirement仍各为边界夹具，非MCU/空口。175工具测试
覆盖成对/非法组合、未声明DRAIN拒绝、缺失/错误/重复冷marker、实际CYCLE策略不符、
旧CANCEL/ROLE/MEDIA回归；不以声明或请求接受算排空通过。

证据 `artifacts/ws63-audio/normal-stop-20261123-r1/`。初次C夹具误引仅CANCEL定义
的prior_cancel变量，编译失败原样保留，改为正常路径累计取消必须0后同配置通过。
SDK/硬件尚待后继候选冻结。预定两角色各一轮、每端两段名义3s、40s只观察、0retry；
与当前core-entry候选唯一业务策略差异为本地主动CANCEL→正常DRAIN。发生原生/控制/
内容/排空期限/资源故障则保留证据并停止后续轮次，不强清、不修改门槛或追加试验。

临时盘维护：沙箱出现EDQUOT（可见tmpfs当时仍有6.1GiB，未证明是总容量耗尽）。
确认没有构建/设备进程或/proc cwd/exe/fd引用后，删除本任务可重建的
/tmp/ws63-native-prep-sram-clang：10874文件/1885582658B，先保存CMake/CTest配置与
cleanup/receipt.json；原1635结果、source-core-entry封存及所有固件/UART/IQ未删除。
清理后沙箱可用。本轮仅重建受影响的17项相关C测试，不重复未修改core的完整矩阵。

复现（只操作主机）：
```
PYTHONPATH=tools/ws63_audio python3 -m unittest test_normal_stop test_application_radio_role test_body_media_update test_body_restart_evidence test_body_stop_cancel
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-normal-stop-clang -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON -DAUDIO_NATIVE_PREP_SRAM=ON
cmake --build /tmp/ws63-normal-stop-clang --target test_body_pcm_retained_normal_application_secure test_body_pcm_retained_cancel_application_secure test_body_pcm_retained_application_secure test_stop_tail test_pcm_stop_policy test_pcm_stop_slow_1 test_pcm_stop_slow_2 test_tx_flush -j8
ctest --test-dir /tmp/ws63-normal-stop-clang -R 'retained_normal_body_pcm|retained_cancel_body_pcm|retained_body_pcm_restart_application_secure|normal_stop_tail_drain|public_pcm_explicit_cancel|public_pcm_controlled_slow|tx_control_drain' --output-on-failure -j4
```
正常DRAIN不是精准共同最后SDU/同步停止；故障/断链/抢占仍用立即取消和真实安全退休。
M0～M5、高格式低时延、完整AUTO、安全恢复/SLE/长测和全部原质量门槛继续ACTIVE。

候选冻结：软件06b2aac1的两SDK成功，所有C/H与提交逐字节匹配，Host/Controller
archive成员载荷与上一候选相同。生产C/H只改endpoint的编译期策略声明/互斥保护，
core状态机/发送接收/时间/队列均未改。实际链接/编译策略检查沿既有工具完成；
新normal marker有且CANCEL marker无，原正常STOP请求调用及tail/retained检查保留。
SRAM输入170882/RW164312B、heap187984B、prepare6542B、选定OPEN2912B均与前轮相同，
不是完整RAM/栈/WCET界。模型17/工具175与SDK结果分开，尚未取得本候选硬件证据。
node1 signed SHA256 `b198eb62010bcb6b8a67dfd2bdbee0079bcca92bec616509b5ec47dccbbbd4e9`，1744512B。
node2 signed SHA256 `f74c2591a56590cb6eb44356fe1fe7babe5b60042233486182e035591177fd82`，1744576B。
固定计划已入Git tools/ws63_audio/configs/pcm-normal-stop.json；两轮G301/T305、
G305/T301，每轮两个3s源/40s只观察/0retry。仅把本地主动CANCEL换为既有DRAIN，
两端正常STOP必须在原期限内完成，通道保留并再次START、最终RELEASE/credit对账。
实际原生/控制/内容/排空/资源故障停止后续轮次；空尾帧合法但另报非空覆盖，
不伪造排空样本。原质量门槛和全部原FAIL不改。应用范围仍[230000,3da000)，
301/305已只读确认旧候选静止/CPU运行；不操作309/E310/LA/外设。

### 2026-11-23 固定正常STOP矩阵：首轮止于父连接，DRAIN硬件尚未执行

软件06b2aac1df45bca8ff71f4d16777f97f1c89619b，冻结482c132661097cc8b8f682c20a58c03b3ee821df。
预定G301/T305、G305/T301各一轮；实际只尝试第一轮，**无PCM源、无STOP、无第二轮、
无补跑**。未取得DRAIN硬件结果，不能把未运行的媒体填成0接收/无线丢失或STOP失败。
40s为UART观察，源first/last/运行时长均不存在，不报告为持续40s PCM。

本次最早可见边界是普通SLE父连接：
- G301/node2：CONNECTED id0；本板71,219us后INFO(status2,mtu251)，再3,777us后
  DISCONNECTED(raw reason28)，stage5报prehost_parent_down(0xfffffffd)。
- T305/node1：连接API请求到返回本板49us，返回raw0；没有CONNECTED，随后stage4
  state2/reason0/无有效conn_id，再报同一prehost失败。
- 两端PARENT_ENTRY_SCOPE used4/cap8，omitted/invalid/zero_clock/ISR均0；callback采样
  包含IRQ/抢占，copy顺序不是物理事件顺序，不能跨板相减时钟或叫纯API CPU耗时。
- 无LLCP_BOUND、无IOB READY、无CYCLE_SOURCE/CYCLE_STOP_TAIL/CYCLE_SAMPLE。启动冷
  NORMAL_STOP_SCOPE1只证明编译/声明被选中，**不是正常STOP运行或完成证明**。
- 对照submit-sram-20261122-r1第4次原失败：换板后G305也CONNECTED/INFO2/mtu251/
  reason28，T301无CONNECTED。相似边界不证明相同根因；不把原始28命名MIC/CRC或干扰。
  当前SDK公开sle_disc_reason_t只列0x10/0x11，不能据它解释0x1c。

原124份工具哈希全部核对，原periodic_body_capture独立重放与本轮原control-result
逐字段一致，原总体FAIL保留。工具错误“one fresh normal parent/child READY identity
required”是缺少该前提后的严格拒绝，不是DRAIN判据失败。本批正式回调CRC0、RF CRC0、
唯一TX-RF-RX关联0，均不能解释为有效PCM测试分母。第一次closeout配方错误地读取了
parent_entry_prefix不存在的observation_pass键，保留原配方/log；改用该正式读者原有
complete及全部checks，数据/判据/设备没有重跑。

安全终态：两次应用烧写/nRESET成功；只读13字段/公开池/crypto资源全部静止，credit2、
CPU运行。两端selected SRAM、06140a0105ffffff策略及整段[230000,3da000)应用读回
均与冻结候选一致，未halt/强清/恢复旧应用。当前保留G301/node2、T305/node1正常STOP
候选，但不发布为已验证DRAIN/PCM能力。未得到媒体期栈水位、尾帧时延或长期资源数据，
不借用前轮3912B或模型17项作为本轮媒体证明。

额外309只读排查：无活动硬件进程后，按已知8db ELF读取stage/mailbox前后快照，
并完整读回[230000,3d8000)确认旧node1签名+padding SHA
f30d59a6c9daa031b687b56e1f0547042a5fac8bcff49edaf677302ebd0a8ab3。
CPU前后running；stage98稳定，对应该确切源码的终态直接return；mailbox seek_stopped1、
connected0/down1稳定。没有复位/暂停/改写309或操作E310，也未改任何物理接线。
这只说明**检查时**旧应用不在扫描/连接流程，不能倒推本轮失败时绝无第三板无线影响，
也不能凭固定地址相同就认定309抢连。原8db证据与备份继续保留。

复用prehost_failure_evidence.initial_timeout_linked核当前G ELF的原reason28比较指令/
caller/FUNC/ROM时钟调用契约，输出initial-timeout-static-contract.json。当前自然失败
没有捕获原比较操作数；不能将早先人为对端不可用/断点诊断移作此轮根因证明。
下一先补自然初始ACB失败的原生前清理证据（实际caller、代次/身份、原时钟比较、
已有descriptor/窗口状态），以有界复制和退休后输出接到现有parent工具；不盲改
6×interval/公共timeout、不强清、不改r1/cache/credit/无线，不重做已撤回project3。
随后再执行正常DRAIN硬件，既有AUTO/高格式低时延/安全恢复/SLE/长测等仍未完成。

证据根 artifacts/ws63-audio/normal-stop-20261123-r1，包含软件17实际C/175工具、
旧4formal重放、两SDK/source/ELF/预算，固定计划/flash/UART/原FAIL/完整运行读回、
hardware-closeout与历史前缀对照、third-board-readonly、清理回执和全部失败日志。
每条原命令在SDK driver/manifest、round-01.json及相应process记录；归档driver为
一次性配方，只能复制到新输出目录复现，不在原根重跑覆盖证据。

索引封存2364文件/262689153B，952份C/H匹配软件提交；索引SHA256
`488bcd0dfcd2f15094f0247c62510a37d544b67d92a1aa6facc81418e727e3af`，全部再核验。此前source-core-entry的2552输入
也逐一复核未变；临时构建清理没有删除原始证据。goal保持ACTIVE、M0～M5未完成。

### 2026-11-23 正常DRAIN在当前PSK4M BODY两角色的有限实板证据

接续原normal-stop批次首轮prehost失败（保留该FAIL、未执行第二轮），采用冻结
`d480d64a`的被动ACB候选；唯一新增为原生reason28取证，不动PCM/缓存/r1/2ms/
credit/PHY/时隙/源相位。实际G301/T305、G305/T301各一轮，0retry；每板两段源，
全部8段实际first-last 2.985993～3.041333s，40s是UART观察，不是持续40s PCM。

| 轮次 | 端点角色 | 两段正式交付/消费合计 | 两次尾部eligible/consumed |
|---|---|---:|---|
| G301/T305 | T305，本地主动正常STOP | 301/301 | 1/1、2/2 |
| G301/T305 | G301，对端正常STOP | 430/430 | 4/4、4/4 |
| G305/T301 | T301，本地主动正常STOP | 445/445 | 6/6、6/6 |
| G305/T301 | G305，对端正常STOP | 241/241 | 0/0、0/0 |

8份端点STOP记录中6非空，23帧正式交付尾部全部按原播放轴消费，尾部取消/到期0。
其余2份为空，覆盖状态/静止/复用，但**G305非空排空在本批未覆盖**。首STOP后仍关联，
retained handle/install/parent身份保持并再START；第二STOP完成后才最终RELEASE，
所以退休后第二份snapshot的associated0不是STOP即解绑的证明。两轮原native/正式
STOP/retained/journal/credit检查、独立最终资源0与CPU运行、固件/SRAM读回成立。
它们只覆盖上述有限正常路径；慢sink/超时、故障立即取消、远端复位、1000循环等
不借用主机模型或旧CANCEL结果宣称本候选硬件通过。

原总质量2/2 FAIL：2413生成、1417正式且消费、931补零、3 skipped；bad/duplicate0，
32正式回调CRC摘要独立匹配。已交付尾帧0取消不等于全部产生帧都已交付：另6帧在
service层STOP拒收（正式投递前），12 native到peer offered UNKNOWN、4复制阻断、26 Host迟准入、
5 OTHER、12迟派发及922发送过期/9本地failed分账保留。计数闭合不等于逐次补零归因。
原legacy ownership FAIL及历史18/16帧本地CANCEL结果保留，不能改写成空口丢失或
成功消费。1482安全退休仍UNCONFIRMED，不转成空口成功。

被动ACB前缀4份完整无溢出、但used0，本批没有reason28现场，原间歇建链故障仍
未关闭。RF CRC0、唯一TX-RF-RX关联0；无校准E2E/第三方或长测结果。当前保留
T301/node1、G305/node2候选，未操作309/E310/LA/音频外设，不宣称整个goal完成。

证据 `artifacts/ws63-audio/acb-timeout-passive-20261123-r1/`：hardware-closeout.json、
flow-counts.json、两轮原FAIL与独立reader逐字段重放、选定UART、DRAIN记录、完整
image/SRAM/policy与13资源回读；源码/编译/实际链接范围见reconnect-manager.txt。

本批索引2565文件/271233063B，SHA256
`425a00d61ac5c187d58a7def538f238e84460eb4112b4ee59bd708acf1b3ee1d`，全部匹配。
可复现的只读原判据重放/前缀解析/计数核验命令见reconnect-manager.txt最新节。

### 2026-12-16　上次 STOP 与保留通道的对应关系

在 d209b2935 的代码上，正常 STOP 后从 READY 重新配置并打开另一通道，
新的 START 把上次 STOP 的 restarted_us 写成 2207000。换父链重新武装后
也有同类误记。复现见 `artifacts/ws63-audio/stop-channel-generation-20261216/`
的 before-test.log、negative.log 及 positive.log。清单 SHA-256 为
`79ddb186456302b4022320f86c6a2f26824917713d9e2c3f3d7e2f5a74cafcde`。

现在只在确认静止并成功替换通道或后端重新武装后结束该关联。失败或等待
静止不能提前解除。只有关联仍有效的显式 RELEASE 才记录 released_us。
真实重启、代次、token、尾帧消费和取消记录保留。未更改 STOP 报文和排空规则。

主机合入验证见该目录 host/host-full.log 和 host/pool-full.log。
Clang ASan、UBSan 与泄漏检查两种池分别 1838/1838、1839/1839。
独立后端复现另设 17 ms 慢消费，替换前后使用同一序号 65535，旧帧没有进入新流。
G305/T301 的 d209b2935 板测在本修复之前，未覆盖替换和重武装。

```sh
tmp=$(mktemp -d)
for pool in OFF ON; do
  cmake -S src/application/ws63/ws63_audio -B "$tmp/$pool" -G Ninja \
    -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON -DAUDIO_POOL_1440="$pool"
  cmake --build "$tmp/$pool" --target test_stop_tail
  ctest --test-dir "$tmp/$pool" -R '^normal_stop_tail_drain_and_immediate_cancel$' --output-on-failure
done
```

## 2026-12-17　最后一帧的本地排空与后端完成

独立主机复现基于 `24bab4dae`，增加回归时 HEAD 为 `95d11271e`，相关 C 输入相同。
两帧已正式交付，序号 11 和 15 的原播放时刻为 1060000、1100000 µs。
STOP 在 1000001 µs 受理，排空上限 1100001 µs。末帧在限前 1 µs 返回、
RX 槽已空，后端仍持有 TX。原代码等下一次控制轮询才记录本地排空，先触及
截止检查，因而得到 −8，此时没有帧过期、取消或失败记录。只在相同时刻多
一次轮询就会改为 0。单帧耗时 0 或 39999 µs 也可复现。

现在 `audio_core.c` 在最后一个借用返回、释放本地槽时记下原返回时间。
若由过期清空队列，记录原过期决定，保留失败。尾部耗尽仍可处于 STOPPING。
后端成功完成前不发布 READY，不复用代次，不归还后端仍持有的票据。故障
仍可覆盖本地排空结果。没有改动报文、播放时刻、100 ms 排空限或 2 s 操作限。

两张 TX 票据倒序退休的独立复现，限前 1 µs 在有无额外轮询时均为 0，恰到
截止的回调仍为 −8。停止中拒收、新 START 代次、旧票拒绝、RELEASE 和
最终 credit=2 均通过。额外覆盖末帧过期、晚到的后端完成和安全故障。
复用上方主机命令构建 `test_stop_tail` 及 `test_public_pcm_terminal`，用
`ctest -R '^(normal_stop_tail_drain_and_immediate_cancel|public_pcm_terminal_lifecycle)$'`
运行。Clang ASan、UBSan、泄漏检查全量分别 1842/1842 和 1844/1844。
这是主机时钟及模拟后端测试。没有重算旧实板判据，也未将其认作方格或
双 WS63 的故障原因。此次节点未构建 SDK 或运行实板。

原失败及前后对照在 `artifacts/ws63-audio/stop-tail-return-20261217/`。
`repro.log` 为修复前正式回归断言，`results.py` 复算两组前后日志。
清单 30 项，SHA-256 `63f7015f6451d6aaa3cf01570fffe4e90a1e9c69bf535e3935a7454cacf25f09`。

### 2026-12-17　发送退休回调中受理 STOP

基于 357ab114a。任务先处理控制请求，再调用发送退休、接收和消费阶段。
若应用在退休回调中异步请求 STOP，本轮已错过第一道尾帧检查。此前未安装
消费者时，已交付副本会被核心计为消费 1 次，而应用消费、尾部归还记录
和取消数均为 0。即使安装了消费者，回调从 1079999 µs 再占用 1 µs，
待回调的下一帧也会从 STOP 前置取消误记为过期。

`sink_poll` 在回调借用结束、持有原锁并读取实际时刻后，只对 STOPPING
再调用已有的 `stop_tail_progress`。没有消费者时记已交付取消 1、尾部结果
UNSUPPORTED，尚未回调的副本计前置取消。排空界限已到仍记超时。正常尾帧
按原时轴消费。不能据本地排空结果发布 READY，后端必须静止且 TX 票据退清。
未改变 STOP 报文、播放时轴、2 s 保护期或 credit 规则。

主机 `tests/test_stop_tail.c` 新增四个分支，原实现首项断言失败，修复后
通过。公共终端独立对照 5 组，两个反例消失，三个控制相同。两池 Clang
ASan、UBSan 和泄漏检查 1849/1849、1851/1851 通过。未以此解释实板丢帧，
本节点未部署到设备。复现沿用上文构建和 `ctest -R` 命令。

证据 `artifacts/ws63-audio/callback-stop-20261217/`，red.log、pre.log、
post.log、applied.diff、host/。core.diff 是试作，applied.diff 对应实际源码。
在该目录运行 `python3 -B check.py` 重核前后数据。清单 29 项，摘要
`e2ee83a69681aa5d76a6c91c9f0a8721fb475e76b93486bb52324ac94e4185ab`。

### 2026-12-17　STOP 等待期间回调报错时封存本地尾帧结果

原控制路径只在最初检查和成功分支推进尾帧。后端拒绝、sent 内报错或
回调耗时超过 2 秒时，已交付未消费的帧确实被取消，但状态可能仍是
STOPPING_DRAIN，完成时间为零且结果为成功。三个原始断言已分别复现。
现在在控制失败出口记录原因并在取消后封存本地结束。保留已排空时刻。
真实后端故障优先，单独发生的控制超时不改变已完成的本地消费结果。
无静止回执时继续持有 TX，等原票退休后才能重新使用。未把本地清空
计为 STOP 成功、RELEASE 或原生信用归还。

主机默认池 10/10，Clang 1440 池与 CORE_SCAN 10/10。首轮 LSan 受
ptrace 限制，GCC 额外的 sanitizer 构建遇到既有 audio_ssap.c:339
转换告警。随后在本机使用 Clang ASan、UBSan、LSan 联合验证本修正及
9f899ebb0 的实时时钟记录，15/15。未新增实板、射频或重启成功结论。
未据此解释 PRESENCE 中已过播放期限的帧。证据均在 artifacts/ws63-audio。

- stop-tail-sent-20261217 的 README.md 记录两次失败、复算与修正，
  33 项清单 53190f10f54f52e2e01b6f395f0e3fbc99a776c07eed79acf59f819a6fe284b2。
- stop-collect-sanitizers-20261217 的 131 项清单
  522d28de0f7b5a36629d11c6b71b785b6522c6ede2a930a9705629e23ae185ae。
  从仓库根将 host.sh、inputs.sha256 复制至新目录，以该目录为 q，
  执行 `bash "$q/host.sh" && bash "$q/host.sh" run`。
