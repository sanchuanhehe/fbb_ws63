# 初始父信道图的可信来源与无变化分类边界

## 当前结论索引（2026-11-13）

本文件按阶段保留调查历史；后文旧的“尚无硬件结果”只适用于当时提交。
最新默认候选5bbe2251在原20轮修复矩阵之后另做两角色空ISO及320B/10ms PCM：
四轮首8/live-map/完整reservation/readback/资源检查通过；空ISO各107/106事件每端，
PCM合计1200正式回调、1182消费、18回调后STOP取消，补零/native错误0。原PCM
总FAIL及TX UNCONFIRMED保留，实际源仅约3s，无E2E/长测通过。此次共享LLCP改动
使镜像变化，因此没有用旧矩阵替代新默认回归；详iob-update-owner.md末节及
iob-update-control-hardware-review-r1.json。后续原生更新后端仍未完成，goal ACTIVE。
原ea9ddaa93失败仍为FAIL：没有首事件live证据，不能补判为空口持续异图，也不能
追认为验收误报。9898703c2先补首事件/转换观测，b6c2d2e48绑定完整首reservation
并在发布与真实事件复核。随后实测暴露另一边界：分类结果不变时原厂请求不会
产生MAP事务，单等自然变化无法保证取得可信初始timeline。2fa777b2通过原厂
FSM、正常0x13与ACK/effective流程准备初始图，保留T late的真实事务证据，
没有以当前寄存器图、固定延时、全信道图或关闭分类代替。

最终2fa777b2空ISO交替20轮（G301/T305、G305/T301各10轮）已完成，原控制、
首8事件身份/live图、整段窗口及STOP/RELEASE资源检查通过，两端4266事件回调。
首轮新增observer的原FAIL及显式只读纠正仍保留；见下方矩阵章节和封存索引。
此前5981bb612源码在关闭新增PCM观测时重建的空ISO签名与该矩阵两份镜像逐字节
相同（default-zero-iso-equivalence-r1.json），因此复用原20轮，不重新刷同一镜像。

这足以进入本候选320B/10ms PCM阶段，不是对所有map负面分支或无限运行的保证。
两端plan不同但首事件收敛的硬件场景、缺失late、强制跨图窗口等未全部实板覆盖；
没有删除原plan检查。最新PCM同参数观测/关闭观测/再观测记录接续在
default-zero-observation.md；各轮仍须独立具备首事件/live证据，不能靠有效RX替代。
完整M0～M5、正常0x25/0x26及AUTO、安全、恢复、时延与长测仍未完成。

接续bec84f6c、cf3f071f，完整goal ACTIVE。此里程碑补只读、可复现的根因证据，
没有改运行代码、放宽OPEN或启动图屏障、触发分类、烧录或复位设备。
当前没有构建/硬件实验运行；原有.gitignore和tools/iso_probe等无关文件保持。

## 直接实板证据

control-post-parent-report-pcm320-g305-20261113-r1，两端公开op2超时、PCM0、
native installation0。OPEN首次G/T probe都是revision0/count0/pending0，LM协议
图feffbfffffffffffff3f、SED ffffffffffffffffff0f。G在map-ready阶段等待94次，
T等待OPEN94次。末次周期probe仍BUSY，退休快照已有revision1/effective30560：
G approved1/settled0，T late1/settled1。不能从末次快照倒推首次queued/settled
时点，更不能直接相减两板TCXO。原始FAIL及全部资源退休记录不改变。

已有20轮空ISO和G301的有效PCM首图证明的是具备真实transition的已测路径；
没有证明“初始图始终不变化”也能完成OPEN。本轮G305不足以证明每个BUSY都因
图不变，但结合下列本机指令，可以证明当前等待策略并非通用建链实现。

## 本机原生控制路径：审计而非硬件结论

Controller libbgtp.a SHA-256：
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f。
ROM SHA-256：22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。
abi-initial-map-contract-20261113-r1保留五个原始对象、符号、重定位、隔离函数及
ROM消息函数，result.json保存输入哈希和全部实际提取命令。正式工具的15项
指令witness检查通过；所有地址为对应函数内偏移，不能当最终链接地址。

