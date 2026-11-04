# 1440B双向事件边界的独立方向对照

2026-11-04，前序cd660324；不是新支持能力、AUTO或根因关闭声明。
当前主目标仍48k24紧凑双声道5ms、4MHz加密双向、准备完成到数字消费30ms及业务AUTO。
本页只处理其1440B mono10ms中间通路的时间预算证据，原M0～M5和失败不变。

## 已验证的起点与未知项

详见[native-rx-events.md](native-rx-events.md)及其中索引：

- V6（13/13槽）在两个角色映射均持续G缺RX，正式G只0～1帧；检查复制/Host准入后仍失败。
- 受检EM复制使长RX回调采样跨度约500us降至约280us，但未修复V6持续双向。
- V7（17/17槽）两种角色映射都完成请求3s双向，正式295/291和299/300，内容/重复0；
  原生错误、补零、消费差额及未校准时延保留，不算99.9%/30ms/长测通过。
- V7同时移动first_offset并扩大总事件，无法区分是哪一个因素改变结果。
- 同板原生label→RX时标随4槽移动500us，只是相对观测，尚未确定精确空口边界。
  不能据此宣称DMA/收发转向硬件定时或tick编码错误。

固定Controller仍SHA256
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
复用`abi-pcm1440-event-budget-20261104-r1`的精确对象段/命令/哈希，不重复拆库。
原生init_sed将env74/76安装到SED156低9bit/SED100；create_es_task将env104/108乘125
交给ES时长请求。它们是不同消费者，静态写入不构成射频时序证明。

## 本次受控矩阵

125us/槽；第一方向是无线G→T，与应用服务端/客户端及物理板号分开。
各行保持group80、event_count1、new1/flush1、1440B/10ms、4MHz/MCS10/pilot16、CRC24/
MIC4、双credit、60ms缓存、标准PCM内容及超时不变；没有调试器改anchor/环境结构。

| 行 | 第一/第二方向槽数 | first_offset | event/占用 | 外层G/T预留槽 | 选择 |
|---|---|---:|---|---|---|
| V6对照 | 13/13 | 13 | 26 / 3250us | 26/30 | 不选margin |
| V7对照 | 17/17 | 17 | 34 / 4250us | 34/38 | 保留`--pcm-1440-wide-event` |
| V8诊断 | 17/13 | 17 | 30 / 3750us | 30/34 | `--pcm-1440-event-margin first` |
| V9诊断 | 13/17 | 13 | 30 / 3750us | 30/34 | `--pcm-1440-event-margin second` |

V8/V9总跨度与外层预留相同，第一偏移相差500us，数据方向预算交换；不从裸字节率
线性外推airtime。标准完整帧计算仍1404us/方向，额外槽只是诊断余量。
候选仍受完整父连接占用、相位、前1000/后500us保护、周期整除、容量、安全和实时发布
复核约束。没有为实验放宽任何边界。

比较解释必须受真实结果限制：若V8和V9结果不同，只能支持本组参数下方向位置/预算相关，
不能立即确定是哪条硬件微观定时；若都改善，优先调查总跨度；若都不改善而V7可工作，
需要核查更大跨度或两方向余量的组合。任何结论均需保留实际正式回调/丢弃/资源结果，
不把控制器完成、原始快照或模型当作接收成功。

## 单一配置与兼容入口

`core/audio_ws63_profile`分开FIRST_SLOTS与SECOND_SLOTS，提案的event取两者之和；
同一wire继续进入peer严格编码比较、plan和native config。对等格式仍对称，只有隔离
诊断时间预算不对称；不放开任意组合，也不以相同总跨度当成同一已接受事务。
没有修改原生计数器、PHY、安全密钥、RX所有权、任务回调或资源退休实现。

CLI旧wide与新direction-margin互斥，均要求完整显式1440B依赖。CMake在全部component
源码追加结束后统一宏，头文件拒绝非法值及冲突。每次构建显式清零未选环境变量。
新manifest/campaign保存`pcm_1440_event_margin=none/first/second/both`，与旧wide bool
交叉核对。旧记录缺新字段按原bool读取；未知/混合/矛盾值在设备操作前拒绝。

