# 同步字身份缓存：保留实时安全检查的隔离优化

2026-11-06，接续44478622f919358be80bd8136e31ff6aeee983bf，goal ACTIVE。
M0～M5和批准stereo5ms/1440B/4MHz/AUTO/≤30ms不变。本候选仍为加密1440B/10ms mono、
60ms接收缓存/100ms期限及原2ms门槛；不改无线、r1、源相位、播放、队列、TX结果或credit。

## 独立核对的重复工作

实际74bdd459 node1-r2 ELF中ws63_parent_crypto_iob_live为0x27c310/220B，直接调用
identity（0x27bd3a/38B）。后者调用audio_iob_syncword_validate和encode；validate自身
又编码一次。正常输入等价于每次重复两次type1多项式/LFSR编码及32bit游程检查。
源码和实际FUNC调用均核对，不是根据符号存在推断控制流；整个旧live调用持有IRQ锁。
四组既有正常约60s源的task/isr检查数分别11903/12035、10505/12031、10788/12029、
11941/12032，均live_failures0。这些是调用数，不是测得CPU耗时、IRQ最大时长或迟到根因。
原ELF边界、源码提交、原UART哈希/计数见crypto-identity-cache-baseline-20261106-r1。

## 缓存范围与保留的检查

默认OFF `--pcm-crypto-identity-cache`，只允许secure PCM。当前identity函数只处理原有
frame0/type1逻辑ID；不将其推广至别的帧型/ABI或加密算法。这里只缓存纯确定性计算结果，
不缓存“鉴权成功”“加密有效”、原生存活状态、key/IV、发送/接收结果。

构造函数ws63_parent_crypto_install_iob仍独立调用原identity验证/编码，并核对当前SED、
角色、类型、零计数器、保护状态和原事务。仅在同一个IRQ保护的所有权提交中，记录该次
安装的父acb/generation、事务epoch、id及mask；部分安装失败保留原所有权并清除缓存。
缓存位于同一个私有parent owner内，不是跨连接/跨会话全局表，原单父连接限制不变。

每次live检查：

1. 原live_parent先核对owner、acb/generation、sealed/fault、当前Controller身份及SED保护。
   任务上下文仍实际查询gle_sm_link_is_authenticated/encrypted；ISR不新增Host链表访问。
2. 对当前claim_id，installed_identity只接受完整匹配的独立缓存元组且valid==1。
   旧代次、错误事务、claim被改或无缓存均拒绝，不用旧mask顶替新身份。
3. 仍逐次核对iso_active、iso_handle、claim_epoch/id、实际env指针、SED类型、实时保护位
   和SED中的实际同步字字段。缓存mask损坏与SED不符仍拒绝，命中不等于安全检查成功。
4. 非claim/零ID保留旧identity验证错误路径，避免把既有UNSUPPORTED等一概改为成功或
   其他结果。它不获得当前缓存；该冷分支仍可能编码，不能声称所有调用都没有编码。
5. 失效/重复材料/rekey及parent retire通过原erase路径清除缓存；child retire必须先确认
   两个native env都消失再清。ID烧毁水位、硬件counter、资源静止/代次隔离规则不变。

私有结构/非秘密observation仅在开关ON扩展，所有组件统一重编译；不改ROM/Controller/
标准报文ABI。公开遥测只新增cache安装、命中、冷miss、拒绝和清除计数，不输出mask/key/IV。
quiet CRYPTO_IDENTITY_CACHE v1跟随同一parent生命周期，严格版本成对声明。
hits+misses+rejected必须等于旧task_checks+isr_checks，清除与安装/退休分账。
命中后SED检查失败仍同时计入旧live_failures；部分安装失败可以有cache安装和清除而
旧installed为0，这不能被当成成功。派生计数不授予安全、空口或PCM通过。

## 验证与重现

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_crypto_identity_evidence test_parent_auth_evidence test_secure_pcm_evidence test_phy_evidence test_pcm_profile test_host_stage_evidence test_relay_budget_evidence test_wake_budget_evidence test_r1_failure_evidence test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK_DIR
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

模型实际链接包装原validate/encode入口，正常task16次/ISR16次检查不再调用它们，而任务
鉴权/加密查询仍各增加16次。构造仍独立调用原算法，非claim/零ID仍走原冷路径。覆盖
缓存valid/父/代次/事务/ID/mask损坏、SED损坏、旧claim、parent鉴权/加密/保护/存活丢失、
部分安装失败、retire前资源保留、新事务及key/IV擦除。完整旧crypto模型及G/T错误密钥
注入模型也在ON下运行。该包装是主机调用证据，不是硬件耗时或MIC/音频效果。

当前普通池257/257、1440池258/258 ASan+UBSan及工具217项通过。SDK复用74bdd459的
两板阶段候选driver，仅ON追加新开关；OFF须与对应已测签名固件逐字节一致。
最终ELF审计要求冷构造仍调用identity、匹配缓存helper无外部调用，helper分支不能再进入
identity冷分支，并保留live_parent、实时env/类型及任务鉴权/加密命名调用。不是全CFG、
所有ROM路径或未来WCET证明，完整SED语义与字段损坏另由模型及硬件核查。

构建/模型/离线工具不操作设备；serial_flash写授权应用分区并复位，control_campaign
复位/运行/捕获。固件/原始输出/命令留artifacts，源码/工具/说明选择性本地提交。
在新候选两映射硬件完成前，不声称移除迟交付、提高交付率、达成Host预算或启用AUTO。

## 最终软件里程碑（烧录前）

257/258 ASan+UBSan及最终工具218项通过；四个最终SDK通过、267个C/H及host/device CMake
在四SDK/两模型快照一致；六个历史PHY重放完全不变。精确清单为
crypto-identity-cache-software-proof-20261106-r1.json。

ON signed SHA256：

- node1 `c6aceaebc90f90efbdad5fa9b037c4b9a50895bd3a259711450320d662183f52`
- node2 `9f3c91ec2a10a28f855bf24b52a8e77dcd86c0d7cfdad4013074d935ffe02f78`

两OFF签名逐字节等于74bdd459阶段候选：8d7a119d…b996e / 98b922b0…7f9bf。
初始node1-r1构建的ELF审计失败原样保留且从未烧录：环境查询经过SDK跳板，而非直接
命名调用。最终核对readelf的__wrap_evt_task_comm_env_get为0x14cc88、size0 FUNC，
可执行.rom_ram_cb_text内，map的.romcall输入段只占4B，唯一j16确实跳到实际getter FUNC。
按map界定这个特定跳板，不把任意数据标签当函数，也没有跳过环境检查。
工具反例覆盖非执行段、OBJECT符号、错误大小/地址/目标、无map、额外指令及缺调用者。
后续node1-r2/node2-r1才是最终镜像；首轮失败不是硬件故障或cache功能失败。

静态组件SRAM输入152813/RW152785B，较阶段版+60B（private parent owner+40、quiet
observation+20），不含厂商/对齐/栈/堆/EM；code/RO202773/202901B另账。
OPEN所选2736B不变，live入口64B、缓存helper16B、旧identity32B；不同分支/子调用不能
机械相加为全栈上界。新候选实际8KiB/≤7KiB水位和任务/IRQ耗时仍需测量，不能挪用旧水位。

