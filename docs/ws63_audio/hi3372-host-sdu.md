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

## 单播成员及本地 DLI 路径的控制边界

2026-12-05，核对同一组 `demo_bmic_rx` 归档。Hi3372 的标准 AS 客户端对象在 `sle_as_asmc_operation_result_callback` 的相应分支调用 `sle_iso_set_group_param_v1`。`sle_as_iso_label_report_cbk` 在成员标识到达后调用 `sle_iso_create_member_connection`。服务端有对端建链请求和 `sle_iso_connect_response`。客户端和服务端分别配置本地数据路径。G/T 角色、音源/音宿和 Host 数据方向要分别记录。当前发现应用没有启动这条音频建链链路。

| 本机指令与规范 | 实现与验收要求 |
|---|---|
| `sle_srv_isom.c.obj:sle_iso_get_link_hdl+0x18/+0x2e` 分别查组、查成员，+0x3e/+0x46 分别写 16 位组/成员句柄。`get_group_node_by_conn_id` 检查组 ID、连接类型、组中存在父连接，随后 `get_member_info` 按成员 ID 查找 | 用同一条真实成员建立记录中的父连接、类型、组及成员 ID。先在单对单会话核对，分别保存完整句柄。这个查询本身没有鉴权，也没有报告 Host 路径或音频状态 |
| `ssf_as_client.c.obj:sle_bind_member_hdl_to_ep_info+0x40` 调用上述查询。+0x64 后读取成员结果的低字节并放入其私有端点信息 | 从截断的私有字段无法恢复完整的 DLI 成员句柄。公开 TWS 绑定事件还缺少 PCM 单播连接和数据路径身份 |
| T/XS 10003 §8.10.13、§8.10.14 定义本地 0x280D／0x280E。方向 0 为 Host→Controller，1 为 Controller→Host。0x280D 的路径 ID 0 为 DLI | 同一块板双向传输要分别完成输入和输出路径。对端也按自己的数据方向配置。提供同代的真实本地 DLI 编码配置，保留其编码、控制器时延和参数。不能从 AS 的 PCM 能力编号单独确定 Controller 的编码号 |
| `ssf_as_server.c.obj:sle_as_server_switch_data_path+0xa2…0xc2` 使用 24 B 模板，字节 0、1 是 00 01。内部 +0x120 只准备前三个调用参数。`sle_srv_isom.c.obj:sle_iso_set_data_path+0x60…0x94` 搬运配置字段，`gle_aa_iso_con_ui.c.obj:gle_aa_iso_set_data_path+0x20…0x2c` 把方向和路径 ID 写入命令偏移 2、3 | 该服务端分支选择输入方向的供应商路径 1。它本身无法证明主机可用路径 0。适配器 `pcm_path.c` 通过原厂建路、撤路入口分别选择本地已协商的方向，固定请求 DLI 路径 0。指令执行状态仍需原厂异步事件 |
| `sle_srv_isom.c.obj:btsrv_handle_sle_iso_connection_msg+0x31e/+0x330` 选择全局表第 8/9 槽，成功经 +0x3d8/+0x3e8→+0x40e 带回组、类型、父连接/成员、方向、状态。失败经 +0x340 可能只有方向和错误码，身份指针为 NULL。完成中没有路径 ID 或本地事务代次 | 单一 AS 所有者按序保留真实请求和原始回调。匹配代次、操作、方向、成员身份并复查原厂句柄后才发布 READY/REMOVED。匿名失败留待原所有者故障隔离；禁止把它记入任意成员，或者清空仍可能在途的资源 |
| `subprocess_iso.c.obj:sle_iso_set_data_path_cbk+0x04` 遇到错误即返回，+0x34…+0x42 调上级钩子时把第四个参数改为常量 1 | 单凭 BGS 钩子无法确认本地 RX 方向、原始错误及 DLI 路径。接入点是已有单一 ISO owner 的原始第 8/9 槽，需在转发时携带属于该操作的记录。原表仅有一份，单独注册数据回调会覆盖其他协议事件 |

