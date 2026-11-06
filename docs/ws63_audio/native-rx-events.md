# 1440B原生RX回调与环游标观测

2026-11-04，前序36f65a09。目标仍是正式48k24双声道5ms、4MHz双向加密、30ms及业务AUTO；
本工作只定位1440B mono10ms中间候选的G持续RX故障，不修改无线参数/缓存/credit/保护。
上一轮G两条队列记录均955/1682us内Host准入，正式只1帧；详见pcm1440-single-sdu.md D真机。

## 当前固定库证据

本机libbgtp SHA256仍为
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
重新将既有提取对象与原库对象逐字节哈希比对后，仅提取三个回调段和分派表，未重复拆库：
artifacts/ws63-audio/abi-pcm1440-rx-events-20261104-r1/manifest.json记录命令、SHA和输出。

- evt_cbk +0x40读主SED+85原始字节，+0x56读env+46，差分截为u8后在+0x64调用
  recv_data_isr；+0x6e清env+46。字段含义以本版本读写链为限。
- rx_cbk +0x16读env+56的SED索引；+0x24读其SED+4高4bit，+0x34调用recv_data_isr，
  +0x3c～0x44累计env+46。不能把两条路径都命名为相同硬件计数。
- isr_cbk对5～10分派；对象重定位表直接映射5=start、6=sket、7=late、8/9=evt、10=rx。
  其余值保留原生fallback，不额外解引用task/info。

这是直接指令/重定位证据，不证明硬件计数单位、IRQ实际频率或原始故障原因。

## 实现与所有权

只在显式--pcm-1440-session启用三个强回调观察器和对应native别名。prepare_overlay仅在
standard_llcp/native_config的受控入口添加别名，原库不改；普通构建不添加这些别名。
全部原参数、原返回值和原函数体保留，原生解析/释放负责真实状态。ISR不打印、不分配、
不执行应用逻辑，不试写任何新寄存器，不接管或额外释放RX描述符。

每类回调记录前20次、之后每32次，合计最多48条。序号ordinal是**本机回调次数**，不是
SDU序号。固定64B记录包含本机进入/退出TCXO、代次/handle/role/event/原上下文IRQ标志，
以及回调前后原始SED/env字节、软件RX环游标、索引有界的RXPD状态/长度/缓冲索引。
环游标指向的前/后描述符可能不同，不能按同一个包比较；只读header，不读PCM载荷。

行的valid位：1环境、2主SED、4次SED、8环描述符读取有界、16两次PD状态读数相同；
32原有fault、64原有stop、128父连接live。位16不保证整个硬件快照原子一致。
SED索引/EM范围不通过则留下缺字段标记，不越界读，也不为采样放宽原生准入。
post_owner以binding cookie+generation+handle及live环境复核；退休或同地址复用则不再
读旧环境。记录空间只由IRQ锁保护，回调可嵌套，各自持有局部token；没有无保护的共享
临时plan或借用指针。固定数组跨绑定按组件寿命汇总，不能冒充逐连接全量记录。

任务getter拒绝IRQ、越界和未完成行。重日志最多48条，仅在实际媒体/控制静止及
parent_auth_retired成功、SM队列/定时器退休后输出；不以诊断成功作为协议退休条件，
不清原fault。本候选禁止recovery/reuse，不把这条重报告路径直接带入未来AUTO重试。
普通构建getter返回UNSUPPORTED、不写输出，字符串/别名不应进入镜像。

## 工具与验证

rx_event_evidence.py供现有build_audio.py/phy_evidence.py复用，不新增烧录入口。
链接审计按nm/map精确text边界复用指令解析，检查真实ISR注册字段、三个观察器向原函数
委托、原分派到原START及新EVT/RX观察器、退休后报告与媒体fence，共8条指定边；
保留未知间接跳转，不把数据区/下一标签当函数边界，不宣称全调用图或运行期证明。

独立UART观察检查明确manifest flag、唯一退休报告、完整行/点顺序、角色代次、计数宽度、
first20/every32与有界overflow对账、同板时间和原始字段范围。observation_consistent仅为
观测自洽；sample_policy_complete/字段完整性另列，full_acceptance恒false。
回调跨度包含观测开销及嵌套中断；snapshot_difference_mod256只是快照差，**不是**原函数
实际传入的接收数量，不作空口/正式应用/端到端时延或根因判据。

- 主机默认144/144、大池145/145 ASan+UBSan通过；模型包括完整1440B复制/覆写保留、
  原返回值/参数委托、IRQ getter拒绝、边界读、cookie防同地址复用、回调重入、未完成行
  BUSY和48条上限。原生回调体在模型中为stub，不是RF验证。
- 工具88项通过：新模块7，profile28、observation38、PHY7、campaign8。覆盖错路由/
  错注册、text外伪调用、缺/重复/重排/坏行、计数/时钟/代次、原主线失败报告不变。
- 第一次工具fixture漏原native函数的空操作正文而失败，修正fixture，未放宽审计。
- 首个node1 SDK已链接，但旧配置审计还按单级ISR→START而拒绝。原失败ELF/map/bin/sign
  及日志保留；显式新路由同时检查观察器→nativeISR→START，原其他配置检查全保留。
  read-only-reanalysis.json保存旧拒绝、新路径及8条有界边。修正审计前后signed完全同哈希。

