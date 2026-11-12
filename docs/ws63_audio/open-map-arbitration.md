# OPEN 与父连接 map 更新的原生排队协调

2026-11-13，接续251f3ad3/eecbba7d。本轮仍以信道图建链一致性为最高优先级，
M0～M5及新版业务/AUTO目标保持ACTIVE。旧FAIL不改；不调整PCM、缓存、r1、2ms、
credit、时隙、PHY、父连接周期或OPEN lead，不新增固定等待或私有线上字段。

## 证据与实现选择

上一阶段正式任务记录证明：相同56B OPEN可以在两端接受不同head；T在首事件
正确拒绝，G已执行3次新图program后因父链清退故障。另一次两端都接受head1，
随后都拒绝revision2。不是两端首事件live一致的通过结果。见map-fault-retirement.md。

本机libbgtp.a SHA256为017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f，
ROM为22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。
只读ABI证据在abi-open-map-arbitration-20261113-r2：

- lm_gle_req_map_upd_act先查0x4b map service；没有map service但有其他控制service时，
  调用fsm_msg_save_to_tail_ext(lm+24,原消息,329)，返回1。普通路径比较图，创建真实
  map service并设置原生周期timer；host分类变化也经0xb007f进入同一action。
- 父conn表.rodata.g_lm_gle_acb_conn_tbl的+0x98/+0x9c为0xb007f/action。0x13f96a
  ROM save将原消息放入原生队列；count>=20会淘汰旧消息，所以新hold必须先检查
  list_size<20，不能为协调OPEN增大队列或触发淘汰。
- lm_gle_map_instant_cmp_act删除实际map service后，调用
  fsm_msg_restore_to_head_ext(lm+24,134,487)。0x13f884 ROM把保存队列连接到全局
  dispatch头；134/487仅进入trace参数，没有被用于写FSM状态或筛选消息。
- 原生save返回1语义来自实际map action已有路径；restore后由原dispatcher处理，
  本实现不重建、复制、释放或调用应用来代替这些消息。

这是版本受控的本机ABI和本地协调策略，不能当作标准统一队列容量/时间要求，
也不是Hi3322位号或定时器直接移植。标准MAP/IOB线上报文完全保持原样。

## 独立的OPEN/map所有权

ws63_native_llcp在G的owned0x22实际publication前同一IRQ排除区记录原token身份、
原请求deadline和open_map held。transport ACK/release仍只释放transport；本地
map hold保持到真实child LINK_READY（已有有效native peer observation），而非
提交接受或ACK。其他私有ISO提交在hold期间返回BUSY，不能覆盖未完OPEN身份。
公开普通SLE/原生其他消息路径保持原处理；无owned OPEN的legacy诊断不获得hold。

lm_gle_req_map_upd_act overlay只对这一个G拥有的live parent/Host owner作用：
没有已存在0x4b map service时，将新map请求保存到同一个原生队列并返回原保存语义1。
已存在的map procedure、T、其他连接、未绑定/旧identity、IRQ或非owner调用均保留
native处理，原首事件/parent/security/reference/readback屏障继续防守不确定变化。
不吞掉分类、不固定图、不复制临时消息、不伪造native FSM或完成事件。

ws63_service_channel在实际LINK_READY后调用open_map_release，核对原代次/scope/
procedure/serial、transport已退休、原deadline/时钟有效性。若保存过请求，调用
原restore一次，分类按正常流程继续。重复同token release幂等，旧scope/serial不
授权新代次。整个hold沿用原2秒上限，不延长OPEN；poll或defer发现过期/时钟反向/
队列满则锁定fault，保留所有可能仍被引用的资源，经原父链清退结束。

父destruction只取消hold，不再访问已销毁的lm队列、不restore、不强制释放；真实
native析构和既有媒体/控制退休屏障继续负责。主动close即使返回BUSY也已开始取消，
不能把它当成无副作用的状态探测。首次图身份、完整reservation、MAP pending、
T late、逐事件follow-parent、安装前后guard和SED/LM readback没有删除或放宽。

## 观测及工具

退休任务在既有map报告中输出OPEN_MAP_ARBITER：同安装身份、scope/serial、held/
ended、deferred/restores、fault以及本机started/deadline/released时间。T明确是未
持有G producer hold的全零状态。仅固定标量，新增每binding56B；无ISR输出或新任务。
新版manifest显式service_channel_open_map_arbiter_version=1并要求map_binding1；
paired metadata不一致、缺行/仍held/恢复次数不符/错误scope/过期release均不能通过。
原control-result、READY plan、首8/live-map与故障分类继续保留。排队计数不是RF、
PCM、端到端时延或完整资源回收证明。两个本机TCXO不能直接跨端相减。

