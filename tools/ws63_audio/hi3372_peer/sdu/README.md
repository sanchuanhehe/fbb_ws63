# Hi3372 单播 PCM 的 Host 接收入口

适用于固定 `demo_bmic_rx` SDK。数据方向为 Controller → Host。标准 DLI 类型分发器已经取走类型字节 0xa4，接收适配器在同一个 ICB FSM 任务处理 DLI 包。没有另外注册 ISO 回调表或常驻工作任务。本目录工具仅编译或读 ELF，不操作设备。

## 调用契约

AS 控制所有者在鉴权、OPEN、Host RX 数据路径安装、START 均实际完成后，将当前成员的 12 位 Controller handle 和一个新的非零本地代次传入 `hi3372_pcm_sdu_bind`，同时提供已协商格式、非阻塞 `offer` 及已确认的本地 RX 路径记录。连接标识与成员句柄不能互换。绑定仅接受 16 kHz、16 位有符号小端单声道、320 B/10 ms，以及一个本地接收成员。代次单调增加；耗尽后拒绝复用。

- `offer` 获得包序号、绑定代次与只读 PCM 视图。视图借用至返回。消费者必须立即拷贝或消费后返回 true。返回 false 的帧记为拒绝，之后同序号仍能再次提交。它未经过数字 sink 时不得计为播放。
- 只接收 PB=完整、不含时间戳、包状态=0、声明总长度和实际长度均正确的 SDU。优先级不改变 PCM。拒绝错误/丢失/预留状态、分片、重复、半区间以上反向序号及在途重入。允许前向跳号及 65535→0；包序号按会话计。status[0] 是观测到的原始状态，后续长度和序号校验仍可能失败。
- STOP 通过 `hi3372_pcm_sdu_stop` 阻止新提交，可以从 `offer` 内申请。老成员保持隔离，直至真实 Controller 路径已静止且原 HCI 队列中旧事件已排空，控制所有者才能调用 `hi3372_pcm_sdu_retired`。仍有借用或原缓冲尚在释放时返回 false。成功退休前禁止重绑定。更新参数需重新取得确认的绑定。
- 没有完成协商的产品保持零绑定。本版可选构建安装 ICB 的分发入口，并保留本地建路、移除、取消及绑定入口以核对链接。发现应用启动时保持零绑定。这个模块不判断加密 MIC，不提供跨端时钟校准，也不服务其他 DLI 类型。

AS 所有者在完成真实连接建立、成员标识和端点协商后，为每一方向保留一份清零的 `hi3372_pcm_path`。所有操作与回调在同一所有者任务串行执行。

1. 用已建立的成员与本机核实的 Controller codec 配置调用 `hi3372_pcm_path_setup`。成功只表示原厂请求被接受。调用者分别持有 TX、RX 记录。
2. 在唯一 ISO 回调表第 8/9 槽将原始参数转给 `hi3372_pcm_path_result`，分别指定配置或删除。成功匹配后再次检查原厂组、成员句柄。原始失败缺少成员身份时返回 `UNATTRIBUTED_ERROR`，记录仍保留。相同成员路径只允许一个在途请求；同句柄重用前须由控制器所有者退休旧事件，回调本身没有代次字段。
3. 正常 START 才调用 `hi3372_pcm_sdu_bind`，它验证同代 RX READY 与实时成员句柄。会话取消时调用 `hi3372_pcm_path_cancel`；已经开始业务时还需 `hi3372_pcm_sdu_stop` 停止新接收。取消在途建路仍需处理迟到结果并清退。
4. 正常 STOP 保留关联。RELEASE 先停止并静止使用者，再调用 `hi3372_pcm_path_remove`，直至对应删除完成。必须等底层、排队事件和借用全部退休之后才释放/复用记录。未完成的安装/清理仍属原所有者，禁止用超时或错误直接清零状态。

## 构建和检查