| 构建，目录均在artifacts/ws63-audio | signed SHA256 | 清单哈希 |
|---|---|---|
| build-pcm1440-rx-events-node1-20261104-r2 | c8c83efcfe5469268de5938883182fef36ec808c296fd6b829452b8eb82e3324 | 376/376 |
| build-pcm1440-rx-events-node2-20261104-r1 | 9a3f570b96131b00930c211646bcc52c385074e5fcbae37761eb199d506aa9eb | 378/378 |
| build-pcm1440-rx-events-default-node1-20261104-r1，关闭session | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a | 430/430 |

默认signed与原320B基线同哈希。所选静态OPEN2608B/构造2768B；新SRAM输入122988B，
其中可写122974B，代码/只读142130B。较0cc11f4f增3296B：trace3176B及任务报告52+64+4B。
无新堆/任务/PCM池。wrapper32B，event_begin64B，event_point16B，event_end48B入口；
begin与原函数体/after顺序执行，不能把全部帧机械相加。未含完整ISR/ROM/上下文上界，
不能复用前镜像硬件水位。

复现使用pcm1440-single-sdu.md B节原完整高格式构建命令，串行构建；不访问设备。
```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_rx_event_evidence.py
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > NEW.json
```
工具只读录制，输出native_rx_events；缺flag不从UART猜测。既有serial_flash会烧录复位，
control_campaign会复位采集，沿用授权；硬件前先本地提交。
证据索引：artifacts/ws63-audio/pcm1440-rx-events-evidence-20261104-r1，commit.txt定位提交。
此阶段尚未烧录新候选，硬件故障未修复；原C/D失败与所有M0～M5/最终AUTO要求仍保留。

## bbd250d3真机结果：持续双向仍失败

随后烧录上述两端候选，G=23121305、T=23121301；没有并行实验或外设操作。
`artifacts/ws63-audio/control-pcm1440-rx-events-20261104-r1/`保存campaign、两端原始UART、
原control结果及只读`rx-events-result.json`。45.181091669s观察包含请求3s源，但约1s即故障；
不能记为3s或45s持续业务。固件哈希仍为上表c8c83e/9a3f57，实际源码提交bbd250d3。

| 真实观测 | G305 | T301 |
|---|---:|---:|
| 正式应用接收 / 数字有效消费 | 1 / 1 | 97 / 97 |
| 内容错误 / 重复交付 / 补零 | 0 / 0 / 93 | 0 / 0 / 3 |
| END回调 / RX回调 | 116 / 16 | 121 / 121 |
| 采样 / 未采样 / 溢出 / post失主 | 39 / 93 / 0 / 0 | 46 / 196 / 0 / 0 |
| 已采样回调最大跨度，本机us | 522 | 517 |
| Host栈实测峰 / 容量，B | 3080 / 8192 | 3080 / 8192 |

两端overflow=0。最终所列TX/RX池、native队列/在途/DONE为0，credit=2；G原生提交100、
装载/退休/Host取出100；T提交108、装载/退休107、取消1、取出108。资源退休仍不等于
空口成功；TX结果继续UNCONFIRMED。这里是故障后的可观测回收，不是正常TERM或恢复验收。

G事件0～13主要是空RX；事件14出现raw_length=1444、status=0x8080，解析一条长帧。
此后直到事件115才再次进入RX回调。中间所采END事件15～19/31/63/95仍持续执行，
软件processed与主SED原始累计均0，当前游标没有DONE。共享RX环还服务父ACB，游标在
回调之间变化不能证明ACB误取IOB；DONE清除后的旧1444长度也不能计作新收到长帧。
T从事件15开始处理G长帧，所采RX跨度约498～517us；前序空RX约100～154us。
T时钟跟踪已应用3次、最大4us，未见能解释故障的大相位跃迁。

G在自身长TX开始前收到事件14长响应，在自身长TX结束附近事件115再次看到长响应，
与连续长TX期间缺RX相关。这是待验证的收发处理/调度假设，不是原始故障指令证明。
回调跨度含观测、原生处理及可能嵌套IRQ，不能直接称为纯复制耗时。
下一步先核查本机ROM em_rd/memcpy_s及EM边界，在保持wire/槽/缓存/credit/超时不变时
做有界复制优化对照；不能仅凭相关性扩大无线槽或删除同步门控。

离线观察两端结构自洽、无采样溢出，仅证明采集格式/计数一致。原control与正常child仍FAIL；
缺正式逐帧独立CRC捕获及跨端校准，不报告吞吐、交付率或端到端时延通过。
本轮证据索引`artifacts/ws63-audio/pcm1440-rx-events-hardware-evidence-20261104-r1/`；
commit.txt定位本次文档提交。最终stereo5ms/30ms、业务AUTO及M0～M5继续未完成。

## 接收复制候选：先验证原厂边界，不提前定因

