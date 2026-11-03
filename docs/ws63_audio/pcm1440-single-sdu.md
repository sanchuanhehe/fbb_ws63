# 1440B 单 SDU 受控候选

2026-11-04，基线257c9051。主目标仍为48k24双声道、5ms/1440B、双向加密、≤30ms及真实
业务AUTO。本候选用**48k24单声道、10ms/1440B**隔离验证完整单包尺寸，保留单新包/组。
它不满足最终格式/速率/期限目标，不替换320B/10ms/60ms对照或原M0～M5验收。

## A：准入、协议字段和完整 core 模型

新增私有编译开关`WS63_AUDIO_PCM_1440_SESSION=1`。依赖显式1440B池、secure和PSK4M，
A阶段只由隔离CMake测试启用；B阶段新增显式SDK/采集入口，分开记录如下。
默认源码路径保持旧能力，普通1440B pool-only构建仍发送320B。

| 项目 | 本候选的明确选择 |
|---|---|
| Codec/布局 | PCM，48kHz、24bit signed LE、mono None Location、无SDU时间戳 |
| 业务周期/长度 | 10ms、480采样点、1440B；每方向100SDU/s、1.152Mbps纯PCM |
| 无线 | 标准frame2、4MHz、MCS10、16:1 pilot、CRC24、MIC4 |
| SDU/PDU上限 | 1440/1447B；保守PHY预算含MIC为1451B，不给PCM添加私有头 |
| 完整帧时间 | 已有PSK计算器1403.25us，取上界1404us；125us间隔后取整13槽/方向 |
| 事件/组 | 26×125us=3250us，一个事件/10ms组、new1/flush1 |
| 父链/相位 | 仍按实际parent重查，原前/后保护及T提前500us规则不删除 |
| 数字缓存 | 仍60ms对照；不以本配置判定新30ms目标通过 |

`audio_pcm_default_format()`统一选择初始化/源/服务推荐的本地首选格式。
开关启用时`audio_pcm_validate()`仅准入上述1440B格式，发出的rate/depth/最大SDU能力为
48k/24bit/1440；默认仍16k16及旧最大值。`audio_as_pcm_maximum_supported()`统一服务
能力编码、owner和配置planner的本机尺寸集合，避免一处通过而另一处仍写死640。
profile v6从同一组常量生成本地提案和peer比较；fmt不支持与parent当前资源不足分别返回。

标准PCM配置仍30B，完整codec/QoS/metadata仍67B，控制消息并不携带1440B音频。
源/宿位置仍是mono None Location。STORAGE在此模式明确标`pcm1440-experimental`，
FORMAT另报rate/bits/channels/bytes/period与显式开关；不继续写“capability=unchanged”。

隔离测试`pcm1440_explicit_service_and_native_translation`使用完整core源码列表及同一组
宏，独立于默认640B core库，避免池ABI混用。测试直接执行真实CONFIGURE方法和编码器、
双方向提案与原生translate_owned、公开audio_request/submit/RX/consume/STOP/RELEASE，
无需注入core.format或越过CONFIGURE。transport和parent来自模型；未调用ROM构造/调度。
其unused native START边界由function-sections/GC丢弃，不得把链接成功称作原生安装成功。

包括：独立codec能力/配置字节向量、错误媒体实例ID返回带附加信息的0x89且不发布AP，
实际注册ID配置成功、双G/T方向13槽/资源结果、12槽不足拒绝及parent保护不足返回RESOURCE。
1440B提交与接收均在复制后覆写调用者缓冲，随后验证借用、任务回调及消费内容；
退休仍UNCONFIRMED、credit归还及停止后占用0。无配对/空口/加密效果或时延硬件证明。

## 已执行验证

- `host-pcm1440-admission-20261104-r5`：143/143默认ASan+UBSan组。
- `host-pcm1440-admission-pool-20261104-r2`：144/144大池组。两套均包含独立高格式core。
- 初次失败r1～r3保留：fixture误用TX完成函数名、媒体实例ID/附加信息bit7、backend
  request的generation/token参数顺序。修正fixture遵循实际API，未放宽产品检查或改原失败。