源、原算法调用见证、模型/工具、初始失败、ELF/map/固件和OFF对照冻结于
crypto-identity-cache-evidence-20261106-r1索引，receipt逐文件关联本地提交。
当前仍为74bdd459 G301/T305且正常静止，尚未部署cache。后续两映射独立记录cache与旧
live检查分区、正式PCM、迟交付、source job/消费、TX退休、credit和回收；没有命中率替代
安全或无线成功。硬件负面、完整恢复/SLE/正常更新/AUTO/长测及M0～M5仍未完成。

## 0586faf5 两板硬件结果：机制成立，整体预算仍未通过

随后使用上述最终ON镜像，先G305/T301再G301/T305，四次应用烧录/reset exit0及signed
哈希匹配。源码0586faf5111ce0b4f3d6c653dcc674a22c871e5f。原始目录为
artifacts/ws63-audio/control-crypto-cache-{g305,g301}-20261106-r1及四个
flash-crypto-cache-{g305,g301}-{23121301,23121305}-20261106-r1。
保持原无线/源/r1/2ms、60ms缓存及100ms期限，没有增加队列或改TX结果。

| 接收角色/板号 | 本板源实际跨度us | 正式RX | 数字消费 | 原生错误描述符 | 完整Host late | 补零 | 回调≥目标+2ms | source job>旧3ms / max us | Host peak B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G305 | 59990154 | 5992 | 5987 | 2 | 6 | 8 | 114 | 322 / 3479 | 3416 |
| T301 | 60030304 | 5998 | 5994 | 2 | 0 | 2 | 41 | 0 / 2990 | 3416 |
| G301 | 59990052 | 5942 | 5937 | 58 | 0 | 57 | 20 | 129 / 4003 | 3416 |
| T305 | 60019426 | 5953 | 5949 | 31 | 16 | 47 | 194 | 37 / 5618 | 3780 |

观察窗口100.060582/100.025199s，实际源跨度约60s，不能把观察时间计作连续PCM时间。
正式23885帧（34394400B有效PCM）、数字消费23867帧（34368480B），差18为STOP后
cancel_after（5/4/5/4），公开expire_before/after均0。正式应用内容错误计数、重复/乱序、
原生/公开溢出和ISR应用回调错误0；补零114次不算成功收到。全会话有效RX/对端native
提交分别99.800133%、99.966667%、98.983841%、99.216667%，包括启动/STOP尾部，
不是稳态按期限交付率，不能将其中一项短测>99.9%当M5通过。

每个parent/child生命周期cache installed=clears=1，四组hits分别23245/24043/23263/23402，
合计93953；misses/rejected均0，和原task+ISR检查计数逐组相等。原任务检查45826次、
ISR检查48127次，live_failures/首次错误/饱和0，parent/child保护均0xf00。结合模型及真实
ELF快/冷分支证据，可以确认这些匹配调用使用缓存而没有重新编码；不能把hit解释成安全
认证、成功发包、对端应用交付或测得的时间收益。当前候选尚未重新执行硬件错误密钥、
rekey、MIC/异常恢复完整测试，旧结果与模型不替代它们。

24007次native提交/装载/退休/Host收集全部对账且仍UNCONFIRMED；实际TERM ACK，
所有队列/描述符/缓冲及公开池归零、credit2。所选正常轮无控制FAIL/异常，实际Host水位
max3780/8192、overflow0，满足当前≤7KiB工程余量，不是所有IRQ/ROM/安全异常路径上界。
静态152813B与任务栈/EM另账，OPEN选定2736保持；不能从新水位变化反推某个callee深度。

### 原始失败前缀与正式启动选择

首轮G305完整UART中保留一条service_channel_poll=-3，字节101；它早于本次记录的reset
边界808和唯一正式PCM启动1666，属于复位前前缀。本轮初看完整日志时曾将其误认为新轮
结束错误，随后按既有campaign_boot_epoch/child_epoch规则和哈希更正，没有修改判据或
为通过而删除数据。所选启动中没有该错误，其余三组也无选定启动控制异常。
crypto-cache-reset-prefix-20261106-r1.json及crypto-cache-selected-boots-20261106-r1.json
保留raw/selected哈希、reset/boot边界和所有原始FAIL位置。此前缀是未受控的故障信息，
不能凭随后重启后资源归零宣称它已完成安全异常回收或自动恢复；仍保留调查边界。

原control-result仍为FAIL/analysis_supported=false（旧LE16聚合工具不覆盖LE24），没有
改成通过。旧layered的unfragmented clean及formal_content_clean在G305/G301/T305仍为
false（完整过期或装配器STOP取消），T301为true。独立crypto-cache-accounting验证
accepted=valid+expired+STOP cancelled以及公开交付/消费分区，不将账相符改名为质量通过。

### 对照与尚未解决的时间预算

和74bdd459两组有限观测比较：

| 项目 | 阶段对照 | 加cache候选 |
|---|---:|---:|
| 正式RX / 数字消费 | 23801 / 23783 | 23885 / 23867 |
| 原生错误描述符 | 189 | 93 |
| 完整Host late SDU | 9 | 22 |
| 正式回调超本地目标 | 246 | 369 |
| 补零 | 198 | 114 |
| source job超旧3ms / max us | 561 / 5562 | 488 / 5618 |

两种映射差异不能被合计掩盖：G305/T301原生错误109→4、Host late2→6；G301/T305
原生错误80→89、Host late7→16。没有交替重复A/B及固定空口/时序条件，不能把一轮的
原生错误减少或总有效帧增加直接归因于cache，亦不宣布整体性能改善。删除重复计算的
机制有代码/实际调用证据，Host预算、可靠性及入场等待仍需独立修复。候选继续默认OFF。

原周期判定相对本地执行目标min/max为0/2318、216/1928、17/1890、3/2646us；正式应用
入口分别312/2711、521/2221、435/2346、384/2303us。369次正式回调超目标与22个完整
迟判定SDU分别保留，不把Host问题推为空口丢失；93个描述符错误、114次补零也不可简单
相加为同一个包数。source job最长5618us表明原3ms声明仍无效，不据有限最大值签planner
的Host/WCET上界，也没有为开启AUTO而放宽业务拒绝条件。

首4失败容量保留G305四个before-source、T305两个after-source及两个entry，共8个样本，
其余14个未捕获，不外推分布。before-source边界至失败分别1495/229/1428/1489us，
相对目标开始于598/1976/637/554us；仍有在窗口内开始、随后跨截止期的路径。T305两个
entry分别开始已晚1807/1733us，后续242/285us跨门槛；两个after-source开始已晚1778/
1965us，后续237/227us跨门槛。均包含抢占/IRQ/内部检查，既不能据此说所有检查只需
约230us，也不能把1.49ms完全归因某个函数或TX。下一步在同一守卫路径拆分查询、
控制/安全/radio/周期执行与中断/调度等待，继续业务预算及正常协商/更新，不移动r1救数。