基于6eecf95e做单一数据路径对照：显式1440B session将私有ws63_native_rx.payload从
偏移35对齐到36，结构总大小仍1480B、12槽仍17760B；不增加池、credit、任务或堆。
所有组件源码统一session宏，普通构建保持原字段布局和volatile字节循环。
高候选改调本机memcpy_s，检查返回值，失败释放已验证的PD并记invalid，但不推进head、
不发布半成品。原有owner/索引/长度/EM块与EM总边界复核全保留，复制先于release，
应用仍只借用任务回调期间的组件缓冲。没有新增应用ISR逻辑或直接自制EM宽读。

固定证据位于`artifacts/ws63-audio/abi-pcm1440-rx-copy-20261104-r1/manifest.json`：
ROM仍22d92f...39db。em_rd@0x137c5e把a2偏移加0x49010000后调用memcpy_s@0x10aeb4；
本机adv_parse_con_ind调用者设置a0目的、a1容量、a2 EM偏移、a3长度（尾调用前a1=a3）。
memcpy_s检查容量、指针/非零、非重叠，成功调用0x14ce68并返回0。
**0x14ce68在已留ROM dump之外**；当前ELF的该位置__wrap_memcpy明确跳转到flash memcpy，
后者有4字节对齐的lw/sw批量路径及不对齐fallback。保留其精确段、命令与ELF哈希；
这不是运行时patch读回，也不预先证明速度。此前空闲两板实测共享RX块起点12532、
stride1532均4对齐，只是历史实际配置佐证，不替代逐PD容量检查。

新rx-copy-link-audit按nm text范围检查receive_descriptor→memcpy_s，仅检查指定边，
不宣称完整CFG、原生执行或复制正确性。manifest/campaign明确标记checked_copy；
工具拒绝混用、非bool及缺少前序trace依赖，旧缺字段候选仍按false读取。
旧bbd硬件记录用新工具复放与原JSON完全相同，没有追认新实现或改变FAIL。

- 主机默认144/144、大池145/145 ASan+UBSan通过。原生模型验证1/3/4/1439/1440B、
  源地址模4为0/2、EM尾边界、块不足/零长/超长拒绝；释放即覆写源后逐字节核对全部载荷。
  注入复制一半后报错，确认无队列发布/无任务回调、有效资源释放，后续提交能复用该槽。
  模型memcpy_s为stub，不是ROM或RF执行。首轮stub错误要求所有复制in_irq，原FSM任务
  入口亦允许同步复制；修正仅移除该错误上下文假设，IRQ锁/范围/容量/对齐断言全保留，
  原143/144失败日志与来源保留，不以此归因硬件。
- 91工具测试通过（RX模块10、profile28、campaign8、PHY7、observation38）；
  新链接测试拒绝text外伪调用、数据符号、重复/零长边界、错误模式，原观察判据不放宽。
- 两端SDK链接确认checked-copy边和原8条回调边。SRAM输入122988B、可写122974B不变，
  代码/只读142120B；所选OPEN2608B/构造2768B不变，receive_descriptor入口128B。
  ROM memcpy_s入口16B及未知异常/IRQ/上下文需另计，不能当作完整峰值证明或借用旧硬件水位。

| 受控构建目录 | signed SHA256 |
|---|---|
| build-pcm1440-rx-copy-node1-20261104-r1 | 9fc865c99e5390fd9786dba96f80ba2f4a25793ef3c7c9e3139ac4d7bfcb2f32 |
| build-pcm1440-rx-copy-node2-20261104-r1 | b49abb910b5cfc16f7e4f1e8d950dbeb444856494c0f5294622d4c8d8be55a18 |
| build-pcm1440-rx-copy-default-node1-20261104-r1，关闭session | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a |

三份manifest哈希分别431/431、379/379、431/431；关闭session的signed与原320B完全相同。
证据索引`artifacts/ws63-audio/pcm1440-rx-copy-evidence-20261104-r1/`，commit.txt定位源码提交。

构建命令仍使用上节显式1440B完整参数，不新增设备入口；先提交再烧录同角色G305/T301，
比较正式回调和原生采样跨度。wire13槽/向、26槽event、10ms组、60ms缓存、期限/超时及
双credit均不变；若仍失败则保留此结果，再独立核对长TX/RX事件预算，不以复制优化结论替代。
此处软件结果不算硬件修复、48k24stereo5ms、30ms或AUTO/M0～M5完成。

### 847957ab复制候选真机：处理跨度缩短，主故障仍在

上述两端固件实际烧录成功（两路reset/flash exit0）。G305/T301保持原wire/参数，
`control-pcm1440-rx-copy-20261104-r1`观察45.157267584s，约1s业务后失败；
正式接收/有效消费G0/0、T99/99，内容/重复0，T补零6。不能计3s持续双向。
G END124/RX25、T END126/RX126；采样43/46、未采样106/206、overflow/invalid_post均0。
同一类T长帧事件15～19的采样跨度从前轮498～517us降到本轮258～279us，
整轮采样最大G277/T279us（前轮522/517）。这是含原生解析/观察/潜在抢占的**回调跨度**，
不是隔离的memcpy耗时、IRQ最坏上界或端到端时延。