- `build-pcm1440-admission-baseline-node1-20261104-r1`只构建**默认320B**对照，425项
  清单哈希匹配。signed SHA256
  `1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a`。
- `stack-pcm1440-admission-baseline-node1-20261104-r1`：所选OPEN2608B、音频SRAM输入
  119404B/可写119390B，代码/只读138994B另计。不是高格式固件预算/实际栈水位，也不是
  ROM/间接/上下文/厂商堆栈/Controller EM完整上界。

复现：`python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]`，不访问设备。
源码、原始失败/通过日志、baseline构建/ELF/map及哈希索引在
`artifacts/ws63-audio/pcm1440-admission-evidence-20261104-r1/`，commit.txt定位实现。
本轮未操作板，当前dfab39dd硬件结果不计本增量验收。

## B/C：下一步实际接入与验证

1. 构建器提供显式实验开关，强制secure/align4/layout/1440池；把完整格式、候选ID及flag
   写入两端manifest，默认重新清零开关。统一施加到全部component core/platform/app源码。
2. 采集前校验两端格式/开关一致；独立证据工具按完整格式生成紧凑PCM/CRC，保持旧结果
   和旧profile判据，不能让未适配的16bit验收器错误解释24bit。
3. 两端SDK高格式候选及native安装模型/栈审计通过后，本地提交，再按授权烧录和正常协议
   建链。全部成功来自正式任务应用回调；记录供给、退休/credit、RX、消费、原生错误和回收。
4. 交换物理角色；失败原样保留。单SDU尺寸通过后再补多个SDU/组的实际新包计数、39bit
   安全、flush实参语义、收集/供给相位及逐帧期限，然后接真实planner/变更事务/AUTO。

B/C及1440B空口尚未通过。停止/异常/安全/SLE/长测及最终48k24 stereo5ms/30ms要求继续未完成。

## B：显式SDK与独立观察工具（2026-11-04）

基于f641f7d8，把--pcm-1440-session接到既有build_audio.py。必须同时选pool、PSK4M、
secure、align4、layout、fresh-pair；不允许尚未适配的GPIO、20ms、恢复或复用fixture。
最后一段component规则在所有条件源追加后统一宏，避免core/platform/app池ABI不一致。
默认构建清零session宏；pool-only保持320B。构建器检查V6候选名、FORMAT标记、实际
pool getter；清单新增显式flag及七字段pcm_format，不从“10ms”猜测格式。

control_campaign在设备操作前核对两端完整格式和依赖。旧综合analyze_control内嵌16bit
能力/样本假设，初次合成负例复放暴露unknown capability maximum异常（原堆栈保留）；
现在对此显式模式产生analysis_supported=false/pass=false结果及UART哈希，不调用旧
16bit检查器。其余旧格式走原路径，320B历史结果逐字段相同，原结果不覆盖。
这是综合证据覆盖边界，不是把当前候选改成通过。

phy_evidence复用已有只读观察器，显式选择V6独立wire向量、STORAGE能力token及24bit
单声道正式回调观察。FORMAT/TRACE/END/STATS必须唯一完整，正式字节数与回调数×1440
一致、公开池0/credit2；首四条正式SAMPLE按独立Python紧凑24bit生成器核CRC并绑定
代次/序号/本地时间窗。固件仍逐帧逐字节验证；离线独立载荷证据只有四帧，不能宣称抓取
了全部载荷。补零、RX错误、TX UNCONFIRMED及层次对账另列，不计入成功消费。
本地callback_bytes/TRACE区间速率仅为未校准TCXO观察率，不是稳态吞吐或跨端时延。