audit_iob_abi.py新增--open-map-only，读取原库与保存ROM、提取3个对象和保存/恢复
函数、保留原表重定位和指令witness。无设备操作。build_audio未来构建还检查
最终ELF的实际表数据字，避免将数据误反汇编为调用；本轮4个已生成镜像另以相同
检查器独立复核，open-map-arbiter-final-dispatch-r1.json保留原8B和地址，不重新编译。

复现（新名称，输出都在artifacts/ws63-audio，不覆盖）：

    python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --open-map-only --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin
    python3 tools/ws63_audio/test_host.py NEW_MODEL --sanitize
    python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_channel_map_evidence test_pcm_profile test_open_map_abi
    python3 tools/ws63_audio/channel_map_evidence.py EXISTING_CAPTURE > NEW_REPORT.json

SDK继续复用configs/sle-control.json的iso_lifecycle/ssap。Python3、原FP105 SDK、
CMake/Clang依赖不变。上述工具只构建/读文件；已有serial_flash会烧录应用并复位，
control_campaign会复位/运行/采集授权两板；没有新增设备入口。

## 软件阶段验证

最终host-open-map-arbiter-20261113-r3为410/410，pool-r3为411/411，ASan+UBSan；
221项相关工具测试通过。模型覆盖真实消息持有/transport与map所有权分离、恢复
一次、原MAP pending不截断、T/异任务/IRQfallback、旧token、容量满、超时与取消/
父销毁不restore，及真实service仅observed后release。R1测试编译宏错误、R2误把
BUSY close当成只读探测的失败保留；实现未为让这些测试通过而清除closing。
工具早期新IRQ字段解析错误也保留；最终形状/元数据/表指针反例通过。

build-open-map-arbiter-{iso_lifecycle,ssap}-node{1,2}-20261113-r1四SDK均exit0。
315项组件源码逐项匹配最终两个模型和工作树。iso签名SHA256：

- node1 84c02eb01a9ac893087065efefd5e700f26e5cbc35c8b1f70dcad3c0b0c59eb3
- node2 bb775e1768b1df37ce0a10e64c6058d99cc7e94599d6347432058e875777eacb

ssap签名：431370d078863e41ad54fcfcdd6cc4e8a6a36ad559907db0623a08e8201484b9（1），
49b09cb3db8fede64bf6a7364e97663a88431ce2b378f99fbf6b6426c74448a9（2）。普通SSAP
arbiter capability=0；overlay仍保持原无hold回退。构建通过不等于普通SLE真机回归。

选定OPEN静态路径仍2816B；start回调208B。新defer32B/release48B/wrapper16B，退休
map_report416B。组件SRAM输入88759/88747B、writable88731/88719B（各+112B）；
代码/只读115011/113096B单列。它不是厂商Host/Controller/堆/任务栈/EM总预算，
也不是完整ROM/IRQ/异常峰值或最坏执行时间保证。无新增PCM池或credit。

尚未在本版硬件验证正常首8、排队后的实际map恢复及资源退休，更未完成10+10
矩阵或最新320B/10ms PCM。软件封存位于open-map-arbiter-software-evidence-20261113-r1。
先提交软件再做两角色空ISO短测；通过后继续交替矩阵。首事件仍FAIL或未知则保留
完整结果，不能跳过map门槛去传PCM。正常重建、安全、AUTO、普通SLE全项及长测
仍在完整goal内；旧T DATA等不因新协调而自动结案。

## af99565f 首轮真机：一轮通过，协调分支未获证明

软件提交af99565f，两份iso R1签名镜像，G305/T301与G301/T305各45s完整采集。
此前所有进程均已终止；原始输出、flash/reset metadata、脚本和分析未覆盖旧数据。
本轮没有PCM，也没有调试器补证、缓存/时隙调整或故障后自动重跑。

- control-open-map-arbiter-g305-20261113-r1原控制PASS、独立首图/首8/转换/回读观察PASS。
  两端接受head2、SED ffffff0300fcffffff0f，107 events/端且switches1，实际同事件切图、
  正常终止/RELEASE及资源归零。G hold从5499310至5898998us，同板约399688us；
  但deferred=restores=0。这轮能证明该镜像一次建链/跟图/退休通过，不能证明新保存/
  恢复分支被实际走到，更不能作为相对旧固件的因果修复证明。
