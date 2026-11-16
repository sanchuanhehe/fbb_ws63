# 周期同步适配体与正式交付的 C 契约

当前里程碑建立在 `9148d3d8` 和 `dd5edbb9` 的责任核查、两板首包证据之上。完整 goal
仍为 ACTIVE。本节区分已实现的标准 C 数据链和尚未启用的 WS63 标准帧入口；不改变
现有 320B/10ms、缓存、r1、2ms、credit、时隙或高格式低时延/AUTO目标。

## 边界与唯一所有者

```text
纯业务 SDU（应用仍不填头）
  → 已知负责软件适配的 Controller adapter
  → audio_iob_periodic_frame_encode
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
保存唯一固定池副本；应用回调只由poll发出，借用至回调返回。

没有修改原 r1 准入和本地截止策略；完成元数据、投影与数字播放时间轴保留原语义。
`audio_rx_info.reference_us` 未被挪作到达时间。SDU字段校验本身不提供时钟校准。

## 验证范围

| 层次 | 本轮实际结果 | 边界 |
|---|---|---|
| codec实际 C | 262144组 N/分段/SDU字段组合；固定向量、精确长度、保留位、模式、别名及零副作用通过 | 不执行Controller/DMA/MIC |
| 原周期重组实际 C | 1/2/3片、缺片、乱序、重复、冲突、错误编号、慢回调、满队列、r1边界、STOP及旧代次通过 | 固定几何；未声称通用变长分片 |
| 正式core/应用/sink实际 C | 两种角色数据模式，各8个320B SDU；共16次正式回调及16次逐字节消费；组/序号回绕、输入复用和STOP/START/RELEASE通过 | Controller身份、传输、时钟和控制完成为主机夹具；未执行真实TX退休 |
| 独立Python→实际C | gcc编译原codec后，ctypes使用手工标准向量验证；错误输入及输出原子性通过 | 无设备、无QEMU |
| 完整主机回归 | 818/818与1440池819/819，ASan+UBSan | 不是物理源时长/硬件长测 |
| 工具回归 | 1193项通过 | 不以工具pass改写原硬件FAIL |
| SDK | secure320及原MEDIA控制各node1构建通过 | 409组件输入与最终模型一致；两个profile各39个ALLOC段地址/大小/内容及bin/sign与旧镜像相同，新入口未被引用 |
| 本轮硬件/QEMU/RF | 未执行 | 原75场景35PD构造执行、dd5两角色结果分别保留，不升级其范围 |

测试实际执行编码→拆头→原重组→正式回调→数字消费，并在push返回后覆盖输入body，
验证回调/消费只得到完整纯PCM。测试不附加私有IB头或PCM CRC。每个接收字段均来自
测试传输的标准适配体，旁路记录不参与决策。这比仅验证内存头字节更进一步，但仍不足
以证明 WS63 空口确实采用该布局。

## Host上游核查的后继

`audit_iob_abi.py --framing-only` 新增实际 `gle_hci_acl_data_send2tl`，现在11个固定
Host/Controller section。该函数读取 ACB 数据长度/credit、构造HCI handle/PB和长度、
复制业务片，再调用 `api_h2c_write`。这些 HCI 字段不是3字节同步适配体，不能把
`gle_hci_sync_data_send` 当作现成标准ISO codec。

新证据位于 `abi-periodic-body-input-20261116-r1/`，Host与Controller哈希仍与既有
版本一致；检查改变HCI长度位置、transport selector或ACB credit调用的反例均失败。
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

构建原命令见 `periodic-body-builds-20261116-r1/commands.json`；两控制profile未更改
实际无线参数。最终主机结果为 `periodic-body-models-20261116-r3` 与
`periodic-body-pool1440-20261116-r1`；早期通过版本保留，不冒充最终源验证。
源码、独立向量测试、命令、日志、镜像/ALLOC比较与ABI证据统一封存于
`periodic-body-software-20261116-r1`；提交号见其 `release-binding.json`。

下一原生接入必须先明确：标准头及 SDU字段由谁生成、哪些外层已由硬件处理、接收
在哪个边界得到字段。若采用软件适配，需在原唯一Controller owner同时处理实际帧
起点、align4、块界/MIC、长度换算、原地址恢复和安全退休；完整开销再接既有planner。
若硬件负责则配置/读回并消费其真实身份，不能重复填头。没有这个门禁，不往当前
EM原地址前写值，不把纯PCM伪装成framed输入，不改wire、r1、缓存或credit。

本轮没有重解释既有PDU预算单位，也未机械替换旧+7；其与完整实际封装的统一仍是
后续接入项。最终WS63正式标准身份/分段重组、真实PHY安装、AUTO、安全恢复、持续
PCM、高格式低时延、普通SLE、第三方及M0～M5仍未完成。E310按用户选择保持接23121309。