G仍在事件0～14只处理空RX，直到自身长TX退出附近的114才重新看到长RX，
采样114～118原始长度1444。此时已处于故障清理：原生共入队10，Host随后一次取出10，
全部因已有fault被门控（first_gate2）；首条queue→dequeue约113852us。
该清理阶段Host等待须保留，不能套用前轮955/1682us；它发生在先前约1s无长RX之后，
不能据此认定是最初持续接收失败的原因。T正式99帧不替代缺失的G方向。

最终所列公开池/native queued/inflight/DONE为0、credit2；Host各3080/8192B、overflow0。
故障后退休不算正常停止/重启或恢复通过，TX UNCONFIRMED继续单列。
独立报告`rx-copy-complete-result.json`检查两端native trace自洽，原control与正常child仍FAIL。
`early-incomplete-observation.json`是采集尚未关闭、缺campaign元数据时的提前只读分析，
明确不能作为最终证据；原样保留，完成报告另写，不覆盖。

复制优化只改善了处理时间，未证明或修复长TX期间G缺RX。下一判别工作先复核
env+74/+76到SED+156/+100，以及env+104/+108到原生ES时长的独立消费者，区分
双向空口事件预算与外层调度预留；若做扩大尾预算对照，须显式隔离、保留V6与父连接保护、
记录实际安装值，不开放新能力或放宽应用判据。
证据索引`pcm1440-rx-copy-hardware-evidence-20261104-r1`；最终stereo5ms/30ms、
真实AUTO与M0～M5继续未完成，goal ACTIVE。

## V7事件预算判别候选（默认保留V6）

872884bb之后复用固定库反汇编，保存精确段及原库哈希到
`abi-pcm1440-event-budget-20261104-r1/manifest.json`。直接消费者：init_sed+0xd0～0xec
将env74低9bit写SED156低9bit、env76写SED100；create_es_task+0x40～0x58将env108/104
乘125传入任务请求时长。二者不能混为一个字段，也不能据此证明故障是无线时间不足。

增加`--pcm-1440-wide-event`，CLI/CMake/头文件均限制为显式1440B session。
V7只是方向预算判别，V6未传开关仍13槽/向、26槽event；不是新的支持/AUTO行。
V7每向17槽（各加500us），event34槽/4250us，G外层预约34槽、T38槽含原500us提前量。
group80、new1/flush1、PDU1447/MIC4、MCS10/4MHz/16:1、双credit、60ms缓存均不变。
标准airtime计算仍1404us，没有将诊断余量写成新airtime公式或通用硬件要求。

单一profile结果继续贯穿提案/peer编码比较、plan和native config；未删除任何容量、
父周期整除、相位、父占用、前1000/后500us保护、发布前复核或加密所有权。
正常安装边界原有matches()实际读取env100/104/108/74/76及SED156/100并与config比较，
失败不得调用首次scheduler；这是一致性守卫，不能只看wire就当实际射频时序已验证。
17槽移动第一方向偏移与总事件跨度；即使对照改善，仍需后续分离是哪条边界/相位，
不能直接把V7写成最终stereo5ms可用预算。

工具显式保存wide_event bool并检查两端一致；缺flag仍V6，不能按实际wire推断模式。
独立wire编码仅改变event_interval和双向max_time三字段；其余字段与V6逐位相同。
phy_evidence只按显式flag选17/34向量，原child/安全/正式PCM/原总FAIL判据不变。
已留847957ab硬件JSON经新工具复放逐字段相同，不追认诊断配置。

主机默认145/145、大池146/146 ASan+UBSan组通过：独立完整baseline/wide core复用同一
测试源码，实际CONFIGURE→提案→双G/T native翻译、正式复制/回调/消费/停止模型；
验证17/34与34/38安装计划、V6/V7对端拒绝及不能塞进父窗口的RESOURCE回滚，
原前保护收紧与安全拒绝仍覆盖。新槽预算模型不等于硬件或认证。
93工具测试通过（profile29、PHY8、RX10、campaign8、observation38），含混用/非bool/
无高格式依赖拒绝、明确新wire才能匹配、旧向量不变与CLI失败前无输出副作用。
无新增ISR测量/逐帧打印/池/任务。SDK静态OPEN2608/构造2768B，SRAM输入122988B、
可写122974B，代码/只读142124B；不是整机/ISR/ROM/上下文完整预算。

| 构建目录 | signed SHA256 | manifest |
|---|---|---|
| build-pcm1440-wide-event-node1-20261104-r1 | 7fa656cefc38865ae778f2ff0122bf454234498452496e14af108dbcac852da0 | 431/431 |
| build-pcm1440-wide-event-node2-20261104-r1 | 283417ecfc7e195a4620be29e45d54ea2bf7f69d08be0a04e221bb02a540e981 | 379/379 |
| build-pcm1440-wide-event-off-node1-20261104-r1，V6 | 9fc865c99e5390fd9786dba96f80ba2f4a25793ef3c7c9e3139ac4d7bfcb2f32 | 431/431 |
| build-pcm1440-wide-event-default-node1-20261104-r1，320B | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a | 431/431 |

关闭wide及再关闭session后两份signed分别恢复原V6和原320B哈希，未残留宏。
证据索引`pcm1440-wide-event-evidence-20261104-r1`，commit.txt定位实现提交。

