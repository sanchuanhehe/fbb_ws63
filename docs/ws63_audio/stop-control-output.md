# 普通320B双周期控制输出对照

## 2026-11-14 实板接续：ac851335，八组重复/交换角色

本节是最新实板结果；下文“尚未烧录”为当时的软件快照，保留不改写。源码/工具提交
ac851335933972967e18499d88ebe6fae484d0ac；四份镜像仍为下表report-contract候选哈希。
先只读核对真实主机无活动WS63实验，再依据8970正常退休的独立资源/EEQ/父链关闭
证据启动新实验；原8970 ON的strict boundary/map=false和总FAIL未重写。依据保存在
report-contract-preflash-boundary-20261114-r1.json。只操作授权两板应用分区及nRESET。

顺序先OFF→ON，交换G/T后OFF→ON；再按相反顺序ON→OFF复测两角色。每一轮均先
确认正常退休才进入下一轮，不在失败后强制清零。缓存60ms、PCM320B/10ms、r1/准入、
两credit、PHY/时隙及核心STOP策略与软件里程碑相同，无同时调参。

| control-report-contract-…（均20261114） | 源生成 | 正式回调/消费 | STOP尾帧消费/合格尾帧 | 补零 | native RX错误 |
|---|---:|---:|---:|---:|---:|
| off-g301-r1 | 415 | 404/404 | 19/19 | 0 | 0 |
| on-g301-r1 | 407 | 399/399 | 20/20 | 0 | 0 |
| off-g305-r1 | 407 | 397/397 | 18/18 | 0 | 0 |
| on-g305-r1 | 405 | 397/397 | 20/20 | 0 | 0 |
| on-g305-r2 | 405 | 397/397 | 20/20 | 0 | 0 |
| off-g305-r2 | 415 | 404/404 | 19/19 | 0 | 0 |
| on-g301-r2 | 404 | 395/395 | 20/20 | 1 | 1 |
| off-g301-r2 | 415 | 404/404 | 19/19 | 0 | 0 |

表中尾帧为正常DRAIN接受时已正式交付且尚未消费的合格集合，并非所有远端在途数据。
实际目录格式例如control-report-contract-on-g301-20261114-r2，完整名称见summary。
32段源的实际首末生成跨度989364～1069808us；45s为每轮完整观察窗口，不是源运行
时长。源生成3273、正式3197之间不能直接按76帧无线丢包结案：两端START/STOP边界
不是共同最后序号/时刻，需按同一代次/方向/SDU和准入窗口继续对账。本阶段无99.9%
稳态、1h/24h或校准端到端时延结论。

实际已验证范围：

- 8/8完整first/live-map、reservation、安装readback和EEQ观察通过。每板两次START
  复用同一native生命周期；首次STOP保留关联并再次START，最后RELEASE解除关联。
  32个本地STOP尾部记录合计155个合格尾帧全消费，取消/过期0；最终公开池/原生队列
  和EEQ引用归零，credit=2；3273个TX均安全收集，空口仍UNCONFIRMED。
- 正式3197帧内容/应用重复/乱序错误0，消费3197，公开RX溢出/准入迟到拒绝0。
  各流正式交付前后取消/过期计数0；服务停止后的复制丢弃仍按原组件记录分报。
  这些是本次短测计数，不能从“消费=交付”推导所有源帧已到达。
- 4/4 ON完整journal2及源/manifest report3通过，无dropped/invalid/clock_errors/
  saturated。每板PEER_CACHE_RETIRED恰好一次；未靠重复打印或新媒体池维持工作。
  4/4 OFF仍使用原report2。观察到的Host水位3384～3556/8192，非全路径栈上界。
- 所有原control总判据继续FAIL（含TX未知和旧单周期/诊断顺序检查）。这次仅独立
  确认控制日志契约及STOP/资源子项，不修改原判据，不将整轮或M0～M5写成PASS。