| 证据 | 实际行为 | 对WS63的含义 |
|---|---|---|
| lm_gle_req_map_upd_act +0x86/+0xd0 | 从Host分类取得候选并经实际扫描/共存筛选 | 请求不是指定最终固定图；必须保留原分类策略 |
| 同函数 +0x10a..+0x11c | 比较LM+95与10B候选；相等时a5=0，跳到+0x4c返回，不调用+0x126构造器 | 周期定时器可继续跑但没有真实transition；等待自然更新不能保证进展 |
| 同函数 +0x132..+0x13e | 继续设置原0xb007f timer | timer活跃不是已产生图事务，不能靠新固定延时假定完成 |
| dm_gle_hci_set_chnl_cls_act +0x5c/+0x66 | Host分类相同，跳过+0x8c的广播 | 重发相同0x0409不能当作必然刷新；不借用原--map-update固定掩码做产品修复 |
| lm_gle_create_map_srv_fsm +0x04/+0x6a/+0xa6 | 分配24B、建立真实native service、转发原消息；成功返回2，失败释放自身分配并返回0 | 不能把0当已创建；消息转移/失败/销毁必须先核查，不直接调它伪造完成 |
| lm_gle_acb_init_desc +0x2e/+0x32 | 构造参数+50..59复制到LM+95..104 | 有真实初始图来源；与Host bind时读当前LM是不同证据 |
| 同函数 +0x02/+0x0e/+0x14 | 输入role60→LM52，peer63→LM69 | 初始图需绑定正常连接身份、角色、代次，不能只按acb索引猜匹配 |
| lm_gle_acb_init_task_param | 前60B复制；local stamp来自输入72/fine76；T的差值另读wire0 | 本机local时间与wire时间不能混用；没有证明wire0应再次加24bit offset |
| lm_gle_acb_start、start_init_map | 先发连接完成，再启动原生评估和timer | 函数名称的init_map不是已完成MAP指示或已获得effective instant |

目前first_map_ready要求可信timeline/revision、settled/approved、无MAP service、
LM与SED一致。这些屏障仍保持；本审计不把revision0、map_pending0或图非零授权
为可安装。首reservation整段、安装前身份/安全/资源复核、每事件follow-parent、
readback和故障清退也不改变。

## 标准核对与推导边界

本地T/XS10002-2025 V2.2.0 SHA-256：
2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7。
已逐页渲染/查看物理PDF98、99、134页（印刷92、93、128），文本及PNG在
abi-initial-parent-map-20261113-r1。复现：pdftotext -layout原PDF；pdftoppm -f98
-l99及-f134 -l134 -scale-to1400 -png原PDF。原PDF只读，没有生成修改版标准。

§7.1.4.3表29/30的传输指示为2.4GHz60B，含32bit系统基础时隙顺序号（范围30bit）、
24bit微秒偏移和80bit可用跳频图；时隙顺序号描述事件组起始。native60B布局
和字段偏移与表的长度相容，但这不自动证明当前调用者何时接纳/发送了这些
字段，也不证明它们在后续断链/重连中的有效性。尤其不能将wire0改解释成
“当前时钟再加offset”、忽略fine或从T提前接收窗口反推共享effective instant。

§7.2.9图64要求G发地图指示，并按生效时刻处理旧/新图，考虑T未收信令。
已查段落未要求为了IOB必须先发生一次自然分类变化；也没有由此证明可以
跳过peer ACK或把单方snapshot当标准事务。相同图主动刷新能否复用本机真实
MAP procedure仍需核查接收/ACK、原生消息所有权、超时、取消和父销毁，不能
仅凭构造器存在声明已支持或标准互通通过。

## 后续实施选择及不可省略的证明

当前可研究两个真实来源，尚不授权安装：

1. 正常连接建立报文的初始图与共享时间身份：需要在原参数被释放前捕获，核对
   G/T实际生产者、字段更新时间、首有效事件、fine转换及native接纳结果；绑定
   native对象/peer/role/父代次，并覆盖发生于Host bind前的MAP更新和销毁。
2. 在不改变分类策略的前提下，正常请求一次可验证的MAP procedure；若分类图
   未改变，也必须有真实标准指示、ACK、有效时刻和LM/SED退休证明。不能将同
   掩码HCI成功当成这件事。ROMfsm_msg_alloc增加20B头并返回payload地址，
   fsm_send_basic_msg会报告分配失败；新命令若采用该边界，必须明确正常队列
   接纳、消息forward返回2、native clear及旧generation/同地址复用的语义。