- control-open-map-arbiter-g301-20261113-r1原控制及独立观察均FAIL。两端接受head1、
  ffffff0000ffffffff0f；首事件选择已为revision2/effective46000、全76位图。
  两端stage11/STALEx、starts0、无首live/READY，随后正式媒体资源退休。G记录held0/
  ended2（父销毁取消），deferred=restores=0；started5329423、deadline7320263us。
  新图仍在hold期间推进而没有defer记录。不能解释成map已一致所以忽略FAIL，也不能
  直接断定“wrapper完全未被调用”：它也可能因上下文、已存在procedure或身份条件
  走了native fallback。当前标量不足以区分这些入口情况。

最终ELF表字指向wrapper只证明静态路由，不能替代实际运行入口/任务/IRQ证据。
本版还不是通过硬件验证的map建链修复；没有开始后续矩阵或320B PCM。
下一步在同一有界状态中区分入口命中、held、任务/IRQ/已有MAP条件及hold期间MAP
记录，核对真正的native请求入口和执行上下文。查证后再修正具体边界，不盲删身份/
owner检查或绕过first-map fence，不固定延时。正常重建及10+10矩阵仍未完成。

两轮汇总open-map-arbiter-hardware-summary-r1.json；硬件归档
artifacts/ws63-audio/open-map-arbiter-hardware-evidence-20261113-r1/index.json。
旧T acquisition DATA等故障继续独立开放，完整M0～M5 goal保持ACTIVE。

## 区分真实请求入口与fallback条件的有界观测

2026-11-13，接续5cbdf6d5。上一turn为progress：有软件实现及两角色证据，也有
明确未修复的FAIL；不是可将目标关闭的通过阶段。工作前status及进程已复核，
无活动实验/构建，既有.gitignore/.agents/openspec/20个iso_probe文件未触碰。

此次**不改变**defer准入策略：原Host owner、非IRQ、parent身份、G角色、held、
已有MAP service、deadline及容量条件全部保持，仍执行同样save/native fallback。
wrapper在IRQ及空LM的情况下也进入只读条件观测，但不会执行save、分配或应用回调；
普通native处理继续。观测无新时钟请求，IRQ只作固定标量记录，不输出。

OPEN_MAP_ENTRY在既有退休任务出口记录：作用域/serial、entry/held计数、IRQ及
非Host owner计数、已有MAP/身份不符计数、首次held的条件与调用TID、最后条件及
TID、饱和标志。reason0=未held，1=IRQ，2=非Host owner，3=身份/角色不可用，
4=已有native MAP，5=满足原保存前置条件。TID是不透明的本板标识，不跨板比较。
所有计数饱和并显式报告，不是逐条或逐帧日志；首次/最后样本之间的调用只由计数
表示，不推断每一次的详细时刻。

真实QUEUED MAP若发生在held期间，还在原map_record的同一次IRQ排除中增加计数，
复制当时LM+12的父FSM table数值和LM+18的状态。只在已经验证的live env/LM内读
固定字段，不解引用保存的table、不在销毁后读旧LM、不将其当作新的准入依据。
这可区分没有匹配入口观测、owner/IRQ过滤、以及原有procedure正常继续等情况。
若仍不足以定位，保持UNKNOWN，不预先认定wrapper从未执行或某个task一定错误。

新版manifest显式service_channel_open_map_entry_version=1且要求arbiter1；工具
严格检查记录身份、计数范围和饱和。普通成功观察若出现map_queued_held>0不被
新的协调检查当成已受保护；原control-result、first/live-map及原FAIL不变。故障
诊断仍允许该计数，以保存反证。普通/故障读数都不补造缺失的首事件证据。

最终host-open-map-entry-20261113-r1为410/410，pool-r1为411/411（ASan+UBSan）；
223项相关工具测试通过。模型覆盖原policy四类fallback与新的首/末、IRQ、跨owner
计数，新增解析反例覆盖坏scope、缺行、重复、计数矛盾、饱和及typed版本不匹配。
两个build-open-map-entry-node{1,2}-20261113-r1 SDK均exit0，315项组件源码与两个
模型及工作树完全一致。签名SHA256：

