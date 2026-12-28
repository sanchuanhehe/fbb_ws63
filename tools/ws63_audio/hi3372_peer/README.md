# Hi3372 PCM 互通工具

### 父链保护模式

按下节设置 PYTHONPATH 后运行
`python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --protection-request`。
只读取 hi3372-negotiation-rom-20261217 两次指令回执、旧 CDC1 部署、隔离记录、
方格 SDK 的签名 bmic 与符号、两端 ROM 表。输出 JSON 中的模式掩码是条件推导。
协商、MIC 和 PCM 的未测值保持 null。不访问设备或运行 `read.sh`。
用 `python3 -B -m unittest test_observe_3372.ProtectionWitness test_iob_control_evidence.Selector`
复核只读边界。实板时先核对镜像与无活动父链，Tcl 新增目录只允许 retired 读取。

### 只读核对算法选择

仓库根目录使用 Python 3，设置 `export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。
执行 `python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --ccm-selector`。
输入为 `hi3372-ccm-boot-code-20261216/session.log`、配套签名 bmic 和符号表，
以及 309 ROM、AC1 和 PARENT_IV 两组 ELF 与应用回读。输出 JSON 包含指令对应的
取值、位域和初始表，不接受活动密钥或报文。可用 `--export 新目录` 保存 8 段代码 ELF。
运行 `python3 -B -m unittest test_iob_control_evidence.Selector` 检查边界。
两条命令均不操作板卡、调试器或接收机。缺少私有材料时保留未测。

此处适配 Hi3372 headset SDK 的 `demo_bmic_rx`。当前冻结的 r4 是主动发现阶段的 ACPU 候选。蓝牙及 DSP 镜像沿用板上版本，所有协议结果按所到达的接口分别记录。

## 构建和输入

在 WS63 仓库根目录运行。依赖同一发布包的 headset SDK、相邻 microphone SDK 所附公开 discovery API 头、SDK 的 BiSheng 工具链和 Python 环境、rsync、CMake、make、ccache，以及 SDK 随附的应用签名工具。指定尚不存在的输出目录。构建器复制 SDK 至临时目录并复用只读编译器，签名 ACPU 后逐字节核对签名包中的应用正文，保存 ELF、map、原始应用、签名应用、构建日志和 SHA-256 清单。构建和离线解码均不访问设备。

```sh
~/.hs-fbb/venv/bin/python3 tools/ws63_audio/hi3372_peer/build.py \
  ../hi3372/headset artifacts/ws63-audio/hi3372-peer-rebuild -j 12
nm -S artifacts/ws63-audio/hi3372-peer-rebuild/application.elf | rg ' hi3372_pcm_record$'
python3 tools/ws63_audio/hi3372_peer/read_record.py /path/to/full-record.bin
```

### 重放已退休的 HCI 跨核邮箱

`hci_mailbox_evidence.py` 使用 Python 和现有 Hi3372 快照读者。输入为两份含代码身份及前后环头的通道 1 读回目录，以及对应的 392 B HCI 记录。输出是匹配位置、读游标、可追溯记录数和命令状态 JSON。工具只读取文件，无烧录、复位或设备访问。反向环是有限残留，缺少匹配事件只描述可解析区间。原始环可能含其他连接数据，保存在有权限限制的 `artifacts/` 下。

```sh
d=artifacts/ws63-audio/hi3372-hci-mailbox-20261206
r=artifacts/ws63-audio/hi3372-peer-air-standard-fixed-20261206-r2/observed-3372
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/hci_mailbox_evidence.py \
  "$d/fangge-retired" "$d/fangge-reply" "$r/native-controller.bin"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

方式 1 原厂对照使用 `--vendor-fixed`。可以从同一次主核退场读回取得两环，此时两个目录参数相同，环文件分别带 `tx-` 和 `rx-` 前缀。工具要求组配置和同组 `0x2804` 请求各自唯一出现在已退休的正向后缀，反向完整回执与 Host 入站和退休快照逐字节一致，且两个方向均按配置、删除排序。无法完成关联时退出 1。Host 成员登记、资源清退及标准组门槛另用 `compare_native_parent.py` 判定。

```sh
d=artifacts/ws63-audio/hi3372-mode1-vendor-mailbox-20261206/retired-recovery
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/hci_mailbox_evidence.py \
  --vendor-fixed "$d" "$d" "$d/native-controller.bin"
```

`audit_controller_open.py --include-xts --host-group-completion` 另在 bmic 的 `hci_ingress` 输出固定签名镜像中的 IPC 77 接收回调、HCI 类型 `0xa1` 分派、ISO 描述项和成功解包后的 ROM 消息号。该项离线读取，不访问设备。要在已冻结的两板控制试验中查看运行期 AP2 状态，可在已使用 `--service-elf` 和 `--announcer-trial` 的 `observe_3372.py` 命令增加 `--bcpu-status-window`。它复用原有的一次正常复位，在主核恢复运行后对 AP2 采样 24 次。首个已鉴权且运行的样本额外读取 `DMCONTROL`、`HARTINFO`、`ABSTRACTCS` 和 `SBCS`，只恢复探针的 DAP 时钟及地址游标。结果进 `observed-3372/normal-restart.log`。`BCPU_ACCESS` 是调试能力探测，实际执行 HCI 指令需要另外取证。

## 实板发现入口

实验人员先让已核对身份的 WS63 开启广播，再让已部署候选的 Hi3372 正常启动。临时 SDK 副本中的原 LiveMic UX 在申请产品无线所有权前返回错误。r4 直接注册本机设备与发现回调，调用 `enable_sle`，并等待实际 enable 回调。它通过 `sle_set_seek_param` 设置 1M PHY、主动扫描、无名单过滤、间隔及窗口各 800 × 0.125 ms。启动扫描回调成功后观察两秒，调用 `sle_stop_seek` 并保留停止完成回调。源与汇均不提交配对请求。每个异步门槛单独记录两秒回调等待，对应的状态和错误码均保留。

r3 仅作历史构建。原厂 BMIC 的 `bs_central_start_pair_impl` 在已有配对设备的分支上会调用 `sle_remove_paired_remote_device`，停止配对流程另有删除设备记录的分支。r3 未部署。r4 的启动路径完全使用原生 discovery，保留既有绑定。该库的 `enable_sle` 会从原厂保存的状态恢复密钥。本候选不读取或输出密钥。r3 的原 BGS RX 转发会先解析本地名称／厂商数据，再将原始公开信息的指针和长度独立交给 UX。旧 UX 的厂商筛选不适合作为标准扫描成功条件。

r4 用同包 microphone 侧补发的公开头文件 `sle_device_discovery.h`，SHA-256 为 `a6b8a403b949609c8a7a13efe09dac1b72c2d44c6fdf6f9b297a80a345cf0961`。实际运行库始终是 headset `libbth_gle.a`，本版 `sle_srv_dd.c.obj` SHA-256 为 `e6d434b04f3fa77257eb49180baf5a1936ca0c7463aed97e7d41141f647ea2c7`。已核对回调表 32B、参数 20B、结果 24B，事件、地址类型/地址、RSSI、数据状态、长度和缓冲指针偏移分别为 0、1/2、15、16、17 和 20。r4 的 ELF 中实际调用位置见 `native-seek-r4/seek-entry.asm`，底层对象与反汇编见 `bgs-seek/`。

扫描回调按地址类型、原始 SDK 地址、事件、数据状态、长度和字节去重。最多保留 8 种记录，以及重复、非法和溢出计数。窗口结束后由 AT 或 SWD 读出。快照 v1 为 2236B，v2 为 2252B，v2 27 个 32 位小端字段之后是 8 个 268B 槽。解码器保留原始字节及状态，复用已有公开信息 TLV 解析器。属性分片、API 接受和广播接收各自归档。r4 未发起 SSF 管理服务发现、配置或媒体。

`AT+PCMPROFILE` 查询 SSF 配置中记录的 codec 数量和属性。返回值、长度和未填写槽分别保留。记录中出现 codec ID 0 不能证明发送能力。SDK 的 stock 音频流配置联合体公开的是 L2HC 参数，本版 `ssf_as_get_codec_payload_len` 对 codec 0 返回 0x80006003。

## PCM 能力编码与主机边界测试

`capability.c` 复用 WS63 的 PCM 格式准入与 T/XS 30003 表 28 能力编码，为已安装的 0x101a 或 0x1020 只读属性准备不可变值，经本版 SDK 的 `bs_sle_ssaps_send_response` 回复。调用方负责实际实例、条目身份、鉴权、响应退休及会话生命周期。r3／r4 未启用可运行的 PCM 后端，因此未注册这两个能力属性。主机测试用 SDK 公开原型替身截取最后一次回送，覆盖真实编码、事务错误、端点不匹配、授权和错误格式。运行命令如下。

```sh
sdk=../hi3372/headset
audio=src/application/ws63/ws63_audio
peer=tools/ws63_audio/hi3372_peer
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
   -I"$sdk/include" -I"$sdk/protocol/bt/host/include/sle/sle_service" \
   -I"$sdk/include/middleware/services/bts/common" -I"$audio/core" -I"$audio/include" \
   "$peer/capability.c" "$peer/test_capability.c" "$audio/core/audio_device_info.c" \
   "$audio/core/audio_service_wire.c" "$audio/core/audio_pcm.c" -o /tmp/hi3372-capability-test
ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-capability-test
python3 -m unittest discover -s "$peer" -p test_record.py
```

## 已保存的构建证据

### 在耦合器 WS63 上观察跨芯片发现窗口

下段为早期发现窗口的写入要求。后续媒体窗口若获准沿用原应用，需按
对应计划同时验证原部署回执与当前独立整区读回，不能重填当轮写入记录。
方格诊断、公共端点和验证入口的分层见 [SDK 接入边界](../../../docs/ws63_audio/sdk-boundaries.md)。

`observe_309.py` 仅操作 WS63 23121309，要求已有本轮 `flash309/metadata.json` 和整段读回的 `readback309/result.json`。冷启动前还会读取同轮 `readback309/application.bin`，核对整段 SHA-256、签名应用长度及哈希、末扇区的 FF 填充和实际擦除区间。刷写和观察按应用和 FWPKG 的完整 SHA-256 成对校验。保留标准广播固件（应用 `91626ed1…`）和以旧地址 `1175a496ea17` 为目标的查询固件（应用 `74454d1e…`、包 `e1ac4c86…`）。与方格候选当前实测公开地址 `eeef339b8d5c` 对应的是应用 `84546380…` 与包 `7dbbd920…`。运行前应确认 Hi3372 已安装经过核对的发现候选，309 已结束上一轮活动。工具通过原有调试器对 309 施加一次 nRESET，在独立的 115200 串口保存复位前后原始数据，随后观察 30 秒。输入为该实验目录和一个全新的输出目录。需要 pyserial、本机 hs-openocd、309 串口及 J-Link。每轮保存原始 UART、复位日志、主机时间与哈希。遇到适用的 SDK 启动广播请求时原子写入 `announce-request.json` 供 Hi3372 协同启动。实际广播使能与跨板收到的地址和字节仍分别核查。该命令不烧写固件。

```sh
python3 tools/ws63_audio/hi3372_peer/observe_309.py \
  artifacts/ws63-audio/hi3372-peer-air-20261205-r1 \
  artifacts/ws63-audio/hi3372-peer-air-20261205-r1/synchronized
```

将同一轮 native seek v2 快照与 309 从本次复位边界开始报告的标准广播逐字节关联。工具读取观察回执和原始 UART 并校验哈希，按 SDK 原始地址及地址类型匹配，分别输出匹配的广播槽和扫描响应槽。输入缺失、扫描未完成、溢出及没有匹配各自保留原因。此命令只读取本地文件。

```sh
python3 tools/ws63_audio/hi3372_peer/compare_discovery.py <309观察目录> <Hi3372原始快照.bin>
```

`artifacts/ws63-audio/hi3372-peer-sdk-20261205` 存放 stock 构建日志和三次候选构建。r1 的通用 SSF discovery 缺少 `saf_cdsm_encode_adv_data`。r2 链入同版本 SAF 并调用通用 SSF enable 后仍有未解析符号，详见其 build.log。r3 经 stock BMIC/BGS 单一所有者完成 ACPU 构建与签名。r4 原生 discovery 候选的签名应用 SHA-256 为 `07bf12e12644d3fbd57ff553b2bb2aace77eda0432a2cf6edf193b9f30d8cadd`，存于同目录的 `native-seek-r4`。其余未实际执行的阶段包括标准音频服务的实板读写验证、ISO 协商、正式 PCM 提交与接收、数字消费及资源退休，各阶段需分开验收。

## Hi3372 单应用 FOTA 离线制包

`fota.py` 需要 Linux、Python 3 及本机 headset SDK。它在临时目录运行 SDK 原版 LZMA 和制包工具，接受已冻结的应用镜像或带哈希的完整 ACPU 分区备份，输出独立目录中的产品升级包、构建日志和完整性校验 JSON。它不访问设备。命令、实测哈希、签名模式及板端准入条件见[产品 FOTA 记录](../../../docs/ws63_audio/hi3372-hid-fota.md)。

## 原厂 BMIC 与 309 的单次发现窗口复核

`stock_window.py` 离线复核 2026-12-05 的一轮原厂 BMIC 扫描。运行时仅需 Python 3 和保留原相对目录的证据。输入包括已回读的 309 签名应用、对应 ELF 和 DWARF 布局、两次 AP1 快照、两板 UART、Hi3372 原应用备份及公开广播回调观察日志。脚本不打开硬件。以下命令将 JSON 写入这轮实验目录。

```sh
python3 tools/ws63_audio/hi3372_peer/stock_window.py artifacts/ws63-audio \
  > artifacts/ws63-audio/hi3372-peer-air-20261205-r1/stock-scan-window-r1/stock-and-309.json
python3 -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_stock_window.py
```

退出码 0 表示证据身份、内容与观测窗口校验完成。`ws63_retired` 给出 309 交给广播栈的字节和广播回调计数，`target_reports` 给出原厂 Hi3372 回调中的匹配数量。`cross_board_discovery` 单独给出跨板结论。任一文件或快照不匹配时退出码为 2。

## Hi3372 主动连接耦合器板

独立开关 `--connect-309` 在正常 Hi3372 扫描结束后发起一次原厂 SLE 异步连接。默认发现构建保留原行为。构建、解码和主机测试只访问文件，运行本候选固件会发起扫描、连接和断开。

```sh
~/.hs-fbb/venv/bin/python3 tools/ws63_audio/hi3372_peer/build.py \
  ../hi3372/headset artifacts/ws63-audio/hi3372-native-connect-rebuild --connect-309 -j 12
nm -S artifacts/ws63-audio/hi3372-native-connect-rebuild/application.elf | rg ' hi3372_pcm_(connection_)?record$'
python3 tools/ws63_audio/hi3372_peer/read_connection.py <connection-record.bin>
```

沿用 r4 的原生扫描所有者。设备使能前仅注册一次连接回调表。启动与停止扫描均须收到成功回调，已接收的报告全部静止、无溢出。仅当同一份完整 native report 包含 309 的 public 地址（SDK 顺序 `026300000002`）、0605、0606 和表 89 的基线双向用途时发起连接。用共享的标准 TLV 解析器处理字段顺序、容量、保留及冲突检查。该目标当前将这些信息放在同一份广播，扫描响应另含名称。表 89 只用来选出目标，PCM 能力仍待 SSAP 查询。

`sle_srv_cm.c.obj` SHA-256 为 `89bcbab6edc36d53308beedc2fe34d30573d310c2506eee053cbe554961cc59c`。其中 `sle_connection_register_callbacks+0x30` 至 `+0x3e` 复制 72 字节回调表。`sle_connect_remote_device+0x76` 调用正常连接请求 `sapi_gle_connection_request`。`sle_create_connection_cancel+0x12` 调用 `sapi_gle_connection_cancel`。注册函数、连接状态与配对请求槽的布局按本机库校验。连接适配使用同版公开 `sle_connection_manager.h`，输入哈希记录在 manifest。已接连接的配对请求返回 SDK 的 REJECT，本候选没有创建、遗忘绑定或写密钥的入口。

同址隔离试验中，WS63 的已知对端服务端构建增加 `--device-server-address 026300000309`，方格同一构建增加 `--target-309-address 026300000309`。两端采用 SDK 字节顺序。旧地址仍为默认值。方格在扫描筛选、连接、回调和断开中共用新地址。独立分析器只对已固定签名的两端组合接受该地址。构建和离线验证不操作设备。部署分别复用 309 应用烧录与整区读回、方格 P2 签名加载器和前任完整 B4 读回。

每次启动只允许一次本地代次 1。5 秒内未收到已连接回调则发出取消请求。正常连接保留 1 秒再请求断开，远端先断立即结束。SDK 回调没有尝试代次，按单个已发起事务、实际地址及回调中的连接号匹配，其中连接号 0 有效。取消后来的同地址已连接回调立即触发一次断开。取消或断开 2 秒仍未收到断开回调时，保留未确认状态、回调所有权和时间超差，禁止下一次尝试。该记录不授予鉴权、PCM 或资源退休通过。

`hi3372_pcm_connection_record` 为 96 字节的小端 v1 快照。读回工具分列原生操作返回值、实际回调次数、连接号、回调地址、generation、断开原因及收尾超时。未调用的 API 返回值为 UINT32_MAX。用 `slot` 定位同一启动的 v2 扫描原始记录。部署后须同 309 的本次连接请求、对端地址及连接回调分别对账，两个芯片的连接号或代次各自独立。

```sh
sdk=../hi3372/headset
peer=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$sdk/include" -I"$sdk/include/osal" -I"$sdk/include/middleware/services/bts/sle" \
  -I../hi3372/microphone/include/middleware/services/bts/sle -I"$audio/core" -I"$audio/include" \
  "$peer/test_peer_connect.c" "$audio/core/audio_device_info.c" "$audio/core/audio_service_wire.c" \
  "$audio/core/audio_pcm.c" -o /tmp/hi3372-peer-connect-test
ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-peer-connect-test
```

主机运行真实 C 的筛选和连接状态转换，原厂 API、时间与回调由夹具提供。覆盖错误地址、截断、缺服务或表 89、单向用途、失败扫描、拒绝、超时、迟到、错误连接号、远端先断和断开超时。实际 SDK 构建、签名镜像、反汇编及四个原厂库的身份见 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-connect-309-r1/`。本轮没有烧录，本候选的跨芯片已连接回调与后续服务交互均待实板验证。

## 准备直接烧录的扇区及核对读回

`flash_span.py` 只读本地文件，依赖 Python 3 和同目录的 `fota.py`。输入为已识别方格板的完整原 ACPU 分区、签名候选及冻结的候选 SHA-256。它复核两份镜像头和正文摘要，把候选最后一个扇区内超出签名镜像的字节从原板备份复制回来。输出含候选和原始的完整擦除范围、物理偏移、大小和两个摘要。工具本身不连接探针、擦写或复位设备。

```sh
root=artifacts/ws63-audio
backup="$root/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin"
candidate="$root/hi3372-peer-sdk-20261205/native-connect-309-r1/application_signed.bin"
hash=bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec
python3 tools/ws63_audio/hi3372_peer/flash_span.py "$backup" "$candidate" "$hash" \
  --prepare "$root/hi3372-connect-nor-span-rebuild"
```

写后以同一输入运行 `--compare candidate --readback 路径`，恢复后使用 `--compare original`。每个读回文件必须是从物理偏移 0x2d000 开始的完整操作区。可以多次指定 `--readback` 分别核对独立读回文件，采集路径、缓存状态与复位回执需由设备操作日志证明。读取长度或任意字节不同即失败。

同工具关闭新开关后，在 `native-seek-r4-default-check-1/` 重建。应用原文及签名文件均与冻结 r4 的 SHA-256 一致。新候选签名 SHA-256 为 `bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec`。本 ELF 的连接记录地址为 `0x60006c34`，原始发现记录为 `0x6000e598`、2252 字节，换固件后按新 ELF 重查。

## 方格 P2 双线 RomBoot 握手

Linux 上运行 `rom_handshake.py` 只使用本板固定物理口的 CH340，依赖 Python 3 标准库。先释放该串口并与 HSLink 操作者协调复位时机。默认由外部操作者在 `armed` 出现后进行一次已确认的整芯片复位或 SW1 冷启动；也可用 `--at-reset` 在同一串口先发送一次原厂 `AT^RESET` 请求。AT 请求是否真正导致复位需另有回执。两种模式都只发送固定的 18 B RomBoot 握手，发送 loader、写 Flash、改变设备 NV 的字节数均为零。收到有效应答后目标可能停留在正常下载入口，试验结束须核对或恢复原应用运行。

```sh
python3 tools/ws63_audio/hi3372_peer/rom_handshake.py \
  artifacts/ws63-audio/hi3372-peer-profile-20261205/rom-receiver/dual-2ms-r1 --seconds 30
python3 -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_rom_handshake.py
```

输出必须是新目录。每 2 ms 按主机单调钟安排一次，串口驱动待发送队列未空、超期或两次写入距离不足时跳过相应机会，不追补。记录 `pre-arm.uart`、`rx.uart` 原始串口、`times.json` 主机时间戳和 `result.json`。退出 0 需要12 B 目标应答的帧头、类型、长度、CRC 和结果 0x5a 同时成立。原样回显请求、应用启动文本、拒绝码和未知结果不能通过。成功表明设备应答了握手，签名 loader 及 Flash 操作仍须分别验证。无逻辑分析仪波形时，主机写间隔及 TIOCOUTQ 仅限定主机发包行为。

## 通过厂商 RomBoot 装载签名 RAM loader

`rom_loader.py` 使用方格 P2、Linux 和 Python 3 标准库。参数为 SDK 的签名 loader、全新证据目录和 1～60 秒的握手等待时间。工具会在打开设备前检查 30,720 B 镜像长度及 SHA-256，保持同一个 P2 文件描述符直到加载结束。见到 `handshake/armed` 后由操作者按已约定方式启动板子。该工具不切换电源、不复位，不发送 NOR 擦写命令。成功后板子会运行厂商下载服务。

```sh
python3 tools/ws63_audio/hi3372_peer/rom_loader.py \
  ../hi3372/headset/interim_binary/socmn2/boot/loaderboot_signed.bin \
  artifacts/ws63-audio/hi3372-loader-cold-repro --seconds 60
python3 -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_rom_loader.py
```

本轮的 RomBoot 成功应答与实时 YMODEM 接收请求 `C` 是传输前置条件。镜像经过 30 个 1024 B 数据块传入 RAM。阶段成功须同时取得块确认、CRC 正确的加载完成应答（实测 `5a a5`）及顺序正确的 UART 初始化、Flash 初始化、JEDEC `0x1760c8` 消息。输出含原始握手、加载阶段收发字节和结果 JSON。2026-12-05 已用方格板完整 278 B loader 接收记录复放验证，证据在 `hi3372-peer-profile-20261205/rom-receiver/dual-2ms-loader-r1/`。首次集成运行（`pmu-dual-loader-r1`）已收到同轮握手和接收请求、发完数据，但原程序在第二个结束 ACK 处提前退出。修订版在该处接纳实板出现的两个 ACK，随后独立核对接收请求、终帧、启动文本和厂商结果。应按同一轮保存的整体结果判定加载成功。

## 通过签名 Loaderboot 导出指定 Flash 区域

`loader_upload.py` 使用已在方格板 RAM 中运行的原厂签名 Loaderboot，发送 BurnTool 的 0xB4 导出请求，接收并校验 YMODEM 的头、序号、反码、块 CRC、声明长度、结束帧及最终应答。需要 Linux、Python 3 和已有 P2 下载会话。工具不复位或写 Flash。

```sh
archive=artifacts/ws63-audio/hi3372-peer-profile-20261205
python3 tools/ws63_audio/hi3372_peer/loader_upload.py header \
  "$archive/original-acpu/first-sector.bin" "$archive/rom-receiver/loader-header-repro"
python3 -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_loader_upload.py
```

命令接受 `region expected out`，expected 为同一窗口的既有可信字节，out 为新目录。`header` 导出物理偏移 0x2d000 的首个应用扇区（4 KiB）；`app-span` 导出从该处开始的冻结 280 个扇区；`fota-sector` 只导出物理偏移 0x670000 的单个 4 KiB 扇区。与 expected 逐字节相同时才返回 0。原始串口、协议结果及完整读回文件保存在本次输出目录。读取另一份文件作原件比较前应独立核对它来自同一块板。

在原厂 `fbb_burntool` 的 `1e38b51`，`Channel.h:211` 和 `WifiBurnCtrl::StartUpload` 将字节长度与文件地址按此顺序写入小端 18 B 请求，以 CRC-CCITT 校验。板上已接受的签名 loader（`17bdfb240dc2…`）在对应文件偏移 0x167c 处以 0x70800000 检查地址和长度上限，并将原地址交给导出路径。工具用 0x70000000 加物理偏移选择该板 NOR 的 XIP 窗口。头部模式的结果可与独立 SWD 备份交叉验证。Flash 导出与应用擦写为分开的协议操作。

### 已加载原厂 RAM loader 后的固定区写入和读回

`loader_download.py` 仅支持方格板 P2、既有 115200 波特率和两处已核对的区域。依赖 Python 3、同目录的串口传输与镜像校验模块。离线制包还需 headset SDK 的 `tools/pkg/packet_create.py`。先通过上一节的只读 B4 导出比对。执行写入前应确认仍在同一次已完成握手的原厂 loader 会话中，其他 UART 观察者已经释放 P2。

参考实现为本机 `../fbb_burntool` 的 `1e38b51`。Hi3372 使用 `WifiBurnCtrl.cpp` 的普通 IMAGE_TYPE_NORMAL 路径。同版固件包的两个条目是已签名 loader（type 0）与普通 Flash 内容（type 1）。`Channel.h::SEBOOT_DOWNLOAD_FLASHIMAGE` 的 D2 指令按序携带 XIP 目标地址、传输长度、扇区擦除长度、formal 和反码。普通 Flash 的 formal 为零。本工具只生成两个规定的范围。第 0 个 YMODEM 包按 `DataConvertor.cpp::ParseFwpkgInfo`、`WifiBurnCtrl.cpp::YmodemPrepareIntialPacket` 使用条目文件名、NUL 和十六进制长度字符串。后续 1024 B STX 包有块序号、反码和 CRC，逐包等待 ACK；SEBOOT 完成帧也校验 CRC。每次完整对账使用独立的 B4 请求。330X 加密镜像枚举、整片擦除和 NV/校准项均没有入口。

```sh
peer=tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-peer-profile-20261205
backup="$d/original-acpu/acpu-partition.bin"
app=artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-connect-309-r1/application_signed.bin

# 离线生成 install.fwpkg、restore.fwpkg 与 manifest。输出必须是新目录。
python3 "$peer/loader_download.py" "$backup" "$app" prepare ../hi3372/headset "$d/loader-packs-new"

# 设备操作：先核对已保留的 FOTA 状态，再实时读 0x670000 的 4 KiB。
# 整个扇区仍为 FF 时才写指定 ASCII 数据，完整导出比较，再写回 FF 并完整导出比较。
python3 "$peer/loader_download.py" scratch artifacts/ws63-audio/hi3372-debug-nor-readiness-r1/readiness.json "$d/loader-sector-new"

# 设备操作：用已冻结的安装包，先读原状，再写 ACPU，最后再次导出并逐字节比对。
python3 "$peer/loader_download.py" "$backup" "$app" apply install "$d/loader-acpu-pack-r2/install.fwpkg" "$d/loader-install-new"
# 如需恢复原应用，改用 apply restore、restore.fwpkg 和新的输出目录。
```

ACPU 的物理区域为 `[0x2d000,0x145000)`，D2 使用 XIP 地址 `0x7002d000`。冻结的签名候选为 1142976 B，同一传输的末尾保留原扇区 3904 B，共 1146880 B。恢复包使用原备份的相同范围。脚本校验原分区、签名候选、其中声明的正文哈希和产品头、厂方包目录 CRC、两条记录和全部内容。首次制包因原厂打包器以 rb+ 打开源镜像而停止，第二轮在临时目录使用相同 loader 副本，原 SDK 保持只读。第二轮的安装包 SHA-256 以 `b7ea9fec` 开头，恢复包以 `8269b071` 开头。

现场输出保存原始串口字节、各阶段事件和整段读回。FOTA 探针在写测试数据前实时检查全 FF；完成帧后若全长内容不匹配，仍执行一次规定的原 FF 恢复并保留失败。如果串口或接收状态不明，脚本报错退出。恢复时先重新确认原厂 loader 和同一区域的整个导出，再使用 `scratch --recover-from` 或 ACPU 的 `apply restore --verified-partial` 指定该次失败现场的导出文件。脚本会再次读取并匹配，地址与恢复内容均固定。应用启动和跨芯片连接另行验收。主机情景测试使用 `python3 -m unittest discover -s "$peer" -p test_loader_download.py`。

冻结的 Loaderboot 在 D2 数据接收路径中先输出诊断文字。`0x211bc–0x211ca` 打印 `Ready for download`，随后调用 `0x216b4` 生成带 CRC 的 SEBOOT 应答。进入 YMODEM 后，`0x21a7c–0x21a8c` 发送字节 0x43。工具在 35 秒内最多读取 2048 次、单个诊断行最多 256 字节，按 CR/LF 或 SEBOOT 起始符划定文本边界。收到有效成功应答后才等待 YMODEM 请求。在已证实的控制字位置，如果 C 的后面紧跟可打印字符，则继续读作诊断行。失败应答及损坏的 CRC 保留在原始 UART，并中止传输。

### Hi3372 客户端配对与远端主服务发现

`--discover-services-309` 复用 `--connect-309` 的有界扫描、地址及表 89 筛选和单次连接。在连接前注册本机 SSAP 客户端。连接后依次尝试原厂信息交换、正常配对/认证和远端主服务发现，观察 10 秒后沿既有路径断开。正常配对可能使原厂栈保存绑定。本工具只构建文件。实际运行候选才会发起这些无线操作。本地客户端、同一板的连接号和当前启动的代次一起限定回调。查询前须在本次连接收到正式成功的认证回调，已绑定分支另记录连接回调的 PAIRED 状态。没有本次认证回调会保留超时。

```sh
sdk=../hi3372/headset
peer=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
~/.hs-fbb/venv/bin/python3 "$peer/build.py" "$sdk" artifacts/ws63-audio/hi3372-native-discovery-rebuild --discover-services-309 -j 10
nm -S artifacts/ws63-audio/hi3372-native-discovery-rebuild/application.elf | rg ' hi3372_pcm_(connection|services)_record$'
python3 "$peer/read_connection.py" --services <services-record.bin>
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -DHI3372_DISCOVER_SERVICES \
  -I"$sdk/include" -I"$sdk/include/osal" -I"$sdk/include/middleware/services/bts/sle" \
  -I../hi3372/microphone/include/middleware/services/bts/sle -I"$audio/core" -I"$audio/include" \
  "$peer/test_peer_services.c" "$peer/peer_connect.c" "$audio/core/audio_device_info.c" \
  "$audio/core/audio_service_wire.c" "$audio/core/audio_pcm.c" -o /tmp/hi3372-peer-services-test
for case_id in a b c d e f g h i j k l m; do
  ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-peer-services-test "$case_id" >"/tmp/hi3372-peer-case-$case_id.bin" || exit 1
done
```

`hi3372_pcm_services_record` 是 144 字节小端记录。用同一轮 ELF 的符号地址读取，阶段、原厂调用返回、逐服务回调、发现完成和客户端注销结果分别保留。未调用项的状态值为 UINT32_MAX。回调只记公开 UUID 命中的句柄范围、服务数量、协商的 MTU/版本及认证事件是否带参数。密钥由原厂安全栈管理。检查物理链路断开还须同轮 v1 connection record；清理未确认时客户端保留，避免复用仍在途的客户端 ID。实际音频能力需继续读访问点和属性。

冻结候选与主机夹具快照在 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-discover-309-r1/`。复核该版本的对象布局可使用同一目录 `abi/` 下的对象、反汇编及链接符号，或在临时目录用 `ar p libbth_gle.a gle_sample_ssap_client.c.obj` 和 `ar p libbth_gle.a sle_srv_ssap_client.c.obj` 提取后运行 SDK 的 `llvm-objdump -dr`。本候选未执行实板配对、服务查询或 PCM。

### 从连接候选升级至服务发现候选

`loader_download.py` 的 `--from-connect` 选择固定的两个 `demo_bmic_rx` 签名镜像。仓库中的 `fangge-acpu-releases.json` 记录其大小、SHA-256 和前任关系。两张固件按各自长度向上取整后均占 280 个 4 KiB 扇区，物理范围为 `[0x2d000,0x145000)`。升级包保留前任尾部 272 B，恢复包还原前任应用及其完整 3904 B 尾部。回到出厂应用时还需使用前一阶段独立的回厂包。

从仓库根目录离线制包。输入包括原板完整 ACPU 分区备份及第一张安装后通过 B4 独立导出的整段数据。签名镜像、完整备份、发布版本、产品头或实际前任读回不符即停止。SDK 原厂打包器与 RAM loader 均按哈希核对。此命令只写新建的本地输出目录。

```sh
d=artifacts/ws63-audio/hi3372-peer-profile-20261205
r=artifacts/ws63-audio/hi3372-peer-sdk-20261205
peer=tools/ws63_audio/hi3372_peer
backup="$d/original-acpu/acpu-partition.bin"
parent="$r/native-connect-309-r1/application_signed.bin"
candidate="$r/native-discover-309-r1/application_signed.bin"
python3 "$peer/loader_download.py" "$backup" "$candidate" --from-connect "$parent" prepare \
  ../hi3372/headset "$d/loader-connect-to-discover-new" \
  --predecessor-readback "$d/loader-acpu-install-r1/after.bin"
```

已冻结结果在 `loader-connect-to-discover-r2/`。其 `manifest.json` 记录两份 FWPKG 及实际传输内容哈希，`sectors.json` 保存逐扇区前后摘要，`independent-r1.json` 对照实际 B4 回读逐扇区复核。安装包 SHA-256 为 `938d29cce3bf0404971667450b253bb3c1cdbc5003be0b0b526885559643c797`；恢复包和第一张候选使用的原安装包逐字节相同。

设备阶段沿用同一脚本的 `apply install` 和 `apply restore`，二者均在 `apply` 前给出相同的 `--from-connect "$parent"`。安装前会从 P2 再次读取整个前任范围并逐字节比较，恢复前则检查整个服务发现候选；每次操作在写入后都要再次回读相同范围。两份包与源码冻结时，第二张候选尚未上板。

### 读取对端音源与音宿能力

`--read-capabilities-309` 在同一客户端完成鉴权和主服务发现后，按对端返回的 0605、0606 起止句柄依次枚举属性，再按实际句柄一次读取一个属性值。复用 `audio_service_peer.c` 的表 2 访问点、表 25/26 组引用及 PCM 能力/用途解析，分别查找本端发往对端音宿、本端接收对端音源的 16 kHz、16 bit、单声道、10 ms/320 B 交集。公开能力、CONFIGURE、ISO 或 PCM 提交不由这项只读查询触发。已冻结的初级服务发现候选仍使用原入口。

SDK sample 对象 `gle_sample_ssap_client.c.obj:sle_sample_ssapc_register_cbk` 在 +0x48、+0x50 分别将属性、读结果回调写到表 +4、+12。属性样例在 +0x1a 取句柄、+0x2e 取 UUID 长度；构造方 `sle_srv_ssap_client.c.obj:ssapc_internal_discovery_character_cbk` 在 +0x84/+0x88 写入操作位图与 UUID。读结果样例在 +0xe/+0x1c/+0x20 取句柄、长度、指针；构造方 `ssapc_internal_value_handle_cbk` 的 +0x3e6 与 +0x406 分别从内部消息取句柄及数据长度。`ssapc_read_req` +0x6e 进入原厂 `sapi_ssapc_read_req`。依据为上节同一库版本的两个实际对象与重定位；枚举类型、属性类型使用同版 SDK 的公开 `sle_ssap_stru.h`。

构建和主机回放命令如下。构建依赖与上一节相同；回放使用 Clang、ASan/UBSan 和同一套 SDK 头。输出为签名应用、ELF、map、来源清单及每例的二进制快照。两条路径均只访问本地文件。

```sh
sdk=../hi3372/headset
peer=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
~/.hs-fbb/venv/bin/python3 "$peer/build.py" "$sdk" artifacts/ws63-audio/hi3372-capability-rebuild --read-capabilities-309 -j 10
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -ffunction-sections -fdata-sections -Wl,--gc-sections \
  -I"$sdk/include" -I"$sdk/include/osal" -I"$sdk/include/middleware/services/bts/sle" \
  -I../hi3372/microphone/include/middleware/services/bts/sle -I"$audio/tests" -I"$audio/core" -I"$audio/include" \
  "$peer/test_peer_capabilities.c" "$audio/core/audio_service_peer.c" "$audio/core/audio_service_wire.c" "$audio/core/audio_pcm.c" \
  -o /tmp/hi3372-peer-capabilities-test
for case_id in a s g r t h x o b d; do
  ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-peer-capabilities-test "$case_id" >"/tmp/hi3372-caps-$case_id.bin" || exit 1
done
python3 "$peer/read_connection.py" --capabilities /tmp/hi3372-caps-a.bin
```

编入候选的 `hi3372_pcm_caps_record` 为 96 B，`hi3372_pcm_peer_cache` 保存实际接收值和回读句柄。连接中止、过期、重复结果、错句柄及超出有界容量分别保留失败。读完后的 `tx_result`、`rx_result` 各自决定相应方向是否有兼容且空闲的 AP；`phase_name=reads_complete` 只表示查询已结束。消费者按同一轮 ELF 和连接记录核对代次及鉴权。一个启动周期只运行一次查询。

使用同一轮 `flash309/metadata.json` 和已冻结的服务端构建，可直接生成观察前所需的 AP1 回读记录：

```sh
python3 tools/ws63_audio/hi3372_peer/observe_309.py "$trial" "$trial/readback309" --readback-build "$build"
```

该模式通过 23121309 的 J-Link 读取已写应用的整个扇区范围，保存 `application.bin`、OpenOCD 配置、日志和校验结果。签名镜像、FWPKG、端点身份及烧录范围须与同轮烧录回执一致。成功时还要求读前读后 CPU 均在运行且尾部填充一致。该操作只读，不触发广播窗口或目标复位。

## 同轮记录方格主动连接

`observe_3372.py` 适用于已实装 `native-connect-309-r1` 的方格板。它先独立校验 Hi3372 的 18 个 XIP 读回块和本轮 309 的完整读回。将本轮目录、Hi3372 XIP 读回目录作为输入。需要 Linux、Python 3、已有 Hi3372 OpenOCD、方格下载串口和唯一的 HSLink。等待 `observed-3372/armed` 后启动同一目录的 `observe_309.py`。检测到新广播请求后，该工具只发起一次普通 PMU 复位，在剩余窗口被动接收 P2 串口，30 秒后短暂停核读取匹配 ELF 的发现和连接记录并恢复运行。输出在 `observed-3372/`，包括两端关联用的主机单调时刻、原始 UART、RAM、OpenOCD 日志及解码 JSON。没有 NOR 擦写、绑定及 PCM 操作。回执结论需对照同次 309 的真实广播和连接回调。

```sh
python3 tools/ws63_audio/hi3372_peer/observe_3372.py "$trial" \
  artifacts/ws63-audio/hi3372-connect-nor-span-r1/candidate-xip-r1
python3 -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_observe_3372.py
```

### 完整回读后的原厂正常启动

原厂 BurnTool `code/SecureLink/Channel.h::SEBOOT_RESET` 定义 12 B 的 `0x87` 请求。首次连接候选实板启动捕获的命令为 `efbeadde0c00877800006194`。冻结的 loader 在 P2 输出 `Reset device...`，随后返回带 CRC 的 `5a a5`。从 `artifacts/ws63-audio/hi3372-peer-air-native-connect-20261205-r1/hi3372-first-boot/` 的 35 B 接收数据可在偏移 19 解出这份应答。该轮的 P2 没有应用 banner，应用真正启动由该轮另行取得的专属 RAM 状态确认。

`loader_download.py` 可在仍处于原厂签名 RAM loader 时单独启动，或在同一 P2 会话显式要求写后启动。沿用上节的 `peer`、`backup`、`candidate` 和 `parent` 变量。下面两个示例是分别适用的设备操作，选择其一。单独启动从同一板再次 B4 导出全部 280 个扇区，匹配所选镜像且本地完整写入回执的前、后状态和应答均匹配时才发出一次复位。

```sh
# 设备操作：已写入且回读成功，现在从签名 loader 正常启动。receipt 为本次 apply 的完整输出目录。
python3 "$peer/loader_download.py" "$backup" "$candidate" --from-connect "$parent" \
  boot install "$receipt" "$new_boot_dir"
# 设备操作：同一进程从已核验前任安装，然后使用该 P2 会话刚导出的整段直接正常启动。
python3 "$peer/loader_download.py" "$backup" "$candidate" --from-connect "$parent" \
  apply install "$package" "$new_apply_dir" --boot-out "$new_boot_dir"
```

首张 `native-connect-309-r1` 使用其自己的签名文件并省略 `--from-connect`。回滚包对应 `restore`。缺少成功事件、整段不匹配、遗留二进制应答、错误镜像或错误前任均会终止。独立 `boot` 输出本轮前置读取和串口，两个入口均记录发送字节、复位前残留文本、其后最多 12 s／64 KiB 的 P2 输出及单调时钟读取批次。无关 ACK、错误 CRC、拒绝或无应答时保留现场，不自动再发。启动后需另用相符 ELF 的 RAM 记录确认应用、连接、鉴权与服务状态。

同一观察器也可选 `native-discover-309-r1`。提供 `--service-elf` 时，第二个位置参数改为本次官方 loader 完成写入后 B4 整段读回所在目录，内含 `before.bin`、`after.bin` 和 `events.jsonl`。工具核对旧版整段、已签名的 `4de5f201…` 应用、原扇区末 272 B、ELF `ca9b27dd…` 及实际完成应答。将本次正常 loader 重启的 `tx.bin`、`rx.uart` 和 `result.json` 保存在本轮的 `first-boot/`（`loader_download.py --boot-out` 的正规同轮输出）。在应用普通启动、扫描结束后先加 `--boot-check`，只作一次短暂只读检查。拿到该版本发现、连接及 144 B 服务任务的有效 RAM 对象后，再按同一命令移除 `--boot-check` 开窗。服务快照区分配对、鉴权和 0605／0606 的真实发现回调，不能证明 PCM 内容交付。

若本轮保留 309 上一轮的实装镜像，可通过 `--announcer-trial` 指定冻结计划 `plan.json` 的 `ws63_trial` 所指的回读目录。观察器会重验该目录中的应用内容及全区尾部，在新实验目录监听本轮独立广播 marker。

只更换 309 固件时，新一轮计划中的 `hi3372_trial` 填方格板原安装目录名，`signed` 填该签名应用的完整 SHA-256。第二个位置参数指向原目录里的 `flash3372`。工具就地重验安装、正常启动及启动记录，在新目录中保存当轮广播、应用短暂驻停读出的记录和运行恢复回执。

能力客户端 `native-caps-309-r1` 沿用 `--service-elf` 和 `--boot-check`。观察器由 ELF `dec89433…` 选择该版布局，检查 282 个物理扇区的前件、签名应用、保留尾部及同一 loader 会话的完整 B4 和正常重启。每次短暂停核在同一时刻读取发现、连接、主服务、96 B `capabilities.bin` 和 1732 B `peer-cache.bin`，恢复运行后在 `result.json` 保存各自 SHA-256。首启动尚未到达能力查询时，96 B 全零表示本阶段未开始。缓存保存动态句柄、属性及原生回调拷贝的值，离线核对仅使用这份快照内的字节。

### 能力查询候选的 282 扇区写入与恢复

`--from-discover` 仅选择签名 SHA-256 为 `4de5f201…` 的前任和 `0e90928c…` 的后继。新候选为 1152864 B，应用窗口变为物理 `[0x2d000,0x147000)`，仅多出 `[0x145000,0x147000)`。原板备份中的这 8192 B 含数据，SHA-256 为 `ed719a377f5e734ae36c6ddddc9d29b6a9ad0a5fecbd9887125cd1745d46075e`。恢复包覆盖整个新窗口，还原前任的 280 个扇区和原来这两个扇区。安装保留末扇区的 2208 B。原有两张固件仍使用 280 个扇区。

在仓库根目录用同版签名工具及前述 SDK 制包。下列第一条命令只操作本地文件。产物中的 `expected-extension.bin` 来自完整出厂备份，`expected-predecessor.bin` 是对新窗口的预期。若缺少当前额外扇区读回，生成的包标为 `offline_only`。`apply` 会在打开 P2 前拒绝这种包。

```sh
d=artifacts/ws63-audio/hi3372-peer-profile-20261205
r=artifacts/ws63-audio/hi3372-peer-sdk-20261205
peer=tools/ws63_audio/hi3372_peer
backup="$d/original-acpu/acpu-partition.bin"
parent="$r/native-discover-309-r1/application_signed.bin"
candidate="$r/native-caps-309-r1/application_signed.bin"
live280=artifacts/ws63-audio/hi3372-peer-air-ssap-20261205-r1/flash3372/after.bin
python3 "$peer/loader_download.py" "$backup" "$candidate" --from-discover "$parent" prepare \
  ../hi3372/headset "$offline_out" --predecessor-readback "$live280" --offline-only

# 设备只读：在该板的正式签名 loader 已就绪时读取额外两个扇区；不烧录、不复位。
python3 "$peer/loader_upload.py" capability-extra "$offline_out/expected-extension.bin" "$new_b4_dir"
# 再次仅离线制包：核对两段实际 B4 记录、全部 282 个扇区和前任状态。
python3 "$peer/loader_download.py" "$backup" "$candidate" --from-discover "$parent" prepare \
  ../hi3372/headset "$verified_pack_dir" --predecessor-readback "$live280" --extension-readback "$new_b4_dir/flash.bin"
```

也可用固定读取选项 `capability-span`、预期 `expected-predecessor.bin` 完整导出 282 个扇区，在 `prepare` 时只给这份 `--predecessor-readback`。独立 B4 导出须同目录保留 `result.json` 和两向 UART，以实际命令、数据块、终止帧、校验及应答重放恢复 `flash.bin`。使用前任安装后 `after.bin` 时须有该次完整 `apply` 回执。设备阶段由现场所有者按当前实板结果决定；安装/恢复仍在同一 P2 会话重新逐字节核对写前状态及全部写后结果。

本次离线记录在 `loader-discover-to-caps-offline-r2/`。旧窗口的真实写后回读 SHA-256 为 `4291dbb6…`。正式打包器生成的安装包为 `110cf311…`，恢复包为 `3718e4d5…`。截至此记录，额外 8192 B 尚无本轮独立实读，能力候选实际烧录 0 次。

### 方格客户端发起音源 CONFIGURE

`--configure-source-309` 将已鉴权连接上的能力读取接到原厂完整服务发现，校验 0605 实际范围里的 1017 方法，并从 0614 实际范围读取 106f 媒体实例。客户端提交 320 B／10 ms 的音源配置，保存返回的同句柄方法响应。当前阶段覆盖音源 AP1，ISO 和数据面继续独立验收。

同版 `sle_srv_ssap_client.c.obj` 的 `ssapc_find_structure_result_handle` 按 44 B 服务记录、20 B 方法记录组装正式回调结果。`ssapc_call_method_req` 复制 handle、length 和载荷再提交。`btsrv_handle_sle_ssap_client_msg` 在 +0x1c2～+0x1e2 通过原回调表 +40 下交三参方法响应。请求已受理与有效配置结果分别存入方格的 124 B 记录。

构建命令和输入输出哈希保存在 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-configure-source-309-r2/manifest.json`。运行：

```sh
sdk=../hi3372/headset
peer=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
python3 "$peer/build.py" "$sdk" artifacts/ws63-audio/hi3372-configure-rebuild --configure-source-309
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$sdk/include" -I"$sdk/include/osal" -I"$sdk/include/middleware/services/bts/sle" \
  -I../hi3372/microphone/include/middleware/services/bts/sle -I"$audio/core" -I"$audio/include" \
  "$peer/test_peer_configure.c" "$audio/core/audio_service_config.c" "$audio/core/audio_service_wire.c" \
  "$audio/core/audio_pcm.c" -o /tmp/hi3372-peer-configure-test
ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-peer-configure-test
python3 "$peer/compare_configuration.py" artifacts/ws63-audio/hi3372-peer-air-configure-20261205-r1
```

安装使用已验证的原厂 P2 下载器。`--from-caps` 要求已写入并读回的能力候选，新增 `configure-extra` 只读取 [0x147000,0x148000) 的一个扇区。整段 [0x2d000,0x148000) 在实际写入前后均从原厂加载器读回，末扇区保留 3056 B。`prepare` 生成安装和恢复包，只操作本机文件。`apply install --boot-out` 写入应用区并在完整比较后重启。`observe_3372.py --boot-check` 短暂停核取证并恢复运行，常规观察另外执行一次标准复位。复现可用本轮目录中的 `plan.json`、`verified-pack/manifest.json` 和两端原始记录。

### 同一连接上的反向音源身份

`--publish-source-identity` 在已验证的 CONFIGURE 基础上启用方格原厂 SSAPS 的 0614/106f，`--query-peer-source` 启用 309 的反向读取。构建和独立判读仅访问本机文件。判读输入是两端签名部署回执、309 UART、方格退休后的 SDK 回调记录及冻结计划。分别检查 AP1 仍成立、0614/106f 真实发现范围、读取同一属性句柄和同一鉴权连接上的一字节结果。

```sh
peer=tools/ws63_audio/hi3372_peer
python3 "$peer/build.py" ../hi3372/headset artifacts/ws63-audio/hi3372-source-rebuild --publish-source-identity -j 12
python3 "$peer/compare_source_identity.py" artifacts/ws63-audio/hi3372-peer-air-source-identity-20261205-r1
```

方格原厂签名 RAM loader 就绪后，`loader_upload.py source-extra` 只读导出 [0x148000,0x149000)。`loader_download.py --from-configure … prepare` 校验旧 CONFIGURE 全区回执及新增扇区，生成固定 [0x2d000,0x149000) 的安装和恢复包。`apply install --boot-out` 会烧录，并在写后逐字节校验成功时由 loader 正常复位。`observe_3372.py --boot-check` 短暂停核并恢复运行，常规观察等待 `observe_309.py` 触发的真实广播请求再复位方格。实板输入、窗口、读取范围及回执保存在同一轮 `plan.json`、`verified-pack/manifest.json` 及原始记录中。

### 在同一连接上配置 AP1 和 AP2

`build.py --configure-sink-309` 启用 AP1 方法、源身份服务和 AP2 方法。复用上节构建命令并选择新输出目录。方格安装使用 `loader_download.py --from-source`，提供同一范围中实际已安装的源身份固件及其 `flash3372/after.bin`。旧 B4 回执用于制包，设备在 `apply install` 仍需完成新的写前／写后全读。方格和 309 的单轮部署、输入检测及设备操作方式同上。下列离线工具校验 AP1 与 AP2 原生回复、真实身份读取、能力选中的音宿句柄、AP2 对应的媒体实例和 309 的配置状态。

```sh
python3 tools/ws63_audio/hi3372_peer/compare_duplex_configuration.py artifacts/ws63-audio/hi3372-peer-air-sink-config-20261205-r1
```

### 原生父连接配置及保护状态

`build.py --native-parent-10ms` 保留双 AP 配置，通过原厂接口提出 80 tick 的父连接周期，并记录真实连接的 G/T 角色。`build_audio.py --query-native-parent` 在完成双 AP 配置后读取 309 Controller 的实际父连接。另启用 `--query-native-auth` 时，309 在同一条已知对端连接上归属原生安全事件，验证实际保护状态和断开后的材料退休。构建的完整参数保存在各输出目录的 manifest／`driver-command.json`。

方格 P2 以 `loader_download.py --from-duplex` 制备同一固定范围 `[0x2d000,0x149000)` 的签名 loader 安装和恢复包。输入是前任签名应用和对应 B4 全区回执。`prepare` 仅生成文件。`apply install --boot-out` 会写入 P2，原厂 loader 完成写前和写后全区比较后才复位。原厂 RAM loader 的启动和 309 的 `observe_309.py` 设备操作沿用上文。离线判读不用探针或串口，只读取部署回执、309 原始 UART 和方格的同轮 RAM 快照。退出 0 表示指定候选的证据条件满足，其中快照模式允许报告实测父周期与 PCM 周期不同。退出 1 表示目标未验证，退出 2 表示证据无法使用。

```sh
peer=tools/ws63_audio/hi3372_peer
python3 "$peer/build.py" ../hi3372/headset artifacts/ws63-audio/hi3372-parent-rebuild --native-parent-10ms -j 12
python3 "$peer/compare_native_parent.py" artifacts/ws63-audio/hi3372-peer-air-native-parent-20261206-r1
python3 "$peer/compare_native_parent.py" artifacts/ws63-audio/hi3372-peer-air-native-auth-20261206-r1
```

`test_peer_connect.c` 可在上面的 Clang 命令增加 `-DHI3372_NATIVE_PARENT_10MS=1`，运行真实连接适配 C，覆盖原厂请求、失败时不发起连接和实际角色回调绑定。原厂 SDK 由夹具提供。该候选的硬件观测窗口为 30 秒，PCM 源时长和 IQ 采样均为零。

### 用原厂集合号配置两个 PCM 访问点

`--native-iso-group` 使用已鉴权的 10 ms 父连接，完成两个方向的能力筛选后预留一套原厂单播组。方格记录 `sle_iso_init_group()` 的输出和实际 Host 组条目，两次 CONFIGURE 读取同一份 `(集合号, 组号)`。完成或取消 CONFIGURE 后调用 `sle_iso_deinit_group()`，在真实 Host 路径中核对该条目消失。该入口止于 Host 组预留和 AS 配置，不调用 Controller 的组参数设定、OPEN 或成员建立。

```sh
sdk=../hi3372/headset
peer=tools/ws63_audio/hi3372_peer
python3 "$peer/build.py" "$sdk" artifacts/ws63-audio/hi3372-group-rebuild --native-iso-group -j 12
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$sdk/include" -I"$sdk/include/osal" "$peer/peer_iso_group.c" "$peer/test_peer_iso_group.c" \
  -o /tmp/hi3372-peer-iso-group-test
for scenario in ok no-event foreign reject-init reject-remove live-after-remove; do
  ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-peer-iso-group-test "$scenario" || exit 1
done
python3 "$peer/compare_native_parent.py" artifacts/ws63-audio/hi3372-peer-air-native-group-20261206-r1
```

方格 `loader_download.py --from-native-parent` 从已全读的 10 ms 父连接前任生成同一应用范围 `[0x2d000,0x149000)` 的安装和恢复包。`apply install --boot-out` 会执行 P2 写入及复位，输入须匹配固定候选和全区写前读回。309 使用已冻结的允许零组号候选，按既有流程独立比较完整应用范围。`observe_3372.py` 的只读组记录绑定具体候选 ELF，离线判读同时检查原生 Host 组、两条实际 AS 方法报文、父连接保护和真实 Host 清退。源运行和 IQ 采样均为零。读取结果及部署文件位于本轮 `artifacts/ws63-audio/` 目录。

### 原厂 Controller 单播集合

`build.py --native-controller-group` 在两条 PCM CONFIGURE 成功后调用原厂 v2 组参数及删除接口。需支持 `demo_bmic_rx` 的本机 SDK 和编译器。候选以独占的原厂 ISO 回调表收集命令体、异步完成及真实组删除。离线检查器 `compare_native_parent.py` 从该轮 UART、ELF 绑定的二进制记录和部署回执生成 JSON。它不访问设备。

```sh
p=tools/ws63_audio/hi3372_peer
sdk=../hi3372/headset
build=artifacts/ws63-audio/hi3372-peer-sdk-20261206/native-controller-group-309-r1
trial=artifacts/ws63-audio/hi3372-peer-air-native-controller-20261206-r1
python3 "$p/build.py" "$sdk" "$build" --native-controller-group -j 12
PYTHONPATH=tools/ws63_audio python3 "$p/compare_native_parent.py" "$trial"
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s "$p" -p 'test*.py'
```

主机 C 复现需要 Clang、对应的方格 SDK 头文件和仓库 PCM 头文件。

```sh
p=tools/ws63_audio/hi3372_peer
h=../hi3372/headset/include
m=../hi3372/microphone/include/middleware/services/bts/sle
c=src/application/ws63/ws63_audio
test_dir=$(mktemp -d /tmp/ws63-3372-controller-test.XXXXXX)
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$h" -I"$h/osal" -I"$m" -I"$c/core" -I"$c/include" \
  "$p/test_peer_iso_controller.c" -o "$test_dir/test"
for scenario in ok wrong-role request-refused set-timeout foreign-completion set-rejected wrong-member remove-rejected no-retirement wrong-profile-count
do
  ASAN_OPTIONS=detect_leaks=0 "$test_dir/test" "$scenario" || exit 1
done
```

部署沿用 P2 签名 RAM loader 和本版固定清单。`loader_upload.py controller-extra` 只读新增扇区 `[0x149000,0x14a000)`，需要经原厂备份校验的精确比对文件。`loader_download.py --from-native-group … prepare` 需要上一版 B4 全区 `after.bin` 和新增扇区的原始 B4 回执，然后生成安装和恢复包。`apply install --boot-out` 对 `[0x2d000,0x14a000)` 写入前后完整比对，并在成功后重启。测试复用已读回的 309 应用，`observe_3372.py … --announcer-trial` 绑定 309 原部署。两板观察会复位，读取并恢复调试状态。实板样本与原始输入位置均记录在本轮 `plan.json`。

命令体修正版通过 `--from-controller-group` 从首轮已回读的版本准备同范围部署。读取脚本按签名 ELF 区分旧版 108 B 和修正版 136 B 记录，保留旧版 FAIL。修正版独立核对原厂 23 B Host 命令体与实际交给原厂发送器的 22 B，分别报告组完成、Host 节点删除和原厂组释放完成。

同一部署入口还支持从修正版全区 B4 回读升级至原始完成观测版。其 192 B 记录另含 `set_result` 和 `remove_result`，报告首次匹配的原始事件长度、前 12 B、移除原因和总事件数。`prefix=null` 表示没有原始缓冲，`events=0` 表示观测点未命中。

`native-controller-group-309-r5` 使用同一方式 1 和同一 285 扇区窗口。336 B 记录另保存 `set_transport`／`remove_transport` 的完整 A1 报文、原厂传输入口返回计数，以及 `set_ingress`／`remove_ingress` 的事件类型和有界前缀，超时后仍观察原命令删除。复用上述构建命令和 `--from-controller-group`，提供前任 r4 的签名应用及完整 B4 回执。读回脚本只接受对应 ELF，窗口结束后短暂停核读取并恢复运行。发送入口返回、DLI 入站、异步完成、成员句柄和集合删除报告独立结果；需逐项验证才通过。

`native-controller-group-309-r6` 用 `--native-fixed-controller-group` 构建，实测前先用前任 r5 的签名应用和 B4 完整读回经同一 `--from-controller-group` 制包。该模式在两条 CONFIGURE 成功后调用 SDK 原厂 v1 入口，观测 `0x2811` 原样发送及 `0x2804` 清退。396 B 记录包含两条传输全帧及有界结果。主机 C 复现采用上面的命令并额外加 `-DHI3372_NATIVE_FIXED_GROUP`，两种模式各跑同一组十个用例。SDK 构建、静态指令检查和主机用例只访问本机文件。部署及观察使用上面的 P2 和 SWD 流程，会烧录或复位实板。该候选只跑组控制，正式 OPEN 和应用流在后续独立验证。

`standard-fixed-309-r1` 用 `--standard-fixed-controller-group` 构建。在相同业务配置与资源方式下，实际给原厂 Host／DLI 队列下交标准 35 B `0x2802`，以 392 B 记录保存实际发送、原始 Controller 完成、Host 成员登记及删除证据。主机 C 复用上述十用例，并同时添加 `-DHI3372_NATIVE_FIXED_GROUP -DHI3372_STANDARD_FIXED_GROUP`。`compare_native_parent.py <试验目录>` 将标准方式 1、原厂方式 1 和 Host 超时分别报告。若成功回执与 Host 组成员登记不齐备，候选保留待确认资源，不发送 `0x2804`。候选只跑组控制。方格安装使用原厂 P2 loader、`--from-controller-group` 和前任 `local-features-r1` 的全区 B4 回执。309 使用 `351035c6…` 的 T 端构建和整区读回。`--boot-check` 与正式 `observe_3372.py` 观测必须指定本候选 ELF。部署需要烧录及复位两块实验板，离线判读只读文件。

对于带 DLI 入站观测的 r5/r6 记录，`compare_native_parent.py` 分别报告 `raw_set`／`raw_remove` 的 Host 退休记录和 `set_dli_ingress`／`remove_dli_ingress` 的原始事件。验收需要单条 Command Complete 与 Host 退休逐字节一致。缺记录、重复事件、Command Status 或迟到后遇 Host 超时均保留各自结果。`duplex_configure_replies_verified` 与 `duplex_control_retired` 分别记录 CONFIGURE 成功应答和控制生命周期清退，既有 `duplex_configuration` 仍是两者的组合门槛。

使用 `--native-fixed-controller-group --target-309-address 026300000309` 构建同址方式 1 原厂对照。冻结的 `vendor-fixed-address-isolated-309` 复用标准对照所用的 309 固件和该机当前完整 B4 前任。`loader_download.py --from-controller-group` 需要该前任签名和整段 `after.bin`，在 `[0x2d000,0x14b000)` 内写前后读回并保留尾部。`compare_native_parent.py` 将快照版本与冻结候选的固定 opcode 核对，并独立输出 `fixed_group_opcode` 和 `standard_fixed_group_confirmed`。原厂 `0x2811` 轮可有独立成功结果，标准门槛仍为 false。构建、制包及结果重放只访问本机文件。实板流程会烧录方格 ACPU 应用、复位方格和 309，309 只读回应用。按 [互通记录](../../../docs/ws63_audio/hi3372-interop.md) 的本轮 `plan.json` 和 `frozen-runner.sh` 复现。

`test_controller_unpack.py` 可用板上读取的 392 B `native-controller.bin` 重放标准固定组的实际 DLI 下交体。它要求一次完整的方式 1 标准下交，使用固定哈希的 bmic BT 镜像、Clang／LLD 和 `qemu-riscv32-static`。输出包括原厂解包返回值、已解字段及少一字节时的返回值。工具只读输入，在临时目录编译并执行夹具，解包结果只覆盖所列指令和 ROM 复制替身。

启动标准 OPEN 试验前，可用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <试验目录> --require-standard-fixed-group` 核对前置证据。退出 0 要求标准 `0x2802` 的原始组完成、真实 Host 成员及同组清退均通过。原厂试验可按默认方式单独验证，在标准门槛下返回 1。该命令输出原有 JSON，只读试验目录，无设备操作。

`hci_mailbox_evidence.py --vendor-fixed … --against-standard <标准TX目录> <标准RX目录> <标准HCI记录>` 比较两轮实读。除了各轮 IPC 游标、原始回执与 Host 退休结果，还核对两轮 BT 代码信息和命令体。退出 0 表示方式 1 的对照成立，原厂组命令及删除均有跨核回执，标准轮只有 Host 超时。标准 OPEN 前置继续由 `compare_native_parent.py --require-standard-fixed-group` 判定。工具输出 JSON，无烧录、复位或设备读取。

```sh
d=artifacts/ws63-audio/hi3372-mode1-boundary-20261206
bt=../hi3372/headset/interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/test_controller_unpack.py \
  "$bt" --standard-fixed-record "$d/fangge-retired-readback/native-controller.bin"
```

### 跨芯片 OPEN 控制

`python3 tools/ws63_audio/hi3372_peer/build.py ../hi3372/headset <产物目录> --native-open-control -j12` 使用同一 `0x2811` 配置。方格在正式 OPEN 方法成功后请求原厂成员建立。输出的 `native-open.bin` 和 `native-member.bin` 分别保存方法接受、成员回调及实际 Host 行。测试仅运行 OPEN/RELEASE，不启动 PCM。309 构建复现见该固件目录中的 `driver-command.json`。

`loader_download.py --from-controller-group … prepare` 和 `apply install` 均要求传入已固定的 r6 全区 `--predecessor-readback`。r6 比 r5 短，r6 尾部从前一镜像继承，不能从原厂备份重构。安装仍独立执行写前读取、分段写、整段读回及正常加载器复位。309 串口安装和整段回读沿用 `serial_flash.py … --peer-announcer` 和 `observe_309.py … --readback-build`。使用已验收的同一 `hisiflash` 可执行文件。

`compare_native_parent.py <实验目录>` 复用父连接和组配置判据，并分开验证 OPEN 方法、成员建立、309 实际 READY、RELEASE 方法和两端资源清退。工具只读归档文件。复现组和成员夹具时在上述 Clang 命令同时加 `-DHI3372_NATIVE_FIXED_GROUP -DHI3372_NATIVE_OPEN_CONTROL`，追加 `member-ok`、`member-missing-ingress`、`member-foreign`、`member-keep-row`。复现方法夹具时在 CONFIGURE 的 Clang 命令加 `-DHI3372_CONFIGURE_SINK -DHI3372_NATIVE_ISO_GROUP -DHI3372_NATIVE_CONTROLLER_GROUP -DHI3372_NATIVE_OPEN_CONTROL`。方法应答和原厂回调由夹具提供。

`--trace-member-hci` 在同一控制候选中启用 24 条固定记录。输出 `native-member-hci.bin` 包含排队、实际 DLI 发送及返回、原始状态／完成、Host 移除和成员回调的顺序。安全命令 `0x9c28` 和 `0x1c28` 仅记录元数据，包含状态的记录也不保存安全命令缓冲。主机复现增加 `-DHI3372_TRACE_MEMBER_HCI`，使用相同四个成员用例。签名比上一版超出旧扇区范围，部署前用 `loader_upload.py member-trace-extra <原厂备份中的扩展扇区> <结果目录>` 只读核对 `[0x14a000,0x14b000)`。制包必须同时提供完整前任 `--predecessor-readback` 和本轮 B4 `--extension-readback`。安装和恢复范围为 `[0x2d000,0x14b000)`，保留新镜像后的旧字节。工具仍要求写前确认整个范围。

`--native-label-control` 在同一正式 OPEN 之后加入原厂标签投递及同集合／父连接／成员标签的回调。超时、拒绝、缺失参数及身份冲突均不提交成员创建。此开关包含上面的原始 DLI 追踪。主机夹具再加 `-DHI3372_NATIVE_LABEL_CONTROL`，增加 `member-label-rejected`、`member-label-timeout`、`member-label-foreign` 和 `member-label-missing-parameters`。部署继续使用 286 扇区应用窗口，沿用实际上一版 B4 整段读回。独立判读输出 `open.label_before_create`、`open.hi3372_member_up`、`open.ws63_ready` 和两端清退结果。

固定原厂兼容取证候选额外输出 `open.vendor_ingress`。读取同一轮的两端退休记录和 309 原始 UART，检查 `QUERY_VENDOR_OPEN_RX` 的父代次、同父保护就绪、T 角色、对端地址、完整字节和容量。长版 `0x00b2` 与 `0x00b4` 的观察分别计数，仍检查正常 OPEN、READY 和清退。离线命令只读文件。实验目录另存冻结实板入口，会按计划烧录应用、复位并短暂停方格 BCPU 取样。BCPU 发送入口、309 接收入口与 RF 证据分别验收。

309 的 `--query-native-open` 入口候选还在退休后输出 `QUERY_OPEN_RX_SCOPE` 和 `QUERY_OPEN_RX_HEADER`。解析器在 `open.controller_ingress` 中保留记录，区分正常入口拒绝、入队和记录不足。空记录的结论仅限该入口。复用方格已验证部署时，以其原始 `flash3372` 路径及匹配 ELF 调用 `observe_3372.py`，并在新试验 `plan.json` 填写 `hi3372_trial`。该观察会复位方格，309 仍由 `observe_309.py` 单次复位。对 309 新写入的控制候选仍须先用 `--readback-build` 全区比对。

同一构建在退场时报告 `QUERY_FEATURE_RX_SCOPE` 和最多四条 `QUERY_FEATURE_RX`。沿用诊断候选的 `driver-command.json` 复现构建，沿用 `compare_native_parent.py <试验目录>` 离线判读。对固定特性观测候选，`open.peer_features` 按 ACB、角色、真实地址和代次报告标准同步单播 G/T 位。代次 0 只记录绑定前相符地址，空记录、溢出以及同一代次有冲突不推出支持与否。固件走原厂特性交换，无额外发包。构建、判读和主机用例只访问文件。部署需要 `serial_flash.py --entry ws63-audio --peer-announcer`，随后使用上述整区回读及单轮观察，会烧录 309、复位两板。

`build.py --native-standard-create-control` 在同一方格原厂固定组配置和异步标签报告后提交单次标准 `0x2803`。对照委托原厂 Host 队列，状态、Host 超时与真实成员／对端 READY 分开报告。`compare_native_parent.py` 在 `open.standard_create` 输出实际发送体、原始状态及退休记录。只构建或离线判读无需设备。实板复用同一 309 部署，制包用 `--from-controller-group` 和上一版完整 B4 读回，再按前述 P2 下载、全区比对及两板控制观察。此模式不发 START。C 夹具在标签及追踪定义之外加 `-DHI3372_NATIVE_STANDARD_CREATE`，另跑 `member-standard-rejected`、`member-standard-missing` 和 `member-standard-unretired`。

`build.py --native-incoming-open-control` 构建方格 T 接收候选，搭配 309 现有 `--query-native-open --pcm-client-radio-role T`（广播端为 G）。前者收到两条标准 CONFIGURE 成功后武装真实入站请求，使用原厂成员接受和 RELEASE。构建及 `compare_native_parent.py` 为离线操作，输入分别为 SDK／构建目录和本轮固件身份、原始 UART 及 SWD 快照。制包通过 `--from-controller-group` 及上版 B4 完整回读复用已验证的 286 扇区窗口，实际部署及观察会烧录和复位两板。本轮仅提供 OPEN／清退判别。主机 C 命令加 `-DHI3372_NATIVE_FIXED_GROUP -DHI3372_NATIVE_OPEN_CONTROL -DHI3372_NATIVE_INCOMING_CONTROL`，运行 `incoming-ok`、`incoming-wrong-role`、`incoming-no-callback`、`incoming-foreign`、`incoming-duplicate`、`incoming-unowned`、`incoming-imb`、`incoming-early-state` 和 `incoming-conflicting-imb`。

当前反向构建由实际 G 在 MTU 确认后、音频会话绑定前发起配对，方格 T 处理本轮原厂配对回调。`compare_native_parent.py` 的 `security.pair_owner_verified` 核对 309 发起及方格未另发请求。方格 `test_peer_services.c` 的构建命令沿用服务发现夹具并加 `-DHI3372_NATIVE_INCOMING_CONTROL`，运行 `b`、`c`、`o` 验证对端发起、已绑定及等待超时。第二版签名更短，制包仍必须提供上一版完整 B4 以保留尾部字节。

遇到固定 SDK 的 `ERRCODE_SLE_AUTH_PKEY_MISS` 时，可按证据中的本机复现命令，为反向 309 构建加 `--parent-fresh-pair`。该诊断候选每次启动都会通过原厂安全栈删除配置的单个公开实验地址，并等回执和记录消失后才允许广播。部署会影响这个对端的绑定。分析器 `security.fresh_pair` 单独核对删除和发起顺序；只有完整的原厂鉴权、ISO 数据路径和应用结果才能判后续阶段通过。

`test_controller_unpack.py` 需要 Clang、LLD 和 `qemu-riscv32-static`。输入为固定版本签名 BT 镜像，输出四张单播组状态动作表，以及原厂／修正命令体、截断、顺序、交叉和混合方式的解包与头部准入结果。它只访问本机文件。

```sh
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/test_controller_unpack.py \
  ../hi3372/headset/interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin
```

`audit_controller_open.py` 使用 Python 3 和本仓 `audit_radio_reference.py`。输入为 Hi3372 的 `headset` 与 `microphone` SDK 中固定版本的签名 BT 镜像和 ROM 符号表，默认为 `../hi3372`，可以用 `--sdk-root` 指定。JSON 保存普通和前置 LLCP 描述符、条件未知指令表、基础 ACB 动作和拒绝路由。`iso_group` 保存组 HCI 解包描述项、实际取表及注册调用、四张组动作表和组上下文 `+20` 回调的动作表。`visible_group_actions` 汇总这些静态表中的组消息匹配结果。运行中的 ROM 内部分派和空口结果需要实板验证。命令只读本地文件。

`profiles.bmic.fixed_group_reuse` 检查固定组创建、入站查找的父链键及组号、活动组 `0x2811` 的原始拒绝回执构造。与同次 `0x2810` 实板判读结合时，分别核对本地组、同父链入站组和实际成员身份。

bmic 的 `vendor_tx_boundaries` 按固定镜像的参数设置指令和 ROM 符号定位 `0x00b2`／`0x00b4` 的提交调用，输出提交时包指针所在寄存器以及旧 `0x6af04` 探针与实际调用的关系。此结果用于选择取证入口。实际发送完成、对端接收和空口仍分别取证。

`vendor_response_states` 核对长版 B2 的内部 HCI 消息和定时器、类型 `0x39` 的成员状态表，以及 `0x2810` 的组状态表和成员门槛。用来区分成员的 `0x153` 接受和组更新要求的 `0x152`，并提供后续取证地址。`0x30038` 按 ROM 内部消息输出，Host 原始事件码和过渡顺序需要实板取证。命令只读镜像及符号表，无设备操作。

同一审计的 `vendor_envelope` 检查方格 tx 预处理对 B0、B2 和 B4 的不同长度路径。可选的 `--ws63-vendor-tx-elf` 输入已固定的 309 对照 ELF，输出 `ws63_vendor_tx_baseline`。该模式校验整份 ELF 哈希和实际长度写入、缓冲复制指令，帮助判断四字节 B0 在该版本的固定长度路径是否能保留声明。只接受对应的固定构建，无设备操作。

在原已鉴权的 309 G 反向查询构建命令上增加 `--vendor-b0-tx-length`，可构建侧重 B0 EM 复制的隔离候选。完整命令见候选的 `driver-command.json`。构建输出包括单重定位清单 `controller-overlay/vendor-b0-send-copy.json`、`llcp-link-audit.json` 和签名固件。本开关只准备发送复制契约，B0 发布门禁仍保留。构建不接触设备。Clang ASan／UBSan 验证构建目标 `test_native_llcp`，运行 CTest 用例 `native_llcp_vendor_b0_send_length`。

`vendor_label_timing` 用同一固定镜像检查 `0x2810` 请求字段、原厂未来边界和整组推进、成员时刻换算以及该值传到 B4 的路径。字段位置与原始单位来自指令和符号证据。工具只读本地 SDK，输出 JSON，不执行原厂应答。

`vendor_response_states.initiator_instant` 另核对 B2 发送方登记的调度回调及零、非零分支。若冻结计划指定了 `0x54dac` 调试点，`compare_native_parent.py` 会在 `open.vendor_instant` 读取这次方格短暂停核的记录，检查触发结果、恢复证据、实际 Host 成员句柄／父连接、标签动作先后及 309 唯一长 B2 上下文。输出是该次回调的原始参数和分支，原 OPEN 判据保持独立。离线判读本身不操作设备。该轮冻结 Tcl 及原始记录见工程互通文档。

`vendor_precursor` 记录方格本版的标签成员动作、`0x00b0` 提交点，以及 `0x00b2` 查父连接上下文的指令。`compare_native_parent.py` 继续读取原 v1 日志，也能解码 309 v2 入口记录。v2 的 `0x00b0/0x00b1` 使用独立 16 位声明长度，单条复制上限 64 B，四条用满后计溢出。读者在一次保护父连接中列出先于 B2 的相同组和标签的单成员 B0 记录，供后续对照。工具读取日志，无设备操作。采集固件保留原厂校验和分派。

309 的 `build_audio.py --query-vendor-context` 复用 `--query-native-open` 的已鉴权双向配置，在原 T 角色中启用单成员 B0/B2 上下文。本选项改变出入栈处理，构建命令本身不接触设备。配合已冻结的 309/方格控制试验，`compare_native_parent.py` 在 `open.vendor_context` 用 v2 原始数据逐字段核验退休时的 `QUERY_VENDOR_CONTEXT`。正常 OPEN、RELEASE 和空口仍用原有判据。部署照旧需要实际烧录、整区读回和两板复位。主机见 `native_llcp_vendor_context_parent_and_retirement`，包含实板原始报文作为夹具。

带 B0/B2 排程对照的冻结候选另输出 `open.vendor_radio`。输入仍是同轮构建身份、方格快照和 309 UART。读者独立解码 PDU 容量、槽参数、逻辑身份及候选图，并报告 309 走到的比较阶段。条件匹配保留与真实安装、READY 和 RELEASE 各自独立的结果。离线复现使用同一 `compare_native_parent.py "$trial"`。固定镜像字段证据在 `audit_controller_open.py` 的 `profiles.bmic.vendor_radio`。两个工具均只读文件。

对于计划指定的方格首建写入点 `0x54f64`，同一离线读者在 `open.vendor_phase_writer` 核对断点、恢复回执、30 位生成算式、原厂成员身份和 309 实际 B2。所需输入是同轮 `observed-3372/normal-restart.log`、已有退场快照及 309 UART 与读回回执。允许仅记录到原厂写入及 309 接收，时间投影、安装和正式 OPEN 继续分别验收。该轮冻结 Tcl 只用于已核对活动状态的两板，会复位两板并短暂停住方格蓝牙核，软件将恢复探针和运行态。离线工具无需探针及串口。

计划指定 `0x5312a` 时，读者在 `open.vendor_phase_selector` 核对同一批输入中的调度查找结果、组／标签／父连接身份、唯一长 B2 和恢复回执。`existing_schedule_lookup` 附带刷新前的原始相位及对应常量；`new_schedule_lookup` 表示原厂走新调度查询。两种结果均保留原 OPEN 判据，未读取后续调度查询的返回值或证明实际事件时延。冻结 Tcl 和 `run-once.sh` 只在具备当前设备授权及镜像证据时用于单轮采集，会分别复位两块板并短暂停方格蓝牙核，不写 Flash 或采 IQ。

计划指定写回后的 `0x53104` 时，读者在 `open.vendor_phase_store` 核对实际原厂创建调用者、调度原值、组周期、写入寄存器、组对象 +46 读回及同组唯一长 B2。309 的父窗口判据独立记录。沿用同一离线命令、固件身份和设备操作边界。探针墙钟只用于标记该次诊断的扰动范围，生产排程仍以无断点轮为准。

计划指定 `0x46c26` 时，`open.vendor_search` 从 `0x530f2` 的专用调用点和同请求的返回分支区分主搜索与回退。原始返回 0 为主搜索，原始返回 5 才进入回退。记录保留原始区间长度、选槽结果、探针恢复及 309 同事务长 B2，无设备操作。`audit_controller_open.py --livemic-acb-offset` 另从已固定的 LiveMic 和 Host 库验证原厂 RX 初始化中的 `sle_set_acb_offset`、参数选择和 HCI 封装。此命令只读本机库，不发送 HCI；输出的 40／80 是 Host 标量，单位及实际 Controller 作用须通过正常请求和完成取证。

固定 phase-control 候选的计划可指定 `vendor_schedule: true`。使用 `observe_3372.py --trace-vendor-schedule` 时需要配对的 `--announcer-trial`、签名候选的 `--service-elf` 和已验证安装回执。该观察会 PMU 复位方格，并短暂停住蓝牙核，记录原厂请求、完整列表头、至多四个预约和所选相位到 `observed-3372/schedule-boot-trace.log`。配对的 `observe_309.py` 会另对 309 执行一次 nRESET。两端均沿用现装应用，工具此模式不烧录和不采 IQ。原始双板运行命令保存在该轮 `run-once.sh`，另开新轮前须核对设备空闲、冻结输入及复位权限。

```sh
trial=artifacts/ws63-audio/hi3372-b2-occupied-schedule-20261207-r2
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$trial"
```

此命令只读取文件，输出 `open.vendor_schedule`，将有界列表与同轮受保护父链上的 B0/B2 关联。列表截断、读回不齐、探针恢复失败或身份不匹配时不能确认。输出中的候选区间是离线复算；固件实际只记录最终相位。排程证据和 OPEN 总判据各自报告。

冻结计划在 `vendor_schedule: true` 上增加 `vendor_schedule_parent: true` 时，同一采集命令还在 B2 计算中短暂停核一次，读取父 ACB 环境的预约指针、同组相位和成员句柄。原始输出为 `schedule-parent-boot-trace.log`，独立判读增加 `open.vendor_schedule.parent`。要求该指针在同一主搜索列表中、相位读回一致、父句柄匹配 Host 记录。离线检查接收试验目录和当前文件中的固定 SDK 发行件，不连接设备。

对于已登记 309 的固定 `0xfc20/0xfc22` 候选，冻结计划可在 `vendor_schedule: true` 上改用 `vendor_peer_phase: true`。选项与 `vendor_schedule_parent` 互斥。输出 `peer-phase-boot-trace.log` 记录原厂地址表查询、匹配槽位的 20 B 记录、组相位写入操作数及实际父相位。采集入口仍为 `observe_3372.py --trace-vendor-schedule`，沿用上文的依赖和复位范围。读者在 `open.vendor_peer_phase` 比较组及父句柄、登记地址和唯一受保护 B2 的相位投影，并保留原 OPEN 总判据。静态指令来源和离线复现如下，均只读取文件。

固定 2 MHz 方格固件的计划可使用 `vendor_schedule: true` 和 `vendor_crc_init: true`，与其他两种排程取证互斥。沿用同一配对入口和签名、回读证明。此次在 `0x3e410` 停一次，只读所属子链、组参数和三处 SED CRC 字段，恢复触发器与蓝牙核后输出 `observed-3372/crc-init-boot-trace.log`。两板各复位一次，无烧录或 IQ。原始目录的 `run-once.sh` 是固定一轮的现场命令，`frozen.sha256` 记录工具和身份。离线运行 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py artifacts/ws63-audio/hi3372-b0-crc-init-20261207`，从 `open.vendor_crc_init` 查看读回与受保护 B0 的同事务结论。正式 OPEN、后续事件 CRC 和 RF 继续分别判定。

同一固定布局可单独选择 `vendor_first_iob_event: true`，与 `vendor_crc_init`、父预约及 peer phase 停点互斥。沿用 `observe_3372.py --trace-vendor-schedule` 和配对的 `observe_309.py`。方格在 `0x3cd18` 验证回调与子链句柄后读取父／子 SED，复用 AP2 恢复和装机校验。309 在开窗前执行 nRESET。输出为 `observed-3372/first-iob-event-boot-trace.log`，不烧录、不采 IQ。读回使用固件实际的 228 B SED 步长，初版以 226 B 清理长度作步长的记录由离线判读拒绝。离线运行以下命令，从 `open.vendor_first_iob_event` 核对原始 SED 地址和同轮 B0/B2。停点发生在回调入口，耗时会扰动后续调度。

```sh
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py \
  artifacts/ws63-audio/hi3372-first-iob-event-sed-stride-20261207
```

```sh
p=tools/ws63_audio/hi3372_peer
t=artifacts/ws63-audio/hi3372-peer-phase-operands-20261207-r3
PYTHONPATH=tools/ws63_audio:"$p" python3 "$p/compare_native_parent.py" "$t"
PYTHONPATH=tools/ws63_audio:"$p" python3 "$p/audit_controller_open.py" \
  --livemic-peer-schedule --bmic-acb-event-dispatch
python3 tools/ws63_audio/verify_evidence.py index "$t/evidence-index.json"
```

窗口回归在现有主机 CMake 工程中使用 `ctest -R '^directional_exchange_parent_slot_budget$'`。使用冻结的 327 B、4 B MIC 和 24＋24 tick 参数检查 5000 µs 仍被拒绝，并以重新推导的更高带宽槽预算作几何对照。

`--stock-peer-gfsk-2m` 在同一登记控制候选中调用原厂 `0x2811` 请求双向带宽枚举 1。复用原来构建命令并加此开关，输入与输出相同。候选部署仍由现有 P2 和 309 串口入口完成，整段读回后才能开始观察。冻结命令分别在 `hi3372-b0-phy-control-20261207/{build-fangge-command.txt,build-ws63-replay.sh,run-once.sh}`，编译与两条离线判读命令不接触设备，运行 `run-once.sh` 会写入两板应用分区并复位。控制中只比较真实 B0 的帧型、带宽、导频、PDU 及对端给出的精确时隙，原厂应答、ISO 安装、正式 PCM 和 E310 独立验收。旧 1 MHz 固件输出仍可按原版本重放。

```sh
p=tools/ws63_audio/hi3372_peer
trial=artifacts/ws63-audio/hi3372-b2-parent-reservation-20261207
PYTHONPATH=tools/ws63_audio python3 "$p/compare_native_parent.py" "$trial"
PYTHONPATH=tools/ws63_audio python3 "$p/audit_controller_open.py" \
  --bmic-acb-event-dispatch --livemic-peer-schedule --livemic-acb-offset
```

镜像审计需要 `ar`、`llvm-objdump` 及固定 headset／microphone SDK。它报告 Host 重传参数命令的匹配描述项，以及 LiveMic 连接前的地址登记、两条 Controller 动作和 B2 地址表查询。输出是静态 ABI 证据，包括库、对象和指令片段身份。地址登记是否在运行期生效及是否改变 B2 查询结果需要独立实板证据。

`--stock-peer-schedule-control` 在原厂 offset 对照上增加 LiveMic 连接前登记。构建需要固定 headset／microphone SDK 与原有签名工具，只读 SDK，输出应用、ELF、map 和输入清单。候选在正常扫描确认固定 309 对端后调用 `sle_set_peer_device_addr_with_type(8, 1, peer)`。核对同一 native 节点的提交、实际 DLI、返回、原始完成及退休。只有成功完成才连接，后续 Host 配组还须匹配组 8。正常退场或连接前失败且资源已静止时，同样记录 `0xFC22` 的真实清除结果。超时和仍持有资源时保留原始故障及清除状态。

```sh
p=tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-live-peer-schedule-20261207
python3 "$p/build.py" ../hi3372/headset "$d/candidate" --native-label-control \
  --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
  --stock-peer-schedule-control -j12
PYTHONPATH=tools/ws63_audio python3 "$p/compare_native_parent.py" "$d"
```

实板运行脚本保存在试验目录，依据该目录冻结的应用及恢复包先完整读回方格 ACPU，再烧录、完整复读并复位。309 复用已核对的 T 应用并复位一次。运行会修改方格应用，开启一次空 ISO 控制观察，结果进 `observed-3372/peer-schedule.bin` 和两端 UART。独立判读只读已捕获文件，输出 `peer_registration` 及独立的 OPEN 结果。

加 `--include-xts` 时也检查 microphone SDK 附带的固定 XTS 测试镜像。按其已核对的加载基址解析，VMA 保持原值。此选项仅生成离线对比，部署规则无变化。

加 `--feature-snapshot` 可读入已有的 bmic `0x0403` 实板证据目录。工具校验 `result.json`、原始 `local-features.bin` 和 `bt-live-code-info.bin`，再把原始完成中的 10 B 与各加载镜像 VMA `0x550` 的候选数据逐字节比较。输出分别给出原始 HCI 完成、装机 bmic 的标准角色位、各静态镜像的地址与文件偏移。运行态角色位仅适用于已实读的 bmic 镜像。此命令不连接、复位或烧录设备。

```sh
d=artifacts/ws63-audio/hi3372-llcp-rx-dispatch-20261206-r1
mkdir -p "$d"
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py \
  > "$d/pinned-open-tables-with-filter.json"
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio/hi3372_peer \
  -p test_audit_controller_open.py
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py \
  --include-xts --feature-snapshot artifacts/ws63-audio/hi3372-open-gate-20261206/fangge-live
```

默认审计的 bmic `vendor_radio.b0_sdu` 对应固定镜像 0x55482～0x554B3。
在完整 60 B B0 中，两个 13 位 SDU 从位 400 和 413 开始。首个 PDU
从位 426 开始，共用零基字节 53。该布局只适用于所核对的原厂模式。
`compare_native_parent.inspect_vendor_context` 在原鉴权入口证据上复核
两向 320 B 及退休记录。无完整前导或仅有低 11 位的 T 长度均不足以通过。
离线复核用 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_audit_controller_open test_compare_native_parent`。

加 `--host-group-completion` 会用 `ar` 和 `llvm-objdump` 从各 Controller 对应的固定 SDK Host 归档只读提取 `gle_isom_core.c.obj`。JSON 保存归档、对象和函数代码 SHA-256、匹配的分支入口及跳转偏移。指令或重定位变化时退出失败。此检查只读 SDK 和历史证据，不访问硬件。

```sh
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py \
  --include-xts --host-group-completion \
  --feature-snapshot artifacts/ws63-audio/hi3372-open-gate-20261206/fangge-live
```

### 离线复核两端的主服务发现

`compare_services.py` 使用 Python 3 标准库，仅读取试验目录。输入为 309 当次 `observe/` 的 UART、身份与广播触发回执，以及 Hi3372 签名版 `4de5f201…` 当次 `observed-3372/` 的三份 RAM 快照和回执。它核对两端回执、广播字节和连接地址，逐项给出配对与鉴权、信息交换、FIND 是否受理、原生完成状态和两个服务范围。WS63 向 Hi3372 发起的查询在反向单独列出。所有连接号均为板端本地值。工具不需要设备连接，无烧录、复位或状态变更。

```sh
d=artifacts/ws63-audio/hi3372-peer-air-ssap-20261205-r1
python3 tools/ws63_audio/hi3372_peer/compare_services.py "$d" > "$d/independent-services-r1.json"
python3 -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_compare_services.py
```

退出 0 要求 Hi3372 客户端鉴权完成并找到 0605／0606，同时 309 原生入口记录了同一连接上的主服务请求。仅客户端已确认时保留独立字段。退出 1 表示观察有效但判据未满足，退出 2 表示文件或试验身份核验失败。持久化绑定和 PCM 交付需要另行验证。

被动 MTU 候选在 `ws63_passive_mtu` 报告 309 原厂 `mtu_changed_cb` 的端点、事件数、状态、MTU 和原始 `callback_version`。工具按同一已准入连接核对 309 的服务端回调与 Hi3372 发起方的信息交换结果。两端均成功并确认 251 才能判本轮 MTU 通过。WS63 公开头 `sle_ssap_stru.h` 将 `ssap_exchange_info_t.version` 定义为预留字段，服务端回调中的值只用于记录。WS63 的本地主动客户端 `INFO` 使用独立结果列。该候选只接受对端发起的交换，可以正常没有本地主动完成事件。旧固件缺少 `QUERY_MTU_END` 时显示 `not_instrumented`。

### 从 r8 原始 RAM 独立复核 PCM 能力

`compare_capabilities.py` 读取同一轮 `observed-3372/{discovery,connection,services,capabilities,peer-cache}.bin`、其 SHA 回执、309 广播触发及原始 UART。依赖 Python 3 标准库及本仓已有的音频属性解码器。命令仅离线解析，不烧录、复位或访问设备。

```sh
trial=artifacts/ws63-audio/hi3372-peer-air-caps-20261205-r1
python3 tools/ws63_audio/hi3372_peer/compare_capabilities.py "$trial" > "$trial/independent-capabilities-r1.json"
```

r8 的签名镜像为 `0e90928c…`，ELF 为 `dec89433…`。目标编译器给出的布局与 ELF 符号一致：`hi3372_pcm_caps_record` 位于 `0x60006bc4`（96 B），`hi3372_pcm_peer_cache` 位于 `0x6000f678`（1732 B）。缓存偏移 20 有 32 个 16 B 属性行，偏移 532 为操作指示，偏移 660 为 1024 B 数据池。工具将目标值指针换算到本次快照的数据池内，要求每项拷贝位于连续、互不重叠的已用范围。独立解析器检查服务范围、AP、属性组引用、流用途位图及 PCM 能力，并逐方向对照固件选择的动态句柄。r7 镜像缺少能力任务，遇到该版本会复核既有服务阶段并明确输出 `not_built_in_this_image`。

退出 0 表示本轮两方向各有匹配的远端 PCM 能力且与设备选择一致；1 表示尚未取到这样的结果，可以查看失败阶段、原厂请求或应答状态；2 表示证据文件、身份或布局错误。该结果限于指定 16 kHz／16 位／单声道格式的能力交集。CONFIGURE、ISO、START、正式 PCM 回调及消费继续单独验收。

### 本机标准特性查询

`build.py --local-feature-control` 使用固定的 `demo_bmic_rx` Host／Controller 输入。在 SLE 启用成功后用原厂 Host 队列提交一次 `0x0403`。候选不扫描、不连接，记录固定大小，不修改 Controller。构建及以下 C 测试仅操作本机文件。

```sh
p=tools/ws63_audio/hi3372_peer
sdk=../hi3372/headset
python3 "$p/build.py" "$sdk" <新构建目录> --local-feature-control -j12
test_dir=$(mktemp -d /tmp/ws63-3372-local-feature-test.XXXXXX)
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$sdk/include" -I"$sdk/include/osal" \
  "$p/peer_local_features.c" "$p/test_peer_local_features.c" -o "$test_dir/test"
for scenario in n a t x d s
do
  ASAN_OPTIONS=detect_leaks=0 "$test_dir/test" "$scenario" || exit 1
done
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s "$p" -p 'test_*.py'
```

部署复用 `--from-controller-group`，输入为同一窗口的前任签名应用及 B4 全区回读。P2 加载器启动、安装与写后正常启动会复位方格并写其 ACPU 应用区。安装在写前、写后分别完整比对指定范围。使用同一候选的 ELF 和本轮安装回执读取记录。

```sh
python3 "$p/observe_3372.py" <试验目录> <试验目录>/flash3372 \
  --local-features --service-elf <构建目录>/application.elf
```

该观察入口通过 HSLink 短暂停核，先读取 ACPU 与 BT 各 72 B 代码信息，与已验证的写后读回及固定 SDK 签名 BT 镜像一致时再读原始 HCI 记录，最后恢复运行。输出包括代码信息对照、`local-features.bin`、解码 JSON、SWD 日志和结果回执。代码信息比对只覆盖这两处字节。本步骤不发 HCI、复位或烧录。原始完成成功、10 B 位图完整且原厂命令退休后才解码标准 G／T 位。

重复读回时加 `--snapshot-out <artifacts/ws63-audio 下尚不存在的目录>`，继续传原试验、原 P2 回执和同一个 ELF。工具保留首次回执和全部历史快照。

### 原厂 ACB 相位对照

`build.py --native-label-control --target-309-address 026300000309 --stock-acb-offset` 在选定的方格 G 测试入口启用原厂 `sle_set_acb_offset(40)`。只有收到 `0xfc0b` 成功完成并由同一原厂命令节点正常退休，才启动扫描。原值 40 的时基仍待实测。用上面的 Controller C 测试命令加 `-DHI3372_NATIVE_FIXED_GROUP -DHI3372_STOCK_ACB_OFFSET`，再运行 `offset-ok`、`offset-api-error`、`offset-status-only`、`offset-rejected`、`offset-no-retire`、`offset-foreign-retire`、`offset-transport-error` 和 `offset-payload-conflict`。

部署复用 `--from-controller-group`、`vendor-open-capture-309` 前任签名及完整 B4 回读。`observe_3372.py` 以候选 ELF 和本轮 `flash3372` 回执为输入。先用 `--boot-check` 在正常启动后短暂停核，核对 ACPU／BT 代码信息并读取 `acb-offset.bin`，随后恢复运行。配对观察另需同轮固定的 309 固件及整区只读回执。`compare_native_parent.py` 独立读取 `acb_offset` 和 B2 的父窗口准入记录。构建、制包和离线判读只访问文件。部署写方格 ACPU 应用区并复位，条件满足后控制对照会复位两块板。冻结输入、执行步骤及输出见[互通记录](../../../docs/ws63_audio/hi3372-interop.md)。

离线使用 `audit_controller_open.py --bmic-acb-offset-dispatch --livemic-acb-offset` 复核固定 SDK 的描述项、动作与回执入口。`hci_mailbox_evidence.py --stock-acb-offset <正向快照> <反向快照> <acb-offset.bin>` 用已退休的 IPC 后缀核对相同签名应用下的请求、应用记录和原始 A2 包。短 A2 也保留原样，只有唯一匹配的真实回执和原厂 Host 记录一致时才确认。两个离线命令都只读文件，无需连接设备。

`trace_stock_acb_offset.py <已验证部署目录> <同版 ELF> <新输出目录>` 先用独立 SWD 会话核对装机 ACPU／BT 和恢复主核，再打开新会话复位方格一次。启动早期最多等待 7.5 秒命中匹配的 `0xFC0B` 解包器，并核对同一对象的参数写入及 ROM 发回执入口。工具保存执行触发器、调试寄存器和两个核的运行状态。`--ipc-only` 在同一次启动中读取两条 IPC 环并恢复主核，且不复位。参数写入的执行证据和 Host 完成事件单独判定。两种模式都需要已固定的 FangGe HSLink 及 OpenOCD；不烧录、不操作 309 或 E310。

隔离 B2 相位对照另加 `--stock-acb-offset-phase-control`。只允许在绑定的原厂命令正常完成，或确切本地超时且原节点已清退后扫描。成功位仅由原厂匹配完成置位。C 夹具在上一命令另加 `-DHI3372_STOCK_ACB_OFFSET_PHASE_CONTROL`，测试 `offset-native-timeout`、`offset-late-timeout`、`offset-bad-timeout`、`offset-foreign-timeout`。实板沿用同窗口 P2 安装及原有 309 应用全区校验。`observe_3372.py` 在同一次启动定位蓝牙核写入，`compare_native_parent.py` 在核对跟踪及控制证据后分别报告参数回执和 B2。固定输入与输出范围见[互通记录](../../../docs/ws63_audio/hi3372-interop.md)。

### 309 G／方格 T 的原厂 B0 对照

复用历史反向鉴权构建参数，另加 `--vendor-b0-tx-length --vendor-b0-probe`。版本锁定为方格同一 public 地址、单成员 320 B／10 ms 的受保护控制对照。SDK 构建只访问文件，输出签名镜像、FWPKG、ELF 和发布链路检查。Clang 主机测试目标是 `test_native_llcp`，CTest 用例为 `native_llcp_vendor_b0_publication`。

部署使用 `serial_flash.py --peer-announcer` 和 `observe_309.py --readback-build` 校验 309。方格沿用 `loader_download.py --from-controller-group` 和精确同窗口前任证据，`observe_3372.py` 通过原有启动和退休记录复核。部署写两块指定板的应用区并复位，观察会再次复位两板。原始步骤和冻结输入见[互通记录](../../../docs/ws63_audio/hi3372-interop.md)。B0 发布序号、ACK 和租约退休在终态任务日志输出，B1 使用同一受保护父链的原生入口记录。无媒体源和 E310 IQ。

`python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <试验目录>` 读取此次冻结控制轮的两端记录。分别报告实际原厂 ACK、租约释放、B1 原生入口收包及父连接退休；按受保护父代次、角色、对端地址及组／标签匹配 B1。它不操作设备，未匹配结果保留原始入口行。

`observe_3372.py <新试验目录> <安装回执>/flash3372 --service-elf <已核验ELF> --announcer-trial <309安装回执目录> --trace-vendor-b0-t` 在固定一轮、零媒体的反向对照里，透过 AP2 观察方格原厂 B0 入口、缓存及实际后续队列提交点。它需要独占方格 P2/HSLink、已验证的镜像和 `plan.json`，会复位并短暂停核。输出包括每次断点命中或超时、清理及两种 live code info 的指纹。伴随的 309 观察照原流程复位，两个观察器均不写 Flash。判读使用上面的 `compare_native_parent.py`。

### 方格 T 的原厂 Host 标签报告

在隔离地址上构建早于 CONFIGURE 注册的标签观测版。仍由一张原厂 ISO 回调表拥有请求和状态；观测不发标签更新命令。

```sh
p=tools/ws63_audio/hi3372_peer
python3 "$p/build.py" ../hi3372/headset <新构建目录> \
  --native-incoming-open-control --target-309-address 026300000309 --observe-incoming-label -j 12
PYTHONPATH=tools/ws63_audio python3 "$p/compare_native_parent.py" <试验目录>
```

方格部署使用 `--from-controller-group`、已通过完整 B4 回读的 `native-incoming-b0-isolated-309` 前任及候选 ELF。正常观察沿用 `observe_3372.py … --service-elf … --announcer-trial …` 和 309 的已部署回执。30 秒控制窗口期间不设 AP2 断点，窗口结束后短暂停核核对 ACPU／BT 代码信息，再读取 `native-incoming-label.bin` 并恢复运行。观察会复位两块板，只有部署阶段写方格 ACPU 应用。离线结果的 `vendor_b0.host_label` 报告 Host 入站类型 0x0061 的次数、有界前缀和实际标签回调参数。应用回调、B1 原生入站和正式 PCM 维持各自判据。C 夹具在入站成员测试编译命令上增加 `-DHI3372_INCOMING_LABEL_OBSERVE`，运行同一组 `incoming-*` 用例。

`audit_controller_open.py --sdk-root ../hi3372 --bmic-long-b2-compose` 使用同一固定签名 BT 镜像和 ROM 符号表，输出 `bmic_long_b2_compose` 的 36 B 长包字段位置、清零范围和原厂发送边界。此模式读取本机文件，无设备操作。它只覆盖携带显式图的已核实分支。

### 长 B2 后的方格 T 成员接纳

在上面的方格构建命令中增加 `--incoming-member-readiness`。此候选保留双向 CONFIGURE 和 RELEASE，在同一父链等待真实 IOB `0x0038`、原厂请求回调及匹配的待接纳 Host 行，再调用原厂 `sle_iso_connect_response()`。活动观察期间没有 OPEN、START、标签更新或蓝牙核停点。构建、制包及离线判读只操作本机文件。P2 部署写方格 ACPU 应用区并逐字节回读，观察复位两板，309 复用长 B2 候选。

按冻结记录中的候选、前任回读和脚本复现。离线结果的 `member_readiness` 分开列出接纳调用、同步返回和 Host 成员状态。本轮采集没有蓝牙核 `0x152` 状态，因此不能作为 `0x2810` 的准入依据。原始记录、固定次数和设备影响见[互通记录](../../../docs/ws63_audio/hi3372-interop.md)。

仅对匹配的已回读方格就绪候选，可在冻结计划声明 `member_ready_trace`，并给观察器增加 `--trace-member-ready`。该模式复位两板一次，复用 AP2 暂停／恢复，在原厂成员状态写入后读取组、父连接、内部成员和槽。只点验 `0x54d68` 这一分支，停点超时留作未观测。离线 `member_state_trace` 核对状态及与本轮长 B2、Host 回执的身份。它不发送 `0x2810`、不烧录，停点会扰动无线时序。

使用 `build.py` 的上述三项入站选项和 `--incoming-label-response` 构建固定回应版。确认可信 `0x152` 证据后按 `plan.json` 及 `deploy-once.sh` 安装，P2 写前后比对方格 ACPU 应用，既有 309 固件继续使用。该候选在原厂 GLE 工作任务中复核入站组后提交一次标签更新，日志保存从 Host 队列、运输、原厂状态到 309 原生入站的独立记录。没有附加的活动蓝牙核断点。用 `compare_native_parent.py` 离线复核，`label_response` 分别报告命令实际下交、原厂状态及 B4 匹配。Host 测试沿用入站编译命令并增加 `-DHI3372_INCOMING_LABEL_OBSERVE -DHI3372_TRACE_MEMBER_HCI -DHI3372_INCOMING_LABEL_RESPONSE`，另跑 `incoming-label-stale`。

如需明辨原厂标签拒绝分支，已读回的回应版接受冻结计划 `label_gate_trace` 和观察器 `--trace-label-gate`。它复位两板一次，在 `0x51cba` 单点读取同一原厂命令及已选成员，不修改 Flash 和报文。若 AP2 不可访问，保留原始失败并确认设备恢复，单侧记录不可当作无命中证明。

冻结计划可设置 `label_gate_probe=status-window`，在已知正常校验和备用动作的两处状态回传点取证。第二个触发器需可选且未占用。配套 309 观察器增加 `--label-status-parent-window`，记录同父链的 UART 配置和断开位置，定点最迟在 12 秒退场。构建和离线复核只操作本机文件，实板观察复位两板并可能短暂停方格蓝牙核。日志保留触发器恢复和状态原始字节。

同一观察入口的 `validator-window` 和 `origin-window` 分别观察已选成员与组来源条件，继续使用已安装回应版和 309 UART 边界选项。原厂镜像审计使用 `audit_controller_open.py --include-xts`，输出各固定镜像 `label_group_origin` 中的组字段偏移、分支地址、拒绝来源和原始状态。

bmic 的 `label_origin_paths` 同时核对入站组查找、正常初始化、本地组写入和槽配置分支。它将签名镜像中入站初始化的两个来源值与校验器的拒绝值对照。用 `compare_native_parent.py <试验目录>` 重放既有记录时，`label_response.controller_report` 区分拒绝、接受、未观测及记录质量问题，`controller_status` 保留可判读的原始数值。`matching_b4` 只对应 309 入站证据，`fangge_b4_tx=not_sampled` 表示缺独立的发送取证。换向前需要同一事务的发送和接收证据。两命令均只读本地文件。

`audit_controller_open.py --livemic-label-use` 读取配套 SDK `demo_bmic_rx` 的 `liblivemic_service.a` 、`libsle_service.a` 和 `libbth_gle.a`。使用 `ar`、`llvm-objdump` 和固定哈希核对入站接纳、已连接组的 PHY 标签更新及零成员退出，输出 JSON 的 `livemic_label_use`，其中 `phy_update` 区分 LiveMic 的类型 1 与 IOB 的类型 0，`server_iob_accept` 核对接纳分支。该选项只读取 SDK 文件，不连接或修改设备。实板原始命令、回执和 309 观测另用 `compare_native_parent.py` 重放。

`label_response.controller_and_ingress_confirmed=true` 仅表示原厂返回成功且 309 观察到同一组、标签和槽的 B4。现有观察入口没有方格发端原始记录，遇到上述组合时报告 `fangge_b4_transmit_unverified`，该轮保留失败退出码 1。待取得发端证据后，仍需核对同一已鉴权事务的身份和实际 PDU 才能开放换向里程碑。

### 本地组 B4 方向判别

在仓库根目录使用上述 SDK、Clang、OpenOCD 和 P2 工具。构建和检查不操作设备。

```sh
p=tools/ws63_audio/hi3372_peer
python3 "$p/build.py" ../hi3372/headset <新输出目录> --local-label-update --native-label-control \
  --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
  --stock-peer-schedule-control --stock-peer-gfsk-2m -j8
```

只允许这一已登记对端的 2 MHz 原厂控制候选。G 方格本地组成员 UP 且 Host 行一致后，应用任务调用一次公开 `sle_iso_update_member_label(0, set, 1, member, 0)`。第 5 个实参为已配置槽。新增 journal 阶段 `update_return` 记录同步返回。最多等待 800 ms 观察异步命令退休，断链或异常提前结束等待。命令退休与成员清退独立，按原控制流程处理 RELEASE。没有 PCM 源或媒体 START。

在固定 SHA、前任整区、P2 恢复包和双方部署回执核对后，使用现有 `--from-controller-group` 的 prepare/apply 与 `--boot-check`。apply 会写方格应用区并复位。309 的 `serial_flash.py --peer-announcer` 会复位并写其应用区。冻结计划设置 `vendor_schedule`、`vendor_b4_tx`、`stock_bandwidth=1`，用 `observe_3372.py --trace-vendor-schedule` 配合 `observe_309.py --label-status-parent-window` 各复位一次。方格观察器使用匹配 ELF 的 16 个快照地址，并在原厂 ROM 发送调用前尝试短暂停核读取 10 B。仅见调用前对象不能证明发出，需核对同一受保护父链上 309 的实际接收。不得把更新结果记作入站组应答或双端 READY。

离线判别使用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <trial>`，只读取冻结计划、带哈希的 UART、启动观察和快照。查看 `open.local_label_update`。仅此子项在已鉴权接收入口、同一组和成员的原厂下交、原始状态、发送前对象、完整 B4、退休全部匹配时通过。发前长度保留为实读值，接收端长度必须为 7，B4 生效时刻独立于 B2。该子项不证明 RF、空口 ACK 或对端安装。工具退出值仍按原有整轮检查，0 通过，1 轮次未通过，2 输入不完整或不匹配。原厂运行期更新和原厂初始 OPEN 分别验收。

原厂首建独立使用 `stock-peer-gfsk-2m-309-r1`，不下交本地组 B4 更新。若前任为 `stock-local-update-309`，同一 `--from-controller-group` 命令按两份签名哈希选择 `stock-peer-gfsk-2m-from-local-update`。必须提供该前任的真实 `--predecessor-readback`，保留 1488 B 尾部。离线 prepare 的恢复包须还原完整前任，apply 写入及首启后仍核对整区和代码信息，不能套用旧轮窗口哈希。

### 309 T 原厂首建安装候选

从仓库根用 WS63 SDK 的构建环境执行，仅生成固件和链接审计，不烧录或复位。输出目录须为新名称。

```sh
python3 tools/ws63_audio/build_audio.py build-fangge-open-309-20261213-r3 \
  --control-node 2 --service-db --service-properties --service-config --service-channel \
  --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
  --device-discovery --peer-discovery --device-server --device-server-peer eeef339b8d5c \
  --query-responder --query-responder-passive-mtu --query-source-config --query-peer-source \
  --query-native-parent --query-native-auth --query-native-open --pcm-secure \
  --device-server-address 026300000309 --query-vendor-context --query-vendor-install
```

仅 `--query-vendor-context` 仍为原对照。新增开关限定一个受保护连接、一次 OPEN、无媒体。B0、长 B2 在原生入口入队，Host 按组、槽、代次、原始到达和现有双 AP 配置取得内部计划。没有向对端发送伪造的标准 0x22。首图、父 CRC、安全代次、真实资源和时限仍须通过安装屏障。`QUERY_VENDOR_PLAN` 为计划约束，`QUERY_VENDOR_CHILD` 配合 `PHY_OBSERVE`、`RADIO_BUDGET`、`PUBLICATION_GUARD` 核对实际构造与末次本机读回。缺失记录不能判通过。单端原生 READY 不证明对端媒体路径就绪。

### 方格 G 与 309 T 的 B0/B2 首次安装

仅适用于固定的 2 MHz、无主动标签更新的签名 G 和登记过的 T 签名件及 FWPKG。
同一份 `plan.json` 绑定两端部署、一次 30 秒窗口、零重试、零媒体、零 IQ。
按已冻结的 `observe-once.sh` 协调已有两个观察器。两块板均会复位，观察器不写 Flash。
方格普通启动后须有两个独立的运行样本，业务期间不设 AP2 排程停点，窗口结束后才读记录。
普通启动不验证 G 的相位查表执行。不要为首建传入 `--trace-vendor-schedule`。

离线运行 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py TRIAL`。
保留原始 JSON 与进程退出码。`open.vendor_radio` 检查 B0/B2 条件值，
`open.vendor_install` 独立核对父代次、首事件复核、发布、子句柄、SED 与时隙读回。
本地计划的 wire 不代表接收过标准 0x0022，子链 CRC 读回也不证明空口种子。
有效 RX、两端 READY、正常 RELEASE、成员与父链退休仍须逐项通过。

首轮成功退场没有输出 PHY 行时，仅 r3 的 ELF 支持离线联合核验。
运行 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/retained_install.py TRIAL ELF`。
依赖 Python 3.10+、原试验回执、原始 UART、方格记录和 309 原位两次 AP1 读取的
`retained-first/`、`retained-second/`。命令不访问板子。工具检查固件、读回地址及长度、两次运行状态、
完全相同的字节，并把留存结构与 B0、B2、READY、首事件、清退逐项核对。
输出独立 JSON，不改原始 UART 结果。该 DWARF 布局只对固定 r3 使用，不能用于其他 ELF。

`audit_controller_open.py` 的 `profiles.bmic.vendor_header_length` 输出签名镜像中的 0x2811
动作入口、传给头长设置例程的值、存储地址及关联收发指令的文件偏移。依赖同版 SDK，
离线运行，不访问硬件。该输出不能代替媒体活动期读数。

### 原厂 G 单成员 Host 数据路径候选

同机 SDK、原厂 bmic 与上文 2 MHz 配组条件不变。只对固定 309 对端的 2 MHz 原厂 G
组合开放 `--host-sdu`，不与本地标签更新或其他回调表组合。使用同一成员的原厂 ISO
回调槽 8/9，DLI ID 0，候选格式 0，无附加 codec 配置，分别发 0x280d TX、RX，
反向撤销 RX、TX 用 0x280e。后一个方向拒绝也须撤销已建方向。超时仍有待决引用时
阻断释放和删组。只证明路径生命周期的候选不下发 START。

```sh
p=tools/ws63_audio/hi3372_peer
python3 "$p/build.py" ../hi3372/headset artifacts/ws63-audio/path-build \
  --native-label-control --target-309-address 026300000309 --stock-acb-offset \
  --stock-acb-offset-phase-control --stock-peer-schedule-control --stock-peer-gfsk-2m --host-sdu -j8
python3 "$p/host_path_evidence.py" TRIAL/observed-3372/host-paths.bin
```

以上构建及离线分析不访问设备。输入为同一 SDK、原厂库和每个方向的原始下交、完成、
回调记录，输出是 ACPU 签名件、ELF、map 及独立 JSON。
260 B 的 `hi3372_pcm_iso_paths_record` 保留组号、成员、连接和句柄。仅 API 返回 0
不证明路径已建立。代码中的 0xa4 适配能链接不证明实际收到媒体。
主机夹具编译与运行见 `hi3372-host-path-309-20261213/{test-iso-paths.sh,test-method.sh}`。

该方格路径候选的前任须为已实装的 6924dffa…，整区原值 a3bfb105…。
`loader_download.py` 的 prepare 沿用前任签名与完整回读，离线准备安装及反向恢复包。
apply install 在 P2 同一会话先读取 [0x14b000,0x14c000) 末扇区，核对原始 ACPU 备份，
再核对 [0x2d000,0x14c000) 全 287 扇区。两读不符均禁止写入。烧写后逐字节核对，
保留 2544 B 尾部。路径试验目录中的 `prepare.sh` 不操作设备，`install-3372.sh`
会复位方格并写入，`observe-once.sh` 会复位方格与 309，后者沿用已核实的 309 r3 部署。
`observe_3372.py` 固定 ELF 与 17 个对象，`host-paths.bin` 和 `native-member.bin`
须匹配同一连接、组、成员和句柄。正常启动不打开 AP2 排程断点。

离线重放先按方格签名应用 SHA-256 选择 ELF 中的 `hi3372_pcm_peer_cache` 地址。
早期 2 MHz 调度镜像为 `0x6000fdf8`，Host 路径镜像 `98a0ec54…` 为 `0x6000ff78`。
新增镜像需以 `readelf -sW TRIAL/fangge/application.elf` 核对对象地址、大小及采集清单。
不得用 RAM 中的 table 指针反推基址。下列命令只读本地记录，分别输出能力和整轮结论。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio
python3 "$p/compare_capabilities.py" TRIAL
python3 "$p/compare_native_parent.py" TRIAL
```

**Host 撤销交错回归。** 在仓库根目录执行
`bash tools/ws63_audio/hi3372_peer/check_host_paths.sh /tmp/fg-paths-$(date +%s)`。
依赖 clang、ASan/UBSan、Python 3、相邻 headset 与 microphone 头文件。
仅编译本机夹具，创建新目录保存可执行文件、260 B 记录和解码 JSON，不连接或复位设备。
命令、完成与断开来自模拟。v1 原始记录保持原判。v2 只改变回调记录的保留字节，
操作内偏移 47 的 0 表示未观测，1 表示撤销回调时成员仍匹配，2 为不能确认匹配，
3 为回调时匹配、处理时同一成员 DOWN 且行已清，按命令、原始完成和回调仅结算本方向。
若撤 RX 后已 DOWN，撤 TX 未提交时整轮不得判清退成功。任何版本的路径确认均不证明 PCM 交付。

针对 r3 留存的最后一次失败，在本地执行
`PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/retained_install.py TRIAL R3_ELF --failed-preflight`。
只读原始 UART、r3 原回执、两次 AP1 状态及方格快照。仅当 verified_last_failure 为 true
才可采信最后的参考与过期判定。整轮未通过，始终退出 1，不能用最后结果推定首次返回值。

**双端故障判别候选。** 固定方格 `stock-host-path-guard-309` 和 309 r5，禁止跨版本配对。
沿用相邻 SDK、离线 prepare、P2 下载、AP1 和两个原有观察入口。运行目录
`artifacts/ws63-audio/hi3372-host-path-guard-20261213/` 的 prepare.sh 仅离线打包，
以首个 Host 镜像 287 扇区整区回读为前任。新旧范围相同，写前仍要独立读取末扇区。
install-3372.sh 会复位方格、核对原像、写应用、完整回读并核验首启。
install-309.sh 只对 23121309 执行复位、应用下载和整区回读。禁止对有其他任务的板运行。
freeze.sh 核对部署并冻结一次观察。observe-once.sh 复位两板，只做一轮控制观察。
两板的读回、启动身份、原始文件与 plan.json 供 compare_native_parent.py 离线核对。
仅诊断恢复使用芯片复位。前次断链、未释放资源和未发送命令仍按失败记录。

#### 复用方格 0614 服务端做反向控制发现

在仓库根目录使用本机 headset SDK、配套 microphone 头文件、原厂工具链和
rsync。以下命令仅在临时 SDK 副本构建，输出须选用新目录，不访问串口、
复位或写 Flash。离线夹具依赖 clang、ASan 和 UBSan。

```sh
p=tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio
bash "$p/check_peer_control.sh" "$d/peer-control-host"
python3 "$p/build.py" ../hi3372/headset "$d/peer-control-fangge" \
  --native-label-control --target-309-address 026300000309 --stock-acb-offset \
  --stock-acb-offset-phase-control --stock-peer-schedule-control --stock-peer-gfsk-2m \
  --host-sdu --peer-control -j8
```

`--peer-control` 仅搭配原厂双向路径配置，不启用 `--ssap-db` 或标签更新。
在原生 0614 同一 server 上增加 0605，使用 SDK 返回的服务到最后事件的
句柄范围注册方法回调。请求按 server、conn、当前已鉴权父代次和方法
句柄核对。不能将这个接口的连接号或句柄传给使用 device/instance/item
的 SSF 接口。启动及请求计数保存在 `hi3372_control_record`，版本 1，
100 B，离线可用本轮 ELF 核对符号。原 0614 记录仍为 92 B。
最初的 87dc775e 只发布方法与事件。后续同一开关还发布可读的
1015/1016，原厂授权读需 need_rsp 和 need_authorize 均为真才回复。
旧 0614 自动读不另回。新增 hi3372_ap_read_record（340 B）与
hi3372_local_audio_record（52 B），地址以当轮 ELF 为准。两个方向真实
CONFIGURE 应答核对之后按本地源、宿方向挂接已确认的配置。只在双向
路径均为本轮活动成员时建立本机关联。先运行上述测试，再用
`bash "$p/check_host_paths.sh" "$d/peer-path-check"` 回放路径及成员场景。
这些夹具均不访问设备。本构建不执行媒体启动，尚无完整 0606 服务。

#### 方格 G 原厂成员上的一次双向媒体窗口

在上述 2 MHz、标签控制、相位控制、`--host-sdu --peer-control` 命令追加
`--native-media`。配对的 309 T 为现有受保护的 `--query-peer-control --query-media`。
构建仍在 SDK 副本内，输出到新目录，无烧录或复位。旧命令保留原行为。
`bash tools/ws63_audio/hi3372_peer/check_peer_control.sh /tmp/fg-media-check`
使用 clang、ASan、UBSan 和两个 SDK 的头文件，目录须尚不存在。覆盖控制回调
延后、同一成员借用、两方向 START、ICB 容器、数字消费、背压和退场。
模拟原厂 API、收包、对端、时钟和 credit，不能作为实板证据。

方格应用任务在本地 AP1 源和对端 AP2 音宿的真实成功响应后接收反向 START。
一个有时限的槽保存原始请求号和方法。仅绑定当前 RX 成员后才应答。复用原有
Host 事件表和单个 0xa4 消费者。3 秒内按绝对 10 ms 相位最多尝试 300 帧，
发送斜坡基址 0x1001，接收 0x8002。逐字节校验，单独留存内容索引和 DLI 编号。
首个有效本地回调确定 60 ms 数字预缓冲起点。后续不随到达重置。错过一整周期
的帧不补播。STOP 停产、拒绝新交付、排空已接收尾帧并检查额度，再撤路径和
RELEASE。响应超时或仍有借用保留现场。首次匹配的 DLI 前缀只代表 Host 边界。

媒体候选使用同一轮的 flash3372、flash309、readback309、observe 和 observed-3372。
在仓库根目录设置 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。
`python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py TRIAL`
离线核对映像、鉴权、反向属性、配置、建链和清退，保留未抵达的首个阶段。
该工具不复位、烧录或触及板子。控制通过仍需另验两个方向的真实媒体。

`python3 tools/ws63_audio/hi3372_peer/media_evidence.py TRIAL` 从同一目录核验
双端签名、包身份、串口哈希、复位边界和方格留存快照。输出 JSON，分别给出
本地生成区间、请求回复、首次 ICB、300 位发送/回调/消费记录、DLI 序号、
停止和额度快照，以及 309 的完整行。缺少终态、全零或破损记录不能补算成成功。
退出 0 仅代表本脚本两端本地检查通过，还须独立复核控制、清退、无线及时延。
不读设备，使用与控制复核相同的 PYTHONPATH，仅需 Python 标准库及既有工程工具。

故障重放同样保留失败退出码。仅在唯一会话的行完整、计数与签名直方图闭合时，
`descriptor_suffix_inference` 才给出有条件的连续错误描述符区间，前提是前四次
错误时子 SED 均可读。该区间不用于估算丢帧。方格 v1 的 `fangge.available` 区分
初始化、STOP 和退休时实际采集的字段。不可用时保留原始数值，不据此判断回收。
未观察到回复且调用返回槽为零时，`stop_submit_confirmed=false`，实际下交未知。

309 的 RX_BOUNDARY 只在媒体诊断构建退休后出现。boundary_accounted 校验单绑定
的原始长度分桶、同步原厂解析调用与内容交接。历史无此行时不补算。事件号是 309
本地值，长度为 RXPD 原值，forwarded 只表示进入现有接收函数。
RX_LENGTH 与 RX_BOUNDARY 配对时，length_accounted 另核对实际查询结果、
同一调用的分派数与 cookie。valid−queried 为未见长度查询，不能当作返回零。
少四字节仅为数值差，不能推断 MIC 验证通过。该工具不下载 IQ 或操作 E310。

#### 方格媒体故障快照

`--native-media` 保留 544 B 的 `hi3372_media_boundary` 和 960 B 媒体记录。
媒体记录 v2 在偏移 956 的原填充区存放 `before_start`。它计入同一成员
在 START 响应提交、AS 完成和存活复核结束前收到的 ICB。该分支只释放缓冲，
不前移 PSN，不启动播放。STOP 已关闭入口时归入 `stopping`。v1 无此读数。
用下方 `check_peer_control.sh` 的 `pending-success`、`pending-failed`、
`pending-stop` 同时验证普通模式和 400 ms 先收模式。脚本中模拟控制返回和时钟。
四个槽分别对应本地源关联、双向循环返回、本地 STOP 返回、对端 STOP 调用返回。
调用返回包含提前退出。仅比较同一次启动、同一绑定；入口按整个启动累计，credit
为 Host 全局瞬时值。没有该槽时不推定 0，没有真实退休时不填最终值。

以下均为离线命令。构建沿用本节 SDK 副本参数，`BIN` 为 SDK 的 LLVM 工具目录。
主机脚本沿用 clang、ASan、UBSan、Python 3 和工程依赖，传入未创建的输出目录。
最后一条读取同一快照目录下的 media-boundary.bin、local-audio.bin、media.bin，
仅对三份本地记录交叉核对，不验证固件部署、远端成功或退场。不会复位或烧录。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 "$p/sdu/check_link.py" "$ELF" "$BIN" --native-media
bash "$p/check_peer_control.sh" "$OUT"
python3 "$p/media_evidence.py" --boundary-only "$OUT/boundary-k"
```

原 `--media` 检查 SSF 设备 ID 路径；`--native-media` 检查已鉴权父连接、已安装
成员和原厂发送包装。新 ELF 地址必须独立核对，禁止复用旧实板镜像的固定读数布局。

#### 首个同成员 Host TX

本版 `--native-media` 还保留一份 400 B 的 `hi3372_first_tx_icb`。复用本节的
`p`、`BIN`、`PYTHONPATH`。以下命令仅访问本地文件，既不烧录也不复位。

```sh
python3 "$p/sdu/check_link.py" "$ELF" "$BIN" --native-media --first-tx
bash "$p/check_host_paths.sh" "$NEW_OUT"
python3 "$p/media_evidence.py" --first-tx "$SNAPSHOT"
```

第二条使用 clang 与 SDK 头文件生成独立的 C 夹具、二进制记录和 JSON。
最后一条除上节的三个文件外，还需要同轮 first-tx-icb.bin 和 host-paths.bin。
四个故障观察槽完整且首个匹配的 0xa4 下交满足本地检查才退出 0。检查包括
真实成员关联、非中断有效时刻、长度、逐字节斜坡、序号、受理位图和传输返回零。
保留其他返回码和不完整首包，不选择后续成功包。仅 `--boundary-only` 仍可复核
旧版四槽记录。两个入口均不代替固件身份、Controller、空口或退场验收。

### 方格 G / 309 T 首个 ICB 与 RX 长度取证

`stock-native-media-icb` 与旧 `stock-native-media` 保留独立 ELF、整区前像、
配对固件及快照布局。新布局为 26 项，在启动和退场各采一次，不能混用地址。
部署仍走上述签名 loader 和 309 工具，会复位和写入应用区。新方格窗口与上
一版相同，必须提供上一版完整回读，另行复核末五扇区，保留签名后尾部。
`plan.json` 及两板原始回执、UART、快照必须来自同一目录。

以下为离线命令，使用 Python 3 和本工具原有依赖，在仓库根运行，不接触设备。
`--first-tx` 只验证本地首个 0xa4 下交与退出记录，不能证明真实发射或远端回调。
整轮需同时查看控制、两端媒体明细及资源状态，任意缺证保留未通过。

```sh
P=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$P
T=artifacts/ws63-audio/hi3372-media-icb-pair-20261213
python3 "$P/compare_native_parent.py" "$T"
python3 "$P/media_evidence.py" "$T"
python3 "$P/media_evidence.py" --first-tx "$T/observed-3372"
```

控制重放按签名镜像分别校验 ACPU 与 bmic 的 72 B code-info。首包候选的
`media_evidence.py` 另输出 `icb_accounting` 与 `ws63_first_unproven`。
v2 的首次成员 ICB 与非空快照按 `sdu/pcm_sdu.c` 实际分支顺序核对。
`first_disposition` 表示该处计数不可能包含已保存的首笔处置。长度错误
按读状态前后分别算，尚未返回的应用借用单列。只有 STOP、可能先遇到错误
上下文、START 前匹配或没有后续非空读点时，不能倒推首笔已交付。
`last_matched=0` 仅覆盖末次快照以前，`terminal_settled=null` 表示未取得最终
退休计数。检查通过只表示观测自洽，仍须核对实际接收、消费和双方清退。

故障退出测试仍由 `check_peer_control.sh <新目录>` 和 `check_host_paths.sh <另一新目录>`
执行。场景 l 模拟父连接失效，n 模拟同一父链内成员先 DOWN 且有一帧已交付未播放，
k 保留对端 STOP 无响应。读取各自的 `boundary-*/decoded.json` 时分别核对
authorized、stopping、in_flight 和成员身份。stopping=1 只封闭当前接收入口，
不能据此断言路径或组已释放。两条命令只跑本机夹具，不触发复位、写入或通信。

方格 `stock-native-media-down-309` 沿用同一应用区，仅接受 `stock-native-media-icb-309`
的完整实读前像。用 `loader_download.py ... --from-controller-group <前版签名> prepare
<SDK> <新目录> --predecessor-readback <前版整区回读>` 生成安装及恢复包。prepare
不接触设备。apply 会写应用区，使用前必须核实目标、前像和授权。309 继续用
RX_LENGTH 镜像，复用原烧录回执时须标明出处，并另行核实当前回读。

### 方格首次发送描述符单次诊断

仅适用于已装机的 `stock-native-media-down-309` 与 309 RX_LENGTH 原配对。
输入为冻结目录、整区安装证明、首启记录、309 新鲜整区读回和原厂 bmic。
`observe_3372.py "$t" "$t/flash3372" --service-elf "$t/fangge/application.elf" --trace-media-txpd`
需先于既有 309 观测端启动，会复位方格、短暂停核并恢复 AP2，不写 Flash。
首次命中即结束，空包或读取不全也不追加停点。不得在计时或可靠性测试启用。

离线复核使用 Python 3，在仓库根目录执行下面的命令。Tcl 测试使用 tclsh
及可选 jimsh，无设备操作。输入目录示例为已冻结的独立试验，勿再次启动实板。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-media-txpd-20261213
python3 -B -m unittest discover -s "$p" -p test_media_layout.py
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
```

两个回放器输出 JSON，本诊断不返回正常验收成功。先核对 `txpd.checks`、
`txpd_comparison` 及 `first_unproven`。reg_len 是寄存器整数，其余内存原文按
小端解码。halt_read_ms 覆盖命中后的读取段，不代表整个调试停顿。构造结束早于入队，
八字节前缀相符不能唯一识别空口包。未读得前缀时保留 null。

原厂 bmic 的两条条件写图路径可用 `python3 -B "$p/audit_controller_open.py"`
离线核查。需有相邻的 Hi3372 headset 与 microphone SDK。JSON 中
`profiles.bmic.vendor_sed_map` 列出指令范围、文件偏移、散列及调用目标。
只读固件和 ROM 符号，无设备操作。

隔离 TXPD 格式 3 在原停点内各读一次父、子 SED 的 28～33 和 118～121 字节。
只允许原记录对应的 SED 表基址 0x3778、索引 1 和 2、身份完整且 TXPD 不重叠。
两组原始五半字分别存入 `parent_words`、`child_words`，不能取证时均为 na。
`txpd.sed_maps` 分别给出低 76 位、上部 4 位和同次父图投影相等项，允许多解
或无解。版本 1、2 不生成该字段。实际停顿增加量未测，本项仅能判断构造时的
寄存器快照。START / WAKE 观察器继续拒绝停点，不能把这个命令用于现装组合。

`audit_controller_open.py` 的 `profiles.bmic.vendor_tx_pool` 核验固定签名 bmic 的
池初始化字节和八段指令。v1 日志只有构造时的地址、偏移和长度。新读者对
v1 保留 `pool_live`、`item_psn`、`prefix` 为 null（原始缺失时）。
v2 在同一个停点读取池表、队列 PSN 和原始 SDU 字段。只对 H=0、324/4、
实际表项精确匹配且发送块在界的情况尝试读取 DLI 4 B 与随后 8 B。
`constructed_pcm` 仅代表描述符形状符合当前业务配置。另查 `dli_matches_item`、
`first_host_psn_equal` 和 `first_host_prefix_equal`，这些都无法代替完整载荷比对。
未按 v2 复测，现有 v1 窗口不得重启。

`check_host_paths.sh` 包括 path-lost-parent 与 path-lost-member。两例模拟真实
安装回执后的本地借用关闭，断言冲突、错误代次、未决请求、过时回调和 IRQ
不能触发跨代操作。`check_peer_control.sh` 检查 STOP 未下交的哨兵值。
两脚本使用本地 SDK 头文件、clang、ASan/UBSan 和 Python，参数各为一个
新建输出目录，写入主机可执行文件及回执，不复位、不烧录。故障时的
methods.closed 只记录取消控制请求的返回值，不代表路径退休。

### 无 AP2 停点的原厂媒体观测

`stock-native-media-flow-309` 只接受原厂媒体 DOWN 前驱及带 RXPD 观测的 309 配对。
方格应用区仍为 [0x2d000,0x151000)，保留末尾 256 字节。先用原 SDK 的
`loader_download.py ... prepare` 离线生成恢复和安装包，再由已授权流程做整区前后比对。
prepare 不复位，apply 会写入目标。真实观测的 observe_3372.py 和 observe_309.py
会重启目标，本次只在普通启动和观察期结束时读记录，不设 AP2 停点。
同一轮只允许一次 30 秒窗口，源名义 3000 ms，真实时长取两端各自的源记录。

从仓库根目录离线复核，Python 3、Tcl、binutils，仅读既有回执、UART、启动后与退场快照。
缺实际 ELF 的布局用例以测试输出为准。以下命令不操作板子。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
p=tools/ws63_audio/hi3372_peer
t=artifacts/ws63-audio/hi3372-media-flow-20261213
python3 -B -m unittest discover -s "$p"
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
```

27 项快照含 160 B media-completions.bin。解码器按同成员的完成事件、处理前后
pending 与 credit 差值独立核验，并核对 309 的 RXPD_SCOPE 和异常分组。
缺任一组都不能确认本轮，异常槽的长度可能为旧值。原厂事件 9 不证明对端收到帧。

### 方格故障后的本地借用

仅适用于上述 FLOW 签名和固定目录。窗口已结束、同一成员 UP 后 DOWN、两方向
原先均 READY、尚未提交移除时，才允许补充读本地 TX/RX 路径。须先检查
HSLink、P2 和两端采集进程已释放。依赖原 hs-openocd-hi3372 和同一套 SDK。
在前述 PYTHONPATH、p、t 下，`python3 -B "$p/read_flow_borrows.py" "$t" --collect`
会用指定 HSLink 短暂停住应用核，再恢复运行。不复位、不改 Flash、不访问蓝牙核。
一次性输出到 post-loss，先逐字节复核 ACPU/BT 身份、成员、路径、媒体及完成记录，
再只读 56 字节。不得把后读值外推为 DOWN 瞬间的值。

省略 `--collect` 只离线复核。两个本地 cancelled 标志均有效才返回 0，
不替代两方向 0x280e、成员和组的实际清退。任一身份、状态、读数不确定均保留缺证。

### SYSTICK 单变量验证

`stock-native-media-clock-309` 仅从 FLOW 的整区读回安装，保留 32 字节尾部。
309 沿用 FLOW 固件，旧烧录回执标明来源，必须另做本轮 AP1 整区回读。
在上述离线命令中将 t 替换为 `artifacts/ws63-audio/hi3372-clock-window-20261213`。
仅在该签名要求第 28 份记录 media-clock.bin，校验计时频率、请求与准备时刻、
同代次与实际入队。TCXO 仅用于对照。不得把旧 FLOW 的额外借用补读工具用于新布局。

### TX_WIRE 两端原镜像与被动接收

复用 HANDOFF G 和 TX_PD T 的故障退场证据。仅对这对镜像启用该窗口，先复核
上一轮两个原始回执、串口退休及组与路径，再用 observe_309.py --readback-build
执行独立整区 AP1 读回，核对方格 36 份留存记录和两核代码标识。无烧写。测量端
的参数和认证方式见上级 README.txt 的 TX_WIRE。两板观察器分别执行原 PMU
重启和 309 nRESET，必须在接收机就绪后按方格、309 的顺序启动一次。保持
--label-status-parent-window 和配置后 400 ms 的 AP0 观测。保留原 UART、
observed-3372、passive-transition 与恢复记录。live_map.py 仍检查同一事件，
跨事件读数不能当作原子快照。无有效 RF 关联时不得用软件退休声明发射成功。

### 方格和 309 安装指令核对

audit_iob_install.py 只读已有的 5 段固定 ROM 指令日志、本机 SDK 签名 bmic、
ROM 符号及 309 候选 ELF。依赖 Python 3，默认 SDK 在工程同级 hi3372/。
不连接设备、不复位、不读取会话材料。结果为 JSON，非配套镜像、缺段、重复、
探针不符或调试状态未恢复会失败。--export 只向新目录写 5 个指令 ELF，
可用同版 BiSheng llvm-objdump 结合 JSON 的 objdump_mattr 复看。
输出仅证明指令流，不判定运行时 MIC、空口或交付。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/audit_iob_install.py" "$a/hi3372-iob-setter-20261213/session.log" \
  "$a/build-fangge-media-309-rxpd-20261213/ws63-audio.elf"
python3 -B "$p/audit_iob_install.py" "$a/hi3372-iob-setter-20261213/session.log" \
  "$a/build-fangge-media-309-tx-pd-20261213/ws63-audio.elf" \
  --handoff-elf "$a/hi3372-tx-handoff-20261213/sdk/application.elf"
python3 -B -m unittest test_audit_iob_install
```

第二种用法同时固定 HANDOFF 和 TX_PD 两个 ELF。输出 unicast 给出请求中的类型位置、
本地成功分支经过的安装及排程入口。仅核对静态路径。执行、后续改写和硬件实际输入
都保留为 null。缺少其中一个镜像、混用 CLOCK 或更换固件均拒绝。

### 末笔完成事件与成员 DOWN

仅方格原生媒体构建在既有回调处旁录 172 B 的 hi3372_media_credit_tail。
同一个成员的末次事件 9 入、出和首次 DOWN 各占一个固定槽。顺序为本地锁内
序数。原 160 B 的 live 完成账本仍单独判定。字段未齐、代次或成员冲突、
行丢失后重现、计数饱和及 IRQ 中无法取值的情况均不推定回收。
本地组的句柄仍在且状态为 0、连接为 0xffff 时，仅供只读核查。
credit_tail.py 对照旧账本解码，不修改授权、清退或媒体状态。

在项目根运行，需同级 Hi3372 SDK、Clang、ASan/UBSan 和 Python 3。
只生成离线夹具，不连接设备。每个 tail-*.bin 包含原记录 160 B 和尾笔 172 B。

```sh
p=tools/ws63_audio/hi3372_peer
d=$(mktemp -d artifacts/ws63-audio/tail-check-XXXXXXXX)
bash "$p/check_host_paths.sh" "$d/paths"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest test_credit_tail
```

TAIL 仅配对 FLOW 的 309 镜像，保留 CLOCK 计时和单一 ISO 回调。用
`loader_download.py … --from-controller-group … prepare` 从 CLOCK 签名文件、
旧窗口整区回读和原 ACPU 备份离线生成安装与恢复包。具体命令见
`artifacts/ws63-audio/hi3372-media-credit-tail-20261213/package-audit/prepare.sh`。
仅在获准实板窗口使用 P2 apply，它先读扩展扇区和全区，校验后才写入并读回。
`observe_3372.py` 会访问实板并在观测模式复位，禁止并发运行。
以下命令只读已保存的双端记录，输出 JSON，不复位或改写设备。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-tail-window-20261213
python3 -B "$p/media_evidence.py" "$t"
python3 -B "$p/compare_native_parent.py" "$t"
```

`credit_tail` 另列末笔 Event 9 与首次 DOWN 的顺序和剩余额度。缺失、跨成员、
未初始化和不一致记录均不能证实归还。原有 live 判据及旧布局保持独立。

### 方格 STOP 与末笔完成回归

同级 Hi3372 SDK 提供头文件。主机需 Bash、Clang、pthread、ASan/UBSan 和 Python 3。
项目根运行以下离线命令。输出为模拟记录、解码结果及 PASS 日志，不访问设备。

```sh
p=tools/ws63_audio/hi3372_peer
d=$(mktemp -d artifacts/ws63-audio/stop-check-XXXXXXXX)
bash "$p/check_peer_control.sh" "$d/control"
bash "$p/check_host_paths.sh" "$d/paths"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest discover -s "$p"
```

媒体夹具 o/p 在真实接收包装器的 fsm_free 处暂停模拟归还，验证取消与超时隔离。
q/r 在全局额度充足时分别模拟永远未完成及延后完成的成员账。
check_host_paths.sh 在真实组所有者上模拟 Event 9、行替换和 DOWN。
主机时间由夹具推进，以上均不测硬件时延。

`compare_native_parent.py` 的 guarded 记录若包含 QUERY_VENDOR_REPROJECT，
会把它与首次拒绝、同一 OPEN 的父参考、预检及最终安装记录交叉核对。
new_ref=0 仅表示该次立即复查没有取得新参考，poll=-4 表示仍忙。
历史固件不输出该字段，不能从缺失值推断重检成功。原始失败按原判据重放。

309 单变量 OPEN 重检的候选名为 REFRESH。只接受原 TAIL 安装目录的方格签名与
蓝牙核见证。309 的新计划、部署、整区回读及采集都在本轮目录，不能借用 FLOW 的回读。
启动观察时向 observe_3372.py 传本轮目录、原 TAIL/flash3372 和原 TAIL 的
--service-elf，不重复 --boot-check。该入口会在收到 309 新公告标记后执行芯片复位。
回放仍用上面的 media_evidence.py 和 compare_native_parent.py，将 t 换成本轮目录。

309 `--query-media` 构建还检查故障停车后的 LLCP 取证调用。只有已挂接端点完成
受保护的 rearm 后才走该分支，早期失败和普通退出仍保留原入口。缺少上下文或
读回时保留证据不足。用 `PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_device_server_evidence`
检查链接判据，输入为模拟指令，输出为测试结果，不操作设备。正式 SDK 审计读取
实际 ELF 对应的 linked.asm 和 symbols.txt。

### 方格 G 断链后的本地退组

仅 `--native-media`，同一启动、同一已接入双向媒体的本地 0x2811 组。应用任务在
原退组入口复查 CM 断开、控制应答结束、两个本地路径均已取消、RX 停止且无人借用、
Host 成员行和完成账。缺失、超时或仍在借用时不强制清零。原厂命令只允许提交一次。
正常退休仍为 phase 4。phase 8 只标记故障后 0x2804 的请求、完成和 Host 行消失，
`fault_remove_receipts` 不等于两条 0x280e、正常 RELEASE 或允许重用。诊断入口
`compare_native_parent.py` 仍返回未通过。旧构建不用新增的链接检查选项。

以下均为离线命令。依赖同级 Hi3372 SDK、Clang、ASan、UBSan、Python 3，
`ELF` 为新方格应用，`BIN` 为 SDK 配套 LLVM bin 目录。输出夹具、检查结果及调用边，
不写设备、不复位。实板仍需另行冻结应用、原像、回读和窗口。

```sh
p=tools/ws63_audio/hi3372_peer
d=$(mktemp -d)
bash "$p/check_host_paths.sh" "$d/paths"
bash "$p/check_peer_control.sh" "$d/control"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest discover -s "$p"
python3 -B "$p/sdu/check_link.py" "$ELF" "$BIN" --native-media --first-tx --fault-group
```

### FAULT / PARKED 单轮清退观察

`stock-native-media-fault-309` 仅从整区已核验的 TAIL 更新，起止地址与 TAIL
相同，保留末尾 304 B。准备阶段需要旧签名、旧安装整区回读及其 loader 回执，
实装仍需再次读取末扇区及全部前像。使用与该签名匹配的 309 PARKED 和本轮
独立读回。签名、包、两个 ELF、观察地址及证据目录不能混用历史轮次。

`observe_3372.py` 的新列只接受正常启动和窗后读取，不允许 AP2 停点。
`media_evidence.py TRIAL` 在原始文件哈希核对后，额外解码两条本地 path、
故障 STOP、取消结果、额度失效、两类组数和链表端点。cancelled 可以与 READY
并存。phase 8 只核对断链后隔离退组，正常 STOP 和 RELEASE 仍独立要求。
读取和重放命令、写入边界及证据目录见 docs/ws63_audio/hi3372-interop.md。
在仓库根目录执行以下离线测试，无复位或写入。

```sh
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest discover -s tools/ws63_audio/hi3372_peer
```

### 2 MHz 事件回算

在仓库根目录使用 Python 3。只读取窗口目录内的 309 原始 UART 和可用的 SHA256SUMS。
不连接设备，不写原窗口。标准输出为 JSON，任一输入缺证即返回非零并保留其他窗口结果。

```sh
python3 -B tools/ws63_audio/hi3372_peer/test_map_replay.py
python3 -B tools/ws63_audio/hi3372_peer/map_replay.py artifacts/ws63-audio/hi3372-{media-flow,clock-window,refresh-window}-20261213
```

使用审批后的单成员每组一次 GFSK 模式。对每个开始事件用 T 的 live 图和 G 的
四种候选图算信道。same_total 是预测数。event_samples 仅含直接记录的状态，
unsampled 不补齐，bit0 不赋予无线根因。报告中的 RF 信道号与物理序号需分开。

### RETIRE 停车后的 START 证据

从仓库根运行，依赖 Python 3、同级 PARKED 构建、RETIRE 原始归档和只读 AP1 取证目录。

```sh
python3 -B tools/ws63_audio/hi3372_peer/test_retained_start.py
python3 -B tools/ws63_audio/hi3372_peer/retained_start.py artifacts/ws63-audio/hi3372-retire-start-309-20261213
```

仅作该版本的离线复核。输出 JSON，核对 19 个范围双读、实际 ELF、旧整区回执、
原始 UART、方法接收槽、轮询区间及期限。退出 0 代表失败证据自洽，原 START 仍为
FAIL。不会执行采集脚本、连接设备、复位、烧录或写入证据。

### 方格 START 的两份方法回执

`bash tools/ws63_audio/hi3372_peer/check_peer_control.sh <新目录>` 在主机运行 C 夹具，
依赖 Clang、Python 3 和相邻 Hi3372 SDK 头文件。无复位、串口、烧录或网络操作。
原 a～r 媒体样本外，start-* 各保留本地方法记录。用 media_evidence.methods
按版本解析，start_reply 必须另外输入实际路径身份。v1 为 84 B，v2 为 144 B。
v2 的 start 和 stop 位置不变，偏移 84 为 fresh。104、108 为原成员和再次核对
标志。112、120、128、136 为两次调用前和任务取结果时的本地微秒时间。
只有匹配的一次明确拒绝允许一次新请求，原期限内需要新的成功响应。旧记录继续
按原判据读取。用于验证方法的夹具没有无线或第三方验收效力。

### 方格 START 安装包与恢复包（离线）

在仓库根目录运行。依赖 Python 3 和相邻 Hi3372 SDK 中锁定的打包器。输出目录
必须不存在。prepare 只在主机生成两个 FWPKG、逐扇区清单及预期前像，无设备访问。

```sh
a=artifacts/ws63-audio
g="$a/hi3372-start-result-fangge-20261213"
python3 -B tools/ws63_audio/hi3372_peer/loader_download.py \
  "$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin" "$g/sdk/application_signed.bin" \
  --from-controller-group "$a/hi3372-fault-group-20261213/sdk/application_signed.bin" \
  prepare ../hi3372/headset "$g/verified-pack" \
  --predecessor-readback "$a/hi3372-retire-window-20261213/flash3372/after.bin"
```

前 293 个扇区取自 FAULT 的旧读回，末扇区使用原备份预测。pending_extension
记录 [0x152000,0x153000)，写入前须在同一次 P2 会话独立读回该扇区并再读
[0x2d000,0x153000) 全部 294 扇区。两次均须符合预期。恢复目标是原 FAULT
加这个扇区。保留上次失败与原始下载回执。309 的签名件和包由 coupler_rf
成对检查，新增配对不启用 RF 采样。

### START 双端观测版本

使用方格 stock-native-media-start 与 309 的 START 签名及包配对。该布局要求新
窗口的两端整区证明，start_methods_version=2，正常启动、结束后读 35 项。
不允许活动期 AP2 断点。observe_3372.py 的实板流程会复位并短暂停核，
以下离线命令只使用 Python 3、tclsh、readelf 和本机已保存的 ELF、map 与测试夹具。

```sh
p=tools/ws63_audio/hi3372_peer
PYTHONPATH="tools/ws63_audio:$p" python3 -B -m unittest discover -s "$p" -p 'test_*.py'
python3 -B "$p/media_evidence.py" artifacts/ws63-audio/hi3372-retire-window-20261213
```

第二条命令重放历史失败，预期退出 1。新镜像若在 START 前已结束，只有同代次、
连接、成员、路径清退和 RELEASE 都能核对，且未初始化的 960 B 快照仅偏移
160 为非零字节时，单列 prestart_global_credit。该值不能证明成员额度平衡，
不会将未启动的媒体计入通过。方法时间是任务采样时刻，非空口或中断到达时刻。

### 309 逐事件接收分类

沿用 map_replay.py，Python 3，仅离线读取窗口目录中的 observe/23121309.uart.bin
和已有 SHA256SUMS。标准输出 JSON。任一窗口缺证退出 1。不烧录、不复位、不操作 E310。

```sh
p=tools/ws63_audio/hi3372_peer
python3 -B "$p/test_map_replay.py"
python3 -B "$p/map_replay.py" --require-event-track artifacts/ws63-audio/hi3372-event-window-20261213
```

新候选必须带 --require-event-track。历史固件不带该选项，仅保留旧抽样输出。
新记录只在 WS63_AUDIO_QUERY_MEDIA 开启，每次绑定保留前 384 个描述符的分类。
RX_EVENT_TRACK/每段最多 64 个字符的 RX_EVENT_BLOCK 在退休任务输出。字符依观察
次序排列，1/2 表示 DONE 且无状态错误时原长零/非零，3～a 索引当次 RXPD_ERROR
的第 0～7 个桶，0 缺证。任一缺口、重复、跨绑定、溢出或已知样本冲突都拒绝。
仅在从 0 起每个事件恰有一个连续描述符时，event_track.codes[e] 才能按事件索引。
legend 给出掩码签名和错误长度字段，by_event_class 分列四个假设的同频和异频计数。
错误长度可能残留。没有实测 G 频点，不能反推空口交付。event_samples 仍仅含直接保留的样本。

需要定位两个带宽解释产生不同预测的事件时，可加 `--explain-events`，它隐含
`--require-event-track`。仅用 Python 3 标准库和仓库模块，读取相同文件，输出到
stdout。例 `python3 -B "$p/map_replay.py" --explain-events artifacts/ws63-audio/hi3372-b2-wake-window-20261213`。
`channel_diagnostics.predictions` 按事件列出初次映射、按 T 实读图直接计算的
`t_rf`、按 T 图与 2 MHz 可用中心交集重新计算的 `t_2mhz_rf` 和四种 G 候选。
两种 T 算法都保留原始 PRN。前者可能落在无效中心，后者仅检验额外筛选假设。
按 `code` 查询本窗 `event_track.legend`，跨窗不能复用桶号。`literal_sample`
仅标识是否另有原始样本。`four_distinct_g` 是本窗四种 G 预测全异的事件号，
`all_agree` 是两种 T 和四种 G 全部给出相同中心的事件分类。均不代表实际收发。

事件轨迹版仅允许方格原 START 签名、原始安装目录和新 309 应用/包/ELF。
沿用 observe_3372.py 的 --service-elf 路径，原首启证据留在原目录。脚本会重启
方格并在观察结束后读取对象。observe_309.py 的 --readback-build 模式只回读，
观察模式会复位 309。新窗口的 preimage309/application.bin 须覆盖
[0x230000,0x3c3000)，extension.bin 须为所增扇区的独立读回。不得把旧范围的
最后一个填充字节当作整区边界。精确安装顺序和单轮条件见 hi3372-interop.md。

### 长 B2 与 Host 取出时间

仅限 309 源码 `2bb016133` 的精确 ELF、签名应用和包配原方格 START 固件。
新窗口必须保留上轮 EVENT 的完整前像及本次 AP1 完整读回，
范围均为 [0x230000,0x3c3000)。版本字段 `rx_event_track_version=1`、
`b2_ingress_version=1`。计划还需标明前次 EVENT 窗口及隔离状态 phase 7。
这些字段不能替代现场静止检查、代次隔离和真实回读。现场工具的复位行为同上。

以下为 Python 3 离线检查，仅从已有试验目录读取计划、回执、UART 和方格快照。
不会复位、烧录或连接设备。标准输出为 JSON，退出 0/1/2 表示原检查通过、
失败或输入无效。历史版本仍用原判据。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/compare_native_parent.py" "$trial"
python3 -B -m unittest discover -s "$p"
python3 -B -m unittest test_coupler_rf
```

新候选的 `b2_queue` 单独报告同一受保护 B2 从 309 FIFO 复制完成到任务取出
的本地间隔。须与唯一已退休上下文和原始入口的代次、ACB、组、标签、成员槽、
instant、入队参考一致。缺失、重复、时钟无效或参考倒退时不输出 queue_us。
该间隔不含空口传输，不能换算为 CPU 占用或证明唤醒生效。若未起流，
保留原始 OPEN 判据和拒绝状态，不能以计时记录单独判通过。

### 方格 START 与 309 WAKE 的单次父子 SED 观测

仅适用于 `artifacts/ws63-audio/hi3372-txpd-sed-window-20261213`。沿用上文
OpenOCD、Python、HSLink、J-Link、P2 和 309 UART。先核对安装证明与占用。
`observe_309.py "$trial" "$trial/readback309" --readback-build "$build"`
只读 AP1，计划摘要和本轮标识须与原始回读日志一致。随后在方格已断链时
短暂停核读取 35 份状态和两份运行镜像标识并恢复，须与上轮 phase 8 一致。

实机命令顺序见本轮证据中 preflight.sh、observe-once.sh。后者只允许执行一次。
`observe_3372.py` 使用原 START 的 flash3372 和 ELF，加 `--trace-media-txpd`；
等 armed 再运行 309 的 `--label-status-parent-window`。两板各复位一次，方格
蓝牙核在 0x3c4fa 最多取一次 TXPD 与两份 SED，核查停点撤销与恢复。
不写 Flash。原始日志及快照仅写入新试验目录，不能向旧目录补数据。

离线运行上面的 compare_native_parent.py 及 `python3 -B "$p/media_evidence.py" "$trial"`。
map_binding 只核对首次构造现场与本轮成员、DLI、向量和已安装的受保护 B2。
停点会改变时序，缺证或停点干预均不能计为正式媒体通过。重放无需设备。

### 309 未起流 RELEASE 与 START 决策

仅 `hi3372-query-start-window-20261213` 允许 0893ced92 签名及 FWPKG 组合，
沿用方格 START 和 309 WAKE 写前整区。沿用本节依赖，先验证
`bash "$trial/check-pair.sh" pre`。本轮 install-309.sh 会写入及复位 309，
observe-once.sh 会复位两端，无活动停点。两者只供冻结单次操作，不可重跑。

离线 `python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py "$trial"`
新增 start_decisions。仅计算 309 的准备时刻相对其本地关联观察的偏差，
核对方格同一成员的顺序应答，以及排队请求的实际异步回复。拒绝的时序
可以完整，START 仍会失败。计数、溢出、时钟、身份或应答不一致不判完整。
仍须单独执行 compare_native_parent.py 检查受保护的 B2 和原生安装。

### 方格 300 帧斜坡的 A4 下交记录

仅用于单次原厂单播媒体候选。在已安装成员的原 `__wrap_hci_data_send`
入口及真实返回处分别记录 PSN，保留原首包 329 B 证据。每轮 240 B，
包含 300 位的进入、返回零、返回非零及路径失效四张位图。校验头长、
句柄、PB/TS、DLI 长度和斜坡首尾样本。完整 PCM 校验仍由正式回调承担。
外来、重复、截短、越界、身份冲突、IRQ、饱和及迟到会阻止完整归因。
返回时只使用本地序号和返回码，不再读取下层可能已接管的缓冲。

在仓库根目录运行。依赖相邻 SDK、Clang、ASan/UBSan、Python 3 和 SDK
LLVM bin 目录。以下均为离线命令，输入真实 C、SDK 头文件和新 ELF，
输出模拟下交样本、JSON 与链接检查，不执行复位、烧录或网络操作。

```sh
p=tools/ws63_audio/hi3372_peer
d=$(mktemp -d)
bash "$p/check_host_paths.sh" "$d/paths"
bash "$p/check_peer_control.sh" "$d/control"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest -v test_tx_handoff
python3 -B "$p/sdu/check_link.py" "$ELF" "$BIN" --native-media --first-tx --fault-group --tx-handoff
```

`tx_handoff.decode_handoff(raw, paths, fg, completions)` 输入对应成员的路径、
媒体及事件 9 解码结果。SDK 已接受但在观察截止前未进入传输层的 PSN
见 sdk_missing，已进入但未见返回的见 not_returned。事件 9 只有成员总量，
ok_minus_event9 只在双方计数证据充分时计算。不可用此结果替代原始
credit 门槛、控制器入队、空口结果或对端回调。

HANDOFF 使用现有 P2 打包器，输入原 ACPU 区、HANDOFF 签名、START 签名和
START 安装后的 294 扇区实读。离线 prepare 不连接设备，输出安装与回退
FWPKG 以及逐扇区清单。用 `--from-controller-group` 指定原 START 签名，
不将同一窗口尾部视为新扩展。实际 install 仍会擦写，仅允许对应完整前像。

```sh
a=artifacts/ws63-audio
python3 -B tools/ws63_audio/hi3372_peer/loader_download.py \
  "$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin" \
  "$a/hi3372-tx-handoff-20261213/sdk/application_signed.bin" \
  --from-controller-group "$a/hi3372-start-result-fangge-20261213/sdk/application_signed.bin" \
  prepare ../hi3372/headset "$NEW_OUT" \
  --predecessor-readback "$a/hi3372-start-window-20261213/flash3372/after.bin"
```

HANDOFF 观察器限定上述 G 镜像和原 QUERY_START T，计划版本 tx_handoff_version=1。
`observe_309.py --readback-build` 通过 AP1 只读当前应用，使用本轮计划摘要和
新随机标记核对回读，拒绝借用旧读回。常规 `observe_3372.py` 与 `observe_309.py`
会复位对应目标。前者只在启动或窗口结束后短暂停读主核，不允许蓝牙核断点。
36 项读址按新 ELF 和 map 检查，`tx-handoff.bin` 在 `media-credit-tail` 后，
不适用于 START 旧地址。回放命令 `python3 -B "$p/media_evidence.py" "$TRIAL"`
只读取本轮证据，输出 tx_handoff、media_completions、credit_tail、双端媒体和
清退结果。单独验证可运行 `python3 -B -m unittest discover -s "$p"`，沿用上节
PYTHONPATH。旧固件没有逐帧下交记录，仍按历史条件判定。

### 309 故障退场的 TX 对账

`--query-media` 的首会话在故障停放后，随 FAULT_SOURCE_RUN 最多输出一次
FAULT_TX_FINAL。captured_us 和 initial_used 属于首次故障快照。后续计数来自
完成 rearm、尚未开始新会话的 core。END 可能先于最后的取消回调。不能把
原 END.tx_error 全部解释为发送失败，也不能把未完成的旧快照覆盖为新数值。

使用 Python 3，在工程根目录离线读指定的单次 UART。没有设备操作。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B -m unittest test_media_evidence
python3 -B -c 'import sys,json,media_evidence as m; print(json.dumps(m.fault_tx_final(sys.stdin.buffer.read()),indent=2))' < "$UART"
```

只有一条完整摘要，且源、父连接、退休时间、原生下交和完成数、单槽占用与
归还均相符，才可报告 cancelled_before_dispatch。歧义或无记录返回 null。
旧版整轮报告不补录新字段。新项只解释本地差额，不决定正常媒体、空口或
RELEASE 验收。新镜像未经下一次独立计划和实装核对，不能用于已有冻结窗口。

#### 309 RX_STAMP 单窗口

只匹配 ca23ee38b 的 309 QUERY_MEDIA 与 dbdb78b60 的方格 HANDOFF。保留原方格部署目录和此前故障，不复制安装回执。observe_309.py 的实板回读仍使用原 AP1 入口并核对原应用区、签名和 FWPKG。回读绑定本次计划摘要和随机标记。observe_3372.py 及 observe_309.py 的在线观测入口会操作串口、调试器及复位，不可当离线命令重跑。

以下用 Python 3 在仓库根目录只读回放，无设备操作。输入为完整窗口及其绑定的部署证据，输出 JSON。前两项退出 1 代表相应验收未通过。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-rx-stamp-window-20261213
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
python3 -B "$p/map_replay.py" --require-event-track --require-rx-stamps --explain-events "$t"
python3 -B -m unittest test_map_replay test_observe_309 test_observe_3372 test_compare_native_parent test_coupler_rf
```

--rx-stamps 也可审阅历史稀疏样本。--require-rx-stamps 要求按完整事件轨迹重算的选样序和计数、同事件的预留与时间记录一致，无缺失及溢出。对错误行只报告条件时间差，不能作为有效同步、RF 归属、载荷正确或任务回调的判据。

RX_STAMP 的前像校验与后像统一以计划所在目录的绝对路径核对 AP1 命令。仓库根目录相对路径和绝对路径回放应逐字节相同。原始 independent.json 的路径错误留存，复核用 relative-replay.json 与 absolute-replay.json。错误的 preimage309 目标、另一窗口的命令、计划改变及内容差异仍应拒绝。此处只修复离线路径解析，未修改媒体要求。

#### 方格 HANDOFF 最后一帧

`python3 -B "$p/media_evidence.py" "$t" --explain-source-tail artifacts/ws63-audio/hi3372-tx-handoff-20261213/sdk/application.elf` 只读完整窗口。要求计划、签名和 ELF 与已核对的 HANDOFF 一致。输出另含 source_tail，证据不足为 null。不更改原始 sdk_reject、事件 9、应用交付和退出码。Python 主机测试用 `python3 -B -m unittest test_tx_handoff test_media_evidence`。单端序号仅指本地斜坡。详见 docs/ws63_audio/hi3372-interop.md。

#### SED_STAMP 单停点

HANDOFF 与 RX_STAMP 的独立诊断只允许在 `hi3372-sed-stamp-20261213`。输入为原始两份安装回执、新计划、309 完整 AP1 回读、方格 36 项旧状态及双核映像见证。回放依赖 Python 3，测试另用 Tcl。下列命令在仓库根目录运行，只读已有记录。控制与媒体验收即使构造吻合也不能在停核窗口通过。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-sed-stamp-20261213
python3 -B -m unittest test_observe_309 test_observe_3372 test_media_layout
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
```

`txpd` 为原厂入队前快照。`txpd.phy_selection` 仅核对指定指令的选择输入与描述符字节，缺行保留构造记录并标记缺证。不会换算成空口调制结果。在线 `observe_309.py --readback-build` 只回读。两端的在线观测会复位，方格 `observe_3372.py --trace-media-txpd` 还会短暂停蓝牙核一次。实板脚本只供审计既定轮次，不能当作离线复现命令。

同一窗口的独立构造核对用 `python3 -B "$p/media_txpd.py" --sed-stamp "$t"`。
沿用上文的 PYTHONPATH，需本机固定 bmic 镜像、部署回执与完整实板目录。
仅读文件。退出 0 仅说明无时间戳的首个 Host 帧、队列重排、构造及成员身份自洽。
输出保留 legacy 和独立检查，不能用作媒体、RF、正常退出或清退通过标志。

子图候选按 RX_STAMP 的 `--query-media` 构建选项另加 `--vendor-child-map`。
输入仍为受保护的方格 G 和 309 T。仅构建，无复位或写入。
`map_replay.py` 从窗口 plan.json 读 vendor_child_map_version=1，再核对
同代次的 VENDOR_CHILD_MAP、真实 B2、父过渡及子链路读回。无声明的旧窗口
保留旧判据。离线运行 `python3 -B -m unittest test_channel_map_evidence test_map_replay test_device_server_evidence`。

CHILD_MAP 只绑定 hi3372-child-map-window-20261213 的 plan.json、309 新签名与包、
AP1 整区回读和方格原 HANDOFF 部署。上次 phase 7 组必须已断链、无在途调用、
36 份记录及两份代码身份复读一致，依靠方格整机重启隔离，禁止原组重用。
仓库根目录令 t=artifacts/ws63-audio/hi3372-child-map-window-20261213，
沿用上文 p 和 PYTHONPATH，离线运行
`python3 -B "$p/map_replay.py" --explain-events --require-event-track --require-rx-stamps "$t"`
与 `python3 -B "$p/media_evidence.py" "$t"`。输入为冻结部署、原始 UART 及原厂记录，
输出 JSON 至 stdout。读图与媒体判据独立，命令均不接触设备。

断链后分批归还额度的主机验证沿用 `check_host_paths.sh`。
在仓库根目录执行 `bash tools/ws63_audio/hi3372_peer/check_host_paths.sh artifacts/ws63-audio/<未使用的目录名>`。
需 Bash、Clang、Python 3、本机相邻 Hi3372 SDK 头文件和仓库内音频组件。
输出为本地主机程序、模拟回执和 JSON。不会访问设备、复位、写入或签发组删除命令到实板。
`loss-series-ok` 及 `loss-series-batched` 分别模拟连续 11 笔和 3+8 个的两笔归还。
其余六例覆盖间隙、错误增减、成员行变化、缺笔、重入和超额。
正常账本保留冲突。SDK 另行构建见 docs/ws63_audio/hi3372-interop.md。

`--vendor-rx-base` 为 309 侧可选诊断，必须同时指定 `--vendor-child-map` 与现有受保护
`--query-media` 配置。只构建，不操作板。输出目录及构建命令见 hi3372-interop.md。
仅在该版本的 plan.json 和 manifest.json 声明整数 vendor_rx_base_version=1，
vendor_child_map_version=1。仍由既有 map_replay.py 读取 UART，无需另开采集。
在仓库根目录设置 t 为原始窗口，运行

```sh
p=tools/ws63_audio/hi3372_peer
PYTHONPATH=tools/ws63_audio:$p python3 -B "$p/map_replay.py" --explain-events --require-event-track --require-rx-stamps "$t"
```

输出 windows[].rx_stamps.base_reads。检查 sampled、mismatches 及每行两个原数。
同事件双读不等只将该行 stable_raw 置空，不推算序号或修补原值。没有该开关的历史
窗口必须没有新行。离线工具不会复位、写入或联系设备，也不授予新镜像烧录资格。

RX_BASE 实装窗口沿用上述离线读法。仓库根目录运行以下主机回归，依赖 Python 3
及原有测试环境，结果输出到终端，不碰设备。

```sh
p=tools/ws63_audio/hi3372_peer
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest test_coupler_rf test_observe_309 test_observe_3372
```

`hi3372-rx-base-window-20261213` 仅匹配 HANDOFF 方格 G 和新签名的 309 T。
输入包括固定 plan.json、CHILD_MAP 整区前镜像、方格退场记录和镜像证据。
observe_309.py 的 --readback-build 仅读新部署的 AP1 应用区，独立标记 RX_BASE_AP1。
observe_3372.py 与 observe_309.py 的联网观测入口会复位各自板卡，
输出 observed-3372、observe 和原始 UART。烧录由独立 serial_flash.py 负责。
前一代退场为故障移组，不能拿其回执冒充本轮安装、正常 RELEASE 或正式收帧。

按 309 T 实读父图版本分段，可用同一回放工具。依赖 Python 3、本仓库的
观测模块、窗口的 UART 和 plan.json。已封存窗口还校验 UART 的清单摘要。
从仓库根目录执行，仅向标准输出写 JSON，无网络、复位或烧录。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
PYTHONPATH=tools/ws63_audio:$p python3 -B "$p/map_replay.py" --by-revision --require-rx-stamps \
    "$a/hi3372-rx-base-window-20261213" "$a/hi3372-child-map-window-20261213" "$a/hi3372-rx-stamp-window-20261213"
```

`--by-revision` 包含 --explain-events，要求完整 RX_EVENT_TRACK。
windows[].channel_diagnostics.by_revision 的 first、last 都包含在本段内。
observed.counts 按本轮 event_track.legend 解释，不能跨轮照搬代码数值。
t_2mhz_models 分别给出四个 G 假设的预测同频和异频计数。hold 在换段后
仍用第一次的图。不要把预测频点、bit0 或异常长度字段当作实际 RF 或媒体结果。

### LIVE_MAP 只读复用 RX_BASE

同一台 23121309 T，独立诊断目录为 `artifacts/ws63-audio/hi3372-live-map-window-20261213`。
沿用本节 OpenOCD、J-Link、Python 环境。下列 **准备命令** 仅在尚无本轮回读时执行。
它校验原始刷写、原回读、旧版备份和本次计划，读运行中目标的整个应用区，
校验签名镜像及 FF 填充。不烧录、不复位、不将旧回读充作本轮回执。

```sh
a=artifacts/ws63-audio
t="$a/hi3372-live-map-window-20261213"
bash "$t/verify-309.sh"
```

新 `readback309/` 内留存 AP1 命令、带计划摘要和独立标识的日志、原始字节及
`result.json`。只核验复用条件。观察方格活动组及对端回调须另取证。

LIVE_MAP 用原 `observe_3372.py` 和 `observe_309.py --label-status-parent-window`。
依赖同一版 HSLink/OpenOCD、P2、309 串口和上文已校验应用。归档的
`preflight.sh` 只复核退场和镜像，会短停并恢复方格主核。
`observe-once.sh` 会执行一次方格 PMU 重启和一次 309 nRESET，不刷写。
它只接受未使用的冻结窗口。方格在 309 在线 CONFIGURED 后 850 ms 发起一次
父子图核查。AP0 两个固定 bmic 代码字吻合时要求两次完整读取一致；
代码字不符时只允许一次 AP2 暂停，归还临时寄存器并检查运行状态。
该窗口含潜在调试扰动，不参与性能统计。无信号、到期、断链或身份缺失保持缺证。

以下命令仅离线读文件。Tcl 寄存器夹具不连接设备。JSON 区分已绑定、
可区分换图模型、原始基值和未确认项，退出 0 只表示模型可区分。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
tclsh "$p/test_live_map_probe.tcl"
python3 -B -m unittest test_observe_309 test_observe_3372 test_live_map test_map_replay
python3 -B "$p/live_map.py" artifacts/ws63-audio/hi3372-live-map-window-20261213
```

本次 AP0 事件推进，原判据失败。`live_map.py --explain-unstable` 仅对已冻结的
脚本、读序和该次日志重建两套寄存器字段。日志回显包含 CSW/TAR/DRW/复原 TAR，
只有读取次序可定位字段。输出 `supplement` 不改变 `bound=false` 和退出 1。

```sh
python3 -B "$p/live_map.py" "$t" --explain-unstable
```

### 方格 HANDOFF 源时槽

在上面的离线环境运行。只读已核验的 HANDOFF ELF、同次原始记录及两端回执。
`source_slots` 用固定周期、首末时间、两份位图及生成/过期守恒区分生成前跳槽
与生成后过期。证据不唯一返回 null。保留原退出码及接收、清退判据，不操作设备。

```sh
python3 -B "$p/media_evidence.py" "$t" --explain-source-slots \
  "$a/hi3372-tx-handoff-20261213/sdk/application.elf"
```

### 同父链地图控制入口

在方格 T 适配的 309 查询构建中，`QUERY_VENDOR_MAP_SCOPE` 与
`QUERY_VENDOR_MAP_RX` 仅在退休后输出。用现有 `compare_native_parent.py TRIAL`
读取身份已登记候选的成对原始回执。工具只读，不复位、不烧录。新增候选必须
独立登记其安装范围、固件身份和回读，计划以 `vendor_map_ingress_version=1`
要求证据。旧窗口没有这两行时不推断收到或未收到更新。

`open.vendor_map_coverage` 给出同父代次、ACB、组和标签的入口计数。
`complete` 只说明记录闭合，`delegated` 只表示原生分派方向。
`no_0209_in_covered_entries` 只针对当前绑定有效期间已到达的受保护控制包。
`not35/not32` 是相对固定 bmic 的差异计数。长度不同不改变控制器分派。
0x0203、0x0209 的相关回复分开，缺行、陈旧、长度错误和饱和均须复核。
无设备测试命令为 `PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest test_compare_native_parent`。

### MAP_INGRESS 单次观测

沿用 LIVE_MAP 的设备、依赖、在线 CONFIGURED 触发和 850 ms 延时。
本次仅更换 309 的计数候选。先核对上一轮停放、方格组清退和代码身份。
309 一次 AP1 前像必须覆盖 [0x230000,0x3c4000)，与 LIVE_MAP 读回加现场
末扇区完全相同。签名、FWPKG、ELF、计划和 AP1 读回日志分别绑定。
实际触发前，方格 36 项记录及两份代码见证均须重新核对。

归档目录 `artifacts/ws63-audio/hi3372-map-ingress-window-20261213/` 中
`verify-309.sh` 仅 AP1 读取，`preflight.sh` 短停并恢复方格主核。
`bind.sh` 核对前像并固化输入。`install-309.sh` 会复位、烧录 309 应用并完整
回读。`freeze.sh` 绑定实装证据。`observe-once.sh` 只允许一次方格 PMU 重启
和 309 nRESET。已使用的目录不能再次执行。无在线通知、超时、退场或
代码见证不符时保留缺证。只读 AP2 状态，运行期数据只用 AP0，禁止停核补采。

离线复核不接触设备。输入为同目录归档，输出为独立 JSON 和退出码。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-map-ingress-window-20261213
python3 -B -m unittest test_coupler_rf test_observe_309 test_observe_3372 test_live_map
tclsh "$p/test_live_map_probe.tcl"
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/live_map.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
```

`open.vendor_map_coverage` 单独描述 T 端受保护入口，零次不推定 G 未发。
`ap0.reads` 保留两次运行中读数。若所有者、图和事务可绑定但计数推进，
只给 `map_fields_bound`，保留整事件判据失败。两个读数相同也不能证明
跨板同包、实际发射或 PCM 交付。触发和取证开销不进入时延验收。

### MEMBER_RX 方格反向接收边界

在 MAP_INGRESS 双端实装上，新增一次方格 AP0 成员统计核对。使用上节依赖及
`artifacts/ws63-audio/hi3372-member-rx-window-20261213/`。输入包括新计划、
原刷写回执、两次独立 AP1 回执和原始字节、旧故障清退和重新读取的 36+2 记录。
`verify-309.sh` 只读。方格预检会短停并恢复主核。冻结后执行原有配对观察，
方格 PMU 和 309 nRESET 各一次，无烧录、无蓝牙核停点、无额外窗口。
500 ms 等待或下线后采样均不作为触发，沿用在线 CONFIGURED 后 850 ms。
运行中只读 AP0，AP2 仅核对状态。仅允许专用计划和目录。历史窗口不得重跑。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-member-rx-window-20261213
python3 -B "$t/member-insns.py" | cmp - "$t/member-insns.json"
python3 -B "$p/live_map.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
```

上列为离线核对。读取 `ap0.member_rx.reads` 和 `identity`，未绑定事务不能归给
指定对端。两次采集均保留原始统计和首尾参考。计数倒退、窗口切换、非空计数或
长度变化时，保留 inconclusive。长度查询非零不保证分派成功。整事件不稳定时，
原有图判据继续失败，字段证据分列。所有结果都不能替代正式应用回调。

#### TX_PD diagnostic window (FangGe G, 23121309 T)

Build the dedicated follower with the RX_BASE profile plus `--vendor-tx-pd`.
The frozen command is in `hi3372-tx-pd-309-20261213/build.sh` under
`artifacts/ws63-audio`. Python 3, OpenOCD, the exact HANDOFF G and verified
MAP_INGRESS T preimage are required. Keep the MEMBER_RX retirement receipts.
The installer writes only the 309 application. AP1 verifies the whole padded
image on the running CPU. The two observers use their existing PMU / nRESET
entry points once. Mode 4 reads two sets of 48 AP0 words and two code witnesses
without halting the radio or following a descriptor. Trigger at the T online
configuration record plus 400 ms. Changed events invalidate atomic binding.

Read-only offline replay from the checkout uses the retained plan, UART,
identity receipts and AP0 log. It does not boot or flash either board.

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
t=artifacts/ws63-audio/hi3372-tx-pd-window-20261213
python3 -B tools/ws63_audio/hi3372_peer/live_map.py "$t"
python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py "$t"
python3 -B -m unittest test_live_map test_observe_309 test_observe_3372 test_coupler_rf test_media_evidence test_map_replay
```

Preserve nonzero exits and the partial field results in JSON. Neither the PD
head nor counts at G identify an RF packet. No receiver login or IQ sampling
is part of this one diagnostic run.

Use `python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py "$t" --explain-tx-selection`
on that same frozen trial to add the T startup comparison. The existing UART,
paired identity, retained records and receipt checks still apply. Exit 1 preserves
a diagnostic or failed run. Inspect `tx_selection.complete` for four well-bound
records and `tx_selection.selected` for the stricter head/address/length/slot
comparison. `preceding_owned_head` needs both reads, consecutive events, distinct
descriptors and overlap on T's own clock. The method does not identify the node
fetched by the radio. Without the option the original verdicts replay unchanged.

#### TX_WIRE 启动校验

在仓库根设置 `export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。
`python3 -B -m unittest test_observe_3372.LiveMapTrigger test_observe_309 test_passive_transition`
用主机 tclsh、Python 3 及临时目录执行，不接触设备。生产入口在接收机登录前和
发布 G 的 armed 前，以同一启动参数执行 observe_3372.tcl，替换 init 立即退出。
通过只证明启动前的脚本检查。活动窗口只接受 tx-wire-gated 的精确名称及模式 4。
T 在复位前匹配本次 armed、Tcl 与计划摘要、固件及模式，过期或缺失即拒绝。
旧 tx-wire 失败目录只供复核。真实采样和复位的命令及副作用见上级 README.txt。

### FangGe G / 309 T single-OPEN B2 centres

Append `--vendor-b2-map` to the complete `--vendor-tx-pd` build above, using a
fresh output name. This isolated 320 B, 10 ms protected follower build uses
the same Python, SDK and compiler as TX_PD. It only builds the SDK image and
link receipts. It never flashes, resets, opens a probe or runs RF.
The default child policy remains 1. The new manifest has
`vendor_b2_map_version=1`, and only that build emits `VENDOR_CHILD_MAP policy=2`
and a retired `VENDOR_B2_FENCE`. The latter counts successful checks before
native programming. Updates bits 0..3 record 0209, B4, replacement B0 and
replacement B2 respectively. An update stops this candidate before the next
normal event. This does not implement a group update. Existing deployment
receipts for the prior TX_PD image remain specific to that image.

Host checks use Clang with CMake `-DAUDIO_SANITIZERS=ON` and
`ctest -R 'native_llcp_vendor|vendor_gfsk2m'`. Also run
`PYTHONPATH=tools/ws63_audio python3 -m unittest test_device_server_evidence`.
The exact argument vector used for this candidate is in
`artifacts/ws63-audio/hi3372-b2-map-candidate-20261213/build.sh`.

在下述完整 INSTALL_CHECK 构建命令后加 `--vendor-link-check` 并使用新输出名，
生成带 `vendor_link_check_version=1` 的 309 T 观测固件。依赖同一 SDK 和
Python 环境，命令仅构建，不烧录或复位。链接审计要求初装和任务核查都
实际调用 `ws63_link_setup_sample`。保留原 CHILD_SETUP 结果，退休后
另输出一条 `LINK_SETUP_RETIRED`。p168、p154、c168、c154 是选择字段，
不标作空口帧型。selected、parent、child 分别累计原厂父链选择符合、
按当前父链公开同步字核对一致和子链原有核对一致次数。任意缺项、饱和、
不可读、选择变化都不能判为稳定匹配。合成 EM 用 `test_child_setup` 复核。

IV_LAST 在完整 LINK_CHECK 构建命令后加 `--vendor-iv-last` 并换用新的输出名。
原命令见 `artifacts/ws63-audio/hi3372-iv-last-check-20261214/build.sh`。依赖同上，
仅编译受保护的 309 T。检查 manifest 的 vendor_iv_last_version 和
child_enable_key_iv_sites，以及签名镜像、FWPKG、ELF。默认顺序不变。
此开关仅移前首次排程前的保护使能，不提供指定 IV、密钥、计数器或改变
父子关系的选项。主机测试 `ctest --test-dir "$build" -R owned_child_setup`。
从工程根运行 `bash artifacts/ws63-audio/hi3372-iv-last-check-20261214/verify-a.sh`
可离线核对旧 ELF 与方格签名镜像的顺序，不接触设备。

IV_LAST 用 `observe_309.iv_last_plan()` 固定一轮。原始输入仅允许 LINK_CHECK
末态与原 GROUP_INSTALL 部署，分别核对 309 全区和 G 的 40 个对象及双核身份。
`bash artifacts/ws63-audio/hi3372-iv-last-preflight-20261214/verify.sh` 仅读取
已归档文件。窗口 preflight.sh 读取设备，install-309.sh 会复位、写入和读回
309 应用，observe-once.sh 复位两板各一次，保留 UART 与原生对象，不采 IQ。
三步均有窗口、顺序和文件身份检查，不用于重跑旧实验。

LINK_CHECK 用 `observe_309.link_plan()` 锁定本轮 309 应用和上轮已安装的 G。
`observe_309.link_predecessor()` 要求前 0x194000 B 等于上次完整回读，尾扇区
与两份更早的整区记录一致。`observe_3372.check_link_predecessor()` 要求
G 的 40 条当前记录及双核代码身份与已删除故障组的见证一致。两者是只读离线
检查。原 `serial_flash.py` 会写入 309 应用，两个观察器会分别复位设备。
只能按已冻结的单次窗口执行。复核用 `media_evidence.py TRIAL`，不触碰设备。
只有成对公开身份和所有者匹配时才解释 `link_setup`，原业务门槛继续独立判定。

For the isolated T installation check, append `--vendor-install-check` to the
B2_MAP build with a fresh output name. It requires the same SDK, secure
follower profile and toolchain. The build writes an ELF, images, manifest
(`vendor_install_check_version=1`) and link receipts without device access.
The candidate compares the owned child's configuration at setup and during
authenticated task checks. Only the counts and local time span are reported
at retirement in `CHILD_SETUP_RETIRED`. A mismatch fails closed. It does not
identify radio engine inputs or an integrity result. Test locally with
`ctest --test-dir "$HOST_BUILD" -R owned_child_setup_readback`.

The frozen `hi3372-install-check-window-20261213` uses the existing
TX_DISPATCH G image and the same G AP0 history reader (mode 8). The T image
requires a fresh preimage and a separate `INSTALL_CHECK_AP1` receipt.
Verify the previous fault retirement and subsequent RX_CLASS idle snapshot
separately. Offline unit tests do not access probes. The archived preflight
reads both boards. The install script writes the named 309 application and
resets 309. The paired observer restarts both boards once without IQ.
See hi3372-interop.md for the one-shot plan and recorded inputs. Never rerun
a sealed capture as an offline test.

Replay a future single-member trace from the repository root with
`python3 tools/ws63_audio/hi3372_peer/map_replay.py TRIAL --require-event-track --require-rx-stamps --by-revision`.
The input folder holds plan.json, observe/23121309.uart.bin and its SHA256SUMS.
The trial must declare integer version 1 for vendor_child_map_version,
vendor_rx_base_version, vendor_tx_pd_version and vendor_b2_map_version.
A new-policy trace also requires the actual authenticated B2, retired member,
event fence, live child readbacks, complete parent history and every transition
witness. A replayable JSON result only reconstructs the scheduled events.
Keep the original controller retirement and media verdicts. This command only
reads files. No original hardware trial has been assigned to this candidate.

### 方格子 SED 控制位离线复核

在仓库根目录运行，依赖 Python 3、NumPy、SciPy、相邻的 Hi3372 headset SDK，
以及本机已封存的 TX_PD、修正后的 TX_WIRE 和独立 ROM 记录。无设备访问、
复位、烧录或 IQ 采集。输出 JSON 至 stdout。加 --export 可在新目录生成五个
代码片段 ELF，供 SDK llvm-objdump 核对。

~~~sh
p=tools/ws63_audio/hi3372_peer
python3 -B "$p/iob_control_evidence.py"
python3 -B "$p/iob_control_evidence.py" --start-edges
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest test_iob_control_evidence
~~~

旧 AP0 读同步字连带读到控制半字和 CRC 的低半字。工具只接受冻结的脚本
顺序、两次所有者复查、同一建链及原始观测，验证本版 ROM 的 MIC 使能
取位。退出 0 表示复核可执行。查看 observed 各行和 errors，不能将其当作
某事件的开窗、包校验或 PCM 通过。复核不连接仪器，不读取密钥。

默认仍输出两轮 v1。可选 --start-edges 还需要 B2_MAP 封存目录，输出 v2。
在每轮 B2 的独立时间轴内，逐字核对原始 AP0 回显、长短夹读、成员计数和图，
结合 309 同次安装的头 16 个 RXPD 以及首四次 TXPD，比较首次非空拒收、
bit6 首次置位与本地装载。方格 +136 到事件序号的映射假定无跳锚或计数重置。
短夹读的相等只适用于所夹字段。应同时检查 g_rows、atomic、errors 和 rf_match。
未证实的 bit6、MIC 结果及空口身份不得用于判定互通。

### B2_MAP 的单次双端判别窗口

使用原有 observe_3372 / observe_309 路径。输入和布置见
docs/ws63_audio/hi3372-interop.md 的 B2_MAP 窗口。309 必须先有新鲜
AP1 前镜像、上轮退出记录和专属签名包，方格沿用 HANDOFF。Tcl 模式 5
仅接受冻结目录，在两次原 AP0 观测内各增加八次对齐读取。分两段读
成员 +92 的事件计数，跨事件则相应的 single_counter 为 false。短段
相同也不能把外层快照、真实开窗或对端报文认定为同一事件。

离线入口如下。需要 Python 3、tclsh、已归档的两端安装文件和快照。
live_map.py 与 map_replay.py 只读，不连接设备。live_map.py 仍可能因
跨事件返回 1，保留其 ap0.rx_brackets 与原始错误。

~~~sh
p=tools/ws63_audio/hi3372_peer
t=artifacts/ws63-audio/hi3372-b2-map-window-20261213
python3 -B "$p/map_replay.py" --explain-events --require-event-track --require-rx-stamps --by-revision "$t"
python3 -B "$p/live_map.py" "$t"
~~~

硬件入口与回放分开。serial_flash 会改写并复位 309，observe_309 的采集
模式会用 nRESET，observe_3372 的正常启动会复位方格。一次性窗口不可重用，
不访问 E310。两种旧模式 TX_PD 和 TX_WIRE 仍各自执行原有前置检查。

### 方格先接收、稍后开始产生 PCM 的诊断构建

仅在原生双向媒体候选已有的构建参数后加 `--rx-lead`。依赖原 SDK、Clang、
Python 3 和下列工具原有的头文件。命令从仓库根运行，使用新输出目录，
仅生成 SDK 签名应用、ELF、map、清单及夹具，均不操作设备。

~~~sh
p=tools/ws63_audio/hi3372_peer
d=$(mktemp -d artifacts/ws63-audio/rx-lead-XXXXXXXX)
bash "$p/check_peer_control.sh" "$d/control"
bash "$p/check_host_paths.sh" "$d/paths"
python3 -B "$p/build.py" ../hi3372/headset "$d/sdk" --native-label-control \
  --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
  --stock-peer-schedule-control --stock-peer-gfsk-2m --host-sdu --peer-control \
  --native-media --rx-lead -j8
~~~

两次 START 和 sink 绑定成功后，AS 任务在原播放轴上继续消费，400 ms 后
才启动本地 300 帧源。中途失去父链、成员、时基或错过首个生成周期则取消。
hi3372_rx_lead 是 64 B 任务记录，含代次、连接、成员、起点、绝对目标、
实际检查时间、检查时已看到的回调、有效、消费计数及打开标志。它不能
证明 T 确实提前发射。独立记录 12 B 的 hi3372_media_loss_tail。
不将 400 ms 算成源时长，不与同起点性能样本合并。未指定参数的旧构建保持原行为。

RX_LEAD 的 loader_download.py prepare 只接受上轮 HANDOFF 签名和完整
294 扇区读回。用法见 hi3372-interop.md 的 RX_LEAD 安装范围。prepare 离线
输出 install.fwpkg、restore.fwpkg 及扇区清单。apply 使用 P2 及已启动的
签名 RAM Loader，改变方格应用区并回读，不可作为离线验证命令使用。

RX_LEAD 仍用上述两板工具。仅在已冻结 RX_LEAD 目录、G 独立签名和 T
原 B2_MAP 部署匹配时允许模式 6。observe_309.py --readback-build 通过
AP1 只读应用，observe_3372.py --boot-check 短暂停核核对安装，正常观察
入口复位指定两板。此窗口不启动 IQ。先用系统 tclsh 和 Python 3 在工程根执行
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest discover -s tools/ws63_audio/hi3372_peer`。
本机 ELF/map 用 readelf 验证 38 项地址与长度。离线运行
`python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py "$trial" --explain-tx-selection`，
输入原始 UART、快照、安装与读回回执，输出 JSON。rx_lead 为 G 启动音源前的
本地计数，loss_tail 只核对 DOWN 后归还，不覆盖活动期冲突或代替正常 RELEASE。

RX_LEAD 退场后离线复核，使用 Python 3.10+、同级 ws63_audio 模块、
本机方格 SDK、归档的 ROM 指令和原始快照。仓库根设置上述 PYTHONPATH 后运行
`python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --rx-lead`。
校验窗口清单、UART、AP0、A4、START 身份和端点收支，标准输出为 JSON。
`--control-order` 复算先前三轮 309 自身首次故障、停止和父链拒绝的顺序。
`--rx-rejection` 用同一入口另读部署版 309 ELF、两份 20261115 索引和六轮
归档的复位、UART、配置及结果。按控制器角色输出 RX 签名、首错、装载、
退休与正式接收计数。需保留原目录结构。缺证或同描述符原始记录冲突即报错。
三个选项互斥，都不接触板子或 E310。退出 0 只代表可重现，实际结论须看
有效接收、消费、归还及原独立判据。AP0 读数跨事件，时间不可跨板相减。

`ft1_lengths.py` 只读 TX_WIRE 的两个已封存解码结果、RX_LEAD 的首个 Host 包和
两份核验结果、本机标准 PDF 及归档文本。使用 Python 3.10+、具有 AES 和 SM4
分组实现的 cryptography、PATH 上的 C11 cc。系统后端缺 SM4 时整项报错，
不输出部分通过。仓库根执行
`python3 -B tools/ws63_audio/hi3372_peer/ft1_lengths.py`，结果为 JSON。
可用 `--root` 指向同布局的证据目录。仅在临时目录编译 ft1_lengths.c
及现有的 audio_iob_frame.c、audio_iob_airtime.c，不连接设备、不修改固件。
附录 F 仅接受已登记的标准全文，无输入链路密钥的接口。结果中不同实验的
长度只能用于容量判别，不是同包关联。边界测试为 test_ft1_lengths.py。

GROUP_INSTALL 的静态复核使用同一入口。依赖 Python 3.10+、相邻 Hi3372 SDK
三份原签名镜像与 ROM 符号、旧的只读指令日志及这对实装 ELF。只向 stdout
输出 JSON，不打开设备，不复位或写入。输入错配、调用边或分派表变化直接报错。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/audit_iob_install.py" "$a/hi3372-iob-setter-20261213/session.log" \
  "$a/build-fangge-media-309-install-check-20261213/ws63-audio.elf" \
  --group-install-elf "$a/hi3372-group-install-20261213/checked/application.elf" \
  --ws63-rom "$a/rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin"
python3 -B -m unittest test_audit_iob_install
```

`signed_profiles` 核对三份镜像的首次准备和命令表边界。两个 0x1c28
描述符分属不同的表，0x11c28 的动作也要单独解释。工具不推断直接分派、
实际硬件引擎输入或第三方板卡兼容性。运行时证据仍走 media_evidence.py。

在仓库根目录复核 IV_LAST 与 LINK_CHECK 的双端原始记录。需 Python 3、
本机固定 SDK 及两轮封存的镜像、原始采集、部署和退休凭据。命令只读，
不连接设备、不烧录、不复位。第一条输出原业务 JSON，保留本轮失败退出码 1。
第二条输出两轮分项 JSON，退出码 0 仅表示证据可解析和计数对账成功。
第三条逐字节核对两份结果、历史失败与固件回读，需 Bash、sha256sum 和 cmp。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/media_evidence.py" "$a/hi3372-iv-last-window-20261214"
python3 -B "$p/iob_control_evidence.py" --iv-order
bash "$a/hi3372-iv-last-result-20261214/replay.sh"
```

只对 T 的完整描述符序列区分合格空、合格非空、错误签名与原始长度字段。
G 未采原生直方图，使用 null。遇到原始清单、身份或计数不闭合时拒绝出具
对照。不能以零有效帧、零内容差错或故障后的池清空替代交付和正常释放。

同一环境运行 `python3 -B "$p/iob_control_evidence.py" --unicast-label`
可离线核对方格出站标签分支。另需 GNU ar、llvm-objdump 和已固定的
demo_bmic_rx 原始 libbth_gle.a。输入是 GROUP_INSTALL 的实际 ELF 以及
两份首建和清退记录。标准输出 JSON 按轮列出公开的标签和成员创建参数、
回执状态及所查分支。不对全局命令覆盖或实际引擎输入下结论。无设备操作。

复核 LINK_CHECK 时，沿用上方环境、方格 GROUP_INSTALL 和两块板各自的
ROM 证据。必须同时换用 309 新 ELF 和 `--link-check`。该离线选项继续
校验创建、排程和初始分派表，并在 `link_controls` 单列父链选择、安装检查、
任务检查及 SED+4 初始化的调用点。不会连接设备或修改固件。

```sh
python3 -B "$p/audit_iob_install.py" "$a/hi3372-iob-setter-20261213/session.log" \
  "$a/build-fangge-media-309-link-check-20261213/ws63-audio.elf" \
  --link-check --group-install-elf "$a/hi3372-group-install-20261213/checked/application.elf" \
  --ws63-rom "$a/rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin"
```

RX_LEAD 复用 audit_iob_install.py。使用已封存的方格指令记录、两个实际 ELF
及 309 原 ROM，增加成组选项 `--rx-lead-elf <方格 ELF> --ws63-rom <309 ROM>`，
与旧 `--handoff-elf` 互斥。须有本机 SDK、Python 3 及上述工具依赖。
完整命令见 hi3372-interop.md 的“两端安装代码复核”。仅验证代码、初始函数表
和调用位置，输出到 stdout，不接触调试器，不采集会话保护参数。

TX_DISPATCH 和 RX_HISTORY 的实际方格 ELF 改用
`--tx-dispatch-elf <方格 ELF> --ws63-rom <309 ROM>`。此模式还在固定签名
bmic 的第 7 段核对头长设置的四处直接调用及其前驱。调用路径不能外推至
未观测的时刻。输入、复现命令及输出摘要见 hi3372-interop.md 的
“TX_DISPATCH 实装代码与头长”。旧选项继续严格匹配各自版本。

### 方格 SDK 到 A4 的两个本地任务入口

仅对 demo_bmic_rx 的认证 RX_LEAD 诊断配置，构建时追加
`--tx-dispatch`。沿用方格 SDK、GNU Bash、Python 3.10+ 和 SDK LLVM。
由现有 Host 唯一所有者记录 300 个本地 PSN 的两次回调入口及第二次返回，
共 216 B。离线检查用 `sdu/check_link.py ELF LLVM工具目录 --native-media
--first-tx --fault-group --tx-handoff --tx-dispatch`，输出已链接的地址和转发目标。
`bash tools/ws63_audio/hi3372_peer/check_host_paths.sh 新目录` 使用主机编译器、
ASan、UBSan 和 SDK 头文件，原厂队列与完成事件由夹具提供。

`python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py 本地记录目录
--boundary-only --explain-dispatch` 读取原有 media、local-audio、media-boundary、
host-paths、media-completions、tx-handoff 等 .bin 及 tx-dispatch.bin。
JSON 分列 SDK 受理后未见第一级、第一级后未见第二级、第二级未返回、已返回
未见 A4 的 PSN。缺记录、身份不符、溢出或不完整均不通过。历史固件无此记录。
上述命令不操作设备。此版本只构建和离线检查，原有板端读取配置不能用于此 ELF。
详情和复现命令见 hi3372-interop.md 的“方格 PSN 95 与 A4 前的任务分派”。

#### TX_DISPATCH 的离线安装与恢复包

在仓库根目录运行，需要 Python 3、原版 Hi3372 SDK 和已有 RX_LEAD 的完整
294 扇区读回。prepare 只向新的输出目录写文件，不打开设备。不能用早期
HANDOFF 的镜像或只对签名区的读回来替代前像。

```sh
a=artifacts/ws63-audio
python3 -B tools/ws63_audio/hi3372_peer/loader_download.py \
  "$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin" \
  "$a/hi3372-icb-lifecycle-20261213/sdk/application_signed.bin" \
  --from-controller-group "$a/hi3372-rx-lead-20261213/sdk/application_signed.bin" \
  prepare ../hi3372/headset "$a/dispatch-package-check" \
  --predecessor-readback "$a/hi3372-rx-lead-window-20261213/flash3372/after.bin"
```

核对 manifest.json、sectors.json、install.fwpkg 和 restore.fwpkg。实装仍需
独立的设备身份、旧状态和实时逐字节前像核对。apply 才会经 P2 改写设备。

#### TX_DISPATCH 现场与离线复核

`hi3372-tx-dispatch-window-20261213` 只接受 2f44f471… 对应的签名、
原 309 B2_MAP 全区应用和 7 号 Tcl 观察模式。单轮入口仍为 observe_3372.py
和 observe_309.py。后者只读 AP1，配对观察时复位 309。前者可使方格重启，
结束后短暂停核读取 39 项和两个代码身份。实装工具与两端入口不用于重放。
本窗口禁用 RF，禁止把 RX_LEAD 的地址照搬过来。

只读分析依赖 Python 3、既有原始记录、上轮的读回和清退证据，见下方命令。
局部解释选项以非零状态保留诊断边界。完整验收另查双方回调和资源。
```sh
p=tools/ws63_audio/hi3372_peer
t=artifacts/ws63-audio/hi3372-tx-dispatch-window-20261213
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/media_evidence.py" "$t/observed-3372" --boundary-only --explain-dispatch
python3 -B "$p/media_evidence.py" "$t" --explain-tx-selection
python3 -B "$p/compare_native_parent.py" "$t"
```

`tx_dispatch` 的四类 PSN 缺口依次为 SDK 受理后未见 Host、Host 后未见 HCI、
已进入 HCI 未见返回、已返回未见 A4。分别按位图取差集。原厂 event 9
只有成员与数量信息，不能用于逐笔分配。观察不参与额度或完成判断。

#### 同一接收优先配置的本机顺序与故障尾账

仅离线，需 Python 3.10+、本机原厂 SDK 的 bmic 和 ROM 符号、已封存的
RX_LEAD、TX_DISPATCH 和旧的控制字观察。无需接板，不烧录、复位或采样。
第一个命令输出 JSON 并校验两份原始清单。第二个命令另需相应应用 ELF，
输出槽序号的推导，仍以原媒体判据退出，本轮预期退出码 1。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/iob_control_evidence.py" --dispatch-order
python3 -B "$p/media_evidence.py" "$a/hi3372-tx-dispatch-window-20261213" \
    --explain-source-slots "$a/hi3372-icb-lifecycle-20261213/sdk/application.elf"
```

`base_order` 按读取指令的顺序给出前后事件号。缺后界时不评价是否落入区间。
`same_psns_through_a4` 仅比较本机位图，`late` 仅对 DOWN 后被原厂退还的数量
复核。两者不修改活动期账本、路径退休或正式交付结果。旧 HANDOFF 的
`--explain-source-tail` 仍只接受原映像。

#### 方格成员接收错误历史

从仓库根目录使用 Python 3、Tcl 8.6 和原 SDK。下列检查只读已有文件，
不连接设备。首条核验 bmic 的映射段、调用目标、两种掩码及 ROM 清零入口。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B -c 'import iob_control_evidence as v, json; print(json.dumps(v.history_program(),indent=2))'
python3 -B -m unittest test_live_map test_iob_control_evidence
```

live_map.tcl 的 history 参数默认关闭。启用时只能在现有 AP0 双读、成员、
TX 定时和短括号全部开启的观测中使用。每次附加 24 个对齐字，覆盖成员
[232,264)、前后统计及事件、共享状态 OR 的六字和末事件。无 RXPD 指针
跟随，不读数据缓冲。live_map.ap0_fields(..., history=True) 返回两个独立
样本。iob_control_evidence.read_pair 对每组 80 个原始回显复核。结果中的
committed_prefix 排除游标末项，branch_masks 另去掉 bit6。两次前缀可能重叠，
不可相加。清空、计数回退、跨统计周期或没有可证明前缀时单列缺证。
accumulated_or 仅为控制器共享累积字，不作成员、事件、非空长度或 MIC 判据。

仅 `hi3372-rx-history-window-20261213` 允许模式 8，沿用 TX_DISPATCH 原安装。
依赖原窗口只读归档、本机 OpenOCD、HSLink、309 及独占两端串口。标准
observe_309 与 observe_3372 入口验证新 AP1 回读、前次清退、39 份现场记录和
双核标识，拒绝重新安装、独立启动或 RF。联机验证会分别重启一次，写入新窗口的
observe/ 与 observed-3372/。已结束的窗口不得重跑。以下复核只读已归档数据，
从仓库根目录执行，stdout 为 JSON，证据不足保留非零返回码和明细。

```sh
t=artifacts/ws63-audio/hi3372-rx-history-window-20261213
p=tools/ws63_audio/hi3372_peer
PYTHONPATH=tools/ws63_audio python3 -B "$p/live_map.py" "$t"
PYTHONPATH=tools/ws63_audio python3 -B "$p/media_evidence.py" "$t"
PYTHONPATH=tools/ws63_audio python3 -B "$p/iob_control_evidence.py" --member-history
```

`--member-history` 只读归档的 231 项 SHA、两份 Tcl 版本和原始回显，另需原 SDK
的固定 bmic 及 ROM 符号。输出包含按样本保留的 G 前缀、按原生长度分组的 T
状态、源跨度、延后归还与故障清退。退出 0 表示复核运行成功，业务结论见
observation.endpoints、dispatch 与 errors。只按本轮时序界定基准读取区间。

原厂接收分类从根目录用
`PYTHONPATH=tools/ws63_audio python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --rx-class`
复核。输入为 hi3372-rx-mask-20261213/session.log、固定 bmic 与其 SDK 符号表。
可选 `--export 新目录` 生成带原地址的 RV32 ELF。输出 JSON 区分 ACB 的
条件原因与 IOB 的掩码记录，命令离线执行，无设备操作或运行中数据读取。

### 309 安装核对的离线复核

在仓库根目录执行
`PYTHONPATH=tools/ws63_audio python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --install-check`。
沿用上述 SDK、Python 依赖及方格应用 ELF，读取
`artifacts/ws63-audio/hi3372-install-check-window-20261213/` 的 252 项冻结文件。
不访问板卡，不重启采集。JSON 的 observation.setup 只解释安装判等和有界
任务抽样，t_failure_order 仅比较 309 同一时钟。length_fields 分开列出
错误描述符的零长度、超协商上限、等于本机描述符大小和其余字段。
仅首个样本有保留的原始状态。原始字段无法证明包长或合法性。
回放退出 0 只表示证据可复算。另查 endpoints、dispatch 和 errors 判断业务。

从同一根目录用 `--rx-length` 替代 `--install-check` 可读取
`hi3372-rx-length-20261213/session.log` 和方格 SDK 的签名 bmic、ROM 符号，
验证原厂合格接收与错误记录的不同入口。输出 JSON，可用 `--export 新目录`
导出这段长度函数 ELF。只读离线证据，不操作设备，不推断历史错误帧长度。

### 方格错误分支的一次性观察

限定 `hi3372-rx-reject-window-20261213`。依赖原 HSLink、309、P2、现有
TX_DISPATCH 与 INSTALL_CHECK 的安装和退场回执、OpenOCD 及同目录 Python
依赖。运行以下离线命令检查计划、夹具或已保存的首个拒收。离线命令不访问设备。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
p=tools/ws63_audio/hi3372_peer
python3 -B "$p/rx_reject.py" --plan
python3 -B -m unittest test_rx_reject
python3 -B "$p/rx_reject.py" --decode
python3 -B "$p/rx_reject.py" --review
```

该窗口已封存，勿再执行。原 run.sh 在 AP1 长度校验时失败，未启动媒体。
纠正校验后 continue.sh 复用同一次整区读回，只启动过一次。--review 只读，
需要 sha256sum、已封存窗口、原部署和前序镜像，向标准输出写 JSON。退出 0
只表示复核成功，正常释放、媒体和空口结果需分别阅读。实板原流程依次用
observe_309.py 做运行态整区 AP1 回读，
rx_reject.py --preflight 核对方格静止记录，--capture 监听 P2，等待
observe_309.py 复位 309 后的在线广播标记，复位方格并临时使用一次硬件停点。
不写 Flash，不采 IQ。只记录首个非 bit0 错误或超时，读取期间蓝牙核暂停。
rejection.log 保存成员、描述符、事件和读耗时，另存 30 秒 UART、恢复标记及
退场数据。恢复不明时不自动再次操作。不得用于性能、延迟或正常释放判定。

### 单笔 DOWN 后的本地取消

`--retire-host-drop` 只用于具备 `--tx-dispatch` 的固定 300 帧方格 G 诊断构建。
在前述 SDK、BiSheng、Python、Clang 环境下，以下构建和测试只写本地文件。
输出含 ELF、签名应用、清单、dispatch-link.json、测试日志和回执。不会烧录或复位。

```sh
set -eu
p=tools/ws63_audio/hi3372_peer
out=$(mktemp -d artifacts/ws63-audio/terminal-cancel-XXXXXXXX)
bash "$p/check_host_paths.sh" "$out/paths" > "$out/paths.log"
bash "$p/check_peer_control.sh" "$out/control" > "$out/control.log"
python3 -B "$p/build.py" ../hi3372/headset "$out/sdk" -j8 \
  --native-label-control --target-309-address 026300000309 --stock-acb-offset \
  --stock-acb-offset-phase-control --stock-peer-schedule-control --stock-peer-gfsk-2m \
  --host-sdu --peer-control --native-media --rx-lead --tx-dispatch --retire-host-drop
```

仅当 SDK、两级分派和 A4 全量位图精确闭合，唯一末帧在 DOWN 后本地返回，
所有 A4 已真实退休且其余所有者静止时，允许发起一次故障删组。原有二进制
回执布局、完成计数和错误保持。观察到删组回执也不能恢复旧会话或判正常 STOP。
ELF 的独立检查在 sdu/README.md 的检查命令末尾增加 `--retire-host-drop`。

### 方格故障取消候选的安装与读回边界

从 TX_DISPATCH 切换到 HOST_CANCEL 只允许使用 `10d836887` 的 shared
签名应用、上次 294 扇区整区实读和该板原始备份。以下离线命令不启用探针或串口。
在仓库根执行，使用已有 SDK、Python、Tcl 与 readelf，OUT 必须为新的目录。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B -m unittest test_loader_download test_media_layout test_observe_3372 test_compare_services
python3 -B "$p/loader_download.py" \
  "$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin" \
  "$a/hi3372-terminal-host-cancel-20261213/shared/application_signed.bin" \
  --from-controller-group "$a/hi3372-icb-lifecycle-20261213/sdk/application_signed.bin" \
  prepare ../hi3372/headset "${OUT:?new package directory required}" \
  --predecessor-readback "$a/hi3372-tx-dispatch-window-20261213/flash3372/after.bin"
```

输出双向 FWPKG、manifest、前像和逐扇区摘要。实际 apply 会写板，
必须保留原应用最后 16 字节。正常复位和退休后读取使用独立签名布局
`stock-native-media-host-cancel`。禁止沿用 TX_DISPATCH 地址，13 个符号已移位。

HOST_CANCEL 使用 `observe_309.host_cancel_plan()` 的精确角色、映像、范围和窗口，
`observe_3372.check_cancel_predecessor()` 只读重放既有封存故障与只读留存。
`observe_3372.check_live_tcl()` 在 Tcl init 前退出，校验普通启动路径。
离线可运行 `python3 -B -m unittest test_observe_3372.HostCancellationWindow test_observe_309.AP1Observation`。
`observe_309.py --readback-build` 会访问 309 的 AP1，不写入应用。
真实 `observe_3372.py` 在 --boot-check 时只读方格留存，正常采集模式则会
复位方格一次。配对的 `observe_309.py --label-status-parent-window` 会复位 309
一次。仅在本轮新目录和新整区回执下使用，不能重跑历史目录。

HOST_CANCEL 可用以下命令离线复算。依赖 Python、sha256sum、原始两次板端
记录及两端 SDK 应用快照。仅读文件，不接探针或串口。media_evidence.py
会打印 JSON，本轮因实际失败及诊断范围返回 1。校验目录内 SHA256SUMS，
启动标记、双端身份、实际应用读回、安装、路径及 START 后再判定。
terminal_loss 分别给出本地取消、A4 对账、故障删组和残留隔离。
not_exercised 表示此次没有末帧取消样本，不能验收该逻辑。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/media_evidence.py" "$a/hi3372-terminal-host-window-20261213"
python3 -B "$p/rx_reject.py" --review | cmp - "$a/hi3372-rx-reject-evidence-20261213/frozen-result.json"
python3 -B -m unittest test_media_evidence.TerminalLoss
```

### GROUP_INSTALL 的方格侧安装检查

在上面 HOST_CANCEL 的 build.py 命令末尾增加 `--check-group-install`，另选空输出目录。
使用同一份 demo_bmic_rx SDK 和固定 bmic。此开关只构建、签名及检查链接，
不操作设备。输出的 manifest.json 标记 256 B 的 hi3372_install_check。
只有正常双向 START 后由 AS 任务取样，点位为先收入口、先收 200 ms 后、
第 1 和第 32 次本地受理后。每个点只尝试一次。应用退场后读取记录。
每个点 valid=1 且 reason=0 才解释 relation，1 为两个已装输入相同，
2 为差异符合共用基础值下的 FT1 关系，3 为其余。失败点没有关系分类。
不导出原始保护输入、不读取密钥、不变更寄存器。不由此判断有无 MIC 错误。
`bash tools/ws63_audio/hi3372_peer/check_peer_control.sh /tmp/peer-check-unique`
在新目录离线跑 Clang ASan/UBSan 合成 MMIO 与 Host 用例，不操作设备。

GROUP_INSTALL 的 P2 包只允许从已读回的 HOST_CANCEL 进入。与上面的
`loader_download.py` 命令相同，候选换成 checked/application_signed.bin，
`--from-controller-group` 指向 HOST_CANCEL 的 shared/application_signed.bin，
`--predecessor-readback` 为 HOST_CANCEL 的 flash3372/after.bin。
`prepare` 只离线生成安装、回退和预期扇区文件。`apply` 会经签名下载器
写方格 ACPU，先独立读 [0x153000,0x154000)，再读全 295 扇区，任一不符即停止。
只允许这一个固定扩展，不改变早期窗口，不使用 FOTA。还原包包含上一轮
完整 294 扇区和新增扇区原值，不能用上一版较短的 FWPKG 代替。

GROUP_INSTALL 的唯一观察计划由 `observe_309.group_install_plan()` 给出。
使用独立的 GROUP_INSTALL_AP1 和 group-install-1 就绪标识。仅
`hi3372-group-install-window-20261213` 可用该候选，309 只核实原安装。
运行 observe_3372 前用 `check_group_install_predecessor()` 核实 HOST_CANCEL
封存失败、独立 39 份记录及故障隔离。新映像的识别、启动与退场沿用原工具，
正常启动会复位，取记录会短暂停核，禁止在活动源主动调用。退场新增
install-check.bin（256 B）。`test_media_layout` 用 Tcl 模拟传输和真实
ELF/map 离线检查全部 40 个对象及历史地址隔离。

对封存 GROUP_INSTALL 运行同一个 media_evidence.py，传入
`artifacts/ws63-audio/hi3372-group-install-window-20261213`。依赖同目录
证据及上一轮封存件，输出 JSON。group_install.complete 只表示四个任务
观测点可读且已绑定。common_relation 为 null 时无共同结论。原业务
退出码仍适用。回放脚本见 hi3372-interop.md，回放不操作设备。

#### 核对方格成员事件与媒体时基

在仓库根目录执行以下命令，仅用本机 Python、已封存的三轮 GROUP_INSTALL、
LINK_CHECK、IV_LAST 及对应 SDK。读取原始应用记录、安装身份和清单，向
标准输出写 JSON。不连接、停核、复位、烧录或采样。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --member-cadence
python3 -B -m unittest test_iob_control_evidence test_media_evidence
```

`nominal_consistent` 检查四个 G 侧事件夹读与固定标尺的必要条件。
`necessary_integer_hz` 是假定连续排程和一组内相位不确定时的整数交集。
`conditional_hz` 仅给出两次本地异步读钟间的比值，TCXO 倒退时留空。
两者均不能用于自动校准、修正业务时长或换算跨端时延。

#### 仅在 IV_LAST 退场后读取方格校准字段

离线复核已完成的一次读回，不访问设备。依赖前述 Python 环境、匹配 SDK
和已封存的原始文件。

```sh
bash artifacts/ws63-audio/hi3372-retired-clock-20261214/verify.sh
```

以下是**硬件**入口的用法说明。仅限原 GROUP_INSTALL 签名和已退场的 IV_LAST
现场，须已确认两端没有实验和板卡占用。需要 HSLink、现有 OpenOCD 和 fuser。
会短暂停住方格 MCPU 并恢复运行，不复位、不烧写、不打开 P2、无媒体及 IQ。
拒绝其余模式、镜像与不匹配的历史记录。原现场已读取，不作为回归重跑。

```sh
a=artifacts/ws63-audio
python3 -B tools/ws63_audio/hi3372_peer/observe_3372.py \
  "$a/hi3372-iv-last-window-20261214" "$a/hi3372-group-install-window-20261213/flash3372" \
  --retired-clock --snapshot-out "$a/hi3372-clock-ram-20261214"
```

独立新目录保留 40 份原记录、两份代码身份、六个时钟字段文件、运行前后
状态和结果。对共享记录两次读取不一致、标识错误或未完成均不判为已发布。
该结果没有流中时间戳，也不证明本次启动已执行新校准。

### 方格单成员媒体时钟对照

`--member-clock` 只在现有 `--check-group-install` 诊断构建生效。复用原先的
已鉴权父链、原厂单播、400 ms 先收及四次任务态成员检查。仅在该代媒体
首次准备时，经 SDK 共享记录两次读到同值、已完成、标识正确且本地 tick
有效，才锁定该 Hz。33185～34161 是该板前三轮事件观测推导的必要交集，
用于拒绝本次对照之外的值。它不保证发布值来自本次校准，也不定义量产范围。
流中读数只作观测，不再改动时基。失败不回退到 32000 Hz。

在仓库根目录使用现有 clang、方格 SDK 及其工具链。测试目录、构建目录均须
未占用。两条命令只做主机测试及隔离 SDK 构建，不会烧录、复位或启流。

```sh
h=tools/ws63_audio/hi3372_peer
bash "$h/check_peer_control.sh" /tmp/peer-clock-check
python3 "$h/build.py" ../hi3372/headset artifacts/ws63-audio/peer-clock-rebuild \
  --native-label-control --target-309-address 026300000309 --stock-acb-offset \
  --stock-acb-offset-phase-control --stock-peer-schedule-control --stock-peer-gfsk-2m \
  --host-sdu --peer-control --native-media --rx-lead --tx-dispatch --retire-host-drop \
  --check-group-install --member-clock -j8
```

构建输出 ELF、map、签名应用、输入清单和派发链接核对。新增
`hi3372_member_rate`（72 B）及 `hi3372_member_samples`（4 × 80 B），
分别保留准备时两次发布值、tick 及选择结果，和成员原始计数双读。
成员窗口变化、身份或双读不一致时不得从相邻计数反推逐包命运。

#### MEMBER_CLOCK 部署和取证范围

仅允许新 G 固件配已安装的 IV_LAST T。主机端的 `observe_309.member_clock_plan()`
固定一轮 30 秒观测、每方向名义 300 帧、无重试、无 IQ。准备阶段使用既有
`loader_download.py prepare` 生成安装与恢复包。完整前像取自 GROUP_INSTALL。
两包均为 295 个扇区，范围没有变化，离线 expected-extension.bin 为空。P2
实装仍须在写前独立读取最后 4096 B、复读全部 1208320 B 并匹配前像，
写后全量回读。旧签名、旧成员和旧回执不能充当新窗口结果。

在仓库根执行以下离线检查，不连接设备。依赖 Python 3、tclsh、匹配的
SDK、已封存 ELF/map、部署与退场记录。归档中的一次性现场脚本不作回归执行。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B artifacts/ws63-audio/hi3372-member-clock-preflight-20261214/verify.py
python3 -B -m unittest test_loader_download test_observe_309 test_observe_3372 test_media_layout test_media_evidence
```

硬件阶段会经 HSLink 复位方格并由 P2 烧录应用，309 仅 AP1 读回及正常启动。
两端退场后按本次签名、42 项对象、启动边界和同代成员复核。计数只覆盖
有效观察点之间的区间。统计窗变化或双读不一致不拼接。成员分类中的合格非空
只指原厂长度判断，错误分支没有相应长度证据。不能等同于 0xA4、正式
回调、播放、MIC 验收或 RF 观测。

### MEMBER_CLOCK 实测复核

在仓库根使用前述 Python 环境。以下命令只读取现有证据，无设备访问。
第一条按原正式判据返回 1。第二条只比较已封存的 IV_LAST 和 MEMBER_CLOCK
两次观测，输出 JSON，返回 0 只说明证据可复核。第三条同时校验历史失败。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
python3 -B "$p/media_evidence.py" "$a/hi3372-member-clock-window-20261214"
python3 -B "$p/iob_control_evidence.py" --member-clock
bash "$a/hi3372-member-clock-result-20261214/verify.sh"
```

以各自的代次、成员和事件边界比较 [begin,end) 计数。只反推实际采样的
本机 tick，源计划起点和播放期限不作采样点。跨端同包、实际发射、物理时差和
错误位原因均未由此确定。归档的设备写入脚本不可作离线复核命令。

### MEMBER_CLOCK 故障隔离

原检查要求退出本地 STOP 时控制授权已经清除。该样本仍为 1。保留旧失败，另查同代
较晚的断链状态、故障删组、两方向路径隔离、全局额度和 T 端原生池。
在仓库根用上节的 Python 环境运行下列离线检查。

```sh
python3 -B -m unittest test_observe_3372.MemberClockIsolation
python3 -B -c 'import observe_3372 as g; print(g.member_clock_exit_evidence(g.ARTIFACTS/g.MEMBER_CLOCK_TRIAL)["failed_checks"])'
```

`observe_3372.py TRIAL TRIAL/flash3372 --retired-member --snapshot-out OUT` 是
本次限定的一次性实板读回。TRIAL 为 `hi3372-member-clock-window-20261214`，
OUT 为新目录 `hi3372-member-clock-isolation-20261214`，均在 `artifacts/ws63-audio/`。
仅用于此前已确认退场的同一镜像。需要 HSLink 空闲且 P2 在位。短暂停主核，
读取 42 个对象及应用与蓝牙核的代码身份后恢复运行，无复位、烧录或发流。
仅接受独立读数完整且与旧对象逐字节相同。采集后调用 `check_member_clock_isolation`
离线复核。正常 RELEASE、同次启动复用和正式交付保持失败，不能用复读覆盖。

### 309 原生收发的同事件复核

从仓库根执行。Python 3 读取封存的构建、部署和两端记录，输出 JSON。
不接触设备，不执行归档脚本。返回 0 要求输入集合及混合清退排除符合预期，
模型是否相符另见 summary。对照只移动本机 RX 事件下标。缺少原始对象时
不替换为人工推算。未判定空口结果。

```sh
p=tools/ws63_audio/hi3372_peer
r=artifacts/ws63-audio/hi3372-retire-relation-20261214
sha256sum --quiet -c "$r/inputs.sha256"
python3 -B "$p/test_tx_retire_relation.py"
python3 -B "$p/tx_retire_relation.py" | cmp - "$r/result.json"
```

### T 端逐票观测构建

`--vendor-tx-retire` 只能与 309 作为 T 的原 IV_LAST 全套参数使用。从仓库根
复用 `artifacts/ws63-audio/build-fangge-media-309-iv-last-20261214/driver-command.json`
中 argv，仅换到新的构建目录并附加此开关。使用原 SDK 和 Python 3，
构建更新共享输出，不烧录。保持独占。无此开关时旧版本仍只取前四笔。

主机使用 CTest 的 `vendor_tx_pd_owner_and_first_four` 和
`vendor_tx_retire_clock_ownership_and_limits`。ROM、时钟调用者、硬件、
分配和完成均为夹具。上线还需核查最终 ELF 的唯一原始读、返回地址、
原厂分支、业务构建与回读身份。

原生释放后任务侧输出 TX_RETIRE_TRACK 和 TX_RETIRE_BLOCK。每行至多三条，
每条 12 个十六位十六进制数，高位在前。依次为票号、装载及归还事件、
本次 PD 与原生 START 返回时的头、PD 两个原始状态字、覆盖掩码、
调整后的粗时钟和软件期限各两字。掩码从低位起依次检查归属、活动退休、
观察时机、同事件时钟、对齐、长度、计数关系及初始状态。结果须再与
旧四条、真实调用者和最终总账核对。记录满时另记遗漏，不重用旧样本。

TX_RETIRE 窗口使用 observe_309 的 check_tx_retire_build 和
observe_3372 的 check_tx_retire_predecessor 做离线入场核验，
只接受指定 T 构建、原 G 部署和封存的退出隔离证据。具体身份及一次性
硬件边界见 docs/ws63_audio/hi3372-interop.md。两个函数不操作设备。
observe_309 和 observe_3372 的硬件模式会读板、复位或开始通信。
不得将历史部署命令用作回放。media_evidence 只在新原始记录封存后解码。

`PYTHONPATH=tools/ws63_audio python3 -B tools/ws63_audio/hi3372_peer/tx_retire_track.py`
只读本次封存 TX_RETIRE 构建、部署和两端记录，以 JSON 输出逐票、条件时钟
及跨组预测。依赖同目录既有媒体审查器和部署档案。完整性检查失败退出 1。
退出 0 仅表示样本满足证据约束，比较不符也会保留，不能用作应用交付判据。
历史 13 轮仍由 tx_retire_relation.py 复核。这两个入口均不连接、烧写或复位设备。

`observe_3372.py --retired-member` 仅接受已绑定部署的 MEMBER_CLOCK、TX_RETIRE、
MEMBER_HISTORY 和 MEMBER_QUEUE 退场档。复核本次 309 读回、故障最终账本和 G 原部署，要求目的目录未使用且
HSLink 和 P2 空闲。该操作会短暂停住再恢复 MCPU，只读各版本指定的 42 或 44 个记录和
镜像身份，不复位、不刷写、不启动新成员。可用 check_member_clock_isolation
离线重放。即使一致也只能进入隔离处置，禁止解释为成功停止或原会话可用。
MEMBER_QUEUE 另验原始 RX_BASE 故障退场，要求两个 STOP 边界均已取消授权。
旧三窗仍要求本地采样在撤销授权之前，不能混用镜像、窗口或退出状态。

只读重放示例（在仓库根执行，不操作设备）：

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    python3 -B -c 'import observe_3372 as g; print(g.check_member_clock_isolation(g.MEMBER_QUEUE_ISOLATION))'

### 单父连接的对端能力记录

在 MEMBER_CLOCK 的方格构建命令增加 `--member-remote-features`。只在
原有 CM 回调表记录首次标准及厂商通知，不增发查询。依赖配套 SDK 的
72 B 表，未启用时不安装这两个观测回调。构建及以下测试均不接触设备。
新 ELF 的 `hi3372_member_remote_features` 固定 64 B，小端布局
`6I2Q8H8B`。退场后与同一父连接的 `g_generation` 及 `g_connection`
交给 `media_evidence.member_remote_features`。返回 complete 只表示两项
回调及缓存观察齐备。缺失、零版本、空指针、重复和溢出不给完整结论。
厂商位只有带成功状态的有效报告才有布尔值。严禁用旧 ELF 地址采集。

在仓库根用 Bash、Clang 和 Python 运行。只产生临时主机程序。

```bash
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
peer=tools/ws63_audio/hi3372_peer
sdk=../hi3372/headset
audio=src/application/ws63/ws63_audio
tmp=$(mktemp -d)
headers=(-I"$sdk/include" -I"$sdk/include/osal" -I"$sdk/include/middleware/services/bts/sle" -I../hi3372/microphone/include/middleware/services/bts/sle -I"$audio/core" -I"$audio/include" -I"$peer")
prod=(-DHI3372_DISCOVER_SERVICES -DHI3372_NATIVE_PARENT_10MS -DHI3372_STOCK_PEER_SCHEDULE -DHI3372_TARGET_309_BYTES=2,0x63,0,0,3,9)
opt=(-DHI3372_MEMBER_CLOCK -DHI3372_MEMBER_REMOTE_FEATURES)
host_case() {
    local name=$1
    shift
    clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all "${headers[@]}" "$@" \
      "$peer/test_peer_connect.c" "$audio/core/audio_device_info.c" "$audio/core/audio_service_wire.c" \
      "$audio/core/audio_pcm.c" -o "$tmp/test-$name"
    ASAN_OPTIONS=detect_leaks=0 "$tmp/test-$name"
    echo "passed $name"
}
host_case remote "${prod[@]}" "${opt[@]}"
host_case old-member-clock "${prod[@]}"
host_case discovery
python3 -B -m unittest test_media_evidence.MemberRemoteFeatures
```

### 方格接收分类历史

只在上述组合再加 `--member-history`。该构建命令不会烧录或复位。AS 任务
在 400 ms 先收段和源任务空档最多保留 44 点。每点间隔至少 80 ms，
距本次计划工作不足 2 ms 放弃采样。不添加任务、IRQ、日志或补读。
固定目标为 bmic 79ff4ed4…、组 8、槽 0、连接 1、成员 0xa2。

退场后从对应 ELF 中的 `hi3372_member_history` 读取 7400 B。
`member_history.member_history(raw, binding, group, lead, fg)` 的后四项
依次取同轮报告的 binding、group_install、rx_lead、fangge。两端点均
通过所有权、时间、事件和统计窗口校验才算差值。committed 仅保留
各个可能的写入顺序都能确认的槽。超过容量、发生清零或写入竞态时，
检查 capacity_reached、mask_issue、unresolved_other。合格非空数来自
+152，拒收分类不含长度。原始存值与分支掩码分列，不由错误数判定 MIC。

下列测试只读本地代码，Python 依赖与 media_evidence 相同。C 命令
使用上文 test_peer_install_check.c 的 MEMBER_CLOCK 夹具再加
`-DHI3372_MEMBER_HISTORY`。完整命令见本轮 host.sh。

```sh
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_member_history
```

### MEMBER_HISTORY 单次端点窗口

`observe_309.member_history_plan()` 固定 G 的 44 项布局及复用的 T。
T 的签名与 TX_RETIRE 共用，不能仅凭 T 镜像选择 G。旧 42 项退场证据只允许
隔离并替换已断开的旧 G。新 G 首启必须有 CM 初始化标记、两个无效 ID、
其余 39 个空记录以及四个原先允许的启动记录。制品、复原包及 AP1 的校验见
docs/ws63_audio/hi3372-interop.md。仅新试验允许 `member-history-1` 和
`MEMBER_HISTORY_AP1`。启动前 Tcl 校验不读活动记录。

从仓库根复核，依赖 Python、Tcl、已归档 SDK 产物及原始清单。下面只做离线
校验，输出比对结果，不连接设备。原窗口脚本记录实际操作，包含应用烧录、
两端复位和单次公告，不能作为离线回放命令。
```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-member-history-preflight-20261214
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$d/verify.py"
python3 -B -m unittest test_media_layout test_member_history test_media_evidence
```

回放第二个 G 的原生票据（默认仍读 TX_RETIRE）和配对记录。均不碰设备。
第一个命令的成功只证明 309 的票据可逐笔核算。遇到未分类 RX，保留
`controls[*].supported=false`。第二个命令将业务 FAIL 保留为退出 1。
```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/tx_retire_track.py" --member-history
python3 -B "$p/media_evidence.py" artifacts/ws63-audio/hi3372-member-history-window-20261214
```

`--retired-member` 也接受已封存的 MEMBER_HISTORY 失败窗口，只能使用
该窗口自己的 flash3372、ELF 和全新的 hi3372-member-history-isolation-20261214
目录。前两轮继续核对原 42 项，本轮核对 44 项。对本轮分别核对 G 的第 68 笔
在 DOWN 后归还，及 T 的 98 次原生退休与 1 次公开层取消。命令会用 HSLink
短暂停住并恢复已经断链的方格主核，仅取证一次，不用 P2，不复位，不写闪存。
下一次上电、重用或替换硬件之后不得对旧窗口重跑。

`check_member_clock_isolation(Path(...))` 对已有快照只做离线验证。
合格仅代表静止期复读与故障证据相符。原 STOP 失败和必须隔离的结论保留。

### 方格 G 首批发送队列记录

`build.py` 在上述完整 `--member-history` 配置后可选 `--member-queue`。
只在隔离 SDK 副本编译 demo_bmic_rx，输入是同版 headset 工程和本目录源码，
输出是全新目录中的 ACPU ELF、map、签名应用及清单。构建、测试和离线解读
均不烧录、不复位。没有新入口注册 ISO 回调。原 7400 字节前缀的格式不变，
同一记录增加 392 字节，含 MQ01、代次和首 8 个自然轮询点的两组 24 B 快照。
新布局须独立锁定固件和对象范围，旧 7400 字节读法不能用于该固件。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B -m unittest test_member_history test_member_queue
```

离线 `member_queue.member_queue(..., version=1)` 只接收同轮已绑定的原始
7792 字节、组、成员、时基、A4 受理及下交结果。旧证据须显式指定 0。
返回原历史统计及独立队列记录。前后不一致、时间不足、计数缺口和跨窗不插值。
首目标推算不证明 TXPD 选中、射频发射、对端交付或 ACK。

### MEMBER_QUEUE 的双端取证

从仓库根设置 `export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。
Python 3、Tclsh、Jimsh、GNU sha256sum 和对应封存目录用于离线核验。
`observe_309.member_queue_plan()` 只允许方格 MQ01 和 309 RX_EDGE r2 配对。
新一轮两端均要求独立安装。先以 `check_rx_edge_build` 比对 ELF、签名包、
审计和编译配置，再用 `check_rx_edge_preimage` 核对实机完整旧应用区。
`observe_3372.check_member_queue_predecessor()` 复核前次故障退场和 44 个
静止对象。故障退场不授权复用旧启动。方格应用区安装和恢复包使用原范围。
`loader_download.py` 的 prepare 只打包，传送、复位及板端回读有硬件副作用。
实板操作由主线程统一调度，禁止直接重放已结束的窗口。

只读入口为 `python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py artifacts/ws63-audio/hi3372-member-queue-window-20261214`
和 `python3 -B tools/ws63_audio/hi3372_peer/tx_retire_track.py --member-queue`。
原始证据未封存时两者拒绝判定。前者核对正式媒体与同代次 MQ01 记录，后者
按实际链接点复核 309 资源退休，均输出 JSON。RX_EDGE 仅在本轮事件轨迹
和原生统计之间解析，核对样本位置、状态、长度和既有时标。负状态下的数据
字可能残留，按原始字段输出。完整观测不计作媒体成功。

### 退场父连接的公开枚举

auth_choice.retired_queue 是 Python 3 文件核验器。仅用于 MEMBER_QUEUE 和 MEMBER_AUTH 的
原 RX_EDGE 实装。输入是对应的完整 UART、两次 224 B 的 RX 边界摘要和两次
40 B 的公开状态尾部。先独立核对原 ELF、固件回读、两端故障退场和 AP1 日志。
禁止传入整个连接对象。函数核对 11 个物理槽、时间戳、连接和授权状态，再返回
认证回调的公开枚举、是否同时启用和是否落在静态 AC 位图。它不选择算法。
下列命令不连接、复位或操作设备。历史现场脚本仅保存原操作，不能重放采集。

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    python3 -B -m unittest test_auth_choice
    v=artifacts/ws63-audio/hi3372-309-retired-review-20261214
    python3 -B "$v/replay.py" | cmp - "$v/choice.json"

### 方格 G 的公开认证选择和首次受理队列

在上述 MEMBER_QUEUE 的构建命令中加 --member-auth，仅用于方格 G。
构建在临时 SDK 副本中完成，不刷写设备。新增 8 B 位于同一份
member-history 的 [7792,7800)。原 7792 B 和 144 B 服务记录保持原义。
尾部是小端 I4B，依次为代次、公开算法、完整性枚举、认证记录状态、队列观察。
固定连接 1，须以同代 services 实际身份和组、成员证据复核。0x11 为单次
有效认证，0 为未见，0x12 包含重复、外来、失败或非法通知，诊断保持未知。
只读回调中 +16、+18 两个公开字节。没有增加回调或协议请求。

最后一字节只由 AS 任务写入。第一个被受理的 SDU 已返回后，在原有
install_check 第 2 号点读取两次，低半字节在前，高半字节在后。
每个半字节 0 表示无记录，4 表示头计数或深度超过 1，8～11 表示
8 + 2 × 非空头累计数 + 队深。只在同一成员、完整有效的双读区间解释。
两次相等仍非原子。禁止从此推导 TXPD 选择、发射或对端交付。

在仓库根运行以下主机 C 夹具。依赖 Clang、ASan 和同版 SDK 公开头，只读源码。

    p=tools/ws63_audio/hi3372_peer
    h=../hi3372/headset/include
    s=src/application/ws63/ws63_audio
    dir=$(mktemp -d)
    for test in test_member_auth test_peer_install_check; do
        clang -std=gnu11 -O2 -Wall -Wextra -Werror -fsanitize=address,undefined \
          -ffunction-sections -fdata-sections -Wl,--gc-sections -I"$p" -I"$s/core" -I"$s/include" \
          -I"$h" -I"$h/osal" -I"$h/middleware/services/bts/sle" \
          -I../hi3372/microphone/include/middleware/services/bts/sle \
          -I"$h/../middleware/chips/socmn2/include/shared" -I"$h/../drivers/chips/socmn2/include/shared" \
          -DHI3372_PEER_CONTROL=1 -DHI3372_CHECK_GROUP_INSTALL=1 -DHI3372_MEMBER_CLOCK=1 \
          -DHI3372_MEMBER_HISTORY=1 -DHI3372_MEMBER_QUEUE=1 -DHI3372_MEMBER_AUTH=1 \
          "$p/$test.c" -o "$dir/$test" && "$dir/$test" || exit 1
    done

#### MEMBER_AUTH 单次读回与回放

只允许 71025841e 对应 ELF、签名应用和原 MEMBER_QUEUE 已安装的 RX_EDGE
配对。旧地址从 0x60013868 读 7792 B 会碰到新系统队列。按签名选择
0x60013250 起 7800 B，仅冷启空记录和退场快照可读，保留其余 43 项。
部署前先独立重放前代 44 项退场隔离，随后 309 AP1 全区读回须有新标记。
不接受换路径、旧回执、缺失末扇区、换固件、第二次写 309 或同次启动续用。
方格的安装和恢复包均限定 295 扇区，保留前一镜像末 576 B。
实际烧录会复位、擦写方格应用。现场仅按互通记录中已冻结的一轮操作。

以下从仓库根执行，仅解析文件，Python 3 依赖沿用上述工具环境。
首条命令在未封存时应拒绝。第二条核对事件标识、已装载和资源退休。
第三条运行公开认证字段、回读和观察布局测试，不复位或写设备。

    p=tools/ws63_audio/hi3372_peer
    export PYTHONPATH=tools/ws63_audio:$p
    python3 -B "$p/media_evidence.py" artifacts/ws63-audio/hi3372-member-auth-window-20261214
    python3 -B "$p/tx_retire_track.py" --member-auth
    python3 -B -m unittest test_auth_choice test_observe_309 test_observe_3372 test_media_layout

输出 member_auth.indication 仅表示 G 的父连接通知。first_accepted_queue
要求安装点 2 有效、已受理 1 帧、计数器绑定和两次同值，证据不足输出
queue_issue。两侧公开选择相同也不能确认实际加密引擎、方向、计数器、
MIC、空口或 PCM。缺失和拒收均保留原交付和故障账本结论。

在上述同一环境执行 `python3 -B "$p/auth_choice.py"`，仅离线读取封存的
MEMBER_AUTH 媒体窗、G 退场复读和 T 应用区与状态复读。依赖 sha256sum。
输出 JSON 中 algorithm_match、integrity_match 分别比较两端父链公开通知。
脚本正常退出代表证据可解析，差异会保留为 false。缺少回读、混用连接或
旧代次会报错。该入口不打开串口或调试器，不改变任何固件或设备状态。

同一环境下 `python3 -B "$p/iob_control_evidence.py" --rx-flow` 只读回放
原 MEMBER_AUTH。JSON 的 t_native.content 版本 2 分列合格原长度、是否调用
原厂取长、返回值、分派、缺少所有者、入队和原生交付。旧 clean_empty 与
clean_nonempty 是原始长度分类。accepted_nonempty_observed 需要连续的
取长及所有者证据，缺取长记录返回 null。正式接收和消费另看 t_media 与
g_media。此工具不会连接或更改设备。单测用 `python3 -B -m unittest test_iob_control_evidence`。

#### AC1 受保护套件对照

在 7cff589e5 的 RX_EDGE 构建命令末尾加 `--vendor-ac1`，换用空输出目录。
板号、角色和唯一冷启动计划由 `observe_309.ac1_plan()` 固定。只读离线检查

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    python3 -B -c 'import observe_309 as t, observe_3372 as g; print(t.check_ac1_build(g.ARTIFACTS/t.AC1_BUILD)); print(len(t.ac1_predecessor())); print(g.check_ac1_predecessor()["snapshot_objects"])'

依赖原 MEMBER_AUTH 归档、G 的隔离记录、AC1 候选与 sha256sum。上式不连接设备。
`check_ac1_build` 校验签名、FWPKG、链接入口和补齐整区的预期哈希。
`observe_309 --readback-build` 使用 AP1 读回，必须有当轮独立安装回执。
实际安装仅在指定板 23121309 的应用区执行。原方格 G 沿用其原有烧录证明。
两个 observe 入口将分别复位相应的板，不用于重复采集旧窗口。
`auth_choice.require_ac1_selected` 读复位边界后的 UART 字节，拒绝缺少、
错序、冲突、非双保护和非本次算法选择。它只确认 T 的公开通知。

AC1 已封存。仓库根目录可执行以下离线命令，无设备操作。

    a=artifacts/ws63-audio
    bash "$a/hi3372-ac1-result-20261216/evaluate.sh" check

对比完整媒体结果、TX 退休和 RX 入口三份报告及退出码。配对退出 1 是已保存的失败。
报告中 suite_both_ac1 与 suite_binding 需要同窗 G 的公开指示及 T 的实际父代次。
`observe_3372.py --retired-member` 另需该轮目录、原 MEMBER_AUTH 的 flash3372
以及唯一新建的 --snapshot-out。会短暂停住并恢复方格主核，只核对停留对象与
代码见证，不复位、写闪存或允许同一次启动复用。

#### 方格父链 IV 对照的使用边界

仅可在上述固定 AC1 合成 PCM 构建命令末尾加 `--vendor-parent-iv` 并更换空输出目录。
仅构建，不接触设备。此选项共用父链已安装的 IV，无法保证相同密钥下跨链 nonce
唯一。禁止使用真实音频、用户数据或产品密钥，禁止纳入常规配置与长测。
普通构建仍使用逐链派生。主机检查用相同 CMake 树的
`ctest --test-dir <树> -R 'synthetic_parent_input|owned_child_setup'` 及
`PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_device_server_evidence`。
只使用合成夹具，无硬件操作。实验实际接线与退场规则见 hi3372-interop.md。

PARENT_IV 的离线检查复用上节 PYTHONPATH，依赖 AC1 和方格 MEMBER_AUTH 封存件、
两份相邻应用扇区的历史读回及新构建目录。

    python3 -B -c 'import observe_309 as t,observe_3372 as g; print(t.check_parent_iv_build(g.ARTIFACTS/t.PARENT_IV_BUILD));print(len(t.parent_iv_predecessor()));print(g.check_parent_iv_predecessor()["snapshot_objects"])'

以上仅读文件。正式安装前还要以冷启动前独立 AP1 读回确认 1662976 字节。
实际 309 烧录入口使用专属固件哈希并复位，方格复用原镜像。两个观察器受
parent_iv_plan 锁定，禁止用旧轮次路径再次启动。

已封存的 PARENT_IV 使用下列离线回放。工作目录为仓库根目录，依赖 Python 3、
sha256sum、cmp、同一批原始归档、ELF 和清单。无需设备，不复位或写入。

    a=artifacts/ws63-audio
    bash "$a/hi3372-parent-iv-result-20261216/evaluate.sh" check
    python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --parent-iv-flow
    python3 -B tools/ws63_audio/hi3372_peer/tx_retire_track.py --parent-iv

check 比对三份 JSON 和各自退出码。本轮 paired 为 1，flow、retirements 各为 0。
回放一致仅说明重现了原结论。核查传输时用 flow.json 分开看两端入口和消费，用
paired.json 的 link_setup 核对父子安装、同一代次受保护选择及回读，用
retirements.json 的 rows 看逐票退休。不从原始状态推断 MIC、成功发送或真实投递。
observe_3372.member_clock_exit_evidence 仅确认故障终态，保留本地 STOP 原失败。

#### 方格 v1 固定组的 Host 参数

旧版 SDK 的 16 B 组结构在偏移 14 仍有一个 Host 输入。该字节显式保零，
不把结构体填充当成协议值。测试在模拟组命令前独立比对前 15 B。
复用本页 `test_peer_iso_controller.c` 的 v1/v2 命令及 `check_host_paths.sh`。
已归档版本可从仓库根目录执行以下只读核对，需 Python 3、配套 Hi3372 SDK
的 llvm-ar/llvm-objdump、原生组归档、PARENT_IV 报告和本次构建产物。
只核两版调用点、原厂构造器和历史 0x2811 记录，不接设备。

    bash artifacts/ws63-audio/hi3372-native-group-profile-20261216/check.sh

#### 对照两轮已封存的 AC1 和 PARENT_IV

在仓库根用 Python 3 读取原始窗口、清单、实装文件与配对记录。无需设备。

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    python3 -B tools/ws63_audio/hi3372_peer/tx_retire_track.py --iv-contrast
    python3 -B -m unittest test_member_history test_tx_retire_track

输出 JSON。退出 0 仅表示二者可对照。原相邻区间未决数见 original_unresolved。
在同一成员单写、可见顺序一致、无隐式复位和回绕的假设下，以 bit0 单独增长
的区间锁定状态环相位。按首次生成前、跨提交、首受理快照后拆分 other。
T 侧仅按同号排程分段，无同包推断。缺少受理前后快照、相位约束或跨窗混用时
退出 1。不修改原业务判据或报告，不涉及烧录、复位或主动无线操作。

### 方格 G 的 CCM1 选择字段

在固定 309 的 2 MHz G 端 MEMBER_AUTH 参数后增加 `--ccm-selector`。构建使用
配套 Hi3372 headset SDK 及其编译器、签名工具，命令见
`artifacts/ws63-audio/hi3372-ccm-select-20261216/build.sh`，输出目录必须另选空目录。
只增加 G 任务取样，不启动设备。四个关联安装检查与四个自然空闲间隙各取双读，
记录 `hi3372_ccm_select` 固定为 736 B，字段只包含公开选择、使能、事件、队列、
基准和身份。独立的 `ccm_selector.member_points` 与 CM、安装点联合解码，
未采或不一致的双读不判算法，队列头不代表带载发射。

从仓库根目录执行 `bash tools/ws63_audio/hi3372_peer/check_peer_control.sh 新目录`
及上述 Selector 单测，依赖 clang、ASan/UBSan、两套 SDK 头文件及 Python 3。
输出仅有主机测试和临时可执行文件，不会连接、烧录或复位设备。

CCM 选择位的方格 ACPU 候选使用 stock-native-media-ccm-selector-309。
仅允许从 stock-native-media-member-auth-309 的已回读窗口进入。P2 下载时，
传 --from-controller-group 指向该前件签名，--predecessor-readback 指向
该次 flash3372/after.bin。新增 ccm-selector-extra 为 [0x154000,0x155000)。
prepare 是离线预检，不能代替 apply 的现场扩展区和整区逐字节核对。install
与 restore 均涉及设备停机和整区改写，restore 还原包含新增扇区在内的
1,212,416 B，按本次完整 before.bin 验收。在仓库根目录可离线复核，不触板
```sh
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_loader_upload test_loader_download test_loader_boot
```

309 选择位只在已鉴权 AC1 的 RX_EDGE 配置末尾加 `--vendor-ccm-selector`。
原 PARENT_IV 试验禁止叠加。对 T 的 CMake 主机测试可执行
`ctest --test-dir <build> -R '^owned_ccm_selector_'`。六个模拟 EM 用例覆盖
归属、退休、先发和迟到的第 32 个非空 RX。SDK 构建使用 build_audio.py，
构建和本节离线检查均不接触设备。

309 的 CCM_SELECTOR_RETIRED 只在本代原生资源退休后输出。每槽为小端
`<6H4B20H`，定义见 platform/ws63_ccm_selector.h。以构建清单中的
`vendor_ccm_selector_version` 决定记录格式，禁止按 UART 自行降级。

| 版本 | 角色和范围 | 槽顺序 | 完整掩码 |
|---|---|---|---|
| 1 | 已封存的 CDC1，原有实板工具只接收这一版 | 安装、首次 TX、首次非空 RX、任一方向先到的第 32 次 | 15 |
| 2 | 新 309 诊断构建，尚未部署 | 安装、首次 TX、首次非空 RX、第 32 次 TX、第 32 次非空 RX | 31 |

TX 指本地装载。RX 包括原生拒收。两者与应用交付、MIC 独立验算分开。
每方向达到 32 时各保存一次父子控制双读，未满 32 则该槽缺失。所有者、
读数、保护位或描述符无效均不能据零值推断 AES。离线解析时把清单版本
传给 `ccm_selector.follower_points(uart, generation, epoch, acb, iob, version=v)`
和 `ccm_selector.follower_packets(uart, version=v)`，前者还须提供独立核对的
父代、子代及两句柄。旧窗口默认值仍为 1。后者将读点和同向原生记录按
序数、事件、描述符和基准对应。缺槽、溢出、状态冲突或身份不符时不得
报告覆盖完整。新镜像仍不能使用 CDC1 现场入口。

CDC1 退休后两组 CCM_PD 与 CCM_BLOCK 每条最多三个记录。每个记录为 11 个
按打印顺序的 4 位十六进制半字。依次是本端事件、PD 字节偏移、SED+76、
基准低中高（高字低 7 位，上叠 0x3c00 选择位）、状态、控制、长度字、
TX 序列低 5 位或 RX 的 +24 掩码 0x40、不可用原因。RX 的控制和原始长度字
取 +4、+26。TX 取 +4、+24。两版合成记录回归可运行
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_ccm_selector_follower test_ccm_selector_packets`。

CDC1 只绑定同一固定目录的方格 G 和 309 T，所有入口需在仓库根目录执行。
使用 Python 3、原 P2、HSLink、OpenOCD 与 AP1。observe_309.ccm_dual_plan()
离线返回冻结配置，check_ccm_dual_build 检查签名、包、ELF 和调用审计。
在 309 **新整区回读** 后，observe_3372.py TRIAL OLD_FLASH --ccm-preflight
短暂停方格读旧应用 44 对象并恢复，不烧录、不复位。安装后
observe_3372.py TRIAL TRIAL/flash3372 --service-elf ELF --boot-check
只读首次扫描结果，必须无连接。正式 observe 会复位，须两端及接收器就绪，
不可单独重跑。现场命令、P2 写入回执及 UART 留在 TRIAL 下。归档后离线执行
media_evidence.py TRIAL、tx_retire_track.py --ccm-dual 和 iob_control_evidence.py
--ccm-dual-flow，输出 JSON。首项为完整媒体判定，另两项为取证，不替代正式交付。

CDC1 退场可在仓库根目录离线重放。不触碰设备，Python 3.11+，结果为 JSON。
```sh
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -c 'import json, observe_3372 as g; print(json.dumps(g.check_member_clock_isolation(g.CCM_DUAL_ISOLATION)))'
```
现场 --retired-member 仅用于已核实的单次故障隔离复读，要求同窗口
flash3372、完整账本及未使用的固定输出位置。会短暂停核和恢复运行，
不复位或烧录。CDC1 已采集完毕。旧 PARENT_IV 迟还分支与 CDC1 的
末笔本地取消分别判定，均不授予同启动复用许可。

### CDC1 同包证据复算

在仓库根目录用 Python 3.11+。只读封存的组、成员、309 UART 及事件账，
不连接硬件、不复位或烧录。加 `--air` 时还需 NumPy、原始双路 IQ 及上级
README.txt 所述固定 FT1 结果。命令只向标准输出写 JSON。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
R=artifacts/ws63-audio/hi3372-ccm-dual-result-20261216
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --air "$R/air.json" | cmp - "$R/packet-review.json"
python3 -B -m unittest test_ccm_evidence test_ccm_selector_packets test_ccm_selector_follower test_iob_control_evidence test_ccm_retired_member test_ccm_selector_g
```

`selectors` 报两端阶段读回，`coverage` 只核对 T 侧按事件与偏移识别的
描述符和安全退休。原始 RX 状态与掩码签名单列。未采到的槽、丢失的块、
重复使用的 PD、跨轮记录、算法冲突均不能补齐为成功。无 `--air` 时不作
任何空口关联。带此选项时 `rf` 保留原始统计，`intervals` 按两端点复算后
并置候选及本地证据，不以回调、明文、状态或描述符反选无线包。
`if_mic4` 是四字节保护尾假设下的半开扫描范围。结果不含包正文或标签。
命令成功只表示可重放，不代表 MIC 正确、已知发送者或交付成功。

同一工具的 `--rx-control` 另查实际 CDC1 ELF、历史负对照及当前 SDK 的
libbgtp.a。依赖上面的 PYTHONPATH、SDK 自带 ar 与 objdump、原历史归档。
对照其它已安装源码树用重复的 `--compare-sdk`，省略时只比较本仓库。
以下四份 SDK 的重放命令复用已安装的 jq，仅在系统临时目录解包指定对象。
没有硬件访问、复位或烧录。

```sh
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --rx-control \
  --compare-sdk ../fbb_ws63_mesh/sdk --compare-sdk ../../opensparklink/fbb_ws63/src \
  --compare-sdk ../hi_aiot_solution/hi_aiot_solution/ohos/device/soc/hisilicon/ws63v100/sdk \
  | jq -e '.rx_control' | cmp - "$R/rx-control.json"
```

`--rx-control` 还用本机 SDK objdump 核对同一 CDC1 ELF 的 ACB、IMB、IOB
错误处理，输出并列字段 `.rx_paths`。其中 `raw_status` 是 309 的 RXPD+2 首读，
`observed_signature` 保留 DONE，`reject_bits` 对应原厂拒收判断。
`record_if_unchanged` 仅为状态字不变时原厂重读会保留的位。不能拿它当第二次
实读，也不能从 ACB 和 IMB 的原因 27 推断 IOB 的拒因。附加结果只针对
本轮完整的非空拒收样本。缺代次、样本或指令不匹配时返回错误。

同一命令的 `.non_packet_status` 分开复核 G 原厂成员 DOWN 及其回执、T 父链
断开及所属代次、T 本地有效性检查及退休结果。重放只读本轮原始文件。断链
原因没有包身份，即使等于标准连接错误 0x1B，也不能判定某个 RXPD 的
完整性结果。三个判定字段中的 null 表示无逐包依据。保留 `.rx_control` 的
原始输出以及应用、消费和清退的失败判据。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --rx-control | jq '.rx_paths'
python3 -B -m unittest test_ccm_evidence.Rejection
```

附加 `--tx-guard` 只复核同一次 CDC1 的 309 发送检查和接收拒绝覆盖。
输入另需 309 ROM、应用整区回读、方格原厂 CTRL 读数和对应签名镜像。
沿用上述工具链、目录和 PYTHONPATH。只读本地材料，不读设备、改配置或重启。

```sh
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --rx-control --tx-guard | jq '.tx_guard'
python3 -B -m unittest test_ccm_evidence.LocalTxGuard
```

`protected_brackets` 为有效观察点编号，`protected_t_pd` 为观察标志检查
通过的 PD 行数。两个平台分别核对 SED+4 的保护位，算法参考 SED+14。
`same_group_ticket` 和 `next_group_ticket` 只按本地事件号列出反方向的
装载票。缺行保留 null，不相加。这个固定窗口不跨事件回绕，遇到回绕或
重复事件拒绝。工具不推断同组先后、空口实际选中、单包 MIC 或拒收原因。

只检查指定目标文件的两个未重定位代码段。缺消息表标成 null。
比较结果区分 ACB 的命名、IOB 的公共错误计数和历史实验相关性。

对本轮两份应用重放设备内验算入口核查，另需本机方格 SDK 的 llvm-nm、
已固定的原厂镜像和标准归档。只检查公用头、库、指令、符号及已有回读。
不访问设备、不执行在役密码运算、不取会话参数。输出 JSON。

```sh
python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --ccm-service-scope | cmp - "$R/active-scope.json"
```

只读预检遇到应用、标准或头文件版本变化会拒绝。公共向量重算另用
ft1_lengths.py，依赖含 SM4 的 cryptography，仅验证附录 F。

可选的 `--ccm-service-link` 从同一对 CDC1 读回开始，再核对方格 ELF 的
DWARF 定义、形参签名、可执行段、符号、链接 map 和签名镜像中的对照函数。
在上述依赖之外需要 PATH 上的 `llvm-dwarfdump`（实测 22.1.8）。
只输出定义位置、数量、代码可达性的静态证据和摘要，不输出形参值。
不连接设备、不运行加解密、不烧录或复位。新报告在
`defined_symbols.G.ccm_link`，原模式输出不变。仅适用于该实装，遇到
定义漂移、对照缺失或出现新的可执行映射即要求复核。

```bash
set -eo pipefail
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
r=artifacts/ws63-audio/hi3372-ccm-guides-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/pinned.sha256"
python3 -B "$p/iob_control_evidence.py" --ccm-service-link | cmp - "$r/check.json"
python3 -B -m unittest test_ccm_selector_g.CcmDriverLink
```

同一选项增加 `both` 时，同时检查 CDC1 的 T 端通用 SYMC 接口。用实装 ELF
内 4 组公开枚举、4 个可执行函数、签名应用、整区回读和链接反汇编，核对
两条通用配置路径的共同模式限制。还需本仓库 WS63 工具链的 readelf。
输入固定为原 CDC1 归档，禁止指定其他根目录、SDK 或导出。增量位于
`defined_symbols.T.ccm_link`。命令成功表示该限制已复核，专用 IOB 能力
和同包验算结果仍为 null。只读文件，无硬件操作或密码输入。

```bash
set -eo pipefail
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
r=artifacts/ws63-audio/hi3372-ccm-receiver-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/iob_control_evidence.py" --ccm-service-link both | cmp - "$r/result.json"
python3 -B -m unittest test_ccm_selector_follower.FollowerConfigTest
bash "$r/proof.sh" | cmp - "$r/proof.log"  # 独立使用 SDK objdump、addr2line、llvm-dwarfdump、jq
```

核对同一实装能否使用 PSA 或 mbed TLS 的另一条通用入口时，运行下列测试。
需要 Linux 主机 C 编译器、方格 headset SDK 的公开头和配套 mbed TLS
3.6.5 源码、SDK llvm-nm、两份 CDC1 ELF 及 309 map。缺文件时报告跳过。

```sh
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer \
  python3 -B -m unittest -v test_ccm_selector_g.CcmPublicInterfaces
```

同一 `test_ccm_psa.c` 分两次编译，让两个接口各用自己的头文件。只比较
公开类型编号、128 位长度和 CCM 的 4 字节标签模式。通过表示重现这版库的
AES 映射成功、SM4 映射不支持以及实装符号边界。不会调用密码运算、读取
会话输入、访问设备、烧录或复位。测试不能判定实际 IOB 引擎或某包的 MIC。

CDC1 的 309 原生接收入口固定使用当次构建快照及原 SHA-256。没有工作树回退。
要复查两端 SDK 驱动、构建对象、实际 ELF 和受保护成员接口的边界，另需
这两份本机 SDK、同一版工具链和归档路径。命令只读文件，结果为 JSON，
不访问硬件、不读取在役材料、不做实际包的 MIC 验算。

```sh
r=artifacts/ws63-audio/hi3372-ccm-binding-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/verify.py" | cmp - "$r/binding.json"
```

用 `--g-brackets` 核对本次方格接收循环、相邻成员快照与中间统计。
复用上面的 PYTHONPATH、SDK、原始封存和 jq。只在主机执行，不操作硬件。

```sh
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --g-brackets \
  | jq -e '.g_brackets' | cmp - "$R/g-brackets.json"
python3 -B -m unittest test_member_history test_ccm_evidence
```

`neighbors` 列举连续采样模型下 5 个 T 候选的相邻有效 G 快照。无边界时
保留空缺。即使有边界，`orders` 也只约束单写入者假设下的历史顺序。
`counterexamples` 展示相同总数可支持不同分配。该选项不修改原覆盖判据。
可以合用 `--air` 和 `--rx-control` 独立重放，不用假设的分配选择无线包。

复算 15 个条件位置的描述符与采样区间，使用上述双路 IQ 依赖和环境。
该命令只读封存，重新计算两个采样相位和丢扫描模型。无需设备。

```sh
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --air "$R/air.json" --pd-windows \
  | jq -e '.pd_windows' | cmp - "$R/pd-windows.json"
```

每行的 `scans` 是原始起点闭区间，`ranges` 内是从零起算的半开区间。
`opaque_sha256` 覆盖解出的 A3 整个数据区，不输出正文或单独的标签。
`t_local_tx_brackets` 枚举本次无回绕窗口内所有满足“装载组 ≤ 候选组 ≤
退休组”的实例。TXPD 和地址为 EM 字节偏移。相同偏移可复用，按 ticket 区分。
`t_rxpd_at_label` 是 T 在该组独立记录的 RXPD，可能只对应反向业务。
不依据本地记录增删任一方向假设。空列表仅表示没有覆盖该标签的本地记录。

### 用 CDC1 退休频点检验错误的同包关联

`--retirement-bins` 须配合 `--air` 和 `--pd-windows`，复用上节的 Python、
NumPy、SciPy、jq 与封存 IQ。只读本地文件，不连仪器、不复位、不访问会话密钥。

```sh
A=artifacts/ws63-audio
R=$A/hi3372-ccm-dual-result-20261216
F=$A/hi3372-ccm-bins-20261216
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --air "$R/air.json" \
  --pd-windows --retirement-bins | jq -eS '.bin_conflicts' | cmp - "$F/conflicts.json"
python3 -B -m unittest test_ccm_evidence
```

`crc_views` 统计给定频点 CRC 合格的采样观察数，两个采样位置可能对应同一条
候选。T 端按已核对的本地装载实例查退休时的物理索引，经表 45 换算频点。
`tickets_ending_here` 只列该条件组号下退休的实例，保留原 `pd_windows`
中跨事件持有的全部选择。`opposite_in_both_models` 是反例标记，表示该频点
只有一条合格观察及一笔 T 退休，且两套方向模型均只允许 G。没有反例时也
不能凭唯一频点断言同包，发送与接收的独立 MIC 字段均保留 null。

### CDC1 首个带载拒收的本地与采样记录

使用前述 Python、jq 和封存记录。先验证指定 CDC1 的带边审计摘要，再检查
UART 原始槽、首个非空快照、分包记录与方格 MQ01 的有界前缀。仅本机读取，
不连接设备。输出的 `transition` 保留两个时域以及两读跨事件的情况。
未捕获的实际发送与独立 MIC 仍为 null。封存原图和重算方法见
`docs/ws63_audio/coupler-rf-evidence.md`。

```sh
A=artifacts/ws63-audio
W=tools/ws63_audio
R=$A/hi3372-ccm-transition-20261216
export PYTHONPATH=$W:$W/hi3372_peer
python3 -B "$W/hi3372_peer/ccm_evidence.py" --edge-report "$A/hi3372-ccm-edges-20261216/audit.json" | cmp - "$R/transition.json"
python3 -B -m unittest test_rx_edge test_ccm_evidence
bash "$R/replay.sh"
```

同时指定 `--edge-report` 和 `--g-brackets` 会附加 `g_head_bound`。
需要本机方格 SDK 中与 CDC1 匹配的签名 bmic 和 ROM 符号。推算只用
方格本地有效的 CCM 5、6 和 MQ01 6，不用作 RF 选包条件。保留 MQ01
原来的区间错误和独立的实际发送字段。两项单独使用的旧输出不变。

```sh
python3 -B "$W/hi3372_peer/ccm_evidence.py" --edge-report "$A/hi3372-ccm-edges-20261216/audit.json" \
  --g-brackets | cmp - "$A/hi3372-ccm-first-head-20261216/heads.json"
```

### CDC1 反向候选与方格接收统计

沿用上节的 Python、原始归档、SDK 和离线环境。附加 `--return-windows`，
同时要求 `--edge-report` 与 `--g-brackets`。读取原带边报告、309 UART、
方格成员历史和安装读点。输出 JSON，不读写设备，不获取会话材料。
`transition.return_windows` 保留所有含 T 发射假设的位置。每笔持有记录的
`count_if_load_base_applies` 只在装载基准仍然适用时成立。G 统计是相邻
本地快照的差值，不给单包补错误码。无有效区间时仍保留 RF 假设。

```sh
A=artifacts/ws63-audio
W=tools/ws63_audio
export PYTHONPATH=$W:$W/hi3372_peer
r=$A/hi3372-ccm-return-20261216
python3 -B "$W/hi3372_peer/ccm_evidence.py" --edge-report "$A/hi3372-ccm-edges-20261216/audit.json" \
  --g-brackets --return-windows | cmp - "$r/return.json"
python3 -B -m unittest test_ccm_evidence.ReturnCoverage
```

### CDC1 方格选头与回执的证据范围

在仓库根目录用 Python 3、本机 Hi3372 SDK、CDC1 封存的 ELF、原始选择器
及退场记录重放。此项独立于 IQ 拟合，无需访问设备或安全材料。

```sh
W=tools/ws63_audio
R=artifacts/ws63-audio/hi3372-ccm-publication-20261216
PYTHONPATH=$W:$W/hi3372_peer python3 -B "$W/hi3372_peer/ccm_evidence.py" --g-publication | cmp - "$R/publication.json"
jq .g_publication "$R/publication.json"
```

输出给出第二帧本地计划时刻两侧的读点、回执数、全 DONE 和同地址再次
选中两条路径的可见值。实际发送描述符、组号、PSN、独立 MIC 均保持空值。
运行原模式不会读取此额外报告或把条件推断当作空口判据。

同一归档可追加核对首末成员回执和源帧时限。保持上述 Python 路径和依赖。

```sh
PYTHONPATH=$W:$W/hi3372_peer python3 -B "$W/hi3372_peer/ccm_evidence.py" --g-first-returns | jq .g_first_returns
```

只读复核这次实装的 Host 计账指令、生成器版本、队头读点、成员回执与 DOWN
次序。输出保留直接读数和两份有条件的界限。两者没有共同观测时刻。不能用
SDK 计数给首笔回执指定 PSN，不能将本地队头当成实际物理发送。无设备操作。

### CDC1 描述符地址复用检查

使用 Python 3.10+、现有板端和频带边缘封存文件。从仓库根执行。此命令
只读离线报告、原始板端记录和配套构建，不连接设备、不重新采集 IQ。

```sh
a=artifacts/ws63-audio
w=tools/ws63_audio
export PYTHONPATH=$w:$w/hi3372_peer
python3 -B "$w/hi3372_peer/ccm_evidence.py" --pd-aliases \
  --edge-report "$a/hi3372-ccm-edges-20261216/audit.json" | jq .transition.pd_aliases
python3 -B -m unittest test_ccm_evidence.DescriptorAliases
```

该选项核对固定的 audit.json、独立解码 reference.json 及同一成员的本机账本。
`positions` 合并两路观察，`distinct_extents` 按完整不透明数据区计数。
`collisions` 只列出同一组公开字段对应不同数据区的反例。带采样空洞并
使用 RX1 空控制约束的方向仍为条件假设。两向未决、同时持有多笔或缺少
唯一装载的样本不参与反例筛选，仍计入总数。空反例列表不证明唯一关联。
不输出密文、标签或密钥。无独立结果时三项 MIC 相关判断保留 null。

### CDC1 整段方向与描述符占用

离线使用 Python 3.10+、NumPy、SciPy 和前述封存输入。在根目录执行，
不连接设备，不改参数，不导出载荷或密钥。只输出公开读点和条件路径。
`--joint-routes` 同时启用原有描述符复用、方格计数和 T 端退场检查。

```bash
a=artifacts/ws63-audio
w=tools/ws63_audio
export PYTHONPATH=$w:$w/hi3372_peer
python3 -B "$w/hi3372_peer/ccm_evidence.py" --joint-routes \
  --edge-report "$a/hi3372-ccm-edges-20261216/audit.json" |
  jq '.transition.joint_routes.routes[] | [.phase,.mode,.roles,.min_scans,.missing_t_hold]'
python3 -B -m unittest test_coupler_ft1_gaps test_coupler_ft1_edges test_ccm_evidence
```

`roles` 与 `events`、`mhz` 按位置逐项对应。同一行必须整体使用，不能把不同
行的角色随意组合。每种控制扩展的补入下界只在额外的双侧残差条件下成立。
`missing_t_hold` 指没有覆盖该组的 309 已登记票据。没有该读点也保留该路径。
`t_tx` 的 ticket 和 `t_rx` 的 ordinal 可回查同一报告的原始记录，两者不共用
编号。不得据此选择实际方向、推断丢样、验证 MIC 或认定对端收到业务帧。

同一输入加 `--directional-pds`，自动执行联合路径检查，分列每个条件方向的
收发证据。依赖同上。以下只重放封存的非敏感观察，不访问硬件。

```bash
w=tools/ws63_audio
export PYTHONPATH=$w:$w/hi3372_peer
python3 -B "$w/hi3372_peer/ccm_evidence.py" --directional-pds \
  --edge-report artifacts/ws63-audio/hi3372-ccm-edges-20261216/audit.json |
  jq '.transition.directional_pds | .position_counts, (.rows[].choices[] | select(.event==110))'
```

旧报告的 `t_descriptor_class` 始终描述 309 的本地接收。假设方格发射时，
读 `t_rx_if_g`。假设 309 发射时，读 `t_tx_if_t` 的持有清单，同组接收只列在
`t_opposite_rx_if_t`。空数组表示没有登记，null 表示该方向不适用。
G、T、GT 分别表示整窗可行路径中该位置的发送者候选集合。GT 只计一个
位置，两种解释都保留。具体组合仍须查 joint_routes，不能按本地错误挑选。

### CDC1 逐位置审查表

在仓库根目录用 Python 3.10 以上版本和前述封存 SDK、双端记录及带边报告
离线重放。不打开串口、调试器或 E310，不写入设备。输出到标准输出。

```bash
w=tools/ws63_audio
a=artifacts/ws63-audio
PYTHONPATH=$w:$w/hi3372_peer python3 -B "$w/hi3372_peer/ccm_evidence.py" \
  --packet-index --edge-report "$a/hi3372-ccm-edges-20261216/audit.json" |
  cmp - "$a/hi3372-ccm-index-20261217/packets.json"
```

`--packet-index` 需要 `--edge-report`，可另选 `--joint-routes`。它先执行原有完整窗口与方向核对，
再对同一清单生成精简索引。旧入口保持原输出。每个位置仅一行，
`views` 为接收通道、起始扫描号、数字频点，`rails` 按观察列触顶分量数。
`scan_bounds` 按不同起点保留区间，以扫描点计，左闭右开。假设 4 B MIC 时，
密文从 `body_start` 到 `tag_start_if_mic4`，保护尾到 `crc_start`。
`opaque_sha256` 对应整段 324 B。输出没有载荷、单列标签值或密钥。

`if_fit_holds` 只列模型解释。G 发送时记录对应的本地 T 接收读点。T 发送时
保留每个装载和退休区间覆盖该组的票据，空列表表示没有登记。
`count_if_load_applies` 仅用装载时基准与该次装载的 SN，
`count_if_base_applies` 仅用接收读点基准和候选空口发送 SN。
两者均按 39 位回绕，不作实际引擎计数。位置、票据、事件组和描述符地址
各有独立作用域。`unknown_for_every_position` 下的空值表示无逐包判定。

G 方向的条件接收记录还须满足 T 的原始 16 位状态、DONE 与错误位掩码、
本地事件分类三者相容。索引独立检查原值与签名，保留被掩掉的位。
不得把 T 的反向接收状态用于证明 T 发射，签名也不判定 MIC。

### CDC1 跨位置的方向组合

同一次窗口的多个位置要一起解释时，加上 `--joint-routes`。仅重放封存的
观察，依赖和输入同上，无设备访问。单独的 `--packet-index` 保留旧输出。

```bash
a=artifacts/ws63-audio
w=tools/ws63_audio
PYTHONPATH=$w:$w/hi3372_peer python3 -B "$w/hi3372_peer/ccm_evidence.py" \
    --packet-index --joint-routes --edge-report "$a/hi3372-ccm-edges-20261216/audit.json" |
    cmp - "$a/hi3372-ccm-path-index-20261217/indexed.json"
```

`joint_choices.alternatives` 中每项覆盖整窗。第 i 个 `choice_indices` 值 k
指向 `rows[i].if_fit_holds[k]`，均从 0 计。按一整行索引向量读取，禁止将不同
路径的局部选项自由组合。`fits` 保留对应的起点解释、频率假设、调度策略、
条件扫描缺口下界和控制延伸计数。两种起点拟合可以共用同一组索引，不增加
实测包数。实际路径和丢样数保持未知。不得据此给发送、接收或拒因赋值。

### 方格本地 STOP 的末次等待

在仓库根目录运行。依赖 Bash、Clang、Python 3 和相邻的 Hi3372 SDK
头文件。两个入口写入新的主机测试目录，不烧录、不复位、不接触串口。

```bash
p=tools/ws63_audio/hi3372_peer
out=$(mktemp -d)
bash "$p/check_peer_control.sh" "$out/control"
bash "$p/check_host_paths.sh" "$out/paths"
```

控制夹具对 native-media 和 rx-lead 均注入最后一次归还、排空、计时失效
及重复 STOP。以 2 s 为开区间上界。到点时仍在借用的槽保持隔离，
随后观察到空闲不能把同一轮改判成功。输出的 `free-*`、`drain-*`
为夹具快照，SDK 时钟与等待由测试驱动。正常退场仍需实板证据。

同一入口的 `sink-future`、`sink-edge`、`sink-retry`、`sink-cancel`
和 `sink-last` 检查接收窗口与 STOP。用夹具的 SDK 返回值 42 结束发送，
让接收槽直接进入排空。v2 中 `valid` 表示经内容检查的不同帧号，
`repeat` 包括重新提出的同一帧。接收成功另看 `icb.delivered`，
实际消费看 `consumed`。已退休后才能使用最终 ICB 计数。队满、重复、
拒收和预期 SDK 错误仍在记录内。这些负例不能作为双向业务通过证据。

同一控制脚本的 `open-*`、`stop-*`、`release-*` 和 `start-clock-back`
分别在 SDK 返回和唤醒路径注入时间。普通记录为 100 B OPEN/RELEASE
加 144 B 媒体方法，START 回退用例只输出后者。成功响应与操作结果
分开核对。到点、晚醒及回退均不算按时完成。

同一脚本的 `sink-before`、`sink-at`、`sink-after`、`sink-clock-back`
在两种构建中均等待 G 的首笔 TX 才开始入站，使第 299 帧落在 STOP 排空中。
注入点为外层读钟返回后，正式回调和提交保持 300 次。核对原轴、实际数字
决策时刻、补零、槽和回收。时钟回退不填造迟到量，末次读点不可靠时置零。
`media_evidence.py` 的 v2 固定全帧检查要求无重试、有可用起点，末帧偏差
落入 [0, 10000) µs 且不超过记录的峰值，峰值也须小于 10000 µs。v1
保留原统计口径。这个检查不用于局部缺帧的播放时间推定或跨端时延。

`check_peer_control.sh` 的同一组构建还在首帧、末帧和两个 STOP 完成边界
注入成员丢失（`*-down`）或父连接失效（`*-parent`）。每个用例单独进程，
输出 544 B 边界、52 B 关联和 960 B 消费快照。未退休时读最后一次边界内的
ICB 计数。`tail-stale`、`tail-other`、`tail-late` 分别检查操作代次、操作码、
原超时上限，均须保持本地故障隔离。该组为主机 C 注入，不连接设备。

同一脚本的 `reverse-early` 和 `reverse-during` 覆盖已排队与等待回复中
收到的反向 START。前者应取消，后者允许继续。实际方法服务测试还会在
回调取时中途模拟正向 START 发布，检查同一刻度内的先后次序。v2 离线
核对要求唯一的反向请求不早于本次正向发布前读点。旧记录无法区分同刻度顺序。

同一脚本的 `path-remove`、`path-cancel-failed`、`path-rollback` 在正常与
400 ms 先收配置中模拟移除失败。断言最后一个任务消费者先关闭反向方法，
不再接管新请求，保留未退休成员及资源。另由真实 0605 服务加模拟 SDK
验证取消应答提交失败及迟到请求。以上用例看退出码和日志，不采集设备。

### 首两笔 A4 和第一次本成员完成回执

新构建的 `--tx-dispatch` 复用原任务及临界区，不新增设备命令、锁或时钟读取。
在构建目录的 dispatch-link.json 查 native_layout.hi3372_tx_first_order，
与 manifest.json 的 tx_first_order、ELF 和对应固件一起核对。旧 CDC1 没有
此记录。新 ELF 尚需单独核对实装读点，不能套用旧的绝对地址或复用发行许可。

A4O1 小端 76 B。前 9 个 u32 为标识、版本、长度、代次、连接、组、槽、
成员句柄和组句柄。偏移 36 处保留前两个有效 A4 各自的 u16 PSN、进入和
返回顺序号。偏移 48 是第一次匹配事件 9 的顺序号、当时累计 A4 进入和返回
数及零保留位，共 4 个 u16。偏移 56 保留第一笔 HCI 分派的 PSN、身份标志、
成员状态、待处理计数和全局额度，共 5 个 u32。顺序只在 A4 进入、返回和
首个成员事件之间可比。首笔 HCI 的行采样在调用发送之前。无载荷或安全材料。

离线模式使用 Python 3、Clang、ASan/UBSan 与现有两套 SDK 头。为输出指定
全新目录。不会刷写、复位或访问设备。

```sh
p=tools/ws63_audio/hi3372_peer
out=$(mktemp -d)
bash "$p/check_host_paths.sh" "$out/paths"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest discover -s "$p" -p 'test_tx_handoff.py'
```

order-{before,inside,after}.bin 依次包含 216、240、160、76 B 记录。
对应 JSON 由 tx_handoff.decode_first_order 输出。前两例主动构造与单一
计账者假设相冲突的待处理数，第三例仍不能给完成事件分配 PSN。首两笔
未完整返回、代次错配和无有效成员回执不产生可用结论。观察不负责退还额度。

### 2026-12-17　媒体安装的原始 SED 读回

受保护的方格 G／309 T 媒体回放需要完整的 PHY_OBSERVE、RADIO_BUDGET
两行。compare_native_parent.inspect_vendor_install 在媒体入口要求原始值，
复用 gfsk2m_evidence 的原行解析和 2 MHz 谓词。归档中的短版空 ISO
仍可按原接口核对。只给格式和带宽摘要不足以证明媒体配置。

从仓库根目录执行以下离线检查，使用 Python 3.10+ 与上文媒体工具依赖。
不接触设备、不写日志或更改原判据。

```bash
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B -m unittest test_compare_native_parent test_gfsk2m_evidence
```

完整行中 sed126、sed91 只限位宽。掩码不覆盖的位不作协议含义推断。
时间字段只证明保留的末次值，不能外推到指定包或作为 MIC 结果。

### CDC1 局部扫描间隔的条件下界

`--local-gaps` 只用于已核对的 CDC1 双收索引，须与整窗候选一起使用。
依赖与 `--packet-index --joint-routes` 相同。输入为原带边报告，输出 JSON
到标准输出，离线执行，不修改设备。端点、中间各段和最强约束均以双路共用
扫描点为单位。相交区间不能相加，也不能据最小缺口指定发射端。

```bash
a=artifacts/ws63-audio
python3 -B tools/ws63_audio/hi3372_peer/ccm_evidence.py --packet-index \
    --joint-routes --local-gaps --edge-report "$a/hi3372-ccm-edges-20261216/audit.json"
```

### 309 的逐事件时隙覆盖

仅保护开启的 2 MHz GFSK T 侧诊断构建随 `--vendor-ccm-selector` 增加
`vendor_slot_trace_version=1`。输出一行 SLOT_SPAN，沿用实际安装的时隙，
仅读取原有 PHY 快照。按开始调用前后分别累计，不在中断打印。
现场使用原生安装号、父代次和子 epoch，不能用 SDU 编号、事件号或
另一次建链的摘要代替。原 CDC1 无该行，旧入口只保留旧范围的结论。

Python 3.10+，沿用本目录依赖。以下命令仅离线验证，不连接、烧录或复位。

```bash
w=tools/ws63_audio
PYTHONPATH="$w:$w/hi3372_peer" python3 -B -m unittest test_ccm_selector_packets
```

`ccm_selector.follower_slot_span(uart, parent, epoch, acb, handle, installation,
version=manifest['vendor_ccm_selector_version'],
span_version=manifest['vendor_slot_trace_version'])` 接受单次启动的原始 UART。
身份由调用者根据已验证的 OPEN 和安装回执提供。它要求两向 PD、选择器
版本 2、完整时隙记录和同一次安装的正常事件清退，拒绝跨回绕、缺失、重复、
未结清、错代或越界记录。返回覆盖范围和首个时隙差异。side 为 1/2 表示
回调前/后，field 按 role、env_group、env_event、env_first、env104、
env108、env_events、sed100、sed156、sed98、sed62 从 1 开始。仅比较
sed156 低 9 位、sed62 低 13 位。首末 sed91 单独报告。invalid 位 0/1/2
表示所有者或读数异常、事件次序或调用失败、计数饱和。观测差异不改变
协议返回值。该结果不证明射频发送、描述符选中、完整性或正式接收。

### 两端 CM 保护观测，独立于音频服务

`build.py ../hi3372/headset OUT --target-309-address 026300000309 --parent-protection 1 -j6`
使用单独 SDK 副本生成方格 G 的 ELF、map、签名应用和 manifest，不写设备。
把 1 改为 0 得加密加完整性对照。只在固定 bmic 和原厂 Host 组合上使用。
真实请求的 +20 为模式，+18、+19 是已减一的算法、派生选择。连接锁只
授权一次首次配对。仅完整性请求不配置 SSAP、ISO 或音频。无密钥记录。
AA 返回须另查配对、认证、前后两次控制位与断开，不是 Controller 完成。

在仓库根用 Clang、两份 SDK 头文件运行离线测试，不连接板子。

```bash
set -eu
sdk=../hi3372/headset
p=tools/ws63_audio/hi3372_peer
a=src/application/ws63/ws63_audio
d=$(mktemp -d)
for mode in 1 0; do
  flags=(-std=gnu11 -fsanitize=address,undefined -Wall -Wextra -Werror
    -DHI3372_PROTECTION_REQUEST=1 -DHI3372_PROTECTION_MODE=$mode
    -DHI3372_DISCOVER_SERVICES -DHI3372_NATIVE_PARENT_10MS
    -I"$sdk/include" -I"$sdk/include/osal" -I"$sdk/include/middleware/services/bts/sle"
    -I../hi3372/microphone/include/middleware/services/bts/sle -I"$a/core" -I"$a/include")
  files=("$p/test_peer_protection_services.c" "$p/peer_protection_request.c"
    "$p/peer_connect.c" "$a/core/audio_device_info.c" "$a/core/audio_service_wire.c" "$a/core/audio_pcm.c")
  clang "${flags[@]}" "$p/test_peer_protection_request.c" "$p/peer_protection_request.c" -o "$d/aa"
  "$d/aa"
  clang "${flags[@]}" -DHI3372_TARGET_309_BYTES=2,0x63,0,0,3,9 "${files[@]}" -o "$d/cm"
  for n in {0..29}; do "$d/cm" "$n"; done
  clang "${flags[@]}" -DHI3372_TARGET_309_BYTES=2,0x63,0,0,3,8 "${files[@]}" -o "$d/other"
  "$d/other" 30
done
```

#### 2026-12-17 父链候选的部署边界

仅这两版，原厂签名 bmic 及 DSP 保持不变。`loader_download.py` 沿用上面的
`--from-controller-group`、`--predecessor-readback`。prepare 只在本地制包，
apply install 或 apply restore 会擦写方格 0x2d000 至 0x155000（不含），
加 --boot-out 则在同会话核验后正常复位。G1 的前驱为 CDC1，G0 的前驱为 G1。
只接受真实整区读回和回执。短应用之后保留 67040 B，现场末扇区和全区均须
匹配，写后整区复核。回退时按反序恢复上一份前像，不能跳步。

从根目录运行 `python3 -B tools/ws63_audio/hi3372_peer/deploy_309.py verify`
核对唯一 309 构建、FWPKG 和 CDC1 回执，打印冻结字段。需要本机 artifacts。
同入口 preimage 只经 AP1 读应用区。install 在 G1 空闲凭据之后串口写入并
复位 309，检查单端公告停止、移除、无连接及整区读回。reuse 只在 G1 清退、
G0 空闲后核对同一应用区，不写、不复位。check-g1、check-g0 只读检查。
范围为 [0x230000,0x3c6000)。任何缺证停在相应检查处。命令只适用于
冻结身份和现场目录，不能用于重放旧轮。部署不产生配对或音频通过证据。

离线复核从仓库根设置 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`
并运行 `python3 -B -m unittest test_loader_download test_loader_protection test_deploy_309`。
后者需要原始 T UART 和候选目录，含模拟串口、AP1 和受控失败。

#### 对照窗口和结果

`python3 -B tools/ws63_audio/hi3372_peer/mode_observe.py STAGE TRIAL`
按上述两版 G 的真实 ELF 检查 5 个记录与两个镜像见证。TRIAL 为仓库内
artifacts/ws63-audio/hi3372-protection-integrity-20261217 或
hi3372-protection-combined-20261217 的完整路径。完整性在先，各一次。

- check 离线检查摘要、地址及 Tcl，不访问 USB。需两份 SDK 产物、readelf 和 tclsh。
- idle 在安装后的 G 首启已结束扫描后停读并恢复，保留原镜像比对。随后才安装或复核 T。
- prepare 在 T、G 静止后登记本次计划及入口。另启已记录的 E310 被动接收器。
- window 仅在本轮双通道已就绪时允许复位 T，等待本轮公告确认后发送一次 G PMU 复位。
  记录 T 原始 UART 与 G 串口，保持 30 秒。脚本不写 Flash、不发送应用命令。
- retired 停读已退出的 G，释放后核实运行，失败回合也保留原始资料。ack 要求
  两端和接收器均安全退出，单独登记。失败不会自动重试或视作已通过。

模拟验证运行 `python3 -B -m unittest test_mode_observe`。Tcl 模型、
原始串口合成记录和时钟夹具不替代硬件。实际板上终端为正式 CM 断开，
未授权的媒体门控需证实已取消和释放。

G1 在 E310 触发前已连接，原窗口保留 FAIL。按提交时的工具回放原始证据
可从仓库根目录使用以下命令，只读本机归档与真实镜像，不访问设备。

```sh
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -c \
 'import json, mode_observe as m; print(json.dumps(m.failed_integrity_exit(),indent=2))'
```

这个检查仅核实指定的 143 份文件、仪器配置恢复、T 端任务与父链清退、
G 端脱离和两端的保护读数。不写正常 ack，不把失败改成成功。仅本批未执行的
G0 可以引用这份退出证据。G0 计划与命令位于
`artifacts/ws63-audio/hi3372-protection-setup-20261217/continuation/`，
被动采集申请改在方格启动后 2.4 秒，仍要求此时 309 尚未连接。

#### G0 退出后的单轮加密媒体

仅适用于 `artifacts/ws63-audio/hi3372-media-stages-20261217` 中的 2f3b9be0
计划。根目录设置 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。
依赖同批原始 ELF、已签名镜像、G0 回读、P2、原探针、OpenOCD 和 E310。
`python3 -B tools/ws63_audio/hi3372_peer/media_observe.py check TRIAL` 离线
核对 ELF、46 个对象、Tcl 与计划。TRIAL 为上述完整路径。

- deploy_309.py media-preimage 在 CPU 运行时只读 AP1。方格安装仅允许原 G0
  到该媒体配对，保留 1680 字节尾部。media_observe.py idle 短暂停读 G 端并恢复。
- deploy_309.py media-install 复位并写 309 应用区，观察独立公告退场和完整回读。
  media-check 只读证据。镜像、命令和读回均须匹配。
- E310 就绪后 media_observe.py window 先等公告，observe_309.py 的
  --label-status-parent-window 入口复位 T 并记录原始 UART。G 从实时报文确认
  公告后仅复位一次。双路被动采集由真实连接回执加 450 ms 触发。
- 两端与 IQ 进程结束后 media_observe.py retired 校验退场，短暂停读 G 并恢复。
  decode 只读原始记录，输出 JSON。缺证留存，不能从程序返回 0 单独判断交付。
- 复现时核对该阶段 Git 版本和 `hi3372-media-stages-setup-20261217` 的命令与
  哈希，已用观察目录不可重启。历史父链档使用 1291cef0e。主机测试入口
  `python3 -B -m unittest test_media_observe test_loader_media_stages test_deploy_309`。

### MEDIA_STAGES 故障隔离复读

从仓库根目录使用 Python 3.10+。依赖 `media_observe.py` 的封存资料、
两个原始应用和 `artifacts/ws63-audio/hi3372-media-stages-20261217/`。
`check` 只查原始记录、末笔归还、故障所有者与两端退场。测试仅启动本地
tclsh 模拟探针，不触碰设备。缺少原始试验目录时跳过依赖它的用例。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/media_stages_exit.py" check
python3 -B "$p/test_media_stages_exit.py"
```

仅限该轮故障退出后仍处于原启动、没有新工作且探针空闲的方格板。
原 MEDIA_STAGES 的 `reread` 已用完。历史操作独占 HSLink，调用已固定的
OpenOCD 和配置，短停主核，核对两份 72 B 代码标识和 46 个指定状态对象后
恢复运行。地址及顺序来自原观察脚本。无 PMU 启动、复位、烧录、UART 命令、
WS63 操作或 IQ 窗口。每次读取先对比，差异立即结束并尝试恢复。
输出只允许新建同级 `hi3372-media-stages-isolation-20261217/`。即使失败也保留，
不得重试。出现故障先确认主核已经运行。

`python3 -B "$p/media_stages_exit.py" verify` 仅离线核对二次板读、原始回执和
独立探针日志。成功只说明两次观测点一致。原始严格失败、正常释放未完成、
禁止同启动复用三项保持不变。

### 原厂协商的 AC2 读点

`ac2_evidence.py` 只在独立 AC2 方案中使用。复用 ccm_selector 的 G 成员、
T 的 v2 及逐笔解析，输入为同一事务已验的 UART、配对回执、归属和有效读点。
要求真实 1c07、默认管理能力、配对鉴权、AC2/HA2 和全保护。
完整有效的双读和逐笔匹配才给肯定结果。未归属的零值没有 AES 通过含义。
G 没有报告 KDF，独立 MIC 和硬件实际选择的描述符须另验。
不改变 AC1 判据，无设备、构建或采样操作。Python 3 从仓库根运行模拟用例。

```sh
p=tools/ws63_audio/hi3372_peer
PYTHONPATH=tools/ws63_audio:$p python3 -B "$p/test_ac2_evidence.py" -v
```

### 2026-12-17 复用方格固件的 AC2/HA2 全保护窗口

旧 MEDIA_STAGES 已封存。`media_stages_exit.py verify` 和 `media_observe.py decode`
保留离线核查，旧 reread 已用完，禁止再次操作旧目录。此前的 AC1 结果原样保留。
本轮依赖相同 HSLink、P2、309 AP1、下载串口、Python 3、tclsh、OpenOCD 和
E310 双路接收环境。只在仓库根目录使用，`p=tools/ws63_audio/hi3372_peer`，
`export PYTHONPATH=tools/ws63_audio:$p`，`t=$PWD/artifacts/ws63-audio/hi3372-media-ac2-20261217`。

* 离线执行 `python3 -B -m unittest test_media_ac2 test_media_observe test_deploy_309`。
  仅在从未使用的新窗口上由 `python3 -B -c 'import media_observe as o;print(o.stock.freeze(o))'`
  校验旧退场、两个整区备份、候选及其构建信息，生成 plan 和固定范围 Tcl；
  本地仪器入口只在受限产物目录复用，不在 Git 中保存登录材料。
* 先查占用和 E310 启动标识。用 `python3 -B "$p/deploy_309.py" ac2-preimage`
  只读 309。随后 `python3 -B "$p/media_observe.py" isolate "$t"` 通过 PMU 新启动方格，
  保持 309 无会话，再执行同入口 `idle "$t"` 暂停读取确定的代码标记与空闲记录并恢复。
  方格沿用已整区核验过的程序，无新烧录回执。仅在上述均通过后执行
  `deploy_309.py ac2-install`，使用 nRESET 和下载串口烧录 309 应用区
  [0x230000,0x3c7000)，随后 AP1 整区回读。`ac2-check` 仅读取证据。
* setup 目录的 `observe.sh` 核对 armed.sha256，先启动被动接收，再调
  `media_observe.py window` 和 `observe_309.py`，有实际复位，单次且不重试。
  两端和仪器全部退出后才以 `media_observe.py retired "$t"` 暂停取证并恢复。
  `media_observe.py decode "$t"` 离线输出 JSON，首个未通过条件保留原值。
  独立报告真实协商、应用回调、清退与 RF。仪器读回和固件校验成功均不能代替交付。

### AC2 故障退场复核

复用上面的 Python、tclsh、OpenOCD 和已封存 AC2 目录。在仓库根目录运行
`p=tools/ws63_audio/hi3372_peer` 和 `export PYTHONPATH=tools/ws63_audio:$p`。
`python3 -B -m unittest test_media_stages_exit test_media_observe test_media_ac2`
调用本地模拟和已存证据，不接触设备。无 --ac2 时仍复查 MEDIA_STAGES。

- `python3 -B "$p/media_stages_exit.py" check --ac2` 离线复查原始清单、
  同成员末笔冲突、取消、309 归还和原始隔离条件，输出 JSON。
- 52fd148a3 中的 `reread --ac2` 已执行且关闭。曾独占固定 HSLink，暂停主核、
  读取 46 项和两个代码标识并恢复。结果保存在本地
  `artifacts/ws63-audio/hi3372-media-ac2-isolation-20261217/`。
  禁止重复、切换地址或移动已有输出后重试。无复位、擦写或 UART 操作。
- `python3 -B "$p/media_stages_exit.py" verify --ac2` 离线核对 56 个封存文件、
  原件和实读回执。两套命令行入口均只接受 check 或 verify。快照相符时
  仍须看到 quarantine=true、normal_release=false 和 same_boot_reuse=false。

### 复读历史方格 G 成员路径和角色

从仓库根执行，Python 3 与原签名 SDK、七份 20261213 原始记录为输入。
无需硬件，不触发烧录、复位或新采样。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/iob_control_evidence.py" --member-routes
python3 -B -m unittest test_iob_control_evidence test_live_map
```

JSON 中 route_line 与 sed_line 是每份 normal-restart.log 从 1 开始计的
原始 DRW 行号。使用 48、56 或 80 字读取的原有归属证明。先校验签名镜像、
脚本身份、两次所有者、成员、时钟和原读数，再分开取成员路径与子 SED 角色。
保留不一致值、非原子性及旧结论。不能用于判定 CCM 引擎的实际方向或单包成功。

### 受保护的 309 T 原生接收边界

在 AC2 的 `build_audio.py` 命令末尾追加 `--vendor-rx-guard` 并使用新目录。
仅构建，默认关闭。两侧读点共用 RX_EDGE 的 11 个物理槽。原生解析前后只读
当前 T 成员的事件、TX 链头值、SED+164 低五位及 env+264/+265 的非零标记。
flags 第 7 位表示有效，6/5 依次为 +265/+264。无效点的三个原始值均为零。
使用 Python 3.11 在本目录离线检查退场 UART，不连设备、不复位、不烧录。

```sh
python3 -B -m unittest test_rx_edge test_map_replay
python3 -B -c 'import json,sys,rx_edge;print(json.dumps(rx_edge.guard_fields(sys.stdin.buffer.read())))' < "$uart"
```

输出仅解释同一 RX_EDGE 作用域的保留槽。全窗连续性仍用 `replay_window` 校验。
跨事件、缺侧及没有带载机会分别保留。单次寄存器差异不能认定 MIC 错误或实际发射。

### 2026-12-17 GUARD 窗口

前述 MEDIA_STAGES 和 AC2 只读回放，原下装命令关闭。本轮沿用上节依赖，
`t=$PWD/artifacts/ws63-audio/hi3372-media-guard-20261217`，
`setup=$PWD/artifacts/ws63-audio/hi3372-media-guard-setup-20261217`。
`media_ac2.freeze` 只接一个新窗口，保留已封存的 AC2 plan 和操作器身份。
`deploy_309.py ac2-check` 校验既有 AC2 回执，不打开探针。下列步骤按顺序
执行一次。首次缺证或失败即停止，已存在的目录禁止复用。

1. `python3 -B "$p/media_observe.py" check "$t"` 离线核候选、成员和 46 项白名单。
   受控仪器登录只用于原厂启动的只读预检和这一次采集，不携带在源码中。
2. 在设备空闲和 51 项 `armed.sha256` 核实后执行
   `python3 -B "$p/deploy_309.py" guard-preimage`，只读 309 整区。
   `python3 -B "$p/media_observe.py" isolate "$t"` 用原厂 PMU 重启方格。
   同入口 `idle "$t"` 短暂停核取启动快照后恢复。不重写方格。
3. `python3 -B "$p/deploy_309.py" guard-install` 对 309 执行 nRESET、应用区
   烧写和独立 AP1 回读。`guard-check` 仅比对证据。
4. `bash "$setup/observe.sh"` 执行两端复位、协议和一次 E310 被动采样。
   全部退出后才允许 `python3 -B "$p/media_observe.py" retired "$t"` 暂停读取
   方格白名单对象并恢复，`decode "$t"` 离线核验，原未通过的检查保留。
   用上文 `guard_fields` 分析同一启动的 309 UART，有效零和缺测分列。

GUARD 已执行并封存。上述窗口说明用于追溯，禁止重新执行。
现在仅作离线复核，用同样的 `PYTHONPATH` 和 t。无需板卡或仪器。
`decode` 的退出码 1 是保留的媒体失败。最后一个命令验证部署和现场记录。

```sh
python3 -B "$p/deploy_309.py" guard-check
python3 -B "$p/media_observe.py" decode "$t"
python3 -B "$p/media_stages_exit.py" verify --guard
```

### RECEIPT 单次保护窗口

`media_ac2.py` 继续复用 GUARD 启动流程，上一轮只读。依赖同一工作区的
三个已归档窗口、双份 309 原始镜像、原厂方格固件、现有 OpenOCD 和 E310。
从仓库根目录只读验证镜像、范围、隔离回执和原启动脚本可用

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=$PWD/tools/ws63_audio:$PWD/$p
(cd "$p" && python3 -B -m unittest test_media_stages_exit test_media_ac2 test_media_observe test_rx_edge test_deploy_309)
python3 -B "$p/deploy_309.py" guard-check
```

执行时 `deploy_309.py receipt-preimage` 只读 AP1，`media_observe.py isolate`
重启指定方格，`idle` 核验新启动。仅 `receipt-install` 复位并烧录 309 应用区、
启动后再次整区读取。启动公开算例、清退证据或任何身份失败均禁止运行
`observe.sh`。该脚本会复位两板，按封存方案进行一次正常协议交互和一次
双路被动采样。`retired` 读取离线核对用的退场快照。以上有状态操作不可重放。
已存在回读后可用 `python3 -B "$p/deploy_309.py" receipt-check` 离线重验。
原始文件在 `artifacts/ws63-audio/hi3372-media-receipt-20261217`，核对范围
与时序参见对应的 `plan.json` 和 `hi3372-media-receipt-setup-20261217/armed.sha256`。

#### 退场后同包比较

`retired_compare.py` 使用 `coupler_ft1_receipt.py` 的原始 IQ 选择器和
`tx_retire_track.py`，依赖同一 Python 环境的 NumPy、pyserial 和系统 fuser。
默认只读。下列命令接收已封存的原始窗口 SHA256SUMS 的独立哈希。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=$PWD/tools/ws63_audio:$PWD/$p
python3 -B -m unittest test_retired_compare
python3 -B "$p/retired_compare.py" "$SEAL"
```

仅本次授权的在场操作者可在原启动内、双端退场后，改用同一命令追加
`--compare-once`。会向固定 309 串口发送一条比较命令，不复位、不写 Flash。
工具只在本机内存里准备参数和读取回显，不得另开串口日志或记录参数。
先保存一次性标记，再记录非敏感返回值，输出目录为
`artifacts/ws63-audio/hi3372-media-receipt-result-20261217/`。
发生错误不得重发。未唯一识别正文时标签结论为未知。即使发送侧全帧一致，
也不推定 G 的接收、校验或正式交付结果。

#### 恒定图上区分策略名和排程

本轮原始选择器因两个完整策略解失败。保留该结论，另用
`python3 -B tools/ws63_audio/hi3372_peer/constant_map_witness.py`
在同一封存窗口复核。只接受从事件零开始的唯一版本，要求每种图形的
follow 和 hold 在整轮所有收发槽完全相等，包括没有 RF 观测的位置。
不同图形仍参与竞争。全部原始解须正好两个，逐行完全相同且只差策略名。
每个目录都独立运行原选择器的方向、控制、留一和丢采样模型。只选原首个
双通道共同样本，另要求同一事件在前四个 TXPD 中有唯一稳定读回记录。
该检查不能区分变图时的行为。默认离线重放只读，不向板卡发送任何输入。
仅本轮在场使用的 `--compare-once` 与原工具共用同一个一次性标记。
密文正文无唯一匹配时，不把整帧不一致当作标签失败。

#### RECEIPT 窗口已关闭

实际比较次数已用完，禁止再次提交。以下命令只需 Python 3 和封存的媒体、
退出两组证据，不连板，不复位、不烧写。check 查询原始失效分支，
verify 还核对独立复读、代码标识和退出清单。输出的 snapshot_verified
只表示故障隔离复核完整。正常 RELEASE 和媒体判据仍失败。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=$PWD/tools/ws63_audio:$PWD/$p
python3 -B "$p/media_stages_exit.py" verify --receipt
python3 -B -m unittest test_media_stages_exit test_retired_compare test_constant_map_witness
```

#### 309 的 320 B 公开向量单板窗口

deploy_309_public.py 复用 deploy_309 的设备映射、前驱核对、独占锁和首启监听。
依赖 Python 3、项目串口库、原先的 AP1 OpenOCD 和固定 hisiflash。
在仓库根目录设置 p=tools/ws63_audio/hi3372_peer。以下核查不操作设备。

```sh
export PYTHONPATH=$PWD/tools/ws63_audio:$PWD/$p
python3 -B -m unittest test_deploy_309_public
python3 -B "$p/deploy_309_public.py" identity
python3 -B "$p/deploy_309_public.py" plan
```

固定输入是 build-fangge-media-309-public-long-20261228 及 RECEIPT 的旧整区和故障
隔离证据。plan 的原始输出只保存一次到 artifacts/ws63-audio/hi3372-public-long-309-20261228/plan.json。
参数 preimage 读取 23121309 的 AP1 应用区，核对旧整区。install 只允许一次，
会拉 nRESET 并通过固定串口写入应用，监听 30 秒，未连父链且已停止公告后
再整区读回。公开自检明确失败且已清零、在控制初始化前返回时允许留存读回，
仍判失败。无响应、意外连接或异常启动禁止继续。窗口结束后只用 check 离线复核。
输出目录内保留 preimage309、flash309、boot309、readback309。方格及 E310
无操作。该窗口不包含音频互通、实包 MIC 和原厂算法行为验收。

#### RX_LABEL 原生接收字段

`rx_edge.replay_window(uart,plan)` 从所选启动的 UART 及同一次配置读取
vendor_rx_label_version=1，返回 rx_labels。无新字段的历史窗口仍按原版解析。
需要 Python 3，在仓库根按前文设置 PYTHONPATH 后运行
`python3 -B -m unittest test_rx_edge`。仅读内存，不烧写或复位。
RX_LABEL 紧跟 RX_CUSTODY，在原 RX_GUARD 读点观察释放前的三个控制半字。
另列最先出现的两个拒收类别，各至多一项。空控制、不可用、两读不一致及
标签不等均保留各自状态。不能据此决定进入回调或推断完整性失败。

### 2026-12-28 · 只运行一次的 RX_LABEL

使用原 RECEIPT 的设备、系统 Python、OpenOCD、被动 IIO 采集和隔离读点。
在仓库根设置 `export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。
`p=tools/ws63_audio/hi3372_peer`，`a=artifacts/ws63-audio`，
`t=$a/hi3372-rx-label-20261228`，`s=$a/hi3372-rx-label-setup-20261228`。

* `python3 -B "$p/deploy_309_public.py" check` 重放已封存的 23 项自检资料。
  原版实装程序保留于 920bd1237。该实装与旧媒体窗口均禁止再次启动。
* `python3 -B -c 'import media_observe as o; print(o.stock.freeze(o))'`
  一次性生成计划、Tcl 和两个操作文件。仅写主机文件，不启动设备。
  先用 `python3 -B "$p/media_observe.py" check "$t"` 重放计划，再核实占用。
* `python3 -B "$s/receiver-once.py" "$t" --operator-login --inventory-only`
  经原管理入口只读核实当前仪器、启动和双通道。所有阶段均须检查退出和原始回执。
  `deploy_309.py rx-label-preimage` 仅 AP1 读取 309 全应用范围，
  `media_observe.py isolate "$t"` 对旧故障隔离的方格做一次独立芯片重启，
  `media_observe.py idle "$t"` 短暂停核读固定记录后恢复。确认静止后，
  `deploy_309.py rx-label-install` 烧录 309、复位、监听孤板公开向量并做 AP1 整区回读，
  `deploy_309.py rx-label-check` 离线核对回读及镜像。不改方格 Flash。
* 复核两端和仪器空闲、冻结 `$s/armed.sha256` 及只读工具副本后，
  `bash "$s/observe.sh"` 会复位两板并触发一次正常通信和一次被动采样。
  `media_observe.py retired "$t"` 仅在 T 静止证据完整后做受限退场读取，
  `media_observe.py decode "$t"` 离线关联。故障态不可复用，不在缺失读点时自动重跑。
  TX、RX、公开向量与正式应用分别判断。保留原始文件，不发送比较命令。

### 方格 G 的成员事件与起流短窗

`--member-events` 仅追加到已鉴权的 `--ccm-selector` 单成员媒体配置。
使用同一原厂派发器，保留 0x61、0x62 入站的公开字段和 8 个空闲采样槽。
不注册新处理者，不在回调打印。二者均在退场后解析。实际命令及 SDK
输入在 `artifacts/ws63-audio/hi3372-member-events-sdk-20261228/controlled.sh`。
可在仓库根用以下方式重建。输出必须指定新目录。脚本使用 Git、Bash、
Python 3 和同级 Hi3372 headset SDK，临时树置于系统临时目录。不会接触设备。

```bash
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
CC=clang bash "$p/check_peer_control.sh" "$a/member-events-local-check"
d=$(mktemp -d)
git archive cfcb22153ade1b67e92abbd4ae4aa975db946c0d -- "$p" src/application/ws63/ws63_audio | tar -xf - -C "$d"
for i in peer_member_events.h peer_services.c peer_iso_group.c peer_install_check.h build.py; do
    cp "$p/$i" "$d/$p/$i"
done
python3 "$d/$p/build.py" ../hi3372/headset "$a/member-events-local-sdk" \
  --native-label-control --target-309-address 026300000309 --stock-acb-offset \
  --stock-acb-offset-phase-control --stock-peer-schedule-control --stock-peer-gfsk-2m \
  --host-sdu --peer-control --native-media --rx-lead --tx-dispatch --retire-host-drop \
  --check-group-install --member-clock --member-remote-features --member-history \
  --member-queue --member-auth --ccm-selector --member-events -j8
```

新镜像受同一 296 扇区应用窗口约束。单独构建不会安排实板测试。

`stock-native-media-member-events-309` 只允许上轮 MEDIA_STAGES 的完整 P2
回执作为前像。在仓库根执行以下离线准备，输出安装包、回退包、整区
预期值和扇区清单。依赖 Python 及同级 SDK 原厂打包器。prepare 不操作
串口。apply 会占用方格 P2 并擦写 ACPU，附带 boot-out 时还会复位。
不能把准备成功视为实装或允许复用活动资源。

```bash
a=artifacts/ws63-audio
python3 tools/ws63_audio/hi3372_peer/loader_download.py \
  "$a/hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin" \
  "$a/hi3372-member-events-sdk-20261228/controlled/application_signed.bin" \
  --from-controller-group "$a/hi3372-media-boundary-sdk-20261217/locked/application_signed.bin" \
  prepare ../hi3372/headset "$a/member-events-pack-check" \
  --predecessor-readback "$a/hi3372-media-stages-20261217/flash3372/after.bin"
```

### 同一受保护成员的交叉核验

`member_events.py` 用已完成的 0x61、0x62 事件、同成员旧回执、双向
0x280d 和首个 A4 验证控制字段。 `early_owner.py` 用 EO01 与已归属的
history、lead 和发送位图复核空帧转带载的本地计数。按事件归属要求两读
相同、所有者相同、计数闭合及相邻事件，歧义保留。两者仅读文件。
在仓库根把目录加入 Python 模块搜索路径即可运行，测试夹具需要保留原始
RX_LABEL 抓取。新增补充记录合成测试独立于板端记录。

```bash
export PYTHONPATH=tools/ws63_audio/hi3372_peer:tools/ws63_audio
python3 -B -m unittest test_member_events test_early_owner
```

`member_window.py freeze` 在新的命名窗口生成绑定原固件、Tcl、设备、
恢复包、原始运行证据和命令的清单。需要 Python、Bash、readelf、Tcl、
OpenOCD 和保留的封存资料。只允许固定的一轮。历史目录禁止重开。
`member_window.py readback` 在 309 正常运行时通过 AP1 整区读取。
生成的 g-install.sh 使用 HSLink 复位方格及 P2 原厂安装，烧写并回读应用。
旧 `media_observe.py idle` 拒绝先读回 T 的顺序，已在接触探针前中止。
`member_idle.py` 默认离线验证冻结清单、原失败及本次两板回执。仅在首次
启动退场后使用 `member_idle.py --snapshot`，沿用原 48 项读取并释放主核，
不得重复。核对应用区用 result.json 中的现场摘要，旧 snapshot 返回摘要中
的 FULL 常量属于前一版。`media_observe.py retired` 要求完整观察期结束和
T 退出证据，也会短暂停核和释放。`member_window.py ready`
离线验证现场回执。`observe.sh` 复位两板并调用一次 E310 双路被动接收。
`media_observe.py check` 和 `decode` 离线输出原始证据及错误。旧 RX_LABEL
仅保留封存读回、校验及离线重放，旧烧写命令见当次快照。

**MEMBER_EVENTS 故障退出。** 从仓库根目录用 Python 3.11 以上离线执行
`python3 -I -B tools/ws63_audio/hi3372_peer/member_exit.py check --review-sha256 "$mark"`。
mark 是 `hi3372-member-exit-review-20261228/SHA256SUMS` 自身的已审定 SHA256，
见互通记录。默认 layout 只查表，check 另核本次部署、退场原件和故障账。
仅独立审核后可把动作换为 reread 一次，依赖已锁定的 HSLink、OpenOCD、
轮次和现场所有权。会短暂停方格主核并释放，读两段代码身份与 48 份
原记录，遇差异停止。不刷写、不复位、不触发通信。输出固定在
`artifacts/ws63-audio/hi3372-member-events-isolation-20261228/`，封存后只用
verify 离线复查。相同快照不代表正常 RELEASE，不再复用故障启动。
`python3 -B -m unittest test_member_exit` 从本工具目录运行，仅用离线输入。

### AC2 验算器的公开输入复核

在仓库根执行 `python3 -B tools/ws63_audio/hi3372_peer/rf_public_vector.py`。
需要 Python 3 和 cryptography。只读两个受版本管理的 C 头中的公开样例，
按 ROM 的八次半字存储顺序重建导入结果，独立检验附录短帧、自制 320 B
向量及正文和整帧摘要。任何不一致以非零退出。无设备、外部输入或文件输出。
实板还需核对 RF_IMPORT_KAT、RF_MEDIA_KAT，及退休时的 RF_CHECK_TIME。
旧版只能提供超时合计，不能推断某张票的时长。

### 309 公开输入检查与独立安装

`ac2_install.py` 沿用本机 OpenOCD、串口下载器、Python 3 及本目录依赖。
identity、plan、check 离线，不获取设备。只接受 AC2_ORDER、上次封存的
MEMBER_EVENTS 隔离记录及固定应用区。首次部署须在对应工具提交下运行。
从仓库根执行 `python3 -B -m unittest test_ac2_install` 时设置
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`。这些测试只模拟设备。

```sh
F=tools/ws63_audio/hi3372_peer
A=artifacts/ws63-audio
S=$A/hi3372-ac2-order-setup-20261228
D=$A/hi3372-ac2-order-install-20261228
python3 -I -B "$F/ac2_install.py" identity
python3 -I -B "$F/ac2_install.py" plan
```

只在首次窗口将审过的 plan 标准输出原样保留在 S/install-plan.json 和
D/plan.json。preimage 只读 309 AP1，前后必须 running。核实后 install
才进行一次 nRESET 和 309 串口应用更新，采集 30 秒无指令的独立启动，
检查广播停止及移除，最后再通过 AP1 核对整个应用区。不得重放。
保持方格静止。check 输出单独存为 S/install-check.json，后续只读
`media_receipt` 核对该回执和 19 项原件。无媒体、RF 或对端验收。

### AC2_ORDER v7 联合观察

使用上节的 Python 路径，依赖同版工具、已封存的安装回执和 MEMBER_EVENTS
隔离记录。离线可运行 `python3 -B -m unittest test_ac2_window test_ac2_install`。
`ac2_window.py freeze` 只在未占用的固定目录创建一次计划、Tcl、观察脚本和
armed.sha256；`ready` 只读检查固件、记录和脚本。两者均不连接设备。

现场由主操作者依次核对设备空闲、计划与清单，执行已绑定的接收机清点、
`media_observe.py isolate` 原厂冷启动、`idle` 只读见证、`ready` 和一次
setup/observe.sh。脚本会复位两端、正常建链并被动采样，不刷写固件。
结束后只做一次 `retired` 读取，离线 `decode` 分开保留退出码及原始 JSON。
后四个 media_observe.py 子命令均取同一固定 trial 目录。
`hi3372-ac2-order-20261228` 保存设备原件，`-setup-` 和 `-result-` 目录
分别保存准备记录和解码。失败不重入。不得复用之前窗口的计划或设备状态。

从仓库根按上述 PYTHONPATH，设置 OPENBLAS_NUM_THREADS=1。
`python3 -B tools/ws63_audio/coupler_ft1_order.py` 仅读取封存的 v7 原件，
默认输出严格的首位置判据，缺证返回 1。加 `--counts` 只输出主格
CRC 视图、轨限和位置统计，成功退出只表示统计完成。两种用法均不
访问板子或仪器，不生成对比请求。NumPy 与早期双路脚本共用。

### bmic 安装输入的离线核对

仓库根目录、Python 3、配套 Hi3372 SDK BiSheng llvm-objdump，
依赖已封存的 IOB setter、SELECT、MEMBER_EVENTS、309 ROM、AC2_ORDER
实装回读以及公开 DTS 表示报告。仅读程序字节、普通状态和固定位置标签，
不连接设备、不更改设置。默认在标准输出给出位置和核对范围。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B tools/ws63_audio/hi3372_peer/bmic_input.py
python3 -B -m unittest test_bmic_input test_audit_iob_install test_ccm_selector_g test_ccm_selector_follower
```

### AC2_ORDER 故障隔离复核

仓库根运行 `python3 -I -B tools/ws63_audio/hi3372_peer/ac2_order_exit.py check` 重算原 UART、AP0 和读回清单。
`layout` 列出同一组公开对象。`verify --review-sha256 "$mark"` 离线核对第二时点及两份封存表，
mark 取自互通记录。依赖原始 trial、setup、install、raw-decode 和独立审查清单，Python 3.10 以上。
`reread --require-cold-stability --review-sha256 "$mark"` 仅用于已断链且冷启动前缺第二时点的指定板，
会短暂停核读取并恢复运行，不写 Flash、不复位，输出到 artifacts/ws63-audio/hi3372-ac2-order-isolation-20261228。
本次机会已使用，不得重复。两时点相同只允许继续评估冷隔离，不能报告正常 RELEASE。
原始工具身份随实验冻结，复核历史结果请用本节所在提交的工具及同一证据目录。

### BMIC_INPUT 固定 309 部署（v8 历史步骤，现仅离线）

依赖仓库根、Python 3、原 AC2_ORDER 部署与隔离证据、固定 OpenOCD 与 hisiflash。
`python3 -I -B tools/ws63_audio/hi3372_peer/bmic_install.py plan` 离线检查身份。
先将输出逐字节绑定到同名 setup 的 install-plan.json 和 install 的 plan.json。
`preimage` 只在 23121309 运行中读取旧应用。仅当旧图完全匹配且设备空闲才可
执行一次 `install`，它会拉 nRESET、通过原下载串口写指定应用、监听 30 秒冷启动、
复核独立运行状态及回读旧应用全区。禁止重试。设备操作时保留完整 stdout 和 stderr。
`check` 离线重建 19 项回执，不接触设备。旧尾页仅比对，不扩写。输出在
artifacts/ws63-audio/hi3372-bmic-input-{setup,install}-20261228。
这些命令不启动方格或 IQ，不接受任意镜像、串口、板号或地址。

### BMIC_INPUT 双端观察（v8 已关闭）

下列步骤仅描述原提交。当前版本的硬件入口只接受文末所列的 timing v9；
旧窗口使用原记录及离线命令，保留 v8 的失败和独立核验结果。

复用现有 media_observe.py、observe_309.py、方格 F35E… HSLink 和 309，
依赖 Python 3、Bash、tclsh、readelf、两板原实装及退场回执。仅限仓库根、
一次固定方向。设置 p=tools/ws63_audio/hi3372_peer 及
t=$PWD/artifacts/ws63-audio/hi3372-bmic-input-20261228。按先后顺序执行，
每步先核对上一回执。硬件步骤不烧录、不发串口命令、不访问 E310。

* `python3 -B "$p/bmic_window.py" freeze` 只生成一次 Tcl、计划与清单，无设备访问。
* `python3 -B "$p/media_observe.py" isolate "$t"` 复位方格并监听 30 秒，随后
  同入口 `idle` 仅短暂停核、核对空闲和应用身份、恢复运行。
* `bash "$p/bmic_observe.sh"` 只在两边已就绪后各重启一次，记录实时握手和 30 秒双端窗口。
  不重启失败窗口。确认两端退出后，同入口 `retired` 读取方格原固定范围。原始文件留在 t。
* 同入口 `check` 和 `decode` 只做离线证据检查。不能按进程退出码判断媒体通过。
  历史 v7 按本轮 setup/install-release 中原始操作文件核对，旧观察与读取入口已关闭。

### BMIC_INPUT 退场复核

`python3 -I -B tools/ws63_audio/hi3372_peer/bmic_exit.py check` 仅检查已归档
原观察失败、双端结束和 309 正常 stage 98。相同命令的 `verify` 复核方格退场
快照，不访问设备。输入是上述固定窗口目录，输出为 JSON。唯一 `snapshot`
已执行，它仅在原读点从未启动时短暂停核读取同一公开集合并恢复，
无复位、无写 Flash、无第二次媒体或 RF。保留原观察器的 FAIL。

### 原厂双向正式交付证据

从仓库根目录运行，使用 Python 3.11 或更高版本及现有媒体分析依赖。
`duplex_events.py` 只读 BMIC_INPUT 的已封存 setup、原始单轮窗口、
签名映射和退休证明。它不依赖中间分析 JSON，无串口、调试器、采样或烧录操作。

```sh
p=tools/ws63_audio/hi3372_peer
python3 -I -B "$p/duplex_events.py"
python3 -I -B "$p/duplex_events.py" --events
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest test_duplex_events
```

默认输出 JSON，第二条输出逐事件 CSV。输出失败退出表示归档、身份或链路
对账条件不满足。退出 0 仅表示成功解析，工程结果仍须读 overall。
只有 t_observed_ramp 来自 T 确实保留的回调样本，g_index_if_fixed_offset
是条件投影。g_psn 从 G 实收位图和 DLI 序号取得，空白不能解释为无线从未发射。
t_retire_phase_ticks 相对本地实际归还事件，单位 125 µs。原始状态和调整时钟
不能确定实际 TX 时间。保持原观察器的 FAIL，不输出受保护内容。

### 309 首次在途时钟及回调位图

仅限方格 G、309 T 的固定加密 BMIC_INPUT 三秒源。复用上轮 SDK 的 Python 环境，
在仓库根 `python3 -B -` 运行以下代码。只构建，操作时检查同名输出尚不存在。
不访问板卡、射频或串口。既有部署器仍固定旧镜像，禁止直接用于新候选。

```python
import json, pathlib, subprocess
base = pathlib.Path("artifacts/ws63-audio")
name = "build-fangge-media-309-bmic-input-20261228"
argv = json.loads((base / "hi3372-bmic-input-host-20261228" / (name+".argv.json")).read_bytes())
assert argv[1:3] == ["tools/ws63_audio/build_audio.py", name]
argv[2] = "build-fangge-media-309-bmic-timing-20261228"
argv.append("--vendor-flush-first")
subprocess.run(argv, check=True)
```

构建器核对 QUERY_RX_MAP、TX_FLUSH_FIRST_SCOPE 与 BLOCK，清单另记版本。
原 TX_RETIRE 的 12 词逐项保留。只有原退场证据完整才按相同行偏移核对新数据。
每 32 笔一块，每笔 4 位十六进制。最高位为有效，次高位为首次观察相差 0 或 1 事件。
低 14 位减 8192 得调整后时钟相对本笔 deadline 的有符号 tick 数。
无效值 0 至 4 分别表示没有样本、身份或基准不符、事件越界、时差越界、原记录无效。
从未命中首样、原记录不完整及缺失日志均不得按首事件已检查处理。

`bmic_install.py` 的旧配置现只允许离线 plan/check，check 必须逐字节重放旧回读。
为 v8 重放，冻结 2c905d304 的原观察工具，位置为本阶段 setup/input-release。
在空目录中可用 `git archive 2c905d304 -- tools/ws63_audio/hi3372_peer` 恢复该输入。
保持旧采样时间窗与原始 FAIL。部署时只允许新的 `--timing-bound` 精确构建。

```sh
p=tools/ws63_audio/hi3372_peer
python3 -I -B "$p/bmic_install.py" plan --timing-bound
python3 -I -B "$p/test_bmic_install.py"
```

plan 的逐字节相同副本必须同时为本阶段 setup/install-plan.json 与 install/plan.json。
`preimage --timing-bound` 只读 309 当前应用。仅当上轮清退成立、设备无占用、原像一致、
候选与冻结回执全部匹配时，`install --timing-bound` 会使用 nRESET、烧录一次应用、
监听 30 秒并全区回读。独立 `check --timing-bound` 不操作硬件。输出在
`artifacts/ws63-audio/hi3372-bmic-timing-bound-{setup,install}-20261228/`。
不重试，不改方格，不调用 SDR。

### 回调内容与发送退休的交叉核对

`query_rx_map.py` 与 `tx_flush_first.py` 是只读模块。输入为同一 309 实测启动
边界后的原始 UART、由 `media_observe` 解出的同轮方格记录以及 `rx_edge` 的事件
轨迹。读取 `query_rx_map.join(raw, body, mapped, classes)` 的 `unknown` 和每一级
结果。仅当回调位图、内容斜坡、G 发生器、原生接收及事件组一致时才给出完整映射。
缺失内容不会按相邻时刻填补。发送侧用
`tx_flush_first.decode_first(raw, dict(scope=scope, rows=program))`，
输入来自 `tx_retire_track.decode`。首个时钟观测按同票、同子链和同次退休绑定。
保留未观测、超范围和跨事件的区别。既不测空口发射，也不把时钟观测解释成 ACK。

在仓库根运行。需 Python 3.10+、CMake、C 编译器、主机测试源码及原始窗口证据。
测试只在临时目录编译和执行主机程序，不触发硬件。

```sh
w=tools/ws63_audio
PYTHONPATH="$w/hi3372_peer:$w" python3 -B -m unittest \
  test_query_rx_map test_tx_flush_first test_tx_retire_track test_duplex_events
```

### 309 timing 单次双端观察（v9）

依赖与 v8 相同。仅在 309 的 timing-bound 实装回执、方格签名映像、上轮
双端清退和空闲条件核对后适用。仓库根设置
`p=tools/ws63_audio/hi3372_peer`，`t=$PWD/artifacts/ws63-audio/hi3372-bmic-timing-20261228`。
冻结计划只允许一次方格 G／309 T。G 与 T 的输出写入各自子目录，
环境清单及安装回执在 `hi3372-bmic-timing-bound-setup-20261228`。

1. `python3 -B "$p/bmic_window.py" freeze` 离线生成一次性计划与 Tcl。
2. `python3 -B "$p/media_observe.py" isolate "$t"` 重启方格进入独立空闲。
   相同入口 `idle` 短暂停核查验再恢复，`bmic_window.py ready` 离线核定身份。
3. `bash "$p/bmic_observe.sh"` 复位两板各一次，30 秒观察，3 秒名义源。不烧录或采 IQ。
4. 确认观察进程退出后，`python3 -B "$p/media_observe.py" retired "$t"`
   验证 309 退场并短暂停核读取方格快照后恢复。状态 98 必须验证顺序和完整资源账。
   `check` 和 `decode` 仅离线，二者都不证明空口完整或正式交付率达到要求。

各硬件步骤仅限本次，失败保存现场，无自动重试。回放旧窗口用
`python3 -I -B "$p/bmic_exit.py" verify` 及 `python3 -I -B "$p/duplex_events.py"`。

### timing 只读复算

在上节窗口、部署与 setup 清单封存后，从仓库根执行。依赖 Python 3.10+、
readelf、原始清单与当时的操作代码。以下命令不复位、不采样或写设备，
结果只到标准输出。无 `--timing` 时仍读取 v8。默认报告为 JSON。
`--events` 输出 CSV，`--lags` 输出各本地事件间隔下不同拒收签名的配对数。

```sh
p=tools/ws63_audio/hi3372_peer
python3 -I -B "$p/duplex_events.py" --timing
python3 -I -B "$p/duplex_events.py" --timing --events
python3 -I -B "$p/duplex_events.py" --timing --lags
python3 -I -B "$p/duplex_events.py" --lags
```

`g_index_if_fixed_offset` 是相位外推。只有 `t_callback_ramp` 和 `g_psn`
对应各自实收，`g_consumed` 另计数字消费。不要把 T 清退时钟、原始状态、
G 区间增量和同一空口包混为一谈。前述一次性观察入口已使用完毕。

### 旧窗口的本地拒收间隔

`rx_spacing.py` 复用同目录的事件、地图和窗口回放。依赖 Python 3.10+、
原始 SHA256SUMS、双端计划、309 包、签名应用、构建清单、窗口回执和 UART。
不联网、不复位、不写设备，JSON 输出到标准输出。不要在已封存目录写入。
`--list` 只枚举候选名称。复现 12 月 28 日结果请用原清单，避免未来记录混入。

```sh
p=tools/ws63_audio/hi3372_peer
python3 -I -B "$p/rx_spacing.py" --list
a=artifacts/ws63-audio/hi3372-bmic-spacing-20261228
python3 -I -B "$p/rx_spacing.py" --inventory "$a/inventory.json" | cmp - "$a/analysis.json"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest test_rx_spacing test_map_replay test_rx_edge test_duplex_events
```

`pairs` 为同一启动内 i 和 i+k 两个位置均命中某掩码的次数。`preceding`
只统计仍有后续 k 个位置的前项命中。`opportunities` 为可组成的位置对数。
峰值并列单列，不跨窗口连接，不把预测中心频点当作射频实测。

可选 `--phase-check` 只用 E0…40 标记 0x8001 相位，从 E41 起分开比较。
`matched` 仅统计同一窗口和 T 预测 RF 编号下两类都出现的位置，编号加 2402 为
模型 MHz。另按最后一条本地合格记录后第三个事件起独立统计 40/41/42 间隔，
`same_revision_tail` 剔除跨父修订的配对。没有合格记录时不建立尾段。
如需复现 2026-12-28 的两种独立复算，先核对清单，在临时副本中生成输出。

```sh
s=artifacts/ws63-audio/hi3372-bmic-spacing-20261228
d=artifacts/ws63-audio/hi3372-bmic-phase-20261228
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
python3 -I -B tools/ws63_audio/hi3372_peer/rx_spacing.py --inventory "$s/inventory.json" --phase-check | cmp - "$d/revision-check.json"
python3 -I -B "$d/compare.py"
x=$(mktemp -d)
cp -a "$d/independent" "$d/control" "$x"
echo "$PWD/artifacts/ws63-audio" > "$x/independent/root.txt"
bash "$x/independent/check.sh"
for file in counts.json public-slots.json phase_strata.csv; do cmp "$x/independent/$file" "$d/independent/$file"; done
python3 -I -B "$x/control/timing.py"
python3 -I -B "$x/control/summary.py"
cmp "$x/control/summary.json" "$d/control/summary.json"
```

时间复核需要原构建源码快照、各轮清单与 UART。频格复核另读取历史 STAGES
和 RX_LABEL 的离线结果及公开成员状态。不访问设备。频点模型与条件 ADC 位置
均不授予同包身份。旧 `--inventory` 输出保持不变。

### Retained-channel control and sink checks

From the repository root, run `bash tools/ws63_audio/hi3372_peer/check_peer_control.sh "$(mktemp -d)/control"`.
Use Clang with ASan/UBSan and the sibling Hi3372 SDK headers. This offline suite
writes fixtures under the supplied **new** directory. It does not program, reset
or connect to either board. The retained-sink target links only RX, the AS owner
and simulated SDK calls. The original one-window media and service cases still run.

`HI3372_MEDIA_RESTART` permits a single second reverse START after a successful
STOP on the same path. The control check preserves the request-ID watermark and
attempt across the handoff. The sink checks the prior owner's STOP epoch, both
handles and link identity, checks that no dispatch or free is in flight, and
preserves the sequence watermark and cumulative ICB counts. Response completion
is still required before admitting PCM. A prior one-window fault receipt cannot
certify this second start. Missing a STOP or observing only fresh host requests
does not establish that a controller or a peer has restarted.

For the retained member's TX ledger run
`bash tools/ws63_audio/hi3372_peer/check_host_paths.sh "$(mktemp -d)/paths"`
with the same host dependencies and a new output directory. This suite simulates
Controller responses, never opening a probe. Each of the two terminal policies
runs eleven restart cases. With the opt-in media restart, Host and HCI dispatch
(v2, 336 bytes) and A4 handoff (v2, 400 bytes) track 0–299 and 300–599 in
separate 10-word sets. Each set has 12 meaningful bits in its last word.
The second START requires that the first set exactly match the frozen source
and every call has returned. Pending, credits, event 9 counts and the member
are cumulative. An event 9 count alone has no per-packet or RF identity.
The original single-window receipts keep v1 and their existing sizes.

The same control script also runs `restart-{full,old,no-stop,changed,credit,stale,silent,reply,no-final}`.
The AS task requests the second START only after both STOPs. It rechecks both
SDK paths outside the IRQ lock and verifies the still-live owner and cumulative
TX ledger before opening the second offer. The frozen first results are exposed
as `hi3372_first_{media_record,media_methods,media_boundary,rx_lead}`. The
current window uses the original symbols. Only the last window can retire.
A missing reply or an invalid rearm leaves ownership visible. A confirmed
second sink reply failure without a borrow is followed by the original normal
STOP and removal sequence. A response is never counted as a PCM frame.

The full and old-PSN fixture files contain first/current pairs of the media
record, methods, boundary and RX lead, in that order. They use simulated 2-credit
paths, an extra matching ICB before the second response, and a simulated 1 ms
transport delay for each STOP response. These are offline receipts only.

#### Build the two-window FangGe diagnostic

The ACPU build uses the previous controlled core and connection module. Run in
this revision's repository root with the sibling headset SDK, its Python build
dependencies, Git, tar and Bash. Use a new directory under artifacts. No probe,
serial, power or RF operation is part of this command.

```bash
set -euo pipefail
f=tools/ws63_audio/hi3372_peer
s=src/application/ws63/ws63_audio
stage=$(mktemp -d)
git archive cfcb22153ade1b67e92abbd4ae4aa975db946c0d -- "$s" "$f" | tar -xf - -C "$stage"
for i in peer_member_events.h peer_services.c peer_iso_group.c peer_iso_group.h peer_install_check.h peer_configure.c peer_local_audio.c peer_local_audio.h peer_source_identity.c peer_source_identity.h build.py sdu/pcm_media.c sdu/pcm_media.h sdu/pcm_sdu.c sdu/pcm_sdu.h sdu/check_link.py; do
    cp "$f/$i" "$stage/$f/$i"
done
out=$(mktemp -d artifacts/ws63-audio/restart-check.XXXXXXXX)/sdk
python3 "$stage/$f/build.py" ../hi3372/headset "$out" --native-label-control \
    --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
    --stock-peer-schedule-control --stock-peer-gfsk-2m --host-sdu --peer-control \
    --native-media --rx-lead --tx-dispatch --retire-host-drop --check-group-install \
    --member-clock --member-remote-features --media-restart -j8
PYTHONPATH="$f:tools/ws63_audio" python3 -B -m unittest discover -s "$f" -p 'test_tx_handoff*.py'
```

`manifest.json` describes the image and inputs. `dispatch-link.json` must match
this ELF, including the two-window records and actual calls through the retained
member. A rejected ELF may be available in `link-rejected/` without a signed
candidate. Use `tx_handoff_restart.observe_restart` with a record reader, path
identity and the two per-window source maps. The v2 reader rejects unaccounted
bits and event counts that cannot split across a quiet STOP. It cannot apportion
individual completion events to frames, prove RX, or authorize programming.

### Two START receipts on one member (offline)

Use Python 3 from this directory. Run `python3 -B -m unittest
test_media_restart_evidence test_query_restart test_tx_handoff_restart`.
No board access, reset or writes. For a sealed observation, pass a function
reading `observed-3372/<key>.bin` from one boot to
`media_restart_evidence.observe_restart(fetch)`. On the T side pass the raw
UART slice starting at the verified reset boundary to `query_restart.read_t`.
Neither routine grants a setup lease. The outer collector still verifies
reset, peer, window and file identity. A caller checking normal T exit
must require `quiet_t(raw) is True`.

On G, `first-{media,media-methods,media-boundary,rx-lead}` are copied after
the first STOP. The second ICB totals are cumulative. Use the per-window
checks, the saved PSN watermark and the checked deltas. On T, the initial
pre-association refusal may precede two distinct successful decisions.
Only the first START can be reissued. TX retirement and callback bitmaps
have independent completeness flags. Keep errors, missing samples and
timeline uncertainty even when the owner has released all resources.
A matched release does not establish the delivery rate or one-way delay.

### Registered same-member FangGe image

Run `loader_download.py` with the original application partition backup (ACPU partition
0x21), the signed application in hi3372-same-member-g-sdk-20261228/linked,
the previous controlled signature as `--from-controller-group`, then
`prepare ../hi3372/headset <fresh-dir> --predecessor-readback <sealed-after.bin>`.
Use the original path hi3372-member-events-20261228/flash3372/after.bin.
The pinned profile is stock-native-media-same-member-309. Python 3 and the
SDK packer produce a manifest, sector inventory and two complete FWPKGs.
`prepare` is offline. `apply` changes the board and requires a live ROM
loader, device ownership, predecessor proof and a separate frozen window.
Do not pass `--verified-partial` for this release. Its restore package
requires the full matching installed readback.

### 309 retained START deployment

Run from the repository root using `python3 -I -B
tools/ws63_audio/hi3372_peer/same_member_install.py <step>`. Depends on
the pinned WS63 SDK, prior readbacks, OpenOCD, pyserial and hisiflash.
`plan` and `check` are offline. Save identical plan bytes in the
hi3372-same-member-309-install-20261228 directory as plan.json and in
hi3372-same-member-setup-20261228 as t-plan.json. `preimage` only reads
309 twice over AP1. `install` asserts nRESET, flashes the one pinned
application with the existing serial transport, observes its isolated boot
and checks the complete image including the untouched following page.
It does not start or reset FangGe. Keep the separate raw folders and
the verified JSON. Stop at any failure. No automatic retry or restoration.

### Same-member G transport

Run `python3 -I -B tools/ws63_audio/hi3372_peer/same_member_g.py artifacts`
from the root to verify both prepared packages. The `preflight`, `ram`,
`complete` and `receipt` modes replay local records without opening hardware.
Reproduce with `python3 -B -m unittest test_same_member_g test_loader_same_member`
from this directory. Input dependencies include the signed SDK loader, P2
receipts, previous sealed application and same-member candidate.

Only `bash tools/ws63_audio/hi3372_peer/same_member_g.sh` operates G. It requires
the frozen plan, approved device ownership and T installation. It starts P2
before one HSLink reset request, loads RAM, compares the final page and
whole previous span, writes the application once, compares all 296 sectors
and requests normal boot with the same loader session. Do not rerun after
the action marker. The verifier checks retained UART byte order and content.
Byte streams alone cannot prove a sub-second quiet period.

### One OPEN and two protected STARTs

Run from the repository root with Python 3, pyserial, readelf, Tcl, the
pinned OpenOCD tools, complete predecessor receipts and both signed builds.
`p=tools/ws63_audio/hi3372_peer`. `python3 -I -B "$p/same_member_window.py" static`
only validates the firmware and object layout. The offline `freeze` creates
the unique plan, G operator and SHA list after a matching T full readback.
Use `check` for offline replay, `before-g` only before the single G installation.
The v9 observer remains bound to its archived operator and single-start readback.

For this specific release only, after the G transfer and completed isolated scan,
run the following steps once, in order, using the same Python command with
`static` replaced by the stage name. `idle` briefly halts G to read image IDs
and 48 allowlisted records, then releases the probe. `window` pulses 309 nRESET
once and issues one normal G reset on the fresh 309 announcement. It saves P2
and 309 UART records in `artifacts/ws63-audio/hi3372-same-member-20261228`.
The 30 and 42 second times are acquisition lengths. Both PCM sources request
two runs of 300 frames at 10 ms. `retired` requires a complete paired capture
and confirmed T shutdown before another brief G snapshot. `review` checks
receipts without contacting either device. No RF instrument is opened.
Stop on any error. A hardware receipt alone does not establish media success.

Offline regression with the original artifacts present is
`PYTHONPATH="$p:tools/ws63_audio" python3 -B -m unittest test_same_member_window`.
The tests use the actual pre-init Tcl in disposable directories. They never
invoke OpenOCD or enter a serial session.

`same_member_result.joint(fetch, raw)` reads binary G records through
`fetch(name)` and the reset-bounded T UART. It returns per-window JSON
data including independent direction maps, source times in their local
domains, drains, and credit accounting. When a partial T source has no
submission bitmap, use the reported missing bounds. A missing frame
has no inferred air outcome. Use the separately verified deployment,
B0/B2 and group removal receipts before attributing the two windows.
Run `python3 -B -m unittest test_same_member_result` in this directory.
This module and its tests have no hardware or network access.

For the failed **988a9d14** trial only, the standard normal-stop check
rejected state 99. Run `python3 -I -B "$p/same_member_fault.py" check` from
the repository root for offline replay of that exact failure, including
the T park, callback and pool retirement records. `snapshot` is a one-use
HSLink read of the same 48 G objects and application/BT identities after
the paired window. It briefly pauses G and returns it to running. It never
flashes or resets, changes no T state and cannot authorize reuse or report
normal release. Run `verify` to replay the negative receipt. The original
normal gate and the failed UART must remain present. For the tests use
`PYTHONPATH="$p:tools/ws63_audio" python3 -B -m unittest test_same_member_fault`.

The same frozen failure has a supplementary ledger. From the repository
root with Python 3.11+, archived SDKs, the original tool pins and the
`hi3372-same-member-*-20261228` receipts present, run

```sh
p=tools/ws63_audio/hi3372_peer
python3 -I -B "$p/same_member_review.py" --fault > /tmp/retained-fault.json
cmp /tmp/retained-fault.json artifacts/ws63-audio/hi3372-same-member-result-20261228/fault-joint.json
PYTHONPATH="$p:tools/ws63_audio" python3 -B -m unittest test_same_member_review
```

It reads the UART, AP0 objects, previous v8/v9 event CSVs and deployment
identities locally. The original normal checks remain negative. Use
`fault_only` for the first drain, second partial interval, 398 T returns,
the G post-DOWN credit and the positional comparison. The last 109 T
descriptors have totals only. Success of this command means the failed
receipt is consistent. It cannot authorize reuse, reboot or flashing.
No device commands, network, secret material or new IQ are involved.

On the retained G path only, a second down after a successful reverse START
now checks two completed responses against the same bound token history.
The SDK request ID may wrap. Old or borrowed requests and pending events
still prevent cleanup. Run both existing offline suites from the repository
root with Clang, Bash and the sibling SDK headers.

```sh
d=$(mktemp -d)
bash tools/ws63_audio/hi3372_peer/check_peer_control.sh "$d/control"
bash tools/ws63_audio/hi3372_peer/check_host_paths.sh "$d/paths"
```

The `restart-late-return` case uses simulated C callbacks for a 300+90
source with one late credit. Its one accepted removal ends in the
fault-specific state. Neither suite touches hardware or proves a real removal.

### 方格两次 START 的发送时刻取证

`--media-restart --restart-queue` 仅供指定的加密 G 候选使用。SDK 输入沿用
`--media-restart`，增加 648 B 的 `hi3372_restart_queue`。每次 START
接受第 1 和第 9 笔后各试读一次。AS 任务距下次提交不足 2 ms 时放弃该点。
不补读、不停核、不更改发送或回收策略。构建和以下检查均不操作设备。

```sh
p=tools/ws63_audio/hi3372_peer
bash "$p/check_peer_control.sh" "$(mktemp -d)/control"
PYTHONPATH="$p:tools/ws63_audio" python3 -B -m unittest test_restart_queue test_member_history test_member_queue
```

以同次启动、同一成员的原始二进制和联合账本调用
`restart_queue.decode_restart_queue(raw, joint)`。保留两个本地读点、统计
起点、绝对事件和推算目标。跨沿、无有效来源、超过采样期限或额外计数
不能配对时输出 unknown。只有目标在该 SDU **最早可能提交前**已过去，
才判 past_before_earliest_supply。该分类不能证明实际发射、空口结果或正式交付。

### 复算已封存的同成员故障

在仓库根运行 `python3 -I -B tools/ws63_audio/hi3372_peer/same_member_archive.py --fault`。
需要本地 Git 的 7c4fa1474、readelf 和 20261228 同成员 setup、试验和结果归档。
程序按原始 Git blob、原现场签收和设备记录校验，向标准输出写历史 JSON。
测试命令为 `PYTHONPATH=tools/ws63_audio/hi3372_peer:tools/ws63_audio python3 -B -m unittest test_same_member_archive`。
仅读取本地文件，不操作板子。历史停驻、归还额度与本次运行状态分别检查，
禁止将输出作为当前硬件操作授权或正常 RELEASE 证明。

### 三个历史窗口的相位和退休记录

```sh
p=tools/ws63_audio/hi3372_peer
PYTHONPATH="$p:tools/ws63_audio" python3 -B -m unittest test_rx_phase_transfer test_rx_spacing
python3 -I -B "$p/rx_phase_transfer.py" > /tmp/ws63-rx-phase.json
```

读取 20261228 的 BMIC_INPUT、BMIC_TIMING、SAME_MEMBER 及已核验的
events.csv、fault-joint.json 和 hi3372-32-plus-4-20261228/scope.json。
标准库和当前仓库工具即可。JSON 包含旧报告相位、仅 E0–40 训练的独立
后段计分、平手范围、逐事件物理信道预测和退休去向。只读，不接触设备。
无法定位的后段保留空值，RF 和正式接收不从状态位推断。

### 309 启动对照前的方格故障隔离

在仓库根目录用 GDB 从 d414dda1… 的 DWARF 提取 22 个公开状态字段。
下面的命令只读 ELF 和既有证据。需要 GDB、Python 3.10+ 和本地封存的原始记录。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio/hi3372-boot-ab-20261228/preflight
LC_ALL=C DEBUGINFOD_URLS= gdb -nx -q -batch -iex 'set auto-load off' -iex 'set debuginfod enabled off' -x "$p/boot_ab_owner.gdb" | cmp - "$a/g-layout.txt"
python3 -I -B "$p/boot_ab_quiet.py" check
```

`draft` 仅核对旧故障。唯一带探针的入口 `read-parked` 已使用一次，固定方格 HSLink
短暂停核读取、释放并检查恢复运行，不重置、不写 Flash，证据目录不能复用。
`check` 对照原 48 个对象和末态计数。该读数不证明原厂组已删除。

### 固定的 309 启动隔离 A/B 安装

在仓库根目录运行。Python 3.10+、SDK RISC-V 工具、原版 OpenOCD、
hisiflash、原厂签名 RAM 加载器及已有封存目录均须与绑定信息一致。
`python3 -IB tools/ws63_audio/hi3372_peer/boot_ab.py plan` 仅离线重算。
`freeze` 在 hi3372-boot-ab-20261228 下一次写入 pair.json 和 armed.sha256，
限定 A 正常、B 仅去三项的顺序及写入内容。不能覆盖已有动作。

以下命令只供已确认独占和故障隔离的首轮操作，不得用作重跑步骤。

```sh
p=tools/ws63_audio/hi3372_peer
python3 -IB "$p/boot_ab.py" preimage-a
python3 -IB "$p/boot_ab.py" install-a
python3 -IB "$p/boot_ab.py" check-a
bash "$p/boot_ab_restore.sh"
python3 -IB "$p/boot_ab_restore.py" receipt
```

preimage 仅在 309 上通过 AP1 双读 0x19a000 字节。install 使用 nRESET
和对应 UART，写入 309 的 [0x230000,0x3c7000)，等待独立测试启动的广播撤销，
再完整读回含三个保护扇区的范围。check 只重放镜像、UART 和读回回执。
boot_ab_restore.sh 仅将方格从已经隔离的双段故障状态切回 MEMBER_EVENTS，
芯片复位进入 P2 RAM loader，确认当前完整前像，写入 [0x2d000,0x155000)，
复读并在同一会话引导，receipt 离线核实记录。此处的 P2 B4 是下载工具的
读回命令，与无线更新无关。用另一入口独立确认空闲状态后才可测媒体。
B 的 preimage-b、install-b、check-b 额外要求 A 新链清退和仪器恢复。
不重写引导器、校准区或安全存储，不操作其他探针。

### 实际任务入口和注册中断

boot_ab_roster.capture(trial) 仅由已通过新轮正常退场的调度入口调用。
要求仓库根、python3 -IB、已释放两探针和串口、SDK GDB、固定的 OpenOCD 和
完整 A/B 回读。只对 23121309 短暂停核一次，按该 ELF 的公开 TaskCB 布局
采集 88 字和首尾 IRQ 指针，前后核对代码身份并检查恢复运行。不烧录，不复位。
原操作、脚本、设备检查及日志在 trial/roster309/。离线
boot_ab_roster.check(trial) 仅校验同一份证据。入口身份取自各自 ELF 和
UART。任务结束后的单点不能代表整个播放期。运行测试用
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_boot_ab_roster test_boot_task_309`。

### 单段 A/B 媒体与复算

每步在仓库根目录使用 `python3 -IB tools/ws63_audio/hi3372_peer/boot_ab_media.py 操作名`。
依赖已核实的 A/B 计划、对应安装、方格 MEMBER_EVENTS 全区回执、固定的
原厂 E310 接收环境。参数仅接受 a、b 两个预先指定的试验名。历史目录不可重试。

- A 已封存，当前仅保留 terminal-a / review-a 的离线重放。以下为
  e9ab56545 原始运行记录，脚本归档为 media-a.executed.py。
  freeze 只写入两份计划和观察工具清单。prepare-a 放置并核对计划、签名及
  Tcl，idle-a 短暂停方格主核，验证 48 项空闲记录后恢复。ready-a 仅离线。
- window-a 独占启动固定增益接收，先等就绪再分别通过 309 nRESET 与
  方格 PMU 运行一次正常业务。采样以连接记录为触发。工具等三方退出，不追加重试。
- retired-a 先核 T 退出和仪器恢复，再短暂停核读 G 的终态并恢复。
  terminal-a 在离线核实 STOP、RELEASE、成员与额度后才放行 roster-a 的
  单次 309 任务读数。review-a 只重放，seal-a 核对设备占用、封存原始文件。
- B 之前一次性执行 amend，仅离线核对 A 的原始退场、任务证据、双 FRW
  创建点及 ROM 任务入口。保留原始 point_verified=false，独立输出
  a-task-supplement.json。observer-b.sha256 和 plan-b-execution.json 固定
  修订后的协调器，原 plan-b.json 除协调器身份外必须逐字节一致。该补证
  只识别冻结 A，不能补认 B、未匹配任务、无线活动或媒体通过。
- B 依赖 A 安全清退、仪器恢复、任务和 IRQ 证据。安装步骤详见上一节。
  同序替换为 -b。idle-b 先独立引导同一方格应用再检查空闲。无同代次重启。
- 复测用 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_boot_ab_media test_boot_ab_iq test_boot_ab_events test_coupler_fixed_levels`。
  已封存目录名、SHA256SUMS 本身和 plan.json 的哈希传给
  boot_ab_events.single 和 coupler_fixed_levels.fixed。前者核序号和持有周期，
  两组传给 compare。后者用 NumPy 复核双通道电平和有限带宽。无新的设备操作。

A/B 均封存后，从已复核的四个独立摘要重新生成逐事件对账。
使用 Python 3.10+、NumPy 和上述离线工具，在仓库根目录执行。
`--out` 必须是 artifacts/ws63-audio/ 下的新目录。此命令不接触设备或网络。

```sh
python3 -IB tools/ws63_audio/hi3372_peer/boot_ab_report.py \
  --a "$A_SEAL" "$A_PLAN" --b "$B_SEAL" "$B_PLAN" --levels \
  --out artifacts/ws63-audio/hi3372-boot-ab-result-20261228
```

SEAL 指各自 SHA256SUMS 文件的 SHA-256，PLAN 指相应实装 plan.json 的
SHA-256。输出 comparison.json 及 a.csv、b.csv，选用 --levels 时加两份 IQ
电平分析。首 41 组仅拟合，后续盲测。空值代表缺证或不适用。T 的本机装载
以顺序票据和 G 实际事件、内容身份核对，G 缺帧位置仅按有回调时的固定偏移
外推。不可由 RXPD 的 324 或 0 单独推断对端实际载荷，不把缺帧改算成补零。

### RQ01 双段的输入、实装范围及读回

依赖既有 P2 原厂下载器、HSLink、309 原生 AP1 工具与已封存的 A/B、
SAME_MEMBER、MEMBER_EVENTS 资料。仅适用固定的 20261228 候选。
A/B 实板入口保持封存。历史操作如需重放请取 ce34df6b4 的原协调器和
依赖，纯离线 boot_ab_report.py 可直接读取 A/B 原件。

* rq01_release.prepare(install, out) 在新绝对目录准备已签名的原厂安装和
  回退包。输入为归档的 50d2a605…，只接受完整 296 页和原样的 288 B 尾部。
  check(out) 及 arguments(out, 'install') 仅离线，后者还要复核 A/B 的方格
  整区恢复。安装与回退的前像不能沿用早期 SAME_MEMBER 的清单。
* 在仓根执行 python3 -IB tools/ws63_audio/hi3372_peer/rq01_install.py 操作名。
  plan 只读，freeze 创建唯一 trial 下的 t-plan.json。preimage 仅对 23121309
  双读原区，探针操作会短暂影响运行。install 经串口写入应用并复位，观察孤板
  30 s、按 AP1 读回含保护页的整区。check 仅回放。写前任何不符即停。
  不自动重试或回退。B 短包不能单独证明扩展两页已恢复。
* rq01_observe 的 program、layout、extract 和 combined 均不操作设备。
  从实装候选 ELF 生成 49 项观察布局，叠加两个代码身份见证。仅在独立操作
  窗口中才可按 idle、boot、retired 顺序使用。退场采集成功不授予重启许可。
* 主机入口为
  `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_rq01_install test_rq01_observe test_rq01_release`。

### 一个 RQ01 保留成员窗口

仅用于固定方格 G、309 T。依赖已核验 309 子计划和安装回执、RQ01 G 安装对、
固定 HSLink 和 P2、仓库中的原始证据、OpenOCD、Tcl、readelf 和 Python 3。
外层为 `python3 -IB tools/ws63_audio/hi3372_peer/rq01_window.py 操作名`。
输出位于 artifacts/ws63-audio/hi3372-restart-queue[-setup|-g-install]-20261228。
以下操作按序各一次，不能用于重复已经执行的窗口。

* static 只读镜像和绑定。freeze 在 T 孤板核验后写入 plan.json、
  operator.tcl、armed.sha256 并只做 Tcl 预检。check 仅复核冻结输入。
* install-g 仅写方格已限定的 296 个应用扇区。先独占探针和 P2，监听后用
  HSLink 发起一次 PMU 请求，走签名 RAM 下载器。按原入口独立读末扇区、
  整区读前像、D2、整区读回，核对后在同一会话正常启动。任何一项不符即停，
  不自动回退。只在完整传输及启动记录离线回放一致后标记 installed。
* idle 在无连接扫描结束后读方格公开对象并恢复运行。ready 离线复核。
  window 一次复位 309，正式在线广播请求触发方格一次启动。只收 UART，
  不采 IQ。42 s 与 30 s 是观察界限，源实际时长由每次 START 的记录核对。
* retired 要求双端观察结束、T 正常清退才读方格，保留原始回执。
  若 T 非正常退出，先独立核查异常退出及所有权。不得重跑或直接复用设备。
  review 仅离线输出原始联合判定和预约记录，不将观测当作成功消费。
  rq01_result.compare 的独立错误说明没有放行设备的作用。
* 离线测试 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_rq01_window test_rq01_result test_rq01_observe test_restart_queue`。

### RQ01 第二次 START 无接收的故障留证

`python3 -IB tools/ws63_audio/hi3372_peer/rq01_fault.py check` 只离线复核这次失败。
输入为上述冻结清单、两份已装镜像、串口、复位见证及观察结束记录。309 串口前
27 B 属于释放前排出的旧尾，按本轮真实边界剔除并校验整文件及切片哈希。
`retained_fault.py` 校验已接收的次序、两段实际数、票据和控制/资源归还。
`eligible` 额外检查一次性凭据和窗口截止。只有 `snapshot` 会短暂停方格主核，
读取归档约定的公开对象，然后恢复运行。无复位、烧录、复跑或再次读取。
`review` 离线从原始回执复算，输出 JSON。父连接已断也保留
`failed_window=true, media_pass=false, reusable=false`，不代替正常清退证明。
各子命令依赖原 RQ01 目录和上列工具环境，未准备实板时只跑
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_retained_fault`。

`python3 -IB tools/ws63_audio/hi3372_peer/rq01_ledger.py` 从相同故障回读的 49 个
对象和 309 复位切片输出 JSON。分别审查四点排程、两向实际源和退休、组删除
与尾部归还。不访问设备。保留原 `rq01_fault.py review` 的失败。
前者与后者应分别复现 `hi3372-restart-queue-result-20261228/` 中 ledger.json 和
joint.json。需要原开发树中的冻结原件。测试使用
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_rq01_ledger test_retained_fault test_retained_schedule test_restart_queue test_rq01_result`。

### RQ01 故障退出后的静止复核

`python3 -IB tools/ws63_audio/hi3372_peer/rq01_quiet.py draft` 和 `check`
仅复算冻结输入和独立归档，要求原 RQ01 两端文件、同版本工具和系统 readelf。
`read-parked` 是本轮专用、已用的一次性动作，使用原 HSLink 及 OpenOCD
短暂停核核对 49 项和两段镜像身份，恢复运行。没有复位、重试、擦写或删组。
输入和 JSON 输出见 hi3372-interop.md 的 RQ01 静止复核。
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_rq01_quiet`
只用原件和主机夹具。

`CC=/usr/bin/clang bash tools/ws63_audio/hi3372_peer/check_host_paths.sh <新目录>`
还覆盖了 `HI3372_RESTART_SLOTS` 的两套 Host 状态机夹具。输入为现有 SDK
头文件和本工程代码，生成 ASan/UBSan 主机二进制、位图回执及 JSON。
`slots-*-terminal.bin` 使用真实传输 PSN，不能用 300 固定偏移解码。
无实板操作。

#### RS01 同一成员二次 START

在仓根运行 `CC=/usr/bin/clang bash tools/ws63_audio/hi3372_peer/check_peer_control.sh <新目录>`
及 `python3 -B -m unittest discover -s tools/ws63_audio/hi3372_peer -p test_restart_slots_build.py`。
后者用封存 RQ01 的 SDK 产物作夹具，缺件明确跳过。前者用 ASan/UBSan 核对
双读、统计区间翻转、时钟回绕、序号边界与旧成员拒绝。均不访问设备。

`bash tools/ws63_audio/hi3372_peer/build_restart_slots.sh <新输出目录> [提交]`
需要 git、tar、Python 3、已有 ../hi3372/headset SDK 及其编译签名环境。固定 RQ01
基底加指定提交（默认 HEAD）的有限覆盖，打印清单，输出签名应用、ELF、map、
dispatch-link.json 和 manifest.json。--restart-slots 默认关闭，第二段
tx_psn_base 为 null，只有实际绑定见证与同次记录才提供 B。此命令不接触板子，
分区检查本身不给出扩大擦写范围的许可。

RS01 的实物约束分开验证。仓根设置
`export PYTHONPATH=tools/ws63_audio/hi3372_peer:tools/ws63_audio:tools/iso_probe`。
`python3 -B -m unittest test_rs01_release test_restart_slots_g test_restart_slots_t`
为离线用例。输入是封存的 RQ01 包、回读、故障退出和本机原始备份。
`python3 -B -c 'import rs01_release as s; print(s.check(s.PACK))'` 重放封存包，
`s.prepare(sdk, out)` 仅在新目录调用原厂打包器准备应用及原映像恢复包，
不改板。前序预测尾页只用于制包，独立实读及整区前读都一致后才能写入。
`restart_slots_g` 仅供冻结窗口使用。安装会通过原 PMU、P2 及 RAM 下载器
写入方格应用区 [0x2d000,0x156000)，写后整区比对，同会话读回成功后再启动。

`python3 -IB tools/ws63_audio/hi3372_peer/restart_slots_t.py plan` 离线，
`freeze` 在新窗口目录写 t-plan.json，`readback` 独占 23121309 并经 AP1
读 0x19a000 字节一次，不写入、不复位。输出 readback309/、installed.json。
`check` 离线复算。先前的 309 引导记录只作前序证明，正式窗口须新开机。
以上命令依赖已封存板号、工具、路径、源码和原始文件，不是任意目标的写入接口。

RS01 证据与历史重放。离线 `restart_slots.observe(fetch, raw)` 接受经核对的
同一方格窗口对象读取器与 309 复位后的 UART 切片。先由 RS01、两次 AS
及 B2 建立序号投影，再通过共享解析器分窗。verified 只指绑定。检查
issue、queue_issue、queue.target_matches_projection、joint.slot_mapping
及原始两端交付与清退结果。现场无绑定时保留失败，不回退到 PSN 300。
旧 RQ01 仍使用默认 300。历史冻结文件如需逐文件核查，使用该轮提交或
`hi3372-restart-slots-host-20261228/pinned-rq01.tar` 的离线副本及同目录
pinned-rq01-tools.json，不能更新旧轮的 armed.sha256。

沿用上面的 PYTHONPATH，执行
`python3 -B -m unittest test_restart_slots test_restart_slots_result test_same_member_result test_restart_queue test_tx_handoff_restart test_media_restart_evidence`。
合成见证仅用于边界与反例，不计入实板交付。

RS01 单次联合入口为 `python3 -IB tools/ws63_audio/hi3372_peer/restart_slots_window.py 动作`。
仓根、固定 SDK 与签名、独占 HSLink 和 P2、309 探针及串口、Python、readelf、
tclsh 和固定 OpenOCD 路径缺一不可。draft、static 只核摘要和对象布局。
先完成 T 侧 readback，再由 freeze 写本轮 plan.json、operator.tcl 和
setup 下的 armed.sha256。check、before-g、installed、ready 与 review 只读。
install-g 仅在受控窗口经前序核对后单次烧录方格并启动。idle 短暂停核读取
50 个固定对象及代码身份并恢复。ready 通过后 window 在 309 新复位边界启动
两端一次，记录 42 s 和 30 s 上限，实际源时长按本次两段的板端时钟另计。
正常完成后 retired 再取一次终态，review 输出独立绑定与交付明细。
任何条件未满足均保留错误，故障退出不能走正常退休入口。不要将这些动作
串成失败后仍会执行下一步的脚本。无 E310 采样，无自动重试。

### RS01 已封存窗口的双向对账

在本次报告提交的仓库根目录使用 Python 3，运行
`python3 -IB tools/ws63_audio/hi3372_peer/restart_slots_ledger.py`。
入口只读原计划、签名绑定、实装回执、309 UART 和方格退休快照，重新执行
原联合解析并逐字段核对已冻结的 rs-review.json。不会连接、复位或写设备。
输出 JSON 含分方向窗口、两端各自的源时长、正式回调及消费、方格第 1/9
笔排程、309 退休明细和 A/B 同口径相位统计。原队列跨窗判定仍保留。
未记录 RXPD 的位置不进入命中或未命中分母，不能由归还、时间或补零推定。
`bash -o pipefail artifacts/ws63-audio/hi3372-restart-slots-result-20261228/commands.txt`
同时复核封存哈希、单元测试和独立复算。只读重放不授予新的实板窗口。

两个补证入口同样只读 RS01 的封存件，无需设备。仓库根用 Python 3 运行
`python3 -IB tools/ws63_audio/hi3372_peer/restart_slots_stamp.py`
按 RX_STAMP 顺位给出第二段 other 的数量界。
`python3 -IB tools/ws63_audio/hi3372_peer/restart_slots_phase.py`
按两次 START 的位图、同一 B2 和各次图记录输出相位外推、偏移对照及预测频点。
JSON 写到标准输出，缺封存件或跨事务时拒绝。均保留原判，不补写未知错误位置。

### TURN 安装与恢复原像

仅用于 `build-fangge-media-309-turn-20261228` 的 309 T。依赖同一主机的
Python 3、已有串口烧录器与 OpenOCD、configs/devices-coupler-rf.json 和 RS01
原件。输入前一轮清退、历史保护页、固定包和签名摘要。输出到
`artifacts/ws63-audio/hi3372-turn-20261228/`。从仓库根调用，阶段独立。

```sh
F=tools/ws63_audio/hi3372_peer
python3 -IB "$F/test_turn_archive.py"
python3 -IB "$F/test_turn_install.py"
python3 -IB "$F/turn_install.py" plan
```

以上仅主机检查。`freeze` 创建一次性 t-plan.json。
`preimage` 经 23121309 AP1 读两次 [0x230000,0x3cb000)，校验读前后
running 并单独保存 rollback309 的应用与保护页。`recovery` 仅离线核对
原字节，不擦写。`install` 会复位 309、串口写应用区 [0x230000,0x3ca000)，
采集隔离启动 30 秒并第三次 AP1 全读。`check` 只重放安装凭据。
前一阶段失败保留现场，不自动重试或恢复。方格和 E310 均不操作。
旧短包不能恢复新增的最后一页，回退输入为双读的完整应用原像。
冷启不创建媒体链，完整窗口另行冻结。

### TURN 受保护双启动及离线解析

固定签名方格 G、已装 TURN 的 309 T。沿用上一节和 RS01 的 Python、
探针、Tcl 与串口。仅本机 `python3 -IB tools/ws63_audio/hi3372_peer/turn_window.py 动作`。
输入为 t-plan、完整冷启与回读、RS01 全部退场及封存件。输出到
hi3372-turn-20261228、hi3372-turn-setup-20261228（预先建立 setup）。

* draft、static、check、ready、review 仅核对本地记录。freeze 在正常安装
  后锁定一次计划、G 读报、工具和上一轮身份。任一参与文件变动拒绝启动。
* idle 在上轮清退已核实且双端安静后，对 G 做一次隔离 PMU 重启，
  30 s 后读空闲记录。ready 通过才执行唯一 window。窗口含 T 一次
  nRESET、G 一次标记启动。G 观察 30 s，T 采集 52 s，无 IQ 或自动重试。
  retired 只在 T 安静并完整退场后读 G 的终态，不写应用或强制归还额度。
* `restart_turn.decode(raw)` 仅解析六字原生记录。用
  `restart_turn.crosscheck(raw, result)` 联核 `turn_window.paired()[1]`
  与 `turn_window.review()['result']`，输入和轨迹与原账本完全同源。
  严格闭合分支要求逐事件 RXPD/END/统计、位图和旧记录均能对账。
  缺帧、截断或错位时分别保留原始 UART、旧账本及新证据失败，
  不据此替其他层判定成败。按任务上下文运行，不连接 RF。
* 主机回归使用 `PYTHONPATH=tools/ws63_audio/hi3372_peer:tools/ws63_audio:tools/iso_probe python3 -B -m unittest test_turn_window test_restart_turn test_restart_slots_ledger`。

### TURN 故障后保全

仅适用于 TURN 已封存的 309 双启动后异常。先核对结果目录
`fault-before-retired.sha256`（首次故障后、方格 AP0 读取前的完整文件清单）。
`python3 -IB tools/ws63_audio/hi3372_peer/turn_fault.py check` 和
`eligible` 只读验证原始双启动、旧成员清退、故障位置、方格正常断开与捕获结束。
`snapshot` 在核对全部条件后使用冻结的 Tcl 对方格短暂停核读取一次、恢复运行，
不复位、不烧录、不访问 309。命令消耗该次读证机会。`review` 只读复核输出的
50 个对象及收据。即使取证成功也保留 failed_window，不能把快照当正常退出、
设备复用许可或 PCM 通过。依赖同上，主机回归增加 test_turn_fault。

### TURN 媒体分账（仅本次故障）

在仓库根执行 `python3 -IB tools/ws63_audio/hi3372_peer/turn_result.py ledger`。
同一只读入口可选 `turn` 输出原生事件和发送票，`report` 分别计算首次处置和
回调缺口，`phase` 对比 E0～40 拟合的三个周期。依赖原始 TURN、其归档校验表及
此前的 RS01 证据。输出 JSON 到标准输出，不连接设备。结果不能授权复位或复用。
`turn_media.py` 只核对故障前现存的成对记录，沿用原生命周期、业务帧与事件解码器。
不把缺少的广播交接、最终信道图报告或最后一行补入 UART。原正常验收入口仍拒绝该轮。
另用 `WS63_TURN_ARCHIVE=1` 配合上述 unittest 命令的 test_turn_result 执行原始档案重放
和 6 项同长度或同类错误变异，默认不要求本机保留大文件。

### 方格 FT2 的原厂时长入口

在仓库根目录用 `tclsh tools/ws63_audio/hi3372_peer/test_phy_time_ap0.tcl` 和
`test_phy_time_dap.tcl`（同目录）复核合成读数及 AP 时钟恢复。依赖此前锁定的
`../hs-openocd-hi3372` 目标脚本。两者不接触实板。
`~/.hs-fbb/venv/bin/python3 -IB tools/ws63_audio/hi3372_peer/phy_time.py check`
核对 TURN 退场、HSLink 和工具哈希。仅当时该方格固件在位且无活动实验，才可
以 `capture` 替换 `check` 做一次 AP0 只读，100 kHz，无复位、停核或写固件。
仅临时取得调试时钟和访问游标，读后恢复。前、中、后分别核对 MCPU 或 BCPU
状态及相应代码见证，双读五个公开 ROM 函数共 240 B。失配停止，保持失败，
不切换访问方式。结果限于 `artifacts/ws63-audio/hi3372-ft2-rom-20261228`，
`decode` 从原始日志离线复查字节和覆盖范围，不能充当 FT2 生效读回。

在已核对的 309 T 双段 `--query-restart --vendor-turn` 构建上增加
`--pcm-retired-output-pacing`，可在正常断链和全部静止检查后分批发串口报告。
沿用每四行或 40 ms 让出两个系统节拍的实现，失败、忙和旧代次不能进入。
仅作退场观测，检查 `RETIRED_OUTPUT_PACING` 的 waits、delay_errors、
clock_errors、最终 END 和第二次启动。旧 TURN 指令及周期 BODY 选项不变。

### TURN 芯片自复位后的 309 隔离核查

根目录使用 `~/.hs-fbb/venv/bin/python3 -IB tools/ws63_audio/hi3372_peer/turn_idle.py plan`
核对 TURN、安装范围、DWARF 与启动指纹。依赖固定 SDK、OpenOCD、pyelftools、
封存的失败 UART 和方格退场记录。`capture <plan 摘要>` 只对在位的该份 309
固件做一次 AP1 只读，校验探针独占、运行态和代码见证，间隔一秒取两次公开
条件投影，首个保护条件不符即停。无串口、复位、停核、缓存操作或刷写。
`check` 离线复核 `artifacts/ws63-audio/hi3372-turn-idle-309-20261228/`。
这里不授权启动或复用，跨时点观测没有 SRAM 原子性保证。合成测试用同目录
`test_turn_idle.py`，依赖 tclsh，无硬件操作。

原 `26fb2e394` 核对保留于 `hi3372-turn-idle-309-20261228`，第一个读点遇到
端点 session 非零，未取得第二点。用该提交的 `check` 重放。后续同工具固定
`hi3372-turn-init-309-20261228`，独立核对 ELF 初始化写 1 和相邻四个 Host
计数的同次请求，不从旧布尔值推算 session，不回填或放松计数相等条件。

### 方格独立启动的 FT2 时长读取

`phy_boot.py check` 只核对先前 AP0 不可用、方格 TURN 退场和 309 同期隔离读数。
从仓库根目录用 `~/.hs-fbb/venv/bin/python3 -IB tools/ws63_audio/hi3372_peer/phy_boot.py`
加子命令。仅限当时的固件及接线，`capture` 需要独占已授权的方格 HSLink、P2。
逐字节核对前一次已退场的 50 份对象和两份代码标识后，单次 PMU 复位方格，
短暂停核，使用已核对的 AP2 读例程及两个公开指令见证，读 240 B PHY 代码并
恢复运行和调试资源。等满 30 s 检查空扫、未见 309 及零成员。不会写 Flash、
启动 PCM 或复位 309。失败不追加重试。证据目录 `hi3372-ft2-phy-code-20261228`。
`review` 离线核对，`test_phy_boot.py` 用 tclsh 模拟命令与错误，仅依赖本机归档。

### 方格 G 的第一档 FT2 加密单播候选

在仓库根目录运行 `bash tools/ws63_audio/hi3372_peer/test_ft2_g.sh`。
需要 Python、clang、ASan/UBSan 和相邻的 Hi3372 SDK 头。执行保留成员重启、
HCI 和 SED 夹具。P2 只作计算对照。原厂估计的 9 tick 不足以容纳完整上限，
实装入口仅选 2 MHz MCS6 P0。运行
`bash tools/ws63_audio/hi3372_peer/build_ft2_g.sh artifacts/ws63-audio/hi3372-ft2-p0-sdk-20261228 COMMIT`，
将 COMMIT 替换为实际本地提交号。脚本拒绝已有目录，使用 RS01 的 Git 基线加
18 项受控文件、锁定的 demo_bmic_rx SDK 和原签名工具，输出 bounded 下的
ELF、map、镜像、哈希和二次链接核验。两者均不烧录、不打开串口、不复位。

`ft2_read.py` 在封存后核对 0x2811 原始命令、0x61/62、安装观察和 B0 预算。
新增两个 96 B 固定对象，保留单一回调所有者。导频和 MCS 必须结合真实命令、
成员及掩码读回验证。字段推导出的 PD 编码不算实际 TXPD 或 RF 证据。

### FT2 首个加密 P0 候选

仓库根目录用 `V=$HOME/.hs-fbb/venv/bin/python3`、
`F=tools/ws63_audio/hi3372_peer`。依赖上述 SDK、原始签名镜像、固定 ELF 和本地历史归档。
`"$V" -IB "$F/ft2_p0_budget.py"` 只复算 ROM 表、B0 双向预约和裕量。
`ft2_p0_release.prepare(sdk_root, PACK)` 只在新的 PACK 目录制包，
`check(PACK)` 离线解出整段，核对 RS01 前像、恢复包、应用及保留尾部。
`ft2_p0_g.fixed()` 重验包与工具，`ft2_p0_observe.program()` 只生成 AP0 程序，
`ft2_p0_group.lifetime(fetch)` 用留存对象独立审计本地命令、成员与数据路径。
这些核对不会打开设备。G 的 install 与实际 AP0 只能在本轮受控窗口内执行。

`"$V" -IB "$F/ft2_p0_t.py" prior`、`inspect`、`plan` 分别复核 TURN 异常隔离、
实链与镜像、安装计划，输出规范 JSON。`freeze <已审计划的 SHA256>` 仅创建一次性目录。
`before_reads`、`before_install` 分别离线给出计划与恢复回执摘要。
`preimage <前者> g-isolated-t-unchanged-exclusive` 占用 309 做 AP1 两次读并生成完整回退件。
`recovery` 只验证它。`install <后者> g-isolated-t-unchanged-exclusive` 仅限确认方格隔离、
T 原像未变、串口及探针独占后执行，会 nRESET、串口烧录 411 页、监听和全 412 页复读。
`check` 只复核安装回执。无自动重试或自动回写，输出在 artifacts/ws63-audio 下
hi3372-ft2-p0-309-install-20261228。TURN 的未注销监听单列，不继承会话。

`ft2_p0_window.py` 只用于同一预先指定的 G 方格／T 309 窗口，无 IQ、无自动重试。
使用 `"$V" -IB "$F/ft2_p0_window.py" <阶段>`，每次单独执行。需要独占两块板和
既有 HSLink、J-Link、两路串口、stock P2 下载工具、OpenOCD 及 tclsh。
静态复核 `static`，在 T 维护完成后用 `contract` 检查应用、SDK、保护和配置。
`freeze` 仅创建新计划、Tcl 和散列清单。`check` 与 `before-g` 离线重放。
`install-g` 会引导方格下载器、整读前像、仅更新应用、整读核验和启动。
`installed` 只重放回执。`idle` 短暂停核读 G 启动记录并恢复，`ready` 离线重验。
`window` 会按标记复位和启动两端、记录两路 UART 并消耗唯一机会。
`retired` 在两端退出、连接边界齐全且 T 静止时才短暂停核读 G 的 52 个对象。
任一步失败保留原始目录并停止，不能复用故障读或再启动。

`review` 用 `ft2_p0_media.review(fetch,raw)` 读取本轮 52 个对象与 T 复位边界后的
原始 UART。输出区分本地配置、原生身份、生命周期、内容、消费、资源和未知项。
`ft2_p0_group` 独立报告 G 命令、成员与本地路径。原始窗口在 artifacts/ws63-audio/
hi3372-ft2-p0-20261228，同级 setup、g-install、309-install、result 分存绑定和分析。

#### P0 退休后的独立复核

在仓库根目录使用 SDK Python 环境，仅文件读取。命令不连接设备、不烧录或复位。

```sh
F=tools/ws63_audio/hi3372_peer
R=artifacts/ws63-audio/hi3372-ft2-p0-result-20261228
sha256sum --quiet -c "$R/input.sha256"
~/.hs-fbb/venv/bin/python3 -IB "$F/ft2_p0_join.py" > /tmp/replay-p0.json
cmp "$R/census.json" /tmp/replay-p0.json
~/.hs-fbb/venv/bin/python3 -B -m unittest discover -s "$F" -p 'test_ft2_p0_*.py'
```

需要本地封存的 222 项输入和原始 review。缺少实测文件时对应测试跳过，
不能据此宣布重放成功。输出分别保留旧图复核失败、XO 行原字节与位置、
原八桶溢出和 726 条 TURN 校验。只把完整 324 B 有效位置与回调位图对账。
T 消费只有计数。独立读数不会签发再次运行、部署或通过整体验收的许可。

`python3 -IB tools/ws63_audio/hi3372_peer/audit_ft2_sync64.py` 仅输出静态 JSON。
使用本机 10002 V2.2.0 PDF、pdftotext、bmic 签名镜像、ROM 符号与原有 mapped ASM。
`bash tools/ws63_audio/hi3372_peer/test_ft2_g.sh` 用 clang 与 SDK 头运行主机夹具。
F2P2 读数由 `ft2_sync64.read_sed` 联合 96 B、ISC1 与成员快照解码，须另给经
B0 确认的实际 PID 才可确认匹配。以上不复位、不写板、不推断 RF。

#### 方格源相位 PH01

只在 P0 原有的独占 G、同成员两次 START 配置上加 `--first-phase`。
本地建模使用 `bash tools/ws63_audio/hi3372_peer/test_first_phase.sh`（Clang、
ASan/UBSan、模拟控制器、无 SDK 或设备）和 `test_ft2_g.sh`（另需原 SDK 头）。
在仓库根目录用 `bash tools/ws63_audio/hi3372_peer/build_ft2_g.sh artifacts/ws63-audio/hi3372-ft2-phase-sdk-20261228 PHASE源码提交号 --first-phase`
构建。输入要求已核实的同版 SDK、留存 RS01 归档和对应变更哈希。输出目录必须
全新，包含输入、ELF、签名应用、链接审查及清单。脚本不访问板卡。旧 P0 原样
复现仍使用 `cd351516b`，不加最后一个参数。PH01 的 536 B 快照附在同一
AS 任务，另用 F2P2 观察同步字。四个原安装点和 RQ01 仍按旧门槛分别验收。

### 已绑定的 PH01 首段供给相位对照

仓库根目录以原 SDK 虚拟环境的 `python3 -IB tools/ws63_audio/hi3372_peer/ft2_phase_window.py 阶段名`
运行单独阶段。依赖同版 Python、pyserial、原 HSLink/OpenOCD、P2、已核验的 FT2 P0 退场及 309
安装回执、PH01 ELF、签名应用和整区恢复包。输入和输出限定为
`artifacts/ws63-audio/hi3372-ft2-phase{,-setup,-sdk,-g-install}-20261228`。

* `static`、`contract`、`check`、`installed`、`ready`、`review` 仅核对当前阶段文件。
  `freeze` 新建单次计划、脚本、散列清单并做探针初始化前检查。
* `install-g` 只对方格 G 执行复位、签名下载、297 页前后像比对及启动。
  `idle` 及 `retired` 各短暂停核读取固定 AP0 记录，确认恢复。只在空闲及 T 正常终态分别执行。
* 核对 `ready` 后的 `window` 将复位两端并执行一次正常加密通信，收取 UART。禁止批量串跑、
  覆盖回执、自动重试或自动恢复。分阶段输出留在精确核验目录外。T 不重新烧录，无 IQ。
* `ft2_phase_origin.read_origin` 消费同次 536 B PH01、双段交付记录、成员绑定和事件映射。
  重放用 `test_ft2_phase_{window,release,origin}.py`，仅主机测试，不操作串口或调试器。

PH01 退场回放用同目录 `ft2_phase_result.py` 及 `ft2_phase_tally.py --events`。
在仓库根目录用 SDK Python 的 `-IB` 运行。依赖已封存的 230 份输入、
`hi3372-ft2-phase-result-20261228/{input.sha256,conditions.json}`、原厂 bmic、
旧 P0 及本机证据解析器。标准输出为 JSON。前者核对应用回调、失败断点、
预约边沿、同步字及资源，后者复算原始 342 张票和 431 次事件。
两个入口都不访问设备或重写原件。第二次方格源未生成，不能补填第二 PSN。
`observations.json` 是加入 57 段原像核对前的同份实测，`joint.json` 是带原像校验的结果。

### RS02 仅观察保留成员的第二次 START

仓库根目录运行 `bash tools/ws63_audio/hi3372_peer/test_ft2_g.sh` 与
`bash tools/ws63_audio/hi3372_peer/test_first_phase.sh`，依赖同级 SDK、Clang
和既有 RS01 构建夹具。构建用 `bash tools/ws63_audio/hi3372_peer/build_ft2_g.sh
artifacts/ws63-audio/hi3372-ft2-edge-sdk-20261228 <源提交> --restart-edge`，
输出独立签名应用、ELF、清单和两次链接检查。以上均不复位或写板。
P0、PH01 仍以各自冻结的源提交重建。

RS02 沿用 PH01 首段。第二次绑定时的 248 B 记录含标识、次数、两个原因、
零预留字节和四个 60 B 只读快照。原因 0 未用，1 本对相同，2/3/4
为读前、中、后成员不符，5 会话不符，6 不一致，7 首对只跨单个合法 START。
仅 7 可另读一对，且第二对必须逐字节延续首对末值。两对共用一次 2 ms
保护和原播放轴。原因 1 还须另查 RS01 终态、成员及实际发包。

`ft2_edge_window.py` 只用于一次 RS02，目录前缀为
`artifacts/ws63-audio/hi3372-ft2-edge{,-sdk,-g-install,-setup,-design}-20261228`。
入口与 PH01 相同，SDK Python 以 `-IB` 在仓库根运行。用同一解释器从本目录
导入 `ft2_edge_release as r`，离线 `r.prepare(Path('../hi3372/headset').resolve(),r.PACK)`
只生成一次安装与原像包，`r.check(r.PACK)` 重放。输入为 PH01 整区旧像、原始转录、
SDK 封条、控制器及 309 固定安装。主机测试见 `test_ft2_edge_*.py`。
`contract` 只核验。经占用和原像核对后 `freeze` 封存计划及三阶段 Tcl。
`install-g` 复位并写方格应用，核对前后 297 页和启动，禁止自动重试。
`idle` 读方格，`ready` 离线，`window` 复位双端进行一次媒体观测，
`retired` 仅在 309 有终态后读取方格，`review` 离线。完整观察要求 54 个对象。
阶段输出单独存放到 design 目录，不能混入安装或窗口目录。无 E310 操作。

`ft2_edge_origin.decode(probe, slots, gap)` 仅离线解码同次方格的 248 B
`restart-probe.bin` 和 64 B `restart-slots.bin`。gap 为第二段应有源起点减首段
提交基准，单位 µs。未知时传 None，保留失败，不给已验 PSN。
`on_axis` 进一步要求同一 B2 instant、成员代次、两段源起点、第二次先收观察时刻、
首个实际生成点，在原期限内与 RS01 投影给出同一目标组。返回字典，不操作设备。
用 `test_ft2_edge_origin.py`、`test_restart_slots.py` 和 `test_restart_queue.py`
复算，包括未读快照、协议不一致、跨对不连续、单边沿和时钟边界。

`ft2_edge_result.py` 只读复核一次已结束的 RS02。依赖工具目录、标准库和
`artifacts/ws63-audio/hi3372-ft2-edge-result-20261228/input.sha256` 指向的
228 份原件。从仓库根目录执行，输出 JSON，`--events` 保留全部逐事件关联。
不接触设备，不产生新的试验，不修改冻结裁决。

```sh
d=artifacts/ws63-audio/hi3372-ft2-edge-result-20261228
sha256sum --quiet -c "$d/input.sha256"
"$HOME/.hs-fbb/venv/bin/python3" -IB tools/ws63_audio/hi3372_peer/ft2_edge_result.py --events | cmp - "$d/joint.json"
```

复核先重算并逐项比对原判据，再关联同成员首段、重启、两端回调、T 退休和
消费边界。脚本成功表示回放一致，媒体结果另见 `media_pass`。缺失时标、
跨设备物理时延、空口方向和实际重传不可由本工具补出。