工具验证：76项（profile28、observation34、PHY6、campaign8）通过。合成负例将实际
320B旧UART与1440B元数据配对，wire/storage/正式1440B观察全部为false；不是新硬件。
之前直接执行无main的test_pcm_profile.py所得空日志不计测试；r6均使用unittest discover。
旧observation r3的fixture漏import re失败、第一高格式构建守卫失败及异常堆栈全部保留。

| 构建目录，均在artifacts/ws63-audio | signed SHA-256 | 清单核对 |
|---|---|---|
| build-pcm1440-session-node1-20261104-r2 | 46408a1881238d8b0adfada9a70bc4a88d8c02b3a94c618fe8e21118be975b74 | 373/373 |
| build-pcm1440-session-node2-20261104-r1 | eac659380ea40a2a2740b4b00b0f748d5c7e7ce21bf91742aa078fef913da3b0 | 375/375 |
| build-pcm1440-session-default-node1-20261104-r1，关闭session、大池320B | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a | 427/427 |

首个node1 r1已链接V6，但构建器仍期待V5而中止，未产生已接受manifest；shared输出已在
下一构建前保存到linked-candidate。修复仅把显式高格式映射到V6，不放宽链接守卫。
新高格式静态审计stack-pcm1440-session-node1-20261104-r1：所选OPEN2608B、组件
SRAM输入119404B（可写119390B），代码/只读139105B另计；不含完整ROM/间接调用/
上下文/动态/EM，不是新硬件水位。

复现高格式SDK（N=1/2，用不同NEW名字，串行构建）：
```
TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW --control-node N --service-db --service-properties --service-config --service-channel --pcm-session --pcm-secure --pcm-layout-capture --pcm-tx-align4 --parent-fresh-pair --pcm-playout-tracking --pcm-duration-ms 3000 --parent-timeout-ms 2000 --iob-open-lead-events 20 --startup-policy ready-gate --pcm-psk4m --pcm-1440-pool --pcm-1440-session
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > NEW.json
```
构建/离线观察均不操作设备。烧录复位仍使用既有serial_flash.py/control_campaign.py及原授权。
B源码、失败、测试、三套构建/ELF/map和索引在pcm1440-session-tools-evidence-20261104-r1；
commit.txt记录提交。B提交时尚未烧录新候选；C两板正式验证继续执行，不能借用旧320B结果。

## C：首轮真实1440B故障及受控复现（2026-11-04）

fa2acb9f工具提交后，按原授权分别安装B表两个已校验镜像到G301/T305，烧录/reset exit均0。
control-pcm1440-session-20261104-r1/r2保留45.140367/45.117603s完整观察，配置请求为3s源；
实际约1s即故障，不算持续3s或45s业务。正常发现/CONFIGURE/OPEN/START都出现真实记录，
双方READY wire一致为V6的1440/1447、13槽/向；FORMAT明确48k24 mono10ms。

| 项目 | G301，两轮相同 | T305，两轮相同 |
|---|---|---|
| 正式RX／有效消费 | 0／0 | 99／99 |
| 正式RX及消费业务字节 | 0／0 | 142560／142560 |
| 应用内容错误／重复／补零 | 0／0／0（没有正式收帧） | 0／0／6 |
| TX提交／编程／退休／取出 | 99／99／99／99 | 112／111／111／112，另1个队列取消 |
| 原生RX入队／任务交付／stale | 10／0／10 | 99／99／0 |
| 原生RX描述符／错误 | 25／0，复现24／0 | 126／2，复现125／2 |
| 应用故障 | TIMEOUT -8 | STATE -3 |

两端最终SERVICE_CHANNEL_FAULT_RETIRED列出的native/tx/rx/associated/队列/在途/RX槽/
TXPD/buffers均0，公开池0/credit2；这属于观察到的故障清退，不是正常TERM握手或自动恢复。
G的99个资源完成仍UNCONFIRMED；T包含取消和未知结果，不能计为空口成功。
所列Host阶段峰各3080/8192B、overflow0，未发现这两轮栈越界；不是所有路径完整上界。