- node1 8bf7f9a2f5ae03de9e0d3591ad87e8daf467f0ea9bb506649805734d0e639018
- node2 307ffc320512277c018a288ebb365754ea036eb6f9652e01e8218274771a5652

静态选定OPEN仍2816B；native start208B，map_record128B，defer48B，退休report464B。
组件SRAM输入88855/88843B、writable88827/88815B，各较af99565f增加96B；
代码/只读115677/113762B单列。这是目标ELF的实际输入段统计，不用主机sizeof
推断目标ABI；不是完整Host/Controller/任务栈/堆/EM预算或异常峰值/WCET证明。

软件证据open-map-entry-software-evidence-20261113-r1，继续复用已有test_host、
build_audio、stack_audit、channel_map_evidence和sle-control.json。正式工具及说明
入Git，输出/固件/日志在artifacts，临时编排在/tmp并保留归档副本。此软件阶段
尚无本版硬件证据；提交后优先重测G301/T305读取真实入口，未通过前不扩展矩阵
或PCM，也不删除owner/identity检查。完整M0～M5及所有未验证项目保持ACTIVE。

### 5f08ae6b真实入口判别结果

control-open-map-entry-g301-20261113-r1（45s空ISO，R1两镜像）原控制/首live观察
继续FAIL，原始结果不改。G的正式退休记录给出calls=held_calls=1、irq_calls0、
other_owner1、existing/unavailable0、first_reason=reason2、owner_tid15、
caller_tid=first_held_tid6、map_queued_held1。raw parent_table3306528、LM18字段74
仅为本机原始值，未据此宣称通用FSM状态编号。

这直接证明一次真实非IRQnative入口在held期间被Host owner谓词排除，随后MAP
仍正常排入；并非静态wrapper未链接的证据。父map推进到revision2/effective46640，
两端stage11、starts0，最终正式媒体资源退休。T无G producer hold，入口计数0，
Host owner同为15。没有debugger补证或重复复位。

两任务号只解释该次本机执行，不能硬编码6或把它当跨版本Controller线程ABI。
下一修复把Host API owner约束与native Controller回调分开：仍要求非IRQ、精确
native消息event/destination、live parent env/LM/generation/peer/role及原hold身份，
Host发布/释放/读取仍保留owner检查。当前只是确认了应修正的谓词，还未完成
修复后的硬件验证、native save/restore、矩阵或PCM。证据目录
artifacts/ws63-audio/open-map-entry-hardware-evidence-20261113-r1。

### Controller回调身份修复，policy2（2026-11-13）

基于d0c1b730保存的真实入口反证，只修正Controller action的任务谓词：
非IRQ的原生请求必须携带event0xb007f、destination0x1f0000|acb，匹配当前
binding的env/LM、G角色及peer，并处于原OPEN hold。既有native MAP procedure、
deadline、容量、取消及父销毁检查继续有效；Host发布、读取、释放仍限原owner。
没有硬编码task6/15，也没有新建队列或复制/释放native消息。符合条件时仍由
原厂save取得消息所有权，真实LINK_READY后Host出口调用原厂restore一次。

上述消息字段依据已保存的本机map action、FSM注册及调度表/ROM证据，不能外推
为其他SDK ABI。first-map选图、首事件屏障、每事件follow-parent及readback故障
处理保持。标准56B wire、PCM、缓存、r1/2ms、credit、时隙、父周期及lead不改。

manifest显式arbiter2/entry2；OPEN_MAP_ENTRY version2增加首次held消息event/
destination。仅有界复制，仍在实际退休任务出口打印。工具同时保留version1解析，
版本不能混用；新reason5证据还必须与FIRST_MAP_BIND的acb对应。记录不齐、饱和、
held期间仍queued MAP或首live缺失继续失败。新工具重放5f08ae6b真实FAIL仍FAIL。

host-open-map-controller-20261113-r2为410/410，pool-r1为411/411（ASan+UBSan）。
模型覆盖正确跨任务Controller消息保存、Host跨任务释放/读取拒绝，以及错误event/
destination、peer/角色变化、旧LM、空LM、IRQ、已有procedure、容量、超时和取消。
179项相关工具测试通过，新增typed2/2、身份缺失和坏帧反例。一次工具启动误列了
四个不存在的测试模块，原始r3日志保留；纠正后的r4为179项，未将启动错误算通过。

