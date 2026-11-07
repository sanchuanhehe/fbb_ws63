# Host 输出与接收缓存梯度

本工作包属于当前 PCM goal，接续 `84b538ae` 软件及 `c1afb822` 观察器。
当前实施先后为：活动流输出迁移 → 同配置重复交替、角色交换 → 退休证据出口完整性 →
缓存一致性修改及 60/40/30/20ms 对照。60/40与60/30重复交替、角色交换已完成并保留原总FAIL；20ms硬件尚待实施。
当前在安全边界执行固定60ms的诊断请求相位对照，见admission-phase-root-cause.md。

最新目标仍是 4MHz、加密、双向 48kHz/24bit/双声道，5ms/1440B 为候选，数字准备
完成至消费的工程目标 ≤30ms、优化目标20ms；都不是已测能力。本阶段控制实验使用
既有 48kHz/24bit **单声道**、1440B/10ms/60ms，不把它当最终双声道目标，也不把旧
16kHz/320B/60ms/100ms 回归对照提升为新版最终目标。

## 已实现与保留边界

`--iob-retired-trace` 将当次编码报文与终态复制至父会话16条固定记录（1424B），从
既有静止入口输出。没有新增 PCM 队列、credit、任务或修改 r1/2ms/缓存/无线配置。
记录包含本地捕获时刻（非空口发送时刻）、native epoch、已绑定的 stream、控制
sequence、tag、来源、媒体开关和结果。记录满、坏时刻或饱和只使观测失败，不反压
协议。OPEN 已绑定 stream1 但媒体关闭；不能以 media0 推断 stream0。

同步输出对照仍可构建且镜像等于旧候选。复制阶段的墙钟与旧编码/打印墙钟分别
解释；完整 parent/资源/时间/安全预检仍在实际生效前执行。实测最大值不构成 H 的
最坏上界，offset-only/E0 也不构成时钟误差界；不能据此开启本应拒绝的 SERVICE/AUTO。

退休报告仍通过同步 Console/UART，不宣称 DMA/异步输出或纯 CPU 性能。2026-11-07
`control-retired-trace-retired-g305-20261107-r2` 中，旧 CONTROL_JOURNAL seq24 的
SERVICE_MEDIA_REPLY 多次输出之间被 `xo update temp...` 插入。源记录40、dropped0，
严格文本解析39，该轮观察保持失败。实际入口在
`src/drivers/chips/ws63/porting/xo_trim/xo_trim_porting.c` 的 SW_UART_DEBUG 路径。
不得删掉温补行、拼接坏文本或省略失败轮来伪造完整观察。后续应评估退休文本每条
有界完整渲染及实际 Console 锁路径；即便合为一调用，也只是退休证据出口优化，
不是对活动流同步等待的替代解决方案。保留温补功能及错误输出。

## 初始缓存一致性审计（历史起点，落实见后续阶段记录）

| 位置 | 当前语义与后续要求 |
| --- | --- |
| `core/audio_ws63_profile.h/.c` | BUFFER_MS=60，profile 精确限制 QoS；增加隔离实验值时必须在配置阶段明确支持范围，不等到 OPEN 发现可提前检测的不匹配。 |
| `core/audio_service_config.c` | recommended、编码及服务端校验均有60ms；必须与 SSAP 实际线上 QoS、对端选择、重配置回滚一致。 |
| `platform/ws63_service_channel.c` | budgeted periodic 已读已接受 AP 的 buffer_ms；business.playout_target 同源，资源 lease 的 public_hold 也须核对实际持有周期；不得只改上层 BOOT。 |
| `core/audio_receive_clock.c` | 首锚为完整 SDU 的 complete_before + 接受的 receive_buffer；后续绝对序号轴及映射调整，不逐帧 arrival+cache；缓存/调度epoch变化必须按正常停止/新会话或 radio fence 处理。 |
| `core/audio_core.c` | budgeted 首次/重获同步使用上述轴；旧非budgeted分支、near-UINT64 溢出预检仍有60000。审查选择依据和边界，不能让新缓存被旧预检或另一条路径覆盖。 |
| `core/audio_playout_clock.c` | 旧 arrival+60000 跟踪与 receive-budget 互斥；保留60ms旧策略对照。候选应明确排除旧跟踪或一致参数化，不能声称到达抖动跟随就是同步。 |
| `app/audio_pcm_endpoint.c`、工具 | BOOT 中60ms及部分证据匹配固定；改为显式版本、实际构建值与双端匹配，不仅修改验收器预期。接收元数据、消费观测和旁路样本必须一致。 |