新增未结案质量事件：on-g301-r2的23121301第一段补零1次；该板native错误1个，
RX_ERROR_ROW n=22、event=scheduled=21，raw status=32897(0x8081)，masked signature
=32769(0x8001)，DONE已置位。未确认位语义，不能命名CRC/MIC/flush。本轮没有逐次
补零记录，不能证明这两个计数一一对应，继续保持UNKNOWN；不得将补零计入3197有效
消费。原T301历史1个尾帧过期FAIL保留：新OFF和ON都未重现，不能据此证明打印是唯一
根因或宣布调度已完全修复。故障CANCEL/超时/慢sink/断链/远端复位、完整恢复、安全、
普通SLE、真实更新安装/AUTO、通用发现及长测继续未完成，默认开关没有晋升。
本fixture仍将node1业务发起者映射到G；本次交换板号不替代应用client/server与G/T
独立映射、单向组合或由T主动发起STOP的验收。

原始固件、UART、reset/flash命令、manifest、四类独立报告及32份重放均在原capture
目录；汇总/逐板源时刻/尾帧/资源/错误在report-contract-hardware-20261114-r1/summary.json。
该目录index.json独立核验393文件，release-binding.json在提交后绑定文档提交与代码
ac851335；源/四SDK/430与431模型/864工具证据继续指向report-contract-evidence-20261114-r1。
复现工具仍是README内build_audio、serial_flash、control_campaign和四个独立evidence
入口；精确argv保存在receipt/campaign，原始driver随采集保留，不新增重复正式工具。

## 2026-11-14 接续：退休报告契约3（尚未烧录新候选）

范围契约已由16b2c50dd提交，goal仍ACTIVE。8970b694的两个G301/T305对照已终态，
不能再按下文旧快照的“尚无硬件结果”理解。45s为采集窗口，每板源为两段约1s：

| 8970原轮次 | 正式回调/实际消费 | STOP尾帧 | 原严格观察/总结果 |
|---|---:|---:|---|
| control-baseline-journal-off-g301-20261114-r1 | 404/404，内容/重复错误0 | 18/18消费，取消/过期0 | map/EEQ/资源/tail观察通过，原control总FAIL保留 |
| control-baseline-journal-on-g301-20261114-r1 | 396/396，内容/重复错误0 | 20/20消费，取消/过期0 | 各板资源/EEQ/tail子项通过，完整观察及原control总FAIL |

OFF416、ON404个TX安全退休，均仍UNCONFIRMED；两次有限实验的补零计数为0，不能据此
证明无线可靠率、持续供给、尾帧根因或M5。原本轮native错误/UNKNOWN仍独立保留。
原ON严格失败直接原因：retired_report v2要求EVENT RELEASE文本先于REPORT_CAPTURE。
G301快照5049452us先输出，真正复制的RELEASE EVENT延迟到断链后输出；T305同样。
首次事件身份/实际map相等的子项不能替代完整观察门禁，原receipt boundary/map/tail
仍false。不得将这轮解释成v3通过。另有stage10因逐批journal返回BUSY而重复输出
PEER_CACHE_RETIRED；它与v2输出契约冲突是两个问题。

最小修订只涉及观察语义，不改协议：

- 新构建仅BASELINE_JOURNAL声明retired_report_version=3；默认OFF仍2，COLD路径不改。
  CAPTURE、EMIT_BEGIN/END、RETIRED_DETAIL_SCOPE的源端版本与manifest一致。
- v3仍要求原父代次/child/role/handle/installation、map结果、父退休、资源/队列静止，
  不删除native/live-map/span/readback或EEQ检查。使用完整journal2的复制元数据证明
  唯一最终RELEASE的类型/结果/状态/代次和复制时刻<=快照时刻，全部记录均不晚于快照。
  journal渲染必须在实际CONNECTION down及PCM_CONFIG_CLOSE之后、所有重型报告之前。
  缺失/重复/错代次/时钟异常/溢出/热输出均失败；不得按UART位置当回调发生时刻。
- parent-only journal审计不伪造START窗口/handler或PCM成功；实际两段源、正式回调、
  STOP/尾帧仍由原cycle/tail观察器独立验收。v1/v2检查和旧结果完整保留。
- PEER_CACHE_RETIRED仅在成功检查后按parent generation打印一次；每次stage10重入
  仍复核catalog/properties退休，不缓存运行状态或代替资源完成。新增4B Host所有标记。
- 不改PCM载荷、核心STOP策略、绝对播放轴、r1/2ms、60ms、credit或空口参数；不扩大
  任何媒体池。不把“修复报告”写成“尾帧调度根因修复”。