复现沿用上节完整构建命令，仅追加`--pcm-1440-wide-event`；既有烧录/采集入口与设备
副作用不变。当前先留源码/模型/构建证据再本地提交，随后G305/T301短测；尚未记真机通过。
本阶段不改30ms/AUTO/M0～M5目标；未知TX、所有历史失败和24h/启停/恢复/安全/SLE缺口保留。

### 548842f7真机：17槽恢复短时双向，仍未达工程验收

两板实际烧录成功，G305/T301；`control-pcm1440-wide-event-20261104-r1`完整观察
45.131858372s。源请求3s，G提交300、T304（生命周期边界不同，不能直接互作逐帧丢包分母）。
两端无应用fault并正常退出，native_disconnect=1/detach_failed=0，控制/安全队列退休；
原控制综合结果仍analysis_supported=false/FAIL，不改变历史或M0～M5判据。

| 正式/分层结果 | G305 | T301 |
|---|---:|---:|
| 正式应用回调 / 有效PCM字节 | 295 / 424800 | 291 / 419040 |
| 有效数字消费 / 补零 | 289 / 5 | 289 / 9 |
| 接受内容错误 / 重复 / 乱序 / 公开溢出 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| 原生RX错误描述符（不命名CRC/MIC） | 4 | 9 |
| 原生TX提交/装载/退休/Host取出 | 300/300/300/300 | 304/304/304/304 |
| Host峰/容量B、overflow | 3080/8192、0 | 3080/8192、0 |

原生/公开所列队列与池归零、credit2，child private crypto attempted/installed/retired=1、
live_failures=0；这些是本轮所有者/正常停止观测，不等于错误密钥、异常复用、安全认证或SLE回归。
TX状态继续UNCONFIRMED，不因对端正式收到帧而改写。G/T本机接收至消费等待最大值60694/61589us
仅为接收后本机缓存观察；没有跨端校准或外部测量，不能当端到端时延。

`wide-event-result.json`两端requested-wire/原生PHY/正常child及明确1440B正式观察均一致；
每端首4条正式回调CRC由独立Python24bit生成器核对，所有接受帧另有固件逐字节检查。
只有4帧旁路CRC见证，不能冒充全量离线载荷抓取。应用内容错误0不涵盖被原生拒绝的帧。
END/RX均330次，trace各48行、skipped600、overflow12、invalid_post0，结构对账true但
sample_policy_complete=false，尾段采样缺失明确保留；不增加日志池来隐藏这一点。
采样最大跨度G281/T291us，无ISR应用回调。

同板G原生时标例：V6 empty事件local26820/fine0→RX26832/fine2，差1502us；
V7事件0 local26580/fine0→RX26596/fine2，差2002us。按本版本125us粗细时标计算，
仅佐证改变4槽后该相对观测移动500us；不确定调度label/RX时间戳对应的精确空口边界，
不能据此直接命名一个tick编码偏差，也不能跨板相减。V7同时改变first_offset和event，
尚不能分离是第一方向转向、总跨度或相关相位；1404us标准公式仍未由射频仪实测确认。

与V6持续G缺RX相比，V7完成双向短流，支持事件边界相关的排障方向；295/291回调、
补零/原生错误、60ms缓存及未校准时延仍不满足>=99.9%、最终30ms或完整M0～M5。
不能把此诊断提升为支持能力/AUTO或根因已闭环。接着交换同两镜像的物理G/T角色，
保留V6镜像/失败，再逐步分离方向偏移与总事件预算。
证据索引`pcm1440-wide-event-hardware-evidence-20261104-r1`，commit.txt定位本次记录。

### 同镜像交换G301/T305：第二种映射短流结果

1331696d之后仅将上述两镜像互换到另一块物理板（烧录reset/flash均exit0），没有构建/源码
或参数变化。`control-pcm1440-wide-event-swap-20261104-r1`完整观察45.170410173s，
请求3s源，G/T提交300/305，application fault0，正常断开/退休，未复位恢复掩盖故障。

| 正式/分层结果 | G301 | T305 |
|---|---:|---:|
| 正式应用回调 / 有效PCM字节 | 299 / 430560 | 300 / 432000 |
| 有效数字消费 / 补零 | 293 / 1 | 298 / 0 |
| 接受内容错误 / 重复 / 乱序 / 公开溢出 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| 原生RX错误描述符，未分类CRC/MIC | 2 | 0 |
| 原生TX提交/装载/退休/Host取出 | 300/300/300/300 | 305/305/305/305 |
| Host峰/容量B、overflow | 3108/8192、0 | 3080/8192、0 |

所列公开/native池和队列0、credit2，child private install/retire=1/live_failures0、
控制/安全队列无本轮pending；TX仍UNCONFIRMED。本地接收至消费最大60733/61222us，
不是校准跨端时延。回调与有效消费数差6/2包含启停期间未播放数据的核查边界，
当前没有逐帧生命周期对账来将它们全部归为空口丢失或正常取消，不能藏进平均值。
前一映射T曾有1次公开提交拒绝：TX_REJECT credit=1，full/state/busy/expired=0，
SOURCE_REJECT记录index214、tx_used2/credits0；本次两端拒绝0。拒绝不能算空口丢包。