对 `--tx-dispatch`，build.py 在签名之前执行 check_link.py，输出
dispatch-link.json。它逐项核对实际链接的单播状态分支、A4 转交、扣额度、
消息释放及 OS 释放入口。下列离线命令只读现有 ELF，不操作设备。

```sh
p=tools/ws63_audio/hi3372_peer
tools=../hi3372/headset/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin
elf=artifacts/ws63-audio/hi3372-icb-lifecycle-20261213/sdk/application.elf
python3 -B "$p/sdu/check_link.py" "$elf" "$tools" --native-media --first-tx --fault-group --tx-handoff --tx-dispatch
```

这个检查约束特定 SDK 的本机消息寿命。它不证实实际执行、空口结果或组删除。
若新版本指令不同，需要重新核实分支、地址和内存所有权。

从 WS63 工程根目录运行。依赖本地 Hi3372 headset SDK、其自带的 BiSheng 25.09.1 工具链、Python 3，运行主机测试还需 C 编译器。

```sh
sdk=/home/sanchuanhehe/Documents/hispark/hi3372/headset
bin=$sdk/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin
out=artifacts/ws63-audio/hi3372-icb-replay
p=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
python3 "$p/build.py" "$sdk" "$out" --host-sdu
python3 "$p/sdu/check_link.py" "$out/application.elf" "$bin" --paths
cc -std=c11 -Wall -Wextra -Werror -I"$audio/include" -I"$audio/tests/native_stubs" \
  "$p/sdu/pcm_path.c" "$p/sdu/pcm_sdu.c" "$p/sdu/test_pcm_sdu.c" -o /tmp/hi3372-test-pcm-sdu
/tmp/hi3372-test-pcm-sdu
```

输出目录须全新。构建输出签名 ACPU、ELF/map 和清单；验证脚本读最终 ELF 里两个真实生产者构造的 FSM 回调地址，向 stdout 输出 JSON。它会拒绝把接收器装在 0xa5 的 ELF。主机测试直接编译平台适配器，使用中断锁、原厂空 ICB 回调和释放函数夹具，校验非零游标、逐字节内容、所有权、停止、回绕、错误和拒绝。用非零输入验证 SDK/板端正式交付仍须实际完成 PCM 服务协商。

2026-12-05 软件结果保存在 `artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/`。保留首轮装在 0xa5 的 `standalone/` 反例。修正后 `icb-owner/check-link.json` 确认 0xa4 指向新接收器 0x70054dd4，0xa5 仍指向原厂处理函数 0x70114020。签名镜像 SHA-256 为 `af85eb5d7c1188cf921d6ad036dc5a5e7b19f542416764ca51fdb6004fc45d17`。另存仅保留四个控制 API 的完整 SDK 链接于 `icb-owner/api-link-only.json`。两种链接均未用于烧写或无线 PCM 测试。

[原厂分流、数据布局和释放依据](../../../../docs/ws63_audio/hi3372-host-sdu.md)

新增的 `dli-path-verified/` 为本地 DLI 路径候选。签名应用 SHA-256 为 `36665506706769edc71d36aab82be4465c39111b9254bfe307adce0b00748720`，ELF 为 `891b2b30155186f37e5edaab14cd6760e6a3e2cf026ac6cf40bfd71e8646621f`。最终 ICB 入口是 0x70055154，IMB 原厂入口是 0x70114098。该目录的 `check-link.json` 保存 7 个调用者的原厂/适配器直接调用证据。`host-sdu.log` 记录主机 ASan/UBSan 完整测试退出成功，原厂查询、请求接收及异步事件以夹具驱动。此候选硬件轮次为零，两个方向均无真实 OPEN、有效 PCM 或射频计数。

## 将标准 AS 端点接入 ICB