先完成上述所有权/时间身份检查并选定最小正常协议接入，再实现对应模型与
两角色空ISO，保留全部失败，然后重跑本版320B/10ms PCM。不要反复只挑有自然
图变化的成功样本，也不靠关闭分类、固定all-map、私有wire字段或新等待绕开。
本问题不替代Host迟到、native错误、TX UNCONFIRMED、安全/恢复/SLE/AUTO或长测。

## 工具、反例和真实验证范围

复用audit_iob_abi.py新增--initial-map-only --rom；不额外散落另一份提取脚本。
仅允许新artifacts子目录；错库/错ROM在输出前失败，不混合其他模式。指令检查
要求隔离函数、真实指令列及对应重定位，不能把数据/符号名当调用。

    python3 tools/ws63_audio/audit_iob_abi.py NEW --initial-map-only --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_initial_map_abi test_open_map_abi test_iob_clock_audit

14项通过，包括真实原库、改等值分支/返回值/forward参数、错误输入偏移、把
local/wire时间互换、无指令的重定位、重复函数及混合模式/错哈希不产生输出。
这些是静态提取/工具测试，不是Host媒体模型、SDK构建或新硬件结果。运行组件
未改，不重复构建/烧录。此前cf3f071f的410/411/两SDK结果保持原范围。

## 普通MAP刷新接入（接续10826351，软件验证完成，硬件待执行）

本次选择通过正常父MAP procedure建立真实时序身份，不从当前寄存器快照补造
初始transition。首次configured channel bind时调用initial_map_request：T不发送，
G若已有观察到的事务则保留原流程；否则仅向原parent FSM提交一次0xb007f空载荷
消息。返回OK仅是请求入队/已经提出，不是MAP生效或IOB就绪。分配/发送失败
返回RESOURCE，原channel尚未发布；重试不复用或释放已移交native的消息。使用
ROM原fsm_send_basic_msg的实际0/-1结果，不把void调用当成功。没有新增消息队列、
应用/ISR回调或媒体池；20B消息及MAP service仍由原FSM及原销毁路径管理。

只对原libbgtp的lm_gle_acb_srv_map.c.obj唯一memcmp重定位（request+0x112）换到
ws63_initial_map_compare；不是全局替换memcmp或改库原文件。prepare_overlay在
修改前后验证函数section、位置、R_RISCV_CALL和唯一目标；错误立即失败。包装器
仍先调用SDK libc的真实memcmp，再交给私有初始准备策略。原分类、PHY转换、
扫描/共存筛选、新图计算、instant/pre计算、24B构造器、消息forward、LLCP0x13、
ACK和有效时刻处理均使用原native代码。唯一行为差异：

- 当同一live G绑定已明确请求、尚无任何可信map revision/timeline、无OPEN hold/
  MAP service，且原生本次新候选恰与LM旧图相等时，可以返回“需要发送刷新”。
- 仍校验恰好10B、真实LM95地址、协议保留位和至少两个信道；不改候选任何字节，
  不固定全信道/外部掩码，不关闭后续分类。其他连接、普通SSAP、T、未arm、错
  generation/身份、IRQ、重入/嵌套/异任务或已记录首事务均保留原比较结果。
- Native constructor实际返回2表示原消息已forward，返回0不能算建立成功；不
  代替native分配/释放。作用域只持有标量，不存栈指针；close可启动取消，但在
  action活跃时BUSY，不清除仍在引用的binding。父销毁立即禁用初始准备。
- 同图的新revision仅由原QUEUED/ACK/EFFECTIVE或已接受T late hook实际记录。
  first_map_ready、settled/approved、map_pending、LM/SED、完整reservation选择、
  first_event复核、parent/peer/security/时间/租约和逐事件readback全部保留。
  没有新延时、延长公开或native deadline，也不改PCM/cache/r1/2ms/credit/时隙。

INITIAL_MAP_PREPARE是退休任务的一条有界状态，parent生命周期一次。requests是
请求接纳数；actions/comparisons/forced是原native处理/策略分支次数；forwarded
是native返回2，forced_forwarded明确区分同图刷新真正移交与内存失败后的尝试。
它们均不是peer ACK、空口成功、首事件已安装或正式应用交付。sat/时钟/缺行
独立报告；不因观察错误把原协议失败改为成功。被父销毁的状态可读至显式LLCP
close，旧generation或错任务不可取，且不再解引用被释放的native对象。

