# Hi3372 demo_bmic_rx 的 Host PCM 数据入口

2026-12-05 在 headset SDK 的 `demo_bmic_rx` ACPU 上核查。实际产品的 **0xa4 同步单播 Host RX 在 ICB 空处理函数处停止**。独立 SDK 链接验证可保留原厂 TX；现有发现固件仍未形成双向 PCM。启用本次 RX 修正须由真实协商取得成员、流代次、Host 路径和格式。

## 对 65bb9020 的更正

先前审计从 `libbth_gle.a` 的接收函数追到了服务回调，忽略了最终产品选择的 DLI 类型分发器。该链的指令和 PB 投影证据保留，适用路径已缩小。T/XS 10003-2025 表1将 0xa4 定义为同步单播、0xa5 定义为异步组播。以下按方向分开。

| 方向 | 实际入口和结果 |
|---|---|
| Host → Controller | `gle_hci_iso_data_send2tl` 将常量 0xa4 写到 DLI 类型处。独立强引用配置已链接，r3 没有使用或发送该数据 |
| Controller → Host，0xa4 | 实际 `libbt_all.a:hci_core_ram.c.obj:hci_tl_recv_data_buff` 从缓冲读取类型并推进游标；比较 164 后在 +0xcc 调用 `hci_tl_recv_data_buff_gle_icb`。它向原厂 FSM 投递 `hci_tl_gle_recv_icb_data_proc`。固定 `libbth_gle.a:gle_hci_data.c.obj` 的这个函数仅入栈、设栈帧、返回。这是库存 ACPU 接收路径首次确定的空处理点 |
| Controller → Host，0xa5 | 同一个分发器在 +0xa0 调用 `hci_tl_recv_data_buff_gle_imb`，这里安装 `hci_tl_gle_recv_imb_data_proc`。下文的去头和 PB 投影属于这条链。另一个库对象中的 `recv_hci_data_buff_gle_iso` 未进入所检产品 ELF |

首次尝试的 `--wrap=...imb_data_proc` 配置在 `hi3372-host-sdu-20261205-r1/standalone/`，SDK 构建成功，最终 ELF 证实它拦在 0xa5。这份反例保留；该固件未用于互通或板测。

正确的专用配置只接管 **0xa4 的 FSM 事件**。匹配已授权的成员时，在原去头位置之前验证无时间戳、完整 PB、DLI 长度及 RFU、SDU 状态、320 B SDU 长度与单调的 16 位包序号。把精确的 PCM 视图交给原厂 FSM 任务中的非阻塞消费者。状态错误、分片、重复、迟到、STOP 和背压均有独立账目。非匹配成员走该版本空的原函数；0xa5 与其余类型保持各自的原厂分发。这个候选尚缺运行中真实的 START 绑定和跨板交付。[接入、构建与验证说明](../../tools/ws63_audio/hi3372_peer/sdu/README.md)

内存归属另核查 `libbg_common.a:bg_stack_fsm.c.obj`。原厂 ICB 生产者将正常处理函数、取消函数 `fsm_free`、缓冲与事件标志分别入队。正常调度时 `schedule_loop` +0x58 至 +0x7c 选取正常处理或异常清理中的一个，将事件数据作为 a2 传入。排队取消/入队失败仍由原厂清理。`fsm_free` 将 a2 交给 `btos_free`。新入口借用至回调结束，对收到的每个非空事件使用这同一个释放函数一次；本地在途标记覆盖原缓冲释放。这个结论须与该版本的空 ICB 函数、DLI 分发器和 FSM 库共同使用。

## 固定输入与结果