G日志同步监视有loss/recovered记录，最终服务失步、原生10条stale；这些不是正式收到10帧，
目前缺少入队/Host取出/拒绝的本机时间与门控原因，不能判为应用只因队列满漏收。
G后续原生安全guard为CANCELLED，T为SECURITY；它们出现在故障与父链退出过程中，不能
据未同步的两端时间或终态码认定原始原因是密钥、MIC、RF预算、CPU栈或硬件最大长度。

独立正常child/PHY观察继续拒绝含FAIL的boot。新增failed_capture旁支保留FORMAT/END/
STATS和层次原始计数，callback_byte_accounting与无故障整体条件分开，整体仍false。
35个observation与7个PHY测试通过；故障字节对账不要求强改fault=0。
这两轮没有输出TRACE/SAMPLE：端点将重日志保存在RETIRED_REPORT_CAPTURE，现有flush只在
后续成功会话结束才输出，secure候选本轮停在PARKED。因此离线四帧CRC、观察速率及跨端
时延均未得证；应用对99帧的内容校验来自正式回调的实际逐字节验证计数。
旧640B layout捕获器对>640B直接不采，tx=rx=0是诊断范围限制，不能称为1440B原始抓取。
标准PCM未改头/尾、未跳过两字节、未扩大缓存或放宽成功判据。

原control-result明确unsupported/FAIL；第一版phy-result和后续failed-capture-result保留，
改进分账后的新报告名layered-failure-result.json，不覆盖旧结果。硬件交换角色继续执行；
下一步应观察原生描述符→入队→Host门控的本地时间，再定位G方向的首次丢失位置，不能
靠增加credit、延长超时或删安全/父连接检查把这轮改成通过。最终stereo5ms、30ms、真实
业务AUTO、安全/恢复/SLE和M0～M5长测仍未完成。

### C2：交换到G305/T301，保持同一对镜像

两次swap烧录exit0、哈希仍为B表原镜像；control-pcm1440-session-swap-20261104-r1
保留45.083746s观察。G正式RX/消费1/1=1440B，T为99/99=142560B，内容/重复均0；
补零93/1。G应用提交101、原生提交/编程/退休/取出100，T应用108、原生108/107/107/108
（1个原生队列取消）。G一项应用已接受而未进入原生的提交需按公开队列取消继续单列，
不能强行把两个层次计数写成相同。TX结果仍未知/取消，不作空口ACK或交付证明。
G原生描述符16、错误0、入队/任务交付2/2，其中1个被服务同步门控拒绝；T描述符121、
错误6、入队/交付99/99。正式G首个完整1440B回调确实存在，但持续供给没有通过。
最终所列资源0/credit2、Host3080/8192B、overflow0；仍是故障退出，未自动恢复。

故障随两种G/T映射出现，支持优先调查G方向的原生RX事件/描述符提取、同步和Host门控；
尚未证明单一根因，也未排除物理条件影响。特别是不能根据对端有99帧便把TX改成成功，
也不能把G一帧完整回调升级为持续1440B双向或可靠性通过。正常握手停止、重启、恢复/
安全负面/SLE/长测尚未覆盖这个高格式候选，原低格式已通过项不重置。

C工具验证共78项（profile28、observation35、PHY7、campaign8），不访问设备；
前述76项属于B阶段。原始三轮失败UART、campaign、原/独立结果、四次烧录及源码快照
索引在artifacts/ws63-audio/pcm1440-hardware-failure-evidence-20261104-r1，commit.txt定位
本次诊断/文档提交。当前板为G305/T301，均已静止；未改GPIO/ES8311/I2S或LA接线。

## D：原生RX流向有界观测候选（2026-11-04，dac594b4后）