接收软件完整至数字消费判定观测约57.619～62.366ms，仍LOCAL/reference0、
physical_bound_verified0；不是跨端生成至消费。未操作GPIO/分析仪，无校准E2E/100ms或
批准30ms通过，无真实音频HAL验收。正常停止与cache擦除不替代异常回收、1000次启停、
100次故障恢复、完整普通SLE及1h/24h长测，M0～M5保持ACTIVE。

独立结果为crypto-cache-hardware-summary/frontier/accounting/comparison/selected-boots的
20261106-r1.json及每轮phy/business-review/kernel-context/runtime-budget与四种接收时间
分析。原始UART、命令、ELF/固件及哈希冻结在crypto-cache-hardware-evidence-20261106-r1，
receipt关联本地文档提交。当前G301=node1/T305=node2为0586faf5候选，正常静止。

2026-11-18 BODY320 身份缓存接续：813b0fa4后八轮实板暴露Host等待，复用11月6日
既有确定性同步字缓存，不另造算法。BODY构建可显式--pcm-crypto-identity-cache，
默认OFF、要求secure及两端版本1。只缓存逻辑ID编码，父身份/鉴权/epoch/实时SED/
保护及安全退休照常检查；不缓存安全结论。新增实际native构造+实际cache组合模型
覆盖纯发布拒绝未消耗、同claim安全重试、部分安装/退休擦除。生产C/H与813逐字节
一致，仅Host CMake及测试变更；OFF沿用813 A两签名固件，未重复构建。
640/1440池1265/1266 ASan+UBSan、1392工具、两ON SDK/实际ELF cache及安装审计通过。
OPEN选定静态路径2896B、SRAM输入123381B，非完整栈/总RAM/中断峰值。初次fixture
导入错误保留，随后全量通过。证据body-identity-cache-software-20261118-r1/review.json。
接续冻结8轮ACCA/ACCA两角色实板，唯一差异cache0/1；RX入口都0，F=B+4、BODY3+
PCM320/10ms、60ms/r1/2ms/credit2/PHY不变。源1000ms本地STOP触发、对端跟随；30s
仅观察窗口。未执行前不声明硬件改善。命中不是MIC/空口/交付/时延通过，原FAIL、
RF唯一封装、SDK周期restart/恢复限制、高格式低时延/AUTO及M0～M5仍未完成。

### 2026-11-18 f47cc7c0 后真实 BODY320 cache 对照：执行5/8，因新安全故障停止

固定ACCA/ACCA八轮；实际1..5均烧录/复位/采集，两端每轮最终owned字段0、CPU运行、
public/native池0、credit2。第5轮T305新AUDIO_E_SECURITY(-10)触发停止，6..8未执行，
原safe_for_next=false及allowlist不改，不把退休成功改成该故障已修复。当前安装A：
G301=node1/T305=node2（813b0fa4签名），两端已park；没有继续复位/强清。

| 轮 | cache | G/T | G正式=消费 | T正式=消费 | 端点fault G/T |
|---|---|---|---:|---:|---|
|1|OFF|301/305|0|87|-8/-3|
|2|ON|301/305|5|100|0/0|
|3|ON|305/301|2|90|0/0|
|4|OFF|305/301|0|89|-8/-3|
|5|OFF|301/305|0|90|-8/-10|

合计463正式=463有效数字消费，bad/duplicate0。26个有界正式callback CRC独立重算
及10方向首BODY按同OPEN/真实wire counter匹配，业务320B无RX skip2；仅有界样本导出，
不是导出所有帧内容。全部原control-result/periodic_chain_observed保持FAIL/false，
不宣称99.9%或标准互通。两ON轮cache install/clear各1、miss/reject/live failure0，
hits等于task+ISR，机制账闭合不代表安全负面/空口通过。G仍95/97帧Host准入迟拒，
T第二ON轮10帧迟派发；不能把这批明确软件丢弃称无线丢包或靠cache命中宣称修复。

四个正常端source首末跨度989403/1029728/989279/1019349us；其余六个故障端
989675/1279451/989891/1299459/988755/1259245us。1000ms是node1 STOP触发；30s
仅观察窗口。正常STOP已交付尾帧排空9帧，STOP保留关联/最终RELEASE日志独立；
SDK周期再次START/安全恢复依旧guarded，未由opaque/模型替代。正常可见栈水位
max3896/8192、overflow0，故障全阶段栈仍缺；有限样本非WCET。

C/node1 signed SHA256 bfbd3619ab424a85a544912cbbde182bb326be3c048d6cf452b50b66fa44f52e；
C/node2 d9fec6962dd71f72bb844eaee170dc15e7c0a1f7dc7ca798812234f03ddc7c1c。
A签名/813来源沿用上节，ON来源f47cc7c0；全清单readiness-body-cache-ac-20261118-r1/
matrix-plan.json。命令逐轮round-NN.json，10次flash-*、10份UART/snapshot-*原件保留。
独立复现：python3 artifacts/ws63-audio/body-cache-hardware-20261118-r1/review.py；
99输入SHA在input-sha256.json，原错误和round5-triage.json单列。

第5轮不是已证map不一致：stage10为WS63_START_SECURITY，即event-map之前crypto_live
返回-10；首次/当前live map及两端wire仍一致。T先有一次child live failure，随后
本地UART CONNECTION down，原鉴权已确认；G则无正式RX watchdog后关闭父连接。
父关闭引发T安全拒绝是合理假设，但现日志不保留首次失败具体谓词/同钟时刻，不能
断言其原因，更不命名错误密钥/MIC/重放或把-10改取消。下一最小补证应复用现有
crypto observation，首次失败有界保存确切拒绝边界，退休后任务输出；不放宽安全门。

F=B+4、D=F+3、P0=B+2、native323/TXPD327含MIC4均保持，F=B未实验。RF仍309，
唯一线上头生成者/第三方、UNKNOWN/TX UNCONFIRMED、校准E2E、长测、安全恢复/SLE、
高格式低时延/AUTO及M0～M5未完成。软件节点已及时接回真实两板，不以新模型替代。

### 2026-11-18 首次 crypto 拒绝边界（软件冻结，硬件随后）

承接cea21862真实第5轮安全拒绝，扩展原parent_crypto observation的一条首次记录，
不新建队列/发送入口/任务。成功热路径不读新增时钟；第一次live失败在同一IRQ锁内
记录reason、当时的首次invalidation origin、任务/ISR、同板TCXO，后续失败/关闭不覆盖。
时间是拒绝判定后的本地有界采样，不是空口时刻/r1/E2E或精确发生指令。

父边界保留原短路顺序，origin10父generation不存活、11父SED不可用、12父保护位、
13任务鉴权、14任务加密；原其他invalidate记1。first live reason20父入口返回拒绝、
21逻辑ID编码、22缓存元组；30子未active、31handle、32epoch、33claim ID、34SED、
35缺env、36env变更、37SED type、38保护、39同步字。没有读取/输出key/IV/mask/指针。
origin_at_first冻结，final_origin可来自后续关闭，禁止混同；父边界20且origin0仍未知。
所有原返回、擦除、部分安装/ID烧毁、资源退休及credit语义保持；安全失败不改成功/取消。

退休任务CHILD_CRYPTO_FAILURE v1仅单行，child_crypto_failure_version配对类型0/1，
BODY observer按选择要求行、owner/epoch/旧失败计数一致；缺失/重复/错版本/未知reason/
零失败时间或伪造无失败均拒绝观测，不改变原PCM失败门槛。版本0历史原件不倒填。