公开 `audio_qos` 虽有 buffer_us，当前 `audio_request` 配置入口只带 format；不能因为
类型存在就声称公开运行期可改缓存。第一步可以是明确的隔离构建档，经正常 SSAP
配置传递，默认60ms不变；通用动态接口和业务更新属于后续正常协商工作，不能私写
环境或只移动本地 r1。接受的 budget 不能重复叠加协议交付后的完整缓存。

## 执行与判据

1. 修正必要观测出口后，保持同一业务、PHY/时隙、2ms本地门槛、R/A/FT/G、队列/池、
   credit及期限。两映射重复交替，输出策略先独立对照。
2. 为60/40/30/20ms建立同源实验输入：配置编码/对端校验、periodic、首次及重缓冲、
   absolute sink、漂移跟踪、business/planner/lease、元数据与BOOT共同核对。
   已知不支持组合在配置阶段拒绝；运行资源在生效前仍实时重查。
3. 主机先覆 r1前/等于/后、完整迟派发/不完整/慢回调/连续迟到、缓存期限等于及前后、
   帧不能推动后续轴、16bit序号及长时钟回绕、失步/新会话/旧事件、正常切换及回滚、
   停止/取消/credit。检测 buffer 不一致与超小预算；不能依靠增池通过。
4. 两板先60对照，再40、30、20，各轮独立配置、重复及交换角色；可以交替回60检查
   环境变化，不同时改 SDU 周期/无线参数。10ms缓存、5ms周期不提前加入能力。
5. 每轮列真实源首末时间和持续时间、正式内容回调/有效字节、协议偏差与原因、按时
   消费/过期/补零、STOP取消、TX退休/credit及资源。完整观察失败独立报告，不能算
   通过；来源未知仍 UNKNOWN。公开失败前后、原生错误描述符和缺回调不机械对应。

20ms缓存不是20ms端到端。源生成、提交、正式RX与sink消费按会话和SDU关联；跨端
时钟未经校准不得直接相减。本地完整前沿→consume只报本地指标。外部 LA 仍按
CH24=305/GPIO08、CH25=301/GPIO08、已确认共地的记录，使用同会话/序号与标记误差；
本阶段未做新的波形采集或物理误差界。原 M0～M5/99.9%/安全、恢复、SLE及长测继续
未完成；输出优化本身不替代它们。

补充源码边界：XO 温补源定义首次4s、后续2s查询，只有温度档变化时才输出该调试行，
还保留定时器错误输出。没有采到其实际回调时刻/上下文/打印成本，不能据一条退休
交错日志反推活动期迟到原因，也不能声称组件两处优化已消除全机活动输出。后续先
测实际活动期路径；若处理其日志，只调整观测出口，保留温补计算、寄存器更新及
定时器行为，不靠关闭温补来改善 PCM。

整行渲染软件接续（前序1c32e6ed）：`--iob-retired-trace` 新构建增加独立的
`pcm_retired_render_version=1`，trace捕获仍v1。六类旧cold控制报文及退休参数报文
先用有界hex文本（13/105B）渲染，每条值只一次printk；媒体捕获/预检/期限/队列与
XO代码未改。render0历史镜像保持可复核，混合构建拒绝。新独立命令增加
`--retired-render`；完整非CTRL厂商行可在记录之间出现，被插入值内部的行不拼接，
仍失败。旧G305退休r2坏行已只读重放，保持原观察失败。

软件验证383/384 ASan+UBSan、104工具、四串行SDK；live两端bin/sign/fwpkg与原同步
对照逐字节同。whole两端组件SRAM164420/RW164392B，与上一退休候选相同，代码/RO
各+15B；render48B、trace_report176B为单函数入口，Host8KiB及原selected OPEN2736B
不变，非完整ROM/IRQ/异常峰值。候选签名node1
09ad14d6a04027c77f60e37ffa173d291c12b60231b0896a5b480b5842c4d93e，node2
b574821e9fb2e7e2388ec90a26c8532cfefec61b87fa8220cec35f21b20d4c0a。
软件索引retired-render-software-evidence-20261107-r1，原工具/源/命令/ELF审计冻结。