| 输入或验证 | 结果 |
|---|---|
| SDK 原始 Host 库 `interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx/libbth_gle.a` | SHA-256 `b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780` |
| 同目录 `libsle_service.a` | SHA-256 `cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d` |
| 候选 r3 的 `application.elf` | SHA-256 `8c67a5474294b33e791a76e7fa06429569ea1610702aad9c56486385dd27d9e3`。已链接 RX 解头、Host 交付、服务回调。发送函数未被引用，已由链接器裁剪 |
| 独立 SDK 链接验证 | 在已构建的原厂 `demo_bmic_rx` 完整应用上仅增加 `-Wl,--undefined=sle_iso_send_data`，另存 ELF/map。原版发送函数、SAPI、GLE 任务、HCI 分片至发送出口全部解析。未执行这个 ELF |
| 指令运行尝试 | 另取未修改的原厂 DLI 解码器，给出四种 PB 的输入。现有 WS63 QEMU 模型在第一个输入执行到 `c.zext.h a5,a5`（0x93bc）即触发非法指令，未产生解码测试结果。单独保留 `model-check/result.txt` 和 `interrupts.log` |
| 实板数据面 | 本次审计未操作设备。上述目标均没有因此取得与 309 的 PCM 收发、输送率或数字消费结果 |