`sdu/pcm_path.c` 将两方向的配置/移除、暂存的本地安装身份与 ICB 绑定连接起来。建路请求被接受时，新记录仍在 SETTING。取消后即使随后收到成功，也只允许撤销，不允许启用 PCM；对端复位和超时仍须由连接所有者确认整个旧成员和事件队列静止。标准端点状态、DLI 方向确认和真机 0xa4 数据属于三个独立观测点。当前 AS 默认入口没有发起真实 OPEN，没有完成编解码号与 Controller 配置的实板核实，不发布 PCM 能力。双向 PCM、STOP 后复用和无线互通仍需实板验证。

重现所用归档、对象 SHA、对象反汇编及命令在 `artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/manifest.json` 及其同目录。SDK/RV32 构建使用工具 README 中的命令，增加 `check_link.py --paths` 核对最终指令实际调用的路由。软件测试输入使用人工设置的 codec 与句柄，未将其作为产品候选参数。

## 标准端点接入纯 PCM 提交与接收

组合构建 `--ssap-db --host-sdu` 在同一个 AS 所有者上使用 `hi3372_pcm_config_route`。SSF 方法回调属于 SDK 的 device 标识域，底层 ISO 使用的是父连接标识。`libsle_service.a:ssf_ssaps_cbk.c.obj:bs_ssaps_call_method_request_cbk+0x18` 使用 `sle_get_device_id_by_conn_id` 转换。其 `ssf_device.c.obj` 实现在 +0x22 读取 16 位设备标识，查找失败返回 0xffff。两对象的 SHA-256 分别为 `e9a09f62b8fc1c32c4a5bd9d9194ec47ea6c876641158ee79b185aa693c50c74` 和 `45ab987b414175b20eb3c1c960c414c8f0dfb43248efef541f09c9df5bebae16`。

- AP1 只有在鉴权授权有效、匹配同一设备与连接代次、端点已关联且进入源发送状态时，周期发生器才能调用 `hi3372_pcm_media_submit`。对源端点已有待处理的 STOP／RELEASE 时拒绝新帧。适用于类型 0 的成员路径，这个值在已核查镜像中总走成员查找。只接受单段 320 B 格式。`gle_tx_icb_data_len_get` 在当前原厂分段器中作为单片有效字节容量，`gle_tx_icb_data_num_get` 读取可用额度。正数允许做一次提交尝试。该快照没有预留 credit，最终检查和扣还仍属原厂 FSM。收到本地背压后仍须按周期及期限处理。
- 原厂 `sle_iso_send_data+0x46…0x68` 将调用者提供的 16 位周期包序号、长度和纯 PCM 放入原厂内存。`gle_hci_iso_data_send2tl+0x34/+0x50/+0x84/+0x88` 把这个序号写入 DLI 类型字节之后的偏移 4、5。到达 `sapi_gle_iso_send_data` 的成功返回只计为 SDK 接受。资源退休、Controller 结果、对端正式交付及消费各需独立证据。给对端核验的是 DLI 包序号和 320 B 内容，空口组内 SDU 编号另属其作用域。
- AP2 由正式方法进入 `audio_as_owner_channel_take` 的 START 工作后，后端调用 `hi3372_pcm_media_sink_start`。它检查实际事务 epoch、接收方向、设备及成员身份，建立任务上下文的有界 `offer`。所有者随后须按真实结果完成事务、发送标准结果。只有从 HCI 任务收到合法的 0xa4 完整包后才有一次 PCM 交付。
- 收发执行都依赖实时安全状态。SSF 所有者从当前连接的安全事件提供授权状态。Host 容量不足、DLI 分片、未证实的 Controller codec、旧会话回调和停止后复用由相应里程碑另行验收。

完整 SDK 的可复现构建、主机测试和最终 ELF 调用检查见工具 README。在实板收到标准方法、正常建链与原始路径完成前还不能触发业务收发。验证对端需要自身完成相同 PCM 配置、加密状态、对应方向路径和 START，再在正式回调核对序号、逐字节内容及实际消费。

## 方格 Hi3372 的 ACB 建链参数从哪里来