实际候选ELF的g_uart_support_mutex三字节均010101，源码normal UART在OS运行且非ISR
时取task mutex；仍未采运行时句柄、HSO分支或XO回调实际上下文，不能因此宣称全局
输出原子性。主机只证明本组件调用边界、内容和容量防护；新硬件结果待独立记录。
无新缓存、无线模式、端到端界或M0～M5通过结论。

整行渲染两映射硬件接续（固件8900cfb2）已结束：两端两次正常START/STOP、最终
RELEASE；两轮原始控制/参数/计时/资源观察均完整。首轮G305的XO行确实落在旧cold
记录块内，仍为完整独立行；两轮共8条XO更新行均未拆值，cold记录40/34等完整。
只证明本轮有限样本，不证明全局串行化。旧坏行重放仍失败，未修复旧raw或改判据。

两轮合计2413生成、2381正式内容回调、2221满足本地交付门槛、2344有效sink消费；
37正式后STOP取消、0正式后播放过期、16补零，内容/重复错误0。160正式回调超过本地
2ms，仍记超差；整体质量未达标。2410nativeTX全安全退休UNCONFIRMED，另3公开过期；
2397原生RX入队=12Host STOP+4装配STOP+2381正式（Host准入晚0），9完整Host迟派发
通过v3保留仍超差。TX→RX队差13 UNKNOWN、13错误描述符分别报告，数值相同不证明
一一对应或CRC/MIC原因。credit2/终态资源0，原质量判据两轮均FAIL。

每个源首末差2.990442～3.039238s，60s是观察窗。活动packet encode/copy16调用
67～1099us、scope copy8调用14～28us、完整validate16调用507～1008us；不是纯CPU
或H/WCET界，也非新输出方式带来无线改善的因果证明。本地完整前沿→consume返回
57.408～64.419ms，最大计划迟到4007us，不能当跨端E2E。无新LA/时钟物理误差界。
被测正常阶段Host水位3432～3444/8192，overflow0；不据此补全退休日志/IRQ/异常栈界。

硬件索引retired-render-hardware-evidence-20261107-r1/index.json 254/254，软件索引
retired-render-software-evidence-20261107-r1/index.json 3145/3145（文件完整性，非验收）。
301个候选C/H/CMake逐项等于Git8900cfb2。原始UART/严格boot选择、独立工具、状态及
烧录/复位命令已冻结。只读复核：python3 tools/ws63_audio/verify_evidence.py index
<上述index>；参数独立命令按README加入--retired-render。

当前新候选G301/node1、T305/node2，资源已静止。下一小里程碑直接实施缓存一致性
代码和边界模型，先60默认对照、再40ms实验入口，经正常SSAP配置，不立即扩展全部
缓存/周期能力；随后30/20ms梯度。XO活动期时刻/其它Host排队原因继续作为独立支线，
不把未测的日志归因设成新的梯度前置阻塞，也不移动r1/2ms或清除UNKNOWN。新版低延迟
目标、正常协议更新/业务AUTO、恢复安全/SLE及M0～M5长测仍ACTIVE。

## 接续30b21190：统一缓存构建档的软件里程碑

2026-11-07，活动输出优化和同60ms对照完成后接续缓存工作。新增
`core/audio_receive_cache_profile.h`，默认60ms；隔离构建档允许60/40/30/20ms。
SSAP推荐/编码/完整及分步配置拒绝、WS63 profile、旧非budgeted首次/重缓冲及溢出
预检、旧arrival follower使用同一值。实际channel的periodic/business继续读已接受
AP QoS，不用BOOT替代线上参数。receive-budget构建禁止旧arrival follower；显式档
首个接收元数据也须匹配，不允许先锚错误缓存。budgeted绝对轴不再叠加完整缓存。

构建入口`build_audio.py --pcm-receive-cache-ms {60,40,30,20}`需要既有timed restart、
receive budget、cold control及retired trace隔离链。manifest新增typed profile1/MS；
BOOT的声明来源为build-profile，并非已接受SSAP。正常本地/对端CONFIGURE仍通过原
服务，错误缓存在配置阶段拒绝并保持回滚。不是公开运行期缓存修改API，也不是业务
AUTO/真实0x25/26切换完成。配置中只增加cache60/cache40正式对照入口，30/20尚无
硬件通过声明；10ms缓存与5ms周期仍待验证。

