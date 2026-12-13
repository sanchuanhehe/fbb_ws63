2026-11-19 3627d323现有Host槽source/control交接候选已固定8轮两角色实板：7516正式
BODY PCM回调=数字消费、128有界CRC、16端TX/RX BODY/TXPD匹配，119尾帧DRAIN及
正常STOP保留再START/RELEASE和资源退休通过。封装/地址/320PCM/323BODY/327含MIC
不改；B2756交接全续办、默认OFF，8个原质量/周期chain FAIL和2019补零仍保留。
实际P0=B+2/F=B+4/D=F+3，合法前缀48000a00不回推旧48 00或当标准同步头，不盲写
前置区/不重复头/不skip2；F=B对照已完成不重复。源预算仍失败；RF309/唯一owner/
第三方、完整周期时钟join及其余M0～M5未完，goal ACTIVE。精确计数/软件固件身份/
5639输入SHA/复现见delivery-time-contract.md末节和source-handoff-hardware-20261119-r1。

2026-11-19 c7a07086 RX checked-copy单变量八轮实板：7390正式PCM回调=消费、128有界
CRC及16端首TX/RX BODY/TXPD匹配。B4759份原生复制全部安全退休，无invalid/full/
quarantine/stale；默认OFF，实际ROM10aeb4路径有正向硬件，不冒充负路径或性能界。
113尾帧DRAIN、正常STOP保留再START/RELEASE及资源正常，2137补零/Host迟到/native错
及八原质量/完整周期chain FAIL不改。F=B+4/P0=B+2/D=F+3/320PCM/323BODY/MIC保持；
未改头/载荷/时限/无线/credit、不skip2。当前A G301/T305静止。source_work与整个Host
回调响应仍须分账，继续预算和正常更新闭环；RF仍309/唯一空口owner/互通/E2E/安全
恢复/SLE/高目标/AUTO/长测/M0～M5未完。详post-phase-budget.md最新节及4838输入SHA
的rx-checked-copy-hardware-20261119-r1，goal ACTIVE。

2026-11-19 42a410b4保留身份memo实际八轮A/B：7692正式PCM回调=消费、128有界CRC、
16端首TX/RX BODY及TXPD匹配。F=B+4/P0=B+2/D=F+3/320PCM/323BODY/327含MIC，
合法B4B前缀48000a00不改；不盲写/重复封装或RX skip2。120尾帧DRAIN、STOP保留再次
START/RELEASE和资源退休通过；1843补零、311准入迟拒/1519派发晚/44native错误及八原
FAIL保留。纯身份memo跨源代次同child epoch，最终退休清除，有冷收据，不是安全/空口
成功。实际源首末2.989687..3.040144s/40s仅观察；仍未满足质量/执行预算，不发布支持。
全部细节/固件身份/6480输入SHA/复现及边界见crypto-identity-cache.md最新节和
retained-identity-hardware-20261119-r1。RF仍309，空口唯一owner/互通、完整周期join、
校准E2E、安全恢复/SLE、高目标/AUTO/长测/M0～M5保持未完成，goal ACTIVE。

2026-11-19 c9d0f139固定4轮/两角色实际标准BODY双代3s：3704正式=数字消费，1057补零，
内容/重复/ISR错误0；原质量四FAIL、Host派发晚885（G872/T13）保留。57尾帧正常DRAIN、
8端map/启停及13资源字段0/原地址恢复通过。首TX/RX16个BODY独立拆码N320/BODY323。
本批B72e4/P₀72e6/F72e8/D72eb，合法前4B=48000a00且安装前后不变；只解释本次布局，
不回推旧48 00来源或当作标准同步头。39次更早期限选择不是按时交付证明。唯一空口
owner/链接态/类型索引/第三方及完整周期时间join未闭合。详delivery-time-contract.md。

2026-11-19 接599ad2de：现有标准BODY/真实native FIFO/正式callback/绝对sink继续复用。
本批仅补晚重复target保护和source flush后重查同一最早绝对期限，不改封装/长度/布局。
P₀=B+2/F=B+4/D=F+3和全部EM/align4/MIC/恢复保护保留；F=B对照已完成不重复。
软件19 C/1473工具/两SDK通过，本批实板固定4轮/两角色/每端两代3s随后执行，RF仍接309。
唯一空口封装/链接态字段归属/第三方仍未完成；见delivery-time-contract.md最新节。

2026-11-19 接923d6fda完整BODY先就绪：固定ABBA两角色4轮实板，B2168正式回调=消费、
223补零，A2138/246；新分支111晚绑不等于逐帧挽回。标准BODY身份/复制真实完成参与原
周期准入与绝对sink，r1/2ms/60ms和F=B+4/align4不改，四原总FAIL保留。晚重复门控、
ready→poll等待、完整双代时间join及RF唯一封装/第三方仍未完成。详delivery-time-contract.md。

2026-11-19 48871a63单次同步字固定ABBA已实板4轮/两角色，每端两代名义3s：
4066正式=数字消费、709补零、64有界callback CRC；正常STOP/START/RELEASE与map/资源
退休通过，质量全FAIL。A/B交付2031/2035不足以宣称性能改善，Host迟到仍明确。
封装/BODY/PCM、P₀=B+2/F=B+4/D=F+3、MIC/align4/EM保护均不改；此前F=B8轮已完成
隔离验证，不重复。RF仍309，唯一空口owner/第三方未闭合，goal ACTIVE。
精确证据、源码/固件身份及未完成项见periodic-identity-cost.md最新节。

2026-11-19 实板接续6b64ebd8：16段标准BODY名义3s，四轮交换G/T板号并重复，
4054正式PCM回调且实际数字消费4054，64独立callback CRC、首native TX/RX16条BODY
拆码通过；同通道STOP/START、63尾帧DRAIN、最终RELEASE和所观察资源正常退休。
本次仅复用实际选图证据补齐连续父map1..7，不改F=B+4/D=F+3、320B/323B、MIC、
对齐、EM保护或线上字段；未盲写P0−2。713补零和Host迟到/native错/UNCONFIRMED
仍保留，完整两代周期定时未闭合；不据两板内容一致证明空口唯一封装或第三方互通。
详[fault-recovery.txt](fault-recovery.txt)最新节与body-selected-map-hardware-20261119-r1。

最新故障实板：100e48a0四个固定父复位幸存端均经正式BODY链接收，204正式=消费，
16冻结callback CRC、8首native BODY独立拆码；原整体FAIL不改，4个幸存端closing0/
13资源字段0/credit2。没有自动重连、连续PCM/空口唯一封装/第三方通过。F=B+4、
D=F+3、320B/BODY323/原MIC与align4保护均未改；细节见fault-recovery.txt最新节。

最新实板：2026-11-19 f9b28de1固定4轮尝试，3轮经标准BODY正式回调/数字sink完成
同通道两次START/STOP；末A305在PCM前prehost失败，不补跑、不算PCM。1084正式=消费/
97补零/1210安全退休UNCONFIRMED，质量仍FAIL。B诊断16次/派生789，正式投影789次。
详见periodic-identity-cost.md最新节及821输入SHA。唯一空口封装/RF/第三方未闭合，
F=B+4/D=F+3及align4/所有权保护保留；不因两板匹配向P₀−2盲写或宣称互通通过。

# 周期同步适配体与正式交付的 C 契约

最新接续位置：见文末真实native FIFO→完整service channel→周期BODY/正式PCM的组合节，
及其前面的容量、BODY/pressure、固定播放唤醒、冷记录和完整SDU周期收集各节。以下前半部分
按当时阶段保留：后来显式 BODY 候选已接入实际收发，普通固件仍为 opaque；软件布局
和 silicon 头生成/剥离责任分别验收，不能把较早的“未启用”当作当前 BODY 状态。

当前里程碑接续 `ca722221` 的整SDU实现，补充实际C与原厂构造器的封装组合验证；
`19a1214c` 的周期适配体、`9148d3d8` 和 `dd5edbb9` 的责任核查、
两板首包证据保持原结果。完整 goal
仍为 ACTIVE。本节区分已实现的标准 C 数据链和尚未启用的 WS63 标准帧入口；不改变
现有 320B/10ms、缓存、r1、2ms、credit、时隙或高格式低时延/AUTO目标。

## 边界与唯一所有者

```text
纯业务 SDU（应用仍不填头）
  → 已知负责软件适配的 Controller adapter
  → audio_iob_periodic_sdu_encode（整SDU、固定几何、选定片号）
  → 共用shape → audio_iob_periodic_frame_encode
       [ B0 | B1 | group-local SDU ordinal | N bytes of data ]
  → Controller / radio（本轮主机测试为明确的传输夹具）
  → 已核实提供完整适配体的 adapter
  → audio_periodic_push_framed
       严格拆头 + 对照独立 PDU 身份的 SDU ordinal / fragment
  → 原 audio_periodic_rx 固定池、重复历史、完整重组、交付期限
  → poll → audio_backend_receive → 正式应用回调 → 绝对数字 sink
```

`core/audio_iob_frame.c/.h` 是无状态的标准适配体 codec；它没有分配器、时钟、MMIO、
回调或全局池。`audio_periodic_push_framed()` 复用原重组器，未创建第二套 IOB sender、
重组队列或协议所有者。其调用前提是 **adapter 已证明自己收到完整标准适配体**。
不得按 PCM 的开头“像不像头”自动选择入口，也不能同时让两个处理者消费同一个包。

当前 WS63 adapter 接收的是原生纯 PCM。头生成/剥离的硬件责任尚未闭合，因此本次
**没有把该 adapter 切换到 framed 入口**，没有向 P−2 写值，也没有 RX skip2。
两个 SDK 控制镜像中，新入口均被链接器回收；不能把其构建或主机执行写成板端标准
封装已经接入。后续若确认硬件已生成/剥离某些字段，保持其分工，不重复软件封装。

## 标准字段与长度

依据本机 T/XS10002-2025 V2.2.0 §7.3.3.3/.4。标准 PDF SHA 为
`2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`；可复核摘录与
渲染位于 `artifacts/ws63-audio/envelope-live-contract-20261116-r1/`。

| 适配体位置 | 本实现含义 |
|---|---|
| B0 bit0 | 0：周期；1：非周期，当前明确拒绝 |
| B0 bits2:1 | 完整0、首1、中间2、末3 |
| B0 bits7:3 | N 的低5位 |
| B1 bits5:0 | N 的高6位 |
| B1 bits7:6 | 必须为0 |
| B2 | 本版本采用表中5位 SDU 顺序编号，范围0..31；组内身份 |
| B2 bit5 | 图表存在矛盾，返回 UNSUPPORTED，不猜其含义 |
| B2 bits7:6 | 必须为0 |
| B3..B(3+N−1) | N 字节有效业务数据 |

`N = (B0 >> 3) | ((B1 & 0x3f) << 5)`；N不包括上面的3字节，也不包括 MIC/CRC。
0字节 SDU 在码型上合法；PCM后端仍按实际配置检查完整帧长度，不将空SDU或补零计作
有效320B音频。N的11位语法范围不是 WS63 存储/PHY容量许可。

固定向量：320B完整段、SDU0的适配体头为 `00 0a 00`；2047B末段、SDU31为
`fe 3f 1f`。这只是 **边界已知时的标准编码**，不能用 TX 块中碰巧相同的3字节反推
帧起点/头生产者。上一轮捕获的 `48 00 0a 00` 仍不被归因为某种已证明的同步头。

本 codec 不包含可选类型索引、链接态 PDU编号/事件组前缀、MIC、CRC或PHY编码。
非周期适配的时间偏移也不在这两个长度字节内，本实现不解析它。以上字段必须由已核实
的责任层分别处理，不能直接把3字节头换成 native 长度的固定加数。

## 完整 SDU 的分片准备（19a后继）

`audio_iob_periodic_geometry` 的两个量明确为 **最大业务SDU字节数** 与 **每片最大业务
数据字节数**，不直接接受单位未核定的native长度或完整PHY长度。共用
`audio_iob_periodic_shape_get()` 推导固定片数、当前片业务偏移/容量、body容量和分段
标志；TX准备和RX校验使用同一份结果，不再分别维护首/中/末条件。

周期固定片数为ceil(最大SDU/每片数据上限)。实际SDU可以为0..配置最大值；某片的
有效数据为该偏移之后尚存的数据，短SDU的后续片仍携带同一组内SDU编号和0长度。
不因实际长度短而跳过既定PDU、重编号后续SDU或移动交付目标。这一固定片数与空
SDU策略依据§6.5.3.2.1/.2；PDF56（印刷50）已渲染核对，保存在
`periodic-sdu-standard-20261116-r1/`。本模块15片上限是当前有界实现限制，不是标准
字段位宽或硬件能力结论。未实现任意变化的分片几何。

例如最大640B、每片240B，实际SDU仅1B、组内编号13时，本实现产生三片：
`0a 00 0d DATA`、`04 00 0d`、`06 00 0d`。三片均有标准适配体头；N分别1/0/0，
不把空尾误作新SDU。原重组器仍负责完整、乱序、重复、冲突、缺片、期限和缓存。
这些字节向量只证明边界已知时的C实现，不证明当前WS63空口采用该模式。

整SDU以只读借用提供，编码每片之前检查 **整个实际SDU** 与输出/输出长度字段的
重叠；即使输出只覆盖尚未选取的尾部，也零副作用拒绝。几何也不可被输出覆盖。
无需新pool、队列或可变游标。准备成功只代表当前body已构造，不是提交、资源退休
或空口成功；该模块不归还credit、不报告SDU发送完成。实际owner仍须维持整SDU
所有权、逐PDU安全退休、聚合结果、取消/代次隔离及最终回收。

最大body长度由当前片业务容量+3明确给出，不含MIC、CRC、可选类型索引及链接态
前缀。将这些长度用于native/PHY/planner前仍须核定责任接口；没有把旧native
L+MIC变成盲目的L+3+MIC。当前WS63入口依旧未启用，align4/EM源保护不变。

## 身份、重组及时间

framed入口接收独立的会话 generation、扩展 PDU counter 和预期组内 SDU ordinal。
它逐包比较真实编码的 SDU字段及分段类型，校验通过后才把纯数据交给原重组器。
预期身份必须来自正常接入层，而非旁路日志、ticket或PCM字节；组内 SDU不能替代全局
16位音频序号。测试复用了 `audio_iob_periodic_identify_at()` 的既有 group/PDU/SDU
映射，在组低8位与公开序号低16位回绕时仍逐包校验编码字段。

本入口仅接原有 **固定周期、固定分片几何**。首/中/末必须与该几何中的位置一致。
可变分片几何、DLI分片、非周期模式及真实硬件多SDU能力未因此开放。SDU0..31的码型
表示也不放宽现有模型/adapter所接受的组内数量。

拆头、身份、代次和输入别名失败时，重组器、时钟及其计数保持不变；未来adapter需按
失败所在层独立计数，不能混入无线丢失。成功准入后的重复、冲突、过期、队列满、
完整重组、交付顺序及停止回收继续由原实现处理。接收buffer借用至push返回，重组器
保存唯一固定池副本；上述定时入口的应用回调只由poll发出，借用至回调返回。
后续本地立即入口的调用时机单独说明，不将两者混作同一交付模式。

没有修改原 r1 准入和本地截止策略；完成元数据、投影与数字播放时间轴保留原语义。
`audio_rx_info.reference_us` 未被挪作到达时间。SDU字段校验本身不提供时钟校准。

## 验证范围

| 层次 | 本轮实际结果 | 边界 |
|---|---|---|
| codec实际 C | 262144组 N/分段/SDU字段组合；固定向量、精确长度、保留位、模式、别名及零副作用通过 | 不执行Controller/DMA/MIC |
| 整SDU与原周期重组实际 C | 默认池1307 SDU/3150 PDU，大池2748 SDU/7473 PDU；全部0..最大长度、空尾、逆序、连续变长及整源重叠拒绝；原缺片/重复/冲突/慢回调/满队列/r1/代次继续通过 | 固定几何；未声称通用变长分片 |
| 正式core/应用/sink实际 C | 整SDU经生产分片代码准备，两种角色数据模式各8个320B SDU；共16次正式回调及16次逐字节消费；组/序号回绕、输入复用和STOP/START/RELEASE通过 | Controller身份、传输、时钟和控制完成为主机夹具；未执行真实TX退休 |
| 独立Python→实际C | gcc编译实际codec/整SDU准备，ctypes共8项测试；固定向量、完整SDU切片、空尾、几何、容量、整源重叠及原子性通过 | 无设备、无QEMU |
| 完整主机回归 | 819/819与1440池820/820，ASan+UBSan | 不是物理源时长/硬件长测 |
| 工具回归 | 1197项通过 | 不以工具pass改写原硬件FAIL |
| SDK | secure320及原MEDIA控制各node1构建通过 | 409组件输入与最终模型一致；两个profile各39个ALLOC段地址/大小/内容及bin/sign与旧镜像相同，新入口未被引用 |
| 本轮硬件/QEMU/RF | 未执行 | 原75场景35PD构造执行、dd5两角色结果分别保留，不升级其范围 |

测试实际执行编码→拆头→原重组→正式回调→数字消费，并在push返回后覆盖输入body，
验证回调/消费只得到完整纯PCM。测试不附加私有IB头或PCM CRC。每个接收字段均来自
测试传输的标准适配体，旁路记录不参与决策。这比仅验证内存头字节更进一步，但仍不足
以证明 WS63 空口确实采用该布局。

## Host上游核查的后继

`audit_iob_abi.py --framing-only` 保留实际 `gle_hci_acl_data_send2tl`，再接IOB接收consumer，现在12个固定
Host/Controller section。该函数读取 ACB 数据长度/credit、构造HCI handle/PB和长度、
复制业务片，再调用 `api_h2c_write`。这些 HCI 字段不是3字节同步适配体，不能把
`gle_hci_sync_data_send` 当作现成标准ISO codec。

新证据位于 `abi-periodic-sdu-input-20261116-r2/`，Host与Controller哈希仍与既有
版本一致；检查改变HCI长度位置、transport selector或ACB credit调用的反例均失败。
选定IOB函数在env+265非零时先free RXPD，再调用MIC-failure terminate；这只证明
该consumer的行为，不证明该字节所有生产者、物理MIC状态或其他用途，不能据它
选择周期/非周期封装。ACB同偏移字段不能移植解释为IOB字段，env264/PD18也没有
被命名为标准头长。r1观察键过度概括为“不是framing selector”，r2仅命名实际
“非零路由MIC-failure terminate”事实；指令/调用检查未放宽，r1原报告保留。
包外buffer/transport消费者、间接RX callback、硬件封装/剥离和实际SDU字段读回仍明确
未闭合。仅扩大选定调用链的证据，不声称已穷举SDK或复制参考芯片ABI。

## 复现与后续接入门禁

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_iob_frame_codec.py'
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --framing-only \
  --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin \
  --layout-elf artifacts/ws63-audio/build-rx-envelope-secure320-node1-20261116-r2/ws63-audio.elf
```

构建原命令见 `periodic-sdu-builds-20261116-r1/commands.json`；两控制profile未更改
实际无线参数。最终主机结果为 `periodic-sdu-models-20261116-r2` 与
`periodic-sdu-pool1440-20261116-r1`；早期通过版本保留，不冒充最终源验证。
源码、独立向量测试、命令、日志、镜像/ALLOC比较与ABI证据统一封存于
`periodic-sdu-software-20261116-r1`；提交号见其 `release-binding.json`。

下一原生接入必须先明确：标准头及 SDU字段由谁生成、哪些外层已由硬件处理、接收
在哪个边界得到字段。若采用软件适配，需在原唯一Controller owner同时处理实际帧
起点、align4、块界/MIC、长度换算、原地址恢复和安全退休；完整开销再接既有planner。
若硬件负责则配置/读回并消费其真实身份，不能重复填头。没有这个门禁，不往当前
EM原地址前写值，不把纯PCM伪装成framed输入，不改wire、r1、缓存或credit。

本轮没有重解释既有PDU预算单位，也未机械替换旧+7；其与完整实际封装的统一仍是
后续接入项。最终WS63正式标准身份/分段重组、真实PHY安装、AUTO、安全恢复、持续
PCM、高格式低时延、普通SLE、第三方及M0～M5仍未完成。E310按用户选择保持接23121309。


`19a1214c` 的原818/819、1193工具、两个控制SDK与16次正式core/sink记录仍保存在
`periodic-body-software-20261116-r1`，本节后继没有改写历史。新增1307/2748数值是
低层重组callback的主机测试用例数，包含0B SDU；不能充作板端应用有效PCM计数。
正式core/sink仍单独为上述16次，身份/传输/时钟与控制完成仍为明确夹具。

## 整SDU、实际TX owner与原厂构造器组合（ca722221后继）

复用 `native_tx_contract.py --case-set periodic-body --profiles plain secure`，
同一隔离链接中执行实际 `audio_iob_frame.c`、`ws63_native_tx.c` 与017a版本原厂
init/prog/fill/dataid四个函数，不新增生产发送入口。原厂四个代码section与archive
逐字节相同，QEMU逐指令记录构造入口及EM访问，独立Python固定头/数据切片核对全部
捕获body与28B TXPD。这比单独验证codec更进一步，但输入仍是**明确的测试适配体**，
不是对WS63硬件责任已经作出选择。

```text
只读完整SDU → 实际SDU编码C → RAM中的标准周期body
  → 实际native submit/owned align4复制 → 原厂TXPD构造/原列表发布
  → 测试捕获的仍持有body → 实际decoder → 借用的纯业务视图
  → 退休夹具 → 实际Host take/credit归还 → close/原节点地址恢复
```

| 测试输入 | body头／长度 | plain／MIC-query开启时TXPD长度 |
|---|---|---|
| 320B完整SDU，ordinal13 | `00 0a 0d`／323 | 323／327 |
| 640B最大SDU，每片240B，ordinal7，首/中/末 | `82 07 07`/`84 07 07`/`06 05 07`；243/243/163 | 243/243/163；247/247/167 |
| 实际1B，固定三片中的末片，ordinal31 | `06 00 1f`／3 | 3／7 |
| 1440B完整SDU，ordinal13 | `00 2d 0d`／1443 | 本节历史native-v1的1440上限在OPEN明确ARGUMENT拒绝，无描述符；后继v2单独记录 |

这些是不同新VM中的选定片构造，不是实际一组内三片调度/自动分片；不会把640或1440
配置编码成功写成可用能力。MIC查询为夹具，**没有执行AES/MIC或无线编码**。N仍只计
业务数据；上述TXPD数也不是完整PHY长度，没有直接送进既有airtime/planner。

测试EM块从512开始，原数据地址514，最终body地址516（4对齐），PCM视图在519。
前四个合法字节保持A5，未向P−2写值；后继所有权仍指body起点，不把PCM起点塞进PD。
构造器只写既定描述符/队列RAM，不填第二份头。该地址与此前实物0x72e8不同，不能
跨证据替换。接收只对测试捕获body作真实C拆头；未执行native RXPD、正式回调或sink，
不能把先前16次core/sink与本轮17PD相加写成一条已验收的端到端无线链。

330B块边界对照中，plain的323B body通过；MIC-query开启时327B加align4后容量不足，
OPEN返回UNSUPPORTED，已取的第一个节点恢复后释放。1443超API上限则分配前拒绝。
两者是不同拒绝原因，未扩大pool、credit或EM块。已支持的queued取消、在途close返回
BUSY并持有、真实owner take后复用、pause/resume、最终close均核对原地址恢复。

实际结果：新periodic-body **20/20场景、17次原厂PD构造**；由于公共driver/探针修改，
另跑旧ownership plain/secure **50/50场景、23次PD构造**。
工具回归1200项通过。没有本轮新主机完整模型、SDK构建、板端/RF/长测；原819/820、
SDK两个控制及dd5两板原FAIL保持原身份。生产C/H、component.cmake及SDK输入未修改，
只有不链接到板端的测试探针、工具与文档变化；不能把QEMU ELF称作SDK固件。

新证据：`periodic-native-contract-20261116-r1`、
`periodic-native-ownership-regression-20261116-r1`，统一SHA索引和提交绑定在
`periodic-native-software-20261116-r1`。工具依赖和完整复现命令见tools README。

当前原生接入仍有具体未闭合接口：老WS63初始化/SED是否选择硬件封装/剥离，以及
在哪个实际RX边界取得标准SDU字段。选定原厂create把368B env清零；init将传入配置
的角色/PHY/计数等搬入env，init_sed再写SED。尚未在这条选定初始化中确认标准适配
模式或头长入口；env264/265两个consumer不能代替这个证明。ACB同偏移和参考芯片
H2/H5不移植为WS63枚举。E310保持用户指定的23121309接线，本轮不访问板或RF。

后继优先继续此具体配置/生产者追踪与有界实际字段读回；确认责任后才在原唯一owner
接入标准body、长度/MIC/地址及RX拆头身份，并统一预算、正式交付与消费。现有纯PCM
入口、align4/EM源拒绝、r1/cache/credit和安全保护保留，M0～M5仍ACTIVE。

## 原生初始化与ICB入口核查（5c11b3c1后继）

`audit_iob_abi.py --framing-only` 的version2保留20个独立原厂函数section及原ROM/ELF
边界。新增直接指令事实，不能升级为硅片行为或完整间接alias证明：

| 入口／位置 | 已确认事实 | 不可由此推断 |
|---|---|---|
| `hci_if_gle_rx_iob` +0xa/+0x3c/+0x40/+0x44/+0x4e | 读取HCI长度及输入指针，分配/复制，再调用ICB consumer | 不是空口RX拆头，也不是可直接复用的完整ISO sender |
| `hci_icb_data_alloc` +0/+2 | 长度转给`dts_malloc`，不是EM节点分配器 | 不能把函数名ICB当作完整Controller排队 |
| `hci_gle_icb_received` +0 | 唯一指令是`ret` | 原厂该入口未完成native提交/封装；不能把API进入当交付 |
| `evt_task_gle_iob_create` +0x48/+0x62/+0xb2/+0xdc | 分配368B env、清零，先init，再create_es_task | 不证明后继全部写者或自动头策略 |
| `...init` +0x3a..0x46 | 输入+62/+63复制到env+60/+61 | 不能把这些PHY编码改称周期/非周期模式 |
| `...init_sed` +0xe/+0x24 | 196B SED清零，再委托config_enc/update_sed/init_link_param | 不能从清零推导所有硬件reset值 |
| `...update_sed` +0xa2..0xce | env60低2位到SED168 bits11:10；env61低2位到SED154 bits14:13 | 不是已确认的同步适配头长或硬件封装选择 |
| ACB `process_rx_content_isr` +0xa0/+0xc2/+0xca/+0xce | RX长度减2，读块首字节的bits2:1，装入HCI分段标志 | 仅证明ACB的软件拆头，不能照搬到IOB或做RX skip2 |

目前WS63组件在原init_sed之前按已选PHY设置env60/61与env62/63，原初始化后再安装
并核对PHY/安全/map。这个hook没有已确认的独立标准周期头配置，不得把PHY帧型与
同步适配帧格式合并解释。dd5四份首TX记录的env264/265均0；它们的两个consumer仍
只是PD18分支和MIC-failure终止分支，不能据零值或相同ACB偏移反向命名模式。

此前QEMU composition的固定SED168=0x800，所以原厂PD18低6位为2；dd5实际GFSK首
样本SED168为0、PD18低6位为0。旧组合通过没有覆盖这个实际控制值，更不能充作
真实模式安装/空口头的验证。这是后继组合需要显式覆盖的控制输入差异，不改写旧
20/20或75场景身份。最终body首地址/PCM地址仍分开，不因这两个控制值猜头长。

所查Host同步入口走选定ACL打包、Controller ICB consumer是空实现、原生IOB fill
不填标准body、原IOB RX内容仅free，这些事实共同排除了把封装委托给某个已有API
的做法。**当前适配器仍缺少已启用的标准body/SDU处理**；尚未证明硬件是否额外插入
或剥离，不能将“CPU未实现”写成“空口漏头已证实”。后继仍由现有Controller adapter
唯一负责接入，不另起第二条HCI/IOB sender。

12项选定审计测试和1202项完整工具测试通过；没有新生产代码、SDK、QEMU或设备运行。
新证据`abi-periodic-mode-20261116-r1`与`periodic-mode-review-20261116-r1`保存命令、
哈希、全部选定section及边界。初次反例暴露SED168读指令漏核，已增加该读指令检查；
另一个反例替换到了更早的HCI元数据读，已精确限定真正的`lbu`头读取。原失败日志保留，
未放宽检查。跨库同数值偏移、任意间接写者、硬件自动封装/剥头和标准字段读回仍未证明。

## 原生输入字节与业务SDU上限分离（3a14f530后继）

确认并修复了实际C中的单位混用：私有 `ws63_native_tx_open(maximum)` 把不带语义的
原生输入上限与公开PCM固定池的 `AUDIO_MAX_SDU` 相比。该owner实际只复制传入字节、
保留两个EM块并按原厂TXPD构造，既不占用公开PCM池，也不替调用方判断标准封装。
因此头责任尚未确定时仍可正确修复**存储边界**，无需猜硬件模式或增加固定头字节。

`WS63_TX_NATIVE_INPUT_VERSION=2`：参数名明确为`max_input_bytes`，早期参数范围是
1..2047（已核实TXPD长度字段宽度），真实准入继续要求input+适用MIC≤2047、两个
分配块各自的headroom/align4/容量、完整EM范围、实际父/子安全与代次、资源与owner
全部有效。不能把2047写成可支持的业务包长：当前1532B实物块及MIC/对齐还会进一步
限制，格式、时隙与业务准入仍独立。MIC变化、提交失败、取消及在途资源保护未删除。

```text
业务SDU最大值 → 公开池/能力/格式/协议及业务planner（未放宽）
                 ↓ 已核定责任层才允许确定native输入
原生输入最大值 → 11bit描述符 + MIC + 两个实际EM块 + align4/所有权
                 ↓
TXPD长度 = 本次原生输入长度 + 适用MIC；不是完整PHY长度
```

没有新生产封装分支、私有控制字段、sender或队列；应用仍提交纯PCM，现有实际caller
仍为原320/1440等已选输入。此修复不自动把body喂给Controller、不把native容量返回
当作PCM能力。内部容量结构的旧字段`maximum_sdu`保留ABI布局，现明确表示本次open
的**原生输入**上限；`buffer_bytes`是实际可用空间，可能比请求值+MIC多一字节。
不能改用这个值发布新业务配置，真实片数/调度、头生成及接收拆头仍需原门禁。

组合测试v2真正调用实际native owner和四个原厂构造器，额外覆盖两种原始SED168控制
0/0x800，完整320body323与1440body1443、640三片中的各片、空尾N0、MIC-query、
queued取消、在途close持有、take/credit、pause/resume及原节点恢复。两种控制值
分别产生PD18低6位0/2；没有因此命名其硬件头含义。1443body现在在1532B块中得到
1443/plain、1447/MIC-query的PD长度，逐字节核对头和全部1440业务数据。一个新VM
仅构造所选片，不证明组内多片安装；MIC和传输/退休仍为明确夹具，不是空口或formal
RX/sink。QEMU报告从实际执行C的volatile写入读回input版本；历史缺字段按v1解释，
未知版本与控制值不符均拒绝，原5c11b3c1拒绝记录和原判据保留。

默认/1440池的实际C容量模型分别加入643/1443B原生输入，保持公开池不变；覆盖两块
相邻ROM式分配的不同对齐量、容量差一字节、MIC后超11bit、零/2048/65535参数的
分配前拒绝，以及外EM边界、回滚/恢复。初次断言把“实际可用容量”等同于“恰等于
请求+MIC”，新余量例暴露后改为对独立计算的真实可用空间精确检查，并保留≥所需的
硬限制；没有放宽生产容量。QEMU初次版本标记无C引用被GC，改为执行入口明确写入，
原失败保留，不用调试器补写/伪造符号。

最终验证：819/819默认池、820/820大池ASan+UBSan；1203工具测试；新QEMU40/40，
38次原厂PD构造。两个SDK控制profile secure320/MEDIA各node1构建通过。所有输入与
最终源逐SHA核对；没有新增烧录/复位/硬件/RF或正式应用交付结果。不能把SDK控制
构建称为新格式可用。旧819/820/20场景与原硬件FAIL仍保留各自源码身份。

两个新ELF中`ws63_native_tx_open`入口帧仍48B，函数大小由626增到636B：扩大原生
输入范围后，编译器必须保留MIC后2047限制的额外检查，并改变部分寄存器/outlined
偏移。不是仅一个立即数变化，不宣称整指令流或镜像字节相同。SDK中标准body函数仍
未被引用；生产原生输入仍是既有纯PCM，CPU已具备的codec没有被盲接到硬件。

选定OPEN保留量分别2864/2880B；已分配音频SRAM输入段111409/185952B、其中native
TX对象1020B，均与对应旧profile相同。它们排除对齐填充、厂商整体、动态分配、任务
栈、Controller EM，不是完整RAM预算或ROM/IRQ/security最坏栈/时延上界。第一版镜像
复核要求“仅一条立即数变化”被实际代码拒绝，失败和原脚本保留，r2按真实范围报告。

完整源/工具/命令、QEMU ELF/逐指令与EM记录、主机JUnit、SDK固件/哈希、静态审计、
首轮FAIL与独立复核存于`native-input-software-20261116-r1`索引/提交绑定；子证据为
`native-input-periodic-contract-20261116-r{1,2}`、`native-input-models-20261116-r{1,2}`、
`native-input-pool1440-20261116-r1`、`native-input-builds-20261116-r1`、两份SDK构建、
`native-input-stack-{secure320,media}-20261116-r1`及`native-input-link-review-20261116-r{1,2}`。
该修复只关闭“公开业务池上限错误充当native字节上限”，不是标准封装、逐PDU退休
汇总或完整预算完成。头责任/实际标准字段、正式native分片与周期交付、持续PCM、
安全恢复、全geometry/AUTO、高格式低时延、SLE/第三方/长测及原M0～M5继续ACTIVE。

## 自然跨界的原始RXPD身份观察（500c6ee9后继，软件里程碑）

继续核查真实身份来源，未把data-ID或局部counter重命名为标准SDU。此前四份首RXPD
中+14字值与native event相同，只有首包不够确定字段宽度/来源。因此在已有显式
`--pcm-rx-envelope` 诊断下，复用原已校验并复制载荷、尚未free的RXPD，新增
`ws63_pcm_rx_identity_capture()`：只保留首个checked copy及native event253..258，
最多8条标量记录/boot；没有reset/rearm。全部数值按字面保存：parent generation、
stream epoch、handle、角色、native base、native event、SED76、control、长度/状态、
**原始word14**及本机TCXO采样括号。word14没有已证明的标准字段名称。

记录只在第一套generation/epoch/handle/role下采集；其他代次单独计foreign，不替换
缺失窗口。选择窗口外计filtered，完全相同event/base/control计duplicate，记录满
计overflow，非法metadata、容量/指针范围、描述符不一致或时钟倒退计invalid。
这些观测不改变接收结果或应用计数；未完整采到各事件不能宣称跨界观察通过。只读
caller-owned72B RXPD中的少量标量，不追描述符中的地址、不复制第二份PCM、不新建
队列/credit/任务、不在ISR输出或运行应用逻辑。新增数据不含SED key/IV。

用独立`RXPD_IDENTITY_SCOPE/ROW/STAMP`冷输出，避免与原正式接收统计的
`RX_IDENTITY_TIME/PROFILE`冲突。静态冷函数名`rx_pd_identity_report`也与原统计函数
分开；首次开启构建因同名函数的严格选择被拒绝，保留原FAIL后修正命名，没有放宽
唯一FUNC或capture/free校验。打印沿原媒体退休后的layout出口，仅一次。

工具metadata `pcm_rx_identity_version=1` 随现有RX-envelope选项开启；默认0。两端
必须同revision且有成对RX/TX envelope。原历史manifest缺字段按0：只保留原首包
观察范围，不补称已有跨界证据。`native_rx_identity_observation()`首先严格核对
schema、行序/槽序、代次/字宽/状态、采样时钟及计数，再把第一条记录绑定到同boot
原首RXPD/SED/PCM快照；需要253..258各一次、无overflow/invalid/saturation。数值
与native event16/low8或SED76的相同只输出`raw_covariance`，无论是否相同，
header owner、标准SDU身份和完整验收都保持false。未知word14值本身不是媒体错误。

软件验证：827/827默认、828/828大池ASan+UBSan；1206工具测试；实际C记录器输出
经独立Python parser核对，覆盖full16/low8两种合成值、缺样、重复/乱序、旧代次、
容量、overflow、坏时钟、错误首包/长度/状态和退休后封存。合成变化只验证记录与
分类，不是WS63硬件行为。四SDK通过：默认OFF secure320/MEDIA两control各39个
ALLOC段类型/地址/大小/内容及bin/sign与500c6ee9镜像相同；ON两个node的409组件输入
与最终模型逐SHA相同，实际capture在原checked payload之后且能到达原free，冷输出
只从退休report调用。默认OFF无新函数/对象或ISR开销。

ON增加480B静态标量记录。两个node的receive_descriptor入口帧208B（与原RX-envelope
相同）、新capture32B、冷report64B、layout_report96B；保留ROM/间接/IRQ未知边界，
不是完整峰值/WCET证明。新capture只在选中行读取两次时钟；活动流不逐帧printk。
首次镜像复核误要求非ALLOC debug段也相同，已保留失败并按实际39个ALLOC及bin/sign
完成严格字节比较；没有把源码行号变化当作运行镜像变化。

软件证据在`rx-identity-software-20261116-r1`，含原/最终模型、构建/拒绝、所有源码、
工具、固件哈希、链接/静态开销及独立校验。软件提交前未烧录/复位或运行硬件。
后继只做预先固定两角色各一轮secure320/10ms、3秒实际源/45秒观察，沿原授权和边界
检查，不因缺样追加重试。不改PCM/r1/2ms/cache/credit/无线时隙，不改E310 RX2仍接
23121309的物理状态。这一观察仍不是标准封装或正式SDU字段接入的完成声明。

## 两板自然跨界结果（2026-11-17，沿用20261116预置工件编号）

源码/固件为`c4d33483a36a2981b19a2eeb21e112d1d1acc351`，严格执行预置两轮：
G301/T305、G305/T301，各3秒源配置、45秒完整观察，无追加或挑选重试。只操作授权
23121301/23121305的应用区及nRESET；UART占用核对为无，J-Link带前导零的序号已
归一核对。E310 RX2仍接23121309，未操作该设备或改射频/音频模块/分析仪接线。

四个接收方向均得到首checked copy加253..258各一条，共28条，invalid/overflow/
saturation/foreign均0，首条逐字段/时钟顺序绑定到同boot的首RXPD/SED/PCM快照。
六个窗口值均为253、254、255、**256、257、258**，与同记录native event和SED76的
完整数值相同；与low8比较在跨界后三条不相同。control只观察到0或256，其移位后的
data-ID均0。BN1/FT1下没有覆盖非零PDU序号、多个SDU或真实分段。

这排除“整个word14就是字面标准8位组编号”的用法，不证明其具体生产者，也不排除
Controller把空口字段扩展成内部计数。不能直接取word14或其low8冒充已确认的线上
group/SDU；没有据此改动receive_identity或正式接收策略。完整标准SDU字段与头生成/
剥离仍未闭合，参考芯片的偏移/字段语义仍不得直接移植。

| 发送→接收 | 本地TX接受 | 正式回调＝内容正确消费 | native暂停未复制／Host stopped | native RX错误计数 |
|---|---:|---:|---:|---:|
| G301→T305 | 300 | 300 | 0／0 | 0 |
| T305→G301 | 305 | 301 | 2／2 | 0 |
| G305→T301 | 300 | 300 | 0／0 | 1 |
| T301→G305 | 305 | 301 | 2／2 | 1 |

总计1210提交、1202正式回调/消费，内容错/重复/补零/公开提交拒绝/ISR回调均0。
1210 TX全安全退休、Host take/credit回2，结果仍全UNCONFIRMED；不能当作空口ACK。
两个native RX错误只保留原始分类，不命名CRC/MIC或等同于丢包。1202次回调均为
任务上下文，均为原320B纯PCM；标准适配体入口没有被本实验偷偷开启。

计数链：1210 owned descriptors均free；4个native-paused未复制，1206份复制全部
在Host退休；4份被service的stopped入口拒绝，1202份进入原重组/正式应用并消费。
这解释8的**计数差额**，没有那8次的逐SDU序号证据，不能宣称逐帧尾部归因已完成，
也不能将8命名为空口丢失。正常STOP有20份已正式交付尾帧，全部沿原时间轴排空，
无尾帧取消/过期；最终路径/池/借用/RX队列/PD/buffer归零，map/事件/资源/有限安全
回收观察均通过。正常流停止和数据路径RELEASE分开，未用重置伪造停止成功。

实际源first-to-last为2.989724～3.039943秒；45秒不是持续PCM时长。新采样的本机
括号3～9us，只覆盖其中原始读/时钟，不含函数外或所有入口开销，也不是纯CPU/WCET。
Host任务8192B，四板端峰3448/3620/3448/3448B，仅此两轮工程观察，不是异常/ROM/
加密/IRQ全路径上界。没有跨两端TCXO直接相减或外部仪器校准。

本轮是untimed320控制对照：manifest `pcm_service_timing_experiment=false`、
`pcm_receive_budget_version=0`、`pcm_clock_deadline_policy_version=0`。因此零补零/
rx_late并不证明r1周期交付或2ms门槛通过；1202帧time quality均为LOCAL，校准verified
为0。本地RX到消费最大约68.1～68.8ms也不是源生成到消费E2E，不能据此判100ms或
既定高格式低时延目标通过。两轮原control均FAIL，每板原七项false完整保留，未修订
验收器迁就本轮。不是持续运行、普通SLE全面回归或加密/恢复/标准配置认证完成。

原始UART、选定boot的4份SHA、PD/SED、计划/flash/reset/固件身份、独立结果与原FAIL
在`rx-identity-hardware-20261116-r1`，131项原始索引SHA
`e8e7a7f7344478170b89497db4b1f0df98393550df732aeb877ae8284a46fcc5`。
补充`tail-count-accounting.json`明确计数/逐帧证据边界，post-review索引绑定原索引，
不覆盖原始结果。当前G305/T301已正常STOP/RELEASE并静止，仍运行c4d33483诊断镜像。
下一标准接入要继续核实body责任/真实SDU字段，并恢复正常协议交付/预算验证；不能
用该raw元数据代替标准拆头，也不能把本轮窄观察升级为M0～M5完成。


## 独占前置区标记的软件里程碑（2026-11-17，接续dbb31654）

用户维持E310 RX2接23121309，本轮只做软件核查，未烧录、复位或改接。当前实际入口
仍提交纯PCM；已检查原厂构造器直接使用节点地址。CPU路径没有填标准周期body，
但不能据此判定空口遗漏：Controller/硬件是否生成或剥头及真实SDU字段仍待闭合。
旧48000a00快照取于构造后，不能当作发布前的直接证据。现有align4、EM源拒绝、
原地址恢复、MIC容量、安全代次与真实退休不撤销；标准body编码器仍不自动接入原生。

新增默认OFF的 `--pcm-tx-prefix-marker`，仅fresh secure、aligned、<=640B、现有
TX-envelope隔离入口可构建；排除旧unaligned及1440实验。两个确切独占块各4字节，
首次成功open一次性使用，停止/重开不重置观测。不是标准头，也不是PCM业务字段：

```text
RAM buffer node+4: 原 block+2 → 独占期间 block+4 → 安全释放前恢复 block+2
EM owned block: [原保留区4B / 诊断marker] [纯PCM320B] [已预算的可选MIC空间] [...]
                ^ block                  ^ P=block+4，最终TXPD仍指P
slot0 marker = d3 6c a5 5a；slot1 marker = 2c 93 5a a5
```

`ws63_native_tx.c`是唯一写标记者。最后live/security复核、两个块及PD互斥/边界/类型/
地址/stride/MIC/空原生队列全部验证后，在原IRQ锁内、`path.active`发布前保存并写入。
不改变业务/原生长度，不写P-2猜测头。原厂构造后、原START后仍用现有envelope采样。
close须无env/LM、无drain、所有slot FREE（包括Host take），再复核全部块身份，保存
退休字节、恢复原4字节并读回，随后恢复节点原地址并交给原分配器。任一几何不符
保留资源并报DATA，不清零强退；诊断字段不发credit、不改变UNCONFIRMED。

冷出口 `TX_PREFIX_*`只输出已静止标量；无ISR打印/新队列/新增任务。每boot两块、
每块before/marker/retired/after各4B；无重置重采接口。原envelope/原PCM判据保留。
`tx_prefix_evidence.observation`检查typed版本、全记录/顺序、范围/互斥、会话/首构造
绑定及恢复；退休字节改变单独报告。原envelope未改变前后字节的检查未放宽，缺证据
或不安全恢复仍失败，不把标记变化解释为标准头。原始FAIL与新观测分开。

软件验证与边界：
- ASan+UBSan主机847/847，1440B池ABI848/848；工具1212项。两个块正常发送、排队
  取消、分配失败、非法几何零EM副作用、旧代次/ISR、DONE未take、节点/stride/PD索引
  破坏保留资源、修复夹具后重试、外部写者夹具及重开不重置均覆盖。
- actual C + 原厂四个RV32构造器QEMU共20用例/16次PD捕获；两组plain/MIC-query
  夹具均保留marker、原长度及完整320B模式，并恢复原前缀和node。原厂构造器指令
  未改；分配器/时钟/MIC查询/列表/退休仍是夹具，不是AES、调度或RF证据。
- 四SDK：secure320 OFF node1、MEDIA OFF node1，marker ON node1/node2。OFF两个
  对照各39个ALLOC段(type/address/size/content)及bin/sign逐字节与c4构建相同。
- ON新增静态输入prefix_trace=60B；选定函数入口栈open80、close48、geometry16、
  冷report48、getter16、layout_report96B，与编译器.su交叉核对。不是完整Host峰值/
  IRQ/ROM/WCET或全机RAM上界，本轮没有硬件栈水位。

首轮主机FAIL来自旧构造夹具固定要求首字节0x63，与本轮伪随机输入不符；夹具改为
显式期望首字节，新增用例仍逐字节验证320B。早期冷报告测试main重定义和局部生命周期
测试错误地先撤销live造成CANCELLED亦保留，不改生产结果来满足测试。全部失败日志
在软件证据索引中，没有改写首轮报告。

复现（不访问设备）：
```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/native_tx_contract.py NEW_RV32 --case-set prefix-marker \
  --profiles plain-prefix-marker secure-prefix-marker \
  --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 \
  --probe-dir artifacts/ws63-sle-registers-research-20261028/qemu/worktree/scripts
```
SDK每个`driver-command.json`保存准确构建命令；ON是原secure320/RX-envelope参数再加
`--pcm-tx-prefix-marker`。Python/QEMU仅本机执行；SDK命令只构建，不烧录/复位。
证据：`prefix-marker-software-20261117-r1/index.json`绑定模型、四SDK、QEMU、链接/
栈复核、正式工具/文档及原失败；`release-binding.json`在提交后记录实际源码commit。

下一判别是安全边界下对两个已独占块关联before→构造→START→retired→restore以及
同次纯PCM正式回调。尚未执行，不把QEMU保留marker称为硬件头部生成者已确定；更
不能仅凭标记消除298/300、UNKNOWN、补零、Host迟到、安全恢复或高目标失败。本项
不新增长期前置阻塞，其余已可独立推进的协议工作保持M0～M5 ACTIVE。


## 前置区四轮实板判别（2026-11-17，固件b17fd794）

接续上节软件候选，而不是重复fc639旧unaligned/align4实验。fc639已直接捕获过旧
P-2=4800并与同包RX错位匹配；本轮新增的是**发布前**的合法原字节、主动标记及退休
恢复，仍全程保留align4。先补OFF node2 SDK，与c4 node2的bin/sign相同，源码411项
对应b17提交；其余构建沿用已冻结软件胶囊。两板原实验已终态，无UART持有人；
常驻WS73E进程和23121309不动。只操作授权301/305的应用区及各自nRESET。

在首个设备操作前冻结4轮ABBA及driver SHA：A/G301、B/G301、B/G305、A/G305。
A为原版，B仅开启owned-prefix marker；全部fresh pair、双向加密320B/10ms、60ms
缓存，3秒源配置、45秒完整观察。不改载荷/长度、无线、r1/2ms、credit或验收器；
无追加、无缺样重试。四轮均正常STOP/RELEASE、map/event及资源退休门禁通过。
最终为A原版G305/T301，已正常静止；本轮未进行逻辑分析仪、外设或音频RF测量。

B两轮四端的实际布局均：EM32768，stride1532，块29412/30944，原节点地址各块+2，
实际发送起点各块+4（29416/30948），首PD为7900或7928、PD24长度324。slot0首次
构造后及原厂START后前缀均d36ca55a；两个owned块退休前各为d36ca55a/2c935aa5，
恢复后与发布前保存值逐字节相同。seeded/restored均3，faults均0。发布前原值为：

| B轮/设备 | slot0原字节 | slot1原字节 |
| --- | --- | --- |
| G301/301 | 50000a00 | 48000a00 |
| G301/305 | a8000a00 | 48000a00 |
| G305/305 | 48000a00 | a8000a00 |
| G305/301 | 48000a00 | a8000a00 |

每轮均通过共同OPEN/首event/live-map、native base+当前PDU ordinal唯一配对同次首TX/
RX，再逐字节验证320B并绑定首正式回调SAMPLE；不混用native/RX epoch或相邻包。
B首包在标记可见时仍得到完整业务PCM，没有跳过两字节、修改期望或缩短业务载荷。
这里8块是独占/恢复的覆盖数，不代表8个地址都逐次捕获了实际发送；完整首包关联
仅覆盖各端slot0。slot1每次program、明文硬件标记、旧unaligned标记跟随、MIC失败/
多片/多SDU/其他PHY仍未覆盖，不用QEMU夹具补成实板通过。


**直接结论**：这些快照中的4800…等是分配器交出块时已有的字节；在本次aligned/
secure320、env264/265=0的选定路径，不要求它们保持特定值才能交付首个320B PCM。
原构造后/START后/退休采样未观察到marker被改写。标记及原字节均不是标准头。
这不证明Controller/硬件从未读取或瞬时写回该区，也不证明空口没有自动生成/剥离
标准字段。不能由此删除align4、全局宣称DMA低位规则，或直接在P-2/P-3填软件头。
CPU前置区与真正空口封装仍分开；标准body/SDU字段责任门禁不解除。

| 变体/G | 正式正确回调=数字消费(G,T) | 补零(G,T) | native错误(G,T) | 无credit拒绝(G,T) |
| --- | --- | --- | --- | --- |
| A/G301 | 290,298 | 9,2 | 8,2 | 0,2 |
| B/G301 | 302,300 | 0,0 | 0,0 | 0,0 |
| B/G305 | 292,295 | 9,5 | 5,5 | 0,4 |
| A/G305 | 298,299 | 3,1 | 2,1 | 0,1 |

共2412本地TX接受、2374有效任务回调/正确消费、内容错/重复/ISR回调0。2412全部
安全退休+Host take，结果仍全UNCONFIRMED；不把sent0/tx_error当成空口全部失败。
41个已正式交付尾帧全部按原轴DRAIN，尾帧取消/过期0。八端均credit2、公开池/借用/
RX队列及原生PD/buffer退休平衡；有限安全回执通过，不宣称所有MIC/重放/恢复覆盖。

计数链：2390份owned RX均free，8暂停未复制，2382复制均Host退休，再有8 Host
stopped，2374正式消费。TX接受到native RX offered的差额22仍UNKNOWN，不命名为
空口丢包。八方向的补零总数29在数值上等于7无credit拒绝+22UNKNOWN；另16次STOP
边界未交付（8+8）独立记录。没有逐SDU身份关联，**不是29次补零逐帧归因完成**；
23个原生错误描述符也没有被证明与22个缺口逐一对应，更不能命名CRC/MIC/flush。
B/G301有限短测较好、交换角色仍有缺口；不据此宣称marker改善/恶化传输或99.9%通过。

八源实际首/末生成跨度2.989356～3.049813秒；45秒不是持续PCM。所有构建均
pcm_service_timing_experiment=false、receive_budget/deadline_policy版本0，所以不
验收r1/2ms周期准入/派发；LOCAL时间不能给出校准E2E。Host8192B阶段采样峰值最大
3892B，低于当前7KiB工程余量门槛，但不是冷输出后全调用链/异常/ROM/IRQ上界。

四原control均FAIL，每端原七项false不改；无STOP/START复用、加密负面、完整SLE、
外部校准或长测通过声明。当前软件body codec/重组C组合与真实WS63标准入口仍有
责任缺口，不把此次前置区判别升级为正式标准SDU分段/拆头或M0～M5完成。

证据：`prefix-marker-hardware-20261117-r1/`包含冻结计划/driver、8份selected UART、
每轮固件/flash/capture身份、原FAIL和独立分析。原始1098项index SHA
`631eed0e37f6620723aa8fd85288e538efbe5c96b292cc9fe505d32adb0da5ba`不重写；
`count-accounting.json`及其driver、后继说明由post-review-index另行绑定原index。
复现入口为胶囊plan/capture-driver与各build的driver-command，正常分析仍复用：
`pcm_session_evidence.py --rx-envelope CAMPAIGN`。离线读取不烧录/复位；四轮执行命令
已记录，原始证据可独立验SHA。release-binding分别注明实际固件b17与说明提交。


## 同ISO安全重启后继（2026-11-17，d1e36fec）

两固定角色各两段320B/10ms PCM，正常STOP DRAIN保留ISO和crypto owner，再START
继续原native counter/PD/EM资源；最终RELEASE归零。804正式正确回调/消费，38尾帧
DRAIN，825安全退休全UNCONFIRMED。新增四边界记录是本地身份/计数器连续性证明，
**没有**把它当作标准SDU号、nonce、线上头部或Controller自动封装证明。

唯一补零方向累计200TX/200offered/200正式，原因仍UNKNOWN；21个STOP边界差额
独立计数，原总FAIL全部保留。无E310改接或音频RF、无新QEMU/标准模式打开；纯PCM、
align4、MIC预算、EM重叠拒绝和安全退休保持。完整封装责任接口继续核查，暂不写
猜测P−2/P−3或RX skip2。详secure-pcm-entry.txt及retained-restart-hardware-20261117-r1。


## 完整SDU多片接入的原子接受基础（2026-11-17，继84692d88）

本里程碑补齐已确定的软件所有权缺口：现有单PDU提交只对一次复制/发布负责，不能
把两次独立调用当成一个完整SDU的原子接受。复用同一个`ws63_native_tx` owner、
两块EM、两张TXPD和两个credit，新增私有`ws63_native_tx_submit_pair()`。这不是
第二套HCI/IOB sender，不负责生成标准头，也不把BN2写成可用的板端音频能力。
现有320B及timed1440调用入口没有改用它，标准头责任门禁仍保持。

```text
完整业务SDU（公开池仍唯一拥有）
 → 既有shape/SDU encoder：标准首/末适配体（仅边界已知的组合测试）
 → 同一个native owner的两PDU原子接受
 → 原producer/原厂构造器/各自PD和EM引用
 → 两次真实owner return + Host take
 → 上层才能结束一个SDU（本轮合并者仍为明确测试适配器）

构造后的两body（测试transport）→ 实际拆头/编号/分段校验
 → 原固定池完整重组 → 任务回调 → 正式core回调 → 数字sink
```

一次调用只接受恰好两份**不带解释的native输入**，要求原生BN2/FT1、两个槽均FREE、
唯一ticket、同一source generation/generated/deadline、有效owner/安全/容量。先检查
整个向量、全部地址/长度及资源，再在单核IRQ排除下复制/发布；最终时钟不倒退且
未到期限才同时提交两个计数/order。失败不发布任何PDU，不产生ticket/完成/credit
债；复制或最终检查失败可能留下FREE私有EM字节，不能谎称整个EM逐字节未变。
容量/非法指针/EM或私有Controller RAM别名等提前拒绝则完全不触碰EM。没有释放原
地址、强清在途引用或把失败改成成功；MIC/align4/块界/源重叠保护仍使用原实现。

原生接受、实际program、资源退休、空口结果及对端交付继续分账。两片可因运行期
期限/安全变化而只program一片；这不撤销已经接受的另一片或伪造完整SDU成功。
每份DONE必须由Host take后才FREE，公开SDU/credit不能因第一份退休提前完成。
新模式与原FIFO/group-bound在一个open内互斥，STOP/START不重置；取消后某组只用过
部分quota时，新pair等待后续完整quota，避免一个pair消费两个不同组的余量。
这仍不是完整的标准collection窗口/指定group提交、重传或SDU结果聚合实现。
未来标准adapter必须证明这些条件和实际framing模式后才接入；原生只支持最多两份，
不能据codec的15片语法上限增加native容量。

实测的软件单位契约：320B纯PCM，以160B有效数据固定两片，标准body分别为
`02 05 00 + DATA[0:160]`、`06 05 00 + DATA[160:320]`；各163B，N只计160B业务数据。
测试owned body起点516/2048均align4，PCM视图在519/2051，不向P−2/P−3填值。
原厂构造器TXPD长度plain163、MIC查询开启167；不是完整PHY长度或实际AES/MIC执行。
两body合计326B/有MIC查询时PD长度合计334B，不机械替换planner的+7等既有开销。
MODE仍未获硬件证明，配置/能力/airtime/AUTO不得据此开放多片能力。

验证分开报告：

| 验证 | 本次范围及结果 | 仍为夹具或未执行 |
|---|---|---|
| 实际native C两PDU接受 | 新增58个plain/secure/checked模型；满槽、非法第二输入、时钟/复制/发布失败、第二片部分复制失败、取消/在途持有/两次take、部分组及FIFO模式隔离 | 分配器、时钟、原生构造/退休与安全 |
| 单条完整C组合 | plain/secure×两角色数据，共4次正式RX回调及4次正确数字消费；完整320SDU→实际编码→pair owner复制/producer→逆序拆头重组→正式core/sink；第一次take不释放公开SDU，第二次才一次tx_done；投递前原EM已可安全复用 | 构造器、transport、native return和正常控制完成，SDU完成合并适配器 |
| 原厂RV32组合 | `periodic-pair`28/28、32次原厂PD；同VM两片/链表/数据id、真实codec及重组8次低层回调，含取消、deadline、STOP/START、BN1拒绝，SED168=0/0x800两种既有控制输入 | allocator/clock/MIC查询/get_base/cal_base/flush/list/return，未执行RXPD/硬件调度/密码/应用sink |
| 旧RV32回归 | ownership50/50(23PD)、periodic-body40/40(38PD)、prefix20/20(16PD) | 原范围不升级 |
| 最终主机 | 默认950/950，大池951/951，ASan+UBSan | 非板端/长测 |
| Python工具 | 1219项（focused14）；双PDU逐字节、构造入口/EM访问、长度和退休缺证据均拒绝 | 不操作设备 |
| SDK | secure320 node1/2、timed1440 node1、plain restart node1四构建通过 | 新pair API被GC，当前板端未启用；新固件未烧录 |

138个最终QEMU场景共109次原厂PD构造，不把4个正式core回调与8个QEMU低层回调
相加成无线成功。原厂4个section与017a archive逐字节同一；实际执行了编解码/
重组/native及原构造器指令，非全Controller仿真。参考Hi3322/Hi3372的完整数据流，
没有移植H2/H5、枚举、单位或位号。标准字段、原生输入与资源语义各自保持边界。

首次模型8/924 FAIL是拒绝测试未恢复其故意损坏的输入、却再次期待成功，保留原
记录；仅修正夹具，保护没有放宽。首个QEMU链接FAIL是所选默认libgcc为soft-float，
与原厂ilp32f不匹配；改用本机匹配的`cc_riscv32_musl_fp/.../libgcc.a`，SHA
`fb3e3ff06604f9d5f6bd2a30d41d80f99e748c931f18655e1046bc4080261694`，严格linker ABI
检查保留，没有no-warn-mismatch或改厂商flags。下一轮28个C断言全过但独立审计
12个FAIL，是把`0xa5a5 & 0xc000`算成0xa000；实际为0x8000。已复核原fill的
0xcfff/0xf000掩码及dataid低5位写入，修正算术并重新执行，旧FAIL不改写。

SDK链接/栈/内存：四profile中pair函数未被引用、未链接，新标准framing没有暗中
启用。原producer入口保持baseline80B、timed1440为128B；原single-submit96B；
pair编译器报告96B但这是未链接object的入口，不是板端实际栈水位。QEMU执行中
pair96B/secure producer112B、push_framed96B/poll_timed128B，均非完整峰值。
四SDK音频SRAM输入（含只读，非整机RAM）分别111163/111163/172232/106902B，
可写111135/111135/172204/106874B，与各自旧配置完全相同，无新生产静态owner/
PCM池/credit/任务/堆。8KiB/7KiB工程余量不变，未取得新硬件水位/延迟界。

四SDK的219项板端输入与最终源码一致。两个secure320冻结全树时尚未加入最后FIFO
回归用例，只有host CMakeLists/test_native_tx_pair.c与最终host树不同，已明确列出；
不将其说成全树逐字节一致。完整415源项的最终模型、所有ELF/hash/命令/原失败在
`native-pair-software-20261117-r1/`，详细核查在`native-pair-link-review-20261117-r3`。
release-binding在提交后记录真实源码commit，保留84692d88+dirty的构建时身份。

复现（根目录，不接触设备）：
```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/native_tx_contract.py NEW_RV32 --case-set periodic-pair \
  --profiles plain secure \
  --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 \
  --probe-dir artifacts/ws63-sle-registers-research-20261028/qemu/worktree/scripts
```
旧组合用同工具的ownership/periodic-body/prefix-marker；SDK准确argv见各manifest。
本轮无板端烧录/复位/RF；板仍为d1e36fec/G305/T301正常静止。完整标准framing责任、
collection/SDU结果聚合在实际adapter的接入、周期交付/绝对播放/逐帧补零、加密恢复/
SLE/发现/实际AUTO/高格式低时延及M0～M5继续未完成，不以软件组合关闭goal。

## 两片SDU的接收时刻、组窗口与原生counter绑定（2026-11-17，接续f4ee45f9）

本段为同一整改的小里程碑，不另建发送器或放开板端封装模式。对齐/EM源重叠、MIC
容量、原地址恢复、真实退休/credit的保护保留；没有向P−2写同步头，没有RX skip2。
E310仍接23121309，未接音频板；本轮软件证据不能关闭硬件自动封装/剥头责任。

新增 `audio_iob_collect_pair_at()`：复用既有周期时间与条件时钟投影，但请求显式
给出BUSINESS字节几何，调用TX/RX共用shape核验一SDU/两片、BN2/FT1。协商wire的
PDU max仍用于既有wire/PHY预算，不能当作本codec的每片业务容量。时间模型不会证明
body→native→PHY的长度映射/容量/责任层，也不会独自授权配置。其它几何保持拒绝。
wire SDU必须等于业务几何最大值；测试改变wire PDU字节数而不改变业务分片/窗口，
防止把这两种长度重新混在一起。

```text
完整SDU接收区间（所有者确定边界、会话和时钟域；不等于生成时刻）
   → 指定逻辑组 + 已核实的组/原生counter锚点 + 条件时钟样本
   → 该组唯一opening/cutoff（Host晚处理不得改选新组）
   → 同一native owner原子接受两片（复制、发布后仍须在原窗口内）
   → 第一/第二片分别绑定精确wire PDU counter
   → 原厂构造器 → 两次真实退休/Host take → 上层才能聚合一次SDU完成
```

`wire.instant`对应`group_origin`；独立的`first_pdu_origin`是该锚点组的首个native
wire PDU。目标为`first_pdu_origin + 2*(group_counter−group_origin)`，并不是把组编号
直接乘2，也不是描述符base、nonce、公开ticket或跨会话音频序号。组和PDU锚点必须由
正常接入层确认。支持显式重锚、30bit无线时间回绕；39bit native counter禁止回绕，
最后允许首PDU为2^39−4，给两片wire及两个不同的descriptor counter都保留空间。
尚未提供跨参数切换的双时间线选择，旧会话/旧锚点仍由原owner隔离，不猜新映射。

时间契约：保存完整SDU的`received_before_us/received_after_us`，与后来的Host处理、
native copy及accepted分开。整个接收区间须晚于保守opening；cutoff取组时刻投影下界
减setup与下一opening下界中的较早者。Host当前时刻、两次copy完成及最终双发布确认
均不得超过cutoff；软件到期时间仍独立检查。opening相等为BUSY，cutoff相等可接受，
超过为TIMEOUT；不会更改r1、2ms门槛、缓存、credit或协商参数来消除拒绝。setup是本地
工程预算，不是标准容差。offset-only/测试零漂移仍不是已校准物理误差上界。

`ws63_native_tx_submit_pair_window()`复用既有两槽/两credit/单IRQ排他提交；窗口和
输入不得别名owner/EM。晚复制/发布拒绝不创建ticket、完成或credit债，但未发布FREE
EM中的复制字节可能已改变，不能宣称整块EM零写入。模式在同ISO STOP/START后保持，
不能混用FIFO pair与绑定pair。producer比较当前组base加实际ordinal：未来目标等待，
错过目标两片各自安全退休并报告，不移动到下一组。单片已下交后发生期限/安全故障
仍可能只编程一片；原子接受不等于原子空口发送，底层停止引用前不得强制释放。

接入仍有明确边界：本次没有在未核实模式下让正式板端发送标准body。正式native接口
是实际生产C；host组合使用实际公开core/codec/native owner/重组/任务回调/sink，但
传输、控制完成和SDU结果聚合仍是明确夹具。完整SDU接收区间在该测试中由公开复制调用
前后采样给出，时钟是夹具；这不是WS63“接入层已接收完整SDU”边界的硬件证明。
重组后的正式回调不替代空口标准SDU身份的取证；实际adapter的头责任、SDU结果聚合、
RX原生身份和交付目标接入继续未完成。

验证、准确输入身份、栈/内存与保留失败见本段后续结果及
`artifacts/ws63-audio/pair-window-software-20261117-r1/`；源提交由提交后release-binding
记录，不将构建时f4ee45f9+dirty冒充候选commit。

本阶段结果（仅软件，固定条件；原始结果不回写）：

- `pair-window-models-20261117-r4`：998/998；
  `pair-window-pool1440-20261117-r2`：999/999；均ASan+UBSan，Lsan按原ptrace限制关闭。
  覆盖严格opening/包含cutoff、旧接收时刻/晚Host不改组、30bit回绕、独立counter
  锚点、最后39bit pair、几何/代次/别名、复制/发布越窗、未来/错过组、两次退休及
  STOP/START/持有资源。实际公开core正式RX/sink每套8次，其中绑定组4次；不是无线。
- 1221项工具测试通过；新增检查缺少/篡改receipt、两次target/wire/accepted等记录时
  必须拒绝，不能只看C断言或“passed”。
- 最终五组QEMU：`pair-window-{pair-window,periodic-pair,ownership,periodic-body,
  prefix-marker}-20261117-r2`，170/170场景、141次原厂PD构造。新增窗口32场景/32PD；
  与旧pair共16次底层重组回调，非正式core/板端回调。原厂init/fill/prog/dataid指令
  未改；allocator、clock、MIC查询、cal/get_base/flush、list、传输及退休仍为夹具。
  没有AES、RXPD、modem、空口标准头或硬件播放时钟证明。
- 四SDK：`build-pair-window-{secure320-node1,secure320-node2,timed1440-node1,
  plain-restart-node1}-20261117-r1`全部通过，逐一校验417源项与最终源码一致，ELF/
  map/sign/命令/hash保留。新pair/collect API在这些板端profile没有caller，链接GC，
  不能将SDK构建说成板端分段已经启用。
- 相同配置对比f4ee45f9构建，producer入口80/80/128/80B、single submit96B不变；
  音频静态SRAM输入111163/111163/172232/106902B，其中可写111135/111135/172204/
  106874B，均不变。不是整机RAM、动态峰值或Controller EM总量。SDK object的pair
  共同helper128B、FIFO wrapper32B、window wrapper16B、collect_pair256B须计入未来
  实际调用链预算；QEMU window wrapper为尾跳转0B，helper128/producer112/push96/
  poll128B。没有把这些入口相加冒充完整峰值，没有新硬件栈水位/IRQ占用测量。

保留早期 `pair-window-models-20261117-r1` 的3项FAIL：测试先把接收时刻设到生成时刻
之前，先命中ARGUMENT而非预期BUSY；改为合法生成/接收关系后检查opening边界，未
删除生产时序检查。r2/r3中间PASS与最终r4均保留，旧FAIL未重新命名为PASS。所有
独立核查在`pair-window-link-review-20261117-r1`，索引在software capsule。

复现：沿用上节host/pool/unittest命令；RV32新增`--case-set pair-window --profiles
plain secure`，其余QEMU参数相同；旧四组继续执行。四SDK准确argv见各driver-command。
所有命令均不触碰设备。本轮未烧录/复位/暂停两板；既有d1e36fec硬件FAIL、唯一补零
UNKNOWN、TX UNCONFIRMED与其它独立问题保留。源生成到消费的校准时延、4MHz高格式/
低时延/AUTO、安全恢复、普通SLE、第三方和长测仍属ACTIVE M0～M5，未降低目标。

## SDU完成聚合接入实际service channel（2026-11-17，接续a60afe57）

原缺口：`tx_completions()`每take一个native PDU就向公开core报告一次SDU完成；一片
模式成立，两片SDU不能照搬。现由channel持有`ws63_service_tx`固定元数据，正式单片
路径也必须经过它；上节host pair pipeline中的结果聚合夹具已被这一生产C实现替换。
没有第二套发送器、载荷池、队列、任务或credit，标准头责任未闭合前不启用板端pair。

实际路径为：公开SDU ticket/generation → prepare元数据 → 原native submit → 成功
publish/零接受失败abort → 每次真实native take立即归还原生credit → 校验记录 → 全部
PDU收齐后一次公开SDU完成。记录区分native parent、公开流代次/ticket、各PDU ticket/
原生输入长度；最多两个待完成PDU的账目。PREPARED不冒充已接受，ACTIVE不能abort。
未收齐时仅保留元数据，已退休的native块/credit不为等第二片而扣留。STOP排空、再次
media绑定/START、RELEASE和stopped观察增加元数据quiet检查，不能清表伪报完成。

聚合与到达顺序无关：按PDU序选首个已知硬错误；没有硬错误但任一UNCONFIRMED则保留
UNCONFIRMED，全部OK才得OK。这是本地结果摘要，不证明空口或对端交付。取消、期限和
安全失败同样须收齐真正退休结果。未知ticket、错误parent/source generation、重复
退休、错误长度/状态、旧lease均拒绝；元数据和输出失败原子不变。身份错误进入原故障
清理，不能报告STOP成功或偷偷开启新代次；这不代表所有损坏状态的自动恢复已验收。

当前正式板端仍是一SDU对应一个opaque native input，保持public ticket和320B业务
长度。两片组合中输入是两个163B标准适配body，公开业务仍为320B；这些body与native/
PHY长度的责任关系不能据本次组合就宣布已在板上验证。pair模式还须正确配置公开
SDU额度、真实receipt/组/原生身份、封装责任和正常协商，不因聚合实现而开放能力。

软件结果：

- 最终`sdu-retirement-models-20261117-r4`1009/1009，
  `sdu-retirement-pool1440-20261117-r2`1010/1010，ASan+UBSan。新11类模型含50组
  结果/逆序排列、prepare失败/abort/旧lease、容量/别名、部分退休、错误代次/长度/
  状态、quiet与新会话；实际channel消费者也验证逆序两take只通知一次及回调重入。
  每套实际公开core/sink8次，传输、原生返回与控制完成仍为夹具，聚合本身已是生产C。
- 1229项工具测试通过。SDK调用点审计按真实callee地址追踪至唯一owner，要求同一
  owner有prepare/publish/abort；不能合并同名静态submit或引用未执行的数据注释。
  新timing审计显式选择retirement_join=1；旧版本入口仅供历史证据，不自动降级。
- 最终五组`sdu-retirement-{pair-window,periodic-pair,ownership,periodic-body,
  prefix-marker}-20261117-r3`：170/170场景，141次原厂PD构造，40次
  生产C的SDU退休聚合通知。原厂指令未改；时钟/分配/传输/返回/低层调度仍为夹具，
  没有RXPD、AES或RF。新结果版本要求SDU通知次数、公开ticket和结果，缺证据即拒绝。
- 四SDK通过：`build-sdu-retirement-secure320-node{1,2}-20261117-r2`、
  `build-sdu-retirement-{timed1440-node1,plain-restart-node1}-20261117-r3`。221项
  生产输入精确匹配；后两全420源匹配。前两比最终源仅差两个夹具文件
  test_native_tx.c/test_native_tx_contract_rv32.c，逐项列出，不说全树相同。

栈与内存：真实SDK ELF/DWARF中audio_result为1B、ledger为92B；QEMU/host的相应尺寸
为4B/100B。不是互换的预算。channel对象25888→25976B，净增88B；四配置音频SRAM
输入111251/111251/172320/106990B，可写111223/111223/172292/106962B，均净增88B。
没有将其称为整机RAM/动态峰值/Controller EM。实际FUNC栈：公开submit_origin80→48B，
增加其地址所指owner submit144B；prepare64B与后续native-submit96B顺序调用，不能
机械并加。tx_completions192→224B，collected32B；producer80/80/128/80B不变。
完整Host/IRQ/ROM/间接路径仍无上界证明，保留8KiB/7KiB门槛。ccache复用的配置没有
fresh .su；使用同221生产源的早先编译报告作补充，并以最终ELF指令逐项核查，报告来源
保留。独立核查：sdu-retirement-link-review-20261117-r2，类型：sdu-retirement-types-20261117-r1。

纠正与保留失败：

1. 发现上一阶段RV32夹具的clock_values只有3项，但窗口case52/53写第4项。此前
   对这些QEMU场景的PASS不足以证明合法夹具，不能沿用作充分证据。现扩为有界8项，
   并将array-bounds/aggressive-loop-optimizations警告视为构建失败，完整五组重跑。
   这是测试代码，未进入板端；不据此撤销其它独立主机/硬件证据或改原始报告。
2. 前缀配置曾超出夹具代码区，保留失败链接结果；现编译时隔离该配置根入口，仍
   执行原10类前缀用例，未扩大代码bank或修改原厂库/ABI检查。
3. SDK r1及timed r2被旧“必须直接调用”的审计拒绝，原FAIL保留；改为有元数据
   约束的有界真实地址路径后通过，未删除gate。独立预算脚本最初误按host100B预期
   SDK净增，失败后以ELF类型及channel对象大小纠正，未把未核实的数写成预算。
4. pool r1遇/tmp用户配额（全局df有空闲不代表用户额度），原编译失败保留；仅清
   两个本任务已终止失败构建，释放1511071699B，源码/日志/JUnit与cleanup receipt保留。

复现沿用host/pool/unittest及五种native_tx_contract case-set；四SDK的准确argv见
各driver-command。`sdu-retirement-software-20261117-r1`冻结全部失败/中间/最终来源，
release-binding记录真实commit。预先冻结的硬件计划为两角色各一轮、每轮两段1s源，
45s仅观察；不含RF改接或309操作，必须先满足上一轮真实STOP/RELEASE安全边界。
本软件小里程碑尚无新硬件结果。头责任/RX标准身份/实际pair提交、校准时延、逐帧补零、
高格式低时延/AUTO、安全恢复/SLE/第三方/长测及M0～M5继续ACTIVE。

2026-11-17 上述软件提交5ce94fe0后的固定两角色实板回归已完成：仍是原opaque单PDU
320B/10ms加密路径，验证新增生产SDU映射/STOP复用/RELEASE，不证明板端标准两片封装。
正式回调且消费800帧，内容错误/重复/补零/ISR回调0，39尾帧全DRAIN；817 TX安全退休
全部UNCONFIRMED，最终池/PD/buffer/RX归零、credit2。17差额在计数上=9 native暂停+
8Host stopped，TX→offered缺口0，未作逐帧对应或空口无损声明。原两control FAIL及
四端12/11/12/11 false保留，独立本阶段门槛通过；源实际0.989608～1.040052s/段，45s
只是观察。水位3448/8192有限，不证明全路径上界。untimed/LOCAL不验r1/2ms/校准E2E。
硬件133项索引sdu-retirement-hardware-20261117-r1，详secure-pcm-entry.txt。
未改RF/309，未启用板端pair；标准封装/RX身份及其它M0～M5继续ACTIVE。

## 完整SDU直提与前缀/数据同一所有权（2026-11-17，接续0faa4dc1）

新增`ws63_service_tx_submit_periodic()`：实际生产C的Controller适配helper接收完整业务
SDU、已接受的几何/身份和不可变收集窗口，经唯一codec视图→同一native pair入口→
原厂构造器→同一SDU退休聚合。host正式core/周期重组/回调/sink已组合执行该helper，
不再要求这一调用方先拼两份完整body。**普通板端profile仍选原opaque单PDU路径**，
没有根据相同PCM前缀自动判模式，没有开启尚未核实的软件/硬件重复封装。

实际C责任分界：

```text
公开PCM / 完整业务SDU（320B含义不变）
  → audio_iob_periodic_sdu_view：共享shape + 唯一标准header生成
       {head[3],借用DATA范围,N,配置最大DATA容量}
  → ws63_service_tx_submit_periodic：元数据prepare、实际容量/上下文、组窗口
  → 原ws63_native_tx_submit_pair_window：同两槽原子复制head再DATA、publish
       → 原厂TXPD构造 / Controller MIC预算 → [实际空口责任仍待闭合]
  → 测试传输边界 → 实际framed拆头/身份校验/重组/周期poll
  → 正式core应用回调 → 绝对数字消费（测试时钟/控制/传输/返回仍是夹具）
```

`audio_iob_periodic_sdu_view()`不复制PCM，借用范围仅到当片实际N；短SDU的空尾片用
NULL/0 DATA并保留固定分片和标准头。平铺encoder也复用同一view/header规则，避免
两套位编码。N不含head/MIC/CRC。配置容量使用data_capacity+实际head大小，不能因
当前1B/空SDU能放下就接受配置最大body放不下的native块。codec合法ordinal0..31；
本helper的BN2/FT1、两片/一SDU每组仅支持ordinal0，1..31明确UNSUPPORTED、32以上
ARGUMENT，不把组内编号当公开ticket、PDU counter或全局音频序号。其它几何仍拒绝。

native私有输入契约升为v3：`length`仍为完整opaque native输入字节数（不含Controller
MIC）；可选`prefix_length<=3`，data范围为length-prefix_length。prefix=0保留旧平铺
语义；prefix非0时两者在同一IRQ排他提交里复制到原align4目的地。前缀只是有界存储
组合，不是native自行解释SLE模式/头。所有本机C调用者已检索并更新；它不是原厂
HCI/LLCP线上ABI变化，旧v1/v2证据仍按原版本解读。v2/v3私有结构布局不同，不得把
旧预编译调用者与新实现混链；本组件实际调用者全部随候选重编译。

本helper显式采用已核定标准**周期适配body的软件接口**：head=B0/B1/SDU字节，发送
分工只在这一接口下成立。它未证明当前WS63硬件模式已经需要/自动生成/剥离该头。
类型索引、链接态PDU/事件组前缀、CRC和完整PHY仍在原责任缺口内，不能用v3输入
长度直接当空口长度，也不能把本实现3字节套成参考芯片H=2/H=5的解释。

```text
分配块：[ B ... ]，原node+4=P0=B+2，元数据在另外RAM
对齐后node+4=P=align4(P0)
显式BODY软件接口（尚未板端启用）：
  P: [B0 B1 SDU][N字节业务数据][Controller MIC保留区（若适用）] ... 块尾
  原厂TXPD+4=P（本机EM字节偏移），输入长度=N+3；MIC由原契约另计，CRC不在此复制
  PCM在P+3，真实描述符起点P保持align4；没有写P−2/P−3或改变分配器前置空间
安全退休/Host take/close后：恢复node+4=P0，再由原分配器释放
```

保持完整SDU、request/window及输入元数据的借用/别名约束，EM源一律拒绝。先检查两片
全部参数/配置容量，再复制/发布；复制/发布越原窗口或安全失败时，两片都不被接受，
元数据abort、无ticket/credit债，私有FREE EM可能已写入，不能宣称整块零写入。
成功后原始SDU/request可复用，Controller只引用自己的两块；真实退休每片归还native
credit，全部收齐才一次公开SDU完成。异常元数据腐败不能abort已接受资源，沿原安全
故障/退休边界处理，不伪报清理。无新payload池/队列/任务/credit，ISR不执行应用逻辑。

host直提fixture将公开整SDU额度设为2 native/2片=1，验证第一片take后native free1但
整SDU额度仍0、第二片后恢复1。旧平铺对照和生产默认credit2保持原值。这只是正确的
新边界模型，不是已完成板端backend能力/正常协商。将来启用前须让正常参数、真实
framing责任、组身份、公开SDU额度、完整PHY/重传/Host/播放预算一致，不能只改开关。

最终软件证据：

- `direct-sdu-models-20261117-r4`1053/1053，`direct-sdu-pool1440-20261117-r1`1054/1054，
  ASan+UBSan。13类×plain/secure/checked覆盖0/1/159/160/161/319/320B、空尾、配置
  上限、别名/EM源、prefix长度/地址、复制/发布截止、安全/复制故障、取消、两次退休
  及STOP/START。新增view模型逐长度核对独立标准字段。每套正式core回调/sink12次，
  其中直提4次；不是两板/空口接收成功。
- 1230项工具测试；缺失/篡改直提、窗口、SDU通知或旧契约混用必须拒绝。
- 六组`direct-sdu-{direct-sdu,pair-window,periodic-pair,ownership,periodic-body,
  prefix-marker}-20261117-r3`：202/202、173次原厂PD、60次本地SDU完成、24次低层
  重组回调。其中新直提32场景/32PD/20完成/8低层回调，覆盖两SED168原始值及plain/
  MIC查询两种预算。原厂四构造指令不改；分配/时钟/MIC查询/cal/get_base/flush/
  list/控制/传输/返回仍有夹具，无AES、RXPD、modem或校准时序证明。未触碰RF/板。
- 四SDK`build-direct-sdu-{secure320-node1,secure320-node2,timed1440-node1,
  plain-restart-node1}-20261117-r1`通过，422全源/222生产输入匹配。直提helper和新
  prefix-copy未被这些普通profile调用、链接GC；不能把构建通过写成板端标准分段已用。

预算：SDK native输入v3为16B（v2为12B，均为私有调用结构）；QEMU也为16B。QEMU
view12B、完整SDU请求64B；SDK未链接的类型不能凭缺省值补报。SDK object中直提176B、
prefix-copy按四profile分别16/16/32/16B、pair-owner128B（timed1440启用checked-copy，
不能笼统记16B）；QEMU实际FUNC对应192/0/128B、view64B。并非完整栈
上界，未取得新硬件IRQ占用/水位/校准延迟。四SDK活动producer80/80/128/80、single96、
completion224、原copy0/0/16/0B入口均与上一候选一致；SRAM输入111251/111251/172320/
106990B、可写111223/111223/172292/106962B不变，不是整机RAM或动态/Controller EM。
第二个secure构建ccache没有fresh直提.su，仅用同422源node1报告作补充，最终活动
FUNC逐ELF另核。独立核查direct-sdu-link-review-20261117-r2，类型direct-sdu-types-20261117-r1。
v2旧SDK/旧RV32 ELF的12B输入类型另复核于direct-sdu-previous-types-20261117-r1。

早期失败保留：模型r2排队取消夹具错误地要求先take第二条，三项FAIL；修正为真实
“返回任一DONE”的契约，逆序仍在其它场景测试，未放宽ticket/状态/聚合。直提QEMU
r1的C断言完成，但旧before捕获未被引用而GC，32项证据FAIL；补真实预构造描述符
捕获后重跑，没有填零降级。旧工具曾拒绝将新v3当未知版本，已显式扩展v3及负例；
旧审计报告因ccache fresh .su假设失败也保留。仅清本任务终止的r2临时构建，释放
1263414370B，源码/日志/JUnit与cleanup receipt不改。原始硬件FAIL/UNKNOWN都不重写。

复现沿用host/pool/unittest，RV32新增`--case-set direct-sdu --profiles plain secure`，
其余QEMU/probe参数见上节及README；旧五组保留。SDK准确argv在各driver-command。
`direct-sdu-software-20261117-r1`保存全部失败/中间/最终来源和提交后release-binding。
本轮没有烧录/复位或新硬件结果，板仍5ce94fe0 G305/T301媒体RELEASE后的状态，E310
仍接309。实际封装责任/RX标准身份/正常BN2协商及安装、PHY预算接入、校准时延、逐帧
补零、安全恢复/普通SLE/发现/AUTO/高格式低时延/长测等M0～M5继续ACTIVE。

## 标准SDU身份进入重组与正式序号（2026-11-17，接续37ef1823）

本轮发现并复现一个**尚未在板端启用的分段组合路径**接口错误，不重命名历史无线
缺口：原fixture将native PDU counter98/99直接传给低层framed入口，assembler除以2
后把应用sequence置49；同一个已接受wire、PDU origin88、base98、BN2对应的逻辑SDU
实际为5。`rx-identity-original-counter-20261117-r2`把正确序号5作为期望后，明/密×
两角色四项全部FAIL，日志和源码保留。它不是旧板端BN1/零origin路径的故障证明。

接入修正：

```text
已接受wire + 已验证PDU origin / group anchor + 实际base / PDU ordinal
  → 原audio_iob_periodic_identify_at（同时输出sdus_per_group、pdus_per_sdu）
  → audio_periodic_push_identified
       检查同一身份的batch/逻辑SDU/分片算术、39bit边界、RX几何、投影协议目标
       检查标准body里的SDU编号、segment、N/实际范围（复用原codec）
       assembler_counter = identity.sdu × pdus_per_sdu + fragment
  → 原audio_periodic_push_framed / 原固定池与deadline / poll
  → 正式core应用回调sequence = low16(identity.sdu) → 原绝对数字sink
```

标准组内SDU编号、native PDU counter、逻辑SDU以及公开ticket不再在此路径混用。
原assembler内部slot.group仍是逻辑SDU索引，不能据变量名把它解释成无线事件组。
原生credit、SDU完成聚合、标准PCM内容、N/头/MIC/CRC及align4分工均未改。低层
`push_framed`保留为历史/已规范化模型入口，counter明确是**逻辑组装轴**，不能直接
传有独立origin的native counter。没有第二个重组池、发送入口、定时器或任务。

`identity.sdus_per_group/pdus_per_sdu`来自已接受wire的现有measure，而非收到首包后
拟合；新入口验证RX几何一致、sdu=group×count+组内编号、ordinal=组内编号×片数+
fragment及PDU origin可为非负。标准头由唯一codec解码，非法/不匹配身份在读时钟、
复制或回调前拒绝。带projection时必须与该身份的radio delivery tick/fine一致；
这只是关联检查，不将条件投影升级为校准。NULL projection仍是LOCAL夹具时序，
不能证明radio r1与任务due的物理映射。计时、r1准入/2ms cutoff、缓存/credit不改。

这不是鉴权或正常建链的替代：调用者仍须证明BODY边界、已接受事务、父/child代次、
安全epoch、原始group base和native ordinal，持有其不可变wire；重锚点只改变radio
projection，逻辑身份持续。new stream才清理旧重组历史。当前wire PDU字段与业务
fragment DATA的映射仍需实际模式核实，不得把新几何字段当作已证明的PHY/封装预算，
也不把任意调用者传入的identity当安全凭据。普通板端仍BN1/FT1 opaque，未改为软件
填头/拆头；正常BN2协商和Controller生成/剥头责任仍未闭合，本轮无设备操作。

有效证据：

- `rx-identity-models-20261117-r1`1059/1059、`rx-identity-pool1440-20261117-r1`
  1060/1060，ASan+UBSan。六组新增边界覆盖4种非零/零PDU origin、聚合1..3、反序、
  重复/缺片/超时、错身份/几何/头/投影及零副作用、30bit radio/16bit公开序号回绕、
  39bit拒绝、接受后重锚点、r1前/恰好/之后、慢回调、STOP/新流旧事件。它们不扩大
  native BN2或多SDU能力。完整SDU直提四个正式core/sink fixture现在确认序号5，
  不再将98/2=49算成正确身份；其它旧低层模型/原始失败不重写。
- 三组`rx-identity-{direct-sdu,pair-window,periodic-pair}-20261117-r1`共92/92场景、
  96原厂PD、60本地SDU退休通知、24低层重组回调。新增实际C捕获base/origin/逻辑SDU/
  回调sequence，确认98/88→5/5及100/88→6/6。新证据显式rx_identity_version=1，
  当前执行必须携带该版本/完整字段，缺失、布尔伪整数及改回49/50均拒绝；旧报告仅
  在显式历史默认范围按原语义复核。构造器未改，时钟/控制/传输/退休/MIC查询等仍
  夹具，无AES/RXPD/modem、物理r1、真实标准空口或完整生命周期证明。
- 1233工具测试；第一次全量1232有1 ERROR，原因是旧ABI解析器不识别命名struct。
  支持合法tag语法后仍严格逐字段比对，新增几何字段使旧8fde50e6数学跨版本ABI审计
  明确拒绝。单元测试的历史兼容声明只在独立fixture内恢复，不改生产/冻结头树，
  不删除字段或降低比较。旧math cross-call须有单独版本安全bridge后才能复用，不能
  因sizeof仍48B就把旧两字段的padding当成兼容语义；此项不是当前radio数学等价证明。
- 四SDK`build-rx-identity-{secure320-node1,secure320-node2,timed1440-node1,
  plain-restart-node1}-20261117-r1`通过，423组件源/222生产输入精确相同；新入口均
  GC，不能写成板端已使用标准body。函数入口frame before/after一致：receive_identity
  272/272/256/272B，identify_at144B，producer80/80/128/80B，completion224B。
  新入口SDK object与QEMU实际FUNC均128B，QEMU原framed96B；顺序执行的identify144B
  不机械叠加为同时驻留峰值。未来caller仍需完整调用链/IRQ/实板水位，非安全上界。
- SRAM输入111251/111251/172320/106990B、可写111223/111223/172292/106962B不变。
  DWARF前后SDK identity48B、RX身份sample264B、channel25976B、periodic_rx9912B；
  QEMU1440池periodic_rx19512B，audio_result SDK1B/QEMU4B。身份字段占原padding但
  声明契约已变化，组件调用者全部重编译；这些都不是整机/动态/Controller EM预算。
  精确审计见rx-identity-link-review-20261117-r1、rx-identity-types-20261117-r1。

原失败构建r1因默认ccache在只读home配置失败，r2改为显式/usr/bin/clang；它和四个
序号FAIL、1232工具ERROR全部保留，不充作硬件失败。复现沿原test_host/SDK命令，
新增host `periodic_standard_identity_[0-5]`；QEMU三case-set沿README固定原banks和
输入依赖。无烧录/暂停/复位/RF，板仍5ce94fe0 G305/T301已RELEASE，E310仍接309。

本项只闭合“已验证BODY软件边界下，标准身份→重组→正式序号”的接入错误。实际
BODY责任/接收身份来源、正常BN2安装、PHY预算、校准周期交付/低时延、补零逐帧归因、
恢复/安全/SLE/发现/AUTO/高格式/长测等M0～M5继续ACTIVE。历史298/300、UNKNOWN、
UNCONFIRMED和原FAIL不据此改变。冻结索引及提交绑定见rx-identity-software-20261117-r1。

## 显式周期布局贯穿长度、身份、服务与租约（2026-11-17，接续a1ba6623）

本轮读取本机SLE V2.2.0 §7.3.3.1/.3/.4，视觉复核PDF326/327页（印刷320/321）。
PDF SHA2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7，路径及
命令/提取文本/PNG保留于periodic-length-standard-20261117-r1。直接标准证据为：
周期body包括分段/N两字节和SDU编号一字节；链接态另有PDU编号/事件组两字节；
类型索引是否携带由复用配置决定。MIC/CRC不属于N。没有据此确认WS63私有输入边界。

新增唯一`audio_iob_periodic_extent_get()`，显式layout v1={linked,type_index,MIC}。
这里**调用者声明maximum_pdu是完整MAC PDU上限、另计MIC/CRC/PHY**；这是受控模型的
输入契约，不是从WS63寄存器/私有H或字段同名推断的实际ABI，不改变旧quota语义。
未证实该解释/生成者/接收剥头前，不得让普通板端选用。v1仅周期、每PDU一个body；
未实现非周期、SDU聚合、不同私有头或自动封装模式。图中文字节编号/SDU位宽原差异
保留，codec仍不解释未定bit5。

```text
SDU业务最大值 / 显式完整MAC PDU上限 / linked / type-index / MIC
 → outer = 选中的类型索引2B + 选中的链接态PDU/事件组2B
 → DATA quota = PDU上限 − outer − codec周期head3B
 → 同一shape：片数、每片最大DATA/body（短SDU不虚构填满整个PDU上限）
 → body=DATA+3；完整PDU=body+outer
 → 候选BODY-native含MIC=body+MIC；PHY数据=PDU+MIC
 → CRC、FEC/导频/帧型/反馈仍由原完整airtime oracle处理
```

例：320B SDU、完整PDU167B、linked+type-index、MIC4B，DATA quota160B，两片；每片
最大body163B、BODY-native含MIC167B、完整PDU167B、PHY数据171B。plain对应163/167B。
不能把数值相同的“含MIC描述符167”和“不含MIC完整PDU167”当成同一种长度。最终
TXPD单位/地址/长度仍由原WS63 owner和原厂构造器处理，现有align4和原地址恢复不改。
此处并未实际输出outer字节，也未证明WS63会添加它们；实际空口长度仍待独立闭合。

接入位置：

- 原codec shape/view不另建一套分片。完整SDU直提host/RV32 fixture从显式布局结果
  取geometry，再送**同一**ws63_service_tx_submit_periodic/native owner/原厂PD。
  RX identity也取这份geometry，经原identified入口/重组/core/sink，非旁路猜序号。
- 新measure_geometry/identify_geometry_at把DATA quota与wire PDU分开；复用同一个
  timing/identity工作逻辑，无大wire临时副本。原measure/identify接口保留历史quota
  意义，普通BN1路径不隐式加减头。collect_pair也使用其已接受的同一业务geometry。
- audio_iob_business_request显式layout[2]选择模型；两方向不能混用legacy/framed或
  不同链接/类型索引模式。MIC须与limits一致，且要求现有COMPLETE_PDU存储策略；
  不能把SINGLE_SDU原生纯SDU入口当作BODY入口。布局不明、模式/容量不支持均拒绝，
  不先配置成功。业务格式重新计算后派生geometry，非缓存旧SDU值。
- workspace拥有data_geometry[2]；service、TX租约、RX三池租约均引用它。丢失这个
  绑定会返回DATA，不静默回退后接受不匹配service。复用workspace的legacy请求清除
  geometry指针。现有retire/take/回调边界、独立资源池/占用/known/proof检查保留。
- 完整PHY extent进入原GFSK/PSK oracle→slots→parent→逐SDU service，再进原跨组
  TX/RX租约核算。N/MIC/CRC/编码/反馈不机械并成某个+常数，不新增credit或队列。
  目前完整PDU存储策略对BODY实际缓冲仍可能多预留outer字节，属于保守模型，并非
  已核实的精确EM容量；native实际buffer/MIC检查独立执行。

固定边界反例：1440B SDU的完整PDU从1447变1446，linked+type布局DATA从1440变1439，
两SDU/组需求从2变4；直接ceil(SDU/wire_PDU)仍错误得到2。新预算在CAPACITY阶段
拒绝模板2机会，未移动时隙/时钟/缓存。另320B/PDU326对应DATA319、两片，而legacy
quota算法为一片；旧资源消费者独立measure因丢失geometry返回DATA/DATA。冻结同一
witness在新消费者上为OK/OK，lease数量来自两片，丢掉geometry仍拒绝。
证据layout-resource-original-20261117-r1、layout-resource-fixed-20261117-r1；是主机
模型的真实接口差异，不是已定位无线丢包或已完成资源实板验收。

最终验证：

- ASan+UBSan layout-models-20261117-r3 1061/1061、layout-pool1440-20261117-r1
  1062/1062；布局全组合/容量边界、非对称SDU/PDU、别名/零副作用、未知版本、MIC/
  存储模式/双向模式不一致、共享geometry、失败回滚及旧opaque回归通过。
- 1234工具测试。layout-{direct-sdu,pair-window,periodic-pair}-20261117-r2共92场景、
  96原厂PD、60本地SDU退休、24低层RX；direct新增显式framing_layout_version=1和
  七项长度捕获，当前运行/独立审计缺失或改错即拒绝。四个host正式direct callback/
  sink依然确认SDU5。时钟/控制/传输/分配/MIC查询/退休仍有夹具，无AES/modem/RF证明。
- QEMU r2后仅resource.c和test_iob_business.c改动，它们未编译/链接/包含进该镜像；
  独立核对实际编译C、包含的测试C、所有头及driver均与最终版本相同，复用92场景。
  不把QEMU完整423源快照说成最终全等；最终主机/SDK423全源、222生产输入全等。
- 四SDK build-layout-{secure320-node1,secure320-node2,timed1440-node1,
  plain-restart-node1}-20261117-r2通过。extent/measure_geometry已链接于条件预算分支；
  identify_geometry_at及正式BODY直提helper仍GC。**链接存在不等于普通固件执行BODY**。
  当前ws63_radio_planner仍仅提交legacy opaque预算，没有选择layout或扩大能力/自动
  安装；后继必须把版本布局纳入其value-only输入、候选生成/正常协商和安装读回，
  保留执行proof0及normal native支持门禁，不能用影子计算冒充AUTO成功。

内存/栈：SDK layout4B、extent16B；service/business请求148→156B，workspace696→712，
planner10472→10488，channel25976→25992。四配置SRAM输入均净增16B（owned geometry
和指针元数据），无载荷池/任务/credit增长：111267/111267/172336/107006B；可写
111239/111239/172308/106978B，仍非整机RAM/动态/EM。活动函数frame business304→320、
service400→400、TX lease144→144、RX lease192→208、旧identify144→144；producer
80/80/128/80B不变。QEMU geometry-identify160、extent64、identified128B。它们不是
完整调用链/IRQ/安全栈峰值；尚无新硬件水位。详layout-link-review-20261117-r1及
layout-types-20261117-r1，不把字段类型大小当作兼容预编译调用者的证明。

保留失败/中间候选：targeted r1过宽regex选中5个未构建target（19个已构建项通过）；
models r1 1060/1061，因本轮重构把非法wire PDU长度由DATA改成ARGUMENT，现恢复原
契约，不改测试迁就；models r2 1061通过但尚无资源交接修正。QEMU r1/r2、SDK r1
均保存身份，不混称最终构建。仅删终态models-r1本任务临时build，先保存失败ELF/
CMake/CTest日志，释放1275155044B；原source/JUnit/result及cleanup receipt不改。
所有脚本/命令/失败及最终结果冻结于layout-software-20261117-r1。

本轮无烧录/复位/RF。两板仍5ce94fe0 G305/T301停止且RELEASE；E310仍接309。新候选
还需普通320B/10ms两角色retained回归，不能把旧800帧算作此候选验证。实际头责任、
正常BODY/BN2协商/收发身份、标准周期交付和校准时延、逐帧补零、恢复/安全/SLE/
发现/AUTO/高格式低时延/长测等M0～M5继续ACTIVE，原FAIL/UNKNOWN/UNCONFIRMED不改。

## layout候选实板回归失败，保留起始时刻反例（2026-11-17）

16241f97按冻结计划两轮普通opaque加密320B/10ms retained回归，未启用BODY/BN2。
G301/T305有限门槛通过：396有效正式回调/消费、19尾帧DRAIN、405安全退休全UNCONFIRMED，
池/PD/buffer/RX最终0/credit2；源实际0.989735～1.020242s/段。原control仍FAIL。
G305/T301在第二START后失败：G本地pcm_endpoint DATA最先可见，后续父链/安全epoch
清理；211提交/200回调消费、2补零、bad/duplicate0。G新源0帧、T新源5帧/39792us，
第一段实际源时长未记录，不按观察窗口/计数推算。正常map/event/retained/security
判据均FAIL，虽局部资源计数归零也不降级；原始首map一致不足以证明后续完整trace。
末段stage10是安全guard，不能误作map故障根因。源时钟/PLL/PHY尚无新结论。

实际端点C的HOST反例独立复现了合法producer在source_origin查询中推进1us、却被
调用前旧now比较拒为DATA的缺口。它可能解释故障前新源未生成，但硬件没有查询括号，
不能宣称唯一根因；其它DATA出口仍需排除。优先补source-start/首错误有界记录和新
观察时刻校验，不能移动已接受SDU/r1或改缓存、credit/时隙规避。实板没有在失败后
追加轮次/复位，两板当前16241f97 G305/T301 FAULT_ENDPOINT_PARKED。详情与反例路径
见secure-pcm-entry.txt/layout-hardware-20261117-r1；普通回归FAIL不能写成标准头或
完整音频通过。原软件1061/1062/1234/四SDK/92QEMU不重复计成本轮新结果，goal ACTIVE。

## 初始源epoch查询软件修复，封装责任边界不变（2026-11-17）

承接d9608853，源起始对齐改以查询后本地TCXO校验producer，不再将查询中的合法更新
与调用前旧now比较。只有尚未产出PCM的初始查询可以在原100ms查询期限内重取epoch；
已接受SDU、无线/协议r1及绝对播放轴不移动。新增有界latest-query/first-task-error
退休记录，旧字段current fault和所有历史FAIL保持独立，未操作板/RF。

最终1061/1062主机模型、1237工具测试、四SDK通过；同一1us getter/共同300帧完整
HOST生命周期入口旧实现对齐失败、新实现回调消费及STOP排空通过。后端/时钟是夹具，
不是300帧实板或IRQ执行；无新QEMU/RF。详情secure-pcm-entry.txt/source-origin-*。
实际平台仍纯PCM→opaque native路径，普通SDK的标准BODY helper/geometry identity
仍GC。这不是新增封装责任证明，也没有向P-2写头、RX skip2、改变320B含义或激活未核实
BODY模式。align4、容量/MIC/EM源拒绝、原地址恢复及安全退休/credit保持。下一安全
边界先验证源修复的320B两角色正常启停，再接续已有单一BODY责任、正常协商和RX身份
实现；E310接309不改，软件继续可做，不能冒充音频RF或关闭M0～M5。

## 源查询候选的有限实板边界（2026-11-17，source34568ba0）

预先冻结G301/T305、G305/T301各一次普通opaque320B/10ms加密配置、STOP/START。
两轮源查询/retained资源门禁通过，796正式回调/数字消费、818安全退休UNCONFIRMED、
39已交付尾帧全部DRAIN；原control两FAIL保持。首轮6补零、1NO_CREDIT、5累计UNKNOWN
及7原生错误分别保留，不能作逐帧归因或标准头/MIC/空口错误证明。8个实际查询没有
触发旧guard反例，软件修复与旧故障唯一原因仍有边界。当前34568 G305/T301正常
STOP/RELEASE空闲。无RF/E310改接或BODY激活，仍未闭合硅片头生成/剥离、线上标准
身份与正式BODY责任；不存在P-2填头/skip2/改载荷绕过。本轮只推进实际基线链路，
不替代原高格式低时延/AUTO及M0～M5验收。详secure-pcm-entry.txt/source-origin-evidence.txt。

## 2026-11-17：接回真实调度字段的边界（source842084e4）

原36B调度构造参数的捕获／租约读取及立即full geometry原语已实现；保留非geometry
字段，只替换period及独立duration并读取原厂实际结果。18个实际C/原厂构造/API/ROM
指令案例及四SDK通过；该原语不是未来生效事务，普通SDK中仍GC。它为“真实每片封装
开销→业务预算→正常安装”补一个原厂入口，尚未完成整条业务执行链或AUTO。

本次复核既有direct-SDU/window/pair共92例的9个执行C输入哈希完全一致，复用其软件
分段、标准身份、重组及退休证据，不重跑、不计硬件通过。当前两板仍使用34568 opaque
数据面，未改PCM起点、P-2、RX解析、载荷/长度、缓存、r1或credit。不能把新geometry
CPU调用或QEMU解析标准SDU身份当作普通板端已经线上使用标准头。头生成/剥离责任、
正式BODY模式及接入radio planner仍待关闭；继续软件判别，不依赖309 RF证据替代音频。

## 2026-11-17：调度节点共享引用（source3ee4b9e3）

原厂`es_create_elt_and_cpy_without_hdr`中的hdr是32B原生链表节点的首word；它复制+4
开始28B并清目标+0。这里的node+4是env指针、+8是共享调度配置指针，不是GLE TX缓冲
节点+4的EM地址，更不是SLE两字节分段头。禁止用该函数名推断PCM/IOB空口封装责任。
新private几何入口检查实际活动与三条共享副本链，防止未来预算变更连带旧配置视图。
22原厂clone/ROM查询组合及旧原语负对照说明此约束，仍不证明真实事件或线上SDU。
当前板端opaque、align4/EM重叠保护、标准头生成者和RX拆头责任保持各自原边界；没有
P-2写头/skip2或更改载荷。本项不关闭完整SDU→线上PDU→重组/周期交付/实际消费目标。

## 平台布局预算接到正式 C 数据链（2026-11-17）

本节接续3ee4b9e3/57611f90的当前工作树及16241f97的长度模型，不新建计划。
开始时只有原有`.gitignore`和20个`tools/iso_probe`未跟踪文件；均不纳入本提交。
活动实验检查没有发现本会话尚未结束的板端实验；本轮只做软件、构建与归档审计。
E310 RX2仍接23121309；没有改接、操作309、烧录、复位或产生新的两板PCM/RF结果。

核查结论：普通路径仍是纯业务PCM → opaque native输入 → 原厂fill_txpd；既有align4、
EM源重叠拒绝、容量/MIC、原地址恢复及安全退休保护保留。标准codec/分片、identified
重组、正式core回调和绝对sink均已有实际C实现，但普通固件的silicon头生成/剥离和
标准线上身份来源仍未闭合。不能仅凭它们的软件往返，向P−2填头或启用二次封装。

本次修复的第一处具体不一致是：core业务模型已经接受显式完整MAC-PDU布局，平台
`ws63_radio_planner`却没有携带该输入，仍只能用旧opaque quota解释长度。现在用同一
份版本布局贯穿平台候选、完整PHY时间、service、TX/RX租约及固定观测记录：

```text
Host持有的frame_layout[2]值（radio顺序，含版本/linked/type-index/MIC）
 → 保留已接受的完整PDU上限，禁止把old_pdu−old_sdu猜成通用头长
 → 原core extent/shape：DATA quota、固定片数、body/PDU/MIC/PHY数据范围
 → 原airtime / slot / parent / service / 各层lease预算
 → 同一候选记录中的frame_extent值（不持有调用者指针）
 → 显式诊断组合：完整SDU → collect窗口 → 唯一codec视图 → 现有TX owner
 → 两native PDU安全退休聚合 → 标准身份拆头/完整重组
 → 原周期交付 → 正式应用回调 → 原绝对数字sink
```

布局全零表示旧opaque解释，字段全零不表示该流“无MIC”。显式v1要求两方向布局
相同、周期模式、MIC与当前limits一致以及COMPLETE_PDU缓冲模型；未知版本、混合
方向、SINGLE_SDU映射或非周期模式在消耗review/epoch之前明确拒绝。它只选择长度
模型，不证明WS63封装责任、不修改标准56B协商wire、不授权BODY/native/AUTO。
当前生产`review_business()`仍以全零布局传入；原native多SDU/分片门禁、proofs=0、
安全/父连接/资源/时间复核和真实更新屏障均保持。没有把影子计算当成实际安装。

具体组合向量：业务SDU320B、完整PDU上限167B、linked=1、type-index=1时，每片DATA
160B，body163B，两片完整PDU各167B；MIC=0/4时PHY数据分别167/171B，BODY候选输入
分别163/167B。CRC/PHY编码、反馈和间隔由既有airtime模型独立处理。这里的outer4B
是显式模型选项，不能移植成WS63实际输入的固定“+4”。短业务SDU不虚构补齐整个PDU
上限。正式组合使用该候选产出的几何，线上body字节中的分段/N/SDU ordinal参与严格
校验，逻辑SDU5对应native base98/PDU98、99；不再把98/2=49或旁路ticket当SDU身份。
父连接/会话、native原点和传输本身仍为明确的夹具，非正常无线身份协商证明。

新增四个`iob_planned_sdu_pipeline_{plain,secure}_{0,1}`实际C组合场景，复用原sender/
重组/core/sink。每场景一次内容正确的正式receive和实际consume，无ISR应用回调；
两PDU分别take归还native credit，全部退休后一次公开SDU完成仍为UNCONFIRMED。
公开池/credit、STOP/RELEASE按原流程回收。原厂构造/allocator/控制完成/传输/退休和
时钟/MIC查询在这些HOST场景仍为夹具，不能写成硬件加密或新RF交付通过。

独立边界测试覆盖两个角色、0/4B MIC、分片/单片、同一PDU上限下的业务长度变化、
方向布局不一致、未知版本、MIC不一致、错误缓冲模式、非周期拒绝和调用者复用后的
快照不变性。旧opaque遇到PDU<SDU时原先提前返回NATIVE却没写row原因；现已明确保存
UNSUPPORTED/STORAGE/NATIVE，避免观测把已知不支持误记为UNKNOWN。

固定记录新增`RADIO_FRAME_LAYOUT/EXTENT`，仅在既有媒体退休输出路径打印。没有在
ISR或活动流逐帧打印。build/campaign使用`radio_frame_contract_version=1`绑定语义；
独立Python按同一明确输入重算长度/airtime/service，拒绝缺失、重复、改值、混合布局
和伪造owner/execution proof。旧元数据不悄悄解释新记录。观测工具通过仍只是MODEL
记录一致；字段正确不证明头部上空口或被Controller正确解析。

验证：1067/1068项ASan+UBSan主机模型、1256项工具测试、四SDK构建与26项选定链接
检查通过；424个组件输入与两套模型/四SDK逐项匹配。新增6项CTest，其中4项是上述
正式C数据组合。最早`frame-planner-models-20261117-r1`两项FAIL保留：发现旧早退不
保存拒绝原因，且测试更换PDU上限时也必须重建合法accepted airtime预算，均已修正；
不是硬件问题的归因或原FAIL改判。失败源/log/JUnit仍在，已结束的自有/tmp对象只按
cleanup receipt移除。

静态内存：四SDK组件已分配SRAM输入段均+408B，属于输入/候选快照与工作区元数据；
未增加PCM池/队列/任务/credit。secure320 SRAM112155B/RW112127B，timed1440
173224/173196B，plain107894/107866B；不含动态资源/任务栈/Controller EM，也不是
整机RAM预算。非SRAM输入段另增941～999B，可能含TCM可写区，不能全称ROM。
选定入口帧review_business400、planner_review208、candidate352、business_measure320、
retired report128B与旧值相同；新margin112B、frame report64B、extent_get64B需计入
真实调用路径，不能用入口帧不变宣称完整峰值不变。本轮没有新的板端水位/WCET上界。

证据和重现：`artifacts/ws63-audio/frame-planner-review-20261117-r1/result.json`保存
源码逐项哈希、模型、SDK/固件SHA与内存/选定栈；`frame-planner-{models-20261117-r2,
1440-models-20261117-r1}`保留完整源码/log/JUnit。从仓库根目录执行：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --pool-1440 --temporary-build
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
```

四SDK精确命令在`build-frame-planner-*-20261117-r1/driver-command.json`。既有原厂
描述符组合复用检查发现两个私有头依赖已变化，旧结果不能直接升级为当前输入验证；
原始严格预处理差异（含fixture的__FILE__路径）和依赖差异在`frame-planner-reuse-*
-20261117-r*`中保留，补跑结果另行绑定。不得将复用失败当数据面失败或把路径归一化
比较写成严格字节相同。

当前未完成：silicon唯一封装责任、普通BODY/BN2正常协商及安装、真实RX标准身份、
map/旧事件/共享调度配置的安全更新、自动初选/运行切换、校准周期交付/端到端时延、
逐帧缺口/补零、安全恢复/SLE/发现绑定、高格式低时延和长测。M0～M5 goal继续ACTIVE；
无P−2写头、RX skip2、修改PCM期望或放宽门槛。新软件模型不能替代上述硬件验收。

同一候选补跑完成：`frame-planner-{direct-sdu,pair-window,periodic-pair}-20261117-r1`
为32+32+28=92例，实际执行96次原厂PD构造、60次本地SDU退休聚合、24次低层RX回调；
三组全部424源与最终HOST/SDK一致，严格独立重算通过。原厂指令/实际adapter C在这里
执行，allocator、clock、MIC query、list、retirement等仍为夹具，不执行modem/cipher/
完整调度器；新planner→正式core/sink执行只属于前述HOST四组合，不混入这24次低层
回调。最终汇总为`frame-planner-review-20261117-r2/result.json`，原r1先前HOST/SDK
评审与两次旧输入复用拒绝保留。补跑没有启用板端BODY或提供头生成者/RF新证明。

源提交`e07c104fe4fc58926f3a58337b46b74cc8922b2d`；统一索引
`artifacts/ws63-audio/frame-planner-software-20261117-r1/index.json`，6593项验证通过，
SHA-256 `bcc552e6e243e19398cf909d28105a33c82b90241a6f62ae770167991f858621`。
同目录release-binding记录四SDK ELF/sign SHA及全部组件源。两次旧输入复用拒绝的
准确路径为`frame-planner-reuse-20261117-r1`和`frame-planner-reuse-20261117-r2`；
最终新输入回归按review-r2记录，不归一化strict差异，也不修改旧结果。该索引中的
docs副本是源提交时的快照；本段及后续计划由单独文档提交绑定，不覆盖该冻结副本。

## 单段周期 SDU 复用正式 C 数据链（2026-11-17）

接续e07c104f/9d89fe05。同一标准codec、shape、业务预算与两个native保留槽继续复用，
未新建sender/重组器/PCM池/task/credit；本轮无设备操作。开始/结束的本会话实验与
构建均检查，另一个GT-TE USB reenumerate进程未触碰。原有.gitignore及20个iso_probe
文件不纳入本提交。RF接线仍接309，不作为音频证据。

核查出的具体缺口：`ws63_service_tx_submit_periodic()`强制要求两片，即使完整320B
业务SDU及其标准body可以放入一片，也只能拒绝。已有pair软件组合不能替代单段基线。
现改为一个SDU/group、BN1或BN2、FT1、ordinal0；其它codec合法语法不自动变成本机
能力。一个或两个片段用同一个service metadata join，one-PDU完成只需其自身实际
native take；two-PDU仍须全部take后才一次SDU完成，每次take独立归还native credit。

```text
纯320B PCM → 原公开固定池/实际core backend
 → ws63_service_tx_submit_periodic
 → 共用codec视图：00 0a 00 + 借用DATA320（不暂存完整body）
 → 原metadata PREPARED
 → BN1：ws63_native_tx_submit_input_window → 原single owned submit
   BN2：原atomic pair window submit
 → 同一align4 EM owner、原厂TXPD构造、原退休/take、原SDU完成聚合
 → [HOST/QEMU这里是明确的传输夹具，非真实空口]
 → 原identified拆头/重组 → 周期交付 → 正式任务core回调 → 绝对数字sink
```

新private输入wrapper只将prefix与DATA组合复制到现有对齐块**内部**；TXPD指向body
起点，不是DATA起点，也不是P−2。它不选择Controller帧模式。原flattened/opaque入口
仍以相同业务字节和原检查调用同一个single owned primitive，没有第二套原生发送状态。
输入结构版本仍为3，布局未变；新增私有wrapper不是公开PCM/ISO能力声明。

| 显式v1模型，业务SDU均320B | 每片DATA上限 | 片数 | 最大body/native输入 | MIC4时TXPD长度 | 完整PHY数据模型 |
|---|---:|---:|---:|---:|---:|
| complete PDU上限327、linked/type-index均1 | 320 | 1 | 323 | 327 | 331 |
| complete PDU上限167、linked/type-index均1 | 160 | 2 | 163 | 167 | 171 |

MIC不在N中；表中PHY数据还未含独立CRC/PHY编码。outer字段是显式模型选择，谁实际
生成/剥离仍未证明。原厂PD构造按当前WS63字节偏移516写地址，不套用3322/3372的右移
两位。供参考的H=2/H=5也没有被解释成这里的周期头模式。单段标准头仍来自同一codec，
B0/B1的N仅DATA，B2是组内ordinal0，不添加私有IB/CRC或把ticket写到载荷。

容量检查按**完整配置最大body**进行，即使当前只交1B/空SDU也不能绕过323B需求。
零长/短SDU是private协议边界测试，不是公开320B PCM输入或能力扩展。MIC预算、EM源
重叠拒绝、源/元数据所有权、原地址恢复、提交失败回滚和真实退休保护全部保留。单片
目标99合法，不沿用BN2的偶数限制；仍保留39bit/descriptor余量、已用counter和同目标
冲突检查。没有提前返还仍被原生引用的credit。

完整SDU的`received_before_us/received_after_us`来自调用者已绑定的access-layer边界，
新wrapper冻结该值，不用生成时刻、Host后来执行时刻或copy时刻替换。包括prefix/DATA
复制和tentative publication在内的3次原时钟检查继续使用相同窗口；miss不重选组。
本轮HOST里该边界是明确约定的夹具，**没有证明公开池接受就是标准接入层收帧边界**。
普通Host真实receipt来源/正常accepted timeline/线上身份仍需接入，不能凭这些模型
声明标准时序已完成。

元数据在短owner锁内冻结，然后释放锁再调用原single primitive；后者重查owner/
live/security/BN1配置/counter/资源/期限，复制后再次查live/security/profile。受控
HOST交接点变化分别得到SECURITY、STALE、STATE、TIMEOUT、STATE，均在EM变化和
publication前拒绝。调用者仍须串行持有不可变DATA并负责accepted map/事务/资源租约，
本地检查不制造这些协议证明。成功只代表本地接受，不等于空口结果或对端正式交付。

首次中间实现在wrapper外层锁内调用共享primitive，破坏其现有frontier时钟语义。
`single-body-handoff-targets-20261117-r1`用同一夹具、仅替换native_tx.c保留负对照：
旧中间源在`pair_depths[0]==0`处预期FAIL，当前正对照7/7通过。它是本次未提交中间
代码的反例，未曾烧录，不能归因到旧板端PCM。当前无上游外锁的HOST场景，frontier
首次时钟depth0，后续5次depth1；非frontier三个准入时钟均depth1。frontier测量的是
wrapper校验之后的共享primitive入口，不覆盖wrapper全部时间；不替别的调用者或
系统IRQ/WCET作保证。私有composition工作项合并receipt上界，避免把额外64bit形参
继续压入普通shim参数栈；不改变原gen/deadline/receipt的含义。

新增四个`iob_single_sdu_pipeline_{plain,secure}_{0,1}`：实际planner产出320B几何，经
原codec/owner/identified/周期/core完成正式有效receive及实际sink各一次，内容逐字节
一致，应用回调不在ISR。native wire99/origin94规范化到逻辑SDU5，正式sequence是5，
不是99或public ticket。完整段body的分段/N/ordinal实际参与校验，没有只靠旁路关联。
控制完成、传输、allocator、clock、MIC查询、constructor/return在这些HOST场景仍为
夹具；slot数据复制后清理EM也不改变随后交付。原绝对sink及60ms对照没有改，不是
校准E2E/100ms或低时延目标的验证。

现有RV32工具增加single-sdu场景，实际执行本机C与未修改的原厂构造器。36例：完整/
1B/空SDU、配置容量不足、EM源、publication超时、queued取消、inflight停止和重新
START；0/4B MIC与SED bit11两个**夹具值**，不是两板G/T测量。新36例执行24次原厂
PD、28次本地SDU退休通知、16次低层RX，其中包含短/空SDU，不能写成16帧正式PCM。
新增完整HOST四组合的正式core/sink与这16次低层回调分别计数。原生正常退休仍为
UNCONFIRMED，queued/inflight受控取消保留CANCELLED，不伪报air ACK。

由于共享submit原语有变更，最终候选全部重跑：ownership50、periodic-body40、
periodic-pair28、pair-window32、direct-sdu32、single-sdu36，共218例/181次原厂PD；
1099/1100 ASan+UBSan、1259工具、四SDK通过，424组件输入逐项一致。第一轮QEMU
collector因读取single镜像已GC的pair-only数组而FAIL，原status/日志保留；后来只纠正
新single采集范围，不放宽pair检查，最终全量重跑。中间1091/1095/1096、旧r1 SDK及
旧review记录仅属于其冻结源，不替代最终候选。独立Python逐字节检查body/PD、原厂
入口与EM store、严格整数身份/receipt/布局、退休及资源对账；漏/改/布尔值均拒绝。

证据入口：`artifacts/ws63-audio/single-body-review-20261117-r2/result.json`，包含
最终两模型、六组QEMU、四SDK源哈希、ELF/sign SHA、内存和选定入口帧；精确命令在
每个run的driver/commands/driver-command.json，必要工具/测试/README进入Git。示例：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/native_tx_contract.py NEWQ --case-set single-sdu \
  --profiles plain secure --qemu PATH_TO_QEMU --probe-dir PATH_TO_RSP_HELPERS
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
```

四SDK组件静态SRAM/RW相对e07保持：secure320为112155/112127、timed1440为173224/173196、
plain为107894/107866B，无新池/queue/task/credit；非SRAM分别+512/+512/+466/+514B，
可能含TCM可写区，不全称ROM。普通shared submit入口96→112B，origin shim仍32B，
timed window shim16→32B；service_channel48B、control_poll336/352/304B不变。
新wrapper在SDK .su为176B，service helper仍176B，两者普通ELF仍GC；QEMU helper
为192B、wrapper176B，不混用编译上下文。没有本轮新硬件水位或全路径/IRQ/ROM界。

普通固件仍opaque，当前只补齐实际C的单段责任接口并验证；silicon头生成/剥离、普通
BODY/BN2协商安装、真实RX标准身份、真实receipt、校准周期交付/时延、AUTO、同步/
恢复/安全/SLE/发现历史/高格式和长测仍未完成。先核实唯一责任再接入普通数据面，
不得按P−2/skip2、移动r1或扩credit/缓存开放未经证明的模式。既定高目标及M0～M5
仍ACTIVE，原HIL FAIL、UNKNOWN缺口、补零和UNCONFIRMED保持原判据，无新RF/板端结论。

最终源码提交`c8dd865706814b1fd9d1fc39344154fdd2d8d1ac`；统一索引
`artifacts/ws63-audio/single-body-software-20261117-r1/index.json`验证17269项，SHA-256
`b6fe729a3656c9ff3265662961ac32d5b6100c86000fa4c696a9b071d82bc855`。同目录release-binding
保存四SDK ELF/sign及全部组件源SHA；docs副本冻结在源码提交时，随后预算/计划由独立
文档提交绑定。HOST/SDK/原厂指令/RF/正式硬件回调范围分开，源码与索引不是完成声明。

## 完整 SDU 首次适配层接收与事件组身份（2026-11-17 接续）

承接 `c8dd8657`，本轮修正在普通 SERVICE_TIMING 调用链实际执行的时间身份，未将
opaque 入口猜测为标准 BODY。真实链为 public fixed-pool copy → core tx_poll（拒绝后
不会隐式重试）→ platform/session/channel → timing adapter claim → current group →
clock acquisition → immutable receipt assignment → 原 native submit_window → 原退休。
公开池接受、源生成、适配层 claim、原生完整复制/发布是四个不同边界。

旧 `collect_select_origin/cutover` 以取时钟后的 observed 选择 current..current+2；
软件反例中 receipt=1000000..1000001、observed=1010000，旧算法选6；新方法保留5，
其 cutoff=1002869，adapter返回 TIMEOUT 且不调用 native。该反例证明算法可能改组，
不证明历史板端某个缺口就是它造成。旧函数及旧判据保留作模型对照。

`audio_iob_sdu_receipt` 在 `ws63_service_timing_submit` claim 前后取本机TCXO区间，早于
current-group读取/取时钟。它定义为本地 Controller-adapter 首次接收完整借用SDU的
工程边界，尚未证明等同于标准接入层或硬件FIFO收到；不是public提交时刻、生成时刻、
Native接受时刻或物理校准。一个backend拒绝结束当前ticket，不新增排队或改组重试。

新 `collect_assign_received_origin/cutover` 复用原 at_origin/at_cutover，不另建时间
计算器。使用同一冻结capture投影，仅以整个receipt区间选择组；跨保守opening区间
返回BUSY，超出有限搜索范围返回STALE，代次、30bit radio wrap、39bit counter上界、
accepted新锚/new_tx_ready检查不删。OK仅表示组身份唯一：adapter另查receipt.after
和observed均不晚于原cutoff，之后native仍在复制/发布前后检查同一个窗口。迟到不
拟合origin、不移动r1、不把已到达SDU装到新组。源生成时间和正式RX reference语义不变。

success/rejection原固定记录分别保留receipt；scope v1共最多8条（各4），省略数量明确。
任务退休出口输出 `SERVICE_SDU_RECEIPT`；活动流无逐帧printk、heap、新任务/队列或credit。
原 `SERVICE_REJECT` flags4仍表示已通过选择准入，未通过时原target/after/through仍为0；
新receipt行独立保留“身份已知但不能装载”的组，保留原错误码和历史日志解释。
独立工具将entry已过cutoff与clock工作后过cutoff分开，不能把墙钟差当纯CPU或无线丢包。
有限前缀证据不能证明所有失败逐帧闭合，omitted非0不报告all_attempts_recorded。

该实现不改变头部/PCM字节、align4、MIC预算、EM源重叠保护、原地址恢复、安全退休、
credit、RX准入、缓存、r1/2ms或时隙。SERVICE_TIMING构建仍限既有隔离1440B配置；
320B C适配测试不等于新增320B板端定时配置。普通opaque320B SDK是独立回归控制。
头部真实生成/剥离、正式线上SDU身份、硬件receipt边界、校准交付、原生更新/AUTO及
高格式目标继续未完成；没有使用309的RF替代301/305，也没有本轮设备操作。

clock_late只标记首次claim至时钟返回观测点已越cutoff；该墙钟区间还包含group读取、
IRQ/抢占/等待，不能仅凭此计数归因纯CPU或某个函数耗时。反例夹具只改变clock等待。

本轮实际软件验证：最终640B/1440B池ASan+UBSan为1100/1101，工具1267；四SDK均通过，
全部426组件源输入与两模型一致。证据分别为received-sdu-models-20261117-r2、
received-sdu-1440-models-20261117-r1、build-received-sdu-*-20261117-r1，最终独立复核
received-sdu-review-20261117-r2。原策略负对照received-sdu-policy-negative-20261117-r1
只替换platform/ws63_service_timing.c为10bba5ab版本，其余425文件相同；同一实际C测试
旧入口返回OK而断言失败（纯模型另证同条件旧选择器改选6），当前返回TIMEOUT、组5且native未调用。时钟/原生资源
是夹具；不称Controller实际指令、空口或并发硬件验证。最初focused两次失败属于测试
夹具错误（39bit搜索上界、TCXO参考相差10ms），原日志保留，不冒充真实固件故障。

隔离timed1440组件SRAM/RW173224/173196→173408/173380（+184B），非SRAM+1255B，后者
可能含TCM可写段，非纯ROM。timing submit入口192→208B；assignment240B、at_origin256B
与旧对应入口相同；退休rejection输出96→144B，control_poll352B不变。普通两secure320
及plain-restart静态内存、选定入口帧和签名固件字节均与c8dd候选相同。无新pool/task/
credit；无本轮板端水位、完整调用链/ROM/IRQ/异常上界。沿用8KiB/7KiB工程门槛，不能
把入口帧差直接变成安全栈峰值保证。未新增QEMU轮次；native_tx/service_tx及头文件未变，
上一里程碑218例/181原厂PD保留为之前证据，不写成本轮重跑或硬件标准封装通过。

本阶段源码提交`87bfb07278bcc34dac96910450c4606d2ea866b5`；统一索引`received-sdu-software-20261117-r1/index.json`
验证5840项，SHA-256 `1fccf96cbeb518d9e1b4b553a5b304851baa72710622617c447ed5cd10c1c9f7`。release-binding保存426源及四SDK ELF/sign SHA，
精确复现命令位于各run的driver/commands/driver-command.json。文档冻结副本属于源码
提交时；随后本阶段预算/计划更新由独立文档提交绑定，不覆盖原失败或既有索引。

## 原厂计数源与 Host ICB 消费者（2026-11-17 接续）

本轮接续87bfb072，不改生产数据面/协议配置；继续用户选择的软件核查，无设备/RF。
原组合虽执行原厂PD构造，但cal_basecnt/get_base仍是替代函数。新增明确选项
`native_tx_contract.py --counter-functions native`，同一个原sender/codec/重组/退休
组合改用017a原库的两个未修改函数；不再仅靠夹具返回descriptor/wire两个数。
默认fixture对照保留，原证据不升级。此变更仅影响测试/正式工具，不启用新板端模式。

```text
声明的post-START软件组字段env164/232/236 ──原厂cal_basecnt──→ descriptor base
声明的SED TX64/66/68及RX70/72/74      ──原厂get_base────→ 独立39bit PDU base
完整业务SDU → 原codec视图/owned copy → 原PD构造/上述原厂计数 → 传输夹具
             → 标准BODY身份/分段/N校验 → 原周期重组callback → 原SDU退休join
```

env与SED在每个**模拟producer步**之前由夹具声明，未执行真实START/ES/EEQ或DMA；
不是借helper执行证明事件状态天然一致。allocator、时间、MIC查询、list、transport和
退休仍为夹具。原厂helper在vendor bank实际执行，入口/参数/输入字节/返回值及PC
保留；实际原PD四函数的边界、store/readback、业务内容、容量/EM拒绝、取消/退休、
恢复原地址和credit原判据继续执行。没有新增sender或PCM池。

每种mode/profile首个正例额外运行16个BN1/2×8计数输入组合，覆盖0、2、65534、65536、
0xfffffffe、0x100000000、2^39−4、2^39−2；分别查询TX/RX，并检查helper未修改env/SED。
高字节bit7置位仍按7bit提取；cal输出是64bit算术，临界可返回2^39，绝不将其掩成
合法native counter或自动证明owner可跨39bit回绕。原owner39bit门禁保持，预检不
代替完整边界上的生产owner/真实事件生命周期验收。

同一两片BODY例：标准组内SDU ordinal为[0,0]，原厂PD+2低5位为[0,1]。这直接证明
在该显式软件组合中二者不同，不能把PD低5位当作标准SDU编号。不能反推任何硅片
头字段自动生成行为或全部硬件模式的字段名；线上标准身份仍需核定实际责任接口。

新Host静态证据：`gle_hci_tl_recv_data_buff`在type164分支选择
`hci_tl_gle_recv_icb_data_proc`并入外部FSM；后者完整函数只有ret，没有拆头/重组/
向上交付。`audit_iob_abi.py --framing-only` proof v3核查两个额外原函数及分支、
handler重定位和队列目标，保留反例。它只闭合所选Host分支；上游callback注册和
transport buffer lifetime未全证，不能从ret推断必然泄漏或已经安全释放。也不能
以它推断硅片没有加/剥头；当前ISR owned-copy/任务回调桥保留，未增加第二处理者。

最终新执行：native single36例/24PD、native pair32例/32PD，两个真实计数函数
416次（cal176/get240），64次边界执行为上述16种输入在两mode×两profile重复。
默认fixture控制36例/24PD。总104例/80原PD、76本地SDU退休和40低层RX回调；部分
single为短/空SDU，不能合并为40正式PCM或板端回调。全1270工具测试通过，原C数据面
只在QEMU组合执行；本轮没有新增HOST全套、SDK、硬件或Hi3322实板测试。

所有新QEMU组件源426项一致；与87bfb072相比唯一组件变化为
`tests/test_native_tx_contract_rv32.c`，其余425个（含全部生产C/H/配置）逐字节不变。
该测试文件不编入SDK，未把旧1100/1101或四SDK写成本轮重跑；不报告新的板端栈水位、
静态内存变化或完整调用链保证。QEMU边界局部数组属于隔离测试，不是Host任务预算。

首native-single-r1中全部实际C例通过，但审计器把case74的两次构造按一次计算而
报4例FAIL；原FAIL/result和raw保存。修正按真实capture次数核对helper调用后，冻结
源码重新执行r2两模式。首Host审计r1带当前ELF，因旧allocator证据固定RAM-list地址
与新ELF重定位不符而拒绝，原异常/选定段保存；r2仅审计本轮相关的archive/ROM范围，
不放宽allocator检查，不宣称新ELF allocator或live layout通过。

复现命令、原指令、raw与独立结果：native-counter-{single,pair}-20261117-r2、
native-counter-fixture-control-20261117-r1、abi-host-icb-framing-20261117-r2、
native-counter-review-20261117-r2。独立复核必须显式
`counter_functions_required=True`，不得丢字段后退为legacy。silicon封装/剥头、真实
线上SDU身份、完整标准数据面/正常更新/AUTO、安全恢复/同步/校准时延/高格式/长测等
M0～M5继续未完成；本项证据不等于完整音频或标准互通通过。

本阶段源码提交`8e6a3702d5469f894f8b42d27c18c01bd850d40f`；统一索引`native-counter-software-20261117-r1/index.json`
验证3163项，SHA-256 `53e199998bb45109faaa3bf4dfead8c20be81c6461b813af40cc29e2fbeeb759`。release-binding绑定426组件源、唯一测试差异和无新
SDK/HOST/HIL范围；文档冻结副本属于源码提交，后续计划/预算由独立文档提交绑定。

## RV32 公开 PCM 提交至正式回调和数字消费的组合（2026-11-17）

接续b9b65fa0，回到标准数据面而不重复D1。上一组合只执行原厂构造/计数及低层
周期callback，本轮新增同一次RV32执行内的公开core、正式应用callback和数字sink：

```text
纯320B PCM → 实际audio_submit固定池copy → 实际audio_poll
 → [测试backend适配] → 实际service_sdu/原native owner/prefix+DATA/align4
 → 原厂init/fill/prog/dataid和cal_basecnt/get_base（未改指令）
 → [借用的已构造BODY传输夹具；不是RXPD/空口]
 → 实际identify_geometry/标准SDU字段与分段/N校验/周期重组
 → [测试backend接收适配] → 实际audio_backend_receive/原core固定池
 → 实际audio_poll → 正式应用receive → 原绝对本地播放轴consume
```

使用原sender、ws63_service_tx metadata join和两native credit，没有第二发送入口或
板端PCM池。test专用core存储不编入SDK。每帧从公开API接受后覆盖原输入，native
拥有后传输，push后覆盖借用BODY，Host take后覆盖EM；最终callback/sink仍逐字节
验证原内容。标准BODY参与实际解码与身份校验，不从旁路hash/ticket恢复载荷或编号。

每个场景8帧，源1000..71000us、周期10ms（8个周期为80ms模型时间）；本地交付
11000..81000us，原60ms sink消费71000..141000us。源数据为既有固定种子模式按帧
异或，PCM内无私有标识/CRC；外部记录的FNV仅作独立一致性审计。标准组内SDU为0，
完整SDU编号5..12由声明的原生PDU origin/当前batch及接受参数推导，不把它写进PCM。
两片按逆序送达，片头SDU/分段/有效长度直接校验，再由原唯一固定重组池组合。

测试矩阵BN1/BN2 × raw SED168=0/0x800 × plain/secure-MIC-query共8个场景。
raw SED位不是新标准模式或无线G/T角色声明；secure只执行MIC4B查询、容量/长度与
安全适配夹具，不执行真实加密/配对/MIC计算。radio组/env/SED初始化、普通协商/
能力证书、Controller退休指示及transport均为明确夹具，不是实际START/ES/EEQ/RXPD。

源最后一帧交付后，在81000us请求正常STOP，禁止新提交，沿原绝对轴排空已正式
交付尾帧至141000us；不移动r1、不扩缓存/credit。STOP后旧代次RX返回STALE，
START复用同一模型channel（ENABLE一次、START两次），再STOP/RELEASE。**本轮没有
再次START后的新PCM帧**，不能称重新开始的PCM已通过。RELEASE夹具先声明native
退休并执行实际C owner close/原址恢复，随后才给core完成证书，不能提前伪造退休。

独立工具核对每一帧源、正式receive、consume hash和序号/计划消费时间、每片完整
标准BODY字节、所有28B TXPD字节、native-helper原输入/返回/PC及资源结账。
记录8×12元数据和8×2固定BODY/PD快照；只存在于隔离测试，不逐帧打印或修改业务。
formal_core_required/counter_functions_required必须显式true，缺失/损坏/降级拒绝。
有限模型数据不是源生成→接收消费的真实跨板时间，也不是r1精确映射或WCET保证。

本轮测试代码较b9b65fa0只增加native_pcm_contract.h并修改原RV32测试入口；生产
core/codec/native TX/RX/service/timing及SDK构建入口全部相同，普通BODY仍未启用。
原测试32KiB代码区装不下公开core，增加仅QEMU使用的audio code/workspace区并保留
分区断言，不更改板端linker或扩大板端RAM。旧75/76场景的编译/布局/采集失败保留，
不冒充本机原PCM故障；最终独立结果和精确复现命令在formal-core软件证据索引。

未闭合项不变：WS63实际唯一封装/剥头责任、线上RX标准身份、普通已协商配置到
BODY模式的执行接入、normal full update/AUTO、校准时延/真实资源故障恢复/安全/SLE/
4MHz高格式双向加密低时延和M0～M5长测。本轮不烧录/复位、不改E310接309状态，
不以当前组合替代两板正式回调或标准互通验收。

最终`formal-core-native-20261117-r7`：8场景、64公开提交/正式receive/数字消费/
public TX退休、96原厂PD，全部实际C和完整独立字节审计通过。原single36/pair32
回归另有56PD；合计76例/152PD、原helper864次（cal368/get496）。工具1282项通过。
三组428组件输入逐项一致，且与b9b65fa0相比仅上述RV32测试文件变化/新增；原生产
输入全相同。本轮未重跑完整HOST套件或SDK，不把先前1102/1103/四SDK写成本轮重跑。

隔离plain测试镜像：audio_text15120B、C text30152B、formal_bss39080B、普通bss26356B，
原vendor576B，EM4096B；均在测试分区断言内。这是QEMU测试布局，绝非Host任务栈/
板端RAM预算或固件可部署布局。没有新板端栈水位/最坏时延/并发安全证明。

原失败按实际层记录：r1测试字段拼写编译失败，r2旧code bank越界，r3本机套接字
权限未执行；r4测试RELEASE过早给证书/尚未声明native退休导致owner close拒绝，
另有未使用计数符号被GC的采集失败。修正为退休夹具→实际owner close→core证书。
r5实际C通过但旧未引用preimage符号GC致采集失败；r6中间审计通过，r7补全28B
逐字节oracle后冻结重跑。未回写旧FAIL，未把夹具/采集故障解释成真实无线故障。
最终复核见`formal-core-review-20261117-r1/result.json`，命令和原始指令/调用记录在
各run的inputs.json、commands.json、case-*.json及linked.asm。

本阶段代码提交 `be54e8c1535260a7868da252bbc02c01cbd1f10b`；统一索引
`formal-core-software-20261117-r1/index.json` 验证4652项，SHA-256
`5f5591bf6dfe0889a27bc575da53e916904550788dd9f7b507c234db3cd5dcf2`。
release-binding保存428源码blob、所有最终QEMU镜像及原失败身份；文档快照为代码提交，
后续预算/状态绑定另存，不覆盖原固件或失败记录。

## 本地立即接收入口与定时入口共用标准校验（2026-11-17）

接续f5f5958c发现实际接口缺口：普通平台基线使用audio_periodic_init/push本地立即
组帧，而现有标准BODY/identified入口只接受timed对象。不能为接头而把本地now改叫r1，
也不能在平台另写一份跳头/身份解析。新增audio_periodic_push_identified_local复用
同一内部push_identified/push_framed校验，随后进入原untimed assembler。

- 输入仍为已确立边界的标准BODY与独立取得的identity；按标准SDU字段/segment/N
  验证，按逻辑SDU/fragment归一化，不能将带原生起点的PDU counter直接除片数。
  新入口只接untimed对象；定时/本地API交叉调用返回STATE，原timed r1/deadline/
  projection、恰好r1拒收及本地2ms策略均未改。
- 本地now/deadline仅控制现有组帧存活；完整SDU可能在push内callback，r.busy及
  借用至返回/禁止重入的原任务契约保留。无ISR/app内联新增点、heap、队列或池。
  输出time_quality=LOCAL、reference_us=0、delivery.version=0；不会伪造协议target/
  projection、源生成映射、缓存预算或校准质量。不用于替代已要求的周期r1交付。
- BODY/身份损坏或别名在进入原组帧前拒绝；成功进入后保留原重复/冲突/partial expiry/
  STOP语义。局部deadline失败仍遵循原untimed API的过期清理契约，不承诺所有失败零状态变化。
- 普通ws63_service_channel仍未切换；还须确认真实Controller唯一封装/剥头及身份
  来源再接入。新入口不自动探测PCM首字节、不写P-2、不RX skip2、不授权硬件模式。

新增两个HOST入口：local标准BODY→原重组→正式core callback→绝对本地sink，每种
存储ABI下两种测试载荷角色各8帧，16正式receive及16消费，含SDU16bit回绕与原生
counter起点94；角色为模型数据角色，不是板端G/T交换。另一入口验证跨mode、错
代次/身份/SDU字段/alias、now==deadline、逆序/重复、同步借用callback及partial LOST。
本地metadata缺失协议时刻是明确契约，不是日志缺失；补零不计为内容通过。

最终640/1440池ASan+UBSan为1104/1105，1282工具通过；两SDK（secure320及timed1440）
构建/原链接检查通过，428组件源与模型/QEMU逐项一致。普通和定时候选的sign均与
各自前序候选逐字节相同，identified/local入口均GC，组件分账及选定入口帧亦相同。
因此不能把新HOST API通过写成板端采用标准BODY或新板端功能验收。

重构后的原timed链另在RV32执行8场景：64公开submit/receive/consume/TX退休、96PD，
完整原factory指令及独立审计通过；**新local API没有在QEMU或开发板执行**，不将
该64帧归给新local API。本轮无设备操作、无新physical源时长/延迟/栈水位或RF。
复核periodic-local-review-20261117-r1/result.json；源/原始命令与日志在同名前缀
models、build及timed-rv32-regression目录。唯一头责任/普通标准数据面、正常AUTO、
安全恢复/SLE/配对历史、校准时延/高格式低时延和M0～M5仍未完成。

代码提交 `9c609f01fc304ef9277c27df8031c37fd82c9519`；统一索引
`periodic-local-software-20261117-r1/index.json` 验证3118项，SHA-256
`85ec1a992e8925d6602090f61bacf2edb1db7dc3a542a898407e30444586e587`。
release-binding逐项绑定428源码blob和两SDK ELF/sign，新local HOST与timed RV32范围分列；
代码提交时文档快照保留，随后计划/状态/预算由独立文档提交绑定。


## 标准 BODY 接入实际 service channel 的隔离软件路径（2026-11-17）

承接fbee683b，用户明确暂不改接E310 RX2（仍属23121309），继续软件核查。
没有运行中的音频实验被中止；没有操作301/305/309、RF、逻辑分析仪或音频外设。
前文各轮“入口GC/未接adapter/未在RV32执行local”的结论保留其版本范围，
本节更新的是显式候选，不是普通固件和空口责任已经闭合。

### 已接通的位置和责任

普通入口仍为纯320B opaque input。显式 `--pcm-body-transport` 构建才采用：

```text
应用纯320B PCM + 实际source generation / generated_us / ticket
 → 原audio_submit固定池 → audio_poll → ws63_service_channel_submit_origin
 → body_extent：仅320B/10ms、PDU327、BN1/FT1
 → ws63_service_tx_submit_periodic_fifo（共用SDU租约/发布/撤销）
 → audio_iob_periodic_sdu_views（标准3B适配头＋借用320B，无临时PCM大拷贝）
 → ws63_native_tx_submit_input_origin（冻结prefix/元数据，原生FIFO，不伪造collection window）
 → 原ws63_tx_submit_owned、align4/块界/MIC/EM源排斥与有界复制
 → 原IOB队列/原厂TXPD构造 → 原退休 → Host take → SDU join → 公开完成/credit

现有native RX ISR固定池 → 原Host任务callback/父连接/代次/安全/状态检查
 → receive_identity（实际native PDU元数据和已接受wire，不读取旁路日志）
 → audio_periodic_push_identified_local
 → 标准segment/N/组内SDU校验 → 原固定重组池 → 完整SDU
 → 正式任务receive callback → 原公开接收池 → 绝对本地数字sink
```

软件BODY边界由此候选显式建立，**不是识别PCM前缀后自动猜测**。标准SDU字段
参与接收校验及完整交付；不使用本地ticket充当线上SDU编号。当前一组一个SDU，
线上组内编号为0；逻辑音频序号由已检查的组/PDU起点推导，按代次隔离。
未实现的非周期、可变几何、更多SDU/group不开放。候选实际native路径限BN1；
BN2仅存在于独立软件组合验证，不发布为硬件能力。

这是标准BODY通过旧opaque native输入的**传输实验**。WS63 silicon是否另外生成/
剥离适配头仍未独立确认，因此普通构建不启用、普通PCM campaign明确拒绝version1，
不让旧验收器将此候选算作普通标准封装/互通通过。没有新增第二套sender、RX队列、
Controller协议所有者或线上的私有字段。Hi3322/3372的H、地址单位和偏移仍不移植。

### 内存及长度闭环

```text
本组件拥有的GLE块 [B, B+stride)
  B+2 = 分配器原node数据偏移P0（保存，真正退休/close后才恢复并释放）
  A = 原align4保护选择的合法起点
  A: [B0 B1 group-SDU] [320B PCM] [仅预留的MIC容量0/4B]
      <------- BODY323 ------->
  node+4 / 最终TXPD+4 → A（WS63已核对构造器的EM字节偏移）
```

A必须仍满足4字节对齐；不是P0−2，也不假设PCM自身起点A+3必须4对齐。
原借用输入/块界/容量/MIC预算、EM源重叠拒绝、提交失败不发布、原地址恢复、
真实退休与credit保护保留。旧两字节错位和EM源重叠各自的历史根因/失败不合并。
本候选标准完整段为 `00 0a 00 + 320B PCM`；N=320，仅业务数据。
native输入323；原厂fill根据MIC查询将TXPD长度设323或327；CRC不写入软件BODY。
当前原wire PDU容量本来就是327，无需改为另一数值。选定linked/type软件布局中
完整MAC数据327（outer4＋BODY323），加MIC为331。TXPD323/327并不是完整PHY长度，
更不证明outer/type/CRC/MIC由当前硬件正确自动处理。本轮未改PHY/时隙/重传/预算表。

### 时间、完成和构建契约

- FIFO是独立选择，不是targeted失败后的回退。两种提交API强制检查window有无；
  同一native open内不混用FIFO/targeted/pair调度。generated_us不被替换成复制时刻。
- 本候选继承基线的LOCAL立即交付，reference_us=0、delivery.version=0。
  now/deadline只管理组帧寿命，不是r1。不能据其sink本地时间宣布周期交付或端到端延迟。
  原timed入口、r1/2ms门槛和绝对sink轴不变；后续正常周期定时接入仍须闭合。
- STOP保留数据路径；源停供、原生退休、已正式交付尾帧排空、再次START和RELEASE
  仍走原所有者。资源退休后归还credit，TX UNCONFIRMED不改为空口成功。
- build flag仅接control-node1/2、已有服务/PCM、ready-gate、lead20、parent timeout5000、
  1000ms源；secure必须同时fresh-pair。拒绝与timing/AUTO/1440/PSK4M/恢复等候选混用。
  1000ms是预定候选业务时长，**本轮没有真实源运行时长**。

验证结果、精确命令/源码/固件身份与失败目录见本节后续证据绑定；硬件和唯一RF头
仍为未验证，安全/恢复、320B交付差额、UNKNOWN、补零、高格式低时延/AUTO及M0～M5
继续未完成。本节不是将原失败改判，也不是新增支持能力声明。


### 本轮软件验证结案（无硬件）

- `body-transport-models-640-20261117-r2`：1123/1123；1440存储ABI对应目录：1124/1124，
  均ASan+UBSan。新增actual-service-channel模型分别执行两个本地角色：正常OPEN夹具、
  320→323实际codec/SDU入口、source origin、无credit、退休、坏SDU字段/错误长度拒收、
  323→320正式callback、STOP保留路径、再次START、RELEASE。native设备/控制完成仍为夹具。
  原SDU/native组合增加FIFO六场景×plain/secure/secure_checked；旧66场景保持，总84场景。
- 1287项工具测试通过。普通campaign拒绝BODY version1及非整数版本；不让未知模式退回旧验收。
- `body-transport-local-rv32-20261117-r1`：8/8，64公开submit、64正式receive、64实际模型消费、
  64公开TX完成、96原生PDU退休。**新local标准入口本次确在RV32执行**。逐帧BODY全字节和
  每个28B TXPD全字节独立重建；原厂四构造器和两个counter helper的原指令均执行。
  两PDU逆序接收/逆序退休也覆盖；BN2是模型，不是当前候选/硬件能力。
- 原timed回归 `body-transport-timed-rv32-regression-20261117-r2` 同为8/8和64/96；
  它与local分开选择和验收，不能互相替代。QEMU每例是8个模型周期；均非物理源时长、
  校准时延或持续PCM。STOP后检查再次START状态复用，但**没有在重启后继续发PCM**。
- 四SDK `build-body-transport-{plain,secure}-node{1,2}-20261117-r2` 构建/实际链接检查通过，
  新decoder和SDU入口确实linked。调用审计沿实际新wrapper→submit_input→原owned submit，
  不搜索其他旧入口充数。两普通控制SDK `build-body-control-{secure320,timed1440}-node1-20261117-r2`
  构建通过；local decoder仍GC，原候选未被默认替换。
- 控制signed镜像**不再逐字节相同**：组件非SRAM输入各+6B，具体为普通receive_init +4B、
  work_open +2B；C中的默认PDU/maximum取值局部化引起生成代码变化。SRAM/RW及选定控制帧
  保持；原控制镜像和原板端结果保留，新控制镜像没有烧录。不能写成binary equivalence。
- 对账与源码一致性：`body-transport-software-review-20261117-r1/result.json`，
  429组件输入在两个模型、六SDK、两成功QEMU快照中逐项一致。精确ELF/sign SHA在其SDK表及
  各manifest；所有结果均未给出RF唯一封装、安全/自动恢复、完整周期交付或M0～M5通过。

失败保留：SDK plain-node1 r1生成镜像后被旧入口审计拒绝；原timed RV32 r1的执行status=1/
line=0，但采集器读取关闭模式已GC标记时KeyError，整轮仍FAIL。r2显式要求选中local时必须
读取真实标记，未选中才允许旧格式缺省；不把缺失local标记自动当timed通过。原fixture
缺printk/组合START、CLI模式上界错误的失败日志也保留。没有删改旧硬件FAIL或统计门槛。

2026-11-17 本轮证据绑定：代码提交 3d16f1084b97ea71d503c07d73e24c3f18d49d94；
统一 body-transport-software-20261117-r1/index.json 验证8971项，SHA-256
0535e86bf03e0e4b0cdebba6b89e7ff40fc699626d15e1b20240f9721e4beaf8。
release-binding验证全部429组件commit blob及对应模型/SDK/QEMU快照；原始失败与
普通控制+6B差异一并保留。软件验证通过；无本轮硬件/RF或M0～M5完成声明。


## 有版本的BODY取证入口（2026-11-17，接续58687dd0）

复用现有layout/TX envelope/RX envelope：首TX保留合法块前置区、完整native输入、
原构造及post-START TXPD/SED；首RX保留释放前RXPD/SED与完整队列输入。固定容量、
原所有权校验及安全字段脱敏不改；退休后任务输出，无新增ISR打印、队列或C数据面。
SDK显式BODY＋三个capture flag，必须secure/fresh-pair，才声明observation_version1。
BODY transport_version1本身不证明取证完整；旧无capture候选不能冒充新入口。

control_campaign新增--body-transport-capture，先严格核对两个build版本、320/10ms、
1000ms、640池、60ms、ready-gate、lead20/parent5000、secure/fresh-pair及完整envelope。
复用公共control/resource配置检查；普通campaign拒绝BODY的原入口不放开。原始manifest
不清除BODY标记、不改写普通判据。专用analyzer报告aggregate pass=false及独立transport
witness，不能将取证成功升级标准音频验收。新CLI由既有授权范围内的标准nRESET采集，
不会烧录；烧录仍由原serial_flash.py明确执行。本轮未改标准wire、PCM、时隙/缓存/
r1/2ms/credit、原生RX释放或应用回调。

独立observer按已选模式从合法native输入起点解析标准三字节BODY（N仅业务字节），
严格比对whole/periodic/ordinal0/length323、全部320B业务内容，核对最终TXPD与RXPD长度
及所有者。它不将P-2旧前置区解码成同步头，不RX skip、不把native取数器猜成SDU。
正式SAMPLE四条独立CRC、END/公开池/periodic totals/数字消费、原生安全退休credit及
SOURCE_RUN实际生成首末时刻分报。首RX必须能与正式回调的序号/业务frame关联；两端
immutable首TX/RX还须wire/counter/frame/BODY hash一致，缺证据不挑另一个样本充数。
这只是本候选的first-packet关联，不证明所有空口SDU、校准时延或加密算法。
legacy pcm_tx_success仍按tx_error==0显示；UNCONFIRMED不伪装成空口成功。

软件验证：1294工具测试（新增7项为合成记录/前置准入测试，非HIL），四SDK构建/原
链接审计通过，429组件输入均与3d16f108相同。没有修改生产C，未重复HOST/QEMU既有
结果作为新结果。原focused-r1夹具字段/元数据校验失败保留；r4最终定向7/7。
软件源码/SDK SHA见body-capture-software-20261117-r1/build-review.json。

硬件冻结矩阵（执行前记录，未在本软件提交中宣称已执行）：按顺序
 G301 opaque → G305 BODY → G301 BODY → G305 opaque →
 G301 BODY → G305 opaque → G301 opaque → G305 BODY。
每种角色/模式两轮，source配置1000ms，每轮30s全观察；真实source时长以SOURCE_RUN为准。
只用23121301/305，E310仍309。普通opaque与BODY均启用相同已有envelope，其他无线/媒体
参数相同。各轮保留flash receipt、held-reset、UART、完整分析，不以legacy aggregate
FAIL或首包不匹配重写结果。若异常/资源未静止/设备占用，停止矩阵、保留剩余未执行，
先调查，不自动重置掩盖失败。此矩阵仍不是正式周期交付、完整安全/恢复/SLE或长测。


## 两板 BODY 实际传输与正式交付（2026-11-17）

源码/工具提交 `4853448f1f42648b841b5ff0631256e872ddba7b`；生产C仍为3d16f108。
按执行前冻结矩阵完成8轮，四opaque/四BODY，各两种物理G/T分配每种模式两轮；
没有跳过失败、替换首包或改变源长度/门槛。16份UART及16份flash receipt都保留。
只操作23121301/305；E310 RX2仍309，无RF接线变更、LA、I²S或其他设备操作。
独立回放8份control-result与原记录逐项相同；独立检查16份held-reset/唯一boot、
UART SHA、正式callback CRC、原生envelope/资源。软件1294项与四SDK构建通过；
429组件输入与提交blob匹配，旧HOST/QEMU不冒充新执行。

| 轮 | 模式 | G板 | node1/node2提交 | node1/node2正式接收且消费 | node1/node2补零 |
|---|---|---|---|---|---|
| 1 | opaque | 301 | 100/106 | 99/100 | 3/0 |
| 2 | BODY | 305 | 100/101 | 94/98 | 5/2 |
| 3 | BODY | 301 | 100/105 | 101/100 | 0/0 |
| 4 | opaque | 305 | 100/105 | 101/100 | 0/0 |
| 5 | BODY | 301 | 100/103 | 99/100 | 0/0 |
| 6 | opaque | 305 | 100/105 | 99/100 | 2/0 |
| 7 | opaque | 301 | 100/105 | 101/100 | 0/0 |
| 8 | BODY | 305 | 100/105 | 101/100 | 0/0 |

node1为本轮应用client/G，node2为peer/T；物理板交换，不声称完成独立于G/T的所有
应用角色组合。每轮source配置1000ms、观察30s。SOURCE_RUN实际首至末生成完成跨度
989462～1049960µs；这是16段有限源，不是30s持续PCM、1h或24h。node2按远端STOP
结束，可能生成更多尾帧。不得拿两板first_us直接相减计算端到端延迟。

BODY四轮：源实际生成816，提交814（拒绝2），正式收到/消费793帧，即253760B业务；
opaque四轮：生成/提交821，正式收到/消费800帧，即256000B。两组内容错误/重复交付均0；
BODY补零7/原生错误描述符7/RX已关闭后到达8，opaque补零5/错误描述符8/RX已关闭8。
原生错误描述符可能不对应业务帧，不能将这些计数拼成逐帧因果或空口丢包率；补零不
计有效接收。现有capture没有逐次补零序号，不能宣称本模式逐帧归因已完成。
各端正式回调四条SAMPLE CRC独立重建，共64条；所有回调的内容正确性另有固件逐帧
校验计数，不能把64条采样称为独立捕获了所有793帧。

四BODY轮的8个传输方向都有严格同首包证据：
- 本端首TX完整323B与对端释放前原生RX的323B SHA及全部字节一致；同wire/native
  counter/源frame，并与对端正式SAMPLE序号及320B CRC关联。没有选更晚包替代缺首包。
- 实际起点是标准 `00 0a 00` + 320B纯PCM；N=320、whole/periodic、组内SDU0。
  标准字段实际参与板端接收校验、完整SDU和正式任务回调，再到数字sink，非旁路日志
  替代数据面。当前一SDU/group，不能将组内0或native counter解释成跨会话全局SDU号。
- TXPD最终指向对齐packet起点，原厂长度327；原生RX length323/raw327，拆头后应用
  仍320B。wire配置PDU上限327与native长度/完整PHY字段仍分别解释，未RF测完整帧。

本轮运行分配器快照均为em_size32768、stride1532、block29412(0x72e4)、
original29414(0x72e6)、packet29416(0x72e8)、capacity1528。这里均为EM字节偏移，
CPU访问用当前版本EM_BASE(0x49010000)+偏移，packet为0x490172e8、业务起点0x490172eb；
post-START TXPD仍保存packet偏移0x72e8，不套用参考芯片的地址右移。
```text
0x72e4..0x72e7: 48 00 0a 00  （已有前置区；begin/installed快照未改变）
0x72e8..0x72ea: 00 0a 00     （本软件明确拥有的标准BODY头）
0x72eb..      : 320B PCM      （业务起点packet+3）
```
这里的前置区不命名为同步头/安全头，也不能据本轮快照倒推11月3日旧失败的前两字节。
保留align4及原地址恢复保护；本轮说明对齐的packet起点后，业务数据+3可正确交付本模式，
不是DMA/AES通用机制证明。close后的原节点值未冒险追读，不能把buffers=0当独立地址
恢复读回；恢复逻辑/组合执行及实际资源退休各按其证据范围报告。

这些证据证明显式软件BODY经当前opaque边界存活并被正式解析，**仍不能排除额外的
silicon/RF外层封装**，更不证明唯一生成/剥离责任、标准空口互通或认证。四BODY轮的
transport_content_observed=true，所有轮aggregate pass=false、header_owner_proven=false、
standard_RF_proven=false、full_acceptance=false；原有控制/顺序/配置/时序失败项保留，
不能全部归为验收器误报。普通固件仍opaque，不发布高格式/新时长/分片支持能力。

资源与STOP：16端public/native池归零、两credit恢复、无TX过期。opaque41/BODY40个
已交付STOP尾帧全部消费，公开cancel_before/after均0。每轮是正常STOP→RELEASE；
没有新BODY通道再次START后发PCM，也没有无复位循环/长期堆增长证明。TX仍全部按
现有能力报UNCONFIRMED，不能将安全退休或对端收包改写为空口确认。最大记录Host
checkpoint3924/8192(Body最高3764)、overflow0，非所有异常/安全路径栈上界。

轮2/T301的2次拒绝明确为公开NO_CREDIT，源index13/31，tx_used2/credits0；不等于
已证明Controller耗尽。该端ticket12的program6795386→return6812205→take6812971µs，
index13的attempt6811504/observed6811592µs落在return前；只证明至少一个在途占用仍未
退休，另一槽当时状态未完整记录。阶段总体max(program→return)=17087µs，
max(return→take)=2579µs，不是纯CPU或最坏界，也未逐帧对应两拒绝。后续继续追真正
资源退休/Host唤醒，不能先增credit/队列/播放缓存。BODY分支及冷OPEN标记改变实际
启动相位，8段短测不能支持模式性能优劣或迟到因果结论。

证据：body-capture-hardware-20261117-r1/matrix.json、各control-body-capture-*原始
UART/reset/flash、body-capture-hardware-review-20261117-r1/result.json；源码/ELF/sign/
复现命令及独立回放由统一body-capture-validation-20261117-r1/index.json绑定3841项，
SHA256 `0a626df12389bb77b42689a604b568779f1c8b5ccb42cd4088d8e31c289e5f95`，完整性校验通过。
下一继续credit持续供给、BODY保留通道重启/旧代次隔离、正常r1/时钟预算、0x25/0x26
真实安装/读回与AUTO，以及安全/恢复/普通SLE/长测/高格式低时延。完整M0～M5 ACTIVE。


## NO_CREDIT 双层资源驻留观测（2026-11-17）

承接已提交的两板 BODY 结果，本小里程碑不改变标准头、SDU身份、重组、周期交付、
播放、时隙、缓存、credit数量或原TX结果契约。E310 RX2仍接23121309；按用户要求
不改接，继续软件核查。软件BODY在当前opaque边界存活不能证明没有额外RF头。

旧轮2/T301 index13/31的拒绝与ticket12证据保留。另独立核对最新实际源码：
PCM生成前已经调用audio_ws63_host_collect_retired()；零credit时会尝试一次原生take，
随后执行公共poll，再重新检查流状态。不能把“缺少任何完成收集”当成已证根因，也
不能在拒绝后增加重试来隐藏统计。旧ticket12只能证明其中一槽尚在途，缺另一槽现场。

新增可选pcm_tx_pressure_version=1，仅用于完整secure/fresh-pair BODY首包捕获构建：
- audio_backend_tx_pressure()在当前STREAMING代次、非poll/ISR下只读公共8槽中的
  最多2个占用，保留queued/backend-inflight/completion-pending及ticket、源生成/
  提交/期限；核对credit+used及实际槽数，失败输出不变，拒绝core别名/地址回绕。
- ws63_native_tx_pressure_get()只读当前父/源代次的两个原生槽；FREE全零、QUEUED、
  INFLIGHT、DONE明确区分。DONE才表明软件已收到安全退休，仍等待Host take；完成
  返回码仅在retired_valid时有效。PD+8/+10是可变原始字，不自动命名ACK/flush/超时。
- 拒绝后、旧SOURCE_REJECT记录之前，在一个软件IRQ排他括号内分别查询上述所有者，
  保存before/after本机时钟。硬件仍可改PD；这不是拒绝指令瞬间或硬件原子快照。
  只记录前4次，overflow/invalid/saturated明确输出；不复制PCM、不分配堆、不收集
  完成、不推进队列、不改拒绝结果、不增加Host任务。代次/所有者不符不覆盖旧记录。
- 独立固定trace不进入pcm_endpoint_state/retired_reports，避免报告数组复制放大。
  无重置/重用API。本期只接单流单启动诊断，不能拿它证明多连接/重启能力。
  输出复用audio_pcm_endpoint_reports_flush()冷出口；函数内部再查DONE、公共
  DISCONNECTED/零占用/credit2、原生media_quiescent、timer_quiescent及owner身份。
  活动流或未退休调用不会打印retired=1。

正式工具tx_pressure_evidence.py按同一父/源代次、SOURCE_REJECT.index和ticket关联：
PUBLIC_QUEUED、PUBLIC_COMPLETION_PENDING、NATIVE_QUEUED、NATIVE_INFLIGHT、
NATIVE_DONE_WAITING_HOST。缺失/冲突为UNKNOWN/不完整，不能由裸PD位替代退休。
NO_CREDIT总数、4条容量、全部槽、时间括号、最终资源需对账；满记录或查询失败不通过
观测。零拒绝只代表该轮无现场，不是根因修复。当前关联限已选择的每SDU单PDU baseline。
BODY内容观察与pressure完整性分别报告，aggregate/空口/完整M0～M5仍不通过。

实际C验证：新增native/core/endpoint三模型，使用真实所有者/公共引擎/endpoint代码。
原生分配器/时钟、endpoint的native查询/调度仍为夹具；不是RF或硬件时延证明。
覆盖两槽的排队→在途→DONE→take、公共完成待派发、位已置而仍在途、失败输出不变、
别名/边界/旧代次/ISR/重入、4条溢出、查询失败、活动流禁输出和零事件冷报告。
完整ASan+UBSan：640B池1126/1126，1440B池1127/1127；LSan因ptrace限制关闭，
不声称完成泄漏动态验证。工具1302/1302。两个node的pressure版及原BODY对照版共4个
SDK构建、原有链接检查及新增pressure指令调用检查通过；432个组件输入完全一致。

第一次SDK ELF已经生成但新审计错误要求直接osal_irq_*及外层poll调用，结果FAIL保留：
build-tx-pressure-pressure-node1-20261117-r1。核实实际为__wrap_osal_irq_*和
pcm_endpoint_poll_owned()后，按真实调用链修正审计；使用nm函数长度切除后随字符串，
未把数据反汇编当调用。原失败/纠正复核和r2四个构建均保留，没有将其追记为原构建通过。

精确r2 ELF：pressure_trace=0x488=1160B；pressure版组件已分配SRAM输入段116162B，
可写116134B；BODY对照115002/114974B。非SRAM分别node1/2为241960/242090B与
239072/239202B，含TCM，不叫纯Flash。它们不含对齐、厂商栈、动态、任务栈、EM，
不是整机RAM上界。新增trace无PCM池扩容；默认BODY没有pressure_trace。
入口栈帧pressure_capture32B、core查询48B、session wrapper32B、native查询48B、
冷report144B；core/native顺序执行不能机械叠加。共享Host栈维持8192B，7KiB工程
门槛及原越界检测不变；这里没有新硬件水位或所有间接/ROM/异常路径峰值证明。

复现：tools/ws63_audio/README.txt的Readonly TX pressure段；build的准确argv及sign/
ELF哈希在各manifest/driver-command。原始模型、构建、审计位于artifacts/ws63-audio/：
- tx-pressure-software-20261117-r1/review.json、frozen-inputs.json、tools-tests-r2.log；
- host-tx-pressure-{640,1440}-20261117-r1/result.json、tests.xml、source/；
- build-tx-pressure-{pressure,body}-node{1,2}-20261117-r2/；
- stack-tx-pressure-node{1,2}-20261117-r1/audit.json。

本软件提交尚无新硬件轮次，不宣称NO_CREDIT消失或判明两个现场的全部槽。下一安全
边界使用冻结候选做预定次数角色交换；必须继续分开内容、正式交付、消费、补零、
TX退休/credit、UNKNOWN和UNCONFIRMED，不能据观测修改r1/缓存/门槛。正常BODY
保留通道再START、0x25/0x26真实安装/AUTO、安全/恢复/普通SLE/长期及高格式目标仍未完成。

软件证据统一索引tx-pressure-validation-20261117-r1/index.json，5024项SHA全部复核；
索引SHA256 `c2ef80296de840b1c2fe5aa9beae08ee58c8381df95c29687bd8a9c16b5b036f`。
代码提交后由同目录release-binding.json将432个组件输入与该提交逐blob核对。


## TX pressure 预定两板对照与未通过项（2026-11-17）

固件/C源码：f78c9fa35c6eec452ff77fd5d9c5b640781bb9e2。432个组件输入已逐blob绑定，
见tx-pressure-validation-20261117-r1/release-binding.json。先只读确认实际主机无活动
OpenOCD/烧录/同板实验，再独占UART预检；使用既有301/305应用烧录/nRESET授权。
E310 RX2保持23121309，未操作RF/LA/I²S。预定8轮全部完成，无临时追加或挑选成功轮。

固定顺序：BODY G301、pressure G305、pressure G301、BODY G305、pressure G301、
BODY G305、BODY G301、pressure G305。每轮source配置1000ms，capture30s，两边
fresh-pair/secure，320B/10ms、60ms、2credit及无线/r1/准入参数不变；各模式/角色
各重复2轮。实际首末PCM完成跨度989301..1020054us，不能称为30s持续PCM。

| 分组 | 产生/提交 | NO_CREDIT | 正式交付/数字消费 | 补零 | 原生错误描述符 | STOP后RX |
| --- | --- | --- | --- | --- | --- | --- |
| BODY对照4轮 |812/810|2|790/790|6|5|8|
| pressure4轮 |808/808|0|790/789|2|4|8|

两组应用内容/重复错误0；64份抽样callback CRC独立复核，完整内容由正式应用逐帧校验。
16端最终public/native池归零、credit2，TX过期0，public STOP取消before/after0。
这些不是>=99.9%按期交付/时延/长期证明，也不能把差额、原生错误和补零一一归为空口丢包。
1618个提交的TX结果仍为UNCONFIRMED，安全退休不改为空口成功。

全部8个pressure端cold scope都seen=used=overflow=invalid=saturated=0，并与实际
SOURCE_RUN父/源代次和唯一READY child绑定；没有采到拒绝现场。对照的两次发生于
轮6/T301和轮7/T305（后者source index74），该固件未带压力采样，槽状态UNOBSERVED。
这既不证明所有拒绝都是原生在途，也不证明观测版消除了拒绝。新增非零采样支路当前
只有真实C模型验证，没有新的硬件现场覆盖；保留历史ticket12与两个旧拒绝。

发现并保留两类不同FAIL：
1. 轮7/T305的PCM_LAYOUT_DATA kind0 offset160原始行被原厂`xo update temp`输出
   插入，未取得完整首TX十六进制记录。原始头部meta length323仍在；不能把解码器的
   “extent required”说成CPU/空口实际发送了零长度。正式callback内容/CRC仍正确。
   原始BODY observer保留FAIL（其余7轮首包观察true）；不拼接修复该行、不换后续包。
   此现象提示冷出口多次printf的记录完整性问题，不证明全部Host迟到由打印导致。
2. 轮5/T305已有100帧正式交付、消费99，其中一帧STOP DRAIN期间expire_after=1，
   STOP_TAIL eligible6/consumed5/expired1/result=-8。全矩阵尾帧eligible82、消费81、
   过期1。它是已交付尾帧的本地播放过期，不是STOP取消、无线丢失或成功消费。
   最终安全退休不等于STOP尾帧验收成功。该baseline没有完整逐帧调度现场，根因UNKNOWN。

所有轮aggregate保持false/full_acceptance=false；不能仅因内容收到就宣布标准RF/唯一
封装/周期r1交付、校准时延、高格式、AUTO、安全/恢复/普通SLE/长测或M0～M5完成。
本轮记录Host checkpoint最大3496/8192、overflow0，未覆盖压力非零分支，非完整峰值界。
最后已装轮8的pressure构建，G305(node1)/T301(node2)，正常RELEASE完成，无活动PCM。

矩阵完成后才修改只读校验器：零事件也必须与实际SOURCE_RUN及唯一READY父/源代次/
child句柄匹配；非零记录额外检查两槽index/PD不重叠以及本机28B描述符步长一致。
旧capture/control-result.json未改写，先用原判据8/8逐字重放，再另存严格context复核。
仅工具/测试改变，无固件/C修改，不重复旧SDK/ASan构建；新增模型对旧代次、错误child、
零源、非法句柄和描述符别名失败关闭。工具完整回归1303项通过。

证据（artifacts/ws63-audio）：tx-pressure-hardware-20261117-r1/matrix.json及driver；
control-tx-pressure-{01..08}-*保留16 UART、held-reset边界和原判据；16份flash-tx-pressure
receipt含sign哈希。独立回放tx-pressure-hardware-review-20261117-r1/result.json，
failure-review.json保存STOP与UART两项证据，strict-context-review.json另存代次核验。

安全边界后的原计划接续：优先追本次STOP尾帧过期的Host调度/绝对播放期限，保留原
60ms/本地门槛对照；冷日志记录完整性另作最小修复，不能靠手工修复日志取得通过。
NO_CREDIT继续保留待捕获，不作其余协议实现的长期前置阻塞。之后继续BODY通道复用
START、正式周期交付/同步预算、0x25/0x26真实安装/AUTO、安全/恢复/SLE/高格式与长测。
旧失败、原M0～M5和新版低时延/高格式目标全部保留，goal仍ACTIVE。

本轮硬件证据索引tx-pressure-hardware-validation-20261117-r1/index.json，351项复核通过，
SHA256 `550f813a6cfe8bfc54e005073a1f85690f2524bdc70e1681c6d1a24f79c200f9`。
它绑定旧软件5024项索引/逐blob绑定；新只读校验器的提交身份由同目录review-binding.json记录。


2026-11-18 e9e7608c普通固定轴wake：复用同一BODY/PCM/描述符合约，只将next_playout
接入普通绝对唤醒，字段/长度/对齐/MIC/credit/头部责任声明不变。两角色新固件各1段
正式387=消费，内容/重复0、20尾帧全消费；另有补零10/credit拒绝2/native错误9。
三段媒体首TX/RX标准BODY观察通过，但未证RF唯一封装、物理时钟或r1期限。
原计划8轮在第4轮旧固件prehost父链失败停止，后4未执行；不能写成完整对照通过。
详stop-tail-policy.md 2026-11-18 HIL节与fixed-playout-wake-hardware-review-20261118-r1。


## 冷态封装记录完整性（2026-11-18，入口 ab6800e2）

接续已接入的标准 BODY/SDU/正式交付路径；本项只修复诊断记录，不能替代协议交付。
用户确认 E310 RX2 暂不改接，仍属于23121309；没有新增RF、复位或烧录。上轮第4轮
legacy prehost失败后仍停在原安全边界，不自动补跑未执行轮次。首连接失败根因及安全
恢复保持未完成；原HCI/SMP/timer/MP围栏已存在，不重复另建管理器或解除一次鉴权guard。

直接失败证据是 `control-tx-pressure-07-body-g301-20261117-r1` 的 T305 UART：
首TX `PCM_LAYOUT_DATA kind=0 offset=160` 行被原厂XO输出插入，原BODY观察仍FAIL。
它不等于原生提交了零字节，也不是PCM内容错误。此前每32B记录分成头、逐字节和
尾部约34次 `osal_printk`；不同调用间可插入外部日志。三个实际C捕获模型在旧实现
上均复现缺少完整记录的断言失败，原UART及原判据未被拼接修复或替换成后续包。

唯一实现位置 `platform/ws63_pcm_layout.c:pcm_record_data()`：用栈上65B字符数组
将至多32B转换为十六进制，一次同步 `osal_printk` 提交完整header/hex/trailer。
布局/TX envelope/RX envelope共用它；TX冷报告保留独立函数边界，匹配已有RX做法。
报告仍由原seal和任务上下文守卫控制，输出前已退出IRQ锁；没有新堆对象、PCM队列、
任务、全局可变scratch、载荷修改或ISR输出。首样本不可变、SED秘密字段遮蔽、合法
前后范围及实际资源静止后输出的原契约保持。

这是消除“同一记录的多次调用间插入”窗口，不是UART/DMA原子性或非阻塞日志保证。
所选ELF中 `osal_printk → ConsoleVprintf → OsVprintf` 为同步格式化路径；源码局部
256B formatter buffer与实际有界记录相容，不能据此声称全部printf无堆或全局原子。
未来若底层字符输出内部仍交叉，新记录仍须由严格观察器拒绝，不能修复原始字节。

验证及复现入口：

- `test_host.py NEW --sanitize --temporary-build [--pool-1440]` 执行实际C模型；
  三种report注入调用间XO行，检查单次格式化含完整记录、重入不重复输出、不可变副本、
  非ISR/非锁内输出；另覆盖1/641/648B范围及00..ff模式。Controller、时钟、UART为夹具。
- `test_native_layout_evidence.py` 独立接受记录之间的外部行，拒绝hex内插入，不拼接。
  链接审计测试拒绝双print、漏出口、函数外伪指令及歧义clone。
- 普通 `build_audio.py` 在选择layout捕获时自动生成 `cold-record-link-audit.json`，
  以精确nm函数范围核对共用formatter的一处print调用和所选report边；不把rodata误作指令。
  首次SDK已链接但TX冷报告被内联/公共代码提取，审计拒绝；原输出保留。最终保留TX
  report边界后重新构建，不通过放宽函数边界取得通过。

最终测试数、精确ELF/固件哈希、输入一致性和静态栈分账见
`artifacts/ws63-audio/cold-record-software-20261118-r1/review.json`；其驱动和全部红/绿/
初次NotRun/链接审计拒绝均保留。候选没有新硬件执行，不能宣称旧XO交叉的板端机制
已完全消失；也不重复执行与本项无关的原厂构造器QEMU，沿用已有带版本边界的结果。
内容正确、正式交付、消费、协议偏差、资源退休与TX UNCONFIRMED仍独立报告。

最终ASan+UBSan默认池1132/1132、大池1133/1133，工具1313项通过；BODY node1/2、
opaque node1三个SDK及各自链接审计通过。最终模型和SDK的432组件输入全部一致；
第一次1132模型早于TX report独立边界，仅作为中间证据，后已重新执行最终版本。
与前SDK快照比较时仍保留早已提交的未编译duration测试夹具差异，不算本次新修改。
两份BODY signed SHA256分别为
`668cf4e91c4b29a20dfebf4ab7d2fb5582bc4cca3b78b5f4e931c6d6b25a225d`、
`d09ff04daea77204ca31a881f971de91c4001d1021c16492f654209490525fba`。
复现使用review内各manifest.driver_command及host result.results；只构建/模型，不刷设备。
统一 `cold-record-validation-20261118-r1/index.json` 4511项SHA复核通过，索引SHA256
`c1c48196a58c997a6ebed31685a7b0ce4f3910c192fa2b59983d4ea948f36935`；
同目录release-binding.json在提交后逐blob绑定最终432个组件输入，不将旧硬件升级为新结果。

下一优先接续首连接故障/静止后的安全恢复，再完成BODY通道保留START、周期r1交付、
0x25/0x26实际更新/AUTO和已批准高格式低时延目标；M0～M5、原FAIL及长期要求不变。


## BODY 通道复用与正式消费的组合核查（2026-11-18，接续 c30c6553）

只读复核发现原 `test_body_service_channel.c` 第二次START后没有再注入有效PCM；
另有core/sink与timed restart模型，但不能把它们机械拼接成当前BODY通道的完整证明。
本次扩展原测试，不增加生产入口、宏、队列或策略：实际service channel/owner、
SDU准备、标准BODY拆头/身份/重组、公开core、正式回调和绝对sink放在同一执行中。

两角色各两代会话，每代2个320B SDU，按代次/角色/序号生成不同可复现字节。新代次
的SDU计数65535→65536映射公开序号65535→0，组内标准SDU字段仍为0；不把它当成
全局序号。第二包本地到达加入2ms夹具抖动，消费仍为首帧绝对due和due+10ms，不能
把每帧“实际到达+60ms”当作时间轴。原生输入借用后立即改写，正式回调/消费仍逐字节
校验组件副本。STOP时两帧都已正式交付，第一尾帧消费时TX仍在途，STOP不能完成或
强还credit；实际service收集UNCONFIRMED退休后才恢复credit，第二尾帧消费才完成STOP。
每角色只创建一次native路径，STOP保留、第二START复用，最后RELEASE解除关联。

第二START拒绝旧公开TX/RX句柄、旧TX完成及旧原生RX队列epoch；STOP关闭准入后
到达帧单独计为rx_stopped。另检查最终池为空、credit2、每角色消费/正式
4/4、两次TX结果仍UNCONFIRMED、补零和已交付尾帧取消0。原较小测试继续保留N/
组内编号非法及停止后RX拒收。这里是模型边界核查，不修复或改判任何历史硬件FAIL。

原生设备/接收描述符来源、退休、LLCP对端、鉴权、时钟/任务调度仍为夹具；本地立即
交付不等于标准r1周期派发。旧epoch拒绝也不证明“底层未退休的旧帧被错误标成新epoch”
不可能，真实native drain围栏/控制器静止和板端复用仍须独立验证。没有新RF/QEMU/SDK/
烧录/复位；生产源码、头文件和构建配置均与c30c6553一致，既有三SDK可复用。
结果/复现/输入差异见 `artifacts/ws63-audio/body-restart-software-20261118-r1/review.json`。
首个完整模型构建遇到/tmp用户quota，失败日志及临时目录清理回执保留，不能称测试通过；
后继在artifacts内构建。范围仍是软件组合验证，不能关闭BODY硬件再次START或主goal。
最终ASan+UBSan640池1132/1132、1440池1133/1133通过；两份保留的实际integration
executable均独立重放通过。每份模型新组合为8正式=8消费、4TX UNCONFIRMED、每角色
只创建1条native路径，补零/尾帧取消0。工具1313及三SDK复用c30的既有结果，未重新
执行；只1个未编入SDK的测试源发生变化，所有生产C/头/配置一致。完整测试source/log/
JUnit/所选ELF保留；已结束的对象目录清理另有回执，不改写原始通过/配额失败记录。
统一 `body-restart-validation-20261118-r1/index.json` 1374项SHA复核，索引SHA256
`0678201b43c4b7c7c03b44a1b61dc2926c82132270338ab1da101c6d93925be5`；
提交身份由同目录release-binding.json逐blob绑定，原M0～M5/高格式低时延/AUTO继续未完成。


## 2026-11-18：BODY 与正式周期交付的实际接缝复核

源码入口1035f894；RF RX2仍23121309，按用户要求继续软件核查，未改接/刷板/复位。
已有align4、原地址恢复、EM源重叠保护、实际C+原厂构造器和BODY/再次START结果均保留。
此节不以安全队列修复或LOCAL回调冒充完整标准周期交付，不关闭当前goal。

| 最新实际入口 | 已核实行为 | 尚需接通的契约 |
|---|---|---|
| platform/ws63_service_channel.c:body_submit | 应用纯320B SDU，经原service_sdu标准3B view，调用submit_periodic_fifo | 仍无收集窗口target，不能声称按周期规则分配了SDU |
| 同文件rx / receive_identity | 原生base/ordinal及会话epoch导出独立组/SDU，BODY入口拆头复核，调用push_identified_local | 当前完整后立即任务交付；没有r1等待，不属于timed成功 |
| 同文件receive_init | BODY用同一原重组池；SERVICE_TIMING才初始化timed/budgeted | 两模式目前被头文件和CLI明确隔离 |
| platform/ws63_service_channel.h及core/audio_ws63_profile.h | BODY禁止timing/update/high混合；timing限定secure1440/PSK4M | 不能只删guard或仅换RX API |
| core/audio_ws63_profile及platform/ws63_native_iob_start | 普通BODY A/R=0；隔离timing固定8ms/6ms，native逐字段检查 | 后续应复用业务预算正常选参/协商，非另一个固定常数 |
| core/audio_iob_plan.c:periodic_identify | 交付offset=A+(FT−1)G+s×period，BODY现FT1/1SDU故offset=0 | 条件投影不是精确物理r1，也不能重命名arrival为source参考时刻 |

首个明确不一致在时间契约入口：当前BODY完整SDU被FIFO接纳，但未通过周期收集窗口
分配身份；随后LOCAL正式回调绕过r1等待。这与两字节头的N/编号正确性、TXPD地址对齐
及RF头生成者是独立问题。只改RX为timed会遇到模式冲突/准入迟到，不能据此证明原
PCM内容、空口或同步失败，也不能通过挪动本地target/增缓存/改2ms/credit消除统计。

本次仅扩展原test_body_service_channel.c，调用实际profile、标准extent、完整PHY airtime
及原audio_iob_service_measure作组合判别，没有重建计算器或第二发送/接收入口：

- 原实际320B/10ms、A=R=0 proposal，在显式假设的源/Host/clock预算下首先拒绝
  SOURCE_SETUP；失败时结果对象逐字节不变。这里的预算数值是夹具，非实测上界。
- 仅对测试内wire副本增加R=6ms，源准备可行后独立拒绝DELIVERY，说明无线完成/Host
  到r1预算仍缺失。副本没有协商、提交或安装到Controller。
- 再将测试副本A设8ms，原服务模型可行；真实adapter peer准入仍拒绝，恢复原wire后
  仍接受A/R=0回归配置。这不是8ms/6ms最低值、产品修复、已支持能力或native安装证明。
- 两种storage ABI（640/1440池）的同一实际C目标ASan+UBSan各1项通过，旧两角色/两
  代组合仍8正式=8消费、4TX UNCONFIRMED、每角色1条native路径、补零/尾帧取消0。
  Native/时钟/传输/退休仍为原声明夹具，没有本轮RF/硬件或正式r1结果。

生产C/头/CMake与1035f894逐hash相同；只1个未编入SDK的测试源变化。因此复用该提交
1197/1198完整套件、1330工具和3SDK记录，不把它们写成本次重新执行。新执行限于
上述2个受影响目标及其独立exe重放。命令/源码/flags/JUnit/选定exe在
artifacts/ws63-audio/body-periodic-gap-software-20261118-r1/review.json和两capacity目录。
初次review未找到JUnit，是ctest把相对输出路径解析到build内；原XML随后原样复制，
初次错误/草稿索引保留，未改判测试结果。复现时--output-junit使用绝对路径：

```sh
cmake -S src/application/ws63/ws63_audio -B /tmp/NEW -DCMAKE_C_COMPILER=/usr/bin/clang -DAUDIO_SANITIZERS=ON
cmake --build /tmp/NEW --target test_body_service_channel -j4
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/NEW -R '^standard_body_actual_service_channel_transport$' --verbose --output-junit /tmp/NEW-tests.xml
# 1440池配置另加-DAUDIO_POOL_1440=ON；不表示1440B BODY能力。以上不操作设备。
```

最终索引body-periodic-gap-validation-20261118-r2/index.json共456项SHA复核，索引SHA256
6775a26d561c52e4f113f5746c04ebbdc97f34d31909d3c5ba9c35072565bd8a；release-binding
提交后绑定源码。r1仅为review未齐时的草稿完整性清单，不作为本阶段完整接受证据。

下一实现顺序仍承接现有planner：先让完整SDU按正常协商后的A/R/G/FT及真实接收/Host
预算分配收集窗口，再复用已有submit_periodic的bounded入口；接收由同一合法身份/
条件投影调用push_identified的timed入口，poll交付后接原绝对sink。与原profile/native
准入、读回、代次/退休及观测一起闭合后才开放构建。不能只改一个分支或把8/6ms复制
成新baseline。RF独立头生产者证据、校准/漂移、STOP/恢复、安全、实际更新/AUTO、
高格式低时延和原M0～M5门槛仍独立未完成。


## 2026-11-18：完整 SDU 收集 → 标准 BODY → 周期交付的软件接入

接续aafb2533的预算缺口审计。goal ACTIVE；E310仍23121309，本轮不操作两块板、
不改接RF、不自动补跑旧prehost失败矩阵。320B/10ms/60ms对照、2ms本地交付门槛、
align4、EM源拒绝、原节点地址恢复、MIC容量及安全退休/credit契约保持。

### 实际实现位置和生命周期

`platform/ws63_service_timing_submit_periodic()`（声明在ws63_service_timing.h，实现在
ws63_service_timed_sdu.c）接收纯业务SDU及已由owner准入的wire/数据几何。它不协商
A/R，不新增IOB队列、native credit、payload池或标准线上字段。内部次序为：

```text
纯完整SDU / parent与stream代次 / public与part ticket
  → 参数/所有权/别名检查
  → 冻结Controller adapter完整SDU receipt（几何/时钟/资源工作之前）
  → 原ws63_service_timing_submit：原生group + 同一次clock capture
  → 原assign_received_origin：以冻结receipt选择唯一group，随后复核load cutoff
  → 原ws63_service_tx_submit_periodic：标准BODY view + 有界native owned copy
  → 原native programmer / 安全退休take / SDU聚合完成 / public credit

接收包 + native PDU/group身份（传输仍为声明夹具）
  → 原标准拆头/SDU ordinal复核及完整重组
  → 同一条件radio→task投影 / 原poll_timed等待r1
  → audio_backend_receive → 正式任务应用回调 → 原绝对数字sink
```

新入口只支持当前一SDU/一PDU/组、BN1/FT1。拒绝外部预填window、非0组内SDU、
多片/第二part ticket和cutover；不提前声明BN2或高格式能力。DATA quota仍由原shape/
extent定义，不把native长度当PCM长度。320B经标准00 0a 00适配体成为323B；MIC、
外层字段和完整PHY长度继续按原已选契约分账，没有P−2写头或RX skip2。

同一个timing workspace临时借用3个私有指针：同步publisher、其栈上下文及冻结receipt。
它们仅跨本次同步调用，不能排队或交给Controller；所有返回路径清除借用，busy及
不完整borrow组合拒绝重入。publisher只执行原adapter复制/元数据发布，不是应用回调，
入口拒绝ISR。原opaque提交继续走原native window入口。没有用全局static临时SDU或
公共队列代替所有者。单一serialized Host owner约束不变，不能把busy当跨线程锁。

提交成功只表示原native接管了副本。DATA若发生于发布后，仍可能保留native债务，
owner必须进入原fault/退休流程；不能强清、重复abort、返回credit或重试。安全退休的
UNCONFIRMED保持原义，取消/未下交超时与对端应用交付继续分账。

### 当前真正启用的边界

| 路径 | 当前状态 |
|---|---|
| 普通BODY SDK | 仍FIFO/LOCAL；本轮signed hash完全相同，既有对照保留 |
| 新timed标准BODY接入 | 实际C已实现并在组合模型中调用；当前SDK中入口被GC，未声明新固件能力 |
| 既有1440 timing SDK | 原opaque窗口路径通过回归；未自动转换成标准BODY |
| 正常配置/协商/安装 | 仍需现有业务planner选择合法A/R、正常wire事务及实际生效/资源复核后接入 |
| RF唯一封装责任、校准/漂移、真实双向持续传输 | 本轮未验证，继续未完成 |

头文件/CLI/native A/R及PHY/父窗口限制均未删除。不能只开放BODY+timing宏、把旧
8ms/6ms复制为新固定档或移动本地r1，就报告业务自动选参/正式时序完成。

### 可执行证据和真实验证范围

扩展原`test_iob_pair_pipeline`，增加plain/MIC4 query × 两G/T方向映射 × 正常/取消/
过期12项CTest，复用原allocator、clock、transport和retirement夹具。并非加密算法、
两Controller并发或硬件双向验收。

- 正常：公开320B提交后人为等待500us，adapter receipt为1000500，与生成/公开接受
  的1000000分开；选择group5。标准BODY经实际native owner C装载、取退休完成，RX
  依据真实编码的组内SDU0及独立native身份导出SDU5，完整重组后等待条件r1。
- 在r1前1us poll不交付；到条件r1后才正式回调。receive_budget以完整重组的本地
  completion+60000为首播放点，明确不等于delivery+60000，防止重复缓存。source
  reference_us保持0、time_quality为LOCAL，不伪造跨端校准或物理误差界。
- 取消：编程前pause，经native安全take/SDU完成回收public credit，无RX或成功消费。
- 过期：clock夹具等待整10ms后，原receipt仍固定group5并TIMEOUT；不改配group6，
  native提交/复制0，记录发送侧过期，不计为空口丢包。
- ISR/busy、外部window、多片、ordinal、别名、超长及part身份等静态错误，以及clock
  BUSY/不完整borrow/获取时重入均验证拒绝与借用归还。既有底层容量、EM重叠、地址
  恢复及停止/在途回收回归继续执行。新桥接没有覆盖任意分片/切换/故障全集。

把新publisher故意改回FIFO（其余接入和PCM不变）的隔离对照，在实际退休结果缺少
`targeted`身份处失败；不会因内容复制正确就通过周期契约。此为声明的FIFO策略对照，
不是把完整旧固件重跑或修改验收器。原反例保留于timed-body-fifo-control-20261118-r1。
首轮新夹具漏设native32bit group_ticks而被DATA拒绝，修正夹具后通过；另一次重入
夹具误套到不持borrow的RX投影，修正其适用区间，原失败均保留，生产门槛未放宽。

ASan+UBSan640/1440完整套件1209/1210、工具1330通过；两池各12新场景的保留exe
独立重放通过。三SDK为普通BODY、既有timed1440、普通SLE，433组件输入逐hash一致。
实际模型中的programmer/constructor是夹具，不能称执行了原厂指令。

原拟复用的20261117 RV32证据发现native_tx.c已不相同，因此未据其关闭当前下层验证。
用原`native_tx_contract.py`对冻结的当前C补跑36项single-sdu/native-counter组合，通过：
原厂4个TXPD构造函数及2个counter函数执行原RV32指令，EM写入和完整PCM逐字节独立
校验。allocator、clock、MIC query、retirement仍为夹具，无modem/cipher/RF。**新timing
桥接本身没有在该QEMU套件执行**；仅另行编译/反汇编和编译器栈报告，不能合并成
整条新链已执行RV32的结论。旧原始证据/新scope分账保留。

源码/命令/hash/原始日志/JUnit/独立review：
- artifacts/ws63-audio/timed-body-bridge-software-20261118-r1/review.json
- host-timed-body-bridge-{640,1440}-20261118-r1/（source、result、retained）
- timed-body-native-single-20261118-r1/（正式QEMU工具输出/当前源/原厂字节身份）
- rv32-static/（新桥接只编译/反汇编，尺寸探针bare workspace2288→2304、clock offset0→16）

复现用新目录名，全部仅软件执行或构建：
```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio
python3 tools/ws63_audio/native_tx_contract.py NEW --qemu artifacts/ws63-sle-registers-research-20261028/qemu/build/qemu-system-riscv32 --probe-dir artifacts/ws63-audio/formal-core-single-regression-20261117-r1/probe-support --profiles plain secure --counter-functions native --case-set single-sdu
# SDK精确argv见review及各manifest.driver_command；新桥接模式没有新增SDK开关。
```

下一仍需用同一预算贯穿正常参数选择/协商、安装、bounded TX与timed RX接入及观测。
原RF边界、UNKNOWN缺口、补零逐帧归因、Host迟到、TX UNCONFIRMED、安全恢复、普通SLE、
AUTO/高格式低时延、角色长测和M0～M5继续未完成，不能用本软件组合通过替代。

最终证据索引timed-body-bridge-validation-20261118-r1/index.json共4599项SHA复核，索引
SHA256 c81270762831bbabb9ea8317cbbc006b9316de738e68d9134e2287a2635d4dcd。
同目录release-binding.json在本地提交后绑定433个组件blob。三份node1 SDK signed SHA：
BODY ea8ca539b2f92d5407b7b9360981e6807e77299d3dbfd46a3b3e52fa5f16e215（保持）；
timed1440 97afe114c51ae63d85884cf0b2ff2396ed23e3a104c4aeb9e400ea88f817d281；
SLE b20d0b58c8d1205beabed6aee06d3dab4ef86aad07df34c5227f2faec49b6fb5（保持）。
以上不是两板新HIL或本期完成声明；原未修订门槛和goal ACTIVE保持。

### 2026-11-18 A/R 候选接入同一BODY软件链

4c7cea79e之后补充固定事件安排的A/R推导：复用audio_iob_service完整checker，
业务候选可显式选择；不再只有手填A8000/R6000的桥接测试。新派生wire经56B编解码
进入现有定时BODY收发、正式回调和绝对sink组合测试。详periodic-service-budget.md
当日节及ar-derived-software-20261118-r1。控制建链、时钟/构造器/传输/退休仍有夹具；
不是空口封装、加密MIC执行或板端周期交付通过。当前SDK BODY仍FIFO/LOCAL，原
align4、重叠拒绝、地址恢复、真实退休/credit、UNCONFIRMED保护不变。RF仍未改接。

### 2026-11-18 正常服务 consumer 的周期 BODY 接续（软件候选，未开放SDK入口）

承接edfaffb8a，增加严格隔离的WS63_AUDIO_PCM_BODY_PERIODIC代码路径；要求原BODY、
SERVICE_TIMING、SOURCE_BUDGET和RECEIVE_BUDGET所有者同时存在，拒绝高格式/PSK4M/
20ms/运行期更新等混合。普通BODY及旧1440定时对照不变。component.cmake明确拒绝
把此环境变量当成可用固件入口；不能只export变量便认为已启用。

实际C接入：audio_ws63_pcm_configuration先检查同一预算，proposal使用完整PHY/slot
和现有service_derive选择A/R，失败不发布。A/R进入原56B IOB wire及peer编码比较；
原生translate_owned复核同一派生结果，保留parent/map/security/phase/capacity检查。
A/R仍是软件收集/交付时间，legacy+4保持0，原生RF起点/时隙不因A/R平移。
BODY的静态容量改用保守完整PDU模型（327+MIC），实际owned复制仍仅323B BODY+MIC，
两者相差的4B是外层模型范围，不混作业务PCM或新增软件头。

业务时序闭环：初步最小A/R还不足以避开上一组r1。现有source_phase_measure复用
到候选阶段：固定最小A，再对不足一周期的R按125us做至多80个有界纯检查，选择
同时满足收集cutoff和下一RX任务的首个R，然后重跑完整service checker。工程
声明：源job due→Host返回最多3000us（含等待/抢占，未证WCET），phase250..2000us，
handoff500us、setup1000us、Host1000us、时钟模型250us、60ms完成起算缓存。
ready范围为阈值后250..5000us，即service中2625±2375；不是假定job恰好耗时3ms，
也不是声称物理时钟误差2375us。候选源相位运行时仍用现有真实窗口复核。

在该声明模型中，单靠service得到R6500us，但源工作会与下一r1冲突；联合选择
得到明文A6875/R7375us、MIC查询A7125/R7125us。R减125us又不能满足声明的源/RX
窗口。这些是同一计算的结果，不是新增固定无线档；固定最小A再选R只是当前工程
选择顺序，不宣称所有A/R/PHY组合全局最优。未设物理/原生/AUTO proof。

正式consumer发送由body_submit接已有timing_submit_periodic，冻结完整SDU receipt，
不再通过FIFO猜下一组。接收使用push_identified解标准头和组内SDU身份，并按条件
r1任务poll；元数据继续标为LOCAL source reference0，保存独立projection/complete
时间。完整正确SDU才进公开core回调，再按完成起点+60ms的绝对sink消费。
不使用RX skip2、私有IB头、放宽2ms条件或加PCM池/credit；唯一原生所有者及align4、
EM重叠拒绝、地址恢复、真实退休与UNCONFIRMED语义保留。

新增test_body_periodic_channel执行两角色×明文/MIC查询，每个进程两代：实际owner
OPEN/ACK控制入口、START、源相位、公开SDU、周期BODY、反例头/ordinal、重复、正式
回调、STOP有界尾帧消费和迟退休、保留通道再次START、旧epoch/句柄拒绝、RELEASE。
合计8个正式SDU/8次数字消费、8次UNCONFIRMED退休；通道每进程只建一次。AP配置
由夹具准备，调用真实静态配置/提案检查，但不宣称已执行远端SSAP CONFIGURE流程。
Clock BUSY提交无native/metadata/公开credit副作用；投递前1us不回调。

新增test_body_periodic_native执行实际translator的160相位/构建：父资源不足拒绝、
map pending、改变A/R拒绝和输出不变；每构建两次实际start_into至guard/constructor
边界。原厂构造器、寄存器、父map/时钟和安全仍是夹具，不是安装/readback实测。
解出的标准组内SDU=0与native group5/13组合参与接收身份，旁路日志不参与决策。

证据：body-periodic-channel-software-20261118-r1和对应host/default-SDK/静态输出。
初始化编译字段/链接及角色/START夹具错误原日志保留；最终结果另列review。
下一步仍需接app源任务/启停/报告语义和构建manifest，再冻结可烧录候选；当前
app日志仍按旧8ms/6ms路径设计，所以SDK入口有意关闭，不能偷过guard。RF头部生成/
剥离责任、实际MIC/空口、首连接/安全恢复、硬件r1/时延、更新/AUTO及M0～M5/高格式
低时延/长测均未完成。未刷板、复位、停核或改接E310，原失败与板端状态保留。

当日最终证据：host-body-periodic-channel-{640,1440}-20261118-r1 ASan+UBSan
1221/1221、1222/1222；每池新增6项并独立重放8个新/旧入口。工具1334项通过。
三份default SDK输入435项逐hash一致，签名镜像与edfaffb8a逐字节相同：BODY
e3e8f02bfb9c5c922d688786ac30200318a59401c19310bc1142a8dc438132cb，timed1440
196e7d031722cfd52683ddc40852ac5703ab11b8c3a01f21416cffab90014b89，普通SLE
b20d0b58c8d1205beabed6aee06d3dab4ef86aad07df34c5227f2faec49b6fb5。
仅为旧配置回归，不是新周期BODY固件构建。另实际运行SDK configure反例，设置
WS63_AUDIO_PCM_BODY_PERIODIC=1按预期失败，无最终manifest，未扩大构建能力。
Bare RV32编译新分支及类型布局见rv32-static；通道类型新增2440B，完整SRAM和
深层Host峰值仍待新SDK候选验证。证据review.json与提交后的release-binding.json
记录源码身份、命令、初始夹具错误及排除项；原失败、未完成边界和goal状态不变。

### 2026-11-18 周期BODY的应用入口与可构建候选（接续e31b34d79）

当前纯320B PCM经原公开提交、完整SDU receipt、收集窗口、标准周期BODY view、
唯一native owned-copy入口，接到身份校验/完整重组、条件r1正式任务回调和数字sink。
新增的不是第二套发送入口。消费仍按完整SDU起点加60ms的绝对轴；source reference
仍为LOCAL/0，独立保存投影与complete时刻，不把r1或接收时刻塞入源生成字段。
周期编号是组内身份，本配置每组1个SDU、ordinal=0；它与native group、父代次/
流代次联合使用，不能冒充跨会话全局音频序号。通用分段模型已有边界测试，但本次
可构建候选只允许320B/10ms/单SDU单PDU，未开放多片、非周期或高格式能力。

应用继续使用已有绝对source origin与Host通知/绝对deadline，无新任务、PCM池或
credit。新test_body_periodic_endpoint分别执行两个应用node，以真实source-origin
planner生成6帧，接收deadline较早时先唤醒；人为跨周期等待后跳过2帧，原绝对轴不
平移，记录1次超job预算，再正常停止、释放和冷报告。clock/timer/后端传输/退休及
采样观测是夹具，secure目标也仅为MIC配置查询，不执行cipher或RF。

SDK入口现在由build_audio.py --pcm-body-periodic显式启用，隐含原BODY、TIMING、
SOURCE_BUDGET、SOURCE_JOBS、RECEIVE_BUDGET所有者。必须是完整服务栈、ready-gate、
lead20/parent5000、明确1s源；拒绝restart/recovery/高格式/PSK4M/参数切换及其他注入。
1s仅是新候选隔离构建范围，不是长测验收缩短；普通BODY与旧1440定时入口保留。
组件CMake独立检查所有者和主要冲突，不能仅export一个变量绕过构建驱动。

新PROFILE_NAME区分plain/secure periodic-v1。BODY_TRANSPORT version2、
pcm_body_periodic_version1、duration revision2与SERVICE_TIMING_SCOPE version3显式
区分旧FIFO/LOCAL和固定A8ms/R6ms报告；A/R从本次已协商wire读取，不填静态猜值。
BODY_PERIODIC_POLICY保存共同的工程预算，physical_bound_verified始终为0。
冷输出仍先要求媒体/控制/父连接退休，没有活动流逐帧打印。旧v1/v2报告不改写。
当前通用硬件验收器明确拒绝新版本，不能因build manifest存在自动沿用旧判据通过。

链接审计按实际nm FUNC范围复核两段直接路径：公开submit→定时桥接，以及唯一
publish_body_sdu→SDU metadata prepare/publish/abort→native input_window。中间是
有界同步借用callback，另检查实际安装常量、共用timing owner和jalr；这些见证不是
完整间接调用数据流或运行期证明。旧构建的全直接路径检查仍保留。新冷报告检查
实际reports_flush→reports_ready及媒体/SSAP/父退休调用、失败返回、gate置1后再报告，
不强求仅旧1440构建存在的rx_events_report函数；该旧断言造成的首轮构建失败保留。

本机standard BODY字段编码、align4、MIC容量、EM重叠拒绝、原节点地址恢复、真实
退休/credit和UNCONFIRMED语义保持。没有对P−2写头、RX skip2或改PCM期望。头部在
opaque native输入之外是否又由Controller/硬件生成/剥离仍缺同次音频RF证据；E310
继续接309，用户选择不改接。可构建软件候选不等于唯一空口封装责任已闭合，更不
等于加密MIC、两板周期r1、校准时延或标准符合性通过。

证据入口：artifacts/ws63-audio/body-periodic-entry-software-20261118-r1/review.json。
两storage ABI、SDK候选/旧构建、静态栈与保留失败分别记录于该review；提交身份另
存release-binding.json。未刷板、复位、停核或RF改接，旧prehost故障/失败保留。
高格式低时延、业务AUTO/正常更新、恢复/安全/SLE/长测和M0～M5继续ACTIVE未完成。

该小里程碑最终软件结果：两storage ABI ASan/UBSan1223/1223、1224/1224；每池
10次保留executable独立重放通过；工具1341通过（含新split-path/cold-gate/栈反例）。
新增plain/secure SDK及三旧配置共5构建通过，组件436项输入逐hash一致。三旧signed
仍与e31相同。候选signed SHA-256：plain
9a12a499c7f4da1d6fee48b8e5020d27e3b92dd2d0ed6661715a5abbf03a40e3，secure
61d13a94316d490434d91480453e55c56038f646ecbd6453d16d46446ea40657。
旧冷输出检查导致的plain-r1失败及测试夹具初始失败保留，plain-r2才是完整构建通过。
工具栈路径修订在这5次SDK之后执行，r2 stack audit单独绑定新工具；SDK内旧工具
快照不改写。实际组件C输入未因此变化，不称整套工具hash完全相同。静态分账与
未知栈边界见host-stack-budget.txt；硬件/RF/加密/时延及原全部未完成项保持。

### 2026-11-18 周期BODY独立离线观测（接续488032954，不操作设备）

原BODY v1只验证FIFO/LOCAL，原定时观测固定1440B/A8ms/R6ms。两者继续保持原判据；
新增的是同一service_timing_evidence.py中的显式periodic-body模式，没有让通用
campaign_profile接纳新固件。输入必须提供冻结build manifest、单一已选UART生命周期、
parent/stream/native epoch及G/T角色；从唯一、同owner的READY取实际56B wire。
构建必须声明BODY2/periodic1/timing policy3/duration2及已有全部所有者，严格核对
10ms/320B/60ms/1s和不兼容模式。节点来自control_node，不从无线G/T角色推断。

复用原接受/原生counter/RX身份/条件投影/receipt/消费工具，分账如下：
- 原生TX复制接受323B；正式RX回调320B；wire PDU327B是配置范围，不能当完整PHY长度。
- BODY_TRANSPORT2和BODY_PERIODIC_POLICY必须与wire的A/R、owner、工程预算一致；
  不猜8/6，也不声称重新证明了完整PHY推导、实际Controller安装或校准误差界。
- 收集窗口按wire R重新计算；源工作相位按既有next-r1投影独立枚举125us网格。
  原始完整SDU receipt必须唯一关联ticket/group/window，且源生成≤claim≤clock capture
  ≤clock return≤native copy。后面的原生接受不能替代完整SDU的原始收集边界。
- r1 dispatch和正式回调按同一group/序号关联；四条正式样本另外用实际应用node的
  对端斜坡模式独立校验CRC。不按相邻样本、脉冲或两端未同步时钟相减关联。
- 消费只复用本地全寿命分账；逐帧消费尚未相关，不能将四条正式样本等同于四条
  已消费样本。补零、跳过和有效消费继续分列，观测完整不等于质量或整体PCM通过。
- SOURCE_RUN单独报告first→last实际生成完成跨度，不拿STOP观察时刻或捕获窗口
  当持续PCM时长。合成四帧向量明确只有30ms跨度，绝不按1s构建设置计为1s运行。

输出保留observation_pass、quality_without_rejection和consumption_quality分项；
reset/image证明、唯一RF封装、空口TX结果、逐帧消费、全量内容、物理时钟界及完整
验收均不由此成立，full_acceptance始终false。原生资源退休/credit与对端正式交付
保持分离。实际头部字节/唯一生成者与同次RF证据仍需原隔离候选及硬件路径补齐。

本轮验证：9个新定向测试，包含两G/T×两应用node×MIC0/4、30bit radio回绕和16bit
SDU回绕，字段/长度/版本/owner/claim/内容/计数/CLI缺失反例；全部Python1350项通过。
另16组合成CLI回放通过，两个已冻结真实SDK manifest可解析；保留旧FIFO UART用
新mode分析失败的原始输入SHA和输出，未改写历史判据。合成记录不是新UART采集、
硬件MIC执行或RF结果。初始fixture消费字段错误日志保留，最终结果另列review。

组件436项输入与488032954逐hash相同，没有新C、SDK构建或设备操作；上一轮
1223/1224主机及5SDK仅复用、不是本轮重新执行。证据：
artifacts/ws63-audio/body-periodic-observer-software-20261118-r1/review.json。
当前仍未开放硬件campaign新mode；下一安全边界接独立生命周期/失败归因与采集
身份后再协调两板实验，不自动补跑原prehost中止矩阵。E310仍309、不改接。原失败、
高格式低时延/AUTO/安全/恢复/SLE/长测和M0～M5全部未通过项保持，goal ACTIVE。

### 2026-11-18 实际PCM endpoint与周期BODY组合（接续0a9ded2a，主机模型）

前两组测试分别执行channel/core收发与endpoint/source-origin，尚未让同一个程序的
实际endpoint驱动整个支持路径。本轮复用原normal-channel夹具的全部OPEN/ACK/
A/R/预算/非法配置检查，另编译未修改的app/audio_pcm_endpoint.c；它真实调用PCM
发生器、公开core提交、周期通道/receipt/标准BODY/SDU owner，走到native输入边界。
接收从native RX边界进入真实身份拆头/完整SDU/周期交付、公开core、正式endpoint
回调及绝对sink。host接口是薄夹具，DISCOVER/CONFIGURE/ENABLE及SSAP调度仍非真实
对端事务；peer数据由实际PCM发生器和标准codec生成，未运行第二个endpoint进程。

```text
实际endpoint发生器 → audio_submit/core → Host绑定夹具
 → 实际service_channel/timing/标准BODY/SDU owner
 → native输入夹具（复制prefix+PCM；不是EM/原厂TXPD构造器）

peer发生器/codec夹具 → native RX边界
 → 实际channel身份/重组/r1 → core正式回调 → 实际endpoint校验
 → core原绝对播放轴 → 实际endpoint数字consume校验
```

新test_body_pcm_application_*覆盖两个G/T角色×两个应用node×明文/MIC查询8组合，
节点与无线角色独立。原单在途native夹具只在本测试宏下扩展为明确的2-credit模型，
原default行为保留；这是描述符/Controller资源模型，不是增加固件credit。没有新增
生产队列/接口/PCM头、移动r1/改变缓存或放宽验收。通道旧双START测试仍执行。

每例模型时钟内产生100个320B SDU，逐包核对实际TX输入的全部320B及标准3B头；
入站按标准group/ordinal进入正式路径。正常1s配置的STOP先关闭接收，最后一个
native RX落在STOP之后，记录rx_stopped=1。正式99、消费99、补零0、内容/重复0，
已正式交付尾帧没有cancel_after；100TX均UNCONFIRMED安全退休，credit2、公开池/
channel/native模型资源归零，RELEASE只建/关一次路径。99/100不能写作无线丢包或
99%空口交付率；这里1帧是已证的STOP策略边界。模型退休不等于空口成功。

复用既有receive_budget_samples，未再增环/逐帧日志：每例原endpoint输出四条正式
样本及匹配消费记录。现有receive-budget分析器独立核对parent/generation/seq/frame、
callback/采样/计划消费/consume-enter/validated及CRC；四条complete→validated均为
60000us。其余95次消费只由实际endpoint全量校验及计数证明，未保存逐帧时间日志。
这补充了局部C组合证据，不能宣称全部实板帧已关联或当前离线periodic-body wrapper
已自动获得完整硬件证据。本模型未输出假的正常SSAP/Controller报告来通过该wrapper。

时钟、native计数/两个credit、timer、传输、对端调度与security均为夹具。TCXO不随
CPU指令耗时自然推进，没有测得WCET；SOURCE_JOBS使用原3ms声明，观察hook为夹具。
模型配置1s，但实际首末生成完成跨度990000us、主机执行约毫秒级，绝不算1s实板
持续运行或长测。初始夹具的时基映射差一组及不一致fine修正后才通过，原日志保留；
不是发现/修复了同样的生产时钟故障。无新RV32/QEMU/原厂构造器/MIC/RF执行。

最终ASan/UBSan两storage ABI 1231/1231、1232/1232，旧normal-channel4项及新8项
定向12/12；Python1350通过。每池从原始CTest stdout提取8例/32匹配记录独立分析，
没有把再次执行当作新硬件样本。focused另有8次软件重放。全部生产输入与0a9相同，
仅host CMake和test夹具/新测试变化；未重建SDK，复用488032954候选不改其旧manifest。
证据：artifacts/ws63-audio/body-pcm-application-software-20261118-r1/review.json。

下一仍需真实Host/SSAP/Controller/peer时序、当前prehost故障与正常两板采集身份；
RF封装唯一责任/实际MIC/校准时延及完整安全恢复/AUTO/高格式/普通SLE/长测未通过。
E310保持309、无刷板/复位/停核/USB动作。原失败与M0～M5/高目标保留，goal ACTIVE。

### 2026-11-18 周期BODY真实服务路径的冷控制记录（接续be5b84e6）

上一组合模型真实执行endpoint/core/channel，但Host/SSAP绑定是夹具，未经过实际
audio_service_session.c。重新沿真实路径核查发现：BODY_PERIODIC没有启用已有
control journal；START/STOP的本地、远端、延迟方法响应、endpoint完成事件及常规
栈水位仍可能在活动媒体期同步打印。旧周期候选ELF缺少journal实际调用边，保留
red-linked-audit.log。这个静态证据证明漏接，不能证明既有迟到全部由打印造成。

本次仅为BODY_PERIODIC接入原48项、每项48B的ws63_control_journal，不创建第二套
媒体队列/日志任务，不借用BASELINE_JOURNAL两次START的构建语义。START/STOP只
复制最多6B请求/响应及代次、时刻、结果；正常完成事件和phase0..5栈快照同样复制。
已有phase6的8项有界记录保持。配置/OPEN及退休后的日志仍保留，故障输出策略未改。
复用原cold_wire的契约：记录满或上下文错误都不回退到热打印，不改变协议结果；
overflow/invalid/clock错误会使该轮观测失败，不能丢证后判通过。

输出复用原endpoint_reports_flush，等媒体、deadline、实际父连接退休以及SSAP
静止后，每次调用排出一条原记录。内层journal_flush再次检查相同父退休门槛，未
以公开RELEASE或local_idle替代Controller退休。普通固件/旧BODY/1440入口保持原策略。
align4、EM源重叠拒绝、长度/头/SDU身份、MIC容量、r1、缓存、credit、时隙均未修改。

新test_periodic_control_output编译实际会话代码，单独控制transport和journal边界：
记录返回RESOURCE/CONTEXT时，START/STOP仍保持真实传输/协议结果且无热输出；正常
cannot-execute响应、畸形响应和NO_CREDIT分别保留STATE、DATA和NO_CREDIT结果。它
没有证明UART耗时或实际Controller时序。真实endpoint模型验证父未退休时不输出，
退休后分次排出；原8角色/node/MIC查询组合仍100产生、99正式=99消费、1次STOP后RX、
100 UNCONFIRMED退休及credit2。原始CTest输出每池8例的6条生命周期事件完整，四条
正式/消费记录仍匹配；该模型没有真实SSAP wire，不能用来通过完整周期观测器。

新manifest字段pcm_body_periodic_journal_version=1与旧缺省0分开。read-only周期
观测器对v1要求原journal v2全部记录、完整六操作生命周期和START/STOP线上控制
记录，错误/缺失即失败；旧固件/历史输出保留原语义。合成反例明确标注，不补造
模型或UART中的缺失记录。实际SDK链接审计额外验证服务、事件、栈记录及父退休
输出调用边；这是静态见证，不是完整CFG、WCET或实板运行证据。

最终结果、原失败、复现命令、源码输入和固件身份统一保存于：
artifacts/ws63-audio/body-periodic-journal-software-20261118-r1/review.json。
ASan/UBSan两storage ABI为1232/1232、1233/1233，工具1351项通过。单独定向6项和
10项observer边界通过；原先父退休夹具未更新导致的失败另存，不删除历史输出。
SDK/静态内存与原配置回归见同一review，不把构建结果算作加密或普通SLE硬件通过。

五个SDK的438项组件输入与主机测试快照一致；正式工具在构建期间冻结，README只
在全部构建完成后补充，未改动已冻结构建快照。两个新ELF各14条冷记录/输出调用
见证通过；原BODY、1440、SLE signed与488032954候选逐字节相同。新signed SHA：
plain e5c14512864d8e0d9bc777a5d898a50b6f9c9023fec69c1efcf8d67586d761a0；
secure e3f05c226b13d692c7026cd82db6121a14b205bf54f9aec4219270a0c0e97b98。
构建名build-body-periodic-journal-{plain,secure,default-body,default-timed1440,
default-sle}-node1-20261118-r1；精确argv、输入SHA、提交身份及每份manifest的
独立hash验证均保存在review及其相邻文件中。

静态预算仅指组件已分配输入段，不含对齐、Host/Controller、动态堆、任务栈或EM：

| 候选 | SRAM输入 | 其中可写 | 非SRAM代码/只读 | 选定OPEN路径保留量 |
|---|---:|---:|---:|---:|
| plain | 116217B | 116189B | 220548B | 2864B |
| secure | 120656B | 120628B | 253390B | 2896B |

SRAM相对旧周期候选各增加2392B：journal符号2368B、endpoint增8B、两份退休快照
合计增16B，已按实际map/nm对账；不是新的媒体缓存。实际采集/派发/投影保留原
stack_audit分支结果，未知间接边仍为空。未测硬件水位，不能据此判8KiB/7KiB阶段
门槛或整个安全/异常调用链通过。复现构建仍用原--pcm-body-periodic命令；正式工具
README补充了主机/observer命令，stack_audit.py对两个新build分别生成原始审计。

此轮仍无刷板/复位/停核/USB/RF动作，不自动重跑prehost中止矩阵。芯片额外封装/
剥头责任、真实加密、两板周期交付/时延、高格式/AUTO/安全恢复/长测及整个M0～M5
未完成。下一边界继续真实Host/Controller绑定与采集身份核查，不以冷日志修复或
模型成功替代两板正式交付，goal保持ACTIVE。

### 2026-11-18 实际会话协调器、服务与周期数据面的组合（接续8b372a9d）

上一endpoint组合在Host绑定处使用薄夹具；上一实际service测试则隔离了journal
失败边界。本轮不重复实现协议，新增test_body_session_composition，将未修改的
audio_session_backend.c、实际audio_service_session.c/服务owner、原SSAP server、
父连接管理、周期BODY channel/codec/SDU owner与公开core放入同一个程序。应用
通过audio_request/audio_submit调用实际协调器；本测试不直接合成core操作完成。
原endpoint/source任务不在这个测试里，不能把两种组合合称完整板端程序已验收。

```text
audio_request → 实际coordinator → 实际service/owner → 原channel
  ↕ 对端方法响应/LLCP/Controller边界夹具
实际PCM发生器 → 公开core → 实际backend.transmit_origin
  → 完整SDU receipt/标准3B周期头/native输入（此处loopback夹具）
  → 实际native RX入口/SDU身份校验/完整重组/r1
  → 实际backend.receive → core正式应用回调 → 原绝对轴数字sink
```

四个场景是G/T两角色×本地/对端STOP；每例两个会话代次，每代仅一个320B SDU。
先完成正常配置/OPEN，再两次START/STOP、最终RELEASE。对端STOP经过实际SSAP
server收包、方法owner及deferred response，不由测试直接改core为STOPPING。
对端响应仍为显式夹具，首个START返回真实cannot-execute状态，实际coordinator
重试；延迟响应期间不能提前STREAMING。每次出站调用都注入错误父代次响应并验证
未占有当前事务。第二次START用原数据路径，旧RX epoch及公开旧TX句柄拒绝。
两角色均使用initiator=1；本轮没有执行被动follow协调器或第二个真实peer进程。

每例正式2、消费2、补零/尾帧取消/重复/ISR应用回调为0；2次TX保持UNCONFIRMED。
STOP先关闭新媒体准入，native退休前保留TX引用；安全退休后credit回到2，公共
core仍STOPPING，直到已正式交付尾帧在原complete+60000us轴消费才READY。通道
关联始终保留、native path只open一次，RELEASE才关闭并清除配置和池。生成、传输
及sink内容逐字节核对，但native RX是本地TX BODY的显式loopback，不是另一设备
独立产生的双向PCM。无全局序号替代：公开generation、RX epoch、组5/15各自核查。
本轮仍为已隔离的单SDU/单PDU模式，没有据此开放或验收硬件多PDU分片。

冷记录经真实service及测试应用完成回调写入原journal；STREAMING/STOPPING中
printf调用为0。SSAP静止但父仍被引用时flush仍BUSY，模拟父退休后才输出。现有
control_journal_observation对原始CTest stdout独立检查：本地STOP每例24记录，
对端STOP22记录，8操作完成事件与线上控制发生次序一致，overflow/invalid/clock
错误0。该测试是两START生命周期，不能拿单START周期候选observer伪判通过。

使用明确PLAINTEXT_EXPERIMENT后端能力，不声明真实安全能力；native、LLCP ACK、
有效帧观察、时钟、对端响应及退休是夹具，deadline静止查询也为夹具。应用仍得到
LOCAL时间质量、reference_us=0及条件交付元数据，没有实测跨端同步/物理误差界。
每例只两帧，不是100SDU/s持续运行、吞吐、WCET或长测。SDK仍拒绝周期候选混入
restart，本模型不会扩大正式能力或取消该隔离限制。

最终两storage ABI ASan/UBSan为1236/1236、1237/1237。仅host CMake、共享test
fixture的可选输出和新测试变化；223项生产C/头文件及component/README均与
8b372a9d相同。五SDK及1351工具测试复用上轮证据，本轮没有重建/重跑这些项目。
初始头文件/链接与夹具错误保留；focused默认1024B截断使独立journal观察失败，
改用原有16384B采集选项后保留完整原始输出，没有修改日志内容或放宽校验器。
证据：artifacts/ws63-audio/body-session-composition-software-20261118-r1/review.json。

本轮无USB、烧录、复位、停核或RF动作，活动进程检查为空；E310仍309。原prehost
失败及未执行矩阵、Controller头部责任、真实两板周期交付、安全恢复、校准时延、
高格式低时延/AUTO、普通SLE/长测与全部M0～M5未完成项保持，goal ACTIVE。

### 2026-11-18 周期BODY采集入口与配对证据契约（接续dbbf19c6）

已核对旧第4轮prehost失败：尚未附着PCM/创建IOB，现有证据不能归因到标准BODY。
原失败与未执行矩阵保持。本轮直接缺口是control_campaign只接受旧FIFO BODY1；
周期BODY2/条件r1已有可构建入口与单日志观察器，却没有配对采集入口。

复用原control_campaign增加显式--periodic-body-capture。普通campaign_profile与旧
--body-transport-capture仍拒绝新候选，二者不能混用。新入口仅接收已授权301/305、
两个不同应用node、secure fresh-pair、320B/10ms、明确1s源、60ms缓存、receipt1、
owned align4、journal1及原TX/RX envelope/原始身份捕获；仍排除重启/恢复/压力/
故障复位混合。共享检查只在显式周期入口接受duration2和timing policy3，保留原
安全/资源/版本/时序检查。未将旧1440的checked-copy/first1约束套到新BODY路径，
也未给普通入口放宽它；新路径由原完整periodic_body_profile复核其实际契约。

I/O前核对两个signed哈希、manifest原始SHA，以及实际journal链接审计的精确14项
键和值。14条边的定义迁到既有control_journal_evidence，与构建器和采集器共用，
避免各自漂移。修补了新capture元数据缺少pcm_sdu_receipt_version的复制问题。
保留原逐板held-nRESET/UART-drain边界、禁止重复复位及错误中止策略；不追加重试
旧矩阵。新采集开始时固定保存全部非test的现有Python工具及SHA供后续独立重放。

配对分析仍在既有service_timing_evidence/analyze_control中组合，不新增数据路径：

```text
记录的复位边界/唯一启动 + 磁盘构建/manifest/链接见证
 → 原生READY实际G/T角色 + 原首事件live map/切换检查
 → 第一份TX/RX描述符与BODY字节 + 独立标准头/320B内容解码
 → 完整SDU receipt/clock/copy/r1 + 正式应用样本/CRC/消费总账
 → 冷控制生命周期 + credit/退休 + 子链路安装/清理证据
```

应用node与无线角色分别取证。RX admission epoch与child epoch分别命名，RX envelope
只与同一份RX layout的epoch/counter/handle对账，不能与READY epoch直接相等比较。
首包内容、组计数、实际wire在两个方向分别关联；缺少首包保持失败，不换后续更好
样本、不拼接原UART、不相减两板时钟。prehost缺少READY时保留原复位窗口、UART/
campaign SHA及原FAIL标志，不产生媒体丢包分母。实际固件烧录身份仍需独立flash
receipt/读回证明；磁盘signed/manifest吻合仅为expected image，字段保持未证明。

periodic_chain_observed仅表示这些有界记录相符；配置快照map原判据、live map、
正式交付、消费、TX UNCONFIRMED及源实际first→last跨度分别报告。整体pass、
full_acceptance、header_owner_proven、standard_RF_proven、installed_image_proven、
全帧消费关联及校准E2E仍false。正常CLI沿原aggregate返回非零，不把观察完整写成
M0～M5成功；单日志periodic-body入口继续可独立使用。

验证分账：新增11项工具测试，完整Python1362项通过。profile/坏版本/错误node/
审计键或SHA/混合模式/短窗口等均在Session前拒绝。pair glue测试真实执行复位/
构建/SHA/标准BODY解码，已分别测试的timing/map/envelope/子链路解析边界由夹具
替代；明确覆盖RX epoch7与child1、缺失/重复首捕获、错误owner、旧boot/原FAIL。
它不是一份完整新硬件UART。两组真实新SDK元数据分别经301/305映射进入实际CLI
预检，在mock Session构造处人为终止；无串口、复位命令或UART文件，后续观察按
缺证据失败。对应目录名称带preflight-model并保存preview-receipt.json。
另只读重放原fixed-playout-wake四轮，三段媒体及第4轮prehost FAIL的结果与原
control-result逐值完全一致，原文件SHA不变；未重复任何硬件运行或修复旧日志。

两个secure捕获SDK均构建通过，439项组件输入与dbbf19c6相同；未改生产C、标准
载荷、r1、缓存、credit或无线时隙。源端点/数据面主机1236/1237复用上轮，不重跑
成新硬件证据。SDK完成后仅只读periodic_body_capture函数及其test完善了RX epoch
独立性和失败provenance，构建driver及所有实际链接审计函数未变。快照旧/新SHA和
AST差异保存在review；不声称全部工具快照与提交逐字节相同。

node1 signed c702112373cd57b7121ce9cfe0df73a6acd12dd68bc3919e9d2b8481899d2bd6；
node2 signed 1b3a40da50ec7029baa303a0f957297aa6bfbd286dc2d948c1b90c7908a32594。
两端组件SRAM输入123321B（其中可写123293B），相对先前secure周期候选增2665B，
全部来自既有ws63_pcm_layout.c.obj捕获存储。非SRAM代码/只读分别259614/259744B；
选定OPEN保留量2896B。均非全系统RAM/栈峰值，不包含动态/Host/Controller/EM或
硬件水位，原8KiB/7KiB工程门槛仍未由此满足。

证据根artifacts/ws63-audio/body-periodic-capture-software-20261118-r1/review.json；
build-body-periodic-capture-secure-node{1,2}-20261118-r1保存实际argv、ELF/map/sign、
所有静态审计及冻结源码。重现命令与会复位/只读边界见tools README当日节。
本轮无设备操作，E310仍309，不改接RF；实际两板周期r1交付、唯一封装责任、实际
MIC/校准时延、安全恢复、普通SLE、高格式/AUTO及长测/M0～M5继续未完成，goal ACTIVE。

### 2026-11-18 实际PCM endpoint的周期STOP→START组合（接续5bc8959f）

按用户“不改接，继续软件核查”接续。E310 RX2仍接23121309；没有烧录、复位、停核、
串口、RF或I²S动作，不自动重跑旧prehost失败矩阵。goal保持ACTIVE。生产225项输入
（C/头、component.cmake、README）与5bc8959f完全相同；仅扩展原主机CMake和
test_body_pcm_application，不开放SDK周期restart准入或配对capture的单流限制。

原endpoint组合只跑一轮100个模型SDU；原实际coordinator/service组合只跑每代一帧。
本轮复用前者同一个数据路径，执行实际endpoint的两轮有限源与公开core状态机：

```text
原配置/OPEN → START(gen1) → 100个完整PCM SDU → STOP/DRAIN
  → READY、原通道关联仍在 → START(gen2) → 100个完整PCM SDU
  → STOP/DRAIN → RELEASE、撤销数据路径
```

每轮仍走实际发生器、公开提交、完整SDU receipt、周期标准BODY编码、channel/timing、
标准身份校验/重组、条件r1、正式endpoint回调和原绝对轴sink。native接收由显式的
另一节点PCM发生器夹具供给；没有用本地ticket或日志代替线上BODY。每次构造器输入
仍断言323B=标准适配头/ordinal3B+320B业务PCM，逐字节检查业务内容；软件封装责任
不据此升级为已证明的空口唯一生成者。PHY/MIC、真实Controller/对端/Host绑定/时钟/
timer/退休仍是夹具，不能把这个程序与实际coordinator组合合称完整两板实现已验收。

八个新增场景为G/T×应用node1/2×明文/4B MIC查询配置，原八个单轮场景保留。
每个新增场景的结果：

| 项目 | 主机组合实际结果 |
| --- | --- |
| 产生/提交/安全退休 | 200/200/200，TX全部UNCONFIRMED |
| 正式有效回调/实际消费 | 198/198，每轮99；内容/重复/补零0 |
| 另外两帧 | 每轮最后一帧在已接受STOP后进入native RX，按原策略拒收；非空口丢失、非已交付尾帧取消 |
| 正常尾帧 | 每轮6个已交付尾帧在原绝对播放时刻排空，cancel/expired/tardiness均0 |
| 通道/资源 | native path只open一次；最终TX/RX池0、credit2、timer静止，RELEASE才关闭 |
| 旧事件隔离 | 第二次START拒绝原RX epoch的真实BODY副本、旧公开TX句柄及旧TX完成，均不占新credit/媒体池 |
| 源时长 | 每轮100帧的模型首末生成跨度990000us；不是实板1秒运行或长测 |

首次新增八例在第二次源对齐失败的证据保留：夹具反复用新的observed_us重标最初
父事件tick，超过真实audio_radio_unproject的1s距离保护。已修正夹具为每10ms父
事件推进reference tick/sequence/observed_us，未改变生产1s保护、源100ms对齐预算、
收集窗口、r1、2ms条件、60ms缓存、credit或时隙。没有把这个模型失败归因为芯片故障。

两storage ABI全量ASan/UBSan为1244/1244、1245/1245；LSan沿原ptrace限制关闭。
640/1440是编译存储容量，不是本轮验证了640/1440B业务包。原full-suite JUnit默认
16384B将两轮stdout尾部截断，原文件保留；对同一冻结二进制仅重放新增八例/ABI，
以30000B保留完整输出，没有拼接日志。旧截断观察FAIL保留，未修改观察器或判据。

复用control_journal_observation、source_alignment_observation、cycle_time_observation、
cycle_tails及stop failure工具独立核查16份完整模型stdout：8事件顺序、两代源时间、
两轮资源/正式交付/消费、DRAIN/重启/最终RELEASE均对账。Python独立重建每轮4份
PCM样本并核对CRC，累计128份；不是全部198帧的实板交付/消费逐帧证据。源对齐
完整记录含两cycle和最终快照，FIRST_FAILURE为0；不把条件投影称为物理误差界。

证据根artifacts/ws63-audio/body-endpoint-restart-software-20261118-r1/review.json；
host-body-endpoint-restart-{640,1440}-20261118-r1保存439项冻结源码、原始全量JUnit/
日志及restart-complete.xml。复现用原test_host.py，再以README命令采集完整定向
输出；review.py仅组合现有只读观察器，不接触设备。两secure捕获SDK及1362项工具
测试复用5bc8959f证据，此轮未重建/重跑，没有新固件或硬件结果。

下一步仍为实际Host/Controller周期绑定和头部责任的具体缺口、正常两板生命周期及
原prehost失败调查；不以模型START复用打开安全恢复guard。多PDU真实分片、RF唯一
头、真实MIC/时延、逐帧补零、持续交付、安全恢复、普通SLE、高格式低时延/AUTO及
长测/M0～M5继续未完成，历史298/300、UNKNOWN与TX UNCONFIRMED分别保留。

### 2026-11-18 完整回执/收集窗口与实际RV32发送构造组合（接续763ff7ae）

核对HEAD/工作树和活动进程后，确认没有活动实验。继续用户指定的软件核查，E310
RX2仍309，无设备操作。上一主机组合执行真实service_timing但native提交是夹具；
上一实际C/原厂构造组合执行真实native但窗口由测试预制。本轮补两者之间的执行
证据，复用native_tx_contract新增显式timed-sdu case-set，不新增生产发送入口：

```text
完整320B业务SDU
 → 实际ws63_service_timing_submit_periodic冻结receipt
 → 实际ws63_service_timing_submit/collect按receipt选唯一组
 → 原borrowed publisher/SDU owner/codec生成000a00+320B
 → 实际ws63_native_tx_submit_input_window/submit_input/submit_owned
 → 原厂计数器、init/prog/fill/update_dataid指令
 → 真实native take → 实际SDU完成聚合/资源静止
```

这里只执行发送准备和退休，没有本轮RX/r1/应用回调/sink。它与上一endpoint/协调器
模型不能拼成两板完整验收。入口仍是纯PCM；标准适配头由既有软件BODY层唯一添加，
业务地址是BODY+3、最终TXPD指向4字节对齐的BODY起点516（EM字节偏移），未写P−2。
实际复制/原厂构造输出保持323B BODY及明文323/4B MIC查询327的描述符长度；后者
是原厂长度/MIC查询执行，不是计算MIC或完整PHY长度证明，不能确定空口有无额外头。
原align4、EM源重叠/容量检查、借用指针清除、原地址恢复和安全退休契约均未修改。

六场景×plain/secure查询×原始SED168=0/0x800，共24个新鲜VM。SED值不命名为G/T
角色或已支持的硬件帧型；参数是显式夹具instant1000、group80、R7375、A10000，
并非本轮通过协议协商得到的板端wire。父时钟、分配器、生产者输入、MIC查询和退休
指示是夹具；计数器算术在原库指令上执行，不能当作真实ES/EEQ调度证据。

| 场景 | 关键结果 |
| --- | --- |
| 77正常单SDU | 完整receipt/原窗口贯穿native接受和原厂TXPD，退休UNCONFIRMED |
| 78 Host时钟获取延迟5ms | receipt仍1000000；目标仍99，opening997626、cutoff1003874；observed1005000后TIMEOUT、没有下交/原厂描述符写入 |
| 79两片几何 | 当前周期适配明确UNSUPPORTED，在timing尝试/clock/资源准备之前拒绝 |
| 80错误父generation | SELECT阶段STALE，未分配目标或占媒体资源 |
| 81排队后取消 | 无原厂program，安全退休CANCELLED，归还native额度并完成SDU聚合 |
| 82保留owner再提交 | pause/resume后source generation21→22、组99→100，沿同一owner再次封装/构造/退休；不等同SSAP STOP/START |

总28次请求（82每VM两次）：16接受并安全退休，8次timing拒绝，另4次早期不支持；
12实际program/48个原厂构造入口、72个原厂计数器入口，4个排队取消；24VM最终均
FREE2、队列/在途0、SDU metadata quiet，两个原始buffer地址各恢复一次，共48次。
这不证明空口发送或对端交付。所有借用指针在成功、拒绝和取消后清除，不以结果成功
为credit回收前提。独立Python逐字节复建BODY/PD、精确核对receipt/拒绝原始结果、
完整目标/时窗、新代次、计数器输入/返回和原厂store范围；未放宽旧oracle。

plain ELF SHA256：5176909f755a2d82772ca49dd9dd1fdae08712bc125e502839024c07de5b72c6；
secure ELF SHA256：e348616f4d1a540b4e622e80a2be9d044bbb206e3f2056f7d94f6b291f0d16dc。
这些是隔离QEMU ELF，绝不可烧板。Controller仍017a773c…，六个原始函数section
与原archive完全相同，实际C函数留在0xa60000..0xa68000、原厂函数在0xa70000银行。
新桥入口分别0xa65224/0xa652a8，其余精确入口、原段/运行库/QEMU/probe SHA见review。

7项新工具测试及全量1369通过；旧direct/single/formal三个实际RV32数据集共76例
只读用新共享算术审查重放，全通过、原文件不改，未重新启动旧VM。保留初始缺构建
宏拒绝、沙箱Unix socket拒绝、旧空producer夹具自动推进counter导致错过目标等
失败。修复的只是测试夹具与执行/读出工具；生产225输入完全不变。最终r6包含完整
原始拒绝记录，不把较早中间运行缺记录补成新证据。主机1244/1245与两个secure SDK
复用上一轮，没有新主机全量/SDK/硬件运行或栈/整机内存上界声明。

证据：artifacts/ws63-audio/timed-native-sdu-software-20261118-r1/review.json；最终VM
目录timed-native-sdu-contract-20261118-r6含冻结440项组件输入、ELF/map/原始对象/
反汇编/参数/每例寄存器及EM访问；复现见tools README。源码修改仅隔离测试wrapper/
header及原工具/测试/docs；不启用SDK周期restart、多PDU、更新或安全恢复guard。
下一继续实际平台绑定/正常协商与接收交付缺口。RF唯一头、实际MIC、全帧接收、
校准时延、旧失败/UNKNOWN/补零、高格式低时延/AUTO、恢复/SLE/长测及M0～M5未完成。

### 2026-11-18 接续0474ed6b：实际原生RX复制与正式周期交付的RV32组合

用户维持E310 RX2接23121309，继续软件核查。开始及接续时只读进程清单无活动板端
实验；本轮没有烧录、复位、串口或RF动作，不重启旧prehost失败矩阵。生产数据面、
align4、EM源重叠/MIC容量、原地址恢复、缓存/r1/2ms门槛/credit/时隙均未改变。

此前formal-sdu的transport直接调用标准重组器，绕过实际原生RX描述符消费和FIFO。
现复用同一工具，新增显式`--native-receive`，仅可与formal-sdu/native counters
及plain/secure查询profile使用；不新增生产入口，不与local-FIFO证据相互降级：

```text
纯320B公开PCM → 实际SDU/BODY准备及native TX所有者 → 原厂TXPD/计数器指令
 → [声明式RXPD/SED传输及ROM长度/MIC查询、描述符释放夹具]
 → 实际evt_task_gle_iob_process_rx_content_isr
 → 实际有界复制 → 释放RXPD（夹具立即销毁原EM载荷及描述符）→ 仅记录有界唤醒
 → 实际ws63_native_iob_poll/poll_budget（任务借用FIFO尾）
 → [显式测试桥：以记录的native_base/air_control、已接受几何及origin求周期身份]
 → 实际audio_periodic_push_identified严格拆头/重组/周期交付
 → 实际audio_backend_receive/audio_poll → 正式应用回调 → 绝对数字sink消费
```

方括号是夹具，尤其测试桥不等于执行了整份ws63_service_channel.c。本轮没有执行
原厂全描述符ISR、实际SSAP/LLCP、无线时钟、加解密/MIC、ES/EEQ或RF。TX live/security
判断仍为既有夹具，测试构建只将RX模块内未使用的同名TX-live/fail符号隔离；没有在
生产替换函数。原库017a的六个构造/计数器section保持逐字节一致，RX get_base(2,1)
也执行原厂指令，实际RX父/子指针、代次、复制、借用和队列退休由生产C执行。

同一软件BODY契约保持B0/B1/组内编号＋N字节数据；完整段`00 0a 00`＋320B，两个片
为`02 05 00`＋前160B、`06 05 00`＋后160B，刻意倒序到达。组内SDU编号均0，公开
序号5..12由独立native计数器/几何/origin映射，不将payload、ticket或event当全局
SDU编号。实际RX记录保留parent generation11、child2、公开RX epoch1、原生base、
group/event、control、coarse/fine；后者均是声明式输入，不宣称RF字段实测。

隔离EM为32KiB：两个TX块512..3576、TX SED3616..3812、RX SED3812..4008、RXPD
4096..4168、RX buffer16384..17916，分别归属且不重叠。TXPD仍指向align4的BODY起点
516/2048，未P−2写值或RX skip2；原厂PD长度为BODY＋MIC查询的0/4B，不能等同完整
PHY长度。代码/固定池增加只在QEMU测试银行：RX C及测试桥放audio code银行、RX
队列放原formal workspace，均保留边界断言；不是板端布局、SRAM或栈上界。

八个新鲜VM＝单/双PDU几何×plain/secure MIC查询×原始SED168的0/0x800；原始值不是
已验证G/T角色或帧模式。64个模型SDU全部正式回调/消费，96个PDU的载荷在EM销毁后
仍正确，96次RXPD释放/副本退休，96次有界通知，96次任务回调。每次借用中重入poll
被拒绝；两次STOP静止、旧epoch直接resume拒绝、新epoch恢复及原owner复用、live
unbind拒绝、最终退休解绑，均执行实际RX C；最终副本/借用/绑定0，TX FREE2、公开
credit1/池0、16次原buffer地址恢复。64次TX完成仍是UNCONFIRMED。START后没有发送
新PCM，不能把本例称为完整重启流；两完整流的endpoint模型仍作为独立证据保留。

独立审查逐字节重建每个BODY/TXPD/RXPD、核对所有RX元数据及custody18项、原厂两
句柄计数器的输入/返回/调用数与同一代码地址，验证全部正式PCM和消费hash。旧模式
拒绝新证据字段；缺字段、错长度/状态/时戳/编号/布尔伪整数或部分完成不得通过。
RX错误/缺片/超时/旧事件等原有主机测试未被新正向组合替代。双PDU软件组合不能
开放实际周期service_timing仍拒绝的几何，也不改变能力声明或SDK guard。

最终ELF仅供QEMU，禁止烧板：plain SHA256
f51463830415ad291d113fbb0670e6976044cb2fb8d9437b2ea0e9c36f9b55ec；secure SHA256
51cbc2cabf11109a11eac763da54cfb95cbd61acb1ebbcf80813caed15dd02fc。
证据根`artifacts/ws63-audio/native-rx-formal-software-20261118-r1/review.json`；最终VM
`native-rx-formal-20261118-r6`保存441项冻结组件输入、工具/脚本、ELF/map/原对象与
逐例观测。重现见tools README；生产225项与0474ed6b一致，本轮未新构建SDK，复用
其四构建记录，不能称新固件已验证。两个存储ABI完整ASan/UBSan回归1244/1245、
1372工具测试及八个新/八个旧VM通过；另只读重放旧100例（不启动旧VM、不改输入）。

保留r1符号/隔离银行失败、r2 socket拒绝、r3未初始化的未选SED字节导致独立审查
失败、r4中间成功、r5编译/tmp配额失败；不将r3的C断言成功冒充独立验证成功。三次
主机构建及两轮工具测试的/tmp配额失败也保留。nominal1440-r2忘记pool flag，实际
640并明确拒作1440证据；r3才以正确flag验证1440。仅清理本轮已退出构建的中间文件，
保留源码/命令/日志/JUnit/缓存/选定二进制及哈希清理凭据，未触碰其他任务目录。

这证明已声明的BODY可经实际RX副本所有权进入标准身份/重组/公开回调/sink，不证明
空口没有额外硬件头或芯片自动剥头，唯一封装责任仍未由RF闭合。普通默认opaque、
隔离BODY候选、旧失败/298/300、UNKNOWN/补零/STOP、Host迟到、实际MIC/校准时延、
高格式低时延/AUTO、恢复/普通SLE/第三方/长测与M0～M5保持独立且未完成，goal ACTIVE。

### 2026-11-18 接续a06c1e49：原厂RX长度指令与拆头边界

继续软件核查，未改E310 RX2接309、未操作两板。工作树原有.gitignore/20个iso_probe
文件保留，进程只读清单无活动硬件实验。a06的长度计算仍为算术夹具，本轮给原工具
增加显式`--native-rx-length`（必须同时native-receive/formal-sdu/native counters），
执行本机017a archive的evt_task_gle_comm.c.obj中evt_task_gle_get_rx_length；其余
Controller TX构造和计数器保持原指令，实际RX C与标准重组/公开回调/sink仍按原路径。

证据身份：comm对象SHA256
5308698d59da09931b754ff45136687fcfe2a28081bf98080f527404bdf05020，函数原始section SHA256
cb4b1118174ef9ffebaa2131c6d12de86eba31b19c1c53c217032bf31bea4f90。两个query profile
均验证原段未改；仅弱化同成员其余定义供隔离链接，最终ELF中它们全部被GC、不留下
第二份common模块。SDK静态样本build-discovery-ingress-pcm-regression-20261118-r1
的实际函数在Flash0x33e9a4，大小0x2a，反汇编与ELF哈希另存证据根。这不是重新运行
SDK或板端取证。此前泛称“ROM长度查询”不精确：本轮执行并核对的是库对象，不将
其称为ROM dump；MIC-enabled查询本身依旧是显式夹具，不执行加解密/MIC。

```text
原厂函数：raw = RXPD[26..27] >> 5
          raw == 0 : return0（不查询MIC）
          raw != 0 : 查询encrypt_is_rx_mic_en(handle低8位)
                    启用则减4，结果以16位返回
实际适配器：校验状态/owner/length/固定池及EM块范围 → 有界复制后释放
任务：借用已拥有副本 → 标准适配头decode/身份/重组 → 正式回调/数字消费
```

该函数不读取、解析或扣除分段/长度头和组内SDU编号，不能据此向RX再添加skip2。
这仅界定库函数；RXPD之前硬件是否已生成/剥离其他字段仍无独立音频RF证据。标准
适配体N、BODY长度、含MIC原生长度和完整PHY长度继续分账，不把原始RXPD length当N。

| 注入原始长度 | 明文查询 | MIC启用查询 | 实际处置 |
| --- | --- | --- | --- |
| 0 | 0且不查询MIC | 0且不查询MIC | 原生拒绝空长度，描述符安全释放 |
| 1..3 | 1..3 | 65533..65535 | 启用时16位回绕，现有容量guard安全拒绝；不把它命名MIC/CRC错误 |
| 4 | 4 | 0 | 启用时拒绝空长度 |
| 5..8 | 5..8 | 1..4 | 合法原生长度可复制；本组0xa5内容为截断/不支持非周期格式，任务拆头拒绝 |
| 1440/1444 | 1440/1444 | 1436/1440 | 当前raw固定池上限1440，超出即拒绝 |
| 1445/1532/2047 | 原值 | 1441/1528/2043 | 超当前raw池容量，拒绝且无正式交付 |

每个VM先正常发送8个320B模型SDU，再完成STOP/START状态复用/最终RELEASE和正向
custody快照。之后另建generation12、epoch1的RX-only测试绑定，逐一注入14个边界包；
该绑定无父连接/协议身份，不伪造真实会话。边界数据全为0xa5，原生接受的副本由
实际标准decoder在任务上下文拒绝，输出对象保持不变；不合成SDU、不调用应用，
正式PCM计数前后逐字节不变。每次释放仍立即销毁EM源和RXPD，副本借用与退休照常。

八VM（两几何×plain/secure MIC查询×原始SED168两个值）共：
- 正常64 SDU正式有效交付=64数字消费、96 PDU；64次TX仍UNCONFIRMED。
- 边界112次：52次原生容量/空长度拒绝，60个原生副本被任务拆头拒绝；均不是有效PCM。
- 合计208次RXPD安全释放、156次副本退休（96正常＋60边界）、最终绑定/副本/借用0。
- 原厂长度函数208次、MIC查询夹具200次；8次raw0精确跳过查询。208次原厂PC+0x14
  的16位EM读均核对真实地址0x4901101a/原值/结果，不只核对本地预制“应得长度”。

新增三组工具测试，全量1375通过；八个新VM和八个旧native-receive新鲜VM通过，旧
116例原始数据只读重放。上一轮1244/1245 ASan/UBSan和SDK结果复用，不重新执行，
本轮仅RV32专用三个测试header/链接配置/观察工具有变化，生产225项与a06完全一致。
原厂函数扩展不自动成为ASan/硬件验证。保留r1单段objcopy丢失必要符号的FAIL、r2
隔离fixture代码银行超界的FAIL；只将测试协调函数noinline放入既有fixture银行，
没有改变板端内存布局。r3中间成功保留，最终r4才含EM逐读审查与准确来源注释。

最终QEMU ELF（禁止烧板）：plain SHA256
6ed9b9755f685d842ab39c2a2d66f95362b68f9243daf8e826d6517e2828045a；secure SHA256
4802eebc1f4c54f1af25d40b8cd9e5199ed893ab0f39c7d9c90d5d1eafd2cfab。
原始输入/命令/对象/ELF/map/反汇编/逐例结果：native-rx-length-formal-20261118-r4；
独立审查/静态SDK函数/最终源码提交：native-rx-length-software-20261118-r1下review.json、
sdk-selected-rx-length.asm和delivery-source.json，完整前缀artifacts/ws63-audio/。

新发现的下一整改项：当前ws63_native_rx.payload及长度guard直接使用AUDIO_MAX_SDU。
在本轮1440存储ABI中，1440业务的显式周期BODY应为1443、含MIC1447；EM块1532能装，
但raw副本1440装不下。默认640的最大SDU与643B BODY也需逐profile核对，不能把
业务池容量直接当作含协议头的原生容量。320基线没有越界，不扩容缓存/credit来掩盖
等待；应在已选BODY责任契约下独立定义有界raw容量，保留opaque ABI/EM/MIC/对齐/
原地址恢复和全部保护，再验证最大完整SDU。当前没有据此开放高格式或删除长度检查。

原厂全描述符ISR、真实MIC/安全错误、唯一封装责任、实际收发时钟/整份service_channel
与SSAP仍非本轮执行范围。旧298/300、UNKNOWN/补零、Host迟到、校准时延、高格式低
时延/AUTO、恢复/普通SLE/第三方/长测与M0～M5继续未完成；不把长度边界通过当完整
音频交付，不用本轮计数解释其他历史丢帧。

### 2026-11-18 接续1018efb9：BODY原生副本容量整改

上节定位的“1440业务＋3字节周期BODY超出1440 raw副本”现已在软件层修复。生产
修改仅ws63_native_iob.h/.c：新增私有WS63_NATIVE_RX_BYTES，显式BODY_TRANSPORT构建
为AUDIO_MAX_SDU＋共享codec的AUDIO_IOB_PERIODIC_BODY_HEAD；opaque仍为AUDIO_MAX_SDU。
raw数组维度、原生长度guard、checked-copy的sizeof容量由同一声明同步决定。公开
PCM池/AUDIO_MAX_SDU、12个RX槽、credit、r1/2ms门槛、缓存、时隙及能力声明不变。

```text
业务PCM：640 / 1440
周期适配BODY：3字节标准头＋PCM = 643 / 1443
本层raw copy：上述BODY（MIC由已核对的原厂长度查询扣除）
MIC启用查询的1440样本：RXPD raw1447 → 库返回1443 → RAW容量1443
正式回调：实际decoder/重组去除BODY头，仍只交付640 / 1440字节PCM
```

这不是统一给全部IOB多收3字节。仅已选择的软件周期BODY责任契约使用该空间，
不猜type/MAC/CRC/PHY或其他硬件字段，不写P−2、不加RX skip2。owner/代次/状态、
MIC错误状态、实际EM范围/块大小及释放前复制保护完整保留；RAW上限不是某条会话的
准入条件，实际几何/长度/编号仍由原标准consumer复核。未实现的非周期模式仍拒绝。

实际C主机组合新增test_native_body_capacity，复用原native生命周期/固定队列测试，
而非另建数据入口。完整业务由实际codec编码，实际原生内容ISR复制并释放RXPD（夹具
立即销毁源），任务借用→标准身份/重组/周期交付→正式公开回调→数字sink消费。每个
存储ABI两次完整SDU，正常STOP保留native绑定、新epoch START复用、最后RELEASE/
退休解绑；逐字节模式与两份独立FNV对账，无补零或ISR应用逻辑。每轮另测raw上限＋1、
EM末端短1字节、实际块容量短1字节：都拒绝，无queued增长，描述符安全释放。

| 本轮存储模型 | 最大业务/真实BODY | 正式交付/数字消费 | 边界拒绝/释放 |
| --- | --- | --- | --- |
| 640 | 640 / 643B | 2 / 2 | 6拒绝，连同有效包共8释放 |
| 1440 | 1440 / 1443B | 2 / 2 | 6拒绝，连同有效包共8释放 |

640模型采用既有16kHz16bit mono20ms格式；1440模型采用既有隔离48kHz24bit mono10ms
格式，以检查最大存储尺寸。这些是实际C格式/容量组合，不是20ms正常无线协商通过，
更不能替代已批准48kHz24bit双声道5ms/高带宽低时延目标。Controller、父时钟、长度/
安全查询、控制完成、唤醒与退休是夹具；没有执行整份service_channel、真实SSAP/
LLCP/射频/MIC或校准时延。模型按next_playout推进时钟，不将其称为实测时延保证。

复用原RV32工具新增显式native-rx-body（须native-rx-length/native-receive）。真实
原厂长度/构造/计数器指令及真实RX C，在plain/secure查询、原始SED两个值、两种
PDU几何下共8VM通过；正常320B正式回调=消费64SDU。另112边界包在真实原厂查询后
核对capacity−1/capacity/capacity＋1，含MIC的1447→1443精确装入，1448→1444拒绝。
边界64个原生副本只因0xa5截断/非周期格式被decoder拒绝，不计有效PCM；合计208
RXPD释放、160副本退休。最大有效640/1440的正式交付在上述C主机组合验证，不把
独立的原厂长度/原TX构造证据拼成“最大PCM空口已经成功”。旧132个RV32数据只读
重放通过，没有改原输入或旧FAIL，旧模式拒绝新BODY容量版本字段。

两ABI全量1245/1246项ASan/UBSan、1376项工具测试通过。保留before-guard隔离FAIL：
仅将新存储/新模型中的生产C回退为1018旧长度guard，最大BODY被拒、原生所有权测试
断言失败；其余source一致。这不是完整旧SDK/固件重放。早期定向结果也保留，最终
验证以两份冻结全量主机source/JUnit为准。工具静态差异诊断首次误读6字节l.li的高
半字，原字节/失败说明保留；按objdump和真实LE字节序校正，未改变固件或测试结果。

内存分账：同两套已测ABI，opaque/BODY的record分别均为680/1480B，payload offset
分别35/36；643/1443的数组占用了原结构的尾部对齐余量。C数组必须显式定义，不能
把匿名padding当合法payload。private BODY仍须全构建重编译，不能混用旧声明。两
SDK的native RX queue均8160B、native IOB已分配SRAM输入段8514B未增加；组件已分配
SRAM输入BODY123321B、opaque114194B均与各自旧样本相同。此统计排除对齐、厂商对象、
堆/任务栈、Controller EM，不是整机/峰值RAM或栈水位证明。

SDK构建/静态门禁两项通过，未烧录：
- BODY320安全基线的全部ALLOC段仅receive_descriptor中raw上限由640改643；指令数/
  调用/存储不变。signed SHA256 b16ba1e1a0981c2d8cb999327c1ce979501c24c0038a99db7e299d9a06309036。
- opaque原生RX指令/布局/上限完全一致，但全镜像不相同：新增enum令两个内部ts暂存
  区UID9998/10154变10000/10156，词典排序对调0xa1e250/0xa1e460。ALLOC差异仅两个
  local528B统计快照的正确地址重定位；不是业务对象/Controller地址修改，也不将其
  隐藏为“bit-identical”。signed SHA256 f0f1d20cccb26765ab2a633bad7884522af8cc6336a048ec99682348c5828de3。

最终源码提交/构建哈希、完整source、命令、原始JUnit/ELF/map/输入/逐字节与FNV
审查、静态ALLOC差异及内存结果，见artifacts/ws63-audio/native-body-capacity-software-
20261118-r1/review.json与delivery-source.json；两个build-native-body-capacity-*目录和
native-body-capacity-rv32-20261118-r1保留原始输出。普通SLE硬件回归、两板角色交换
及最大PCM真实空口均未执行；RF仍309，不将本次ABI/构建当无线验收。唯一头责任、
真实MIC/同步时延、旧UNKNOWN/UNCONFIRMED/补零/迟到、高格式低时延/AUTO、恢复/SLE/
第三方/长测及M0～M5继续未完成，goal ACTIVE。

### 2026-11-18 接续b2b4700a：真实native FIFO接入完整service channel组合

核查结论：显式BODY_PERIODIC候选已通过生产service收发入口处理标准周期适配体，
普通构建仍是opaque。当前正常service的body_extent仍明确限制320B/10ms、PDU327、
BN1/FT1、组内SDU0、单PDU；未将codec/底层SDU模块的多片能力冒充SDK周期能力。
align4、EM源重叠拒绝、MIC/块界、原地址恢复及安全退休保护继续启用。本轮没有向
P−2写头、添加skip2或更改生产225项输入，也没有解开SDK多片/重启/安全恢复guard。

前轮RV32验证的真实native RX→标准assembler/core使用了任务桥；前轮完整service/
endpoint测试则直接注入ws63_native_rx记录。两者不能拼成同一执行。本轮新增链接组合，
消除这两种独立夹具之间的覆盖缺口，复用同一生产队列、service回调和周期重组器：

```text
实际endpoint生成完整320B PCM
 → actual core/receipt/timed-SDU/标准codec准备周期BODY
 → native TX边界夹具（原厂构造器/退休指令另有独立RV32证据）
 → 对端PCM模式夹具编码BODY，写入测试EM的RXPD/SED
 → actual evt_task_gle_iob_process_rx_content_isr
 → actual固定FIFO复制；释放RXPD时立即销毁EM源及描述符
 → actual任务借用/epoch；观察wrapper转给service实际注册的唯一回调
 → actual完整service_channel的父/流/状态/SDU身份和标准拆头检查
 → actual周期交付/公开core/正式应用回调/绝对数字sink
 → actual副本退休、STOP暂停/排空围栏、新epoch START、RELEASE解绑
```

输入只给字节、SED base/event/control，不从测试记录注入generation或stream_epoch；
两者由实际原生binding赋值。init/epoch的链接wrapper调用原函数，只观察注册/代次；
没有第二个RX队列/生产处理者。每次借用期间试重入poll必须STATE，ISR中仅复制/释放/
唤醒夹具，应用与sink断言任务上下文。nm和冻结链接输入确认actual native/service函数
均存在，旧直接注入main已被GC；只读常量名字残留不当作该旧函数执行的证据。

新增12场景/存储ABI，ASan/UBSan两ABI全量1257/1258通过：

| 组合 | 每例实际结果 | 适用边界 |
| --- | --- | --- |
| 两角色×plain/secure查询，4例 | 15PD释放、13副本退休、11任务回调、2正式=2消费 | 11回调=1未START+4非法标准头/身份+2重复+2STOP拒收+2有效；另2副本取消、2暂停后阻挡 |
| 两角色×两endpoint角色×plain/secure，8例 | 两轮各100源帧，200PD/副本/任务回调全退休，198正式=198消费，2 service STOP拒收 | 每轮99有效，最后一帧在STOP接受后到达；同一数据路径再次START，最后RELEASE；不是无线丢包率 |

第一组分别覆盖错误组内SDU编号、分段类型不匹配、重复BODY、STOP请求已排队但尚未
暂停时的回调、poll后/暂停前插入ISR、已暂停后的ISR阻挡、持有副本静止等待。普通
停止仍按原绝对播放轴排空已正式交付尾帧；路径只创建一次，credit最终2、借用/池/
绑定0。第二组每例两个旧公开调用被拒绝；旧native副本通过真实围栏退休，并检查
epoch变化，不凭空重放一个已经不可能存活的旧FIFO记录来凑“第三次拒绝”。原直接
记录模式的旧epoch回调负面测试保留，适用边界分别报告。

首次定向r3预期末帧在native暂停后被阻挡，8例最终断言失败。r4有界终态诊断证实
实际200副本/回调/退休、service STOP拒收2、native blocked0；work_media先poll native，
再处理STOP暂停，原预期不成立。只纠正测试分类，198正式/消费门槛、生产时序/策略、
缓存/r1/2ms/credit/时隙和历史FAIL完全保留。失败源码/二进制及日志在证据目录的
failed-stop-classification、focused640-r3/r4；最终冻结全量与完整重放才是本次结论。

两ABI新endpoint共16例模型，3200原生副本安全退休、3168正式=消费；独立旧观察器
核查source、周期和STOP尾帧/冷journal，再用Python独立生成128份sample CRC。每轮源
实际首末模型跨度990ms、源截止1s；不是物理运行时长、稳定性或E2E时延保证。完整
日志用同冻结二进制30000B重放12例/ABI，原全量16384B JUnit保留，不拼接截断输出。

本轮生产225输入与b2b一致；1376工具和两SDK构建复用上一节证据，未重新执行。
Controller/peer/SSAP交付、native_channel调度、TX/完成、父时钟/计数器/长度与MIC查询、
唤醒/控制退休仍是明确夹具。此host组合不执行原厂全RX ISR/真实MIC/原厂RV32指令，
不将先前RV32、host及旧硬件结果合并宣称为一轮真实空口全链路。

复现沿用tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]；定向命令见该目录
README.txt。原始目录host-native-service-rx-{640,1440}-20261118-r1保留源码/命令/JUnit/
模型ELF，独立审查在native-service-rx-software-20261118-r1/review.json、review.py及
delivery-source.json（完整前缀artifacts/ws63-audio/）。不访问USB/UART，不烧录/复位。

下一沿正常平台数据面继续真实绑定/时序和封装责任判别，不为当前单PDU组合删除
多PDU准入限制。E310 RX2仍23121309，无新增音频RF证据；唯一空口头责任、真正多PDU/
真实MIC/校准时延、旧UNKNOWN/UNCONFIRMED/迟到/补零、既定高格式低时延/AUTO、恢复/
普通SLE/第三方/长测及M0～M5保持未完成，goal ACTIVE。

### 2026-11-18 接续3a656224：BN1/BN2 producer单位边界与恢复硬件

原有双PDU准备/原子复制/收集窗口模型已经存在，不能重建另一套sender。实际timing
join仍只接BN1；当前缺少的是可用于BN2的原生producer快照。新增private
ws63_native_tx_producer，显式返回first_wire_pdu、new_pdus、group_ticks、producer_us/
observed_us和owner身份。first_wire_pdu是SED39bit PDU base，不是逻辑group/SDU或
post-increment descriptor base。后续必须与accepted group/PDU origins结合，禁止
直接除2当全局组号。该查询不分配、提交、推进计数、授予credit或修改wire。

复用现有producer读检查；旧current_group依旧BN1-only，输出语义不变。新查询仅
支持现有private BN1/BN2，复核env346/NSE==BN、env49/351、实际period、owner/父身份
和1.5组本地年龄；BN2要求偶数base和39bit范围。所有错误保持输出不变，禁止输出
别名native节点/状态/EM；最终submit仍重新做安全、资源、时间和目标核查。producer
旧成员名producer_events实际从env346读NSE，不是“组内事件数”。初始新增测试把
BN2也要求其为1导致FAIL，已按真实写入处纠正新helper的比较，旧BN1保持原值1。

复用test_native_tx_pair入口20，plain/secure/checked三例覆盖两stride、无producer、
旧BN1拒绝BN2、owner/context、陈旧period/NSE/FT/step、年龄/时钟倒退、39bit尾端/
odd base、暂停/父失效/关闭及无资源副作用。全量1260/1261 ASan/UBSan与两node的
BODY320安全SDK构建通过，静态栈审计保留；不是新硬件结果或已接通timed双片。
SDK尚不调用新BN2查询；当前body_extent和所有多片/重启/恢复guard保留。生产变更
只有native_tx.c/.h；源/命令/失败/SDK/hash和审查在native-producer-reference-software-
20261118-r1（artifacts/ws63-audio/）。原1376工具结果复用，未新执行Python全量。

根据用户最新要求，本小节点后停止增加组合模型，转入已冻结两板周期BODY320
硬件矩阵；新F=B布局与RF责任研究单独进行。执行条件、顺序/源时长/失败处理见
本轮readiness目录的matrix-plan.json，结果另记，不提前计为通过。

### 2026-11-18 f3e39276后：恢复真实两板标准BODY周期路径（四轮均保留FAIL）

本轮先复核HEAD/工作树、无活动构建/串口/OpenOCD及两板映射，冻结matrix-plan后执行
G301/T305、G305/T301、G301/T305、G305/T301，共四轮，不重试挑成功样本。全部用
同一对secure BODY320候选；1000ms是node1本地STOP触发配置，node2遵循对端STOP/
故障，不保证恰好运行1s。第一轮故障后先保存现场，coherent退休检查通过才显式
接续余下三轮；其观察选项改用已有full-window，不改设备配置或判据。实际观察窗口
分别4.780249/30.170475/30.047384/30.012302s，绝不是持续PCM源运行时长。

| 轮次/G板 | G源首末完成跨度us；提交/正式/消费 | T源首末完成跨度us；提交/正式/消费 | 直接失败证据 |
| --- | --- | --- | --- |
| 1/301 | 989207；100/0/0 | 1259293；125/94/94 | G93次Host准入晚；T5次派发晚 |
| 2/305 | 989180；100/0/0 | 1279467；128/87/87 | G99次准入晚；T13次派发晚 |
| 3/301 | 989473；100/0/0 | 1279968；129/21/21 | G99次准入晚；T79次派发晚 |
| 4/305 | 989994；100/12/12 | 1029667；104/100/100 | G88次准入晚、71次补零；T无补零 |

正式/消费来自实际endpoint已校验内容的回调/数字sink计数，不将原生内存快照读到
PCM当成应用成功。前三轮冷完整报告没有正常输出，使用退休时保留的endpoint快照；
第一轮T的bad/duplicate/zero及callback CRC槽未完整采集，不能补写为0。第二/三轮
T各4份、第四轮两端各4份正式SAMPLE CRC用独立Python uint16斜坡生成后核对，共16
份通过；是有界样本，不是逐帧导出。固件在每次正式回调与消费处仍执行内容校验。
第四轮两端bad/duplicate均0，正式RX周期和公开池总账一致，但不能代表交付率通过。

**纠正故障归因**：前三轮G是core/audio_core.c的receive_watchdog，在STREAMING且
持续1s无正式RX后设置TIMEOUT。event里operation=STOP不是STOP请求已接受的证据；
当轮STOP尚未提交/接受，不能写成正常STOP排空超时。T随后为peer close/fault。
第四轮两端fault0，正常STOP→RELEASE，T按原绝对播放轴排空4尾帧；G没有合格尾帧。
此轮STATS的TX/RX used均0、credit均2，native/channel的13项拥有资源字段也为0。
前三轮13项同样coherent为0、CPU恢复running，但没有完整冷公开credit报告，不能
将其替代全部公开池/Controller/堆的最终对账或安全恢复验收。未开放SDK周期再次
START/安全恢复guard，不以旧模型通过填作本轮重启成功。

四轮READY OPEN wire和非零plan map均相同；第四轮TXPD/SED实际安装/读回观察通过。
第二至四轮两方向首个TX/RX BODY323按accepted wire、显式wire PDU counter/身份与
逐字节内容配对，头000a00、业务320B；counter不是ticket、descriptor counter或全局
音频序号。不做counter减1修补。全部保留align4：B=0x72e4、P0=0x72e6、F=0x72e8、
D=0x72eb，native长度323，含4B MIC的TXPD长度327；这是实际内部长度，不冒充完整
PHY长度或实测MIC正确性。合法范围的BODY、安装后TXPD及脱敏SED保存在原始日志/
快照。第一轮没有同等级完整首包/CRC快照，不用后续轮次倒填证据。

当前总观察仍FAIL：前三轮缺完整冷报告；第四轮G的r1_matches_rx_target失败，两端
live-map观察器的retired_report_after_public_release仍缺证，首8事件配对完整门槛
未过。原configured_channel_pair_matches、所有原control-result和FAIL均保留，未删
门槛。G采样的准入晚272～1788us（另首轮含3033us），T采样的派发晚2304～2829us；
是相对于本地条件投影目标，不是校准物理r1误差界。需定位原生入队→Host处理/投影/
准入/派发各阶段等待，不先放宽2ms或移动r1。native错误/overflow另计；第一轮G
overflow13不等于这93次Host拒收，更不能将UNKNOWN命名为空口丢失。第四轮补零71
也没有本轮逐次波形关联，不能仅凭总数结案。

可复现证据（均在artifacts/ws63-audio/）：
- readiness-producer-body-20261118-r1/matrix-plan.json及matrix-resume-after-01.json；
- control-periodic-body-live-0{1..4}-g{301,305}-20261118-r1：原UART/campaign/观察FAIL；
- flash-periodic-body-live-0{1..4}-{23121301,23121305}-20261118-r1：8次烧录结果；
- archived/phases/complete-periodic-body-live-*及snapshot-periodic-body-*：有界现场；
- periodic-body-hardware-20261118-r1/review.py、review.json、input-sha256.json：94项
  原输入哈希、独立CRC/首包/地址/正式计数复核。运行python3该review.py，仓库根执行，
  不连接设备、不改原verdict；原故障快照保留原始无符号enum，审查按实际1B符号解码。

源码f3e39276e9b43246ff29d216f0cd2fa44127aed0；SDK node1 signed SHA256
53932ed33f7efb5318b24c681324b918f21308233114e0c112f2f8710560b3f4，node2
240133d99a16c992f20a0d3105136e0d48bb03908984d15e9c78907175f18b87。ELF、manifest、
原命令/栈审计见matrix-plan和同轮software证据。烧录元数据是安装历史，不是独立
整镜像readback；SDK构建/静态栈与此前1260/1261主机结果分别报告，本硬件节点未
重跑全量C/SDK。新现场工具的8项离线解析测试通过，不计成新增硬件通过。

本轮不改F=B布局、PCM、缓存60ms、r1、本地2ms、credit2或无线参数，不改验收器。
E310 RX2仍309，无音频RF证据；软件BODY唯一责任、链接态/类型字段生成者和是否
重复头仍未闭合，不宣称标准互通。下一优先处理实板暴露的Host准入/派发等待并补齐
退休观察，冻结新候选再按角色交替硬件复验；不追加无关组合模型长期代替实板。
F=B单变量另立对照，未实施。UNCONFIRMED、旧298/300/UNKNOWN、补零逐次归因、真实
MIC/校准E2E、周期重启/安全恢复、SLE/第三方/长测/高格式低时延/AUTO及M0～M5仍
未完成，goal ACTIVE。

### 2026-11-18 接续4f4bd841：BODY的有界Host入口准入候选（默认不变）

先复核无活动实验与原四轮FAIL。第四轮G首BODY的同板/同counter11记录：
RX envelope结束3212147us（payload已复制、FIFO发布之前），投影latest3213066us，
Host RX入口3213744us，task clock区间3214307..3214315us，准入3214464us。
复制观察结束时余919us，至Host入口1597us，入口已晚678us、准入晚1398us。
该区间含原生ISR尾部、队列、前置处理与IRQ/抢占，不当纯CPU或精确FIFO等待；
是条件投影而非物理r1。证明这一个样本不是BODY缺失，不证明所有迟到均由同一原因。
原始身份/时间与独立核查在periodic-body-hardware-20261118-r1/review.json。

复用现有ws63_service_channel_poll_rx_entry，不新建队列/任务/接收处理者：在Host
入口、SSAP/LLCP/属性bulk之前，最多借用一个原生FIFO记录；仍经receive_admission、
radio/owner/security/generation、STOP/public state等原检查，随后走正常标准拆头/
周期准入，普通完整poll照常执行。既有worker和C源不改，只开放明确的BODY构建契约。
--pcm-body-periodic额外显式--pcm-rx-entry选择manifest pcm_rx_entry_version=2；不带
保持0，旧high-SDU入口仍version1及原依赖。禁止混用旧trace/restart/高格式旁路。
RX_ENTRY_SCOPE仍schema1（结构未变）；版本2指构建准入范围，不是新线上报文。
观察器要求两端同版本、实际退休入口计数/无错/无饱和、BODY/周期声明，缺记录失败。
不删除原r1匹配/准入/派发、map、正式回调或消费检查，不把入口调用数当SDU数。

在原actual-native-FIFO/service测试入口加entry参数，plain/secure两角色四例：真实
RXPD释放即销毁源，入口完成copy借用/标准准入，bulk故意越过同一原目标100us后仍
任务交付；父update pending及STOP已排队时入口不取数据，正常STOP竞态/退休/重启/
RELEASE总账不变。是时钟/Controller夹具，不是SDK重启/实板调度证明。首个Python
fixture误重复BODY声明导致独立门禁FAIL；保留失败输入/日志，仅纠正测试重复声明。

640B存储ABI全量1264 ASan/UBSan通过；1388工具测试通过；两端secure SDK构建、
实际三条入口调用链与静态栈审计完成。1440 ABI未本轮重跑；当前候选仍320B/10ms，
SDK周期restart/recovery guard不开放。源/命令/SDK/sign/ELF/hash/主机JUnit/门禁见
body-entry-software-20261118-r1与build-body-entry-secure-node{1,2}-20261118-r1，
完整前缀artifacts/ws63-audio/。软件通过不声称Host迟到已修好。

下一冻结两端候选，与f3原版在两个G/T映射做预声明ABBA重复硬件对照；都用同布局
F=B+4/D=F+3、原业务/无线/60ms/r1/2ms/credit。每轮先确认资源安全退休再下一轮，
保留全部FAIL，报告真实源首末跨度。若出现新故障或资源未静止即停下取证，不自动
重启或清零。此处不替代后续实板记录，不增加RF/互通或M0～M5完成结论。

### 2026-11-18 ef76a9ec硬件接续：ABBA首轮在媒体前STALЕ，保留现场

冻结8轮ABBA ABBA（A原版f3、B入口版ef76，两种G/T映射各重复），没有以软件结果
替代硬件。第1轮A/G301/T305已实际烧录两端、复位采集30.203586s，未READY，两个
source generated/submitted/正式/消费均0；B及第2～8轮未执行，不计成A/B效果比较。
原control-result继续FAIL，configured_channel_pair_matches=null，不倒填plan/live图。
计划/命令/阶段在readiness-body-entry-ab-20261118-r1；原UART在control-body-entry-
ab-01-a-g301-20261118-r1，原烧录和有界snapshot保持完整（artifacts/ws63-audio）。

直接证据：T的CHANNEL_BUILD_RETIRED为native_status=-1、admission=-7、installed1、
scheduled0、retained_at_return0、crypto_consumed1。-7是AUDIO_E_STALE，不是RESOURCE、
TIMEOUT或原厂分配失败。任务上下文故障停驻后，用原实际ELF DWARF读保留标量，
publication checks1、published0、stage2 REFERENCE、reason4 MAPPING：

| 阶段 | parent reference | 投影coarse | fine_us |
| --- | --- | --- | --- |
| 构造前precheck成功 | 130 | 52667 | 99 |
| 最终发布guard拒绝 | 131 | 52667 | 98 |

同一协商instant的本地投影fine差1us，现有reference_check精确等值检查拒绝。
此差值不是已校准晶振漂移或标准容差证明。失败尚未执行first-map/clock/bind/
真正scheduler；不能推成运行中map不一致、PCM头错误或Host RX准入失败。G已经
installed/scheduled后因T/父连接关闭退回，native_retired1；没有成功建链/正式媒体。

安全与缺证：两端END、RETIRED_REPORT_CAPTURE、REARM_RETIRED state=parked及
FAULT_ENDPOINT_PARKED均存在，公开池0/credit2；Child crypto退休等原行独立保留。
原自动脚本只接受正常REPORT_CAPTURE标签而停下，不能将此误写为“无任何退休报告”。
随后经停驻状态下的coherent读，G13项quiet=true，T除channel_closing=1之外其余
12项均0，CPU两端恢复running；T quiet=false原结果保留。closing是尚存的控制状态，
不擅自清零，也不把媒体字段/日志局部对账冒充全部Controller/堆/未来引用证明。
按矩阵stop-on-new-failure规则停止，未接着复位、烧录或自动重试同一轮。

当前守卫正确阻止歧义安装，并保留已消耗的key/IV命名空间。不能因只差1us就删除
等值复核、扩大相位容差或用同一已消耗身份重试。下一整改入口明确为
ws63_native_iob_start.c:reference_check/native_start_admit与
ws63_native_iob_config.c:init_sed/create_es_task之间的事务顺序：
构造前参考130通过，但init_sed已安装crypto，create_es最终guard才见131。
优先核查能否将crypto消耗放到所有纯发布前复核成功之后，在同一原生责任层完成
实际安装/readback/安全复核；失败必须仍原生解卷，不丢失crypto/资源所有权。
这只是下一实现方向，尚未修改该顺序或宣称竞态已修复。保留相同wire instant、
first-map完整预留、父身份/角色、时间/安全epoch/资源和所有最终检查。

独立复现python3 artifacts/ws63-audio/body-entry-hardware-20261118-r1/review.py，
只读核对32项原输入SHA、实际enum/源码分支和保留publication标量；review.json保存
原始行、签名/角色身份、0源帧、未执行7轮与quiet=false。新增diagnostic-driver.py
只是本次固定标量读取脚本，原GDB布局/原OpenOCD/TCL和调用参数均在snapshot目录。
不读取密钥/跟随指针/调用固件，故障停驻后短暂停/cache-sync/copy/resume，不清状态。
RF仍309，F=B新布局、标准唯一头、周期重启/安全恢复、RX入口实板优化、连续PCM/
高格式低时延/AUTO/SLE/第三方/长测与M0～M5继续未完成，goal ACTIVE。

### 2026-11-18 接续90f906e2：纯发布检查先于child crypto消耗

依据上一节实板1us投影变化，修复唯一原生适配层的构造顺序；不放宽reference_check
或改协商instant/anchor/map/时隙/缓存/r1/2ms/credit。init_sed继续原厂初始化和PHY/
几何覆盖，延后child key/IV安装。create_es_task只对当前Host、pending构造、同一个
binding、未消耗crypto且有follow-parent/guard的实例允许“待加密的明文SED几何”
检查；其他实例和运行态仍用完整安全谓词。纯guard成功后，在原有IRQ排除区间内
安装key/IV/enable、立即记录部分crypto所有权、做crypto_live及完整几何/保护读回，
再调用原厂scheduler；原成功发布后的guard和失败保留/退休路径继续存在。

```text
原厂init → init_sed几何（未消耗身份）
 → create_es: 纯parent/reference/map/time/lead/bind检查
 → child crypto安装＋部分所有权登记＋安全与完整SED检查
 → 原厂调度 → 原有发布后检查
```

预发布STALE/BUSY且原厂env/LM解卷完成、crypto_consumed0时，现有native_channel
流程可用原wire/原期限重新取父状态并构造；没有新增“已消耗身份可重试”规则。
密钥部分写入、enable失败、实际发布失败或发布后异常仍按真实所有权保留/回收，
不能因发送失败复用命名空间。重复init/live计数器防护、正常STOP/RELEASE不变。
installed标记仍有“几何已装”含义，必须另读crypto_consumed/安全检查，不能单独作
加密成功证明。未新增PCM缓存、任务或全局临时工作区。

重核原库017a773c…f6ddc7f及缓存完整evt_task_gle_iob对象一致：原create在+0xb2
调用init（其中init+0xe8调用init_sed，随后tail init_reg），create+0xba..d4只设置
环境/回调字段，+0xdc才create_es。init_reg仅操作0x490014f0/0x49001508，所查间隔
没有SED/MIC长度读取。原create+0xe8..fa失败解卷移除env/free/unregister，LM随后
删除FSM。静态顺序证据不等于运行了全部原厂指令；命令/对象/hash在
crypto-publication-software-20261118-r1/constructor-reference.json。

实际C安全构造模型每次32场景/两角色：增加预guard TIMEOUT/CANCELLED，原STALE/
BUSY现在断言crypto写0/未消耗，完整解卷后同claimed epoch/ID各一次正常安装；
调度处仍断言三个真实适配setter已完成。部分enable失败/发布后失败、重复init/
原生env与LM分别退休/旧身份拒绝等原检查保留。Controller、clock和原native创建/
调度仍是夹具，不将其拼成完整真实原厂执行或空口安全证明。

1264/1265 ASan/UBSan与1390工具测试通过，A/B各两端共4 SDK构建/静态栈审计完成。
A保留Host原顺序、B显式入口；两者均为本次crypto顺序修复，不能再用未修f3当本轮
A而混淆变量。旧f3/ef76镜像、首轮FAIL及剩余7轮未执行均保留。本轮private link
审计显式publication_version1、旧0仍可重放；新模式检查11项指令边/安装至原调度
可达路径，并排除init_sed提前安装，不声称证明间接guard的全路径支配。首次负面
测试发现沿用字符串边会把.word当调用，FAIL保留；新模式改用既有指令/site解析，
未改变旧模式或放宽硬件验收。metadata native_crypto_publication_version及配对
版本一致性固定于构建；不是广播能力或线上字段。

两板故障停驻后的额外只读预检按实际media_quiescent谓词及native config/schedule
租约取值：owner/bound/working/native/borrower/periodic/crypto/pending/lease均0，
只保留T closing1及原quiet=false；原父/Host退休日志另存，不清故障。该局部资源
证据支持既有授权下的新诊断复位，不作为全Controller/堆/未来引用或安全恢复通过。
见readiness-crypto-publication-ab-20261118-r1/preflight.json。接续同一ABBA问题，
冻结两端均修复crypto的新A/B矩阵，原未执行计划留档，不倒填已完成。

源码/完整主机source/JUnit/失败/1390日志/4SDK命令、签名/ELF和静态证据汇总在
crypto-publication-software-20261118-r1（artifacts/ws63-audio/）。此节仅软件与构建，
实板结果随后另记。RX入口效果、真实发布竞态重现/安全恢复、唯一空口封装、F=B、
校准时延/高格式低时延/AUTO/SLE/第三方/长测与M0～M5仍未完成，goal ACTIVE。

### 2026-11-18 813b0fa4实板：共同crypto修复后的8轮ABBA完成，未通过PCM验收

接续上一矩阵被新故障停止的同一问题，A/B均包含本次crypto发布顺序修复，仅B
打开现有Host入口RX。固定ABBA ABBA、两G/T映射各重复，不改BODY/PHY/缓存/r1/
2ms/credit，也没有因中途结果更改轮数或挑样本。16次应用烧录与8次正式采集均
执行，全部进入正常协商/安装及媒体。原configured_channel_pair_matches八轮均
true；控制/周期综合观察仍八轮FAIL，所有原control-result未改。

| 轮 | 策略 | G板/T板 | G正式=消费 | T正式=消费 | G准入晚/T派发晚 |
| --- | --- | --- | --- | --- | --- |
| 1 | A | 301/305 | 0 | 98 | 96/2 |
| 2 | B | 301/305 | 7 | 48 | 92/52 |
| 3 | B | 305/301 | 6 | 99 | 94/1 |
| 4 | A | 305/301 | 20 | 82 | 77/16 |
| 5 | A | 301/305 | 0 | 98 | 98/2 |
| 6 | B | 301/305 | 6 | 85 | 93/15 |
| 7 | B | 305/301 | 3 | 82 | 90/15 |
| 8 | A | 305/301 | 0 | 87 | 99/13 |

这些是有限完整会话计数，不是稳态交付率。每轮node1提交100，node2提交100～129；
实际源首末完成跨度988835～1279673us，1000ms仍是node1 STOP触发，30s仅观察窗口。
node2随peer STOP/fault而结束。A第1/5/8轮仍为G无正式RX的STREAMING watchdog、T
随父关闭；B四轮与A第4轮正常STOP/RELEASE，合计18个已正式交付尾帧按原轴DRAIN。
没有SDK周期再次START/安全恢复硬件通过；板号与G/T交换也不等于已解耦验证全部
应用client/server角色组合。721次内容有效正式回调=721次实际数字消费；补零、
取消/拒绝和原生缺口分别保留，不能将其差额整体命名为空口丢包。

16个方向的首TX/RX BODY323按同一OPEN wire和显式wire PDU counter逐字节一致，
独立生成首320B PCM模式也一致。实际B/P0/F/D仍0x72e4/0x72e6/0x72e8/0x72eb，
TXPD最终指针F、长度327含MIC4，几何/容量保护不变。51份有界正式回调CRC独立
校验一致（第7轮G仅3次正式交付，不能凑4个sample）；所有方向bad/duplicate0。
不从这些结果推出唯一空口头、实际MIC检测能力或第三方标准互通。

资源分阶段记录：故障初刻FAULT_POOLS仍有1～2个TX、credit0～1、native done等
在途项，原数据完整保留；随后REARM_POOLS在重置core之前核对公开/native used0、
credit2及描述符/buffer/queued/inflight/completed0，REARM_RETIRED另报parked。
正常轮用原STATS/ledger，最后所有16次coherent拥有字段13项0、CPU running。
这证明所记录的退休/额度，不证明RF成功、全部Controller未来引用或自动安全恢复。
TX_UNCONFIRMED不改义；没有把初刻有占用改写为“始终资源0”。可见正常冷报告的
8KiB Host峰值最高4468B、overflow0，未覆盖的故障阶段仍缺完整冷栈水位报告；有限
实测值不作为全部路径栈上界，7KiB工程门槛未因此升级为安全证明。

本次8轮未再出现先前的“参考变化且身份已消耗、调度0”失败，但未强制复现同一个
1us物理时序，不能仅因8次成功建链宣称竞态所有边界已硬件证明。矩阵结束且资源
静止后，对最后A固件两板各读回init_sed/create_es_task/crypto_install三个不可变
函数，共各1316B，与实际ELF逐字节/哈希一致并恢复running。这增强已安装代码
身份；不是全镜像readback、B全部轮次代码读回或证明所有分支已执行。原观察器的
installed_image_proven/full_acceptance保持false。

入口B未证明稳定收益，不提升为默认：A的G计数0/20/0/0，B为7/6/6/3，T也波动。
新直接线索来自第2轮G同板时间：RX counter11的payload已复制/envelope结束
3321991us，本地source index1/ticket2、Host post191的整个回调3319377..3322888us
尚未返回，退出后才在3323210us进入RX；条件target latest3322951us。源标记Host
回调余897us，加下一次入口322us，已经跨过剩余960us预算。它是不同方向帧在
同一Host所有者内的重叠，不是将本地TX与对端同帧误关联，也不是纯生成CPU耗时。
B的四个G首包都有此类有界重叠（余832～1306us）；另一端也有一例。该样本支持
继续核查当前回调的source/flush/时钟/安全检查和再次等待，不支持将所有迟到归因
单一阶段。下一复用既有观测/优化和有界工作入口，针对实际占用安排单变量硬件
验证；不单纯移动r1、放宽2ms或增加队列/credit。

证据入口（artifacts/ws63-audio/）：readiness-crypto-publication-ab-20261118-r1
含冻结计划/每轮命令/退出/原preflight；control-crypto-publication-ab-0{1..8}-*含
原UART/观察FAIL；flash-crypto-publication-ab-*及snapshot-crypto-publication-ab-*
保留16次烧录与现场。独立复现python3 crypto-publication-hardware-20261118-r1/
review.py（从仓库根补齐上述完整前缀），核查170项原输入，review.json含逐方向
原计数、原因、CRC、布局、占用重叠、资源与栈记录。代码读回另在crypto-publication-
code-readback-20261118-r1/，其原TCL/ELF符号/expected/actual/hash与过程完整保留。
源码813b0fa4d94ce483e0d5c28e71bb842e0444d6e8；四固件sign/ELF/manifest完整SHA
在matrix-plan.json和crypto-publication-software-20261118-r1/review.json。

旧pre-media失败、此前四轮FAIL和298/300等历史不改。RF仍309；F=B未做，完整线上
封装责任/分片多PDU、加密负面与恢复、普通SLE、校准E2E、既定高格式低时延/AUTO/
长测及M0～M5全部继续按原门槛推进，未完成，goal ACTIVE。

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

### 2026-11-18 514b627d 后四轮首次拒绝实板复验完成

预声明G301/G305/G305/G301，均BODY320/10ms、secure/fresh-pair、cache0/entry0、
publication1，F=B+4及原60ms/r1/2ms/credit2/PHY保持；8次授权应用烧录/nRESET通过。
本轮不是修改缓存/门槛后跑模型，实际四轮全窗口30s采集、完整真实native媒体及
故障退休，所有原control-result=FAIL/periodic_chain_observed=false保留。

| 轮 | G/T | G正式=消费 | T正式=消费 | G准入迟拒 | T迟派发 |
|---|---|---:|---:|---:|---:|
|1|301/305|0|68|101|32|
|2|305/301|0|95|98|5|
|3|305/301|0|97|97|3|
|4|301/305|0|96|98|4|

合计356正式=356实际有效消费，内容bad/duplicate0；16个有界正式回调CRC独立重算
一致。8方向首TX/RX BODY按真实wire counter/OPEN身份/载荷hash一致、安装TXPD及
B/P0/F/容量几何正确；G仍正式0，明确说明native快照不等于上层成功。没有把这些
计数当稳态交付率、空口成功或完整标准互通。

四轮T首次child live均ISR、first=-10/reason20/origin10：直接拒绝来自
ws63_native_llcp_parent_alive()==false；不是本函数读取MIC状态得出的错误。该函数
还包含binding代次、dead/closing/fault、原生env/LM/type/role一致性，是本机父身份
存活的复合谓词；当前记录未拆出其内部哪一项，不能把origin10说成独立证明物理断链、
无线干扰或G watchdog跨端因果。先前无记录的ACCA第5轮仍保留未确定，不倒填解释。
四轮G first=-9/reason20/origin1，与本地取消入口一致；OTHER origin不细分所有调用者。
安全返回值/擦除/代次围栏未改，未将-10统一改成取消或放过。

同板时刻独立核查：T最后实际生成分别早于首次拒绝4716/4661/4919/4869us；
source_closed标记晚于首次拒绝约1.424..1.425s，是迟到的关闭观察，不能推断这段
期间仍在持续产帧。源first→last实际跨度G989837/989442/989090/990080us，
T1299078/1269078/1258896/1268648us；30s仅观察，1000ms仍为node1本地触发。
不跨板直接相减，不声明E2E/物理r1/30ms或100ms通过。

所有8个endpoint均故障路径：G-8无正式RX watchdog，T-3上层状态退出；新记录中的
T-10为底层一次live拒绝，二者不是同一层结果。所有REPORT/park完成后才调试快照，
8份最终owned字段0、CPU恢复运行，REARM_POOLS public/native/queued/inflight/done/
TXPD/buffer0、credit2。初始FAULT_POOLS在途占用另留；不强清、不强制free，不将
最终池0等同于首次故障即无资源或完整Controller/future-reference证明。
本轮没有正常STOP/再次START/安全恢复通过；前两ON轮9个正常DRAIN尾帧另账不混入。

当前安装514b627d Q：G301=node1/T305=node2，两端park，最后快照后未继续复位。
签名SHA256 node1 f4112113db9de37fb3101443848e7ddc581cf22de84522c8751be4edd2854ec9；
node2 4e2897fb9bb6f32478c2a33848bdd8eecb13d0aff13378517b4af26c1c634889。
命令/固件/哈希readiness-crypto-first-failure-20261118-r1/matrix-plan.json及逐轮JSON；
原UART/control-result、flash-crypto-first-failure-*、snapshot-crypto-first-failure-*保留。
独立复现python3 artifacts/ws63-audio/crypto-first-failure-hardware-20261118-r1/review.py，
76输入SHA在input-sha256.json；first-boundary-time-review.json保留上述同板原时刻。

本里程碑的具体缺口已有有界硬件记录，不以新安全未知无限停止后续协议工作。
下一仍优先处理真实Host等待：复用既有SOURCE_JOB/POST_PHASES边界，在BODY路径定位
source-marked整个Host post中的prefix/生成/提交/同步flush/后续排队；先测实路径，
不能把旧3ms声明或有限最大值当WCET，更不移动r1/2ms/扩大缓存/credit取得通过。
F=B单变量布局仍未做，align4/EM源重叠/原地址恢复保护保持。RF仍309，唯一线上
封装/第三方、SDK周期restart/安全恢复、UNCONFIRMED/UNKNOWN/补零归因、SLE、
校准时延、高格式低时延/AUTO及长测/M0～M5继续未完成，goal ACTIVE。

## 2026-11-18 接续25e5a808：BODY分项计时复用与退休快照

四轮G正式0、T356的失败仍保留。现为BODY320开放显式--pcm-post-phases，自动要求
既有R1/source jobs；默认OFF。复用原4个source post及相同四次额外TCXO读取、首4
失败元数据，不增加PCM池/credit/任务，不改调度、r1/2ms/60ms/PHY/F=B+4。所有
223生产C/H与514一致，只改变构建组合和正式取证工具。原高SDU实现及历史结果不改。

故障出口没有完整SOURCE_POST打印，不能把缺失行假造为正常UART。periodic_native_
snapshot新增按实际manifest选择250个字段（旧152/入口157不变），仅为已静止板在
已有halt/cache-sync/AP1只读/resume过程中复制source_jobs.stats及sample[0..3]的
显式标量、标记与channel owner；不追指针、不读key/IV、不写应用RAM/调用函数。
地址/尺寸仍严格SRAM白名单；实际两ELF的全部250个DWARF地址/尺寸已验证。

source_phase_observation单独JSON核查owner/epoch、marked0、completed=marks、计数
分区、时钟/溢出及phase_mask7、有序边界；不完整保持complete=false。当前非source
Host post running不使已返回首4样本失效，marked或未完成则不接受。七个相邻区间之
和严格等于该post的Host墙钟。不会生成冒充UART的行，不把快照当正式PCM成功。
可将同板真实首RX复制时间定位到某个明确post的prefix/生成/提交/flush/尾部，不能
称本地TX index就是对端RX SDU，不能把含IRQ/抢占/探针的区间当CPU或未来WCET。

1399工具/56聚焦通过；复用当前实际C的source job、POST_PHASES relay及work/deadline
R1四个ASan+UBSan模型通过，不为未改C重复建立全量构建。首轮直接ctest误漏canonical
ASAN_OPTIONS=detect_leaks=0，5个LSan/ptrace环境失败保留；按test_host相同环境运行
四个原二进制通过。上一514的1265/1266完整结果仍是此前验证，不写成本次重跑。
两SDK及7项实际ELF POST边界审计/静态栈通过；OPEN选定2896B，SRAM输入125957B，
相对观测OFF增加2584B，均为有界R1/source元数据，非PCM池/总RAM或栈峰值。

软件证据body-post-phase-software-20261118-r1/review.json及sdk-nodeN-command.json，
GDB布局与初次环境失败另留。下一冻结4轮G301/G305/G305/G301，源1000ms/观察30s，
cache0/entry0/publication1/child failure1不变，仅增加此观测。安全退休/已知父失效
围栏沿用，观测缺失也不能计通过；所有原PCM/时延/安全/恢复/长测门槛不放宽。

## 2026-11-18 990b4957四轮BODY实板：分离准入与迟派发，末轮闭合现有时间记录

固定G301/G305/G305/G301四轮全部执行，仍为320B/10ms/60ms、原r1/2ms/credit/
PHY/F=B+4，cache0/entry0。新增只有原POST_PHASES/R1元数据，所有223生产C/H不改。
8次应用烧录/复位、8份250字段原快照保留；四轮original pass/periodic_chain均
FAIL/false，configured_channel_pair_matches均true。16份有界正式callback CRC重算
一致、8方向首BODY及TXPD几何一致，不能以G的native快照代替其正式交付0。

| 轮 | G/T | G正式=消费 | T正式=消费 | G push late | T dispatch late | G max flush us | T max flush us |
|---|---|---:|---:|---:|---:|---:|---:|
|1|301/305|0|88|100|12|2747|1924|
|2|305/301|0|66|99|34|2603|2308|
|3|305/301|0|64|100|36|2619|1918|
|4|301/305|0|86|99|13|2605|1876|

合计304正式=304有效数字消费，bad/duplicate0，补零34/57/57/35独立保留；末轮
T另1次push late，不和dispatch late混为一个包数。8个source phase observation
均完整：4个first post有序、同owner、phase_mask7、计数分区/时钟无错。正常每帧
4次额外时钟和首4失败快照可能影响墙钟，不能用这4轮较旧计数变化声称质量改善。

源first→last实际G989650/989721/989823/989610us，T1289842/1289971/1289424/
1280554us；1000ms是本地触发，30s仅观察，不是持续源时长。观察到generation最大
G79/453/81/444us、T73/73/75/76us，submit最大98/457/102/96及108/107/905/103us。
这些含IRQ/抢占，不能当CPU；各项最大来自不同帧，不相加。Host作业最大4082..
4922us，旧source_work3000声明仍未获可靠上界支持，不把有限最大值喂planner当WCET。

矩阵全终止且两板park后，工具e6f8e1da仅追加同末轮264字段只读捕获，无烧录/复位，
与原250共同标量完全一致。它核对两份RX记录的counter/generation/epoch/handle/
event/length/index及原始status稳定，未把RX epoch拿去与native ISO epoch比较。
另一次固定57标量只读命令读取channel既有tx_startup[0..3]，按本地parent/stream/
ticket与四个source post逐个唯一关联；命令/ELF地址/TCL/原日志均保留，不新增通用
读取或监督框架，不跟指针/读密钥/调用固件。

末轮G301可核查同板样本（固定BN1/NSE1，RX counter/group11；反向本机TX另为ticket2、
下一target12，不能说它们是同一音频帧）：
- Host post191进入3329352，生成3330519..3330592，公开submit3330596..3330689us。
- flush3330785..3332966us；原生TX copy_begin3331469、QUEUED接受上界3331605us。
  flush前段684、native接受包围136、接受后至flush返回1361us，总和严格2181us。
- RX复制观察3332008..3332088us，位于同post的flush；它先于本地投影目标3332870
  结束782us。该post返回3332984us，已超过目标114us；准入决定3335358us，晚2488us。
- 复制观察结束→决定3270us仍含ISR尾部/入队/桥接/Host处理，并非已证完整FIFO驻留
  或某个函数纯CPU。数据确已复制，不能把本例准入丢弃称空口未收到。准入还晚于
  目标+2ms达488us，简单把push门改到+2ms也救不回这个样本。

同末轮T305首RX counter/group11复制6591366..6591447us，嵌入post498的control
prefix（Host6590204..6593182us），本地目标6595455；复制结束早于目标4008us，
该source post也在目标前2273us返回。该帧已准入而周期派发于6598211us输出LOST，
晚目标2756us（超本地2ms756us），与G的准入拒绝分开。原始目标为条件投影latest，
非物理精确r1/零漂移误差界，以上不作跨板减法或E2E/30ms/100ms证明。前三轮
没有额外first RX时间，不倒填此末轮数据为其逐帧原因。

全部8个endpoint走故障路径，G-8、T-10/-3/-3/-3；首次child crypto拒绝均留同版
边界记录。每轮实际退休后owned字段0/CPU运行，REARM_POOLS各public/native/
TXPD/buffer/queued/inflight/done0、credit2，初始故障占用另留。本轮没有正常
STOP/再次START/自动安全恢复通过，TX UNCONFIRMED与资源退休分层保持。
当前R G301=node1/T305=node2，末次只读后均恢复running、endpoint parked。

固件源码990b4957：signed node1 7f166a433c686bd0713f1ffdfe5dafdd6680054ce97bc75ad7728ad3e5ca05ab，
node2 a67f38ae5484f25a8f640d26cd8a9a6d1420d32f1feb54a57c4c47b31ee0f4a4。取证工具
revision2为e6f8e1da；软件1399后增为1400工具/13快照单测，两SDK复用未重构。
全部原记录在readiness-body-post-phase-20261118-r1及control/flash/snapshot同名目录。
独立复现python3 artifacts/ws63-audio/body-post-phase-hardware-20261118-r1/review.py；
91输入SHA、same-board-stage-budget.json、57字段一次性GDB/TCL/命令都在同目录。
末轮重复读取不产生新的源帧/验收轮数，两个结构化时间输出不是伪造UART。

下一实现优先级已由样本区分：让既有FIFO准入和已缓存周期帧的到期派发进入明确
有界Host任务服务点；处理source post在native已接受之后仍占有pending callback的
阶段顺序。保留同一所有者、STOP/父map/安全/资源与生效前复核，不能提前清pending
引入重入、在ISR跑应用或机械移动r1。旧RX-entry只提前native取出、不解决held派发；
旧TX-only在1440B+late模式有对照且T迟派发增加，不能盲重复当通用修复。后续采用
当前标准BODY数据/期限验证必要的调度组合及正常更新，避免再添加泛化观测或将旧
微优化无收益试验重新算进展。高格式低时延/AUTO/实际0x25/26、RF唯一封装/F=B/
第三方、UNKNOWN/补零逐帧归因、恢复/SLE/长测/M0～M5仍未完成，goal ACTIVE。

## 2026-11-18 同一 Host 正式接收服务候选

承接59bbce1799已证明的两种本机等待，完成默认OFF `--pcm-body-task-service`：同一
owner入口和TX核心返回后串联budget1原生FIFO、既有held周期交付、公开RX-only任务
回调；完整控制/TX/sink仍保留。旧桥接urgent dispatcher仅本模式关闭。STOP/父图/
安全/期限/资源检查不删；无新PCM队列/credit、无逐帧日志、无ISR应用逻辑。

封装布局仍为P₀=B+2、F=B+4、D=F+3；BODY3+PCM320，native323/安全TXPD327，原
align4、块容量/MIC、EM源重叠拒绝和退休恢复P₀全部保留。本次不向P₀−2写未知头，
没有改到F=B或B方案，也没有增加链接态身份或宣称Controller唯一生成者已闭合。
周期SDU/重组/交付沿用原线上BODY，不拿旁路日志作收到证明。E310仍309，RF唯一
封装/第三方互通未知；不能将软件组合或两板数据一致当标准空口互通通过。

1273/1274主机、1403工具、两SDK/实际ELF11项服务边检查通过；两signed和证据/
内存及失败夹具记录见post-phase-budget.md“BODY同一Host”节。下一固定八轮两板
对照，原R/990失败、SOURCE spans、G正式0、TX UNCONFIRMED与各缺口分账保留。
M0～M5、高格式低时延/AUTO、正常SDK重启、安全恢复/SLE/长测继续未完成。

## 93ae4384 八轮两板硬件结果：周期BODY入口已执行，交付仍未过

完成A301/B301/B305/A305/B301/A301/A305/B305，16次烧录/复位，实际源首末
约0.988770..1.280459s，各30s观察。B四轮G正式=消费7/2/11/9、T99/93/95/95，
均正常STOP/RELEASE；A四轮G0、T89/77/66/61，均故障退出。全部原FAIL保留，
不能把411个B正式回调或16方向原生BODY匹配说成双向稳定传通。46份独立callback
CRC与16份实际TXPD/首BODY逐字节核对通过，但RF唯一封装/跨芯片互通仍未验证。

F=B+4/D=F+3保持，未写P₀−2、未试F=B。16末态owned资源0/credit2/CPU恢复；B
安全退休账完整、TX仍UNCONFIRMED。正常STOP尾部19个eligible全部消费、无本次
B尾帧取消，但没有再次START/STOP中间关联独立读回，不宣称SDK重启通过。
B首事件identity/live map一致，完整first8/transition判据仍UNKNOWN，原门槛未改。

四个B G首失败组的RX复制已早于条件target830/989/978/895µs，而Host准入晚
397/140/1246/523µs；明确为这些已复制帧的本机准入拒绝，非其余UNKNOWN/RF解释。
B Host job有限最大4.948..6.630ms，旧3ms声明不可当可靠预算。candidate默认OFF。
详post-phase-budget“93ae4384八轮”及body-task-service-hardware-20261118-r1；
154原始输入哈希、独立review/compare脚本可离线重现。当前B G305/T301均RELEASE，
无实验进程运行。M0～M5/高格式低时延/AUTO/安全恢复/SLE/长测继续未完成。

补充：B全部8份map UNKNOWN唯一失败项为retired_report_after_public_release。已有
journal2记录独立核对到public gen3 RELEASE实际发生早于REPORT_CAPTURE、UART
EVENT延后，native/stream gen1保持区分；release-order-review.json有精确时刻。
需版本受控补齐BODY延迟日志的退休契约，旧v2/原FAIL不改，不能据此宣告map/PCM
通过。这个具体缺口与362个G准入迟拒分开，详post-phase-budget。

2026-11-18 接续9b76c879：BODY退休发布契约显式v4，绑定journal2中原RELEASE
发生时刻/公开代次，保留原v2行序失败和v3 restart语义。单会话0..5完成操作、
完整无溢出journal、parent/session/退休/捕获/冷输出一致性均必须核对；不改变
线上封装、PCM/地址/安全/时限。1406工具、8实际端点模型及两SDK通过，尚未新
硬件；详post-phase-budget及body-report4-software-20261118-r1。下一固定四轮
角色交换验证v4真实输出，G准入迟到和全目标仍未解决，不改原PCM FAIL。

2026-11-18 42c8b20b v4实板固定4轮完成，G301/G305/G305/G301：完整退休契约、
首/前8事件live map和每板1次父map切换关联/无跨界检查均通过，原v2 FAIL保留。
但G正式=消费10/4/24/6、T100/99/100/98，351准入迟拒+3迟派发，四轮PCM原
FAIL。441有效数字消费/32独立callback CRC/8方向首BODY/TXPD核对，不代表RF
唯一封装/跨芯片互通或99.9%。布局仍F=B+4/D=F+3，未试F=B或写P₀−2。
8末态资源0/credit2/CPU运行，20 STOP尾帧排空，未再次START；TX811仍UNCONFIRMED。
首次驱动143中断发生在301刷写未完成/无PCM，保留原件并确认进程终止与305静止
后仅补烧301。9次尝试/8成功metadata，非9次成功。详post-phase-budget及
body-report4-hardware-20261118-r1/seal.py（96输入SHA）。当前v4 G301/T305已
RELEASE，无实验进程。G准入、RF/恢复/SLE/高目标/AUTO/长测/M0～M5继续未完。

## 2026-11-19 F=B 前置区候选：软件冻结与两板就绪（goal ACTIVE）

接续97903d53，不重新建立封装器。默认OFF `--pcm-tx-block-start` 仅允许既有
secure/fresh/BODY-periodic/task-service/post-phase/TX-RX-envelope隔离配置。应用仍
提交320B PCM；原标准BODY codec生成3B头，不额外添加未知链接态身份或类型索引。

```text
同一独占GLE块：B ........................................ B+stride
原分配器节点：P₀=B+2（RAM节点/链表元数据在另一RAM，不在EM前两字节）
A原布局：F=B+4 → [B0 B1 SDU PCM320 MIC4预算]，D=F+3
B候选：  F=B   → [B0 B1 SDU PCM320 MIC4预算]，D=B+3
回收：底层不再引用/Host取完成 → 恢复节点地址P₀ → 原厂free返回
```

B复用原来B..B+1及后续独占空间；P₀恰落在B2，并不是新增的链接态身份。
F始终4字节对齐；N=320、BODY/native=323、加密TXPD=327、CRC/完整PHY模型
各自分账，包内容/分段身份/接收重组不变。硬件是否另外生成/剥离链接字段未知。
ACB/IMB回退填头与IOB直接节点地址、参考Hi3322/3372按H回退的差异沿用前文
实证，不复制其私有偏移。唯一空口封装者/第三方兼容仍未闭合，E310仍接309。

实现为既有native_tx owner内的地址策略：核对原ROM块关系P₀=B+2、两块完整
范围/4字节stride、互不重叠、与全部保留TXPD/SED不交叠，再将自己节点指向B。
MIC容量取同一整块，保持EM源重叠拒绝、失败回滚/旧地址恢复、INFLIGHT不早退、
真实退休/credit语义。无新发送入口/PCM池/credit；默认F=B+4完全保留。
新增24B第一会话退休值记录，只在task输出：两块index/F/P₀/restore前后值，且
原厂free已返回；值在free前读取，之后不跟随已释放节点。缺项/重复/溢出/IRQ/
错误代次不能判取证通过；它不是空口发送证明。

软件证据：artifacts/ws63-audio/body-block-start-software-20261118-r1/。
实际C+原厂RV32构造器/计数器12/12通过（contract-body-block-start-20261118-r2）；
F字节地址512、BODY323、加密描述符327及两个P₀恢复已核对。分配器/时钟/MIC查询/
原生退休仍为夹具，未执行cipher/RF。初次Unix socket权限失败原件保留。新owner
plain/secure两池4项及退休记录/旧envelope相关每池26项ASan+UBSan通过；初次
CANCELLED期望错误、沙箱LSan/ptrace失败均保留，未掩盖为产品失败或硬件成功。
复用旧1273/1274项基础结果，不重称全新全量模型通过；1409工具通过。
两SDK构建通过，冻结223个生产C/H哈希于candidate-freeze.json。node1-r1为早期
无退休记录的superseded镜像，不用于本矩阵。最终signed SHA256：
node1-r2 0646f4635e6ec4a551ce6b17c8b98263045e46c57ab44f428e9293785f05e0c6
node2-r1 52b5798a1b9118e0f49c03877a8253cb3b3075c76e00682e6bfe55acbfa3ed08

两板上一v4已RELEASE，296字段与保存快照一致、13资源静止、CPU恢复（readiness-
body-block-start-20261118-r1/preflight.json）。预先固定8轮：A301/B301/B305/A305/
B301/A301/A305/B305；A为42c8b20b v4原F=B+4镜像，B为本候选F=B。每轮G本地
1000ms停止触发/30s观察，实际源首末跨度另计。320/10ms、60ms缓存、r1/本地2ms、
credit2/PHY、旧验收不变；每轮停车/资源静止后才允许下一烧录，未知故障立即停。
先软件提交，再实板；本节提交时B硬件尚未执行。两板正式BODY/重组/周期回调、
逐字节校验/sink/STOP/RELEASE/credit及原地址退休值分别验收，不把模型替代实板。
SDK再次START/安全恢复、RF唯一封装、298/300历史/UNKNOWN、Host迟到、UNCONFIRMED、
高格式低时延/AUTO、普通SLE/长测及M0～M5全目标继续未完成，不更改原失败。

## 2026-11-19 280953fb：F=B / F=B+4 固定八轮实板完成

已实际执行原定A301/B301/B305/A305/B301/A301/A305/B305，16次应用烧录均有
成功metadata及实际image SHA，8轮终态全部正常STOP/RELEASE/资源静止后才复位
下一轮，无补抽样或缩短源。两种G/T映射各A/B重复2次。两臂同为软件标准周期
BODY3候选、同Host服务、v4报告；唯一地址策略为A F=B+4与B F=B，另有B的24B
退休值取证。320B/10ms、加密、fresh pair、60ms/r1/本地2ms、credit2/PHY不变。

|轮|臂|G板|G正式/消费|T正式/消费|G/T补零|G/T准入迟拒|
|---|---|---|---|---|---|---|
|1|A|23121301|7/7|99/99|77/1|90/0|
|2|B|23121301|1/1|100/100|17/0|100/0|
|3|B|23121305|7/7|99/99|80/1|90/0|
|4|A|23121305|2/2|94/94|87/4|94/0|
|5|B|23121301|5/5|100/100|77/0|93/0|
|6|A|23121301|9/9|97/97|83/3|90/0|
|7|A|23121305|9/9|100/100|75/0|91/0|
|8|B|23121305|5/5|98/98|78/1|89/0|

A合计417有效回调=消费、330补零、365准入迟拒/
10迟派发；B合计415有效回调=消费、254补零、
372准入迟拒/1迟派发。16板端内容错误/重复/ISR
应用回调均0，59份有界正式callback CRC逐字节规则独立重算一致；不是每帧
导出或逐次补零根因结案。16传输方向的首BODY323以同OPEN/原生PDU计数身份关联，
两端完整字节一致，首头000a00、PCM320不变，实际TXPD含MIC长度327。全部8轮
首/前8事件live map及真实transition判据通过；原8份PCM总FAIL保持，不用新判据
覆盖。F=B并没有在这些短轮次修复G侧准入迟到或证明交付率有统计提升。

B实际EM size32768、stride1532：第一块B/F=0x72e4、P₀=0x72e6、D=0x72e7；
第二块B/F=0x78e0、P₀=0x78e2、D=0x78e3。容量1532、BODY323/安全描述符327；
A容量1528、F=B+4/D=B+7保留。B的8个板端/16块都有真实node+4恢复前F、恢复后
P₀及原厂free已返回记录（count2/invalid0/overflow0/IRQ0），并关联首包index；
没有free后追读。证明在这一32KiB/单片/加密BODY模式下，组件可利用B..B+1
存放既有B0/B1，最终发送起点仍align4。不是复制ACB填头，也不是往P₀−2盲写
未知链接态头；原两字节错位/EM源重叠各有历史证据，不混成同一根因。

标准BODY的组内SDU编号参与实际拆头/重组；上述native计数只是同包审计身份，
不是直接解析线上链接态2B身份的证明。Host有限checkpoint峰值3592..4468/8192B、
overflow0；不是所有异常/加密路径的完整上界。两SDK静态SRAM输入126461B、
选定OPEN驻留2896B（非全RAM/全栈峰值）。

16终态13 owned资源字段0，公开TX/RX池0、credit2/FREE2、CPU已恢复；1620个TX
安全退休/Host collected，1620个UNCONFIRMED，不能改为空口成功。正常STOP
33个已正式交付eligible尾帧中33实际消费、取消0；没有SDK再次
START/STOP中间独立路径关联读回，本轮不宣称重启/安全恢复通过。真实源首末完成
跨度988944..1039929µs；1000ms是G本地STOP触发配置，30s是观察窗口，
均不是一小时/24小时持续流。接收至sink本地时间不是已校准源到sink时延；无LA/RF/
跨端校准或第三方互通。E310仍接309，没有操作309或更改接线。

F=B保持默认OFF候选，旧F=B+4对照仍在，不将局部内容/存储通过变成支持全部
分片、MIC模式或标准认证。硬件唯一头生成/剥离、链接态/条件类型索引、第三方
兼容仍待独立RF/互通证据；不因这个未知继续阻止已具备条件的两板协议验证。
下一重点回到已证Host等待/准入与实际期限预算，再正常参数更新/安装读回/AUTO、
安全退休后的SDK重启/恢复/普通SLE及高格式低时延/长测。历史298/300、UNKNOWN、
TX UNCONFIRMED与补零逐帧未结项分别保留；M0～M5/goal仍ACTIVE，不降门槛。

复现输入：tools/ws63_audio/configs/pcm-body-block-start.json保存实际构建共同
参数、B变体、精确两臂固件哈希、八轮顺序和30s观察。该文件从预先冻结矩阵复制，
与4个manifest及全部image SHA逐项核对；配置本身不操作设备。原A42c8镜像不可
被当前HEAD重新编译镜像冒充。正式工具仍只有build_audio.py、serial_flash.py、
control_campaign.py和退休periodic_native_snapshot.py，无新数据面/监督框架。

```sh
# 仅离线：8轮原始日志、正式CRC、原生BODY、TXPD、释放值及所有输入SHA重核
python3 artifacts/ws63-audio/body-block-start-hardware-20261119-r1/seal.py
# 构建示例：只输出新artifacts；节点2改--control-node 2，串行执行
python3 - <<'REPRO'
import json, subprocess, sys
from pathlib import Path
c=json.loads(Path('tools/ws63_audio/configs/pcm-body-block-start.json').read_text())
subprocess.run([sys.executable,'tools/ws63_audio/build_audio.py','NEW_BODY_BLOCK_NODE1',
 '--control-node','1',*c['arguments'],*c['variants']['block_start']],check=True)
REPRO
# 以下有设备效果，仅在旧会话已退休/资源证明静止后，按原有两板授权执行：
# venv python tools/iso_probe/serial_flash.py SERIAL ABS_BUILD ABS_OUT --entry ws63-audio --baud 460800
# venv python tools/ws63_audio/control_campaign.py NEW_RUN --node1-build ABS_G --node2-build ABS_T --client-serial G_SERIAL --periodic-body-capture --seconds 30 --full-window
```

原始证据artifacts/ws63-audio/readiness-body-block-start-20261118-r1/（日期标签
在午夜前冻结）、control/flash/snapshot-body-block-start-*-20261119-r1/；独立
review.py/compare.py/seal.py、review/comparison/summary.json和input-sha256.json
位于body-block-start-hardware-20261119-r1。源码280953fb，B两个signed SHA沿用
上一节、A42c8 SHA保存在正式配置。实际SDK/模型/RV32与本轮硬件分账，不重记软件
用例为实板次数。原始输出和所有FAIL保留；seal.py校验170个输入SHA。


### 2026-11-19 715ce7a2 后续真实周期 BODY 四轮预算对照

F=B候选8轮已完成，保持默认OFF；本轮沿原F=B+4/D=F+3及P₀=B+2，标准BODY3/
PCM320/native323/MIC4/TXPD327，未增加链接态头/类型索引或RX skip。四轮正常OPEN/
安装/首事件map/原生BODY→正式任务回调→数字sink，A原预算正式=消费211、B显式
Host2000us预算339；内容/重复0、32有界callback CRC及8首BODY方向匹配。原4总FAIL
保留，B仍43准入迟拒/13迟派发，Host2000/submit500/source3000都有反例。
812资源安全退休仍UNCONFIRMED、credit回2；25正式交付STOP尾帧全部消费，最终
RELEASE/资源0，未验SDK再次START或STOP中间路径关联读回。未改缓存/2ms/credit/
无线时隙；B A8125/R6500由原solver走正常56B OPEN，非本地移r1。实测源约1s，
非30s持续或已校准E2E。完整语义/两臂SHA/原FAIL/118输入SHA/工具版本修正及复现
见post-phase-budget.md最新节及body-host-budget-hardware-20261119-r1/seal.py。
链接态身份、条件类型索引及硬件唯一空口头仍无音频板RF证据；不能由这些正式
回调认定标准互通。E310仍接309未改；既有align4/MIC/重叠/原地址恢复/退休保护
保持。下一Host预算/实际协议更新/恢复工作不被RF未知长期阻塞，完整goal未完成。

2026-11-19 标准周期 BODY 的 SDK 保留通道再次 START 候选
----------------------------------------------------
接 c247d7fe，未改变已有封装、播放或无线策略。当前模式仍为应用纯320B PCM，
Controller适配产生3B周期BODY（分段/长度2B+组内SDU编号1B），单SDU/组，
native长度323B，MIC另计；P₀=B+2、F=B+4、D=F+3。既有F=B对照和失败保留，
本轮不再改变起点。链接态身份及RF唯一封装责任仍未闭合，未把P₀−2命名或写成
未知协议头；E310接309不变。已有实际C/native FIFO/周期交付/sink成果继续复用。

本次第一小里程碑仅把已存在的两周期endpoint和真实保留通道检查点接入SDK：
`--pcm-body-periodic --pcm-restart`严格限定为安全source-priority基线，显式
`pcm_body_restart_version=1`。禁用控制检查点v1/v2、identity-cache、block-start，
禁止混入恢复/更新/640B/高格式；不扩大支持能力。STOP使用原DRAIN策略保留关联，
START重新绑定媒体代次/新RX epoch、旧公开句柄无效，native子链/crypto epoch/
TX节点和计数继续。只在最终资源退休后输出两周期记录，不新增媒体队列/任务。
`RETAINED_ID/TX`保持原v1布局和实时安全复核；`CYCLE_NATIVE/TRANSPORT/PERIODIC`
记录每次STOP时原生暂停/归档状态，原TIMED_RESTART的高格式语义不改。

直接实现：app/audio_pcm_endpoint.c、component.cmake、build_audio.py准入/标记；
实际数据面ws63_native_tx/service_channel/core/BODY编码及拆头没有另建入口。
`body_restart_evidence.py`复用cycle_time/sample/native、retained、stop_tail和journal
解析器；旧普通/opaque验收仍拒绝BODY。保留旧单流periodic判据，不将混合/末流
全局时间样本当两代完整时间证据；独立生命周期观察也不等于PCM质量、RF或E2E通过。

证据：artifacts/ws63-audio/body-restart-software-20261119-r1/：
- models-r2.log/xml：28/28（四个新retained完整链、四个原native FIFO重启、20个
  负面checkpoint用例，各checkpoint用例内部双角色）；Clang ASan/UBSan。
- model-record-review.json及四份model-retained-*.txt：实际endpoint/channel/FIFO
  输出的周期所有权、8个正式callback CRC、native归档、四个真实任务检查点解析
  均闭合；源/时钟/peer/Controller TX checkpoint及其计数仍是夹具，不是SDK硬件。
  初次fixture将调度current_group当退休计数导致连续性FAIL，已修正为累积提交计数，
  保留初次retained-model-G-node1.uart.txt；未放宽真实continuity检查。
- tools-r2.log：1436 Python测试通过；包括新5项准入/缺证据测试及全部旧重放。
- sdk-r2-node{1,2}-exit.json：两个SDK构建及实际ELF链接检查通过。r1-node1首次
  构建被旧CYCLE_NATIVE标记排他检查拦住，旧目录/log保留；调整标记归属后用r2目录。
- candidate-freeze.json、freeze.py、sdk-r2-node*-command.json和两个build目录。
  节点1签名SHA256=8ba04ace335597a0f4c9d2fb50812b0dcaea341dd8de5b7b748d31be037b0cf8；
  节点2=59a6a68dfe0b436d2d4791709368a54cdac2a4dd141405c59b295b6ba4cce0c1。
- stack-body-restart-node{1,2}-20261119-r1/audit.json：组件已分配SRAM输入段128576B，
  不是总RAM预算；选择OPEN路径2912B、含入口2944B不变，不是全栈峰值上界。
- readiness-body-restart-20261119-r1/preflight.json：原fffe G305/T301两板296个
  只读终态字段未变、quiet、CPU恢复；未打断活动实验。

冻结configs/pcm-body-restart.json：G301/G305/G305/G301共四轮，每轮两次1s源、
30s观察。缓存60ms、原r1/2ms门槛、credit2、无线、正式载荷及验收均不变。
每轮要求正常两次START/STOP、保留身份及安全检查点、代次隔离、逐周期正式CRC/
消费/取消分账，最终RELEASE/资源0/credit2。若新故障或退休不明则停止矩阵，
不强制清零或自动重试。原Host迟到和质量FAIL保留。硬件结果下一独立提交填写，
本节不宣称SDK再次START已通过。原安全恢复/AUTO/高格式/第三方/长测/M0～M5未完。

同日首轮硬件及严格退休观察器纠正（保留原 FAIL）
------------------------------------------------
65283b17候选实际执行G301/T305两次START/STOP后正常RELEASE。两板正式回调与
消费分别为gen1/gen2：G73/90，T89/83；补零G23/9、T10/16，内容/重复/ISR错误0。
四个retained身份/TX检查点、正常控制8个完成事件、每周期CRC/源时长/归档及资源
检查均通过；首8事件live map、运行期两次map切换/实际读回也已有直接记录。
两个最终13字段resource-only快照quiet、CPU恢复，不在STOP中间暂停原生链路。

矩阵依预设规则首轮停止：原channel_map_evidence.retired_report的v4分支写死
单流6个完成事件，故仅retired_report_after_public_release=false，两端全部其余
map检查true。原control-result.json完整保留FAIL，未继续烧录或覆盖日志。
最小纠正仅对显式body_restart_policy=1选择准确8事件：
ops=0,1,2,3,4,3,4,5；states=1,2,3,4,3,4,3,0；generations=g,g,g,g,g+1,g+1,g+2,g+3
（沿原32bit非零回绕）。单流原6事件语义不变，不能靠多出一组START或重标版本通过。
parent/时钟/完整journal/断链/CONFIG_CLOSE/真正RELEASE/输出顺序等门槛全部保留。
新负面测试覆盖缺声明、错媒体代次、提前RELEASE、单流冒充两流、缺安全/退休、
复制溢出和反向时间。1437工具测试通过；此改动仅观察器，不重建/改变两板固件。

独立重放：
`python3 artifacts/ws63-audio/body-restart-hardware-20261119-r1/review-first-retirement.py`
输出observer-review-first-retirement.json及readiness-*/continuation-01.json，SHA绑定
原control-result/UART/campaign、两份quiet快照及修改后的观察器。逐字段确认仅上述
单一map-check改变，formal/decoded/timing与原结果完全相同，原总体pass仍false。
这是补齐真实两流契约，非删除map检查或将PCM质量失败改为成功。固定四轮计划
不变，原第一轮不重跑；后续仅从第二轮接续，并在记录中引用该独立复核。

2026-11-19 65283b17 标准 BODY 正常 STOP/START 四轮实板结果
-----------------------------------------------------
预定G301/G305/G305/G301四轮均已执行，每轮两代媒体，每代名义1s，固定观察30s。
不补跑第一轮、不挑选成功样本，源码/固件保持65283b17冻结身份；观察器feedee9e
仅纠正首轮已证明的8事件退休契约，原FAIL及独立review留存。最终G301/T305运行
同一候选，两板已正常RELEASE，13资源字段全0、CPU恢复，无构建/烧录/实验进程。

| 轮次/无线G | G端gen1/gen2正式=消费 | T端gen1/gen2正式=消费 | G/T补零 | Host准入晚G/T | Host派发晚G/T |
|---|---|---|---|---|---|
| 1 / 301 | 73/90 | 89/83 | 32/26 | 15/0 | 18/28 |
| 2 / 305 | 80/72 | 100/99 | 40/1 | 32/0 | 13/1 |
| 3 / 305 | 64/49 | 99/97 | 77/4 | 70/0 | 11/1 |
| 4 / 301 | 78/63 | 94/98 | 49/7 | 33/0 | 16/3 |

直接成立的有限证据：8个板端启动各一次native子链，正常控制8个完成事件；
32个实时保留检查点确认同一parent/native/crypto/handle/资源，STOP暂停且free2，
第二START媒体代次与RX epoch前进，原native计数继续而不重建路径。4组首8事件/
当前/运行期切换live SED map实际读回一致，无map故障/溢出。四个检查点/端×
八个端点启动=32个检查点；16个周期均见真实正式callback和sink。
64条有界callback CRC独立复算通过；应用逐帧内容、重复、ISR应用回调错误均0。
16次STOP共64个eligible尾帧全部按原时间轴消费，取消/尾帧过期0；8个最终
resource-only快照全0，公开池0/credit2，未强制清理仍在引用的资源。

明确失败及边界：
- 共1618帧生成，1614公开接受，另4次NO_CREDIT（r3 T301 gen2/index2；r4 T305
  gen1/index58、99及gen2/index26），每次used2/credit0，固定记录未溢出。生成不是
  提交接受；公开接受也不是native接收、空口成功或对端交付。
- 1610进入native账本并安全退休，结果全UNCONFIRMED；另4次公开TX过期（r3/r4
  G端各2，分别为r3第二代/r4第一代service准入拒绝，未计入native提交账）。不称作空口超时或成功。
- 正式有效交付=数字消费1328帧（424960业务字节），236次补零；整体远未达到
  99.9%按期限交付要求。Host准入晚150、派发晚91；底层错误描述符12（r3两端
  各2、r4 G5/T3），原始状态保留，不能命名为CRC/MIC/flush。上述计数并非236次
  补零的逐帧归因，UNKNOWN和帧关联仍有缺口，不把生成与回调差额当无线丢包。
- 源first→last生成完成跨度0.989343～1.020453s，16段有限源；不是30s持续，更不是
  小时/24h长测。没有源端到数字消费的外部校准结果；本地消费/偏差不当E2E。
- 4180/8192B是本轮Host检查点水位，不是全部路径/异常/加密调用链最坏上界。
- 保留原单流时序观察结果；跨两代的全局4样本可能只覆盖末代或混合代，未用其
  推定完整双代时序通过。正常生命周期观察成立，4个原总体FAIL及质量失败仍保留。
- 首TX/RX原始BODY+TXPD/SED及业务匹配见每轮immutable首包；第二代由正式
  CYCLE_SAMPLE/逐帧内容校验及身份/资源证据确认，不伪称第二代全量raw/RF已采。
  仅两块WS63互传不能证明唯一RF封装及Hi3322/3372互通；E310仍接309，未改线。

复现与证据：
- 源码65283b17，观察器feedee9e；configs/pcm-body-restart.json两份固件SHA与源命令。
  build-body-restart-node{1,2}-20261119-r2保留ELF/map/构建log/符号/反汇编/审计；
  原sdk-r1失败及fixture计数反例也保留。构建命令完整保存于
  body-restart-software-20261119-r1/sdk-r2-node{1,2}-command.json。
- readiness-body-restart-20261119-r1/{matrix-plan.json,round-*.json,driver-round-*.py,
  matrix-run.py,matrix-continue.py,continuation-01.json}固定实际角色/命令/退出/安全边界；
  flash-body-restart-*/metadata.json、control-body-restart-*/campaign.json及两端原UART，
  snapshot-body-restart-*/snapshot.json与GDB/OpenOCD日志保存读回。
- 独立离线命令：
  `python3 artifacts/ws63-audio/body-restart-hardware-20261119-r1/seal.py`
  review.json/summary.json/seal.log及input-sha256.json绑定578输入，包含原始首轮
  FAIL、独立观察器纠正、四轮原UART/固件/快照/观察器源码。分析不操作硬件。
- 主机28/28相关ASan/UBSan、1436→观察器纠正后1437工具测试、2个SDK/ELF构建，
  与上述四轮两板结果分别成立；未执行本候选第三方/GT-TE、最新完整SLE回归。

此节点补齐有限的正式BODY SDK正常STOP保留/再次START证据，不关闭goal。
接续优先级：对账并定位持续Host准入/派发等待及公开TX过期；在同一正式路径
补受控取消/断链/远端复位的安全退休和恢复，逐次补零归因。随后接回正常参数
更新/实际读回/AUTO；高格式低时延、安全负面/SLE/外部校准/长测继续原要求。
不再叠加未证明有效的控制检查点变体，也不以本轮结果扩大支持能力。


2026-11-19 e341f99c四轮实际周期BODY回归（安全事件上下文增量）
固定G301/G305/G305/G301、每端两代3s/40s仅观察，保持F=B+4/align4/全部媒体时限。
4098正式=数字消费/64独立CRC，8端各首TX/RX BODY及TXPD匹配，PCM320/BODY323/
MIC4/TXPD327，原地址恢复及资源/credit闭合；正常STOP保留通道再START/RELEASE。
四轮质量/完整周期chain仍FAIL：176准入迟拒/488派发晚/18原生错/673补零，不能相加
当无线丢失。新增guard只影响已审计HCI0x0011的排队身份，不新填前置头或移动F/D。
B/P0/F/D=29412/29414/29416/29419、容量1528、前缀48000a00 before/after一致，
不当成RF头归属。8次正常HCI上下文核查及真实退休不代表自动安全恢复。索引3268
输入及命令/固件hash/逐轮表见sle-host-crypto-reference.md最新节和
security-event-context-hardware-20261119-r1；旧两字节错位/EM重叠/UNKNOWN/TX
UNCONFIRMED保持独立，RF仍309/跨芯片互通/高目标/AUTO/长测及M0～M5未完。


2026-11-20 实板接续（不改变封装责任结论）：
组件c7d08eb1的两种G/T映射各两代源，真实native BODY→周期身份/重组→正式应用及
数字sink1613帧内容正确，32有界CRC/4端原生布局样本一致；没有改320B业务或RX skip。
仍F=B+4/D=F+3/P0=B+2/三字节BODY，前置B..F-1保持，未启用F=B候选或完整链接态
软件封装。软件Host交接移除了旧预产生credit full-poll提前下交，未引入第二入口。
两轮原质量仍FAIL：765补零/441公开expired/原生错误3/Host迟到等，第三四轮因
1个partial flush未逐次归因而停止。原生1972安全退休/credit归还不等于空口成功。
详细提交、镜像、范围和2154输入SHA证据在delivery-time-contract.md最新节及
artifacts/ws63-audio/relay-handoff-hardware-20261120-r2；RF仍只连309，唯一线上
封装/跨芯片互通保持未证明。本局部结果不关闭完整PCM goal。

2026-11-20 C四轮正式SDK证据（不改变封装责任边界）
源码9762784c/审计08e13410/冻结66fbf27f，G301/305/305/301全部执行。当前三字节
周期BODY经过实际native RX→拆头/周期重组→正式应用及数字sink1984帧内容正确，
64有界CRC样本，8端首native TX/RX、TXPD/SED及安全范围前后字节读回保持原布局。
F=B+4/D=F+3/P0=B+2，320PCM/323BODY/MIC4/TXPD327；原地址恢复保护保留，没有
启用F=B、P0−2盲写、第二套发送入口或RX skip2。8409有界Host接续不改善质量，
2739补零/2051公开过期/7failed/Host迟到与5原生错继续独立，不当封装已完全成功。
四轮正常STOP保留/再START/RELEASE、2457 native安全退休及credit/资源闭合，不证明
空口结果或唯一标准头；UNCONFIRMED不变。E310仍309，未RF/跨芯片，C默认OFF，
不据同构板内容正确发布互通能力。完整范围/固件SHA/复现/3405输入索引见
上述delivery-time-contract.md和host-continuation-hardware-20261120-r1。
高格式低时延/AUTO及完整M0～M5保持未完成。

## 2026-11-21 定向耦合器：正常 IOB 被动 RF 判别就绪核查

用户确认新的物理状态：J-Link23121309板RF→DBDC3000500600C Input，Output→天线，
Cu→E310 RX2。此状态取代“仅厂测同轴直连”的假设；不要求把E310改接301/305，
两音频板/LA/ES8311接线不变。射频实体状态是用户确认，未因此宣称已捕获正常IOB。

### 已执行的只读核查

- 未发现活动audio/参考SDK/E310/309实验进程；参考工作树保持只读，原修改不覆盖。
- 309 SWD为USB2.1.3.2，UART历史实证为USB2.1.4.3/ttyUSB3；本次真实主机仍有这两
  路径。没有通过猜测重新指派串口；后续309复位/boot须重新绑定独有boot窗口。
- AP1、禁用flash驱动、不停核/复位/写入：309的4MiB Flash从0x200000双读完全一致，
  SHA256 a623d76a797f11940dccce1e825abcdc5ddf1b115ca8dca7321a8752bfa37163。
  0x230000起1298432B与参考20261116固定厂测编程页全部相同，不仅比较4KiB前缀。
  对应sign8ee75b1f...、Controller bfedcd51...；当前没有ws63_audio正式BODY服务入口。
  厂测SLETX不是正常IOB，不能原样运行旧采集器冒充。本次未发任何厂测AT命令。
- ROM0x100000/0x4c000只读SHA22d92fbb...与两音频板相同；结束CPU_STATE=running。
  相同ROM不等于Controller相同：RF候选会改用音频017a773c...库及现有适配。
- E310严格SSH：最初旧20261111主机pin失败，原失败保留；呈现的公钥匹配既有
  20261112真实RAM启动known_hosts，随后沿用该pin成功，不关闭校验/覆盖host文件。
  实测板型NearLink SLE SDR(ANTSDR E310/Z7020/AD9361)，kernel6.12.77、taint0、
  生产packet owner busy0/idle1/error0、delivery count/reserved0；RF ALERT，8MS/s、
  3MHz、2450MHz、RX0 manual50dB，TX LO powerdown0。不是本次采样配置或被动采样通过。
- 当前生产组合没有旧OEM采集器要求的RX2 voltage2/3及其buffer入口，不能并行绕开
  生产owner控制IIO。旧已验证的OEM2R2T RAM FIT可复用，SHA
  985217d3be3227ce03eb53671d2c8ce91f1811283fe4ad317eceb0d564c25909。
  需先走现有可恢复RAM切换/唯一owner交接、实际读回，再采样；采后恢复当前生产
  rx-observe/packet-delivery组合，不改持久启动镜像，不新建FPGA平台。

证据artifacts/ws63-audio/rf-coupler-readiness-20261121-r1，readiness-summary.json、
ws63-309-readiness.json、ROM/SSH原始输出、双份Flash及精确恢复镜像。当前22输入索引
SHA89a9b3facd4ccadec467aafba0951b563596fde2366da4f0ac5dd82c4556438d；所有309原始
备份设0600、保留于忽略目录，不入Git。未改其他工作树或设备配置。

### 耦合器和输入预算的证据范围

厂家目录/索引电子样本的准确型号行给出0.5～6GHz、耦合30dB、方向性14dB、插损
0.35dB、VSWR1.2、50W/SMA；不是按型号字符串猜测。目录PDF直接获取404及网页动态
呈现缺行也保留，尚未取得本只器件逐频/端口S参数，不把目录标称当2.4GHz实测。
[厂家产品目录](https://www.qotana.cn/p/product.html?class_id=25)
及[索引样本](https://www.qotana.cn/uploads/20230802/电子样本2023-24.pdf)。

Cu本地TX与天线侧入射须分开观测，不能都按30dB衰减；不凭14dB直接认定本机实际
反向隔离。接线已有用户确认，不新增第四端或改线要求。系统按50Ω核查，连接存在
不等于已测匹配。WS63官方SLE GFSK最大20dBm、PSK功率与profile相关；标称20−30=
−10dBm仅规划算术，不是实测峰值/测得耦合度。AD9361 RF输入+2.5dBm为芯片绝对峰值
额定，不是允许的工作目标或整个E310板的校准上界。首样接收增益固定0dB，检查真实
TX配置、实际增益/通道、RF存在、削顶和采集完整性；不以数字增益当输入保护。
[WS63 RF规格](https://docs.hisilicon.com/projects/fbb_ws63/master/hardware-guide/datasheet/wifi-ble-sle/wifi-ble-sle.html)，
[AD9361 Rev.G表11](https://www.analog.com/media/en/technical-documentation/data-sheets/AD9361.pdf)。

### 准备好的最小候选、恢复和预注册首批

使用已构建并冻结的9ecfbd1b/9daf54f5 A node1/node2，sign59351ef8.../ded1b363...，
与之前对应work-token镜像完全相同；不是329d29e7新parent-entry hook的硬件验证。
保持320B/10ms、BODY3/native323/MIC4、F=B+4/D=F+3/P0=B+2、align4/EM/容量/回滚/
原地址/安全退休、60ms/r1/2ms/credit和既有PSK4M无线参数。仍是未整体验收的隔离
候选/source-slack2/STOP_CANCEL对照，不发布能力或代替正常DRAIN、安全/恢复验收。

309拟只写应用擦除范围[0x230000,0x3d6000)，在已有app分区范围内；原app之后新增
覆盖区在本次备份中全FF。精确原区恢复1728512B，SHA
1b9cc861727a45d83d3f1453eb8f76662270c038447028fef7d0321addbbeacf。
恢复同区并全范围读回；启动器/校准NV/eFuse不做原始写入，正常配对的测试绑定记录
由原安全栈管理。已有301/305烧录授权不自动扩展到309；已向用户提交具体309临时
烧录/复位及恢复请求，答复前不写/复位309。现厂测授权的历史不能代替本次音频授权。

正式配置tools/ws63_audio/configs/pcm-coupler-rf.json：G309/T301、G301/T309交替各2轮，
每端两段名义3s、40s观察、0重试。每轮两段8388608复样本(0.524288s)，16MS/s、
10MHz、2441MHz附近实际LO、RX2 manual0dB，媒体前后各1048576样本。触发绑定
首native READY及第二public START代次，原始边界和实际时间均保留；错过/缺失触发
不补跑。有限带宽、模拟滤波/邻道及正常跳频明确记录，不冒充全带跟踪；不固定源
信道、禁分类或更改协议参数。原native/core/map/资源故障门禁仍停止后续。

复用参考ws63_rx2_capture.py的Remote.capture/实际配置读回/原样IQ摘要与恢复逻辑，
其hash6d6775b4...已冻结；不调用main/SerialAT/SLERST/SLETX。原factory数学入口中的
同步/PHY/FEC/CRC原语可复用，不能把factory预期载荷/元数据当本次IOB帧。
现control_campaign/hardware_session及devices.py默认严格限制301/305，授权309后
须在本音频任务内显式范围适配，保留默认限制，不改无关tools/iso_probe。

### 同包判别和未完成边界

软件已负责[分段长度2B|组内SDU编号1B|320PCM]的3B BODY编码/解析和正式任务交付。
PDU编号/事件组2B、条件类型索引2B的线上生产/剥离，以及其与MIC/CRC/PHY的长度
关系仍需本轮实际RF。不能凭库H2/H5、内存48000a00/厂测0002或两板BODY相同结案，
也不盲写P0−2或RX skip2。327 native+MIC及331模型PHY输入不等于本次已测空口长度。

同包需真实child/流代次、标准PDU/组/SDU身份、最终TXPD/SED/实际信道和完整内容，
按原native epoch映射关联；重复身份/回绕歧义、缺同帧native或RX证据即未关联，不按
相邻时间/相似载荷猜测。加密正文没有合法确切上下文解密或充分对照则未知；当前
BODY SDK明文准入不是已验证能力，不偷偷去掉secure来做“明文成功”。独立同步选择
不使用预期PCM，RF CRC合格、正式应用交付、数字消费及安全退休分别报告。

当前实际正常IOB309轮次0、PCM源0s、IQ0、RF CRC合格包0、精确TX/RF/RX关联0。
阻塞是具体的309音频写入授权及现有E310 RX2 RAM采集组合/恢复入口切换，不是抽象
“封装UNKNOWN”。批准后在安全边界实施接入并执行上述固定首批，保留全部失败；
不以本就绪核查替代RF或M0～M5。原高格式低时延/AUTO/长期稳定、安全恢复和其他
独立失败继续未完成，goal ACTIVE。

恢复入口续核（仍未切换/复位任何设备）：现存、历史已资格化的生产PL SHA
f13ef89561893d6e906fd6ef75e7a6222d941e5cb7cb7f52e77a25ffd3527130，生产RAM FIT
6b225d0c0c38b4fce11682a63ac56c3121e80b146c6293a6d0ad617cb21fb5fd，kernel/DTB
也与20261113 loaded-session逐项匹配。脚本入口分别为参考工作树的
build/evidence/20261113-packet-delivery/ram-boot/load-ram.tcl（生产恢复）与
build/evidence/20261115-ws63-rx2/load-stock-ram.tcl（临时OEM RX2）；只读复用，
不得原样运行带旧boot-ID/输出目录的reboot/restore脚本。后者只在已进入U-Boot且
目标唯一时往RAM 0x02080000装OEM FIT；前者恢复资格化PL/ps7_post_config并往RAM
0x02000000装生产FIT，不写持久启动介质。执行前仍须新鲜owner/boot/队列/串口独占
与JTAG目标复核，不能仅靠历史资格化记录授权停止当前owner。

真实主机当前独立UART为Digilent 210279851331 if01→ttyUSB5（本次未打开串口）；
后续使用稳定by-id，不把ttyUSB编号当设备身份。本次11项恢复依赖身份及命令来源见
同目录recovery-verification.json / recovery-verification-driver.py；22旧输入全部
重算仍一致，扩展索引recovery-input-sha256.json SHA
dd2a99dfdad0358b9859892b929e6137a82f68fdc812cd93930f1fd8600e2794，未覆盖旧索引。
这是资产/恢复入口就绪，不是本次RAM启动、采样、恢复验证，也不是当前PL逐位读回。

### 接收端实际接入准备：不借用厂测发射控制

等待309明确授权期间，补入tools/ws63_audio/passive_rx2.py。它只操作已交接的OEM
接收端，不含WS63串口/AT、镜像加载、复位或第二套IOB数据面。复用固定6d6775b4...
参考的SSH配置、RX2 iio_readdev参数与ADC摘要；在本工作树适配恢复/下载语义，参考
目录只读。导入执行的就是已核hash的同一份字节，文件冻结也用该副本，不写参考
__pycache__或调用factory main。0dB配置独立核对，未复用15dB的旧factory匹配器。

prepare保存原配置后才写入，检查OEM内核、fresh boot、production owner缺席、
RX2/loopback/80MHz参考、ADC格式和双buffer/DDS静止；每次属性写及DMA启动再次绑定
boot/owner/idle条件。它们是失败关闭的shell检查，不是原子内核租约；本次交接与
外部独占仍是前提。capture前读回实际LO/rate/BW/gain/TX LO/ENSM，不按要求值填日志。
采样参数仍来自已冻结首批，实例最多4窗口，失败label不复跑；当前工具本身不触发
正常IOB、不选择业务对端、不证明与软件TX/RX同包。既有301/305限制没有放开。

旧参考Remote.capture在下载结果检查前删除远端文件，且SSH有固定终止超时。本适配
保留原始DMA调用，但仅在采样/下载退出、长度及ADC格式均有效后删除自己远端IQ；
失败保留原始与partial。SSH进程不因观察期到期而杀掉，中断留下非终态PID，拒绝
继续采样/恢复；必须核对同一进程是否结束。restore只在原boot、无生产owner和
RX/DDS静止后执行，读回全部适用属性；AGC运行时增益不当成可恢复配置。后续完整
OEM→生产镜像恢复仍使用前述已资格化RAM入口，不由这个接收适配器偷偷切换。

离线13项夹具覆盖owner/kernel/boot/mode/clock/format/idle预写拒绝、0dB与原属性恢复、
部分配置失败、检查后重启、忙DMA/进程未终态、partial及下载/ADC失败保留、重复窗口
拒绝、配置读回不一致及AGC恢复；所有设备响应都是夹具，不是实际SSH/IIO执行。
固定参考summarize另外确实执行于4096个合成ADC复样本，非法ADC值被拒绝，未作
RF同步/解码。命令、源码快照、合成输入及输出在artifacts/ws63-audio/
passive-rx2-software-20261121-r1；原有失败/就绪备份未覆盖。本节不修改封装字节、
F/D/P0、320B业务、缓存/r1/2ms/credit/无线参数，也不把接收端准备计为首批实板完成。
309写入仍待用户确认；当前正常IOB309源0s、RF IQ0、合格/关联包0，goal ACTIVE。
当前源码全工具1643项通过（含13项适配夹具），CLI help通过；没有SDK构建/新硬件轮次。
source-freeze/input-sha256.json SHA
847c01b24ade725882637a0dd3cd18308f8c89fa9c59d8ca2009de237116745e，前两阶段输入索引
均重核保留。原生封装、同包RF判别、两角色四轮及生产镜像实际恢复继续未执行。

2026-11-21 本机诊断移位隔离节点已结束：预定ABBA在2/4因G305 native CANCEL2的原
all-normal门禁停止，反向未跑、0重试，未推广。两板仍经BODY/正式callback/sink，
但完整质量两FAIL保留；无309/E310/参考树写入、无RF新包，F/P0/D/封装责任不变。
现B T301/G305资源静止，后续用source-trace-defer round02实际receipt/ELF。具体结果见
source-host-job-budget.md最新节。309临时应用改写授权仍待答，复用已准备备份/恢复及
OEM RX2接入，不要求改线；具体许可解除后接原已冻结正常IOB+被动RF四轮，而非把
这个未推广候选或未知封装解释变成长期前置。高目标及M0～M5继续未完成。

### 2026-11-21 就绪续核：当前所有者与未变更的 309，不重复要求改线

本次起点HEAD ff24b07c，原外来.gitignore及20个iso_probe文件未修改/暂存；没有
活动audio/参考SDK/E310构建或采样进程。此前e7959814/628ab5ad两角色CANCEL诊断
已在2/2、0重试正常退休；不是被本次检查中断。音频板最新实际安装为T305 node1
sign881ad12f330ecf748e00f798961ee11a74c7cbcee9b4252f4a5b7338857c7282、G301 node2
sign0a331df5502a1189dcef7a31671138dbe8bfa39a828418651dfd186c97a8836c，使用cancel-
trace round02的实际ELF/回执。两轮源/质量/资源结果详native-event-anomaly.md，
不拿这些镜像替换此前已冻结、正等待309授权的RF A候选或篡改其计划。

在真实主机上完成以下**只读**核查，结果在artifacts/ws63-audio/
rf-coupler-readiness-20261121-r2，未对309/E310做烧录、复位、停核或配置写入：

- 309以精确adapter serial连接、禁用Flash算法与所有服务口，仅AP1双读0x200000
  起4MiB。两份SHA均a623d76a797f11940dccce1e825abcdc5ddf1b115ca8dca7321a8752bfa37163，
  与r1备份完全一致。仍是已核过的厂测8ee75b1f.../Controller bfedcd51...，不是
  音频Controller017a773c...；不能把厂测AT发射换名为正常IOB。原始私有备份0600。
- 复核r1的22输入索引和扩展恢复索引，全部匹配；11项OEM/生产RAM恢复资产也逐项
  重算匹配。原应用恢复区[0x230000,0x3d6000)的1728512B镜像仍SHA
  1b9cc861727a45d83d3f1453eb8f76662270c038447028fef7d0321addbbeacf。
- 固定主机pin的SSH只读：E310仍kernel6.12.77/原boot，生产packet owner报告
  busy0/idle1/error0，packet_delivery count/reserved0。实际scan_elements没有
  voltage2/3；当前不是既有OEM2R2T接收入口。生产当前读回8MS/s、3MHz、RX0 manual
  50dB、LO2450MHz、ENSM alert，**不是**计划16MS/s、10MHz、RX2 manual0dB、2441MHz。
  没有把请求配置填成读回值，也未试图在生产owner旁并行创建另一RX采样器。
- 309 AP1实际连接成功，VTarget3.3V。历史独立boot绑定的UART USB1-2.1.4.3仍为
  ttyUSB3；本次仅读拓扑，没有打开串口或产生新boot来冒称重建绑定。E310稳定串口
  Digilent210279851331 if01仍为ttyUSB5；if00对应ttyUSB4，不当作已核UART控制台。

DBDC3000500600C Input/Output/Cu的用户接线确认继续有效；不要求迁移到301/305。
目录标称0.5～6GHz/30dB/14dB方向性和AD9361绝对额定的来源、逐频S参数缺失及
Cu本地TX/天线入射的方向差异沿用本节既有记录，不假装本次已测耦合或RX2电平。
首样仍固定0dB、实际功率/配置读回与削顶审查；当前生产50dB读数不当成采样条件。

最小解除条件仍是具体两项：
1. 已提出的309临时音频应用同范围烧录/nRESET及原区恢复授权收到明确答复。
   301/305授权不扩展到309，当前答复仍待收；不通过RAM注入绕过这个写入边界。
2. 在新鲜owner/USB独占检查后，按已核RAM入口交接E310到OEM RX2，真实检查
   voltage2/3、80MHz参考、loopback/DDS/buffer静止及LO/rate/BW/gain读回，结束恢复
   生产镜像并核对新boot/owner。现有资产匹配不是本次RAM交接/恢复已通过。

条件满足即执行已有pcm-coupler-rf.json四轮G309/T301、G301/T309交替各2轮，
每端两段名义3s、40s观察、0重试，IQ窗口及媒体/参数全部保持。实际源时长从正式
SOURCE_RUN/CYCLE_SOURCE读，缺触发不补跑。接收薄适配已经具备，不再先追加一批
纯软件组合测试。参考ws63_rx2_capture.py只作IIO/摘要原语，绝不调用factory AT/main；
其summarize明确不解码。现有PSK同步/PHY/FEC/CRC原语也须依据实际profile、信道和
包身份使用，不能照搬factory期待载荷；加密正文/MIC无合法上下文时保持未知。

本轮正常IOB309硬件0轮、源0s、IQ0、CRC合格RF包0、精确TX/RF/RX关联0。
软件3B BODY责任已有证据；链接态2B身份、条件类型索引的唯一线上生成/剥离仍
未闭合，不为利用P0−2而改封装。align4/EM/容量/MIC/原地址/退休保护全部保留。
就绪原始命令/终态PID、两份Flash、E310真实inventory和USB拓扑完整保存；15文件
verification-index.json SHA dc9c2495cc0ba8657a0653be8b74b75236b3d37bb9ab9a5f14ebe71c77344c47。
这是实机只读就绪验证，没有新SDK/正常IOB/RF采集通过结论；高格式低时延、AUTO、
安全恢复、普通SLE、长测与M0～M5继续ACTIVE。

### 2026-11-21 RX2 实际 RAM 交接、被动就绪对照及生产恢复

起点772e12fab；原.gitignore SHA23be6034...及20个iso_probe外来文件不变，未发现
活动构建/WS63/E310采样。上一RX last-good ABBA已按原门禁结束，未被本次打断，
也未续跑。309临时音频应用写入/nRESET/原区恢复授权仍待明确答复；不以301/305
授权替代。本轮没有操作309或301/305，不发厂测AT，不改变媒体/地址/资源契约。

本次解除的是**接收端真实入口及恢复**缺口，复用passive_rx2.py和既有OEM/生产
RAM资产，不增加接收框架、不新做SDK或主机模型矩阵：

- 重新核对11项恢复资产；独立UART为Digilent210279851331 if01，JTAG唯一目标为
  210279851331A。生产boot1b7673f9...的owner idle、队列空及ENSM ALERT确认后交接。
- OEM FIT985217d3...仅加载RAM0x02080000；OEM实际boot a38643e6...、内核
  5.15.0-175882-ge14e351533f9-dirty、taint0，RX2 voltage2/3真实存在，ADC为
  le:S12/16>>0、80MHz参考、loopback0、2R2T1、DDS全0、双DMA buffer0。
- 历史OEM主机pin与本次RAM启动不符，原SSH失败保留。经同boot的物理UART只取
  dropbear公钥，独立比对SSH呈现指纹zB/72xIykFISNbdAdz7YU8Rks0n6eLk7NiIWSp7AmHM，
  在本次artifacts保存独立known_hosts；不改参考pin，不关闭严格校验、不取私钥。
- 真实配置读回2441000000Hz/16MS/s/10MHz/RX2 manual0dB、TX LO down、FDD。
  仅采一个接收就绪control：1048576复样本、4194304B、65.536ms，峰值码15、ADC
  clipping0，原样IQ SHA880aa5907c1639e6ad6c7e2f4678f1041b1c33d6ff40cdefa4dff5718395cf57。
  本地完整下载、采集/下载退出0后才删除远端本工具文件；独立ADC摘要逐项复算相同。
  无样本序号/drop计数，sample loss仍UNKNOWN；此窗口没有正常IOB源或同包关联。
- 同OEM boot的全部保存属性恢复相同后，按原RAM恢复流程加载生产PL f13ef895...
  与FIT6b225d0c...。生产实际新boot fa7cf528...、6.12.77/taint0、owner idle且队列空。
  重启默认RF为30.72MS/s/18MHz/2.4GHz，不能冒称原配置已恢复；经既有内核唯一
  owner的prepare/stop（不提交TX任务）恢复并读回8MS/s/3MHz/2450MHz/manual50dB/
  ALERT。未写持久启动介质/保存U-Boot环境，本轮临时hw_server已释放。

保留就绪失败：首个XSCT目标filter语法在加载前拒绝；随后的bootm无有效FIT被拒绝，
仍停U-Boot；修正为唯一目标且下载终态0/魔数读回后才成功启动。历史OEM SSH pin
失败也完整保留。这些是就绪步骤及纠正，不是追加/挑选四轮正常IOB结果。

原始命令、UART、只读inventory、资产身份、ADC原样IQ、独立复算与最终owner状态：
artifacts/ws63-audio/rf-rx2-handoff-20261121-r1/。summary.json SHA
f6f7cf1bb603b475d5d1984a26c360344d73f2d2bf72beb390a5eade59e85c2f；89项输入及
依赖索引input-sha256.json SHAef6f2e13fa5bfbd912c9d8db2ba763ded00dd8761ce326413406749795dc41b3。
复算：python3 artifacts/ws63-audio/rf-rx2-handoff-20261121-r1/review.py；它仅读本次
硬件结果/原样IQ及固定资产并重建摘要/索引，不操作设备；临时执行脚本不是可原样
重跑的owner授权，新的交接必须重新核对boot/探头/独占及恢复输入。

当前正常IOB309轮次0、实际PCM源0s、解码RF包0、TX/RF/RX精确关联0。上述control
不能确认309发射时RX2实际输入功率、Cu正反向可观测性或耦合度；逐频S参数仍缺，
不得以本次无削顶替代发射条件核查。3B BODY的软件责任沿用原证据，链接态身份/
条件类型索引及线上MIC/CRC长度责任仍未闭合，不改P0/F/D、align4或RX偏移。
下一按已冻结pcm-coupler-rf.json的两角色各2轮/两段3s/40s观察/0重试接续；最小
剩余条件是309明确写入授权，随后需在当时的新鲜owner/boot交接RX2及核对读回，
不能复用本次已恢复的OEM boot或把就绪control替代正式PCM/RF。全部旧FAIL和
高格式低时延/AUTO/安全恢复/SLE/长期运行及M0～M5要求继续未完成，goal ACTIVE。

### 2026-11-21 309授权已到达，正常IOB/RF执行范围接入

用户对准备好的[230000,3d6000)临时音频/nRESET/原区恢复问题回复“允许烧录”。
原pending记录保留为历史，不再作为当前阻塞。前序codec ABBA已4/4正常安全退休，
当前A T305/G301用flash-wire-codec-04-*回执和cancel-source对应ELF；未被本实验打断。

复用同一hardware_session/control_campaign/periodic_native_snapshot，显式--coupler-rf
才允许301/309；默认301/305和所有故障注入限制保持。新coupler_rf薄模块仅固定映射
和既有OpenOCD WS63 flash驱动调用：两份9ecfbd1b候选SHA59351ef8.../ded1b363...，
以及原区恢复SHA1b9cc861...；候选长度/哈希、整区恢复、边界和读回均检查。
不另建IOB/协议栈或factory发射路径，不改其它工作树/iso_probe。86项工具边界
测试通过，仅工具/主机结果；此记录时309尚未改写、原固定四轮正常IOB/RF尚未执行。

原pcm-coupler-rf.json的顺序、轮数、320B/10ms/BODY3/align4/缓存/r1/2ms/credit/
无线及原SDK不变，仅登记授权和准确范围。Cu本地发射/天线侧入射分别判定，仍沿用
厂家准确型号目录及AD9361额定预算、逐频S参数缺失边界，不把增益当输入保护。
下一重核owner后执行已有OEM RAM交接和原被动首批，结束恢复309应用与生产E310。

### 2026-11-21 首轮准备写入成功；采集前残留固定配对准入拒绝

原round-01先完成一个pre1048576复样本，无媒体IQ。309 SWD应用写入终态0，
同范围回读e3879cb4...与冻结node2加擦除padding逐字节相同，CPU running；实际
写入923.261719s/1.828KiB/s，另验证87.253525s、整区读回87.629265s。无working
area的提示后使用现有回退验证成功，不把提示隐藏。两份原始驱动备份保留0600。
301串口写入也exit0。随后control_campaign在打开Session/正式采集复位之前，
被periodic_body_capture_profile残留301/305固定集合拒绝，exit2；无campaign目录/
正式复位命令或媒体触发。两板实际ELF资源快照quiet/CPU恢复，RX2同boot属性恢复。
烧录后自主固件的未采集历史不当作本轮可审计PCM源时长或成功，不据此报IOB通过。

失败完整保留于coupler-iob-rf-20261121-r1/round-01及round-01-driver.log，不覆盖、
不补造control-result。本次修正pcm_profile与离线reader的显式coupler版本，默认
301/305不变，所有媒体/安全/布局/原门禁继续核查。198相关工具测试通过；实际两
冻结manifest的完整当前CLI预检已到达独占Session入口，主动拦截在开串口/复位之前，
见full-real-build-preflight.json/log；这是Host预检，不是硬件或RF通过。

后续使用acquisition子目录接续**尚未开始的首次正式采集**，prepared-from仅接受
这个精确pre-UART退出2/无trigger/无campaign/双端资源静止的准备记录；不重烧已核
验同一SDK。原precontrol引用并校验同boot/同实际RF配置和SHA，注明它与实际采集
之间存在准备等待、背景平稳/校准未证明。不增加媒体窗口或无线试次。任何已开始
媒体试次失败均不能走此入口。其后仍按原四轮/两角色各2轮/每轮两窗口/0无线重试。

后续309候选写入改复用已验证串口flasher，--coupler-rf才允许301/309音频且逐字节
哈希限定两份9ec候选及对应FWPKG（含原RAM loader）；普通设备范围、其它iso_probe
文件和参考树保持。原应用精确恢复仍用既有SWD驱动/整区读回，未减少恢复范围。
当前无媒体RF包或唯一封装结论，所有旧失败/高目标/AUTO/M0～M5仍未完成。

准备统计纠正：原round-01在CLI exit2后按原finally路径还完成了一个post安静
control，故实际是pre/post各1048576复样本、媒体窗口0。先前“仅pre”的阶段描述
低估了control数量，原数据/FAIL保留。首次接续在开端口之前被“必须只有1记录”
的过严准备guard拒绝，同boot/RF配置及pre SHA均实际一致；无新采样或正式复位。
现按用途只允许pre或pre/post完整控制集，任何media记录仍拒绝复用，新增实际
选择器反例并用原始两控制记录验证通过。acquisition目录保留该预检失败；
normal-iob子目录接续未开始的原四轮。未增加/挑选媒体试次，不改参数/固件。

### 2026-11-21 已实际执行正常IOB＋耦合口被动IQ，封装疑点尚未结案

判读工具/说明提交be16d281。固定四轮实际前两轮（两种G/T），第二轮G301 event298
原生LATE后停止，后两轮未执行、0 retry。八段源first-last2.989968～3.060107s，
40s只观察；正式1306/消费1289/STOP尾取消17/补零1059，原完整质量FAIL保留。
四份完整IQ各0.524288s，无削顶；第二窗口使用退休后journal START历史输出，
不能算活动第二代源采样，原结果不改写，也不据无同步候选判无发射。
实际SED同步字独立获取、标准事件种子连续解扰后，19去重控制头CRC12、7密文数据
CRC24通过并独立标量复核；同包TX/RF/RX join0、MIC/解密/标准BODY线上语义仍未证明。
7数据包LQI MCS8，与SED预期MCS10不一致；原库fill_txpd+0x9a写TXPD18低6位=2，
本轮有界描述符也为2，下一核清逐包模式/预算，不能凭SED安装说8PSK3/4已执行。
长度327与native323+MIC4相符仅线索，不盲加链接态2B或RX skip。align4等保护保留。
309原应用已整区回读恢复、301恢复原候选、E310原生产配置/owner已恢复；详见
coupler-rf-evidence.md与coupler-iob-rf-20261121-r1/restoration.json/seal清单。
高格式低时延/AUTO/安全恢复/SLE/逐补零/校准E2E/第三方/长测与M0～M5保持ACTIVE。

### 2026-12-13 方格原厂单播的 324 B 判别

本节限定为 FT1、2 MHz GFSK、CRC24、320 B PCM 单段。使用 T/XS 10002-2025
V2.2.0 §6.3.2、§6.4.1.4 表 4、§7.3.3.1/.3、§9.3.1.3 与附录 F。
本机 PDF SHA-256 为 `2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`。
FT1 的 40 bit A3 含 12 bit CRC，不带 LQI。其 11 bit 长度表示数据与可选 MIC，
不含 PHY 数据 CRC。同步帧分段字段的 N 仅计分段有效数据。完整性计算输入中的
数据长度另按不含 MIC 的范围解释。附录 F 的两组公开例子均覆盖 17 B，
加 4 B MIC 得 21 B。逐项复算了 4 个完整性块、3 个计数块及最终发送字节。
这里没有使用实板会话秘密，也没有对设备帧做 MIC 验证。

| 边界或假设 | 结构 | 长度 B | 证据 |
|---|---|---:|---|
| RX_LEAD 方格 G 首个 Host 下交 | A4 类型 1、句柄及长度 4、PSN 和 SDU 信息 4、斜坡 320 | 总 329，DLI 长 324 | 400 B 记录中偏移 68 开始的 329 B，PSN 0、PB/TS 0，逐字节符合 |
| RX_LEAD 方格 G 控制字段 | 两次 AP0 的 H=0，双向 MIC 使能 | 最终 TXPD 未取得 | 非原子，不能外推到具体带载包 |
| RX_LEAD 309 T 首四笔 | 业务 320，描述符 +24 的长度 324，+4 保持四字节对齐 | 324 | 原生装载和回读，未关联空口 |
| RX_LEAD 309 T 非空 RXPD | 78 个错误，原始长度半字的高 11 位 | 324 | 原生准入 0，未交付拆头 |
| TX_WIRE 另一轮 RF | 复取 28 bit A3 的长度与标志，10 视图去重后 9 个数据 CRC24 符合 | 324 | 仅有限带宽原有报告，唯一 PCM 关联 0 |

同期启用 MIC 与某一包实际有 MIC 要分别判定。按标准链接态周期单段，
不含索引的下限为 2 B 的 PDU 顺序号及事件组、2 B 的分段与长度、1 B 的组内
SDU 编号，加 320 B 业务。控制面与数据面复用时另加 2 B 类型索引。
下表由真实 audio_iob_periodic_extent_get 和 audio_iob_gfsk_airtime 计算，
再按字段独立核算。表中空口时间为单个帧的模型值，含前导、同步、A3 和 CRC24，
未计收发间隔、反馈、重传、Host 和播放等待。

| 解释 | A3 长度，无 MIC／有 4 B MIC | 时长 µs，无 MIC／有 MIC | 在 324 B 且 MIC4 下最多容纳的业务字节 |
|---|---:|---:|---:|
| 纯 320 B 算术对照，无链接态字段 | 320／324 | 1338／1354 | 320 |
| 标准链接态周期，省略条件索引 | 325／329 | 1358／1374 | 315 |
| 标准链接态周期，带条件索引 | 327／331 | 1366／1382 | 313 |

**已排除的解释**是在一个 324 B A3 数据区里同时装下完整 320 B 和上述
标准链接态周期单段字段，即使 MIC 取 0 也放不下。原厂内部 H、DLI 长度与
TXPD 的相同数值无法证明帧格式相同。不能据此判定具体缺哪个字段、是否分片、
私有适配方式、0x8010 原因或实际包归属。保留 align4、原节点恢复、EM 重叠
和所有权保护。没有修改 P₀ 前置区、增加 RX 偏移或更改线上格式。

离线复现使用 Python 3.12.16、cryptography 50.0.2（后端含 SM4）和 GCC 16.2.1。
从仓库根设置下列变量。分析工具只读归档，不采集或登录 E310。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio/hi3372-public-length-20261213
py="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
"$py" -B "$p/ft1_lengths.py" | cmp - "$a/lengths.json"
PYTHONPATH="$p" "$py" -B -m unittest test_ft1_lengths
sha256sum -c "$a/inputs.sha256"
```

输出 `lengths.json` SHA-256 为
`a2c5eb351fbc76efd8c8cdbe09de1806474b31210cdb7fb8d39fc20d4bce4123`。
系统 Python 后端缺 SM4 的失败在 system.stderr，未产生通过报告。边界测试 4 项，
全套互通工具 416 项、配套 70 项及 Tcl 回放通过。没有新构建 SDK 或新增实板轮次。
