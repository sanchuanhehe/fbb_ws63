# Hi3372 PCM 互通工具

此处适配 Hi3372 headset SDK 的 `demo_bmic_rx`。当前冻结的 r4 是主动发现阶段的 ACPU 候选。蓝牙及 DSP 镜像沿用板上版本，所有协议结果按所到达的接口分别记录。

## 构建和输入

在 WS63 仓库根目录运行。依赖同一发布包的 headset SDK、相邻 microphone SDK 所附公开 discovery API 头、SDK 的 BiSheng 工具链和 Python 环境、rsync、CMake、make、ccache，以及 SDK 随附的应用签名工具。指定尚不存在的输出目录。构建器复制 SDK 至临时目录并复用只读编译器，签名 ACPU 后逐字节核对签名包中的应用正文，保存 ELF、map、原始应用、签名应用、构建日志和 SHA-256 清单。构建和离线解码均不访问设备。

```sh
~/.hs-fbb/venv/bin/python3 tools/ws63_audio/hi3372_peer/build.py \
  ../hi3372/headset artifacts/ws63-audio/hi3372-peer-rebuild -j 12
nm -S artifacts/ws63-audio/hi3372-peer-rebuild/application.elf | rg ' hi3372_pcm_record$'
python3 tools/ws63_audio/hi3372_peer/read_record.py /path/to/full-record.bin
```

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

`observe_309.py` 仅操作 WS63 23121309，要求已有本轮 `flash309/metadata.json` 和整段读回的 `readback309/result.json`。运行前应确认 Hi3372 已安装经过核对的发现候选，309 已结束上一轮活动。工具通过原有调试器对 309 施加一次 nRESET，在独立的 115200 串口保存复位前后原始数据，随后观察 30 秒。输入为该实验目录和一个全新的输出目录。需要 pyserial、本机 hs-openocd、309 串口及 J-Link。每轮保存原始 UART、复位日志、主机时间与哈希。遇到适用的 SDK 启动广播请求时原子写入 `announce-request.json` 供 Hi3372 协同启动。实际广播使能与跨板收到的地址和字节仍分别核查。该命令不烧写固件。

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
