# Hi3372 单播 PCM 的 Host 接收入口

适用于固定 `demo_bmic_rx` SDK。数据方向为 Controller → Host。标准 DLI 类型分发器已经取走类型字节 0xa4，接收适配器在同一个 ICB FSM 任务处理 DLI 包。没有另外注册 ISO 回调表或常驻工作任务。本目录工具仅编译或读 ELF，不操作设备。

## 调用契约

AS 控制所有者在鉴权、OPEN、Host RX 数据路径安装、START 均实际完成后，将当前成员的 12 位 Controller handle 和一个新的非零本地代次传入 `hi3372_pcm_sdu_bind`，同时提供已协商格式和非阻塞 `offer`。连接标识与成员句柄不能互换。绑定仅接受 16 kHz、16 位有符号小端单声道、320 B/10 ms，以及一个本地接收成员。代次单调增加；耗尽后拒绝复用。

- `offer` 获得包序号、绑定代次与只读 PCM 视图。视图借用至返回。消费者必须立即拷贝或消费后返回 true。返回 false 的帧记为拒绝，之后同序号仍能再次提交。它未经过数字 sink 时不得计为播放。
- 只接收 PB=完整、不含时间戳、包状态=0、声明总长度和实际长度均正确的 SDU。优先级不改变 PCM。拒绝错误/丢失/预留状态、分片、重复、半区间以上反向序号及在途重入。允许前向跳号及 65535→0；包序号按会话计。status[0] 是观测到的原始状态，后续长度和序号校验仍可能失败。
- STOP 通过 `hi3372_pcm_sdu_stop` 阻止新提交，可以从 `offer` 内申请。老成员保持隔离，直至真实 Controller 路径已静止且原 HCI 队列中旧事件已排空，控制所有者才能调用 `hi3372_pcm_sdu_retired`。仍有借用或原缓冲尚在释放时返回 false。成功退休前禁止重绑定。更新参数需重新取得确认的绑定。
- 没有完成协商的产品保持零绑定。这个可选构建只安装 ICB 的分发入口；未被应用调用的 bind 等控制 API 会被链接器裁剪。之后的 AS 所有者必须实际引用、调用并记录其结果。这个模块不判断加密 MIC，不提供跨端时钟校准，也不服务其他 DLI 类型。

## 构建和检查

从 WS63 工程根目录运行。依赖本地 Hi3372 headset SDK、其自带的 BiSheng 25.09.1 工具链、Python 3，运行主机测试还需 C 编译器。

```sh
sdk=/home/sanchuanhehe/Documents/hispark/hi3372/headset
bin=$sdk/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin
out=artifacts/ws63-audio/hi3372-icb-replay
p=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
python3 "$p/build.py" "$sdk" "$out" --host-sdu
python3 "$p/sdu/check_link.py" "$out/application.elf" "$bin"
cc -std=c11 -Wall -Wextra -Werror -I"$audio/include" -I"$audio/tests/native_stubs" \
  "$p/sdu/pcm_sdu.c" "$p/sdu/test_pcm_sdu.c" -o /tmp/hi3372-test-pcm-sdu
/tmp/hi3372-test-pcm-sdu
```

输出目录须全新。构建输出签名 ACPU、ELF/map 和清单；验证脚本读最终 ELF 里两个真实生产者构造的 FSM 回调地址，向 stdout 输出 JSON。它会拒绝把接收器装在 0xa5 的 ELF。主机测试直接编译平台适配器，使用中断锁、原厂空 ICB 回调和释放函数夹具，校验非零游标、逐字节内容、所有权、停止、回绕、错误和拒绝。用非零输入验证 SDK/板端正式交付仍须实际完成 PCM 服务协商。

2026-12-05 软件结果保存在 `artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/`。保留首轮装在 0xa5 的 `standalone/` 反例。修正后 `icb-owner/check-link.json` 确认 0xa4 指向新接收器 0x70054dd4，0xa5 仍指向原厂处理函数 0x70114020。签名镜像 SHA-256 为 `af85eb5d7c1188cf921d6ad036dc5a5e7b19f542416764ca51fdb6004fc45d17`。另存仅保留四个控制 API 的完整 SDK 链接于 `icb-owner/api-link-only.json`。两种链接均未用于烧写或无线 PCM 测试。

[原厂分流、数据布局和释放依据](../../../../docs/ws63_audio/hi3372-host-sdu.md)
