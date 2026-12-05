2026-12-05 原生 SDU 领取后的调度观测交接

上一轮 G305 第二代 ticket 303 在 `6606749 µs` 完成适配层 SDU 领取，收集
截止为 `6606962 µs`。原 TX 记录器到 `6607623 µs` 才开始，`6607747 µs`
取得原生时钟观测。领取到观测的 998 µs 中，前 874 µs 未被原 TX 记录器
覆盖。v2 前缀到 `6606766 µs`，真实未覆盖空档为 857 µs，无法归为 CPU、
IRQ 或任务等待。源码该段包括定时 BODY 几何和方向约束校验，以及调度 hook 交接。

v3 使用同一个 hook 覆盖领取后校验，并在进入原定时提交时为同一票号分段。
一次时钟读取同时确定旧段结束和 TX 段开始。分段沿用 ISR、线程和票号检查，
已有外部 hook、异常时钟或未完成的 IRQ／任务切换不会获得连续标记。提前拒绝
沿原退场路径关闭自身记录。输出还是退休后、每流最多四条记录。该改动只影响
诊断构建，收集窗口、业务检查、队列及退休规则均沿用原值。

离线重放独立核对领取时间、两段相等的边界、原生时钟观测顺序和源身份。
继续支持历史 v1/v2 日志。保留 IRQ 和任务等待的重叠语义，未覆盖时间不归为 CPU。
1718 项 ASan／UBSan 主机测试和 1899 项工具测试通过，上一轮 v2 重放逐字段一致。
日志见 `artifacts/ws63-audio/source-timing-handoff-software-20261205/`。
核对零副作用拒绝、连续的两段时刻和两段 IRQ 统计后，仍需实板定位等待来源。

首次 SDK 试构建产生了签名镜像，随后在链接审计停止。原审计只接受注册函数
出现在 `ws63_irq_cost_end` 内。候选 ELF 将它移到同一个可达的共享终止函数。
沿旧、新两个实际 ELF 核对直接调用边和注册点后，更新审计识别该路径。
对应 51 项工具测试通过。首轮构建的失败日志及补充核查均保留。
两份后续候选已通过 SDK 链接审计。实板冻结检查另发现旧的配对策略仍只接纳
v1/v2，补齐了同版本 v3 的核验，继续拒绝混合版本及未定义版本。

`tools/ws63_audio/configs/pcm-source-timing-handoff.json` 冻结 G305/T301 一轮，
每板两段名义 3 秒、40 秒 UART 观察、应用区 230400 baud、零重试。
固件源提交为 `c34e28bc`，两份签名和配对配置在
`artifacts/ws63-audio/source-timing-handoff-sdk-20261205-r2/SDK-identity.json`。
Host 和 Controller 库的成员顺序及逐项内容与 v2 对照一致。

### 实板结果

按 `403f8ea6` 完成固定的一轮，原质量判据 **FAIL**，冻结读者重放一致。
每板两段源的实际首末帧跨度为 2.989630～3.010270 秒。1204 次公开接受对应
826 次底层安全退休（UNCONFIRMED）、377 次本地发送过期和 1 次 BUSY。
G305/T301 分别有 466/307 帧经应用回调交付并实际消费，共 417 次补零。
正式链路的错误内容、重复和 ISR 应用回调计数均为零。16 份 PCM 样本 CRC
独立重算一致。两板共消费 11 帧 STOP 尾帧。补零逐帧归因仍开放。

两板原始日志各有 8 条 v3 交接记录通过解析。第二段流选定的 8 个票号
逐一核对前段结束与后段开始时间完全相同，领取到交接耗时 70～77 µs。
其中 7 个票号从交接到时钟观测为 165～181 µs，G305 的 ticket 304 为
794 µs。这批采样未重现上轮的领取后长空档。

对于 ticket 304，本板时钟观测为 `6536694 µs`，原收集截止为
`6537024 µs`，选择完成为 `6537702 µs`。IRQ47 的实测区间
`6536804～6537369 µs` 覆盖截止，持续 565 µs，实际 HW dispatch
身份为 `dts_osal_gle_isr`。同次 IRQ 的 EM 队头是已就绪类型 5，索引
从 14 前进到 15，回读的类型 5 回调指向 `evt_prog_start_isr`。
该记录支持继续追踪这次事件开始和媒体节拍的相位关系。单个子回调的独占
耗时和其他票号的原因仍缺证据。

同票后段还记录了一个未保存端点的外层 IRQ。两次 IRQ 互不嵌套，总时长
934 µs，扣除已保存的 565 µs 后剩余 369 µs。后段在已保存 IRQ 结束后
只剩 362 µs，该另一次 IRQ 必在其前。由时钟观测到已保存 IRQ 开始只有
110 µs，可推得另一次 IRQ 有 259～369 µs 落在时钟观测前。它的中断号和
具体端点仍未知。以上为同板、同票号的有限对照，性能和时延门槛保持原值。

两个应用区均完整回读并与镜像和擦除尾部逐字节一致，SRAM、TCM、IRQ
分发表和退休任务核验通过。最终两板的 SSAP／LLCP／HCI 活动所有权已退休，
CPU 均恢复运行。本轮覆盖一个 G/T 映射。新增 RF CRC 包、同包关联和校准
时延测量均为零。普通 SLE 完整回归、异常恢复、换角、长测仍待验收。

证据在 `artifacts/ws63-audio/source-timing-handoff-hardware-20261205/`，包括
`selection-cutoff-evidence.json`、`irq-queue-23121305.json` 和实际回读。
实板索引核验 238 项，SHA-256 为
`5e3d0a38a4fdbad146bf57de607d9b03c11c7d9435c87072247d671a66ef927f`。
软件和 SDK 索引核验 3459 项，SHA-256 为
`206b7170461b824fe347d3e345d23de430fbe20740e490dec0b2f0a692743552`。

```sh
out=artifacts/ws63-audio/source-timing-handoff-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-handoff-replay.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-source-timing-handoff-g305-20261205 \
  --output /tmp/ws63-handoff-distribution.json --budget-partition --preclaim --replay-current
```

2026-12-05 Host 领取复用已核实的源周期位置

上一轮 G305 第二代 ticket 303 的同板记录显示，Host 领取到 flush 入口
用时 1122 µs。该帧随后在 core dispatch 到读取源时刻之间过窗，IRQ47
的运行区间覆盖截止点。对 Host 前段的独立检查发现，旧 ELF 在
`source_owner_account()` 分别调用 `__wrap___udivdi3` 校验源周期编号和
`__wrap___umoddi3` 统计相位。这两次调用位于进入 flush 前。现有记录
无法将该帧过窗归因到整数计算。

Host 使用生产者记录的周期编号与周期长度算出首时刻，校验领取时间
落在该周期的半开区间，并与记录的绝对计划时刻核对。相位统计复用同一差值。
提交、协商、原生收集截止和安全退休沿用原入口。周期不匹配仍保留诊断记录，
已进入公开池的副本仍由原所有者处理。

入口 `app/audio_pcm_endpoint.c` 中的 `source_owner_account()` 使用以下主机
用例。覆盖周期首微秒、末微秒、提前一微秒、下一周期首微秒和错误计划时刻。
33 项定向用例及全部 1718 项 ASan／UBSan 用例通过，日志见
`artifacts/ws63-audio/source-owner-slot-software-20261205/`。实时时钟、
控制器和线程交错使用夹具，未测量硬件时延。

```sh
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build \
  -R 'source_owner_absolute_window|source_owner_actual_relay|host_claim' --output-on-failure
```

`0ede1993` 的两个签名 SDK 构建和 1899 项工具用例通过。两个新 ELF
中该函数均已移除这两次除法库调用。归档的组件文件逐份匹配该提交，
Host 和 Controller 库的成员内容及顺序与前轮一致。构建身份、固件哈希
和链接核查保存在 `artifacts/ws63-audio/source-owner-slot-sdk-20261205/`。

`tools/ws63_audio/configs/pcm-source-owner-slot.json` 固定 G305/T301 一轮，
每板两段名义 3 秒的源，40 秒为 UART 观察窗口。使用已验证的 230400 baud
应用区烧写，本轮零重试。以 `4e794821` 的同角色结果为对照。开始前两板的
新快照确认资源静止且 CPU 已恢复运行。实板结果按原质量门槛验收。

### 实板结果

冻结于 `c67c8925` 的一轮已完成，原质量判据为 **FAIL**，独立重放一致。
两端各有两段实际源，按本地首帧到末帧生成完成计时为 2.989973～3.020358 秒。
G305 和 T301 分别通过正式应用回调交付并消费 318 和 323 帧。16 份回调
样本的 PCM CRC 独立重算一致。内容错误、重复及 ISR 应用回调计数均为零。
550 次补零单独记账，尚无逐帧归因。

| 同角色对照 | 公开接受 | 本地 TX 过期 | TX 安全退休（UNCONFIRMED） | 正式交付且消费 | 补零 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `4e794821` | 1204 | 331 | 873 | 766 | 426 |
| `0ede1993` | 1205 | 471 | 734 | 641 | 550 |

G305 有 52 次周期准入迟到，G305/T301 分别有 3/21 次派发迟到。
T301 另有 1 次周期准入 `push_other`。两板共消费 11 帧 STOP 排空尾帧，
已回调帧的取消和过期均为零。两代同步通道的正常启停和最终释放有记录，
实际信道图观测及资源检查通过。所有退休的 TX 只具备 UNCONFIRMED 语义。

同角色两轮的 Host 到 flush 平均墙钟时间，G305 从 531 到 539 µs，
T301 从 662 到 718 µs。移除除法调用未带来可观察的墙钟收益，单轮
对照无法把交付下降归因于该改动。比如 G305 第二代 ticket 303 已在
截止前 213 µs 完成原生 SDU 领取，距下一次原生时钟观测经过 998 µs，
返回时已过窗 785 µs。该数值包括墙钟等待，现有样本无法分解完整来源。
保留现有窗口和原判据，后续按票号查原生时钟观测前的等待。

两板均保留本轮签名候选。分别回读应用区 1,765,376 B，签名镜像和擦除
尾部均逐字节一致，SRAM、TCM、IRQ 分发表及退休任务也通过核验。
最终 SSAP／LLCP／HCI 快照确认活动所有权已退休，CPU 均恢复运行。
本轮只覆盖 G305/T301，RF 解码包、同包关联、校准时延测量均为零。
换角、交付门槛、异常恢复、普通 SLE 回归和长测仍按 M0～M5 单独验收。

原始 UART、阶段记录和回读位于 `artifacts/ws63-audio/source-owner-slot-hardware-20261205/`
及其中冻结配置指向的采集目录。软件与构建索引核验 2305 项，SHA-256 为
`00489c506d981d355e7cda21893e27b0a31b8c3c531361d932d9f20e189c7475`。
实板索引核验 234 项，SHA-256 为
`590c2c264df82ddf0935aca6b1d93623e13f0f7746e1cec1c73062f0510dd167`。

```sh
out=artifacts/ws63-audio/source-owner-slot-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/source-owner-slot-replay.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-source-owner-slot-g305-20261205 \
  --output /tmp/source-owner-slot-distribution.json --budget-partition --preclaim --replay-current
```

2026-12-05 BODY 提交复用首片形状

IRQ47 的已知本地过窗与厂商队列派发细项仍分开。沿发送调用链检查时，
发现 BODY 到原生提交前，先为第一片计算 SDU 分片数，再用同一几何
重新计算第一片并生成适配头。现在用有片数上限的借用视图同时取得
合法分片数、首片数据范围、配置容量及标准三字节头。单片路径复用
该结果；双片路径仍独立取得下一片。片数超出 credit 上限时，在
原生容量查询、预留 lease 或复制数据前拒绝。没有新增 PCM 池、
改变协商格式、时钟、IRQ、截止点、安全或真实退休路径。

ASan／UBSan 主机用例 1708 项、工具 1899 项通过。结果覆盖单片、
双片、零长合法尾片、超过上限与输出不变。使用固定本机 Controller
的原厂 RV32 TXPD 指令和计数器，对 plain／secure 的定时 SDU
24 个用例逐字段比较前次基线，观测结果一致。复用的时钟、内存、
加密状态和控制输入仍为夹具，未用该结果评价跨板延迟或空口交付。

软件日志在 `artifacts/ws63-audio/body-first-view-software-20261205/`，
该目录的 `rv32-equivalence.json` 绑定新旧输入哈希；
`artifacts/ws63-audio/body-first-view-timed-rv32-20261205/` 保存
构建、原指令和用例输出。另有 32 个双片 RV32 用例通过，保存在
`artifacts/ws63-audio/body-first-view-pair-rv32-20261205/`。

源码 `4e794821` 的两份 SDK 签名和 ELF 核验通过。两个 ELF 的
`submit_periodic` 都移除一次独立形状计算，首片构造仍调用同一个
标准模型；后续视图与原生容量检查可达。厂商 Host、Controller
库成员保持一致。3590 项软件与构建索引匹配，SHA-256 为
`76d43ca8f9a072063b17cbdbbe815448c4fb63bb58344e222881cb93e103ce64`。
证据位于 `artifacts/ws63-audio/body-first-view-sdk-20261205/`。

`tools/ws63_audio/configs/pcm-body-first-view.json` 冻结同角色
G305/T301 一轮。对照为前一轮准入观察 v2；每端两段名义 3 秒源，
40 秒 UART 观察，零重试。写入范围为已备份的应用区
`[0x230000,0x3df000)`，保留原时隙、缓存、credit 和判据。
两份构建档案已用正式配对规则离线核验。硬件结果另记。

### 写入失败和设备恢复

冻结 `8d6f2d7c` 的试验在首块 301 的 460800 baud 应用烧写中停止。
YMODEM 在偏移 `0xCC000` 传输失败，烧写器内部降速后没有重新建立
SEBOOT 握手，退出码 1。305 没有烧写或复位，正式采集未启动，
新候选的受控 PCM、空口和校准时延轮次均为 0。原 `flash-failed`
终态和不追加试次规则保持。

301 的 AP1 只读全区快照为 1765376 字节。前 204 个 4 KiB 页与
新候选一致，后 227 页为擦除态；第一处差异恰好在 `0xCC000`。
失败原因尚不能区分串口、装载器或目标写入环境。失败读回 SHA-256
为 `8d0a92c6c1c73142982de7744c6e154384937663fb2f09b9ac16c5dfbd21493f`。
301 以单独流程用 230400 baud 返回上一版签名镜像。独立全区
`cmp` 与上一版完整读回一致，SHA-256 为
`0b8bebcc1a16be1f3c47ebf9927654b3a725e159c139f862ecf11f51b2b95f08`。
恢复后的 SRAM／TCM、分发表、TX／RX 及定时器资源检查通过，CPU 运行。
单次恢复成功不足以确定 460800 baud 失败的原因。本阶段只完成恢复，
未重试 PCM 试验，仍没有首片复用候选的实板性能数据。

原失败、失败后应用原件、页比较、恢复命令与独立全区读回均位于
`artifacts/ws63-audio/body-first-view-hardware-20261205/`。52 个文件
均通过索引校验，索引 SHA-256 为
`d08183e23d2e14019f808588a745d40735a4f87e7a18bbd92b5c36c98a684c3b`。

```sh
base=artifacts/ws63-audio/body-first-view-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
cmp "$base/recovery-runtime-301/application.bin" \
  artifacts/ws63-audio/sdu-receipt-window-hardware-20261204/runtime-code-02/23121301/application.bin
```

### 230400 baud 独立复测

`tools/ws63_audio/configs/pcm-body-first-view-230400.json` 绑定已验证的
恢复后 301 和原 305 烧写记录、原失败索引及同一对签名候选。
新实验先读取两端资源，只启动一次 G305/T301、每端两段名义 3 秒源、
40 秒 UART 观察。两端初始上传波特率均为 230400。应用范围、媒体
参数和原判据沿用，采集启动前遇到任何写入失败即停，无外部重试。
此次冻结未改变初次 460800 baud 的失败状态或原始记录。

两板在 230400 baud 初始速率下上传成功，固定采集完整结束。
四段实际源首末跨度为 2.989932～3.010281 秒，UART 为 40.201 秒。
两轮同映射的账目如下，原周期交付质量判据两轮均 FAIL。

| 本地计数 | 准入观察 v2 | 首片复用 |
| --- | ---: | ---: |
| 公开接受 | 1207 | 1204 |
| 正式交付并实际消费 | 666 | 766 |
| 发送过期，G305／T301 | 262／102 | 215／116 |
| 补零 | 525 | 426 |
| 接收 G305，周期准入迟到／周期派发迟到 | 82／6 | 68／22 |
| 接收 T301，周期准入迟到／周期派发迟到 | 0／70 | 0／5 |

T301 正式交付增加 115 帧，其中周期输入增加 50 帧，派发迟到
减少 65 帧。G305 的正式交付减少 15 帧。末代接收计数是父连接
累计值，比较脚本先对两代分账，再核对正式回调和消费合计。
这两次短测不足以将差额归因到单次形状计算。G305 无已保存 IRQ
或任务区间覆盖的接受样本中，选择完成到原生入口的墙钟由
144～147 µs 变为 151～155 µs，采样各为两条和三条。

两端各八份准入关闭记录完整。新一轮末代 G305／票号 303 从 core
派发到来源查询返回之间首次越过收集截止。已保存的 IRQ47 区间为
6666787～6667371 µs，原截止 6666927 µs 位于该区间，准入晚
824 µs。这个位置早于首片构造，IRQ 内子分发仍未知。

独立调用当前 C 源相位模型，固定上一轮实测协商 A=3125 µs 和
当前声明的 Host／时钟／接收余量，穷举 79 个小于 10 ms 的
125 µs R 档。在当前不重叠规则下，R=5125～6875 µs 得到相同的
最早点，早于事件 4625 µs，当前 R=6500 µs 已达到它。模型只
执行源相位谓词。下一真实改动应针对 Host 调度等待与已有接收
服务，而非仅增加 R。该证据在本轮目录 `source-window-model/`。

冻结 `e8046fbc`。独立复算的 16 个正式回调样本 CRC 匹配，正式
交付 245120 B，内容错误、重复和 ISR 应用回调均为 0。873 个 TX
结果为安全退休 UNCONFIRMED，331 个为本地发送过期。13 个 STOP
尾帧均实际消费，正常再次 START、最后 RELEASE、所有权与资源退休
通过。两端分别对 `[0x230000,0x3df000)` 做完整读回，签名内容、
擦除尾部和运行身份匹配。301/node2、305/node1 保留候选并运行。
本轮未进行空口抓包、跨端时延校准或长时验收。

原日志、签名映像标识、独立重放、周期阶段分账和退场见
`artifacts/ws63-audio/body-first-view-230400-hardware-20261205/`。
240 个索引项全部匹配，索引 SHA-256 为
`cd3fecc7b07ae44dc49d2c4be80f0c2430fdb0da626ca320c1f0985939f6c867`。
它引用而未改写原失败索引。实际受控媒体采集一轮，期间无重试。

```sh
base=artifacts/ws63-audio/body-first-view-230400-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-body-first-view-new.json --round 2
```

2026-12-04 观察完整 SDU 准入前的调度间隔

G305 末代票号 304 在更新复核退出后 746 µs 才到达完整 SDU 准入，
当时已过本地收集截止 591 µs。旧的 v1 调度观察在取到发送来源时
结束，既有 TX 开销观察又在准入之后开始。两段记录均没有覆盖这个
间隔；单条样本无法解释其他帧或空口缺失。

诊断开关 `--pcm-preclaim-irq` 现在输出 v2。复用原调度观察和
每代前四个已选源作业，原来源、鉴权及更新复核时间点独立保留。
定时 SDU 入口先正常读取完整准入时钟括号，再由同父连接、同代次、
同票号及同 Host 所有者关闭观察，后续 TX 可以继续独占原观察器。
提前拒绝和 flush／Host 退场只关闭观察，输出 `at_receipt=0`。
记录尺寸限制、媒体数据、准入和空口配置保持原样。

分析工具继续读历史 v1。v2 独立报告观察关闭与同票号准入之间的
间隔；最长 IRQ／任务离开区间跨过截止，仅在截止早于准入点时作为
证据。IRQ 和任务离开时长可能重叠，观察关闭也可能受抢占。该前缀
及其诊断开销不用于推断全量丢帧、纯 CPU 时间或最坏上界。

```sh
CCACHE_DISABLE=1 cmake --build /tmp/ws63-preclaim-trace-build --parallel 6
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build
python3 -m unittest discover -s tools/ws63_audio -p 'test_source_distribution_evidence.py'
```

源码 `28c022d7` 的 ASan／UBSan 主机 1708 项、工具 1898 项全部
通过，旧 v1 UART 独立重放保留原质量 FAIL。工具全量用系统 Python
和 SciPy，另读取本机 `sparklink-sim/src`。早先缺少模块的启动失败
保留在软件日志目录。两份 SDK 签名完成，所选 ELF 指令顺序核对为
原两个准入时钟、诊断关闭、原提交。厂商 Host／Controller
成员与算术候选一致。所选入口领取、flush、公开复制栈链仍为
880／464／496 B，未作全任务或中断峰值保证。证据位于
`artifacts/ws63-audio/sdu-receipt-window-software-20261204/` 与
`artifacts/ws63-audio/sdu-receipt-window-sdk-20261204/`。

`tools/ws63_audio/configs/pcm-sdu-receipt-window.json` 固定一轮
G305/T301、每端两个名义 3 秒源、40 秒 UART 观察、零重试。前轮
同映射数据只读。写入和回读仍限定在 `[0x230000,0x3df000)`，
先复核旧资源，随后核查 STOP、保留路径的 START、RELEASE、完整
应用、运行代码和资源。按原质量与安全判据报告，另要求每端八条
同所有者的准入关闭记录。软件通过及方案冻结只是开跑条件。

冻结后两次烧写均成功。首次采集命令在建立 UART 与采集复位前
返回 2。共享的 transport revision 白名单遗漏 v2，专用诊断解析
已经支持该版本。现允许配对的 v1 或 v2，继续拒绝混配、未知版本
和非整数。原命令与失败状态留在硬件目录。已签名候选和原轮次
保持；重新核查当前已装应用的退场资源后直接采集，无二次烧写。

### G305/T301 实板观察

`25931d0e` 冻结候选，`532c077d` 补齐采集版本校验。完成一轮
320B／10ms 双向加密数字 PCM，每端两代。四段源首末跨度
2.989885～3.040328 秒，UART 观察 40.191 秒，零追加轮次。
1207 帧公开接受，正式回调及实际消费各为 666 帧，补零 525 次。
接收内容错误、重复和 ISR 应用回调均为 0。843 帧安全退休
UNCONFIRMED，364 次发送期限过期。11 个正常 STOP 尾帧全部消费，
通道保留后再次 START，最后 RELEASE。全轮原周期交付判据仍 FAIL。

| 同角色短测 | 周期算术 | 准入观察 v2 |
| --- | ---: | ---: |
| G305 正式交付／实际消费 | 293 | 405 |
| T301 正式交付／实际消费 | 364 | 261 |
| G305 本地发送过期 | 207 | 262 |
| T301 本地发送过期 | 215 | 102 |
| 双端合计补零 | 530 | 525 |

两端各有八条 v2 准入关闭记录；独立重放在末代取到八个严格同票号
的准入与截止交集。G305 第 2 代票号 302 在鉴权复核退出时还有
202 µs。保存的 IRQ47 最长区间为 6686776～6687370 µs，
本地截止 6686927 µs 位于其中。当前 ELF 将 0x14d400 解析为
`dts_osal_gle_isr`。更新复核在截止后 771 µs 才进入，真实准入在
截止后 822 µs，确证这次越过截止发生于 IRQ47 驻留期间。
同票任务 6 的最长驻留区间在该截止之后。IRQ47 子分发仍未识别；
现有发送后段队列观察不覆盖这个区间，别的票号不能用于归因。

本批八个交集的更新复核退出至准入为 19～26 µs，未复现旧票号
304 的 746 µs 间隔。实际准入时钟括号结束至观察关闭为
14～20 µs。两个批次只有单轮同角色证据，新增诊断可影响时序，
不能量化性能收益，也不能将这个 IRQ47 样本推广到全部 364 次
过期。未做 RF 或跨端校时。本批只操作 301 和 305，原备份继续保留。

独立对账重算 16 个正式回调 PCM 样本的 CRC，全部一致，共交付
213120 B。76 次公开接收 Host 迟到保持独立计数。补零尚未全部逐帧
归因。两板原生资源、整应用区、SRAM／TCM 运行身份、任务归属与
最终租约检查通过，CPU 均恢复运行，保留当前候选。
第二次工具全量包含采集准入回归，1899 项通过。

证据保存于 `artifacts/ws63-audio/sdu-receipt-window-hardware-20261204/`。
`source-distribution-02.json` 含同票号调度时间点，`round-02.json`
含烧写、采集和退场，`admission-rejected-round-02.json` 保留首次
采集命令的原始退出。250 个硬件索引项目全部匹配，索引 SHA-256 为
`4a5eb17440876a3c67c9202710e92d971ab7439e9332cab1f94bcc156597a056`。
软件和 SDK 索引 2327 项全部匹配，SHA-256 为
`827ed686cf361ca2e38c26ea00729ec9b19683481d90a3ab56832cfe8f775c9e`。

```sh
base=artifacts/ws63-audio/sdu-receipt-window-hardware-20261204
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-receipt-accounting-new.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-sdu-receipt-window-g305-20261204 \
  --output /tmp/ws63-receipt-distribution-new.json --budget-partition --preclaim --replay-current
```

2026-12-04 周期单 SDU／单 PDU 的收集算术

提前领取的两个 G 端共 483 次本地发送过期。其中 129 次在领取和取钟
观测之后的其他选择阶段过期。G305 四个接受样本的锁存括号为 13～20 µs，
其余过期样本缺少全量同票锁存证据。现阶段只收缩可验证的周期算术，保留
窗口投影、原收集截止、源相位、任务顺序和发布前复核。

`ae919780` 让组周期等于 SDU 周期时直接取得每组一个 SDU，业务长度
不超过片容量时直接取得一个 PDU。多 SDU 使用商乘回周期验证整除；
多片仍按原上取整。BN1 的组内 SDU 编号和分片编号为 0，保留原计数器、
上限和分段校验。没有跨帧缓存，收集窗口仍走原投影与安全门。

同一 ASan／UBSan 主机配置完整 1708 项通过。固定种子 50000 组输入的
25 万次公开算术／形状调用与 `624b531b5` 逐字段结果相同，失败输出
哨兵也未变化。原厂 RV32 构造器
和计数器的定时 SDU 组合 24 项通过，使用原测试的时钟、EM 和控制夹具。
`a0a9c299` 修复旧主机目标中未被使用的时间戳函数导致的编译错误，已有
两类消费者的定义和调用保留。初次缓存只读、LeakSanitizer 受宿主约束及
QEMU 调试套接字权限失败的原日志分别保留。成功轮关闭 LSan，QEMU 使用
本地 Unix 调试套接字重跑。

主机和等价性证据在 `artifacts/ws63-audio/periodic-arithmetic-20261204/`，
RV32 证据在 `artifacts/ws63-audio/periodic-arithmetic-timed-sdu-rv32-20261204/`。

```sh
base=artifacts/ws63-audio/periodic-arithmetic-20261204
replay=$(mktemp -d /tmp/ws63-periodic-oracle.XXXXXXXX)
cp "$base/oracle.c" "$replay/"
ASAN_OPTIONS=detect_leaks=0 bash "$base/run-oracle.sh" "$replay"
```

两份 SDK 构建签名通过，厂商 Host／Controller 的有序对象成员和原早领
候选一致。实际 ELF 在周期与形状函数保留通用除法，单 SDU／PDU 分支
绕过这些指令。BN1 分支绕过组内编号的除法与取余，保留无线时间的单位
换算。所选 Host 领取、flush 和 relay 复制链仍为 880／464／496 B。
签名应用分别为 1764096／1764288 B，应用区间仍为
`[0x230000,0x3df000)`。镜像身份、分支和栈审计在
`artifacts/ws63-audio/periodic-arithmetic-sdk-20261204/`，3560 个索引
文件通过校验，索引 SHA-256 为
`8b3e8d50f41588186a2b45b1a399e9ba228b7e70df28ea18710be4ef8371cab5`。

`tools/ws63_audio/configs/pcm-periodic-arithmetic.json` 冻结一轮
G305/T301，对照选取已有完整的同映射结果。按原参数每端两代、每代
名义 3 秒，40 秒 UART 观察，零重试。采集与退场读回分开执行。

冻结提交 `c98235db` 的实板轮已结束。四段实际源首末跨度为
2.989912～3.019928 秒，UART 观察 40.195 秒。1204 帧公开接受，G305
正式交付并消费 293 帧，T301 为 364 帧。16 帧独立重算 CRC 一致，
内容错误、重复、ISR 回调与公开拒绝均为 0。530 次补零，10 个 STOP
尾帧全部实际消费。782 次 TX 安全退休为 UNCONFIRMED。原质量 FAIL，
两板 STOP、复用通道再次 START、最终 RELEASE、完整应用与运行代码
回读、任务归属及资源退休均通过。301/node2、305/node1 保留现装镜像，
CPU 均运行。

| G305/T301 同映射短测 | 提前领取基线 | 周期算术候选 |
| --- | ---: | ---: |
| 双向正式交付并消费 | 672 | 657 |
| G 发送窗口过期 | 230 | 207 |
| T 发送窗口过期 | 116 | 215 |
| 双向发送窗口过期 | 346 | 422 |
| 补零 | 517 | 530 |

单轮未观察到总体交付收益。两板共有 8 个同票号样本，其中 G305
末代票号 304 在切换复核退出后还剩 155 µs，746 µs 后才到达完整 SDU
领取入口，已超期 591 µs。该间隔缺少任务／IRQ 时间覆盖，原因未定。
8 个同票号前缀只覆盖本轮末代，不能外推到 422 次过期。按角色的领取、
时钟观测、选择和发布分账见 `same-role-comparison.json`。

现用采集工具在两次 setup nRESET 成功后保存了活跃状态的 UART 边界。
独立只读验证确认，该活跃检查点会在生成质量结果前拒绝分析。终态
`campaign.json` 随正常采集落盘。309、E310 未操作，新增 RF 和同包
关联为 0。校准时延、高交付率、故障恢复及长测仍未验收。

实板证据在 `artifacts/ws63-audio/periodic-arithmetic-hardware-20261204/`，
234 个索引文件核对通过，SHA-256
`4b71bf175aff7e3b8f2ba00d765a9c39d9768c6b05f86b4afbe073946a76c815`。

```sh
base=artifacts/ws63-audio/periodic-arithmetic-hardware-20261204
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-arithmetic-round2.json --round 2
```

2026-12-04 在入口接收服务之后领取已准备帧

原 Host 入口的发送选择能够优先处理 relay 已提交的帧。即使 scratch
已经准备好，新 Host 领取仍在控制回调尾部，过程中可能经历 SSAP、LLCP
和其他控制阶段。显式 `--pcm-host-source-early` 在原入口的接收服务
完成后尝试同一个受保护的领取。已选中的 relay 提交沿用原顺序，已有的
尾部领取还可处理本回调后段才准备完成的帧。入口一次成功发送后沿用原
`priority_ran` 和控制恢复规则，原 flush 仍复核会话、安全和 TX 期限。

软件模型执行实际 `pcm_prepared_source_entry`，覆盖有帧、无可领帧、
代次拒绝、优先发送已提交的帧和父连接不可用。入口和原 Host 领取用例
的第一批 7 项 ASan／UBSan 通过，源码、构建日志和实板判据分别记录。
软件日志位于 `artifacts/ws63-audio/source-host-early-software-20261204/`。

`5d047095d` 两份 SDK 签名构建、源码快照和链接校验通过。与定时器复用
候选相比，构建参数只新增 `--pcm-host-source-early`，厂商 Host 和
Controller 库的有序成员内容一致。应用镜像如下，扇区末端均为 `0x3df000`。

| 节点 | 签名应用大小 | SHA-256 |
| --- | ---: | --- |
| node1 | 1764032 B | `8fdff5855f74b372866350425644d331b221c38ab9a1db160f9b86e1a8a5cb5d` |
| node2 | 1764160 B | `56033ae345e9bbed71897b2b2ae6110ea59ef2120ab8e8bc21ab07f9054d17a3` |

两个 ELF 均有从 Host poll 到入口、从入口到领取及 flush 的直接边，
并保留独立的尾部领取。到公开构造器的入口领取链为 880 B、尾部链为
848 B，入口到 flush 所选边为 464 B，relay 复制链为 496 B。领取与
flush 依次执行，栈链不相加。间接调用、任务外层、IRQ 上下文和在板峰值
另待验证。6 项专门的入口／领取 C 用例和 193 项工具用例通过。

源身份、构建命令、实际 ELF 栈审计和证据索引位于
`artifacts/ws63-audio/source-host-early-sdk-20261204/`。索引核对 2308 个文件，
SHA-256 `1985431ea597baba903882df2a06da75255a3f754f85f9ae5c16ea4c3d2953ce`。
本节的 SDK 身份核验未涉及烧录、空口或 PCM 实板交付验收。

```sh
base=artifacts/ws63-audio
python3 tools/ws63_audio/verify_evidence.py index "$base/source-host-early-sdk-20261204/evidence-index.json"
python3 tools/ws63_audio/stack_audit.py "$base/build-source-host-early-node1-20261204" "$base/NEW_STACK_OUTPUT"
```

实板冻结 `7d357335` 保持 320 B／10 ms、60 ms 缓存、原 r1／2 ms、
credit2、PHY、时隙和任务优先级。G301/T305 完成两代，四段实际源
首末跨度为 2.989673～3.009936 秒，40 秒是 UART 观察窗口。应用区
完整回读、运行代码、任务所有权、STOP 后再次 START、最终 RELEASE
和资源退休通过。原质量结果为 FAIL。

| G301/T305 同角色观测 | 定时器复用 | 提前领取 |
| --- | ---: | ---: |
| 公开接受 | 1204 | 1203 |
| 正式交付及实际消费 | 510 | 668 |
| G301 / T305 发送窗口过期 | 246 / 294 | 253 / 135 |
| 进入收集时已过窗 | 319 | 117 |
| 补零 | 664 | 518 |

首轮的 16 个正式回调样本独立重算 CRC 一致，内容错误、重复、ISR 回调
均为 0。10 个 STOP 尾帧全部实际消费，取消和回调后过期为 0。815 次
TX 安全退休为 UNCONFIRMED。T305 的生成结束至 Host 处理平均墙钟由
约 1030 µs 变为 568 µs。8 个同票号观测有 1 个跨窗，位于更新复核内。
这次改善只在固定角色的短样本中观察到。G 侧窗口过期仍多，未建立最坏
时延或重复、交换角色的性能结论。

G305/T301 随后烧写并启动原定采集。执行器返回 143，两个 UART 原件停在
终态统计前，未生成 `control-result.json`。保留 `round-02.json`、复位日志
和部分 UART。此轮不计入交付、消费、源时长或质量通过，也未补跑。后续
编排将有设备操作的两轮和读回拆成独立执行，避免一个执行器周期覆盖整个
矩阵。已有完整轮仍保留全部原判据。

独立退场补证确认两个完整应用区和运行代码与签名固件一致，原生、公开池
和所有权快照静止，CPU 均运行。最终保留 301/node2、305/node1。309 和
E310 未操作。本批 RF CRC、唯一逐包关联均为 0。封存 402 个文件，索引
SHA-256 `899a70f42a0d6f6b65cf27aaecac0c1eaa8412f3117987c53e0932e04b4ff7f4`。
交换角色的交付率、校准时延、安全恢复和长测仍未验收。

```sh
base=artifacts/ws63-audio/source-host-early-hardware-20261204
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-early-round1.json --round 1
```

2026-12-04 提前领取候选的换角补证

`27f3a01d` 冻结一轮 G305/T301 的独立采集。复用签名版本 `5d047095d`
及上次全区读回的 node1/2 配对。两板新鲜资源快照静止后，只做原受控
nRESET 和 40 秒 UART 采集，另起命令检查退场。没有再次烧写或追加
试次。原先的进程退出 143、两份短 UART 和缺少的终态全部保留在原目录。

新轮两代有效源首末跨度为 2.989950～3.019923 秒。1204 帧公开接受，
G305 正式交付并消费 364 帧，T301 为 308 帧，合计 672 帧。16 个样本
独立重算 PCM CRC 一致，内容错误、重复、ISR 回调、公开拒绝均为 0。
517 次补零，11 个 STOP 尾帧全部消费，858 次 TX 安全退休为
UNCONFIRMED。整体质量判据原样 FAIL。正式应用、周期消费和 TX 退休
另有各自的完整计数。两端正常 STOP、再次 START、RELEASE、运行代码、
两段完整应用区回读与任务所有权检查通过。

| 角色映射 | 正式交付／消费，定时器复用 → 提前领取 | G 发送窗口过期 | T 发送窗口过期 |
| --- | ---: | ---: | ---: |
| G301/T305 | 510 → 668 | 246 → 253 | 294 → 135 |
| G305/T301 | 546 → 672 | 85 → 230 | 461 → 116 |

两种 T 上，PCM 生成结束到 Host 处理的当板平均墙钟分别从约
1030／1378 µs 降至 568／472 µs。新候选两轮共 734 次发送窗口过期，
其中 483 次发生在 G；按原计数器分为在完整 SDU 领取时已经过窗 106、
领取后至时钟观测越过截止 162、其他选择期过期 129、发布期过期 86。
这里是调用边界和分账，尚不能直接解释为取钟的纯 CPU 开销。提前领取在
两种 T 上呈现同方向变化，G 侧两轮均有恶化，特别是 G305。有限对照仍
保留不同轮次的 RX 负荷和抢占差异，未验证稳态双向目标。

本轮实板证据在 `artifacts/ws63-audio/source-host-early-role-swap-20261204/`。
`matched-role-comparison.json` 保留按角色分账、同板墙钟和各 UART SHA-256。
证据索引核对 230 个文件，SHA-256
`bbea8cef1f89622c74a72644be5690ff7f950d796a7fc91f509c2dada74638d4`。
最终 301/node2、305/node1 保留已验证镜像，CPU 均运行且所有权快照静止。
309 和 E310 未操作，新增 RF 捕获和逐包关联为 0。

```sh
base=artifacts/ws63-audio/source-host-early-role-swap-20261204
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-early-role-swap.json --round 2
```

工具 `4b98737c` 在每个 setup nRESET 完成后原子保存 UART 边界，采集
中断时保留 `observation_active`，明确拒绝生成终态质量结果。149 项
主机测试包含正常采集的中断夹具，两份已保存的早领候选实际结果用新分析器
逐字段重放一致。新工具没有参与上述实板采集。证据见
`artifacts/ws63-audio/control-capture-checkpoint-20261204/`。

2026-12-04 复用同一次 Host 领取时的定时器目标

11 月 25 日首轮 G301 的同票号记录中，两个超时帧分别在领取与 flush
入口之间、core dispatch 与查询源生成时刻之间越过原收集截止点。首个
区间仍包含公开复制、等待和下一次唤醒选择。Host 已在领取前取得 RX 与
sink 目标，进入现有 flush 路径却传入空指针，导致再走一次完整选择。

同一 Host 回调现在把已取得的最早 RX／sink 时刻传给现有预置入口。
只有公用池接受且当前 Host 定时器租约匹配并且仍在未来时，才预置源
目标。预置返回 BUSY 时继续完整选择，flush 返回后重新计算实际目标。
现有测试同时覆盖单次提交时的快速路径和预置不匹配后的回退。
27 项 C ASan／UBSan 用例通过，日志位于
`artifacts/ws63-audio/source-host-claim-prearm-software-20261204/`。这是后续
候选。144 项工具测试及两份 SDK 签名构建通过。`b3cfd2fe` 固件 SHA-256
为 `ece9eed046625ebeb0fbb7e91996a5fb0caf387bb8e09b8a8286d2b2c6711d7c`
和 `5a719f30931c382355c49428b7e11b29be698742ed5d2d22f3798520170d0462`。
两个 ELF 的所选 Host 和 relay 栈链仍为 848 B 和 496 B。构建证据位于
`artifacts/ws63-audio/source-host-claim-prearm-sdk-20261204/`。

冻结提交 `fd01fdd83` 的两种角色均完成 PCM 采集，实际源首末跨度为
2.989975～3.040263 秒，40 秒为 UART 观察窗口。两轮原质量均 FAIL。
2412 帧公开接受，1056 帧正式交付并实际消费，1290 次补零。32 份有界
回调样本独立重算 CRC 一致。12 帧 STOP 尾帧全部消费，公开池无残留，
无回调后取消或过期。1326 次底层安全退休为 UNCONFIRMED。

| 映射 | G 实际消费 | T 实际消费 | G 发送窗口过期 | T 发送窗口过期 |
| --- | ---: | ---: | ---: | ---: |
| G301/T305 | 228 | 282 | 246 | 294 |
| G305/T301 | 65 | 481 | 85 | 461 |

1086 次发送窗口过期中，690 次在进入收集处理时已经过期。与上一候选
同样两个映射的 1161 次相比，减少 75 次，但角色、板间和轮间分布差异很大。
两轮可逐票比较的 16 个样本中，5 个过窗。首次跨窗发生在 Host 领取到
flush 入口两次，另三次分别在会话复核、更新检查后到原生领取，以及 core
入口到派发。记录的是同板墙钟区间，各阶段的 CPU、抢占和 IRQ 贡献尚未分离。
本次有限样本未能建立定时器复用的可靠收益。公开有效性检查中的 67 次
HOST_LATE 单独记账，未据此定位原生空口损失或逐次补零原因。

换角轮的原始退场状态保持 `runtime-failed-no-later-round`。资源快照已
确认两板退休并恢复 CPU。23121301 的完整 AP1 回读在 `0x24c6b8` 报错，
文件只保存 112 KiB，逐字节等于期望镜像前缀，且没有当次 CPU 末态和
dispatch。该轮诊断仍失败，媒体轮未重跑。随后独立回读确认 23121301 的
完整应用、SRAM、TCM 和中断分发表身份。新只读工具在 23121305 也完成
全部范围和 CPU 末态检查。两份补证与实际 UART 分发索引一致，两板在
最终所有权快照中均已退休、CPU 运行。此补证只供下一候选安全准入，
不改写原始轮次或验收判据。

原始失败、只读补证和独立对账位于
`artifacts/ws63-audio/source-host-claim-prearm-hardware-20261204/`。封存
439 个文件，索引 SHA-256 为
`75896356bf1e21e824033eb4299e8140084add6dbe7b9eb04a5ed8e516dd92c0`。
本轮只有 301／305 参与。新增 RF CRC 包和同包关联均为 0。校准端到端
时延、交付门槛、异常恢复和长测保持未完成。

```sh
base=artifacts/ws63-audio/source-host-claim-prearm-hardware-20261204
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-prearm-accounting.json
```

2026-12-04 Host 领取被临时拒绝时保留当前 PCM 帧

第二轮 T301 的第 295 帧在 Host 领取后、公开提交前被准入保护返回
`AUDIO_E_BUSY`。旧代码在复核前已清除准备记录并推进源序号。现场日志
没有区分触发的是剩余时间还是紧急工作检查。

将 Host 领取的序号推进移到准入复核之后。复核返回 BUSY 且源仍活动时，
只归还借用，保留 PCM、序号和 credit，供原 relay 路径处理同一帧。真正
提交前继续复核公开池的流身份、状态和期限。STOP 期间已失效的准备记录
继续按现有取消和资源退休路径处理。

新回归用例在领取开始和提交前复核之间让接收保护边界到期。旧代码在
`took` 检查失败。修复后 Host 没有提交帧，原 relay 领取同一块 scratch
并发送一次，相同序号和生成时刻得到核对，credit 恢复。26 项 C
ASan／UBSan 及 144 项工具测试通过。输出位于
`artifacts/ws63-audio/source-host-claim-guard-20261204/`。该修复覆盖一次
已定位的准入竞态，其余三条不完整样本的原因和实板交付影响待验证。

```sh
cmake --build /tmp/ws63-preclaim-trace-build --target test_source_host_claim_endpoint
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build \
  --output-on-failure -R '^host_claim'
```

`c7d395b3` 两个 SDK 镜像已签名并通过身份核验。node1 为 1763968 B，
SHA-256 `6a1485642191a1e32caeb5e5680ae86c12947b4471c7fe60cf74d57f24c72517`。
node2 为 1764160 B，SHA-256
`42c1f542aa7b94217b6459675774d0d30a19c6405bc817fee98ab6cd449531d4`。
ELF 审计的所选 Host 领取链为 848 B，独立 relay 复制链为 496 B，均比
旧候选增加 16 B。外层调度和动态栈峰值另计。两份 manifest 的协议和
调度参数与上一批一致，厂商 Host／Controller 库成员也逐个匹配。

`tools/ws63_audio/configs/pcm-source-host-claim-guard.json` 固定下一批
G301/T305、G305/T301 各一轮，每端两代名义 3 秒，40 秒 UART 观察。
应用读写范围为 `[0x230000,0x3df000)`，零重试，沿用原安全停止条件。
构建命令、实际静态栈审计和镜像身份位于
`artifacts/ws63-audio/source-host-claim-guard-sdk-20261204/`。

两种角色均完成，实际源首末跨度为 2.989933～3.040096 秒。2403 帧
公开接受，0 次公开拒绝，8 个流代次的 core 记录完整。原质量两轮均
FAIL。两板最终保留修复版，301 为 T、305 为 G，CPU 运行。应用区及
运行代码、STOP 后再次 START、RELEASE、公开 credit2、源借用和原生
资源退休均核对。记录到的 Host 峰值最高 3928 B，四份 UART 无越界。

| 映射 | G 实际消费 | T 实际消费 | G 发送窗口过期 | T 发送窗口过期 |
| --- | ---: | ---: | ---: | ---: |
| G301/T305 | 59 | 449 | 83 | 485 |
| G305/T301 | 92 | 429 | 137 | 456 |

T 两端共 941 次发送窗口过期，G 两端 220 次。738 次过期在进入收集
处理时已经发生。两轮合计正式交付 1030 帧，实际消费 1029 帧，补零
1335 次，STOP 尾帧有 7 帧消费、零取消。交换角色后 T301 首代的 1 帧
在正式交付后超过消费期限，原 `normal_control` 和诊断判据均保留失败。
`RX_PUBLIC` 与两代 `CYCLE_RX` 独立对账确认这 1 帧的处置，序号缺失。
1239 次 TX 安全退休为 UNCONFIRMED。3 次传输 BUSY 在公开接受之后。
保存的 32 个正式回调样本均独立重算 CRC 一致。

两轮各 8 个末代样本可同票关联到原收集截止点。交换角色后 G305 和
T301 各有一个样本在 Host 领取和 flush 入口之间跨窗。首轮样本还有在
后续参数检查结束与底层领取间跨窗的情况。当前 10 ms 配置的源预算和
Host 调度闭环仍未达到交付要求。RF、校准时延、异常恢复、第三方、长测
及 M0～M5 的其余实板验收继续开放。

原始证据位于 `artifacts/ws63-audio/source-host-claim-guard-hardware-20261204/`。
421 个文件封存索引 SHA-256 为
`9ee1d146a27655d561d56ed9ffba7740bf5bd8565e85f0127160164669d2dc4c`。
独立工具 v2 增加了回调后取消、过期与消费的对账，44 项工具测试通过，
旧批次独立重放的原有计数和质量结果也通过对比。可从新路径重放。

```sh
base=artifacts/ws63-audio/source-host-claim-guard-hardware-20261204
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/ws63-claim-guard-accounting.json
```

2026-11-25 在已有 Host 回调中领用已准备的当前帧

上轮 relay10 实测提前准备了 PCM，但生成结束到 Host 处理的平均用时
达到 1636.91 µs。隔离候选 `--pcm-host-source-claim` 复用已验证的
`--pcm-source-prepare --pcm-relay-ready-priority` 组合。现有 Host
回调完成控制与媒体接收处理后，仅在当前父连接与流代次一致、未执行过
优先发送、没有待处理的紧急 RX／控制工作，且剩余时间满足接收、播放和
当前源周期约束时，领取当前帧已完成的 scratch。正式提交继续经过公开池，
随后走原有发送处理。准备未完成时仍可走 relay；同一源周期最多接受一次
提交。停止和代次变化继续使用原有的借用回收保护。

观测保留实际 Host 回调入口，并另记 `host_claim_us`；源准备完成与提交
分别计时。未领取帧沿用原回调入口定义。阶段二的终点按记录区分 Host
入口与当前回调中的领取点，阶段三由同一点起算。`SOURCE_HOST_CLAIM`
只统计领取次数，实际交付、消费及过期仍由各自的原有路径判断。

25 项 C ASan／UBSan 用例和 123 项工具测试通过，包括单次领取、紧急
接收优先、STOP 时拒绝领取并退休 scratch，以及保留真实回调入口。
命令涉及 `test_source_host_claim_endpoint`、`test_source_ready_prepare_endpoint`、
`test_source_prepare_endpoint`、`test_source_owner_endpoint`、`test_pcm_source`
和 `tools/ws63_audio/` 的 Host／relay 观测用例，输出在
`artifacts/ws63-audio/source-host-claim-software-20261125-r1/`。本阶段的
主机测试使用已控制的任务切入和时钟，实际调度与交付收益待签名构建及实板验证。

`adf361fa` 两个 SDK 候选构建并签名成功。node1 为 1763904 B，SHA-256
`0a81170be201c73d99296eecfd7d41094f6a617fc64487fe81c6a1ad0c755da4`；
node2 为 1764032 B，SHA-256
`2aaba23daecd6b37bbdaf51298fbca4f1156badc87196e2cada6cabcf11a5faf`。
两份证据的源码与该提交一致，Host 和 Controller 库的有序成员与对照一致。
两个 ELF 都核实了 Host 回调至公开构造器所选调用链，累计 832 B，relay
调用同一构造器的独立链为 480 B。间接准入、厂商调度与上下文另计，实际
栈峰值待运行测量。栈审计工具 21 项测试通过。

入场回读确认 301／305 原运行资源静止，CPU 恢复运行。冻结配置为
`tools/ws63_audio/configs/pcm-source-host-claim.json`，两种 G/T 映射各一轮，
每端两段名义 3 秒，观察窗口 40 秒，首个安全或身份错误即停，零重试。
PCM、r1、门槛、credit、缓存、PHY、时隙及应用区间保持；写入和读回仍限
`[0x230000,0x3df000)`，复用已双读验证的应用区备份。309 保留现有固件。
构建原始证据为 `artifacts/ws63-audio/source-host-claim-sdk-20261125-r1/`，
冻结配置和本轮实板原始证据位于
`artifacts/ws63-audio/source-host-claim-hardware-20261125-r1/`。

这两轮实板各运行两代 320 B／10 ms 双向加密 PCM。八段源的实际生成
首末跨度为 2.989862～3.029956 秒。首轮正式交付并消费 562 帧，交换
角色后为 511 帧。两轮原质量均为 FAIL。独立工具按预定 PCM 发生器
重算 32 个回调样本的 CRC，全部一致。正式回调内容错误、重复及 ISR
回调均为零，共有 15 个符合条件的 STOP 尾帧实际消费，尾帧取消和过期
均为零。公开池与底层 credit 完成对账，1181 次 TX 结果为 UNCONFIRMED。

| 指标 | relay10 对照 | Host 直接领取 |
| --- | ---: | ---: |
| 公开提交接受 | 2406 | 2398 |
| 正式交付且消费 | 1050 | 1073 |
| 发送收集窗口过期 | 1297 | 1216 |
| 进入发送收集处理时已过期 | 928 | 853 |
| 补零 | 1330 | 1281 |
| 生成结束至 Host 入口或领取，平均 µs | 1636.91 | 1063.68 |
| Host 入口或领取至发送处理开始，平均 µs | 543.83 | 848.33 |
| 发送处理开始至返回，平均 µs | 2399.18 | 2579.31 |

四个板端共准备领用 1788 帧，其中在已有 Host 回调直接领用 1528 帧。
上表由每代本地时钟样本汇总，两次短测使用各自实际角色与源时间。发送
处理阶段的用时仍包含会话复核、收发处理和抢占。历史对照只提供期间观测。

第二轮原始记录停在运行镜像检查，OpenOCD 保存完整应用区和 SRAM 后
无法创建 `dispatch.bin`。2026-12-04 的独立只读回验通过 301 完整应用、
SRAM、TCM、策略与 GLE 分发表核对，应用区 SHA-256 与失败记录已保存
的字节一致。两板 TaskCB、源借用、计时器和原生资源后续点检通过。
交换角色轮仍有四个不完整的 core entry 记录。T301 第二代保留的
`SOURCE_PARTIAL_SAMPLE` 显示 index 295 有 `host_claim_us`、`result=-4`、
`ticket=0` 和 `mask=0`。另外三条缺少逐帧证据，保留未知。主机回验补齐
设备身份，原轮观察门及原媒体失败均保留。RF 捕获、逐包关联与校准时延
测量本批均未执行。封存索引对应 461 份，SHA-256 为
`28f2d237b53bcd3b61304c071cb7efee7c06c53df90853366e21f74376426324`。

```sh
base=artifacts/ws63-audio/source-host-claim-hardware-20261125-r1
replay="$base/readback-followup-20261204/replay"
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 tools/ws63_audio/review_pcm_round.py "$replay" 2 --output /tmp/ws63-host-claim-review.json
python3 tools/ws63_audio/source_owner_accounting.py "$replay" /tmp/ws63-host-claim-accounting.json
```

2026-11-25 提高源准备任务的就绪优先级

接续 `b4fdbb51` 两轮原优先级观测，使用已有
`--pcm-relay-ready-priority`。只有显式选择 `--pcm-source-prepare`
和现有独立 cadence，才允许它与 source owner 组合。relay25 → relay10，
Host11、Controller/BT1、源绝对时刻、PCM、无线及生命周期策略保持。
旧 source-owner 独占提交路径继续使用同一个 Host 槽，准备借用独立 scratch。

25 项 C ASan/UBSan 和 84 项工具测试通过。模型在正在执行的旧 Host
回调中注入独立源定时器，并让 relay 获得一次执行机会。该回调内只准备，
Host 释放后一次正式提交，核对代次、两个时刻、单次领用、credit 和退休。
模型模拟任务切入，实际抢占及交付效果待双板对照。
主机命令和输出在 `artifacts/ws63-audio/source-ready-prepare-software-20261125-r1/`。
退休探测按已冻结的 manifest 选择 relay10 或 relay25。准备模式还在两次
TaskCB 采样中核对待准备时刻、借用及有效 scratch 标记均归零，避免把仍
持有源资源的停止记为通过。增加退休探测后，相关工具测试共 93 项通过。

`83398ad0` 两份 SDK 构建通过。签名镜像分别为
`b62407f334ce97561a571aa2409181d9df9f6d14c9791fddbb21aefe6c6c593a`
（1762368 B）和 `4fd46b7e856bb9ec46e65e88fce7b1a9a1916b1328f631fadca08d645cfb8a1e`
（1762496 B）。Controller／Host 库有序成员与准备对照一致；实际 ELF 的
创建参数与运行时优先级守卫均通过。两份写入和读回范围
`[0x230000,0x3df000)`，复用上一轮已双读备份和核验的应用分区，未扩大。
301 与 305 本轮入场资源静止，CPU 已恢复。冻结 G301/T305、G305/T301
各一轮，每端两段名义 3 秒、40 秒观察、零重试，首个安全或身份错误即停。
原交付和生命周期合格条件保持。
冻结配置 `tools/ws63_audio/configs/pcm-source-ready-prepare.json`，
构建证据 `artifacts/ws63-audio/source-ready-prepare-sdk-20261125-r1/`。

冻结 `d233cd40` 的两轮均完成，两轮原质量仍 FAIL。八段源的
实际首末跨度为 2.989904～3.040161 秒。四份退休 TaskCB 记录均读到
relay10、Host11、BT1，两次快照都核对到 scratch、待准备时刻和借用归零。
四端共调用准备 1637 次，成功 1630 次，后续正常提交领用 1620 帧，实板
相对原优先级的零领用结果确认了这一准备路径可运行。领用量不能计为交付。

| 指标 | relay25 准备对照 | relay10 准备候选 |
| --- | ---: | ---: |
| 公开提交／正式交付且消费 | 2408／1087 | 2406／1050 |
| 补零／发送收集窗口过期 | 1285／1151 | 1330／1297 |
| 底层领用入口已经过期 | 803 | 928 |
| 源到期至生成入口，平均 µs | 1309.23 | 358.53 |
| 生成完成至 Host 入口，平均 µs | 266.92 | 1636.91 |

平均值对每个档的全部已生成作业加权。阶段是同板本地墙钟，后者还覆盖
现有公开池提交、退出与入队，不能按单一等待点或每个过期帧归因。此对照
中提前生成未缩短到达 Host 的时间。下一步优先验证在已有 Host 回调上
领用一帧准备结果的受控提交，必须保留单次发布、代次、STOP、优先 RX
及 deadline；不能只再改优先级或放宽时限。relay10 仍是显式实验参数。

两轮 STOP／复用通道再次 START／RELEASE、22 个尾帧排空、公开池、
credit、应用全量与运行时代码读回均通过。已记录的 2548 次 native 事件
均 NORMAL；32 个正式样本 CRC 独立复算一致，内容、重复及 ISR 应用回调
错误为零。1105 个 TX 结果仍为 UNCONFIRMED，另有 4 个取钟预算拒绝。
最终 305 保留 G 客户端、301 为 T 服务端，资源静止且 CPU 已恢复，309 未操作。

原始 UART、回执及重放产物在
`artifacts/ws63-audio/source-ready-prepare-hardware-20261125-r1/`。
用目录内 `review-preparation.py`、`compare-phases.py` 可从仓库根目录
只读重放，构建输入索引 2393 项、硬件索引 436 项均匹配；硬件索引
SHA-256 `f31528c59e24bf959cb7c565259de6b3e4ba4630c0535c216204ac84aa5b068e`。


2026-11-25 让源准备独立于 Host 工作项

接续 `eba6a713` 的两轮观测。原独立源定时器有 1450/2414 次落在 Host
回调内，只有 32 次发生在 Host 尚未入场时。源码原来在 `work.pending` 时
直接返回，连私有 PCM 生成也一起等待。

新增默认关闭的 `--pcm-source-prepare`。独立 timer 到期观察保留一个
代次与绝对源时刻，原唤醒路径和 IRQ 工作保持有界。仍由已有 relay 任务
生成一帧，只借用已有的 core source scratch，不占公开池／credit，不推进
序号，也不发布 Host 工作项。Host 可以在生成期间执行或退休。现有
序列化提交入口只复用同代、同周期、未过期的一帧，保留真实生成与准入两
个时刻。换周期正常跳过旧候选；STOP 或换代收回候选，等已有 source borrow
退休后再完成公开 STOP。RX、sink、缓存、r1、2ms 门槛和调度优先级不变。
退休后的 `SOURCE_PREPARE` 分别记录调用、准备成功和实际领取。

25 项 C ASan/UBSan 测试通过。实际 C 与队列、时钟夹具覆盖 Host 尚未进入时
准备、Host 在准备期间运行、同序号复用、已过周期废弃、STOP 及新 lease。
日志在 `artifacts/ws63-audio/source-prepare-software-20261125-r1/`。
这个节点的测试不能证明真实 RTOS 抢占频度或 PCM 质量改善。

首个 node1 SDK 的签名及链接已生成，原生成器审计要求调用者直接
进入 PCM 生成函数，未承认本次两个入口复用的 `source_generate`。
原构建按失败保留。已用实际反汇编复核原提交和准备入口均到达同一生成器。
审计补查启动注册、准备到 core 与共享生成器调用；69 项相关工具测试通过。
记录见 `source-prepare-sdk-20261125-r1` 和软件目录的 `tools-audit.log`。
第二份 SDK 尝试同样保留失败。桥接链接审计原先只接受一个间接调用，
而候选分别调用准备与提交。按实际函数边界检查两处分支，只有提交分支
可到达旧入队调用。准备分支共用生成器，未出现直接提交、native 媒体或
计时器调用。两份实际旧／新 ELF 的审计重放通过。

`597ad970` 双节点 SDK 和最终链接检查通过，另有 10 项核心协议／停止回归
通过。组件可写 SRAM 171880 B，选定 OPEN 路径 2928 B；不是整机峰值。
两份签名 SHA-256 为
`ac2dbfb76c391edd9be0ab15c26d577de5cbc5b4f3fd557cc127e2014fec836d`
和 `3ad1fc3fd9c2ce82db9f73af4986d38d3bd1b8a3e3edecf1a947444d255e00f2`。
原 Controller、Host 库的有序成员及内容均一致。两板双读备份新增扇区
`[0x3de000,0x3df000)`，实测全 FF 且与原备份一致。已核对应用分区和
原会话安全退休。实际写入限定 `[0x230000,0x3df000)`。
冻结 `tools/ws63_audio/configs/pcm-source-prepare.json`。G301/T305 后接
G305/T301，每端每轮两段名义 3 秒，40 秒观察，零重试。固定原优先级、
无线和媒体参数；原质量判据保持。构建和预检证据见
`artifacts/ws63-audio/source-prepare-sdk-20261125-r3/` 与
`artifacts/ws63-audio/source-prepare-hardware-20261125-r1/`。

冻结 `1b90206a` 两轮均完成，八段源的实际首末跨度 2.989963～3.039948 秒。
2,421 次独立源定时器回调中，1,491 次发生在已有 Host 回调执行期间、41 次
发生在工作项已保留但 Host 尚未入场期间。两种物理角色映射的四份板端
回执均为 `calls=0 ready=0 used=0`。当前 relay25、Host11 的实板运行
未进入独立准备入口，因此保留为调度对照，没有得到该分支的实板活性或性能
证据。仅以 IRQ 看见待处理项不能推断 relay 在该项释放之前已拿到执行机会。
接下来在当前准备模式下单独验证 relay 就绪优先级，继续保留 BT 和 Host
优先级、时间轴和原验收；旧无准备入口的优先级实验不能替代此组合。

两轮原质量均 FAIL。共 2408 帧公开提交、1087 帧正式交付并消费、1285 次
补零。TX 收集窗口过期 1151，其中 803 次在领用入口已迟，另有取钟预算拒绝
和 BUSY 各 1。安全退休 UNCONFIRMED 1255。内容、重复和 ISR 应用回调错误
均为零，32 个正式样本 CRC 独立复算一致，2554 个所观测原生事件均 NORMAL。
两轮 STOP／通道复用 START／RELEASE、尾部 12 帧实际排空、公开池与
credit 归位、全应用与运行时代码读取均通过。最终 305 为 G 客户端、
301 为 T 服务端，两板资源静止、CPU 已恢复，309 未操作。

构建证据索引 2295 项全匹配，硬件索引 446 项全匹配。原始失败、板端 UART
和分析均在对应 artifacts。可从仓库根目录只读复现：

    python3 artifacts/ws63-audio/source-prepare-hardware-20261125-r1/review-preparation.py
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-prepare-hardware-20261125-r1 /tmp/ws63-source-prepare-accounting.json
    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-prepare-hardware-20261125-r1/evidence-index.json


2026-11-25 源定时器到期时的 Host 工作状态

两种应用客户端角色已有有限实板结果。G 客户端组仍有 1168 次 TX 收集窗口
过期，且留有更晚的生成入口。此前的同票号前缀和到期等待统计无法覆盖
所有独立源定时器回调，也无法分清工作项仍在入队／等候与 Host 已进入回调。

在现有 cadence v3 与 Host 阶段同时启用时，独立定时器的有效回调在原 IRQ
观察点读取工作项身份，仅更新一个饱和计数，无额外取钟。记录区分空闲、
源任务正在准备、已保留工作项但 Host 尚未进入，以及 Host 回调内最后记录
的阶段。后者只说明报点所属阶段，不能识别被抢占的指令或证明 CPU 耗时。
提早回调和无效记录单列。任务退休后输出，离线结果与原 source timer 的全部
firings 和 early 计数对账。无运行时输出和新媒体缓冲。保留原 IPC 和调度顺序。

主机 ASan/UBSan 21 项及工具 104 项通过。实际 C 测试在源准备、等候 Host、
未记录阶段及原控制阶段注入定时回调，覆盖无额外读钟、过早、错任务、
饱和及旧阶段隔离。定时器、内核和 Host 调度用夹具。验证命令与日志见
`artifacts/ws63-audio/source-irq-custody-software-20261125-r1/`。
本节点只增加排障证据，320B/10ms、加密、缓存、r1、门槛和 credit 均沿用。

源码 `581dad8d` 的两份 SDK 构建成功。各 494 个组件输入与 Git 比对一致，
Controller/Host 原厂成员与 G 客户端候选一致。最终 ELF 中每端增加 116 B
计数，原回调观察函数无新 TCXO 调用。选定 OPEN 调用路径保留 2928 B，
组件可写 SRAM 为 171792 B。两份签名 SHA-256 为
`86cecc9f0ab1aa62423448301e342e746cb0dedd53b742ac6ee78891725e0dd5`
和 `252205b5d0189db48ba3a6fb8c1d6aa87659b58b05d925690a967c0ecfff531a`。
两份应用擦写终点均为 0x3de000。构建索引 2306 项与本机文件匹配。
预检确认 23121301、23121305 资源静止且 CPU 恢复。冻结 G301/T305 后接
G305/T301，仍为 G 客户端，每端每轮两段名义 3 秒，每轮观察 40 秒，零重试。
首个原安全异常或新定时计数不闭合即停止。原质量失败继续保留。
冻结与复现入口见 `tools/ws63_audio/configs/pcm-source-irq-custody.json`，
完整构建记录见 `artifacts/ws63-audio/source-irq-custody-sdk-20261125-r1/`。

冻结 `ca179ab4` 的两轮均完成。实际实验八段板内源首末跨度
2.990388～3.047067 秒。两轮质量均为原判据 FAIL。正常 STOP、复用通道再次
START、RELEASE、资源和 credit 均完成对账。八次 STOP 共消费 18 个已交付
尾帧，尾帧取消和逾期均为零。两轮读取全应用、运行时代码及分发表通过，
2562 个原生事件均 NORMAL，32 个正式回调样本的 PCM CRC 独立复算一致。
最终 305 保留 G 客户端，301 保留 T 服务端，两板资源静止，CPU 已恢复。

| 无线映射 | 接收板 | 正式回调／消费 | 补零 | 源定时器回调 | Host 执行中 | Host 未入场 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| G301/T305 | 301 | 183／183 | 398 | 602 | 319 | 6 |
| G301/T305 | 305 | 349／349 | 246 | 608 | 430 | 16 |
| G305/T301 | 305 | 305／305 | 283 | 602 | 437 | 9 |
| G305/T301 | 301 | 261／261 | 330 | 602 | 264 | 1 |

2414 次独立回调全部对账。1450 次发生在 Host 执行中，记录最多的报点是
原生 RX 309 次和父链鉴权 259 次。32 次发生在工作项已保留但 Host 尚未进入
时，25 次发生在源任务正在准备时，907 次工作槽空闲。阶段是当前工作项最后
记录的报点。305 在两种角色中均有较多 Host 执行中回调及领用前过期，旧两批
发现的客户端差额本轮未稳定复现。不能据此定位具体函数耗时，也未逐帧证明
IRQ 所处状态导致相同帧过期。后续优先拆分源准备与 Host 回调的互斥，再复核
源提交原子性、STOP 探测及 RX 优先级，继续以实板交付和消费判断效果。

2406 帧生成并公开提交，1098 帧正式交付且消费（351360 B），1257 次补零。
1146 次发送收集窗口过期中，819 次在领用入口时已经过期。另有 2 次取钟预算
拒绝和 1 次 BUSY。1257 次 TX 状态为安全退休 UNCONFIRMED，48 次公开 Host
迟到，内容／重复交付／ISR 应用回调错误均为零。补零逐帧归因、校准时延、
RF 和长测仍未完成。本轮仅使用 23121301 与 23121305。

原始证据在 `artifacts/ws63-audio/source-irq-custody-hardware-20261125-r1/`。
其中 `irq-custody.json` 与 `accounting.json` 独立复算，`round-01.json` 和
`round-02.json` 记录冻结执行命令、固件及安全结果。硬件索引 434 项均匹配，
SHA-256 为 `623253122c7c6f90b0c190b1162c5b1812d3523cca8a8ef0c3fc485ba45deded`。
从仓库根目录只读复现：

    python3 artifacts/ws63-audio/source-irq-custody-hardware-20261125-r1/review-custody.py
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-irq-custody-hardware-20261125-r1 /tmp/ws63-source-irq-accounting.json
    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-irq-custody-hardware-20261125-r1/evidence-index.json

2026-11-25 分离应用客户端与无线角色

周期推进两轮的全量发送账中，T/G 底层领用前过期为 625/213 帧，选窗取钟
过期 51/45 帧，其余选窗过期 41/40 帧，原生发布过期 68/84 帧。由端点
STOP 保存的全部作业计算，源到期至生成入口的墙钟均值为 T 2,145.20 µs、
G 872.72 µs，分别覆盖 1,160 和 1,212 帧。原生发布无法解释领用前已经
发生的差额。原两轮交换了物理板，应用 node1/客户端始终是 T。由这两轮只能
确认差额随已绑定的角色组合维持，尚不能定位到无线角色或应用客户端职责。

新增本轮对照允许 secure BODY MEDIA 的正常 DRAIN、独立源 cadence v3
在两应用节点同时选择 `--pcm-client-radio-role G`。该入口走现有 SDK 的正常
角色协商。角色门禁比较实际 LLCP 与 READY，媒体方向按实际无线角色选择，
应用 node1 继续发起 START/STOP。旧 CANCEL 和无周期推进的保留会话沿用
原准入。软件比较器拒绝不同的角色声明；冻结计划显式记录客户端无线角色，
TaskCB 验证在访问任何目标前同时复核两个镜像和烧写回执。

253 项 Python 测试通过，包括反向映射、错配、旧范围和缺失角色记录。
来源分账和测试日志在
`artifacts/ws63-audio/source-role-cross-software-20261125-r1/`。

源码 `735059eca` 两份 SDK、链接与有界栈审查通过。完整 manifest 参数只改
客户端角色，Controller 及 Host 有序库成员载荷一致。组件可写 SRAM 为
171,676 B，选定 OPEN 调用链为 2,928 B。两份签名 SHA-256 分别为
`2b9e6de8cecf3c5456b52c3b76e9c7bee40cc9a85999067127b729172166819e` 和
`8a73ad94cbb7be117ac0cd410dc9add2ef6ee64f26ec3e11ee2ceb7aabdf84d3`。
冻结 `tools/ws63_audio/configs/pcm-source-role-cross.json` 使用 G301/客户端、
T305/服务端，然后 G305/客户端、T301/服务端。每端每轮两段名义 3 秒，
40 秒 UART 观察，0 重试，原质量与首个安全异常门槛沿用。301/305 在位预检
资源及 CPU 恢复通过。构建证据位于 `artifacts/ws63-audio/source-role-cross-sdk-20261125-r1/`。

冻结提交 `4712d3c8` 的两轮均完成。两板的实际 LLCP/READY 分别确认
G301/客户端、T305/服务端和 G305/客户端、T301/服务端。八段源首末生成跨度
2.990344～3.030289 秒。两轮原质量均失败，正常 STOP、再次 START、RELEASE、
credit 及装机读回通过。2,546 个原生事件均 NORMAL，20 帧 STOP 尾部均实际消费，
32 份正式回调样本的 PCM CRC 独立复算一致。最终 305 持有 G 客户端，301 持有
T 服务端，两板资源和观察任务均退休，CPU 恢复运行。

| 应用客户端 | 本端无线角色 | 作业数 | 源到期至生成入口均值 µs | 领取前过期 | TX 窗口过期 |
| --- | --- | ---: | ---: | ---: | ---: |
| T | T 客户端 | 1,160 | 2,145.20 | 625 | 784 |
| T | G 服务端 | 1,212 | 872.72 | 213 | 382 |
| G | G 客户端 | 1,199 | 1,393.39 | 426 | 668 |
| G | T 服务端 | 1,205 | 1,125.62 | 382 | 500 |

G 客户端首轮和第二轮的领用前过期分别为 224、202，均高于对应 T 服务端的
190、192，差距比原 T 客户端组更小。两批中较高均值都随应用客户端出现，
但无法进一步分离它的具体工作、启动实际相位与链路环境。源作业有限墙钟
仍包含 IRQ 和调度时间。与上批相比，本批源跳过 40→9，公开提交 2,372→2,404，
有效回调且消费 1,055→1,062，TX 过期 1,166→1,168，补零 1,311→1,319。
本批保留 1,230 帧 UNCONFIRMED、5 次本机取钟预算失败、1 次 BUSY 和 13 次
公开 Host 迟到拒收。两组各 16 个前缀样本中领用前越窗 1→6，与全量领用前过期
减少方向相反。现有证据优先用于拆分客户端实际业务工作与启动相位；
保持原交付门槛、校准和长测要求。

SDK 索引 2,284 项和实板索引 440 项均匹配。实板索引 SHA-256 为
`81722babdd2db7913aa73d3ad51a3f01902984dcfc994eaa9b000dab23a7bffa`。

```sh
base=artifacts/ws63-audio/source-role-cross-hardware-20261125-r1
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 "$base/role-budget.py"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/NEW-source-role-cross-accounting.json
```

2026-11-25 保持源任务在生产受阻时的绝对唤醒

上一批 G305/T301 的 T301 共跳过 84 个源序号。原 UART 的 8 条有界
`SOURCE_SKIP_ID` 保存了其中 80 个序号。最大一段为第 2 代的 141～185，
首末让行记录相差 452,136 µs。第一条的控制位为 8，最后一条的 dirty 为 0，
Host 期限已过 165 µs。实际生成恢复于序号 186。现有字段只保存了首末
让行，Host 期限合并了接收与播放，不能把整段定为连续控制阻塞或连续接收阻塞。

生产让行时，源所有者的 next 保持原值。原 version 2 去重针对该未生成序号：
源 IRQ 触发一次后，同一旧目标一直走已触发分支，软件补发也只有一次，独立源
定时器无法为后续到期的合理候选提供周期唤醒。此处是通过调用链和时钟分支确认的
唤醒缺口，实际调度中还会有 Host 期限、控制和 RX 保留。

version 3 复用现有 `--pcm-source-wake-once` 候选。已经触发的目标，或已落后至少
一个周期的目标，在原绝对轴上选出当前序号对应的时刻和下一个时刻。源租约继续
装入下一时刻；同一时刻有 Host 定时器时按原规则共用。当前已经挂起的 IRQ 或更晚
的有效源 arm 保留。只有当当前没有待发源 IRQ 且 Host 期限未到时，才对当前时刻
做一次软件补发。这个步骤仅改变唤醒机会，生成、credit、接收优先级、媒体期限、
帧跳过和 STOP 仍由既有任务和接口决定。新增退休计数 `cadence_arms` 记录实际
因推进安装的源 arm，是总 arm 的子集。

29 项目标 C 测试通过，原生定时器夹具覆盖 10/20 ms 的 45 个连续受阻周期、已挂起
回调、同时到期、超范围和退休换代。243 项 Python 工具测试通过，保留旧 v1/v2
校验，v3 另检查计数属于总 arm。主机覆盖见
`artifacts/ws63-audio/source-cadence-software-20261125-r1/`。

同代 STOP 尾帧的计划消费时刻为 9,557,341 µs。45 序号样本的首末 Host 期限
7,917,341 和 8,367,341 µs 与该播放轴同相。此结果将播放期限列为具体待判别项；
原 Host 合并期限未保存获选来源，仍不能排除接收期限恰好同相。

源码 `a050c94b` 两份 SDK 构建以及最终 ELF 检查通过。预置、周期推进、原 Host
单独装入、双路退休的调用边已核验。组件可写 SRAM 171,676 B，选定 OPEN 调用链
2,928 B。签名镜像 SHA-256 为
`aca03967bf10ed69c056d34c492ad9d62f941d8938d68106e84d80203ee2d4f8` 和
`7e549951ca7b3459ff00bc418c08ca46a62c1ace4ad9eeccb24c35c75d0e536c`。
板端预检确认原资源和 CPU 恢复。首次测试冻结
`tools/ws63_audio/configs/pcm-source-cadence.json`，G301/T305 后接 G305/T301，
每端每轮两段名义 3 秒，40 秒 UART 观察，0 重试。原读取、资源、质量和停止判据沿用。
SDK 记录位于 `artifacts/ws63-audio/source-cadence-sdk-20261125-r1/`。

两轮均按冻结顺序执行，八段源首末生成跨度 2.990236～3.030385 秒。源租约
2,422 次装入对应 2,417 次触发和 5 次取消。四个退休快照共
记录 1,451 次周期推进装入。两轮原质量都失败，STOP、再次 START、RELEASE、
credit2、全应用及运行代码读回通过，2,562 个原生事件均 NORMAL。19 帧 STOP
尾部均消费，32 个正式回调 PCM CRC 独立复算一致。最终 301 保留 T、305 保留 G，
两板资源和观察任务退休，CPU 运行。

| 双角色短测 | 公开提交 | 源跳过 | 领取前过期 | TX 窗口过期 | 有效回调并消费 | 补零 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 上批源预置 v2 | 2,299 | 103 | 786 | 1,090 | 1,054 | 1,305 |
| 本批周期推进 v3 | 2,372 | 40 | 838 | 1,166 | 1,055 | 1,311 |

T301 的跳过 84→23、到期让行 224→81，与源唤醒改善一致。两批源跨度和
Host/RF 条件并非严格配对，保留有限重复的边界。本批仍有 1,204 帧安全退休为
UNCONFIRMED，1 次时钟采样预算失败、1 次 BUSY、2 次公开 Host 迟到拒收。
两组各 16 个同票号采样中，领用前越窗 5→1 条；全量领用前过期却增加 52 帧，
故有限前缀不能作为持续供给改善的证据。

本批 T305/T301 各有 400/384 帧 TX 窗口过期，G301/G305 分别为 190/192。
两轮分别由 T 实际消费 388/381 帧，由 G 消费 140/146 帧。下一轮诊断优先核对这项
跨板角色差异的已生成帧领用延迟及发布余量。保留源周期候选默认关闭和原质量 FAIL；
校准端到端、RF 同包、恢复、普通 SLE 与长测仍需独立验收。

冻结提交 `4d501802`。SDK 索引 2,295 项和实板索引 440 项均匹配。
实板索引 SHA-256 为
`916899ae206a0adf5bc0b1657693d1b3ecf6acc3db95da13872fd51bf77755a1`。
保留原始编译、读回、UART、同票据及失败记录。

```sh
base=artifacts/ws63-audio/source-cadence-hardware-20261125-r1
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 "$base/review-source-cadence.py"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/NEW-source-cadence-accounting.json
```

2026-11-25 缩短已有 Host 唤醒覆盖时的源 flush 前路径

沿用已结束的两轮 `source-wake-once-hardware-20261125-r1`。16 条同票号记录的
Host 入场到 flush 入口为 262～1,128 µs，中位数 302 µs；session refresh 完成到
core 入口为 76～846 µs，中位数 104 µs。四次领用前过窗发生在四段不同的墙钟
区间。当前快照不足以从墙钟中剔除全部抢占，也不能将这些区间归因于单个函数。

原 prepared-TX 顺序先读接收与播放期限。源已排队的同一 Host 调用在 flush 前再次
读取两者，flush 后还要按新状态选择下一唤醒。在显式 `--pcm-source-wake-once`
候选中，正常、已接受的首选 TX 复用本调用刚取得的最早 Host 期限。定时器所有者在
IRQ 排除内确认原 Host 唤醒已装入且匹配，或本轮没有 Host 期限且对应租约已停。
符合条件时先预置下一绝对源目标，Host 租约保持原 token 和时刻。Host 目标过期、
缺失、变化，源目标已到期，或源/Host 合并需重新选择时，立即走原双路选择。源单独
预置不补发唤醒信号。后置正常选择依旧从实时状态读取接收、播放及源期限，STOP
仍进入原 DRAIN 和双路退休逻辑。发送前的会话、安全和接收入口复核照常执行。

本修改只针对已有 Host 唤醒覆盖的窗口。没有新增队列、任务或 credit，也没有移动
源绝对轴、协商时隙、收集截止点或 r1。单轮主机组合使用实际端点、公开 PCM 复制、
有界调度桥和单独的原生定时器 C 测试；内核排程、射频和真实 PCM 交付仍需实板。
29 项 C 测试、239 项 Python 工具测试通过。首轮扩大 CTest 匹配遗漏编译一个旧测试
入口，补齐后重跑；原输出保留。主机与工具日志在
`artifacts/ws63-audio/source-prearm-software-20261125-r1/`。

源码 `05167d0f` 的两份 SDK 和最终 ELF 检查通过。ELF 验证端点走正确的预置入口，
真实 timer1 起动调用存在，原双路选择和 STOP 退休边仍存在。Controller、Host
静态库的有序成员载荷以及协商选项与上一候选一致。组件可写 SRAM 为 171,676 B
（+4 B），选定 OPEN 调用链为 2,928 B；这些是选定静态量。两份签名 SHA-256 依次为
`f180f9b95916d567a094139d40f6698741adef8ade7ad85fa609ec829e85ce11` 和
`55c974452023ea2f8890afc5a9e97cc0624b9d9dd4582bd4d66c67e82ccbd519`。
实板预检确认 301、305 的原资源及两条租约已退休，CPU 恢复。冻结
`tools/ws63_audio/configs/pcm-source-prearm.json` 选定 G301/T305、G305/T301，
每端每轮两段名义 3 秒源、40 秒 UART、0 重试。应用范围仍为
`[0x230000,0x3de000)`，原质量和首异常停止条件沿用。SDK、链接和指令证据在
`artifacts/ws63-audio/source-prearm-sdk-20261125-r1/`。

固定两轮均执行并正常退休。八段源首末生成跨度 2.851485～3.040141 秒。两轮原质量失败，
停止、再次 START、RELEASE、credit2、原生事件全 NORMAL（2,554 个）和装机读回通过。
32 个保留的正式应用回调样本独立复算 PCM CRC 一致，内容、重复和 ISR 应用回调错误为
0。20 帧 STOP 尾部已实际消费。最终 301 保留 T、305 保留 G，两板 CPU 运行，双路
定时器和观察任务的退休检查通过。309 和 E310 本轮无操作。

| 角色互换的有限短测 | 公开提交 | 领取前过期 | TX 窗口过期 | 有效回调且消费 | 补零 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 上批已触发源合并 | 2,369 | 745 | 1,062 | 1,117 | 1,258 |
| 本批预置源目标 | 2,299 | 786 | 1,090 | 1,054 | 1,305 |

本批 1,208 帧安全退休为 UNCONFIRMED，另有 1 次本机时钟采样预算失败。
25 次公开 Host 迟到拒收与补零分别保留。源端跳过 103 个 index，其中反向映射的
T301 跳过 84 个。它们属于生产侧缺口。该板的 224 次到期 defer 包含
107 次仅 dirty、105 次仅 Host 期限、12 次两者同时；目前无法把同比变化归到单个阻塞源。

独立重放保留两份原始质量失败。在各 16 条严格同票号样本中，Host 入场到 flush
中位数 302→296.5 µs，最大值 1,128→1,076 µs；领取前过窗 4→5 条。刷新结束到
core 入口的中位数 104→105.5 µs。有限对照的有效交付减少，候选不推广为默认。
当前记录没有直接统计预置分支命中率，无法把整体差额归因于这一路改动。
校准端到端、RF 同包、持续交付、恢复和普通 SLE 继续按原 M0～M5 验收。

冻结提交 `044095227`。SDK 索引 2,296 项及实板索引 438 项均匹配。
实板索引 SHA-256 为
`a92862fdbc134ba2116d9c9af668cb754fe64693c1bdfc3064a21656dea2a990`。
原装机回读、UART、分代时间、失败和同票号证据见
`artifacts/ws63-audio/source-prearm-hardware-20261125-r1/`。

```sh
base=artifacts/ws63-audio/source-prearm-hardware-20261125-r1
python3 tools/ws63_audio/verify_evidence.py index "$base/evidence-index.json"
python3 "$base/compare-host-path.py"
python3 tools/ws63_audio/source_owner_accounting.py "$base" /tmp/NEW-source-prearm-accounting.json
```

2026-11-25 合并已触发源目标的重复唤醒

独立源 timer1 基准对 2,383 次源生成记录到了 5,436 次源 IRQ。完整的逐目标计数
当时未记录。代码路径可以确认，下次 Host 仍选择同一绝对源目标时，已触发的租约
因 armed 清零而再次装入，过期目标采用 50 µs 的原最小间隔。

`--pcm-source-wake-once` 保留本代次已到期触发的源目标时间。Host 再选择该目标
时跳过原生重装，并保持任何已装入的后续目标。如先前被紧急 Host 事务挡住，且当前
接收或播放已无到期义务，则复用既有任务侧补发机制，每目标至多补发一次。之后沿用
普通 relay 的一 tick 回退与其它任务唤醒。早于绝对时间的回调允许重装。Host 租约
继续为独立的接收及播放义务工作。STOP 清除本代次的触发记录，并按原规则退休两路。

UART 退休记录 `DEADLINE_SOURCE version=2` 增加 `repeat_skipped`。该计数是
已跳过的重装请求次数。两路 arm、fire、cancel 和原通知账仍独立核对。原协议窗口、
credit、r1、2ms、收集截止点及完整应用读回判据保持。两路仍共用现有 ROM timer1 中断。
构建开关默认关闭。主机证据见
`artifacts/ws63-audio/source-wake-once-software-20261125-r1/`。

实现 `9bc14a4a`。23 项 C 测试覆盖提前回调、紧急 Host 工作、重复选择、后续目标及
代次变化，235 项工具测试覆盖新旧退休记录。上一批对照重放逐字节匹配。两角色 SDK
和实际链接审计通过。组件可写 SRAM 为 171,672 B，增量 56 B。选定的 OPEN
调用路径为 2,928 B。两份签名镜像 SHA-256 依次为
`e886ff5a7967341723b6c17ddefad0f988abcf4c2a6a3e8bf217c2d4f166291e` 与
`0cbd2513fca04311d68e691f6a1f8f7f9d7f4c4b96cb901e3c3df997554238e4`。
两板装机前记录已核对双租约与 native 资源均退休，CPU 恢复运行。原 Flash 应用范围
`[0x230000,0x3de000)` 保持。`tools/ws63_audio/configs/pcm-source-wake-once.json`
冻结两次角色互换、每端两段名义 3 秒源、40 秒采集和零重试。继续使用原质量判据。

实际完成 G301/T305 和 G305/T301 两轮。八段源首末生成跨度为 2.989647～
3.031871 秒，40 秒为每轮 UART 观察窗。四个任务侧快照记录了 2,866 次跳过重装。
源的 2,377 次 arm 等于 2,373 次 fire 加 4 次 cancel，Host 的 4,096 次 arm
等于 4,082 次 fire 加 14 次 cancel。9,258→6,455 次是两路合计 fire 的变化。
两路计数与原通知账一致，每个快照的实际句柄各自独立，均已退休。

| 两板换角色的短测 | 生成并提交 | 源 fire | Host fire | 领取前过期 | TX 窗口过期 | 正式交付并消费 | 补零 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 上批独立源定时器 | 2,383 | 5,436 | 3,822 | 862 | 1,164 | 1,049 | 1,285 |
| 本批合并重装 | 2,369 | 2,373 | 4,082 | 745 | 1,062 | 1,117 | 1,258 |

16 条同票号记录均由新源定时器提前 1,724～9,917 µs 装入。IRQ 回调后至 Host
入场仍需 391～3,144 µs，4 条在领取时过窗。首次越过截止点的阶段为 Host 入场
至 flush 入口 1,128 µs，安全检查 860 µs，session refresh 完成至 core 入口
846 µs，flush 入口至 session refresh 完成 798 µs。这些时间包含抢占及等待。
两轮原质量均为 FAIL，开关保持默认关闭。短测的计数变化保留作下一步分析，持续
交付仍待达标。

1,307 帧走安全退休，状态 UNCONFIRMED。记录了 2,550 个 NORMAL 原生事件和
23 帧实际消费的 STOP 尾帧。32 个正式回调的 PCM CRC 独立复算一致，内容、重复
及 ISR 应用回调错误为零。再次 START、RELEASE、credit2、安全门与整应用和
运行代码读回通过。最终确认两板源触发时间为零，SSAP／LLCP／HCI 与观察任务均
退休，CPU 运行。23121301 保留 T、23121305 保留 G，23121309 本轮无设备操作。

冻结提交 `fc54372cb`。SDK 索引 2,377 项全匹配，SHA-256
`b0a26f45106be22d38477a060a94cd89eded60945d0a3f8ac2ad770a031731f5`。
实板索引 436 项全匹配，SHA-256
`02968703ad4e495ea33e3c0f65cc1446f7ee2265d9542b3bb429ad96237bbdcd`。
原始读回、失败判据、UART 和逐票记录均已保留。本轮范围为两板短测，RF、校准、
普通 SLE 和长测验收保持开放。

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-wake-once-hardware-20261125-r1/evidence-index.json
python3 artifacts/ws63-audio/source-wake-once-hardware-20261125-r1/compare.py
```

2026-11-25 独立的绝对源唤醒

复核上一批八份停止后的 TX 计数，1,108 次窗口过期中，832 次在适配器领取完整
SDU 时已超期，122 次在取钟阶段越过原截止点，70 次为其余选择超期，84 次在
原生发布阶段。四个可逐票关联的领取前失败，原 timer start API 分别在源应到后
927、2,033、926、1,767 µs 才进入。该组观察不能覆盖整个失败总体。

原 Host 每次为源、接收和播放的最小期限只保留一个 timer1 软件租约。若最小值
属于接收或播放，源只在下次 Host 选择时才可能被实际装入。显式
`--pcm-source-timer` 使用同一 timer1 管理器的第二个软件租约，让绝对源期限
和 Host 的接收／播放期限同时等待。源、Host 期限相同时由原 Host 租约发出一次
唤醒。任一未变化的已装目标保留原 token。现有源准入、Host 串行所有权及接收
优先级继续执行，源定时器到期只发布既有期限信号。64 位绝对时间不来自相对累加。

WS63 SDK 配置为 timer1 提供六个软件槽。实际可用槽仍由原厂
`uapi_timer_create(TIMER_INDEX_1)` 决定，分配失败阻止启动。新旧租约共享
原厂硬件 IRQ 和排程管理器。STOP/DRAIN 使用原 Host 租约并停掉源租约，整体取消
会在撤销两路准入后分别尝试停止；原生 stop 失败保留债务并阻止再次 START。
两路 token 分属不同范围，旧 Host 唤醒序列仅录 Host，逐源报文可关联任一路的
实际启动和到期。退休输出将分列两路 arm、fire、cancel，通知总数必须与两路 fire
之和一致。

实际 C 主机模型验证早到 Host IRQ 后即使 Host 没有再次执行，原源目标仍已装入，
以及 Host 改期、相同目标合并、错误 owner/代次、旧回调和部分开始／停止失败。
模型的 timer1、调度器和时钟由夹具提供。原无线参数、收集截止、r1、2ms、缓存、
credit 和接收判据保持。原始软件记录在
`artifacts/ws63-audio/source-deadline-lanes-software-20261125-r1/`。

实现 `923aef17f`，构建入口及退休读回 `6abe647f`，链接审计 `5b7b4863`。
24 项 ASan/UBSan C 测试、260 项工具测试通过，上一批 UART 重放逐字节相同。
首次 SDK CLI 因新开关未纳入隔离配置白名单退出，首次编译后的 ELF 则暴露了
共用 timer1 ROM 调用和停止 helper 的审计缺口。修正审计后原 ELF 可原样重放，
最终两种角色的 SDK 均通过。原始失败、双 SDK、Git 路径和有序厂商库成员复核在
`artifacts/ws63-audio/source-deadline-lanes-sdk-20261125-r{1,2,3}/`。

两份固件签名 SHA-256 依次为
`73077f995c7ef51b72fe10f85aca43d025243e254d82f5b374cd382a393dccf4` 与
`c0e323f368e48f386f5c38a9495a11d7cfaa9edd2598dfad1b28a7060fd248e4`。
组件可写 SRAM 为 171,616 B，增量 184 B。选定 OPEN 调用路径仍为 2,928 B。
两板重新确认已跟踪资源退休、CPU 运行。应用区写入和读回仍为
`[0x230000, 0x3de000)`，沿用逐板分区表与备份的校验。
`tools/ws63_audio/configs/pcm-source-timer.json` 固定两板互换角色、每端两段
名义 3 秒源、40 秒观察、零重试。保留原 PCM 质量判据，增加双租约退休点检及通知对账。
固件准备完成，实板结果另记。

固定 G301/T305 和 G305/T301 两轮均完成，零重试。8 段源的实际首末生成跨度为
2.988988～3.029985 秒，40 秒用于 UART 观察。四个退休快照的 Host／源实际
timer1 句柄均分别为 `0x18045c`、`0x180470`，同一个六槽管理器内的索引 1、2。
各快照两路 active、armed、fault 均为零。Host 3,868 次 arm 对应 3,822 次 fire
与 46 次 cancel。源 5,440 次 arm 对应 5,436 次 fire 与 4 次 cancel。两路 fire
与原通知账一致，记录未覆盖每一个目标的重复装入次数。

末代共有 16 条从收集窗口到同票号 timer start、IRQ 的关联。16 条均为新源租约，
API 提前 798～10,038 µs 已返回，记录中的 IRQ 回调比绝对目标晚 39～219 µs。
上一批同样 16 条中 12 条提前返回，4 条在目标后才开始。本批仍有 4 条在领取时
过窗，均已经提前启动。发生跨窗的区间包括 Host 入场至 flush（1,258、1,187 µs）、
生成时刻查询返回至安全查询开始（854 µs）、更新前置检查（793 µs）。后两项跨越
墙钟包含抢占和其它等待，不能按检查函数的 CPU 占用处理。上述 16 条的 IRQ 回调
至 Host 入场墙钟为 376～3,316 µs。独立设置可提前装入源目标，仍需处理到期后
的串行 Host 等待，以及一个绝对目标可能被反复安装而产生的额外唤醒。

| 两板换角色的短测 | 生成并提交 | 正式交付并消费 | 补零 | 领取前超期 | TX 窗口超期 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 上一批共用定时器 | 2,398 | 1,111 | 1,258 | 832 | 1,108 |
| 本批独立源定时器 | 2,383 | 1,049 | 1,285 | 862 | 1,164 |

新候选未显示持续交付收益，两轮原质量均 FAIL，开关保持默认关闭。本批 1,218
次安全退休仍为 UNCONFIRMED，另有 1 次本地取钟拒绝。2,546 个记录的原生事件
均为 NORMAL，所有 18 帧 STOP 尾帧均实际消费。32 个正式回调 PCM CRC 独立复算
一致，内容、重复和 ISR 应用回调错误均为零。正常再次 START、RELEASE、credit2、
全部原安全检查、完整应用和运行代码读回通过。最终 23121301 保留 T、23121305
保留 G，两板任务和观测钩子均已退休，CPU 运行。23121309 本轮无设备操作。

冻结提交 `337f0e5d4`。SDK 索引 2,286 项全匹配，SHA-256
`0d727eda6c4cee58b658a07c0e2e94d23434515ac7945aeb80e8eaf0e9372b7e`。
实板索引 436 项全匹配，SHA-256
`98fb71a16ac04ccdb28206b38ba3f38458fa26347779df3530a86b730d7969bc`。
原始失败、UART、逐票时间及独立统计均保留。阶段短测没有执行 RF、校准时延、
普通 SLE 或长测验收。

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-deadline-lanes-hardware-20261125-r1/evidence-index.json
python3 artifacts/ws63-audio/source-deadline-lanes-hardware-20261125-r1/compare.py
```

2026-11-25 派发至原生成时刻查询返回的调度取证

`--pcm-preclaim-irq` 在现有五点取证和 TX IRQ 记录配置上启用。只有通过 Host、
流代次、票号及 post 检查且命中前四源作业才借用已有 IRQ／任务切换记录器。开始位于
核心持锁派发内，结束位于平台查询原生成时刻返回时。结束读钟同时作为原有第一点，
后续正常 TX 取证仍使用原领取后的独立区间。原发布、收集和资源规则保持。

提前拒绝会关闭自己的观测窗口，Host 退出另有清理。已有第三方 hook 保持其所有权。
每代最多四条，退休后以 `CYCLE_PRECLAIM_SCHED` 输出。记录 outer IRQ、Host 离开
时间和各自最大区间。两类时间可重叠，重放给出合计上下界和最大区间能否覆盖原截止点。
没有顺序一致的时刻、有效 hook 或对应领取记录时，不结案资源或空口结果。

主机用真实 C 记录器和夹具时钟测试正常关闭、提前退出、两类重叠计数、外部 hook
及随后对同票正常采样。源码及实验输出沿用单独固件和只读重放。
`artifacts/ws63-audio/source-preclaim-irq-software-20261125-r1/` 保存软件原始验证。

后段观测仍启用，在原 TX 返回后开始。异常未经过原生成时刻查询时，Host 在该后段
开始前关闭属于自己的早期观测，原点不补造。7 项 ASan/UBSan C 测试及 207 项工具
测试通过，原五点实验重放一致。第一次 CLI 的不必要排除已修正。随后首次 ELF 审计
失败是因为关闭函数带编译器 `.constprop` 后缀。按实际唯一 FUNC 重放通过，同一
业务源码的两份完整 SDK 在 `b3209204c` 重新构建，全套审计通过。

两板现场分区表与原 4 MiB 备份相同。应用分区为 `[0x230000, 0x470000)`。
两份镜像分别 1,757,760 B、1,757,824 B，写入和逐字节回读覆盖
`[0x230000, 0x3de000)`。只读核对新增扇区 `[0x3dd000, 0x3de000)` 全为 FF，
已分别保存该扇区和完整分区表。组件可写 SRAM 171,432 B，增量 1,428 B，
静态选定 OPEN 路径仍为 2,928 B，运行峰值另测。

`tools/ws63_audio/configs/pcm-source-preclaim-irq.json` 固定 G301/T305、G305/T301
各一轮、每板名义两段 3 秒源、40 秒观察、零重试。320B/10ms、加密、无线时隙、
缓存、取钟及收集配置沿用五点版本。每板需取得八条实际闭合到原生成查询的调度
窗口，原生命周期、资源及读回门限仍生效，质量仍按原判据。

两次受控启动共保留 32 条闭合到原生成时刻查询的调度记录，末代与原收集窗口逐票
关联 16 条。4 条记录观察到 IRQ 与 Host 离开，观测窗口 594～957 µs。对应最大外层
IRQ 均为 47，两个实际候选 ELF 都将记录中的 `0x14d400` 解析为
`dts_osal_gle_isr`。有同票收集记录的 3 条全部按时领取，余量 1,615～1,997 µs。
T301 票号 299 的派发至查询返回为 991 µs，hook 窗口为 957 µs，累计 IRQ 334 µs、
Host 离开 474 µs。两者允许重叠，合计时间的保守区间为 474～808 µs。窗口还包含
记录开销和未测区段，剩余时间不视为纯 CPU 耗时。

| 轮次与板号 | 票号 | 首次跨窗区间 | 区间墙钟 | 领取结束余量 |
| --- | ---: | --- | ---: | ---: |
| 1 G301 | 307 | 安全查询返回至更新检查开始 | 775 µs | −618 µs |
| 1 G301 | 309 | Host 进入至 flush 开始 | 1,079 µs | −1,244 µs |
| 2 G305 | 307 | 更新检查返回至原生领取读钟 | 820 µs | −600 µs |
| 2 G305 | 308 | session refresh 返回至 core 入口 | 889 µs | −994 µs |

这 4 条的派发至原生成查询返回为 78～85 µs，hook 没有记录 IRQ 或任务切换。
上一批在这段区间跨窗的两个样本本批未复现。新证据只确认调度可拉长这段时间，
尚不能解释历史两个过窗，也不能将当前四个过窗归因于 GLE IRQ。下一步需要从本批
过窗区间入手，沿已有 Host 时序和收集预算核对等待，避免直接调 IRQ 优先级或删除
实时检查。源供给与空口、正式交付、消费和资源退休继续分账。

两轮均完成，零重试，原 PCM 质量均为 FAIL。八段源的首末生成跨度为
2.988972～3.039891 秒。共生成并提交 2,398 帧，正式交付并消费 1,111 帧
（355,520 B），补零 1,258 次。安全退休 UNCONFIRMED 1,290 次，发送窗口过期
1,108 次，取钟拒绝为零。STOP 尾帧 18 帧全部消费；2,552 个原生事件记录为
NORMAL。内容、重复及 ISR 应用回调检查均无错误，32 个已保存正式回调样本的 PCM
CRC 独立复算匹配。补零仍未逐帧闭合。40 秒为观察窗口。

两轮同线协商、通道保留后的再次 START、最终 RELEASE、credit 归还至 2、资源
退休、整应用逐字节读回、SRAM／TCM 代码和 GLE 注册指针读回均通过。最终只读检查
确认 SSAP／LLCP／HCI 和连接任务空闲、观测钩子退出、CPU 恢复运行。23121301
保留 T，23121305 保留 G，23121309 本批无设备操作。没有本批 IQ、RF CRC 或唯一
空口关联。当前仍需完成正式交付率、校准时延、安全恢复、普通 SLE 和长测验收。

实现 `41d1be813`、观测共用 `8461a6d66`、构建 `b3209204c`、
硬件冻结 `2f30f7197`。node1/T、node2/G 的签名 SHA-256 依次为
`359bf7e292bdb98b1549b829c5656949a2f687f29b7913e2d762a3c4a796ae8c`、
`d3c24185985a1d6693dee9f7ed2f7fc8ddb37b2b30bbd2b66a1f90a847916606`。
SDK 索引 2,275 项全匹配，SHA-256
`a0db009ce08c7eb5a3a4c5f477f4c41ad722dc5525611911748d9b67814f955d`。
实板索引 476 项全匹配，SHA-256
`1d9b9d376f7254d4c77983e08fcdff7ce88eb8e50959b931ca57dbdaf7180c73`。
两轮原始 UART、生产回执、独立逐票总结及计数见实板目录。

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-preclaim-irq-hardware-20261125-r1/evidence-index.json
python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-source-preclaim-irq-02-g305-20261125-r1 --output /tmp/ws63-preclaim-irq-replay.json --preclaim --replay-current
python3 artifacts/ws63-audio/source-preclaim-irq-hardware-20261125-r1/summary.py
```

2026-11-25 领取前五个边界的固件取证候选

显式 `--pcm-preclaim-trace` 叠加在已保留的加密 BODY MEDIA、源所有者及 core dispatch
配置上。每代前四个有派发见证的源作业沿原路径记录五点。第一点在完整公开槽原生成时刻
查询成功后。第二、三点括住实时父安全查询。第四、五点括住参数更新前置检查，包括
有绑定时的时间线查询。原 timed SDU 入口仍用其原本的两次读钟定义领取，不挪动截止点。
切换版 timed 包装及调用之间的等待仍由相邻时刻的剩余区间表示。

沿用同一 Host、父连接、流代次、票号及 post 身份。其他票号、任务和 ISR 不读钟。
每票最多五次额外 TCXO 读，时钟回退或点位错误记录为无效。先到点才退出的路径有
部分记录，缺失点不能作为已经越过哪一步的证据。完成的五点可与原实际领取括号闭合。
无新增 PCM 存储、发送重试或通知，正常活动期间无输出，仅 STOP 退休后输出有界行。
有界前缀有探针开销，数据是本机墙钟而非 CPU 独占耗时或时钟误差界。

5 项 ASan/UBSan 实际 C 测试及 206 项相关工具测试通过。前者在受限环境关闭
LeakSanitizer 扫描。保存首次 ccache 只读失败和绕过缓存后的验证，见
`artifacts/ws63-audio/source-preclaim-trace-software-20261125-r1/`。
SDK、固件与板端结果独立验收。

构建源 `4e8174ca7` 的两份 SDK 已通过全部审计。初次 ELF 的两个括号误判来自 GCC
的共用尾调用及逆地址成功分支，按实际分支重放同一 ELF 后关闭误判。保留初次失败。
两份生产源码与 Git 逐文件一致，同上批 Host／Controller 库成员一致。组件可写 SRAM
170,004 B，增加 628 B。已选 OPEN 静态路径 2,928 B，运行峰值另测。额外 15 项
相邻 C 测试通过，含 20ms 公共后端模型，后者不计入 640B 实板验收。

`tools/ws63_audio/configs/pcm-source-preclaim-trace.json` 固定 G301/T305、G305/T301
各一轮，每端名义两段 3 秒源，观察 40 秒，零重试。保持 320B/10ms 加密、缓存、
无线和 TX 取钟配置。两份镜像分别 1,756,992 B 与 1,757,056 B，实板写入及回读
限于既定应用扇区 `[0x230000, 0x3dd000)`。每板应有 8 条完整时间记录，且须通过
原生命周期、内容和资源安全门。质量仍使用原判据。

两轮完成，零重试。每端八条完整记录，共 32 条，两轮原 PCM 质量均为 FAIL。
逐票核对原收集窗口及领取括号后，末代交集 16 条，其中 5 条在领取时已过截止点。

| 轮次与板号 | 票号 | 首次跨窗区间 | 本机墙钟 | 到领取结束的余量 |
| --- | ---: | --- | ---: | ---: |
| 1 G301 | 303 | 安全查询返回至更新检查开始 | 796 µs | −595 µs |
| 1 G301 | 304 | session refresh 返回至 core 入口 | 840 µs | −851 µs |
| 2 T301 | 302 | Host 进入至 flush 进入 | 1,164 µs | −1,116 µs |
| 2 T301 | 304 | core 派发至原生成时刻查询返回 | 775 µs | −598 µs |
| 2 G305 | 308 | core 派发至原生成时刻查询返回 | 746 µs | −717 µs |

同一 16 条中，实际安全查询括号为 6～35 µs，参数更新检查为 18～476 µs。
5 条的最早跨窗区间没有落在这两个已实测检查括号内。最长的更新检查属于 G305
票号 307，检查开始时仍有 2,697 µs，最终按时领取。4 条有关联的晚启动定时器 API，
G305 票号 308 则有提前启动见证。
这些记录把原来合并的领取前间隔分开了。core 派发至查询返回仍包含原持锁派发观察、
放锁、进入平台及公开槽查询，CPU、任务等待和 IRQ 的细分尚未取得。

两轮共产生并提交 2,410 帧，1,134 帧正式交付且消费（362,880 B），1,246 次补零。
原生安全退休 UNCONFIRMED 1,272，发送预算过期 1,133，取钟拒绝 5。原质量保留
FAIL。各源实际首末跨度为 2.989952～3.031812 秒，40 秒仅为观察窗口。
2,542 个原生事件记录为 NORMAL。内容、重复及 ISR 应用回调检查均无错误，32 个保存
的正式回调样本 CRC 独立重算匹配。22 帧 STOP 尾帧全部消费，通道正常再次 START 和
最终 RELEASE，两板 credit 归还至 2，资源退休、整应用及运行代码回读通过。
最终 23121301 保留 T 应用，23121305 保留 G 应用，两板 CPU 运行。

node1/T 和 node2/G 的签名 SHA-256 分别为
`941e768acd939a91a7a2543856d076e14cc973972888f3a55fa13631f0c091c1`、
`b011117d5616948208bf46bd864c80220d3d702a4515c24ebb65c8debdd03d12`。
SDK 索引 2,272 项全部核对，SHA-256
`abde76af97c1e2873dcbbae26ac778b5db6813520a2c775bb79f15ab10ef2dd7`。
实板索引 467 项全部核对，SHA-256
`4e2fd64f0b2aaeaaed3b5d6280a3bc8e36c1979dff0992e7c153c6ffb6d0b325`。
本机时序取证之外，空口、校准时延、安全恢复、普通 SLE 和长测验收仍未完成。

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-preclaim-trace-hardware-20261125-r1/evidence-index.json
python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-source-preclaim-trace-02-g305-20261125-r1 --output /tmp/ws63-preclaim-trace-replay.json --preclaim --replay-current
python3 artifacts/ws63-audio/source-preclaim-trace-hardware-20261125-r1/summary.py
```

2026-11-25 同一票号在领取完整 SDU 前越过截止点

在源码节点 `88606e1a2` 后新加入离线 `--preclaim`。它从原 campaign 重放选定的
冷启动，按板号、父连接、流代次、票号、Host post 及源索引核对已有时间戳。依次比较
源应到、实际生成、Host 进入、flush、session refresh、core 进入、core 决定提交及
完整 SDU 的领取括号，与当次原收集窗口的截止点比较。恰等于截止点仍满足原守卫；
没有分配窗口时保留 UNKNOWN。当时没有取证的票号不从相邻记录补齐。

复跑 empty-ingress、source-overdue-release、tx-timeout-fallback 各两轮共 12 份
UART。旧观察器结果逐轮一致，6 轮原 PCM 质量均为 FAIL。末代 first4 交集为
48 帧，其中 7 帧实际领取已过窗。最新取钟回退批次贡献 16 帧交集和其中的 4 帧。
最新批次共计 777 次领取前过期，除上述 4 帧外，逐票详细阶段尚未知。

| 第一对跨窗时间戳 | 三批完整样本 | 最新批次 | 跨越区间的本机墙钟 |
| --- | ---: | ---: | --- |
| core 决定提交 → 开始领取完整 SDU | 4 | 3 | 870～942 µs |
| session refresh 完成 → core 入口 | 2 | 0 | 946、964 µs |
| PCM 生成完成 → Host 入口 | 1 | 1 | 2,093 µs |

三批中的 7 帧，6 帧有同 token 的定时器启动 API 在源应到后才进入，另 1 帧是
G305 ticket 308，API 提前启动且回调只比源应到晚 44 µs，此帧仍晚领取 592 µs。
同一票号可同时有不同阶段的等待，定时器见证不提供实际唤醒因果或 IRQ 屏蔽上界。

两份已烧写 ELF 的 SHA 与保存的反汇编匹配。各 17 条调用边核对了
core 提交之后的实际路径，涉及公开槽原生成时刻查询、父连接及加密准入、
BODY 格式与参数切换时间线，随后进入 timed SDU 的两次真实领取读钟。内部 shape
验证在这两次读钟之后。现有 IRQ 成本窗口从领取之后开始，无法用于给前面 870～942 µs
分责任。后续对这段区间单独核对实时安全查询、切换前置检查及任务／IRQ 等待；全量
源迟到仍沿原定时器与 Host 路径排查。保留明文／加密准入、原截止点和正式交付判据。

本次 245 项工具测试通过，新增边界、同票身份冲突和 UNKNOWN 回归。未构建新固件、
未进行新实板轮次。原始输入引用、派生结果、同时代 ELF 证据及失败的初次版本识别
尝试保存在 `artifacts/ws63-audio/source-preclaim-replay-20261125-r1/`。
索引 68 项逐一通过，SHA-256
`5d674f0cd628e9413da1066a3c89a8fcd548fa6f3581cfd86890246fa70d217b`。

```sh
python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-tx-timeout-fallback-02-g305-20261125-r1 --output /tmp/ws63-preclaim-new.json --preclaim --replay-current
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-preclaim-replay-20261125-r1/evidence-index.json
```

2026-11-25 T 端取钟超时回退候选

到期源请求 v2 的 167 次 CLOCK_SAMPLE 都发生在 T 端、收集窗口选择前。现有四条
拒绝前缀没有覆盖这些取钟事件，无法细分原请求等待未完成与 1ms 样本跨度超限。
此前的全方向 Controller 优先和续读请求候选保留旧结果。本次仅在 T 端当前所有者
的周期 BODY 上，在原 Host 取钟返回 TIMEOUT 且原 SDU 总期限有效时，读取一次
现有 Controller 副本。G 端取钟、源原点、正常 TX、RX 取钟均沿用原路径。

候选使用现有副本的父连接代次、当前参考、样本括号及年龄检查。取到副本后读取同一
板 TCXO，并用原 SDU receipt 选择原所属收集组。窗口选择、原生发布守卫、credit
和安全退休继续生效。取不到副本则保留原超时，未安排第二次装载。该候选通过显式
`--pcm-tx-clock-fallback` 隔离，默认关闭。此批媒体参数沿用双向加密 320B/10ms
候选的缓存、r1、2ms 条件、无线时隙与 credit。

`TX_CLOCK_TIMEOUT_FALLBACK` 分开记录尝试、有效副本和原生发布接受。后者属于本机
动作，空口结果和正式应用交付独立验收。退休后输出最多四条接受、四条拒绝的
`TX_TIMEOUT_COPY_POINT`。保留原副本括号，并记录当前查询时刻；样本可能早于
PCM 入站，取钟阶段的末段墙钟以查询时刻至实际观察时刻计。

主机使用 CMake/CTest 的 `TX_timeout_strict_copy_retains_collection_window` 及原
取钟、收集窗口测试。验证 T/G 和借用所有者限制、原接收时间和窗口、失效副本、
已过期、无 credit 及最多一次发布。Python 走实际 UART 解析入口，核对有界前缀、
身份、查询时序及缺证据时的失败。SDK 构建另保存最终 ELF 调用证据。当前小节的主机
测试不构成两板性能或物理时钟误差界；实板原质量判据和历史结果保留。

冻结构建源为 `825c7087`。两份 SDK 构建、组件源码逐文件对照、最终 ELF 调用和
Host／Controller 库成员对照均通过。两端按各自镜像使用同一应用扇区范围
`[0x230000, 0x3dd000)`，分别为 1,756,352 B 和 1,756,416 B。静态
可写 SRAM 169,376 B，较 v2 多 192 B。完整构建命令、成员清单和有界静态栈审计见
`artifacts/ws63-audio/tx-timeout-fallback-sdk-20261125-r2/`。主机最终复跑
10 项 ASan/UBSan 和 234 项工具通过。受限执行环境无法运行 LeakSanitizer，
最终 C 复跑关闭其泄漏扫描。第一次调用中漏列的 BODY 参数已单独修正；保留 CLI
拒绝记录及旧批重放结果。

以 `tools/ws63_audio/configs/pcm-tx-timeout-fallback.json` 冻结先
G301/T305、后 G305/T301，各一轮。每轮两段名义 3 秒源，UART 观察 40 秒。
前一轮的原生资源、正式内容、信道图、候选身份、应用读回及取钟账目通过才能继续。
零追加轮次。历史 v2 仅用于对照阅读，结论保留原质量判定。

两轮均完成，原质量均为 FAIL，诊断安全检查全部通过。每台板的两段源以本机首末生成
时刻计，八段实际跨度 2.985894～3.040272 秒。40 秒为 UART 观察窗口。

| 角色 | G 正式交付并消费 | T 正式交付并消费 | T 回退尝试／有效副本／原生接受 |
| --- | ---: | ---: | ---: |
| G301/T305 | 281 | 287 | 39／39／1 |
| G305/T301 | 162 | 412 | 96／96／0 |

2,410 帧生成并公开提交，1,142 帧正式交付并消费（365,440 B），1,230 次补零。
1,294 次原生安全退休为 UNCONFIRMED，1,114 次本地收集或发布窗口过期，2 次
CLOCK_SAMPLE 均发生在 G。过期中 777 次在领取完整 SDU 时已经过窗，159 次在取钟
观察点跨窗，其余 178 次落在后续选择或原生发布边界。T 端 135 次有效副本中仅 1 次
通过原生发布，身份为 T305 的 stream 2、ticket 484、目标 counter 511。两轮 T 端
的拒绝均为窗口过期，不能把这 134 次未发布的帧进一步逐帧归到某个具体等待点。
当前取证仍不能细分原 Host 锁存未就绪与原样本跨度超限，也未把这个 ticket 与对端
回调或空口包关联。

历史 v2 为 1,136/2,383 帧正式交付，本批为 1,142/2,410（47.39%）。两批为分别冻结
的短测，均低于目标。回退保留为默认关闭的隔离候选。下一段排查优先缩短完整 SDU 进入
Host claim 之前的实际等待；历史窗口与截止时间继续作为对照。

2,544 个原生事件均报告 NORMAL，18 帧正式交付的 STOP 尾帧全部消费。再次 START
复用通道、最终 RELEASE、资源退休、credit 恢复至 2、两板完整应用写入范围和实际
运行代码读回均通过。内容、重复、ISR 应用回调错误为零，独立重算 32 个保存的正式
回调 PCM 样本 CRC 均相符。最终 301 保留 node1/T 应用，305 保留 node2/G 应用，
CPU 运行且记录的旧会话资源静止。此次 RF 解码包与唯一 RF 关联均为 0。

取证复核将父连接生命周期的回退计数与全部退休 stream 核对，末代
`SERVICE_TIMING_SCOPE` 仅用于核对末代。回放四份原 UART，结果与本机提交及接受数
闭合。原控制结果和安全复核保留，234 项工具测试复跑通过。原始记录、全量回读和
`accounting.json`、`finite-comparison.json`、`retired-ledger-replay.json` 位于
`artifacts/ws63-audio/tx-timeout-fallback-hardware-20261125-r1/`。

| 签名应用 | SHA-256 |
| --- | --- |
| node1/T | `9fcc046ac360139a535cc0edaaf832c002a3a170b344644fc1ba4eb5695b4607` |
| node2/G | `671d3607af2e1cd2a74c41c540e09c5e5d08eebc96c867ca2c6e76a27feb1fd8` |

SDK 证据索引核对 7,233 项，索引 SHA-256
`34df4b27b2984ab481e9039ff405d8c4ac48fffce20e6adec17ec77c235b22de`。
实板证据索引核对 474 项，索引 SHA-256
`0541eda6d9cd4824694852c97f0470dde8df80b0f4b01f53a9af6bc988e0414b`。

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/tx-timeout-fallback-hardware-20261125-r1/evidence-index.json
PYTHONPATH=tools/ws63_audio python3 artifacts/ws63-audio/tx-timeout-fallback-hardware-20261125-r1/retired-ledger-driver.py
```

两条命令均为只读。RF 封装、校准时延、受控安全恢复、普通 SLE、第三方、长测、
高格式和 AUTO 等 M0～M5 验收保持开放。

2026-11-25 到期源请求 v2 的两板结果

`05ff06c8c` 实现，`be7929c6b` 冻结。G301/T305、G305/T301 各执行一轮 320B/10ms
双向加密，零重试。八段源实际首末跨度 2.984134～3.020463 秒，40 秒仅 UART 观察。
两轮原质量均为 FAIL。

| 角色 | G 正式交付／消费 | T 正式交付／消费 | 补零 | 到期源请求 |
| --- | ---: | ---: | ---: | ---: |
| G301/T305 | 189 | 384 | 616 | 348 |
| G305/T301 | 198 | 365 | 624 | 370 |

2,383 帧生成并提交，1,136 帧正式交付并消费（363,520 B），1,240 补零，24 个源序号
跳过。1,299 次 TX 安全退休为 UNCONFIRMED。916 次收集窗口过期中，532 次进入
claim 已迟，181 次取钟阶段跨过期限，余 203 次落在其他选择或发布边界。另有 167 次
取钟拒绝及 1 次 BUSY。取钟拒绝均发生在 T 端，T305 96 次、T301 71 次。

718 次 v2 请求纳入原 Host 退休唤醒，真实 timer 触发、事件总账分别核对。切除 v1
额外的提前事件写入后，正式交付从 1,077/2,397 到 1,136/2,383；空 RX 基线为
1,155/2,410。三批均是分别固定的短测，仍未验证持续交付收益。两轮同板时钟下，T 端
源到期至生成入口平均 1.69～1.80 ms，G 端 0.92～1.06 ms；这些均值包含调度和抢占。
下一步应分开定位 T 端取钟拒绝与 claim 前的等待，不能将现有提示计数等同于帧归因。

两轮安全门全通过，2,544 个原生事件正常，21 帧已正式交付的 STOP 尾帧全部消费。
STOP 后保留通道再次 START、最终 RELEASE、credit 恢复至 2、完整应用区及实际运行
代码读回、最终资源退休和 CPU 运行均有记录。301 保留 node1/T，305 保留 node2/G。
内容、重复和 ISR 应用回调错误均为零，32 个保存的正式回调样本由独立 CRC 重算匹配。
本批未操作 309/E310，空口身份、校准端到端时延、异常恢复、普通 SLE、第三方和长期
质量验收保持开放。

`artifacts/ws63-audio/source-overdue-release-hardware-20261125-r1/` 保存 UART、读取
记录、`accounting.json`、`finite-comparison.json`、两轮观察器原判据一致的重放及
独立逐字节对账。完整性索引 477 项，SHA-256
`ed2ad02e9317eb9d37cf06a31a0d31815ae3a35129ce3163ff5794b6168dabd0`。SDK 索引
7,077 项，SHA-256 `174e0fe494fb737c24ba648c9bf523c5bc709884eb5e5e6e4b1b5e7c44264ad0`。
两端组件可写 SRAM 169,184 B，与 v1 相同，整机动态峰值另计。签名镜像如下。

| 节点 | 大小 B | SHA-256 |
| --- | ---: | --- |
| node1 | 1755456 | `50bd9c6e84fce7a18eec7fb10c451f07740f9c1974dca216f77e8f09a3a267e2` |
| node2 | 1755520 | `253178cb180fe483dbd55714f92265e4eb8a7840327082f0b52618881c0b5b8f` |

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-overdue-release-hardware-20261125-r1/evidence-index.json
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-overdue-release-hardware-20261125-r1 /tmp/ws63-overdue-v2-replay.json

2026-11-25 将到期源请求交给 Host 退休发布

到期的独占源目标仍走原 timer1 arm。执行中的 Host 项只保留现有 deadline 理由，
`pending=0` 以后由原发布路径统一通知生产任务，去掉 v1 还在占用项时的额外写入。
同目标最多请求一次；原 timer 回调和超时回退仍有效。没有提前生成、启动另一个
Host 项、改变 RX/播放优先级或延长窗口。

`pcm_source_overdue_wake_version=2` 报告已保留的请求数，它是已有退休 `rearms`
的子集，不能再次计入总事件写入。原 v1 仍按独立 `signals` 规则读取和复盘。
定向 ASan/UBSan C 30 项、工具 191 项通过。真实 work/endpoint 模型断言有一个
退休唤醒且没有额外信号或 timer IRQ；去掉保留位的副本未取得预期退休唤醒。原 v1
实板账独立重算一致。首份 v2 工具回归捕获报告前缀的正则转义错误，修正后原 v1
及 v2 检查均通过。证据见 `artifacts/ws63-audio/source-overdue-release-software-20261125-r1/`。

双 SDK 实际链接检查核对源请求入口及原 timer start，源请求函数无直接 EventWrite。
两板 v1 当前镜像、完整应用区回读和资源退休均通过。固定配置
`tools/ws63_audio/configs/pcm-source-overdue-release.json` 继续 G301/T305、G305/T301 各
一轮，320B/10ms 双向加密，每板两段名义 3 秒，40 秒仅观察，零重试。原发收窗口、时隙、
缓存、r1、credit 和安全门不变，写入范围 `[0x230000,0x3dd000)`，只操作 301/305。
源码、SDK 镜像和预检记录见 `artifacts/ws63-audio/source-overdue-release-sdk-20261125-r1/`
与 `source-overdue-release-hardware-20261125-r1/`。

2026-11-25 已到期源目标唤醒 v1 的两板结果

`e27553cd8` 实现，`a5d5e6e25` 冻结。G301/T305、G305/T301 各执行一轮 320B/10ms
双向加密，零重试。八段源首末实际跨度 2.989749～3.040207 秒，40 秒仅 UART 观察。
两轮原质量判据均为 FAIL。两轮分别交付并消费 555 和 522 帧，总计 2,397 生成并提交、
1,077 正式交付并消费（344,640 B）、1,294 补零、20 源序号跳过。32 个保存的正式回调
样本经独立重算 CRC 匹配，内容、重复和 ISR 应用回调错误均为零。

1,231 次 TX 安全退休为 UNCONFIRMED，1,043 次窗口过期（进入 claim 前 622、取钟
阶段过期限 159、其他选择或发布边界 262），另有 123 次本机取钟拒绝。四端 Host
提示分别为 114、197、205、152，共 668 次，真实 timer 通知与原生触发另行对账。
该工作机制确实运行，有限且未交替的两批结果未验证交付收益。相比空 RX 批次的
1,155/2,410，此批为 1,077/2,397。等待、补零及空口结果仍需各自定位。

两轮安全门全通过。2,552 个原生事件正常，19 帧 STOP 尾帧实际消费，保留通道 START、
最终 RELEASE、credit2、资源退休和全应用区/运行代码读回均通过。301 保留 node1/T，
305 保留 node2/G，两板 CPU 运行。309/E310 未操作，无新 RF 或校准时延证据。

负向夹具单独删除 v1 的即时 `EventWrite` 后，预期失败的用例仍通过。执行中的 Host
不能借出同一项，已有 release 路径会在 `pending=0` 后发布尚存的理由，才允许生产任务
借用。由此可直接去掉 v1 的提前事件写入，保留独立的到期理由和原生定时器兜底。
原反例脚本与退出记录在本批 `negative-work-hint/`；该夹具结果不证明量化的实板收益。

`artifacts/ws63-audio/source-overdue-wake-hardware-20261125-r1/` 保存原 UART、两轮
读回、原判据逐字一致的重放、`accounting.json`、`finite-comparison.json` 与 477 项
完整性索引。索引 SHA-256 `15fc88ae5bd3312a4b6d76dd80acc20d83cd001024f85076147ad96cc85c1b10`。
SDK 证据索引 11,689 项，SHA-256
`03f3fe3989650fa2e946fa014e21a73376bacd9259b3aa1ece68ce80fe69e28b`。
组件可写 SRAM 169,184 B，比前一批增加 28 B，整机峰值另计。固件签名如下。

| 节点 | SHA-256 |
| --- | --- |
| node1 | `d1e685a38f6df15a81f109975fd9dac1486702596c20fe73bc12e40a08831d6c` |
| node2 | `7e0fa7b4bd4a28b906822e926f61232dee4814e3a86a4d1039ae64ffcaf12c93` |

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-overdue-wake-hardware-20261125-r1/evidence-index.json
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-overdue-wake-hardware-20261125-r1 /tmp/ws63-overdue-v1-replay.json

2026-11-25 已到期源目标的任务唤醒

复查上一批四份选定 UART，按 parent、generation、index、ticket、post 以及原 timer
token 关联 16 个前缀。5 个同目标实际挂载开始时已经迟到，均使用原 50 μs 最短等待；
11 个提前挂载的 timer1 软件入口在目标后 17～27 μs。部分样本进入生产任务仍更晚。
这批只保存每板最后一代首四个有身份的样本，不能外推至全部 525 次 claim 前过期。
逐条证据与可重放脚本见 `artifacts/ws63-audio/source-overdue-wake-software-20261125-r2/`
的 `late-arm-prefix.json` 和 `late-arm-prefix.py`。

已发布的源 lease 选择原绝对源目标，且没有更早或等时的 RX/播放目标时，在既有
timer1 装载成功后复用当时的 TCXO 判据。若目标已经到期，在同一 IRQ 锁范围内由已在
执行的 Host 项设置一次既有 deadline 理由，交给正常生产任务。每代只对每个前进的
源目标提示一次，已存在同类理由时合并。原 timer1 arm、回调、退役以及其他目标仲裁
均保留。通知不授予源 lease、credit 或发送权限，生产端仍检查状态、序号和期限。
共享 timer 读数和 50 μs 下限没有扩大，其他缓存、r1、2 ms、时隙和源相位均沿用。

新构建版本 `pcm_source_overdue_wake_version=1` 要求冷报告中单列 `SOURCE_OVERDUE_WAKE`。
Host 提示纳入总事件通知账，`DEADLINE fired` 仍只和真实 timer 通知计数对应。该计数
是已请求的任务通知次数，不能当作节省的时间、成功 TX 或交付帧数。

30 项定向 ASan/UBSan 主机 C 和 191 项工具测试通过。覆盖还在未来的 50 μs 最短
arm、过期提示、取消和跨代次、陈旧请求、ISR 兜底以及不等待第二次 timer IRQ 的实际
work/endpoint 夹具。首份 C 构建曾因 ccache 目录只读退出，使用禁用 ccache 的新目录
成功，原输出保留。内核、控制器、硬件 timer 与时钟在主机测试中使用夹具。

双 SDK 构建和实际链接审查已通过。两端 `arm_stream_deadline` 均有普通 arm 和源 arm
入口；源 arm 保持原厂 timer start 且另有 Host 提示调用。源、固件及栈审查记录在
`artifacts/ws63-audio/source-overdue-wake-sdk-20261125-r1/`。
`tools/ws63_audio/configs/pcm-source-overdue-wake.json` 固定 G301/T305、G305/T301 各
一轮，两轮均为 320B/10ms 双向加密，每板两段名义 3 秒，40 秒只是观察窗。两板已有
镜像完整读回及资源退休已核对，写入范围 `[0x230000,0x3dd000)`。首项安全或原生异常
停止剩余轮次，质量继续按原判据记录。零重试，本批不操作 309/E310。

2026-11-25 空 RX 路径两板对照

`de579e404` 实现，`1567803d0` 冻结。G301/T305 与 G305/T301 各一轮，零重试，
320B/10ms 双向加密 PCM。八段源实际首末跨度 2.988235～3.050205 秒，40 秒是 UART
观察窗口。两轮原质量判据均为 FAIL。

| 角色 | G 正式交付／消费 | T 正式交付／消费 | 补零 |
| --- | ---: | ---: | ---: |
| G301/T305 | 231 | 353 | 605 |
| G305/T301 | 215 | 356 | 613 |

2,410 帧生成且获得公开提交接受，1,155 帧正式交付并实际消费（369,600 B），1,218 次
补零。内容、重复及 ISR 应用回调错误均为零。1,309 次安全退休为 UNCONFIRMED。
1,006 次收集窗口过期中，525 次进入 claim 前已迟，224 次在取钟阶段跨过期限，余
257 次落在其他选择或发布边界。另有 94 次取钟拒绝和 1 次 BUSY，均未归因为空口失败。
公开接收处记录 20 次 Host 迟到，尚缺补零逐帧归因。19 帧已正式交付的 STOP 尾帧全部
消费，尾帧取消和过期均为零。两轮共 2,550 个原生事件均正常。原安全检查、首事件
信道图、保留通道 START、RELEASE、credit 恢复至 2、TaskCB 和最终资源静止均通过。
301 保留 node1/T，305 保留 node2/G，完整应用区及运行代码读回匹配，CPU 运行。
309 和 E310 沿用前次 RF 配置记录，本批无访问、烧录或采样。

相比上一批 1,198 帧，这次正式交付 1,155 帧。两批没有交替运行。相同角色对比中，
从会话刷新返回到 core 入口的平均本地墙钟，G 两板由 166/136 μs 变为 182/173 μs，
T 两板由 170/189 μs 变为 160/151 μs。该区间还含抢占和其他工作，缺少空队列快捷
分支实板命中计数。本轮证明了缩短的代码路径及资源回归，交付率和调度时延改善未成立。
超过半数窗口过期时尚未进入 claim，后续继续排查源到期至任务获调度的等待和取钟阶段。

两份原始 UART 判据独立重放一致，16 个保存票据被关联，32 个正式回调样本的内容 CRC
经独立重建匹配。`artifacts/ws63-audio/empty-ingress-hardware-20261125-r1/` 保存原始
运行入口、UART、读回、`accounting.json`、`finite-comparison.json` 和重放结果。索引
479 项匹配，SHA-256 `ddf4ca254393afbca3e3b813a374e8caec3bcec9557b1ff07eea2b17c4624485`。
SDK 索引 6,930 项匹配，SHA-256
`6e02fd7a92f42dde771834957c671c1039f179ac665e50426efe84ad6f9dd9ba`。
SDK 组件可写 SRAM 为 169,156 B，与上一候选相同；完整运行峰值另计。签名镜像如下。

| 节点 | 大小 B | SHA-256 |
| --- | ---: | --- |
| node1 | 1754688 | `0651f466a14ba92e64febdc10c08d52d9f3343f1b95e0d1818a8a3fae965532b` |
| node2 | 1754816 | `259df748b1776ead54f8fd1aab0989193dcd43a60c3be6f83aaf34ba22a425b6` |

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/empty-ingress-hardware-20261125-r1/evidence-index.json
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/empty-ingress-hardware-20261125-r1 /tmp/ws63-empty-ingress-replay.json

本轮 CRC 来自正式数字回调样本。空口标准身份、MIC 联合核验、校准端到端时延、持续
交付率、恢复、普通 SLE、第三方和长测均继续验收。

2026-11-25 单记录 RX 准入缩短空队列路径

上一批实板四份 `RX_ENTRY_SCOPE` 共 11,790 次单记录入口，`PRE_TX_INGRESS` 共
2,401 次。它们是函数入口次数，尚无空队列快捷分支次数或节省的实板时间。
本节点缩短原生空 FIFO 路径，帮助减少发送前重复的 Host 工作。

`ws63_native_iob_poll_budget(1)` 在现有 IRQ 锁内确认共享 FIFO 无记录、无回调借用，
且两个绑定都无待处理父链丢失或运行故障，才走现有 RX 理由确认并返回。只影响启用
RX wake drain 和 LLCP 的单记录入口。持锁区仍可确认 RX 理由，其他工作理由保留；
解锁后到来的 ISR 发布自己的唤醒。已有父链或故障标记时，继续执行分配、绑定身份和
原生 child 存活复核。STOP 准入、FIFO 所有权、完整轮询及各期限均沿用原语义。

8 项相关 ASan/UBSan C 测试、56 项工具测试通过。真实 C FIFO 和 work 组合夹具核对
空路径仅进入 FIFO 锁及嵌套的工作确认锁；在第一处解锁注入 RX，记录及通知仍会交付给
下一轮 Host。父链丢失首次分配失败后可重试，且只入队一次。仅换回原 native IOB C
时新增分支判据失败。夹具中的 IRQ、内核、EM 和 Controller 不是真实硬件时序。
证据在 `artifacts/ws63-audio/empty-ingress-software-20261125-r1/`。

    cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-empty-ingress-build -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
    cmake --build /tmp/ws63-empty-ingress-build --target test_rx_wake_drain
    ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-empty-ingress-build -R '^RX_wake_ack_actual_native_FIFO_and_work_lease$' --output-on-failure
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_rx_wake_drain test_source_distribution_evidence test_body_restart_evidence

双 SDK 已构建并核对源码、Controller/Host 有序档案成员和链接调用证据。构建参数、
固件哈希及静态栈检查见 `artifacts/ws63-audio/empty-ingress-sdk-20261125-r1/`。
`tools/ws63_audio/configs/pcm-empty-ingress.json` 固定 G301/T305、G305/T301 各一轮，
每轮两段名义 3 秒源，40 秒为 UART 观察窗，零重试。两板原应用读回、运行时代码、
资源静止及备份哈希已核对。写入范围为 `[0x230000,0x3dd000)`；按已授权规则保留候选，
首项安全或原生异常停止后续轮次。原质量判据继续记录。309/E310 留给独立 RF 工作包。

2026-11-25 deadline 唤醒两板结果

`1c8120e7` 实现，`69a560d1` 冻结。G301/T305 与 G305/T301 各一轮，零重试，
320B/10ms 双向加密 PCM。八段源首末跨度 2.990256～3.030157 秒。两轮原质量均 FAIL。

| 角色 | G 正式交付／消费 | T 正式交付／消费 | 补零 |
| --- | ---: | ---: | ---: |
| G301/T305 | 284 | 316 | 585 |
| G305/T301 | 153 | 445 | 591 |

2401 帧生成且公开提交，1198 帧正式交付并消费（383360 B），1176 次补零。内容、
重复及 ISR 应用回调错误均零。1306 安全退休且状态 UNCONFIRMED，979 次收集窗口
过期，另 116 次取钟拒绝。979 次中过期于进入 claim 前 531、取钟阶段 203、其他
选择与发布边界 245。补零未逐帧对到上述计数。

四份 `SOURCE_DEADLINE_WAKE` 为 52/29/59/61 次保留，共 201 次，4708 次供源机会。
这些是首次 Host 入口和重新取得生产机会的工作提示计数，包含共享 timer 目标。
T305 首轮 token17/post183 的独立样本记录入队开始 3463463 μs、IRQ 3463571 μs、
旧 Host 入口 3463640 μs，`joined=1`。两轮的 BUSY 合并计数仍均为零。
相比上一固定批正式交付从 1109 至 1198，进入 claim 已迟从 655 至 531；两批未
交替对照，因果与时延收益仍待验证。正式对账保留原失败和原截止时间。

两轮既有诊断门、源退休门、运行时代码、TaskCB 和完整应用区回读均通过。2540 个
原生事件均为 normal，32 个保存回调样本独立 CRC 重建一致。8 次正常 STOP 的
19 帧尾帧全部消费，无尾帧取消或过期。保留通道再次 START、最终 RELEASE、credit2
和已跟踪资源静止均有记录。最终 301 保留 node1/T，305 保留 node2/G，CPU 运行。
另有 7 项底层 work 与 RX FIFO C 回归通过，本节点共 72 项 C 和 87 项工具测试。

`artifacts/ws63-audio/source-deadline-wake-hardware-20261125-r1/` 保存原 UART、
`source-deadline-wake-observation.json`、票据对账和逐字节一致的独立重放。索引
5136 项全部匹配，SHA-256 为 `063bb8a6ca15757ce4e718b199dc9b101bbe8a9ea84d15a99e44d92f0ff4a31c`。
在仓库根目录离线复查，输出路径须新建。

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-deadline-wake-hardware-20261125-r1/evidence-index.json
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-deadline-wake-hardware-20261125-r1 /tmp/ws63-deadline-accounting-new.json

本批尚需证明实际端到端时延、长时间交付以及空口身份和持续同步。M0～M5 继续开放。

2026-11-25 deadline 唤醒候选双 SDK 与固定实板计划

`1c8120e7` 双 SDK 均成功。493 个组件文件与 Git 树相同，原 Controller/Host 有序档案
成员内容与上一候选一致。组件可写 SRAM 净增 24 B 至 169156 B（含工作计数和报告
副本等对象），复制和生成选定路径仍为 480/352 B。全栈及中断峰值另计。

- node1 1754688 B，`31c4d6b443179f274b748dac67d8eb45833db4648c49be55175195645c623486`
- node2 1754752 B，`9321a9213bf9653f7536845b2bc22070f64cb90cd9ddf1a8425d9d910868f4a5`

上一批的四份 UART 中 BUSY 合并计数均为零，保存的 64 条 WAKE 前缀均无旧项合入；
夹具路径当前不能归因为上一批实板缺口。新签名镜像中的 `SOURCE_DEADLINE_WAKE`
报告独立记录保留和供源机会计数。冻结 `tools/ws63_audio/configs/pcm-source-deadline-wake.json`，
G301/T305、G305/T301 各一次，每端两代名义 3 秒，40 秒只作 UART 观察。零重试，
首项原安全门或源退休门失败即止。沿用 320B/10ms 双向加密、旧收发时间及 credit。
旧装机完整应用和运行时回读匹配，资源静止、两板 CPU 运行，原双读 4 MiB 备份核对。
写入范围 `[0x230000,0x3dd000)`；候选可保留。

`artifacts/ws63-audio/source-deadline-wake-sdk-20261125-r1/` 索引 18630 项均匹配，
SHA-256 为 `08d7056bf2c9f952e66b9601b38100c0afabf6b8fe42e3bae1913059d69461da`。
实际预检和固定执行记录见 `source-deadline-wake-hardware-20261125-r1/`。

2026-11-25 保留排队期间的源 deadline 唤醒

生产机会在原 Host 项入队前执行。若 deadline IRQ 在该生产机会之后到来，事件可被
桥接任务取走，但旧项未退导致本次 kick 返回 BUSY。原 Host 入口会清掉同一 deadline
位，下一轮依赖 timer 再发生或 OS tick。实际 C 夹具复现了该路径。

当前源所有者模式让 Host 回调保留 deadline 位，旧项执行或取消后由原事件重发路径
唤醒。下一次真正取得生产机会时，在 IRQ 锁内先消费该位；更晚的 timer 通知仍可重新
置位。它是合并的工作提示，生产仍按原绝对时轴、流代次、lease 和期限制约。RX FIFO
确认、STOP、credit、缓存和无线参数沿用原规则。新增 `SOURCE_DEADLINE_WAKE` 仅在
现有冷输出处记录 Host 入口保留次数及生产机会数，均非事件数到帧的映射。

32 项定向和 33 项公开核心 C ASan/UBSan、87 项工具测试通过。定向验证覆盖旧项执行、
取消、生产中到达新通知、多个通知合并、同一序号不会生成两次。仅撤销 Host 保留位的
副本在等待下一唤醒时失败，取消路径仍通过。证据在
`artifacts/ws63-audio/source-deadline-wake-software-20261125-r2/`。SDK/实板另行核验，
此处验证范围是现有 C work、endpoint、core 和模拟的内核／timer。

2026-11-25 源准入分离两板回归

`697a0bc0` 实现、`7abdda39` 冻结配置。G301/T305、G305/T301 各执行一轮 320B/10ms
双向加密 PCM，零重试。八段源生成首末跨度为 2.985811～3.060491 秒，40 秒是 UART
观察窗。两轮原质量均为 FAIL。内容错误、重复交付和 ISR 应用回调均为零。

| 角色 | G 正式交付／消费 | T 正式交付／消费 | 补零 |
| --- | ---: | ---: | ---: |
| G301/T305 | 114 | 420 | 648 |
| G305/T301 | 201 | 374 | 602 |

2410 帧生成并公开提交，1109 帧正式交付且消费（354880 B），1250 次补零。
20 帧已交付 STOP 尾帧均消费，正常再次 START 和最终 RELEASE 有记录。1258 次安全
退休呈 UNCONFIRMED。1011 次发送收集窗口过期中，655 次进入 claim 时已过期，146 次
在取钟阶段越界，余 210 次在其他选择或发布边界。另有 141 次本机取钟拒绝，T 角色占
139 次。结果未提供逐次补零原因或空口确认。

独立回放与原观察器相同，16 条源与发送记录按票据关联。32 个正式回调样本的 CRC
经独立斜坡重建一致。已到期后主动让行有 17 次，该计数从生产任务实际执行后开始。
`work.pending` 等待仍缺直接观测，claim 前延迟尚未归因。两批分别固定的有限运行中，
正式交付数从 1256 到 1109。改动对时延的影响仍需交替对照。RF、校准时延、第三方
及长测当前仍开放。

两轮均通过原诊断安全门及新源退休门，2558 个原生事件为 normal。四份快照的发布
lease、运行中及已导入待处理均为零，原未导入 pending 也为零。全部已跟踪 TX/RX 池、
公开 credit2、整区应用及 SRAM/TCM 代码、TaskCB 回读一致。最终 SSAP、LLCP、HCI、
连接及 watch 资源静止，CPU 恢复运行。23121301 保留 node1/T，23121305 保留 node2/G。

原 UART、报告和独立回放在 `artifacts/ws63-audio/source-relay-hardware-20261125-r1/`。
硬件证据索引 472 项全部匹配，SHA-256 为
`7bd172c794303c241bece6421640a87cafb938671826e55a1b481be82059874d`。
从仓库根目录离线复盘，输出文件须使用新路径。

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-relay-hardware-20261125-r1/evidence-index.json
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-relay-hardware-20261125-r1 /tmp/ws63-relay-accounting-new.json

2026-11-25 源准入分离候选冻结及硬件预检

`697a0bc0` 双 SDK 退出 0，各 493 个组件输入均与 Git 树匹配。原 Controller 243 个和
Host 99 个有序成员的内容与上一构建一致。实际 `source_relay` 大小为 168 B，组件
可写 SRAM 净增 136 B 至 169132 B，组件已分配 SRAM 输入 175776 B。复制和生成的
选定栈路径为 480/352 B，源时轴读取 144 B。三个路径顺序执行，整机峰值另计。

- node1 1754496 B，`3a1817af67036d1ce9bc6d5bab63bb623365591faf28ff58ce8b326d0ef20bca`
- node2 1754560 B，`9f98e276f6d7a98933260ec0bdb39e1918b189615aad54164264c5fe536b2dcf`

`tools/ws63_audio/configs/pcm-source-relay-custody.json` 固定 G301/T305 和 G305/T301
各一轮，零重试。每板两代各名义 3 秒、40 秒仅作 UART 观察，采用首项原安全门或
新增源退休门失败即停止策略。沿用 320B/10ms、60ms/r1/2ms、credit2 和既有无线
参数。旧装机两板已核对完整应用区、运行时代码和各项资源静止，CPU 恢复运行。
保留原 4 MiB 双读备份，复核哈希。应用写入 `[0x230000,0x3dd000)`，仅使用 301/305。

构建、主机及工具证据在 `artifacts/ws63-audio/source-relay-sdk-20261125-r1/`，
索引 18823 项全部匹配，SHA-256 为
`47c190f32dffa93ada587a0a3e3216c5fcdb2c1f8f9fa5aa46b9ce41be5e420d`。
硬件预检、固定计划和执行日志保存在 `source-relay-hardware-20261125-r1/`。

2026-11-25 分离生产任务的源准入和 Host 端点所有权

启流对齐成功后，Host 以当前 parent、流代次及 core lease 发布源准入。生产任务只从
发布记录、core 时间轴和 Host 的 defer-only 时间提示工作，运行状态、记录和 due
诊断也留在独立的源存储。生产任务无需读写 Host 端点、生命周期或诊断快照。Host 导入
结果后才设置端点待处理状态并记账，一直持有该结果至对应的工作项接收。队列取消仍保留
未导入记录，导入后尚未被工作项接收时同样禁止覆盖。

STOP 关闭发布并用原 core lease 停止新复制。在任务上下文处理端点故障时也同步撤销
活跃的 core lease。若已有副本生效，仍由原 Host/native 路径退休与归还 credit。
START 和恢复检查生产中、未导入和已导入待处理状态。两侧仍沿用 `work.pending`
串行，因此这些共享字段尚无跨任务并发契约。RX 优先提示、播放和无线配置不变。

最终 27 项定向及 33 项公开核心 C ASan/UBSan 主机用例通过。覆盖生产期间整块 Host
端点字节不变、取消后的未导入和已导入结果保留、生成中任务故障关闭 lease、STOP/
START/RELEASE 与原路径。初次测试夹具在故障后未继续检查普通端点轮询，导致两个新
用例失败，原始失败保留，最终夹具复现两阶段结果。内核及原生完成使用夹具。

87 项工具单元测试通过。新镜像 manifest 的 `pcm_source_relay_custody_version=1`
要求退休快照中的发布 lease、生产中和已导入待处理均为零，沿用原 pending/credit/
native 检查。主机原件为 `artifacts/ws63-audio/source-relay-software-20261125-r1/`
至 `source-relay-software-20261125-r3/`。

2026-11-25 生产任务从 core 读取已开通的源时间轴

`audio_pcm_source_read_window()` 在 core 锁内一次取得流代次、lease、起点、持续时间、
周期、下一序号及已生成计数。持锁读同时检查公开流状态及是否已有借用，不读钟、不生成、
不占用 credit，失败不写输出。生产准入、绝对序号、defer 诊断的源身份和首次定时器
样本使用这一份时间轴；最终 claim 和公开复制仍分别复核当时有效的 lease。Host 继续
核对收到的时间轴及序号是否与当前端点匹配。旧无独立源的构建继续使用原端点时间轴。

生产入口从两次独立 core 状态查询改为一次源 schedule 查询。RX/sink 提示、端点故障
门、原 `work.pending` 仍参与串行调度。缓存、播放目标、发收窗口和原接收优先级保持；
不能据此判断调度时延或交付率改善。作为后续迁移端点准入及 due 状态的基础。

23 项实际 C ASan/UBSan 主机用例通过，包含正常源窗口、BUSY/ISR/STOP 不覆盖输出、
旧 lease 排除，以及 Host 端点统计字段失配时源仍按 core 正确起点生成的端到端夹具。
时钟、内核和原生完成使用夹具。主机命令、JUnit、源快照见
`artifacts/ws63-audio/source-window-software-20261125-r1/`。
另外 33 项公开核心主机回归和 67 项工具单元测试通过。

`591417ab` 的两份 SDK 成功构建。各 493 个组件输入与该提交逐字节相同，原厂
Controller 243 成员和 Host 99 成员的顺序及内容与上一候选相同。两份实际 ELF
均只调用一次 `audio_pcm_source_read_window`，在 `audio_pcm_source_poll_observed`
前执行，生产函数内无旧的两处直接查询调用。`stack_audit.py` 单列源窗口调用路径，
该路径为 128 B。复制/生成路径从 448/320 B 到 464/336 B，组件 SRAM 输入及其中
可写输入分别仍为 175640 B、168996 B。各路径顺序执行，IRQ、ROM、间接调用和整机
峰值另计。

- node1 1754368 B，`3f2c44dca0cc71f4711fe15b4e48f1652525a7aa37eda15e4fd67b69be524e4a`
- node2 1754496 B，`b4b80d0edefabf33d66ed90fae12557cc659522f1f6157152e5347f6b0f89837`

签名镜像、构建命令、实际调用及栈证据在
`artifacts/ws63-audio/source-window-sdk-20261125-r1/`。证据索引 8017 项均匹配，
SHA-256 为 `ee559427c00f195866b55eed1fd5e6d37878258ea9be5cf051a8554f738a668c`。
在仓库根目录离线复核：

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-window-sdk-20261125-r1/evidence-index.json

本次构建尚未上板。已验证装机仍为上一批候选，上一批两轮原质量 FAIL 保留。

2026-11-25 源 lease 候选两板回归结果

`cd86b26f` 源码、`3bb76a2a` 冻结配置。G301/T305、G305/T301 各完成一轮
320B/10ms 双向加密 PCM，零重试。八段板内源首末实际跨度 2.989961～3.032138 秒，
40 秒只用于 UART 观察。两轮原质量均 FAIL。各端以正式应用回调及数字 sink 分账。

| 角色 | G 正式交付／消费 | T 正式交付／消费 | 合计补零 |
| --- | ---: | ---: | ---: |
| G301/T305 | 205 | 440 | 547 |
| G305/T301 | 273 | 338 | 577 |

2409 帧生成并公开提交，1256 帧正式交付并消费（401920 B），1124 次补零。
内容、重复交付及 ISR 应用回调错误均为零。八次正常 STOP 中 20 帧已交付的
尾帧全部消费，尾帧取消或过期为零；两轮均观察到保留通道的再次 START 和最终 RELEASE。
发送侧 1364 次安全退休、状态 UNCONFIRMED，另有 1008 次窗口过期、36 次取钟拒绝和
1 次 BUSY。585 次进入 claim 已迟，182 次由取钟阶段计数确定越过截止，其余
241 次属于其他选择或发布过期。补零与底层缺口仍缺逐帧对应，不作空口归因。

两轮原观察器回放与采集时结果一致，独立工具找到 16 条同票据前缀。32 条保存的
正式 PCM 样本以独立 Python 重新生成斜坡并核对载荷 CRC，全部匹配。八段流的
计划时刻至生成入口平均 0.56～1.61ms，core 入口至 TX drain 返回平均 1.43～1.57ms。
这些是板内墙钟均值，包含调度和抢占。源和 Host 仍共用串行 `work.pending` 借用，
调度过期仍待处理。先迁移 producer 借读的端点准入和 due 状态，再验证可并行的边界。
保持原窗口、缓存、r1、credit 和无线参数。未执行 RF、校准端到端时延或第三方实验。

两轮原诊断安全门均通过，2536 个已跟踪原生事件均为 normal。每段 STOP 后公开池
TX/RX 占用均为零，credit 恢复到 2。两轮完整应用区和 SRAM 运行时代码、分发表、
TaskCB 回验均通过。最终 SSAP、LLCP、HCI、连接和 watch 点检均静止，CPU 恢复；
23121301 保留 node1/T，23121305 保留 node2/G。

原始 UART、日志和回放文件在 `artifacts/ws63-audio/source-claim-publication-hardware-20261125-r1/`
以及其中 round 收据引用的目录。软件及固件证据索引列出 13207 项，全部匹配，
SHA-256 为 `ffb829979c82c4ae679a7821c8b9275bcaffbc0df9d13a69917b6194c04fc234`。
实板证据索引列出 471 项，全部匹配，SHA-256 为
`6c5a981b572d6b135259fb5ea6f73e17fff3e1ddd8a33725e716c0055ec2c15f`。
复现以下命令使用仓库根目录和新输出路径，仅离线读取。

    python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-claim-publication-hardware-20261125-r1/evidence-index.json
    python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-claim-publication-hardware-20261125-r1 /tmp/ws63-lease-accounting-new.json

86 项相关工具单元测试通过。上述结果保留原质量门，M0～M5 仍开放。

2026-11-25 源 lease 候选构建及两板回归冻结

`cd86b26f` 的 node1、node2 SDK 各退出 0。两份各 493 个组件文件与该提交逐字节
一致，Controller 243 个成员、Host 99 个成员与上一候选按顺序逐成员匹配。两份
实际 ELF 的源复制与生成选定入口路径仍为 448 B 和 320 B，组件已分配 SRAM 输入
175640 B、其中可写 168996 B。IRQ、ROM 和调度峰值仍需单独验证。

- node1 1754304 B，`5c655cda8cb95e829989741b6441a207af38dbb61d9c21e9639eb1add5585e6f`
- node2 1754432 B，`d127630f80d469de84bfb6f1d438b8bf01e3be7f76de7e2121ca40fc4c1adef4`

`tools/ws63_audio/configs/pcm-source-lease-publication.json` 冻结 G301/T305、
G305/T301 各一轮。每端两代各计划运行 3 秒，40 秒为 UART 观察窗。沿用原安全门、
首异常停止和零重试；320B/10ms、60ms/r1/2ms、credit 和无线参数均沿用既有配置。
两板旧应用完整回读匹配，已跟踪资源及 watch 退休，CPU 运行。原 4 MiB 备份 SHA
复核一致。烧录范围 `[0x230000,0x3dd000)`，可保留候选，309 和 E310 不参与此批。
候选构建复核见 `source-claim-publication-sdk-20261125-r1/`，预检和固定计划见
`source-claim-publication-hardware-20261125-r1/`。此条记录的是构建和预检结果。

2026-11-25 源 lease 与公开 PCM 复制使用同一提交边界

生成和准入回调在 core 锁外执行。最后一次 `active` 预查与入池之间仍可能关闭
lease。`audio_submit_source_before()` 现在在原复制锁中验证正在借用的源、流、
lease、序号和 scratch。关闭先取得锁时，提交返回 `AUDIO_E_CANCELLED`，不分配
票据、占用 credit 或唤醒 Host。复制先取得锁时，既有副本继续由公开池管理，
由正常 STOP、完成或取消路径回收。这个校验不延长播放和收集期限。源对象只借用
到本次调用返回，公开池仅保存副本和原身份数据。

定向 21 项及公开核心 33 项 ASan/UBSan 主机测试通过。回归在准入回调内触发源
STOP，保持公有流 STREAMING，核对零副作用和新 lease 仍可提交。仅移除最终
active 校验的副本在该断言失败。负向测试的首个外层字符串验证漏掉 Clang 的
完整函数签名，保留原失败，`extra-review.json` 复核原日志。原生 Controller、
时钟和内核调度由夹具提供，生产任务与 Host 仍沿原 work 借用串行。

源码快照、实际 CMake/CTest 命令、JUnit 和负向原日志在
`artifacts/ws63-audio/source-claim-publication-software-20261125-r1/`。
复核使用原配置的 `ctest --test-dir <build> -R independent_pcm_producer_public_core_interleaving --output-on-failure`。

2026-11-25 Host 作业归属双 SDK 复核与过期分账

两份 c8739588 SDK 均退出 0，493 个组件路径及内容逐字节匹配该提交。原厂
Controller 和 Host 库各 243、99 个成员的顺序与内容一致。实际 ELF 调用审计通过。
两份候选内的 source_attempt 都是 192 B，较上一轮增加 112 B 可写 SRAM。
组件 SRAM 输入为 175640 B，其中可写 168996 B。选定的 producer 复制与生成路径
从 576/448 B 降至 448/320 B，Host 记账与关闭记账路径从 112/128 B 增至
176/192 B。这些是已核查的调用路径入口栈预留，整机峰值和 IRQ 开销仍待板端确认。
以下是 SDK 签名镜像的 SHA-256。

- node1 1754176 B，1e9979d4de59b178f36be418cf5573a79dde937ea81d81e9b51cacc48a62af40
- node2 1754304 B，cf4d0cf1fee24b94a270ee67a278edcbdb2e2379a4ad2d0a91bf9dfb2912d99e

上一批两轮的八个 CYCLE_TX_REJECT 记录可独立对账。872 次窗口过期中，430 次由
claim 已过截止的计数定位，207 次由 claim 后的取钟越界计数定位，130 次属于其他
选择阶段过期，105 次属于发布阶段过期。另有 163 次独立的取钟拒绝。优先处理到达
claim 前的串行等待，再核对取钟和选择开销。各阶段合计无法映射到对端每帧，五条
同票据拒绝保留各自的时间证据。

证据目录为 artifacts/ws63-audio/source-host-job-owner-sdk-20261125-r1。
baseline-deadline-driver.py 使用上一批封存 UART 生成同目录的阶段分账。
命令、构建日志、ELF 调用与预算记录及镜像都在 evidence-index.json 中，7652 项，
索引 SHA-256 为 ea40f21f85d4723644a8487fb6e95437042732606de55df5c5a1040ed984a60c。
实板仍运行上一批 Host 记账候选，新的作业归属提交留待板端验证。M0～M5 继续开放。

2026-11-25 Host 构造 relay 作业记录

生产任务只在原 work 借用里填写一次 source_attempt，保存 PCM 提交结果、producer
时间戳及同次 timer release 快照。正式 Host 入场校验 parent、流代次、源所有者、
lease 和序号后，从该记录构造 relay_job 并提交端点记账。未通过校验的记录保留，
且优先路径返回故障，避免将上一次的 relay_job 当作本次结果。旧 work 取消后保留
原结果和已公开的 PCM 副本，随合法 Host 取用一次。下沉到 Host 的作业仍使用原来的
producer 时间，诊断协议保持原语义。

源工作与 Host 调度现仍串行。生产任务还读取端点准入状态并更新 due 诊断，后续须
迁移准入和定时所有权。该节点通过 21 项实际 C ASan/UBSan 定向用例，包含取消、
STOP/START/RELEASE、credit、错误身份、原计数和零跟踪。用例额外核对生产任务保留
原 Host 作业记录原样，Host 接收后才写新票据。证据为
artifacts/ws63-audio/source-host-job-owner-software-20261125-r2。
该提交记录测试范围为主机夹具。板端质量和完整目标仍待后续实测。

2026-11-25 Host 记账时间校验与原 UART 回放

两轮原观察器从采集时封存的 Python 副本回放，完整 JSON 与各自原结果一致。新版
SOURCE_ACCOUNT_POLICY 由采集声明选择。producer 仍须在自身退出前完成公开提交。
Host 记账快照位于 producer 退出至关联 Host 作业返回之间。若记账早于该作业入场，
报告标明这个顺序，保留原票据和时间戳。拒绝样本分别检查尝试时间与 Host 观测时间。
旧版 producer 内记账继续按原时序校验。声明缺失、重复、混用或提交越界均失败。

新版 source_flush 四个板端视图通过，按相同票据关联两轮共 16 条，其中本机原生接受
11 条，收集窗口拒绝 5 条。原单流 rx_chain 在双流捕获上的纪元限制仍在，双流
retained_rx_chain 四个视图均通过。两个方向各有一组有界 RX 证据，均发生在 G 端。
原两轮及新版质量结论均为 FAIL，保留原诊断及计数。新版回放了既有 UART。

五条发送拒绝在 SDU claim 完成时都有剩余窗口，至取钟或选择完成时已越过截止。
这些分段包含调度、IRQ 和抢占，覆盖范围只有 16 个保存票据。原 872 次窗口过期和
163 次取钟拒绝继续保留各自计数。当前目标仍需解决到达窗口前的服务等待和取钟开销。

229 项相关工具测试通过。回放目录为
artifacts/ws63-audio/source-host-accounting-replay-20261125-r1，索引 SHA-256
aef6eb2d8a8a94239ebbf39b30f44926f45399c17cc61b1b1cc79c5c72b3b5a1。
在仓库根目录运行，输出使用新路径。

    python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-source-account-01-g301-20261124-r1 --budget-partition --replay-current --output /tmp/source-account-01.json
    python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-source-account-02-g305-20261124-r1 --budget-partition --replay-current --output /tmp/source-account-02.json

2026-11-24 源Host记账实际回归收尾：实现已运行，交付质量及派生观察链仍FAIL

实现c50b1fc2，工具审计修正c24d2f19，冻结7c53b14a。按预定G301/T305→G305/T301
各1轮终态，0retry，无第三轮。每端双代名义3s；八段完成首末实际2.989946～3.040402s，
每轮40s只是UART观察。只有301/305，无309/RF/LA/I²S/第三方或时钟校准测量。

2413生成/公开接受，公开拒绝0，另1个未生成源index。1277正式回调=1277数字消费
（408640B有效PCM），1086补零，内容/重复/ISR应用回调错误0。32个有界保存样本的
CRC经独立Python斜坡重建匹配，不是RF CRC/MIC或全包唯一关联。原质量FAIL/FAIL。
TX2413=1378安全退休UNCONFIRMED+872收集窗口EXPIRED+163 CLOCK_SAMPLE；BUSY/STALE/
原生排队过期0。public HOST_LATE5/UNKNOWN0仅原有效性门计数；native→RX UNKNOWN
缺口、补零逐次原因尚未闭合，不能由总数相减命名为空口丢失。UNCONFIRMED非成功。

方向差异必须保留，下表仅同轮累计计数，不是逐包TX-RX对应或空口确认：
| 映射 | G正式/消费 | T正式/消费 | G TX UNCONFIRMED | T TX UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: |
| G301/T305 | 244 | 381 | 397 | 282 |
| G305/T301 | 95 | 557 | 568 | 131 |
不因聚合计数掩盖第二轮方向性不足，也不据此证明根因或性能改善。

8次正常STOP/22个eligible已交付尾帧均消费，尾帧取消/过期0，retained START及最终
RELEASE有证。source id/serial1、borrow0、active/busy0、lease2；Host结果note80B的
pending0。全部已跟踪PD/buffer/RX/公开池、SSAP/LLCP/HCI/连接消息与watch静止，
credit2、CPU恢复运行；完整sector应用及填充、prepare SRAM/TCM/分发表、TaskCB均
匹配。最终T301=node1/G305=node2保留候选，未强清资源。有限Host水位T3624/G3928
（8192B），不是IRQ/ROM/异常/动态内存或整机峰值证明。
两轮原诊断安全门均通过，2558native全normal，LATE/skipped/cancel/fault0；旧LATE88/
cancel238未解释，不能因本批未复现而关闭。其余RX错误/Host迟到/时钟等独立追踪。

明确未闭合的观察接口：新SOURCE_ACCOUNT_POLICY/manifest accounting1已声明accepted
及拒绝快照在Host交接后，但wake_budget_evidence.source_job_observation仍用旧的
accepted_us<=producer_exit_us条件；该选项还未贯穿source/post/flush派生读者。这使
当前正式source_flush/rx_chain证据及两份独立critical-path前缀为FAIL、匹配0，不能
写成观察全部通过。逐字节重放冻结原观察器的两份原结果完全相同，总FAIL不改。
硬件期间未修改冻结工具；原安全门仍通过的理由是资源/原生/内容/身份均有独立证据，
派生逐作业关联缺口保留。本批结果不构成并发、调度性能或完整音频验收通过。

下一最小动作：给source_job_observation/post_phase_observation/source_flush_observation
及service_timing显式转交accounting版本；版本0保留旧边界，版本1分别核原submit时刻
仍在producer范围、Host记账快照在其后且不超过关联Host完成。允许更早的另一Host
端点回调先记账时须明确归属，不伪造当前job内时刻。用原两轮日志生成新的独立报告，
保留原FAIL；新旧版本的正/负边界和实际C输出要覆盖，不能只放宽accepted上界。该
离线修复不需要新增硬件。随后继续配置/guard/due/relay metadata所有权迁移，未拆
完前不能删除work.pending；不靠缓存/r1/2ms/credit/PHY/相位或优先级扫描掩盖等待。

软件分账：最终21定向实际C ASan/UBSan（LSan off），160相关工具通过；原生/时钟/
内核仍为夹具。r2双SDK、493组件Git字节、实际调用/栈和243/99有序厂商payload检查
通过。r1第一SDK的KeyError选取错误及后续无manifest栈审计拒绝保留，不冒充成功。
实际新增note80B、SRAM/可写各+80B，详细路径及固件哈希见下文冻结记录，非完整预算。
本任务已完成r1～r5中间模型build清理291644015B，先留文件哈希/命令/元数据；源码/
日志/JUnit和最终r6 build保留，未触碰活动SDK或其他任务。SDK CLI scope字符串残留
模板r3字样，实际argv/expected_boards/manifest均为source-account r2，原记录未改。

证据根 artifacts/ws63-audio/source-host-accounting-hardware-20261124-r1：
  hardware-accounting.json与independent-accounting-replay.json逐字节相同；
  hardware-closeout.json、两份round/review、distribution-01/02原FAIL、postflight/
  runtime-code/retired-owners/final-custody及各选定原UART。软件r1～r6、SDK r1/r2、
  原失败构建和最终固件/四次烧录/两次采集均列入evidence-method的明确根目录。
封存11792文件479873916B，evidence-index.json SHA-256：
27907f6b5568893edff5098516c8595613bb393daa3948d2d52da247a2ee6007。
旧period-IRQ 9588文件索引全匹配，原备份未改。postcommit只新增校验，不动已封存文件。
重现（只读；NEW.json必须不存在，不访问设备）：
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-host-accounting-hardware-20261124-r1/evidence-index.json
  python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-host-accounting-hardware-20261124-r1 /tmp/NEW.json
source_distribution原命令及FAIL输出保留，未闭合新语义时不能将它当PASS。标准空口/
唯一包关联、校准E2E、安全恢复/普通SLE/长测、高格式低时延/AUTO和M0～M5未完成，
goal保持ACTIVE；原.gitignore/20个iso_probe无关改动不提交、不推送、不改历史。

2026-11-24 源Host记账两SDK及固定硬件矩阵冻结

r2两SDK完整exit0，493组件源逐Git路径/blob与c24d2f19一致（生产C同c50b1fc2），
Controller243/Host99有序payload与period-IRQ候选相同。新增Host记账实际FUNC/调用
审计、原所有构建检查通过；真实两SDK完整capture CLI以拒绝Session哨兵确认owner/
slot/accounting/IRQ-clock均1，不访问USB。r1第一份审计失败及无manifest的栈审计
拒绝均原样保留，不将后补核查冒充r1完整成功。

GDB note实际80B；组件SRAM输入175528/可写168884B，较原175448/168804各+80B，
单份记录，不跟随endpoint/cycle报告复制。不把组件输入段当完整整机RAM预算。
实际source copy路径576/生成448B（原656/528），Host记账112/关闭记账128B；OPEN
入口2960/保留2928B不变。全部仅选定调用/入口，IRQ/ROM/间接层/完整上下文峰值未知。
node1 signed1754112B SHA ba03d6500857cf8fee4354d03734a9536ef40d1225b884e4b452b7f2faf39f01；
node2 signed1754176B SHA cc851e4ec6a9bd2e2030be9b180b3e9cfc62b24f6d139bd6b6329003504dda84。
应用始0x230000，两者sector末0x3dd000；包仅原RAM loader+应用段，原备份不改。

当前period-IRQ旧候选T301/G305已fresh核对完整应用、SRAM/TCM/分发表、已跟踪池和
SSAP/LLCP/HCI/连接/watch静止，CPU恢复。pcm-source-accounting.json与hardware-r1/
matrix-plan.json同字节，固定G301/T305→G305/T301各1轮/每端双代名义3s/40sUART/
0retry，首安全失败停。保持320B/10ms/BODY/MIC/align4/EM保护、60ms/r1/2ms、credit2、
PHY/slot/源相位/优先级及pending串行；不做A重跑或性能归因，不以观察窗记源时长。
本批只301/305，无309/RF/LA/I²S。旧FAIL、LATE88/cancel238及完整goal不改。
证据source-host-accounting-sdk-20261124-r{1,2}及hardware-r1预检；软件21C/160工具。

2026-11-24 SDK审计入口漏选修正（生产C不变）

c50b1fc2节点的第一份SDK已编译/链接，在新增relay审计以KeyError owner_context退出；
第二份未开始。实际ELF owner_context=0x264a40/70B、source_owner_account=0x264514/
1300B，函数未内联消失。原因是新增选择列表误加到release_linked，而linked本身漏选，
不是目标缺函数或原厂ABI错误。修正选取入口并增加回归（遗漏列表会重现错误、Host
再次生成必须失败），原ELF重新审计全部检查通过，160工具测试通过，生产C493文件
不变。r1失败、原始ELF/日志及corrected-actual-relay-audit.json保留，不把离线补查当
完整SDK成功。下一r2仍沿同argv完整构建，不能跳过其余构建步骤伪造manifest。
此前评论中的“编译器内联”已由上述直接ELF证据更正。硬件尚未上新候选，goal ACTIVE。

2026-11-24 源结果交接与Host记账（第一个所有权迁移节点）

此前2394公开接受/938收集过期及全作业预算FAIL保留。本节点不改变原3ms预算、
生成周期/相位、无线参数、缓存、r1/2ms、credit、公开池或安全保护。

SOURCE_OWNER路径在原唯一work借用中执行audio_pcm_source_poll_observed一次，仅保留
≤80B source_attempt元数据（无PCM/额外队列/任务/Controller入口），由parent、stream
代次、core source owner、source lease及index绑定。原relay_job仍携带同次producer时间。
owner_context验证本Host后调用source_owner_account；正常STOP关闭前也核对。成功先
清pending再提交端点统计，避免回调/故障重入重复记账；错任务不能取走，错身份保留
并阻止rearm，不清零后冒充回收。排队取消保留原复制与结果，下一合法Host入口只记
账一次。实际PCM副本/源stamp/生成时刻仍在原core锁原子发布，没有第二次生成/提交。

新SOURCE_ACCOUNT_POLICY与pcm_source_accounting_version1明确观测语义：生成、原提交
和producer起止时刻不改；SOURCE_REJECT的used/credits/observed及SOURCE_SAMPLE的
accepted为Host交接后的实际快照，不是早先public准入时刻，更非空口结果。原始结果
及ticket不变；版本0旧日志不改、声明1缺证据/重复/混合策略失败。typed paired字段
通过现有registry/实际capture路径，不能靠日志猜模式。退休快照额外核对note pending0；
旧source id/borrows与native安全退休、credit及正式交付仍分账。

仍未开放并发：producer还借读endpoint配置/guard、更新due观察和原relay metadata；
work.pending/producing仍保护该借用，Host生命周期不允许覆盖它。下一必须继续迁移
这些访问及绝对定时所有权，不能仅删除pending或把本节点称为性能优化完成。

21/21实际C ASan/UBSan（LSan off）验证：原source/core交错、11个真实端点/relay用例、
5个旧relay变体、4个ZERO_TRACE组合。覆盖生成中STOP、入队取消、无credit、原截止、
Host中止、错误任务、只记一次、错parent不准rearm、STOP/START/RELEASE与零跟踪。
159相关工具测试通过。Controller/时钟/内核队列/完成仍是既有夹具；不宣称硬件竞态
或栈峰值/性能通过。最终源/命令/JUnit/工具日志见source-host-accounting-software-
20261124-r6，前r1～r5为逐步实现快照，未覆盖为硬件结果。

下一双SDK采用原IRQ副本候选相同argv，只改变已提交实现/新manifest字段；验证
Host只记账不重生成、实际80B note及完整静态/栈分账。当前SDK/硬件新增0，装机仍
T301=node1/G305=node2。固定有限两角色硬件必须另冻候选/身份/轮数/源时长及原门；
本节点不改变任何原FAIL或高格式低时延/AUTO/M0～M5要求。

2026-11-24 IRQ副本实际两角色收尾：观测完整，PCM质量FAIL/FAIL

实现ff3574c7，冻结33535be2；configs/pcm-period-irq-clock.json已按预定顺序执行
G301/T305、G305/T301各1轮，0retry，无第三轮。每端两代名义3s；八段源完成首末
实际2.988024～3.039963s，40s仅UART观察，不能记成持续PCM时长。本批仅301/305，
没有309、RF、逻辑分析仪或I²S操作。用户确认三板23121301/305/309应用区均可直接
烧写并保留候选；不扩大为启动器、校准、直接NV或eFuse写入授权。

实际2394生成/公开接受、拒绝0，另17个未生成源index。1231正式回调=1231数字消费
（393920B有效PCM）、1127补零，内容/重复交付/ISR应用回调错误0；32个有界保存
PCM样本经独立Python斜坡重建CRC匹配，不是RF CRC、MIC或全包逐一关联证据。
TX2394=1373安全退休UNCONFIRMED+938收集窗口EXPIRED+83 CLOCK_SAMPLE；原生队列
软件清退0、BUSY/STALE0。安全退休与credit归还不代表空口成功。公开HOST_LATE10/
UNKNOWN0仅公开有效性门计数，不证明native TX→RX UNKNOWN缺口为0。补零逐次原因
未闭合，原失败不改；不得用1231+1127当作2394个发送帧的一一配对。

8次正常STOP/20个eligible已正式交付尾帧均按原播放轴消费、尾帧取消/过期0，通道
保留再次START及最终RELEASE有证。最终source borrow0、active/busy0、id/serial1、
lease2；全部已跟踪PD/buffer/RX/公开池/SSAP消息/LLCP/HCI/连接/watch静止，credit2。
完整sector应用及填充、prepare SRAM、TCM、策略/IRQ分发表、TaskCB身份核对通过，
CPU恢复运行。最终保留T301=node1/G305=node2，未因失败强清资源或删除证据。
有限Host水位T3624/G3928（8192B栈），非所有IRQ/ROM/安全异常/动态资源峰值证明。

两轮原诊断/资源/镜像/新记录完整性门通过，但媒体原质量门均FAIL。2548原生事件
全部normal，LATE/skipped/cancelled/fault0。旧source-slot第二轮G301 LATE88本批未
复现，也未解释；此前取消238仍UNKNOWN。没有据两轮无异常关闭旧故障或追加重试。

八笔更新首生效事件各有install与post-push两个原生ISR时钟副本（16条）。parent/
child/installation/handle/lease/event及旧COST/EEQ时间点精确关联；八对都复制了同一
已有sequence/raw值。native coarse与目标差七笔-10、一笔-9；install距原读取结束
79～137us、post-push654～890us，原读取墙钟2～5us。它们只是最后驻留ISR读数，
不保证为当前callback的IRQ入口；coarse差不能直接换算精确准备余量/物理误差界。
没有新增radio/TCXO latch，两个有界复制仍有扰动，不宣称零开销。info4/node+20
的1000仍是原值，未证其完整ABI前不得命名准备提前量或LATE门槛。

完整作业墙钟T1184个mean5387.71us、G1210个mean4183.41us（含抢占/IRQ/等待），
原3ms全路径预算仍不能当作满足。不是纯CPU/WCET、配对性能改进或端到端时延。
source-slot仍保留原work.pending串行借用；接下来分离producer配置/scratch与Host
端点统计/relay_job/admit_guard所有权，用既有slot的ticket/generation/源stamp和
generated_us关联，不另增PCM队列。不直接删除pending，也不先改缓存、r1、本地
2ms门、credit、PHY/slot、源相位或优先级。新probe继续用于必需协议实验，不追加
相同短测或把LATE未知变成主线长期阻塞。

软件与构建分账：20/20定向实际C ASan/UBSan通过（LSan off；原Controller、clock、
allocator为夹具），142/142相关工具通过，两个SDK构建/实际ELF调用审计通过。
初次full在本任务/tmp配额失败，ctest未执行，不能记1673全量通过；初次工具5项
临时写配额错误也保留。仅对已终止本任务约2.1GiB失败重建目录清理，保留源、全部
文件大小/SHA清单、CMake重现元数据/命令/日志，不清其他任务；精确清理范围见
period-irq-clock-full-20261124-r1/{failure-scope,failed-build-cleanup}.json。

SDK493组件文件逐Git/blob一致；Controller243/Host99有序成员payload与旧source-slot
相同。实际cost120→192/status208→280/install3664→3736B；组件SRAM输入+434B，
其中可写+360（5份72B状态扩展），另74B SRAM代码/只读。不是完整整机RAM预算。
OPEN入口和2960/保留2928，源复制656/生成528B，非全调用链/上下文峰值。
node1 signed1753664B SHA 3d5db7a993b3f5f9e4826a24efd476b92dd81e288645b0f0630a46dc38496c1f；
node2 signed1753792B SHA a72f2a67a79d4ecddc3664ae3a690acf3e36a80b01e1771122e6e0424cab55a1。
两者应用始0x230000，实际sector末0x3dd000；原Flash/ROM备份未改。

证据根 artifacts/ws63-audio/period-irq-clock-hardware-20261124-r1：
  matrix-plan/round-01/round-02/review-01/review-02/hardware-closeout.json；
  hardware-accounting与independent-accounting-replay逐字节相同；distribution-01/02
  逐字节重放原观察器，16笔同票样本，原两份总FAIL不变；final-custody与runtime-code-*。
  evidence-index.json共9588文件330119990B，SHA-256
  e9111b78c6f596e6176297d07481cf562ff2a47799915f53c2de042430a0599b。
完整20C/142工具/双SDK及四次烧录/两次正常协议采集原始输出均在索引列明的根。
旧source-slot 6861文件封存独立核验全匹配，旧FAIL及原判据保留。postcommit仅新增
校验记录，不改已封存输入。重现（只读、不访问设备；输出用新的文件名）：
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/period-irq-clock-hardware-20261124-r1/evidence-index.json
  python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/period-irq-clock-hardware-20261124-r1 /tmp/period-irq-accounting.json
  python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-period-irq-02-g305-20261124-r1 --output /tmp/period-irq-distribution.json --budget-partition
活动实验/烧录/只读资源工具均已终止；原.gitignore及20个iso_probe无关文件不动。
标准空口封装/唯一TX-RF-RX关联、校准E2E、UNKNOWN/逐次补零、安全恢复、普通SLE、
长期运行及高格式低时延/AUTO/M0～M5仍未完成，goal继续ACTIVE。

2026-11-24 source-slot实际集成回归终态：质量FAIL/FAIL，第二轮native LATE88保留

实现d3346d7e/e6114775/dba18b18，采集字段修复7e0b65a9，最终冻结a427616a。两SDK
和138相关工具已通过，完整1667消毒器与仅换行后的3项验证边界见下文，不改历史。
原r1两次烧录成功后在串口/复位前拒绝（owner漏转交）；0受控PCM，第二槽未执行。
修复后r2首槽复用已装同一固件，G305/T301→G301/T305各1轮均终态，0retry；第二槽
确实交换烧录，不只交换日志标签。原失败批次、候选尺寸、固件/源码身份全部保留。

受控8段源first-last实际2.988860～3.039948s；40s只是每轮UART观察。2408生成/接受，
公开拒绝0，另7个未生成源index。1205正式=1205消费（385600B），补零1150，内容/
重复/ISR应用回调错误0；32个样本CRC经独立Python重建匹配，不是RF CRC/MIC或全包
TX/RF/RX关联。两轮质量仍FAIL，不把接收+补零的计数闭合当逐帧无线缺失归因。
TX2408=1337安全退休UNCONFIRMED+1042收集窗口EXPIRED+29 CLOCK_SAMPLE；原生队列
软件清退0，BUSY/STALE0。失败结果不阻碍安全退休/credit归还；UNCONFIRMED不是成功。
public HOST_LATE18/UNKNOWN0仅原公开有效性计数，不代表native TX→RX UNKNOWN缺口0。

8次正常STOP/21个eligible已交付尾帧全部按原轴消费、取消/过期0，保留通道再次START
及最终RELEASE有证。两端source id/serial1、borrow0、active/busy0、lease2；全部跟踪
PD/buffer/RX/公开池、SSAP父/派生消息/HCI/连接/watch静止，credit2，CPU运行。完整
各自sector-aligned应用/填充、prepare SRAM、TCM、策略/IRQ分发表、TaskCB身份均匹配。
最终G301=node2、T305=node1保留候选；未因失败复位清零、删除证据或强制回收。
Host有限水位max3928/8192B，非IRQ/ROM/加密异常或完整堆栈峰值保证。

第一轮原诊断门全通过。第二轮仅23121301_all_normal失败：G301 parent1/installation1
的event/group88为原厂LATE，2554事件=2553normal+1late，skipped/cancelled/fault0。
有界异常/来源记录完整且program_event88匹配；map valid、revision2、effective59680、
reference242/age1590us，源记录info0=61860/info4=1000、入口clock coarse61862等原值
已留存。它们不是实际回调CPU时刻、空口原因或同一SDU丢失证明；先核原生入口的时钟/
编程/IRQ队列边界再解释，不擅自归因map、无线干扰或新增tag。旧cancel238仍UNKNOWN。
按原门结束，没有第三轮或重跑，第二轮安全门失败不能被内容正确/资源静止掩盖。

现有读者逐字节重放两份原FAIL，完整作业墙钟分账：T1194作业mean4833.19us、
G1214作业mean4292.10us；含抢占/IRQ/等待，非纯CPU或WCET。原3ms全路径预算不能
当作满足，没有改目标、减少测量区间或以较小字段代替完整路径。source-slot是原子
交接/安全静止前提，仍保留原pending借用；端点统计/relay_job/admit_guard与源任务
所有权尚待分离。精确source-borrow交错仅软件强制，普通硬件启停不冒充该边界触发。

证据source-slot-hardware-20261124-r2/{hardware-closeout,hardware-accounting,
independent-accounting-replay,distribution-01,distribution-02}.json，late-event88-
preliminary.json及各selected UART；postflight/runtime-code/retired-owners/final-custody。
原准入失败与完整新候选回验在source-slot-hardware-20261124-r1；软件/SDK/失败见下文。
封存6861文件/402086981B，evidence-index.json SHA-256：
6e38765e9820058cbb94dfdf12bfd8b9b125982f87536d080076fd3a5eea970e。
复现（只读，NEW.json须不存在）：
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-slot-hardware-20261124-r2/evidence-index.json
  python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-slot-hardware-20261124-r2 /tmp/NEW.json
旧4225文件索引独立复核全部不变；postcommit/仅存提交后校验，不改已封存输入。
本批没有309/E310/RF/LA/I²S/第三方。标准线上唯一封装、校准E2E、逐补零/native缺口、
高格式低时延/AUTO、安全恢复/普通SLE/长测及M0～M5继续ACTIVE未完成，不改门槛。
下一接实际source/Host所有权拆分及LATE88入口调查，不做无依据priority/缓存/常数扫描。

2026-11-24 经7e0b65a9修复采集字段后，source-slot r3现装完整应用/prepare SRAM/
TCM/策略/IRQ分发表回验两板均匹配，所有跟踪池/source borrow/SSAP/HCI/watch静止，
CPU运行。原r1没有受控通信且已停止。现另冻结r2两个受控槽，仍G305/T301→G301/T305
各一次；首槽复用原成功烧写/回验固件，不重复烧录；第二槽按原授权交换固件。
名义双代3s/40s观察/0retry，所有参数/原FAIL门不变。尚未执行r2，不记通过。

2026-11-24 首批source-slot采集准入拒绝与字段转交修复（原r1保持失败）

冻结868b4eae后，G305/node2和T301/node1应用烧录均成功；但control_campaign在
profile准入、创建采集目录/访问串口/执行复位之前拒绝：typed source-slot0/1 requires
an actual source owner。没有受控PCM轮次/UART源窗口，第二角色未执行；固定r1不重试。
实际根因是coordinator_revisions复制slot版本1，却遗漏owner版本1，接收端校验正确
拒绝不完整输入。现将owner和slot一起按原类型复制，不删除owner/同角色检查或推导
默认1；没有改固件/门槛/标准字段。原镜像已装，不因此重复构建SDK。

新增实际projection单测（含bool/None/范围/类型拒绝），并以两份真实r3 manifest运行
完整CLI预检，仅将Session换成明确拒绝的哨兵；已通过所有配置前检，owner/slot均1，
无USB/复位/PCM。138项相关工具通过，首新夹具遗漏PSK实验声明的失败保留，补齐
夹具后通过，不更改生产约束。证据source-slot-capture-fix-20261124-r1。

r1原日志/phase=finished-failed-no-later-round保留，不把工具拒绝记为空口失败。两端
新ELF布局的source id/serial均1，borrow/active/busy均0、lease0、native池静止且
CPU恢复；这里只证明注册/静止点，不是源交错/正常PCM验收。实际完整新应用/代码
只读回验另在r1/post-abort-runtime；完成后再单独冻结经修正读者的两个受控槽，首槽
复用已装同一固件，不扩大源时长或自动追加通信轮次。旧原质量FAIL及全部目标保留。

2026-11-24 source-slot v1双SDK已完成，冻结两角色有限实板（当时尚未烧录）

实际代码d3346d7e、格式修订e6114775、版本化构造器审计dba18b18。r3两份SDK均
exit0，PCM实际调用114项分别全通过；各493组件路径/blob与dba18b18完全相同。
Controller243/Host99有序成员payload与b61c7ecf一致，容器SHA另存。源slot为私有
元数据，不入wire，不改变标准BODY、MIC或align4；仍为pending串行供给，非并发改善。

node1 signed1753024B SHA 0c407010f2c22cc39b8346e55797584556248497ea36f95259175929ebe9cdfd；
node2 signed1753152B SHA 1f45cba4c1f8074c73078bb66fb117cc72d13d278efa3e23d6e8bf5f469610cc。
按实际sector计算应用末端分别0x3dc000/0x3dd000，不沿用旧候选尺寸；均为0x230000
应用起始，原始0x200000起4MiB备份不覆盖。仅应用烧录，候选可直接保留；309本批不操作。

实际RV32 private constructor→submit.isra.5共享复制帧已查；源复制选定656B、生成
528B分别计算，不能相加成同一路径。OPEN入口和2960B、实际保留链2928B；组件
已分配SRAM输入175014B，可写168444B，较b61分别+336B；不是整机RAM/动态峰值。
实际DWARF stamp40B/TX槽728B/core17488B/source120B，离线布局不写入旧装机地址。
IRQ、ROM、间接调用和上下文开销未完整封顶，新候选仍须水位与实际静止核查。

完整1667/1667 ASan/UBSan为最后格式换行前版本，最终仅source.c条件通知/return拆行；
唯一差异逐文件保存，最后3项实际C消毒器再通过。106相关工具通过；旧两轮FAIL JSON
完整重放相同。r1 GCC警告拒绝、r2旧审计拒绝和手动误选参数均保留，不改成成功历史。
证据source-slot-sdk-20261124-r{1,2,3}/，SDK-identity.json、stack-node{1,2}/audit.json；
source-slot-format-20261124-r1及source-slot-stop-full-20261124-r1保存具体命令/边界。

下一configs/pcm-source-slot.json冻结G305/T301→G301/T305各1轮，两代名义3s/40s
UART观察/0retry，原质量FAIL独立保留；原诊断/内容/native/静止/完整镜像/TaskCB
失败停止后续槽。保持320B/10ms/60ms/r1/2ms/credit2/PHY/时隙及原优先级。新source
borrow屏障的精确交错仅软件强制，不把普通硬件启停当作硬件精确边界触发。当前
b61c7ecf装机和原FAIL保持，先完成新鲜静止/完整代码回验再执行。源endpoint统计/
relay_job/guard仍待独立任务所有权迁移；不得直接放开pending，也不把本节点作为
1039收集过期/取钟、标准RF、高格式低时延/AUTO或M0～M5通过。

2026-11-24 source-slot r2真实ELF与版本化构造器审计修订（未烧录）

e6114775的node1 r2已编译/链接，随后旧PCM调用审计仍要求owner直接调用
audio_submit_before而拒绝；node2仍未开始，r2不算完整SDK通过。补显式typed
source_slot opt-in：新build字段为1时，必须实际owner→audio_submit_source_before；
旧默认审计仍只接受原直接公开构造器，不由符号存在猜入口或删检查。实际r2 ELF在
新选项下114项全部通过；旧选项仍拒绝，删除真实调用边但保留callee符号也拒绝。
共106相关工具通过。原失败及离线误选cold/pending参数的调用错误保留，不是硬件
或媒体故障；正确重审仅为此已链接ELF的局部证据，剩余构建审计仍须新r3完整执行。
代码语义不变，301/305仍b61c7ecf；没有烧录或新的PCM/RF验收。

2026-11-24 d3346d7e首SDK编译拒绝与最小格式修订（未烧录）

source-slot-sdk-20261124-r1/node1.log保存真实GCC拒绝：source.c的通知条件与无条件
return同一行触发-Werror=misleading-indentation。node1 exit1，node2未开始，没有
产生可验收SDK或烧录。仅拆成两行，不关闭警告或改逻辑。与完整1667源码逐文件核对，
唯一变化是这处换行；最终3项实际C ASan/UBSan定向重跑通过，完整1667是换行前版本，
不混称相同字节源码的完整运行。证据source-slot-format-20261124-r1。下一新r2目录
重建两SDK，再核真实帧/输入段/构造器与资源布局；原硬件仍b61c7ecf，goal未完成。

2026-11-24 源→现有TX槽原子交接与STOP源静止屏障（历史软件节点，尚未解耦任务）

接48f1e9c0，开始复核HEAD/status/AGENTS和进程，未发现活动实验；原21项无关改动
保持。上一回合为实际代码/SDK/两角色实板进展。本节点没有操作设备，301/305仍运行
b61c7ecf候选；旧1148正式/消费、1225补零及FAIL/FAIL、原cancel238 UNKNOWN保持。

并发拆分的第一处接口缺口：audio_submit_before在复制提交后解锁并通知Host，Host
可以先执行TX甚至释放槽，再回到源函数；在源函数返回后补挂ticket/源身份有竞态。
现在audio_pcm_source经私有audio_submit_source_before进入与普通公开API完全相同的
core::submit复制/代次/期限/credit路径。原生IOB、BODY、TXPD/SED及RX入口均未新增。
每个既有TX槽另存40B私有source stamp，PCM副本、ticket及stamp在同一个core锁内
发布，随后才允许通知Host；失败不占槽/credit/票据、不发布stamp。普通公开提交写零
stamp，退休清零，禁止槽复用继承旧身份。没有第二个PCM池/队列/Controller提交路径。

私有布局/作用域：
  context/boot + stream generation + public ticket
    → stamp v1 {owner,lease,index,scheduled_us,entered_us,submit_us}
    → 原公共TX槽中的纯PCM → 原Host/backend → 原生标准BODY/IOB。
source id由core在init时单调发放，STOP/rearm不重置；不同source可有相同lease/index，
不能据此认为同一来源。ID/lease耗尽拒绝，不回绕复用。跨boot仍需已记录的boot身份。
这些字段是本地数据所有权/时间交接，不是标准PDU/事件组/组内SDU编号、对端证明或
源鉴权；原线上标准身份/分段重组与正式接收逻辑保持。应用仍提交纯PCM，不增加IB头。
audio_backend_tx_source_stamp仅在任务/锁外读取指定generation+ticket的已提交槽，
不退休资源；未标记公开SDU明确UNSUPPORTED，旧票/旧代返回STALE，失败不改输出。

同时补必要的STOP约束：core.source_borrows记录已认领、正在生成/提交返回的源尝试，
与public/native TX credit分账。SOURCE claim/return在同一core锁内更新它和busy；
STOP/RELEASE/保留通道重配置的成功，除原backend静止及尾帧排空，还须等源尝试0。
原操作超时仍进入FAULTED，不强清计数；rearm在源借用未归零时BUSY。native安全退休
仍须原backend证书，源退出不能冒充TX退休。端点source_run_closed把正常BUSY当作
关闭中的源，在实际STOP完成回调重取最终快照，不立即伪报资源故障或复用scratch。

当最后源尝试退出且成功的底层终止完成正在等待，冻结的boot-lifetime notify_retired
函数仅向原Host控制事件发通知。调用在core锁外，不借用户对象、不打印/入队PCM/
执行应用逻辑；其唤醒不发布状态，Host重做正常控制/代次复核。没有新增定时器或
延长2s停止预算，也没有对正常每帧额外发退休通知。超时FAULT仍按原轮询/恢复入口。

验证：实际C/core/source三定向ASan/UBSan通过；最终生产源码的完整1667/1667通过，
LSan关闭。覆盖通知中立即Host取走/完成/释放而源尚未返回、槽复用/普通公开无tag、
不同源同lease/index、rearm单调ID、ID/claim耗尽、stamp非法/重叠零发布、旧票/旧代、
STOP发生于复制前/后、底层完成但源未退出不能报STOP成功、超时保持借用并禁止rearm、
最后源退休通知以及同通道再次START。时钟/调度/backend/native退休为夹具，不是实板。
两份旧实板完整FAIL JSON经当前正式读者逐字段重放相同，未放宽判据；105项相关工具
测试通过。首工具用例将缺失函数错误当成all_edges字段、另一次误写不存在的测试模块，
失败日志保留，修正测试调用/断言后通过，没有改媒体实现去迎合测试。

新增pcm_source_slot_version=1由source-owner构建声明，配对schema拒绝混合/非法类型；
新builder必须实查owner→stamped constructor，旧build/读者仍允许原普通公开构造器。
栈审计跟随实际私有构造器及可见shared submit帧，不把它们漏算或同生成分支盲加。
资源快照按实际ELF读取source id/serial/borrows；单静态owner的serial正常保留1，
不当作泄漏对象；borrow非0不能判静止。新SDK/硬件读回尚待执行，40B×原8槽只为
元数据；组件/堆/栈/EM的实际预算由新SDK和后续实测分账，当前不宣称完整RAM界。

证据：source-stamp-software-20261124-r{1,2}、source-stamp-full-20261124-r1（早期
metadata版本）、source-slot-stop-full-20261124-r1（最终完整源码/命令/JUnit）。当前
Host仍用原pending串行借用、priority/周期/PHY/cache/r1/2ms/credit未变；本步为原子
交接及生命周期前提，不是并发供给或性能修复。下一新SDK核对后继续分离endpoint
统计/relay_job/guard与源任务，旧source-job v2跨post语义必须另作版本，不直接删除
pending。1039收集过期、90取钟拒绝、逐帧补零、标准RF、高格式低时延/AUTO及全部
M0～M5验收继续未完成。

2026-11-24 b61c7ecf/11cfe968两角色实板回归完成；质量仍FAIL/FAIL

固定G305/T301→G301/T305各1轮全部终态，0retry，不执行历史A或追加试次。
每端两代名义3s，8段实际首末生成完成跨度2.989949～3.041608s，40s仅UART观察。
第一轮正式442+111=553，第二轮265+330=595；合计1148正式=1148数字消费，367360B。
补零1225、另7个未生成源index，内容/重复/ISR回调错误0。32个保存的PCM样本CRC经
独立Python重建均相同；不是RF CRC/MIC、逐包TX-RF-RX唯一关联或物理E2E时延证明。

公开生成/接受2407、拒绝0；2407=1278安全退休UNCONFIRMED+1039 EXPIRED+90 FAILED。
本批90均为service CLOCK_SAMPLE，1039均可与service收集窗口过期计数闭合，原生队列
软件清退0；不是完整逐帧因果或空口结果。public validity HOST_LATE25、UNKNOWN0，
仍不等于25次准入迟到或native TX→RX UNKNOWN缺口0。逐次补零/完整native缺口未结案。

两轮原诊断安全门均通过，live map/正常协商安装与读回/正式BODY回调链有有限证据；
2550个原生事件全部正常结清，late/skipped/cancelled/fault0。旧event238取消原因
UNKNOWN仍未解释，不因为本批未复现而结案，也不归因本次公开deadline修复。
8次正常STOP保留通道，18个已正式交付eligible尾帧全部按原轴消费，取消/过期0；
再次START复用通道，最终RELEASE。不是1000次启停、故障/慢sink全部边界或长测验收。

实查收尾：两次运行均完整应用/填充、prepare SRAM、TCM、策略/IRQ分发及注册回验
相同，退休TaskCB身份/优先级核对通过。最终G301/node2、T305/node1直接保留本候选，
native PD/buffer/RX/公开池均静止、credit2；另外按当前ELF读取SSAP父/派生message/
buffer/next/executing、watch及LLCP/HCI/connection pending，均0，CPU恢复运行。
不强制清零或复位来伪造回收；有限Host水位max3928/8192B低于7KiB工程门，不是
完整IRQ/ROM/安全异常栈、堆或长期泄漏证明。309/E310/LA/I²S本批均未操作。

本节点证明公开交接边界修复的实际C反例/回归、RV32指令及正常两板链路/生命周期
回归；没有在硬件强制造成恰好deadline跨越，不能将模型边界实验称硬件触发验证。
两轮原质量均FAIL，不宣称改善1039过期、90取钟拒绝、源并发、同步/物理时延或AUTO。
源码b61c7ecf9137b14ee7161c98067618d1a482fedd，冻结11cfe968；签名精确身份见下段。

证据dispatch-deadline-hardware-20261124-r1的hardware-closeout.json、
hardware-accounting.json及字节相同的independent-accounting-replay.json；原UART、
postflight-{01,02}/、runtime-code-{01,02}/、retired-owners-{01,02}/及final-custody/。
封存4225文件/287953803B，evidence-index.json SHA-256：
42aea2121ec17252af3998cef738092bfda3c9f0eb66f30a1c08ce730e1e4a98。
前批3324文件索引独立重新验证相同；postcommit/仅放提交后校验，不修改已列证据。
只读复现：
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/dispatch-deadline-hardware-20261124-r1/evidence-index.json
  python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/dispatch-deadline-hardware-20261124-r1 /tmp/ws63-dispatch-deadline-replay.json
第二命令要求输出路径尚不存在。软件/SDK身份、原失败/修复前二进制、最终回归与
命令都在索引内；成功结束的两份本任务/tmp构建对象约71MB已按清单释放，源/日志/
失败二进制和重建参数保留，不清理其他任务目录。所有M0～M5/高格式低时延/AUTO/
标准RF/第三方/安全恢复/SLE/长期门槛不变，下一继续源/Host所有权拆分与真实收集预算。

2026-11-24 b61c7ecf双SDK及硬件就绪检查通过，冻结有限回归（历史：当时尚未烧录）

两节点最终SDK均exit0，现有链接审计通过；各493组件文件与b61c7ecf Git路径/字节
一致。原厂Controller243、Host99成员有序payload与57186891相同，容器SHA仍各记。
node1 signed1752576B SHA 513fbe8edb2aa1229415d43decd451f7a5497c9d2427ec0a36ffa3808fae8b30，
node2 signed1752704B SHA a4bbe96d557fbea9b9ab9fd89f13f057507a9c17260b14d7b10122f86e2b85f9；
实际大小及完整SHA由pcm-dispatch-deadline.json保存，不以缩写代替核对。
保留完整objdump -dS的tx_poll：node1在25b236/25b23a/25b240按无符号高/低32位比较
新dispatch与deadline，逾期到25b244 state3/-8、不进入backend；node2相应25b2a2/
25b2a6/25b2ac，逾期25b2b0。两份实际函数边界/指令与源码保存在SDK证据目录。
组件已分配SRAM174678B、可写168108B与上一候选相同；OPEN选定帧累计2960B，
较上一2928B增加32B，不能沿用旧栈数字；本批仍须读取实际任务水位。
均非整机RAM/IRQ/ROM/上下文峰值保证。

就绪：最新已装57186891的T305/node1、G301/node2均fresh静止、CPU恢复，顺序2000kHz
AP1完整应用/填充/SRAM/TCM/策略及分发表回验通过。未覆盖旧失败记录或复位清零。
冻结仅B G305/T301→B G301/T305各1轮，每端两代名义3s源/40s UART观察/0retry；
首原安全/生命周期/map/content/native/资源故障停止后续槽。A只读历史，不作A/B。
本批不强制制造100ms deadline跨越，硬件只能验证正常正式链路及生命周期回归，不能
替代模型在精确dispatch边界的反例。320B/10ms、BODY323/MIC4/align4/EM保护、60ms/
r1/2ms/credit2/PHY/时隙/任务优先级与全部构建开关保持上一轮；不宣称性能修复。
证据dispatch-deadline-sdk-20261124-r1及dispatch-deadline-hardware-20261124-r1；
下一按冻结矩阵执行，不新增纯软件矩阵或失败重试。完整goal仍未完成。

2026-11-24 核心 dispatch 新时钟越过公开期限：实际 C 缺陷修复（历史：当时未上板）

接 fbf7359b，启动前 HEAD/status/进程复核；原21项无关修改保持，没有活动构建/
设备实验被中断。上一 goal 回合为实板集成/证据提交进展，非等待或完成声明。
本回合没有烧录/复位/采样；当前两板仍保留57186891候选，原FAIL/FAIL不变。

实际core/audio_core.c::tx_poll先以t检查slot deadline，随后再次取dispatch。
旧代码未检查这个更新的时刻：若该读钟已达到deadline，仍将state置2并调用backend。
新反例在poll入口/控制推进/slot准入三次读钟均未过期，只在第四次实际dispatch读钟
推进到deadline；旧实际C触发backend的due>now断言失败，原日志/二进制/源保留。
这是公开100ms/显式截止的交接漏洞，不是原生收集窗口cutoff，更不是已证的969次
EXPIRED根因。两者不能合并。

修复复用已有dispatch值，在原core锁内、发布借用/诊断dispatch hook/调用backend
之前再次拒绝dispatch>=deadline。该未借出的公开副本走原state3/TIMEOUT完成路径，
回调一次、credit一次；不对其他state2借用提前回收。保留backend/native后续新时刻/
代次/资源/收集窗口复核。解锁后仍可能被抢占，本检查不承诺调用前绝无时间推进。
无新时钟读取、队列、缓冲、任务、优先级、周期、缓存、r1、2ms、credit或无线变更。

实际C ASan/UBSan完整1667/1667通过（LSan关闭）。新完整poll用例覆盖默认100ms及
显式短期限，在deadline-1、恰好deadline、+1三个边界；核对回调/credit一次、陈旧
完成拒绝、已有另一借用不被释放。其后仅增强tests/test_tx_flush.c，普通和带dispatch
hook的TX-only目标分别通过相同三边界，恰好4次已有读钟，过期不产生dispatch hook；
4项相关回归亦通过。完整1667所用生产C与最终C逐字节一致；最后新增TX-only断言是
单独回归，不冒充同一次完整运行。时间/backend/退休是夹具，非SDK或硬件通过。

证据：dispatch-deadline-software-20261124-r1（pre-fix-2.log/实际失败、fixed-*、
final-regression-*、final-TX-only-results.json）；完整源/命令/JUnit在
dispatch-deadline-full-20261124-r1。由test_host.py --sanitize --temporary-build复现；
可重建对象仅在成功退出后清理，失败及源码/日志保留。

并行只读重放最新两原控制轮、严格同ticket交集16/16，原quality均FAIL；全2405作业
STOP分布望远镜对账完整。T1195作业：due→生成入口均值1731.65us，core入口→TX
drain返回1524.63us，整体due→Host返回5498.39us；G1210相应604.89/1543.17/3612.19us。
这些是含IRQ/抢占的有限墙钟均值，不能作纯CPU、每帧原因或最坏界；最后stream2的
有界交集不外推全量失败。prior-round-{01,02}-same-ticket.json及
prior-current-path-summary.json保留实际来源/原镜像身份。原3ms声明仍未经验证。

后续源移交不能只删除work.pending：当前producer会修改endpoint统计、relay_job和
STOP共享状态，原pending确实承担互斥。应沿已接入audio_pcm_source把源记录/统计与
Host状态分离，保留单一公开复制入口、原截止和单调lease；已执行attempt静止前不得
重用scratch/配置。旧source-job v2的producer结束<=Host入口假设在并发模式不再成立，
必须以真实ticket交接另作语义版本，不能复用旧post拼接制造通过。不得重跑已否决的
单纯优先级/compile/cache/clock常数扫描代替这个所有权拆分。先完成本修复双SDK的
真实调用/期限分支审查，再接并发移交；安全/恢复/SLE/RF/高格式低时延/AUTO/M0～M5
保持未完成。

2026-11-24 57186891源owner两角色有限实板完成；原质量FAIL/FAIL保留

冻结89b95fa2，按pcm-source-owner.json完成G305/T301、G301/T305各1轮，0retry。
每板每轮两段名义3s源；8段实际首个至最后生成完成跨度2.988452～3.039936s，
不是40s持续PCM。40s只为各轮UART观察；烧录至受控reset之前的自主历史不赋予
未经记录的源运行时长。最后直接保留G301/node2、T305/node1；309/E310未操作。

本节点已证：真实owner生成→原公开复制→既有标准BODY/IOB→正式回调/sink运行。
每个START lease1→2、active/busy退休为0，2份SDK与实际完整应用/填充、SRAM代码、
策略/IRQ表/注册/TCM回验一致，TaskCB身份/优先级核对通过。先前只是未接入口的
节点现已跨过，但源仍保留原pending串行借用，不能称并发优化或性能因果通过。
source-job v2保留同post关联；owner分支的submit结束采样在owner返回之后，含其
少量记账与调用者记账，不能当成精确audio_submit_before返回点或纯API CPU耗时。

两轮分开报告（均为受控boot累计、非RF唯一配包）：
- G305/T301：T301正式558、G305正式99，均全部消费，补零530；原总质量FAIL，
  原全部诊断安全门通过。
- G301/T305：T305正式420、G301正式217，均全部消费，补零544；原总质量FAIL，
  G301的all_native_events_normal门失败，按原门槛停止本批，不追加重试。
- 合计生成2405、公开接受2405、公开拒绝0，另跳过5个未生成源index；正式/消费
  1294帧＝414080B有效PCM，补零1074不计有效数据。内容/重复/ISR上下文错误0。
  独立Python重建32个已保存样本CRC均一致；不是RF CRC、MIC或逐包TX/RF/RX关联。
- 2405公开TX结果＝1363安全退休UNCONFIRMED＋969 EXPIRED＋73 FAILED。
  服务准入拒绝含968 EXPIRED、71 CLOCK_SAMPLE、BUSY1、STALE1；原生接受1364，
  其中1363 programmed/returned、另1尚未programmed即软件清退，对入队后deadline或
  target-missed分支缺少逐票判别，不解释为硬件flush。FAILED73不能全写成取钟失败。
  BUSY/STALE/队列清退与下述cancel同板出现不证明是同一帧或共同根因。
- 8次正常STOP有25个已正式交付尾帧，25全部消费，尾部取消/过期0；再次START
  复用关联通道，最终RELEASE。只证明本批有限情形，不代替1000轮或故障恢复。

异常必须保留：G301 fence next/settled641，normal640、cancelled1，late/skipped/fault
均0；cancel trace的event/group238、raw word0=73380。RAM入队source采样seen0，未匹配
到该取消；其来源UNKNOWN、无实际callback CPU时刻，不能归因空口丢失、正常STOP、
某个信道或source owner。首事件/前8事件live map一致不证明事件238的实际map/信道。

统计范围纠正：public validity gate的HOST_LATE拒绝8、UNKNOWN拒绝0；前者不能直接
写为8次periodic准入迟到，后者不能写成native TX→RX UNKNOWN缺口为0。
1074补零逐帧归因、完整native退役→RX缺口、回调/协议偏差与物理E2E尚未本批闭环。
初版临时accounting错误读取IDENTITY（实际为SESSION）和含混计数名的失败/旧JSON
均保留；最终source_owner_accounting的scoped报告和只读重放一致，不修改原硬件FAIL。

实查收尾：所有已跟踪native PD/buffer/RX/public池归零、credit2；另以实际当前ELF
读回SSAP父/派生message/buffer/next/executing、watch、LLCP/HCI/connection pending，
均静止且CPU恢复运行；无强制清零或重置来伪造软件清理。有限Host水位max4132/8192，
低于本阶段7KiB工程门，但不是完整Host/relay/IRQ/ROM/安全异常上界或堆峰值证明。
候选签名/源码/全部原UART/读回和计数见source-owner-integration-hardware-20261124-r1，
hardware-closeout.json、hardware-accounting-scoped.json、independent-accounting-replay.json、
postflight-{01,02}/、runtime-code-{01,02}/、retired-owners-{01,02}/和final-custody/。

本批封存3324文件、300891841B，evidence-index.json SHA-256：
245493f7c15e1783c318be874c09eb9210fac5ba5ad2018b65ef2ac4a11fa643。
逐项回验3324/3324；这只证明所列文件完整性，不把原FAIL改为通过。复现只读核验：
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-owner-integration-hardware-20261124-r1/evidence-index.json
复现独立计数（输出路径必须不存在）：
  python3 tools/ws63_audio/source_owner_accounting.py artifacts/ws63-audio/source-owner-integration-hardware-20261124-r1 /tmp/source-owner-accounting-replay.json
封存内analysis-tools/保存本次计数器源码；postcommit/仅收提交后核验，不修改已列原件。
源码571868916b0a01748f5a9eb3b2757d926475e5f7、冻结工具/配置89b95fa2a2d2dff6c5d2c0291c0e951027baa875；
两份签名固件SHA-256分别为node1 a3306d98f255f5de60859bcdd635cdb53169779a72a26c8c0a82d723f5ccb937、
node2 ccdaa9e0e850b4e8bfd34ea933c66cc913f4605dd94aa105fe793bd5fa11d3af。

下一实际缺口：保留已接入owner，核查同ticket准备/Host派发/原生准入等待，重点仍为
969失期与71取样失败，以及取消238/BUSY/STALE支线。生成已全量公开接受，不得只
删除pending或增队列/credit、改cache/r1/2ms来宣称解决；并发移交仍须隔离端点统计、
scratch/lease及版本化每ticket观测。原99.9%、校准时延、安全/恢复/SLE/长测、标准RF
唯一封装、第三方、高格式低时延/AUTO和M0～M5全部保持未完成。

2026-11-24 串行源owner硬件候选冻结（历史：当时尚未运行新PCM）

实现57186891的两个SDK均通过、493组件文件逐Git路径/字节匹配；仅增加
--pcm-source-owner，其余所有media/radio/安全参数与原b906相同。原厂Controller243、
Host99个成员的有序payload完全相同，容器哈希不同仍分别记录，不把容器说成相同。
node1签名a3306d98…、node2 ccdaa9e0…，均只写应用0x230000起，擦除对齐结束
仍0x3dc000；FWPKG的kind0 loader只作原RAM下载器，不是写启动器。完整身份在
tools/ws63_audio/configs/pcm-source-owner.json与source-owner-integration-sdk-20261124-r1。

静态输入段SRAM174678B/可写168108B，较b906各+272；选定OPEN仍2928B。
修正stack_audit的源路径为实际producer→owner→public copy（512B）或generator
（512B），配置144B、close64B、private guard32B分别记录，顺序分支不相加。
旧直达copy边缺失的首份node1审计保留；新两份实际边全部核实。均不是整机RAM/
任务栈/IRQ/ROM/间接调用/上下文峰值保证，工程栈水位仍须硬件检查。

硬件就绪已实查：无其他相关设备进程；按实际旧ELF/flash记录完成两板资源快照
与串行2000kHz完整应用/填充/SRAM/策略/分发表/注册/TCM回读，均匹配且CPU运行。
source-owner-integration-hardware-20261124-r1/preflight{,-runtime}保留原始证据；
这些是旧候选的就绪检查，不计作新PCM源轮次。新矩阵G305/T301、G301/T305各1轮，
每板双代名义3s/40s UART/0retry；原诊断安全故障即停止后续slot，质量FAIL独立保留。
review_pcm_round复用原review的全部安全条件，只另写新报告、不改raw round；已在
原FAIL轮回放为diagnostic-only可继续、原总FAIL保持。RF/第三方/高格式低时延/AUTO/
安全恢复/SLE/长测及完整M0～M5仍未完成，不以本冻结宣布通过。

2026-11-24 接续64a8770a：源 owner 已接实际串行 relay（实现57186891，历史软件节点）

退休取证接续：periodic_native_snapshot按显式owner版本增加实际active/busy/lease与
endpoint快照结果检查；GDB已从node1新ELF解析真实宽度/位置，不把host模型结构体
偏移套进固件。runtime_image.py整理原runtime-driver的串行2000kHz AP1只读回验，
以本次flash-record和quiet/resumed快照为门，逐字节核对应用/填充、SRAM代码/策略/
IRQ表及注册/TCM。没有flash/reset/halt/write；资源快照的halt/resume另行记录。
已用新ELF与真实旧flash元数据做负向验证：在创建输出/访问USB前拒绝，不混用轮次。
新工具尚待本批硬件执行证明；具体入口/依赖/输出/副作用见tools README。

默认OFF --pcm-source-owner，只允许原 normal STOP/PSK4M periodic BODY；保留原
Host11/relay25、pending借用、320B/10ms、cache/r1/2ms/credit/PHY/时隙。它尚未打开
并发源，不以这一步宣称排队/吞吐改善。其作用是让已验证 owner 真正接到运行入口，
为后续移交端点统计而去除共享巨型端点状态提供可实板验证的过渡。

audio_pcm_endpoint_init_format 初始化一次静态 owner；source_alignment_poll 只在
真实源时间参考通过后发布冻结配置（含原 generation 偏移的 ramp 起点）。生成使用
audio_pcm_source_poll_observed 复用 relay 已采 TCXO 的原 index 决定，防止新增取钟
将预先选定帧改成下一帧；完成/公开提交继续读新时钟、重查状态、沿原 nominal+100ms
截止。source_owner_admit 在提交前保留原 work 借用/fault检查，任务上下文、core锁外，
不是应用回调或新 native入口。STOP/故障/REARM 的原 source_run_closed 关闭 owner、
确认busy清零并冻结状态；原public/native STOP/RELEASE/credit静止仍各自必需。
原source_pcm_frame仅为保留对照；owner生产路径不调用它，不增加另一套IOB提交。

SOURCE_OWNER_POLICY/CYCLE version1只在启动/退休报告输出。每次START的lease严格
增加，计数与CYCLE_SOURCE和累积CYCLE的差值对账；generated、copied、declined和skipped
分开。active/busy归零不等于native退休或应用交付。现有source-job v2仍适用，因为
producer仍在Host入队前完成；没有伪造并发版时序。正式BODY读者按manifest版本校验，
版本缺失/混合、丢行、重置lease、未静止或计数不符均失败，保留其他正式交付事实。

实际endpoint+owner+public core+work桥接定向10/10通过；完整1667/1667 ASan/UBSan
模型通过（LSan关闭）。其中9个新端点场景均使用独立进程的首次初始化，未为通过而
重置owner；覆盖两节点、取消Host item、STOP后再次START同路径/lease2、陈旧代次、
原截止过期、credit耗尽后退休恢复、生成中public STOP及work撤销的提交保护。
相关Python工具回归结果与命令在source-owner-integration-software-20261124-r1；
保留初次夹具main宏冲突/跨boot重用拒绝的失败，不算生产或硬件失败。
下一步先构建两份精确候选并审计实际调用、栈和镜像，再冻结两G/T映射各1轮、每端
两段名义3s源/40s观察/0retry。当前新硬件0；原b906两轮总FAIL及M0～M5全部未完成。

2026-11-23～24 接续 fd5aeadb：PCM 源所有权首个实现节点（历史：当时未接入口）

实现提交69c01e0a3b03132b234d1d8ca1a4b29588d45b85。三阶段证据统一封存于r3的
evidence-index.json：1539文件/24716539字节，SHA-256
6b44c9a3d1215411ec03cf1168ddf6611c96ab38fd69aa66f7c0f60f2db28f87。
完整组件492个文件与最终测试快照/该源码提交逐文件比对，核验记录在postcommit/。
验证命令：python3 tools/ws63_audio/verify_evidence.py index
artifacts/ws63-audio/pcm-source-owner-software-20261123-r3/evidence-index.json。
该命令仅校验列出的文件完整性，不重跑测试、不烧录、不将阶段结果升级为硬件通过。

当前 live 候选仍是 b90682cf 的串行 relay；源回调必须先取得 work.pending 的独占
借用。核对当前 Host11/relay25 和原 TX_WAKE 后，两板 coalesced=0，不能将大量
EventWrite 直接说成实际重复抢占，故本轮没有盲改通知、优先级或再次做旧 ABBA。

新增 core/audio_pcm_source.{c,h}，通过现有 audio_submit_before 复制纯 PCM。
只有状态/元数据；scratch 由调用者提供，不增加 PCM 池、原生 credit、IOB 入口、
堆分配、任务或协议所有者。CMake/SDK 源列表已注册，但 audio_entry/endpoint 尚未
调用它；这不是一个已经改变活动流时序的固件。

所有权与时间契约：
- Host 仅为已经 STREAMING 的实际 format/stream 发布配置。格式逐字段匹配当前
  core；不从池容量扩大能力。起点/终点/样本偏移/模式在一个 lease 内冻结。
- 同一个 core lock 保护源状态和生命周期；生成、公开复制及 notify_submit 均在
  锁外。单生产者持有 scratch，公开接受后核心固定池拥有副本。没有 native 轮询。
- 时间轴为 origin+index*period；跳过已错过的 index，不突发补发或失败重试。
  原截止仍为 nominal+100ms，实际生成完成另存；不能以生成晚为由延后截止。
- stop 关闭新 attempt，BUSY 表示已取得所有权的 attempt 尚未结束，可能正进入
  public copy；Host 还必须请求原 public STOP，由其状态门闩决定并发提交。
  生成中已观察到取消则不提交；copy 接受后取消不能抹掉接受事实。源静止不等于
  TXPD/缓冲或 credit 已回收。不能释放 busy scratch，不能同步等待自己的回调。
- 已发布实例禁止 init/reset；正常再次 start 保留单调 lease，旧 lease 不会复活。
  index 是本地源采样轴，不是线上组内 SDU 编号、ticket 或跨端全局序号。

tests/test_pcm_source.c 复用实际 audio_core/PCM generator，交错注入 Host transmit、
生成中取消、提交通知中 STOP/重入、credit 耗尽、晚生成原截止、旧 lease、编号越过
65536、输入/输出与自有存储重叠及计数边界。调度、时钟和 native 退休是夹具；
即使 ASan/UBSan 通过，也不能写成实际并发调度、无线交付或恢复通过。

接续的最小运行入口缺口已具体化：audio_pcm_endpoint.c::source_alignment_poll
发布源配置；audio_entry.c 现有 relay 调用 poll；Host 在 STOP/故障/重启先关闭并确认
源静止，再复用 scratch/配置。现有 endpoint 的统计/relay_job 不能被第二任务直接
改写。应由有界元数据移交，而不是新增 PCM 队列。ws63_native_work.c 的原 pending
屏障不能直接删除；必须先隔离源所有权。旧 source_external 要求 producer_exit<=
Host enter；并发源必须单独版本化观察，不伪造旧的一次 post 对应一次源作业证明。
完成这些入口与观察后冻结候选，两角色各一轮、两段 nominal3s、40s观察、0retry；
保持320B/10ms、cache/r1/2ms、credit、PHY和时隙。不是继续无期限增加离线组合模型。
本节点 SDK/实板/RF 新增0，旧总体 FAIL 与高格式低时延/AUTO/M0～M5 均保持未完成。

软件证据：artifacts/ws63-audio/pcm-source-owner-software-20261123-r{1,2,3}/。
r1 首次完整构建因 /tmp quota 未进入测试，后续沙箱启动也报 synthetic /tmp/.git
quota；r2 转根文件系统后暴露旧 handoff/prepared 两目标遗漏 AUDIO_SDK_HEADERS。
补同其他目标的 retained-header 路径；这不是删测试或改协议。另 GCC16 定向构建在
既有 audio_radio_time.c 的有符号125us运算处报 sign-conversion，未将其改为通过。
最终 Clang ASan/UBSan 结果、源哈希及命令以 r3/result.json 为准；LSan按已有工具
限制关闭，不能宣称 LSan 验收。只清理本轮已退出的可重建对象，原失败/源/日志保留。
完整1658/1658通过；随后仅补充pre-copy取钟点取消和输出alias断言，相关目标重新
构建/运行1/1通过（final-regression-result.json）；其余生产源码及原1657用例未改。
source快照已保存最终测试，旧测试另存pre-final-regression-test.c，原result.json
哈希集合不改写。没有把两个不同源版本的完整测试说成同一次运行。

2026-11-23 复用既有同票窗口细分：当前首轮最后stream2仅8个可关联前缀，不能外推
1060 EXPIRED或最坏上界。305/ticket305的clock_observed→selection_done为985us，
其中原最大GLE IRQ区间572us、最大Controller任务区间153us，相互不重叠，并集725us；
余260us仍未被这两段归因，不能命名纯CPU。ticket307的claim_after→observed为1130us，
最大IRQ/任务并集735us、余395us；这里连同调用前等待，不能称锁存器等待1130us。
两例都是取钟成功后的SELECT拒绝，不是60 CLOCK_SAMPLE中的取样失败现场。

实际保存的handler=0x14d400、IRQ47，及task6/entry0x14d368/priority1，对应本机b906
node2 ELF符号dts_osal_gle_isr、bt_thread_handle。GLE wrapper可承载多种Controller
事件，没有证据把该IRQ直接归到某个child IOB事件、固定坏信道或RF干扰。
原first4最大IRQ/任务记录只定位已保存区间，一般可重叠，分析采用并集而非盲加/盲减。
backend_submit_return旧名称仍仅为结果诊断采样点，不是精确C返回时刻。
严格原critical_path读者未修改，原质量FAIL与8条覆盖边界保留。源/.json/ELF身份在
pcm-dispatch-coverage-software-20261123-r1/same-ticket-scheduling-review.json。
下一源/Host闭环应显式考虑Controller占用与工作响应预算，不重复已否决的copy-first/
扩大IRQ事务，也不移动r1/2ms/cache/credit来消除失败。新硬件0，goal ACTIVE。

2026-11-23 接续观察契约更正（生产/无线参数未改）：原公开拒绝已有实际-5返回，
不是API原因UNKNOWN；generation2/source index260，源完成较计划晚6214us，随后
公开used2/credits0。哪个原生资源在途/已退休待收集及它和partial1的精确关联仍未知。
详ssap-prebind-owner.txt与pcm-dispatch-coverage-software-20261123-r1。原严格dispatch
完整population要求不改；离线工具只将该失败保留为显式失败分项，不再丢整板PCM/
STOP/map，126工具测试及两原UART重放，原质量仍FAIL/FAIL。新硬件/RF/源码C变化0。

# 源帧与实际 Host 回调的运行预算

2026-11-05，接续 f386a4ca / 4794bf3b。属于当前 ACTIVE 的 WS63 完整时隙／业务预算
工程，不是完整 AUTO、stereo5ms/30ms 或 M0～M5 完成声明。

## 参考与实际缺口

3322／3372 的完整方向包时长、跟随间隔、向上对齐、双向／多成员累计、排列和安装
路径已有独立复现；Host 250us 和内部 125us 的单位纠正及精确地址见
[radio-slot-budget.md](radio-slot-budget.md)。复用 `radio-schedule-reference-20261104-r4`
与 `radio-schedule-reference-recheck-20261105-r1.json` 的 30 输入／24 输出核验，
不重复拆库；参考 ROM airtime 函数体和参考硬件效果仍未证明。

WS63 当前 proposal／peer／native 已共享完整 PHY／slot／父窗口计算，不能再描述为
所有参数仍固定 46／23。仍须补齐的预算执行链是：

| 预算环节 | 当前状态 | 下一验收边界 |
|---|---|---|
| 每向业务、SDU/PDU、PHY、方向槽、NSE及父相位 | 固定支持子集真实执行，组合业务模型已测 | 生产所有者的一致业务／peer／安全／资源快照，候选真实初选 |
| 源准备、Host 串行占用、收集 cutoff、对向 r1 | A8/R6 与相位 solver 已执行；3ms job 仅声明 | 本阶段直接测实际所属 post，不能仅测生成循环或猜同 due |
| FT、跨组引用、两个原生 credit、多 SDU 连续供给 | 单 SDU/new1/FT1，正常退休有账 | 最坏持有、分片身份和异常静止／资源租约；不能用平均速率替代 |
| 候选接受、生效、回读、失败回退 | 固定配置正常协商／安装已有 | 业务 AUTO 与完整运行更新事务，双向参数一起生效，保留代次隔离 |

历史 4794bf3b 的 16 条源明细中，只有 3 条被同 due 的 deadline post 实际包含；
另 13 条生成早于那个未来 post。旧观测保留未知，不能调整匹配规则制造通过。
原因见 `ws63_native_work::execute`：pending 在回调执行中保持占用，此时新 IRQ
属于未来 post；当前普通／退休触发的 Host 回调仍可能已经执行源生成。

## 隔离实现与所有权

新增 `--pcm-source-jobs` / `WS63_AUDIO_PCM_SOURCE_JOBS`，要求原 source-budget、
service-timing 和 wake 诊断同时开启。两端 metadata 必须为显式、同值 bool。
关闭开关时保留原行为、旧报告格式和固定相位对照，不增加公开支持模式。

- `platform/ws63_native_work.c` 在真正执行注册 callback 前后各读一次 TCXO，保存
  实际 post 编号、入口和返回后采样点。只在注册 Host 任务、执行中、正确 parent＋
  stream 代次接受源标记；同代次不能清证据或修改预算，陈旧代次／重复 index 拒绝。
- `app/audio_pcm_endpoint.c` 在 START 设置诊断 scope；每次生成／提交尝试后直接
  标记当前执行 post，包括提交失败的尝试。诊断返回值不改变协议提交结果，错误
  单独累计；不能让观测失败变成成功或改 credit 生命周期。
- 所有尝试累计 marks/completed、超预算、拒绝、时钟错误、峰值和饱和标志；仅
  保存前四条固定容量元数据，无载荷复制、分配、通知、ISR 应用调用或逐帧打印。
- `audio_service_session_rx_events_report` 在既有 media／security 静止边界读取；
  当前回调若还持有源标记则返回 BUSY，等待下一次真实 Host post。避免把退休后
  冷 UART 输出的约秒级耗时算进源 job。重入／BUSY／失败不改调用方输出。
- `ws63_pcm_source.h` 提供同一 3000us 声明，供相位计算、scope 与 receipt 使用；
  没有从实测最大值自动扩大预算，没有调整14/13、A8/R6、1ms setup、2ms r1
  保护、60ms缓存、优先级、credit、PCM长度或内容。

测量区间为**计划源 due → 实际所属 callback 返回后的 TCXO 样本**，包含排队、
源准备、提交、回调内其他工作及抢占；不是纯 CPU 成本、RF 时长或跨板时延。
入口样本在解 IRQ 锁之前，返回样本在恢复锁后，含该包装的一部分开销；不包含后续
wake trace／rearm／厂商分发退出。新增每 post 两次 TCXO 读取和常量元数据开销
会扰动时序，尚无其硬件误差／最坏抢占上界。有限样本全部低于3ms也不构成未来界，
仍不设置 physical_bound_verified、AUDIO_PROOF_SERVICE 或 PROOF_ALL。

原生 FSM 队列可能分配内存，且实际承载源／RX／完成工作。本阶段没有证明整个
稳态数据链无堆；已纠正旧头文件“不是PCM数据路径”的过强注释，后续须独立核查。

## 独立校验和静态调用

复用 `wake_budget_evidence.py`，显式新开关才增加 `direct_source_jobs`，旧同 token／
ticket 报告和未知值不变。核对 scope、任务上下文、唯一索引、真实 post、有序时刻，
与正式源采样／schedule／拒绝明细精确关联；全部 marks/completed 必须与端点
attempts、submitted+rejected 对账。原 control/PHY FAIL 不改。

元数据完整与预算达标分开：后296条中的超预算也必须计入总数，即使前四条全满足；
`observation_pass` 可为真而 `observed_jobs_within_declared_budget` 为假。
全部统计仍不等同对端正式接收、按时消费或未来上界证明。

SDK最终 ELF 审查实际 execute→enter/callback/leave、endpoint→scope/mark、
冷报告→owner read，活动观测函数无打印／分配／enqueue／间接回调。r1曾被旧审计
拒绝：GCC 将两处旧 wake trace_clock 合并成一个以 `jal s3`／`jr s3` 返回的共享
代码块，event_inner 则内联到 event。现按真实控制流验证**两次逻辑 clock 调用**及
其直线 helper、唯一时钟调用、正确返回寄存器，再验证包围唯一 callback；不把
任意内部跳转当成证据。保留错误寄存器、跳过读取、错误回调／打印的拒绝测试。
原非 outline 固件的报告不增加新字段，两份历史 PHY 回放逐字段相同。

## 软件验证与复现

原始输出均在 `artifacts/ws63-audio/`，软件索引为
`source-jobs-evidence-20261105-r1/index.json`，含冻结源码、命令、失败及哈希。

- `host-source-jobs-20261105-r1`：204/204 ASan+UBSan；大池 `host-source-jobs-pool-20261105-r1`：205/205。
  新模型覆盖无 deadline 的普通 post、回调中 IRQ 属于未来 post、失败提交、代次／
  重复索引、读 BUSY 不改输出、超过四条继续统计、后续超预算和新父代次重启。
- `source-jobs-tools-20261105-r5.log`：135 项通过。r1/r2 是新反例误改了同名旧记录
  的 fixture 失败，保留；改为限定新段，未放宽生产校验。错误 scope／时刻／ticket／
  总账、删行、重复行、截掉后续 overrun、版本／类型／配对错误均拒绝。
- 两 SDK 和实际调用审计通过：node1 `build-source-jobs-node1-20261105-r2` 清单432/432，
  node2 `build-source-jobs-node2-20261105-r1` 425/425；各231份 C/H 与当前实现相同。
  signed SHA256 分别为 `234a1e30b48ec8c0fb0d404ca5f414f7f270e895891fece7d953a1bf12015dd4`、
  `a6e40406db7f7d81d04eb98270b3b2ef52bb823f5045c496428c4556833c1000`。
- 静态组件 SRAM 输入130359B／其中RW130331B，比旧版+536B；node1代码/RO162081B。
  所选 OPEN 驻留2720、构造2880保持。新增 entry/return clock frontier 各80B，
  不是同时相加；endpoint mark/scope/cold read 的部分SP保留未知。ROM／间接调用／
  中断保存仍未知，不写成完整栈或全机RAM上界。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_service_timing_evidence test_radio_math_audit test_phy_evidence test_control_campaign test_stack_audit test_pcm_profile test_tx_acceptance_evidence test_rx_identity_evidence test_secure_pcm_evidence
# 同 source-phase-budget.md 的构建选项增加 --pcm-source-jobs；两 SDK 串行，完整 argv 见索引。
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json > artifacts/ws63-audio/RUN.runtime-budget.json
```

上述测试／构建／离线核验不操作设备。软件小里程碑提交时两板尚未烧录新候选；
随后两种物理角色结果另记，不挪用4794bf3b。完整业务初选／更新、多SDU／资源峰值、
native RX错误、物理校准、stereo5ms/30ms、持续PCM、安全恢复／SLE／长测继续未完成。

## 499bbebf 首轮揭示：多个 timer token 可以属于一个真实 post

`control-source-jobs-g305-20261105-r1` 已结束。最初离线输出
`control-source-jobs-g305-20261105-r1.runtime-budget.json` 保留 observation FAIL：
T301 的 ticket2/index1/due3660200 同时匹配两个 token，旧代码一律视为歧义。
原 control-result、PHY、固件和原始 UART 均不修改。

直接记录：token2/3 fired3660217/3660385，enqueue3660512..3661922，均属于
post218，Host entry3660560/exit3661814 完全相同；源生成3661218 位于其中。
两次 IRQ 都在 enqueue 之前，joined 原值均0，不能依赖 joined=1 才识别共同所有者。
这是两次真实 timer 观测、一个串行 callback，不是两个可任选的源回调。

`_one_host_owner` 现在只在 **post＋Host entry＋Host exit 三者全部相同** 时合并
所有者；保留全部 token。任一 post 或区间不同仍拒绝，绝不靠相邻、同 due 单独或
新 direct 记录覆盖矛盾证据。原唯一-token字段在这种情况下保持 null；RX 每个
token 的 timer迟到／fire→Host分别列出，不挑较早／较晚 token 制造一个数值。
同一真实 callback 的 Host→生成／dispatch 与源job耗时仍可计算。

使用新工具生成独立 `...runtime-budget-r2.json`，首轮两端 metadata核验均通过；
这只纠正本地归属模型，不改变任何正式PCM／期限／质量判据。直接计数仍为300/305，
未超3ms，最大1890/1609us；这是有限运行观测，不是处理上界。
136项相关工具测试通过，`source-jobs-owner-tools-20261105-r2.log`；包含相同post的
两token、RX双timer值分账，以及不同post／区间必须拒绝的反例。两份4794bf3b的
旧runtime板报告逐字段相同。独立软件索引`source-job-owner-evidence-20261105-r1/`。
两种物理角色的完整硬件结果另记，不以该离线修正宣称硬件验收通过。

## 499bbebf 两板与角色交换结果

使用上文两份已核验签名镜像，四次应用分区烧录／nRESET均exit0，记录输入镜像哈希，
不是独立Flash回读。G305/T301先测，再交换为G301/T305；没有改变固件、RF、标准PCM、
source policy或验收器。每轮请求3s音源，完整观察45.173383533／45.191881383s，
不是45s持续业务或最终48k24/stereo5ms。当前仍1440B/10ms **mono**、60ms缓存。

| 映射／本板 | 实际源job数／最大due→return，us | 最大整个callback，us | 正式RX／消费 | native RX错／补零 | r1迟到／过期准入拒绝 |
|---|---:|---:|---:|---:|---:|
| G305/T301：305 | 300／1890 | 1869 | 299／293 | 0／0 | 0／0 |
| G305/T301：301 | 305／1609 | 2319 | 299／296 | 1／1 | 0／0 |
| G301/T305：301 | 300／1867 | 1888 | 292／286 | 3／7 | 4／1 |
| G301/T305：305 | 305／2168 | 2242 | 300／297 | 0／0 | 0／0 |

全部1210次源attempt＝marks＝completed，source skip／提交拒绝／观测拒绝／时钟错／
overrun／饱和均0。16条源原始记录的任务、代次、index、ticket及实际时间与端点精确
匹配；两种映射的直接观测均完整。旧唯一timer token匹配仅1/2及1/1，另有同post
双token及无deadline普通post；这些不足没有被填成虚假唯一token，新的直接链路
独立补齐了实际源任务归属。

source callback有时在计划due之前进入，因此整个callback可比due→return更长；
T301的2319不能与1609相减后称为生成或排队上界。6条同时拥有旧wake及新direct
区间的记录中，direct入口晚3～14us，direct返回样本早13～20us。这只是具体样本的
两套采样点差，包含元数据操作，不是新增观测的完整成本或未来误差上界；不从任何
耗时中减掉这些数字。未测仪器、真实oscillator误差、频漂或外部同帧端到端时延。

四端均fault0，正式STOP／RELEASE异步result0，TERM／ACK成对退休；公开TX/RX池、
native引用、TXPD、buffer及队列在所列最终快照归零、credit2。每轮两向公开提交＝
native提交＝programmed＝returned＝collected为300/305，不把资源退休当空口确认。
Host四端峰3208/8192B、overflow0；比4794的3192多16B，是本轮样本，不是完整峰值。

所有正式回调内容检查／重复／乱序／公开溢出均0，各端四个正式回调CRC见证独立
匹配。全量PCM未逐帧捕获，不能把四个CRC当成每帧独立外部校验。两个G侧旧layered
“无取消／无过期”严格谓词仍FAIL：G305 periodic接受301、有效交付300、STOP取消1；
G301接受297、有效交付293、过期4并以LOST投递，公开侧reject_invalid4。它们没有
作为内容正确的正式PCM计数；相应公开停止状态拒绝各1、已交付后STOP取消各6，
T侧各3。原始字段及未通过谓词保存在summary，不修改旧谓词掩盖失败。

新直接预算没有消除所有RX失败。特别是G301的源job均低于3ms，但仍4次r1迟到，
说明只约束源due→return不足以证明完整Host执行／接收期限。当前first4 r1与first16
wake是前缀，不能自动解释运行后半段的所有迟到；后续需要有界失败现场，分开timer、
bridge、其他Host工作／厂商分发及RX处理，保留原2ms门槛，不扩大缓存或晚移r1。
新增每post两次clock读会扰动时序；两种物理映射各一轮，RF条件也可能变化，不能
把新增4次迟到全部归因于观测、也不能宣称源相位已解决全部调度根因。

原control总FAIL、TX UNCONFIRMED、physical_bound_verified=false及未校准消费保持；
未达到99.9%、30ms、长测或完整AUTO。下一执行预算仍按任务与RF分账，补RX失败
现场、跨组资源／多SDU安全持有、生产业务快照／初选、正常更新／回退；3ms有限观测
不是给PROOF_ALL的授权。旧基线、安全恢复、普通SLE和M0～M5全部未通过项继续。

原始目录前缀 `artifacts/ws63-audio/`：

- `control-source-jobs-g305-20261105-r1/`、`control-source-jobs-g301-20261105-r1/`：UART、复位、campaign和原control结果。
- 各自`.phy.json`；首轮`.runtime-budget.json`原失败与`.runtime-budget-r2.json`修正报告均保留，交换轮`.runtime-budget.json`完整。
- `flash-source-jobs-g305/t301/g301/t305-20261105-r1/`：每次独立烧录日志及metadata。
- `source-jobs-hardware-evidence-20261105-r1/summary.json`、`index.json`、提交收据：精确版本／哈希／复现命令／计数／未通过谓词。

复现：同一两份build，`serial_flash.py SERIAL BUILD NEW --entry ws63-audio`按角色
写入；必须等待flash_exit/reset_exit0及进程结束。运行
`control_campaign.py NEW --node1-build NODE1 --node2-build NODE2 --client-serial SERIAL --seconds 45 --full-window`，
再执行上文phy／wake工具。烧录和campaign会修改／复位设备，离线工具只读。
当前G301/T305完成正常释放，无正在运行的本轮采集。

## 2026-11-21 普通 Host 发布也绑定不可复用身份

接4faa9835，最新两角色数据预算仍FAIL。原有relay-service-budget.md已经证明普通
external入口是共享408B/20记录页、满页才扩展，不是每PCM必定堆分配；Host先处理
内部链表再处理external FIFO。此次重核同一libbg_common.a/fsm.c.obj及最新ELF，
不新增第二套排队或擅自把Controller操作迁到relay，也不宣称已定位1002次过期根因。

在现有native_work发现独立所有权缺口：只有HOST_CONTINUATION候选用单调posted
参数，普通/当前relay构建仍反复传&work。旧execute/cancel若迟到，新pending或新
configure复用同一地址，旧取消可清掉新pending；旧执行在错误任务还可能关闭新owner。
这是实际C注入复现的可达缺陷，不是宣称已在实板见到重复native回调或已解释旧LATE。

修复统一在现有native_work单槽：新增boot-lifetime32bit publication nonce，非0且不
重置/不回绕；在借给producer之前就消费身份。producer中STOP/parent变化导致本次
未发出native消息时，nonce也不复用；posted仍只计原native enqueue尝试，二者不能
混作同一计数。enqueue使用锁内冻结的token，native仅原样转交它；execute/cancel先
检查token，再做原任务/实例/启用/lease守卫。所有原通知、coalescing、队列优先级、
Host/relay任务和STOP/BUSY语义保留，continuation仍默认OFF，旧回调不能修改新槽。
在UINT32_MAX耗尽时、未持有pending则RESOURCE，禁止先运行producer或发布；已经
持有pending时仍BUSY，不取消最后一个合法token。configure/STOP不能重置耗尽计数。

未改变PCM/BODY/align4/EM保护、MIC、r1/cache/2ms/credit、source phase或无线参数。
不返回虚假发送成功，不增加媒体队列、全局监督、时钟读取、逐帧打印或ISR应用调用。
32位nonce是私有内存所有权，不是线上SDU编号，也不是新会话/父连接身份的替代。

本机ABI证据：src/protocol/bt/host/bg_common/ws63-liteos-app/libbg_common.a SHA256
c81835b9afd169ce619e09626478714a627ee82efa609035345829adf1a835e5；已存fsm.c.obj SHA256
bc45db16868a6efd2f35ce7148c6627619704c0f7e57c9f9d234edcb9c67507c。
abi-crypto-future-producers-20261104-r1中external+0x34调用qwrite；qwrite+0x60
保存arg至记录+4（页起点+12），schedule_loop+0x6c从记录+4加载到a2后调用原callback。
external未初始化分支+0x74将arg原样交cancel。没有解引用token、头部变化或私有协议。
原始库/对象哈希与manifest重新核对相同，不能套用其他芯片偏移。

软件：work-token-software-20261121-r1下red-run.log实际旧代码断言失败保留；修复后
普通/relay两专项Clang ASan/UBSan过，相关原有实际C调度/源/工作/continuation40项全过，
1618工具过。新测试直接包含实际C，kernel/event/native FIFO是夹具；覆盖旧运行/取消、
错误任务/IRQ、跨STOP/configure同父地址、production borrow、立即取消、生产取消
不发消息、最后nonce、耗尽及configure不得复活身份。边界值注入仅在测试翻译单元，
无固件test setter。初始fixture命名shadow编译失败与sandbox LeakSanitizer/ptrace冲突
日志均保留；使用真实Host运行完整sanitizer，未关闭检测。两份旧完整控制JSON当前
工具重放相同，原FAIL保留。源码提交后两SDK实际ABI/栈/链接和两角色安全回归另记，
软件通过不作硬件、时延、空口、长测或M0～M5通过。下一仍回源/Host调度预算闭环。

e9d66b19两SDK各78链接审计完成，静态音频输入156140B（+4B boot nonce，非全RAM）。
OPEN2912/RX608/576/submit192/224及execute48/cancel16/kick48/configure32/main report528
所选帧不增，非完整IRQ/ROM/WCET界。实际sized FUNC已核对锁内nonce load/比较及普通
队列接入，指令/ELF/sign/map/hash见work-token-sdk-20261121-r1/freeze-summary.json。
下一立即两角色0重试安全回归，复用当前诊断配方/源slack2，旧空尾与质量FAIL保留；
先按event-anomaly round02实际装机ELF/receipt静止核查，不追加不必要软件矩阵。

### e9d66b19 / a8902177 首轮实板触发原生 LATE，停止第二轮

计划固定T301/G305再T305/G301，0重试；实际仅第1轮，第二映射未执行。两次应用分区
烧录/复位成功，正式PCM、两段源、STOP/通道保留/再次START/最终RELEASE运行完成，
原short restart-lifecycle与MEDIA readback观察true。G305 fence为next=settled642、
normal641+LATE1；T301 normal642，二者pending/active/completed/fault0。原严格
all-normal门禁仍FAIL，round01留在retirement-review/safe=false，terminal aborted。
最终引用结清/资源0/credit2/CPU恢复不等于全正常，不能写成两角色硬件验收完成。
当前安装nonce候选node1 T23121301/node2 G23121305。下一必须按
readiness-work-token-20261121-r1/round-01.json中实际flash receipt及
build-work-token-node1/2-20261121-r1 ELF做静止检查，不使用旧装机偏移。

本轮公开1208=454本地过期+9其它发送失败+745安全退休UNCONFIRMED；正式718=
数字消费710+本地STOP取消8，另460补零。745到正式718的差额分账为7 UNKNOWN、
5 native RX blocked、3进入BODY前的prestart/other、3 RX clock拒绝、7 Host准入晚、
2 Host派发晚；队列满/副本取消/周期槽STOP取消前于正式回调均0。14原生错误描述符
不是与UNKNOWN或每次补零的一一对应证明。两端内容/重复/ISR回调报错0，独立验证
8个bounded正式回调CRC，非全量外部抓包。源首末实际跨度2.988704..3.060028s，
40s仍只是观察窗。Host有限peak4180/8192，不当完整WCET/IRQ/ROM栈界。

这不是nonce修复失败或迟到性能改善的因果对照：没有在设备故意注入旧回调，不能
从一轮把LATE归因于nonce或反向声称已证明所有迟到事件隔离。软件红/绿验证仍保留，
实板至少验证新scalar参数经真实Host队列可正常执行与释放；完整第二角色回归未完成。
首次非正常记录有效触发，详native-event-anomaly.md。下步可依据精确event身份继续
核查原生上游LATE触发边界，同时接回源/Host/原生发布及协议工作；不盲重试/扫phase，
不把未知根因做成其他主线的无限前置。保持高格式低时延/AUTO和M0～M5 ACTIVE。

同一UART沿既有primitive精确关联8个前缀=4接受+4拒绝，0未匹配。T301两个收据在
cutoff后、两个在后续clock区间跨cutoff；例如ticket299的Host→flush735us、receipt后
clock墙钟988us，ticket301生成阶段774us与Host→flush1070us。含抢占/IRQ/观察成本，
不是纯CPU、所有454过期的逐帧归因或未来上界；无需重做已有相位/clock候选实验。

证据根artifacts/ws63-audio/work-token-hardware-20261121-r1保存summary、原结果完整
重放、selected UART、phase-update、source-prefix与review/reproduce脚本。SDK冻结
sign SHA256 node1=59351ef85adcc68a8c5a6419931d9af5c45b92f3b46d08075cd53aad39a102d3，
node2=ded1b36303c7bbbcb1a8dc58d8b08dd6a90e8c6b32358e4f0e968659325a83ae。
软件源码e9d66b19，SDK/硬件冻结a8902177；原始FAIL和第2轮未执行信息不覆盖。
只清理已完成自有SDK cache207649300B与/tmp独立CMake cache1794779929B，总计
2002429229逻辑字节，实时进程/cwd/FD无引用，原始证据及固件保留。根分区约230GiB可用。
清理后6份JSON/UART输出逐字节一致；新2406输入索引SHA256：
d8c0ef0331f46f7c5fff9d5e8cbbfa8e25eb4f27f4dd3c59086fd20d221f68e5，
此前2541输入全部重核；另pin原common库与fsm对象/反汇编，详input-sha256/seal。
复现（仓库根/Python3，完全离线，不烧录/复位）：
  python3 artifacts/ws63-audio/work-token-hardware-20261121-r1/reproduce.py
初始红测、pinned Git红测及编译头文件缺失的fixture失败均保留，软件通过不算硬件
全通过；没有RF/唯一封装/第三方、校准E2E、安全恢复、SLE或长测新完成声明。

## 2026-11-21 候选：仅跳过具有有效未来媒体租约的空超时

接0df27cb6；未回避首轮G305 LATE门禁，不重试旧nonce矩阵。现有源/Host/native前缀
表明多个阶段等待仍存在，不能把它们全算Host FIFO、clock或纯CPU。继续核查发现：
当前audio_task无submission-drain，EventRead每次超时后仍kick完整Host；即使没有新
通知且已有未来source/RX/sink定时器也是如此。旧TX_WAKE 518次超时是boot累计，
未按活动流分账，不能据此声称518次均冗余或已证明全部迟到原因。

默认OFF --pcm-idle-timeout只对“真正EventRead TIMEOUT”的下一次kick选择增加私有
保护，bootstrap和通知路径仍是原kick。Host在既有post-flush绝对selector之后，且
endpoint STREAM/无pending/fault/STOP/起点等待、实际service/native owner就绪、
无父更新/AS请求/运行更新/诊断参数等待时，才提供该次真实timer generation/token/due。
提示属于当前Host post，新的execute、kick、configure/stop会撤销；不是发送/接收授权。

原relay在IRQ元数据锁内再次检查enabled/task/instance/post、pending/dirty，取一次
TCXO，验证真实timer owner/generation/token/due/active/armed/无sticky fault，且
0<due-now<=10000us；再原子检查公开core的代次、STREAMING、无pending/completed/
backend fault/sync notice/正在poll、无queued TX/待完成TX/待正式RX。仅全部通过才
省掉这次空fallback。任何未知、到期、换代、取消、重新arm、通知、时钟0/倒退、
公开STOP尚无通知或队列有工作，均回原kick。到期而IRQ未到也回原kick；不证明真实
硬件IRQ永不丢失或恢复时延上界。决定后新通知保留event/dirty，未被skip清掉。

本基线未启用submission-drain；候选不隐式启用它。read-only平台/租约getter不转移
Host/Controller/timer所有权，原native/data-plane各项活性、安全、容量、时间检查
完全保留。无新媒体池/credit/任务/相对sleep循环或ISR应用调用；额外TCXO及常量元数据
成本需实测，不是免费或WCET已证。周期和本地2ms仍不同语义：10000us仅限制提示
有效范围，不是修改r1、交付容差或播放期限。没有改PCM/BODY/F=B+4/align4/EM保护/
MIC、A3125/R6500、60ms、2ms、source-slack2相位、setup1000或无线槽。

HOST_IDLE_TIMEOUT v1是task退休后boot累计常量账：checks=skipped+state+dirty+lease+
clock，timeouts同一锁内采样；saturation/invalid/未撤销hint明确失败。重复使用同一
未来租约可多次skip，不能把skip数等同帧数、发送成功、Host延迟改善或应用交付。
skipped0必须报未触发，无收益证明。新manifest/capture pcm_idle_timeout_version
成对typed0/1；旧0日志和完整结果不增新字段，非法声明/缺行/重复/坏账/错误代次拒绝。
链接工具复用relay_source_evidence，检查audio_task→timeout guard→真实lease/public
复核→原kick回退、post-flush quiet/offer、原selector及冷报告；sized FUNC见证不证明
完整CFG、timer/IRQ时间界或PCM质量。所有普通源生成/原生提交/应用回调仍在原任务。

实际C work+deadline、endpoint+public core+work、实际platform+coordinator三个组合
覆盖未来/恰好到期/已过期、没有IRQ、五类通知、决定后IRQ、取消/重新arm/新代次、
sticky stop失败、没有新offer、错误任务/ISR、时钟0/倒退、queued TX/completion/RX、
无通知STOP。kernel/FSM/原生timer及部分service谓词为夹具，不当硬件或端到端证明。
139相关Clang ASan/UBSan、1625工具通过；组合入口命名/返回、枚举、profile及STOP首次
派发的夹具错误均保留。原有判据未放宽。证据idle-timeout-software-20261121-r1。

下一按configs/pcm-idle-timeout.json固定BAAB，同源码A/B、两角色、每端两段名义3s、
40s观察、0重试。A保持当前nonce/source-slack2；B仅增加此guard。四SDK冻结后立即
两板执行；先按readiness-work-token-20261121-r1/round-01真实ELF/flash receipt静止
核查。任一原生非normal/core/channel/map/资源门禁失败停止后续，保留原FAIL；不将
caller未提供hint解释为效果差的失败，也不把未触发写成成功。仍分别报告本地过期、
正式交付、消费/STOP/补零、UNKNOWN、原生异常和退休/credit账，不作平均值掩盖故障。
主机、SDK、实板结果分开；候选不推广，高格式/低时延/AUTO及M0～M5 ACTIVE。

## 2026-11-21 idle-timeout SDK 冻结（源码9ecfbd1b）

四个SDK完成：A各78、B各79链接审计；B实际sized FUNC确认TIMEOUT→guard、timer/public新鲜复核、原kick回退、post-flush原selector/offer和冷报告。A两个sign均与上一轮work-token对应镜像逐字节相同；B仅增加默认OFF guard，不启用submit-drain。音频SRAM输入A156140B/B156212B（+72B），非完整RAM/峰值。OPEN2912、RX608/576、submit192/224保持；audio_task144，B guard32、lease48、public getter16、eligible32、offer/read32、冷报告96。仅选定入口/路径，非ROM/IRQ/WCET完整界。

- A node1 sign SHA-256 `59351ef85adcc68a8c5a6419931d9af5c45b92f3b46d08075cd53aad39a102d3`。
- A node2 sign SHA-256 `ded1b36303c7bbbcb1a8dc58d8b08dd6a90e8c6b32358e4f0e968659325a83ae`。
- B node1 sign SHA-256 `a96f6b7e42916289ba8c7868b39b3133c2157871936b8c43e4d917428e511eb8`。
- B node2 sign SHA-256 `317cc439ab840c5d7746a3cbde3599ad00eebeef30140943520281b8b9e4d61e`。

证据：artifacts/ws63-audio/idle-timeout-sdk-20261121-r1/freeze-summary.json、driver.py、freeze-driver.py及stack-idle-timeout-{a,b}-node{1,2}-20261121-r1/audit.json。复现构建命令存builds.json；软件139 C/1625工具/三份旧完整JSON相同，主机/SDK不算硬件通过。下一立即按已提交pcm-idle-timeout.json固定BAAB，先对work-token round01真实装机ELF/receipt核查静止，原LATE及质量FAIL不变。

## 2026-11-21 idle-timeout 固定 BAAB：PCM 前失败，未触发候选

源码9ecfbd1b、SDK冻结9daf54f5。首轮B T23121301/G23121305已实际烧录并执行；预注册
4轮中仅尝试1轮，0轮正常完成，后续2/3/4未执行，0重试。A sign两个均与原work-token
对应镜像逐字节相同，但本矩阵A未上板，不能作A/B收益比较。每端2×3s只是计划；
本轮实际PCM源0s、正式PCM/数字消费0，40s是观察窗口，不是持续PCM时长。

原始selected UART：T301 FAIL prehost_parent_down stage4/code0xfffffffd，CONNECTION
id65535/state2/reason0；G305先id0/state1，再id0/state2/reason28、INFO status2，随后
相同FAIL stage5。原始数值保留，不把28或status2命名为未经ABI确认的原因。未进入
子链READY/OPEN、PCM或候选cold账；live map证据不完整，原control-result FAIL不改。
既有f9b28de1末A305也有PCM前prehost失败记录，但这不证明本次相同根因或排除候选开销。

收尾driver先处理T端scope，缺SERVICE_TIMING_SCOPE触发NoneType，尚未采G资源；该
实际脚本、campaign.log、原terminal resources_quiet=false/CPU_resumed=false保留。
false在这里表示双端证据未齐，不能改成资源已坏，也不能当静止通过。没有重启试验：
单独supplement.py在同一启动使用原snapshot的DWARF、SRAM白名单、短halt/resume及
原flash receipt补齐两端13资源/worker和23项固定idle/work元数据，不写内存/复位/释放/
调用固件。retirement-completion.json明确独立补证，不改原terminal/round safe=false。

两端13资源0、worker创建/删除/释放均0（从未进入媒体，不冒充创建后回收通过），
CPU恢复。T/G idle checks=state=timeouts分别21161/21532，offers=skipped=invalid=
saturated=hint0，posted=executed分别21166/21536；只说明该boot至快照均回原fallback，
无未来提示/省唤醒。不是完整原生/公共pool生命周期或credit2验证；公共池未初始化。
候选未触发、没有收益证据，额外元数据/IRQ开销仍存在，不能据skipped0排除因果。
Host所观察峰1916/8192，非活动PCM或IRQ/ROM/WCET上界。本次未测STOP/reSTART/
RELEASE、native LATE、旧298/300缺口、安全/SLE/长测或时延，不把不存在的数据算通过。

证据：
- readiness-idle-timeout-20261121-r1：matrix-plan/driver/原round01与terminal、独立
  retirement-completion及supplement.py/两端snapshot；当前实际装机B node1=T301、
  node2=G305，下一preflight必须用build-idle-timeout-b-node{1,2}及flash-idle-timeout-01
  对应metadata，不再用旧work-token ELF。
- idle-timeout-hardware-20261121-r1/summary.json/review.py/01-original-replay.json：
  冻结observer重放完整旧结果相同。复用prehost_failure_evidence.observe仅T端
  never-CONNECTED分支为true；G已有CONNECTED，不把它套入该分支或改验收器。
- idle-timeout-cleanup-20261121-r1：无活动进程/cwd/FD引用，精确删除本轮SDK缓存和
  /tmp/ws63-idle-timeout-20261121-r1/build，共438016183B；全部原始固件/日志/失败保留。
- python3 artifacts/ws63-audio/idle-timeout-hardware-20261121-r1/reproduce.py：
  清理后summary/原完整result/两端selected UART共4输出逐字节相同；seal.py重核旧2406
  输入及新4500输入，新index SHA256
  5e70caaec9696c21bb62640089c30ed9a8522e66755c0f36b4636993ed23bf26。

下一安全边界先将矩阵收尾改为“所有已操作端资源快照→分别解析owner→分类退出”，
缺scope保留UNKNOWN/FAIL且不再阻止另一端取证；不要重跑已中止BAAB或盲扫缓存/phase。
再针对父连接建立不对称及真实连接回调/原生状态取最小证据后冻结新的有区分度实验，
不以本轮prehost失败解释历史LATE/Host迟到，也不把更多软件测试替代两板验证。
保持默认OFF、F=B+4/D=F+3/BODY3、320PCM/MIC、align4/EM/原地址/安全退休、缓存/
r1/2ms/credit/无线不变。唯一空口owner/RF309/第三方、校准E2E、原高格式低时延/AUTO/
安全恢复/SLE/长测及M0～M5仍未完成，goal ACTIVE。

## 2026-11-21 双端收尾顺序修复（不改固件）

接24ab56c7。把缺scope导致第二端未取证的修复落入现有periodic_native_snapshot工具：
capture_pair_resources严格绑定301/305与各自build/receipt，只做两次既有阻塞快照。
先完成两端资源观测，再由调用者做owner/READY/时序解释。首端终态错误/不静止仍
保存并取另一端；中断/退出不吞掉，没有自动重试/复位/资源清零/活进程超时终止。
逐端记录capturing/observed/observation_error；缺证据仍false，不补造scope或成功。
这是现有工具的小收尾API，不是新增协议队列/媒体任务/监督框架。24项工具单测及
全1630工具通过，证据pair-retirement-software-20261121-r1；未改C/SDK/线上参数，
无需重建四固件。原4500封存输入不改；此新工具还没有新双端硬件结果，后续安全
preflight直接复用，不以模型覆盖实际readback。已中止BAAB不续跑，goal ACTIVE。

## 2026-11-21 父连接入口前缀（软件小里程碑，未上板）

接5887c1fa，定位24ab56c7的prehost不对称。实际audio_control中记录首8条：连接API
请求/返回、匹配对端的真实连接回调、当前连接INFO回调及prehost失败决定。保存本机
TCXO、generation、task、stage、handle、旧mailbox.connected和原始state/reason/status；
未改这些值、正常调用顺序、失败决定或配对/协议。时钟在任务上下文、IRQ排除之前
读取；ordinal只串行复制，不能当精确事件/空口顺序或跨端时钟校准。0时钟/ISR/容量
不足分别计数，固定前缀不覆盖；不保存Controller指针、申请内存或捕获时打印。

仅在已有控制退休出口/正常media_quiescent后的cold控制报告冻结输出，后续记录不
覆盖；不是每会话全量追踪/新连接管理器。PARENT_ENTRY_SCOPE/ENTRY v1，未来PCM
manifest声明pcm_parent_entry_timing_version=1并检查实际镜像marker，旧构建0不补造。
所有媒体BODY/P0/F/D、MIC/align4/EM/退休、缓存/r1/2ms/credit/无线保持。

实际C include真实control/callback的6相关Clang ASan/UBSan测试及1630工具通过。
测试覆盖raw连接/INFO状态、prehost失败、8条边界、溢出/0时钟/ISR/冻结；内核/SDK/
TCXO/退休仍夹具，SDK构建和实板尚未执行。最初重复旧stub的编译失败保留，修正
仅用TEST_PARENT_ENTRY替换该fixture。证据parent-entry-software-20261121-r1。

用户随后给出DBDC3000500600C耦合器，RF309可正常空口通信且Cu接E310 RX2。当前
软件小里程碑提交后优先RF就绪核查，不先追加纯软件矩阵或重跑已中止BAAB。新hook
未进入既有冻结A镜像；RF若复用该原版，须继续以其真实源码/固件身份记录，不能称
带新hook的硬件验证。全goal ACTIVE。

### 后续实际HIL前的烧录进程约束

2026-11-21接续：RF309授权仍待答，301/305父连接入口hook的两份SDK已经构建，尚待
身份/栈冻结。复查共用serial_flash.py发现其300s超时会terminate仍运行的flasher；
已去掉该终止路径及观察期推断，始终等真实reset/flash终态，并在等候中保存PID/
phase/terminal=false。未改设备名单、应用范围、脉冲/烧录顺序或协议参数，活进程
不能仅因观察到期就另起复位/烧录。三个离线生命周期夹具通过，证据flash-terminal-
software-20261121-r1；不是板端烧录或资源回收通过。历史300s行为和失败记录未改。
原3项preflight夹具起初因假Process缺pid失败，保留原日志；仅为夹具补真实Popen
字段和终态断言后，3 preflight及全1643音频工具通过。生产代码没有为假进程补默认PID。

## 2026-11-21 父连接入口SDK冻结，接续已授权两板

源码accf5b77（固件C入口hook来自329d29e7），复用原A/source-slack2配方构建node1/2，
不启用idle-timeout。两份各78链接审计通过，C/H/CMake源快照与当前工作树逐字节
一致；与原A全部pcm_/native_配置字段对照，仅新增pcm_parent_entry_timing_version=1。
未变BODY3/320PCM/MIC4、align4/EM/原地址、cache60/r1/2ms/credit2/PSK4M和STOP_CANCEL。
这个隔离STOP策略和source-slack2仍未提升为正式能力，不替代正常DRAIN/安全/恢复验收。

- node1 sign SHA7b89fd892299f6bf460b7f9c068d69e75d6b841277c3e2f28ded8133428efe0b。
- node2 sign SHAf401c3c21784ad9be0f3f415765e72b8ad9319d094831ee4afcd602400fff020。
- 音频SRAM输入156420B，较原A+280B（有界parent_entry对象0x118），非完整RAM总账。
- mark/report入口各48B；control_poll352、connection48、info32与原A不增；OPEN选定
  路径仍2912。静态选定函数/路径不是完整任务、IRQ/ROM或WCET上界。

Functions按实际sized FUNC确认connection/info/control_poll调用mark，control_poll内
两处调用report。poll内连接请求/返回/失败共享局部尾跳，控制退休辅助函数被内联。
初始脚本假定4个独立mark caller/2个独立report caller因而拒绝；该失败脚本/解释保留，
改按真实三caller/两report PC核对，没有修改固件或放宽任何协议验收。证据
parent-entry-sdk-20261121-r1/builds.json、freeze-summary.json、两freeze脚本及
freeze-callsite-assumption-rejection.json，stack-parent-entry-node{1,2}-20261121-r1。

下一只复用pcm-native-event-diag.json既有两角色各一轮、40s观察、每端两段名义3s、
0重试。它是有新父连接证据的有限诊断，不恢复已中止BAAB，不修改任何媒体/无线门槛。
先用当前B idle-timeout node1/2实际flash receipt取双端资源，静止后才烧录；收尾使用
capture_pair_resources先双端资源后owner解释，缺scope不得再次中断第二端取证。
原FAIL/质量/LATE/资源/map门禁保留，出现非正常事件则停止后续轮次。新SDK尚未上板；
309无授权不写/复位，E310/参考树不动。全goal ACTIVE。

## 2026-11-21 父连接入口两板实测：旧失败未复现，质量仍FAIL

源码accf5b77/固件hook329d29e7，SDK冻结4c2f52bf；烧录工具fc57637b。严格执行既有
native-event-diag两角色各一轮：T301/G305→T305/G301，2/2轮、0重试，未续已中止的
idle-timeout BAAB。未操作309/E310或参考工作树；RF IQ/合格包/同包RF关联仍0。
原两份完整control-result均FAIL，用各轮已冻结observer离线重放后JSON完整相同；
没有放宽检查。首轮T301的空尾帧场景未充分覆盖，原restart综合观察false仍保留。

|轮/板角色|本端源产生|正式RX|数字消费|补零|STOP取消已交付尾帧|两段实际源span/s|
|---|---:|---:|---:|---:|---:|---|
|1 T301|600|146|144|444|2|2.987421 / 2.989960|
|1 G305|605|537|537|60|0|3.030705 / 3.009897|
|2 T305|599|291|283|301|8|2.990055 / 2.990118|
|2 G301|605|365|365|168|0|3.049944 / 3.009659|

源span按每端每代实际first/last生成完成计，不能把每轮40s观察称持续PCM40s，也不把
多端并行span相加当运行时长。八段仅约3s的有限源，不是持续/长期验收。端点bad/
duplicate计数均0，有界首包BODY TX/RX内容witness两方向都匹配，但完整周期交付/
元数据/时限质量判据仍FAIL，不把内容正确改称标准封装或全部链路通过。

本轮计数分账（不是逐帧归因，也不是补零逐次闭合）：
- 2409公开接受/源帧 = 1023原生下交拒绝 + 1386原生接受。
- 1023对应公开最终1016 expired + 7 failed；不能把源头未下交帧当无线丢失。
- 1386原生接受与对端CYCLE_TRANSPORT周期映射1369之间有17计数差，保持UNKNOWN。
  这是明确的计数边界，不是逐帧FIFO关联，也不命名为空口丢包。
- 1369映射 = 1339正式交付 + 25 Host准入迟拒 + 5派发迟到。
- 1339正式交付 = 1329数字消费 + 10本地STOP_CANCEL尾帧取消；973补零另列，尚未
  与全部发送拒绝/UNKNOWN/Host迟到逐次关联。没有用计数闭合宣称补零逐帧结案。
- TX_OUTCOME为1386 UNCONFIRMED、1016 expired、7 failed、0 completed/0 cancelled。
  旧END中的tx_error并非全是发送失败；安全退休/归还credit不等于空口成功。

父连接前缀实板四端无overflow/invalid/zero_clock，完整保留真实任务记录。T301
request→return60us、request→CONNECTED211488us、CONNECTED→INFO69084us；T305对应
56/101002/71880us。G305/G301无主动请求，CONNECTED→INFO分别66886/69625us。均为
同板任务采样、包含抢占/IRQ/探针，不是纯CPU/空口时延，不跨端相减。INFO采样位于
当前连接匹配及mailbox更新之后；CONNECTION采样位于peer筛选后、投递/mailbox更新前。
复制index不是物理事件序，也不要求异步回调一定晚于API返回。原raw断链reason16/17
不套用BLE或其它芯片命名。此两轮未复现旧prehost失败，但观测会改变时序，不能称
已修复或排除旧原因；旧T never-CONNECTED/G CONNECTED后断开的失败原证据保持。

两轮first8 live map身份/安装检查通过；原生回调分别每端633/644，合计2554 normal，
LATE/fault等0，仅本轮有限观察。实际STOP_CANCEL/再START/最终RELEASE已记录，四端
各两次paused ledger free2/queued0/inflight0/done0，最终13项资源0；worker各创建/删除/
释放1、pending/fault0，CPU均恢复。先双端capture_pair_resources后owner解释，本次
确实执行了5887c1fa的收尾顺序。fault-only frozen_public槽均未使用，其0不是正常
pool credit0；credit2来自正常CYCLE_NATIVE/公开STATS。非全Controller/1000次无泄漏
证明。Host有限观察峰3636/3912/3908/3912B（8KiB，无overflow），不是IRQ/ROM完整界。
STATS.local_max_us最大63954us来自audio_core接收槽复制接受时arrival_us到sink选择时now
的同板驻留，不含更早原生接收/周期交付等待，更不是源生成→消费；所有消费仍
latency_unverified，RF/物理时钟校准/安全恢复/高目标未过。

正式解析复用prehost_failure_evidence.parent_entry_prefix；可对选定UART运行：
  python3 tools/ws63_audio/prehost_failure_evidence.py <selected.uart.bin> --parent-prefix
它独立报告prefix完整性及本机间隔，incoming端不伪造API请求；歧义/逆向间隔为null。
原never-CONNECTED物理故障判据/PCM判据不改。15项相关夹具（新增6项）及全1649工具
通过，4份实际UART CLI解析通过；模型、SDK和上面实板结果分别记录。

证据readiness-parent-entry-20261121-r1：matrix-plan、两轮driver/review、原flash
receipts、双端pre/postflight、selected UART及terminal-state；独立汇总/两完整原结果
重放在parent-entry-hardware-20261121-r1/summary.json、review.py及*-original-replay.json。
当前装机是node1 T305/node2 G301，下一preflight使用build-parent-entry-node{1,2}和
flash-parent-entry-02-{serial}真实receipt，不能再用旧B ELF。下一优先用现有拒绝
记录核查本地-8的具体返回点/加载期限及时间投影，再冻结有依据修复；不调缓存/r1/
2ms/credit/无线参数，不继续盲跑本矩阵。RF309授权仍待答，全M0～M5 ACTIVE。

## 2026-11-21 原生下交截止边界与诊断移位候选

从69edc1f94及上面两角色原始FAIL续接；未修改309/E310/参考树。当前301/305使用
parent-entry round02实际receipt/ELF，两板资源静止后只读固定SRAM，CPU均恢复。
证据tx-expiry-boundary-20261121-r1：原始4B GLE slot与100B ISR表、命令和日志，
以及resource-preflight/live-dispatch.json。实际isr_reg_list+4指向各自ELF的gle_isr，
两端g_gle_isr_process_tbl均25个32位槽/12个非零项，不按状态六位索引猜成64槽。
ROM绝对符号(A)只有地址标签，不能伪造sized FUNC边界；RAM finish入口有实际FUNC。
这补齐IRQ47真实分发入口身份，不证明哪一个子回调用了约600us或其纯CPU耗时。

原有限16个拒绝样本中12个处于publish阶段，native flags1：取得eligible时已经超过
固定收集cutoff，未进入复制/发布，SDU业务deadline仍在未来。另4个选择阶段TIMEOUT
没有native attempt。其旧SERVICE_REJECT窗口显示受flags4限制而为0，需和同代次/ticket
的assigned SDU_RECEIPT关联，不能把0相减后解释为实际截止时刻。上述有限样本不能
外推解释全部1023拒绝，更不命名为空口丢包；现有frontier独立解析器继续使用。

当前source_clock_observe在observe→selected之间做纯诊断compare和三个快照复制，
位于正常原生提交之前，不决定目标/准入/返回。候选仅把它移到原生接受或拒绝及其
timestamp/IRQ metadata保存之后，仍一次/assigned SDU。借用BODY publisher是同一任务
栈上的ws63_service_tx_submit_periodic，不执行应用回调或改timing workspace；busy在
诊断后才释放，原timing/clock/choice/receipt仍由同一所有者持有。不增static workspace、
任务/PCM池/credit/时钟读取，不改变r1/cache60/2ms/PHY/分段/align4/EM/安全退休。
禁止与idle-timeout等其它候选混用，默认OFF，不宣称是全部迟到根因或已测收益。

软件证据source-trace-defer-software-20261121-r1：3个实际C Clang ASan/UBSan组合通过；
原native发布夹具在接受/NO_CREDIT之前检查诊断调用顺序，返回后检查同一receipt/clock/
choice、一次计数和失败不改协议结果。clock/group/native仍是夹具，不是ROM/硬件执行。
原沙箱LSan因ptrace初始化失败保留，实际主机运行同一二进制3/3通过；初始Python对端
fixture节点错误及CLI允许列表漏项的FAIL也保留，分别修复fixture和正式构建选择器。
新typed paired manifest、独立SOURCE_CLOCK_PLACEMENT记录不授予性能/媒体成功；旧
continuity输出/判据保持。公开完整job计时包含移位诊断，不能以较短selected/finished
区间独自宣布优化。SDK/两板收益尚待验证。

预先固定configs/pcm-source-trace-defer.json：A T301/G305、B T301/G305、B T305/G301、
A T305/G301；每端两段名义3s，观察40s，0重试，原native/core/map/resource门禁。
先冻结两SDK/臂及栈账，安全边界立即实测，不继续追加软件矩阵；出现原生非正常或
资源/核心/map故障停止后续轮次，安全取证不算通过。实际源span与正式交付/消费/
补零/STOP/UNKNOWN/UNCONFIRMED独立报告，不改变原quality FAIL及全goal ACTIVE。

2443输入索引parent-entry-hardware-20261121-r1/input-sha256.json，SHA
05d03af44a55e4e974e2815bcebabfeb910f04acfade8c55e0e5d757c13f69ae；四份真实烧录
receipt均记录实际终态0，仍非独立整片image读回证明。复现只读汇总命令：
  python3 artifacts/ws63-audio/parent-entry-hardware-20261121-r1/review.py <全新artifacts目录>
已在reproduced目录执行，summary及两份完整原判据JSON共3输出逐字节相同；重放不
重写原硬件terminal/UART/结果。不因此改变原quality FAIL或标准RF/校准时延未证明状态。

## 2026-11-21 诊断移位四SDK冻结

771ab1fe源四SDK各78链接审计通过。A node1/2 sign与parent-entry旧镜像逐字节相同；
B node1 sign d0400167e119841af269160063f895e281727d12a33b7cb48aefac4067e17d23，
B node2 sign 377d8e083732ae91ce089dbe86a1579e9f02f4133a6e3fdad30f3790716a693a。
每份音频SRAM输入156420B，OPEN所选2912B，timing_submit224/source_clock80/
periodic_bridge144/publish64/native_window32与A不增；不是完整RAM、IRQ/ROM或WCET界。
B与A所有pcm_/native_配置字段仅pcm_source_trace_defer_version0→1；四份源码快照匹配。
实际sized ELF FUNC与唯一原诊断/两发布调用点已保存，编译器局部尾跳冷块会改变文本
顺序，不把PC大小当执行先后或完整CFG证明。C原逻辑顺序由上面的实际C夹具另验。

证据source-trace-defer-sdk-20261121-r1/builds.json、freeze.py、freeze-summary.json、
四selected-FUNC.json；原生调用/原帧栈及未知间接边界保存在stack-source-trace-defer-*。
复现四SDK命令来自builds.json；冻结脚本只读镜像并写新审计目录，不操作硬件。
下一立即按已提交ABBA四轮配方，当前装机parent-entry T305/node1、G301/node2真实
receipt/ELF双端preflight后才烧录。每端两代名义3s，40s只观察，0重试；原quality、
核心/首map/native异常和资源门禁保留。尚无B硬件收益或RF结果，goal ACTIVE。

## 2026-11-21 诊断移位实板：固定ABBA在原CANCEL门禁停止2/4

源771ab1fe/SDK冻结2a19cd5c；复用已授权301/305，未操作309/E310/参考树。按预注册
先A T301/G305、再B同映射，2/4轮、0重试；B G305原all_native_events_normal=false，
因而B反向和A反向两轮未执行，不能写成角色交换完成。每端两段实际源span见下表，
40s只观察。全原始UART、四次真实flasher终态receipt和两个原完整control-result FAIL
保留；冻存observer重放两份完整JSON均同值，独立再复现summary及两JSON三输出字节相同。

|轮/板|两段源产生|正式RX|数字消费|补零|STOP取消已交付尾帧|两段实际源span/s|
|---|---|---:|---:|---:|---:|---|
|A T301|300+300|200|193|396|7|2.988557 / 2.991829|
|A G305|304+305|468|468|115|0|3.050714 / 3.040631|
|B T301|295+298|471|461|127|10|2.989202 / 2.988854|
|B G305|306+304|174|174|382|0|3.050436 / 3.030151|

A总1209源/691原生接受/518下交拒绝/668正式/661消费/511补零；B对应1203/688/515/
645/635/509。两方向变化相反，没有一致收益，默认OFF不推广，也不继续追加矩阵。
每端END报告bad/duplicate0，但原sampled_formal_business_content等完整元数据/质量
检查仍false；不能把END零错误或前缀匹配升格为完整逐帧独立内容/周期/RF通过。

原截止与正式交付分账继续保持：A 691原生接受−683对端周期映射=8 UNKNOWN，
683=668正式+10准入迟拒+5派发迟；B 688−673=15 UNKNOWN，673=645+23+5。
668=661消费+7 STOP取消，645=635+10取消；1020补零未全部逐帧关联，不能凭计数结案。
A TX_OUTCOME691 UNCONFIRMED/517 expired/1 failed；B687/499/17，completed/cancelled
均0。B原生接受比UNCONFIRMED多1，不能把17 failed全等同于515下交拒绝；缺乏完整
逐ticket终态因果时保留该边界。安全退休不等于空口或对端收到。

停测门禁的精确定义：B G305 native fence next=settled641、normal639、cancelled2、
late/skipped/fault/pending/completed均0；这是原生调度CANCEL两次，**不是LATE故障**，
也不是应用尾帧取消或两个PCM丢失。源码evt_task_gle_iob_cancel_cbk→group_finish(kind2)
→event_program(cancelled1)计此项；first-anomaly快照只收NORMAL以外的完成回调
LATE/SKIPPED，不收program CANCEL，所以seen0不矛盾，也不排除取消。本轮没有取消
事件号/精确时刻/上游原因，不能推定是STOP、无线冲突或诊断移位造成。原all-normal
门禁保留，安全退休不能清除该FAIL；后续应在既有CANCEL入口补最小身份证据，而非
盲跑、调相位或新增长期框架。

完整source job末代墙钟：A T/G max7228/8689us、B13383/6431us；overrun243/274和
291/122。包含抢占/IRQ/等待与后移诊断，不是纯CPU/WCET，有限最大值也不是完整界。
不能用缩短selected/finished探针区间宣称节省Host总时间。B仍每assigned SDU一次
source-clock比较，placement/continuity独立观测通过；只是契约/记录完整，不是收益。

四端首8live-map及原core/元数据/退休安全检查通过；各两paused CYCLE_NATIVE
free2、queued/inflight/done0，同一ISO epoch内STOP/reSTART/最终RELEASE记录保留。
G侧正常DRAIN尾帧消费和T侧隔离STOP_CANCEL分别在bounded-ledgers.json原记录中，
不混作一项。最终13音频资源字段0；worker allocated/deleted/freed各1，pending/fault0，
CPU均恢复。未使用fault-only frozen_public全0不解释为credit0；正常credit2来自cycle。
Host有限峰3924/3912/3924/4084B，size8192、overflow0，非完整IRQ/ROM安全上界。

证据readiness-source-trace-defer-20261121-r1下matrix-plan、各round/review、双端
pre/postflight、终态和四烧录receipt；control-source-trace-defer-*原完整FAIL及冻结工具；
独立source-trace-defer-hardware-20261121-r1/summary.json、bounded-ledgers.json、
review.py/reproduction.json。5307输入索引input-sha256.json SHA
93a7bc76c7ec77064f8dda3003abf83d4ed01d3c98b007674d95b8898f3910e5。
复现（新目录，不操作硬件）：
  python3 artifacts/ws63-audio/source-trace-defer-hardware-20261121-r1/review.py <全新artifacts目录>
三结果已在reproduced逐字节复现，不重写原UART/terminal/control-result。

当前装机B node1 T301/node2 G305，静止。下一操作先用flash-source-trace-defer-02各板
metadata.json和build-source-trace-defer-b-node{1,2}真实ELF核对，不再用parent-entry镜像。
本隔离小里程碑结束，不把未推广候选变成RF前置。RF309当前仍厂测镜像，正常IOB入口
需临时音频应用写入；按用户禁止自动扩大301/305授权的要求，具体309改写确认仍待答。
备份/恢复范围、候选、有限窗口及E310 OEM2R2T RAM/生产恢复资产已就绪，获授权后
新鲜owner交接再执行原四轮RF，不要求改变已接定向耦合器。正常IOB309/IQ/精确关联
均0；本轮不修改封装/长度/地址/PHY/cache/r1/2ms/credit，也不关闭唯一空口owner疑点。
高格式低时延、AUTO、安全恢复、普通SLE、长测及M0～M5保持ACTIVE/未完成。

2026-11-21 CANCEL有界观测两角色实板完成（e7959814/628ab5ad）：2562 normal且CANCEL0，
正向记录硬件未触发，旧B两次取消原因仍未知；两原质量FAIL，1292正式/1275消费/1030
补零、951本地下交拒绝及97周期映射UNKNOWN仍独立。末代T完整source job max15.203/
14.601ms，G6.201/6.433ms，远大于声明3ms工程预算；不是纯CPU或最坏界。CANCEL并非
这些实际交付失败的必要条件，不继续盲短测；回到当前timed_sdu→service_sdu静态几何
重复计算及实际source/Host/RX分项证据再决定最小优化，所有动态生效复核保留，不先
增加缓存/credit或调r1/门槛/相位。当前T305/G301使用cancel-trace round02 receipts/ELF。
证据/32callback CRC/资源退休/4输出字节复现和未完成边界见native-event-anomaly.md末节。


2026-11-21 RAM CANCEL来源固定2/2实板补充（e87529c2/35c46afa，非性能对照）：
2556被追踪IOB事件全normal、source记录0时，仍有公开2418→native接受1357的1061
下交拒绝；TX_OUTCOME分为1030本地expired、31其它failed，native编程前expired0，
1357安全退休UNCONFIRMED。说明不能把这批大量准入缺口都归因旧LATE/CANCEL，亦
不能把UNCONFIRMED计成对端接收或全部空口失败。source-slack2仍隔离候选，不推广。
native1357→正式1266的91差额独立分为8 UNKNOWN、7 rx_paused、7 BODY前未分类、
14 RX时钟、45 Host准入迟、10派发迟；正式1266=消费1259+STOP取消7，补零1074未
逐次对应，不称无线丢包。两源段/端，实际2.988532～3.061346s/段，非40s持续PCM。
后续复用现有prefix/owner/ticket和绝对周期工具追source接手/窗口预算，不扩队列/
credit/cache或改变r1/2ms/PHY；本批正常事件/资源证据不使旧CANCEL根因结案。
证据及7输出独立字节复现见native-event-anomaly.md与cancel-source-hardware-
20261121-r2；旧FAIL完整保留，RF/外部时延/安全恢复/普通SLE完整回归/高目标均未完成。
# 2026-11-21 当前窗口热点：控制字段编码的等价实现

接续45b810103实际两角色CANCEL来源实验，原完整质量FAIL和1030本地过期/31其它
失败保持。有限拒绝前缀只覆盖末段流的16条：10条在native前窗口已过、3条在入口
观测前已过、1条publication跨窗口、2条SELECT失败未下交；不能代表全部1030。
约151～167us正常选择及812～1247us部分拒绝选择均含抢占/IRQ，不是纯CPU上界。

核对当前调用链：ws63_service_timed_sdu.c::cutover_shape每次相位切换SDU都编码
两份56B ESTABLISH以保持形状等价检查；audio_iob_wire.c::fields原实现逐bit遍历。
本节点仅把同一个字段表的处理改为当前字节片段，保留所有原字段/保留位/范围校验、
staged输出、错误零副作用、别名和REQ/RSP实际值换算。不缓存父连接/安全/时刻，
不删除提交前复核，不同时改收集器。56B遍历448→73片段仅为算法步数，尚无硬件
成本/截止改善或最坏耗时证明。它是控制编码，不是同步媒体BODY封装修改。

实际C验证：wire-codec-software-20261121-r2执行固定Git45b810103原始codec与候选，
6操作码/65536 size查询、49字段描述、21774编码、5182000解码、1728重叠缓冲比较；
单比特扰动、范围/保留位、短容量、随机非法包及失败输出不变。ASan/UBSan/默认LSan
通过；原始库/Controller/时钟/调度未参与，不是原厂构造器或RF组合验证。
wire-codec-software-20261121-r1另有15/15现有实际C回归：控制/更新/建链、BODY/重组/
正式回调sink、定时提交和重启/credit、service channel。完整源码/日志/命令及索引
保存同目录；初版r1 oracle结果也保留，r2增加独立头文件封存后重新通过。

复现：python3 tools/ws63_audio/wire_codec_equivalence.py artifacts/ws63-audio/NEW。
工具不操作设备；旧实现来自固定Git及SHA3cfb493f...，不在源码维护重复codec。
软件通过不推广时间预算，不降低任何原判据。下一实际SDK冻结后固定单变量对照，
两角色/零自动重试；不以新增纯软件矩阵延后已具备条件的板端验证。

同次RF就绪核查：309仍是厂测Controller而非本音频数据面，临时应用范围
[0x230000,0x3d6000)及原区恢复SHA1b9cc861...已具备；明确写入/nRESET/恢复授权
仍待原问题答复，不能沿用301/305授权代替。RX2 OEM RAM入口已实测并恢复生产，
原冻结G309/T301↔G301/T309各2轮尚未执行；无新IOB RF或同包关联，不要求改接线。
当前采样缺口是这一明确授权及当时新鲜owner交接，不是抽象封装UNKNOWN；不能用
原65.536ms接收就绪control或301/305正常接收替代309正常通信RF证据。

## 85825ae1 实际 SDK 冻结与下一固定实板对照

两node均完成80项原实际链接审计；对旧e87529c2 A的生产C/H差异严格只有
core/audio_iob_wire.c。所有原构建参数及pcm/native manifest配置逐项相同；BODY MEDIA
update、CANCEL来源诊断、source-slack2等原隔离条件两臂均保留。
B node1 sign SHA256 97ed7fe394096416544d22ad0a49d8a6c7b5fece655e16c0e5d1941543cb7330。
B node2 sign SHA256 b1ed9cc1d257514733c87178956791c41aa2dedd02c4af993018806f734e210e。
SRAM输入157148B与A相同，所选OPEN2912B、fields64/transfer48/encode96/shape80/
submit224B均不增；这是选定函数/输入段，非全RAM/IRQ/ROM/间接调用或WCET上界。
命令、源码/固件身份、80审计及两栈输出见wire-codec-sdk-20261121-r1、
build-wire-codec-node1/2-20261121-r1、stack-wire-codec-node1/2-20261121-r1。

当前两板原cancel-source round02真实ELF/回执已再次核查静止、worker退休/credit2、
CPU恢复。预注册pcm-wire-codec.json，A G305/T301、B G305/T301、B G301/T305、
A G301/T305，四轮固定ABBA/0自动重试/每端两段名义3s、40s仅观察；actual源首尾另报。
原质量FAIL、缺非空tail覆盖不改；任何native/core/map/readback/资源安全门禁失败，
收齐双端快照后停止后续轮次。实际codec优化不改变晚帧策略，不在本轮加别的优化。
该矩阵尚未执行，不是收益/普通SLE/安全恢复/长测或RF结论。

RF当前只读就绪证据rf-coupler-current-readiness-20261121-r1：11恢复资产匹配，
E310仍为生产boot fa7cf528.../6.12.77，owner idle/队列0、8MS/s/3MHz/2450MHz/50dB/
ALERT，未加载OEM RX2，未做设备写入。309具体应用范围/恢复确认已提问待答；
不能由301/305授权替代。原pcm-coupler-rf四轮仍0，非本ABBA，IQ/同包关联仍0。

## 85825ae1/419e2167 固定 ABBA 四轮实板结束

4/4、0重试，原A/B全部原生安全、首8live map、正常短STOP/START/RELEASE及双端
退休门禁通过；4份原完整质量结果仍FAIL，冻结observer完整重放相同。当前A T305/
G301，后续用flash-wire-codec-04-*真实回执/旧cancel-source对应ELF。

|有限两角色合计|A原版|B字节片段codec|
|---|---:|---:|
|公开产生|2395|2422|
|本地过期|979|978|
|其它发送失败|50|16|
|native接受/编程/安全退休UNCONFIRMED|1366|1428|
|正式应用交付|1230|1331|
|数字消费|1216|1319|
|STOP后本地尾取消|14|12|
|补零|1135|1052|

每种映射仅一组A/B短测，源数和相位/抢占不同；不是交付改善的统计证明。正常
selection前缀仍约142～174us，另有654～982us长等待；本地过期979对978几乎未变，
不能说codec修复了收集窗口根因。仅保留等价性和有证据的纯算法优化，不改预算或
验收门槛，不因这组结果新增重跑。每段实际源2.988260～3.060740s，40s只是观察。

四轮总4817=1957本地过期+66其它失败+2794 native安全退休UNCONFIRMED；后者
到正式2561差233=5 native→RX offered UNKNOWN+17 paused+13 BODY前未分类+63
RX时钟拒收+100 Host准入迟+35派发迟。正式2561=消费2535+STOP尾26；补零2187
尚未逐帧结案。10原生错误描述符不命名CRC/MIC/flush、不与UNKNOWN强配。5116正常
原生事件，未见LATE/CANCEL；旧历史故障不结案。有限Host峰3608～4116/8192、
overflow0，并非完整异常/IRQ/ROM上界。资源13项0/credit2/worker退休/CPU恢复。

原始UART/固件/回执/选择/完整重放与独立分账见wire-codec-hardware-20261121-r1、
readiness-wire-codec-20261121-r1及control/flash-wire-codec-*；复算入口为其review.py
（新目录参数，离线、不操作设备）。源码选择85825ae1及冻结419e2167保持。RF0，
本组不替代coupler正常IOB；所有高格式低时延/AUTO/安全/恢复/SLE/长测仍未完成。

用户随后已明确回复“允许烧录”，对应先前309临时音频应用/nRESET/原区恢复问题：
[0x230000,0x3d6000)，使用原冻结9ecfbd1b node1/2和SHA1b9cc861...恢复区。
授权缺口现已解除，旧pending证据作为历史保留，不再次询问。下一在本安全边界
实施默认受限的309工具接入、当时RX2 owner交接和原固定四轮，随后恢复核对；
不改参与固件/无线/PCM参数，也不将本ABBA结果算作RF。

2026-11-21 current5ae event-source fixed two-role evidence, no media-policy fix:
  event-source-20261121-r1/hardware-summary.json retains both quality FAILs:
  public2407 =1395UNCONFIRMED+990EXPIRED+22other failed; all1395 native accepts
  programmed/safely retired/collected. No LATE/core fault, so rare-source path
  unexercised; do not repeat same campaign. post-seal/timing-frontier-summary.json
  binds input sealc0e3a510... and exact selected UART SHA.
  Last-stream SOURCE_JOB max_us by round/serial:
   01-G3018009 (overrun239),01-T30514523(overrun263),
   02-T30112451(overrun226),02-G3057606(overrun183).
  These are LAST stream wall observations,not whole-session rates,CPU/IRQ costs
  or worst-case guarantees. Native TX_REJECT.credit/full/state/busy/expired0
  are lower-entry counters,not proof there was no earlier resource wait.
  TX_TARGET.rejected lifetime164/78/62/208 cannot directly be compared with
  those last-stream job counts. Use existing CYCLE_NATIVE/transport identities.

  Confirmed reason-contract gap: core/audio_core.c tx_poll maps any backend
  AUDIO_E_TIMEOUT to tx_expired. Native transmit can return that code when
  copy_begin/before exceeds bounded target.window.through_us EVEN THOUGH the
  public100ms deadline remains in the future; that path does not increment
  reject_expired_before_copy/after_copy (final-deadline counters). Therefore
  TX_OUTCOME.expired and TX_REJECT.expired are different scopes/conditions.
  Neither means air timeout or TXPLD_FLUSH. First reuse actual receipt/frontier
  samples and operation timing to separate core deadline,adapter collection
  target,pre/post-copy window,clock/state and lack of credit. Unknown stays
  unknown; do not invent per-frame attribution from totals or only reword an
  acceptance rule. Preserve old reports and reason semantics when versioning.
  Next implementation should address evidenced waiting/repeated work in the
  existing ownership path,then same-condition hardware; do not add PCM queues,
  raisecredit,move r1 or enlarge grace/cache to get a pass. RF envelope,old RX0,
  security/recovery/AUTO/ordinarySLE/third-party/long tests remain independent.

## 2026-11-21 同一样本三端点投影事务（接续 f2271a4c0）

当前 goal 仍 ACTIVE。用户已明确 301/305/309 都可直接写入应用固件并保留；不扩大到
启动器、校准、NV 或 eFuse。309/E310 本节点不操作，不改变已确认耦合器接线。
开始时无活动实验；原 .gitignore 与20个 tools/iso_probe 未跟踪文件保持原样。

直接证据仍来自 event-source-20261121-r1 的已封存 UART，不改其原 FAIL：
G301末段 ticket311 observed9747928 < cutoff9748266，selected9749000 已超出；
同票 IRQ47记录9748046..9748672，且有 task6 驻留。ticket318 selected9818043
仍在 cutoff9818233 前，native input9819133 时已经超出。最终 deadline分别为
9844512/9914512。它们不是最终100ms到期或已证明的空口失败；IRQ/抢占是这些墙钟
区间的一部分，不把剩余全部算CPU，也不把前四条外推到全部990次EXPIRED。

实际计算链 collect_at_origin（以及 pair_at）在同一冻结 sample、generation、now
和 limits 下连续调用三次 audio_radio_task_project，分别得到 group/opening/
next_opening；每次都重新 audio_radio_unproject 同一 reference。新 project3 只在
本次同步调用内共用第一次完整的代次、新鲜度、样本投影验证，后两点仍各自执行
距离、rate ceil、margin、上下溢出检查。全三点成功后才发布结果；任何失败输出
不变，输入输出重叠拒绝。没有跨调用缓存、额外取钟、PCM队列或新协议所有者。
cutover 跨界的第四个 opening 仍走原单点验证。live parent/security/resource/time
复核、receipt、counter、cutoff、align4、BODY3/MIC/EM保护、credit和原结果均保留。

这减少每个三点事务的重复验证次数3→1，**不是已证明的墙钟收益、WCET或根因关闭**。
编译器栈/代码及硬件效果须分别实测；不移动r1、2ms、缓存60ms、source相位或无线参数。
原 scalar API 结果保持；实际C测试增加20000组正常/越界/回绕/rate向量及各位置坏点、
代次/陈旧/错误样本/上下溢出/别名/失败零副作用。可选
WS63_RADIO_TASK_LEGACY_ORACLE 将 scalar 比较器替换为固定Git旧C，避免仅用候选
共享helper自证。旧C由Git提取、只保存在artifacts，不维护第二套实现。

证据目录 projection-batch-20261121-r1，software-inputs.json记录固定旧提交、原C哈希、
完整clang命令和提取源码/头文件/测试。legacy-comparison.log 是实际C＋ASan/UBSan/
默认LSan；无Controller/无线指令，非硬件验收。现有820组独立物理包含测试仍执行。
正式测试入口复用 test_radio_task_window，不新增重复框架或改变验收器。
全量Host构建r1暴露原 retired map reporter fixture 缺少 cancel_read 链接桩，原失败
保留 projection-host-build-all-20261121-r1.log；补齐仅为同一owner、零取消的getter桩，
不伪造取消现场，也不修改生产报告。r2重新构建/测试结果另录。

复现：cmake --build /tmp/ws63-fault-live-clang -j8；随后以默认LSan运行ctest。
独立旧C比较在全新artifacts目录：git show f2271a4c0:src/application/ws63/ws63_audio/core/audio_radio_time.c，
在该提取文件前定义 audio_radio_project/unproject/task_project 为 legacy_ 同名符号；
按 software-inputs.json 的clang命令编译当前C、提取旧C及 test_radio_task_window.c，
使用 -DWS63_RADIO_TASK_LEGACY_ORACLE=1 -fsanitize=address,undefined，运行产物。
不关闭LSan，不把主机时间当WS63成本。软件通过后直接构建两SDK，冻结同条件ABBA
四轮（A/B G305/T301，B/A G301/T305），每端两段名义3s、40s仅UART观察、0重试，
首安全异常收齐双端状态即停止。此时尚未构建或烧录新候选，硬件结果待记录。

软件结果：projection-host-all-20261121-r1.log 为1617/1617实际C测试通过，
ASan/UBSan/默认LSan开启（clang22）；全量build r2成功。此前5项聚焦测试也通过。
固定旧Git的实际C比较通过820个独立物理包含向量及80000次三点正常/非法比较。
软件输入、命令和各日志SHA见 projection-batch-20261121-r1/software-results.json。
这些不证明板端收益、标准线上字段或完整协议验收；下一为SDK/静态栈及有限实板。

2631d40d首份SDK r1未进入冻结/烧录：既有audit_radio_math未在原scalar入口找到
nonzero rate64 divide与显式zero-rate bypass（算术被编译为task_target的独立函数）。
没有放宽审计，改为显式always_inline，保留原scalar入口的实际算术分支并避免额外
函数边界；5项关键sanitizer及固定旧C等价比较重新通过，inline子目录保存全部输入。
r1 SDK及失败stack-node1（该失败构建无manifest）均保留。下一新鲜r2构建才可冻结。

### 本轮处置纠正：重复投影候选撤回，硬件0轮

补查 native-tx-copy.md 的“431db689八轮实际对照终态”后确认：三目标去重已经在
2026-11-16实施/实测，未见稳定收益且额外栈/复杂度，正式路径已撤回。本轮最初检索
未覆盖该处置，2631d40d/c0a25fab重复实现不应继续。现用新提交恢复本轮四个组件/
测试文件为f2271a4c0逐字节原内容；不改写历史，不删除本轮host/SDK失败产物。
原计划ABBA未冻结/未运行，新候选烧录0，301/305仍是5ae原固件，309/E310未操作。
不修宽链接审计使重复候选通过。保留独立的map reporter缺失getter测试桩修复；
1617主机通过是本轮撤回实现的软件事实，不记为当前板端新结果。
下一具体节点改为原调用点的四个collection-cutoff拒绝计数：receipt/pre-copy/
post-copy/publication。保持原TIMEOUT、TX_OUTCOME及所有验收门槛，只关闭已证明的
“最终期限与收集窗口混记”观测缺口，不宣称修复调度或改善正式交付率。

## 2026-11-21 原生单PDU收集截止拒绝的完整计数

接续撤回处置ea010486，仅在原始拒绝指令旁增加四个饱和u32计数，无额外时钟/排队/
应用回调/ISR输出，不改变任一返回值、时间比较顺序、资源发布或验收门槛：

|字段|实际计数入口|含义/边界|
|receipt|ws63_tx_input_freeze，合法receipt.after > frozen.through|包装器已验证owner；在submit_owned前，原target_rejected不包含它|
|before_copy|ws63_tx_submit_owned，copy_begin > through|原final-deadline/clock先检查通过后，尚未触碰EM|
|after_copy|同函数，复制完成后before > through|尚未发布，原rollback不变；复制不是空口发送|
|publication|同函数，原tentative QUEUED后after > through|IRQ仍排除、原生不可见；原安全回滚/无credit债不变|

原final SDU deadline检查优先，仍计TX_ACCEPT_SCOPE.expired_before/after_copy；两种界
同时到期只计实际首先拒绝者，四窗口计数不冒领它。BUSY早到、非法参数、security/
state/capacity失败不计窗口到期。窗口通过也不是air ACK或对端交付。仅本机单PDU
原入口有这四个guard；不把BN2原子路径或其它API推定覆盖。计数为native-owner全生命
周期（跨两次START），不能直接与末代SERVICE_TIMING_SCOPE相减做逐帧归因。
共享reject_saturated一旦置位，新观测失败；计满继续保持协议原行为。

仅正常退休后现有tx_ledger_report增加一行TX_WINDOW_SCOPE v1，与旧TX_ACCEPT_SCOPE/
TX_TARGET_SCOPE/TX_OUTCOME并列，旧行及原observer不改。build manifest显式声明
native_tx_window_counter_version=1。原先EXPIRED历史解释不改写，不将新分账算性能修复。
复用tx_acceptance_evidence.window_rejections(data,parent_generation)独立解析完整唯一
记录，拒绝版本/代次/上下文/范围/饱和/截断/重复/错scope；不修改正式验收器让FAIL通过。
工具无设备访问，返回元数据完整性和四类计数，full_acceptance始终false。

实际C test_native_tx_group新增/复用四处边界、最终期限优先、非法receipt不冒领计数、
拒绝前不写EM/无accepted/credit债，以及inclusive cutoff正常接受/退休/重启。时钟、
Controller/allocator/retirement是原有夹具，不是原厂RF指令执行。原始日志前缀
artifacts/ws63-audio/tx-window-*；工具r1因_row还返回scope字符串而过严拒绝正常记录，
修正为只检查明确数字字段，保留失败。软件/SDK/硬件各自结果另录，不增加缓存或credit。

复现（仅软件）：
  cmake --build /tmp/ws63-fault-live-clang -j8
  ctest --test-dir /tmp/ws63-fault-live-clang --output-on-failure
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_tx_acceptance_evidence
  PYTHONPATH=tools/ws63_audio python3 -c 'from tx_acceptance_evidence import window_rejections; from pathlib import Path; import json; print(json.dumps(window_rejections(Path("SELECTED.uart.bin").read_bytes(),1),indent=2))'

软件节点实测：完整当前C 1617/1617 ASan/UBSan/默认LSan通过；168项相关工具测试通过。
这次是恢复原投影后、加入四个原生窗口计数的实现，不复用撤回候选的通过结果。
TX_WINDOW_SCOPE只声明可观测入口，SDK及两板结果仍待完成；无新增支持模式或质量通过。

954af78b SDK两node通过原81项链接审查；与5ae逐项构建参数相同，实际生产C/H仅
native_tx.c/.h与audio_service_session.c三份不同（另两份测试夹具不同，未进入固件）。
原Controller/Host所有ar成员载荷逐项完全相同；归档文件SHA不同仅为15/10个成员
header时间戳，archive-identity.json保存完整顺序/哈希/差异，不能用整个ar摘要不同
误称换了Controller。源库原身份和最终ELF/镜像SHA均独立保存。
两SDK组件SRAM输入161604→161716B（+112含既有快照多份），所选OPEN2912B保持；
submit_owned112、input_freeze48、retired tx_ledger208、reject_count0入口帧均不增。
这不是全机内存、动态峰值或ROM/IRQ完整界；原8KiB/7KiB工程门槛保留。
签名SHA：node1 4325899a2d68698c43705b305cfb5db452d37ec0a87a1706b91880890cd66e98；
node2 36a56026655d70cd5b9f905869494d52038fb1edade43e5d8f082aa9509ee482。
固定pcm-tx-window.json：G301/T305、G305/T301各一轮，两段名义3s/端，40s仅UART观察，
0自动重试，首prehost/core/native/map/content/MCS/resource故障收齐双端状态后停止。
这是新计数观测，不是重复投影ABBA或性能比较；不因计数闭合宣布逐帧/无线归因。
SDK输入/ELF/map/81审查/栈/两镜像/固定方案在tx-window-20261121-r1，原旧FAIL保留。

### 954af78b固定实板终态：执行1/2，原native异常门禁停测

第1轮G301/T305完整完成并收齐双端资源快照；G301 fence为normal633/LATE2/CANCEL2，
原all-normal门禁FAIL，按预注册停止第2轮角色交换，0重试。未将counter完整性或退休
通过覆盖安全门禁；也不据一次有限观察归因于新增counter。原control质量FAIL逐字段
重放一致，309/E310/RF未操作。两端正常STOP/再次START/最终RELEASE记录均保留，
没有CORE_FAULT，旧“G301第二代正式RX0”这次未复现，绝不结案。

|本地单PDU全寿命计数|T305|G301|
|receipt超过cutoff|0|0|
|copy_begin超过cutoff|72|78|
|复制后before超过cutoff|0|9|
|tentative发布后after超过cutoff|3|9|
|native最终SDU deadline前/后复制拒绝|0/0|0/0|
|原target_rejected|75|96|
|接受后target_missed|0|2|

因此171次native入口窗口拒绝有直接guard计数，与原target_rejected75/96分别相符；
不称最终100ms到期、TXPLD_FLUSH或无线丢包。2次接受后的target_missed单独报告，
没有逐包证据将其关联LATE/CANCEL。公开1203=772 UNCONFIRMED+408 EXPIRED+23其它
失败；native774接受=772编程/安全退休UNCONFIRMED+2未编程目标错过，均已收集。
408减去171/2后剩235只是计数差，具体上层窗口/最终deadline/其它原因及逐帧对应仍
未完成；不能把这235命名空口缺失，也不把计数闭合写成逐帧因果完成。

正式回调709=数字消费698+STOP策略取消11；补零480，不计成功。内容/重复/ISR应用
回调错误均0；16条有界正式回调CRC独立按纯320B斜坡重生一致，不是全部载荷/RF捕获。
每端两段实际源首末跨度：T2.990848/2.989254s，G3.060007/3.049917s；40秒仅观察窗。
这不是持续运行、99.9%、校准端到端时延或高格式目标通过。有限Host峰3620/3912B
（8192、overflow0），原8KiB/7KiB工程门槛保持；不是完整异常/IRQ/ROM峰值。
两端所有被检查资源字段0、native FREE2/queued-inflight-done0、worker退休、CPU恢复。
装机变为G301/node2、T305/node1本候选；直接保留已获授权，不恢复旧应用或再复位。

同轮首次取得旧5ae LATE上游观测的有效硬件分支：G301 event80，type7 raw EEQ头、
label1、installation1/handle1/role0一致，原Clock bracket4us，copy后56us到adapter采样；
详见native-event-anomaly.md新节。它是额外直接证据，不是本次窗口计数的根因证明。
CANCEL分别为event206/266，其RAM来源记录0、匹配仍UNKNOWN；不得与event80合并。

证据：tx-window-20261121-r1/{matrix-plan,round-01,review-01,hardware-summary,
terminal-state,original-replay-01}.json及selected UART、postflight-01、SDK/ELF/flash回执。
原FAIL、未执行第2轮与全部软件/冻结失败均保留。复现旧observer用campaign保存的冻结
工具快照；新增window_rejections函数独立输出，不改变原正式PCM判据。下一以该
正向EEQ原始身份核对ROM匹配/调度时间，与剩余上层收集等待分开，不恢复已停矩阵。

装机独立AP1整段回读 [0x230000,0x3d9000) 与对应签名镜像+擦除填充逐字节相同，
全程不halt/reset/write，起止CPU均running。readback/current日志实际保存在
 tx-window-20261121-r1/current-readback/{processes.json,23121301.log,23121305.log}。
回读SHA：G301 6eb45611dac9e1270c87184f43927b2c780f163e31cc9228c4b427be542a4d87；
T305 8cb72705e90e76cca4c2cf084fe94929dbe6e81b28c1e25b605b0146c1694f34。
这证明本轮当前装机身份，不证明空口/MIC或长期验收。

证据封存2332文件/243041895B，seal-r2/input-sha256.json SHA256
2b442c3f0f432157c1de6a71edef729d2956a30fa5b9137002f1334c273449c7；
文本SHA索引21e3c3977f2ebf2a5f9fbc6a38806e25dea44111d92c36685322581ca4dac6fd。
verify_evidence独立二次核验2332/2332、失败0。原seal r1错误地把正在接收自身stdout
的日志作为输入（空摘要→关闭后非空），2326/2327；原失败索引/报告/日志均保留，
r2在stdout文件关闭后新建，不改写旧索引。封存后不修改原输入，后续分析另放post-seal。
只读复现：python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/tx-window-20261121-r1/seal-r2/input-sha256.json。

## 2026-11-22 完整SDU提交代码驻留候选（接续9651bdf4）

前轮prepare SRAM已有两角色实板结果，但正式质量仍FAIL：1395个native安全退休，
public过期1012、native窗口pre-copy365/post-copy9/publication10，正式1343/消费1333/
STOP取消10/补零1028；不能把差额命名无线丢包。重用完整分代和时间证据，不重做
已撤回的三目标投影去重或wire codec优化，也不改缓存/r1/2ms/credit/无线参数。

现有G301末段ticket306的直接前缀为receipt observed9626806、cutoff9627884、
selected9627666、native完成9628720；SOURCE_JOB实际Host9626049..9629238，
IRQ collector9626659..9628720中累计913us。完整SDU进入适配器仍在窗口内，后续跨过
cutoff；这是有IRQ/抢占的本板墙钟，不能将全部耗时算纯CPU或归因Flash。其它未记录
帧仍UNKNOWN，不由该前缀外推1012次。原UART和FAIL见prepare-sram-20261121-r1。

唯一候选变量为默认OFF --pcm-submit-sram，在已有prepare SRAM/v2六时钟基线上，
将platform的timing_submit、publish_periodic、timing_submit_periodic、其cutover和
publish_body_sdu，以及core collect_at_origin/assign_received_origin/at_cutover/
assign_received_cutover共9个既有函数放入SDK已有.patch.text.on.sram。以旧精确ELF
计3794B，最终代码/heap增量仍须由新SDK核算。没有缓存任何live父连接、安全、时钟、
map或资源结果，所有检查/计算/receipt及拒绝原样执行；不改变IRQ边界，不新增取钟、
日志、队列、任务、PCM副本或协议所有者。它不预先证明Flash是根因或改善交付率。

原placement头移到组件公共include/ws63_audio_placement.h，两个驻留开关共用既有
boot-copy机制，不改变独立core的运行期依赖。移除节属性和include后，7份C与9651
逐字节相同，source-contract.json保存前后SHA。两端pcm_submit_sram_version=1须
一致且依赖prepare SRAM；旧manifest缺字段仍按0，不改旧报告/FAIL。复用原只读
native_prepare_evidence审查所有实际FUNC/物理区/load/heap和实机代码字节，不另建
审计框架。未覆盖的辅助Flash/ROM callees与IRQ/WCET边界保留。

证据目录submit-sram-20261122-r1。首次全C构建仅因沙箱ccache目录只读退出，未进入
编译；保留software-01.log，随后以相同源码/配置使用既有本机缓存构建。主机、SDK、
实板结果另记，不将节名或模型当作驻留成功。下一软件/双SDK及内存通过后冻结单变量
ABBA：原版G301/T305、候选G301/T305、候选G305/T301、原版G305/T301，各1轮，
两段名义3s/端、40s只观察、0重试，首原安全异常收齐资源后停止后续轮次。每轮
实际SRAM代码读回、正式回调/消费/补零/STOP、窗口拒绝、资源/credit独立对账，原
质量门槛不变；不因这个候选长期替代RF/协议/安全恢复/AUTO/高格式或M0～M5验收。

软件节点：完整1631/1631实际C ASan/UBSan/默认LSan通过，含原周期BODY单片/双片、
接收拆头/重组、任务正式回调/数字sink、cutover/回绕/拒绝、取消/退休及credit模型。
Controller、clock、allocator、MIC查询及retirement仍是相应夹具，不称MCU或空口。
109项相关工具测试通过，包括新增9函数缺失/错区/混合或非法版本拒绝；当前工具
对前轮两份完整报告序列化JSON逐字段一致且仍FAIL，见legacy-SRAM-replay.json。
全C构建r2另因临时盘配额/空间不足失败；确认无活动进程使用后删除本任务旧
/tmp/ws63-fault-live-clang（1871200984B），保留其CMakeCache/清理回执及原始测试
证据，未碰其它线程目录。相同配置r3完整构建成功；两个环境失败日志不覆盖。
当前尚无新SDK/实机结果；下一立即构建候选，不追加重复软件矩阵。

ed3b9f42双SDK已构建/链接审查通过，实际21个选定函数SRAM代码10352B（原12个6542B，
新增9个最终3810B，旧Flash估计3794B不能当新值）。component SRAM输入168858→
172668、链接heap arena190000→186192（对齐后少3808），不是全RAM/实时heap峰值。
所选OPEN2912B不变；timing_submit224、periodic_submit144、cutover48、publish80/64、
collect_at_origin256/assign240、collect_at_cutover288/assign240及native128/208/48
入口帧均与A相同，仍非深层/IRQ/ROM/WCET完整上界。Controller/Host所有ar成员载荷
逐一相同；复用旧归档读取器并保存其源哈希，未把ar时间戳差异说成换库。
node1签名78f2afafdc92f1e98b0b547fd904884c446c51681ff027fd5a5b261ca7045ead，
node2签名546241925e8a422dcaea1defeb24fc631a439f3369670f4106d1a58ccb0f597b。
完整argv/ELF/map/构造审查/源身份/预算见SDK-final-ELF.json、archive-identity.json。
fresh preflight以原round02真实flash回执及对应ELF确认T301/G305静止、资源0且CPU恢复。
现已具备固定ABBA实板条件，下一按上节顺序执行；每轮退休后独立代码读回，保留原
全部质量/时延FAIL，不把9函数驻留或链接heap余量当实板成功。309/E310保持不动。

## 2026-11-23 固定submit-SRAM矩阵终态：4次尝试，3轮媒体，原版父连接失败

候选源ed3b9f42b0f6a68fbbe23ffc4a200d6c83532750，冻结4fdd998f651d0e1be86c1d3791f1735a36969ec1。
A为精确c2945a1a原12函数驻留镜像，B仅增加9函数驻留；按A G301、B G301、B G305、
A G305固定顺序执行4次、0重试。第4次在父连接阶段失败，没有IOB READY/PCM源，
所以只有3个媒体轮次，不能称完整ABBA或把第4次当PCM0帧/无线丢包。原4份完整
control-result.json全部FAIL，冻结observer文件SHA核对、完整序列化JSON独立重放
均与保存结果相同。原失败、UART、工具异常和每次flash回执均保留。

|实际媒体轮|public提交|native编程/安全退休/收集|public EXPIRED/其它失败|正式有效|实际消费|STOP尾取消|补零|
|---|---:|---:|---:|---:|---:|---:|---:|
|1 A G301/T305|1210|748|458/4|718|709|9|471|
|2 B G301/T305|1204|752|447/5|717|715|2|468|
|3 B G305/T301|1207|780|424/3|734|733|1|443|
|4 A G305/T301|未启动PCM|无媒体样本|不适用本表计数|无媒体样本|无媒体样本|无媒体样本|无媒体样本|

这里“不适用本表计数”仅说明父连接失败未产生媒体，不是将目标要求改为已通过或
本期不适用。三轮合计public3621=UNCONFIRMED2280+EXPIRED1329+其它FAILED12；
2280个native对象均编程/安全退休/Host收取。正式2169=数字消费2157+STOP本地取消12，
补零1382、内容/重复/ISR应用回调错误0；48个有界正式callback CRC独立按纯320B
PCM重生匹配，不等于外部逐包捕获全部载荷。STOP仍使用冻结cancel策略，不提供本轮
DRAIN验证。提交接受/资源退休/空口结果/对端应用交付分开，UNCONFIRMED原义不改。

三轮native NORMAL分别1268/1272/1270，合计3810，LATE/SKIP/CANCEL0、CORE_FAULT
未触发；不能关闭历史LATE、CANCEL或第二代G301 RX0（本批未复现）。8端代码读回
全部匹配各自ELF：A每端12函数6542B、B每端21函数10352B；共享8B调度参数始终
06140a0105ffffff。代码取证AP1不halt/reset/write，CPU首尾running。媒体12个更新
目标入口到原push后墙钟573～770us，仍含observer/IRQ/等待，不是CPU/WCET/HW提交
或RF时刻。没有改变媒体、缓存60ms、r1、本地2ms、credit2、source/STOP或无线参数。

12段实际源first→last跨度2.986058～3.050580s，逐段first/last、stop观察及序号见
hardware-summary.json/finite-comparison.json；40s只观察，非持续源时长。媒体Host
checkpoint峰3608～3912B/8192、overflow0，原8KiB/7KiB工程门槛保持，仅限这些路径。
组件静态可写SRAM162288B与A相同；新增3810B代码/heap少3808B按前节分账，不当作
完整RAM/动态峰值/Controller EM/异常栈上界。

三轮同一parent/child owner寿命计数链（覆盖两代流，不直接比较native与RX epoch）：
2280 native编程→2265 RX offered，差15为UNKNOWN；RX custody blocked9、服务停止8、
Host准入迟48、periodic push_other1 UNKNOWN、Host派发迟30、正式2169，总计闭合。
23个原生错误描述符独立记录，未与15 UNKNOWN逐包对应，不命名CRC/MIC/flush。
每端RX offered=freed、copied=copy_retired+copy_cancelled，父owner及CYCLE_NATIVE/
已归档causes身份已核对；见stage-ledger.json。计数闭合不是1382次补零逐帧归因。
native窗口receipt0/pre-copy612/post-copy11/publication55只是原生单PDU owner分账，
不等于全部1329 public EXPIRED；其余阶段/逐帧原因不根据差值猜测。

第4次直接证据：T301只有请求/返回及stage4断开、没有CONNECTED；请求1473887、
返回1473937（本板差50us），断开回调11472299、失败捕获11491700。G305有CONNECTED
4837617，信息4913345、断开4917119（原始a=2/b=28）、失败4937487。不是跨端时差；
不赋b=28未经核实的空口/安全语义。两端PARENT_ENTRY_SCOPE used4/cap8、遗漏/错误/
零钟/ISR0，原失败均prehost_parent_down code0xfffffffd。只确认进入媒体前的失败边界，
原因仍未确定；未清NV/密钥、未重复配对、未增加固定等待或补跑来制造成功。

原辅助normal-review脚本假定每个board都有formal字段，在第4次产生KeyError；这是
外层一次性评审脚本的健壮性问题，原协议结果已明确FAIL，不将此异常当成媒体故障。
保留review-04.log及remaining-matrix.json原process-error。独立失败分支复用正式
prehost_failure_evidence.parent_entry_prefix，写review-04-failure.json/矩阵closeout，
safe_for_next_round=false；没有改正式验收器或伪造缺少的PCM记录。

4次双端资源快照均静止/CPU恢复；失败轮未创建媒体资源。最终T301/node1、G305/node2
保留A镜像，AP1不暂停整段[0x230000,0x3d9000)读回等于签名镜像+擦除padding：
301签名8f8d2084fca73ad73661cce02a2813d832d0a8d51c5aef91b15cacb853cb86ef，
整段4bbd5c7d82eed7f846988b8d725643ed425d2dadaa3710e2b6a84df3c551f48a；
305签名及整段7dae012ad6a0d172c0ae9d763d127384fcacf5910a82ce735dabf741aa028c2b。
309/E310/逻辑分析仪/ES8311未操作；本批RF/CRC/唯一TX-RF-RX关联0，未验证MIC或
标准头唯一责任，不替代既有8db有限MCS证据或第三方/校准E2E。

收口：第1映射A正式718/B717，不能因B消费多6（尾取消不同）声称稳态交付改善；
反向A没有媒体样本，B两角色不能与A一角色总数直接比较。新增9函数不推广/default
OFF，保留仅作本固定实验复现；不继续叠加更多SRAM函数或重跑同一矩阵。后续先查
这次父连接非对称入口与原有prehost记录，并把source/Host/选择/发布/最终期限原因
正确接回公开完成及现有CYCLE快照，不能将所有TIMEOUT叫空口超时。继续保持原
时序/资源检查，不重做已撤回的投影去重或publication大IRQ事务，不盲增共享提前量。

证据submit-sram-20261122-r1：matrix-plan/round-01..04、各flash/control目录、完整
软件/双SDK/归档身份/栈、runtime-code-01..04、current-readback、hardware-summary、
finite-comparison、stage-ledger及失败分支。4942输入/421747832B二次SHA核验全部匹配，
seal/input-sha256.json SHA06f1359c040cab14949f31a43c70bb8fb00cc20e7f264d1dbab528e9b1603383。
只读复现：
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/submit-sram-20261122-r1/seal/input-sha256.json
  python3 tools/ws63_audio/native_prepare_evidence.py artifacts/ws63-audio/build-submit-sram-node1-20261122-r1 artifacts/ws63-audio/submit-sram-20261122-r1/runtime-code-03/23121301.bin
  python3 tools/ws63_audio/prehost_failure_evidence.py --parent-prefix artifacts/ws63-audio/submit-sram-20261122-r1/04-23121301.selected.uart.bin
hardware-review等当轮派生脚本/原命令已保存，使用新输出目录复现，不在封存目录
重复运行其xb输出。全部原FAIL、外层异常与父连接失败保留。旧RX0、UNKNOWN/补零逐帧、
标准封装/同包、安全恢复、STOP排空、AUTO、普通SLE、高格式低时延、第三方及M0～M5
长测继续未完成，goal ACTIVE。

2026-11-23 — normal parent watch returns to source/cutoff budget
-------------------------------------------------------------
Freeze d2abf5f0, one T301/G305 A(c2945a1a) attempt/zero retries/no flash. G's native
failure-only breakpoint was armed before T reset release; no active peer pause,
no native disconnect hit in40.157220s observation. It is a debugger-attached run,
not an untouched performance baseline; no repeated parent probes were appended.
Both two nominal3s sources/generations reached official PCM callbacks and sink;
actual first-last spans2.990126–3.059948s. Original periodic quality FAIL retained.

New artifacts: parent-observe-20261123-r1 and control-parent-observe-20261123-r1.
Two selected same-owner RX count ledgers reuse rx_custody_evidence.periodic_pipeline:
736 native→733 offered (UNKNOWN3)→after blocked4/unclassified5→mapped724→Host
admission-late14/dispatch-late9→formal701. Formal=consumed691+STOP-cancel10,
zero489; native RX error descriptors3 are not a proven per-frame match to UNKNOWN3.
16 independent retained callback CRCs match, runtime bad/duplicate0.1282 native
NORMAL events, no LATE/SKIP/CANCEL this run; historical anomalies stay open.

1211 public submissions =736 safe native retirements/UNCONFIRMED +475 EXPIRED.
CYCLE_TRANSPORT archives all four stream attempt/accept/reject totals matching
that partition. Lifetime native window232 and last-stream select/publish245 are
different scopes; do not mechanically sum them or classify residual243. No queue/
credit expansion. Local Host last-stream job budget3ms is exceeded287/300 T and
171/304 G observations; finite max7215/7654us wall includes IRQ/preemption.
Next implement a per-stream reject-stage/cause snapshot in the EXISTING CYCLE
retirement owner if needed to preserve cause scopes, then optimize measured
source→flush→collection work. This is not permission to cache live parent/security/
resource state, repeat withdrawn projection/big-IRQ attempts, move r1 or widen
windows. Submit-SRAM B remains defaultOFF/unpromoted; no more placement stacking.
Normal startup observation does not solve old natural parent failure or replace
standard RF/unique packet join, high-format/low-latency/AUTO/M0–M5 acceptance.

2026-11-23 — archive existing per-stream TX rejection counters at normal STOP
---------------------------------------------------------------------------
Prior goal turn is PROGRESS (955ed957): a real two-generation normal A PCM run
reached701 formal/691 sink, but475 public EXPIRED cannot be fully classified from
last-stream SERVICE_REJECT_SCOPE plus native-owner lifetime TX_WINDOW_SCOPE.
HEAD955ed957 and original foreign .gitignore/20 iso_probe files were inspected;
no applicable AGENTS or active hardware/build process was found. No retry of the
parent-only experiment. Scope remains active M0–M5/high-format/low-latency/AUTO.

Current actual source resets timing.reject_stage[4],reject_code[14],receipt
assigned/entry_late/clock_late at each source_start. Existing STOP getter checks
Host/context, same source generation, paused+quiet native TX, archived RX epochs
and resource capacity, then copies totals into cycles[index].native_stop before
next START. Extend that SAME value snapshot by88B, two retained cycles (+176B
payload before actual SDK alignment accounting). No new queue, native resource,
per-SDU counter, clock read or fast-path statement. Same existing timestamp.

CYCLE_TX_REJECT v1 contains index,parent,source generation,valid,attempt/accept/
reject totals, four stage marginals, fourteen result-code marginals and three
receipt counters. SDK manifest explicitly selects pcm_cycle_tx_reject_version1
for timed/BODY restart builds; old missing0 evidence must replay identically.
Same retained terminal output as CYCLE_TRANSPORT, not per-frame/ISR output or
active STOP/START UART. Protocol/PCM/credit/geometry/cache/r1/2ms unchanged.
Snapshot alias to channel/owner is rejected without mutation. Consistency is
computed only at retirement with u64 sums; an invalid snapshot records valid0
while the original successful STOP/result/resources remain untouched. Do not
invent a failure or free a resource just because telemetry is inconsistent.

Stage and code counters are MARGINALS. When multiple result codes occur, their
cross-product/per-SDU cause is unknown; do not assign every SELECT to EXPIRED.
CLOCK_SAMPLE is the existing acquisition-budget class, not SDU expiry/air loss.
Assigned includes valid interval assignment even if entry or clock processing
misses its immutable cutoff. These counters do not replace native owner-lifetime
window guards or per-frame zero attribution. Exact existing BODY parser rejects
missing/invalid new rows for v1; v0 rows stay absent and original quality remains.

Validation before new SDK/hardware: actual C STOP getter models cover both
roles/two generations, copied marginals, consistent and inconsistent counts,
receipt bounds, stale/IRQ guards and channel/owner alias zero side effects.
1631/1631 ASan+UBSan/default-LSan host cases pass (7.19s simulation, not hardware
hour/day). Initial restricted LSan ptrace error is retained; same target then
passes outside sandbox without disabling checks.93 related Python tests passed
before final typed-variant tightening; rerun receipt follows. No hardware or new
SDK result yet. Existing A/FAIL/normal-watch raw data and seals remain unchanged.

2026-11-23 — e83aa011 SDK frozen for bounded role-swapped verification
------------------------------------------------------------------
Both exact A-argument SDK builds pass (node1 89.38s,node2 95.63s), plus existing
166 JSON build/audit outputs per candidate and full build-manifest SHA checks.
No claim that audit-file count is hardware coverage. Code/ABI/source identities:
cycle-reject-20261123-r1/SDK-final-ELF.json,archive-identity.json,stack-node*/audit.json.
Controller and Host archive member payloads are byte-identical to A; container
hashes alone were not used. Original301/3054MiB backup files still match their
recorded initial SHA/double-read receipts. No original backup was overwritten.

New signed hashes node1 e4e78c01…ceeb7,node2 08d9e39a…3c01e, sizes1741504/1741632B.
FWPKG independently decoded: RAM loader type0 and ONE application type1 at
0x230000 containing exactly the signed bytes; erase-aligned end0x3da000, below
the existing confirmed application end0x470000.301/305 existing full application
authorization applies; no309/boot/calibration/NV/eFuse write. No hardware yet.

Actual component allocated SRAM inputs169034B, writable162464B (+176B vsA);
selected native SRAM code6542B unchanged, heap arena190000→189824 (-176B).
Cold getter entry48B, report_cycle_time128B; selected OPEN path2912B unchanged.
These are static subaccounts/selected frames, not full RAM, runtime heap, IRQ/ROM
or stack upper bounds. Steady-state data-path C was not changed; additional
copies/consistency sums occur only in the existing quiet STOP snapshot.

Frozen tools/ws63_audio/configs/pcm-cycle-rejections.json: G301/T305 thenG305/T301,
max2 rounds/zero retries, each two nominal3s source streams,40s UART observation.
Same ordinary control_campaign as previous native-prepare A tests, not the prior
special G-only breakpoint startup. No firmware-performance comparison against
that differently armed watch. The goal is complete per-stream reason visibility.
After each run BOTH resource snapshots precede interpretation; selected actual
SRAM function bytes/global8B policy are read back. Reuse original diagnostic
safety review; missing formal metadata/new archive also stops later rounds rather
than raising KeyError or silently accepting partial evidence. Original complete
periodic quality remains FAIL whenever original gates fail. No cache/r1/2ms/
credit/time-slot change; no automatic retry/fault injection. Source runtime is
reported from actual CYCLE_SOURCE, not40s.0 new RF/third-party or M0–M5 claim.

2026-11-23 — two-role STOP archive hardware closeout (original quality FAIL)
-------------------------------------------------------------------------
Source e83aa01118bbb816b6dcbaf8d06a4cd7f7e8b9bb; frozen plan10dfce26bbf156961775e0c39c9d85767c06341d,
configs/pcm-cycle-rejections.json. Executed G301/T305 then G305/T301,2/2 planned
rounds,zero hardware retries,each two nominal3s source streams.40s is UART
observation only. Exact same BODY3/320B/10ms/cache60ms/r1/local2ms/credit2/MCS11/
PHY/geometry/STOP/source policies as frozen. Submit-SRAM remains OFF. No309,
E310,logic-analyzer or ES8311 action; RF/CRC/unique TX-RF-RX joins0. The existing
source C datapath was not optimized or reclassified by this cold-snapshot change.

All8 CYCLE_TX_REJECT v1 rows pass strict owner/count checks and match original
CYCLE_TRANSPORT. Existing stream counters are archived at quiet STOP before
next START; no per-frame printing/ISR app logic. Row totals (microseconds span
is local first-to-last generation,not observation duration or end-to-end time):

|round/role/board|stream|source span us|attempts|accepted|rejected|clock|select|publish|entry late|clock late|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1 T305|1|2990166|300|190|110|3|82|25|55|27|
|1 T305|2|2989972|300|230|70|2|50|18|35|15|
|1 G301|1|3030770|303|172|131|0|52|79|22|30|
|1 G301|2|3030742|304|140|164|0|47|117|14|33|
|2 T301|1|2990030|300|118|182|5|132|45|103|29|
|2 T301|2|2989743|300|117|183|4|135|44|96|39|
|2 G305|1|3050511|305|213|92|0|45|47|18|27|
|2 G305|2|3031365|304|239|65|0|21|44|4|17|

2416 attempts=1419 accepted+997 rejected. Rejection stages14 clock+564 select+
419 publish (group0); result codes983 EXPIRED+14 CLOCK_SAMPLE,other codes0.
564 select equals347 receipt-entry-late+217 clock-processing-late IN THIS RUN.
These are independent stage/code marginals,not a general cross-product or
per-SDU causal record. entry_late means adapter receipt.after_us exceeded the
immutable collection cutoff; it does not prove PCM generation itself was late.
clock_late means receipt was within cutoff but the later observed task time was
not; elapsed includes IRQ/preemption,not pureCPU. CLOCK_SAMPLE is local clock
acquisition-budget rejection,not SDU/air expiry.419 publication rejects still
need native-owner substage/selected observations,not an air-timeout label.

Public TX outcomes2416=1419 UNCONFIRMED+983 EXPIRED+14 FAILED. All1419 native
accepted buffers were programmed,returned,collected; per-owner final credit2,
queued/inflight/done0. Safe retirement is not air success or remote delivery.
Formal RX1330=consumed1317+13 local STOP-cancelled delivered tails; zeros1038,
content/duplicate/ISR-app errors0.32 retained callback CRCs independently
regenerated and matched; finite samples supplement original runtime checks,
not full-payload RF/MIC proof. Original frozen periodic observer replay is
identical FAIL in BOTH rounds. No quality/performance improvement claimed.

Same-parent/child native lifetime count ledger:1419 peer native TX→1414 RX
offered(UNKNOWN5)→1408 copies(blocked6)→after service-stopped5→1403 periodic
attempts→1350 admitted(Host-push-late44+push-other UNKNOWN9)→1330 formal
(Host-dispatch-late20). Native error descriptors5 are not proven same-frame
matches to UNKNOWN5. Do not add TX rejection to remote zeros or close per-zero
attribution from count equality. STOP13 are neither air loss nor consumption.
All2540 native events NORMAL,LATE/SKIP/CANCEL0 in this finite pair; historical
LATE/CANCEL/old generation2 RX0 and natural parent reason28 remain open.

Postflight each round: both coherent13-resource snapshots quiet/CPU resumed,
crypto worker allocated/deleted/freed1,pending/fault0. Selected12 SRAM functions
6542B match actual ELF bytes at all4 endpoints; policy8B06140a0105ffffff unchanged.
AP1 readonly(no halt/reset/write) whole[0x230000,0x3da000) readback matches signed
candidate+erased padding at all4 endpoints; CPUs running. Final installed:
T301/node1 e4e78c0128cb2502c9bf8335b4f086824695db712e4bfbf93ca121639e4ceeb7;
G305/node2 08d9e39a649e997993b3e6e5f04ad62e7483672ce657a59a9fedb6bce793c01e.
Retain as authorized. Host peaks3748/3912/3764/3912 of8192B,overflow0; finite
observed peaks,not exhaustive stack bounds. Last-stream job3ms exceeded
287/300,259/304,292/300,192/304; wall max10300/6104/10336/6455us includes
post-publish work/IRQ/preemption. Not all TX rejection is caused by job overrun.

Transparent tooling failure: round1 child runtime wrote metadata into the same
receipt that parent run() later overwrote with its stale dict. Original driver
exit2/review-01.json false actual_SRAM_code are PRESERVED,as are raw successful
reads. Independent read-only reconstruction rechecks actual code,policy,whole
Flash,process exit and CPU logs; same unmodified gate then passes in
review-01-reconstructed.json. No device action/retry,quality waiver or hiding
FAIL. Parent helper reloaded child receipt before finishing round2; round2
normal driver/review exit0. Recovery record links original SHA and raw inputs.

Validation:1631 full actual-C ASan/UBSan/default-LSan cases pass; initial restricted
LSan ptrace failure and authorized exact rerun retained.165 related Python
cases pass,including generic timed readers' typed schema propagation. Two SDK
builds/actual archive member identity/stack-static audits are separate evidence,
not hardware acceptance. New Python-only consumer changes after source freeze
do not change either burned image. Old legacy0 results retain exact semantics.
Old parent-watch74,parent-asymmetry76,submit-SRAM4942 seal entries reverified
unchanged. Raw evidence root:artifacts/ws63-audio/cycle-reject-20261123-r1 plus
control-cycle-reject-{01-g301,02-g305}-20261123-r1,build-cycle-reject-node{1,2}-20261123-r1,
and four flash-cycle-reject receipts. hardware-summary.json,stage-ledger.json,
cycle-rejection-ledger.json,source scripts/test logs/readbacks carry identities.

Read-only reproduction (write derived output elsewhere,not sealed originals):
  PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_restart_evidence test_body_restart_evidence test_periodic_body_capture test_periodic_body_evidence test_periodic_native_snapshot test_host_failure_evidence test_zero_trace_evidence test_parameter_evidence test_stop_tail_evidence
  PYTHONPATH=tools/ws63_audio python3 -c 'import json;from pathlib import Path;from service_timing_evidence import periodic_body_capture;print(json.dumps(periodic_body_capture(Path("artifacts/ws63-audio/control-cycle-reject-01-g301-20261123-r1")),indent=2))'
  python3 tools/ws63_audio/native_prepare_evidence.py artifacts/ws63-audio/build-cycle-reject-node1-20261123-r1 artifacts/ws63-audio/cycle-reject-20261123-r1/runtime-code-02/23121301.bin
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/cycle-reject-20261123-r1/seal/input-sha256.json
Original command arrays/selected UART hashes/frozen123 observer tools per campaign
and derived one-time analysis scripts are archived. Do not rerun device scripts
for read-only verification. Index validates listed integrity,not completeness.

Next: this archive closes the missing per-stream reason scope only. Optimize
measured complete-SDU receipt→clock/selection→publication before the unchanged
cutoff,with existing source/Host scheduling and native guard contracts. Do not
repeat withdrawn projection-dedup/big-IRQ/copy-first or unpromoted submit-SRAM
experiments,cache live parent/security/resource state,or widen windows. Timing/
RF standard encapsulation/same-packet identity,MIC/security recovery,per-zero
causes,ordinary SLE,high-format low-latency/AUTO and M0–M5 long tests remain
ACTIVE and incomplete; zero future rounds appended to this closed campaign.

2026-11-23 — isolated compiler scheduling candidate after complete reject scopes
-------------------------------------------------------------------------------
Previous3460c88d is PROGRESS: per-stream telemetry implemented/built/actually tested
both roles; original quality FAIL. No active hardware/build on entry,foreign
.gitignore and20 iso_probe files untouched,no applicable AGENTS. No new OpenSpec
change; existing M0–M5/high-format low-latency/AUTO scope and priorities retained.

Do not repeat already failed/inconclusive diagnostic deferral,projection/wire
rewrite,big-IRQ or submit-SRAM comparisons. Latest exact source still uses SDK
-Os on immutable collection and task submit calculations. Conditional candidate
--pcm-submit-o2 changes ONLY GCC optimization attribute of these three existing
functions:ws63_service_timing_submit,audio_iob_collect_at_origin,
audio_iob_collect_assign_received_origin. No section relocation,algorithm,guard,
copy/owner/callback order,clock read,deadline/cutoff,window/cache/r1/local2ms,
credit,PCM/BODY/MIC/PHY or public capability change. DefaultOFF; no new runtime
owner/queue/task. Supported only in existing periodic PSK4M retained BODY with
prepare SRAM and original submit Flash placement. Not a new advertised mode.

Pinned SDK GCC compile_commands.json independently replayed to isolated objects
under artifacts/ws63-audio/submit-o2-20261123-r1 (commands,source copies,objdump,
symbols and -fstack-usage saved). Proposed optimize(O2) attribute vs original:
 timing_submit code1496→1998B,entry224→224B;
 collect_at_origin422→550B,entry256→240B;
 assign_received_origin326→394B,entry240→240B.
This is compiler/object evidence only: larger code and unchanged/reduced selected
frames do NOT prove faster execution or a full stack/WCET bound. No inlining or
source-check removal was prescribed. Final linked actual functions and dynamic
hardware effects must still be checked before any promotion.

Manifest pcm_submit_o2_version typed0/1 is copied through the existing transport
revision owner and must match between peer candidates; missing0 retains original
profile/output. Unsupported compiler hard-fails when selected; host Clang uses
defaultOFF,so its sanitizer result cannot prove vendor O2 code behavior. Pair/type/
placement exclusion and pre-SDK bad selectors covered by96 related Python tests.
Existing complete-C sanitizer rebuild/retest in progress; no new SDK or hardware
result at this source milestone. Further two-role fixed A/B comparison requires
frozen exact images,original guards and postflight retirement; no quality waiver
or retry upon known failure. Baseline A may reuse exactly the verified e83 images,
not rebuild unrelated firmware or use a different source-ownership strategy.
Source-milestone completion: full default-path actual-C1631/1631 ASan/UBSan/
default-LSan pass (48.89s,not hardware source runtime),96 related tools pass.
Pinned compiler's isolated O2 objects compiled without errors. This closes only
source/selector preparation; vendor O2 machine behavior/stack/runtime quality
must come from new linked SDK/hardware evidence,not host Clang's default path.

492fdd93 B SDKs pass (91.42/90.03s) with original linked checks plus strict
paired revision. Actual Controller/Host ar member payloads equal e83 A; raw
archive container hashes may differ. Original4MiB backups and double-read
receipts rechecked; app-only FWPKG sections independently decoded. Both B
signed images1742144/1742272B; common readback/write-aligned end0x3da000 inside
existing app authorization,not a boot/NV/calibration/eFuse write. Static SRAM
169034/writable162464B,heap189824B,selected prepare SRAM6542B and OPEN2912B equal
A. Three linked selected frames224/240/240B; not full stack/IRQ/dynamic bound.

Frozen configs/pcm-submit-o2.json selects fixed ABBA four rounds,zero retries:
A G301/T305,B same,B G305/T301,A same. Same two nominal3s sources/40s UART
observation,then BOTH resource snapshots,actual selected SRAM/policy and whole
[0x230000,0x3da000) readonly readback before same original diagnostic safety
gate. Missingformal/new archive evidence also stops; no parser KeyError waiver.
Preflight both old e83 media owners quiet and CPU resumed. This closes hardware
readiness only; no new B media result yet. No change to source timing/algorithm
or original quality verdict,and no automatically appended rounds on failure.

2026-11-23 — fixed compiler ABBA complete; no consistent directional benefit
-------------------------------------------------------------------------
Source492fdd93/freezee1993a5b.4/4 rounds actually executed,zero retries/unrun,
ordinary app-only UART flash+nRESET then40s observation and postflight readbacks.
All25 original diagnostic safety checks per round true; all FOUR complete
periodic quality reports remain FAIL and frozen123-tool JSON replay is identical.
This is not full quality/latency/STOP coverage or certification acceptance.

|round/arm/role-board|attempts|native accepted|clock/select/publish rejected|formal RX|sink|STOP tail cancel|zero|actual source first-last spans us|
|---|---:|---:|---|---:|---:|---:|---:|---|
|1 A T305|600|406|4/144/46|300|291|9|298|2988819/2990090|
|1 A G301|608|312|0/91/205|387|387|0|210|3040375/3031281|
|2 B T305|597|253|5/252/87|451|443|8|149|2988538/2988746|
|2 B G301|612|483|0/42/87|238|238|0|326|3040548/3060514|
|3 B T301|599|326|7/207/59|393|384|9|206|2987269/2989925|
|3 B G305|610|409|0/41/160|314|314|0|272|3040257/3039926|
|4 A T301|600|351|3/178/68|331|328|3|262|2988383/2988744|
|4 A G305|613|361|0/115/137|332|332|0|266|3059942/3059923|

All16 stopped rejection archives valid and owner-matched. A2421 attempts=
1430 accepted+991 rejected (7 clock,528 select,456 publish),B2418=1471+947
(12,542,393). Result codes A984 EXPIRED+7 CLOCK_SAMPLE,B935+12; credit/queue/
group/state/security/other rejections0. Select A528=259 receipt-entry+269 clock
processing late; B542=350+192. Exact count scopes only; not per-SDU/air/zero
causes. CLOCK_SAMPLE remains local sampling budget,not SDU/air timeout.

A1350 formal=1338 consumed+12 STOP-tail cancels,zero1036; B1396=1379+17,
zero953. Same G301/T305 pair aggregate A687/B689,reverse A663/B707; per-direction
T305 RX300→451 while G301387→238,T301331→393 while G305332→314. Local TX acceptance
also shifts between directions. No consistent directional improvement,finite
n=1 per arm/role,slightly different actual source counts/windows and scheduler/
RF environment; combined totals or reduced publish count cannot prove a causal
fix,99.9% delivery,WCET,or sustained supply. DEFAULT OFF/unpromoted,retained
only to reproduce this comparison; do not add O3/SRAM placement variants to
continue the same micro-optimization. Existing source phase recomputes1625us
in all captured final windows; declared model is still conditional/unverified.

Public total4839=2901 safe native retirements/UNCONFIRMED+1919 EXPIRED+19 FAILED.
All accepted native buffers programmed/returned/collected,credit2 each owner,
queued/inflight/done0. Formal total2746=consumed2717+29 local STOP-cancelled
already-delivered tails; zero1989. Runtime content/duplicate/ISR-app errors0,
64 retained formal callback CRCs independently regenerated/matched. These are
bounded formal samples,not RF/MIC verification or a complete independent dump.

Same-owner lifetime RX partition:2901 native TX→2893 offered(UNKNOWN8)→2877
copies(blocked16)→2865 periodic attempts(service-stopped12)→2787 admitted
(Host-admission-late68+push-other UNKNOWN10)→2746 formal(dispatch-late41).
Native error descriptors10 are not proven one-to-one matches to UNKNOWN8.
No count closure proves which of1989 zero decisions belongs to which event;
STOP29 do not count as air loss or successful consumption. Existing per-zero,
old generation2 RX0,natural parent reason28 and other failures remain open.

All5100 native events NORMAL,LATE/SKIP/CANCEL0 here; not closure of historical
anomalies. All8 coherent13-resource snapshots quiet and CPUs resumed,worker
allocated/deleted/freed1,pending/fault0.8 actual selected SRAM/function/policy
and whole[0x230000,0x3da000) readonly(no halt/reset/write) readbacks match exact
ELF/signed bytes+erased padding. Global policy06140a0105ffffff unchanged. Last
A installed/retained T301 node1 e4e78c01…ceeb7,G305 node2 08d9e39a…3c01e;
no309/E310/logic-analyzer/ES8311 operation,RF/CRC/unique TX-RF-RX joins0.
Host peaks3608..3912/8192B,overflow0. Last-stream job3ms overrun remains common;
finite wall maxima A6542..10266us,B5271..13388us include post-TX RX/sink,
IRQ/preemption and probes; do not attribute all TX rejections to those maxima.

Linked actual sized Flash code,not just isolated objects:A1440/394/310B,
B1882/530/370B for timing_submit/collect_at/assign_received respectively.
Original SRAM/heap/OPEN budget unchanged; new B signed image growth640B.
No submitted length/header/address/ownership/deadline/credit/PHY change.
Two B SDK builds pass,96 selected Python and full1631 default-path Clang
ASan/UBSan/default-LSan pass. Host Clang does NOT execute selected GCC O2;
actual B execution evidence is two hardware roles above,not a software claim.

Evidence:submit-o2-20261123-r1/{matrix-plan,SDK-final-ELF,selected-optimization-functions,
hardware-summary,finite-comparison,stage-ledger}.json; all4 round/flash/control
receipts,original UART/selected SHA/frozen observers,readbacks and exact source/
compile argv remain. Canonical per-board cycles and rejection keys include round,
serial,parent/source generation; ticket/local epochs are not global air identity.
Read-only reproduction follows saved hardware-review-driver.py/comparison-driver.py
(use a NEW output directory,original xb outputs must not be overwritten),or:
  PYTHONPATH=tools/ws63_audio python3 -c 'import json;from pathlib import Path;from service_timing_evidence import periodic_body_capture;print(json.dumps(periodic_body_capture(Path("artifacts/ws63-audio/control-submit-o2-02-g301-20261123-r1")),indent=2))'
  python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/submit-o2-20261123-r1/seal/input-sha256.json
Do not execute archived flash/round drivers for read-only reproduction.

Evidence-version correction:prior cycle-reject index3031 mixed immutable raw
artifacts with488 live tracked source paths. New492 changes6 listed source files,
so the pre-closeout current-tree check properly reports6 mismatches (8 after
this result updates execution/status documents); original raw
artifacts/index are unchanged,not replaced to hide failure. Read-only reconstruction
from exact result commit3460c88dca111bfafa7bf4d81e049287c5566827 plus original artifact
paths independently matches3031/3031. Both current-tree failure and committed-view
success retained with explicit provenance under prior-cycle-reject-*; not an
acceptance waiver. New seal uses copied source-inputs in artifacts,not mutable
live source paths,to avoid this ambiguity in future source revisions.

Next actual boundary:source wake/generation→Host receipt and pre-publication
blocking/interrupt waiting dominate unresolved work. Reuse current bounded job,
receipt,IRQ/task and source-phase records to identify and reduce specific waits;
do not cache live parent/security/resources or change cache/r1/local2ms/credit/
wireless slots. O2 does not solve this. High-format low-latency/AUTO,standard RF
encapsulation/same-packet join,security/recovery,ordinary SLE,full STOP/restart,
per-zero attribution,third-party and all M0–M5 long tests stay ACTIVE/incomplete.

2026-11-23 — compose checked RX with the current serialized source handoff
-------------------------------------------------------------------------
Previous68f7f129 is PROGRESS: exact compiler ABBA4/4,negative/mixed directional
result retained and O2 OFF. Current status inspected: no active device/build
owner,no applicable AGENTS; original .gitignore/20 iso_probe files untouched.
Do not repeat compiler,priority,phase/window/cache/credit experiments.

Evidence audit found an integration boundary rather than a new EM-bus theory:
current e83 A still has pcm_rx_checked_copy_version0 and the volatile byte loop.
Existing c7a07086 checked RX was exercised in8 separate hardware rounds,but the
later single-factor source_handoff and BODY MEDIA build selectors explicitly
exclude RX-copy. These are adapter experiment exclusions,not a demonstrated
hardware prohibition. Original checked-copy4838 flat-index inputs reverified
4838/4838 through a read-only schema wrapper; original index/logs not changed.
That old test did NOT directly measure individual copy latency or prove causal
speed gains. Reuse the verified synchronous ROM10aeb4 boundary,not a new guessed
word/MMIO copy or copied Hi3322 private offsets.

No new flag or sender/queue/task. Existing --pcm-rx-checked-copy together with
source handoff now selects explicit private pcm_rx_handoff_copy_version1 ONLY
for the existing retained MEDIA relay. Both peers must match; missing0 retains
old exclusions and serialized profile output. CMake also requires all4 actual
flags before exempting this ONE exclusion. Crypto identity-cache and all other
original checks/restrictions remain. Runtime handoff ledger stays version1:
its algorithm/owner did not change. This does not advertise a PCM/radio mode.

Actual data code unchanged: validate owned RXPD/status/length/EM and queue space
→ synchronous checked copy into existing aligned fixed payload slot
→ publish complete queue record→release original PD→bounded existing event
→ owning Host native FIFO→standard BODY/reassembly/periodic→formal callback/sink.
The private _Alignas(4) RX type selection must be uniform across component C;
actual SDK size/layout/ROM call edges remain required. Preserve TX align4/EM
source overlap/MIC/capacity/original-address restoration and safe retirement.
No PCM bytes/header/length/r1/cache/2ms/credit/PHY/source-phase change.

New actual-C composition links production native_iob.c AND native_work.c. It
feeds checked RX while producer exclusively owns the pending slot,and while
Host is still holding the same callback; notifications cannot recursively
consume the copy. Tests old-publication cancellation,partial-copy failure with
no publication,single PD release,paused queued-copy cancellation and retirement.
Native callback is deliberately labelled NATIVE,not formal PCM success. Kernel,
Controller/EM/clock/ROM memcpy are boundary fixtures. Existing retained_checked
actual-native→service→formal PCM/sink models separately cover the upper path.
Full1632/1632 Clang ASan/UBSan/default-LSan pass (47.11s,not hardware source time),
80 selected Python policy/negative/legacy tests pass. Bad prior make target,
restricted ccache and fixture macro/callback-signature compile errors retained;
only test setup corrected,production behavior/detection not weakened.

Raw/source/build proof root:artifacts/ws63-audio/rx-handoff-copy-20261123-r1.
Next exact e83 A arguments plus existing --pcm-rx-checked-copy B,SDK/native ROM
copy/handoff ABI/static SRAM/stack and image scope freeze,then fixed ABBA two
roles with original safety gates. Do not pile on further models instead of that
hardware integration. At this source milestone SDK/combination hardware still
unexecuted; old8 checked-copy runs are reference,not proof of new combination.
M0–M5/high-format low-latency/AUTO/RF/security/recovery/SLE/long tests stay ACTIVE.

2026-11-23 — frozen RX/handoff hardware composition (before device execution)
----------------------------------------------------------------------------
Source0250daa4,host1632 sanitizer/80 Python and both SDKs complete. Exact A=e83
images retained; B=0250 same driver argv plus existing --pcm-rx-checked-copy.
B signed node1 9a513866ba3da2128b02d4a1efc0399b8f1c13369d857f5e5a5812e2c1efc286,
node2 838abcefb6b2b0ab0c1c1df1f1d80844c3b8e8c0c12f7820956a0915fe715fba.
No runtime production C algorithm changed: compose the existing checked RX with
current MEDIA/source/Host handoff,explicit private composition1. O2/submit-SRAM OFF.
Controller/Host archive member payloads unchanged (archive timestamps excluded).
Both final ELF selected RX→ROM copy edges and handoff witnesses pass. Node2 actual
compile_commands retained:99 selected C TUs all define RX_CHECKED_COPY1. Node1
component/header snapshots match,node1 final ELF independently audited; do not
invent separately retained node1 command provenance. No new SRAM:component input
169034B,writable162464B,heap arena189824B,prepare code6542B,selected OPEN frames
2912B; subaccounts,not whole RAM/ROM/IRQ/stack peak or WCET guarantees.

configs/pcm-rx-handoff-copy.json freezes A G301/T305→B same→B G305/T301→A same;
4 rounds total,0 retries,two nominal3000ms sources per round,40s UART observation.
Source first-last duration must be read from CYCLE_SOURCE,not equated to40s.
Application only [0x230000,0x3da000),original backups hash/double-read receipts
rechecked;no boot/cal/NV/eFuse. Both preflight resource snapshots quiet/CPU resumed.
Stop on original native/core/map/content/MCS/resource/new-record-integrity gates;
retain original full quality FAIL even where diagnostic continuation is safe.
No threshold/cache/r1/credit/PHY/phase or standard BODY change; no309/E310/LA.
RF/CRC/unique-air join remain0; two WS63 callbacks cannot prove air encapsulation.

Evidence root:rx-handoff-copy-20261123-r1/{matrix-plan,SDK-final-ELF,RX-handoff-ABI,
archive-identity,backup-identity}.json,stack-node{1,2},node2-component-compile-commands,
preflight. Freeze helper completed all image/ABI checks then failed only copying
its own file; original failure/log retained; guarded self-copy r2 exits0 with
same assertions,not a test/result waiver. Read-only reproduction of SDK audits:
  python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/build-rx-handoff-node1-20261123-r1 /tmp/NEW-rx-stack-audit
Archived flash/round drivers mutate/reset301/305;do not invoke for read-only review.
At freeze:NEW combination hardware not yet executed,old8-copy test is reference.
All quality/high-format/low-latency/AUTO/security/recovery/SLE/RF/long gates open.

2026-11-23 — RX/handoff composition: completed fixed hardware ABBA, no promotion
-----------------------------------------------------------------------------
Source0250daa4/freezeae9bbf8b:exact4/4 rounds,0 retries,2x nominal3s sources per
round in BOTH G/T mappings. All16 source first-last generation spans measured
2.988398..3.061215s;40s is observation only,not continuous-source duration.
301/305 application/nRESET only;309/E310/LA/ES8311 not operated. Final retained
A T301/node1 e4e78c01…eeb7,G305/node2 08d9e39a…c01e. No unsafe forced clearing.

This closes ONE integration gap:existing checked RX can coexist with the current
serialized MEDIA source/Host slot under opt-in composition1,with actual native
RX→BODY→periodic→formal PCM/sink evidence in both roles. No new queue/task/API.
RX custody all returned/cancelled/free once,all0 used/borrowed/bindings at end;
8 endpoint resource snapshots quiet,credit2,CPU running. Eight actual SRAM-code,
policy06140a0105ffffff and whole application readbacks match exact candidate plus
erased padding. Selected heap/static SRAM unchanged. Private DWARF records both
712B,payload offset64/capacity643;all476 retained source/header files match nodes.
Node2 actual99 compile TUs uniform,node1 independent final ELF/type proof retained.
These are ABI/ownership/integration facts,not whole ISR/ROM/CPU/WCET bounds.

Original frozen123 observer sources per round all SHA-match;each replay exactly
reproduces its saved control-result.json. All4 original FULL QUALITY FAIL retained.
64 bounded formal-callback sample CRCs independently computed from the existing
source generator and match;not64 unique air-packet joins or full payload capture.
All formal content/duplicate/ISR application callback counters0. No TX result or
periodic/STOP quality gate is relaxed. Same counter semantics as old runs.

arm                                      A byte loop     B existing checked copy
backend attempts/accepted/rejected        2423/1383/1040 2420/1380/1040
reject stage clock/select/publication       10/566/464       7/536/497
reject code EXPIRED/CLOCK_SAMPLE           1030/10          1033/7
selection entry-already-late/later-clock     315/251         310/226
formal PCM / sink / STOP tail cancel       1316/1299/17     1324/1313/11
sink zero-fill                            1024             1037
Host finite peak bytes                    3912             4116

Direction counters matter:T305 A335→B336,G301330→338;T301414→279,G305237→371.
Opposite large changes in the reversed pair and almost equal backend acceptance
prevent a consistent benefit claim. This is one finite contrast per board/role,
not causal isolation of copy time;no direct per-copy latency measurement. Existing
checked-copy/handoff default remainsOFF/unpromoted. Do not add O3/SRAM/phase/window/
priority variants or call the aggregate+8 a fix for source supply or PCM quality.

Across all4:4843 public accepted=2763 safely retired UNCONFIRMED+2063 software
EXPIRED+17 FAILED;0 confirmed air-success. Credit returned after safe retirement,
not after successful air outcome. Formal2640=sink2612+STOP-tail-cancel28;zero2061.
END legacy tx_error includes UNCONFIRMED,not4843 air failures. RX stage accounting:
2763 peer native-programmed→2747 offered (UNKNOWN16)→2733 fixed-pool copies
(blocked14)→2717 active service push attempts (STOP16)→2658 admitted (55 Host late+4
other UNKNOWN rejected)→2640 formal (18 Host dispatch-late). Service/post-push
unclassified residual0. These are dimensional lifetime totals,not same-SDU proof.
26 native error descriptors are NOT paired to those16 UNKNOWN gaps or2061 zeros;
raw status meanings/air loss/MIC/CRC cause not invented. Keep per-zero work open.

Native fences:5110 NORMAL,0 LATE/SKIP/CANCEL;finite source/IRQ/task/phase records
and all original
start/STOP/restart/update policies remain in hardware-summary/finite-comparison/
stage-ledger. Normal-event observation does not mean RX descriptors are error-free
or close historical LATE/second-generation failures. Host peaks<7KiB/8KiB satisfy
current engineering margin only;no complete exception/security/ROM upper bound.
Freeze label PHY/MCS11 denotes existing local descriptor encoding,not independent
RF modulation proof. RF/CRC/unique-TX-RF-RX joins0,no E2E calibration/latency proof.

Evidence root:artifacts/ws63-audio/rx-handoff-copy-20261123-r1. Read-only reproduce:
  PYTHONPATH=tools/ws63_audio python3 -c 'import json;from pathlib import Path;from service_timing_evidence import periodic_body_capture;print(json.dumps(periodic_body_capture(Path("artifacts/ws63-audio/control-rx-handoff-02-g301-20261123-r1")),indent=2))'
Independent frozen replays retained original-replay-{01..04}.json;hardware-review-
driver/comparison-driver/stage-ledger-analysis/aggregate-driver retain exact read
commands and assertions. Use NEW output paths for re-execution,not xb originals.
Do not execute archived round/flash drivers for read-only review. Source bytes
are copied into artifacts/source-inputs before seal,not indexed via live paths.
Old4838-copy inputs and previous5875 O2 seal reverified unchanged. New raw firmware,
UART,flash receipts,selected streams,readbacks and source proof kept;no oldFAIL edit.

Next:continue the existing source generation→Host receipt→immutable collection
frontier budget with current bounded source/receipt/IRQ/phase records. Copy-only
composition does not fix1040 backend refusals per arm. Do not enlarge cache/credit,
move r1/2ms or mislabel IRQ/away wall time as pureCPU. High-format/low-latency/AUTO,
standard RF fields/same-packet join,security/recovery/ordinarySLE,full STOP/restart,
per-zero attribution,third-party and all M0–M5 long gates remain ACTIVE/incomplete.

2026-11-23 — complete per-source-stage populations, before hardware execution
-----------------------------------------------------------------------------
Previouse73af53d is PROGRESS,not quality completion. Latest owner/process check
quiet;foreign .gitignore/20 files untouched. Existing evidence has two-stream TX
reason counts but detailed source stages only last-stream first4;neither those
prefixes nor min/max prove which stage dominates ALL jobs. No new compiler,
projection/cache/priority/window/PHY variant or speculative wait-removal selected.

The current retained BODY/relay/post-phase build now automatically records six
exhaustive intervals using ALREADY sampled local TCXO stamps:
0 due→generation entry;1 generation→complete;2 complete→Host entry;
3 Host entry→flush entry;4 flush entry→return;5 flush return→Host exit stamp.
2 includes public-pool copy/producer checkout and native enqueue;it is not pure
queue latency.4 includes task clock/selection/native work and IRQ/preemption.
All are local wall intervals,not CPU or radio causes. No new clock read,PCM
queue/task/storage,application ISR callback or live parent/security/resource
cache. Existing source_host_leave bookkeeping copies only aggregate counters,
sums/extrema/eight bins for each stage. All complete stages sum to the original
job duration. Partial/invalid/saturated remain explicit and cannot fabricate
coverage. The Host exit stamp precedes existing AND added return bookkeeping;
its cost is not subtracted or misreported as a measured zero overhead.

One fixed376B recorder,plus two376B STOP snapshots;sizeof<=384 compile bound.
Actual SDK total SRAM/heap/stack still requires independent audit. Exact source
parent/generation and owning Host are required by the read-only getter;active
marked job returns BUSY,wrong scope/task/ISR fails with unchanged output. Normal
completed STOP saves a copy BEFORE next START can reset that source scope.
Output is only the existing retired CYCLE report:2 CYCLE_SOURCE_BUDGET plus12
CYCLE_SOURCE_PHASE rows. No active-stream logging or media-policy change.

Private pcm_source_distribution_version1 is derived from the existing retained
BODY+relay+post-phase recipe,no new CLI flag. Peers must explicitly match;missing0
retains prior serialized results. Original quality checks remain;new parser also
checks exact two STOP identities,generated/job counts,partial partition,six phase
order,range,bins/extrema/weighted sums,additive job sum and overflow. It reports
complete_population separately,not a latency/99.9% proof or per-refusal/zero cause.

Software evidence:source-distribution-20261123-r1. Actual production work return/
owner test passed;kernel/FSM/clock remain fixtures. It covers failed/partial
samples,old scope,wrong owner/IRQ,unchanged output,saturation and frozen old copy.
Full1633/1633 Clang ASan/UBSan/default-LSan pass,159 related Python tests pass.
Four prior e73 campaigns re-evaluated with current live modules serialize EXACTLY
to their original JSON. Initial helper compared Python tuples with JSON lists;
its raw mismatch report retained,only JSON-normalized comparison corrected.
Initial restricted-ccache and fixture macro/shadow/unsequenced/renamed-main compile
failures retained;no production check/compiler warning disabled. Models/tool
results do not prove runtime cost,PCM quality or hardware capture completeness.

Next:two serial SDK builds,actual sized-function no-clock/output record audit,
stack/static SRAM/archive/app scope freeze;then exactly two hardware rounds
G301/T305 and G305/T301,2x nominal3s source,40s UART observation,0 retries. Same
320B/10ms,BODY3/align4/MIC/EM ownership,60ms/r1/local2ms,credit and PHY parameters;
RX checked copy/submit O2/SRAM remainOFF. New telemetry is diagnostic,not a QoS
optimization. Original full FAILs and all high-format/low-latency/AUTO/RF/security/
recovery/SLE/STOP/third-party/M0–M5 long requirements stay ACTIVE/incomplete.

2026-11-23 — source distribution SDK freeze (no new medium policy)
Both5c4f678d SDKs pass,including actual record/return/getter call witnesses;actual
source_distribution_bin is separately selected by ELF size and verified leaf/no
external or indirect call. No extra record-clock/output call. Both new component
SRAM170178B/RW163608B (+1144,including layout effects),heap188688B (-1136);prepare
SRAM code6542B unchanged,selected OPEN2912B,record128/getter32/bin0 entry bytes.
Not a full RAM/IRQ/ROM stack upper bound. Controller/Host archive MEMBER payloads
match e83 exactly;timestamped archive whole-file hashes recorded separately.
Original double-read backups/flasher hash checked,both preflight resource-only
snapshots quiet/CPU resumed. App-only aligned end remains0x3da000.

Signed node1 2831ab882c6332d8b0914d87ff78aa602304d9cdf7935f000a1461186d7b86d0,
node2 b2d71c1c3747f1e6c805ff413472c858524ea6d7a1fcbdffd47e601b9d272b96.
configs/pcm-source-distribution.json freezes G301/T305 then G305/T301,exact2 rounds,
0 retries,2 nominal3s streams/40s observation each;first original safety or new
integrity failure stops later work. Same e83 CLI arguments,no extra selection flag;
new source distribution metadata1 only (new OFF version fields are semantic0).
RX checked copy and compiler/submit SRAM remainOFF. Real source duration,full
quality results and timing population coverage must be read from these runs.
Old4x e73 quality FAIL/5953 sealed inputs are reference,not this candidate's pass.
One-shot SDK helper self-copy error occurred before any SDK process and was fixed;
original log retained. No device retry or acceptance waiver follows from it.

2026-11-23 — both source populations actually captured, quality still FAIL
-----------------------------------------------------------------------------
5c4f678d/freezebdaab09c completed EXACT two rounds G301/T305 then G305/T301,
0 retries/no additional round. Each endpoint ran2 nominal3s sources;8 actual
first-last generation spans2.985877..3.051676s.40s was only UART observation.
Both original full control/periodic quality FAIL retained. No data/cache/r1/2ms/
credit/PHY/priority/phase/source period changed.301/305 app+nRESET only,no309/E310/
LA/ES8311 operations. Final retained NEW P T301/node1 and G305/node2;use corresponding
build-source-distribution-node1/2 and flash-source-distribution-02 receipts for
future snapshots,not the old e83 addresses. Signed hashes in freeze section above.

All8 STOP source scopes match their source-generation records:2422 generated jobs,
2422 complete,partial/invalid/saturated0. Each of48 phase rows has the full local
scope count,correct bins/extrema/weighted sums and all six sums equal the original
job span. This closes the prior last-stream/first4-only population gap. These are
MARGINAL phase histograms,not joint per-job traces or per-refusal cause matches;
they cannot reconstruct total-job percentiles or first-stream overrun counts.
The existing last-stream SOURCE_JOB overrun/max retains its original scope.

All-job weighted local means (us;NOT pure CPU,calibrated E2E,WCET or promises):
  due→generation entry1135.99; generation102.16; complete→Host entry235.35;
  Host→flush301.95; flush2215.09; flush→Host exit stamp443.18.
Eight scope mean ranges: generation83.2..113.5,complete→Host201.3..329.9,
due→generation entry711.5..1492.6,flush2062.6..2340.0. No subtraction of two
unsynchronized boards. Added bookkeeping follows the last stamp and can perturb
later work;it is NOT magically measured away or a zero-cost observer claim.

The next implementation target is the EXISTING TX flush path and work before
source generation,not the ~0.1ms PCM generator. Flush includes session backend,
pre-TX native ingress,core TX clock/selection/native publication,post-TX BODY RX
and core continuation. Existing SOURCE_FLUSH step0/1 bracket includes pre-TX ingress
AND core TX;do not name that entire interval pure TX CPU or delete ingress on this
basis. Reuse same-ticket native/IRQ/task/receipt records to narrow that critical
path,keeping safe live-state rechecks. Complete→Host average is now explicitly
known only for this finite population;not a future queue-latency guarantee.
Do not add another broad compiler/cache/phase/queue variant or move deadlines.

Original124 frozen observer files per round all hash-match;both independent
replays exactly reproduce original JSON.32 bounded formal callback CRC samples
independently correct. Formal1292=sink1274+local STOP-tail-cancel18,zero1063;
content/duplicate/ISR application counters0.2422 public=1369 safely retired
UNCONFIRMED+1034 software EXPIRED+19 FAILED,not air outcomes. Per-stream stage/code
counters remain separate from these source-stage marginals:2422 attempts=1369
accepted+1053 rejected (clock19/select566/publish468;EXPIRED1034/CLOCK_SAMPLE19).
No retry/retarget or success result replacement. All terminal credit2/native/public pools0,4 endpoint
resource snapshots quiet/CPU running;all4 SRAM function/policy/whole-app readbacks
match. Finite Host peak3988/8192B and2550 NORMAL events retained;no LATE/SKIP/CANCEL
this round does not close prior failures or the12 native RX error descriptors.

RX dimensional balance:1369 peer-programmed→1359 offered(UNKNOWN10)→1351 copies
(blocked8)→1345 active push attempts(STOP6)→1308 admitted(Host late36+UNKNOWN1
rejected)→1292 formal(Host dispatch-late16). Unclassified service/post-push residual0.
The12 error descriptors are not matched to10 UNKNOWN gaps or1063 zero fills;
no per-zero or RF/CRC/MIC cause invented. Formal success is not TX confirmation.
RF/CRC/unique-TX-RF-RX joins0,no calibrated E2E/third-party or long-run evidence.

Raw proofs:source-distribution-20261123-r1/{matrix-plan,SDK-final-ELF,source-populations,
result-summary,stage-ledger,hardware-summary}.json;two full campaigns/four flashes,
selected UART SHA and original observers,all readbacks,source/ABI/stack/build/test
records. Original e73 5953-input seal reverified unchanged. New source inputs are
copied into artifacts before sealing;original logs/index/FAILs are not rewritten.
Read-only replay (new output path):
  PYTHONPATH=tools/ws63_audio python3 -c 'import json;from pathlib import Path;from service_timing_evidence import periodic_body_capture;print(json.dumps(periodic_body_capture(Path("artifacts/ws63-audio/control-source-distribution-01-g301-20261123-r1")),indent=2))'
Use saved population-driver/report-driver with NEW output directories for derived
reports;archived round/flash scripts DO mutate/reset301/305 and are not read-only.
1633 sanitizer models,159 tools,two SDKs and two-role hardware are distinct scopes.
High-format/low-latency/AUTO,standard RF/MCS/same-packet identity,security/recovery,
ordinarySLE,full STOP/long cycles,per-zero attribution,third-party and all M0–M5
requirements remain ACTIVE/incomplete. This stage is evidence progress,not a QoS
fix or permission to reduce the full objective to timing telemetry.

2026-11-23 — same-ticket flush/collection/IRQ join, no new device operation
-----------------------------------------------------------------------------
Entry HEAD afb9a582ba9459fefa27e80e363f0a92413ab28f;no live flash/build/capture/
OpenOCD process found. Only pre-existing .gitignore and20 tools/iso_probe files
were dirty/untracked.301/305/309 application-write authorization is retained;
no device was written/reset/read this stage. Current installed source-distribution
node1 T301/node2 G305 and their above firmware identities remain unchanged.

The prior exhaustive2422-job histograms cannot supply joint traces. The existing
LAST-source first4 SOURCE_FLUSH_SAMPLE/SOURCE_JOB_SAMPLE do carry exact source
post and ticket. source_distribution_evidence.py now explicitly joins these
with the separate accepted/rejected TX prefixes,complete-SDU receipt and original
IRQ/task collector. Parent,source generation,ticket,post,results and monotone
clock boundaries must agree. No adjacent-ticket,slot-number or marginal-maximum
matching. Separate scopes' samples outside this intersection remain listed.
No normal BODY observer output/quality contract or firmware behavior changed.

For each joined source,the additive local wall intervals extend from due through
generation-complete,Host entry,flush/session refresh,complete SDU claim,clock
observation,selection,native reached boundaries,TX return,BODY RX and Host return.
Accepted samples also retain actual clock transaction brackets. Signed remaining
time uses the ORIGINAL selected conditional cutoff,never a fitted/moved target.
This is neither calibrated physical r1 nor a new standard tolerance.
Unmeasured IRQ/task cost remains null. Only the saved MAXIMUM IRQ/task intervals
can be intersected with phases;overlap0 does not prove no other IRQ in that phase.
IRQ and away-task residence can overlap:do not add their totals or label the
remaining wall time pure CPU. Native acceptance is not air success or peer receipt.

Actual reuse:control-source-distribution-01-g301 and-02-g305-20261123-r1 retain
their exact124 frozen observer files each;normal-reader replay serializes exactly
to both original control-result.json,including full quality FAIL. Four endpoint
LAST-source scopes provide16 exact joined jobs:9 native accepted,5
WINDOW_PASSED_BEFORE_NATIVE,2 NOT_SUBMITTED. No source-prefix gap in these16;
the first source and later jobs are NOT covered by this joint evidence.

|round / T board / ticket|claim-after margin to cutoff,us|clock-observed margin,us|selection wall,us|max IRQ overlap in selection,us|max task overlap,us|
|---|---:|---:|---:|---:|---:|
|1 /305 /301|695|479|1049|511|181|
|1 /305 /303|565|353|922|512|174|
|1 /305 /304|589|359|1087|560|166|
|2 /301 /303|579|340|940|513|168|
|2 /301 /304|681|463|910|532|153|

All five have positive claim/clock margins but negative selection margins
(-570,-569,-728,-600,-447us) BEFORE native entry. The recorded maximum outer
IRQ is47,handler0x14d400;its saved interval overlaps the SAME ticket's selection.
This is observed residence,not proof that the handler caused every rejection or
that removing it would fit the later native guard/copy/publication budget.
Task maxima overlap selection153..181us;no additive IRQ+task causality claim.
T305/ticket302 and T301/ticket302 were already late at claim-after by439/590us,
respectively. Their first observed cutoff crossing is within session-refresh
return ->complete-SDU-claim,not native copy. That preceding interval is1101/992us
and includes pre-TX ingress AND core-before-submit;do not call it pure RX/CPU.
The same interval in the other14 samples is209..919us,with IRQ/preemption possible.
No conclusion that every native TX failure has the same mechanism is justified.

Read-only sized ELF inspection resolves0x14d400 to dts_osal_gle_isr (16B),which
loads a callback from0x183924 and calls indirectly. The linked gle_isr body(184B)
contains clock acquisition,ISR-queue dispatch through g_gle_isr_process_tbl and
queue advancement. These are static call/branch witnesses,not the captured PC,
the indirect target read at the failed frame,per-event attribution or a measured
cost for any one callback. Preserve that indirect/ROM boundary. Next concrete
target is the live event/guard work inside IRQ47 and the pre-claim flush interval;
do not repeat O3/projection/cache/large-IRQ/copy-first variants or remove safety
checks based on a wall-time residual. Existing bounded event/clock/prepare stamps
should be reused to distinguish those paths before choosing a minimal change.
No extra permanent precondition is added to protocol/recovery/RF implementation.

Validation:71 Python tests cover existing TX/flush readers plus exact identity,
duplicate/conflicting tickets,source/time-domain mismatch,missing intersections,
unmeasured costs,bad cost windows,changed frozen tools,replay mismatch and refusal
to overwrite output. Two actual campaign replays yield8 joins each. SDK/native
code is unchanged:there was no new SDK build or hardware round;prior1633 models,
two SDKs,two hardware rounds/8 source spans2.985877..3.051676s remain prior evidence,
not newly executed tests. New RF/CRC/unique-air joins0. Original1292 formal/
1274 consumed/18 STOP-tail cancelled/1063 zeros,UNCONFIRMED and UNKNOWN remain as
above. This join closes an evidence gap,not the Host response/QoS problem.

Reproduce into NEW outputs (Python3 plus existing local read-only dependencies):
  PYTHONPATH=tools/ws63_audio:artifacts/ws63-audio/wire-codec-hardware-20261121-r1/external-readonly-deps python3 tools/ws63_audio/source_distribution_evidence.py artifacts/ws63-audio/control-source-distribution-01-g301-20261123-r1 --output artifacts/ws63-audio/NEW-join01.json
Repeat with02-g305. Command checks original frozen hashes and serialized replay;
it has NO device/flash/reset/queue/PCM side effects. Raw derived records/tests/
sized ELF witnesses and retained-input integrity checks are in
artifacts/ws63-audio/source-critical-path-20261123-r1. The original3512-input seal
is preserved. Firmware hashes/build receipts remain in pcm-source-distribution
config and source-distribution SDK-final-ELF.json;source snapshots identify this
analysis implementation separately. Full M0–M5/high-format/low-latency/AUTO,
standard RF identity,security/recovery/SLE,per-zero/STOP and long tests remain
ACTIVE/incomplete. Nothing in this stage promotes an unvalidated capability.

2026-11-23 — pure word validation8/8 hardware is closed,Host budget still open
-----------------------------------------------------------------------------
Source27209004/freez5c513cb4 completed fixed eight A/B roles,0 retries. See
crypto-identity-cache.md for complete counts/guard samples/source duration.
A/B formal2643/2649,sink2613/2623,STOP-tail cancel30/26,zeros2033/2092;all8 original
quality FAIL retained. G formal1346→1111 while T1297→1538:do not call+6 a QoS gain.
G/T guard-prefix medians138→123 and129.5→103.5us(eacharm/role16 samples),not CPU/WCET.
All9670 source jobs complete;A/B whole-job six marginal means sum~4349/4420us,
flush2221/2185us. The rest of the pipeline remains the implementation target.

Readonly source findings rule out a presumed PCM-sized session snapshot copy:
audio_session_observation has only owner fields/two formats,retired() is a state
predicate,and next_receive queries only held timed slots. An empty assembler
does NOT authorize skipping a possibly nonempty native RX FIFO. Existing flush
bracket still combines ingress and core-before-submit;isolate that same-job
boundary before changing order or removing live guards. No source/cache/r1/2ms/
credit/radio/priority change followed this batch. No extra compiler/cache variant.

Final installed A G301/node2,T305/node1;usebuild-source-distribution ELF and
flash-syncword-validation-08 metadata. New source keeps equivalent bounded
validation,not a claimed quality-passed firmware. All16 terminals/actual full-app
readbacks pass;128 bounded callback CRCs match,RF/air joins0. Derivative stage
recipe's cancelled-subset mistake was corrected using UNCHANGED official custody
reader,original failure/logs retained;no production/verdict/statistic waiver.
Raw syncword-validation-20261123-r1/comparison.json and referenced evidence are
the authoritative finite scope;overall high-format/low-latency/AUTO and M0–M5
remain ACTIVE/incomplete.

## 2026-11-23：复用 core 已有入口时钟，细分收件前等待

接续 e4ba147e 的固定八轮原始 FAIL，不再次改变同步字算法、优先级、投影、缓存、
r1、2ms 门槛、credit 或无线时隙。此前 backend-return→TX-return 混合了 guarded
pre-TX ingress、core 入门、watchdog/control、TX 与抢占；不能把它全称为 RX 或 CPU。
`audio_session_observation` 只是标量与两个格式，并无 PCM 大数组；`channel_retired()`
是状态谓词，并不排空资源；assembler BUSY 也不能证明 native RX FIFO 为空。

现有 `audio_backend_poll_tx()` 在 guard 之后、watchdog 之前读取 `now(c)`，在其唯一
入口写入 `c->poll_time`。polling 排斥同任务回调递归 poll；ISR 不运行应用 poll。
实际 core 测试验证：TX/完成回调推进时钟和尝试递归，不会覆盖该入口值；失败调用
保留旧值，不能当成新入口。platform 在 TX-only 返回后、任何 BODY/full poll 前，
把已有值交给唯一 source owner；未新增 TCXO 读钟、core ABI、队列、媒体决策或唤醒。

新增私有 `pcm_source_core_entry_version=1`，仅在已有 retained relay/post-phase、
pre-TX ingress 与 TX-only 配置同时选中时派生。每 scope 固定224B：两个阶段的全量
sum/max 与首4条同 parent/source-generation/index/ticket/post 的三时刻记录。
当前点16B；STOP 原有 cycles 各保存224B加结果，源码有静态容量断言。不是 PCM 池。
首次 STOP 归档后才允许下一 scope 重置；旧/错 owner、ISR、重复点不覆盖正确点。
无 hook、TX 错误、错误时钟、溢出分别 partial/invalid/saturated，缺证不得判完整。

- backend-return→core-first-clock：包括 pre-TX ingress、调用设置与 core guard。
- core-first-clock→TX-return：包括 watchdog、control、TX 与本次小记录的墙钟开销。
- 全部是同板本地墙钟，包含 IRQ/抢占；不是纯 RX、纯 CPU、IRQ 归因或最坏界。
- `CYCLE_CORE_ENTRY/PREFIX` 只在现有退休后输出，extra_clocks=0；前4之外明确未逐条留存。
- 原 SOURCE_FLUSH ABI、3个读钟、原判据和全部历史 FAIL 保留。新计数不能把旁路观察
  当正式交付；新 schema 严格核对两端版本、两 STOP scope、人数/顺序/时钟/容量。

软件验证：1635/1635 Clang ASan/UBSan/默认 LSan；实际 core 与实际 work C 所有权
测试分开，时钟/FSM 是夹具，不是空口/调度峰值证明。最初沙箱 ccache/LSan 拒绝、
新增夹具未排序 index 修改的编译错误及两次错误 Python 模块名均保留在
`artifacts/ws63-audio/source-core-entry-20261123-r1/`，已纠正后通过，没有禁用检测。
132项相关 Python 工具测试通过。工具复用 source_distribution_evidence、normal BODY reader 与原逐包审计；版本0保持
原结果结构。SDK、实际指令 witness、两板结果待本小提交后的候选冻结，不能提前写通过。

复现（只测主机，不操作设备）：
```
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-native-prep-sram-clang
cmake --build /tmp/ws63-native-prep-sram-clang -j8
ctest --test-dir /tmp/ws63-native-prep-sram-clang --output-on-failure -j8
PYTHONPATH=tools/ws63_audio python3 -m unittest test_source_distribution_evidence test_body_restart_evidence test_source_flush_evidence test_periodic_body_capture test_periodic_body_policy
```
M0～M5、高格式低时延、AUTO、安全/恢复/SLE/长测仍未完成。不以该观测短测替代它们。

候选冻结（软件 fb196c4888cd00715a8f38b11d6bbe566a934e3a）：两 SDK 成功，新增
5个 sized FUNC 的 return/record/getter/平台调用 witness 全通过；是选定调用证据，
不是全 CFG、IRQ 或 WCET。两端476份 C/H 与该提交逐字节一致，原厂 Host/Controller
archive 每个成员 payload 与上一候选相同。两角色 SRAM输入170882/RW164312B，
比上次+704B（当前224+点16+两个STOP归档各232），heap arena187984B，
prepare SRAM6542B及选定OPEN路径2912B不变。不是完整内存/异常栈上界。
node1 signed SHA256 `1a1e463b68ed891e33d114f7b12103dc3588d9f577c77ba6efb8615d0ca5126b`，1744512B。
node2 signed SHA256 `ddbf01189813ae1f1d2d28904d00c0c6f5ba0a02be0023a948520f4bb4dfe531`，1744640B。

固定实板计划见已入Git的 `tools/ws63_audio/configs/pcm-source-core-entry.json`：
G301/T305、G305/T301各1轮；每轮两段名义3s源，40s仅UART观察，零retry。
沿用同一正式BODY与安全/内容/图/资源门槛，新增core入口两scope完整性检查。
应用范围[0x230000,0x3da000)，保留原始双读备份；301/305在机原A资源静止、CPU运行
已读回确认。没有第3板、E310、LA或外设操作。本批是观测定位，不是与在机原A
的因果性能A/B（原A还缺已保留的等价syncword数学改动）。软件/SDK通过不等于硬件通过。

### 固定两角色实板结果（冻结 da78d14c，软件 fb196c48）

两轮均完成：G301/T305、G305/T301，各两段名义3s源/40s仅UART观察/0 retry；
8个端点流实际 first→last 为 **2.987438–3.049961s**。两原始总体均 **FAIL**。
原124份观测工具逐轮哈希核验、原观察器独立重放与保存JSON完全相同；新检查没有
删除旧门槛。正常协商、安装/读回、两代标准 BODY→周期→正式回调、STOP/保留通道
再次 START/最终 RELEASE 与本批安全门槛通过，不等于质量/所有覆盖通过。
G305末轮无可排空尾帧，原 nonempty-tail 覆盖检查仍 FAIL，未伪造覆盖。

| 源作业对应角色 | 作业数 | backend-return→core入口 均值/实测最大(us) | core入口→TX-return 均值/实测最大(us) |
|---|---:|---:|---:|
| G | 1217 | 118.88 / 1504 | 1704.92 / 2961 |
| T | 1191 | 179.47 / 1862 | 1535.43 / 6424 |

2408作业均 complete，partial/invalid/saturated=0，无新增TCXO读钟。两scope/端点
各首4条，共32条时刻记录；其余2376条只有全量累加/最大值，**不是逐帧归因**。
末代16条严格以 parent/source-generation/source-index/ticket/post 对上原
SOURCE_FLUSH、receipt、TX前沿、原cutoff/IRQ窗口；backend与TX-return两边一致，
再拆 core入口→claim-before/claim/claim-after→TX-return，区间和闭合。
记录在 `core-entry-analysis.json`，不按相近时间匹配。

结论限于本批：这个子区间约89.5–93.5%的累加墙钟在core入口之后，不能继续把
整段TX等待称为pre-TX ingress或RX大对象复制；现有core TX本来也直接借用固定池，
不存在该处PCM栈副本。下一步依据已关联帧追core/backend内收件前后与IRQ/抢占，
保留正常实时安全/会话/父连接/资源核查，不跳过RX或缓存陈旧状态。此轮没有删掉
任何处理；全部包含观测小记录、IRQ/抢占，最大值既非纯CPU也非最坏上界。

计数分账：2408公开接受=1359安全退休UNCONFIRMED+1019软件EXPIRED+30失败；
后30项由原CYCLE_TX_REJECT确认均 CLOCK_SAMPLE，BUSY0。不是空口成功/失败证明。
正式有效1266帧=数字消费1250+STOP取消已交付尾帧16；有用PCM405120B，消费400000B；
补零1085、内容错误0、重复0、ISR应用回调0。32份正式回调样本CRC独立重算一致，
不等于保存了1266份完整载荷或全量RF证据。

接收父生命周期计数：1359 native programmed→1351 RX offered（8 UNKNOWN）→
1343 copied（8 blocked）→1343 service seen→1338 active push（5 STOP）→1290 pushed
（35 Host准入迟拒+13 OTHER/UNKNOWN）→1266正式交付（24派发迟丢）。本批copy取消0。
另14原生错误描述符未逐包对应UNKNOWN/补零，不命名CRC、MIC或flush。该闭合仍非
1085次补零逐帧结案。原始FAIL、原标准/旧判据、STOP取消及UNKNOWN全部保留。

4个端点最终native/公开池/在途资源0、credit2、CPU运行；全部 selected SRAM代码、
06140a0105ffffff 策略与完整应用回读吻合。有限Host水位max3912/8192B，低于7168
工程门槛，不是所有加密/异常栈的上界。当前保留本候选：G305=node2、T301=node1，
未恢复旧A，也未操作309/E310/LA/ES8311。没有RF捕获，CRC解码包/唯一TX-RF-RX关联
均0；校准E2E/抖动未测，不能据同板core延时宣布音频时延通过。

原始证据根：`artifacts/ws63-audio/source-core-entry-20261123-r1/`。包括每轮命令/
固件/flash receipt/selected UART/资源与在机回读，原观察器重放、独立CRC、
`hardware-summary.json`、`stage-ledger.json`、`result-counts.json`、
`core-entry-analysis.json`和SDK/主机日志。派生ledger初次在输出成功后因归档脚本
复制自身 SameFileError退出，保留失败脚本/日志；隔离重放到新文件与原JSON逐字节
一致，见stage-replay-identity.json，没有重跑设备或更改判据。
归档driver为一次性复现配方，不能在原根目录重跑覆盖证据；新实验须新目录及固定
计划。正式读者/构建/烧写/采集仍复用Git内现有工具，命令在各receipt/SDK manifest。

封存2552文件/253769202B，952份C/H副本与软件提交匹配；
证据索引SHA256 `49688d138768c89404aac68719a84093a09c0570e27a26fe6616b5727460f4cb`，全部输入再核验通过。

本项只补齐预算边界和实板证据。交付率、Host迟到、原生错误、TX UNCONFIRMED、
逐补零、标准RF/第三方、安全负面/恢复/SLE、完整AUTO、高格式低时延及长测继续
未完成，M0～M5 goal保持ACTIVE。不得以本批安全门槛通过替代音频质量验收。

## 2026-11-23 接续正常DRAIN：最大IRQ的GLE队列身份软件入口

最新635790f4两角色实板原质量2/2 FAIL保留；正常DRAIN不等于持续供给完成。
复用原CYCLE_CORE_ENTRY及exact critical_path关联，全部2413作业均完整：G1216作业
core后均值1761.95us/实测max3143，T1197均值1539.26/max3726；core前G95.86/T176.27us。
这是同板墙钟、含IRQ/任务等待与观测，不是CPU/WCET。末代first4/端共16精确关联中，
T305/ticket300在生成完成时已过原cutoff564us，不能说它由native复制拖晚；其它
长窗口含IRQ47和任务6。完整现有数据见host-tx-budget-20261123-r2/core-entry-analysis.json。
不重做已撤回project3、wire codec、O3/SRAM、大IRQ、copy-first、诊断后移的无收益矩阵。

现有IRQ collector已知47/ROM dts_osal_gle_isr→RAM gle_isr，但不知道该IRQ处理的
队列头类别。新增默认OFF --pcm-irq-queue，只在当前正常STOP PSK4M/原accepted+
rejected collector/原native frontier启用。复用已有最大outer IRQ时刻和source
parent/generation/ticket，不增TCXO读取/队列/任务/厂商alias，不改PCM/receipt/准入/
缓存/r1/2ms/credit/PHY/时隙/源相位/优先级或Controller分发/清理。

同一outer IRQ进入时只复制一个8B EM头，若该IRQ更新原最大值，在handler返回后
读取同一槽及index；保存当时该类型对应的前后dispatch table指针。严格核head=
EM_BASE+offset、size≤64KiB、capacity与原厂count相同、完整ring范围、对齐及index。
只读数据空间，不触碰pending/clock/control寄存器；type取6bit但实际表只读25槽，
不按63假造64项。原017a gle_isr通过word0 bits30:25索引该表，ready位31由原生
处理后清除；这是本机指令/ABI，不是标准音频头。旧event_source只捕获LATE，继续保留。

队列元数据40B嵌入原IRQ cost记录并随既有prefix借用/退休输出，另一个40B外层scratch，
实际SDK增量待核；没有PCM池/credit增长。非GLE最大值全零；bounds变化只报观察失败，
不改变原IRQ结果。最大值结束时刻仍是原Exit读钟，之后的peek/copy不在该局部括号内，
但包含在完整source job；不能声称零开销或减少CPU。嵌套仍计整个outer时间。

必须保留歧义：只记录头槽，不记录每次dispatch；index是环模值，delta1也不能排除
完整绕圈；entry时可能未ready，handler内等待后才产生；slot可能被硬件重用。前后
字段稳定/指针一致只能提供候选身份，不证明唯一回调或它独占整个IRQ时间，更不是
空口包身份。SERVICE_IRQ_QUEUE在原退休任务输出，ISR无打印/应用逻辑/堆申请。

工具复用原IRQ/MAX/COST身份，独立irq_queue_evidence严格关联kind/slot/owner/ticket/
原最大IRQ时刻；missing/duplicate/guard失败不判证据通过，unknown保持unknown。
新typed paired pcm_irq_queue_version0/1，旧version0没有新tag，不改原quality/FAIL。
实际C3项ASan/UBSan/defaultLSan通过，含原IRQ/拒绝回归及新队列：ready/未ready、
wrap、非法头/容量/越界/中途变更、25项表边界、嵌套非外层、EM不写、无额外读钟。
Controller分发/DMA/时钟/IRQ仍夹具，非MCU。57项工具覆盖精确关联/未知/坏字段/旧版/
CLI先拒绝，SDK与新硬件尚待冻结，不把新观察当优化已生效。

证据host-tx-budget-20261123-r2，必要主机命令在host-driver.py/host-tests.json，
正式工具用法在tools/ws63_audio/README.txt。下一两SDK/真实指令与内存核对后，固定
两角色各一轮/两段名义3s/40s观察/0retry；先不改任何媒体策略。目的为选择有依据
的修复，不能让完整ISR逆向变成RF/正常更新/安全恢复/高格式低时延/AUTO的长期前置。
M0～M5与全部原质量门槛保持ACTIVE。

首node1 SDK已编译/打包，原新审计因编译器产生固定memset拒绝，保留exit1/日志。
实际指令核定为irq_window自有scratch末28B清零，a1=0/a2=28；严格核该const目标
与范围，并只验证无FUNC size的memset具体短路径（28<32，28次字节写后返回），
不假造整个libc函数边界，不放行任意外调。过程中只读审计把常量符号查询误置于
每条指令循环中，确认唯一自有纯审计PID后结束（143）并修正，audit-stop.json记录
原因；非超时就重启、非SDK/设备中断。修正同一原ELF不到1s完成，不重编译node1。
另明确g_gle_isr_process_tbl在此ELF是ROM初始化RAM的NOBITS导出，不能从ELFpadding
取回调。新审计仅核25槽/100B范围和dispatcher实际引用，解析必须另给匹配设备的
真实100B表读回，配合原整段image/CPU状态与命令溯源。callback前后值本身也在IRQ
快照保存；post表不证明过去从未变更，二者冲突不自行放宽。只读二进制解析不是
硬件溯源。60项工具通过；node2 SDK待继续，实际新硬件仍未执行。

补充独立读者严格核原最大IRQ的有效计时范围/原owner/version/errors与completed，
不能用相同但非法的两条时间记录供队列证明；61项工具通过。两SDK编译/最终审计
已完成，node1原拒绝和纠正后读者单列，原exit不重写；冻结及硬件待后继小提交。

候选冻结：C/H均对应00c69cca（生产72b08752），各480份快照匹配；Host/Controller
archive每个成员payload与原ACB候选完全相同。实际两SDK的IRQ Enter/Exit各仍1读钟；
两个peek无读钟，唯一外调仅自有scratch固定28B memset短路径。注册ROM桩16B与
0x183924槽已严格核定；100B表必须实际回读，原ELF不伪造其内容。
静态组件SRAM171946B/RW165376B，比前候选+640B；heap arena186912B（-640），
selected OPEN2912B/prepare SRAM6542B不变。不是全内存/IRQ栈/CPU或最坏时延界。
node1 signed fd90aca2f39387af56820d68b3cf127ca1ea427c0be951d215b13d23568b0497，1746432B。
node2 signed 20827d2e680890a9517107e28d0fe7287377092baa47306093cd6a11abacc0f7，1746496B。
固定configs/pcm-irq-queue.json：G301/T305后G305/T301各1轮，每端两段名义3s，
40s只观察，0retry；应用[230000,3db000)，保留候选。只增加本队列metadata；原PCM/
缓存60/r1/2ms/credit2/无线/源相位及正常DRAIN策略不变，原quality全部保留。原
native/map/core/content/资源安全故障停止后续轮次；新证据不完整同样不宣称通过。
每轮整段image/selected SRAM/policy、真实分发表与注册指针读回后再独立关联；
表的post快照不是过去未变化的证明，冲突保持失败/未知。末次旧候选在CPU running
状态只读100B表有12非零项、注册指针仍有效，说明退休后可以进行该读回，但不能
用旧表替新候选取证。正式工具README给出只读命令；原始recipe副作用见各receipt。
新硬件尚待本冻结提交后执行，不追加下一批模型代替实板；未操作309/E310/LA/外设。

首轮G301/T305已执行，原round-01.json保留runtime-check-failed-no-later-round。
失败在只读读者：旧地址范围错误排除真实AX TCM入口0x14e988。现按匹配ELF中
有size的可执行FUNC精确入口校验非ROM指针，不扩成任意TCM/heap范围；另在CPU
running状态物理读回两板该12B，逐字节匹配evt_prog_finish_eeq_isr_ram。整段应用、
selected SRAM、原policy、注册槽及100B实际表同轮读回一致，资源静止。原始完整
分析器独立重放exit1且JSON解析结果相同，原质量FAIL和原轮状态不重写。当前24项
相关工具测试通过；原3项实际C sanitizer、两SDK范围不变，无固件重新编译。
handoff-01/独立核全部原诊断安全门及新证据完整，单独handoff.json给出继续依据。
现有configs/pcm-irq-queue.json只绑定尚未执行的原index2：G305/T301各端两段名义
3s、40s观察、0retry；不重跑首轮，不追加第三轮，不改C/镜像/媒体参数。绑定原
计划、原失败及独立物理证据SHA；脚本在启动前复核。原进程exit2与纠正读者分账。
这不是质量通过，也未证明完整IRQ唯一回调、纯CPU成本、RF/同步/端到端时延。
纠正395ed82e提交说明：重放证明是完整JSON解析结果相同，不是序列化文件逐字节
相同（序列化对象键顺序不同，末尾换行相同）；二者原件都保留，不改原报告或已有
提交历史。4db79b8c的换行说明亦在此纠正，解析结果和原FAIL没有变化。

2026-11-23 IRQ头槽硬件节点：两原定角色均已实际执行，0retry/没有第三轮。
生产72b08752/源快照00c69cca，冻结ecd6205f；读者395ed82e/续接绑定4db79b8c。
首轮原runtime reader退出2不重写；handoff-01以独立物理TCM12B、整应用/SRAM/policy/
注册与资源证据允许仅原index2。第二轮进程退出2，原诊断门G305_all_normal失败：
fence next=settled638、normal637、cancelled1，CANCEL event/group477，info_word0=91540，
env80=0/stop bit未置位；CANCEL原调用返回0、资源已静止。不把它改名为STOP取消。
前次program476（matched0）、revision6/effective89760只是最近program快照；RAM
enqueue前缀0、源匹配UNKNOWN，不能证明发生于该map、是Host迟到或IRQ新增开销。
原callback anomaly前缀seen0并不否定此独立program CANCEL；原失败原件完整保留。

8端点源段actual first→last2.988266～3.040530s，40s只UART观察。2410生成对账为
1411安全退休UNCONFIRMED＋987本地EXPIRED＋12其它local failed；TX空口仍未知。
1328正式正确=1328数字消费，1044补零/2跳过，bad/duplicate0；32正式回调CRC抽样
独立匹配非RF抓包。Host push_late41/dispatch_late17/push_other4另列，不能由计数
闭合推每次补零的原因或把差额叫空口丢包。8 STOP记录7非空，23尾帧全部消费，
尾取消/超期0；G305第一代为空，不冒充非空覆盖。正常DRAIN/同通道再START/最终
RELEASE、credit2/13资源0、两轮整应用/SRAM/policy/真实表和TCM代码/CPU运行有证据。
两份原完整分析器重放exit1/解析JSON相同；原质量2/2 FAIL，不以局部安全门替代。

32个最后源代次、接受/拒绝各最多4条原最大IRQ记录，20有合法GLE头槽，12未取得
GLE最大值（含未测量记录，非证明IRQ未发生）。11 ready头中10个type5/start、1个
type10/RX；9个入场未ready，不能用残留type判回调。ready outer墙钟275～545us，
unready285～590us；10个type5模推进1、RX推进2，不证明唯一dispatch/无整环绕回。
当前真实gle_isr先清pending/读clock、可delay5us并重读队头，还可在无ready头时
直接调用start，且循环消费多个槽；只记录入口一个slot不能解释整个IRQ成本。
ISR后peek/copy开销计入完整source job、未计入原IRQ结束括号；不是无开销A/B比较。

复现与原件：host-tx-budget-20261123-r2/{closeout-driver.py,hardware-closeout.json,
round-01.json,handoff-01,round-02.json,continuation-process.json,runtime-code-01/02,
review-02.json}；原firmware/source/工具快照、SHA与命令随evidence-index封存。
封存索引及验证回执在同目录；工具主机24项、实际C3项、SDK两份/原reader失败及
硬件两轮分别报告。未操作309/E310/LA/ES8311，RF CRC/唯一TX-RF-RX关联均0。

下一仍沿现有持续供给预算排障：明确type5/RX候选对应的父/IOB调度与任务等待，
单独追G305 event477的CANCEL上游；不能盲改周期/phase/cache/r1/2ms/credit或放宽
all_normal。SOURCE_WORK3000覆盖due→Host-return，HANDOFF500不能直接与core墙钟
比较后宣称模型错误；输入仍工程预算，有限max不是WCET。保留所有早期已失败的
单锁/复制/O3/SRAM/推迟诊断对照，不重复。正常更新/高格式低时延/AUTO、安全恢复/
SLE/RF/逐补零/校准E2E/长测及M0～M5继续ACTIVE，完整ROM逆向不是长期前置条件。
封存2725项/273464325B（960份C/H快照），逐项2725/2725匹配；索引SHA256
094cc7721f472e248fd817d4eee8a7a76f56aa8465cc6f17aca028807847ca6b。
只读复核：python3 tools/ws63_audio/verify_evidence.py index
  artifacts/ws63-audio/host-tx-budget-20261123-r2/evidence-index.json
主机工具：PYTHONPATH=tools/ws63_audio python3 -m unittest test_irq_queue_evidence
  test_acb_timeout test_normal_stop test_periodic_body_psk4m（24项，TCM-binding日志）。
原3项C命令在host-driver.py/host-tests.json；两SDK的原exit及纠正审计分别在
sdk-builds.json、SDK-final-ELF.json，不把node1原审计拒绝改写为原流程exit0。

2026-11-23 全量关键路径分账（复用上述两轮，新增硬件0）：现有source分布与core
入口已对同parent/stream/STOP代次、generated/jobs/complete逐项闭合，首次合并其
总和而不拼接不同样本的max。source_distribution_evidence的显式--budget-partition
保留原六段/原whole callback，分成due→TX drain return及其后→Host exit。TX drain
包括后端拒绝，绝不是native publication或安全退休。本工具不产出新的预算通过。
八段均值critical3346.3～3868.7us，tail558.9～936.9us；即使扣除tail，前段平均仍
超过声明3000us，不能把现有overrun全部解释为测量终点太晚。均值不能充当WCET或
据此给每帧判过期/成功；不得把HANDOFF500直接与core段比较。
同一16条有clock bracket的源前缀，以集合容斥给IRQ/away重叠上下界，保留最大IRQ/
最大task区间交集约束，不假设互斥。outside-recorded-IRQ-and-away的均值下/上界
697.94/873.13us；包括未括住的hook尾部/观测，不能称纯CPU，更不能代表全2410帧。
原生bt_thread_handle入口0x14d368是当前ELF的实际FUNC；旧编号6不命名成crypto worker，
同轮实际worker_tid11、owner6仅指创建者。禁止凭这些驻留就盲降Controller线程优先级。
67项相关工具测试通过。一次新反例误把合法短max区间当非法的fixture失败保留，
改为反向区间后通过；生产数学/校验未为通过反例放宽。两份正常reader完整JSON重放
与原解析结果相同，原质量2/2 FAIL及event477 CANCEL UNKNOWN不改。未重编SDK或复位。
证据source-budget-partition-20261123-r1，summary/round-*-with-residency.json与原始
reader/源文件SHA及命令齐全。此分账用于下一实际优化选点，不是新增成功接口。

85448ba5后同节点进一步利用已保存最大区间：若IRQ总量I、away总量A，两个最大
区间长i/a、交集s，则总交集不超过min(I,A,s+(I-i)+(A-a))；额外交集必消耗至少
一种未保存的剩余总量。与原max(0,I+A-window,s)下界结合，不需新固件/时刻。
原r1上界有效但较宽，原输出/源码/失败fixture与18项封存保留（索引9e60112b...）。
r2同16条原cost scope均值window1157.19us/IRQ284.06us/away175.19us，outside-recorded
IRQ-and-away均值界收紧至697.94～746.31us，12条的记录集合交集可精确确定。
精确的是这些记录括号的集合关系，不是CPU周期；hook尾部、观测和未括住执行
仍在residual，不能由此直接定位ROM忙等/复制或去修改Controller优先级。
68项工具通过，当前正常reader对两轮全JSON重放仍同原结果；新增硬件/SDK均0。
原2410全量critical/tail均值不变，原FAIL/UNKNOWN/UNCONFIRMED保持原义。r2原始
命令、源码副本、residency-summary与独立校验在source-budget-partition-20261123-r2。
下一先验证实际生产者唤醒/Host占用责任；已有Host2/relay3、copy-first、单锁、
编译/SRAM、编码等试验均不重跑，不以缓存/改相位/放宽门槛替代修复。正式周期
路径的安全负例、恢复、正常更新及高格式/AUTO继续在原goal内推进，不以此数学
分账作为它们的长期前置阻塞；本节点未关闭生产供给不足或event477 CANCEL。

## 2026-11-23：隔离生产任务就绪等待（默认关闭，尚未实板）

接续85448ba5/24a6e328全量预算分账，不重跑旧统计。两板当前IRQ候选的只读AP1
TaskCB采样确认：producer tid14/priority25，Host tid15/priority11，原生BT tid6/
priority1。入口分别与实际ELF的audio_task、schedule_loop、bt_thread_handle一致。
这是退休后当次真实任务读回，不是对历史每帧等待的因果证明；BT6不是crypto worker。
原owner读取脚本误要求work.pending==0而退出，原失败保存在
`source-ready-priority-20261123-r1/readback-failure.json`。正常空Host工作仍可pending，
补充只读脚本接受pending0/1、复核两次owner身份，未重启实验或改资源判据。
完整读回、原脚本和修正脚本均保留同目录，未halt/reset/write。

`--pcm-relay-ready-priority` / `WS63_AUDIO_PCM_RELAY_READY_PRIORITY`仅限当前normal
STOP+PSK4M+relay+IRQ候选；默认OFF，与旧Host2/relay3实验互斥。唯一调度差异为现有
生产任务25→10，Host仍11，BT仍1；没有新增任务、PCM池、credit、时钟读取、数据入口
或通知机制。已有pending/producing单槽租约继续排除端点并发使用，configure在发布
owner前核对真实producer优先级，execute每次检查真实Host11，错配走原安全失败路径。
冷启动记录实际getter，绝非响应时间保证；不在活动流打印。观测器要求类型/双端版本
匹配及唯一正确冷记录，未声明开关出现记录则失败，默认OFF旧报告结构保持。

假设：较低优先级producer的就绪等待可能贡献源due→生成入口约1ms的全量均值。
尚未证明优先级就是原因，也可能仍受BT、IRQ、Host持有/一tick等待影响。旧单槽租约
不能替代RTOS抢占时序实测。与先前Host2/relay3保留Host更高顺序的实验不同；不调整
原生BT/软件定时器、PCM源相位、cache/r1/2ms/credit/PHY/slots。

软件阶段：实际C守卫/Host创建/单槽所有权和原策略6项ASan+UBSan+LSan通过；
156项相关Python工具测试通过（包括真实CLI前置拒绝、双端类型、错误优先级、
重复/截断冷记录、实际最终调用参数反例）。内核优先级/调度仍为fixture，不称硬件
改善。首轮编译因只读ccache失败、第一次ctest只匹配4项，原输出保留，使用授权缓存
重建并按正确测试名补齐6项；不修改固件判据。SDK/链接审查和硬件仍待下一冻结节点。

下一固定对照拟为A G305/T301、B G305/T301、B G301/T305、A G301/T305；每轮每端两段
名义3s源、40s UART观察、0retry。A复用原IRQ签名镜像，B只选此创建策略和守卫，
两SDK完成后提交精确镜像/源码/配置和停止条件再烧写。首次native/map/core/resource/
实际优先级或代码读回异常停止后续；原质量FAIL不改，空尾覆盖不冒充非空DRAIN。
对照后分别报告生成等待、Host收件/提交/尾部、正式有效交付、消费/补零/取消、
UNCONFIRMED与credit，有限均值/最大值不作为WCET或因果证明。309/E310/LA不参与。

2026-11-23用户补充授权：23121301/305/309均可烧写应用固件并保留，测试后无需临时
恢复；原备份和恢复路径保留，启动器/校准/直接NV/eFuse仍不写。本节点只使用301/305。
整体高格式低时延/AUTO和M0～M5保持ACTIVE，旧CANCEL477等失败独立追踪。

SDK首轮node1编译完成但原最终审计exit1：旧RESPONSE附带relay-budget统计getter，
审计要求configure/execute各2次；新normal-STOP候选未启用该统计，每函数只有1次。
按实际sized FUNC独立复核，configure getter后beqi a0,10，execute后bnei a0,11。
现新模式严格要求唯一getter和紧接正确比较分支；旧模式2次要求不变，新增错误比较
值/缺失分支反例拒绝。`failed-build-final-guard-reaudit.json`记录直接指令证据；原r1
失败构建及进程exit1保留，修正只在读者，不改变生产C或硬件门槛。随后使用r2新目录
重新完成SDK流程，不覆盖r1。软件测试10项及实际失败ELF重审通过，硬件尚未执行。

21bac67e后的两个r2 SDK及全部最终审计通过，每端C/H均与提交快照一致（数量以SDK-final-ELF.json为准）；生产差异仅audio_entry.c、ws63_native_work.c、
ws63_response_policy.h。Controller/Host全部archive成员payload与原IRQ候选相同。
组件SRAM输入171946B/RW165376B、OPEN选定路径2912B、heap arena186912B、prepare
SRAM6542B保持；这些不是完整内存/IRQ/WCET预算。签名1746688/1746816B，应用仍写
[0x230000,0x3db000)，包和原始备份身份已核对。精确哈希/argv/布局见
`source-ready-priority-20261123-r1/{SDK-final-ELF.json,matrix-plan.json}`，标准配置为
`tools/ws63_audio/configs/pcm-relay-ready-priority.json`。

冻结ABBA顺序与前述一致；每次正式campaign前正常烧写相应精确镜像，退休后核对资源、
CPU、完整应用、SRAM、ROM初始化的实际dispatch/TCM/注册槽和实际TaskCB优先级。
不读密钥/栈，不改变Controller配置。只在冻结配置和原安全门槛全部通过后继续下一轮；
本条是硬件就绪/实验计划，不是硬件结果。两端构建是约92s/92s离线墙钟，与PCM时长无关。

## 1743f7b4冻结对照：3/4轮后按故障停止，不提升默认策略

已执行A G305/T301、B G305/T301、B G301/T305；第四轮A G301/T305未执行，0retry。
每端两段名义3s源，12个实际首末生成跨度2.968896～3.040712s；40s仅UART观察。
前三轮原质量结果均FAIL；前两轮正常协议/原生事件/资源/镜像检查通过，不等于交付率
通过。B两端实际TaskCB为producer10、Host11、BT1，A为25/11/1。6次应用烧写及nRESET，
全部[0x230000,0x3db000)；309/E310/LA/外设未动，没有新增RF或校准E2E证据。

同一个G305/T301映射只有A/B各1轮：

| 接收角色 | A正式/消费/补零 | B正式/消费/补零 | 源due→生成入口均值 A/B（us） |
|---|---|---|---|
| T301 | 151/151/433 | 294/294/300 | 581.84/1217.06 |
| G305 | 479/479/120 | 336/336/241 | 1706.75/1227.14 |

两轮各630正式有效/实际消费，方向分布变化；均值并未一致下降。A/B源作业分别
1204/1206，全部阶段计数闭合；这只是单次有限墙钟对照，缺第四轮/重复样本，不能
证明优先级是历史等待原因、证明整体收益或形成响应/WCET保证。候选继续默认OFF。
正常两轮8个DRAIN中7个非空，18尾帧全部消费，取消/过期0，空尾不补算覆盖。

第三轮是实际故障，不是仅观测器误报：
- G301：CHANNEL_FIRST_FAILURE site2037/result-3，对应receive_due中的parent_alive
  检查；FIRST_PARENT reason1/dead1/binding_fault-3。`observed=255`是未走后续SED/
  role读取的初值，不是硬件寄存器255。随后事件map保护stage10/error-10；不能把
  这个安全状态码命名为MIC错误、错误密钥或原发信道图不一致。
- T305：CHANNEL_FIRST_FAILURE site2281/result-8，对应既有abort(reason)入口；
  本地STOP进入FAULT，END fault-8。G连接回调还保存断开reason16原值；本阶段未核实
  其产生机制，不套用其他芯片/协议的reason枚举。
- 两条是各端本地记录，未校准跨端时钟，**不确定跨端先后或谁先导致断链**。所有
  settled原生事件正常（G635/T632），没有LATE/SKIP/CANCEL；这也不能证明父连接
  故障原因或完整空口正常。旧CANCEL477、UNKNOWN/收集过期等仍分别保留。
- 正常formal/timing/STOP/RELEASE契约失败，原验收器FAIL不改。退休后沿用正常记录的
  review recipe在source_phase_budget=None处TypeError，原输出及exit1保留；总driver
  exit2、第四轮未运行，不用该脚本异常掩盖真实故障，也不补跑或自动复位恢复。

复用现有`fault_stream_observation`核对两流代次、STOP/故障边界和END累计：G收到
55+268、消费55+268；T收到271+40、消费271+40。16个按真实代次/序号记录的正式回调
CRC独立重算一致。正常验收器没有完整正常流结果，另列fault-stream数据，不填造正常
phase population/STOP完成。旧v1把末代source计数与生命周期提交比较导致source_closed
仍false，保留旧结果；既有分代history版本通过并不使正常协议通过。

三轮整体记录：3616生成＝2039安全退休UNCONFIRMED＋1557本地EXPIRED＋2取消＋18其它
本地失败；故障轮没有正常TX_OUTCOME，使用已匹配parent/session/capture/node的实际
DWARF冻结快照对账，不借用其他轮。1894正式回调＝1894数字消费，1616补零，内容/重复
错误0，48个有界正式CRC样本独立匹配；不是逐补零原因闭环或完整原始载荷/RF/MIC证明。
故障后13项原生资源为0，公开池0/credit2，crypto worker删除释放，CPU恢复，整应用/
SRAM/dispatch/TCM/注册槽及TaskCB回读吻合。仍可能发生的自动恢复未实施/未通过；
保留B G301/node2、T305/node1在故障退休parked状态，用户允许保留，不自动恢复原应用。

证据`source-ready-priority-20261123-r1/hardware-accounting.json`、各round/process/
readback、三份原control-result和冻结观察器完整重放（逐字段相同）；6项C消毒器、
156工具、读者10测试、双SDK与硬件分账。下一继续STOP期间父连接退出/超时的第一
触发来源和持续供给预算；先读现有已分代证据，不把改优先级当产品修复，不改cache/
r1/2ms/credit/PHY。本节点无第三方/新RF/校准时延/安全恢复/SLE/高配置/AUTO/长测结论，
M0～M5仍ACTIVE。保留`.gitignore`和20个iso_probe外来文件，不纳入本任务提交。

本节点证据索引`source-ready-priority-20261123-r1/evidence-index.json`：6344文件/
527193686B，SHA256 `56c3f805675420ecd8d45d92303c6dff723bf56d818aeee164bb48a657a4c844`，
6344/6344复核通过；只证明列举文件完整性。包含首轮只读ccache失败、AP1原pending
假设失败、r1 SDK审计失败、第三轮真实故障及review TypeError，未改旧失败或原始UART。
复现构建使用各manifest.driver_command.argv；正常campaign/serial_flash及只读快照
入口仍复用正式工具，精确固定控制参数见上述Git配置，原执行recipe/命令在索引内。
不自动重跑已停止的第4轮；后续任何新实验另冻结范围和停止条件。

## 2026-11-23：周期BODY切换检查直接比较同一标准schema（软件节点）

接续1329f254确认的RX watchdog与G末代304尝试/48接受/256本地拒绝，先核对无活动
实验及既有工作。不是重跑85825ae1的字节片段codec实验：旧codec优化仍保留，本次
只移除数据热路径为了比较phase形状而做的两次报文序列化。

ws63_service_update_submit_periodic在已绑定的正常切换timeline上，每帧进入
ws63_service_timed_sdu::cutover_shape；旧路径先编码old56B，再用update_phase_match
编码new56B并比较除instant外所有字节。现新增
`audio_iob_wire_establish_phase_match(before,after)`，直接使用codec的ids/instant/
timing/slot/tail同一字段表，每次检查两个值的完整编码范围及mandatory counts，再比较
除instant外所有ESTABLISH字段。不使用跨帧缓存，不增加任何会话状态/队列/PCM副本。
非法值优先DATA、合法差异UNSUPPORTED、仅instant变化OK，与原双编码路径等价。
未编码成员tag/update_offset/logical_id/reason继续忽略；reserved由codec固定零。

旧`audio_iob_update_phase_match(accepted56,candidate)`不改，service参数接受/native
安装仍用原始accepted字节检查；没有把原始字节中的reserved或旧事务身份检查删除。
BODY wrapper仍检查before指针/old_origin/after存在，几何、源receipt、native group、
任务时钟、父身份/安全、cutoff/MIC/EM/credit和真实退休原路径不动。不修改320B、
A/R、phase、r1/2ms、cache、PHY或优先级。新matcher输入必须由既有串行owner保持
稳定，与旧编码调用相同；不引入无保护全局static或跨事件借用。

实际C：所有C成员逐位、两输入及20000固定种子coupled变化与旧双编码oracle逐项
一致，包含未使用字段、instant边界、深层非法字段覆盖早期合法差异、必需计数零、
失败不改输入。实际BODY/cutover→既有native TX的两方向、MIC0/4、旧/新轴、取消/
过期、完整wire及核心回归共13项ASan/UBSan/LSan通过；allocator/时钟/native函数在
这些host组合中仍是夹具，不称原厂指令或空口成功。134相关工具测试通过。

构建工具仅为新SDK选择直接matcher调用审计；旧linked_service_timing默认和旧
观察器/质量判据保持，显式typed direct_shape选择新边。尚未测得单独成本或硬件
收益，不能因删除两次编码就称已解决1s缺流或预算达标。下一两SDK/最终ELF冻结，
按固定两角色原版/候选对照执行，优先保持原Host11/producer25/BT1；上一priority
第4轮继续未执行，本次是不同纯计算整改，旧全部FAIL保留。
原始输出`artifacts/ws63-audio/direct-shape-20261123-r1/`；总体M0～M5 ACTIVE。

首端r1 SDK编译及新shape边通过，旧提交所有者审计仍要求旧phase_match，原SDK
exit1完整保留。修正为显式direct_shape在service timing与PCM session两处向既有
sized owner/callback审计传播；默认false保留旧证据合同，不删除任何所有者或回收边。
新旧目标不能相互冒用、错误地址/读取伪装call/非bool均拒绝。144相关工具测试及
原失败ELF完整service timing/owner重审通过；纯生产C/H未再改变。之后r2新目录完成
两SDK，不覆盖r1。当前尚未烧写，不把reader修正当硬件验收。

0d4a1742后的两份r2 SDK全部最终审计通过，生产C/H快照各480份匹配。与旧IRQ A
源码还存在此前默认OFF的priority分支及FAULT注释差异；本次选项全部相同、priority
开关为0，实际创建参数25/11由最终指令审计，后续TaskCB再核对BT1。实际整改是wire
schema纯比较与BODY wrapper；未把原始C/H差异数量伪称只有2文件。
Controller/Host每个archive成员payload与A相同。组件SRAM输入171946B/RW165376B、
OPEN所选2912B、heap arena186912B、prepare SRAM6542B保持。新sized函数shape32B/
直接matcher136B/compare_fields88B/required_counts52B，入口帧分别0/32/48/0B；
所选热路径已无encode调用，ROM子调用/抢占/完整栈/WCET没有据此证明。
B sign node1 c13e75b2117065473d397090d5f802bd84d96410cf3ce74dce281d25aa6f9ad8，
node2 13146256187e48ce171f7db7da08622f5c6ca9fc21daa68fc0f5f1f9499ba4da，
应用写入仍[0x230000,0x3db000)。见direct-shape-20261123-r1的SDK-final-ELF及两份
实际sized指令记录，不把manifest或CPU内存比较当RF证据。

预注册pcm-direct-phase-shape.json：B G301/T305、A G301/T305、A G305/T301、
B G305/T301固定4轮（BAAB），每端两段名义3s源/40s观察/0retry。B不用上轮producer10
候选；两臂均25/11/BT1，cache60ms/r1/2ms/credit2/PHY/slots/源phase保持。首次真实
原生/map/core/资源/代码或TaskCB异常停止后续，所有质量FAIL保留。旧priority第4轮
仍未执行，本矩阵不是补跑。退休后原完整应用/SRAM/dispatch/TCM/TaskCB/credit复核；
原备份、授权和恢复边界不变，309/E310不参与。硬件结果将在执行后另列。

## a666d484固定BAAB执行4/4：局部简化成立，整体交付仍未通过

源码514ebb1c/审计0d4a1742，冻结a666d484。实际顺序B G301/T305、A G301/T305、
A G305/T301、B G305/T301，8次应用烧写/nRESET、0retry/无第五轮。两臂TaskCB均
producer25/Host11/BT1，全部原媒体/无线参数及标准PCM不变。原质量4/4 FAIL保留。
前三轮正常STOP/同通道START/RELEASE通过；第四轮为故障退休，不能记正常生命周期。

| 轮次/臂 | G正式/消费 | T正式/消费 | G补零/T补零 | 正常生命周期 |
|---|---|---|---|---|
| 1 B G301 | 203/203 | 467/467 | 392/129 | 通过 |
| 2 A G301 | 284/284 | 349/349 | 251/250 | 通过 |
| 3 A G305 | 153/153 | 465/465 | 386/132 | 通过 |
| 4 B G305 | 128/128 | 329/329 | 170/100 | 故障（单列分代history） |

同G301的B/A两次分别670/633正式交付，方向一升一降，不作稳定收益结论。完整作业
的core-first-clock→TX-return均值，G301 B1505.79/A1648.34us，T305 B1495.07/
A1705.90us；含IRQ/抢占/拒绝提交，非纯CPU/codec耗时、native publication或WCET。
另一个映射B发生故障，缺少完整正常population，不把短故障流与3s正常流直接比率
或把B/A总计作等时吞吐对照；仍无物理时钟误差上界/完整业务预算保证。

第四轮复用既有CORE_FAULT解释，不改watchdog或STOP期限：
- G305 origin1/RX_WATCHDOG，observed10752286-last_rx9751791=1000495us；
  stateSTREAMING、pending0、旧operationSTART、deadline_expired0，FAULT opSTOP是通知
  回退，**不是STOP请求超时**。此时last_rx==streaming_since、have_playout/highest=0，
  第二代还没有核心有效RX/正式回调，不能因补零为0视为正常播放。
- T301为BACKEND_NOTICE/result-3、无触发时钟；父连接失效后走现有安全清理。不直接
  相减两板TCXO，也不凭后续map保护fault把原发故障命名为信道图或MIC错误。
- 按既有FAULT_STREAM代次记录，第二代G305生成100/本地native接受100、正式RX0；
  T301生成137/native接受37、正式RX100。G原生RX_FIFO累计只复制142，第一代已占
  绝大部分；第二代周期层只见1个完整BODY但未正式交付，不能把37次native接受当成
  37次成功上空。原生事件all_normal不能证明有效PDU或对端接收。
- 本地收集拒绝仍存在，但它不能独自解释“有native接受仍单向断档”。下一优先核查
  retained START第二代的TX装载/退休、真实RX描述符、标准身份与媒体代次转换，再
  接持续供给预算；不继续用纯计算优化替代该收发缺口，也不放宽准入/扩大池。

整体16段源，正常段首末约2.989～3.041s；第四轮第二代被故障截断，T仅1.360152s、
G仅0.989986s；40s始终只是UART观察。4460生成=2557安全退休UNCONFIRMED+1869本地
EXPIRED+2取消+32其它本地失败；2378正式=2378数字消费/1810补零，内容/重复错误0，
60个有界正式回调CRC独立重算一致（不是RF CRC/MIC、全载荷捕获或逐补零归因）。
前三轮12个正常DRAIN中11个非空、37尾帧实际消费，尾取消/过期0；故障轮第一代
STOP虽完成，不在缺少完整normal tail证据时补算该覆盖。

8端实际资源静止/公开池0/credit2、crypto worker退休、CPU运行，完整应用/SRAM/
ROM初始化dispatch表/TCM/注册槽与预期一致，TaskCB25/11/BT1均匹配。前三轮live-map
正常观察通过；第四轮原正常map/lifecycle检查失败，故障读回不替代正常判据。
保留B T301/node1、G305/node2故障parked，未自动恢复；用户允许保留应用，未动309/
E310/LA/音频外设。新RF CRC包/唯一TX-RF-RX关联均0，没有新增校准E2E或第三方结论。

直接schema比较按等价实现保留；未宣称高交付率/时延/AUTO/安全恢复或M0～M5通过。
详细三份正常counter与故障history、核心首因、全部原FAIL/reader原r1退出及当前
review阴性检查均在`direct-shape-20261123-r1/hardware-accounting.json`等。四份冻结
分析器完整JSON重放与原结果一致；旧priority第4轮依旧未执行，本次不是其补跑。
证据索引6529文件/537076989B，SHA256
`63ad7bd6366c05a691f9fd18b4a26ac329594bcfe7487140b440ae407a1b8eec`，6529/6529
复核通过，只证明列举文件完整性，不证明业务验收。13实际C sanitizer/144工具/两SDK/
本轮4/4实板分账；高格式低时延、完整AUTO/安全恢复/SLE/1000启停/长测仍未完成。

分析说明勘误：原已封存hardware-accounting.json的notes[3]沿用了旧“48 CRC”的文字，
其实际计数/样本数组始终60。未改旧封存文件；accounting-final.json按样本重新计数
并仅纠正该说明，保留原SHA/文字及counters_changed=false/verdicts_changed=false。
后续引用final文件；accounting-final-index.json SHA256
`56ca4dc0a016953fc04495f08c8f081327abd7e4f87a38e6d23fef9b5b70d09e`，4/4复核并
再次核对旧6529文件。不是更改质量判据或删除失败，60仅为有界正式回调CRC数量。

### 2026-11-23 retained START：读取实际保留的第二代接收器，分开首帧与供给缺口

接续b5d76c06，生产/读者代码基线0d4a1742、固定BAAB冻结a666d484；无活动构建、
OpenOCD或采集进程后，在资源退休安全边界读取现有B固件。新增授权确认301/305/309
均可烧写并保留应用；本节点仅301/305短暂halt/read/resume，没有烧录、复位、固件
修改或新传输轮次，不操作309/E310/LA/ES8311。原四轮FAIL、原固件和全部旧索引不改。

原UART的R1_FAILURE_SAMPLE是整个parent的前四条，第一代已占满；它不是第二代
没有逐帧故障的证据。`audio_periodic_stop()`只清理活动槽和initialized，保留当前
epoch的timing.failure[4]。核对精确ELF/DWARF和对应flash metadata，新增现有
periodic_native_snapshot的显式`--r1-epoch`，复用38个固定SRAM标量和原13资源字段，
没有增加固件记录、队列、读钟或IRQ开销。默认读取/原资源判据完全不变。

G305当前parent1/stream2/rx_epoch2/rx.stream2，failure count1/sample1/overflow0/
saturated0；T301同代failure0。两端13资源均0、CPU均已恢复running；数据从原始
OpenOCD字节独立解出，并与UART的当前epoch计数对账。G的唯一保留决策为：

| 项目 | 实际值 | 解释 |
|---|---:|---|
| group | 326 | 当前原生模型组，不是全局应用序号或独立RF身份 |
| delivery | 9762364us | 条件投影的本地目标，不是已校准物理r1 |
| deadline | 9764364us | 本地目标+2000us工程门槛 |
| observed | 9762680us | 准入实际决策时刻 |
| length/kind/status | 320/1/2 | 完整320B业务的LATE_PUSH/LOST决策，无正式回调 |
| observed-delivery | +316us | 在目标之后拒收 |
| deadline-observed | 1684us | 拒收时还未到2ms截止，不等于允许放宽策略 |

T301同一第二代TX_STARTUP是实际收集到的前四次native完成；均raw1、result=-14
UNCONFIRMED，不能解释为空口ACK。其前两条分别ticket300/wire326/event326、ticket401/
wire427/event427，programmed_us为6540368、7550313，本机相差1009945us，原生组差101。
这与G的首个被拒完整帧有native模型group326对应，但未保存该次原始RX链，RF关联仍0，
不把计数对应写成独立同包证明。新读取也不能恢复原始RX入队、Host等待或真实包头。

T该代137次尝试=37次native接受+100次本地收集EXPIRED，65在选择、35在发布阶段，
credit/queue/state/security拒绝均0。前四个具体拒绝ticket301～304在旧日志中仍有
证据，不能将剩余所有ticket都按计数补成逐帧记录。该前缀前三个现场中，源生成已晚
绝对due约1.8～1.9ms，后续选择/发布越过收集截止；仍含IRQ/抢占，非纯CPU或完整根因。
G的核心首因仍RX_WATCHDOG：observed-last_rx=1000495us、pending0、deadline_expired0；
不是STOP请求超时。不能直接相减T/G两端TCXO，也不凭这两段本地差值断言跨板先后。

这收窄了上一节“有37次native接受仍断档”的排障方向：接受集中程度和首帧本地拒收
必须同时考虑，不能把37均当成接收器存活期内的37次上空成功，再据此认定重启后RX
或加密状态损坏。当前已证的第一处交付失败是group326本地迟准入；持续供给已有约
1.01s装载前缀缺口。尚未证明每次拒绝的完整根因、后续36次接受/编程的逐帧去向，
也未排除其它独立Controller/身份/无线问题。下一从绝对due→真实唤醒→生成→选择/
发布预算继续整改，同时追首帧原生入队至准入等待；不新开盲目的纯计算或优先级矩阵，
不延长watchdog，不移动r1，不改cache/2ms/credit/PHY/slots，也不重写封装或恢复地址。

复现（后续已覆盖的epoch不能用新会话冒充原现场；换新输出目录）：

```text
python3 tools/ws63_audio/periodic_native_snapshot.py 23121305 \
  artifacts/ws63-audio/build-direct-shape-node2-20261123-r2 NEW_ARTIFACT_OUTPUT \
  --flash-record artifacts/ws63-audio/flash-direct-shape-04-23121305-20261123-r1/metadata.json \
  --body-restart-resources --r1-epoch
python3 -m unittest discover -s tools/ws63_audio -p test_periodic_native_snapshot.py
python3 artifacts/ws63-audio/retained-rx-epoch-20261123-r1/verify-epoch.py
```

两份正式last-epoch-*/snapshot.json、DWARF布局、原始OpenOCD日志和verified-epoch.json在
`artifacts/ws63-audio/retained-rx-epoch-20261123-r1/`；原输入UART SHA分别
T301 `b630ce8f3829c526fdbefe6c06f44a3c2a9bd6108f1c0e90aed25fc65285ced5`、
G305 `8f546f8b8dbb1bb6bd5223fd17f3705e6a542939e8914764fbce8f6951481943`。
实际签名固件node1 SHA `c13e75b2117065473d397090d5f802bd84d96410cf3ce74dce281d25aa6f9ad8`、
node2 `13146256187e48ce171f7db7da08622f5c6ca9fc21daa68fc0f5f1f9499ba4da`保持。
30项离线读者/地址/owner/边界/错误路径测试通过；本节点无新C/SDK构建、传输或RF
通过结论。原M0～M5、高格式低时延/AUTO/安全恢复/SLE/长测和goal继续未完成。
共5次只读快照（初始G一次、38字段容量复核前后各两端一次），均保留原输出；
后两份last-epoch-*为最终容量复核入口，未追加任何PCM轮次。证据索引35文件/333897B，
SHA256 `e4d6327caf285e6ebeebd3849bb9b1ee733dc8f48641e2d1ee9ebd663c024872`，35/35
核对通过，只证明列举文件完整性。旧原生TX状态和质量判据仍然保留，不通过元数据
读取成功宣称同步单播、恢复、供给或时延问题修复。

### 2026-11-23 源绝对目标首次IRQ→生产任务：接续a3aea235的隔离取证实现

原第二代缺少同作业的deadline IRQ，不能判定1.8～1.9ms生成等待来自定时器还是
IRQ后的排队。已有WAKE first16是系统前缀，不能借第一代记录填第二代。内部续办、
producer10和TX顺序等旧候选已有实板结果，本节点不重跑旧矩阵，不改生成相位、
时隙、缓存、r1、2ms、credit、watchdog或PCM格式/标准BODY。

在原ws63_native_work_observe_deadline中复用已读的generation/token/due/fired：
固定8个不同目标的首次实际触发记录，重复挂同一过期目标时不覆盖首次。驱逐次数
明确记录；被驱逐目标的最大due作为保守水位，再出现旧目标时加“不保证保留更早
触发”标记。序列/驱逐计数饱和也单列。未引入PCM池、队列、任务或计时策略；每次
timer IRQ新增最多8次键比较和一次有界40B记录，不宣称零开销或最坏响应上界。

audio_pcm_endpoint_produce在原独占relay租约内，仅前4个实际源尝试、生成之前读取
目标记录，复制到同一个ws63_source_job_sample；后续IRQ、取消和新Host发布不重读
并替换该作业的起源。元数据读取失败不改变提交或协议结果。原Host、STOP/security、
窗口和资源检查全部保留。退休后原source_job_report输出SOURCE_RELEASE v1，新的
manifest明确pcm_source_release_version1；旧first16 WAKE记录、原统计及判据不改。

解释器复用relay_source_evidence，严格关联parent/stream/index/ticket/post与原始
SOURCE_JOB_SAMPLE/RELAY_JOB_SAMPLE。仅相同目标/代次、记录有效、未失去更早证据、
触发不晚于producer入口时，分别报告due→首次触发与触发→producer入口的本机差值；
其它generation/deadline、快照前发生的后入场IRQ、无记录、可能驱逐及饱和均独立，
不填成0、不据邻近时间认定因果。早触发保留负偏差。所有结果仍非纯CPU/IRQ归因、
RF、应用交付或校准E2E；SOURCE_RELEASE本身不改变任何PCM成功判据。

软件验证：6项真实C ASan/UBSan/LSan通过，覆盖IRQ前缀满后继续记录、同目标重复
arm保留首次、驱逐后不伪称首次、序列饱和、租约外拒绝、实际端点取消后原记录随同
固定池载荷续办，以及全作业分布/core入口分账。Kernel/FSM/TCXO仍是夹具；不是新SDK
或实板成功。10项工具测试通过，覆盖代次/目标/字段乱序、缺失/重复/错误、早触发、
入场后IRQ、驱逐/饱和及旧版本不增加要求。初次未登记CMake目标、测试漏预算宏及
夹具字段顺序错误的输出保留于source-release-software-20261123-r1，不改成通过。

下一直接两SDK构建/实际链接和内存检查，冻结单候选两角色各1轮、每端两段名义3s
源、40s仅UART观察、0retry/首真实故障即停；补齐当前源首部释放来源，不再追加同类
纯软件组合替代设备验证。候选以同一正式320B/10ms/加密323B BODY和原协议参数运行。
暂不动309/E310，RF/唯一TX-RF-RX仍0。两角色均有资源退休后才接续供给/准入修复，
不把本诊断当恢复或音频目标完成；既定高格式低时延、AUTO和M0～M5仍ACTIVE。

aea0acc6两SDK已完成，最终链接见source-release-sdk-20261123-r1；481个C/H源快照
均与该提交逐字节相同，生产仅4文件变化。Controller/Host档案成员payload均与原
direct-shape候选一致。三处DWARF实际ws63_source_job_sample均200B，避免不同翻译
单元的条件结构布局不一致。SOURCE_RELEASE实际producer入口/生成前复制/独占租约/
冷输出边界均有sized ELF证据；它不是完整CFG、RTOS或定时性能证明。
所选静态SRAM输入172922B/RW166352B（比原各+976B），heap arena185936B，OPEN所选
2912B、prepare SRAM代码6542B不变；不是完整RAM/动态峰值/IRQ栈上界。两端签名SHA为
node1 `732ac935b644402ccc2a918b9ad86129f42e6ff7e98cc85fc631bbf138176b5e`、node2
`9f3330e760d08007c6ef1460394eb0796e4ca1998cbf0ee6ec5ed3e1f914925d`。
烧录/逐字节回读仍只覆盖[0x230000,0x3db000)，两端4MiB原始备份哈希与双读证明已复核。
首次冻结因备份base是字面串0x200000、与整数直接比较而退出；保留失败说明，按原始
字段编码解析后继续，原栈审计仅在全部输入SHA相同后复用，没有重跑或弱化设备门槛。
preflight两端原13资源0、公开池/credit和worker退休、CPU恢复。正式冻结配置
tools/ws63_audio/configs/pcm-source-release.json：先G301/T305，再G305/T301；两端各两
段名义3s源/40s仅观察，固定2轮、0retry、首真实故障即停。首触发缺失/驱逐保持未知，
不借元数据齐全替代原正式交付、消费、生命周期或资源判据，质量FAIL继续保留。

首轮取证中的TaskCB读回修正（不改PCM判据）：旧非一致性AP1逐字段读取恰好采到
work.pending=1/producing=1，在TaskCB读取之前退出。原日志priority-01.log、原失败
receipt保留。代码中的producing表示原relay在调用producer之前持有的工作槽，不是
native资源数；audio_pcm_endpoint_produce在phase!=STREAM时返回，audio_entry的
一tick空工作循环仍继续。不能按该瞬态认定PCM尚未退休，也不能直接删检查重跑媒体。

同一首轮启动上，先用固定两次一致性halt/read/resume核查两端：endpoint phase8
(DONE)、core state0(DISCONNECTED)、原13资源0、公开池0/credit2，posted/executed各
前进10次，TaskCB实际ID/entry及producer25/Host11/BT1全部匹配。再将该方法归入正式
retired_task_owners.py，6项离线安全边界测试通过（活动媒体/原资源非0/身份、优先级、
无进展、坏地址和无前置证据仍拒绝），同次启动实际读回完成，计数各再前进9次。
它不等待producing变0、不改应用内存，不添加PCM重试；停止媒体与空Host工作明确
分账。原固件/控制结果/质量FAIL不改，TaskCB补证仅接续首轮剩余只读审查。

证据在coherent-owners-01及retired-owner-readback-01。原目录适配的FileNotFoundError
发生于首个round receipt/烧录之前，原退出和目录修正均保留；首轮PCM只执行一次。
首轮随后仍因G301原生CANCEL(event/group27、source UNKNOWN)不满足既定all_normal
而停止，第二轮未执行；任务读回通过不能覆盖这个原生门槛，不能借补证扩大轮数。

### 2026-11-23 源首次触发取证实板：1/2轮，CANCEL27停止后续，整体FAIL

生产aea0acc6/冻结e6487a6e/一致性读回5574fea7。G301(node2)/T305(node1)实际执行
一轮，每端两段源；原定G305/T301第二轮因既定all_native_events_normal门槛失败
未执行，没有自动补跑。首轮原生G侧637事件中636 NORMAL、1 CANCEL(event/group27)，
T侧637均NORMAL。RAM cancel-source前缀seen0，取消来源继续UNKNOWN，不命名为空口
丢失、STOP取消或CRC/MIC错误，也不据info_word0推断CPU时间。原CANCEL判据、原FAIL
和所有编排/读回/离线recipe错误原件保留；首轮通信没有重跑。

| 方向 | 实际生成 | 对端正式有效回调 | 对端数字消费 |
|---|---:|---:|---:|
| T305→G301 | 598 | 460 | 460 |
| G301→T305 | 610 | 206 | 206 |

两端合计1208生成=705安全退休UNCONFIRMED+498本地EXPIRED+5其它本地失败，无TX
完成成功或取消；666正式=666消费，521补零、内容/重复错误0。原生接受/资源退休与
对端交付分开，差额不能统一命名无线丢包，补零尚未逐次归因。16个CYCLE_SAMPLE
任务回调CRC32由独立Python按既定LE16 ramp逐帧重算匹配，不是RF CRC、MIC或所有
原始载荷捕获。原冻结分析器完整重放JSON相同、仍exit1/FAIL，没有改变质量验收。

四段实际源首末跨度T305为2988056/2989981us，G301为3039935/3041564us；40s仅UART
观察窗。T第二代298生成并有2个源机会跳过，不能填成300连续发送，也不将跨段总和
当持续长测。4条正常DRAIN中3非空，6尾帧全部按原轴消费、尾取消/过期0；STOP保留
同通道再START、最终RELEASE及原生/公开资源退休有证据，不增加未执行角色覆盖。

当前第二代8个首部作业都取得相同source target的首次回调记录，键未失去更早证据；
cache_evicted累计非0明确记录，但这些目标的首次记录仍可用。每行是同板本机TCXO：

| 板/源ticket | due→首次expired读钟(µs) | 读钟→producer入口(µs) | producer→生成完成(µs) |
|---|---:|---:|---:|
| G301/306 | 39 | 95 | 158 |
| G301/307 | 35 | 235 | 122 |
| G301/308 | 28 | 98 | 154 |
| G301/309 | 26 | 85 | 151 |
| T305/301 | 26 | 96 | 150 |
| T305/302 | 1569 | 334 | 146 |
| T305/303 | 678 | 303 | 636 |
| T305/304 | 688 | 324 | 691 |

ticket302按parent1/stream2/ticket302/生成时刻和post1087关联原保护前缀：due6591705，
首次回调6593274，producer6593608，生成6593754，Host6593936；本地选择阶段入口
6596167，返回6596338（result=-8，stage2、未赋target）。选择入口距100ms业务SDU
期限仍95538us，拒收属于本地选择/收集链，不能把该返回泛化为空口失败。此帧生成
前已消耗2049us；触发后的排队不能解释全部1569us的前置偏差。首次读钟在expired()
内部，尚缺物理IRQ断言/真正ISR入口时刻，因此不能把这1569us全称硬件timer误差，
也不能据后来TaskCB点读回把它归于某个任务。producer→生成区间也含IRQ/抢占，非
纯PCM计算。8条前缀不是全轨迹、分位统计、WCET或其它旧失败的同帧证据。

同轮首帧live map、两笔正常phase更新安装/readback/正式返回及正常生命周期有证据；
原整体仍FAIL，CANCEL27与源首部timing独立追踪。两端13资源0/公开池0/credit2、
crypto worker退休、CPU恢复，整个应用/SRAM/ROM dispatch表/TCM/注册槽实际读回匹配；
TaskCB25/11/BT1在停止媒体点核定。最终保留G301/node2、T305/node1新候选，未演示
自动恢复。两SDK/6项实际C消毒器/16项工具测试与这1轮实板分账；本轮RF、LA、I²S、
309和第三方均未执行，新RF CRC/唯一TX-RF-RX关联0，不给校准E2E/长期稳定性结论。

下一从回调前等待与后续选择/发布预算继续，而不是只调任务优先级：当前ELF实际
ws63_native_deadline_at调用ROM uapi_timer_start=0x10a816，HAL IRQ入口=0x10aa78，
timer_port_register_irq=0x10ab14。timer-ROM-binding.json保留实际调用点、两ELF哈希、
既有301 ROM哈希及参考源码身份；树中timer.c/porting源码不等于当前ROM算法，不能
直接改未链接源码假定设备已修复。需核实际ROM路径、IRQ屏蔽/前置handler与共享timer
处理，再选有证据的最小修复，不以静态绑定认定根因。CANCEL来源另查，不把它作为
这8个第二代样本的已证原因。原G305/T301第二代RX0仍未在此候选复测/修复。

原始固件、UART、原观察器FAIL、同启动读回补证、完整冻结重放及独立核算在
source-release-hardware-20261123-r1；accounting-driver.py使用该轮冻结的125个读者
模块而非后来的工作区版本。SOURCE_RELEASE只是时序诊断，未改变320B/BODY323/MIC4、
align4/EM保护/原地址恢复、安全退休、cache/r1/2ms/credit/phase/PHY或原高格式低时延/
AUTO与M0～M5门槛，整个goal继续ACTIVE。

证据封存：`artifacts/ws63-audio/source-release-hardware-20261123-r1/`
下`source-release-evidence-index.json`记录2472文件/244572642字节，SHA-256
`cc5c19e2ed9bf071c2c8fcd879f5efce6d8ed787f99d8ae019d737c60b799b96`。
包括双SDK、6项C/16项工具日志、两套固件、实际首轮Flash/UART、原FAIL、补证及
原ROM输入；68个派生Python缓存、索引自身及随后生成的索引核验/提交核验明确排除。
`evidence-method.json`保存范围和复现入口，文件哈希通过不等于硬件质量通过。

node1签名固件SHA-256：
`732ac935b644402ccc2a918b9ad86129f42e6ff7e98cc85fc631bbf138176b5e`；
node2：`9f3330e760d08007c6ef1460394eb0796e4ca1998cbf0ee6ec5ed3e1f914925d`。
本轮实际擦写/全范围回读为`[0x230000,0x3db000)`，未写启动器、校准、NV或eFuse。
301/305保留上述候选；用户已允许这些板烧写和保留，不要求为恢复旧应用而打断后续。
309本轮未操作，已有原备份及各次恢复/保留边界继续单独记录。

仓库根目录只读复现（不烧录、不复位）：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-release-hardware-20261123-r1/source-release-evidence-index.json
```

`accounting-driver.py`可重算结果（会重写同目录派生`hardware-accounting.json`，
不触碰原UART/原FAIL/设备）；重算后再次核验上述索引。SDK完整命令保存在
`source-release-sdk-20261123-r1/processes.json`，原定两轮与停止条件在已提交的
`tools/ws63_audio/configs/pcm-source-release.json`；不要用离线重算入口自动重跑
已停止的实板矩阵。

### 2026-11-23 同一 timer1 派发入口→首次回调：软件责任边界

接2381b707的T305 ticket302，不把1569us都归为producer等待。复用当前已有
OsIntHandle→OsIntConsumeTimeEnter→原handler→OsIntConsumeTimeExit边界；原IRQ
collector已实际链接审计，不注册第二个hook、重适配共享timer或替换ROM handler。
当前main实际传index1、IRQ27、m_auc_int_pri[27]=6；ROM表0x10ab98的第二项为
0x10aabc。interrupt_os_adapter.c旧注释中的28不是本镜像的timer1编号，不改它
来猜测优先级；实际设置/嵌套与屏蔽时长仍须实测，静态priority参数非根因证明。

audit_timer.source_irq_binding()核固定ROM哈希、ROM表、sized main参数序列及ELF
真正file-backed优先级字节。源release+原TX_IRQ_COST组合现在声明语义version2；
无IRQ collector的原软件夹具保留version1。两个版本可独立回放，不覆盖旧日志。
64B元数据（原40B+24B派发元数据）随原first8目标记录和first4源作业保留；全流程
仍按parent/stream/index/ticket/post及同一due/callback关联，没有PCM池或线上字段。

原入口已有活动TX计时窗时复用同一次TCXO读取；窗外仅IRQ27增加一次读钟。
source_irq_enter/exit只有有界元数据，进入0x10aabc的当前dispatch才可标有效；
嵌套/其它handler/时钟逆序明确无效，Exit后不借用旧入口。新增SOURCE_DISPATCH
仅在退休source_job_report任务输出。它表示内核开始调用原handler附近的读钟，
尚未观测物理IRQ断言或最早异常prologue。entry→expired包含ROM预处理/槽扫描、
其它回调和可发生的抢占，不是纯CPU成本；due→entry也不能直接叫硬件timer误差。

release_observation支持显式0/1/2，分别报告记录完整性与dispatch_evidence_complete；
UNKNOWN可被如实解析，不能因此称匹配已证。下一有限实板须额外要求四个源目标均
关联当前timer1 dispatch，保留原CANCEL/all-normal与全部PCM FAIL门槛。

主机验证：3项实际C ASan/UBSan/LSan（原IRQ collector、源记录、真实hooks+work
组合）通过；时钟/IRQ/FSM/ROM仍是夹具，不是实板timer精度验证。23项Python测试
通过，含实际main参数/错误IRQ/越界/相邻数据/ROM表身份拒绝。原初fixture字段顺序、
main宏及clock计数范围错误/沙箱缓存只读失败均保留在source-dispatch-software-20261123-r1。
此前双ELF重新读取得到同一IRQ27/handler0x10aabc/priority6，仅为本候选的边界核对。
本节点尚无新SDK或硬件通过；下一直接两SDK/内存与最终链接审查、冻结有限两角色
候选，不追加另一批无关软件模型。缓存/r1/2ms/credit/无线参数及M0～M5不变。

### 2026-11-23 timer1派发取证：固定两角色2/2实板，质量仍FAIL

代码4ee68fb81b9586c0a1485566aa9297933077b9f9，冻结配置89165e10；
configs/pcm-source-dispatch.json。实际G305/T301→G301/T305各1轮，每端两段名义3s，
每轮40s仅UART观察，0重试，完成后未追加。双SDK分别93.79/92.99s退出0；482 C/H
快照匹配代码提交，Controller/Host成员payload不变，三处实际作业类型均224B。
所选静态SRAM173522B/RW166952B（较上一候选+600B），heap arena185344B；
OPEN所选2912B、prepare SRAM代码6542B不变。原IRQ hooks入口各32B不变，新增
entry/exit helper为32/16B；observe_deadline为48B不变。这些不是完整RAM、嵌套IRQ
栈、ROM调用上下文或WCET上界，观测新增的读钟/复制有实际开销。

| 轮次/方向 | 对端源实际生成 | 本端正式有效回调 | 本端数字消费 |
|---|---:|---:|---:|
| 1 T301→G305 | 600 | 420 | 420 |
| 1 G305→T301 | 609 | 226 | 226 |
| 2 T305→G301 | 600 | 365 | 365 |
| 2 G301→T305 | 610 | 294 | 294 |

2419生成=1379安全退休UNCONFIRMED+1030本地EXPIRED+10其它本地失败；TX完成成功及
取消均0。1305正式=1305消费，1051补零、内容/重复错误计数0。32个正式回调CRC32
按既定320B LE16 ramp独立重算一致；不是RF CRC/MIC或1305帧的完整原始载荷捕获。
补零仍未逐帧归因，差额不能统一叫空口丢失；观察窗/启动/STOP边界未给稳态丢包率。
八段实际源首末跨度2988642～3051182us；所有原始跨度在hardware-accounting.json。
8次正常DRAIN均非空，22尾帧全部消费，尾取消/过期0。STOP保留同通道再次START、
最终RELEASE/13原生资源0/公开池0/credit2、crypto worker退休有证据；完整应用、
SRAM、ROM dispatch表、TCM与注册槽读回匹配；两次一致性点读TaskCB25/11/BT1。
最终板上保留G301/node2、T305/node1候选，未据此声称自动恢复或1000次启停通过。

四板端观察各638原生事件均NORMAL，共2552；首事件live map和正常phase更新的原
检查通过。原冻结分析器两次重放均exit1、JSON与原control-result完全相同，两轮
总体质量仍FAIL。诊断继续门槛全部满足只允许完成预定第二角色，不代表原质量
判据通过；原CANCEL27失败、旧G305/T301第二代RX0现场原件不变，本轮未复现不是
修复。新RF CRC/唯一TX-RF-RX关联均0，309/E310/LA/I²S/第三方未操作或执行。

16个第二代首部源目标均匹配当前timer1 dispatch（IRQ27、handler0x10aabc），
四份SOURCE_RELEASE v2的dispatch_evidence_complete均为真。以下为同板TCXO样本，
due为源绝对目标，不是无线物理r1；entry在OsIntHandle hook，晚于硬件断言/prologue。

| 样本 | due→entry(µs) | entry→expired读钟(µs) | 读钟→producer(µs) | producer→生成(µs) |
|---|---:|---:|---:|---:|
| 轮1 T301 ticket301 | 682 | 18 | 882 | 154 |
| 轮1 T301 ticket302 | 699 | 17 | 800 | 149 |
| 轮1 T301 ticket303 | 775 | 15 | 812 | 152 |
| 轮1 T301 ticket304 | 841 | 11 | 858 | 148 |
| 轮2 T305 ticket301 | 2385 | 120 | 834 | 1046 |
| 轮2 T305 ticket302 | 19 | 13 | 2169 | 150 |
| 轮2 T305 ticket303 | 1481 | 21 | 338 | 142 |
| 轮2 T305 ticket304 | 646 | 13 | 881 | 157 |

对应8个G角色源样本due→entry为10～22us、entry→callback19～33us、callback→
producer80～101us。这里是有限有界前缀，不能写成所有T/G的分位、最坏值、物理IRQ
精度或板号因果关系。原timer首次挂载时刻没有随该token保留，due→entry还可能
包含晚arm；不能直接叫IRQ屏蔽或硬件timer误差。entry→callback含ROM槽扫描、
其它回调和可能抢占；callback→producer含原工作槽/任务等待，均非纯CPU成本。

同parent/stream/ticket/generated/post关联到原SERVICE_REJECT：上述8个T作业全为
本地EXPIRED，轮1均stage3，轮2前三个stage2、第四个stage3。选择/准备入口在源
目标后3224～6220us，距各自100ms业务期限仍93780～96776us；不能把它们解释为
业务100ms到期或空口丢失。G作业未落入有界拒绝前缀不代表已证原生接受。

下一优先核对T角色源准备→Host选择→发布的实际剩余收集预算与原业务planner输入，
复用这些同帧证据；若需区分晚arm/已挂载后等待，须取得同一token的arm证据。
不得从此表直接选新优先级、扩大缓存/credit或改r1/2ms，也不移动本地目标消除超差。
不把本轮当速度A/B或原生CANCEL/RX0根因修复。320B/BODY323/MIC4/align4/EM保护、
原地址恢复、安全退休，以及高格式低时延/AUTO和M0～M5全部要求不变，goal ACTIVE。

证据根artifacts/ws63-audio/source-dispatch-hardware-20261123-r1：
source-dispatch-prefix-{01,02}.json保存逐样本和原拒绝记录；hardware-accounting.json
保存总账、方向和32个独立CRC；两轮各126个冻结读者与当前已提交读者逐字节一致。
原始编排、测试夹具失败、UART、固件与replay全部保留。index包含2643文件/
255237413字节，SHA-256为
93d01917cd065c1e38f0fd07059dd53e7f8fc16c9f4ab9d6f8cb841bdebad75b。
110个派生Python缓存、索引自身及后生成的核验文件明确排除，哈希只证明列出文件。

node1签名固件5baaedad26d1a344fa82d9f1a973f7bdfa23082b174ff94998380bf16e704ae3；
node2为71a47d57af27eac5fea445710126acbcf816f83156888fcda959a9f1ee385b6f。
实际应用烧录/全范围读回[0x230000,0x3db000)，烧录未写启动器/校准/NV/eFuse。
仓库根只读复现（不烧录/复位）：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-dispatch-hardware-20261123-r1/source-dispatch-evidence-index.json
```

同根accounting-driver.py重算派生总账，不改原UART/FAIL；重算后再次核上述索引。
完整SDK argv在source-dispatch-sdk-20261123-r1/processes.json；不要用已结束的
matrix-plan或hardware-driver.py自动重跑这2轮。3项实际C消毒器/23工具、双SDK、
2轮实板以及未执行RF/第三方/长测分开报告，局部记录完整不等于PCM工程完成。

### 2026-11-23 选择结束的期限复核：明确缺陷与最小修复（尚未实板）

接0a37e192，不重新测先前微优化。实际ws63_service_timing_submit在调用collection
selector之前读observed，完成后已读selected，却仍只用observed判断窗口。轮1
T301第二代ticket304：observed6544455、cutoff6544884、selected6545401；选择结束
已超517us，仍进入publisher，native entered6545555/eligible6545646，最终在复制
前拒绝。该额外发布工作可避免；同批其它7个T拒收并不都满足这个具体条件，不能
把这处缺口说成全部1030次EXPIRED或旧RX0的根因。

修复复用原selected读钟，无新增clock/队列/PCM池/重试：只有原selector成功时，
先检查selected非零且不早于observed，再检查selected<=原choice.through_us。
超窗保持原target/receipt并在SELECT阶段返回TIMEOUT；时钟无效返回DATA。恰好等于
cutoff不提前拒绝，publisher/native仍必须重新验证窗口、父连接、安全、容量、
credit及复制/发布后时间，不能据一次准入保证后来成功。窗口和100ms业务期限不变。

checked/late/invalid使用有饱和标记的计数；在原source_start安全边界随原流统计复位。
SERVICE_SELECTION_FRESHNESS v1仅在原退休任务输出；manifest声明
pcm_selection_freshness_version1。checked=accepted+publish_refused+late+invalid
单独对账，饱和/缺证据拒绝观察通过。未改旧receipt的entry_late/clock_late语义。
新读者以同slot/parent/stream/ticket的SERVICE_REJECT_FRONTIER分类选择超窗/时钟无效，
缺少新scope或错误边界不能制造通过。旧scope/旧FAIL保留，四份既有板端receipt JSON
与各自126份冻结读者中的原函数逐字节对应结果相同。

主机2项实际C ASan/UBSan/LSan通过：原服务路径及新publisher门前测试；覆盖双方向、
cutoff前/等于/之后、选择中长等待、零/逆序时钟，确认已过期时publisher0调用且
无输出window改变，NO_CREDIT无重试。时钟/Controller/publisher仍为夹具。55项工具
测试通过；初始CMake目标未生成及新scope把字符串错放数值字段的夹具错误日志保留。
证据selection-freshness-software-20261123-r1。本节点无新SDK/HIL通过。下一直接
双SDK/原生和内存检查、固定两角色各一轮有限实板（每端两段名义3s、40s只观察、
0retry、原native/content/map/resource故障门保留），不以本检查代替完整预算和性能修复。
保持cache/r1/2ms/credit/PHY/时隙与高格式低时延/AUTO/M0～M5不变，goal ACTIVE。

### 2026-11-23 选择结束期限检查：双SDK与固定两角色实板完成，质量仍FAIL

代码e71a539a6492fb5dae3b5b99d76be3c9d436d344，冻结
25e65af155d1182fb2fbdd32dd2ca8c412342f35；配置
tools/ws63_audio/configs/pcm-selection-freshness.json。不是再次调整周期、优先级或复制顺序：
只修复前述已选窗口关闭后仍进入publisher的具体缺陷，沿用原selected读钟和窗口。
两SDK分别92.39/96.88s退出0；483 C/H快照与代码提交一致，仅四个生产C/H改动，
Controller/Host成员payload不变，三处真实作业类型均224B。所选静态SRAM173538B、
RW166968B（各比上一候选+16B），heap arena185328B，所选OPEN2912B、prepare SRAM
代码6542B不变。不是完整RAM、动态峰值、嵌套IRQ栈或WCET上界。

固定G305/T301→G301/T305各1轮，0retry，实际2/2完成后没有追加；每端两段名义3s源，
每轮40s仅UART观察。应用写入/全范围读回仍[0x230000,0x3db000)，备份身份已核，
未写启动器/校准/NV/eFuse。用户已明确301/305/309可烧写并保留候选，本轮只操作301/305。

| 轮次/方向 | 对端源实际生成 | 本端正式有效回调 | 本端数字消费 |
|---|---:|---:|---:|
| 1 T301→G305 | 597 | 177 | 177 |
| 1 G305→T301 | 608 | 457 | 457 |
| 2 T305→G301 | 600 | 463 | 463 |
| 2 G301→T305 | 604 | 227 | 227 |

2409生成=1391安全退休UNCONFIRMED+1005本地EXPIRED+13其它本地失败；TX成功完成与
取消均0。1324正式=1324消费，1008补零，内容/重复错误计数0。32个正式回调CRC32按
既定320B LE16 ramp独立重算一致；不是RF CRC/MIC或所有1324帧的完整原始载荷捕获。
补零仍未逐帧全部归因，差额不统一叫空口丢失；这些含启停边界的短测不作稳态交付率。
八段源实际首末跨度2987204～3039934us，逐段值保存于hardware-accounting.json。

8次正常DRAIN均非空，22尾帧全部消费，尾取消/过期0。STOP保留同通道再次START、
最终RELEASE、原13资源0/公开池0/credit2和crypto worker退休通过原检查；整应用、
SRAM、dispatch表、TCM/注册槽读回及两次一致性TaskCB25/11/BT1核对通过。结束保留
G301/node2、T305/node1的e71候选。不是1000次启停或异常自动恢复验收。

两端轮1各638、轮2各632原生事件，共2540均NORMAL；原首事件live map/phase检查
通过。两轮原冻结分析器重放exit1、JSON与原control-result完全相同，原整体质量
均FAIL。诊断安全门满足只允许完成预定角色矩阵，不豁免质量/时延判据。

新SERVICE_SELECTION_FRESHNESS只保留各板最后stream2，不能外推到全部八段源：

| 轮次/板角色 | checked | 选择结束超窗late | invalid/saturated |
|---|---:|---:|---:|
| 1 T301 | 138 | 31 | 0/0 |
| 1 G305 | 282 | 14 | 0/0 |
| 2 T305 | 275 | 6 | 0/0 |
| 2 G301 | 217 | 60 | 0/0 |

四份scope共912次检查、111次late，均按accepted+publish_refused+late+invalid对账。
该111只是stream2分账，不是1005次全流EXPIRED的完整原因拆分；新拒绝也不是接收成功。
有界拒绝前缀中，以下三例按parent/stream/ticket/slot连接原receipt、frontier、reject
及native缺席记录；均observed尚在窗口内、selected已过cutoff，stage2/flags3/result-8，
native read=-3且全部native身份/时刻为0。证明此路径没有继续进入publisher/native。

| 轮次/板/ticket | target | observed | cutoff | selected | 选择结束超窗µs |
|---|---:|---:|---:|---:|---:|
| 1 T301/301 | 331 | 6513011 | 6513333 | 6513896 | 563 |
| 2 T305/406 | 430 | 7479622 | 7479990 | 7480472 | 482 |
| 2 G301/307 | 330 | 9737593 | 9737789 | 9738575 | 786 |

这些数值是同板TCXO软件边界，非物理r1/空口/纯CPU时长。旧SERVICE_REJECT渲染在
flags3时将target/after/through打印为0；原C已经保存选择窗口，真实target/cutoff用
SERVICE_SDU_RECEIPT取得，不把渲染0误判成未分配窗口，也未中途修改旧输出契约。
zero_last.counter仍依赖flags4，不能据本轮声称全部补零逐帧闭环。

结论限于修复并实测证实这处“选择后再检查期限”的行为。没有交替原版/修复版性能
对照，不能把1324相对旧1305的差额归因于本修复；其它本地EXPIRED、任务/IRQ等待及
旧RX0/CANCEL27仍独立未结案。本轮未复现旧故障不等于根因修复。下一沿同帧证据继续
源→Host选择/发布与业务planner的实际预算闭环；不移动r1/2ms、不改缓存/credit/时隙，
不以追加微优化候选替代根因验证。高格式低时延/AUTO、安全恢复、普通SLE、角色长测
及M0～M5继续未完成，goal ACTIVE。309/E310/LA/I²S/第三方本轮未操作或执行；新RF
CRC包数及唯一TX-RF-RX关联均0，校准E2E未验证。

软件2项实际C消毒器、55工具测试、两SDK、2轮实板分别报告；软件时钟/Controller/
publisher仍有夹具。四旧receipt JSON结果不变。保留初始CMake目标未生成、旧fixture
字段错误及本次accounting脚本不完整字段列表错误，修正脚本后原UART/FAIL不变。

证据根artifacts/ws63-audio/selection-freshness-hardware-20261123-r1：
hardware-accounting.json含总账/32CRC/三例逐帧窗口；hardware-closeout.json保留方向、
逐流、STOP与重放；review-{01,02}.json保留原门槛及新scope。两轮各126份冻结读者与
e71提交的工具逐字节一致。原固件、UART、编排及失败输出全部保留，索引2640文件/
269914519字节；110个派生缓存、索引自身及后生成核验文件明确排除。
索引SHA-256：e0a7718b8f806053b01fea24ebf20e9b2db0b164e62547459973235fbcc7924f。
只证明列出文件完整，不证明全部观测覆盖或标准互通。

node1签名固件8663e24d2e4dc0caa7c156d2b00f4ed3b863c0173420cdd86a052a13a20f3b7c；
node2为ed9a8ef9422746ad0d4e4f62f8d97bdf3667ea65ecf2f83a01c2ba674be7cb14。
SDK完整argv在selection-freshness-sdk-20261123-r1/processes.json；已结束的硬件矩阵
不自动重跑。仓库根只读复现（不烧录/复位）：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/selection-freshness-hardware-20261123-r1/selection-freshness-evidence-index.json
python3 artifacts/ws63-audio/selection-freshness-hardware-20261123-r1/accounting-driver.py
```

后者只重写派生JSON，总账由原日志、冻结读者与代码提交身份核对；重算后再次核索引。

### 2026-11-23 定时器挂载与派发分账：具体缺证据已补，待SDK和固定实板

接aada9f35，不重跑旧COPY-first/O3/优先级/相位矩阵。现有SOURCE_RELEASE/DISPATCH
已知同token的首次回调和包含它的timer1入口，但没有该token的真实挂载起止边界。
此前due→entry2385us不能直接命名为IRQ屏蔽，也可能包含Host很晚才调用timer_start。
现有deadline.armed_us在替换旧定时器之前采样，且后续会覆盖，不能代替同帧证据。

本节点在原ws63_native_deadline_at的uapi_timer_start前后各读一次TCXO，只有成功后
在仍排除IRQ的原路径复制generation/token/due/begin/return/原wait。失败不发布成功
挂载，重复同due不再挂载，不调整原wait/50us下限、绝对目标、源phase、回调或通知。
元数据观察不影响媒体结果；无效时钟标记invalid，不能授权收发。该观测有真实开销。

work复用一个当前arm记录，在原expired→observe_deadline按generation/token/due
全匹配后复制进原首次fire缓存和原first4源job；没有新任务/定时器/PCM队列。release
由64B变88B，预计目标job224→248B，须由最终ELF独立核对。源码源release v2/dispatch
v1语义保持；新manifest pcm_source_arm_version1与冷输出SOURCE_ARM v1单列契约。
ISR不打印、不执行应用；旧代次/不同token/不同due不得借用其它挂载边界。

读者分别给出挂载开始已到期、API返回已到期、API返回在目标之前及UNKNOWN，保留
原signed margin。requested_return_to_dispatch_us只是“entry-return-wait”残差，
不是硬件定时/IRQ/WCET误差界。clock起止、ROM内部计时、IRQ prologue仍有边界，
不能仅由该残差给Controller或硬件定罪。实际硬件若已按时挂载仍迟派发，才继续追
同一token内部timer更新/IRQ等待；若挂载已晚，优先追其原Host前置工作。

软件4项实际C消毒器通过：原timer生命周期、原work首次fire缓存、实际IRQ hooks/
源所有权以及成功start边界；包含非零start API耗时、过期50us挂载、不重复同due、
失败start、取消、跨代次/跨token/重复首次fire、无效时钟/IRQ上下文等。timer/IRQ/
kernel/clock仍为夹具。16工具测试通过，四份e71实板release JSON与各自冻结读者
相同，旧version0不要求新日志。初次测试目标遗漏既有SOURCE_BUDGET/POST_PHASES及
R1宏的两次编译拒绝保留在source-arm-software-20261123-r1，没有删除生产所有权保护。

下一直接两SDK/最终ELF和内存审查，冻结单候选G305/T301→G301/T305各一轮，每端两段
名义3s、40s仅观察、0retry；保留原native/map/content/resource/整映像/TaskCB门槛。
不以观察数据完整冒充质量通过。缓存/r1/2ms/credit/PHY/时隙及原高格式低时延/AUTO/
安全恢复/SLE/长测和M0～M5不变；此软件节点尚无新SDK/HIL/RF成功，goal ACTIVE。

同节点SDK首端r1的C编译/链接/打包完成，但最终audit拒绝，保留原SDK exit1且未烧写：
编译器将函数内多次TCXO调用共用一个函数尾部的单指令j16，三个jal链接到该函数内
尾部。初版审计仅查直接符号，漏掉真实前/后读钟。按实际指令补精确解析：只认同FUNC
内链接到已存在的单条clock tail，不推断间接调用/任意调用图；错误目标、非链接branch
及其它函数均不算。18工具测试通过，实际r1 ELF新审计所有检查通过；生产C不变。
旧arm=False历史ELF审计JSON仍相同。接续r2 SDK保留r1原失败，不把新审计成功伪写成
原SDK exit0；不因该工具修正改变原调度、PCM及硬件判据。

### 2026-11-23 同token挂载实板判别完成：晚挂载与回调后等待并存

生产C节点e1a63edc，实际候选源码9fec77fd556f523beedc8a3154bcc12a98e0b9c9，
冻结18e981cc；配置tools/ws63_audio/configs/pcm-source-arm.json。两端r2 SDK分别
92.03/92.84s退出0，483 C/H与提交一致，Controller/Host成员payload不变。三处实际
job均248B；所选静态SRAM174154B/RW167584B（比e71均+616B），heap184704B，
OPEN所选2912B、prepare SRAM代码6542B不变。这些不是完整RAM/动态峰值/IRQ栈/WCET。
首端r1审计失败、原输出及未使用固件全部保留，没有把新审计成功改写成原SDK成功。

固定G305/T301→G301/T305各1轮，0retry，完成2/2后未追加。每端两段名义3s，实际
源首末跨度2988522～3051778us；每轮40s仅UART观察。仍16kHz/LE16/mono、320B/10ms、
BODY323/MIC4/align4，缓存、r1、2ms、credit、源相位、PHY与时隙未调整。实际应用
写入/完整读回[0x230000,0x3db000)，原双读备份核对，未写启动器/校准/NV/eFuse。

| 轮次/方向 | 对端源生成 | 正式有效回调 | 数字消费 |
|---|---:|---:|---:|
| 1 T301→G305 | 589 | 292 | 292 |
| 1 G305→T301 | 609 | 328 | 328 |
| 2 T305→G301 | 597 | 431 | 431 |
| 2 G301→T305 | 608 | 197 | 197 |

2403生成=1367安全退休UNCONFIRMED+1017本地EXPIRED+19其它本地失败；TX成功完成与
取消0。1248正式=1248消费，1092补零，内容/重复错误计数0。32个回调CRC按既定LE16
ramp独立重算一致，不是RF CRC/MIC或全部帧的原始载荷捕获。差额/补零仍未全部逐帧
归因，不能统一叫空口丢包；启动/停止边界和源跳帧也不能作为稳态交付率样本。
8次正常DRAIN中7次非空，16尾帧全消费、尾取消/过期0。STOP保留通道再次START、
最终RELEASE、原13原生资源0/公开池0/credit2、crypto worker退休、整应用/SRAM/
dispatch表/TCM/注册槽回读及两次一致性TaskCB25/11/BT1检查通过。结束保留G301/node2、
T305/node1候选。不是安全恢复、1000次启停或长期运行验收。

轮1每端635、轮2每端636原生事件，共2542均NORMAL，原首事件live map及phase更新
检查通过。两轮各126个冻结读者均与9fec工具一致，重放exit1且JSON与原结果完全
相同；两轮原总体质量仍FAIL。全部诊断安全门只允许完成预定矩阵，不豁免质量门。
新RF CRC及唯一TX-RF-RX关联均0，校准E2E/第三方未验证，309/E310/LA/I²S未操作。

四个最后stream2的SOURCE_ARM/RELEASE/DISPATCH共16个样本，均按parent/stream/
ticket/post及timer generation/token/due匹配，API墙钟5～10us。13次在目标前返回，
timer1软件入口晚于目标18～27us；另外3次实际触发token在目标后才开始挂载：

| 轮次/板/ticket | 开始已晚µs | 返回已晚µs | 入口已晚µs | entry-return-wait µs | 同ticket本地TX结果 |
|---|---:|---:|---:|---:|---|
| 1 G305/308 | 814 | 823 | 878 | 5 | SELECT超窗拒绝 |
| 1 G305/309 | 704 | 712 | 771 | 9 | native提交接受，空口未确认 |
| 2 G301/307 | 1032 | 1040 | 1533 | 443 | clock工作后已超窗拒绝 |

这是最终触发该回调的成功start，不证明该source目标此前从未挂载/取消/替换。50us
过期下限未改；entry-return-wait为软件API边界和请求参数残差，不是硬件安装时间、
IRQ等待精确上界或纯CPU成本。443us的具体内部取数/IRQ/任务责任仍未知。
晚挂载的三帧中一帧native仍接受，因此晚挂载不等同于本地失败，更不等同空口丢失。
反过来，13次提前返回中仍有两例本地拒绝；以下同帧边界指向回调后等待和Host前置工作：

| 轮次/板/ticket | due→入口 | 入口→回调 | 回调→producer | producer→生成 | 生成→Host | Host→完整SDU接入 |
|---|---:|---:|---:|---:|---:|---:|
| 1 G305/307 | 25 | 23 | 2071 | 156 | 191 | 1883 |
| 2 G301/308 | 23 | 27 | 3148 | 145 | 162 | 1326 |

单位均µs，同板TCXO。两帧在原完整SDU接入已超条件收集窗口；不是100ms业务期限到期。
表中Host→接入含原session刷新/pre-TX ingress/core前置工作，回调→producer含等待/
抢占/所有权，不称纯计算或连续占CPU。完整16份加法分账、源job、relay、receipt和
native/拒绝证据见hardware-accounting.json；这不是从相邻ticket猜同帧。12个有界
源帧native接受、4个本地拒绝，不代表其它2387帧已逐帧归因。

四份最后stream2选择后检查共881次，其中late102、invalid/saturated0，按原scope
分账通过；四例新SELECT门前拒绝有同ticket窗口及native缺席证据。不外推到全部
八段源/1017次EXPIRED，也不把新拒绝算成功。旧zero_last的flags4边界仍在，不能
据此关闭补零全量归因。未做交替性能A/B，不据本轮1248与前轮1324差额推断观测性能。

本节点关闭的是“无法区分实际触发token晚挂载与按时挂载后等待”的具体观测缺口。
有限前缀没重现早期T角色2ms入口迟到，不证明旧现场已修复。旧RX0/CANCEL27、Host
迟到、UNKNOWN、TX UNCONFIRMED继续独立未完成；新增观测有真实开销，不据样本给
硬件或角色普遍定性。下一优先复用这些同帧证据处理回调后producer等待、串行Host
前置工作及其业务预算，不继续堆定时器静态分析或重复旧优先级/计算变体。正常协商
预算与真实执行闭环、高格式低时延/AUTO、安全恢复、SLE/长测及M0～M5仍ACTIVE。

证据根artifacts/ws63-audio/source-arm-hardware-20261123-r1：hardware-accounting.json
包含总账/32CRC/16个同token及TX身份关联；hardware-closeout.json、review-{01,02}.json、
原始UART/固件/回读/所有失败与编排均保留。封存3727文件/353456732字节，110个派生
缓存、索引自身及后生成核验文件明确排除；索引SHA-256：
eec7fbff75becf49b908e112104992396eabe236b79e4336e3a1834bd66bc217。
哈希只证明列出文件完整，不证明标准互通、完整观测覆盖或音频goal完成。

node1签名固件1be1da5c746225b5b8f1b3a4e0b521bdaec7d0245c4e08aa95741f96894ec76e；
node2为fe8637c4aa5270848896b3f66821f1e742299d993bb95cadd464e1eedea3c551。
4项实际C消毒器/18工具测试、2个r2 SDK与2轮实板分开；r1原失败不是通过。
SDK完整argv见source-arm-sdk-20261123-r2/processes.json。已结束的硬件编排不自动重跑。
仓库根只读复现（不烧录/复位）：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-arm-hardware-20261123-r1/source-arm-evidence-index.json
python3 artifacts/ws63-audio/source-arm-hardware-20261123-r1/accounting-driver.py
```

第二条仅重写派生JSON，不改原UART/FAIL；重算后再次核索引。

### 2026-11-23 接续既有空闲TIMEOUT保护，保留CANCEL观测（待SDK/实板）

接ec25d467，先排除一个候选：现有audio_ws63_host_flush_submissions已经在同锁内
检查8个TX槽，空队列时不执行完整session/core/RX，因此不能把空flush调用名直接
算成一次重复完整轮询。本节点没有删除该入口或其提交前STOP/安全/credit/容量复核。

当前源作业前2～3ms等待仍待归因。现有LOS_EventRead一tick超时后总会完整kick，
即使没有通知且已有有效未来source/RX/sink定时器；source-arm末轮TX_WAKE累计656次
TIMEOUT不是656次活动流冗余，不能这样推断。默认OFF idle-timeout保护已在前文完成
实现/模型，2026-11-21第一次硬件却在PCM之前失败、skipped0，故活动流效果从未测到。
现在复用它，不重做实现、不加媒体池/任务/信用/新计时框架。

保护仍仅处理真实EventRead TIMEOUT，bootstrap/通知走原kick。只有原post-flush提供
当前post的真实定时器租约、未来<=10ms、公开队列/完成/STOP/故障均静止、dirty0等
全部鲜活复核通过才skip；到期/未知一律原fallback。不是延长媒体期限或禁用定时器。
原R1/2ms/cache/PHY/时隙/source phase不变，任何收益要由预定A/B实板测量，不能先宣称。

首次新SDK在CLI阶段被旧native-cancel-source隔离规则拒绝，未编译或烧写，原exit2/log
保留于idle-resume-sdk-20261123-r1。不能为试验删除CANCEL记录/放宽native故障门。
核对CANCEL路径仅复制本组件节点到固定观测记录、仍调用原取消路径；idle保护只在
任务空闲租约上减少fallback，二者不共享媒体所有权/配置。仅允许显式新manifest组合
pcm_idle_cancel_observation_version1：normal STOP、native event-source、source release2/
arm1必须齐全，原strict RX/prepared/source-slack及其余隔离检查保留。该字段不在线上。
两端必须同声明；没有新版本、丢原安全观测或混入其它策略仍拒绝。旧0配置结果不增字段。

实际3项既有C消毒器复验通过（timer/work、endpoint offer、platform/coordinator），
37相关工具测试通过，原两个实板reader/新前缀工具不改。kernel/timer/service仍有夹具。
组合fixture最初未携带完整normal STOP/fault-history字段被既有校验逐项拒绝，错误和
修正后输出都保留，没有删生产校验取得通过。当前真实双manifest的显式组合校验通过。
生产数据面C修改0；下一B双SDK、最终ELF与A代码身份核查后，冻结固定四轮ABBA，
G305/T301的A→B、G301/T305的B→A，每端两段名义3s/40s仅观察/0retry；首真实故障
即停，skipped0报未触发。保留原质量FAIL，候选默认不推广；不以此替代恢复/RF/安全/
普通SLE/高格式低时延/AUTO/长测或M0～M5，goal ACTIVE。

接续同节点：r2 SDK在component.cmake的旧同类隔离规则处拒绝（配置阶段、C编译尚未
开始），保留exit1。将同一显式组合要求落实到真实SDK CMake入口，并由build_audio
只在两个选项同时启用时派生私有环境标记；未增加数据面编译分支或改变原CANCEL路径。
新增测试实际执行该CMake片段，缺normal STOP/event/source/arm依赖及原strict RX/
prepared/source-slack逐项拒绝，旧单独CANCEL仍允许。38相关工具测试通过，原3项C
结果不变；r1 CLI/r2配置拒绝都不写成SDK成功，接续r3构建。仍未开始本次硬件矩阵。

本固定矩阵实际执行到A轮1后，B轮2的采集CLI在打开串口/发送采集复位之前拒绝：
control_campaign的显式字段列表漏传manifest已有的组合/release/arm版本。原A轮总体FAIL、
B轮exit2和原driver停止状态不改；两板已按原构建/flash receipt补齐资源静止/CPU恢复。
B烧录自启动期间的活动没有选定UART，源时长和交付不能推断为0，也不能作正式B结果。
将三个字段仅在manifest显式声明该组合时原值传入expected_boards；不补默认值伪造
声明，旧A/历史JSON不增字段。新增真实capture入口测试穿过该字段列表，缺声明/缺arm
在任何Session/设备操作前仍拒绝。39相关工具通过，生产C和冻结A/B字节不变。
修复后另行冻结剩余B/B/A预定映射，保留原中止矩阵；首个B复用当前已写映像并完整
回读，不再次烧录。不是失败媒体轮重试或追加成功样本：此前B正式采集尚未启动，
任何真实native/media故障仍终止后续。原四槽目标/每槽两段名义3s/0通信重试不改变。

接续只读工具节点：剩余首个B已实际采集，但旧retired_task_owners默认只允许idle0，
在读取目标前拒绝idle1。原round-01.json仍为priority-check-failed-no-later-round、
safe=false/进程exit2，原PCM质量FAIL不改。该拒绝不是已观察到的任务优先级错误。
新增显式--retired-idle，仅接纳完整idle/CANCEL声明；原整映像/13资源/公开池/credit/
TaskCB身份与25/11/BT1优先级/两次空工作进展检查不变，另要求两次实际idle token、
invalid/saturated及deadline active/armed/fault六项全0。无复位/烧录/写RAM或媒体重跑。

同boot补证retired-idle-supplement-01/readback.json两板通过，T301 posted/executed
47828→47838、G305 48432→48442，六字段均0。same-boot-review-01.json用原UART/
资源/整映像和补证重新核对全部原诊断门及passive-timeout；checks全部为真，原中止
状态和质量FAIL保持。首个补充review漏读未执行的passive_timeout阶段产生KeyError，
原log/script保留；修正版只读重算该阶段，不补造记录或删门。

46项相关工具测试通过（owners-composition-all.log），与前39项重叠，不相加；此前
3项实际C/两r3 SDK分开报告。当前只完成原A、B各1次G305/T301真实通信：B中两板
HOST_IDLE_TIMEOUT checks348/657全部state拒绝、skipped0，保护未触发，不能宣称
减少等待或性能提高。state包含多个前提，现有计数不能唯一归因；不为制造触发改门。
补证仅允许接续原定G301/T305的B→A两槽，不重跑已失败/已采集媒体。证据根为
idle-resume-continuation-hardware-20261123-r1；完整goal、高格式低时延/AUTO及M0～M5
仍ACTIVE，候选默认OFF。

### 2026-11-23 空闲TIMEOUT固定ABBA实板结果：保护未触发，不推广

接958162da/2bc0dfad的显式组合、a88a4f29真实采集元数据修复和49ead054只读退休
补证。e6b74ff6原四槽与4d2b3a4e剩余槽冻结，最终仅完成原定四次真实通信：

| 原槽 | 固定角色 | 模式 | 生成 | 正式回调 | 数字消费 | 补零 | 原质量结果 |
|---|---|---|---:|---:|---:|---:|---|
| 1 | G305/T301 | A，原source-arm候选 | 1203 | 634 | 634 | 519 | FAIL |
| 2 | G305/T301 | B，既有idle保护 | 1203 | 592 | 592 | 592 | FAIL |
| 3 | G301/T305 | B，同一映像交换板号 | 1200 | 600 | 600 | 588 | FAIL |
| 4 | G301/T305 | A，原source-arm候选 | 1207 | 621 | 621 | 530 | FAIL |

每端两段名义3s源，16段实际首末跨度2.987053～3.051306s；40s是每轮UART观察窗，
不是持续PCM时长。生成合计4813=退休UNCONFIRMED2757+本地EXPIRED1981+其它失败75，
completed/cancelled0。正式/消费累计均2447，内容错误/重复0，补零2229；64份正式
回调CYCLE_SAMPLE独立按node/stream/frame重建320B斜坡CRC匹配。计数相等不等于已
具备全部帧消费时刻关联、逐次补零归因或端到端时延证明；不把差额命名为空口丢包。

16次DRAIN中14次非空，39帧已交付尾帧沿原轴消费，尾部取消/过期0；正常STOP保留/
再次START/最终RELEASE被观察。5088个保存的原生事件全NORMAL，首8事件live-map/
MCS描述符/父代次、13资源/公开池0/credit2/安全worker、整应用及SRAM/TCM/派发表
实际回读和TaskCB身份/优先级核对通过。有限四轮不关闭历史RX0/CANCEL27或异常恢复。

B的四份**boot级**ledger分别为T301检查348/offer1436、G305检查657/offer1690、
T305检查331/offer1463、G301检查646/offer1683；合计1982检查/6272 offer，skipped0，
全部进入state拒绝，dirty/lease/clock/invalid/saturated均0，退休hint0。ledger不是
逐帧或纯活动流计数，offer也不等于保护曾生效。state含pending/token/post及公开
状态等多个条件，当前数据不能唯一确定哪一项拒绝，更不能据此删除保护条件。
**本候选没有建立减少冗余fallback、降低等待或提高交付率的证据，继续默认OFF。**
A/B两角色各仅一轮有限重复，不能用表中方向差额推断性能或随机波动的根因。

32份最后stream2前四源作业完整关联timer token/start括号/实际派发：20份start
返回早于due，12份开始时已晚，均非全部4813帧覆盖。所有八份最后stream2选择
检查合计1729/late151，invalid/saturated0；8个同ticket SELECT拒绝证实未下交native。
原A槽1/G305 ticket305按时挂载：due→派发23us、派发→callback27us、callback→
producer2290us、producer→生成125us、生成→Host157us、Host→完整SDU接入1888us，
最终本地拒绝。另ticket304的callback→producer1942us。是同板墙钟分账，含等待/
抢占/所有权，不称纯CPU、无线故障或最坏上界；B未实际skip，不能算该等待的修复。
下一仍优先处理已测源→producer/串行Host→完整接入预算，接回原business planner；
不盲增队列、不移r1/门槛、不再追加同候选轮次制造“触发”样本。

软件/构建独立记录：3项既有实际C消毒器通过，timer/kernel/service仍是夹具；
46相关工具测试通过（包含前39项，不相加）；两r3 SDK分别96.350/96.129s exit0。
r1 CLI/r2 CMake构建拒绝与fixture失败保留。483 C/H快照一致，作业三处实际248B，
A/B只切既有idle编译开关与显式组合声明，没有修改生产数据面C源码。所选静态SRAM
输入A174154/B174226B，RW167584/167656B，heap184704/184640B；OPEN2912/prepare6542
不变。这是部分链接分账，不含完整厂商栈/动态峰值/EM/IRQ栈/WCET，不能写成全机界。

两个中止编排保持原样：原矩阵B烧录后的采集CLI拒绝在Session前，自动boot活动无
选定UART，不能报源0s；原矩阵exit2、剩余编排首B的owner工具exit2/原safe=false均
不改。后者同boot只读补证与原门的独立review另存，才接续原未执行的两槽，未重新
采集任何已有媒体轮。最后remaining-processes两个进程exit0，只说明原有限诊断门
通过，不覆盖两个原中止进程。closeout第一次漏原freeze文件路径产生的离线错误
也保留，修正只引用原H根证据；四份冻结reader独立重放均与原control-result相等。

固件身份：A复用上节两个source-arm-r2签名哈希；B node1为
995618e42d2d79f20efd8151fb9d93d61dd6ff66dd95bcf4dcfc517b712250e0，node2为
131d2bb3b2e860a29f1bf8ec2248f6c9a2aacf178e039c0db3dcd50330ab293f。
实际应用自己的完整扇区回读A[0x230000,0x3db000)、B[0x230000,0x3dc000)，不是假定
A未写的B尾扇区为FF。原4MiB备份哈希重核；保留最终G301/node2、T305/node1的A，
正常RELEASE/CPU运行。按当前授权保留候选，不恢复原厂应用；309/E310/LA/外设未操作。

证据根artifacts/ws63-audio/idle-resume-evidence-20261123-r1，hardware-closeout.json
与hardware-accounting.json引用原A及续B/B/A、同boot补证和所有原中止/失败。封存
6506文件/557969071字节，228项pycache/pyc、索引自身及后生成核验文件明确排除。
idle-resume-evidence-index.json SHA-256：
ba36f82d7e56428fdacc5e4b83a00d41f2a90b4cb274eba2e60156965bb4b7ef。
哈希仅证明列出文件完整；本轮RF CRC包0、唯一TX/RF/RX关联0、校准E2E/第三方未执行。
原始UART/固件/回读/离线失败/软件二进制与命令在索引中，正式工具仍在tools/ws63_audio。
仓库根只读复现（不烧写/复位）：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/idle-resume-evidence-20261123-r1/idle-resume-evidence-index.json
python3 artifacts/ws63-audio/idle-resume-evidence-20261123-r1/accounting-driver.py
```

第二条只重写同值派生JSON，不改UART/FAIL；可随后再核索引。完整标准封装责任/RF、
源/Host调度迟到、逐帧补零、TX UNCONFIRMED、资源异常恢复、安全/SLE/长测、高格式
低时延/AUTO及M0～M5继续未完成；本节点不放宽原质量、校准时延或持续运行门槛。

### 2026-11-23 native RX通知消费：原子FIFO空确认（软件节点）

接9e1fb794；上轮为实板PROGRESS，本轮先确认无活动音频/烧录/SDR进程，原21项无关
工作树改动不动。未重复空idle/O2/SRAM/优先级矩阵。已有同帧记录仍不能唯一解释
全部callback→producer等待；session安全/父连接/时间/资源检查不能据墙钟直接删除。

发现独立可复现的通知消费缺口：execute入口把work.dirty全部清0，但有界native RX
poll未必排空FIFO；反过来，当前callback中到包并已排空的RX位仍可留到callback后，
引起一次重复Host调用。原one-tick fallback仍在，所以不称永久丢包，也不把它当作
4813帧差额或2ms等待的唯一根因。新默认OFF --pcm-rx-wake-drain只修改这个通知契约：

- execute入口保留RX位16；其它位沿用原每次调用消费的语义。
- ws63_native_iob_poll_budget原callback返回、记录退休、polling归零后，在同一IRQ
  排除内确认**整个全局FIFO** used0且borrowed0，才由实际Host工作槽确认清RX位。
  预算耗尽、另一binding有包或回调借用都不构成空证明；不按当前stream空就清全局位。
- 原kick_notified入口只跳过已无任何reason的陈旧事件；bootstrap和真实TIMEOUT
  保持原full kick，TX退休/提交/deadline/control位1/2/4/8不被RX确认清除。
- configure/stop/取消/单调publication与原队列/所有权路径保持；错任务/ISR/未执行
  槽/生产者借用不得确认。IRQ在确认后到包照常发布新RX位及原Event，不分配新队列。
- 28B boot计数只在原退休后报告WORK_RX_DRAIN，cleared/empty_wakes仅说明通知行为，
  不是SDU数量、纯CPU成本、实时上界或媒体成功。ISR不打印、不调用应用。

没有修改PCM/BODY/头部、align4/EM保护、credit、cache、r1/2ms、源相位、PHY/时隙或
任务优先级。CLI/实际SDK CMake/两端manifest显式同版本准入：retained relay、BODY、
normal STOP、event/CANCEL观测必须齐全；idle及其它锁/时钟/续办策略排斥。旧0模式
不增报告字段，原A/B两份完整FAIL已用新读者回放核对（见软件证据，非重跑设备）。

实际native ISR/FIFO/callback custody + 实际work lease/Event组合测试通过，覆盖
16种其它reason、零/一记录预算、回调入队、其它binding、确认后新IRQ、取消及上下文
拒绝；另3项原native/提交通知/checked RX-handoff回归通过，ASan/UBSan/LSan启用。
kernel/FSM/ROM/EM/时钟仍是夹具，不是板端时序或标准RF证明。首次ccache沙箱拒绝、
第二连接LM身份夹具遗漏、入口清RX导致剩余队列失去显式reason的原失败，以及新CLI
白名单漏项均保留；未删关键断言/生产门槛，修复后4项C、32项相关工具通过。

软件证据artifacts/ws63-audio/rx-wake-drain-software-20261123-r1，包括实际命令/原
失败、修正结果及旧JSON回放。本节点尚无新SDK/硬件通过结论；下一直接两SDK/最终
ELF及静态内存审查，冻结有界同参数两角色实板，不以软件结果结束当前PCM目标。
保护若未触发则仍报未触发，原质量FAIL、RX0/CANCEL27、UNKNOWN/逐补零、标准封装/
RF、安全恢复/SLE/长测、高格式低时延/AUTO与M0～M5继续ACTIVE，不放宽门槛。

首SDK r1已编译/链接，但新审计误用未包装的osal_irq_lock/restore和错误的冷报告函数
名source_job_report而拒绝，原exit1/ELF/日志保留，node2未开始，不写成构建通过。
实际调用是__wrap_osal_irq_*及tx_ledger_report；纠正函数身份后额外核对两个4B包装器
只跳转原osal实现，原实现各调用ArchIntLock/Restore。没有改变C、IRQ临界区或放宽
对时钟/分配/队列/应用调用的拒绝。接续r2 SDK，仍未开始新硬件轮次。
33项相关工具测试通过（含新增包装器/内核/报告错误目标拒绝），修正后的审计也在
原r1实际ELF上核对并用错误调用目标变体拒绝；原r1构建状态仍为失败，未覆盖其日志。

候选冻结8a6cebcc（C修复9c16f495）：两r2 SDK均exit0，109.450/109.115s。B node1
签名07ec9f7753adc62875e6af5c3785565d0a12e41763cb1d8d05c385dd3142cd75/1749504B，
node2 b19656c452a37d5b40df6e39203cf0c368a91c9ecb5260be471f48f739c0afcb/1749568B。
A复用原source-arm-r2完整映像。B C/H与当前提交一致；相对原A仅上述五个带开关的
生产C/H变化，Host/Controller所有archive成员payload不变。三个实际作业对象仍248B。
静态SRAM输入174154→174182B、RW167584→167612B，heap184704→184672B，选定OPEN2912/
prepare6542不变；不是全机/动态/EM/IRQ内存上界。两份原4MiB双读备份重新核哈希。

Git内configs/pcm-rx-wake-drain.json固定ABBA：G305/T301 A→B、G301/T305 B→A，各
两段名义3s/40s仅观察/0retry。A按自己[230000,3db000)、B按[230000,3dc000)全范围
回读；原native/map/内容/STOP/安全worker/13资源/credit/TaskCB及整映像门保持，新
增RX账本完整性，exercised与质量另报，不以cleared/empty_wakes作PCM成功。首真实
故障停止后续，保留每轮原FAIL。preflight已确认当前G301/node2,T305/node1的A资源
静止和CPU恢复；下一直接设备执行，不继续叠加模型或其它策略，不操作309/E310。


### 2026-11-23 RX空确认实板：真实RELEASE失败停止于3/4

源码9c16f495、审计8a6cebcc、冻结ee107862；两r2 SDK见上一节，未改cache/r1/2ms/
credit/PCM/无线参数。预置四槽实际只执行前三槽：A G305/T301、B G305/T301、B G301/T305。
第三轮T305在最终RELEASE等待出现CANCELLED(-9)，原停止门生效，第四A槽未执行；
无自动重试、无追加媒体。本轮不操作309/E310/LA/I²S。授权继续允许这三板保留应用
候选，但不以权限扩大为理由继续已停止矩阵。

| 已执行槽 | 源生成 | 正式交付=数字消费 | 补零 | 原质量 |
|---|---:|---:|---:|---|
| A G305/T301 | 1204 | 640 | 549 | FAIL |
| B G305/T301 | 1200 | 574 | 615 | FAIL |
| B G301/T305 | 1192 | 618 | 562 | FAIL，T305 RELEASE CANCELLED |

总3596=2056UNCONFIRMED+1384本地EXPIRED+156其它TX失败；1832正式=消费，1726补零，
bad/duplicate0。48个有界正式回调CRC独立重建匹配，不是所有原始PCM或RF/MIC证明。
每段源完成首末2.986070～3.040134s，40s仅观察。3840事件fence NORMAL不等于空口成功。
五份正常板端有10条完整STOP archive，19个eligible尾帧全部消费；T305另有故障路径
last STOP证据，不把缺失正常archive改为正常STOP通过。B四板账本合17368次检查、
1349次RX确认、2830次保留其它reason、178次陈旧唤醒跳过；rejected/source_mask/
saturated均0。已实际触发，但ABBA不完整且无一致媒体收益，默认OFF，不推广。

T305正常formal.streams空源于故障报告路径，不能解释为RX0：冻结FAULT_STREAM_HISTORY
两代完成297/290帧，END累计587生成、455正式/455消费、142补零、bad/duplicate0。
其8回调CRC也独立匹配；public TX取同次冻结DWARF副本197UNCONFIRMED+317EXPIRED+
73failed。旧normal验收/legacy source计数失败仍保留。原独立读者三轮重放JSON完全
一致，未改原FAIL。第三轮diagnostic safe=false也保留；结束资源读回仍明确13资源、
公开池/credit2、安全worker、整应用/SRAM/TCM、TaskCB及两板CPU恢复均通过。

任务上下文有界只读补证postmortem-termination（同boot、无复位/写入）显示T305
terminate_received1/failed0，G301 terminate_queued1/acked1，双方资源已退休。T305
native/channel/backend fault为-fshort-enum原始247，即-9，RELEASE token8/operation5；
非native event CANCEL27或已证明的map安装故障。它是后来采样点，不证明原始IRQ顺序。
当前native_channel先单独锁读terminal再无外层锁读两env，合法终止可夹在两次观察间，
形成terminal旧0+env已消失的CANCELLED。下一用实际C确定性交错回归修复该混合快照，
不直接把CANCELLED改成功，不放宽终止receipt、ACK、超时和所有权要求。

证据根artifacts/ws63-audio/rx-wake-drain-hardware-20261123-r1：hardware-closeout.json、
hardware-accounting.json区分五正常报告与一故障历史；原四槽matrix-plan/三个原FAIL、
SDK r1审计失败、所有UART/映像/回读与软件失败保留。原四完整accounting-driver为未
执行原型，复现使用partial-accounting-driver.py。索引6189文件607355154B，SHA-256
6ad9d9b1b2bfd2fc3ec16d57f21066aaf9d4fdfa40c531c9ffa306954afb75a0。只读复现：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/rx-wake-drain-hardware-20261123-r1/rx-wake-drain-evidence-index.json
python3 artifacts/ws63-audio/rx-wake-drain-hardware-20261123-r1/partial-accounting-driver.py
```

第二条只重写同值派生JSON，不改FAIL。无新RF CRC或唯一TX/RF/RX关联包、无校准E2E。
原RX0/CANCEL27、UNKNOWN/逐帧补零、Host等待、标准封装责任/第三方、安全恢复/SLE/
长测、高格式低时延/AUTO及M0～M5继续未完成；本节点不能判完整PCM或通知优化通过。


### 2026-11-23 RELEASE终止收据与环境存在性同锁快照（软件）

承接d990e164停止结果，不重跑旧第四槽、不改FAIL。native_channel在同一外层IRQ
排除内读取已有terminal getter和两个env是否都消失，再解锁做故障/退休/控制操作。
getter原有内层锁保留；原厂evt getter为范围检查+索引读取，ROM147994的LM getter
同类操作，原IRQ lock/restore为ArchIntLock/Restore+fence。没有在新外层锁内执行
时钟、分配、FSM、打印或应用回调；不据短指令数声称WCET或完整IRQ时延上界。

实际ws63_native_channel.c的三种构建（普通、control-only priority、initial-plan）
在旧代码均确定性复现终止getter解锁后receipt/环境共同前进导致的虚假CANCELLED；
最小修复后三项ASan/UBSan/LSan通过。同一fixture仅允许最外层解锁派送模拟native
终止，覆盖peer terminate和已提交本地STOP的ACK，下一次poll才安全退休；其它旧
缺收据、缺ACK、ACQUIRING、reap BUSY、超时、陈旧generation/上下文等失败仍保留。
control-only入口也用同一快照。首次新测试shadow编译错误、control_calls未reset
的夹具失败及三项旧生产代码竞态FAIL均留在软件证据，不删断言换通过。

证据artifacts/ws63-audio/terminal-snapshot-software-20261123-r1包含实际C二进制、
flags/link、前后命令/输出、源码和原厂getter指令。IRQ/native terminal/env/kernel
是确定性交错夹具，不是实际板端时序；它证明混合快照缺陷，尚未证明T305该次失败
就是这条精确IRQ序列。未扩展到所有stop()分配/提交竞态，未改任何协议结果编码、
ACK要求、绝对清理期限或底层资源释放契约。下一直接双SDK并在新冻结有限角色交换
实板复核RELEASE与正式PCM，不追加大批模型。新实板与原3/4停止矩阵分开报告。


终止快照候选双SDK r1实际exit0，node1/2用时94.230/94.716s；node1签名
fc9347f30f658a9b653a34a3256040c42c2968280926d80d619e0b603788ea50/1749504B，node2
c18988e7eaea3fa4186a2b409ef2ae7b11cd4105431c816c4230ce327745714e/1749632B。
源码823f469a；相对上一RX-wake B所有生产C/H仅native_channel.c变化，所有Controller/
Host archive成员payload相同、所有PCM/native模式参数一致。两实际ELF锁→terminal→
evt getter→条件LM getter→restore调用见terminal-snapshot-link-audit.json；仅尺寸内
调用次序证据，配合实际C交错测试，不是完整CFG或时间上界。静态SRAM174182/RW167612/
heap184672、OPEN2912、prepare6542及三个作业248B均不变，非全机/IRQ内存上界。

configs/pcm-terminal-snapshot.json固定新B G305/T301、B G301/T305各1轮，每端两代
名义3s/40s观察/0retry，首原安全故障停止；A只保留上一B供回滚/离线比较，不执行。
原3/4停止ABBA与此批分开。沿原cache/r1/2ms/credit/320B/10ms/无线/观测，同应用区
[230000,3dc000)全回读，原4MiB备份重新核验，preflight静止/CPU恢复。下一立即实板，
不追加模型，不操作309/E310/LA，旧质量FAIL和M0～M5未完成状态不变。


### 2026-11-23 终止快照修复的两角色实板闭环

生产823f469a、冻结a1afafbf，新批terminal-snapshot-hardware-20261123-r1固定2/2完成，
0retry，无追加。G305/T301、G301/T305各1轮、各端两代源；首次原安全故障停止规则
保留，本批未触发。旧RX-wake ABBA第三轮CANCELLED和未执行第四槽均未改写或补跑。

| G/T映射 | 源生成 | 正式=消费 | 补零 | 生命周期与原质量 |
|---|---:|---:|---:|---|
| G305/T301 | 1206 | 645 | 540 | 正常退休；原质量FAIL |
| G301/T305 | 1200 | 584 | 591 | 正常退休；原质量FAIL |

共2406生成=1344安全退休UNCONFIRMED+1035本地EXPIRED+27其它TX失败，1229正式=
1229数字消费，1131补零，bad/duplicate0；32条有界正式回调CRC独立重建匹配。两端
源完成首末2.987817～3.041879s，40s只是观察。8条正常STOP/DRAIN、17个eligible
尾帧全部消费、无尾部取消/过期，正常再次START保留通道、最终RELEASE正常；2544
事件fence NORMAL。四份板端RX通知账本均完整、无rejected/saturation/最终残留；
不是SDU计数或性能改善证明。两轮原完整质量FAIL由冻结读者独立重放逐字段相同。

最终G301/node2、T305/node1保留本批修复B映像并恢复CPU运行；13资源、公开TX/RX
池、原生credit2、安全worker、整应用[230000,3dc000)、prepare SRAM、TCM、策略/
分发表及TaskCB读回全部通过。不复位清零仍被引用资源，无309/E310/LA/I²S操作。

结论只到：可复现的软件混合快照缺陷已修复，两个有限角色样本未再出现RELEASE
CANCELLED且资源安全退休。不能反推旧T305精确IRQ序列已取证，也不是所有终止/
父断链/stop提交竞态均已验证，更不是媒体质量恢复；原UNKNOWN/Host迟到、source
EXPIRED、补零逐帧归因、TX状态能力、标准空口责任/MCS/RF/第三方、高格式低时延/
AUTO、安全恢复/SLE、长测及M0～M5继续未完成。不提升RX-wake为默认质量优化。

封存索引4850文件509601383B，SHA-256
4cf83ffd48c0a7347a2e5007fef6cb2d377eee6889765114424a951b942ad5ab；包含三实际C修复
前后的失败/通过、两SDK、原UART、固定配置、真实退休/整映像回读、独立重放与会计。
本批RF CRC包0、唯一TX/RF/RX关联0；回调CRC不写成RF/MIC或全字节外部取证。只读复现：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/terminal-snapshot-hardware-20261123-r1/terminal-snapshot-evidence-index.json
python3 artifacts/ws63-audio/terminal-snapshot-hardware-20261123-r1/accounting-driver.py
```

会计工具只重写同值派生JSON，无设备访问；原FAIL和上一3/4索引保持不变。下一回到
源生成→Host准入/提交→完整周期交付的期限分账及业务预算、单向断档和标准RF身份
闭环；本次不因RELEASE完成而改PCM门槛或扩队列/缓存/credit。


### 2026-11-23 复用已有核心TX dispatch时刻，缩小适配前等待（软件）

接3a518b92正常退休实板，启动前确认无活动烧录/音频/SDR进程，原21项无关改动不动。
复用source_job_observation读取既有四份最终stream2全量SOURCE_JOB_SCOPE：1091/1204
作业超过声明3ms，独立owner/counter/首4端点核查通过。它覆盖这四个最后stream2，
不是全部八段或1091次无线失败；source_work定义为due→所属Host返回，不能改成生成
循环或用prefix代替全量。两轮1035软件EXPIRED同样不命名为空口丢失。原模型3ms已
被这些观测反例否定，不能作为已验证的AUTO/调度保证，短测max也不是未来上界。

CYCLE_CORE_PREFIX已有核心首次时钟/返回，缺同ticket开始调用backend的边界，因此
不直接删除session/security/原生复核或另扫编译/相位/缓存/credit。新默认OFF
--pcm-core-dispatch复用tx_poll中已经读取的dispatch值：在原核心锁内、借出PCM之前
交给原native_work的常量容量记录，严格parent/stream/ticket/post/flush阶段匹配。
每个原source scope只保存first4；错误上下文/票据/重复/容量拒绝不改变媒体结果或
覆盖原点。新Host post清点后才允许记录，旧时间不能跨post/START污染。

独立CYCLE_CORE_DISPATCH v1在原退休后任务输出，关联原两代core prefix，保存真实
分界或缺证据0；无新TCXO读、任务/定时器/PCM池/队列，没有改变wire/BODY/320B/
10ms/cache/r1/2ms/credit/PHY/priority/封装地址或生命周期。新增记录本身仍有实际
有界开销，不称零成本或CPU/WCET。核心点之后仍包含platform/session安全及几何、
标准SDU接入、选择和原生发布，不能把dispatch等同Controller接受或空口发送。

软件：4项实际C ASan/UBSan/LSan通过，分别执行原core TX/control/STOP/过期与新增
hook传参、原native工作槽与新增同票记录；内核/时间/FSM和两端组合仍为夹具，不是
硬件时序。39项相关工具通过，检查字段/代次/post/顺序/缺失/零或越界点、配对策略及
实际CLI/CMake拒绝。首fixture未声明既有core/distribution版本而被严格拒绝，修正
fixture后通过，原失败保留。两份上一完整FAIL用当前读者重放JSON相同，不回填新点。

元数据pcm_core_dispatch_version1，依赖既有normal STOP BODY/core/source及event/
CANCEL所有者；capture/两端schema与冷读者同版本，缺点保持失败。实际ELF还须核对
core→hook、记录无时钟/分配/通知及选定尺寸。旧224B结构上界在OFF保持，ON扩至固定
256B元数据，真实静态/栈差额以新SDK为准，不混作PCM池或全机预算。

证据artifacts/ws63-audio/core-dispatch-software-20261123-r1：prior-source-budget-
recheck.json、两份旧FAIL重放、命令/实际C二进制/flags/link和软件失败。没有新硬件
轮次/新RF/校准E2E。CPU频率尚无本机可用入口的完整证据；RF/TCXO时钟定义不能当作
CPU频率，未写不明时钟寄存器。下一直接双SDK，冻结两角色各1轮两段3s源/40s观察/
0retry实板，first real safety failure停止，原质量FAIL不改；不追加无关软件矩阵。


冻结前补充：r1双SDK已exit0，final call witness通过，但尚未烧录。审查发现core诊断
入口还需绑定本机唯一公开audio_context，避免同Host另一context的同generation/
ticket被误采。现在core传入context，由ws63_platform仅允许&instance转交原native
记录器；任务/parent/stream/ticket/post/phase验证仍保留，无跨实例全局指针替代。
新增实际platform测试拒绝NULL/非所属context且不调用记录器，所属context保留记录器
拒绝结果、不影响媒体。私有声明最初位于source-only条件内导致独立platform模型编译
拒绝，修正声明位置、未放宽SDK owner guard；原失败保留。5项实际C消毒器通过。
两r1映像/初稿freeze保留为未烧录审查产物；修正后重建r2再冻结，不能沿用旧哈希。


最终候选2fe75027的r2两SDK分别95.879/95.010s、exit0；node1 signed1750016B SHA
cd30f1d87285fac3c1773df218eec2ed4c61f177f5690522042f87f19ae35e01，node2 1750080B SHA
5aba27f6eb26c1bf79214a1f08ee58e60bb6d7f085a6e8a128b724eec084806c。r1两次构建也是
exit0但未烧录，初稿配置已原样留在SDK r1/preliminary-pcm-core-dispatch.json。
最终freeze与SDK-final-ELF在core-dispatch-hardware-20261123-r2：C/H对应2fe提交，
相对上一terminal B仅5处生产C/H变化（core、platform、native work C/H、endpoint），
Host/Controller成员payload全同。实际core→唯一context wrapper→原work记录器有
尺寸内调用证据，两级记录无新时钟/队列/分配/打印；不称完整CFG或纯CPU时间证明。
静态SRAM174182→174294、RW167612→167724、heap184672→184560B；新增112B，OPEN2912/
prepare6542及三个源job248B不变。不是全机/动态/EM/嵌套IRQ栈上界。

configs/pcm-core-dispatch.json固定B G305/T301后B G301/T305各1轮、每端两代名义3s源/
40s UART仅观察/0retry。A原terminal B只作只读对照，不执行；首原安全故障停止后续。
原门槛之外要求每端8个同owner core-dispatch点完整；不会以新点完整替代交付成功。
沿原[230000,3dc000)应用区与完整回读，备份重验；复用同设备且期间无写入/复位/媒体
后的已完成preflight，不伪称又做了一次。下一立即实板，不操作309/E310/LA/I²S。

### 2026-11-23 core-dispatch 两角色实板与严格同票分界

代码2fe75027、冻结93b47b88，固定B G305/T301后G301/T305各1轮全部完成，0retry；
没有执行只读A或未绑定context的r1候选。每端两代名义3s源，实际首末区间
2.985973–3.040491s；40s是UART观察窗口，不是40s持续PCM。四次应用烧录和nRESET
按冻结配置执行，最终保留G301/node2、T305/node1；309/E310/逻辑分析仪/I²S均未操作。

| 轮次／本板角色 | 产生 | 正式回调＝数字消费 | 补零 | TX UNCONFIRMED／本地EXPIRED／其它失败 |
|---|---:|---:|---:|---:|
| 1／T301 | 584 | 522 | 73 | 158／363／63 |
| 1／G305 | 606 | 129 | 462 | 551／55／0 |
| 2／T305 | 597 | 443 | 155 | 198／343／56 |
| 2／G301 | 607 | 185 | 408 | 473／134／0 |

总2394＝1380安全退休UNCONFIRMED＋895本地EXPIRED＋119 CLOCK_SAMPLE拒绝；119均在
T角色两板的既有code计数中，不等于晶振故障或空口错误。原独立stage边际119 clock／
780 select／115 publish与结果边际895 expired／119 clock_sample分别保留，不能
机械组成逐SDU因果交叉表。credit/queue拒绝0。正式1279＝实际消费1279，补零1098，
bad/duplicate/ISR回调错误0；这些仍是有限端点计数，补零未逐次完全归因，不能把
2394−1279称作无线丢包。两轮原质量均FAIL，冻结读者独立重放JSON完全相同。

8次正常STOP/DRAIN的25个已交付eligible尾帧全部按原时间轴消费，无尾帧取消/过期；
再次START复用通道、最终RELEASE与2550个NORMAL事件退休检查通过。四板端13项原生
资源、公开池/credit2、crypto worker、实际完整应用区/SRAM代码/TCM/policy/dispatch
表/退休TaskCB均核对通过，CPU恢复运行。只证明本批有限边界，没有证明全部安全、
异常或长测路径，也没有将正常事件/资源退休命名为空口成功。

新增32个既有dispatch样本全部完整且同context/parent/stream/ticket/post/source_index
校验通过：core entry→dispatch中位32.5us，样本范围20–607us；dispatch→TX drain
return中位1493.5us、范围964–3559us。不是全量分位数或未来上界。

复用critical_path/dispatch_observation，对四个最终stream2的前4源作业与既有接入、
接受/拒绝记录严格关联，16/16同票交集完整。每条满足refresh_done≤core_entry≤
dispatch≤完整SDU claim_before≤TX_return，四段精确望远镜对账，不用相邻票或边际
最大值拼接。该16条中位数分别78／32.5／178／1322.5us，范围分别63–710／23–607／
124–808／791–2858us。主要等待在claim之后，前段也存在实际调度波动；不能把每个
样本都解释成同一种CPU瓶颈。已有IRQ/task-cost窗口开始于claim之后，不能减到前段
或宣称前段无抢占；没有新增时钟读也不等于记录器零成本。

四份最后stream2的全量SOURCE_JOB_SCOPE仍803/1195超过原声明3ms；只覆盖这四代，
不是全部八段或803次无线丢失。全八段原phase总账与2394作业闭合，T due→producer
进入均值1853.93us、G681.91us，T core entry→TX return均值1528.61us、G1529.15us
（完整分段精确值以hardware-closeout为准）。这是角色相关有限墙钟现象，不以跨批
均值宣称性能改善；不能缩短job定义、移动r1、扩大缓存/credit、跳过安全/父连接/
原生复核来制造预算通过。下一用已有claim后clock/selection/IRQ同票记录定位可证明
的等待或重复工作；CLOCK_SAMPLE、Host准入/派发、native错误及UNKNOWN分别继续。

复现与身份：artifacts/ws63-audio/core-dispatch-hardware-20261123-r2保存原始UART/
独立重放、整映像/资源回读、hardware-accounting.json、dispatch-accounting.json及
对应只读脚本。软件5实际C消毒器/39工具、r1两次未烧录审查构建和r2两次最终SDK
分账，软件不替代硬件。封存7265文件834797546B，索引SHA-256
73d3f6b33dda3ffae4d0ad14d26d977f55191fdf4368731ac393e61034f78bca。
之前idle/RX停止3/4/terminal三份封存索引6506/6189/4850文件再次完整核验，不改旧FAIL。

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/core-dispatch-hardware-20261123-r2/core-dispatch-evidence-index.json
python3 artifacts/ws63-audio/core-dispatch-hardware-20261123-r2/accounting-driver.py
python3 artifacts/ws63-audio/core-dispatch-hardware-20261123-r2/dispatch-accounting.py
```

三命令均无设备访问；后两条只重写同值派生JSON，不改原结果。本批32回调CRC逐个独立
匹配，不是RF CRC/MIC或全帧外部取证：RF CRC包0、唯一TX/RF/RX关联0。标准唯一封装
责任、校准E2E、119 CLOCK_SAMPLE原因、高格式低时延/AUTO、安全恢复/SLE/第三方/
启停循环与长测、M0～M5保持ACTIVE未完成。板子可烧写授权不意味着自动增加本批轮次。

后续只读细分（起点c3ad656e）：16交集中的10条accepted具有完整clock前后括号，实际
仅14–18us；完整claim→TX-return的791–2858us不能全部叫取钟等待。另须纠正旧分析
点名backend_submit_return：输入finished_us在ws63_service_timing_submit中先读时钟，
随后才复制native attempt等诊断、结束统计并返回，因此它是**结果记录采样点**，不是
精确C函数返回或backend→core交接。其后81–2144us样本墙钟还可包括诊断与抢占，不能
直接命名core纯CPU。保留旧字段/数值/FAIL，新增解释不回填另一时刻；正式独立分析在
device-connect-publication-software-20261123-r1/claim-investigation.json，绑定旧输入SHA。
同次原厂ACB producer明确124−raw，不能套用IOB的125端点归一；无证据不改这两个
原路径。T的119 CLOCK_SAMPLE拒绝仍未据此解释。下一源/Host优化保留原安全/期限，
并行接续现有D1b1请求发布守卫与正式发现/会话交接，不将该控制竞态充作PCM迟到根因。

## 2026-12-05 在入口无紧急 RX 时提前领取

`radio-coarse-fine-hardware-20261205` 的 G305/T301 实板轮有 208 次完整 SDU
在适配器领取时已超过原收集截止。`source-distribution-02.json` 的 8 个末代
同票号样本均在截止前领取。全量 `CYCLE_SOURCE_PHASE` 覆盖 G305 的 600
和 T301 的 607 个作业，各板阶段 2 的最大墙钟为 4313／5563 µs，阶段 3
为 2506／2697 µs。阶段 2 是生成至 Host 入口或实际领取，阶段 3 是该时刻
至 flush 入口。聚合分布缺少与 208 个过窗票号的交叉索引，无法按阶段为这些
票号分账，也无法将区间解释为纯 CPU 开销。

`--pcm-host-source-early` 版本 2 在无已提交 relay 优先帧时先尝试一次现有
领取。紧急 RX／控制标记、RX 及 sink 期限、源周期、流代次和 STOP 仍由
同一领取入口检查。紧急工作在借用中出现时，提交前会再次检查，暂缓则归还
借用并保留当前帧。入口领取成功时复用原 flush 和其前后接收服务，再运行
一次 root RX。暂缓时先运行 root RX，完成后按原方式重试领取，控制尾部
仍可处理本轮后段才准备好的帧。设计上移的是同一个有界领取点。协议目标、
本地容差、缓存、credit、载荷、定时租约和资源发布检查沿用原实现。对尚未
准备、已 STOP 或紧急接收未解除的回调，增加一次资格检查；其收益及风险
由实板对照判断。

主机 ASan／UBSan 用例 1718/1718，Python 工具用例 1899/1899。新增路径
测试包含领取先行、暂缓后 RX 解阻再领取、两次暂缓、两处代次拒绝、已有
relay 提交以及父连接失效。原配对顺序在构建时未启用此选项的模型中覆盖。
日志位于 `artifacts/ws63-audio/source-before-root-rx-software-20261205/`。

```sh
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build --parallel 8 --output-on-failure
PYTHONPATH=../../opensparklink/sparklink-sim/src:artifacts/ws63-audio/wire-codec-hardware-20261121-r1/external-readonly-deps python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
```

实板对照冻结后保持相同 G305/T301、双向 320 B／10 ms 和原验收。只有实际
源首末有效跨度用于计算交付。原 208 帧领取前过期及整体 FAIL 均保留。

### 同角色实板对照

源码 `ab6c07ea`，冻结配置 `a8f17e6f`。两份签名镜像已核对实际
应用区间、源码副本和厂商 Host／Controller 库的有序成员。镜像文件如下。

| 节点 | 实验角色 | 大小 | SHA-256 |
| --- | --- | ---: | --- |
| node1 | G305 | 1764416 B | `98401859498ac692d0212e607092ff8bd8d356cb2a7c46e2d7c6d1540432839a` |
| node2 | T301 | 1764544 B | `38285154fa10f94ebb960ae69175de382642307e6570434c6785a91ad2237dca` |

两份 ELF 都可见入口从同一个局部跳板进入领取。间接经过该局部跳板的
栈保留量由工具标为未知，已识别入口帧合计 880 B。入口至 flush 所选
链为 464 B。两条链依次执行。厂商外层、抢占和任务实际峰值另计。
SDK、主机、映像和入场快照封存索引列出 2324 项，SHA-256 为
`eb0ce453df94192d4482efef1e7478b5d9922aba963cbb621f1ff60000d31365`。

一轮 G305/T301，双向加密 320 B／10 ms，两代流。每板两段实际源首末跨度
2.989878～3.040133 秒。40 秒是 UART 观察窗口。零自动重试。
共 1208 帧公开接受，751 帧经过正式回调并实际消费，443 次补零。
两个方向的收发队列分别保留独立统计。原质量报告继续为 FAIL。

| 指标 | G305 原版 → 早领 | T301 原版 → 早领 |
| --- | ---: | ---: |
| 本地发送窗口过期 | 203 → 184 | 276 → 114 |
| 其中领取前已过窗 | 44 → 62 | 164 → 66 |
| 本地生成完成至 Host 入口或领取均值／µs | 702.3 → 667.8 | 759.9 → 507.2 |
| 同一区间超过或等于 2ms 的作业 | 4 → 4 | 33 → 2 |
| 正式接收并消费 | 270 → 424 | 371 → 327 |
| 周期派发迟到 | 5 → 5 | 16 → 77 |
| 补零 | 323 → 174 | 224 → 269 |

T301 的正式接收从 371 降至 327，两段派发迟到 29／48，比对照的
13／3 都高。T301 同时出现发送侧领取提前和接收派发迟到增加。
`audio_ws63_host_next_receive()` 只通过 `audio_periodic_next_delivery()`
取得当前已占用的重组槽目标。空槽返回 BUSY，不能给即将到达的原生 RX
提供安全空闲区间。IRQ 紧急位只能覆盖已经发布的消息。前置领取、复制
和发送可以占用入口 RX 之前的时间。现有聚合计数与有限同票号样本无法
将这 77 帧逐一归因于前置领取。后续需用同帧的原生 RX 入队、首次
转换和派发时刻，区分本轮已有 held 帧与 flush 期间到达的帧。

910 帧由底层安全退休且标记 UNCONFIRMED，另有 298 次本地发送窗口过期。
过期分账为领取前 128、取钟处 80、其余选择期 51、发布期 39。两板
正式回调内容错误、重复和 ISR 回调为 0，16 个回调样本独立重算 CRC
一致。10 个符合条件的 STOP 尾帧全部消费。两代正常 STOP、再次 START、
RELEASE 及资源复查完成。两端公开池、TXPD、buffer 和 native 队列静止，
credit 各为 2。两个应用区全量读回与签名镜像加擦除填充逐字节一致，实际
SRAM／TCM 代码核对通过，CPU 均运行。

本次结果不足以采用发送前置策略。后续构建恢复版本 1 的入口 RX 先行顺序。
恢复后的 1718 项 ASan／UBSan 和 1899 项工具用例通过。版本 2 的源码与
冻结配置留作对照，两板保留本次已回读的版本 2 镜像。下一次实板运行需按
所选源码重新冻结镜像。23121309 和 E310 操作为 0。RF 解码 CRC 成功包、
空口同包关联、校准端到端时延测量均为 0。换角验证、安全恢复、普通 SLE、
长测和 M0～M5 继续开放。

实板索引 `artifacts/ws63-audio/source-before-root-rx-hardware-20261205/evidence-index.json`
核对 214 项，SHA-256
`1aa1bb958018c7956882d386dd109c6fa58eefdd51b5793bc857b2f3f1a826af`。
`same-role-comparison.json` 包含两板选定 UART 哈希、按代次的周期计数及
同票号样本。下列命令可独立复验文件完整性与源和应用交付对账，均只读设备证据。

```sh
out=artifacts/ws63-audio/source-before-root-rx-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-source-before-root-accounting.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-source-before-root-rx-g305-20261205 \
  --output /tmp/ws63-source-before-root-distribution.json --budget-partition --preclaim --replay-current
```

## 2026-12-05 已持有 RX 的入口唤醒覆盖

对 `radio-coarse-fine-hardware-20261205` 和 `source-before-root-rx-hardware-20261205`
的 T301 选定 UART 使用原 R1 失败读者重新核对。前置发送轮的首四条派发
失败都关联到同代、同绝对目标和同 timer token。对应 Host timer 在目标过去
1512、1492、1629、1519 µs 后才装载，距离前一 Host post 退出仅 28～37 µs。
本轮四条 Host 入口还剩 67～176 µs 到截止，实际派发超期 194～522 µs。
原先 RX 先行轮也找到两条同类记录，其中一条在进入 Host 前已过截止。
这些是六条实际软件观测，不能外推到全部 77 次失约或认定定时器 IRQ 故障。
重放结果和原 UART 哈希在
`artifacts/ws63-audio/rx-entry-wake-software-20261205/previous-arm-attribution.json`。

保留入口 RX 先行。在已选独立源 timer 的 BODY 周期构建中，有界原生
入口成功新增重组数据并归还 FIFO 借用后，查询当前最早已持有的绝对
交付目标。仅在任务上下文使用同一流代次的有效 Host timer。已有相同或
更早的 Host arm 继续使用，源 timer 不取消。如果先前 Host arm 可能
合并承载源，两条路径留给正常选择器协调。当前 RX 槽的 r1、2 ms 截止、
容量、credit、回调、STOP 及安全围栏沿用原契约。普通选择器仍在原有
入口重核 RX、播放和源目标。IRQ 只沿既有信号路径唤醒。

构建在 manifest 中记录 `pcm_rx_entry_wake_version=1`。配对工具拒绝混用
版本及没有独立源 timer 的配置。退休任务中的 `DEADLINE_RX_ENTRY`
仅计入口成功装载次数。它的计数范围是任务生命周期，装载成功与 Host
响应、正式交付、绝对端到端时延分别验收。两板观察保持原 G305/T301
参数，以恢复后的 RX 先行镜像为主要对照。源生成跨度用本板首末帧计时。

### 同角色实板对照

源码 `bc4cc64d`、冻结配置 `a0232cc4`。两份 SDK 的链接核对了入口到
Host timer 覆盖的调用边、原 timer 启动和 IRQ 通知边界。Host 实际
ASan／UBSan 用例 1722 项及工具用例 1900 项通过。构建、入场和软件
证据索引在 `artifacts/ws63-audio/rx-entry-wake-sdk-20261205/evidence-index.json`，
2335 项核对通过，SHA-256
`de8cdef624aa49d58dc4ab5db3a24f11f0c87a704cc531f6f95ba1e01620289a`。

| 节点 | 实验角色 | 签名大小 | SHA-256 |
| --- | --- | ---: | --- |
| node1 | G305 | 1765056 B | `cc604f8c908acfa80c0ee2ec5aca9f21e9d4e3dfb23854fc126384ee2b3bcdfa` |
| node2 | T301 | 1765184 B | `2370831738d8892974e4fd25463fa68b2b8c3ff62468dad5e034dc6c64782df0` |

一轮双向加密 320 B／10 ms，两段源每板均完成。四段源首末跨度为
2.989915～3.019944 秒。40 秒为 UART 观察时间，零重试。基线取原 RX
先行的 `3ca9cafa3` 实板，前置 TX 的失败报告保持独立。

| 指标 | G305 原 RX 先行 → 入口覆盖 | T301 原 RX 先行 → 入口覆盖 |
| --- | ---: | ---: |
| 本地发送窗口过期 | 203 → 180 | 276 → 131 |
| 其中领取前已过窗 | 44 → 80 | 164 → 30 |
| 正式接收并消费 | 270 → 433 | 371 → 415 |
| 周期准入迟到 | 51 → 18 | 1 → 1 |
| 周期派发迟到 | 5 → 18 | 16 → 2 |
| 补零 | 323 → 163 | 224 → 182 |

G305 和 T301 分别观察到 9 和 225 次入口实际 arm，对应全部 Host arm
1229 和 1053 次。两端实现相同，现有计数只覆盖成功提前装载的动作。
两端机会差异仍待区分。T301 保留的两条派发迟到仍在目标过去 1368 和
1267 µs 后才装载，实际超期 19 和 46 µs。剩余派发迟到中，G305 有三条
保留记录关联同一 timer 目标和 token，均在目标后才装载。这些现场说明
晚装载条件仍可发生。其余派发晚、底层缺口及接收异常继续保留各自口径。
总体验收仍 FAIL。单轮数据只支持继续保留该候选及换角复验。

同板同票号 G305 第二代 ticket 303 的原收集截止为 `6567004 µs`。
安全复核阶段于 `6566777 µs` 进入，原生 SDU 领取前沿为 `6567691 µs`。
入场调度记录中的 IRQ47 区间 `6566800～6567363 µs` 覆盖截止，随后
任务 6 的区间为 `6567406～6567559 µs`。本票的领取已经超期 687 µs。
原来领取后的 TX cost window 未记录 IRQ，这次越过截止在该窗口开始前
发生。该证据定位一条实际的迟到边界，可用于追查无线事件与源作业相位。
它无法给出整个 IRQ 的子回调独占时间或说明其他票号的根因。

独立对账确认 1205 帧公开接受，848 帧正式交付并实际消费，345 次补零。
本地 TX 过窗 311，底层安全退休 894 且标记 UNCONFIRMED。正式回调内容
错误、重复和 ISR 回调为 0，16 个回调样本的 CRC 独立匹配。13 个符合
条件的 STOP 尾帧全部消费。两端 STOP、再次 START、RELEASE 完成。
公开池和原生资源静止，底层 credit 各恢复到 2。所读 Host 栈阶段峰值
为 G305 的 3624 B 和 T301 的 3928 B，容量 8192 B，记录中溢出为 0。
两块板应用区逐字节回读、实际代码和退场所有权检查通过，均保留本次镜像，
CPU 运行。309 和 E310 操作为 0。RF CRC 解码、空口同包关联、校准时延
测量均为 0。换角、异常恢复、普通 SLE、长测及 M0～M5 继续开放。

实板索引 `artifacts/ws63-audio/rx-entry-wake-hardware-20261205/evidence-index.json`
核对 211 项，SHA-256
`c1825c8a4df18bba3a7235edfeb24430995b7d5a54a90b0be09810d4bc7f1f4c`。
`same-role-comparison.json` 保存三个同角色镜像的独立 UART 哈希、
逐代派发计数、入口实际 arm 和失败票号的分账。

```sh
out=artifacts/ws63-audio/rx-entry-wake-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-rx-entry-wake-accounting.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-rx-entry-wake-g305-20261205 \
  --output /tmp/ws63-rx-entry-wake-distribution.json --budget-partition --preclaim --replay-current
```

### 同镜像换角

`24995c90` 固定同一对 `bc4cc64d` 签名镜像，把 node1／G 从 23121305
移到 23121301，把 node2／T 从 23121301 移到 23121305。原波特率、应用
分区、320 B／10 ms 双向加密、阈值、每板两段源和零重试保持。实板 LLCP
与 READY 核对实际角色。应用客户端固定随 node1，与 G/T 绑定，故本对照
可交换物理板，单独分离角色与应用节点还需要另一组实验。四段源首末跨度
2.989947～3.030058 秒。40 秒为 UART 观察窗口。

| 指标 | G305 → G301 | T301 → T305 |
| --- | ---: | ---: |
| 正式接收并数字消费 | 433 → 355 | 415 → 402 |
| 补零 | 163 → 236 | 182 → 196 |
| 入口实际装载 | 9 → 13 | 225 → 377 |
| 周期准入迟到 | 18 → 12 | 1 → 2 |
| 周期派发迟到 | 18 → 28 | 2 → 23 |
| 本地发送窗口过期 | 180 → 167 | 131 → 202 |
| 其中发布阶段过期 | 23 → 28 | 56 → 87 |

入口装载的角色／节点分布随换角保留。两端本轮派发迟到均增加，单轮装载
计数不能预测交付率。两端各保留前四条派发迟到，八条均可关联同代次、同
目标和同 timer token。G301 在目标后 1332～3977 µs 装载，其中两次当前
Host post 在截止后才进入。T305 在目标后 1283～1440 µs 装载，进入 Host
时还剩 242～389 µs，实际派发超期 80～322 µs。以上是有限软件投影样本，
既未覆盖全部迟到，也未区分每次装载来自入口覆盖还是后续选择器。

T305 末代最先保留的四个发布超时均可用原票号串起选择、原生入口和
实际 IRQ。软件选择先于原截止，原生发布入口晚于截止，且四票的
`copied_us` 和 `published_us` 都为零。IRQ47 的实测区间在每一票
都覆盖截止。用本轮实际回读的分发表独立核对，前三票在 IRQ 外层
采样时读到类型 5 的已就绪队头，模队列索引前进一项，表项为
`evt_prog_start_isr`。第四票进入 IRQ 时队头未就绪。所见队头与外层
IRQ 墙钟仍不能给出唯一子回调执行、独占成本或全量掉帧根因。

| 第二代 T305 票号 | 选择距截止尚余 µs | 进入原生发布时已超期 µs | IRQ47 区间 µs |
| --- | ---: | ---: | --- |
| 302 | 1299 | 2113 | 9820962～9821522 |
| 303 | 1297 | 870 | 9830794～9831354 |
| 304 | 431 | 502 | 9840792～9841339 |
| 306 | 400 | 520 | 9860794～9861341 |

原诊断门槛同样未通过。T305 票号 304 的源目标为 `9837388 µs`，仅取得
目标 `9835361 µs`、实际触发 `9835704 µs` 的相邻 Host timer 记录，
因此严格的源 arm 与 dispatch 证据均保持不完整。其余三条源样本证据
保留。该原因和票号 304 随后确证跨过发布截止的问题分别报告。本轮
执行器在原配置的一轮后停止，零重复重试。

独立对账为 1205 帧公开接受、757 帧正式交付并数字消费、432 次补零。
TX 有 836 帧安全退休且标记 UNCONFIRMED，另有 369 次本地过窗。
内容错误、重复以及 ISR 应用回调为零，16 个正式回调样本 CRC 独立一致，
12 个符合条件的 STOP 尾帧已消费。两板 STOP／再次 START／RELEASE、
应用区全量逐字节回读、实际运行代码和退休所有权检查均通过，credit
各为 2，CPU 运行。Host 栈记录最高为 G301 的 3636 B、T305 的 3928 B，
两端容量 8192 B，记录中溢出为零。两板保留交换后的相同签名镜像。
本次 M2 同候选换角介质短测有交付记录，原整体质量仍 FAIL。校准时延、
RF、恢复、普通 SLE、长测及 M0～M5 完整验收继续开放。

原日志、同镜像换角分账、发布过窗的样本和退场读取在
`artifacts/ws63-audio/rx-entry-wake-role-swap-hardware-20261205/`。
实板索引 226 项全部匹配，SHA-256
`8ffd0ad0f99dea4857101333bf64f74a8bde918250b5923662f52192b076cf6a`。

```sh
out=artifacts/ws63-audio/rx-entry-wake-role-swap-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-rx-role-swap-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-rx-entry-wake-role-swap-g301-20261205 \
  --output /tmp/ws63-rx-role-swap-distribution.json --budget-partition --preclaim --replay-current
python3 tools/ws63_audio/irq_queue_evidence.py artifacts/ws63-audio/build-rx-entry-wake-node2-20261205 \
  --uart "$out/01-23121305.selected.uart.bin" --dispatch-file "$out/runtime-code-01/23121305/dispatch.bin"
```

## 2026-12-05 定时发布复用选窗前的 BODY 视图

换角的 T305 四条发布超时均发生在已经选择目标之后、进入原生发布之前。
选择至原生入口的本板墙钟为 920～3412 µs。IRQ47 覆盖了每条的原截止，
因此这些区间不能作为纯 C 计算耗时。路径审查另发现一个确定的重复工作：
选窗前校验首片形状后，原发布桥复制整份请求，随后再从相同的不可变 SDU
和几何构造首片视图。

定时 BODY 单片现在在原取钟、选窗之前用同一标准编解码函数构造一次首片
视图，然后在同步发布桥中借用它以及原请求和新选定的窗口。拒绝过长 SDU
仍先做约定的几何和线参数验证。普通定时与 cutover 都进入同一发布所有者，
容量、原生 credit、元数据 lease、最终安全与时钟检查继续在原入口执行，
按原窗口拷贝及发布。双片及非定时入口沿用通用构造。既有 SDU 领取时点、
截止、时钟、配置、空口字节及中断屏蔽边界沿用。未新增数据池或异步留存。

`pcm_body_prepared_view_version=1` 记录这条执行路径，配对检查拒绝不同版本。
原始软件证据在 `artifacts/ws63-audio/body-prepared-view-software-20261205/`。
主机 ASan／UBSan 用例 1722 项、工具 1900 项通过。定时桥的错误优先级及
零 EM／元数据副作用用例加入现有组合。RV32 中相同原厂构造指令和计数器
的 24 条用例全部通过。除重现命令路径外，本次及此前首片复用的保留输出
逐字段一致。首次沙箱执行无法创建调试 Unix socket，原失败记录保留，
本机离线重跑的结果存于 `body-prepared-view-timed-rv32-20261205-r2`。
真实 Host 调度收益、两板质量及空口结果单独核验。

32 条非定时单／双片 RV32 回归也与原输入的保留输出逐字段一致，证据在
`body-prepared-view-pair-rv32-20261205`。首次 SDK 已签名，旧审计中的
所有权图仍只允许旧 BODY 包装入口，因此停止。核对首次 ELF 中从
`publish_body_sdu` 到专用借用入口、同一元数据所有者及原生限时发布的
实际指令后，补齐显式版本的链接规则。旧版本仍要求旧边，新版本也不能
借用旧边证明发布。旧 SDK 失败和 ELF 保留供复核。

审计修正 `74f3140b` 的两份 SDK 成功。两端最终 ELF 证明选窗前调用
标准有界视图函数，发布仍经过同一个有界原生入口。node1 的
`publish_body_sdu` 从 28 B 指令缩为 12 B，发布侧被选中的调用链
栈保留量 288→208 B，另有独立的上游借用帧。这些尺寸不构成整任务
峰值或执行时延保证。SDK 和软件索引核对 5284 项，SHA-256
`7f90c8d8b4311371ce88d37917e324e5b0161df0ee0b57b56f1ab08356b7780c`。冻结 `7f58ac7e`
固定一次 G301/T305、两代每板名义 3 秒及 40 秒观察，保持前轮质量与
诊断失败原样，应用范围 `[0x230000,0x3df000)`，零重试。

| 节点 | 实验角色 | 签名大小 | SHA-256 |
| --- | --- | ---: | --- |
| node1 | G301 | 1765120 B | `6bf98e0e5798b993dd8a0b1013ff3fb72065c5473f0beff8a27db14678331a14` |
| node2 | T305 | 1765248 B | `ccd37d6bd75a220c3c68aadad8fd99a96dfe87cd7daeb642285c415da8b5747d` |

### 同映射实板对照

一轮 G301/T305 双向加密 320 B／10 ms，四段源首末跨度
2.989954～3.010157 秒，观察窗口 40 秒，零重试。前版取同映射的
入口唤醒换角轮。原周期质量判据仍为 FAIL。

| 指标 | G301 前版 → 复用视图 | T305 前版 → 复用视图 |
| --- | ---: | ---: |
| 公开接受 | 600 → 600 | 605 → 604 |
| 正式接收并实际消费 | 355 → 421 | 402 → 445 |
| 补零 | 236 → 167 | 196 → 154 |
| 本地发送过窗 | 167 → 124 | 202 → 120 |
| 其中发布阶段过窗 | 28 → 20 | 87 → 28 |
| 周期准入迟到 | 12 → 38 | 2 → 1 |
| 周期派发迟到 | 28 → 16 | 23 → 30 |

G301 在记录可排除外层 IRQ 和离开 Host 任务区间重叠的接受样本中，
选窗至原生入口的本板墙钟从 164～170 µs 变为 141～147 µs（分别
4 条、3 条）。其他样本继续保留。T305 的保留测量不足以给出同样的
排除条件。以上仅说明已观察到的发布路径变化，两轮总交付差额和
发布过窗差额无法全部归因于首片视图复用。

T305 第二代保留的四个发布拒绝样本都在截止前选窗，到原生入口时已超期，
且未拷贝或发布。前三票的同板 IRQ47 记录覆盖各自原截止；票号 303 进入
外层 IRQ 时就绪队头记录为类型 5，分发表读回对应 `evt_prog_start_isr`。
票号 310 和 318 没有可归于单一回调的队头证据。票号 321 的 IRQ 区间
未被有效采样，具体等待原因保持 UNKNOWN。

| T305 票号 | 选窗时剩余 µs | 进入原生时超期 µs | IRQ47 区间 µs |
| --- | ---: | ---: | --- |
| 303 | 489 | 538 | 9628921～9629471 |
| 310 | 328 | 762 | 9698915～9699443 |
| 318 | 332 | 746 | 9778921～9779455 |
| 321 | 1194 | 688 | 未测得 |

独立对账确认 1204 帧公开接受、866 帧正式有效交付并数字消费、321 次
补零。发送侧 960 帧安全退休，空口结果为 UNCONFIRMED，另有 244 次
本地过窗。正式回调无内容错误、重复或 ISR 调用，保存的 16 条正式回调
CRC 全部一致，9 帧符合条件的 STOP 尾帧均已实际消费。补零的逐帧归因
继续开放。两板原有 STOP／再次 START／RELEASE 生命周期检查通过，原生
TX free credit 各 2，TX、RX、worker 和 timer 终态资源检查通过。两板
完整应用区逐字节复核、运行代码及任务所有权读回均通过，保留本轮镜像。
有限 Host 栈水位为 G301 3812 B、T305 3928 B，容量各 8192 B，记录中
溢出为零。诊断检查通过，原正式 PCM 质量仍 FAIL，冻结一轮后停止。

本轮范围为 301／305。309 保持既有音频固件，RF 采集、CRC 解包及逐包
关联新增数均为 0。空口标准封装、安全恢复、校准时延、普通 SLE、长测和
M0～M5 完整验收继续开放。

实板索引 213 项全部匹配，SHA-256
`df2ebc8380f38abc57f947bce7b69e6649e04c508ec02c3901dd407e4962a556`。
同目录保留冻结配置、运行指令、原始 UART、读回、原始 FAIL 和复算脚本。

```sh
out=artifacts/ws63-audio/body-prepared-view-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-prepared-body-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-body-prepared-view-g301-20261205 \
  --output /tmp/ws63-prepared-body-distribution.json --budget-partition --preclaim --replay-current
python3 tools/ws63_audio/irq_queue_evidence.py artifacts/ws63-audio/build-body-prepared-view-node2-20261205-r2 \
  --uart "$out/01-23121305.selected.uart.bin" --dispatch-file "$out/runtime-code-01/23121305/dispatch.bin"
```

## 2026-12-05 复用相邻收集窗的同一个开启点

`c739a527` 的同映射硬件账目中，244 次本地 TX 过窗为 196 次选窗阶段和
48 次发布阶段。选窗阶段里已有计数分别定位 115 次领取时超期和 53 次取钟
后超期，余下 28 次由后续边界拒绝。T305 保存的第二代票号 303、310、318、
321 都在原生当前组之后的第一组完成选择。取钟观测至选择的墙钟分别为
874、1025、1015、157 µs，仍包含抢占。此前三点共用样本验证的尝试及撤回
见本文件 11 月 21 日记录。

本次只复用一次同步选择内已经成功投影的同一个端点。单 SDU/组验证保证
SDU 周期等于组周期。同一轴上前一个候选的 `next_opening` 恰好是相邻候选的
`opening`，两者使用同一冻结 clock sample、代次、now 和误差模型。只有当前
候选完整验证且原准入规则要求继续搜索时，才把该端点及其误差范围借给下一
候选。组起点和下一开启点继续使用原投影；跨生效组时重新投影，保留未发布
新轴的 BUSY。没有跨 SDU 缓存、重新领取、换目标、开关中断或修改时间门槛。
原生发布仍复核截止、资源、安全及实际复制结果。

`pcm_collect_opening_reuse_version=1` 登记执行路径。配对工具继续要求一致的
明确版本，链接工具核对原起点、完整 SDU 路径和 cutover 调用同一个投影函数。
复用现有收集窗口测试验证第二和第三候选、30 位粗时钟回绕、39 位组号边界、
非零误差余量、真实 cutover 和未到生效条件。独立主机比较固定 iob 原始 C
`c739a5274`，普通和 cutover 各 50000 条，状态、成功窗口各字段及失败无输出
全部一致。实际 C 包装计数分别减少 39334、26267 次投影调用。该计数覆盖测试
生成的输入分布，硬件收益与交付变化需单独验证。

软件证据在 `artifacts/ws63-audio/adjacent-collection-opening-software-20261205/`。
首个主机构建因默认缓存目录只读退出；保留该日志，之后使用本次专用的
`/tmp/ws63-collect-opening-ccache`。没有因此改动 CMake 或共享缓存。复现独立
比较和主机套件均无需访问设备。

```sh
sh artifacts/ws63-audio/adjacent-collection-opening-software-20261205/reproduce.sh
CCACHE_DIR=/tmp/ws63-collect-opening-ccache cmake --build /tmp/ws63-preclaim-trace-build -j 10
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build --parallel 10 --output-on-failure
```

实际 RV32 定时组合 24 项全部通过。两次输出除重现命令路径外逐字段相同。
用例执行实际 Host 适配 C、原厂 TXPD 构造及计数指令；时钟、加密状态和退休
仍用夹具。这些证据在 `adjacent-collection-opening-timed-rv32-20261205/`。
第一份 SDK 已生成签名和 ELF，旧运行期更新审计仍要求从收集入口调用旧的
公开单窗函数，因而拒绝。沿真实 `collect_at_cutover` 调用边核对新锚点检查
及共享投影。普通收集的三处投影调用由 GCC 合并到一个仅重载参数的函数内
跳板，审计验证三处入口及确切尾跳。新旧 ELF 各按自己的路径配置通过，互换
配置均被拒绝。首次 SDK 退出及原 ELF 保留。

修正提交 `673da18a` 的两份 SDK 均通过全部链接检查，匹配的 Host 和
Controller 库成员及次序沿用。当前生效轴的投影函数入口栈保留 256 B，
cutover 调用帧为 288 B，均与对照对应函数相同。单窗起点的公开调用桥新增
48 B 保留。带 RV32 函数内参数跳板的完整路径峰值未确定。软件与 SDK
索引 4017 项全部匹配，SHA-256
`8acf01f86f911c4d19334c6d1126a4631d122e2dbf75fdc53f46dbaa67ee9909`。

`87a812d8` 冻结同映射 G301/T305、230400 baud、每板两段名义 3 秒、
40 秒 UART 观察、一轮零重试。签名应用范围在 `[0x230000,0x3df000)` 内。

| 节点 | 签名大小 | SHA-256 |
| --- | ---: | --- |
| node1 G301 | 1765184 B | `20d8caa25c34c6b3ca5ae4992d7474c53236b0be58d4bb9d0b980db89bec9722` |
| node2 T305 | 1765376 B | `25317d1c5b71c9340bad801b9fa111baf035575b23d24c0c0e11e284b1f546ec` |

### 同映射实板对照

两板各完成两段双向加密 320 B／10 ms 源，实测首末帧生成跨度
2.989858～3.019941 秒，40 秒为观察窗口，零重试。以下均为本板计数，
接收来自对端。原质量判据继续 FAIL，捕获的实际 live map 核验通过。

| 指标 | G301 前版 → 复用开启点 | T305 前版 → 复用开启点 |
| --- | ---: | ---: |
| 公开接受 | 600 → 600 | 604 → 605 |
| 正式接收并实际消费 | 421 → 447 | 445 → 392 |
| 补零 | 167 → 150 | 154 → 207 |
| 本地发送过窗 | 124 → 157 | 120 → 98 |
| 其中选窗阶段过窗 | 104 → 137 | 92 → 75 |
| 其中发布阶段过窗 | 20 → 20 | 28 → 23 |
| 周期准入迟到 | 38 → 44 | 1 → 0 |
| 周期派发迟到 | 16 → 4 | 30 → 50 |

G301 在可排除记录的 IRQ 和任务离开区间重叠的已接受样本中，从本板取钟观测
至选窗完成，前版 3 条为 159～164 µs，本轮 4 条为 150～166 µs，区间重叠。
两轮所留样本均选择原生当前组的下一组。T305 保存的墙钟样本为前版
164～168 µs、本轮 152～159 µs，现有记录均无法排除调度重叠。本轮未证实
实板选窗耗时稳定缩短，整轮正式交付由 866 变为 839，两轮差额不能归因到
某一条省略的投影调用。

G301 第二代票号 303 在 `6636558 µs` 进入 core dispatch，距原截止
`6636809 µs` 还有 251 µs。取得来源时间为 `6637585 µs`，完整 SDU 领取
完成时已超期 951 µs。同票的 IRQ47 区间 `6636619～6637218 µs` 覆盖
截止，发生在新逻辑执行之前。该区间还有任务离开和未知余量，保留原始来源
和 Host 迟到分账，不以这条样本归因全部过窗。

发布阶段各保留一个同票跨截止观测。G301 票号 308 在截止前 294 µs
完成选择，原生入口已超期 600 µs，IRQ47 区间为 `6686615～6687137 µs`。
T305 票号 305 对应 330 µs、585 µs，IRQ47 区间为
`9836698～9837253 µs`。两票均在复制和发布前拒绝，外层 IRQ 记录不能
归到唯一的厂商队列回调。

T305 同一票号 305 的源生产者于 `9833415 µs` 进入。相关 timer1 派发于
`9833431 µs` 开始，回调时刻为 `9833454 µs`，两者均晚于生产者进入。
原严格诊断因此保留 `source_arm_complete` 和 `source_dispatch_complete`
失败，生产者实际被哪条路径唤醒仍未知。它与稍后同票的发布超期分别计账。

独立复算确认 1205 帧公开接受、839 帧正式交付且实际消费、357 次补零。
950 帧安全退休且空口状态为 UNCONFIRMED，另有 255 次本地过窗。16 个
正式回调样本 CRC 均匹配，内容错误、重复和 ISR 应用回调为零。16 个已
交付 STOP 尾帧全数消费，原正常 STOP／再次 START／RELEASE 检查通过。
TX、RX、worker 及 timer 静止，credit 各 2。两板完整应用区回读、实际
SRAM／TCM／分发表及已退休任务所有权核验通过，CPU 已恢复并保留签名
候选。有限 Host 栈水位为 3624／3928 B，各 8192 B，记录中溢出为零。

原质量 FAIL 与原诊断 FAIL 保留，计划执行一轮后停止，零重试。309 沿用既有
固件。RF 捕获、CRC 解包及逐包关联新增数均为 0。闭环时延、安全恢复、
普通 SLE、长测、AUTO 及 M0～M5 继续开放。

实板索引 214 项全部匹配，SHA-256
`c744e1cf4acf01969d0d03d8446210312f30384f8d22b1b1918dd9c02cf053ce`。
原始数据、独立对比、两板完整应用区读回及定时失败分析位于以下路径。

```sh
out=artifacts/ws63-audio/adjacent-collection-opening-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-adjacent-opening-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-adjacent-collection-opening-g301-20261205 \
  --output /tmp/ws63-adjacent-opening-distribution.json --budget-partition --preclaim --replay-current
```

## 2026-12-05 START 后用同一份 SED 读回复核并留证

`88683192` 保留的 G301 票号 308 和 T305 票号 305 均有 IRQ47 区间覆盖原
发布截止。本轮复核两端实际分发表和 IRQ 边界，两次队列索引均前进两项，
仍无法把整段 IRQ 墙钟归给某个子回调。仅修正独立核实的原生 START 重复工作。

原 `evt_task_gle_iob_start_cbk` 在原厂 callback 返回后先定位 SED，读取信道
图字和控制位作校验，随后再次定位 SED 并读取同一组字作 `live_map` 留证。
校验和证据因此可能来自不同读取。现有两个读者统一为 `post_map_readback`，
在原 IRQ 排除和同一 parent/安装身份内，以半字读取一次 SED 14、15、16、
69、70。保留这五个字并用于比较。SED70 的使能位从同一个原始字读取，
同时从保存的图字中剔除。SED8／93、LM 所有者和 LM 图仍独立复核。启动前
写入、回读、信道图选择与跨度、原厂调用、过窗拒绝和延期故障退休均沿用。
读回是有序的软件采样，未将这些半字解释为硬件同时锁存。

复用原 native config 用例，逐个破坏五个图字、四个控制位和 LM 图，验证
捕获字节与实际比较一致，保留已返回的原厂错误，拒绝再进入并按原路径释放。
1722 项 ASan／UBSan 主机测试和 1900 项工具测试通过，日志在
`artifacts/ws63-audio/native-post-map-readback-software-20261205/`。
时钟取样、缓存、r1、2 ms 容差、
发送阶段及 PCM 格式没有调整。当前无证据量化本改动对 IRQ47 驻留和正式
PCM 交付的影响，需在同映射同配置下核验。

```sh
CCACHE_DIR=/tmp/ws63-collect-opening-ccache cmake --build /tmp/ws63-preclaim-trace-build -j 10
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build --parallel 10 --output-on-failure
```

`c801e038` 两份 PCM SDK 均通过全部链接检查。两端实际 ELF 中的读回函数
位于 SRAM，原厂 START 返回后可达，启动前独立复核仍保留。核对真实图字
偏移表、半字读指令、四次循环和 tail/control 路径。正常成功路径的 START
后 SED 半字读取从原 13 次变为 7 次，控制位及 LM 验证仍在。签名分别为
1765184 B 和 1765376 B，SHA-256 为
`fcebbd0d19cf58202ae8981f071ca61f7c57c77f34a12b953b430553f32438a0` 和
`f06340a630130eeae1b0bfac36f803462ea0509f5a7dd32fb80c0ce9520cce98`。
两端 Host 与 Controller 库的有序成员和内容与对照一致。

`bccd25d3` 冻结同映射 G301/T305 一轮，230400 baud，应用范围
`[0x230000,0x3df000)`，每板两段名义 3 秒、40 秒 UART 观察，零重试。
按原冻结标准执行。上一篇 T305 timer1 关联失败保留，通过新预检只确认
原资源静止和两板 CPU 恢复。软件、链接核验和预检的 2341 项索引均匹配，
SHA-256 为 `a8782568fc026a88162f95e03f24c52061ea143fcef90c88b70ca3fcb4a5e76d`。
改动的有限实板观测复用既有 `IOB_UPDATE_COST`。原厂返回至 wrapper 返回的
区间含后续所有者、map 和参数读回校验，仍是本板墙钟的一部分。

一次冻结实板轮次已完成，G301/T305，两端均为加密 16kHz／16bit／单声道
320B／10ms。G 的两段源首末跨度为 2.989958／2.989971 秒，T 为
3.010371／3.020104 秒。40 秒为 UART 观察窗。本轮零重试。两板通过完整
应用区读回、CPU 恢复和退休后资源静止检查，保留现写候选。309 和 E310
未参与，本轮新增空口 CRC 解码和 RF 关联均为零。

| 观测 | G23121301 | T23121305 | 合计 |
| --- | ---: | ---: | ---: |
| 源生成及公开接受 | 600 | 605 | 1205 |
| 对端 PCM 在本板正式交付并消费 | 357 | 405 | 762 |
| 本板补零 | 235 | 195 | 430 |
| 本板发送过窗 | 179 | 186 | 365 |
| 本板发送 BUSY | 0 | 1 | 1 |
| 安全退休但发送结果未确认 | 421 | 418 | 839 |
| 已交付 STOP 尾帧消费 | 5 | 6 | 11 |

正式回调无内容错误、重复或 ISR 回调。16 个留存 PCM CRC 独立核对匹配，
正式交付后的取消及过期均为零。RX 准入过期 35 次，派发过期 25 次，
另有 2 次其他准入拒绝。仍无逐帧证据将全部补零对应到发送端过窗、底层
缺失或接收端过期。两板按原状态机完成正常 OPEN、首事件 live map、
STOP、同通道再次 START 及最终 RELEASE，每次末尾 credit 都回到 2。
独立诊断和资源检查通过。原质量结果保持 FAIL。

原厂 START 返回至 wrapper 返回的四个生成后样本保留活动身份，前版事件
43／79，本版 44／81。G 侧墙钟 76／95 → 80／82 µs，T 侧
89／67 → 81／74 µs。两版范围重叠，这次实测未确认耗时收益。正式交付
由上一轮 839 降到 762，补零 357 → 430，发送过窗 255 → 365。每版本
只有这一轮同映射对照，无法将变化归因于读回改动。源码上的确定收益限于
同份证据核验和消除六次 SED 读操作。

八个有界领取前样本均未跨截止。另对四个原发送拒绝样本确认及时选窗、
进入原生发布时已过窗，且同票 IRQ47 区间覆盖原截止。G 票号 302，
T 票号 305／312／316，均观察到队列索引模增量 2。所见 IRQ47 外层跨窗
持续存在，仍无法识别其中唯一的内部分发，也无法外推到全部过窗。保留
发布前等待、接收端准入／派发、安全恢复、校准时延和长测为独立问题。

本轮完整日志和驱动在 `artifacts/ws63-audio/native-post-map-readback-hardware-20261205/`。
`round-01.json` 保存实际命令及应用区 SHA-256，`independent-readback.json`
核对签名字节和擦除尾，`post-map-comparison.json` 保留原值和本轮墙钟，
`publish-cutoff-irq-evidence.json` 保存同票发布跨窗。独立证据索引
214／214 项匹配，SHA-256 为
`dd47ca64c8126745585f7de0798605249ecb3afece276f4a1f97a02cf9f0fe1c`。

```sh
base=artifacts/ws63-audio
a="$base/native-post-map-readback-hardware-20261205"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-post-map-owner.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  "$base/control-native-post-map-readback-g301-20261205" \
  --output /tmp/ws63-post-map-distribution.json --budget-partition --preclaim --replay-current
```

## 2026-12-05 IRQ47 外层区间的原生时钟分段

上轮四个同票发布跨窗样本的 IRQ47 外层墙钟为 530～574 µs，队列入口均
没有 ready 位，结束索引模增量均为 2。两端原记录的嵌套计数均为零。
实际链接 `gle_isr` 在入口之后先读/清中断状态，再执行唯一原厂时钟读取，
随后查队列首项。按条件从原路径进行一次 5 µs 等待及重读。后段还可能
执行多笔队列派发、直接 START 和原有唤醒。以前的入口 head 与事后表
回读无法区分这几段。

在 `--pcm-irq-queue` 与 `--native-period-irq-clock` 同时启用的观察构建，
最大外层 IRQ 退出后从既有原厂读钟 wrapper 的常驻记录复制一份时间对。
只接受与原 handler、原外层区间匹配，严格晚于入口、早于或等于出口的
同板时间对。整个原窗口有嵌套记录时保留原始字段及不确定性。过期、倒序、
饱和、外层非 GLE 或缺失没有有效分段。仅复用原 hook 时间和原 raw pair，
不加 TCXO 调用、射频时钟请求、表写入、ISR 输出或新缓冲队列。
原 `SERVICE_IRQ_QUEUE` 格式不变，新增逐票 `SERVICE_IRQ_ENTRY_CLOCK`
仅随原退休报告输出。算出的前段、原生调用括号和后段三项均为墙钟。
原生调用括号包含测量边界本身，后段可能含多个派发，也未确认持续负载上界。

主机 C 验证时间对的有效、缺失、陈旧、倒序、越界、饱和、嵌套及被更长
非 GLE IRQ 替换等行为。1722 项 ASan／UBSan 和 1901 项工具测试通过。
新读者对上一轮两份实际 UART 各保留 8 条旧队列记录，无新增时钟证据，
原质量 FAIL 保持。原始输出见
`artifacts/ws63-audio/irq-entry-clock-software-20261205/`。
现有媒体窗口、无线参数、缓存、credit 和业务验收条件不变。新分段在
最终 SDK 链接及准入前仍需核验，当前无新实板 PCM 时钟归因。

`509b3d0a` 提交观测，`08a87cd7` 按真实编译器产物复核唯一有尺寸的
`irq_entry_span.constprop.0`。保留第一份 SDK 因原审计只接受未克隆名称
而退出的记录。修正审计对该 ELF 独立重放通过，随后两份 SDK 从源重构并
通过全部链接检查。每端确认原 `gle_isr` 唯一时钟调用、精确 wrapper 返回
位置、两次原有 TCXO、采样只复制一次已有 32 B 原始记录。Host／Controller
归档的有序成员和内容与上轮相同。最终 Python 1901 项通过。

| 旧轮次样本 | 选窗剩余 µs | IRQ47 退出至原生入口 µs | 选窗至原生入口扣除该 IRQ47 区间 µs | 已知该后段 task6 区间 µs |
| --- | ---: | ---: | ---: | ---: |
| G301 ticket 302 | 134 | 459 | 486 | — |
| T305 ticket 305 | 250 | 489 | 519 | 199 |
| T305 ticket 312 | 424 | 330 | 471 | — |
| T305 ticket 316 | 353 | 359 | 464 | 154 |

旧轮次复算复用原始 TX frontier、IRQ 和任务身份。同四票在扣除该 IRQ47 的
已观察墙钟区间后仍超出各自选窗剩余；这是一项墙钟分解，不能模拟改变调度
后的结果。已记录的 task6 区间可与其他 IRQ 重合。破折号代表最长任务记录
没有落在该后段。剩余时段的组成、IRQ47 内部分发和所有过窗的总体原因
仍需核实。旧版四个其他更新事件的时钟括号为 3～5 µs，与这四票的 IRQ47
均未匹配，不能代替同票测量。复算见
`irq-entry-clock-software-20261205/post-return-budget.json`，SHA-256
`a5b61b8d98dda36698fe8db678a563af6d0e03923fd097e5798d50d977f50483`。

候选签名分别为 1765888 和 1766016 B，SHA-256 分别为
`359902b3e8167f8feab3e9490f52872b3ae047b654ad7347724b4eb9bb8a8336` 和
`7da19d6cd61c2c38b702a683dce4d504bf3c0a888e7008b961d02e34e1ecd809`。
两端目标擦除对齐范围均为 `[0x230000,0x3e0000)`。额外一页
`[0x3df000,0x3e0000)` 已在普通 SLE 终态后双读两板，均为空白且与原始
备份一致，分区表逐字节匹配，CPU 前后均运行。未在这一步修改设备。
预检在 `irq-entry-clock-tail-preflight-20261205/`，索引 12／12 项，
SHA-256 为 `1c2c61703ca938e2ac55f95d806511e6abf462c6d9798aae148da7f95854f687`。
候选 SDK 与旧轮次复算的索引 2337／2337 项，SHA-256 为
`3581a225ac8c29461434b8b04bcc6a716d847a6be7865c7fecd64d1dcfee6e55`。

```sh
base=artifacts/ws63-audio
python3 tools/ws63_audio/verify_evidence.py index "$base/irq-entry-clock-tail-preflight-20261205/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$base/irq-entry-clock-sdk-20261205-r2/evidence-index.json"
python3 tools/ws63_audio/irq_queue_evidence.py "$base/build-irq-entry-clock-node1-20261205-r2"
```

候选尚未烧录。新增 IRQ 栈路径预算独立记入 `host-stack-budget.txt`。
两板仍运行已通过普通 SLE／空 ISO 的固件。先冻结新 PCM 轮次后再获取
同票时间对，保留原 PCM 质量失败。有效交付率、消耗时延、安全、AUTO、
恢复和长测未获新证据，M0～M5 仍开放。

### 2026-12-05 同票 IRQ47 时钟分段实板结果

`df1771dd` 冻结 G301/T305 一轮。两端 320B／10ms 加密 PCM，原媒体和
无线参数保持，额外擦除页逐板双读备份。原空 ISO 候选的 13 项资源重新
读回归零后，才烧录两端 `[0x230000,0x3e0000)` 应用。每板两段源实际
首末帧跨度为 2.989884～3.030249 秒，40 秒只用于 UART 观察。零重试，
未操作 309 或 E310，新增 RF CRC 与唯一关联均为 0。

| 指标 | G301 | T305 | 合计 |
| --- | ---: | ---: | ---: |
| 公开接受 | 600 | 603 | 1203 |
| 本板收到的正式应用回调帧 | 351 | 452 | 803 |
| 本板数字 sink 消费帧 | 351 | 451 | 802 |
| 本板补零 | 239 | 146 | 385 |
| 本板发送过窗 | 138 | 185 | 323 |
| 安全退休且发送结果未确认 | 462 | 418 | 880 |
| 已交付后播放游标过期 | 0 | 1 | 1 |
| 已交付 STOP 尾帧消费 | 6 | 4 | 10 |

16 个留存 PCM CRC 独立重算相符，内容、重复、ISR 应用回调计数均为零。
T305 第一段明确报告 218 次交付、217 次消费、1 次交付后过期、0 次取消，
该段跳过一个播放位置。签名 SDK 中 `sink_poll` 只有游标已经越过以及显式
期限已过两个分支增加 `rx_expire_after`，后者还增加生命周期
`CONSUMPTION expired`。本板寿命计数显式期限为 0，故可以将这 1 次定位到
播放游标越过分支。10 帧正常 STOP 尾帧均消费，尾帧过期为 0。该帧的
具体序号、任务延迟起因和跨端校准延迟没有证据。原质量及正式两代总体
判据保持 FAIL。

各板 8 个队列窗口记录均完整，11 个取得有效时钟分段。原生时钟括号
2～4 µs，观察到的读钟后段为 335～612 µs。T305 第二代票 302 从选择完成到
IRQ47 进入经过 1316 µs，其中同票保存的任务 6 区间有 484 µs 在该段中。
外层 IRQ47 为 558 µs，依次为读钟前 6 µs、原生时钟括号 2 µs、读钟后
550 µs。其原收集截止落在读钟后 140 µs。IRQ 退出到原生发布入口仍为
403 µs。进入 IRQ 的队头已就绪，类型 5，实际回读指向
`evt_prog_start_isr`，索引模前进 1。这个队头证据及时间分段仍无法给出
唯一内部回调执行、独占成本或总体原因。G301 同代票 312 则在 native
拷贝后比原截止晚 1 µs，发布为 0，已记录的 IRQ47 在拷贝后 10 µs 才进入。
该票与 T305 的发布前跨窗分账。

原严格诊断仍 FAIL。G301 第二代票 303 的源到期为 6513002 µs，保留的
同代邻近 Host timer 到期为 6511003 µs，解析保留 OTHER_DEADLINE，源定时器
的同票 arm 和派发证据不完整。两路定时器总体退休核对通过。T305 的 1 帧
游标过期使原正式门槛失败。两板实际 STOP、同通道再次 START、RELEASE、
credit 各 2，以及应用、SRAM／TCM、实际 IRQ 分发表和 TaskCB 核验完成。
两板保留本轮签名镜像，CPU 运行。对照的前一轮有 762 帧交付并消费；
本轮的有限差异无法归因到观测改动。该结果保留为一个失败轮次，未跑额外
轮次以改变结论。下一阶段继续处理原生 START 派发和 Host 等待，当前
控件覆盖率、媒体质量、校准、安全恢复、切换及 M0～M5 均保持原验收范围。

证据根目录 `artifacts/ws63-audio/irq-entry-clock-hardware-20261205/`。
`publication-clock-partition.json` 用实际 IRQ 表重建同票分段，
`playout-retirement-branches.json` 核对签名源码的两个计数分支；
`source-owner-accounting-01.json` 复算 CRC 和生命周期资源。
索引 221／221 项独立匹配，SHA-256
`830a68dd87bbf2c97d23475662b27ca553a05695ce1c6ca4c3c22d883eda05bf`。

```sh
a=artifacts/ws63-audio/irq-entry-clock-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 "$a/publication-clock-driver.py" "$a" /tmp/ws63-irq47-publication-replay.json
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-irq47-owner-replay.json --round 1
```

## 2026-12-05 定时 BODY 在选窗前准备原生输入

签名镜像的两段拷贝实际调用 ROM `memcpy_s`（`0x10aeb4`），分别搬运
3 字节 BODY 头和 320 字节 PCM。G301 的拷贝越窗保留原归因。T305 另有
发生在原生入口之前的跨窗，已记录的 IRQ 和任务等待不能算作 C 复制成本。

沿 `ws63_service_timing_submit_periodic` 检查，v1 在选窗前生成首片视图，
随后才在借用发布回调组装原生输入、描述符容量和 SDU 完成计划。v2 在原
领取时点和几何检查之后、选窗之前准备这三个纯数据对象。它们借用同一份
请求和载荷，只在本次同步调用中存在。准备错误仍在原发布位置报告，保留
先选窗再报告发布错误的顺序。普通单片、双片和 FIFO 入口复用同一片段构造
及资源提交逻辑。

选窗后继续核对活跃容量和 credit，取得元数据 lease，再在同一原生所有者
内拷贝并复核地址、安全、窗口和截止，按原规则提交或回滚。业务字节、存储
布局、窗口和接收路径沿用原配置。`pcm_body_prepared_view_version=2` 要求
两板版本相同。链接审计分别核对准备调用和实际发布所有者，保留 v1 规则。

ASan／UBSan 主机 1722 项、工具 1901 项通过。RV32 明文和加密配置合计 24 项
通过。除命令路径外，与前次 24 项保留字段逐项相同。原厂 TXPD 构造及计数器
指令在 RV32 中执行，父时钟、分配器、MIC 查询及退休条件仍由夹具提供。
首次运行的调试套接字权限错误保留，后续本机运行完成。复算和日志位于
`artifacts/ws63-audio/body-prepared-input-software-20261205/`，原始 RV32
结果位于 `artifacts/ws63-audio/body-prepared-input-timed-rv32-20261205-r2/`。
此次改动的实际墙钟收益及正式 PCM 质量需按冻结候选在板上核验。

```sh
python3 tools/ws63_audio/native_tx_contract.py <new-artifact-name> \
  --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 \
  --probe-dir artifacts/ws63-audio/body-prepared-view-timed-rv32-20261205-r2/probe-support \
  --case-set timed-sdu --counter-functions native --profiles plain secure
```

### SDK 与实板对照冻结

源码 `90f7cba77` 的两个签名 SDK 均通过构建、定时及会话链接审计。
Host、Controller 库成员逐项一致。两端选窗后的三个发布函数共含 104 条
反汇编指令，v1 为 215 条。选定发布路径的静态驻留量从 208 B 降为 112 B。
指令计数含未执行分支，静态驻留量也未计入全部调用和上下文开销。
`body-prepared-input-sdk-20261205/` 保存构建命令、签名、库对账和链接结果。
单独的栈审计回放记录定时桥到选窗前准备函数的直接路径。

`tools/ws63_audio/configs/pcm-body-prepared-input-hardware.json` 冻结单轮
G301/T305，对照上一轮相同角色，应用范围 `[0x230000,0x3e0000)`。
两端各两段名义 3 秒源，UART 观察 40 秒，零重试，沿用原加密 PCM 判据。
烧录前从正在运行的两板独立读回旧应用、SRAM／TCM、IRQ 分发表及资源状态。
两板已静止，CPU 运行。上轮原判据 FAIL 保留。该轮依用户直接烧录授权保留
新候选，原备份仍供恢复；23121309 和 E310 沿用当前安排。

### 实板结果

按 `5edc1a85` 执行一轮 G301/T305 加密 320B／10ms 双向 PCM，零重试。
两端各两段源，实际首末帧跨度 2.989913～3.010357 秒。原质量判据 **FAIL**，
两板 `periodic_chain` 均失败。正式交付、正常 STOP、同通道再次 START、
最终退休回读均有证据。

| 计数 | G301 | T305 | 合计 |
| --- | ---: | ---: | ---: |
| 公开提交接受 | 600 | 604 | 1204 |
| 本板正式回调且已数字消费 | 355 | 373 | 728 |
| 本板补零 | 234 | 224 | 458 |
| 本板发送过窗 | 214 | 210 | 424 |
| 底层安全退休，发送结果未确认 | 385 | 394 | 779 |
| STOP 后依原时轴消费的尾帧 | 7 | 4 | 11 |

另有 G301 第一次流 1 次 BUSY。16 份保留样本由独立 PCM 生成器重算 CRC
一致，内容错误、重复、ISR 应用回调和正式交付后的取消／过期均为 0。
两端 live map 和资源退休核验通过，尾帧没有取消或过期。两板各归还 2 个
原生 credit。未做校准时延或 RF 捕获。补零逐帧归因和空口结果继续开放。

上一轮同角色共 803 帧回调、802 帧消费、323 次本地发送过窗。本轮两段
合计 318 次选窗拒绝、107 次发布拒绝，上轮分别为 233／90。第二段的
选窗拒绝从 102 增至 153，独立计数分账如下。

| 第二段流的本地阶段 | 上一轮 | 本轮 |
| --- | ---: | ---: |
| 领取时点已迟 | 40 | 49 |
| 取钟后已迟 | 30 | 59 |
| 最终选窗复核已迟 | 32 | 45 |
| 进入发布后拒绝 | 32 | 51 |

T305 的 311、313 两票在各自截止前完成选择，分别在进入原生发布前跨窗，
未开始拷贝。IRQ47 分别跨越截止 574 µs、542 µs，原生读钟括号均为 2 µs，
时钟读取后的 IRQ 区间分别是 561 µs、531 µs。两次进入 IRQ 时队头未就绪，
环索引模前进 2，保留 `NO_READY_HEAD_AT_ENTRY`，无法确认唯一子回调。
IRQ 退出到原生入口另有 540 µs、253 µs。两轮之间的计数变化无法从有限的
抢占样本归因到代码改动。下一步重点区分选窗前 Host 调度、取钟后的等待和
已验证的 IRQ 占用，保持原收集窗口和截止。

严格诊断仍 FAIL。T305 第二代票 305、306 只匹配其他 deadline，缺少同票
源定时器 arm 和派发归属。应用区完整回读与两个签名镜像及擦除填充逐字节
一致，SRAM／TCM、分发表和任务身份核验通过。两板保留新候选、CPU 运行。
本轮不再追加测试。下一轮换角、长测、校准时延和 M0～M5 完整目标仍开放。

原始证据位于 `artifacts/ws63-audio/body-prepared-input-hardware-20261205/`。
索引 213／213 项一致，SHA-256
`58445279fd2d4de5e737e75c980bb00da62f2e44140f3e282321b28e0b1bf958`。

```sh
a=artifacts/ws63-audio/body-prepared-input-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/body-prepared-input-accounting.json --round 1
python3 "$a/publication-clock-driver.py" "$a" /tmp/body-prepared-input-irq47.json
```

## 2026-12-05 选窗复用本次候选存储

当前失败轮的两板各四条完整源路径可重放，原质量结果逐字段一致。T305
第二代 303 票在 9749895 µs 已完成 SDU 领取，剩余 1556 µs。随后到取钟
观察点用时 2089 µs，其中实际硬件读钟括号为 11 µs。跨过原截止的
IRQ47 区间长 519 µs，另外有 155 µs 的已记录任务区间。余下墙钟的原因
尚缺证据。最终选窗计算在观察点之后另用 181 µs。分析只覆盖这次完整记录，
其他选窗失败保留聚合分账。

原投影器在栈上构造整份窗口，再复制给当前候选。切换分支另复制一次，
最后成功时调用者才发布该窗口。本次仅使用调用者这一次的私有候选存储。
同一轴的相邻开启点仍在覆盖前读出。跨轴时仍独立投影远端开启点并保留
未发布新轴的拒绝。公共入口仍在成功后才发布完整结果，各层继续原样返回
失败。轮数、投影次数、源时点、截止、资源、MIC、PCM 载荷和安全检查沿用。
`pcm_collect_opening_reuse_version=2` 标识实现，配对仍校验同版本。

固定旧源 `4c564a476` 的独立主机比较覆盖普通、切换各 50000 条。状态、
成功结果各字段、投影次数和失败零输出均一致。主机 ASan／UBSan 1722 项、
工具 1901 项通过。RV32 定时组合明文、加密共 24 项通过，除命令外结果与
上一版逐字段一致。父时钟、分配、MIC 查询和退休条件继续使用夹具，原厂
TXPD 构造和计数器组合执行。源码改动的实板收益需要由本板墙钟单独核验。

软件输出位于 `artifacts/ws63-audio/preselection-attribution-20261205/`，
RV32 原始运行位于 `artifacts/ws63-audio/collect-candidate-workspace-timed-rv32-20261205/`。

```sh
sh artifacts/ws63-audio/preselection-attribution-20261205/reproduce.sh
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-body-prepared-input-g301-20261205 \
  --output /tmp/ws63-preselection-replay.json --budget-partition --preclaim --replay-current
```

### SDK 与实板对照冻结

源码 `12cc77e1c` 的两份签名 SDK 通过构建、算术、定时及会话所有权核查。
最终 ELF 中 `audio_iob_collect_project_origin` 的 128 B 完整窗口复制消失，
保留 32 B 的相邻开启点复制。`collect_at_cutover` 的 128 B 完整窗口复制也
消失。两函数入口栈分别由 256 B、288 B 降至 128 B、160 B，属于所选函数的
静态栈分配。Host 与 Controller 库原厂成员和顺序核对一致。

`tools/ws63_audio/configs/pcm-collect-candidate-workspace-hardware.json` 固定
G301/T305 一轮，双向加密 320 B／10 ms，两端各两段名义 3 秒源、40 秒观察、
零重试。应用范围为 `[0x230000,0x3e0000)`，烧录速率 230400。入场时两板
当前旧镜像及应用填充逐字节读回，SRAM／TCM、实际分发表、资源核验通过，
CPU 运行。原先的失败轮次、原门槛与原失约计数保留。

### 实板结果

按 `744bd719` 完成 G301/T305 一轮，零重试。两端各两段实际源首末
跨度为 2.989935～3.030310 秒。原质量判据 **FAIL**，两板均有周期链路
拒绝。两端实际 STOP、同通道再次 START 及最终 RELEASE 完成。16 份
正式回调留存 CRC 独立重算一致，内容错误、重复和 ISR 应用回调均为 0。

| 计数 | G301 | T305 | 合计 |
| --- | ---: | ---: | ---: |
| 公开提交接受 | 600 | 598 | 1198 |
| 本板正式交付且已消费 | 290 | 423 | 713 |
| 本板补零 | 302 | 175 | 477 |
| 本板发送过窗 | 153 | 268 | 421 |
| 底层安全退休，空口结果未确认 | 447 | 330 | 777 |
| STOP 排空并实际消费 | 6 | 4 | 10 |

T305 另有 9 个源索引跳过。两板各归还 2 个 credit，原生队列和已追踪资源
归零。源索引跳过、发送拒绝、接收补零与正式交付继续分别统计。

上一轮同角色的正式交付为 G301 355、T305 373。本轮第二段的选窗拒绝
从 153 到 171，发布拒绝从 51 到 41。T305 的领取前迟到从 26 到 77，
发生在本次窗口投影改动之前。G301 覆盖选择区间且记录可排除 IRQ 和任务
重叠的样本为旧两条 160～161 µs、新三条 157～161 µs。该有限样本支持
保留静态栈改善，硬件选择耗时和交付率的改善尚无结论。

T305 第二代 301 票在截止前 1355 µs 完成选择，到原生入口时已过窗 985 µs，
未进入拷贝。同票 IRQ47 跨截止，墙钟 571 µs，原生读钟括号 3 µs，之后
560 µs。已就绪队头类型 5，环索引模前进 1，IRQ 退出后到原生入口 524 µs。
这保留了实际队头和分段证据，回调独占成本尚无法确定。严格诊断另在 T305
第二代票 303、304 遇到同源目标 IRQ 晚于生产入口，无法建立对应派发，
原判据仍 FAIL。

上轮签名镜像的同票复核将 T305 的 311、313 两票关联到
`frw_task_process`、`tcpip_thread`。两者在 IRQ47 前分别有 254、278 µs
的已保存任务区间。ELF 显示 `wifi_host_task` 调用 `uapi_wifi_init` 和
`tcpip_init`，前者经 `device_main_init` 调用 `frw_main_init` 并启动
`frw_task_init`。这给出了可隔离的后台任务来源，活动起因及 SLE 对共享
初始化的依赖仍需验证。对应脚本及带哈希的结果在
`preselection-attribution-20261205/previous-wifi-host-attribution.json` 同目录。

两板的应用全区及擦除填充独立读回匹配，运行 SRAM／TCM、分发表和任务身份
核验通过。两板保留本轮镜像，CPU 运行。本轮固定范围已结束，后续需分别验证
角色交换、RF、校准时延、恢复、普通 SLE 和 M0～M5 长测门槛。

实板证据 `artifacts/ws63-audio/collect-candidate-workspace-hardware-20261205/`，
原始语义重放、同角色比较和回读已封存。索引 214／214 项一致，SHA-256
`4a0d9a10873daf7267ec4f083893f6b6b97cf8ef31c195f3f20feb69f68a9e48`。

```sh
a=artifacts/ws63-audio/collect-candidate-workspace-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-collection-candidate-accounting.json --round 1
python3 "$a/publication-clock-driver.py" "$a" /tmp/ws63-collection-candidate-irq47.json
```

## 2026-12-05 隔离 Wi-Fi Host 与依赖其 HMAC 的 Radar 启动任务

保留两端现有定时、流控和协议路径，以验证独立的启动任务变量。上轮观察到
T305 发送截止前的 `frw_task_process`、`tcpip_thread` 运行区间。链接审计
把它们追到 `wifi_host_task` 的 Wi-Fi 和 TCP/IP 启动调用。Radar 启动任务
还注册 HMAC 控制和上报回调，因此隔离构建把 Radar 的两个启动入口和 Wi-Fi
Host 一起移出应用任务表，避免留下依赖未启动 HMAC 的 Radar 任务。

`build_audio.py --sle-only-boot` 仅用于带明确控制节点的候选。普通构建仍用
原任务表。隔离开关只作用于 SDK `main.c` 的三条启动记录，设备地址读取、晶振
初始化、BT／SLE 服务、共享库、射频协议参数和 PCM 处理路径沿用。构建从最终
ELF 解出启动任务表、实际入口和地址／晶振初始化调用，并将 `sle_only_boot_version`
标为 1。两板控制实验要求同一版本。该配置的实板范围为普通 SLE、SSAP、空 ISO
先行，通过后才进入加密 PCM 实验。

既有普通 SLE 和 PCM 基线已用实际 ELF 重放，共十条启动任务。新增主机测试验证
错误入口、任务隔离和两端版本匹配。1722 项主机测试和 1902 项工具测试通过。
Radar、Wi-Fi、共享启动代码对具体截止的因果贡献仍待实板核查。

### 普通 SLE 入场冻结

两份 `e17b067d` 普通 SLE／空 ISO SDK 已通过链接检查。最终启动表由
160 B 变为 112 B，恰好移去 Wi-Fi Host 和两个 Radar 启动项。其余七个
任务的名称、入口、优先级、栈大小逐项匹配原普通构建。原厂 Host 和
Controller 库成员及顺序相同。两块已运行的旧 PCM 板都直接读到了活动的
`frw_task_process`、`tcpip_thread` 和两个 Radar 任务。

`tools/ws63_audio/configs/sle-only-boot-ordinary-hardware.json` 固定一轮
G301/T305，45 秒 UART 观察，230400 baud，应用写入范围
`[0x230000,0x395000)`，零重试。保留普通 SLE、SSAP、真实空 ISO 生命周期
判据。退出后复核实际应用、资源、CPU 和 TaskCB 表。任一门槛不满足即保留
该失败，PCM 阶段继续等待。普通 SDK 索引 `2d796248b0cc23f057a23e37668780e8724ed719e5966dc2e1e12ebfc1bf9`
核对 2190 项。第一次 PCM SDK 因遗漏独立启动开关的允许列表项退出，保留
原日志，`00a5578c` 已补允许列表，原周期媒体参数判定沿用。

### 链接布局纠正

第一份 PCM 隔离镜像已生成签名，原 IRQ 审计在烧写前拒绝。移除启动表
引用触发了链接裁剪，`dts_osal_gle_isr` 的注册槽基址从 `0x183920` 变为
`0x1838e8`。同一镜像也缺少 `wifi_host_task` 和两个 Radar 启动实现。
这属于真实链接差异。旧普通镜像的入场脚本另在缺少 `loader_sha256` 时
退出，两项失败均发生在目标访问前，未烧写旧候选。

第二版通过显式链接根保留三个厂商任务函数及其依赖，启动表继续省去这三项。
ELF 审计同时检查任务表、保留的函数及共享初始化。`sle_only_boot_version=2`
标记这一隔离方式。原 IRQ 注册和硬件身份检查继续执行。待实际保留的
TCM 布局通过后，才重新冻结普通 SLE 与空 ISO 入场。

源码 `545a9e546` 的两份普通与两份加密 PCM SDK 已通过。对普通和 PCM
均逐项核对了保留的七条启动记录和厂商库成员。PCM 两端的实际 GLE IRQ
跳板与对照一致，注册槽仍是 `0x183924`。1902 项工具测试通过。

`tools/ws63_audio/configs/sle-only-boot-v2-ordinary-hardware.json` 固定新普通
SLE 入场，使用 230400 baud、G301/T305 一轮、45 秒观察和零重试。
只烧写应用 `[0x230000,0x3a2000)`。入场以当前两板真实退休状态为前置，
普通实验结束后同时检查完整应用范围和实际任务表。通过普通 SLE 与空 ISO、
任务隔离和资源退休后，才使用同启动政策的加密 PCM 候选。

### 一轮空 ISO 的实板结果与 Host 任务身份复核

按 `7513b6bbc` 固定条件完成一轮 G301/T305，零重试，UART 实际观察
45.147 秒。两端完成连接、服务发现、SSAP 交互、相同 OPEN wire 的空 ISO
建立、终止和退休。每端记录了 107 次已处理事件。独立 live map 重放核对首
8 个事件的组身份、计数及实际图，首事件生效点均为 43120，两个方向地图均为
`0f000800000000000000`，已记录的预留区间没有跨越切换点。

原控制报告保留 **FAIL**。旧验收器要求 `LLCP_BOUND` 的 Host 任务号为 15，
无法取得本轮真实角色，导致下游清理、时间参考及身份检查一起失败。两板从同次
启动记录的 READY、SSAP BOUND 和 LLCP_BOUND 均读到任务号 12。纯读回已验证
两板的签名应用及擦除填充，随后从各自 TaskCB 原始记录确认任务 12 的入口是
对应 ELF 中的 `schedule_loop`，优先级 11。先前对照启动的任务号为 15。
两端最终 13 项无媒体资源读数均为零，CPU 保持运行。两次快照均有 BT
服务任务，未见 Wi-Fi Host、TCP/IP 或 Radar 工作任务。

版本 2 的采集工具现在记录已核对的构建启动版本。新版控制检查只对该版本
在选定启动段中要求以上三条唯一记录、相同的有界任务号和匹配的会话代次。
原版构建的旧任务号检查、LLCP 方向、数学约束、通道与退休判据保留。
正式硬件验收还用实际 TaskCB 入口校验软件报告的任务号。加密路径的 LLCP
可以在 SSAP BOUND 前，两者均须晚于 READY。

证据目录
`artifacts/ws63-audio/sle-only-boot-v2-ordinary-hardware-20261205/`。
其中 `sequence.json` 和原始控制报告保留原判据，`isolated-failure-readback/`
保存安装身份、TaskCB 和资源读回。独立重放使用同一批 UART，仅从实际构建清单
补回采集时遗漏的启动版本。该实验覆盖所选普通 SLE、SSAP 与空 ISO 生命周期，
无 PCM 源、无 RF 采集。

复核采用工具提交 `d41bb78fc`，1904 项工具测试通过。封存索引 109 项
逐项核对，SHA-256
`86d07e262f23fc3dd870825c5491e8a870d9bc65364f6eb9805e76dc46a40f2b`。
原始失败可用原采集目录内保存的解析器重放。复核记录
`ordinary-verified-with-observer-correction.json` 同时固化原 FAIL、修正后
控制结果、实际 TaskCB 和独立首事件地图。

```sh
a=artifacts/ws63-audio/sle-only-boot-v2-ordinary-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/channel_map_evidence.py artifacts/ws63-audio/control-sle-only-boot-v2-iso-g301-20261205
```

### 加密 PCM 隔离对照冻结

`tools/ws63_audio/configs/pcm-sle-only-boot-v2-hardware.json` 指向以上同轮
复核与原始失败，同时固定已通过 ABI 检查的两份候选。范围为 G301/T305 一轮、
双向加密 320 B／10 ms、每端两段名义 3 秒、40 秒观察、零硬件重试。烧写仅
在现有已读回的应用范围 `[0x230000,0x3e0000)`，使用 230400 baud。
保留上一轮源／调度对照、加密和正式回调判据。结束后核查应用及运行代码、
任务表、底层安全退休、credit 和资源。该轮为同角色的受控短测。

### 加密 PCM 实板结果

按 `e63898943` 执行 G301/T305 一轮，零重试。两端各两段有效源的首末
生成跨度为 2.989963～3.030261 秒。40 秒是观察窗口。两个方向均有正式
应用交付和数字消费，原质量判据仍为 **FAIL**，双方均有周期链路拒绝。
两端同通道 STOP、再次 START 与最终 RELEASE 均有记录。

| 计数 | G301 | T305 | 合计 |
| --- | ---: | ---: | ---: |
| 本板公开提交接受 | 600 | 606 | 1206 |
| 本板正式交付并实际消费 | 422 | 356 | 778 |
| 本板接收补零 | 174 | 241 | 415 |
| 本板接收 Host 迟到拒绝 | 35 | 1 | 36 |
| 本板发送过窗 | 242 | 128 | 370 |
| 底层安全退休，空口结果未确认 | 358 | 478 | 836 |
| STOP 排空并消费 | 10 | 3 | 13 |

独立重建的 16 份正式回调留存 PCM CRC 全部匹配。固件记录的内容错误、
重复和 ISR 应用回调均为零。每端归还两个原生 credit，已观测资源归零。
两端应用字节、擦除填充、运行 SRAM／TCM、实际中断分发表及 GLE 注册槽
复核通过。退休任务表仍有 BT 任务，未见活动的 Wi-Fi、TCP/IP 或 Radar
工作任务。原始诊断门槛全部通过，原始质量失败保留。两板保留本轮
签名 PCM 镜像，CPU 运行。

对照上一轮 Wi-Fi/Radar 自动启动，G301 的正式接收从 290 变为 422，
T305 从 423 变为 356。T305 自身发送过窗从 268 变为 128，G301 却从
153 变为 242。第二段中，G301 选择阶段拒绝 62→120，发布拒绝 8→7。
T305 同阶段为 109→58 和 33→20。G301 选择阶段拒绝增加覆盖领取前
迟到、时钟观测后迟到和选择新鲜度边界。去掉这些后台任务后仍有明显的
阶段失约，且不同方向变化相反。每种启动策略只测一次同角色，无法估计
独立因果贡献或最坏时延。

T305 第二代 303 票选择完成时距截止 1349 µs，到原生入口晚 732 µs。
这次 IRQ47 的外层区间 570 µs，其中本机读钟括号 2 µs，读钟后 560 µs。
可关联的 BT 任务区间为 469 µs，IRQ 结束至原生入口仍有 303 µs。
314 票在输入检查或恢复区间跨截止，IRQ47 外层 550 µs，入口晚 621 µs。
303 票 IRQ 入口有就绪类型 5 队头，环索引模前进 1。314 票入口未观测到
就绪队头，环索引模前进 2。两条均是墙钟时间，不能推导单个回调独占成本。
两个样本扣除各自已量到的 IRQ47 区间后仍比选择余量长 162 和 71 µs。
该对照把下一步观测范围收敛到领取前等待及既有 BT/IRQ 工作与原生入口间隔。

证据目录 `artifacts/ws63-audio/sle-only-boot-v2-pcm-hardware-20261205/`。
索引 238 项逐项匹配，SHA-256
`3e74ab5b2e63250a6706fc705cdf34efaf5c81765d930c60e95e8308658fc2c0`。
本轮没有 RF 或校准的端到端时延证据。角色交换、第三方、故障安全与长测
继续独立验收。保留已有窗口、缓存和 credit。

```sh
a=artifacts/ws63-audio/sle-only-boot-v2-pcm-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-sle-only-accounting.json --round 1
PYTHONPATH=tools/ws63_audio python3 "$a/publication-clock-driver.py" "$a" /tmp/ws63-sle-only-publication.json
```

### 同签名镜像的物理角色交换冻结

`tools/ws63_audio/configs/pcm-sle-only-boot-v2-role-swap.json` 固定独立的
G305/T301 一轮。按前一轮归档的签名 SHA-256 交换两份原镜像，G 仍为应用
客户端、T 仍为服务端。该对照用于区分物理板及布置与绑定的协议角色组合。
配置继续采用双向加密 320 B／10 ms，两端各两段名义 3 秒源、40 秒观察窗口。
既有收集窗、缓存、credit 和正式交付判据沿用，零硬件重试。仅写应用范围
`[0x230000,0x3e0000)`，230400 baud。烧写前以当前实际安装镜像的 ELF
重新检查媒体资源和 CPU，结束后复查新安装身份、控制路径、任务和退休账目。
首轮的原质量 FAIL 和诊断通过记录一并钉住。该轮不包含 RF 测量。

### 物理角色交换结果

按 `816d791f5` 完成 G305/T301 一轮，零重试。四段实际源的首末生成
跨度为 2.990175～3.020166 秒。两端 LLCP 和 READY 报告各自预定角色，
首事件地图一致。
同通道 STOP、再次 START 和 RELEASE 均有记录。原质量判据仍为 **FAIL**，
两端均有周期链路拒绝。

| 本端角色与物理板 | 正式接收且消费／对端提交 | 本端发送过窗／本端提交 | 本端补零 |
| --- | ---: | ---: | ---: |
| G301／首轮 | 422／606 | 242／600 | 174 |
| G305／换角 | 471／604 | 267／600 | 124 |
| T305／首轮 | 356／600 | 128／606 | 241 |
| T301／换角 | 330／600 | 107／604 | 265 |

换角轮 1204 帧公开接受，801 帧正式交付并消费（256,320 B），389 次
补零，8 次公开接收 Host 迟到拒绝。374 次过期均在本端发送适配器进入
原生队列前记账，原生排队过期为零。830 帧安全退休并归还资源，空口结果
保留 UNCONFIRMED。12 帧 STOP 排空尾部均消费，已交付后取消或过期为零。
16 份正式应用回调留存 CRC 独立复算一致，固件统计的内容错误、重复交付
和 ISR 应用回调均为零。

两个方向的签名应用、擦除填充、实际 SRAM／TCM、IRQ 分发表、任务和
credit 回读通过。两板最终资源静止，CPU 运行，保留交换后的原签名镜像。
T301 第二代 ticket 306 的生产入口在同目标定时器回调之前 58 µs，软件 arm
存在。该回调晚于本次生产入口。原诊断的 arm 与 dispatch 时间关联完整性
均未满足，原诊断 FAIL 保留。本轮到此结束。

高发送过窗在这两轮均出现在 G／客户端。双端第二段源相位均为 1625 µs，
启动时计算的收集余量为 727～733 µs。按两个第二段的完整源作业人口，
生成完成到 Host 服务边界的均值，G301/G305 为 796/940 µs，
T305/T301 为 526/405 µs；同一区间至少 1000 µs 的作业为
G301 124/300、G305 169/300、T305 68/304、T301 36/301。
该边界对 Host 领取路径使用实际领取，对 relay 提交路径使用相应 Host
入口，两类工作在总人口中的比例不同。它限定排查区间，尚不能把差异归为
同一种调度等待。11 月 25 日交叉应用角色的实板结果同样将问题指向
客户端职责或相位及环境，见本文相应节。本轮把物理板差异与既有 G／客户端
组合分开观测，应用角色和无线角色仍绑定。

T301 的第二代 ticket 319 还在输入检查／恢复段跨窗，选择完成剩 333 µs，
到 native 入口超 750 µs。IRQ47 墙钟 601 µs，即便仅从实际间隔扣除它，
仍超过原预算 149 µs。此例和首轮 T305 两例均保留。有限票号样本不能用于
对全量过窗逐帧归因，也没有 RF 或校准跨端数字消费时延。其余安全恢复、
普通 SLE 完整回归、持续交付和长测按原门槛继续验收。

证据目录 `artifacts/ws63-audio/sle-only-boot-v2-pcm-role-swap-20261205/`，
243 项索引逐项核对，SHA-256
`c9cf4e7302f9ea56fab05e16e5d4b99ce9482959b0689c929412aa77991a702f`。
只读对照工具 `96e4071e3` 的 1906 项工具测试通过，两轮独立对照结果在
`artifacts/ws63-audio/sle-only-boot-v2-role-contrast-20261205/comparison.json`，
SHA-256 `c8997916a63622f67d06bf01b7a623d38aae5289b7c1bf1bb8cd7a306adc6421`。

```sh
b=artifacts/ws63-audio/sle-only-boot-v2-pcm-hardware-20261205
a=artifacts/ws63-audio/sle-only-boot-v2-pcm-role-swap-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-sle-only-role-swap-accounting.json --round 2
python3 tools/ws63_audio/pcm_role_contrast.py "$b" "$a" /tmp/ws63-sle-only-role-contrast.json
```

### Core TX 交接使用一次新鲜时钟

从换角轮的阶段计数继续检查 TX 交接。两板总体过窗主要发生在适配器，
其中一部分已经在完成 SDU 领取前越界。选定两份旧 ELF 的 `tx_poll`
在同一 TX 槽锁内有两个到 `now` 的入口，共用内部跳板。中间只检查 core
状态、故障和期限，随后用第二个读数记录派发并向后端借出该槽。

Core 现用一次新的交接时刻同时检查期限并记录派发。每个排队槽独立取样，
回调或此前槽的处理用时已包含在其取样时刻。已知 STOP 或故障仍优先取消，
在期限到达时退休仍未借出的公开槽并归还 credit。统计、实际派发和可选
观察器使用同一时刻。适配器及原生提交后的新鲜时钟、收集窗口、计数、
安全与资源门槛继续执行。该改动减少活跃交接的一次时钟读取，并未增加
新的排队步骤。它不能解释已在此前发生的过窗。

实际 C 测试覆盖完整 poll 与 TX-only poll，在交接读数上注入
deadline−1、deadline、deadline+1。核对调用后端、派发时间戳、已取消
回调和 credit，同时保留另一未退休的 native 借用。含派发钩子的
TX-only 夹具确认前者恰好记录同票同代的交接时刻，已知过期不产生派发。
1722 项 ASan／UBSan 主机测试通过，`ASAN_OPTIONS=detect_leaks=0`。
日志在 `artifacts/ws63-audio/core-single-dispatch-clock-software-20261205/`。
两个签名 SDK 的实际指令减量与交付效果待独立验证。

```sh
CCACHE_DIR=/tmp/ws63-collect-opening-ccache cmake --build /tmp/ws63-preclaim-trace-build --parallel 10
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build --parallel 8 --output-on-failure
```

`8ff92b1d0` 的两份签名 SDK 通过。两份实际 ELF 中，`tx_poll` 进入
时钟函数的逻辑调用点从两个变为一个，派发观察器仍为一个调用点。
厂商 Host／Controller 的有序库成员、启动任务政策及 IRQ 注册槽保持。
构建及本轮证明的源快照见
`artifacts/ws63-audio/core-single-dispatch-clock-frozen-20261205/`。
索引 2432 项均匹配，SHA-256
`d741177b319a27b8a19224bca83cc92673443927fc9781e41fa6350748816a89`。

`tools/ws63_audio/configs/pcm-core-single-dispatch-clock.json` 固定一轮
G305/T301，复用已退场验证的同角色镜像作为对照。两端各两段名义 3 秒源，
40 秒 UART 观测，零重试。应用写入范围 `[0x230000,0x3e0000)`，使用
230400 baud。入场重新确认原装机资源和 CPU。上一轮 T301 的两项定时
关联完整性失败原样保留，本轮独立执行原有质量、诊断和资源判据。

### Core 单时钟候选实板对照

按 `ee1f6e8b` 完成一轮 G305/T301，零重试。两端各两段实际源首末生成
跨度 2.989905～3.030250 秒。40 秒是 UART 观察窗口。原质量判据仍为
**FAIL**，两端均记录到周期链路拒绝。实际首事件图、正常 STOP、保留通道的
再次 START 和最终 RELEASE 均有记录。

| 同角色比较 | 前轮 G305／T301 | 单时钟 G305／T301 |
| --- | ---: | ---: |
| 本端公开提交接受 | 600／604 | 600／607 |
| 本端正式接收并消费 | 471／330 | 434／420 |
| 本端发送过窗 | 267／107 | 174／136 |
| 本端接收补零 | 124／265 | 163／178 |
| 本端接收 Host 迟到拒绝 | 6／2 | 11／2 |

双向共 854 帧正式交付并消费（273,280 B）、310 次发送过窗、341 次补零。
另有两次发送适配器在选择阶段返回 BUSY，分别位于两端第一段，现有数据
不足以逐帧归因。895 帧 TX 安全退休，空口状态为 UNCONFIRMED。13 帧
STOP 尾部均消费。16 份回调留存 CRC 独立复算一致，固件记录的内容错误、
重复及 ISR 应用回调均为零。两端应用、实际运行代码、分发表、任务与
credit 复核通过。原生和公开资源退休，两板保留候选且 CPU 运行。

第二段 G305 的 Core 入口至 TX drain 返回平均墙钟 1691→1586 µs，
T301 为 2016→1882 µs。同段 G305 从准备完成到 Host 服务边界的均值
也从 940 到 637 µs，该阶段早于本次改动位置。有限同角色短测不能将
两个方向的交付变化或这些墙钟差额直接归因于减少一次时钟调用。

G305 第二代 ticket 303 在适配器领取完成后还有 211 µs 收集余量，
1130 µs 后取得 Host 时钟观测结果时已超窗 919 µs。该区间内，记录
最大的 IRQ47 区间 575 µs 和可关联的 BT 任务区间 141 µs。除此之外
仍有墙钟等待，当前采样无法拆出实际锁存和排队各占多少。两端也分别
保留一条选择后到原生入口跨窗的 IRQ47 记录。T301 ticket 306 的同目标
定时器回调再次晚于生产入口，本轮晚 39 µs。原诊断两项关联完整性仍为
FAIL。本批止于本轮。

两轮原始控制结果可独立重放。1906 项工具测试通过。签名候选的 SDK 索引
和原固件、接收回调校验、收发账目与原始失败均封存。实板证据目录
`artifacts/ws63-audio/core-single-dispatch-clock-hardware-20261205/`，
索引 245 项一致，SHA-256
`432ceb7e4fb153c7c14e4a1198d03b09f7c72a66b52df736b264c29143fc1f8e`。
持续交付率、角色交换的候选验证、校准时延、RF、恢复与长测仍待验收。

```sh
a=artifacts/ws63-audio/core-single-dispatch-clock-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-single-clock-accounting.json --round 2
PYTHONPATH=tools/ws63_audio python3 "$a/publication-clock-driver.py" "$a" /tmp/ws63-single-clock-publication.json
```

### G 侧无线时刻反投影

原生 Host 时钟在 IRQ 锁内调用 `audio_radio_unproject()`。参考通过代次、
年龄、字段和角色检查后，G 侧的两组粗时钟相同，细相位为零。新路径在通过
原有 ±1 秒距离检查后直接返回输入时刻。T 侧继续计算有符号细相位和借位。
锁存、样本新鲜度、准入、r1、缓存及 credit 策略沿用单时钟候选配置。

主机 ASan／UBSan 1722 项通过。新增 G 边界用例覆盖两端 30 bit 回绕、全部
125 种细相位、±1 秒端点、无效参考、旧代次和失败时输出未写入。既有差分模型
仍与历史算法比较。原始日志在 `artifacts/ws63-audio/g-identity-software-20261205/`。

`e1f43f2e5` 的 ELF 中，按角色分支带来的参数栈读写和函数内部调用抵消了
G 侧简化，原候选保留作为编译证据。后续实现把借位后的距离放在 30 bit
环上，以负端点为起点检查单个无符号闭区间，两个角色共用该路径。负端
允许正细相位，正端仅允许细相位为零。输入及参考校验保持在写出之前。
该版主机 ASan／UBSan 1722 项通过，日志在
`artifacts/ws63-audio/radio-inverse-distance-software-20261205/`。

`dcdfcc508` 的两份签名 SDK 构建和 1906 项工具测试通过。每个 ELF 的原生
Host 时钟仍在 IRQ 锁内调用 `audio_radio_unproject()`。排除相同的参考检查
子程序，所审有效路径从 40／43 条降至 36／38 条（闭区间上端从 41／44
条降至 37／39 条）。这是链接指令路径统计，执行时间仍待实测。记录及完整
签名哈希位于 `artifacts/ws63-audio/radio-inverse-distance-frozen-20261205/`。

`tools/ws63_audio/configs/pcm-radio-inverse-distance.json` 固定一次 G305/T301
短测，与单时钟候选同角色、同周期和安全配置。每端两段名义 3 秒源，UART
观察窗 40 秒。使用应用写入区间 `[0x230000,0x3e0000)` 及 230400 baud，
在核对旧应用、UART 独占及资源安静后直接烧写。运行后检查内容、消费、
STOP／START／RELEASE、credit 和装机应用。零自动重试，沿用原质量和诊断判据。

#### 无符号距离候选实板结果

按 `a4b424a2` 完成 G305/T301 一轮直接烧写和加密 320B／10ms PCM。两端各有
两段实际源，首末生成跨度 2.989930～3.030076 秒。两板应用完整回读与签名
固件及擦除尾部逐字节一致，保留候选运行。首事件信道图检查通过，STOP 后
复用通道 START，最终 RELEASE，资源及 credit 完整退休。13 帧 STOP 尾部
全部消费。原质量判据保持 **FAIL**。

| 本端指标 | 单时钟 G305／T301 | 无符号距离 G305／T301 |
| --- | ---: | ---: |
| 正式接收并消费 | 434／420 | 372／440 |
| 发送过窗 | 174／136 | 146／174 |
| 接收补零 | 163／178 | 224／159 |
| 公共 RX 的 Host 迟到拒绝 | 11／2 | 35／3 |

公开提交接受 1207 帧。886 帧安全退休且空口状态为 UNCONFIRMED，320 帧
发送过窗，另有 1 次 STALE。正式交付并消费 812 帧（259,840 B），补零
383 次。固件记录的内容错误、重复和 ISR 应用回调均为零。独立复算的
16 份回调 PCM 校验值全部一致。补零逐帧根因和原生 RX 缺口仍待闭合。

T301 第二代 ticket 304 在选择完成时距截止点 1422 µs，2046 µs 后才进入
原生发布，已过窗 624 µs。期间可关联到 BT 任务 6 的 441 µs 区间和 IRQ47
的 551 µs 区间。IRQ47 跨过该截止点，现有记录只覆盖部分墙钟。该端同段
在完整 SDU 领取时已过窗的计数从 44 升至 69。有限同配置对照表明在换算
之前及选择之后都还有过窗，无法把总体变化归因于少执行几条指令。

T301 的 `source_arm_complete` 和 `source_dispatch_complete` 继续失败。
本轮 ticket 306 留存定时器目标为 9662636 µs，PCM 生产目标为 9664682 µs。
原观察器分类为 `OTHER_DEADLINE`，同目标 IRQ/生产者关联保持 UNKNOWN。
这与上一轮同目标回调晚于生产入口的样本分开记录。

原观察器重放与原判据一致。签名 SDK 证据索引核验 2339 项，SHA-256
`97e4d965f49b70f2530c091e6585a1d319520d79c5d442a6b5bc5cf9f6d4416f`。
实板证据索引核验 245 项，SHA-256
`52117f7a696e8f7a8d92a71410c206b05bef7a50d37be54e3baf599341eaf1a8`。
本轮止于原定一轮。没有新增 RF/CRC 解码或逐包关联。角色交换、校准时延、
安全恢复、普通 SLE 回归及长测继续按原门槛验收。

```sh
a=artifacts/ws63-audio/radio-inverse-distance-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-inverse-accounting.json --round 2
PYTHONPATH=tools/ws63_audio python3 "$a/publication-clock-driver.py" "$a" /tmp/ws63-inverse-publication.json
```

### 接收入口拆分共享唤醒

接收入口只为已经持有的重组数据装载绝对交付目标。原实现遇到 Host 和源
共用一次定时器唤醒时，拒绝提前装载新到接收帧的目标，留待常规选择器。
已有两板记录证明晚装载和后续派发迟到均发生过。旧 UART 只统计成功装载，
无法确认其中有多少次是共享唤醒阻挡。此前两条原失败判据均保留。

Host 定时器现在随当前 arm 记录它是否也承接源唤醒。当收到更早的交付目标时，
先在既有独立源租约保持原绝对源时刻，再替换 Host arm。已有更早 Host arm
继续覆盖。源租约正承接另一个时刻，或原源目标距当前不足既有的 50 µs
最小编程间隔时，保留原 arm 并交由常规选择器处理。启动、停止、周期推进及
预置路径都维护同一所有权标记。定时器故障仍停用唤醒入口并等待安全取消。
接收入口仍仅处理已持有的帧。任务上下文、协议时刻、2 ms 容差、源周期、
数据格式和 credit 保持既有契约。

退场记录 `DEADLINE_RX_ENTRY` 增加 `splits`，仅统计两路成功完成的覆盖拆分。
IRQ 不增加写入或回调工作。软件使用实际 C 定时器所有者和两槽替身验证
普通、周期推进和预置共享、次序、临近与已到期目标、旧回调、代次、
部分失败及资源退场。1722 项主机 ASan／UBSan 用例通过。原始日志在
`artifacts/ws63-audio/shared-source-wake-software-20261205/`。实际 ROM timer1
装载、Host 响应及 PCM 交付改善尚待实板核对。

首版实际 ELF 中，编译器在 TCXO 调用后重新读取租约状态，保留了通用替换
分支的 `uapi_timer_stop()`。在保持原 Host arm 的拆分入口明确限定为只启动
空闲源租约。原两份 SDK 供对照，候选链接需证实该入口没有停止、创建或通知
调用后才进入实板。

`167784224` 的两份签名 SDK 完成校验。最终 ELF 的接力入口只启动已有源
定时器，未调用停止、创建、通知或媒体。两个 timer1 回调仍只走原观察和
唤醒路径。定时器和组件源快照、FWPKG、完整签名哈希及链接证据位于
`artifacts/ws63-audio/shared-source-wake-frozen-20261205/`。最终生产代码的
1722 项 ASan／UBSan 复测及 1906 项工具测试均通过。

`tools/ws63_audio/configs/pcm-shared-source-wake.json` 固定一轮 G305/T301。
复用前一轮完整应用及资源回读的板对，在同一 320B／10ms 加密配置下直接
烧写 `[0x230000,0x3e0000)`，每端两段名义 3 秒源、40 秒 UART 观察。
新计数用于核对实机是否出现拆分。原质量、回调、同票时钟和退休检查继续
独立判定，零自动重试。

#### 共享唤醒候选的两板结果

`55e11a8b` 固定轮次执行完毕。每板两段源的实际首末生成跨度为
2.989834～3.030159 秒。两板正常 STOP、保留通道再次 START、最终 RELEASE，
11 帧 DRAIN 尾帧均消费。资源静止且 credit 各恢复至 2，CPU 运行。两板
应用回读与签名及擦除尾部逐字节一致，保留候选固件。原质量判据继续 **FAIL**。

| 本端指标 | 无符号距离 G305／T301 | 共享唤醒候选 G305／T301 |
| --- | ---: | ---: |
| 正式接收并消费 | 372／440 | 435／358 |
| 发送过窗 | 146／174 | 201／142 |
| 补零 | 224／159 | 160／238 |
| Host 迟到拒绝 | 35／3 | 7／32 |
| RX 入口提前 arm | 30／151 | 65／67 |
| 实机共享拆分 | 无独立计数 | 0／0 |

1206 帧生成、1205 帧公开接受，其中 862 帧安全退休且空口为 UNCONFIRMED，
343 帧本机发送过窗。793 帧正式交付并消费（253,760 B），398 次补零。16 份
留存正式回调 CRC 独立复算一致，内容错误、重复、ISR 应用回调计数均为零。
两块板都继续执行原有的提前 arm。新增拆分路径在本轮未触发，不能据此验证
真实 timer1 接力或归因整体交付变化。没有追加轮次。

T301 第一代 index 153 的一次公开提交因 `AUDIO_E_NO_CREDIT` 拒绝；退场保留
当时观察到的 2 个占用槽和 0 credit。按 `SOURCE_ALIGNMENT` 与 `CYCLE` 同代
交叉核对，该帧名义源时刻为 8133439 µs，实际生成晚 369 µs。原读者将这一
代拒绝错配到第二代的末次 `SOURCE_ORIGIN`，所以原拒绝证据门失败。真实拒绝
单独计数，未把它归为原生发布或空口失败，credit 暂未回收的路径仍未知。
另一次生产索引跳过独立计数。该第一代 302 个源作业中有 1 个未进入完整
核心下交，原同票 dispatch／preclaim 证据门继续失败。原观察器与原质量
结果均照原始输出重放，独立对账不替换判据。

SDK 证据索引 2341 项，SHA-256
`7451d1fad3df1167acd531c7ceca3e793ba92f5b9653de323197463c090042f9`。
前一版、候选、装机读回、UART 和独立复算均保留。实板索引 245 项全部一致，
SHA-256 `39d9c6a146c88b90556d6d81f4a43182bf44db754657c773f192567b17658f3a`。
本轮 RF 解码、空口同包和校准时延测量均为 0。角色交换、持续交付、恢复、
安全、普通 SLE 和长测仍按 M0～M5 原要求推进。

```sh
a=artifacts/ws63-audio/shared-source-wake-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$a" /tmp/ws63-shared-wake-accounting.json --round 2
```

### 共用定时器到点后推进源节拍

上一轮 G305/T301 的 371 次发送过期可由两端 `CYCLE_TX_REJECT` 的两段记录对账。
135 次在领取完整 SDU 时已过窗，138 次在其后的时钟观察时过窗，另有 66 次选择过期
和 32 次发布过期。分项是阶段归因。T301 第二代 ticket302 的已记录 IRQ47
区间覆盖截止点；没有证据把全部过期归于同一 IRQ 或函数。共用投影的历史对照已撤回。

现有 Host 定时器可以通过 `carries_source` 同时持有一个源目标，独立源定时器
也可能保留未来目标。原回调只有高位 token 的独立源定时器能登记已到点的源目标
并交给已在执行的工作项准备。共用 arm 实际到点后，原源节拍仍可能把这一目标
按最短 50µs 再 arm。主机测试在旧 C 路径复现该重复装定。

匹配当前 arm 的回调现在消费所持共用标记。到达原绝对目标时，共用 wake 参与
同一源节拍推进。已有 Host 工作项可以通过同一个准备槽处理该源目标。回调早到、
旧 token、Host 专用目标和停止后的旧回调均没有源准备资格。定时器回调保留
自己的 token、记录和一次工作通知。PCM 生成、提交、抢占后的状态检查及正式回调仍
在任务上下文。原完整 SDU 领取、安全校验、收集与播放期限继续执行。
`DEADLINE_SHARED_SOURCE` 在退休后给出实际成熟的共用 Host arm 数，独立定时器
统计与原 UART 判据继续使用原格式。

ASan／UBSan 1734 项主机测试及 1906 项工具测试通过。实际 C 夹具覆盖
共用到点向下一绝对周期推进、普通 Host wake、早到与旧
token、STOP 及已执行 Host 工作项中的准备与一次提交。内核、定时器和无线事件
由夹具提供。原始日志位于
`artifacts/ws63-audio/shared-source-fire-software-20261205/`。该修复只关闭
共用 wake 的确定性错误，上一轮 371 次过期的根因和实板性能仍需独立验证。

#### G301／T305 实板换角回归

源码 `41810c9d`、固定配置 `92f59ef4`。两份签名 SDK 及实际回调链接检查通过。
以原 G305／T301 装机身份检查静止后，只写两板 `[0x230000,0x3e0000)` 应用分区。
换角后通过 LLCP／READY 确认真实 G301／T305。共执行一轮，零重试，加密双向
320B／10ms。每端两段名义 3 秒，首末生成跨度 2.990012～3.040256 秒。
40 秒为 UART 观察窗口。

| 本端角色与板号 | 公开接受 | 本端正式回调且消费 | 本端补零 | 本端发送过期 | 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: |
| G301 | 600 | 374 | 222 | 230 | 370 |
| T305 | 606 | 364 | 233 | 200 | 406 |

内容错误、重复交付、ISR 应用回调及公开拒绝为零，另有 1 个源序号跳过。
16 条留存 PCM CRC 独立复算一致，14 帧正常 STOP 尾帧全部消费，
公开 RX 的 Host 迟到拒绝为 6。独立逐票分析可关联 8 条第二代前缀。
原生命周期诊断通过，原质量判据仍为 FAIL。共用定时器成熟触发 0／0，Host 定时器有效回调
1361／941，本轮没有覆盖共用分支。与上一轮同时变更固件及物理角色，不能由合计差
推断该修复的性能收益。

430 次发送侧过期分为领取时已迟 221、取钟完成后越界 119、其它选择过期 51 和
发布过期 39。G301 第二代 ticket303 在本板 6466727µs 收集截止点前进入安全检查，
返回已过截止。对应墙钟 791µs，IRQ47 已记录区间 6466615～6467153µs 覆盖截止点，
之后还有已记录的任务切换。本例不足以把完整区间算成安全检查 CPU 开销。
保留正常鉴权及窗口检查，继续核查源完成至 Host 领取、取钟占用和截止前发布余量。

原始 UART、固件身份与证据索引位于
`artifacts/ws63-audio/shared-source-fire-hardware-20261205/`。
`collection-stages.json` 保存阶段对账，`distribution.json` 保存同票时间链，
`source-owner-accounting-02.json` 保存正式交付、STOP 与退休计数，
`independent-readback.json` 保存两板各 1,769,472 字节的逐字节校验。
STOP 后同通道再次 START，最终 RELEASE；跟踪的资源静止，credit 回 2，
CPU 恢复运行，候选留板。此轮未执行 RF 或跨端时延测量。

主机、构建和实板索引分别核对 22、2361、242 项，质量失败及此前失败均保留。

```sh
b=artifacts/ws63-audio/shared-source-fire-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-shared-fire-accounting.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-shared-source-fire-g301-20261205 \
  --budget-partition --preclaim --replay-current --output /tmp/ws63-shared-fire-distribution.json
```

### 复用已安装 OPEN 的 BODY 发送几何

换角轮的 430 次发送过期中，221 次发生在领取完整 SDU 时。检查安全检查结束至
领取前的实际发送代码，`body_submit` 会重算 OPEN 已用于原生 TX 最大长度准入的
单片 BODY 几何。该计算的位置可以确定，实板样本尚不足以确定其 CPU 时间或它在
过窗中占多少。

在原生 TX 成功打开并暂停后，由原 Host 通道保存当前 OPEN 的发送几何与安装
epoch，共 8 字节字段。每帧仍核对当前方向的 SDU、PDU、周期、新包数和 flush
约束，然后按当前 epoch 使用安装时的几何。STOP／START 保留同通道几何，最终
安全关闭清除 epoch。纯相位更新仍使用实际时间线；几何缓存不保存时钟、参考、
安全状态或资源快照。正式领取点、链路检查、当前时钟、收集窗、发布和资源借用沿用
原路径。该路径仍使用 320B／10ms；640B 及其正式重配置按原目标继续验证。

两角色实际 service C 用例从 OPEN 进入，覆盖错误 epoch、协商 PDU 变更、拒绝后
资源静止、正式送收、STOP／START 和 RELEASE。时钟、控制器与底层借用由夹具提供。
全量 1734 项 ASan／UBSan 主机测试及 1906 项工具测试通过，日志位于
`artifacts/ws63-audio/body-open-shape-software-20261205/`。

#### G301／T305 同角色签名镜像对照

源码 `1e08bcb3`、固定配置 `6c811679`。两份 SDK 均链接到现有的定时 BODY 发布链；
旧 ELF 的 `body_submit → body_extent` 调用消失，`work_open` 仍通往原 `audio_iob_periodic_extent_get`
和原生打开／暂停。所选 `body_submit` 和 `work_open` 入口栈为 128 B 和 144 B，与基线相同。
模型测试和链接指令分别说明所有权与调用变化，完整栈峰值由实测另行验收。

一轮加密双向 320B／10ms，同物理角色 G301／T305。两端各有两段名义 3 秒，实测
首末生成跨度 2.989880～3.030068 秒。40 秒为 UART 观察窗口，零重试。

| 本端角色 | 公开接受 | 本端正式交付并消费 | 本端补零 | 本端发送过期 | 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: |
| G301 | 600 | 473 | 126 | 166 | 434 |
| T305 | 606 | 403 | 193 | 93 | 513 |

与前一同角色轮相比，正式交付并消费 738→876，补零 455→319，发送过期 430→259。
当前轮 259 次可分为领取已迟 143、取钟结束越界 75、其它选择过期 22、发布过期 19。
公开 RX 的 Host 迟到拒绝由 6 次变为 35 次。内容错误、重复、ISR 应用回调及公开 TX
提交拒绝均为 0。16 份正式回调留存 CRC 独立复算一致，15 个 STOP 尾帧全部消费。
两轮的原质量判据均为 FAIL。一轮同角色结果不足以将交付变化全部归因于几何复用。

每轮两端各 4 个末代同票号样本。安全检查结束至进入更新选择的本地墙钟，
基线 63～73µs，候选 27～36µs。该区间包含 BODY 几何的原计算位置，仍可能包含抢占；
每帧的前置等待及全部过期仍未逐票测得。两板候选前缀均在收集截止前领取。

两板正常 STOP、复用通道再次 START 并最终 RELEASE。跟踪资源静止，credit 回 2，
CPU 均恢复运行。两板整应用及擦除尾部各 1,769,472 字节读回一致，保留候选。
原独立生命周期与退场诊断通过，继续沿用原质量门槛。

原始证据在 `artifacts/ws63-audio/body-open-shape-hardware-20261205/`。
`claim-frontier-comparison.json` 含两轮阶段分账及逐票墙钟。
`source-owner-accounting-02.json`、`independent-readback.json` 分别为应用／资源及镜像复核。
实板证据索引 244 项逐项核验；主机索引 18 项，签名 SDK 索引 2352 项。
本轮仅覆盖相同角色的一次对照，校准时延、RF、640B／20ms 重配置及长测继续验收。

```sh
b=artifacts/ws63-audio/body-open-shape-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-body-open-shape-accounting.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-body-open-shape-g301-20261205 \
  --budget-partition --preclaim --replay-current --output /tmp/ws63-body-open-shape-distribution.json
```

#### 同一签名镜像换角至 G305／T301

冻结提交 `120804aa`，源码仍为 `1e08bcb3`。将前轮相同的 node1-G 与 node2-T 签名镜像
换到对面物理板。320B／10ms、加密 BODY、60ms 缓存、协议 r1、工程 2ms 门槛、
credit2 和固定无线参数保持前轮配置。两个端各两段名义 3 秒，实测首末生成跨度
2.989925～3.019980 秒。40 秒为 UART 观察窗口。执行固定一轮，零重试。

| 本端 | 公开 TX 接受 | 本端正式交付并消费 | 本端补零 | 本端发送过期 | 本端 RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 439 | 158 | 132 | 52 | 468 |
| T301 | 605 | 423 | 175 | 84 | 43 | 521 |

原周期链路质量仍为 FAIL。两端累计消费 862 帧有效 PCM，333 次补零。
216 次本地发送过期分为入口已迟 114、取钟结束越界 65、其它选窗过期 19、发布过期 18。
前轮 G301／T305 分别记录 65／10 次取钟结束越界，换角后 G305／T301 为 55／10。
因此进一步核查 G 路径的收件后时钟区间，同时保留两个角色共有的入口已迟及 RX Host 迟到问题。
这个对照绑定了应用 client 与 G、server 与 T，各映射仅一个短样本，区分无线角色、应用角色及
物理板差异仍需更充分证据。

末代每端 4 个同票样本，在本地计划生成时刻至原收集截止点之间有 3.733～3.833ms，
完整 SDU 收件用去 1.877～2.191ms。G 的 4 个正常发布样本余量 985～1113µs，
T 的 3 个正常发布样本余量 183～369µs；T 另一个样本已选好目标，随后未能按时发布。
完整 SDU 收件前的秒表与选窗后的发布余量分别追踪。TX drain return 包含失败
及其后续处理，不能当作成功发布时刻。两种映射的每段实测 Host 完整工作均值为
4.668～5.149ms，超过声明的 3ms 实验预算；两次末代共 1207 个 Host 工作均超出该声明。
整个回调尾与 TX 截止前工作须分别预算，不能用均值或这 16 个同票样本作为运行上界。

T301 第 2 代 ticket303 提供了明确的本地丢弃边界。当次收件距离截止还有 1600µs，
选窗完成时剩 434µs，正式进入原生发布时已晚 477µs。所记录的 IRQ47 最大区间跨过当次截止。
同轮 T301 的已发布 ticket304/305 在取钟之后到选窗完成分别经过 901/864µs，
而同角色本次成功样本的原生时钟事务括号只覆盖 16～22µs。短括号不能代表完整取钟
路径，跨截止的 IRQ 记录也不足以把全部过窗归给同一处理程序。

此轮原 51 项诊断检查均通过。两端 STOP 后在原通道再次 START，最终 RELEASE，
15 个已交付 STOP 尾帧均消费，无尾帧取消或过期。内容错误、重复、ISR 应用回调和
公开提交拒绝均为 0。保留的 16 个正式回调 PCM CRC 通过独立斜坡数据重算。
RX Host 迟到拒绝合计 95，前轮为 35。TX 退休 989 帧保持 UNCONFIRMED，credit 各回 2。
两板资源静止且 CPU 运行，分别逐字节核对 1,769,472 字节应用及擦除尾部，反向映射
留在板上。当前轮仅验证此签名诊断固件的短时行为。RF 有效捕获及同包关联均为 0，
校准时延、安全恢复、640B／20ms、第三方互通和长测仍待覆盖。M0～M5 继续验收。

对账工具 `8e5e732e` 读取冻结文件内实际声明的轮次，并校验运行收据的行身份。
原两行计划的指定轮报告逐字节复现，单行计划正常完成对账，59 项针对性工具测试通过。
构建身份沿用前一节的两份 SDK，本轮复核签名文件与实板回读。原始日志、FLASH 回读、
`role-comparison.json`、`distribution.json` 和 `source-owner-accounting-01.json` 在
`artifacts/ws63-audio/body-open-shape-role-exchange-20261205/`。索引 242／242 项通过，
SHA-256 `7b0088f8d1ec4fe896fdcd133601425a8804762c1ad8ad2f92fbf00d1f5ffb99`。

```sh
b=artifacts/ws63-audio/body-open-shape-role-exchange-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-body-role-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-body-open-shape-g305-20261205 \
  --budget-partition --preclaim --replay-current --output /tmp/ws63-body-role-distribution.json
```

### 定时 BODY 准入复用编解码器视图

前两轮保留的 7 条 `CLOCK_WORK_AFTER_LOAD_CUTOFF` 记录按代次、票号及拒绝
槽位关联本地收件和取钟对，截止均落在取钟对之前。收件结束到取钟开始为
877～1013 µs，取钟对为 7～19 µs。5 条带调度计量记录中，有 4 条到原 TX
计量起点已晚 511～636 µs。另一条的 IRQ47 最大区间跨过截止。
这些是有限的同票本地时间，覆盖领取、准入、调度及驱动执行的不同边界。

在 `ws63_service_timing_submit_periodic` 中，原编解码器已经验证视图仅含一片，
容量等于完整业务 SDU。随后通用周期预算会重新求片形、周期计数和时长。
`f592b4f8` 复用视图容量，沿同一周期字段校验检查单 SDU／单 PDU、BN1、FT1。
普通周期预算、时钟获取、收集窗分配、跨轴验证、截止检查和安全发布沿用原入口。
短实际长度仍使用配置容量核对，错误顺序通过双方向回归覆盖。此改动不新增
运行时协议模式、时钟查询、缓冲、重试或数据复制。

主机 ASan／UBSan 1734 项、工具 1908 项通过。RV32 明文及加密各 12 项，
执行实际组合的原厂 TXPD／计数器指令。24 项除命令中的路径外与原组合记录
逐字段相同。罗列的主机和模拟范围不代表空口格式、射频时延或完整资源验收。
原始证据在 `artifacts/ws63-audio/body-single-view-software-20261205/` 和
`artifacts/ws63-audio/body-single-view-timed-rv32-20261205-r2/`。
软件索引 9／9 通过，SHA-256
`92d8f006979a95c1a16f7daf84efdaea5c15a86111a80d8972c481945ab40105`。

冻结 `56114714` 的两份签名 SDK 均通过。两端实际定时桥接入口栈从 208 B
降至 176 B。新单片准入函数为无调用叶子函数，原通用预算入口另用 64 B。
已检查视图构造、新准入、定时发布、原生组号、取钟与两种选窗调用。Host 和
Controller 有序档案成员与基线一致。该静态范围只覆盖选择的调用和入口栈。
签名 SHA-256 分别为
`229eb261694e96cbc1d47edd0db083252748081b74c627e46b4156b73bbae77c` 和
`69e42d0bfe616c683c5f37bf8f34ee70b1b31ef837b5f9b0ab7effdff2eaaa0a`。
完整构建命令在 `artifacts/ws63-audio/body-single-view-sdk-20261205/processes.json`。
SDK 索引 2377／2377 通过，SHA-256
`22947d6674603b4b084411049b15ebf8533a44eb321dabe4d6d5d81d6811275c`。

实板冻结为同角色 G305／T301 一轮加密 320B／10ms，双端各两段名义 3 秒，
40 秒 UART 观察。条件沿用前轮，应用区 `[0x230000,0x3e0000)`，零重试。

两端各完成两段源，实际首末生成跨度 2.989919～3.049919 s。原周期链路判据
继续 FAIL，同一分析器重放与原结果一致。以下均为该板本地计数。

| 本端 | 公开 TX 接受 | 本端有效交付并消费 | 补零 | TX 本地过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 448 | 149 | 203 | 21 | 397 |
| T301 | 609 | 387 | 212 | 126 | 1 | 483 |

相同物理映射下，有效交付并消费 862→835，本地发送过窗 216→329，RX Host
迟到拒绝 95→22。329 次发送过窗中，166 次领取已迟、86 次截至取钟后观测
已迟、32 次其它选窗过期、45 次发布过期。接收样本量也随供给变化。暂不能从
这一次对照量化代码修改对整体质量的净影响。

两端原先保留 7 个成功票，候选保留 8 个。各自完整 SDU 领取到取钟对开始的
本地墙钟，G305 为 228～241→204～211 µs，T301 为 240～252→213～235 µs。
区间内含准入和调度，未排除抢占。候选 G305 第 2 代 ticket305 的收件尚有
176 µs 余量，825 µs 后才进入原 TX 调度计量，927 µs 后才到取钟对开始。
同票取钟跨度为 13 µs。后段计量 IRQ 和任务切换均为零，截止落在计量起点
之前。本轮确认精简了正常样本路径，过窗样本的未覆盖等待仍需在收件与原
TX 计量交接之间核查。该边界应独立于取钟本身和选窗、发布处理。

两板通过原诊断门禁。STOP 后在同一通道再次 START，最终 RELEASE，12 个已
正式交付的 STOP 尾帧全部消费。内容错误、重复、公开提交拒绝及 ISR 应用回调均
为零。16 个正式回调 PCM CRC 独立重算一致。880 次 TX 安全退休状态为 UNCONFIRMED。
credit 各回 2，资源静止，CPU 运行；每板应用及尾部共 1,769,472 字节逐字节
回读一致，保留候选。该轮 RF 及唯一同包关联均为 0，校准时延、640B／20ms、恢复、
第三方与长测仍在完整 M0～M5 验收范围。

原始证据及 `body-admission-comparison.json`、`clock-pair-comparison.json` 位于
`artifacts/ws63-audio/body-single-view-hardware-20261205/`。索引 244／244 项通过，
SHA-256 `9925aa643dcf40b28801ee6758bc6fa7468aba78580659115afa71ab847b843d`。
保留原 FAIL、完整取钟间隔和所有同票缺口。

```sh
b=artifacts/ws63-audio/body-single-view-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-body-single-view-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-body-single-view-g305-20261205 \
  --budget-partition --preclaim --replay-current --output /tmp/ws63-body-single-view-distribution.json
python3 "$b/clock-pair-replay.py" /tmp/ws63-body-clock-pair-comparison.json \
  artifacts/ws63-audio/body-open-shape-role-exchange-20261205 "$b"
```

### 从完整 SDU 领取覆盖 BODY 准备

基线 `65a605d9` 中 G305 第 2 代 ticket305 在现有计量开始前就已过窗。
本版沿用同一个内核 IRQ／任务 collector，符合原固定采样条件时，在关闭
完整 SDU 收件括号的 IRQ 排除区内尝试开始计量。前序 preclaim 已持有时，
仍在原交接处拆分。外部 hook 所有权保留。桥接在准入失败提前退出时释放自己
开启的计量，正常进入 timing 后由原计量所有者结束。旧样本容量和生命周期保持。

在通过视图及 wire 准入、完成原生 BODY 输入准备后，给同一票补一个本地
`SERVICE_BODY_PREPARED` 时刻。记录沿原样本退休报告输出。解析器按原
代次／票号／槽位联结收件、准备、时钟观察、原截止、IRQ 和任务区间。
只有被计量覆盖的截止才能判最大区间是否跨过。整个区间的 IRQ 和任务
时间可能重叠，且只有最大区间拥有端点。记录不能证明纯 CPU 时间、物理
时延、空口成功或调度变化的因果关系。业务截止、credit、发送参数和收件定义
仍沿用原来的路径。

`f622d84d` 提交观察及复算，`2e5331e9` 处理 SDK GCC 的跳过初始化规则。
`4f858f34` 复用链接审计的局部尾调用展开，验证本次 SDK 的 4 个逻辑时间戳
及其分支。原直连 ELF 和新共享尾调用 ELF 均通过同一审计。保留第一次 GCC
拒绝的原始输出。最终主机 ASan／UBSan 1734 项通过，全套工具 1910 项通过，
局部尾调用审计修正后另跑 68 项。旧实板分布报告逐字节重放一致。
两个角色的合成早期 IRQ 用例确认，BODY 准备前的时间被同票计量捕获，
峰值 IRQ 区间跨越原截止，仍返回原超窗拒绝且未发布原生数据。
主机 allocator、native clock 及调度输入为夹具。

两份 R2 SDK 使用同一音频源码 `2e5331e9`。node2 开始构建时仓库已记录
仅修改离线审计器的 `4f858f34`，构建清单及封存记录分别保留真实提交号。
签名固件 SHA-256 为 node1
`07609147b0862047126a4143dcd2352a293fbaca9c2132adfbc5ec2a1fdb1003`，node2
`9f33be69cba67376da145a2471972c05936de3208f0ac23b280cdab4b6003021`。
软件索引 10／10，SHA-256
`6eaad155a9739601997f84c66d9b311e882ce1ce9ab72da2b582c975e3a20d5c`。
SDK 索引 2354／2354，SHA-256
`4fad016b1ec3e3fa0a524d97f1b16886675490708868057c7a84b0a1210a4ffd`。
构建命令保存在 `artifacts/ws63-audio/body-receipt-probe-sdk-20261205-r2/processes.json`。
固定配置 `e3100004` 指定 G305／T301 一轮加密双向 320B／10ms、每端两段名义 3 秒、
40 秒 UART 观察、应用区 `[0x230000,0x3e0000)` 及零重试。保持原业务截止和验收规则。

各端保留末代 4 个接受和 4 个拒绝样本，16／16 个 BODY 准备标记均能与原票
关联。样本领取到准备完成是 56～85 µs。原 preclaim 交接继续覆盖适用票，
新提前计量的样本在领取后 8～10 µs 开始 IRQ／任务计量。原质量回放逐字节一致；
以下时间取自各板本地计数，跨板时差不参与计算。

G305 第 2 代 ticket308 领取于 6526609 µs，原截止为 6526907 µs。
BODY 完成于 6526685 µs，尚余 222 µs。最大 IRQ47 区间为
6526783～6527312 µs，跨过原截止。该 IRQ 内的原生读钟括号为 2 µs。
已记录的最长离开本任务区间为 6527390～6527540 µs。
随后服务路径的 TCXO 取钟对为 6527658～6527669 µs，跨 11 µs；
取钟后观察于 6527686 µs，已晚 779 µs，未进入原生发布。
这次实际跨窗位于 BODY 完成后、服务取钟事务之前。G305 ticket306 和 T301
ticket310 是取钟观察尚在窗内、之后选窗过窗的独立样本。T301 ticket303 的
最大 IRQ47 同样跨截止，但已在截止前 288 µs 完成原生发布，故不能用 IRQ
跨截止单独推断发送丢弃。上轮 G305 ticket305 缺少前段计量，历史根因保持未知。
有限样本也无法给出 IRQ47 对整轮丢弃的占比或任何墙钟上界。

实板两端各完成两段，实际源首末生成跨度 2.989957～3.000472 s。

| 本端 | 公开 TX 接受 | 本端有效交付并消费 | 补零 | TX 本地过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 463 | 128 | 155 | 13 | 445 |
| T301 | 600 | 417 | 176 | 105 | 22 | 495 |

原质量 FAIL。260 次本地发送过窗分为收件已迟 149、取钟后观测已迟 52、其他
选窗过期 26、发布过期 33。两端共 1200 帧公开接受、880 帧正式交付并消费、
304 次补零和 35 次 RX Host 迟到拒绝。独立重算的 16 个回调 PCM CRC 均匹配。
内容错误、重复交付、ISR 应用回调及公开提交拒绝为零。一次源序号跳过独立
计数。有限的观测无法逐帧闭合所有原生缺口。同角色单轮计数变化保留在
`receipt-probe-comparison.json`，不足以量化观测改动的净效应。

诊断复核另有两个条目 FAIL，均来自 T301 第二代 ticket304 的同一次来源归因。
源生产入口为 9704297 µs，早于记录的 timer1 派发 9704325 µs 和回调
9704344 µs。源定时请求仍有记录，该派发不能解释这票生产入口。保留
`FIRED_AFTER_PRODUCER_ENTRY`、UNKNOWN 路径及原失败结果，本轮零重试。

两板 STOP 后在关联通道再次 START，最终 RELEASE。13 个已正式交付的 STOP
尾帧按本地策略消费，尾帧取消和过期各 0。940 次原生安全退休均为
UNCONFIRMED，credit 每端恢复为 2。两板资源静止、任务表和退休状态核对通过，
各逐字节回读 1,769,472 B 应用分区及擦除尾部，确认 CPU 运行并保留已烧写候选。
23121309 和 E310 本轮无操作，RF 解码及唯一关联均为 0。轮次仅覆盖 G305／T301，
候选反向映射、无线封装、校准时延、安全恢复、普通 SLE、长测及完整 M0～M5 仍待验收。

原始 UART、采集配置、资源、读回及重放放在
`artifacts/ws63-audio/body-receipt-probe-hardware-20261205/` 及
`artifacts/ws63-audio/control-body-receipt-probe-g305-20261205/`。
硬件索引 242／242 项通过，SHA-256
`a0e35f5f0d1857923be1d4f653506ac49715b19999440c9b90e273b84fc28d5e`。

```sh
b=artifacts/ws63-audio/body-receipt-probe-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-receipt-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-body-receipt-probe-g305-20261205 \
  --budget-partition --preclaim --body-preparation --replay-current \
  --output /tmp/ws63-receipt-distribution.json
```

### 单 SDU 收集窗共用轻量准入

`4e74f082` 在收集窗投影前复用周期参数准入。已选方向必须满足每组一个完整 SDU、
一个 PDU、BN1、FT1，且编码 PDU 容量可容纳 SDU。原先通用周期预算在该分支的
`collection_span_us` 为零，因此 `source_span_us` 等于已协商的 `reference_delay_us`。
现按同一周期字段检查后使用该值。旧／新轴交界的下一开启点也独立检查新轴。
保持原组号、有效参考、投影、精确截止、重配就绪状态及 Controller 发布前复核。
新入口只供旧单片定时路径，通用多片预算和应用提交接口继续独立运行。

本机 ASan／UBSan 1734 项、工具 1911 项通过。确定种子对比 `0e0adfe22` 的实际
C 与新入口，20 万组输入逐项运行五个公共入口。返回码、组／窗口字段、漂移裕度及
拒绝无副作用共 100 万次一致。覆盖两角色时间映射、两方向、30 位粗钟／39 位计数边界、
相邻候选、无效容量或周期、切换前后和新轴未就绪。用例和编译方法已留档。
明文与加密 RV32 共 24 项通过，与历史可比较字段一致。原厂构造器及计数器指令实际
执行，分配器、时钟、MIC 查询和退休仍用夹具。该结果只覆盖既有单片路径。

两份签名 SDK 选项一致，原厂 Host／Controller 有序档案成员和启动任务参数一致。
已链接的现有轴与切换投影直接调用单片准入，并保留原时钟投影。两端投影器入口栈
128→96 B，准入所调用的函数入口栈 48→16 B。沿实际 BODY→更新服务→当前轴
收件投影调用链，选定栈驻留 1024→960 B。`110523a0` 补齐有符号证据的更新服务
调用链，另跑 69 项审计测试。这里统计已核对的调用和入口栈，运行时峰值及媒体墙钟
仍需实测。SDK 原始命令和日志在 `artifacts/ws63-audio/single-wire-collect-sdk-20261205/`。
签名固件 SHA-256 为 node1
`09df44b3908dce0356f11439946af1b4fef8b844f2daa205544d4ee11d2b52c1`，node2
`0dac563ef590b5718a71b20004b670e595459223acdb278c2004f949a9f19bc9`。
构建和软件索引 3010／3010 项，SHA-256
`b678a542667e4d913be8ed9e038acf1f4cd487905109a6f973e15f923219ab84`。

冻结 `17646afe` 执行 G305／T301 一轮加密 320 B／10 ms，双端各两段名义 3 秒、
40 秒 UART 观察，应用区 `[0x230000,0x3e0000)`，零重试。上轮 T301 ticket304 的
来源诊断 FAIL 单独保留，启动新候选前按原镜像确认应用和资源。历史和当前验收器
均保持原门槛，本次继续核对时间来源、PCM 交付和退休账目。

原选窗后标记的有限前缀中，G305 的 4 个 `clock_observed→selection_done`
墙钟由前轮 161～173 µs 变为本轮 140～149 µs，T301 的本轮 4 个样本为
151～890 µs，前轮为 155～841 µs。样本含准入拒绝和调度，短窗不能用来估计
上界或新实现的 CPU 时间。T301 第 2 代 ticket313 收件时距原截止 297 µs，
IRQ47 于 9724982～9725569 µs 跨过 9725226 µs 截止，`BODY_PREPARED`
在 9725821 µs，已经超出 595 µs。本次跨窗发生在进入选窗计算前。该票在执行
原生发布之前拒绝。局部选窗精简无法解释这一独立阶段的等待。

两板本地 STOP／再次 START／RELEASE 均有记录。原配对生命周期标志仍为 FAIL，
因为 G305→T301 留存的首个 TX 为组 14、帧 0，首个 RX 为组 15、帧 1。反向
首包身份匹配。保留两个实际身份和原判据，仅凭有限证据就绪情况无法确认组 14
的空口结果。
G305 的首个非正常原生回调与组 14 同属父代次 1、安装 1、句柄 1，程序快照
身份匹配。现场原生 LATE 的队列类型 7 及 `0x139330` 入口均通过原有检查。
最近的 ISR 取钟括号为 4 µs，读取粗钟 `28424`，预约本地粗钟 `28420`。
取钟与目标相差 4 个粗刻度；该证据限定了调度异常身份和边界，空口实际发送状态、
T301 是否收到组 14 及子分发耗时仍未证实。

两板各完成两段，源首末生成跨度 2.989933～3.030197 s。结果按本板计数。

| 本端 | 公开 TX 接受 | 正式交付并消费 | 补零 | TX 本地过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 471 | 123 | 228 | 4 | 372 |
| T301 | 605 | 365 | 232 | 106 | 3 | 499 |

合计 1205 帧接受、836 帧正式交付并消费、355 次补零、7 次 RX Host 迟到拒绝。
334 次 TX 本地过窗中收件已迟 200、取钟后已迟 85、其他选窗 12、发布 37。
前轮同角色有效交付并消费 880、本地 TX 过窗 260。两轮均为原质量 FAIL，单次
同角色短测无法估计代码改动的交付净效应。16 份保留的正式回调 PCM CRC 与独立
重建一致。内容错误、重复交付、公开提交拒绝和 ISR 应用回调均为零。

严格诊断 FAIL 包含 G305 一次原生 LATE，以及双方各一票的源 timer1 归因不足。
G305 末代 ticket304 留存派发属于另一截止点。T301 末代 ticket304 的生产入口
在该定时器派发之前 54 µs。诊断与原质量结果保持原样并逐字节重放，本轮零重试。
两板消费 14 个 STOP 尾帧，尾帧取消和过期均为 0。871 个 TX 资源安全退休并
保持 UNCONFIRMED，credit 各恢复至 2。资源静止、任务表和 CPU 运行均核对，
两板应用区及擦除尾共 1,769,472 字节各逐字节匹配，保留本轮候选。

证据保存在 `artifacts/ws63-audio/single-wire-collect-hardware-20261205/`、
`artifacts/ws63-audio/control-single-wire-collect-g305-20261205/`。
独立索引 242／242 项，SHA-256
`9cdf9fe826c4de3666b5a5661377ec4653afb07e2203cb5414c052125e174db0`。
同轮仅覆盖 G305／T301。23121309、E310 无操作，本轮 RF 捕获和同包关联为 0，
校准时延、反向映射、安全恢复、普通 SLE、长测及 M0～M5 仍待验收。

```sh
b=artifacts/ws63-audio/single-wire-collect-hardware-20261205
s=artifacts/ws63-audio/single-wire-collect-frozen-20261205
python3 tools/ws63_audio/verify_evidence.py index "$s/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-single-wire-accounting.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-single-wire-collect-g305-20261205 \
  --budget-partition --preclaim --body-preparation --replay-current \
  --output /tmp/ws63-single-wire-distribution.json
```
## 2026-12-05 准备帧的序号与绝对周期边界

`2f958cde` 的 G305／T301 同角色对照记录到 357 次本地 TX 过窗。底层收到
完整 SDU 时已有 204 次迟到，另有取钟后 90 次、其他选窗 20 次、发布时 43 次。
第二代留存的 G305 同票样本中，两次从生成完成至 Host 领取分别为 1854 和
1777 µs，从领取至 flush 入口分别为 1218 和 1212 µs。一个之后的截点跨过
已记录 IRQ47，另一处缺少相同范围的调度记录。这些本板墙钟只用于定位，
无法将差值全归给软件运算或归纳成最坏时延。原始记录见
`artifacts/ws63-audio/event-map-reuse-hardware-20261205/distribution.json`。

Host 的专用准备帧入口已持有准备序号。它直接检查同序号的半开绝对周期，
去掉该分支的 64 位除法和取模。必要时先处理底层安全退休，再用新的时间、
RX 与消费截止时刻复核同一个序号。公开复制前的 core 锁内仍检查当前租约、
流代次、收尾状态、有效时段、准备完成时间及准备序号，不允许同一次领取
切换到另一个周期的准备帧。普通首次生成和未准备帧路径仍计算其当前序号。
没有改 PCM 周期、协商、无线窗口、r1、缓存、准入门槛、credit 或 TX 退休语义。

模型覆盖周期前 1 µs、周期起点、结束前 1 µs、恰好结束、错误 ordinal、
整数边界和拒绝时固定池、credit、借用及序号不变。已有含 STOP、急迫 RX、
credit 归还、临界时间和旧代次的真实 C 夹具继续执行。芯片链接指令核对及
固定次数的双板比较单独记录。

主机 ASan／UBSan 1735 项、工具测试 1913 项通过。两个签名 SDK 均构建成功，
构建命令在 `artifacts/ws63-audio/prepared-ordinal-sdk-20261205/processes.json`。
同基线的 SDK 配置、启动任务和原厂 Controller／Host 档案成员及顺序逐项匹配。
两份 ELF 均确认 Host fence 与 endpoint 领取入口不再调用 64 位取模和除法，
core 普通生成分支仍保留除法，Host 分支在同一锁内校验明确序号。反汇编中
endpoint 入口静态帧由 128 B 增至 144 B，core 共用入口仍为 192 B，锁内改调用
32 B 的来源状态检查。该链接核查没有测量 ROM helper 的实际栈和 CPU 时间。
软件及 SDK 证据索引 2368／2368 项，SHA-256
`1ac101bc5e95cc7052b5fd3222672ea4d6415ed157f7e95f236de44262ce0a75`。
node1 签名 SHA-256 `2488730b12671a366500bbf83eb6c9b211ce00bb135a5ad7696790d5a725e286`，
node2 为 `f001c6f758557872c38d183af4fc371cb3b526f6efc12594b9c459a99b5f683d`。

冻结配置 `b0af8948` 固定 G305／T301 一轮，双向加密 320 B／10 ms，每端两段
名义 3 秒，UART 观察 40 秒，零重试。用户已确认三个 J-Link 对应的板可直接
烧写。该轮仅写 301／305 的应用区 `[0x230000,0x3e0000)`，保留原备份。

应用区读回在两端均逐字节匹配签名和擦除尾，每端 1,769,472 B。两端 CPU 运行，
已退休资源静止，START 后的 STOP 保留通道，下一次 START 复用，最后 RELEASE。
首包与首事件信道图配对通过，运行中 5 次实际地图切换的身份及回读两端一致。
实际源首末跨度 2.990002～3.019900 秒。下表的 TX 与 RX 均以本板为统计位置。

| 本端 | TX 公开接受 | 正式 RX／消费 | 补零 | 本地 TX 过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 456／456 | 139 | 256 | 11 | 344 |
| T301 | 604 | 313／313 | 284 | 112 | 28 | 492 |

14 个已交付 STOP 尾帧全部消费，两端 credit 各恢复 2。16 个留存正式回调
的 PCM CRC 独立复算相同，内容错误、重复交付和 ISR 应用回调为零。
本地 TX 过窗 368 次，包括完整 SDU 领取已迟 151、取钟后已迟 143、其他选窗
43、发布时 31。与同角色上轮 804 帧正式消费及 357 次本地过窗相比，本轮
为 769 帧、368 次。单次对照仍未显示交付改善，也无法把差异归因于算术修改。

本轮 G305 第二代 ticket 303 从生成完成到 Host 领取耗时 1768 µs，领取到
flush 入口耗时 1180 µs，session refresh 后再过 1162 µs 才到 SDU 领取前，
此时已越过原截止 813 µs。T301 第二代 ticket 302 在取钟后还有 1439 µs，
选窗历时 1980 µs，结束时越过 541 µs。后者的有界记录包含最多 533 µs
IRQ 重叠和 389 µs 任务重叠，两类时间不能直接相加或从样本推出最坏耗时。
两条证据说明后续需继续处理实测 Host 等待及选窗调度，保留各自不同的首次
迟到点。

原质量 FAIL 复放一致。诊断 49／51 项通过，T301 四个源留存样本中两条
未满足同源目标且回调早于生产的关联门槛。两个 timer1 的原始 start 括号
及派发记录都存在，详见后续复核。按冻结条件结束，未增加轮次。301／305 保留候选，
本轮无角色交换或 309／E310 操作，RF 解码及唯一关联均 0。校准消费时延、
安全恢复、AUTO、普通 SLE 共存、第三方和长测仍按原验收要求开放。

原始结果在 `artifacts/ws63-audio/control-prepared-ordinal-g305-20261205/`；
复算、固件回读和原诊断在 `artifacts/ws63-audio/prepared-ordinal-hardware-20261205/`。
硬件索引 242／242 项，SHA-256
`d2d8b098e8832447b6b122346a5720a06752636d67045eba4ad8b2f260d4afce`。

```sh
b=artifacts/ws63-audio/prepared-ordinal-hardware-20261205
s=artifacts/ws63-audio/prepared-ordinal-frozen-20261205
python3 tools/ws63_audio/verify_evidence.py index "$s/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-prepared-ordinal-account.json --round 1
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-prepared-ordinal-g305-20261205 \
  --budget-partition --preclaim --body-preparation --replay-current \
  --output /tmp/ws63-prepared-ordinal-distribution.json
```

## 2026-12-05 保留源义务并提前已持有 RX 的 Host 唤醒

复核 `ed033a65` 对应 T301 第二代原始 UART。票 303 保留的 timer token
是 Host lane 的 516，原目标早于源目标 2074 µs，回调早于生产入口。票 304
保留的独立源 timer 与源目标相同，但生产在 timer1 软件派发前 51 µs 进入，
在回调前 72 µs 进入。两条可确认原始软件 start、派发和回调，原诊断
要求的同一源唤醒关联仍然缺失。两次生产入口均在各自源目标后 56／50 µs，
其实际唤醒来源仍未知。继续保留原两个失败项，不依据缓存保留结果推定
未执行的回调。附录证据为
`artifacts/ws63-audio/rx-host-only-software-20261205/prepared-ordinal-t301-timer.json`，
SHA-256 `4c08a7d6cd72c6b487812bf939b497a124998747c3e13c23990e51fd7b11692e`。
同一轮可匹配确切 RX 目标、代次与 timer token 的 5 条保留迟派发中，
Host arm 发生在 RX 目标后 1002～2127 µs。旧记录没有保存当时独立源
lane 的状态，尚不能把这些样本归因于下面的空闲源 lane 分支。
参见同目录的 `late-r1-before.json`，SHA-256
`84f464e5f4ab13ca5052d01a36dd97258961cdf5bfc3e48ac5936b5373afbc84`。

入口覆盖原先在独立源 timer 空闲时连 Host-only arm 也拒绝提前。
模型先执行独立源回调，保留更晚的 Host-only arm，再提交更早的已持有 RX。
两种原 C 配置均可重复返回 BUSY，仍只能等待后续正常选择器。
已按现有 Host 所有者和 generation 在相同 IRQ 排除区修复。独立源空闲且
旧 Host arm 明确没有源义务时，可以用已持有的更早 RX 时间更新 Host
arm。已有相同或更早的目标继续保留。旧 Host 已到期、距到期不超过
50 µs 的既有最小装载时间，或时钟无效时，仍由普通路径处理。共享源
arm 继续先把原绝对源目标保存到独立 lane。原生 stop/start 失败、迟到
旧 token、取消和资源确认语义不变，后续普通选择器继续重核源、RX 和播放
目标。没有改交付窗口、发送截止、缓存、容量或准入门槛。

原定时器 C 联合桩覆盖两种源 wake 配置、旧 Host token 无效、源 timer
已经触发但不被另行启动、旧 Host 到期或临近时不替换、无效时钟、正常取消。
退休时的原 `DEADLINE_RX_ENTRY` 增加 `host_only`，只统计成功替换次数。
该值说明新分支在已装固件中执行过，不能推定原始失败来自该分支，
也不能证明实际派发及时。没有新增 IRQ 输出或逐包热路径记录。

Clang ASan／UBSan 1735 项和工具 1913 项通过。原逻辑的两个失败模型用例
及修复后的全量结果均保存在 `artifacts/ws63-audio/rx-host-only-software-20261205/`。
首个 SDK 的链接审计发现，编译器在 RX 函数仍保留一个未走到的源 hint
调用点。初版镜像和失败输出保存于 `rx-host-only-sdk-20261205/` 及
`build-rx-host-only-node1-20261205/`。将临近 Host IRQ 的保护作为独立参数，
使 RX 使用固定的普通启动模式，沿用原链接检查。

```sh
e=artifacts/ws63-audio/rx-host-only-software-20261205
PYTHONPATH=tools/ws63_audio python3 "$e/timer-review.py" > /tmp/ws63-t301-timer-review.json
cmp "$e/prepared-ordinal-t301-timer.json" /tmp/ws63-t301-timer-review.json
PYTHONPATH=tools/ws63_audio python3 "$e/late-r1-review.py" > /tmp/ws63-rx-late-before.json
cmp "$e/late-r1-before.json" /tmp/ws63-rx-late-before.json
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-preclaim-trace-build \
  --output-on-failure -R '^source_deadline_(independent_native_lease|suppresses_fired_target)$'
```

### 已签名候选及实板对照

源码 `1379659b` 的两个 SDK 构建均通过，命令在
`artifacts/ws63-audio/rx-host-only-explicit-mode-sdk-20261205/processes.json`。
两份原厂 Host／Controller 档案成员有序匹配。链接核对通过 18 项 timer
检查，RX 覆盖函数仍只有原生 timer 的装载／停止及同 token 观测相关路径，
无源请求或外部 Host 派发调用。三段相关入口帧与基线同为 48／96／64 B，
分别对应 RX 入口、Host arm 和共享转移。node1 的两个 timer 状态可写
段仍各 176 B。这些是静态局部预算，未计完整调用链或 IRQ 开销。

签名 SHA-256 为 node1 `5a48e5c7f9609c1c6b0e4650baabeb2b33e43eda3387406091c24444cc1645e3`，
node2 `c4d68ed867cae85a559a443741bb42f173c41731d63958aba96dcb8c1f217fa5`。
软件与构建索引 2377 项，SHA-256
`89157893f7aca1aa0533363914ad70db0f65bc7260eeb476de7825eba7fe2b36`。
冻结 `82ab1a03`，G305／T301 一轮加密 320 B／10 ms，双端各两段名义
3 秒，40 秒 UART 观察，零重试。写入范围只限 `[0x230000,0x3e0000)`。

两端实际源首末跨度为 2.989972～3.030113 秒。首包匹配，前 8 个首事件
地图判据通过，6 次运行期地图更新在两端的组、有效时刻和实际读回相同。
正式数据按本板统计如下。

| 本端 | TX 公开接受 | 正式 RX／消费 | 补零 | 本地 TX 过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 459／459 | 137 | 182 | 11 | 418 |
| T301 | 606 | 409／409 | 190 | 108 | 5 | 498 |

16 个留存正式回调 PCM CRC 独立复算相符，内容、重复及 ISR 应用回调
计数为零。14 个已交付 STOP 尾帧全部消费。STOP 后复用通道再次 START，
最终 RELEASE，credit 各归还到 2。应用区签名和擦除尾每板 1,769,472 B
均逐字节匹配，资源静止、CPU 恢复运行，保留候选。309／E310 未操作，
独立 RF 解码及同包关联均为 0。

入口覆盖装载 G305／T301 为 45／321 次，普通 Host 总装载 1342／1109 次。
新增的 `host_only` 均为 0，本轮没有实板触发新增分支。正式消费从同角色
对照 769 变为 868，本地 TX 过窗从 368 变为 290，不能归因于这次分支
修复。原媒体质量 FAIL，诊断 49／51 项通过。T301 票 306 的软件 start
和 timer1 派发仍可读，生产比派发入口早 36 µs、比回调早 57 µs，
其实际唤醒来源继续未知。派发和同源 arm 两个原诊断项失败，按冻结计划退场。

本轮 7 条迟派发可以绑定同一代次、同一 RX 目标和同一 token。
Host arm 均在 RX 目标之后 1311～2510 µs，距前一 Host post 的退出
仅 31～48 µs。最终派发超过原本地截止 7～1763 µs。重复的证据把下一处
排查缩小到前一 Host 作业内晚装载的路径。原快照尚不能区分 RX 在此前
是否已持有、装载的具体调用点以及是否先经过 TX／控制，因此仍需保持
原交付窗口，对准首次 held 与实际 arm 的关联继续处理。总体交付、校准、
AUTO、安全恢复、普通 SLE、角色交换、第三方和长测继续按原门槛验收。

硬件原始输出见 `artifacts/ws63-audio/control-rx-host-only-g305-20261205/`。
读回、复算和证据索引在 `artifacts/ws63-audio/rx-host-only-hardware-20261205/`。
索引 242／242 项，SHA-256
`f60cfc5f49f1c1d17d69717e8d17eb48581fcad0f3af13c283575ac5506289fe`。

```sh
b=artifacts/ws63-audio/rx-host-only-hardware-20261205
s=artifacts/ws63-audio/rx-host-only-frozen-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$s/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-host-only-account.json --round 1
PYTHONPATH=tools/ws63_audio python3 "$b/result-driver.py" > /tmp/ws63-host-only-result.json
cmp /tmp/ws63-host-only-result.json "$b/rx-wake-result.json"
```

## 2026-12-05 普通完整 FIFO drain 归还借用后覆盖 RX 唤醒

核对 `7c74e0e4` 所记两板的签名 ELF。正式业务没有独立
`WS63_AUDIO_IOB_ESTABLISH` 入口的全量 poll。实际普通服务路径为
`work → ws63_native_channel_poll → ws63_native_channel_work → ws63_native_iob_poll`。
该路径能通过同一个 `rx` 回调持有 SDU，但在 native poll 返回后没有为
新持有的 RX 目标装载唤醒。单条入口原来已有此动作。此前 7 条精确
token 启动时间只说明晚装载靠近 Host 作业尾部，不能从旧快照证明它们的
首次持有均经过完整 drain。

普通完整 drain 归还 FIFO 借用并通过原 terminal 检查后，与单条
入口共用一次按触发条件调用的 RX 唤醒检查。只有本次 drain 新增了
assembler 持有、流正在运行且父更新、控制队列和 STOP 门禁都允许时，
才提交现有最早绝对 RX 目标给原 Host timer。已有更早覆盖继续保留，
共享源、独立源、取消与失败语义沿用。应用回调仍由原周期任务路径交付，
不在 native 借用期间执行。这次没有改变 RX 目标、2 ms 截止、缓存、
发送窗口、重传或 credit。退休记录新增 `full_calls` 和 `full_poll`，
分别表示有效完整 drain 已交给 timer 选择的次数和实际装载次数，
两者都不是已交付 SDU 的计数。

在已有 real FIFO／BODY／core 模型中，第二代改由普通完整 drain 取出
两个原生记录，在到达投影目标前验证旧代码没有为已持有帧请求唤醒。
基线四个用例均失败，覆盖两个角色及本地／回调触发 STOP。修复后仍由
正式回调和数字 sink 交付并消费，独立模拟器和实体 timer 继续分别验收。
同时扩展 SDK 链接审计，验证普通 native 返回后才能到共用检查、两条
任务路径共用检查以及无额外 native FIFO 或公开 dispatch 入口。

### 已冻结的签名候选

`f82723dd` 的两份 SDK 均通过 21 项 timer 路径检查，构建命令在
`artifacts/ws63-audio/rx-full-drain-sdk-20261205/processes.json`。
配置、启动任务和原厂 Host／Controller 的有序档案成员与基线匹配。
两份 ELF 的普通 `work` 入口帧均为 48 B，共用覆盖检查为 32 B，
timer 覆盖函数 96→112 B，单条入口 48→32 B，共享源转移维持 64 B。
这是局部栈对照，native drain 返回路径与覆盖路径不同时驻留。
主机 ASan／UBSan 1735 项、工具 1913 项通过，原对照的独立分析复算逐字节相同。
签名 SHA-256 为 node1 `6f599e5b9e0cc4c63e94e34772c191f5b04ed7fe12d0ae671f1a042abd40e039`，
node2 `6c882d4184bfbe983866dffc8b2e6ae2fa9f0f9e8738129c75e567c4e5d3b5bf`。
软件和构建索引共 2382 项，SHA-256
`39e35132ee01e05f58928db4ee1f74067bfaa702b192a47cf4139465000b3e91`。

`1819fd04` 固定 G305／T301 一轮加密 320 B／10 ms，每端两段名义 3 秒，
40 秒 UART 观察，零重试。两块板仅直接烧写 `[0x230000,0x3e0000)` 应用区，
原备份保留。

### 实板结果与剩余晚装载

两板四段源的实际首末跨度为 2.989897～3.049941 秒。正式回调和数字消费
均为 913 帧。本板发送与本板接收分开统计。

| 本端 | TX 公开接受 | 正式 RX／消费 | 补零 | 本地 TX 过窗 | RX Host 迟到拒绝 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 454／454 | 143 | 108 | 18 | 492 |
| T301 | 608 | 459／459 | 140 | 110 | 33 | 498 |

完整 drain 向 timer 提交已有 RX 目标 G305／T301 为 421／105 次，
实际装载为 321／105 次；包含它们的总 RX 覆盖装载为 359／389 次。
因此两板实际执行了新增调度路径。相对于同角色单轮对照，正式消费
868→913、本地 TX 过窗 290→218，RX Host 迟到拒绝同时 16→51。
一次对照无法将交付差异归因于覆盖机制。质量判据仍 FAIL，原诊断
51／51 项通过。

本轮 8 条可匹配同代次、同目标和同 token 的迟派发，Host arm 仍晚于
RX 目标 1310～3575 µs，距上一 Host post 退出 40～57 µs。实际派发超过
本地截止 10～2403 µs。G305 组 19 已有本机 RX 身份记录，token 7 在
3374770 µs 装载，冲过 3373195 µs 截止；距回调仅 98 µs。
RX 身份未带首次完整持有时刻，这一例可定位迟到在 timer 装载之前，
仍未知首次持有及实际装载调用者所在阶段。下一处需将首次完整持有时间
和装载来源与相同组、代次及 token 对齐，区分入场已晚、普通 drain 持有
和 Host 尾部重复选择。保留本轮增加的迟到证据和原时间窗口。

首包配对、首事件地图和六次运行期地图读回相符。对端 STOP 后复用
原数据通道再次 START，最后 RELEASE。14 个已交付 STOP 尾帧都消费，
两端 credit 各为 2。16 份正式回调 PCM CRC 独立复算通过，内容错误、
重复交付及 ISR 应用回调均为零。两端各 1,769,472 B 应用区逐字节读回，
资源静止且 CPU 运行，保留当前候选。本轮未换角，也未操作 309／E310。
RF 解码与唯一关联均为 0；校准、安全恢复、AUTO、SLE 回归、第三方和
长测等继续按 M0～M5 原目标验收。

硬件索引见 `artifacts/ws63-audio/rx-full-drain-hardware-20261205/`，
242／242 项独立核对，SHA-256
`e3e2366bfff0b5f1f83ce9f5572b303fcf3c99ae66cb03411e23939325604805`。
原始 UART 与控制判据在 `artifacts/ws63-audio/control-rx-full-drain-g305-20261205/`。

```sh
b=artifacts/ws63-audio/rx-full-drain-hardware-20261205
s=artifacts/ws63-audio/rx-full-drain-frozen-20261205
python3 tools/ws63_audio/verify_evidence.py index "$s/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-rx-full-drain-account.json --round 1
PYTHONPATH=tools/ws63_audio python3 "$b/result-driver.py" > /tmp/ws63-rx-full-drain-result.json
cmp /tmp/ws63-rx-full-drain-result.json "$b/rx-full-drain-result.json"
```

## 2026-12-05 完整持有与 timer 装载来源

普通 FIFO drain 返回后，若新持有的目标已经到期，且没有同一或更早
目标的现存 Host arm，跳过这次替换。当前 Host 仍经原控制、STOP 和
资源门禁执行周期派发。保留单条入口的兜底覆盖、两个 timer lane
的现存义务和 token。新增退休计数 `full_due` 只统计确有本地时钟
读数的跳过，时钟无效继续返回待处理，保留同一 Host 轮次。
没有改动 r1、2 ms 截止、缓存、发送窗口或 credit。

固定前四条周期失败记录增加 `complete_us`、`held_us`。前者是
本地重组拷贝完成后的现有时钟读数，后者是决定接纳完整帧时的
本地读数。采用原生同一组号与应用代次。完整有效帧发生晚派发或
截止查询错误才记录非零成对值，准入拒绝、缺段和未取得可信本地
时刻保留零值。没有增加逐帧打印或新回调。时间是软件观测边界，
不能用于推断远端发送或无线到达时刻。

`R1_FAILURE_TIMER` 追加 `arm_origin`、`fire_origin`。依次定义
0 未知、1 直接 Host arm、2 常规流计划、3 单条 RX 入口、4
普通完整 drain、5 独立源。实际启动成功后保留 arm 来源，合法
回调在现有 token 下复制来源。独立读者要求同代次、目标、token
及时间顺序，才能把装载来源与指定失败帧关联。历史 UART 缺少新增
字段时保留历史输出；有字段但对应另一 arm 时保持未知。

主机用例覆盖完整 drain 已到期时无 arm、保留共享源义务、单条入口
仍可补充唤醒、整帧晚派发的持有记录及缺失字段检查。原行为在两个
源 timer 配置的定向回归中均触发断言。重现与完整结果在
`artifacts/ws63-audio/rx-held-arm-software-20261205/`。两板结果
应比较真实装载、准入拒绝和派发超差，逐条保留同 token 的符号时间差。

`14142344` 通过 1735 项主机 ASan／UBSan 用例和 1914 项工具
测试。上一轮独立分析用新读者重放后逐字节相同，SHA-256
`b383d8be33a7e25fd511f5a219a2e34d8f2f67e73698ce4d516e6988e7085695`。
两份 SDK 均通过 21 项 timer 和 6 项失败观测链接检查，原厂 Host／
Controller 有序档案成员、启动任务和既有选项一致。链接 ELF 中
`work` 入口帧为 48→32 B，`ws63_native_deadline_cover_rx` 仍为
112 B，仅反映相关函数的栈帧。签名 SHA-256 为 node1
`19a6b49674546f5e0457708aa1f937c9719ba9c2cd2ed4eb4864821e08226aa7`，
node2 `613c47586c26f47eb860ca937e6ef0900af85ac1af9ec7019d91b74b707da4b1`。
构建、命令及分析索引共 2387 项，SHA-256
`efb01addb0974cf5f08e1e924b485a5d5bb05e98cdfc3cf5e805b811a4bd02e0`，
见 `artifacts/ws63-audio/rx-held-arm-frozen-20261205/`。

`284436e8` 固定一轮同角色的加密 320 B／10 ms 对照。G305／T301
每端两段名义 3 秒源，40 秒 UART 观察，零重试。经旧固件资源退场
与 CPU 状态确认后，直接烧写已有的 `[0x230000,0x3e0000)` 应用区；
原始备份保留。309、E310 及 RF 采样不在本轮。

### 实板迟派发证据

普通 drain 后跳过已经到期的替换，G305／T301 实际触发 23／1 次。
完整 drain 提交 timer 检查 397／108 次，其中实际装载 256／107 次。
已保存的 8 条失败前缀中，7 条为完整帧迟派发，另 1 条为独立准入拒绝。
7 条迟派发全部关联本板同代次、同目标、同 token，装载来源均为
`STREAM`。各帧在本地投影交付目标前 372～1117 µs 已完整持有，
装载在持有后 1890～4126 µs 才发生，晚于目标 1353～3478 µs，
距离上一 Host post 退出 30～55 µs。实派发超过原截止 110～2327 µs。
这 7 条样本的延误已经出现在 Host timer 装载前。现有证据还不能
区分持有所在路径未申请、先前覆盖失效，以及源／控制工作抢占。
下一处以同一组和 Host post 追查首次覆盖决定，并核对该轮是否已经
有可用的更早 arm。此前独立的已持有 RX 检查点对照见
`post-phase-budget.md`，需要沿此次捕获的阶段缩小验证范围。

| 本端 | TX 公开接受 | 正式 RX／消费 | 补零 | 本地 TX 过窗 | RX 准入晚／派发晚 | TX 安全退休／UNCONFIRMED |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 | 600 | 438／438 | 152 | 248 | 42／8 | 352 |
| T301 | 602 | 337／337 | 260 | 101 | 0／10 | 501 |

对照上一同角色单轮，正式消费 913→775、补零 283→412、本地 TX
过窗 218→349。该质量结果保留 FAIL，有限对照无法单独识别变更的
效果。TX 资源安全退休与空口结果分开，补零原因保留逐帧未知项。
实际四段源首末跨度 2.989881～3.000262 秒，40 秒为 UART 观察。
两端均通过正式回调与数字 sink 消费已交付帧，设备记录内容错误、
重复交付及 ISR 应用回调均为 0。12 帧 STOP 已交付尾帧全部消费。
保持原生通道执行 STOP 后 START，最终 RELEASE 时每端 credit 为 2。

16 条保存的正式 PCM 回调 CRC 均独立复算匹配。T301 两条回调分别
比本机源周期原点早 51／47 µs，仍比同代次公开 START 晚
11187／11357 µs，且在 STOP 完成前。原 `digests` 使用源周期
原点作为回调窗口起点，因此保留其失败结果。内容复算和正式运行
窗口分别记录，未修改原验收器。

原首事件及首八个 live map 核对通过，诊断检查 51／51。两端各
1,769,472 B 应用区逐字节读回匹配，运行代码、任务优先级、退场
资源和 CPU 状态已核对。两板保留这次直接烧写的候选。
本轮单角色映射，RF CRC 和唯一关联均为 0。校准时延、安全恢复、
普通 SLE、AUTO、换角、第三方和长测仍按 M0～M5 原门槛验收。

原始 UART 和原判据见 `artifacts/ws63-audio/control-rx-held-arm-g305-20261205/`。
硬件索引独立核对 243／243 项，SHA-256
`dc6da274ee134c5d772eaf34fc1a62b6bf3af8059fd6d0b2d0d400a56219a7f5`。

```sh
b=artifacts/ws63-audio/rx-held-arm-hardware-20261205
s=artifacts/ws63-audio/rx-held-arm-frozen-20261205
python3 tools/ws63_audio/verify_evidence.py index "$b/evidence-index.json"
python3 tools/ws63_audio/verify_evidence.py index "$s/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$b" /tmp/ws63-rx-held-arm-account.json --round 1
PYTHONPATH=tools/ws63_audio python3 "$b/result-driver.py" > /tmp/ws63-rx-held-arm-result.json
cmp /tmp/ws63-rx-held-arm-result.json "$b/rx-held-arm-result.json"
```

## 2026-12-05 较早 Host timer 触发后的 RX 覆盖

上一轮 7 条匹配记录把延误定位在常规流计划装载前。首个覆盖决定
仍未知。静态检查另发现一个可重现的缺口。已持有 RX 的目标晚于
现存 Host timer 时，覆盖入口原先返回成功并保留较早的 timer。
较早 timer 触发后，单条及完整 drain 只在本轮新持有帧时申请
覆盖。没有新帧的 Host 轮次因而可能到常规流计划才为原帧装载。
原硬件记录不足以把 7 条样本逐一归入该缺口。

精确相同的目标仍算已覆盖。较早 arm 保持有效并明确返回待重试。
通道仅保留一个待覆盖标志，不缓存业务数据、原目标或旧 timer
token。下一次现有 BODY 到期检查以及普通周期处理末尾，按当前
assembler 的最早目标、流代次和原 STOP、父连接、无线状态门禁
重试。保留双 lane 的源唤醒和取消语义，STOP 安全清理 RX 时清掉
待覆盖标志。没有增加任务、定时器或媒体队列，也没有移动交付目标。

退休计数 `earlier` 表示新覆盖遇到严格更早的 Host arm，`retry`
表示在后续检查点真正装载的次数。`R1_FAILURE_TIMER` 来源 6 表示
这条重试入口。按同代次、目标及 token 关联，旧记录的来源和验收
结果继续保留。这些计数都不表示收到或消费了 SDU。

主机组合夹具同时覆盖两角色、本地及回调 STOP。使用实际 native
FIFO／周期 BODY／公开回调及数字 sink，先保留模拟的较早 arm，
然后在没有新帧的普通或有界检查点覆盖现有帧。原生产代码四个定向
用例均因无法再获覆盖失败。独立 timer 夹具测试保持较早 token、
源 arm、重试后的确切来源及取消。原错误和重现见
`artifacts/ws63-audio/rx-cover-retry-software-20261205/`。

首个 SDK 审计因 GCC 将普通 drain 和周期后重试的两个调用合并到
同一个局部尾跳转而停止，未用于烧写。复用已有的受限尾跳转识别，
从两个实际调用点分别检查先经过 native 返回、以及重试前经过
周期处理。保留旧 ELF 的 21 项检查和新 ELF 的 23 项检查，原
失败构建及重放见 `rx-cover-retry-sdk-20261205/` 和对应软件目录。