各对象哈希、指令、重定位及 r3 的实际地址在 `artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/manifest.json` 和同目录的 `*.asm`、`*.rel`。独立链接保存于 `sdk-link-only.json`、`sdk-link-only.log`、ELF/map。r3 的固件和原始 manifest 在 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/candidate-r3/`。下列地址带加号时均相对指定的原始对象函数起点。

## 应用与所有者

公开 `protocol/bt/host/include/sle/sle_service/ssf_as.h` 中的音频流回调报告能力、配置、状态和 TWS 声道绑定。绑定参数在 `ssf_as_stru.h` 中为 `channel`、`member_hdl`。SDK 定义了 codec ID 0，`codec_data_param_t` 的唯一公开成员为 `l2hc_codec`。这些类型没有给出 PCM 的完整 SDU 提交与交付，也没有给出与当前 WS63 单播流对应的完整 group/member 身份。

在 `sle_srv_isom.c.obj`，`sle_iso_register_callbacks` 将 44 B 复制进单一的 `g_btsrv_sle_iso_cbks`。对 `ssf_as_client.c.obj`、`ssf_as_server.c.obj`、`subprocess_iso.c.obj` 的重定位表核查表明它们均有这个注册入口。应在实际产品所选角色的现有协议所有者中接入，另注册一张只含数据回调的表会覆盖整张表。注册来源的存在不能证明三个注册过程在同次启动中执行。

## 发送

`sle_srv_isom.c.obj:sle_iso_send_data` 读取四个参数。公开头缺少此原型。此处为该库版本的二进制观测，用于逐字段比对。

| 参数 | 对象内动作 |
|---|---|
| a0、a1 | a0 做类型范围检查，a1 进入打包区的 group ID 字段。a0 与 a1 的次序和下方 RX 回调不同 |
| a2 | 提取偏移 0 的 16 位连接标识、偏移 2 的 8 位成员标识 |
| a3 | 偏移 0 的 16 位字段随包转发，偏移 2 为本次字节数，偏移 4 为源指针。按 9 B 内部信息加数据长度分配，复制字节后交给 `sapi_gle_iso_send_data` |

完整 SDK 链接可追至 `gle_iso_send_data_handle → gle_aa_iso_send_data → gle_hci_internal_imb_data_send → gle_hci_iso_data_send2tl`。在 `gle_hci_internal_imb_data_send` 的成员分支，会查组、查成员并检查状态值 6，随后才传入控制器句柄。失败分支释放待发缓冲。后续在 `gle_hci_iso_data_send2tl` 查询可用 credit 与分片容量，生成类型 0xa4 的 DLI 数据报并调用 `hci_data_send`。首片或整包的 PB 由长度/容量比较计算，后续片另选 PB。这个路径保留原厂 credit 与内存所有权。在投递 SAPI 成功时，仅能记入本地接受。

## 原始 IMB 接收链中的信息投影

T/XS 10003-2025 §7.5 图6区分 DLI 的 PB、包序号、SDU 总长度与包状态，周期适配无时间戳。完整、首、中、末四种 PB 为 0、1、2、3。这里讨论的是 Host–Controller 的 DLI，空口分段与 §7.3.3 的适配头须另查。

1. `gle_hci_imb_data.c.obj:gle_hci_recv_imb_data_header_decode` 检查缓冲中的外层长度，+0x3e 提取句柄高字节 bits 5:4 的 PB，+0x46 保留 12 位句柄，+0x4c 取两字节包序号。当前函数没有向调用者提供 DLI 头后半部分的 SDU 总长度和包状态，也没有按时间戳位选择变长头。随后 `hci_tl_gle_recv_imb_data_proc` 对此路径移除 8 B。对端即使发来长度为 320 的数据，单从这一长度仍无法区分合法完整帧和错误状态。
2. `gle_hci_imb_data_recv` 将 PB 存入接收对象 +4，包序号写入 +7，缓冲指针写入 +15。注册链为 `sapi_gle_iso_init → gle_aa_iso_member_data_handler_reg → gle_hci_reg_imb_data_handler → gle_hci_reg_imb_data_handler_core`。所注册的 `sapi_gle_iso_recv_data` 将原对象和 `gle_iso_recv_data_handle` 函数指针交给 FSM 任务，入队失败时释放两个对象。
3. `gle_isom_core.c.obj:gle_iso_recv_data_handle` 取得组/成员，在 +0x7c 至 +0xe0 以缓冲实际剩余长度分配并复制，+0xd0 读取包序号。此条成功路径没有使用 PB 或按序号集齐分段，每个输入对象生成一个服务接收事件，然后释放临时对象。上层已经失去了判断该次复制是否只含一片的依据。
4. `sle_srv_isom.c.obj:btsrv_handle_sle_iso_connection_msg` 消息表的索引 8 指向 `.LBB27_25`。+0x2da 至 +0x31a 构造临时连接/成员、序号/长度/数据结构，经 `g_btsrv_sle_iso_cbks+0x14` 调用。这个接口可以借用本次缓冲，但无法从回调参数恢复 PB 和原始收包状态。

## 可维护的接入边界

既有 AS 服务须先在所选单播方向完成真实 PCM 配置、OPEN、START 和 Host 数据路径安装，从其完成事件绑定带代次的连接、组及成员，同时保留 STOP/RELEASE 所有者。发送仅接受这个绑定，沿原厂函数复制纯 PCM。接收在 **ICB** 正常分发器检查 PB、状态、SDU 总长度、序号、本次句柄及协商上限。当前只接收完整单段；以后支持分片须增加有界重组与超时。重新建立前必须先静止旧接收和回调，再启用新代次。

如果首轮只启用完整且无时间戳的周期 DLI，要同时证明实际路径、每方向单包容量和每包的 PB、状态、声明长度。此时可明确拒绝分段和不支持的变体，以后再扩展。不能以低于某个固定字节数作为完整性判据。目前 r3 没有这些协商完成证据。下一次实板可先独立核对鉴权、标准 PCM 属性协商、所选方向的 OPEN 响应与数据路径确认，随后在这个唯一接入点取证。GT-TE、RF 和 WS63 正式 PCM 的跨板证据独立记录。

## 复核命令

在 SDK 主目录 `headset` 下使用其自带的 BiSheng 25.09.1，不需写入 SDK 或设备。

```sh
sdk=$PWD
bin=$sdk/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin
libs=$sdk/interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx
tmp=$(mktemp -d)
cd "$tmp" || exit 1
sha256sum "$libs/libbth_gle.a" "$libs/libsle_service.a"
"$bin/llvm-ar" x "$libs/libbth_gle.a" gle_hci_imb_data.c.obj sapi_gle_isom_inner.c.obj gle_isom_core.c.obj sle_srv_isom.c.obj
"$bin/llvm-objdump" -dr gle_hci_imb_data.c.obj
"$bin/llvm-objdump" -dr sapi_gle_isom_inner.c.obj
"$bin/llvm-objdump" -dr gle_isom_core.c.obj
"$bin/llvm-readelf" -rW sle_srv_isom.c.obj
```