首次主机运行1259/1265，6项因观测结构超过旧尺寸断言失败，原日志/ELF保留；为明确
这次固定记录更新边界80B（OFF）/104B（ON），不是放宽协议质量门。实际host struct
增24/28B，设备组件SRAM输入相对OFF A增加52B至123373B；冷输出使用已有static co，
没有大局部快照。修正后640/1440池1265/1266 ASan+UBSan及1395工具通过；12组实际
crypto边界验证首次不覆盖、成功无新时钟、task/ISR、先ready失效后live、旧origin保持。
两OFF SDK通过，223生产C/H均与工作树一致；SDK内host测试尺寸断言是修正前副本，
不参与设备编译，最终host-r2保留正确断言。选定OPEN2896B，非栈峰值/总内存。

原始命令/首次失败/最终JUnit/SDK/哈希见crypto-first-failure-software-20261118-r1/review.json。
下一冻结四轮301/305/305/301，均BODY320、cache0、entry0、publication1，仅新增拒绝
记录；所有布局/业务/PHY/60ms/r1/2ms/credit不变。新SECURITY仅在明确父已失效origin10
且完成安全退休时可记录为该本地边界，其他原因停止；不修改原ACCA停止及后三轮未执行。
仍缺独立RF唯一封装、标准第三方、SDK周期restart/恢复、持续PCM/校准时延、安全负面/
SLE/高格式低时延/AUTO/长测，M0～M5 ACTIVE。

2026-11-18 514b627d真实四轮两角色复验完成，G/T正式=消费0/68、0/95、0/97、0/96，
356总、bad/duplicate0；全部原FAIL。16有界CRC/8方向首BODY及TXPD几何独立匹配，
仍不替代G正式交付0。四T first=-10/reason20/origin10，具体来自父身份存活复合谓词
false，未证明物理断链/MIC或倒填旧ACCA第5轮原因。所有8末态池0/credit2/CPU运行，
故障初始占用另留；本轮未测正常STOP/START/自动恢复。源实际G约0.989..0.990s、
T1.259..1.299s，与30s观察/迟到1.425s的关闭标记分开。当前Q G301/T305 parked。
证据crypto-first-failure-hardware-20261118-r1/review.json(76输入SHA/原始FAIL全保留)，
详sync-frame-contract。下一回到Host source/flush/排队的已测窗口，用既有有界
POST_PHASES核查，不变r1/2ms/缓存/credit。RF/F=B/完整互通/SDK重启安全恢复/SLE/
高格式低时延/AUTO/长测/M0～M5仍未完成。

### 2026-11-19 retained BODY 生命周期接入

2026-11-19 保留通道身份计算缓存接入（软件冻结，实板随后），goal ACTIVE
接5049e225真实Host历史：G最后源代1180/1200超声明3ms，不把预算声明当实际保证。
复用已存在的constructor-validated纯同步字身份memo，不缓存权限/密钥/IV；每次仍检查
当前父身份、鉴权/加密、SED/env、child epoch。旧1440B单流证据不冒充本次320B双代。
本次仅解除Python/SDK对该已实现机制与retained BODY组合的旧guard，并加两个STOP后
固定快照；安装身份跨公开START代次保留，实际child退休才清除，不跨父/child owner。
冷getter仅任务上下文、IRQ锁内复制计数/owner，两个TCXO包围；拒绝ISR/陈旧/别名输出，
失败不发布。两份快照在正常STOP静止后、下一START前采，退休后输出CYCLE_IDENTITY1；
不增加媒体池/任务/热路径打印，不把valid/tuple或hits当安全/收包结果。两次源代不同、
child crypto epoch一致、installs1/clears0、计数进展，最终clear1均需真实收据；没有证据
即失败。native epoch与crypto epoch分别核对，不能混用。
24相关实际C模型Clang ASan/UBSan/default LSan、1479工具、两SDK r3通过。新getter实际
FUNC中的两次调用按唯一ROM ABS10d34a审核，其他五条冷入口/锁调用保留；未分析ROM体
或证明执行上界。首轮CMake旧排除、r2错误把ROM ABS当FUNC导致的审核失败全部保留，
未烧录。组件SRAM输入135840B(+200)，OPEN选定路径2912B，非完整RAM/栈峰值。
冻结八轮A301/B301/B305/A305/A305/B305/B301/A301，每端两代名义3s、40s仅观察；A为
5f3b4924原镜像，B为本软件提交、仅开启既有cache及两次冷收据。正常生命周期/quiet后
才换镜像；不正常则停止，不强清理重试。计数包含空ISO间隙，不是逐PCM安全结果。
B signed node1=3aef6334cb95b1982b4340b7de65ff0d7e100fa9af11d338ea2ce9e393293269；
node2=dba44253c5ceb0699762b59c8385803153527748fd4cf9592832e473e615b56d。
证据retained-identity-software-20261119-r1（commands、最初失败、freeze、stack）；固定配置
在tools/ws63_audio/configs/pcm-body-retained-identity.json，实际硬件尚未执行。
PCM320/10ms、BODY323、F=B+4/D=F+3/P0=B+2、MIC/align4/EM/回滚/退休/credit2、60ms、
r1/2ms及无线均不改，不盲写P0-2。F=B已有对照不重复。RF仍309、空口唯一封装/第三方、
完整双代周期join/按时交付/E2E、安全恢复/SLE、高目标/AUTO/长测及M0～M5仍未完成。

### 2026-11-19 `42a410b4`固定八轮实际结果

本次是320B/10ms双向加密、标准周期BODY、同ISO两代START的独立验证，不能由
20261106的1440B单流结果替代。预先冻结八轮未重试：A301/B301/B305/A305/A305/
B305/B301/A301。A是5f3b4924旧镜像；B是42a410b4。本次12次应用分区烧录，
第1轮复用已静止旧A，第5轮复用第4轮同映射旧A。全部控制命令、退出码、flash
metadata和原始UART保留；没有操作309/RF、逻辑分析仪、GPIO或音频外设。

| 轮次 | 组 | G板号 | 正式回调且消费 | 补零 | 原始质量判据 |
|---|---|---|---:|---:|---|
| 1 | A | G301 | 934 | 258 | FAIL |
| 2 | B | G301 | 996 | 196 | FAIL |
| 3 | B | G305 | 1007 | 185 | FAIL |
| 4 | A | G305 | 862 | 327 | FAIL |
| 5 | A | G305 | 1029 | 166 | FAIL |
| 6 | B | G305 | 1031 | 162 | FAIL |
| 7 | B | G301 | 947 | 244 | FAIL |
| 8 | A | G301 | 886 | 305 | FAIL |

A合计4824产生、4815公开接受、3711正式=消费、1056补零；B为4821、4815、3981、
787。总有效PCM2461440B，128条有界正式callback CRC与对端固定模式独立核对，内容/
重复/ISR应用回调错误0。两组产生数量、运行相位和无线错误不同，不能用总数差270
证明因果改善；T角色A2373/B2357，B反而少16。八个原质量及完整周期chain FAIL全保留。
每端每代名义3s，32个实际首末跨度2.989687..3.040144s；40s仅捕获窗口，既不是40s
持续PCM也不是48s连续长流。只测本次完整320B SDU，不声称全部分段/安全负面通过。