service_channel_initial_map_version=1显式声明策略；普通SSAP为0。配对构建要求
同版本及既有map binding/arbiter2。新观察器要求本parent/role唯一状态、计数和
时间合法；forced_forwarded非零时，还必须有实际父事务revision1的old==new、
approved/settled1（取仍完整的parent tail或对应first-parent witness），以及原有
首8/live-map/readback/窗口完整性通过；不能要求首个child仍选择revision1。请求或forward
单独不能通过。版本0及历史记录不变，未执行同图分支的成功不能算该分支硬件覆盖。

### 软件与边界

- host-initial-map-refresh-20261113-r1：411/411；pool-r1：412/412，ASan+UBSan。
  新模型验证请求失败/重试/幂等、G/T、Controller非Host任务、嵌套/IRQ/身份回退、
  scope一次比较、无伪造timeline；请求/forward后仍BUSY，真实queued/ACK/settled/
  SED/首窗口都满足才可选。旧代次/close取消/父销毁不复用旧准备状态。
- 130项工具测试通过；r1两处夹具错误（缺live-map依赖、替换误改相近字段）的
  F/ERROR保留，修正夹具而未放宽实现；29份旧观察对象完全相同。
- 六SDK build-initial-map-refresh-{iso_lifecycle,ssap,pcm320}-node{1,2}-20261113-r2
  exit0、完整性核验通过。315项组件C/H/CMake与两个模型及当前源码完全相同。
  初版iso node1 r1已编译链接，但新检查只认memcmp直接调用而失败；实际SDK为
  __wrap_memcmp跳到libc memcmp。新增真实指令edge检查，验证该跳板只有一次
  j、libc不重入本组件；缺失/数据伪调用/递归反例失败。原失败镜像从未烧录。
- 签名SHA：iso1 84ff1904b64f0e27681b7f7dec62272033167ce138bea170c35cbae3bc29715b；
  iso2 c6fe0a9b8866f7445f923a34b47f18b9ce29c96dd9a98c072809d42f189b5c62；
  ssap1 17deaaa465e730759e26d2c9e207f8914286caddc371a6c7130dee18165d3d1b；
  ssap2 3624f42e712298e10c160dbe0b2adb3862bb9adf2bb42bc29938df887951d4be；
  pcm1 3f97abae05a54201fecc15dc9cbe54333e4e5defeebc8faec74af4304ee824d0；
  pcm2 c674890cbbc660404cdaac8b69118ca26a2e510f593349d756d0d311593871a3。
- PCM静态组件SRAM105149→105362B（+213：LLCP148、service65）。ISO89862/89850B，
  SSAP61192B，分别分账，不能混算厂商Host/Controller、EM、栈、堆峰值。新标量/
  状态不是PCM缓存。动态native消息/service峰值尚未量化，不能把静态213B当全部
  内存影响。静态选定ISO/PCM OPEN2816B不变；SSAP无该路径，不记成0B。
- 请求32B、Controller enter/compare48B、包装action32B、比较wrapper16B入口帧；
  不是同时驻留峰值或任务栈/WCET上界。未证明所有安全、异常与嵌套路径。

软件证据initial-map-refresh-software-evidence-20261113-r1保存全部输出和命令，
software-review-r1按档记录SHA、输入、内存、帧。模型/构建/静态审计均不计硬件
通过。先两角色空ISO、首8真实图/资源退休，随后交替10+10，保留全部失败；
通过后再做本版320B/10ms PCM与普通SSAP。T绑定前丢失事务、native分配失败、
MAP未ACK或超时等现场边界仍需验证，不能用等待或当前图补证。完整M0～M5/
AUTO/安全/恢复/时延/长测不因本候选缩减或完成。

## 2fa777b2首轮G305/T301：真实同图刷新成功，首media已合法前进

control-initial-map-refresh-iso_lifecycle-g305-20261113-r1为45s完整空ISO，无PCM。
flash/reset/image SHA匹配上列iso1/iso2；原control-result为PASS。两端均107个真实
IOB事件，首8身份/live图一致，native STOP/RELEASE/TXPD/buffer/RX队列全部退休。
G状态requests/actions/comparisons/forced/forwarded/forced_forwarded均1，native_result2；
T全部0，未额外发起刷新。不是仅测试自然变化路径。

实际父事务revision1两端instant36400、old==new==feffbfffffffffffff3f：G queued1/
ACK1/approved1/settled1，T真实late1/approved1/settled1。之后正常自动分类产生
revision2/instant44400和revision3/52400，首IOB事件使用revision2；首事件及当前
实际LM/SED、reference/whole reservation和转换均一致。这说明同图请求实际走
了标准native事务，并没有固定分类图到首IOB或用寄存器快照冒充effective。