新软件/旧结果重放证据：artifacts/ws63-audio/report-contract-software-20261114-r1/；
原始OFF/ON receipt、固件和UART保持原路径。新SDK保存于report-contract-builds-20261114-r1/。
本节为待实板验证契约，完成构建后记录最终哈希和结果；不自动推进或重写旧失败。

本候选软件验证完成：430/430默认池、431/431 1440池ASan+UBSan；864工具测试；
四份SDK exit0，335组件输入均与两个主机快照相同。两ON ELF的14项实际调用边全部
通过，原parent-retired检查仍在。选定OPEN前沿2816B不变（非完整栈峰值上界）；
OFF/ON音频SRAM输入段105606/107990B，比8970各增4B一次性输出标记。

| 新候选构建 | 签名镜像SHA256 | 退休报告声明 |
|---|---|---:|
| build-report-contract-off-node1-20261114-r1 | 1394a7eb7663f20646df5a212676535a3d42f0978f1437893e1d3efd858865f1 | 2 |
| build-report-contract-off-node2-20261114-r1 | ff2a2ec3374a951ca3a237edae01663908e0bc48fba8c2fb5cdd2fe7ec22b0de | 2 |
| build-report-contract-on-node1-20261114-r1 | fe9e016e1b150cffc2fbf33efcdb3d893990cc4f7b30d43bdff413b3f5046e0d | 3 |
| build-report-contract-on-node2-20261114-r1 | 2e369520ddd1e6585dfac96398e971d3b8df75302425ae21e2c859175437c008 | 3 |

8970 OFF/ON的map与tail共四份JSON逐字段重放一致，ON的v2失败继续存在；更早6857的
两角色tail重放也不变（T301过期FAIL保留）。初次名为pool1440-r1的额外模型命令漏了
--pool-1440，实际仍是640池430项；原metadata/log保留，不计1440验证。r2显式加开关
后431项才是1440池证据。新候选未烧录；角色交换、输出后实际资源边界及尾帧调度
根因仍待实板接续，不能由本软件里程碑结案。软件索引/提交绑定见
report-contract-evidence-20261114-r1/index.json及release-binding.json。

2026-11-14，接续b217ca30，当前goal仍ACTIVE。不是M0～M5或STOP根因结案。

## 问题与证据

6857f38c / `control-stop-tail-restart-g305-20261113-r1`的T301首段正式交付100、
消费99，STOP尾帧3个消费2个、过期1个。最后成功消费原due7119616us，返回7119885us，
尾部完成7139857us。原绝对播放机会被错过后的丢弃已证，等待来源仍未知。

当前默认代码在`audio_service_session_method/channel_poll/channel_remote/remote_result`
的START/STOP路径同步调用osal_printk及逐字节bytes()；该失败UART保留MEDIA_REQUEST/
REPLY实际经过的记录。不能从日志行位置推导精确阻塞时间，亦不能套用历史参数报文的
17ms墙钟值。已有`ws63_control_journal`解决另一加密timed-restart实验的控制输出，
但其原COLD_CONTROL开关改变报告路径且依赖不同无线/时间配置，不能直接冒充本基线对照。

## 实现：默认OFF，复用固定池

新增`--pcm-baseline-journal`（manifest typed `pcm_baseline_journal_version=1`），
只支持普通320B/10ms、60ms、1s×2 `--pcm-restart`；拒绝secure、timed、20ms、1440、
重配置、恢复及显式duration混合。CMake也检查核心不兼容项。它不启用COLD_CONTROL、
不生成timed START handler、未引入新媒体队列/任务或更改credit。

- 复用原48×48B任务所有的控制journal，复制真实START/STOP调用/响应、异步完成事件、
  栈phase采样。无应用回调/协议重放；观察失败或满池只记invalid/dropped，不回退热打印，
  不改变请求/响应的协议结果。时刻为本板复制发生时刻，非UART接收时刻或WCET。
- 原COLD_CONTROL、其handler及报告版本不改。本对照保留正常retired_report_version=2。
  从reports_flush提取无副作用的`audio_service_session_reports_ready()`，原身份、队列、
  native/SSAP及**父连接退休**检查原样保留；flush仍再次调用同一门禁。