**身份生命周期。** B的8端各两次CYCLE_IDENTITY静止收据，公开source generation1→2，
同一child crypto epoch/acb/handle保持；installs1/clears0，task/ISR/hits均增长，
miss/reject/saturation0，最终child退休各clear1且installed=retired1。16次复制的
TCXO钟括4..8us，仅冷拷贝采样区间，不是getter完整执行或中断最大值/WCET。计数含
STOP后的空ISO，不能冒充逐PCM鉴权、对端收包或空口结果。A没有该记录，旧版本仍
按未选择契约核对，没有倒填。两项新声明/真实SDK调用审核没有删实时安全检查。

**生命周期、资源及统计。** 16端正常STOP保留通道、再次START复用，最终RELEASE；
120正式交付尾帧按原绝对时间轴排空，cancel_before/after/expire均0。16份退休快照
与最终2份复核13字段0、CPU已resume；9628native提交=装载=安全退休=Host取完成，
credit2，TX仍UNCONFIRMED。公开9630与native差2仅在B，未逐ticket证明，不虚报已
取消/空口丢失。正常释放不能冒充断链/故障恢复/密钥重建通过。288个栈样本peak4484/
8192、overflow0，是本轮路径样本，非安全/异常所有路径上界；组件静态输入135840B
与OPEN选定2912B另账，非总RAM或实测栈峰值。

**质量失败分账。** A准入迟拒178/派发晚870/native错误24，B133/649/20；共311/1519/
44，1843次补零未逐帧关联，不将计数相加当逐帧原因或统称无线丢包。STOP尾帧均消费
不回写历史取消结果；提交接受/资源退休/空口结果/正式交付仍四分，UNKNOWN保留。
最后源代G A/B均1184/1200 jobs超过声明3000us，max7792/7459us；T为626/1211和
526/1209，max6535/6801us。源due至所归属Host返回墙钟含IRQ、抢占、重复服务及
调用者尾部，不能当纯CPU或归因为某个callee。纯身份memo不会自动闭合Host预算，
当前3ms只是未被执行满足的模型输入，不发布为保证。具体first4失败/同post32点、
callsite区间及accepted首4分项见phase-review.json、identity-review.json；覆盖有界，
不作为全流分布、最大保证或端到端时延。没有因改善局部数字而改r1/2ms/缓存/credit。

**布局复核。** 16端实际首TXPD及首TX/RX BODY匹配：B=29412/0x72e4，P0=29414，
F=29416，D=29419，stride1532/capacity1528；native323、PCM320、MIC4/TXPD327，
F仍四字节对齐，原节点恢复。合法B..F−1仅4B=48000a00，安装前后相同，P0−2为
4800，F−2为0a00；不把它们自动命名为同步头，也不回推旧20261103缺失两字节的来源。
标准3B BODY由当前软件路径解释，链接态/类型索引唯一空口owner仍缺音频板RF。
F=B此前已作单变量对照，本次不重复、不盲写前置区/不做RX skip2。缓存、r1、2ms、
无线、分片/MIC预算、align4/EM重叠保护/原地址恢复/credit均保持原义。

**复现和身份。** B的最终SDK r3在软件提交前构建，manifest记录原base5049e225与
当时工作树；450个冻结C/H/CMake逐个与42a410b4提交核对相同，源码归档见
retained-identity-software-20261119-r1/committed-source.json。两B signed SHA沿用上节，
A分别8a9c2e505958a4e9b515ffa3e4cab066a4ff072c04967f517988954122687171和
682d54354e8e55459fd676aee867c8a7f4b71a6d0d5a91ffb0e2178727730036；各ELF/manifest/
原始SDK失败与最终构建、24模型/1479工具日志均保存。配置/源码已在42a410b4本地提交。

只读独立复现，不操作设备：

```sh
python3 artifacts/ws63-audio/retained-identity-hardware-20261119-r1/seal.py
python3 artifacts/ws63-audio/retained-identity-hardware-20261119-r1/phase_review.py
python3 artifacts/ws63-audio/retained-identity-hardware-20261119-r1/identity_review.py
python3 artifacts/ws63-audio/retained-identity-hardware-20261119-r1/layout_review.py
```

每轮直接从各campaign冻结observer及原始boot选择重放，与原control-result逐字段完全
相同；没有把新验收器结果替换原FAIL。6480文件输入SHA见input-sha256.json，索引SHA：
`f79e2f030e6df98c9567bb506304ae89760d335ec1ce9c56895bae43df794503`。设备重跑不是上面只读命令，须沿用
matrix-plan/round-NN原命令并重新建立退休/静止边界，不能覆盖已有目录。

当前A G301/T305正常RELEASE，最终两次quiet/resume完成；既有cache开关保持默认OFF，
本批结果不改变发布能力。下一回到source/flush和Host分段执行预算与正常协议更新，
不继续叠加已有checkpoint/cache变体，不删实时安全检查。完整双代周期时间join、按时
交付/逐补零归因、校准E2E、RF唯一封装/第三方、安全恢复/普通SLE、高格式低时延/
AUTO/长测及M0～M5均未完成；当前目标持续ACTIVE。


## 2026-11-19：保留完整检查的frame0整数算术优化（不是cache组合）

接ad27dcac。上一goal turn是实际进展：安全事件保护及四轮真实BODY回归已提交，
不是完整目标通过。当前无活动实验，E G301/T305正常RELEASE；原`.gitignore`和
20个iso_probe工具未动。继续G3ms/周期交付主线，不再增加无关诊断前置条件。

实际E ELF中`audio_iob_syncword_encode`的frame0分支为degree5的64位余数循环，
随后每次重新生成同一个width5/tap1的31bit PN序列；每轮序列移位走outlined thunk
到`__wrap___ashldi3`。`ws63_parent_crypto_iob_live → identity → encode_validated`
仍在IRQ排除中调用。第1轮E G301的原task_checks1762/isr_checks1237、live_failures0，
证明有反复调用，不代表测得它占了全部Host/RX延迟。源侧max6548us及post-TX剩余
未归类窗口不能全部归因于此函数。

当前source-handoff刻意排除identity-cache/RX-copy，保留该构建隔离。本次不删除
限制、不缓存鉴权/parent状态，也不将旧cache短测当新基线通过。唯一生产修改为
`core/audio_iob_syncword.c`中的frame0：PID限24bit，输入`1|(pid<<2)`仅26bit，
左移5后的多项式除数输入最多31bit；用uint32执行相同GF(2)余数，固定PN为
0x0dd4259f。该常量由独立bit-list reference导出，不是无线/时延新常数。
新leaf `encode_frame0`没有状态、指针缓存、key、堆、task或日志。保留所有
live_parent、实际鉴权/加密查询、child/env/epoch/id、SED保护及同步字比较。
`validate_words`、错误优先级及原事务输出语义不变。frame1保留原64bit实现。