两个build-open-map-controller-node{1,2}-20261113-r1 SDK exit0；315项组件输入与
两模型和当前源码相同。签名SHA256：

- node1 3615df06fd666e3e1ebc1f63d0abe10592ef95a422974b723ecbe8637c93cbd8
- node2 cd0c1a7048149364165f9575ebe4c1c456a166895e1a84f7ab599e6ed8d0aa00

静态选定OPEN路径2816B；defer48B、native start208B、map_record128B、退休report
480B。组件SRAM输入88871/88859B，writable88843/88831B，各较5f08ae6b增加16B；
代码/只读115787/113872B单列。不是任务峰值、WCET或完整Host/Controller/堆/EM预算。
结果、复现命令、输入哈希和工具快照归档open-map-controller-software-evidence-
20261113-r1。此提交软件范围不等于硬件修复，优先G301/T305验证跨任务save/restore，
通过后再交换角色和10+10矩阵；未放行320B PCM及全目标验收。

### ca10935c两角色首轮硬件：分支验证与新的等待边界

control-open-map-controller-g301-20261113-r1原控制及独立map观察PASS。G真实
held请求来自task6、Host owner15，event721023(0xb007f)、dest2031616(0x1f0000)，
first_reason5、deferred1/restores1、map_queued_held0；没有硬编码task。两端109事件，
首8身份/live/effective完全一致，初图ffffff0700ffffffff0f/effective38000。
运行中counter8/effective49040切f7ffffffffffffffff0f，counter108/effective57040
切fcff1f41feff3f00ff0f；两端完整reservation均不跨边界，LM/SED读回有效。正常
STOP/RELEASE和正式资源账归零。这验证了本轮实际跨任务save/restore和后续切图，
不是仅静态wrapper链接或偶然deferred0的通过。

交换G305/T301的control-open-map-controller-g305-20261113-r1原控制及独立观察
FAIL。两端父sample1/sample2都无timeline（MAP BUSY/revision0），随后收到同次
0x22/ACK，service_channel_poll返回ARG(-1)，CHANNEL_BUILD_RETIRED为admission0/
installed0/scheduled0/retained0/crypto_consumed0；无首事件live证据。正式故障出口
显示媒体对象/队列/TXPD/buffer0，但native_retired0，不能冒充正常生命周期通过。

这不是证明两端首事件真实图不同。源码同时揭示一个必须修正的等待依赖：owned OPEN
可在timeline为空时进入map hold；随后first_map_ready必须等真实settled timeline，
而hold可能把产生该timeline的首个native MAP请求保存至尚不可能到达的LINK_READY。
另有audio_radio_project对已过instant返回ARG的既有路径。本轮没有安装前的held入口
记录，尚不能据此逐条证明该轮的具体延期/ARG指令，保留该证据边界。

下一步在OPEN publication前同一排除区要求可信settled initial timeline，使其缺失
时保持BUSY且不获取hold/分配消息/消耗serial，允许原生MAP正常推进；仍用原deadline，
不固定等待，不以当前寄存器图填造timeline。首事件完整窗口/安装前复核继续。
20轮矩阵因第二角色失败尚未启动，320B PCM未放行。两轮固件均为ca10935c，SHA见上，
45s完整采集；硬件证据open-map-controller-hardware-evidence-20261113-r1核验99/99。
旧FAIL/未完成项及全goal保持。没有debugger补证、硬件参数调整或重复覆盖失败。

### 初始timeline publication屏障

接续ffb96c00，在owned G0x22的同一次IRQ排除中、原deadline检查之后且原生消息
分配之前调用已有first_map_ready。可信timeline缺失/未settled、已有MAP procedure、
LM/SED尚未一致时保持BUSY，不发布、取hold、消耗serial/scope或修改输出token。
service仍以新parent生成完整提案，在原请求deadline内重试；没有新定时等待、
默认有效instant、私有map字段或关掉分类。坏timeline仍原样报错，时钟/身份/
安全epoch、实际首reservation选图、分配前/发布后和首事件屏障继续有效。

主机模型明确从无timeline进入：第一次owned OPEN BUSY而native MAP action不被
保存；QUEUED、ACK但未effective、pending procedure及SED不同仍BUSY；真实effective
和SED就绪后首次publication得到serial1；deadline9000不延长，恰好9000返回TIMEOUT。
原跨任务保存、Host owner拒绝、取消/销毁、队列满和一次restore模型继续通过。
首版r1模型因新增夹具使用含保留位的wire_map而四项失败，保留原日志；生产校验没有
放宽，改合法6→12图后最终host-open-map-initial-{pool-}20261113-r2为410/411全通过
（ASan+UBSan）。179项工具测试通过，不把主机边界模型当硬件MAP握手。