为缩小C的首次失效位置，只有显式1440B session编译RX_FLOW/RADIO/HOST。它记录本机
首次/末次描述符处理、入队复制完成、Host poll、出队准入/拒绝的TCXO时刻和计数，
以及首次队列handle/generation/event/length。不是射频接收时刻、正式应用回调或E2E。
描述符可为空；不得将“首描述符→首数据入队”解释为同一帧延迟。

callback_gate保留原来的短路检查及顺序：缺binding1、已锁存fault2、stop3、generation4、
child失效5、parent失效6；0表示只通过这层任务准入。记录的是第一个失败检查，
不是所有同时失效条件，也不是故障起因。正式服务/应用仍继续自己的校验。
ISR没有日志、分配或应用回调；仅有界标量写入/本机取时。Host保持原有队列上限、
有界遍历、callback pin和释放顺序，增加的时间采样会影响执行开销，应与C原镜像对照。

flow以组件初始化寿命汇总，跨两个可能binding，不承诺每连接统计；当前隔离实验只有一
原生音频通道。原生static144B＋退休报告static144B=288B新增SRAM，没有新增任务/栈或
扩展PCM缓存。计数饱和保留saturated；不通过观测异常修改协议状态。
默认构建getter返回UNSUPPORTED且不写输出；构建器检查高格式RX_FLOW_HOST标记与flag
一致，manifest/control-campaign记录pcm_native_rx_flow_observation并要求两端一致。

phy_evidence的native_rx_flow为独立观察，失败boot也保留。检查单记录、计数宽度/饱和、
原生与队列分账、同板时间顺序；第一入队到第一出队只表示该FIFO记录的本机等待，不是
跨端时延。原严格child、原aggregate FAIL及pcm1440观察判据不提升。

验证：默认144/144、大池145/145 ASan+UBSan组；新增独立1440B native ABI模型覆盖完整
payload覆写后的保留、ISR/参数/默认getter、复制后排队、任务准入、callback重入、
stop/retire/父失效/旧代次等既有回归与first-stale门控、最终队列分账。工具81项通过
（profile28、observation38、PHY7、campaign8），含缺失/重复/坏计数/越界/时钟反序/空观察。
主机模型没有运行ROM或证明原始故障根因。

| 构建 | signed SHA256 | 清单哈希 |
|---|---|---|
| build-pcm1440-rx-flow-node1-20261104-r1 | cf05ad2056fcf2ee4ed1b6b2db1aebad5348ca11ed90d7dccd5fc6dad0eb0588 | 427/427 |
| build-pcm1440-rx-flow-node2-20261104-r1 | eb705701a6bd6dc028ba73ec662d88ae0ee7b86c6dfd070a352890d38516f030 | 375/375 |
| build-pcm1440-rx-flow-default-node1-20261104-r1，关闭session | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a | 427/427 |

关闭开关后的signed与B/default镜像逐字节同哈希。新高格式静态审计所选OPEN仍2608B，
构造路径2768B；native_iob_poll编译器/反汇编入口48B。组件SRAM输入119692B，可写119678B，
代码/只读140245B；SRAM增288B与两份static匹配。仍非厂商/ROM/动态/EM完整总预算。
本阶段不复用C的3080B水位给新镜像；硬件须另测。

使用B同一构建命令/既有flash/campaign，再用phy_evidence.py另存rx-flow-result.json；
输出是本机处理时间，不直接相减两板时钟。D源码/主机/工具/构建/栈及哈希索引在
artifacts/ws63-audio/pcm1440-rx-flow-evidence-20261104-r1，提交后按原授权真机验证。
D提交时没有新烧录；当前C失败镜像与证据保留，原目标及所有未通过项目继续开放。

### D真机：两条G队列记录均及时准入，持续接收仍失败

0cc11f4f后两端烧录exit0，G305/T301运行control-pcm1440-rx-flow-20261104-r1，
观察45.167763s；源请求3s但约1s即故障。正式RX/消费G=1/1、T=100/100，内容/重复0，
补零93/0；有效消费字节1440/144000。G应用提交101、原生100均编程/退休/取出；T应用
108、原生108/107/107/108（1个原生队列取消）。G另1个应用接受未下交项不合并成原生退休。