独立工具`receive_cache_evidence.py G_SELECTED_UART T_SELECTED_UART G_MANIFEST
T_MANIFEST`严格解码实际双AP CONFIGURE、响应、native ready前的接受顺序、两端
原始报文一致性，并核对BOOT和两个stream代次的有界RECEIVE_TIME样本。它只证明
选定配置及样本一致，不证明每帧时延或整体质量；1440B旧aggregate仍明确不支持、
总pass保持false，不因新增局部观察而转通过。旧60ms两角色原日志只读重放通过。

最终主机快照host-cache-profile-20261107-r2 / host-cache-profile-pool-20261107-r2
分别387/388项ASan+UBSan通过；新增四档测试覆盖实际编码字节、错误配置拒绝/回滚、
native提案不变、首次/重缓冲绝对轴、慢回调、16bit回绕、停止/新会话/旧事件、
首锚不一致、迟帧剩余预算、r1前/等于/后准入、完整帧迟派发及UINT64溢出。工具组合
115项通过。均非无线或时钟物理上界验证。

六串行SDK构建：build-cache-profile-{default,cache60,cache40}-node{1,2}-20261107-r1；
各303项C/H/CMake与最终模型及工作区逐项相同。default两端bin/sign/fwpkg等于上一
whole-line候选；explicit60/40两端组件SRAM164420/RW164392B不变，代码/RO各较默认
+145B（总235480/235618B），不是总系统RAM。公开/原生池、credit、r1/2ms、A8/R6及
radio预算未变。Host仍8KiB，selected OPEN2736B；receive入口80B、配置入口368B，
配置检查仍有未知间接回调，不把这些数当ROM/IRQ/context/异常全路径峰值。

签名哈希：cache60 node1 725848dde25667cc579d91fead761adb2004a0d06c648f6e06c8736af0cbd7f7，
node2 82c1cf0e730e1d1f047f39d4c233155c7055cbdf7784fbb1b53e995081d60f6e；cache40 node1
23b53ff2e6095c1a5cb4c3bab5867339ce13f85b7bc849a55f830e8c5c6d45db，node2
b97312cdaabf411f9bfcc4406b2be0ca167ceeca8f5cb37fbd95fe2890685139。
软件索引artifacts/ws63-audio/cache-profile-software-evidence-20261107-r1/index.json
4300/4300（完整性，非验收）。内含原构建参数、源码、模型、ELF/栈审计和正式工具
快照；源基线30b21190+本次待提交变更。只读复核：
`python3 tools/ws63_audio/verify_evidence.py index <index.json>`；构建与模型命令在
cache-profile-builds-r1.json和各result.json，工具复现命令见tools/ws63_audio/README.txt。

下一在资源静止边界执行两物理角色各60/40/60/40交替，保持1440B/10ms单声道、
4MHz、安全、A/R、2ms及有界池不变。每轮只有两次约3s源运行，60s仅观察窗。
分别记录正式交付/超差、Host等待、有效sink/过期/补零、STOP取消/UNKNOWN与TX安全
退休/credit。首次硬件结果尚未产生；不把40ms缓存写成40ms E2E，更不代替新版
双声道5ms/<=30ms目标、真实更新/AUTO、安全恢复/SLE和M0～M5长测。

## 7a407759 两板60/40ms交替硬件接续

八轮均已结束，无遗留烧录/实验进程。每个物理G/T映射按60→40→60→40ms执行；
G305/T301后交换为G301/T305。每端经正常SSAP配置、两次START/STOP及最终RELEASE，
两代流的有界接收样本均与接受QoS一致；冷控制、真实原始参数、运行期控制、计时、
正式PCM见证及资源对账观察均完整。原aggregate对1440B仍不支持、pass仍false；
这些局部观察不覆盖或放宽原质量判据。40ms仅是已完成此有限实验的隔离档，不自动
升为通用能力或默认配置。

| 物理G | 缓存ms | 重复 | 产生 | 正式内容回调 | 本地2ms内 | 有效sink | 补零 | 回调后STOP取消 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 305 | 60 | 1 | 1205 | 1182 | 1108 | 1164 | 15 | 18 |
| 305 | 40 | 1 | 1206 | 1195 | 1159 | 1185 | 3 | 10 |
| 305 | 60 | 2 | 1205 | 1185 | 1119 | 1167 | 12 | 18 |
| 305 | 40 | 2 | 1205 | 1185 | 1112 | 1175 | 12 | 10 |
| 301 | 60 | 1 | 1203 | 1191 | 1172 | 1173 | 4 | 18 |
| 301 | 40 | 1 | 1203 | 1188 | 1165 | 1178 | 7 | 10 |
| 301 | 60 | 2 | 1205 | 1185 | 1116 | 1167 | 12 | 18 |
| 301 | 40 | 2 | 1204 | 1193 | 1179 | 1183 | 3 | 10 |