此处frame0/1是同步字API的GFSK/PSK编码选择，不是同步BODY B0.bit0的周期/非周期
适配位，不更改PCM/BODY封装、长度、F/D、MIC、参数协商或无线时隙。

软件证据：`syncword32-equivalence-20261119-r1/`保存实际旧E源码和新C、相同ABI
头、编译argv及ASan/UBSan/default LSan执行。全部16,777,216个frame0 PID逐项
比较原始两word、约束结果和失败不写输出；3,221,736个约束拒绝完全相同，
raw digest711c9dc5。另有512 frame1差分/非法ABI边界，以及既有512独立派生
BCH/LFSR向量通过。不是RV32实际执行、标准认证或硬件性能结论。r1冻结driver
当时result字段为pass_，后续CLI规范化为pass并加linked审计；原driver/result保留，
实际C/头hash与最终相同，没有重写结果或无意义重跑整次全域检查。

1497工具测试及随后2个定向link反例测试通过（外部tail jump必须拒绝）。两BODY
SDK及普通SLE SDK构建通过；两个454组件文件逐hash匹配最终源，旧E与新B的生产
C/H差异严格只有上述一个文件。两BODY实际helper20条静态指令、无外部调用/
非栈数据访存，PN立即数正确；caller仍从原入口调用。最终更严格jump范围审计
另存node*-linked-reviewed.json，和构建时冻结工具分账，不冒充完整CFG/WCET。

BODY node1 signed SHA256 8eec06f9b336f1b739424136eb2aa0db146700687dc932a49312368e0c96dafb，
node2 81d9e125c26d073e9a59e2914fdc038afdb86132c7454f1b72d6665ad7da7f17。
普通SLE也正常构建，新镜像255c42bac3f7537a73ef18cbff116f945b169ddbc6691eea9e8945a1f48e64d1，
不声称与旧SLE镜像相同，也不是本轮普通SLE实板验收。静态预算见host-stack-budget。

只读软件复现（NAME用新目录）：
```sh
python3 tools/ws63_audio/audit_syncword_math.py artifacts/ws63-audio/build-security-event-node1-20261119-r1/source/core/audio_iob_syncword.c NAME
python3 -m unittest discover -s tools/ws63_audio
```
两SDK采用configs/pcm-body-syncword32-abba.json的arguments加--control-node 1/2；
仅构建，不操作设备。固定后续8轮A301/B301/B305/A305/A305/B305/B301/A301，
A为原E、B仅新算术；各端两代3s源/40s仅观察，旧FAIL不变。保留缓存/r1/2ms/
credit2/无线及所有生命周期守卫，未静止或必要证据缺失即停，不补跑成成功。
goal ACTIVE；软件等价不证明时间预算修复，必须接续这次真实单变量对照。


## 2026-11-19：3660597a 同参数八轮真实A/B回归

固定A301/B301/B305/A305/A305/B305/B301/A301全部完成，A为原E/e341f99c，B为
3660597a的frame0纯32位算术。12次应用烧录成功，两个同角色连续点复用正确镜像
后由既有capture做新boot；无补跑、无新增测试设备、无改线。各板两代名义3s源，
32段源首末实际2.989412..3.030352s；40s只是每轮观察窗口。

| 观测项 | A：旧frame0算术 | B：32位等价算术 |
|---|---:|---:|
| 生成／公开接受 | 4824／4823 | 4824／4821 |
| 正式回调＝数字消费 | 3943 | 4157 |
| G侧正式回调＝消费 | 1606 | 1783 |
| T侧正式回调＝消费 | 2337 | 2374 |
| 补零 | 826 | 619 |
| Host准入迟拒／派发晚 | 264／571 | 245／372 |
| 原生RX错误（未解释为CRC/MIC） | 11 | 10 |
| G末源代次超3ms／全部作业 | 1190／1200 | 1190／1200 |
| G末源代次最大job墙钟 | 6506μs | 6567μs |
| G选定native guard墙钟min/median/max | 116/131/148μs | 85/103/126μs |
| T选定native guard墙钟min/median/max | 108/137.5/154μs | 90/114/132μs |

每个guard分组仅16个样本（4端各最后source2的first4），不是完整延迟分布或WCET。
是同板局部时间差，未直接相减两板时钟。字节全域等价、实际SDK的无调用32位leaf及
局部墙钟缩短分别是不同证据；交付增加214/补零减少207为本次有限交替观察，不宣称
全部差额由该算法引起、稳定交付率已达标或已找全Host阻塞原因。

合计8100正式＝消费（2,592,000B），bad/duplicate/ISR应用回调0，128独立有界
callback CRC样本及16端首native TX/RX BODY匹配。所有正常STOP保留通道、再次
START复用、最终RELEASE及live-map轨迹检查通过；127已交付尾帧按原时间轴DRAIN，
无取消/过期。16终态及2预检13资源全0、CPU已恢复，credit2。288个栈阶段样本
max4228/8192B、overflow0，只覆盖本轮路径，不是所有安全/异常路径上界。

9644公开接受→9643原生接受/装载/退休/取回；public TX_OUTCOME为9643 UNCONFIRMED
和1 expired，原生expired/cancelled0，另4公开提交拒绝。不能把本地expired当硬件
flush、空口超时，不能把安全退休当对端收到。509准入迟拒、943派发晚、21native错
和1445补零独立报告，尚无逐次对应；更不能把生成减消费直接叫无线丢包。
八个原质量结果和完整周期chain均FAIL，保存原control-result.json，不放宽门槛。

本轮与旧E相同：PCM320B/10ms，标准周期BODY323B、MIC4、TXPD327，P0=B+2，
F=B+4，D=F+3；实际B/P0/F/D=29412/29414/29416/29419，stride1532/capacity1528。
16份合法prefix48000a00 before/after及原地址恢复检查通过，不命名为已证空口头。
未改PCM、协商、SDU身份、封装责任、缓存60ms、r1、2ms、credit、无线或原live
安全检查，不开启cache/handoff组合。原2字节错位与EM重叠仍是独立已记录问题。

证据与复现：
- `syncword32-software-20261119-r1`：原源、全域差分、1497工具测试、三个SDK、
  静态内存/调用/帧、冻结配置及源码blob回执。2798输入索引SHA256：
  bfd864d21ac4476e7e9332fed2f5ccddb2f81c83d06be21d5dcea196ef13a436。
- `readiness-syncword32-20261119-r1`：原preflight、matrix-plan、round-driver及每轮
  真实argv/flash metadata/快照/terminal-state。重烧需新目录和同等资源安全守卫，
  不能在活动设备上盲重跑。
- `control-syncword32-*20261119-r1`：八轮原始UART及原FAIL；固件身份按manifest、
  successful flash记录和匹配ELF绑定，不伪称本轮独立读回整幅Flash/逐指令trace；
  原报告installed_image_proven=false保持。
- `syncword32-hardware-20261119-r1`：review/summary/comparison/phase/cost/transport/
  context/layout独立结果。5696输入SHA复核，最终索引SHA256：
  3f761b0209f8c53caf80fd6fcb506fcc9a0b36b8f60e2e2a76c249033d3e1552。

