# Hi3372 PCM 互通工具

此处适配 Hi3372 headset SDK 的 `demo_bmic_rx`。当前冻结的 r3 是发现阶段的 ACPU 候选。蓝牙及 DSP 镜像沿用板上版本，所有协议结果按所到达的接口分别记录。

## 构建和输入

在 WS63 仓库根目录运行。依赖 headset SDK、SDK 的 BiSheng 工具链和 Python 环境、rsync、CMake、make、ccache，以及 SDK 随附的应用签名工具。指定尚不存在的输出目录。构建器复制 SDK 至临时目录并复用只读编译器，签名 ACPU 后逐字节核对签名包中的应用正文，保存 ELF、map、原始应用、签名应用、构建日志和 SHA-256 清单。构建和离线解码均不访问设备。

```sh
~/.hs-fbb/venv/bin/python3 tools/ws63_audio/hi3372_peer/build.py \
  ../hi3372/headset artifacts/ws63-audio/hi3372-peer-rebuild -j 12
nm -S artifacts/ws63-audio/hi3372-peer-rebuild/application.elf | rg ' hi3372_pcm_record$'
python3 tools/ws63_audio/hi3372_peer/read_record.py /path/to/full-record.bin
```

## 实板发现入口

实验人员先让已核对身份的 WS63 开启广播，再让已部署候选的 Hi3372 正常启动。ACPU 由原应用任务初始化唯一的 BMIC/BGS 无线所有者，配置 RX 角色并注册 SDK 工作状态、配对模式状态和广播结果回调。临时 SDK 副本中的原 LiveMic UX 无线所有者在取得资源前返回错误。候选收到栈初始化和 2.4 GHz 使能回调后，以原厂 `bs_central_start_pair` 进入可配对扫描。同步接受后观察两秒并请求停止。本程序不确认地址、不建立绑定、不提交音频。设备或 SDK 底层默认的扫描筛选仍可能影响报告。

扫描结果记录来自实际 SDK 回调，按地址类型、原始 SDK 地址、事件、长度和字节去重。最多保留 8 种记录以及重复、非法和溢出计数。活动窗口内无逐包 UART 输出。可以在退出后通过 `AT+PCMSEEK?` 读结果，也可按 ELF 符号只读取得整个 `hi3372_pcm_record`。版本 1 为 2236 字节，23 个 32 位小端字段之后是 8 个 268 字节槽。解码器复用现有公开信息 TLV 独立解析器，并保留每槽原字节。角色设置、回调注册、栈使能、扫描请求、扫描状态变化和实际接收记录分别核查。广播中宣告的音源、音宿和流用途须另经连接后的服务与格式协商验证。

`AT+PCMPROFILE` 查询 SSF 配置中记录的 codec 数量和属性。返回值、长度和未填写槽分别保留。记录中出现 codec ID 0 不能证明发送能力。SDK 的 stock 音频流配置联合体公开的是 L2HC 参数，本版 `ssf_as_get_codec_payload_len` 对 codec 0 返回 0x80006003。

## PCM 能力编码与主机边界测试

`capability.c` 复用 WS63 的 PCM 格式准入与 T/XS 30003 表 28 能力编码，为已安装的 0x101a 或 0x1020 只读属性准备不可变值，经本版 SDK 的 `bs_sle_ssaps_send_response` 回复。调用方负责实际实例、条目身份、鉴权、响应退休及会话生命周期。r3 未启用可运行的 PCM 后端，因此未注册这两个能力属性。主机测试用 SDK 公开原型替身截取最后一次回送，覆盖真实编码、事务错误、端点不匹配、授权和错误格式。运行命令如下。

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

`artifacts/ws63-audio/hi3372-peer-sdk-20261205` 存放 stock 构建日志和三次候选构建。r1 的通用 SSF discovery 缺少 `saf_cdsm_encode_adv_data`。r2 链入同版本 SAF 并调用通用 SSF enable 后仍有未解析符号，详见其 build.log。r3 经 stock BMIC/BGS 单一所有者完成 ACPU 构建与签名。其余未实际执行的阶段包括标准音频服务的实板读写验证、ISO 协商、正式 PCM 提交与接收、数字消费及资源退休，各阶段需分开验收。
