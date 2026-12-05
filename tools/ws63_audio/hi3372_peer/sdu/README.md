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