实板后只读leaf审计额外拒绝函数范围外条件跳转和间接`jr a5`；2项工具测试通过，
两份冻结B ELF仍为同一20静态指令leaf。`math-link-postreview.json`和审计器副本
随5696输入封存；未改变生产C、固件或追加硬件轮次。

只读重现：
```sh
python3 artifacts/ws63-audio/syncword32-hardware-20261119-r1/seal.py
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/syncword32-hardware-20261119-r1/input-sha256.json
```

结束状态是A旧E G301/T305（不是B），正常RELEASE/CPU运行，无活动实验；后续读取
须匹配最后A的旧E ELF与round08 flash回执。工作树生产实现保留新32位算术，
物理安装与工作树版本分开记录。源码/固件B与原A身份见上一节，不覆盖原始失败。

goal ACTIVE。优化可保留，但3ms/周期交付主线尚未解决。现source job覆盖同一个
Host回调的前置RX、产生/提交、flush、重查/交接，不是PCM生成的纯CPU耗时；
不能截短其打点范围就称3ms通过。下一回到source/Host职责和预算闭环，优先核对
可否复用现有audio_entry relay任务承载应用产生，原Host保留原生工作；实施前须
证明STOP/代次/完整SDU接收边界、credit与定时器所有权，保留旧指标。不是以该
方向假设已经修复。原高格式低时延/AUTO、逐补零/校准E2E、RF唯一封装/第三方、
安全恢复、普通SLE实板、启停循环和长测/M0～M5仍未完成。E310 RX2仍接309，
未改接、未进行该板之外的RF取证，也没有把两板正确数据当跨芯片标准互通。

## 2026-11-23：保留实时安全复核，替换逐位约束计算

接续fd43815e同票据复核。原五条T端选择阶段与IRQ47最大驻留重叠511～560us，
另外两条在完整SDU收件前已跨cutoff；不能把这些区间全部算给同步字函数。实际
`ws63_parent_crypto_iob_live -> identity -> encode_validated -> validate_words`
仍反复执行frame0的31次邻位检查，包括IRQ排除内的native guard。此前3660597a只
优化了编码余数和固定PN；本次针对尚未处理的游程/跳变循环，不重复旧identity缓存、
projection、编译O2/O3、优先级、copy-first或窗口调整实验。

唯一生产C/H变更为core/audio_iob_syncword.c。新纯helper
`validate_frame0_word(word)`每次重新检查：

- 广播别名字0x5a2bda62仍拒绝；
- `equal=~(word^(word>>1))&0x7fffffff`恰好对应31个邻位相等标志；
- 两/四/六个连续相等对检测原先的七个相同位，含两端边界；
- uint32分组加法统计相等对；相等对<=5等价于跳变>=26，仍拒绝。

没有鉴权/身份/同步字结果缓存，没有删除parent/security/epoch/id/SED实时检查，
不触碰密钥、IV、MIC、PCM/BODY字节、F/D、截止/重试/credit或资源生命周期。
frame1逻辑、错误优先级、失败不写输出保持。这里frame0/1是同步字API的编码选择，
不是周期BODY B0.bit0、业务SDU格式或实际逐PDU MCS。

软件验证（不是实板/性能结论）：

- 实际新旧C的全部16,777,216个frame0 PID比较原始words、约束结果及事务输出，
  3,221,736个拒绝相同、digest711c9dc5；另512个frame1和非法ABI边界一致。
  before.c冻结自fd43815e，不拿旧缓存版本或只换期望值作参考。
- 新直接包含生产C的word测试用串行bit-list oracle核对边界/6与7位游程、25与26次
  跳变、200000固定seed任意word及单bit扰动。未把测试专用入口编进固件。
- 1634/1634 Clang ASan/UBSan/default LSan主机测试；150项相关Python工具测试通过。
- 两SDK串行构建exit0，完整argv与各自source-distribution对照版一致；所有pcm_/native_
  配置无差异。各自生产C/H相对A只有上述一个文件不同，新增测试/CMake不属固件数据面。
- 两个实际ELF的pure helper均108B/31条指令，无外部调用、环或非栈状态访问；入口栈0。
  validate_words仍实际跳转此helper，原encode_frame0审计继续通过。这仅是选定函数的
  指令图和C语义证据，不是全ISR/ROM/caller CFG、WCET或已经测得CPU/交付收益。
- 两节点静态组件SRAM170178/RW163608B、选定OPEN入口2912B保持；heap188688B，
  prepare SRAM6542B保持。这些不是整机内存或所有上下文/异常路径峰值。

B构建build-syncword-validation-node1/2-20261123-r1签名SHA-256：
node1 a3a9fd21a4dd8a6068b5caba187e4bcf5956e09fb9bd82c71bb79a5d18ece904
node2 933dc1ee37193d68d74bd70ec4ce967340054553695fba5c22c869dad013cfa8
构建时base为fd43815e+本次已记录改动；提交后以源快照逐字节绑定软件提交，不冒充
此前已存在的clean-HEAD构建。A复用source-distribution两镜像，不重复构建对照。

可复现的软件命令（均不操作设备，输出NAME须新建）：
```sh
python3 tools/ws63_audio/audit_syncword_math.py artifacts/ws63-audio/syncword-validation-20261123-r1/before.c NEW_EQ
ctest --test-dir BUILD --output-on-failure -R 'iob_standard_syncword|iob_syncword_parallel_word_constraints'
PYTHONPATH=tools/ws63_audio python3 -m unittest test_syncword_math test_pcm_profile test_radio_math_audit test_service_timing_evidence test_tx_accept_prefix test_source_distribution_evidence
```

封装/参数/生命周期仍沿用当前正式BODY路径。此软件里程碑尚无新实板收益；下一固定
八轮A301/B301/B305/A305/A305/B305/B301/A301，A/B表示纯校验算法，301/305为G板。
每轮两段名义3s源、40s仅观察，原安全门禁/首异常停止/零自动补跑。保留全部原质量
FAIL，分别报告正式交付/消费/补零/STOP取消/收集拒绝/UNCONFIRMED/资源及实际源时长。
不改60ms/r1/本地2ms、credit2、320B/10ms、BODY323B、MCS或无线时隙。只有301/305
应用分区/nRESET；309/E310/LA/音频外设不动。当前两板预检资源静止/CPU恢复。

原始源码/差分命令日志：syncword-validation-equivalence-20261123-r1；主机/工具/SDK/
栈及预检：syncword-validation-20261123-r1（均在artifacts/ws63-audio）。两板实验
随后另记，不以本节软件/静态结果称硬件完成。整体M0～M5、高格式低时延/AUTO、
标准RF身份、逐补零、安全恢复/SLE/STOP/第三方/长测持续ACTIVE，未降低原要求。