全部正式内容/重复错误0，回调后播放过期0；但本地交付超差60/40各228/146次，补零
各43/25不计成功。40ms重复同映射超差36→73，反向23→14，不能仅据均值下降断言
可靠性改善。正式后STOP取消各72/40，是缩短持有时间的启停边界结果，不是稳态
无线交付率。有限源每端首末2.990130～3.029183s，32个源窗；每轮60s仅观察窗。
逐方向有效PCM字节/源本地首帧至关闭观察时长为140190.7～143992.7 B/s，只描述
本次有限启停窗口，不作为持续吞吐或稳态99.9%结果。

60/40各产生4818；原生TX安全退休4810/4813全部UNCONFIRMED，公开先过期8/5，
failed/cancelled0。原生RX入队4775/4797分别等于Host STOP23/24 + Host准入晚1/4 +
装配STOP8/8 + 正式4743/4761。完整Host迟派发5/2经v3保留仍记超差，不再误归
空口缺失。nativeTX→RX队差35/16仍UNKNOWN，与错误描述符37/16分账，不能因数值
接近或相等推定CRC/MIC/flush。每端credit恢复2、queue/inflight/done0、最终原生/
安全/关联/TXPD/缓冲等资源0；不等于空口ACK、完整异常回收或1000轮泄漏验证。

本地完整前沿→消费返回：60ms档57.485～62.771ms，40ms档37.260～43.712ms；
最大计划迟到各2.683/3.259ms，未称全部按时。绝对播放轴未额外重复加缓存，单帧
到达不重置后续时刻。这不是源生成→消费的跨端E2E；无新LA/物理时钟校准或误差
界，不能判新版<=30ms/20ms或旧100ms跨端目标。H3000/E0仍是隔离输入、非已证明界。

八轮实际解码的无线canonical均相同：group80/event27、双向14/13、SDU1440/10000us、
PDU1447、A8000/R6000等。142B双AP CONFIGURE仅偏移56和126的缓存60→40（从0计）
变化。正常信道图自适应仍运行，就绪map在各轮不同；summary保留16端快照，不据
此宣称空口环境或整个运行期信道完全固定，也不作缓存对无线丢失的纯因果结论。
活动packet复制64调用67～1022us、scope32调用14～24us、完整validate64调用466～1457us，
是含调度/中断的墙钟，不是CPU/WCET，也不证明全机所有同步输出都消失。

逐条检查实际HOST_STACK_PHASE：size8192、overflow0、峰3432～3604B，满足本轮
8KiB/<=7KiB工程余量策略；仍非退休formatter/安全负面/异常/ROM/IRQ/context全界。
固件为上一节四个签名哈希，六SDK的303项C/H/CMake与Git7a407759逐项匹配。
硬件索引artifacts/ws63-audio/cache-profile-hardware-evidence-20261107-r1/index.json
632/632；软件索引cache-profile-software-evidence-20261107-r1/index.json 4300/4300。
前者也冻结六个顶层build manifest、原始UART、严格boot选取、独立参数及缓存检查、
逐端失败审查、实际烧录/复位命令与metadata、原始FAIL。均为完整性验证，不是验收。
复核命令沿用verify_evidence.py index，独立缓存/参数命令见README和各independent-r1。

当前G301/node1、T305/node2为显式40ms候选，已完成静止释放。下一按同源入口构建并
测试30ms，再20ms；保留显式60对照、原40结果和原始失败，遇到播放过期/资源或观察
故障先定位。10ms缓存/5ms周期与最终双声道仍待后续；不扩大池/credit、移动r1/2ms
或本地目标来让计数通过。正常0x25/26及业务AUTO/运行更新、持续PCM、恢复/安全、
普通SLE、物理E2E及M0～M5长测仍未完成，当前goal保持ACTIVE。

## 接续88d1ef61：30ms构建与复用证据

先核对工作区及进程：仅既有.gitignore与20个iso_probe未跟踪文件，没有其他构建/
实验占用。复用上一阶段已静止40ms结果，新增正式config的cache30入口；不改C实现、
无线、r1/2ms、A8/R6、队列/credit及播放时钟策略。20ms仍只保留既有模型和CLI选择，
未加入本轮硬件序列；最终5ms/双声道/物理低时延目标不降级为本轮10ms单声道。