独立`wide-event-result.json`两端明确wire、PHY/正常child、正式格式/字节记账及首4帧
24bit CRC见证全部一致；两端仍原control unsupported/FAIL、full_acceptance=false。
firmware校验覆盖每个接受载荷，旁路独立CRC只有4帧/端。END/RX各333次，trace48行、
skipped606/overflow12/invalid_post0；采样跨度最大G303/T297us，样本不完整明确保留。
本次没有新增外部LA测量、I2S/真实音频、安全负面、恢复、普通SLE专项或长测结果。

两种映射支持“17槽诊断预算可以连续完成1440B双向短流”的有限结论；不宣称13槽ABI
根因已证、99.9%/30ms或业务AUTO通过。下一步先分离first_offset与event总跨度，
核对真实服务机会及转向预算，再推进双SDU/组的独立39bit安全计数、flush/期限与实际
供给；随后把业务需求planner接入真实初选及运行切换。V7不自动加入正式AUTO候选能力，
既有V6/320B/r40/16B/宽接收窗口及原始失败全部保留，原M0～M5门槛不放宽。
证据索引`pcm1440-wide-event-swap-hardware-evidence-20261104-r1`，commit.txt定位记录。

后续独立方向对照的源码、构建、实际证据和结论维护于[native-event-boundaries.md](native-event-boundaries.md)；V6/V7历史结果不改写。
后续只读复核更正：已有RX_PUBLIC和layered_pcm工具已将两种V7映射的6/2差额对账为
cancel_after（expire_after=0），无需新增实现；此前未核对该行而将聚合差额留作未知过于保守。
取消仍不计成功消费，逐帧身份/空口错误及完整时延/交付率边界仍未闭环，详见后续文档纠正节。

## 2026-11-07 原生错误签名分布 v1（软件候选）

接续391c03e9，当前goal ACTIVE。上一轮4个60秒源/100秒观察中native RX错误合计417，
已有RX_NATIVE.error_or只是OR，RX_ERROR_ROW仅每板最早4条。样本已有0x8081、0x8088、
0xa086等不同组合；不能由4条推算全部错误分布，亦不能把native错误都叫CRC/MIC或RF丢包。

重新核对本机libbgtp SHA017a773c…6ddc7f，`ar p ... evt_task_gle_iob.c.obj`的SHA为
`4413bd86cd9c39787c6ba05368730e9093ae1fbb49d9307f616e7ea28f9fef6a`，与已保留对象逐字节
相同。process_rx_desc_isr +0x5c装0x3b7f、+0x62 AND、+0x64 AND -65，得到0x3b3f；
+0x68转原error_record/release，bit0在+0x1c已有提前路径。新统计只沿用适配器已有
DONE0x8000/mask0x3b3f门控，不修改该门控、不由命名证明任何新硬件位含义。精确命令、
哈希和范围在artifacts/ws63-audio/rx-status-abi-20261107-r1.json及native-gate同前缀txt。

`platform/ws63_rx_status.h`为纯私有、有界计数器：只有PCM_SESSION在现有owned、
follow_parent、have_schedule的phase入口调用。有效描述符只累加descriptor；错误按
`status & (0x8000|0x3b3f)`分桶，最多8个固定桶，错误时最多8次查找。签名保留bit15和
拒收mask，**不是完整原始status**，其它位被有意排除；原first4完整status继续保留。
不同桶互斥，位统计非互斥；没有表内条目的错误累加overflow，指字典未表示的描述符
数量，**不是RX队列溢出、SDU丢失数或不同签名数**。字典满后已知签名仍计入原桶。
U32饱和显式标记，后续不继续回绕；坏内部used也拒越界遍历。无读钟、PCM复制、分配、
回调、寄存器写或新的无线/播放/Host策略，不把这种有界观测称为零开销/WCET证明。

每个native拥有槽92B，两个共184B；不扩现有phase_stats/public音频结构或PCM池。
只有下一次该槽安装时清零（即使父代次相同），STOP/deinit后保留；不能把一个handle/
父代次当跨多次安装的唯一身份。getter任务上下文返回28B头+单个8B桶，不借出内部指针，
拒IRQ/参数/旧代次/越界；无PCM会话时UNSUPPORTED且不写输出。报告在既有quiet退休
TX ledger位置，最多1头+8桶，stack局部仅这些标量，不在ISR或逐帧打印。
本版离线解释严格限定到已选择boot的**一个已验证child安装**，多次重启/复用不可自动
合并为同一个分布；后续多安装测量必须带独立安装身份。数据/回调代次隔离并未因此放宽。

新会话BOOT rx_status=1、manifest/campaign成对typed `pcm_rx_status_version=1`，不是
线上PCM/服务能力或硬件错误分类版本。旧缺省0仍按旧观察，0出现新标记拒绝。builder
核对实际镜像报告字符串及实际ELF phase→record、quiet ledger→report→getter指定边；
这不是完整CFG、完整IRQ栈或已经运行。普通构建不分配184B，仅会话编译启用。