既有`pcm_profile.py`统一元数据选择及独立wire打包，`phy_evidence.py`只按明确选项检查
对应向量，不从UART猜测margin。V8/V9即使总长相同也不能互相通过。旧V6失败和两种V7
硬件结果用新工具复放，JSON逐字段相同，原始报告不覆盖。

## 主机验证、构建与复现

主机默认147/147、大池148/148 ASan+UBSan组通过。四个独立完整core复用相同测试源码，
实际走PCM能力/CONFIGURE、提案/peer、双G/T native翻译、公开复制/回调/消费和停止模型；
检查第一/第二TX/RX预算映射、native first/event/reservation计划，逐行拒绝其他profile。
父后保护恰好500us的完整事件可接受，再加1tick必须RESOURCE且输出plan逐字节不变。
原T提前量、前保护、安全拒绝以及过小单方向airtime拒绝仍覆盖。模型原生/空口为stub，
不计硬件或完整峰值。无新增ISR打印、堆/任务/PCM池或逐帧日志。

96工具测试通过（profile31、PHY9、RX10、campaign8、observation38）：等总长方向交换
的逐位wire差异、显式配置一致性、混用/矛盾/类型/依赖/CLI副作用拒绝、旧bool回放均覆盖。
既有完整session命令只替换最后的margin选项；serial_flash会烧录复位，control_campaign
会复位并录制，沿用授权；build/test/audit/只读JSON复放不访问设备。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_profile.py
python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > NEW.json
```

固件与硬件结果在下续记录；构建未结束时不预先记通过。最终多SDU/组39bit安全/flush/
逐帧期限、实际业务planner初选/生效事务/自动切换、安全负面/恢复/SLE/长测均未完成。

## SDK候选与基线回归

七次SDK串行构建通过，完整命令保留于各manifest及
`pcm1440-direction-margins-build-results-20261104-r1.json`。没有与原构建并行竞争SDK输出。

| artifacts/ws63-audio下构建目录 | signed SHA256 | 清单 |
|---|---|---|
| build-pcm1440-first-margin-node1-20261104-r1 | d4c6030fb09408fe8a76750cb976d791b9b8b943a62c75e808a9824c99f7574f | 431/431 |
| build-pcm1440-first-margin-node2-20261104-r1 | 448d525be3c56bfafffbdc26471b13fa74dc8cf597db34cd78023fe8a4bd8d5f | 379/379 |
| build-pcm1440-second-margin-node1-20261104-r1 | d55658583bd47b3e11672829c5aba3eee8f31c4a88ceb95f08fca8f88d6ea970 | 431/431 |
| build-pcm1440-second-margin-node2-20261104-r1 | 044e8f539b4e902416253b9835792dc00e0ce6e7bb498f54974f24457b44acd8 | 379/379 |
| build-pcm1440-margins-compat-both-node1-20261104-r1 | 7fa656cefc38865ae778f2ff0122bf454234498452496e14af108dbcac852da0 | 431/431 |
| build-pcm1440-margins-compat-none-node1-20261104-r1 | 9fc865c99e5390fd9786dba96f80ba2f4a25793ef3c7c9e3139ac4d7bfcb2f32 | 431/431 |
| build-pcm1440-margins-default320-node1-20261104-r1 | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a | 431/431 |

后三份分别恢复原V7、V6和320B signed哈希；旧选项没有隐式改变语义。三份旧硬件
JSON复放亦完全相同，包括V6失败和两种V7角色结果，未放宽原验收器。
首方向/次方向node1各自静态审计OPEN2608B/构造2768B，音频组件SRAM输入122988B、
可写122974B，未增加堆/队列/任务。首方向代码/只读142126B；该分账不含完整厂商/
动态/EM或ISR/ROM/上下文峰值，不能据此复用上一镜像水位。
精确结果与工具源分别在`stack-pcm1440-{first,second}-margin-node1-20261104-r1/`。

证据索引`artifacts/ws63-audio/pcm1440-direction-margins-evidence-20261104-r1/`，
commit.txt定位软件提交。此软件里程碑尚未烧录；先提交，再分别执行V8/V9的正常协议
45s观察（每次请求3s源），沿用当前物理G301/T305，不能用构建通过替代正式回调结果。

## 对既有V7消费差额的只读复核纠正

此前cd660324将正式回调与消费差6/2记录为待分类；本次检查发现原始UART已有完整
RX_PUBLIC，既有layered_pcm_observation也已核对public_consumption_partition。
不需要再增加计数器或修改固件。复放原始结果后明确纠正聚合分类：

| 既有run / 板角色 | delivered | consumed | cancel_after | expire_after |
|---|---:|---:|---:|---:|
| wide-event，G305 | 295 | 289 | 6 | 0 |
| wide-event，T301 | 291 | 289 | 2 | 0 |
| wide-event-swap，G301 | 299 | 293 | 6 | 0 |
| wide-event-swap，T305 | 300 | 298 | 2 | 0 |

四项均cancel_before/expire_before/used=0，对应delivered=consumed+cancel_after+expire_after，
完整分层accounting_consistent=true。core/audio_core.c的clear_receive在清除state2槽时
增加rx_cancel_after，而正式消费在sink_poll单独记consumed；已取消帧不算成功消费。
这支持“已正式回调、随后未消费的6/2聚合差额为接收副本取消”，不能再将总数说成未知
空口丢失。仍无逐帧取消身份/调用时刻日志，不据此声称每条原始空口错误已定位。

原历史说明/固件/结果保留，本节为显式纠正，不修改原始UART或验收器。
聚合摘录、输入UART/JSON哈希与复现命令位于
`artifacts/ws63-audio/pcm1440-playout-cancel-review-20261104-r1/summary.json`。
计数对账不是达到交付率：保留原生错误、补零、未校准时延及所有原验收门槛，
不通过事后修改分母让99.9%或30ms通过。

## V8真机：17/13、30槽总事件

软件ad9002ca，后续34f0ff7d仅纠正文档。两端烧录hash与上表一致、reset/flash exit0；
G301/T305的`control-pcm1440-first-margin-20261104-r1`完整观察45.148491740s，
请求3s源、application fault0并正常断开/退休。没有原位改参数或中途复位。

| 真实观测 | G301 | T305 |
|---|---:|---:|
| 提交/装载/退休/Host取出 | 300/300/300/300 | 303/303/303/303 |
| 正式应用回调 / 有效数字消费 | 296 / 290 | 300 / 297 |
| 正式回调后的接收副本取消 | 6 | 3 |
| 正式内容错误 / 重复 | 0 / 0 | 0 / 0 |
| 原生RX错误描述符，未分类CRC/MIC | 3 | 0 |
| 补零 / 公开提交拒绝 | 2 / 0 | 0 / 0 |
| Host峰/容量B，overflow | 3156/8192，0 | 3080/8192，0 |

独立direction-margin-result.json确认两端V8 wire/原生PHY、正常child退休、明确1440B
格式/字节数及首4帧正式CRC见证一致；所有接受帧另经固件逐字节校验。原control仍
unsupported/FAIL，full_acceptance=false。分层accounting_consistent=true，公开used0、
原生queued/inflight/DONE0、credit2，取消/过期/状态拒绝均分账，TX结果仍UNCONFIRMED。
G ingress297=accepted296+reject_state1；delivered296=consumed290+cancel_after6。
T delivered300=consumed297+cancel_after3，两端expire_before/after0。无逐帧身份/跨端
校准或RF仪器证据，不能将一次聚合对账当99.9%或时延达标。
G额外3条由RX_SERVICE.stopped拒绝，1条由RX_PUBLIC.reject_state拒绝：本轮聚合
303个对端programmed=3原生错误+3服务停止拒绝+1公开状态拒绝+296正式回调；
这是累计分层对账，不是逐SDU错误归因。RX callback trace两端END/RX各329次、48行，
skipped598/overflow12/invalid_post0，采样不完整；最大跨度G279/T305us。
本机接收至消费最大60742/61650us仍仅本地缓存观察，未通过跨端30ms指标。

V8在缩短V7第二方向预算后仍完成短流，当前只能证明本次17/13配置的有限行为。
下一组V9同30槽总长、仅交换方向预算，结果未出前不认定第一方向就是根因。
每次正常建链的anchor、信道图及新安全会话由协议产生，可能随轮次变化；保留wire/map、
采集及固件哈希，不能把单轮质量差异当成严格同RF条件的因果证明。
证据索引`pcm1440-first-margin-hardware-evidence-20261104-r1`，commit.txt定位记录。

## V9真机：同30槽总长、13/17再次失败

两端换为上表V9镜像、reset/flash exit0，仍G301/T305；
`control-pcm1440-second-margin-20261104-r1`完整观察45.166135877s，源请求3s，
但约1s业务后G fault=-8、T fault=-3，不能记为3s持续或正常停止。

| 真实观测 | G301 | T305 |
|---|---:|---:|
| 提交/装载/退休/Host取出 | 99/99/99/99 | 112/111/111/112 |
| 未装载TX取消 | 0 | 1 |
| 正式应用回调 / 有效数字消费 | 0 / 0 | 99 / 99 |
| 正式内容错误 / 重复 / 提交拒绝 | 0 / 0 / 0 | 0 / 0 / 0 |
| 原生RX错误描述符，未分类CRC/MIC | 0 | 2 |
| 补零 | 0 | 6 |
| Host峰/容量B，overflow | 3080/8192，0 | 3540/8192，0 |

所列公开池/native queued/inflight/DONE0、credit2；这是故障后可观测退休，不是正常
TERM/重启/恢复通过。TX仍UNCONFIRMED。正常child选择拒绝故障窗口，原control与
register_pair_pass/pcm1440_pair_observed均保持false，缺TRACE时不伪造CRC/吞吐/时延。

使用既有campaign_boot_epoch和field_observation函数另写
`failed-field-observation.json`，没有修改工具判据或原结果：两端明确V9线上wire、PHY字段、
PSK syncword、发布投影/余量均匹配，但normal_child_retirement=false，因此总体仍false。
复现为对campaign中每板取得唯一boot，调用
`field_observation(data,node-1,True,format_contract(build),False,'second')`；保留选择窗口/
输入哈希及完整结果，不能把部分字段一致升级为正常生命周期或正式PCM通过。

G的END124次/RX25次，采样43行、skipped106/overflow0/invalid_post0；
事件0～14采到空RX，直到自身长TX退出附近114才出现raw1444的长帧。
T的END/RX各126次，样本46、skipped206/overflow0/invalid_post0，事件15起持续长RX。
采样跨度最大G300/T286us。它复现了V6在G发送期间缺长RX的形状，不能以清理阶段
收到过原始载荷当作正式接收恢复；原有fault/同步门控保留。

V8和V9具有相同event30及ES预约30/34，后者仅把额外余量放到第二方向仍失败；
当前证据不支持“只增加总事件跨度即可解决”。第一偏移/转向处理相关的解释更有支持，
但仍未确定硬件精确转向边界、软件处理期限或某个寄存器编码错误。
本轮信道图与V8不同，外界RF条件未校准。继续恢复同一V8两镜像做A–B–A复测，
先核查现象可重复，再决定如何收窄余量与完善准入模型；不提前把诊断写成业务能力。
证据索引`pcm1440-second-margin-hardware-evidence-20261104-r1`，commit.txt定位记录。

## 恢复同V8镜像后的A–B–A复测

V9采集关闭、所列资源退休后，再将**原d4c603/448d525两镜像**刷回G301/T305；
没有重建或改参数。reset/flash exit0，`control-pcm1440-first-margin-repeat-20261104-r1`
完整观察45.122708973s，仍请求3s源，正常application fault0/断开/退休。

| 同组时序下的结果 | A：V8首轮 | B：V9 | A：原V8复测 |
|---|---|---|---|
| first/second/event槽 | 17/13/30 | 13/17/30 | 17/13/30 |
| 正式回调G/T | 296/300 | 0/99 | 297/300 |
| 有效消费G/T | 290/297 | 0/99 | 291/298 |
| 补零G/T | 2/0 | 0/6 | 4/0 |
| 原生RX错误G/T，未分类 | 3/0 | 0/2 | 4/0 |
| 源请求与退出 | 3s正常 | 约1s后故障 | 3s正常 |

复测G/T提交、装载、退休、Host取出分别300和306，计数各自相等；公开提交拒绝0，
接受内容错误/重复/乱序0，所列公开/native池和队列0、credit2。两端源起止经过异步
控制，不能把不同生命周期总数直接当逐SDU交付率分母，也不把45s观察当45s持续业务。
G ingress298=accepted297+reject_state1，正式297=消费291+cancel_after6；
T正式300=消费298+cancel_after2。两端expire_before/after0，既有分层守恒检查true。
取消不计成功消费，原生4个错误也没有被取消统计掩盖。

Host峰G3316/T3080（容量8192、overflow0）；本机接收至消费最大60830/61622us，
无跨端校准或外部LA。END/RX各331次，trace48行、skipped602/overflow12/invalid_post0，
采样最大G283/T305us；采样覆盖有限，没有增加池或隐藏溢出。
独立结果wire/PHY/正常child、正式1440B格式/字节及首4帧CRC/端均一致；原control
仍unsupported/FAIL，TX UNCONFIRMED保留，不计99.9%/30ms/安全或完整工程验收。

三轮的map分别为`fffffffffffffff5ff0f`、`0000f8ffffff0f00fc0f`、
`0000c0ffffffffffff0f`，协议anchor也不同，原始值均保留。
A–B–A支持在本机当前适配器/数据长度/PHY下**第一方向位置或转向服务**相关的解释，
不支持只凭总事件30槽足够便准入。它仍不是RF受控大样本因果证明，不能据此命名
通用硬件转向限制、DMA低位行为、某个tick偏差或“必须17槽”。14/15/16均未实测。
证据索引`pcm1440-direction-margins-aba-evidence-20261104-r1`，commit.txt定位记录。

## 对正式planner的影响与下一步

既有选择器已经要求AUDIO_PROOF_AIRTIME、SERVICE、TIMELINE、RESOURCES、SECURITY，
不能重复另做一套假证明。当前纯airtime/几何验证是必要条件，未证明原生转向/复制/
中断与任务服务可在每个机会前完成；本次不将V8诊断直接设成AUDIO_RADIO_BENCH或
填满SERVICE证明，更不新增线上支持能力。

下一步在同一明确诊断范围内收窄第一方向的额外服务余量，并分别核查时间字段的真实
消费边界。先保持总长做最小偏移判别，再验证缩短总跨度，不仅按载荷字节数线性缩放。
PHY帧时间、协议gap/槽对齐、原生软件服务/转向预算、父保护、逐帧期限及测量误差分账；
没有可靠上界的项保持未知。之后才用同一结果填入真实业务planner和实时发布复核。

最终stereo5ms需要两个SDU/10ms组，不能把本次mono10ms单SDU当成目标完成。
39bit计数/新包基数、原生flush实参、双机会供给及RX序号/时刻映射须逐项补齐，
再连接正式业务初选与运行变更事务。安全负面/异常恢复/软件启停/普通SLE/长测及
原M0～M5全部未完成项继续保留；60ms仍仅回归缓存，不替代30ms主目标。

## 第一方向1/2/3槽细分：软件里程碑

2026-11-04，源码前序`692904da2`。已独立复核参考调度r4全部54项inputs/outputs哈希，
以及旧V8→V9→V8的三个完整观察JSON：当前工具重放与原结果逐对象相同，失败仍失败。
复核输出`artifacts/ws63-audio/first-margin-sweep-evidence-20261104-r1/replay-reference.json`。
不重复拆参考库；完整包时长/125us对齐规则已由`8066c924c`接入运行源码，参见
`radio-slot-budget.md`。本次只缩小处理余量未知范围，不重复建立另一套预算公式。

新增诊断参数`--pcm-1440-first-margin-ticks 1|2|3`，由同一个profile_budget生成：

| 额外处理槽 | first/second/event | 单次交换 | 假设两个机会的整组占用 |
|---|---|---|---|
| 0，既有V6 | 13/13/26 | 3250us | 6500us |
| 1 | 14/13/27 | 3375us | 6750us |
| 2 | 15/13/28 | 3500us | 7000us |
| 3 | 16/13/29 | 3625us | 7250us |
| 4，既有V8 first | 17/13/30 | 3750us | 7500us |

本表最后一列只是NSE2紧排的几何，**本次固件仍NSE1/new1/FT1、10ms/1440B mono**。
在当前父相位2500us、尾保护500us的模型下，7000us恰好占满10ms；7500us正确拒绝。
不能据此认定2槽可用、真实父资源充足或已满足5ms业务。需硬件/处理上界/多SDU供给、
安全计数、实际A/R服务时钟及30ms期限全部独立准入。
完整PHY帧1404us不改，额外槽明确是诊断处理余量，不能称为空口时长修正。
profile→wire→peer→plan→native均选同一行；旧none/wide/first/second语义保持，
不支持的macro/CLI组合在构建/配置阶段拒绝，不通过删除父guard扩容量。

原先`matches()`已有安装前后时隙回读，但留存日志主要是PHY；现补充**实际原值**，
便于独立审查“协商与执行是否一致”，不再只从wire请求推测安装时序：

| 原生偏移 | 保留字段 | 校验范围 |
|---|---|---|
| env+100/104/108 | group、两份预约 | group80；G=event、T=event+4，125us刻度 |
| env+74/76/346 | first、event、NSE | 所选profile与实际原值一致 |
| SED+100/+156 | event、first | 前者完整u16；后者低9位 |
| SED+98/+62/+91 | 新包/FT及事件计数字段 | 当前安装0x1101、低13位1、原始byte1；不扩展其ABI |

读取发生在既有`observe_phy`边界，固定数目加载后保存在所属binding；无新计时任务、
无扫描/动态分配/ISR打印。`ws63_iob_phy_observation`仅large-session变体增加32B，
两份binding共64B；普通320B ABI不变。任务`phy_report_once`在退休阶段一次输出
`RADIO_BUDGET`，同时保留旧PHY/发布记录。它是最后一次既有检查的快照，不是完整轨迹
或整个运行期时隙永远不变的证明；原PHY guard返回值未改，也未新加静默参数修复。

新build/campaign显式声明`pcm_native_radio_timing_observation`，两端必须一致；
`phy_evidence`只对新声明要求唯一完整原值行、相同代次/句柄/检查次数/角色及上述值。
缺失、重复、错误、跨代次拒绝；不拿请求值生成伪读回。旧manifest输出逐对象不变，
新窄观察也不能使失败的normal child生命周期通过，原control总结果继续独立。

验证：默认153/153、大池154/154 ASan+UBSan，另72项工具测试通过（33 profile、10 PHY、
8 campaign、9 reference、5 service、7 stack）。新原生模型同时覆盖G/T原值；故意改
SED event后观察器如实读出，未改变旧PHY判定。独立解析覆盖全部7种margin与两角色、
每个字段错配/缺失/重复/负数、旧记录兼容；主机结果不算硬件。
正式SDK/静态分账及硬件后续证据在本节续记，未刷写前不填硬件通过。

两端正式SDK：`build-first2-node1-20261104-r2`及node2同名目录（前缀artifacts/ws63-audio）。
signed SHA256分别`0cb5cdfc745f6a60b3192eca673b778716cd6b0700432f322f05cdea78d40840`、
`c5d44a5cc5a366433d29564420284e4547eac797a86f63746c320ee6d94dca62`；清单394/394、
387/387哈希一致。r1为尚无原值观察的中间构建，保留、不烧录或冒充最终本轮候选。
构建/主机输入快照、工具重放、精确命令及证据索引在`first-margin-sweep-evidence-20261104-r1`。

`stack-first2-node1-20261104-r2/audit.json`：所选OPEN驻留2720B、construction2880B，
观察器入口32B、任务报告入口240B；与该路径同时驻留的ROM/分发/异常仍未全界定。
音频组件SRAM输入123052B/RW123038B（新增原值快照64B），非SRAM代码/RO143440B；
不含厂商整个栈、对齐、堆、Host任务栈及Controller EM。未将入口数机械加成系统峰值。
后续实际Host水位单独报告；8KiB/峰≤7KiB只是阶段余量门槛。

## 首轮原值发现：SED+91不能按安装不变量校验

cf44e9c2的first2首轮`control-first2-g305-20261104-r1`：raw env group80/event28/
first15、G/T预约28/32、env NSE1、SED100=28、SED156低9位15、SED98=0x1101、
SED62低13位1都匹配；**SED+91在两端末次快照均为0**。首版工具要求它仍为1，因此
`first2-original-timing-result.json`的register_pair_pass=false，唯一false检查是
raw_timing_matches。原报告、原UART和原control FAIL全部保留，不覆盖或改写。

独立核查本机原库对象`abi-secure-rx-layout-20261103-r1/evt_task_gle_iob.c.obj.asm`：
`evt_task_gle_iob_init_link_param+0x14..0x38`从group/event计算n，将同一n写入
SED98低字节、SED62低13位、SED91和env346（+0x34明确sb至91）。
`evt_task_gle_iob_event_start_config_sed+0x48..0x58`在每次事件重新从env346装入
SED62；这条函数没有重新写SED91。结合两端实际末期值，**初始化等式不等于运行期
不变量**。这些证据没有识别SED91的确切硬件含义或改写阶段，不能命名剩余次数/超时；
更不能将它作为组NSE已变为0的证明。其他IMB函数的同偏移写0不是IOB的直接证据。

工具契约据此作明确收窄：NSE一致性仍由env346、SED62及已核实的安装守卫检查；
SED91仅验证原始u8、保留实际数值，并输出`timing_uninterpreted_fields=['sed91']`。
它不再提供运行期NSE相等的证明；没有将0伪造为1，也没有放宽其余时隙/代次/角色/
normal-child检查。原生安装matches()和运行PHY判定未修改，PCM/空口/资源总验收未修改。
新增模型模拟安装后SED91改变，观察器必须如实保留；解析测试覆盖0/255保留、负数/
256拒绝，其余字段错配仍拒绝。软件与硬件结果分别记录，不能仅凭修正解析判整体验收。

## 15/13槽两板回调及角色交换

固件来源cf44e9c2软件快照，两镜像及SHA见前节；观察解释纠正a6a6b8ab。
先确认无运行实验，再授权刷写，四次reset/flash exit0；换角色只交换同两份镜像，未重建。
原始目录（前缀artifacts/ws63-audio/）：

| 完整采集 | 物理G/T | 正式回调G/T | 有效消费G/T | 补零G/T | 原生RX错误G/T |
|---|---|---|---|---|---|
| control-first2-g305-20261104-r1，45.144231s | 305/301 | 300/299 | 294/297 | 0/1 | 1/2 |
| control-first2-g301-20261104-r1，45.172026s | 301/305 | 298/300 | 292/297 | 2/0 | 2/0 |

每轮仅请求**3s、48kHz/24bit/mono、1440B/10ms双向**，60ms缓存；45s是包含停机的
完整观察，不算45s持续源。四端正常END fault0、公开拒绝/跳过0；正式内容错误、重复、
乱序、公开溢出均0。独立校验每端前4帧24bit CRC witness匹配，不是全部载荷外部捕获。
总接收数不直接除以源生命周期计数伪造稳态交付率，补零不算有效PCM消费。

正式回调与消费差额分别6/2、6/3，均由cancel_after解释，expire_before/after和最终
公开used0。G的ingress分别301/299=正式300/298+停止状态拒绝1；服务STOP丢3。
原生RX错误和停止边界丢弃各自保留，不互相抵消。各端分层守恒工具检查true。
首轮G/T TX接受=装载=退休=Host取回300/305，交换后300/304；四端free2、queued/
inflight/done0。公共TX/RX池0、原生RX used0、终止后的TXPD/buffers0；T TERM得到ACK，
G收到TERM，父/子正常退休。全部TX仍UNCONFIRMED，不用对端收到内容替它伪报空口成功。

独立观察首轮`first2-runtime-byte-result.json`、交换`first2-timing-result.json`均核对
确切wire、PSK/同步字、发布投影/lead、正常child、正式1440格式及4CRC/端；窄观察true。
raw group80/event28/first15、G/T预约28/32、NSE1一致；SED91=0仍列uninterpreted。
首轮误认为SED91不变的原始解析FAIL、两轮原`control-result.json` unsupported/FAIL及
campaign exit1全部保留；a6a6b8ab收窄解释不提升任何PCM/SERVICE/AUTO或M4/M5总结果。

Host首轮两端峰3192/8192B、交换G3220/T3192，overflow0；记录phase0..6及8，未覆盖
异常/恢复7/9。native有界callback采样最大首轮293/299us、交换314/297us，采样策略
不完整；不是实际airtime/硬实时上界，也不能据最大采样反推通用安全余量。
本地RX→消费最大60775/61764us、60928/61165us，所有消费仍unverified；无跨端校准或
外部LA，不能判30ms/20ms目标通过。

本阶段结论：15/13的两种物理G/T映射可完成上述有限正常协议/正式PCM/停止回收短测，
17槽并非这些短测的必需固定常量；不能证明15最小、长期稳定、全信道抗扰或双SDU。
不同轮次map/anchor/RF条件保留，不将比较当完全受控因果实验。下一步14/13对照；
多SDU/组顺序安全计数/flush/供给、A/R服务时间执行、实际业务planner/运行切换、
30ms/99.9%、故障恢复/安全/SLE/长测及M0～M5仍未完成。证据索引
`first2-hardware-evidence-20261104-r1/`，不因本节关闭goal或变更能力声明。

## 14/13槽的下一档判别与角色交换

不改源码、PCM内容、PHY、MIC、60ms缓存或正式验收器，仅同一已提交构建入口选择
`--pcm-1440-first-margin-ticks 1`。两端SDK分别`build-first1-node1-20261104-r1`及
node2；441/441与387/387清单哈希通过，428份输入源码逐份与cf44e9c2提交完全相同。
signed SHA256：node1 `f5591ca8cefdcc1cd193c201da54a66c2233e10b3f1b66e55fc7894da441d72f`，
node2 `683045f2c101ed435c7fd3700e69411f8017a07ff50a5c91157a2a8be638056b`。
此后a6a6b8ab只改模型/离线解释，不改变固件。四次reset/flash exit0，第二轮换同镜像角色。

| 完整采集，前缀artifacts/ws63-audio | 物理G/T | 正式回调G/T | 有效消费G/T | 补零G/T | 原生RX错误G/T |
|---|---|---|---|---|---|
| control-first1-g301-20261104-r1，45.192754s | 301/305 | 300/300 | 293/298 | 2/0 | 2/0 |
| control-first1-g305-20261104-r1，45.177193s | 305/301 | 300/297 | 294/294 | 1/3 | 2/4 |

仍是每轮请求3s、1440B/10ms/48k24mono双向中间诊断，实际group80/event27/first14，
G/T预约27/31、NSE1；不是最终stereo5ms或45s持续传输。正常child/发布、wire及上述
raw字段全部核对一致；SED91均为0、继续标未知。每端4帧24bit CRC witness匹配；
固件正式任务逐帧校验内容错误0、重复/乱序/公开溢出0，源公开拒绝/跳过0。
第一轮TX接受/装载/安全退休/Host取回300/307；交换300/305，各端free2和queued/
inflight/done0。正式回调→消费7/2与6/3，全部由cancel_after解释；G的公开ingress
均301=正式300+停止状态拒绝1、service STOP均3。其余观察池/TXPD/buffers0，
TERM/ACK和父子正常退休；各端分层守恒true。不是1000轮软件启停或异常资源证明。

两轮原control unsupported/FAIL与campaign exit1保留，独立`first1-timing-result.json`
只给窄观察true；TX全部UNCONFIRMED。不能用收到内容改TX结果，也不以补零替成功。
Host峰首轮3316/3192、交换3192/3192（8192B容量、overflow0）；phase0..6及8，
未覆盖异常/恢复7/9。采样native callback最大315/299us及303/302us，采样不完整；
不将它命名为每机会可用服务上界。未校准本地RX→消费最大70942/62558us及
61217/60687us；70.9ms异常较大值如实保留，不删除样本、改缓存或算跨端30ms通过。

静态`stack-first1-node1-20261104-r1`：所选OPEN2720/构造2880B，组件SRAM123052B、
RW123038B、非SRAM代码/RO143438B。所有原静态审计未知/ROM/上下文及分账边界保留。
原始固件/日志、源提交、精确命令、独立结果和文档快照索引：
`first1-hardware-evidence-20261104-r1/`。本轮完成后已安装G305=node1、T301=node2
上述first1镜像，协议和PCM已正常停止；没有进行外设/LA/模拟音频测量。

该结果缩小了旧“只要event30足够”假设：当前14/13的有限正常短测也可行，但仍不能
宣称14是通用/最小安全值。旧13/13与13/17失败、17/13及17/17对照全部保留，
不同轮次RF/map/anchor未受控；短测不填AUDIO_PROOF_SERVICE或开放AUTO。
下一工程出口是**两个SDU/组的顺序载荷与39bit安全计数、flush/credit/有界供给，
标准收集/交付时刻执行，及同一预算接真实业务planner/协商切换**。
两机会几何可放入当前父窗口只是必要条件；仍须实际父资源复核、正常协议生效与回读、
校准时延、持续业务、失败回退和资源隔离。原30ms/99.9%/恢复/安全/SLE/长测与
M0～M5门槛不变，goal ACTIVE。