新增观察器初版误要求FIRST_PARENT_MAP（首media实际采用的图）也必须old==new，
因此该条额外检查FAIL；所有原首图/窗口/运行切换检查仍通过。原独立r1 JSON及
原始UART保留，不能称它原来已通过。修正为在已有真实父历史中核对revision1：
只有完整、已接纳/settled且old==new的实际记录才可证明刷新；首media可以使用
后续合法head。若revision1丢失或重复记录矛盾，仍FAIL/UNKNOWN，不以计数补造。

channel-map-independent-r2.json是同一轮数据的只读重判，全部首图/首8/运行切换/
readback/准备状态通过，不是第二轮硬件，也未重写control或r1。新反例覆盖
“刷新1、首media2”合法、只有media2而缺刷新1失败、重复矛盾instant失败。131项
工具测试通过；29旧对象重放仍相同。运行代码/315组件输入/固件均未变化，因此
不重复模型和SDK构建；新工具及说明另行提交。还没有第二角色本版结果或20矩阵，
继续先空ISO，不跳过门槛执行PCM。完整goal未完成。

## 2fa777b2：本候选20轮交替空ISO完成

后续G301/T305首轮也通过：106事件/端，候选图自然变化，未强制同图比较。
随后严格G305、G301交替至各10轮；全部原control-result为PASS、当前独立首事件/
live-map及资源检查通过。两端累计4266次原生事件回调，每轮106或107次/端；
45s是完整观察窗口，不是45s持续IOB或PCM。空ISO没有PCM源运行时间。
11轮实际forced_forwarded=1，其中G301三轮、G305八轮；另九轮沿原自然变图路径。
每轮均保留首8事件、真实父事务和后续正常分类；没有关闭分类或固定信道图。

运行源码2fa777b24692720f40b5758a1a8d6227dd4b6877，与前述六SDK相同。
矩阵状态initial-map-refresh-matrix-20261113-r1.json已finished；独立重放核对所有
原UART/control、固件/flash/reset元数据、protocol到SED转换、配对版本、角色/
时序/唯一采集及首图/运行变化/readback。20轮initial plan相同、首事件及首8 live
相同、完整reservation无已知transition重叠、fault/观察overflow为0，STOP/RELEASE
资源账通过。条件时间投影及已存窗口的检查不等于校准RF时刻或物理误差界。

首轮G305旧observer r1 FAIL仍保留。矩阵新增显式--observer-review，SHA固定原
receipt、原失败和修正JSON，记录ec0fed3b工具提交及理由。只允许唯一
initial_map_preparation从false转true与其派生判定改变；其他内容必须完全相同，
新原始重放必须等于修正版，原control/capture失败仍失败。其他19轮无此选项；
没有改写旧结果或把只读重判当新执行。90项相关工具测试通过，含SHA/额外改动/
重复重判/原采集失败/版本类型/错source反例。未改C/H/CMake，不重复模型或SDK。

复现入口是channel_map_evidence.py --matrix --observer-review
artifacts/ws63-audio/initial-map-refresh-observer-correction-r1.json，依执行顺序传入
initial-map-refresh-iso_lifecycle-hardware-g{305,301}-20261113-r{1..10}.json。
完整argv保存在initial-map-refresh-matrix-analysis-command-r1.json；输出
initial-map-refresh-matrix-independent-r1.json。执行工具不操作设备；原serial_flash
会写授权应用并nRESET，control_campaign会复位采集。原编排逐轮保存在driver.py。
封存入口initial-map-refresh-matrix-evidence-20261113-r1/index.json保存原始UART、
旧FAIL/修正版、全部控制结果/flash/命令及工具文档快照，verification.json核对SHA。

本候选空ISO先决门槛已达到，下一步执行相同组件源码的320B/10ms双向PCM两角色。
不能用本矩阵结案原ea9ddaa93无首事件证据的FAIL，也未实板覆盖plan不同但首media
收敛、强制跨边界/分配失败、丢失初始late等所有负面分支；模型与硬件范围分开。
首事件屏障/正常刷新此次短测成功，不构成无限map历史、1h/24h或完整M0～M5保证。
Host迟到、native RX错误、TX UNCONFIRMED、时延校准、native0x25/26/AUTO、安全、
异常恢复及完整普通SLE仍未完成，原缓存/r1/2ms/credit/slot与验收门槛均未改。