- endpoint只在正常完成、media静止、timer静止及上述门禁通过后，先分批输出journal，
  再走原parent-retired map/ledger/公开报告出口。每次最多一个header/一个record对/END，
  普通Host仍能推进。未允许在STOPPING、仅native TX安静或仅公开RELEASE时输出。
- 原SERVICE_* / EVENT / HOST_STACK_PHASE文本在CONTROL_RECORD元数据后延迟渲染，
  captured_us与顺序保留；输出先后不当真实回调发生时刻。48条不足即观测失败。
- STOP尾帧策略、绝对播放轴、r1/2ms、缓存、空口时隙/PHY、载荷、credit及原native代码不改。

## 已完成软件验证，尚无本候选硬件结果

最终默认430/430、1440池431/431 ASan+UBSan，860工具测试通过，335项组件输入与四份
SDK全部匹配。新模型复用真实endpoint/core/session，验证两次START/STOP尾帧和任务回调，
本地release但父未退休时禁止输出、逐批推进，以及观察器永久RESOURCE失败也不改变真实
服务结果或回退START/STOP热打印。原journal复制/溢出/时钟/错误上下文模型继续通过。
原两角色restart tail JSON重放逐字段不变（G305/T301的真实过期继续FAIL）。

| 同源构建 | 签名镜像SHA256 | 音频SRAM输入段B | 选定OPEN前沿B |
|---|---|---:|---:|
| OFF node1 | 3699da1bbe5a6652abf29bf66a18f215f5d9aea852acb2eeb22dea9a43195813 | 105602 | 2816 |
| OFF node2 | 1e33f2b7bb2fe15ee4c2632e6b0f74dfd1e9afc3f0f7ab0a91461481fd1f5168 | 105602 | 2816 |
| ON node1 | 147f0255d42ffab73bd92b57ee678c8aa050a01a52cfd4c789f49428142d3a0d | 107986 | 2816 |
| ON node2 | 7502b766b2a1811b45c9b32221278a65c03b5dfafa6fda29173970290222c6f7 | 107986 | 2816 |

ON增加2384B SRAM输入段，主要是复用的观察journal；不是扩PCM池或全RAM预算。
OPEN2816B是选定调用前沿，不含所有间接调用、ROM、IRQ/上下文，不是全栈峰值保证。
两ON ELF的14项真实调用边审计通过，包括wire复制和父退休门禁。四份构建exit0。
原始软件/构建/栈/工具及旧结果重放：`artifacts/ws63-audio/baseline-journal-software-20261114-r1/`
的review.json/summary-r2.json；汇总索引在`baseline-journal-evidence-20261114-r1/index.json`。
软件提交号由该目录release-binding.json在提交后绑定，原manifest的dirty来源不改写。
第一次新工具测试误把合法bool True当非法输入导致断言失败，r1原日志保留；r2 860项通过。
软件review原驱动所有检查完成并写JSON后，仅最终控制台打印用了错误key而退出1；
summary-r2读取原完成数据核验，原驱动和异常保留，不重复构建或改写为exit0。

复现构建（只构建，不访问设备；用全新输出名）：

```sh
python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db --service-properties \
  --service-config --service-channel --pcm-session --startup-policy ready-gate \
  --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart --pcm-baseline-journal
```

node2只改control-node；OFF去掉最后开关。主机仍用test_host.py NEW --sanitize
--temporary-build（另加--pool-1440）。精确argv、源码、ELF/map、签名固件、原始输出均保留。

## 硬件判别顺序

只在已证正常资源退休边界烧录授权两板。使用同HEAD OFF/ON、交替及交换角色，先各一轮，
保留每次失败；观察窗口45s不当实际源持续时间（每端两段约1s，按CYCLE_SOURCE实测）。
每轮分别审首8/live-map/span/readback、EEQ、正常线上START/STOP及同一native通道、
STOP尾帧消费/取消/过期、正式PCM内容、补零/UNKNOWN、TX安全退休/credit/最终RELEASE。
基线journal还必须typed metadata、完整记录/无溢出、原顺序及最终退休输出通过；不伪造
timed START handler，也不以日志观察替代正式PCM回调。原control verdict与旧FAIL全保留。