仅当 `--ssap-db --host-sdu` 同时开启时，`pcm_media.c` 才将标准流管理与本机数据路径连起来。源端处理远端就绪后调用 `audio_as_owner_source_started`，由已关联的周期发生器在 AS 所有者任务中调用 `hi3372_pcm_media_submit`。使用该连接当前的授权结果、己方 DLI 16 位序号及纯 PCM。返回值同时载有本地准入结果、实调的 SDK 状态以及 `accepted`。只有 `accepted` 为真，调用方才可记为原厂已复制并接受。

接收端在正常方法已接管同代 AP2 START 事务后，向 `hi3372_pcm_media_sink_start` 传入操作 epoch、原厂确认的 RX 路径和非阻塞的 PCM 消费入口。所有者在真实 sink 就绪后另行完成方法、启停和回收。再次 START 及迟到帧需有前一轮已静止、代次隔离的独立证据。

~~~sh
a=src/application/ws63/ws63_audio
p=tools/ws63_audio/hi3372_peer
sdk=../hi3372/headset
bin=$sdk/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin
out=artifacts/ws63-audio/hi3372-as-media-replay
python3 "$p/build.py" "$sdk" "$out" --ssap-db --host-sdu -j 6
python3 "$p/sdu/check_link.py" "$out/application.elf" "$bin" --media
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$sdk/include" -I"$sdk/protocol/bt/host/include/sle/sle_service" \
  -I"$sdk/include/middleware/services/bts/common" -I"$a/core" -I"$a/include" \
  -I"$p" -I"$p/ssap" -I"$a/tests/native_stubs" \
  "$p"/sdu/{pcm_media,pcm_sdu,pcm_path,test_pcm_media}.c \
  "$a"/core/{audio_pcm,audio_service_owner,audio_service_wire,audio_service_config}.c \
  -o /tmp/hi3372-test-pcm-media
ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-test-pcm-media
~~~

2026-12-05，`artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/as-media/` 中签名应用 SHA-256 为 `9b625db55476366ffefcf4b3912f2c72536e4a51deb0eb94dfc6f3e77826948b`，ELF 为 `eb7b1f0a9cb8c30215459ad6a71c235d4621c45e0f8ca79e80b57db8a6ffc97b`。应用集成入口分别位于 0x700569dc 和 0x70056810。`check-link.json` 核查 16 个调用者及两种 DLI RX 分流，`media-calls.asm` 保存实际指令。`host-media.log` 是主机运行结果，执行真实 AS 报文处理、配置、状态机、发送准入、ICB 检查及 PCM 回调。SDK 函数、路径/成员状态、无线传输和源启动确认均为夹具。当前该节点的实板轮次、正式交付、IQ 解码以及跨芯片内容关联均为零。

## 单音宿 START 事务

仅在原有 SSF、Host SDU 组合构建内，使用同一个已鉴权 AS 所有者和 RX 路径。
`hi3372_pcm_media_start_respond` 接收原厂 SSF 方法回调结构，检查实际 server、控制实例、
item、设备和连接代次。仅处理单个本地 AP2 的 START，其他请求仍由调用方处理。
调用方必须在串行的 BTS 任务中执行，并已经准备好可接收数据的 offer。
owner 拒绝与方法响应入队是两个结果，分别看 `ap_result` 与 `sdk_enqueue`。
若绑定后响应发送失败，阻止后续提交，保留路径和绑定直至正式静止。
不注册另一个 ISO 表，不从方法回调调用应用，不在 ISR 发送响应。

沿用上节 clang 编译行和 SDK 构建命令。追加以下离线命令，输出为通过断言或非零退出，
ELF 检查输出原厂分流和调用关系 JSON，不访问设备。

~~~sh
for case_name in start missing-rx enqueue-fail; do
  ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-test-pcm-media "$case_name" || exit 1
done
python3 "$p/sdu/check_link.py" "$out/application.elf" "$bin" --start-response
~~~

该链接检查只证明入口与被调函数存在。对外发布 0605、实际注册方法、用对端 START 应答
授权音源和双端正常清退仍需实板证据。当前建撤固件不含该独立组合入口。