build-cache-gradient-b30-node{1,2}-20261107-r1及对应stack审计均成功。303项C/H/CMake
与Git88d1ef61、当前工作区和host-cache-profile[-pool]-20261107-r2逐项同；已有
387/388 ASan+UBSan模型包含30ms专用边界测试，本轮复用该结果、没有重新执行模型。
工具组合115项本轮重新通过。两端组件SRAM164420/RW164392B、selected OPEN2736B与
显式60相同；代码/RO235474/235612B，各较60少6B，不能混算成缓存池RAM节省。Host
8KiB不变；静态审计仍有间接/ROM/IRQ边界，不把selected路径当总峰值。

30ms签名node1 bcfbacfb8d7b0e97ecf4fc3bee57996bf0f918d54ead9d64d9e1a916dcca0fe9，
node2 f926f843505442178fa776002e9e7caaf3141518b696c4135a8412fa2f44e9ec。
软件索引artifacts/ws63-audio/cache30-software-evidence-20261107-r1/index.json 1339/1339，
包含两新manifest/ELF、原始命令与日志、栈审计、正式工具/config快照及被复用模型和
60/40镜像的证据引用；旧软件4300索引已重新验证。复核仍用verify_evidence.py index；
构建参数在cache30-builds-r1.json，配置与设备动作边界见tools/ws63_audio/configs/README.md。

下一两物理映射分别60→30→60→30；60复用原签名镜像、无需重新构建，30走正常
SSAP配置。此时尚无30ms新硬件结果，不以构建或已有模型判成功。继续独立记录
Host准入/派发迟到、正式回调超差、播放过期/补零、STOP取消及UNKNOWN；自适应信道
图保持正常运行并记录，不据轮间波动宣称空口可靠性改善。未完成项仍ACTIVE。

## 9821381b 两板60/30ms交替硬件接续

八轮均已终止，无遗留构建/烧录/捕获。G305/T301与G301/T305各60→30→60→30，
每端两代有限源、正常SSAP/OPEN/START/STOP及最终RELEASE。实际配置、两代接收元数据、
cold控制/参数/计时、正式PCM见证和资源账均完整。保留1440B旧aggregate不支持及
原总FAIL，局部观察不提升为质量、稳定性或M0～M5验收。

| 物理G | 缓存ms | 重复 | 产生 | 正式内容回调 | 本地2ms内 | 有效sink | 补零 | 正式后STOP取消 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 305 | 60 | 1 | 1206 | 1190 | 1168 | 1172 | 8 | 18 |
| 305 | 30 | 1 | 1203 | 1192 | 1171 | 1186 | 3 | 6 |
| 305 | 60 | 2 | 1204 | 1179 | 1169 | 1161 | 17 | 18 |
| 305 | 30 | 2 | 1203 | 1182 | 1160 | 1176 | 13 | 6 |
| 301 | 60 | 1 | 1203 | 1192 | 1173 | 1174 | 3 | 18 |
| 301 | 30 | 1 | 1203 | 1190 | 1173 | 1184 | 5 | 6 |
| 301 | 60 | 2 | 1203 | 1181 | 1163 | 1163 | 14 | 18 |
| 301 | 30 | 2 | 1203 | 1185 | 1168 | 1179 | 10 | 6 |

60/30各正式4742/4749，有效sink4670/4725；本地交付超差69/77、补零42/31，正式后
STOP取消72/24，正式后播放过期0。内容、重复、公开乱序/溢出及原生queue overflow/
invalid/stale均0。公开TX/RX池终态0/credit2，RX水位60档6、30档3，TX水位均2；
固定池容量和SRAM没有缩小。停止尾部取消减少不能当无线交付率改善。

60档4816产生=4812原生安全退休UNCONFIRMED+4公开先过期；30档4812=4807+5，公开
failed/cancelled0。RX入队4776/4787=Host STOP24/24 + Host准入晚2/6 +装配STOP8/8 +
正式4742/4749。完整Host迟派发1/0保留仍超差。TX→RX队差36/20 UNKNOWN，与错误
描述符37/23分账，不命名CRC/MIC/flush或机械一一配对。最终原生/安全/TXPD/缓冲等
退休资源0，仅正常两流观察，不是异常回收、1000轮或长时堆稳定证明。