## 同源320B/10ms PCM两角色短测：图一致，PCM仍有独立未完成项

20轮矩阵封存1240/1240项SHA核对通过，工具提交9ef2a119；之后才执行
control-initial-map-refresh-pcm320-g{301,305}-20261113-r1。两轮均正常进程退出，
独立map观察通过：首事件/首8/live/effective/whole span/后续变化/readback完整，
初始准备和真实父timeline有据。POST_PARENT报告version2均确认parent实际退休，
两端公开STOP/RELEASE成功，最终native TXPD/buffer/RX与公开池归零、credit2。
不是用PCM收到一帧替代首事件证据，也没有为PCM另改无线或播放参数。

每轮G正式提交300、T提交303，T另有1次无credit拒绝；全部603个已接受TX均
programmed/returned/Host collected603，最终queued/inflight/done0。两轮合计1206
安全退休，不能叫1206个空口成功。TX仍UNCONFIRMED，旧pcm_tx_success仍FAIL。

|轮次|接收角色|正式正确回调|数字消费|STOP回调后取消|补零|
|---|---|---:|---:|---:|---:|
|G301/T305|G301|297|291|6|2|
|G301/T305|T305|299|296|3|1|
|G305/T301|G305|297|291|6|2|
|G305/T301|T301|299|296|3|1|

合计1192有效回调（381440B PCM）、1174消费、18回调后STOP取消，内容错误/
重复/ISR应用回调/公开迟到/乱序/溢出均0；另有6次补零，不能计作接收成功。
四端各1个原始native错误0x8081，位义及缺帧的一一对应未证实，不命名为CRC/MIC/
flush或空口丢失。service push_failed/periodic expired均0，不代表其他Host等待/
播放问题已修复；6次补零没有本轮完整逐帧归因，不用总数闭合替代证据。

SOURCE_RUN实际生成首末间隔：G3012989799us、T3053029953us；交换后G3052989778us、
T3013030032us，各自本机时钟、clock_errors0，generated分别300/304/300/304。
这不是45s持续PCM。独立runtime_time_observation中source_well_formed为true；
CONSUME_RETURN/RECEIVE_CACHE samples均0，联合observation_pass=false（未行使），
不能从该空计数推导接收完成到消费延迟或端到端100ms通过。四端Host栈峰3368/8192B，
仅是此短测路径的观测，不是完整安全/异常栈上界。

两份原control-result仍为FAIL且未重写。实际失败项均为pcm_tx_success、
pcm_ordering、pcm_deferred_trace、pcm_rx_ownership、pcm_source_policy；后四项
须分开：前三种顺序检查仍假设旧pre-close输出；source_policy则要求实际生成
时刻等于计划origin，不能当成输出布局问题。各自子检查仅emission_order、
ordering、first_source失败，实际所有权分区/退休/计数检查通过。未来须显式版本
修订契约并保留旧判据，不能把实际时间写成计划时间或仅改验收器抹掉FAIL。

initial-map-refresh-pcm320-review-r1.json保留逐板原结果、SHA、正式计数、TX ledger、
RX分账及SOURCE_RUN；独立重放analyze_control(write_result=False)与原JSON一致。
本阶段只证明最新候选在两角色经正式应用接口交付了正确320B PCM，并且图与资源
门槛通过，不证明99.9%、1h/24h、校准E2E、加密/恢复/完整普通SLE或AUTO完成。

普通SSAP随后G301/T305、G305/T301各一轮45s完整观察，两份原control-result均PASS，
只读analyze_control重放不改文件；它是基础发现/连接/服务事务及清理冒烟，不是
完整普通SLE或第三方互通。SSAP构建initial-map版本0，保持未arm的原比较结果。
四轮PCM/SSAP全部原始UART、两份PCM FAIL、固件/flash/reset元数据、manifest、
命令及独立校验保存在initial-map-refresh-media-evidence-20261113-r1/index.json。
软件与20轮矩阵索引也分别核对，复现使用原build命令、serial_flash、control_campaign、
channel_map_evidence及analyze_control --read-only；serial_flash会烧录/复位，
control_campaign会复位采集，其余上述命令不操作设备。
下一步继续有版本的诊断/实际源时间契约、补零/原生缺口归因及既定协议工作；
保留原判据FAIL，不靠扩大缓存、移动r1或改TX未知状态让总结果通过。
