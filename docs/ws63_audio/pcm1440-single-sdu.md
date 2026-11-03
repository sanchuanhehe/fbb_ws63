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