适用镜像为 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-discover-309-r1/` 中的 r7。签名 SHA-256 为 `4de5f201b56678b218af8531f6695e86d632f067d9382c0952f102452b4d94f9`，ELF 为 `ca9b27ddb0381dbbf77ec54a7466ee938574d988288fc40d919d731eb2578372`。该目录的 manifest 固定了耳机 SDK 的 `libbth_gle.a`、BT 镜像，以及构建中使用的麦克风 SDK 连接管理头文件。

| 入口 | 源码或已链接指令中的行为 |
|---|---|
| `peer.c:start_seek` | 初始主动发现设置 1M、查询间隔和窗口各 800。发现停止后，应用凭选中的公开地址调用 `sle_connect_remote_device`。该调用另有一套建链参数。 |
| `gle_hci_connect_param_init@7010ea00` | Host RAM 对象 `g_hci_connect_param` 的 27 B 初值由多个小端存储指令写入。过滤策略为 0，GT 协商字节为 1，initiate_phys 为 1，建链扫描间隔／窗口均为 32，最小／最大周期均为 100，监督超时为 508。数值为程序初始化时的原始计数。 |
| `bs_get_default_conn_param@7012d78a` | 产品层可按最大连接数选择 14 B 表项。签名应用的偏移 `0x117876` 起依次为 1v2、1v4、1v8，对应最小／最大周期 80/80、320/320、640/640，扫描间隔／窗口均 32，超时均 508。产品层再按工作角色写 GT 值 2 或 3。`bs_set_default_all_param@7012e252` 会调用公开 setter。该产品分支在本轮是否执行，现有回调无记录。 |
| `gle_access_link_establish_request@70110f68` | 默认分支在 `70110fa8` 调用 getter、复制 27 B，填入指定对端，在 `70110fec` 调用 HCI 发送。版本核查可沿公开 setter `70121fe4`、13 B 内部请求及 `gle_set_hci_default_connect_param@7010eabe` 的逐字段映射复算。实际下交值仍需在当前事务中取证。 |

T/XS 10003-2025 §8.4.1 对 0x1401 的查询间隔、窗口及事件组周期规定 0.125 ms 单位，超时单位为 10 ms。Hi3372 头文件 `sle_device_discovery.h` 对某些广播参数结构的连接间隔另写 0.25 ms；`sle_connection_manager.h` 的默认连接结构对此未注明单位。上表保留本库原始计数。可用已解码的同版 DLI 请求确认字段对应关系后换算。§9.1.14 的 0x0015 成功完成事件提供实际 G/T、事件组周期、T 节点延迟及超时。连接扫描窗口属于发起方查询参数。

在 `hi3372-peer-air-server-ssap-20261205-r1` 的单次窗口里，两板上报连接回调后均以 `0x1c` 断开。Hi3372 指定公开头定义其为 `SLE_ESTABLISH_CONNECT_FAIL`。方格端 `observed-3372/services.json` 的 Exchange 状态为 2、配对和发现均未开始。309 的 `observe/23121309.uart.bin` 记录其申请值 80、500。方格 `connection.bin` 仅记录连接句柄、对端、连接／配对状态与断开原因；当轮未取得实际周期、窗口或 G/T。该原因码的粒度不足以定位到某个时间参数。

后续可在方格已退休的观察窗口读取 getter `7010eb22` 所指配置的非敏感字段。匹配本 ELF 时，过滤策略取 `60005ed8` 处 1 B，GT、PHY、扫描间隔／窗口及最小／最大周期取 `60005ee1` 起 10 B，超时取 `60005eed` 起 2 B。此读数表明读数时刻的 Host 默认值。若需证明本次生效值，在建链阶段按同一代次和句柄有界保存命令与对应完成事件，离线解码。实际库 `sle_srv_cm.c.obj:sle_get_connect_role` 依句柄查活动列表，只拷出一字节角色；可以在后续固件的活动窗口使用。`connect_param_update_cb` 的成功回调给出更新后的 `interval/latency/supervision`，触发条件是参数更新。本轮连接状态回调没有这些字段。

以下命令从仓库根目录复核上述 ELF 的静态证据。

```sh
a=artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-discover-309-r1
od=../hi3372/headset/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin/llvm-objdump
sha256sum "$a/application_signed.bin" "$a/application.elf"
"$od" -d --no-show-raw-insn --start-address=0x7010ea00 --stop-address=0x7010eb30 "$a/application.elf"
"$od" -d --no-show-raw-insn --start-address=0x70110f68 --stop-address=0x7011100c "$a/application.elf"
od -An -tx1 -j $((0x117876)) -N 42 "$a/application_signed.bin"
```

### 2026-12-13 单音宿 START 的 SSF 应答边界

`sdu/pcm_media.c::hi3372_pcm_media_start_respond` 将原厂 SSF request_id、实例和
设备标识与本地 AP2、同代路径和实际成员绑定。先让 AS 方法所有者做准入，成功时
只取这次排队的 START，RX 确认且绑定成功后调用原厂响应函数。响应未入队则锁定
故障并停止接受新 SDU，保留待清退的引用。对重复请求或路径不可用发送拒绝。
本地成功入队不作为对端已收到应答或完成 START 的证据。

`artifacts/ws63-audio/hi3372-sink-start-owner-20261213/` 内的 host.sh、host-test.log
覆盖原生命周期、正常 START、无 RX 和响应失败。实际运行共享 AS、路径、0xa4
分发和测试回调，原厂传输、鉴权决策、远端音宿已就绪和底层静止均由夹具提供。
build.sh、start-link.json 核对 SDK ELF a2dcd1a7… 及签名 b5fdadc1…。
本次只在离线 SSF/Host SDU 构建保留入口，未烧录。当前 309 配组对照不发 START。
实板需将实际 0605 服务和方法接入现有注册所有者，取代测试中的音源就绪决定，
补两端音宿发现与真实传输和数字消费。不得仅凭上述 SDK 调用关系判双向通过。

### 2026-12-13 方格媒体首次部署，固定 ACPU 版本的指令证据

仅适用于 2313639a 方格 G，ELF 5de888cdcbbcb09fb98d609871dbfb540c4cb05872d2f5c2faa57b9605894b43，
签名应用 40540d94…，bmic 79ff4ed4…。证据目录
`artifacts/ws63-audio/hi3372-native-media-20261213/`。
在目录下使用 SDK 自带 llvm-objdump 与 readelf 检查。

```sh
readelf -sW fangge/application.elf
llvm-objdump -d --disassemble-symbols=hci_tl_recv_data_buff_gle_icb,hci_tl_recv_data_buff fangge/application.elf
llvm-objdump -d --start-address=0x700f14c6 --stop-address=0x700f14dc fangge/application.elf
llvm-objdump -d --disassemble-symbols=hi3372_peer_run_open,hi3372_local_duplex,hi3372_pcm_media_sink_start,hi3372_pcm_media_submit,hi3372_local_stop,__wrap_hci_tl_gle_recv_icb_data_proc fangge/application.elf
```

- `icb-dispatch.asm` 的 0x700f05bc 比较 164，0x700f05f0 调用 0x700f13cc。
  此处先检查原厂可投递条件。0x700f13d8 与 0x700f13e0 的 LUI/ADDI
  在 a1 构造 (458840 << 12) + 1504 = 0x700585e0，实际对应 ICB wrapper。
  `icb-outlined.asm` 的 0x700f14c6 不改写 a1。a2 则为 (458971 << 12) − 1640 =
  0x700da998，对应 fsm_free。0x700f13e8 调 FSM。仅在签名二进制里搜索
  小端函数指针找不到这项分派。原 6 B 空入口继续保留在 0x7006e550。
- `linked-media.asm` 的 0x7005a146 调用同一应用任务的 duplex，0x7005d2a6 调
  音宿校验，0x70057f84 调用 bind，0x7005d46c 调用 media_submit，
  0x70058186 调用原厂 sle_iso_send_data。见 linked-media-check.log。
- 仅为最终链接结果。能否走到调度、成员合法性、PB、TS、状态和长度门槛，
  需另读实板记录。首次匹配的 16 B 前缀来自 DLI，不能作为 RF 报文。