正式工具复用pcm_session_evidence的rx_status_observation/linked_rx_status；phy_evidence
按新版本独立报告，旧输入不添加新字段。检查唯一boot/头、task/子连接handle及父代次、
phase相同口径、桶数/唯一签名/拒收mask/完整行、counts+overflow=errors及missing_done。
字典溢出或饱和时分布不完整，独立报告distribution_complete=false；已表示位数只是
下界。即使完整也没有CRC/MIC名称、错误RX时间戳信任或标准PER/正式交付率的推论。
分母是本次安装的scheduled descriptor（含获取/停止边界），不是PCM源实际运行窗口。

主机最终模型rx-status-model-20261107-r3为277/277，1440池r2为278/278，ASan+UBSan；
LSan仍因环境限制关闭。真实native_config模型检查两槽隔离、未schedule不计、IRQ/
参数/越界拒绝、STOP/deinit保留、下一次安装清零及旧代次拒绝；纯计数器检查已知/混合/
缺DONE、忽略非mask位、8桶满后spill、仍累加已知桶和U32饱和。185项相关工具通过，
含损坏/重复/缺行、错handle/gen/mask、错误声明、不同版本拒绝及实际campaign字段转发。
初次模型r1/r2因session fixture缺新getter的link失败保留，后续补的是模拟边界，未放宽
真实native计数断言。工具/静态/构建都不能写成硬件已验证，签名含义仍UNKNOWN。

候选沿用TX flush OFF及上一轮全部1440B/10ms/60ms/100ms/late H3000-E0/11-25配置。
下一步精确构建/源码/哈希/内存审计后本地提交，再两角色60秒源/100秒观察；先取得真实
分布并分账Host/native/播放，原始错误与判据保持。不根据本次字典直接改变无线参数或
给业务planner授予proof；原M0～M5及stereo5ms/30ms、安全/恢复/SLE/长测保持未完成。

最终软件构建：node1/node2 `build-rx-status-node{1,2}-20261107-r2`，各清单515文件哈希
核对通过，与最终两模型及当前279份C/H/CMake完全一致。r2将同一个实际链接/报告存在性
检查覆盖到所有PCM session入口；本候选与r1的ELF/sign/app包均逐字节相同，未改变PCM。
实际ELF三条指定调用边通过，不以text外数据或相邻函数充当调用。签名SHA256：
node1 `2f694132417aaec3ec327d8f8d275e101c0b60429c7555474df891d6dfc1e6bf`；
node2 `e648b6da0e4ae0234e9df106ce2d173946836c86b8db7fee940bf2d6eaae165c`。

map组件SRAM输入157239/RW157211B，较上一轮同OFF各+184B；代码/RO另账210840/210978B。
所选OPEN2736B不变，phase入口48B与前版同，record0B、getter32B、quiet report128B、
ledger208B；不是全IRQ/ROM/格式化/上下文上界，不把静态预约机械求和称为峰值。无新任务
或payload池，后续真机仍需8KiB/≤7KiB工程门槛、正常/异常回收及扰动分账。
完整重现argv/cwd在SDK driver-command.json及模型result.json，SDK使用原TX flush OFF
的驱动参数、不增加无线能力。软件proof/失败中间输出/工具/索引在
`artifacts/ws63-audio/rx-status-evidence-20261107-r1/`，提交回执另记录；软件提交时未部署。

## 502efc92 两角色硬件：错误签名已完整观测，故障仍在

源实现502efc928c48974ac1ee8c635fab27de6a971343，两份r2固件分别随G/T角色交换。
顺序G305/T301→G301/T305，四次应用区flash/nRESET的image/package哈希和exit0均复核。
仍为48kHz/LE24/mono 1440B/10ms、双向100 SDU/s、60ms/100ms、TX flush OFF、late
H3000/E0、11-25；不是320B基线/stereo5ms/30ms重验。各观察100.039848/100.014156s，
源首末实际生成完成span见表，不能把100秒当实际持续源。未操作外设或逻辑分析仪。

| G / 接收板角色 | 实际源span s | 正式RX / 消费 / 补零 | native错误 / push迟尝试 / Host迟SDU | 签名桶及次数 | Host峰B |
|---|---:|---|---|---|---:|
| G305 / 305 G | 59.990817 | 5944 / 5939 / 56 | 55 / 1 / 1 | 8001:55 | 3432 |
| G305 / 301 T | 60.029859 | 5899 / 5895 / 101 | 101 / 0 / 76 | 8001:51,8008:46,a000:4 | 3432 |
| G301 / 301 G | 59.990277 | 5959 / 5953 / 40 | 40 / 1 / 0 | 8001:19,8008:19,a000:2 | 3796 |
| G301 / 305 T | 60.018599 | 6000 / 5996 / 0 | 0 / 0 / 53 | 无错误桶 | 3540 |

签名按十六进制表达（含已有DONE位、已去非mask位），不是完整RXPD status。四个拥有槽
快照均跟同安装RX_PHASE计数相等，独立从原UART重解析桶：8001共125、8008共65、a000
共6，总196；dictionary overflow/saturated/missing_done均0，最多3桶，当前分布完整。
原factory错误记录保存mask3b7f，包含准入不检查的bit6；本统计按准入mask3b3f，不承诺
该额外位的全量分布，原first4完整status仍保留。不能从完整“签名分布”推成所有硬件位
或真实空口分布完整，也不能用安装全程descriptor分母当PCM期间的标准PER。