软件提交27209004；后续实板计划已冻结在configs/pcm-syncword-validation.json。
固定顺序A301/B301/B305/A305/A305/B305/B301/A301，8轮、0补跑；每轮2段名义3s源，
40s为UART观察窗。A为source-distribution的原镜像，B为上述两新镜像。各角色的A/B
configuration和Controller/Host archive成员payload相同，B的475份C/H与软件提交逐字节
绑定，生产差异仅约束函数所在文件。新B应用长度1742912/1743040B；A/B最大擦除/
回读结束0x3da000，起点0x230000；已有双读备份重新核验。包中的loader条目仅核对
包结构，不作为启动器写入授权；现有serial_flash仅写选定应用。301/305真实资源
预检静止/CPU恢复后才执行，不触及309/E310/LA/外设。未完成轮次原样保留，不补成通过。
每轮既有资源静止、SRAM原生函数/策略及整应用回读和原安全门禁继续执行；一旦新
异常即停止后续。完整质量FAIL不作为算法对照的资源安全错误，但仍是正式验收失败，
不能修改原观察器或将本批诊断继续资格称为PCM通过。冻结原始证据在
syncword-validation-20261123-r1/{matrix-plan,SDK-final-ELF,backup-identity}.json。

## 2026-11-23：27209004 固定八轮实板完成，局部成本下降但质量未改善

冻结5c513cb4的8/8轮按A301/B301/B305/A305/A305/B305/B301/A301完成，0补跑。
16次应用烧录/nRESET成功；16个板端终态资源静止、credit2、CPU恢复，SRAM原生代码/
策略/整应用实际读回均匹配。32段源首末实际跨度2.986106～3.070743s；每轮40s只是
UART观察窗，不是连续40s音源。未操作309/E310/LA/ES8311。八份原control-result.json
均FAIL，每轮124份冻结工具哈希匹配、独立JSON重放相同；128个正式回调CRC独立匹配。

| 有限整段计数（含启停边界） | A串行约束 | B并行位运算 |
|---|---:|---:|
| 源生成/公开接受 |4829|4841|
| 底层接受/安全退休UNCONFIRMED |2780|2866|
| 正式有效PCM回调 |2643|2649|
| G角色收到的正式帧 |1346|1111|
| T角色收到的正式帧 |1297|1538|
| 实际数字消费 |2613|2623|
| 正式交付后本地STOP取消 |30|26|
| 补零（不计成功接收） |2033|2092|
| 本地软件EXPIRED |2004|1941|
| 本地CLOCK_SAMPLE / BUSY |45 /0|33 /1|
| Host准入迟到 /派发迟到 |61 /20|104 /59|
| 原生RX错误描述符（未命名CRC/MIC） |24|23|
| TX→RX入队UNKNOWN |17|19|

正式业务字节A845760/B847680，实际消费A836160/B839360B。business-counts.json用
本板STREAMING开始→完成STOP的窗口（含对齐/排空），各arm16窗口的加权端点应用
goodput为17285.92/17274.25B/s。它不是双向链路总速率、纯音源稳态速率或空口吞吐；
按名义TCXO计算，未相减两板时钟，E2E latency/jitter仍为null/未验证。

原生guard仅每端最后一段的first4已接受前缀，各arm/role16个样本，不是全量分布。
G min/median/max：A116/138/150us，B102/123/129us；T：A90/129.5/140us，
B87/103.5/124us。是本板任务钟夹测，含原有采样/guard开销，不是纯CPU或全IRQ界。
全源作业9670/9670完整、部分/无效/饱和0；32归档的192个阶段直方图闭合。
A/B flush均值2221.06/2185.31us，而due→Host返回六段均值之和约4349.27/4419.53us。
这些是边际本地墙钟（含IRQ/抢占），不能恢复联合percentile、逐拒绝原因或WCET。
64个末源first4作业能与原独立TX前缀严格关联；其余作业仍不具备逐帧联合时序。

结论：保留经过全域语义核对的纯计算实现作为后续源码，不引入缓存/第二入口或故意
延时。它在新源码中直接使用，并非默认OFF的隐藏开关；**不把B固件称为质量通过版**。
只有局部guard样本降低，正式总数仅+6且G/T方向相反，补零+59；没有足够证据声称
整体交付、最坏响应或低时延目标改善。不能因保留算术改动而关闭Host/源时序排障。
按固定计划最后保留的是A：G301/node2、T305/node1，使用build-source-distribution-
node2/1-20261123-r1及flash-syncword-validation-08各板metadata。没有追加第9轮或
另烧B；下一次读目标布局须用该实际A ELF，不能误用B地址。

合计9670公开接受=5646安全退休UNCONFIRMED+3945软件EXPIRED+79 FAILED；后者由
完整两代归档确认是78 CLOCK_SAMPLE+1 BUSY，不笼统叫时钟失败或空口失败。
stage/code分别记账：CLOCK78、SELECT2185、PUBLISH1761（GROUP0），不是逐SDU
stage/result交叉表。5292正式=5236消费+56本地STOP尾取消，内容/重复/ISR应用错误0。
10222原生事件NORMAL，LATE/SKIP/CANCEL/fault0只是本批结果，不删除历史异常。
有限Host峰4116/8192B，低于工程门槛7168；不涵盖所有安全/异常/ROM上下文峰值。

RX维度闭合：5646 peer-programmed→5610 offered(UNKNOWN36)→5577 copied(blocked33)
→5576 service seen(native-copy-cancel1)→5553 active push(STOP23)
→5371 pushed(准入迟到165+OTHER/UNKNOWN17)→5292 formal(派发迟到79)。
原生错误47不与UNKNOWN36或补零4125逐帧匹配，未做RF/CRC/MIC归因。正式交付后56帧
STOP取消、service前1副本取消、service STOP23各自保留，不混成空口丢帧。

派生汇总首次失败保留stage-ledger-analysis.log和failure-inputs中的原脚本。该旧recipe
误用copied=retired+cancelled；第4轮T301实际copied229/retired229/delivered228/
cancelled1。生产poll_budget对两类均增retired，cancelled是其子集。未改固件、原统计
或正式验收器；复用既有rx_custody_evidence.observe后16份均通过正式分账，另13项
已有工具测试通过。正确关系是retired=delivered+cancelled，service seen=delivered。
随后compare首次缺少stage-ledger输入的失败日志亦保留，无硬件重试或质量豁免。

后续仍是源生成前等待和pre-TX ingress→core TX的实际预算。源码只读复核确认：
session observation无PCM大数组；retired查询只是状态谓词，不是资源清理；
next_receive只看周期assembler，BUSY不表示native RX FIFO空。不能据此跳过ingress、
删实时复核或靠移动cutoff/r1解决。需定位同源post/ticket的ingress返回与core TX
入口/派发边界，而不是重复编译/缓存/优先级微调；不把这个具体观测缺口变成其他
协议/恢复/RF工作的长期前置条件。

证据在syncword-validation-20261123-r1：hardware-summary/comparison/stage-ledger/
TX-archive-ledger/analysis-failure-review/preclaim-source-review.json及全部原始UART/
烧录/读回/SDK/测试；hardware-review-driver、stage-ledger-analysis、compare-driver
是只读复现，输出须新路径或隔离副本，不能覆盖旧结果。round/hardware-driver会烧录/
复位，不可当只读分析入口。软件仍为1634消毒器、150工具、全PID差分、双SDK，
与8轮真实硬件/13项复核工具分开报告。RF/解码CRC/唯一TX-RF-RX关联0，无校准E2E、
第三方或长测。高格式低时延/AUTO、安全恢复/普通SLE、完整STOP/逐补零和M0～M5
继续ACTIVE/incomplete，不能以本批normal/CRC/资源通过替代整体交付验收。