本地完整前沿→消费返回60档57.594～63.973ms、30档27.558～33.217ms；最大计划迟到
各3.868/3.465ms，不称全部按时。无新LA/物理时钟误差界，不判源生成→消费E2E。
源首末2.989517～3.029402s，60s只观察窗；逐方向有限窗口有效字节/源首帧到关闭观察
为139259.0～143993.3B/s，非持续吞吐或稳态99.9%。H3000/E0仍非已证明的物理界。

无线canonical全同，双AP CONFIGURE仅从0计偏移56/126缓存60→30；正常信道图自适应
继续运行，16端就绪map已保留，不作缓存导致无线改善的纯因果推论。活动packet复制
64调用66～537us、scope32调用15～24us、完整validate64调用476～1503us，均墙钟非CPU/
WCET。正常阶段逐条Host栈size8192/overflow0、峰3432～3604B，非ROM/IRQ/异常全界。

硬件artifacts/ws63-audio/cache30-hardware-evidence-20261107-r1/index.json 630/630，
软件cache30-software-evidence-20261107-r1/index.json 1339/1339；对应303项C/H/CMake
与Git9821381b匹配，30签名见上一节、60复用原镜像。原始UART/选定boot/独立cache及
parameter命令、owner-v2失败审查、烧录复位metadata/命令和原FAIL均冻结。复核仍用
verify_evidence.py index，重现参数在configs、cache30-builds-r1.json和硬件sequence。

当前G301/node1、T305/node2显式30ms，已正常释放静止。20ms仍待构建/硬件；在该安全
边界协调用户新增固定相位准入丢弃/同事件组底层错误支线，先复核并安排有区分度
对照，不擅改r1/2ms或把它设为新的长期前置。正常0x25/26/业务AUTO、持续PCM、物理
低时延、安全恢复/SLE及M0～M5长测继续ACTIVE，原40与60失败全部保留。


后续候选准备（源码313c3aab，软件而非硬件）：新增正式cache20配置，复用cache60仅改
构建缓存20ms；新增phase750-rx-chain，复用phase750仅加默认关闭的同帧观测。四次SDK
和静态审计均exit0，303份C/H/CMake与Git313及既有404/405 ASan+UBSan模型相同，
模型此次复用而非重跑。配置参数与实际构建argv逐项一致；不是20ms能力声明、正常
运行期切换或真实线上20ms验收。固定12PCM槽/原credit和时隙/2ms未变。

cache20组件SRAM164420/RW164392B等于旧cache60，代码/只读非SRAM235470/235608B，各
少10B；phase750观测ON的SRAM165012/RW164984、代码/RO236766/236904B与500观测ON相同。
四候选选定OPEN2736B，仍非ROM/间接/IRQ/上下文完整峰值。证据
artifacts/ws63-audio/next-cache-phase-software-evidence-20261107-r1/index.json2534/2534；
原命令、ELF/审计、继承模型和配置快照在该索引。签名固件SHA-256：

| 候选 | node1 | node2 |
| --- | --- | --- |
| cache20 | ac5e358b8b126651713b647f76da4158e0dfeb244c02d513409a9057b2a80113 | 0fc41967e7bedbaac8e8ec1a09a4e7a345dbc63631e20d526dd7652923b9b4fc |
| phase750-rx-chain | 773083f48f9b4a075525dbc234401e4546106d639baac111ab6dfb90109a7689 | 6f2cb646b0a8fdd5b2b3ac51427ff1c20d00d1d91712b489260b2601cdc7f310 |

当前固定60ms相位矩阵继续使用f36固件；上述候选未烧录，不覆盖进行中的波形或日志。
在静止边界安排有限同相位观测OFF/ON与60/20交替、角色交换，分别改变单因素，不能
将底层字段审计变成梯度长期前置，也不把20ms缓存等同20ms端到端。旧60/40/30、
320B和r40等对照、原失败及新版最终低时延/M0～M5目标不变。


60/20同源码对照补证（8cf07b9f）：另构建cache60两端，303C/H/CMake与cache20、Git8cf
及既有404/405模型一致（模型复用），三类镜像均与旧7a/cache60逐字节同，签名仍
725848dde25667cc579d91fead761adb2004a0d06c648f6e06c8736af0cbd7f7／
82c1cf0e730e1d1f047f39d4c233155c7055cbdf7784fbb1b53e995081d60f6e。
两SDK/静态审计exit0，SRAM164420/RW164392、代码RO235480/235618、OPEN2736均同旧对照。
证据cache20-control-software-evidence-20261107-r1/index.json1209/1209，包含实际命令、
源码/ELF/审计及与旧镜像哈希对照。新的60/20梯度可复用同源码控制构建，不把N2
元数据或诊断相位混作缓存因素。12轮phase实验已正常结束，结果见admission-phase-
root-cause.md；20ms硬件尚待启动，N2与底层位审计不作为梯度长期前置。