两端native_rx_flow的计数/宽度/本机时序检查一致；这是观测对账成立，不是硬件验收PASS。

| 本机观测 | G305 | T301 |
|---|---:|---:|
| 原生描述符／错误 | 16／0 | 121／5 |
| 入队／Host出队／准入／stale | 2／2／2／0 | 100／100／100／0 |
| 第一复制完成(us) | 3246666 | 3559421 |
| 第一Host出队准入(us) | 3247621 | 3560360 |
| 第一条本机队列等待(us) | 955 | 939 |
| 末次复制完成(us) | 4256675 | 4549441 |
| 末次Host出队准入(us) | 4258357 | 4550133 |

G只有两条队列记录，首末分别等待955/1682us，全部通过原生任务准入，busy/stale均0、
队列high1/overflow0。服务seen2/pushed1，另1条由radio_lost同步门控丢弃；它未成为正式
应用成功。G的首末复制完成相距1,010,009us，是**软件处理**两条记录的间隔，不证明空口
到达间隔或两条不同的有效SDU。当前没有逐事件、逐描述符完整时间记录，不能据总数
断言中间每个事件都未产生描述符，更不能将未入队帧命名为CRC/MIC错误。

这轮不支持“已排入Host的1440B帧长期等候或全被stale拒绝”解释；优先范围缩小到进队列
之前的原生RX事件/描述符处理、同步窗口、调度或硬件接收状态，以及相关软件处理预算。
不将这一排除推广到C前两轮或其他路径，也未确定原始根因。SYNC监视终态与服务lost状态
有异步变化，不能删lost检查来恢复回调计数。缓存、超时、credit、wire均未改变。

最终列出的原生/公开池占用0、credit2；仍是异常退出且未重连。G Host峰3364/8192B，
T3080/8192B、overflow均0；G峰在OPEN阶段已有3364，不能把与旧镜像的差值全部归给
新增观测或推成稳态峰。原始阶段行保留，尚非完整ROM/加密/异常路径上界。
TRACE/SAMPLE仍未在故障停泊下输出，独立CRC/吞吐/跨端时延不作通过结论。

另只读核对原ROM哈希22d92fbb…75f39db，反汇编em_free_gle_rx_desc@0x137b4a：
检查DONE，取RXPD+34缓冲索引，调用em_free_rx_buff@0x137f82，再清DONE；后者按索引
写硬件回收寄存器。该静态顺序不证明运行时所有路径正确、硬件池已全部归还或长帧没有
缓冲问题。命令/范围/符号来源与SHA在abi-native-rx-release-20261104-r1/manifest.json，
不向这些寄存器试写，不改变释放代码；未给未确认的寄存器读值命名为free-count。

下一诊断工作包（尚未实施）：复核固定库的evt_cbk/rx_cbk消费者及IRQ分派；以有界逐事件
原始快照对照SED累计字段、env已处理字段、软件RX环游标和已验证范围内的RXPD状态，
核查首次长响应前后事件。evt_cbk+0x40/+0x56/+0x64/+0x6e及rx_cbk+0x24/+0x34/+0x44
是已提取对象的静态读取/差分/处理/更新线索，不预设所有字段的硬件语义。必要时增加
同板无线时钟读数，先核单位/回绕再比，不直接将TCXO与RF数值相减。保留本轮镜像作为
观测对照；不先加队列/删保护或把尾预算放大当作正式修复。

本轮源码提交0cc11f4f，当前两板仍该候选、已停泊；原始UART/campaign、两次flash、
独立rx-flow-result、ROM静态证据及完整哈希索引在pcm1440-rx-flow-hardware-evidence-20261104-r1。
本报告提交号写其commit.txt。此前各失败/已通过低格式项均保留，主目标和M0～M5继续ACTIVE。