若尾帧缺口减少，仅支持该局部调度风险消除，有限短测不能证明根因唯一或M5通过；若仍
过期，继续补同板timer触发、Host入口、native/session/core/sink阶段的有界关联。不得移动
播放轴、增加缓存/credit或放宽tail验收来通过。CANCEL/超时/断链/复位、安全、自动恢复、
普通SLE、AUTO实际安装、外部校准时延及长测继续未完成。标准广播D1～D3保持后续工作包。

## 2026-12-16　加密 GFSK2M AC1 从端的单次 STOP

这是方格互通等待在役验算接口期间的双 WS63 支线。该组使用单流
opaque 320 B，不代替周期 BODY、4 MHz、跨芯片互通或 MIC 验算。

**原失败。** 参见 hi3372-interop.md 的 AC1 同芯片记录，固件
`eed15ad96`，G301／T305。T 的 seq=110 已正式交付，原计划播放
7581056 µs，前一次 sink 为 7577171 µs。相对下一游标门槛
7591056 µs，请求读钟 −141、受理 −118、poll −90、决策 +82 µs。
尾部 5 帧消费 4、过期 1，保持原失败。没有到达 100 ms 排空超时。
原 ELF 0x26a85c 和 0x26aeca 起的两段共调用 14 次打印。两行
156 B 在 115200 8N1 约占线 13.542 ms。HSO、UART FIFO 和可能
跨轮的回复使占线时间不能代替任务阻塞时间。详见
`artifacts/ws63-audio/gfsk2m-stop-20261216/checks/review.json`。

**受控改动。** T 的 SERVICE_MEDIA_REQUEST 和 SERVICE_MEDIA_REPLY
只在 STOP 时各保存一条。沿用固定池、原方法入口、SSAP 响应已接受点和
TCXO 时钟。原 START、RELEASE、栈采样和完成事件照常输出。两条记录只在
父连接退休且媒体、SSAP 和定时器静止后分批输出。记录错误或容量不足
不回退到活动流打印，不改变协议执行。V2 的原始日志顺序、旧判据和
原始失败另存。新增对照要求请求不晚于 STOP 受理，回复严格早于 STOP
完成，确认同一 parent、代次、方法和连续 epoch 2/3/4、原请求及回复
字节。缺少证据即不能确认服务顺序。另查尾帧过期，不把记录通过算作消费。

**冻结一次，不重试。** G301 复用上述实装原包，T305 在原构建参数追加
`--pcm-gfsk2m-stop-journal`，两板核对应用区 `[0x230000,0x3e5000)`。
仅改写 T 的必要应用扇区。两端均须在退出且无持有者的边界。正常协商、
重新配对、加密、MIC、2 MHz GFSK、13+13 tick、320 B/10 ms、60 ms
接收目标、2 ms 本地门槛、双额度与原判据不动。每端单段标称 1000 ms，
以本次源首末计时为准，观察 60 s。要求本轮先核对双向内容、消费、
尾帧、原生状态、停止、释放及资源，再与原 A 轮分别比较。任一板异常
就保留失败并核实退场，不重启掩盖。单轮即使未复现也不能证明打印是
唯一原因。方格、309 和 E310 均不参与。

**主机。** 复现脚本在上述目录的 host/host.sh、checks/tools.sh。
Clang 地址、未定义行为和泄漏检查两池分别通过 1842、1844 项，
293 项工具测试通过。gfsk2m-first-20261216/replay.sh 对照旧 AES 与
AC1 的默认及首帧报告均字节相同。构建和硬件另记。

### 2026-12-16　T305 两条 STOP 日志移出活动期的单次结果

**严格判据仍失败。** 方格与 309 未再启动，RF 与独立 MIC 验算均新增 0。
双 WS63 的本地尾帧过期在本轮没有复现。该结果不能证明打印是唯一原因，
也未把该诊断开关转为默认。两个窗口都走受保护的原生 opaque 数据路径，
没有验证标准周期 BODY 的线上字段。

| 轮次、方向 | 生成首末跨度 µs | 生成 / 正式有效 / 实际消费 | 接收方 STOP 时待播 / 消费 / 过期 |
|---|---:|---:|---:|
| A　301 → 305 | 989702 | 100 / 100 / 99 | 5 / 4 / 1 |
| A　305 → 301 | 999320 | 101 / 98 / 98 | 6 / 6 / 0 |
| B　301 → 305 | 989964 | 100 / 100 / 100 | 6 / 6 / 0 |
| B　305 → 301 | 989458 | 100 / 97 / 97 | 6 / 6 / 0 |