## 60/20ms重复交替与角色交换：八轮硬件已结束

使用a3d4d3ad记录的源，G305/T301与G301/T305各60/20/60/20，共8轮，全部正常
配置、两代流、参数、退休与credit/资源观察完整；原control-result仍8个FAIL。
仅实际142B SSAP配置零起始offset56/126从60变20，所有OPEN/运行REQ/RSP的radio
canon相同：4MHz/MCS10实验、1440B/10ms/48kHz LE24单声道、A8/R6、14+13/27槽，
r1/本地2ms、池与两个native credit不变。不是5ms双声道或AUTO/正常更新验证。

| 本轮缓存ms | 源产生 | 正式内容回调 | 本地截止内 | 有效sink | 正式后STOP取消 | 补零 | native错误 | UNKNOWN |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | 4823 | 4771 | 4689 | 4699 | 72 | 20 | 13 | 13 |
| 20 | 4816 | 4754 | 4648 | 4745 | 9 | 30 | 20 | 20 |

60/20正式交付超差82/106均保留；private迟派发5/6由原晚帧策略保留，但不是及时交付，
不能与正式超差机械相加。内容/重复/乱序/公开溢出0，正式后播放过期0。20ms的sink
次数更多主要伴随STOP未消费取消72→9，不能称无线交付改善：正式内容回调反而少，
就绪channel map有4种、正常自适应未关闭，无法据有限样本比较无线可靠率优劣。

本地完整SDU前沿→实际消费返回：60档58.238～63.993ms、20档17.943～25.399ms；
最大消费迟到3817/4336us，20档仍有超出名义缓存的尾部。此为同板本地指标，不是
源生成→消费的E2E，不证明20ms/30ms/100ms跨板时延界；没有新LA或物理校准。

60/20各4轮、每端两段有限源。实际源首末：
- 60ms：2990122～3039269us；正式有效PCM 6870240B，按各段实际源活动窗的有效速率140234.7～143999.4B/s。
- 20ms：2990079～3039478us；正式有效PCM 6845760B，按各段实际源活动窗的有效速率139721.6～143996.2B/s。

60s是UART观察窗口，不是持续PCM时长；上述有限源速率含启停边界，不能作稳态吞吐
保证。源与接收时间未跨板直接相减。全部源/回调/消费按cycle、native/RX映射及序号
分别保留，丢帧和补零不计有效交付。

TX60/20为4819/4809次native接受、装载、安全退休和取回，全UNCONFIRMED；另4/7
公开提交先过期，非空口成功。RX4806/4789分别=Host STOP24/24+准入晚3/3+装配STOP
8/8+正式4771/4754。UNKNOWN13/20与错误描述符13/20本轮数量相同，也没有逐SDU因果
证明。原生overflow/invalid/stale/missing_done均0；最终free2，queued/inflight/done0，
公开池/关联/native/TX/RX/TXPD/buffer全退。TX高水位2；公开RX高水位60档6、20档2～3，
固定12槽分配未缩小，不将占用减少解释成静态RAM回收。所有正常路径Host峰3432/8192、
overflow0，非完整ROM/IRQ/异常边界。

活动参数copy64次墙钟67～889us、scope32次14～24us、完整validate64次477～1464us，
包含IRQ/抢占/等待，未去掉必要重查或据max构造H最坏保证。当前正式按期比仍不足原
99.9%工程要求；未执行长时、普通SLE完整、安全/恢复或第三方验收。

证据artifacts/ws63-audio/cache20-hardware-evidence-20261107-r1/index.json632/632，
含16原UART/选中哈希、8原FAIL、独立owner2/时间/资源账、实际SSAP包/LLCP canon、
源码匹配及可重现driver。四个构建303C/H/CMake逐项匹配Gita3d4d3ad；60控制三镜像
仍等于旧7a，软件索引2534及1209保留。后续有限同相位N2 OFF/ON，不把20ms缓存或
本轮正常退出当最终高带宽低时延/业务AUTO/M0～M5完成。当前设备G301/T305、20ms正常
静止；保留所有旧60/40/30对照及历史失败。