只有**被配置为305→301的接收路径**出现非bit0签名，两个角色都如此。错误帧没有正式
应用认证/内容证据，不能据此证明其实际发射者，更不能区分305发送侧、301接收侧、
射频/供电/外部环境或其它机制。8001在原厂bit0提前释放分支，8008/a000走mask错误
记录分支；实际硬件位名称仍UNKNOWN。RXPD+2 bit13不同于TXPD+0x08 bit13；同值
8008也不同于SED窗口字段8008，均不得借用语义或据此解释TX UNCONFIRMED。

T305是继续Host排障的独立样本：native errors0、正式6000、补零0，但Host迟派发53、
APP超本地cutoff468；53帧保留到实际sink返回，协议超差不抹掉。这不是“无线没传通”。
两条精确晚期样本frame2213/2630已进入同一Host post后才跨目标，Host→首次失败为
3980/3481us，formal callback目标偏差2391/2402us。target→fire分别147/1342us；该
post的enqueue→Host82/87us不证明本次timer唤醒延迟，fire→enqueue等有序分区UNKNOWN。
T301另两条frame61/91的notify-return→wait-sample为1430/1359us，确有不同等待形态。
这些跨度含抢占/IRQ/观测；不作纯CPU、某任务根因或可相加预算。下一步优先核对
正在执行的Host调用链、重复工作及定长PCM校验成本，保留relay等待支线，不能先靠改
优先级/容差/缓存或本地r1把失败消掉。现有source phase/Host3ms声明仍被overrun否定。

两轮总24007公开接受=24007 native装载/安全退休/Host收集，均UNCONFIRMED，完成不是
空口确认。原先STALE和窗口超时证据仍在；本轮没有不代表修复。正式23802=消费23783+
STOP后取消19，expire_after0；补零197独立记录，不计成功。应用逐帧校验报告bad/duplicate
为0，所列reorder/队列overflow/ISR应用回调为0，正常所有池/队列/在途占用归0、credit2。
130个保留Host迟帧均到正式回调及实际消费返回，5个有固定2+2样本的精确owner/gen/
frame/seq/target关联；不是全部130逐帧时序证据。协议Host迟130和APP超cutoff1553分账，
原生196也不与它们相加推导空口丢包。独立CRC见证仍限既有工具的有界样本范围。

原control-result两轮均FAIL/exit1，原runtime-budget均exit1；新分布/PHY/业务审计及
kernel观察通过仅为各自scope。calibrated消费verified仍0、physical_bound_verified=false，
没有新的跨端/LA时钟误差界，不能判100ms/30ms E2E或99.9%通过。新观测可能扰动执行，
本轮不是观测开销A/B，也不声称比上轮性能改善。Host正常峰3796/8192B、overflow0，只
说明所列正常阶段≤7KiB工程余量，不涵盖全部IRQ/ROM/安全异常/恢复上界。

原始目录`artifacts/ws63-audio/control-rx-status-g{305,301}-20261107-r1`，同名前缀
`.phy.json`、`.runtime-budget.json`、`.kernel-context.json`和`.selected-timing/`保留原
结果及完整原因/分布。独立分账`rx-status-hardware-summary-20261107-r1.json`，原始桶
重解析与flash核对在`rx-status-hardware-evidence-20261107-r1/proof.json`，Host精确样本
投影在`rx-status-host-frontier-20261107-r1.json`。序列/所有命令/固件版本/哈希及原数据
统一索引同证据目录，说明提交另见commit-receipt；源码/工具未在硬件后修改。
当前设备502efc92 G301/T305、TX flush OFF，源与采集已正常结束。原M0～M5、安全负面/
普通SLE全面回归/恢复/长测及最终stereo5ms/30ms/AUTO均保持未完成。

计时口径补注：现有SOURCE_JOB v1的job是绝对source due→本post实际退出，callback是
post进入→退出，均包含抢占和同post其它工作；SOURCE_POST_SCOPE才另分生成/提交/flush。
不得把overrun直接命名为PCM生成CPU耗时，亦不能把各阶段不同帧的最大值相加当峰值。
这些声明值仍不构成真实Host上界，需按同一帧/同post实测后再决定优化及planner输入。

2026-11-07 后续反例补充：6f7ac2d6 same-post observer两角色运行又记录318错误，签名
8001:131/8008:175/a000:11/a006:1，全部已表示且无spill/saturation/missing-DONE。
G301轮的T305也出现8008:84/a000:2，G305轮G305另有8008:6/a000:1。因此上文502efc92
两轮中非bit0只见于配置305→301，**只描述当时有限结果**，不能推广为固定方向故障。
本次没有把RX位名映射到TX flush、CRC/MIC或断言错误实际发射者；根因仍未知。
本轮正式内容/Host迟到/消费/退休分别记录，不能用318错误强行解释317补零或全部差额。
精确版本、角色、日志、逐端分布及原FAIL见host-post-history.md硬件节、
artifacts/ws63-audio/host-history-hardware-summary-20261107-r1.json和对应hardware-evidence。