**B 板端。** 单次 60.111096 s 观察，每端只开一段标称 1 s 的源。接收方
T 的请求、受理、TX 退休、回复复制分别为 7523079、7523946、7526187、
7525978 µs，最后计划播放 7571599，实际 7572897，尾部排空 7572935，
STOP 完成 7572951，RELEASE 完成 7661018。均取同一板本地时钟。两条
epoch 3 记录在父链退出后才输出，无溢出。G、T 的本地 STOP 观察均通过，
尾部最大迟执行 2339、2706 µs。没有据此评定跨端时延。未测同通道再启动。

G、T 依次出现 op4 READY 和 op5 退出，各收到 127 个含空帧的描述符，
错误、缺 DONE 为 0。两向首个 320 B 均逐字节符合预设数字斜坡，源 TX、
对端原生输入和回调样本各自关联到 14、17。全段正式内容错误、重复、
乱序、补零、已交付后取消及过期均为 0。T → G 有 100 个提交，
G 的接收入口释放 100、阻止复制 2、复制 98、服务已停 1、正式回调 97。
这些是同轮分层计数，未逐包归因。每端 100 笔 TX 全部安全退休，均为
UNCONFIRMED，free 和 credit 各回到 2。退出后 AP1 各 13 个资源字段
为 0，均已恢复运行。没有强制清空。

**保留失败。** G 的 97 帧不满足本对照最少 100 帧的原门槛。T 的 100 次
事件及 SED 身份均能对应，但 phase_in_group 为 0/100，checked_identity
仍失败。原 UART 顺序与新捕获时序判据分别保留。原控制和独立观察进程
均返回 1。A、B 均未据此证明持续交付、可靠率、时钟校准或独立 MIC。

**复现与身份。** 以下目录均相对于 artifacts/ws63-audio/。

- G 沿用 eed15ad96 的 build-gfsk2m-ac1-node1-20261216-r1，未改写。
  整区 SHA-256 为 aa0f70c112ef61c1e0445dfb3857041a79dbacf6c0341cbd0b21e4e6e0c75594。
- T 用 f73dbcb5a 的 build-gfsk2m-stop-node2-20261216-r1。SDK 链接成功，
  复核 11 条边、STOP 分支和 160 B 固定区。A、B 配置除 journal 版号和
  构建身份外一致。间隔提交还包含异常重入修订，正常路径未触发。
  ELF 为 2b796b98fd8653500217b8d7e000e8af07131df7eb171700c3cebad235e68b4c，
  FWPKG 为 bc24f5d9ed52f4ef54a08f706d0b46d58c357230c62589fa64e56ca1dbdc8a8f，
  签名镜像为 a23b7a9935170790e09b2bda35835e235b8e3a41f175970455e611b95a8356d7。
  仅写 [0x230000,0x3be000)，签名 1628544 B、扇区填充及至 0x3e5000 前
  未改尾区全部逐字节核对。整区 SHA-256 为
  598fc938d9229b4cbd1d10220e9d2589b368d9dd72c9768123bed8fb9953a201。
- control-gfsk2m-stop-g301-20261216-r1 保存 UART、原判据及采集工具。
  155 文件的 SHA256SUMS 摘要为
  757aebe8f57c29a6db2f9c52fd127a6db90153bd46f077ea2d17df4db56b67a1。
- gfsk2m-stop-20261216 的 build/build.sh、build/plan.json、board/、
  analysis/ 保存命令、准入、写入回读、退场及独立对账。292 文件的
  SHA256SUMS 摘要为 fd1d548d65de1308001a2938f063c53130cab64fbcca1ac9bc2a0b3445628270。
  在 f73dbcb5a 仓库根目录运行
  `bash artifacts/ws63-audio/gfsk2m-stop-20261216/analysis/replay.sh`，
  只读重演 A 和 B，核对首个向量及旧结果。冻结计划
  f9442e930ad45a9d2a963a0ad16d716f148ad2e7498abb0bc8e00312e988ce23 已执行一次，
  不再运行写入或设备命令。