两SDK build-open-map-initial-node{1,2}-20261113-r2 exit0、315项组件输入与模型/源码
一致。签名SHA：node1 0ce0b1b6e7b3fab508b1cbd88662f0e3819604064e59d0c5a94cad03ff7eaa52，
node2 8f094204ce98fe48bdf06372b625b6dab57e63c6aa17578a9d876d05a898d5c4。
静态选定OPEN2816B，report480、start208、map_record128、defer48B，SRAM较ca10935c
不变，代码/只读+34B/端。此为输入段/选定调用路径统计，不是完整峰值/WCET。
软件归档open-map-initial-software-evidence-20261113-r1；此刻尚无本版硬件结果，
优先复测G305/T301。无真实MAP转变时仍不授予无时序的初始图；该能力边界不能
通过固定all-map或等待一段时间后假定settled绕过。20轮和PCM继续未完成。

### 127b3e5f G305/T301：选图已一致，publication clock超时

control-open-map-initial-g305-20261113-r1为45s空ISO，原控制/独立观察FAIL，未覆盖
首live，也未开始下一复位或矩阵。正式CHANNEL_BUILD_RETIRED显示：G安装/调度1、
native_retired1；T admission TIMEOUT(-8)、installed1/scheduled0/retained0/crypto0，
native_retired0。两端最终媒体/队列/TXPD/buffer账为0，不将其写成正常生命周期通过。
因此前面的“安装前”简略说法应细化为：T配置安装后、scheduler publication之前。

采集进程确认终态后，复用既有一次性halt/cache同步/AP1组件SRAM导出/resume工具，
不复位、不烧录、不调用固件函数。两板均exit0且恢复running；原日志、布局、原始
SRAM、ELF/GDB离线解码在open-map-initial-postmortem-g305-20261113-r1。
这是故障诊断，不能替代正式首live/回调成功。

诊断两端接受head/revision1、effective54640、SED ffff7f0000fe3f80ff0f，G真实
queued/pre/effective/ACK均1、T late1且approved/settled、timeline fault/truncated0。
因此本轮不是已证首事件map分歧；也不能据此证明首事件实际一致。T precheck成功，
publication checks1/stage3(CLOCK)/reason0/published0、admissionTIMEOUT；G两次guard
complete、scheduled1，尚无原生首事件时父链被T故障清退。G hold没有新延期请求。

源码stage3仅有ws63_native_clock_latch可返回该TIMEOUT，其有限256次轮询耗尽后
原native资源已释放且未schedule。没有原始latch寄存器采样，不能进一步断言硬件
busy原因或耗时。该独立失败不应被称为map安装/读回故障，也不通过改变slot/lead
或固定等待处理。下一步核对该安全退休后的可重试边界及原deadline；消费过crypto
identity、已schedule或可能保留引用时禁止本地重装。原FAIL继续保留，M0～M5未完成。

同一127b3e5f候选随后control-open-map-initial-g301-20261113-r1原控制及独立观察
PASS：每端107事件，首8的wire/事件身份/effective/live map一致；counter60/
effective54720双方切到ffff3f0300ff3f80ff0f，完整窗口无overlap，正常STOP/RELEASE及
资源账归零。本轮deferred/restores0，不能替代ca10935c真实保存/恢复分支的证明。
两轮最新候选均保留，汇总硬件归档open-map-initial-hardware-evidence-20261113-r2。

阶段结论：已实现并验证有界live map证据、首图timeline绑定/安装/首事件屏障、
Controller真实入口身份及native队列协调、初始timeline publication屏障的软件
边界，并有G301真实建链/切图与一次跨任务save/restore硬件证据。G305的最新失败
已缩小为publication CLOCK超时；尚无该角色首live通过，不能宣称10+10稳定性、
整体map建链一致性或正式320B PCM通过。下一安全边界继续处理该失败，维持原
deadline、所有权和已批准参数，不通过重复重跑挑成功样本。全goal仍ACTIVE。

publication CLOCK退休后重试的接续实现、证据和边界见open-clock-retry.md；它不改变
map策略或既有失败结论，不宣称已完成角色交换矩阵/PCM。
