# 方格 Hi3372 DK 与 WS63 单播 PCM 互通记录

## 从 CONFIGURE 到原生 OPEN 的父连接准入

T/XS 30003 V1.1.0 §8.2.4 图 15 将开启数据通道的方法回执置于同步链路建立之前。T/XS 10003 V1.1.0 §8.10.3 同样区分 DLI `0x2803` 命令状态和成员实际建立完成。WS63 的 `audio_service_session_method()` 保留立即的 OPEN 方法应答，`ws63_service_channel.c::work_open()` 等待真实 LLCP `0x22` 后再推进通道。Hi3372 的独立 OPEN 客户端还需兑现这两种完成条件，等真实成员和本地数据路径建立完成才可 START。

第一轮复用已全区读回的方格 `ff6ec71d…`，309 启用 `--query-native-parent`。两端再次完成同一鉴权连接上的 AP1、AP2 配置。309 的 Host 任务随后用 `ws63_native_llcp_parent()` 实读 Controller。本地连接 0、ACB 0、代次 1、角色 T，父周期 100 个 125 µs tick（12.5 ms），两方向各占 8 tick，监督参数原始值 508，保护位 `0x0f00`，`map_pending=0`。此处 10 ms／320 B 来自正式会话配置，12.5 ms 来自真实 Controller。当前 WS63 原生调度准入要求 IOB 组周期是父周期的整数倍，10 ms 组无法从该结果通过。普通鉴权状态也不能代替当前保护路径需要的同代次安全所有权及材料确认。第一轮独立结果位于 `artifacts/ws63-audio/hi3372-peer-air-native-parent-20261206-r1/independent-native-parent-r1.json`。

方格 `--native-parent-10ms` 在正常连接前用原厂 `sle_default_connection_param_set()` 提出固定 80 tick，保存真实设置返回值并在实际连接回调后调用 `sle_get_connect_role()`。309 `--query-native-auth` 在已知对端的父连接建立后、被动 MTU 等待前归属原生鉴权所有者，由方格驱动原厂安全过程。确认依据是同代次本机安全回调、队列和材料封存。撤销后验证安全材料已清理，日志仅包含状态。该候选保持原有双 AP CONFIGURE 和 320 B 音频参数，用实际 Controller 快照判定 10 ms 是否生效。

| 候选 | 签名应用 SHA-256 | 构建证据 |
|---|---|---|
| 309 父连接快照 | `d1ff50c3b5771791b475b7ec77c2b7496363eebd01ac0183173521d5c5433361` | `artifacts/ws63-audio/build-fangge-native-parent-309-20261206-r1/driver-command.json` |
| 方格 80 tick 及真实角色 | `bb6160a74cc8dd8328479f8f84765b278f9fe3b7b3c0496a09cff05c7bdbfd14` | `artifacts/ws63-audio/hi3372-peer-sdk-20261206/native-parent-10ms-r1/manifest.json` |
| 309 被动原生鉴权 | `75a5378d520fd78d8aa9025a2767caa6f68a09afc8315babe9afae59e4918729` | `artifacts/ws63-audio/build-fangge-native-auth-309-20261206-r2/driver-command.json` |

第二轮独立判读通过。方格的原厂设置和角色读取均返回 0，实际为 G（本地连接 1）。309 为 T（本地连接 0），同代次 `QUERY_NATIVE_AUTH_ARMED` 记录 `enc=0 protection=0`。随后实际得到配对回调和鉴权回调，保护位 `0x0f00`，材料封存完成。AP1 和 AP2 均获原生成功应答，实际父周期为 80 tick（10 ms），两方向父占用仍各为 8 tick，`map_pending=0`。断链后 HCI 队列 33/33 执行退休，安全材料已清理，鉴权适配器无 fault。证据入口为 `artifacts/ws63-audio/hi3372-peer-air-native-auth-20261206-r1/independent-native-auth-r1.json`。使用 `python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <试验目录>` 离线复核任一轮。

第二轮方格通过 HSLink/OpenOCD 触发 PMU 复位进入 ROM，P2 使用原厂签名 RAM loader 烧录。写前和写后均比较应用范围 `[0x2d000,0x149000)` 共 1,163,264 B，写后 B4 SHA-256 为 `ff0ffca5d980afa09a944f733f0c8c875c1898969117cc555d1a08a759e046bb`，同一会话随后正常复位。309 在串口写入后由 OpenOCD 单独回读 `[0x230000,0x3b9000)` 共 1,609,728 B，SHA-256 为 `82edb8902b36592c7adea53a2f33bee63950f1bffa12cd8064695ef1e31333b2`。只使用方格和 WS63 309，E310 与 301/305 保持原状。两端保持已验证的候选，方格的前任恢复包与原厂备份仍留档。

软件证据包括两端 SDK 构建，WS63 主机 ASan／UBSan 1741 项，方格实际连接适配 C 的 ASan／UBSan 测试，以及 83 项 Python 测试。主机测试的原厂 API、时间和异步通知来自夹具。309 早期 r1 因控制固件与媒体路径共用的链接审计误报被拦截，保留了失败构建记录。r2 区分了被动原生查询与媒体链接审计，仍核对原厂调用、安全生命周期和封存清理路径。

按 `demo_bmic_rx/libbth_gle.a`（`b770a1dc…`）反汇编，`sle_iso_init_group()` 分配本地组与成员标签，`sle_iso_set_group_param_v1()` 走实际 DLI，`sle_iso_create_member_connection()` 最终调用 `sapi_gle_iso_establish_connections()`。相同目标的 `libsle_service.a::ssf_as_client` 流程在标签交付回调后才进入成员建立。`sle_iso_register_callbacks()` 的单一 44 B 表区分标签、成员状态及路径结果。`artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/sle_srv_isom.c.obj.asm` 保存 Host 调用证据。参考的音乐、通话组配置使用各自的原厂参数，仍需逐字段核对适用于 320 B PCM 的 QoS、成员方向、标签与句柄。现有 `hi3372_pcm_path` 适配只有在取得已建立的真实成员身份后才可接入唯一 ISO 回调表。两轮冻结的父连接检查均为一次 30 秒控制观察，源运行 0 秒、IQ 0 样本，不发 OPEN 或 ISO 命令。

### OPEN 前必须协调音频 QoS 标识与原生事件组

T/XS 30003 V1.1.0 表 6 的两项 QoS 标识分别指音频流映射到的事件组集合和事件组。方格当前 `peer_configure.c::configure_wire()` 为已验证的控制候选固定选择集合 1、组 1。WS63 `audio_ws63_pcm_proposal()` 将两项协商值写入 `0x22`，`audio_ws63_pcm_peer_supported()` 将收到的完整提案和该配置生成的期望提案逐字段核对（比较编码结果）。跨芯片候选需要从真实组分配和参数配置取这两项值，再用于两次 CONFIGURE。属性能力分组、AS QoS 集合、Host 成员标签、空口事件组和 Controller 连接句柄应分别记录。

| 环节 | 当前固定库指令证据 | 后续必须取得的运行证据 |
|---|---|---|
| 预留组 | `sle_srv_isom.c.obj::sle_iso_init_group+0x84–0xb4` 使用三位空闲池并加 8。`+0x124–0x136` 逐项写成员索引，`+0x198–0x1ac` 仅在正常返回分支写集合号。 | 同一连接代次下 `type=0,count=1` 的真实集合和成员。首个成员索引 0 应按 API 成功结果判断，不能用非零作为通用有效性判断。 |
| 配置组 | `gle_isom_core.c.obj::gle_iso_set_group_param_handle+0x84–0x9c` 将原请求的集合号传给 v1 构造器；`gle_aa_iso_con_ui.c.obj::gle_aa_ios_set_group_param_v1+0x22` 把该号写入命令偏移 0。`+0x128–0x144` 在单播分支发本机 DLI `0x2811`。 | 原生配置完成回调、与实配 QoS 一致的两个标识、实际 group/member 返回。v2 单播分支 `+0xea–0x106` 计算 `0x2801`；T/XS 10003 V1.1.0 §8.10.2 的标准固定参数命令号是 `0x2802`。三个入口各按自己的布局和时基验证。 |
| 创建链接 | `ssf_as_client.c.obj::sle_as_iso_label_report_cbk` 在真实标签回调上驱动创建；`sle_srv_isom.c.obj::sle_iso_create_member_connection` 调用 `sapi_gle_iso_establish_connections`。 | 方格成员建立完成和 309 实际收到的 `0x22` 能关联到同一条会话中的两个 AP。使用 309 的真实准入结果检查组身份、时序、PHY、长度和安全绑定。 |
| 清退组 | `sle_srv_isom.c.obj::sle_iso_deinit_group+0x26–0x66` 要求空闲组，在发送底层 deinit 前先删除本地组节点。 | 记录两侧真实删除完成。若提交底层 deinit 失败，保留原始组身份和故障，不能依靠查不到本地节点判退休。 |

这说明固定的集合 1 不能承接方格普通单播组分配的 8～10。成员索引到空口事件组的转换、两端实际 `0x22` 内容和此代 Controller 能否产生当前 WS63 调度配置，仍要由后续正常协议实验验证。对象、工具命令和完整 SHA-256 见 `artifacts/ws63-audio/hi3372-host-sdu-20261205-r1/manifest.json`。本节核对的是 `dbf10ebf` 对应原厂归档和源码，无新增硬件轮次。

WS63 已统一 `audio_service_wire.c` 与 `audio_ws63_profile.c` 的 QoS 范围检查。T/XS 10003 V1.1.0 §8.10.1 对集合号和组号均允许 `0x00–0xEF`。此前 SSAP 解码允许 0，PCM 准入却拒绝它，直接调用准入还能给出保留值。修复后 0 由配置状态确定是否有效，`0xF0–0xFF` 仍属保留值。双 AP 的两项 ID 必须一致、线上提案仍须与配置完全匹配。主机用 `(0,0)`、`(8,0)`、`(0xEF,0xEF)` 验证从已配置 AP 到提案的保真、错误组的拒绝及保留值失败时输出不变。此处 `(8,0)` 是协议字段测试向量，方格成员索引到空口事件组的对应仍待实测。

主机 ASan／UBSan 1741 项全部通过，记录见 `artifacts/ws63-audio/open-qos-identifiers-20261206-r1/host-test.log`。被动已鉴权控制 SDK 构建在 `artifacts/ws63-audio/build-fangge-open-qos-identifiers-309-20261206-r1/`，签名 SHA-256 `351035c6dd435640bfa0235f7d0cc897f066b621f55e0bdfdaab22ba3b10d21d`。加密周期 PCM BODY SDK 重建在 `artifacts/ws63-audio/build-body-open-qos-identifiers-node2-20261206-r2/`，签名 SHA-256 `aa98f51d3a3dc9374a813fd63a1a46e6698271c9a082c95abd6cb04998bf0849`。两个目录均有 `driver-command.json`。加密 BODY 的 r1 被旧链接审计拦截，因为编译器保留了 `configure_admit → audio_ws63_pcm_compatible_configuration → audio_ws63_pcm_configuration`。新审计逐段检查直接调用指令并记录实际路线，离线移除其中一段会失败。后续实板使用被动已鉴权控制候选，见下节。

### 真实 Host 单播集合接入双 AP CONFIGURE

方格 `--native-iso-group` 复用已鉴权的 10 ms 路径。在同一条连接的两个 AP 均通过能力筛选后，通过原厂 `sle_iso_init_group(0, 1, …)` 预留本地单播集合。最终 ELF 中，原厂的 `gle_iso_create_init_group_handle` 和 `gle_iso_create_deinit_group_handle` 仍驱动原有 Host 的创建和删除，各经一个有界观测 wrapper。用原厂输出集合和成员、Host 节点 `+0..3` 的身份和 `+16` 的第一个成员互证；无须跨任务保存原厂指针。配置的两次方法使用同一份集合／组标识。随后使用 `sle_iso_deinit_group()`，保留真实 Host 删除前后结果，以及无法确认时的故障状态。本阶段按计划将该成员标签用作将来提交给原厂 DLI 的事件组 ID，尚未执行 DLI 组参数设定。

证据入口为 `artifacts/ws63-audio/hi3372-peer-air-native-group-20261206-r1/`。两板签名应用 SHA-256 为方格 `c64054de0265888b963f5fcddbb2355b7f96bda53e6f1e7d01d5c5e1b4d2b338`，309 `351035c6dd435640bfa0235f7d0cc897f066b621f55e0bdfdaab22ba3b10d21d`。方格的 `manifest.json` 和 `iso-group-link.asm` 位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261206/native-iso-group-309-r2/`，首个 r1 的宏声明顺序导致编译失败，保留原始日志。当前源码的主机测试覆盖真实 C 所有权和异步确认逻辑，原厂调用由夹具提供。复现命令见 `tools/ws63_audio/hi3372_peer/README.md`，离线结果使用 `compare_native_parent.py` 的 `group` 字段，分别判两次实际 SSAP 报文和 Host 清退。

2026-12-06 一轮实板通过，方格 G／309 T。实际 Host 分配集合 8、成员 0，`init_rc=0`、`creates=1`、`host_new=1`。309 在同一条保护位 `0x0f00`、Controller 实读 80 tick（10 ms）的父连接上接收两条 `8/0` 配置，AP1 和 AP2 的回执分别为 `01 01 01 00` 和 `01 01 02 00`。方格 `deinit_rc=0`、`removes=1`、`host_gone=1`、`wrong=0`。断开后 309 的 TM、HCI 各 33/33 退休，私有安全材料已清理。观察 30.008 秒，源运行 0 秒，OPEN、Controller 成员、正式 PCM 及 IQ 均为 0。独立判据见同轮 `independent-native-group-r1.json`。

### 方格 Controller 集合参数和清退

`--native-controller-group` 在 G 角色、原厂分配集合且双 AP 的 CONFIGURE 均返回成功后，复用同一份 PCM QoS 调用方格 `sle_iso_set_group_param_v2`。本轮 G/T 两方向均为 320 B／10 ms、20 ms 传输期限、RTN 0。实板准入、命令请求、Controller 完成、Host 句柄发布和清退各自取证。请求未交接时由原有 Host 路径回收。已交接且缺少确认时保留故障状态，不强制清除原厂对象。

| 本机接口 | 证据与验证要求 |
|---|---|
| SDK ABI | 固定的 `demo_bmic_rx/libbth_gle.a` SHA-256 `b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780`。`sle_srv_isom.c.obj::gle_set_iso_group_param_v2+0x4c..0x80` 读取双向周期、期限和两个模式。成员记录的 QoS 指针位于 RV32 偏移 4，双向最大 SDU 为 LE16，RTN 各 1 B。 |
| Controller 请求 | `gle_aa_iso_con_ui.c.obj::gle_aa_ios_set_group_param_v2+0x18..0x68` 编排头和方向，`+0x78..0xba` 编排成员及其 QoS，`+0xea..0x106` 提交单播命令 `0x2801`。用只读 wrapper 复制本版原厂 Host 的 23 B 内部命令体。含第 14 字节的 profile 数，须与正式 DLI 标准字段单独核对，不能作为线上字节证据。 |
| 集合完成 | 绑定本版 44 B ISO 回调表的首槽。匹配当前集合、类型、成员数和成员标识，要求状态 0。并从原厂成功更新后的同一节点采集集合句柄及成员句柄，原厂节点指针不跨回调保存。该句柄表示 Controller 组配置结果，成员同步状态另行验证。 |
| 真正清退 | 已被 Controller 接受的集合走 `sle_iso_remove_group`，观察同一集合的 `0x2804` 请求、原厂完成回调和 Host 实际移除。此前仅 Host 预留的候选继续走 `sle_iso_deinit_group`。 |

候选签名 `6f65fb87db6beaf3ffcda77546332e8c25f74cb3014f440fdca5cefbceab513b`，ELF `af42f7cee8df7f67c902f012805e86fe199d281a6292461e5c6356771057658d`。SDK 构建和签名通过，9 个 ASan／UBSan 主机用例覆盖成功、错误角色、请求拒绝、无完成、外来完成、Controller 拒绝、错误成员、移除失败和未观察到 Host 退休。主机用例执行实际 C，回调、原厂原语和时钟由夹具模拟。SDK 清单及构建记录位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261206/native-controller-group-309-r1/`。

`f91f3fd6` 候选在方格 G／309 T 跑一轮，控制窗口 30.013 秒。方格 P2 对 `[0x2d000,0x14a000)` 的 1,167,360 B 写前、写后全读，写后 SHA-256 `f6dd398145e13fb4bdd7ca2c172369b9aeff665dd3dd1f4bc79d8293da28bdb6`，原厂下载器确认正常重启。309 在同一保护父连接上读得 80 tick、`0x0f00`、`map_pending=0`，接受 AP1 和 AP2 的真实 8/0 PCM 配置。方格请求返回 0，采得 23 B 内部命令体。组回调状态 4，成员数 0，未取得句柄。原厂移除了此前分配的 Host 节点，组删除命令未发出。Host `gle_iso_set_iog_param_cfm+0x54..0x74` 在未取得结果数据时报告应用状态 4，`gle_iso_set_group_param_cfm+0x1c..0x3c` 在收到非零结果时也报告 4。当前状态无法还原 Controller 原始状态码。

首处分歧位于 Host 与 BT Controller 的命令体。固定 SDK BT 镜像 SHA-256 `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。复用 [原段映射](radio-slot-budget.md)，在实际 VMA `0x74eb4` 的命令描述记录定位 `0x2801` 解包器 `0x4d33e`。解包器 `0x4d3aa..0x4d3bc` 把体偏移 14 读作成员数，`0x4d3c8..0x4d402` 紧接读取每项 `1+2+2+1+1` B。这个消费顺序与本机《T/XS 10003-2025》§8.10.1 一致。原厂 Host 在该位置另插入 profile 数 1。旧体因两个数均为 1 而没有在计数处明显失败，后续却被拆成成员 1、双向 16384／16385 B。

QEMU 用户态运行原解包核心 `0x4d33e..0x4d42f` 及边界复制控制 `0x4c7d2..0x4c817`。夹具替换原厂压栈／出栈指令及 ROM 复制函数，保留其余解析指令和地址。原始 23 B 得出上述错位，删除偏移 14 后的 22 B 得出成员 0、双向各 320 B。21 B 截断样本返回边界错误。此结果验证解包，Controller 准入和资源生命周期由两板实测判断。读回、原始 FAIL、反汇编和可重放素材分别位于 `artifacts/ws63-audio/hi3372-peer-air-native-controller-20261206-r1/` 及 `artifacts/ws63-audio/hi3372-peer-air-native-controller-wire-20261206-r1/`。

修正接在独占的 `gle_hci_cmd_send_proc` 入口，固定 Host 库和 BT 镜像身份。仅转换本次单成员、单 profile 的 `0x2801`。命令节点的所有权、请求排队、结果和删除继续由原厂处理。原厂发送器 `+0x3a..0x52` 在返回前分配并复制新体，`+0xb2` 记录实参长度。诊断记录独立保存转换前后的字节。修正版签名为 `198560c5c7d72cc6f5faec64841cf0870e04ca9bbd24228b12f98a9b500794ea`，ELF 为 `8050c16e52ff546b00d442071fe0f8d5747305a07677dd85dfae02d988d905d3`。两轮均未安排 OPEN、PCM 源或 E310 采样。

修正版 `f94906c5` 同角色再实测一轮，窗口 30.026 秒。方格 P2 写后全区读回 SHA-256 为 `75b2805f61f2bec73344d8dc086823482b979fed9e5a9d324f61421899f22313`。复用已经独立读回的 309 应用，309 未重新烧录。两条 AP 配置、保护父连接和 Host 节点删除再次成立。退休快照准确记录发送器的 22 B 体 `08102700102700000000140014000100400140010000`。应用组回调仍报告 4，成员数 0，无 Controller 句柄。结果 `controller_group_completion_unverified` 保留。两轮源运行时间、正式 PCM 帧与 IQ 样本均为零。

后续有界观测在同一发送层旁增加 `gle_hci_command_remove` 原始完成记录。`gle_hci_ev.c.obj::hci_tl_gle_recv_event_proc+0x184..0x192` 从实际来包路径传入缓冲、长度及为 0 的第四参数。对非零 Command Status，`gle_hci_ev_command_status+0x56..0x64` 从事件偏移 3 把状态写入第四参数，第三参数是 Host 合成记录的长度 6。先前把 6 记成第四参数的说法已纠正。合成记录仅依赖前四字节的状态和 `0x00ee` 标记。实际 Command Complete 的状态来自原始缓冲偏移 3，经 `gle_aa_get_cmd_result+0x1e..0x4c` 及 `gle_iso_set_iog_param_cfm+0xc..0x32` 两条原厂消费路径交叉核对。新 wrapper 在原库改写或释放对象之前复制匹配本事务的首个结果及最多 12 B，原函数照常处理。经同一目标文件内直接调用的内部定时清理不保证经过链接 wrapper。缺少原始事件时，异步应用回调和 Host 实际清退分别取证。

原始完成候选的签名为 `349e13c467e1bf17ebbec0ee8405f90ad397f925bd0927b4909b43e86c052fa8`，ELF 为 `e4428f2128974fb50636867c7218e61663a3bcb3e9d2b5d51bd9f477eef35524`。SDK 构建、10 项 C 用例及 74 项 Python 测试通过。安装和上一版恢复包已用修正版完整 B4 回读生成，位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261206/native-controller-group-309-r3/verified-pack/`。这版只完成构建和离线验证，方格板当前保留已全读的 `198560c5…` 修正版。

随后实装 `349e13c4…`。同一 285 扇区通过前后全读，写后 SHA-256 `c511bacfdf01829340c7bb946b7c92fe912f825433b3259e5ce2c1f2c4269426`。实板再次重现两条配置成功及 Host 节点删除。独立从 P2 安装回执、309 UART 与 HSLink 退休快照关联到同代次。原始 Command Complete 为 `01 28 01 0f 08 01 00 00`，移除入口第四参数为 0，状态字节 `0x0f` 为 T/XS 10003-2025 附录 B 的无效指令参数。返回的成员槽随失败帧出现，尾部 `0000` 不能当作成员句柄。原始数据及结果位于 `artifacts/ws63-audio/hi3372-peer-air-native-controller-result-20261206-r1/`。

固定 BT 镜像中 `0x52cf4..0x52d64` 构造 `0x2801` 完成并调用头部检查 `0x52c2e`。头部检查 `0x52c66..0x52c68` 读取已解包偏移 8，只接收时间资源配置方式 1，并将方式 0 和 2 引到拒绝分支。该处理函数把所见头部或成员检查失败映射为 `0x0f`。扩展的 QEMU 工具重放解包及原厂头部检查，方式 0、2 失败，方式 1 通过。同一 320 B／10 ms、单成员用例不调整其他字段。QEMU 替换厂商栈指令、立即数分支、压缩整数操作、带地址推进的取数指令及 ROM 复制函数。结果只覆盖解包和头部验证。

方式 1 候选签名 `5e3d6d186debb37bdce8a1aa55cf389ad6a4ada6c80123eeed4529791410b00f`，ELF `6cd007c29628a7a91f2b65afa670b79c437bad05abe5bec34f32149fb3cee746`。沿用既有有界观测，转换后的字节 8 改为 1，其余组参数和 309 镜像保持基准。实板计划固定一个 30 秒控制窗口。独立验收分别要求原始完成、原厂组及成员句柄和 Controller/Host 清退。命令体和调度模式的核对不视为已建立同步成员链路。

方式 1 实板试验使用方格 G／309 T，控制窗口 30.016 秒。方格 ACPU `[0x2d000,0x14a000)` 写后逐字节一致，SHA-256 `8d904eddd1104768a8858c4615e9e589b5d383b3a750e8dfff6c76a47d418385`。两个 CONFIGURE 方法在两端均留下成功应答，309 实读父周期 80 tick、保护位 `0x0f00`。`0x2801` 已交给原厂 Host 发送器，应用请求返回 0。方格在 500 ms 预算内无组完成回调，旧观测点无匹配原始状态，成员句柄保留未填写值，原生集合删除未发起且 Host 条目无删除回执。309 等到查询 responder 第 16 阶段超时后断链，方格客户端未取得正常注销回执。后续只读核查确认 MCPU 正在运行，BCPU DMSTATUS 读为 0，无法据该值判断蓝牙核停机或时钟状态。归档见 `artifacts/ws63-audio/hi3372-peer-air-native-controller-cross-20261206-r1/` 的原始 UART、两端快照和 `independent-native-controller-cross-r2.json`。OPEN、PCM 源、正式送达和 IQ 均为 0。

继续核查固定 BT 镜像可见，有效头部及成员校验通过后，`0x52d1a..0x52d4c` 申请并初始化 636 B 对象，向 `0x90010` 交付内部消息 `0x12802`。拒绝路径 `0x52d52..0x52d5a` 直接封装完成。此差异能解释为何方式 0 的拒绝路径有直接回执，方式 1 仍须追踪异步路径。它无法从静态证据解释实板完成缺失。

下一候选保留方式 1 及 500 ms 工程期限，增加 DLI 三点取证。`gle_hci_command_encode_send_tl` 在已链接 ELF 中把 A1、opcode、长度、命令体交给观测后的原厂 `hci_data_send`。`hci_core_ram.c.obj::hci_tl_recv_data_buff_gle_event` 将处理前的 HCI 事件经 FSM 派发至现有 `hci_tl_gle_recv_event_proc`。记录原报文类型、长度和有界前缀。命令删除点继续观察同一个集合和允许的 opcode，即使应用已进入故障状态。迟到记录保留证据，超时后的应用状态仍保持故障，继续由既有资源准入决定是否可清退。验收从成功命令完成包解成员句柄并与 Host 回读比对，再检查原始删除完成及 Host 条目消失。旧版判读以独立原始记录保留。新增候选签名 `66232d55a8d410c85b4ccbad8f64ecb601b312a7ae088b1d0b02b7251883e827`，ELF `73b120dd471ceb7302ca8f1567ae0ca41408530d25d3014cf7ecdfd984e49fd9`。构建、10 项 C 和 76 项 Python 测试通过。隔离轮次计划为一个 30 秒窗口，仍以组配置、成员句柄和清退作为 OPEN 门槛。

观测版实板执行一轮方格 G／309 T。控制窗口 30.015 秒。方格 ACPU 1,167,360 B 原厂 P2 写后逐字节验证，SHA-256 `85816bbefc0905dcd4bbc532e3c4df4d55477efae1019415a810e2fa86647b93`，正常启动另由同一签名 ELF 绑定的 SWD 快照确认。AP1/AP2 两项方法再次由两端返回成功。DLI 发送实际捕获一次 27 B `a10128160008102700102700000100140014000100400140010000`，传输函数返回 0。HCI 事件入口无匹配记录。命令退休首次记录 `reason=0x0102`，六字节 `0d 00 01 28 00 00`。固定 ELF 的 `gle_hci_command_rtx` 调用 `gle_hci_command_error_new` 构造本地错误 13 和原 opcode，然后以 `0x0102` 删除命令节点。这次确认了 Host 定时器清退命令；Controller 集合、成员句柄和原生删除依然没有确认。DLI 发送返回只说明该边界调用的结果，证据范围止于该发送边界至匹配完成之间，无法定位到 Controller 的某条指令。Host 的集合记录仍处故障，未发 `0x2804`。309 由保护连接的查询超时结束，方格无成功注销回执。OPEN、PCM 源、正式回调和 IQ 均为零。

原始 UART、P2/B4 回执、RAM 和结果在 `artifacts/ws63-audio/hi3372-peer-air-native-controller-transport-20261206-r1/`。`independent-native-controller-transport-r1.json` 保留首次离线解析错误，原因是相同符号在新 ELF 的 cache 基址移至 `0x6000f978`，旧检查器仍用默认地址。修正签名映射后，`independent-native-controller-transport-r2.json` 从同一轮原始证据产生失败结论。复现命令如下。

```sh
trial=artifacts/ws63-audio/hi3372-peer-air-native-controller-transport-20261206-r1
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$trial"
```

下一处要闭合的是 `0x12802` 异步消息的目标、实际消费和完成返回使用的 opcode。固定镜像另有原厂业务使用的 `0x2811` 单播固定参数入口，`0x52be0..0x52c26` 在两道参数校验后调用 `0x52adc` 并走完成出口。它可以用来区分 `0x2801` 自动参数路径的故障与共同的资源问题。实际采用前需把真实双向 PCM 参数、已验证时隙预算和原生回读对应起来，且沿用同一成员及删除验收。

### 方格原厂固定参数对照

固定 SDK 的 `bt_rom.sym` 将 `0x90010` 标为 `fsm_send_msg`。签名 BT 镜像在 `0x51c20` 注册类型 `0x79` 的状态机，初始状态由 `0x51c02` 写入 `0x149`，`0x6f29c` 指定 `0x78be4` 的四条状态描述。按描述中的动作计数和指针读取，`0x149` 将 `0x12801`、`0x12811`、`0x12804` 分别映射到 `0x52cf4`、`0x52be0`、`0x53666`。四张状态动作表中均无 `0x12802`。ROM 默认动作及运行期改表仍待核实，因此实际消费行为保留未知。复现使用同一 BT 镜像的 `test_controller_unpack.py`，输出固定映射与既有自动入口重放结果。

控制对照调用原厂 `sle_iso_set_group_param_v1`。SDK 的 16 B 集合和 30 B 成员输入按 `sle_srv_isom.c.obj::gle_set_iso_group_param_v1` 核对，原厂 `gle_aa_ios_set_group_param_v1` 生成 36 B DLI 体并原样发送。采用方式 1、周期适配、双向 320 B SDU、327 B PDU（另计 MIC）、10 ms SDU 和事件组、单事件、双向 BN=1、FT=1、GFSK1M，对照 WS63 同一安全业务档。唯一成员沿用两条 AS 配置的集合／成员标签。组周期在 v1 输入为 40 个 250 µs 单位。原厂 `gle_iso_set_group_param_test_cfm` 消费 `0x2811` 回执并写成员句柄，正常异步连接及双向 SSAP 配置照常执行。

冻结签名 `875b17f52c7b06399bba30004f28c3832e1747e4dce62c9463580bd8872f2371`，ELF `7fe3dc0e0e7ce328a4a535ccfbfadc292b2ee0a6fb21e8da0144edbc8dc916d5`。固定一次方格 G／接 E310 的 309 T 的 30 秒控制窗口，源和 IQ 均为零。验收要求同轮核对实际发送、原始完成、真实成员句柄、Host 回读、原始删除完成及 Host 条目消失。均确认后才允许下一阶段 OPEN。本机 `0x2811` 对照独立记录，标准 `0x2802` 和 PCM 空口互通仍需各自证据。

实板对照按 `a5b974cf1` 完成，方格 G／309 T，观察 30.024 秒，零重试。方格应用范围 `[0x2d000,0x14a000)` 的 P2 写前读回匹配上一版，写后 1,167,360 B 逐字节一致，SHA-256 `b22b7c0c483ab7774d3dcdec4f781db7d2851cbca573f67233acefa958ae2762`。309 保留已读回的 `351035c6…`。309 实际父周期 80 tick，保护位 `0x0f00`。两端 AP1/AP2 均成功配置。

| 边界 | 同轮实测 |
|---|---|
| 发送 | 单次 `0x2811` 的 36 B 命令体与 41 B DLI 记录一致，DLI 返回 0。 |
| 配置完成 | DLI 入站和 Host 完成钩子均保存原始 `11 28 01 00 08 01 a2 00`。状态 0，集合 8，成员数量 1，成员标签 0，成员句柄 `0x00a2`，Host 回读相同。 |
| 组清退 | 实际发送 `0x2804`，DLI 入站和 Host 完成均为 `04 28 01 00 08`。原厂 Host 节点有且仅有一次删除，无身份冲突，309 的父连接私有安全材料清除。 |

本轮打开了后续 OPEN 的前置门槛。已分配成员句柄，成员连接建立、数据路径、OPEN、PCM 正式回调、数字消费和 RF 尚待验证。本轮实际源时长 0 秒，IQ 0 样本。方式 1 的自动 `0x2801` 超时仍保留在先前的独立结果。SDK 原厂 v1 对照仍使用资源配置方式 1。

```sh
trial=artifacts/ws63-audio/hi3372-peer-air-native-controller-fixed-20261206-r1
python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$trial"
sha256sum "$trial/flash3372/after.bin"
```

部署计划、完整 P2 读回、两端原始快照及 `independent-native-controller-fixed-r1.json` 均在该试验目录。

### 原生 OPEN 控制候选

方格继续使用已实测的 10 ms 受保护父连接和固定组。此次 Host 组创建回执与同步成员句柄均有效后，在已认证同一连接的 1017 方法调用上发送标准 OPEN。下交 `sle_iso_create_member_connection` 还要求匹配本次客户端、连接、方法及两个已配置 AP 的成功应答，并核对原始 DLI 入站完成和 Host 消费的完成均含同一个真成员句柄。同一组真实成员通知与 Host 组内行双重确认。之后发标准 RELEASE，观察原厂成员终态和实际 Host detach，再允许 `0x2804` 删除组。超时保留底层资源及回执。309 复用正式被动通道，只有鉴权及双 AP 配置完成后才绑定。不会启用 PCM 源。

方格 `libbth_gle.a` 中 `gle_iso_member_establish_evt+0x78..0x90` 的成员句柄和父连接号分别来自两个不同的字段。客户端回调组装 `btsrv_handle_sle_iso_connection_msg+0x94..0xa8` 将父连接号和成员标签作为回调前缀。Host 成员行保留独立的 Controller 句柄，`gle_iso_member_establish_evt+0xd8..0xda` 将链接状态置 6，失败路径及 `gle_iso_acb_state_changed_evt+0xba..0xc4` 清除状态并写入无效父连接。成员标签、父连接、Controller 成员句柄以及对端 WS63 本地句柄分别记录。

冻结方格应用 `6ea3775c360a6ff93ee5cc596f15506245b2ed60c8075b52cdcc9273fec83e43`、ELF `db7a80a8c99f0dc57162d20fa76865aa622f541c1508c67dedb524151d95ea7e`，预期全范围读回 `781d51bb049a5df999f0db270d1bfa2117ba8129e31bb2409593eb3d2eef48d3`。309 签名应用 `1b662d0bca36cc1e18fddbb723c4fead3c493f87a9f9aa4368d4184e7a80c9bb`，正式应用包 `dcf47bb93e9c8f2f5ae0a70127a8b11500eba067340cdfbb7c5b3e682174cdfa`，应用写入 `[0x230000,0x3ba000)`。本版保留旧镜像尾部 144 B。两端候选范围、前任恢复包及固定的一轮 30 秒观察在 `artifacts/ws63-audio/hi3372-peer-air-native-open-20261206-r1/plan.json`。

两端 SDK 构建与固定链接检查通过。方格控制与成员 C 夹具 34 项、方法与配置 C 夹具 16 项均通过 ASan/UBSan，工具测试 80 项，309 烧录候选匹配检查 13 项。另保留 r6 实板结果逐字节回放。当前候选的硬件判定另行记录。操作命令见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。

方格 G／309 T 的冻结候选 `fe041dad6` 完成一次 30.021 秒观察，零无线重试。P2 完整回读方格应用 1,167,360 B，与预期逐字节一致，正常复位后真实完成启动扫描。309 的烧录器默认路径预检失败一次，尚未复位目标。使用上一轮哈希相同的实际烧录器写入已冻结包。首次 AP1 完整读回有 100 个签名头字节读为零，两个独立首扇区读取完全匹配，随后独立重读整个 1,613,824 B 也匹配，SHA-256 `2350382c0643bd2fb7f972424da406162fd10c8a3c7bfdb5e733ddf5ff8ed74f`。两份完整读回和局部核对分别留档。完成读回后才开始双板控制轮。

| 阶段 | 同轮实测 |
|---|---|
| 受保护父连接和组 | 实测 80 tick，打开 AP1/AP2 并成功配置。方格原始 `0x2811` 完成为 `11 28 01 00 08 01 a2 00`，Host 组确认成员标签 0、句柄 `0x00a2`。 |
| SSAP OPEN | 309 先确认已挂正式被动通道，随后正式方法句柄 17 收 `02 02 01 02`、回 `02 02 01 00 02 00`。方格真实回调字节相同。 |
| 建立成员 | 方格成员创建 API 返回 0，之后在正确集合、标签、父连接上报告状态 3、原因 `0x0b`。Host 行清除了父连接，零次 UP。309 连续 64 次等待真实建链指示，`received=0`，未进入原生构造和 READY。 |
| RELEASE 与清退 | SSAP RELEASE 应答 `05 02 01 0c 02 0c`，epoch 0。方格 `0x2804` 入站及 Host 原始完成为 `04 28 01 0f 08`，组节点未删除。Controller 最终资源状态缺实读，成员 Host 行清除只证明局部回收。309 已释放父连接及其队列，原生通道未安装，TXPD 和缓冲为零。 |

T/XS 10003-2025 附录 A 将 `0x0b` 定义为指令不允许，`0x0f` 为无效的指令参数。此处 `0x0b` 来自成员回调。当前固件的原始 DLI 过滤只覆盖组设置和删除，创建及可能先行的安全配置尚无对应的原始发送和事件记录。该轮双向 PCM 及 IQ 为零。源码、首次工具 ABI 解码失败及按匹配 ELF 修正缓存基址后的完整判读分别保留，入口为 `artifacts/ws63-audio/hi3372-peer-air-native-open-20261206-r1/independent-open-abi-r1.json`。

固定 ACPU ELF 的 `gle_aa_iso_create_member` 在 `0x70116100..0x7011610a` 将命令字 `0x0062a812` 交给原厂发送器，单成员体在 `0x701160c8..0x701160e8` 写入额外方式字段。建立流程 `gle_iso_establish_connections_handle+0x7c..0xd6` 在所需安全阶段先走 `gle_aa_iso_enable_encryption`，其命令字为 `0x00119c28`。同版 `gle_hci_internal_command_send+0x6..0x1e` 为这两类命令取低 15 位，`gle_hci_command_encode_send_tl+0x1c..0x2a` 写 DLI 命令 `0x2812` 和 `0x1c28`。两种命令均在固定 BT 镜像登记，其中 `0x2812` 的单成员体为 7 B，状态机 `0x14a..0x14c` 注册处理程序 `0x5349c`。标准创建 `0x2803` 在 `0x74ef0` 登记单成员 6 B 体，解包入口 `0x4d71e`，代码不把它与原厂 `0x2812` 混用。

固定 `0x2812` 处理程序调用 `0x52fe2` 校验，前置检查从组对象偏移 38 读状态，若 `(state | 2) != 2` 返回 `0x0b`。这只是候选分支，成员回调给出的 `0x0b` 尚未归到 `0x1c28`、`0x2812` 或该检查。下一轮应先比较 Host 命令排队、真实 DLI 发送及原始状态，保留原厂安全和成员身份流程。

同版 `libsle_service.a`（`cb8a73d3…`）的原厂路径提供独立线索。`ssf_as_client.c.obj::sle_as_asmc_operation_result_callback+0xc42` 先调用 `sle_iso_start_member_label_delivery`，随后 `sle_as_iso_label_report_cbk+0x19a` 才调用成员创建（方式 0）。原厂 Host 栈 `gle_aa_iso_set_label` 发送 DLI `0x280f`。初始组状态 `0x149` 中对应 `0x52ef8`，成功路径 `0x52f50..0x52f5a` 调用 `fsm_trans_state_ext` 将组推进到 `0x14a`，该状态才登记 `0x2812`。当前 OPEN 候选缺少这一标签流程，已证实调用次序不同。这个差异与本轮症状相符，具体原始拒绝路径以隔离追踪为准。静态证据位于 `hi3372-peer-air-native-open-20261206-r1/stock-member-sequence/` 与 `controller-group-state.asm`。

追踪候选沿用同一 309 固件、同样的双向 CONFIGURE、OPEN、成员和 RELEASE 入口。单次开窗独立保存原始 DLI 顺序，既有状态和参数不变。新增记录为 516 B，最多 24 条。安全相关命令只保留去载荷的元数据。应用签名 `c9e9b1e86774c87e2fbac9e931024dd297c7406dee483966bc2a320fc6b48d41`，ELF `1b0842e9fc6aafc20abd45d7111ecf9836a2f05fa8a43c361b6c63fc7f3ba056`。该候选超出旧的 285 扇区窗口 240 B，只增加一个已备份的 4 KiB 扇区。原厂签名 P2 loader 单独读回扩展扇区，和原备份完全一致。候选未增加无线轮次或 PCM 时长，固定范围见 `artifacts/ws63-audio/hi3372-peer-air-native-member-hci-20261206-r1/plan.json`。

`9f0c3d6f8` 已完成一次 30.029 秒硬件追踪。方格 P2 全区 1,171,456 B 回读逐字节一致，SHA-256 `4549b61fe53aad58b059c22b40d9fffed4549b968cfad14f0027d484d727e669`。同次配对父连接、双 AP 配置以及 OPEN 方法应答可复核。成员日志六条、溢出零。

| 顺序 | 方格直接证据 |
|---|---|
| 1 | 原厂 Host 排队 `0xa812`，实际 DLI 发送 `0x2812`，7 B 体 `08 00 01 a2 00 01 00`。组 8、方式 0、成员句柄 `0x00a2` 和本机父句柄 1。 |
| 2 | DLI 发送调用返回 0，随后入站原始 Command Status 类型 1，字节 `12 28 01 0b`。拒绝来自 `0x2812`。 |
| 3 | 原厂 Host 合成错误缓冲 `0b 00 ee 00 00 00`，随后同成员回调状态 3、原因 `0x0b`。该轮创建过程中没有观测到 `0x280f`。309 仍未安装通道，方格删除组仍返回 `0x0f`。 |

结论与未执行标签流程的源码证据一致。该轮未直接读取 Controller 组偏移 38，也未测得内部返回分支。保留原始计划和首次独立工具缺包标识的失败，补录同一 309 冻结部署的包哈希后保存 `independent-member-hci-complete-r1.json`。PCM 源 0 秒，IQ 0 样本。

修复候选 `--native-label-control` 在 OPEN 方法成功后接入原厂标签 API，只有同代次、集合、父连接及成员标签的实际成功报告才提交成员创建。保留原厂完成与资源保护，标签等待上限 800 ms，不修改 WS63 接收门槛。固定 286 扇区，方格签名 `9637ced5157998fe45760b53de951bb4b4925798317ff86455abce8912ea14a6`，ELF `4f586484387dd1b8004df5071d3160e4024371a10b544979fc94676f34a9c807`，全范围期望 SHA-256 `060c63827fbb843d60180456f62ca3d1efd78bd4e39b655ac03b7cdc921bca53`。完整 SDK 构建及七个 ASan/UBSan 标签／成员用例通过。两板硬件结果独立归档于 `artifacts/ws63-audio/hi3372-peer-air-native-member-label-20261206-r1/`。

`5a677bdf8` 实板观察 30.018 秒，全量 P2 读回与预期一致。方格发送 `0x280f` 体 `08 01 a2 00 01 00`，收到原始 Command Status `0f 28 01 00`，随后 Host 消费 36 B 异步结果，前缀为 `00 01 00 a2 00 08 00 28`。应用没有收到标签报告，成员门禁未开放，`create_rc=UINT32_MAX`，DLI 未发送 `0x2812`。309 的 OPEN 在等待真实建链指示时超时 `-8`，故障退出后父连接已关闭，native、TXPD、缓冲均为零。方格不满足安全删除条件，保留组资源。独立复核为 `independent-label-r1.json`，两端 PCM 源均为 0 秒，未采集 IQ。

回调表 ABI 复核使用同版 `ssf_as_client.c.obj::sle_init_as_client+0xa0..+0xa4`。原厂把标签回调写到 `s0-64`，注册表从 `s0-88` 开始，RV32 偏移为 `0x18`，前一版接到了 `0x10`。Host 标签通知分支 `.LBB27_14` 的 `+0x264..+0x27a` 从 `0x18` 取函数后传入组号、类型、借用的成员行、借用的参数视图及原始状态。成员行起始为小端父连接句柄，偏移 2 为成员标签。修正后只在完整成功报告上更新门禁，回调返回前不保留借用指针。缺参数、错误成员、晚到和重复报告由夹具验证。

方格候选 `native-member-label-309-r2` 完整 SDK 构建通过，标签与成员的八个 C ASan/UBSan 用例、82 个 Python 工具用例通过。实际链接 ELF 的 `iso_callbacks` 在 `0x70058fcc`，偏移 `0x18` 回读为 `0x70058f38`（`member_label_report`），偏移 `0x10` 为零。签名应用 SHA-256 `f12bfbdd12be602ef77474cd1efed4bdfca4808103d144f335bad5dfaaeb9ea8`，ELF `8871f5a2b2f1a6bb076285a4ed9c585dbc16853b1ae7700282ff4803d575687c`，预计 P2 全范围 SHA-256 `2e41e8ad2fdd4524c3734ec5f42e4fe2a189b123f3d6b6d73d16ff599d3babbb`。同一 309 固件，固定一次 30 秒观察，源运行 0 秒。部署清单和原始回执位于 `artifacts/ws63-audio/hi3372-peer-air-native-member-label-abi-20261206-r1/`，实际通道建立和清退另行判定。

`be7ee173e` 实板一轮，方格 G／309 T，309 观察 30.002 秒。P2 写后完整回读 1,171,456 B，与预计 SHA-256 一致，正常启动检查通过。309 复用此前全读的签名应用。一次真实 OPEN 方法往返中，两端均核对到应答 `02 02 01 00 02 00`，其后的结果如下。

| 阶段 | 同轮实测 |
|---|---|
| 方格标签与创建 | `0x280f` 原始 Command Status `0f 28 01 00`，Host 消费 36 B，应用收到正确身份且参数存在的标签成功报告。随后才排队 `0xa812` 并发送 `0x2812` 体 `08 00 01 a2 00 01 00`。原始状态 `12 28 01 00`，随后 Host 消费 35 B，成员回调 UP 一次，原厂 Host 行实读已绑定。13 条记录，溢出 0。 |
| 309 原生 OPEN | 201 次 peer 阶段等待，首尾快照均为 `received=0`、`ingress=0`。未进入构造、没有 READY，约 2 秒后在 OPEN 等待终止，结果 `-8`。该证据缺少解码前的实际 LLCP 字节，不能判定对端未发送、入口长度拒绝或其他 Controller 分派差异。 |
| 两端清退 | WS63 RELEASE 两个访问点返回 `0x0c`。方格收到同成员 DOWN，原因 `0x10`，Host 成员行解除绑定。组删除原始完成 `04 28 01 00 08`，同一 Host 组节点消失。309 故障清退后父连接已关闭，原生、TXPD 和缓冲均为零，私有认证材料已清，认证退休仍记录故障 `-9`。 |

独立判读仍保留 FAIL。方格本地成员建立与清退已通过，跨端 OPEN 未完成，双向 PCM 源和 E310 采样均为零。原始 309 UART、方格二进制快照、烧录回读和 `independent-label-abi-r1.json` 位于上方同一目录。复现判读使用 `python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py artifacts/ws63-audio/hi3372-peer-air-native-member-label-abi-20261206-r1`。

### 309 的原生 LLCP 入口取证

当前 V2.2.0 路径在 `evt_task_gle_acb_recv_llcp()` 检查安全、完整 59 B 长度、包内 56 B 长度、父连接身份和发送角色，只有入队后才增加 `received`。因此上轮的 `received=0` 也可能来自队列之前的拒绝。固定 BT 镜像另有成员创建消息 `0x4016e`，在 `0x7870c` 对应 `0x6ae6c`。处理函数经过 `0x6adac` 或 `0x6adf4` 时，调用的公共小函数 `0x6b45a` 给出 `0xb2`，调用点随后写入所构造缓冲首字节。现有证据只到构造和后续消息派发，尚无本轮空口字段。只读反汇编与镜像段映射留在上一轮目录的 `controller-create-member.asm`。

沿用 `--query-native-open` 的 309 控制入口。它仅就带完整通用头的所选控制包记录最多八条：代次、ACB、opcode、入口长度、声明长度、期望长度和处理决定。仅检查 `0x22..0x26` 和候选 `0xb2/0xb4`。后两者仍交给原厂入口。没有复制正文，没有更改原校验或处理，也没有活动态输出。日志在控制资源清退后由任务输出。独立工具校验日志数量、代次、溢出和判别原因。零条记录只限定该观察入口和筛选范围。

309 候选签名 `b352580717869d90e69a54791000e6d3da18fc9091889fc11ade7d6d51d943cc`、包 `705399a6c8f6f5f7502a081aa1eb44a91f54fd8fdde18b6691652a1e6c9e07ce`、ELF `d0ee39018664bed21993e519a06b2cba7b4a2f59a4eaf9c304bcc133901c39fb`。同一方格镜像和角色，仅把 309 应用范围增加一扇区至 `[0x230000,0x3bb000)`。扩展扇区以 AP1 双读保存当前内容，SHA-256 `d159aaee00f911f50395e4f82068ca401f9412ed0b191959987f8799b1c50e11`，与旧原厂备份该扇区不同，恢复上一部署应使用该现场读回和上一版的全应用读回。完整镜像回读后才执行一次 30 秒控制观察，继续保持 PCM 源和 IQ 为零。证据目录为 `artifacts/ws63-audio/hi3372-peer-air-native-open-ingress-20261206-r1/`。

309 完整 SDK 构建及实际 ELF 符号检查通过。八个 ASan/UBSan 主机测试通过，沙箱的 ptrace 限制下关闭 LeakSanitizer，未执行泄漏检查。83 个方格工具测试、13 个部署限制测试通过。候选按上一节的 309 构建参数复现，构建目录保留 `driver-command.json`，解析命令沿用同一 `compare_native_parent.py`。

#### 同代次实板首处分歧

`af3ee1375` 的隔离对照为方格 G／309 T，单轮 30.001 秒观察。方格继续使用已回读的 `f12bfbdd…`，未重写。309 首次整段读回中 98 个候选签名头字节被读成零，差异均在前 391 字节。保留首次失败，两次独立首扇区结果一致，随后 AP1 独立全区重读 1,617,920 B 逐字节匹配。读回 SHA-256 `fafd8606a6f63e22b55078251c1c2fdd0067cbc6efc6a6f8e544386451e90c0f`。之后执行唯一一轮控制测试。

| 观察点 | 结果 |
|---|---|
| 配置、方格成员及清退 | 双 AP CONFIGURE 和 OPEN 方法成功。方格 `0x2811` 分配组 8、成员句柄 `0x00a2`。再次观测 `0x280f` 标签报告成功，`0x2812` 原始状态 0，成员 UP 一次、DOWN 一次，Host 解绑，`0x2804` 状态 0 并删除 Host 组。 |
| 309 在校验前的原生入口 | generation 1／ACB 0，恰好记录一条 `0x00b2`，入口总长 36 B、声明正文 33 B，走原厂接收分支，溢出 0。此观测范围内未出现标准 `0x0022`。 |
| 309 底层通道与释放 | 没有 READY，200 次等待后在 OPEN 期限附近故障退出，结果 `-8`。正式 RELEASE 返回两个 `0x0c`。父连接关闭后 native、TXPD、缓冲为零，保留鉴权退休故障 `-9`。 |

运行结果与固定方格 BT 镜像中的 36 B 构造分支吻合。标准 V2.2.0 §7.3.2.37 的 `0x0022` 需要 56 B 正文。独立从固定 WS63 库提取 46 条原始描述符，`0xb2` 和 `0xb4` 均无条目，原始 `0x22` 的总长为 60 B，当前正式协议桥按 V2.2.0 使用 59 B。现有两个端点存在已实测的建链控制格式分歧。该轮没有保存 `0xb2` 正文和 RF，仍缺它的完整字段、下游确认和实际空口身份。不能把它重命名为 `0x22` 或用本机参数填齐所缺内容。

固定 Hi3372 镜像可解包标准 DLI `0x2803`；四张已确认的单播组状态动作表均无 `0x12803`，仍需证实存在实际处理者及其后续标准空口输出。当前以找到、验证能发真实 `0x0022` 的方格 Controller 路径为最小解除条件。如需兼容 `0xb2`，应另行核实正规协商、格式、安全、时序和两端生命周期，并说明与标准路径的关系。该轮保留失败，PCM 源 0 秒、正式回调 0、IQ 及 RF 关联 0。原始输入及离线重放结果在 `independent-open-ingress-r1.json`，固定镜像／描述符核对在 `static-open-boundary-r1.json`。两个候选均留在各自实板。

### 原厂同步建链的完整控制包取证

原厂兼容试验固定方格 Hi3372 为 G、23121309 为 T。方格沿用 `demo_bmic_rx` 的签名 Controller `79ff4ed4…` 及 `0x2811` 配组、`0x280f` 同成员标签回报、`0x2812` 创建。应用只运行控制面，309 使用独立测试身份 `026300000309`。标准 `0x0022` 和 `0x2802` 的验收继续单列。

| 边界 | 固定 Controller 证据 |
|---|---|
| 长版 `0x00b2` 构造和提交 | `0x6aea6` 申请 36 B，`0x6aebe` 调用 `0x6adf4`，其正文长度写 33。`0x6aee0` 调用原厂发送服务，提交前 `a2` 接收控制包指针。`0x6af04` 是随后的调用，当时旧探针从 `s1` 读取地址，`a0/a1/a3` 分别来自成员、父连接和 opcode。`0x6aec2` 的 10 B 短版是独立条件分支。接收端 `0x7997c…0x7998e` 对 `0x00b2` 使用 `0x341b6` 比较实际长度和包内长度加 3。 |
| `0x00b2` 处理与等待 | 原厂 ACB 状态 `0x4b` 的正常动作 `0x6b146` 先查父连接、现有对象及参数，再按能力分支进入长版 `0x6b0cc` 或短版 `0x6b068`。该入口的执行与后续调度、安装及确认应各自记录。 |
| `0x00b4` 构造与完成 | `0x786f4` 的状态 `0x156` 指向一项动作表，`0x786d4` 将 `0x40165` 派给 `0x6aa28`。它检查与父连接配对的 `0x7f0000` 服务数据，类型 121 进入 `0x6aa7a → 0x5209c`。后者申请 10 B，`0x520de` 写入 `0xb4`，内容取自当前服务、组内项和 32 位计算值。`0x6aa92` 传下实际对象，随后 `0x6aaf4` 对同一服务类型调用 `0x6b186` 登记 `0xb4` 的发送流程／回调。`0x6b30e` 的接收动作检查已有成员及时间再推进状态。这里存在多个依赖事务状态的阶段，静态地址及 10 B 描述符尚未证明实际确认序列。 |

新增 309 观测在 `--query-native-open` 中生效。对本次绑定、身份仍匹配且 SED 保护位已就绪的父连接，最多复制四条原厂控制包或引用它的拒绝，单条最多 59 B。错误长度、外来父连接和溢出单列，活动接收只复制，退场任务才输出 `QUERY_VENDOR_OPEN_RX`。原厂接收、校验和拒绝规则仍处理实际数据。此入口位于校验前，SED 保护配置不能代替逐包 MIC 验证。分析器检查同一代次、角色、地址、完整字节、封套及真实 SSAP OPEN；空记录、失败和不完整记录有独立结论，取证成功不会改变 OPEN 验收。

首轮冻结一次 30 秒控制观察。方格在固定镜像的 `0x6af04` 使用一个有界硬件触发，于发送服务返回后从当时 `s1` 指向的地址保存 36 B，再恢复寄存器及运行。将同一成员事务中的字节与 309 入口逐字节比较。两板应用整区校验通过才开始观察。方格只写 ACPU `[0x2d000,0x14b000)`，309 只写应用 `[0x230000,0x3bb000)`，恢复包及精确 SHA-256 在 `artifacts/ws63-audio/hi3372-vendor-open-capture-20261206/`。探针暂停可能改变时序，独立 E310 取样及 Host SDU 正式数据面继续分阶段验收。

309 SDK 签名和方格 ACPU 构建通过，1,759 项 ASan／UBSan 主机模型、112 项方格工具和 13 项部署限制测试通过。实板验收依次要求完整 `0x00b2`、原厂对端真实 `0x00b4` 的构造／发送／接收、双端空 ISO READY 及清退，然后才合并正常数据路径和正式 PCM。当前 309 没有经验证的原厂 `0x00b4` 回复，若首轮缺失，应先用原厂 Controller 的正常应答路径补证。

#### 长版原厂请求的首轮实板匹配

`4cff90ce2` 固定方格 G／23121309 T 一轮，309 实际观察 30.030359 秒。309 写后整区 1,617,920 B 的 SHA-256 为 `766b42c715b7de48dbbc1fe04a195a7d99d6dbb3f6d8d23db9c929d23ebb23a8`。方格 ACPU 写前与写后均用 P2/B4 读回 1,171,456 B，写后为 `678e5428e87d4bbbe19c587ab3b4257b5f82f4a563a4375edfd8bc1b1ca8cd50`，三处只读校验分别覆盖安装读回、原厂蓝牙镜像代码信息及活动结束后同一镜像的主核记录。首次启动检查脚本只在旧布局读代码信息，因缺文件停在发起连接前。补上成员布局的两项只读核验后接续，无重刷、无第二轮无线请求。首份失败日志和原脚本保留。首次离线判读亦保留新固件组合和 cache 基址的选择错误，按实际 ELF 布局纠正后重放同一轮。

| 边界 | 同一轮结果 |
|---|---|
| 方格原厂事务 | 双 AP CONFIGURE／OPEN 方法后，`0x2811` 得到真实组 8、成员 `0x00a2`。`0x280f` 收到同成员成功标签。随后 `0x2812` 请求体 `08 00 01 a2 00 01 00`，入站原始状态 `12 28 01 00`。 |
| 方格 BCPU | 发送服务返回后的 `0x6af04` 记录父 1、成员内部索引 2、完整 `0x00b2` 共 36 B。`0x534f4` 对 DLI 句柄减 `0xa0`，`0x53510/0x53512` 将父与索引写进 `0x4016e` 消息，支持对同一成员的关联。探针核对并恢复触发器和运行；暂停对实际调度时序的影响未校准。 |
| 309 Controller 入口 | 绑定父代次 1／ACB 0，T，方格地址 `eeef339b8d5c`，父链已完成鉴权并读得 SED `0x0f00`。恰一条记录、无丢弃或溢出。36 B 与方格 BCPU 记录逐字节一致。309 沿用原厂接收分支，没有观察到 `0x00b4`，也没有逐包验签通过证据。 |
| 退场 | 方格本机成员 UP／DOWN 各一次，Host 项绑定后解绑，`0x2804` 成功并清掉组。309 无 READY 或 native 安装，OPEN 超时 `-8`、正式 RELEASE 回两个 `0x0c`。父已关闭且 native、TXPD、缓冲、队列均为零，鉴权退休保留故障 `-9`。原厂互通判据退出 1。 |

首发到 309 入口关联 1 包，E310 IQ、解码和 RF 关联均为 0，PCM 源为 0 秒、正式回调 0。`0x00b4` 仍需用匹配原厂应答端取到同成员的构造和实际收发，现有 309 不发送猜测应答。双端空 ISO READY、正常 RELEASE、Host SDU 整合和双向 PCM 仍待验；标准 `0x0022` 另验。`0x00b4` 的原厂发送服务已进一步核对 `0xd70e0` 符号为 `lm_gle_acb_send_llcp_msg`。原始构造会先清零 10 B，实际发送后的头与确认顺序仍待运行证据。

只读复现命令如下。匹配摘要 SHA-256 为 `af155d86265c7ce65180c5b15bf3d5c0fb2260d81ba4deba665e766d4e45d63f`，211 项证据哈希匹配。判读修正后 112 项方格工具与 1,962 项上层工具测试通过。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-vendor-open-capture-20261206
python3 "$d/review-b4-static.py" | cmp - "$d/b4-static.json"
python3 "$d/review-capture.py" | cmp - "$d/capture-review.json"
python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$d"  # 退出 1
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 原厂 `0x00b4` 构造对象与接收边界

沿 `d187bf919` 的发送与入口匹配继续核对 bmic 签名镜像 `79ff4ed4…`。
独立脚本把构造、应答分派、调度登记与接收四段反汇编逐指令比对到签名镜像的
加载段，地址连续且机器码一致。以下布局止于送入 `lm_gle_acb_send_llcp_msg`
前的 10 B 对象，空口及保护处理未在此轮核验。

| 偏移 | 构造器 `0x5209c` 的写入来源 |
| --- | --- |
| 0 | `0xb4`，`0x520de` |
| 1–2 | 初始化为零后未写正文，`0x520d0` 和 `0x520d6` |
| 3 | `0x40165` 消息偏移 24 的字节，`0x520e0`／`0x520e4` |
| 4 | `0x51c64` 选中的对象偏移 1271，`0x520e6`／`0x520ea` |
| 5 | `0x40165` 消息偏移 25 的字节，`0x520ec`／`0x520fc` |
| 6–9 | 来自服务记录偏移 4 的 32 位小端值，`0x6aa4e`、`0x6aae4`、`0x520f0..0x52104` |

构造前先按当前父连接查找服务记录，再区分服务类型。类型 121 走这条 `0xb4`
路径。得到对象后交给 `0x6aa92` 的原厂发送服务，随后还有完成关联和状态推进。
接收动作 `0x6b30e` 要求当前父连接的成员记录存在且尚未标记完成，重组消息
偏移 30–33 的 32 位值，与成员内两个 32 位字段作 30 位环形差比较。成功路径还
登记后续事件，保存偏移 29 的字节并更新成员状态。尚未确定字段的协议名称、
字节 1–2 的下游处理、拒绝时的线上应答及实际发送完成的顺序。

合适的同事务取证点为发送调用 `0x6aa92` 前的 10 B 对象、下层发送／完成、
发起端 `0x6b30e` 的真实输入和成员 READY／清退。现有 309 与方格保留上轮结果，
同事务已匹配的长版 `0x00b2` 为 1，`0x00b4` 为 0，本次未增加板测、PCM 或 IQ。
需要另一可响应的原厂对端或可运行且证实进入 `0x40165` 的应答路径，才能冻结下一轮。
此前只观察到标准入口缺失，也仍须独立验收标准 `0x0022`。

复现使用 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 artifacts/ws63-audio/hi3372-vendor-b4-layout-20261206/review-layout.py`。
同目录 `result.json` SHA-256 为 `32268115b41495e3a00661f992c9012ffe63ad4c41ab24bbaac6711035375f1d`。

随后找到至少一条可观测的原厂生产路径。bmic Host 的 `sle_iso_update_member_label`
经 `gle_aa_iso_update_label` 下交，所查分支从私有标识取出 DLI `0x2810`。
固定 Controller 的描述项 `0x74f68` 指向 `0x4d834` 解包器，内部对象为
66 B。组状态 `0x14a`、`0x14b` 和 `0x14c` 的 `0x12810` 都进入 `0x51f60`。
该函数先执行校验，取得活动成员后才写入每成员消息 `0x40165`，并于 `0x52010`
调用 `0x6a956` 下交。状态 `0x156` 对应的 `0x6aa28` 再判断服务对象和类型，
走上述构造路径。公开的 `sle_iso_connect_response` 是单独链路，固定 Host
对象从该链路发 `0x2805` 或 `0x280b` 的接纳分支也已核对。

这为下一次原厂对照提供了具体门槛。应答端先关联实际活动组和成员，分别观察标签
更新的下交、原始完成、成员内部消息、`0xb4` 最终收发及同成员清退。此前方格 G
记录只有 `0x280f` 标签发起和 `0x2812` 创建，无这条应答端记录。复核的 bmic
Host／BT 哈希和 `opensparklink-dongle` 中的本地副本一致，未因副本增加可用版本。
本轮仍未获得正式 OPEN 或 PCM 回调。

复现将上面的脚本换成 `review-label-producer.py`。同目录 `first-label-audit.json`
SHA-256 为 `3928a5d63313be81760fa4906242e3c83c8f406a915226b2f42a6f8292473b90`。

### 当前优先项和实板进入条件

优先完成方格 Hi3372 与接 E310 的 WS63 23121309 的原厂兼容互联，保留标准
`0x0022` 的独立验收。先复用 `10c04203d` 的标签动作核查及已匹配的 36 B 原厂
`0x00b2`。重新执行标签审计，结果与原始 JSON 逐字节一致。原始跨端采集的证据
索引 211 项全部校验通过。复核结果放在
`artifacts/ws63-audio/hi3372-vendor-priority-20261206/`，原始结果留在各自目录。

历史实板事务由方格 G 发起，经 `0x280f` 下发标签、`0x2812` 创建成员；同一次
`0x00b2` 到达 309 T 的原生 Controller 入口。原始身份为 ACB 0、父代次 1、组 8、
Host 句柄 `0x00a2` 与方格内部成员索引 2。原厂表未找到 309 对 `0x00b2/0x00b4`
的原生分派入口，本轮证据中 `0x00b4` 仍为零。`peer_iso_group.c` 的标签发起分支
使用 `sle_iso_start_member_label_delivery()`；入站回调分支调用
`sle_iso_connect_response()`。两个分支均未走应答端 `sle_iso_update_member_label()`。
方格固定 Controller 的 `0x2810` 路径需要同一已鉴权父连接内实际存在的组和成员，
才能进入 `0x40165` 成员动作。此前 309 G 的标准 `0x0022` 对照也未让方格 T
产生同成员的真实入站请求。单独发一次 `0x2810` 或在无匹配成员的组上收到本地
指令回执，都无法验证这个应答路径。

下一轮受控板测需要一个经验证的原厂事务发起／应答入口。应在同一父连接、组、
成员记录 `0x2810` 下交与原始完成、`0x40165`、`0x00b4` 构造与实际发送、对端
接收及终态。先验空 ISO 双端真实安装和 READY，再验正常 RELEASE、组成员清退及
资源对账。通过后用正常 START 测 320 B／10 ms 双向 PCM，分别记录两端正式任务
回调、逐帧内容、实际消费、源时长及资源退休。E310 采样另按已冻结的正常通信
实验判定。USB 和串口占用复核留在 `usb-readiness.log`。本阶段没有新增跨芯片
通信轮次、原厂应答、PCM 源、正式 PCM 回调或 IQ；原先缺少原厂应答的结果保留。

309 本轮 AP1 只读回验 `[0x230000,0x3bb000)` 共 1,617,920 B。签名 `90071860…`
和擦除尾部均逐字节匹配，整区 SHA-256 为 `766b42c715b7de48dbbc1fe04a195a7d99d6dbb3f6d8d23db9c929d23ebb23a8`。
`readback309/result.json` 记录 CPU 前后均运行。本次没有重刷或复位。

固定镜像指令复核还纠正了旧探针位置。`0x6aee0`（`0x00b2`）和 `0x6aa92`
（`0x00b4`）都以 `a2` 传入包指针，调用 ROM 的 `lm_gle_acb_send_llcp_msg`
（`0xd70e0`）。旧记录点 `0x6af04` 跳到 `0x54dec`，此处已完成发送调用，且
`a2` 由服务对象重新加载。旧包字节仍与 309 原始入口匹配；缓冲在旧记录点的所有权
未经验证。后续构造取证应使用 ROM 调用前的 `a2`，另记发送完成及对端实际接收。

复现使用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py --include-xts --host-group-completion`。
`controller-open-audit.json` SHA-256 为 `4b3111e1a3e5f117ce548d9fd4719c241da95b1300bb460eabd7e29722897707`。
113 项 Hi3372 主机工具测试通过，新 SDK 构建未执行。本节回验仅覆盖 309 应用身份。

### 原厂成员请求之前的父连接上下文

固定 bmic 镜像中，`0x280f` 标签处理按成员构造 `0x40170`，动作表将该消息交给
`0x59280`。在这条分支，`0x5909a` 构造 `0x00b0`，`0x592e8` 将它通过 `a2`
交给同一个 ROM 发送服务。构造尺寸为 34 B 加每成员 26 B，单成员是 60 B。`0x00b0`
的声明长度为包内偏移 2–3 的小端值加 4，`0x00b1` 的构造也写这种封套。
`0x00b2` 继续使用偏移 2 的单字节长度加 3。

方格 `0x00b0` 接收动作 `0x58f68` 可在父连接对象偏移 184 安装协商缓存。`0x00b2`
动作 `0x6b146` 对同一父连接先查这个指针，缺失就退出。其后使用包内偏移 3–5
查父组、标签和成员项，并检查该项是否已启用。`0x2810` 仍需命中真实成员才能推进
`0x40165`。静态关系给出了第一处运行时判别点：孤立提交 `0x00b2` 无法覆盖前置
协商。`0x00b0` 是已确认的上下文来源，尚无证据证明它是所有版本或状态下的唯一来源。

复用 309 的既有保护父链入口观测。v2 在同样四条记录的容量内纳入 `0x00b0/0x00b1`，
每条至多 64 B，完整复制后仍交原厂接收。截断、声明错误、超长及溢出都保留失败状态。
退场读者按各自封套解码，并报告在同父连接上先于 `0x00b2` 出现且组和标签相符的
单成员 `0x00b0` 记录索引。一项匹配仍只证明入口身份相符，鉴权后分派、上下文安装、
原厂应答和 RF 继续取独立证据。历史 v1 日志不具备观察 `0x00b0` 的能力。

候选 `build-fangge-vendor-precursor-309-20261206-r2` 沿用现有 309 构建配方。签名
`ccd853f7565b2fb6c9ed335e92e6f2fde3eead32980c2ba376312b886de310d1`，包
`53a7432af205b6af81b3a80e20ebac977e63e8f3f238a532a83c153afce0aeaa`，只写应用
`[0x230000,0x3bc000)`。冻结一轮 30 秒方格 G／309 T 控制观察，沿用方格签名
`826e0f2d…`，无自动重试、PCM 源和 IQ。原厂 `0x2810` 应答及双端 OPEN 门槛继续保留。
该轮只区分前置包是否到达 309；在已鉴权条件、同组和清退证据满足前，仍不进入双向 PCM。

源码构建通过，7 项 LLCP ASan/UBSan 测试和 115 项 Hi3372 工具测试通过。原 ccache
权限、C 类型及测试目标选择失败保留在 `artifacts/ws63-audio/hi3372-vendor-member-contract-20261206/`。
同目录 `controller-open-audit.json` 的 SHA-256 为
`bfa7060bb3723bdc5b04482bd7dfce2b5ead3ff1cf57fe7c5d36cf06886b76cf`，复现沿用上节命令。

#### 2026-12-07 方格 G／309 T 前置包实板结果

`83a203a05` 冻结的一轮已执行，309 观察 30.014141 秒，零重试。方格继续使用
`826e0f2d…`，本轮写前和结束后的 ACPU、Controller 代码身份均通过，未烧录方格或
触发 BCPU 断点。309 应用写前保留 1,622,016 B，SHA-256 `837a4c20…`，末扇区与
此前原始备份匹配。写后整区及擦除尾部逐字节匹配，SHA-256 `df2309c4…`，回读前后
CPU 均运行。309 使用当前主线构建配方，早于本节的固件还存在其它主线源码差异。
本轮的判据是同次入口顺序与身份，未使用跨版本性能差推断原因。
写前工具在生成完整回读结果后因手写长度断言错误退出。冻结脚本按终址减起址重新核对
读回长度、备份哈希及两段逐字节一致的结果，匹配后才运行烧录流程，未重读或重刷。

| 观察边界 | 结果 |
|---|---|
| 方格 Host 与 Controller | 两个 SSAP AP 的 OPEN 方法应答成功。`0x2811` 组 8、成员 `0x00a2`，`0x280f` 原始状态 0 和成功标签事件之后提交 `0x2812`，原始状态 0。成员 UP 和 DOWN 各一，Host 解绑，`0x2804` 成功删除组。 |
| 309 受保护父链入口 | 同一 generation 1／ACB 0、对端 `eeef339b8d5c`、SED `0x0f00`。先见 60 B `0x00b0`（reference 108，偏移 4–5 为 `08 00`，偏移 33 成员数 1），再见 36 B `0x00b2`（reference 110，偏移 3–4 同为 `08 00`）。两条完整，ignored 和 overflow 均为 0，`0x00b1` 和 `0x00b4` 均未见。入口记录未证明逐包 MIC 或原厂分派成功。 |
| 309 对应的实际链接映像 | `0x33940e` 原厂 getter 返回 `0x3394b8` 的 46 条 6 B 描述项。逐项读取均无 `0x00b0/0x00b1/0x00b2/0x00b4`。当前 wrapper 只调整 `0x0022` 并增加标准 `0x0023` 至 `0x0026`，不会补这些原厂动作。原厂回退会在进入消息分派前查描述项和安全标志。分支静态可达 MIC failure 终止或 Unknown Response，运行期具体处置本轮未采到。 |
| 建链及退场 | 309 无 READY 或安装，父链断开 reason 17。故障退场记录 TXPD、缓冲、RX 和队列为 0，`native_retired=0` 与未安装一致。鉴权退休仍记录 `-9`。双端 RELEASE 未通过。原总判据仍失败，`native_auth_retirement_unverified`。PCM 源 0 秒、正式回调 0、IQ／RF 解码 0。 |

结果证实方格发起的原厂事务确有 `0x00b0` 前置步骤。309 现有原厂分派没有处理这对
入口报文的描述项。接续处理应把 `0x00b0` 的组参数与会话身份接到受保护父连接及实际
资源准入，再检查同事务 `0x00b2` 和原厂应答。不采用无关联的 `0x2810` 或固定应答。

旧服务观察器只登记了 v1 固件组合，本轮初次离线重放因此退出 2，原结果保存在
`independent-control-first.json`。改为同时识别两个精确签名／包组合，并分别要求对应的
UART 版本。重放同一原始数据后退出 1，保留 OPEN 失败和原验收门槛。历史 v1 重放
仍为一条 `0x00b2`、零 `0x00b4`、退出 1。未为此追加实板轮次。独立结果
`independent-control.json` SHA-256 `0dbf39846665592731145d63e519d337d990ef7a6a0b403685a70bfdafcc3457`。
ELF 描述项回查在 `309-vendor-descriptors.hex`／`.json`。使用
`objdump -sj .btc_text_flash --start-address=0x3394b8 --stop-address=0x3395cc ws63-audio.elf`
读取，并按 46 条 6 B 记录解析。Python 全量 1972 项在加上本机固定 `sparklink-sim/src`
依赖后通过，首次缺依赖日志保留。Hi3372 定向工具全量 115 项复测通过。

#### 309 原厂前置协商上下文

新增 `--query-vendor-context`，仅在已知对端、已鉴权且两项 PCM CONFIGURE 通过的
309 T 候选启用。配置中的集合、成员标签、周期和 SDU 长度来自同一次已接受的服务
事务。实际 C 在原厂 RXPD 错误筛选后的 LLCP 入口复制完整包，要求当前 MIC 使能、
SED 保护以及借用范围全部落在 EM。部署构建审计只允许原厂 `recv_llcp_isr` 调用该
入口，并核对 RXPD 错误分支和当前 MIC 检查。这里的依据是本机链接指令，未单独
注入错误 MIC 进行硬件对照。

复用父链的四条收包 FIFO，由同一个 Host 工作任务独占解析。当前只接单成员且双向
320 B／10 ms 的 bmic 组合。`0x00b0` 取组／标签、偏移 6 的组周期、偏移 33 的成员
数，以及偏移 50–52 的两个紧凑 SDU 长度。原始报文与方格构造指令对应到 80 tick、
两个 320 B。`0x00b2` 仅在同父代次已有有效 `0x00b0` 后检查身份、成员槽和 30 位
时刻编码。重复一致的包只记数，冲突以及超出两秒本地接收期限的包拒绝。退场销毁
待处理报文和上下文，保留不含报文缓冲的摘要供任务输出。没有调用无线资源安装、
回复或 PCM 回调。`QUERY_VENDOR_CONTEXT` 的解析与退休语义用同轮原始入口字节
独立核验，不能提升 OPEN 或 RELEASE 原门槛。

两个 C 夹具报文已与本机 2026-12-07 实板 `independent-control.json` 逐字节核对，
15 项 LLCP／父连接 ASan/UBSan 通过。首轮夹具的销毁返回值预期、SDK 枚举告警及
链接审计对符号后缀的识别错误均保留并复验。116 项 Hi3372 工具和 13 项部署工具
验证，候选 SDK 最终链接通过。构建证据留在
`artifacts/ws63-audio/hi3372-vendor-context-20261207/` 与
`artifacts/ws63-audio/build-fangge-vendor-context-309-20261207-r3/`。

新 309 签名 `7ae73ac5afed10f5d8e2e4bf5bd88e044cd4f1fd9d07366b23c3c548b180dd9d`，
FWPKG `b3ecf151efb3dbc2f8f8288e703f70bd01f81870619c53e92854a7eea0954670`。
用同一方格签名及一轮 30 秒控制观察，只写 309 应用 `[0x230000,0x3bc000)`，
源码／固件哈希通过清单复核后执行，零重试、无 PCM 源及 IQ。当前验收验证同事务
受保护上下文的准入、解析、保留与退休，后续仍需用本机资源调度和实际发送完成
确认原厂应答、双端 READY 和 RELEASE。

#### 309 同事务 B0/B2 准入及退休实测

用 `d933530dc` 的方案执行一轮方格 Hi3372 G／23121309 T，无重试。309 整段 AP1
回读 1,622,016 B，SHA-256 与上节 `7ae73ac5a…` 签名一致，回读前后 CPU 均在运行。
方格保留已部署的 ACPU `826e0f2d…` 和原厂签名 BT `79ff4ed4…`，同时核对两者在板的
代码信息。本轮 UART 观察为 30.022 秒，PCM 源运行 0 秒，正式 PCM 回调和数字消费未
执行，E310 无 IQ，CRC 解码及逐包关联均为 0。

| 验收项 | 实板证据 |
|---|---|
| 原厂 group 与 member | 方格 `0x2811` 原始完成 status 0，组 8，单成员句柄 `0x00a2`。原始 `0x280f` 成功后提交 `0x2812`，原始状态 0，Host 记录一次成员 UP，之后一次 DOWN，原因 16。`0x2804` 原始完成 status 0，Host 组节点和成员记录已清除。 |
| 309 入站原厂事务 | 同一受保护父链 generation 1／ACB 0 上收到一次 60 B `0x00b0` 和一次 36 B `0x00b2`，入口引用分别为 106、108，保护配置 `0x0f00`。同一组 8、标签 0、成员槽 0、80 tick、双向 320 B，`0x00b2` 原始 instant 29924。记录溢出、拒绝和重复均为 0。独立解析由两条入口报文重算身份和字段，得到 `matching_vendor_context_retired`。 |
| 退场及原始判据 | 309 没有 READY 或安装记录。父链关闭后 `SERVICE_CHANNEL_FAULT_RETIRED` 的 epoch 为 0、故障 `-8`，TXPD、缓冲、各队列和关联归零。原厂上下文独立报 `retired=1`。认证适配器报 `-9`，总结果保留 `native_auth_retirement_unverified`。方格收到 SSAP RELEASE 应答 `0502010c020c`，正常 RELEASE 未通过。 |
| 下一验收边界 | 本轮没有执行应答端 `0x2810`，也没有捕获 `0x00b4`。方格本地 UP 和 309 本地上下文准入分别成立。当前候选仍需验证原厂应答进入正确事务、双方安装和 READY，再验证正常 RELEASE 及 320 B／10 ms 双向正式 PCM。标准 `0x0022` 独立验收。 |

归档目录为 `artifacts/ws63-audio/hi3372-vendor-context-20261207/`。309 按直接部署授权
保留该候选，`309-before/` 是本次写入前同区间的完整备份。`plan.json` 内沿用的
`restore_309` 与 `flash_backup_sha` 是旧轮字段，本轮 runner 以 `309-before/` 和
`frozen.sha256` 为准。另有 1972 项 WS63 Python 工具测试通过。离线复盘与证据校验命令如下。

```sh
trial=artifacts/ws63-audio/hi3372-vendor-context-20261207
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$trial"
python3 tools/ws63_audio/verify_evidence.py index "$trial/evidence-index.json"
```

复盘以退出码 1 保留总失败，41 个证据文件的 SHA-256 均匹配。

#### 方格原厂应答端的两个成员状态

对实际使用的 `79ff4ed4…` bmic 签名 Controller 和配套 ROM 符号做离线复核。
长版 B2 成功分支 `0x6b124` 调用 `0x55630`，将父连接、成员索引加 `0xa0`、组和
标签写入 6 B，交给 `hci_gle_send_evt_msg`，内部消息号 `0x30038`。这是 ROM 发送
入口的参数。它到 Host 后的原始事件码仍须实收核对，历史 `0x0038`、`0x003a` 各自
保留原义。本分支 `0x6b13a` 调用 `0x55688`，查找到成员对象后请求切到 `0x153`，并
设置消息 `0x4016f` 的定时器，原始参数 500，单位尚未核对。

| 本机边界 | 固定镜像所示条件和动作 |
|---|---|
| 应答端成员 `0x153` | `0x6f0a0` 获取五行成员状态表，`0x6f0ce` 调用 ROM `fsm_register`，实例类型 `0x39`。`0x153` 对应 `0x12805 → 0x557b8` 接受、`0x12806 → 0x55900` 拒绝、`0x8001e` 和 `0x4016f` 定时器。接受处理从参数句柄减 `0xa0` 查对象，按同一实例取消该定时器。后续空口输出未实证。 |
| 应答端标签更新 `0x2810` | 组状态 `0x14a/0x14b/0x14c` 进入 `0x51f60`，`0x51c96`／`0x51cb2` 要求通过该命令的成员映射所选对象状态等于 `0x152`，并检查同一组的标签和有效项。组上下文的另一个入口 `0x52060` 先传原始状态 11 给 `dm_gle_send_status_evt`，应与状态表路径的实际完成区分。通过组校验后仍需看到 `0x40165` 和 `0x00b4` 的构造及发送。 |

两个状态值对同一时刻的同一个成员互斥。只看到入站 B2、`0x30038` 或本地成员 UP，
都不足以选择 `0x2810` 的提交时刻和参数。仍需实证标签命令选中的句柄、实例和状态，
核对它与同一物理父链和原厂组事务的关系。出现 `0x153` 时，继续观察原厂接受
`0x2805` 及状态转换；只有标签门槛成立才在该事务上验证 `0x2810`。原厂应答实板需要
一个能发起完整 B0/B2 并让原厂 T 产生真实入站成员的诊断入口，或具备同版路径的原厂
陪测端。当前配对中方格是发起端，309 能辨认上下文，尚无已验证的兼容应答。缺这项
输入时再次执行相同观察只会复测已经证实的 B0/B2 准入。

复现命令为 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py --include-xts --host-group-completion`。
输出见 `artifacts/ws63-audio/hi3372-vendor-responder-states-20261207/controller-open-audit.json`
的 `profiles.bmic.vendor_response_states`，SHA-256
`10076920d47b385fb9d6b2d6731bc357b0420fa6491ec4596873848a4beb8f5a`。
117 项 Hi3372 Python 工具测试通过。本次只有离线核对，新增 SDK 构建、实板轮次、PCM 和 IQ 均为 0。

#### 方格 G 的 B2 调度分支实测

`0x6af04 → 0x54dec` 登记的是调度回调。`0x54e2c` 通过 `evt_task_gle_acb_add_instant_prog`
登记 `0x54d94` 和服务记录传下的参数。`0x54dac` 处已查到 Controller 成员；它随后要求
成员 `0x151`，再在 `0x54dca` 检查原始参数。非零进 `0x54b9e` 的调度路径，零经
`0x54d48` 转换到 `0x152`。原厂调用链中能看到从槽的 32 位值减去其 16 位字段后取低
30 位的计算，字段的通用定义和时钟域继续待证。该处参数也不能用 B2 线上 instant 代替。

一次方格 G／309 T 控制观察，冻结前已确认 `4ae72bb3d` 及两板装机身份，方格原厂 BT
`79ff4ed4…` 和 ACPU `826e0f2d…` 均保留。309 AP1 回读 1,622,016 B 与 `7ae73ac5a…`
逐字节一致。两板各复位一次，写 Flash 0 次。单次硬件触发在 `0x54dac`，检查触发原因，
只读取所属成员的三处 32 位字段。原触发器和寄存器恢复，确认 BCPU 恢复运行，方格
运行结束后的 ACPU 快照也完成。暂停开销未作时序标定，这轮只用于分支与身份判别。

- FangGe 的快照为父连接 1、内部成员 2、状态 `0x151`、成员槽 0、标签 0、原始参数 `1`。
  同轮的 `0x2811` 真实分配句柄 `0x00a2`，标签回报先于 `0x2812`。309 在父代次 1／ACB 0
  接收同组 8／标签 0／成员槽 0 的唯一长 B2，原始 instant 31284，且其 B0/B2 上下文已退休。
  复盘依据明确的句柄换算和唯一事务，结果为 `nonzero_schedule_operand`。该输入在这次回调
  选择排程分支。后续状态或调度完成需要单独取证。
- 本轮方格原厂组和成员有本地清退记录，309 无 READY，双方正常 RELEASE 未通过，
  `0x00b4` 接收为 0。原总判据保持 `native_auth_retirement_unverified`，退出 1。
  观察窗 30.026 秒，PCM 源 0 秒、正式 PCM 回调及消费未执行，IQ、CRC 解码和 RF 关联均为 0。
- 当前固定配置下直接在该次发起事务的这个入口调用 `0x2810`，缺少 `0x152` 成员前提。
  下一次实板判别应观察真实应答端的 `0x2805` 和成员状态、实际调度安装及其控制输出。
  若出现进入 `0x152` 的同事务证据，才进入 `0x2810`/`0x40165`/`0x00b4` 的原厂分支验证。

原始目录为 `artifacts/ws63-audio/hi3372-b2-instant-callback-20261207/`。
`trace.tcl` 和 `run-once.sh` 是这轮专用的冻结调试入口。离线复盘继续使用
`PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$trial"`，
其中 `$trial` 为原始目录。初版分析器误读 `label_before_create` 键，保留为 `independent-first.json`，
修正后使用相同原始数据，上一轮结果也复盘并保持逐字节一致。41 项证据哈希匹配。
复用本节前的静态审计命令，`controller-open-audit.json` SHA-256 为
`b1869da376ad7d5e356805e5fea1d70be1601ce53a5ff43f4330889597543780`。118 项 Hi3372 和
1972 项 WS63 Python 工具测试通过。本轮两板复用已构建的固件。

#### 方格 B0/B2 与 309 父链排程对照

在受保护的单成员原厂控制路径复用同一个接收 FIFO、父链代次和退休记录。B0/B2
各自验证完整包长、组、标签、版本和来源。字段表中的偏移从 LLCP 包起点计。

| 字段 | 已复核的 bmic 固定镜像指令 | 309 用法 |
|---|---|---|
| B0 两个 24 位逻辑身份，字节 9 和 12 | `0x590f6–0x59106` 从成员 +1292/+1296 打包，`0x55560–0x55572` 读回。+1292 也进入本镜像的受保护成员终止构造。 | 检查两个值相同且非零。对照 309 的 GFSK 候选时复用同步字校验。 |
| B0 两个 20 位 SDU 周期，起始位 120 和 140 | `0x59108–0x5914e` 存入打包区，反向 `0x5378e–0x537bc`。 | 各为 10000 µs，与已武装 80 ticks 一致。 |
| B0 双向 PDU 上限，起始位 426 和 439 | `0x55452–0x5547e` 解包两个 13 位值。 | 各为 327 B。320 B 仍为纯 PCM，另按候选的 PHY、安全和时隙预算计费。 |
| B0 双向槽参数，起始位 452 和 464 | `0x554c4–0x554e4` 解包两个 9 位值。 | 各为 24 ticks。当前本地候选的两槽合计 6000 µs，再检查父事件、T 接收提前量和保护时间。 |
| B2 选择值、十字节信道图 | 字节 10 的低三位为零时，`0x6ae54` 从成员缓存取图到字节 11，`0x6b11a` 读回，`0x35f76` 清除保留位。 | 仅接收该分支的非空有效位形图。用本机转换器和首事件父图时间线比较 SED 形式。 |
| B2 字节 6–9 的候选时刻 | `0x6b0fe` 写成员槽 +96，`0x54bc0` 读取，`0x54c36` 进入 `0x3ead8`，其 `0x3eb22` 写入调度对象。该路径可能还应用原厂跨时钟修正。 | 条件性映射为 G 的 30 位 tick，保留建议时刻，再依据同一父连接的新鲜引用检测本机放置和跨图切换。 |

309 的 `vendor_radio_compare` 在任务中执行一次，复用本机同步字、GFSK 完整 airtime、
槽预算、父窗口和首事件图选择器。跨越切换、计划引用不一致和图比较失败都保留结果。
本阶段尚无写 SED、资源租约、发送应答或厂商成员安装。命中比较只表示当前
WS63 候选模型可用，原厂实际 PHY、CRC 初始化及 `0x54bec` 分支的时钟修正还需验证。
B0 字节 23–30 的两个 32 位值尚未接入 CRC 配置。SDK ELF 显示比较函数
入口栈帧 432 B，另计被调函数及调用者，本轮未量化整条链路的硬件栈水位。

`QUERY_VENDOR_RADIO` 和 `QUERY_VENDOR_RADIO_MAP` 只在退场后由任务输出。
`compare_native_parent.py` 独立从原始 B0/B2 解码同一组字段，保留
`open.vendor_radio` 的匹配或阻塞及原 OPEN 和 RELEASE 判据。
`audit_controller_open.py` 的 `profiles.bmic.vendor_radio` 对应固定镜像中的指令范围。

```sh
t=artifacts/ws63-audio/hi3372-vendor-radio-20261207
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$t"
CCACHE_DISABLE=1 cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-fangge-radio-clang-r1 \
  -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
CCACHE_DISABLE=1 cmake --build /tmp/ws63-fangge-radio-clang-r1 -j 10
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-fangge-radio-clang-r1 -R '^native_llcp_' --output-on-failure
```

SDK 复现见 `build-fangge-vendor-radio-309-20261207-r1/driver-command.json`。
签名应用 SHA-256 `2869e778153a7dab0985eec0a2e980c1ca71bd1057eef1f42699888829e7b8f1`，
FWPKG `c10a33cfe79d372fdc6de42857f2b8b46520551c0fd630e41f43c1cccfca4183`。
ASan/UBSan 夹具涵盖同事务接收、其他代次、模式／长度／图拒绝、图匹配、不匹配和退休。
时钟、父图与 SED 寄存器由夹具提供。全量主机 C 1762 项、Hi3372 工具 120 项和烧录身份
工具 13 项通过。第一次全量构建触及 /tmp 配额，已在忽略的工作目录重新全量构建并测试。
同一读者重放上一轮控制结果与旧 JSON 逐字节一致。

**实板结果。** 使用 `d385d8f4c` 的 309 数据面文件和既有方格 ACPU `826e0f2d…`、
原厂蓝牙核 `79ff4ed4…`。方格 G／309 T 一轮，观察 30.022 s，PCM 源 0 s、IQ 0、
CRC 解码和 RF 关联均为 0。309 应用写入前备份与写入后独立 AP1 回读均覆盖
`[0x230000,0x3bd000)` 的 1,626,112 B。运行态身份等于冻结签名和擦除尾部，整段
SHA-256 为 `3d1f0c0d1b14440d8af27587fbb1e34fef69e532ffed7b8cf76280e3f1c3d43b`。
固件保留在 309，方格未烧录。两板观察退出均为 0，退场后探针及串口已释放。

- 真实 `0x2811` 完成状态 0，组 8 返回成员 `0x00a2`。同组 `0x2804` 完成状态 0，
  Host 节点已移除。两条 SSAP CONFIGURE 均取得成功响应。
- 309 在保护父代次 1／ACB 0 取得 B0、长 B2 各一条，无溢出，同组与标签匹配。
  B2 候选 instant 30164，引用序列 111，本机条件投影相对父事件 500 µs。
  比较在 `WS63_VENDOR_RADIO_WINDOW` 返回 `AUDIO_E_RESOURCE (-13)`，没有到首事件图检查。
  309 T 的前保护和接收提前量两项已合计 1500 µs，尚需加父事件占用。此前同一连接引用
  98 的父事件读回占 8 ticks，若当时占用相同，最早允许相位为 2500 µs。
- 这证实收到的 B2 通过当前 WS63 时间模型，在本地排程准入遭拒。方格真正使用的事件参考、
  发送时钟域和两个成员的实际 RF 窗仍需取证。309 没有安装成员、READY 或双端正常 RELEASE，
  未见 B4，保持整体 `native_auth_retirement_unverified`。本轮没有触发 `0x2810`，也没有
  调整保护、时隙或音频配置。

**发送侧定位。** 方格在 `0x55064` 调用 `0x54e32`，将临时表 +46 与成员槽 +92
组合，并根据另一个已存在组的时间基准归一。返回的值在 `0x5506e` 写到成员槽 +100。
`0x54f0e` 首建分支在 `0x54f1a` 调用 `0x33cb8`，使用父事件表中的周期项与时间基准，
其结果加槽 +100，再按 30 位取模，写到成员槽 +96（`0x54f64`）。已有组分支沿自己的
周期推进，加入槽 +92 后于 `0x54fd4` 写同一位置。长 B2 的 `0x6ae0e` 读取 +96，
随即写入线上字节 6–9。审计报告针对此链修正了接收侧调度调用点为 `0x54c36`；
`0x54bc6` 是它之前的查表调用。

下一次实板判别应在这条生产路径上记录实际写入分支、父事件基准、槽 +92/+100 和
最终 +96，并用同事务 B2 与 309 的引用配对。由此区分原厂真实相位约束与 309 的
事件基准或相位换算错误，才能决定使用正常原厂参数入口还是修正 309 的时钟投影。
另需实证原厂 `0x2805` 接受及同事务的实际控制输出，再继续 `0x2810` 条件。

原始目录见 `artifacts/ws63-audio/hi3372-vendor-radio-20261207/`。
`independent-control.json` SHA-256 为
`030e93d6a19eb3b85ecc75aad0804bbfb4ac0b85cfa5686f89a50321d7c83093`；
`controller-phase-audit.json` SHA-256 为
`433a0e0f7794db8b90a89d10d90db8296e797209d0fa28eb028e283f8460d051`。
阶段证据 132 项、固件构建清单 1216 项完整性核对通过。主机全量工具 1972 项通过，
补齐本机 `nearlink_sdr` 导入路径后复测。首次缺依赖的原始日志亦保留。

#### 方格组首建时刻写入实测

复用上轮装机的两个签名应用，新增一次方格 G／309 T 诊断观察。两端均未烧录，
309 AP1 完整回读再次匹配 1,626,112 B。两板各正常启动一次，观察 30.016 s，
PCM 源 0 s、IQ 0。方格只在 `0x54f64` 进入一次硬件执行断点，读取寄存器和四个
成员字后恢复原触发器并继续运行。已观测到命中至恢复的主机墙钟 340 ms，
不用于推定实际停核精确时长或空口时延。两端采集和快照正常退出。

| 证据 | 同一受保护组 8／标签 0／成员槽 0 |
|---|---|
| 方格原厂组回执 | `0x2811` 状态 0，成员 `0x00a2`；探针身份中的内部成员 2、父连接 1 与 Host 相符。 |
| 方格 `0x54f64` 首建分支 | 基准寄存器 30000，槽 +100 为 4 tick，槽 +92 为 0，待写的成员时刻及组基准均为 30004。 |
| 309 接收与退休 | 唯一长 B2 的 32 位时刻等于 30004，前置 B0 与成员身份匹配。B0 周期 10000 µs，PDU 327 B，双向槽各 24 tick。组及上下文分别清退。 |
| 309 本轮时间判别 | 投影阶段 3 返回 `AUDIO_E_ARGUMENT (-1)`，未进入父窗口计算。该接口对零 lead 或超出允许区间都可返回此码，本轮日志未保留计算前的原始远端 tick。 |

独立读者在 `open.vendor_phase_writer` 同时验证了写入算式、原厂成员句柄换算、
实际 B2 和触发器恢复。硬件实证表明这一次 **4 tick 由方格生成**。在无断点的
上一轮，309 同样测到 500 µs，并在窗口准入返回 `-13`。两轮分别保留。
尚无两端同一无线事件的实际时钟配对和空口排程证明。

固定镜像内，`0x33cb8` 在 `0x33ce6` 取事件参考对象 +12，`0x33d0c` 取连接对象 +96，
`0x33d16` 用两者与选定计数作乘加并取 30 位，形成 `0x54f1a` 返回的发送方基准。
`0x5299a→0x527d6` 对首成员索引返回零，并于 `0x5299c` 写入成员槽 +92；
不能用添加虚假成员的方式改变该值。现有 `0x2811` 固定组 API 未提供独立首事件相位参数。
在保持 309 父窗口准入的前提下，下一项需核实方格的实际调度入口能否通过正常参数选择
生成双方可保留的相位，或取证按原厂条件生效的后续时刻更新。仅重写 B2 或单端延时会破坏
首事件身份，不能作为兼容实现。

以无断点轮的 80 tick 父周期、8 tick 父事件读回和 48 tick 双向占用代入本机模型，
当前允许的候选相位为 20–28 ticks。此范围随实际父事件及控制器配置变化，进入窗内
仍要复核事件时间线、可用资源和实际安装。

本轮仍缺双方真正安装、`0x00b4`、双端 READY／正常 RELEASE 和正式 PCM。
总体结果仍为 `native_auth_retirement_unverified`。原始目录
`artifacts/ws63-audio/hi3372-b2-phase-writer-20261207/` 含 `trace.tcl`、`run-once.sh`、
309 回读、两个观察窗口和独立结果。可复用上一节离线命令，参数换成本目录。
审计 JSON SHA-256 `3571800ab86223695581db720d6fc05fa50ede81ae3310cec9308fac191aaeb0`，
独立结果 `837a3c44ac337208777fa873f039f692e4b493d021f240d6208e1a9b8e8db9d5`。
121 项 Hi3372 工具测试和 1972 项 WS63 工具测试通过，两个前序试验的 JSON 复盘
逐字节一致，111 项证据完整性核对通过。SDK 和主机 C 固件夹具沿用上一轮已验证版本。

#### 原厂标签更新的时刻来源

固定 bmic 的 `0x2810` 解包器 `0x4d834` 消费组、标签、成员数三个单字节及
每成员 16 位句柄。它不读取由 Host 指定的绝对时刻或首事件相位。
`0x51eba` 取已有组对象 +76，下交 `0x53876`。后者从连接事件参考和调度状态
计算未来边界，算式中最低前推量为原始值 2400。若该成员原时刻尚未越过边界，
`0x53914` 每次推进槽记录 +72 的整组周期，按 30 位回绕，直到满足未来条件。
这里的整周期前推保留该成员原有时间轴的组内相位。

`0x51ee2` 还会从参与成员的结果中选择共同未来基准，再以其调度对象 +444 作每成员
换算。最终数值经 `0x52010` 传入原厂应答服务，`0x6a9c6` 保存在服务记录 +4，
从 `0x6aa4e` 取回后由 `0x520f0` 写到 B4 字节 6–9。进一步追到
`0x54eea–0x54ef8`，原厂取被选成员槽记录的 +80 与 +76 的差，无符号除以 125，
写到初始化参数 +32。构造器 `0x3e49c–0x3e49e` 将该值保存到子链 +444。
线上时钟投影继续待验证。原厂 `0x2810` 的 `0x152` 成员状态门槛继续适用。

这条已核对的入口没有 Host 可填的首事件相位字段。现阶段无法通过该命令请求一个
20–28 tick 的独立偏移。在保持方格为 G 的互通路径中，下一步应核对正常资源模式及
同一父连接调度能否容纳原厂先后顺序，或验证一个实际支持重选相位的配套 Controller
入口。仅让本地发 B4 或绕过成员状态不会补齐这段协议。

离线复核由 `audit_controller_open.py` 的 `profiles.bmic.vendor_label_timing` 输出。
证据位于 `artifacts/ws63-audio/hi3372-phase-admission-20261207/controller-open-audit.json`，
SHA-256 为 `18f3bccca3311d86802513a365af9d189e6ee9ec87abb1b831b4361b2cfee5af`。
122 项 Hi3372 工具测试和 1972 项 WS63 工具测试通过。本节无新增实板轮次。

#### 首建 B2 的组相位输入

同一固定 bmic 镜像的原厂成员创建在 `0x534ca` 进入 `0x5344c`，随后调用 `0x53106`。
组对象 +46 初始化为 `0x00ff`，清理路径也恢复该值。`0x53116` 保留已分配的值。
未分配时，`0x53126` 以当前父连接对象 +69 的 6 B 键查找已有调度记录。查到时，
`0x366ac` 按记录身份刷新 +16；`0x53136` 根据记录 +6 的标志选原始增量 20 或 40，
加到 +16 后对组对象 +68 取模，写入组相位 +46。查不到时，`0x530b8` 使用组 +66／+68
构造调度请求，取 `0x46bf6` 返回的请求 +24，按返回状态决定是否对组周期取模，再写
入同一字段。`0x54e32` 将该字段与成员槽 +92 组合，归一后写入 B2 首建使用的槽 +100。

该指令链已经把实测 4 tick 的来源缩小到组相位选择和归一两个环节。历史断点只记录了
最终 +100、成员 +92 和父参考，未保存 +46 或所选分支。当前还不能把 4 tick 归到任何
一个增量或固定原厂下限。两个增量来自方格内部调度数据。没有证据表明 Host 可单独指定
它们，或它们与 WS63 的 G/T 保护时长采用同一时间参考。

下一次判别需要匹配同一组和父连接，记录实际走的是已有还是新调度，及 +46、其输入、
最终 +100 和实际 B2。停核取证只证明指令路径。进入正常互通还需由正式配置得到双方都
可预约的相位，在无断点试验核对实际事件并验证原厂应答、READY 与清退。历史 500 µs
窗口失败保留，现有保护门和原厂标签成员状态门继续适用。

使用上一节同一审计工具复现，结果在 `profiles.bmic.vendor_radio.b2_group_phase`。
原始 `artifacts/ws63-audio/hi3372-phase-admission-20261207/controller-open-group-phase-audit.json`
SHA-256 为 `5dc9d73acadd116237f6d2fe4f6fea55ffcb2169c8f64d7a78a645e4de223f81`。
122 项 Hi3372 工具测试通过，含各分支和存储指令的损坏拒绝对照。新增实板轮次为零。

#### 方格首建实板进入新调度分支

方格 G／309 T 固定一轮。使用上一轮相同的签名应用 `826e0f2d…`、`2869e778…`
及方格原厂蓝牙镜像 `79ff4ed4…`。方格 ACPU 和蓝牙代码信息与冻结参考吻合，309 AP1
全区 1,626,112 B 回读一致。两端各复位一次，无 Flash 写入、无重试。309 观察窗
30.025 s，实际 PCM 源 0 秒，IQ 和 RF 解码包均为 0。

| 同事务证据 | 实测 |
|---|---|
| 方格原厂组配置与清退 | `0x2811`、`0x2804` 原始 Controller 完成均为 0。组 8、真实成员 `0x00a2`，Host 成员及组条目清除。 |
| 方格 `0x5312a` | 请求组 8、标签 0、父连接 1。组 +46 为 `0x00ff`，+68 为 80。`0x36504` 对该父连接返回零，后续走 `0x53164 → 0x530b8` 新调度分支。 |
| 同事务 B0／B2 | 309 从已保护父代次 1／ACB 0 收到同组同标签的 B0 和唯一长 B2。B2 正文 33 B、总长 36 B，首事件 `instant=33364`，上下文正常退休。未见匹配 B4 入站。 |
| 309 时间及安装 | 引用序列 113，投影相位 500 µs，在父窗口阶段 4 返回 `AUDIO_E_RESOURCE (-13)`。未进入首事件图复核及安装。 |

方格仅命中一次断点，探针状态和蓝牙核运行态恢复。命中至恢复为主机墙钟 288 ms。
这个观察证明本轮走的是新调度分支。该次断点未取 `0x46bf6` 返回值或最终写回的
组 +46。309 阶段 4 结果与早先无断点轮一致，两个结果各自保留。原厂组分配／清退
通过，整体仍为 `native_auth_retirement_unverified`。此轮未提交 `0x2810`，双端
READY、正常 RELEASE、正式 PCM 和空口仍待验。

后续判别点是 `0x53102` 的调度结果写回，再与 `0x54e32` 的归一及同一 B2 对照。
固定镜像的 `0x530d6–0x530ea` 将两个原始值 2、组 +68 及调度标识交给原厂调度器。
这些操作数的完整调度含义及 Host 可配置来源仍须核实。两端共享的合法事件得由正常
协议产生并通过无断点实板验证。保持现有 WS63 父保护和原厂应答成员状态门。

原始证据位于 `artifacts/ws63-audio/hi3372-b2-phase-selector-20261207/`。
独立判读 `independent-control.json` SHA-256
`6c7aaf1f8dd8f7f02d658cd61657907dac3ce71898b77fad599ec84a68f01c22`，封存 108/108 项通过。
复用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <试验目录>`，
整体退出码为 1，分项见 `open.vendor_phase_selector` 和 `open.vendor_radio`。
123 项 Hi3372、1972 项 WS63 工具测试通过，上一轮相位写入证据的回放逐字节一致。

#### 原厂新调度直接写入 4 tick

沿用相同固件、配组参数及方格 G／309 T，先后各冻结一轮。两轮均通过方格 ACPU／
蓝牙代码信息检查及 309 AP1 全区 1,626,112 B 读回。每轮分别复位两板各一次，没有
擦写 Flash、PCM 或 IQ，也没有自动重试。

| 轮次 | 同事务结果 |
|---|---|
| 首轮，观察 30.005 s | 命中实际写回后的 `0x53104`。调试器以错误的外层返回地址期望拒绝读取相位值。此时实际链接寄存器为原厂选择函数的本地返回 `0x530f6`，蓝牙核恢复。309 收到 `instant=30564` 的长 B2，投影 500 µs，父窗口阶段 4 返回 `-13`。 |
| 修正取证轮，观察 30.021 s | 同一断点读到本地返回 `0x530f6`、保存的外层返回 `0x53452`。组 8 周期为 80，调度请求栈 +24 原值 4，写回寄存器 4，实际组 +46 读回 4。该次取模结果没有改变数值。 |
| 修正轮的 309 | 代次 1／ACB 0、组 8／标签 0 的同事务 B0 和长 B2，`instant=32484`。引用序列 106 下投影仍为 500 µs，在同一阶段 4 返回 `AUDIO_E_RESOURCE (-13)`，未安装成员。 |

两轮 `0x2811` 均成功，真实成员为 `0x00a2`，同组 `0x2804` 及 Host 清退均成功。
修正轮命中至恢复主机墙钟 372 ms，探针退出及运行态恢复均有回执。板端数据证明首建
相位从方格原厂调度输出就是 4，组内取模没有缩小它。309 将候选起点投影到父事件后
500 µs，当前 T 提前量也是 500 µs，所以候选接收窗口从父参考开始，和任何正的父事件
预约相交。该推论限定在当前 WS63 时间投影及预约模型。两轮均未见匹配 B4，实际源
运行及 RF 解码均为零，双端 READY、正常 RELEASE 和双向 PCM 待验，原总判据仍失败。

固定 `0x46bf6` 有另一条需要区分的路径。`0x46c1e` 的主搜索按请求 +16 将候选扩展成
区间并在 `0x469ec` 检查已有调度记录。主搜索返回原值 5 时，`0x46c26` 转入
`0x46768`，后者可以在 `0x467f8` 改写输出，然后外层将返回值设为 0。两条路径都能
产生 `0x53104` 本轮所读的非零输出。当前证据还无法判定 4 来自主搜索或该回退，
也没有确认每个参与冲突判断的记录和其窗口长度。下一步应核对该次真正使用的选择
路径及父预约约束，找可以用正常配置共同表达的合法时间窗口，再进行无断点复核。
现有 WS63 父窗口防护和正常应答门槛保持适用。

证据目录为 `artifacts/ws63-audio/hi3372-b2-phase-store-20261207/` 和带 `-r2` 后缀的
目录。两轮 `independent-control.json` 的 SHA-256 分别为
`7fe9ebb04e34a7de05bbe399c159904cf54dec8c688adbc0446f8ac057fcb948` 和
`50a7a6e0c68f90da30d6b9f49fa42236e6be815c96567595947a9f54cdd0c9ba`。
`-r2` 的 `controller-open-phase-store-audit.json` SHA-256 为
`b86826a0b2007db37bad94a50b8df179c5a88fbabbd15fb8abec83864165da73`，封存 212/212 项。
工具复现沿用上节命令，分项为 `open.vendor_phase_store`。124 项 Hi3372 和 1972 项
WS63 工具测试通过，上一阶段两份诊断记录与首轮失败分别可逐字节回放。

#### 主搜索输出与原厂 ACB 预配置入口

方格 G／309 T 复用两板签名应用 `826e0f2d…`、`2869e778…` 和方格 BT `79ff4ed4…`。
方格 ACPU／BT 代码信息一致，309 AP1 读回 1,626,112 B 一致。固定一轮控制观察
30.008 s，各复位一次。没有烧录、重试、PCM 源运行或 IQ。方格取完两处值后恢复，
两个采集进程和探针正常退出。

| 证据点 | 同轮记录 |
|---|---|
| `0x530f2` 原厂专用调用 | 组 8，请求周期原值 80，长度操作数原值 2。这里的长度属于该次调度搜索请求；完整 IOB 无线预约和实际时长仍以实装与 RF 为准。 |
| `0x46c26` 原厂通用搜索结果 | 同一请求指针和保存的调用返回 `0x530f6`。主搜索原始状态为 0，返回相位 4；依据该分支条件，未进入原始状态 5 的回退。第一处命中至发起恢复 248 ms，第二处取证 90 ms，命中至运行恢复 206 ms，均为主机观测。 |
| 309 同事务 | 保护父链代次 1／ACB 0、组 8／标签 0 收到 B0 与唯一长 B2，`instant=33764`。父窗口比较引用 110，投影 500 µs，阶段 4 返回 `-13`，无安装。 |
| 清退与边界 | 原厂 `0x2811` 成功分配成员 `0x00a2`，`0x2804` 及 Host 清退成功。无匹配 B4，双端 READY、正常 RELEASE、双向 PCM 和 RF 待验。 |

原厂 LiveMic RX 的正常初始化另有 ACB 预配置入口。`liblivemic_service.a` 的
`bs_main_process.c.obj::bs_local_sle_state_callback` 在 `+0x64` 的组创建请求成功后，
依次于 `+0x76`、`+0x7e`、`+0x86` 读取最大连接数、选 ACB 参数、调用
`sle_set_acb_offset`，随后进入自动速率初始化。`bs_get_acb_offset` 对最多两个连接
选 Host 原值 40，超过两个选 80。匹配 Host 的 `sle_set_acb_offset` 接收一个
32 位标量，原厂消息保存该标量，`gle_aa_set_acb_offset_param` 将选择子 `0x0105`
和 4 B 标量装成 6 B，使用 Host 命令字 `0xfc0b` 进入发送器。上述是该 SDK 中正常使用
的入口及调用顺序。实际 DLI 事件身份、Controller 消费／生效、参数单位和对本次 G/T
组合的相位影响仍须独立取证。当前方格控制夹具没有调用这条初始化路径。

下一对照应先用原厂单／双设备档原值 40，保持组周期、SDU 和 309 保护门，记录原厂请求、
匹配完成以及后续 B2 的相位。只有得到双方可预约的窗口，才进行无断点建立验证。
不能将原值 40 当成 125 µs tick 数或 309 侧保护时长。此次未调用该配置。

原始证据目录 `artifacts/ws63-audio/hi3372-b2-primary-search-20261207/`。
`independent-control.json` SHA-256 为
`01d8aee4d63cc8a727c5de24b7f01e3c34a974f393bed14826b872d3397523ff`，整体退出码仍为 1，
分项在 `open.vendor_search`。原厂入口以 `audit_controller_open.py --livemic-acb-offset`
复现，完整输出 `controller-open-with-livemic-acb-offset.json` SHA-256 为
`331ae3dced2fe31b023b7dbd48d18a0491bc99410794ddf739e3208c3bf93edc`。

#### 原厂 ACB 参数对照候选

单对单原厂兼容的下一步固定为方格 G、接 E310 的 23121309 T。本轮先检查原厂 `0xfc0b` 的真实完成和退休，再观察同一父链事务的 B0／B2 相位和父窗口准入。成功建链仍要求真实 B4、两端实际安装与 READY，以及 RELEASE 和资源对账。双向 PCM 只在这些门槛通过后启动。标准 `0x0022` 另计。

对照候选在 SLE 启用完成后、扫描前调用一次 SDK 原厂 `sle_set_acb_offset(40)`，继续复用原来的组、标签和成员入口。原厂对象执行 `gle_hci_internal_command_send` 时为 `0xfc00` 命令保留 opcode 位。候选在同一原厂所有者上分别记录 API 返回、已匹配的队列节点、真正下交的 A1 帧、原始 Controller 完成及该节点退休。期望 A1 帧为 `a1 0b fc 06 00 05 01 28 00 00 00`。缺失、拒绝、完成内容冲突和超时都保持扫描关闭。回执仅确认命令成功，是否改变相位仍用 B2 和 WS63 父窗口证据检验。原值 40 不换算成 125 µs tick。

| 冻结项 | 值 |
|---|---|
| 方格 SDK 目标 | `demo_bmic_rx`，原厂签名 BT `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36` |
| 方格签名应用 | `5daa8f32dcb4ef5903d64edd0bf707e2c14d17c8e1275cc1fa1b3ba65f2b0758` |
| 方格 ELF | `a2511809f7ff5f610484c06af9939af13577a66ca7efdf31f9a20adac252dc6a` |
| 方格应用窗口 | `[0x2d000,0x14b000)`，保留前任全区读回，装后比对 `273d42221f49db11028d02e590414f076b9fa6cbbd27ce9196579557edf0064b` |
| 309 应用 | 复用 `2869e778153a7dab0985eec0a2e980c1ca71bd1057eef1f42699888829e7b8f1`，重新只读校验 |
| 轮次 | 一次方格启动回执，无重试。门槛通过后最多一次 30 s 控制观察，PCM 源及 IQ 均为 0。 |

原始目录 `artifacts/ws63-audio/hi3372-acb-offset-control-20261207/`。`build-command-r2.txt` 保存 SDK 构建命令，`candidate-r2/manifest.json` 保存参与文件哈希。`verified-pack/manifest.json` 保存离线安装及恢复包的校验值，`plan.json` 与 `run-once.sh` 保存预定试验。主机用例在 `host-c-tests-final.log` 与 `host-python-final.log`。构建和本地测试结果仅覆盖 SDK 链接、固件身份及回执判定逻辑。

#### ACB 参数实板回执与双向 IPC 定位

以 `bec4c2494` 对应的方格候选执行一次单板启动试验。P2 确认写前、写后各 1,171,456 B，写后整区为 `273d42221f49db11028d02e590414f076b9fa6cbbd27ce9196579557edf0064b`，正常复位收到回执。短暂停核取证时，两份 72 B ACPU／BT 代码信息均匹配，读取后主核恢复运行。309 只读回 1,626,112 B，SHA-256 为 `3d1f0c0d1b14440d8af27587fbb1e34fef69e532ffed7b8cf76280e3f1c3d43b`，读取前后均确认运行。

| 层次 | 实测或可复核结果 |
|---|---|
| 方格 Host | `sle_set_acb_offset(40)` 返回 0。原厂节点下交和 A1 传输各一次，传输返回 0，完整帧为 `a1 0b fc 06 00 05 01 28 00 00 00`。匹配 Controller 入站事件 0。原厂 `gle_hci_command_rtx` 的 `+0x70..+0xca` 构造本地错误 13、长度 6 并以原因 `0x0102` 清退。本轮清退载荷为 `0d 00 0b fc 00 00`，扫描门保持关闭。 |
| 同一次启动的就地 IPC 取证 | 两方向的通道 1 环头均前后稳定，读写游标为正向 `102/102`、反向 `205/205`。匹配的 A1 只在正向偏移 87 出现一次，蓝牙核读游标已越过整条记录。蓝牙核后续解包和动作执行未观察。 |
| 反向有限后缀 | 共 10 条可追溯消息。没有匹配 `0xfc0b` 的 Status 或 Complete。尾部偏移 189 是 A2 event 2、长度 3、正文 `00 d7 01`。正文只有三字节，当前无法归属到 `0xfc0b` 事务或取得该命令的状态。读取邮箱后确认主核重新运行，原 HCI 记录逐字节一致。 |
| 签名 Controller 静态路径 | 描述项 `0x75080` 的 owner 为 `0x21`，解包入口 `0x4d88c` 先取首字节，再按其给出的长度取后续内容。打包值 `0x0105` 在当前候选对应独立的长度 `0x05` 和选择项 `0x01`。`0x8ff8` 的 `0x1fc0b` 动作条目指向 `0x5c8ce`。选择项 1 的条目 `0x9000` 指向 `0x5c856`，静态指令在 `0x5c874` 写蓝牙核地址 `0x100b0`。动作的 `0x5c908` 调用 ROM `hci_comm_send_evt_msg`，类型参数为 `0x30002`。这些入口的实际命中、写入值及回传封装仍待同事务验证。 |
| 蓝牙核退场状态 | 另一次无重启、无触发器的只读尝试在 AP2 `DMSTATUS=0` 时退出，未暂停蓝牙核，也未读到参数字。工作镜像留在方格板，启动门仍关闭。 |

本轮方格只执行一次 offset 命令，没有进入配对观察。新 B2、`0x2810`、B4、两板 READY／RELEASE、PCM 正式回调、实际源时长及 IQ 均为 0；未改变 309 父窗口准入。下一次隔离取证应趁 AP2 可用时以同一消息身份跟踪 `0x4d88c` 解包、`0x5c874` 写入及 `0x5c908` 回传，核对反向原始包。有真实配置生效证据后才比较 B2 相位。原厂 `0x2811` 的历史组配置与清退证据继续独立有效。

129 项方格工具测试通过。候选 SDK 构建、18 项 sanitizer C 用例和 1972 项 WS63 工具测试沿用本轮原记录。上一次控制及原厂方式 1 邮箱报告逐字节重放一致。新增判读命令如下。邮箱判读预期退出 1，并保留原始反向 A2 记录。原件及固件身份见 `evidence-index.json`。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
p=tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-acb-offset-control-20261207
python3 "$p/audit_controller_open.py" --bmic-acb-offset-dispatch --livemic-acb-offset
python3 "$p/hci_mailbox_evidence.py" --stock-acb-offset "$d/retired-ipc" "$d/retired-ipc" "$d/hi3372-boot-records/acb-offset.bin"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```
126 项 Hi3372、1972 项 WS63 工具测试和 128 项证据哈希均通过，三份历史判读逐字节一致。

#### 同对象实证写入及回执封装缺口

继续沿用 `bec4c2494` 已部署的 ACPU 与原厂 BT。本阶段无烧录。首次脚本在同一个 OpenOCD 进程释放身份核验后再次暂停主核失败，未发 PMU 复位。将身份核验和复位分到独立会话后，第二次复位时早期 AP2 可用。1.2 秒触发窗口退出时 SLE 尚在启用，`acb-offset.bin` 未初始化。对同一次启动补读，确认 SLE 随后启用，原厂命令实际发出并以 `0x0102` 退休。该次未命中不能归为 Controller 未解包。

第三次保持装机镜像与应用时序，触发窗口改为 7.5 秒。该次 PMU 复位回执的主机时间为 699 ms。实板得到以下同一次发送的链路。

| 边界 | 同一次启动的原始证据 |
|---|---|
| `0x4d88c` 解包入口 | 返回地址 `0x4e2d4`，6 B `05 01 28 00 00 00`，解包目标 `0x18b78`。 |
| `0x5c874` 参数写入 | 目标 `0x100b0`、值 `0x28`，继续执行后回读 `28 00 00 00`。 |
| `0x5c908` 调用 ROM 之前 | 请求对象 `0x18b60` 等于解包目标减 24，回执缓冲 `0x18ca4`，类型 `0x30002`，缓冲前 7 B 为 `00 c7 0b fc 00 01 00`。此处可见真正的命令字 `0xfc0b` 位于缓冲偏移 2。 |
| IPC 核间回程 | 唯一匹配请求位于正向偏移 78 且已被蓝牙核取走。反向后缀的末条 A2 event 2 位于偏移 152，正文仅 `00 c7 01`，当前回执缓冲的前两字节在这里占据原本用于匹配命令字的位置。静态路径和同次执行已把差异缩小到 ROM 调用之后至 IPC 封装之间，具体拷贝指令仍待取证。 |
| Host 退休 | 第一次快照只证明扫描门未打开，当时命令尚未退休。随后独立读取同一次启动的 IPC，原厂记录已以原因 `0x0102` 清退并返回 `0d 00 0b fc 00 00`，无匹配的 `0xfc0b` 入站完成。 |

调试触发器与两核运行已恢复。两板配对、B2 相位、`0x2810`、B4、OPEN／RELEASE 与正式 PCM 均未执行。参数写入是 Controller 执行证据，正常控制确认仍缺。相位对照应独立报告写入、回执异常及原厂 Host 退休，继续执行 309 父窗口准入。生产互通仍需要可靠的确认或独立可用的配置验证入口。

目录 `artifacts/ws63-audio/hi3372-acb-offset-early-ap2-20261207{,-r2,-r3}/` 保留三次脚本的结果。成功命中轮的 `offset-boot-trace.log` SHA-256 为 `7f186c62e2612a05bd9b1b913a70de3b9b52a735415922685dcdc6aec95a3b15`。`-r3/ipc-independent.json` 返回 1，预期找不到匹配完成。132 项方格工具测试和 1972 项 WS63 工具测试通过。构建固件未重做。复现时去掉 `--ipc-only` 会复位一次并设置临时执行触发器，需新输出目录。离线用 `hci_mailbox_evidence.py --stock-acb-offset` 比对 `-r3/ipc` 与该目录的 `acb-offset.bin`。证据清单为 `-r3/evidence-index.json`。

#### 参数写入后的隔离 B2 相位对照

在方格 G 对照构建中增加 `--stock-acb-offset-phase-control`。本模式保持原厂 `0xfc0b` 请求、原生完成状态和原来的 G／T 控制协议。Host 只有在本次请求唯一、发送被接受、无匹配入站完成、原节点确实停止引用且退休原因为 `0x0102`、本地错误体为 `0d 00 0b fc 00 00` 时，才进入仅供比较 B2 的扫描。这条路径至多额外等待 500 ms。命令成功位仍为 0，原闭门构建和标准准入语义保留。无退休、外来退休、拒绝和结果冲突继续阻止扫描。

设备沿用方格的原厂签名 BT 和 309 的观察构建。方格签名候选 `14230328a4f1179abb5d08d28d6c36e24b91e01598700be61e5f3f5cdcf9553a`，ELF `f825cebb90b31fcaa43f6e1755f556c6aedfea75a0f2b4f7e54f5b940abbfdab`。P2 部署范围保持 `[0x2d000,0x14b000)`，本次整区预期 `a982dfb39215fad9323666049618dbd70d86db20b794343eb0616522fe32cdde`，恢复包整区 `273d42221f49db11028d02e590414f076b9fa6cbbd27ce9196579557edf0064b`。309 完整读回后只复位，23121301／23121305 和 E310 无操作。方格安装后的启动检查独立保存；两板窗口固定一次 30 s，记录同一启动的蓝牙核实际写入 40、原厂退休及 B0／B2 的父连接身份。两端 PCM 源和 IQ 为 0，失败不重试。

候选 SDK 构建和签名完成。两种 C 构建模式各 22 个 ASan／UBSan 用例通过，133 项方格主机工具通过。原始目录 `artifacts/ws63-audio/hi3372-acb-offset-phase-20261207/` 保存 `build-command.txt`、固件清单、两种部署包、`plan.json`、`run-once.sh` 和冻结 SHA。实板判据仍需分别确认参数写入和合法父窗口。原厂 HCI 完成缺失仍是失败，B2 单项结果不代表双端建立。

首版方格 P2 写后整区与预期一致。正常启动的记录有一次原厂发送和最终 `0x0102` 清退，扫描未开始，两板控制窗口未启动。固定 Host `gle_hci_command_check_send+0x76..+0x84` 将原值 2000 和 `gle_hci_command_rtx` 注册给 `gle_add_fsm_msg_timer_proc`；后者保持时长参数并调用 `timer_add_lite`。首版从 API 提交后共等待约 1 秒，截止早于原厂回调。修正版只把诊断的额外退休等待改为 2500 ms，默认路径和所有完成判据继续适用。主机夹具在原厂回调时刻 2000 ms 递交同节点超时并验证扫描前提。

同一签名 BT 的 `0x355ae`、`0x3b160` 和 `0x3b19e` 读取 `0x100b0`，结果参与后续调度值计算。`0x355ba/0x355be` 与 `0x3b1bc/0x3b1c0` 保存各自结果。它们与此前定位的首个 B2 主搜索是否在同一次运行中相接仍待取证，不据此将原值 40 换算为无线 tick。固定指令与工具输出在首版目录 `acb-offset-readers.json`，SHA-256 `a4563b606a805908656b16d2d36175a9cf7450cf738485e5ad096fe1cc2f716b`。

修正版目录加 `-r2`，候选签名 `7886d047d7287baa5b148c4bda01422302a2cd58b3d31d25130d69cff66017d6`，ELF `b494e6d4ca8416130039ee1b1bfae0889e83f611b4a27e0661cb0c86e5137a33`，同一窗口整区 `964a54383ffc86f672544e20cca8357cc3678184d44975885a81727da10992a1`。前任全区为已验证的首版。309 在首版门禁失败前只做了完整读回，之后未写入、未复位；修正版直接复用其完整读回及同一装机回执。固定一次方格启动检查和一次相位观察，对照第一次真正开始配对后仍无自动重试。

修正版在实际观察前通过 1,171,456 B 全区读回、正常启动回执、两核身份核对和扫描启停。方格 G／309 T 完整执行一轮，309 实测观察时长 30.009 s，PCM 源为 0 s，IQ 与 RF 解码均为 0。两条正式 CONFIGURE 响应通过。方格 `0x2811` 成功，组 8、成员 `0x00a2`，同组 `0x2804` 成功并确认 Host 节点消失。

| 同轮证据 | 结果 |
|---|---|
| 控制前参数 | 蓝牙核在 `0x18b60` 对象上执行写入 40 并回读 `28 00 00 00`，回执缓冲 `00 d7 0b fc 00 01 00`。Host 没有匹配完成，`0x0102` 退休仍有效。执行触发器恢复，两核运行。 |
| 309 父窗口 | 受保护父连接代次 1／ACB 0，父周期 80 tick、忙窗 8 tick。绑定同组、同标签的 B0 和唯一长 B2，`instant=60884`。引用序列 135，投影 500 µs，和未设置 offset 的基线相同。父窗口仍在阶段 4 返回 `-13`，未进入 map／安装。 |
| 互通边界 | `0x2810`、匹配 B4、双端实际 READY／RELEASE 及正式 PCM 回调均未观测。原厂组配置和安全资源退休的局部结果保留，整体判据 `native_auth_retirement_unverified`。 |

原值 40 在这一次已验证写入下未使该配置进入合法窗口。后续要区分 B2 原厂主搜索是否消费了上述 ACB 状态，以及父连接生效相位与 309 投影的差异。保留 309 的父窗口校验，避免把设置同一个参数的重复试验当作新的判别条件。

最初离线结果失败于冻结应用配对表，第二次失败于缓存 VMA。保留两份退出 2 的原始报告。判读器只加入已固定的 309 无线观察镜像和 offset 签名应用组合，缓存按实际 ELF 符号读取 `0x6000fcf8`。没有重复硬件。最终独立判读 SHA-256 `be6e6b195781d5e8c22bf45c89473fd8f4173a28bdff355170d7501d105fd653`，仍退出 1。基线与修正版独立报告均逐字节重放一致，134 项方格工具、1972 项 WS63 工具及 244 项证据哈希通过。原始试验、`phase-comparison.json` 和两轮保存清单在 `artifacts/ws63-audio/hi3372-acb-offset-phase-20261207-r2/`。

#### 主搜索实际遍历的预约

复用方格 ACPU `7886d047…`（源码 `e6b05b816`）、签名 BT `79ff4ed4…` 和 309 T 应用 `2869e778…`（源码 `1178143a1`）。两个有界控制轮各复位两板一次，Flash 写入 0 B、实际 PCM 源 0 秒、正式回调 0、RF 解码／关联 0 包。首轮在 offset 命令提前取证后等待 B2 时 AP2 曾读零，未读到预约。该轮旧脚本的恢复标记无法证明触发器已恢复。第二轮改在扫描阶段获取 AP2，执行三个短暂停点，结束时读回触发器并确认两核运行。309 第二轮观察为 30.027 秒。

| 同轮边界 | 直接记录 |
|---|---|
| 方格搜索入口 `0x530f2` | 活动配置字 `0x100b0=40`，组 8，请求周期 80，原厂给搜索的长度操作数 2。拷贝进主搜索时长度仍为 2。HCI 原厂完成仍缺失，Host 同一次命令在确认安全退休后才放行扫描。 |
| 方格列表和返回 `0x46992`／`0x46a3e` | 唯一记录 `0x133ec`，键 `0x00450001`，类型 `0x82`，基础周期 80、长度 4、相位 0；供本轮搜索的归一化区间为 `[0,3]`，含两端。实读选择相位 4，搜索上界 80。列表完整，未触及四条记录上限。 |
| 同一父连接的 309 入口 | ACB 0、代次 1、保护 `0xf00`；匹配组 8／标签 0／成员 0 的单成员 B0 与长 B2，B2 instant 53204。父周期 80 tick，忙窗 8 tick；引用序列 127 对 B2 投影为 500 µs。完整窗口检查阶段 4 返回 `-13`，未进入信道图或安装。 |
| 独立清退 | 方格原厂 `0x2811` 配组并登记句柄 `0x00a2`，同组 `0x2804` 及 Host 清退得到确认。309 父连接退场保留原始错误 `-9`。未观测匹配 B4、双端 READY 或正常 RELEASE。 |

离线复核按 `0x469dc` 至 `0x469ec` 与 `0x466f4` 的包含端点规则计算候选相位。相位 0 至 3 均与该记录冲突，相位 4 的搜索区间 `[4,5]` 可用。探针记录的是输入区间和实读选相，并未逐步追踪原厂遍历的候选顺序。该结果把 B2 定位到原厂主搜索的短请求。309 检查的是 B0 中两个 24 tick 时间预算、父忙窗、T 提前量和保护条件；它的拒绝是本机准入结果。现在仍缺 `0x00450001` 的运行期生产者身份，以及 Hi3372 媒体事件实际预留的完整时间。继续从产生该预约的正式配置入口追踪，保持现有 309 准入检查，并保留原厂和标准 `0x0022` 两条独立判据。

原始试验分别在 `artifacts/ws63-audio/hi3372-b2-occupied-schedule-20261207/` 和 `-r2/`。第二轮 `observed-3372/schedule-boot-trace.log` SHA-256 为 `19f20e305be52dc7cdd7c820d5bdff63400d2f1a64b4886154a3af449636400a`，309 UART 为 `a3d282b1d572119fd50ebf835422e6e7748ce31a47573cdf5f8f1ac4ecfeac9a`。同目录 `replay-hi3372-b2-occupied-schedule-20261207-r2.json` 为 `64e83224c25febdbe112e7840d96753d582031bd35520cea3506dd968739db83`。重放整体退出 1，成功关联的排程证据位于 `open.vendor_schedule`。实板复用现装固件，本阶段未重编 SDK。方格主机工具 140 项及 WS63 工具 1972 项通过。

#### 父 ACB 预约归属与原厂连接前登记

以 `b3faabbce` 为基线复用现装方格 ACPU `7886d047…`、签名 BT `79ff4ed4…`、309 T 应用 `2869e778…`。追加一轮，309 控制观察 30.008 秒。每板复位一次，Flash 写入 0 B，实际 PCM 源 0 秒，正式回调 0，RF 解码及关联 0 包。

方格 B2 计算在 `0x54cd8` 调原厂 `evt_task_gle_acb_get_env`。同一成员的 Controller 父句柄 1 与 Host 记录相同。实际 ACB 环境 `0x194a8` 的 `+52` 读到 `0x133ec`，正是首轮主搜索的唯一预约指针。生成本次 B2 前，组相位 4、该预约的基准相位 0，和主搜索返回一致。309 从同一受保护连接收到对应 B0/B2，`instant=55524`、引用 132、投影 500 µs，仍在完整窗口阶段 4 返回 `-13`。本轮证实预约归属和 B2 的取值路径。探针暂停包含在试验内，预约记录的创建入口和真实 RF 占用时间待确认。

方格原厂组 8、成员句柄 `0x00a2`、同组 `0x2804` 和 Host 清退通过。309 父链退休保留故障 `-9`，整体退出 1。未观测匹配 B4、双端 READY 或正常 RELEASE。复位后的探针读回与两核运行均确认，WS63 的准入和媒体参数未变。

| 候选入口 | 固定镜像和对象库给出的判断 |
|---|---|
| ACB 重传参数 | 本版 Host 的 `sle_set_acb_evt_param` 编码 5 B，经 `gle_hci_internal_command_send` 的掩码形成 `0x1811`。签名 bmic A1 入口从 `0x4dbec` 取表，查族 6 的 `0x74ce8`，16 项内无 `0x1811`。查找失败进入 `0x4e42a`，错误参数为 1。这是匹配发行件静态判断，本轮未发送该命令。 |
| 原厂 LiveMic 连接前登记 | 原厂 `bs_rx_main_process` 在函数偏移 `+0x1d8` 取本地 ISO 组号，`+0x1e8` 调 `sle_set_peer_device_addr_with_type(group, 1, peer)`，紧接着调用正常连接。配套 Host 将 6 B 地址、LE16 类型和 LE16 组号装成 `0xFC20` 的 10 B 内容。bmic 确有 `0xFC20`／`0xFC22` 描述项和动作，前者在 `0x365a2` 写有限地址表，后者在 `0x36610` 清除记录。B2 的 `0x53126` 查询同一表。 |

下一轮新增的判别条件是通过原厂 Host 在正常连接前登记现用 309 对端及组 8，要求确认真实命令回执、同地址表项和最终清除。观察 B2 是继续调用主搜索还是改用已有地址记录分支，并同时保留 309 完整窗口判据。该分支静态上会根据记录状态加 20 或 40，结果由地址记录相位和父链共同决定，不能先当成无线相位已经修复。登记只是一条调度输入，父连接的配对、鉴权、资源及信道图检查照常执行。

原始证据位于 `artifacts/ws63-audio/hi3372-b2-parent-reservation-20261207/`。`observed-3372/schedule-parent-boot-trace.log` SHA-256 为 `4e18d2f886361b0768e4fd065919b372aaa31c0cb5e0005504651b9866e76db1`。`independent-r1.json` SHA-256 为 `7dfa419c12326268f82b2ce89e3ea27dc5c085e657ba07ee952946aa7355056a`，关联字段在 `open.vendor_schedule.parent`。`host-schedule-ingress.json` SHA-256 为 `9b9533940a67477251f381c7cfab2615835b08ebd256fc35e4ddee22647ef3c0`。复现实板判读与离线镜像审计见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。

#### 原厂连接前登记控制候选

在固定对端扫描成功、10 ms 父连接配置及服务准备完成后，通过正常 SDK 入口提交原厂 `0xFC20`。保留原厂 offset 40 对照及 320 B／10 ms 参数。登记请求与实际 DLI 内容必须匹配观察到的 309 地址、类型 1 和组 8，固件须收到唯一同命令完成并等待原厂队列删除返回，才允许发起正常连接。随后真实 Host 组身份不一致时禁止进入组配置。正常退场时只有父链及组静止才发同地址的 `0xFC22`。若登记已准确发出且安全退休但结果不明，禁止连接并尝试清除。还在途、身份冲突或资源未退场时保留状态供下一次核对。

固定试验在 `artifacts/ws63-audio/hi3372-live-peer-schedule-20261207/`。应用签名 SHA-256 为 `8ac825c2d13a2295eb8a48f2650f56c7a6bd77b8626f9cfc2524efad1dc8d797`，ELF 为 `6d13b52bdc731fe0ca0dc2fb14814c4aad14714529de6b69ae23f96697b462d0`。写入范围仍是方格 ACPU `[0x2d000,0x14b000)`，冻结安装和恢复包记录前任完整读回。309 复用先前只读的 ACPU 固件，测试只安排一轮 30 秒控制观察，源时长及 IQ 采样均为零。构建与签名已通过，保留首次构建器参数转发失败日志。22 个原版及 11 个新增 ASan／UBSan C 场景、144 项方格工具和 1972 项 WS63 工具通过。

实板通过 P2 签名 RAM loader 烧写方格应用。OpenOCD 进入下载的 PMU 会话报告调试恢复失败，P2 独立确认签名 loader 正常握手。写前后整区 1,171,456 B 各通过逐字节校验，写后 SHA-256 `a8bf3a1a946c2e66785c500772327b68f2f386099ee73193830a105b12d1dbdd`。写后已正常启动。309 未烧录，控制观察 30.029 秒。

| 实板项 | 本轮结果 |
|---|---|
| 登记与清除 | 发出的 10 B 请求体均为 `02630000030901000800`。分别收到真实完成 `20fc0100`、`22fc0100`，各匹配一条原厂 Host 退休并读回成功。清除前没有观察到仍持有的父链或 ISO 组。 |
| 同事务 | 保护父连接代次 1、组 8／标签 0、实际成员句柄 `0x00a2` 匹配。原厂 `0x2811` 和同组 `0x2804` 及 Host 清退均通过。 |
| B2 与 309 窗口 | `instant=61640`，引用 138，条件投影从上一轮同配置的 500 µs 变为 5000 µs。父周期和忙窗仍为 80／8 tick，B0 两个方向仍各为 24 tick。调用实际 `audio_iob_parent_phase_bounds` 和 `audio_iob_parent_measure` 复算得闭区间 20～28 tick（2500～3500 µs），见 `ws63-local-window.log`。新相位晚于本地上界 1500 µs，阶段 4 仍返回 `-13`。 |
| 未完成 | 309 父链退休原始故障 `-9`。未进入信道图比较或安装；B4、双端 READY、正常 RELEASE、正式 PCM 和 RF 均待验。 |

本轮独立证明登记完成、同事务 B2 变化与清除完成。下节用原厂实际查表、写入和父环境的操作数解释 40 tick 的来源。范围复算采用现行 WS63 保护策略，物理预约仍需实测。

原始 `peer-schedule.bin` SHA-256 为 `2ecb7f407c94a11a0af37747b8e915e4856c715fcfff626b2973c3fc0525de3f`，309 UART 为 `0cc2334b199f213798a081680d2746713ddd57bc6337d40c04a4c0b728301a5e`，独立判读为 `6431c6765bcf401ae75b743bb250789da29d348730d5af89c6a72b72297284cf`。总判据退出 1。之前三轮报告逐字节重放，另用 ASan／UBSan 验证原路径及登记路径的原生连接任务边界。

#### 同事务 B2 登记相位实读

三次控制取证的目录名为 `hi3372-peer-phase-operands-20261207`、`-r2` 和 `-r3`，均在 `artifacts/ws63-audio/` 下。沿用方格 ACPU `8ac825c2…`、原厂签名 Controller `79ff4ed4…` 和 309 ACPU `2869e778…`，没有新烧录或重建 SDK。第一和第三次各复位两板一次。首次探针错误排除了首个地址槽，方格恢复运行；309 仍收到长 B2，投影为 5000 µs，阶段 4 拒绝。第二次 Tcl 语法错误发生在方格 PMU 复位前，309 独立完成一次观察，未见对应长 B2。保留两次失败及原始日志。第三次先在 Tcl 夹具执行修正后的入口，再做一次 30.002 秒实板控制观察。

| 证据 | 第三次观测 |
|---|---|
| 方格查表 | 原厂返回点 `0x5312a` 命中 309 地址 `026300000309`，实际槽位 `0xffac`。组 8、标签 0，查表和写入点的同址记录均为类型 1、标志 1、基相位 0。 |
| 源相位 | 原厂写入点 `0x53184` 的加量为 40，周期字段为 80，写入相位为 `(0 + 40) % 80 = 40`。B2 随后的父环境取证点 `0x54e44` 读到相同组相位 40；父句柄 1 与同次 Host 成员匹配，父相位为 0。 |
| 对端 | 309 在同一受鉴权父代次收到唯一 B0 和 36 B 长 B2。B2 instant 53320，309 引用 131 下的条件投影为 5000 µs。独立关联使用 `(40 − 0) mod 80`，在这组有证据的时间域内与 309 的 125 µs 投影一致。 |
| 退场 | 方格登记、清除、组配置及同组成员清退有原厂回执；调试器恢复后主核已鉴权并运行。309 阶段 4 返回 `-13`，未安装；父链认证退休 `-9` 保留。没有 B4、双端 READY 或正常 RELEASE 的证据。实际 PCM 源 0 秒，正式回调、IQ、CRC 解码和唯一 RF 关联均为 0。 |

固定镜像的独立指令核查将记录标志的写入点定位到 `0x36802`，同一路径在 `0x36804` 写基相位。进入 `0x367f0` 后，标志由 RV32 无符号比较 `(a0 + 20) < a2` 产生。产物同时验证了 `0x355d0` 和 `0x3b1d8` 的调用点。实板确认了后续确实读到标志 1 和基相位 0；本轮没有捕获写标志时的输入寄存器，未能判定哪条写入调用路径产生此记录。

现有 B0 固定双向各 327 B、各 24 tick。按 WS63 窗口模型，父周期 10 ms、忙窗 1 ms、T 接收提前 0.5 ms，前后保护各为 1 ms 和 0.5 ms。6 ms 交换只接受 2.5～3.5 ms 协议相位。若相位是 5 ms，T 从 4.5 ms 开始接收，协议相位之后可用于交换的时间为 4.5 ms，另有 0.5 ms 的接收提前量。模型按每方向 327 B 加 4 B MIC、24 位 CRC、现用 GFSK 配置及方向间隔计算。在带宽枚举 0 时每方向 2754 µs，加 125 µs 间隔后对齐至 24 tick，已经无法把相位 5 ms 下的两方向装进 4.5 ms。带宽枚举 1／2 按同模型推导的最小交换分别为 3.25／1.75 ms，只用于几何对照；若仍使用 B0 的 24＋24 tick，两档依然被拒绝。后续应核对方格正常协商可选的 PHY／槽字段及两个 Controller 的真实安装能力，或者找到厂商正常排程可选的共同相位，再建立被双方接受的同一预约。继续保留完整窗口检查。

复现沿用 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。第三次 `peer-phase-boot-trace.log` SHA-256 为 `a94bed4f02d731df2f4746b27e8a421657cbd77c60756c278fe1ffc2844b41b1`，309 UART 为 `b3e705ea1f08b17b40d1fe2fff8628579e001cd92b7a9c9b379d2cf655e114e7`，`independent-r1.json` 为 `d934c59fa9b95710b2ca8864a4bd57afc22edac1e8b3cd7f8974dd0f817e87e0`。本次、登记基线和主搜索父预约三份独立报告逐字节重放，原始总判据均退出 1。146 项方格工具、1972 项 WS63 工具及 C 窗口回归通过。C 回归在本机启用 ASan／UBSan，关闭了沙箱内无法运行的 LeakSanitizer。

#### 方格带宽字段到 B0 预约的控制候选

固定 Host 的 `gle_set_iso_group_param_v1` 复制成员输入的独立双向帧型、带宽、MCS 和导频。原厂 `gle_aa_ios_set_group_param_v1` 把这些字段依次写到 `0x2811` 单成员命令体的 26～33 字节。对应原厂 bmic 蓝牙核的解包、成员写入及 B0 编码可按以下关系复核，B0 下标包含 LLCP 包头。

| 字段 | Host 命令体 | bmic 成员记录 | B0 |
|---|---|---|---|
| 双向帧型 | 26／27 | +55／56 | 字节 48 的低／高四位 |
| 双向带宽 | 28／29 | +53／54 | 字节 49 的位 1:0／3:2 |
| 双向导频 | 32／33 | +57／58 | 字节 49 的位 5:4／7:6 |
| 双向 MCS | 30／31 | +112／113 | 本表两个字节没有 MCS 字段 |

证据链由 `0x4d6a0` 解包、`0x52320` 带宽范围检查、`0x52a10` 成员赋值、`0x591d2` B0 编码和 `0x553f6` 反向解码组成。原厂 `0x5265c` 按各方向取得上述 PHY 参数、PDU 容量及费用，进入 ROM airtime `0xaede0`。`0x52942` 和 `0x52964` 写出两个槽值，供 B0 编码使用。第一槽经过 125 µs 间隔及量化，第二槽还使用组预算中剩余时间。由此可以走正常 Host 配置测试带宽变化，但不能假定原厂会返回恰好 13＋13 tick。指令签名见 `b0-phy-static-audit.json`。

固定诊断构建 `--stock-peer-gfsk-2m` 只在原厂登记控制中把双向带宽字段置 1。保留帧型、导频、MCS 输入、320 B／10 ms、327 B PDU、加密绑定及既有时间保护。309 把从 B0 解析的参数和对端实际给出的两个槽认证到同一父连接，再用现有 airtime、窗口和首事件图核对。1 MHz 对照仍要求 24＋24 tick；2 MHz 对照按完整预算核验原始槽值。新 `QUERY_VENDOR_RADIO version=2` 输出与原始 B0 独立复核。该比较不占用 ISO 资源或发送原厂 B4，应答和实际安装另验。

候选目录 `artifacts/ws63-audio/hi3372-b0-phy-control-20261207/` 保存固定计划、构建、封存及方格恢复包。309 候选为 `artifacts/ws63-audio/build-fangge-vendor-radio-2m-309-20261207/`。签名应用 SHA-256 分别为 `6924dffa199a17107d741f0a247193a493de0d77e117a3832742a1e21ded6171` 和 `81cdbb4b3572c8227c00af5dc098ca590c82ceb518bb34b720accc95b2a1a804`。部署各限定在已有应用读回范围 `[0x2d000,0x14b000)` 和 `[0x230000,0x3bd000)`。方格 G／309 T 固定一轮 30 秒观察，源和 IQ 为零。通过读回后观察实际 `0x2811`、原始 B0／B2、父窗口和清退；实际结果单独记录。

主机 C 夹具确认 12＋12 tick 在 PHY 检查被拒；24＋24 tick 仍在 5 ms 相位的窗口检查被拒；13＋13 tick 在夹具的父窗口和图下达到条件匹配。没有改变原判据。两个 SDK 构建与签名成功，历史三份独立报告逐字节重放一致。

**实板结果 `8f2890c52`。** 一次方格 G／309 T 控制观察，实际 30.002 秒，两个观察器退出 0。309 和方格各写一次应用分区，P2 写前和写后整区各 1,171,456 B 均逐字节匹配。309 蓝牙设备实际连线及 E310 路径不变。309 写后首次 AP1 连续读回在偏移 `0x000–0x27f` 有 100 个字节不符，其余字节相同。保留失败；随后对头部隔离读取三段、再连续读全区 1,626,112 B，两项均与签名及填充逐字节一致。此间没有重烧或复位。第二次完整 309 读回 SHA-256 `07fbb310c451459a9b730175c920c88dbb8a9265bd9d14964007e60afe5ef52e`。方格 PMU 的调试恢复返回错误，原厂 P2 独立确认 30,720 B 签名 loader 成功接收，完整读回及之后应用启动核验均通过。方格写后完整 SHA-256 `2636dce76a86948164dd39e176d84782dcb0350b9fc03d61cf841af7e4f56cc1`。

| 实板证据 | 结果 |
|---|---|
| Host／Controller 配组 | 原厂 IPC 命令 36 B 与 1 MHz 对照相比只有 28／29 两字节由 0 改为 1。原厂 `0x2811` 完成，Host 登记实际句柄 `0x00a2`，同组 `0x2804` 和 Host 行清除均通过。 |
| 受保护 B0 | 309 父代次 1 收到 60 B B0，版本、源地址、组 8／标签 0 与同次 B2 绑定。B0 字节 48／49 为 `00 f5`，双向 GFSK、带宽枚举 1、导频 3、PDU 容量各 327 B。实际槽值各为 13 tick，双向交换 3.25 ms。 |
| 受保护 B2 和窗口 | 原厂查表位 1、基相位 0、加量 40，活跃父相位仍为 0。309 收到 B2 instant 53640，引用 132 的投影仍为 5000 µs。原窗口检查与首事件图比较均到阶段 6、结果 0。预约共 30 tick，包含 T 接收提前 4 tick。首事件父图 revision 1、effective 44560。 |
| 生命周期 | 309 尚未进入原生 IOB 安装，未观测 B4、双端 READY 或正常 RELEASE。父链认证退休仍报 `-9`，整体退出 1。实际 PCM 源 0 秒，正式回调、数字消费、IQ、RF CRC 解码及逐包关联均为 0。 |

最初两个离线退出 2 分别来自新配对未加入隔离捕获表、能力缓存还按旧地址解码。两份失败保留。用两版固定方格 ELF 确认实际缓存地址均为 `0x6000fdf8`，补登记后对原始日志重放，无新增实板轮次。最终报告 `independent-r1.json` SHA-256 `5b3ad79a1190f8769d719fe5feeca06c4da98e06a525ba6a3dd1c10bbe9e74b8`，配置对照 `phy-comparison.json` 为 `47845ca5d60e38c4cc00b54b0dd49a1dd7c2fd4ec7b774a2810e8fca763f72a5`。原始 UART 为 `5850b8aca2fbb5fc2bc659b08c35b86eb0a6086124231c456ed31465e5e9103f`。本轮提供了实际可协商的共同候选预约。接续在同一原厂事务核对可信 B4 的构造、发送及对端接收，结合实际 IOB 安装和 READY、正常 RELEASE 与资源退休后再启动双向 PCM。

#### WS63 原生 2 MHz 安装入口

原厂 B0 的 2 MHz 组合能通过本机预约比较，但此前原生计划会拒绝该带宽。保护型 `--query-vendor-context` 构建现在允许安装对称 GFSK、2 MHz、无导频、共享 CRC24 的组合。普通服务仍按既定配置行进行提议和准入。B0／B2 观察者仍只做条件比较。进入实际成员安装还需要可信的同事务 B4、CRC 类型和种子、父资源与安全复核。

原厂库 SHA-256 为 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。`evt_task_gle_phy_convert` 的正向 2 MHz 枚举为 1。`lm_gle_iob_start+0x68–0x7e` 将输入 +32 低四位拆成两个 2 位字段，写到归一化对象 +76／77。原厂 `evt_task_gle_iob_init+0x2a–0x36` 再写到事件环境 +62／63。故此档填写低四位 `0x5`，由原厂初始化和更新函数安装。现有读回在发布前及事件开始的原厂调用前后核验环境 `00 00 01 01`、SED +92 的带宽字段 `0x0101`、两个 GFSK 格式字段和已选同步字。发生不一致时沿用原有失败和安全清退路径。

方格固定镜像的 `0x529a4–0x529a8` 将同一个 32 位返回值写入成员 +104／108。`0x59158–0x59168` 分别编码到完整 B0 的字节 23–26、27–30，`0x55574–0x5558a` 在接收端复制回两份成员字段。上一轮两个字段均实读 `16 87 cc c3`。SLE V2.2.0 §7.3.2.37 的标准建链也分别编码 32 位初值和 CRC 类型，24 位模式只使用初值的低 24 位。因此方格字段宽度和高字节不能证明实际 CRC 模式。WS63 原厂构造器可按环境 +119 选择向 SED +187 写第四字节，当前音频适配只安装 CRC24。本候选显式拒绝未经解释的高字节，保留原值供复核。两种 CRC 长度代入相同 GFSK 模型均需 13 tick／方向，所以预约相符也无法判别实际 CRC 类型。

| 验证范围 | 结果 |
|---|---|
| 原厂指令 | `python3 tools/ws63_audio/audit_iob_abi.py abi-fangge-gfsk2m-20261207 --high-rate` 通过，归一化及 SED 写入指令记录在 `artifacts/ws63-audio/abi-fangge-gfsk2m-20261207/result.json`。 |
| 主机 | ASan／UBSan 六项通过。组合覆盖正常提议编码／解码、2 MHz 内部安装、双角色、同一槽复用、混合带宽和 CRC 拒绝，以及发布前与事件开始前后的带宽读回故障。调度器、原厂 LM 初始化、安全和无线仍是夹具或另验。完整命令及输出见 `artifacts/ws63-audio/hi3372-gfsk2m-install-20261207/`。 |
| SDK | 309 签名候选 `artifacts/ws63-audio/build-fangge-gfsk2m-crc-guard-309-20261207/`。签名 SHA-256 `e968eb8f4f83465d1af28dae441a4847f72f5f86aa2b1c68e8d72acbfd91b52e`，ELF SHA-256 `65599ee8e1d6211c41cfb9f0b652230b16a6a03ab04235ac404cebe134a9a777`。`driver-command.json` 和最终链接审计同目录。 |
| 实板 | 新增轮次 0，实际 PCM 源 0 秒，IQ、RF CRC 解码及逐包关联均为 0。既有 30.002 秒控制实测的局部证据和整体失败继续有效。 |

方格 G 仍需在同一已鉴权父连接、组 8 和实际成员事务收到匹配 B4。B4 构造读取原厂服务时刻，且 G 消费时走成员查找和调度时钟换算，不能回显 B2 instant 作为应答。现在的最小实板进入条件是取得同版原厂应答端相应成员、标签门槛与真实 B4 收发证据，或基于等价已核实的证据接入 309 的现有安全应答出口。确认同事务 CRC 与实际开通后再执行空 ISO 安装、双端 READY、正常 RELEASE 和回收。双向正式 PCM 与标准 0x0022 各自验收。

#### 原厂 B0 与实板子链 CRC24 初始化

固定 bmic 镜像的 B0 字节 23–26、27–30 是独立的两个 32 位初值。字节 31 的位 0／1 是独立选择位。原厂接收动作将它们分别写入成员 +104／108 和 +114／115。两个角色打包分支交换方向后，把选择位放在构造参数 +7／8、两个初值放在 +19／23。原厂构造器从组记录 +26 取当前方向的选择位，写入 Hi3372 SED +134 位 15，从 +28 取初值的低三字节写入 SED +10..12。只有选择位非零才写 SED +203 的第四字节。指令证据从 `0x529a4`、`0x59152`、`0x554f8`、`0x55574` 延伸到两个角色打包分支及实际初始化器 `0x3e3e6–0x3e410`。这些 SED 偏移属于本版 Hi3372。

按冻结计划执行一次方格 G／23121309 T，使用两块现装应用，零烧录、各复位一次。309 观察窗 30.016 秒，PCM 源 0 秒，IQ、RF CRC 解码和逐包关联均为 0。309 写入范围的 1,626,112 B 预检回读逐字节一致，SHA-256 `07fbb310c451459a9b730175c920c88dbb8a9265bd9d14964007e60afe5ef52e`。方格 ACPU 与 BT 的运行身份均通过原有代码信息校验。两个观察器退出 0。

| 实板证据 | 结果 |
|---|---|
| 方格 BCPU `0x3e410` | 子链索引 2、父句柄 1、组 8、标签 0，与 Host 成员 `0x00a2` 同事务。两方向选择位为 0，组记录初值为 `0x396371ce`。SED +10..12 读到 `ce 71 63`，选择位为 0，第四字节读到 0。停点后读取墙钟 235 ms，随后恢复原调试状态及运行。该段时间只反映调试扰动。 |
| 309 受保护 B0／B2 | 同一父代次、组和成员各收到唯一 B0／B2。两个初值均为 `0x396371ce`，选择位均为 0。2 MHz、双向 13＋13 tick、5000 µs 投影和阶段 6 条件比较仍成立。 |
| 退场 | 原厂组、成员和 Host 行有真实清退记录。B4 为 0，309 未达 READY，无双端正常 RELEASE。父认证退休 `-9` 和总判据 `native_auth_retirement_unverified` 保留。 |

这验证了当前方格原厂路径的 **CRC24 子链初始化**。原厂 `0x54c72 → 0x3ebc4` 在后续排程阶段可把父链 SED 的低三字节写到子链相同位置。首个与稳定媒体事件实际使用的 CRC 仍需在该分支下游读回并以无线证据核对。此条路径与 B4 应答分开验证。

309 的后续保护型候选已在同一受鉴权 B0 准入中校验两个选择位和共同初值，并在独立版本化记录保留原始 32 位值及明确的低 24 位有效初值。未知宽度和非对称初值会在进入 B2 条件比较前被拒绝。新记录只用于准入和取证，没有启动成员安装或修改原有计划的保护。候选未部署。签名 SHA-256 为 `296ab6ec8b5031817fe410c4dfc8aff6efe99f2f8af051399ba900ddad495fbd`，ELF 为 `718b2f0f0852ddb31f8ed45ef3a4ab790ce353e9f563216332144e713461607f`，构建记录在 `artifacts/ws63-audio/build-fangge-b0-crc-contract-309-20261207/`。

离线复现使用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py artifacts/ws63-audio/hi3372-b0-crc-init-20261207`。探针和 UART 分别为 `31d2f9d8abefbb5ac71d00900c95fdf36f5f8f9eeefa02569db4782e762a9fc0` 和 `53fdfc080d424570828a5ec458c1df94dc77c7a31eee77a2b1c29115104b21ce`。首版离线读取器遗漏导入导致异常退出，修正后重放相同原始数据，报告 SHA-256 `b6ca3a408694d7c3485cb71ae37130f8ff0d8f46b9a18dc5adfe0a8447a88da9`，原总判据仍退出 1。测试及静态审计输出在 `artifacts/ws63-audio/hi3372-b0-crc-contract-20261207/`。

#### B4 双端排程与首个子链回调

| 边界 | 固定方格 bmic 镜像证据 |
|---|---|
| 发方 | `0x6aa92` 将构造好的 B4 交给原厂受保护 LLCP 发送入口，随后启动响应定时器。类型 121 在 `0x6ab14–0x6ab1a` 读取同一事务保留的子链和原始时刻，再交本地排程。这个本地动作发生在收到对端确认之前。 |
| 收方 | `0x6b30e` 先核对父链，再定位其成员。成员 +1282 已置位会阻止重复更新。原厂从 B4 字节 6–9 取原始时刻，`0x6b3f4` 调用与发方同一排程入口；随后置 +1282，从字节 5 更新活跃槽并重配成员几何。 |
| 共享入口 | `0x6b186` 同时保存原始时刻和经 `0x36f86` 得到的 30 位本地值，登记 `0x3f0cc` 回调。类型 10 用子链 +30 的 16 位调整量，类型 11 用关联上下文 +236 的 32 位调整量，两者均从原始值扣减。帧中的值和本地比较值应各自保留。 |

B4 对两端都生效，需要成员、角色、槽位和生效时刻一致。309 的原厂兼容应答仍需取得同事务的受保护 B4 及两端实际排程证据。方格本地 UP 仍可由先前 B2 的非零操作数分支独立产生。没有该应答证据前，当前候选继续保持 B0/B2 准入和条件比较。原厂兼容与标准 `0x0022` 继续分别验收。

固定方格 G／309 T，方格应用 `6924dffa…`、原厂 Controller `79ff4ed4…`、309 应用 `81cdbb4b…`。309 在同一会话开始时 AP1 只读复核 1,626,112 B 全区，SHA-256 `07fbb310c451459a9b730175c920c88dbb8a9265bd9d14964007e60afe5ef52e`。三个独立单轮均保持这组装机、缓存和无线参数，每轮各复位一次，写 Flash 0 次。前两轮结果保留为取证失败，第三轮是该小里程碑唯一可采信的 CRC 读回。

| 轮次目录后缀 | 验证结果 |
|---|---|
| `first-iob-event-20261207` | 实板到达 `0x3cd18`，探针调用的 `binary` 在 OpenOCD 内置 Jim Tcl 不存在，未完成 SED 读取。探针和核运行均恢复。 |
| `first-iob-event-jim-20261207` | 改用已在实际 OpenOCD 校验的读法，成功完成回调停点。事后核对 `0x3e2cc/0x3e2d2` 和 `0x3ebda/0x3ebde` 发现 226 B 是清理长度，条目地址按 228 B 推进。原版记录用错步长，CRC 判读已撤回，离线重放输出 `first_iob_event_wrong_sed_stride`。 |
| `first-iob-event-sed-stride-20261207` | 30.012 秒观察。回调记录确认子链尝试计数为 0，回调和环境均引用内部成员 2。父句柄 1、组 8、标签 0 和实际 Host 句柄 `0x00a2` 对应 309 的唯一受保护 B0/B2。同轮父、子 SED 地址分别为 `0x5981385c`、`0x59813940`，低 24 位均为 `0x009f03`，B0 初值低 24 位为 `0x22593c`。 |

第三轮证明这组装机在首个子链调度回调入口读到的 CRC 与父链一致，且区别于同轮 B0 初值。它与 `0x54c72 → 0x3ebc4` 的父链复制路径相符。读取停点之后耗时 289 ms，不能用该轮测空口时序。回调入口的原始子链 +56 为 0，其与空口时刻的映射未测。后续实际发射及接收所用的 CRC、WS63 侧父链 CRC 在对应生效点的取值及长期变化仍未验证，不据此改写 309 的媒体种子。

方格成员 UP／DOWN 各一次且 Host 行已清。309 条件比较仍为阶段 6，无安装、READY、匹配 B4 或双端正常 RELEASE。309 通道在超时 `-8` 后退场，父认证适配器报告 `AUDIO_E_CANCELLED`（`-9`），其私有材料记录已清理。总判据 `native_auth_retirement_unverified` 退出 1。三个观察窗的 PCM 源、正式 PCM 回调、数字消费、IQ、CRC 解码包及 RF 唯一关联均为零。当前最小解除条件是取得同鉴权父链和成员的原厂应答或配套原厂陪测端，并观察双端生效值和清退。

复现和证据见 `artifacts/ws63-audio/hi3372-first-iob-event-sed-stride-20261207/` 的 `plan.json`、`run-once.sh` 和 `frozen.sha256`。使用工具说明的离线重放命令，结果 `independent.json` SHA-256 为 `a483204e4acfc4f0c9e82b16e96d4ccf6aedc34f1625c087645da57f9d7c3ed9`。停点日志为 `a7017adb350634d6b25ee4a2ea48534095412199505b30a02a120d9c6bd797a6`，309 UART 为 `0a2b2245adda85036f68e926a2f0f38a8df5825d83e2b07b868ca2f87df5f56f`。离线审计运行 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py --include-xts --host-group-completion`，查看 `profiles.bmic.vendor_event_contract`。149 项 Hi3372 和 1972 项 WS63 主机工具用例通过，后者使用本机固定的 `sparklink-sim/src`。首次未提供该导入路径的日志单独保留。实板沿用冻结固件，本轮没有新增 SDK 构建结果。

#### 原厂应答权限与反向触发的发送边界

原厂 `0x2810` 在 `0x51c68` 先查组。组 +40 必须等于请求的成员数且非零。组 +38 取值为 1 或 3 时，`ORI 2` 的结果为 3，`0x51c86` 的 `BNEI …,3` 不跳转，返回状态 11。本节早期审计曾反读该分支，2026-12-09 以当次停点和返回状态纠正。方格 G 的 `0x52af2 → 0x52538` 将本地固定组 +38 置 0。已保存的 2 MHz 实板停点在同一组 8 读得 +36 起四字节 `08 00 00 01`，第三字节正是 +38。接收 B0 的 `0x5384a → 0x53734 → 0x53a66` 根据 B0 字节 8 的 bit5 写入 1 或 3。本地固定组能通过这一项来源校验，其后成员和父链条件仍需独立验证。

同一校验还要求选中成员处于 `0x152`，且 +1282 尚未置位。成员指向的父 ACB 必须处于 `0x4b`，对应槽记录的标识和有效位也须匹配。T 端 `0x2805` 在原厂 `0x557b8` 的命令状态和后续成员状态分开。接受后的 `0x556bc` 可以直接启动或登记未来回调，成功分支请求成员到 `0x151`。后续 `0x4014a → 0x551e2` 或满足条件的 `0x80003 → 0x55226` 才进入 `0x152`。收集原厂 T 证据应核对实际成员状态和组来源，再发标签更新。

| 发送层 | 固定原厂／309 证据 |
|---|---|
| 方格构造与入队 | B4 构造返回 10 B，字节 2 当时为 0。实读 ROM `0xd70e0` 将发送目标下交到 `fsm_send_msg(…, 0x40006, …)`。实读 `0xaabdc` 进入原厂队列和发送程序。这两处读的是设备代码。 |
| 方格发送准备 | 签名 bmic 的 `0x7d646 → 0x34b3a` 选择长度，之后才分配和复制到发送缓冲。B0 查命中 pre 描述符，取两字节长度并加 4；长 B2 查 pre 描述符时走单字节加 3。B4 无 pre 条目，普通描述符总长 10，`0x34b98` 写回字节 2 为 7。现有 309 记录器按总长减 3 验证 B4 长度的条件保留。 |
| 已部署 309 发送准备 | ELF `8ed4d0d0…` 的 `evt_task_gle_acb_prog_llcp` 使用当前固定描述符表。未登记的 opcode 在 `0x339c78` 释放；即使仅登记 60 B B0，`0x339c90` 仍会先把字节 2 写成 57，再在 `0x339cf6` 复制。原厂 B0 总长 60 的声明值为 56。相同固定逻辑可表达 B2 与 B4 的三字节头。 |

当前方格 G／309 T 的生产互通方向继续保留。若用现有两板得到真实 B4 样本，需要先提供独立、受鉴权的 309 G → 方格原厂 T 反向触发入口，或使用可用原厂发起端。309 反向候选的首项代码约束是让单成员 60 B B0 的四字节头在真正复制到发送缓冲前保持 `38 00`，同时保留标准 LLCP 的现有长度处理、锁、资源退休和安全检查。未完成该接入前，重复观察现有 G/T 固件无法验证 T 的 `0x2810`。

本轮只读 ROM。第一次在方格闲置状态未读到 AP2，未复位。随后两个不同的代码窗口各在方格 PMU 复位后读取一次，共读取 240 B，蓝牙核和调试状态均已恢复。309 无复位，写 Flash 为零。未发送标签更新、未运行 PCM，正式回调、IQ 和 RF 关联为零。停点等证据见 `artifacts/ws63-audio/hi3372-b4-rom-envelope{,-boot}-20261207/` 和 `artifacts/ws63-audio/hi3372-b4-rom-tx-20261207/`。旧组快照的 SHA-256 为 `257e8630d212e2c39dd3355ef9343a66591a7fe7ea641ee72b4b0070247d1869`，与旧试验回执匹配。主机 151 项方格工具和 1972 项 WS63 工具用例通过，前两份实板报告逐字节重放一致。新判读只在固定 B4 头、父链及接收角色匹配时列出组、标签、槽和原始时刻。下面的命令只读文件。

```sh
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py \
  --include-xts --host-group-completion \
  --ws63-vendor-tx-elf artifacts/ws63-audio/build-fangge-vendor-radio-2m-309-20261207/ws63-audio.elf
```

#### 309 反向候选的 B0 四字节发送头

隔离开关 `--vendor-b0-tx-length` 限定已鉴权、固定对端的 309 G 反向查询构建。重定位审计要求 `evt_task_gle_acb.c.obj` 只有一处对 `em_wr` 的引用，且位于原厂 `evt_task_gle_acb_prog_llcp` 的 `+0xcc`。候选只替换该调用。原消息仍由原厂队列持有，EM 分配和 TXPD 程序仍属原厂代码。在拥有合法 EM 范围、头为 `b0 00 39 00`、总长 60 B、单成员的条件下，适配器将字节 2 置为 `38` 供原厂同步复制，然后恢复源字节。其他形状按原参数直接复制。复核本机 ROM `0x137c02` 的参数交换及同步复制调用，保留原来三个长度／地址参数。

SDK 签名与最终链接审计已通过，签名 SHA-256 `1550f85446d4aaebe020675b46bf45ee273e33ca5b41873b07ca255f3312f6d7`，ELF `e062247207c12ed7a7bc51fdea2640e086b003b8545d5855f6ba904596195977`。候选和完整复现命令在 `artifacts/ws63-audio/build-fangge-vendor-b0-tx-length-309-20261207/`。Clang ASan／UBSan 的四项 LLCP 用例覆盖修改与恢复、EM 边界、成员数、短标准包和原上下文。最初 ccache 在沙箱不可写，直接 GCC 随后命中未改动的转换及内建函数警告，日志均保留。实际 C 测试使用 EM 复制夹具。候选未部署，也未开放 B0 描述符和发布入口。现有 LLCP TX 身份快照是 59 B，接续须为受保护的 60 B B0 保留完整发送快照、实际 ACK 匹配和安全退休，再核对 B1、长 B2 及原厂 T 的正常 `0x2805/0x2810`。

### 同一固定组的标准成员创建对照

已装的 Hi3372 bmic BT 镜像（`79ff4ed4…`）和同 SDK 标准版 BT 镜像（`c970f914…`）都包含标准 `0x2803` DLI 解包描述项，后者的描述项地址为 `0x747e0`。在两份镜像的已映射加载段中未找到字对齐的 `0x00012803`，同样的枚举能定位各自 `0x12812` 的多条处理项。该检索不覆盖 ROM 或运行时生成项。原厂 Host 的单播创建参数选择 0 时发送 `0x2812`。另一分支选择 1 时发送 `0x2816`，固定镜像里对应另一目的类型 `0x5f`，不能把该开关当作标准 `0x2803`。

`--native-standard-create-control` 仍要求同一组的 `0x2811` 实际完成、两个已配置 AP 的 OPEN 应答及原厂标签报告。候选按 T/XS 10003 V1.1.0 §8.10.3 单次提交 6 B 体，预期为 `08 01 a2 00 01 00`。集合号、实际同步成员和当前 ACL 句柄来自本轮回执。固定 ACPU ELF 的 `pack_hci_gle_par` 生成原厂节点，保留既有所有者类 `0x55` 和建立事件 `0x62`。使用 Host 标识 `0xa803`，由 `gle_hci_internal_command_send` 的原厂位掩码生成 DLI `0x2803`。原厂队列拥有指令与复制体。探针分别记录传输、原始状态、Host 删除及成员回调。

成功命令状态之后仍要求实际成员回调、Host 行和 309 READY。若收到确定的非零状态且对应原厂删除已返回，只有 Host 行仍为清空状态才允许实际 `0x2804`；其成功完成另验。无状态、缺少删除回执或迟到的在途状态继续保留资源保护。和此前 `0x2812` 轮相比，只切换成员建链的 DLI 入口；该轮也不能代表标准固定组配置 `0x2802`。

方格签名 `00cced12f1598b64438d961952cccb014b78f92fa423e98c110e9e7d9c65522a`，ELF `fec8856378227d9fc3302d878e7fae92ed6f020871e68e8eb686dcad60de59b6`，期望完整读回 `473981bbdbfeb02fa30b7784720c22aef8f84db6d929984aa4e825fdc62d925c`。仍用 `[0x2d000,0x14b000)`，候选之后的字节来自完整前任 B4 导出。309 复用 `b3525807…`。固定一次 30 秒控制观察，源运行及 IQ 为零。冻结计划及两端原始数据位于 `artifacts/ws63-audio/hi3372-peer-air-native-member-standard-20261206-r1/`。方格 SDK 构建、19 个 ASan/UBSan C 场景及 84 个主机工具用例通过，主机夹具不代表实板状态。

`bce997abf` 完成一次 30.000 秒方格 G／309 T 实板观察。方格 1,171,456 B 写前和写后均逐字节匹配，实读写后 SHA-256 与冻结清单一致。进入 ROM loader 时 HSLink 的 PMU 调试恢复返回错误，但独立 P2 握手、签名 RAM loader 回执、全区读回、正常 loader 复位和应用启动快照均通过。309 复用原部署，没有重写。

| 阶段 | 同轮实测 |
|---|---|
| 固定组与标签 | 受保护的 80 tick 父连接、两个 AP 的正式 CONFIGURE 和 OPEN 均完成。原厂 `0x2811` 分配组 8、成员 `0x00a2`，`0x280f` 原始状态 0，收到同身份的应用标签成功报告。 |
| 标准创建 | 在上述回调之后，原厂队列提交 `0xa803`，实际 DLI 发 `0x2803`，6 B 体 `08 01 a2 00 01 00`，发送入口返回 0。无匹配 Controller Command Status 或原始完成。Host 在原因 `0x0102` 的等待超时中退休该命令，缓冲 `0d 00 03 28 00 00`。10 条记录，溢出 0，无 `0x2812`。 |
| 通道及清退 | 方格无成员 UP／DOWN／失败回调，未证实 Controller 成员状态。组节点保留，未发 `0x2804`，AS RELEASE 也未发出。309 的观测入口为零条所选信令、溢出 0，无 `0x0022` 或 `0x00b2`，没有 READY。309 OPEN 超时 `-8`，父连接关闭后 native、TXPD、缓冲为零，认证退休记录 `-9`。 |

这轮将标准指令的无响应定位在已验证发送入口之后。本次保留的方格签名组／标签组合没有可用的 `0x2803` 完成。还需验证标准固定组 `0x2802` 和必要的 Controller 实现，不能用这轮判定所有配置。原始日志、逐字节读回、离线判读 `independent-standard-r1.json` 和实际调用反汇编 `native-host-create-abi.asm` 位于上述目录。PCM 源、正式 PCM 回调及 E310 IQ 均为零。

### 309 发起标准同步建链，方格接收

沿用同一受保护父连接、两条 SSAP CONFIGURE 及 320 B／10 ms 业务配置。方格仍作为应用客户端，通过公开库请求父周期 80 tick。309 通过 SDK 广播角色参数申请 G，应用在实际角色和父连接鉴权满足时才武装 OPEN。方格端必须读到 T，使用本轮 CONFIGURE 交换的集合 1／成员标签 1，等原厂 Host 下发的建链回调。

标准 T/XS 10003 V1.1.0 §9.1.48 定义事件 `0x0038`。该方格原厂 `gle_iso_reg_cbk_cfm` 的 `+0x130..0x13c` 注册本机 IOB 请求 `0x003a`。两者按原始事件码分别观察。`ssf_as_server.c.obj` 初始化表使用 RV32 `+0x0c` 请求槽，服务器任务 `+0x6e6..0x6ee` 调用原厂 `sle_iso_connect_response`。采用该原生入口前必须看到同一父连接、集合及标签的 `0x003a`、同身份应用回调，以及同一 native handle 处于入站待接受状态 3 的远端组成员行。若同时出现 `0x0038`，其 native handle 也必须一致。随后分别观察原厂 UP 回调、链接状态 6、309 READY、RELEASE、终止后的 DOWN 和成员行清空。单端 LLCP ACK 只证明 309 的链路确认，单端 READY 只证明本机路径状态。

原厂对象、重定位及事件表证据见 `artifacts/ws63-audio/hi3372-peer-air-native-member-standard-20261206-r1/{hi3372-iso-event-registration.asm,hi3372-rx-member-abi.asm,hi3372-host-request-links.txt}` 和 `hi3372-peer-air-native-open-20261206-r1/stock-member-sequence/`。此次使用正常角色协商及标准 `0x0022` 发送路径。方格保持原有 Controller，避免改写事件号或建立第二个 ISO 协议所有者。发送及接收边界各自报告，缺失的请求不算 OPEN 完成。

| 冻结候选 | 签名 SHA-256 | ELF SHA-256 | 应用写入范围 |
|---|---|---|---|
| 方格 `native-incoming-open-309-r1` | `2349b43b3286bec911ab9d8496e6b18a9a31d4bf4e4c8b088d2083b0d2229a41` | `bdcb96a36409e79beda07efdf9ccccfd37494ecc743e7e4d0fc49987aa8e0cb7` | `[0x2d000,0x14b000)`，继承上版整个窗口中的末尾 5248 B |
| 309 `build-fangge-native-open-reverse-309-20261206-r1` | `b0807f1b47791aa6148932a5fce1e3deb1efcb50399855911b8b6ca2c21eac5e` | `d57f888507429503bbd1516a7938ba5a51744f82f0504ca9691bab218d040725` | `[0x230000,0x3bb000)`，使用原区间应用包并整段比对 |

同一提交 `f9d0688c3` 两端 SDK 构建、10 项 C 和 99 项 Python 离线测试通过。实际运行一轮 309 G／方格 T，309 观察窗 30.017 秒。方格 B4 整段 1,171,456 B 与预期逐字节一致，SHA-256 `660438e3d3f3ea1de86a53dea55b06f02196b2b787a3e035f285fdd902936dae`。309 首次在串口烧录复位后约 0.1 秒连接 SWD 未能检查内核，读出 0 B。保留失败，待应用启动后仅重新读回。全区 1,617,920 B 包含擦除尾部，SHA-256 `850bd07e95ec73b7f93f805ee707c3d5b05b8d39cc0a9a0d928d72bd25ca96d8`，读前后 CPU 均运行。无二次烧录。

实际无线角色分别为 309 G（0）及方格 T（1）。MTU 251 交换完成。方格 T 的 `sle_pair_remote_device` 调用返回 0，配对请求回调、鉴权完成、配对完成及 FIND 均未发生。309 在 `initial auth=1 / enc=0 / protection=0` 的状态等待，10 秒后 `query_native_auth` 返回 `-8`。方格连接和客户端已退休，入站成员记录保持未初始化。309 没有交付 `0x0022`，native 通道未武装，父连接断开且私有材料清零。这个失败发生在双 AP 配置之前，对方格 Controller 能否接收 `0x0022` 尚无判别力。持续双向 PCM 仍须通过同一次实际 OPEN、对端同步成员绑定和两端安全退休。PCM 源、正式回调和 IQ 均为零。

原始结果、两板读回及复现参数位于 `artifacts/ws63-audio/hi3372-peer-air-native-open-reverse-20261206-r1/`。`independent-reverse-r1.json` 使用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <试验目录>` 复核。`group-hci-prerequisite-review.json` 同时复核了此前两次 `0x2801` 的命令体只有偏移 8 改变，方式 0 的状态 `0x0f`、方式 1 的 Host 超时与固定入口 `0x2811` 的组及成员实测清退独立记录。固定镜像离线重放输出在 `controller-allocation-replay.txt`。

#### 由实际 G 发起配对的反向对照

第二个候选保留标准 OPEN 与安全检查。309 在实际角色符合预期后先绑定父连接及原厂事件所有者。MTU 交换及服务绑定之后，由原有父连接鉴权适配调用 `sle_pair_remote_device`。方格 T 通过现有回调接受当前父连接的配对请求，等待真实鉴权及配对通知。仅反向构建禁用方格的主动请求，方格 G 的固定组及既有 WS63 双板配置沿用历史入口。原厂 API 返回、保护位、材料封存、对端回调及 Host 清退继续分别验明。

| 冻结候选 | 签名 SHA-256 | ELF SHA-256 |
|---|---|---|
| 方格 `native-incoming-open-309-r2` | `bbc339f782e30d35debff0ef577f423c441398045591cc701130bd06a833f708` | `8318febc73a80158a228406c8365799220a9f1ca5e119c3956bfcf1cea0ae467` |
| 309 `build-fangge-native-open-reverse-309-20261206-r2` | `cd35e1c110ac2365f8e0c0e57a0070c2ecbb0e002f14bcee3f0bc64c506428ef` | `731757c3c394112fd7544848d7519d470be3d00eea69a1bb94c37ef1d389fe55` |

本次仍用同一应用地址范围，方格最后 5312 B 继承前任 B4 原始字节。两份 SDK 完整构建、14 项既有及 3 项被动配对 C 用例通过。309 链接审计分别确认父连接先武装、预期角色分支调用原厂配对及原有安全回调。首次两个链接审计因仍预期旧调用位置而拒绝产生包，保留在 `build-fangge-native-open-reverse-309-20261206-r2-{initial-link-audit,security-link-audit}/`。实板准备和固定一次控制轮参数保存于 `hi3372-peer-air-native-open-reverse-20261206-r2/plan.json`。源和 IQ 仍为零，正式 OPEN 和双向 PCM 继续按先前门槛验收。

该候选 `84ad0fb08` 的每块应用分区全区与预期一致。方格回读 SHA-256 `5b100d6dc6a31c4db70197844348cb1b3fe99d4f768e837b06a1a631da959912`，309 回读 `3b18bc0bd8c57b5144eae29ea9867010884b27802ce9b4cec0140093be275676`。两端再次确认 G／T 和 MTU 251；方格符合被动策略，未发配对请求，也没有收到对端请求。309 输出 `QUERY_SOURCE_BOUND` 后从 `query_native_auth_disconnected` 以 `-9` 清除父连接材料，期间未出现配对 API 调用成功或安全回调。方格在控制等待期结束后主动断开并注销客户端，无入站成员，OPEN 和正式 PCM 均未运行。

源码证实此候选把 `ws63_parent_auth_begin()` 放在阶段 16，它重新调用 `audio_service_session_security_quiescent()`。阶段 5 已由 `audio_service_session_bind_local_source()` 打开本地 `owner`，此状态下安全门禁返回 `AUDIO_E_BUSY`，不会下交原厂 API。此处应把请求移到阶段 5 的 MTU 确认之后、音频所有者绑定之前，沿用同一安全门禁。此处是本地调用顺序问题，尚无 Hi3372 对该主动配对请求的实板响应。后续复用已验证的方格应用，只更新 309。

309 顺序修正版签名 `6b07dca5cce7bbbda9f743d90283ca6469592089f6d630619c9067ce15789066`，ELF `da3fd1bf1dd0fc6a46e97f84f2b4f48365f9cfeefc8f340825699dcc7395ac61`。沿用同一 MTU 和原厂安全门禁，配对请求在本地音频所有者绑定之前同步下交。SDK 完整构建及绑定顺序独立判读通过；最终 ELF 的既有控制任务在 `0x2543d4` 调用 MTU 结果检查、`0x2543fa` 启动安全过程、`0x254572` 绑定本地音频所有者。未配置 G 发起的既有被动候选也通过 SDK 构建。主机验证包含 `configured_session_native_consumer`、`parent_auth_request_completion_retirement` 两项 ASan／UBSan 用例及 99 项 Python 测试。实板计划固定一轮，同配置、零 PCM 源、零 IQ，继续独立验证正常配对、OPEN 和资源清退。

`ff90a04e4` 实板顺序对照运行一轮，309 观察窗 30.000 秒。仅更新 309，应用区全量回读 SHA-256 `108944c7ced3400d761fbed66e8edea0130e01e5f3606206c0071f59a8a4d11c`。实际 309 G／方格 T、MTU 251；309 记录 `initiator=1` 先于 `QUERY_SOURCE_BOUND`，原厂安全代次捕获及审核各一次。309 当前连接初始 `auth=1, enc=0, protection=0`，方格原始连接状态是 `SLE_PAIR_NONE`（1），未发自己的配对请求。方格原厂配对完成错误 `0x8000600D`，固定 SDK 头文件 `include/middleware/services/bts/sle/sle_errcode.h` 将其定义为 `ERRCODE_SLE_AUTH_PKEY_MISS`。309 随后以 `-10` 退出并清除父材料，方格连接及客户端退休。没有双 AP 配置、成员、OPEN、正式 PCM 或 IQ。

`artifacts/ws63-audio/hi3372-peer-air-native-open-reverse-20261206-r3/independent-reverse-r1.json` 保留错误回调及前置顺序。初始安全状态与无绑定标志表明两端对现有密钥的状态不一致。现有证据止于缺密钥状态和 SDK 回调，不能证明密钥内容或原始缺失位置。隔离对照使用现有单对端删除流程，只处理 309 处的方格实验对端，并要求删除完成回调和本机记录确实消失后再广播。方格继续复用已核验镜像。

新配对候选 `build-fangge-native-open-reverse-309-20261206-r4` 仅对有明确 public 对端且由 309 担任 G 的 OPEN 试验开放现有 `--parent-fresh-pair`。应用复用 `ws63_parent_unpair_begin/poll()` 和原厂 `sle_remove_paired_remote_device()`。确认期间既有连接、所有相关队列、原厂回调和真实记录继续参与门禁。连接建立后如仍带原来的已鉴权状态则拒绝本轮。固件仅用于隔离验收，每轮冷启动对这一个地址执行现有删除流程。两端安全、配置和成员验收逻辑仍使用原路径。

309 签名 SHA-256 `7ad1032737d8631d0eca29fea62044044955bd5507faaf2b4238a6c54bb832e4`，ELF `b629b90aec73c853d370fa064c0eb870e09b0267bf01d5218a1bab2f60a45c48`。SDK 完整构建及链接到原 SDK 解绑的审计通过；`parent_unpair_one_peer_async_drain`、`parent_auth_request_completion_retirement`、`configured_session_native_consumer` 通过 ASan／UBSan 主机验证。从本机 Hi3372 SDK 头文件编译确认 `ERRCODE_SLE_AUTH_PKEY_MISS == 0x8000600D` 及 `SLE_PAIR_NONE == 1`。实际设备前置验证要求同一轮 `PAIR_REMOVE_CONFIRMED`、当前 G 角色、从无鉴权状态开始并由 309 发起。固定控制计划保存在 `artifacts/ws63-audio/hi3372-peer-air-native-open-reverse-20261206-r4/plan.json`。

#### 实板新配对通过，标准 OPEN 到达 Controller 边界

`ca1836ee9` 按计划运行一次，309 观察窗 30.007 秒。309 的 1,617,920 B 全区回读一致，SHA-256 `0bc3ef5962e25e04d7025711b47fdc5f07247e5c96d6f9119da1b027091af6ba`；方格使用第二轮已回读镜像，未重新烧录。

| 边界 | 同轮结果 |
|---|---|
| 现有绑定与新配对 | 受控启动时 `initial_record=0`，单对端删除 API 和异步回执均为 0，记录实际不存在且队列静止。309 G 从 `auth=0` 发起。方格 T 正常收到并接受一个配对请求，鉴权及配对回调各一次、状态均为 0。309 两个回调俱全，保护位 `0x0f00`，父材料成功封存。受控启动确认从无记录开始，无法从此次窗口判断旧密钥在哪次启动消失。 |
| 连接、CONFIGURE、OPEN 请求 | MTU 251，已保护父周期 80 × 125 µs。双向 320 B／10 ms，双方配置集合 1／标签 1。两个 CONFIGURE 成功，OPEN 方法回复 `02 02 01 00 02 00`，两端一致。 |
| 309 原生建链 | 按同代次 control token 发布标准 `0x0022`；收到一次原生 TX ACK，安装及调度回执均成功。随后等待真实 native READY 超时 `-8`。ACK 仅作为链路确认，原始 IQ 与独立空口解码均未执行。 |
| 方格本地接收 | 回调表注册状态 0，实际 T 角色正确。本轮已武装的 DLI 观察中匹配 `0x0038`、`0x003A`、外来身份及应用成员请求计数均为 0。未发接受、未见成员 UP，也未安装 PCM 路径。 |
| 终止与回收 | 309 经故障父连接关闭后，native、TXPD、缓冲、收发队列归零，已清父连接私有材料。正常 RELEASE 没有完成；方格未确认可释放成员，最后父连接断开、客户端注销。源时长、正式 PCM 回调、E310 IQ 样本和独立 RF 关联均为零。 |

`independent-reverse-r1.json` 在同一轮输出 `no_matching_controller_member_request`。`fangge-linked-incoming-boundary.asm` 从已安装 ELF 核对 `0x700eb4b2..0x700eb4c4` 向原厂 FSM 投递 `0x70057f8c` 的观察入口，`0x70116cda..0x70116cde` 按原始帧头读长度和事件类型，`0x70123050..0x70123054` 原厂注册 `0x003A`。该观测界限在 Controller 到 Host 事件入口，无法判断 Controller 对 `0x0022` 的接收、长度检查、内部状态分派或事件生成中哪一步首先分歧。下一步须核对方格 Controller 的 `0x0022` 解包与相应状态表，必要时用同一连接上的 E310 抓包关联实际发送和 Controller 入口。既有 `0x2811` 方式 1 本地分配／清退证据继续单列；跨端原生 OPEN、双向正式 PCM 和第三方互通仍未完成。

方格写前和写后均逐字节比较同一 1,163,264 B 范围，写后 SHA-256 `6f7b34e4c2628de614370b9cbae9781ae4cce0bef4819dd5c9a4b9d84e46dea2`。PMU 发出复位请求后调试会话返回恢复错误，P2 原始记录单独确认 ROM 握手、30,720 B RAM loader 和后续完整写后回读，正常复位及启动另有回执。309 在串口写入后独立全读 1,609,728 B，读回 SHA-256 `d61461560dec580baac226f53bd7058d6051a3a63d119893cfc278b8344a560f`。当前两个候选均留在板上。六个方格 Host C 测试、71 项方格 Python 和 13 项板对校验工具测试通过。两轮历史父连接证据重放一致。

#### `0x0022` 描述符、正常分派和拒绝分派

从前述实板原厂 BT 读回对应的 `standard-socmn2-bt-bmic` 签名镜像提取加载段，并用 microphone SDK 的 `standard-socmn2-bt` 做离线对照。两份镜像及各自 `bt_rom.sym` 的完整 SHA-256 均由 `audit_controller_open.py` 校验。对照镜像未写入方格。工具循 ROM 符号、映射后的实际跳转和返回指令获取表地址和行数。具体行保存在 `artifacts/ws63-audio/hi3372-llcp-rx-dispatch-20261206-r1/pinned-open-tables.json`。

| 检查点 | 实板对应 bmic 镜像 | 标准镜像离线对照 |
|---|---|---|
| 普通 LLCP 描述符 | `0x37f8 → 0x33c78 → 0x8038`，共 65 行。`0x80d4` 记录 `22 00 3b 00 38 00`。 | `0x37f8 → 0x30a1a → 0x8092`，同一行在 `0x812e`，字节一致。 |
| 前置描述符 | `0x3800 → 0x8026`，3 行登记 `0xb0`、`0xb2`、`0xb1`。 | `0x3800 → 0x8080`，相同的 3 个 opcode。 |
| 基础 ACB 状态表 | `0x40d0 → 0x69b10 → 0x783f4`，状态 `0x4b/0x4c/0x4d` 各有 `78/4/1` 个动作。三张表均缺少显式 `0x00080022`。`0x4b` 登记 `0x000800b0/b1/b2/b4`，动作入口分别为 `0x58f68/0x6e0cc/0x6b146/0x6b30e`。 | `0x40d0 → 0x6ac02 → 0x77e74`，相同状态、行数和 opcode，`0x4b` 对应入口 `0x59fa0/0x6dc10/0x6be7c/0x6c044`。 |
| 拒绝路由 | `0x40c8 → 0x69b30 → 0x78424`，共 13 行，`0x22`、`0xb2`、`0xb4` 的目的类型均为 `0x39`。 | `0x40c8 → 0x6ac22 → 0x77ea4`，所查路由相同。 |

`0x0022` 普通描述符的长度字段为 `0x3b`（59 B），与 309 记录的 56 B 正文加 3 B 描述长度一致。各版本对 `0xb2` 的长度字段如何用于接收仍需另核，早期实板私有信令样本记录总长 36 B。bmic 的 `0x00080003` 动作在 `0x69b82..0x69c0e` 执行。`0x69b9c..0x69bb0` 从拒绝消息取内嵌 opcode，并依据消息中的既有句柄调用 `0x52144` 查找成员索引。找到合格成员后，`0x69bb8..0x69bc0` 写目标 `0x390000 | index`，`0x69c0a` 转发拒绝消息。这条路径要求现有成员，不能用于证明新的正常 `0x0022` 会到达成员状态机。反汇编证据见同目录 `controller-mapped.asm` 和 `rom-trampolines.asm`。

在 FangGe 的固定 HSLink 上用无 CPU target 的 DAP 状态命令执行了一次实板只读观察。`fangge-live-bcpu-status.log` 记录查询前后的 MCPU `DMSTATUS=0x000c0c82`，`M_CLKEN2=0x00000007`。AP2 对同一状态读法返回 `0x00000000`，未通过调试版本校验。此值无法确定蓝牙核运行状态或普通 `0x0022` 的分派结果。没有停核、复位、写 Flash 或重复 OPEN。这轮没有新 SDK 构建、PCM 或 IQ。

当前范围缩小到普通 `0x0022` 的 Controller 接收与状态分派。固定表缺少显式动作只说明选择表不同。ROM 默认动作、动态目标、解包结果及首处分歧还需实况证据。标准对照镜像也有相同的表形，单凭本次表审计没有更换 BT 镜像的依据。继续保留原 `0x0038/0x003a`、真实成员 UP、正常 RELEASE 和正式 PCM 的门禁。

按工具 README 重放得到相同 JSON，SHA-256 `6d682142006946277bf38e50f9467c7f50275c370f505888b570ced0934a5a78`。方格工具 90 项测试通过，`compare_native_parent.py` 对第四轮输出与归档 JSON 逐字节一致，退出 1。SDK 构建与双板复测本阶段未执行。

#### 分派前的条件未知指令表

两份镜像的 `__wrap_evt_task_gle_acb_get_unknown_llcp_tbl`（`0x3818`）都以输入字节 `& 0xfd` 选择表。掩码为零时选择 14 项表，包含 `0x0022`、`0x00b2`、`0x00b4`。非零时选择 5 项表，不包含上述三个 opcode。bmic 两张表位于 `0x72b38` 和 `0x72b54`，对照镜像位于 `0x722b0` 和 `0x722cc`。扩展工具从实际跳转和双分支取数指令重放得到一致的表内容。原先的四张表输出保留。新增证据在 `pinned-open-tables-with-filter.json`。

bmic 的接收候选 `0x79906` 在镜像 `0x79cc` 的指针表中可见。它先查描述符并调用原厂 `evt_task_gle_acb_llcp_allowed_rx`，在 `0x7993e..0x79948` 再将连接环境 `+0x3a` 的字节和 opcode 交给 `0x34da2`。该函数查条件表，命中时返回 0。对于 `0x0022`，此返回值走 `0x7994c → 0x7995a → 0x7997c → 0x79990`，最终调用原厂 `evt_task_gle_acb_send_unknown_rsp`（`0xabe68`）。检查通过并且长度与描述符一致时，候选 `0x7999e..0x79a04` 分配并复制消息，向 `fsm_send_msg` 提交 `0x00080022`。至此有两个独立的判别点：调用该候选时的原始输入和 `+0x3a`，以及随后实际消费的状态。从静态指令无法命名 `+0x3a` 的业务含义，也无法确认第四轮进入了该候选。第四轮 309 保存了发送 ACK，未记录关联的入站拒绝或未知应答。

在同一块板上复用 OpenOCD 的 AP0 只读入口，核对已安装方格 ELF 的 `log_memory_region_init`（`0x22db4..0x22e08`）。`0x87008c00` 六个控制字实读为 `0x28, 0x2028, 0x3c28, 0x5c00, 0x1860, 0x1860`，与 bmic 的布局及 8 KiB BT 区一致。最后两个字是 SDK 的 BT 读写游标，本轮空闲时相等，表示当时没有待读取记录。未读取日志载荷，未停核或复位，查询前后 MCPU 均为 `0x000c0c82`。`fangge-bt-log-control-verified.log` 保留有效实测，前两份命令日志保留选项解析错误，均止于连接前。当前明确可用的取证点是 AP0 控制块；原厂日志能否提供同轮 `0x0022` 的输入及分支还需验证。接收候选的两整数诊断 `0x8c3e04e1` 只有长度对，单独出现无法唯一归入 `0x0022`。

扩展结果 SHA-256 `6a0156f6308bc0c33c0c6b270ca0871002f23726c7d728b05311258b5fab7294`，实读日志 SHA-256 `9bb51ca49884ce4f9d2de2c538c2ad3698781d5734214f222ef1c573c3f008ae`。方格工具 91 项测试通过。

#### 实板对端同步单播特性声明

T/XS 10002-2025 V2.2.0 §7.2.4、§7.3.2.12 和 §7.3.2.13 定义 `0x000a/0x000b` 的 80 位特性图。第 70 位为同步单播 G，第 71 位为同步单播 T。§7.3.2.37 的 `0x0022` 正文仍为 56 B。T/XS 10003-2025 V1.1.0 §8.5.1 和 §9.1.15 分开定义读取对端特性 DLI 指令 `0x1801`、指令状态和特性事件 `0x0016`。对于第四轮 309 ELF，`gle_connect_create_cfm` 的 `0x36d06c..0x36d07e` 在原厂条件满足时根据真实链路句柄调用 `gle_aa_cmd_read_remote_features`，后者沿原有 Host 队列生成 `0x1801`。这条已有路径用于取证。

新增观测只在 `--query-native-open` 构建生效。原生 `evt_task_gle_acb_recv_llcp` 对长度匹配的 `0x000a/0x000b` 最多复制 4 条原始特性图及 ACB、角色、对端地址和代次。无应用绑定时记录代次 0 并保留该限制。原厂接收和状态处理照常执行。记录满后累计溢出，任务在资源退休后才打印。分析器分别保留同代次宣告、绑定前相符地址、外来和冲突记录。特性声明与实际同步成员建立分别验收。本机未加入主动探针发送、特性位覆盖或额外建链条件。

方格同一探针的非停核附加实读归档于 `artifacts/ws63-audio/hi3372-llcp-live-20261206-r1/idle-debug-route.log`。AP1 的 DMSTATUS/HARTINFO 分别为 `0x000c0c82/0x001017b2`，AP2 两值均为零。AP0 对 5 个不同的蓝牙域 32 位地址返回相同 `0x3131302a`，这组数值缺少有效寄存器身份，无法推断蓝牙核休眠或调试使能状态。仅使用既有 DAP 读法，查询前后 MCPU 均运行，未改写调试或蓝牙域状态。

观察候选 `build-fangge-native-open-feature-309-20261206-r1` 的签名 SHA-256 `5165342ab89d37d3ae70db1f373904fd484b18944b71524798b2a3c30a2c0be6`，FWPKG `c1512ad2e46ab59a50caef38590c4b543d21a440c5061a7d7e6d18ba7fc9e857`，ELF `800d3f2b0c893221902300e987cd4ba703f1154ec69a32681032dd45254642c7`。SDK 完整构建和原有链接门禁通过。ASan／UBSan 下通过原生 LLCP 回归及新增特性接收夹具，关闭 LeakSanitizer。夹具覆盖长度、原厂传递、绑定前后、溢出和任务上下文。固定一轮 309 G／方格 T 控制对照，309 观察窗 30 秒、零重试、零 PCM 源及 IQ，保持既有鉴权、配置、`0x0022` 与清退门禁。仅更新 309 `[0x230000,0x3bb000)`，方格沿用匹配原证明的镜像，原始数据存于 `artifacts/ws63-audio/hi3372-peer-air-native-open-feature-20261206-r1/`。

`6c363c43e` 候选的写前 1,617,920 B 实读匹配第四轮备份 `0bc3ef59…`。首次写后 AP1 读回有 120 个差异字节，分布在应用偏移 `0x0000` 和 `0x6000` 两个扇区，保留在 `readback309-postflash-mismatch/`、`readback-comparison.json`。停止在启动建链之前。两扇区独立定点复读分别逐字节通过，随后第二次完整 AP1 读回与签名应用及末尾 FF 填充逐字节一致，SHA-256 `dbea9f5755fdf1eeedc48ec18e89b678fc12ec728f82e8f1cbbc363853866c36`。两次复核之间未重写或复位，复测通过保存为独立记录，首次读回差异的内部原因仍未知。

单次实际观察 30.004 秒。两端复位及读取退出状态 0，方格继续使用已验证的 `bbc339f7…` 应用及 `79ff4ed4…` BT。整轮由原厂正常连接路径完成以下动作。

| 边界 | 同轮证据 |
|---|---|
| 配对和父连接 | 309 对明确配置的方格地址完成原厂删除并重新发起，方格原厂配对、鉴权回调均为 0。309 保护位 `0x0f00`，父周期 80 tick。早期父连接快照 `map_pending=1`，`OPEN_ADMISSION_MAP` 在发布阶段已记录 `pending=0`、`approved=1`、`settled=1`、`sed_valid=1`。记录仅覆盖 309 的地图。 |
| 真实特性交换 | 309 的原生控制接收入口在已绑定的 `generation=1/acb=0` 收到地址 `eeef339b8d5c` 的两条消息，一条 `0x000a`，一条 `0x000b`。两条 10 B 位图都是 `a3 df ff 07 12 00 00 01 00 01`，第 70、71 位均为 0，记录溢出为 0。当前方格固件在这个父连接上没有声明标准同步单播 G 或 T。 |
| OPEN | 两个正式 CONFIGURE 与 OPEN 方法应答成功。`0x0022` 得到一次原生 TX ACK。309 进入本机原生调度。方格入站 `0x0038/0x003a` 和成员请求均为 0，无成员 UP，309 未进入 READY。 |
| 清退 | 309 超时 `-8`，native、TXPD、缓冲及收发队列归零。安全私有材料清除，退休故障保留 `-9`。方格快照读后主核正常运行。正常 RELEASE、PCM 正式回调和 E310 IQ 均未执行。 |

以工具 README 的命令复核，`independent-open-feature-r1.json` 退出 1，SHA-256 `d2c8517839b44071cfd7ab322d2eff18182132cba8e2a391118ac80d49c27730`。`open.peer_features` 为 `bound_peer_feature_seen`，`open` 为 `no_matching_controller_member_request`。这是当前方格固件真实交换的标准能力声明，与之前本机 `0x2811/0x2812` 的分配、成员 UP/DOWN 和清退并存。缺失角色位与标准 OPEN 未建立是同轮证据，尚不能定位 `0x0022` 的具体丢弃指令。继续核对方格本端 `0x0403` 和有明确标准同步单播声明、实际状态动作的 Controller 版本。正式互通仍须同轮确认能力、接收分派、成员 UP、READY 和正常 RELEASE，再启动双向正式 PCM。

本机 microphone SDK 另有测试构建 `standard-socmn2-bt-xts`，签名 SHA-256 `588818a19cc6631c9ccfb54bdd3a1bfd0fb2026e5eb80f9eb0cd50d4fbe2d18b`。它在镜像空间整体上移 `0x40000`，运行 VMA 不变。对照 `standard-socmn2-bt` 的 417,664 个加载字节，只有 `0x0000..0x0400` 加载段的 5 个字节不同，全部落在整体加 `0x40000` 的 5 条 AUIPC 取址指令中。`audit_controller_open.py --include-xts` 独立解出 XTS 的 `0x0022` 普通描述符、前置表、ACB 状态、拒绝和条件过滤，与普通镜像结果相同。证据在 `hi3372-llcp-live-20261206-r1/{xts-segment-compare,pinned-open-tables-with-xts}.json`。未部署 XTS，现有离线证据未找到它提供独立的 OPEN 实现。

### 方格本机标准能力查询

T/XS 10003 V1.1.0 §8.1.3 定义零参数 `0x0403`，成功的命令完成 `0x0002` 携带状态与 10 B 标准特性。固定 bmic 镜像 `79ff4ed4…` 的 `0x8f38` 命令表项将其指向 ROM `0x94e10`（`dm_gle_hci_rd_local_feats_act`）。同 SDK 普通镜像 `c970f914…` 的对应表项在 `0x8ebc`。此前已链接的 `native-incoming-open-309-r2` ELF 中，`gle_aa_cmd_read_buffer_size`（`0x7011404e`）以零参数原厂队列调用 `0x0402`，`gle_aa_cmd_read_local_priv_feat`（`0x70114014`）证明另一条同形命令使用原厂所有者类 `0x55`。同 ELF 的 `gle_hci_get_event_code_by_opscode` 将 `0x0403` 对应到命令完成 2。`0xfc04` 私有特性与此次读取的标准位图分别解释。

候选在 SLE 启用回调成功后，经原厂 Host 队列提交一次 `a1 03 04 00 00`。只在固定 84 B 记录内保存发送、原始入站和原厂删除返回。观测代码不改变原厂事件转发、节点生命周期或功能声明。当原始事件成功、长度有效并且原厂删除返回时，再与已鉴权链路交换中的 G／T 位对照。此构建没有连接、OPEN 和 PCM 流量。

SDK `demo_bmic_rx` 构建及签名通过。候选签名 SHA-256 为 `109f70d4b14c9c3e9bf3c367d153b59e60f664533b9cb8f1868e13add437fe33`，ELF 为 `70268ac42dbccf4a46fcecf166e7f5bfef99d7c59677d2f54b6f5e7f77080efe`。固定一次方格单板查询，沿用 P2 写前和写后整区比对，范围为 `[0x2d000,0x14b000)`。计划、实际链接指令和安装／前任恢复包在 `artifacts/ws63-audio/hi3372-local-features-20261206-r1/`。命令和依赖见 [工具说明](../../tools/ws63_audio/hi3372_peer/README.md#本机标准特性查询)。

`3eef7a96a` 的方格实板查询执行一次。原厂签名 RAM loader 接收 30,720 B 并返回 `5a a5`。进入 ROM 下载时 OpenOCD 报调试恢复失败，P2 独立确认进入下载器。前任 B4 全读匹配，写后同一窗口 1,171,456 B 逐字节通过，SHA-256 `1de3a12d20b4d45410338bf9e5274488580727aa2838503be36822091dc9707a`。同一 P2 会话正常启动，再由 HSLink 读取 84 B 记录。读取前后主核均为 authenticated、allrunning。方格保留这张单次查询应用，恢复包已留档。本轮未操作 309 或 E310，PCM 源运行 0 秒、有效正式回调和 IQ 样本均为 0。

| 原始边界 | 实板结果 |
|---|---|
| 发送 | 原厂传输一次 `a1 03 04 00 00`，返回 0。 |
| 完成 | 一次 `02 00 0e 00 03 04 01 00 a3 df ff 07 12 00 00 01 00 01`。类型 `0x0002`，opcode `0x0403`，额度 1，原始状态 0。 |
| 退休 | 原厂命令删除恰好一次，原因 0。 |
| 与 309 对照 | 本机 10 B 与 309 在同一已绑定父连接上保存的 `0x000a`／`0x000b` 位图逐字节一致。G 位 70、T 位 71 均为 0。 |

独立读取原始 RAM 并比对两条对端记录的结果为同目录 `independent-local-features-r1.json`，SHA-256 `663fc1ae1aeebad4efdea10feb532ae59a62a507650b1e567816d11d5a6b457c`。工具快照回执及原始事件在 `observed-3372/`。

重新用 `compare_native_parent.py` 回放同一 309 与方格的历史实板数据。方式 0 的 `0x2801` 原始 `01 28 01 0f 08 01 00 00` 与解包后方式字段检查吻合。方式 1 的 `0x2801` 实发体仅偏移 8 变化，仍缺原始 Controller 完成，`0d 00 01 28 00 00` 由 Host 超时路径生成。原厂固定方式 1 `0x2811` 的 `11 28 01 00 08 01 a2 00` 与 Host 实读成员 `0x00a2` 一致，`04 28 01 00 08` 和 Host 节点消失共同验证清退。三次回放存为 `group-{result,transport,fixed}-rechecked.json`，退出码分别为 1、1、0。

固定参数标准命令 `0x2802` 在 bmic 的解析描述表 `0x74ec8` 登记 35 B，本机原厂 `0x2811` 在 `0x74edc` 登记 36 B。普通及 XTS 镜像的相应条目在 `0x747b8`、`0x747cc`。bmic 已解出的四张组动作表均缺 `0x12802`／`0x12803`，原厂固定组和建链的动作各自存在。原始表项见 `standard-group-table.json`。本机清退通过只覆盖 `0x2811` 路径，`0x2802` 的 Controller 消费仍无实板结果。

当前方格 Controller 明确报告两个标准同步单播角色均不支持。此前方格发出的原厂建链信令为 `0x00b2`，反向由 309 发出的标准 `0x0022` 没有在方格 Host 形成匹配的成员请求。仍未定位方格内部负责拒绝或过滤的首条指令。解除正式 OPEN 门槛需要有适用标准角色、真实 `0x0022` 处理和成员建链完成的 Controller 候选。使用同一次实板的双端 READY 与安全清退作为发起双向 PCM 的前提。旧 OPEN 失败及 M0～M5 验收继续保留。

### 组完成与 OPEN 前置核验

对 309 T／方格 G 的三个存量实板轮次重新读取 ELF 绑定的 RAM 原始记录。两个 `0x2801` 的 22 B 体只有偏移 8 变化。复用原厂校验指令的 QEMU 对照再次确认方式 0 被拒、方式 1 通过头部准入。该准入结果止于头部。

| 入口 | 原始证据 | 范围 |
|---|---|---|
| `0x2801`，方式 0 | Host 收到 `01 28 01 0f 08 01 00 00`，Controller 完成状态 `0x0f`。 | 失败回执内的成员数量及尾部 `0000` 不构成分配。 |
| `0x2801`，方式 1 | 原厂传输 `a1 01 28 16 00 08 10 27 00 10 27 00 00 01 00 14 00 14 00 01 00 40 01 40 01 00 00`。无匹配 DLI 入站，Host 生成 `0d 00 01 28 00 00` 并以 `0x0102` 退休命令。 | 双 AP 配置应答已核验，控制清退和组配置完成未获确认。 |
| `0x2811`，方式 1 | 配置 `11 28 01 00 08 01 a2 00`、删除 `04 28 01 00 08` 都在 DLI 入站与 Host 原厂命令退休处逐字节匹配。 | 组 8、成员 `0x00a2`、Host 回读及组删除通过。属于原厂固定组入口。 |

按本机 T/XS 10003 V1.1.0 §8.10.2，标准 `0x2802` 的组周期单位为 250 µs，方式 1 为交叉配置。bmic 的 `0x2802` 解包入口 `0x4d496` 和原厂 `0x2811` 的 `0x4d5d6` 不同。原厂 36 B 体偏移 1 取自成员输入首字节，标准单成员体有 35 B。即使按标准准备请求，当前 SDK 的成员登记仍有独立缺口。已实板验证的固定组 ELF `7fe3dc0e…` 中，`gle_iso_set_iog_param_cfm` 在 `0x70121fda..0x70121fee` 只把 `0x2811`、`0x2801` 分派给更新函数，`0x2802` 会跳过两次调用。该结论限于这个已链接处理函数和固定镜像中已核对的动作表。没有上板发送 `0x2802`，其他潜在处理路径尚未证明。正式候选需要有可验证的 `0x2802` 配置完成／登记／删除，以及标准 `0x0022` 成员建链路径，再接正式 OPEN。

本轮还用 HSLink 复读方格当前 84 B 记录。`0x0403` 原始完成仍为 `02 00 0e 00 03 04 01 00 a3 df ff 07 12 00 00 01 00 01`，与原记录逐字节一致，G／T 位 70／71 均为 0。主核短暂停住后恢复运行。此次未重新发 HCI、复位、写 Flash 或运行新的 309 双板轮次。标准 OPEN 使用已经保存的控制试验证据，仍缺方格匹配的成员请求及双端 READY。PCM 源时长、正式回调、IQ 和 RF 唯一关联均为零。

重放用 `python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py <试验目录>`，依次选择 `hi3372-peer-air-native-controller-{result,transport,fixed}-20261206-r1` 和 `hi3372-peer-air-native-open-feature-20261206-r1`，退出码为 1、1、0、1。新证据、SDK 反汇编、QEMU 输出及校验索引保存在 `artifacts/ws63-audio/hi3372-hci-groups-replay-20261206/`。旧轮次和旧判读均保留。

### 复核装机身份及同 SDK 的可用候选

证据位于 `artifacts/ws63-audio/hi3372-open-gate-20261206/`。从原始二进制及 UART 再判读了方式 0、方式 1 自动入口、方式 1 固定入口及两方向的 OPEN。方式 0 的 `0x0f` 来自 Controller 完成字节。方式 1 的 `0x2801` 仍只观测到 Host 超时。方式 1 的 `0x2811` 确认组 8 和成员句柄 `0x00a2`，`0x2804` 返回状态 0，Host 删除原组。方格为 G 的原厂创建仍在 309 入口只记录到 `0x00b2`。309 为 G 的标准 `0x0022` 对照仍缺方格匹配的成员请求。五轮重放退出码为 1、1、0、1、1。参见 `replay-exits.txt` 和各轮 JSON。

本轮实板只读取证。方格以 HSLink 短暂停核，先在同一次读取中比对 ACPU 和 BT 各 72 B 的代码信息，再读取已退休的 `0x0403` 记录。ACPU 与 `109f70d4…` 的安装回执匹配，BT 与 SDK bmic 签名镜像 `79ff4ed4…` 的代码信息匹配。主核在读取前及释放后均为 authenticated、allrunning。原始完成仍为 `02 00 0e 00 03 04 01 00 a3 df ff 07 12 00 00 01 00 01`，G/T 特性位均为 0。309 用 AP1 实读应用代码信息和另一段正文，共 200 B，两段均与先前完整读回的 `5165342a…` 候选一致，读取前后均在运行。本轮按选定字节核对身份，两板整区依据仍为各自历史读回。见 `fangge-live/` 和 `309-live/`。新 HCI 请求、新两板无线轮次、PCM 源时长及 IQ 样本均为 0。

扩展原有镜像审计。对 bmic 在 `0x51bf2`／`0x51c20`，普通与 XTS 在 `0x52b8e`／`0x52bbc`，沿表读取调用和 `fsm_register(0x79)` 指令确认使用的四张组动作表。三份镜像均有 35 B 的 `0x2802` 和 6 B 的 `0x2803` 描述项。四张表里均未登记 `0x12802` 或 `0x12803`，原厂固定配置、成员创建和组删除动作均存在。已解析的基础 ACB 动作表仍缺显式 `0x00080022`。详见 `pinned-group-and-open.json`，运行时 ROM 缺省分派继续未观察。

复现方式见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。309 读取复用了 `runtime_image.ap1_read_command()`，生成的两个范围和命令留在 `309-live/readback.cfg`。主机工具 98 项通过，原厂 bmic 校验指令的已有 QEMU 重放通过，三份 SDK 镜像静态审计通过。证据 SHA-256 见同目录 `evidence-index.json`，本轮无新 SDK 构建。

方式 1 原厂分配及清退的实板结果保留。正式 OPEN 的下一验收条件是取得具有对应角色能力、可观测标准组完成和成员处理的 Controller／Host 组合。先验证同轮双端标准 OPEN、成员 READY 和清退，再启动 320 B／10 ms 双向正式回调。当前三个 SDK 镜像的已核查路径未提供这一组合。未改变特性位、当前固件或验收门槛。

### 标准固定组 `0x2802` 实板判别候选

新候选在已鉴权父连接及双 AP CONFIGURE 成功后，沿原厂 Host 队列及 DLI 发送单次方式 1 的标准 `0x2802`。按 T/XS 10003-2025 §8.10.2 编码 35 B，保留 `0x2811` 实板对照的 320 B／10 ms SDU、事件组 40 × 250 µs、双向 FT=1、BN=1 及其余参数。原厂 `0x2811` 在集合标识后另有一个字节。新版记录在原始 DLI 和 Host 命令回收处分别保留回执。只有两份成功回执一致、成员句柄与 Host 登记一致且同组应用回调成功，才允许发原有删除请求。失败和超时保留记录及仍可能被引用的资源。

方格 `demo_bmic_rx` 通过 SDK 构建及签名。签名 `fa6622b825aee46b6bff1c381d1c09f2a4cb589fa76bdccc362a7df1d0b09940`、ELF `5e27d4e6ac99d2b2765a5f86ee68d11fea17913ca85804a1bff280d333672d7e`。30 项 ASan／UBSan C 用例覆盖自动、原厂固定和标准固定三条控制入口，底层发送、原始回包、回调和组条目由夹具提供。98 项工具测试通过。构建清单在 `hi3372-peer-sdk-20261206/standard-fixed-309-r1/manifest.json`，均位于 `artifacts/ws63-audio/`。

固定方格 G／接 E310 的 309 T 一轮 30 秒控制观察，源和 IQ 为零。方格实证组完成、Host 成员登记和清退后，才进入双端正式 OPEN。方格仅覆盖已备份应用范围 `[0x2d000,0x14b000)`，使用前任 P2 全区回读制备安装和恢复包。309 复用此前已验证的受保护双 AP T 端候选 `351035c6…`，应用范围 `[0x230000,0x3b9000)`。实际窗口和完整身份见 `artifacts/ws63-audio/hi3372-peer-air-standard-fixed-20261206-r1/plan.json`。部署及离线判读见[工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。

`a5ec4da45` 实板候选执行一轮，309 观察窗 30.0266 秒，无无线重试。309 首次 AP1 全读有 98 字节差异，均位于首扇区。未改写或复位即独立读取首扇区并匹配，随后全区 1,609,728 B 匹配，SHA-256 `d61461560dec580baac226f53bd7058d6051a3a63d119893cfc278b8344a560f`。原因尚未确认，原失败在 `readback309-first/`。方格 PMU 请求后调试释放报错，由 P2 同轮握手及原厂 RAM loader 的 `5a a5` 独立确认进入下载器。P2 写前逐字节比对前任，写后 1,171,456 B 与期望匹配，SHA-256 `193f041a506b10961adc38a4b83cb11a07e5bcebd5ce04f2077419ff88b76b01`。原厂正常重启后的空检记录没有组请求。

| 边界 | 同轮结果 |
|---|---|
| 父连接及双 AP | 实读父周期 80 tick、保护 `0x0f00`、`map_pending=0`。309 真实回答 `01 01 01 00` 和 `01 01 02 00`，与方格回调一致。 |
| 标准固定组发送 | 方式 1、35 B 命令体、40 B 原厂 DLI，一次 `a1 02 28 23 00 …`，传输入口一次返回 0。 |
| 原始 HCI 与成员 | 无匹配 Controller 入站。Host 以 `0x0102` 回收命令并给出 `0d 00 02 28 00 00`。没有组成功回调，没有有效成员句柄。方格仍持有组 8 的 Host 预留，未发 `0x2804`，底层最终状态未获确认。 |
| 断链和业务 | 309 的等待超时 `-8` 后父连接断开，任务和 HCI 队列分别 33/33，`PARENT_AUTH_RETIRED` 保留 fault `-9`。方格也记录断开，Host 清退检查超时。OPEN、PCM 源、正式 PCM 回调及 IQ 均为零。 |

首份离线判读用了旧缓存基址，保留 `independent-first-invalid-abi.json` 和退出 2，随后按签名 ELF 将缓存固定为 `0x6000f9b8`，未追加硬件轮次。`compare_native_parent.py` 独立确认方式 1 传输和 Host 超时，即使后续父连接清退不满足总判据也保留这一局部证据。最终 `independent-standard-fixed-r1.json` 退出 1，SHA-256 `e576ffe242f8cff1dc401783394ba6e71dc6242a5407ae8e25f7376887ba0bdb`，原始文件由 `evidence-index.json` 校验。

方式 1 的原厂 `0x2811` 实测成功，标准 `0x2802` 已实发但从 DLI 边界仍无 Controller 完成。静态注册表缺少 `0x12802` 与该结果相符，Controller 的运行期首处分歧仍未观察。正式 OPEN 的最小解除条件是具备标准角色的 Controller 返回可核验标准组完成，经 Host 登记实际句柄并完成本地组清退。之后才验证 `0x0022`、双端 READY、RELEASE 及 320 B／10 ms 双向正式回调。未用原厂私有建链成功替代标准任务，当前候选和恢复包均留档。

### 方式 1 装机复核与替代 Controller 筛查

从源码 `35dcf622b` 接续。按原始快照重放六轮 Hi3372／309 现场，方式 0、方式 1 自动、方式 1 原厂固定、方式 1 标准固定、方格发起 OPEN、309 发起 OPEN 的退出码依次为 `1、1、0、1、1、1`。方式 0 的原始 `01 28 01 0f 08 01 00 00` 与已核实的头部准入相符。标准固定 `0x2802` 的本地 `0d 00 02 28 00 00` 伴随 Host 清退原因 `0x0102`，没有匹配的 Controller 状态。原厂固定 `0x2811` 仍独立确认组 8、成员 `0x00a2` 及 `0x2804` 删除。方格发起的原厂 OPEN 在 309 记录 `0x00b2`，反向标准 `0x0022` 已获链路 ACK，方格没有产生匹配成员请求。

本次又只读核对装机身份。方格在同一短暂停核窗口比对 ACPU／BT 各 72 B，读取 392 B 的 `0x2802` 记录并确认恢复运行。记录与原现场逐字节一致，SHA-256 `ac717478c4977f5d244b3e15cf77b7f0342008c5689986373d44c5df94f3d76d`，未出现迟到的匹配 HCI 入站，Host 仍仅保存一次 `0x0102`。接 E310 的 23121309 使用 AP1 读取 72 B 代码信息和 128 B 应用正文，两段均与已验证的 `351035c6…` 候选匹配，CPU 读取前后均运行。没有重新发送 HCI、烧录、复位或新增无线轮次。两端正式 PCM 回调、源时长及 E310 IQ 均为零。

离线审计在 bmic、standard、XTS 三份已固定哈希的镜像中映射到同一候选位置 VMA `0x550`、文件偏移 `0xa40`。该处 10 B 均为 `a3 df ff 07 12 00 00 01 00 01`，与有 BT 装机见证的 bmic `0x0403` 原始成功完成逐字节相同。只有 bmic 已实测角色位 70／71 均为 0；另两版的字节对照与组和 ACB 动作审计是离线证据，ROM 对该数据的加载及运行时状态未独立实测。现有 SDK 没有提供重刷其余两版就能完成标准组及 OPEN 的证据。公开认证名单列出 Hi3372 芯片的星闪 E 2.0 音频测试，公开条目没有给出可对应本板的 Controller 镜像版本或哈希。[星闪联盟产品认证](https://www.isla.org.cn/trial/certificationList)

原始读回、复现脚本、六轮离线结果与索引均存于 `artifacts/ws63-audio/hi3372-controller-candidate-review-20261206/`。99 项工具测试通过，索引的 73 个文件均通过 SHA-256 校验。审计 JSON SHA-256 `b2297e48439956c3cbee9fce22605dcb2e54855924094eb8201238b84f86eb45`。重放命令见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。解开当前阻塞需要一套能在这块 Hi3372 上实报相应 G/T 角色，并给出真实标准固定组完成和成员登记的匹配 Controller／Host 发行件。先以 309 验收组、成员句柄与清退，随后才依次运行双端 OPEN 和双向 320 B／10 ms 正式 PCM。

### 当前 SDK 的 Host 组完成路径

从 `e0f0bf2a2` 接续，分别从 bmic、普通版和 XTS 对应的三份 `libbth_gle.a` 提取 `gle_isom_core.c.obj`。bmic 对象与另外两版不同，三个对象的 `.text.gle_iso_set_iog_param_cfm` 都是同样的 158 B，SHA-256 为 `0b3171ca1bcafd1a5c53a566f0090ca7e0e316a34c703125d5f08c64f22618ae`。

当完成数据存在时，函数在 `+0x18` 读请求操作码，在 `+0x36..+0x42` 比较 `0x2811` 和 `0x2801`。重定位确认 `+0x4a` 和 `+0x7c` 分别调用普通和原厂固定组完成函数，`0x2802` 则经 `+0x42 → +0x84 → +0x94` 越过两处组更新。三份签名 Controller 的已核实组动作表也都缺少 `0x12802` 和 `0x12803`。Host 的分支证据与实板 Controller 完成缺失是两个独立断点。证据范围限于这三份固定发行件及已追踪的分派链。

重新解析六轮原始记录，退出码依次为 `1、1、0、1、1、1`。方式 0 重现原始 `01 28 01 0f 08 01 00 00`。方式 1 的原厂固定组回执 `11 28 01 00 08 01 a2 00` 与真实 Host 组 8、成员 `0x00a2` 匹配，删除回执 `04 28 01 00 08` 与 Host 条目消失匹配。标准方式 1 的 `0x2802` 只有 Host 超时 `0x0102`。两个方向的历史 OPEN 均未通过。

100 项 Hi3372 主机工具测试与既有 73 项证据哈希通过。方格 P2、HSLink、23121309 和 E310 仍可枚举。本轮新增实板轮次、PCM 源时长、正式回调及 IQ 均为零。下一轮需使用支持所选角色的匹配发行件，先同轮拿到标准组 Controller 完成、Host 成员登记和资源清退，再进入标准 OPEN 和双向 PCM。原始回放及复现参数位于 `artifacts/ws63-audio/hi3372-host-group-completion-20261206-r1/`。该目录审计 JSON 的 SHA-256 为 `196d7690edab818d560daaca089e22de29097dcf550936b856ebf9b4deb95f88`，索引内 12 个文件均匹配。[复现命令](../../tools/ws63_audio/hi3372_peer/README.md)

### 当前装机的方式 1 回读与其余 SDK 目标

从 `86da5d409` 接续。用 HSLink 短暂停住方格主核，在同一次读取中比对 ACPU 和 bmic BT 各 72 B 代码信息，再读取已退出控制试验的 392 B HCI 记录。主核在读取前和释放后均为 authenticated、allrunning。记录 SHA-256 为 `ac717478c4977f5d244b3e15cf77b7f0342008c5689986373d44c5df94f3d76d`，与实板原记录逐字节相同。仍无 `0x2802` Controller 入站或 `0x2804` 删除记录；Host 按 `0x0102` 退休指令，成员句柄未填写。23121309 的 AP1 同轮只读核对包括 72 B 应用代码信息和 128 B 应用正文，均匹配已整区读回的 T 端候选，读取前后 CPU 运行。

六轮历史实板的原始日志和快照重放与 `b7583dbfc` 证据逐字节相同。方式 0 的原始完成为 `01 28 01 0f 08 01 00 00`，已核实的头部校验拒绝方式 0。方式 1 的 `0x2801` 自动入口和 `0x2802` 标准固定入口均只见 Host 超时。方式 1 的原厂 `0x2811` 分配了组标识 8、成员句柄 `0x00a2`，`0x2804` 的 Controller 成功回执与 Host 组条目消失一致。

此次按本机 SDK 目录实际清点了五个 Host 目标和三个签名 BT 镜像。headset 的 `demo_bmic_rx`、`demo_bmic_tx`、`usb_dli_dongle` 三份 `libbth_gle.a` 的 SHA-256 均为 `b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780`。两个 bmic 制包入口也选择同一份 `standard-socmn2-bt-bmic`。本地 `usb_dli_dongle` 的 `dli_app.c` 只绑定自测回环，`dli_usb_init()` 返回 `-1`，未找到该目标专用的签名 BT 镜像。其余两个 Host 目标是已核查的普通和 XTS 版本。两次标准 OPEN 方向对照的失败继续保留。海思公开产品页载有芯片级 E 2.0 规格，公开开发资源页未查到能与方格板匹配且提供标准组配置的具体发行件。[Hi3372V100 产品页](https://www.hisilicon.com/cn/products/connectivity/smartphone-wearable/nearlink-audio/hi3372v100) [海思开发资源](https://developers.hisilicon.com/cn/devcenter/resources)

解除门槛需要匹配方格板的 Controller／Host 发行件，在选定角色上实报所需同步单播能力，给出标准组成功完成、真实 Host 成员登记及删除回读。满足后再与 23121309 验证 OPEN、双端 READY 及正式双向 320 B／10 ms PCM。此次无新 HCI 指令、无线轮次、烧录、复位或 IQ。100 项 Hi3372 主机工具测试通过。本次回读、SDK 文件与源码入口的哈希、重放命令和 30 项校验文件见 `artifacts/ws63-audio/hi3372-mode1-release-check-20261206/`。

### 方式 1 标准固定组复测

2026-12-06 从 `9eb340b1a` 接续。先独立重读三次历史实板的原始 HCI。方式 0 的 `0x2801` 完成帧为 `01 28 01 0f 08 01 00 00`。固定 BT 镜像的头部检查只准入方式 1，原厂指令重放也复现该校验。方式 1 的同一自动入口发出后只有 Host 超时。方式 1 的原厂固定入口 `0x2811` 曾收到 `11 28 01 00 08 01 a2 00`，原厂 Host 登记组 8 和成员句柄 `0x00a2`，随后 `0x2804` 收到 `04 28 01 00 08` 且组条目消失。这组回执仅证明原厂固定入口的组、句柄和清退。

复测前确认设备空闲。复用方格签名 ACPU `fa6622b8…`、bmic BT `79ff4ed4…` 和 309 应用 `351035c6…`。先比对两端装机代码信息，309 另读应用正文，方格读出上一轮留存的 392 B HCI 记录。方格主核读完恢复运行，309 读取前后均运行。冻结方格 G／接 E310 的 23121309 T 各一次正常复位、1 轮控制观察、零重试。复用既有全区读回证据，本轮无写入。309 实际观察 30.003192 秒，两端观测程序正常退出。

| 边界 | 同轮实测 |
|---|---|
| 父连接和双 AP | 实读父周期 80 tick，保护位 `0x0f00`，`map_pending=0`。两项 PCM CONFIGURE 应答分别为 `01 01 01 00` 和 `01 01 02 00`。 |
| 标准固定组下交 | 方式 1 的 `0x2802` 一次，35 B 命令体，40 B 原厂 DLI，传输入口返回 0。 |
| 完成和句柄 | 观测窗口内无匹配 Controller 完成。Host 以 `0x0102` 退休命令，合成记录为 `0d 00 02 28 00 00`，成员句柄仍未填写。新旧 392 B HCI 快照及 68 B Host 组快照分别逐字节一致。 |
| 清退 | 方格保留组 8 的 Host 预留，未发 `0x2804`。309 父连接断开，适配器保留 fault `-9`，私有材料副本已清除。独立判读退出 1，正式 OPEN 门槛未通过。 |

没有进入 OPEN，PCM 源、正式回调和 E310 IQ 均为 0。当前发行件上以 `0x2802` 继续重试没有新的判别条件。解除门槛仍需要匹配的 Controller／Host 发行件给出原始成功完成、真实组／成员登记和清退。原厂 `0x2811` 的成功记录继续单列。

复用现有工具及两张安装镜像。100 项 Hi3372 工具测试通过，选定 Controller 原厂解包和头部校验重放通过。本轮无新 SDK 构建。原始 UART、读回、冻结计划及 75 项哈希索引均在 `artifacts/ws63-audio/hi3372-peer-air-standard-fixed-20261206-r2/`。独立结果 `independent-standard-fixed-r2.json` 的 SHA-256 为 `6c6d3bd8c021d5a296ab93cb94672436142f36b322266ab331cb82e8db09f2a2`。

```sh
d=artifacts/ws63-audio/hi3372-peer-air-standard-fixed-20261206-r2
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$d"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 方式 1 标准固定组的解包与分派边界

从 `013790d8b` 接续。方格当前 ACPU 和 BT 代码信息与已部署镜像匹配。HSLink 用原有短暂停核流程重读 392 B HCI 快照，主核恢复运行。快照 SHA-256 为 `ac717478c4977f5d244b3e15cf77b7f0342008c5689986373d44c5df94f3d76d`，与标准固定组复测原件逐字节一致。仍无 `0x2802` 匹配入站，记录为 Host 超时 `0x0102`。接 E310 的 23121309 仍装有 `351035c6…` 对应候选，实读代码信息 72 B 和应用正文 128 B 均与全读参考匹配，读取前后 CPU 均运行。

独立重放原始方式 0、方式 1 自动、方式 1 原厂固定和方式 1 标准固定四轮，工具退出分别为 1、1、0、1。前述方式 0 完成帧 `01 28 01 0f 08 01 00 00` 中状态为 `0x0f`。方式 1 原厂固定入口保留组 8、成员 `0x00a2` 和 `0x2804` 删除完成。标准固定组的两次硬件观察各约 30 秒，仍缺 Controller 完成、真实成员句柄和清退。

使用 bmic 签名 BT `79ff4ed4…` 的 `0x4d496..0x4d5d4` 和相关复制指令，QEMU 重放这次读回的 35 B 实际标准下交体。原厂解包返回 0，解出组 8、方式 1、一个成员、40 tick 组周期和双向 320 B 最大 SDU。对照删去末字节后返回 1。输出核对了 35 个字段字节及所在解包位置。厂商栈保存／恢复由等效夹具实现，ROM 复制使用替身；Controller 实际传输、调度、资源申请与完成回执仍由实板验收。四张已核实的组动作表缺少 `0x12802`，目前将下一判别点收窄到解包后的消息路由和动作选择。

在主核持续运行时，独立尝试已提供的 AP2 只读状态入口，蓝牙核端返回 `DMSTATUS=0x00000000`，版本检查失败。主核读前、读后均为 `0x000c0c82`。目前还缺可直接观察蓝牙核运行期消息的调试入口，或能在方格实际返回标准组成功完成的配套 Controller／Host 发行件。本轮新增无线轮次、源时长、正式回调和 IQ 均为零。标准 OPEN 继续以真实组配置、成员登记和删除为门槛。

100 项 Hi3372 工具测试通过。新取证、原始快照、QEMU 输出及 29 项哈希索引位于 `artifacts/ws63-audio/hi3372-mode1-boundary-20261206/`。原实板复测索引的 75 项也全部匹配。复现见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。

### 装机 HCI 读回与组级缺省分派

以 `047cfdc3e` 为源码基线。完成一次 Hi3372 与接 E310 的 23121309 装机读回。Hi3372 主核经 HSLink 短暂停核，核对 ACPU／BT 代码身份并读取 392 B HCI 快照，随后恢复运行。快照 SHA-256 `ac717478c4977f5d244b3e15cf77b7f0342008c5689986373d44c5df94f3d76d`，与此前方式 1 标准固定组实板记录一致。309 的两段应用字节匹配已读回的 `351035c6…` 候选，AP1 读前、读后均确认 CPU 在运行。

| 实板路径 | 原始结果 | 组、成员和清退 |
|---|---|---|
| 方式 0，`0x2801` | Controller Command Complete `01 28 01 0f 08 01 00 00`。原厂头部准入指令重放拒绝方式 0。 | 拒绝组配置。 |
| 方式 1，原厂 `0x2811` | Controller 完成 `11 28 01 00 08 01 a2 00`。 | 原厂 Host 组 8、成员 `0x00a2`。`0x2804` 完成 `04 28 01 00 08`，Host 组条目消失。 |
| 方式 1，标准 `0x2802` | 已发 35 B 命令体。两次控制实板观察均无匹配 Controller 完成。Host 超时清退原因 `0x0102`，合成记录 `0d 00 02 28 00 00`。 | 没有有效成员句柄。Host 组 8 仍为预留，未发 `0x2804`。 |

将组上下文 `+20` 注册的回调也纳入静态审计。bmic 的 `0x51ac4` 经 `0x51a94` 匹配 `0x9dec` 的四条动作，普通及 XTS 镜像的 `0x52a60` 经 `0x52a30` 匹配 `0x9d60`。两套动作表均只有 `0x12812`、`0x12804`、`0x12811`、`0x12810`。三份镜像的组状态动作表及这条额外分派路径均缺 `0x12802`、`0x12803`。此结果覆盖签名镜像中的显式组级查表，ROM 内部路径和实际执行仍未取证。`opensparklink-dongle` 带的 bmic 签名 BT 与装机参考逐字节相同，SHA-256 `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。

101 项 Hi3372 主机工具测试通过。QEMU 用本次装机读回重放，完整 35 B 的原厂解包返回 0，截短到 34 B 返回 1。四轮历史原始记录的独立判读退出码依次为 1、1、0、1，对应方式 0 自动、方式 1 自动、方式 1 原厂固定、方式 1 标准固定；标准固定最近一轮实际观察 30.003192 秒。记录保存在 `artifacts/ws63-audio/hi3372-mode1-live-gate-20261206/`，`dispatch.json` SHA-256 `5a15228366cbe36dd2ea5757eeda51abec0c3cab9000d687c3489ee39dedf4f0`。本次仅作装机读回与离线核查，新无线轮次、源时长、正式 PCM 回调、E310 IQ 均为零。

继续使用真实标准组完成、真实 Host 成员登记及组清退作为 OPEN 前置条件。现有标准固定组已两次实板复测超时，下一轮的最小解除条件是有匹配发行件或经确认的原厂入口，可在所选角色提供这些结果。

```sh
d=artifacts/ws63-audio/hi3372-mode1-live-gate-20261206
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py \
  --include-xts --host-group-completion
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### BCPU 跟踪寄存器的两路只读探测

本机 SDK `socmn2_bcpu_trace_ctl_rb_reg_offset.h` 将 BCPU 采样配置及状态放在 `0x5900c000`，`hal_cpu_trace.c` 使用另一个 `0x57000400` 窗口读取锁存的 PC／LR。采样配置按编译核心选择，现装 ACPU ELF 的 `hal_cpu_trace_enable` 对应 MCPU 分支。BCPU 的原厂 trace 记录定义为 `time/lr/pc` 三个 32 位字，ABI 参考还包括 `cpu_trace.h` 和 SDK 的 `dumpinfo_parse/cpu_trace.py`。

在 23121301／23121305 静态应用区回读时，使用独立 HSLink 对方格先走 AP0 半字读取，再用已验证的 AP1 主核短暂停核流程复核同一组寄存器。两路对 `0x5900c000` 的 ID、控制、模式、结束地址高低字和 DONE 共六个地址均返回 `0x302a`，其中控制和 DONE 的同值包含 SDK 字段之外的位。`0x570007a0` 的锁存状态与 `0x570007a8..0x570007b4` 的 PC／LR 均读零。AP1 另外读出的 72 B BT 代码信息与已有装机记录逐字节匹配，主核探测后恢复 `allrunning=1`。本轮只验证读路径返回了这些值，无法用它们判断采样是否启用、分辨 `0x2802` 走过的指令或证明 BCPU 停机。

未触发 PC／LR 锁存、未使能采样、未设 DMA 地址，也无 `0x2802` 新请求、无线轮次或 Flash 写入。结论是两条探针读路径均无法从当前寄存器状态取得可判别的运行证据。后续要使用能实证的原厂 BCPU trace／DFX 路由及专用、有界的已验证缓冲，或换用实际支持标准组的发行件。在实板确认组、句柄和清退之前，标准 OPEN 和正式 PCM 仍未执行。

记录在 `artifacts/ws63-audio/hi3372-bcpu-trace-access-20261206/`。`openocd.log` SHA-256 `1f553cfda5c37f646f7059886c68992dd91efe0ae7bbeebbc7b17393b8d4ac4f`，`ap1-openocd.log` SHA-256 `bb0adc54aa24c60365eeca5d6387be4bd4701f9e7c1040aa75d569f3ce783d87`。复用现有 HSLink 的同版 OpenOCD／`hi3372.cfg` 与 `probe.tcl`；AP1 对照用 `probe-ap1.tcl`，设置 `HI3372_MCPU_DEBUG 1` 与绝对 `READOUT` 路径。两个脚本均要求读取前主核在运行，AP1 会短暂停核并恢复。`python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/hi3372-bcpu-trace-access-20261206/evidence-index.json` 核对 9 项原始证据。

#### 标准 0x2802 已越过蓝牙核 IPC 读取边界

复用方式 1 标准固定组第二轮的已退休记录。用 HSLink 分别短暂停核读取一次 APP→BCPU 和 BCPU→APP 的通道 1，每次核对 ACPU／BT 代码信息和同一 392 B HCI 记录，读取前后主核均运行。两个 3072 B 邮箱的头部均经前后比对保持一致。此次只读方格板，未重发 HCI、写 Flash 或复位，也未操作 23121309／E310。

实际 ACPU ELF `5e27d4e6…` 的传输函数槽回读为 `0x700d5f18`。该函数把 HCI 交给目的核 0、通道 1、消息 77、优先级 1 的原厂 IPC。其同步发送在复制入环并通知对端后即可返回。相邻 SDK 的 `ipc_ring.c` 说明写方发布 write，读方在取出消息后推进 read，之后才调用消息处理函数。实板核对两个方向的邮箱地址为 `0x87000200`、`0x87001000`，与固定 bmic BT 镜像 `79ff4ed4…` 内 `0x7d6c`、`0x7d3c` 的映射一致。完整静态摘录及哈希在本轮证据目录。

| 边界 | 本次读回 |
|---|---|
| APP→BCPU | 在环偏移 1194 找到唯一一条完整匹配的 IPC 记录。40 B HCI 与 Host 实际下交记录逐字节相同。它结束于 1238，后续一条 8 B HCI 抵达空环的 read=write=1250。两条相接记录及读方游标证明这一命令已越过 IPC 取出边界。 |
| BCPU→APP | 在读指针之前的 104 条连续可解析 IPC 记录中找到 71 条 `0xa2` 星闪事件，其中无 `0x2802` 命令状态或完成。该环为事后有限残留，无法证明覆盖了运行期的每一次写入。 |
| Host | 原 392 B 快照逐字节匹配，`0x2802` 的 DLI 入站计数仍为 0。一次 `0x0102` 超时和合成结果 `0d 00 02 28 00 00`。 |

首个未知点是蓝牙核的 IPC 消息回调是否命中，其后依次是 HCI 接收、解包和命令分派。显式组动作表仍缺 `0x12802`，缺少真实执行轨迹以确定具体断点。原厂 `0x2811` 的真实组 8、成员 `0x00a2` 和删除完成继续作为独立对照。当前发行件还缺标准组 Controller 成功回执、Host 成员登记和删除回读。匹配发行件给出这三项结果后，才进入正式 OPEN 和双向 PCM。已有运行期追踪限制继续保留。

本轮新增只读取证 2 次，新增无线轮次 0，PCM 源 0 秒，正式回调和 IQ 均为 0。主机工具测试 106 项通过。原始记录、采集入口及反汇编在 `artifacts/ws63-audio/hi3372-hci-mailbox-20261206/`，`correlation.json` SHA-256 `fefc7936184663b672922b8e1c56dbaf8acf5b4f6667a89bf3f7e0edb6a5d164`。[只读重放命令](../../tools/ws63_audio/hi3372_peer/README.md)

#### IPC 77 到组动作的指令核对和活动 AP2 实板探测

固定 bmic BT 镜像 `79ff4ed4…` 在 `0x42048..0x42054` 将 IPC 消息 77 注册到 `0x42948`。回调复制 HCI 消息后在 `0x42984..0x42994` 向 `BtcChannel` 入队。工作侧 `0x4bd72` 取出报文，经 `0x4bb3a` 选择原始类型字节为 `0xa1` 的传输项，再到 `0x4e37c` 处理 SLE HCI opcode。组描述项的 owner 均为 `0x79`，选组入口为 `0x52228`。在 `0x4e2d2` 调用该 opcode 的解包器。返回 0 时，`0x4e2d6` 的 `bseti a2,s3,16` 将 opcode 转为 FSM 消息号，`0x4e2e8` 跳转至 ROM `fsm_send_msg`。这些指令给出了到 ROM 的条件路径。前述 IPC 游标证明命令已被取出，仍缺逐指令运行取证。

| 入口 | 解包入口和内部消息 | 独立实板结果 |
|---|---|---|
| 自动 `0x2801`，方式 0 | `0x4d33e`、`0x12801`，初始组动作存在。 | 实际完成 `01 28 01 0f 08 01 00 00`，拒绝与固定镜像的方式字段检查一致。 |
| 标准固定 `0x2802`，方式 1 | `0x4d496`、`0x12802`，已核查的四张组动作表及组回调表均无对应项。 | 此前两轮实际下交 35 B，无匹配 Controller 完成。Host `0x0102`，无成员句柄登记及标准组清退证据。 |
| 原厂固定 `0x2811`，方式 1 | `0x4d5d6`、`0x12811`，初始组动作存在。 | 原始完成 `11 28 01 00 08 01 a2 00`，Host 登记组 8、成员 `0x00a2`。删除完成 `04 28 01 00 08` 和 Host 条目消失均确认。 |

2026-12-06 新做一轮方格 G／23121309 T。两板现装代码和历史回读匹配，各正常复位一次，写 Flash 0 B。309 UART 观察 30.027 s。方格从正常启动后采样 AP2 共 24 次，全部返回 `DMSTATUS=0x000c0c82`、已鉴权且运行。主核在采样前后也确认运行。旧的退场 AP2 读零只覆盖当时探测。此次采样读取调试状态，未记录 BCPU PC 或命令分派。

本轮 309 在父连接阶段 14 超时。方格有同地址的连接和服务发现记录，但应用未进入 CONFIGURE，原始 Controller 快照全零，方式 1 `0x2802` 实发次数为 0。扫描到 `026300000002` 的标准 28 B 广播及其名称扫描响应，还收到同一地址仅含名称的广播。T301 的独立历史 UART 也记录相同的本机地址。现有记录支持同址干扰假设，未能唯一确认此次实际连接对象。此轮源运行 0 秒、正式 PCM 回调 0、E310 IQ 0。启动期间采样可用为下一次 BCPU 定点观测提供了入口。下次对照应先确保能唯一识别 309，并在正常组命令下交后核对 BCPU 解包返回和 ROM 组动作选择。标准组、真实成员登记与清退全部取得后才进入 OPEN。

主机工具 107 项通过。新一轮的 65 项证据哈希、两板实测、原始 392 B 记录及反汇编见 `artifacts/ws63-audio/hi3372-mode1-dispatch-20261206/`。入口 `controller-route.json` 的 SHA-256 为 `6356509ce51e653b602be68e169557322a59a0b92880f8a27100cac48219b085`，实板判读见 `independent.json`。旧组对照的 46 项哈希中，两条工具旧版本从 `090ef4364` 恢复核验，原件保留。此轮没有构建新 SDK 固件。

#### 同址隔离候选

方格 G 的固定组候选和 309 T 的已知对端控制候选均改用地址 `026300000309` 来识别 309。该地址用于实验，配对和 SSAP 仍用原厂流程。方格未签名应用相对原 `fa6622b8…` 版本只有两字节不同，RAM 观测符号位置相同。309 以原 `351035c6…` 的构建参数增加独立地址选项，使用当前源码构建。方格签名 SHA-256 为 `b4b28896cb6c1129f2d7259ab7179b1bb9aba137110355a66a558fdc6697ae95`，309 签名为 `b3d603436c13f819d9ca6c7275a1b861122f5ae3e2f897ae286d3099581cfba2`。原生组方式和 PCM 回归配置相同。

两套 SDK 均构建和签名成功。默认与隔离地址的方格连接 C 夹具均通过，另有 107 项方格工具测试、13 项 309 耦合器工具测试通过。方格可复用 `[0x2d000,0x14b000)` 的前任完整窗口和尾部，309 可复用 `[0x230000,0x3b9000)` 应用窗口。烧录以固定映像、范围和完整读回为准。计划固定一轮方格 G／309 T 方式 1 控制观察。原始候选清单与复现入口在 `artifacts/ws63-audio/hi3372-mode1-address-isolated-20261206/`。本小节仅记录构建和冻结，硬件组配置需要另验。

#### 隔离地址必须进入原厂广播参数

上述两块板均装机并完成读回后执行一轮 30.017 s 控制观察。方格 P2 导出的应用窗口 SHA-256 为 `0cdc94e36f6e114409fc419b4656d57a637dfd7ead468ab04e1c69d573b27c7e`。方格扫描回调收到 38 份报告，其中广播仍使用 `026300000002`，目标 `026300000309` 的匹配计数为零。309 原厂 UART 中的广播配置地址仍以 `00:02` 结束，随后父连接阶段 14 超时。没有发出 `0x2802`。该轮独立判读保留 FAIL，源运行 0 秒，正式 PCM 回调和 E310 IQ 均为 0。

隔离选项此前只改了应用配置的本机地址。实际标准广播通过 `ws63_device_discovery_begin_server()` 进入 `discovery_begin_owned()`，该适配器仍将旧地址放进 `sle_set_announce_param().own_addr`，退休日志也使用旧值。现由应用把同一个公有地址交给本机注册和广播，适配器保存值并用它设置原厂广播参数、报告实际地址。扫描、连接、组参数及 PCM 设置沿用原配置。

7 项相关 ASan／UBSan C 测试通过，夹具直接检查传入原厂广播 API 的地址。107 项方格工具测试和 13 项耦合器工具测试通过。WS63 SDK 构建成功，签名 SHA-256 为 `d2b92bab3130614bf4ef0fca2c5d7cb9018b6027a33160fadbcb62d934130ee8`，应用包为 `6a3f620c068e9e5a38ee17c7b99fa7270623b86ae19716aca2573595c8f10c36`，写入范围仍为 `[0x230000,0x3b9000)`。方格沿用已读回版本。失败原件与测试日志分别位于 `artifacts/ws63-audio/hi3372-mode1-address-isolated-20261206/` 和 `artifacts/ws63-audio/hi3372-mode1-broadcast-address-20261206/`，新候选的 SDK 复现命令位于 `artifacts/ws63-audio/build-fangge-broadcast-address-verified-309-20261206/driver-command.json`。本小节的软件和构建结果不作为标准组验收。

#### 方式 1 正常复测与蓝牙核实际执行

使用 `af33ba1e8` 的广播地址修复。309 应用区 1,609,728 B 的 AP1 回读逐字节匹配，含末尾擦除填充，SHA-256 为 `e22f1a7f8f67699e4dba320d663cfc86391b5804c9163a3572d257e1b80e1fcd`。正常对照执行 1 轮，窗口实测 30.028 s。309 广播日志与方格扫描均为 `026300000309`，两端确认 AP1/AP2 的 CONFIGURE 应答 `01 01 01 00`、`01 01 02 00`。整体控制清退仍未通过。

方格正常下交一次资源配置方式 1 的 `A1 02 28 23 00` 帧，命令体 35 B，DLI 全包 40 B。对本轮已退休的双向 IPC 通道 1 各读一次，独立判读在正向环偏移 1194 匹配唯一同包，读方游标已越过该包到 1250。反向 103 条可解析残留含 70 条 SLE 事件，无匹配状态或完成。Host 匹配入站数为 0，以 `0x0102` 超时退休命令，合成结果 `0d 00 02 28 00 00`。Host 的组 8 保持预留，成员句柄未填写，未下交删除请求。完整标准命令本轮读回的 QEMU 解包返回 0，截短一字节返回 1。原厂方式 1 `0x2811` 的独立实板档案重新判读通过，组 8 成员 `0x00a2`，`0x2804` 删除完成且 Host 组条目消失。

再用同一对已读回镜像做 1 轮独立诊断，窗口实测 30.007 s，写 Flash 0 B。正常启动 AP2 可用后仅使用空闲的硬件执行触发器，未改写代码或数据路径。按顺序实际命中以下三处。

| 蓝牙核 PC | 寄存器取证 |
|---|---|
| `0x4d496` | 返回地址 `0x4e2d4`，命令体长度 `0x23`。 |
| `0x4e2d4` | 解包返回值 0。 |
| `0x4e2e8` | 向 ROM `fsm_send_msg` 尾跳前，消息号已经是 `0x12802`。 |

探针恢复了硬件触发器和调试控制后确认蓝牙核运行。主核退休快照也恢复运行。本轮退场 HCI 记录与正常对照逐字节相同，SHA-256 `ac717478c4977f5d244b3e15cf77b7f0342008c5689986373d44c5df94f3d76d`。硬件暂停可改变运行时序，诊断轮单独记录。正常对照已经复现了超时。该轮将尚未观察的运行边界移至 ROM `0x90010` 内部消息分派。显式组动作表无 `0x12802`，ROM 查表、缺省分派或完成生成还需取证。

正常轮和定点诊断各自的源运行 0 秒、正式 PCM 回调 0、E310 IQ 0。标准组配置、真实 Host 成员和组清退三项仍未满足，OPEN 及双向 PCM 保持待验证。正常轮 `independent.json` SHA-256 为 `3d029c65099f01ae88e636b3f56bfda4cb49518ca7b6ba6546ba6576d2ca557f`，跨核关联 `mailbox-correlation.json` 为 `7027f5a1ac0938450b900038f5de7e2d19ac8a5c3775bb8ffef5a6aa6260f476`，定点日志 `observed-3372/normal-restart.log` 为 `a173023af3d198d1fc9bf3a60c7c8fe1a548950cbc7da51d5d81f7207b5fd66a`。

```sh
export PYTHONPATH=tools/ws63_audio
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio/hi3372-mode1-broadcast-address-20261206
b=artifacts/ws63-audio/hi3372-mode1-bcpu-execution-20261206
python3 "$p/compare_native_parent.py" "$a"
python3 "$p/hci_mailbox_evidence.py" "$a/fangge-retired" "$a/fangge-reply" "$a/observed-3372/native-controller.bin"
python3 "$p/compare_native_parent.py" "$b"
rg 'BCPU_TRACE' "$b/observed-3372/normal-restart.log"
```

#### ROM 消费与默认动作查找

继续使用签名 BT `79ff4ed4…`，板子和应用镜像身份与正常轮一致。两次方格单板启动只读提取 ROM 小段，均确认蓝牙核恢复运行及主核仍运行。退场状态下的 AP2 首次返回零，原件保留。ROM 原始指令确认 `0x90054..0x90084` 将消息号和目的地写入对象头，调用 `0x90f94 list_insert_back` 后在 `0x9007c` 恢复中断。消费侧 `0x9056a` 调用预处理。预处理返回 3 才进入状态查表；`0x905c8` 普通动作查找返回空时，`0x905cc` 从组上下文取得默认动作。

| 独立硬件诊断 | 实际结果 |
|---|---|
| `hi3372-mode1-rom-handoff-20261206` | 取得解包入口。快速重停早于探针的 running 采样，该轮没有有效的 ROM 分派判读。 |
| `hi3372-mode1-rom-return-20261206` | 通用 ROM 入口命中另一条消息 `0x0004008a`。保留记录，未归到 `0x12802`。 |
| `hi3372-mode1-rom-correlated-20261206` | 从匹配的 `0x4e2e8` 尾跳单步实到 ROM `0x90010`，实参消息 `0x12802`、目的地 `0x00790036`。这轮未取得匹配的 `0x9001c` 返回。 |
| `hi3372-mode1-rom-queued-20261206` | 同一对象 `0x00019ebc` 在 `0x9007c` 已完成入队，在 `0x90572` 预处理得到 3，在 `0x905c8` 普通动作指针为 0，在 `0x905ce` 选中默认动作 `0x00051ac4`。排除了另一条对象的断点。 |
| `hi3372-mode1-fallback-miss-20261206` | 同一对象 `0x00019dd4` 在 `0x9007c` 入队，随后到达 `0x51aba` 查找失败出口。实读消息号 `0x12802`、剩余动作数 0、游标 `0x9e10`；此游标与 `0x9dec` 开始的四项动作逐一比较耗尽相符。 |

实板将故障定位到了当前 Controller 的组动作分派。已成功解包的标准命令进入队列，主状态动作未匹配，默认动作也遍历结束且无匹配。该出口直接返回；唯一调用动作的指令在匹配分支 `0x51abc..0x51ac0`。控制轮和最新硬件诊断均保存原始 HCI，无匹配的 Controller 完成，Host 以 `0x0102` 超时。已核对的原厂 Host 也只在对应入口消费 `0x2801`／`0x2811`。后续验收需要获得或实现能真正执行 `0x2802` 的匹配 Controller 组动作及对应 Host 登记，再证明原始成功完成、真实成员登记和 `0x2804` 清退。独立 `0x2811` 对照继续有效。

队列和默认动作两轮各观察 30.012 s 和 30.021 s。后者记录 `observed-3372/normal-restart.log` 的 SHA-256 为 `18254b1dc7d897686994f376464b4f701517fc40494e7ecb0580bb26b4225331`，退休 HCI 仍与正常控制轮逐字节一致。每轮保留 `plan.json`、`trace.tcl`、原始 `normal-restart.log`、`native-controller.bin` 和离线判读，均在上述 `artifacts/ws63-audio/` 子目录。诊断期间 PCM 源运行 0 秒、正式回调 0、E310 IQ 0。诊断样本用于控制流取证，正式控制结果以无硬件断点的复测为准。

```sh
export PYTHONPATH=tools/ws63_audio
p=tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-mode1-fallback-miss-20261206
python3 "$p/compare_native_parent.py" "$d"
rg 'BCPU_TRACE' "$d/observed-3372/normal-restart.log"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 同一 309 地址的方式 1 原厂对照

`b4129be0e` 上构建 `vendor-fixed-address-isolated-309`，部署和证据判读在 `809659d8` 固定。方格为 G，接 E310 的 23121309 为 T。沿用标准失败轮实际广播 `026300000309`，并重新整段读回 309 应用 `[0x230000,0x3b9000)`。读回 SHA-256 为 `e22f1a7f8f67699e4dba320d663cfc86391b5804c9163a3572d257e1b80e1fcd`，与标准轮一致。方格 SDK 候选签名为 `33b3971a47d6a27da318b56fe980b30fd7b329293079c2ec2ee06b501ecbe294`，ELF 为 `de3ef578541baf514f0980561da519f538d6b7ed5f9543bd05a12477c2a5e504`。方格 P2 安装及前任恢复包只覆盖 `[0x2d000,0x14b000)`，保留前任的 6656 B 尾部。计划为一次正常控制观察，PCM 源与 E310 IQ 均为零。

标准轮原始邮箱和 AP2 诊断已将命令关联到同一对象。消息 77 取出后，`0x4d496` 的 35 B 解包成功，`0x4e2e8` 投递 `0x12802` 到组 FSM。普通动作指针在 `0x905c8` 为零，默认动作 `0x51ac4` 遍历到 `0x51aba` 无匹配并直接返回。退场快照中的原始匹配完成数为零，`0d 00 02 28 00 00` 来自 Host 的 `0x0102` 超时。bmic、standard、XTS 三份本机签名 Controller 都登记了解包描述项，但均缺对应 `0x12802` 状态及默认动作。它们配套的 Host 组完成分派也缺 `0x2802` 登记。标准门槛需要真实组动作、匹配 Host 登记和同一组的 `0x2804` 清退；跨端标准 OPEN 还需要验证独立的 `0x2803` 和 `0x0022` 路径。

主机验证包括 108 项 Python 测试、两个固定组变体各 10 个 ASan／UBSan 场景及三套固定 SDK Controller／Host 的离线核查。C 夹具提供原厂回调及传输入口。SDK 候选另行构建、签名，位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261206/vendor-fixed-address-isolated-309/`。用下列只读命令复核两条原始实验记录。

```sh
export PYTHONPATH=tools/ws63_audio
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
python3 "$p/compare_native_parent.py" "$a/hi3372-mode1-broadcast-address-20261206"
python3 "$p/compare_native_parent.py" "$a/hi3372-mode1-vendor-control-20261206"
python3 "$p/audit_controller_open.py" --include-xts --host-group-completion
python3 tools/ws63_audio/verify_evidence.py index "$a/hi3372-mode1-vendor-control-20261206/evidence-index.json"
```

本次新增一轮实板对照，观察 30.024 秒。P2 写后整区读回为 `8255b8e0b1d1626d96ed9ea4f650a9d8d3e39cc0cc398b1feb05cecde4e54ade`，两个观察入口均正常结束。两条 CONFIGURE 和受保护的 80 tick 父连接有双方证据。原厂实际下交一次 `0x2811`，36 B 命令体的偏移 1 为额外 `00`，剔除此字节后的其余 35 B 与标准轮一致，两个方式字段均为 1。原始配置完成 `11 28 01 00 08 01 a2 00` 与 Host 组节点回读一致，集合号为 8，成员句柄为 `0x00a2`。删除 `0x2804` 的原始完成为 `04 28 01 00 08`，Host 记录一条删除且实读节点消失。309 的 TM 和 HCI 各 33/33 退休，HCI 待处理为零。方格读取后主核恢复运行，保留已验证的对照应用。

原厂对照复核退出 0，标准门槛仍为 false。标准历史轮复核退出 1，原有失败和断点记录均保留。本轮没有再次发送缺动作的标准命令。两端未发起标准 OPEN，PCM 源 0 秒、正式 PCM 回调 0、E310 IQ 0。完整原始记录、`independent.json`、`fixed-group-comparison.json`、`plan.json` 和复现脚本位于 `artifacts/ws63-audio/hi3372-mode1-vendor-control-20261206/`。证据清单 122/122 校验通过，另有 1951 项上层工具测试通过。解除阻塞需要一个带标准组处理及对应 Host 完成更新的 Hi3372 发行件，或具备相同真实功能的 Controller／Host 源码实现。实板仍须依次验证标准配置、成员登记、清退，再进入 OPEN 和双向正式回调。

#### 方式 1 原厂组动作的 AP2 正向取证

从 `286b6340b` 接续，保留方格 `33b3971a…`、BT `79ff4ed4…` 和接 E310 的 309 `d2b92bab…` 装机组合，固定一轮方格 G／309 T。309 应用 `[0x230000,0x3b9000)` 首次只读在尾段中断。已读 1,462,272 B 全部匹配冻结镜像，探针退出后 CPU 仍运行。另起一次 AP1 只读连接，带 4 KiB 重叠读完尾段，重叠与整区均逐字节一致，整区 SHA-256 `e22f1a7f8f67699e4dba320d663cfc86391b5804c9163a3572d257e1b80e1fcd`。归档首次失败和续读两份原始记录。未写 Flash，仅复位启动既定一轮。309 实际观察 30.017 秒，两项 CONFIGURE 成功，源运行 0 秒，正式 PCM 回调和 E310 IQ 均为 0。

| 方式 1 硬件入口 | 实际经过的组分派 | HCI、Host 及清退证据 |
|---|---|---|
| 标准 `0x2802`，既有无断点对照和 AP2 取证 | IPC 77 已消费，解包成功，`0x12802` 入队。普通动作返回空，默认表走到 `0x51aba` 无匹配。 | 无 Controller 完成，Host 超时 `0x0102`。标准成员和清退均未确认。 |
| 原厂 `0x2811`，本轮 AP2 诊断 | 36 B 解包入口 `0x4d5d6`。`0x12811` 与对象 `0x19dac` 在 `0x9007c` 入队，预处理返回 3，`0x905c8` 对该对象返回 `0x52be0`。 | 原始完成 `11 28 01 00 08 01 a2 00`。应用完成标记未置位，未发 `0x2804`，诊断原判 FAIL。 |
| 原厂 `0x2811`，既有无断点对照 | 同一 BT、309 和地址，去掉原厂命令体偏移 1 的 `00` 后，其他 35 B 与标准轮一致。 | 原始完成相同，Host 核对组 8 与成员 `0x00a2`。`0x2804` 完成 `04 28 01 00 08`，Host 条目消失。 |

正向诊断也停在了 `0x52be0`。探针在函数入口沿用了队列阶段的 `s0` 身份检查，错误地把该命中标为 `unrelated_dispatch`，随后等待超时。已保存的 ROM 指令证明 `0x905d0` 将消息对象移入 `a0`，`0x905d2` 恢复调用者的 `s0`，随后 `0x905d4` 跳转至已选动作。直接证据包括同对象的动作选择和目标 PC，入口 `a0` 未采到。触发器和调试状态已恢复，主核和蓝牙核恢复运行。诊断轮无原厂应用清退证据，不能据原始成功完成认定资源已释放。应用等待配置完成的期限为 500 ms，断点可能影响该期限，未采到回调相对期限的时刻。未强制清零或自动追加无线轮次。生命周期以独立无断点记录为准。

`927fef2ed` 在离线判读器增加 `--require-standard-fixed-group`。历史无断点原厂轮默认退出 0，开启标准检查后退出 1。标准失败轮默认及严格模式均退出 1。两种模式保留原 JSON。109 项方格主机工具、1956 项上层工具及 82 项证据哈希通过。本轮未重建 SDK。正向诊断及判读位于 `artifacts/ws63-audio/hi3372-mode1-vendor-ap2-20261206/`，`dispatch-independent.json` SHA-256 `49d03c8c45ddc18350fe5d7eb5856001159ed799784b4debceaeeb9b43c38557`。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-mode1-vendor-ap2-20261206
python3 "$d/dispatch-review.py" | cmp - "$d/dispatch-independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

本机 bmic、standard、XTS 三套匹配的 Host／BT 已复核。`opensparklink-dongle` 中所附 bmic BT 和 Host 与现有版本哈希相同。SDK 的 `btc.cmake` 引用的 `libbgtp.a`／`libbgtp_rom.a` 未包含在这些 Hi3372 树，只有已核实的签名 BT 镜像及 Host 库可用。解除标准组阻塞需要能执行 `0x12802` 并生成真实 `0x2802` 完成的匹配 Controller，以及能登记真实成员的 Host。先做组配置、成员登记和同组 `0x2804` 清退，再验证单独的标准成员建立和 OPEN。双向正式 PCM、空口及第三方互通仍待执行。

#### 方式 1 原厂组动作的入口参数

从 `091c1b710` 接续，沿用方格 `33b3971a…`、蓝牙核 `79ff4ed4…` 和接 E310 的 23121309 `d2b92bab…`。保留方格 G／309 T、地址 `026300000309` 及两条双向 CONFIGURE，按诊断轮各复位一次，写 Flash 0 B。309 应用区 `[0x230000,0x3b9000)` 共 1,609,728 B，整段回读 SHA-256 `e22f1a7f8f67699e4dba320d663cfc86391b5804c9163a3572d257e1b80e1fcd`。

通用 `0x4e2e8` 入口触发轮观察 30.004 s。8 次触发均为其他启动 HCI 消息，已按计划停止取证并恢复 AP2，本轮没有关联组动作入口。正式 Host 原始快照仍核实两次 CONFIGURE、方式 1 的 `0x2811` 完成 `11 28 01 00 08 01 a2 00`、原厂 Host 登记组 8／成员 `0x00a2`，以及 `0x2804` 完成 `04 28 01 00 08` 后 Host 节点消失。正常组命令和资源清退通过，通用触发器取证缺失。两项结果各自保存。

另固定一轮，观察 30.015 s，使用原厂 `0x2811` 的专用解包器触发。`0x4d5d6` 实读 36 B 和返回地址 `0x4e2d4`。`0x4e2e8` 实读消息 `0x12811`、目的地 `0x00790036`、载荷指针 `0x19dc4`。由原厂队列封装减去 24 B 得到对象 `0x19dac`。在 `0x52be0` 实读 `a0=0x19dac`，确认同一对象实际进入组动作。此前在此入口读 `s0` 的误判仍保留。调试器核对并恢复硬件触发器和调试模块，蓝牙核恢复运行。随后 AP2 的 24 个状态样本中 5 个读到运行，19 个读零并保留原错误。主核退场读取完成并恢复，原始 HCI 及清退证明控制流程已实际执行。

专用触发轮同样收到 `11 28 01 00 08 01 a2 00`，Host 正式组配置回调、组 8 和成员 `0x00a2` 一致。收到 `04 28 01 00 08` 后，实读确认该 Host 节点消失。两端已完成请求与父连接清退，工具默认判据退出 0，标准门槛退出 1。两轮均为已知原厂命令的控制验证，PCM 源 0 秒，正式 PCM 回调和 E310 IQ 均为 0。

标准方式 1 的运行证据仍为 IPC 77 消费、35 B 解包成功、目的地 `0x00790036` 的 `0x12802` 入队、主表动作空以及同一个对象的缺省查表在 `0x51aba` 耗尽后直接返回。这是蓝牙核漏回完成的首个已证实断点。标准原始 Controller 完成缺失与后续 Host `0x0102` 超时分开记录，Host 预留也缺少清退证明。旧标准轮按严格门槛回放为失败。原厂轮默认通过，按标准门槛仍失败。正式 OPEN 和双向 PCM 保持待执行。

两轮原始数据位于 `artifacts/ws63-audio/hi3372-mode1-vendor-action-entry-20261206/` 和 `hi3372-mode1-vendor-action-unpack-20261206/`。各轮的 `plan.json`、`trace.tcl` 和 `frozen-runner.sh` 保存现场入口，运行硬件入口会复位两板。只读复核如下。109 项方格工具测试通过，两个新索引分别校验 63 项和 58 项。专用触发轮 `action-entry.json` SHA-256 `62a86fd0f736637cc76978717369f6b5e371fb66bba79dee606fbae44f780337`。未重建固件。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-mode1-vendor-action-unpack-20261206
python3 "$d/review-action-entry.py" | cmp - "$d/action-entry.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

标准组闭环需要方格适用的 Controller 能执行组 `0x12802` 并回送标准 `0x2802` 完成，配套 Host 能据此登记同组成员并验证 `0x2804` 清退。现有三个本机签名包已分别核查，海思公开开发资源页也未找到可用于该板的替代 Controller／Host 包。[海思开发资源](https://developers.hisilicon.com/cn/devcenter/resources)

#### 方式 1 原厂对照的双向跨核回执

基于 `c176e8490`，沿用方格 G `33b3971a…`、蓝牙核 `79ff4ed4…` 和接 E310 的 23121309 T `d2b92bab…`。309 应用区 1,609,728 B 实读 SHA-256 为 `e22f1a7f8f67699e4dba320d663cfc86391b5804c9163a3572d257e1b80e1fcd`，与冻结镜像及擦除填充逐字节一致。两板各正常复位启动一次，观察 30.012 秒，控制过程无断点。写 Flash 0 B，PCM 源 0 秒，正式回调、IQ 及 RF 解码包均为零。

退场读取的两条通道 1 环头各自前后稳定，两环均空。该方格 ELF 映射和实际传输槽都指向 `btsdk_tl_send_data_test=0x700d5e80`。正向读游标为 1261，反向为 154。顺序匹配如下，偏移均从各自的环数据区起算。

| 操作 | APP→BCPU 已退休请求偏移 | BCPU→APP 已退休回执偏移 | 与两份 Host 记录逐字节一致的 Command Complete |
|---|---:|---:|---|
| 方式 1 原厂固定组 `0x2811` | 1194 | 81 | `11 28 01 00 08 01 a2 00` |
| 同组删除 `0x2804` | 1239 | 102 | `04 28 01 00 08` |

两条 CONFIGURE 成功。独立生命周期判读确认组 8、成员 `0x00a2`、原厂 Host 配置回调和删除后的节点消失。命令和回执在两条环的可追溯后缀内均唯一，组配置在删除之前。后缀只覆盖有限残留。与标准命令使用的 35 B 体对照，原厂体只额外携带偏移 1 的 `00`。标准既有 AP2 轨迹在 `0x51aba` 查表失败退出，反向环无匹配事件，Host 仅见 `0x0102` 超时。没有再发送同一缺动作的标准命令。原厂常规判读退出 0，两种命令的严格标准门槛均退出 1。

最初退场读取在 Jim Tcl 复制身份文件时失败，已保存原脚本和报错。使用预置身份文件的脚本再次读取同一轮退休状态，11 份应用记录逐字节一致。第二次读取同时保存两环，之后确认主核恢复运行。恢复未复位、未复跑无线。110 项方格工具及 1959 项上层工具测试通过，原标准邮箱判读逐字节重放一致。本轮未重建 SDK。`vendor-mailbox.json` SHA-256 为 `be2369a21c2ec362499a0281b91bb872ab29d72fb6bc912442dab9b490bd322a`。原始数据、复验入口和清单在 `artifacts/ws63-audio/hi3372-mode1-vendor-mailbox-20261206/`。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-mode1-vendor-mailbox-20261206
f="$d/retired-recovery"
python3 tools/ws63_audio/hi3372_peer/hci_mailbox_evidence.py --vendor-fixed \
  "$f" "$f" "$f/native-controller.bin" | cmp - "$d/vendor-mailbox.json"
python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$d/replayed"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

公开产品页只列出了产品简介下载。本机已有发行件仍缺实际标准组动作及对应成员登记。取得适配该板的 Controller／Host 后，按 `0x2802` 原始成功完成、真实 Host 成员、`0x2804` 清退的顺序验收，再进入 OPEN 和双向 PCM。[Hi3372V100 产品资料](https://www.hisilicon.com/cn/products/connectivity/smartphone-wearable/nearlink-audio/hi3372v100)

#### 方式 1 正常对照复测与原始字节比对

从 `e57b3168b` 接续。方格 G 沿用 `33b3971a…` 和 BT `79ff4ed4…`，接 E310 的 23121309 T 沿用 `d2b92bab…`。309 应用 `[0x230000,0x3b9000)` 整区回读 1,609,728 B，SHA-256 为 `e22f1a7f8f67699e4dba320d663cfc86391b5804c9163a3572d257e1b80e1fcd`。两端各正常启动一次，实测控制窗口 30.005 秒，Flash 写入 0 B。两条 CONFIGURE 均成功。正常控制无断点，退场一次读取双向通道 1，方格主核恢复运行，两端观测程序均退出 0。

原厂 `0x2811` 和同组 `0x2804` 分别在正向环偏移 1194、1239 唯一匹配，反向原始回执偏移分别为 1227、1248。两环均空，读游标为 1261、1300。配置完成 `11 28 01 00 08 01 a2 00`，Host 实际登记组 8 与成员 `0x00a2`。清退完成 `04 28 01 00 08`，Host 组节点随后消失。两条原始回执与本轮的 Host 入站及退休记录逐字节一致。与历史标准轮读取到的 BT 代码信息一致，原厂命令体去掉偏移 1 的额外 `00` 后与标准 35 B 命令体一致。环偏移仅用于本轮关联。

标准方式 1 沿用独立实板失败和 AP2 指令记录。消息 77 被消费，`0x4d496` 成功解包，`0x12802` 实际入队。`0x905c8` 普通动作为空，同消息对象在默认表 `0x51aba` 查找耗尽后返回。反向环有限残留中没有匹配的 Controller 回执，Host DLI 也未见入站，六字节 `0d 00 02 28 00 00` 属于 `0x0102` 超时。标准组完成、真实成员登记和同组清退仍缺。当前 SDK 的 Host 也缺 `0x2802` 完成分派，须与 Controller 缺动作一起解决。待取得适用于该板的匹配发行件，再验证三项标准组门槛。本轮标准命令新增实发 0 次，OPEN、PCM 源和正式回调、IQ 及 RF 解码包均为零。

111 项方格工具测试和 1960 项上层工具测试通过，历史标准和原厂单轮邮箱 JSON 重放逐字节一致。上层工具首次运行缺参考模型的导入路径，补齐后全量复跑。此轮复用装机固件，SDK 未重建。目录 `artifacts/ws63-audio/hi3372-mode1-live-compare-20261206/` 保存冻结计划、原始读回和两端退出结果。`comparison.json` SHA-256 为 `663a26fa248f05e6cf005e8fa723a019a84f5b6ceb9217cfb75f8a88540de457`。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio/hi3372-mode1-broadcast-address-20261206
d=artifacts/ws63-audio/hi3372-mode1-live-compare-20261206
b="$d/observed-3372"
python3 "$p/hci_mailbox_evidence.py" --vendor-fixed "$b" "$b" "$b/native-controller.bin" \
  --against-standard "$a/fangge-retired" "$a/fangge-reply" "$a/observed-3372/native-controller.bin" \
  | cmp - "$d/comparison.json"
python3 "$p/compare_native_parent.py" "$d"
python3 "$p/compare_native_parent.py" "$d" --require-standard-fixed-group  # 退出 1
python3 "$p/compare_native_parent.py" "$a" --require-standard-fixed-group  # 退出 1
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 仅适配 Host 的可达边界

**现有 Hi3372 发行件没有已验证的标准 `0x0022` 发起入口。** 可在 Host 侧把原厂 `0x2811` 接到统一的组生命周期，保留 Controller 给出的实际成员句柄。这个适配只改变本地 DLI 调用和完成处理。组分配、成员建立、跨端建链须逐项验收。

| 层次 | 标准路径及现有发行件的表现 | 原厂对照 |
|---|---|---|
| 本地组配置 | `0x2802` 实际经 IPC 消息 77 解包，`0x12802` 入队后在 `0x51aba` 缺省查表耗尽。未收到 Controller 完成。三份配套 Host 的固定组完成入口也未分派 `0x2802`。 | `0x2811` 实收 `11 28 01 00 08 01 a2 00`，Host 登记组 8／成员 `0x00a2`。同组 `0x2804` 实收 `04 28 01 00 08`，组条目消失。 |
| 成员建立 | 使用原厂已配置组和成功标签报告，再发标准 `0x2803` 的独立实板对照只有 Host 错误 `0x0102`，没有 Controller 状态、成员 UP 或清退证明。三份签名镜像已核实的单播组动作表均缺 `0x12803`。 | `0x280f` 的同身份标签完成后，`0x2812` 得到原始成功状态及方格本机成员 UP／DOWN。 |
| 跨端建链 | 309 为 G 的反向轮，原生 `0x0022` 确认一次，方格没有匹配的成员请求，双方未 READY。方格本机 `0x0403` 与该连接的特性交换都显示标准同步单播 G／T 位未置位。 | 方格为 G 的原厂创建使 309 在校验前只记录到 `0x00b2`，入口长 36 B、正文声明 33 B，溢出 0。标准 `0x0022` 需要 56 B 正文，不能由改标签或 opcode 得到。这个记录属于 309 原生接收入口，未采 E310 IQ。 |

OpenHarmony `communication_nearlink_service` 的本机提交 `f0872dfaac33ffa99b80b352f6c05fba2df6414e` 可作为 Host 实现参考。`services/stack/src/dli/interface/dli_opcode.h:280` 中 `0x2801/0x2802` 的符号名与本机 Hi3372 标准命令分析用语不同。`services/stack/src/dli/event/src/dli_event.c:51` 将两者分派给 `DLI_CBK_SET_IOG_PARAM`，独立派发 `0x2803` 成员完成和 `0x2804` 删除。`services/stack/src/cp/bsl/sle/cm/icb/src/cm_icb_mgr.c:218` 的 `CM_IOGSetParamCbk` 验证状态、回执长度、事务组号和成员数边界，再逐项读取 Controller 回执中的小端句柄并入表。Hi3372 适配应使用本机已验证的命令及完成布局，复核同组、真实句柄及代次，再处理失败、旧条目和清退。该参考止于 Host 收到完成之后。对 ACPU 修改回执路由，无法补上当前 BCPU 缺失的组及成员动作，也无法改变 Controller 生成的建链信令。

当前可用的 ACPU 候选目标是 `socmn2/demo_bmic_rx`。实板分区表与该 SDK 目标逐字节匹配。方格附件标注 `HI3372 DVB 底板VB` 和 `HI3372 MODULE VB`，实际 PCB 丝印仍未核验。本机 headset、microphone 及 OpenSparkLink Dongle SDK 中只找到三个独立签名 BT 镜像。两个 `btc.cmake` 声明了 BCPU 构建目标，但依赖发布树中缺失的 `libbgtp.a` 和 `libbgtp_rom.a`。`demo_bmic_rx/build_demo.py` 构建 ACPU 后，直接取现成 `bt_signed.bin` 制包。未找到实现 `0x12802`／`0x12803` 的 Controller 源码或可链接库。Hi3372V100 公开资料给出芯片级 E2.0 能力，公开开发资源未找到适配该板且包含标准组、成员动作的发行件。[Hi3372V100 产品页](https://www.hisilicon.com/cn/products/connectivity/smartphone-wearable/nearlink-audio/hi3372v100) [海思开发资源](https://developers.hisilicon.com/devCenter/index)

实板解除条件是取得匹配板型、启动签名和分区的 Controller／Host 组合，或者取得可为该板构建及部署同等组合的 Controller 源码或配套库。候选应先实读所用角色的能力，并按顺序验收真实 `0x2802` 成功回执、Host 真实成员登记、同组 `0x2804` 清退。随后以 309 原始接收的标准 `0x0022`、双端成员建立及 READY、正常 RELEASE 作为独立建链验收。需要空口结论时用 E310 独立取样。完成这些检查后再开始 320 B／10 ms 双向 PCM 正式回调。已知原厂组对照和现有失败继续各自保留。

本里程碑重放五个既有实板目录，确认原厂组对照退出 0，其余四个标准或跨端用例退出 1。111 项 Hi3372 工具测试通过。新增实板轮次 0、源时长 0 秒、正式回调 0、RF 解码／关联 0。`artifacts/ws63-audio/hi3372-host-controller-boundary-20261206/` 保存复核结果、源码哈希和发行件清单。`controller-host.json` SHA-256 为 `b4e8eb1f096d72d040087be55b0a4696d7730677973f8b08ba7259600fb5636f`。只读复现见 [工具说明的 Controller 路径审计](../../tools/ws63_audio/hi3372_peer/README.md)。

## 同一条鉴权连接配置双向 PCM

309 将原生 SSAP 反向读取到的 106f 交给现有音频会话所有者。只有同代次、AP1 已完整配置且尚无原生通道的状态接受一次绑定。AP2 的媒体身份随后由所有者校验。配置使用与正常 channel admission 共用的 PCM 格式、周期及 QoS 组兼容检查。OPEN 保留真实后端门槛。

方格 `--configure-sink-309` 使用对端能力交集选出的音宿 AP。AP1 方法完成后，确认本机相同代次的标准 106f 读回调，再向同一真实 0605/1017 句柄发 AP2 CONFIGURE。请求包含实际公开的本机媒体实例，使用同一个方法回调表及独立的 84 B AP2 记录。AP1 和 AP2 使用同一个 320B／10ms 配置组。源、宿访问点所引用的能力分组，与本次会话的 QoS 组各有作用域。

| 候选 | 签名应用 SHA-256 | 构建证据 |
|---|---|---|
| 方格 `native-configure-sink-309-r2` | `ff6ec71d95e750569ffcbfa5735e3f41c0ce7ab18ac98bc1963a7824f099f3ac` | `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-configure-sink-309-r2/manifest.json` |
| 309 `build-fangge-configure-sink-309-20261205-r1` | `2af459093efcd0723c9674d0bd8ee6c0dab0cc8f09bb23aa4d1e0cb099499516` | `artifacts/ws63-audio/build-fangge-configure-sink-309-20261205-r1/driver-command.json` |

两端 SDK 构建通过。1741 项 WS63 主机测试通过，方格 AP2 夹具覆盖成功、拒绝、缺少身份读、无关连接回调及断链。硬件计划固定一轮 30 秒控制窗口，源时长及 IQ 样本均为 0，部署与原始记录位于 `artifacts/ws63-audio/hi3372-peer-air-sink-config-20261205-r1/`。方格候选沿用 `[0x2d000,0x149000)`，从同样范围已读回的前任生成安装和恢复包。

2026-12-06，`1892e7991` 冻结候选实板通过这一轮。方格向 309 的 0605/1017 句柄 17 提交两次 CONFIGURE，分别收到 `01 01 01 00`、`01 01 02 00`。AP2 真实音宿属性句柄为 20，使用方格的源媒体实例 29。309 在两次配置之间完成反向 0614/106f，第二个响应发出时 `ap1=7 ap2=7`。TM／HCI 均 33/33 退休且无丢弃、取消、拒绝或待处理，方格正常注销客户端。`compare_duplex_configuration.py` 从原始记录分别确认实际配置与退休。该轮运行 ISO 0 次，源运行 0 秒，正式 PCM 交付及 IQ 样本均为 0。

方格 P2 全区写后读回 SHA-256 `e2d4fea6d1ac3fa40a9cd6ed127b84f9feddb06de011144831d0f0aa5bf29b62`，共 1,163,264 B，末尾保留 1920 B，之后由同一会话正常复位。309 指定应用区独立全读 SHA-256 `f22e77776030726337e870c87cb43f328e2adf31d7d7b0f8ec529c542ac816d8`，共 1,576,960 B。两端使用既有探针，仅 309 和方格参与。

## 反向标准音源身份

完成对 309 的 AP1 CONFIGURE 后，方格候选在同一鉴权连接上保留本机 SSAPS，公开标准 0614 服务及 1063、106f 属性。106f 的本地媒体实例为 29，与应用任务、服务端 ID 及属性句柄分别记录。原厂数据库拥有属性值，使用读、鉴权和加密权限。应用在真实服务启动回调后才接受该服务可用，读回调只观测原厂处理。309 在现有受控 PCM responder 中，复核父连接存活与鉴权、加密状态，串行执行主服务枚举、该范围内属性枚举和一次读取。同一连接代次仅发布一次读取结果，失败保持原错误并随已退休连接清理。

ABI 复核取自已固定的 `demo_bmic_rx/libbth_gle.a`（`b770a1dc…`），原始导出在 `artifacts/ws63-audio/hi3372-native-ssaps-abi-20261205/`。`sle_srv_ssap_server_multi_cb.c.obj` 的注册函数复制 40 字节，用户回调表的服务启动与读位置分别为 12 和 20。`gle_ssap_server.c.obj` 的 `ssaps_fill_item_value` 检查鉴权与加密，`ssaps_read_req_handle` 在控制器 Host 路径构造普通属性响应。FangGe ELF 再核对发布入口及 92 B 记录实际已链接。WS63 公开 SDK 的读回调 handle 字段保留，客户使用当前代次唯一在途请求关联，另由双方证据核对枚举范围、请求句柄和读值。

| 配置 | 签名应用 SHA-256 | 复现证据 |
|---|---|---|
| 方格 `--publish-source-identity` | `08976483c96015e767721db927952f52718aefdd367cfadcffad101eea4fe6e9` | `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-publish-source-309-r2/manifest.json` |
| 309 `--query-peer-source` | `dbc7079f2db3bde476b10010d42b2c8e1457acfbf8395fd34ed9ed7ba6b72690` | `artifacts/ws63-audio/build-fangge-peer-source-309-20261205-r2/driver-command.json` |

两个 SDK 均完成构建。较早的 Hi3372 r1 构建因发布开关的位置未链接入口，签名与旧 CONFIGURE 版相同，保留作为失败证据。r2 的构建检查会拒绝同一问题。干净 Clang 主机配置启用 ASan／UBSan，1741 项测试全通过，另有 77 项工具测试通过。309 主机测试覆盖成功、零值拒绝、超时、跨连接回调忽略和下线退休，回调及 native 队列采用夹具。实板冻结一次 30 秒控制观察，源与 IQ 时长均为 0。反向读取用于准备 AP2，媒体实例尚未接入 AP2 准入，真实 OPEN、ISO 和正式 PCM 留待后续验证。

`de2e39643` 两端实际完成这一轮。WS63 仍成功响应 AP1 CONFIGURE `01 01 01 00`，随后在本地连接 0 上发现 0614 范围 `0x10–0x12`，从属性 `0x12` 读到 `29`。方格本地连接 1 的记录显示一次正常服务启动、一次同句柄读回调和零非法回调。两端由本轮广播、地址、部署身份和连接起止关联。连线正常关闭，309 的 TM 与 HCI 对账均为 32/32。使用 `python3 tools/ws63_audio/hi3372_peer/compare_source_identity.py artifacts/ws63-audio/hi3372-peer-air-source-identity-20261205-r1` 独立读取证据。

方格 P2 通过原厂签名 loader 写前全读、写后全读及同会话正常复位。应用范围 `[0x2d000,0x149000)` 共 1,163,264 B，实际读回 SHA-256 `4946c3f985ffbcbb1042fb0c94f8893fa56f874d8fe26c40b9d3ae49b91201d5`。HSLink 和 OpenOCD 负责 PMU 复位触发。309 应用区 `[0x230000,0x3b1000)` 的 1,576,960 B 独立全读 SHA-256 `2a5804c0fb2c982028519e8c9ba9943f75ecbe641cbe935f7b12a9a829f822c8`。原始回执、UART、RAM 快照和独立结果均留在上述实板目录。

## 309 的本地音源 CONFIGURE 候选

启用 `--query-source-config` 时，309 在单端 MTU 交换及同代次 SSAP、LLCP 绑定之后，用原厂已注册的 0605/1017 方法初始化本地音源。方法入口核查连接归属、Controller 当前父连接、鉴权和加密状态。只有本地 AP1 接受正式 CONFIGURE 和预通道 RELEASE，配置提交仍由原有方法响应所有者处理。AP2 缺少独立验证的远端源实例，OPEN 仍等待真实通道后端。已有只读发现固件可作为对照。

候选目录 `artifacts/ws63-audio/build-fangge-source-config-309-20261205-r1/` 包含复现命令 `driver-command.json` 和最终调用审计。签名应用 SHA-256 `0ba30dd109d757210e4af3f7b2b637085dc722b19c46ede72129618bf870cec1`。五项相关主机测试及 WS63 SDK 构建通过。主机测试对 Controller 活性、鉴权及加密取值使用夹具。沙箱中的 LeakSanitizer 无法执行，因此主机复验保留 ASan 和 UBSan并关闭漏检。该候选的实板 CONFIGURE、ISO 和 PCM 均待执行。

目标端是方格 Hi3372 DK 和经定向耦合器连接 E310 的 WS63（J-Link 23121309）。首个格式为 16 kHz、16 位有符号小端、单声道，每 10 ms 产生 320 B。发现阶段源时长为零。发现、已鉴权连接、0605/0606 服务、兼容 PCM 配置、ISO 数据路径、正式回调和数字消费各自保留证据。

## 开发板与下载口

2026-12-05 用户提供方格电子的规格书及两张多页原理图。下表页码为 PDF 页号。原件及 SHA-256 清单在 `artifacts/ws63-audio/hi3372-peer-profile-20261205/board-docs/`。

| 文件 | 可复核的位置 | 对本次实板的用途 |
|---|---|---|
| `ABUIABA9GAAgnJnb1gYopd301gI.pdf`，Hi3372 DK 规格书 V1.0 | 第 4 页底板与核心板布局，第 7 页表 2，第 9 页 §3.1、§4 | 表 2 和 §3.1 将 P2 指向 CH340、UART_L0 下载调试，将 P1 指向芯片原生 USB。§4 步骤 1 却将枚举 CH340K 的口写作 P1。以信号走线及设备实际响应核对 |
| `ABUIABA9GAAgmpnb1gYooNndowM.pdf`，HI3372 DVB 底板 VB | 第 2 页 UART TYPE C 与 U1 CH340K，第 5 页 CN1、J11、J15 | 模块侧串口信号由 VDD_1V8 电路衔接。接口丝印的 P 编号和原理图连接器位号 J1 分开记录。CN1 从针 1 至 4 依次为 GND、JLINK_CLK、JLINK_DATA、VDD_1V8，仅这四线 |
| `ABUIABA9GAAgm5nb1gYooNHIDg.pdf`，HI3372 MODULE VB | 第 4 页 U1.4 与连接器 | UART_BURN_AT_TXD 对应 S_AGPIO12（球 J6），UART_BURN_AT_RXD 对应 S_AGPIO13（球 K6）。UART_LOG_TXD/RXD 分别走 22/23。JLINK_CLK/DATA 分别走 30/31 |

规格书把 SW1 定义为整机电源开关。图上 CH340K 的 DTR#/RTS# 没有接到芯片复位网。探针 F35E19CFB4F465E2EED7E97A8CEE09F0 的集成串口与独立 USB 转串口分开。用户确认下载口接在独立转串口；同一 Hub 下 `1-2.1.3.4` 是 CH340 系列（1a86:7522）。仅凭 VID/PID 或枚举先后不能确定目标端回应。每次操作以稳定 USB 拓扑选择端口，并保存串口查询或启动握手。用户提供的资料确定了板卡设计；实物 PCB 丝印未单独读取。

本轮已在 `/dev/serial/by-path/pci-0000:c5:00.3-usb-0:2.1.3.4:1.0-port0`（当时为 `/dev/ttyUSB4`）以 115200、8N1 发送 `AT^SLECFG?=addr`，收到 Hi3372 的 `^sleaddr` 与 `OK`。原始应答、哈希和无复位记录见 `hi3372-peer-profile-20261205/uart/`。WS63 309 使用另一物理口 `2.1.4.3`，当时为 `/dev/ttyUSB3`。

SDK 的《Hi3372V100 硬件用户指南》§3.9 表 3-18 将同一对 12/13 脚区分为出厂空片的 UART_H0 下载和应用启动后的 UART_L0 AT，接口电平为 1.8 V。实板 stock AT 命令报告 grant、无活动配对、无远端连接，地址白名单查询为空；这组查询不读取安全栈的完整历史绑定。首轮 AT 复位后未收到 RomBoot 应答，另一次 SWD 芯片软复位后读到 stock BMIC RX 启动消息，仍未收到 RomBoot 应答。见 `hi3372-peer-profile-20261205/{uart/stock-state-r1,rom-receiver/entry-r1,rom-receiver/entry-r2}/`。底板电源图（第 3 页）显示 CH340K 的 VBUS 位于 SW1 的上游。用 SW1 给 Hi3372 冷上电可保留主机侧串口监听。

### P2 上的双线 RomBoot 与单线 Flashboot

方格底板原理图第 2 页显示两条独立信号。CH340 的 TXD 经 D1 接模块的 `UART_BURN_AT_RXD`（GPIO13），模块的 `UART_BURN_AT_TXD`（GPIO12）经 Q1 接 CH340 的 RXD。D1 一侧由 R1 上拉至 1.8 V。这一连线已在原应用上双向收发过 AT。芯片《硬件用户指南》§3.7、表 3-18 记录了同一对脚在空片下载及应用态的不同复用。仅凭分区里已有应用，不能推定芯片当前是否开放 RomBoot UART 窗口。

| 模式 | 本机文档及工具 | 该板已有证据 |
|---|---|---|
| 双线 RomBoot | Hi3372《BurnTool工具使用指南》图 3-1 为 115200、8N1、无流控。配置项 Burn interval 与表 3-1 的 `-burninterval` 指定打断报文间隔，含 2 ms 快速启动选项。原厂 BurnTool 源码 `1e38b51` 中，`code/BurnToolCommon/Global.cpp:124` 明确选中 Hi3372 及 18 B 请求。`WifiBurnDlg::SlotSetBurninterval` 调用 `SetPeriod`，`BurnCtrl::StartConnect` 的定时器采用该周期。 | AT 复位和调试器芯片复位两轮脚本每次请求后等 ACK 最多 15 ms。SW1 冷启动一轮等待 10 ms，窗口 120.03 s，收到原应用启动信息 184 B、有效握手 0 个、loader 发送 0 B。这些是请求后的主机等待时间，日志没有记录每次边沿。 |
| 单线 Flashboot | Hi3372《SDK开发指南》§3.3 要求已有支持单线的 Flashboot，使用支持单线的转接板和接法，BurnTool 版本至少 25.10.1。工具中选 Auto burn 并取消 loader。该版原厂 `WifiBurnCtrl::StartConnectSetting` 为 Flashboot 使用 10 ms 定时，`SendCtrlSub` 的 18 B 请求与双线 RomBoot 不同。 | 既有 `rom-receiver/flashboot-r1` 用现有 P2 双线接法发过 Flashboot 请求。目标仅返回 `62 2e 0d 0a`。同轮 OpenOCD 记录已发复位请求，随后调试释放及状态复核失败。未取得独立物理冷启动或单线回包证据。 |

2026-12-05，方格板关电时先在 P2 上启动双线探测器（`f03bafcc`），用户随后操作 SW1 开电。原接线不变。60 s 为预设超时，收到目标应答后提前结束。自工具就绪至主机接到应答为 6.968572 s。18 B、115200、8N1 理论占线 1.5625 ms。主机共提交 3483 个请求，其中任意相邻两次写入起点的最小间隔为 1.845485 ms，中位数为 1.999995 ms，最大为 3.434359 ms。跳过两个过密的机会，未记录驱动发送队列积压。采集未记录 SW1 或 UART 的物理边沿，因而无法从此次对照单独确定旧试次错过握手的原因。

原始接收 36 B，起始 4 B 为 `62 2e 0d 0a`。偏移 4 和 16 各收到一个完整的 `efbeadde0c00e11e5a009522`。按 BurnTool 的应答结构独立检查，两包的长度均为 12，类型及反码为 E1/1E，结果为 5A、错误码为 00，前 10 B 的 CRC-CCITT 均为 0x2295。尾部 8 B 仅构成下一个应答头，未计入完整包。本次没有原样请求回显，也没有原应用初始化标记。**方格板 P2 双线 RomBoot 进入已在实板确认。** 本轮签名 loader 发送 0 B，Flash 擦写 0 B。后续 loader 接受、应用写入、逐字节读回和 PCM 互通须各自取得回执。单线 Flashboot 仍需独立验证。

来源为同级 `hi3372/ReleaseDoc` 的上述三份海思文档与 `fbb_burntool`。原始脚本、串口及早期失败轮次均保留在 `artifacts/ws63-audio/hi3372-peer-profile-20261205/rom-receiver/`。本轮 `dual-2ms-r1/rx.uart` 的 SHA-256 为 `5c19fff32b2c62d86de22f3c923894ffac8f7ff2546713d0d2d14d0032c4e221`，`times.json` 保存主机逐次读写时刻，`independent.json` 保存原始文件哈希与独立解码。

## 固件与阶段判据

实板两种读取路径所得 384 B 分区表与 headset SDK 的 `demo_bmic_rx` 相同。蓝牙和 DSP 镜像头中的长度分别为 401904 和 541264 B，各自声明的正文 SHA-256 均与对应 SDK 镜像的正文实算值相同。原 ACPU 声明的正文长度 1164016 B，哈希开头为 `8b1e10f6`，和当前重新编译的 stock RX 应用不同。构建选择、镜像来源、板卡走线分别核对。原始对照见 `artifacts/ws63-audio/hi3372-peer-profile-20261205/{report.json,live/result.json}`。

* Hi3372 候选 r3（`bd0da294`），签名 ACPU SHA-256 为 `7c5dccc96b7b303c98c523b37032bd5af5b1f37f222f751957477f700991271b`。原厂 BMIC/BGS 单一所有者在使能后请求发现，保存至多 8 项去重的扫描结果。保留原始 SDK 地址、事件、长度和逐字节公开信息。PCM 能力响应已在主机验证，r3 的实际广播与服务不发布未接通的 PCM 后端。
* 烧录前追到 r3 所调用的 `bs_central_start_pair_impl` 有已有绑定时删除远端的分支。将 r3 保留为软件测试用例，独立现场发现须采用不触碰绑定的扫描入口。证据在 `hi3372-peer-sdk-20261205/bgs-seek/bs_central_connect_manager.c.obj.asm`。
* 在 309 原有固件上，标准 AT 扫描已执行一轮，主机观察 3.0007 s；启动和停止请求均获接受，串口窗口中收到零条扫描结果。该轮未取得对端身份。原始记录在 `artifacts/ws63-audio/hi3372-peer-at-scan-20261205-r1/`。
* 随后的 309 配置使用既有 `f4cd0eae` 节点 2 标准服务广播固件，SHA-256 为 `91626ed16d9e0d8164df6d583a0399f0c1fbdcb981c78c5dc87ec3f9bd0afb75`。原应用在写入前两次读回相同，采集范围为 `[0x230000,0x3d8000)`；本次实际仅写 `[0x230000,0x3b0000)`。烧写命令、设备映射、日志和返回值见 `artifacts/ws63-audio/hi3372-peer-air-20261205-r1/flash309/metadata.json`。
* 写后通过 AP1 独立读回 309 整个 1572864 B 区间，前 1572608 B 与签名固件逐字节相同，余下 256 B 全为 0xff，读取前后 CPU 均在运行。详见同轮 `readback309/result.json`。
* Hi3372 的 ACPU 分区（480 个 4 KiB 扇区）已完整备份，SHA-256 为 `aab3cb4e403647cfce854482d110534a2c6dfea3a47728d8bb31c66c60fa37a6`。受影响的 284 个扇区另存原字节，起止偏移为 `[0x2d000,0x149000)`。SDK 已分别打包签名 RAM loader 加 r3 应用、同一 loader 加原扇区，证据在 `hi3372-peer-profile-20261205/original-acpu/{preservation.json,candidate-and-restore.json}`。恢复包的构造和校验单独记录，实际回写结果须由相应板测给出。
* 跨芯片发现须将 Hi3372 原厂扫描回调中的类型、地址及标准 TLV 与 309 已安装的发送配置相互核对。进入后续阶段还需取得真实服务发现、兼容配置、已绑定的 ISO 成员及有效的完整 SDU，并在正式 PCM 回调内逐字节验证。E310 保持原接线，单独计算实际采集及解码包数。已核实的 Host 分段、身份和注册边界见 [Hi3372 Host 数据入口](hi3372-host-sdu.md)；构建和读取扫描结果的方法见 [候选工具](../../tools/ws63_audio/hi3372_peer/README.md)。

## SW1 冷启动与下一版扫描固件

2026-12-05 在板子断电时先打开已核实的 CH340K，用户随后打开 SW1 并保持通电。本轮监听 120.03 s，原始串口 184 B，包含 `[sample] microphone RX init`。未收到有效 RomBoot 应答，签名 RAM loader 发送 0 B，NOR 写入 0 B。该结果证明原应用启动及 UART 返回链路可用。详见 `hi3372-peer-profile-20261205/rom-receiver/cold-r1/result.json`。实板主/备 Flashboot 的已声明正文长度及哈希与本版 SDK 镜像正文相符，详见同级 `flashboot-ident/result.json`。按供应商独立的 Flashboot 握手再进行一次软复位判别，仅接收 4 B，未获得协议应答；未向该入口发送写入请求。此轮不能证明 bootloader 收发两端均可达。

已用标准原生主动扫描替换配对入口，独立候选 r4 源码 `2cbbda859`，签名 ACPU 1141184 B，SHA-256 为 `07bf12e12644d3fbd57ff553b2bb2aace77eda0432a2cf6edf193b9f30d8cadd`。替换后的候选和回退包覆盖 279 个扇区 `[0x2d000,0x144000)`。原始包、哈希和实际目标范围见 `hi3372-peer-profile-20261205/original-acpu/native-seek-r4/`。309 对照、角色、扫描设置和实际跨芯片验收条件在 `hi3372-peer-air-20261205-r1/peer-candidate.json` 冻结。冷启动试验使用原厂固件，这次不能计入 r4 的跨芯片发现轮次。

## P1 原生 USB 实测

用户在 SW1 保持通电且下载串口仍连接时，为 P1 增接 USB 数据线。供电图上两路 VBUS 经过 D8/D9 汇合；单独读取芯片 VBUS 有电不能判定 P1 的 D+/D− 链路。应用正常重启后观察 12 s，Linux USB 设备增删为 0。随后从已确认的 grant 空闲状态发送一次原厂 `AT^UXTEST=power,usb_plug`，请求返回 OK，10 s 内 USB 设备增删仍为 0。原厂应用的地址查询仍可响应，调试读取所得 SDK VBUS 检测位为 1。此轮没有可寻址的该板 HID，未发送版本查询或向升级分区写数据。

证据保存在 `hi3372-peer-profile-20261205/uart/{usb-at-boot-r1,usb-power-event-r1}/`，含前后枚举、两个观察窗口及 UART。后续 HID 验证需有可归属到实际板子的 USB 接口、对应报告描述符和 SDK 的真实版本响应。无线发现轮次、PCM 回调帧数、数字消费及 RF 解码包数继续单独计量。

SDK 的 `demo_bmic_rx.config` 启用 `CONFIG_USB_MODE_HOTPLUG_DRIVEN`，关闭 `CONFIG_SUPPORT_START_USB_COMPOSITE`。`usb_device.c` 在开机检测到 VBUS 时报告 `USB_CONNECTED_BEFORE_PWR_ON`（0），运行中检测到新插入时报告 `USB_CONNECTED_AFTER_PWR_ON`（1），相同状态会被去重。USB 服务在已有供电的分支还要检查产品启动开关。实板原 ACPU 备份内，对应分支在分区内偏移 `0x37090`。参数为 1 时进入设备开启路径，为 0 时调用 `0x700656b4`，返回值为 0 时跳过开启。这与 r4 带符号 ELF 的 `ux_usb_start_service_process` 和 `is_support_usb_device_connect` 一致。两份反汇编保存在上述 `usb-power-event-r1/{stock,candidate}-usb-start.asm`。这解释了为什么带 VBUS 复位不足以触发枚举。本次没有采到原厂应用收到 P1 插入事件的参数，数据线到主控的实际连通性仍待验证。

产品升级包、版本和校验结果见 [Hi3372 HID/FOTA 记录](hi3372-hid-fota.md)。正式 PCM 互通须从对端可见的扫描、服务和数据回调逐级取得证据。

## 指定方格板的 WS63 服务查询候选

309 当前用于发现的固件 SHA-256 以 `91626ed1` 开头。它注册的入站父连接观察者只接纳旧夹具 `026300000001`。仅做扫描时可以使用这个固件。下一阶段的查询构建支持 `--device-server-peer`，把同一实际地址交给 SSAP 预绑定、连接回调和父连接交接。地址类型仍须是 public，代次、连接号及资源退休条件沿用旧路径。Hi3372 原应用 AT 地址回执为 `1175A496EA17`。本版 SDK 的 AT 读取按数组下标 0 至 5 打印。新候选运行后的实际地址和对端连接回调仍须验证。

从既有 node2 配方增加 `--device-server-peer 1175a496ea17`。两个主机模型分别使用默认地址和显式地址，通过实际 C 的连接回调与交接检查。独立 ELF 读取在原查询固件 `pcm_peer` 中读到 `026300000001`，在新固件中读到 `1175a496ea17`。首轮链接后审计因查询专用构建无媒体投影入口而失败。保留首轮记录，第二轮审计仍要求实际父图取时路径、临界区和转换器，对媒体 ELF 继续检查媒体投影入口。新候选完成 SDK 构建、签名和链接审计，SHA-256 为 `74454d1e36f06129bc787a2c56b6ba54d6061a778b28c3fe5dc27dab92b1fed3`。重现参数及原始输出见 `artifacts/ws63-audio/build-fangge-query-server-309-20261205-r{1,2}/` 中的 `driver-command.json` 与第二轮的 `manifest.json`。截至本阶段，该查询版尚未刷入 309。

## 原厂 Hi3372 与 309 的首轮发现尝试

2026-12-05 以预先冻结的 `hi3372-peer-air-20261205-r1/stock-scan-plan.json` 执行一轮。309 的已安装广播镜像为 `91626ed1…`，原厂 Hi3372 ACPU 正文为 `8b1e10f6…`。启动前核对了原厂配对管理器计数为 0、白名单为空，保留原板身份与绑定。原厂扫描回调使用有限次硬件断点，观测只收录目标设备的公开信息。

| 检查点 | 同轮结果 |
|---|---|
| 309 广播 | UART 观察 30.019 s。源程序在本地使用标准广播，完成使能后约 15.008 s 发起停止。使能、停用和移除各完成一次。随后等待父连接超时，保留原 FAIL。 |
| 广播内容 | 从已核对固件哈希的 ELF 取得对象位置，使用 AP1 在 CPU 运行时双读。28 B 广播为 `010101020102070405060606030e0606010000000100000001000000`，11 B 扫描响应为 `0b0957533633415544494f`。对应部分服务列表 0605/0606、表 89 和名称 WS63AUDIO。观察到的是 309 的 Host 缓冲区。 |
| Hi3372 扫描 | 主机看到 309 的实时广播请求后 10.607 ms 向方格串口发送 `whitelist_pair`。2.002 s 后请求停止。启动窗口接收 0 B，目标原厂扫描回调总命中数为 0。停止窗口的一个 `OK` 归属不明，无法确认扫描是否启用或停止。两个时段按主机单调钟记录。 |
| 结束状态 | 原厂应用仍运行，串口复查无对端、白名单为空。未建立父连接或进行服务发现。PCM 源时长 0 s，正式回调帧数 0，数字消费 0。此次未采集 IQ，没有 RF 解码或可关联的空口包。 |

309 的 DWARF、AP1 读取脚本、原始字节及日志在 `hi3372-peer-air-20261205-r1/stock-scan-window-r1/retired-broadcast/`。地址区和除 `owner.last_us` 外的状态在两次读取间一致。Hi3372 的调试回执、UART 和时间关联在 `hi3372-peer-profile-20261205/stock/air-r1/verdict.json`。这轮留下的断点是扫描请求与扫描真正启用之间，现有数据无法归因于 RF。

另行检查了 3372 的烧录恢复条件。MCPU 停在 ROM 入口期间，读出的 4 KiB 与备份一致，BT 核随后解除复位，看门狗也继续倒计时。该状态不能维持共享 NOR 编程所需的静止条件。本轮对 Hi3372 擦写 0 B。原始记录见 `hi3372-peer-profile-20261205/startup-quiescence/verdict.json`。下一次部署需先获得板商确认的在机下载流程或适配器的有效 Flashboot 握手，再写已备份的 ACPU。

Hi3372 软件实现分别提交于 `8c75ad0b`（标准 CONFIGURE）、`a96c82b5`（确认本地收发数据路径）和 `f0c6924d`（标准端点状态接 PCM 提交与任务接收）。主机使用传输夹具验证了 320 B 内容与启停，完整 SDK 产出了组合 ELF。实板仍需实际协商的成员、正确方向的路径完成事件，以及同一帧的正式接收和消费证据。

## 2026-12-05 方格板 OpenOCD NOR 下载预演

使用 `hs-openocd-hi3372` 的 `2fbd2b7` 目标配置和序号为 `F35E19CFB4F465E2EED7E97A8CEE09F0` 的 HSLink 检查共享 Flash 的访问条件。原厂 ACPU 镜像仍在板上。本轮 NOR 编程 0 B、擦除 0 个扇区，未安装互通候选。

| 实板检查 | 观察结果 |
|---|---|
| FOTA 目标扇区和升级标志 | 经 XIP 读出偏移 `0x670000` 的完整 4096 B，逐字节均为 FF，与先前由 SFC 命令通路读出的原件相同。另读升级区首 256 B、标志头 128 B，与先前 SFC 备份相同。标志首字为 `0x050134b2`，不满足该 SDK `upg_get_status()` 的请求头条件。 |
| MCPU 复位与整片 PMU 复位 | 先前的 MCPU reset-halt 能停在 PC 0，期间 BT 实际解除了复位且看门狗继续计数。改用整片 PMU 复位，在复位前为原应用首条指令配置硬件断点。复位后 AP0 先读到 MCPU 调试时钟关闭，再连续五次读到已鉴权且运行的 MCPU。新调试会话读到 `tdata1=0x22000000, tdata2=0`，断点配置已丢失，无法据此停在 BT 加载之前。 |
| 暂停 MCPU 后的总线观察 | 三次采样均得到 BT 状态 `0x6cc0`、DSP 状态 `0x50`；其 CPU/CRG/LGC 复位状态低三位均为零。监测了 MDMA 8 个、SDMA 4 个通道，各自使能与活动位均为零，SFC DMA 启动位为零。这个观察只覆盖采样时刻。 |
| 保持静止的预演 | 依照 HiSpark Studio 看门狗调试配置及 SDK 电源控制顺序，尝试保持各域静止。MCPU 内存访问写 `0x570000b4` 时首次明确报错，随后出现 AP 超时。100 kHz 独立 AP0 会话将临时 AON 看门狗等待位从 1 复原并回读 0。此时 BT 软件复位控制为 0，实际状态为 `0xbedf`，低三位已解除复位。DSP 软件复位控制为 2，实际状态为 `0x50`。调试器未能继续核实 MCPU 状态。 |

这里的看门狗、域状态和 DMA 状态均为寄存器读数。只有第一行是 NOR 内容回读。预演没有到达持续保持看门狗和其他主控静止的检查点，也没有进入单扇区试写。结束时已释放探针；普通启动和应用恢复仍待电源重启后独立确认。再次尝试编程前，应以新的可恢复预演读回整段共享 NOR 独占状态，或取得原厂下载模式的有效握手。

原始记录位于 `artifacts/ws63-audio/hi3372-debug-nor-readiness-r1/`。其中 `readiness.json` 记录证据哈希，`clock-ready/pmu.log` 和 `masters/measure.log` 记录两种复位和断点结果，`held-domains/hold.log` 及 `ap0-recovery/` 保留故障和恢复现场。可离线运行下列命令复核扇区原件。

```sh
cmp artifacts/ws63-audio/hi3372-debug-nor-readiness-r1/current-target4k.bin \
    ../hs-openocd-hi3372/output/hi3372-validation/fota-readonly-s90cld/candidate-sfc.bin
```

## P2 签名下载器与跨接口回读

同次 SW1 冷启动中，RomBoot 对两线握手返回两份有效的 `5a 00` 应答。接到实时 YMODEM `C` 后，用 P2 向 RAM 传入本版 SDK 的 `loaderboot_signed.bin`，SHA-256 为 `17bdfb240dc2e5b8ff5dbaa0c98b60adb1355c2ca467c6dfe03608a1775c8d03`。30 个 1024 B 数据块均有确认，从发送开始到最终应答约 2.82 s。接收记录包含 `Loadboot Uart Init Succ!`、`Flash Init Succ!`、JEDEC `0x1760c8` 及带正确 CRC 的最终应答 `5a a5`。工具与原始控制字节回放见提交 `bad42a727`。这一阶段的持久写入量为 0 B。

原厂 loader 的 B4 请求以 XIP 地址导出数据。对物理偏移 `0x2d000` 发出对 `0x7002d000` 的 4096 B 请求。第一个接收器将终止帧的未使用填充也要求为零，尽管四个数据块和终止帧 CRC 均正确，主机仍提前退出。第二次请求超时。修正为验证空文件名、编号、整个终止帧 CRC 和最终命令应答后，第三次完整导出，4096 B 与 HSLink 保存的原应用逐字节相同，SHA-256 为 `d2b37b5a027c27c2b0f98f462b13bbeb372a90cdf63c484d3116e3909ee2b4c5`。独立读回工具见 `4324546cd`。

在已备份的空闲 FOTA 扇区 `0x670000`，备用扇区第一次 D2 探针在文件元数据发送前停止。主机误将前一条 B4 应答后的 `Execution Successful` 文本作为下一条 D2 的应答。随后从 P2 再次完整读到原来的 4096 个 FF 字节。该轮没有发送测试载荷，不能计作写入或恢复通过。

以上均为方格板单板证据。原始目录以 `artifacts/ws63-audio/hi3372-peer-profile-20261205/` 为根，分别为 `rom-receiver/dual-2ms-r1/`、`rom-receiver/dual-2ms-loader-r1/`、`rom-receiver/loader-header-r1/` 至 `loader-header-r3/`、`loader-fota-scratch-r1/` 与 `rom-receiver/scratch-recheck-r1/`。回读后的原包和 UART 均留在对应目录。

### 空闲 FOTA 扇区的实板写入与恢复

2026-12-05 在同一块方格 Hi3372、同一 P2 签名下载器上完成一轮。工具版本 `721ca849` 将串口诊断文本、带 CRC 的 D2 命令应答和 YMODEM 接收就绪字节分别解析。两次 D2 均收到 `Ready for download`、有效的 `5a a5`、单个独立的 `C`，随后各传 4 个 1024 B 数据块，并收到最终命令应答。两次写入均限于物理偏移 `[0x670000,0x671000)`，分别用于写入已知测试数据和恢复原内容。

| B4 完整回读 | 字节数 | 内容校验 | SHA-256 |
|---|---:|---|---|
| 写入前 `before.bin` | 4096 | 全部为 FF | `f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6` |
| 写入后 `pattern.bin` | 4096 | 与本版工具的 `SAMPLE` 逐字节相同 | `2c264fc5a449dbc8e3a24012ae075988fb43f54e208d29090e11be5cfec0a9ea` |
| 恢复后 `restored.bin` | 4096 | 与写入前逐字节相同 | `f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6` |

证据保存在上述根目录的 `loader-fota-scratch-r2/`。独立离线回放逐字节复现主机发送的全部 8895 B，解析目标返回的 13623 B 中的 13603 B，余下 20 B 为最后一次 B4 的 `Execution Successful` 文本。回放结果和双向 UART 哈希见 `independent-r1.json`，实板阶段记录见 `events.jsonl`。可在仓库根目录离线复核三个回读文件。

```sh
evidence=artifacts/ws63-audio/hi3372-peer-profile-20261205/loader-fota-scratch-r2
sha256sum "$evidence"/{before.bin,pattern.bin,restored.bin,rx.uart,tx.uart}
cmp "$evidence/before.bin" "$evidence/restored.bin"
PYTHONPATH=tools/ws63_audio/hi3372_peer python3 -c 'import sys; from pathlib import Path; from loader_download import SAMPLE; assert Path(sys.argv[1]).read_bytes() == SAMPLE' "$evidence/pattern.bin"
```

本轮确认的能力是通过本版签名加载器写入、读回和恢复指定的 4 KiB 非启动数据扇区。上一轮失败仍保留。该轮 PCM 源运行 0 秒，无 RF 采样、应用安装或跨板音频交付结果。

## 连接后的客户端配对与 0605/0606 发现候选

首个连接镜像 `bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec` 的连接成功分支观察 1 秒后请求断开，匹配到的配对请求显式拒绝。该镜像和普通扫描结果都不能提供远端服务证据。

| 环节 | Hi3372 实现与证据 | 判定 |
|---|---|---|
| 本机客户端 | 匹配 309 后调用 `ssapc_register_client`。所选定的原厂库实际分配客户端 ID 并安装其内部连接观察者，因此在连接发起前注册。真实回调表为 44 B，服务发现、完成、MTU 交换槽偏移分别为 0、8、24。 | 用原厂分配的 ID 和正式连接回调中的 conn 匹配，拒绝旧记录、其他设备和其他客户端。 |
| 配对和认证 | 复用同一个 CM 回调表。对已选定 309 的本次入站配对请求使用原厂确认接口。新连接在信息交换后可主动调用 `sle_pair_remote_device`。正式 `pair_complete` 与 `auth_complete` 分开记录。本次认证须成功并带有效事件指针。 | 只读取有无参数，不接触其中的密钥。已绑定连接需要本次认证证据。实际加密状态、持久化和加密 PCM 另行实测。 |
| 主服务发现 | 通过同一父连接执行 `ssapc_find_structure(PRIMARY_SERVICE, 1, 0xffff)`。对象中 `+0xea` 调用 `sapi_gle_ssapc_discovery_services`。逐项回调复制该次发现的句柄范围，与原厂 `uuid_setu2` 产生的完整短 UUID 结构匹配。 | 必须收到 0605 和 0606 两个有效且互不重叠的范围、匹配的主服务完成回调以及合规的结束状态。缺任一项就保留失败或超时。 |
| 停止与清理 | 主机观察预算为 10 秒。沿原始单次连接路径请求断开，确认断开后注销本地 SSAP 客户端。若取消或断开超时，保留客户端和原始状态。 | 同轮分别读取连接和服务两份记录。后续还须读取音源／音宿访问点、能力和可选功能，进行配置与真实 PCM 收发。 |

本候选以方格 `demo_bmic_rx` 的 `libbth_gle.a`（SHA-256 `b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780`）为界。两个相关对象分别为 `gle_sample_ssap_client.c.obj`（`ff110ba1…`）和 `sle_srv_ssap_client.c.obj`（`243306e3…`）。请求字段位于 0、2、4、6。原厂样例对发现结果从 0、2 读取句柄，从 4 读取 UUID 长度，短 UUID 位于结果偏移 19、20。同版 SDK 的 `sle_ssap_stru.h` 定义主服务查询与原厂 UUID 结构，配套 `sle_connection_manager.h` 定义 CM 的三项配对/鉴权回调。原厂协议栈仍执行服务发现和安全流程。

`native-discover-309-r1` 已完成 SDK 构建和签名，ACPU SHA-256 为 `4de5f201b56678b218af8531f6695e86d632f067d9382c0952f102452b4d94f9`。13 个独立启动的 ASan/UBSan 主机夹具覆盖两端发起配对、已绑定连接认证、错误身份及迟到回调、缺认证、配对失败、服务遗漏、重复或重叠、错误 UUID 基底、错误终态、断链、注册与退休边界；原连接夹具也已通过。真实 C 执行状态机，协议应答、时间和硬件由夹具提供。签名、来源、原始夹具记录和反汇编保存在 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-discover-309-r1/`。本阶段新候选上板 0 轮，正式配对、服务发现和 PCM 回调均待硬件验证。WS63 查询候选的固定对端为 `1175a496ea17`，其构建未启用加密 PCM；实际是否完成这一轮安全交互也需保留双方现场。构建、主机复现和快照解码命令见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。

## 签名 ACPU 实装与首次跨芯片连接，2026-12-05

方格 P2 安装来自 `bf30cebe2` 的签名连接候选 `bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec`。写前 B4 读回 280 个扇区与原厂备份相同，写后 B4 导出和重启后 HSLink 的 18 段 XIP 导出均与预期的 1,146,880 B 逐字节相同。范围为应用偏移 `[0x2d000,0x145000)`，整段 SHA-256 为 `4f40eea46c9bbdb8feb1b29e85e2341baa6d55a17cb87f6ee8eecd0d0eec16fd`，含末扇区 3904 B 原数据。原厂 loader 的正常 0x87 重启后，通过应用独有的 RAM 记录确认运行到了星闪栈及其扫描回调。首次启动在 309 准备好之前，只计单板启动检查。WS63 J-Link 23121309 的服务端签名镜像为 `74454d1e36f06129bc787a2c56b6ba54d6061a778b28c3fe5dc27dab92b1fed3`，AP1 独立读回含填充的 1,576,960 B，全部匹配。

一轮同步开窗，观察约 30 秒。Hi3372 完成一次 2 秒配置的主动扫描，正式回调收到 36 份报告，其中两个不同内容、34 份重复、非法和溢出均为零。目标公有地址为 `026300000002`。28 B 广播包含部分标准服务列表 0605/0606、表 89 用途位图 1/1/1。11 B 查询响应的名称为 `WS63AUDIO`。两份均为完整数据，RSSI 为 −49 dBm。Hi3372 的原生连接请求返回 0，连接和断开各一次，本地句柄 1，断开原因原值 17，未超时。309 也报告连接与断开各一次，本地句柄 0。

309 的已知对端夹具只接纳公有地址 `1175a496ea17`，本轮连接回调摘要打印 `ee:**:**:**:8d:5c`，服务端出现 `device_server_radio / 0xfffffffd / stage 14`。这两个地址即使只比首尾可见字节也不匹配。旧验收器未收到退休阶段的发送端 LOCAL 报告，判定仍为 `missing or ambiguous announcer record`。Hi3372 原生扫描结果能独立解出上述两个报文，本轮没有发送端与接收端完整报文的双端比对。应用候选只试发现和原生连接。配对、认证、连接后服务发现、PCM 生成／交付／消费均未验收，源运行 0 秒，E310 未采样。

原始目录以 `artifacts/ws63-audio/` 为根。方格写前、写后及串口协议在 `hi3372-peer-profile-20261205/loader-acpu-install-r1/`，跨接口整段读回在 `hi3372-connect-nor-span-r1/candidate-xip-r1/`。本轮部署计划、309 烧录及回读、两端输出和独立解码在 `hi3372-peer-air-native-connect-20261205-r1/`，其中 `observed-3372/` 为真实扫描和连接回调快照，`observe/` 为 309 原始 UART，`strict-discovery.json` 保留原判据，`independent-r1.json` 保存分项结果。可用下列命令复核。

```sh
trial=artifacts/ws63-audio/hi3372-peer-air-native-connect-20261205-r1
python3 tools/ws63_audio/hi3372_peer/read_record.py "$trial/observed-3372/discovery.bin"
python3 tools/ws63_audio/hi3372_peer/read_connection.py "$trial/observed-3372/connection.bin"
python3 tools/ws63_audio/hi3372_peer/compare_discovery.py "$trial/observe" "$trial/observed-3372/discovery.bin"
```

### 读取已认证对端的音源、音宿及 PCM 能力

`native-caps-309-r1` 将同一 Hi3372 客户端的鉴权、0605/0606 主服务发现一直连接到原厂属性发现、按句柄读取和两个方向的格式交集。它保存对端给出的访问点、组、能力和用途句柄。仅访问经本次成功鉴权的连接；在途读只有一个，回调必须匹配真实客户端、连接、句柄及属性值类型。缓存最多保留 32 项和 1024 B，各项值至多 128 B，属于本适配器预算。远端多种编码或额外可选属性通过共享选择器检查。内存借用只持续到原厂回调返回。

十个 ASan/UBSan 主机场景执行实际 C 适配器和共享选择器，模拟原厂属性/读回调。双向夹具在十个属性中实际读八个值，选中对端音宿 AP42、源 AP91；仅有音宿的场景分别输出 TX 可用、RX 不支持。其余场景覆盖错误组引用、提交拒绝、读超时、错误句柄、重复属性、超长值、重复回调和断链。既有十三个初级查询夹具的结果与原记录逐字节一致。

`demo_bmic_rx` SDK 完整链接并签名。源、对象库及镜像清单、ELF、各夹具的原始及解码记录在 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-caps-309-r1/`，签名应用 SHA-256 为 `0e90928cd6225682d3a07efeecbda8a1da39ffc98cc0fa63d199db3e7dea1c29`，大小 1152864 B，超过上一阶段应用写入窗口。该候选未进入烧录版本清单。实板查询、选中 AP 后的标准 CONFIGURE、实际 ISO 路径及 PCM 收发仍待验证。实现、SDK ABI 接点与复现命令见 [工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。

### 309 入站配对、服务注册与实测对端地址

`74454d1e…` 的最终 `linked.asm` 中，WS63 原厂 `gle_sm_pairing_req_recv`（`0x367a32`）检查已有上下文并执行配对协商（`0x367a86`）。协商成功时先调用 `gle_sm_pairing_rsp`（`0x367aa8`），该函数申请并构造响应、重启定时器并下交控制包；协商错误进入失败应答路径（`0x367aa2`）。这条入站路径无需应用再给一次 ACCEPT。查询固件没有注册用于观测的应用 `auth_complete`／`pair_complete`，且没有启用加密 PCM。链路鉴权和加密成功仍需本轮正式事件和原生状态。0605 与 0606 均用 SSAPS primary 注册，`audio_service_catalog.c`、`audio_service_properties.c` 的启动完成回调成功后应用才启动广播。0606 属性的读取授权与链路加密是两个独立条件。309 同时会对来客做反向服务发现，应按方向记录发现结果。

`bf339ce7…` 与旧查询固件在 `hi3372-peer-air-native-connect-20261205-r1` 得到首个跨板连接。方格收到一次连接及一次断开回调。309 记录连接句柄 0、对端 `ee:**:**:**:8d:5c`，随后 `device_server_radio` 在阶段 14 返回 `-3`。旧固件对未通过准入的连接在写入 mailbox 前返回，无法从该回调恢复中间三个地址字节。同轮结束后在**方格板**按匹配 ELF 验证公开地址读取入口 `sle_get_local_addr`（`0x70122a4a`）。公开分支从 `g_gle_product_information_config`（`0x60002f30`）复制 6 B。该区的实板回读为 `ee ef 33 9b 8d 5c`，与 309 连接／断开日志中可见的三个字节一致。它说明方格这次运行的公开地址不同于先前原厂应用的 AT 读数。断电后地址的持续性仍待独立核验。原始记录位于上述实验目录的 `observe/`、`observed-3372/own-public/` 和 `independent-r1.json`。

地址对照沿用同一份应用源码和查询配方，仅将 `--device-server-peer` 设为 `eeef339b8d5c`。494 个 `source/` 输入文件哈希与 `74454d1e…` 的冻结目录一致。新 ELF 的只读 `pcm_peer` 为 `0x254108`，签名应用偏移 `0x24108` 的 6 个字节也与方格公开地址一致。原生观察者与准入回调继续按同一地址、公开类型、会话代次及连接状态判断。该候选没有启用新的配对／安全选项，也没有改变广播、无线及 PCM 参数。

| 项目 | 对照候选证据 |
|---|---|
| 源码基线与产物 | 构建清单基线 `768466b1d5436de684523aa05d2e1b2b11f5c34d`，完整输入见 `artifacts/ws63-audio/build-fangge-query-server-address-309-20261205-r1/manifest.json`。同目录保留 `driver-command.json`、`candidate-identity.json`、ELF 与原厂库链接审计。 |
| 309 签名文件 | `8454638076a19b0619a998f46cb9cd28bd968583fbb10e650b3172afa5579805`，1,573,312 B。 |
| 对应 FWPKG | `7dbbd9203f211ea9184498bc1048cb85db060e7a6e0696deea815cb169146da0`，应用擦写区间 `[0x230000,0x3b1000)`。 |
| 软件验证 | SDK 构建、签名及链接审计完成。实际查询回调的主机模型 1/1（新地址，Clang ASan/UBSan，未运行泄漏检测），安装和读回工具范围测试 13/13。新的和旧的镜像／包不可交叉搭配。 |
| 硬件边界 | 本次冻结及离线验证未操作设备。既有连接轮次 PCM 源 0 秒，RF 0 包；新地址候选的实板准入、鉴权、0605/0606 服务发现和 PCM 交付需各自取证。 |

在仓库根目录可运行：

```sh
c=artifacts/ws63-audio/build-fangge-query-server-address-309-20261205-r1
sha256sum "$c/ws63-audio-sign.bin" "$c/ws63-audio-app.fwpkg"
objdump -sj .plat_text_flash --start-address=0x254108 --stop-address=0x25410e "$c/ws63-audio.elf"
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p test_coupler_rf.py
```

### 309 指定对端地址单变量实板结果

方格 `bf339ce7` 运行时公共地址为 `eeef339b8d5c`，本版 SDK 的公开地址读取函数从产品配置对象的前 6 B 按原序读取。第一次正式断开后用 HSLink 读出相同 6 B，随后又与签名镜像的初始化数据、匹配 ELF 和完整 XIP 回读交叉核对。该地址可识别此夹具上的候选，不能保证安装相同 SDK 镜像的其他板各有不同地址。证据为 `artifacts/ws63-audio/hi3372-peer-air-native-connect-20261205-r1/observed-3372/own-public/verdict.json`。

第二轮沿用原方格固件，仅将 309 查询端的指定对端从 `1175a496ea17` 改为实测值。309 镜像 `84546380…` 在 AP1 完整读回 1,576,960 B 后执行一轮，观察 30 秒，Hi3372 主动扫描配置为 2 秒。22 份查询回调中有两个不同内容，20 份重复，溢出及非法计数均为零。两端本轮保存的广播 28 B、查询响应 11 B 分别逐字节匹配，原严格校验器判定 `matching standard announcement observed`。方格连接和断开各一次，309 输出 `DEVICE_SERVER_HANDOFF`，其中 `type=0 address=eeef339b8d5c known_peer_only=1 radio_removed=1`。这项对照验证了已知对端准入。方格连接候选按设计在约 1 秒后断开，309 在阶段 5 报 `prehost_parent_down`，随后 `PREBIND_RETIRED` 记录入队 1、交付 1、丢弃 0，`pcm_attached=0`。该结果保留为控制会话未完成，PCM 源、正式交付和消费仍为零。

本轮计划、两端原始 UART／回调快照、严格广播校验及分项结论均在 `artifacts/ws63-audio/hi3372-peer-air-admit-20261205-r1/`，入口为 `independent-r1.json`。发现测试期间 E310 未采样。下一阶段沿用这张 309 固件，独立验证方格端的配对与鉴权结果，以及通过 SSAP 查询返回的远端主服务范围。

### 首轮真实信息交换及配对请求

保持 309 为同一已验证的 `84546380…` 服务端。方格端改用 `ce263036` 构建的签名候选 `4de5f201…`，P2 在写入前比对上一镜像，写后回读完整 1,146,880 B，SHA-256 为 `4291dbb64d6e47013d4f7cc0424e49f5eac8f1c31c02e6879a06a87e8c19d3d0`。同一会话内正常启动，以本版 ELF 的三份独立 RAM 记录确认应用运行。

本轮一次主动扫描和连接。Hi3372 原厂 SSAP 客户端注册、回调注册和信息交换均成功，在真实连接 1 上收到一次成功的信息交换回调，MTU 251，协议版本 0x0101。其原厂配对请求返回 0，链路断开前收到配对完成回调 0 次、认证回调 0 次。客户端按设计始终没有提交受鉴权约束的正向服务发现请求，服务范围均为空，记录终态为 `lost_link`，客户端注销返回 0。WS63 的对称查询夹具另外向方格发起反向服务查询，实际返回状态 `0x0b`，随后记录 `FAIL where=service_discovery code=0xfffffff5 stage=6` 和断开。该因果链与地址单变量轮的阶段 5 故障分别保留。后续服务端角色需按原等值身份检查保持父连接，独立接收客户端正常配对和查询。

证据入口为 `artifacts/ws63-audio/hi3372-peer-air-ssap-20261205-r1/independent-r1.json`。同目录 `ram-loader/`、`flash3372/`、`first-boot/` 保存部署链，`observed-3372/services.bin` 保存真实 144 B 服务记录。运行 `python3 tools/ws63_audio/hi3372_peer/read_connection.py --services artifacts/ws63-audio/hi3372-peer-air-ssap-20261205-r1/observed-3372/services.bin` 可复核每个请求和回调。两端广播字节匹配，已鉴权服务发现和 PCM 均未通过，源运行 0 秒，E310 未采样。

#### 方格客户端配对、鉴权与主服务发现的证据

签名应用 `4de5f201…` 对应 ELF `ca9b27dd…`。其 `peer_services.c` 的 SHA-256 为 `232bcd43f9cc6c004f58fe70184e1c94b0c227bc20b8dcec321440e6f14e41e6`。SDK 的 `microphone/include/middleware/services/bts/sle/sle_connection_manager.h` 定义鉴权回调携带连接、对端、状态、鉴权信息四个参数，配对完成回调携带前三个参数。复核 `libbth_gle.a`（`b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780`）中 `sle_srv_cm.c.obj` 与应用 ELF，得到下列接口对应关系。

| 原厂入口／执行位置 | 本轮可接受的证据 |
|---|---|
| `sle_pair_remote_device+0x7c` 下交 `sapi_gle_start_pairing` | 返回 0 记录为请求接受。回调计数、状态另记。 |
| `hi3372_services_init+0x60/+0x62/+0x64` 安装配对请求、鉴权、配对完成三个回调。原库 `sle_connection_register_callbacks` 将回调表复制到节点偏移 4 | ELF 的三个槽偏移依次为 12、16、20。对应下两行的原库节点偏移比应用表多 4。 |
| `btsrv_sle_authentication_complete_callback+0xf8/+0x106` 派发节点偏移 20 | 本轮连接上被接受的鉴权回调一次、状态 0、信息非空可证该接口成功。未收到与收到失败分别记录。 |
| `btsrv_sle_encrypt_complete_callback+0x96/+0xa2` 派发节点偏移 24 | 本轮公开 `pair_complete_cb` 成功可证该回调报告配对完成。已经配对的连接状态单列。绑定持久化、同步通道加密、MIC 和媒体内容仍需各自取证。 |
| 原厂 SSAP 客户端的查找结果与完成回调 | 本次 FIND 已受理，匹配同一个 client／conn 的原生主服务枚举，结果中两个标准 UUID 各一次，非零范围有效、互不重叠，无无效结果，且收到该次枚举完成。SDK 的 `0x0b`／`0x8000610b` 可以结束枚举，最终是否找到服务取决于已经返回的行。范围可证明该客户端发现了这两项主服务。属性、访问点、PCM 编码以及反向发现分别取证。 |

原库摘录在本轮 `client-abi/{cm-register,cm-paths,client-init}.asm`。独立回放 `hi3372-peer-air-ssap-20261205-r1/independent-services-r1.json` 的结论为两端连接已见。Hi3372 向 309 的配对请求被接受，配对完成、鉴权完成皆未观察到，FIND 未发出。309 向 Hi3372 的反向主服务查询确实完成，状态 `0x0b`，两个范围均为空。两方向使用的本地连接号分别为 1、0。沿用该轮原始 FAIL。该次复核使用已保存的 UART 和三个原始 RAM 快照，新增实板轮次为零。

随后使用同一 Hi3372 签名镜像及带独立入站观察器的 309 固件。另一次 30 秒观察里，双方均只有一次实际连接，Hi3372 和 WS63 本地的 SSAP 信息交换完成回调各返回状态 2，两边均记录断开原因 28。Hi3372 没有发出配对请求或 FIND。309 启动记录确认关闭反向 FIND，入站终态记录零次配对、鉴权及主服务查询，其零初始化状态字段不构成一次成功回调。该次故障出现在上一轮配对请求之前。独立回放在 `artifacts/ws63-audio/hi3372-peer-air-server-ssap-20261205-r1/independent-services-r1.json`。两个失败轮次各自源运行 0 秒。

### 309 G／方格 T 的受保护 B0 发布

此阶段只开放单次原厂 B0 诊断。应用先取得同一已鉴权父链的双向 320 B／10 ms 配置，再绑定此次配置的组号和标签。309 通过硬件随机数为两方向生成共用 PID 和 CRC 初始字；固定部分来自已核实的一成员 2 MHz GFSK 捕获。本机 LLC 发布前后分别复核绑定、角色、对端、鉴权、加密和 RX MIC。仅 `--vendor-b0-tx-length --vendor-b0-probe` 候选注册 60 B 描述项，其他构建保持原表。该候选保留双向 SSAP 配置，隔离标准 OPEN 生产者和 PCM。

原厂 ACB 程序继续拥有 EM 申请、TXPD、队列和原生 ACK。候选 ELF 的 `evt_task_gle_acb_init_data` 将描述符总长写到 ACK 节点关联元数据 +2。B0 ACK 必须来自当前 ACB、元数据声明 60 B、EM 范围充足，且与独占发布记录的 60 B 逐字节一致。主机取到真实 ACK 事件后才能释放控制租约。B1 的 74 B 上限来自方格固定镜像 `0x56b68` 路径的单成员长度 `34 + 40` 和 `0x56970` 的 `len−4` 宽包头。接收只保留固定容量的原生入口观测，由后续原厂逻辑处理。B0 退休、B1 到达和 ISO READY 各自验收。

源码来自 `5f1979ff2` 加本轮保存的构建源文件。Clang ASan／UBSan 六项 LLCP 用例通过，覆盖整包匹配、鉴权在分配期间失效的回滚、过期、外来角色与地址、伪造长度及尾字节、真正回调前的租约门禁、长 B1 的受保护入口捕获。这些用例使用 C 原生适配和分配、复制、控制器回调夹具。两种隔离地址构建均通过 SDK 打包及链接审计。本轮冻结了沿用已验证反向地址和单对端新配对路径的版本。签名 `3d8322ac8097a523f859959ffef01474420c51c5b276a830fd0976972ca456e4`、FWPKG `6d51d72ab71850a8bd2ede58973ee7309f0f11c37ae93e698e961ad2c57b25b9`、ELF `183d033eb69143aedf91f455a8624a5913d2537afd80091c8c9418202f0f1ba7`。完整命令、源快照、目标和审计见 `artifacts/ws63-audio/build-fangge-vendor-b0-reverse-309-20261207/`。

方格重复使用已验证 T 角色的 `bbc339f7…` 签名应用和 `79ff4ed4…` 原厂 BT 镜像。装机包保留本轮原有应用尾部，限定 `[0x2d000,0x14b000)`。309 写入限定 `[0x230000,0x3bc000)`。用于复现的输入、摘要、写前写后回读要求和固定一次控制轮位于 `artifacts/ws63-audio/hi3372-vendor-b0-reverse-control-20261207/`。B2 长报文、原厂 `0x2810` 触发的 B4、实际安装与清退、双向 PCM，以及标准 `0x0022` 均保留独立门槛。

#### 反向实板结果

`5afef1e65` 候选完成固定一次 309 G／方格 T 控制观察，309 窗口 30.001500 秒。两端观察、复位和退休记录退出 0。源运行 0 秒，IQ 0 个样本，未启动 ISO 媒体。

| 边界 | 同轮结果 |
|---|---|
| 应用读回 | 309 首次写后 AP1 整区读回在 `0x230000` 扇区有 107 个差异。保留首读、逐字节差异和退出结果。定点 4096 B 与第二次 1,622,016 B 整区读回均相符，后者 SHA-256 `d89e2df2131918d8cd8a2746ffc59767eb1735b9038971a84873395666033ef3`。两次复核之间无重刷或复位。首读内部原因未知。方格 P2/B4 写前与写后 1,171,456 B 均逐字节匹配，写后摘要 `d603ad1c0711bfa928b72b8a572ed5a88dd775df3ee2a79b104ef8a4a5d616fb`。 |
| 父链、角色与配置 | 309 G `generation=1 / acb=0`、方格 T `conn=1`；新配对和鉴权回调均成功，双 AP CONFIGURE 均成功。309 观测 80 ticks 和保护寄存器 `0x0f00`，该早期父图快照仍为 pending。后续诊断不占用 ISO 资源。 |
| B0 与 ACK | 唯一 B0 发布的组 1、标签 1、令牌序号 1。309 收到原生 `WS63_LLCP_TX_ACK`，经 ACB 节点长度和完整 60 B 比对后交付 Host，并释放发布租约。终态 `submitted=1, queued=0, destroyed=1, close=0`。没有捕获方格 Controller B0 的入口、长度校验或协商缓存提交，因此 ACK 只证明父链原生报告确认和本地安全退休。 |
| B1 和 ISO | 309 的受保护原生入口为 `count=0, ignored=0, overflow=0`，未见 B1。方格成员请求、应答和 LINK 为 0。隔离构建按设计拒绝 SSAP OPEN 后接受 RELEASE，两个访问点归零，配对材料及控制所有者正常清退。长 B2、`0x2810`／真实 B4、双端实际 OPEN 与双向 PCM 未执行。 |

独立结果 `independent-r2.json` 判定 `b1_unobserved_or_unmatched`，SHA-256 `a8626c8bf3fa2bd7ce758fce1acfab738f58c1ac473451517d4d8ac621e56a58`。首份判读误把这版特有的 OPEN 拒绝和 RELEASE 纳入 CONFIGURE 序列，保留 `independent-r1.json`。修正版仅在绑定到此冻结固件时接受已校验且顺序正确的两条收尾事务，仍分别要求原生 ACK、实际 B1、已鉴权父链及完整退休结果。旧反向标准路线使用原判据。预检首次因默认烧录工具缺失在复位前退出，接续复用已归档的历史二进制，全部命令和原始记录保留在同一试验目录。

本机 bmic 签名镜像静态复核补上候选取证点。B0 缓存成功出口 `0x58ff6–0x5900a` 调用 `0x58c8a`。该函数从 B0 的组号、标签和成员数量构造后续对象，`0x58d42` 将内部事件 `0x30061` 和父索引关联，送入原厂分派；B1 构造则在独立的 `0x56b68 → 0x56970` 路径，单成员长度 74 B。两者之间的实际分派和成功条件尚未取证。下一轮需要在方格 T 区分 B0 到达、父缓存提交和后续事件去向，核对 B1 是否进入构造及发送，再按用户门槛推进长 B2。只读静态命令使用 `audit_controller_open.py --sdk-root ../hi3372`，输出 `controller-static-r2.json`。未追加相同无线轮次。

#### 方格 T 三点执行观察

复用已回读的两板反向候选，仅调整方格 BCPU 取证。按实际执行顺序观察 `0x58f68` 的 B0 调度入口、`0x58ff6` 的同父连接缓存、以及向原厂队列提交 `0x30061` 前的 `0x58d54`。原厂 T 的完整 60 B 输入用组、标签、两份 PID、两份 CRC 初始值和成员数与 309 出口关联；缓存要求与入口逐字节相同。成功捕捉后也只能证明原厂事件将下交，B1 要由独立接收确认。AP2 调试暂时改变 BCPU 的时序，记录每个命中的暂停时间、触发器清理和恢复运行。保留命中前、后各阶段超时，未运行的阶段不判失败或通过。

`artifacts/ws63-audio/hi3372-vendor-b0-t-trace-20261207/` 保存固定一轮实测、源与 IQ 均为零。309 观察 30.026312 秒，已广播但没有本轮父连接回调，最终 `device_server_parent_timeout`。方格扫描命中公共测试地址 `026300000002`，记录连接、MTU 251 及本地 G 角色，未收到配对邀请。预期方格应是这对设备的 T，这组记录不能组成同一父连接。AP2 只观察到入口等待超时，触发器已复原，两核恢复运行，方格的 ACPU 和 BT 72 B 代码信息与固定镜像匹配。离线结果 `b0_trace_not_exercised_no_native_ack`。该轮未烧录、未发布 B0，无法据此判断原厂接收分支。活动现象支持共享地址歧义的风险；不能仅凭本轮记录认定方格实际连到了哪一块其他板。独立地址对照使用 `026300000309`，只变更两端匹配地址及相应固件身份。

#### 独立地址反向候选与原厂 Host 报告

新候选保持 309 为 G、方格为 T，测试地址从 `026300000002` 变为 `026300000309`。WS63 启用 `--device-server-address 026300000309`，方格使用 `--native-incoming-open-control --target-309-address 026300000309`。审计工具拒绝把使用公共地址与独立地址的镜像混配。同一方格 SDK、Controller 及 Host 回读布局继续使用，12 个只读记录的位置和字节数均以两份 ELF 比对通过。

| 冻结候选 | 签名 SHA-256 | ELF SHA-256 |
|---|---|---|
| 23121309 | `57bb883f10954bacd68a47bd47c693868f83fff5783800b78075a9dbddd10e61` | `57347d7ef72bd0997112357fae710a5c70540594946eb694794ab398a79458ac` |
| 方格 T | `6808655ddbbae616013285c0aac9b6d2432a7f6d4e69c6092961cc8c1e7954c1` | `0258322fc08ee3b524d9e84f273ecee486959b7c354a76a3acdfb9e32e64b75e` |

冻结输入、可恢复应用全区、读回要求和回归观察在 `artifacts/ws63-audio/hi3372-vendor-b0-isolated-control-20261208/`。沿用 `[0x230000,0x3bc000)` 与 `[0x2d000,0x14b000)` 的应用窗口。309 复核旧首扇区和既有完整备份后写入，方格由 P2 读取现场全区并逐字节校验才写入。只有两端写后全区校验成功才开唯一一轮控制观察，无源、无 IQ、无 B2。第一次 309 读回在 DPIDR 成功之后报告 AP0 初始化失败，未读出应用。保留失败日志，第二次全区 1,622,016 B 读回通过，SHA-256 `8aded838bf1f00ab40930ddbfd2a5a3a62b388066073e34ce20ec8db2d7d4e5e`，中途无重刷或复位。

`audit_controller_open.py --sdk-root ../hi3372 --bmic-b0-host-report` 复核 `0x58d54 → 0x510f8 → hci_gle_send_evt_msg(0x000deaaa)`，以及 bmic Host 库 `gle_aa_iso_con_ui.c.obj` 的 `.rodata.g_gle_iso_cbk` 的 `0x0061 → gle_aa_iso_iob_report_label_cbk`。新的 `static-b0-host-boundary.json` 固定核对两端映射。原厂 Host 入口还把报告发给 SLE 服务；两份诊断应用的 ISO 回调表 `0x700589c0 + 24` 均为空，证据见 `static-host-application-iso-callbacks.json`。这将应用是否接到报告列为可测试缺口，B0 的实板接收、B1 是否应由后续动作触发、及该动作的具体参数仍各自取证。

#### 独立地址实板结果

`88c4dfc47` 的冻结配对完成一轮控制测试，309 观察 30.010696 秒，实际源时长 0 秒，IQ 0。P2 读回方格完整 1,171,456 B，逐字节匹配 SHA-256 `a244e47ab9548d373a6be30024e29f51c102186e9b00859d7aaf691f805ec966`。两端观察退出 0，原厂 Controller 身份不变。

1. 方格扫描并连接独立地址，实测角色 FangGe T／309 G。新配对、鉴权及双 AP CONFIGURE 均通过。
2. 309 的组 1／标签 1 单次 B0 发布获真实 60 B 原生 ACK，租约释放。方格 AP2 在 `0x58f68` 命中同一 B0，PID `a5e185`、CRC 初始字 `c7eb0209`、组、标签和成员数都与 309 发布一致。父索引 1。
3. 方格 `0x58ff6` 命中，父环境 `0x193c0` 的缓存指针为 `0x19774`，缓存 60 B 与入口逐字节相同。`0x58d54` 命中同一父索引下的 `0x30061`，目的地 `0x007e0001`，40 B。对象状态为 0，组／标签均为 1。这证明执行到原厂交付边界，应用回调仍需独立实测。
4. AP2 三次命中读取时间 195／166／60 ms，观察结束恢复触发器及两核运行。309 的 B1 原生入口计数为 0，继续保留整体失败 `b1_unobserved_or_unmatched`。两端安全和控制清退正常，无 B2、B4、ISO READY 或正式 PCM。

原始日志与独立判读在 `artifacts/ws63-audio/hi3372-vendor-b0-isolated-control-20261208/`。 `independent-r1.json` SHA-256 `7640b0e44d72e4f8feca3302f2509f4e85077f36a5c1fc5552bbf0821bf0c9b7`。

补查固定 ROM 镜像中的 B1 可达路线。`0x2813` 描述项位于 `0x75008`，有四处 `0x12813 → 0x58a46` 的动作表登记。该动作在 `0x58a96–0x58ad0` 对成员对象投递 `0x40158`。两处成员动作项将 `0x40158` 分派到 B1 构造入口 `0x56b68`。原厂 Host `gle_aa_iso_set_label` 根据类型实参选择 `0xa80f` 或 `0xa813`。此处先保留两条类型路径和具体前置条件，不能用另一类型或直接下交原始 `0x2813` 代替本轮单播证据。`static-b0-host-boundary-with-b1-route.json` 可由上一节命令复现。下一步把同父连接的 `0x0061` 实际入站与应用标签回调分开记录，在发送 B0 可能发生的窗口之前注册回调。B1 是否适用、能否由该报告触发及原厂组状态仍独立验证。

### 方格 T 的 Host 入站与应用标签回调

`--observe-incoming-label` 仅用于隔离 309 地址的反向原厂对照。方格任务在验证父连接和双向 PCM 能力后、首个 CONFIGURE 前注册同一张原厂 ISO 回调表。后续入站成员武装复用这次注册，仍要求当次真实请求及成员身份。84 B 固定记录独立保留 Host 类型 `0x0061` 入站次数、首次长度和前 10 B，以及标签回调的父连接、组、标签、参数是否存在和原始状态。原厂事件继续照常分派。回调和入站均只复制有界信息，无标签更新命令和逐帧日志。

构建命令和依赖见 [Hi3372 工具说明](../../tools/ws63_audio/hi3372_peer/README.md)。签名 ACPU 为 `8d48e325cb2dfdc14d29577c618923b18a3786137abbe2d07b2abb4c2d52e1f4`，ELF 为 `8b32cfcd6e2112f6eb038d3a22eef437939ed53ac12249e739e80128b0009f32`。原厂 BT 保持使用签名 `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。方格 P2 安装范围为 `[0x2d000,0x14b000)`，写前后分别核对 1,171,456 B。309 复用上一轮已整区回读的部署。冻结计划及命令位于 `artifacts/ws63-audio/hi3372-vendor-b0-host-label-control-20261208/`，仅做一轮 30 秒接收观测，零媒体源、零 IQ；退休读回前核对两核代码身份。

方格 SDK 编译和签名通过。Clang ASan／UBSan 的入站控制用例在原版和观测版各通过 6 项，覆盖早期入站转发、截断、重复、角色拒绝及真实入站请求的夹具。Python 154 项通过，其中标签回调和 B1 判据独立覆盖。这些结果是主机与构建证据。

候选 ELF 补齐了标签协议类型的证据。`sle_iso_start_member_label_delivery` 在 `0x7012dd00` 把 API 的首参写入消息 `+3`。`gle_iso_set_label_handle` 用该字节与组号查找本地组，并在 `0x70123a7c` 把同一字节传给 `gle_aa_iso_set_label`。后者在 `0x70115ee2–0x70115efa` 对 0 选 `0xa80f`、对 1 选 `0xa813`。同一 Host 各自的 `gle_iso_set_iob_label_cfm` 和 `gle_iso_set_imb_label_cfm` 向共同处理器传 0 和 1。对照上一轮验证过的 `0x2813 → 0x12813 → 0x40158 → 0x56b68`，目前找到的 B1 构造路线由 IMB 标签动作触发。现有 IOB 的 `0x30061` 报告及原生 ACK 没有经过这条分支的证据。此次静态核查只覆盖固定原厂镜像和已定位的 B1 路径。

可用该 SDK 的 RV32 `objdump -d` 复核上述 ELF 地址，输出 `label-group-dispatch.asm` 的 SHA-256 为 `f78d390bd91609c6ef76aef480ddc67f75938f5c1e1d704f8900dd50411bb5fc`。原厂 BT 描述项复用 `audit_controller_open.py --sdk-root ../hi3372 --bmic-b0-host-report`，本轮 `controller-host-boundary.json` 的 SHA-256 为 `9fd88026a0e64a558a31b26fefd83aecb8f94eaeb8127c52b6a4101bf0768c09`。

#### 2026-12-08 无活动 AP2 断点的实板结果

源码候选 `35b13f31f`。方格 P2 写前整区回读为 `a244e47ab9548d373a6be30024e29f51c102186e9b00859d7aaf691f805ec966`，写后整区回读为 `e99a764bf4c9f824a3fb78aece20a3299232953772a27744fdfa33885b67e336`，各 1,171,456 B，均与冻结窗口逐字节一致。309 未重刷，复用上一轮 1,622,016 B 的全区应用读回。方格正常启动和通信窗口后的 ACPU、BT 代码信息各 72 B 均与候选匹配，SWD 采集后恢复运行。

| 边界 | 实际结果 |
|---|---|
| 父链与配置 | 309 G、方格 T。新配对和鉴权成功。双向 CONFIGURE 通过。309 ACB 0 与方格连接 1 对应这次已鉴权父连接。 |
| B0 与真实 ACK | 组 1、标签 1、父代次 1 唯一发布，309 收到原生 ACK 并释放控制租约。 |
| 方格 Host 入站与应用交付 | 唯一 `0x0061`，Host 缓冲 36 B，前缀 `000100ff000101280050`。返回状态 0、连接 1、组 1、标签 1、类型 0 的唯一应用标签回调，参数存在。 |
| B1、OPEN 和退场 | 309 保护入口的 count／ignored／overflow 均为 0，B1 未见。候选拒绝 OPEN，原配置 RELEASE 和控制退休通过，没有活动 ISO 成员。 |
| 实验时长 | 固定 1 轮，309 观察窗 30.007075 秒，零重试，源为 0 秒。未执行长 B2、`0x2810`、B4、PCM、数字消费或 E310 IQ。 |

`gle_iso_set_label_report_evt` 在 `0x701228f6`、`0x70122924–0x7012293c` 把原始状态、连接、组和标签从偏移 0、1、5、6 提取进入服务，供应给 `0x7012e662–0x7012e678` 的应用回调。对应反汇编 `label-ingress-identity.asm` SHA-256 为 `637a39542fca58429d847d148020080ce1db58e3ee025ff7a790826df700a159`。独立分析先保留 `independent-r1.json`，再使用同一批数据逐字段确认原始 Host 入站与回调，`independent-r2.json` 的 SHA-256 为 `4f172bf039d72722a2f76d2306c57f531104cedd09f3531108e5447c92a9ac58`。其 `vendor_b0.host_label.host_delivery=true`，B1 原判据仍为 `b1_unobserved_or_unmatched` 并返回 1。上次带 AP2 的 B0 记录和方格 G 发长 B2 的 2 MHz 对照均按新版读者重放，两个原分析文件逐字节一致。

此前 `hi3372-b0-phy-control-20261207/independent-r1.json` 已记录同版方格 G 的原厂 IOB 标签动作在成员创建前完成，309 收到匹配的 60 B B0 和 36 B B2，B1 入口计数为 0。结合这次方格 T 的类型 0 成功回调和本节固定镜像的分派，只能把已找到的 B1 构造归到 IMB 标签路线。后续原厂 IOB 路线应取证长 B2 的创建条件和实际收发。反向 309 G 目前只有 B0 发布器，以及同代次的 B1 入口观测。它缺少能根据新鲜的父链同步、首事件图和预约生成 36 B 长 B2 的发起路径。方格 T 的 `0x2810` 还须等待长 B2 触发的真实原厂成员，并核对其状态。未取得这些证据前，仍保留 B2、B4、双方真实 OPEN、清退和双向 PCM 为待验收。

反向 B2 的编包契约可由 `audit_controller_open.py --sdk-root ../hi3372 --bmic-long-b2-compose` 复核。固定原厂长包分支在 `0x6aea6–0x6aebe` 分配 36 B，先经 `0x6af34 → memset_s` 清零全区，再用 `0x6adf4` 构造。偏移 2 声明单字节长度 33，3／4／5 分别为组、标签、成员槽，6–9 是小端生效时刻。此次审计只覆盖偏移 10 低三位为零并携带显式图的分支。10 B 图写入 11–20，经 `0x35f76` 归整。固定构造器保留 21–35 清零的结果，随后 `0x6aee0` 以 `a2` 交给原厂发送。历史原厂 G 在受保护链路上的 36 B B2 入口记录与布局相符。本次未从历史报文复用瞬时值或父图。反向发送的最小入口条件是把上述构造关联到同一受保护 B0 的退休凭证、当次有效首事件时间和覆盖整个预约的父图。

构造取证 `long-b2-constructor.json` 位于本次实板目录，SHA-256 `504f34c250e99b0b6f677d0dde7d6874b7dbfbd8b175f32e2442d09d3df3f9cd`。155 项 Hi3372 工具用例通过。新增用例对照原厂 G 历史实板包，改变构造、清零、归整前取图或发送边界的机器码时必须失败。此节为发起端编包证据，未追加烧录或无线通信。

### 长 B2 的实际发起与验收门槛

T/XS 10002-2025 V2.2.0 §7.2.19.1 图 90 与 §7.3.2.37 规定 G 发起标准同步建链，指示 `0x0022` 携带生效时隙。T/XS 10003-2025 V1.1.0 §8.10.3、§9.1.48–49 分别规定命令状态、建链请求和最终建链完成，事件正文携带父链与同步链路句柄。T/XS 30003-2025 V1.1.0 §8.2.4–7 图 15 将 OPEN 方法响应和数据通道实际关联分开，关联后才开始媒体传输，STOP 保留通道，RELEASE 执行释放。原厂 `0x00b2/0x00b4` 和 `0x2810` 另以固定 bmic 签名镜像、ROM 符号、Host 库及当次原生事件判定。

| 阶段 | 冻结的通过证据 |
|---|---|
| 构建、实装与读回 | 审计最终 ELF 的原厂 ACB 发送、B2 元数据长度与逐字节 ACK 识别。记录 309 板号、原应用整区、写入范围、签名包及写后整区，含擦除尾部。方格复用已全区读回的原厂 Controller 对应观测 ACPU，并核对运行中的两处代码信息。 |
| 309 G／方格 T 长 B2 | 同一次新鉴权、双向配置及已退休的实际 B0。在同一父链和组标签记录唯一的完整 36 B B2、参考、生效时隙、覆盖 T 提前接收和双槽的父信道图、原生 ACK、发送租约及 MAP 仲裁退休。方格原厂 IOB `0x0038` 和同一组标签上报的成员请求须同时出现，并保留实际句柄。 |
| `0x2810` 和 B4 | 使用上一阶段确认的成员路线进入原厂允许状态。对账 `0x2810` 的实际提交、原厂完成或状态、方格实际发送、以及 309 原生收到的 B4，核对成员与生效时间。分别记录命令接受、状态和 B4。 |
| 方格 G／309 T | 正常配置、OPEN、实际成员和双向数据路径 READY 后 START。两端正式任务 PCM 回调逐帧核对方向、帧序和确定内容，按 320 B／10 ms 列有效交付、缺帧、重复及差错。STOP、RELEASE 后比较成员、数据路径、队列和 credit 前后快照。 |

阶段 2 使用同一次 30 秒观察，零重试，活动通信期间不暂停方格蓝牙核，PCM 源和 IQ 均为 0。已确认的反向 IOB 类型 0 标签交付用作 B2 前置关联。B1 原有实测结论及 IMB 构造证据继续独立保留。

309 保留原厂 ACB 发布和回收。在前任 B0 获原生 ACK 且传输租约退休后，B2 才能分配下一序号。候选用原厂 2 MHz GFSK／13+13 tick 配置重新核算 PHY 占用，从受鉴权父连接时钟选择 20 个父事件提前量。优先相位是 40 tick，并按实际占用裁剪到可行范围。使用已生效、已确认且原厂 LM／SED 一致的父图。原厂映射流程在预约期间由已有 MAP 仲裁串行化，直到新的父事件越过预约结束。ACK 范围由实际 ACB 节点元数据的 36 B 限定，随后比较原生 EM 中的完整报文。

首版 `build-fangge-vendor-b2-isolated-309-20261208/build.log` 保留入口缺少 `WS63_AUDIO_IOB_OPEN_LEAD_EVENTS` 的 SDK 错误。第二版显式绑定提前量并生成 ELF。第二版链接审计未解析编译器提取的 `snapshot_locked`，实际 ELF 中父链入口调用该函数检查待处理 MAP 并调用原厂信道图转换。本轮 `r2-replay-link-audit-source-root.log` 保留原判据重放。第三版补齐审计，驱动命令、签名、链接结果和归档源码位于 `build-fangge-vendor-b2-isolated-309-20261208-r3/`。签名应用为 `9951168f38bddb9ac730d4c0792726bf694accb68285666cd0deb41346b0849c`，FWPKG 为 `005489885e2a93a0c892cbd560cf50d1067e9d72dd61264f6147d87ad5681f57`，ELF 为 `3aaaafa29bdde1136a431cc7a2270b09effd7b8c93ed962588b2aaea7a5fe956`。原构建源码基线为 `8875e4e3c` 加构建目录的归档源码。Clang ASan／UBSan 的 6 项传输夹具通过，包含 30 位回绕、分配后失去保护、时钟老化、原生 ACK 拒绝和父图持有检查。

冻结计划、标准正文哈希、一次执行脚本、实际读回和原始板端记录位于 `artifacts/ws63-audio/hi3372-vendor-b2-isolated-control-20261208/`。离线复核用 `compare_native_parent.py <试验目录>`，分别判断 B2、ACK、MAP 租约和成员请求。离线工具无需访问设备。

在读取当轮无线结果前复核了方格固定 Host 表。集合项 `0x0038` 在 `.rodata.g_gle_iso_cbk+0x28`，其 `+0x2c` 重定位指向 `gle_aa_iso_iob_create_request_cbk`。同一表的 `0x003a` 在 `+0x00`，`+0x04` 指向 `gle_aa_iso_imb_create_request_cbk`。证据使用已装机匹配的 bmic Host 库提取对象，区分收据的历史字段名 `standard`（0x0038）与 `native`（0x003a）。首版验收文档将后者误列为 IOB 条件，现已校正。T/XS 10003 §9.1.48、§9.1.50 的请求类型与该静态分派相符。

#### 2026-12-08 反向长 B2 实板结果

| 项目 | 判定和证据 |
|---|---|
| 构建与实装 | 通过。候选源码提交 `6931ff751`。309 的应用范围 `[0x230000,0x3bc000)` 共 1,622,016 B，写前 SHA-256 为 `8aded838bf1f00ab40930ddbfd2a5a3a62b388066073e34ce20ec8db2d7d4e5e`。烧录与复位均返回 0。写后读回 SHA-256 为 `fb8e480bf541672c271ef0c3da91a0194053615d0834f0a6594bb9971925bfc3`，与签名应用及 896 B 的擦除尾部逐字节相符，读回前后 CPU 均运行。初次执行器在烧录已完成后退出 143，后续记录从写后读回接续，无重刷。 |
| 同一条已鉴权父链 | 通过。309 角色 G、ACB 0、父代次 1、保护位 0x0f00。方格 T 本地父连接 1、代次 1。双向 CONFIGURE 及 B0 同父标签交付成立。方格未烧录，本次读回 ACPU 和 BT 的各 72 B 代码信息与其固定镜像相符。 |
| B2、原生 ACK 与发送租约 | 通过。组 1、标签 1、槽 0，B0/B2 出口序号 1/2。B2 参考序号 113，生效 tick 50360，父图 revision 1，首次选图覆盖 32 tick，即 `[50355,50387)`，保守释放点 50388。PDU 里的实际父图为 `10900500000000000000`。原厂 ACB 元数据及完整报文比对后出现唯一任务 ACK 事件 178，并归还 TX 租约。本轮未启动本地 IOB RF 事件，不能由选图证明对端使用该信道执行首个媒体预约。 |
| 方格原厂成员请求 | 通过。按与装机匹配的固定 ELF 解释原始 84 B 记录，得到同父连接的 `0x0038` 一次及实际成员回调一次，句柄 `0x00a2`。`0x003a` 和外来请求均为 0。仅记录到请求，`response_issued=0`、`linked=0`。 |
| MAP 仲裁退出 | 经父链销毁终止，选图后的正常运行内释放未证实。原始终态为 `map_released=0,result=-4`。UART 随后有实际 DISCONNECTED，`LLCP_END close=0 destroyed=1 queued=0 submitted=2 received=0` 及 `native_disconnect=1 detach_failed=0`。当前 ELF 的原厂销毁包装先执行 `parent_dead.part.5`，若仍持有 MAP 会清 held 并设 ended=2，之后调用原厂释放。普通 close 也禁止在 MAP 持有时成功。由该实板终态与固定实现推得资源经实际父链销毁终止，未将其记成在预约后的正常 MAP 释放。 |
| B4、正常 OPEN 和 PCM | 未执行。尚无方格同成员的 `0x152` 验证状态或 `0x2810` 命令。旧方格 T 候选在收到请求后仍走本轮故意不启用的 OPEN 路径，并完成控制 RELEASE 后断开。 |

本轮 309 观察时间 30.029085 秒，1 次，零重试，零媒体源、零 IQ。原始 `independent-r1.json` 保留结果 `b2_ownership_retirement_unverified`，其 SHA-256 为 `9e8bb21d15f3ec1ed0aaa962e1038f9828b87390b1de2d578db3bf187a00956a`。用同一批原始数据补核父链销毁，`independent-r2.json` 的 SHA-256 为 `77c09c57d8dc835a58a7ecdbae6791845ace0d3c2f91898f7c940c0e08ce0132`。新结果单列 `map_cancelled_by_parent=true` 与 `map_released=false`。原始 UART、方格成员请求字节、写前后镜像、最终链接路径及冻结脚本均在该轮目录。B1 仍为 0，旧记录未改动。

### 方格 T 原厂接纳前置核对

匹配装机 bmic Host 的原始分派表将 `0x0038` 送入 IOB 请求逻辑，将 `0x003a` 送入 IMB 请求逻辑。当前接纳门槛据此使用 `0x0038`、唯一真实应用请求回调和同父链等待中的 Host 行。重复请求、外来成员、提前状态变更或 IMB 都拒绝接纳。原始 SWD 记录 ABI 保持，历史报告中的 `standard` 和 `native` 两字段继续分别对应 `0x0038`、`0x003a`。

`--incoming-member-readiness` 是本阶段的隔离构建。双向 CONFIGURE 成功后等待原厂请求，调用现有接纳 API，最后发送 RELEASE。现场计划固定 309 G／方格 T，复用原 B2 签名应用，观察一次 30 秒，零重试、零 PCM 源、零 IQ。首轮不增加 AP2 调试停点，不发送 `0x2810`。原厂接纳返回和 Host UP 回调均不能证明该成员的蓝牙核状态为 `0x152`。

冻结计划、完整 P2 安装和观察命令在 `artifacts/ws63-audio/hi3372-vendor-b4-member-readiness-20261208/`。SDK 构建及签名输出位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261208/native-incoming-member-readiness-309/`。签名镜像 SHA-256 为 `5f77b5e1f53039d79dfd5644beac4816059eaff980cc0fa18a11460e9a8f2263`，ELF 为 `9dcdb9aca0d7fdca860231f53311453b2bac7b2b6b12f9575450a310a2c3d862`。ACPU 写入窗口 `[0x2d000,0x14b000)`，写前必须与前任整区匹配，写后预期 SHA-256 为 `5bdf35bcf73fef3cc988453d8fb2b764dbd657c896b7d195cff3aec0c21fba7c`。同一 FWPKG 清单备妥前任恢复包。Controller 保持原厂 bmic 签名镜像。

安装使用 P2 串口和签名 RAM loader。写前 1,171,456 B SHA-256 为 `e99a764bf4c9f824a3fb78aece20a3299232953772a27744fdfa33885b67e336`，与上一版逐字节一致。写后同区与本版签名及既定尾部逐字节一致，SHA-256 如上。正常启动后和控制窗口结束后分别以 ACPU／BT 的原始 72 B 代码信息核对身份。冻结输入和源码身份单列 `frozen.sha256`、`source-identity.json`。候选提交 `abe3c2621`。18 个 C ASan／UBSan 条件和 157 项 Python 工具测试通过，上一阶段板测结论逐字节重放一致。

固定一次观察实际为 30.000765521 秒。309 原生 ACK、投递租约与 MAP 仲裁均正常归还。组 1、标签 1、槽 0，父代次 1，ACB 0。首个预约区间 `[50035,50067)`，B2 生效 tick 50040，正常释放阈值 50068，图修订 1，图字节 `000000000018ffffdf00`。方格本地父连接 1、代次 1，原厂 `0x0038` 与应用请求各一次，真实句柄 `0x00a2`，无早期状态、外来请求或 `0x003a`。原厂接纳 API 返回 0，同一成员的 Host 行处于已连，收到一次 UP、一次 DOWN。两端无 OPEN 和 START。控制 RELEASE 成功，方格应用的短等待未观察到成员退休，原结果 `member_retired=0` 保留。

退场后未复位，复用原生只读入口短暂停主核。与本轮保存的两处代码信息、连接、父链、成员及 OPEN 记录逐项哈希一致。固定 ELF 的 `gle_dm_iso_get_group_info_by_conn_id` 从 `0x600050bc` 开始遍历原厂组表。补读原始 12 B 记录得到组数、链表头、尾均为 0，证实退场后的 Host 表为空。该补读未测 Controller 内存和资源配额，不替代正常 RELEASE 下的双端清退。

`independent-r1.json` 的 SHA-256 为 `92d0d02e7bcda325a0c857ac2ebb542796547535a56969637f1135a05ae276fe`。离线结论 `controller_member_0x152_unverified`。Host 返回和状态均已获得，第一处缺证为同成员在方格蓝牙核的实际状态及活动时刻。只读补充结果位于 `host-retired-followup/result.json`。本轮 `0x2810`、B4、换向 OPEN 和双向 PCM 均未执行，实际媒体源时长和 IQ 样本均为零。

#### 方格 T 同成员的原厂 `0x152` 状态

上述无停点实板已取得 Host UP，唯一待补是原厂蓝牙核状态。复用同一对安装镜像，在 `artifacts/ws63-audio/hi3372-vendor-b4-member-state-20261208/` 增加一次定点观察。AP2 的唯一执行停点为 `0x54d68`，前一条 `0x54d66` 调用原厂 FSM 状态写入，目标值为 `0x152`。停点读取实际内存字段，不修改成员。运行恢复和探针状态已核验。该轮两板仅复位，无烧录、无 PCM、无 IQ，实际观察窗 30.023606377 秒。停点读数耗时 212 ms，不能据本轮评价链路时序或媒体表现。

同一已鉴权父链中，309 的原生 ACK、B2 发送租约及 MAP 预约均正常归还。B2 组 1、Host 成员标签 1、槽 0，父代次 1，生效 tick 66840，图修订 1、图字节 `000000feffff3f000000`。方格原始状态为 `52 01`，父连接 1，内部成员索引 2，组原始字节 `0100010001`，槽原始标识 0，槽有效位 1，B2 类型字段 `0xb2`，更新标志尚为 0。原厂 `0x55642–0x55656` 将内部索引加 160 写入 DLI 句柄，并从成员 +1271 读取 Host 标签。槽短标识从成员第一槽 +52 独立读取，原厂 `0x51cce–0x51cda` 读取此字段及有效位校验标签更新。该次 Host 成员 `0x00a2` 同时有一次匹配的 `0x0038`、原厂接纳和 UP，父链、组、标签和 B2 槽均可对账。

首份 `independent-r1.json` 将槽标识与 Host 标签当成同一字段，保留其未通过结果。按固定指令区分两字段后同一原始记录重放通过，`independent-r2.json` 的 SHA-256 为 `d1b415bc17a2e920d2be5bc6041adb87fa275f35b80b0c37d4f9efeb45d1f1b2`。追踪原始日志 SHA-256 为 `affc325c4ca4fc2e842761b4ee0395cc62951f8067d0dfd1c95260db3eb99c3b`。

下一处接口阻塞定位在方格 Host。固定 ELF 中公开 `sle_iso_update_member_label` 在 `0x7012dea4–0x7012dea6` 要求 Host 组 origin 为 0。其工作任务 `gle_iso_update_label_handle` 还调用 `gle_dm_iso_get_group_info`，后者在 `0x701123e2–0x701123e4` 同样仅返回 origin 0。当前接纳的 T 组已通过 `incoming_row` 原厂布局核对 origin 为 1。可接续的最小适配是保留原厂 Host 任务、HCI 队列及 Controller 检查，补按父连接查找并复核现存入站组／槽的 Host 任务入口。不得借用任意本地组或只构造 B4 帧替代原厂发送。

#### 方格入站组的标签更新候选

`--incoming-label-response` 复用唯一的入站成员回调所有者。只对已接纳并收到 UP 的固定组 1、Host 标签 1、槽 0 排入一次工作。方格原厂 `sapi_gle_iso_update_label` 在固定 ELF `0x70125788–0x701257c4` 使用 GLE 工作消息提交，`0x70112f0a–0x70112f22` 将其下交同一 Host 任务。适配在任务内按父连接和原厂句柄重新查找入站组，成员失效即释放工作载荷。匹配时调用同一 `gle_aa_iso_update_label` 组包／下交，保留原厂命令、蓝牙核状态、组与槽校验。没有写入 Controller 状态、手造 B4 或修改正常 SSAP OPEN。

复现实板计划和输入在 `artifacts/ws63-audio/hi3372-vendor-b4-response-20261208/`，记录唯一一轮 309 G／方格 T，30 秒控制窗。该轮使用正常长 B2 触发成员，零独立 B0／B2 对照、重试、活动停点、PCM 和 IQ。方格的 P2 预期写后整区 SHA-256 为 `198cc9aef37c17a3a52b7f75786f5ad6f160ef33d86e0858a58e27f7364e64b0`，范围沿用 `[0x2d000,0x14b000)`。SDK 签名为 `792fd8c15ac9decc49be71ceb549a6966918ac131933cd97cdca575bc119ca7b`，ELF 为 `e886f461e98e273615541296dce92d614f815db5a73812e4790d594868214122`，FWPKG 为 `bbd41ee2a4e011f4e7b1514ef762a304d427b3da6dd03d66b9767f664a6cde20`。完整前任回读和恢复包随本轮保留。

#### 原厂 `0x2810` 的实板拒绝

候选提交 `19c38e8b`。已核对 SDK 构建、签名、原厂提交的最终链接路径、28 个 C ASan／UBSan 夹具和 159 项工具测试。P2 写前 1,171,456 B 与前任逐字节相同，写后整区 SHA-256 与冻结预期一致。正常启动及试验退场均核对 ACPU 和原厂 BT 的代码信息。原始固件、P2 写前后读回、UART、链接反汇编和 SHA-256 清单位于该轮目录。

实际观察窗 30.017571240 秒。309 的已鉴权父代次 1／ACB 0 成功发布长 B2，收到真实 ACK，发送租约与 MAP 仲裁正常归还。方格在同一条本地父连接 1 上取得成员 `0x00a2`，原厂接纳和 UP 均通过。适配工作运行一次，实际从方格原厂 Host 队列送出 `0x2810`。原始命令正文 `01 00 01 a2 00` 为组 1、槽 0、一个成员、句柄 `0x00a2`。运输返回 0。蓝牙核返回事件类型 1，原始回执 `10 28 01 0b`。Host 命令随后按状态 `0x0b` 退休。第一处已确认失败为 Controller 拒绝。309 的受保护原生入口 `count=0, ignored=0, overflow=0`，本轮没有匹配 B4。未采集 IQ，不能推出空口有无其他包。

控制 RELEASE 成功，同成员有一次 DOWN，退场只读原厂 Host 组数及链表头尾均为 0。应用短等待仍报告 `member_retired=0`，不会以 Host 表为空代替 Controller、数据路径和 credit 的正常清退。独立 JSON SHA-256 为 `82168c883ae86a020e4f95eab1149eddbdebaa062b68005a3202d30d65dbd0a5`。两端未发 OPEN 或 START，源时长为 0。

固定 bmic 的 `0x51f7e–0x51f86` 从正常组动作调用校验器并回传原始状态，备用动作 `0x52060–0x52066` 直接报同一个原始状态 11。主校验路径也有多个同值出口。为区分是否已通过实际成员状态及首批组校验，复用已安装候选提出唯一附加观察点 `0x51cba`，无改参、烧录或独立 B0／B2 对照。该次对照实际观察 30.025415813 秒。AP2 已武装，随后状态寄存器读 0，未记录停点命中，原位调试清理没有得到确认。原始日志归档为 `artifacts/ws63-audio/hi3372-vendor-b4-label-gate-20261208/observed-3372/label-gate-boot-trace.log`，SHA-256 `00d3195cd0bdb7f11b398a1b09c434cb76da4f155a42a77f477b89292103db20`。这次缺失不能用来裁决哪个拒绝分支执行。

定点失败后先补读原本的 Host 末态，命令快照再次保留同一正文、Controller 状态 `0x0b` 和退休。309 的终态同样为零 B4 且无丢记录。随后单独复位方格恢复调试窗口，读得所选触发器未启用 `tdata1=0x22000000`，确认恢复运行，记录在 `restore-debug.log`。该轮独立判读 SHA-256 为 `ab5edc11a3d082a7b10e24ea682e027a347c65ff0608aade95179149ba4e2213`。两轮的 `evidence.sha256` 分别覆盖 127 和 59 个文件，均通过复核。

所查固定指令中，`0x51ca0` 以成员句柄选择第一个对象，`0x51cba` 读取当前请求组／槽位置的 16 位数并进入第二次对象查询。第二次查询与备用动作仍缺当次执行证据。当前最小解除条件是在原厂签名 Controller 上取得 `0x51f86` 或 `0x52066` 所在的实际分派，及当次合法组、成员、父链状态。正常 B4 未通过，换向 OPEN、双端清退及 320 B／10 ms 双向 PCM 均未执行。

#### 实板定位 `0x2810` 状态回传分支

2026-12-09 复用同一对已读回候选。AP2 同时武装正常校验返回 `0x51f86` 与备用拒绝 `0x52066`，复原两个触发器并恢复运行。4.2 秒首轮没有命中，Host 仍收到原始状态 `0x0b`。随后把 309 同次父链已配置及断开标记接入观察，等待至实际命中、父链退场或 12 秒上限。长窗口初次调用在方格复位前遇到 Jim Tcl 参数错误，309 未连接，原始日志留存。修正后只执行一次。

在 `0x51f86` 实板命中，状态寄存器为 11，原厂解包区为 `01 00 01 00 a2 00`，含对齐字节。解包字段匹配本轮 Host 下交正文 `01 00 01 a2 00`、同父链成员 `0x00a2` 和原始回执 `10 28 01 0b`。观察窗 30.008238956 秒，读停点耗时 62 ms。首个已确认问题收窄到正常组动作内 `0x51c68` 校验器返回 11。具体子条件仍待同一命令的活动状态读取。没有收到 B4，PCM 源和 IQ 为零。

三份试验目录均位于 `artifacts/ws63-audio/`。后缀依次为 `hi3372-vendor-b4-label-status-20261209`、`hi3372-vendor-b4-label-status-window-20261209` 和 `hi3372-vendor-b4-label-status-window-20261209-r2`。最后一轮独立结果 SHA-256 为 `5f8cc5f34d7268a4c9cdf74125ba5c54927046d84243a5bbcaa81eb3fa7813af`，原始停点日志 SHA-256 为 `8397f4a245b7651b2e4f4aa27e314e9434112136ed78b91c8617eaa276479402`。309 的边界时间是本机收到 UART 的测量时刻。停点前的执行覆盖和空口时刻仍需对应证据。

#### 实板确认远端组来源触发拒绝

在相同已鉴权入站事务，`0x51f86` 返回 11 早于已武装的 `0x51cac` 成员选择停点。定点推进至 `0x51c86`，读到请求 `01 00 01 00 a2 00`、组条目 `01 00 01 00 01`、实际比较值 3。同时有原厂状态回执 `10 28 01 0b`。组号与成员数均为 1，来源为 1，`BNEI …,3` 走顺序出口并返回 11。此前的 `0x152` 证明仍成立，但本次命令在读取成员状态前被拒绝。

两次定点均复用已读回的方格 T 与 309 G 候选。成员选择轮观察 30.026953389 秒；组来源轮观察 30.018068049 秒，停点读取 136 ms。原厂状态、长 B2 ACK 与退出资源记录各自保留。组来源轮两核及两个触发器恢复，309 原生 B4 为零。两个试验分别见 `artifacts/ws63-audio/hi3372-vendor-b4-label-validator-window-20261209/` 与 `artifacts/ws63-audio/hi3372-vendor-b4-label-origin-window-20261209/`。后者独立结果 SHA-256 为 `8e5af625614539633d38840273e1d0cebedef6cdf37d840c73402dfac7586f20`。

已匹配的普通与 XTS 签名镜像在 `0x52c22` 含相同组来源比较和顺序返回，bmic 对应 `0x51c86`。使用 `audit_controller_open.py --include-xts --host-group-completion` 复核三个签名镜像和 ROM 身份，输出 `pinned-controller-audit.json`，SHA-256 为 `04ad2669b57cd604e556d20b27f9a75674a089d1264e6fce3458985e219a8110`。普通与 XTS 此次只做静态核对。162 项工具测试通过，四个有原始命令的试验逐项重放，证据清单共 227 项。当前最小解除条件是找到允许入站组产生真实应答的原厂入口或匹配的 Controller 固件。本地组仍有后续校验，当前条件不能据此推出角色换向后的 B4 成功。换向 OPEN、双端清退、320 B／10 ms 双向 PCM 及 RF 尚待验收。

#### 原厂 B4 发送入口与另一标签命令

复核装机 bmic 签名镜像的两条直接下交、实际发送选择与 B4 接收表。方格最终链接 ELF 的 `gle_aa_iso_update_label` 对类型 0 选择内部命令 `0xa810`，类型 1 选择 `0xa814`。Controller 在同一内部事件服务按 HCI 组动作保留的所有者分派。

| DLI | 签名镜像指令证据 | 实际进入的构造分支 |
|---|---|---|
| `0x2810` | 描述项 `0x74f68`，所有者 `0x79`。组动作 `0x51f60` 的 `0x52010` 在通过校验后投递 `0x40165`。 | `0x6aa7a → 0x5209c` 构造 `0x00b4`。 |
| `0x2814` | 描述项 `0x75030`，所有者 `0x5e`。四条 `0x12814 → 0x56308` 表项，`0x563c6` 投递同一个 `0x40165`。 | `0x6aa82 → 0x5642a` 构造 `0x00b5`。 |

经原厂签名加载段的半字对齐直接 JAL 检索，两个构造器各命中一处调用，公共下交函数命中表中的两处。另一个看似生成 B4 的 `0x6b186` 路径在 `0x6b19e` 将 B4 写入调度参数，`0x6b1cc` 调用调度登记。实际 B4 接收事件 `0x800b4` 则分派到 `0x6b30e`。这份审计覆盖固定签名加载段的显式表项及直接调用，ROM 和间接运行时路径尚缺独立证据。两条构造结果的区分将 `0x2814` 排除出当前单播 B4 应答候选。

本机 Hi3372 headset、microphone 和 opensparklink-dongle 的四份签名镜像按哈希归为三个版本。dongle 与实板 bmic 相同。海思公开产品页列出产品资料及开发支持入口，本次检索未找到能为这块方格板放行入站 B4 的签名包。版本确认仍需对应板型、配套 Host 和入站组行为。公开资料入口见[海思 Hi3372V100](https://www.hisilicon.com/cn/products/connectivity/smartphone-wearable/nearlink-audio/hi3372v100)。

证据在 `artifacts/ws63-audio/hi3372-b4-native-producers-20261209/`，包含三镜像审计、原厂 Host 最终链接指令和本机版本清单。使用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py --include-xts --host-group-completion` 复现，结果字段为 `profiles.bmic.label_producers`。审计输出 SHA-256 为 `20ef8f205671da90919f6e37765797bacfd4723823f12db6ab8e2852e5e585ac`。163 项工具测试通过，含两条构造路径及指令改动的拒绝用例。本次为离线取证，新增实板轮次为零。

#### 入站组来源的原厂写入与 B4 验收边界

固定 bmic 镜像 `0x6b150–0x6b158` 在长 B2 动作内读取父连接 +184 的已缓存参数，以此进入入站组处理。入站查找 `0x536b8` 实际比较父链标识和组号。`0x53734` 初始化空组时，根据缓存结构偏移 8 的 bit5 选 1 或 3，再由 `0x53a66` 写入组 +38。已含成员的组跳过初始化。固定本地组的 `0x52540` 写 0，使用与标签校验器相同的组号查找 `0x52116`。组 +38 还在 `0x533ce` 影响后续槽配置分支。这些是签名镜像指令证据。两种入站初始化值均使 `(origin | 2) == 3`，所以只改变这个缓存配置位无法得到合法的入站 B4。该结论限于已核对的正常入站初始化和 `0x2810` 路径。

| 阶段 | 核对结果 |
|---|---|
| 候选安装与整区回读 | 通过。用既有制包函数由签名镜像及前任重构方格的写前和预期写后区，均与保存的实读逐字节一致。方格 `[0x2d000,0x14b000)` 1,171,456 B，写后 SHA-256 `198cc9ae…`。309 `[0x230000,0x3bc000)` 1,622,016 B 与 `9951168f…` 签名镜像及擦除尾部逐字节一致，写后 SHA-256 `fb8e480b…`。两端实际 ELF、签名镜像及 FWPKG 哈希已与冻结计划核对。 |
| 前置事务与应用下交 | 通过。重新读取保留的同代次长 B2／ACK、方格入站成员及命令日志，确认原厂 Host 下交 `01 00 01 a2 00`。此前的独立成员 `0x152` 实板检查继续有效。 |
| 原厂命令状态 | 失败。三份保留轮次的原始状态均为 `10 28 01 0b`。组来源轮实读 `0x51c86`，组 1、成员数 1、来源 1，早于成员读取。 |
| B4 双端 | 证据不足。309 保护入口有完整记录且匹配数为 0。方格发送点没有单独采样。本机签名镜像显示正常拒绝发生在 `0x40165` 下交之前。 |
| 换向 OPEN、双端清退、320 B／10 ms 正式 PCM | 未执行。当前仍需能在同一入站成员事务发送真实 B4 的原厂入口或配套签名固件。 |

直接核对冻结的 T/XS 10002 V2.2.0 §7.2.19.1、§7.3.2.37，T/XS 10003 V1.1.0 §8.10.3、§9.1.48–49，及 T/XS 30003 V1.1.0 §8.2.4–7。标准同步建链、原厂标签更新与上层 OPEN 各自有独立的通过条件。标准 PDF 的身份见长 B2 轮的 `standard-sources.json`。

复核输出在 `artifacts/ws63-audio/hi3372-b4-origin-route-20261209/`。`pinned-controller-audit.json` 的 SHA-256 为 `16db391cfcf6d042e506156b139145ecb8a10baebdb72ed5c61ffb4ea2852d0b`，新证据字段为 `profiles.bmic.label_origin_paths`。用现有 `compare_native_parent.py <原试验目录>` 逐轮重放，明确区分原厂拒绝与回执缺失，原结果保留。其 `fangge_b4_tx=not_sampled` 表示本入口只有 309 的原生接收观测，不能独立证明方格实际发送。复核通过 164 项 Python 测试，新增 SDK 构建、烧录、硬件运行与 RF 样本均为零。

#### 原厂固定组准备与入站组身份

核对装机 bmic 签名镜像 `79ff4ed4…` 和对应 ROM 符号，检查能否通过原厂 `0x2811` 为同一入站事务预建组，或在同成员达到 `0x152` 后合法重配该组。

| 核查点 | 证据及结论 |
|---|---|
| 预建固定组 | 静态。新组在 `0x51b8e` 将 88 B 对象清零。原厂 `0x2811` 准备路径 `0x52adc → 0x52538` 设置本地配置，将组来源与成员计数写为 0。两个配置函数体没有对组 +76 写入来端父链标识。原厂固定组完成中返回的成员句柄仅证明该本地配置分配成功。 |
| 同组号入站长 B2 | 静态。组号查找和入站查找共用 `0x12004` 的组指针表。入站查找 `0x536b8` 要求组 +76 的父链标识、+36 的组号均相等。仅预建同编号的新本地组无法命中实板父链 1，首次入站初始化仍走前节的来源 1／3 路径。结论限于本轮父链值及已核对的固定组入口。 |
| 活动组重配 | 静态。注册组状态表只在初始 `0x149` 把 `0x12811` 派至配置动作 `0x52be0`。`0x14a–0x14c` 无该动作，组上下文回调的 `0x52bb8` 则为 `0x2811` 构造状态 11。当前实板 `0x2810` 在活动组已实际进入 `0x51f60`。下一步需要原厂支持的入站应答入口或配套签名固件，现有 `0x2811` 无法为该成员提供此条件。 |
| 原始实板记录 | 离线重放。方格 Host 已下交正文 `01 00 01 a2 00`，Controller 回执 `10 28 01 0b`。停点 `0x51c86` 的组 1、来源 1、成员数 1、比较值 3 匹配当次回执。309 的原生观测范围完整，匹配 B4 数为 0，方格发送点未采样。 |

重新从原始签名和前任整区读回重建方格 P2 写后区，与保存的 `[0x2d000,0x14b000)` 实读逐字节一致。309 `[0x230000,0x3bc000)` 同样与签名应用及 FF 尾部逐字节一致。两板冻结 ELF、签名应用和 FWPKG 均重新校验。结果在 `artifacts/ws63-audio/hi3372-b4-fixed-group-admission-20261209/input-verification.json`。

T/XS 10002 V2.2.0 §7.2.19.1／§7.3.2.37 规定标准建链和 `0x0022` 信令。T/XS 10003 V1.1.0 §8.10.3／§9.1.48–49 定义创建指令、请求与完成事件。T/XS 30003 V1.1.0 §8.2.4–7 分别描述数据通道关联、传输、停止与释放。随 SDK 的《Hi3372V100R001 星闪API 使用指南》§2.5.2.3 提供上层音频操作结果回复，未给出此私有入站组的 `0x2810` 状态转换。配套 TWS 1.1.10.152 发行说明也未给出相应入口。

复用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py --include-xts --host-group-completion`，查看 `profiles.bmic.fixed_group_reuse`。审计 SHA-256 `428c14ea4721b500a3db3113c44cd19a5930eac7761d30e6adaac6a8e0098cad`。165 项 Python 用例通过，首轮夹具十六进制录入错误已修正，失败日志留档。组来源轮离线结果与已保存的原判读逐字节一致，退出 1。此次新增 SDK 构建、烧录、上板和 RF 均为零。恢复实板的条件是同一已鉴权入站成员具有原厂允许的应答路径，先核对原始状态、方格实际发送和 309 原生接收，再换向验证正常 OPEN、清退及正式双向 PCM。

#### LiveMic 标签更新的实际调用条件

以下静态证据来自方格所用 SDK 的 `demo_bmic_rx` 配套服务库。审计同时核对两个归档的 SHA-256、目标对象、函数节字节和调用重定位。

| 原厂业务 | 核对结果 |
|---|---|
| 入站成员接纳 | `libsle_service.a` 的 `subprocess_iso.c.obj` 中，`sle_iso_connect_req_cbk+0x28` 调用 `sle_iso_connect_response()`。本轮方格原厂成员接纳、UP 与独立 `0x152` 读数仍按各自实板证据验收。 |
| 已连接组的 PHY 更新 | `liblivemic_service.a` 的 `bs_rx_main_process+0xcc` 调用 `bs_try_autorate_change_phy()`，该函数 `+0x56` 进入 `bs_autorate_update_phy()`。后者先取组号及已连接成员数，`+0x22` 在成员数为零时转至 `+0xf2` 结束调整。有成员时按连接找组成员，`+0xc4` 调用 `subprocess_iso_phy_update_process()`，其 `+0x12` 尾调用 `sle_iso_update_member_label()`。该调用的实际类型为 1，见下文修订。 |

这条原厂应用路径证明已连接组使用标签更新接口。结合组来源的实板拒绝和签名 Controller 对来源 1、3 的校验，当前没有证据表明该入口能对方格 T 的这条入站成员事务发出 B4。若要保持 309 G／方格 T 及 B4 优先的验收顺序，需要支持该入站路径的配套签名 Controller／Host，或原厂确认可用于同一入站组和成员的合法入口。已连接组上的 PHY 更新仍有独立的命令状态和实际收发门槛。

| 阶段 | 本次复核结论 |
|---|---|
| 方格 Host 下交、安装与整区读回 | 通过，沿用候选 `19c38e8b`。方格 `[0x2d000,0x14b000)` 为 1,171,456 B，读回 SHA-256 `198cc9aef37c17a3a52b7f75786f5ad6f160ef33d86e0858a58e27f7364e64b0`。309 `[0x230000,0x3bc000)` 为 1,622,016 B，读回 SHA-256 `fb8e480bf541672c271ef0c3da91a0194053615d0834f0a6594bb9971925bfc3`。 |
| 同一已鉴权事务的命令状态 | 失败。两份原试验重放均读到命令正文 `01 00 01 a2 00`、Controller 回执 `10 28 01 0b`。组来源轮的原始停点在 `0x51c86`，读到来源 1、比较值 3。拒绝先于该次命令的成员状态读取。 |
| B4 发送与接收 | 309 实板的匹配 B4 为零，记录无溢出。方格实际发送点未独立采样，证据不足。 |
| 换向 OPEN、清退及 320 B／10 ms 双向正式 PCM | 未执行，等待真实 B4 的前置条件成立。 |

复现使用 `PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py --include-xts --host-group-completion --livemic-label-use`，查看 `livemic_label_use`。输出 SHA-256 为 `ec03ea4bf55a5cdd6afb8f5f3a07624e0ed73e0c2ee4cb866ac3ea34cd1c566b`。`compare_native_parent.py` 重放 `hi3372-vendor-b4-response-20261208` 与 `hi3372-vendor-b4-label-origin-window-20261209`，两次退出均为 1，判定 `responder_controller_rejected`。保存目录 `artifacts/ws63-audio/hi3372-b4-stock-label-use-20261209/` 包含原试验三份清单的 192 项哈希校验、JSON 和 166 项主机测试结果。新增 SDK 构建、烧录、复位、实板轮次、媒体源时长和 IQ 均为零。

收发验收器随后补上发端证据门槛。现有观察器提供原厂命令和 309 的 B4 捕获，但 `fangge_b4_tx` 固定为 `not_sampled`。原厂成功且 309 捕获匹配时，报告 `controller_and_ingress_confirmed=true`、`fangge_b4_transmit_unverified`，整轮退出 1。方格实际发送的证据仍须来自同一事务上的原生发送记录，按父链、组、槽和实际 PDU 与 309 接收对账。该判据修改未触及设备。原始 JSON 留存，两份拒绝轮的新增重放位于 `artifacts/ws63-audio/hi3372-b4-stock-label-use-20261209/strict-gate/`。

#### 2026-12-13 复核原厂调用实参，修订 LiveMic 归因

静态复核三份原库的函数正文和调用重定位。此前把通用更新 API 的 IOB 分支当作 LiveMic 实际选择的分支，遗漏了调用者传入的类型。原有实板失败保留。

* `bs_autorate_update_phy+0xa6/+0xbc` 写入 1 的位置是 fp−54，对象起点为 fp−56。`subprocess_iso_phy_update_process+4/+0x10` 将对象字节 2 传入 a0。工作消息保留此类型，最终选择 `0x73a814 → 0x2814`，对应 B5。单播类型 0 才选择 `0x63a810 → 0x2810`，对应 B4。两者有不同的 Controller 所有者。
* 原厂音频服务端 `sle_server_audio_stream_dispatch+0x6ee` 调用 `sle_iso_connect_response`。接纳 IOB 时，Host 检查等待态，生成 `0x62a805 → 0x2805`，正文为 LE16 成员句柄。与已建立成员的标签更新分开验收。旧轮日志未收集该命令原文，不追加实板成功结论。
* `artifacts/ws63-audio/hi3372-stock-service-type-20261213/` 内有 17 份原始指令、重定位和工具身份。沿用上节命令，查看 `livemic_label_use.phy_update` 和 `server_iob_accept`。报告 SHA-256 为 `b0d4914915791f369260075a59f556016cae2ce3a47e759e4b926a06d9e6c87b`，167 项主机工具测试通过。此项零实板轮次。

#### 方格 G／309 T 本地组方向判别，冻结条件

本次允许独立换向。固定一次，零重试，30 秒控制观察，零 PCM 源、零 RF 样本。保留 309 G 时拒绝入站组的失败。沿用 2 MHz GFSK 和既有父连接、双 AP 配置、原厂组与成员路径，新增条件是本地组 UP 后的公开单播标签更新。旧 309 接收端只具备原生入口取证能力，不能凭此证明安装。无额外 B0/B2 对照。

1. 已鉴权父链、成功的 `0x2811` 真实成员、同一连接上的 `0x280f` 标签报告和 `0x2812` 创建、Host UP 及链接行须一致。单独核对公开 API 返回、`0xa810` 原始排队、`0x2810` 下交、原始状态及退休。
2. 方格必须在实际 `0x6aa92` 边界看到来自 B4 构造分支的 10 B 对象，父连接和成员索引与实际回调绑定。309 的受保护原生入口应无溢出、有唯一对应长 B2 与后续 B4。核对组、标签、槽、独立 B4 时刻和完整字段。发送调用前的长度字节可能由 ROM 后填，保留原值，接收端必须为 7。双方未校准时钟不作延迟推断。
3. 原厂发送前观测、对端实际收到、原厂发送后确认、正常 OPEN 和双端清退分别报告。任何观测缺失均不补写成功。没有真实 B4 不进入双向 PCM。

工具与复现入口见 `tools/ws63_audio/hi3372_peer/README.md`。目录 `artifacts/ws63-audio/hi3372-b4-local-group-20261213/`。候选 ELF `a29a9fe299ab9d821c94cc3ad968a21dc2cb8019bf46cee77261e6c6104ca316`，ACPU 签名 `ec1308a5f85acf46460ae7807d100de1fca9b3ddf704feaa1e727b269fcb82be`，安装包 `ab39a45e3cdafbb08a64b8c087222a912687e45452998b9a1e1d185a7eb0860f`。原厂 BT 不变。已核对实际链接 `0x70059182 → 0x7012edde`、20 个 Clang ASan/UBSan 场景、14 个 Jim 夹具和 3 个 ELF 的 48 条读回地址与长度。主机首次 LeakSanitizer 因 ptrace 退出，按原仓库命令关闭泄漏检测后运行，不宣称通过泄漏检查。

#### 2026-12-13 首建与已建成员的更新分开验收

按用户最新顺序，上一节保留为已冻结的本地组单轮判别，取消把 B4 成功作为首建或后续 PCM 的条件。目标保持进行中。独立检查见 `execution-plan.txt` 与 `implementation-status.txt` 首段。

* 原厂首建固定方格 G、309 T。承接同一次已鉴权的双 AP 配置与 SSAP OPEN，原厂组创建、标签、成员和受保护的 B0／长 B2 应绑定当前 OPEN 代次。保留方法受理与实际 READY 的先后顺序。现有方格应用在方法应答后才创建成员，等待物理 READY 才回复方法会造成互等。309 旧固件只做条件比较，未把提案送入原生安装。须复核预约完整区间与父图、PID、CRC、时钟、安全代次和资源。空 ISO 两端安装、路径就绪、正常 RELEASE 和同组清退通过后再跑双向正式 PCM。
* 原厂 B4 单独核验已有本地成员的运行期更新。方格 T 入站组历史拒绝仍为失败。原厂更新包收发与更新生效、初次排程、媒体传输分开记录。标准建链 0x0022 与标准更新 0x0025／26 保留各自的证据。原厂私有操作码不作标准映射。

#### 2026-12-13 23121309 原生收到本地组 B4，首建与更新生效未通过

实板仅执行冻结的一轮方格 G、309 T。观察 30.020 s，源 0 s，无 START、PCM 或 IQ。控制候选 `41f65ab61`、核验器 `9b2bac22`，原始目录 `artifacts/ws63-audio/hi3372-b4-local-group-20261213/`。核验命令从仓库根执行，均不操作设备。

```sh
trial=artifacts/ws63-audio/hi3372-b4-local-group-20261213
(cd "$trial" && sha256sum -c evidence.sha256)
sha256sum -c "$trial/frozen.sha256"
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/hi3372_peer/compare_native_parent.py "$trial"
```

清单 217 项，清单本身 SHA-256 为 `c9bfc64fd033ca5a7bbeee9a223116627536dfaf369c40c3f2add6e193be4715`。核验器整轮预期退出 1，`independent.json` 的 `open.local_label_update.confirmed` 为真。

* 烧录和整区核对通过。方格 ACPU [0x2d000,0x14b000) 1,171,456 B，写前 `198cc9aef37c17a3a52b7f75786f5ad6f160ef33d86e0858a58e27f7364e64b0`，写后 `41ac3823bfb21099cc136aff8535593e33bcf93b78d8972a4c663a61a54bd078`，保留尾部 1328 B。启动后 ACPU 和原厂 BT 代码信息均与冻结值一致。309 [0x230000,0x3bd000) 1,626,112 B，写前 `fb8eadc2fe73ef0f91429ac3fd3ccc6f0375523439a21c457dca4871ff57c81d`，写后 `07fbb310c451459a9b730175c920c88dbb8a9265bd9d14964007e60afe5ef52e`。沿用 12 月 7 日 2 MHz 比较固件，应用 `81cdbb4b3572c8227c00af5dc098ca590c82ceb518bb34b720accc95b2a1a804`。精确命令和身份见 `plan.json`、`install-3372.sh`、`install-309.sh`、`observe-once.sh`，不可原地重跑。
* 保留 HSLink 权限不足及 DAP INFO 应答异常两次未写入记录。加载器启动时 PMU 调试释放报错，P2 独立确认全部 30720 B 加载器、原区比对、写入、回读和首启。309 紧接复位时首次读回 0 B，见 `precheck-309-examine/`。等待启动后只重做 AP1 读取，首尾 running，签名区和填充全部匹配。两观察器退出 0，退场后端口未占用。以上没有增加无线轮次。
* 命令与跨端 B4 收发通过。方格本地连接 1、代次 1 的 0x2811 实返 8／0x00a2，0x280f、0x2812 成功，UP 后有唯一 `080001a200` 排队和下交，API 返回 0。原始 Command Status `10280100`，Host 退休 `000100a200080000`。见 `observed-3372/native-member-hci.bin`。同目录 `b4-tx-boot-trace.log` 的 0x6aa92 只有一次命中，父 1、成员索引 2，发前 `b40000080000c8c30000`。停读 107 ms 有扰动，不能据此测时延。
* `observe/23121309.uart.bin` 显示本地代次 1、连接 0、ACB 0 的保护 0x0f00，入口顺序 B0、长 B2、B4，无忽略或溢出。B2 instant 47640。收到 `b40007080000c8c30000`，组 8、标签 0、槽 0、更新 instant 50120，除下游写入的长度外均与发前一致。不以两端连接号相等或本地计时推断。无独立 RF、ACK 或生效读回。309 记录 delegated，不能证明更新被采纳。
* 整轮失败。方格已 DOWN、Host 行清空，0x2804 原始同组完成。309 的 B0/B2 只有条件比较，stage 6、result 0、PID 0x14d55d、5 ms 相位、13+13 tick。OPEN 等待阶段 5，未安装、未排程、无子链，首错 −8。RELEASE 方法结果 `0502010c020c`，父鉴权退场 −9。309 退出时 TXPD、缓冲、队列均空，没有活动媒体 credit 周转证据。未执行正常双端清退或双向 PCM，原方向入站组拒绝 0x0b 保留。

#### 方格 G／309 T 首建安装候选

实板 B4 轮的受保护长 B2 时刻 47640，B0 双 PID 0x14d55d，预约相位 5000 µs。旧 309 只保留比较结果，`work_open` 等标准 0x22。新增显式 `--query-vendor-install` 接回同一安全所有者及原生安装，不改变默认构建。未解释的 B0 固定字段以该 bmic 的单成员 2 MHz 样本为限，其他组合明确拒绝。每个父连接仅消费一次，首个 B0 不早于实际 OPEN 排队，不借用已退休上下文。首图复查包含 30 tick 预留及前后 1 tick，保持 81／9 tick 发布门槛。

候选假设采用本端父 SED 的实时 CRC24。方格原厂构造初始化记录见 `hi3372-b0-crc-init-20261207/observed-3372/crc-init-boot-trace.log`，另轮首事件见 `hi3372-first-iob-event-sed-stride-20261207/observed-3372/first-iob-event-boot-trace.log`。前者匹配 B0 初始低 24 位，后者父子均为 0x009f03，同轮 B0 为 0x22593c。原厂 0x54c72 调用链在 0x3ebec～0x3ebf6 复制父字段。初值与父实时读回分开保留，不声称最终 RF 种子已证。

构建复现见互通工具 README。初次 SDK 在 `ws63_native_llcp.c` 条件拷贝触发 maybe-uninitialized，改为失败提前返回后初始化有界快照。r2 已链接，r3 增加退场读回。证据在 `artifacts/ws63-audio/hi3372-vendor-open-20261213/` 的 sdk-r1～r3 日志和 `build-fangge-open-309-20261213-r3/`。主机 1766 项 ASan／UBSan 通过，未开启泄漏检测。工具补入存档 nearlink_sdr 目录后 1975 项通过。r3 两条调用边已核对。此处没有安装或 READY 通过结论。

### 2026-12-13 受保护的方格 G／309 T 首次安装与退场

**实板范围**　单轮原厂控制，观察 30.0036 s，源 0 s，零 IQ。两端控制面 OPEN 和空 ISO 生命周期通过。
方格 G 的 READY 依据是同组原厂成员 UP 与 Host 行，309 T 的 READY 有效原生 RX 和双向关联均成立。
没有据此认定方格 Host 的双向 ICB 数据路径已装好。未重跑 B4，未开启 START。

**可复核身份**　目录均相对于 `artifacts/ws63-audio/`。方格用 `hi3372-vendor-open-20261213`，
309 用 `hi3372-native-install-309-20261213`。实装前方格、309 依次核对 HSLink 与 J-Link 独立序列号，
记录分别在 `owners-3372.log` 和 `owners-309.log`。方格安装脚本见前者 `install-3372.sh`，
309 见后者 `install-309.sh`。冻结观察脚本为 `observe-once.sh`，会复位两板，不作为离线复核命令。
本轮没有在无线窗口设置调度断点，方格普通启动两次实读 running，G 本次实际相位查表未采样。

|对象|身份及验证|
|---|---|
|方格 bmic|原厂签名 BT `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`，ACPU 应用 `6924dffa199a17107d741f0a247193a493de0d77e117a3832742a1e21ded6171`，ELF `d91aafd3fcf70ac240bda9b428c35d1b46cc2e415d209ac7303a37dfd1535a73`，登记提交 bf025954b。|
|方格整区|[0x2d000,0x14b000) 共 1171456 B，P2 从 `41ac3823bfb21099cc136aff8535593e33bcf93b78d8972a4c663a61a54bd078` 更换并逐字节核对至 `a3bfb1056171eddee3a6949ef1f7bb7a8ba11a376066f1458fbce6d65beb7a7a`，尾部 1488 B 保留。|
|309 r3|源 e3fd9c9ad，观察器 cb27d4119。签名 `a06a434966a3ae59c2c95bacaa7a572caabdb0637f0e04b8f7a1781a1d5e8d1c`，包 `9983540d203f52e44f2b631e480d3daf69929f419ba0bdcc970a5337aaf1907d`，ELF `450f123c462bef34844cab867bce54b5092c43954c90dfea61b290e8bc383ff7`。|
|309 整区|[0x230000,0x3be000) 共 1630208 B。前一轮整区回读与新增末扇区两次一致的读数合并成 `predecessor309/full-app.bin`，哈希 `3d96f62dfc63ce019cca6a573b4b88a4736738aac784bae1acd4e34d708a1a93`。写后逐字节核对签名和擦除填充，哈希 `db9fca48a5b9527cd8bc2440aef424451582b720b7b0ba62aaab54f754042a59`，读前读后 CPU 运行。|

**直接观察**　`observed-3372/native-{controller,member,member-hci,open}.bin` 和
`observe/23121309.uart.bin`。方格连接 1，代次 1，组 8 标签 0 槽 0，0x2811 返回 0x00a2，
0x280f 后 0x2812，原厂 UP 一次。309 同次受保护父链代次 1、ACB 0、保护 0x0f00，
仅 B0 60 B 和 B2 36 B，忽略和溢出均零。B2 instant 48440，PID 0x5badf5。三次首图复核，
首次绑定 revision 1、effective 44880、remote begin 48435、span 4000 µs，
首事件与末事件读回 `ffffffefcf7f0000e00f`。共 6 个事件，首 8 事件专项样本不足。
309 子句柄 1，RX 状态 0x8080。B0 低 24 位 0xa25096，父 SED 与子 SED 留存结果 0x002bf1。
PHY 2 MHz GFSK，14 次检查零不匹配，双向各 13 tick、预留 30 tick。未由此推定 RF 最终种子。
OPEN 响应 020201000200，RELEASE 响应 050201000200。309 终止投递和 ACK 各 1，
子保护退休、队列、TXPD、缓冲和关联归零，父链退休无故障。方格 down 1，Host 清行，
同组 0x2804 成功，资源和排程登记已退场。空 ISO 没有可验的业务 credit 周转。

**交叉核验**　原 `independent.json` 退出 1，保留 `install_record_missing_duplicate_or_irq`。
成功空通道不进入媒体和故障出口，缺少 PHY 等五行。未重复建链。仅在已退场的同次运行中，
按冻结 ELF 的 `retained-dwarf.txt`，用 `read-retained.sh` 两次读取每次 428 B 的五个软件留存区，
无复位、无停核，两份相同。它们是运行时采样的留存值，非退场后读取活动 SED。
首次离线解码漏算第二个 radio instant 末尾 2 B 对齐，保留 `retained-first-decoder-fail.json`。
按 DWARF 中 acb +48、valid +50 修正后，`retained-result.json` 九项均通过。联合结果单列，
未改原 UART 或验收器。主机互通工具 176 项通过。

```sh
a=artifacts/ws63-audio
n=$a/hi3372-native-install-309-20261213
r=$a/hi3372-vendor-open-20261213
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio
(cd "$r" && sha256sum -c evidence.sha256)
(cd "$n" && sha256sum -c evidence.sha256)
python3 "$p/compare_native_parent.py" "$n"   # 原始判据退出 1
python3 "$p/retained_install.py" "$n" "$a/build-fangge-open-309-20261213-r3/ws63-audio.elf"
```

方格证据清单 92 项 SHA-256 `8426d46df161fd1f4b9164676be397964643e535e42068a78f2f2a90bf214bf9`，
309 及联合核验 110 项 `175c583a20dc1800077722fad8fea8975fdd98fe4668ffcf222218a0e9d6e0d1`。
以前的反向入站组 0x2810 失败、首轮 B4 更新生效缺证、标准 0x0022、双向媒体及长期验收分别保留。

### bmic 头长与 309 CRC 的下一步证据边界

对固定 bmic `79ff4ed4…` 以原有分段映射重读，
`python3 tools/ws63_audio/hi3372_peer/audit_controller_open.py` 输出
`profiles.bmic.vendor_header_length`，见 `hi3372-host-path-309-20261213/static-audit.json`。
静态直证为表 0x9d6c 的 0x12811 → 0x52be0，参数检查后 0x52c0c 传 0，
0x52c0e 调 0x4952c，0x49530 保存入参，0x4954a 存入 0x11000−1023 即 0x10c01。
分配 0x494ee、额度 0x52a60/6c、准备 0x3bc0c/1e/34/3a、描述符 0x3c414/448/44a/44c、
RX 0x3f72a/772 与 0x3f7e4/7f4 都需考虑 H。若 H 仍为 0，0x3ba82 后越过 2 和 5
两支至 0x3bb5a 返回。运行期值、其他层补头及硬件行为仍待测。首批媒体只按真实字节
判定，320+4=324 和 323+4=327 均为待判别的长度假设，327 也是本次协商上限。
保留对齐及原地址恢复，不去写 P₀−2 或在接收端跳两字节。

CRC 路径先在 0x3e3ea～0x3e410 初始化，后从 0x54c72 调 0x3ebc4，
0x3ebec～0x3ebf6 复制父 SED+10..12。0x3c950～0x3c960 保留选择位。
旧 0x6371ce 属于独立初始化轮。保持实时父 CRC 策略，不固化任意一次 CRC。
旧 r3 的 observe_phy 只留最后 CRC，PHY mismatches 没有独立汇总逐次 CRC。
下一媒体候选需在正常退场也输出首次调用两侧和末次采样，明确缺失及饱和。
MIC、计数器、方向、同步字与实际空口头分别核验。

### 309 下一版 CRC 分项观测，软件验证

仅原厂安装构建在现有 SED 读回点累积 CRC24 样本，并在首次实际委托原生 START 前后
额外读取一对。记录含父代次、子 epoch、句柄、首对事件编号、首对 CRC、最后值、
样本总数、与计划不一致的样本数和饱和标记。valid 的位 0/1 分别表示前、后，两侧
编号必须匹配。diff 按采样次数统计，不能折算成错误包数。原有 matches_layout、
PHY 失败路径与门槛不变。退休的父链查询报告也会尝试输出一次，要求同代次、
子链 CLOSED、无所有权、TX／RX 关闭且处于任务上下文。没有逐事件输出。

`hi3372-host-path-309-20261213/build-crc-observe.sh` 和 `sdk-crc.log` 复现 r4 SDK 构建。
`build-fangge-open-309-20261213-r4/` 的 ELF 为
`bb20163ff29c5cab7929a39f195616c9c110e5de71b0f0cb89ee6fb6b2399c30`，
签名 `b983b3e8db5cbf6109b91993bb6dceaf6181464de205089d076f56a35c34fcea`，
FWPKG `0e79e1218ef588fc60b55509c3193c77e27143b9880654bbda700076b74b06d7`。
已核 ELF 正常出口调用边和格式字符串，未刷入 309。
ASan／UBSan 1766 项通过，泄漏检查关闭。双角色夹具仅在原生调用内改一位 CRC，
下一事件恢复并跨 65535→0，首对和中间差异仍保留且不混入 PHY 失配。
本轮方格路径实测仍固定使用此前 r3，未用 r4 补写历史证据。

### 2026-12-13 方格 G 的 Host 双向路径首轮，整轮失败

以下路径相对 `artifacts/ws63-audio/hi3372-host-path-309-20261213/`。冻结条件见
`plan.json`、`frozen.sha256`、`build-fangge-command.txt` 和 `observe-once.sh`。
方格源码 1d853efb1，观察工具 b09eecbdd，原厂 bmic 79ff4ed4…。
309 T 保持 e3fd9c9ad 对应 r3，沿用 `hi3372-native-install-309-20261213/readback309/`
原始回读。c2d01c953 的 309 CRC 观察候选仅构建，未装机。按计划 1 轮，观察
30.009791 s，媒体源 0 s，IQ、RF 解码与唯一关联各 0。未发 START。

**部署。** 方格 ELF c901013b…，签名 98a0ec54…。
`ram-loader/pmu.exit` 为 1，复位请求已发但调试释放返回 DMSTATUS 0x8e400a00。
保留该错误。另由 P2 的 `ram-loader/result.json`、`flash3372/{before-extension,before,after}.bin`
核对实际加载与逐字节写入。应用范围 [0x2d000,0x14c000)，1175552 B，
新增扇区与原备份一致，写前 d6771150…，写后 c3ae314b…，末 2544 B 保留。
`observed-3372/` 内两组 live code info 与冻结身份逐字节一致。

**核验器。** 初判 `independent.json` 报缓存指针错误。ELF 的
`hi3372_pcm_peer_cache` 为 0x6000ff78，长度 1732，原始 `peer-cache.bin`
偏移 12 为 0x6000ff8c，正好指向该对象 +20。原核验器沿用了 0x6000fdf8。
按镜像单独固定基址，保留表指针、顺序缓冲、计数和哈希校验。
见工具 README 命令及 `cache-replay.json`、`independent-cache-replay.json`。
8 项能力读取与双向交集成立，另有 0614 范围的 handle 30 读取，
原独立回复全集检查仍为 reply_evidence_incomplete。旧空 ISO 记录重放逐字节不变。

**实板分项。** 受保护父链上方格代次 1、连接 1、组 8、标签 0、成员 0x00a2。
`observed-3372/native-open.bin` 给出 OPEN 应答 020201000200、UP 1、released 0。
`host-paths.bin` 同一成员 TX 和 RX 的 0x280d 各收到 0d280100a200，
回调槽 8 分别匹配方向 0、1。撤 RX 命令 a20001，0x280e 原始完成 0e280100a200，
槽 9 身份及状态匹配，但 matched=0、pending=4、retired=0。撤 TX 没有提交。
成员 DOWN 的原始原因 0x10。原记录分不出撤销回调与成员失效的精确顺序。
309 未 READY。未确认正常 RELEASE、0x2804、父链退休与完整资源回收，
整轮保留 native_auth_retirement_unverified。已确认的两项建路不能代替双端通道或 PCM 验收。

**方格撤销竞态修订。** v1 的原始 260 B 快照显示唯一撤 RX 回调，未超时、无冲突且
pending=4。对照 1d853efb1 的 path_request，在该次 owner 取完成前没有通过成员复核。
回调现场当时是否有效无证据。新候选对槽 9 保留当时的成员身份核查结果。
仅同一代次、连接、组、标签、句柄、方向、原始提交与完成全部匹配，
且撤销时活跃、随后仅一次 DOWN、原成员行已清，才允许结算已获确认的撤销。
DOWN 不代替其他方向的完成，超时、旧代次、行复用及不完整结果继续阻止清退。

离线证据见 `hi3372-host-path-guard-20261213/`。构建命令 `build-fangge.sh`，
ELF dacae403…，签名 bdc600c3…，SDK 构建成功。工具 README 的 check_host_paths.sh
用实际 owner 与模拟原厂调用跑 22 个路径、两种配置各 8 个成员场景，见
`path-tests.log`、`path-tests/*.json`。7 项解码测试通过，v1 旧记录结论不变。
这些测试未触及实板。特别是 down-after-rx 场景，RX 单项结算，整轮仍拒绝退休。

**309 最后一次预检。** 同一 Host 建撤轮次的 `retained-dwarf.txt` 核对 r3 ELF
450f123c… 中的通道地址及各对象偏移。初次入口错找本轮的烧录记录，尚未访问设备。
`read-retained-source.sh` 改按原部署核对身份。未复位或停核，连续两次 AP1 各读
448 B，逐字节相同。原生 B2 的偏移 6..9 为 48 c6 00 00，instant=50760。
`retained-failure.json` 的四项关联成立，最后一次预检序号 139，父 remote_tick=50800。
30 位向前差为 0x3fffffd8，超过 8000，audio_radio_project 返回 AUDIO_E_ARGUMENT。
这表示父采样已经晚 40 tick（5 ms），不能据此推算实际 Host 等待或上一次发布余量。
计划仍保留前一次序号 138，而 build 已被新一轮构造初始化，当前无安装、排程或密钥消费。
三次预检和四次图复核不足以分辨首次为何退回。失败证据目录 `evidence.sha256`
共 204 项，清单 SHA-256 为 497ff981a29714640a9948ee74ad6aecab3ef12059acb8c70cf27018d8e1e439。

**309 首次返回观测。** 仅 vendor 安装构建，每通道至多 64 B，新代次清除。
只在 start_into 首次非成功时留存，既有任务退出位置输出 QUERY_VENDOR_FIRST_START
和 QUERY_VENDOR_FIRST_GUARD。父采样差与发布锁存的 lead 分开。保留原有时钟、
父图、81/9 tick 门槛、资源与安全检查。无新增活动流输出。见
`hi3372-host-path-guard-20261213/{build-309.sh,host-tests.log,retained-tests.log}`。
主机 clang ASan/UBSan（detect_leaks=0）1767 项及 3 项留存解码测试通过，
r3 空 ISO 联合结果重放逐字节不变。r5 ELF 8e2996f1…，签名 33dfb610…，
FWPKG 20044a7b…。SDK 构建通过，不将模型中注入的前两次 LEAD 拒绝当作实板结论。

### 2026-12-13 双端故障判别轮次冻结

`hi3372-host-path-guard-20261213/plan.json`，源码 96bfef35（方格路径）与
6b1a28e4（309 首次拒绝）。同一对方格 G／309 T，新增路径 v2 及首次发布记录，
固定一次 30 s 控制观察、0 重试、源 0 s、无 IQ。不另测 B0/B2 或 B4。
仍为 2 MHz、13+13 tick，原缓存、r1、credit、2 ms 门槛和安全检查不变。
验收双端安装与 READY、首次调用前后的 CRC、同成员 0x280d/0x280e 双向独立回执、
正常 RELEASE、同组成员及父链退休。出现故障保留现场，不据 reset 判通过。

上一轮双方父连接已经实际断开，309 的子链未安装、无在途项，方格同成员 DOWN、
撤 TX 未提交，组未销毁。保存旧代次后只经原厂整芯片复位与下载器做诊断恢复，
不用调试器改运行中对象或在旧代次复用资源。方格 287 扇区不扩区，恢复包与前任
安装包逐字节相同，末 2192 B 保留。309 仅 [0x230000,0x3be000)，
`predecessor309/full-app.bin` 已在线只读并逐字节匹配 r3。新旧各 17 项方格记录均按
各自 ELF 核对。190 项 peer 工具测试与 13 项 coupler_rf 测试通过。此处只记部署前检查。

### 2026-12-13 实板结果，双向 Host 路径建立、撤销和清退通过

固定方格 G 和 23121309 T。仅执行 `hi3372-host-path-guard-20261213/` 的
`plan.json` 一轮，控制观察 30.013295 s，媒体源 0 s，IQ 采样、RF CRC 解码和同包
关联均为 0。两端退出码 0，清退后检查调试器和串口无占用。设备保留本轮控制固件。
本轮没有复测 B4、标准 0x0022 或单独的 B0/B2。未触发上一轮的首次拒绝与撤销后
成员 DOWN 交错，不据此关闭旧失败、归因为固定时序或认定修复了偶发故障。

| 边界 | 同轮证据和结论 |
|---|---|
| 部署 | 1a0c006d 固定镜像和工具。方格 `ram-loader/pmu.exit` 仍为 1，调试释放异常保留。P2 独立确认 30720 B 加载器及 5a a5。末扇区和整区前任核对通过。写后 [0x2d000,0x14c000) 共 1175552 B，与签名及保留尾部逐字节一致，SHA-256 75d524f047f89b25140e422f9a5528b014d3172d6003c1cced21fed6ed5c93a6。首启三个记录未初始化、MCPU running。309 写前 db9fca48…，写后 [0x230000,0x3be000) 共 1630208 B，1629888 B 正文及 320 B FF 匹配，SHA-256 f23beab8497bda39118c6e36cf05e26a764f36efcf1b89c0ebca60e272cd2e87。 |
| 正常 OPEN | `observed-3372/native-open.bin` 方法 17 应答 020201000200。方格连接 1、集合 8、标签 0、成员 0x00a2 UP，309 ACB 0、子句柄 1、关联掩码 3、TX/RX 均 1，状态 0x8080。同一鉴权父链受保护入口记录 B0 与 36 B B2，PID 0x73d833、instant 47800。不能把两端句柄当同一编号。 |
| 首事件 | `observe/23121309.uart.bin` 中首次预检成功，参考 133。发布后锁存 lead 148 tick，未出现首次拒绝。309 首次预约远端从 47795 开始，跨度 4000 µs。共 10 个原生事件，首 8 和末次的选图与读回均为 ffffffefffffffefff0f，revision 1、effective 45040、无切换或溢出。独立核对见 `independent-map.json`。 |
| CRC | B0 低 24 位 e61b1e，309 采用父值 0019c7。事件 0 的原生调用前后和最新子 SED 读回均为 0019c7，24 次检查、差异 0、未饱和。仅本机观察，不能证明 RF 或 MIC。 |
| Host | `observed-3372/host-paths.bin` v2 同代同成员，TX→RX 建路各有 0d280100a200，撤 RX→TX 各有 0e280100a200。四个方向/操作与原厂回调逐项对应，两个撤销回调的 removal_phase 均为 1。pending=0、conflicts=0、retired=1。 |
| 正常退场 | RELEASE 原始响应 050201000200，成员 DOWN、host_clear=1，组 8 的 0x2804 原始完成 0428010008。309 term_ack=1，关联、队列、在途项、TXPD、缓冲归零，子安全上下文已退休，父鉴权 fault=0。没有媒体提交，不判媒体 credit 周转、0xa4 交付、端到端时延或持续稳定性。 |

复现为仓库根目录下的只读命令。SDK 构建脚本和实板操作脚本只供核对本次条件。
4a21edbc 的隔离 START 适配没有装入两端，不能按观察时的 Git HEAD 归入本轮固件。

```sh
p=tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-host-path-guard-20261213
export PYTHONPATH=tools/ws63_audio:$p
(cd "$d" && sha256sum -c --quiet evidence.sha256)
python3 "$p/compare_native_parent.py" "$d" | cmp - "$d/independent.json"
python3 "$d/check-result.py" | cmp - "$d/independent-map.json"
```

整轮核验结果 `native_open_and_release_verified`，SHA-256
db37e6952c3e8af6fb13a0906edd62684a740733ad1fe6e71411466480dc0a7c。
清单 236 项，SHA-256 9e32698054ab5f5caa5072addcb537887e405cf0360bbbf9dfa5a704c7ec118b。

### 同一父代次的反向控制发现，309 T 端

在已通过的路径版基础上新增显式选项 `--query-peer-control`。原候选只需
0614/106f 对端音源身份，不能把实例 29 当作音宿 AP 或方法句柄。新入口在
已有 AP1 配置、父鉴权和加密检查后，复用本次主服务查询返回的 0605 和
0614 两个区间。在触发方格下一步的 106f 读请求前，依次通过同一个原生
SSAP binding 发现 1017 方法和 1018 事件。两次发现共用原查询的 2 秒期限。
禁止重叠区间、重复服务、方法与事件共用句柄、错误类别和陈旧代次。
注册对端事件失败时不保留新媒体身份。未发 START，也未推定音宿 AP 编号。

主机与构建证据保存在 `artifacts/ws63-audio/hi3372-reverse-control-20261213/`。
`host-full.log` 的 1775 项 ASan/UBSan 测试通过，其中新增 8 个反向控制分支，
`host-cli.log` 12 项通过。测试使用真实目录和属性代码，SDK 的发现与回调是夹具。
按 `build-309.sh` 的参数更换输出名可复现。实际 SDK 产物位于
`artifacts/ws63-audio/build-fangge-control-309-20261213-r1/`。
`query-responder-link-audit.json` 记录最终指令中查询到目录、控制到绑定、
绑定到事件注册三条调用。其旧条目 `audio_ws63_host_attach=true` 表示验证
**没有**直接挂接媒体，不能解释为已经挂接。ELF SHA-256
`139b6b5e1ae268c7754c4cbc4b55d63bf5b8af05e57eb0e66444f3fc20ca7ca9`，
签名 `33038017fa95b6bf3893c2fb9f1c997e6e4f0911185dedc05fbe918c612ad381`，
FWPKG `76fee339e24bf1ebb7d4e77b57e62478b9d8f968d1cec647db5ddc02f6c7dc89`。
签名长度 1631040 B，超过上一轮读回区 832 B，不可沿用上一轮区间。
本候选尚未烧录。实板仍以此前受保护路径的结果为准。

### 方格 G 的单一服务端与方法路由

309 的反向控制发现提交为 `40b5073b`。方格 G 对应构建使用
`hi3372-reverse-control-20261213/build-control.sh`，路径均相对
`artifacts/ws63-audio/`。首次失败保留在同目录 `fangge/build.log` 第 498 行，
宏晚于受保护头文件，缺少鉴权函数声明。按各源文件对应头文件之前注入宏后，
`fangge-control/build.log` 和 `sign.log` 通过。目标 demo_bmic_rx，原厂
libbth_gle 为 b770a1dc…，bmic 为 79ff4ed4…，完整身份见同目录 manifest.json。

* 静态依据为原厂 ssf_ssaps.c.obj 的 service_instance_init 和原生
  btsrv_handle_ssaps_msg 分派。生命周期回调与方法路由分开，方法回调表的
  第四个函数指针接收原生 server、conn 及借用请求。按实际句柄注册范围，
  在提交方法响应前复核同一已鉴权连接。没有注册第二个 SSAP server。
* 该次最终 ELF 的 `final-methods.asm` 中，7005b3e6 和 7005b424 分别添加
  方法和事件，7005b52e 注册句柄范围，7005b53c 启动服务。7005b936 调用
  原厂响应函数。静态调用存在不能代表运行时启动或远端接收。
* 主机 `control-tests.log` 覆盖原路径、新发布路径和 14 个连接场景，
  SDK 与协议对端用夹具。此构建尚未发布本地 AP，保持真实无 AP 拒绝，
  不执行媒体启动。不能直接使用隔离 SSF 版 START 回复。
* ELF SHA-256 `4b497e6d1d0ee4b3f32b2516f90f17011eb6144855da672f43d326081618d062`，
  签名 `3d09125871b937fcfccc4e556a81ebcb53901513037db9f4de226dc06f88fe3b`，
  1177056 B。比实板上次整区长 1504 B。本版不烧录，不重演空 ISO。
  后续可部署版本必须以最终镜像重算两板区间和保留尾部，核对设备前像。

### 309 T 进一步确认 0605 音宿

启用反向控制时，必须在同一连接的 0605 真实句柄区间中发现且只发现一个
可读 1016。309 在 106f 之前串行读取 1016。只有完整、未配置的 2 组 AP2
才允许此固定配置进入媒体源身份读取。组 2 是本轮 AP 属性组，与 IOB 的
组 8、成员和媒体实例分别取值。用于反向操作的 AP 来自本轮回读。旧
`--query-peer-source` 不要求新增查询。此处仅确认固定对端的 AP 身份，
尚未发现方格完整的 0606 能力。

在 `artifacts/ws63-audio/hi3372-local-ap-20261213/` 保留 `host-full.log`
和 `build-309.sh`、`build-309.sha256`。Clang ASan/UBSan 1794 项通过，
含 27 项反向发现测试。独立 GCC 初试停在原有 audio_ssap.c:339 的
-Wconversion，本次不改该处。按上节选项构建的
`build-fangge-ap-309-20261213-r1/linked.asm` 在 0x2693ba 取真实目录，
0x26951a 解码 AP，0x26c132 绑定前获取音宿。签名 1631808 B，
SHA-256 `79a27114038e1d00677887901787b334faa80b7023327e587afe9a227897d63c`。
SDK 构建通过，尚无这两个新增读取阶段的板端结果。

### 方格 G 动态 AP 与活动成员绑定

承接 309 `3c2e3af3`。下列结论为 SDK 调用链和主机夹具结果。上次实板
`0e6ba892` 的 Host 建撤结论不外推到新 AP 或媒体逻辑。

* 原厂接口依据为 demo_bmic_rx 的 libbth_gle b770a1dc…。
  `gle_ssap_server.c.obj:ssaps_read_rsp_data+0x7e` 检查授权位，原生读回调
  只携带请求及句柄。授权读由应用核对父代次、鉴权事件、服务、连接、
  返回句柄及两个回复标志，调用 `ssaps_send_response`。其参数 RV32 为
  12 B，request/status/length/value 在 0/2/4/8，+0x92 复制数据。
  原先 0614 不走此路径，避免重复响应。正常读时 309 先见 1016 的
  未配置属性 02 02 00 00，之后才读 106f。此顺序是新软件期望，实板待核。
* `peer_configure.c` 在对端两次成功应答后分别保留已提交的 CONFIGURE。
  对端源映射本地宿，对端宿映射本地源，改本地 AP 寻址，保留协商参数和
  真实媒体实例。复用 `audio_as_owner` 进行本地准入，不能当作空口应答。
  `peer_local_audio.c` 仅在两项配置、媒体、组槽及权限都核准后一起发布，
  读回调只复制固定快照。AP 已配置与通道已关联分别记录。
* `hi3372_peer_iso_paths_current` 分别从 SDK 复核 TX、RX 句柄，再在锁内复核
  连接、组、成员行、方向和未决操作。正常清除以撤销两条路径、对端 RELEASE
  成功和成员清退为前提。52 B 记录中的 associated 保留曾成功关联的掩码，
  published 与 retired 分别表示当前公开和本地退场。组清退独立核对。
* `artifacts/ws63-audio/hi3372-local-ap-20261213/` 的 `guards.log` 覆盖发布、
  14 个连接场景与 10 个配置和通道场景。配置调用、AP 编解码和所有者是真实
  C 代码，SDK 和对端是夹具。`paths.log` 另核 22 个路径与 16 个成员场景，
  `peer-tests.log` 190 项通过。`build-guard.sh` 按脚本替换输出名可重现。
  `fangge-guard/manifest.json` 的 23 项适配源码和 4 项构建输出逐项复核。
  `final-association.asm` 中 7005909a/700594d8 接两方向，70059722 配置
  路径，7005972a 本机关联，70059740 拆路，70059754 成员清退，70059766
  本地释放。ELF SHA-256 `ac1fec4e06132f5b4da4e8f8c0ec3573eb2f08b9fb89c1736e2304c742fb9fd8`。
  签名 1185904 B，SHA-256 `d520c968714b94efefd69148460d586468b3347adb6921299537abbd19c7234c`。
* 未部署。新入口仍在验证双向 START 前保持媒体禁用。当前已知 AP 的方法
  返回 0x0c，未知 AP 返回 0x04。不能把 `hi3372_peer_run_open` 中的路径
  建立直接当作 START。接下来须将原生方法请求在有效期内复制给同一应用任务，
  实际绑定 0xa4 接收路径后才回复，音源还需对端真实 START 响应。

### 2026-12-13 双向媒体候选，尚待独立实板结果

基于 0fe76dbe4 的同一原厂成员和已鉴权方法，新增 `--native-media`。
保持 0x2811、成员创建、实时父 CRC 和 0x280d/0x280e 所有者。实链标识复查到
组、槽和成员句柄，不能用 SSF 设备编号替换原厂连接号。首个反向 START 的
原始方法和请求号只保存在一个有界槽。ICB 立即拒绝错误成员、分片、时间戳、
状态和长度。接收视图只借用至回调返回。STOP 等待回调、尾帧和本地额度，
实际撤销、成员 DOWN 及最终 RELEASE 仍单独验收。未确认逐包 ACK。

证据根目录为 artifacts/ws63-audio/hi3372-native-media-20261213。
build-fangge.sh、fangge/manifest.json 对应 ELF 5de888cd…，签名
40540d94e2350bdb0084404d8cc3ae05135926c02905dbfb4a4c64aefc303c6b。
guards.log 的 11 个组合场景使用真实 C owner、ICB wrapper、逐字节校验和消费，
对端、时钟、传输、成员查询和 credit 使用夹具，另见 paths.log。无线上封装结论。

### 2026-12-13 媒体 r1 固定一次，部署前判据

同目录 hi3372-native-media-20261213/plan.json 固定 2313639a 方格 G、58a7601d
309 T。只允许一次 30 秒观察，不追加重试，不启用 IQ 或活动期停点。名义 300 帧每方向，
同一已鉴权父链、双 AP 配置、双端 OPEN 和实际双路径后做双向 START。按内容索引、DLI
身份和真实回调对账，清洁窗口要求各 300 帧、无错、漏、补零、重复或取消。消费与
时延另判。验收 STOP、RELEASE、清退与额度，保留首个失败和所有缺证。
不把 3 秒写入实测时长。24 项留存对象见 layout-check.log。24 包含控制与媒体，
旧控制固件仍只查原 17 项。原厂 Loader 使用 P2，核对 0x14c000 起新增五扇区，
再独立核验 [0x2d000,0x151000) 整区。核对失败禁止下交写入，保留末尾 2720 B。
309 先读回 [0x230000,0x3c2000) 与上轮及原始尾部比对，写后校验签名和 FF。
已生成恢复包，见 verified-pack/manifest.json 和 predecessor309/result.json。

#### 方格应用部署实板结果

`8217c742` 的身份及区间检查实际执行。P2 原厂 loader 30,720 B，握手完成
5a a5，新增 20,480 B 的独立 B4 导出与整区前像一致，先核验再发 D2。
`flash3372/events.jsonl` 中前像 SHA-256
186de9e71651bd4d2fc4257e1e4bb4417849f08b691a37ee56e2a4214751e025。
写后 1,196,032 B 逐字节相等，SHA-256
35385d69628f8d917504bbd9ab07ab5b2d72af4aa893e8d7b78fc61b84001dae，
签名应用之后 2,720 B 完整保留。前驱恢复包在 verified-pack/restore.fwpkg。
这里的 loader B4 是读 Flash，与无线运行期 B4 无关。

`ram-loader/pmu.log` 中复位已发出，调试释放 MCPU restore 失败，退出 1。
单独保留此项失败。未因此追加复位。另据本次 P2 成功握手、整区读回、
`first-boot/result.json` 和 `hi3372-boot-records/records.log`，已确认正常启动、
实际 ACPU/BT code info 与固定签名匹配、首次扫描完成。采样退出 allrunning=1。
部署后成员、双向路径、媒体及首次 ICB 未启动。以上均早于互联观察窗口。

#### 309 媒体应用部署实板结果

J-Link 23121309，026300000309，`predecessor309/full-app.bin` 整区
b635c137c28bb82008c76d266a2cd5bf9b605e98c0a714da8a8e022cb246d9ec。
原有 0x18e000 B 与上轮整区相等。余下 0x4000 B 与 11 月 25 日历史应用备份逐字节一致。
使用 `install-309.sh`，复位、串口烧录退出均为 0，见 flash309/metadata.json。
AP1 核验 [0x230000,0x3c2000) 1,646,592 B，签名应用 1,643,392 B 与 FF 填充
3,200 B 一致。写后 SHA-256 7ae4d9013f38f36faa0e5f24d9dbc41cacb7e4c943bc53f3ccc194916ed55432。
`readback309/result.json` 与 openocd.log 记录读取前后主核运行。部署通过尚未证明建链。

### 方格 G 与 23121309 T 首次双向媒体窗口，2026-12-13

实板证据根目录 `artifacts/ws63-audio/hi3372-native-media-20261213/`。
源码为方格 2313639a、309 58a7601d，部署计划 8217c742，观察器 5d177c90。
`plan.json` 固定双方镜像、原厂 Controller、地址与整区读回哈希。两端已安装，
开始前检查见 `frozen-check-control.log`。仅一次，标称每向 300 帧、320 B/10 ms，
主机观察 30.012196 s，均未跑满 3 s。未采 RF，未触发额外试验。B4 无首建门槛。

| 检查点 | 判定 | 同轮直接证据 |
|---|---|---|
| 鉴权、两个 AP 的配置 | 通过 | `independent.json` 的 protected、duplex_configure_replies_verified；309 延后回答 AP2，确认 01010200 |
| OPEN 和实际路径建立 | 通过 | `observed-3372/native-open.bin` 的 020201000200、成员 UP。方格连接与代次 1，组 8、标签 0、成员 0x00a2，`host-paths.bin` 两方向 SET 完成。309 UART 的 SERVICE_CHANNEL_READY 关联 3、收发均 1，子句柄 1 |
| 两方向 START | 通过 | `observe/23121309.uart.bin` 的方法 17 和 22 分别出现 030102、03010200，配合 `media-methods.bin`、`media-control.bin`、`local-audio.bin` 的请求、执行与回复；同一成员已绑定且 streaming=3 |
| 正式 RX 与数字消费 | 失败 | 两端正式应用回调、消费、补零均 0。无首帧预缓冲，无法评价内容差错率、重复率、按时率或跨端时延 |
| 正常 STOP 与 RELEASE | 失败 | 方格 STOP 无回复，本地停止未完成，未走正常 RELEASE。`native-member.json` DOWN reason=16、host_clear=0，`native-group.json` removes=0。两方向 REMOVE 与同组 0x2804 未证实完成 |
| 309 故障退休 | 通过 | TX_LEDGER 提交、装载、归还、收取各 99，取消与过期均 0，free=2。SERVICE_CHANNEL_FAULT_RETIRED 原生、TXPD、缓冲与队列归零，REARM_RETIRED 公开池均 0，credit=2 |
| 方格最终额度、ICB 统计 | 证据不足 | 初始 16。未完成 local_stop 及 local_quiet，终态字段无有效采样。停止请求在父链失效时可以在写返回槽前退出，rc=0 不能证明下交 |
| 正式空口头、MIC、逐包身份、互通认证 | 未执行 | E310 采样、独立 CRC 解码、同包关联均 0。没有可确认的媒体期 H 或首个匹配 ICB |

**源时段**。仅在各板自己的微秒域计算。方格 `media.bin` 的循环 211004～1512567，
实际生成 211578～1512438。TX 位图 0～128 全部受理，生成 130、expired=1，
末次生成距基准 1301434 µs，超过索引 129 的 1300000 µs 截点，未提交。
309 的 FAULT_SOURCE_RUN 索引 0～98，8762572～9741451，首末相距 978879 µs，
停止观察 9790963。两端均未完成目标源。不能把未生成、过期、未见回调合并为空口丢包。
309 的 tx_error=99，启动样本 result=-14 仍按 UNCONFIRMED 处理。

**第一处可见断点**。309 共 136 个正常调度事件。QUERY_VENDOR_CRC 在首前、首后
与末次均为实时父值 0x002747，278 次检查 diff=0。RX_NATIVE 有 136 个描述符，
130 个掩码异常。0x8001、0x8010、0x8008 分别为 75、49、6 次。RX_CUSTODY
offered=0、RX_SERVICE seen=0、RX_PERIODIC accepted=0。CORE_FAULT 的 origin=1，
9750752−8743524=1007228 µs，末次接收基准仍为进流时刻，触发无接收看门狗 -8。
无法据此认定 Host 迟到、CRC 错、MIC 错或特定方向的空口原因。方格
`first-icb.bin` 全零仅表示无绑定后匹配句柄的首包记录，不能排除其他句柄或更早的包。

**指令与条件推断**。309 最终 ELF 的 `native-descriptor.asm` 在 0x34654a 调
`native-length.asm` 的 0x3422e8，取 RXPD+26 半字右移 5 位，非零且接收 MIC
启用时减 4。0x34654e 遇零走释放，否则 0x34655a 进入内容处理。入口再次查绑定，
不再拥有也可直接释放。状态有效的 6 个描述符未记录原始长度，无法追认成媒体。
按同代次、子 SED 持续可读及首四次错误采样有效的前提，错误序位 2、4、6、10，
第 10～136 个描述符均为异常。第 10 个对应事件 9，早于本板首次装载 320 B 的
事件 13。该推断不能确定方格首个实际发送事件或丢失 127 帧。下一取证点为状态
通过时的原始长度、内容分派及绑定，方格故障时的 ICB/额度与同成员实际发送配置。

**复核**。以下命令只读，两个验收器均预期退出 1。最初的 `independent.json`
保留 native_auth_retirement_unverified，OPEN 总判据含清退，仍为
host_path_or_member_evidence_missing。`media-result.json` 保留原 FAIL。
`frozen-replay.log` 复核 55 项，仅历史分析器使用从 5d177c90 取出的
`frozen-media_evidence.py`，两份原输出逐字节相同。`media-availability.json`
为新增故障归因和采样有效性，主机 `peer-after-fault.log` 208 项通过。
证据清单 343 项，清单 SHA-256 为
`0ac06062617a97b59a8366c25e8799c5445a5168d2ad064d02daf7b98bec3238`。
退出后 `owners-after-window.log` 未见调试器与串口占用，不等于 Controller 资源清退。

```sh
E=artifacts/ws63-audio/hi3372-native-media-20261213
P=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$P
(cd "$E" && sha256sum -c --quiet evidence.sha256)
python3 "$P/compare_native_parent.py" "$E"
python3 "$P/media_evidence.py" "$E"
python3 -m unittest discover -s "$P" -p 'test_*.py'
```

#### 309 接收描述符边界，软件候选

基于 6e9e6784，仅 `--query-media`。两槽各保留一份绑定 cookie 和有界计数。
现有 valid 判定内读一次 RXPD+26 的高 11 位，分为 0、1～3、4、>4 和首个 >4 的
原值与本地事件号。仅在原生解析器调用期间，按同一环境、cookie、索引、事件匹配
内容入口。forwarded 表示已向原有接收函数传递，unowned 表示入口失去所有权，
no_content 表示未见对应调用。重入、计数饱和或事件冲突使观察不可信。描述符
仍由原路径释放，返回后不读 EM。退休后的任务一次输出 RX_BOUNDARY。
只读工具要求相同代次、单次绑定、两项求和均等于 valid 且交接数等于 offered；
该检查独立于交付。此版不能由长度 4 推断 MIC 或由长度 324 推断 320 B 音频。

证据在 `artifacts/ws63-audio/hi3372-media-rx-boundary-20261213/`。首次 SDK
链接缺 ws63_native_iob_rx_boundary_read，媒体定义只传到 app。针对性补到
ws63_native_iob.c，服务夹具显式返回不支持。最初冲突测试向原本只收事件 7
的正常回调送入事件 8 触发断言，改在失去所有权的夹具验证冲突，保留正常回调校验。
主机 CTest 1805/1805（ASan/UBSan，关闭泄漏检测），工具 209/209，
旧媒体故障重放逐字节一致。C 夹具运行两个真实 ISR 包装和任务交付，原厂分派与
长度返回由夹具给定。复现命令为在仓库根执行 `bash artifacts/ws63-audio/hi3372-media-rx-boundary-20261213/build-linked.sh`
（使用新输出名避免覆盖历史结果）。构建目录
`build-fangge-media-309-rx-boundary-20261213-linked`，签名 SHA-256
`92f09c83dd049f84cdc2b535239be1be9d9002e4f223ad42a899d46383b16f70`。
仅构建，未烧录、未开新窗口，原始媒体 FAIL 不变。

#### 原厂长度函数实际返回值，软件候选

在 ecd4b78f 上，仅受保护的 `--query-media` 构建对已固定哈希的 Controller
副本中 `evt_task_gle_iob.c.obj` 的单一未定义引用做链接重定向。仅接受
`.text.evt_task_gle_iob_process_rx_desc_isr+0x128` 的一个 R_RISCV_CALL。
原厂归档不变，ACB、IMB 和接收层后续长度复核仍直连原函数。
最终 ELF 中 0x346aaa 调 0x27d756，0x27d75c 调真实 0x342848 一次，
原值返回至 0x346aae 判零，非零经 0x346aba 到内容入口。详
`controller-overlay/query-rx-length.json`、`query-responder-link-audit.json` 和
`linked.asm`。不额外查询 MIC，不改接收判定或释放。观测函数编译静态帧 16 B，
两个接收包装为 48/32 B，未测整链栈峰值和时序扰动。

任务退场后输出 RX_LENGTH。仅对同 cookie、代次、句柄的有效描述符，区分未查询、
实际返回零及非零。分别记录不变、少四字节、其他差值和首个查询、非零返回的本地事件。
差值仅表示函数结果。身份或计数不闭合时不可判为已证实。原版缺这两行，不能补推。
当前无逐事件实际 RF 信道读回；不从 map 推算实际发射。方格仍需同一成员的 H、
带载 TXPD/事件、完成、0xa4 入口及故障时 credit 有效快照。

SDK 构建目录 `artifacts/ws63-audio/build-fangge-media-309-rx-length-20261213/`。
ELF SHA-256 `316c038a4ba830a0daa911503be9c2f8377ab6a3717bc2c65228ce414c816827`，
签名应用 `27312022e33808f403fb6a3228d6a61d524e364739805877d8094e78112b96e3`，
FWPKG `eb65a37a9870e37b961bf441b25a6b6c6bdf146655b14ae850d0109785e2b749`。
复现沿用 `hi3372-media-rx-boundary-20261213/build-length.sh` 参数和新输出名。
同目录 host-length.log 1805/1805、peer-length.log 209/209、control-length.log 15/15。
原生长度和分派在主机为夹具，含无查询、0→0、4→0、324→320、327→323；
仅 SDK 验证所链接指令，未烧录。原窗口 343 项清单仍匹配，失败重放不变。

#### 方格 G 故障时的 ICB 入口和额度，2026-12-13

原轮 ELF `5de888cd…` 的 gle_tx_icb_data_num_get 在 0x7011d418，
0x7011d420 的 lbu 读取 0x60004fb5，等于 g_gle_tx_data_config+5。
peer_configure.c 调用 STOP 后任一端失败即返回，路径撤销和 local_quiet 未执行。
旧 media v1 的 counts 和 final_credit 只有在 quiet 时才写。首个匹配头为空不能
排除其他成员、未绑定或容器过短。旧 FAIL 不补值，不据此认定未下交或资源泄漏。

本次只补取证。peer_local_audio.c 在源关联、双向循环退出、本地 STOP 返回及
对端 STOP 调用返回四处读取同一代次和成员。调用返回可能是失去父链后的提前退出。
本地时钟读取在加锁前；锁内保存当时的授权状态、全局额度、实际绑定、借用数、
停止标记和计数。未在 DOWN 后重新借用路径。pcm_sdu.c 按本次启动累计入口，
区分容器无成员字段、无绑定、其他成员和匹配。匹配仍需核验 PB、TS、状态、长度
和正式回调。只在已有绑定时解释成员计数。已有消费和 fsm_free 顺序不变。
溢出、身份冲突、计数不闭合或槽缺失均不得判为完整；四个槽齐全也不能替代退休。

基于 06e80809，证据在 `artifacts/ws63-audio/hi3372-media-exit-20261213/`。
复现使用 build.sh 中的参数、更换输出目录，离线命令见 hi3372_peer/README.md。
清单 196 项，SHA-256 `4eb9949a66766e004eeb04e6033f3b1791637b006de3e21a53d277de06f329f3`。

* 主机 checked.log 的 13 个媒体场景运行实际 C 及解码器，时钟、链路、额度和
  SDK 为夹具。i 为额度耗尽且 STOP 未完成，k 为 300 个模拟交接后无远端 STOP
  应答，l 为首帧后 DOWN，m 含未绑定、错成员、非法容器和停止后匹配。另有
  38 个路径场景、独立 SDU 所有权测试及 211 项 Python 测试通过。
  replay.exit 仍为 1，replay.json 与原 media-availability.json 逐字节相同。
* SDK demo_bmic_rx 构建成功。26 项源输入、5 份 SDK 库和镜像及签名主体已复核。
  ELF `d5435937981cb7e77e301ad3794ec3a6174ef76af3fa5b7433935c3991a9f29c`，
  签名应用 `a1eff3cc9440b23816c2fec2f0f591b8a7e4c903130334b97e2ea99c1058d16e`。
  media-fsm.log 保留 SSF 检查要求设备 ID 查询的失败。该配置按连接、组、槽和
  成员检查，沿用已鉴权的原生路径。link-native.json 核对 0xa4 包装 0x70058642、
  原厂 0xa5、发送和释放调用及记录布局，旧 ELF 被拒绝。boundary.asm 中 0x7011d5b0
  仍读同一全局字节。以上仅为静态证据。
* 未烧录、未新增 PCM 或 RF 窗口。旧布局不适用，须绑定最终 ELF、双端镜像及
  新读回范围后再冻结实板窗口。首个实际带载发送、H、事件身份和异常清退尚未证实。

#### 方格首个同成员 0xa4 下交，2026-12-13

在 e4245db3 上沿用 peer_iso_group.c 现有 hci_data_send 包装，按当前授权、
代次、父连接、集合、标签、真实成员及已就绪路径选择首个匹配 0xa4。单槽
保留最多 329 B，超长标截断。记录此前缺句柄、无有效归属或其他成员的次数。
先认领，再在锁外复制，调用原厂函数一次，返回后只访问自有记录。没有追加发送、
改头、调整接收或改变 credit。只记录首个匹配包，包括长度错误或下交失败的包。

证据目录 `artifacts/ws63-audio/hi3372-media-tx-icb-20261213/`。使用
build-publish.sh 参数和全新输出目录复现。321 项 evidence.sha256 的 SHA-256 为
`fa867e999de6e840c5122413d5b7baceef8097a1b8b1656b9bb8d5fd663f5e48`。
保留初版 host-tx.asm 中先写 returned 后写 rc 的顺序；中间 ordered/build.log
第 577 行，BiSheng 报告目标没有可用的 4 字节无锁原子存储，按 -Werror 中止。
最终版 publish/ 用发布屏障，未关闭诊断。签名主体与原始应用完全相同，
26 项源输入和 5 项 SDK 依赖见 identity.json 及 publish/manifest.json。

| 最终软件候选 | SHA-256 |
|---|---|
| 方格 ELF | `6dc746f71a6e528ed50cf4b4021dc7174af38d21ba224c6d3bea477e092759c4` |
| 方格签名应用 1,194,080 B | `26642d3316a2b9d0d412ba46d716b467f5b6f1ad8c2ed71349558f79ee16ba26` |
| 309 RX_LENGTH ELF，未重建 | `316c038a4ba830a0daa911503be9c2f8377ab6a3717bc2c65228ce414c816827` |

**指令核对。** publish-host-tx.asm 的 0x7011e01e 装入 164，0x7011e068
经 0x7011d9dc 到包装。0x7005afc6 调实际 hci_data_send，0x7005afda、
0x7005afde、0x7005afe2 依次写返回码、fence rw,w、写有效标记。
0x7011e06c 调 gle_tx_icb_num_sub，不以其作为发送完成。publish-link.json
给出 TX 槽 0x6000b7b0 和四阶段记录 0x6000e8c0。保留旧布局校验，
要求新 TX 槽时明确拒绝前一版 ELF。新旧地址不可混用。

**主机结果。** 40 项路径/发送场景、13 项媒体场景、214 项 Python 测试通过。
paths-publish/tx-ok.json 和 tx-drop-remove.json 的 C 夹具记录传输返回 0 和 19，
成员 0x105 为夹具值。分别核对类型、句柄、PB、TS、长度、序号、320 字节斜坡
与首次记录不可覆盖。329 是本地 1+4+4+320 序列，DLI 的 324 是 4+320，
不能据此认定 MIC、TXPD 长度或真实 PHY 长度。未见首包时 --first-tx 拒绝，
原媒体 FAIL 重放结果仍逐字节一致。

**实板未执行。** 本地传输返回不证明蓝牙核收到、首个带载事件、资源退休或对端
交付。下一窗口须按新 ELF 配对采集地址，结合双方实际 IOB 事件、H、TXPD、
309 长度和绑定核对。缺失的证据保留为未知，不用时间最近的 IQ 或事件补齐。

### 2026-12-13 首个 ICB 与 RX 长度联合窗口（冻结条件）

沿用方格 G、23121309 T 的原厂兼容入口。旧轮 `hi3372-native-media-20261213`
的 343 个哈希已重核，控制及媒体重放均以 1 退出，输出与旧 FAIL 逐字节一致。
不补跑空 ISO、B0 对照或 B4。此次在 `artifacts/ws63-audio/hi3372-media-icb-pair-20261213/`
单独冻结 plan.json。仅一次 30 s 观察，两方向各名义 3 s、300 帧、320 B/10 ms，
不重试。实际源跨度从各自时间证据报告。保留原有无线、安全、缓存、r1、2 ms、
credit 和内容校验。按 CONFIGURE、OPEN、真实双路径、双向 START、逐帧正式回调、
数字消费、STOP、RELEASE 与资源退休分别判定。短窗完整要求每向 300 帧正确且无
重复、迟到、补零、取消；不代替 M0～M5。缺失与失败均保留。

- 方格代码 bbc692c6d，签名 26642d33…，原厂 bmic 79ff4ed4…。
  应用 [0x2d000,0x151000)，前像 35385d69…，预期 77435736…。
  额外独立读末 20480 B，整区核对，保留尾部 1952 B。
- 309 接收代码 a301f9e76，签名 27312022…，应用 [0x230000,0x3c2000)，
  前像 7ae4d901…，预期 6102ccf3…。完整哈希、ELF、FWPKG 见 plan.json、
  verified-pack/manifest.json 和部署清单。
- 新布局按各自 ELF/map 核对，首个 0xa4 与四个边界槽须独立核实成员与代次，
  另核对 309 RX_BOUNDARY、RX_LENGTH。首包下交、控制器带载、空口、对端交付
  分别举证，全局额度不等同于成员清退。不停蓝牙核。E310 先前已做双路预检，
  这次非交互 inventory 失败（rf-inventory.log 和 rf-inventory/ssh.jsonl），
  未开始正式 RF 采样。保留严格身份校验，仪器状态不阻塞双板记录。

### 2026-12-13 首个 ICB 与 RX 长度实测，1/1 轮 FAIL

证据根目录 `artifacts/ws63-audio/hi3372-media-icb-pair-20261213/`，部署与观察
工具 43cb472e。方格 G / 309 T，原厂兼容，受保护的 320 B/10 ms。控制器未改。
未追加重试，未停 AP2。两端采集进程退出均为 0，不能作为协议结果。

**部署通过，调试释放异常保留。** 预检、部署脚本和清单在证据根目录。
`ram-loader/pmu.log` 记录 request_sent 1 后 MCPU restore 异常 0x8e420a30，
退出 1。独立 P2 完成 30720 B 签名 loader，返回 5a a5。方格前像和末五
扇区均匹配，loader 回读 1196032 B 与预期逐字节相同，保留 1952 B 尾部。
首次启动与末次快照均确认运行。309 先 AP1 导出 1646592 B 匹配上轮，
仅写应用，回读 1644736 B 签名和 1856 B FF 匹配，读取前后 CPU 运行。
完整身份见 plan.json、flash3372/events.jsonl、readback309/result.json、
frozen.sha256。原始控制、媒体、双端快照及 UART 均保留，未改期望。

**实板直接证据。** 观察 30.009 s。双方配置、SSAP OPEN、成员 UP、Host
双路径就绪和双向 START 有证据。方格本地 generation 1、连接 1、组 8、
标签 0、成员 0x00a2。309 本地 handle 1、安装代次 1，不把两端编号直接等同。
QUERY_VENDOR_CHILD 显示 installed=scheduled=1，CRC 0x00a78c，首次前后
及末次相同，276 次比较差异 0。缺少本轮 QUERY_VENDOR_RADIO 和 MAP
完整行，保留 conditional_radio_unverified。此处没有逐包 RF 结论。

| 方向 | 本地源窗口与实际生成跨度 | 生成 / 受理 | 对端正式有效 / 数字消费 |
| --- | --- | --- | --- |
| 方格 → 309 | begin 到 end 1.291992 s，首末生成 1.270012 s | 128 / 128 | 0 / 0 |
| 309 → 方格 | 首帧至观察停止 1.019279 s，首末生成 0.969765 s | 98 / 98 | 0 / 0 |

两侧消费、补零、重复和已记录的内容错误均为 0，未建立有效接收时间轴。
方格 cancelled=0，309 故障快照 rx_cancelled=0，未走正常 STOP。
不能将未交付数记为空口丢包。未校准跨板时钟，不能判定端到端时延。

- 方格首个本地传输实际为 `a4 a2 00 44 01 00 00 40 01` 加完整斜坡 0。
  PB/TS 均 0，PSN 0，320 B 内容逐字节匹配。329 B 本地传输、324 B DLI
  与 320 B 业务有不同含义。任务上下文返回 0。尚无首个带载 TXPD、H、
  实际发射事件或同包空口证据。此处不能推出空口头长、MIC 或控制器完成。
- 309 原生 135 个描述符，130 个状态错误，掩码签名 0x8001 / 0x8010 /
  0x8008 分别 84 / 44 / 2。仅有的 5 个状态有效项，RXPD 原长与原厂唯一
  长度查询返回均为零。5 次 no_content，forwarded / unowned / ambiguous 均 0，
  RX_CUSTODY 绑定和解绑各 1，队列准入 0。未发现这 5 项有非零正文被
  分派、拆头或应用层丢掉的证据。错误项的正文未知。前四个错误位于事件
  1、4、5、6，不能从四行和总数推出本轮连续异常起点，不能沿用上轮事件 9。
  309 首个 320 B 装载仍在事件 13。无有效接收 1002116 µs 后超时 -8。
- 方格四次样本全局额度均 16，ICB entries 全 0。首次尚未绑定，后三次为
  同一成员、同一代次，父授权已失效，in_flight=0、stopping=0。
  没有匹配首个 ICB；未取得最终 quiet 计数。不能外推到末次快照之后。
  成员 UP/DOWN 各 1，host_clear=0，未观察 RX 路径移除，无 STOP 响应，
  RELEASE 与组清退未证。旧镜像在 peer_local_audio.c 中先判断 current，
  父失效时在 sdu_stop 前返回；peer_configure.c 失败出口未进入正常撤路。
- 309 的 END 是故障中间快照，TX 尚占 1、credit 1。后续 TX_LEDGER 下交、
  装载、返回、收集均 98，free 2；REARM_RETIRED 恢复 2 credit，TX/RX 池均 0，
  SERVICE_CHANNEL_FAULT_RETIRED 显示 native_retired=1、TXPD 与 buffer 均 0。
  属于本地故障回收。TX_STARTUP 和最后驻留样本 -14 仍为 UNCONFIRMED。
  正常双端 STOP/RELEASE 与所有资源回收未通过。采集后两端探针和串口无占用。

**离线复核。** 首份 independent.json 退出 2，因为控制工具按媒体布尔量选择了
旧 ACPU 版本信息。verify-code-info.py 对三组签名原件 [0x100,0x148)、
整区回读、首启和末次实读独立比对（code-info.log）。新 ACPU 摘要 322b7035…，
旧 2f04beb3…，bmic 仍为 6b4fec7c…。按镜像逐一固定，禁止交叉。新重放
control-replay.json 退出 1，media-replay.json 退出 1，first-handoff.json
仅本地下交退出 0。旧轮两份失败结果逐字节不变。复核命令见工具 README，
原始 review.sh 对应 43cb472e 的冻结工具。RF 未执行，CRC 解码与同包关联
均 0，标准 0x0022、B4、自动选参和 M0～M5 验收仍开放。

原始目录 247 项核验通过。evidence.sha256 摘要为
`d2d5b8de357bb3603b102db028848750404cf210ffdecfce9ec88e8190a7d5af`。

### 2026-12-13 方格父链或成员先断的本地退出修复（尚未实装）

针对 4aacf13a 记录的同一绑定在父链失效后仍 stopping=0，方格 AS 任务先核对
本次 generation、父句柄、成员与所有者未退休，再对实际 RX 绑定关闭新 offer。
热路径在已有 IRQ 锁内检查成员 UP/DOWN 和配对身份，不在锁内调用 SDK。对端
DOWN 后即使父链仍获授权，也拒绝后续业务提交和迟到的接收发布。已送 SDK 的
包继续遵循原有所有权。发生故障时，只有确认没有借用中的回调才取消本地已发布
而未消费的尾帧；未静止时保留。正常 STOP 仍按原绝对时间轴排空。

未将停止入口等同路径清退。未补造对端 STOP、原厂路径移除完成、Host 行清空或
额度归还。父失效、成员先断或者 STOP 超时后，缺证时仍拒绝安全复用。故障后
自动完成双端资源回收、重新建链及 PCM 恢复仍未通过。

证据目录 `artifacts/ws63-audio/hi3372-media-down-20261213/`。基线 4aacf13a，
源码差异 candidate.patch，复现见 test-commands.sh（提供新目录）、build.sh
（换新输出目录）与 review.sh。164 个文件的 evidence.sha256 摘要为
`7d87247f3861aa397d3db6c1db311f080d9cd632bdec3dd391c2f6681beb061c`。

- **主机 C**。14 个媒体场景和 41 个路径/发送场景通过，SDK 事件与时钟为夹具。
  父断 l 与成员断 n 均保留绑定、stopping=1、fault=1、retired=0；n 取消 1，
  消费和补零均为 0，拒绝旧代次 STOP 及停止后到达的包。k 验证本地已停止而
  对端无响应时不报已退休。a 正常消费 300 帧。223 项 Python 工具测试通过。
- **SDK 与链接**。demo_bmic_rx 已签名。ELF
  `9e8c6815ee111cd1c012e8058ff10b0fd9439c649ebd9a231bc7b12edc8361ec`；
  应用 1194384 B，SHA-256
  `1fb8bc9a46ca55ec7f94e1ae9d6d3a561388ff0d8067c46a37f487d8472c5b33`。
  link.json 验证 HCI 注册与路径，local-stop.asm 的 0x7005daea 调用
  hi3372_pcm_sdu_stop，0x7005dbe4 在故障分支调用 hi3372_pcm_sdu_idle。
- **实板未执行**。未替换已测固件，未申请新轮次。此修改不解释 130 项
  原生错误，未改变接收窗口、协议参数、PCM 或空口格式。

### 2026-12-13 关停候选部署边界及单次控制器判别计划

在 `artifacts/ws63-audio/hi3372-media-txpd-20261213/` 单独冻结 plan.json。
应用源码 3b18be23b。方格应用 [0x2d000,0x151000) 同区，签名 1fb8bc9a…，
前像 77435736…，预期 d29a168f…，保留末 1648 B。prepare.sh 生成的安装包
d46e210c…，恢复包 f9b4e281… 与上轮安装包逐字节一致。22 项 loader 测试通过。
309 复用上轮实际烧录回执，新读出 [0x230000,0x3c2000) 全部 1646592 B，
与前轮读回一致，摘要 6102ccf3…，读取前后 CPU 均运行。未重刷 309。
方格准备包通过尚不代表写入或启动。

独立窗口固定方格 G／309 T，30 s，双方各名义 3 s，320 B/10 ms，单轮零重试。
保持受保护通信、时隙、缓存、准入及 credit 不变。仅在核实新应用、原厂 bmic
及两端回读后，一次观察原厂 0x3c4fa 所在的描述符构造返回点。要求留存 H、
节点、TXPD、SED 和可核实的时间/成员字段，并检查探针恢复和两核运行。
先核对是否确实带载，再比较 Host 输入与长度。不能将构造视作实际发射或 ACK。
停核有时序扰动，采样后的异常不外推到正常通信；不纳入可靠性、延迟或 RF 判据。

### 2026-12-13 首次 TXPD 构造单停点 · 已结束，媒体 FAIL

方格 G / 23121309 T。唯一窗口 1/1，重试 0。证据根目录
`artifacts/ws63-audio/hi3372-media-txpd-20261213/`，下述相对路径均以此为根。
`plan.json`、`frozen.sha256`（107 项）和 `observer-commit.txt` 固定观测版本
67087a7f026acdc66239249abfbac697cb387a68。保留原始 213 项
`evidence.sha256`，清单 SHA-256 为
`8f300d0003fe540fd229acc83221ad27d3565cb5eb5927c91b978a1d27ee39e7`。
未改变链路、320 B / 10 ms、缓存、r1、2 ms、credit 或承载参数。无额外 B0/B2
或空 ISO 对照。AP2 有扰动，不能将本次停流与历史无停点的两次失败混为同一原因。

#### 实装和取证通过

- 方格源码 3b18be23b，部署规则 832936a1e，ELF 9e8c6815…，签名 1fb8bc9a…，
  安装包 d46e210c…，原厂 bmic 79ff4ed4…。完整身份和命令见 `plan.json`、
  `fangge/manifest.json`、`prepare.sh`、`install-3372.sh`、`deploy-fg.sha256`。
  PMU 请求发出后报告 debug release failed（`ram-loader/pmu.log`，退出 1）。
  同次 P2 握手接收 30720 B、返回 5a a5，见 `ram-loader/result.json`。
  `flash3372/before.bin` 哈希 77435736… 与原前像逐字节一致，尾 20480 B 再核。
  [0x2d000,0x151000) 整区 1196032 B 回读 `after.bin` 为 d29a168f…，
  等于 1194384 B 签名镜像加原末尾 1648 B。首启两核 code-info 一致。
- 309 复用 a301f9e76，ELF 316c038a…、签名 27312022…。前一轮烧录回执只作来源。
  本轮 AP1 实读 [0x230000,0x3c2000) 1646592 B，哈希 6102ccf3…，前后均运行，
  见 `readback309/result.json`。未重写 309。
- `observe-once.sh` 只执行一次。`observed-3372/media-txpd-boot-trace.log`
  有一次 PC 0x3c4fa，RA 0x3c4f2。halt_read_ms=650 只覆盖读取段。
  触发器恢复，AP2 返回运行，MCPU allrunning=1，快照后也在运行。
  `observe-exits.json` 双零只表示采集完成。探针和串口已释放。

#### 逐边界判定

| 边界 | 结果 | 可复核事实 |
|---|---|---|
| OPEN / 双路径 / START | 本地观测通过，完整控制证据不足 | `native-open.bin`、`native-member.bin`、`host-paths.bin` 等在 observed-3372/。方格代次 1、父 1、集合 8、标签 0、成员 0xa2 UP，TX/RX 均一次完成。START 回复 03010200，对向请求已执行。309 UART 有鉴权、READY、子 1、关联 3、安装和调度。没有完整原始控制捕获，不能补判 vendor_ingress 或本轮独立 OPEN 验收。 |
| 方格 Host | 通过 | first-tx-icb.bin 的 a4 a2 00 44 01 00 00 40 01，329 B、DLI 324 B、PSN 0，320 B 斜坡逐字节正确，返回 0。 |
| 方格原厂构造 | 取到字段，内容关联不足 | 原始行 IOB_TXPD_ENTRY，ids=000001000200，父 1、成员索引 2 对应 0xa2，标签 0。count/event 原值 11/10。H=0，item 324、offset 4、aux 320、TXPD 长 324。节点 0x11120，数据偏移 0x19a68，TXPD+4 的 0x669b 乘 4 得 0x19a6c。停点在入队和 SED 指针提交前。不能证明实际发射。原观测器要求 320/0，未读业务前缀。原回放还将数据区限制在 64 KiB，em=false，保留首判。 |
| CRC 配置 | 本轮读数相同 | 方格子 SED 原文 cffe00，309 QUERY_VENDOR_CHILD 与 QUERY_VENDOR_CRC 的 before/after/latest 均 00fecf，45 次检查差异 0。不能证明实际同包 CRC/MIC 成功。 |
| 309 接收 | 失败 | `observe/23121309.uart.bin` 的 RX_LENGTH、RX_BOUNDARY、RX_STATUS。20 个描述符，7 个有效但原长和返回值均为 0，13 个异常均为掩码 0x8001，原始首错 0x8081 在事件 2。异常长度未知。未将任一包与方格构造记录唯一关联。 |
| 方格源 | 失败 | `media-availability.json` 源起止 6478358～7376086 µs，0.897728 s，首末生成跨度 0.861855 s。生成/受理 12/12，索引 0～10、86，另 75 次源过期。 |
| 309 源 | 失败 | FAULT_SOURCE_RUN 首末生成 8618843～8688019 µs，跨度 0.069176 s，生成/提交 8/8。首帧到故障停止记录 6.487501 s 包含清退等待。30.007112 s 是观察窗口。 |
| 正式回调及消费 | 失败 | 方格四阶段 ICB entries 均 0，309 RX 未入队。两个方向正式接收、消费、补零均 0。零样本无法评估内容正确率、重复率或时延。未获正常停止的尾帧统计。 |
| 直接停流条件 | 已定位 | UART 251–252 行，事件 20、阶段 1、step 3、−7。ws63_native_llcp.c 的 reference_locked_at 核对父参考 164，8691707−8588603=103104 µs 超过 100000 µs，interval 均 80，t_valid=1、invalid=0。在投影与选图前返回 STALE。无法据此推断自然运行时失步来源。 |
| 309 故障退休 | 局部通过 | TX_LEDGER 为提交 8、装载并归还 7、取消 1、取回 8，free=2。首四项 −14 保持 UNCONFIRMED。SERVICE_CHANNEL_FAULT_RETIRED 与 REARM_RETIRED 显示关联、队列、公开池、TXPD 和缓冲清空，credit=2，parked。父鉴权退休 fault=−9，不算正常结束。 |
| 方格故障关门及资源 | 关门通过，清退失败 | DUPLEX_EXIT 已无授权，LOCAL_STOP_EXIT 和 PEER_STOP_EXIT 的 stopping=1、in_flight=0，绑定保留。DOWN 一次，host_clear=0，两个 remove 均未提交，无 STOP 应答、RELEASE 及同组清退证明。全局额度 16 不证明本成员已退休。 |
| 空口及互通 | 未执行 | 本轮不采 E310，CRC 解码包数和唯一关联数均为 0。已有双路仪器预检见 coupler-rf-evidence.md。B4、标准 0x0022、AUTO、高格式与长测独立保留。 |

离线复现使用观测提交 67087a7f 的读者。控制及媒体回放退出 1，首个本地下交退出 0。
原始回放见 `independent.json`、`media-availability.json`、`first-handoff.json`。
`unit.log` 离线 233 项通过，前版控制及媒体 FAIL 回放均与原输出相同。
新读者若增补字段，另存结果，禁止覆盖本目录或重放实板脚本。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-media-txpd-20261213
(cd "$t" && sha256sum --quiet -c evidence.sha256)
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
python3 -B "$p/media_evidence.py" --first-tx "$t/observed-3372"
```

#### 同次取证离线纠偏 · 固定 bmic 的两个 324 B

原始 67087a7f 输出不变。增量证据位于
`artifacts/ws63-audio/hi3372-media-txpd-replay-20261213/`，文件清单
`b03f7e9005ea5060e3fe2017f09a111277dac90209fc68a88e2a6178ef83eceb`。
以新目录为参数执行其中的 `bash replay.sh <新输出目录>`，只读旧窗口，不触板。
`verified/controller.json` 核对 bmic 79ff4ed4… 的段映射、八段代码摘要和池表；
`verified/media_evidence.json` 和 `verified/compare_native_parent.json` 保留
txpd.raw 原文，回放结果除诊断字段外相同。主机 235 项通过。
最初 Tcl 格式串缺少新字段实参的失败见 layout.log，补齐后 15 项通过。

* 固定镜像证据。0x8368 对应文件 0x32b0，原文 68 9a 01 00 08。0x494c6
  分配节点从 0x11120 起，步长 16。0x36b90 交叉印证 8 个 1492 B 块、
  CPU 基址 0x59810000。推导数据池 EM 为 [0x19a68,0x1c908)，与低地址
  SED/TXPD 表分开验界。首块 [0x19a68,0x1a03c)，本次 F=0x19a6c，
  F+324=0x19bb0，CPU 首址 0x59829a6c。v1 未直接读取运行期池表。
* 0x4e5ea 解析 Host 本地数据。0x4e604 存 DLI 总长，0x4e61c 按 TS 选
  4 或 8 B，0x4e67c 存偏移，0x4e688 存 GLE 指针。0x4e554 以 R−24
  排入队列，故 item+26/+32/+34/+60 分别为总长、PSN、偏移、GLE。
  此处 PSN 是本地 DLI 字段。未将它当作标准空口 SDU 编号。
* 实板字段与 0x3bc0c、0x3c448、0x3c45e 的构造公式吻合。第一项 324 B
  包括 TS=0 的 4 B 本地前缀，扣除后加 H=0 得 320 B。TXPD+4 为字地址
  0x669b。ROM 符号 encrypt_is_tx_mic_en=0x97222，0x3c464 的独立 +4
  得第二项 324 B。0x3bcbe 才入发送队列，0x3bd38 才写 SED+22。
  此次 H=0 与该分支未额外回退填 2/5 B 相符。没有推断硬件空口身份、
  加密正确性、成功完成或参考芯片间通用 ABI。未改 PCM、认证或无线参数。
* 纠正读者后，构造形状和池内地址可核实，线上及同包判定仍缺证。
  v2 的表值、PSN、SDU 原值及 12 B 有界读取已做主机 Tcl 测试，未在新窗口使用。
  v1 缺失数据保持 null。没有依靠本地组索引、事件数或相邻时间匹配第 0 包。

### 方格 STOP 失败后的本地借用保护 · 主机与 SDK，未实装

上面的实板轮次运行 3b18be23b。故障 STOP 提前返回，未进入正常路径移除。
实装 ELF 的反汇编见 `hi3372-fault-gate-20261213/installed-down.asm`
中 gle_iso_acb_state_changed_evt 的本地组分支 0x7012984e/52 可先清行状态、
置连接号 ffff；gle_iso_remove_data_path_handle 0x7012a658/65a 又要求状态为 6。
这是指令证据，本轮没有直接读取该分支后的实时行。host_clear=0 表示缺少清行证明。
不得在收到 DOWN 后向同编号的新成员发 remove，也不能凭 DOWN 归还资源。

本次修改在 peer_configure.c 的串行 AS 任务 STOP 失败出口检查父代次和 CONFIGURED。
peer_iso_group.c 的 hi3372_peer_media_cancel_lost_locked 要求匹配的父链确已断开
且鉴权失效，或同成员唯一 DOWN。先核实两个方向、组/槽/句柄、安装完成、无冲突
和 pending，再同时取消本地借用。未收到 STOP 应答本身不足以触发。记录控制取消
返回值，未下交的 START/STOP 使用 UINT32_MAX。保留 READY 的历史安装含义，不改
移除应答、清行、绑定、组和 credit 的判据。原持有者仍可能在用的资源保持隔离。

仅在 `artifacts/ws63-audio/hi3372-fault-gate-20261213/` 构建。320 项清单
SHA-256 为 `5776af376247700a4fee8043540d7889657904ca7d652027312e80015694e87f`。
源码来源见 build-parent.txt、candidate.patch 与 sdk/manifest.json。43 项路径/成员/
发送、14 项媒体、14 项 CM 和 10 项 AP 场景通过。最终 ELF
`7f9790b29cb5f83252522072a85c5df1676610f166acf46323dabd6bf2a92941`，
签名 1194768 B `b9e2102e6a2d5a4c1ebe57c0a472aa532352e0b10bb0a0847f660c03affee157`。
exit.asm 的 0x7005a26e 进入故障处理，0x7005bf22/2a 分别调用本地取消。
link.json 保留唯一 ICB 接收所有者。无新增实板窗口、无 RF，不覆盖已冻结候选。

```sh
p=tools/ws63_audio/hi3372_peer
out=$(mktemp -d artifacts/ws63-audio/fg-gate-XXXXXXXX)
bash "$p/check_host_paths.sh" "$out/host_paths"
bash "$p/check_peer_control.sh" "$out/peer_control"
python3 "$p/build.py" ../hi3372/headset "$out/sdk" --native-label-control \
  --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
  --stock-peer-schedule-control --stock-peer-gfsk-2m --host-sdu --peer-control --native-media -j8
tools=$(dirname "$(find ../hi3372/headset -name llvm-objdump -type f | head -1)")
python3 "$p/sdu/check_link.py" --paths --native-media --first-tx "$out/sdk/application.elf" "$tools"
```

### 309 媒体接收边界的补证（原判据不变）

在 hi3372-media-icb-pair-20261213 中，原长度统计的五项都是状态合格且原始长度为零的描述符，其余 130 个异常项没有对应的长度。保留原失败。仅在 QUERY_MEDIA 里，按当前绑定先复制前 16 条 RXPD 的事件、槽、原状态和 +26 原字。DONE 成立才读取该字，另按状态掩码 0x3b3f 与原字高 11 位保留最多 8 组异常，组满累计未归类条数。任务退场时输出。无额外 MIC 查询，异常载荷不读。ROM 0x137b88 至 0x137b96 与 0x137f82 的读取和清理不能保证错误槽的长度为本次接收写入。即使原字非零也不能直接证明有业务数据。观察缺失、冲突、缺 DONE 和溢出独立记录。

主机 CTest 1805/1805，离线媒体及布局 38/38。三个历史窗口原始记录重放保持原判定。构建日志及命令见 artifacts/ws63-audio/hi3372-media-rxpd-20261213/{host.log,build.sh,sdk.log}。SDK 输出 build-fangge-media-309-rxpd-20261213，签名应用 6ca28ee61066312aea0ff06b04301bd48831846a1c66248edfea2ca7781d52b7。此处仅核验主机和构建，未判实板。

### 方格成员完成与额度归还的独立证据

固定 bmic 79ff4ed4… 的 0x36016 分配 4 字节本地对象，0x36026、0x3602a 写入 LE16 句柄和一字节数量，0x36032 至 0x3603a 发送事件 9、正文长 3。0x3caf0、0x3cbb0 等路径均可报告，清退也可能产生事件。见 artifacts/ws63-audio/hi3372-llcp-rx-dispatch-20261206-r1/controller-mapped.asm。前版 9e8c6815… ELF 的 0x7011d514 至 0x7011d550 更新组在途和全局额度。

在既有 HCI 分派器中保留首个匹配成员的 7 字节事件及首末处理前后标量。不跨原厂调用保留消息或组记录指针。仅在父代次、组、槽和成员均有效，且组在途减少与额度增加同时等于 min(完成数, 此前在途) 时记入 applied。过量、零值、组句柄、身份变化、缺记录、IRQ、饱和分开。归还不证明空口成功。固定 160 B，ISR 不打印。故障清退不能靠全局额度恢复单独判定。

主机 ASan/UBSan 45 项通过。命令与 SDK 构建见 artifacts/ws63-audio/hi3372-media-completions-20261213/{host-agent/run01.log,build.sh,link.json}。ELF b3b78eb0… 的 hi3372_media_completions 位于 0x60008d60，大小 0xa0。签名应用 018f6e9ebab3b963e3b0e462510f90a81c07c61c0511956fc4e7b5d766c41c14，尚待实板。

### 2026-12-13 原厂 G 媒体完成事件与 T 异常槽联合取证

本轮目录为 `artifacts/ws63-audio/hi3372-media-flow-20261213/`，以下均相对此处。
保留既有三轮及各自的 FAIL。本轮固定方格 G、23121309 T，原厂 0x2811、2 MHz、
320 B/10 ms，保留原有加密、时隙、r1、准入门槛、缓存和 credit。名义源 3 s，
观察 30 s，仅一次。无蓝牙核停点、无 B4、无 E310。依据双端启动后及退场时
的原始记录分别判定各层，不用本地完成推断远端收包。

**构建与装机证据**

- `plan.json`、`deploy-fg.sha256` 固定 309 源 31ab79fa0、方格源 5dd0794f8、
  镜像与工具 86ad075e3。309 构建快照的基线为 07b8aa98c。对 496 个 C 及头文件
  逐个对 Git，495 个一致，仅主机 tests/test_native.c 比新增用例早，不在链接图。
  方格 overlay 26/26 一致。见 source-review.json、test-only.diff 和两份 SDK manifest。
- 方格 `[0x2d000,0x151000)` 写前 d29a168f…，写后 e7099ae5…，1196032 B 全匹配。
  前 1195776 B 为签名应用，末 256 B 保留。初次 PMU 请求已发出但 OpenOCD
  调试释放返回 1，原样保留 ram-loader/pmu.log。P2 真实接收 30720 B，5a a5 成功，
  flash3372/events.jsonl、before.bin、after.bin、first-boot 与 27 项启动后记录复核。
  signed-boot-reference.json 比较 ACPU/BT 各 72 B 代码身份和固定签名蓝牙镜像
  79ff4ed4…，主核恢复运行。该证据不等同于读取整块蓝牙 Flash。
- 完成事件证据见 member-event.asm。新 ELF 的 0x7014a158 将 9 分派至
  0x7011da36，0x7011da48/4c 读取句柄、数量，0x7011daa4 起限幅、扣组在途、
  归还额度。后续通知仍可保留原计数。该候选观测原厂处理前后，应用发送完成槽
  未注册。额度变化、正式 RX 回调、无线确认分别验收。
- 309 `[0x230000,0x3c2000)` 写前 6102ccf3…，写后 ee9cbac2…，1646592 B 全匹配。
  签名应用 1645568 B 加 1024 B FF，AP1 读前后均运行。见 preimage309/readback309、
  flash309/metadata.json、readback309/result.json。原固件和恢复包保留。

**本轮实板 FAIL，第一处失败发生在反向 START。** 原始 309 日志
`observe/23121309.uart.bin` SHA-256 ebed09eadb1df1c3009205194a73e9ea41d3ff1562caa23c08e6ad73224d083e。
方格原始快照在 observed-3372。两个采集进程退出 0，三个独立检验均退出 1。

| 检查 | 判定和直接证据 |
|---|---|
| OPEN、成员、双路径 | 通过。组 8 标签 0，方格成员 0xa2。309 日志 129 行 READY，双向关联 3，190–191 行 installed=scheduled=1，CRC 006b96 比较 38 次无差异。各端使用本地句柄。 |
| START | 失败。133–136 行句柄 17 的 030102 收到 03010200，反向句柄 22 的 030102 收到 0301020c。方格 control.bin +0x5e 的四字节一致。media-control.bin 的 seen=1、last_id=1、offered=0、failed=1、expired=0，尚未把请求交给本地媒体任务。 |
| 源与正式交付 | 两端均 0 帧、实际源 0 s。30.023128161 s 是观察时间。无有效交付、消费、补零或有载 TX，未取得可评估的内容差错率或丢帧率。方格未绑定 RX。 |
| 309 RXPD | 通过观测对账。事件 0–15 的槽 4/0/2 循环，7 条 0x8080 经原厂长度查询均为零，9 条 0x8081 的原字高 11 位均为零，未缺 DONE、无溢出。异常槽可能残留旧值，不解释为 9 个丢失 SDU。本轮没有覆盖历史 0x8010 异常。 |
| 309 故障清退 | 局部通过。333 行 FIRST_FAILURE 的 -3 在 8627974 µs，312 行 CHILD_CRYPTO_FAILURE 的 -9 在 8664715 µs，按同板时间晚 36741 µs。198 行第 16 事件 stage 10 是 WS63_START_SECURITY，先于选图。225 行原生资源退休、TXPD 及缓冲归零，公开池为零、credit 2。并非正常 STOP。 |
| 方格完成及清退 | 正常 STOP、撤路、RELEASE、成员和组清退未通过。成员 UP/DOWN 各 1，host_clear=0。事件 9 共 3 个均为其他句柄，本成员没有媒体下交。四次全局额度 16 不证明本成员已回收。 |
| 方格本地取消 | 局部通过。582bf8cba 在观察退出后一次只读补证，先复核原事务 6 份字节记录。0x60006930 两个 28 B 路径结构的 +24 均为 1，状态均为 2，仍未提交移除。见 borrow-cancel.asm、post-loss/、borrow-result.json。读后 allrunning=1，owners-after.log 无占用。只证明后读时已禁止借用。 |
| 空口、互通及性能 | RF 样本、CRC 解码、唯一对应均 0，未执行。无线交付、安全恢复、校准时延和长测均未通过本轮验证。 |

**因果核对。** 按 peer_configure.c 先 arm 后 source_linked。media-control.bin +0
的 LE64 为 33848 µs，media-boundary.bin +32 为 8487 µs，已直接证明本次本地读数
倒退 25361 µs。参见 local-clock-comparison.json。peer_source_identity.c 在同一
受保护父连接上才接纳请求，代次只绑定一次。同代、同连接、offered=0 排除了
计数饱和。按本版 0x7005fb8a 至 0x7005fc28 的失败分支，强支持 now 小于
armed_us。没有拒绝当刻的原始 now，休眠或硬件归零仍为推断。309 以
AUDIO_E_STATE 接受真实拒绝，未重试。不能归因为 2 s 超时、MIC 错误或父信道图异常。

**复核。** 保留原失败和冻结脚本，SHA256SUMS 核验 256 个文件，
清单 SHA-256 为 408e26304377f6a6898935a0f423fbb1211bb0bcdb55362876a09697583da330。
安装顺序和命令见 prepare.sh、install-3372.sh、install-309.sh、freeze.sh、
observe-once.sh 及 post-loss.sh。硬件窗口已用完，以下仅离线。

```sh
t=artifacts/ws63-audio/hi3372-media-flow-20261213
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
(cd "$t" && sha256sum -c --quiet SHA256SUMS)
python3 -B "$p/compare_native_parent.py" "$t"    # exit 1
python3 -B "$p/media_evidence.py" "$t"            # exit 1
python3 -B "$p/read_flow_borrows.py" "$t"         # exit 0
```

### 方格本地媒体时钟修复候选

FLOW 控制接纳失败前后两次本地读数已经逆序。原 SDK 的
`middleware/chips/socmn2/pm/pm_porting/pm_porting.c` 46–65 行以 SYSTICK
差值补偿睡眠时间，固定 ELF 的 uapi_tcxo_get_count 未见同等补偿。
具体导致原读数回退的硬件状态未直接采到。未改变睡眠策略，也未取消时间有效性检查。

- 原有认证父连接的唯一 arm 取 `clk_32k_calibration_get_freq()` 一次，
  本会话所有本地媒体时间均按同一整数频率将 `uapi_systick_get_count()`
  的 64 位计数换算为微秒。拒绝频率为零、计数换算溢出、零起点和请求倒退。
  take/finish 的超时仍从每次收到请求开始。源和 sink 保留原有绝对时间轴，
  接纳等待和 STOP 先核对单调性再做差。观察时刻的量化分辨率是 1/hz 秒，
  不能作为两板时钟校准或 100 ms 上界。
- 40 B 本地记录 hi3372_media_clock 保留 generation、hz、准备和首请求时的
  TCXO、首请求的本地微秒、seen、backward。TCXO 仅用来对照。首次请求可能
  早于 source_linked。不能延后 arm 规避，也不接受超时或过期代次。
- 复现目录 `artifacts/ws63-audio/hi3372-media-clock-20261213/`。
  build.sh 留存当次 SDK 命令。复现时在 f34c81ff5 使用上文新输出目录命令，
  包括 tools/ws63_audio/hi3372_peer/ 下的 check_peer_control.sh、
  check_host_paths.sh 和 sdu/check_link.py。主机以 32768 Hz 模拟计数越过 32 位边界，
  TCXO 33848→8487、运行中校准变化、655/656 tick 的 20 ms 测试期限两侧、
  计数倒退和零均按预期。14 个媒体场景、45 个路径场景通过。
  ELF 91987203ddf7aa3e9773e6513e9e0a998e5c0628ce39321b04557da7220e8b79，
  签名 97afd6a03d70d4e7a01dd453d0003bd1c9e61360909d9b724532cd6f267e9d92，
  1196000 B，原窗口尾余 32 B。timer.asm 和 link.json 为静态/构建证据。
  本段无新实板结果，不更改 FLOW 的拒绝、零源或清退结论。

**独立时基验证冻结条件。** 以 f34c81ff 方格应用替换 FLOW 的 TCXO 时间决策，
309 不改写。计划 `artifacts/ws63-audio/hi3372-clock-window-20261213/plan.json`
SHA-256 45ecb37964f9a485ca84a42987cc9d94bd09223decf83270279c14a1a88eecb7。
只做一个窗口，方格 G、309 T、320 B/10 ms，名义 3 s，观察 30 s。
不重放 FLOW、不增加停点和 RF，首故障停，不追加试次。目标是独立验证
计数换算、同事务反向 START、两端实际生成、回调、消费和清退。保留失败。
若 TCXO 未回退，只能证明本次新时基路径行为，不能声称已实板覆盖倒退恢复。
未达到两侧实际回调、消费或清退的部分继续 FAIL。见本次目录的 manifest、
控制和媒体原始记录。核验实际结果前不计入验收。

### CLOCK 实板核验（2026-12-13，媒体 FAIL）

方格 G、23121309 T，固定 320 B/10 ms。冻结提交 f84eea858，首次故障停止，
执行 1/1，无重试、无活动期 AP2、无 RF。两侧观察进程退出 0。观察
30.019613189 s，名义源 3 s，实际两端均提前终止。FLOW 的反向拒绝和旧判据保留。
以下路径相对 `artifacts/ws63-audio/hi3372-clock-window-20261213/`。

**身份与安装。** plan.json、clock-inputs.json 和 deploy-fg.sha256 记录方格
f34c81ff5 的 26 项输入与 Git 一致，较 FLOW 仅改 peer_source_identity.c/.h、
peer_iso_group.c 和 peer_local_audio.c。host.log 记录 255 项主机测试通过。
原厂签名 bmic SHA-256
`79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。
时基使用前节签名 97afd6a0… 的应用。观察布局 28 项与 ELF/map 核对。

- 方格 `[0x2d000,0x151000)` 写前 1196032 B 与 FLOW 回读一致。签名应用
  1196000 B，保留原尾部 32 B，写后逐字节一致，SHA-256
  `542b0354d9882383c2d23e3d9c6db7aebce8ce82c4179f0ac6ce9ee00d58f866`。
  见 flash3372/{before.bin,after.bin,events.jsonl}、verified-pack/manifest.json。
  保留 ram-loader/pmu.log 的调试释放 rc=1。后续 P2 加载和握手、整区回读、
  first-boot 的应用及蓝牙核身份另行核实，未把非零返回改写成成功。
- 309 沿用 31ab79fa0，签名 6ca28ee6…，本轮仅重新读回
  `[0x230000,0x3c2000)` 的 1646592 B，与原整区逐字节一致，SHA-256
  `ee9cbac2ba12b5fcf9b7feee842ef4ee6212c7a46904e10d4d106cbfae6c7d54`。
  见 flash309/provenance.txt、readback309/。原始 UART 为 observe/23121309.uart.bin，
  SHA-256 `8931f4352653b2b6fb5684c4f7a02e5b0da81f48a0279be3223f2c8b57a3ddce`。
  下文行号均指此文件，方格二进制快照均在 observed-3372/。

**控制与时钟通过，媒体未通过。** 方格 generation=1、连接 1、组 8、槽 0、
成员 0xa2。309 本地 generation=1、child handle=1。按父链和同次 OPEN 关联，
本地句柄各自解释。129、219–220 行双向关联 3，安装、排程均为 1。
309 首次原生调用前后和末次 CRC 配置均为 00f716，275 次本地比对差异 0。
未测空口 CRC。133–137 行方法句柄 17 和 22 都返回 `03 01 02 00`，
与方格 control.bin +0x5e 及 media-control.bin 的反向请求一致。
offered、taken、action_ok、posted_ok 各 1，expired、failed 均 0。

方格 media-clock.bin、media-control.bin 与 media-boundary.bin 实测
固定 32000 Hz，下列时间均为本机微秒。arm 6850281，source_linked 7036750，
首请求 7045531，距 arm 195250。TCXO 对照 26155→151298 同样正序。
本轮验证了新时基下的反向接纳，未实板复现旧时钟倒退，不能据此确认倒退的物理原因。
未对两板时钟作差，未验证端到端时延。

| 环节 | 方格 G | 309 T |
|---|---|---|
| 源实际时间 | 源起止 7050406→8408375，1.357969 s。首末生成相隔 1.356563 s | 364 行首帧至观察到停止 8565884→9582303，1.016419 s。首末生成相隔 0.969176 s |
| 提交 | 135 生成，134 受理，1 过期，无额度拒绝或 SDK 拒绝 | 98 生成、提交和装载。172 行首个 320 B 在事件 13 |
| 接收 | 已绑定。四次边界快照的累计 ICB 入口均为 0，未进入解析 | 208–213 行原生队列入队 0、所有权交接 0、服务和周期接收均 0 |
| 正式交付与消费 | 回调 0，消费 0，补零 0 | 回调 0，消费 0，补零 0 |

双方没有可逐帧比较的有效接收样本。不能把发送受理差额归为空口丢失，或以零内容
错误计数判通过。原 media-availability.json 保留方格 source=false、309 generated=false
等完整目标判据，实际产生数量由 media.bin 和 FAULT_SOURCE_RUN 单列。

**首个已证发送边界。** 方格 first-tx-icb.bin 为 400 B 记录，偏移 0x44
起为同成员 329 B 的 Host 下交字节，首九字节
`a4 a2 00 44 01 00 00 40 01`，PB=TS=0，DLI extent 324，PSN=0，SDU 320 B。
160 个小端样本逐项为 0x1001 至 0x10a0。整份传输字节 SHA-256
`4c58340570cdde634876d2aa8102dfd426eca8e25cfcb9de2dbed3b1bd6e0c4b`。
transport_return=0。此处 324 包括 PSN 和 SDU 字段。没有本轮同包 TXPD 或
RF 身份，不能用另一轮 AP2 的 H=0、320+4 构造或数值相同的 RXPD 拼接同一包。

**接收首次缺证位置。** 309 第 186–213 行有 134 个 DONE，首 16 个逐项记录，
余 118 个未逐项保留。异常分桶无溢出。状态合格 6 个，原始及原厂返回长度
全部为 0。128 个在状态检查处拒绝，未读取异常载荷。以下签名取
`status & (0x8000 | 0x3b3f)`，长度字段取 `LE16(RXPD+26) >> 5`。

| 掩码签名 | 长度字段 | 个数 | 首见事件 |
|---|---:|---:|---:|
| 0x8001 | 0 | 95 | 3 |
| 0x8010 | 324 | 31 | 10 |
| 0x8008 | 324 | 2 | 64 |

同一槽 0 在事件 7 原状态 0x8080、原字 16，事件 10 为 0x8090、10384。
事件 14、15 原状态均为 0x80d0。首个异常非零长度早于 309 自身首次媒体装载，
缩小了排查范围。错误槽可能残留旧值，不能证明有效载荷、对端发送时刻或连续丢帧。

静态复核 `../build-fangge-media-309-rxpd-20261213/linked.asm` 中
0x342b9c 起先读 +26 再按 RX MIC 配置处理非零长度。ACB 的 0x34014c–0x34015a
取状态 bit4，0x33ffe0–0x33ffea 同时检查 RX MIC 使能再置标志。
IMB 的 0x344084–0x344098 也检查这两项。IOB 的 0x346e02–0x346e12 进入
错误记录及释放。仅据跨路径线索可优先核查 0x8010 与 MIC 配置的关系，
尚未确认该签名是 MIC 失败，也未确认 0x8008 是 CRC 失败。保留校验及原长度规则。

**故障与资源分账。**

- 309 第 361 行首个故障是 RX 看门狗 -8，9542447−8542309=1000138 µs。
  见 audio_core.c 的 AUDIO_FAULT_RX_WATCHDOG。342 行本地父链安全检查 -9
  在 9778710 µs，比第一故障晚 236263 µs。227 行是事件 134 的 stage 10。
  该后续故障不能解释此前零接收。161 行提交、装载、归还、收集均 98，
  260、339 行确认故障退休，TXPD、缓冲、公开池归零，credit 恢复 2。
  保留 147–148 行中途快照 sent=0、tx_error=97、tx_used=1、credit=1
  和原 pools=false。audio_pcm_endpoint.c 将所有非 OK 完成计入 tx_error，
  包括 TX UNCONFIRMED，不能从 97 推断空口失败次数。
- 方格 media-completions.bin 记录事件 9 共 131 条，其中其他句柄 2，
  本成员 129，完成数量合计 134。首条 `09 00 03 00 a2 00 01` 的
  pending 1→0、全局 credit 15→16。128 条有配对证据，合计证明 133 个额度变化。
  末条 count=1、flags=0，conflict=1，缺成员前后配对。四次全局值 16
  无法补齐该项。末笔尚未证明回收，也未证明泄漏。
- 方格成员 UP、DOWN 各 1，本地退出后 stopping=1，host_clear=0。未见正常
  STOP、移除双路径、RELEASE 和组清退。FLOW 的额外借用快照不跨轮使用。
  进程已退出，见 owners-after.log、observed-3372/records.log。两板保留本轮应用。
  RF 采样、CRC 解码、唯一关联包均 0，未执行。既有 E310 独立预检不能替代本轮采样。

**离线核验。** cross-check.json 记录独立字节复核。SHA256SUMS 覆盖 223 项，
清单 SHA-256 `90b1f7f8dfa26271852a2c655b44fd3b54c853b792f31e37160873340639016a`。
prepare.sh、install-3372.sh、verify-309.sh、freeze.sh、observe-once.sh 仅保留当次命令。
以下命令仅重放，原控制和媒体综合结果仍失败，首个 ICB 下交单项通过。

```sh
t=artifacts/ws63-audio/hi3372-clock-window-20261213
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/compare_native_parent.py" "$t"                  # exit 1
python3 -B "$p/media_evidence.py" "$t"                         # exit 1
python3 -B "$p/media_evidence.py" --first-tx "$t/observed-3372" # exit 0
dd if="$t/observed-3372/first-tx-icb.bin" bs=1 skip=68 count=329 status=none | sha256sum
```

### CLOCK 后独立核查，方格原厂 IOB 安装与 309 的差异

2026-12-13，基于 7ecf64cad。原 CLOCK 的最后状态显示方格 disconnected，
309 停在 parked 且已停止广播。设备空闲检查后，只对方格做了一次单板 PMU 启动，
读取 5 段合计 272 B 的蓝牙核 ROM 指令。未写 Flash，未取运行中密钥、
向量或安全数据，不控制 309 和 E310。AP2 恢复运行，主核前后均 allrunning=1，
探针及串口退出后无持有者。原板测的尾笔和资源结论保留。没有新增媒体轮次。

证据目录 `artifacts/ws63-audio/hi3372-iob-setter-20261213/`。
plan.txt 和 frozen.sha256 在操作前固定范围。session.log SHA-256
`35ebca9118f817a212d2a6691619f5b76900e67e97a6092361cc4f263cef7c64`。
30 项 SHA256SUMS 的 SHA-256 为
`3c8700101560cba767c8814076e3e2adf09d2d7b51f7ea3ed56ec91f078df5c6`。
run-once.sh 和 read-rom.tcl 为已执行的一次性回执，离线复核用 hi3372_peer/README.md
的 audit_iob_install.py 命令，输出对照 installation.json。单测 3/3，含旧探针、
错误固件、片段替换和缺少运行状态的拒绝。无需操作硬件。

| 层次 | 结果与适用范围 |
|---|---|
| 本机标准 | T/XS 10002-2025 V2.2.0 §9.3.1.3，印刷页 380–381。同步单播要分别核对有效载荷计数、方向、初始化向量和长度。无线帧型 1/2 的初始化基础值按同步序列低 32 位调整，3/4 按 24 位逻辑链路标识调整。不能混用适配格式和 PHY 帧型。PDF SHA-256 2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7。 |
| 签名镜像静态核对 | 固定 bmic 79ff4ed4…，bt_rom.sym 68053cbb…。0x54c68–0x54c72 先调用 0x54ac4，再以相同父子参数调用已核实的 0x3ebc4。0x54ac4 的 218 B 对应文件偏移 0x38004。0x54aea–0x54b78 将父 SED 的四个半字按原顺序放入本地临时区。0x54b90–0x54b98 以子句柄交给原厂初始化向量入口。 |
| 实板取回的 ROM 代码及静态解码 | 0x9709e 经 0x3270 转到签名代码 0x5111a，选取 0x8a60 表内 24 B 行的 +4 函数。两个算法入口 0x96fda 和 0x96f32 都跳到 0x9712e。后者将 8 字节按顺序写到子 SED 的 +54/+56/+58/+60，未再次按子同步字调整。另读的 0xd962c 父链函数自身有按帧型分支的异或处理，最后转入同一初始化向量入口。证据为同目录五个 .asm，读取的是代码，未命中执行停点。 |
| 309 实际 ELF | CLOCK 的 c09c7d78…，ws63_parent_crypto.c 的 reserve_iob 排除与父身份重叠的子标识。install_iob 对计划的子同步字做独立核对。0x28e666–0x28e6a2 先复制基础值，再对前四字节按子同步字调整，送入 WS63 自己的原厂入口。 |
| 第一处可证差异 | 原厂 bmic 的上述子链写入沿用父链已装字段。309 的软件输入按子链身份形成。不能依靠改回父参数、重置计数或取消安全检查来追求接收。尚缺同一带载事件实际走过该分支的证明、此后是否再配置、硬件采用的帧型/方向/计数及最终空口结果。未判定 MIC 失败或必然不互通。 |

**按原厂错误类别重读 CLOCK。** 309 的 linked.asm 在 0x3463f8–0x34642c
将环境 +172/+174/+176 依次传给统计函数，0x9c071fc1 根据 log_oam_logger.h
的 para_press 解为 file 127、行 412。WS63 的 build_hso_cfg 下
closed_comp/evt_task_gle_iob.c.xml 第 3 行给出 noerr、syncerr、othererr。
0x346cec–0x346d06 优先检查 bit0，0x346d2a–0x346d42 和 0x346e02–0x346e12
再分其余错误与通过。因此按本地分类为 6 noerr、95 syncerr、33 othererr。
这 33 个在原始记录中均带长度字段 324，其中 31 个掩码 0x8010、2 个 0x8008。
同一原厂库只在 ACB 的 0x340430 有直接的 MIC 错误日志命名。

**旧实板对照。** status-controls.json 保存复核路径及统计。历史
security-{fault,hci-peer}-hardware-20261115-r1/index.json 中对应 12 个原始
UART SHA-256 均匹配。错误子密钥实验 8 端合计 0x8010 为 399，0x8001 为 405。
正常对照 4 端合计 0x8010 为 0，0x8001 为 3。可从匹配索引内的
control-security-*/2312130*.uart.bin 按 RX_STATUS_BIN 的 signature 分别
累加 count。不同板对、不同固件，不能把该相关性代替本次原生 IOB 错误细分。

下一实板判别要把末笔事件与 DOWN 独立对账，另按同一事件观察非敏感
收发配置和双端状态。只要缺少真实对应包，保留方向归属与线上封装未证。
双向回调、正常 STOP、清退、B4、标准 0x0022 及高格式等门槛不变。

### 方格末笔事件的独立观测

CLOCK 的 media-completions.bin 末次 count=1、flags=0，原有 live 条件在
回调前后都未成立。既有方格应用 ELF 91987203… 中，0x70129e96–0x70129ed6
的 gle_iso_acb_state_changed_evt 在本地组清理连接状态和连接号。0x70118c42
查成员句柄，0x7011db68–0x7011dba4 的完成处理另行扣 pending 并归还额度。
可能出现连接状态失效在前、同句柄末笔额度归还在后。CLOCK 未保留此顺序，仍未证。

在相同所有者、相同受保护父链下，peer_iso_group.c 新增末次事件前、事件后、
首次 DOWN 三个标量快照，独立存证成员句柄、槽、连接、授权、取消、pending 和
全局额度。禁止跨原厂 FSM 调用保留 Host 行指针。已清连接字段的行不能授权新提交。
原 live 账本与清退门槛不变。顺序与额度变化不证明空口 ACK、应用交付或正常释放。

主机与构建证据在 artifacts/ws63-audio/hi3372-media-credit-tail-20261213/。
签名应用 320ce49eb8f652aebfea274c4987ac170380a20bfa31061f5fd9535534cd894f，
ELF 3c57f1560ac1936668d46c34a838954bc05cf64b1df8f12d5f0089b6e66bc153。
build.sh 留存参数，复现时换用新目录。paths.log 的 58 个场景通过，其中
13 个新夹具经独立读者复核。DOWN 先于、处于、晚于末次事件的三个夹具均能
看到额度变化，原 live 判据仅在第三个通过。缺证及重用等场景不推断。
link.json 验证最终 ELF 仍为一个 ICB 回调所有者。未以主机结果替代实板。

### 2026-12-13 TAIL 单次窗口冻结条件

对应 96e8c2c75 的方格 G 对原 FLOW 23121309 T。保留 CLOCK 的 320 B / 10 ms、
加密、时钟、无线配置、队列和所有门槛。只增加同一成员最后一次 Event 9
处理前后及首次 DOWN 的只读账目。名义源 3000 ms，观察 30 s，首故障停，
不重复、不设 AP2 停点、不采 RF。正式回调、数字消费、正常 STOP/RELEASE、
双方资源清退分别核对。晚到完成只补充解释，不能修补 live 账或证明空口送达。

以下路径相对 artifacts/ws63-audio/。hi3372-media-credit-tail-20261213/
的 host-final.log 记录 272 项工具测试，package-audit/audit.json 逐扇区复核
293 个安装和恢复扇区。原 FLOW、CLOCK 各两份离线结论逐字节保持。复核命令
见 tools/ws63_audio/hi3372_peer/README.md。hi3372-tail-window-20261213/
的 plan.json 固定两端版本与判据，verified-pack/manifest.json 绑定安装包
3f86bd7913c24a3950ccb4e4a2d0e85b22c86eac33fb45428afb9c7282d8000d
与恢复包 b1273c21dc47052b1225492ccd9c0d7fc3ae839853283a23253e61619476927e。
309 必须新读回匹配旧部署。方格原 ACPU 范围内 [0x2d000,0x152000)
先独立读最后 4096 B，再读全区核对 CLOCK 与扩展原像，写后读回整区，
保留尾部 3280 B。离线通过阶段尚无 TAIL 实板结论。

### 2026-12-13 TAIL 实板 1/1，309 首次发布前拒绝

**失败，未追加轮次。** 源 0 s，正式回调与消费均无样本，无 RF、CRC 解码或唯一关联包。
证据在 artifacts/ws63-audio/hi3372-tail-window-20261213/。冻结 daaf426bd，
方格 96e8c2c75，309 复用 31ab79fa0。221 项 SHA256SUMS 的 SHA-256 为
b336d2e3ca1c573c970a7615af0dc416d83c69897cb1feef011fbfa842bc2fd1。
在证据目录执行 `sha256sum --quiet -c SHA256SUMS` 可复核。离线工具见上节，
原始 UART 的 SHA-256 为 8f578f11c32d13cadcb3416480c41e5d118fc5fa1c8cf7f9e316d00978e0e244。

* **实板安装通过。** verify-309.log、readback309/result.json 核对 309
  [0x230000,0x3c2000)，ee9cbac2…，读前读后运行。方格 PMU 请求已发出，
  ram-loader/pmu.log 的调试释放报错，退出码 1。独立 P2 握手和 loader
  完成，flash3372/events.jsonl 证实写前分读扩展和整区相符，写后全区
  263b8fcfde2f3e71833a5e11069594277d747180f82c36fc2b03a6ce3a02f0c4，
  签名应用逐字节一致，尾部未变。first-boot 和 hi3372-boot-records 通过。
  两端观测进程退出 0，设备占用检查通过，仅表示采集结束。
* **控制事务部分通过。** observed-3372/native-open.bin、native-member.bin、
  host-paths.bin 中同代 1、连接 1、组 8、槽 0、成员 0x00a2，SSAP OPEN
  响应 020201000200，成员 UP，双路径 ready。309 UART 第 79–115 行有
  AUTH_READY、OPEN_ARMED。没有双端 READY。未补录完整 B0/B2 或推断真实首事件。
* **首个明确失败。** UART 第 169–172 行和 review-unstarted.json，
  第一次预检通过。发布前第 1 次 guard，stage=2、reason=4、-7，
  参考 166→167，已构造，未发布、未调度、未保留、未消耗子安全身份。
  ws63_native_iob_start.c 的 reference_check 仅在重投影成功且粗或细时刻
  变化时给出此原因。无法从该固件恢复具体偏差。检查尚未进入 CLOCK、
  LEAD 和最终信道图复核。首末共 4 次预检，板内相隔 29443 µs，
  父参考 51520→51760，相对约定 51720 从提前 200 tick 到已过 40 tick。
  这是参考时域差值。未记录中间两次原因，不能推断每次等待相同。
  最后 -1 不能代替首个 -7，末次 PUBLICATION_GUARD 空记录不能推翻第一次。
* **媒体未执行，故障清退不完整。** 方格 media、media-boundary、
  first-tx-icb 原始区全零。first-handoff.err 明确缺失媒体边界，保留三个
  离线退出码 1。cross-check.py 单独复读二进制，按设计无末笔关联。
  同成员 DOWN 原因 16，顺序 1，行 pending=0、全局 16，成员 Event 9 为 0。
  不能验证末笔归还。未提交撤路，host_clear=0，未正常 STOP/RELEASE 或组清退。
  309 REARM_RETIRED 已停驻，未提交也未接收，池占用 0，credit 2。未测内容、
  重复、缺帧、补零、消费率或时延。FLOW/CLOCK 的零回调问题仍独立。

下次实现仅针对该次映射变化后已完全回滚的事务，重取整个参考并复核，
不改已协商 instant、投影相等条件、lead、相位、保护或原截止点。

### 309 首次投影变化的有界重检，主机与 SDK

TAIL 只证明第一次发布的参考变化和最后一次已过期，未量到中间每次唤醒。
ws63_native_channel_poll 对已批准的 T 侧加密 GFSK 2 MHz 首次 OPEN，
仅当第一次发布前因更新参考产生实际投影差异、原生已回滚、未调度、
未保留且未消耗安全身份时，在原任务同轮完整重取一次父连接。按第一次进入时
的预检计数限定，二次捕获 BUSY 也不续发。要求新参考不回退，保留原 wire、
代次、安全身份、资源复核、首图、相位、时钟和 lead 判据，取内外原期限较早者。
不重入构造栈。新 QUERY_VENDOR_REPROJECT 由原退场入口输出首次预期和重投影的
粗细时间、重取参考及 poll 结果。BUSY 可能仍在等待真实原生观察。

复现路径以 artifacts/ws63-audio/ 为根。hi3372-publication-refresh-20261213/
记录父提交 201578df、源码补丁与 sources.sha256。按 build.sh 换新输出名构建。
主机沿用 Clang / Ninja / AUDIO_SANITIZERS=ON，关闭不可写的 ccache 后，
`cmake --build "$H" -j8`、`ctest --test-dir "$H" -j8 --output-on-failure`
全部 1805 项通过。H 为由 src/application/ws63/ws63_audio 配置的主机构建目录。
test_native_channel_vendor 运行真实通道所有者和投影，父采样、原生构造及安全身份为
夹具。17 个分支含二次变化、旧参考、父忙、超期、取消、保留、已消耗和已发布。
模型使用的 1 µs 变化不代表 TAIL 实测。

build-fangge-media-309-refresh-20261213/ 的 SDK 构建和链接检查通过。
linked.asm 中 0x279760 和 0x2798c4 经 0x2798dc 调用同一 0x2791ba，
0x2792e0 进入原 start_into。ELF 15adbe1f4f5bc154eb60f672d4a194a4761325b07cdd75c3a458ff6145feaca4，
签名 0a20699bd9c37b7815d24049d300d4984e8158e6bef761f180f3486849986ce6，
FWPKG 274debcbffeb2621b213e758e5b2052f2d52c10a05fd683a51c4fc0c8fa1b327。
未烧录，未证明建链恢复或双端媒体可达。

### 方格 STOP 的两处本地修复，未实装

**故障退场。** 原 peer_local_audio.c 在关闭接收后只查一次 idle。以实际
0xa4 包装器和线程屏障将已发布、尚未走完 fsm_free 的一笔借用保持住。
旧版在 DOWN 后不再核查，最后借用归还仍漏掉取消。原失败在
hi3372-stop-retirement-20261213/baseline.log。新版本在原 STOP 开始的
2 秒保护期内复查同代借用，结束后只取消已发布槽，超时保持隔离。夹具 o
在 1 ms 归还后取消 1 帧，p 在 1750 ms 时失联，仅再等待剩余 250 ms，
不回收仍在借用的槽。旧 TIMEOUT、零回调或 TAIL 首次建链失败不能由此解释。

**正常 STOP。** peer_iso_group.c 在原短锁下复核授权、代次、组和成员行。
全局额度恢复还要满足本成员 pending=0、Event 9 返回数与配对数一致、原始
完成数和实际扣减均等于受理数。重复发布、提前移除、未返回、错代或不完整
记录均不能授权成功。无提交且无成员事件时可静止，不算媒体通过。
不借用 DOWN 后的观测值，不手动补额度，不在断链后重发已失效的撤路请求。
夹具 q 全局额度已满但成员未完成时 2 秒后保持故障。r 在成员账恢复后
120 ms 时完成，两例已在原时间轴消费 300 帧。未解决原厂异常 DOWN 后的
路径和组清退，仍须实证。

**命令和证据。** 见 tools/ws63_audio/hi3372_peer/README.md 的 STOP 回归。
artifacts/ws63-audio/hi3372-stop-retirement-20261213/ 保存 cc0c4972 基线、
firmware.patch、source.sha256 和 build.sh。主机 14 个 CM、10 个 AP、
18 个媒体、58 个成员及路径场景、272 项 Python 测试通过。regression-check.json
与 TAIL 的 42 份路径记录、14 份媒体记录逐字节一致。
SDK demo_bmic_rx 构建通过，ELF 5404b91e788de7bd1358f18eadb6c903b2f9ce11b4902b710187dcbef7ebd362，
签名 4deb950bf18bfb92bf2221ed5d39d80d3b27afae9ef46e6ffea0e53f504ddf15。
link.json 由 sdu/check_link.py ELF LLVM_BIN --native-media --first-tx 生成。
stop.asm 确认 0x7005e64a 调同成员检查，0x7005bbc8 读取 Host 行。
未用于已结束的 TAIL 窗口，不修改其失败结论。

### 双端候选的验证界线

截至 cc0c49726 与 6aa376d09，309 和方格修复只完成各自 SDK 构建。
板上仍是 FLOW 309 与 TAIL 方格。下一个独立判别应只换 309，保持方格 TAIL，
在核对现有资源、候选身份、实读原像和新配对收据后再冻结。当前观察器白名单的
TAIL 对应 FLOW，旧收据不能授权新镜像，也没有追加相同 TAIL 实验。
未获得原厂 DOWN 后的实际撤路、组清退证据。

compare_native_parent.py 遇到 QUERY_VENDOR_REPROJECT 时，额外核对代次、epoch、
首次拒绝与未发布状态、粗细时间范围和实际差异、重采顺序及最后预检。
判据保留原父图、安装、校验和调度读回。新记录本身不证明发布成功。
hi3372-publication-refresh-20261213/review-tests.log 为 272 个工具测试。
同目录三组 independent.json 和 media.json 重放输出与各原目录 independent.json
和 media-availability.json 均逐字节相同，六个退出码都是 1。

### 2026-12-13 REFRESH 只换 309，实装前冻结

309 采用 cc0c49726 的签名 0a20699b…、包 274debcb… 和 ELF 15adbe1f…。
方格沿用 TAIL 96e8c2c75，不混入 STOP 修复。仅一次，复位后正常建链，首故障停。
加密 2 MHz GFSK、320 B / 10 ms、名义 3 s 源，观察 30 s，不开 AP2 停点或 RF。
先判定首次映射变化是否发生、重检是否执行，再按原判据验证安装、双向 START、
正式回调、内容、消费与资源。无投影变化时不能证明现场触发了新分支。
不重放 TAIL，不以启动恢复替代其正常清退。

证据相对 artifacts/ws63-audio/hi3372-refresh-window-20261213/。
preimage309 的本次整区备份 [0x230000,0x3c2000) 比对 FLOW 一致，恢复包取
build-fangge-media-309-rxpd-20261213/ws63-audio-app.fwpkg。预期候选整区
db881de8ac64cee4d581d8afd7f3b70ac040196a5153c72c1bb757c817645cde，
1646208 B 加 384 B 擦除填充。preflight3372/result.json 和 records.log
核对应用与 BT 代码身份、断链、零待办及前轮记录保持，读后恢复运行。
此前 host_clear=0 的事实保持。plan.json 及 deploy.sha256 固定条件和工具。
主机 272 项方格、36 项耦合器工具测试通过，三组历史各两份原 FAIL 一致。

### 2026-12-13 REFRESH 实板 1/1，数字媒体失败

冻结提交 940e6f603，部署和观测脚本为本次留档，禁止按旧命令重复上板。
相对目录 `artifacts/ws63-audio/hi3372-refresh-window-20261213/`。
171 项 frozen.sha256 的 SHA-256 为 1ccf1c260286059d86a6f163032a8655a0c16049db9da685521a54d08cecdb3e，
218 项 SHA256SUMS 的 SHA-256 为 77145dfcc24b9c576993a8c192c46ecaacab31d74b4539a11212250d6f782aa5。
plan.json 固定源代码、ELF、签名、FWPKG 和 bmic。方格 G 正常软件复位，未改 TAIL。
309 T 写应用后 AP1 实读 1646592 B，SHA 与上节预期一致，签名段和填充均逐字节匹配。
见 flash309/metadata.json、readback309/result.json、owners-after.exit。双方采集退出 0，
独立控制与媒体判定均退出 1，首个方格 Host 下交单项退出 0。未重试或恢复旧镜像。

**实板边界。** 方格记录在 observed-3372/，309 行号对应 observe/23121309.uart.bin。
同一鉴权事务 OPEN 响应 020201000200，方格组 8、标签 0、成员 0xa2 UP，
两次 0x280d 都有 0d280100a200 及方向回调。309 第 129 行本地 handle 1、
associated=3、tx=rx=1。216–221 行一次预检，发布前后参考均 180，
投影 71067+14 µs 未变。无 FIRST_START 或 REPROJECT，未触发 cc0c49726 的重取分支。
PHY 283 次检查差异 0，实读 env_group=80、sed100=26、sed156=13、bw_tx=bw_rx=1。
子 SED CRC 首次前、后及末次均 0x00159a，285 次检查无差异。属于本地读回。
有 READY 但缺 QUERY_VENDOR_OPEN_RX_SCOPE、上下文及 RADIO 行，
independent.json 保持 conditional_radio_unverified，不补认完整安装判据。
audio_control.c 的 retire_failed_control 在 pcm_attached 时跳过了另两条退场路径
使用的 query_open_ingress_report。此处只影响观测，不解释零回调。

| 实测 | 方格 G | 309 T |
|---|---|---|
| 正反向 START 后本地源 | 1.367750 s，首末生成跨度 1.342250 s，生成及受理 135 | 首帧至观察到停止 1.026916 s，首末生成跨度 0.979810 s，生成及受理 99 |
| 首个已证 TX | first-tx-icb.bin 偏移 68 起 329 B，a4a200440100004001，PSN 0，320 B 为 0x1001–0x10a0 的小端序列，返回 0 | 172 行 320 B 在本地事件 17 装载，result=-14 保留 UNCONFIRMED |
| 最早已证 RX 界线 | 已绑定，四份边界累计 ICB 入口均 0 | 139 个 DONE，104 个 0x8001，29 个 0x8010，状态通过的 6 个原长和返回长度均为零。无内容入队 |
| 有效回调、数字消费、补零 | 0、0、0 | 0、0、0 |

无有效接收样本可核对内容。没有逐帧无线丢失率或跨端时延结论。两端源均未达到名义
3 s，30 s 是观测窗口。RF 未执行，CRC 解码与唯一同包均 0。E310 独立预检不并入。

**309 首故障。** 186–210、224、241–243 行，首 16 项的事件 3、4、5、8、10、11
已占全部 6 个合格项，按同一代容量与总数可推出序位 13 至 139 均异常。不能给每个
异常补造事件号。首个非零错误桶序位 18、事件 17、槽 1，原始 0x80d0、10384，
掩码 0x8010，长度字段 324。其余 28 项属同桶，未读错误载荷。按本机原厂分支
这些 othererr 不进入长度查询。与本地首个 TX 装载同事件，未证因果或对端包身份。
359–362 行无 RX 看门狗 -8，距最后 RX 基准 1005247 µs。147–148 行是未静止快照，
tx_error=98 不能计作空口失败。161、258、337–338 行提交、装载、退还、收集均 99，
两池、TXPD、缓冲及在途归零，credit=2，故障停车。未完成正常 STOP、RELEASE。

**方格末笔。** 按 96e8c2c75 的 peer_iso_group.c，media-completions.bin 的 live 账
要求活动成员。事件 9 共 131 次，另有 2 次其他句柄。同成员 129 次返回、计数和 135，
其中 128 次证实活动期变化 134，conflict=1。独立 media-credit-tail.bin 中同一
行身份保留，连接字段已清（state=0、conn=0xffff），三点 flags 均为 0xab。

| 本地锁序 | 阶段 | 成员事件/返回 | 数量和 | pending / credit |
|---|---|---|---|---|
| 257 | 首个 DOWN，原因 16 | 128 / 128 | 134 | 1 / 15 |
| 258 | 末笔进入 | 129 / 128 | 135 | 1 / 15 |
| 259 | 末笔返回 | 129 / 129 | 135 | 0 / 16 |

末笔在 DOWN 后归还 1 个 Host 额度。保持 live 账冲突和原 cross-check.json 的
no_conflict=false，不能用独立行变化回填。没有两次撤路提交，host_clear=0，
没有正常 STOP、RELEASE 或组清退。方格 6aa376d09 未安装。
verify-boundaries.py 按原始布局独立核对两本账、首向量、状态分组和时长。

仅离线复核，保留前两项重放的失败退出码。

```sh
t=artifacts/ws63-audio/hi3372-refresh-window-20261213
p=tools/ws63_audio/hi3372_peer
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$t/verify-boundaries.py" | cmp - "$t/verify-boundaries.json"
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
python3 -B "$p/media_evidence.py" --first-tx "$t/observed-3372"
```

### 309 故障停车后的 OPEN 证据补全

REFRESH 的 335、337、338 行可见控制静止、资源复位和故障停车，但没有原生
OPEN 记录。旧 ELF 在 0x25490a 调 rearm。只有 retire_prehost_control 以及正常
退出调用 query_open_ingress_report，导致已接入媒体的故障录不到 B0/B2、地图与计划。
新实现沿用 ws63_native_llcp.c 的 vendor_retired 同 ACB 与代次快照，在
audio_control.c 的已挂接、非自动重连 QUERY_MEDIA 退出中成功停车后报告一次。
不在活动流、BUSY、ISR 或接收回调中输出，不放宽静止条件。
未能停车仍缺证据，原始历史不会补记通过。

在 3f47b1552 上构建。见 artifacts/ws63-audio/hi3372-parked-ingress-20261213/ 下
build.sh、link.py、link.json、parked.asm、candidate.sha256。15 项工具测试及 SDK
通过。新 ELF d6b66e81… 中 0x254920 调 rearm，0x254926 非零跳出，
0x254932 调停车报告，0x25335a 跳入原报告。两条新增边在旧 ELF 均不存在。
签名 bc2d1fde454e15244700425ed9fe1538d0e5ef7f2d0ff2d01f17e60f7a5659bd，
FWPKG aa0890947033c4305ab0c461534f59c63c461e5ac24ed9be45877a427746598b。
未烧录。静态调用关系未证明实板 UART 完整性、链路交付或正常释放。

### 方格 G 故障后退组候选，尚未上板

**输入证据。** 以 3321eb978 为父提交，沿用方格签名 bmic
79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36。
REFRESH 的末笔完成在 DOWN 后，原程序忽略了两条本地路径取消函数的返回值。
原始记录没有这些取消位，不能倒推出新条件当时成立。原正常 OPEN 和路径
保留同一回调所有者。业务长度、时隙、鉴权、窗口、播放和 credit 均未调整。

**静态核验。** 该镜像 0x78be4 为状态到分派表的索引。间接表中 0x12804
在状态 0x149、0x14a、0x14c 指向 0x53666，0x14b 指向 0x536a2。
0x53688、0x53692 调用 0x535ac 后，组仍存在时 0x5369c 进入
0x53230 → 0x51adc。状态值 15 的分支也能到达这里。0x51b30–0x51b4e
有成员遍历、释放及清槽。完成不能证明此后代码已经执行完；拒绝也不能证明
旧组仍在。verify.py 将三个指令区间共 378 B 与同一签名文件重映射比对。
未以静态路径推断本次实际 Controller 状态。

**处理。** peer_configure.c 保存本地取消结果并复核匹配 CM 已断开、无待办；
peer_source_identity.c 核对反向请求 CLOSED、应答已返回。peer_local_audio.c
要求同代 AS 源退出、两向已启动、故障 STOP 在原预算内完成本地收尾、无占用槽、
ICB stopping 且 in_flight=0。借用超时后才返回也不补认成功。

peer_iso_group.c 在原应用任务和短锁内核对同组、同成员、双向路径均已取消、
DOWN、已清连接的原厂成员行、pending=0 和实际初始 credit。活动账已全额
回收时，或仅最后一次冲突且独立快照严格证明 DOWN → 末笔进入 → 末笔返回
及精确差额时，才在锁外沿用一次原厂本地退组。不会在失效成员上重发 0x280e。
组命令的受理、实际发送、原始完成、Host 退休和行消失分开核验。固定组 8
应读到 a10428010008、0428010008（类型 2）和同正文的 Host 完成（reason 0）。
原有 500 ms 有界等待不重试。无足够证据则保留所有权。

phase 8 只表示故障后的原厂组命令和 Host 行移除证据一致。保持旧 RX 绑定停止、
阻止重入和重新分配，退组入口仍返回 false。正常清退必须是 phase 4 且满足原
OPEN、成员、撤路、STOP、RELEASE 和资源要求。既不回填 live 账，也不解除旧资源
隔离。真实 Controller 引用何时结束、如何安全重用，仍需另证。

**验证。** 见 artifacts/ws63-audio/hi3372-fault-group-20261213/。build.sh 为
SDK 命令，source.sha256 和 checked.patch 记录候选。283 项 SHA256SUMS 的 SHA-256
为 d5e7577b021203fead0fa7ab28d4c43064664349564150ce1c34be230f17cac9。
SDK demo_bmic_rx 通过，ELF e97f47699a399cca29007fb2ab8525a93eb81ee800b2ad67dd5867a421b51a23，
签名 9f6dcf5ae07e9ad65e53f39b5e40094c1e54e872f9d9ee12ead86a87116607b3。
link-fault.json 和 group.asm 显示 0x7005d258、0x7005d270 复核控制和端点，
0x7005d410、0x7005d426 读取额度与组，0x7005d608 调用原厂退组。
旧 STOP 候选缺失新增调用边，负对照见 stop-only.err。

按 tools/ws63_audio/hi3372_peer/README.md 重现。66 个成员与路径场景、14 个 CM、
10 个 AP／路径、18 个媒体场景、272 项 Python 测试通过。C 测试使用模拟 SDK，
分别验证状态所有者、原始命令及异常退出，未在同一实板任务完成联调。与 STOP 候选
重叠的 14 份 control 和 42 份 paths 二进制夹具相同，两份 REFRESH 历史重放仍为
退出 1 且内容不变。此候选未烧录，未新增硬件、RF、第三方或长测通过项。

### 2026-12-13 FAULT / PARKED 部署及取证边界

方格 G 使用 f4cd7051b，309 T 使用 3321eb978，两项改动分别在断链清退和
故障退休后的记录出口，均不调整媒体运行参数。固定一次鉴权连接，名义双向源
3 s，16 kHz、单声道、LE16、320 B/10 ms，观察 30 s，首故障退场，无重试。
不得用本轮比较两项改动的时延收益。保留原 REFRESH 的控制和媒体 FAIL。
计划及安装、恢复包在 artifacts/ws63-audio/hi3372-retire-window-20261213/。
方格整窗 [0x2d000,0x152000)，TAIL 前像 263b8fcf…，FAULT 后像 008d0c50…，
两个包的哈希见 verified-pack/manifest.json。309 [0x230000,0x3c2000)，
REFRESH 前像 db881de8…，PARKED 后像 84a9070f…。仅预期哈希，是否实装另记。

新 ELF 的 35 份快照范围逐项核对符号和 map。增加原 AS 双向路径、取消及本地
STOP、额度失效和两类 Host 组计数/列表端点，仅读取固定对象，不解引用旧链表。
同代同成员 READY 加取消位仅说明本地停止借用。核对退组时仍需同代
0x2804 传输、Controller 和 Host 回执、匹配原厂行移除及无迟到污染。不能用
phase 8 补认正常 RELEASE 或允许新会话。双向内容、消费与 TX 实际结果另验。
离线 275 项通过，CLOCK、TAIL、REFRESH 六个原报告逐字节一致，仍返回 1。
见 host.log、replay.sh、replay.log。早期 mock 只替换单一 TAIL 全局名，改用
同窗签名集合后通过，首失败保留在 tests-first.log。尚未据此判硬件通过。

### 2 MHz 信道选择与零回调判别

**标准与静态证据。** 参考本机 T/XS 10002 V2.2.0 §6.10.3.2–3 和表 45。
文本在 artifacts/ws63-audio/radio-reference-20261102-r2/T-XS-10002-2025_V2.2.0_.txt，
SHA-256 19c117b710a66ca24a17defb6f90e77a62481675eba7cdbc6a3665fdc7a07ad5。
2 MHz 可用中心是 RF 编号 2 至 76 的偶数，排除 22。换算物理序号时跳过 RF 0、22。
PARKED linked.asm 的 0x338926 对协议图按 54 55 15 55 55 55 55 55 55 15 取交集，
0x3519e8 另做 SED 排列。固定 bmic 79ff4ed4… 的 controller-mapped.asm
（hi3372-llcp-rx-dispatch-20261206-r1/）0x3ebc4、0x3c6a2、0x3c652–0x3c69c
存在相应五半字写入及 2 MHz 掩码，0x3611c 另有相邻位合并路径。
309 的 ws63_native_iob_config.c 每事件将父图写入 LM 和 SED。B2 父图、首预约及
每次更新的有效期校验仍需保留。未读到本事务方格子 SED，无法确定运行时分支。

**模型。** map_replay.py 以 OPEN instant 加事件编号乘 80 为 G 侧时隙，使用 309
同步字实读与 PID 重编码交叉核对，分别模拟随父图更新和保持首图，每种再比较交集
和相邻合并。用 live 变化点重建 309 图，不把 READY 延用到全程。前提是每个事件
有一个 RXPD，未另行验证硬件是否还筛选频点。7 项主机测试通过，回算输出在
hi3372-retire-window-20261213/previous-maps.json，三份旧 UART 哈希均匹配。

| 窗口 | 启动事件 | 可定位状态 | 预测同频，交集随父 / 交集保持 / 合并随父 / 合并保持 |
|---|---:|---:|---|
| FLOW | 16 | 16 | 7 / 7 / 6 / 6 |
| CLOCK | 134 | 21 | 58 / 44 / 44 / 44 |
| REFRESH | 139 | 21 | 65 / 36 / 43 / 36 |

**结论范围。** 交集两种模型在已定位的预测异频项都看到 bit0。预测同频项也有
bit0，未逐项定位的状态不能反向分配。REFRESH 事件 12 已切第二图，17 的
0x80d0 长度字段 324 在四种模型都预测 RF 8，需单独排查。以上是判别线索，
不能据此命名错误、冻结产品图、替代双端 live 图或认定无线实测信道。

### 2026-12-13 RETIRE，首次 START 前断流

**实板 FAIL，1/1，无重试。** 证据根为 artifacts/ws63-audio/hi3372-retire-window-20261213/。
方格 G、23121309 T 保持 320 B/10 ms 与既定条件。名义 3 s，观察 30 s，
未进入源运行。没有可报告的首末帧时间或交付率。设备保留本轮应用。
观察器 002a2fd3c，plan.json SHA-256 为
8296cab2e1eec05f9c9255f0ac76b290cc5c28101dc9b60f357b39143e6d39ef。
frozen.sha256 覆盖 191 项，SDK 文件、命令和原始读回按 plan、deploy.sha256、
flash3372、flash309、readback309、readback3372.json 核对。

| 项目 | 方格 FAULT f4cd7051b | 309 PARKED 3321eb978 |
|---|---|---|
| ELF | e97f47699a399cca29007fb2ab8525a93eb81ee800b2ad67dd5867a421b51a23 | d6b66e81def449dbb4ce4e95ee0f1a13ea1a61765ba2209dd8a4b768c2254b81 |
| 签名应用 | 9f6dcf5ae07e9ad65e53f39b5e40094c1e54e872f9d9ee12ead86a87116607b3 | bc2d1fde454e15244700425ed9fe1538d0e5ef7f2d0ff2d01f17e60f7a5659bd |
| FWPKG | 9a43cee6868a182662c157baac7994b7110f10698290cb42ea9cc8f26e3549df | aa0890947033c4305ab0c461534f59c63c461e5ac24ed9be45877a427746598b |
| 实读区间 | [0x2d000,0x152000)，末尾保留 304 B | [0x230000,0x3c2000)，末尾 384 B 为 FF |
| 整区 SHA-256 | 008d0c50945b1327f78d2b5d1b18901c49aecb7cde1652adaa857e9f6acc5ba9 | 84a9070f3da90d59f83546ab8604fefe70f8bc5f0fc9b941d0b19155be77987a |

**安装证据。** 方格原厂 BT 79ff4ed4… 未改。保留 PMU 请求后 OpenOCD
debug release failed 和 install-3372.exit=1。P2 收到实际加载握手与写入回执，
旧脚本末尾把空扩展和原区最后 4096 B 比较造成失败。离线逐字节核实前像、
末扇区、整段后像、ACPU/BT 运行身份及 35 份记录后才开始试验。
两端观察进程均退出 0，只表明采集完成。

**直接记录及判定。** 两端本地连接号分别为 1、0，各自代次 1。按已鉴权父链、
同次 OPEN、组 8、槽 0 及方格成员 0x00a2 关联，不比较两端本地句柄数值。

* observed-3372/native-open.bin 记录 020201000200，native-member.bin 记录 UP 一次，
  host-paths.bin 两方向 0x280d 完成均为 0d280100a200。309 UART 第 127～133 行
  见 associated=3、tx=1、rx=1、op=2 成功，随后 op=3 返回 -8。
* 方格 media-methods.bin 的 START 返回值由 UINT32_MAX 变 0，响应次数 0，
  started=ran=0。反向请求未见。未观测到该 START 的实际发射，309 没有
  SERVICE_MEDIA_REQUEST 或 SERVICE_REMOTE_CALL。尚不能判是未到达、准入早拒还是
  响应路径故障。OPEN 全周期判据还包含退场，原始 independent.json 继续失败。
* CORE_FAULT origin=2、state=3、pending=1、dispatched=1、completed=0，
  CHANNEL_FIRST_FAILURE backend_at_first=586。结合 audio_session_backend.c 的
  start() 可定位后端通知，需区分取时失败和后端等待期限。核心快照距其操作期限
  尚差 3049 μs，不能用不同采样点否定后端超时。REFRESH 曾进入流中才出现接收
  监视超时，两次 -8 分开。
* 309 共 115 个 DONE，80 个原始状态 0x8081，掩码签名 0x8001。其余 35 个
  读取长度均为 0，入队 0。map-replay.json 只定位 19 个事件，四种模型在
  115 个事件预测同频 37/35/35/33 次（随父交集、随父合并、保持交集、保持合并）。
  无法由这轮空载状态推算 PCM 丢包。原生事件 115 的 -9 另记。无 IQ，见
  coupler-rf-evidence.md。
* 309 发、收、消费、补零均为 0，TX_LEDGER free=2，故障退休后 TXPD、缓冲、
  队列和公开池归零。方格 media、boundary 和首次 ICB 对象未初始化，
  无正式交付和消费证据，无法核对媒体 credit。方格成员 DOWN 一次、reason=16，
  两个路径对象均 state=2/cancelled=1，独立 cancel/stop 标记均为 0。
  0x280e 两向和 0x2804 提交均为 0。phase=7，Host 计数 [1,0]，列表非空。
  不能认定 STOP、RELEASE 或复用安全。现有失链退组前置条件包括已启动、本地停止
  和真实发送完成，本轮没有进入该分支。保留隔离，禁止强制清表。

**只读重现。** 首次 first-handoff 因缺媒体边界退出 1，raw-boundaries.py 对已
启动源的断言也未满足。原输出保留。另用 no-start.py 直接解码快照，核对组计数
从第 8 个零基字开始及 309 本次 UART。退出 0 表示失败证据内部一致。
SHA256SUMS 的 SHA-256 为 069cc86aee6092ecbef033acce3b62d4c8228ad81b44c246bc3e66f8d7419d55。

```sh
r=artifacts/ws63-audio/hi3372-retire-window-20261213
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/no-start.py" | cmp - "$r/no-start.json"
python3 -B tools/ws63_audio/hi3372_peer/map_replay.py "$r"
```

生成汇总清单后 map 重放会多出清单核对结果。继续分别追踪首次 START、未启动
失链退场和已带载零回调。无新 OPEN 对照、实际 PCM 长测或标准 0x0022 互通结论。

### RETIRE 后续只读证据，AP2 START 已到 309

**补充前一节的首个缺口。** 23121309 仍在停车状态。单次 AP1 连接，前后
CPU 都为 running，未复位、未暂停或再运行媒体。原始目录
artifacts/ws63-audio/hi3372-retire-start-309-20261213/，50 项清单 SHA-256
61d23900e8669e1e95843470602dec6bc5ff7a8951d97e2e36df13dc78a3b042。
readback.cfg、openocd.log、command.json、0x*.txt 与 independent.json 分别保留
读取范围、状态、命令、DWARF 和独立复核。每轮读取 19 段、580 B，两次一致。
本次仅复读镜像前 64 B，整区身份取自前一节。镜像、启动、连接和会话按留存数据
关联，双读不能保证原子快照。

* **直接观测。** PARKED 的 bindings[0] 代次 1，收 12 次，四槽 head=count=0。
  末两槽有效字节为 13 03 11 00 02 02 01 02 和 13 03 11 00 03 01 02，
  方法句柄 17。原先缺失的 START 已到达 309 入站队列。response_serial=1，
  deferred_serial=0，仅 AP2 CONFIGURE 有已知延后记录。没有第二次延后证据。
* **同板推导。** ws63_native_ssap.c 的毫秒时钟按 TCXO 微秒向下取整。
  audio_ssap.c 在请求分派或错误响应时记录 peer_deadline_ms。按最后完整请求、
  38480 ms 和 AUDIO_SSAP_REQUEST_MS=30000 回算，轮询起点为
  [8480000,8480999] μs。OPEN_TIMING.ready=8490916 在路径安装前。
  OPEN_ADMISSION_SCOPE 阶段 10 为 8492119，在关联提交后。轮询起点分别早
  9917～10916 和 11120～12119 μs。精确分派、出站字节及 RF 时刻未测。
* **后端超时。** token 4 的本地 START 在 8542050 μs 请求，三步轮询数为
  100/0/0，反向调用 0 次，时钟错误 0。最后取时 9541819 比原期限 9534991 晚
  6828 μs，核心先前采样 9531942。两次取时解释了核心尚未到期、后端却报告 -8
  的差异。入口已到而未进入正常 START，优先修复早到的响应层次。
* **验证边界。** 复现见 tools/ws63_audio/hi3372_peer/README.md 的 retained_start.py，
  7 项测试通过。证据一致性与协议成功分开计，原版实板仍为 1/1 FAIL。

### 309 早到传输请求的响应层级

**标准。** 本机 T/XS 30003 V1.1.0 §8.2.4、§8.2.5 方式一和 7.1.3 结果码表。
文本 service-wire-milestone/standard-30003.txt SHA-256
2ea583928eb50ab961a02dcbd3ce025e348efc750104f974bcf9ccdd51810c58。
未关联访问点应在音频流控制响应中返回不可执行。表中有明确的 0x0C 行，随后
RFU 起点也写 0x0C，沿用当前协议栈按单独列出的结果码编码。OPEN 受理后仍需
原厂成员建立与通道关联。方格收到 OPEN 回复才会创建成员。

**修复与主机复现。** 在 WS63_AUDIO_QUERY_MEDIA 受保护的单对单入口，用同一条
13 03 11 00 03 01 02 运行真实 SSAP 与 AS owner。旧入口把 12 作为方法错误
返回，编码 01 00 13 11 00 0c。现在同代次已配置、未关联的 AP2 走现有 owner
产生 14 03 03 01 02 0c。仅返回该次拒绝，未排队、未预留异步令牌、未启动。
关联完成后须另有真实 START，成功路径保留原异步确认。输入错误、并行请求、
安全、期限、失联及生命周期门槛保持。未观测到旧板实际发出的响应字节。

**验证。** 证据目录 hi3372-start-result-309-20261213。before-wire.log 保留旧码。
after.log 为沙箱 ptrace 下的 LeakSanitizer 环境失败，主机同一构建启用 ASan、
UBSan 和泄漏检查，host.log 10 项、other.log 12 项通过。主机复现命令如下。

```sh
src=src/application/ws63/ws63_audio
w=$(mktemp -d)
CC=/usr/bin/clang cmake -S "$src" -B "$w" -G Ninja -DAUDIO_SANITIZERS=ON
cmake --build "$w" -j 5 --target test_query_media test_query_rx_boundary test_ssap test_ssap_events test_native_ssap test_service_owner test_service_session test_service_channel_owner test_service_channel test_service_channel_lead20 test_session_channel
ctest --test-dir "$w" -R '^(query_media_.*|ssap_.*|native_ssap_.*|audio_service_owner_transactions|audio_service_session_completion_isolation|audio_service_channel_request_ownership|native_service_channel_consumer|native_service_channel_lead20|configured_session_native_consumer)$' --output-on-failure
```

**SDK。** 基于 6633ed1e0 和 source.patch，见 build.sh，在新输出名下重建。
build-fangge-media-309-start-result-20261213 的 29 项 query-responder 链接检查通过。
linked-method.asm 保留早到响应与正常异步入口。未烧录，未新增板测。

| 文件 | SHA-256 |
|---|---|
| ELF | 32e479fb1477c1f544050170099a67c577075d09a8d2efbca3f6e9f3732a7ff9 |
| 签名应用 | 20af294093b3dd49a847c5d0eeff63384297a188731b6a7b2a6352929452394f |
| FWPKG | fd1a8391ec4a38d2b421f9946a5cf8e3567bdf0a42f6b4db16512fa364d10a00 |

### 方格 G 同一关联上的 START 处置

**设计与实现。** 309 修复 ddcca71ed。方格应用维持同一已鉴权父链、原 OPEN 和
原成员。peer_configure.c 在 AS 任务中保留第一次的实际结果。首条成功仍走原流程。
只有 SDK 受理且恰收一个 03 01 AP 0c、无其他异常，才检查两条路径的原厂成员
查询、原代次/授权、已关联且未流式的 AP 和未收到反向请求的所有者。全部满足后
可以发一次新的正常 START。0x0c 仅表示本次请求不可执行，不证明对端 READY。
第二次必须独立成功。两个请求共用从第一次开始计的 2 s 预算，同一事务不再延长。
计时取本地固定标尺的系统时钟，任务取结果晚于期限按失败处理。

不在回调内发起操作。无应答、SSAP 错误、重复、拒绝码不符、成员变化和逾期均不
触发另一次请求。原厂方法回调没有在线事务号，实际归属依赖该连接上串行处理和
已结束的第一条拒绝。冲突时不允许启动。v2 记录两条结果独立保存。
这项工程策略与追加试验轮次分开，保留首次 START 的失败。尚不解决从未启动的
断链清退及先前已启动流的零回调问题。

**主机及 SDK。** 证据根 hi3372-start-result-fangge-20261213，构建见 build.sh，
SDK 目标 demo_bmic_rx，未烧录。SDK 原厂 BT 79ff4ed4… 不变。
ELF cbe59559c5bad605725679c58036707efb503e188ae38da62e5eb6c60005b4e0，
签名应用 9353a9708672d9a5879e27f4b7c8b7b41ba742464fbb25a595886e3abceceacd。
新应用 1201328 B，末端 0x1524b0，比旧整区多 1200 B。实装前需按新增扇区独立
核对、保存完整前像和恢复包，不能按旧长度截断。

check_peer_control.sh 首次检查暴露测试夹具未取得 CM 锁，保留 control.log。
修正夹具后 validated.log 通过，14 个 CM、10 个 AP/路径、18 个媒体及 16 个
START 场景。原 18 份二进制与 FAULT 逐字节一致。start-results.json 中仅 fresh
通过方法判据。该主机夹具模拟 SDK、时间和 ICB，在 C 端运行 300 帧校验、消费和
清退。290 项 Python 测试通过，RETIRE、REFRESH、TAIL 原媒体报告逐字节不变。
两端新候选实板、RF、标准互通、正常清退和业务交付均未据此验收。

### 2026-12-13 START 候选核验及退场边界

**定位修订。** RETIRE 仍为 1/1 FAIL。d9da51ac4 的双读已确认 309 曾收到请求。
同一端的毫秒轮询区间支持早到推断，未直接取得本次回复。旧代码重放产生
SSAP 错误。309 ddcca71ed 在音频层返回明确拒绝，方格 333e87ada 仅据对应
结果和同一成员的重新核对决定能否提交一次新请求。分别保留方法第一次和第二次
调用、响应次数、载荷与任务采样时刻。只看到首拒绝和 rechecked=0，无法区分成员
变化、反向请求冲突、路径失效与复核到期。方法回调不提供独立线上尝试序号。
没有 SERVICE_MEDIA_REQUEST 日志也不能排除早拒绝。不得由两端各自时钟直接推算延迟。

**实板退场的剩余阻塞。** 原 RETIRE 的 observed-3372/native-open.json 为
invalid=1、released=member_retired=0。media-availability.json 的 credit_tail
记录 DOWN order=1、reason=16、pending=0、credit=16，成员完成事件 0、外部事件 1。
方格在 START 前未建立媒体额度基线。Host 仍有一组，未见移除提交。
peer_configure.c 的启动前关闭与活动失链分支不同。peer_iso_group.c 在 DOWN 后
不能用旧句柄补提交正常撤路。lost_group_quiet_locked 依赖已运行的双向媒体、
已结束的反向控制及可对账的完成，不能让零发送伪造这些前提。保持旧组隔离。
后续单独验证未启动失链时双路径无持有、反向方法与 ICB 静止、同组正常移除回执
及 Host 列表清空，或按既有恢复约束隔离该失败轮。复位不能补记正常 RELEASE。

**离线核验。** 202abd735 配对与包工具，0e2dc3d6a 观测与重放。未重新开机或
新增实板轮次。证据根 artifacts/ws63-audio/hi3372-start-result-fangge-20261213/。
292 项清单摘要 120739c76d2526527b94506881bc9b71c5c4477aabea32ed6aaf01eeda62eb8c。
生成命令和独立逐扇区比对在 verified-pack/reproduce.sh，需新输出目录。296 项
Python 检查见 observer-suite.log，实际 ELF/map 的 35 项与 Tcl 模拟读出逐项一致。
checked-start.log 覆盖完整 C 控制夹具，16 组结果与原 validated 样本相同。
连续两次收到拒绝并完成退场的主机夹具还复现了未启动的媒体区仅偏移 160 非零，只有同时
核对代次、连接、成员、撤路及 RELEASE 时才独立列出这个全局读数。交付与额度
判据继续失败。历史 RETIRE、REFRESH、TAIL 的控制和媒体各三份报告原样重现。

| 区域或包 | SHA-256 | 证据 |
|---|---|---|
| 方格 [0x152000,0x153000) | f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6 | 原备份预测，待同会话首次独立读回 |
| 方格 [0x2d000,0x153000) 前像 | a960423c12ca43a5dc73a947ffb174a00259bc288381d54b44cca8674824b42b | 旧实读 293 扇区和预计新增扇区，写前须再整区比对 |
| 方格同范围后像 | ad7b3ffd025860e5465b11527b2a6082c2131742504288d0cee4de21845084ff | 保留尾部 2896 B，未实装 |
| 方格安装包 | 0cbc70e5e1ffeccd76967cd441497fce41f66ac69e67fd9c5f7d18c9f2faa254 | 294 扇区离线复核 |
| 方格恢复包 | 73ddaccd6410924a699cdd75e796fedc27f76219f31fd2cd31b5cd91227c215b | FAULT 加预计新增扇区，未在板恢复 |
| 309 [0x230000,0x3c2000) 后像 | a4785422a09ba8d7085eddfb458010a6036f96f2a68123c01dc1e8e7b20ace74 | 签名应用及末尾 320 B FF，未实装 |

```sh
g=artifacts/ws63-audio/hi3372-start-result-fangge-20261213
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH="tools/ws63_audio:$p"
(cd "$g" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$g/verify-pair.py" | cmp - "$g/verify-pair.json"
python3 -B -m unittest discover -s "$p" -p 'test_*.py'
```

**独立验收。** 下一次新窗口须核对本轮两端实际身份、同一成员、两次方法结果、
反向 START、首个带载 TX/RX、实际 SDU 和正式应用回调。未发起源不能计算交付率，
全局 credit、TX 退休和有效消费分别验收。当前 passive_transition 仍锁定早先
PARKED，E310 的本次登录及动态范围须另核实。采集失败、未知 MIC 和未验证的
封装责任不替代端点结论。B4、标准建链与长期目标维持原边界。

### 2026-12-13 START 一次独立双端窗口，部署前冻结

源身份 333e87ada / ddcca71ed，准备与观测以 35d4e6cd8 为基准。目录
artifacts/ws63-audio/hi3372-start-window-20261213/。plan.json 的 SHA-256 为
bff19936b03e5fd39dc4b73f6f94f7c8a1f947c4122a058ef75d348c49b7229f，
部署前 140 项 deploy.sha256 的摘要为
88f5b61562450f431a5b17827ded5c0428174a17e2a2a22654e3d3f44f3a3e3c。

* 实板已核对。方格原应用与 BT 的 code info 一致，preflight3372 中 35 个
  对象和 RETIRE 末态逐字节相同。断链，成员 UP/DOWN 各一次，路径无 pending，
  未起流，仍有一组。采后 allrunning=1。309 在线 AP1 读 1646592 B 与 RETIRE
  一致，前后运行。只允许原厂整芯片复位隔离旧代次，不复用组或回填正常清退。
* 方格先验扩展及完整前像，安装后整区比较，再核对 ACPU/BT 及无连接首启的
  31 个零态对象。309 在此后才允许安装，整区及填充均须核对。见
  verify-3372.sh、verify-309.sh、install-3372.sh、verify-start-install.sh、
  install-309.sh。安装脚本含复位与烧录，不可作为离线重放入口。
* 方格 G、309 T，320 B/10 ms，名义源 3 s，观察 30 s。唯一新变量是配对的
  START 响应及处置。1 轮，不追加重试或活动期停点，失败保留。按前一节逐项
  验收，尤其检查首次及可选新请求的原始回执与同成员身份。仅正常 STOP、
  RELEASE、真实撤路与移组、池及额度归还可以满足正常清退。E310 没有当前镜像
  的已认证采集入口，独立 RF 本轮未安排。未改接线。

### 2026-12-13 START 实装和双端核对

**实板 1/1，媒体 FAIL。** 方格 G，23121309 T。冻结 ac3832040，承接上节的
plan.json。没有重试，没有调参，观察窗口 30 s，名义源 3 s。证据目录
`artifacts/ws63-audio/hi3372-start-window-20261213/`。frozen.sha256 共 242 项，
摘要 `2595816eca783c296d75aa72c482913d7ce5b07ad8fa69a0e80cc1842c769e9d`。
SHA256SUMS 共 338 项，摘要 `742d5366feeb040cfa4796f8124936327ca2c5db4390978c31bb7d48fc985f4f`。

**安装通过。** 以下为实读范围，右端不含。方格下发一次 PMU 请求后调试释放
报错，见 ram-loader/pmu.log，退出 1。未重复请求。随后原厂 P2 实际接收 30720 B
RAM 加载器并回应 5a a5，扩展扇区独立核对，旧整区与前像一致。恢复启动后
ACPU 和 BT 身份、35 项对象核对通过，其中 31 项为零。复位隔离不补记 RETIRE 清退。

| 对象 | 源码和签名 SHA-256 | 整区回读 SHA-256 |
|---|---|---|
| 方格 [0x2d000,0x153000) 1204224 B，保留尾部 2896 B | 333e87ada `9353a9708672d9a5879e27f4b7c8b7b41ba742464fbb25a595886e3abceceacd` | `ad7b3ffd025860e5465b11527b2a6082c2131742504288d0cee4de21845084ff` |
| 309 [0x230000,0x3c2000) 1646592 B，含 320 B FF | ddcca71ed `20af294093b3dd49a847c5d0eeff63384297a188731b6a7b2a6352929452394f` | `a4785422a09ba8d7085eddfb458010a6036f96f2a68123c01dc1e8e7b20ace74` |

**同窗控制取证。** 保护父链已就绪。方格 conn 1、组 8、标签 0、成员 0x00a2
UP 一次，0x280d 两方向均收到 0d 28 01 00 a2 00。309 conn 0，child handle 1。
见 independent.json 的 auth.reports、open 与方格 observed-3372 原始记录。
309 UART 第 129 行 READY，341～345 行保留 B0/B2 与 instant 50840，组周期
80 tick，13+13 tick，双向各 320 B/10 ms。219 行首事件前后和最后的 SED CRC
均为 0x00595c，276 次检查无差异。此处是寄存器值，未测空口 CRC。

* 方格 media-methods.bin 首请求 7146250～7199000 µs，收到一次 03 01 02 00，
  rechecked=0。没有触发首请求被明确拒绝的分支。309 第 133～134 行 handle 17、
  epoch 2 对应 03 01 02 及 03 01 02 00。
* 309 第 135～137 行 handle 22，反向 03 01 02 收到 03 01 02 00，STREAMING。
  方格 media-control.bin 同成员所属连接与代次、令牌 1，执行和响应分别一次。
  两板本地编号各自绑定。未把时间差当跨端时延。

| 本地证据 | 方格 | 309 |
|---|---|---|
| 源、载荷与回调 | 运行 1.356563 s，生成跨度 1.332813 s，产生/受理 134/134，首个 A4 下交 329 B，PSN 0，320 B 为小端 0x1001～0x10a0，四次边界 ICB 匹配数均 0 | 产生跨度 0.969155 s，首帧至观察到停止 1.018671 s，生成/提交 98/98，首个 320 B 在本地事件 13 装载，结果 -14 UNCONFIRMED |
| 有效交付 | 回调、有效、内容错、重复、消费、补零、尾帧取消各 0 | 原生入队、周期交付、回调、内容错、重复、消费、补零、取消各 0 |
| 故障退出 | UP/DOWN 各一，reason 16，phase 8 隔离 | CORE_FAULT -8 时无有效接收，实体池归零，98 次装载、返回及收取，credit 2，parked |

**首处阻塞。** 309 的 135 个 DONE 中，3 个状态合格，均查询长度 0，分派
no_content=3。按 ws63_native_iob.c 的 rxpd_observe 同时按错误掩码与长度分桶，
110 个签名 0x8001 长度字段 0，22 个签名 0x8010 长度字段 324。前 16 个原始
描述符的事件 13 为 0x80d0、word=10384。只有该板 TX 装载与 RXPD 同事件，
未匹配到方格的同包发射。另一方向方格 ICB 入口未见相应数据。不能给错误帧
补做拆头、计作有效 PCM 或断言 MIC 错误。309 看门狗在 9665890 µs 首报 -8，
后续事件 135 的 -9 记录在 9909842 µs，不能解释先前的全部缺失。

**模型和缺证。** 309 在事件 39 切换父图。map-replay.json 可定位 20/135 个状态。
事件 13 在首图，四个方格模型都预测与 T 同频 RF72。63、95 模型同频 RF20。
未取得方格同次子 SED、实际 RF 信道、逐包 MIC 与身份。没有采 IQ，CRC 解码和
唯一关联均 0。两方向源均提前停，不能由两端计数推导逐帧空口丢失或时延。

**故障移组单项通过，正常清退失败。** native-controller.bin 留有 a1 04 28 01
00 08 一次，DLI 和 Host 各一次 04 28 01 00 08。组表双计数 0，链表清空。
media-completions.bin 的 live 账为 133/134，冲突 1。media-credit-tail.bin
序号 257/258/259 对应 DOWN、最后事件前和后，pending 1→0，credit 15→16。
保留这份独立差量和原 live 失败。STOP/final credit 快照缺失，不能把空字段
当成零额度。两条 local path 均 cancelled，撤路命令未提交，host_clear=0。
正常 STOP、RELEASE、成员复用和安全回连均未通过。两端观察器退出 0 仅表示
记录已取回。independent.json 和 media-availability.json 保持退出 1。

离线复核用本轮工具版本，无设备操作。首次下交、图模型各退出 0。原回放脚本
会防止覆盖已有输出，以下命令仅比较现有文件。

```sh
w=artifacts/ws63-audio/hi3372-start-window-20261213
p=tools/ws63_audio/hi3372_peer
(cd "$w" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$w/raw-boundaries.py" | cmp - "$w/raw-boundaries.json"
python3 -B "$p/compare_native_parent.py" "$w" | cmp - "$w/independent.json"
python3 -B "$p/media_evidence.py" "$w" | cmp - "$w/media-availability.json"
python3 -B "$p/map_replay.py" "$w"
```

map_replay 首次在封存前运行，重放时 checked_manifest 应从 false 变为 true。

### 2026-12-13 309 事件轨迹候选

START 的 115 个未逐项定位的状态不做反填。新候选保持原时隙、播放轴、协议、
地址和安全配置。ws63_native_iob.c 在原描述符锁内复用首见分桶，一次取数，
不保存指针。每绑定增加 200 B（含 192 B 半字节分类），两个绑定和退休工作区
在链接符号 calls、boundary 合计多 600 B。描述符 ISR 静态帧 80 B，单独的
rx_event_report 为 144 B，均非完整调用链上界。满后继续原计数，不循环覆盖。
只在任务退场时输出，见 hi3372_peer/README.md 的逐事件接收分类。

主机和 SDK。依据 232355f07 加本节同提交源码，证据位于
artifacts/ws63-audio/hi3372-event-track-309-20261213/，固件位于
build-fangge-media-309-event-track-20261213/。首次使用默认缓存遇到只读文件系统，
保留 build-host.log。CCACHE_DISABLE=1 后 Clang ASan/UBSan 12/12 通过，含
第 385 个描述符、事件回绕、复用、缺 DONE 和桶满。工具 300/300，旧 FLOW、
CLOCK、REFRESH、START 四轮回算 51981 B 与原工具一致。强制新轨迹均正确拒绝。
SDK 构建通过。签名 SHA-256 `39d3a3aef92c9e51f84638ec1b56bd4cd9755b899ede4b26e5f9d5948e21f8ab`。
签名长 1647040，较旧回读右界多 448 B，需另核 [0x3c2000,0x3c3000)。
本节结论仅为构建与主机结果。原始命令、ELF、包身份见 build.sh、candidate.sha256。

```sh
d=$(mktemp -d)
export CCACHE_DISABLE=1
cmake -S src/application/ws63/ws63_audio -B "$d" -G Ninja -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
cmake --build "$d" --target test_native test_query_rx_boundary test_query_media -j 6
ctest --test-dir "$d" -R '^(query_media_|native_iob_abi_model)' --output-on-failure
python3 -B -m unittest discover -s tools/ws63_audio/hi3372_peer -p 'test_*.py'
```

### 2026-12-13 EVENT 单次判别窗口，安装前约束

沿用方格 START 程序与原安装凭证，309 仅改接收观测，源码 edac6bcbf。
artifacts/ws63-audio/hi3372-event-window-20261213/plan.json SHA-256
`6d5abd79ff68ea7f29670df30e9893d1accea34523d0399fad58f905c97298f7`。
预检 verify-3372.sh 经独立 AP 核对方格 35 项均和 START 末态一致，已断链、
phase 8、无 pending、ACPU 和 BT 身份匹配，返回 allrunning。复用方格固件，
仅由原 PMU 整芯片复位隔离旧代次，无活动期停点，不复用隔离组。

309 的 verify-309.sh 已从 AP1 在线读回 1650688 B。前 1646592 B 与 START
完全一致，末扇区双读与 hi3372-peer-309-readback-20261205-r2/application.bin
相同位置、build-fault-stream-node1-20261121-r1/ws63-audio-sign.bin 同位置
均一致。保存可恢复的原始全区 preimage309/application.bin，SHA-256
`4d55a6a1b9fe0913696d85b07940c0da95fccc35d437cd63977c6145e9bbab7e`。
新范围在原已备份应用区内。要求写后整区逐字节一致，核对 3648 B 填充。
工具测试 300+15 项通过，START、RETIRE、REFRESH 的六份旧输出逐字节一致。

计划仅本次新证据窗口 1 轮，方格 G / 309 T。正常鉴权、OPEN、START，
320 B/10 ms，不改缓存、r1、2 ms、credit、时隙。名义源 3 s，观察 30 s。
无重试、无 RF。只要新轨迹缺失、溢出、非连续或不能和原始样本及汇总对账，
逐事件判别即缺证。对照 4 种模型，分别检查首带载前后和图变化前后，
优先看 0x8010/324 是否也落在预测异频事件，及 bit0 是否仍出现在预测同频事件。
不得据模型判真实同频或修改生产配置。正式交付、数字消费、正常清退与故障移组
按原门槛分别判定。失败即保留，设备不自动复跑。

### EVENT 实装结果，首次发布被拒

2026-12-13，冻结 `8b914d376`。以下路径以
`artifacts/ws63-audio/hi3372-event-window-20261213/` 为根。
仅执行计划内的 1 轮，原始 FAIL 不重试。方格 G 复用 `333e87ada`，
309 T 使用 `edac6bcbf`。部署、观察和离线检查分别保存在
`deploy.sha256`、`frozen.sha256` 和 `review.sh` 及其输出。
309 ELF SHA-256 为 `9df18aba3d67afcddf4625ae542ce574ce51cf0bbc71efc0b71ffcbf66fcf297`。
签名应用 SHA-256 为 `39d3a3aef92c9e51f84638ec1b56bd4cd9755b899ede4b26e5f9d5948e21f8ab`。
AP1 读回 [0x230000,0x3c3000) 全部 1650688 B 与签名文件加 3648 B 0xff
一致，SHA-256 为 `e277d9e1b91ca57e235ece55c38147e9bd7ff4a6cc189ed18ba4be8698875af9`。

**板端原始记录**。见 `observe/23121309.uart.bin` 第 220～226 行。
同代次 1、ACB 0，受保护的 B0/B2 分别 60/36 B，父参考 160/162，
组 8、标签 0、槽 0，instant 50840。radio stage 6、result 0 仅确认比较。
第 169～172 行第一次预检参考 163，远端 50720，delta 120。首次发布
检查未越过 stage 4。anchor 70441、clock 70405、未发布 lead 36，
admission -7，installed 1、scheduled 0、retained 0，未消耗密码上下文。
后续参考 165 的远端时刻 50880 已超过目标 40 tick。第 134、216 行收尾
无 TXPD、缓冲及在途项，空闲 2，parked。不能将临时安装当作双端 READY。

方格 `observed-3372/` 的 native-open 有正回执 020201000200，后续 invalid 1，
成员 0xa2 各一次 UP/DOWN、原因 16，两个方向有路径记录。media-methods
首个 START 调用 rc 0、responses 0、started 0、未再次请求。
记录跨度 66406 μs，不能判为 2 s 超时。native-group phase 7、removes 0，
owner-groups 为 (1,0)，列表未空，未证明撤路、正常 RELEASE 或故障退组。
禁止复用该组。观察 30 s、名义 3 s，实际两端各 0 s。正式有效回调、消费、
可关联 RF 包均 0，未执行 RF。无媒体供给，不能计算交付率或归因 RXPD。

**指令与推断**。`build-fangge-media-309-event-track-20261213/linked.asm`
中 0x283786～0x283790 与 `ws63_native_iob_start.c:native_start_admit` 一致。
参考与首图检查先通过，未发布最少 81 tick，已发布最少 9 tick。
本轮余量 4500 μs，相差 45 tick，标称 5625 μs。未测 B2 复制至任务取出等待。
0x286e92 调 vendor_enqueue 后返回，没有专用唤醒。此前 START 成功窗口的
入口 163 到预检 164 同样跨一个参考，lead 146 属于已发布检查，两次检查
阶段不同。不能由此锁定 IRQ、调度、排队或对端发送相位为根因。

**复核**。在上述证据目录运行 `sha256sum -c SHA256SUMS` 和
`python3 first-failure.py | diff - first-failure.json`。228 项清单 SHA-256
为 `26d975c60a8c14d0088aaf6571b2145058e4395c25d71313bfeb789769082854`。
independent、media-availability、first-handoff 和 map-replay 均退出 1。
保留缺媒体边界的异常及空输出、首个父参考见证不足等原判据。该轮不能
替代此前有源 START 窗口的双向零回调调查。

### 309 长 B2 唤醒候选（未实装）

仅受保护的方格媒体接收构建在 `VENDOR_INSTALL` 与 `QUERY_MEDIA` 同时启用
时选择 `WS63_AUDIO_VENDOR_B2_WAKE`。普通 SLE、空 ISO 及反向 B2 发送
未启用。保留所有原有校验、4 槽上限、时钟、图、调度及预留。
在 `ws63_native_llcp.c` 接收受保护且长度、EM 边界、父身份有效的长 B2，
先完成队列复制。组、标签及槽 0 与当前绑定匹配且无已接受提案，才在恢复
本层中断锁后调用 `ws63_native_work_notify_proposal()`。只置控制事件，
可能与其他唤醒合并，不分配任务、不发送 ACK。保留原任务专用接口的 IRQ 拒绝。
B0 可仍在前一个队列槽。唤醒后仍由原 Host 消费者校验完整前导、期限、
安全、重复、图及实际可安装性。提前唤醒时若首次图检查 BUSY，仍记录拒绝，
不能放宽复核或以排队成功代替建链。

时间点均属于 309。本次在每个原有槽保留复制完成后的 TCXO 微秒和父参考。
任务取出后进入 vendor_apply 的首次读钟为第二点。仅首次被该任务接受的
提案将两个时刻连同父参考保留至退休，输出一次 QUERY_VENDOR_INGRESS v1。
按父代次、ACB、组、标签、槽、instant 与唯一 B2 关联。无时钟或倒退标记
valid=0，不改变载荷、提案决定或安装。taken_us − queued_us 包括中断余段、
抢占、工作调度与前序项，不能当纯 CPU 时间。若拒绝，另按对应代次、子 epoch
和 instant 核对 FIRST_START 的 sampled_us 及 FIRST_GUARD 的硬件 lead。
末次 OPEN_PREFLIGHT 不替换首次失败。计数增量不能证明该次通知缩短了等待。

**候选证据**。工作区基于 `159e8e469`。从仓库根目录复核以下文件。

```sh
k=artifacts/ws63-audio/hi3372-b2-wake-309-20261213
sha256sum -c "$k/source.sha256" "$k/candidate.sha256"
host=$(mktemp -d)
CC=clang cmake -S src/application/ws63/ws63_audio -B "$host" -G Ninja -DAUDIO_SANITIZERS=ON
bash "$k/host-regression.sh" "$host"
```

完整 SDK 命令见 `$k/build.sh`，复建时另选未占用输出名。
`first-host.log` 保留沙箱 ptrace 与插入拒绝场景扰动旧测试计数的首次失败。
保留原 21 次拒绝断言后单列 5 次输入，未改原阈值。本机 Clang ASan/UBSan
主机回归 33/33，控制中断、入队失败、同槽时间、无效时钟、停车及媒体分支
使用夹具。SDK 编译成功，`build-fangge-media-309-b2-wake-20261213/`
下 llcp-link-audit 83/83。最终 ELF 0x286fdc 调 vendor_enqueue，
0x286fe0 经 0x287380 恢复锁，0x286fe2 分支，0x286fe4 条件调用
0x28de94 控制唤醒。0x283886～0x283890 仍检查 9/81 tick。
与 EVENT 比，links 与 vendor_retired 两个 BSS 符号合计增加 248 B。
编译器报告接收入口 96 B、Host LLCP poll 416 B、vendor_radio_compare 480 B，
各自独立，实际峰值及 IRQ 调度开销未测。

- ELF `681c3b25d3375d16ff6ffda2efeafc5c415c85499e21c7508d2cbd77e6af7143`
- 签名应用 `ed4e6dcbf1ca1d49da8831f3f4fe8638647861de30a49c260770ba0256d598d4`
- FWPKG `667ec74bec32220c6b433381ed25bd7f38629b8dd0d8a0744ec52419eb9604fa`

签名文件 1647424 B。expected.json 仅计算填充 3264 B 后的预期值。
候选未写入，未回读，无实板或 RF 成功结论。上轮原始组隔离仍生效。

**离线取证接入**。仅认可源码 `2bb016133` 对应的三项 309 身份和方格原
START 安装，要求 EVENT 全区前像和本轮真实读回分别匹配。现有
`compare_native_parent.py` 在该组合上单列 b2_queue，媒体、资源和安装判据
不变。缺少队列时间时保留先前失败，不能将不完整观测升为通过。
详见 tools/ws63_audio/hi3372_peer/README.md。上述候选证据目录的
pair-offline.json 仅核对已构建文件及历史前像。host-tools.log 302 项、
host-coupler.log 15 项主机测试通过。replay.sha256 对应 REFRESH、RETIRE、
START、EVENT 四份独立回放，均保留退出 1 且与旧结果逐字节一致。
上轮实际方格残留组仍需先核对静止、设备所有权及旧代次隔离，不能直接复用。

### 2026-12-13 B2 WAKE 实装与逐事件对账

**单轮 FAIL**。固件与观察工具分别为 309 `2bb016133`、方格 `333e87ada`、
工具 `45b3bbbbf`。独立证据目录 `artifacts/ws63-audio/hi3372-b2-wake-window-20261213/`。
plan.json SHA-256 为 `773750871de5574d5090170ba8bc80a42129fde693f93b24c8c94adcd8e9d5e6`。
冻结 1 轮、无追加、名义源 3 s、观察 30 s、320 B/10 ms，缓存、r1、2 ms、
credit 和时隙不变。无活动期停点和 RF。预检中方格 35 份留存记录与 EVENT
逐字节一致，代码信息两项一致，已断链、无 pending、未起流，组 8 仍在。
已用原整芯片复位隔离旧代次，不算上轮清退。原 START 应用未重刷。

309 应用区 [0x230000,0x3c3000) 共 1650688 B，前像与 EVENT 完全一致。
上述 ed4e6dcb… 签名候选已装入，AP1 读回与签名文件及 3264 B 0xff 填充完全
一致，SHA-256 `be5a2188a3a10c96f6afed77c35e3a78f0feed1a27be43d69252a7abbe6c4b6d`。
前后均运行。见 preimage309、flash309、readback309、preflight3372。操作脚本
verify-3372.sh、verify-309.sh、install-309.sh、observe-once.sh 仅供审计，
包含设备读取、复位或写入，禁止当离线重放执行。

**原始关联与计时**。UART SHA-256
`e0911f1293695ddcbaa65f4252478b9e14aba21e2872b75cdfeb25a7db4d1524`。
309 代次 1、ACB 0，组 8、标签 0、槽 0，B2 instant 49960。第 351 行
复制完成 8452725，Host 取出 8453397，相差 672 μs，父参考 163→164。
第 248、220 行取出至 OPEN 计划接受 769 μs、接受至首次预检 399 μs、
预检至构造完成 1305 μs、构造至 READY 56034 μs。全部为 309 本机时钟。
OPEN_TIMING.queued_us 属于 SSAP 请求，未用它计算 B2 等待。第 225 行
checks=2、published=1、lead=168，仅为已发布检查；没有首次未发布检查的
实测余量。不能与 EVENT 的 36 tick 直接相减或用单次成功证明唤醒因果。
第 221～223 行实际 2 MHz GFSK 双向读回、子 CRC 0x00e089，282 次 CRC
比较无差异。OPEN_TIMING 的 gfsk1m 是编译模板名称，不能据它确定实装 PHY。

**两端执行**。方格成员 0xa2、两方向路径有配置记录，首次 START 收到
`03010200`，反向 START 成功，未触发 fresh。两端采集进程退出 0。
独立总判据仍失败，保留 native_auth_retirement_unverified 及
host_path_or_member_evidence_missing，不能把局部安装当正常全生命周期。

| 观测 | 方格 Hi3372 G | WS63 23121309 T |
|---|---|---|
| 源时段 | 起止 7136937→8481812，1.344875 s，首末生成跨度 1.329875 s | 首帧至观察停止 8632240→9653718，1.021478 s，生成跨度 0.979497 s |
| 发送 | 产生、受理 134/134，首个 A4 329 B，PSN 0，320 B 逐样本符合 0x1001～0x10a0 | 产生、提交、装载、归还、收取均 99，首次装载事件 16，仍为 UNCONFIRMED |
| 接收 | 四个媒体边界 ICB 入口累计均 0，不能推定 Controller 没有 RX | 138 个 DONE，5 个合格但原长和返回长度均 0，133 个异常，入队 0 |
| 交付 | 正式回调、有效、消费、补零、取消均 0 | 正式回调、有效、消费、补零、取消均 0 |
| 清退 | STOP 提交无响应，未正常撤路或 RELEASE。故障移组后 phase 8 隔离 | 首报 -8，后续事件 138 的 -9 不解释此前缺帧。池空，credit 2，parked |

方格 128 个本成员完成事件合计 134，实际扣账 134、冲突 0，另两项 foreign。
末批 order 255→256 的 pending 7→0、credit 9→16，DOWN 在 257。
stop_credit 和 final_credit 不可用，不能将零值作为有效终态。0x2804 实际
下交 `a10428010008`，DLI 及 Host 均见 `0428010008`，组计数 (0,0)、列表空。
这只证明该次故障移组。没有正式接收样本，无法验收内容正确率和时延。

**描述符与模型**。第 186～211 行连续 138 个事件，无洞或溢出。合格零长仅
事件 3/5/6/9/10。掩码 0x8001、长度字段 0 共 84，0x8010、长度字段 324
共 49。首次 324 为事件 13，原始 0x80d0、word 10384，早于 T 首次装载。
不能归结为 T 首载所致，错误描述符长度可能陈旧。309 的子 SED 读回保持
父图全宽，事件 36、136 换图。下表依据 §6.10.3.2–3 的离线推演，G 实际
子图和硬件额外过滤未测。没有还原实际包、实际频点或 MIC 错因。

| 假设 | 预测同频事件 | 其中 bit0 | 预测异频但 0x8010 |
|---|---:|---:|---:|
| 随父交集 | 67 | 13 | 0 |
| 随父合并 | 65 | 11 | 0 |
| 保持首图交集 | 57 | 3 | 0 |
| 保持首图合并 | 56 | 3 | 1 |

保持首图交集的异频 81 项均为 bit0，全部 49 项 324 落在预测同频处。
事件 38/93/122 四模型同频仍见 bit0。事件 92 的 324 区分两种保持假设，
合并预测 G RF72，交集和 T 预测 RF74。这些条件关联不足以选定实际实现，
也不能将保持首图用于产品修复。先核对 2 MHz 子图及父图生效策略，再单独
排查带载接收。原厂 B4、标准 0x0022、双向 PCM 和长期目标独立验收。

**复核**。首个 A4 边界、逐事件模型重放退出 0，independent 和
media-availability 退出 1。RF 未执行，CRC 解码与唯一关联各 0 包。
232 项 SHA256SUMS 的 SHA-256 为
`c800c21795f3120b701e5486744d901a8440e71b8ec52965e37a01a9bfcd4c7e`。

```sh
v=artifacts/ws63-audio/hi3372-b2-wake-window-20261213
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
(cd "$v" && sha256sum --quiet -c SHA256SUMS)
for tag in queue-timeline raw-boundaries map-check; do
  python3 -B "$v/$tag.py" | cmp - "$v/$tag.json"
done
python3 -B "$p/map_replay.py" --require-event-track "$v"
python3 -B "$p/compare_native_parent.py" "$v"
python3 -B "$p/media_evidence.py" "$v"
```

### WAKE 的 2 MHz 候选频点复核，2026-12-13

**标准与推断分开。** 本机 T/XS 10002 V2.2.0 §6.10.3.3.1–2（上列文本
4190～4214 行）要求非 2 MHz 中心进入可用频点重映射。上节旧算法假设
T 实读 SED 是全部有效集合，作为对照保留。新算法先把实读集合与
2 MHz 合法中心取交集，再以同一个 PRN 重算索引。两者都没有证明
硬件实际取用了哪个集合。不能只删掉输出为奇数的事件。

**本轮离线结果。** 沿用 5301b3896 的 WAKE 实板原始 UART，138 事件。
旧算法有 67 项落到不合法的奇数中心。重算改变 71 项，全部为掩码
0x8001。另 4 项是 46、55、90、130，原本已经是偶数中心，仍因排序改变。
例如事件 46 的初始 RF53 不可用，两个 T 预测分别为 RF34 和 RF36。

| G 假设 | 原对照预测同频 | T 按 2 MHz 重算后预测同频 | 后者中 bit0 | 后者预测异频但 0x8010 |
|---|---:|---:|---:|---:|
| 随父交集 | 67 | 138 | 84 | 0 |
| 随父合并 | 65 | 106 | 52 | 0 |
| 保持首图交集 | 57 | 91 | 37 | 0 |
| 保持首图合并 | 56 | 77 | 24 | 1 |

随父交集两侧输入相同，138 是模型构造的必然结果，不能作为同步证据。
六列预测全等的 56 项包括 5 个合格零长、48 个 0x8010 及 3 个 bit0
（38、93、122，初选 RF68、6、14，均无重映射）。即使按这些预测排除
图选择差异，仍需独立核对带载状态、认证、实际收发方向和接收窗口。
下表频点仅适用于本次 anchor、同步字与图时间线。前三行区分四个 G 假设，
最后一行显示 324 长度字段所在的一个分歧，不能推断有实际 324 B 载荷。

| 事件 | 掩码 | T 原 / 重算 | G 随父交集 / 合并 | G 保持交集 / 合并 |
|---|---|---|---|---|
| 57 | 0x8001 | 18 / 18 | 18 / 38 | 20 / 24 |
| 106 | 0x8001 | 31 / 52 | 52 / 50 | 64 / 62 |
| 130 | 0x8001 | 44 / 46 | 46 / 44 | 56 / 58 |
| 92 | 0x8010 | 74 / 74 | 74 / 74 | 74 / 72 |

**复现与范围。** Python 主机测试 305 项通过，其中 map_replay 14 项。
独立有序列表回算核对全部事件，FLOW、CLOCK、REFRESH 与 WAKE 默认
JSON 对比 5301b3896 逐字节相同，前三窗在新选项下均因缺少事件轨迹拒绝。
没有改固件、增加硬件轮次或变更原 FAIL。分析目录 SHA256SUMS 摘要
f2b0e8284eb828d388efedd2a5f6d149b3203bfbe72093ab56422a22ea3ca287。

```sh
p=tools/ws63_audio/hi3372_peer
v=artifacts/ws63-audio/hi3372-b2-wake-window-20261213
m=artifacts/ws63-audio/hi3372-b2-wake-map-analysis-20261213
(cd "$m" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/map_replay.py" --explain-events "$v" | cmp - "$m/diagnostic.json"
python3 -B "$m/check.py" "$v"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest discover -s "$p" -p 'test_*.py'
```

### 方格 G 子图的两条写路径及观测边界，2026-12-13

**旧实板能回答的范围。** 以下目录均在 artifacts/ws63-audio/。两轮都与
WAKE 不同，不能移用图、事件号或 CRC。

- hi3372-first-iob-event-sed-stride-20261207/observed-3372/first-iob-event-boot-trace.log
  第 4325 行为 0x3cd18 入口，表偏移 0x3778、父 0x5981385c、子 0x59813940，
  CRC 字节均为 039f00，另有子 +134，读取段耗时 289 ms。
- hi3372-media-txpd-20261213/observed-3372/media-txpd-boot-trace.log
  第 5391 行是 0x3c4fa，事件字段 10，H=0，业务 320 B，描述符 324 B。
  仅读到子 CRC 与 TXPD 等，读取段耗时 650 ms。两轮都没留图的五个半字。
- WAKE 的原始 309 UART 在同一父代次 1 上保存长 B2。选择字节为 0，
  PDU 偏移 11 的十字节 feffbf3f00feffbfff3f 与 FIRST_PARENT_MAP 的 new 相同。
  这使仅靠初图相等来区分 B2 图与父图来源不可行。实测 T 后续换图不证明 G 同步更新。

**静态复核。** bmic 签名镜像 SHA-256
79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36，
bt_rom.sym SHA-256 68053cbbd88e90edf6d67d9c36ef98e5c6cd1ffa1bf8623a62f92c694ef903fb。
以加载段映射和指令哈希为准，汇编索引为
hi3372-llcp-rx-dispatch-20261206-r1/controller-mapped.asm。

| 位置 | 指令证据 | 限制 |
|---|---|---|
| 0x54c72 → 0x3ebc4 | 复制父 CRC。0x3ec16 读取子对象 +435，零值走 0x3c6a2，0x3c6ea～0x3c716 复制五个半字 | CRC 一致不能证明随后仍用这份图 |
| 0x54bd0、0x54c7e → 0x69c2c | s3 来自 0x54cd4 → 0x4080。实参为 s3、3、32。环境 +48 的 0x40 清零时直接返回 1，否则需环境 +161 与 0x95260 所返表的 +3 均含 0x20 | 0x95260 符号为 dm_get_gle_dev_priv_feat，不能用标准 0x000a 或 0x0403 位图代入 |
| 0x54c82～0x54c88 | 上述结果非零时再调 0x3c738，从 0x5479a 返回对象 +1888 取 10 B，另存子对象 +448。0x3c7b4 调 0x35e90，0x3c7da～0x3c7ea 再写五个半字 | +448 仅是源数据副本，未证 WAKE 走了此路 |
| 0x3c71e 和 0x3c800 | 两条路都根据同类选择字段分流到 0x35f66 或 0x3c614。0x3c652～0x3c69c 对子 SED 五个半字应用掩码 | 选择值与最终图均缺少本轮实读，不能据此改 309 |

**工具与验收。** 在既有独立的 media-down / RX_LENGTH 诊断入口补充格式 3。
限定同一已识别 TXPD 返回点、完整节点链和已验证的两条 SED 地址。只追加四段
有界读取，保留原始半字和上部位，对低 76 位比较全部可能的父图投影。
地址不在白名单时无图，单边缺失或跨身份拼接拒绝。保持单次停点与恢复检查。
停核时的构造现场无法证明实时上空口或随父换图。当前 START / WAKE 安装组合
保持正常无停点保护，没有为此切回旧镜像。要区分随父与保持仍需同一成员在父图
实际变化前后的 G 侧快照或独立频点观测。额外读数不能用于测量时延。

证据目录 hi3372-g-sed-map-20261213/。rom-check/tests.log 保留一次独立测试
缺少 ROM 变量的失败，已改为单独装载并核验固件与符号。pinned/ 复核 309 项
主机测试通过，含 Tcl、Jim Tcl 模拟传输、读失败恢复和 ROM 变异拒绝。旧实板
TXPD 回放两个判据均保留退出 1。四窗默认输出及 WAKE 详细预测未变。
无新固件、实板、IQ、CRC 解码或唯一关联包。新取证字段实机未验证。
SHA256SUMS 摘要 7a9830a5a2ccb34e93140b09a10ee80b58cae50cd0dabc5c7a614efe26348029。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
l=$a/hi3372-g-sed-map-20261213
export PYTHONPATH=tools/ws63_audio:$p
(cd "$l" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$l/inputs.sha256"
python3 -B "$p/audit_controller_open.py" | cmp - "$l/pinned/controller.json"
python3 -B -m unittest discover -s "$p" -p 'test_*.py'
```

### 2026-12-13　START / WAKE 首次带载构造与父子 SED 单次判别

承接 7c79ab4dc。此前 309 的状态与事件预测存在多种解释，缺少方格在同一
成员真正装载业务时的两份图。本次只更换观测条件。两端仍为原安装固件，
不重做 WAKE 正式窗口。目录 hi3372-txpd-sed-window-20261213/plan.json，
SHA-256 为 be2d63562d873390495247fa06242f911eea4f674bb54164a8a6049164686954。

方格 G、23121309 T，先核验 WAKE 全区和 G 断链 phase 8。仅一次复位隔离
和一次构造停点，观察 30 s，源名义 3000 ms，实际时长另报。没有自动重试、
Flash 写入或 RF 采集。仍用原 320 B / 10 ms 和原无线、时钟及资源配置。
G 侧按表址、父子索引、组句柄、对外组号、成员、DLI 和已知内容核对；
T 侧必须有同代次受保护 B2 和安装。失败保留原始证据。单一构造点不能
推断后续换图、实际频点或空口交付，停点窗口排除在性能验收外。
故障复位隔离不能折为正常 STOP、RELEASE 或路径退休。

主机证据 hi3372-txpd-sed-host-20261213/。test-first.log 49 项和
review/tests.log 315 项通过，含 AP1 回读串轮拒绝和时序工具回放。
原构造观测的两项失败结论保留，WAKE 两份输出与封存 JSON 逐字节相同。
实机预检和观测独立判定。

### 2026-12-13　SED 实板 1/1 FAIL，未起流即收到 RELEASE

证据目录 `artifacts/ws63-audio/hi3372-txpd-sed-window-20261213/`。工具
dbbf6ab4f。沿用方格源码 333e87ada、309 源码 2bb016133。签名、包和 ELF
见 plan.json 和 inputs.sha256，bmic 79ff4ed4…，方格签名 9353a970…，
309 签名 ed4e6dcb…。预检通过。AP1 运行中读回 [0x230000,0x3c3000)
1,650,688 B，含 3264 B 擦除填充，与 WAKE 逐字节相同，SHA-256
be5a2188a3a10c96f6afed77c35e3a78f0feed1a27be43d69252a7abbe6c4b6d。
G 上轮断链 phase 8 的 35 份状态及两份镜像标识均匹配。冻结清单
f017c1cc1d6fdf35d78bfefa0dc268e731664165c1f4237e992ffedaccec169e。
未烧写。两板各复位一次用于观测。没有追加试验。

**同轮直接证据**。309 UART 第 82 行保护已建立。代次 1、ACB 0、组 8、
标签 0、instant 50360 的长 B2 入队到取出 576 µs。第 129 行 READY，
关联掩码 3。第 210 行 309 本地 accepted 至 ready 110413 µs，constructed
至 ready 108721 µs，WAKE 为 57738 与 56034 µs。16 个 RXPD 中仅事件
8、12、13 状态合格且长度均为 0，另 13 个掩码签名 0x8001，未见带载。
无从判定实际频点、MIC 或空口丢失。start_seen 仅表示看到开始广播的请求。

方格末态在调试恢复复位前单独读出，见 retired-host-followup/。同一父连接 1、
组 8、本地组句柄 0、成员 0x00a2，OPEN 成功，两向 0x280d 完成。
media-methods.bin +44、+84 的两次 START 各有一个 03 01 02 0c，第二次
在本地取得首次结果 4532 µs 后发起，合计 56625 µs，started=ran=0。
这是本轮首个业务阻塞。不能用两台未校时的时钟证明拒绝与 READY 的精确先后。
原配置态早到分支能生成此响应，尚缺 309 同请求决定时刻。原始
media.bin、first-tx-icb.bin、first-icb.bin 均未初始化，309 END 提交、
接收、消费、补零均为零。双方无活动源，0 s，仅观察 30.025272 s。
无交付率分母。方格媒体 credit 无样本。

**清退分账**。309 第 133 行收到 05 02 01 01 02 01 后，第 134 行公开 START
转入 -3 故障。方格 RELEASE 未见应答。309 终止已 ACK，最终停车，信用 2，
TXPD、池、队列和在途归零。方格两个 0x280e 均完成，成员 DOWN、Host 清除，
组 8 的 0x2804 原始完成 04 28 01 00 08，组计数和链表均空，phase 4。
退场资源证据不能替代正常 RELEASE 成功。

**观测失败及恢复**。sed-txpd-boot-trace.log 有触发器配置，未见
IOB_TXPD_ENTRY。AP2 等待及清理均读到 DMSTATUS 0。原 boot_exit=1，
无原子末态，通用核验报 snapshot_exit 缺失及 media.bin 缺失，保留
independent.json、review.log 和退出码。补读未混入原目录，无法判父子图。
ap2-state.log 两次状态仍为零。确认双方断链、G 已退组、T 已停车后，仅对
方格做一次独立的调试恢复复位。restore-debug.log 确认所选 tselect=0、
tdata1=0x22000000、触发器未启用，两核恢复运行。无第二轮通信。
无 IQ、CRC 解码 0、唯一 RF 关联 0。性能和正常业务均未通过。

离线复核 222 项，SHA256SUMS 摘要
f06efc6e9ed5a5e840fc29a14f84193e864ab1e96fa548f23b5f3b2cda700ae6。

```sh
t=artifacts/ws63-audio/hi3372-txpd-sed-window-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$t/verify-fault.py" | cmp - "$t/fault-review.json"
```

### 309 被动 START 期间的远端 RELEASE

**复现与原因。** SED 记录 c650360ec。309 先运行 channel_poll，再运行
audio_ws63_host_poll。同一轮已接收的整对 RELEASE 使 service channel 进入
closing，等待 START 的 backend 再绑定该通道会得到 AUDIO_E_STATE，即使
跳过绑定，原检查也会拒绝非 START 的 pending_opcode。实板有 op 3 的 -3；
具体返回点由调用顺序和主机复现推断。见 hi3372-passive-start-release-20261213/
before.log。原始失败仍有效。

**改动。** 仅 WS63_AUDIO_QUERY_MEDIA 受保护的 T。audio_service_session.c
从已保留的 SSAP 响应、代次、真实 RELEASE 操作 epoch 和双 AP 结果确认
请求。覆盖 native 已在 Host 本次轮询前完成的分支。单独的关闭状态不能
作为请求。audio_session_backend.c 在反向 START 下交前检查安全、代次、
本地 token、期限和未起流条件，按原 token 完成 AUDIO_E_CANCELLED。
audio_pcm_endpoint.c 仅在匹配的失败回调中取消本地定时器并等待独立 RELEASE。
不报告 START 或 STOP 成功。原服务仍须等待实际清退才能应答，原公开层
另行完成 RELEASE。未改空口、重试次数、信道图、时间轴、池及 credit。

**主机及构建。** 从仓库根目录执行下列命令。SDK 重建另选新输出名。

```sh
b=artifacts/ws63-audio/hi3372-passive-start-release-20261213
sha256sum --quiet -c "$b/source.sha256" "$b/candidate.sha256"
w=$(mktemp -d)
CC=/usr/bin/clang cmake -S src/application/ws63/ws63_audio -B "$w" -G Ninja -DAUDIO_SANITIZERS=ON
bash "$b/host-regression.sh" "$w"
cat "$b/build.sh"
```

host.log 54/54 通过，含真实 SSAP、通道、Host 与模拟 native 清退，以及
独立的公开核心与端点测试。覆盖等待与已退场、过期、错误代次与 epoch、
安全失效、反向已提交、迟到完成、定时器取消失败及资源。endpoint.log
保留漏建 RX 测试的 Not Run，first-host.log 保留 ptrace 导致的 LSan 失败。
本机启用 ASan、UBSan、LSan 的完整选定用例结果为准。无实板成功声明。

build-fangge-media-309-start-release-20261213 复用 WAKE 参数，SDK 构建、
query-responder 29/29、LLCP 83/83 通过。linked-cancel.asm 在 0x275308
装入 -9，0x27530a 调 audio_backend_complete，返回成功才清除 active。
ELF 738a95f928a78ff00e9ddca3b311ac013db8a5565154b6aa8f6fbce783529f0c，
签名 917313e02e8fd2ec14f15fe19e3ed804232da33e6f9ff891623df885fe8a4248，
FWPKG ff8a5f7fe32a73e24dab84e1b138dbf127632434db51a14021b6947ab4e10696。
本节点只修复已证的取消处理，两次早到拒绝、带载接收和调试窗口仍待独立核查。

### 309 START 决策与 AP 关联的本地时序

在 9229e3a35 上继续核对 SED 早到假设。原 OPEN_TIMING.ready 取于原生就绪
检查，早于 audio_as_owner_channel_finish 的 AP 关联提交。新增
QUERY_START_SCOPE.associated_us 表示 service_channel_poll 返回后第一次同时
读到 ready 和双向关联的时刻。QUERY_START_DECISION.prepared_us 是同一个
Host 任务按本地 TCXO 微秒钟准备好 AS 响应值的时刻。queued=1 的 result=0
仍须结合真实异步完成、方法应答和应用事件核实。不能与 G 时钟相减。

每次父绑定仅保留两条合法 START 结果，溢出饱和计数，不改变响应或补发。
未回报、时间无效、代次不符或溢出均不可判时序完整。沿用 radio_report_if_quiet
在 TX 终态和原生退休后输出，保留原 READY、时隙、加密、时钟与信用设置。

证据 hi3372-query-start-309-20261213/。按上一节构建主机，复用
hi3372-passive-start-release-20261213/host-regression.sh，54/54 通过，
含一个拒绝后接纳、两个拒绝和超量只计数。SDK 命令见 build.sh，SDK 构建、
29 项响应及 83 项 LLCP 链接核验通过。镜像与源码摘要见 candidate.sha256、
source.sha256。build-fangge-media-309-query-start-20261213/ 下 ELF
1b372fb2e1e45c5f6005b8f59857af85161291c8e9443b0d04835ecb8fb094e0，
签名 2d6294d1d3d930ba20985fa4332938851de885010818cc21341a2cb43ada2348，
FWPKG add549d355cd527e9a2558617c527c783949edc2ca7f81cb69fecf2bd1f9a948。
未以此判定实机拒绝原因或清退通过。

### QUERY_START 单次正常窗口的冻结条件

目录 hi3372-query-start-window-20261213，计划 SHA-256
56348447b72e13de4fe08a3716a757b58c560c262106e4cacb13a0adc94d8488。
方格 G 保留 START，恢复后只读核实 no_match、无连接和空成员表。309 T
写前 WAKE 全区一致。仅 309 允许换至 0893ced92 带取消处理与两条记录的
候选，写前后均以 AP1 复核 [0x230000,0x3c3000)。无 AP2 停点。独立
一次正常窗口，30 s 观察、名义 3000 ms 源，禁止追加重试及独立 B0/B2 对照。
E310 先前的双路预检和后续登录失败保留，当前不采 IQ。

双拒绝后收到 RELEASE 才可判定本次未起流退场分支，要求 START 明确取消且
没有生成或提交，正常双向路径撤销、终止、同组清退和实际 RELEASE 回复齐全。
若成功启动，仅按原来逐方向正式回调、消费及清退验收，取消分支仍待验。
启动时序缺项不可用于归因，不能用一端的提交或另一端的 CRC 补证。
316 项主机工具测试、69 项相关检查通过，WAKE 两份输出逐字节相同。

### QUERY_START 实板与独立对账，2026-12-13

**实板 1/1 FAIL，无重试。** 证据目录 `artifacts/ws63-audio/hi3372-query-start-window-20261213`。
方格 G 原固件 333e87ada、签名 9353a970…，309 T 为 0893ced92，含
9229e3a35 的被动取消修复。工具及冻结提交 9dc89d371。完整身份见 plan.json、
deploy.sha256、frozen.sha256，后者摘要
`c68cc9e30731f3d1b1e48405f3ef33c3d1fd01fb9bca9cc8bc291a8a9a921ab0`。
preflight3372/ 确认方格原部署且无活动所有者。309 写前 WAKE 实读
be5a2188…，写后 AP1 全区 1650688 B 与签名及 2432 B 擦除填充逐字节一致，
摘要 `9ec18d61b23c7910f9e91a04fd006e099c68a7cecacfb4ab43ef0ab0c62e60d7`。
按 install-309.sh、freeze.sh、observe-once.sh 的原始顺序取证，两端采集进程
均正常退出。观察 30.001323 s，名义源 3 s。没有 AP2 停点或 IQ。

* **建链及开始已观测。** 方格本地 conn 1，309 本地 conn/ACB 0，各自 generation 1。
  同次父链保护 3840、OPEN、B0/B2、组 8、标签和槽 0、instant 49960，见
  queue-timeline.json。309 取出 B2 等待 610 μs，实际 READY 关联 3。
  方格成员 0x00a2 UP，两方向 0x280d 回执 0d280100a200。方格首次 START
  响应 03010200，反向 030102 一次受理并应答，309 op=3 成功。309 的
  原生 ready、关联首次可见和准备 AS 回复依次为 8450901、8452273、
  8500570 μs。后两者相隔 48297 μs，仅为同端时间。未触发第二次请求或
  被动取消。上轮两次拒绝缺少关联记录，不能将本轮差值用于解释上轮。
* **媒体失败。** 方格源 1357719 μs，首末生成跨度 1340093 μs，生成及 SDK
  接受各 135。首个传输入口 329 B，A4、成员 0x00a2、PSN 0、324 B DLI、
  320 B 斜坡逐字节匹配，返回 0。309 生成、接受、装载各 98，首末跨度
  969284 μs，首生成到观察停源 1018802 μs。两端正式回调、消费和补零均为
  0，无内容或时延合格样本。方格 fault 下 ICB 终态快照不可用。309 未建立
  播放轴，CORE_FAULT origin=1、radio_lost=1、-8，随后故障停放。
* **接收第一处可证阻断。** 309 连续事件 0～134，0、2、4、7、9 五个
  描述符合格，原厂返回长度均为 0。其他 130 个按掩码及原始长度分别为
  0x8001/0 共 81，0x8010/324 共 47，0x8008/324 共 2。事件 10 的
  0x8090、word=10384 早于 309 自身首次装载的事件 13。linked-rx.asm
  显示 bit0 先单列，0x3477a2～ae 的其余错误分支到 0x347876，记录后释放，
  不进入 0x347862 的长度查询和 0x347872 的内容分派。0x34361c 的 MIC
  使能检查及扣长没有作用于这些错误行。324 不能换算为已收到 320 B。
  六列条件投影一致的 51 次中仍有 44 次 0x8010。没有实测同频、MIC 结果、
  空口 CRC 或唯一关联包，不能由签名命名具体硬件错误。
* **清退失败。** 309 TX_LEDGER 返回并收集 98，credit 2，REARM_POOLS
  归零，TX 结果继续为未确认。auth 退休 fault=-9，不能判正常生命周期。
  方格成员事件 9 共 128 次，原始及应用额度均为 134。末次返回 7，pending
  7→0、credit 9→16，随后 DOWN reason=16，记录顺序 255/256/257。
  不足以定位缺失的是哪个 PSN。两方向已标取消，0x280e 和 0x2804 均未提交，
  组表 [1,0] 未清，phase 7。lost_credit_settled_locked 要求累计完成数等于
  SDK 接受数，本次明确不满足，尚不能断言仅此一项。保留隔离，未强制清表，
  没有正常 STOP/RELEASE 或再次复用证据。

仅离线复核，保留 independent 和 media-availability 退出 1，first-handoff 与
map-replay 退出 0 的适用范围分别为首次下交与条件投影。236 项清单摘要
`4f988b57fbef2b0e7320c5fda00c768caf7b9e80d61ec1d74fad7f328fea0060`。

```sh
t=artifacts/ws63-audio/hi3372-query-start-window-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
for tool in queue-timeline raw-boundaries conservation; do
    python3 -B "$t/$tool.py" | cmp - "$t/$tool.json" || exit 1
done
cat "$t/review.sh" "$t/review.log"
```

### 方格 HANDOFF 候选和离线恢复核对

证据目录 hi3372-tx-handoff-20261213，源码 dbdb78b60。本次 QUERY_START
的 SDK 接受位图有 135 项，而同成员完成总量 134。原镜像只采首个 A4，
无法还原其余帧经过传输边界的情况。原方格 ELF cbe59559… 的
gle_hci_iso_data_send2tl 在 0x7011fcc0 调用发送包装，返回后执行
gle_tx_icb_num_sub 及 pending 增量，返回值、额度变化和对端接收分开判。
候选保持原发送入口和组隔离条件，追加 240 B 记录。对账边界及运行命令见
tools/ws63_audio/hi3372_peer/README.md 的 A4 下交记录。

* build.sh、source.sha256、candidate.sha256 固定 SDK 命令与产物。链接检查
  初次因 parent_locked 从跳板改为直达原鉴权检查失败，见 link.err。
  候选按实际直连与观测器所用跳板分别检查。link-checked.json、
  linked-handoff.asm 可复核 0x7011ff74 的同一发送入口、0x7005b696 的原调用
  以及 0x60009200 的新记录。paths.log 的 70 项含 300 帧、非零返回、
  发送期间失效及无效输入。control.log 及 decoder.log 的控制和六项解码
  测试均通过。SDK 构建为 demo_bmic_rx，主机运行使用模拟 Controller。
* 离线安装和恢复命令见 pack-prepare.sh，45 项装载测试见 pack-tests.log。
  签名 SHA-256 为 5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b，
  ELF 为 919e3b2fe57c033999386a9f6928389daf95c24b86730b032be85e53fc178095。
  候选与 START 同一 294 扇区 [0x2d000,0x153000)，签名长 1202032 B，
  保留上次 START 实读尾部 2192 B。预期整区 32c4022b…，恢复 ad7b3ffd…。
  安装包 57e2ee25…，恢复包 0cbc70e5…，完整摘要见 pack-files.sha256。
  上次 START 读回仅用于离线比对，实际安装仍须独立核对最后扇区及整个前像，
  正常写后逐字节回读。此阶段没有写入设备或新增通信轮次，差额尚未归因。

### HANDOFF 单次判别与证据约束

源码 dbdb78b60，离线包 aa528594e。hi3372-tx-handoff-window-20261213/plan.json
摘要 a557580cf6184a488bdf9f566b5532cfc0e103f5607de9dddc132870d55e555d。
仅改变方格 G 的下交观测，沿用 QUERY_START 309 T 原固件，AP1 仍须实读。
方格实测父连接已断开，成员 DOWN，取消标志、信用尾值、回调无在途以及
35 项原记录均保持不变，两核代码信息匹配。只允许在这次隔离后用整机复位
进入安装。此前 phase 7 仍算失败。复位不补作正常清退。

同代次 320 B/10 ms，名义 3000 ms，观察 30 s 一轮，无重试、停点或 RF。
同组、路径和两端身份须由控制、原生、安装回读与实际状态共同支撑。入口
PSN 与 SDK 位图必须可对账。返回 0 的 PSN 数与事件 9 比较总量。未进入、
非零返回、迟到、重复及总量差额分开保留，有歧义不可判通过。不以校验
通过的下交替代双向正式回调、数字消费、正常 STOP/RELEASE 或资源回收。
保留安全检查、旧同步与空口验收。未改变时隙、r1、缓存、credit。

hi3372-tx-handoff-20261213/ 下 layout-handoff.json 与 layout-tests.log 核对
新 36 份记录，旧 35 项中 11 项地址变化。首次 observer-suite.log 的两个夹具
错误保留，修正测试中覆盖的旧配置引用和新增布局的项数后 observer-all.log
327/327。QUERY_START 原 independent 和 media-availability 两份 FAIL 复现
逐字节相同。工具验证不构成实板结论。

### HANDOFF 实板与停放后的独立对账，2026-12-13

**1/1 FAIL，无重试。** 方格 Hi3372 G，23121309 T。源码 dbdb78b60，
恢复包校验 aa528594e，观测及冻结 2fbfd0395。主目录为
`artifacts/ws63-audio/hi3372-tx-handoff-window-20261213/`，336 项清单摘要
`88f4067c7ed7782489e90d192caa4d010176107478c9db51661bb400cc538166`。
原始 UART 在 observe/23121309.uart.bin，方格同次 36 项读回在 observed-3372/。
冻结文件 frozen.sha256 摘要 `8034528fa3cc369aa9a33841562884a137ead49c669d95e297bd37c4b92303ee`。

* **实装通过。** 309 保留 QUERY_START 镜像，AP1 重新读回 [0x230000,0x3c3000)
  与签名及填充一致，整区 9ec18d61…，见 readback309/result.json。方格
  前像、最后扇区、安装、恢复包及 [0x2d000,0x153000) 全部 1204224 B
  一致，后像 32c4022b…，保留 2192 B，见 flash3372/、verified-pack/ 和
  readback3372.json。PMU 请求后调试恢复报 DMSTATUS=0x0e400a00，退出 1，
  保留 ram-loader/ 记录。随后独立 P2 握手、装载完成 5a/a5、读回、正常引导、
  ACPU/BT 代码信息、32 个未使用记录全零均核实。首次离线 freeze.sh 调用
  未传同区前像，报错见 freeze.log。freeze-start-parent.sh 仅在复核安装及
  恢复包时显式指定原 START 版本，未改判据、镜像、计划或再次写入。
* **建链和开始通过，媒体失败。** observe-once.sh 双端退出 0，观察
  30.010761 s，名义源 3 s。父代次各 1，G conn 1、T ACB 0，同组 8，
  标签和槽 0，成员 0x00a2，父链保护 3840，B2 instant 50840。T 队列
  663 μs，原生 READY 8590548、确认关联 8592014、准备回复 8640260 μs。
  两向 START 均成功，03010200、op=3 result=0。G 源 1147969 μs，首末
  生成跨度 1122500 μs，T 首末生成跨度 980551 μs。T 首帧至观察停源
  3721470 μs 包含故障等待。两端正式接收、有效内容、数字消费、补零均
  为 0，未得到可判定内容正确性或时延的样本。G local_stop_exit 的 ICB
  entries、matched、in_flight 均 0，正常退休才有的终态快照仍缺。
* **方格发送边界。** 见 first-handoff.json、receipt-check.json、
  media-availability.json 和 raw-boundaries.json。首个 A4 为
  `a4a200440100004001` 加逐字节符合的 320 B 斜坡，DLI 324，总计 329 B。
  生成、SDK 受理、A4 入口及返回 0 均 113，后三者 PSN 集合均为 0～112。
  后续位图不能证明逐帧内容或发射。linked-tx.asm 的 0x7011ff74 调用
  传输入口，随后扣额度并增加 pending。原 QUERY_START 没有该位图，
  其 135/134 差额仍未解释。
* **接收阻断。** T 事件 0～114 无记录空洞。0、1、4、7、9 合格但原厂
  返回长度全 0，RX_BOUNDARY no_content=5、unowned=0、forwarded=0。
  110 个错误的掩码签名和原始 11 位长度为 0x8001/0 ×79、0x8010/324 ×30、
  0xa000/1860 ×1。首个 324 在事件 16，原状态 0x80d0，晚于 T 首次装载
  事件 13。故应保留此前 QUERY_START 事件 10 的不同观测。错误在既有原生
  处理分支释放，长度未经验证，不扣 MIC 或推断内容。事件 37 切到 revision 2。
  237 次 T 端 CRC 配置检查无差异，六列信道预测一致的 39 次仍有 26 次
  0x8010。不能据此证明双方实际同频、CRC 或 MIC 结果。无 AP2、IQ 或
  唯一关联包。先触发 RX 看门狗，9692164−8692072=1000092 μs，随后才有
  父连接检查错误。两者不能反推首个带载 RXPD 的错误原因。
* **故障回收与正常 RELEASE 分开。** 方格同成员事件 9 共 109 次，原始
  计数和 113，活动成员可配对 108 次、额度 112。DOWN 顺序 217，旧行已清，
  pending=1，credit=15。末次事件进入及返回顺序 218/219，pending 1→0，
  credit 15→16。符合 lost_credit_settled_locked 的单笔故障尾部条件。
  live conflict=1、ok_minus_event9=null 仍保留。无法按 PSN 指认这笔额度。
  0x2804 的提交、完成 0428010008 和 Host 处理均可见，phase 8，组表
  [0,0]、列表空。两方向路径标取消，0x280e 未提交，正常 STOP、撤路、
  RELEASE 与再次复用均未证。309 已停放，TXPD、缓冲、队列归零，credit 2。

**同轮 AP1 补读。** 证据在同级 `hi3372-tx-handoff-retired-309-20261213/`，
26 项清单摘要 `f76583ae0fe877085ee9063044b3abfaaa30143133d3a875f256f92033fe8c0b`。
确认停放及原生资源退休后只读，未复位、停核或新增通信。ELF 1b372fb2…
的 DWARF（check-layout.gdb、layout.txt）定位 retired_reports.slots[0]。
AP1 两次七个区域一致，前后 running，镜像前缀、session/parent、故障 -8、
状态 7、槽 0、捕获 12432887 μs、已输出、used=1/dropped=0 与 UART 对应。
stats 位于该 ELF 的 0xa16c00。公开受理 99，dispatch 98、invalid 0，
tx_cancelled 1、tx_unconfirmed 98、tx_expired/failed/completed 全 0。
原生提交、装载、退休和收集各 98，原生取消 0。结合 audio_core.c 的
tx_poll 和 tx_complete 可判 1 次本地未下交取消。无单票号证据，不指定序号。
RX 正式交付、消费、补零、取消均为 0。

以下命令仅离线读取已封存数据。前两项验收器应退出 1。设备原命令保留在
preflight.sh、install-3372.sh、freeze-start-parent.sh、observe-once.sh
和补读的 command.json，不能当作下一固件的烧录或内存地址模板。

```sh
a=artifacts/ws63-audio
t=$a/hi3372-tx-handoff-window-20261213
r=$a/hi3372-tx-handoff-retired-309-20261213
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/compare_native_parent.py" "$t"
python3 -B "$p/media_evidence.py" "$t"
python3 -B "$p/media_evidence.py" --first-tx "$t/observed-3372"
python3 -B "$t/receipt-check.py" | cmp - "$t/receipt-check.json"
python3 -B "$r/verify.py" | cmp - "$r/result.json"
```

### 故障统计的两个时刻及下一次带载判别

HANDOFF 的两次 AP1 补读只解决当轮 99/98 的差额。检查
audio_pcm_endpoint_rearm 发现首次 report() 可以早于最后一笔发送回调。
test_query_endpoint.c 复用真实 core 与 endpoint 的 fault_rearm_endpoint，
让夹具在首次报告后才交回一笔已下交的取消。首次快照仍是占用 1、取消 0，
停放后为下交 1、取消 1。重复 flush 仅输出一次。故障前后的原记录各自保留。
本轮 99/98 中的取消发生在下交前，这个夹具覆盖了另一种不能混算的顺序。

新候选只在 QUERY_MEDIA、单一首会话、有且仅有一份未丢失的冻结报告时，
通过已存在的任务静止检查后读取最终累计值。media_evidence.py 检查
FAULT_SOURCE_RUN、原 END、TX_RESIDENCY_ORIGIN 里的父连接与源代次、
TX_LEDGER 和新摘要。多一帧可能来自无效计时、下层拒绝、下交后取消、
过期或未退休等情况，不满足精确条件时不填未下交取消数。未改旧验收器。

* 构建与测试目录为 `artifacts/ws63-audio/hi3372-fault-tx-final-20261213/rearm/`。
  源码基于 83b9c0e4e，source.patch、source.sha256、build.sh 和 candidate.sha256
  保存修改、命令和产物身份。上一级的初版只用冻结值，未实装，已由本版取代。
  首次沙箱内 LeakSanitizer 无法执行，保留上级 host.log。最终在沙箱外使用
  同一构建的 CTest 清单及 ASan/UBSan 主机程序，checked.log 1813/1813，
  tool-suite.log 329/329。replay.log 核对两个旧窗口的媒体 FAIL 逐字节相同。
* `build-fangge-media-309-fault-rearm-20261213/` SDK 构建通过。ELF
  `e2a26367e02e4ab95a3bd19c48ca4f110a3608f725066df4f8bbf4587588b5e9`，
  签名 `f80721a6f0fe90a75968ef03a7e3dec363f4673246cef90c6f7a50256b512e29`。
  link-verify.json 与 stack-usage 中的 audio_pcm_endpoint.c.su 核实
  0x263c6a 读统计、0x263ce8 输出，函数静态栈 144 B，retired_reports
  仍为 6344 B。没有新增板测、RF 或正式回调结果。

**带载排查仍优先。** tracks.json 用同一 map_replay.py 复核三个封存窗口。
WAKE、QUERY_START、HANDOFF 的 T 原表预测与 2 MHz 重排预测不同的事件
分别 71、72、68 个。前两轮全为 bit0，本轮有三个反例。事件 83、91、93
均在 revision 2，分类为 0x8010/324。T 原表预测分别为 34、36、34，
2 MHz 重排为 36、38、36。前者与保持首图交集、保持首图合并和随父合并
三种 G 预测相同，后者与随父交集相同。仅靠这三个描述符不能区分这两组
假设。它们来自逐事件分类，缺该事件的完整 RXPD 原字及独立同包 RF。
即使六列均同频，三轮仍分别有 48、44、26 次 0x8010。没有依据强改信道图，
更不能把它们计作有效业务接收。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/map_replay.py" --explain-events --require-event-track \
  "$a/hi3372-b2-wake-window-20261213" "$a/hi3372-query-start-window-20261213" \
  "$a/hi3372-tx-handoff-window-20261213"
python3 -B -m unittest discover -s "$p"
cmake -S src/application/ws63/ws63_audio -B "$HOST_BUILD" -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
cmake --build "$HOST_BUILD" -j 5
ctest --test-dir "$HOST_BUILD" --parallel 6 --output-on-failure
```

### 309 接收时间分层留证，2026-12-13

方格 G 保持 HANDOFF。309 T 的旧 RX_ERROR_ROW 只留最初四个异常，容易全部被状态低位为 1 的描述符占满。WAKE 和 QUERY_START 仅有三条 0x8010、长度 324 的条件时间样本，HANDOFF 没有同类时间样本。需要区分是否在接收窗口之外，不能由异常状态推导无线发射方或有效时间。

在 0987c8404 的故障退休观测基础上，限 QUERY_MEDIA 在原有 phase_snapshot 处按绑定代次采样。未 DONE 单列，DONE 后 bit0 优先留前 2 条，状态掩码为零留前 4 条，其余留前 4 条和其后每第 8 条。每槽最多 24 条，缺 SED 或超额计 overflow。保留描述符序、原始状态和时标、事件与实际预留时间。仅退休后由任务输出 RX_STAMP_SCOPE/ROW。异常行的时间可能陈旧，即使与同事件排程相符也只报告条件残差。无内容交付、同步成功或 MIC 判据变更。

证据位于 artifacts/ws63-audio/hi3372-rx-stamp-309-20261213。targeted.log 中 21 项主机测试通过。link-failure/sdk.log 保留首次链接失败，component.cmake 为 ws63_native_iob_config.c 补上相同的构建开关。按 build.sh 构建目录名未使用时的命令重建。build-fangge-media-309-rx-stamp-20261213 的 ELF 8094785b…、签名 b0ac7280… 和包 78bc4432… 已生成。两个槽的 rx_phase 由 0x9a0 增至 0x1160，共增 1984 B 静态 RAM。编译器记录 phase_record 和 stamp_read 栈帧 64 和 32 B，未测任务峰值。此处未作实板判定。

### RX_STAMP 实板前冻结

单次计划 hi3372-rx-stamp-window-20261213/plan.json，SHA-256 为 5acad6e57758be24f760b2d45635cd8909a826f7834b7c10e62485a37426bf86。方格 G 原 HANDOFF 镜像不写，309 T 用 ca23ee38b，应用区 [0x230000,0x3c3000)，整区预期 SHA-256 为 f02f1d7dfd3fb491e2d0d54d46f6cc67e6c63e2f51cda7760ce5c395f425cd91。要求核对前像和组退场后的实时记录。既有加密 320 B/10 ms，名义源 3000 ms，观察 30 s，1 轮无重试。本窗口不操作 AP2 或 E310。原生收发与两端正式回调、消费、正常清退分别判定，时间记录只用于区分状态分布，不提升媒体结论。工具用法见 tools/ws63_audio/hi3372_peer/README.md，离线 335+15 项测试通过。旧三窗口未启用新选项时与原事件回放逐字节相同。

### 方格 HANDOFF 源末次拒绝的归属

限原签名 5e19da96…、ELF 919e3b2fe57c033999386a9f6928389daf95c24b86730b032be85e53fc178095。部署由既有读回收据验证。静态依据为 RX_STAMP 窗口 handoff-sdk.asm 及 handoff-thunk.asm，使用 SDK Linux 版 BiSheng llvm-objdump -d。平台通用反汇编器的 unknown 指令不作为返回语义依据。

* peer_local_audio.c 的 sdk_reject 也记录本地准入拒绝。0x7005f158 经 0x7005f204 调 current，0x7005f162 传给 hi3372_pcm_media_submit，0x7005811e–122 调 media_route 并在非零时返回。0x70057fbe–c2 在任务上下文且当前路由不再可用时返回 -10。0x7005f1e6–fa 累计拒绝，先选 admission，只有为零才取 SDK 状态。
* 真正 SDK 路径从 0x70058186 到 0x70136e24。参数、复制及分配失败返回 0x80006003、04 或 15（十六进制末字节）。下交 0x70136ebc → 0x7012e14c → 0x7012e18e → 0x7012e1a8 → 0x7011ae80。两个 FSM 分支都汇入 0x7011aec2 返回 0，未透传队列返回值。因而正常返回下不会从这条 SDK 路径得到 0xfffffff6。SDK 返回 0 也不能独立证明实际发送。
* 实板 media.bin 的 sdk_reject=1、last_sdk=0xfffffff6。duplex_exit 为 authorized=0，且本地 320 B 成功集合与 A4 一致。可推导最后一次拒绝在下交前，但无法单凭 current 的合并布尔值区分父连接、成员、路径状态变化或先后因果。不能认定密码学错误。
* tools/ws63_audio/hi3372_peer/media_evidence.py 的 --explain-source-tail 只在明确给出此 ELF 时增加推导字段。hi3372_local_duplex 的 expired 混合生成前跳槽和生成后过期。只在已生成数恰等于受理数加唯一拒绝、无额度拒绝、时间与已成功位图一致时才能把其余过期定为跳槽。默认三份旧回放保持逐字节不变。没有从此推导个别 PSN 的对端交付或额度。

### RX_STAMP 实板，2026-12-13，1/1 FAIL

仅方格 Hi3372 G、接 E310 耦合器的 WS63 23121309 T。保持原单播加密 16 kHz、LE16 单声道、320 B/10 ms、2 MHz GFSK 及 13+13 tick。未调整缓存、r1、2 ms、credit、重传、安全检查或发送起点。冻结前已停放。只执行了一次 30 s 观察，名义发流 3 s，无重试。无 AP2 停点、E310 采样、CRC 解码或同包 RF 关联。早前的 powered 双路接收机预检与 RETIRE 登录失败单独见 coupler-rf-evidence.md，无当轮 RF 方向证据。

#### 身份及复核

根目录为 artifacts/ws63-audio，下文 t 指 hi3372-rx-stamp-window-20261213，277 项 SHA256SUMS 的 SHA-256 为 `59aecc253bf85616f491dbf700929388a80dda2de1bb64979281f4f502b87f5e`。原始 UART 为 t/observe/23121309.uart.bin，摘要 `e2750240cd53fd054b0e92287a9f3b59f6677cb43c567949492662fbf31eeee1`。方格原始数据在 t/observed-3372/*.bin，media.bin 摘要 `45de5eed842f1727374f2dea86d5c61041965f4ec72c9d872baa8b98e25eb672`。目录内脚本和回执只对应这次硬件身份。

* 方格保留 dbdb78b60 的 HANDOFF 镜像与原厂 bmic `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`，签名 `5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b`。复用 hi3372-tx-handoff-window-20261213/flash3372。预检中 36 组记录与上次故障清退后一致，两个代码见证一致，路径已取消、组已移除、尾笔完成。仅正常实验复位，无方格擦写。
* 309 固件 ca23ee38b，ELF `8094785bf935e17fd52db78360b2ca9d7ad797cc4ea7f60fda79509bdca32c4e`，签名 `b0ac72809d5c836c210dc99c8b9b43463f046c590711ebdc3bc1b6c2b47c0964`，FWPKG `78bc443212a6d15f23e4b9b2519dbc9bf56c39665fcbbb685855b5d505668899`。t/preimage309 的 AP1 读回与上轮整区相同，`9ec18d61b23c7910f9e91a04fd006e099c68a7cecacfb4ab43ef0ab0c62e60d7`。仅应用区 [0x230000,0x3c3000) 使用原串口工具写入。t/flash309/metadata.json 记录 reset_exit=flash_exit=0。t/readback309 的 AP1 整区摘要与冻结预期一致，1649728 B 签名及 960 B 的 0xff 逐字节相符。前后读均见 running。保留新应用，未回刷。
* 源码构建命令见 t/build.sh，SDK 输出 build-fangge-media-309-rx-stamp-20261213。原失败和修复对照见 hi3372-rx-stamp-309-20261213/link-failure。应用采样/读取函数不调用打印，退休任务在 0x26dc80 调报告。原厂解析器 0x347e08/20 的两个 ROM 日志包装调用与上版相同，不能由此声称整个原厂 ISR 无日志。
* 3b2ea3f77 的首次相对路径回放 independent.json 退出 2。原工具把绝对 AP1 命令和相对前像路径比较。绝对路径退出 1，1eedf83e8 后两种路径结果逐字节一致，仍为 native_auth_retirement_unverified。978e6fdb6 增加可选本地尾帧推断，默认三窗口输出不变。21 项 ASan/UBSan 定向及 2 项时隙模型，338 项互通工具、15 项耦合器工具通过。工具退出与业务成功分开。

#### 实际证据和边界

| 环节 | 判定 | 同轮证据 |
|---|---|---|
| 组及关联 | 通过安装阶段 | 方格 generation 1、conn 1、组 8、标签 0、成员 0xa2。309 父代次 1、子 epoch 1、句柄 1 由本轮事务关联。B2 instant 50520，309 入队到取出 695 μs。OPEN 回复 020201000200，成员 UP，双向 0x280d 分别完成，309 READY 和 SED 回读成立。CRC 0x00db96，276 次本地复核无差异，不作 RF 结论。 |
| 启动 | 通过 START | 309 只记一次实际决策，回复 03010200。方格反向请求与处理完成。见 absolute-replay.json、media-availability.json。 |
| 方格发送 | 未达到名义时长 | 源 7171500 至 8530375 μs，持续 1.358875 s，首末生成跨度 1.357282 s。生成 135，SDK 受理与 A4 进入及返回 0 均为 0～133，首包 329 B Host 记录的斜坡正确。source-tail.json 推断本地 134 跳槽、135 生成后准入拒绝。不能推出首次实际无线载荷事件。 |
| 309 发送 | 本地退休通过，空口未确认 | 首末生成 8674287 至 9643227 μs，跨度 0.968940 s，首生成至观察停止 1.019094 s。98 次受理、下交、装载、退休和收集。首故障时仍占 1 格，END 的 tx_error=97 留存。FAULT_TX_FINAL 为 98 UNCONFIRMED，取消、过期、失败均 0。见 UART 行 163、174、396～400。 |
| 正式接收与消费 | 失败 | 309 零内容分派、零周期入队，方格 duplex_exit 的 ICB 入口与匹配均 0。两端回调、有效交付、实际消费、补零、已交付尾帧取消均 0。没有有效帧可评价内容或重复率。未测得端到端时间，不能把两端受理数直接计为空口损失。 |
| 清退 | 故障回收有据，正常清退失败 | 309 首个核心故障为 RX 看门狗 -8，9653233−8652080=1001153 μs。事件 135 另有 stage 10、-9。父链退休 fault=-9。已停放，池、TXPD、buffer、队列归零，credit 2。方格 DOWN 顺序 257，事件 9 最后进入/返回 258/259。129 次事件累计 134，活动期对账 133，保留 1 次冲突。末笔 pending 1→0、credit 15→16，仅计故障尾部。0x2804 回执 0428010008，phase 8、组表 [0,0]、列表空。路径分别标取消，0x280e 未提交。无成功 STOP、撤路、RELEASE 或安全复用结论。 |

#### 309 首个可证阻断与时间假设

原始 UART 行 189、202、207～214、248～264，结合 linked-rx.asm。135 个 RXPD 全有 DONE，合格 5 个均查询得到 0。其余掩码签名/原始 11 位长度为 0x8001/0 ×78、0x8010/324 ×47、0x8008/324 ×5。事件 11 的 index 5 原字为 0x8090、10384，早于本端事件 13 首次装载 320 B。原厂 0x347d6a～76 检查失败到 0x347e3e～56，记录并释放。未到 0x347e2a 的长度查询及 0x347e3a 的内容分派。324 未经扣长，未验证 MIC 或 CRC。与其他路径状态的相关性不能证明此轮物理错误类型。

采样 16 条，无溢出。4 条合格空样本偏移 38～499 μs。2 条 bit0 不作时间解释。另 10 条事件 11、13、16、17、23、39、64、80、101、123 含 9 条 0x8010 及 1 条 0x8008，原始时间对应本地排程后 12～37 μs。相对各自父时基投影的条件残差均在 −2～−1 μs，跨事件 40 的第二版图。check-ticks.json 从原字独立计算，index 5 的事件 8→11 和 index 3 的事件 7→13 均非重复时间。不能排除错误描述符的其他字段陈旧，不能把 10 条算作有效同步，不能外推其余 42 条。同轮六种频点预测都相同的 61 个事件仍有 46 条 0x8010 和 4 条 0x8008。没有证据支持仅扩大窗口或改信道图来处理零交付。

#### 时隙差额，静态推导

同一原厂签名镜像与 controller-mapped.asm 的 0x5265c～526fb、0x5290e～52975、0x59182～591b5 的映射字节一致。0x526b0 加 4，0x526f6 调 airtime。0x52948、0x5296a 分方向计算，0x52952、0x52972 存余量。309 UART 第 366 行 B0 整包零基 [35,41) 为 b2 0c f8 00 f8 00。按已协商对称时隙推得每方向 3250/2−248=1377 μs。对照 1 MHz 的 7017f600f600 得 2754 μs。WS63 audio_iob_gfsk_airtime 以 PDU 上限 327、MIC 预算 4、CRC24 计算 2 MHz 得 1382 μs。T/XS 10002 V2.2.0 §6.2.2 明确前导 10 μs 不随带宽缩短，见 radio-reference-20261102-r2/T-XS-10002-2025_V2.2.0_.txt 行 728～738。1377 恰为 2754 的一半，未证明 ROM 内部公式或实际发射时长。两值加 125 μs 保护并向上对齐都为 13 tick，保持现有参数。

以下复核只读，不复位。使用原路径的外部 SDK、固定镜像、构建和前序证据。t/verify-offline.py 是封存前的原脚本，当时 12 份输出逐字节复现。加入 SHA256SUMS 后 map-replay 的 checked_manifest 从 false 变为 true，原脚本因此不再匹配。保留完整原目录。封存后用同级 hi3372-rx-stamp-309-20261213/verify-sealed.py，摘要 `01ba1774d6c728e96ca0a661f21df3135a0ec15ee4cf935648be24fe816f4f9f`。它先核对固定清单及全部 277 项，再按部署提交读取 81 项源码及工具、校验其余 116 项冻结输入。明确要求 checked_manifest=true，所有其他字节及退出码相同。不能把核验脚本返回 0 当成 PCM 成功。

```sh
t=artifacts/ws63-audio/hi3372-rx-stamp-window-20261213
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B artifacts/ws63-audio/hi3372-rx-stamp-309-20261213/verify-sealed.py
```

### 2026-12-13 SED_STAMP 单停点冻结条件

前一正常轮 RX_STAMP 在 309 有 52 个长度为 324 的异常描述符，两端均无正式回调。更早的 START/WAKE 停点轮未进入媒体。此次保持实装 HANDOFF 与 RX_STAMP，独立判别方格首次构造时的分配地址、有效起点、长度、Host 前缀、父子图和 PHY 选择。原厂 bmic 79ff4ed4… 的 0x3c494 至 0x3c4e8 在 SED+192 的 bits11:10 等于 2 或子对象 +320 非零时，从 SED+92 和 +114 组合 PD+18 低七位，另一分支清零。定位依据为 hi3372-llcp-rx-dispatch-20261206-r1/controller-mapped.asm。该推导仅适用于此镜像。

计划位于 artifacts/ws63-audio/hi3372-sed-stamp-20261213/plan.json，SHA-256 为
`6a087caba43c9cc9c9a31120076e0dcb4491513a3cab0d33119b7beff665a00b`。
先验方格原安装和故障停放后 36 项、双核代码信息，309 重新读取 [0x230000,0x3c3000) 并核对填充及本轮标记。此次不写 Flash。方格 G、309 T，一轮不补跑，名义 3 s 源、30 s 观察，原 320 B/10 ms 和原加密、缓存、时间门槛、时隙及 credit。不启用 IQ，不做 B4。0x3c4fa 最多停一次，先核实触发器及核恢复。该点早于 0x3bcbe 入队。即使图、前缀、选择位和长度一致也只记为构造证据。与 309 同事件或同包、RF、正常清退及性能仍须独立取证。预检失败或未命中保留原因，不另行触发。

主机工具 343 项通过。前轮 277 项封存及 12 项回放保留原判据，日志在 hi3372-sed-stamp-host-20261213。此处未构建固件或申报实板通过。离线命令见 tools/ws63_audio/hi3372_peer/README.md。

### 2026-12-13 方格构造现场与 309 子图差异

**实板 1/1，媒体 FAIL，零重试。** 观测提交 4c6bb5c2e。目录
`artifacts/ws63-audio/hi3372-sed-stamp-20261213/`，下列路径均相对该目录。
冻结清单 frozen.sha256 有 197 项，SHA-256 为
`63a7010b9593c48316417a4aef822c5e0e5713a84c89397b14501250296ffc8b`。
结束后 SHA256SUMS 有 320 项，清单哈希
`08618449a61cb49fbe07f7ddf330a84828b2cfc78fb955f526be668400a08573`。
复用 dbdb78b60 方格 G（签名 5e19da96…）及 ca23ee38b 309 T（签名 b0ac7280…）。
没有刷写。readback309/result.json 和原始读回覆盖 1,650,688 B，含 FF 尾部，
完整 SHA-256 为 `f02f1d7dfd3fb491e2d0d54d46f6cc67e6c63e2f51cda7760ce5c395f425cd91`。
G 采用原部署整区回执、本次两核代码信息和 36 项停放记录核对。本轮没有对 G 再读全区。

| 问题 | 结论与证据 |
|---|---|
| 调试状态 | 通过。observed-3372/sed-txpd-boot-trace.log 第 6154、6155 行唯一一次构造及选择位。第 6500、6519、6520 行触发器恢复，MCPU 运行。读取阶段 994 ms，严重扰动，不能用于正常吞吐、期限或无线判定。两端观测进程退出 0 仅表示采集完成。 |
| 配组、OPEN、同成员及 START | 本轮 protected B2、组 8、标签 0、方格本地组 0、成员 0xa2、双数据路径及双向 START 有据。309 父代次 1、ACB 0、子 1，instant 49800。见 independent.json、queue-timeline.json 与 media-availability.json。两端本地编号分别核验。 |
| 发送构造 | 首个 Host 斜坡 320 B 完整核对。G 构造时 event 原值 13、count 14，H=0，GLE 数据 0x19a68，DLI 四字节 00 00 40 01，item 324、offset 4、AUX 320。PD+4 为 0x669b 个四字节单元，F=0x19a6c，PCM 前缀 01 10 02 10 03 10 04 10 与 Host 一致，PD 长 324。仅前 8 B 在该点比对。PHY 选择为清低七位，PD+18=0，与本机指令一致。不能据此推断空口调制、MIC 验证、自动头、发射或交付。 |
| 父子图 | G 父图低 76 位 `ffffffefffffffefff0f` 与 T 的 B2 和首次绑定相同。G 子图 `aaaa4a45555555455505` 只命中合法 2 MHz 中心交集，邻频合并候选 `aaaa4a55555555555505` 不同。两组高四位均为 8，未参与比较。T 初始与末次回读仍为完整父图，23 次开始、0 次换图，rev 1、effective 44560。双方 SED CRC 为 003b78。见 check-sed.json 和 observe/23121309.uart.bin 第 280～304、353 行。仅证两个配置快照差异，没有同一 RF 包或换图证明。 |
| 旧判据 | 保留 map_binding.bound=false。构造链、Host 前缀和 PSN 通过，item+38 实读 00 40，原 dli_matches_item 将低 12 位按 320 核对失败。签名原字节见 queue-source-check.json 和 constructor-bytes.json。首次审计范围结束在指令中间的 queue-bytes.err 保留。0x4e554..55c 把对象减 24 后入链，+38 对应对象 +14；0x4e620..686、0x4e6a2..6c4 对末两字节移位重排。0x3bc14..26 构造长度来自 +26、+34 和 H。另以版本化证据复核，原判据、DLI 和 PCM 不变。 |
| 309 原生接收 | 23 个描述符中合格 5 个且均为空，18 个异常。事件 23 报 -7，旧 map-replay 仅能处理特定 -9，保留 insufficient 和依赖它的 check-ticks.err，不推断完整事件关联。停核期间未复现上一轮的 52 个长度 324 异常。 |
| 正式交付与消费 | 失败。G 运行 1.330063 s，首末生成跨度 1.285875 s，生成及 SDK/A4 返回 13，过期 116。T 生成 9，首末跨度 0.079755 s，延后读故障不计发流。两方向正式回调、有效帧、数字消费及补零均 0。无接收样本可验证内容。 |
| 309 退休 | UART 第 152、329、379～380 行。下交 9，8 项装载并归还、1 项装载前取消，收集 9。公开最终 UNCONFIRMED 7、取消 2。credit 2，TXPD、缓冲、在途与队列均 0，停放不计正常 RELEASE。 |
| 方格退场 | 失败。receipt-check.json、raw-boundaries.json。12 次事件 9 合计 13，DOWN 后仍待 11，末笔 1→0、credit 15→16。活动账只配到 1 笔、应用 2、冲突 11。peer_iso_group.c 的 lost_credit_settled_locked 只接纳完整在线配平或证据完整的单笔迟归。两路取消，组 8 仍为 phase 7，表 [1,0]、链非空，未下交正常撤路或删组。postfault-check.json 再读 36 项及双核信息不变，保持隔离。禁止据总数或空闲复读强行释放。 |

首个需修正的双端可见配置差异在 2 MHz 子图。309 的 linked.asm 0x33971e
对 **wire** 使用 `54 55 15 55 55 55 55 55 55 15` 投影，剔除 RF 0、22、
78、79 后对应 SED 掩码 `aa aa 4a 55 55 55 55 55 55 05`。当前 IOB
未见同样调用。T 侧宜保留父图、代次、有效时刻和安全守卫，仅在匹配原厂
2 MHz T 模式时生成子图。后续换图策略尚待验证。无法据本次构造解释所有
带载错误。RF 未采，CRC 解码和唯一关联均 0。E310 powered 双路预检及后续
RETIRE 登录失败单列，见 coupler-rf-evidence.md。B4 和标准 0x0022 未重试。

以下均为离线核对，不运行窗口中的启动脚本。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
t=artifacts/ws63-audio/hi3372-sed-stamp-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$t/parked-check.py" offline
python3 -B "$t/check-sed.py"
python3 -B "$t/raw-boundaries.py"
python3 -B "$t/receipt-check.py"
python3 -B "$t/queue-bytes.py"
python3 -B "$p/media_evidence.py" "$t"    # 原退出码 1
```

### SED_STAMP 队列字段解释 v1

固定镜像 0x4e614 置掩码 0xfff，0x4e620..638 处理 TS=0。
若 d 是四字节 DLI，最终半字为
`((((d[2]<<8)|d[3])>>2)&0xfff) | ((d[3]&3)<<14)`。
此重排会丢位，不能从中单独恢复业务长度。现场 d=00 00 40 01，
实际 +38 为 0x4000，符合该末次写入。业务长度独立来自 Host 实长、
排队范围和 AUX。保留旧 dli_matches_item=false 及两份原 FAIL 逐字节回放。
本次构造点不支持据此更改发送封装或 RX 起点。

离线 `python3 -B tools/ws63_audio/hi3372_peer/media_txpd.py --sed-stamp "$t"`
使用上节的环境和目录，检查队列 9/9、身份与构造上下文 11/11。
独立输出 hi3372-sed-stamp-host-20261213/constructor.json 的 SHA-256 为
`6885ec7fc846653d33bf8afeacd52d0441fb0499c5f83be4ab138c3b37d3079b`。
相关 77 项主机测试通过。未新增实板轮次或 RF 证据。

### 2 MHz 子图候选，主机与构建

选择依据为 SED_STAMP 原始五个半字和 309 已链接的 0x33971e 指令。隔离开关
`--vendor-child-map` 仅接受既有受保护的 309 T / 方格 G QUERY_MEDIA 配置。
未指定时保留原全父图。ws63_iob_child_map 在 translate、首次重新选图、
每事件父图复核后取物理中心交集，少于两个中心或保留位非零则拒绝。
下限两个为本地保守准入。父层 B2 对照、first_map、revision、instant 及
map_witness 仍用完整父图。legacy+50、LM+76、安装图、event selected/live
和读回均采用同一子图。保留原父过渡，即使仅非中心变化。未假定 G 永久冻结首图。
只在退休输出 VENDOR_CHILD_MAP，版本 1。离线以独立的 RF 位域先投影再压缩。
新计划与 UART 声明缺一、重复、B2 身份或父图错误均拒绝。不修改 -7/-9 故障语义。

证据目录 hi3372-child-map-309-20261213。仓库根目录执行
`bash artifacts/ws63-audio/hi3372-child-map-309-20261213/build.sh`，复建需将脚本的
输出目录名改为未使用名称。完整命令沿用 RX_STAMP 追加上述选项。
输出 build-fangge-media-309-child-map-20261213。SDK 成功，ELF
`5ef8da71c14827be3f4bc58b7ca4c21a6a995cf6f9d5f87d08004502d4dac0bb`，
签名 `581b8fe328b9b8aaf4e3e26722763f8dc3a3cde9807e65e6b548d5a1b255cceb`，
FWPKG `0922abdeee5bcea7ca6937280a1352504b5030c882012b5d884d46f248a35783`。
ELF 的 0x284666 与 0x2847ba 调同一转换函数，事件路径保留选图、首图复核与见证，
签名中保留两处掩码与一处版本标记。source.sha256、candidate.sha256 供独立核对。

主机 Clang ASan/UBSan 1814/1814，因沙箱限制关闭 LeakSanitizer。
另有直接工具 61 项、互通工具 348 项、信道图 29 项通过，部分重叠。
子集 GCC 4/4 需 -fno-builtin-remainder 避开既有函数名冲突。
原 GCC 与 LeakSanitizer 失败留在 hi3372-child-map-test-20261213。
两板旧 FAIL 和构造诊断独立回放未变。此处仅候选，未声明硬件修复。

### CHILD_MAP 唯一窗口的部署边界（2026-12-13，实测前冻结）

沿用 HANDOFF 方格 G 的已装镜像与签名 bmic，309 T 只改变子图选择。
对照是无停点 RX_STAMP。SED_STAMP 的停点扰动仅用于定位，不能作交付率对照。
窗口 artifacts/ws63-audio/hi3372-child-map-window-20261213 的 plan.json
SHA-256 为 2c4799b2b296d5eb7653f6f374ae80274fab47fa429001410d06d29eb904b47c。
309 来源 8eebb1255，整区 [0x230000,0x3c3000) 写前 1650688 B
f02f1d7dfd3fb491e2d0d54d46f6cc67e6c63e2f51cda7760ce5c395f425cd91，
与上一版完整回读逐字节相同。写后须匹配签名文件及 448 B FF。
本地 349 项互通工具测试通过，历史 RX_STAMP 12 个输出及 SED_STAMP 构造回放不变。

方格读回 preflight3372 的 36 份停机后记录与前次相同，两个镜像见证匹配，
父链已断，双路径取消，无在途调用。组 8 仍隔离，阶段 7，未取得正常删除。
仅允许经原整机 PMU 复位隔离旧组，不在原代次重用、强制清零或补计 RELEASE。
绑定部署、回读及观测所用脚本和实际命令见本目录 bind.sh、install-309.sh、
freeze.sh、observe-once.sh、review.sh。仅一个正常窗口，重试为零，不设蓝牙核停点。
源目标 3000 ms，观察 30 s，时长以实际记录为准。要求父图与 B2 身份、正确子图
读回、正式双向 PCM 回调与内容、消费、正常 STOP/RELEASE 及资源分别对账。
旧失败保留。无本轮 IQ，不推断无线发送者或 MIC。

### CHILD_MAP 实板结果，2026-12-13，双向媒体 FAIL

固件 8eebb1255，部署与观测 5c56b2dd6。一次正常运行，方格 G／23121309 T，
无停点、重试或额外 RF。以下文件均在
`artifacts/ws63-audio/hi3372-child-map-window-20261213/`。SHA256SUMS
含 264 项，清单 SHA-256 为 da0d02721943e1df6edf6f5c517699a135d6af9db920765fa9302761a63493e7。
plan.json、deploy.sha256、frozen.sha256 依次记录范围、部署前及运行前身份。
309 全区 1650688 B 已逐字节比对，SHA-256 为
73b6ed876ce9cf1d77cd111792ed573efabcde054f4ce64baf8fd8b4e481cc6f。
见 flash309/metadata.json、readback309/result.json 及 AP1 原始记录。
沿用方格 dbdb78b60、签名 5e19da96…、bmic 79ff4ed4…，未重刷。
两个观测程序退出值为零只表示采集完成。独立控制和媒体验收均返回 1。

| 分项 | 判定 | 原始证据与边界 |
|---|---|---|
| 保护父链、成员与开始 | 局部通过 | independent.json 与 media-availability.json，组 8、标签 0、方格成员 0x00a2 同代次 UP，两向路径 READY，START 回复 03010200、反向 START 成立。309 本地 handle 1，两个句柄不等同。控制未完整退出 |
| 父图和子图 | 309 投影及采样读回通过 | UART 316 起、372–378，B2 instant 49640，父 revision 1 生效 45120。完整父 SED 7ffeff0ffeffffefff0f，子 SED 2aaa4a05545555455505。首 8 和末次 132 共 9 个独立读回，LM 与 SED 一致。133 次启动，未换图，未验证运行中更新。CRC 本地 006a62，273 次比较无差异，不证明空口校验正确 |
| 方格下交 | Host 到 A4 通过 | observed-3372/first-tx-icb.bin，前缀 a4a200440100004001，329 B，DLI 324，业务 320，PSN 0、PB 0、TS 0，首帧全部匹配。SDK 与 A4 入口、成功返回集合均 0～133。不能指派到特定空口事件 |
| 正式接收、消费 | 失败 | 方格源 1.360062 s，生成跨度 1.358656 s，生成 135，接受 134，过期 1。309 生成和提交 98，首末跨度 0.969313 s，首帧至观察停源 1.016491 s。双向有效回调、消费、补零均 0，无有效内容样本。方格 first-icb.bin 24 B 全零，未观测到逆向 Host 入口 |
| 清退 | 故障退场有据，正常 STOP／RELEASE 失败 | 见下文。组删除与路径故障取消均不能算正常解除。无新 START |
| RF 和协议结论 | 未执行或证据不足 | IQ、CRC 解码、唯一同包关联均 0。无此轮 G 子图实读、双向频点、物理错误类型、无线 MIC 或封装唯一性证据。E310 恢复上电后的独立双路预检 59 项清单复核通过，其后 RETIRE 管理连接失败仍保留，见 coupler-rf-evidence.md |

**第一处接收断点。** 309 UART 188–214 与 231–253，事件 0～8 均合格且
长度查询返回 0。事件 9 RXPD 原始半字 0x8090、10384，掩码 0x8010、原始
11 位长度 324。早于本机首次装载事件 12，不能推定对端首次发射。其余直至
132 均为错误，V1 编号轨迹连续 133 项。124 个异常中 0x8010/324 有 107 个，
0x8008/324 有 5 个，0x8001/0 有 12 个。linked-rx.asm 的 0x347f52～5e
测试 0x3b3f，命中后 0x34802a 记错、0x348030 释放，不走 0x348012 长度
查询及 0x348022 内容分派。RX_BOUNDARY.forwarded=0、RX_NATIVE.queued=0、
RX_SERVICE.seen=0。原厂错误门是软件首个确定丢弃点，实际物理原因未确定。
不将这些错误分配给特定 PCM，也不改接收掩码、MIC 或时限。
24 条时间样本无溢出，18 条非 bit0 异常的条件偏移 11～38 μs、残差
−2～−1 μs，错误时间戳无有效同步保证。未测跨端时延。

**模型与对照。** child-samples.json 独立逐位压缩父图并按偶数中心选取。
board-manifest.json 的 vendor_child_map、first_map_binding、native_readback 通过，
完整正常退场与全量观测未通过。parent-contrast.json 对每轮自己的父图、
anchor 和 PRN 分别模拟采用全图和交集，不跨轮配对。RX_STAMP 的 135 个事件
中模拟会改变频点的 58 个全为 0x8001/0。新轮 133 个事件中模拟会改变的
68 个含 3 个合格空包、8 个 0x8001/0、56 个 0x8010/324、1 个 0x8008/324。
全轮 0x8001/0 从 78/135 变为 12/133。两轮环境、父图与种子未锁定，
不能声称因果、同频或修复了有效交付。交集后以同一交集模型预测相等亦非独立观测。

**清退。** UART 402–406，首次 RX 看门狗 −8，9503452−8503007=1000445 μs，
尚无播放轴。第 133 事件另记 stage 10 和 −9（取消）。以退休后的
FAULT_TX_FINAL 为准，早期 END 97 尚有一笔未收，最终 98 均已回收且
UNCONFIRMED。REARM_POOLS 的池、队列、TXPD、缓冲归零，credit 2，端点停放。
方格 media-completions.bin 活动期 128 笔归还 133，DOWN 后最后一笔保留
冲突，正常账本不平。media-credit-tail.bin 顺序 257→258→259，末笔
pending 1→0、credit 15→16。raw-boundaries.json 复核原始 a10428010008
与 0428010008，阶段 8、组行消失、两方向路径均故障取消。未提交正常
撤路或 STOP。上轮 SED_STAMP 多笔冲突和阶段 7 不补判。

离线复现使用部署版本的工具，在仓库根目录执行

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B artifacts/ws63-audio/hi3372-child-map-309-20261213/verify-sealed.py
```

封存窗口中原 verify-offline.py 因绝对路径和相对路径的区别退出，
原始差异及日志保留在同级 hi3372-child-map-309-20261213。verify-sealed.py
沿用相对路径，仅核实封存后 checked_manifest 从 false 变为 true，
其余内容和 11 项返回值复现，包括三项返回 1 的失败。

### 方格断链后多笔归还的限定处理，2026-12-13，主机和 SDK

SED_STAMP 的原始记录只保留 DOWN、末笔进入和返回，不足以还原 11 笔中间过程。
保留阶段 7 与 11 次冲突。CHILD_MAP 的实际结果是单笔迟归，只使用历史固件。
两轮都没有正常 STOP。以下新逻辑没有在板上执行。

在 peer_iso_group.c 的原有 Event 9 入口及原 FSM 返回点，使用同一安装的
原有短锁与成员行观测。新增 12 B 本地汇总 hi3372_media_loss_tail，记录核过的
事件数、归还包数和第一个错误序号。单启动单安装，路径、连接代次、组、成员、
句柄或行身份变化、重复 DOWN、重入、IRQ、饱和、计数不连续均不能提供通过证明。
每次须从 DOWN 的 pending 和 credit 加减已核包数得到本笔前值，再由本笔包数
推得后值。汇总保留首错。只有断链前原始完成全部有效、断链时在途数恰好由
后续各笔归还、最后实际 pending 为 0 且额度回初始值，并且应用、控制与
路径均满足原故障静止检查，才允许原 AS 任务执行一次原故障删组。
未改写任何额度，不循环重试。断链后冲突继续留在原始账本，故障删组成功仍
返回非正常结果，不变更 STOP、正常撤路、RELEASE 或同一启动内资源复用判据。

证据在 `artifacts/ws63-audio/hi3372-lost-credit-series-20261213/`。
基于 b241d26d0，见 input-files.sha256、source.patch、host.log、peer-suite.log、
fixed-receipts.json、linked-extended.txt 及 sdk/manifest.json。复建时从仓库根目录
指定新的输出目录。参考命令如下。

```sh
p=tools/ws63_audio/hi3372_peer
d=$(mktemp -d artifacts/ws63-audio/loss-check-XXXXXXXX)
UBSAN_OPTIONS=halt_on_error=1 ASAN_OPTIONS=detect_leaks=0 bash "$p/check_host_paths.sh" "$d/host"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest discover -s "$p"
python3 "$p/build.py" ../hi3372/headset "$d/sdk" --native-label-control \
  --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
  --stock-peer-schedule-control --stock-peer-gfsk-2m --host-sdu --peer-control --native-media -j8
```

Clang ASan/UBSan 78 项，工具 349 项通过，旧 HANDOFF 的 46 个二进制夹具逐字节相同。
实测应用代码配模拟 Host 行与原厂事件。两种正例均在活跃期先还 2，再模拟
DOWN 后 11×1 或 3+8。故意在中途破坏一次 credit 再还原总数也拒绝删组。
SDK demo_bmic_rx 构建成功，ELF 73a26a6fb2674d3b3880ed8ce936b494c8e7085ee1315b66edc2b44d3926bc5d，
签名 5c5607777d867db47ddd500b8da8ffda282c6ed3391d91fc66af4c55feb6c956。
旧 160/172 B 结构长度不变，新 ELF 地址已变化。未登记成可烧录的历史镜像，
下次确有独立判别条件时须绑定新 ELF 和实装回执并采集 12 B 汇总，
不能用旧读址。这项工作不解释媒体零交付，也不能据单笔窗口验收多笔清退。

### 309 RX 基值双读，2026-12-13，仅候选

CHILD_MAP 的第一处可见分界在 309 事件 8→9。后者尚未通过原生状态检查，
没有完整 SDU 或可核实的远端 PSN。另一个容易混淆的本地失败可按同一台
309 的 TCXO 时间排除其先发性。原 UART 382–383、402 行，CORE_FAULT
观察到 RX 看门狗 −8 的时间 9503452 μs。CHILD_CRYPTO_FAILURE 的首个
本地父链检查失败 −9、reason 20 出现在 9739416 μs，晚 235964 μs。
参见 ws63_platform.c 的 platform_now、audio_core.c 的 receive_watchdog、
ws63_parent_crypto.c 的 first_live_us 及 ws63_parent_crypto.h 的
WS63_CRYPTO_LIVE_PARENT。打印行顺序与实际取样顺序有别。该时间关系不排除
此前的无线完整性错误。原 ELF 的 0x341374～0x341382、0x341208～0x341212
显示 ACB 使用状态 bit4 检查 RX MIC 相关标志。IOB 的 0x347f52 和
0x348026 只证明拒绝。不能移用 ACB 解释，不能据 0x8010 声称已识别 MIC 错误。

为区分接收基值在空帧、首个异常及其后是否变化，保留原 24 槽的选择规则和
RX_STAMP_ROW。在 ws63_native_iob_rx_phase_record 已有 owner、调度及 SED
边界检查内，使用与 ws63_native_iob_update_identity_read 相同的接收侧 39 位排布，
对所选描述符连续读取两次半字 35、36、37，高半字只取低七位。
取样发生在原生描述符处理之前，和事件结束后的稳定检查点语义不同。
不读载荷、密钥或 IV，不写 SED，不增加循环重试，不改变原生处理结果。
只由退休任务输出相邻的 RX_STAMP_BASE。按 generation、handle、槽号、
描述符序号、事件绑定原行。错位、缺行、溢出、越界、旧模式混入则证据不足。
双读不同保留原值且无稳定值。读数相同不能证明新鲜、原子、空口身份、
计数器机制、MIC、有效 SDU 或正式交付。未测 ISR 墙钟增量和 UART 证据完整性。

证据 `artifacts/ws63-audio/hi3372-rx-base-309-20261213/`，源码基于 69b8d7f31，
见 source.sha256、candidate.sha256、build.sh、host-tests.log、peer-suite.log、
rx-policy-tools.log、check-linked.py、readback-abi.json、prior-replay.log。
从仓库根目录复建时复制 build.sh 至临时目录，仅更换未占用的输出名，参数为
CHILD_MAP 全部参数追加 `--vendor-rx-base`。CMake 主机配置用 CC=clang、
-DAUDIO_SANITIZERS=ON、ASAN_OPTIONS=detect_leaks=0，测试名
native_iob_secure_installation_model。首次按可执行文件名筛选未命中，随后已用
正确测试名和 --no-tests=error，另跑全套 1814/1814。互通工具 352 项，
含重叠的 64 项定向验证，覆盖 39 位上限、两次读数不等及错配拒绝。
原版主机及原始记录不能替代实测。历史窗口完整冻结校验要求原部署源码，
工作树更新后产生的差异见 changed-inputs.log。check-previous.py 按 5c56b2dd6
的 Git 对象独立匹配 88 条源码条目并核对实际证据，三个窗口回放不改变原结论。

SDK 输出 build-fangge-media-309-rx-base-20261213。ELF
56e441b00754480874568595202c48e5d0ea144516f8e4a5ca01adba47bc17ae，
签名 73703acdf2c24dd6d968ec28b457f2cf7857b694abf888cc1f0a45b2f3d8fdad，
FWPKG 1569bca9d3048b62f3e06bbf24a9dba8d80e4c15bd05d8c08c2d58bc09eec6c6。
0x281be6～0x281c22 可见六次半字读取和两次 127 掩码，签名中格式串一处。
rx_phase 静态对象 4448→5040 B，记录函数与退休报告入口仍为 64、192 B，
不是整链峰值证明。未烧录，无实板结论。下一次部署需独立绑定实际固件及原始
回读范围，不能复用 5c56b2dd6 的应用身份或借用上一轮 B2、RXPD。

### 2026-12-13　RX_BASE 单变量实装前核验

沿用 b646e77bd 的 309 候选与 dbdb78b60 的方格 HANDOFF。唯一新增量为 T 侧
已有 RX_STAMP 槽位的成对接收基值读取。保留 CHILD_MAP 的 2 MHz 交集及现有
320 B / 10 ms、缓存、交付门槛、加密、credit 和时隙。方格不改镜像，不混入
69b8d7f31 的方格候选。仅一次正常方格 G / 23121309 T，名义 3 秒源、30 秒观察，
不重试、无 AP2 停点、无 IQ，不重复空 ISO、B0/B2、B4。必须另计实际源时段。
设备端正常 STOP、RELEASE、两端正式回调、内容、消费和资源对账门槛不变。

原始证据根目录为 `artifacts/ws63-audio/hi3372-rx-base-window-20261213/`。
plan.json SHA-256 为 459fd397361f8b1d8ec22c7af3fc59784a84e2c371085a2ea64248a2e705caa9。
verify-309.sh 读取 [0x230000,0x3c3000)，前后主核运行，preimage309/application.bin
等于 CHILD_MAP 整区，SHA-256 为 73b6ed876ce9cf1d77cd111792ed573efabcde054f4ce64baf8fd8b4e481cc6f。
preflight.sh 经 HSLink 实读 preflight3372/，36 份记录与上一轮一致，两份代码标识一致。
该 G 已断开，阶段 8，两路径取消、无在途生产、组已移除。保留最后一笔完成冲突。
本轮另用 RX_BASE_AP1 校验签名应用加 192 B FF，整区预期为
7d980086322e94ad41c29b9ff49638ac4cd8c85d3800893545657510074555af。
从仓库根目录执行 `bash "$t/check-pair.sh" pre` 可在部署前核对，部署后用 post。
t 指上述根目录。执行 install-309.sh 将擦写 309 应用区并复位，observe-once.sh
会复位两板，均有单轮保护。仅离线复核不执行这两个入口。

静态判别依据为 309 新 ELF 的 0x347c3a、0x347cae 和 0x347e00，
以及 bmic 79ff4ed4… 的 0x3cd18、0x3c52a、0x3c582 和 0x3cd68。
本配置双向 FT、BN 为 1，正常启动先写基值再推进软件计数。假设本轮无取消、
跨回绕或事件混用，检验每份稳定的 39 位读值是否等于其 RX 描述符的事件号。
不以回调次数、Host 序号或首个带载帧为基准。不稳定读值单列，未抽取事件无结论。
参照多轮静态推导无法证明对端实际取值、包身份或硬件错误原因。

本阶段主机互通工具 354 项、定向 48 项均通过，集合有交叉。peer-suite.log、
pair-tests.log、previous.log 保存结果。旧三窗口按原 Git 对象回放结论不变。
截至预检只完成前镜像和退场实读，尚未写入或启动本轮媒体。

### RX_BASE 实板 1/1，正式 PCM 失败，2026-12-13

沿用上述方案和签名。部署与观测提交 `10c31186d`，309 固件源码 `b646e77bd`，
方格 HANDOFF 未重写。309 的 flash309/metadata.json 为 finished，AP1 回读
1650688 B，整区与上文预期逐字节一致，烧录和部署核对通过。一次观察 30 秒，
无重试、无 RF、无方格蓝牙核停点。两板保留当轮固件。下述 t 为
`artifacts/ws63-audio/hi3372-rx-base-window-20261213`。原始 279 个文件
SHA256SUMS 本身为 e4f8ea6366927efc9e1915748dadd5de8000bd20a5ee2fd7517ae9fc73bf0ee2。
observe/23121309.uart.bin 为 820b64838a1875a321726cc120c9d9d151698df123a525ee678785a47f5aa168。
方格原始记录在 observed-3372/，两端采集程序均退出 0，媒体判据仍为 FAIL。

| 边界 | 本轮实板及原始回放 | 判定 |
|---|---|---|
| 原厂控制 | 已鉴权，组 8、标签 0、方格成员 0x00a2，309 本地 child 1。双向装路、OPEN、START 及反向 START 应答可核。raw-boundaries.json、queue-timeline.json、media-availability.json | 控制进入活动阶段。完整 independent.json 仍报 native_auth_retirement_unverified，不能判全生命周期通过 |
| 方格 G | 源启停区间 1.346781 s，首末生成跨度 1.321688 s。133 产生并下交，A4 入口及传输返回 0 各 133，首帧斜坡正确。ICB 匹配入口 0 | 不能推定实际发射。正常源时长、正式 RX、消费失败 |
| 309 T | 98 产生、提交、装载、归还、收集，首末生成跨度 0.969813 s。FAULT_TX_FINAL 为 98 UNCONFIRMED，早期 END 尚少末笔。原生有效载荷入队 0 | 全部退休，空口结果未知。正式 RX、消费失败 |
| 两方向 | 各端正式有效回调、数字消费、补零均 0。没有可用于逐帧跨端匹配的内容，未建立正常播放轴 | 无法用内容差错或重复计数 0 判内容成功，不报稳态丢包或时延 |
| 故障退场 | 309 REARM_POOLS 的 TX/RX、原生 RX、TXPD、buffer、在途均零，credit 2，停在 parked。方格两路径取消，DOWN 时 pending 1 / credit 15，末次归还后 0 / 16，Event 9 共 133、在线入账 132，冲突 1。组 8 在 phase 8 移除，Host 行消失 | 故障清退与正常停流分开。未观察到两条正常撤路完成，STOP/RELEASE 和复用未通过，不能用最终额度覆盖冲突 |

**首个失败边界。** UART 第 195～222 行、linked-rx.asm、receipt-check.json。
134 个事件有 134 个 DONE，9 个合格均查询为零。事件 4 首现 0x8081，随后
5～9 又是空帧。事件 10 开始连续 124 个异常，首条原字 0x8090、10384，
长度字段 324，早于 309 首次装载的事件 13。原厂 0x34804a～0x348056
以 0x3b7f 再去 bit6，有效掩码 0x3b3f，拒绝后不查业务长度。
全部异常按含 DONE 的签名和原始字段分为 0x8001/0 ×59、0x8010/324 ×62、
0x8008/324 ×3、0xa000/845 ×1。事件 58 的 845 未证明为真实帧长。
这些值不能作为 CRC、MIC、有效 SDU 或发送者身份。先有原生拒绝，缺少
进入 Host 的业务数据，无依据修改拆头、期望 PCM、缓存或交付时间。

**计数与时间。** raw-base.json 独立逐行检查 generation/handle/i/n/event/scheduled，
18 组均稳定且等于本地事件号，含 4 条合格空帧、2 条 bit0、12 条 0x8010，
无溢出。首个 324 样本为事件 10，双读 10。事件 9、35 等未取样，
也没有证明对端或硬件内部使用同一基值。12 条 0x8010 条件投影残差
−2～−1 µs，异常时间不作有效同步。UART 第 333、401、420～424 行的本地记录显示
134 次正常排程，无取消。RX 看门狗 −8 在 9574114 µs，距进入流态
1000780 µs。父链首次保护检查失败 −9 在 9811056 µs，晚 236942 µs。
仅比较同一板的 TCXO。未校准跨端时钟，不用行序推定因果。

**换图的独立线索。** 第 355～356 行，事件 34→35 本地时间前进 80 tick，
T 原生前后和 LM 核对通过。split-raw.py 从 UART 重算首图和各次 T 交集投影，
按“G 一直使用首次中心交集”这一个待验证假设分组。map-replay.json 同时保留
其余模型。模型使用 T 的实读子图，不包含当轮 G 子图实读或测量频点。

| T 事件 | 预测关系 | 事件数 | bit0 | 0x8010/324 | 0x8008/324 | 0xa000/845 | 合格空帧 |
|---|---|---:|---:|---:|---:|---:|---:|
| 0～34 | 同频 | 35 | 2 | 23 | 1 | 0 | 9 |
| 35～133 | 同频 | 45 | 3 | 39 | 2 | 1 | 0 |
| 35～133 | 异频 | 54 | 54 | 0 | 0 | 0 | 0 |

该关联支持优先核对 G 在父图变化后实际保留或更新了哪张子图。不能据模型
停用父图跟随。换图前已有 24 个长度 324 异常，换图不能解释异常起点。
134 个事件中全部投影一致的 52 个仍有 39 个 0x8010。接下来分别核对
同成员带载边界、反向 ICB 零入口和故障完成冲突。B4、0x0022 及高格式
低时延/AUTO 等仍独立验收。

**重放。** 原封存 verify-offline.py 传入绝对目录，与采集时的相对目录不一致，
首次检查停在 map-replay 的 window 字符串。原封存未改，旁目录保留首个失败和
relative-path.diff。通过相同的相对目录重放 14 项，独立总判据、媒体、
源尾三项仍为退出 1，其余 11 项退出 0。按部署 Git 对象检查原工具和源码。
以下仅读取证据，不连接或复位设备。

```sh
t=artifacts/ws63-audio/hi3372-rx-base-window-20261213
v=artifacts/ws63-audio/hi3372-rx-base-replay-20261213
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$v/verify-relative.py"
python3 -B "$t/split-raw.py" | cmp - "$t/split-raw.json"
```

### 按生效事件复核子图差异，2026-12-13，离线

`map_replay.py --by-revision` 在已核对的 T 事件边界分段，完整事件类别与
首批采样的稀疏上下界分开。旧选项 JSON 保持一致。命令见同目录工具 README。
结果为 `artifacts/ws63-audio/hi3372-rx-base-replay-20261213/revision-results.json`。
RX_BASE、CHILD_MAP、RX_STAMP 共 5 段，每个模型的同频、异频和 bit0 合计
均复现整窗。RX_BASE 的首图交集模型再与原始 UART 独立计算的 split-raw.json
逐桶一致。356 项工具通过，含 25 项 map_replay 检查。未新增硬件轮次。

T 的第 35～133 次事件（编号从 0 开始），下表分子为 bit0 置位数，分母为该
假设下的事件数。所有列均为模型，没有当轮 G 端事件级信道图实读。

| G 模型 | 预测同频 | 预测异频 |
|---|---:|---:|
| 跟随父图，取中心交集 | 57/99 | 无样本 |
| 跟随父图，合并 | 33/72 | 24/27 |
| 保留首图，取中心交集 | 3/45 | 54/54 |
| 保留首图，合并 | 4/35 | 53/64 |

保留首图交集模型在 45、76、90 仍有同频 bit0。旧 CHILD_MAP 未换图，
仍有 12 个 bit0 和 112 个长度字段为 324 的错误。维持原策略和失败判据。

**控制路径的静态范围。** 同目录 map-paths.py 复核 bmic 79ff4ed4… 原始
映射指令、表项及 bt_rom.sym 68053cbb…。0x3e3a8 和 0x54c72 处为初装相关调用。
另有表项 0x783b4 与 0x9d2c 将 0x0209 分派到 0x5455a、0x546fc。
0x54658、0x6f232 调用 0x6f1b4，经 0x3f1fe 可达子图选择路径 0x3c6a2。
0x54294 与 0x5430e 附近可见构造和下交。普通 0x0013 的 0x7815c 与
0x7873c 指向 ROM 的 0xda75e 与 0xda842，另见 0x34470 到 0xabb92。
ROM 符号无法证明普通换图后已建 IOB 子图必然刷新，也无法证明永远冻结。
309 的 ws63_native_llcp.c 中 vendor_open_rx_note 及调用方仅观察 B0/B1/B2/B4
及相关拒绝。QUERY_VENDOR_OPEN_RX_SCOPE 的 count=2、ignored=0 不覆盖
0x0209，未证明该过程在本轮触发。下一判别应在同一活动成员核对切换前后
G 端真实子图和父图。既有 offset_txpd_map_words 只适用已核对布局，
历史 0x3c4fa 停点发生在首次装载且读取用时 994 ms，不用于运行期结论。

### LIVE_MAP 单次判别冻结，2026-12-13

RX_BASE 留下两个可分开检验的现象。首个 324 B 拒收发生在 T 换图之前。
换图后如果 G 保留首图，T 预测的 54 次异频全部命中 bit0，但原窗口缺 G 实读。
本次保持 HANDOFF G 和 RX_BASE T 实装不变。在
`artifacts/ws63-audio/hi3372-live-map-window-20261213/` 固定计划 SHA-256
`1cf6010658af3c4769b4dc611fd4c195fdd78f7087a7b4d372f291106867d9e4`。
按 d70cdfb49 读回 309 的 [0x230000,0x3c3000)，全区等于已封存应用及填充。
方格的空闲预检见相邻 `hi3372-live-map-access-20261213/idle.log`。当时
AP2 状态为 0，未访问该域 SRAM。两份记录都不能证明活动成员状态。

方格 G／309 T 一轮，0 重试，30 s 观察，名义 3 s 的 320 B/10 ms 源。
先核实方格 36 份退场记录与两份代码身份，活动期只取一次 G 观测。触发见工具
README。850 ms 仅供主机安排观察，不能证明已经换图。无额外射频采集。

bmic 79ff4ed4… 的 0x32fec 按上限登记成员，0x3e45c、0x3e9d2、0x3ea44
可核对槽、父索引、成员索引和组反指。0x3fec0～0x3ff18 登记 116 B 组。
只在上限允许索引 2、480 B 成员与组地址合法且无重叠、双向引用正确、
组号 8、SED 基址 0x3778 时读取父子 SED。表步长 228 B，五个半字分别位于
+28、30、32、118、120，按对齐字加载后选取目标字节。只比较低 76 位。
+64 至 +75 的两组 39 位基值和成员 +92 逐项记录，0x3c52a 附近分步更新，
停点可能落在中间。要求同事务 B2、已鉴权控制、同组真实成员、双方安装和
T 变更轨迹。G 父图须唯一命中后续版本，首次与更新交集须可区分，基值及本地
事件号在相应段内部一致，才判该时点更符合哪一模型。不能外推整个运行期或
实际 RF 信道。旧失败、回调、正常清退、B4、标准路线、AUTO 和长期指标均独立。

### LIVE_MAP 实板及原始字回放，2026-12-13

实板执行提交 `64aefda8f`，同上目录。保持 309 应用 `b646e77bd`
（签名 73703acd…，包 1569bca9…，ELF 56e441b0…）和方格 `dbdb78b60`
（签名 5e19da96…，ELF 919e3b2f…）。全摘要见 plan.json 和 frozen.sha256，
后者 SHA-256 为 cc398924c5f169aa6d0426a828a2d7d572156c0ba29cc9b476fccf64503652bd。
预检、两端各一次重启和退场采集成功，1/1，零重试。原判据 **FAIL**。

- 控制记录 independent.json 和原始 HCI、UART 对应同一已鉴权 OPEN。
  G 组 8、标签 0、成员槽 0、句柄 0xa2，T 本地父代次 1、子代次 1、句柄 1，
  B2 instant 49160，PID a4baab。方格 UP、双向装路、309 READY 及 START 有据。
- 方格实机 AP0 两个活动窗口代码字均匹配，未执行蓝牙核停核。在线触发较主机
  计划晚 6028714 ns。见 observed-3372/result.json 和 normal-restart.log 第
  157～355 行，SHA-256 6da45f5394f871b5efa637a68540a6b341c8856b09cec20b16603ee408e9300f。
  两次整读不相等，输出 `LIVE_MAP_MISSING reason=unstable running sample`。
  没有同一事件原子快照。live-map.json 保留 bound=false，严禁补判通过。

**原始字段补证。** `ap0-fields.json` 使用冻结 Tcl 及 hi3372.cfg 的指令顺序
复核第 176～255、256～335 行各 20 次读序。回显不带目标地址，必须同时约束
代码字、完整读序、CSW、复原 TAR、槽上限 32、成员 0x1a87c、组 0x19ec4、
反指、父索引 1、子索引 2 及状态。两组 event/TX/RX 为 65/65/66、66/67/67。
成员事件先读，基值后读，不能据此推断实际收发计数错一。

| 低 76 位 | G 两次相同 | 309 首图 | 309 事件 45 起 |
|---|---|---|---|
| 父图 | ff9fe72cc7ff7d4fc00f | ffffe7efffff0500800f | ff9fe72cc7ff7d4fc00f |
| 子图 | aaaa4245555505000005 | aaaa4245555505000005 | aa8a4204455555454005 |

**推断。** 两次读数支持活动期存在父图已换、G 子图仍匹配首图的时段。
309 在 ws63_native_iob_config.c 的事件入口对新父图重新取中心交集。
原始 309 UART 的摘要为 06da7c34e22de37fe5e1ea4db5950561311aaf6f3a4e9d5ca9306d032ed9365e。
revisions.json 以 G 保持初图建模，事件 45～134 预测异频 55 次全部有 bit0，
同频 35 次有 2 次 bit0。尚无实测信道。事件 0～44 有 33 个原始长度 324
异常，先于换图。未由这些数据证明父图变化导致最初零交付。不能据此
冻结产品子图。下一步核对独立 0x0209 与普通 0x0013 是否到达受保护的同父链入口。

**媒体及故障清退，LIVE_MAP。** `media-availability.json`、`source-slots.json`
与 `observe/23121309.uart.bin`，实际源区间以各端本地时钟分别报告。

| 端 | 本地源与发送证据 | 正式有效回调 / 消费 / 补零 | 退出 |
|---|---|---|---|
| 方格 G | 启停 1.360594 s，首末生成 1.359125 s。生成 135，SDK 受理及 A4 入口/返回各 134，过期 1 | 0 / 0 / 0 | 接收 ICB 无匹配入口，DOWN，路径取消，组移除 phase 8 |
| 309 T | 首末生成 0.979857 s，首帧至观察到停止 1.021498 s。99 次提交、装载、归还、收集，全部 UNCONFIRMED | 0 / 0 / 0 | 无 RX 看门狗 −8，后见父链故障 −9。TXPD、缓冲、队列归零，原生 credit 2 |

G 同成员 129 次完成上报，合计 134，本地应用计入 133、冲突 1。
`media-credit-tail.bin` 的第 257～259 条顺序记录给出 DOWN 和末笔前后
pending 1/1/0、credit 15/15/16。故障后的局部恢复无法替代正常 STOP、RELEASE
及完整回收。本轮断开后只有一笔，未验证多笔候选。
`media.bin`、`tx-handoff.bin` 和固定 ELF 的 0x7005f0c4～0x7005f1a0 表明
过期计数包括跳槽和生成后过期两条路径。两份位图均仅有 0..133，135 次生成、
1 次过期且 SDK 无拒绝，结合最后生成 8351687 µs 和第 134 槽上界
8341218 µs，推断末槽已生成但迟 10469 µs，未提交。不能推断纯 CPU 开销或
调试干扰。未产生的尾段不计丢包。

309 原生 135 个 RXPD，9 个状态合格且全空，126 个在查询业务长度前被拒，
掩码签名 0x8001/0 共 60、0x8010/324 共 61、0x8008/324 共 5。
第 201 行首个 324 异常为事件 10，早于第 174 行本地首次 320 B 装载事件 13。
先排查带载时的原生接收与反向 ICB，不能通过修改应用拆头、时限、播放缓存解决。
无有效内容或校准延迟样本。没有采集 IQ，CRC 解码及唯一关联均 0。

**复核。** 231 份文件，SHA256SUMS 的 SHA-256 为
`1a257b0793f986ceade4f9d8d9b6eea568c8ddf09738848789d79fd6cf52da92`。
现场工具 367 项及两种 Tcl 解释器夹具通过，补证后工具套件 372 项通过。
8 份离线结果重放一致，含原 FAIL。无新 SDK 烧录及 RF 轮次。以下命令只读。

```sh
t=artifacts/ws63-audio/hi3372-live-map-window-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
k=artifacts/ws63-audio/hi3372-map-ingress-309-20261213
python3 -B "$k/audit-sealed.py" | cmp - "$k/after-seal.log"
```

`audit.py` 是生成 SHA256SUMS 之前执行的原版。封存后直接运行会在 map-replay
处遇到 checked_manifest 从 false 变为 true。上述封存后重放先校验原清单摘要和
所有原件，只允许 map-replay 和 revisions 中这一个字段变为 true。其余字节、
其余六份结果和各退出码全部保持，原窗口未改。

### MAP_INGRESS，309 候选，2026-12-13，未部署

**第一处可验证分歧。** 方格兼容入口在建立时有父图及交集依据。
`ws63_native_iob_config.c` 运行期逐事件取父图再计算子图，更新 config、
LM 和 SED。尚缺方格按同一规则跟随父图的证据。现有原厂 LLCP 入口
`evt_task_gle_acb_recv_llcp` 的旧 B0/B2 取证范围不含 0x0209。
旧轮次的 ignored=0 无法说明有无该类控制包。

**静态核对。** `hi3372-map-ingress-309-20261213/check-linked.py` 用已固定的
bmic 79ff4ed4… 和段映射逐字节比对指令。0x33c78 指向 65 项表，0x81b8
为 09 02 23 00 38 00。0x54280 起准备 35 B 对象，0x34b8e～0x34b98 显示
相应长度处理。将总长 35 和声明 32 作为独立观察值。0x54608 分支可见
0x0203，因此相关 03/0c 分开保留。均未证明现场发过这些操作码。
两版 T ELF 的原厂描述符表均 46×6 B，含 0x0013，无 0x0209，字节相同。
该证据不能说明入口一定看得到所有实际无线包。

**实现。** 仅在 QUERY_NATIVE_OPEN 和 QUERY_VENDOR_CONTEXT 同时启用时，
两个绑定槽各 64 B，不保留 PDU。按绑定代次累计，首次退休冻结，重绑失效。
记录保护与 EM 范围、0013/0209 和相关拒绝、异常长度、原生委派，超过
65535 次报告溢出。原生 void 调用没有成功返回值。无合成应答，未调整
信道图、密钥、缓存、时隙、credit 或 r1。新 ELF 从 0x34176c 进入
0x288040，正常包 0x2880be 经共享尾跳转至 0x285232，原生分派仍在
0x2881fa。仅任务退休报告 0x253152 打印两行。入口栈帧 96→112 B，
计数函数 32 B，退休报告 128 B。未测新固件栈水位，未证明无时序扰动。

**验证。** 首次沙箱内 1814 项全部因 LeakSanitizer 的 ptrace 环境报错，
保留 host-tests.log。原二进制不禁用检查，在沙箱外执行 host-full.log，
Clang ASan/UBSan 1814/1814。互通工具 374/374，含计数和错配拒绝。
SDK 构建及链接核对通过。没有新增实板和 IQ 轮次，未取得 0209 实收或
原厂执行证据。仍保持原故障及实装版本。

**候选及部署边界。** 同级 `build-fangge-media-309-map-ingress-20261213/`
保留 ELF、map、签名应用、FWPKG 和编译记录，摘要在 candidate.sha256。
ELF 2b010fdb…，签名 be028bba…，包 a1eb9769…。签名镜像 1651904 B，
比现有已核验区长 1216 B。后续若部署，必须先为 [0x230000,0x3c4000)
核对原像、末扇区、恢复范围和候选身份。当前整区回执止于 0x3c3000。
新填充预期摘要 cefbc82f… 仅为离线计算，无新板端回读。勿复用旧计划或
直接改写原 READBACK 白名单。下次只在独立冻结且具备新判别条件时执行。

```sh
a=artifacts/ws63-audio
k="$a/hi3372-map-ingress-309-20261213"
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
sha256sum --quiet -c "$k/source.sha256" "$k/candidate.sha256"
python3 -B "$k/check-linked.py" | cmp - "$k/check-linked.json"
python3 -B -m unittest discover -s tools/ws63_audio/hi3372_peer -p 'test_*.py'
```

在新输出目录复现构建时，沿用 host.sh 的 Clang/CMake 参数和 build.sh 的
完整选项，替换两个归档目录名，保留原始结果。SDK 构建不操作设备。

**额外扇区原像。** 候选提交 `d73e9ebb7`。在 LIVE_MAP 故障资源归还、端点
停放及占用检查之后，仅对 309 的 [0x3c3000,0x3c4000) 做 AP1 两次读回。
主核读前后均运行。未烧录、复位或发起新通信。
`sector/result.json` 记录两份都为
`6f4e03d6cf45882432d8a0611b8561dcb88ce8ba85d92c95b6ad18e22d994a23`，
与 12 月 5 日 r1/r2 及 11 月 25 日的 309 实装读回对应位置一致。
11 月 21 日的两份原厂备份整段 c44fbb03… 一致，其中该扇区 f47a8ec3…
与现场不同。恢复当前实装必须使用现场版本。前缀与新增扇区分时读取拼合的
c904d2f7… 仅用于后续复核。部署前仍须一次性读出并比较完整扩展范围，
不得把拼合摘要当作完整新读回或覆盖当前原像。

`hi3372-map-ingress-309-20261213/` 的 30 个核查输入及输出按 SHA256SUMS 封存，
清单摘要 1e027c8850680ad5ca1621b95df318e7becb6d1fe05d3ac112ab3c1bf5004df2。
排除可重建的 host 中间目录，签名、包和 ELF 等另由 candidate.sha256 指向。
`python3 -B "$k/verify-sector.py" | cmp - "$k/sector-audit.json"` 只做离线核查。

### MAP_INGRESS 首次部署前核对（2026-12-13）

方格 G 保持 HANDOFF，309 T 候选 `d73e9ebb7`。在 LIVE_MAP 归档和 T
停放记录复核后，新目录 `artifacts/ws63-audio/hi3372-map-ingress-window-20261213/`
的 `preimage309/` 保存了 [0x230000,0x3c4000) 一次 AP1 现场读回，
1654784 B，SHA-256 `c904d2f7a03d443c08cc84c4a9257db9efe1891f5f128abb48c38d9fe6f7333d`。
与前次 0x193000 字节及新增 4096 字节现场扇区逐字节一致。CODE_BEGIN 和
CODE_END 均为 running。此时未写入候选。

`plan.json` 摘要 `0f54e14317ae870e6bdc628a6dfef9ee143e1f0df9b18cc6ce72245dfa060a63`。
单轮、零重试，30 s 观察，源名义 3000 ms，实际时长独立核算。仅改变 T 的
换图入口观测，保持原鉴权、2 MHz GFSK、320 B/10 ms、相位及播放策略。
G 同一在线触发取两个 AP0 读数，未映射则缺证。先查覆盖及身份，再比较
0013、0209、拒绝和两次父子图。分开判断图变化前的首个带载异常、
反向 ICB 和故障资源。命令入口不可替代原厂执行结果。无本轮 IQ。
正式回调、内容、数字消费、双端正常清退的原门槛不变。

### MAP_INGRESS 实装与正式媒体，2026-12-13，1/1 FAIL

观察器 `1c6a860d7`，T `d73e9ebb7`，G 沿用 `dbdb78b60` 的 HANDOFF。
目录为 `artifacts/ws63-audio/hi3372-map-ingress-window-20261213/`。
冻结 200 项，frozen.sha256 摘要 4900e8da…，封存 249 项，SHA256SUMS
摘要 `d112aa11344479a42ad3e2c4d3fac1eb5e1fe533362a6bb1dacf807e6369857e`。
单轮零重试。T 通过 --peer-announcer 写入约定应用区。flash309/metadata.json
复位、下载均退出 0。readback309/ 一次性读回，签名 1651904 B、FF 2880 B 全等，
整区 `cefbc82f267917da2a8a66e2139aa3203c834c05cd4059f146f05d20f7f2e411`。
G 未重刷，运行前核过 36 项退场记录和两份代码见证。互通工具 377 项、耦合器
工具 16 项及无设备 OpenOCD 夹具通过。固件主机与构建结果见上节。

| 验收项 | 原始证据及结果 |
|---|---|
| 协商与安装 | 已鉴权父链，同一组 8、标签 0、G 成员 0x00a2、T 父/子代次 1/1、instant 48760。OPEN、UP、T READY、双路径、双向 START 有据。T 计划与留存 CRC 均 005b00。见 independent.json 和媒体检查。正常 RELEASE 缺失。 |
| 控制入口 | 证据不足。T UART 第 400–402 行，12 次入口中 9 次未满足保护条件，3 次满足。见一次 0013（ref 96），未观察到 0209 或相关拒绝，after_b2=0。原判 partial_coverage。不能断定未发、未执行，也不能对 9 次补认身份或时序。 |
| 图 | T 第 354–355 行，rev 1 effective 44320，old 与 new 相同，135 个事件零切换。G normal-restart.log 354–356 行，AP0 取数 66 ms，两次低 76 位父图 ffffffefffffffefff0f、子图 aaaa4a45555555455505，均与 T 对应字段一致。两次 event/TX/RX 分别 66/66/66 和 67/68/68。字段可绑定，原子事件判据仍失败。没有判别换图后模型的条件。 |
| G→T | G 源 1.358062 s，生成 135，SDK 接受 134，A4 传输返回成功 134。末槽 134 晚 7875 µs 未提交为本地时钟推断。T 原生 135 个描述符中 9 个状态正常且查询长度全零，126 个拒收。掩码签名/原始长度 8001/0 ×12、8010/324 ×109、8008/324 ×5。首个 324 在事件 10，原始状态 8090、长度半字 2890，早于 T 首次装载事件 13。24 组本地基值读数无差异。RX 队列 0，服务入口 0。 |
| T→G | T 首末生成跨度 0.968785 s，首次生成到观察停产 1.019675 s。98 份提交、装载、退休和回收，均 UNCONFIRMED。方格四个 ICB 边界快照 entries 全零。最后记录在 G 本地 8298187 µs。SDK 接受不能证明对端发射，亦无 G 原生 RX 已接收的证据。 |
| 正式交付与退场 | 观察 30.012904 s，不是源时长。两端正式有效回调、消费、补零均 0，无内容或时延通过结论。T RX 看门狗 -8，REARM_POOLS 资源归零、credit 2、parked。G 两路径故障取消，组移除，DOWN pending 1→0，credit 15→16。Event 9 总额 134、在线入账 133、冲突 1。故障清理有据，正常 STOP、RELEASE、额度平账仍失败。无 IQ、CRC 解码或唯一关联包。 |

**原厂指令与推导。** T 候选 linked.asm 0x3485ea–5f6 先与 0x3b7f 再清 bit6，
等效 0x3b3f。对应拒绝路径 0x3486be–6d2 记错并释放。0x34445c–46a 的
非零长度且 RX MIC 使能才减 4，在上述异常描述符上未执行。ACB 的
0x341a0c–1a、0x3418a0–aa、0x341cb4–ce 可关联 bit4 和 MIC 相关动作。
IOB 的 0x347d80 读取另一处状态，不能把 0x8010 直接判成 MIC 失败。
无换图也复现带载拒收，父子图切换不足以解释首错。保留原策略及故障门槛。

复核只读命令如下。封存后地图回放仅 checked_manifest 变为 true。

```sh
t=artifacts/ws63-audio/hi3372-map-ingress-window-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$t/audit.py"
```

### MEMBER_RX 反向原生接收判别，2026-12-13，实测前冻结

首缺证在 G 的 ICB 包装入口之前。sdu/pcm_sdu.c 在校验时间戳、PB、SDU 长度
和状态前先对来包分类，过短另有 malformed。MAP_INGRESS 的四个边界快照
entries 均 0，缺乏放宽 320 B 或改写应用载荷的依据。

沿用两端固件。新目录 `artifacts/ws63-audio/hi3372-member-rx-window-20261213/`，
计划 SHA-256 `9a60ff29b7d523ad1307f7b7c334c41b9b52e714bde244b86e25813adf1ed1e5`。
仅加一项同成员的非停核判别，零重试。计划时长、角色、触发、鉴权和无线参数
同 MAP_INGRESS。T 单独 AP1 整区与上次一致，无重新烧录。无 RF。
采集依赖 G 再次通过故障清退和代码见证检查，未据此宣称正常退场成功。

固定 bmic 79ff4ed4…，member-insns.py 由原始镜像段偏移逐指令比对，
结果在 member-insns.json。成员偏移按字节计。0x3d0ce / 0x3d14a–168 分流，
+154 为 bit0 计数，+158 为其余命中错误掩码的计数，+156 仅为后者中 bit5
子集。0x3d228、0x3d22c 调用边界上，+160 包括空帧。仅当 0xaeebe 返回
非零时在 0x3d242 累加 +152，0x3d24e 调 0x3f968，随后更新 +428 最近
非零长度。五个计数均 u16。+152 不重复计入 +160。+428 不能证明向上发送成功。
0x3f96c 检查全局 H 字节 0x10c01，0x3f986 取 +422 单字节，表 0x81f0
列出 0、1、2 三条路由。此处不推定本次路由和头长。统计可在 0x3bf10、
0x3c06e→0x3bec8 到达本地时钟阈值后重置，+148 是统计参考而非事件号。
取数前后确认所有者、统计参考和事件顺序，独立报告两次读数。若参考稳定且
+160 非零、+152 持续为零，证据只支持当时该统计窗内有合格描述符且没记录非零
长度。若记录过非零长度，则继续查路由和 ICB 之间的分派。不得用活动时刻的
一次取样推断整场收发或指定 SDU 身份。

### MEMBER_RX 实板结果，2026-12-13，独立判别 1/1，双向 PCM FAIL

观测提交 `1383cac24`，沿用方格 G 和耦合口 23121309 T 实装。T 的
`readback309/application.bin` 新鲜 AP1 整段等于 MAP_INGRESS 读回，摘要
cefbc82f…，未重新烧录。G 36 项及两份代码见证通过。冻结清单 200 项，
摘要 8415f481…，封存 232 项，SHA256SUMS 摘要
`e930696eba97aed72853f0be323ab6d1d1a1c011a6cc12cddf67a69b4bd43dae`。
互通工具 380 项和无设备 Tcl/OpenOCD 夹具通过。固件无变化，本轮未重编。
观察 30.012536 s，一次启动，零重试。两端观察器均退出 0，协议验收退出 1。

**同一成员的接收统计。** independent.json、live-map.json 关联同一已鉴权
父链，G 连接 1、组 8、标签 0、成员槽 0、句柄 0x00a2，T ACB 0、父/子代次
1/1，B2 instant 48840，PID 794847，T 计划和保留 SED CRC 均 00c04d。
双向路径、两次 START 方向结果有据。在线 CONFIGURED 后目标 850 ms，
主机标记比目标晚 8.364 ms，未做跨端对时。normal-restart.log 的 175–492 行
保留 AP0 路由、原始回显、二次采样和恢复，耗时 92 ms。成员 0x1a87c，
组 0x19ec4，前后身份及反向引用匹配。未停蓝牙核。audit.py 按冻结的
读取顺序，从第 176–323、324–471 行的两组各 37 个 DRW（每组 148 行）
重新取字节，与格式化输出相符。两次统计参考均 48854。计数口径是描述符。

| G 本地事件夹读 | +152 非零 | +154 bit0 | +156 bit5 子集 | +158 其他错误 | +160 过错误检查 | +428 最近非零长度 | +422 / H |
|---|---:|---:|---:|---:|---:|---:|---|
| 65→66 | 0 | 54 | 0 | 3 | 9 | 0 | 0 / 0 |
| 68→69 | 0 | 56 | 0 | 3 | 9 | 0 | 0 / 0 |

**判别结果。** AP0 字段及成员身份通过。两次读数都显示统计窗内通过错误
检查的 9 个描述符未记录过非零 ROM 返回长度。事件在推进，整事件原子
判据保持失败。不能推断读数之后的全部事件，也无法把某个计数对应到 T 的
某一帧。G 四个边界快照 entries 均 0，最后在本地 8308375 µs，故障停止后
应用无在途。当前证据将反向断点收窄到原厂长度分派之前，尚不支持改写 A4、
放宽 Host 长度或更换应用回调。H=0 是两次采样值，未确认空口头部责任。

**分开核对两个时间段。** 以下只按 T 的本地事件编号切分，原始 UART
第 189–210、225、338–341、387–391 行和 revisions.json 可复核。
T ingress 共 13 次，9 次未满足保护判据。4 次受保护的记录中有 B0、B2 和
两次 0013，后两次均无长度异常。最早 0013 的 reference 为 98，B0、B2 分别
为 149、151。after_b2=1。在受保护子集对账且 B2 仅接纳一次的条件下，可推导
有一次 0013 在 proposal 发布后进入。没有该次 0013 的逐包内容，不能认定
与特定 effective 的逐包对应。未观察到 0209，覆盖仍为 partial_coverage。

* 事件 0–51 的 52 个描述符含 8 个合格空帧、2 个 8001/0、38 个 8010/324、
  4 个 8008/324。首个 324 在 10，原始状态 8090、半字 2890，T 首装载在 13。
  首错早于换图。原生长度查询 8 次都为零，内容未入队。
* 事件 52–134，T 用 effective 52960 的父图投影到第二版子图
  `2a8a4200001000004005`。G 两次读到的低 76 位父图 `7f9ee70000100000c00f`
  匹配 rev 2，子图 `aaaa4a05005100004005` 匹配 rev 1。沿用首图交集的预测
  与 T 实际安装下的预测不同的 57 个事件均为 8001/0。预测相同的 26 个中
  1 个 8001/0、24 个 8010/324、1 个 8008/324。此为条件关联，不能当作
  实际信道捕获。禁止据此永久钉住子图或删去正常父图更新。

**媒体与退场。** G 源 1.359250 s，生成和提交 134，A4 传输返回成功 134。
T 生成 99，首末生成跨度 0.979089 s，首帧到观察停止 1.021289 s。
99 份全部装载、退休、归还，均 UNCONFIRMED。双端正式有效回调、数字消费、
补零均为 0。没有可用于内容正确率、重复率、单帧缺失归因或时延的成功样本。
G Event 9 原始完成额 134、入账 133、冲突 1。DOWN 后 pending 1→0、
credit 15→16，故障双路径取消，组 8 移除。T 因持续无有效 RX 触发看门狗 −8，后续记录
−9，TXPD、缓冲、队列及在途回零，credit 2，端点停放，未自动重连。
正常 STOP / RELEASE、复用和故障恢复均未通过。IQ、CRC 解码及唯一同包
关联均 0，不以密文、静态推断或空 ISO 成功替代。两板原接线不变。

归档在 `artifacts/ws63-audio/hi3372-member-rx-window-20261213/`。仅离线复核如下。

```sh
t=artifacts/ws63-audio/hi3372-member-rx-window-20261213
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$t/member-insns.py" | cmp - "$t/member-insns.json"
python3 -B "$t/audit.py"
```

复核的七份主结果均保留原退出码。封存后只允许地图回放对清单已核的标记发生
变化。原始数据、源槽、分代退场及 AP0 取证分列。下一步要在首版图仍有效时
核对同成员 G 的接收排程和 T 的实际带载发送边界。对 G→T 独立核对首个带载
构造和 T 侧错误门。路由 0、H=0、状态签名和传输受理均不足以推定具体物理原因。

### 2026-12-13 TX_PD 首次装载的判据

延续 MEMBER_RX 的首版图内缺口。原 309 MAP_INGRESS ELF 的
`evt_task_gle_iob_tx_prog_update_sed`（0x347da4）从 env+252 的发送链开始，
跳过 TXPD+10 bit7 已置位的节点，对选中项把 TXPD 池偏移加 28×索引写到
SED+22（0x347dee，EM 字节偏移）。链空和全 DONE 分支不同，不能仅凭读到
旧地址断定本次发射。程序先装载，原厂 START 返回后才核对选择，最后另取退休值。
这一步不从报文内容推断身份。

`--vendor-tx-pd` 仅叠加在受保护的 309 T `--vendor-rx-base` 上。在首四次
program 的已有所有者记录内保留标量。按同一父代、流、ticket、slot、事件与
TX_STARTUP/TX_ORIGIN 连接 TX_PD、TX_HEAD 和 TX_WORDS。observed=0 缺测，
2 表示读回验证失败，均不得用后续回调补齐。1 仍要核对原厂返回、事件、双读
头、描述符、地址、长度和状态。P₀、F、原厂 +4 和 +24 独立保留。只读自有
索引计算出的 TXPD，不跟随头指针，不抓密钥，不打印中断日志。首四帧之后不再
采集，退休后由任务输出。样本不足四组就标缺证。选中、退休、RF 和正式交付分列。

主机夹具用真实适配 C 和模拟 EM、构造器及返回。专测两槽、回绕、陈旧代次、
错误环境、越界 SED、事件变化、非匹配头和第五次不再记录。第一次复用夹具时
遗漏原对齐报告宏，原断言失败保留在
`artifacts/ws63-audio/hi3372-tx-pd-309-20261213/host-tests-first-fail.log`。
只为测试目标补回报告宏，未修改断言。Clang ASan/UBSan 1815/1815 及构建入口
15 项通过。SDK 和硬件另验。原版失败、原厂兼容范围和标准路线不变。

**冻结 TX_PD。** 固件源码 `b18ffba4e`，SDK 构建成功。见
`artifacts/ws63-audio/hi3372-tx-pd-309-20261213/` 的 source.sha256、
candidate.sha256、member-insns.py 和 check-linked.py。309 原厂 START 后接读回，
该读回函数入口 48 B，无打印。方格原厂签名 bmic 仍为 79ff4ed4…bad36，
重核组+38 到子 SED+26、组+36 到 +100、成员+48 的低九位到 +180。
不同芯片同偏移未必同义。+176 与 +182 保留为条件计数，不判 ACK。
计划 `hi3372-tx-pd-window-20261213/plan.json` 仅一次，G 不换固件，T 只更新
应用区并比对读回。原版图窗口按 CONFIGURED 后 400 ms 请求两次 AP0 读，
以实际事件和图复核。名义 3 秒源，30 秒观察，无重试，不做 RF。
正常清退和故障隔离分列。完成整区比对后才允许执行该窗口。

### 2026-12-13 TX_PD 首版图窗口，双向正式交付 FAIL

一次方格 Hi3372 G／23121309 T，不重试。沿用 16 kHz LE16 单声道，每 10 ms
320 B，GFSK 2 MHz，13+13 tick，缓存、r1、本地门槛、credit、安全与触发前
检查不变。309 原地址 P₀=B+2，F=D=B+4。仅在已拥有的槽上采集标量。
309 保留本轮镜像，方格保留 HANDOFF。两观察进程返回 0 仅说明取证完成。

**镜像和门控。** 源码 `b18ffba4e`，实板工具 `c647988ca`，事后离线核验
`87c451bd0`。以下文件位于 `artifacts/ws63-audio/` 下。

|对象|路径或 SHA-256|
|---|---|
|构建及静态核查|hi3372-tx-pd-309-20261213，build.sh、source.sha256、candidate.sha256、phase-insns.json、check-linked.json|
|309 ELF|build-fangge-media-309-tx-pd-20261213/ws63-audio.elf，46562e9f46736fc2b89ddde5fc0f58baeee7e38053cd4dae43fad2bb08052888|
|应用签名|ea0c0a841a2745cadb607dad72140542d6906db279396bfdc4823e695eacc939|
|FWPKG|7e800d98fa7f2b2ca38d161cbd60887e1853b16b74fc5a4ea40a17a4f2835d41|
|309 原应用区|cefbc82f267917da2a8a66e2139aa3203c834c05cd4059f146f05d20f7f2e411|
|309 烧后整区|afeef8b3400475e0e28b3bc5652db5ca2abd273594a5034bcc7c52f4dfe1712a|
|方格 ELF|hi3372-tx-handoff-20261213/sdk/application.elf，919e3b2fe57c033999386a9f6928389daf95c24b86730b032be85e53fc178095|
|方格签名应用|5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b|
|方格 bmic|79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36|
|窗口与完整性|hi3372-tx-pd-window-20261213，257 项 SHA256SUMS 自身哈希 9f32e7bfca1f25ff2c72daefe445a31cce9221c6bf46490d5296b59148988c72|

烧前核对 MEMBER_RX 退出、方格 36 项保留记录及两个代码见证。AP1 读回
`[0x230000,0x3c4000)` 共 1,654,784 B，原件匹配，烧后与签名 1,653,184 B
加 1,600 B FF 逐字节相同。见 preimage309/、flash309/、readback309/。
plan.json 和 frozen.sha256 分别固定一次窗口及其部署输入。事后仅两份工具源码
变化，冻结版本见 frozen-tools-at-commit.json，已从实板工具提交复核。此前每个
FAIL 保留。主机 1815 项、构建入口 15 项、最终互通工具 390 项各自通过。

**实板判定。** 同一已鉴权连接，方格组 8、标签 0、槽 0、成员 0xa2，
原生 UP、双路径 READY、双向 START 交互通过。309 父代 1、OPEN 代 1、句柄 1、
流代 1 各由本端记录关联。两个设备的本地编号没有直接等同。

* 观察 30 s，名义源 3 s。方格实际源 1.357281 s，首末生成间隔 1.332281 s，
  生成、受理及 A4 传输返回均 134。309 生成 98，首末跨度 0.969606 s，
  首帧至观察停止 1.016693 s。双端正式有效回调、消费和补零各为 0。
  无成功帧可验内容、重复、一次传输的丢失位置或校准时延。没有进入正常尾帧排空。
* 309 TX 提交、装载、退休、Host 收取各 98，均 UNCONFIRMED，credit 回到 2。
  运行中无有效 RX 1,000,793 µs，核心报 −8，退场原生 −9。服务最后报告
  native、关联、队列、在途、TXPD 和缓冲均回零，未启动重连。方格 Event 9
  原始完成 134、入账 133、冲突 1。DOWN 后 pending 1→0、credit 15→16，
  两路径故障取消、组 8 移除。故障清退有证据，正常 STOP、RELEASE、复用及
  恢复仍未通过。见 media-availability.json 和 309 UART 行 149–163、321、402、438–440。
* 未安排新 RF，IQ、CRC 解码包、唯一关联包均 0。此前 RETIRE 采集账号认证失败
  保留。线路保持 RX1 天线、RX2 耦合口。不从本轮判定真实发射、MIC、空口
  封装、方向或逐包 ACK。未启用额外 BODY、跳过前缀或改动调度。

**309 首四帧直接证据。** 见 observe/23121309.uart.bin 行 173–197 和
tx-selection.json。原厂 START 调用在新 ELF 0x2833e4，返回后的读回在
0x283408。0x34814a 将回调事件写至 env+148，0x3482bc 查 +10 bit7，
0x3482c6 写选中项到 SED+22。每条均在同一个 START 内读到相等的两次头，
实测 PD+4 等于 F，+24 低 11 位两次都是 324。320 是业务长度。
`TXPD+22` 为另一处原生期限低位，不是 SED 链头。

|事件|ticket|P₀ → F|本项 PD|SED+22|读取退休时 env+148|退休 +8 / +10|
|---|---|---|---|---|---|---|
|13|1|26350 → 26352|7984|7984|14|a6 / 88|
|14|2|27882 → 27884|8012|7984|15|98 / 88|
|15|3|26350 → 26352|7984|8012|16|81 / 88|
|16|4|27882 → 27884|8012|7984|17|85 / 88|

后 3 次头为上一项。前项退休比下一项装载晚 2531、1200、2565 µs，均为
309 本地计时。首四次证据完整，四次均选中本项的判据失败。原生选择遍历的是
整条链，旧头不排除硬件随后访问后继。0x3487b2 是共用退休返回点，原厂在
0x348774 读取本机期限并在随后比较，未到期且允许检查才在 0x34879a 调状态判断。
0x34880e 的 START 检查还受 env[361]/[362] 条件约束。现有读数无法还原每次
比较的原生 now。不能把旧头认作实际重发，也不能强制改头或提前归还资源。

**首个缺口与时序推断。** T 原始事件 0–9 均 8080/0，事件 10 先出现
8090、原始长度半字 2890（低层读长 324），早于首次 T 载荷事件 13。
134 个 RXPD 只有 10 个零长通过状态检查，124 个被拒，无数据入队。
按各自 event_track.legend 解码，首图事件 0–48 内 8010/324 ×36、
8008/324 ×1、8001/0 ×2。第二图从 49 开始，分别 45、3、37。
20 组 T 基值双读无差异。签名保留原义，未据此判定物理原因。

方格 normal-restart.log 行 176–559 的两组各 48 次 AP0 回读，前后所有者
一致。事件夹读 18→20、22→24，整事件原子绑定失败。字段层面两次父图和子图
均匹配 T 首图，同步字 0x564e07a2 与 T 和 PID 模型相符。成员 +48 及 SED+180
低九位 13，组 +36/+38 与 SED+100/+26 为 26。T +156 低九位 13、+100 为 26、
+26 为 0。跨芯片同偏移未证明同义。G +176=0、+182 从 9 到 13，后者也包含
软件清退。两次 H=0，clean=10、非空计数 0，ICB 四观察点入口 0。

方格 native-controller.bin 偏移 236 的 0x2811 正文 +10 为 40。按 bmic
0x52598–0x525b8、0x53436、0x3fe3c 的换算，周期为 80 tick。B2 instant
为 50680，成员+124 的 52200、52520 分别相差 19、23 个周期。+136 的
51412 与起点相差 9 个周期加 12 tick。按 0x3d1e4–0x3d228 和 0x3d49a，
在计数未重置、排程未跳锚、通过检查的 RX 时间属于本组的条件下，最后一次
clean 推算在事件 9。没有直接观察 G 首个 bit0 所在事件，不能据此宣称同包。
原始签名镜像区间核对见 phase-insns.json。

**离线复核。** 保留原工具退出码，新增开关不改变默认回放。下列命令不操作设备。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
k=artifacts/ws63-audio/hi3372-tx-pd-309-20261213
t=artifacts/ws63-audio/hi3372-tx-pd-window-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$k/check-linked.py" | cmp - "$k/check-linked.json"
python3 -B "$k/member-insns.py" | cmp - "$k/phase-insns.json"
python3 -B "$t/audit.py"
python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py "$t" --explain-tx-selection
```

最后一条预期退出 1。下一判别优先核对首个带载时 G 构造、原生时序与 T 实际
接收状态门。反向需分辨旧头、链上后继和发射启动，不能靠再次读相同头证明。

### 2026-12-13 HANDOFF/TX_PD 两个实际 ELF 的单播分支复核

复用 d98c88724 归档的 TX_PD。工具见 hi3372_peer/README.md 中
audit_iob_install.py 的 --handoff-elf 用法。输出与
`artifacts/ws63-audio/hi3372-iob-binding-contract-20261213/paired.json` 比对。
同目录 sources.sha256 记录实际版本，mcpu.asm 为 HANDOFF ELF 使用 BiSheng
llvm-objdump -d 和 paired.json 中 objdump_mattr 的输出。目录 SHA256SUMS 的
SHA-256 为 f34ed299fe2f6e3135ca85f1829b29f35baa975236274644729534b997211364。

* 静态，G dbdb78b60、ELF 919e3b2f…、libbth_gle.a b770a1dc…。
  0x7005d290 调 0x7005d362 置 a0=0，0x7005d294 调原厂成员创建。0x701369b6
  保存类型，0x70136a18 写请求偏移 3。0x70136a5a 进入 SAPI，其回调为
  0x7012c254。0x7012c270 读偏移 3，0x7012c274 类型非 1 时直达 0x7012c300，
  经 0x7012c1aa 和 0x7012c224 创建成员。故本次类型 0 不执行 0x7012c2e8
  的 gle_aa_iso_enable_encryption 调用。仍有下述 Controller 安装，不能据此判明文，
  也不能把类型 1 的分支强行接入单播。
* 静态，签名 bmic 79ff4ed4… 的 0x54b9e 至 0x54cd4。0x54c36 处理排程基准，
  0x54c42 或 0x54c4e 的正常分支都进入 0x54c68，依次调用 0x54ac4 和 0x3ebc4。
  前者的父字段到子 setter 路径复用此前的 272 B ROM 指令核验，后者复制父 CRC。
  0x54c88 条件调用 0x3c738 更新信道图。0x54c8e 调 0x3ea48，返回零后才到
  0x54cae 并在 0x54cce 产生本函数的成功返回。早退及排程失败返 6。
* 静态，T b18ffba4e、ELF 46562e9f…。0x2902a2 的安装代码在 0x29041c
  至 0x29042a 逐字节按子同步字调整，再于 0x29043c 调原厂安装。与上文
  T/XS 10002 V2.2.0 §9.3.1.3 的帧型 1/2 输入一致。两边的软件准备存在差异。
  仍缺该成员执行路径、后续改写和硬件最终使用值，不能定性为 MIC 失败。
* 已有实板记录。TX_PD 的 309 原 UART 中 QUERY_VENDOR_CHILD、CRC、PLAN、
  RADIO_CRC 对应同一父代次和成员。首事件前后与末次均 0x00e226，275 次检查
  diff=0。B0 低 24 位 0x3d9944 另列。见 tx-pd-crc.log，空口生效种子未证。
* 主机复核 5 项及完整互通工具 392 项通过。此步无新硬件轮次、无新增 RF 包，
  不读取运行时保护材料。原 FAIL、双端零回调、异常清退及未确认的发射结果均保留。

### 2026-12-13 TX_WIRE 修正窗口，双向正式 PCM FAIL

封存路径、镜像、ADC 及控制头判据见 coupler-rf-evidence.md 的同日实测小节。
原始 `hi3372-tx-wire-gated-window-20261213/` 的 audit.log 核对了方格
normal-restart.log 176–559 行的 AP0 字回显、B2、四笔 TXPD、309 UART
以及各自的退出码。只计一轮，30 s 观察，源标称 3 s，两端均提前停止。

| 项目 | 方格 G | WS63 309 T |
|---|---|---|
| 生成及接受 | 133 / 133 | 98 / 98 |
| 实际本地时间 | 源开启至结束 1.347344 s，首末生成 1.321625 s | 首末生成 0.969025 s，首次至观察到停止 1.015429 s |
| 正式接收、数字消费、补零 | 0 / 0 / 0 | 0 / 0 / 0 |
| 完成及故障退出 | 原始 133，应用 132，冲突 1，DOWN 后 pending 0、credit 16 | 98 项均回收，UNCONFIRMED 98，free 2 |
| 正常 STOP / RELEASE | 未通过 | pcm_endpoint −8，故障停车 |

双端实际启动，真实回调未收到可校验数据，内容正确性及播放时延均无样本。
故障取消后已清空成员列表，不能替代正常释放。方格 G 的 H 两次为 0，
有效计数 6、长度与非空均为 0。末次合格条件推算为事件 10 加 12 tick。
T 的 135 个描述符有 6 个零长通过状态门，129 个异常，入队 0。事件 11
首次 0x8090、长度 324。T 在事件 14 才首次装载本地 PCM。

首次四笔 T 装载的长度读回 324，入链地址和对齐匹配。事件 14、17 的头指向
本笔，15、16 指向前笔。前两笔分别在下笔装载后 2478、3925 µs 归还。
退休事件 15、16、16、18，r8 低 7 位依次 56、48、48、38，4/4 匹配
退休事件的预测物理索引，按装载事件仅 1/4。仍不能给该字段命名或断言发射。
上一次 TX_PD 中的 4/4 同样只作条件比较。

T 从事件 44 安装父 revision 2 对应的交集图。按 hold_and 条件回放，
40 次预测异频全部为 0x8001，95 次预测同频仍有 16 次该签名、69 次
0x8010、4 次 0x8008 和 6 个合格零长。空口关联提供了其中 6 个异频点和
2 个同频带载拒收点的独立证据。尚不能把状态位命名为 MIC、CRC 或超时，
也不能仅修正信道图就宣布正式交付恢复。未执行标准路线或 B4 回归。

### 2026-12-13 B2 子图来源对照，未上板

以 f821c281d 封存的唯一采集为依据。事件 44 以后 6 个方格有效数据包均符合
建链图，均比 309 当时根据父图计算的频点低 2 MHz。这里验证的假设只涉及
原厂 GFSK 2 MHz 单成员子图的归属。低 2 MHz 是这几个事件的观察值，
代码不加频率偏置。事件 11 的异常与图切换分开追踪。

* 旧策略 1 在每个子事件对当次父图求中心交集。候选 2 只适用于
  `--vendor-tx-pd --vendor-b2-map` 受保护 309 T。B2 的 80 位 RF 图在
  `vendor_radio_measure` 转为 SED 后须与首事件完整租约逐字节相同。
  每次事件仍选择当次父图、检查保护、预留区间、转换可用性和首事件边界。
  父 revision、instant、开窗与时间见证继续前进。仅子 SED 和 LM+76 的
  交集输入使用本次 B2 绑定的首图，并保留原厂调用前后读回。
* 受保护入口另锁存 0209、B4、替换 B0 或 B2。原生处理方向不变，下一次
  安装前拒绝沿用旧图。过代、失去保护、身份变化、无效图或计数溢出同样
  不允许继续。重建后只能使用新租约。未实现运行中组图更新，也不改变
  标准 0022、父 ACB 分类、PHY、时隙、缓存、交付门槛或 credit。
* 主机复现目录 `artifacts/ws63-audio/hi3372-b2-map-candidate-20261213/`。
  从仓库根用 bash 执行该目录的 host.sh。Clang ASan/UBSan 两策略并列回归
  1817/1817 通过，见 sanitized-variants.log。构建参数测试 15 项通过，见
  profile.log。LLCP 实际 C 使用控制器夹具，安装实际 C 的独立用例对事件
  守卫注入允许与拒绝，均无 RF。最初 GCC 16 的内建 remainder 名称冲突、
  沙箱内 LeakSanitizer 错误、模拟守卫过早拒绝和第 8 代复用旧同步事件的
  失败分别保留在 first-build.log、host-tests.log 和 guard-tests.log。
  修正测试输入后保持原拒绝逻辑。该窗口没有再次采集，未烧写此候选。

**构建与复核**　4ab3f60cf 的 SDK 输出在
`artifacts/ws63-audio/build-fangge-media-309-b2-map-20261213/`。ELF SHA-256
`33deddea8943eff23fff886cdb7c2b6f9caba14965fa5db083353b933d8461d5`，
签名应用 `8c1895113fe1d26136a4cd3674705f8c3bbc24e9403a34eb4cc33bb80760edfe`，
FWPKG `25caa54123f143f7d452f01226cd2199bc0d9871fdea489e3bc792f7b29b5c68`。
签名区 1653888 B，包内唯一匹配偏移 31940。没有本候选的板端回读。
旧、新构建清单中 1347、1349 项已按字节数和 SHA 复核。PCM、IOB、查询、
服务信道与原厂选项仅新增 vendor_b2_map_version=1。ELF 在 0x283068 调用
事件检查，另见 0x282f30 加密状态、0x283032 父图、0x2830b4 首事件、
0x2834d4 原厂入口。地址顺序不能替代控制流。编译器栈报告中事件入口
224 B，新增检查 32 B，未据这两项推导完整峰值或实际 IRQ 墙钟。

离线复核使用上述候选目录中的 build.sh 参数，重新构建须改用新的产物名。
以下操作只读。原始采集的故障退出码、FT1 结果与独立复算逐字节保留。

```sh
k=artifacts/ws63-audio/hi3372-b2-map-candidate-20261213
sha256sum -c "$k/sdk.sha256"
python3 "$k/verify-candidate.py"
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B -m unittest discover -s tools/ws63_audio/hi3372_peer
python3 -B -m unittest test_channel_map_evidence test_channel_map_matrix test_initial_map_abi test_open_map_abi test_parent_map_rx_evidence test_device_server_evidence test_coupler_ft1
```

互通工具 396 项、独立相关工具 78 项通过。首次工具列表包含不存在的
test_native_map，记录在 other-tests.log，修正为仓库实际用例见 analysis-tests.log。
候选回放需要显式版本、policy=2、同代次同成员的 VENDOR_B2_FENCE，
checks 等于事件数，updates 和 overflow 为零。新图生效时间、前后完整父图、
最少两个可用中心、真实选图与读回、跨界及过代检查均保留。仅受保护入口能
锁存更新，前期未受保护的 LLCP 仍计数，不对其断言全程未出现 0209。
旧试验不能通过重新贴标签纳入新候选。新固件部署、RF 与 PCM 回归均未执行。

**同一 TX_WIRE 的带边复核**　见 coupler-rf-evidence.md 的带边小节。
主扫描 8 个有效 G 记录中有 2 个同频、6 个预测异频。补充的 8 个有效 G
记录各有 4 个。合计 6 个同频对应 309 的 0x8010/324，10 个预测异频对应
0x8001/0。其余事件没有据此补判。两者均在原生描述符拒绝路径中，未进
Host；0x8010 的硬件原因仍未证实。事件 9 两个空帧头与事件 59 同事件
双向带载头均有条件解。未识别 G 实际 RX 开窗或首四个 TXPD 的唯一发送。
首事件、空帧进入与业务帧可用性继续分别判定。

### 2026-12-13 单次测量封存

原始失败窗口 c7cd4295c 的 140 项与修正窗口 e4fe5261c 的 288 项均核验。
两窗口分别采集 0 次与 1 次。f821c281d 的主结果、0f4007604 的数字带边
复核与 c1c9a227f 的宽带包络使用同一份联合 IQ。第一轮 Tcl 启动拒绝、
修正轮媒体 FAIL 和恢复结果全部保留。事件 15～17 的明显功率出现在
条件组起点约 5.2 ms 后，不能记成前四笔 TXPD 的发送。事件 59 没有
同事件的 G 接收使能记录。复算和限制见 coupler-rf-evidence.md。

离线汇总在下列目录的 receipt.json，含两个原始清单的摘要、源实际时长、
阶段判据、资源账、未解项及未烧录候选。另有 68 项复核清单，SHA-256
为 af4f36df037be70eff2b722a28eed716166e9d5ec89ea1779a7bcd523c9a9b20。
保留 CMake 配置与测试日志，清理本次临时主机编译目录。host-invoked.txt
记录原命令，host.sh 复建改用全新目录；build.sh 复建仍须换新名称。
原始 replay.sh 绑定旧工具，使用 replay-pinned.sh 取 f821c281d 的版本。
早期回放缺绝对路径校验所需的原文件，保留 replay-pinned.log，核对原文件
与固定版本相同后重放结果见 replay-with-root.log。

```sh
set -euo pipefail
k=artifacts/ws63-audio/hi3372-b2-map-candidate-20261213
(cd "$k" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$k/check-batch.py" | cmp - "$k/receipt.json"
bash "$k/envelope/review.sh"
```

### 2026-12-13 方格子 SED 的收发 MIC 使能

基线 be7e4a6f9。复用 c647988ca 的 TX_PD 和 e4fe5261c 的 TX_WIRE，
原始空口、双端零回调、故障退场与判据不变。这次单独核对控制字，不增加
两板媒体、烧录或 E310 轮次。证据目录在 artifacts/ws63-audio/ 下。

**实板读码。** hi3372-ctrl-words-20261213/plan.txt 和 frozen.sha256
固定范围。HANDOFF 签名 5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b。
before 与上次故障退场的 36 份记录相同，核对两个代码见证。309 保持停车。
只对无连接的方格独立复位一次，AP2 暂停蓝牙核读取 398 B 已知 ROM 代码，
最后一段读完累计 817 ms。session.log 的 cleanup=running、MCPU allrunning
和 after/ 的两个代码见证通过，扫描结束为 no_match，连接代次 0，未创建新组。
只读指代码取证，不表示观察全程无复位或暂停。脚本 run.sh 是一次性实板记录，
离线复核勿重放。

**静态核对。** bmic SHA-256 79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36。
ROM 0x970d2、0x97222、0x97250 通过 0x3270 → 0x5111a 访问表 0x8a60，
行长 24 B，偏移 12/16/20 分别为使能、TX、RX。0x97002 和 0x96f52
均保留子 SED+4 的 0xf0ff，设置位 8～11。0x97058/0x96fa8 和
0x97070/0x96fc0 分别读取 +5 的位 3、2，对应半字的 TX 位 11、RX 位 10。
这两个实现的取位相同，不能据此判定选择了哪个算法。签名镜像 0x3c454～0x3c490
在非零节点长度且 TX MIC 开启时加 4，低 13 位写 TXPD+24。能解释 320 与
324 的长度关系，不证明每帧走过此分支，不能推出接收侧校验通过。

**已有实板样本复核。** 两轮 observed-3372/normal-restart.log 行 278、282
和 470、474。固定版 live_map.tcl 的 slot 2 基址 0x59813940，读取 +6 同步
字时，AP0 分两笔返回 +4/+8 对齐字。每次以两端成员和组指针、槽、事件起止、
参考、排程和同步字复核顺序。只取 +10 的低半字，未读取完整 24 位 CRC。

| 目录 | G 本地事件读数范围 | +4 | 同步字 | +10 低 16 位 | 309 安装 CRC |
| --- | --- | --- | --- | --- | --- |
| hi3372-tx-pd-window-20261213 | 18～20、22～24 | 0x2f42 | 0x564e07a2 | 0xe226 | 0x00e226 |
| hi3372-tx-wire-gated-window-20261213 | 20～21、24～25 | 0x2f42 | 0x60b25afa | 0x41e4 | 0x0041e4 |

**结论边界。** 四次样本中收发 MIC 使能均置位，H 为 0。309 两轮的子保护
安装掩码均为 0x0f00，退休记录各保留一次 live_failures。该读数排除了四个
采样点的 MIC 使能关闭解释。样本均跨事件，原始 join 失败保留，不能外推到
条件事件 59、实际 G 接收窗口或密文校验，也不能仅由此命名 309 的 0x8010。
不读取会话材料，不修改保护方式、接收准入、计数或 PCM。

~~~sh
p=tools/ws63_audio/hi3372_peer
k=artifacts/ws63-audio/hi3372-ctrl-words-20261213
(cd "$k" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/iob_control_evidence.py" | cmp - "$k/control.json"
PYTHONPATH=tools/ws63_audio:$p python3 -B -m unittest discover -s "$p" -p 'test_*.py'
~~~

本次 401 项工具测试通过，未重构 SDK，未新增媒体或 RF 验收。

### 2026-12-13 B2_MAP 单次双端判别窗口，实测前冻结

前项 f4a1e9458 封存了 ROM 观测。hi3372-ctrl-words-20261213/SHA256SUMS
含 182 项，SHA-256 为 0429958b01449b797fac22056edfb257801d32b4a61f6c7b293e9a6582e16f76。
最近方格组记录为空，连接阶段 3（no_match）。区分上次故障退场组阶段 8、
本次隔离复位后的空组及新建链，不把隔离复位当作正常 RELEASE。

实验只改变 309 的原厂兼容子图来源。采用 4ab3f60cf，固件身份见
hi3372-b2-map-candidate-20261213/sdk.sha256，复建命令见该目录 build.sh，
只在新的输出名下复建。逐项按该提交核对 sources.sha256，包括后来维护过的
README 和本文。应用代码、原厂库及产物另作现状核对。309 应用范围
[0x230000, 0x3c4000)，前镜像为 TX_WIRE 同轮回读，SHA-256
afeef8b3400475e0e28b3bc5652db5ca2abd273594a5034bcc7c52f4dfe1712a。
候选 1653888 B 加 896 B 末尾擦除态，全区期望
789c375ef0262738c56f038d6ee882f686846a89461e3973e75394e714b16341。
新读回必须逐字节相同。方格沿用 HANDOFF，先核查隔离前故障退场、隔离后
和当前 36 个记录及两个镜像见证，再允许正常启动。

计划 hi3372-b2-map-window-20261213/plan.json 的 SHA-256 为
f6a34e4df8ff31461d1ec67127093d76ea2def6779dbde1a59340a986e11d6f9。
方格 G、23121309 T 各一次同步运行。30 秒为观察窗口，双向源各名义
3 秒。无自动重试或补采，不使用 E310。保持 320 B／10 ms、加密、时隙、
缓存、r1、2 ms 和 credit。上轮 IQ 与原始 FAIL 不变。只将 AP0 观察触发
改到配置后 850 ms，在两次原有所有者复核内各加八次只读，缩小控制位及
排程读数的事件范围。观察时刻不控制发送，缺观测不判通过。

分开核对 T 的受保护 B2 组和成员、更新屏障、每次安装读回、父图变化和
首图是否仍在用。只有当前父图推导出不同子图时才能区分两种策略。G 的
双次父子图、同步字、成员 RX 计数、长度及时间字段作独立观测。按修订分开
报告首次拒收、不同状态及实际有效回调。无物理同包证明时不归因 RF 或 MIC。
保留正常 STOP / RELEASE 与故障取消区别、双端 credit 和退场检查。
原厂空 ISO 已通过，B4 与标准 0x0022 仍独立验收。

**部署与首次核验失败。** 2842402fd 的计划预检通过，使用窗口目录
hi3372-b2-map-window-20261213。方格旧组清退、隔离前后记录、现场空组及
两镜像身份符合预期。309 preimage309 与原安装逐字节一致，仅烧写一次。
flash309/metadata.json 记录 serial=23121309，flash_exit=reset_exit=0。
install-309.exit 原值为 1。readback309/result.json 已记整区相同，随后
observe_309._verify_ap1_log 的旧固定列表漏收 B2_MAP_AP1，原错误完整保存在
readback309.log。此时还没有启动媒体实验。

保留原回执、原计划和原部署清单。ap1-review/original.sha256 先封存原件。
修正记录筛选后读取同一份命令及日志，要求命令及输出均只有本窗口计划
SHA 和本次读取标记，日志摘要、绝对路径、范围、板号和顺序仍需吻合。
openocd.log 第 72/75/78 行依次为开始运行、匹配标记、结束运行。
复核整区 1654784 B 逐字节一致，SHA-256 符合冻结预期，无二次烧写或读取。
原错误仍为 FAIL，独立布置复核通过。404 项互通工具、70 项相关测试和
Tcl 夹具通过。该修正仅覆盖观测工具，无 SDK 或设备端变化。

### 2026-12-13 B2_MAP 单次实板结果，首图带载仍失败

以 2842402fd 冻结计划，089910a39 仅修复读回收据识别。使用原来的整区读回，
补录核验后启动一次，零重试。下列路径在 artifacts/ws63-audio 下。

|对象|源码与实装证据|
|---|---|
|309 T|4ab3f60cf，hi3372-b2-map-candidate-20261213/sdk.sha256 中 ELF 33deddea…、签名 8c189511…、FWPKG 25caa541…，整区 789c375e…，范围和完整摘要见上。|
|方格 G|沿用 dbdb78b60 HANDOFF，ELF 919e3b2f…、签名 5e19da96…、bmic 79ff4ed4…，没有改写方格。|
|静态复核|hi3372-b2-map-install-20261213/linked-install.json，两版 309 安装函数各 178 条指令，偏移 52 的所有者地址随链接移动 8 B，ROM 调用相同。不能由此判断密码运算结果。|
|原始记录|hi3372-b2-map-window-20261213 下的 observe/23121309.uart.bin、observed-3372/normal-restart.log 及两份 result.json。plan.json、frozen.sha256、flash309 和 readback309 保留部署与核验记录。|

**实板观测。** 同一条已鉴权父连接，方格连接 1、组 8、标签 0、成员槽 0、
句柄 0x00a2，309 父代次 1、子代次 1、本地句柄 1。按 B2、PID bec8f5、
instant 48840 和双方实际配置关联，不能按本地句柄相等关联。正常 OPEN 和
START 走到双方源活动。GFSK 2 MHz，两个方向各 13 tick，320 B／10 ms，
60 ms 缓存，原 r1、2 ms、加密和 credit 不变。

* 309 的 B2 边界检查 135 次，更新 0，溢出 0。仅一次父图生效于 44640，
  后续无换图。两次方格读数的父图 fdffffefffff1feeff0f、子图
  a8aa4a45555515445505 与 309 相同。两种策略对 135 个事件均给出相同预测，
  本轮没有区分换图策略的条件。不能用本次失败否定或确认更新后的选图策略。
* 方格长读跨 65～67、70～71，live-map 仍 FAIL。短读事件分别为
  67/67/67、71/71/72。两次控制字 0x2f42，H=0，同步字 1194264138，
  CRC 只确认低 16 位 0x6efb 一致。两次短读的非空计数 0、合格计数 9、
  最近长度 0、+136 为 49572。第二次排程读跨事件，不作同事件证明。
* 309 逐事件 RXPD 共 135 个。合格 9 个均为空，另有掩码签名及原始长度
  0x8001/0 共 14 个，0x8010/324 共 96 个，0x8008/324 共 16 个。
  事件 9 仍为空且合格，10 的原始状态 0x8090、长度 324，已被原生门拒绝。
  309 首次本地带载装载在 13，前四次 TXPD 长度 324，返回时链头依次为
  当笔、上一笔、上一笔、当笔。中间两笔的前项分别晚 2484 和 3982 µs
  归还。链头读数不能判定实际发射。无有效 SDU 入队，无从归因为 Host 迟到。

|端|产生和本地受理|首末生成跨度|源起点到观测停止|正式有效接收／数字消费／补零|
|---|---:|---:|---:|---:|
|方格 G|134，134 笔到 A4 发送接口|1.332343 s|1.356750 s|0／0／0|
|309 T|98，98 笔装载|0.968951 s|1.019679 s|0／0／0|

名义源各 3 s，观察窗 30 s。没有逐帧有效样本可判内容或时延。媒体 **FAIL**。
309 首个媒体故障 -8，随后父链丢失，98 笔归还并取完，全部 UNCONFIRMED，
credit 恢复 2，队列、TXPD、池占用归零。方格原始完成 134，活动期应用 133，
冲突 1。DOWN 顺序 257，尾项处理 258→259，pending 1→0、credit 15→16。
组表空，两条路径故障取消。故障退场可复核，活动期对账和正常 STOP／RELEASE
仍 FAIL。不能用本次最终余额覆盖冲突。本轮未使用 E310，新增 IQ、CRC 解包和
唯一同包关联均为 0。既有一次实采和之前失败均保留。

**离线复核。** 安装目录 9 项 SHA256SUMS 摘要
67809366887f141b73753eac859ccbce11d2f4c9ced8e6fd2e165328d7f8e7de，
窗口目录 261 项 SHA256SUMS 摘要
482895c99a31b82532a652130a2646a4a0d1c209c99130eb5e100656945afe1b。
以下在仓库根执行，只读归档。回放按原有退出码和输出复核，封存后仅
checked_manifest 由 false 变为 true，未将失败结果改为通过。

~~~sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
w=$a/hi3372-b2-map-window-20261213
(cd "$a/hi3372-b2-map-install-20261213" && sha256sum --quiet -c SHA256SUMS)
(cd "$w" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$w/replay-terminal.py"
python3 -B "$w/compare-raw.py" hi3372-tx-wire-gated-window-20261213 hi3372-b2-map-window-20261213 | cmp - "$w/comparison.json"
~~~

### 2026-12-13 三轮空帧转带载边界复核

输入为 TX_PD、修正的 TX_WIRE、B2_MAP 三次不同的建链。本次离线读取，
没有启动新窗口。原始 OPEN 绑定、成员所有者、原 AP0 字和 UART 必须同时吻合。
下表按各自 B2 instant 对齐名义事件，不相减两端本地时钟。

|窗口|G 合格计数，+136 推算位置|T 最后合格空帧|T 首个 324 B 错误|T 首次装载，前 16 个状态中 bit6 首次置位|
|---|---|---:|---:|---|
|TX_PD|10，事件 9 加 12 tick|9|10|13，13|
|TX_WIRE|6，事件 10 加 12 tick|10|11|14，14|
|B2_MAP|9，事件 9 加 12 tick|9|10|13，13|

**实读与推断的边界。** 签名 bmic 0x3d1ec～0x3d202 从接收描述符取时间写
成员 +136，随后 0x3d228 更新 +160。+124 的推进见 0x3d49a；以原签名镜像
重新校核了 phase-insns.json 的指令范围。用 30 位回绕差除以实装的 80 tick，
两次长读的排程均落在各自夹读范围。只有 B2_MAP 第一次短读具有单计数排程
证据。若无跳锚及统计重置，方格最后合格位置均与 309 最后合格空帧的序号
相合。首个 324 B 错误均为 0x8090，早于本地首笔带载三个事件。bit6 首次
出现与本地首笔装载同号，不能命名为 ACK 或发射完成。没有新增同包证据。

三轮均为 G 方向先见带载，不能区分反向独立失败与依赖先发方向的行为。
下一项可区分的控制是让 G 的本地发生器晚于已就绪的接收端启动，保持正常
START 和 T 源不变，在 G 尚未提交业务期间核对 T 已装载及 G 的非空计数。
须先确认真实顺序。若未出现该区间则不能据此归因。不得修改协议计时、
方向鉴权、帧计数、缓存或回收规则。

复核命令为 `python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --start-edges`。
输出见 artifacts/ws63-audio/hi3372-media-edges-20261213/edges.json，
SHA-256 6c8f71f9dd22d1d56f5862baac21137851f9d83e0aa66ad40197c42c40f63ead。
默认输出与原两轮归档逐字节一致，407 项互通工具、70 项相关测试和 Tcl 夹具通过。
未重新构建 SDK，没有新增硬件或 RF 轮次。

### 2026-12-13 RX_LEAD 候选，主机与 SDK

三次实板均缺 309 独立带载在先的区间。单独改变方格应用发生器开始顺序。
双方路径和两次 START 仍按原 G/T 流程，方格先服务接收与消费 400 ms。
这段时间无应用补发、无空载模拟和额外信令。通过原成员复核后，保持名义
300 × 320 B／10 ms 和原绝对播放时序。该候选也带上此前已通过主机及构建
验证的断链多笔归还检查；它只在 DOWN 后判定故障资源，不改变活跃期发射。

证据在 artifacts/ws63-audio/hi3372-rx-lead-20261213 下。基于 d58e37773，
build.sh、build-inputs.sha256、candidate.sha256 和 sdk/manifest.json 标识构建。
ELF bfbc3440974dfb0fa4c2f44136093b946a7a29b85a941a090b254da17792d46e，
签名应用 a02604b4a903f2b878c58e72eba33d0faf2550dc2505fd13b74f1bdaa8b5898f，
1202928 B。实际链接 hi3372_local_duplex 0x7005f068，0x7005f1b4 启动 sink，
0x7005f302 在先收期间调用消费，0x7005f46a 产生，0x7005f4f2 正常提交。

原 AS 路径和模拟 DLI、时钟的 5 项新增夹具通过。正例首笔发送前 40 次回调、
有效 40、消费 34，完整运行 300 帧。另含反向请求缺失、应答失败、提交失败和
先收期间断链。旧控制夹具 102 份二进制记录逐字节一致。78 项路径检查、
407 项互通工具测试通过，缺少 --native-media 时构建拒绝。不涉及新板测、
仪器或实际空口。复现见 hi3372_peer/README.md。

**安装范围及恢复包（仅离线）。** b4f622811 为候选来源。沿用方格 ACPU
[0x2d000, 0x153000) 的 294 个 4096 B 扇区。仅认可 HANDOFF 实读的完整前像
32c4022bd326bf5123e4a9969841095a6e80d31c2e9927d82d783945be55d973。
末尾 1296 B 沿用前像。写后全区应为
05057dffc7ae890963e3adc2421ab8784caddf932b26981994065ca38713fe2a。
hi3372-rx-lead-20261213/pack-prepare.sh 对照原始 ACPU 备份、上轮整区读回、
签名应用和本机 SDK，核对每个扇区、两个包内的地址和全部字节。
verified-pack/manifest.json 固定安装包 65891b8a… 与恢复包 57e2ee25…。
在新目录按上述脚本准备，复核用 `sha256sum -c artifacts/ws63-audio/hi3372-rx-lead-20261213/pack-files.sha256`。
31 项下载工具测试与全套 408 项互通工具测试通过。任何实装前仍须现场比对完整
前像，实装后须整区回读。不改 BT、引导器、校准、NV 或 FOTA 区。

### RX_LEAD 观测冻结，实装前

仅在 `artifacts/ws63-audio/hi3372-rx-lead-window-20261213/plan.json`
（SHA-256 `27dd76c186380468fa3f25abbd5135ec3bbc1c74a365b1ea4589c898e0a256b6`）
执行一轮方格 G、23121309 T，30 秒观察、零重试、无 IQ。保留以前全部 FAIL。
G 用 b4f622811 的候选和 232e90d8c 的包约束。T 复用 4ab3f60cf 的
B2_MAP 安装，须再读完整应用区。两端安全、时隙、r1、缓存、credit 和判据保持。
先验证上次断链后 36 条原始记录、两个代码标识及归还结果。方格安装后用新
ELF 对应的 38 条记录。RX_LEAD 为 64 B 本地门控回执，另读 12 B 断链后归还计数。
双方真实 START 后方格先接收 400000 µs，按原轴消费，开门偏差须小于 10000 µs，
两方向仍各计划 300 帧。T 配置就绪后 400 ms 请求一次配对 AP0 观测，
与 G 开门使用不同的基准，不能凭这两个数声称采到了同一时刻。
分别核对 T 初次带载、G 计数和组内身份、正式接收、内容、消费与退场。
即使断链后的归还数量闭合，也保留原来的活动期冲突和 STOP 失败。

复核命令见 `hi3372-b2-map-install-20261213/test.sh`，从仓库根执行。
`hi3372-rx-lead-20261213/paired-first.log` 保留旧计数测试把 38 项当 17 项的
失败，修正布局期望后 `observer-tests.log` 记录 411 项互通、70 项配套测试及
Tcl 回放通过。原 B2_MAP 离线判定与三轮起始事件报告逐字节不变。
以上均为离线证据，尚不证明本轮实板接收。

### RX_LEAD 单轮实板与退场复核，2026-12-13

**整体 FAIL。** 按 56729feab 冻结的计划执行 1 轮、0 重试。方格 G 和
23121309 T 正常 OPEN，两向路径、双方 START 及方格首次 A4 下交有实板回执。
未追加 E310 采样。两端有效回调、消费、补零均为 0，未得到可校验的 PCM。
保留独立验收、媒体可用性、整事件图和 TX 选择综合判据的 FAIL。无正常
STOP、RELEASE 或完整清退。原空 ISO 的通过项保持原范围。

#### 安装及来源

以下目录均在 `artifacts/ws63-audio/`。原始轮次 `hi3372-rx-lead-window-20261213/`
记为 W。W/plan.json 记录源码、ELF、签名固件、分区、参数和次数。
方格 b4f622811、包约束 232e90d8c、签名 a02604b4…，Controller 79ff4ed4…。
现场核对旧 36 条记录和代码身份。仅更新方格 ACPU
[0x2d000,0x153000)，294 扇区。保留 W/flash3372/before.bin 和扩展区，
前像 32c4022b… 与预期相同，尾 1296 B 不变。W/flash3372/after.bin 的
1204224 B 全部匹配，SHA-256 为
`05057dffc7ae890963e3adc2421ab8784caddf932b26981994065ca38713fe2a`。
PMU 复位命令后 OpenOCD 恢复主核报错退出 1，保留该失败。P2 随后独立收到
签名 RAM Loader 的应答，启动后验证新代码标识和 38 项回执。
第一次离线 freeze 漏传同窗口前像约束，保留 freeze.log 与空 readback3372.json。
补传固定恢复清单后 W/readback3372-verified.json 通过，没有二次写入。
309 保留 4ab3f60cf、签名 8c189511…，AP1 复读 [0x230000,0x3c4000)，
SHA-256 `789c375ef0262738c56f038d6ee882f686846a89461e3973e75394e714b16341`。
未改 BT、引导器、校准、NV、FOTA。两端观察进程返回 0，故障资源原状保留。

#### 各层实际证据

- 同次父连接，方格代次 1、连接 1、外部组 8、标签 0、槽 0、成员 0xa2。
  309 父代次 1、子 epoch 1、句柄 1。B2 instant 49400，80 tick。
  子 ID 0x2be787 对应同步字 0x797bbb82。方格两次 H=0，SED+4 为
  0x2f42，收发 MIC 使能位均置位，读到的 CRC 低 16 位与 T 相同。
  AP0 跨 19～21、23～25，无法整事件绑定。未验证实际 MIC、密码算法或 IV。
- 观察约 30 s，两端原计划各 300 帧。方格按本地时钟 7011968 µs 开始先收，
  截至 7412656 µs 仍无回调，比 7411968 µs 的门限晚 688 µs。
  首末生成跨度 0.950407 s，计划开门到源结束 0.968907 s。生成并受理 96，
  首笔 A4 在 7414531 µs，可见序号 0～94，末笔 95 未见 A4。
  91 个事件 9 归还 95 笔，最后一次额度 11→16，随后 DOWN。
  两路径已标记取消，组计数 [1,0]、链表非空，保留组。96 与 95 未闭合，
  不能以可见额度恢复替代 SDK 接受的最后一笔。四次活动期 ICB 入口样本均为 0，
  未正常退休的终态记录不能证明覆盖了全部回调。
- 309 首末生成跨度 0.968946 s，首次生成到源停止 1.019844 s。提交、装载、
  退休及回收均 98，空口结果全为 UNCONFIRMED。早期 97+1 在最终收据中闭合，
  两个 credit 归还，公开 TX/RX 占用 0。事件 13～16 观测的 TXPD 均选中
  当笔，P₀=26350，F=D=26352，320 B 加 4 B，均符合本轮 opaque 配置。
  本地观察点与实际空口发射不能等同。
- 309 的 135 个 RXPD 中，43 个合格且均长 0，14 个 0x8001/0 B，
  73 个 0x8010/324 B 和 5 个 0x8008/324 B。后面三类使用掩码签名。
  事件 13 首装当次原始 0x80c0/0 B，最后合格空帧在 47。首个非空错误
  在 48，原始 0x80d0/324 B，独立基准双读 48/48。原生队列准入 0。
  前三轮首个非空错误分别在 10、11、10，比当时本地首装早 3 个事件。
  本轮反过来晚 35 个事件。首处可证拒收在原生层，不能归为 Host 迟到。
- 方格两次 +136 均为 50292，在连续事件假设下对应组 11 加 12 tick。
  +160 保持 10，+152 为 0，+158 从 7 到 11。缺同包证据，
  不能由此声称 309 先于 G 发射，或方格没有见到任何非空无线包。
  0x8010 原因仍待判定。无有效帧，不推导内容差错率、重复率、端到端时延或
  按方向的真实空口丢包数。没有把未交付帧记成 STOP 取消。
- T 端单调 TCXO 计时。FIRST_FAILURE 在 9504614 µs 记录 -8，
  9534716 µs 停源，CHILD_CRYPTO_FAILURE 首次本地拒绝在 9737667 µs，
  原因 20，晚于停源 202951 µs。TX_PD、TX_WIRE、B2_MAP 分别晚
  195894、196957、203093 µs。计时入口为 audio_pcm_endpoint.c 和
  ws63_parent_crypto.c 的 uapi_tcxo_get_us。无时标的 CHANNEL_FIRST_FAILURE
  不能用于排序，首次检出父链失效不能解释初始带载报错或确定失效起点。

#### 仅离线复核

构建目录 `hi3372-rx-lead-20261213/`、W 和分析目录
`hi3372-rx-lead-analysis-20261213/` 的 SHA256SUMS 摘要前缀分别为
37d70a46、a7dac036、fa0a095c。W 有 345 项，包括原始
observe/23121309.uart.bin、observed-3372/、各自的安装与观察脚本和退出码。
执行以下命令不复位、不改写设备。412 项互通工具、70 项配套测试和 Tcl 回放通过。
旧三轮 --start-edges 输出逐字节不变。复算通过保留本轮硬件 FAIL。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
r=$a/hi3372-rx-lead-analysis-20261213
(cd "$a/hi3372-rx-lead-window-20261213" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/iob_control_evidence.py" --rx-lead | cmp - "$r/lead.json"
python3 -B "$p/iob_control_evidence.py" --control-order | cmp - "$r/control-order.json"
bash "$a/hi3372-b2-map-install-20261213/test.sh"
```

### RX_LEAD 与 TX_WIRE 长度对照，2026-12-13

32530153c 保留双端零回调和故障组。按 sync-frame-contract.md 的 324 B 判别，
即使不带 MIC，标准链接态完整周期单段也至少需要 325 B。原 RF 的 9 个
CRC24 合格数据包长度为 324 B。该条件排除了整段共存，未证明与本轮 Host SDU
同包。方格下交 A4 总长 329 B 和 DLI 长 324 B 均不作为空口判据。
产物在 artifacts/ws63-audio/hi3372-public-length-20261213/。不改变两端
保护流程，继续把原生收包错误、正式消费与末笔 A4 状态分开调查。

### RX_LEAD 两端安装代码复核，2026-12-13

本节为静态复核。方格 G 使用实装的 bfbc3440… ELF、79ff4ed4… bmic、
原 SDK 符号及同板原有五处共 272 B 的 ROM 指令记录。309 T 使用实装
33deddea… ELF 和本板 2026-11-21 的 ROM，SHA-256
`22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
与另两块 WS63 的早期备份哈希相同。运行期观测仍以 32530153c 的 W 为限。

* G 的 0x7005d444 调参后在 0x7005d448 进入 0x70136d28，0x70136d9c
  保存 type 0。0x7012e36e～376 构造回调 0x7012c5d8。0x7012c5f8 绕过
  限 type 1 的 0x7012c66c 分支，由 0x7012c688 进入创建，0x7012c5a8
  调 0x7011e148。签名 Controller 仍有 0x54c68→0x54ac4→0x9709e
  通往 0x9712e，将已装父字段交给子 setter 的路径。两个 AP0 样本的双向
  使能均为真。不能用 type 1 替代本轮单播，也不能由此认定实际完整性结果。
* T 原生创建 0x34978e 先进入初始化，0x349652→0x2824c4→0x3493d0，
  在 0x34948a 进入原厂构造，0x34930c 为初始写入。随后 0x3497b2
  进入调度门 0x282868。ws63_native_iob_config.c 对本组件拥有的加密子链
  保留父代次、布局、授权、所有权和发布前复核。成功分支 0x282956 调
  ws63_parent_crypto_install_iob，以独立保存的基础值生成输入，
  0x2906f8～706 按子同步字调整低四字节，0x290718 再写入。
  初始 setter 的输出没有用作第二次软件调整的输入。原生排程调用在 0x28298e。
* T 两个 jal16 的原厂反汇编目标均为 0x138e8a。该处从 0x1802b8 起
  每行 24 B 的 +4 取函数。ELF 初始表指向 0x13866e 与 0x138588，
  均直接跳到 0x138f1e。ROM 以 196 B 步长定位 SED，按顺序写
  +54、+56、+58、+60，函数内没有再次异或。普通 native update 的实际
  0x3491cc～0x3492ce 未见上述字段写入。原有活动子链拒绝重新初始化的保护保留。
* 因而没有支持修改 T 的标准一次调整、重置计数或弱化安全检查的证据。
  上述软件准备路径有差异。尚缺实际表项、后续重配、同包引擎输入及结果的
  无敏感值证明。§6.5.2.4 表 14、§9.3.1.3 的方向取决于先发／后发，
  G 先发为 1，T 后发为 0。移动本地发生器没有改变该顺序。每组一新包、
  丢弃周期 1、发送序列号 0 的条件下，本地基准应随事件推进。T 的 48/48
  只确认两个观测点，无对应同一事件的 G 读数。本轮 0x8010 仍按原生错误记录。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
r=$a/hi3372-rx-lead-install-audit-20261213
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/audit_iob_install.py" "$a/hi3372-iob-setter-20261213/session.log" \
  "$a/build-fangge-media-309-b2-map-20261213/ws63-audio.elf" \
  --rx-lead-elf "$a/hi3372-rx-lead-20261213/sdk/application.elf" \
  --ws63-rom "$a/rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin" | cmp - "$r/check0.json"
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B -m unittest test_audit_iob_install
```

结果 db0bce15…，证据清单 e6903e9d…。六项专项、417 项互通工具、70 项配套和
Tcl 回放通过，旧 HANDOFF/TX_PD 报告逐字节相同。无新增构建、板测或采样。

### 2026-12-13 方格 PSN 95 与 A4 前的任务分派

实板原始证据沿用 RX_LEAD 一次窗口。SDK 本地斜坡受理 0～95，A4 只见
0～94，事件 9 合计 95。未取得 95 的中间记录。故障组保留，原 FAIL 不变。
事件 9 的总数无法分配到单个 PSN。该缺口独立于 309 在事件 48 的首次
非空原生拒收，不能用末笔差额解释两个方向均零回调。

**已部署 ELF 静态核对**。方格 RX_LEAD bfbc3440…，原厂 libbth_gle.a
b770a1dc…，bmic 79ff4ed4…。下列地址属于部署版。原件及新构建的
哈希索引见 `artifacts/ws63-audio/hi3372-icb-lifecycle-20261213/` 的
inputs.sha256、sdk/manifest.json。deployed-path.txt 和 publish-and-return.txt
保留定界指令，两个 .relocations 保留回调指针重定位。

* 0x701371a8 的 sle_iso_send_data 在 0x701371d2 调用 buff_malloc(329,13)。
  0x700dd84e 写 u16 342 和 13，偏移 17 处依次为组号、槽、类型、连接号、
  PSN 和业务长度，字段宽度为 1、1、1、2、2、2 B，之后复制 320 B。
  这 9 B 只描述 Host 内部对象。0x70137240 下交 sapi_gle_iso_send_data。
* 0x7012e4fa 和 0x7011f002 分别载入 0x7012bf4c 和 0x701201f6。
  两次发布均进入 0x7011b204，消息高半字 0x204 走外部队列，0x208 走内部链表。
  0x700dcb44、0x700dcee4 返回后 0x7011b246 固定返回 0。前者还存在未启动时
  经 0x700dcb90 交回释放函数的分支。0x700dce54～5e 按实例、事件、数据指针
  间接调用。SDK 接受仍无法证明两个回调都已执行。
* 第一级经 0x7011e576 进入 gle_hci_imb_data_send。第二级从 0x701201f6
  重新查组，允许按连接回查，并在 0x7012023e 检查成员状态 6。未找到成员或
  状态不符可不进入 A4，就在 0x70120262 交还缓冲。满足时 0x7012024a 调用
  gle_hci_iso_data_send2tl，0x70120276 查询额度，零额度可直接退出。
  0x701202f8 才调用 A4，之后扣 credit 并增加 pending。这里只列可达分支，
  没有把任何一个分支指认为 95 的实际去向。

**诊断候选**。基于 6fc52b9f1，未部署。只包装此配置中原有的两处任务回调，
不增加消费者。每笔在转发前校验固定布局、组、槽、类型、连接、长度和 PSN，
原参数恰转发一次。第二级返回后仅用保存的整数，缓冲可已释放。用 216 B 的
固定记录绑定当前代次、成员及组句柄，首次返回未见 A4 才留存入口状态、额度、
pending 和 DOWN 观察，拒绝跨代、歧义、溢出或超范围的归因。快照不代替
原厂最终分支，未见返回仍可能在途。没有改动媒体准入、清退或安全状态。

* 候选 ELF 2f44f471…，签名 87c907af…，1,203,792 B。实际指针到
  0x7005c446、0x7005c658，再分别转发到 0x7012c2a8、0x70120552。入口帧
  32 / 48 B，公共观察函数入口 32 B，未测最坏栈峰及执行耗时。
  39 个记录的 ELF 符号和 map 一致，原 38 项有 29 个地址改变，见 layout.json。
  不能沿用旧采集地址或签名绑定。无实装、空口或同包证据。
* 85 个 ASan/UBSan 主机路径场景通过，包含完整 300 笔、两次入口均未见、
  未进第二级、模拟无额度、DOWN、成员在链及异常输入。原厂队列和释放由夹具
  模拟。419 项工具、70 项配套及 Tcl 回放通过。历史 ELF 在原选项下通过，
  加新选项被拒，历史快照输出 missing、sdk_missing=[95]，退出码 1。
  初次混用两种所有者选项被拒记录在 check-initial.err。旧 lead.json 复现一致。
  证据清单 143 项，SHA256SUMS 的 SHA-256 为
  81dd69f4b9c5584f031a87728c9113cd05ef0e5b044bff9513716a53e8cd734a。

从仓库根目录执行。复建传新的输出目录，采集记录只读。

```sh
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
r=$a/hi3372-icb-lifecycle-20261213
sdk=../hi3372/headset
llvm=$(dirname "$(find "$sdk/tools/bin/compiler" -type f -name llvm-objdump -print -quit)")
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
python3 -B "$p/sdu/check_link.py" "$r/sdk/application.elf" "$llvm" --native-media \
  --first-tx --fault-group --tx-handoff --tx-dispatch | cmp - "$r/check-dispatch.json"
python3 -B "$p/media_evidence.py" "$a/hi3372-rx-lead-window-20261213/observed-3372" \
  --boundary-only --explain-dispatch || test "$?" -eq 1
out=$(mktemp -d "$a/icb-check.XXXXXXXX")
bash "$p/check_host_paths.sh" "$out/paths"
python3 -B "$p/build.py" "$sdk" "$out/sdk" --native-label-control \
  --target-309-address 026300000309 --stock-acb-offset --stock-acb-offset-phase-control \
  --stock-peer-schedule-control --stock-peer-gfsk-2m --host-sdu --peer-control \
  --native-media --rx-lead --tx-dispatch -j8
```

### 2026-12-13　0x8010 的接收分支和同角色历史对照

**结论**　RX_LEAD 的 78 个非零长度拒收发生在 309 的原生接收检查。现有证据
加强了完整性相关的排查方向，仍未把 IOB 的 bit4 绑定到具体引擎结果。保留
原始 FAIL、正常安全配置和安装顺序。此项只读，无新一轮、复位、IQ 或固件。

**本机指令和标准**　从本轮沿用的 B2_MAP ELF 33deddea… 重新反汇编，
libbgtp.a 为 017a773c…，原始文件身份见下方 inputs.sha256。三条路径使用
72 B 步长的 RXPD+2。下述地址仅适用这次链接。

| 处理者 | 直接指令证据 | 可据此解释的范围 |
|---|---|---|
| ACB | 0x3421c4～d2 将 bit4 传给 0x34204e。0x342058 检查 RX MIC 使能，再按标志置 +261。0x34246c 读出并清除，另有 0x342480 比较，满足条件才调 0x33fed2，0x33fede 写 27 | 有条件的完整性错误处理，不能从 bit4 推断必然终止 |
| IMB | 0x3460fc 检查同一使能，0x346102～110 检查 bit4，以 27 调 0x344cb6，0x344cc6 写原因 | 同版本另一种链路的条件分支 |
| IOB | 0x27f6f8 调 0x348d4e。bit0 优先，计 +174。其余经过 0x348da2～ae 的 0x3b7f 清 bit6 检查。非零跳至 0x348e76，记录、释放，计 +176 并返回 | 0x8010 和 0x8008 进入同一分支，未到 0x348e62 的长度查询和 0x348e72 的内容入口 |
| IOB 其他入口 | 0x348538 检查另一处 +265，0x348546 可调 0x348278，0x348284 的局部常数为 61 | 未证明由 RXPD bit4 置位或本次走过，不当成上述 27 或 HCI 完成 |

本机 T/XS 10002-2025 V2.2.0 §7.3.2.5、§7.3.2.32 的原因 27 和
T/XS 10003-2025 V1.1.0 资料性附录 B 的 0x1B 均为完整性检验错误。
标准没有为这个本机 RXPD 分配位号。原厂 evt_task_gle_iob.c.xml 第 3 行
只列 noerr、syncerr、othererr。0x348b82 的内部错误记录仍保留掩码 0x3b7f
内的 bit6。音频观察签名取原值与 0xbb3f 的按位与，含 DONE。两者不可混读。

**原始实板数据重算**　309 的 observe/23121309.uart.bin 第 201、219～221、
300～302 行中，43 次长度查询全部返回 0。三组首个原始状态／上 11 位长度为
事件 2 的 0x8081／0、48 的 0x80d0／324、49 的 0x80c8／324。按签名及
长度统计分别为 14、73、5 个。只有各桶首个状态保留完整位。43+14+73+5=135，
原生入队、正式接收、消费均为 0。不能对被拒的 324 B 推算实际扣 MIC 后长度。
309 发送侧首四次装载事件 13～16，98 笔退休的 raw00/80/08/88 为
31/6/0/61，均保留 UNCONFIRMED。

回读 20261115 的四轮 WS63 单端错误子密钥对照及两轮正常安装对照。按两份
index.json 的 SHA-256 核对每端的 UART、campaign、reset.log 和 control-result。
先按记录的 reset_offset 选择唯一启动，再检查 READY、原生归还、子通道及两端
56 B 配置。两端各自的 parent、epoch、stream 不互代。按 RX 描述符序数合并有重叠的
相位及首错样本，原始状态必须一致。下表为各自收到的描述符，不能相减为丢包。

| 对照 | G / T 首次装载事件 | G 的 0x8001 / 0x8010 | T 的 0x8001 / 0x8010 | G / T 正式接收 |
|---|---|---|---|---|
| G 侧错误，G301 | 16 / 13 | 102 / 3 | 0 / 99 | 0 / 0 |
| G 侧错误，G305 | 17 / 14 | 100 / 3 | 0 / 98 | 0 / 0 |
| T 侧错误，G301 | 15 / 15 | 100 / 0 | 0 / 98 | 0 / 0 |
| T 侧错误，G305 | 15 / 15 | 98 / 0 | 5 / 98 | 0 / 0 |
| 正常安装，G301 | 15 / 15 | 2 / 0 | 1 / 0 | 297 / 299 |
| 正常安装，G305 | 17 / 15 | 0 / 0 | 0 / 0 | 301 / 300 |

* 四轮故障的 T 首四条错误均为原始 0x80d0，第一条事件号与对端首装相同。
  两轮 T 早 3 组的 G 首四条错误为 0x8090、0x8090、0x8090、0x8081。
  两轮同时装载的 G 没有 0x8010。故障侧和首装顺序同时变化，无法单独归因。
  正常安装的 G305 也晚装 2 组且两端均无 0x8010，装载先后本身不足以解释拒收。
* 故障对照中 G 侧 raw00 共 393，T 侧 0x8010 也有 393。计数相同不能建立逐包映射。
  T 侧错误且 G305 的公开提交 99，原生装载及退休仅 98，分层保留。六轮原总判据
  均为 FAIL。对照使用 48 tick，当前方格互通为 26 tick。不能移用错误率、把
  旧两板视作方格对端，或把历史诊断原因倒推成本次链路的原因。
* 当前缺的是同一带载事件的两端接收结果、发送机会与实际引擎判定。无硬件
  依据改动 IV、方向、计数、封装、播放或时隙。现有 H=0、FT1 容量差异、
  方格最后一笔未见 A4 和故障组清退均独立跟踪。

**复现**　基于 86419ae7e。新增只读检查，422 项互通工具、72 项无线配套、
Tcl 回放通过。另跑的 21 项含重复用例，不累加。unit.log 保留首次突变漏检，
新增相同序数原始位一致性检查后通过。direct.tsv 为独立按 13 份 UART 复算。
原 --rx-lead 输出不变。14 份文件的 SHA256SUMS 哈希为
35d5bac179d39c4109512e371565e9b36cd2ea9bdf4a2be125a2cef75940a357。

```sh
set -euo pipefail
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
r=$a/hi3372-rx-reject-20261213
p=tools/ws63_audio/hi3372_peer/iob_control_evidence.py
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
python3 -B "$p" --rx-rejection | cmp - "$r/role-audit.json"
python3 -B "$p" --rx-lead | cmp - "$a/hi3372-rx-lead-analysis-20261213/lead.json"
obj=src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl/bin/riscv32-linux-musl-objdump
while IFS=- read -r pc end; do
  "$obj" -d --start-address=0x"$pc" --stop-address=0x"$end" "$a/build-fangge-media-309-b2-map-20261213/ws63-audio.elf"
done < "$r/spans.txt" | cmp - "$r/linked-rx.asm"
python3 -B -m unittest test_rx_status_evidence test_iob_control_evidence
```

### 2026-12-13　TX_DISPATCH 同范围候选

沿用 3442e0983 的 216 B 任务记录和双向零回调的独立判据。核对原构建、
RX_LEAD 读回和签名包的三份清单。以下结果仅为离线打包，未操作目标板。

* 候选 ELF 2f44f471…，签名 87c907af…，原 bmic 79ff4ed4…。只接受
  RX_LEAD 签名 a02604b4… 和读回 05057dff…。原有 [0x2d000,0x153000)
  共 294 扇区不变，最后 432 B 逐字节沿用原值。安装预期 f25f2385…。
* 逐项检查两份 FWPKG 内的加载器和应用项、全部扇区及预期回滚内容。安装包
  4e0a1c7b…，恢复包 65891b8a…，恢复目标为上轮应用。没有把生成恢复包
  计作真实回读或上轮故障组退场。
* 复现命令见工具 README 的 TX_DISPATCH 节。32 项 loader 单测通过。
  哈希、原命令及输出在 artifacts/ws63-audio/hi3372-tx-dispatch-20261213/
  的 candidate.sha256、pack-prepare.sh、pack-prepare.log、pack-files.sha256。
  后续必须确认上轮 DOWN、两级归属和镜像身份，保留 phase 7 故障证据。
  只可在实验恢复边界由整机重启隔离旧组。不得改写活动对象、伪造 0x2804
  或把复位计入成功回收。

### 2026-12-13　TX_DISPATCH 现场条件冻结

沿用 3442e0983 的已构建应用、fa38a35cb 的同范围包和 4ab3f60cf 的 309
应用。新变量只有方格在 A4 之前的两级任务观察。此前四轮的拒收和 RX_LEAD
最后 PSN 95 证据不足继续保留。本项检验新一轮的任务交接及清退条件，
无法反推上一轮末笔实际去向。

* 证据根为 `artifacts/ws63-audio/`。冻结文件为
  `hi3372-tx-dispatch-window-20261213/plan.json`，SHA-256
  `ff9a4879ad1a45d98aa036dbfb34995a3f7f4175e7506d3ae407a8a7a32cf8b5`。
  方格 G、23121309 T，仅一轮、重试 0、IQ 0。两端最多各 300 个 10 ms
  槽，业务 320 B，G 保持 RX 提前 400 ms，30 秒观察窗。保持原安全、时隙、
  r1、缓存、2 ms 门槛和 credit。T 配置后 400 ms 只触发一次 AP0 观察。
* T 先按原始 UART 复核上轮故障退场和完整 AP1，另作新读回。方格须确认
  已断开、同一成员 DOWN、phase 7 仍保留，38 项和双代码身份未变。
  不使用 fault retired 标记。仅实验隔离复位后使用原厂加载器，P2 全前像
  相同才允许写入。实装全读回需逐字节匹配，首启须无活动成员。
* 新 ELF 的 39 项逐一对照本地符号和 map。旧 38 项中 29 项地址改变。
  首先核对代码，再读记录。禁止混用签名、时序、过期控制文件及交叉轮次。
  先验证原生 ACK、安装、双向路径和 START，再核对 SDK、本机两处任务、
  HCI 返回、A4 各 PSN 位图。现场缺失、冲突或溢出时不得确认该笔。
  不按最后一笔自动分配事件 9。分别报告实际源跨度、两方向正式接收与消费、
  数字补零、STOP、RELEASE、占用和故障保留，禁止把复位或观察成功计入交付。
* 实装前 425 项工具、75 项配套测试和 Tcl 回放通过。含原始记录重放及
  篡改拒绝，见 `hi3372-tx-dispatch-20261213/final-suite.log`。
  执行命令在该工具 README。这里未计入板测结果。

### 2026-12-13　TX_DISPATCH 实装与单轮结果（FAIL）

证据根仍为 `artifacts/ws63-audio/`。仅方格 G／23121309 T 一轮，重试 0，
新 IQ、RF CRC 解码和唯一同包关联均 0。没有重跑 RX_LEAD。部署和观察提交
`99a007f1a8a72552d3ef0226c9bcbd99139a3d68`，方格源码
`3442e098391d7117e00bff3ae38e352a1309f402`，T 固件沿用
`4ab3f60cf311e9a5271f83aed8c8323a0f43a704`。本窗口未改无线、安全及媒体参数。

**构建与实装核验**。以下三处目录各有本地 SHA256SUMS。保留失败日志和
原始二进制，复核时不用重新启动设备。

| 目录 | 文件数 | SHA256SUMS 的 SHA-256 |
|---|---:|---|
| hi3372-tx-dispatch-20261213 | 18 | 7e7436309113405e4875927f5820148250e1b843b2279ec5f920c0af3adc99e0 |
| hi3372-tx-dispatch-window-20261213 | 352 | 3851c908d486a624f6453cdb4f1a1300fdd665d99b36ef94791936e882391c64 |
| hi3372-tx-dispatch-review-20261213 | 9 | e690089a50ef25ff91849da8a64b805664511ae2a551d696319891ccd9575f26 |

* 方格 `hi3372-icb-lifecycle-20261213/sdk/` 的 ELF
  `2f44f471ab6c592c2014a4b1740eca940414c8261da9d23cb434fe221b34bd70`，
  签名应用 `87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980`，
  bmic `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。
  见首目录的 linked-inputs.sha256 和窗口内的 plan.json、deploy.sha256。
* `ram-loader/pmu.log` 保留了请求已发、MCPU restore 失败和退出 1。
  复位脚本本身失败。未重发请求，P2 后续确有加载器握手和传输成功记录。
  片上应用 [0x2d000,0x153000) 实读 1,204,224 B。前像 SHA-256
  `05057dffc7ae890963e3adc2421ab8784caddf932b26981994065ca38713fe2a`，
  写后 `f25f2385cf8aefde12e0775d2cf1abeea02bcc518b930afd65afbe910885d803`，
  等于新签名应用和原尾部 432 B 按序拼接。保留 `verified-pack/restore.fwpkg`。
  `flash3372/` 的 P2 双向字节可独立还原前后像、18 个阶段及结束字符串，
  拼接日志不测量等待。T 未重烧，实读应用 [0x230000,0x3c4000) SHA-256
  `789c375ef0262738c56f038d6ee882f686846a89461e3973e75394e714b16341`。
* 两观察进程正常返回，结束后探针和串口无占用。进程结果与媒体结果分开。

**实板与原始证据**。G 本地代次 1，连接 1，组 8、标签 0、成员 0x00a2。
T 父和子本地代次各为 1，句柄 1。按正常事务绑定，不能因两边的整数相同
替代身份核验。OPEN、同一成员双向路径、双向 START 回执和首次 A4 有证据。
`independent.json` 总判失败，`live-map.json` 读跨事件，未形成原子现场。

| 项目 | 方格 G | 309 T |
|---|---|---|
| 真实源时间 | 开始至退出 958656 µs，首末生成 957125 µs | 首末生成 969547 µs，首帧至停源 1016415 µs |
| 发送 | 生成 95，接受 94，过期 1，无额度不足或 SDK 拒绝 | 提交、装载、退休及取完成各 98，98 UNCONFIRMED |
| 正式接收、消费、补零 | 0、0、0 | 0、0、0 |
| 退场 | DOWN 0x10 后故障删除组，未正常 STOP、RELEASE | 端点 -8，故障退休后 TXPD、buffer、收发占用归零，credit 2 |

1. G 提前接收 400 ms，门槛实际超出 156 µs。SDK、Host 任务、HCI 任务、
   HCI 返回、A4 进入及 A4 返回成功的位图均为 0～93。无观察溢出、外来
   身份、重复或嵌套冲突。只能说明本轮这些本地阶段均有记录。原 RX_LEAD
   的 SDK 第 95 号缺口仍未定位。A4 受理不证明实际发射。
2. **由指令和计数推导**。本轮未正常结束，`peer_local_audio.c` 的
   `hi3372_local_duplex` 在 0x7005f7ca 生成，0x7005f7e2 起计生成，
   0x7005f82c～832 判断是否到达下一槽，过期经 0x7005f870 累计后绕过
   0x7005f852 的提交。无前跳、无其他拒绝且已提交位图连续，故最后生成
   属于槽 94。约定截止 8307562 µs，实测生成完成 8316125 µs，晚 8563 µs。
   未计为成功或空口损失。这里不能推导纯计算时间或具体抢占者。
3. G 收端两次 AP0 括号为 21～22、25～27。clean 均 11、nonempty 均 0，
   other 8→11。若计数连续，最后合格位置为事件 11 加 12 tick。T 前四笔
   事件 13～16 都在观察点选择了当笔 TXPD 7984，P₀=26350，F=26352，
   320 B 业务、描述符长度 324。第一笔至第四笔均在下一笔装载前退休。
   本轮没有观察到历史上的链头滞留，零交付依然存在。不能外推到其余
   94 笔，也无法从两端未校准时钟推断 G 是否错过某次 T 发射。
4. T 连续 134 个 RXPD。合格 48 个均为零长，18 个 0x8001 也为零长。
   非零长 68 个在原生层已拒收，其中掩码 0x8010 共 61，0x8008 共 7。
   首个非零长事件 54，原值 0x80d0、长度 324、基准双读 54/54，比首次
   本地 TX 装载晚 41 组。前一轮的 0x8090 原值不能代入本轮。队列准入 0，
   无 Host 准入迟到或播放过期能解释这些拒绝。没有证据把它们逐一归为
   MIC、CRC 或参数错误。子链首次现场检查失败 -9 的本地记录晚于端点
   故障 226073 µs，不能据此倒推出早期故障原因。
5. **故障清退部分可证**。`observed-3372/native-controller.json` 有
   `112801000801a200` 与同组删除 `a10428010008`、回传 `0428010008`。
   双路径取消，phase 8，组数 0/0、列表空。成员事件 9 共 91 次计 94 笔。
   DOWN 前活动账本仅 90 次计 93 笔，DOWN 序号 181 时槽已失去活动连接
   身份。182→183 快照给出 pending 1→0、可用额度 15→16。故障账可单列
   这一笔，但活动账本 conflict=1，不能把末笔分给特定 PSN，不能补填
   正常停止时的余额。保留 `dispatch.exit=1`、`local_dispatch_complete=false`
   和 `media-availability.exit=1`。正式资源验收仍未通过。

**离线复现**。在上述工具提交下，从仓库根执行。下列命令无硬件操作。
审计目录 README.txt 另列逐字节 P2 和位图重放命令。板端操作脚本只作留档。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
w=$a/hi3372-tx-dispatch-window-20261213
d=$a/hi3372-tx-dispatch-review-20261213
(cd "$w" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$d/verify.py" "$w" | cmp - "$d/verified.json"
python3 -B tools/ws63_audio/hi3372_peer/media_evidence.py "$w" --explain-tx-selection
```

最后一项预期返回 1。首个有直接证据的数据阻断仍在 309 原生非空接收。
反向尚缺方格与 309 同一包的发送、接收窗口和原始结果。两项同故障尾账、
线上包头、B4、标准 0x0022 和长期验收分别保留。没有追加采集授权。

### 2026-12-13　AP0 基准的实际读取顺序与两轮故障尾账

离线工具基于 `f1f1feb87`。输入、工具哈希、两份原始清单和测试结果在
`artifacts/ws63-audio/hi3372-dispatch-order-20261213`，9 项 SHA256SUMS
的 SHA-256 为 `395ac306167997d407321bfe26dd5a1b14db315d396d8c22991e9e1d29e33210`。
复现见 `tools/ws63_audio/hi3372_peer/README.md` 的 `--dispatch-order`。
未操作设备或新增 RF。

* **标准**　T/XS 10002-2025 V2.2.0 §6.5.2.4 对 FT1/2 的收端使用本地基准
  与发送序列号。新包数、丢弃周期均 1 且序列号为 0 时，名义计数等于
  事件组编号。首个非空帧不把编号归零。仍按 §9.3.1.3 以无线先后发判方向。
* **静态**　由签名 bmic 的段映射逐处核对调用。初次路径 0x3cd54→0x3c906、
  0x3c9d8→0x3c5b6，后续路径在 0x3d486 写递增后的成员 +92，再经
  0x3d4b2→0x3c5b6。另有 0x3d698 调用。0x3c5d2→0x3c52a 后于 0x3c54a、
  0x3c582 分读 +92，取组 +19/+20 及 SED+98 的 4 位字段，分别写
  SED+64/66/68 和 +70/72/74。上两字中的计数部分清零，不据此证明
  长期 39 位回绕行为。观察中三次 32 位读数拼出两个 48 位容器，各取低
  39 位。按字节与 Tcl 输出分别核对，两个方向没有共用一个计数值替代实读。
* **实板记录重放**　按 `live_map.tcl` 顺序，短读末尾的事件号在基准之前，
  下一次成员首读在它之后。RX_LEAD 的第一对收发值 22/22 位于 [21,23]，
  TX_DISPATCH 的 24/24 位于 [23,25]。末对分别为 26/26、28/28，
  仅有前界 26、27。两轮均无足够证据判定引擎使用时刻的基准正确或错误。
  两轮 4 个观察点均 H=0、双向保护开启，不能外推任一包的完整性结果。
* **先后次序**　T 的首次现场检查 -9 分别比本地端点故障晚 233053 和
  226073 µs。第一笔非空在组 48 和 54 被拒时均为 0x80d0。两轮 G 的
  最后合格时刻都只能条件映射到组 11 加 12 tick，无法与这些 T 描述符
  配成同包。拒收发生在 Host 交付之前。保持两轮正式交付失败。
* 429 项互通、75 项配套工具和 Tcl 回放通过。原 RX_LEAD 报告和已封存的
  TX_DISPATCH 发送选择报告逐字节复现。新增任务位图判据独立于 event 9，
  允许展示完整的故障链，保留原活动账本冲突和所有验收失败。

### 2026-12-13　方格 GFSK 2 MHz 评审目录版本 2

**历史实板**　输入为 artifacts/ws63-audio/hi3372-native-install-309-20261213/
observe/23121309.uart.bin，SHA-256
`6b4aa4e09caf10f5f725bbc4d219ff9c9924b3270c749f63ae57010e08390b15`。
第 1 代的 RADIO_REVIEW_WIRE 是适配后的 56 B 内部计划，不能充当空口 0x0022。
双向 PHY 元组为 (0,1,3,0)，在旧评审中只有 1 MHz 候选，stage=6、reasons=280。
保留历史空 ISO 结论及原缺项。没有实测第 3 号候选的评审输出。

**实现**　基于 52e341a8f 的本节修改。audio_ws63_profile.c 的同一只读表承担
模式解析和枚举。版本 1 保留原 ID。方格版本 2 把 FT1 GFSK 2 MHz 定为 ID 3，
编译表为 1、3。ws63_radio_planner.c 用稠密行保存，双方帧型、带宽、导频与
CRC 类型都要匹配。交付、租约、帧长和时序报告用真实 ID。独立脚本从构建版本
检查行序及实际 PHY，旧日志缺少 2 MHz 时显式给出缺证。未更改安装、现场安全
校验、r1、缓存、时隙或 credit。

**主机复算**　T 的 SDU 320 B，PDU 上限 327 B，MIC 4 B。按 331 B 的
容量预算得 1382 µs，两方向加各自 125 µs 后各取 13 tick。加提前量 4 tick、
父占用 8 tick 及保护 1500 µs，总计 6250 µs。按 324 B 算为 1354 µs，
不能从容量反推实发长度。1 MHz 重现 stage 6。2 MHz 到达 stage 7，方向 0
的 SOURCE_SETUP 首先失败。单 SDU 时 reference=0，准备相位 250 µs 加
声明提交上界 3000 µs 得 +3250 µs，晚于 -1000 µs 截止点 4250 µs。
anchor=0 也不能证明有正交付余量。B0/B2 翻译沿用本地配置，没有已协商的
正 A/R 证据。不能据此断言空 ISO 或原生接收失败，更不能直接改 A/R。
另用合成的 10000/6000 µs 只核算模型成功分支，仍无执行授权。

**复现**　仓库根运行。SDK 构建脚本须给出新的输出名，未调用烧录器。
原始 GCC 16 构建问题保留。同步字函数已修正同名冲突，单独 2 项同步字及
5 项目录测试通过。1440 B 池 GCC 全量构建仍在 test_native_work.c 等遇到
既有 -Werror，记录于 host-gfsk2m-pool-20261213。Clang ASan/UBSan 的
640/1440 B 两组分别通过 1818/1819 项，148 项 Python 通过。

```sh
a=artifacts/ws63-audio
v=$a/hi3372-gfsk-review-20261213
(cd "$v" && sha256sum --quiet -c SHA256SUMS)
PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_control_campaign test_business_review_evidence test_service_timing_evidence test_pcm_profile
python3 -B tools/ws63_audio/test_host.py replay-review-640 --temporary-build --sanitize
python3 -B tools/ws63_audio/test_host.py replay-review-1440 --temporary-build --sanitize --pool-1440
sed 's/build-fangge-media-309-catalog-20261213/replay-review-sdk/' "$v/build.sh" | bash
```

清单 SHA-256 为 `0e164504c78535430bf2855e9ac32a4dbed8708bf3ceff45c6fa61b795f8a1f2`。
build-fangge-media-309-catalog-20261213 的 26 项链接检查通过。实际 ELF
0x291672 和 0x291cf4 均调用 0x27757c，0x277a38 的表为
`00 00 00 03 00 02 00 01 03 00`。ELF、签名应用和 FWPKG 依次为

* `f7b4180cca6aacb14b47da64f84472511abd42597587e758b003bdb6c8eb586f`
* `476bc3fbc17e74ed20195d8a8824e29930e36e723cd4b60fdba58dd9a331965d`
* `468e0dc1a0aa2775f5da3d234b0368fc95767c1c7511d55210e26b785fd1254a`

本节实板、IQ、CRC 解码、唯一关联与第三方验证均未执行。原生拒收和
反向接收窗口继续独立排查。正式回调、清退、AUTO、M0～M5 均未关闭。

### 2026-12-13　方格原厂 IOB 接收错误历史的观测边界

**静态证据**　从 d5172853a 起核查。签名 bmic 79ff4ed4… 和 SDK 符号
68053cbb… 与此前一致。按映射偏移以原始字节逐段复核，五段与
hi3372-llcp-rx-dispatch-20261206-r1/controller-mapped.asm 一致。
位置及完整哈希在 artifacts/ws63-audio/hi3372-rx-history-20261213/history-program.json。

* 0x3d2ba→0x3d0a2，0x3d0ce 的 bit0 走独立 +154 路径。0x3d158～168
  以 0x3b3f 判断其余异常。0x3d1b4 调 0x3cd80，读取同一索引的描述符状态，
  保留 0x3b7f，0x3cdac 先增成员 +232，再于 0x3cdb0 写 +234+2i。
  第 16 项后 0x3ce40 清游标，合格分支 0x3d1e4 也清游标。
  0x3d1be 的 +158 计数更新在追加之后。旧 AP0 只保留计数，不能恢复这些半字。
* 0x3d0cc 调 0x3cf02，按本地奇偶与位置进行 OR。0x3d3d4 读取
  [0x102fc,0x10314)，再经 0x87142 清 24 B。0x3d480 为奇数事件推进
  前的一处调用，另有 0x3d5de。不是一条记录对应一帧的 FIFO。
* 观测先后取游标、参考、合格和异常计数，不跟随活动描述符指针。
  只取 15 个存储槽，排除可能未发布的最新一项，批次清空和未确认的前缀
  不能当成零错误。原掩码和分支掩码分开。成员没有保存这些异常的长度，
  也不据此推定 MIC、发射方向或同包。

**验证**　32 项专项，完整 432 项互通及 75 项配套测试、Tcl 离线回放通过，
见同目录 unit.log 和 offline-1.log。复现见工具 README 的成员接收错误历史。
本节没有启动新窗口、停核、烧录或采样。实板结论待独立窗口。

### RX_HISTORY 观测条件冻结

沿用 TX_DISPATCH 的 G 端镜像 3442e0983 和 B2_MAP 的 T 端镜像 4ab3f60cf。
新计划位于 `artifacts/ws63-audio/hi3372-rx-history-window-20261213/plan.json`，
SHA-256 为 `cf159b72cb238fa84d374c4045570a240f1302a0d4b82b4a2adbedae55d11adf`。
只改变 400 ms 触发的 AP0 观测内容。先校验原清退回执、309 应用整区新读回、
方格两核代码标识和 39 份退场记录。全部吻合才允许同一对板正常重启一次。
不改固件，无 RF，零重试。30 s 观察窗内分别报告实际源时长。

原始回显要能重建两组各 80 字、同一成员引用与边界，才能采信成员前缀。
区分仅 bit4、bit3、其他组合以及不能证明已发布的项。前缀重叠不相加，
共享 OR 不替成员作证。即使两板出现相同掩码，也不确定同一包、非空长度、
完整性错误或加密参数。业务通过仍要求双向正式回调、内容正确、数字消费、
STOP、正常 RELEASE 和资源对账。故障后归还与正常停止分列。

### 2026-12-13 RX_HISTORY 实板结果　正式双向交付 FAIL

**身份与范围**　观测提交 750fa49aa。方格 G 原部署 `87c907af…` 和签名
Controller `79ff4ed4…`，309 T 原部署 `8c189511…`。完整哈希与 ELF、包、
原部署路径见 plan.json 和 frozen.sha256。方格双核代码标识及 39 项记录现场
复核，原故障 phase 8 已退场。309 AP1 本轮 [0x230000,0x3c4000) 逐字节等同
原应用，SHA-256 `789c375ef0262738c56f038d6ee882f686846a89461e3973e75394e714b16341`。
两端各正常重启一次，未烧录，未重试，无 E310 采集、RF 解码或唯一关联包。
观察进程均正常退出。独立业务验收保持失败。

**实板观测**　同轮方格连接 1、组 8、标签 0、成员 0x00a2，309 父代次 1、
子代次 1、句柄 1。B2 instant=48840，PID 0x2b91ca，同步字 0x1d7a62b6。
OPEN、双路径和正常 START 有记录。309 安装 CRC24 0x00bad3，275 次检查
差异 0。G 两次采样 H=0、CRC 低 16 位相符，收发保护使能。完整双读跨事件，
`live-map.json` 的 join 仍失败。基准 24 的读取在事件 23 至 25 间，
第二次基准 30 只有下界 29，不能据此推断引擎实际输入。

| 项目 | 方格 Hi3372 G | WS63 23121309 T |
|---|---|---|
| 源 | 94 帧，首末 930813 µs，源开始至结束 957969 µs | 98 帧，首末 969792 µs，首帧至停止观测 1016693 µs |
| 发送 | SDK、Host、HCI、任务返回和 A4 成功各 94 笔，位图一致 | 98 笔装载、归还及取回，98 UNCONFIRMED |
| 正式交付、消费、补零 | 0、0、0，ICB 入口计数 0 | 0、0、0，接收入队 0 |
| 退场 | DOWN 后 1 笔额度归还，15→16，双路径取消、组删除、列表空 | 端点 -8，98 笔对账后 credit=2，原生占用均归零 |

G 成员事件 9 共 90 次报告 94 笔，活动账只入 93，1 次冲突。不能给最后一个
PSN 指派该完成。T 端 END 的 97 笔和 1 个占用为中途状态，最终账见
UART 第 163、319、396、436–437 行。故障清退通过，正常 STOP／RELEASE
失败。内容、重复、消费时延及丢帧归因均缺有效样本。无正常消费或取消的
尾帧证据，不能把 94／98 当作空口丢失。

**首个拒绝边界**　T 的 134 个描述符有 41 个合格且均为零长，18 个
0x8001/0，71 个 0x8010/324，4 个 0x8008/324。后三者按掩码签名汇总。
事件 48 仍合格空长，49 为首个非空拒绝，原始 0x80d0，原生长度域 324，
基准双读 49。75 个非空错误都未进入软件长度查询。UART 第 200–202、
219–221、299–302 行及 revisions.json 的事件序列交叉复核。软件端点
看门狗约 1.000414 s 后触发，首次现场保护复核失败又晚 226106 µs。

**反向证据**　G 原始 normal-restart.log 第 326–418、646–738 行中的 DRW
回显逐字复核。历史读取跨 21～23、27～29。游标分别 8→8、13→13，
排除末项后可用的 7 项和 12 项分别全为 0x0010。合格计数保持 10，
合格非空为 0。两次共享 OR 见 0x80900000，不能单独定成员或包。
若组连续，最后合格落在事件 12 加 12 tick，T 首次装载在事件 13。
时间位置支持继续查空转带载时的原生接收。两次前缀不能求和，G 无错误
长度或逐包标识，不能断定非空被拒、双方同包、MIC 或 IV 根因。

**复现**　仓库根执行下列离线命令。原观察目录 231 项索引 SHA-256
`c347dc03090678373db8931968d11ec472c17ad784983d7ea2136ea4040ad782`。
同级 hi3372-rx-history-20261213/ 保留 raw-crosscheck.json、bitmap-check.json、
member-evidence.json、plan-tests-r2.log。435 项互通、75 项配套测试及 Tcl 回放
均通过。两板、第三方互通与 RF 结论独立。

```sh
t=artifacts/ws63-audio/hi3372-rx-history-window-20261213
(cd "$t" && sha256sum --quiet -c SHA256SUMS)
PYTHONPATH=tools/ws63_audio python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --member-history
```

### 2026-12-13 RXCLASS　原厂接收分类与成员错误的证据边界

**实板代码取证**　提交 3bc8df602 后，仅在 RX_HISTORY 的身份和故障清退
再次核对通过后，独立重启方格一次，利用现有 HSLink 读取 608 B 指令。
无新媒体轮次，未操作 309、IQ、Flash 或活动链路材料。目录
`artifacts/ws63-audio/hi3372-rx-mask-20261213/`，197 项清单 SHA-256
`d54575c5042506c0f1bddac855b7430f30b600ae76350d8c1651ab08424fab7c`。
session.log 的 257、836、1399、1642、2909 行对应 4 B 身份见证及四段
按 bt_rom.sym 相邻入口界定的代码。2948、2967–2968 行确认恢复运行。
before/ 中 39 项现场记录和两核标识均符合前次退场。after/ 中扫描结束，
连接为 no_match，代次 0，未进入新组或路径。此读法会短暂停蓝牙核。

**静态复核**　仅针对上述实读函数和 bmic 79ff4ed4…，未在活动收包时停点。

| 入口 | 指令证据 | 可以使用的结论 |
|---|---|---|
| ACB 描述符 | ROM 0xac29a、签名 0x34088 两处逻辑，0xac3b0／0x34164 读 +2，随后各取 bit4，0xac3b8／0x3416c 调 0xac186 | 两份代码都有此路径，未判定哪份在活动事件中执行 |
| ACB 条件处理 | 0xac190 调 encrypt_is_rx_mic_en，0xac194～0xac19e 检测结果和传入位均为 1，0xac1b0 写 +424。0x33af4 调 0xac690，后者检查并清标志，再按 +426 与 SED +70 的条件调用 0xa9dc2 | 分配成功才由 0xa9ddc 写原因 27 经 0x90010 送入 FSM。对应 T/XS 10002 §7.3.2.5、§7.3.2.32 的完整性检验错误。本轮未观察到该原因发出 |
| 两路共用 | RX 池偏移字 0x95c，同一基址及索引指令，状态位置 +2，bit0 优先，其余分支掩码 0x3b3f。ACB 0xac1f8 和 IOB 0x3d1b6→0x3d27c→0x3d28c 均到 0x31e8 | 不是依据跨芯片同位号推断。0x31e8 原厂符号为 __wrap_em_free_sle_rx_desc |
| IOB | 0x3d168 非零时 0x3d1b4 调 0x3cd80，以 0x3b7f 保留 bit6 并记录，再释放和累计 +158 | 成员前缀 0x0010 支持优先检查非空帧完整性。IOB 路径未见上述专门的 +424 判定，无错误帧长度或 MIC 引擎结果。0x8008 仍分开 |

**复现及范围**　`windows.txt` 列出代码摘要。436 项互通、75 项配套和 Tcl
离线回放通过，见 offline.log。以下命令对原始指令、跳转、镜像段、符号、
两核状态及本轮成员记录分别复验。双向正式交付和正常清退仍按原 FAIL。
不据此更改计数、方向、初始化向量、载荷、接收偏移或保护配置。

```sh
x=artifacts/ws63-audio/hi3372-rx-mask-20261213
(cd "$x" && sha256sum --quiet -c SHA256SUMS)
PYTHONPATH=tools/ws63_audio python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --rx-class | cmp - "$x/path.json"
```

### 2026-12-13 TX_DISPATCH 实装代码与头长

**静态核对通过**　复用 RX_HISTORY 原实装。方格 3442e0983 的 ELF
2f44f471…、bmic 79ff4ed4…、309 4ab3f60cf 的 ELF 33deddea… 和 309 自身
ROM 22d92fbb… 均逐项校验。入口 0x7005d7a6 调 0x7005d878，设 a0=0、
a2=1，随后 0x7005d7aa 调 sle_iso_create_member_connection。0x70137084
保存类型至请求偏移 3，0x7012c934 对类型 1 的显式调用不适用于本次
类型 0。该路径创建成员的调用目标是 0x7011e4a4。不能据此推断保护被关闭。
原厂本地首次排程 0x54b9e 的成功路径在入队前调用 0x54ac4 及 0x3ebc4。
309 的适配安装与初始函数表仍满足先前核对的指令契约，执行后的状态
和收发引擎实际输入没有由这些代码证明。

**头长**　从签名镜像提取段 7 [0x24000,0x7da10)，按半字边界找指向
0x4952c 的普通和压缩直接调用及尾跳候选。逐处复核指令和前驱。
0x52c0e（0x12811 已校验路径）、0x57c6e、0x6ea36 前一条均设置 a0=0。
另一路 0x6b158→0x537f4 中 0x53832 仅 a0=0 才跳到 0x53840，未跳分支
在 0x5383e 已转移到返回路径。四处直接调用均有设置 H=0 的路径。
0x4954a 存入全局字节 0x10c01。H 不为 2、5 时，0x3ba78 填头分支
直接返回。该检查未穷尽间接入口、ROM 或其他写入者。

**实板记录和未知项**　RX_HISTORY 的两次 G 端 H=0 与静态结果一致。
本次没有增加实板、烧写、RF 或源时长。没有确认任一空口头部的唯一
责任层，保持 320 B、原地址对齐及原长度处理。T 非空全拒和双向零回调
仍为 FAIL。后续先区分 309 子链安装时是否按该机 ROM 写入、运行中是否
保持。只允许本机所有者判等，不输出会话保护材料。

**复现**　互通工具 438 项、配套 75 项和 Tcl 夹具通过。旧 RX_LEAD 输出
与封存的 check0.json 字节一致。新证据包清单 SHA-256 为
`6e1dd4c4d6514d45bb1bc0a9daf5034c6337d72c2156ee13cf4a9836dacef304`。

```sh
a=artifacts/ws63-audio
x=$a/hi3372-dispatch-header-audit-20261213
(cd "$x" && sha256sum --quiet -c SHA256SUMS)
PYTHONPATH=tools/ws63_audio python3 -B tools/ws63_audio/hi3372_peer/audit_iob_install.py \
  "$a/hi3372-iob-setter-20261213/session.log" "$a/build-fangge-media-309-b2-map-20261213/ws63-audio.elf" \
  --tx-dispatch-elf "$a/hi3372-icb-lifecycle-20261213/sdk/application.elf" \
  --ws63-rom "$a/rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin" | cmp - "$x/check.json"
```

### 2026-12-13 309 安装核对

**原因**　RX_HISTORY 中 309 的首次非空拒绝早于保护失效通知。原监测
核对了保护使能和同步字，却无法排除安装写入不完整或随后被覆盖。以
d44e12b72 核对的 309 ROM 0x138f1e 和 196 B SED 步长为依据，仅在独立
`--vendor-install-check` 构建中检查本机原有安装值。沿用原密钥、子链
标识和链路变换。没有对现场寄存器做外部读取或复写，没有修改载荷计数。

**边界**　ws63_parent_crypto.c 先核实父连接鉴权、子链身份、代次、所有权、
保护和同步字。安装后、正式发布前及其后合条件的任务复核时，用固定四次
半字比较合成一个布尔结果。中断、过期身份、失效上下文不做这项检查。
不读密钥寄存器，不向上返回差异位置或原值。首次不一致按原因 40 撤销
本地凭据有效性，保留原生所有权，两个底层环境清退前拒绝释放。日志只在
原退休出口汇总，样本数和本板首末时间不能证明逐包状态或两端输入相等。
缺少样本、溢出或无法绑定同一成员时不判一致。两端空口、MIC、正式交付、
数字消费和正常清退继续单列。

**主机**　实际 C 安装、校验及退休代码配合合成 EM、鉴权与 ROM 写入夹具。
覆盖正常、四次逐项遗漏写入、八个字节各一次变化、旧代次、外来句柄、
中断排除、故障防重装和分阶段退休。Clang ASan/UBSan 默认池 1819 项、
另加 `-DAUDIO_POOL_1440=ON` 的 1820 项及构建配置测试 15 项通过。
原配置夹具硬编码八组，新增第九组后第一次
计数断言失败，改按明确列出的配置数校验，保留全部拒绝项。原始输出在
`artifacts/ws63-audio/hi3372-309-install-check-20261213/`，含 server.log 和
second-server.log。此阶段没有新增实板或 RF 结果。

```sh
b=$(mktemp -d)
cmake -S src/application/ws63/ws63_audio -B "$b" -G Ninja -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
cmake --build "$b" -j 10
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir "$b" -j 6 --output-on-failure
PYTHONPATH=tools/ws63_audio python3 -B -m unittest test_device_server_evidence
```

### 2026-12-13 INSTALL_CHECK 固件与单次窗口冻结

* 309 源码 241473bb4，精确命令、输入、汇编和测试见
  `artifacts/ws63-audio/hi3372-309-install-check-20261213/` 下的 build.sh、
  sources.sha256、sdk.sha256、child-install.asm 和测试日志。清单 SHA-256
  `e1993dfd9f029918333e0e33ea830a69492295d566ab7c03e2daaaa2f58ca449`。
  新镜像位于 `build-fangge-media-309-install-check-20261213/`，ELF
  `9cc322af3e794bbea4d893430a574ce6b530add864b9ffdf78a3ba1d46cfa224`，
  签名应用 `4eb5353aa17ad9d33dbd1c50739c883064db0d9b114183d74376158f8c46a378`，
  FWPKG `f323fe15b356c822669b0b18fc18abe4f8caa35827312537cde1f7d85b02e04b`。
  32 项 query 链接核对通过。0x2908cc 和 0x290a18 均直达 0x2901b8，
  以固定循环判等。计数面板独立于 RX 解包，未调整无线或 PCM 参数。
* 脚本在 `hi3372-install-check-window-20261213/`。plan.json SHA-256
  `a27215e971cdee084acb86dbb6f94451fdc4a8d2ffbd00b1512be6448ec2f61e`。
  仅方格 G／309 T 一轮，零重试，零 IQ。400 ms G 先收、320 B／10 ms、
  每向最多 300 帧，30 s 观察时间。仅更新 T 的应用区 [0x230000,0x3c4000)，
  先复核上次故障清退及 309 原像，再核对方格 RXCLASS 后的 39 项空闲记录和
  两份代码标识。保留 G 端原签名镜像和 AP0 观测。预检或整区比对失败即停。
* 新判别只检查 309 归属明确的本机安装。要求同一父代次与子链、一次建立、
  首次一致且后续无差异、无饱和、有任务样本跨度覆盖本机首帧及实际装载。
  不把离散观察解释为连续完好。首个非空拒绝另由本机 RXPD 定位。
  回调、内容、播放、缺失、正常退出和资源退场沿用原判据。
* 主机 438 项互通、75 项配套和 Tcl 通过。首版新增测试覆盖了原测试的局部
  pair 变量，已更名并保留失败日志。此处仅冻结窗口，不表示已写入或收到 PCM。

### 2026-12-13 INSTALL_CHECK 单轮结果

**实装通过，媒体失败。** 使用 241473bb4 的 309 诊断固件和 17f1bf0ff 的
冻结方案与观测器。方格保留 3442e0983 的应用、原签名 bmic 及同一安装。
通过 39 项空闲检查与两份代码身份核对。309 烧录前后对应用区读取
1,654,784 B。原像 SHA-256 为
`789c375ef0262738c56f038d6ee882f686846a89461e3973e75394e714b16341`。
回读逐字节等于上述签名应用 1,654,400 B 与 384 B 尾填充 FF，SHA-256 为
`f3460025fd0d448c373aa4fd5dc6aed06d7dc698c8dfe2b95d20c258c6e5bed4`。
一次 START，零重试。309 保留此诊断固件。无 IQ，CRC 解码及唯一 RF 关联均 0。

**同轮身份**　方格 G 代次 1、连接 1、组 8、标签与槽均 0、句柄 0x00a2。
309 T 父代次 1、子代次 1、子句柄 1。经实际 B0／B2 记录和各端归属映射，
子链标识 0x2883dd，锚点 48840。两次方格观测 H 均为 0，收发保护均开启，
CRC 低 16 位与 309 对应。AP0 跨事件采样，严格的整事件联合检查保持失败。

| 实板边界 | 直接结果 | 判定与限制 |
|---|---|---|
| 309 安装与复核 | 初始 1/1 匹配，任务 106 次无差异，未饱和。TCXO 微秒 8302631 至 9420689，包含首帧生成 8451018 与事件 13 首装载 8453689 | 抽查通过。没有连续读回、对端相等或引擎完整性结论 |
| 309 失败顺序 | 最后任务检查后 16374 µs 出现本地故障 −8，时刻 9437063。停止观察 9467119。后续 −9、原因 20、来源 1 在 9663014 | 这个失效观察晚于 −8 共 225951 µs，无法解释此前首个拒收。未推断真实故障起点 |
| 309 原生接收 | 134 个描述符，43 个合格且全长零。91 个错误含 16 个零长度、事件 4 首见原值 0xa080 且长度字段 1137、74 个长度字段 324 | 1137 超过协商限额 327。事件 49 首见 324，首个原值 0x80d0，掩码 0x8010 共 68 个。另 6 个 0x8008 首见于事件 64。原字段不能证明实际空口长度。未进入 Host |
| 方格接收 | 同成员正常接收计数 11，非空 0，ICB 入口 0。两次可确认历史前缀分别为 4 项 0x0010，以及 8 项 0x0010 和 1 项 0x0008 | 两份前缀重叠，不相加。没有对应错误帧长度，无法同包配对或确认 MIC 原因 |
| 方格发送与清退 | 首末生成跨度 957813 µs，源计划起点至退出 959531 µs。生成 95、受理 94、过期 1。94 笔通过本机 A4，90 个成员完成通知共报 94 笔 | 运行中记账 93，DOWN 后归还 1，故障取消路径、组表空，额度 16。运行中对账和正常退出未通过 |
| 309 发送与清退 | 首末生成跨度 969244 µs，首帧至停止 1016101 µs。提交 98，本机故障快照 97 加在途 1，最终 98 安全退休且均 UNCONFIRMED | 故障停驻，TX/RX 占用 0，额度 2。空口成功或对端交付均无据 |
| 两端业务 | 两向正式回调、有效、数字消费及补零均为 0 | 正式交付失败，无法评估内容质量或时延。正常 STOP／RELEASE 未通过，30 s 仅为观察窗 |

**复核与保全**　根目录下以 `artifacts/ws63-audio/` 为基准。原始
`hi3372-install-check-window-20261213/` 的 252 项 SHA256SUMS 摘要
`99b76bde3f9bac167813219ba36d6358d82dbd8c80d77e9d565481df55ddc02b`。
查看 observe/23121309.uart.bin 第 177、207、219～222、415～417 行、
observed-3372/normal-restart.log、preimage309、readback309 与 review.log。
分析 `hi3372-install-check-report-20261213/` 的 SHA256SUMS 摘要
`449957b8279de50406b59338e3177c47395d80a8d7ee05a077050de72e6c390e`。
独立复算核对 RXPD 字段、回读、额度和前后计数。运行以下离线命令。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
p=tools/ws63_audio/hi3372_peer
python3 -B "$p/iob_control_evidence.py" --install-check | cmp - "$a/hi3372-install-check-report-20261213/paired.json"
python3 -B "$p/iob_control_evidence.py" --member-history | cmp - "$a/hi3372-rx-history-20261213/member-evidence.json"
bash "$a/hi3372-b2-map-install-20261213/test.sh"
```

主机 441 项互通、75 项配套及 Tcl 夹具通过。旧报告逐字节复现。
旧工具固定叙述的先装载后非零错误不适用于事件 4，现按本机事件顺序生成。
本轮首个 324 字段晚于 309 首装载 36 个事件。未将它换算为对端首次带载，
未把签名相似的两端错误或历史故障注入视为同一故障。

### 2026-12-13 方格本机 RX 长度入口

**独立实板读码通过。** d82cef392 的 INSTALL_CHECK 退场记录与方格两处
代码标识一致，309 保持故障停驻。方格单独启动一次，在无成员时短暂停
蓝牙核，核对 4 B ROM 标识与 SDK 界定的 40 B 指令。恢复运行后主核状态
0x0c82，扫描退出、连接 no_match、代次 0。复核 39 项记录与两处代码标识。
没有写入应用、建立 ISO 或发送 PCM，新增源时长、IQ、解码与关联均 0。

**指令证据。** 仍用签名 bmic 79ff4ed4…，原始 session.log SHA-256
`ef427fc6caaa6203acd7cc86563f03a76f8e8efaeb439e555a7e417a5e225dbe`。
SDK `evt_task_gle_get_rx_length` 在 [0xaeebe,0xaeee6)，指令 SHA-256
`ea762566b2a3adf3e0d4e76aff18c7a6719a2caca247839dcbb4568ec47b1efd`。
0x3d0a2 的成员接收路径与该函数都通过 0x95c 的偏移量和 72 B 步长索引
接收描述符。0x3d162 取状态后分流。合格分支 0x3d22c 调用长度函数，
从 RXPD+26 半字取低 13 位，零值直接返回。非零时 0xaeeda 调
`encrypt_is_rx_mic_en`，启用才减 4，结果按无符号半字返回。小于 4 的
非零字段不应作为有效容量。该函数没有确认完整 SDU 或空口真实性的职责。

**第一处观测缺口。** 对非 bit0 且命中 0x3b3f 的错误，0x3d1b0 仍持有
该成员、描述符地址与索引，0x3d1b4 进入掩码历史，随后清退。这里没有
调用合格分支的长度函数，也没有把这一笔长度存入成员 +428。已有 G 记录
无法区分该类错误的原始长度，不能在错误路径上仿照合格路径扣除 4 B。
后续若单次命中释放前的原厂分支，单独记录成员、状态与长度原字段，
明确停核扰动。保留原交换、参数、时限和保护要求。

**复现。** `artifacts/ws63-audio/hi3372-rx-length-20261213/` 已保留
plan.txt、frozen.sha256、代码回显、0xaeebe.asm、前后快照和 path.json。
193 项 SHA256SUMS 摘要
`8399eda86377d39a4a834707406ea7e66044f5f37bfeff48b776d42f2755e9ef`。
下列命令只重放。主机互通 443 项、配套 75 项和 Tcl 通过，原 RXCLASS 与
INSTALL_CHECK 离线结果逐字节一致。本项未进行新的双端媒体试验。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-rx-length-20261213
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --rx-length | cmp - "$d/path.json"
```

### 2026-12-13 RX_REJECT 冻结条件

问题为方格 G 原厂非 bit0 拒收分支看到的长度字段是否为零、324 或其他值。
仅取首次满足原厂谓词的现场，不以预期长度挑包。程序指令 0x3d168 条件跳转
未取时到达 0x3d16a，a2 保留对状态的第二次读取与 0x3b3f 掩码相与的结果。
此处比 0x3d1b0 更早，便于将第二次判定和 s3 初读原值比对。只在本次停核
期间用 s0、s1、s2 核对成员、RXPD 及槽索引。实际指针需匹配偏移表与步长。
两次读取 RXPD +2、+18 和 +26，前后所有者必须一致。只保存控制和同步字、
成员计数、调度与原始描述符字段。没有载荷读取，错误长度不扣 MIC。

输入目录 `artifacts/ws63-audio/hi3372-rx-reject-window-20261213/`。
plan.json 的 SHA-256 为 `3d15a9aedddac972a0575ee825c99ff31a1ebe27be0aa2c4977e862ceb1ccbde`。
方格 G 3442e0983、309 T 241473bb4 均沿用现有镜像，先回读 309 完整
应用区，再核对方格 RXLENGTH 后 39 项静止记录及代码标识。两端各启动一次，
30 s 观察，不重试，零 IQ。原参数、保护和 400 ms 先收不变。首个拒收
或 10 s 停点等待到期即结束取样。判据要求唯一命中、原厂状态两读、上下文
和恢复见证。若未命中，保留失败，不推测错误长度。诊断可能改变后续空口
与退出时序，单独核对退场，不能作为正常双向媒体或性能验收。

前四轮 RX_LEAD、TX_DISPATCH、RX_HISTORY、INSTALL_CHECK 的 309 在线连接
标记与同一主机的 G 观察启动相隔约 5271～5394 ms。沿用原厂早期停点路径的
3100 ms 准备时刻，仅作观察调度。主机互通测试 448 项、配套 75 项及两种
Tcl 解释器夹具通过，见同级 hi3372-rx-reject-precheck-20261213。未据此
判断硬件已命中，未改动早期 AP0 窗口的判据。

**AP1 预检纠正。** aaa0876dc 的 run.exit=1 和 run.log 保留。309 AP1
在运行态读取 [0x230000,0x3c4000) 已成功，1,654,784 B 与上一次完整映像
逐字节相同，SHA-256 为
`f3460025fd0d448c373aa4fd5dc6aed06d7dc698c8dfe2b95d20c258c6e5bed4`。
观测窗口新增后校验函数按窗口名单错误地选了旧范围 0x193000，拒绝了
真实的 0x194000 命令。当时没有启动方格、309 或采集。新增回归先重现
错误，再用已验证的原部署选取应读长度。仍校验本次唯一路径、随机标记、
板号、前后运行状态和完整字节，不能用旧部署的读回代替本次读回。
新增测试仍拒绝短读及错误窗口。原始 readback309/result.json SHA-256
`f01476360886fe8257896f5308d4588de53e6ff594e72fb0b62f51d1ae33a773`。
离线 448 项、75 项及 Tcl 通过。保留原冻结清单，限定这两个脚本文件的
变更后从方格空闲复核继续，首轮仍只允许启动一次，未重新读取 AP1。

### 2026-12-13 RX_REJECT 结果与首次非空字段

**实板取证通过，媒体及正常退出失败。** 冻结版本 aaa0876dc，校验纠正
f095db8e6。未换固件。G 源码 3442e0983，T 源码 241473bb4。签名应用
SHA-256 分别为 `87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980`
和 `4eb5353aa17ad9d33dbd1c50739c883064db0d9b114183d74376158f8c46a378`。
ELF、T 包、原厂 Controller 及 AP1 身份见本轮 plan.json。首个预检失败后
仍仅使用一次启动，两端各一轮，零重试、零 IQ。30 s 为观察窗口。

* 认证父连接下同组 8、标签 0、成员槽 0。方格 G 连接 1、成员 0xa2，
  原厂配组、标签、创建、两条路径安装、OPEN、START 均有独立记录。
  T 父代次 1、ACB 0、子代次 1、句柄 1，B2 instant 49000，组周期 80。
  以 B0/B2、成员分配、首图及读回校验关联，未把两端本地句柄当同一号。
* G 在 0x3d16a 取得同一成员、索引 7、RXPD 0x59817900 两读一致。
  原始状态 0x8090，拒收掩码 0x0010，低 13 位原始长度 324。该错误分支
  不走合格包扣长。此前原生合格 12 次，合格非空 0，bit0 错误 1。
  事件 13，排程 50040，原始 tick 50052。停点读取 415 ms，后续超时、
  清退和发送节奏可能受影响。首个错误判定在停点前，未证明 MIC 或 IV 根因。
* 子 ID 0x04dd92 重算同步字 0x31c753d6 与两端读回一致。T 首次装载
  ticket 1、本地 packet 14、wire 13，事件 13。P₀=26350，F=D=26352，
  业务 320 B，TXPD 7984，+24 为 324。原厂 START 返回时头两读均为 7984。
  排程满足 49000 + 13 × 80 = 50040，排程和原始长度一致。实际射频方向、
  唯一包、解密有效长度、封装和完整性结论证据不足。同包关联数为 0。
* G 生成 13、SDK 受理 12，源门 335594 µs，首末生成跨度 299218 µs。
  T 生成并提交 11，首末跨度 99191 µs，首次生成至观察停止 2943846 µs
  包含停顿。T 23 个 RXPD，13 个合格零长度、10 个 bit0 零长度错误。
  G/T 正式回调、消费、补零各 0/0，无成功交付。未作跨时钟相减。
* T CHILD_SETUP 安装 1 次、任务样本 19 次无差异。fault −7，原生提交 11、
  编程 10、返回 10、未编程取消计数 1、收集 11，公开结果 UNCONFIRMED 9、
  取消 2。池已空、credit 2，PARENT_AUTH_RETIRED 为 −9。保留原严格要求
  全量装载的 fault_tx_final.accounted=false，不能逐 ticket 归因或计正常释放。
* G DOWN 原因 16。PSN 0…9、29、30 的 Host 和 HCI 分派均返回，仅前 11 个
  下交 A4。PSN 30 进入、返回时均已 DOWN，成员状态 0、连接已撤、pending 0、
  credit 16。成员 8 次完成通知共 11，DOWN 前应用 4，之后 7 次冲突均观察
  到归还。DOWN 时 pending/credit 为 7/9，末次为 0/16。两路径有取消标记，
  phase 7、removes 0、host_clear 0、组计数 [1,0]。保留隔离。观测支持
  最后一笔停在本机分派层，不能补造第 12 个 Controller 完成或宣告 RELEASE。

原始证据在 `artifacts/ws63-audio/hi3372-rx-reject-window-20261213/`，212 项
清单 SHA-256 `8741dd1642299306f1c189eb77a6a2501242e30f70dd09c39ba716512b197b96`。
读取 observe/23121309.uart.bin、observed-3372/rejection.log 及 39 份记录。
同级 hi3372-rx-reject-evidence-20261213/frozen-result.json SHA-256 为
`323963bb3482790b79e6da4b9b0634dfc43a63a3c31f31659eae96fa33aa1217`。
frozen-tests.log 记录 450 项、75 项及 Tcl 通过。离线复核命令如下。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
p=tools/ws63_audio/hi3372_peer
python3 -B "$p/rx_reject.py" --review | cmp - artifacts/ws63-audio/hi3372-rx-reject-evidence-20261213/frozen-result.json
python3 -B -m unittest test_rx_reject
```

### 2026-12-13 方格本地消息归还的版本证据

基于 90f35b9f5 封存结果。原厂 libbth_gle.a 为 b770a1dc…，使用已实装
TX_DISPATCH 的 ELF `2f44f471ab6c592c2014a4b1740eca940414c8261da9d23cb434fe221b34bd70`。
静态核对原始指令及相应符号，命令见 tools/ws63_audio/hi3372_peer/sdu/README.md。

* 0x70120552 消费 HCI 消息，+6 保存原指针到 s2。0x7011ab10 从组 +16 起
  按 6 B 成员行查找。单播成员缺失或状态字节不为 6 时，0x70120596 或
  0x7012059a 跳到 0x701205aa，经日志分支汇合，不进入 0x701205a6。
* 进入分片发送后也有额度和长度拒绝分支。0x70120654 通过 0x7011ffc8 调用
  本候选 A4 包装器，之后 0x70120658 扣额度、0x70120666 增加 pending。
  因此只凭未进入 A4 不能确定是哪条拒绝分支。
* 所有正常返回的路径在 0x701205ba 使用原消息指针，0x701205be 经 0x7011ff34
  转到 btos_free 0x700de670，非空指针经 0x700de6b4/0x700de6b8 到 SDK
  的 osal_kfree 0x21370。后者为低地址接口，本次没有读取内部堆实现。
  据此可判定在该版本的 HCI 包装器返回点，SDK 对入站消息的本地持有已经结束。
  既不能证明底层还在途的 A4 已归还，也不能给完成事件分配 PSN。
* RX_REJECT 的 PSN 30 已返回，未下交 A4，DOWN 的状态 0 支持上述拒绝解释。
  进入包装器的采样与实际条件指令有时间间隔，缺少分支停点。保留原组未清退
  的 FAIL，后续需把这类本地取消与真正下交的集合分开校验。绝不增加模拟完成。

新增签名前检查和离线故障样本，改动成员分支、原指针、pending、A4 或释放
目标均被拒绝。451 项、75 项及 Tcl 通过。没有重新构建、操作板或采样。
`artifacts/ws63-audio/hi3372-host-return-20261213/` 的 SHA256SUMS 摘要为
`365a8cfd5fdbdcc8bcc21beb1e1f0eec1d35bff3338c930998e43d237bec1013`。

### 2026-12-13 单笔本地取消的故障清退候选

**实现与约束。** 以 db3ea55bd 的 Host 消费者复核为基础。新增显式构建参数
`--retire-host-drop`，不改变历史版本。peer_local_audio.c 在 AS 任务停止产生
且借用归还后核对原 SDK 受理位图。peer_iso_group.c 在同一 IRQ 锁、同一个父连接、
组及成员上比较两级分派、HCI 返回、A4 调用及 A4 返回。仅容许最高 PSN 一笔
发生在 DOWN 后、状态 0、连接已撤、pending 0、额度完整的本地返回。之前下交
必须非空且全部命令返回成功，不允许跨代、重复、位图冲突、迟交 A4、缺完成
或额度不足。只有真实 A4 数量进入原有完成、DOWN 后逐次归还及余额复核。
没有改动 SDK、对外完成值、credit 或回调。删除请求前后都复核，故障路径
仍返回失败。完整 0x2804 和 Host 移除见证才允许标记故障删组，禁止复用原路径。

**主机验证。** Clang ASan/UBSan 运行真实 C 包装器和清退代码，SDK 分派、释放、
完成和移除用夹具。按 RX_REJECT 的 PSN 0…9、29、30 和 4+7 归还次序重放。
对照维持 phase 7，候选仅发一次删除，原分派及 A4 两份导出内容逐字节不变。
缺任一关键证据拒绝移除。paths.log、control.log、regression.log 已保存，
452 项 Python、配套 75 项及 Tcl 通过。

**SDK。** 首次 build.stdout 记录签名前核验失败。inspect/link-rejected/
保存同因重现的未签名 ELF，parent_locked 经具体跳板调用鉴权，共用额度复核
未内联。新版检查追到真实目的地址并验证移除前后的调用，错目的及重复样本均
拒绝。candidate 和 compact 的签名映像超出原窗口 80 B 和 96 B，均未部署。
复用同一受锁的 owner 静止复核后，shared 的签名应用长 1204208 B，
[0x2d000,0x153000) 内最后 16 B 与原备份一致，无需扩区。SHA-256 如下。

| 对象 | 摘要 |
|---|---|
| shared/application.elf | `57b6eba65f86a6313983c77bf7d274702d05a69c167899e070bc3a64a1e901c7` |
| shared/application_signed.bin | `75a094b20e90df48d1933c166d14ba192cb5aaccb4962943eff7264508e4c9a3` |
| 预期应用区 | `b2730bf47636878380b5696c2eccd8399d8b1a5d717be7c1715e1656739c9278` |
| shared/dispatch-link.json | `130e4bd783fbde963738601e76dd001dce0b6d178f04e8b8e2ab0e840f85a7ca` |

证据包 `artifacts/ws63-audio/hi3372-terminal-host-cancel-20261213/`，
SHA256SUMS 摘要 `193bfaede4b4481eacad9e2b4ebceeb2b426601e5f08f9a303739cc3690e4926`。
复现见工具 README，执行 shared.sh 时需使用新输出目录。此节点没有烧录、
设备复位、媒体轮次或 IQ。RX_REJECT 原 FAIL 仍在。未验证实际故障删除，
也没有处理非空原生错误。

### 2026-12-13　方格 HOST_CANCEL 安装准备

候选源码 `10d836887`，只选 shared。上轮 RX_REJECT 硬件留存的 39 份数据经
方格 AP0 只读复核逐字节相同，ACPU 和 bmic 身份匹配，退出时主核运行。
父连接和成员已断开，成员 0x00a2 的 host_clear=0，组仍 phase=7，
removes=0。故障后没有自行清退。后续 PMU 隔离不计作原轮释放。

证据根目录 `artifacts/ws63-audio/hi3372-terminal-host-preflight-20261213/`。
`parked.sh`、`current/`、`parked.log` 为读回。离线 `package.sh`、
`package-audit.json` 绑定前像 f25f2385…、新整区 b2730bf4…，
[0x2d000,0x153000) 294 扇区，尾 16 B 原样保留。安装包 SHA-256
`092cfcfaaf26df5d22fcec2de330954124faf0ec0ae3a4e35f032879e23716bf`，
恢复包 `4e0a1c7b155cdc6863dfa7d0478827f0817f5f8c5af651e67871676ba603311e`。
ELF/map 与 Tcl 逐对象比较，39 份中 13 份移位。初次测试 `tool-tests.log`
发现普通 radio 误配和记录数落入旧默认值。登记专用镜像后
`tool-tests-registered.log` 的 454+75 项及 Tcl 回放通过。
本节点没有烧录或启动新媒体，恢复包未实装。此前故障、首个非空包的
双向拒绝和零正式交付保留，禁止把本地取消计入 Controller 完成。

### HOST_CANCEL 实板窗口冻结（2026-12-13，执行前）

工件 `artifacts/ws63-audio/hi3372-terminal-host-window-20261213/`，plan.json
SHA-256 `aaeeef52d0ac754492dec8cd7491e5bb2d7e0725b316593de9e94f1dc583d309`。
应用源码 G `10d836887`、T `241473bb4`，部署工具基点 `57e307d37`。
G 仅重写 ACPU 上述同范围，先核 TX_DISPATCH 的 39 份断开记录、双核版本、
原整区和恢复包。309 保持 INSTALL_CHECK，先核新 AP1 回读。前次 T
11 提交、10 装载和归还、1 装载前取消、11 取走及零占用只用于本次隔离。
沿用旧全装载判据的 FAIL。G 旧组仍 phase 7，冷启动只隔离旧组。

固定方格 G、309 T，官方 bmic、2 MHz GFSK，320 B/10 ms，
G 先收 400 ms，每侧名义 300 帧。正常 START 一轮，零重试，30 秒观测。
不改缓存、r1、2 ms、credit、时隙或安全处理。没有活动 AP2 停点或 IQ。
先按真实广播标记启动，后取留存。独立检查以下项目。

* 确认同一父代次、组和成员的安装、路径和 START。按两端实际产生记录
  分开报告源跨度、正式回调、内容、消费、补零、取消和未定位缺口。
* 若出现断开后本地 HCI 返回且未下交 A4，核对 SDK 到 Host 到 HCI 返回集合、
  唯一末帧、销毁与真实下交计数，完成通知只覆盖实际 A4。按同一成员额度、
  实际 0x2804 完成、组释放及本地对象判定故障清退。未触发则保持未验证。
* 正常 STOP/RELEASE、内容和双向播放独立验收，故障清退不计正常释放。
  不把断开前后相近时间当作跨板同包，正常启动不重放 RX_REJECT 停点。
* 门禁回放见前述 preflight 目录 `tool-tests-window.log`，456+75 和 Tcl 通过。
  此冻结记录未声称候选已写入或互通通过。

### 2026-12-13 HOST_CANCEL 实板结果（FAIL，已封存）

部署与窗口冻结 `5ad834530`，应用源码 G `10d836887` / T `241473bb4`。
相对于 `artifacts/ws63-audio/` 的三个目录及各自 SHA256SUMS 的 SHA-256 如下。

|目录|清单摘要|
|---|---|
|hi3372-terminal-host-preflight-20261213|bc85b3954649e37bf2b6d4e99244ffa35f286de95cc77572458da7524ba8d448|
|hi3372-terminal-host-window-20261213|904b6ae07e95d693983b5612f782a29b10ca8872324a9083e7b9abc7ae30a58d|
|hi3372-terminal-host-audit-20261213|fb2fae5b7d1224788b38f183d61b311ce86c9a422cf50b585f65d1dfb7620d1f|

* **部署通过**。窗口 `readback309/` 只读复核 1,654,784 B，前后运行，
  [0x230000,0x3c4000) `f3460025fd0d448c373aa4fd5dc6aed06d7dc698c8dfe2b95d20c258c6e5bed4`。
  `preflight3372/` 在写入前再证断开且 39 份记录与原失败一致。方格 PMU
  复位 `ram-loader/pmu.log` 保留 debug release failed，退出 1。
  没有重发复位。按既有流程 P2 独立确认 loader 30720 B、5a a5。
  `flash3372/events.jsonl` 先核尾扇区和全前像，后写入并读回
  [0x2d000,0x153000) 1,204,224 B，逐字节相同。新整区
  `b2730bf47636878380b5696c2eccd8399d8b1a5d717be7c1715e1656739c9278`，
  保留原尾 16 B。见 `readback3372-verified.json`、`first-boot/`、
  `hi3372-boot-records/`。双核身份匹配，35 份业务对象初始为空。
* **正常 OPEN 和 START 通过**。原始 `observe/23121309.uart.bin`、
  `observed-3372/`、双方 reset 和 P2 回执。双方各一次普通启动，
  无活动断点、无 IQ、零重试。同一受保护父事务 G 代次 1 连接 1，
  外部组 8、标签 0、槽 0、成员 0x00a2，T ACB 0、子句柄 1。
  B2 instant=52040，PID=d0685d。0x2811 状态 0、1 个成员，双路径
  set_tx/set_rx、首图、真实读回及双向 START 成功。G 延后 400 ms
  发送，不能用两板时钟差判定单向延迟。T 本机判等 1+107 个观测点，
  不代表 G 引擎输入或空口身份。
* **双向交付失败**。30 s 是观察窗口，G 实际产生及受理 94，
  首末帧跨度 930281 µs，源范围 956625 µs。T 产生及提交 99，
  跨度 979819 µs，首帧至故障停止观测 1021235 µs。
  两端正式回调、有效交付、消费、补零均为 0。无有效样本评价内容
  或时延，不能将未交付全数归为空口丢失。
* **第一个可证断点**。T 原生 135 个描述符，合格 43 个全零长，92 个
  掩码拒绝。按 (状态签名, raw11) 汇总为 (8001,0) 18、(8010,324) 68、
  (8008,324) 6。首个 324 桶在事件 49，首样原始 0x80d0，另一桶事件 60
  原始 0x80c8。后续只比较掩码与长度，不能将桶内每个包按首次样本命名。
  入队为 0。T 事件 13～16 在原生开始后的观察点均选中本笔 7984，
  P₀=26350、F=D=26352，业务 320，TXPD 长度 324。没有空口唯一对应。
* **故障退场分账**。G 的 SDK、Host、HCI 返回、A4 进入和返回均为 94，
  成员 90 次完成事件覆盖 94 笔。DOWN 前 93，之后 1，pending 1→0，
  credit 15→16。0x2804 帧 a10428010008 一次，DLI 与 Host 完成均为
  0428010008，状态 0、同组 8，组计数归零、链表空。两路径取消，
  phase=8，host_clear=0，路径未正常退役。**新增单笔本地取消分支未触发**。
  T 结束快照仍占用 2 笔，故障最终 99 笔均 UNCONFIRMED，99 笔装载、
  归还及取走，最终 TXPD、缓冲、队列归零，credit 恢复 2。
  END 的 tx_error=97 保留。未获正常 STOP/RELEASE 或可复用证明。
* **独立校验**。命令见工具 README。报告 `paired.json` SHA-256
  `6caa01c4621a3418009d9a4a71e160af03b7a2574aaa6b871f4a3a009a722a1c`，
  退出 1。共享回放对 RX_REJECT 保持字节相同，原 PSN30 单笔本地取消
  只解释 12→11 差额，不补发完成，也不追认 phase 7。459+75 测试和
  Tcl 回放通过。实板验收保持 FAIL，RF、CRC 解码以及唯一关联数均为 0。

### 2026-12-13　GROUP_INSTALL 方格候选与通过条件

双向非空收包的首个共同失败层仍是原生描述符。b8a0b1c87 的 309 复核已覆盖
首次装载和活动段。G 端现有静态证据只说明原厂 0x54ac4 准备过父链已装字段。
本次只区分在任务观测点该关系是否仍成立。原 B0/B2、空 ISO、B4、标准
0x0022、旧失败和单次 IQ 额度均不重开。

* **规范与推导**　T/XS 10002 V2.2.0 §9.3.1.3，若同一基础值用于两条 FT1，
  各按各自同步字变换一次，则两者差异只在低 32 位且等于两同步字之差
  （按位异或）。只在两个公开同步字不同、双方保护位齐备时比较。原厂
  bmic 79ff4ed4… 的准备路径和 ROM 半字写入位置见本文件 RX_LEAD 核对。
  两个安装输入相同、符合该推导或其他关系分别记录。实际引擎是否再次
  变换、跨端一致性、空口认证结果均不由此判定。
* **软件**　peer_local_audio.c 的单一 AS 任务在先收起始、中段和本地
  第 1、32 次受理后各检查一次。复用 live_map.tcl 的板级成员归属条件，
  再核对应用代次、父 1、组 8、槽 0、成员 0xa2、双路径、两处指令标识、
  SED 位置、保护位、同步字、H、事件和双读的 39 位收发基准。SDK 的
  middleware/chips/socmn2/dfx/diag_adapt_cmd_mem.c 列出 BRAM 和 BT_SUB_AHB
  映射，映射本身不能保证任意时刻有效。前后不稳、全零或全一、身份
  变化均留缺证，不重取，不调整运行状态。不在 IRQ 执行或在线输出。
* **构建与主机**　产物目录 artifacts/ws63-audio/hi3372-group-install-20261213，
  清单 SHA-256 f08b93410e28341490a40e32a5df4ec8513287960dde0d936e05d2f92bdcf787。
  复现用 checked.sh 更换输出目录，validation.sh 传入新目录。
  sdk/ 是中间构建，实际候选为 checked/。ELF SHA-256
  65272b29b05e5b116f2753a2d98c74c776f808a9cf8cb90bf7605c3d002bd909，
  签名 1205392 B，SHA-256
  c74fb3a7fc508464521943919fb40d9a5f22709018e9ef093798882dff853658。
  linked-install.asm 的 0x700606fa 四轮各两次 lhu 只取父子 SED
  +54/+56/+58/+60，无密钥读取、输入落栈或外部调用。dispatch-link.json
  复核原 A4 路径。合成字段、异步控制和路径 ASan/UBSan、459+75 项离线
  测试及 Tcl 回放通过。本提交无新板测，原故障和正式回调判据不变。

### 2026-12-13　GROUP_INSTALL 离线安装与回退核对

4f7dd8309 的 checked 签名比原窗口大 1168 B。原始 ACPU 备份长 1966080 B，
SHA-256 aab3cb4e403647cfce854482d110534a2c6dfea3a47728d8bb31c66c60fa37a6。
沿用原 P2 下载器，只扩一个应用扇区至 [0x2d000,0x154000)，共 1208320 B。
原读回的最后 16 B 属于上版还原内容。候选尾部保留 2928 B。工具在写前需
实读新增扇区和完整旧区，离线预期不能代替这两次读取。

在 artifacts/ws63-audio/hi3372-group-install-preflight-20261213 下，
derive.py 从备份和实装读回计算范围与哈希，package.sh 为 prepare 命令
（复现需另选空输出），pair.py 分别解包比对安装与回退，使用
PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer。
pinned-tests.log 的 44 项离线通过，含额外扇区、短读、拒绝和回退。
安装 FWPKG fc81dc40a47515bddc0f2b27d8f81226491b5c0bb7b44f7736c097d217bad214，
全区预期 a8ac941302d028a78eda75cee80a24e8f1c37c3d5e34ac7491e95162952156f3。
回退 FWPKG d27623ec1ecb06387ea6ac45ac4fa2d412f8389966ed20f03e74f51ace7cec8c，
全区预期 6071822c0200d717a2f5f64adcc0d62b9beffbd189f9b7a88cce3319b9491694。
本步未操作板子。

### 2026-12-13　GROUP_INSTALL 窗口冻结

退场复核及工具预检包 hi3372-group-install-preflight-20261213/，
SHA256SUMS 摘要 abaed446841798121ab7cb9b2615cf29c5be9154b935ae57c5c60ee254e7edae。
实板仅独立短暂停读 G，39 项与原 HOST_CANCEL 退场及两个核的标识相同。
G 已断开且故障删组、两路径隔离，T 已退休。未将其计为正常 RELEASE。
留存 observer-tests.log 中未登记新布局的断言失败，精确登记 40 项后
layout-tests.log 为 463+75 及 Tcl 全通过。真实 ELF、map、Tcl 地址及对象
大小相符，新增 0x6000acc0 记录。未启动新媒体源。

* 唯一目录 artifacts/ws63-audio/hi3372-group-install-window-20261213/，
  plan.json SHA-256 f521c623673b77d935da497b68ce8784524ce802f0ea0af20b766e9a173b29c2。
  4f7dd8309 的方格 G，16a5e5795 固定包，309 T 复用 241473bb4。
  先复核 T 应用区，G 在安装前再确认同一已断开现场。只有在新旧整区、
  独立扩展扇区、签名、正常启动及清空的诊断对象全匹配后才启动链路。
* 仅一轮正常受保护 OPEN、双路径及 START。保持 320 B/10 ms、先收 400 ms、
  每端计划 300 帧、30 s 观察。无 E310、无停点、无故障注入、无重试。
  启动失败、信任条件失效、正常结束或观察截止均停止本轮，不补轮。
* 要求同一会话、组及真实成员，四个任务检查点依次为受理 0/0/1/32，
  保护、身份、同步字、H、事件和双读计数可复核。缺一保留缺证。
  双端应用有效回调、逐帧内容、实际消费、补零、正常停止释放及资源分账
  仍独立验收。匹配关系不代替正式交付，未采 IQ 不对空口归包。

### 2026-12-13　GROUP_INSTALL 实装与一次正常 START

**正式交付失败。** 固件 4f7dd8309 与 241473bb4，下载器约束 16a5e5795，
窗口 fe0ef863e。没有第二次尝试。板端标识、脚本、下载器、全部原始 UART、
40 份记录及读回在 artifacts/ws63-audio/hi3372-group-install-window-20261213
（W），332 文件，SHA256SUMS 的 SHA-256
cce0007bd3bb43c0d7c4b61040d2619468e2fdaa83f32bca9d2c2dc8a63823e2。
实际执行 read-only.sh、prepare-deployment.sh、deploy-once.sh、
observe-once.sh。仅作留档，脚本含板端操作与一次性约束。

* 309 AP1 只读 1654784 B，f3460025…e5bed4，与前次实装全同。
  方格先重查旧现场、独立扩展扇区及完整旧区，再经 P2 安装及全区读回。
  295 个扇区共 1208320 B 与预期 a8ac9413…2156f3 完全一致，保留 2928 B，
  ACPU/bmic 标识相符，首次正常启动 40 份记录齐备，36 个未使用对象清空。
  见 readback3372-verified.json、flash3372/events.jsonl 和 verified-pack/。
* W/observe/23121309.uart.bin 的 SHA-256
  0f82cdef25e60835380287c0e021eef6dce1eb9e7a860d6afb7e005b64179b2d，
  W/observed-3372/install-check.bin 的 SHA-256
  02fb7078d8894b5ac2ac001a3b5989e63455358aa33709b0bfe5c72188ece2fd。
  独立绑定 G 父 1、T 父 0、组 8、标签及槽 0、G 成员 0xa2，
  B2 instant 52920、子 ID 0x485516、双向路径和 START。子同步字
  0x68f571c6 与公开 ID 重算及 T PHY_OBSERVE 一致，G 父为 0x6b0b39e6。
* G AS 任务实际四次观察如下，均为同一成员，头长 H=0，双向保护位齐备。
  时间只在 G 本机计算，包含任务抢占。未读密钥，无原始保护输入记录。

| G 受理数 | 事件前后 | TX / RX 基准 | 本机耗时 µs | G 两个已装输入关系 |
|---:|---:|---:|---:|---|
| 0 | 10 / 10 | 10 / 10 | 343 | 相同 |
| 0 | 29 / 29 | 29 / 29 | 219 | 相同 |
| 1 | 48 / 48 | 48 / 48 | 250 | 相同 |
| 32 | 78 / 78 | 78 / 78 | 343 | 相同 |

**差异及界限。** T 安装匹配 1/1，后续 106 个本地检查点均匹配其按子同步字
调整的设置。G 的观测值关系与签名 bmic 首次准备路径相符，在上述共同基础值
和两条 FT1 假设下与逐链变换关系不符。这是安装边界差异。未比较跨板原始
输入，未证明最终引擎再处理、MIC 错误或其唯一根因。不得以复制父配置、关闭
保护、改活动计数或在 PCM 增删头作为判别。后续核查原厂单播首次排程前
正式配置路径和匹配发行件。编解码及其他拓扑不扩展。

| 项目 | 实板观测与判定 |
|---|---|
| 发生器 | G 95 生成、94 受理、1 次 SDK 拒绝，另 1 个周期过期。首末生成 955313 µs，源计划起点至退出 957625 µs。T 98 生成并提交，首末生成 969845 µs，首帧至观察停止 1018797 µs。未达到各 300 帧，30 s 是捕获窗口 |
| 接收 | T 135 个描述符中 43 合格全空，92 被拒。14 个 0x8001 长度字段 0，69 个 0x8010 和 9 个 0x8008 长度字段 324。首次后两类为事件 49、58，原始状态 0x80d0、0x80c8。不可逐包归因为 MIC、Host 迟到或无线丢失 |
| 交付与播放 | G/T 正式回调 0/0、有效 0/0、消费 0/0、补零 0/0。无有效内容样本，未建立可评价播放轴，重复及差错统计为 0 不代表正确性通过。新增 IQ、CRC 解码和唯一 RF 对应均 0 |
| 清退 | G 94 笔 A4，对账包含 DOWN 后归还 1 笔，最终 16 credit、pending=0，同组故障删除，路径仍隔离。本地取消未触发。T 首个故障快照 97，最终 98 笔 UNCONFIRMED，全部归还、空池、2 credit。无正常 STOP/RELEASE 或重用证明 |

离线重放使用 `bash artifacts/ws63-audio/hi3372-group-install-audit-20261213/replay.sh`。
同目录 paired.json 的 SHA-256
2aa285134f06a14360f2e6226fb77e2f891dc50879585aea817a2e715663abf9，
业务判据退出 1。467+75 项及 Tcl 通过。HOST_CANCEL、RX_REJECT 旧结果未变。

### 2026-12-13　GROUP_INSTALL 单播配置与本机配套镜像核对

在 fedd74b62 上复核上一节的同一对 G/T，未新增实板、RF 或构建。
封存目录 `artifacts/ws63-audio/hi3372-group-config-20261213/`，清单
SHA-256 7298428977429fb632d87ee94bf5813fd5cc11950178ae4b31c708afd17ba449。
运行 `bash "$dir/check.sh" | cmp - "$dir/pair.json"` 和
`bash "$dir/command-record.sh" | cmp - "$dir/journal.json"`，dir 指向上述目录。
前者使用两端实际 ELF、固定 309 ROM 和此前同签名 bmic 对应的五个 ROM 代码窗口。
后者核对原始实验的完整清单，读取 516 B 成员记录，不输出安全命令内容。

| 证据类型 | 条件与直接结果 | 使用边界 |
|---|---|---|
| 实板留存复核 | 原始 observed-3372/native-member-hci.bin 的 SHA-256 为 f7a753983df1187637488a188e347fb2661eb57d3978eb7de14decaa16bc2688。代次 1、父 1、组 8、成员 0xa2，13/24 条、无溢出。0x280f 和 0x2812 原厂状态均为 0，之后有 UP、DOWN。未记录 0x9c28 或 0x1c28 | 仅限该成员观测入口和时间范围 |
| G Host 实装 ELF 65272b29… | 0x7005d792 准备类型 0 并调用 0x701376d0。0x7012cf9c 读取请求 +3，类型不等于 1 就绕过 0x7012d014→0x7011ed88 的 27 B 构造器。类型 0 走 0x7011eaf0 创建 | 没有证据支持将另一种组的显式使能搬到单播 |
| bmic 原始分派表 | 0x74ea0 的 0x1c28 在族 7，owner 0xc2、长度 27。0x7506c 同号条目在族 10，owner 0x5e、长度 5。0x78a74/0x78a9c/0x78afc 的 0x11c28 指向 0x5709c，其 0x5143c 查询要求 SED 类型 11 | 分派端点分开核对。未证明 27 B 命令直接进入该动作。Host 组类型、命令族、SED 类型分开解释 |
| 签名镜像与 ROM | bmic 79ff4ed4… 的 0x54b9e→0x54ac4，microphone standard c970f914… 及 XTS 588818a1… 的 0x55b0a→0x55a30。218 B 准备函数除四处调用重定位外逐字节相同，三个后续调用目标同为 0x970d2、0x970b8、0x9709e，均在排程入队前执行 | 核对 VMA 与文件偏移，XTS 加载基址多 0x40000。实读 ROM 仅覆盖原 bmic，其他两份只核符号和调用目标，不推荐跨板换装 |
| T 实装 ELF 9cc322af… | 0x3494ec 初始化后，0x282a66→0x2906cc 所有者安装，0x29083e 循环调整，0x29085e→0x138e8a。随后 0x282a9e 才进入原厂任务创建。初始表两路汇合至 0x138f1e | 保留与运行时 106 次检查的区别，静态表无法保证硬件引擎最终输入 |

SDK 星闪 API 指南 §2.2.1.1、`ssf_config.h` 的 AS 配置项为编解码能力、
位置和能力数。1.1.10.152 TWS 版本说明 §5.7.1 提到连接和音频稳定性优化，
没有指出单播逐链输入开关。文件身份见 documents.sha256。以上核查不能排除
其他正式接口或新发行件。未改写保护、活动计数、调度或签名镜像。

主机 469+75 项和 Tcl 通过。GROUP_INSTALL、HOST_CANCEL、RX_REJECT 原始结果
逐字节相同。后续以真实首次带载为准，继续区分 SED 准备差异、引擎实际行为、
原生状态和正式交付。不能将 0x8010 直接命名为 MIC 失败。

### 2026-12-13　309 T 同一代次的父子链本机核对

此前 G 的四条记录读取两个主同步字，T 的 106 条只核对子安装。T 旧实装
9cc322af… 的原厂函数在 0x351efc–0x351f86 读取父 SED+168 的 11:10 和
+154 的 14:13。任一等于 2 走 +182，否则走 +6。0x351f6a 尾调
0x138e8a。故不能只据子链的 GFSK 配置假定父链一定用主同步字。
G ROM 0xd962c 还检查本端描述符 +52 并按条件检查 +192 或 +134，
不能把 T 端偏移套给 G。

新开关 `--vendor-link-check` 仅用于受保护的 309 T INSTALL_CHECK。
在子链安装及原有任务核查点，按当下父链两处选择字段重新选取公开同步字，
在本机分别核对原厂实际选择和父 SED 准备结果，独立保留子链原判据。
仅固定计数和首个可读的公开字段进入观察结构，不保存基础值、变换结果或密钥。
不新增 ISR 工作，不写寄存器，不据观测改变协议决策。与 G 的公开同步字对齐
仍须满足同一父代次、成员、事件配置和双端控制记录。任何本机一致性都无法
单独证明引擎输入、MIC 成功或应用交付。

主机 1819 项、1440 B 池 1820 项 ASan/UBSan 测试和 15 项构建参数检查通过。
合成父链覆盖两处选择字段的全部 16 组组合、独立改变公开同步字与当地留存值、
旧事件及 ISR 跳过。仅主机证据。输出在 `artifacts/ws63-audio/hi3372-309-link-check-20261213/`。

### 2026-12-13　LINK_CHECK 候选及唯一窗口冻结

原厂方格 G 沿用 GROUP_INSTALL，保留 4f7dd8309 的签名应用 c74fb3a7… 和
79ff4ed4… bmic。T 为接耦合器的 23121309。仅本次 309 观测代码变化。
原始资料根目录为 `artifacts/ws63-audio/`，复现命令见
`hi3372-309-link-check-20261213/build.sh`（构建时取未使用的输出名），
SDK 输出 `build-fangge-media-309-link-check-20261213/`。候选资料 24 项
清单 SHA-256 ab5bb0657fe695ac6a663a2d64a315d7655a25a3c1bfc3757a6e937a942c4cc9。

| 309 身份 | 提交或 SHA-256 |
|---|---|
| 源码 | cc5bc6ca74ba17157df0336d0827f8fead48f330 |
| ELF | 851b5e2c90d7511e19df599220c5bde3254053d3011ae68d96579157ad6583f9 |
| 签名应用，1655104 B | 4777f95444e4d603bec929b1b14923ec5d1529152802310c57610f1255b8c3fe |
| FWPKG | c83c03c9083067d8be15fd229874837aab1a69440c9659ee02eae534f15b61d6 |
| 预期写前完整区间 | 6ef1c8b77d8623b16aaa7abe9e1319748e3e0a524173705ef03140ecb7a59472 |
| 预期写后完整区间 | a95c2907123b354b318b0f85e814d7b79f778406b312f1d082a1c16bbb78d129 |

SDK 通过，0x290ba0、0x290cfe 两处调用 0x290370，原厂父链入口为
0x3521e4。编译器报告新增函数局部栈 32 B，不代表峰值。472+75 项和
Tcl 夹具通过，原三份结果重放字节一致。先核对设备所有权及原故障退场。
309 应用区间 [0x230000,0x3c5000) 共 1658880 B，必须保留完整写前读本。
前 1654784 B 对上轮 T，新增扇区对 11 月 25 日和 12 月 5 日的 309 读本。
写后逐字节核对签名内容和末尾 3776 B 擦除填充。方格不重刷。预检须确认
上次已断开、删除组、无在途和 16 credit，保留隔离结论。任何预检失败停止。

冻结 `hi3372-link-check-window-20261213/` 一轮、零追加、30 s 观察。
各请求 300 帧、单帧 320 B、周期 10 ms，保持原时间轴、缓存、2 ms 门槛、
额度、信道图策略、2 MHz 双向 13 tick、保护条件和 G 的接收优先 400 ms。
同一 OPEN 匹配两端成员及 B2，T 首末任务点覆盖首次装载，初装加任务次数
闭合，公开值稳定、两侧同步字及 G 四个所有者点均可核，才比较准备关系。
有界检查和正式交付分开。后者仍要求双向内容与正式回调、数字消费、
正常 STOP/RELEASE、资源及额度。任何失联保留故障退出。无 AP2 停点，
不启动 IQ 或新增 RF。此处为执行前约定。

### 2026-12-13　LINK_CHECK 实板，方格 G／23121309 T

**一次实际启动，零重试，PCM FAIL。** 冻结提交 `2b4db4c80`，候选及范围见上节。
两个目录均在 `artifacts/ws63-audio/`。原始 `hi3372-link-check-window-20261213/`
的 222 项 SHA256SUMS 摘要为
`6ce1274fe0c24f4d4de577cb7e3af76faa2cd37802dbd8c3075a73d5f876d878`。
分析 `hi3372-link-check-audit-20261213/` 的清单摘要为
`380cd8b0dbf85a936a0cfdbae3bbcdc276b8f69c2797eb9963b6727e0fbf14e0`。

| 阶段 | 直接证据及判定 |
|---|---|
| 安装 | 通过。方格未重刷，preflight3372 的 40 条记录和 2 份代码身份吻合。309 写前 AP1 全区相同，flash309 两项退出 0，写后 readback309 与上节签名及尾部 3776 B 逐字节相同，整区哈希 a95c2907…d129。命令保存在 preflight.sh、install-309.sh 和 observe-once.sh，均为已执行操作记录，不能作为重试入口 |
| 同一成员 | 通过。observed-3372/ 的 native-group、native-member、host-paths、media-methods 和 T UART 交叉核对。G 代次 1、连接 1、本地组 0、外部组 8、标签和槽 0、句柄 0xa2。T 父代次 1、ACB 0、子代次 1、句柄 1。B2 instant 53080、PID 0xea102f，OPEN、双路径、双向 START 通过 |
| 本机准备 | 通过观测覆盖。父子公开同步字分别为 0x1e19419a 和 0x627c6522。G install-check.bin 的事件 10、29、48、78 对应受理 0、0、1、32，TX/RX 基准均与各事件一致，H=0，四次均判等。T UART 第 409～410 行，初装 1 次加 106 次任务检查，4 个选择字段为 0，父链用 +6，107 次父选择及两项本机判等均符合各自预期，变化及不可读均 0 |
| 实际源 | 失败。各请求 300 帧。G 73 生成、73 受理，首末跨度 719656 µs，计划起点到退出 748813 µs。T 99 生成、99 受理，跨度 978447 µs，首次生成到观察停止 4206851 µs。停止确认时间和 30 s 采集窗口都不算连续源时长 |
| 309 原生接收 | 失败。UART 第 213～219 行及 track.json，事件 0～114 无断号。43 个合格均为空，12 个拒绝长度字段 0（0x8001×11，0xa000×1），60 个拒绝长度字段 324（0x8008×8，0x8010×52）。首次 324 为事件 49 原始 0x80c8，首次 0x8010 为事件 51 原始 0x80d0。掩码签名与原始状态分列，错误长度字段可能陈旧。无非空包到达 Host |
| 交付 | 失败。双向正式回调、有效内容、数字消费、补零均为 0。无可用于校验差错、重复或校准时延的有效样本。新增 IQ、CRC 解码、同包关联均 0。未测第三方标准、B4 和长测 |
| 退场 | 仅故障对账通过。G 的 A4 下交 73，72 笔生效后 DOWN，另 1 笔后归还，额度 15→16、pending 1→0。按 credit-tail 和 loss-tail 判断，端点 stop/final_credit 两次快照无效。0x2804 与 Host 组移除已确认，路径隔离。T 下交前取消 1，其余 98 笔安全退休且 UNCONFIRMED，额度 2，原生及公开池空。正常 STOP／RELEASE 和重用未通过 |

**推导边界。** 同一成员的公开同步字相符，G 父子安装的本地判等成立，T 父子
按各自同步字生成的本地检查也成立。可以确认准备关系不同。两端采样点没有
逐包对时，不能断言引擎输入不同或把 0x8010 命名为 MIC 故障。309 的
CORE_FAULT 为接收看门狗，距 STREAMING 1000460 µs。任务报告 -8 后 34217 µs
首次观察到保护存活复核失败。该退场顺序无法单独解释首个非空拒绝。

离线重放 `bash artifacts/ws63-audio/hi3372-link-check-audit-20261213/replay.sh`。
paired.json 的 SHA-256 为
`97c6162910d35e46519ae8ce1b68374b413c9ff8f95740fef2fa7be6f907b8e8`，
原业务检查退出 1。事件分类、故障时间线和三份历史结果均可逐字节重放。
473+75 项主机工具测试及 Tcl 夹具通过，保持实板失败。

### 2026-12-13　LINK_CHECK 实装程序与公开控制字

以 `7a2533300` 保存的实板结果复核。没有新增烧录、启动或 RF。
原始证据目录 `artifacts/ws63-audio/hi3372-link-check-program-20261213/`，
清单 SHA-256 `1bc4800807c2be2056d456fbca9bd54c4a489816d8734153b6eef2ed7f73ebb6`。
从工程根目录对该目录的 check.sh、control.sh、instructions.sh 分别执行
`bash "$dir/check.sh" | cmp - "$dir/pair.json"` 及对应的 control.json、
instructions.asm 比对。工具和命令见 hi3372_peer/README.md 的 LINK_CHECK。

* **直接指令**　309 新 ELF 原厂初始化 0x349952→0x349798 在 0x3497d4
  调用原厂写入函数。受保护的创建路径 0x349c7a→0x282ad8 在
  0x282bc6→0x29098e 进行子链安装，0x290b0a 的变换在 0x290b2a 之前。
  两处均指向 ROM 0x138e8a，两个初始表项最终指向 0x138f1e，核对的写入
  路径不再做该变换。父链原厂选择在 0x3521e4，安装和任务的观察调用在
  0x290ba0、0x290cfe。只对明确复核的函数边及初始表成立。
* **控制字**　方格 0x3e33c～0x3e37a 保留位 11:7，设置位 13，后续
  0x3e3e4 更新低六位。309 的 0x34992c、0x349702 分别在初始化和更新时
  保留低 12 位并写 0x1000。G 的 ROM 0x96f52、0x97002 和 T 的
  0x1385be、0x1386ac 对 SED+4 的使能操作均在位 11:8。实板 G 父/子
  0x2f41/0x2f42 与 T 0x1f40/0x1f41 均满足该位置的 0x0f00。
  高四位来源可解释，语义仍未定。不能据此认定两端选择了不同算法或直接改写。
* **验证**　474+75 项和 Tcl 通过。旧 GROUP_INSTALL 静态输出、本轮及
  三份实板回放均逐字节一致。保留本轮零回调、未正常清退及保护关系差异。
  运行时函数表、后续重配置、实际逐包引擎输入与 MIC 仍无直接证据。

### 2026-12-14　两次 START 的故障出口复核

在 `cec34e13c` 上离线调用现有 media_evidence.review，逐项复算前述两包，
确认两份 paired.json 未变。运行 `bash artifacts/ws63-audio/hi3372-fault-gate-20261214/replay.sh`。
目录内 account.json 记录输入哈希与输出，SHA256SUMS 的 SHA-256 为
`de5e6405dcd29b062fb32075059465b877842c4f5e7b604f65ea49ad4025d9cd`。
没有启动设备，也未改变固件。时间均为 309 本地 µs。

|原始 UART|FAIL 入口|首末生成跨度|末帧到核心故障|核心到端点首错|首错到观察关闭|关闭到报告冻结|
|---|---|---:|---:|---:|---:|---:|
|GROUP_INSTALL|pcm_endpoint|969845|9073|9846|30033|37|
|LINK_CHECK|pcm_host_poll|978447|194|9849|3218361|15|

**源码与时序。** audio_pcm_endpoint.c 的事件回调取消截止定时器并锁存错误。
在本轮串行端点，pcm_endpoint_poll_owned 在产帧分支前检查故障。常规轮询和
rearm 均可首次调用 source_run_closed(4)。若 audio_control.c 已因 Host 轮询错误
进入失败阶段，常规端点轮询被跳过。此时 audio_service_session.c 的故障输出
可以先于 rearm。两轮 RETIRED_REPORT_CAPTURE 相对 TX_LEDGER 的串口位置分别
为 −821、+37475 字节。按 hardware_session.py 的 115200 8N1，后者相隔约
3.25 s 线时，含报告冻结后的输出。可支持输出等待的解释，不能把全部时间
归给打印，亦不能把 stop_observed_us 当作最后生成时刻或首次禁止提交时刻。
后续若调整出口，应保留实际故障闸门、源关闭、报告冻结、资源静止四项各自的时刻。

**实板旧记录。** 两次 T 首份 FAULT_POOLS 均仍有两个 TXPD、两个缓冲。
公开 TX 占用分别为 1、0。最终两轮 T 的 REARM_POOLS 均为空且额度为 2，
端点停放。G 同成员两条路径取消、组表空、最后一笔 DOWN 后归还，pending 0、
额度 16。只证明故障退账，正常清退和旧对象重用均未通过。保留两轮原 FAIL。

### 2026-12-14　IV_LAST 的可判别范围与准入

**排除项。** 在 309 的现有单播接口中，受保护子链使用已鉴权父会话的
会话密钥。若照搬父链已调整的 IV，两个方向各自在相同计数时可能重复
同一密钥下的 nonce。方格单播没有已验证的独立子密钥或隔离命名空间接口。
此前两端 SED 关系不同，不能推出两端引擎实际值必须相同于某个 SED。
保留逐链变换，拒绝直接复用父向量。未将组播的专用命令用在单播。

**最小替代判别。** 仅移动 309 受保护安装中的一次使能调用，考察末次写入
IV 是否影响硬件接收。默认 A 为 LINK_CHECK，真实调用顺序是装密钥、写 IV、
使能。B 采用方格原厂的使能、装密钥、写 IV 顺序。签名 bmic 的 0x54b80、
0x54b8c、0x54b98 及同版 bt_rom.sym 对应 0x970d2、0x970b8、0x9709e。
309 原厂 evt_task_gle_iob_config_enc 的 0x3497c0、0x3497ca、0x3497d4
也用此顺序，但原厂默认关闭保护，禁止重复调用默认初始化或重置计数。
两种顺序在已核的 309 ROM 初始表里写入分离字段，软件预期终态相同。
实验只判别安装次序可能产生的额外效应，不推定存在硬件锁存。

**构造边界。** ws63_native_iob_config.c 的 evt_task_gle_iob_create_es_task
在锁内核对唯一未发布对象、布局与 guard，先安装再调用原生排程。
ws63_parent_crypto.c 中限制 B 只能作为 T，仍要求已鉴权且已加密的父连接、
相符的代次及子 ID、未用安装权、双向计数初始为零。写前取得所有权。
未通过保护位、四个半字读回、存活及布局复核时不排程。部分失败仍保留
所有权直至原生引用消失。没有新的敏感材料输出。

**作用域。** 本机 T/XS 10002 V2.2.0 §9.3.1.3 的 FT1 低 32 位按本链
同步序列变换。对给定密钥及基础值，父选择字排除、子 PID 严格递增并烧掉
已分配值。FT1 同步字异或固定序列后位 25～2 可还原 PID，故不同 PID
生成的选择字不同。相同计数与方向下，父、子及不同子链安装输入仍隔离。
单次子链不重新开始计数，方向与现有计数推进保持不变。这只覆盖本窗口
的初始化和软件所有权，不证明跨重启密钥更新、方格引擎或完整 MIC 路径。

**主机验证。** 基线 baf76752b，目录 `artifacts/ws63-audio/hi3372-iv-last-check-20261214/`，
清单 SHA-256 `c2a8f78da139d50ac85e5d705458b422eeac2edad4c34121986116c2042a9157`。
首次沙箱内 1820 项均因 LSan 线程检查受限退出，保留 sandbox/。正常环境
ASan、UBSan 与 LSan 两池 1820/1820、1821/1821，工具 16/16。
实际 C 安装代码使用模拟的原厂写入与 EM，覆盖次序、缺写、旧代次、父冲突、
非零计数、使能失败和退休。全量 PID 复核在根目录执行
`python3 tools/ws63_audio/audit_syncword_math.py artifacts/ws63-audio/syncword-validation-equivalence-20261123-r1/before.c <新目录名>`。
hi3372-iv-last-syncword-20261214/ 对比 3660597a1 的源文件和本机编码，
全部 16777216 个 FT1 PID 还原一致，原有 3221736 个不合法序列仍被拒。
本节不含 B 的 SDK、实装或实板结论。

### 2026-12-14　IV_LAST 一次对照冻结

候选源码 `488bf3b1dcfa8dbc790cf2906c03f36008a8a43e`，根目录执行
`bash artifacts/ws63-audio/hi3372-iv-last-preflight-20261214/verify.sh` 离线复核。
预检目录清单 SHA-256 `43868499ed8358b894cddf6b6087d590aba9bddd4279353e14b1e9924ea2d28c`。
首次复核 objdump 的相对路径文件头与 SDK 绝对路径不一致，保留 relative-path.log，
改用同一个绝对路径重新反汇编，全文一致。SDK 构建成功。代码保留逐链变换
0x290b6e～0x290b7c，调用 0x290b8a、0x290b94、0x290b9c。创建路径
0x282bc6 调用安装，0x282bd2 跟踪所有权，0x282bfe 才进入原厂排程。
476+75 项工具及 Tcl 通过，四份旧结果和事件分类按原判据逐字节回放相同。

|build-fangge-media-309-iv-last-20261214/ 或预期范围|SHA-256|
|---|---|
|ws63-audio.elf|1745a8d051d208ec005a4a070cec2d3c115158abf503b281053434b52694cf79|
|ws63-audio-sign.bin|fc92245cb5af841fb7ef7c16a7c035065f3b2ae2fee1314870a4cf498c2de67a|
|ws63-audio-app.fwpkg|7651f1f39de48950fc8d1c6b7ef806de8eab9e2a4073fedafc4fa34a6b5b218b|
|309 [0x230000,0x3c5000) 预期，含 3776 B 擦除尾|a0ead0adf5626f499766b57ba4be45d7733800e92d2ca3d7de021f3d8dda7131|

唯一目标目录 `artifacts/ws63-audio/hi3372-iv-last-window-20261214/`。
plan.json 摘要 `792ab512a6b9658d0878046faeb3ea3e984b72d34fe73d9d4f2db0e8075a1cda`。
方格 G 不重刷，核对 GROUP_INSTALL 真实镜像和 LINK_CHECK 末态。
309 T 先整区比对上轮读回，再写入并逐字节验证。任何身份、占用、读回或
退场检查异常即停止。仅一次双端普通启动，不追加失败重试或 IQ，不主动断链。
方格先收 400 ms。每端请求 300×320 B，10 ms 周期，30 s 仅为观察窗口。
保留 LINK_CHECK 的全部保护和交付判据。按每端原生带载机会分列 0x8010、
其他拒收、有效非空、Host 入队、正式回调与内容、数字消费和清退。
无带载机会、状态覆盖不足、仅有错误长度或换成另一错误均不能判修复。
即使一轮通过也不能证明线上 MIC、标准互通或长期稳定。

### 2026-12-14　IV_LAST 实板与独立回放

**结论为失败。** 方格 G 镜像未变。仅将 309 T 未发布子链的写入次序调整到
原厂例程的顺序，保留自身逐链派生、冲突拒绝、鉴权、加密与 MIC 检查。
仍出现 0x8010。该顺序调整不足以消除现象。没有试写父链向量，没有改动
计数器规则。A 与 B 是各自正常建立的两次会话，描述符总数和源时长均不同。
不能从次数差判断性能升降或两端实际引擎输入是否相同。

**部署及范围。** 冻结于 `dcc87d5ff`，T 源码 `488bf3b1d`，G 源码
`4f7dd8309`。A 取已保存的 LINK_CHECK。B 仅执行 1 次，无追加复位试跑或
E310 采样。309 应用区 [0x230000,0x3c5000) 共 1658880 B，写前与 A 相同，
SHA-256 `a95c2907123b354b318b0f85e814d7b79f778406b312f1d082a1c16bbb78d129`。
写后全区含尾部逐字节等于上节冻结值 `a0ead0ad…`，保留 B。方格原
GROUP_INSTALL 镜像和起始退场状态核对通过。具体哈希见本轮 plan.json。

**实板观测。** 同一已鉴权事务，方格本地组 0、外部组 8，标签和槽均 0，
成员 0xa2，连接 1。T 父 ACB 0、IOB 1、父代次和子 epoch 均 1，B2
instant 52680、PID 0x53fb14。OPEN、双向路径与 START 检查通过。
G 在事件 10、29、48、78 的四次采样中已受理 0、0、1、32，H 均为 0，
父子安装输入相同。T 安装及后续任务共 107 次观察相符，保留逐链差异。
父子公开同步字分别为 0x13f4df62、0x209bc9ce。两端采样时钟独立。
G 在事件 48 已受理一帧，T 事件 48 首见 0x8010；没有包身份或空口证据
将二者确认为同一包。G 观测点不含原生 RXPD 计数。

|双端同配置短测，G 先收 400 ms|A LINK_CHECK|B IV_LAST|
|---|---:|---:|
|G 生成且受理，首末跨度 µs|73，719656|94，932000|
|T 生成且提交，首末跨度 µs|99，978447|98，969586|
|T RXPD 总计，合格空，合格非空|115，43，0|134，42，0|
|T 拒收且原始长度字段为 0|11 × 0x8001，1 × 0xa000|15 × 0x8001|
|T 拒收且字段为 324，掩码 0x8010|52，首次事件 51|71，首次事件 48|
|同长度字段，掩码 0x8008|8，首次事件 49|6，首次事件 79|
|T 原生入队、服务层推入、周期交付|0，0，0|0，0，0|
|G 原生非空、原生拒收分类|未知|未知|
|G Host ICB 入口、匹配、交付|0，0，0|0，0，0|
|两方向正式回调、有效消费、补零|均 0|均 0|
|两端正常 STOP、RELEASE|失败|失败|

B 的 G 源开启至退出 958094 µs。两端请求各 300 帧，实际均提前结束，
30 s 仅为观察。T 第一次本地带载装载在事件 13。事件 48 的 RXPD 序号
49、原始状态 0x80d0，掩码 0x8010。按 `ws63_native_iob.c` 的接收入口，
RXPD+26 的半字 10384 右移 5 位，得到 11 位长度字段 324。
错误时字段可能陈旧。77 个此类长度仅为拒收记录，不能充当有效空口分母。
协商额度 327 与 T 装载长度 324 分开记录。无有效非空帧，内容、重复、
延迟与逐包 MIC 均无可用成功样本。IQ、CRC 解码及唯一关联包数均 0。

**故障及退场。** T 本地时钟 9935794 µs 首见核心超时，距进入流态
1002959 µs。9945651 µs 端点上报 -8，9975719 µs 观察到源关闭，
10171660 µs 才看到存活检查失败。后者晚于端点 226009 µs，不能倒推
早先的拒收原因。原判据在结束快照读到 TX 占用 1、credit 1，保留
`pools=false`。最终 98 笔装载、归还、收集，98 笔 UNCONFIRMED，
取消 0。重新待机时 TXPD、缓冲、原生队列、公开池均空，credit 2。
G 在 DOWN 观察到 93 笔归还，1 笔待回，随后归还至 94，credit 15→16。
故障删组，两个方向路径隔离，不能当作正常释放或再次 START 成功。

**复核入口。** 路径相对 `artifacts/ws63-audio/`。

* `hi3372-iv-last-window-20261214/` 有 222 份文件。清单 SHA-256
  `63dfee463eb5a3f7aa4bf296451d5af985d16635979bad95e27baef710fac35e`。
  核对 `observe/23121309.uart.bin`、`observed-3372/result.json`、
  整区读回与两端退出凭据。不要再次执行写入和采集脚本。
* `hi3372-iv-last-result-20261214/` 清单 SHA-256
  `e9874a3f3cd6da6e06a0bd5c12fd506ac0ced878d9c7b77166a95a672c00065f`。
  仓库根执行 `bash artifacts/ws63-audio/hi3372-iv-last-result-20261214/replay.sh`。
  原判据 `paired.json` 退出 1，离线分类 `iv-order.json` 退出 0，两者分别
  逐字节复现。四轮历史失败和 LINK_CHECK 事件分类原样回放。
  主机 478+75 项和 Tcl 通过，仅验证证据处理。

### 2026-12-14　复核方格出站标签和成员创建的分工

此前已核对 `0x2812` 的组类型。补查的是更早的 `0x280f` 准备阶段，
避免漏掉标签准备期间由 Host 发起的逐链配置。只读使用实装 G ELF
`65272b29…` 及原 SDK demo_bmic_rx/libbth_gle.a，后者 SHA-256 为
`b770a1dcf59fda2093624e87f38f586d2b53b0ee3ab387b4536d9034df330780`。

|证据|复核结果|适用范围|
|---|---|---|
|SDK 目标文件及最终 ELF|peer_iso_group.c 的 member_deliver_label 经 0x7005d742 调用参数函数，0x7005d744 调用 0x701374dc。0x70137540 把类型 0 写到请求 +3，SAPI 在 0x7012ec7e 和 0x7012ec82 合成 0x7012cb50|固定版本，查了四个对象中的五个函数段、重定位及链接后指令|
|出站标签处理|0x7012cb6c 读请求 +3，0x7012cb70 对类型 0 转 0x7012cc14。检查连接、查询成员，0x7012cc6c 跳到 0x7012cd90，0x7012cdb0 调 gle_aa_iso_set_label。构造器选择 0xa80f，另一类型为 0xa813|这条成功路径绕过 0x7012cb90 的显式创建和 0x7012ccea、0x7012cdfc 两处配置发送。两处发送均为压缩调用。0x7012c3b0 是独立入站处理，不能据其存在推断本次 G 曾下交该配置|
|实板原始记录复核|两组观察各为独立清单、各 13/24 条，均无溢出。0xa80f 入队和 0x280f 实际提交均为 `08 01 a2 00 01 00`。原厂状态 0、退休及标签报告后，0xa812 和 0x2812 均为 `08 00 01 a2 00 01 00`，状态 0。随后同成员 UP、DOWN，原因原值 16|各自关联代次、父连接、组、成员和 B2。两轮 516 B 日志内容相同，但 B2 instant 与 PID 不同。没有把相同局部句柄或相同日志当成跨轮单包身份|
|边界|两份日志未见 0x9c28/0x1c28，且已查的类型 0 创建分支绕过类型 1 的使能构造器|仅约束该成员观察范围。全局命令、入站配置、Controller 后续状态与有效引擎输入仍未知|

**结论和最小解除条件。** 在实际使用的单播出站 Host 路径中未找到能单独
控制该变换的受支持入口。切换组类型会同时改变标签和成员流程。安全的
判别需要原厂对同一 bmic 单播成员给出有效逐链变换次数和实际非空接收
状态的非敏感诊断，或能在原厂单播实现中执行公开向量、区分父子和方向
的测试入口。若更换发行件，要有与方格板和 Host 匹配的签名 Controller
及相应配置说明。仅有通用加密接口、命令成功和同一安装值仍不足以判定。
未启用另一组类型或试写父链输入。两轮正式媒体结论保持失败。

在仓库根目录运行
`bash artifacts/ws63-audio/hi3372-unicast-host-route-20261214/replay.sh`。
该目录以 `b65e9e6af` 为基准，清单 SHA-256
`fd97cb836d2ec476dab024fa07c46016d561e5850acec1f29bc1774571eb1777`。
`route.json` 及历史回放均逐字节相同，479+75 项主机与 Tcl 检查通过。
本节没有新 SDK 构建、烧录、实板轮次或 IQ。

### 2026-12-14　309 串行源故障闸门的时间边界

LINK_CHECK 的 3218361 µs 仅为端点首错到首次观察关闭的差值。
Host 回合失败可以跳过端点 poll，直到 rearm 才首次记录关闭。
在 `760b0c352` 的原实现加入回归断言即可复现，见
`artifacts/ws63-audio/hi3372-query-fault-close-20261214/before.log`。

**修改。** 在无 relay、无独立源所有者的 QUERY_MEDIA 实现中，
`audio_pcm_endpoint.c` 的 `endpoint_fault_set` 锁存首次任务故障后，
只对正在 STREAM 且源代次和 TX 一致的串行发生器记一次关闭时间。
不回填旧时间。早先的正常关闭仍有优先权。回调中不触发统计输出、
重入轮询、任务取消或释放。保留核心首次故障、端点首次故障、源关闭、
报告冻结、资源静止与最终输出的各自时间及条件。旧窗口不重算。

**主机验证。** 相同端点夹具持有一笔发送，故障后让本地时钟前进
3218361 µs 再处理 rearm。关闭时刻保持不动，报告冻结晚于关闭，TX 完成
回调前仍有一笔占用且只剩 1 credit。另覆盖未产帧、先正常结束、代次不符、
错误任务、ISR 和重复故障。沙箱 LSan 环境错误保留在 after.log。
本机 ASan、UBSan、LSan 两种容量为 1820/1820 及 1821/1821。
本节未烧录。没有据此推断原生拒收改善或正常 STOP 完成。

证据目录清单 SHA-256
`e230d071a56d3ffb499d27cee8c9900a37d8ca883182f6f18d5b7f592904c9de`。
根目录复现命令如下。完整回归去掉构建目标和测试筛选，并分别用
`-DAUDIO_POOL_1440=OFF` 与 `ON` 在不同临时目录执行。

```sh
d=$(mktemp -d)
cmake -S src/application/ws63/ws63_audio -B "$d" -G Ninja -DAUDIO_SANITIZERS=ON -DCMAKE_C_COMPILER=clang
cmake --build "$d" -j8 --target test_query_endpoint
ctest --test-dir "$d" -R '^query_media_endpoint_cancel$' --output-on-failure
```

### 2026-12-14 先完成本代次故障清退，再输出 309 的批量记录

在 `f4e7e0e77` 上用真实 Host 和一笔尚未归还的发送复现。旧代码一旦看到
故障就开放输出，父链丢失、底层归还后，控制层尚未全部静止就已经打印。
`before.log` 的 `!reported_raw && !radio_reports && !ledger_reports` 断言失败。
同文件另一项是沙箱下 LeakSanitizer 无法启动，单列为环境错误。

现在串行 QUERY_MEDIA 沿用现有故障出口。先记录源停点，等待端点 PARKED、
Host 重整为 DISCONNECTED、定时器静止、旧成员和父链退休、池与控制队列
清空、原生对端不存在。核对代次和任务上下文后才读取留存的原生槽，并一次
输出 TX_RAW、TX_LEDGER 和收发观测。未开启发送时不补造账本。新增的
`QUERY_FAULT_DETAIL version=1` 标识此出口、各项输出状态和本机输出起止时间，
不表示成功 RELEASE。依赖 LLCP 的图和 PHY 记录仍在关闭 LLCP 前独立保留。
不改变协议、回调、资源归还或业务时钟。

主机回归使用真实会话、公开池、故障及解绑逻辑。无线退休由夹具显式提供，
夹具通用关闭终态为 CLOSED，测试另设为板端故障终态 FAULTED。覆盖在途 TX、
迟归还、代次、ISR、错误任务、未静止队列和原生 peer、重新占用及重复输出。
测试把历史 3218361 µs 作为账本阻塞注入量，仅在清退门槛通过后才推进模型
时钟，不表明已测得实板输出耗时。常规 STOP／RELEASE 未走故障打印。
用上节命令增加构建目标 `test_query_media`，筛选
`^query_media_(follower_fault_reports|endpoint_cancel)$`。两项通过。
全量 ASan、UBSan、LSan 两种池配置分别 1821/1821 与 1822/1822，通过。
旧的 LINK_CHECK、IV_LAST 及相关回放仍逐字节一致，业务 FAIL 原样保留。

原始脚本、补丁、失败与回归日志位于
`artifacts/ws63-audio/hi3372-query-fault-retire-20261214/`，
清单 SHA-256 为 `773ab9023ea0a732e2c53040cfd84b974ed6ee0e70c24c88a782a01e142670bf`。
仅验证软件时序。尚无此修复的实板输出，未新增 RF 或双向 PCM 结果。

#### 309 故障出口在实际 SDK 的链接核对

从 `4a61c4b54` 单独构建，沿用 LINK_CHECK 参数，保留常规初始化顺序。
本次只检查构建，不替换板上 IV_LAST。固件目录为
`artifacts/ws63-audio/build-fangge-media-309-fault-retire-20261214/`。
复现时用下方目录的 `build.sh` 换一个空输出名，避免重用历史目录。

| 文件 | SHA-256 |
|---|---|
| ELF | `0d7b487d6e2549799ae43e2d35224c8b46fa8ac4606205b44af3142333ad61f2` |
| map | `875b7aaf648cb636e4cd84e6de21f387e13f7882f98147b9b008cba936d736f9` |
| 签名应用 | `4eaf5bc24e2d4d10aa1a5b3844aacc01ff5438849e6f89d8e620b255b716f60c` |
| FWPKG | `4504402d6db870c6f9bf36a7ea6f0c47ecfcab0fc56115d983aa46c36b1d0dcc` |

清单中 1361 份文件及 34 项 responder 链接检查均通过。重反汇编与保存的
`linked.asm` 相符。端点 `0x264126` 内 `0x264162/16c/176` 依次调用定时器静止、
故障可输出判断及输出出口。`0x2708dc` 再次检查后在 `0x270904/908` 调用
原始及无线记录，两个读钟点包围输出。初版离线核对把两个同名读钟目标
各匹配两次，原断言失败留在 `verify-duplicate-sym.log`。仅对查询名称去重，
仍要求指令中确有两个有序读钟点。方格离线工具 479 项、配套 75 项和
Tcl 夹具通过。上述结果不证明实板调用时机、耗时或跨芯片交付。

```sh
p=artifacts/ws63-audio/hi3372-fault-retire-link-20261214
(cd "$p" && sha256sum --quiet -c SHA256SUMS)
bash "$p/verify.sh" | cmp - "$p/verify.log"
```

证据清单 SHA-256 为 `ae2af5ff06ad3327bea2126a62d908ddb1801d20f606b7d4dbc40cf9b5a06646`。

### 2026-12-14 方格同成员事件推进与本机媒体时基

静态证据来自 G 应用 ELF `65272b29…`、签名 bmic `79ff4ed4…` 与配套
ROM 符号。核对 14 个代码区间共 1398 B。固定 0x2811 已提交和实际下交的
36 B 相同，两个 SDU 周期 10000 µs，组间隔 40 个 250 µs，单成员单事件。
配置值见 `peer_iso_group.c` 的 `FIXED_GROUP_UNIT_US`。0x52598 起换算，
0x3fe3c、0x3fe60 所涉活动组间隔 80、事件数 1。正常推进可追至
0x3d9da → 0x3d7cc → 0x3d414，0x3d486 改成员计数，0x3d49a～0x3d4a2
另改预约时间。排程失败也可能推进。双读事件号相同仅约束取样期间的可见值，
不能证明原子快照、实际发射或完成。MCPU 的 `hi3372_control_media_arm`
固定 `clk_32k_calibration_get_freq()` 返回值，`systick_us` 做整数向下取整。

三轮原始 `observed-3372/media-clock.bin` 和 `install-check.bin` 结合各自
控制记录，均为本轮 G 连接 1、外部组 8、成员 0xa2。下表只比较同一轮 G
内部时刻。四次取样在已受理 0、0、1、32 帧，事件分别为 10、29、48、78。
从按 32000 Hz 换算的 µs 唯一反解 tick。对每两次取样，最短跨度取后点开始
减前点结束再减一 tick，最长反之并加一 tick。若事件连续且同一固定标尺
成立，差 n 组的跨度须落在 (n−1)～(n+1) 个周期内，已容纳未知组内相位。

| 封存窗口 | 10→78 保守最短跨度 µs | 超过 690000 µs 的下界 | 六对约束共同允许的整数 Hz |
|---|---:|---:|---|
| GROUP_INSTALL | 714500 | 24500 | 33185～34161 |
| LINK_CHECK | 714687.5 | 24687.5 | 33145～34171 |
| IV_LAST | 715375 | 25375 | 33177～34202 |

**推论与边界**　三轮均无法同时满足上述假设。IV_LAST 的 arm 到请求相差
5864 tick 和 174719 TCXO µs，条件比值约 33562.46 Hz。其余两轮分别约
47666 和 49516 Hz。另按清单重算 27 份历史双钟记录，其中 24 份看到请求，
B2_WAKE 的 TCXO 回退 3736 µs。按 arm 读数大于 6 s 划出的 11 份条件比值
在 33556.75～33575.02 Hz，仅为描述性分组，不证明 TCXO 连续。保留既有
932000 µs 等原标尺下的源跨度。不得把候选频率写死或回填为校准实测，
也不能把首个原生拒收归为时钟、MIC 或 Host。仍需独立的校准和事件连续性证据。

证据目录 `artifacts/ws63-audio/hi3372-member-cadence-20261214/`，
清单 `5450bfd770b419becbd36d60b5606ce313997c53ab0ea7696c1cb57243e011de`。
执行 `bash artifacts/ws63-audio/hi3372-member-cadence-20261214/check.sh`
复核 84 项离线测试、四点六对约束及历史回放。补充 27 份记录用同目录
`secondary.py` 和 README 的 PYTHONPATH。原双端退出码仍为 1。
本阶段未启动设备、生成 PCM 或采集 RF。

### 2026-12-14 IV_LAST 退场后方格校准字段实读

源码基点 `20814ad86`，本次工具补丁保存在下方目录的 `program.patch`。
仅一次短暂停方格 MCPU 后恢复，未复位、烧录、启动媒体或采集 RF。
G 仍为原应用 `65272b29…`，签名应用 `c74fb3a7…`，bmic `79ff4ed4…`。
前后 HSLink、P2 与 309 无其它占用。实读应用及蓝牙代码身份符合原安装，
全部 40 份退场记录与 IV_LAST 逐字节相同。方格在故障删组后仍为路径隔离，
末次 G 额度 16，309 原记录的额度 2。此处没有新 STOP 或 RELEASE 结论。

| 仅限该 ELF 的 RAM | 两次相同的原始字节 | 依据和结论 |
|---|---|---|
| `0x8700e800` 起 9 B | `ad de ad de 1d 83 00 00 01` | SDK 共享记录标识有效，已完成，频率 33565 Hz。getter 读点 0x700b5f52、0x700b5f60 |
| `0x600049a4` 起 4 B | `00 d4 30 00` | 本地 3200000 除 100 得 32000 Hz，0x33d20/24、0x33c46，与本轮 media-clock 一致 |
| `0x60004b40` 起 4 B | `1f 83 00 00` | 系统换算缓存 33567 Hz。未调用可能写缓存的 getter |

**判别**　直接证实同一退场现场的三种标尺不同。共享记录无流代次，不能
倒填流中实际频率。若仅为判别把 29824 tick 除以 33565，原 94 个生成点
首末间距约 888544.6 µs，平均 9554.2 µs。原报告仍保留按 32000 换算的
932000 µs。下一候选应在业务开始前核对原厂公开校准状态并锁定一次，
记录所选值和失效条件。禁止热切换标尺、写死频率或据此宣称解决原生拒收。

原始目录 `artifacts/ws63-audio/hi3372-clock-ram-20261214/`，`records.log`
第 34、190、191 行为运行前后及恢复确认，清单
`551c6a0516efdc649f7c78bbc3a69d9f2348a8cf7d323043b10ed96b5cac4640`。
工具和复核记录在 `artifacts/ws63-audio/hi3372-retired-clock-20261214/`，
清单 `3784873dd2f209f7e1e052fd85a99ca8c71da4204af749d8c79506f93112a79c`。
首次独立脚本因相对路径比较失败，已修正为绝对路径，未再次读板。
复核命令 `bash artifacts/ws63-audio/hi3372-retired-clock-20261214/verify.sh`。
离线 484 项、配套 75 项及 Tcl 夹具通过。

### 2026-12-14　MEMBER_CLOCK 单轮冻结

以已失败的 IV_LAST 为对照，使用原厂 B0/B2，不重跑旧窗口。新判别来自
`hi3372-retired-clock-20261214` 的差异以及 G 侧缺少同成员非空分类。
先查准备时选频和四点活动中发布值是否一致，再分别看组进度、G 侧合格
非空增量、T 的带载 RXPD 与首次拒收。G 的本地媒体时钟还影响反向
START、消费、STOP 的时间门，不能把变化单独归因于生成速度。

- G 方格 demo_bmic_rx，源码 a91d7fbf54391f5fa4907974363c65ee618b53db。
  ELF bde36bb56bfade4e56d4b93d958d40144994491876e57f763487869022900486。
  签名 cf354c2c22e971785d23fc7bb031a7898f480c17532f0acd3ce003af9c2785a6。
  原厂 bmic 79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36。
  G 仅应用 [0x2d000,0x154000)，前像 a8ac9413…，末尾 2128 B 保留。
  预测完整读回 55012035e0cb4f1ed10738e5822aac8d55fda1767f70775086c038fe2f71482d。
- T 23121309，沿用 488bf3b1d 的 IV_LAST，原地只读验证
  [0x230000,0x3c5000)，预期 a0ead0adf5626f499766b57ba4be45d7733800e92d2ca3d7de021f3d8dda7131。
  不同时上新故障退场固件。整区或代码身份不一致、前轮未清退或占用未解除
  均禁止启流。
- 原配置单轮，400 ms 先收，双向 320 B／10 ms，各名义 300 帧，
  观察 30 s，0 次重试，0 IQ。保持 B2、鉴权、加密、MIC、预约与方向、
  计数、credit、r1、本地门槛及接收缓存。出错只做安全退场和保存。
  记录源首末生成时刻，分开报告条件时基与实际物理时间的不确定性。
- 首先判定采样身份、时钟来源、四点双读及排程覆盖。G 在原 0、0、1、32
  次受理位置，核验同代成员与事件。+152 计入 +160，+156 计入 +158，
  不重复相加。错误分类不带非空长度，不解释成 MIC。正式成功仍要求原
  OPEN／双向 READY、START、双端逐帧正式回调和内容、按时消费、
  正常 STOP／RELEASE 和资源对账。故障归还、隔离、空帧分别报告。
  未带载或缺证不得判修复，不推论标准 0x0022、独立 B4、长期或安全通过。

`artifacts/ws63-audio/hi3372-member-clock-20261214/` 保存命令 checked.sh、
ELF、map、签名、输入清单及 clock.asm。实链 0x7006113a 和 0x70061172
两次取发布值，0x700613bc 经 SDK 指针读取，0x7006131e 在原守卫后锁定频率。
`hi3372-member-clock-preflight-20261214/` 保存 plan.json、两包及 verify.py，
计划 SHA-256 f3ceae38c7498aaed50e336abe418eaca2cf9b391f9f5304954edb671efd6366。
工具复现见 hi3372_peer/README.md。主机 507 项、关联 75 项和 Tcl 夹具通过，
旧 IV_LAST 配对报告仍按原结果返回 1，回放字节相同。此处尚无本轮板测结论。

### 2026-12-14 MEMBER_CLOCK 实测，四点时基相容，双向媒体失败

按 146e55986 冻结的计划执行 1/1，无重试、无新增 RF。构建来自 a91d7fbf5，
方格 G 仅更新应用，实读前像 a8ac9413…，扩展页单独读回。P2 接受加载器，
写后全区 1208320 B 与预期相同，含保留的 2128 B 尾部。309 T 只读核对
IV_LAST 整区 1658880 B，与原签名和填充相符。两采集器退出 0。G 原厂组
0／外部组 8、标签 0、成员 0x00a2，已鉴权、UP、两个方向路径就绪并 START。
本轮未换 Controller。之前空 ISO 与本轮正式媒体分别判定。

|同代实板边界|方格 G|23121309 T|
|---|---|---|
|生成／受理|88／88|99／99|
|首末生成，本地时间|239773 至 268985 tick，报告 870260 µs|8572529 至 9552447 µs，跨度 979918 µs|
|有效入站|合格非空四点均 0，Host ICB 入口 0|135 个 RXPD，合格空 45，非空入队 0|
|正式有效回调／数字消费／补零／尾帧取消|0／0／0／0|0／0／0／0|
|故障退休|DOWN 时 87/88，随后 88/88，credit 15→16|99/99，UNCONFIRMED 99，空闲 2|

G 先收 400 ms，连续两次发布值和四点频率为 33567 Hz，本地默认仍为
32000 Hz。生成间隔 29212 tick，按锁定频率约 870259.48 µs，整数时间戳
分别截断相减为 870260 µs。计划起点至退出 882182 µs。观察约 30 s，
源均未完成 300 帧。四点约束得到 33207～34198 Hz 的必要范围，仅检验本地
时间标尺与连续事件假设的相容性。未校准物理频差、跨端时钟或端到端时延。

下表由双读稳定的成员事件和 T 逐事件记录独立分段，按相同编号比较计数。
G 受理数 0、0、1、32 分别对应事件 10、30、50、81。G 的 bit5 为零，
子计数不得累加到总数。G 错误分类无非空长度信息，不能逐包对应 T 发射。

|事件半开区间|G 合格空／bit0／其他|T 合格空／8001／8010／8008|
|---|---|---|
|[10,30)|3／1／16|19／1／0／0|
|[30,50)|0／3／17|17／3／0／0|
|[50,81)|0／30／1|0／2／28／1|

T 在事件 13 首次装载。事件 50 首个原始长度字段 324 的拒收状态 0x80d0，
掩码签名 0x8010。全程 13 个 0x8001 长度零，68 个 0x8010 和 9 个
0x8008 长度字段 324。77 个均在原生边界被拒，无法检验逐帧内容、播放
或丢失序列。G 在事件 50 前已有 33 次其他拒收。与 IV_LAST 的 71/77
相比没有消除非空拒收，不能据此确定 MIC、IV 或真实空口收发。

T 本地端点在 9563833 µs 报 -8，首次记录的 live -9／reason 20 晚
231430 µs。后续 TXPD、缓冲和排队占用均归零。G 的 order 175 尚有一笔
未回，177 已收齐。0x2804 成功、成员消失及路径隔离不代表正常 RELEASE。
旧 RX_BASE 退场检查因 local_stop_exit.authorized=1 失败，11171 µs 后
peer_stop_exit 已为 0。另核最终断链及静止状态，保留原检查与本轮 FAIL。

证据根目录为 `artifacts/ws63-audio/`。以下均保存 SHA256SUMS。

- `hi3372-member-clock-window-20261214/` 的清单 SHA-256 为
  `f9d09b257eafacff36de3ef81be0995b3b992db23b87cb55a2998f2c060776b1`。
  见 readback3372-verified.json、readback309/、observe/23121309.uart.bin
  及 observed-3372/ 的 member-rate、member-samples、media-boundary 原始对象。
- `hi3372-member-clock-result-20261214/` 清单为
  `5499d5d19a40bb2576c2c6993eb206bc25997c332a0380053e6ca612d1c6eed7`。
  从仓库根运行该目录的 `bash verify.sh` 时须给出完整相对路径。97 项测试通过，
  paired.json 仍按原验收返回 1，clock.json 仅表明离线分段可复核。

#### 故障后复读条件

MEDIA 和原 RX_BASE 判定不改。仅在旧成员已 DOWN、原厂移除成功、两方向
隔离、同一连接断开、末笔已归还且 309 已无原生占用时，允许独立核对
方格当前仍驻留的 42 个对象和两份代码身份。复读次数 1，无重试。要求
原始对象一致、同一探针、读取前后均在运行、独立日志完整。任何差异保留
原样，禁止基于该读数继续启动。此项不复位、不重新发流、不附加 IQ。
即使一致，后续独立实验仍需明确清退边界，不能同次启动复用隔离的路径。
离线 147 项通过，见 `hi3372-member-clock-isolation-checks-20261214/test.log`。

#### 退场复读已完成，仍禁止同次启动复用

8bc3fc02a 实板一次。原 HSLink 序号及拓扑匹配，读前与读后空闲检查通过。
AP0 的 42 个对象逐字节一致，两份 72 B 代码身份分别匹配。主核读取前后均为
allrunning 1，未复位或追加媒体。实读给出故障后状态保持的证据，恢复到
16 个 credit 不等于 88 个运行期完成都匹配。87 笔先匹配，1 笔在 DOWN 后回收。
原 local_stop_exit 检查和媒体验收仍为 FAIL。记录只支持下一独立窗口按既有
隔离流程另行启动，不支持在原启动内重用旧成员、清零或报正常 RELEASE。

离线复现用 `bash artifacts/ws63-audio/hi3372-member-clock-isolation-20261214/verify.sh`。
清单 SHA-256 为 `05d8b2dadb1d0ab7ffd6e7865193201f4f5419888c327d2b39a687fdb90fc494`。
首次离线比较发现 Python group_counts 元组与原 JSON 数组类型不同，重新序列化
全部值相同。工具现在仅在导出该字段时转为列表，加入往返测试，复用原 44 次
读取的记录。未改原始数据、集合次序、归还判据或入场条件。

#### 309 原生 RX 与 TX 退休的分组关系，历史样本

从 5 份实际 309 ELF、签名、构建源码与部署，追溯 13 份独立记录。12 轮
满足同一退休调用者、连续装载、每组一笔、首四张票和相同本地事件域。
RX_REJECT 的 11 笔提交中有 1 笔取消，另有两个退休上下文，保留该反例。
不从组内序号推导跨端身份。

对历史数据做事后拟合。将装载组内 0x8001／0 和 0x8010／324 两种
签名和长度归为一类。预测该类在下一组归还且两个 bit7 都为 1。其余已见
类别仅限合格空包和 0x8008／324，预测同组归还，+10 bit7 为 0，
+8 bit7 取前一装载是否属于上述类，首笔前无旧装载。超出这四种观察
不拟合。新独立窗口须保持预测不变，比较真实归还组和两原始字。

|保持 TX 不变，移动 T 本地 RX 索引|−1 组|同组|+1 组|
|---|---:|---:|---:|
|四桶合计相符|3/12|12/12|3/12|
|首四笔的桶及归还组差均相符|32/48|48/48|35/48|

1178 笔的 raw00/80/08/88 总数为 261/97/0/820。只有 48 笔有完整逐票
证明，其余 1130 笔仍缺逐票记录。两种错位对照各有 9 轮只差一次桶间转移。
分类吻合不能说明未发射、发送成功、确认、MIC 失败或远端是否交付。0xa000
两次都在装载前，保持未分类。既往 FAIL 不变，未追加实板或 RF。

证据为 `artifacts/ws63-audio/hi3372-retire-relation-20261214/`，清单
SHA-256 `934519714c911d87e776e3a31da6d7cba3ae5cd44b7e24605430b7a11ae78ae6`。
298 个原始输入、14 项测试及结果逐字节复放通过。modules.sha256 中
observe_3372.py 按 8bc3fc02a 取原文件，7a556dcfa 的 JSON 数组修订后
回放仍一致。命令见 hi3372_peer/README.md。

#### TX_RETIRE 观测候选和事前假设

原 IV_LAST ELF 的 0x348ee2 取 env+84，0x348ee8 调原有时钟，0x348f04
取当笔辅助对象 +8。0x348f10 对 30 位环差使用含等号的半空间比较，
到期直接出列，未到期才可能进入状态检查。两路均从 0x348f42 返回，
强制清理另有调用者。故归还 PC 和两个 bit7 仍不足以区分出列原因。

仅对 309 原厂兼容诊断加入逐票观测。封存预测为上节同组分类和归还组差，
同时检查退休字 +8 低七位与按装载事件及按归还事件推导的物理索引。
单独计算 `(coarse + env84 - deadline) & 0x3fffffff`。按本机指令若
结果 ≤ 0x20000000 则满足到期分支。附加条件是同一原厂时钟调用、
未变的偏移、同一槽辅助对象与事件。采样在 ROM 返回后，不能排除瞬时
改写。期限条件仅说明本地清退，不产生 ACK、空口成功、重传或 MIC 判定。

锁内至多查看两个在途槽，沿用原有时钟事务。单一 START 的服务任务按
完成记录保存 300 × 24 B 定长元数据，另外 8 B 计数。不保存载荷和地址指针。
静止后输出，队列、原生额度、缓存、时隙、安全及交付门槛均不变。
同一实验将使用现有 309 故障退出修复，因此不能把运行时长变化归因给读时操作。
未经最终指令核对及双方退出检查不可部署。

主机证据 `artifacts/ws63-audio/hi3372-tx-retire-host-20261214/` 清单
`3c6c16c39c74af682e14c3588c907f599565d05de62de92e2e9333fae0b97cba`。
原 CLI 白名单漏项保留在 cli.log。修订后 16 项通过，两种池的主机回归
1824/1824、1825/1825 通过，时钟、分配器和无线均未在该测试中实装。

#### TX_RETIRE 单窗冻结，方格 G 不重写

限定方格 MEMBER_CLOCK 及接耦合器的 23121309 T。仅在双方调试器和串口
均空闲、旧 G 隔离复核通过、启动新代次和 T 新鲜 AP1 全区读回等于
原 IV_LAST 时允许执行。旧 G 的 local_stop_exit 仍失败，42 项停留记录和
末笔归还只允许新启动，不授权旧会话复用。T 写入区间仍为
[0x230000,0x3c5000)，须逐字节复读 1656512 B 签名应用和 2368 B 擦除尾。
原应用和 G 启动记录独立保留。

|固定项|值|
|---|---|
|源码|b8b3ee89e5cbcf8f9e60a51e284369e458747599|
|309 ELF|05870f4c53e86d0af4557c401bce57e88869f23263257dc4655b954f8c16a160|
|签名|d62743acf04a387f4eede51fcf9abb96802ba944c47e19fb4ea9f9bbe73c3a64|
|FWPKG|e49ac51b2f4cf89f1df65595e0f46ecf86d1f421f7f1405d3b5a25bd08da4e2c|
|预计全区|b72d8f9b6dc5bd50355f2649e1804c9d6c0842a3133a8508ee1909c11892078b|
|计划 plan.json|23a490f8d1e795387aafe1832fd5c27fe749e97bbb912884af458e1d630f7263|

在 artifacts/ws63-audio 下，build-fangge-media-309-tx-retire-20261214
与 IV_LAST 的命令仅差输出目录和 --vendor-tx-retire。1369 个已列文件及
506 个组件源文件核对通过。原始 ELF 反汇编和归档相同。0x349468 经
0x278896 包装，只读一次 ROM 0x136576。返回到 0x34946c 才取样。
0x349490 以无符号比较到期，未到期另受参数及 0x349438 状态检查约束。
本调用者归还 PC 为 0x3494c2。536 项互通、75 项配套工具、Tcl、旧档及
故障隔离重放通过，原媒体失败照旧。运行
`bash artifacts/ws63-audio/hi3372-tx-retire-preflight-20261214/check.sh`
可只读复核，清单 1e34fe018b3ccd9a20c9380b92f10ef322554ed6536ce1f55fa6da24f9d7af79。

hi3372-tx-retire-window-20261214 为一次新判别窗口，零重试、零 IQ。
鉴权及加密保持，G 先收 400 ms，两方向各计划 300 × 320 B、10 ms。
30 s 为观察期，实际源按同板首末提交统计。四个 G 采样点和旧门槛保留。
对每笔比较本地同组和错一组预测、链头、归还组及期限，未知类别保持未知。
预测不合也要报告。双向内容和正式回调、数字消费、正常 STOP/RELEASE 与
资源清退独立验收。该窗口不具备性能达标资格。

#### TX_RETIRE 实板及逐票复核，2026-12-14，PCM FAIL

冻结提交 `d4d75fc90`。方格 G 复用 MEMBER_CLOCK，T 写前 AP1 等于 IV_LAST，
写后含擦除尾逐字节匹配上节 b72d8f9b…，前后 running。一轮，零重试，
不采 IQ。观测进程退出 0/0，正式媒体判据退出 1。证据在 artifacts/ws63-audio 下。

* hi3372-tx-retire-window-20261214 原始 144 项，清单
  `da0098522491fd925e4918445540137eb4b121e47d61eb79f2f1005e3e3bfc46`。
* hi3372-tx-retire-result-20261214 共 28 项，清单
  `f4de897d3a6c6c532c1f0822767c53d21072361a8689d253344ceef09a4f1075`。
  用 `bash artifacts/ws63-audio/hi3372-tx-retire-result-20261214/verify.sh`
  离线复核。paired.json 是原媒体判据，phase.json 区分两侧来源，
  retirements.json 含全部逐票及组统计。tickets.json、clock.json 是增加
  时序解释前的中间结果，复放核对旧字段不变。547+75 项工具、Tcl 及旧档复放通过。

同一已鉴权父代次 1，G 连接 1、本地组 0、外部组 8、标签和槽 0、成员
0x00a2。T ACB 0、IOB 1、epoch 1。B2 instant 48840、PID 0x55b024。
原厂 OPEN、双向路径、START 均有对应应答。末次实际预算为 80 tick 组周期，
单事件 26 tick，首偏移 13，2 MHz GFSK。无运行换图。135 个原生事件正常
退出，下一次事件 135 出现 -9，保留故障图记录。加密和 MIC 检查未改。

|量|方格 G|309 T|
|---|---:|---:|
|实际生成和受理（计划各 300）|88 / 88|98 / 98|
|首末完成跨度，本机 µs|870218|968768|
|正式有效接收 / 消费 / 补零|0 / 0 / 0|0 / 0 / 0|
|内容错 / 重复|0 / 0|0 / 0|
|最终额度|16|2|

G 的 SDK 源进入至退出 881790 µs，选用 33564 Hz，未作跨板时钟换算。
两端无有效回调，正确率、延迟、丢包位置及 MIC 结果无法判定。无正常尾帧
排空或再次 START。G 的 STOP 本端出口仍 authorized=1，11292 µs 后
peer_stop_exit=0。没有收到 STOP 回复。两条路径故障取消，成员 DOWN，
同组 0x2804 完成 status=0，组表空。87 笔活动期记账，末笔在 DOWN 后
归还，pending 0。旧 RX_BASE 退场检查仍失败，路径隔离，未通过正常
RELEASE 或同启动复用。T 源停止后无在途取消，98 笔均 UNCONFIRMED，
公开与原生池已空。故障回收与协议 STOP 分账。

G 在事件 10/30/50/81 的四次双读都有效，最后 81 个累计分类为合格空 12、
合格非空 0、bit0 31、other 38，ICB 入口零。只覆盖这四点，不能推定 G
全轮非空总数。T 完整 135 笔 RXPD 中合格空 44，0x8001/0 有 15，
0x8010/324 有 65（首次组 50），0x8008/324 有 11（首次组 58）。
零入队。全零交付的首处可定位阻塞在 T 原生 RX，G 还缺逐包失败类型。

**独立窗口检验。** T 组 13 至 110 各装一笔。98 张票的掩码均为 0xff，
逐票对上前四笔、全批桶数、PC 和末笔。相同事件 RX 分类预测状态桶和
归还组差匹配 98/98，前移一组为 65/98，后移一组为 66/98。+8 低七位
与推算的 2 MHz 物理索引按装载组匹配 42 次，按归还组匹配 98 次。
此索引关系不独立证明实际发射信道。+10 为 0x0088 的 57 笔在下一组
归还，0x0108 的 41 笔在本组归还。98 笔均已满足软件期限条件，其中
28 笔两个 bit7 均零。这与上交前过期数为 0 同时成立。不能据此命名
为空口失败、成功、超时或 ACK。

**时序推导。** 两个时钟字段都按低 30 位、125 µs 计。按该版本
0x358652、0x358698、0x34a068 和跟踪处对 env+84 的相位补偿，以
`anchor + 80 × 归还组` 作名义基准。13 组两笔调整时钟相同，
只算 85 个不同归还组，不推断调用次数。按归还组 RX 分类，0x8001
六组为 +3～5 tick，0x8010 三十八组为 +14～15，合格空包三十二组为
+25～26，0x8008 九组为 +26。各票软件期限相对装载组为 +18～20。

原始字节核对见 94-verified-real.log 及 linked.json。已复算 G 签名镜像
14 个区间与 T ELF、签名及读回 20 个区间。两个重命名符号的 ELF 大小为 0，
以 map 中匹配的 .text 输入段确定范围。0x349598 判清退在 0x3495a0
编程前。已验证的单事件、单包、FT1 后发配置下，0x348d92 将新期限写为
配置调整时钟加 14 和无符号延迟 L。按同组偏移稳定及本轮预算未变推导，
41 笔本组票在该次判清退后才入链，另 51 笔满足旧票归还时钟加 14
严格晚于同组新期限，排除本组 START 提前清退。余 6 笔保持未知。
若 L 一直是全区读回偏移 0x1a8a 的初始化值 10，可再解释 5 笔。
运行期未读取 L，末票也没有下一笔的配置时钟。此处不能断言所有
读钟都是 END，不能从提前读钟推出空口静默。未直接观测发射和 ACK。

**故障时序。** T 核心在 9397236 µs 时距上次有效接收基准 1004692 µs，
随后第 98 笔在 9401856 µs 退休，9407180 µs 端点见 -8，9407213 µs
记下停点，9437314 µs 冻结。末笔收集于 9660166 µs。退场后批量输出从
11986766 至 14158995 µs，用时 2172229 µs，四个输出标记均为 1。
该次输出在故障之后。旧打印影响、实际发射、跨端身份、0x8010 及
高格式 AUTO 仍独立验收。不得据此追加同条件试跑。

#### TX_RETIRE 故障隔离复读与原厂能力入口

**实板复读。** 48c401c89 将读回目标固定到 TX_RETIRE 的成员及实装镜像。
同一次启动中只读 AP0，读前读后主核均在运行，未复位、写入或新增源。
42 项原始记录与该窗口一致。父连接代次 1、连接 1、成员 0xa2。
本地 STOP 出口 7885740 µs 时 authorized=1，对端出口 7897032 µs
时为 0。两处 in_flight=0，credit=16。原 local_stop_exit.authorized
检查仍失败，保留故障隔离，禁止同启动复用。复读不计第二轮。

**静态核对及历史实板。** G 应用 ELF bde36bb5… 中 0x70119b98、
0x70119b9e、0x70119ba4 已请求对端版本、标准特性和厂商特性。
标准回调合并当时版本缓存，应用的 72 B 服务回调表偏移 64、52 均空。
签名 bmic 79ff4ed4… 的 0x6cb02、0x6cb94 有 0x0192、0x0193 对应路径。
T 已安装的 MEMBER_CLOCK 及 TX_RETIRE 两版 ELF 表中有 0x000d，
没有查到这两个厂商项的描述或父链动作。初始化版本三元组为
0x01／0x006c／0x00a3，实测 G→T 的 0x000a 为 a3dfff07120000010001。
两轮在 T 受保护区间分别委托 2、1 次，均由 0x13 对账。各有 9 条区间外
入口，缺完整操作码。不能据此排除早期交换。SSAP 0x0101 只约束属性协议。

**判别边界。** 原厂存在默认接受长 B2 的分支，不能倒推出双方厂商位。
下一候选仅挂原 CM 表空槽，按尝试代次、连接、地址绑定，保留顺序和状态。
不发附加请求，缺报告或失败均保留未知。并查同成员非空收包与拒收分类。
版本、特性或其缺失均不能直接解释 0x8010。

从仓库根运行，均为离线读，不触板。三处 SHA256SUMS 分别以
5402f536、e7b8e284、30df17c3 开头。原始输入含旧窗口，须同时保留。

```sh
base=artifacts/ws63-audio
bash "$base/hi3372-tx-retire-exit-20261214/verify.sh"
(cd "$base/hi3372-tx-retire-isolation-20261214" && sha256sum --quiet -c SHA256SUMS)
bash "$base/hi3372-member-feature-preflight-20261214/verify.sh"
```

#### G 端能力通知与 STOP 返回值的分层

新增 `--member-remote-features` 只用于 MEMBER_CLOCK。保留原有连接
所有者。首份标准通知取当时版本缓存及位 70、71，厂商通知只取状态与
指定单比特。首次出现尚无连接、错地址、错代次、断开后及重复分别计数。
不改变配置、鉴权或发包。64 B 的单独对象须以同次实装 ELF 定位。

离线证据见 artifacts/ws63-audio/hi3372-member-features-host-20261214。
从仓库根执行该目录的 host.sh 可重放开关两侧的 C 夹具和既有工具测试。
三种 C 配置 ASan/UBSan、552 项方格测试（含四个解码边界）、75 项
关联工具和 Tcl 夹具通过。尚无新 SDK 构建或对端版本实测。

旧 TX_RETIRE 的 stop/verify.py 输出与 stop/summary.json 一致。
实装 G 的 media-methods+64 初值为 UINT32_MAX，调用后为 0。
bde36bb5… 在 0x7011bf02 分派，0x7011bf06 返回 0。该值只证明到达原厂
分派出口。未见对应服务响应。T 的 op=4／-8 也可能由无 pending 的故障
生成，STOP_ACCEPT 的代次及令牌均为 0。不能据此证明远端收妥 STOP。
上述 11292 µs 是两处采样的间隔，未确定 CM 撤权时刻。保留原 FAIL。

#### MEMBER_HISTORY 判别范围

**待测。** 保持 309 的 TX_RETIRE 实装。方格 G 原有四点观测之间可能发生
清零或覆盖，追加任务空档双读，以判断先收段和带载段是否有合格非空、
bit0 和其他拒收。非空只按原厂合格分支计。两端错误类均不可直接定性为
MIC、发送确认或同一个包。暂未增加试跑、调试停点或 IQ。

**固定镜像依据。** bmic 79ff4ed4… 的成员 +232 游标先于 16 槽存值推进，
0x3cdac、0x3ce40 与 0x3d1be 之间可能看见半次写入。0x3d1e4 清游标又
早于 0x3d228 的合格计数。+154 单列，+156 为 +158 子集。程序只读
原有所有者下固定成员范围，复读首末 16 个半字，存值掩码 0x3b7f，
分支掩码 0x3b3f。推导只取相邻可信区间可能写入集合的交集，保留
未解决数。事件组进度、计数与清表各自核对。首末端点之外不外推。

**主机。** artifacts/ws63-audio/hi3372-member-history-host-20261214
的 host.sh、full.log、source.sha256 对应三个 ASan/UBSan 夹具、
关闭时对照、错误配置拒绝及 9 项 Python 测试。旧 MEMBER_CLOCK、
TX_RETIRE 观测仍按 320 B 解析，不能输入 7400 B 解析器。旧 RX_HISTORY
两次前缀有重合，不相加。尚需核定 SDK 实际链接空间、签名、同一成员
身份及退场读数。该诊断不参与回调、消费或资源判定。

#### MEMBER_HISTORY SDK 和离线制包

源码 `2e9e29f76`。目录均在 artifacts/ws63-audio 下。
hi3372-member-history-20261214/checked.sh 给出 SDK 构建全命令，
该目录清单 SHA-256 为 1480f0e935a6004f93c0a982b36f00a18e59e8884fcda95fd01ac8c2ead5b305。
实际 ELF e4c05a557c9fdf93e09648b5300ec15d0f72eb13f7cf4642d43a80fd2582d251，
签名 0b820faa68dc9484b9eedc5b709dc93e6b5585e669589f0caa2548cf21c36067。
dispatch-link.json 仍指向原有 ICB 处理者。CM 记录占 64 B，历史记录
7400 B。与 MEMBER_CLOCK 的 BSS 末尾相比从 0x600179b8 移至 0x600196d8，
到下一 USB 段有 18728 B 间隔，不能据此宣称运行期可用堆。

hi3372-member-history-preflight-20261214 的 package.sh 仅生成安装及
恢复包，需给全新输出目录。离线执行
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B artifacts/ws63-audio/hi3372-member-history-preflight-20261214/check-pack.py`。
加载工具 39 项测试通过。初次独立复核误按文件尾取应用，已保存
failed-tail-assumption.log。SDK tools/pkg/packet_create.py 第 86、102、126
行表明每条后填 16 个零。按实际条目偏移 30852、镜像长度 1208320、
两个填充区分别比对通过。未修改包或期望应用。

保持 [0x2d000,0x154000) 共 295 扇区。新签名长 1207264 B，保留原尾
1056 B，整区期望 790cdf3d90dd1c883c5fbeaca23168998951189ab524b7386271f37f528c2038。
回退包逐字节等于 MEMBER_CLOCK 实读，含其 2128 B 尾，整区
55012035e0cb4f1ed10738e5822aac8d55fda1767f70775086c038fe2f71482d。
本节未执行刷写、重启或新互通。

### 2026-12-14　MEMBER_HISTORY 单次实装前冻结

方格 G 的源 2e9e29f76，bmic 79ff4ed4… 保持原厂版本。ELF
e4c05a557c9fdf93e09648b5300ec15d0f72eb13f7cf4642d43a80fd2582d251，
签名应用 0b820faa68dc9484b9eedc5b709dc93e6b5585e669589f0caa2548cf21c36067。
新 G 的安装及恢复包 SHA-256 分别为
30cfbbca77b52b8cda72d76136470fe211c5a149acd746a336f219317224c549、
d242d11fd6e2ef98282c7ec5d063e555a9297a7b8318e2e5590ff878ed18fce6。
T 为已装 23121309，源 b8b3ee89e，须重新读回 [0x230000,0x3c5000)
逐字节相等，整区 b72d8f9b6dc5bd50355f2649e1804c9d6c0842a3133a8508ee1909c11892078b。
两种 G 共用同一 T，按计划、G/T 镜像、旧回执和全新 AP1 与 Tcl 窗口共同匹配。

证据在 artifacts/ws63-audio/hi3372-member-history-preflight-20261214。
清单 76b0a5a405a24104ff8bce7ef187069e0950e3c574f777d639387701a53d9302。
README 的 verify.py 复核源、实链、封存的原始失败、两包及 295 个扇区。
offline.log 首轮保留 G 老夹具签名和 44 项数量未登记两处失败。
offline-final.log 通过 571 项、75 项和 Tcl，原四份配对报告逐字节不变。
这一步没有启动媒体。旧 G 断链后还要在替换前核对 42 项和双核镜像，
保留 local_stop_exit.authorized 失败，不准同一启动沿用。

固定 plan.json，SHA-256
00e3fabb491e861cd86697f262a213160148ca0d6f2bf2a2de04a31df0bc3a3b。
仅一次正常父连接。G 先收 400 ms，双方各名义 300 帧，320 B / 10 ms，
观察 30 s，故障即退，无第二轮，无 IQ。保持原保护、时隙、计数、缓存、
r1、2 ms 和 credit。新增观测只读连接管理回调和同成员的 80 ms 区间。
独立检验按事件半开区间，T 的 8001/0、8010/324 对 G bit0，合格空与
8008/324 对 G 合格空或 other，按 T 实际装载区间分界。同时保留前后
各错开一组的对照。direction.py 和 base.json 在本轮前已封存。
旧两窗原偏移匹配 6/6，错移各 2/6，只是待验证关联。拒收长度、实际
发射、空口同包、MIC 与跨板延迟不从聚合计数推出。接收合格、双向正式
回调和内容、数字消费、正常 STOP/RELEASE、两侧资源及再 START 仍分别判定。

### 2026-12-14　MEMBER_HISTORY 实板 1/1 FAIL

**实装通过。** 冻结提交 a5410f376。按上节原范围，309 只读，前后均在运行。
核对方格旧 42 项故障静止记录、两核代码身份和整区前像后，用 P2 原厂加载器
安装一次。实读 1208320 B，逐字节及 SHA-256 均与冻结值一致，保留原尾
1056 B。首次启动与 44 项核对通过。一次公告，一次媒体窗口，退出 0/0
仅为两个取证程序运行完毕。两块板均未再刷写，方格退场取证后恢复运行。
未访问 E310，未重跑。以下均相对于 artifacts/ws63-audio。

- hi3372-member-history-window-20261214 原始 354 项，清单
  `7d92c293e6f8919ca069b71c3205398ad328c52b1dc7657254235aa8208f0895`。
  含 plan、命令、实装前后读回、两端引导及退场、observe/23121309.uart.bin、
  observed-3372 下的原始记录。
- hi3372-member-history-result-20261214 共 42 项，清单
  `ba06376ce9909907b998ee43dae5dd7ec56a7d8b19beab0e2070762344450210`。
  paired.json 保留原判据退出 1。另四项复算退出 0，含 phase、directions、
  multiset 及 retirements。574 项方格测试、75 项关联测试、Tcl 通过。
  主机回放命令如下。check-reference.sh 另复核旧窗和本机指令，依赖原 SDK。
```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
q=artifacts/ws63-audio/hi3372-member-history-result-20261214
(cd "$q" && sha256sum --quiet -c SHA256SUMS)
bash "$q/evaluate.sh" check
python3 -B "$q/resource-recheck.py" | cmp - "$q/resource.log"
bash "$q/check-reference.sh"
```

**实板。** 同一已鉴权事务，G 代次和连接各 1、本地组 0、外部组 8、
成员 0x00a2、标签及槽 0。T 的 ACB 0、IOB 1、epoch 1。B2 instant
49320，PID 0x5ba843。正常 OPEN、实际安装、双向路径和 START 检查通过。
保持原有 2 MHz GFSK，双向各 13 tick，PDU 配额 327，业务每帧 320 B。
G 的四次 H 均 0。各时长取本机生成首末，不能相互相减。未通过第二代、
正常 STOP 和 RELEASE。无逐帧有效内容样本，无法判时延或 MIC。

|项目|方格 G|309 T|
|---|---:|---:|
|实际生成 / 公开受理，计划各 300|68 / 68|99 / 99|
|首末生成跨度 µs|668534|978610|
|Host ICB 入口 / 原生入队，按各板所见|0 次入口|0 次入队|
|有效回调 / 消费 / 补零|0 / 0 / 0|0 / 0 / 0|
|最终额度|16|2|

**G 本机。** CM 的两次回调绑定代次 1、连接 1。缓存版本、公司、子版本
是 1、0x006c、0x00a3，G/T 同步单播位均为 0。私有报告状态 1，
私有位未知。不能将私有查询失败解释成对端特性全零或媒体拒收原因。
原四点中的事件 50 首尾 starts 从 50 变 51，该点独立检查未过。
历史的 13 个双读采样有效，末点事件 109 时 G 本地仅受理 60 帧。
累计 11 次合格空、0 合格非空、62 次 bit0、36 次 other。没有全程分母。
事件 26 已累计 12 个 other，当时未产生 G 业务帧。保守交集可归属的
23 条均为 0x0010。另 13 条不赋值。事件 34、68、76、93、101 结束的
五段 starts 增量与 code9 差一，原判据保留缺口，其余重置及发布歧义另记。
最后保留的 0x0050 只说明槽内容，不能指定是哪一笔。G 的槽仅保留掩码，
不能补上原始 DONE 位，更不能直接命名为 MIC 或 CRC。

**T 本机。** 115 个 RX 描述符中合格空 46、合格非空 0、0x8001/0 共 13。
长度字段 324 的 56 个均被拒，分为 0x8010 共 54（首次事件 52）、
0x8008 共 1（74）和 0xa000 共 1（59，原始 0xa080）。
服务、周期准入及交付均无输入，首个已定位的中断在原生接收判定。
装载事件 13～110，98 张票均安全归还，36 张本组、62 张后一组。
一张公开票下交前取消。98 次 UNCONFIRMED，最终 TXPD、缓冲、队列均归零。
组 59 未分类，原三种移位对照均无完整支持，不套用上次 98/98。
事前区间对照有 7 段合格，同组 7/7，提前一组 5/7，后移一组 3/6。
这是条件相关，不能证明同包、实际带载发射、精确窗口或链路层 ACK。

**清退。** G 的 68 笔有 67 笔在活动期配对，DOWN 时尚余 1 笔，
其后实际 0xa4 归还，额度 15→16。同组清退完成状态 0，Host 组数和
链表归零。local_stop_exit 仍 authorized=1，12544 µs 后在 peer_stop_exit
观察到 0。旧门槛仍 FAIL，不能据此认定正常 STOP 响应、允许重用或正常
RELEASE。T 本地核心距最近有效接收 1000386 µs 时记录超时，端点 -8，
原生 -9。保留故障隔离，不再运行同条件试验。下一项检查协议版本选择与原厂
受保护路径的实际配置。缺失加密结果的原厂分类和线上字段所有者仍各自待证。

#### MEMBER_HISTORY 退场复读与独立敏感性复算

677774243 经 140 项离线检查后进行一次已断链状态的 HSLink 复读。读取
前后 MCPU 均运行，恢复后 P2 和探针无占用。两份镜像身份及 44 项同代次
数据与原始退场相同。无启动、刷写、媒体或 IQ。G 的第 68 笔在 DOWN 后返回，
T 的第 99 次公开提交没有下交。原 local_stop_exit.authorized 检查仍失败，
只支持断链后隔离，未允许复用。两个目录均在 artifacts/ws63-audio。

- hi3372-member-history-isolation-20261214，清单
  `7fc8bff63b9116a38daf70454e4ad779765122f24aea125d2c03f4d685c90cf2`。
- hi3372-member-history-isolation-checks-20261214，清单
  `692065ed39b7231d922ce78cf3116c4892e13b6901d97fd8cd64d24f0c1038a2`。
  edge-59 从封存字节独立复算，保留完整 controls 不支持的结果。

事件 59 归还的是 58 装载的 46 号票，事件 59 装载的 47 号票在 60
归还。两者均无归还发生阶段的完整证明。三种相对位移共同可分类的 94
笔上，同组条件关联 94/94，前后错一组各 80/94。另四张票不能默认匹配。
两轮按归还组推算的索引各自与 98 笔描述符低七位相符，不能从此推断
真实发射时间、发射信道、ACK、MIC 或接收下交。复核命令仅访问本地档案。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
d=artifacts/ws63-audio/hi3372-member-history-isolation-checks-20261214
python3 -B "$d/edge-59/check.py" | cmp - "$d/edge-59/result.json"
python3 -B -c 'import json, observe_3372 as o; p=o.MEMBER_HISTORY_ISOLATION; assert o.check_member_clock_isolation(p)==json.loads((p/"isolation.json").read_text())'
```

#### 2026-12-14 两种 2 MHz 子信道图能解释哪些拒收

**静态。** 本机签名 bmic 79ff4ed4… 及 25 段匹配字节见下述 controller.code。
0x6cb02/0x6cb94 处理 0x0192/0193，0x69c2c 在特性未就绪时有默认返回真
的分支。0x3c71a/0x3c7fc 读取父事件扩展 +34，选择直接掩码或相邻合并。
0x3f068 使用 +35 的路径与运行期 B4 有关。单凭长 B2 或 CM 私有状态 1，
无法恢复这两个字段。不能据此伪造能力、改写父图或重设安全状态。

**实板旧记录。** 9 个窗口各两次方格 AP0 的低 76 位都与各自的首版图取掩码
相符。整次读数跨事件，仍保留 whole_read_equal=false、另一次 LIVE_MAP
不稳定及旧 FAIL。MEMBER_RX 的样本中父图已到第二版，子图与第一版相符。
本轮 MEMBER_HISTORY 没有 G 的 AP0 图，不能用其他代次的图代入。

**条件推导。** 按本轮 T 的真实 PID、anchor 和图推算 115 次事件，两算法
在 23 次有分歧，其中 10 次仍收到合格空描述符。首次非零错误长度在事件
52，两者均给出 RF 24。按 56 个长度字段 324 的拒收计，两算法有 47 次
相同。54 次 0x8010 中有 46 次相同。仅这两种选图差异无法解释全部拒收。
不同端同号事件、跳频预测及错误描述符均不足以判为实际同包。下一项在
双 WS63 上隔离相同的 GFSK 2 MHz、13+13 tick 与受保护 opaque 媒体，
保留普通 0x22、CRC 和相位约束，独立检查首八事件。其结果不替代方格互通。

复算基线 519702c8f，无新启动或 IQ。8 项清单 SHA-256
`9bd90dacb4ec93eecd814bd1ccdcdf91e4af92d65ee1eac5af507de33785d88f`。

```sh
d=artifacts/ws63-audio/hi3372-member-history-map-20261214
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$d/inputs.sha256"
python3 -B "$d/replay.py" | cmp - "$d/independent.json"
python3 -B "$d/counts.py" | cmp - "$d/counts.log"
```

### 已有两端带载拒收的交叉对照（2026-12-14）

先隔离一个可验证的问题。同款 WS63 能否在受保护的 FT1、GFSK 2 MHz、
每方向 13 tick、合计 26 tick 下，经两端原生安装、正式接收和数字消费完成
320 B/10 ms 的双向媒体。历史 1 MHz 和 PSK 4 MHz 不能回答这一点。
复用现有配置表和安全数据面。两端校验完整父图，子图采用有效中心投影。
预留 G 26、T 30 tick。模型按 327 B PDU 额度再保守预留 4 B，1382 µs
加间隔 125 µs 取整。业务长度、描述符长度与实际空口长度分别核验。

与方格有明确差异。使用 WS63 双端 ESTABLISH、当前保护路径的 CRC 初值
0x555555、20 个父事件提前量和投影随父图变化。方格为原厂 B0/B2、
实时父 CRC、40 事件基线和 B2 图。两板回调正确也不能单独证明方格同步、
完整性或封装。无额外 E310 采集。保留原有 BODY、PSK、方格固件和判据。

构建说明见 tools/ws63_audio/README.txt 的 --pcm-gfsk2m。隔离候选主机测试
ASan/UBSan/LSan 默认池 1825/1825、1440 池 1826/1826，构建参数 3 组
共 22 例。模型检查双角色 80 个相位、父图与投影、过期及身份不一致时拒绝，
未执行芯片内调度器。artifacts/ws63-audio/gfsk2m-control-host-20261214/
的 17 项索引摘要 fafb3432bcf4070c1ba886f8ce51a10ff7bacc95d9371948d1bc0f5e19e0e650。
SDK、设备和互通结果分开记录。

#### 首个 2 MHz 候选的链接审计拒绝

83beff270 的 build-gfsk2m-control-node1-20261214 已生成 ELF
`be34aabe94f48233b595291cf9a0e0b6b026636a3d84c6eecc97f53ee5bb5b2d`。
SDK 打包后审计失败，未刷写，未开始 node2。保留 audit-error.log 和
driver-command.json。原检查按完整 C 名查找，漏掉 0x28c486 的直接调用
receive_identity.isra.1 及 0x260860 到 arm_stream_deadline.isra.10 的尾转移，
连同这些函数中的 6 个实际调用共 8 项。新检查要求每个名称唯一、有界的可执行
符号，地址与反汇编一致，真实跳转且前后为同一特化实例。保留拒绝的假符号、
重复实例、函数外数据与错误目标测试。

仓库根目录用 PYTHONPATH=tools/ws63_audio python3 -B
artifacts/ws63-audio/gfsk2m-control-build-20261214/recheck.py 加该构建目录
可重放本次静态核对。8 个站点均匹配，36 项工具回归通过。11 月 17 日的
build-body-capture-opaque-node1-20261117-r1 旧版 arm_stream_deadline
确实没有直接调用 audio_backend_next_playout，按当前规则应拒绝，未改原报告。
不会用重放替代重新构建与完整审计。

#### G301/T305 受保护 2 MHz 单轮冻结（2026-12-14）

使用 e1251eede，根目录 artifacts/ws63-audio/。本轮为方格带载异常的独立
WS63 射频参数对照，方格与 309 保持原状。两端串行 SDK 构建、清单内
1292/1294 个文件及 8 个有界调用站点均已核对。node1 签名应用与前次审计
拒绝版逐字节相同。gfsk2m-control-pair-20261214/sdk.py 保存构建入口及顺序，
不能覆盖已经存在的目录。gfsk2m-control-check-20261214/ 保存离线演练、
原反例与 263 项通过的工具测试，20 项模型破坏均拒绝。两份新 ELF
实解析各 13 个公共退场字段。离线演练禁用设备会话，未作实板推断。

|板号 / 角色|构建目录|签名应用 SHA-256|FWPKG SHA-256|
|---|---|---|---|
|23121301 G|build-gfsk2m-control-node1-20261214-r2|d3c9b90fa4c3eccfc6f87975f4d4bbe767841c33d58eabbe7d2939ebf898f87d|54166d2f0fe5e58895edc869952f4c221dc884fe82ca2779533f304dbd246d2d|
|23121305 T|build-gfsk2m-control-node2-20261214-r2|76b880a98befd880a5e85a40c2acde35b92ad267756bc2ae172aeb6d7cd9f746|1fcb333e0bd97ab1ec26794fc0c5f14a4ac60f03a4ab235ca4132da14dbff71c|

- 单轮、无自动重试。已鉴权双向 16 kHz、单声道、16 bit、320 B/10 ms。
  源名义 1000 ms，缓存 60 ms，发送提前 5 ms，正常配对。先复位 305、
  后复位 301，最后一次复位后采满 45 秒。源时长另按实际首末帧报告。
  固定参数见 gfsk2m-control-check-20261214/offline-input/argv.json。
  不读取活动内存，不插入停点或采 IQ。
- 各自原身份、占用、静止、CPU、镜像和备份全部通过才写入。旧 301 为
  RX_WAKE、305 为 map-tx-cursor。备份起点 0x230000，末端分别 0x3e4000、
  0x3e3000。新应用均至 0x3bd000（扇区上界，不含），完整回读应等于签名
  文件加当扇区擦除尾并拼接未写区原字节。保存原应用和恢复包。固件启动
  可更新固定对端的 SDK 绑定，应用区备份不恢复配对记录。烧录期间不运行
  控制工具。任一准备失败停止后续写入与实验。先确认两端空闲再做受控启动。
- 必须有同一代完整提案、两端首事件父图及投影一致、启动状态、PHY 及
  CRC 读回、授权、双端合格非空、正式内容核验与数字消费。离线独立复算
  每方向最早 4 个 CRC 样本，其余依赖端点逐帧检查。诊断要求每端至少 100 帧
  且无错误、重复、补零、取消、迟到或跳帧，正常 STOP/RELEASE、2 额度归还。
  缺证、非正常清退或重启保留 FAIL。原始 control 判据、所有提交均消费、
  TX 成功另列，缺一不记严格通过。保留诊断未知结果、硬件差异与 M0～M5。

#### 受保护 G301／T305 单次实装与结果（2026-12-14）

源 e1251eede，冻结观察器 b56a3b916。上节两份镜像均按原计划实装。**1/1 FAIL**，
未重试。此次无方格、309 或 RF 操作。原始控制结果与 2 MHz 独立判据均为失败。
通用 pcm_review v1 只支持默认单流，明确拒绝了此模式。不能把观察脚本是否运行
当成测试结果。应用回调层面两个方向都出现了经端点校验的有效内容。

|方向|源首末跨度 μs|提交 / 原生退休|对端 native 交付副本|正式回调 / 消费|补零 / 内容错误 / 重复|
|---|---:|---:|---:|---:|---:|
|301 → 305|990520|100 / 100|100|100 / 100|0 / 0 / 0|
|305 → 301|1009530|102 / 102|100|99 / 99|0 / 0 / 0|

- 观察 45.020260 s，单次启动。组装前原始板号和应用全读已核对，恢复包留在
  gfsk2m-board-20261214/restore。301 的 new/23121301 首个 AP1 读回**失败**。
  0x235e14、0x235e24、0x235e28、0x235e30 四个字均读为小端 0xffefeeee。
  停止写入后在同一次启动上用独立进程复读，三次 128 B 局部读取与两次完整
  1,785,856 B 读取全部匹配，历史字段保持 26。未重刷或复位，不能认定首次读错原因。
  305 在独立启动等待结束后读 1,781,760 B 一致。签名、尾扇区填充和未写区分别比对。
  两端准备和退场各 13 个公共资源为零，CPU 均恢复运行。单板等待超时在配对试验之前。
- 首八事件和父图、组 80、事件 26、先发 13、GFSK 2 MHz、首组同步字和安装检查通过。
  CRC 首次前后及末次均 0x555555，分别 260 次检查、0 差异。两端事件 3 各一次
  0x8081，掩码 0x8001。该笔早于首装，RX_ERROR_ROW 的 rx 是时间，长度未知。
  301 首装 e14、305 首装 e15，对端各自记录相同事件的首个合格 324 B 描述符、
  320 B 交付与前四次正式回调内容 CRC。T 先接收再装载也能成功。无独立同包 RF。
- 301 的 RX_CUSTODY offered=102、blocked=2、copied=100，RX_DRAIN_NATIVE
  blocked_descriptors=2。服务收到 100，stopped=1，实际推入 99。代码对应
  ws63_native_iob.c 的 rx_paused 和 ws63_service_channel.c 的 rx_stopped。
  三帧是停止边界计数差，缺少逐帧身份。暂停处分支在长度检查前，不能将 102
  个入口都定为有效 320 B。两端 STOP 已交付尾帧各 6/4，均消费，零尾帧取消。
  STOP_TAIL 最大本地超期分别 2334/9206 μs。正式 STOP、RELEASE、断开均返回。
  TX 100/102 全部 UNCONFIRMED，均归还两额度。栈采点最高 3496/3780 B。
- 301 映射相位落组 99/99，前四个均 +1613 μs。305 的事件、SED 都匹配 100/100，
  但相位落组 0/100。前四个为 −3、−3、−2、−2 μs。相位为投影时间与组首之差。
  保留 checked_identity 失败及原数值门槛，不用容差覆盖。无物理时钟误差上界。
- 结论限于不带软件 BODY 的双 WS63 受保护路径。方格的 B2、父 CRC、排程、
  发送端和保护实现仍有差异。不能宣称跨芯片、标准封装、时延或 99.9% 通过。

从仓库根目录离线回放，原始完整命令和阶段回执见 gfsk2m-board-ops-20261214/
与 gfsk2m-board-20261214/used。禁止重复执行硬件驱动。

```sh
a=artifacts/ws63-audio
for name in gfsk2m-board-ops gfsk2m-board control-gfsk2m-g301 gfsk2m-analysis; do
  (cd "$a/$name-20261214" && sha256sum --quiet -c SHA256SUMS) || exit 1
done
d="$a/gfsk2m-analysis-20261214"
bash "$d/review.sh"
python3 -B "$d/outcomes.py" | cmp - "$d/outcomes.json"
```

四个目录的 SHA256SUMS 哈希按上述顺序为
```text
4cd989e9bfe1aed6eea90a585a9663ee1743326d7710ab88c028e4169ebf166f
8ccf9e5e5f700b6a657c0549cf02e7d04f7a48c4f99a2a4d296e300ed55147ec
6506fa941de2b5edf1e386b5af60991fc3bba0fb85559ba5d7f3174229f4ff78
c87961986a030d31df949f431705df5a20a9fdebe05c2f50bb51ca5c62b7cd30
```

#### 首次非空前的组-成员关系（b56a3b916 封存回放）

hi3372-member-sequence-20261214/ 下 review、sequence、first 三份独立结果，
索引 55f060d47ea4fe82d52c6b329dedd36cf55e483b7995e81d0c07047de8bf4130。
在原绝对路径及对应读者版本执行 bash artifacts/ws63-audio/hi3372-member-sequence-20261214/replay.sh。
十一轮回放保留原判据及不可归属点。MEMBER_HISTORY 的 G 首次 A4 提交入口
7,096,415 μs，starts=50→51 的两次读数本地时段 7,097,398–7,097,726 μs。
两读跨界，不算合格整组样本。按本地 33,563 Hz 和单 tick 做敏感度分析，
相对首 A4 为 953.431–1340.762 μs。该值没有跨板意义。T e51 为首个 324 B 之前
最后一笔合格零长，e52 首见拒绝的 324 B。下一处直接缺证是 G 在排程时是否
看到待取项、T 边界处描述符原字及状态。旧 A4 受理、累计值和时间接近不能确认实发。

#### 方格首次带载前后队列的有界观测（2026-12-14）

用 hi3372-member-queue-host-20261214/bmic.py 对签名 bmic
79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36
复核 14 个指令范围和文件映射，结果 bmic.json。0x3bcbe 追加后在 0x3bcc8
更新成员 +369，0x3cd68 进入选择路径，0x3bcfa 取头，非空在 0x3bd0e
增加 +178，随后才查 DONE，可能无可用项。+178 增量支持“调度见过非空表”。
+369 是瞬时读数。两者都不能指认发射。0x4e6ca–0x4e6f0 和 0x3c2d2–0x3c354
表明首标志、序号、目标不是一次发布。只在同成员、两个发布标志均已观察、
本机已有受理、两个单项条件成立时才额外读取组 +92/+96 和成员 +40/+376。
重复读一致、相关事件计数闭合、首 Host PSN=0 以及相邻有效点佐证时才输出
首目标候选。没有跨板匹配、解密、修改 Controller 状态或沿队列指针追读。

原 44 点、80 ms 及距下次期限至少 2 ms 的采集条件不变。仅前 8 点增加
8 至 20 次标量读取，整轮至多增加 160 次，记录增加 392 字节。真实用时待测。
主机复现见同目录 host.sh、replay.py、all.log。原版、时钟、历史、队列四组
C 夹具通过 ASan/UBSan/LSan，负配置被拒绝。580+75 项工具测试和 Tcl 通过。
重放原 13 点及其失败，合成尾部只验证解码。没有新实板或 RF 结论。

#### 309 首次 324 B 前后的 RXPD 观测入口（2026-12-14）

TX_RETIRE 与 MEMBER_HISTORY 的 T 仍是相同镜像。对原始 UART、分支轨迹和 G
首个 ICB 的离线重放见 hi3372-rx-boundary-host-20261214/replay.py 和 replay.json。
两次 G 首项均为 320 B、A4 内层 324 B、记录总长 329 B、PSN=0。T 首个
非零长度字段分别在 e50 和 e52，紧前一笔均是合格零长。此前既未记录这些
描述符的 +4 原字，也未确认 G 对应的发射事件。

新增 309 专用构建开关 --vendor-rxpd-window。复用绑定、描述符号、事件和
退休后报告入口。保留前两项，以及首个 DONE 且 +26 高 11 位非零的前后
各四项与当笔。原字段外只在 DONE 且采样尚未封口时读取 +4 半字。负状态
可能留旧值，未 DONE 的空白无有效性。完整原字、时标、事件轨迹与溢出
分别审查。每份增加 224 B，最多 12 行退出日志。无逐帧输出、应用回调、
主动对时、加解密操作或新数据池。此开关没有变更负载、维护期限或调度规则。

核查目录同上。正式主机 CMake 两池 1826/1827 项均过，含合成事件回绕、
缺 DONE、冻结边界和所有权检查。原三种模式 GCC 对象比较一致。初版辅助
夹具的 app 和 config 来自旧 TX_RETIRE，已留差异并换回 050119e82 基准
重测。current.log 核对退出行格式，cli.log 记录同版命令和六种拒绝。
主机覆盖不代表新固件已实装或证明拒收原因。

### 2026-12-14　MEMBER_QUEUE 与 RX_EDGE 配对冻结

原 MEMBER_HISTORY 失败和 44 个对象的故障隔离保留。新问题是 G 发生器
和 A4 下交之后何时出现成员队列变化，以及 T 首个非空描述符两侧原字
是否支持空帧到带载的过渡。两端只增加有界观测，不据队列非空、链头、
DONE 或接近的时刻认定已选中、发射、通过认证或交付。

- G 使用 050119e82，签名 efcff506…，ELF 83abfd1e…，bmic 79ff4ed4…。
  仅改应用 [0x2d000,0x154000)，原版尾 848 B 保留。预计整区 7fcae5c5…。
  MQ01 扩展 392 B，44 个对象地址不变。旧对象 7400 B，新对象 7792 B。
- T 使用 a50da29d1，签名 bdb2716d…，ELF ebc559b2…，FWPKG 6cb02aa2…。
  在 [0x230000,0x3c5000) 先按运行中 AP1 读取旧版，再完整比对新版和
  1344 B 擦除尾。预计整区 54d8a337…。正常退休点按本 ELF 核对 0x3498b2。
- 保留方格 G、309 T、已鉴权父链、加密及 MIC、B0/B2、2 MHz GFSK、
  13+13 tick、400 ms 先收和现有时钟、队列、缓存、期限与 2 个原生 credit。
  不改计数、方向与载荷。仅一次双端启动，零重试，E310 采集为零。
  30 s 取证，16 kHz 单声道 16 bit，320 B/10 ms，各端名义 300 帧。
  按板端实际产生区间另计，出现异常保留完整窗口并核对隔离状态。
- 板号、前像、固件、观察对象任一不符便不启动媒体。仍须同一成员双向
  正式回调、逐帧内容、数字消费、正常 STOP/RELEASE、资源与 credit 对账，
  缺证、缺帧、重复、补零、取消、未确认均分开。成功后才验证原通道重启。
  不影响标准 0x0022、B4、4 MHz、AUTO、延迟与长测的独立门槛。

以下路径相对 artifacts/ws63-audio/。完整固件摘要与源码在
hi3372-member-queue-review-20261214/pins.json，构建命令在
hi3372-member-queue-20261214/checked.sh 和 review 目录的 build-309-corrected.sh。
前次编译失败和最小修复另存于 build-309.log、check-scope.py。主机初轮
旧无摘要夹具触发 KeyError，显式按旧空摘要拒绝测试。复测 test.sh 共
598+76 项及 Tcl 通过，见 tools-r2.log。预检 hi3372-member-queue-preflight-20261214/
的 verify.py、check-pack.py 核对源码、安装及恢复包和 295 扇区。计划
plan.json SHA256 为 3b251ba4ada4faa68ce4d55d5a8be35ccb4af9b92c112bde3d7b3029fc5703a8。
截至冻结无新实板结论，预期哈希不作读回。

### 2026-12-14　MEMBER_QUEUE 实板 1/1，双向 PCM 失败

部署及观测提交 144e68cdb。唯一一次，重试 0，E310 新样本、RF 解码、
唯一同包关联均 0。以下路径相对 artifacts/ws63-audio/。

|项|直接证据和结论|
|---|---|
|安装通过|hi3372-member-queue-window-20261214/，下称 W。309 独立 AP1 写前 1,658,880 B 与前次相同，写后等于 bdb2716d… 的签名内容加 1344 B 擦除尾，完整摘要 54d8a337…。G 写前 44 项与历史隔离对象相同。P2 同时核前像和最后扇区，整区 1,208,320 B 回读等于 efcff506… 候选加旧尾 848 B，完整摘要 7fcae5c5…。读回见 W/{preimage309,readback309}/result.json、W/readback3372-verified.json。|
|原始错误保留|W/ram-loader/pmu.log 中芯片复位已发，OpenOCD 恢复 MCPU 失败，exit 1。未追加复位。独立 P2 完整接收 30720 B 加载器并返回 5a a5，应用安装完成，冷启动匹配 ACPU/BT 及 44 项。|
|控制通过|同一鉴权连接 1、G 本地组 0、外部组 8、标签和槽 0、成员 0xa2。T 父 0、子 1，父代次和子 epoch 各为 1。PID 2b2fde，instant 49400。B0/B2、OPEN、双向路径、两侧 START 证据齐。实测同步图及保护检查不推断密文或 MIC。|
|方格发送与接收|生成及受理 88/300，首末 871049 µs，开启至退出 894004 µs。A4 入口首 PSN 0、SDU 字段 320、DLI 324、记录总长 329。88 次 Host 进入与返回，event9 一致性未过。16 个自然采样点至 e135，双读耗时 268–417 µs。累计 clean 12（非空 0）、bit0 87、其他 36。15 项可归属分支掩码 0x10，21 项仍未归属。错误长度和 G 确切非空机会未知。|
|309 发送与接收|生成及提交 99/300，首末 979635 µs。135 个 RXPD，合格 45 全空，拒绝 22×8001/0、65×8010/324、3×8008/324。斜线右侧为 +26 高 11 位原始值，不能当作空口长度或有效机会。原生入队、服务推入及周期交付全 0。|
|正式交付失败|两端有效正式回调、消费和补零均 0。无有效样本评价内容差错、重复或时延。30 s 仅是采集窗。T 的 last_rx_us 与流起点同为 8472416，fresh poll 检查 observed_us=9473070，差 1000654 µs，audio_core.c 的 receive_watchdog 报 -8。旧 poll_time_us 不作为本次取时。|
|正常退场失败|G 的 DOWN 仍有 1 笔，后归还，credit 15→16，0x2804 同组 8 状态 0，路径故障取消。local_stop_exit 与 peer_stop_exit 的 authorized 都为 0，间隔 179 µs。原 RX_BASE 故障门槛通过，未见正常 STOP 响应或 RELEASE，未重启。T 99 笔装载、退休、收集均齐，结果全部 UNCONFIRMED，未下交取消 0，故障后两额度和全部池归位。保留活动期的 credit、pools 等失败。|

**边界判读。** G 本地首 A4 观察为 7074915 µs。install-check 点 2 在
7075720–7076047 µs 只读到 e50、双基准 50、已受理 1、H=0。此前 MQ01
e42 尚无队列。在 e51/59/67 双读中已受理 2/10/18，+178 累计 1/9/18，
深度 0/0/1，base=50、offset=PSN=0、target=51/59/67。分点推算均给 50，
但 e42→51 的 starts 增量 8 与 code9 增量 9 不等。正式首目标仍为空。
+178 计的是 DONE 过滤前查到非空头，未证实际选择和发射。7 个可比较
区间同组 7/7，±1 各 6/7，未据此分配包身份。

T 的 W/observe/23121309.uart.bin（5fb3ed5e…）按 n 排序。e47–49 槽
1/3/5 的原字为 80c0、0004、0010（状态、+4、+26）。e50 为 8081、
0000、0010，时标原字皆 0。e51–55 为 80d0、0000、2890。三个槽的
+4 都有变化。读取在原生判定前完成，仍须考虑拒收字段不可信。新 ELF 的
0x349c68/78 和厂商 OAM 行 951 为合格路径中 RXSN、NESN 及 rxbit 参数
提供直接指令依据。+4 的 7:3、12:8、15:14 分别提供前两项、第三项低
两位。未采 +24 的 bit6，完整 rxbit 保持未知。拒收行仅保留位投影，
不命名为成功确认、超时、MIC 或 CRC。T 装载 e13–50 的 38 笔中有 6 笔
跨组退休，e51–111 的 61 笔中有 57 笔。原同组模型符合 99/99，±1
各 76/99。这是同板关系。历史 e59 的异常及原 FAIL 保留。

**复现。** W/SHA256SUMS 的 SHA256 为
1acb421952db135a8c3d158f56513c9fac2d5745f09c442e4082a8bb059ea69e，
378 文件。hi3372-member-queue-result-20261214/ 下称 Q，清单摘要
3f3dd1156585aa83ed115d83cb66f18c574047ffa73f1b241a3b9b5783ea6908。
用冻结的复核版本及原目录执行以下只读命令。不得重放 W 中的部署脚本。

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    q=artifacts/ws63-audio/hi3372-member-queue-result-20261214
    bash "$q/evaluate.sh" check
    python3 -B "$q/edge-cross.py" | cmp - "$q/edge-cross.json"
    python3 -B "$q/oam/check.py" | cmp - "$q/oam/report.json"

paired.exit 为 1，另五个回放入口退出 0。重放比较原 JSON 和原退出值。
主机 601+76 项及 Tcl 通过。下一步复核故障隔离、原厂算法与协议选择的
非敏感标识。两端保护均已使能不能证明实际逐包输入相同。保留空口责任、
标准互通、后续运行期更新、正常重启和 M0～M5 未通过状态。

#### 2026-12-14　MEMBER_QUEUE 故障后复读

复读器 67a8e4d98，固件和唯一媒体窗口仍为 144e68cdb 对应的 W。
先校验 W、应用区部署、T 的 AP1 最终账本和方格原始记录。两次 STOP
采样相隔 179 µs，授权均为 0。这次也通过原有 RX_BASE 故障退场检查。
保留此前三个档案要求的 1→0 差异。成员 0xa2 在 DOWN 时仍欠一笔，
最后一次 A4 返回后，已接受和已返回均为 88，及时归属仅 87。方格
额度 16，组 8 移除完成，两个方向已取消。309 交给原生的 99 笔均退休，
两额度归还，结果均为 UNCONFIRMED。没有正常 STOP 响应或 RELEASE。

**实板。** 确认 HSLink、P2 和 309 空闲后，使用同一 HSLink 的
--retired-member 入口只读一次，短暂停核后恢复。44 个记录和 ACPU、BT
两个身份块与 W 一致，前后均为 allrunning=1。没有复位、写 Flash、启动
新会话或采样 RF。可以在保留隔离的条件下安排下一版本冷启动，不能在
同次启动重用这条故障会话。新媒体轮次及新 RF 包均为零。

证据目录均相对 artifacts/ws63-audio。主机 602+76 项、Tcl 通过。
下列复核仅用文件，要求原目录和证据版本。两份清单摘要依次为
e9bf5a5361ef8af7e9243f1f77ce672584d0b108276f8d090b39ae70e05d8440 和
2bba5bd78784f1de009fa19946791d43ef169c03d11a72c437363345edd7aefc。

    a=artifacts/ws63-audio
    i=$a/hi3372-member-queue-isolation-20261214
    c=$a/hi3372-member-queue-isolation-checks-20261214
    (cd "$i" && sha256sum --quiet -c SHA256SUMS)
    (cd "$c" && sha256sum --quiet -c SHA256SUMS)
    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    python3 -B -c 'import json,observe_3372 as o; i=o.MEMBER_QUEUE_ISOLATION; assert o.check_member_clock_isolation(i)==json.loads((i/"isolation.json").read_bytes())'

### 2026-12-14　复用故障现场，核定 309 公开认证选择

**实板观测。** 在 67a8e4d98 的退场复读之后，不复位或启动媒体。
按 144e68cdb 的原实装核对 J-Link 23121309 应用区 [0x230000,0x3c5000)，
1,658,880 B 与 W 的 AP1 结果逐字节一致，读前后均 running。按同一 ELF
只读两次描述符摘要和公开状态。每次 224 B 边界记录完整匹配 W 的 UART，
包括触发 n=52、11 个物理槽的原始时间、事件、索引和三个描述符字。
两次 40 B 状态均为第 1 代、连接和 ACB 号 0，认证及配对各有唯一成功通知，
保护标志 0x0f00。终态 RETIRED，故障 -9 与原日志一致。认证回调报告
crypto_algo=2（AC2）、integr_chk_ind=0（同时加密和完整性保护）。
这补上了 309 父会话的选择证据，不能据此判定方格枚举或子链实际逐包输入。

**存储与指令。** 以 RX_EDGE 的 ebc559b2… ELF 为准。符号 parent_auth
在 0xa147a8，DWARF 的 generation 到 initial_authenticated 覆盖偏移
[352,392)。0x290748、0x290754 从成功回调参数 +16、+18 取公开枚举，
0x29074a、0x290756 写入 +385、+387。未读取前部私有材料区或整个对象。
同 ELF 的 boundary.11044 位于 0xa18a90，仅读 [544,768)。
AUTH_READY 本身不打印算法。若记录缺失、已换镜像、代次或槽记录不匹配，
不支持将另一轮的选择倒填到这里。单个连接代次也无法排除已重启。

**交叉复核。** 方格签名 bmic 的原厂公开支持入口与 309、301、305
实装来源见 support/，初值 [3,3,3,0] 有共同 AC1 和 AC2。公共枚举还定义
EA1 和 EA2，须区分枚举有效、位图支持和实际选择。原厂类型 0 标签和创建
未走类型 1 的算法参数接口。feature/ 的 125 份 309 串口索引未检出
足以确认反向版本的通知。方格缓存版本和 309 初值相容。私有状态 1 和
单播位未声明仍有相同成员排程及 Host 入队，不能据此改写能力。
在 309 e47–49、e51–55，RX 时间相对 e49 按 10 ms 投影，残差在 ±1 µs
内。e50 时间全零，缺该点。旧 TX_WIRE 两组条件解中有 6 个 G 方向事件
满足数据 CRC24 正确且 T 记录掩码 0x8010，不能移作本轮包或 MIC 证据。
本次新增媒体、IQ、CRC 解码和唯一关联均为 0。双向正式交付仍失败。

**复现。** 基线 ff2a54e64，主机 604+76 项及 Tcl 通过。相对
artifacts/ws63-audio，以下分别为现场、复核和辅助证据的目录清单 SHA-256。

    hi3372-309-retired-choice-20261214       1ed057dcc567dec230ea91e92b6d69fb6d5d92af268cb6d52b09d4b5906dbf0e
    hi3372-309-retired-review-20261214       b87e2de5520926d9be3f6985b52213d8c407fdfb0328c0a4e09a13e7f924b3af
    hi3372-member-queue-boundaries-20261214  b7436e245fe5817916b7529e01b55405db483d41e7ebf9b8f86d46e114a3e449

在仓库根检查各目录 sha256sum --quiet -c SHA256SUMS 后离线复核。
V/layout.txt 保存了字段布局，V/confirm-image.py 和 V/fields.py 只用于
原设备单次取证，不是离线命令。保留扩展到 EA 枚举之前的初次结果。

    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    v=artifacts/ws63-audio/hi3372-309-retired-review-20261214
    python3 -B "$v/replay.py" | cmp - "$v/choice.json"
    bash artifacts/ws63-audio/hi3372-member-queue-boundaries-20261214/verify.sh

下一步只在原厂公开回调中核对方格选择，独立确认同次同成员，保持实际保护
和调度。两个父层枚举相同也不能证明子链兼容。

#### 方格 G 的最小增量及主机验证（2026-12-14）

原 MEMBER_QUEUE 将 accepted=0 至 accepted=2 的观察隔开，期间 START 与
完成的增量相差 1。不能断言第一个非空头出现在 e50。仅在原第 2 号采样点
（accepted=1 时）夹读非空头计数与队深。第一份数据已经被 Host 接受。
观察的两对字各自并非原子，跨事件或计数不同不能分类为稳定。不能把头
计数直接当作本次 PDU 身份。CM 仍为原唯一所有者，只附加两个公开枚举。
合计限制为 8 B，旧 ELF 的 history 结束到 g_bhTaskStack 之前正好 8 B。
新镜像仍须验证实际位置和链接结果。未改变 G 先收 400 ms 或协议配置。

主机证据 hi3372-member-auth-host-20261214，基线 f6b9167d8，清单摘要
f4c0a091c77f5432dd9678b403fa34d8db2e996a27928e060320b9cb59a06f88。
首次 integration.log 的旧夹具对象比较失败，old-test-disassembly.diff 只见
断言行号变化。移动新增测试到已有断言之后，integration-fixed.log
确认旧 CM 和队列夹具对象逐字节相同，独立编译单元联测 14 种 CM 记录一致，
65,536 种公开字段组合、8 项错误构建、缺失和陈旧回调、队列界限通过。
见工具 README 的方格 G 主机命令。此时尚未构建 SDK 或启动硬件。

2026-12-14 MEMBER_AUTH 一次性现场冻结（尚无本轮交付结论）
-----------------------------------------------------------
目标仍为方格 G／23121309 T 的正常双向 PCM。上一轮 MEMBER_QUEUE 的
0 回调及异常退场原样保留。该轮通过冷启前隔离检查，未证明正常 RELEASE。
新增判别是同一次会话的两端父连接公开认证指示，以及方格第一次提交受理时
队列的两次独立观察。不改 IV、算法、加密、MIC、计数器、时序或报文。

* G 源 71025841eba5d79e42d6aa151c8e9c49c7c5270f，bmic 79ff4ed4…。
  hi3372-member-auth-20261214/checked.sh 是 SDK 复现命令。ELF
  a02ee4c129dabf56388b51eb6ab0fb98c15eb51205ae722c7b09e98234b44c53，
  签名 881aa99babb03d06cfed32761ce9736f7e4c8afabb98144c31d1cba11c306c21。
  [0x2d000,0x154000) 的安装和恢复包只覆盖此范围。安装目标整区
  0bcf52bc01b5b6276d4ea36e7b0f7142b3a354ae50861eac46332fa1ea1695c6。
  以实读的 MQ 原区作为恢复源，尾 576 B 保留。实装前旧 44 项必须与
  退场隔离吻合，实装后整区逐字节验证及空记录检查通过才启动。
* T 源 a50da29d13cc97c9fb1c896d520897c7b9e641be，沿用 RX_EDGE，
  不写 T。新 AP1 全区 [0x230000,0x3c5000) 与前一安装逐字节比较，
  绑定原固件、独立标记和本次计划。两端冷启，1 轮、0 重试、0 IQ。
  2 MHz GFSK，13+13 tick，方格先收 400 ms。每向 300 × 320 B／10 ms，
  30 s 为观察上限。按各自首末生成时间给实际跨度，缺数不能用名义值代替。
* 要求同组同成员、认证、真实 READY/START、两向正式回调、逐字节内容、
  按期消费、正常 STOP/RELEASE、完整资源与 credit 归还。首次队列读数
  需同代安装点 2 有效且 accepted=1，计数同事件且两次一致。只能证明
  局部读数。没有带载样本时不得以 0 错误判修复。最后如两端安全静止，
  可另核 T 公开状态，绑定本轮全区和全部 RX_EDGE 行，不读任何密钥。
  失败保留，故障退场不得充作正常停止，不手工清空资源。

均在 artifacts/ws63-audio/。构建清单 18ff2c28…，hi3372-member-auth-preflight-20261214
清单 2463eb09…，计划摘要 0bcbb40039e38dd1a442d5c13cee0efa22ff5743feea1d1b8f297673eaf11b9a。
离线重放用该目录 check-pack.py 和 verify.py。原 verify.log 是导入环失败，
延后导入后两次输出一致。hi3372-member-auth-review-20261214/layout
内有地址复算及栈帧差异，43 项未动，history 新区恰好截止于 0x600150c8。
旧读取范围会包括无关系统队列，已按签名隔离。suite.log 为 616+76 项
和 Tcl 通过，均为主机证据。实板输出仅限 hi3372-member-auth-window-20261214，
依次为 read-only、prepare-deployment、deploy-once 和 observe-once 四个
独占阶段，任何一项失败先封存。禁止直接重放现场脚本。

### 2026-12-16 复核 MEMBER_AUTH 实板结果及故障退场

**实板 1/1 FAIL。** 12 月 14 日部署提交 e4730536cd73e47429e44ecc4cf421b84ce70791。
方格 G 整区 1,208,320 B 逐字节相同，末 576 B 未变，冷启核对 44 项。
309 T 新 AP1 读回 1,658,880 B，摘要 54d8a3372997847cf69dc93491e2764fc023e98cc3641a3e4a97282bf9c93927。
本轮 T 未重写。G 本地连接 1、T ACB 0，组 8、标签 0、槽 0、成员 0xa2，
父链已鉴权，B2 instant 50280。双方 OPEN、安装、START 有证据。零新 IQ，
未取得唯一空口包身份，没有校准的跨端时延值。

| 观察 | 方格 G | 23121309 T |
|---|---|---|
| 源生成与受理 | 88/300 生成，88 受理 | 98/300 生成，98 下交 |
| 本地首末生成 µs | 7223519 至 8092547，跨度 869028 | 8638970 至 9607827，跨度 968857 |
| 接收 | 安装点 3 的累计 clean_nonempty=0。历史 36 次 other 仅 15 次可分解 | 原生 136，合格 44 次均取长 0，92 次拒收，未入队 |
| 正式有效回调、消费 | 0、0 | 0、0 |
| 尾部 | DOWN 前 87/88，最后一笔在 DOWN 后才归还，credit 15→16 | 98 笔安全退休，全部 UNCONFIRMED，credit 2，公开及原生池终态为空 |

G 的公开父链通知唯一，算法 2、完整性枚举 0。安装点 2 处于第 51 组，
accepted=1，两个独立观察的非空头累计与深度均 0。历史点 5 已到第 52 组，
accepted=2，非空头累计 1。其间的真实 TXPD 和对端逐包对应关系仍需验证。
T 的 18 个 0x8001 长度字段为 0。其余 74 个长度字段均为 324，其中
0x8010 共 69、0x8008 共 4、0xa000 共 1。首项 n=52，事件 51，原字
0x80d0、掩码 0x8010。错误描述符上的长度字段不证明有效载荷长度或 MIC。
未进入播放，不计为内容正确率达标。父链公开通知不能证明子链实际引擎输入。

**退场证据。** 本地 STOP 退出仍有授权，到对端边界才撤销。严格
check_rx_base_retirement 仍失败。故障移组返回组 8、状态 0，列表空、路径取消。
保留隔离对象，不宣称正常 STOP、RELEASE、旧路径清理或重启通过。
故障账本核验仅读取归档。部署以后的现场身份复核单独记录。

**复现。** 在仓库根执行。W、R、C 的 SHA256SUMS 摘要依次为
bd6a64991bf3fa9867446e208594611f87aff62c95102b1f83d2215499742575、
aa8f2953c0b17979158d539e27ade53138ca3d1cb6e608552ae08ca05b803653、
df59f5518d1f983e524bb9630af5635ce82b3bcafda3a1d04eb2b233d15cd24b。
R 的六份回放逐字节相同。paired 退出 1，其余五项为取证一致性通过。
C 的 68 项归档和工具测试、现场路径更新后的单项离线回归通过。

    a=artifacts/ws63-audio
    W=$a/hi3372-member-auth-window-20261214
    R=$a/hi3372-member-auth-result-20261214
    C=$a/hi3372-member-auth-isolation-checks-20261214
    for d in "$W" "$R" "$C"; do (cd "$d" && sha256sum --quiet -c SHA256SUMS) || exit 1; done
    bash "$R/evaluate.sh" check
    export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
    python3 -B -m unittest test_observe_3372.MemberHistoryInputs.test_auth_exit_keeps_failed_local_stop

### 2026-12-16　MEMBER_AUTH 两端公开选择复核

**实板退场复读通过，媒体仍失败。** 基线 f0ab6a6c0，复用 e4730536c
冻结的唯一一次实测。未复位、重刷、重新运行媒体或追加 IQ。G 的 44 项
与两份代码标记复读一致，前后 MCPU 运行。309 的 [0x230000,0x3c5000)
全区 1,658,880 B 与原 AP1 逐字节相同，SHA-256
54d8a3372997847cf69dc93491e2764fc023e98cc3641a3e4a97282bf9c93927。
按该 ELF 的字段布局，两次读取 224 B 边界摘要和 40 B 公开状态。
11 个物理槽、时间戳和描述符字逐项与本轮完整 UART 一致，前后均 running。
没有读取私有材料区。原始设备命令只保留操作记录，禁止作为重试脚本。

**同一事务。** 以 B2 与两侧已核验的成员绑定为依据。方格本地代次 1、
连接 1、组 8、槽 0、句柄 0xa2。309 本地代次 1、连接 0、ACB 0。
两端父连接公开通知均为 crypto_algo=2、integr_chk_ind=0。可以排除本轮
公开枚举不一致。不能据此判定逐链转换、方向、计数、引擎实际输入或 MIC。
本地 STOP 退出观察的是父连接授权。组退场和授权撤销是两个事件。
保留旧 local_stop_exit.authorized 失败、路径隔离及禁止同次启动重用。

**离线复现。** 以下目录在 artifacts/ws63-audio/，逐项校验 SHA256SUMS。

    hi3372-member-auth-isolation-20261216       ef16972d78fdb3fbb63aef18cdd617deddee986725495f9a50ba6f2a658152e2
    hi3372-member-auth-309-status-20261216      a7e05973cf27632c47e108c84c5a21bfe05215f8df0e8e901bc4283db774be37
    hi3372-member-auth-retired-review-20261216  70148fecfd3f51ae380d2cd29bf12f2fde5d7da51a16795a9969f63182467667

根目录执行。145 项主机测试通过。旧 MEMBER_QUEUE 单端回放保持逐字节一致。
本轮只读复核，不计新 SDK 构建、交付、RF 解码或唯一关联包。

    p=tools/ws63_audio/hi3372_peer
    export PYTHONPATH=tools/ws63_audio:$p
    python3 -B "$p/auth_choice.py" | cmp - artifacts/ws63-audio/hi3372-member-auth-retired-review-20261216/paired-choice.json
    python3 -B -m unittest test_auth_choice test_observe_309 test_observe_3372 test_media_layout

### 2026-12-16　从首个带载机会到原生内容分派

**实板留存。** 复核同一 MEMBER_AUTH，全程没有新的设备动作。309 的
UART 第 401～407 行中，e48、49、50 的索引 4、0、2 于 e51、52、53 复用，
每槽 +26 均从 0x0010 变为 0x2890，+4 从 4 变为 0。排除这三个原始长度
沿用上一次所观测槽值。没有有效的错误帧正文，无法排除中间改写或错包。
44 次合格均查询且返回 0，未查询、内容分派、原生入队、正式接收均 0。
另 92 次直接拒收，含 74 次原始长度字段 324，不能补调取长函数或推断 MIC。

**指令与推导。** 方格签名 bmic 0x3cd22 先累加 START，0x3cd68 经
0x3bcd4、0x3bb72 处理成员 +296 的等待队列，符合条件后加入 +308，
+369 表示就绪深度。0x3bd0e 更新 +178，后面才有描述符筛选。故受理点
2 的两个零不代表 Controller 未受理。以 START、code9、接收数均已闭合的
点 2、历史点 5 和 7 为界，三点事件 51、52、69，+178 分别 0、1、18。
若期间没有其他写者或复位，则 [51,69) 的 18 次 START 均看见非空表头。
G 同一区间累计 bit0 为 17、other 为 1。T 同号范围是 15×0x8010/324、
1×0x8008/324、2×0x8001/0。没有证明逐次最终选中的 TXPD、RF 发送或
跨端同包。保留旧 first_target_candidate 为空和原业务 FAIL。下一判别点在
实际选中、引擎及原生接收条件，不能用增加应用供给或提前首帧掩盖。

**分析器修正。** 旧辅助标志把合格且原长非零当作非空。合成 4 B 原长、
受保护取长返回 0 就是反例。v2 独立检查实际取长和分派，未查询、无所有者、
入队、应用回调和消费各自分账。历史例没有落入这项误判。37 项测试通过，
旧六份回放仍逐字节一致。未构建固件或增加媒体、RF 样本。

基线 f121c9dcb。仓库根执行，下列三个目录依次保留修复前侧线程分析、
主线程反例及修复后结果、方格 95 个指令位置与三轮原始字节独立核验。
前两份旧结果仅 media_evidence.py 输入哈希随提交变化，27 个区间表相同。

    a=artifacts/ws63-audio
    old=$a/hi3372-rx-class-replay-20261216
    r=$a/hi3372-rx-class-review-20261216
    b=$a/hi3372-member-auth-boundaries-20261216
    for d in "$old" "$r" "$b"; do (cd "$d" && sha256sum --quiet -c SHA256SUMS) || exit 1; done
    p=tools/ws63_audio/hi3372_peer
    export PYTHONPATH=tools/ws63_audio:$p
    python3 -B "$r/replay-before.py" "$PWD" | cmp - "$r/review.json"
    python3 -B "$b/verify.py" "$PWD" | cmp - "$b/proof.json"
    python3 -B "$p/iob_control_evidence.py" --rx-flow | cmp - "$r/rx-flow.json"
    bash "$a/hi3372-member-auth-result-20261214/evaluate.sh" check

清单 SHA-256 依次为
02fcd8567edeef1c783a9137a6c3ec6a4bfdc229fc9fb9ae565c6d9b5cb53ec2、
1fc63be67dc5f922ec812ac66cb7e83a2478b20ebdcf7c57f7978ecd5f59f414、
a735008b4f427083ea1c5bd9e830039e38c91ed82779536f3af836fa1616598a。

### 2026-12-16　309 受保护套件对照的准入条件

现有 2026-12-14 目标下继续方格 G 与 309 T。保留 LINK_CHECK 与
MEMBER_AUTH 的零交付和故障退场结果。仍没有证据证明可为同一密钥安全地
采用不同的原厂逐链初始化。保持现有逐链隔离、方向、计数器和保护检查。
本项独立改变配对期算法选择，不能承担 IV 单变量结论。

* 标准与静态核对。T/XS 10002 V2.2.0 §9.2.2 及 10003 V1.1.0 §8.6.3、
  §8.6.7 区分能力、算法优选与协商结果。AC1 与 AC2 均为标准要求的套件，
  保留加密和完整性、128 位密钥和 32 位 MIC。优选权在 G。这里将 T 候选
  的能力子集限于一次隔离诊断，不能发布为产品配置或声称标准符合性。
  本机两端原厂 SM 的前三个算法取共同交集，同步选择加密、完整性与派生。
  即使与旧 AC2 轮有差异，也不能分离对称算法和 HA 派生的各自影响。
* 直接证据。原 T ELF ebc559b2 的 0x376dc6、0x33cf60、0x379fbc、
  0x376b1a 及 0x37b7da 对应读取、8 B 回执、remove、原厂回调解析和
  策略写回。+2 为命令额度，+3 为状态。0x37cf80 初始化最后一个字节的
  低四位为 5。样例设置为 4，不能整对象套用。固定 Host 库 b7f381be 的
  uapi_gle_set_secu_params 经 SAPI 同步复制 12 B，原厂 setter 写管理器
  +60..71 的配置项。区别于公共 sle_set_secu_param。它没有同版公开声明，
  仅用于固定版本诊断。核对原库哈希及五个实际链接对象与原库逐字节相同。
* 实现。仅 --vendor-ac1 冷启动。ws63_native_hci_owner 在真命令 remove
  前核对唯一 0x1c07、slot 40、状态、长度和公开位图 03 03 03 00。原厂
  remove、回调、计时器与命令退休后，在 audio_control 初次广播前的同一
  Host 任务核对 SM 默认值，保留原配对、KE、KDF 能力和高位。仅将加密与
  完整性两个能力掩码同时从 3 设为 1。调用一次原厂 UAPI 并逐字节读回。
  禁止活动期重配，冲突或失败关闭。既有初始已鉴权标志不能替代本轮 CM
  认证和配对通知。ws63_parent_auth 强制核对实际 AC1、HA1、双保护及
  0x0f00，再允许密封。方格的公开 CM 指示另行核对。没有记录密钥。
* 验证。基线源码 8899d1925。artifacts/ws63-audio/ 下
  hi3372-protected-selection-20261216 的 SHA256SUMS 为
  88b4f8a5e810f0638d37f2f64759f4dec895ee06b73519b678bcc25d6b6e4a87。
  在仓库根目录对该包的 stock、rv32 两个目录分别执行
  `python3 -B "$dir/replay.py" "$PWD" | cmp - "$dir/proof.json"` 均一致。
  QEMU 原始指令 8 项与组合 12 项覆盖正常回调、策略、分配失败、迟到、
  错状态及所有者。命令传输、分配器、时间、任务和输入均为夹具。
  hi3372-suite-host-20261216/host.sh 复用两档 ASan/UBSan/LSan 构建，
  1829/1829 和 1830/1830，清单 0c5a854346d1c286ea5c4aafe67f91ab0de6cc43ca30d61bd365eaa267928055。
  三个非法构建组合均退出 2。此提交尚无新 SDK、实板或 RF 结果。

判据保持实际两端选项与双保护、同父子代次、真实非空分母、原始拒绝分类、
原生内容入队、正式逐帧回调、消费、取消和正常清退分开。零非空或缺少真实
选择时，不能用 0x8010 次数下降判断改善。维持既有方格固件、先收 400 ms、
320 B／10 ms、时隙、r1、缓存、credit、2 ms 门槛。不重跑基线或新增 IQ。

### 2026-12-16　AC1 单次实板窗口冻结

构建已通过。仓库根目录下 `a=artifacts/ws63-audio`，`bash "$a/hi3372-ac1-prepare-20261216/build.sh"`
保存完整复现方法，目标目录须为空。候选 `build-fangge-media-309-ac1-20261216`
来自 7cff589e5fc38374480183c13723f1a7a8f48af0，仅比 RX_EDGE 多选套件诊断。
清单 1302 项大小和哈希一致，query-responder-link-audit.json 新增六个实调点
均为真。完整标识见准备目录 pins.json 与 observe_309.py、coupler_rf.py。

| 内容 | SHA-256 |
|---|---|
| T ELF | ef76a245ca7de25f6c83a1e24221f1b2e466a5cf42b5533b707e54cfbe8fb642 |
| T 签名应用 | 3384694a738decacfa82289eadf393888d83fe2ef710ca93c9e8eb1c66f1f145 |
| T FWPKG | 82c153716c7d8628e5cc164e84e5f5f695ceb6947512aecdc5e91d89f9b7febe |
| 预期整区 | 49d8328e319a90dd425b7c402d15c65ed631a5d4d471fe51278eb5adf32dc6e3 |
| 窗口 plan.json | 378bf215c1d0d1f7eab9de3ae781e583913d4316f1a1c3e22ddba7eb09dfe0dc |

沿用方格 G 71025841e 及原 MEMBER_AUTH 安装，先核对 44 个退场对象与代码见证。
309 T 仅 [0x230000,0x3c5000)，旧整区须逐字节等于 MEMBER_AUTH 读回，
新签名 1658816 B 加 64 B 擦除态。方格不改写。两端新冷启动，不能跨故障
复用。只执行 hi3372-ac1-window-20261216 计划的一轮，无自动重试和 IQ。
300 帧各向名义 3 秒，实际源跨度、有效回调与消费独立计量。30 秒是 UART
观察窗。先看双端选择及有效非空机会，再对照 TX 归还和 G 信用，故障退场不能
替代正常 STOP/RELEASE。本节仅记录实测前冻结，尚未写入或验证媒体。

### 2026-12-16　AC1 实板结果与故障隔离

冻结提交 `403cbbc4b`，只执行上述 1 轮。方格 G 原镜像不变。309 T 写前整区与
MEMBER_AUTH 逐字节相同，写后 AP1 整区符合上表，包括尾部 64 B。无 IQ。
同一次冷启动，G 父连接 1，组 8，成员 0xa2，T 父 ACB 0，双方本地代次各 1。
两端公开鉴权通知确认 AC1、双保护。确认 OPEN、START 后自动中止，原媒体门槛 FAIL。

| 观察 | 方格 G | 23121309 T |
|---|---|---|
| 实际生成及首末跨度 | 88，868928 µs | 98，969641 µs |
| 接收 | 最后可读样本至事件 135，合格空 13、bit0 拒收 87、其他拒收 35、合格非空 0 | 134 项含合格空 43、0x8001 原长 0 共 21，原长 324 的 0x8010 共 65、0x8008 共 5 |
| 上层与消费 | ICB 入口 0，正式回调、消费、补零均 0 | 原生入队 0，周期交付、正式回调、消费、补零均 0 |
| 发送与故障清退 | 88 受理，87 笔先于 DOWN，末笔随后归还，额度 15→16 | 98 提交、装载、归还和取走，均 UNCONFIRMED，两个 credit 归还，TXPD、buffer 与原生 RX 无占用 |

G 末次样本只覆盖 86 笔受理时的统计，不能补出错误包长度或完整空口发射数。
T 首个 324 的 0x8010 在事件 50。AC2 原轮的 69/74 与本轮的 65/70
都是非零原长的拒绝分类。两个套件均有拒收，仍无法把状态位直接归为 MIC。
G 同组故障删除完成，路径取消。保留 local_stop_exit.authorized=1 的原失败，
peer_stop_exit 时为 0，不认定收到 STOP 响应或完成正常 RELEASE。禁止同次启动复用。

仓库根目录执行 `bash artifacts/ws63-audio/hi3372-ac1-result-20261216/evaluate.sh check`。
配对验收退出 1，退休及原始入队分类各退出 0。原 MEMBER_AUTH 六份回放保持原值。
Host 侧 625 项、辅助 76 项和 Tcl 夹具通过，另通过一项 AC1 退场与负控。
三个目录均在 `artifacts/ws63-audio/`，以下为 SHA256SUMS 自身的 SHA-256。

* hi3372-ac1-prepare-20261216　d04b094567b5be0d43e51fe4e16b5ed4aab96d7ed2a1251df87a62091e8f8cc4
* hi3372-ac1-window-20261216　cdd457042f23bf09f2f37c6611687244f36a2eadb90106c5bc120a8f11c859b1
* hi3372-ac1-result-20261216　06ed23bb3b76e9c206bbe9d303ed7abf09daf885b93bb163b74ff5b4130953c2f

### 2026-12-16　方格父链已装 IV 与 309 的单变量诊断

**交接已核。** 以 fae82f7fc 新读一次方格 AP0，断开后停留的 44 个对象及两份
72 B 代码见证匹配，主核读前读后均在运行。未复位。hi3372-ac1-isolation-20261216
清单 863cb74224aa8df50a457f7e69ab6140bbcbcac038de32fee66840cd8153c1e3。
hi3372-ac1-review-20261216 清单 8751d2254d66f0c2cb2c263c484bb10e7bd083db13923056f73111fbaace684d。
本轮仍隔离，后续仅允许新的冷启动。

**边界。** 用户指定按原厂行为直接采用已装父 IV，限方格 G 与 309 T 的合成 PCM
实验。参考上文 bmic 0x54ac4、0x54b90 及 0x9712e。IV_LAST 只换顺序。
下个对照固定 AC1 窗口的原厂 G、认证、加密、完整性、同步字、方向、组规则、
先收 400 ms 及 320 B/10 ms。T 在已有所有权、双保护、身份、首次安装、计数
初态检查之后，核对当前父 SED 选择及原厂 setter 留下的四个半字。只在编译期
显式隔离的单成员实验中取这四个半字交给原厂子链设置函数。不改同步字、计数、
时隙、门槛、缓存、应用内容或数据路径。原安装及任务抽样分别验证目标输入，
用 PARENT_IV_RETIRED 区分解释，不能沿用旧的“逐链不同”结论。禁止同一启动重用，
包括中途失败。无材料导出。

**安全限制。** 本机 10002 V2.2.0 §9.3.1.3 规定 FT1 按各链的同步序列调整。
[CCM 的唯一性要求](https://datatracker.ietf.org/doc/html/rfc3610#section-2.1)针对
同一密钥下的完整 nonce。共享密钥和最终 IV 时，若父子同方向 39 位计数重合，
会有重复使用风险。不同的长度、时刻、成员槽或本地代次都不能消除它。
已有父业务，尚无相斥计数范围或独立子密钥的证据。冷启动、短测和仅合成
向量限制了暴露面，均不构成唯一性证明。此选项不得用于真实数据、发布、自动
重连、长测或安全验收。默认及标准路径仍采用不同链路的独立派生。产品需两端
逐链派生一致，或有原厂支持且经验证的独立密钥或计数隔离。不得以回调恢复
判为安全合格或确定 0x8010 的唯一含义。

**主机。** 基线 fae82f7fc，hi3372-parent-iv-host-20261216 清单
e9ba338b1e23ab48c00ade124fc82d5b4e1dfc0fec1fef79fe450e7c37017188。
独立进程分别验证正常、父或子变化、少写、使能失败，覆盖未授权组合、计数非零、
原生仍持有与同次启动二次申请。模拟原厂 setter、认证与 EM，没有无线引擎。
常规及扩展池 ASan/UBSan/LSan 分别 1834/1834、1835/1835。构建参数工具 16/16。
未在本次源码提交时宣称 SDK 构建、媒体或 RF 结果。

### 2026-12-16　PARENT_IV 实板前冻结

仅以下一轮为诊断。基线沿用封存的 AC1。方格 G 及其 bmic 不变，T 23121309
固定测试地址。正常鉴权、双保护、AC1、先收 400 ms、每向名义 300 帧，
320 B/10 ms，30 秒观察，0 重试、不采 IQ。只允许合成内容和一次新建成员。
若上一轮状态不符、读回不符或未确认观察所有者，停止在对应步骤。
不允许以本候选进入长期运行或常规产品。保留故障时的引用与终态。

| 固定对象 | SHA-256 |
|---|---|
| manifest.json | f118a51d8699dbdfad28cd04b93a4aa91c82ff1f5a3764b6e86e4ff03ff6f398 |
| T ELF | 7d0508f0ffc11c6c0320199756ae068b315731dd84efc4610870f0b087203f44 |
| T 签名应用 | 27cb5f1ab97b3f1e1933ce86692d072f2c7f76e43753dfcbd6d52b9bcbbdd414 |
| T FWPKG | ccb545d656053596fb43d8f9476edf49ff1f5e783db0f147c09a22b9f13800ab |
| 写前预期整区 | f08e85d85187d7ca8e0fcc04084a672a31ef0456c20a624204a051b754ed1f55 |
| 写后预期整区 | 78b9d61113866024f590169eb308729d19377ae92b86c73a561c027a7806b511 |
| plan.json | 32823490f697da27487566442a0d94e0dbdb278f550d482373832955b4941437 |

路径为 artifacts/ws63-audio 下的 build-fangge-media-309-parent-iv-20261216、
hi3372-parent-iv-prepare-20261216 和 hi3372-parent-iv-window-20261216。
源码 89db15816。准备目录的 build.sh 复用 AC1，输出名需未占用。1298 个文件
大小及哈希相符，47 个链接检查通过。copy.asm 中 0x290f10–0x290f2e 取 +54
起四个半字，0x2916d8 调用。0x2916e4/ee/f6 分别调用使能、密钥和 IV 入口，
0x29173c、0x291752 核对本地读回。未改父子同步字和方向规则。

应用长 1659200 B，需 [0x230000,0x3c6000)，尾 3776 B 须为擦除态。
新增末扇区两份历史读回逐字节相同，旧区须与 AC1 实装一致。写前另做全区
AP1 读取。已修正新档回读长度默认落到旧 0x193000 的检查问题。
工具回归 627、辅助 76 及 Tcl 通过，另重测 AP1 34 项含短读、超长、错代次负控。
判据按同组两个方向分别看非空分母、原生拒收及入队、任务回调与内容、消费、
补零、停止取消、信用及资源。额外要求同代次 PARENT_IV_RETIRED 与受保护
读回、双方公开身份相符。无有效非空时不得据零错误宣称修复。保留原 STOP
及媒体门槛，不把故障退场计入正常释放。本节无该候选的硬件结果。

### 2026-12-16　PARENT_IV 实板结果，双向 PCM 失败

仅按 ab5efeac8 执行一次，无重试、无 IQ。方格 G 镜像保持 71025841e，T 使用
89db15816 的合成流专用构建。写前 AP1 读取和上表旧哈希匹配，写后对
[0x230000,0x3c6000) 全部 1662976 字节核对，含擦除尾部，符合上表新哈希。
两个观察器正常退出。原始 PDU、身份及安装记录在窗口目录的 observe/23121309.uart.bin、
observed-3372/ 和结果目录 paired.json、flow.json；未记录密钥或 IV 值。

**实板。** 两侧均为本地代次 1。G 连接 1、组 8、标签和槽 0、成员 0xa2，
T 父连接 0、子句柄 1，通过同一 B2 关联，instant 50120。双端父连接
AC1、双保护，OPEN、双路径和 START 有证据。309 直接采用父链已安装输入，
PARENT_IV_RETIRED 指向同一父子代次，107 次本地检查全部符合，未读失败和
变更均 0。方格在事件 10、30、50、81 的四个观察点父子安装关系同源，
两侧公开同步字对应。只确认了安装层分工。两颗芯片引擎的逐包输入、
最终 MIC 判定和 RF 身份均无独立证据。

| 同一组观测 | 方格 G | 23121309 T |
|---|---|---|
| 产生、接受、首末跨度 | 88、88、868944 µs，源启停间隔 881975 µs | 98、98、968250 µs，末帧至观察停止 19407 µs |
| 合格非空与首次失败边界 | 最后双读覆盖到事件 134，85 项受理时累计 12 合格空、85 bit0、37 other、0 合格非空。16 项可归属 other 掩码为 0x0010，余 21 项未定 | 135 个描述符，合格 44 个取长全 0。0x8001/0 共 14 个、0x8010/324 共 72 个、0x8008/324 共 5 个 |
| 正式交付与消费 | ICB 入口、正式回调、消费、补零、尾帧取消均 0 | 原生入队、周期交付、正式回调、消费、补零、接收取消均 0 |
| 故障清退 | A4 返回 88，正常应用 87，DOWN 后末笔才归还，额度 15→16 | 装载、退休和取回均 98，均为 UNCONFIRMED，额度 2，TXPD、缓冲和队列占用归零 |

方格在先收阶段也未见有效回调。名义每向 300 帧，实际源提前中止，
30 秒仅供观察。没有可用于正确率、端到端时延或逐包归因的有效 PCM 样本。
T 的事件 50 原始状态 0x8081、原长 0；事件 51 见 0x80d0、原长 324。
前次 AC1 首个同类拒收在事件 50。两轮未取得逐包发送身份，不推断哪一端推迟一组。
旧 65/70 和本轮 72/77 都是非零长度字段的拒绝构成，不当作误包率。
同向带载仍在原生层拒收，切换 IV 来源不足以恢复，不能排除其它加密上下文差异。

**例外与资源边界。** T 票 88、89 在事件 101 的同一调整时刻 58218 归还。
票 89 的两个原始状态字均为 0，恰到期限低 30 位 50120 + 80 × 101 + 18。
即使该组接收为 0x8010，也不能按旧轮次的关联断定必在下一组退休或确实发射。
G 组 8 删除完成，状态 0，路径均取消。local_stop_exit.authorized=1，
12388 µs 后 peer_stop_exit 为 0，仍缺正常 STOP 响应、RELEASE 及重启。
复读 44 个故障后对象和两个代码身份均匹配，主核已恢复运行，禁止同次启动复用。
这项实验没有为同密钥、同方向下重合的 39 位计数证明 nonce 隔离。
不推广父 IV 复用，常规构建保留逐链派生，后续对照从认证的独立链路开始。

**重放。** 仓库根目录执行
`bash artifacts/ws63-audio/hi3372-parent-iv-result-20261216/evaluate.sh check`。
paired 退出 1，retirements 和 flow 各退出 0，历史 AC1 输出保持。主机 635、
辅助 76 项与 Tcl 通过。下列均为 artifacts/ws63-audio 下 SHA256SUMS 的 SHA-256。

* hi3372-parent-iv-prepare-20261216　10fbe5313f0f7670d5d997a1f0628d50898e1af2ee2d1439191403d75d31754a
* hi3372-parent-iv-window-20261216　a93c7b14fdeded214e9fd709de114a9e8087ab5ca8b9d07b21b85b4531f29f0e
* hi3372-parent-iv-result-20261216　7f69b61f332630be756270d1f481b37e8df29a45a3fa06b6499787c3cbfc3339
* hi3372-parent-iv-isolation-20261216　cc71886759e2c69713ddb00342c723c4dfde1cc21d0705d1c29423f6194db517
* hi3372-parent-iv-retirement-20261216　3c2c8a556079740fd4580c018e41c1604aea5b136bff28fa5cbda17d05aaa4f2

### 2026-12-16　方格原厂 v1 组配置的第 15 字节

**ABI 与实装修正范围。** 在 ed9f97ccd 的基础上检查实际 bmic Host 库
`b770a1dc…` 和已装 G ELF `a02ee4c1…`。输入 `a2` 是 16 B 配置。
原 `hi3372_peer_iso_group_program` 在 0x7005d666 指向 s0−64，
0x7005d672 调原厂入口。调用前仅显式赋值到 s0−51。
0x70137b98、0x70137b9c 从偏移 14 取值，复制到内部 +12，原 C 声明
却把该字节留在填充区。对应 `sle_srv_isom.c.obj` 的
`gle_set_iso_group_param_v1` +0x78、+0x7c。配套 libsle_service.a
`cb8a73d3…` 的 ssf_as_client.c.obj 在 .data..L_MergedGlobals 内
tele、music 表起点为 +0x1c、+0x2c，二者 +14 均为 0。

**修复和边界。** 只在固定 v1 增加 `host_byte14` 和位置断言，显式写 0。
没有给该字段指定未经核实的无线语义。原厂 `gle_aa_ios_set_group_param_v1`
+0x78 独立写零到 0x2811 正文 +12。原实装 0x7011f356 与 PARENT_IV
的 41 B 传输记录均符合。此次修复消除对未定义填充的依赖，不能归因到
0x8010 或用作重复实板实验的依据。

**验证。** 见 `artifacts/ws63-audio/hi3372-native-group-profile-20261216`，
SHA256SUMS 摘要 34048f67a69bef16dddbddb6afae58bdac85927847c25d77d2131330412e0738。
host.sh 含两种 API 各 10 项、既有唯一 Host 所有者脚本 85 项 PASS 及
相同的取消回执。Clang ASan/UBSan，控制器由夹具模拟。build.sh 在独立 SDK
副本生成 ELF 8c647aeb778ec7940e0d2c99be811adf26c206d10396199ec5b601f239b4cf10，
签名应用 97f8c1e168311ff3ddede7071e254218d37a91a036b3e7a6770d2b2973722bcf。
0x7005d5e6 直接写零到 s0−50，0x7005d66a 指向 s0−64，
0x7005d676 调 v1。未烧录，未新增媒体或 RF 轮次。重建时给两个脚本
使用新输出目录。check.sh 仅读原产物，校验绑定的文件版本。

### 2026-12-16　两向原生拒收的时间边界

复核 940b2872f 下的既有 AC1 与 PARENT_IV，未新增板测。两轮 G 的
首次本地生成之前，历史点 4 的 other 累计为 25 和 26。受理后点 2 的
累计才是 32 和 33。实际 G ELF 的 peer_local_audio.c 先调用 submit，
接受并记账后才采集点 2。中间各 7 次不能全部归到提交前。点 2 到历史点 5
只有 bit0 加一。T 在装载事件 13 至 49，两轮分别见 32、33 个合格空帧，
另有 5、4 个 0x8001。此分界仅用同组计划序号，不是对端同包或时差证明。

**条件推导。** 固定 bmic 0x3cdac 先动游标，0x3cdb0 写槽，0x3d1be 后计
other。clean 在 0x3d1e4 清游标，0x3d228 加计数；bit0 绕过两者。
若同成员按顺序串行处理、写入顺序可见且无隐式清零或回绕，历史点 6 至 7
只进 8 个 bit0，点 6 不应挂着一笔已动游标未计数的 other。点 6 游标恰为
other mod 16，最后一次 clean 前发生的 other 数受点 1 限制，小于 16，
故只能为 0。逐段再核双读、未写槽、游标、子集、区间增量和末次清零。
从初始空表到点 2 两轮分别可解释为 32 和 33 个 0x0010，随后 3 和 4 个
0x0050。均经 0x3b3f 分支掩码落到 0x0010。仅凭双读一致不能排除在途写，
独立弱假设复算见 anchor/result.json。原始相邻区间未决 20、21 继续保留。

**边界。** G 末次统计仍无合格非空，CM 的初始报告门限 16001 tick 尚未到。
309 的 ACB 在 bit4 路径有原厂 MIC 日志，IOB 在取长前只分 othererr。
不据此给 G 的拒收补长度或给任一方判定 MIC。T 的例外仍是票 89。
双向交付、消费、正常 STOP 及 RELEASE 原失败均保留。

**重放。** 见 hi3372_peer/README.md 的 --iv-contrast。639+76 项、Tcl 及
两轮原 paired/retirements/flow 逐字节回放通过，业务退出码仍分别为 1。
artifacts/ws63-audio/hi3372-parent-iv-contrast-20261216 的 SHA256SUMS
摘要 58242a05475f888395ca66b8444d36e2c5c90731f15f73f3afb490afbaa8f8a5。
contrast.json 为对照，source、anchor、cm、status-ref 为独立复核。

### 2026-12-16　同包完整性验算前置核对

**目标。** 方格 G／309 T 的下一次正常 320 B/10 ms 双向源和一次 E310 双路
同窗。保留加密、MIC、计数器、先收 400 ms、原参数和超时。PARENT_IV 一次性
对照已结束，不在正常链重用父 IV。以下各项独立给结论。

| 项目 | 所需证据 | 本阶段 |
|---|---|---|
| 选择写入 | 实装发行件、两端 ROM、分派行及实际指令 | 代码已核对 |
| 在役算法 | CM 与父子选择，安装后、首个非空、稳定期均需有效身份读回 | 未执行 |
| 同包 | 同一成员寿命、方向、事件、基准与序号，实际 TXPD、RF 数据、RXPD 相互唯一 | 未执行 |
| 发送 MIC | 用本次发送上下文按标准独立验算，实际空口正文及标签一致 | 缺受控验算入口 |
| 接收预期 | 同包在接收端真实上下文的独立验算，区分无效输入和不匹配 | 缺受控验算入口 |
| 原因 | IOB 同包原厂判因或能独立区分其它拒收的等价证据 | 0x8010 仍为拒收，原因未证 |
| 业务 | 原应用回调和字节、数字消费、停止、清退与额度判据 | AC1、PARENT_IV 原 FAIL 保留 |

**实机代码取证。** f6550fe06 基础上，在故障清退隔离前重新比对方格的
44 个对象、两份代码信息、连接已断及 T 的原生资源账。停放 309，不启动采集。
原空闲 MCPU 镜像窗口与参考不符，休眠时 AP2 不可用，两次失败单列
hi3372-algorithm-code-20261216、hi3372-algorithm-bcpu-20261216。
方格 PMU 隔离启动时读回 334 B 指令。只读符号边界内代码和已知指令见证，
没有读取参数或活动 SED。双核恢复运行，扫描完成无匹配，代次为零，未建组。
这一步没有 PCM 或 RF 样本。hi3372-ccm-boot-code-20261216 的
SHA256SUMS 摘要 b12af763333ec01ecf4611563039e48bddd22bd3cb8ea4cd6b962aeb54d03b34。
下次必须从隔离后空闲身份重新核对，不能把旧停放快照当作当前活动状态。

**指令复核。** 配套 bmic 79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36。
0x54b84 取父对象 +59，0x54b8c 到 0x970b8，通过 0x3270→0x5111a 和
0x8a60 表每行 24 B 的 +8 项分派。第 0 行 0x96fdc 对步长 228 的 SED
+14 半字保留 0xc3ff，置位 10、12。第 1 行 0x96f34 同样保留 0xc3ff，
清其余位。两者尾调用 0x97170，不写回选择字段。+4 的保护使能单查。
309 的 ROM 22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db，
0x138ea6 使用 0x1802b8 表。两版应用回读偏移 0x19f8 的 48 B 和对应
ELF 一致。0x138672、0x13858c 对步长 196 的 SED 经不同指令独立得到
相同控制语义。两个平台都应核对 +14 & 0x3c00。AC1 为 SM4，行 0，
值 0x1400。AC2 为 AES，行 1，值 0。仅查 0x1400 会漏掉混合值
0x2800、0x3c00。全零也可能是未初始化，必须另证身份、时点和使能。
没有据静态分派推断发生了覆盖或方向错误。

**标准与能力核查。** T/XS 10002 V2.2.0 §6.5.2.4、§9.3.1.1、§9.3.1.3
印刷页 380～381、附录 F。FT1 数据使用实际 39 位载荷计数、方向与本链
初始化输入。单播先发 G→T 方向为 1，T→G 为 0，不能靠首次应用发送时间定向。
完整性输入不计 4 B MIC，A3 数据长度含适用的 MIC，另有 PHY CRC。
接收错误分支的序号字段有效性另证，不能据单独的 324 B、组号或时间相邻判同包。
主机按两种公开算例逐块重算，17 B→21 B 均相符。系统 Python 缺 SM4 的失败
保留，复算使用带 SM4 的 cryptography 版本。无会话输入。
T/XS 10003 V1.1.0、两套 SDK 公共接口和 G 已链接应用未发现可绑定本成员
指定包并只回校验结果的独立验算服务。309 通用 drv_symc.c 拒绝 SM4 与
高于 CFB 的模式，CCM 在此范围。不能据此推断 Controller 不支持 SM4。
原生错误在收包入队前拒绝，不读取已失效缓冲、不以正常接收回调替代验算。
若采用原厂服务，需要限定本组、方向、计数与实际 PDU，设备只报匹配、
不匹配或缺证。严禁导出会话材料或改变活动计数器。

**复核。** 以上目录均在 artifacts/ws63-audio/。hi3372-algorithm-readiness-20261216
的 t、g、t-scope、g-scope 及 ft1-reviewed.json 保存逐项复核；新 ROM 取证
补齐此前 g 报告所缺的指令。hi3372-ccm-boot-review-20261216 下 selector.json、
8 个反汇编、test-suite.log。641 项主机通过，详见 hi3372_peer/README.md
的 --ccm-selector，两个版本读回来自旧实板。未在本阶段构建或烧录新固件。

### 2026-12-16　G 端 CCM1 任务观测候选

仅在原认证 G／固定 309 T 的 2 MHz MEMBER_AUTH 加 --ccm-selector。
保持 CM、0x2811、B0/B2、成员、Host 路径和 400 ms 先收。ACPU 新增 736 B
公开记录，原 7800 B 历史对象大小不变。G 的首次点是 STREAMING 入口时
已经完成子链安装的首次任务观察；没有观察 Controller setter 返回的那一拍。
先收中点及第 1、32 笔受理同窗取样，另用第 1、2、32 笔后的原空闲轮。
不抢 deadline，缺样不补。身份、物主、保护、事件、基准或队列读回不稳定
保留原样。+22 为选头观察，不追指针，不证明首次实发或具备有效 MIC。

实装候选为 artifacts/ws63-audio/hi3372-ccm-select-20261216/checked，基础
6186e837d 加本次提交的输入，见 input.sha256、build.sh、manifest.json。
ELF 29dc0802533489ac72cd5429298c9a6703a7d37c482a992ba2f9a7868fa90eb2。
签名 4378c921e132919ea62de275d322652fd6d07c2248ea083c4f98a5b24dcb47e3，
1,208,976 字节。hi3372-ccm-check-20261216/first-check.log 保留首个离线检查
误把应用当签名文件末尾的失败。按原签名打包偏移 768 检查 1,208,200 个
应用字节相等，另有 8 个尾字节。verify.py 与 identity.json 仅为离线预期。
新增 [0x154000,0x155000) 在 ACPU 内，须确认现场原区后才允许写，保留末尾
3440 B。未烧录，未执行 PCM 或 IQ。

新 ELF 的 ccm_fields 从 0x5981385c 和 0x59813940 各 +14 取半字并屏蔽。
取证位置为 0x6000cee0。sample_install 入口 96→112 B，history_poll 仍为
64 B，新增 ccm_idle 64 B，ccm_fields、ccm_finish 各 16 B。不是全链峰值。
见 new.asm 与 old.asm。原安装和新夹具 ASan、UBSan 通过，关闭 LSan，
两条非法宏及三个错误构建选项被拒。五项选择字段单测通过。previous/ 下原始停点
的掩码零值也见于初始化早期，缺同期使能，保留为未定。旧成员实测结果不变。

**ACPU 扩展区门禁（仅离线）。** ea8e47cd7 的 ELF 对应的签名只允许替换实板
MEMBER_AUTH。依据其完整回读及保存的原分区，前置完整窗口预期 0efa7701…，
目标 376e14e3…。7 个错误输入拒绝、原升级回执复核及 63 项单测通过。
见 hi3372-ccm-loader-20261216/source.py、profile.json、tests.log，清单摘要
b1ddd182651e2f01dbcd37c7b91aa67870369794906c1048325ee8e6456397e3。
不以历史分区值替代本轮现场读回。未写板。

**方格静态取证范围。** 新映射逐名称核对 ea8e47cd7 候选 ELF、map 与
旧 MEMBER_AUTH。44 对象的长度均不变，40 项换址，共 9 种偏移。新增的第
45 项只读 736 B，全部 45 项互不重叠。限定本轮 paired、boot-check 及
独立退场的规范目录，拒绝 live map、时钟和额外停点。复现
`PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer python3 -B -m unittest test_media_layout`。
49 项主机验证通过。Tcl 与 Jim 模拟导出地址各自吻合两份 ELF 。证据为
hi3372-ccm-tcl-20261216/{verify.py,ranges.tsv,verify.log,test.log}，清单摘要
ea4c5d7715eb36d406b77a212716db8d56fe9e4c8dc4f88a181797ca63ced9a1。未接设备。

**309 选择位观察的主机验收。** 以 AC1 分链输入为准，驱动新增
`--vendor-ccm-selector`，拒绝与已结束的 PARENT_IV 或错误材料注入同启。
无线与应用配置、MIC 及计数更新规则不变。只读取子链安装完成、首次 TX
实际装入、首个 RX 非空 DONE（在原生过滤前）及任一方向第 32 次的公开控制位。
每点双读保护、算法和两组基准，同步保留事件和描述符，TX 的 +24 bit6 是长度
的一部分。物主与代次错误、不同步、保护不全或 PD 不合格单独标记。双读一致
只覆盖观察点。控制器真实取数、带载发射与完整性检查尚未判定。仅在同一代次
安全退休后于任务中输出，既有数据路径和故障条件不变。

hi3372-ccm-309-20261216 下 driver.log 16 项、scope.sh 和 scope.log 三个模拟
用例和四个编译负控通过。lsan-sandbox 保留沙箱 ptrace 影响 LeakSanitizer 的
首份失败。主机在沙箱外以同一 host.sh 复跑两组 ASan、UBSan 与泄漏检查，
host.ctest 1837/1837、pool.ctest 1838/1838。尚未部署或取得新无线样本。

**逐包公开元数据。** 在 34e35a7ce 的四点观察之外，CDC1 每方向保存前
300 个 TX 装入或非空 DONE RX 的 11 个半字。新增定长区 13,208 B，单物主，
无动态分配。超出上限饱和计数。TX 沿用现有的在途节点、缓冲与描述符核对。
RX 重用原准入时的父子存活结论，避免新增一次可能登记首故障的查询。
有效的 RXPD 观察也包含原生拒收。不会读取错误载荷或任何安全材料，不引入新的
媒体队列。实际生效方向、序号、信道与引擎输入须另证。计数双读相同不保证
整个事件未变化。严禁将同事件两次退休合成同一帧。两方向在退休后分别导出。

hi3372-ccm-packets-20261216 下 scope.sh、host.sh、follower.log 包含属主错、
越界、SED 交叠、容量满、拒收、四阶段时序等模拟验证。6 项四槽解析通过。
修改后两组主机 1837/1837、1838/1838 通过。未部署，无新的方向或 MIC 结论。

### 2026-12-16　方格 G／309 T 同步被动观察 CDC1（执行前冻结）

延续 M0～M5 的原厂兼容支线，B4 和标准 0x0022 仍单列。复用已确认的初始
OPEN。仅方格 G 和耦合器 23121309 T。G 源码快照 ea8e47cd7（构建工作树
6186e837d 加已归档输入），T 71b048b86。AC1/HA1，保护、MIC 与计数器开启。
T 以 AC1 对照的正常子链派生为准，不续用已结束的 PARENT_IV 对照。沿用 2 MHz
GFSK、400 ms 先收、320 B/10 ms、时隙和既有播放/交付策略。名义各 300 帧，
30 秒只作记录。唯一一次正常通信，任何异常记录失败并安全退场，零补跑。
试验目录 hi3372-ccm-dual-window-20261216，plan.json 摘要
0ba06f7a46f844239c8b750cf0bb29e501d82af1808e6ab5f4bac1136a64c74e。
原计划内 rf_samples=0 指端点自身无 RF 观测，独立接收器按 passive_iq_auxiliary
单列，实际次数以仪器回执为准。布窗见 coupler-rf-evidence.md。

**可复核输入。** 目录均相对 artifacts/ws63-audio。hi3372-ccm-309-20261216/build.sh
在上述 T 源版本从原 AC1 命令加 --vendor-ccm-selector。目标
build-fangge-media-309-ccm-20261216 清单摘要
46ee637618085c0c6578e169ca388444389b8fdbd958dcd32d6fb9b6c2ffeb43。
ELF b14e0444dcac5a52c293da867b18d3935862a0e73df0c5b24b93b2049af265b9。
签名 4c481dd322555bf2f0fa184426fa820c8d2b9f25a82401118ab6c1f6380892ac。
FWPKG f77355529d83c24a057b6e418495cfa71f9a99c3bff0d2b4dc781df3e29698bc。
包偏移 31940 的 1661184 B 与签名唯一重合。T 仅 [0x230000,0x3c6000)，
整区预计 c21ecab3…，G 只用上述 ACPU 窗口。G 的新增扇区需现场独立核对。
T 链接的 selector 13448 B、单独关闭标志 1 B，g_intheap_size=0x31d70，
不是运行时空闲量。host 前次 FAIL 另存 hi3372-ccm-preflight-20261216/full.log，
原因是旧夹具把新布局按 17 项检查。新测试核对 45 项及 735/736/737 B 边界。
joint.log 670 项和 80 项、live_map 夹具通过，drill.log 32 项含新增 AP1 负控。
两个计数有重叠。SDK、主机及实机仪器预检均不是媒体成功。

**验收。** 实装后需逐字节核实前后置、引导、硬件及成员身份。仅以实际协商和稳定
控制字段比较算法。每包独立验算要求经过完整同步、PHY 解码和 CRC 的同一密文与
保护尾、可归属的 TXPD 及 RXPD、实际方向、39 位计数和算法、在役设备内独立
验算的结果。不得输出会话材料。观察点不同、无负载、丢失样本或缺任何必要证据均
保留未知。0x8010 不是已证的 IOB MIC 状态。现有 T 通用 SYMC 和 G Host 均缺
同包绑定的独立接口。会话退休时即时擦除，不延长到 IQ 下载。完整性结论与正式回调、
逐帧内容、数字消费、STOP/RELEASE、credit 清退分别验收，保留故障不重试。

### 2026-12-16　CDC1 一轮正常加密 PCM、故障退场与同代复读

**部署通过，媒体失败。** 部署提交 39cef0bccbb2b3304aaa323d3a2dd38e43d550f2。
一次固定方格 G／309 T，AC1，先收 400 ms，320 B/10 ms。未补跑、未续用
PARENT_IV 诊断。RF 见 f710df8bd 和 coupler-rf-evidence.md。以下目录均相对
artifacts/ws63-audio/，后缀统一为 -20261216。原始 hi3372-ccm-dual-window
的 410 项 SHA256SUMS 摘要
`5e7d5fefa2bd414181a8e68bc6a7589e55a08abad8b993c0c04fde2c6c774990`。
frozen.sha256 的 1469 条输入及部署回执在观察前后均匹配，摘要 771e7957…f99e。

* 309 的 preimage309、flash309、readback309 对应 [0x230000,0x3c6000)，
  原区 78b9d611…6b511 与上一轮逐字节相符，写后 1,662,976 B
  `c21ecab3b3ff53b0bb7ecb13a0f0e8d57dbde5f69c397e2359b1c246c84aa4dc`。
* 方格 preflight3372 复核旧 44 项。ram-loader/pmu.exit=1，OpenOCD
  在芯片复位后报告调试释放异常。P2 独立接收 30,720 B RAM 下载器并返回
  5a a5。未追加复位。flash3372 下新增扇区及 ACPU 全区均实读，原区
  0efa7701…948bb。写后 [0x2d000,0x155000) 1,212,416 B
  `376e14e3008e50409f497296c87a342bf64b8ff8ba5b7c6f402c4b05303c1b39`。
  配套应用签名 4378c921…、原厂蓝牙镜像 79ff4ed4…。隔离启动核对空闲。
* observe/23121309.uart.bin SHA-256
  `f8aa28a2c72ad157e8c550e67de812d1e9eda56dc01b3b432649dac5375a376a`。
  同窗 observed-3372/、observe-exits.json 双端脚本退出 0。原厂配置、
  OPEN、同成员路径、正反 START 观察成立。父连接 G=1、T ACB=0，两地代次
  均为本地 1，G 组 8／标签 0／槽 0／成员 0xa2，T IOB=1，子链 PID
  0x397bf5、instant 49080。归属依据实测绑定和 B2，非代次数字相等。

**实测分母。** 每端名义 300 帧，30 秒是观察窗口。读取
hi3372-ccm-dual-result 的 paired.json、retirements.json、flow.json。
前者 exit=1，后两者取证成功。仓库根执行
`bash artifacts/ws63-audio/hi3372-ccm-dual-result-20261216/evaluate.sh check`
逐字节重放。以下均为本地时钟，未做跨端延迟判定。

| 项目 | 方格 G | 309 T |
|---|---|---|
| 生成及本地受理 | 69，首末生成跨度 681109 µs，源区间 698445 µs | 99，首末生成跨度 981527 µs，首帧至观察停止 991587 µs |
| 发送路径 | 首 320 B 向量 A4 检查通过，68 笔进入 A4，PSN 68 本地取消 | 98 笔装入、归还及收取，全部 UNCONFIRMED，1 笔下交前取消 |
| 接收路径 | 最后可靠双读在事件 110，合格空 13、bit0 59、other 38、合格非空 0。点 13 两次读数不同。ICB 入口 0 | 117 项中合格空 46、0x8001/0 共 14、0x8008/324 共 6、0x8010/324 共 51。入队 0，首项 0x8010 在事件 52 |
| 正式有效交付／消费／补零 | 0／0／0 | 0／0／0 |

**清退通过仅限故障隔离。** 历史门禁 exit-gate.err 保留。其首个失败条件为
member_queue.host_prefix=false。G 首次受理的双读 0x88 存在，CM 状态
0x11 另有有效算法指示。末笔未进 A4 造成全程集合不等，首队列绑定、完整
间隔、cm_observed 等原失败保留。这里不沿用上一轮 DOWN 后迟还分支。
本轮末笔 PSN 68 进入和返回时已 DOWN。SDK、Host 与 HCI 返回集合 0..68，
A4 入口及成功返回集合 0..67，事件 9 为同成员总量 68，不是逐 PSN 空口确认。
另有 2 个 foreign 事件单列。末次 A4 额度事件前、后、DOWN 的次序
135/136/137，各 pending=1/0/0、credit=15/16/16。第 69 笔没有虚构的完成。
duplex_exit 在 7760020 µs 已观察到失权，早于两个 stop_exit。
STOP 方法提交未确认，正常 RELEASE、同启动复用和完整媒体额度判据仍失败。

原厂 0x2804 回执组 8、状态 0。成员 DOWN、组节点移除、双路径取消、组内
计数归零。方格仍隔离，host_clear、paths.retired 和 controller.retired
均未成立。309 父已断，TXPD、缓冲、收发池及借用归零、credit=2。
独立只读归档 hi3372-ccm-dual-isolation 二次核实同代 45 项和两份代码身份，
读前后 allrunning=1，未复位、未写入。SHA256SUMS 摘要
`292e390f63bcf299d4c7de38a201fafd04caca0db0bb5b9eb828d1c624a121aa`。
hi3372-ccm-dual-retirement 保存脚本、前后占用和门禁输出，摘要
`31d5829e247bbb34de88a67d7cf6f283a95ae5389f3694d2107eb9e44b6a7953`。
exit-tests.log 198 项及细化后 regression.log 19 项是重叠的离线测试。

### 2026-12-16　CDC1 实板算法、载荷计数与双收候选核对

同一轮 G 连接 1、代次 1、本地组 0、外部组 8、标签 0、槽 0、成员 0x00a2。
T 代次 1、epoch 1、ACB 0、IOB 1。子链 ID 0x397bf5，instant 49080。
以下时点全是各芯片本地时点。算法按两版 ROM 独立推导的 +14 & 0x3c00 判读，
保护使能另查 +4。两端父链通知为 AC1，受保护，期望 SM4。

| 阶段 | 方格 G 实测 | 309 T 实测 |
|---|---|---|
| 安装后 | 进入媒体任务时组 11、先收阶段组 31，父子均 SM4 | 原生安装槽父子 SM4，事件字段 0xffff 为占位 |
| 首次带载附近 | 首次 ICB 受理后组 51、后续空闲组 52/53 均 SM4，缺槽 4 | 首 TX 装载组 15、首非空 RX 拒收组 52，父子均 SM4 |
| 持续供给 | 第 32 笔受理及其后组 82/83，父子均 SM4 | 第 32 笔 TX 装载组 46，父子均 SM4 |

G 双读有效 7/8，T 4/4，全部有效读点 +14 选择值 0x1400。未观测到覆盖。
G 第一次 ICB 本地 PSN 0、SDU 320 B、总长 329 B，向量核对正确。
首次受理双读结束 7066166 µs，到早窗边界仅余 349 µs，后续有效空闲读
7068012 µs 距下次期限 3503 µs。缺测原因未直接测得。受理、队头与真正
首发时点各自保留，不用组 51 代替首发。实际引擎执行、窗口间的覆盖均未证。

**本地闭合。** T 的 98 笔装载和 57 笔非空拒收无记录溢出，均为 SM4、
长度字段 324。完整 39 位基准及 SED+76 在这些读点各自与本地事件号相等。
TXPD 以事件号、偏移及唯一装载实例对应退休，首四笔还核对原始指针和长度。
RXPD 与原生事件分类逐行一致，49 个原始 0x80d0、2 个 0x8090 归入
0x8010，6 个 0x80c8 归入 0x8008。RXPD+26 低五位不作对端序号。
这些是程序观察值，不能代替引擎实际使用的 39 位计数。

**连续采样条件下的对照。** 先独立按 IQ 两个采样相位配准，再加本地描述符。
G 候选 53、60、71、75、80、81、98、107、113、115 全对应本地 0x8010，
末项留一预测不唯一。T 候选 15、26、33、51、110 对应本地 ticket
1、12、19、37、96。前四项队头为本笔，最后一项队头为前笔候选，
程序装载不证明实际选中。详见 coupler-rf-evidence.md。下面两例的方向与计数
仅在该事件、基准、TX 序号和原厂行为均符合模型时成立。

| 条件位置 | 无线输入 | 端点记录 | 尚缺 |
|---|---|---|---|
| G53，方向 1，基准 53，A3 TX=0 | 2446 MHz，扫描 16798253，按 MIC4 推算标签区间 [16819469,16819725) | G 槽 6 的队头字 6694、基准 53，T RXPD 12308、0x80d0、基准 53 | G 实发 TXPD、实际引擎输入与两侧验算 |
| T15，方向 0，基准 15，A3 TX=0 | 2446 MHz，扫描 10744199，按 MIC4 推算标签区间 [10765415,10765671) | T ticket 1、TXPD 7984、F 26352、装载与退休均在 15 | G 对应 RXPD、实际引擎输入与两侧验算 |

候选 A3 数据区为 324 B，PHY CRC24 另计。若含 4 B MIC，仅余 320 B，
不能再把 5 B 软件头和完整 320 B 音频同时计入该区域。未由长度推断封装责任。
完整 TXPD—IQ—RXPD 唯一关联 0，独立验算 0。发送 MIC 正确性、接收预期
一致性、0x8010 的确切含义三项分别为证据不足，保留原媒体失败。

**离线复核。** 见 hi3372_peer/README.md 的 CDC1 同包证据复算。
hi3372-ccm-dual-result-20261216 的 identity-tests.log 共 81 项通过，
packet-review.json 的 SHA-256 为
`54c98e64e72391f8dc06c059c324133016a58646e0965e97847aeb4a4b774128`。
首次中间版 identities.json 未含逐相位标签区间，保留供比对。

### 2026-12-16　CDC1 的 0x8010 能否直接解释为 MIC 不匹配

**不能确认。** 保留 `IOB 原生拒收 0x8010`。发送、接收和拒收原因分别验收。

* **实际链接指令。** 309 ELF b14e0444… 由 0x34a9d4 进入 0x2804fa，
  经 0x28051a 调 0x34a876。0x34a892 先查 bit0，单独累计 +174。
  其余在 0x34a8ca 取 0x3b7f，0x34a8d2 清 bit6，得到 0x3b3f。
  非零跳到 0x34a99e，调用 0x34a6aa 留存掩码，0x34a9a8 释放描述符，
  随后累计 +176。跳过 0x34a98a 的有效内容取长。此处没有 bit4 专用原因码。
* **本轮实板。** 51 笔 0x8010 与 6 笔 0x8008 均命中同一分支。前者始于
  52，后者位于 73、76、88、89、92、110。有效取长、完整性是否不符、
  解密后内容均不能从这 57 个拒绝描述符推导。
* **原厂对照。** 本仓库、fbb_ws63_mesh、opensparklink 和 hi_aiot_solution
  的 6、6、7、2 份 libbgtp.a 中，evt_task_gle_iob.c.obj 有两种对象摘要。
  未重定位的 process_rx_desc_isr（360 B）及 rx_error_record（192 B）
  代码段分别相同。不能据此保证各固件运行相同。前三份根的 HSO 表在 IOB
  源码行 412 列 othererr，ACB 的独立表在 529 或 544 列 RX DATA MIC ERROR。
  第四份在该位置无表。不能把 ACB 的命名直接移到 IOB。
* **历史实板，独立复算。** 11 月 15 日两块 WS63 互换角色的四轮指定错误
  密钥对照，T 累计 393 次 0x8010，G 6 次，正式接收均 0。两轮正常
  hci-peer 对照两端均无该签名，T 接收 599、G 接收 598。全部角色统计与
  hi3372-rx-reject-20261213/role-audit.json 逐值一致。此相关性支持排查
  完整性路径。不同 PHY、调度、固件和两端角色不提供 CDC1 同包判因。

见 hi3372_peer/README.md 的 `--rx-control`。hi3372-ccm-dual-result-20261216
的 rx-control.json SHA-256
`5d8e3644ddc4fb4f26828fdd5f0d9a356860e09ecf6fd0d5c870b408fd63f9cd`。
status-tests.log 为 95 项主机测试，覆盖前述 81 项，不叠加计数。

### 2026-12-16　把设备内验算能力复核绑定到本轮两个应用

前期 g-scope 审计的是 MEMBER_AUTH 应用 a02ee4c1…，t-scope 的原生入口
尚无 CDC1 选位观测。沿用原标准、公开头、8 个 bmic Host 库和 13 个
WS63 SLE 头的核查，补查实际实装的两份 ELF、签名、整区读回及本次变动。

* 方格 ELF 29dc0802… 的 0x7012dd74 开始 180 B 与旧 0x7012d8b0
  一致。本轮 0x7012de08 的 JAL 指向 0x7011fb7c 加密启用，
  0x7012de24 的压缩 JAL 指向 0x7012dcca 建链处理。两个条件分支
  不能当成先后执行的同一条动态轨迹。ICB 登记点仍为 0x70058642，
  前部地址和数据引用有变化。自 0x7005878a 取状态长度到回调的指令相同。
* 309 ELF b14e0444… 的 0x1802b8 表在实际应用区回读的偏移 0x19f8
  唯一出现，48 B 摘要 81df5cb1…，经对应 ROM 再次核对 SM4、AES 分派。
  ws63_native_iob.c 变动为在同一归属检查下记录 PD 控制字，仍先按状态拒收。
* G/T 应用各有 157、213 个以 sle_ 起始的已定义名称。原定义筛查没有新候选。
  G 通用 CCM 验证接口声明缺成员及事件身份，当前两份应用均未链接该通用符号。
  T 通用 SYMC 驱动的 SM4 模式限制仍在。符号筛查只补充受控入口核查，
  不排除未公开的 Controller 特性。独立重算标准附录 F 的公开 AES 和 SM4
  向量均通过，对本轮实际包不给验算结论。

**最小缺口。** 当前没有发现能在所属成员退休前，用当时的真实方向、39 位载荷
计数、算法、对应描述符和本次密文及保护尾，独立核对后只报匹配、不匹配或
证据不足的设备内入口。需要原厂支持的在役单包核验与非敏感包身份回执，
分别提供发送和接收结论。还需 IOB 原厂明确的错误分类或同包可区分原因的记录。
不能用通用解密函数、公开样例、同一引擎的原始拒绝或跨轮统计代替。
此次会话已退场，不能事后导出或恢复会话材料。未为验算延长资源持有期。

复现见 hi3372_peer/README.md 的 `--ccm-service-scope`。目录
hi3372-ccm-dual-result-20261216 的 active-scope.json 摘要
`21885535791fd5e3919429a318f89e56dd7997f29f631bea69fc3d693074de0a`，
service-tests.log 共 97 项主机通过，包含前次 95 项。无新增硬件轮次。

### 2026-12-16　CDC1 的方格成员历史能否认定同包

**结论为证据不足。** T 的五个有载候选中，组 15、26、33 落在 G 的相邻
有效快照之间，组 51、110 没有有效边界。前两个区间混有不同类别。
不跨过双读变化的点 5 和 13。原 10 个可用区间累计 31 条 other，
可确认 14 个分支掩码为 0x0010，17 条未解，完整覆盖仍为假。

**原厂指令。** bmic 79ff4ed4… 的 0x3d97e 和 0x3dada 调用 0x3d290。
0x3d29a 可在无待处理项时跳过，0x3d2b2 在未 DONE 时可退出，
0x3d2ba、0x3d2bc 和 0x3d2c8 所在循环可以连续处理多个描述符。
不能仅从事件号前进次数等于处理总数推出每次恰好处理一条。

**实板与条件推导。** 点 2 至 3 的事件读数从 27 变到 36，starts 增 8，
code9 增 9，other 从 10 增至 19，游标从 10 变到 3。原 event accounting
gap 保留。仅假设串行写、无重置、各边界至多一条在提交，可得两种历史顺序，
槽 10…15、0…2 或 9…15、0…1。各有 8 条 0x0010 与 1 条 0x0008，
后者可在第 4 或 5 条。独立中间双读在组 31 见 other 为 14。
对组 27…35，分配 [1,1,1,1,1,1,1,1,1] 或 [1,1,1,1,1,1,0,2,1]
均符合这些累计数，组 33 的条数却不同。两种分配仅举证统计的歧义。
不能据此给 T 的组 33 指派 G 的 RXPD，更不能将两端相似掩码解释为同包 MIC 错。

复现见 hi3372_peer/README.md 的 `--g-brackets`。hi3372-ccm-dual-result-20261216
的 g-brackets.json 摘要为
`0d53df19eb381d702acfc3f774e731e46849c76388613071a68f1c623bda9b70`。
bracket-integrated.log 共 100 项主机测试通过，原有包级复算、拒收分类结果未变。

### 2026-12-16　CDC1 空口候选与跨组持有的 TXPD

**方法。** 先按 coupler-rf-evidence.md 的双路采样与丢扫描模型给出全部方向
选项，再查本机事件。T 的 `ws63_native_tx.c` 在节点归还处读取 env+148，
并保留 `UNCONFIRMED`。本轮事件未回绕，按每笔装载和归还的两个组号取闭区间。
这只能列出本地候选，不能证实两次观察之间的选头时刻、RF 发射或对端接收。
G 任务快照中的 head_word 没有跟随指针，不能用作实际 TXPD。

| 在加入 RX1 空控制的模型中 | 实板本地对照 | 同包限制 |
|---|---|---|
| T 15、26、33、51 | T 仅覆盖票 1、12、19、37，依次复用 TXPD 7984，组内归还 | G 没有逐包 RXPD |
| G 53、60、71、75、80、81、98、107 | 即使只用数据位置，方向也相同。T 均有 324 B 原始长度、0x80d0，掩码 0x8010 | T 同组各有两笔发送候选，属于反向，不作该次接收的发送证据 |
| T 110 | T 票 95 的 TXPD 7984 在 109 装入，票 96 的 8012 在 110 装入。均在 110 退休，后者装入时读到头 7984 | 无法指定实发票号。T 同组 0x80c8 属于接收记录，不能赋给这个 T 发射候选 |
| 113、115，G 或 T | T 票 98 在 112 装入、113 退休，115 没有覆盖票。T 的 RXPD 掩码均为 0x8010 | 不把 T 记录缺失当作方向证明。保留两种选择和原模型的联合约束 |

见 hi3372_peer/README.md 的 `--pd-windows`。结果目录中的 pd-windows.json
SHA-256 为 `67adbc1516b57e8e42449122c19711e7f9cfde6b781e623d42e6869bb80e6496`。
按 A3 数据区整体摘要、原始观测索引和采样范围回查空口，保留 MIC4 假设下的
标签区间。不单独输出保护尾。provisional-pd-windows.json 为早期派生文件，
正式结果去除可能混入反向序号的假设值。pd-window-final-tests.log 含 102 项
主机测试，覆盖前述 100 项。联合运行逐项复核原报告不变。无新增设备操作。

### 2026-12-16　CDC1 结论索引

一次方格 Hi3372 G、23121309 T 的正常受保护业务和一次 E310 双收，未重试。
此前 PARENT_IV 诊断终止于其原 FAIL。此次仅用正常逐链输入，未导出密钥。
以本节更新前置核对表中的执行状态，保留各阶段原始结论。

| 判据 | 结论 | 可复核入口 |
|---|---|---|
| 实装与 OPEN、START | 通过 | G ea8e47cd7，T 71b048b86，部署 39cef0bcc。原始目录的两个整区回读和同代绑定 |
| 父子算法选择 | 有效观察点通过，连续覆盖证据不足 | 6186e837d、aa913df46。G 7/8、T 4/4，AC1 与 SM4 相符，缺 G 首发瞬间 |
| ADC 收集与传输 | 字节核对通过，连续性证据不足 | f710df8bd。RX1 部分削顶，RX2 原 AGC 瞬时值检查失败，独立配置恢复核对通过 |
| TXPD、空口、RXPD 唯一关联 | 证据不足，0 包 | aa8003c82、04e69ee36、bbf5e9634、9d9503921。pd-windows.json 保留原 15 个条件位置。555fb0838 扩至 28 个条件位置，5d33af5a6、b8ce45eb5 约束首个带载位置，仍缺发送选择 |
| 实包发送 MIC、接收侧预期 | 分别未执行，均无判定 | 8f33643e8、830435147、55c77d380。active-scope.json、binding.json 未找到受控在役入口。附录 F 的主机结果只覆盖公开向量 |
| 0x8010 是否专指完整性失败 | 证据不足 | 3129500a9。rx-control.json、原厂指令和负对照仅能证明通用拒收及相关性 |
| 正式业务 | 失败 | paired.json 原退出码 1。双方应用接收为 0。无合格帧可做时延或逐字节通过判定 |
| 故障隔离 | 通过，正常 STOP／RELEASE 失败 | 7891f9112。exit-cancel.json 与独立退场只读证据。最终额度不代替正常会话清退 |

**方格到 309 方向可直接观察的首个带载失败边界**在 309 的原生接收。
组 52 的 RXPD 原始长度为 324，未进入内容分派。
G 最后可靠读点也没有合格非空，缺少能给出逐包长度的 G 接收记录。
**第一处验算缺口**在两套已部署接口。需要在原厂支持的成员寿命内分别提供
发送和接收侧独立核验结果，关联实际选用的 PD、方向、算法、39 位计数与
同一空口字段。成功、失败和输入不充分分开报告。当前归档不能事后补取在役
上下文。后续仍须保留正常鉴权、加密和 MIC 检查，不能靠改计数或跨轮合并补证。

**12 月 17 日补记。** 本轮方格的通用校验实现在编译定义中存在，签名应用中
未找到对应的独立可执行入口。309 实装的两条通用 SM4 配置路径都会拒绝
CCM 模式。详见下文“方格通用校验入口的最终链接边界”和“实装 309 的通用
配置路径”。结论只针对核过的接口。专用 IOB 引擎的实际执行仍待证。
同窗 28 个位置、两向的在途歧义和未决判定见
`artifacts/ws63-audio/hi3372-ccm-index-20261217/packets.md` 和同目录
`packets.json`。未另起实验。恢复这项验收需有原厂支持的在役回执，能绑定
同一成员、实际选中描述符及其复用代次、空口记录、算法、方向和有效计数，
分别给出发送端校验及接收端预期是否吻合。IOB 的专属拒因还须分开取得。

**同一起点两路复查。** 原 CDC1 交织 IQ 的 29 个起点中，双接收器各自
通过同步、控制和数据 CRC 且不透明数据相同的有 7 个，归属 6 个位置。
额外 4 个位置有同段波形相关，另一路同步不成立。原 4 条整窗解释均保留，
未用波形强弱判定发射方。见 coupler-rf-evidence.md 的固定起点复查及
`artifacts/ws63-audio/hi3372-ccm-fixed-channels-20261217/check.json`。
该核对不能替代成员内独立 MIC 校验。

**12 月 17 日补查 DLI 回执。** T/XS 10003-2025 §9.1.8 的事件
`0x0009` 按连接句柄上报数量。方格实装源码 `ea8e47cd7` 的
`peer_iso_group.c:observe_completed_packets` 要求整条长 7 B、正文 3 B。
同窗 `observed-3372/media-completions.bin` 长 160 B，偏移 96 的首条原始
消息是 `09 00 03 00 a2 00 01`。小端解析为事件 9、正文 3 B、成员
`0x00a2` 和数量 1。正文没有剩余字节可提供 PSN、事件组、发射 PD 或
校验结果。其余计数及前后状态属于本地观测。共 70 次事件，另句柄 2 次。
偏移 64 起四个计数为 68、68、68、68，分别是本成员事件、数量、配对
观测和实际归还。方格接受 69 次，活动期差额 1 不推断为丢包。
§8.9.4 的 `0xF804` 只报告接收测试的包总数及 CRC 错包累计，不能读取
正常 IOB 对某个 RXPD 的拒因。未在活动链路上发送测试指令。

```sh
a=artifacts/ws63-audio
f=$a/hi3372-ccm-dual-window-20261216/observed-3372/media-completions.bin
sha256sum "$f"
od -An -tx1 -j96 -N7 "$f"
od -An --endian=little -tu4 -j64 -N16 "$f"
sed -n '6123,6145p;7966,7979p' "$a/envelope-radio-reference-20261116-r1/T-XS-10003-2025.txt"
```

原始回执 SHA-256 `4ebfdf13e08214eb9f13c77dc3c73cfec09d091096dc64712299dd60dc7cfcb6`。
离线复核至 `fa1674e1c`。同包唯一关联与独立 MIC 仍各 0，发送端、
接收端和拒因三项均保留未决，未新增实板或射频窗口。

所有证据相对仓库根的 `artifacts/ws63-audio/`。离线目录
`hi3372-ccm-dual-result-20261216` 含 59 项，SHA256SUMS 摘要
`8a7865e5045fbc5796b476ac48eecc3f43ec0bf1022fb359ff274a7dce313743`。
archives.sha256 固定另 12 个清单。source-commits.txt 覆盖 6186e837d 至
9d9503921。复查下列命令不操作设备，check 将原验收失败视为应重现的结果。

```sh
R=artifacts/ws63-audio/hi3372-ccm-dual-result-20261216
(cd "$R" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$R/archives.sha256"
while read -r digest manifest; do
  (cd "$(dirname "$manifest")" && sha256sum --quiet -c SHA256SUMS) || exit 1
done < "$R/archives.sha256"
bash "$R/evaluate.sh" check
```

工具依赖及逐项重放见 tools/ws63_audio/README.txt 和 hi3372_peer/README.md。
本轮不改变原厂兼容、标准建链、B4、时延、交付率、恢复、AUTO 或长期门槛。

### 2026-12-16　CDC1 的角色与载荷计数是否已证错位

保留 CDC1 的整轮 FAIL、两向零回调和实包独立 MIC 未执行。追加离线复核
`artifacts/ws63-audio/hi3372-cdc1-role-20261216/`，清单 SHA-256
`026118488853bcadcd55343024b986ff902d7a95c73283424fa782df1be45561`。
脚本只读封存脱敏记录、代码、符号与标准身份。复现时以此目录替换原临时路径。

```sh
J=artifacts/ws63-audio/hi3372-cdc1-role-20261216
(cd "$J" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$J/check.py" | cmp - "$J/result.json"
```

* 直接观测。双 WS63 的 2 MHz GFSK 旧对照有有效带载。301 首发和 305
  首收两组 39 位基准均为 14，反向为 15。305 和 CDC1 309 两个 T 的
  首四次装载均有 event=wire=15…18，packet=16…19。按 T/XS 10002
  V2.2.0 §6.5.2.4 图 15、表 14，BN=FT=1 时本地基准随组号推进，
  还需要对应 PHY SN。不能由 packet 差一认定真实载荷计数错位。
  双 WS63 此处是 AES，CDC1 有效观察点为 SM4，不能合并为同算法成功对照。
* 直接指令与快照。核对固定 bmic 签名段 207 条指令及 309 已链接代码。
  309 0x34af20…0x34af4a 和方格 0x3e2e4…0x3e32a 对本地角色的选择同构。
  SED+0 低五位和 WS63 SED+156 的角色投影在 G301 为 (4,0x40d)，
  T305 为 (5,0x00d)。309 T 保留 +156=0x00d。方格的另一对应项在
  SED+180，原记录仅取低九位，缺 bit10。+4 高位不能确定收发引擎方向。
* 分期解释。WS63 SED+164 低五位与方格 +188 有类似的事件推进逻辑。
  双 WS63 成功对照中，首发快照为 0，首次接收方向的快照为 1。
  309 的 57 条拒收 RXPD 仍无有效同包序号。不能用该分支读到的零替代
  有效反馈。方格静态路径 0x3c52a 的 32 位计算也解释不了本次低组号现场。
* 下一项可判别证据仍是成员在役时同一包的方向、实际计数和两端独立校验
  结果。若已有观察点可用，只保留阶段、事件号、非敏感角色投影与接收期望
  序号。不改方向位、不重设活动计数、不补飞行中的敏感材料。没有新板测、
  RF 采样或同包成功，未改变认证、保护与原故障判据。

### 2026-12-16　CDC1 同频和退休时刻能否补齐单包身份

**离线复算。** 对同一窗口加入 `--retirement-bins`，不改变任何方向选择。
核对同一代次的本地装载、TXPD 和退休记录，再依 T/XS 10002 表 45 将 T 的
退休物理索引换算为频率。这是条件交叉检查。即使两方向在同组使用同频，
本端的退休也不能代表该次空口发送。

| 条件组 | 频率 MHz | CRC24 合格观察／T 退休笔数 | 直接记录与推导 |
|---|---:|---:|---|
| 26 | 2444 | 1／1 | 票 12 同组装入、退休。仅数据模型允许 G、T，另加 RX1 空控制才只允许 T |
| 75 | 2440 | 1／1 | 票 60 于 74 装入、75 退休。两套模型只允许 G，此处用唯一同频 T 退休作配对会错向 |
| 110 | 2438 | 5／6 | 票 95 和 96 分别于 109、110 装入，均于 110 退休，退休时两者低七位索引相同 |

16 条合格观察的 28 位头相同，TX、RX、flow 均 0，长 324。98 笔本机 T
发送序号均 0。57 笔 T 拒收记录的零控制字段未证有效。原 15 个条件位置
逐字节复算一致。**唯一同包 0，独立发送、接收验算各 0。** 不能用频率、
时间相邻、零序号或本地票据选择单包。0x8010 仍只能确认在原生入队前拒收。

**SDK 补查。** 封存的六个 SDK 路径含 Host 库 143 份、头文件 67 份，按摘要
分别为 52、38 种。microphone 目录的部分耳机目标有音频质量查询符号，
实际 headset 的 demo_bmic_rx 库没有该查询。质量统计、HSO 消息表均没有
给出在役单包独立验算的公开契约。不能推断未公开的控制器能力。需要实际
成员的非敏感唯一包标识、原厂支持的片内结果和同一次拒收分类。已退场会话
不能事后补验。保留原 FAIL、正常鉴权、加密、MIC 检查及一次采集边界。

目录均相对 `artifacts/ws63-audio`。hi3372-ccm-support-20261216 清单
`fdcd1d055708810a4acd72d91644cf8c143a06913b2aea2512117789a87736e5`，
221 项输入及两个输出重放一致。hi3372-ccm-bins-20261216 清单
`0f93f7e66efcd0a8d89759171c65059f66ad8e866490c45ca3e48cadd633bd58`，
all.log 的 136 项离线测试通过。复核命令见 tools/ws63_audio/hi3372_peer/README.md，
另可从仓库根运行 `python3 -B artifacts/ws63-audio/hi3372-ccm-support-20261216/verify.py`。

### 2026-12-16　通用 CCM 驱动与在役成员授权

继续复用 CDC1。设备侧新增实验 0，无新增 RF 或会话材料。按以下顺序核对了
“公开鉴权回调 → 受保护的上下文 → 同包所有权 → 独立判定”。第一处缺证
是如何从该成员合法取得仅供内部验证的上下文。第二处是还没有可以在双方
使用的同一 PDU 身份和有效期。两处都要解决。

| 层 | 方格 G | 309 T |
|---|---|---|
| 鉴权与成员 | `build.py` 取 microphone 配套的 `sle_connection_manager.h`，SHA-256 0c3bf05f… 与本轮清单一致。peer_services.c 的 authenticated 只取算法与保护模式 | ws63_parent_auth.c 验证算法、派生类型及保护。ws63_parent_crypto.h 中父代次、transaction、子链号用于本链保留与退休 |
| 组合接口 | 配套头和本地适配没有给出可借用的 SLE 成员钥槽。security_symc.h:490 的通用函数要求调用者已有输入、上下文权限和输出存储 | km.h 的槽分配和 cipher.h 的 attach 没有规定将 SLE 成员标识变成授权槽。cipher_aead.h 的 GCM 校验不能代替 CCM |
| 构建与链接 | LiteOS 的 CONFIG_SYMC_SUPPORT_CCM、drv_symc.c 和 drv_symc_ccm.c 具备 SM4、4 字节标签的通用源码路径。实装构建日志含 cipher_simple 和 drv_symc_ccm 对象。实际 29dc0802… 没有对应的通用校验入口。0x70060f0e 的 ccm_finish 属于 peer_local_audio 的选位快照，只记录 reason／valid | b14e0444… 存在内部 hal_cipher_symc_ccm_mac_update。它是 HAL 输入处理步骤。该 SDK drv_symc.c:227 限制 SM4 和高于 CFB 的模式。两者与 IOB 专用引擎是否生成正确 MIC 分开判断 |
| 包所有权 | pcm_sdu.c 的 0xa4 入口处理 DLI 的 SDU、PB、时间戳、状态及长度 | 309 实装源码在 ws63_native_iob.c 调回原厂描述符处理。51+6 次拒绝未进入有效内容分派，不能在释放后补读 |

第一版符号假设遗漏了 T 的底层 MAC 更新函数，保留断言失败。补核函数体后把
它单列。通用对象参与编译、可见 MAC 函数、同名 ccm_finish 均不能证明授权或校验。
该核查只覆盖两份实际应用及对应版本，不排除封闭 Controller 内部存在其他能力。
最小补证需要原厂提供绑定在役成员与该包的短期授权、双方在退休前分别只报告
匹配／不符／不可用的独立结果，以及 IOB 的明确拒因。禁止把未提供的句柄假设
成组号、调试器地址或应用自建的新槽。

证据为 `artifacts/ws63-audio/hi3372-ccm-binding-20261216`，10 项清单 SHA-256
`18ac36481b2777db04e0d27e1c4bfcb51d175810cae484baf27a9bf0083be4c4`。
binding.json 固定 28 个输入。既有 --ccm-service-scope 改查本轮构建留存的
T 端源码，保留原摘要和指令入口检查，输出与 active-scope.json 逐字节相同。

### 2026-12-16　CDC1 首个非空拒收的补充证据

见 coupler-rf-evidence.md 的带边复核。相同 IQ 另有 14 个数据 CRC24 合格
视图，首次非空候选推进到事件 52。T 原始描述符按整块 72 B 的 +2 取状态
半字，+26 取长度字段。0x80d0 在本机按 DONE 和错误掩码归为 0x8010。
G 同事件任务双读的发送队头为空。无实发 TXPD，不能由 G 受理或 T 拒收反推。
有条件定位与唯一实包关联分列。两向独立验算、唯一 TXPD—IQ—RXPD 仍为 0。

复核原厂生成记录。WS63 的 closed_comp/evt_task_gle_test_mode_isr.c.xml
只提供 status、ble_gle_rxlen 和 rxpd_index，em_gle_rx_desc.c.xml 记录释放索引。
sle_factory_manager.h 的 sle_rf_trx_end_cmp_evt_t 是结束状态、数量和 RSSI。
文件身份见 hi3372-ccm-edges-20261216/published.sha256。均不能补齐 IOB
的 bit4 含义。原厂 ACB 的另一个具名路径不能替代本芯片 IOB 的明确拒收原因。

### 2026-12-16　CDC1 空帧转带载复核

**范围。** 重放 39cef0bcc 的同一个实装窗口，沿用 555fb0838 封存的 RF
判别，未再次访问设备。先冻结 ADC 位置，再从原 UART 分别重建 RX_EDGE、
CCM_SELECTOR、CCM_PD 和收退账。使用相同的父代次、子代次、句柄、成员与
采样摘要。不用 T 的拒因、内容或最邻近时刻补全缺失的 G 身份。

| 条件位置 | RX1 扫描起点 | A3 长度 / T 原始长度 | T 控制字 / 状态 | T 槽 / EM 偏移 | G 任务观察 |
|---|---:|---|---|---|---|
| G51 | 16478256 | 0 / 0 | 4 / 0x80c0 | 5 / 12452 | 已受理 1，头 0 |
| G52 | 16638254 | 324 / 324 | 0 / 0x80d0 | 1 / 12164 | 已受理 1，头 0 |
| G53 | 16798253 | 324 / 324 | 0 / 0x80d0 | 3 / 12308 | 已受理 2，头 1 |

* **本地直接观察。** 以 T 端首个非空快照的索引和字节偏移复算 RXPD
  起点 12092，按 72 B 步长逐项与带载 PD 双读核对。槽 1 的 49→52、
  槽 3 的 50→53 和槽 5 的 51→54 均有状态、长度字和时间字段更新。
  排除这三条完整记录原样沿用。52→55、53→56 仅见时间字段变化。
  控制字相等时无法判定是否重写。相邻 51→52 的状态异或为 0x10。
  同时有长度、控制字和载荷条件改变，不能把这两包当成只改变 MIC 的对照。
* **条件映射。** 三个位置的低 16 位控制值与对应 T 值相同。T 原始时戳
  两个差均为 10000 µs。两个 ADC 差为 159998、159999 扫描，按实读标称
  16 MS/s 为 9999.875、9999.9375 µs。错误描述符的时戳有效性未证。
  未做跨设备减法，不能由两个相近的间隔推导端到端时延、无丢样或同包。
* **发送缺证。** 首个 Host 向量为 PSN 0、320 B，0xa4 包 329 B。
  14 个成员历史槽只附前 8 个 MQ01 读点。点 5 两读事件 52 和 53，
  base=52、PSN=0、target=53 均不能指认 52 的实发包。其后首个稳定的
  有载队列点为 61，不能倒推首发。任务选位读数是离散观察，头为零也
  不能判空口未发送。仍缺 G 生效时实际选中的 TXPD 与该包的发送见证。
  发送 MIC、接收预期、0x8010 的 IOB 具体含义均证据不足。

**重放。** `artifacts/ws63-audio/hi3372-ccm-transition-20261216` 的
13 项清单摘要 `8834e52dcabf8936811c6930553528ef3d434a139e17c1e0c1e45fb197be60a3`。
bound.log 保留最初把不等长的历史和队列直接配对时的拒绝。修订后要求原始
MQ01 定义的完整前缀，逐槽复核代次、事件和受理数。transition.json 是最终
结果。190 项离线测试通过，pd_windows 和 bin_conflicts 结果未变。

### 2026-12-16　G 首次非空头检查的条件上界

**独立于 RX 和 RF 的推导。** CCM 槽 5、6 的事件为 52、53，+178 双读
分别为 0、1。后续有效 MQ01 点 6 在事件 61 读到 9，且 START 和 code9
均为 61，三类接收计数之和也为 61。未取 MQ01 点 5 的任一单边值。
保留失败的原相邻区间、未绑定的首个入队及未确定的 PSN。

**实装代码。** 校验 bmic `79ff4ed4…` 的两段映射（文件偏移 0x20258、
0x1f210）。0x3cd22 写 START，0x3cd68→0x3bcd0，0x3bcd8→0x3bce2。
非空时 0x3bd0e 递增成员 +178，随后才在 0x3bd1e 检查 DONE，跳过已完成项。
静态顺序不能证明一个事件内的实际调用次数或跨核可见性。

若同一窗口从事件 0 顺序计数，无复位、其他写者或跨组滞后，每个 START
至多递增一次，那么第二读点之后尚有 8 次增加，却最多只有 53 至 60 这
8 次机会。首次非空头检查只能落在 **52**。反例为 53、54、54、55 至 60，
允许 54 两次递增就同样满足观测。该推导和 G52 条件 RF 位置相容，
仍不证明具体包或实际发射。下一处需要原厂在 DONE 筛选后给出当次选中
描述符的装载身份，并提供同一身份的发射或取消回执。此项和在役成员
独立验算授权各自缺证。

证据在 `artifacts/ws63-audio/hi3372-ccm-first-head-20261216`。
清单 8 项，摘要 `c9df073caf397713c81a84af7c7a9cafb6dd92ffafc728b374a875218b28e64e`。
ordered_heads.py 直接核对原始字节。正式重放见 hi3372_peer/README.md。
192 项主机测试通过，独立 transition 和 g_brackets 与原封存相同。没有新增
硬件、采样或 MIC 判定。

### CDC1 双向同包核对入口

同一鉴权窗口的外部组 8、标签 0、成员槽 0，方格本地组 0、句柄 0x00a2、
连接 1、代次 1，309 父连接 0。子链 PID 0x397bf5。以下为 **候选**，不计入
唯一关联。频率是数字中心及条件模型中心。方向位、计数只在角色分配成立、
现场读到的基准到使用时未变化、PHY SN 为 0 的条件下推算。算法栏只取
本地选择字段，实际引擎输入未证。扫描号从 0 开始，区间左闭右开。

| 条件组和方向 | 两端及采样证据 | SM4、方向与 39 位载荷计数 | 同包缺口 |
|---|---|---|---|
| G53 → T | RX1 起点 16798253，2446 MHz，未见触轨。T 的 RXPD 偏移 12308，324 B、0x80d0。G 的任务读点 slot 6 见一次非空头检查 | 两侧选择 SM4，若成立为 1、53 | G 任务读点未绑定最终选择，缺该次选中及发射证据 |
| T16 → G | 两路起点 10904185，2434 MHz，RX2 未见触轨。T 票 2，装载和归还均在组 16，TXPD 偏移与读到的头均为 7984，F=26352，324 B | T 选择 SM4，若成立为 0、16 | 只用带载位置时 G 仍为选项，增加 RX1 空控制约束才限定 T。缺 G 对应 RXPD |

按 A3 末尾 4 B 为 MIC 的**假设**，G53 正文扫描 [16798989,16819469)，
标签 [16819469,16819725)，CRC24 [16819725,16819917)。T16 相应为
[10904921,10925401)、[10925401,10925657)、[10925657,10925849)。
只索引不透明数据。未输出标签、明文或任何密钥，未把 CRC24 合格计入 MIC。
T16 的归还仍为 UNCONFIRMED。T110 同组持有两笔，不能按同频或归还事件选包。

在方向均指向 G 且 RX1 观察无触轨的条件位置中，G53、60、101、103 的
T 原始状态均为 0x80d0，错误掩码签名均为 0x8010。103 的数字中心是
2434 MHz，模型为 2450 MHz，保留折叠条件。触轨计数只属于仪器，不能证明
309 的接收质量。位 4 的具体含义仍需同硅版 IOB RXPD+2 的定义及多错误
归并规则，或同描述符的原厂判因回执。不能把这四行当成四次独立 MIC 验算。

从仓库根只读重放以下摘录。完整清单见 coupler-rf-evidence.md 的带边复核。

```sh
r=artifacts/ws63-audio
e=$r/hi3372-ccm-edges-20261216
(cd "$e" && sha256sum --quiet -c SHA256SUMS)
jq -c '.positions[] | select(.rails==[0] and (.options|length)==1) |
  [.observations, .options[0].mhz_if_model, .options[0].comparison.t_rows]' "$e/audit.json"
jq '.positions[] | select(.observations[0][1]==10904185 or .observations[0][1]==16798253) |
  {rails,adc_ranges, options, unique_tx_rf_rx, sender_mic, receiver_mic}' "$e/audit.json"
jq '{member, selectors, g_head_bound}' "$r/hi3372-ccm-first-head-20261216/heads.json"
```

### CDC1 原始状态、分支和二次读取

**实板原始证据。** 同轮 `hi3372-ccm-dual-window-20261216/observe/23121309.uart.bin`
第 315～334 行，SHA-256
`f8aa28a2c72ad157e8c550e67de812d1e9eda56dc01b3b432649dac5375a376a`。
19 个 CCM_BLOCK 各三条，每条 11 个非敏感半字。原始非空长 324，观测
SM4 57/57，组号不重复。首读结果不含独立认证判定。

| RXPD+2 原始值 | 个数 | 观察签名，含 DONE | 拒收检查，掩码 0x3b3f | 若重读相同，记录掩码 0x3b7f |
|---|---:|---|---|---|
| 0x80d0 | 49 | 0x8010 | 0x10 | 0x50 |
| 0x8090 | 2 | 0x8010 | 0x10 | 0x10 |
| 0x80c8 | 6 | 0x8008 | 0x08 | 0x48 |

前两类相差 RXPD+2 的 bit6，后两次 0x8090 在组 115、116。记录结构中的
独立 `bit6` 取自另一个字，不能用它替代状态半字。上表末列是条件计算，
未从原厂环形记录读回。即使保留这些位也没有取得该包的独立 MIC 结果。

**同一已实装 ELF 的静态核对。** 以 309 的 b14e0444… 重解指令，区别于
早期 B2_MAP 的地址。ACB 在 0x343cec 取状态、0x343cf2 右移 4，
经 0x343b80 的接收 MIC 使能检查有条件置环境 +261。0x343f94 读标志，
后续还需计数关系成立，0x343fae 调用的函数才可能写原因 27。
IMB 在 0x347c24 检查使能，0x347c2c 检查位 4，0x347c34 传 27。
IOB 在 0x34a8d6 按共同掩码跳转，0x34a6c4 重读状态，0x34a6dc 存掩码值，
回到 0x34a9a8 释放描述符，累计环境 +176 后返回。另一个 IOB 数据入口
0x34a060 检查环境 +265，非零时 0x34a06e 才调用带 MIC 名称的函数，
分配成功后写局部消息字节 61。此处缺少 bit4 到 +265 的因果证据，
局部字节不能替代标准断链原因或原厂完成事件。

**接口边界。** [海思 SLE Connection 文档](https://docs.hisilicon.com/projects/fbb_ws63/master/api-reference/middleware/sle/connection/connection.html)
将 `sle_auth_info_evt_t` 定义为认证结果。与本轮两套配套头、`peer_services.c`
和 `ws63_parent_auth.c` 对照，`integr_chk_ind=0` 是加密与完整性同时启用。
该通知未提供在役 IOB 单包的校验结论。ACB、IMB 对照增加了检查完整性路径
的理由，仍不能据此断言 0x8010 专指 MIC 失败，或判断两端哪一侧生成错误。

**离线复算。** 合并测试 135 项通过，4 套 SDK 的原 `rx-control.json` 完全
一致，另以固定行号及 11 个半字直接重读 UART，逐事件相符。无新增硬件、
RF 采样或会话材料。目录清单 12 项，摘要
`812600982ced78cb81bfe1679430edafac831fa9197790f92423c356b9f45782`。

```sh
r=artifacts/ws63-audio/hi3372-ccm-rx-paths-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
o=$(mktemp -d)
bash "$r/review.sh" "$o"
cmp "$o/paths.json" "$r/current/paths.json"
python3 -B "$r/words.py" "$r/current/review.json" | cmp - "$r/words.log"
```

### CDC1 反向同包判别　309 持有区间与方格分类

**同一窗口的离线复核。** 沿用带边两种扫描起点和允许采样空洞的模型。
先冻结 RF 候选，再比对本地观察。28 个条件位置中 13 个保留 T 发送
的可能性，加入 RX1 空控制后其中 10 个只剩 T，3 个双向仍可行。
不能根据没有 T 装载记录反过来剔除某个 RF 选项。全程无新增发射、
采样或在役验算。仅用原记录中的非敏感控制字段。

**原始记录。** 独立重读 309 UART 中的 98 条 CCM 发送记录和 98 条退休
记录，按装载事件和 TXPD 对应。方格 `member-history.bin` 的 14 次双读、
`install-check.bin` 和 `member-samples.bin` 的 4 次双读用各自的
成员、组、排程和方格任务时间排序。安装观察的连接为 1、成员 0x00a2，
外部组 8、标签 0、槽 0。两端时钟没有直接相减。

| 条件发送组 | 309 持有的本地票号 | 方格相邻观察的组号范围 | 合格空 / bit0 / other 增量 |
|---|---|---|---|
| 15、16 | 1、2 | [11,19) | 4 / 1 / 3 |
| 20、26 | 6、12 | [19,27) | 0 / 1 / 7 |
| 33 | 19 | [31,36) | 0 / 0 / 5 |
| 38、42 | 24、27 和 28 | [36,44) | 0 / 1 / 7 |
| 46 | 32 | [44,51) | 0 / 1 / 6 |
| 51、110 | 37、95 和 96 | 缺有效右端 | 未判 |
| 113、115、116，G/T 均可行 | 98、无、无 | 缺有效右端 | 未判 |

表内每段只计一次，合格非空增量均为 0。组号范围仅定位相邻本地快照，
不指定一条无线记录对应一次处理。方格第 5、13 个读点（从 0 计）双读变化。
第 8 个读点两读一致，但事件和 code9 为 77，接收分类合计 78，starts 为 78。
首次检查因该处不闭合而拒绝，保留 `initial.log`。把该点两侧同时标成无效，
未跨越无效读点或更改原历史报告。组 46 前后的两种读点相隔约 76 ms，
它们只用于额外累计统计，不替代原 80 ms 历史采样间隔检查。

**同包缺口。** 两组内同时持有两笔的情况均已保留。组 42 的票 27 和 28、
组 110 的票 95 和 96，TXPD 分别为 7984 和 8012。后装载时读到的队头都是
7984。若采用各自装载时的基准和 A3 发送 SN 0，39 位计数候选分别为
41 或 42、109 或 110。仅说明两种计算输入，无法确定实际发送选头或在用
计数。即使只有一笔本地持有，也缺方格对应 RXPD。保留每个位置的 ADC
区间与假设 MIC4 边界，实际方向、实际计数、双端 MIC 结论均为空。

**复查。** 基于 2b545fbba 的离线工具增量。180 项通过，旧带边及队头报告
逐字节复现，原媒体退出码仍为 1。首次试算、独立重算和 19 项清单在下列
目录，清单 SHA-256 为 `36d193a7e6c0a2b3b6fd26fdd927597a5928bbaf6afd15a0e336214d21a15f81`。

```sh
r=artifacts/ws63-audio/hi3372-ccm-return-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/code.sha256"
python3 -B "$r/independent.py" | cmp - "$r/independent.json"
bash "$r/replay.sh"
```

### 2026-12-16　双 WS63 的受保护 GFSK 2 MHz 套件对照准入

**问题。** CDC1 的双端 AC1/SM4 有带载原生拒收。原双 WS63 对照
`control-gfsk2m-g301-20261214` 的两份 UART 均为原生行 1，首个带载 TX 和 RX
四个脱敏子 SED 都有保护 0x0f00，选位均为 0，指向 AES。旧记录缺 CM 的
cipher 与 KDF 取值。旧报告及失败退出码逐字节复现，不能用旧轮证明 SM4。
原 CDC1 两侧缺独立同包验算条件，不重开方格、309 或仪器窗口。

**隔离入口。** 仅双 WS63 的 `--pcm-gfsk2m --pcm-gfsk2m-ac1`。
T 用同版受限 Host 原厂查询和 setter，完整保留已有对象版本、唯一命令退休、
队列、策略读回及冷态限制。G 保留默认能力，不带本适配的选择入口。两端
ws63_parent_auth_poll 要求真实同链 CM 结果 1/1/0、双保护、原生行 0。
不改算法派生、子链 IV、计数器、长度、方向、时隙和校验。保留普通 WS63
安装顺序，309 的 VENDOR_IV_LAST 与原厂建链分支不在本轮。AC1 与 HA1
一起选择，无法把结果只归于分组算法。旧轮和新代码不能作性能单变量比较。

**观测判据。** 绑定本代次和本角色。父子 +14 掩码 0x3c00 的两次半字读取
在安装后及每次合格任务检查均为 0x1400，且累计次数等于 1 加 task_checks。
只保留初值和差异计数。首个带载 TX 捕获 7、RX 捕获 1 各自另核对 +14 和
+4 的 0x0f00。缺失、饱和、样本不一致单列失败。没有连续覆盖或空口证明。
仍独立报告正式内容、两向交付和消费、原生拒收、停机与全部资源、严格总结果。
双 WS63 只判定同一套件能否在该本机路径交付，不能证明方格首个拒因。

**冻结。** 先完成两镜像、写前身份、静止和全应用区读回。301 G／305 T
一次，60 s 观察，源各名义 1 s。320 B/10 ms 直交付，2 MHz GFSK，
13+13 tick，60 ms 接收目标。不得追加重试。无标准周期 BODY、无附加 RF。
先保留 301/305 当前分区及旧原始备份，任一身份、占用、读取、退出核查
异常即停止后续写入。故障退出不能作为正常 RELEASE。

**主机。** 基于 a408cf062。两池 Clang 检查 1841/1841、1843/1843，
工具 255 项通过。C 夹具只模拟原厂回调、配置与控制字，不执行射频或实际
加密。复核目录 `artifacts/ws63-audio/gfsk2m-ac1-20261216`，根目录执行
`bash "$r/checks/tools.sh"` 及
`PYTHONPATH=tools/ws63_audio python3 -B "$r/checks/prior.py"`，其中 r 为
该目录。构建入口在 tools/ws63_audio/README.txt。此处未计新 SDK 或实板。

### 2026-12-16　双 WS63 GFSK 2 MHz AC1/HA1 实板对照

**范围。** eed15ad9605246c042638e75acdf1c23f1c9b644，G 23121301、T 23121305。
仅 1 轮，零重试。正常冷配对、标准建链指示及应用启停，320 B/10 ms 的
opaque 直交付，未加周期 BODY。2 MHz、13+13 tick、接收目标 60 ms。
未操作方格、309 或 E310。它们的 CDC1 仍按原结果验收。未调整 IV、方向、
计数器、加密或 MIC 检查。主机和构建通过。**严格实板验收失败**。

**部署。** 两份 SDK 各核对 1432 个构建文件。回读起点均为 0x230000，
结束地址均指首个不包含字节。先逐字节比对 6351bed6c 旧应用，保留恢复包。
仅写表内应用范围。新应用逐字节回读时延伸至 0x3e5000，每板 1789952 B，
分别与签名应用、扇区尾填充值 0xff、写入范围外的原读数比较，全部相符。
逐板烧录后单独启动的发现超时仅用于等候静止，G 阶段 2、T 阶段 4，
没有纳入联合轮。UART 及退场快照各自保留。

| 角色和写入结束 | ELF SHA-256 | 签名应用 SHA-256 | FWPKG SHA-256 |
|---|---|---|---|
| 301 G 0x3bd000 | f2ee6052555f3f8b34b77aec35d66b2f23fae32a310231cb716e94d0650690be | d7f3e600fef217690d466da15f9cbe83019d1eb0142b7d1c9771ad4725071bb2 | 5bca9f350fa58e0ba7df04f8a3508e4ca52d7fc0a63f1443740e5e7f7ac1511f |
| 305 T 0x3be000 | 7097edb522799b5865a44da6ac969501e30fcb3fd52016f17ad5f7e14843a549 | b59896e744799ad54448c24dd70d0199f18fb0a2159bd6418d6a85da3236550a | 90af776d1e2d5c82cc7f87249a4cd3ac04268444983c0e46e2e4cc86ee4a13be |

**同代次实测。** T 原厂策略 0x1c07 状态 0，G 仍用默认能力。两端
CM cipher/kdf/integrity 为 1/1/0，父保护 0x0f00，原生算法行 0。
父子选择字段初次加任务复核 G 109 次、T 110 次，选位 0x1400，差异 0。
首个有载 TX 和 RX 共四份脱敏子 SED 也相符。仅支持采样点为 SM4。
两端 127 个原生描述符中错误均为 0，包含空帧，未出现 0x8010。

| 方向 | 源首末生成完成跨度 | 生成／装载／退休 | 对端提供／复制 | 正式正确回调 | 消费／补零 |
|---|---:|---:|---:|---:|---:|
| 301 → 305 | 989702 µs | 100／100／100 | 100／100 | 100 | 99／0 |
| 305 → 301 | 999320 µs | 101／101／101 | 101／99 | 98 | 98／0 |

两端内容错、重复、乱序和 ISR 回调均为 0。301 复制前受阻 2 次，
服务层 stopped 1 次，仅总数闭合。无法逐帧归为空口缺失。发送 201 笔均
UNCONFIRMED。未证明确认、MIC 或端到端时延。60.110 s 为观察窗口。

**首帧交叉检查。** 先核对同一鉴权父链、方法、OPEN、图和角色，
再核两端首包所有者、组、基准、PD 与接收方原生身份及首帧回调。
两端 B=29412、P₀=29414、F=D=29416，业务 320 B，两端描述符长度 324。
逐字节独立重建 160 个小端样本递增的斜坡。仅比较有效 320 B。

| 发送 → 接收 | 组、TX／RX 基准 | TXPD／RXPD 偏移 | RXPD+2／+4 | 起始样本 | 回调 CRC32 |
|---|---|---|---|---|---|
| 301 → 305 | 15 | 7900／12236 | 0x8080／0 | 0x1001 | b9a27f3a |
| 305 → 301 | 17 | 7928／12380 | 0x8080／0x0100 | 0x8002 | c5e02d30 |

组号只用于当前这轮有界观察。PD 读点没有给出实际引擎输入、PHY SN、
空口密文或有效标签。接收缓冲有效数据后的 8 B 不用来推测 MIC。

**原失败分账。** 305 的 100 个事件和子 SED 组号匹配，组内相位检查
0/100，前四次为 −3 µs。301 为 98/98、首四次 1613 µs。未移动时轴。
305 的 STOP_TAIL 有 5 帧应排空，消费 4、超期 1、取消 0，tail_result=-8。
STOP_FAILURE 原因 1 对应 audio_core.c 的游标越过一帧。序号 110 的到期
为 7581056 µs，STOP 受理已晚 9882 µs，决定时已晚 10082 µs。
相邻轮询间隔 13795 µs。判定时早于排空总期限 7690915 µs，不能据此
断言是哪段工作占用。301 尾部 6/6。两端 STOP 和 RELEASE 的异步完成均为
0，正常断开，退出后各 13 项静止字段均为 0，各 2 个 credit。无再次 START。
原始 control 与 gfsk2m_evidence 两项退出码都为 1，保留各自的全部失败检查。

**可用结论。** 同版两块 WS63 在本组合、该短窗能双向接收受保护 PCM。
可排除“本机 2 MHz GFSK 只要选择 AC1 就一定在首个有载描述符拒收”。
不能外推至方格的厂商建链、线上封装、互通安全上下文或长期交付率。

**原始记录。** 以下命令只读。构建参数见 build/build.sh，写入及运行实参见
build/plan.json，操作脚本为当次记录，已消费。两个构建目录为
build-gfsk2m-ac1-node{1,2}-20261216-r1。制品及旧恢复包留在本机。
联合轮 155 项清单摘要 b1f5f014d8c058f6a59ebb8729c71607fead3d26beffe0552c00dedf9306d8ef。
审查、构建、烧录、回读与退场记录 298 项清单摘要
c6034c4c1f856c28b8c64d38fe916dc2208e082f4eb72f610c94161febd1b4b9。

```sh
set -eu
a=artifacts/ws63-audio
d=$a/control-gfsk2m-ac1-g301-20261216-r1
r=$a/gfsk2m-ac1-20261216
for path in "$d" "$r"; do (cd "$path" && sha256sum --quiet -c SHA256SUMS); done
code=0
python3 -B "$d/gfsk2m_evidence.py" "$d" > /tmp/ws63-gfsk2m-replay-$$.json || code=$?
test "$code" -eq 1
cmp /tmp/ws63-gfsk2m-replay-$$.json "$r/analysis/gfsk2m.json"
PYTHONPATH="$d" python3 -B "$r/analysis/review.py" | cmp - "$r/analysis/review.json"
```

### 2026-12-16　相同 T 方向的受保护首包和 CDC1 拒收

**实测记录的离线比较。** 固定各自的父链、同轮安装和本地组。三轮之间
只比较控制字段，不能把不同链的包、计数或句柄关联为同一个包。
305 在旧轮和 AC1 轮的 T 方向均有合格带载，前四条 RX 身份的 control 均
为 0。309 的 57 条非空拒收与 305 的 AC1 首个合格 RX 在 PHY_OBSERVE
的 10 项、RADIO_BUDGET 的 12 项及 CM 回执 4 项相符，完整字段列表见
result.json。三个窗口均只取白名单字段，未读标签或会话密钥。

| T 接收条件 | RXPD+2 | +4 | +24 bit6 | +26 | 选位 | 基准与所记事件、SED 组 |
|---|---|---|---|---|---|---|
| 305 AC1 合格首包 | 0x8080 | 0 | 0 | 0x2890 | 0x1400 | 15 一致 |
| 309 CDC1 49 条 | 0x80d0 | 0 | 0 | 0x2890 | 0x1400 | 各自一致 |
| 309 CDC1 2 条 | 0x8090 | 0 | 0 | 0x2890 | 0x1400 | 各自一致 |
| 309 CDC1 6 条 | 0x80c8 | 0 | 0 | 0x2890 | 0x1400 | 各自一致 |

**约束。** +26 的高 11 位为 324、低 5 位为 16。上述三项相同的 PD
字段不能独立解释拒收。错误路径中字段有效性和实际引擎使用值仍缺证。
对 98 条 TX 和 57 条 RX 的 11 个公开半字重编码，逐行核对 309 UART。
原带边审查的 28 个条件位置均有 A3 候选头 0x2880000。在允许空洞并
加入 RX1 空控制约束后，15 个仅余 G 的位置在 309 端均为 0x80d0。
两次 0x8090 在组 115、116，方向均未决，不能拿它们与 305 的 0x8080
做仅翻转 bit4 的同包试验。三次方向未决全部保留。

反向也有先后差异。两轮双 WS63 的 301 收端首四次 control 都为 0x0100，
对应 T 首次装载晚于其首次合格接收。CDC1 的 10 个仅余 T 的条件位置中，
组 15、16、20、26、33、38、42、46、51 本地 T 分类为空，110 为错误。
没有证据表明 T 已经合格收到同组 G 带载。不能将 A3 候选的零字段与
0x0100 直接比较为反馈错误。需同组 G 最终收发选择、成功接收反馈和
实际引擎的方向与计数。缺少上述观测时，不翻转方向或重置活动计数器。

**复核。** 在 97bd2e5a0 上增加 `--first-native`，默认输出在两轮均逐字节
复现。额外检查四方向首个合格 TX、RX 的有效字节、组与回调摘要，四项
匹配，原退出码均为 1。258 项工具测试通过。只在内存更动 305 的第 161 个
字节，单向匹配失败，未写原记录。没有新增 RF 和实板。实包独立验算及
唯一 TXPD—IQ—RXPD 关联仍为 0。发送 MIC、接收预期与 0x8010 判因未决。

比较记录清单摘要 `238ded139788f41da9b48dccfd5381d565b8eee967a7f259b70205a8d8f888f7`。
新入口记录清单摘要 `5a2b3a1df3fccb8be4d412cf45ee7aea3f08787d9a6d013cc659babd69bff303`。

```sh
set -eu
a=artifacts/ws63-audio
c=$a/ccm-role-controls-20261216
n=$a/gfsk2m-first-20261216
for p in "$c" "$n"; do (cd "$p" && sha256sum --quiet -c SHA256SUMS); done
python3 -B "$c/review.py" | cmp - "$c/result.json"
bash "$n/replay.sh"
PYTHONPATH=tools/ws63_audio python3 -B "$n/corrupt.py" | cmp - "$n/corrupt.log"
```

### CDC1 同包验算缺口　DONE 筛选、队头发布与完成次数

沿用 2026-12-16 的一次方格 G／309 T，代码基础 `7be411197`。没有新烧录、
复位、发射或采样。既有 G52 推导约束的是非空队列检查的次数。筛选后
的同一描述符及其复用代次仍缺证。发送 MIC、接收端预期和 0x8010 的
专属含义三项保持证据不足。

**静态复核。** bmic `79ff4ed4…` 的 0x3bd00 遇空表在 0x3bd2a 取零，
0x3bd38 写 SED+22。非空表先在 0x3bd0e 累加 +178，再跳过 DONE 项。
全 DONE 时 0x3bd24…28 直接返回，保留旧队头。存在合格项时
0x3bd2e 右移两位写字地址。实装 ELF `29dc0802…` 中
0x70120dba 完成路径消费成员和数量。0x7012d4c8…e8 的本地单播分支
按成员构造 7 B 类型 6 通知。中间的两字节来自成员 +4 的父连接字段。
0x701394bc 转交消息 0x17。现有路径没有逐包 PSN、事件和 PD 代次。
SDK 的反汇编见 completion-sdk.asm，系统 llvm-objdump 缺部分扩展指令。

**实板旧记录。** 代次 1、连接 1、外部组 8、槽 0、成员 0x00a2。70 次
事件含 2 次非目标，68 条同成员回执均非零，数量和、实际应用及额度归还
均为 68，故每次为 1。CCM 槽 5 结束于本地 7068310 µs，已接受 1，
队头 0。槽 6 开始于 7079060 µs，已接受 2，队头 6694，+178 为 1。
第二帧计划生成于 7071515 µs。仅在有序、可见且该例程唯一写入的
前提下能推断发生过合格选头。后续槽 3、7 同为 6694，旧地址留存与
同址新选的可见结果相同。不能把首笔 A4 的 PSN 0 或 IQ 候选绑定到它。
若后续有独立实板窗口，可在第二帧生成前做一次同成员有界双读，保留
原过期检查。该点仍缺原厂发送或取消回执，不单独为此重跑。

**离线验证。** `tools/ws63_audio/hi3372_peer/README.md` 的
`--g-publication` 和独立读点脚本一致，旧 `heads.json` 逐字节相同。
同目录 725 项主机测试通过。证据包
`artifacts/ws63-audio/hi3372-ccm-publication-20261216/` 共 12 项，
清单 SHA-256 `f8497ba45ac0024800b867e87f9ab1d89b1ef330c40c041be2e78c7965f33fbf`。

### 2026-12-17　CDC1 成员、父链及本地失效原因

继续复核原 CDC1，新增实板轮次和 RF 采集均为 0。保留 51 个 0x8010、6 个
0x8008 及原业务 FAIL。以下记录的身份到链路或成员为止。

| 原始记录 | 复核结果 | 可解释范围 |
|---|---|---|
| 方格 observed-3372/native-member.bin、media-credit-tail.bin | G 代次 1、连接 1、组 8、成员 0x00a2、槽 0，单次 DOWN 的 reason 为十进制 16 | 两份本地成员记录一致。未把 309 的枚举套给方格 |
| 309 observe/23121309.uart.bin 第 75、151、154 行 | T 父代次 1、连接 0，一次鉴权成功。断开和 QUERY_RESPONDER_END 均为十进制 17 | 配套 sle_connection_manager.h 的本端断链 |
| 同一 UART 第 276、277 行 | T 子代次 1、IOB 1，退场时累计一次本地检查失败，first 为 −9，reason 为十进制 20 | ws63_parent_crypto.h 的 WS63_CRYPTO_LIVE_PARENT。仅说明该次父链有效性检查失败 |

本机 T/XS 10003-2025 V1.1.0（PDF SHA-256 `b369695d…`）§7.5 图 6
使用 SDU 序号及正确、错误、丢失、预留四种状态。§9.1.5 的断开事件 0x0005
使用连接句柄，§9.1.39 的 0x002E 含设备级比率。资料性附录 B 的错误码 0x1B
与 IOB 描述符没有已验证的映射。OpenHarmony 的 dli_errno.h 第 53 行和
sm_dft.h 第 163 行也只在连接终止层命名 MIC 失败。

`ccm_evidence.py --rx-control` 复用已有重放，新增 `.non_packet_status`。
它校验两端各自的身份和退场，拒绝旧代次、混合成员、重复断开和前后不一致。
把模拟断开改成 0x1B 后，发送 MIC、接收独立预期及 IOB 排他拒因仍为 null。
仍需在役成员的受控验算结果、双方实际选中描述符的复用代次及同包拒因。
这次没有导出安全材料，也不能从已退休的会话补得上述结果。

主机 726 项通过，旧 `rx-control.json` 逐字节相同。以 `80084007b` 为基础，
见 `artifacts/ws63-audio/hi3372-ccm-status-20261217/` 的 `tool.sha256`、
`references.py`、`references.sha256`、`replay.sh`、`reasons.json`。
首次引用脚本的文本行号断言误差保留于 `ref-first.log`，按原文修正后校验通过。
清单 11 项，SHA-256 `05469e03026297163a4bd9dd76b94e4db9087b42c45c569d7faa9cf2ca99b349`。

### 2026-12-17　CDC1 双路数据和地址复用反例

**证据。** 基于 4b786a143 的已封存实板和 E310 双收，新增实板和 RF 窗口
均为 0。复算工具在既有同步和 CRC24 筛选、频带边缘审计后才取本地描述符。
独立解码的 34 路记录包含 22 个单路位置和 6 对双路观察。双路中 5 对
同扫描点、1 对相差 1 个采样点。按不同扫描点核实 29 个区间，按接收器
核对 34 份观测。双路 320 B 候选正文和末 4 B 分别相等，仅证实两次
解码一致。按 28 个位置比对完整 324 B 数据区，摘要均不同。可排除这些
位置间的逐字节原样重复。同一 SDU 再次编码、未覆盖的包和发送者均未判定。

**推断边界。** 28 个 A3 候选同为 0x02880000。允许采样空洞且采用 RX1
空控制约束时，15 个位置只余 G，10 个只余 T，3 个仍有两种解释。以下反例
只针对这一条件模型，未使用摘要、载荷或板端结果决定方向。组号并非空口
恢复的全局序号。表中的地址都是 309 的本地偏移。

| 条件发送方 | MHz | 组 | 重复的公开字段 | 区别 |
|---|---:|---|---|---|
| T | 2434 | 16、20、38、46 | 装入 TXPD 和当时链头均 7984，F=26352，长度 324，状态 0 | 本机票 2、6、24、32，四个数据区各异 |
| G | 2434 | 52、103、106 | RXPD 12164、0x80D0、长度字 0x2890、控制 0 | 三个数据区各异 |
| G | 2438 | 71、98 | RXPD 12308 和同一组控制字段 | 两个数据区各异 |
| G | 2446 | 53、80 | RXPD 12308 和同一组控制字段 | 两个数据区各异 |

T20、38、46 均只见于 RX1 且无触顶字，仍可构成反例。三者均超出前四个
完整 TXPD 快照，仅核对到装载和退休。仅数据允许空洞时这三处两向都可能。
G52 和 G106 均有触顶字。没有将带削顶观测当作无失真的链路质量证据。
表中字段不能作唯一包标识。缺少同一成员的真实发射选择、描述符复用代次、
空口可对照的独立身份及在役片内核验结果。唯一 TXPD—IQ—RXPD 仍为 0，
发送 MIC、接收预期和 0x8010 排他含义均无结论。保留正常加密和原 FAIL。

**重放。** `--edge-report` 加 `--pd-aliases`，见 hi3372_peer/README.md。
仅重放，不读取设备。首版错误地按接收器数要求一一对应扫描区间，见 first.log。
现按不同起点数验证，并逐接收器与独立解码比对。附加项以外的旧重放逐字节
一致。工具套件 730 项通过。清单 14 项，摘要
`c975d6bf176d652c9d95d3de30d64e160b370027111e5f90707a64c9065dacf4`。

```sh
set -eu
r=artifacts/ws63-audio/hi3372-ccm-alias-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/control/metadata_only.py" | cmp - "$r/control/report.json"
bash "$r/replay.sh" | cmp - "$r/with-aliases.json"
python3 -B "$r/check.py" | cmp - "$r/exclusions.json"
```

### 2026-12-17　CDC1 在役验算能力和同包判据复核

以 a64e261d2 重放已封存的 **一次** 方格 G／309 T 正常加密通信和同窗
E310 双收。沿用 39cef0bcc 实装及 bmic
`79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。
未复位、重跑或补采。公开收发接口、实际 ELF 与四套 SDK 拒收分支重放
逐字节吻合。可见的通用密码运算没有绑定在役成员并以单包为单位只回报
独立校验结果的契约。未导出密钥。保留正常鉴权、逐链初始化、加密和 MIC。

| 判据 | 现有观测 | 结论与缺口 |
|---|---|---|
| 算法与协商一致 | 父链 AC1，G 7 个有效读点，T 4 个，父子均 SM4。T 另外 98 个装载点和 57 个非空拒收点的选择均为 SM4 | 有效样本通过。G 缺 1 点，T stable 在事件 46，早于 T 首次非空 RX 52。不能推断引擎逐包执行正确或全程没有覆盖 |
| 方格发给 309 | 候选 G52，RX1 起点 16638254，SN 0，长度 324。T 事件 52 的 RXPD 12164、基准 52、状态 0x80D0。G 该事件双读基准 52，队头数 0 | 只有相位假设成立时才对应。按该假设方向 1、计数候选 52，缺实际发射 TXPD 和两端独立结果 |
| 309 发给方格 | 候选 T16，RX1、RX2 同起点 10904185。T 本机票 2，装载 TXPD 7984，F=26352，长 324，SN 0，基准 16，同组退休 | 定向另依赖空控制模型。方向 0、计数 16 仍为候选，缺真实选择及方格对应 RXPD |
| 发送端独立 MIC | 两方向均未唯一关联，0 包可验 | 未执行，正确性证据不足 |
| 接收端独立预期 | 无对应在役上下文的结果回执 | 未执行，一致性证据不足 |
| 0x8010 等价于完整性失败 | 51 次与另 6 次 0x8008 均走同一原生拒收分支 | 证据不足，不能由错误掩码、历史负对照或 E310 的 CRC 判定 |

密文和 4 B 保护尾的候选扫描范围见 coupler-rf-evidence.md 带边复核。
实包 39 位计数须有实际方向、基准生效点和 SN。空口身份仍缺双方实际选择
的描述符及复用代次，不能采用表中候选数值代替。保留
`mic_verified=false` 的原义“未独立验算”。发送、接收和拒因三个结论均为
`null`，不计错签或通过。当前成员已退场。继续验证需要原厂在役单包核验
回执和 IOB 专属拒收原因，分别关联上述身份，仅保留结果和非敏感索引。

**公开诊断字典。** 归档脚本逐份固定相对路径与摘要后审查消息 NAME。
T acore 463 份 XML、6011 条名称，G common 58 份、373 条，
demo_bmic_rx 407 份、7681 条。限定 IOB 或 ICB 及完整性等名称组合，
只命中 WS63 `closed_comp/evt_task_gle_iob.c.xml` 第 3 行 othererr
（源位置 412）。下一行只列 8 包状态。ACB 专有 MIC 消息位于
`evt_task_gle_acb_isr.c.xml` 第 8 行（源位置 529），不能套给 IOB。
G 的 gle_hci_ev.c.xml 第 26、28 行是缓冲和完成信息，gle_isom_core.c.xml
第 15、17 行是建链。名称筛查不覆盖未公开实现或未命名事件。

复现依赖见 tools/ws63_audio/hi3372_peer/README.md。字典清单摘要
`26cb521bc1650f894df08a414fae60eeb7f41391e3fbdb0ebe047cd055e33f88`。

```bash
set -eo pipefail
r=artifacts/ws63-audio/hi3372-ccm-dictionaries-20261217
w=tools/ws63_audio/hi3372_peer
base=artifacts/ws63-audio/hi3372-ccm-dual-result-20261216
export PYTHONPATH="tools/ws63_audio:$w"
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/review.py" | cmp - "$r/result.json"
python3 -B "$w/iob_control_evidence.py" --ccm-service-scope | cmp - "$base/active-scope.json"
python3 -B "$w/ccm_evidence.py" --rx-control --compare-sdk ../fbb_ws63_mesh/sdk \
  --compare-sdk ../../opensparklink/fbb_ws63/src \
  --compare-sdk ../hi_aiot_solution/hi_aiot_solution/ohos/device/soc/hisilicon/ws63v100/sdk \
  | jq -e '.rx_control' | cmp - "$base/rx-control.json"
```

### 2026-12-17　双 WS63 的 2 MHz 接收相位对照

仅离线复算 G301／T305 的 AC1 和 STOP 两轮。原实板分别见
`control-gfsk2m-ac1-g301-20261216-r1` 与
`control-gfsk2m-stop-g301-20261216-r1`。冻结前源码 e2d9f9b03。

| 轮次及接收端 | 身份投影落在组内 | 首 4 条身份相位 µs | 稀疏描述符相位 µs |
|---|---:|---|---|
| AC1，G301 | 98/98 | 1613、1613、1613、1613 | 1612～1613 |
| AC1，T305 | 0/100 | −3、−3、−3、−3 | −3～−2 |
| STOP，G301 | 97/97 | 1613、1613、1613、1612 | 1612～1613 |
| STOP，T305 | 0/100 | −2、−2、−2、−2 | −3～−2 |

**方法与限制。** 身份记录的细时标已转换为递增值。用原任务参考序号、
代次、捕获窗和带符号的 30 位粗时标差还原。第二条路径用原始 RX 描述符
的 125 减倒计时值，对照本地排程和父参考。原生 map 选择范围提前 1 tick，
事件 0～3 逐项核对两份记录的本地、远端、参考序号和龄期。事件 31、63、95
沿用同一代码的保护偏移，未另有启动行。两组四条记录不能配成同一批包。
G 按协商时隙的名义接收位置为 1625 µs，T 为 0。保留相位的符号，未将
负值取模、调整接收基准或重定义通过条件。

T 的有效交付与组内投影失败可以同时出现。不能把负相位当作实际发射
提前量，不能据此修正方格的时钟、推断 0x8010 原因或给出单向时延。
两轮原 FAIL 不变，未新增 SDK、硬件或 RF 实验。

复现 `r=artifacts/ws63-audio/gfsk2m-phase-20261217`，仓库根运行
`bash "$r/replay.sh"`。默认输出逐字节相同。4 端共 32 个时标、参考和
计数破坏样本均拒绝。定向 36 项、工具回归 411 项通过，覆盖有交集。
清单 35 项，摘要
`8a8367d80c008e4b414249536f9c8b74b293ca1f2229c2d01f0e14b8789fb08e`。

### 2026-12-17　CDC1 方格通用校验入口的最终链接边界

**要解决的问题。** 之前已查到通用驱动对象和未登记的函数名。此次用
同一实装的调试定义区分两种可能，编译时选择了不支持分支，或编译了
实际实现但未保留独立入口。没有重开设备、补采或应用会话输入。

**方格资料与当前接口。** 版本 01，2026-06-30。路径均相对
`../hi3372/ReleaseDoc/软件资料/`，下表为印刷页。

| 原厂资料 | 能确认的内容 | 与目标的差距 |
|---|---|---|
| Hi3372V100R001 安全软件 使用指南，2、6 页 | §1.1.1 列出通用 SM4 CCM，§1.2.2.2 有单包解密校验流程 | 需要调用上下文和输出缓冲。没有由已鉴权的 IOB 成员和一次实际收发取得内部验证结果的接口 |
| Hi3372V100R001 星闪API 使用指南，8、19 页 | 连接加密状态、音频流状态和同步链路绑定 | 对照 headset 的 `ssf_as.h` 50～64 行与 `ssf_as_stru.h` 247～250 行，绑定参数只有声道和成员句柄，不能指定单包 |
| Hi3372V100R001 射频 测试指南，19、21 页 | 这一厂测发包入口的长度为 0～255 B，表 2-18 返回状态、包数和 RSSI | 这个限制仅针对该测试入口。不能套到在线 IOB 的 320 B PCM，不能用厂测计数代替逐包校验 |

**实装静态证据。** 以 CDC1 的 `demo_bmic_rx` 清单、已回读签名镜像和
ELF `29dc0802…`、map `ecd04d36…` 为准。应用驱动按 headset 源码核对。
构建另取 microphone 中配套的连接管理头，不混用两个目录的驱动行号。

| 独立定义 | DWARF 来源及低地址 | 链接复核 |
|---|---|---|
| `uapi_drv_cipher_symc_ccm_decrypt_verify` | cipher_simple.c:271，低址 0，标称 46 B | 命中已编译的实现定义，未命中 :360 的不支持分支。没有对应定义符号、代码输入段或该范围内的可执行映射 |
| `drv_cipher_symc_ccm_decrypt_verify` | drv_symc_ccm.c:145，低址 0，标称 136 B | 排除头文件声明。map 中整个对象只保留 6 个调试输入段 |
| 对照 `uapi_drv_cipher_symc_crypt` | cipher_simple.c:20，低址 0x7009ad46，36 B | 可执行映射、符号和 map 均存在，指令在签名应用偏移 0x6dd46 唯一匹配 |

两层校验定义各有 13 个形参。仅核对公开签名，未读取或记录任何参数值。
结合前述 `55c77d380` 的在役成员授权审计，这里排除了“出现调试函数名
就能在当前应用调用”的解释。即使重链通用函数，仍缺受保护的在役成员
授权和实发、实收包身份。结论不外推到不可见的 Controller 能力。
实包独立校验次数仍为 0，发送正确性、接收端预期和 0x8010 判因均未决。

**复现与回归。** 以 d30ac1e24 为基础，见工具 README 中
`--ccm-service-link`。归档 `artifacts/ws63-audio/hi3372-ccm-guides-20261217/`
有文档、源码、回读和实装文件摘要，实装审核结果、拒绝改根及导出测试、
4 项定向测试和含上述用例的 734 项方格主机测试均通过。之前的
`--ccm-service-scope` 字节不变。清单 15 项，摘要
`b24f187b654d4d8937bc6b25e56dbbcb6f5951cfa822567e8d9acd4429d545f4`。

### 2026-12-17　CDC1 实装 309 的通用配置路径

**范围。** 离线核对方格 G／309 T 的同一轮 CDC1。要判断通用接口能否
承接一次独立 SM4-CCM 验算，先查模式准入。只核对公开枚举和静态代码，
未调用密码运算、读取在役材料或改变设备配置。以下均无新增板测。

**实装身份。** T 源码 `71b048b86`，部署 `39cef0bcc`，ELF `b14e0444…`。
同轮 `readback309/application.bin` 范围 [0x230000, 0x3c6000)，内容为
1661184 B 签名应用和 1792 B 的 0xff。下列 4 个 ELF FUNC 的完整指令各在
读回中唯一出现，偏移与链接地址减 0x230000 一致。用 SDK 的 objdump
单独生成各函数反汇编，与归档逐字节一致。输入清单见下方目录。

| 入口 | 字节数 | 指令和源码对应 |
|---|---:|---|
| uapi_drv_cipher_symc_set_config | 10 | 0x3af5d4 调内核接口，cipher.c:57 |
| kapi_cipher_symc_set_config | 268 | 长期上下文 0x3ae8d0 调驱动，短期上下文 0x3ae8f8 直接调参数检查，kapi_symc.c:510、513 |
| drv_cipher_symc_set_config | 356 | 0x3abe44 调同一参数检查，非零结果返回，drv_symc.c:330 |
| inner_symc_cfg_param_check | 222 | 0x3abd52 区分 AES 和 SM4，0x3abd5e 的无符号比较对应 drv_symc.c:227 |

**静态结论。** 4 项枚举在该 ELF 的各 9 个定义中一致。AES 为 1，SM4
为 2，CFB 为 4，CCM 为 5。通过前置检查并抵达 SM4 分支时，模式值
大于等于 5 会返回参数错误。两种上下文都不能通过这个通用接口配置
SM4-CCM。较低模式或 AES 是否通过后续检查不在本次结论内。

**对实包的限制。** 这个分支属于通用配置接口，不能解释 RXPD 的
0x8010，也不能推断专用 IOB 引擎是否支持独立验算。CDC1 的实际非空
拒收、算法读点、空口条件位置与唯一关联 0 包均不变。两端仍缺在成员
有效期内把实际选中描述符与同一次空口 PDU 绑定、仅返回独立结果的
受支持入口。本轮已经退场，不能事后填入发送或接收 MIC 结果。

**复核。** 基于 `12600be8c`，见 `tools/ws63_audio/hi3372_peer/README.md`
的 `--ccm-service-link both`。归档
`artifacts/ws63-audio/hi3372-ccm-receiver-20261217/result.json` 包括
四项枚举、两条路径、各函数偏移及哈希和整区回读哈希。SDK 独立复核
见同目录 `proof.sh`、`lines.txt`。7 项定向和包含它们的 737 项主机测试
通过，旧 G 链接及接口范围结果逐字节不变，改根、替换 SDK 或导出均拒绝。
清单 27 项，摘要 `7867329e710011d537a18cce7e2267422eabd456c742d1e76b693001b3b93165`。

### 2026-12-17　原厂 B0 两向 SDU 长度的准入修正

**静态。** 以 `611623f52` 为基础。bmic 签名 Controller
`79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`，
核对映射后 0x55452～0x554B3（文件偏移 0x38992 起 98 B）的 27 条指令。
0x55482～0x55492 取 G 向 13 位，0x55496～0x554B0 合并完整 B0 零基
字节 51～53，再取 T 向 13 位，分别写到 +66、+68。完整报文位起点依次
为 400、413、426、439，后两项为两个 PDU。此宽度是固定原厂布局，
不扩大标准、本机能力或本次 320 B 配置的接纳范围。

**第一处不一致。** 309 在 `vendor_apply` 中从正文 +47 读 16 位右移
5 位，离线 `inspect_vendor_context` 只读完整报文字节 50～52，两者均
漏掉 T 长度高两位。现在完整取两向 SDU，屏蔽后续 PDU 位。正文已有
56 B 定长检查，离线同时要求完整的 60 B B0 和 36 B B2。保留后续
严格布局检查，该检查原本就能阻止错误尾部安装。

**主机。** 仅改 B0 字节 53 低两位，T 的 2368、4416、6464 B 旧解析均
得到 320 B。旧版两条原生 C 路径的首个反例及 Python 三个反例失败，
修复后均拒绝，后续正确 B0 仍可接纳。两池 Clang 检查 1849 和 1851 项
通过。方格 80 项定向和含它们的 737 项主机回归通过。首轮虚拟环境缺
SciPy 导致 7 个错误，保留日志，系统 Python 3.14.10 和 SciPy 1.16.2 重放。

**历史板端回放。** CDC1 的 309 UART 摘要 `f8aa28a2…`，父代次 1、
组 8、标签 0，B0 尾部 `40 01 28 1c 85 a3 d0 00 0d 00` 对应 SDU
320/320 和 PDU 上限 327/327。旧解析未错读这次实测。原 paired、
retirements、flow 三份输出逐字节相同，退出码 1、0、0。不能据此解释
0x8010 或推断 MIC。此节点没有 SDK 实装、板测或 RF 补采。

仓库根下执行以下命令只读复核。归档清单 38 项，摘要
`c4a214239f38cad8ffc8f56c833d2bf64715454b956efacdc1362893300ba5c2`。

```bash
r=artifacts/ws63-audio/hi3372-precursor-sdu-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

### 2026-12-17　方格反向 START 的接收提交边界

**源码与复现。** 基于 5b3dea373，正常和 400 ms 先收两种构建都在
`hi3372_pcm_media_sink_start` 接管成员后才由 SSAP 任务提交实际应答。
在应答调用尚未返回时注入一个正确的 0xa4、成员 0xA2、PSN 65534、序号 0
的 320 B 帧。旧代码在两种构建的成功和失败应答前均提前回调，夹具时钟
首回调 10000 µs、首次应播 70000 µs。这个窗口是主机复现，CDC1 实板
没有对应的有效 ICB，不能解释 309 的原生 0x8010。

**修正。** 原生媒体分支在绑定时先接管 ICB。待应答提交成功、AS 状态
完成、同一父链及双向路径复核后，在分派锁中一并发布 streaming 和接收
许可。早到 ICB 只记 before_start 并经原 fsm_free 释放，保留首个原始
输入快照，不解析状态、不占用 PSN 或播放轴。STOP 抢先关闭时不能重新打开。
回调及其分类在同一短锁发表，内容核对和复制仍在锁外。

**验收。** v2 复用 960 B 记录的末四字节。按早到、已决定和未完成回调
核对匹配总数。成功 STOP 后只允许 stopping 继续增长。反向请求槽保留
最后一个请求，v2 只用唯一请求证明 START 的归属。v1 保持历史口径。
主机应答成功时再次交付同 PSN，从 65534、65535、0 回绕，300 帧有效、
300 消费。应答失败和途中 STOP 均为零回调、零消费。Host 借用、释放和
迟到拒收分账通过。串口、Controller、时钟和控制应答均未实测。

**复核。** 下列脚本只跑主机和历史记录。两份 Clang ASan/UBSan 脚本通过，
含 21 个媒体、8 个先收、16 个 START 场景及 85 项路径检查。方格工具
742 项通过。CDC1 原 paired、retirements、flow 逐字节一致，退出码
1、0、0，未补跑实板。清单 791 项，SHA-256
`2821ccfc0f9117230b53086f1bbacc936087356dddf906fd00eb38351a2e624e`。

```bash
s=artifacts/ws63-audio/hi3372-start-commit-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
bash "$s/replay.sh"
bash "$s/all.sh"
```

**方格 SDK 构建与链接。** 源码 `ae8249423`，沿用实板 CDC1 的 demo_bmic_rx、
400 ms 先收和 CCM1 参数，输出目录单独指定。原厂 bmic 仍为
`79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。
ELF `da4984fe22826f4ec8ee7fab4b123d827464dff7ff4961a48a63495669560079`，
签名应用 `32a811a94140fdb7afa6a3873779fcf45f5dab00d2ab9ac675de34fa57b5a76e`。
原厂 ICB 分派的唯一接收入口和媒体链接检查通过。实际 duplex 的顺序为
0x7005F9F4 绑定调用、0x7005FA06 提交响应、0x7005FA2C 完成 AS、
0x7005FA7C 决定门控、0x7005FE00 提交 PCM。更早的 0x7005F9A2 是拒绝分支。
记录为 960 B。静态调用点不证明设备执行。未部署，未改变最近实板结论。

```bash
s=artifacts/ws63-audio/hi3372-start-sdk-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
bash "$s/linked.sh" | cmp - "$s/linked.asm"
python3 "$s/check.py" | cmp - "$s/verified.json"
# 如重建，先在 build.sh 副本中把 checked 路径改为全新输出目录。
```

清单 17 项，SHA-256 `d42ca68e915df8d2c81b91b7c596f9a3d8d4afc659baf3199369986bdc1bce4c`。

### 2026-12-17　方格 STOP 在最后一次等待后复核期限

基线 `bce3f607a`。故障路径若在最后一次睡眠内归还借用，旧循环看到空闲
后直接取消已发布槽。正常路径也可能在检查完成队列期间到期。两个路径现在
从关闭新提交前共用同一计时起点。在取消前及发布完成前复核单调时钟、
2 s 期限与等待次数。计时无效、回退、到期或等待预算用尽均保留失败。
未消费的缓冲保持隔离。同代重复 STOP 不开启第二个清理窗口。
不改协议报文，也不授权当前启动复用故障会话。

**主机 C 复现。** 使用真实媒体控制代码、SDK 与时钟夹具，Clang
ASan/UBSan。两个构建共 26 个定向检查，旧代码 18 个断言失败，
修改后全部通过。覆盖 1,999,999、2,000,000、2,000,001 µs，以及
迟归还、时钟失效和最后一次睡眠。控制回放 122 个既有二进制与 21 个
已解码 JSON 逐字节不变，另核对 18 个新增快照。Host 路径 85 项通过。
尚未构建本次 SDK 或部署。CDC1 历史配对验收仍失败，双向有效回调均为零。
本缺陷位于停止阶段，不能解释首个带载拒收或判定 MIC。

```bash
s=artifacts/ws63-audio/hi3372-stop-clock-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
bash "$s/replay.sh"
```

前后文件摘要、差异、初始失败和复现说明见同目录。清单 393 项，SHA-256
`ef5b18d557a2e1105aa358a0ea5637d7955610c0beaf1f56edf0a3bbfd976ffb`。

### 2026-12-17　方格只按已发布的 PCM 排空

在 `14fc0c430` 上，`receive_pcm` 确认内容后就把序号写入播放上界，
之后才检查槽容量。拒收一帧也可能延长 STOP。ICB 包装只在回调接受时
推进 PSN，应用却在首次尝试时永久拒绝同序号。保留 v2 的首次内容记录、
重复次数和首个 PSN。队满后同一帧同一 PSN 可按当前窗口重新准入。
不同 PSN 不得占用同一测试帧。已接收的重复 PSN 仍由 ICB 入口拦截。

复制继续在锁外。重新确认成员和播放游标后，才在同一临界区发布槽、
首次绝对期限和排空上界。保留 12 槽、60 ms 和 10 ms 步长。
首帧截止依旧采用到达读点，后续按原轴推进。没有新增队列或改变协议。

| 主机夹具 | 旧代码 | 新代码 |
|---|---|---|
| 0 入队、299 越窗 | 1 次消费、193 次补零，STOP 超时 | 1 次消费、0 补零，60 ms 排空 |
| 0 入队、11 入队 | 2 次消费、10 次补零 | 不变，确有中间缺口 |
| 12 越窗后重试，跨 PSN 回绕 | 12 次消费、1 次补零 | 13 次消费、0 补零，保留 3 次拒收和 1 次 ICB 重复 |
| 首帧复制后成员复核失败 | 取消 1、补零 1 | 取消 1、无播放轴、无补零 |
| 首次有效为 299 | 未单独比较 | 正常消费 1 次，不补前序 |

两个构建各运行 5 个场景。真实控制、ICB 入口、PCM 校验及消费代码，
模拟对端、时钟、句柄、额度与 SDK 首次提交拒绝。原始错误仍在。
这里的成功只指边界行为。不能将 `valid`、`balanced` 或夹具退出码
当作正式双向验收。CDC1 的方格 ICB 入口为零，故本问题未参与该次拒收。

前后对照 8 个用例中旧版失败 6 个，新版含首次即末帧共 10/10。
140 个既有二进制与 21 个 JSON 逐字节相同，Host 路径 85 项、方格工具
751 项通过。原 CDC1 业务仍为 FAIL，未新烧录或采集。清单 352 项，摘要
`573903f89e8a2b1ca1b6cec94e275d6e45dc8f86169be16ae9b1904aa1f4a1db`。

```bash
s=artifacts/ws63-audio/hi3372-sink-commit-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
bash "$s/replay.sh"
bash artifacts/ws63-audio/hi3372-start-commit-20261217/all.sh
```

### 2026-12-17　方格媒体控制方法的实际等待

`d5ff3cb6c` 的媒体 OPEN、STOP、RELEASE 只统计 10 ms 等待次数。
若 SDK 同步返回一条合法成功应答，已消耗的阻塞时间可完全漏计。保留等待
次数上限，另用本会话启动时固定换算的 systick 核对调用、醒来和已见响应的
时间。最后一次读钟在看到响应之后，锁外执行，随后重新检查响应、归属及连接。
时间倒退记为不可用，不能以失效的拒绝时刻批准另一次 START。
原 START 两次请求共用 2 s。远端 STOP 独立 2 s，OPEN 和 RELEASE 各
2.5 s，均严格早于上界。这些是本地控制预算，未规定两端共同停止瞬间。

* 迟 OPEN 不启动成员或媒体，仍可提交清理请求。
* 迟 STOP 保留收到的成功响应，`remote_stop` 为假。禁止按正常路径
  拆除仍受保护的关联，超时本身不能作为父链断开的凭据。
* 迟 RELEASE 保留独立的本机成员清退结果，不发布远端解除或会话清理成功。

**主机结果。** 原定 22 个场景中旧代码失败 16 个。初修后另加抢占与
时钟倒退，两种构建均复现。最终 26/26，含晚到重复响应不能覆盖原记录。
150 个既有二进制及 21 个 JSON 保持逐字节一致。Host 路径 85 项通过，
CDC1 历史配对判据退出 1。模拟时钟和对端，未增加实板或 E310 轮次。

```bash
s=artifacts/ws63-audio/hi3372-method-clock-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
bash "$s/replay.sh"
```

清单 480 项，SHA-256 `5168989d0d3dcb3e5c9fa3f0b58741b0a474837c75d80328e696fa59931c0245`。

### 2026-12-17　方格 STOP、播放和方法计时的 SDK 链接复核

源码 `e32a70f5d` 包含 `fa1674e1c` 和 `d5ff3cb6c`。从上一版
`hi3372-start-sdk-20261217/build.sh` 仅换输出目录，使用相同的
demo_bmic_rx、400 ms 先收和 CCM1 选项。SDK 的五个依赖摘要相同，
bmic `79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36`。
应用覆盖源码仅 peer_configure.c、peer_local_audio.c 有差异。
公共头的额外变更是提交次序注释，去注释后核对一致。

| 链接检查 | 结果 |
|---|---|
| AS 方法 | channel_method 的三个调用点经 0x7005aab8 到 sample_method_time |
| 本地 STOP | 0x7005a434 调用，5 个时限检查经 0x70060ad4 到 stop_time_left |
| PCM 入槽 | 0x70060e82 检查 12 槽，复制 320 B 的目标解析为 map 内 memcpy 0x246f4。0x70060eb8 再核对成员，0x70060ef4 有条件更新上界，0x70060efa 发布状态 2 |
| 保留项 | 初始 60000 µs，记录 960 B，原接收包装及 START 到提交的顺序检查通过 |

ELF `549e2950ccca8f5f63b780e35ba3657ff5693f7b1a1d6505cde61311865feca4`，
签名应用 `6585d3ce73ee160350a73197fd4f0b9c5c0f5b463a7843b005ab814f2d845f87`，
1,209,632 B。清单共 19 项，摘要
`1dede67ad308c3415b59c72ddc5f9695e23b3e666dedf1dcc36ae9e88fc8476c`。
此处只核对链接产物，未发起部署、实板通信或 SDR 采集。原 CDC1 结果继续
适用原实装，候选没有引入独立 MIC 服务。

```bash
s=artifacts/ws63-audio/hi3372-stop-sdk-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
bash "$s/linked.sh" | cmp - "$s/linked.asm"
python3 "$s/check.py" | cmp - "$s/verified.json"
# 如需重新构建，复制 build.sh 并改用新输出目录。
```

### 2026-12-17　方格数字消费按决策时刻判定

实板 CDC1 的两端正式回调为 0，以下为独立的主机重现。基准 6d9509812
的 `peer_local_audio.c:consume` 以外层读钟决定是否计入有效消费，末次读钟
只写入 `last_consume`。若抢占或 STOP 检查跨过下个周期，旧版可在偏差
10000 或 10001 µs 时仍报告 300 次消费且峰值为 0。不能据此判定硬件发生过。

沿用原外层读钟判断是否到点，复用原来对末次时间的采样，在复制和内容
校验之后、写入消费位图前作决策。时间回退或已到下一周期则补零。
偏差峰值饱和计数，回退时不编造迟到量。持有槽直到决定结束，播放轴仍
按每槽 10 ms 前进。没有新定时器、额外逐帧打印或线上报文变化。

主机采用真实方格 C 入口和 SDK、时钟夹具，普通与先收 400 ms 两种构建
各测四种末槽条件。保留更改前全部 8 份断言失败记录。新版本两种构建均有
300 次正式接收，退场后回到 2 个 credit。

| 第 299 槽（从 0 计） | 有效消费 | 补零 | 迟到 | v2 完整消费 |
| --- | ---: | ---: | ---: | --- |
| 偏差 9999 µs | 300 | 0 | 0 | 通过 |
| 偏差 10000、10001 µs | 299 | 1 | 1 | 失败 |
| 本地时钟回退 | 299 | 1 | 0 | 失败 |

v2 完整无重试时按首个有效回调、60 ms 预缓冲与 299 个间隔独立复算
末槽，要求末次偏差非负、不大于实测峰值且峰值小于一周期。v1 保留
历史口径。无跨端时延推论。方格 754 项工具测试、控制与 Host 路径检查通过。
CDC1 原业务重放仍退出 1。此步未烧录、未增加实板或 E310 窗口。

```bash
s=artifacts/ws63-audio/hi3372-sink-decision-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$s/code.sha256"
bash "$s/replay.sh"
bash "$s/suite.sh"
```

362 项清单摘要为 `5a23600c2d605b3537f1267111d807fc097fb58d7a1f3bf409237389115c41ab`。

### 2026-12-17　方格数字消费的 SDK 构建与最终链接

58e01b3f6 的 demo_bmic_rx 沿用前一份 STOP 构建命令和原厂 SDK。
两份 manifest 逐项复核，SDK、公开头及选项不变，覆盖层只有
`peer_local_audio.c` 变化。链接校验和产物相应更新。签名应用 1209776 B，
SHA-256 为 `11440c0dc49d52962ddf2cabc0a4d627330e58b1982bb048ef58f85adee19bde`。
ELF 为 `4f1103be8825f91ff6db73c7056fc2b49d8b1aaa1eda9d9c1f94a2e8b76fbf93`。

| 核对项 | 该 ELF 中的直接证据 |
| --- | --- |
| 同一消费函数 | 双向主循环 0x7005fc9c、0x7005fdb2 和 STOP 0x70060a54 都调用 0x7005ff98 |
| 内容与时间 | 复制 320 B，0x700600c0 调用斜坡校验，0x700600e8 经 0x7005ff94 跳入 0x70061ea8 读钟 |
| 决策边界 | 64 位偏差右移 4 位后与 625 比较，低于 10000 µs 且有效时才到 0x7006017e 的位图登记 |
| 过期 | 0x70060198 分支按 map 解算调用 memset 清 320 B，增加补零数，持有的槽随后才可释放 |

复核保留 12 槽、60000 µs 缓存、同一接收者和 5 处 STOP 期限检查。以上范围
为离线构建和链接，不含硬件运行。未部署，不追溯改变 CDC1 使用的固件和结论。

```bash
s=artifacts/ws63-audio/hi3372-sink-sdk-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$s/code.sha256" "$s/binaries.sha256"
bash "$s/linked.sh" | cmp - "$s/linked.asm"
python3 -B "$s/check.py" | cmp - "$s/verified.json"
# build.sh 是原始构建命令，复建需改为新的输出目录。
```

20 项清单摘要为 `a2b2c8ee986d59f7aecbbafce70f8df6562e4db3c5c0a7076b923070e7d0b0d9`。

### 2026-12-17　数字消费和 STOP 最后一次状态检查

**主机复现。** 基线 a4031929b。模拟 SDK、时钟、断链和路径状态，执行实际
本地 AS、A4 适配、消费、排空和故障检查。普通与 400 ms 先收构建分别在四处
注入成员 DOWN 或父连接授权关闭。原版 16 例均未满足预期，二进制快照在
`red/`，保留原始断言。下表为各个独立用例的计数，不合并为一段实板运行。

| 注入边界 | 旧行为 | 修正后 |
| --- | --- | --- |
| 第一次复制后、消费提交前 | 6 次有效回调，1 次消费，取消 5 帧，额外生成第 7 帧 | 6 次回调，0 次消费，取消 6 帧，不再生成 |
| 排空中复制最后一帧后 | 300 次回调，300 次消费 | 300 次回调，299 次消费，取消 1 帧 |
| 同成员排空成立后或服务返回后的最后读钟 | 300 次消费，仍报告正常 STOP，单独成员 DOWN 时甚至报告退休 | 保留 300 次消费，STOP 失败，不发布路径或成员退休 |

**实现。** `peer_local_audio.c` 在复制和斜坡核对后，用同一临界区复核父连接、
成员、关联和双向路径并登记数字消费。丢失时退出产生或排空循环，原槽留给
最后一次借用返回后的故障清理。输出区清零不增加补零帧。STOP 在提交给服务
和最终发布两处复核。只允许用原代次、操作号、掩码和 STOP 操作码结束本任务
已领取的请求，记取消，保留关联。若本地操作已结束后才失去成员，保留已结束
的操作结果，禁止对外发布 STOP 成功。成员 DOWN 不能单独证明父连接已退出。

**反例及重放。** 另 6 例覆盖操作号变化、槽中出现 RELEASE 和 2 s 到点。
保留在途操作，到点仍持有的尾槽不得回收，迟来的空闲不能清除隔离。
ASan/UBSan 两种构建 22 例通过。控制和 Host 路径脚本分别有 133、85 行 PASS。
CDC1 原判据重放 paired=1、retirements=0、flow=0（进程退出码）。本项不涉及
射频，不能解释原来无有效回调的 0x8010。实机断链边界、独立 MIC 与互通仍待验。

```bash
r=artifacts/ws63-audio/hi3372-sink-loss-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/code.sha256"
bash "$r/replay.sh"
```

清单 385 项，摘要 `d4e47c5ff25292aea96a0be8ca6d73a7f3d7a081e76cb865821789341113706c`。

### 2026-12-17　断链消费保护的 SDK 链接复核

4deeba262，demo_bmic_rx，400 ms 先收，原配置签名构建通过。与 58e01b3f6
相比，SDK 输入和选项相同，覆盖层只改变 `peer_local_audio.c`。
签名应用 1210224 B，SHA-256
`81a6cc5064f1dcdee71a3757f95386389879641e587c65b63f51272a44cca0b8`。
ELF 为 `ef72908434b4ddd139a17a4c8f719f3af441ad98cea038bd582b3dce7946f11d`。

* 双向主循环 0x7005fcac、0x7005fdca 和 STOP 0x70060afe 调用同一 0x7005ffc4。
  复制 320 B 后，斜坡检查、时钟读取、加锁、成员复核和位图登记分别位于
  0x700600e0、0x700600f6、0x70060122、0x70060154、0x700601f6。
  复核失败转到 0x7006017c，先解锁再清空本地输出，返回丢失状态。
* 0x70060bcc 和 0x70060c0c 分别以 -9 和 0 进入 0x70060d0a，检查代次、
  操作号、STOP 操作码和掩码。0x70060c38 复核失败跳过 0x70060c3e 的
  成功写入。新增故障分支仍使用原 STOP 时钟。仅验证生成指令，未上板。

```bash
s=artifacts/ws63-audio/hi3372-sink-loss-sdk-20261217
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$s/code.sha256" "$s/binaries.sha256"
bash "$s/linked.sh" | cmp - "$s/linked.asm"
python3 -B "$s/check.py" | cmp - "$s/verified.json"
```

原始构建命令见 `build.sh`，重建时换用全新输出目录。20 项清单摘要为
`950ee3158a9ba67075eed2fd8eda08c1bb8512f9b185c12ef75820e19c9afebd`。

### 2026-12-17　CDC1 同包索引的状态复核

**工具缺口。** 在 b47dc9083 上独立调用 `ccm_evidence.packet_row`，
同一条合成记录原始 RXPD 状态 0x80d0，误填签名 0x8008 仍会输出。
正常命令行上游已有 `bind_rx` 和归档校验，未发现该矛盾存在于实测数据。
现在构造每条 G 方向条件记录时，重新核对本地 16 位原值、签名和独立的事件
分类。0x80d0、0x8090、0x8010 与 0xbb3f 按位与后同为 0x8010，保留各自
原值。反向候选不能携带这一接收结果。

**复核范围。** 8 个反例在旧助手函数上复现。使用系统 Python 和 SciPy
复跑，48 项通过，保留首次虚拟环境缺 SciPy 的导入失败。原索引、独立复算、
整窗方向组合均逐字节一致。原一次采集的 34 个 CRC 合格观察对应 28 个位置。
其中 15 个 G 条件位置、3 个方向仍可两解的位置合计 18 个 G 方向候选，
条件签名均为 0x8010。唯一 TXPD → 空口 → RXPD 仍为 0，发送 MIC 和接收
MIC 无独立回执，拒因未证。原 paired 退出码 1，退场和流量分账退出码 0。
没有新增设备轮次。

```bash
r=artifacts/ws63-audio/hi3372-ccm-signature-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

11 项清单摘要 `27ea74194628610fc5b51cd16f7cddb919f43eb50842b185540a372be97599ca`。

### 2026-12-17　首次成员 ICB 和正式交付计数

**本机入口。** `sdu/pcm_sdu.c:offer_member` 在停止、调用上下文和 START 门槛前
保存首次匹配头。因此不能仅看见该记录就报成功。到达解析的输入依次检查
8 B 头、时间戳、分片、DLI 长度、状态和 SDU 长度。状态 0 下，重复、陈旧、
忙、借用未返回、上层接受和拒绝各占一笔。剩余的状态 0 计数必须对应读取
状态后才判定的长度错误。两类长度错误不能互抵。

**主机测试。** 基线 39d483666 的 v2 统计可能容许首笔只有 2 B、300 笔
却全部交付。先复现 16 项矛盾，再逐一检查首次处置和后续有界快照。未落定
的上层提交允许在后续快照结算。若早到、首笔可能不在任务上下文、只有停止
或无可用读点，保留证据不足。旧 v1 口径不变。相容性不能证明首笔已交付。

对普通和 400 ms 先收的 10 个真实 C 夹具，在流程返回后读取原有首笔结构。
原边界、关联和消费快照逐字节相同。正常组各 300 次回调，首笔 A4 的 DLI
缓冲 328 B，PCM 320 B。仅在离线副本把首笔换成 2 B，8 例首个非空读点
拒绝，2 例 START 前匹配未进入解析，仍为 0 回调。主机 SDK、时钟和对端
为模拟。媒体工具 82 项和方格完整工具 759 项通过，原 CDC1 paired 仍退出
1，退场与流量分账仍为 0。未烧录、采集或改变 MIC 判据。

```bash
r=artifacts/ws63-audio/hi3372-offer-witness-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
bash "$r/suite.sh"
```

30 项摘要 `bbf908e251704167b9fa200a82a691588aafdd240d119df6583b37dbacd7b5ad`。

### 2026-12-17　CDC1 首笔成员回执与首次非零队头

**本轮直接观测。** 在 39cef0bcc 对应的原一次采集中，方格成员 0x00a2、
组 8、槽 0。原始 media-completions.bin 共 160 B，SHA-256
4ebfdf13e08214eb9f13c77dc3c73cfec09d091096dc64712299dd60dc7cfcb6。
首个成员回执为 09 00 03 00 a2 00 01，pending 从 2 到 1，credit 从
14 到 15。最后一笔分别为 1 到 0、15 到 16。第 136 个边界仍为连接
状态 6，第 137 个才是 DOWN。70 个事件中 2 个属其他句柄，68 个本成员
回执都归还 1。SDK 接受 69，68 笔经 A4 返回，末笔 PSN 68 在断链后未到
A4。原 balanced=false 继续保留。

**指令与条件推断。** 已核对原 ELF 29dc0802533489ac72cd5429298c9a6703a7d37c482a992ba2f9a7868fa90eb2
的 0x70121a94 调用、0x70121a98 扣减和 0x70121aa6 写 pending。若每次
A4 返回均执行一次入账、68 次回执逐个减 1、期间无其他写入或重置，末值
0 可反推初值 0，首次回执处理时已有两次入账。未直接记录初始成员待处理数。
软件处理时刻不能代替射频完成时刻。

**独立的源时限。** 实装清单中的 peer_local_audio.c 与 39cef0bcc 一致。
该版以本机绝对源基准 7061515 µs 计算帧序。第 5 个编号读点结束于
7068310 µs，受理 1、队头 0。第 6 个编号读点在 7079060～7079298 µs，
受理 2、队头 6694。后者比 PSN 2 最早可生成时刻早 2217 µs。若此非零
队头的确来自本代音源，候选至多 PSN 0、1。回执和读点之间没有同一时间
标记。两条约束不能合成唯一发送证据，不排除沿用旧队头值的路径。

**复核。** 工具 --g-first-returns 增加同一实装的条件报告，49 项通过。
保留 --g-publication 输出和原 FAIL。未新增实板或 IQ。实际选择 TXPD、
唯一同包、发送与接收独立 MIC、0x8010 专属拒因仍无证据。

```bash
r=artifacts/ws63-audio/hi3372-ccm-completion-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/check.sh"
jq .g_first_returns "$r/stage.json"
```

17 项清单摘要 d6874eaefc1d05a09e942b6368ba97bd96ef0f0228e927607494e9041fc892f1。

### 2026-12-17　方格首两笔 A4 与成员回执的独立顺序记录

**缺口。** 19319a70f 的旧样本不能直接给出首次 HCI 的组 pending，也没有首个
本成员回执和前两笔 A4 的共同顺序。dispatch.first_pending 只适用于未进入
A4 的首个缺口。沿用 TX_DISPATCH 的一次性成员生命周期及唯一回调所有者，
将第一次 HCI 分派已读出的行、前两次 A4 的进入和返回、首次本成员事件 9
到达时的计数保存在同一锁保护下。首个成员事件入口计入顺序，其他句柄不计。
76 B 定长，不引入计时调用、打印、密钥读取或额外任务。详细布局见工具 README。

**主机对照。** 真实 C 包装器和模拟原厂调用、组行、回执。三例首笔 pending
均设为 0，事件处理时设为 2。旧 216+240+160 B 都为同一摘要
a025562f1f529449f73e2dd8432ff1b52f94d350ce284ff95832555c791ae9bf。
事件在第二笔 A4 进入前、调用中、返回后，实测进入／返回为 1/1、2/1、
2/2。前两例主动制造了与“唯一写入者且返回后才入账”相矛盾的样本，
不代表 SDK 可产生这个调度。第三例只满足必要条件。均无逐 PSN 回执。

**验证。** 首次手工运行在受限环境遇到 LeakSanitizer 不支持，保留日志。
按项目已有设置运行 ASan/UBSan，Host 路径 86 项、控制路径 133 项，
方格 Python 工具 763 项通过。尚无实装读数，历史 CDC1 记录和 MIC
判断保持不变。脚本在全新目录写主机夹具，均不访问设备。

```bash
r=artifacts/ws63-audio/hi3372-a4-first-order-20261217
p=tools/ws63_audio/hi3372_peer
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
out=$(mktemp -d)
bash "$p/check_host_paths.sh" "$out/paths"
bash "$p/check_peer_control.sh" "$out/control"
bash "$r/suite.sh"
```

362 项清单摘要 6dd1c87a4593e0f415a45ea475bb3ae48e3d3c76edf8d3ec83c4fed17a17b659。

### 2026-12-17　A4O1 的实际 SDK 链接

c5653ac99，demo_bmic_rx，使用与 4deeba262 相同的 400 ms 先收、TX_DISPATCH、
原厂计账和 CCM_SELECTOR 选项。SDK 输入摘要逐项相同，覆盖层变更仅
build.py 与 peer_iso_group.c。原 bmic 摘要仍为 79ff4ed4…8bad36。
签名应用 1210448 B，SHA-256
d878d08f61c4eb7c3fd91040d22307d3090bb1498ae9ecc0c5680f6053b4b10e。
ELF 67ca56cfd24dce17c2f00a109cf0dee1307a79d4363f441aa8415f87de2a9f97。

* 记录为 BSS 0x60006ee8 的 76 B。原有收据长度不变，实际位置须按本次 ELF
  重新核定。旧设备观测白名单不适用于本候选。
* dispatch_enter 的 0x7005ca9c～0x7005cab6 保存首笔行。发送包装器在
  0x7005bbd2 限制前两次，0x7005bbe2、0x7005bbea 保存 PSN 和进入顺序。
  单一 hci_data_send 调用点在 0x7005ba4a，0x7005bac6 保存返回顺序。
  事件包装器的 0x7005bf62、0x7005bf66、0x7005bf70 保存两计数和事件顺序。
* 原厂 Host 的 A4、扣额度和组计入点为 0x7012205c、0x70122060、
  0x7012206e。规范化后的分支及指令摘要仍为
  c493ded98c558a986dfdfdcbdb9c7f8b5a54660accd603c9f70804c03458aa43。
  这是最终链接复核。未烧录，实板与空口新增轮次均为零。未改变收发 MIC 结论。

构建命令见 build.sh，重建时另选空输出目录。以下只重放已封存结果。

```bash
r=artifacts/ws63-audio/hi3372-a4-first-sdk-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/code.sha256" -c "$r/binaries.sha256"
bash "$r/linked.sh" | cmp - "$r/linked.asm"
python3 -B "$r/check.py" | cmp - "$r/verified.json"
```

20 项清单摘要 bece8e92bfe2af1d8a7d66bcb7659b0c9c99a68f88c1a9553bbf89864762aa51。

### 2026-12-17　分开核对 309 的发送和接收算法选择

**已有板端记录。** 从 15154f1aa 接续，离线重算 39cef0bcc 已结束的单次
CDC1。原窗口 `artifacts/ws63-audio/hi3372-ccm-dual-window-20261216/`。
读回、原始 UART、方格快照与同组证据仍按原版工具绑定。成员 0x00a2，
组 8、标签 0、槽 0，T 的父代、子代、父句柄、子句柄依次为 1、1、0、1。
重放的 10 项身份和观测字段与原 combined.json 相同。

| 本端边界 | 事件 | 直接读到的算法选择 |
|---|---:|---|
| G 的流入口和先收 | 11、31 | 父、子均 SM4 |
| G 受理第 1、32 个与空闲回看 | 51、82 和 52、53、83 | 5 处父、子均 SM4。缺 idle_one_early。受理不代表发射 |
| T 安装 | 无事件，65535 为占位值 | 父、子均 SM4 |
| T 首笔及第 32 笔装载 | 15、46 | 父、子均 SM4 |
| T 首个非空 RX | 52 | 父、子均 SM4，RXPD 12164 被拒 |
| T 第 32 个非空 RX | 87 | RXPD 12452，长 324，原值 0x80d0，子链 SM4，缺同点父链读数 |

T 旧四槽只在任一方向先达 32 时保留父子双读。事件 46 早于首次非空
RX。到 T 事件 83 已有第 69 个 TX 和第 28 个非空 RX，到 87 为第 73
个 TX 和第 32 个非空 RX。按各自的本地顺序计数，不能用相同事件号把两端
配成同一物理包。旧版完整掩码 15 不能证明收发均达到 32 时父子仍一致。
单独的子链逐描述符观测仍是 98 个 TX、57 个非空 RX，均读到 SM4。
不推断运行中发生过配置覆盖或方向错误。

**修正观测。** 仅在受保护的 309 AC1 诊断构建分配第五个 56 B 固定槽。
安装、TX1、RX1、TX32、RX32 分开保存。每个方向计满后停止新增控制
双读，异常仍占用该槽。保留既有所有者检查、退休后任务输出和 PD 轨迹。
未更改无线、计数器、加密、MIC、准入和应用路径。版本 2 必须按清单
显式选择。五槽全零、混版、方向或事件不符均不能通过。原版观察工具和
硬件准入名单未改。缺少的原始读点不能事后补填。

**验证。** C 主机 ASan/UBSan 默认池 1878/1878，1440 池 1880/1880，
各含六项模拟 EM。方格 Python 768 项通过。另从应用提取相同的退休打印
片段，使用 printf 替代板端输出，由模拟 EM 驱动实际 C 记录器，再按版本
2 解码。两种池各三种输入，能区分父选择变化、只有 31 个非空 RX 和第
32 个 RX 无所有权。未实装。原 CDC1 的 51 个 0x8010、6 个 0x8008、
双向零回调和退场失败均保留。新记录不能给出实际密文完整性、方向、逐包
引擎输入或独立 MIC 验算。

```bash
r=artifacts/ws63-audio/hi3372-ccm-stages-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

33 项清单摘要 e75eb9019b75812cb447de4adb083b0cb5f4ac0cf2e2d6af420a85dbf3720bf8。

### 2026-12-17　309 分方向算法选择记录的实际 SDK 链接

**仅构建。** ae7134fed，T 侧诊断构建，沿用 71b048b86 的 CDC1 构建选项。
继续使用受保护 AC1、正常逐链初始化。未启用父链输入替代。无新增实装、
回读或采集。版本 1 的旧应用已与此前整区读回逐字节核对。

| 版本 2 产物 | SHA-256 |
|---|---|
| ELF | ab56748efc027f9adcd739f9503cfd9f30e08210caf472182b8b87cfcdd58135 |
| 签名应用 1662464 B | 25dc6e42ae64286481e8bd114bd595e4980e9de276f37111535ea1d9f2bc841c |
| FWPKG | d596eb5a1645359a332da91b03a5501c20bc29e736198b0ce2b3c1b999ae37e5 |

**静态证据。** 新旧各九个相关函数的指令均在对应签名应用中唯一匹配。
在新 ELF，安装 0x29231a、原生 TX 0x2902f4 与 RX 0x2809e2 指向同一套
记录器。0x291b68 饱和判断，0x291b7c～0x291b84 按方向选 3 或 4 号槽。
仍需通过原所有权检查。0x252fea 查询退休，0x253006～0x25302e 只读
记录对象偏移 [16,296) 的五个槽。两个 PD 轨迹的入口分别为 0x253040、
0x253050。记录对象由 13448 增至 13504 B。活动观测不打印，打印发生在
任务上下文。没有估算新增读点的实板时间开销。

**对照范围。** 相对 15154f1aa 本次提交只改观测、工具与测试说明。
相对原 CDC1 实装，归档的 source/ 下共有 80 个条目变化，其中测试 33 个，
另有之前已合入的原生无线准入评审版本 1。不能归因于一个变量。未修改
CDC1 设备准入清单，不把新固件哈希用于旧窗口。未增加在役单包核验服务。

**复现。** 两份归档在 artifacts/ws63-audio。构建命令见 build.sh，
重建须另选目录。以下离线核对归档、原应用读回、FWPKG 布局和指令。

```bash
r=artifacts/ws63-audio/hi3372-ccm-stages-sdk-20261217
b=artifacts/ws63-audio/build-fangge-media-309-ccm-stages-20261217
for d in "$r" "$b"; do (cd "$d" && sha256sum --quiet -c SHA256SUMS); done
bash "$r/replay.sh"
```

工程复核 14 项清单摘要 13548cbcfa4194c36c34b1e09b11cf57708e2ddf9510e32075c05602fb451b8b。
SDK 1426 项清单摘要 ccf58cb211b3f9e19d85f2b565fe3ac9b225a0c3509d258e4143593bac31b8b0。

### 2026-12-17　CDC1 的 309 原始寄存器与安装摘要

**实板存档。** 复用 39cef0bcc 实装的唯一一次加密通信，未改变配置或重跑。
hi3372-ccm-dual-window-20261216/observe/23121309.uart.bin 的第 211 至 214 行
属于父代 1、子代 1、句柄 1。以下均为十进制非敏感控制字段。

|记录|实读|适用范围|
|---|---|---|
|PHY_OBSERVE|sed92/126/154/168 为 257、0、256、0，239 次检查，0 次 mismatch|2 MHz GFSK 观察点。sed126 只限位宽|
|RADIO_BUDGET|env_group/event/first 为 80/26/13，env104/108 为 30/30，sed100/156/98/62/91 为 26、13、4353、1、0|保留值满足时隙和掩码，sed91 只限位宽|
|QUERY_VENDOR_CRC|同组首次调用前后和末次为 00b3ef，241 次检查，差异 0|父链 CRC 初值策略的配置记录，检查次数含额外的首事件读点|

**离线反例。** 基于 52723fbd0 的旧工具，保留格式、带宽和所有摘要，
仅在内存替换、缺失或重复 sed168、154、126、98、62、91 任一项，
18 项都仍报告安装已确认。媒体入口现要求原始两行完整唯一，并复用双
WS63 的掩码核对，全部 18 项拒绝。原始记录的安装结论不变。没有新增
受支持的空口模式，不能据此改变业务判定。旧空 ISO 短记录仍按原范围。

**边界。** 原始时隙观测只保留末次值。TX_PD 对事件 15～18 的记录与
第一笔非空 RX 拒收事件 52 不能拼成同包。239 次 PHY 一致并不证明
239 次时隙都一致，更不提供选中 PD、实际引擎输入、独立 MIC 或拒因。
两个方向正式交付仍为 0。业务及故障清退均维持 FAIL。

**复核。** Python 定向 127 项、方格整组 768 项通过。原始整窗索引逐字节
复现。新证据目录清单 8 项，SHA-256
708f3a8991a04861d1d3351677b1a60111066857b5f89ae937f4a609f460a2d2。
pre.json、after.json 分别为修订前后的同输入对照。

```bash
r=artifacts/ws63-audio/hi3372-ccm-raw-sed-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

### 2026-12-17　区分 RADIO_BUDGET 的父代次与子链 epoch

**静态核对。** 实装 CDC1 对应 309 的 source/ 中，ws63_native_channel.c:25
分别保存父 reference.generation 和子链 epoch。ws63_native_iob_start.c:102
将父代次送入配置，audio_service_session.c:1121、1143 以此代次和 IOB 句柄
读取和报告 PHY。audio_channel_map_report.c:223～225 另报父、子及安装号。
因此 TX 退休关联中的 RADIO_BUDGET.generation 应与父代次比对。独立保留
NATIVE_EVENT_FENCE.child、START、TX epoch 与安装号、流代次、标签检查。

**主机反例。** 保留 MEMBER_CLOCK 的父代次 1，在内存把子链 epoch 和相关
记录一致改为 7。基于 c244cbaba 的旧工具误拒此情形。修正后可识别，若
时隙记录也改为 7 或沿用旧事件子代则拒绝。原实板两项都为 1，无法检出
这类错误，反例不是实测重启。21 项离线测试通过，原 CDC1 三份核验输出
逐字节一致，业务仍退出 1。未改变任何板端行为，未获得单包 MIC 结论。

```bash
r=artifacts/ws63-audio/hi3372-parent-generation-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

5 项清单摘要为 3645daf9aea8943278d5718c4d7302010ac04e00cd03729861d7f1a160413893。

### 2026-12-17　受保护的 309 T 侧时隙覆盖

**缺口和修改。** d436b9e17 核对的是最后一行配置。为区分该值与带载期
观测，本次仅在启用 VENDOR_CCM_SELECTOR 的 GFSK 2 MHz 诊断目标增加
SLOT_SPAN。父代次与子 epoch 按 51b938590 分开。仍需事先核验 OPEN、
安装号、原始 UART、原生事件账本和成员所有者。未新增固件实装白名单。

| 边界 | 读取与判据 | 未证明的范围 |
|---|---|---|
| 同一安装 | 用原有 phy_observed 两个槽，随建链清零。以 map_installation、原生组计数及已完成父图检查的调用为准 | 不把多个不同时间的正常读数拼成一条连续轨迹 |
| START 前 | 用进入回调时 observe_phy 已读的快照。通过原有 group_begin 才计入 | 没有在发射瞬间重新读寄存器 |
| START 后 | 原生程序返回后在同一所有者、相同安装内读回已有快照，检查调用、计数和差异 | 不能据此宣称真实选中描述符、发射、收到或认证成功 |
| 退场 | 仅在任务中、原生已退休且无持有时输出一次。时隙差异不进入控制决策 | 故障回收和正常 RELEASE 仍须分账 |

每个样本按与实际配置不一致的第一个字段计一次。保留最早异常的字段、
读值、事件和前后位置。SED+91 仅保留首末，若末次回读和最后一对属于同一
快照，两者应相等。子链安装和准入各一次读回，故第 n 个调用后至少
2+2n 次。短窗核对只接受从零开始、无回绕且所有事件正常退休。分方向严格
要求记录事件号递增。没有 PD 记录的组可能为空组。记录覆盖和全部非空包
覆盖分开，后者还需 TX 装载账和 RX 轨迹。主机函数和字段见工具 README。

**主机验证。** 默认池 1878、1440 池 1880 项 ASan/UBSan 测试通过。
原有安装模型覆盖句柄复用、两种首差异、后续恢复及被拒调用。Python
整组 775 项通过后，补上两次安装读点下限的 90、91、92 边界，
最终定向 47 项通过。实际打印片段在两种模拟布局下仅为静止的两个输入
生成记录，均可由解析器区分，模拟的记录对象增加 44 B/槽。未测 IRQ
耗时。原 CDC1 三份结果逐字节不变，业务退出 1，双向正式回调为 0。
不是 CDC1 的增补实测，也未新增 E310 窗口。

```bash
r=artifacts/ws63-audio/hi3372-slot-span-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
# 复建主机测试时给出独立的工作和输出目录
scratch=$(mktemp -d)
bash "$r/host.sh" "$scratch/build" "$scratch"
```

清单 23 项，摘要 6e53a3ed3da15c84e63ef621297815bba683c977bac84b96a520ed89d149625c。

### 2026-12-17　309 时隙观测的 SDK、链接与签名应用

**构建已核对，未上板。** 196988278256a30b7f4d2e0591e5589fb7a248a0，
与原 CDC1 同一组构建选项，保留正常鉴权、AC1、分链 IV、保护与 MIC。
相对 ae7134fed 的选择器 v2 候选，归档中 9 份源码有差异，包含 b3c873e79
的公共播放游标修改。未将本镜像列为单变量实板对照。旧 CDC1 的实装回读
仅对应 71b048b86。未替换准入镜像，未重跑、未补采。

* 新归档的 1425 个清单文件逐项验证。FWPKG 的头校验、偏移、两段内容、
  填充与本次 loaderboot、1663360 B 签名应用一致。原版和候选各 9 和 14
  个有界函数的 ELF 指令在对应签名应用内逐字节唯一命中。未做独立签名认证。
* 309 事件包装依次在 0x2843d8 取快照、0x2847d6 记录、0x2849b4 调原厂、
  0x284a02 取第二份快照、0x284b12 记录。原厂目标 0x34aebc 符号长度 0，
  只按 map 的 libbgtp.a(evt_task_gle_iob.c.obj) 输入段 102 B 核对实际字节。
  任务 phy_report_once 在 0x26d6f2 调 ws63_native_iob_phy_read。
* 与 v2 相比，phy_observed 192→280 B。编译器静态自身栈帧中，事件包装
  仍为 224 B，新 slot_sample 为 16 B，任务 phy_report_once 256→304 B。
  不含调用者、中断、嵌套与运行时峰值。尚未量出采样对时序的影响。
* 观测只覆盖调用前后，不能确认硬件最后选用哪个 PD，也不能补回旧包的
  实际 39 位载荷计数、独立 MIC 校验或专属拒因。原始失败保留。

| 文件 | SHA-256 |
|---|---|
| ws63-audio.elf | 0a7b2d54bf1dc1435272cda688d6bed4c8af94be0b857edbe14aac3c40c942be |
| ws63-audio-sign.bin | 41e33cb48a7534e988f337fd5e02306e58ea0c9556dd03ac50ba5452dfa08e13 |
| ws63-audio-app.fwpkg | 6f1113eae13aa5ca602f722b9cea0c0a205e8daa078abb6ed89e25ba992d32cd |

原始构建命令在第一份归档的 build.sh。复建使用新输出名。离线重放只读。

```bash
r=artifacts/ws63-audio/hi3372-slot-sdk-20261217
b=artifacts/ws63-audio/build-fangge-media-309-slot-20261217
for dir in "$r" "$b"; do (cd "$dir" && sha256sum --quiet -c SHA256SUMS); done
bash "$r/replay.sh"
```

第一份清单 13 项，摘要 8c9887004bd3317a3fba588ebd96cce6372e44a11e09ceb3686c9a367e911a2b。
第二份清单 1426 项，摘要 2719a8739e1b620eb1e794cb17544ee2e542c91f44e0be0028e279ddde22f627。

### 2026-12-17　CDC1 原生拒收期间的收发 MIC 使能和发送侧检查

**问题。** 309 出现非空拒收后，能否从本地发送程序观察到持续不允许
装载的状态？以 61d9fee0d 为核对起点。只用部署 39cef0bcc 的原窗口。
下列事件号均限 309 同一父代次 1、子代次 1、ACB 0、IOB 1。

**直接静态证据。** 309 的原应用 71b048b86，ELF b14e0444…，整区回读
c21ecab3…，ROM 22d92fbb…。六段函数指令在应用区读回中均唯一匹配，
相对偏移等于链接地址减 0x230000。初始表 0x1802b8 对应回读偏移
0x19f8，另与 ELF 逐字节对照。

|平台|发送 / 接收查询|SM4 两个目标|AES 两个目标|使能检查|
|---|---|---|---|---|
|309|0x139012 / 0x139034|0x138724 / 0x13873e|0x138636 / 0x138650|步长 196，SED+4 半字 bit11 / bit10|
|方格|0x97222 / 0x97250|0x97058 / 0x97070|0x96fa8 / 0x96fc0|步长 228，SED+5 字节 bit3 / bit2|

方格单独沿用 79ff4ed4… bmic 表 0x8a60、配套符号和
hi3372-ctrl-words-20261213 的原厂读数。309 两处分派分别查询表中
偏移 `+16/+40` 和 `+20/+44`，首个结果为零才继续第二项。两行的查询位相同。
这两个使能检查无法识别算法。AC1 与 SM4 的比对仍用各自 SED+14
掩码 0x3c00。以上表按静态镜像和已核对的实装记录解释，不证明引擎
在每一个无线包上使用了哪个输入。

**本机代码路径。** 309 发送装载 0x28fe7c 前有 0x28fc18 的
security_ok。0x28eb58、0x28eb5e 分别检查 IOB 环境 +264、+265。
非零即失败。继续需要发送 MIC 查询返回 1、ws63_native_iob_secure
返回 0。核对入口、循环回边、检查失败出口和装载后 0x28ffca 的
观察调用，已检查函数内的跳转，按正常调用返回解释。原厂另一接收
入口 0x34a060 也检查 +265。此次实际 IOB 拒收指令使用共同状态掩码，
没有证明 bit4 会置 +265，或该次拒收经过另一接收入口。

**原实板与推导。** 309 UART 第 280～334 行。selector_packet 在
0x2911ce～0x2911e2 以 0x0f00 检查子链，异常会在诊断字 10 置
值 4。98 次 TX 装载和 57 次非空 RXPD 记录均未置此标志，均观测到
SM4。双端父子链各自的有效成对读点也满足保护检查。方格 7/8 点，
缺 4 号点，309 为 4/4。每次均为局部采样。

|309 RXPD 签名|次数|同组有 T 本地装载|紧邻下一组有 T 本地装载|
|---|---:|---:|---:|
|0x8010|51|48|47|
|0x8008|6|6|6|

发送记录覆盖组 15～112，装载、归还与收取均为 98，安全拒绝计数 0，
最终原生空槽 2。按必经分支推断，两个环境字节在这些装载的检查点均为
零。第 52 组拒收时，同号组和下一组有反方向本地票 38 和 39。表中
两列重叠，没有交叉时钟或同组指令先后的保证。113、115、116 三次
0x8010 已无同组装载覆盖。不能从这些读点排除瞬时变化、恢复或更晚故障。

**判断边界。** 可排除“整个上述装载区间持续禁止 T 发送装载”的解释。
未取得拒收瞬间的 +265、实际发射选择、同一包的双方 39 位计数和独立
验算回执。发送端 MIC 正确性、接收端预期以及 0x8010 是否专指完整性
失败均未知。没有导出密钥、修改计数器或改变运行状态。原有双向零
正式回调和正常清退失败仍保留。

**离线复核。** 证据包 `artifacts/ws63-audio/hi3372-ccm-member-guard-20261217/`
含 19 个文件，`SHA256SUMS` 的 SHA-256 为
`c14a3ef58b6d6381ca8439b974fa438c6054b047f215c26e20c20ccd275eab8e`。
从仓库根目录运行以下命令。`review.json` 保留每次拒收对应的本地票号，
`independent.json` 从原始串口记录独立复算上表。旧命令输出和四份 SDK
的原核查结果均逐字节一致。相关 10 项及方格工具全套 779 项测试通过。
本次没有新构建、烧录、实板运行或 IQ 采样。

```sh
d=artifacts/ws63-audio/hi3372-ccm-member-guard-20261217
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
bash "$d/replay.sh"
```

### 2026-12-17　PSA 与 mbed TLS 的单包验算入口复核

**结论。** 复核了通用 SYMC 驱动之外的两个候选接口。现有两份实装
应用都没有查到对应的独立验算入口。即便将方格 SDK 内置的 mbed TLS
实现重新链接，所查类型映射也不能按 SM4 进入 CCM。结论限下述实现，
两端原厂 IOB 专用引擎的实际执行仍需单独取证。CDC1 保留原 FAIL。

**方格 SDK 源码与主机。** `../hi3372/headset/include/middleware/utils/psa/psa_crypto.h`
第 271、590、2030 行分别定义 SM4 类型、CCM 以及按密钥标识符调用且需要
输出缓冲的通用解密接口。未找到从 IOB 成员到该标识符的对接。另查同目录
SDK 的 `open_source/mbedtls/mbedtls_v3.6.5/library`。在内置实现中，
`psa_crypto_aead.c:39` 先做类型映射，失败直接返回。成功才会进入后面的
模式判断和 CCM 设置。`psa_crypto_cipher.c:207` 开始的选择中没有 SM4。

用 GCC 16.2.1 与 Clang 22.1.8 分别执行 SDK 的
`mbedtls_cipher_values_from_psa`。单独编译中间件头取得公开编号，
另一个编译单元只用 mbed TLS 自身配置。两次结果一致。

|128 位类型，CCM 4 B 标签|主机返回|能证明的内容|
|---|---|---|
|AES 0x2400|0|对照能选中 AES、CCM，类型和模式均已检查|
|SM4 0x2405|−134|该版本内置映射返回 PSA_ERROR_NOT_SUPPORTED|

没有传入任何密钥、在役句柄或数据包。这个测试不调用加解密，不假设两个
API 本来相连，也没有把主机返回值当成方格的控制器状态。

**同轮实际应用。** 以 56f8c2727 为复核起点，沿用 39cef0bcc 的部署身份。
SDK llvm-nm 和 GNU readelf 分别核对 G 与 T 的已定义名称，排除文件和段。
两个 ELF 均未找到 `psa_*` 及 mbed TLS 的 SM4、CCM、AEAD 或 cipher_auth
命名入口。方格的对照是 `uapi_drv_cipher_symc_crypt`，309 的对照是
`mbedtls_aes_init`。309 的链接表 22497～22498、22519～22520 行明确
将 `mbedtls_ccm_setkey` 和 `mbedtls_ccm_auth_decrypt` 的代码置于丢弃段。
309 SDK 的 `ccm_harden.c:122,175,181` 指定 AES 和 AES 槽。仅有
`include/mbedtls/sm4.h` 中的声明不能证明具备 SM4-CCM 服务。没有由
命名检查推断未公开的实现或 LTO 内联代码。

**离线重放。** 证据目录内的 `filter.log` 是排除 FILE 和 SECTION 之后的
GNU readelf 统计，与 llvm-nm 对照得到 14049、20541 个不同的已定义名称。
`sections.log` 为排除这两类之前的初始记录。两项定向测试在 781 项通过的
方格主机测试内。与先前两端通用 SYMC 报告逐字节相同。原窗口及验收清单
通过哈希检查。原 `paired` 仍退出 1，`retirements` 和 `flow` 退出 0。
没有构建新固件、实装、访问设备或补采。20 项清单的 SHA-256 为
`24e36d4bbddcebaa0b3d5a30b5de39bc76bbfa52f3d030081ae3b5d633666fe3`。

```sh
r=artifacts/ws63-audio/hi3372-ccm-psa-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
bash artifacts/ws63-audio/hi3372-ccm-dual-result-20261216/evaluate.sh check
```

### 2026-12-17　路径移除失败时关闭方格反向方法

**源码与主机复现。** 在 6386fded4 的 `hi3372_peer_run_open` 中，最后一个
媒体消费者退出后，路径移除失败会直接返回，跳过 `hi3372_control_media_cancel`。
连接仍有效时，0605 请求仍可入槽，此时已没有取请求的任务。CM 断开最终
可以撤销该槽，不能据此保证断开前的接入行为。这个分支在 CDC1 的 STOP
失败返回之后，解释不了当时的零回调。

将同一代次、同一连接的单次取消移至等待移除之前。保留原 STOP 失败的
独立出口。取消应答被 SDK 拒绝时保留失败，不重发同一个请求。移除失败时
仍保留活动所有者和原生成员，不报 RELEASE 或安全退休，不允许再次进入 OPEN。

普通 G 与 400 ms 先收 G 分别注入 STOP 完成后移除失败、同时取消应答失败、
安装拒绝又回滚失败。旧实现 6/6 命中取消断言，修改后 6/6 通过。
另以实际方法服务验证取消应答成功或失败后，新请求走拒绝，任务不能再取出。
`check_peer_control.sh` ASan/UBSan 全脚本通过。SDK 回执、路径和连接为
主机夹具，没有实板或新增 RF。证据目录含原基线、改动、测试二进制、
日志和 525 项清单，清单 SHA-256
`308f50902a5a0e8b38d8355bcd80c3661fa1f8bec2a332a89d03c314e98719ed`。

```sh
r=artifacts/ws63-audio/hi3372-media-close-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash tools/ws63_audio/hi3372_peer/check_peer_control.sh "$(mktemp -d)/control"
```

### 2026-12-17　反向请求与方格正向 START 的先后关系

**实板原记录。** CDC1 的 G 使用同一本机刻度。第一笔正向 START 发起前
读点为 6585909 µs，反向请求为 6655231 µs，正向等待返回读点为
6655946 µs。反向请求提前 715 µs 到达，允许此顺序。取时不代表无线
时刻。没有依据将该轮的零交付归因于 START 顺序。

**本机复现与修复。** dabce7b2a 只在明确拒绝后的再请求检查请求槽。
在 OPEN 准备路径时注入反向请求，普通 G 和 400 ms 先收 G 都错误开始。
现在 `start_issue_locked` 在原连接锁内、发布正向操作前检查身份、空槽、
最近发起时间和次数。第一次容许无关的历史方法，再发仍要求从未看见
反向操作。接收回调取时前读取本地次数，提交请求时重新核对。这避免
同一刻度内抢占造成跨操作接管。序号只用于本地串行化，不改变 SSAP 请求，
没有增加读取时钟、等待或额外 START。保留 OPEN 前固定的计时尺度。

v2 离线判据保留唯一槽、身份和应答检查，另要求最后一次适用的发起前
读点不晚于反向请求。早于首笔或早于新请求均不接受。旧日志没有锁内
的先后标记，同一刻度只可核对时间未倒退。v1 按原门槛回放。

**验证。** 两个旧实现断言失败，修复后两种配置中早到与等待中到达都
符合预期。真实服务加模拟 SDK 覆盖同刻度抢占、旧连接、回退与正常同刻度
入槽。主机 ASan/UBSan 脚本、83 项定向、782 项全套 Python 通过。CDC1
三份离线结果逐字节不变，依次退出 1、0、0。未实装，未新增 IQ。
285 项清单 SHA-256
`0a78f614b4f847efdfe63b8b4b8bb7c3d416c4caa436ad18829123aebeb1c9e6`。

```sh
r=artifacts/ws63-audio/hi3372-start-floor-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
p=tools/ws63_audio/hi3372_peer
bash "$p/check_peer_control.sh" "$(mktemp -d)/control"
PYTHONPATH="tools/ws63_audio:$p" python3 -B -m unittest discover -s "$p" -p 'test_*.py'
bash artifacts/ws63-audio/hi3372-ccm-dual-result-20261216/evaluate.sh check
```

### 2026-12-17　方格 ACPU 的 START 与移除次序，SDK 实际链接

**构建。** 起点 51bb3c2a6，含 dabce7b2a。首次在 `checked/build.log`
的 peer_source_identity.c:458 因 `-Werror,-Watomic-alignment` 退出。
该配置向编译器声明的无锁上限为 0，无法直接采用 4 B 原子内建函数。
在同一个 ACPU 连接锁内取尝试次数与频率，解锁后读钟，提交前持锁核对。
只影响本机方法处理，不改变 IOB 封装、保护和时隙。保留所有编译警告检查。
原命令见 build.sh，实际修正见 locked.patch。该源 SHA-256 为
`806645c8c9c746ec8b605c55491dd008f8aa284dc31d5029c6739937527a2a39`。

**新 ELF 静态检查。** 0x70063412～24 锁、读次数和频率、解锁；
0x70063438 读时；0x7006344e 重新上锁，0x700635e8/ec 比较次数。
首次和再发分别在 0x7005a7c2、0x7005aae2 调方格侧发布检查。
STOP 失败 0x7005a4c2、常规退出 0x7005a4e0 经同一个尾跳转调用取消。
路径移除 0x7005a4ee，失败经 0x7005a51c、0x7005a528 返回，跳过
0x7005a4fa 的 RELEASE 和 0x7005a502 的成员回收。

相对 hi3372-a4-first-sdk-20261217，SDK 输入一致，覆盖文件只变动
peer_configure.c 和 peer_source_identity.c/.h。A4 记录移到 0x60006ef8，
不能沿用旧部署的读点。新清单、调度入口和签名内正文均核对通过。
主机控制脚本通过，116 份二进制输出与上述无锁版主机试验完全一致。

|demo_bmic_rx，未烧录|SHA-256|
|---|---|
|ELF|383e86e0851fdbe967670f9f3842c5d11caf406666e03f010b7e914932327813|
|签名应用|1b87eb542972af1442f8dfcee6f2d5314c694f2dc0e2e56a84e5cd1f876388d5|
|273 项清单|a6f3366c7e2d88af6f3a9795c80a8be686e0dff515a91d6009e040cf3131cc2b|

没有增加实板或 IQ 窗口。此项不提供在役独立 MIC 结果。复核和另目录构建如下。

```sh
r=artifacts/ws63-audio/hi3372-media-boundary-sdk-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/verify.py" | cmp - "$r/verified.json"
out=$(mktemp -d artifacts/ws63-audio/hi3372-media-check-XXXXXXXX)
sed "s|$r/locked |$out/locked |" "$r/locked.sh" | bash
```

### 2026-12-17　方格原厂保护模式的请求、响应和继承

**实板读取通过，运行模式尚待验证。** 源码 d032a5bbd 加各次 witness.diff。
证据目录 `artifacts/ws63-audio/hi3372-negotiation-rom-20261217/`，清单
`1049c787e8ce2ee0908bd18f98eed971068473a65b20e36ac158ed8afa928ee1`。
沿用 CDC1 的方格 ACPU 4378c921…、bmic 79ff4ed4…。最初 before/records.log
是 Tcl 在 init 前拒绝未登记目录，未复位。两次修订的实际脚本见根目录和
reply 的 observer.used，只登记了各自的静止读取。首次核对 CDC1 故障退场
45 份记录及两个代码标识后，才以 PMU 复位隔离。第二次依据前次已停止扫描、
无连接的 45 份记录和相同标识。共两次独立启动，无重跑媒体，无 Flash 写入。
两次分别读出 366 B 和 360 B 代码，另各有 4 B 指令见证。末段累计 705 和
773 ms。AP2 均 cleanup=running，主核运行，扫描已结束，代次 0，无组、成员、
路径或媒体。没有读取在役安全材料。309 与 E310 没有参与这两个读窗。

|证据层|入口和结果|
|---|---|
|标准|T/XS 10002 V2.2.0 §7.3.2.6、§7.3.2.9、§9.3.1.1 在 0x0004、0x0007 均规定保护指示。T/XS 10003 V1.1.0 §8.6.3 的 0x1C03 在关联同步链前选择，命令状态与变化事件分开。0x01 只保留完整性，0x00 同时加密。|
|实读指令的静态含义|0xd9818 取命令 +42、43、44，调 0x3260→0x4a4a0。不支持返回 0x13，0x40a8 核对已有同步关联，不允许返回 0x0b。接受后转 0xd97e4 排队或建服务，不保证最终成功。0xd9988 将三个字节保存为服务 +1、2、3。0xd99fa 分配 16 B，将 +3 写到 0x0004 内部对象 +15 并调 0xd70e0。|
|新实读的响应路径|0xd9c44～0xd9c64 保存算法和模式到父 LM +59、+60，调用 0x970d2 后写 +58 为 1。0xd9c72 仅分配 3 B，写 07 00 后调 0xd70e0。0xd9cb2 结束过程。0xd973a 单独构造变化事件。两端描述表 4/5/6/7 总长同为 16/15/3/3，软件未见新版 0x0007 的 1 B 回显，不能从收到该 PDU 推断模式已相互确认。|
|交叉核对及推导|bmic 0x54b60～80 用父 +60、+58、+59 初始化子链。原实读 0x971e2 和 0x97002 将模式 1 映射为仅 MIC。309 的 CDC1 ELF b14e0444…、整区回读 c21ecab3…、ROM 22d92fbb… 中，0x138cf4 按算法和 KDF 查表，0x138ec2 分派，0x138fbe 也有该分支。两边支持字均 03 03 03 00。双向已使能时 0x01 预计掩码 0xc00，0x00 为 0xf00。309 实装 0x291ee0 固定传 0，安装后要求 0xf00。尚无单独为 IOB 选明文的已证协商。|

**业务边界。** G 公开 sle_set_secu_param 没有保护指示选择，鉴权完成结构里的
同名字段早于实际安装。peer_source_identity.c 中选定的服务要求加密，T 的
query_source_authorized 和父链准入也要求安全确认。T/XS 30022 V1.0.0 §11.2
纸页 35 明确要求 0x00（文档身份见 application-spec.sha256）。本项目不宣称
通过此应用配置。仅把合法 0x01 比较限定在隔离的已鉴权父链，在服务前退场。
保留 SSAP 权限、正式 PCM 加密与 MIC。不得读取密钥、改已生效模式或以命令
发出代替两端实装。未复用故障启动。此次媒体与 IQ 各 0，0x8010 和单包校验未决。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
r=artifacts/ws63-audio/hi3372-negotiation-rom-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B tools/ws63_audio/hi3372_peer/iob_control_evidence.py --protection-request | cmp - "$r/verified.json"
python3 -B -m unittest test_observe_3372.ProtectionWitness test_iob_control_evidence.Selector
```

### 2026-12-17　父链对照的两端候选与准入

原始指令复核 76fc3bcc2。先仅验证父链协商。模式 1 保持真实配对和双向完整性，
不提供保密性。模式 0 保持配对、加密和完整性。与 T/XS 30022 §11.2 需要
0x00 的媒体分开，未改变 SSAP 授权、媒体准入、IV 或已建立的会话。
限制在 G 方格和 T 026300000309，正常 CM 及 80 tick 父链。从同一原厂 SM
调用的入参中确认首个连接、算法与原始模式后只在模式 1 变更唯一指示。
不读出密钥，不持有请求对象，不接管释放，不在回调中发起服务。

G 的两个隔离构建见 tools/ws63_audio/hi3372_peer/README.md。临时目录
artifacts/ws63-audio/hi3372-protection-setup-20261217 记为 setup。
g1-initial、g0-initial 是用 prebuild 树构建的原件。两份 manifest 的
overlay 与正式文件逐字节相同。hi3372-mode-g-link-20261217/check.py
复核两个真实调用点、原 AA 21 字节消息与 6 个加载段。实机结果另记。

|候选|ELF SHA-256|签名体 SHA-256|
|---|---|---|
|G1|fb046198bda132abeed12e204948e961eaf57444b59d704587da4724702e0a8b|b0e9f44a782c5c1d503e923a8a9eefe96930fa0cafd97069d2b17ab279f19343|
|G0|7354e1af17744082f8feb282aaeb99a3d49d37e98941eed7cf880b86af57c3e1|a0589223995baca5ea662ff30645768a8f5a6f85c54abce0e63d2af025de7f56|
|T 共用|b837986bfa5ea649a6439216ce615e868e5dae2cfc0199bf03be166ea51448b5|c644cf11af5ce0e0b8d8466a225290b059fff99d41b316e9db7626333b9595ee|

T 的 build-fangge-parent-probe-309-20261217 来自 2cb05f7e5 加 setup/t-initial.patch。
四个组件输入及 build_audio.py 与构建快照逐字节一致。重建时换未使用的输出名。

```bash
python3 -B tools/ws63_audio/build_audio.py build-fangge-parent-probe-309-replay --control-node 2 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --device-discovery --peer-discovery --device-server --device-server-peer eeef339b8d5c --query-responder --query-responder-passive-mtu --query-source-config --query-peer-source --query-native-parent --query-native-auth --query-native-open --pcm-secure --device-server-address 026300000309 --query-vendor-context --query-vendor-install --query-peer-control --query-media --vendor-child-map --vendor-rx-base --vendor-tx-pd --vendor-b2-map --vendor-install-check --vendor-link-check --vendor-iv-last --vendor-tx-retire --vendor-rxpd-window --vendor-ac1 --parent-protection-probe
```

FWPKG f96364b8109dda45f50bfaa4ccbda649bc7691321cbea0503f138908264547ed。
T 的控制任务 0x254e1c 调 0x254150，0x254248 调 0x287f82，原生绑定
校验后对 SED+4 与 +14 两次半字读取，仅报告 0xf00 与 0x3c00 掩码。
第 17 阶段不进入服务阶段。正常断开后显式取消未授权的媒体门控，核对
PARTIAL_CONTROL_RETIRED、材料清除及队列退休。保留原错误，不合成服务成功。

主机结果见 setup/verify-integrated-final.log 前两行。两档 AA 与各 31 个
CM 夹具（含另编译的错误目标）通过 ASan/UBSan。首次 ptrace 和以正确地址
误跑第 30 项的原始失败分别保留在 verify-host.log、verify-integrated.log。
该日志末尾的 Python 测试目录错误另由 tests-python.log 复核。短测不证明
实际模式。需同时看到 AA、同代次 CM 双端成功、两次稳定读数、真实断开。
模式 1 的期望保护掩码 3072，模式 0 为 3840，两端算法选择均需 5120。
CM 的旧指示只作交叉记录。该对照没有媒体，不能将 0x8010 为零当作修复。

#### 冻结的 G1、G0 实板条件

准备依据为 07ccfcf8b 和 5403cab1b，目录均在 artifacts/ws63-audio 下。
hi3372-protection-integrity-20261217/plan.json 摘要
a68a4c605235c38c22c3ea1a4965445d9a37b6d07d32bc64613f3dd6bad07d69，
hi3372-protection-combined-20261217/plan.json 摘要
9ed2a9a43e52397608f4e6f4a421d12f2a09b64ad5110a825381c91e19053b9e。
各一次，G1 后核对安全退场再进行 G0，故障不自动追加。前者 G1 新装 T，
后者 G0 复读同一 T 版本。G 的 ACPU 区间 [0x2d000,0x155000)，T 应用区间
[0x230000,0x3c6000)。方格在应用区实读前像与核验签名后写入，尾部保留。
两端命令见工具 README，具体执行入口在 setup/{freeze.py,g-install.sh,receiver-once.py}。

G 后置 500 ms 是一次 CM 稳定观察，源时长为零。每轮双通道 RX1 天线、
RX2 经 309 的定向耦合器，2441 MHz、10 MHz 接收带宽、16 MS/s、33554432
个扫描点。预先就绪，在真实公告及 G 启动标记后 4 s 申请一次 2.097152 s
采集，按实际回执另算开销。主机、仪器、两端时钟未校准。覆盖有限，不以
能量、相邻时间或个别校验值认定发送方、字段归属或 MIC。不得将此窗口
等同于加密媒体子链，后续 320 B／10 ms 仍走正常受保护 OPEN、START。
主机两档静态、合成记录、Tcl 及窗口模拟通过。真实结果另列。

### 2026-12-17　G1 父链实测与独立退出核验

原固件和安装工具见 07ccfcf8b、5403cab1b，原窗口运行于 c6aff4eed
的观察器，运行时仓库另含 68c0da8b0 的 4 MHz 预算审查。以下均在
`artifacts/ws63-audio/` 下。G1 的 `hi3372-protection-integrity-20261217/`
内 143 份原始文件 SHA256SUMS 摘要为
45526065c1e4663b2865f47e2f233d5cf4200d44a7164de9a871730588a76ac8。

|项目|实板及复核结果|
|---|---|
|烧录|方格 G1 整区 983ca6fef96a8729cceed6af7ffa5105ca473043c6f2815c94d12f6c26a2e0a3，309 整区 7664177da92c3995245b170b08864a4210ed39e530f7e00414d730d8d3662456。双方原像见 flash3372/before.bin、preimage309/application.bin。方格入下载态的 PMU 调用报调试释放错误，退出 1。未再复位尝试，P2 原厂握手、安装和同会话完整回读、首启及空闲见证分别通过。|
|父链|方格 G 单次选择模式 1，代次 1、本地连接 1，鉴权后和再等待 500 ms 两处均为保护 0x0c00、选择 0x1400。309 T 代次 1、本地连接 0，58 次跨 563 ms，首末值相同且零变化。双方配对、鉴权回报成功，AC1、HA1。见 mode-retired/{protection,parent-protection,connection}.bin 与 observe/23121309.uart.bin。|
|解释|结合原厂函数映射，父链实际启用完整性、未启用加密。309 仍记 enc=1，indicated=0。这些通知与 0x07 响应均不能代替保护字段读回。没有 SSAP 业务和子链，PCM 源为 0 s，不能判断带载、MIC 或 0x8010。|
|RF 与原窗口|**FAIL**。相对 G 启动见证，主机收到连接和断开的时间分别为 +3269046490、+4168288485 ns。原定 +4 s 的发起前检查已看到连接，拒绝触发。双路实际采样、CRC 解码及唯一关联均 0。仪器前后控制一致且恢复。原 exits 为 1/1，两端观察结果仍为 false。时差仅为主机回执差。|
|独立退场|方格 PMU 返回 0、单次父链下线、请求撤销、未活动、G 停读后恢复运行。309 连接 2/2、HCI 4/4、TM 4/4、等待和差错均 0，材料清除、授权门取消 -9、媒体从未关联。原始故障快照 confirmed=true 只证明另取的 G 退场。没有补写原窗口 ACK。|

原 T 观察器错误要求 TM 累计值为零。ws63_native_ssap.c 的 watched_ingress
允许鉴权阶段的原厂 TM 接收，native_finish 只在原绑定和任务仍有效时把
tm_delivered 加一。现分别要求 TM 交付数与入队数一致，无丢弃、取消和拒绝，
并保留原生挂起与安全队列检查。另将 G 扫描报告元组按 JSON 数组等值校验。
旧失败未改，独立重放见工具 README 和
`hi3372-protection-setup-20261217/continuation/exit.json`，
RF 独立结果见 `hi3372-integrity-rf-review-20261217/review.json`。
三组工具共 21 项主机检查通过，包含已计账、有缺口、重复和伪退出反例。

G0 尚未执行时单独修订采样申请到 G 启动后 2.4 s，继续单次、无重试、
先于连接触发、同样采样配置。原 9ed2a9a4 计划保留在 continuation/
下 plan.before-observer-revision.json。修订计划
b8d9f52be7fc9e7adbd2d6a2853b4a157886478f22d524dd925434a61813d527。
仅允许前述整套 G1 实物归档经逐项核对后进入该 G0，不认可一般中断记录为退场。

### 2026-12-17　G0 父链及加密媒体候选

G0 观察器 1291cef0e，沿用 G1 实装的 309，AP1 同范围再读逐字节相同。
原始 `artifacts/ws63-audio/hi3372-protection-combined-20261217/` 内 136 份文件，
SHA256SUMS 的 SHA-256 为 5457375df6fa191a6c6c84c7c54e5f8ef481859e34a55de42e7e8a363e795181。
P2 入下载态 PMU 仍报调试释放错误，未重试。加载器至首启见证均通过，
方格整区为 c650dbd465d7bb4dd248262785285fe6b402fc2a2ea43b0b266e6a06082cb697。

G0 的单次原厂模式 0 请求、配对鉴权、双端观察、正常断开及退场通过。
`mode-retired/result.json` 中方格两点均 0x0f00，选择 0x1400。
`observe/23121309.uart.bin` 中 309 首末亦同，58 次跨 560 ms 无变化。
两个父链实验均未授权音频服务。结合 G1 可以区分两种原厂 CM 协商行为，
不能据此启用不加密的音频或定性 0x8010。

G0 E310 一次申请距启动见证 2404230321 ns，准备 526909956 ns。
双路同缓冲 33554432 组，合计 268435456 B。完整退出和恢复已登记。
RX1 触轨分量约 3.82%，RX2 无触轨。没有同包父链 ID、信道及独立完整性
验算。物理连续性和真实包覆盖未证，CRC 解码与唯一关联均为 0。

下一轮单独冻结 `hi3372-media-stages-20261217/plan.json` 的
2f3b9be085eb035aad603f2d00f39c1e7314492d58f0347317e4905621551a29。
方格 G 使用 cfcb22153，309 T 使用 ae7134fed，沿用签名 bmic、AC1、HA1、
加密、MIC、同一 2 MHz GFSK 和 400 ms 先收。只做一次，零重试。
正常 320 B/10 ms，目标每方向 300 帧，观察 30 s。源跨度按端点实算。
新增首次 A4 调用顺序、分开判读 TX32 和 RX32 选择器观测及故障尾账。
严格先 E310 就绪再启动，保留同包与两侧独立 MIC 的缺证状态。
主机 87 项和 SDK 原厂包封装检查通过，尚不计该轮实板结果。

### 2026-12-17　MEDIA_STAGES 保护模式、首两笔 A4 与双向实测

**实板 FAIL。** 方格 G／23121309 T，计划 2f3b9be0…，观察器 5a3bd22a7，
执行时文档 a23089029。P2 和 309 串口独立安装，单板静止后双端只启动一次。
每方向目标 300 帧，320 B、10 ms、AC1/HA1、加密且带 MIC，GFSK 2 MHz、
双向各 13 tick、方格先收 400 ms。未重跑。观察进程和采样均正常结束。
30 s 是记录窗口，正式业务在一秒左右故障退出。

|对象|实物身份或范围|
|---|---|
|方格|cfcb22153，ELF 383e86e0…，签名 1b87eb54…，bmic 79ff4ed4…，P2 回读 [0x2d000,0x155000) 等于 e8a1f8d328e67d1dc038305fa0c87f6cd23251585a06ee684c47aa4f6dd20a72，尾部 1680 B 沿用原像|
|309|ae7134fed，ELF ab56748e…，签名 25dc6e42…，FWPKG d596eb5a…，AP1 回读 [0x230000,0x3c6000) 等于 9178f01e40818103d23ffa92f97c601955f07752566386bcecda1eb3696d2748，含 512 B 的 0xff|
|同事务|两端各自代次 1。G 本地连接 1、内部组 0、外部组 8、标签和槽 0、成员 0x00a2。T 父连接 0、子代次 1、IOB 1。B2 instant 51720，PID 0x995bcd，按原生安装记录绑定。|
|正常开始|原厂配组、标签、创建，双方安装观察、OPEN、双路径和两个方向 START 均有证。使用原厂 B0/B2，未测标准 0x0022 或 B4。|

|实际方向|生成和本地接受|首末生成跨度|源窗口边界|对端有效回调 / 消费 / 补零|
|---|---:|---:|---|---|
|G → T|91 / 91|898728 µs|G 源开始至退出 922574 µs|0 / 0 / 0|
|T → G|98 / 98|969888 µs|T 首次生成至停止见证 986773 µs|0 / 0 / 0|

两端各用本机时钟，起点定义不同。没有可用于内容错误率、端到端延迟或
正常 STOP 尾段分析的有效接收样本。G 记录的 cancelled=0，T 的接收池未入帧。
不能把未产生的帧、未获交付或停机归成同一项丢包。保留故障终态缺测字段。

**原生接收。** T 的 135 个完成描述符中，49 个状态合格但取长为零，15 个
0x8001 的原长为零。71 个原长为 324 的描述符全部被原生拒绝，67 个
0x8010、4 个 0x8008，队列、服务层和正式交付均为零。首个在事件 51，
原值 0x80d0。T 从进入流开始 1000529 µs 未见有效接收，故障 -8。
G 的事件 10、30、50、81 四处累计合格非空均 0，事件 30 已见 16 个拒绝，
早于 G 业务首发。G 最后有效成员快照的分类数为 134，其中合格空 15、
bit0 类 83、其他 36。此时才接受 85 笔，不能冒充最终 91 笔的全量 RXPD。

**非敏感配置。** T 安装、初次 TX / RX、第 32 次 TX / RX 分别在安装点及
14、51、45、90 组读到父子选择一致，T 的 98 个 TX 与 71 个非空 RX
各读点也均为 SM4。G 7 个读点有效，缺 idle_one_early。首次受理采样返回时
距下个源期限只剩 4795 µs，达不到该空闲采样所需的严格 5000 µs 余量。
未见算法覆盖，未证连续不变。现有应用没有在役成员的独立单包 MIC 回执。
G 和 T 发送、接收两侧的 MIC 均未独立验算。不得据掩码、CRC24 或静态算法选择
认定 0x8010 的含义。双收证据和时钟上界见 coupler-rf-evidence.md。

**方格首笔与清退分账。** 初次捕获 329 B 传输、324 B DLI 长度、320 B SDU。
PSN 0 的 160 个样本符合约定斜坡。其余只核验本机记录能见的边界。
A4O1 读出首笔进出序号 1、2，首个成员事件 9 序号 3，第二笔进出 4、5。
第一条事件回执中 pending 1→0、credit 15→16。事件 9 无 PSN，不作单帧 ACK。
91 笔 A4 都返回，90 笔正常入账，DOWN 序号 181 后的末笔有序号 182、183
的同成员见证，pending 1→0、credit 15→16。原严格解码同时要求末次完成
正常，实测 conflict=1，故 first_order 仍失败，paired.exit=1。首笔局部证据
与末笔故障对账单列，不改写整段判据。

**故障隔离。** G 同组 0x2804 状态 0，组计数归零，两个路径取消，节点移除。
没有正常路径撤销回执，host_clear=0，不能在同一启动内复用。T 的 98 笔
在 0x34aac6 调用退休函数，原始返回地址 0x34aaca。全部 UNCONFIRMED，
无过期、取消或安全拒绝。故障、END、最终退场三处的 tx_used/credit 分别
2/0、1/1、0/2，终态 TXPD、缓冲和队列清空。END.tx_error=97 不表示
97 次无线发送失败。本轮正常 STOP、RELEASE、重启和双向 PCM 均未通过。

原始目录前缀 `artifacts/ws63-audio/hi3372-media-stages`。
从仓库根目录在对应版本只读重放。使用成对的静态镜像和设备回执，
不得再启动旧窗口。离线退出码 1 和原错误也须逐字节保留。

```bash
p=artifacts/ws63-audio/hi3372-media-stages
r=$p-20261217
s=$p-result-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B tools/ws63_audio/hi3372_peer/media_observe.py decode "$r" | cmp - "$s/paired.json"
test "${PIPESTATUS[*]}" = '1 0'  # bash
```

|封存资料|SHA-256|
|---|---|
|原始 -20261217/SHA256SUMS，229 份|bc94ad766bde16f1fb6d68893230617222e77c999a35300886301e2fa4b46fba|
|-result-20261217/paired.json|df0b13811bf72b968fe5cb0317881e146139461ecfa87ae1d9f5c49278497a43|
|-g-review-20261217/SHA256SUMS，6 份|012be2e78c1449a0ef88d607da4a8d01ba4d6375abefa50df6f8071d5c3356b1|
|-t-review-20261217/SHA256SUMS，9 份|dd82e19b9800710f69d3de5347ca5ec61090be2635140dd113a22efaff151624|
|-iq-20261217/SHA256SUMS，34 份|b4834eab21f5f0578da9380e3588b94f4755344a86a0e13c85e825a12e307e1a|

### 2026-12-17　MEDIA_STAGES 退场隔离和下一次设备内验算的入口

**实板通过的边界。** 工具 aa6e32968。单次故障退场后，核对 229 个原始文件、
同一代次的故障归还和两块板资源，确认 E310、P2 和探针不在使用中。
同一启动期间只用方格 HSLink 停读一次。两份代码标识、46 个指定对象与之前
记录逐字节相同，读前、释放后均为 authenticated=1、allrunning=1、
allhalted=0。复读没有发起 PMU、建立连接、发送 PCM 或再次采样。
这两个时点的状态一致，期间的连续状态无证据。正常 RELEASE 仍失败。
禁止在此启动复用成员，须从新的隔离启动进入下个独立条件。

从仓库根只离线复核已有板读，不能重跑 reread。
11 项本地主机模拟覆盖提前停止、固定对象、释放和拒绝重复。

```sh
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
python3 -B "$p/media_stages_exit.py" verify
```

**309 的实际控制入口。** T 的应用区回读仍以原试验 9178f01e… 为身份依据，
这次没有再次读写 Flash。仅在固定 309 串口空闲并静默后，于同一故障退场后
执行一次 AT+CSV，收到 34 B，SDK Version:1.10.106 及一次 OK。
at_plt_cmd_table.h 的 CSV 对应 at_plt.c 中的 at_query_ver_cmd 和
version_porting.c 中的 print_version。验证的是原厂应用任务的公开版本查询。
未触发任意输入验算、密钥读出或 Controller 会话恢复。此串口没有已经验证的
成员级 MIC 服务。设备内公开向量和在役包的独立核验仍需分开判定。

封存目录均在 `artifacts/ws63-audio/`，摘要对应 SHA256SUMS。

- hi3372-media-stages-isolation-20261217 共 56 项，88e6d9745aa3851b6fca9011384bc3713e68b0c066242c9311dac640337d33ff。
- hi3372-media-309-console-20261217 共 5 项，95839229d56ce93a6513cfb58856fbac193707e2e2515cd85e1eb798f6db6893。
- hi3372-media-stages-result-20261217 共 5 项，b671828b7187ce598322168e29aa84d61eafca191f5cc7779d76e607d1c5bc89。

### 2026-12-17 原厂 AC2/HA2 实板对照冻结

本轮沿用方格 G、23121309 T。此前 ROM 实读和 G1/G0 父链实测证明可协商
仅完整性与联合保护。前者不满足当前音频角色和实际服务入口，保留鉴权、加密、
MIC 以及计数器检查。旧 AC1 两端正式回调为零。此处考察在原厂已支持的另一种
算法协商下能否建立受保护媒体并交付，不作为明文媒体或单一 IV 变量对照。
不另跑旧窗口。G 仍为 cfcb22153 的已核验版本，签名应用 1b87eb54…，
bmic 79ff4ed4…，原故障已留存且不沿用旧启动。用一次独立 PMU 新启动隔离，
再核对两处代码标记和 46 件空闲状态。窗口仍由正常启动和宣告触发。

T 代码 bf32b3569a9abe35500e9b57ebb0139414285274，制品相对 artifacts/ws63-audio/
为 build-fangge-media-309-ccm-ac2-20261217。原生支持查询、实际选择、运行中
父子选择与新增有界 SLOT_SPAN 分开判定。保留相同协议与发送参数。多一个观察点，
不能将差异全部归因于算法。以下均为 SHA-256。

- ELF fb852bf1a9303c208b39b36e8359c6cc866f73c54c5572bfb185ee4b28331746
- 签名应用 63b039d57ae4ded66dbb47356a4d5d02c0cde0b8d8e35013803fdd5e826d524d
- FWPKG e8bdd6a6b89fcac88186a717a92542449204f010f573bae01703e2c6095807f9
- T 范围 [0x230000,0x3c7000)。写前预期 ad19238f1896aeb0efe8ab34b5b20206d7d466b7aa68f68eb2ee65e50a98c003，
  前 0x196000 字节取旧整区读回，扩展 4096 B 与两份旧备份均需相同。写后须逐字节匹配
  签名应用 1663232 B 和 3840 B 擦除尾区，预期 a14602d6c38f048b86a6b2880ae9cf82a25469ae74da24487f1fd1cb52155417。
- hi3372-media-ac2-20261217/plan.json 为 eac71d4044737c9c85914f5dfe5cc3de71bb13e58af251e04dd113ddcf45b8be。
  hi3372-media-ac2-setup-20261217/armed.sha256 的 43 个输入清单摘要
  a1ad14fadc5a418cfb4de13177218eda6e5cd69b59a5d0580103137222da9a46。

固定一次，失败保留且不追加重试。正常 OPEN、双路径和 START，G 先收 400 ms，
2 MHz GFSK，320 B/10 ms，每向计划 300 帧。30 s 仅为观察窗口。报告实际源时长、
非空 RX、各拒绝签名、入队、回调、内容、消费、补零、STOP/RELEASE 与资源，
保留 first_order 原判据。E310 预启动，按方格在线启动标记加 450 ms，双路
16 MS/s、2441 MHz 中心、10 MHz 带宽、33554432 扫描，名义 2.097152 s。
未解码不判未发送，独立 MIC 和同包关联仍需证据。设备预检成功仅说明空闲与身份。
复核工具见 tools/ws63_audio/hi3372_peer/README.md。hi3372-media-ac2-review-20261217/
checks-02 下 51 项部署与回放检查通过，旧 AC1 离线退出 1，报告与原件逐字节一致。
此节冻结验收条件，实板结果另记。

### 2026-12-17 MEDIA_AC2 单次实板与原始失败

实装工具 9b38f8b0c，运行工作树 HEAD 5bba72d8d 仅另有 301/305 账本提交。
上述 43 个输入实测前后散列均一致。以下路径相对 artifacts/ws63-audio。
原始目录 hi3372-media-ac2-20261217 记为 r，结果 hi3372-media-ac2-result-20261217
记为 v。两份 SHA256SUMS 分别为 202 项 bf18bb6956d0107d30a44d5b23cbc3155f6b39f176550c78d7bc887e77df727e
和 8 项 5ce36604d4e66c8cd0760c6d5a72ce6d2108af17e29d6e76f3bf1ecce0b9cecf。

|阶段|结论|实板证据和边界|
|---|---|---|
|实装|通过|r/preimage309、flash309、boot309、readback309 的原始二进制和回执。前后 1667072 B 均与冻结值逐字节一致，两次 AP1 前后主核运行。方格不重写，r/g-isolate 的 PMU 和两次运行确认，hi3372-boot-records 空闲证据通过。|
|父链、成员与正式开始|通过|G 代次 1、连接 1、内部组 0、外部组 8、标签 0、成员 0x00a2。T 父代次 1、子 1、ACB 0、IOB 1。PID d6910e、instant 50440。v/paired.json 中 open_member、same_member、dual_path、start_reply、reverse_start 均为真。|
|实际保护|有效样本一致，连续性证据不足|T 1c07 支持集合 03030302，实际 cipher=2、kdf=2、integrity=0、保护 3840。G 成员指示 AC2 联合保护，G 的 KDF 未独立读取。两端有效读点父子均指向 AES。G 掩码 0xaf 共 6/8，T 0x1f 共 5/5，分别含安装、TX 13、RX 53、TX 第32笔 44 和 RX 第32笔 87。T 装载 98/98、非空 RX 73/74 有效。选择位不能代替引擎执行或 MIC 结论。|
|309 时隙与接收|时隙观测无差异，合并证据不足，带载交付失败|r/observe/23121309.uart.bin 和 v/timing-records.log。0～134 共 135 组均正常结算，START 前后各 135 次，check=272，差异与非法值均 0，最终 PHY/BUDGET 各 274 次。组 80、间隔 26、首向 13 tick，1 个事件。第 74 条非空记录在事件 134 的 reason=1 属 WS63_CCM_OWNER，未保留可用的描述符字；不能将默认零读为 AES。原 follower_slot_span 正确拒绝，见 v/slot-decision.json。|
|正常结束|失败|T 在 pcm_endpoint 超时 -8；方格 STOP 没有方法完成响应。两端 UART／快照采集进程退出 0 只表明取证结束。|
|故障退场|部分有据，隔离|T TX 98/98 装载、归还与收集，全部 UNCONFIRMED。REARM_RETIRED 和独立池账本均显示 credit 2、TX/RX、TXPD、缓冲、排队及在途均 0。G 下行 DOWN 时还有 1 笔，成员累计 87→88，pending 1→0，credit 15→16。同一成员组计数归零、列表空，双路径取消和故障移除成立。原始完成只在 DOWN 前配平 87 笔，另有 1 次冲突。首两笔 A4／成员返回次序检查仍拒绝，不用迟到回执改写 balanced 或正常 RELEASE。保留 quarantine，禁止同启动复用。|

G 源实际运行 882673 µs，首末生成跨度 868564 µs，生成、受理均 88。
T 首帧至本地停止 988178 µs，生成跨度 968567 µs，提交 98。各向正式有效交付、
数字消费、补零、已交付尾帧取消均为 0。没有可评价内容、重复或时延的接收样本。
不能将 88 和 98 都记为无线丢失。G 首两次提交的局部次序已保存，整段归还
存在冲突，严格首序检查未通过。G ICB 统计无交付。详见下文的原始首序复核。

T 的 135 个 RXPD 中 44 个合格但全为空。另 91 个监督统计为 17 个 0x8001/0、
71 个 0x8010/324、3 个 0x8008/324。首个可读非空拒收在事件 53，原始
0x80d0，掩码签名 0x8010；事件 52 的 0x8081 不给出成功空帧证据。
73 个可用非空详细读点为 70 和 3，不能补造最后一行。原生入队为 0，
该方向第一处已确认失败发生在原生非空校验，早于 Host 准入。
相比旧 MEDIA_STAGES（67/71），新 AC2 在真实有载机会中仍出现同类拒收。
两次自然环境、分组和观察点不同，不作比率优劣或因果归因。
严格区分算法、实际计数、IV、帧封装和独立完整性校验。没有导出密钥。

```sh
a=artifacts/ws63-audio
r=$a/hi3372-media-ac2-20261217
v=$a/hi3372-media-ac2-result-20261217
p=tools/ws63_audio/hi3372_peer
export PYTHONPATH=tools/ws63_audio:$p
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
(cd "$v" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$v/input.sha256"
python3 -B "$p/deploy_309.py" ac2-check
python3 -B "$p/media_observe.py" decode "$r" | cmp - "$v/paired.json"
```

decode 自身退出 1，原样保留。v/paired.json 摘要
9632fcf8b584002dc1fe4e79f1105a1d40f191c09265659697fcad5045248bbf。
方格原始证据在 r/observed-3372/，其中 result.json 确认固定对象、代码标记与恢复。
同步采样另见 coupler-rf-evidence.md。未验证标准 0x0022、B4、重启、长期稳定性。

### 2026-12-17　原厂明文协商能力与首次有载拒收分界

**实板范围。** 实读 0xD9818、0xD9988、0xD99FA 及响应路径见 76fc3bcc2。
1291cef0e 的 G1 是已鉴权的父连接 0x01，保留完整性，两端实际保护均为
0x0c00。309 仍可上报 enc=1 和 indicated=0。G1 无媒体，IQ 触发未赶上，0 次。
5a3bd22a7 的 G0 父连接 0x00，均为 0x0f00。G0 的被动采样完整，无 PCM。
两轮均未证明 0x01 在同步成员生效。实际运行的 AC1、AC2 媒体用联合保护，
对应实板结果见 MEDIA_STAGES 和 MEDIA_AC2。严格的明文／加密 PCM 对照未执行。

**标准和固件的边界。** T/XS 10002 V2.2.0 §9.3.1.1 和 T/XS 10003
V1.1.0 §8.6.3 允许先在异步父连接选择仅完整性。已经关联同步链后再发
0x1C03 有状态限制。§8.10.2～6、§8.10.13～14、§9.1.48～49 中，
创建、接纳、完成、成员数据路径是不同操作。没有从这些命令确认一个
独立的子链明文开关。所参照的 30022 媒体安全要求与通用 IOB 分开判断。

* 方格的 build.py 和 peer_protection_request.c 将 G1/G0 限于配对后、
  音频服务前的诊断。peer_services.c 的 hi3372_control_authorized_locked
  查已配对、鉴权、连接身份和代次。加密权限在 peer_source_identity.c 的
  SSAP_PERMISSION_ENCRYPTION_NEED，不能把这两个入口描述为直接读取
  子链 0x0f00。peer_capabilities.c 的本地组预留仍依赖服务发现和配置，
  未 OPEN 即清退。原厂本地组完成不能代替真实成员。
* 309 的 query_source_authorized 还要同代次 AUTH_CONFIRMED。
  ws63_parent_auth.c 核查实际算法和 0x0f00。ws63_parent_crypto.c 在
  受保护的安装及运行路径再次核查。即使没有 OPEN，既有 B0/B2 探针
  仍要求受保护的双 AP。工厂 RF 指令没有这条父连接和成员生命周期。
* 因此本版本不能直接做 G1 音频。最小替代需要在独立测试角色上，
  通过两端原厂支持的普通同步单播接纳、保护安装与同成员状态回读，
  保留配对和 MIC。不得为试验降级现有服务、改写保护位或改造在役计数。
  这是现有接入能力边界，不是硬件不支持的结论。

**复算 MEDIA_AC2，先按各自设备的时序判断。** 方格原始 member-history.bin
中，事件 10、18、42 时 clean / bit0 / other 依次 9/1/0、11/2/5、11/7/24。
三点均未受理本端媒体。事件 42 观察结束 7160468 µs，早于本端首次生成
7234553 µs。首个 other 在写入序号 12 或 13 只在单写者等条件下成立。
没有该笔错误的原始长度或同包 TX。首个 ICB 在 7236131 µs，329/324/320
分别来自不同长度字段。第一次受理时读到事件 50，不能当成事件 50 已发射。

309 自身在 13～110 共 98 次装载，下表只按装载组、同本地组的 RX 分类和
该票归还组关联。+10 为本地归还时原字，不能解释为对端 ACK。

|当组 RX|票数|本组归还|下一组归还|归还 +10|
|---|---:|---:|---:|---|
|合格空|33|33|0|0x108|
|0x8008 / 324|3|3|0|0x108|
|0x8010 / 324|50|0|50|0x88|
|0x8001 / 0|12|0|12|0x88|

CDC1、MEDIA_STAGES、MEDIA_AC2 三轮各 98 笔，若前一票在本组或后组归还，
观察点队首仍为它，否则为本票，294/294 符合。AC2 组 74、80、94 有旧队首，
均在本组归还；接下来的 75、81、95 是新队首却晚一组。组 44 既有旧队首，
在连续主格假设下也有后发前导。不能凭旧队首解释后发缺口。
首 11 个有 T 装载的条件 G 有载位置均为 0x8010、未在限定范围见后发前导，
见 coupler-rf-evidence.md 的双路补充。此为条件关联，不证明无线发射被禁止。

74 条非空事件与 74 行 selector 的事件号逐项一致，最后一行事件 134
未取得有效归属。独立观察的原始状态 0x8090，签名 0x8010、324 B。
ws63_native_iob.c 在所有者检查前计数；传空 PD 或者 ws63_parent_crypto.c
的所有者失效均可能写 OWNER=1。超时后父链取消符合现象，缺少对应的分支
记录，不能判断具体次序。有效选择字段仍为 73/74。未验算在役包 MIC。
不能因此解释早先的非空拒收。保持双向正式交付 0、原始 FAIL 和故障退场隔离。

**原始证据和复核。** 均相对 artifacts/ws63-audio/。父链静态核查 20 项输入
及各目录 SHA256SUMS 已核。清单摘要依次为
c8c1b613c897c8ddae8a3f2c5253b09403e04210c4b38b2d77500771ae68f309、
8b9104b55d717bcee2573a76edbca00a04331e384629a91b237df154e1b8384a、
1aa975826833b4cddc703bd40ce52991b09fbcb4c1fddfa08c4567ff768a776d。
补充命令仅读档案，不执行板端入口。

```sh
a=artifacts/ws63-audio
while read -r sha file; do
    case "$file" in
        ../*|artifacts/*) actual=$(sha256sum "$file") ;;
        *) actual=$(git show "fddf88560:$file" | sha256sum) ;;
    esac
    test "${actual%% *}" = "$sha" || exit 1
done < "$a/hi3372-protection-iob-review-20261217/inputs.sha256"
(cd "$a/hi3372-g-origin-review-20261217" && python3 -IB ac2.py | cmp - ac2.json)
(cd "$a/hi3372-ac2-first-data-review-20261217" && python3 -B onset.py | cmp - onset.json)
```

### 2026-12-17　MEDIA_AC2 归还次序复核和静止复读条件

**更正局部次序。** 在 AC2 和 MEDIA_STAGES 实板档案的 observed-3372/ 下，
76 B 的 tx-first-order.bin 逐字节相同，SHA-256
4093f7951cc99c8c04f14df1cfd7ec2d2a34868c2d0a575f72e888e87e723c86。
按 tx_handoff.py 的 A4O1 结构，偏移 36 起 10 个小端半字依次为
0 1 2、1 4 5、3 1 1 0。本地 PSN 0 的进入/退出次序是 1/2，第一次匹配的
成员事件排在 3，当时进入和退出各 1。PSN 1 在 4/5 进出。仅说明局部顺序。
不能据此将完成事件分给某个 PSN，或把任一笔视为对端接收。

原始 paired.json 的同成员、次数及首次事件检查为真，clean、deltas 为假。
最后一笔之前 DOWN 序号 175，176/177 处 pending 1→0、credit 15→16。
decode_first_order 的失败条件同时检查整段归还。保留 order_error、成员冲突、
正常 RELEASE 失败和隔离状态。以下只读命令复现首序，原值不变。

```sh
a=artifacts/ws63-audio
x=$a/hi3372-media-ac2-20261217/observed-3372/tx-first-order.bin
cmp "$x" "$a/hi3372-media-stages-20261217/observed-3372/tx-first-order.bin"
od -An -j36 -N20 -tu2 --endian=little "$x"
jq '{order_error,checks:.media_completions.checks,tail:.credit_tail.samples}' "$a/hi3372-media-ac2-result-20261217/paired.json"
```

**只读窗口。** 冻结 AC2 原计划 eac71d4044737c9c85914f5dfe5cc3de71bb13e58af251e04dd113ddcf45b8be
及上节 202 项原始清单。沿用 media_stages_exit.py，另行指定 --ac2，
生成 Tcl 的 SHA-256 固定为 20fc992993e12515b0825f897b7ae83c0ac9c37dce85487f785ba08ecb6f20e9。
与历史静止读取程序相比只替换来源和输出目录。仅方格 HSLink，一次短暂停核
复读原 46 个对象和两个代码标识，首项不同即退出并尝试恢复。要求启动前探针
和 P2 空闲、主核运行，结束主核运行，禁用网络调试端口。禁止重试、复位、
烧录、业务收发、射频采样、变更任何保护字段或读取会话材料。
即使相同也只能确认两个时间点的快照一致，不证明期间没有活动，不能解除隔离。

主机 26 项通过，含 Tcl 模拟退出、归属、原始证据变更、重复执行拒绝、
旧 MEDIA_STAGES 复验和 AC2 原封存输入核查。此处尚无二次实读结论。

### 2026-12-17　方格 AC2 故障退出的单次复读结果

**实板两次快照一致，正常释放失败，保持隔离。** 仅执行 52fd148a3 固定的
`media_stages_exit.py reread --ac2` 一次。HSLink 位于 1-2.1.3.1，
串号 F35E19CFB4F465E2EED7E97A8CEE09F0。探针和 P2 空闲。读前和读后
DMSTATUS 分别为 0x000c0c82、0x00000c82，均 authenticated=1、allrunning=1、
allhalted=0。OpenOCD 退出 0。48 个 dump 共 19579 B，累计 dump 时间约
4.880 s，不等于精确停核时长。两份 72 B 标识与 46 份状态逐字节一致。
46 项只涉及同一故障启动的指定状态，不采集会话材料。未操作 309 或 E310，
无复位或 Flash 写入，未启动新链路。新增源运行 0 s、IQ 和同包 MIC 验证均 0。

结果为 snapshot_verified=true、quarantine=true、same_boot_reuse=false、
normal_release=false、media_pass=false。保留原始 DOWN 后冲突及旧媒体 FAIL。
物理入口已关闭。后续若有新的可判别候选，先隔离旧启动并复核空闲身份，
不能按本回执复用同一会话。原档、复读及复核三个目录分开，均相对
artifacts/ws63-audio/。

* hi3372-media-ac2-isolation-20261217 的 56 项清单 SHA-256
  7e1ef1195e77e276568af7f974c6c430d21293a64e5ac69fb6c50c1873b62a9d。
  operation.json 绑定的入口为 8a65ab2c6597479c5cdb292b63546edb0960a669aaf5b97d5d543d9181aa0e33。
  records.log 的 SHA-256 为 bac4735e38ba98a9374862110cf9aaddc681c87b0c8bc76d02c75a080ded994d。
* hi3372-ac2-park-verify-20261217 的 18 项清单 SHA-256
  5bf568ade5a836ba41fbc070f866011bdb9baea3c6814a1462a9bceeab8ef4d6。
  关闭入口后主机 28 项通过，含变更单项日志拒绝及两套实读回执复核。
  无新增固件构建。仅读操作可按下列命令离线复验。

```sh
p=tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
export PYTHONPATH=tools/ws63_audio:$p
python3 -B -m unittest test_media_stages_exit test_media_observe test_media_ac2
python3 -B "$p/media_stages_exit.py" verify --ac2 | cmp - "$a/hi3372-ac2-park-verify-20261217/live.log"
python3 -B "$p/media_stages_exit.py" verify | cmp - "$a/hi3372-ac2-park-verify-20261217/legacy.json"
```

### 2026-12-17　从原始 AP0 回显补回双向路径和原厂角色

**实板原始记录再分析。** 20261213 的 TX_PD、TX_WIRE_GATED、B2_MAP、
RX_LEAD、TX_DISPATCH、RX_HISTORY、INSTALL_CHECK 各有两个读点。
14/14 都是成员 0x00a2，父 1、子 2，外部组 8、槽 0。两向路径均为
DLI 0，子 SED+180 为 0x040d，角色位 10 为 1、低九位 13。
每次首末事件相差 1～2，原子样本 0。不能据此关闭 AC1、AC2 当前
成员、引擎方向、载荷计数、实际发射、MIC 或交付的验收。

**字节来源及静态依据。** live_map.tcl 的 AP0 以整字读取后截取字段。
以 hi3372-tx-pd-window-20261213/observed-3372/normal-restart.log 为例，
第 234、426 行含 0xa601aa20 的成员 +420…423，字节 1、2 分别给出
+421 TX 与 +422 RX。第 266、458 行为 0x598139f4，对应 SED+180。
不能把两个地址混用。各布局均重放同样的 Tcl 取数顺序，重建的 14 条
LIVE_MAP_SAMPLE 与原文一致，前后成员表、反向引用和事件夹读按原工具核对。

固定 bmic 79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36
在 0x3e4fa/4fe 将路径初值设为 3。0x55ad0、0x55b08 所调例程在
0x3f9e6、0x3fa2e 写入成员路径，0x4e73e、0x3f986 分别使用。
0x3e2ee～0x3e300 对另一字段设置或清除角色位。与双 WS63 的 G 角色
投影一致。未发现足以调整方向或路径 ID 的差异。
AC1、AC2 的 +422 有实读，+421 仅有 0x4e73e 的准入与组 +71、
成员 +354 的间接证据，见 hi3372-host-path-delta-20261217/README.md。
保留之前的零回调失败。无需为七轮已回显的字节单独重做实板。

**复核。** 仓库根执行，输出目录均相对 artifacts/ws63-audio。
hi3372-route-observation-20261217 的 8 项清单 SHA-256 为
603c96b6355b6f2fb0c4bb39cb4ec7bb64cb8a889e45139955c82c274d0993a2。
主机 78 项通过。没有新固件、实板、IQ 或独立 MIC 样本。

```sh
p=tools/ws63_audio/hi3372_peer
v=artifacts/ws63-audio/hi3372-route-observation-20261217
export PYTHONPATH=tools/ws63_audio:$p
(cd "$v" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$p/iob_control_evidence.py" --member-routes | cmp - "$v/routes.json"
python3 -B "$v/echo.py" | cmp - "$v/replay.log"
python3 -B -m unittest test_iob_control_evidence test_live_map test_media_ac2 test_media_stages_exit
```

### 2026-12-17 受保护 AC2 的首次非空接收边界

沿用已封存 AC2。原轮 74 个非空 RXPD 未见有效入队，首个拒收时缺少同一
原生解析调用前后的方向状态，无法判断连续异常从何时开始。新开关只在
309 T 的原保护配置启用。使用既有 RX_EDGE 槽，有效 DONE、成员和父身份
成立才取样。返回时另核 cookie、代次、成员、位置、描述符总数、故障和退场
状态，任何一项失效均缺测。不追踪已释放描述符指针，不读取密钥、IV 或载荷。
两个读点各自包含数个有序读取，不保证物理原子性。按事件分离跨界样本。
状态位解释见同目录下工程关联的工具说明 `tools/ws63_audio/hi3372_peer/README.md`。

主机证据 `artifacts/ws63-audio/hi3372-guard-host-20261217/`。
Clang ASan/UBSan 4 项通过，未启用 LSan。实际 C 包装层和替身原生解析器
覆盖环形槽改写、无 DONE、16 位回绕、解析返回时所有者消失及地址复用。
75 项工具测试通过。此处只确认观测分支和离线验收，SDK 和实板另记。
复跑时从根目录设 `PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer`，
运行 `python3 -B -m unittest test_device_server_evidence test_rx_edge test_map_replay test_media_observe test_media_ac2`。

### 2026-12-17 GUARD 固定窗口，运行前冻结

* 唯一问题是首个带载原生接收入口的状态，在调用前是否已经变化、返回时是否
  有变化和此时本地 SED 的事件与链头。旧 AC2 没有这两侧的见证。
  不重新运行旧对照。代码 `cbf7ca7fe43fa7d44abf5f1362b1ca809530b912`。
  `artifacts/ws63-audio/build-fangge-media-309-guard-20261217/` 中
  `driver-command.json` 与 AC2 的差异仅输出目录和 `--vendor-rx-guard`。
  ELF `02fcab92ad058c0150349cee67164eb20aa230b874f2076547f3d4cd16e1d8bf`，
  接收包装 0x280ab0 调用 0x34b436 原生解析；状态采样在 0x27fcd8。
  任务报告 0x26e48c。固件签名文件 1663872 B，SHA-256
  `d08c23b153b7f79d4fd0a29ec661cb7c929f9e7f746748340c9403a04092865a`，
  FWPKG `18ea694242ae0a9db514ecc86159b392bbe6d19d13c3da76bf77f1826349e634`。
* 仍为方格 G，签名应用 1b87eb54… 和 bmic 79ff4ed4…，既有隔离回执
  800211db… 仅允许新启动。309 T 前镜像 AC2 a14602d6…，要求 AP1 实读与
  `hi3372-media-ac2-20261217/readback309/application.bin` 全等。应用区
  [0x230000,0x3c7000)，新整区 1667072 B，尾部 3200 B 全 FF，
  `7f548acc0dd0f083c2683c2bd5cedf753b336fae2991fc7848d8de505d43d1d5`。
* 新窗口 `artifacts/ws63-audio/hi3372-media-guard-20261217/plan.json`
  `e63a232eb7dd9ebfa5e1813fd5b903e84bf026211b695422be63ea95e98ed4fe`。
  同级 `hi3372-media-guard-setup-20261217/armed.sha256` 共 51 项，
  `768358364b0694982f764cf7dac38d4b8f081963dacab19be0dc57a5a105ca33`。
  本地测试初次有一项误用非十六进制测试 nonce，已保留 tools.log。
  修正夹具后 tools-pass.log 92 项通过。双路原厂启动只读预检通过。
* 一轮零重试，正常受保护 AC2/HA2、独立子链、400 ms 先收、2 MHz GFSK、
  60 ms 缓存、原 r1 与 2 ms 门槛及 credit，双向 320 B/10 ms 各目标 300 帧，
  观察 30 s。分别报告正式回调与逐字节一致、消费、空帧、补零、故障、清退及
  额度。以实际源运行时间为准，任一侧缺少有效载荷不能确认恢复。
  RX1 天线和 RX2 耦合器，采集先就绪，沿用触发后 450 ms、2441 MHz、16 MS/s、
  10 MHz 带宽、33554432 次双路扫描。限制带宽和已知高电平风险分别记。
  没有唯一包及独立设备内验算时不确认 MIC 或错误位语义。
  复核命令见 `tools/ws63_audio/hi3372_peer/README.md` 的 GUARD 窗口。

### 2026-12-17 GUARD 实板结论

运行入口 `eedb7576f`，固件 `cbf7ca7fe`。采集开始时 HEAD 已包含
301/305 的 `636894d0b`，未重建或修改 GUARD 固件。1 轮，0 重试。
下列路径在 `artifacts/ws63-audio/`。各目录内的 SHA256SUMS 可独立复核。

|项目|结果|直接证据|
|---|---|---|
|应用区与空闲|通过|hi3372-media-guard-20261217/ 的 preimage309 和 readback309 两次各 1667072 B，读前读后 running，前像与 AC2 实装相同，后像含 3200 B 尾部逐字节匹配。boot309 的 stage 14 父超时是独立启动，无连接且停止与移除均已回调。方格 g-isolate 新启动后 hi3372-boot-records 核对成功|
|已鉴权成员|通过|同目录 observed-3372/result.json 与 observe/result.json。父代次 1，方格连接 1、组 8、槽 0、成员 162。309 本地 handle 1、cookie 1。原厂 OPEN、双向 path READY、正常 START 响应、400 ms 先收均成立。双方 AC2，AES 选择方格观察 6/8，309 5/5，另 T 的 TX 98/98 和 RX 70/70 个带载观察点均一致。未确认引擎执行或连续无覆盖|
|双向 PCM|失败|方格 90/90 生成与受理，源起止 912599 µs，首末生成跨度 888664 µs。309 为 98/98，首帧到观测停止 986587 µs，首末跨度 969594 µs。两端正式接收、合格消费和补零均 0。无有效数据供内容和时延判定。双方提交至正式交付差额均未逐包归因|
|309 接收|失败|observe/23121309.uart.bin 摘要 0ccc74e3…。134 个描述符中合格 47 个长度全 0，另有 17×0x8001/0、67×0x8010/324、3×0x8008/324。后者为掩码和原始长度。RX_CUSTODY offered=0，RX_PERIODIC accepted=0，未到 Host 准入。无接收 1000525 µs 时进入 -8，保留原故障|
|新观测|通过|hi3372-media-guard-result-20261217/guard.json。11 项双侧有效，时钟均等于本地事件号。事件 52 首个非空原始 0x80d0，word=0x2890，进入原生解析时已拒收。52/53/55/56 的 SED+164 低五位均 1，54 是零长和 0。11 项 env+264/+265 均未置位，两侧读点的事件、链头及标志在每次调用内均相同。只能排除这些读点间可见的净变化，不能排除中间写回、早期硬件状态或推断其余 66 项|
|退场|部分核对，正常释放失败|309 在故障发生时仍有在途项，最终 TX 98 笔装载、返回、归集均 98，UNCONFIRMED 98，池和队列清空、credit 2。方格 89 笔正常配平，1 笔 DOWN 后到达，局部归账 15→16，双路径已取消、组计数 0、链表空。STOP、正常 RELEASE、首两次 A4 与成员返回判据未通过。保持隔离，禁止原启动内复用|
|退场复读|通过|hi3372-media-guard-isolation-20261217/ 同一次退出后短暂停核，46 个对象与两处代码标记逐字节不变，主核恢复运行。无 PMU、烧录或再次建链。hi3372-guard-park-review-20261217/installed.py 是该次读取的确切版本。物理入口已关|

原始 199 文件封存摘要 `26ef7daeffcb8bc2fc7a125bf8210f71663820994965673c736bd63c67a83cce`。
独立结果 12 文件 `6ab1f0a65a5d1007e15cb5e735223085efee14f1d12cbe8c45fc8e59ca50c163`，
其中 paired.json 的退出码仍为 1。故障隔离清单 56 文件
`7e01bce97884b39866f9605058706d4c36b65c69c6b4782da85a0e054a899e50`。
工具 README 的 verify --guard 可重新核对，含旧案的 52 个工具测试通过。
原生状态首次出现在解析入口，剩余问题属于更早的包处理及发送排程。
不能从这一轮给 0x8010 指定 MIC 含义，也没有放宽明文音频服务准入。

### 2026-12-17 GUARD 后的原厂入口选择

见 7fc066d43、79b834b00 和 coupler-rf-evidence.md 的后发与空帧对照。
受保护的单次实测仍是双向零回调。六个连续模型空先发后的双路带载命中不能
移用于 15 个有载先发窗口。设备同包和独立 MIC 均无证据，保留原始失败。

只读核对 `artifacts/ws63-audio/hi3372-guard-official-entry-review-20261217/`，
清单摘要 `cb76194213c543116bacf4b340abb7dd3bfef8fcb83b14f9f88133b26dc62af3`。
方格原厂质量回调能报告同步身份、ACK 比率和清退数等汇总。应用 CM 回调表
偏移 56，加上注册节点的 4 字节前缀，对应 0x7013112c 处节点偏移 60。
固定 bmic 的 0x3d990→0x3bf10 在 0x3bf44 附近还有 16001 tick 门槛。
MEDIA_STAGES 与 MEDIA_AC2 的末次合格排程差分别为 10706、10626 tick，
不代表实际回调时间。不能按头文件的周期说明假定已有首报，更不能用汇总
判定哪个包发出或 MIC 是否一致。因而不为挂接这个回调重跑实板。

核对原版 T/XS 10002-2025 V2.2.0 印刷页 380 的输入 0 图。39 位计数在前，
第 40 位为方向，随后为 8 字节本链初始向量。长度高字节在低字节之前。
输入 1 为 00 01 后接 14 个零。附录 F 的公开算例和实际成员的受控验证分开。
只接收完整性保护的合法父链能力已实测，不能据此放行要求加密的音频服务。

## 2026-12-17　RECEIPT 受控验算候选

方格 G 的签名 Controller、正常保护、309 T 的 GUARD 排程和 320 B/10 ms
不变。在同一任务下增加仅供该候选的 `--vendor-receipt`。不改电台 IV、
安全检查、方向、活动计数、r1 或时隙。原来的 GUARD 和更早的失败独立保留。
先在没有父连接时用 uAPI MCIPHER 和独立 SHA 单元核对标准附录 F 公开
AES-CCM 算例，包含加密、解密、故意翻转本地算例标签的拒绝与擦除、
完整 21 B 摘要、句柄回收。只有返回 3855 才允许进入控制流程。参见
`platform/ws63_rf_engine_private.h` 及原有 `ws63_parent_crypto.c` 的唯一所有者。
该路径使用 SDK 的 KAPI 加载隔离临时槽，避免服务包装函数的临时副本。
不读取电台密钥槽，不从调试口收发密钥、IV 或计算结果明文。

仅在本机发送源首代前 32 笔中，限定已知斜坡、合法描述符、同一已认证父链、
本地已验证的 FT1 子链变换以及已安全退休的 TX。先归还资源，任务中独立
按 T 后发、SN=0、每组 1 包与实测事件编号构造一次候选。拒绝逆序或重复
计数，不搜索其他输入。在板内保留 320 B 保护后正文和含 4 B 标签的
两项摘要。释放父上下文后才允许对事先限定的一个被动样本做一次等值比较，
30 分钟失效。只报告是否唯一、是否全帧匹配和非敏感发送身份。要求正文
先唯一匹配、标签一致且指针及载荷证据一致，才考虑 T 发送侧的条件判断。
不能据此证明方格接收窗口和期望值、G 发送完整性或 T 的 0x8010 成因。

主机复现用本仓音频 CMake 工程单独构建 `test_rf_receipt`，运行
`ctest -R isolated_rf_receipt_public_vectors`。GCC 和 Clang ASan/UBSan 的日志在
`artifacts/ws63-audio/hi3372-receipt-host-20261217/{gcc,clang}.log`。
固定输入夹具包含 32 处操作和 16 处清退失败、6 个错误输出及票据冲突。
未执行实板引擎。全量 GCC 16 首次构建因原 `tests/test_iob_frame.c` 的
缩进诊断中止，保留 `hi3372-receipt-sdk-host-20261217/1.log`。
早期 SDK 预编译放在 `build-fangge-media-309-receipt-pre1-20261217`，
最终源码身份和实板结果另记。

**烧录前检查**。`f87b33551` 对应 `build-fangge-media-309-receipt-20261217`
SDK 构建通过，未烧录。原厂 `at/src/at_parse.c:453` 默认把字符串转大写，
与一次性比较器的小写输入不符。按同一解析器的 FIX_CASE 约定保留大小写，
并向 `at_cmd.c:297` 登记参数结构的真实长度。串口有硬件回显，比较过程只在
内存中解析答复，禁存串口回显。此改动不改变测量输入或无线行为。

### RECEIPT 实装前冻结

`b1cd41058` 的最终 SDK 产物在
`artifacts/ws63-audio/build-fangge-media-309-receipt-case-20261217/`，
复现使用同目录 `driver-command.json` 的 cwd 和 argv。ELF、签名、FWPKG 分别为

```text
99cb0652091b821a1cdf30744818f5c937b7e743c27a2af6af2afbbb377da6a2
e0179d2815d7bc74bae86ba7fa5b44f155050fe0cbe146003218168d68349be2
55a7022498f9cf0d7331bebc6a19b49c7e450e427fdc39573944ce0dcade1cfe
```

链接产物的 crypto_dump_data 仅为 ret。签名 1668032 B，
[0x230000,0x3c8000) 共 1671168 B，最后 3136 B 要求为 FF。
前像由 GUARD 的回读和两份原始备份一致的新增 4096 B 组成，烧录前再实读。
方格复用原签名，禁止复用上一轮故障启动。操作工具回归 53 项通过。
本次 E310 初始状态 idle，两个 B_BALANCED 通道的 4 个 le:S12/16 分量
同缓冲，预检 30.72 MS/s 与正式实验 16 MS/s 分开。

固定 `hi3372-media-receipt-20261217/plan.json`
SHA-256 `e980801043e8b650675c870ae0d3cd36c3d18c0357e2cc43ea1b57ccba6f6e1e`。
配套 `hi3372-media-receipt-setup-20261217/armed.sha256`
SHA-256 `cf963423f9016b5a103493f6426420988ae744a1e66216d042afdae0d9becade`。
只跑一轮 400 ms 先收、每端名义 300 帧、30 s 观察、一次双通道采样，零重试。
独立 RF 仅取首个通过原条件的双路共同视图，不选次优结果。命令受理、TX 安全
退休、正式交付和实际消费分开判断。启动、断链、清退、单次比较任何缺证不算通过。
本节冻结前置条件，未将实板结果计入。

### 2026-12-17 RECEIPT 唯一一次受保护互通及故障退场

执行冻结 `9dde3f677`，309 固件源码 `b1cd41058`，方格 G 复用 GUARD 签名但重新
安全启动。实读 309 应用区 [0x230000,0x3c8000)，写前、写后整区 SHA-256 依次为

```text
156bafc890e7f10693eb3510a4c19d9e242f0c5ed05f42b71f2249e3e21e9a48
a74177ccdeede17cd26a1f2d8c2a7ef12377fa8446662b6dd6623357c0a9d24e
```

**实板失败，零重试。** 同一鉴权父链，组 8、槽 0、成员 162，两个路径就绪并
进入 START。所测点相同 AES 模式，方格 H=0。309 在独立启动及本轮启动均返回
自检字 3855（公开 17 B 向量）。这没有校验实包、实际引擎输入或长帧算法路径。

|发送方向|本地源活动 µs|首末生成跨度 µs|生成／接受|对端有效回调／消费／补零|
|---|---:|---:|---:|---:|
|方格 G 到 309 T|661488|648672|66 / 66|0 / 0 / 0|
|309 T 到方格 G|991575（首帧至停）|979756|99 / 97|0 / 0 / 0|

未到稳态，无从按两端本地时钟推算时延。方格首个 A4 为 329 B，PB=TS=0、
DLI 324、SDU 320，已交给传输接口。G 没有收到可用 A4。T 的 113 个 RXPD
中 46 个原生合格、长度全为零，另有 14 个空 0x8001、50 个 324 B 0x8010、
3 个 324 B 0x8008（均为掩码签名）。第 53 个描述符即事件 52 首次见非空，
原值 0x80d0。11 对保护字段前后观察均可用、无变化，其中 5 对覆盖非空
0x8010。原生入队为零。这一步已在应用回调与播放之前失败，尚未定位错误位。
同轮 E310 条件样本和设备比较见 coupler-rf-evidence.md。

**资源分账。** 方格父链断开原因 16。65 次先对齐，尾项在故障后归还，
在途 1→0、全局额度 15→16，原完成序列有冲突。四个检查点授权位为
1/1/1/0，丧失权限在本端 STOP 检查点之后。保留 A4／成员次序判据失败、
stopped=0、released=0。309 全部 97 次写入、归还并取走，96 次
UNCONFIRMED。ticket 97 在事件 112 下交之后取消，另两次源未交付给发送池。
原分析仅对下交前取消建模，保留 public_balanced=false 和 accounted=false。
独立检查回收上下文及返回地址，不能据此把末笔计成成功。T 侧 free=2，
公开池、原生收发队列、TXPD、缓冲和在途中断计数均 0。G 故障取消、
成员清单为空，独立复读 46 个状态及 2 个代码标识与原读一致，主核运行。
只确认故障隔离，禁止复用该启动。正常 STOP、RELEASE、恢复均未通过。

**复核。** 以下目录相对 `artifacts/ws63-audio/`。保留首次失败和只读复查。
各行最后一列为该目录 SHA256SUMS 的 SHA-256。

```text
hi3372-media-receipt-20261217            f1d0bf3a31c397d8239209ea9d64eca1f213eb94360739fa6698867ea82c56bc
hi3372-media-receipt-isolation-20261217  3e4609cfc6778625cebd3f3be6abac5a1ca8119c9f8d83da5bcb090462a8e9c9
hi3372-media-receipt-result-20261217     cce6cbad454465a2b129776e305e2834251a28da81ba274f9ad949e7be35878c
hi3372-media-receipt-setup-20261217      29efc1f91476318ebd60e958a799857f60046e32727aa6662c7a84e4c6a82694
hi3372-media-receipt-iq-20261217         d625566ac1c66ec834669e242e728e722a16b4e7261540b12709a052672cf5b1
```

在仓库根目录执行下列离线复核。原 decode 预期退出 1。后者只核对封存的故障
退出，结果对照 result 目录 paired.json 及 isolation-recheck.json。主机测试
test_media_stages_exit、test_retired_compare、test_constant_map_witness 共 33 项通过。

```sh
F=tools/ws63_audio/hi3372_peer
python3 -B "$F/media_observe.py" decode artifacts/ws63-audio/hi3372-media-receipt-20261217
python3 -B "$F/media_stages_exit.py" verify --receipt
```

### 2026-12-28 309 启动时独立核验 320 B 公开帧

短向量只有 21 B 摘要，无法代表完整的 320 B 及 324 B 分块输入。将
55ce51b81 的固定合成票 32 主机夹具原样提到私有头。其 160 个 LE16 样本
是 0x9362 至 0x9401，使用附录 F 公开材料和不同的公开测试输入。该长向量
是工程夹具。它不属于标准附录的原始示例，也不取自现场连接。
仅在 --vendor-receipt 的无父链启动时，短向量成功后复用原 rf_measure(0)，
分别检查 320 B 正文、4 B 标签、正文与整帧两个 SHA-256 及固定工作区清零。
判据要求 status=0、四个比较和 cleared 全部为 1。任一失败禁止开始业务。
不改变 radio 初始化或运行中的计数、配置和比较次数。仅保留非敏感状态。

主机 GCC 全组 1890/1890 及独立 GCC、Clang ASan/UBSan 夹具通过。
夹具新增 15 个 API 失败、8 个清理失败、4 个输出不符和擦除判据。
SDK 调用由固定公开响应替身提供。外部 AESCCM 独立复算与原夹具一致。
命令为 python3 -B tools/ws63_audio/test_host.py 新目录名 --temporary-build
及 ctest -R isolated_rf_receipt_public_vectors。见 artifacts/ws63-audio/
hi3372-public-long-host-20261228、hi3372-public-long-setup-20261228 下的
test-gcc.log、test-clang.log、vector-input-check.log。309 实板结果另记。

#### 单板公开自检冻结

b96078bb6 固件，build-fangge-media-309-public-long-20261228 的 driver-command.json
重放原 RECEIPT 命令。SDK 成功，ELF 内 ws63_rf_proof_boot 两次调用 rf_measure，
crypto_dump_data 为 ret。已核验 13 个部署工具用例、旧应用全区和方格故障隔离。
在 artifacts/ws63-audio/hi3372-public-long-309-20261228/ 内冻结 plan.json，
SHA256 c4a983ab65b908ab72b6b72ef508cb9d04c69c27028b3e3af6f04fb313fad246。
单次烧录 [0x230000,0x3c8000)，签名 1668800 B，余 2368 B 要求全 FF。
镜像、FWPKG、链接检查及预期整区身份见同级 hi3372-public-long-setup-20261228/
candidate.json。只读前像必须等于上轮回读。主核前后运行，核对唯一一次短与
长自检结果、停止公告、解除公告及未连接的超时回调。零重试，不开 G 或 RF 窗口。

#### 单板实测通过，未执行互联

2026-12-28，运行工具 920bd1237，固件 b96078bb6。J-Link 23121309 一次安装，
无重试。前后各 1671168 B AP1 实读，均记录主核运行。前像与 RECEIPT 逐字节
相同。后像等于签名应用和 2368 B 全 FF，独立核对见 direct-check.json。

|对象|SHA-256|
|---|---|
|前像|a74177ccdeede17cd26a1f2d8c2a7ef12377fa8446662b6dd6623357c0a9d24e|
|ELF|37fc2d299b8edf7bf50ed4f162fadc02ac9308a71f8b5e2bac764750cabef274|
|签名应用|471bf73804d03d56da7de6c89f4b1cad8efa2f7d36790faec5acf22f5a5d772d|
|整区回读|8e3e851db190735275bf62b52317ec7c99928d812fe4ede9ff1f4525d2fafa20|
|UART|70f3b5fc723bd88f6ae2e81750747e5d76a975fcd81027d4db8f4cd853f8b539|
|23 项证据清单|867c301aca61bb0306d4a28f3a8469059faa35124afc81b6f84e4a375e832868|

boot309/23121309.uart.bin 字节偏移 1789、1871、3850 分别出现短向量、
长向量和 READY。各一次。短向量状态 3855，长向量状态 0、body/tag/body_sha/
frame_sha/cleared/passed 全为 1，均在任务中。未见父连接、配对或业务。
按冻结条件收到停止与移除公告及无对端的 stage 14 超时。方格保持上一轮故障
隔离。本次源时长 0、IQ 0、同包关联 0。未启动新媒体窗口。

```sh
x=artifacts/ws63-audio/hi3372-public-long-309-20261228
(cd "$x" && sha256sum --quiet -c SHA256SUMS)
python3 -B tools/ws63_audio/hi3372_peer/deploy_309_public.py check | cmp - "$x/verified.json"
```

排除所测 309 独立 SDK 调用对该 320 B 公开输入的长度、标签和摘要处理错误。
自检不经过无线加密引擎、不使用在役父链，不为历史 T17 补发票或改判
unique_body。原生丢弃与 9 个 G 方向条件位置见 coupler-rf-evidence.md。
下一步对照有载时的两端收发身份、事件基准、原厂状态与真实接收描述符。
不改变计数、加密、MIC 或原判据。

### 2026-12-28　按描述符复核空帧转带载的本地身份

已复算 `artifacts/ws63-audio/hi3372-cross-gfsk-control-review-20261228`。
`python3 -B "$d/review.py" | cmp - "$d/review.json"` 与原件一致。清单
404982632c83dfe8fd7c5b5aa8c38131483a9bc39f7ef5a962983008885b6593。
三次双 WS63 的 2 MHz 两方向共六个首个合格样本中，RXPD+12、+14、+24
分别为 0x0501、本机事件、4。309 两个旧窗口中，9 对同槽可比时间戳均推进
29999 至 30000 µs，但缺这三个字段。IMB 对 +12 高六位的用法不能代替
IOB 的定义。不依此改变收包、保护或调度。

**新增观测。** 仅在原 --vendor-rx-guard 构建中，已核实表界、活跃父／子、
同代次、未退场且 DONE，原生解析前双读三个非敏感半字，复核状态与长度。
valid 0 表示不可用，1 表示读数一致，2 表示不一致且不保留字段值。
沿用两头、前四、首个非空及后四的固定槽，额外最多两槽保留首个带长的掩码
0x8008 和 0x8010。边界内不重复取样。解析后只在身份和所有权仍匹配时取
SED，不读已归还的描述符。退场任务输出 RX_LABEL。没有分配、包指针、密钥
或 ISR 打印。离线按代次、cookie、事件轨迹、原始首错、两侧队首逐项绑定。
记录完整与是否存在带载机会分开，标签相等不证明引擎输入或 MIC。

**主机。** 从根目录导入 tools/ws63_audio 与其 hi3372_peer，
`python3 -B -m unittest test_rx_edge test_media_evidence test_ccm_selector_packets test_media_ac2`
124 项通过。三个 query_media_rx 测试在 GCC 和 Clang ASan/UBSan 均通过，
包括 16 位组号回绕、失效与原生释放改写。历史 RECEIPT 113 条旧轨迹正常重读。
见 hi3372-rx-label-setup-20261228/ 的 label-crosscheck.log、test.log、
test-clang.log、legacy-replay.json。原 label-tools.log 在工具子目录启动，
7 个受根目录约束的单板模拟被拦截；回仓库根运行含部署模拟的 137 项均通过。
本节不含新 SDK 或硬件结果。

### 2026-12-28 · RX_LABEL 候选及唯一窗口判据

309 SDK 基于 14a585d89，目录 build-fangge-media-309-rx-label-20261228。
与 PUBLIC_LONG 逐项比较构建驱动，仅输出目录不同。配置仅新增
vendor_rx_label_version=1。链接指令 0x2811c8 调用 0x28001e 的定长采样，
0x26eb60 调用 0x26e5c2 的退场报告。保持加密、MIC、地址和原丢弃判断。
ELF 66d34fe53776de848cc81dcf458175a6cd71e731800ecd4bc55cc52bcc954517，
签名应用 c2709b641a6308ddd8675052962ec984d4c2c76feb264a17a2f59f1dfc16ba36，
FWPKG 3df94c052f455ae806a58e3f96e8f3b05d681f5819e755c36da8abf77b29945a。
只允许 309 原范围 [0x230000,0x3c8000)，前像为自检后整区 8e3e851d…，
预计 1669760 B 加 1408 B 擦除尾，整区 04ac8b4c196bc87b07326076fab0b32d1d19cc2db6cd9ec6f56e2ae560b80093。
见 hi3372-rx-label-setup-20261228/label-identity.json、sdk.log。
操作入口和离线判据见 tools/ws63_audio/hi3372_peer/README.md。
主机阶段 operator-tests-r2.log 中 128 项通过，尚未计入板测。

沿用方格 1b87eb54… 作 G，309 作 T，一轮，零重试。保持 AC2、HA2、
2 MHz、320 B/10 ms、60 ms 缓存、400 ms 先收、原 r1、2 ms 条件及 credit。
每端计划 300 帧，30 s 为观察上限。先核实旧故障隔离及新启动空闲，
先后两次 T 冷启均须依序通过短、长公开向量。E310 双路 2441 MHz、
16 MS/s、10 MHz、33554432 组，仅一次。预先就绪，用当前父连接在线回执触发。
旧比较命令不开放，旧失败及原判据保留。

标签证据须同一次启动、相同本地父子身份、事件轨迹、cookie、槽号和实际长度。
单独报告有载机会、双读一致数、各签名首样、标签对应情况及覆盖缺口。
零有载不能认为 0x8010 已消失。公开向量、标签、空口 CRC 和真实 MIC
分别判定。正式双向回调及内容、消费、启停、资源和正常清退仍逐项独立验收。

### 2026-12-28 · RX_LABEL 实装、空帧转带载与退出复读

**实板失败，零重试。** 固件按上节 14a585d89，操作入口 5ee135409，
现场 HEAD a524e6e9e。方格 G 固件未换，原故障退出核对后独立重启通过空闲核查。
309 T 的 [0x230000,0x3c8000) 写前逐字节符合公开自检版本，写后
1,671,168 B 与签名应用及 1,408 B 擦除尾完全一致，哈希见上节。
独立冷启和入场均通过短、长公开自检。两端实测 AC2，方格在四次有效取点均为 H=0。
B0/B2 同一成员，G 组 8、槽 0、成员 0x00a2，T 父代次 1、子代次 1、
本地句柄 1。双路径与双向 START 响应成立。未运行明文媒体或修改保护。

|实测项目|方格 G|23121309 T|
|---|---|---|
|本地源时长|开始至结束 881119 µs，首末生成相隔 869900 µs|首帧至观察停源 991653 µs，首末生成相隔 980124 µs|
|生成、受理、拒绝|88、88、0|99、97、2|
|正式有效回调、实际消费、补零|0、0、0|0、0、0|
|发送与资源|成员 DOWN 后末笔归还，87→88、pending 1→0、credit 15→16|97 装载、归还、收取，97 UNCONFIRMED、0 取消，credit 2，收发池、队列、TXPD 与在途均为 0|
|未通过|原验收器的全程完成检查失败。前两笔局部次序可读，仍未取得首次实发身份|135 个 RXPD，65 个合格均空，70 个原生拒收，入队 0|

**309 原生拒收。** 20×0x8001/0、44×0x8010/324、5×0x8008/324、
1×0xa000/1348 均按掩码签名与原始长度记。最后一项在事件 113，不能并入
320 B PCM。12 条有界标签记录均双读有效，其中 4 条非空。首个 0x8010
为事件 52、第 53 个描述符，原值 0x80d0。首个 0x8008 为事件 97、
第 98 个，原值 0x80c8。后者为专用首错槽，统计时不可在 135 个之外再加。
样本 +12 均为 0x0501、+24 均为 4，+14 与本地事件及两次 SED 基准一致。
这三项同此前两块 WS63 成功接收样本一致。没有支持这些槽使用陈旧本地
事件标签的证据，未证明引擎选择、两端计数或完整性输入相同。

**静态与推断边界。** 309 实装 ELF 的 0x34cb56..66 对错误分支取 0x3b3f，
两种签名均进入 0x34cc2e 的 othererr 路径，未交给有效内容入口。参见
hi3372-rx-label-fields-review-20261228/ 的 README.md、check.py 和 results.json。
0x8010 不能从这里命名为 MIC。T 本轮 RX_RADIO 的 closed=134、lost=0。
CORE_FAULT 中 9992923 − 8992697 = 1000226 µs，
last_rx_us 仍等于 streaming_since_us。应用无有效接收超时进入 -8，父链断开。
超时解释本次退出，未解释先前拒收。早期 END 的 tx_error=96 尚差最后一笔，
以随后 TX_LEDGER 与 fault_tx_final 对账，保留原值。G STOP 请求受理未获响应，
正常 STOP、RELEASE 均失败。故障隔离下复读 46 个对象共 19435 B 及两份
72 B 代码见证完全一致，探针退出 allrunning=1。仍禁用该启动复用。

原始记录相对 `artifacts/ws63-audio/`，下列为 SHA256SUMS 的哈希。

|目录|清单 SHA-256|
|---|---|
|hi3372-rx-label-setup-20261228|fead5e385e2245a47e86bc6e21591f91b13cba7c790d132fb75aa76abfb1b776|
|hi3372-rx-label-20261228|288dd184f701f55f8b258196d9e3b9f7a610534cd872253140e78b431734c2d4|
|hi3372-rx-label-result-20261228|05378dd21f50d36db280664c95f50dc062a30620a53013c14220cb14fd4096f3|
|hi3372-rx-label-snapshot-review-20261228|7b13fc4205ce2530088585a4229205fb0717db1dade34b1a6ffe12051c22eb26|
|hi3372-rx-label-isolation-20261228|55ea75e3a2d076c36217507bae1fb13776a071e3f99928c5685013e093b2246a|

只读重放，原始 `observe/23121309.uart.bin`、`observed-3372/` 与
`passive-transition/` 同一窗口。原验收器返回 1，保留 order 错误和
media_pass=null。独立退出结论 media_pass=false。两者都不能计入性能。

```sh
a=artifacts/ws63-audio
r=$a/hi3372-rx-label-20261228
q=$a/hi3372-rx-label-result-20261228
s=$a/hi3372-rx-label-snapshot-review-20261228
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -I -B "$q/deployment.py" | cmp - "$q/deployment.json"
python3 -B tools/ws63_audio/hi3372_peer/media_observe.py decode "$r" | cmp - "$q/paired.json"
python3 -I -B "$s/snapshot_once.py" verify --review-sha256 7b13fc4205ce2530088585a4229205fb0717db1dade34b1a6ffe12051c22eb26 | cmp - "$q/isolation.json"
```

#### RX_LABEL 的方格启动次序与 309 归还关系

更正 624e82fc4 对报错范围的解读。原 tx_handoff.decode_first_order 先要求
全程 clean 和 deltas 成立。两项为 false 时抛出通用错误，尚未逐条读取本地
调用次序。独立解读同成员 76 B tx-first-order.bin，PSN 0 先进入和退出
（1、2），首次成员完成记录为 3，PSN 1 进入和退出为 4、5。首个 HCI
观察 flags/state/pending/credit=7/6/0/16，首次成员返回的 pending 由
1 到 0，额度 15 到 16。88 笔均有 HCI 返回，87 笔在活动行对账，末笔在
DOWN 后归还。无法把成员总量事件分给某个 PSN。原错误、正常退场失败及
缺首次实发身份的判定均保留。

方格首批点为本地累计值。事件 10 到 18 间尚无 G 源提交，合格空增加 4，
bit0 增加 1，other 增加 3。事件 43 时 other 已达 24。T 方向条件位置 16
有两路完整码字，仍无证据把某次 G 拒收唯一关联到该码字。复核见
hi3372-rx-label-g-review-20261228/，清单 SHA-256
e746b11c229a028a78f833b94bafb12f47bd28f87118462af034df1da014b6cf。

T 的 TX_RETIRE 实际装载事件为 13 至 111，15、21 未装载。按装载事件
关联本地 RX_EVENT_TRACK，未把本地 ticket 作为组号，也未给空档补票。

|同组原生 RX|装载笔数|同组归还|下一组归还|归还原始位组合|
|---|---:|---:|---:|---|
|合格空|48|48|0|29 raw00，19 raw80|
|0x8008 / 324|2|2|0|1 raw00，1 raw80|
|0x8001 / 0|11|0|11|11 raw88|
|0x8010 / 324|36|0|36|36 raw88|

旧关系按本笔及上笔实际装载的 RX 类别预测归还组差和位组合，当组 97/97，
前移或后移一组均 50/97。归还时 +8 低七位与归还组信道索引吻合 97/97，
与装载组吻合 50/97。不能用归还字段反推唯一发送组。首次延后在事件 13，
早于 G 开始带载。两类异常与后发机会的关系见 coupler-rf-evidence.md。
原始位无新增成功、超时或 flush 含义。优先追查 G 先收期间最早的单事件
分类及首包实际选择，不凭相关性调整发送链头、协议头、时隙或加密。

### 2026-12-28　方格 G 起流与建链完成观测候选

RX_LABEL 的第一个 G 区间从事件 10 到 18。两端快照显示已分类 8 次，
其中 4 次合格且全部为空、1 次 bit0、3 次 other。游标允许保守确认
1 次有效 0x10 分支。缺少活动槽逐次发布时刻，不能把 3 次都填作 0x10，
不能把该分支与 T 的事件 52 或某一空口包等同。原始文件及离线复核在
`hi3372-rx-label-20261228/observed-3372/member-history.bin`、
`hi3372-g-early-owner-review-20261228`，均相对 artifacts/ws63-audio。
T 首个非空拒收在 Host 准入之前。此前 309 的 320 B 自检及 E310 解码
均未验证实际活动包的 MIC。

原厂删除回执仅存 8 字节。签名 bmic 与 SDK 字段定位见
`hi3372-rx-label-sdk-review-20261228`。在原收件点独立截取严格定长的
0x61/36 B 和 0x62/35 B 公开事件体，绑定父代次、父句柄 1、组 8、
成员 0xa2。0x39 不套用 0x62 布局。CM 仅读取原成功回调的三个选择
字段，保留独立的缺失及无效标志。没有读取秘密或修改处理结果。
EO01 复用 AS 任务和现有成员所有权复核。在首个历史点后 20 至 70 ms
每 10 ms 给 5 ms 机会，另取生成和接受同为 3、4 时的两个点。入口
需有至少 5 ms 余量，保留 2 ms 截止保护。无新定时器和重试。历史、
队列、原保护选择快照的格式和门槛保持不变。两个新增对象共 1536 B。

候选基于 cfcb22153 加本节五个文件，重现方法见 peer 工具 README。
`hi3372-member-events-sdk-20261228/controlled` 仅改变构建开关和四个观测
源文件，SDK 哈希、全部 core_inputs 及原厂 Host 归还函数与前版相同。
ELF ca7f32a8456458f6d06ec00d68d58e1ed00645a2975c9cf5c96c5291ad2c16cd。
签名 37b3b44bf042a2d1f2be18b699c4a9a87e7664054220054d5a63a8a6c57ed623，
1211968 B，距原窗口末尾 448 B。首版 candidate 混入较新的 ramp 实现，
不部署。pinned 首次选用 51bb3c2a6，导致历史原子操作编译错误再现，
保留在 pinned/build.log。改用已有连接锁修订 cfcb22153 后通过。
`hi3372-member-events-check-20261228` 中 clang.log 为 ASan/UBSan
实编译与夹具测试，identity.py 与 identity.json 为输入复核。额外 GCC
检查因本机缺 libasan 和 libubsan 未链接，未计通过。Python 首命令误用
C 测试名，已换为 test_ccm_selector_g，host-peer.log 记录 148 项通过，
仅含主机与离线验证。此时未部署新 G，未增加实板或 RF 轮次。

b61edcd50 的受控版本仅沿用原 0x2d000 至 0x155000（不含末地址）
ACPU 范围。见 `hi3372-member-loader-check-20261228`。原厂 CLI 两次
prepare 输出逐字节相同，296 个扇区中 282 个内容变化，保留尾部 448 B。
install 的 FWPKG 为 ace54bea1718cb33d4fbd8300bbedfdb405a95f0f8af6920e123b334dac62b36，
restore 为 880965d994a5b27cbfcf05cd51c330dda995b3583d6292a5d1ecc848d56ac29d。
新整区预期 662cdc3b176142955022926f767a785470926c15ff1d1032ab64973fa514cd36。
旧安装包与恢复包相同。回归 78 项通过，传输夹具不代替实际 P2 往返。

### 2026-12-28　MEMBER_EVENTS 单轮冻结

前置固件 b61edcd50，部署边界 bc37eca14。方格为 G，T 固定为接定向
耦合口的 23121309。方格更换 ACPU，原厂 bmic 不变，T 镜像完全复用。
`hi3372-member-events-20261228/plan.json` 的 SHA256 为
92baad4d023ffed6ba9fb1d9395eb26d45269b0be4f05055458a5339f491e4e4。
原失败不重开。T 先运行态整区 AP1 核对。方格 P2 现场前像和新整区都须
匹配，再核 48 个空闲记录。E310 必须预先就绪，正常启动后仅一段双路 IQ，
中心 2441 MHz，16 MS/s，10 MHz 带宽，触发沿用 G 启动标记后 450 ms。
观察 30 s，G 先收 400 ms，各端计划最多 300 帧 320 B/10 ms。
保持缓存 60 ms、2 ms 门槛、既有时隙、保护、MIC、计数与 credit。
无故障追加、无固件降级。实际源跨度按两端时间戳单独统计。

诊断观察的通过条件与媒体判据独立。原厂事件按 1 组、1 成员、1 标签
核 36/35 B 公共字段，原始上限不代替实际 PDU 长度。早期 EO01 用历史首点、
两次读数和按发送位图恢复的本地应产生时刻核验。跨事件、未完成发布、
错代、缺点均保留。失去任一正式有效方向时，不能以控制字段一致、
观察可归属、片上向量通过或 RF 的 CRC 通过替代接收。故障退场与正常
STOP、RELEASE 分开。保持原先严格 A4 首包归还次序判据。

`hi3372-member-events-setup-20261228` 保存原启动脚本、冻结清单、预检
和组合结果。首次离线清单构造未处理仓库外已固定的 OpenOCD 配置，已保留
preflight-foreign-path。第一次导入也因旧观察脚本哈希被拒，旧轮改从
封存代码复核，当前程序重新锁定。combined-final.log 为 156 项离线通过。
旧轮 replay-legacy.json 仍为原 order 失败。板测结果另外记录。

### 2026-12-28　MEMBER_EVENTS 一次正常启动，双向 PCM 失败

操作器 2a77b261f，方格 ACPU 签名及整区如上，309 整区仍为
04ac8b4c196bc87b07326076fab0b32d1d19cc2db6cd9ec6f56e2ae560b80093。
T 运行态 AP1 核对 1671168 B 后，方格 P2 先读原区再写入并读回
1212416 B，逐字节通过。原 idle 在接触探针前错误拒绝已核过的 readback309，
原始 idle.log 保留。bcf8671ef 显式核对先后次序和两份实际回执，复用
48 项空闲检查。脚本 summary 中的 FULL 是前一版本常量，应用身份以
flash3372/after.bin、hi3372-boot-records/result.json 和 observed-3372/result.json
为准。两端重新启动一次，E310 双通道完成一段采集，已恢复，未调用比较命令。

原始 206 项在 `hi3372-member-events-20261228/`，准备 391 项在
`hi3372-member-events-setup-20261228/`。清单 SHA256 分别为
26f9f12d4f87313e9aa12f122352bc492bc66daca2e156236c950494b8a31848 和
fe44961c813586854363c62b2fb5892f3e3f3fc4ab2258f2242169a06c246ea1。
`hi3372-member-events-result-20261228/raw-decode.json` 摘要
03be0bbdc8a26555b7e8d716d0db5545c423e572b93261620ba2fae39c7ae0d3。
原解码退出 1。正常 START、双路径、任务回调和退场分开判。

* **控制实测。** G 代次 1，连接 1，本地组 0、外部组 8，槽 0、标签 0、
  成员 0xa2，关联 T ACB 0、epoch 1、IOB 1。instant=49640，PID=ce8101。
  两份原厂事件 0x61/36 B、0x62/35 B 均成功且匹配，双向 SDU 320、
  PDU 上限 327、BN=FT=NSE=1，PHY 1，MCS 0。0x62 两项时长 3250，
  间隔原值 40。父通知加密、派生和完整性选择分别为 2/2/0，实际已读
  选择点未见算法冲突。G 选择点 mask=0xaf，缺首次实际发射身份。
  未取得硬件引擎同包输入或独立 MIC 结论。
* **T 实测。** 本轮两项公开自检通过。99 帧产生并提交，首末生成
  979928 µs，首帧至停止观察 990021 µs。116 个描述符中合格 48 个全空，
  掩码签名和原始长度为 14 × 0x8001/0、52 × 0x8010/324、
  1 × 0x8008/324、1 × 0xa000/1317。首个 0x8010 是事件 53
  第 54 项（原字 0x80d0）。进入有效内容的带载包为 0，未入原生队列。
  last_rx_us 与 streaming_since_us 同为 8623253，9623617 时触发
  1000364 µs 无数据超时 -8。没有支持本批首拒是 Host 迟到的证据。
* **G 实测。** 69 帧产生并受理，首末生成 678461 µs，启停跨度
  691775 µs。EO01 尝试位图 0xbf，缺点 6，点 7 跨读，0..5 稳定。
  事件计数 13..18 期间，本端已受理数一直为 0。clean=11 均空，
  bit0 从 2 到 3，other 从 0 到 4。后四次均新增一个 0x10 槽值，
  游标由 0 到 4。严格单区间重放仍有发布次序歧义，保留四项未归属。
  若 START 与完成串行、无挂起和重置，则对应 G 事件 14..17 恰有四次
  other，各与 T 首四次本地装载同序。尚不能把它们逐包命名为 MIC。
* **业务与退出。** 两端正式回调、消费和补零均 0，内容与时延不可判。
  T 98 笔原生装载、归还及收取，均 UNCONFIRMED。另 1 笔派发前取消，
  无原生票号。最终两额度、池、描述符和在途已对账。G 原 A4 检查
  comparable 和 first_event 通过，clean、deltas 和 pending_drained 未通过，
  原 order 失败保留。DOWN 后末笔才返，累计 69，额度 15→16。
  双向 STOP、正常 RELEASE 不通过。前一窗口的隔离检查要求无派发前
  取消和另一故障码，原拒绝见 hi3372-member-exit-review-20261228/sealed-first.log。
  独立核对本轮公开提交 99=98+1、服务故障 -8 和 G 清退，不假设正常释放。
  审核清单 a45e8c873b0fd3a82176d85115b0ea28b01bfa6b5a85ceb928be4db412e213cc，
  18 项离线通过。复读前仍隔离。

#### 独立复读完成，保留故障隔离

工具 2fcdf7803 复读一次，48 对象与两份代码身份均与初次退场逐字节一致。
已释放探针并确认主核运行。故障隔离通过，不允许沿用这次启动。两个清单
分别为 `hi3372-member-events-isolation-20261228`
9adf8cdccf39966c85d21108e12fa946c360a01e971794a9154f891b7a785278 和
`hi3372-member-events-result-20261228`
3f426646c849b279324a82d4d8931ae329ce42d4315ba95bed82d7fea8922ec0。
离线复核在仓库根目录执行，不重开设备。

```sh
F=tools/ws63_audio/hi3372_peer
mark=a45e8c873b0fd3a82176d85115b0ea28b01bfa6b5a85ceb928be4db412e213cc
python3 -I -B "$F/member_exit.py" verify --review-sha256 "$mark"
```

双通道结果见 coupler-rf-evidence.md 的 MEMBER_EVENTS。原始时间表不覆盖
两条晚到的 RF 位置，保留整窗零解。空帧转带载的有界条件结果支持先查
完整性和传输接口。未证明 MIC 是原生错误唯一原因。

### 2026-12-28  AC2_ORDER 独立验算器的输入契约

复核用户报告 SHA-256 `8fd8f446dbf07fde87253af8052f70284c606f5a8a6d02069bf6c4aad5b1c521`。
范围只限 309 发送侧独立验算。保留 RECEIPT T17 的 unique_body=false、
full_equal=null 和 MEMBER_EVENTS 零回调。未由此确定 0x8010、IV、计数器或
AAD 的实际成因。SED 排列只能证明存储结果，尚不能说明硬件如何解释各位。

**静态证据**  位置标签、原始指令、成员与 ELF 绑定及重放命令在
`artifacts/ws63-audio/hi3372-dts-public-abi-20261228/`，清单哈希
`75d41827e3a0c4b8848197cdb9a53ca2da07c88cf3f0911dfb7adc1af206b352`。
以 RX_LABEL ELF 66d34fe5… 和 309 ROM 22d92fbb… 为准。DTS 成功路径
0x341078 → 0x340854 的两个输入分别倒序，0x34088e 返回前对 16 B 倒序。
其后队列、最终强定义 encrypt_done_sm3 和父链回调保持顺序，包装层也照抄。
ROM 0x138ea6 → 0x13858c → 0x138f5a 以八个半字放置，按地址看再次倒序。
原厂回调表示和公开向量用的 MCIPHER 接口表示之间少一次转换是可信的
**接口判断**。备用任务表、其他算法、实际引擎输入及硬件执行结果另计。

**实现**  在 WS63_AUDIO_VENDOR_RECEIPT 诊断编译内，独立验算器共用
rf_import_ac2。只在父链原生任务完成回调内核对消费者、代次、连接、
标签和 16 B 分支，缺证即不签发验算记录。公开 320 B 样例从回调表示
导入并核对，短样例保持 API 表示。退休后 RF_CHECK_TIME 留下路径判定和
逐票计时位图，位 0 对应票 1，计时无效或耗时至少 2000 µs 均置位。
这是额外测量的耗时，与协议交付门槛分别核算。未更改 SED 安装、无线
密钥、nonce、计数器、MIC、安全准入、PCM、调度或故障退出。

**主机**  `artifacts/ws63-audio/hi3372-ac2-format-review-20261228/`
的 routes-test-{gcc,clang}-1.log 均 33/33，test-all.log 1894/1894。
`python3 -B tools/ws63_audio/hi3372_peer/rf_public_vector.py` 校验 17+4 与
320+4 公开向量及两摘要。此项不涉及在线数据。实板分支、RF 同包、
方格接收与两个方向的正式交付仍须分别验收。

**首次构建与修正**  72f818db3 首次构建的
`build-fangge-media-309-ac2-order-20261228-link-failure/build.log`
第 406 行记录 ws63_crypto_task_ac2_delivery_locked 未定义。failed.ninja
显示只有调用者收到开关，已在 component.cmake 的同一诊断分支加入定义者。
第二次在 `hi3372-ac2-format-review-20261228/sdk-abi-failure.log`
仅 done_native_layout 失败。对应 -abi-failure/linked.asm 的 0x27d192
和 0x27d1de 改为调出至 word，导致完成函数内不再能直接核对 +52、+56。
固定四字节读取为内联以保留原审计，未修改审计规则。两套编译器
inline-test-{gcc,clang}.log 各 33/33 通过，两个失败构建均未部署。

**SDK 实际构建**  8109a50ed，目录
`artifacts/ws63-audio/build-fangge-media-309-ac2-order-20261228/`。
复现时使用 driver-command.json 的 argv，仅更换未用的输出目录名。
manifest 665deda248223111ce07739c497c759d2c095168feccea8552038274e0e8b21b。
ELF 306c188903a164ac519adc9278849c67c20f4d076b8875263f54179360b62801。
SDK 签名格式文件 d1ebba3f674b20893a7f234223aa477d8d6d8422299001960f622c6ff625ae78。
FWPKG f61975b3a530e4584efacfbeda4e790b0bb6b50b757c0af18b1abd2d808f04e8。
链接审计原项均通过，linked.asm 0x292b54 调元数据见证，0x293aac 和
0x293d70 均调用 0x29284a。应用 1670208 B，原范围 [0x230000,0x3c8000)
含 960 B FF。独立安装计划 23fcd5fb7ab3c4141359691387575fde5cc2c93695d333babdafc057643b91ce。
9 项离线测试覆盖完整模拟与失败停止。实板另记。SDK 文件格式检查不证明安全启动状态。

### 2026-12-28 AC2_ORDER 单板回读与联合窗口边界

**实板单板已核实。** 250b5b46f 的工具在 23121309 单独执行一次。应用范围
[0x230000,0x3c8000)，写前 04ac8b4c196bc87b07326076fab0b32d1d19cc2db6cd9ec6f56e2ae560b80093。
烧录后 1671168 B 全部相等，含末尾 960 B FF，读回
8452e6c9cd112e0b4db530233ee75766baa103bdc4ffc71187f6db0c3aae7321。
前后 AP1 均运行。独立启动时短样例、320 B 公开样例和回调格式导入均通过，
清理已确认。30 s UART 内无配对、无鉴权和无父链，stage 14 超时，停止和移除
回调均有。此处 PCM 源 0 秒，IQ 0 次，不含在网验收。

证据在 `artifacts/ws63-audio/hi3372-ac2-order-install-20261228/`，19 项清单
0df7eac07c77e2e497aa828aa0160ef278462d2da0e8b3ec9c59ed233c352581。
`hi3372-ac2-order-setup-20261228/install-check.json` 摘要
4deb3fb64c79dd0a16c226330383ac6f04cb3df099ae8ee0138a85ad366ac448。
后续媒体只复核该回执、固件和原件，不再执行写入。旧阶段工具保持严格版本校验。

**联合窗口 AC2_ORDER v7。** 仅一次方格 G 与 309 T，禁止重试。
沿用 MEMBER_EVENTS 方格固件，旧故障隔离记录与本次冷启动空闲检查均为前提。
新差异仅涉及 309 独立验算入口的表示、公开自检和有界计时。正常鉴权、
空口加密、MIC、时隙、方向、计数、2 MHz GFSK、400 ms 先收、320 B/10 ms、
60 ms、原交付目标和 2 ms 门槛不变。名义每端 300 帧，30 s 为观察窗。
E310 同缓冲双路被动一次，RX1 天线、RX2 耦合口，2441 MHz、16 MS/s、
10 MHz、33554432 扫描，按真实覆盖计。只允许冻结的首次观测关联。
判别所需同代、同事件、双方方向、首个候选和有效读回有一项缺证就停止该判别。
保护状态、RF CRC、正式应用逐帧内容、消费、清退分别核验。
旧样本不回放到新会话。主机联测 135 项通过，见 setup 的 joint-4.log。

### AC2_ORDER v7 现场结果，联合媒体 FAIL

8a2faf24e，方格 G / 23121309 T，一轮零重试。原始目录
`artifacts/ws63-audio/hi3372-ac2-order-20261228`，179 项清单
3e5e8a08d584ebc04e5e8af5e83852a1a4ab1d3e0c850ac90974c98e1b487215。
同级 `hi3372-ac2-order-setup-20261228` 为计划与回执，清单
d4cb233c23f740acdf446de5108d4e367abfd607597a1c0f04ae9027554146cd。
G 的 isolate.json 含所有者清点首行，外层 jq 首次解析失败。原始 g-isolate
回执 exit=0，核过其摘要后从第 2 行解析，未再次启动。两端实装身份和
G 的 48 项启动前、退场后读回已核。复算命令如下，预期退出 1。

```sh
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
python3 -B tools/ws63_audio/hi3372_peer/media_observe.py decode artifacts/ws63-audio/hi3372-ac2-order-20261228
```

原始解码 `hi3372-ac2-order-result-20261228/raw-decode.json`，摘要
a2176242cf3ff440031177e94675b13ce170d260e25d548119d11528e077ff98。
window_verified 为真。原判据保留 order 失败。0x61、0x62 均状态 0，
组 8、成员 0x00a2、父连接和代次各 1，双向路径、START 应答与反向启动
可见。G 的 8 个先收点均稳定，6 个间隔可用，4 次 other，没有观察到
合格非空；无证据将 G 的 other 表述成 T 的 0x8010。

| 同代指标 | 方格 G | WS63 T |
|---|---:|---:|
| 首末生成间隔 | 868955 µs | 969764 µs |
| 源开启至关闭 / 首次生成至观测停止 | 883423 µs（开启至关闭） | 986872 µs（首次至观测停止） |
| 生成 / 接受 / 本地拒绝 | 88 / 88 / 0 | 98 / 96 / 2 |
| 正式有效回调 / 数字消费 / 补零 | 0 / 0 / 0 | 0 / 0 / 0 |

T 的 RXPD 共 134，合格 44 均为空。拒收的 90 个里，长度 0 的 15 个
0x8001、1 个 0xa000，长度 324 的 69 个 0x8010、5 个 0x8008。以上均
为掩码签名。6 次非空标签配对只限同板。RX_SERVICE.seen=0，未进入
Host 准入，无法归因于 Host 迟到。1003262 µs 未收有效媒体触发 -8。
独立验算 dts_delivery=1，over2ms_mask=2689（票 1、8、10、12 未满足
本地计时条件）。不能从此掩码推断空口身份、2 次提交拒绝原因或 MIC。

T 初次故障尚有 1 笔占用，最终 96 笔原生退休、96 笔 UNCONFIRMED，
credit=2，TXPD、缓冲、公开 TX/RX 和 RX 绑定归零。G 88 次完成可见，
活动成员配平 87，末笔 DOWN 先到，事后全局 credit 为 16，成员快照
不可用。清退只记录故障隔离，正常 STOP/RELEASE、重启及端到端时延
均未通过。没有有效交付，不能用零内容错或零补零判定 PCM 通过。

### 方格 bmic 经父表再进入安装接口的表示核对

用户新报告 SHA256 5ab27cc107ceb49852a36b8b174750effeb27ce5d3395f74c477231223be4f14。
采用报告的接口线索，根因结论等待受保护的跨端试验。

* **直接程序证据**　签名 bmic 79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36
  的 0x54c6c 调用 0x54ac4。该 218 B 例程偏移 0x38004，摘要 ba212c05…。
  对照 12 月 13 日 ENVELOPE 及 16 日 SELECT 两次实读的 ROM 代码和
  bt_rom.sym。用 BiSheng 反汇编逐条跟踪位置标记，未读运行中的会话材料。
  0x54b8c、0x54b98 使用不同形参区，0x970b8 的两项算法分派均到
  0x97170。后续 0x3ebc4 的直接存储是另一组字段，不能据此排除其他
  间接配置。复用前次 309 数据表示核查，再从本次 ELF 和 AP1 应用读回
  复核分派表。两端表步长分别为 228 B、196 B，不能交换私有偏移。
* **独立实板旁证**　MEMBER_EVENTS 的 ELF ca7f32a8…，member_state
  0x7005ebec 的 orshf 以普通状态 2 和原因 16 得到 0x1002。
  observed-3372/native-member.bin 的 +36、+52 和 native-member-hci.bin
  的 +276 一致。这项仅校验打包顺序。
* **软件接口结论**　方格为子链准备的 16 字节输入按父表地址升序交给
  setter。setter 在目的表按逆序放置。8 字节参数的准备和写入均保持
  地址次序。旧 309 使用父回调的原表示交给同一类 setter，并采用子链
  自身的同步字。两条安装约定有差异。此前 IV_LAST 只改顺序，早期
  PARENT_IV 也没有验证本次提出的完整接口组合，旧结果均保留。
* **实板范围**　AC2_ORDER 的 link_setup 显示 G 的 same_installed_input
  和 T 的子链关系。G 有 7 个有效选择器采样，缺一阶段，不能表述为全程
  已覆盖。可见值支持本次 AES 选择，不能把 HCI 策略 2 直接当 setter 行号。
  观察到的 BN、FT、基准和角色字段不足以证明同一空口帧的有效输入完全
  一致。H=0 与 324 B 也不足以确定封装分工。未取得同包 MIC 结果。
* **设计决定**　后续只允许固定方格、首个新鉴权父代和单个子链，在应用
  数据进入前证明原厂格式适用，排除父子保护上下文相同，拒绝同代再次
  安装，保持完整性保护、计数和原生退休。回调输入保持不可变，不读取
  运行中的密钥槽。旧抓包与新会话无对应关系。普通 WS63 路径不采用
  专用表示。即使互通成功，也不据此认定通用标准行为或原厂缺陷。

证据目录 `artifacts/ws63-audio/hi3372-bmic-input-review-20261228`，
清单 585eddebaf93d6737039350bf21c06831936fc1a4408c07e42b8db9387c97658。
首个乱序插入的模拟夹具暴露按字典插入顺序处理，改为按 PC 顺序并用
不重叠位置复核。固定程序输出逐字节不变，主机 38 项通过。无新设备读写。

### BMIC_INPUT 的隔离实现及主机门槛

承接 18541312a 的软件参数位置核对。仅在固定的方格 G 和 23121309 T
实验编译启用 `--vendor-bmic-input`，不发布为标准协商能力，不提供运行时
切换、失败回退、外部输入或导出接口。只用既有认证任务回调与原厂 Controller
setter。默认 WS63、AC1 及历史 PARENT_IV 入口仍独立。诊断 RF 验算器按
原安装约定设计，不能用于本候选，编译期排斥，旧 IQ 不复用。

仅允许首代、首成员、正常 AC2 任务所有者、受保护父链和不同的子同步字。
一次安装前确认父表来源及受保护状态，统一在同一 owner 锁内完成。若同一
保护输入可能重复或来源不明，拒绝且不写子表。一次性使用权在首次写前
消耗，安装后读回不符仍按原流程隔离。临时调用参数定长、调用返回即擦除，
仅输出退休后的阶段统计，不读设备密钥表。保留 309 原地址保护、计数器、
MIC、调度、缓存、r1、验收和停止策略。此配置只供单次合成 PCM 互通，
不能作为生产密钥派生或多成员复用方案。

`artifacts/ws63-audio/hi3372-bmic-input-host-20261228/` 中 GCC 全部
1909/1909，Clang 地址、未定义行为及泄漏检测子集 33/33，
构建入口和位置复核 20/20。首个沙箱内 Clang 运行因 LeakSanitizer 与 ptrace
冲突退出，已保留 tests-clang.log；同一批二进制在允许的本机环境重跑成功，
见 tests-clang-sanitized.log。15 项新测试走正式 C 所有者，使用公开位置
标记和模拟的任务来源、ROM 写入、SED 与连接状态。尚未判设备互通通过。

### 2026-12-28 AC2_ORDER 故障后隔离，兼容候选前置检查

代码基点 `12601387d`，未重跑媒体。原始 AC2_ORDER 两端回调仍为零，方格受理 88 次，
成员可见结算 87 次，最后一次只见全局变化，成员尾部与全部引用未证。309 返回 96 次、
最终原生 credit 2，所查引用与 watch 已退场，不能外推所有 Host 引用。正常 RELEASE 仍为 FAIL。

实板只读复核使用原方格 HSLink。同一版应用、控制器代码各 72 B 及 48 个公开对象
与原退场点逐字节相同，OpenOCD 结束确认主核运行。两时点一致未证明期间连续不变，
保持故障隔离，不复用旧启动。后续只允许从独立冷启动建立新父链。
存档根 `artifacts/ws63-audio`，审查表 `hi3372-ac2-order-exit-review-20261228/SHA256SUMS`
的 SHA-256 为 `e49b5be1e8933ebcaf1c1f4d198c6ead0c7f9ff4ef394f2a4304da400d6815a8`，
实读 `hi3372-ac2-order-isolation-20261228/SHA256SUMS` 为
`45c9ff99dd727a164f4f6edb41bd315e04026d64c54ddcbbc832ca704208f61e`。
将 mark 设为审查表摘要，按工具 README 的 verify 复算。两个 test_ac2_order 脚本
共 20 个离线检查通过，覆盖首次差异停止、重复拒绝及原始故障分账。

### 2026-12-28 BMIC_INPUT 309 单次实装冻结

源码 `12601387d`，SDK 输出 `artifacts/ws63-audio/build-fangge-media-309-bmic-input-20261228`，
原始命令见 driver-command.json，完整构建日志在同级 hi3372-bmic-input-host-20261228。
47 项链接检查通过。签名镜像 SHA-256
`d801496824131d93961e75bb824e7a50ad63ef517b007179cd9b1b93ea91defc`，
包 `eb2bd3d26e625eb6a801ebca9947fce9ffea9a2247d4285c120d3584c1f4312a`。
复用原 nRESET 和串口事务。应用 [0x230000, 0x3c7000)，签名长度 1665536，
余下 1536 字节应为 FF。前后 AP1 比较 [0x230000, 0x3c8000)，均需两次运行状态，
旧最后一页 4096 B 必须保持不变。原始计划
`hi3372-bmic-input-install-20261228/plan.json` 摘要
`08a74cab8b91508f9c89bddc8f363c3ab0bd5938ee0b76cd45813f27efe5d5b3`。
安装一次、零重试。无 G 连接的首次启动要求广播停止和移除回调、stage 14 父等待超时及无外来活动。
本步骤不启动媒体。公开向量沿用 AC2_ORDER 已验证记录，本镜像不提供 RF 离线验算器。
6 项新部署边界测试与 3 项原串口测试通过，实装另记。

### 2026-12-28 BMIC_INPUT 实装通过，单轮双端证据冻结

`c2cfd3245` 执行。先确认原 AP1 全区 1671168 B 与 AC2_ORDER 实装逐字节相同。
一次 nRESET 串口写入后，首次启动套件回读 03030302，广播移除成功，未连接、未配对，
父等待按独立启动预期在 stage 14 超时。AP1 再读全区，签名、填充和原末页全部一致，
主核读前读后均运行。新应用区 SHA-256 `e2c6d253badeaec33aa02706b49a22a4b267d7195744e0b0b6a4cc7612948549`，
原较大范围读回 `d4a94f38850c724581cd7ff0956355533bfaaccbf64d61d45c3c71efd5385aa0`。
19 项原件见 `artifacts/ws63-audio/hi3372-bmic-input-install-20261228`，
SHA256SUMS 摘要 `aab0321568907debb12acf928ccae2b02ace3f16fc842777ecff321d9cb80ac6`。
独立复核 `hi3372-bmic-input-setup-20261228/install-check.json` SHA-256
`ba6993fba7e96f61ea8a618b78daa87046388781c1f03d5346bbf488d2a01364`。

本轮 `hi3372-bmic-input-20261228/plan.json` SHA-256 为
`7e00b0781cf07096694ca4dab2cf44731ed0414cef3264577558f33c4003aeed`。
先让同版方格独立冷启动，确认 T 已停、双端空闲及方格原应用状态。然后仅一次
方格 G、23121309 T 正常会话，零重试。两端各 300 帧目标，320 B / 10 ms，
方格先收 400 ms，缓存 60 ms。30 秒为观察窗口，实际产生首末帧另计。
两端握手记录绑定于同一 309 在线广播和 G 启动，检查原生带载机会、拒绝类别、接收回调逐帧内容、
数字消费、停止、正常 RELEASE 及余量。保持原加密、MIC、时隙、时钟和队列判据。
缺少有载时不能宣称错误消失。无新 IQ、无旧会话验算，不据此判定线上 MIC 或 B4、标准互通及持续性能。
原 AC2_ORDER 的代码与输入单独封存。95 项原操作及部署回归和 5 项新窗口主机检查通过。

### 2026-12-28 双向有载、正常清退和原始观察故障

`2c905d304` 的方格 G / 309 T 实板仅一轮。两板退出码均为零，309 只启动
一次。原观察命令在采集方格退场快照前报 T parent retirement unproven，
保留 `media-abort.json` 和 setup/retired.log。此处的原窗口判据仍是 FAIL。
故障路径先报告 QUERY_RESPONDER_END，随后报告 PARENT_AUTH_RETIRED，
`media_observe.quiet_t` 只接受该顺序。正常路径则由
`audio_control.c:3671–3717` 先退休父链并输出 END，再置 stage 98，
`:1065–1079,2700` 下一轮才输出 QUERY_RESPONDER_END。
本轮 UART 行 147、160、809、825–826、828、844、852 分别覆盖通道清退、
父链断开、兼容安装见证、材料及认证退休、LLCP 销毁、控制完成和查询汇总。
309 受保护父代 1、ACB 0、IOB 1，组 8、方格本地成员 0x00a2。
本地标识分别验证，没有把两端编号当同一序号。

用 bmic_exit.py 固定原计划和原失败摘要，检查 11 条正常退出记录、两端运行时长、
握手、签名和退出回执，才读取仍未执行的原 48 项方格状态。只有这一次退场采集。
两份代码见证匹配，主核恢复，方格对应父链已断开。原结果保持
`failed_window=true, confirmed=false`。补读未重启、未重连、未追加 RF。
`python3 -I -B tools/ws63_audio/hi3372_peer/bmic_exit.py verify`
可离线复核。4 项主机用例覆盖原 FAIL、记录缺失、重复、顺序、归属、未退休及快照。

原始目录均在 `artifacts/ws63-audio`，`hi3372-bmic-input-20261228` 的
SHA256SUMS 摘要为 `60f37cf4c8d0041c3b380bce7707e4983a7fe5b66e91a0ff78a514d3232eac10`，
`hi3372-bmic-input-setup-20261228` 为
`6ca300dd60765528cea07d878cd32bba92fe789d0bbd621c86cc4b1604be26a3`，
方格退场 `observed-3372/result.json` 为
`50d3ef70b36ea5bcc6fc4fe6d552b4d5e41b5dbbe27545f1033cbe847796e9e2`。
按原始状态独立解析，两端均出现正式有效回调及实际数字消费。方格→309 为 253/300，
309→方格为 264/300，未通过交付率和无补零判据。独立分层对账另列。

### 2026-12-28 兼容安装回执的解释修订

保留 hi3372-bmic-input-result-20261228/layers-first.json。旧版
iob_control_evidence.link_setup_observation 以默认路径解释本地匹配标志，
对 12601387d 的独立兼容构建误报 observed_different_relation。
回放时先锁定固件及事务，再要求唯一 BMIC_INPUT_RETIRED、父代次、子代次、
ACB/IOB 和安装、检查、退休结果一致，拒绝相互冲突的旧标记。
layers-bound.json 记录同类安装关系，仅覆盖实际观测点。
未独立观测引擎最终输入、空口或 MIC。该修订不改变任何收帧、交付、退场或总判据。

在仓库根目录以 PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
运行 `python3 -B -m unittest test_bmic_exit test_bmic_window test_iob_control_evidence`。
45 项通过，AC2_ORDER 旧故障隔离回执逐字节一致。没有新增实板轮次。

### 2026-12-28 同一 BMIC_INPUT 窗口的正式回调、消费与资源对账

结论为原厂兼容双向数字 PCM 有效交付已实测，**整轮 FAIL**。原观察器失败保留。
代码 12601387d，实装 c2cfd3245，窗口 2c905d304，退场复核 d0ef5013d，
安装回执修正 f02662e71。仅上述一次实板窗口，未重开 AC2_ORDER 或 BMIC_INPUT。
先对 144 项原件和 30 项准备文件重新核验，再从选定启动 UART 和方格原始数据解析。
同一成员两向路径、START、正常 STOP、RELEASE、两向路径移除与成员清退有独立证据。
未试同通道再次 START。

| 方向 | 实际源区间 | 正式有效回调 | 内容错／重复 | 数字消费 | 补零 | 尾帧取消 |
|---|---|---|---|---|---|---|
| 方格 G → 309 T | 源起止 3,000,119 µs，首末生成 2,988,335 µs | 253/300，84.33% | 0／0 | 253，80,960 B | 46 | 0 |
| 309 T → 方格 G | 首生成至观察停止 2,998,277 µs，首末生成 2,988,312 µs | 264/300，88.00% | 0／0 | 264，84,480 B | 36 | 0 |

两端源各生成并接受 300 帧，观察窗约 30 s。分母取受理总数，未扣尾帧或未知项。
时钟无跨端校准。T 的 69,786 µs 为本地记录最大值，253 次消费均无跨端时延认证。
G 的 peak_late_us=8223、T 的 STOP_TAIL.tardiness_max_us=9237 分别按各自边界解释。
消费不保证达到端到端期限。没有用局部最大值或短窗判断长测可靠性。

**T 直接证据**。364 个 RX 描述符，56 个合格空、253 个合格非空。
39 个 0x8001 读长 0，14 个 0x8008 读长 324，2 个 0xa000 分别读长 324 与 0。
错误描述符的读数不能确认为实际空口长度。合格非空均从原始 324 到 320，
原生入队、固定池释放、周期交付、正式内容验证和消费均 253。
AC2_ORDER 的非空 74 次中曾有 69 次 0x8010，本轮 268 次非空读数中为 0。
前后源时长不同。结果支持固定镜像的联合安装兼容选择。不能独立量化其中
每个输入的作用，不能确定 0x8010 的充分必要条件或断言引擎内部实现。
本轮 E310 新采样 0，独立 CRC 解码、唯一关联和独立 MIC 验证均未执行。

**序号与推断**。首末合格非空 E52–351 的 300 个位置有 47 个拒收，
分别为 32 个 0x8001、14 个 0x8008、1 个 0xa000。只有源帧 0、2、4、5
分别对应 E52、54、56、57 有直接回调样本。其它源序号在 CSV 仅按固定偏差
给出条件列。T 在 12,186,668 µs 接受 STOP，正常排空 4/4，无到期或取消。
以末帧 due=12,217,758 µs 回推，E350 的空槽 due=12,207,758 µs，已在排空期。
audio_core.c 的排空分支空槽推进但不造零，符合 47 个缺口、46 次补零和
1 次空推进的账面差异。无该槽独立决策样本，这一点仍为推断。

**反向交叉核对**。T 票据 1–300 对应实际编程事件 E14–313。G 实收与消费位图一致，
每个已收 ramp 都有实测 DLI 序号 ramp+14，首条 A4 的 DLI 长度 324、有效长度 320。
未用不同设备的时钟、局部代次相等或近邻时间配对。T 在 31 个 0x8001 和
E282 的 0xa000 上均晚一事件归还，G 对应内容均缺失。另 4 个缺失位在
E36、196、210、292，均同事件归还。13 个区间内 0x8008 的反向帧均有效。
看到前一笔为链头的 32 个事件，实际反向有效 28 个。链头、退休和实际发射分开看。
两笔同事件归还共 31 组，时钟相等不能证明同一次函数调用。继续查 T 的
首次清退检查、截止与收后应答条件。未给原始位指派未经验证的无线含义。

T 300 笔编程、归还、Host 领取各 300，UNCONFIRMED 300，credit 回到 2，
TXPD、缓冲、队列和活动绑定归零。方格最后一笔 pending 1→0，credit 15→16，
DOWN 仍为 0、16。没有将资源退休计成空口成功。

复现见 tools/ws63_audio/hi3372_peer/README.md 的双向正式交付证据。
duplex_events.py 从原始输入两次重放结果一致。111 项主机回归通过。独立实现对
364 行、每行 12 个可比字段均一致。结果目录
`artifacts/ws63-audio/hi3372-bmic-input-result-20261228/` 共 20 项，
SHA256SUMS 摘要 `1ed11b6cd03091b98479ee0e5b2a430108171e28aaf7556d237e0fb3a778789a`。
paired.json 与 events.csv 为正式输出，independent/ 为独立复核留存。

### 2026-12-28 接收端正式内容位图，仅主机验证

上次 253 个 T 回调只有四个源序号样本。本次限显式 BMIC_INPUT、QUERY_MEDIA、
RX_GUARD、鉴权模式的 T 端 320 B、10 ms、3 s 单次诊断，沿用正式 PCM
端点。收到不匹配的代次、状态、长度、样本内容或过旧历史时不登记。
任务上下文校验结束后更新一个 68 B 记录，不读新时钟，不逐帧打印。
报告使用原退休副本，正常和故障路径只输出一次 QUERY_RX_MAP。
普通安全模式、原厂以外的 RX_GUARD 和非本配置不输出。

map 为 75 位十六进制，最右位是内容帧 0。有效不同内容帧数、窗内重复数
dup 和窗外数 outside 之和应等于通过既有检查的 rx。reorder 统计首次出现
但落后当前最高序号的帧。首个窗内回调确定本地序号减内容序号的模 65536
基准 base。空图无基准。changes 统计基准确定后相对偏离，at 从 1 开始，
seq 和 frame 对应该次首例。基准本身不能证明首帧起点正确。不能把本地
SDU 号、对端 DLI PSN、射频身份或消费状态视为相同。缺记录不得回填旧实验。

使用独立目录，GCC 或 Clang 分别配置并运行以下主机测试。

```sh
d=$(mktemp -d)
CC=clang cmake -S src/application/ws63/ws63_audio -B "$d" -G Ninja -DCMAKE_BUILD_TYPE=Debug -DAUDIO_SANITIZERS=ON
cmake --build "$d" --target test_query_rx_map test_pcm_endpoint test_query_endpoint test_query_rx_guard
ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir "$d" -R '^query_media_callback_map_|^public_pcm_endpoint$|^query_media_endpoint_cancel$|^query_media_rx_native_guard$' --output-on-failure
```

GCC Debug 及 Clang ASan/UBSan 各 17/17。14 项使用真实周期识别、组装、
公开核心与端点的生成内容用例，含模回绕、缺首中末、计数跳变、乱序、内容互换、
重复、窗外、错误内容和两种故障。时钟、传输和硬件为夹具。
七种非目标主机端点对象逐字节相同。记录
`artifacts/ws63-audio/hi3372-callback-map-host-20261228`，清单
`9f34033ead5dd1bba0db7a2eb1340ee737e600308db53eb0568fc30274289173`。
本次未部署、无新源或 RF。SDK 链接、真实退场输出和运行内存另查。

### 2026-12-28　区分首次在途时钟与实际退休

上一轮 T→G 有 32 笔跨到下一事件才归还，方格均未正式收到对应帧。
另有 4 笔在本事件退休仍未交付。关联本身未证明发射或 ACK。
在 b3f488fb0 的回调位图后，给原始 12 词退休记录增加单独的 16 位首样。
仅记录原厂 flush 读取时钟时仍在途且已 armed 的票据，不读第二次时钟，
不追踪队列指针，不改变调度、超时、原生输入或运行中打印。最多两笔并存。
首次身份或基准不成立，后续不能补为有效。额外固定 600 B，退场后输出。
该入口早于原厂队列遍历，即使采到首样也不能证明该票据被遍历或发射。

拟区分本事件截止前已见时钟、下个事件才见、以及本事件到期仍未归还。
分别对照原生首个链头、实际退休、方格正式接收与 309 回调位图。
不把其中任何一项当作空口结果，不能用本轮拓宽口径修改旧轮。
工具命令见 tools/ws63_audio/hi3372_peer/README.md。
主机证据在 artifacts/ws63-audio/hi3372-bmic-timing-host-20261228，
GCC 1924/1924、Clang ASan/UBSan 18/18、Python 116/116。
旧 BMIC_INPUT 的 paired.json 和 events.csv 逐字节复现。尚无本候选实板结论。

### 2026-12-28　冻结 BMIC_TIMING 诊断

方格 G 原签名镜像及 309 T 原厂兼容保护配置不变。d9c4fd5af 仅增加首个在途
时钟观测与 b3f488fb0 的接收位图。与 12601387d 的驱动参数相比只有候选名和
`--vendor-flush-first`。固件清单 1518 项、链接检查 47/47 通过。
`artifacts/ws63-audio/build-fangge-media-309-bmic-timing-20261228/`
的 ELF、签名应用和 FWPKG SHA-256 分别为

```
7cdff76585cc21cda67ac705c469d70b5a56bea88ffbef0c130d16cab74a8fb9
961a2921a18d3dfa89ec3c67152f1747430909e7f8b3d5f7b0456a84668c3d73
c755813f0caccbc42b498f5f7ad9285057c9f8debd021f74c567b7032763631a
```

固件清单总摘要 258ff0527bcb2a660593e65402c50b5b16363bba6d7e8fd5018ea1363a2a3a74。
主机核查目录清单 1545ba0725c48f72db93bba5bed354999b500c7702fd00e51325adb5fd69e7ec。
编译器报告 flush 钩子单函数栈 32→48 B，退场时 tx_retire_report 208 B。
不能用单个栈帧代替 Host 整条调用链或实测水位。

先锁定上一轮受保护双向会话及正常资源回收证据，不依据原观察器退出码。
一次写入 309 [0x230000,0x3c7000)，有效 1666816 B，填充 256 B。
前后逐字节比较至 0x3c8000，保留尾页。首次独立启动只验部署与退出。
另设一次双端观察，方格 G 先收 400 ms，309 T，320 B/10 ms，每端 300 帧，
60 ms 缓存，原相位、2 ms 门槛、时隙、credit 与安全策略，观察 30 s。
不采 IQ。不重开 v8，不追加失败重试。按两端真实启动、退场、内容、位图及
实际计数分别判定。任何数据缺口均不补成成功，保留 99.9% 及 M0～M5。
离线 27 项部署和回放测试通过，旧应用与双向逐事件表均逐字节复现。

7611f9f86 的 preimage 首次预检在 guard 处中止。未创建 preimage309，
没有运行 AP1、复位、写入或开始媒体。原输出和两个版本的差异记录在
hi3372-bmic-timing-setup-20261228/preflight-legacy-pin/，
清单摘要 24059e30461f6a9020511d081a7f47a720b64caa77026b3881ad22159ca93745。
部署器校验值仍绑定 c2cfd3245，2c905d304 仅更新了 observe_309.py 的固定哈希行。
修正为同时在生成计划和接触设备前校验原观察器、部署器及底层依赖，
11 个离线用例通过。新旧计划只差操作工具身份，无镜像、范围或试验条件变化。

**必须保留的错误包部署 FAIL**。b3950a613 的实际执行在取 flash_record 时漏传
目标，使用旧默认值。计划 def294ba… 虽为新候选，烧录器实际收到 1665536 B 的
d8014968…（原有的 BMIC_INPUT 应用），同板同写入范围。该操作已实际使用一次
nRESET 和写入，不能当成零操作。工具记录下载完成，旧应用单独冷启并停播、
移除广播，无连接、无线协议窗口或 IQ。终态校验报 wrong or missing profile，
没有自动重试，未进行原计划的新图回读。原始目录
`hi3372-bmic-timing-install-20261228`、`hi3372-bmic-timing-setup-20261228`
清单分别为 15d9d5fac747e8390760fd7b43f430c89f9eaaf6a3a78da48e067c693afdbbcb
与 1abf6487d0cceec893d258e8577f6e30af6006c0630a4d38991f6648319ab08c。
前读整区与旧回读一致。preimage.json 头部含两行占用记录，独立规范副本
preimage-bound.json 已从原始 AP1 记录精确重建。

修正部署器后使用新的 timing-bound 记录目录。移除命令与元数据的隐式目标，
调用传输器前独立比对计划、板号、端口、镜像、FWPKG 内容及路径、范围和本轮
真实前像回执。包括真实命令构造到模拟传输边界的 29 项主机测例通过。
单独先只读确认旧应用整区，失败则不写。候选、写入边界、方格固件与媒体轮数
不变，真正写入和回读成功后才允许首次 timing 媒体实验。

### 2026-12-28 309 timing-bound 实装和配对前检查

实板只涉及 23121309。部署器 `2fbf71858`，应用 `d9c4fd5af`。
`artifacts/ws63-audio/hi3372-bmic-timing-bound-install-20261228/` 中的
preimage309/application.bin 与错误写入前以及上一轮 v8 读回逐字节一致，
SHA-256 d4a94f38850c724581cd7ff0956355533bfaaccbf64d61d45c3c71efd5385aa0。
新的 `flash309/metadata.json` 记录实际选中的包，`flash309/flash.log`
列出的应用与离线 `hi3372-bmic-timing-bound-setup-20261228/transfer-bound.json` 相符。
FWPKG c755813f0caccbc42b498f5f7ad9285057c9f8debd021f74c567b7032763631a，
签名应用 961a2921a18d3dfa89ec3c67152f1747430909e7f8b3d5f7b0456a84668c3d73。
应用 [0x230000,0x3c7000) 共 1666816 字节和 256 字节 FF。冷启动无连接，
广播停止、移除各完成。独立 AP1 复读至 0x3c8000，1671168 字节完整匹配，
两次读前后 CPU 均 running，最后 4096 字节未变，整区哈希
bb48703504e181651f37799e670c6f76d129a0503a3b8feb67a3954d2387d7ab。
19 项清单 SHA-256 44260fe4e65379e5f74be050578a8dee1e4b4f53623d54cf81da18880af5ed57。
`python3 -I -B tools/ws63_audio/hi3372_peer/bmic_install.py check --timing-bound`
输出 37554109dd645a4ff6f428ad988defe3e078ba50860b634f2c363f6e565ed62c。

v9 复用方格应用与 300 帧双向配置。仅新增 309 退休后的回调位图和首个在途时钟记录，
离线读取器见 9a6b2abd7。主机测试 167 项通过，v8 退场回执、统计和 364 个事件
逐字节一致。只在 v9 正常状态 98 使用已验证的有序清退检查。其余故障保留原门槛。
v9 仅作诊断，检查每票的首次时钟相对期限、实际回收所在事件与对端内容编号的关联。
完整性认证、发送成功、射频方向和跨端时延不能由该观测单独证明。沿用前述一轮，
两端窗口未执行前无新媒体结果，不追加 RF。

### 2026-12-28 timing v9 受保护的正式回调和首次清退时钟

**结果。** 8ace21d9c 冻结并执行唯一窗口，未重试。方格 Hi3372 G
（37b3b44b…，原厂 bmic 79ff4ed4…）和接耦合器的 WS63 23121309 T，
T 源码 d9c4fd5af、固件和读回见上一节。v8 是独立的前一轮。
原厂 B0/B2，G 先收 400 ms、双向 16 kHz 单声道 16 bit、320 B / 10 ms、
60 ms 接收目标、2 MHz、原安全与调度配置。没有新增 IQ，独立解码和关联包数为 0。
观察 30.009831 s。以本端时间计算，G 源期 3.000309 s，首末生成跨
2.988544 s，T 首帧至观察到停止为 2.998584 s，首末生成跨 2.988563 s。

|方向|提交受理|有效正式回调|有效消费|有效回调/消费字节|补零|STOP 取消|错误/重复|
|---|---:|---:|---:|---:|---:|---:|---:|
|方格 → 309|300|255 (85.00%)|255|81600 / 81600|43|0|0 / 0|
|309 → 方格|300|266 (88.67%)|265|85120 / 84800|35|0|0 / 0|

实板确认同一受保护成员 0xa2，双向路径、START、STOP、RELEASE，方格成员
额度从 16 到收尾 15+1 再到 16+0，回收 300。T 的已交付尾帧排空 3/3，
300 提交、装载、安全返回和收取，2/2 可用，队列、TXPD 和借用缓冲均清。
300 条发送结果保持 UNCONFIRMED。两端均已断链且探针和串口无占用。
T 本地驻留峰值 63093 µs，校准通过帧为 0。原判据中两端 callbacks、
consumption 均为 false。窗口记录有效，诊断 media_pass 为空，交付率 **FAIL**。
不推断 100 ms 达标，不代表重启、恢复、标准 0x0022、B4 或第三方认证。

**接收和时钟。** 309 有 363 项，54 个正常空帧、255 个正常非空和 54 个错误。
268 个原始长度 324 的接收中 0 个 0x8010，13 个 0x8008。另 41 个
0x8001 原始长度 0。与 v8 一起支持按固定版本对齐安装输入能恢复双向业务，
没有分离两个安装变量，不能据此证明单项是唯一原因或将某错误位解释为 MIC。
T 回调位图 300 位，偏移 52，无变化。255 个内容号与干净非空描述符、
原生入队、交付、回调和消费闭合，没有 Host 准入、派发丢弃。E52–351 中
回调位图缺 45 个，固定轴对应 32 个 0x8001、13 个 0x8008。缺口不直接等同
空口丢包。43 次补零与缺口差 2，最后三帧排空前的 E347、348 为空缺。
audio_core.c 的 sink_poll 在排空期遇到空槽直接推进，不产生补零。该行为与差额
相容，缺逐次补零决策记录，不能把两个位置写成实测跳过。

反向 266 条方格接收的 DLI PSN 与内容号之差全部为 14，与 T 票据和本地
E14–313 逐一吻合，不直接比较两端 epoch。接纳后仅内容号 180（票据 181，
PSN 194）未消费。方格 ICB delivered=266、refused=0，late=1、cancelled=0。
peer_local_audio.c 的 consume 对该情况要求迟到至少一周期，实测全局峰值
13735 µs，无该帧独立时间戳。不能把全局峰值直接赋给 180 号。

|T 装载时同组的接收|票数|G 正式收到|G 实际消费|
|---|---:|---:|---:|
|0x8001 / 0|34|0|0|
|0x8008 / 324|12|12|12|
|正常非空|221|221|220|
|正常空帧|33|33|33|

原调用点在遍历前读取时钟，记录当时所有在途项。300 项无溢出或缺样。
34 项首次调整时钟在本组 +3/+4 tick，相对本地期限 −15/−14 tick，
全部晚一组安全归还且原始桶 raw88。其余 266 项 +26…+29 tick，
均在本组归还且 G 有回调。单位 125 µs，仅比较本地事件轴，不是实际空口时刻。
34 个后继项读到前一笔头地址，末次与后继首次时钟同值，其中 33 个仍被 G 消费，
唯一例外是连续的 E31、32。不能把头地址、时钟相同或晚一组归还写成 ACK、
同次遍历、实际发送或未发射。重点查 T 在未收先发包时的应答机会，
不改队列、credit 或强制提前归还。

**额外复核。** member_history 中 25 个完整相邻区间覆盖 242 个事件，逐区间
比较 G 的 bit0 与 T 的 0x8001 计数、G 的 clean_nonempty 与有效 PSN 计数，
均相等，合计 28 和 204。排除 7 个事件账不齐、1 个统计窗口切换、1 个
跨事件非稳定读点。不能由区间合计推出 G 逐包状态。

**探索性发现及独立复核范围。** 在 v8 和 v9 的全部本地事件中扫描间隔 1…123，
0x8001 在相隔 41 组的配对数最多，分别为 22/34、28/37。分母为该签名位置中
仍有后续第 41 组的次数。允许同一事件参与不同配对，未估计独立概率。
在追加查看旧数据的此项统计前，固定复核范围为所有更早的已封存方格 G／309 T
正常 IOB 记录，要求有完整 RX_EVENT_TRACK、唯一启动和 10 ms 周期，列出排除原因。
比较间隔 40/41/42 和所有 1…82 的配对数、前项数及完整机会数；异构镜像、
采样长短和旧失败分列。不能将间隔峰值解释为已确定的干扰源或固定射频信道。

**复现。** 运行 tools/ws63_audio/hi3372_peer/README.md 的 timing 只读复算。
170 个主机工具测例通过。两份 v8 输出与封存逐字节一致。以下均在
`artifacts/ws63-audio/`，列出各自 SHA256SUMS 的 SHA-256。

* `hi3372-bmic-timing-bound-setup-20261228/`（40 项）
  d1d5907673e3708eec7a842f3ec5aaacdce037a9123bbc9fdc07853f40ce84b2。
* `hi3372-bmic-timing-20261228/`（143 项）8b9eb7036f62e91201b4013be42a38bde0d6b42a838a4192dbb36947068b9ec8。
  observe/23121309.uart.bin 及 observed-3372/ 原始快照，plan.json 绑定两端。
* `hi3372-bmic-timing-result-20261228/`（20 项）
  1e3b85a6ea9d9c484301c9cc4a19bea17c5772fa49f73952188ce4636be3645d。
  layers.json、paired.json、events.csv、lag-*.json、controller-tests.log。
  独立复算仅解码原 UART 和方格公开对象，使用
  `python3 -I -B artifacts/ws63-audio/hi3372-bmic-timing-result-20261228/independent/compare.py`
  可核对两种实现的 363 行及 300 笔。不要在封存目录重写输出。

### 2026-12-28 固定间隔的历史复核

按 1c036a268 冻结的观察方法复核 140 个目录。排除 90 个无顶层封存清单、
10 个无事件轨迹、2 个无法将故障隔离到下一事件（rx-reject、sed-stamp）、
1 个不足 42 组（txpd-sed）。37 份可用，含用于提出假设的两份，未重启设备。
旧试验可能曾故障退出，此处只验证本地 RX 轨迹，不改变任何历史结论。
以签名应用和 FWPKG 的实际哈希回查本机构建，按 vendor_b2_map_version 分层。
它是本机选择策略，不证明所有 G 和 T 实际使用相同信道。

|分组|窗口 / 事件|间隔 40|间隔 41|间隔 42|41 同为峰值 / 独占峰值|
|---|---:|---:|---:|---:|---:|
|提出假设的 v8 与 v9|2 / 727|2/72|50/71|2/71|2 / 2|
|更早、B2 策略 1|24 / 3135|11/265|180/263|18/260|24 / 22|
|更早、未用该策略|11 / 1464|241/406|239/399|226/394|2 / 1|

分子是间隔两端均为 0x8001 的对数，分母为有足够后续覆盖的该签名前项。
峰值按窗口内 1 至 82 组的配对数比较，不能当独立样本概率。
24 轮共 2151 个间隔 41 的位置对。180 对中只有 8 对在两次位置的
T 侧模型中心频点相同。两轮新记录的 50 对中没有一对相同。
0x8008 在这 24 轮间隔 40/41/42 的配对数为 5/22/2，单独保留。
单一固定坏信道不足以解释模型下全部重复，但未测这些包的实际频点和归属。
旧 11 轮不呈现相同强度的模式，不能从异构固件推出因果。
下一步区分先发是否在预约中、接收窗口是否覆盖及硬件是否执行响应。
不可据此移动播放轴、认定特定干扰源或提前释放发送资源。

证据目录 `artifacts/ws63-audio/hi3372-bmic-spacing-20261228/`，清单
7cd943ea760c0fbb8411e942d88bb2a11ccd1994db538b43206839cdcf339fea。
inventory.json 保存候选，analysis.json 保存逐窗身份、按签名和间隔分列的
机会数、计数及每个排除原因。独立脚本直接用错误桶和位移运算复核
5326 个事件、6068 个计数项。59 项主机测试通过。命令见同目录工具 README
的“旧窗口的本地拒收间隔”。没有新增 RF、固件或硬件轮次。

### 2026-12-28 首段相位、父图及旧 IQ 条件对照

沿用上节同一批记录。在每轮 E0…40 中标记出现 0x8001 的位置，后续事件
按本地组号除以 41 的余数分组。41 来自前节观察，本次是描述性复算，未另取独立样本。

|范围|标记相位命中|其他相位命中|同轮同预测中心内的标记 / 其他|
|---|---:|---:|---:|
|早期 B2 策略 1，24 轮|159/258|103/1893|197 层，144/233 与 34/581|
|恢复双向的两轮|42/88|27/557|49 层，42/88 与 15/408|

同层比较需两类都出现。24 轮中供分析的 180 个间距 41 的重复对，有 136 对的
后项在同轮同预测中心的其他位置也出现过合格接收。两轮新增记录为 50/50。
这里的合格可为空帧。没有从预测中心推定真实空口信道或物理原因。

**时间核查。** 由 ws63_native_iob.c 的合格分支进入 ws63_native_iob_sync_track，
该配置下新的居中请求在两组后生效。以最后合格事件加 3 为尾段起点。
早期 24 轮尾段间距 40、41、42 分别命中 4/90、56/88、8/85。再限于同一次
父图修订，分别为 4/87、56/85、8/82。更早未使用该固图策略的 11 轮中，
没有图切换和居中调整的两轮仍为 0/16、10/16、1/16。反复中心调整和切换
都不是出现这一间距的必要条件。不能排除初始偏差、收窗执行、硬件争用或无线因素。
37 轮的原生事件记录均无已上报取消。35 轮后续故障仍为 FAIL。

**时刻边界。** 按 30 位回绕和 125 µs 单位，排程反投影先补回预约预留的一 tick。
原 RXPD fine 为倒计时，RX_IDENTITY_TIME.raw_fine 在回调前已经转为正向，
不能再翻一次。合并 PHASE、ERROR 和 STAMP 三类稀疏记录后，26 轮共有
120 个 0x8001 样本的硬件接收时刻字段全零。80 µs 窗内有 113 个，
名义提前量 22…41 µs，两轮新记录为 37…41 µs。不能把零解释为真实时刻。
两轮新增 50 对重复中无一对同时具备两个 START 排程读点。

**旧采样。** STAGES 条件模型中，2436 MHz 的 E40 与 E41 均有先发空控制候选，
双路采集的 RX1 起点相距 159999 扫，两处都有触轨。T 在两组中读到自己的
TXPD 为链头，E40 收到正常空帧并在本组退休，有后发候选。E41 报 0x8001，
下一组才退休，未检出后发候选。RX_LABEL 的 E21、62、103 同为 0x8001。
E62 的条件先发位置恰在 E57 与 E67 两个起点中间，未保留该事件自身的
T 排程读点。以上只用于定位，唯一硬件同包仍为 0，不能把未检出写成没发。

证据 `artifacts/ws63-audio/hi3372-bmic-phase-20261228/`，清单摘要
`b37788dfeb25e8a2e76f6b87908424f712f8618123915975efe4347999611b12`。
revision-check.json 与两路独立复核逐窗吻合，246 个频点分层和 111 项尾段校验一致。
62 项工具测试、8 项独立时间测试通过。复现见工具 README 的 --phase-check。
没有新采样、重启或重测。后续实测优先保留首次窄窗异常前后相隔 40/41/42 组
的原生执行证据，明确区分排程、实际接收和应答。当前未改变窗口、载荷或保护。

### 2026-12-28 复用原生成员的第二次 START，主机边界

接续 timing v9。方格 8e97f4678 在一次 STOP 后保留同一路径和接收 PSN
水位。Clang 主机收发控制与接收绑定测试见 hi3372_peer/README.md。309 的
`WS63_AUDIO_QUERY_RESTART` 只接收紧邻原通道 STOP 的下一代。必须是原
父链、原成员和安装代次、同一回调所有者。首个 STOP 的方法回执等公开
DRAIN 正常完成、尾帧无取消且收到新的本地 START token 后才允许发出，
原时限不延长。第二次入站 START 后先验证本端 SSAP 空闲才可请求反向 START。
第二个 STOP 只等公开 READY，随后 RELEASE。未开宏仍拒绝重用。
SSAP 线上没有对应的跨事务编号，第二次请求实发后到达的同形回复仍不能
靠本地 token 准确辨别。这里仅验证可见旧事件和已退休的请求。

在仓库根执行下列主机测试，需 CMake、Ninja、Clang 或 GCC。无硬件访问。

```sh
t=$(mktemp -d)
cmake -S src/application/ws63/ws63_audio -B "$t" -G Ninja -DCMAKE_C_COMPILER=clang -DAUDIO_SANITIZERS=ON
cmake --build "$t" --target test_query_media test_query_restart test_query_rx_boundary test_query_rx_edge test_query_rx_guard test_query_endpoint test_query_rx_map -j4
ctest --test-dir "$t" -R '^query_(media|restart)_' --output-on-failure
```

在本节提交版本上 Clang ASan/UBSan 和 GCC Release 各 48/48。
前者首次受跟踪环境限制，LSan 初始化失败，退出该环境后原二进制通过。
记录在 `artifacts/ws63-audio/hi3372-same-member-host-20261228/`
的 control.log、qclang-lsan.log、qgcc-test.log，保留首次链接缺少发送符号
及 LSan 失败记录。方格接收单元只链接其使用的区段。
原生交互有夹具，模拟 TX 超时仅用于回收。尚未在 SDK 启用或验证两板。

方格接续 8e97f4678 和 deeccd3ff。在同一 AS 任务内，正常停止且双方
确认后才检查成员、两方向路径、在途借用和累计完成，随后下发第二次
标准音频 START。STOP 后没有重新 OPEN、配组、注册或复位 PSN。
第一窗保留完整的统计、方法、四个边界和 400 ms 先收记录，不再分配 PCM 池。
G 发送 DLI PSN 为 0–299 和 300–599。每窗内容按本窗帧号推进，第二窗
两向起始样本各加 4，避免第一窗旧载荷冒充新帧。此差别仅在测试向量。
T 的原生事件号和 G 的 DLI PSN 仍是不同作用域。

离线脚本 check_peer_control.sh 的九个新增场景覆盖正常、旧 PSN、对端任一
STOP 缺回执、路径变化、旧控制、发送未静止、二次 START 无回执、反向
应答失败。正常及旧帧场景各模拟两次 300 帧，单次建组和终态清退，
首窗不声明 retired。保留首次掩码宽度编译错误与模拟 STOP 回执零耗时
导致的时间等值失败，夹具显式推进 1 ms。见 hi3372-same-member-host-20261228/
下的 g-duplex*.log、restart-full.bin 和 restart-old.bin。原厂建链、
发送完成与对端 SSAP 是夹具，尚无板端再启结果。

### 2026-12-28 两窗方格 SDK 复核，未烧录

应用逻辑 afc663dea，受控基底 cfcb22153ade1b67e92abbd4ae4aa975db946c0d，
复现见工具 README 的 two-window FangGe diagnostic。以旧版受控构建核对
13 个核心输入、原库、BT/DSP 及控制角色。保留原厂 2 MHz、已鉴权处理、
4 点安装、先收 400 ms、成员时钟、TX 和累计归还。不选择历史、队列、
早期成员及附加算法快照，不能声称有这些额外记录。未关闭链路保护。

`artifacts/ws63-audio/hi3372-same-member-g-sdk-20261228/` 下 entry.log
记录第一次签名前拒绝。初版审计把带 terminal 标记的调用和外层取消函数
合并。实际 group retire 先调取消函数，正常双窗另调 tx_settled_locked，
随后是信用检查、删除组及再次取消检查。按地址和调用次序验证这五处，
另验取消函数到共同检查器、再到源位图的实际边。重新链接的 11 个 LOAD 段
和第一次拒绝件一致，两个 ELF 的文件摘要不同。原单窗 ELF 沿旧审计逐字节
复现，交叉选错版本两次均拒绝。两个发送交接判读器共 27 个离线测试通过。

linked/application.elf 为 `d414dda1d7c71c09d34d2db346189a64a081fac99765003fb65f71065f7bb754`。
linked/application_signed.bin 为 `d7d52052003cd76bda8be7ca5b608747299da0049ed87fe74470060d3931e861`，
1,211,312 B，原 296 扇区还余 1,104 B。原始映像从签名件 +768 开始。
本包 SHA256SUMS 摘要 `cd3c2368e89c52a13985d649da22c445cb2a1bf3bf493d9e2c122467902a7840`。
此处没有实板 START、空口或互通结论。

### 2026-12-28 309 同一成员跟随两次 START 的主机验证

在原方格专用保护构建上增加独立选项 `--query-restart`。沿用 01410ae0b 的
SSAP 及原生安装所有者，每窗 300 帧，首个 STOP 完成时封存第一组累计差值、
正式接收位图及消费计数，第二组向量起点另加 4。原始票据、源代次、实际
窗口行数和身份错误分别记录。只扩展诊断标量记录至两窗，未扩充媒体池、
credit 或缓存。正常与故障终态均保留可用记录。旧单窗回执协议不变。

`artifacts/ws63-audio/hi3372-same-member-host-20261228/` 的 host-all.log
为 GCC 1946/1946，qgcc-retire-test.log 和 qclang-retire-test.log 各 64/64
（后者 ASan/UBSan），query-args.log 为 17 项构建参数检查。主机夹具覆盖
首窗无票据、跨代、错误归属、取消及复用，尚未验证两板同一成员再启。

### 同成员的初次拒绝与双窗证据边界

2cd2dbacc 的 SDK 构建 `build-fangge-media-309-same-member-20261228`
成功，签名 c10a903f…，47 项链接检查通过。复核 G 的 start_source 发现
首窗若在关联前收到 0x0c，可以发起一次全新方法调用。原两个决策槽会漏记
下一窗，故该镜像仅留作构建记录，未烧录。仅双窗配置增加一条 16 B 记录，
不重发第二窗请求。第一窗拒绝、第一窗成功、第二窗成功各自绑定实际操作号。
保留 GCC 对测试夹具短字符串常量分支的编译拒绝，分开调用后通过。

`hi3372-same-member-host-20261228` 的 host-fresh.log 为 1947/1947，
qgcc-observe.log、qclang-observe.log 各 31/31，analyzer-fresh.log 为
32/32。两组 C 夹具的每窗交付与消费各 300，第二窗额外旧序号单列。夹具
额度 2，不能代替方格的 16 个真实额度。analyzer-legacy.json 复核两轮
原单窗数据缺第一窗快照，复制单窗也不能满足双窗归属。未增加实板轮次。

### 双窗两端候选与 G 恢复包复核

T 选择 22d2df89b，目录 `build-fangge-media-309-retained-start-20261228`。
签名 c60655f914cfa92ef9bf83575c8cc3c5d8ffced686a7c913c7da6ef33a57af05，
ELF 5f2e172f3a6a9aa6373bdf2cd85802dcd75289d37c66e52aa4bfc4bbe48e2167，
FWPKG ebd2bc2fe417d0f1d89f266be1604e1a9cade67bb22fe46add2ddfffd99a0725。
1432 项归档匹配，533 个组件输入与该提交一致，47 项链接核对通过。
复现命令见 hi3372-same-member-host-20261228 同名 argv.json。SDK 指令和
脚本运行时均用同一版本 bmic-input，未增加标准 BODY 或改变保护条件。

G 安装前复核见 `hi3372-same-member-setup-20261228` 的 t-inputs.json、
pack-g.sh、loader-tests.log。从仓库根运行 pack-g.sh 的 prepare 命令，
输出另选空目录。102 项离线回归通过。和独立准备副本的六项结果逐字节相同。
`hi3372-same-member-g-install-20261228/verified-pack` 限制为原 296 页
[0x2d000,0x155000)，末 1104 B 继承自 662cdc3b… 完整前像。安装包
0e30425f72a37a05c27227857ecbaad1df4dd35c0fa3fd98eb7983d2596e5566，
预期 c3cf4be3762582acaf6a1ab3a84827bd80d14b8230a093689c02040683c1760c。
恢复包逐字节等于原安装包。仅此对不接受来源未核实的中间态。尚未实装。

### T 部署与双窗退场读法

仅本次 22d2df89b 写 [0x230000,0x3c9000)，签名 1674816 B 加 448 B FF。
[0x230000,0x3ca000) 实读两次后才能下交，写后逐字节核对同范围含未写页。
预测前像用上一轮 bb487035… 至 0x3c8000 与
coupler-309-readback-20261125-r1/application.bin 之后两页拼合。
该历史值只供核对，两次现场读回都须匹配。旧工具仅对比 FWPKG [132,31940)
的参考片段。新验证另核 LoaderBoot 全部 31808 B 自偏移 116 开始，
尾后 16 B 也须与旧包一致，签名应用自 31940 至末尾前 16 B。
`hi3372-same-member-setup-20261228/test-t.log` 46 项通过，包括故意
传旧包、前像不完整、两次令牌重复、错误串口和停止的处理器被拒。

按 22d2df89b 固件，T 的公开 STOP 完成通知发生在释放暂存的方法响应前，
两个 STOP 都要核对该顺序。linked.asm 的 0x2645b6 与 0x2645fe 读取两次
TCXO，中间核算 CRC。末窗 SAMPLE 需与同回调 CYCLE_SAMPLE 的代次、
序号、下标、字节数和 CRC 匹配，两次取时先后有序且不晚于下一条记录
或该窗结束。旧单窗日志不改。原生 RX 事件仅保留前 384 条，超出计数，
不能对第二窗缺失部分宣称逐帧归因。

### 2026-12-28 同成员停启，T 实装和首次联合窗口约定

T 22d2df89b 已实装一次。用 ea416d5c7 的 same_member_install.py 在
hi3372-same-member-309-install-20261228 保存两次写前读回、
实际串口写入、独立启动、写后读回。两份前像均为 61348f84…。
[0x230000,0x3c9000) 写后 c1deb9dde8ae3bb5632390fd65c4e30ce4deba912b13fbe32f7278973f39d653，
含未写 4 KiB 页的 1679360 B 为
156b3fd00b530b574e5add3c54d2a817535c4ec338d19a769629315535340693。
未连接时出现预期父超时、停止与移除回调。不是媒体失败轮次。
hi3372-same-member-setup-20261228/t-verified.json 的摘要为
d4a5e3e2e1c45cbb0004bbff934ea19d0a76112203eeac4861302a2146452a88。
G 待 f5ab2a92b 路径独立核查前像、安装和启动。预演发现共用 Session
初始化时先保存接线清单，改为留存 fixture.json，再把 devices.json 限定成
实际打开的 309 单口。与 48 个 ELF 对象、3 个 Tcl 阶段、历史 v9
观察器回放一起测，89 项工具测试通过，见同目录 retained-tools-tests.log。

仅一轮，失败不追加重试。方格 G 与 309 T，原厂 B0/B2，同一已鉴权父链、
成员、双向路径及一次无线安装。预期 OPEN 一次，正常 START 和 STOP 各
两次，最后 RELEASE 一次。沿用原 2 MHz GFSK、320 B、10 ms、G 先收
400 ms、缓存 60 ms、2 ms 本地派发门槛与原计划，保持加密和 MIC。
每段每向名义 300 帧，第二段斜坡偏移加 4，G 的 PSN 从 300 继续。
G 和 T 串口观察分别 30、42 秒。实际源时间取各端记录。两段之间必须
有真实停止排空且原路径可复用，旧内容不得交付。每段每向按期交付
≥99.9%，逐帧内容和重复错误为零，消费、补零、迟到、取消分列；
核对最终 G 16、T 2 额度，无遗留。T 仅有前 384 个 RX 事件槽。
无 E310 采集，缺少独立空口证据或校准时延的项目不判通过。
回执与媒体结果分开，既有失败不改。冻结命令和安全退出见
tools/ws63_audio/hi3372_peer/README.md。

### 2026-12-28 首次保留成员再 START 实板，第二段超时，FAIL

冻结 d2e9234c6，配对读取 0de13dbca，故障单次只读收尾 7c4fa1474。
一条已鉴权父链，仅一轮。G 使用 b97a58376 所审 d414dda1… ELF、
d7d52052… 签名，T 用 22d2df89b 的 c60655f9…。
下列目录均在 artifacts/ws63-audio/，各自 SHA256SUMS 已回验。

* hi3372-same-member-setup-20261228 绑定 79 项，37 项仓内工具逐个与
  7c4fa1474 的 Git 字节相同，见结果目录 operator-source.json。G 预像
  662cdc3b…，P2 写 [0x2d000,0x155000)，296 页逐字节回读
  c3cf4be3762582acaf6a1ab3a84827bd80d14b8230a093689c02040683c1760c，
  末 1104 B 保持。PMU 请求后恢复 MCPU 的 OpenOCD 返回 1，
  单独保留失败，未补发请求。P2 实际启动、下载完成、回读和空闲快照分别核实。
  见 hi3372-same-member-g-install-20261228 与 setup 的 g-verified.json
  (ff4ad57a76ee53510b3a3823028d4bbf1580e677f52d82e0f96a19ad4f77d756)。
  T 回读同上一节。
* hi3372-same-member-20261228/plan.json 以 988a9d14… 开头，
  observe/23121309.uart.bin 的 SHA-256 为
  c2792bc5edbf86a5a9a8888e29364e80d7e810c7f5f333423909f4eda6eb6aa2。
  T 停在故障态 99，正常收尾检查拒绝。保留 paired-gate.log。
  在 T 已隔离且通信停止后仅补读一次 G 的 48 个对象与两项代码身份。
  observed-3372/result.json 为
  10a2a27dc3af8df94afad0150b168b7db3f61a103b1bc8d6da2379c63331e9f9。
  snapshot_verified 为真，confirmed 为假。未重新启动 G 或重跑窗口。
* hi3372-same-member-result-20261228/observer.json 是故障读取回执。
  fault-joint.json 为
  07807bfbd3a8adcccda5e6c1986f65c628c1c06c6f792bb5a3154a5b6a2e6435，
  两次复算逐字节相同。命令为
  `python3 -I -B tools/ws63_audio/hi3372_peer/same_member_review.py --fault`。
  保留正常路径的原始否决，附加账本只在 fault_only 内。
  retained-ledger-tests.log 的 52 项是离线测试。

实板曾成功 OPEN。父链本地编号 G 1、T 0，代次各 1。组 8、标签与槽 0、
G 本地组 0、成员 0xa2，T 句柄 1、子代次 1，PID e66f1c，instant 50040。
首事件图、保护、原生安装和两路 0x280d 均有证据。G 受理数
0/0/1/32 的观测点分别在事件 10/30/50/81，H 均为 0。
T 首次装入 CRC 00ae3f，最后故障时不能声明全程读回正常。
两个方向的 START 请求、应答各两次，停止与再次 START 之间保留成员。
观察窗时长 G 30 s、T 42 s。实测时长按各自本地时钟，单位 µs。

| 段、方向 | 产生及受理 | 源起点到结束或观察停源 | 首末产生跨度 | 有效回调 | 有效消费 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
| 1 方格→309 | 300 | 3000554 | 2988929 | 59 | 59 | 237 |
| 1 309→方格 | 300 | 3000746 | 2989042 | 267 | 267 | 33 |
| 2 方格→309 | 90 | 899068 | 890063 | 0 | 0 | 0 |
| 2 309→方格 | 98 | 990343 | 969145 | 86 | 86 | 32 |

四格均未见内容差错、重复正式交付或已交付帧的 STOP 取消。
T 第一段实际输出 296 个播放位置。第二段没有首帧，未建立播放轴。
G 第二段没有完整 ICB 阶段快照，不能用缺少计数推断入口空闲。
首段 STOP 的 T 尾帧 4/4，保留关联。第二次 START 在 T 本地
12183446 µs 进入流态，13183804 µs 首次记录错误，间差 1000358 µs，
无新有效接收，-8。没有第二个正常 STOP 或 RELEASE。

T 原生 493 项，正常空 381、正常带载 59，扣 4 后 320 B，
0x8001/0 为 51，0x8008/324 为 2，0x8010/324 为 0/61。
错误描述符的长度可陈旧。前 384 项可定位，末 109 项只记总量。
原生排队、周期交付、正式有效回调和释放均为 59。T 第 493 事件
另见 -9，记录在最后一个有 RXPD 的事件 492 后。未据此倒推先前缺帧。
T 398 笔均安全回收、UNCONFIRMED，池及 TXPD 清空，2 个额度，故障隔离。
G Host、HCI、A4 双段位图均覆盖本段 300、90。390 笔中活动成员
配对 389，冲突 1，DOWN 序号 779 时 pending 1、credit 15，最后一次
回收前后 780、781 为 1/15→0/16，独立 loss_tail 为 1/1。
两方向本地均取消，原厂路径删除和 0x2804 未见，组仍 PROGRAMMED
(phase 7)，host_gone=0、host_clear=0。不可复用此故障代次。

**按位置回看。** 仅首段有 T 正式位图基准。59 个有效位置严格对应
本轮 E=50+帧号。反向 G 正式回调附带的 DLI 与本段 T 连续票据
记录的事件位置相符，首段 267 项、次段 86 项。取 E50～349，
若 G 回调保留 DLI=E−1，T 此处有 209 个正常空和 27 个 0x8001，
正常非空为 0。其余 64 处有 59 个正常非空、3 个 0x8001、2 个
0x8008。前两轮单段同口径有前项时分别为 191、193 个正常非空。
同时保留 E+1、E、E−2 对照。位置相关性不能反推回调执行时刻、
实际空口或物理因果。G 两段源原点相隔 3573049 µs，Host 首 PSN
仅推进 300。需核实原厂预约基准是否随再次 START 改变，尤其要区分首次
供给、上一反向回调与下一事件的关系。未调整缓存、时隙、r1、2 ms、
计数或 credit。新 IQ、独立 CRC 解码及唯一同包关联均为 0，
未校准跨板时延。安全、标准 0x0022、运行期 B4 和长期目标仍独立验收。

### d0554c685 之后的第二段故障清退门槛

原始 d414dda1… ELF 与 16 个留存对象的有条件复核见
artifacts/ws63-audio/hi3372-restart-retire-host-20261228。0x700627b4
写第二次尝试号 3，0x7005e9b2 的配置检查经 0x70059970 到
0x70062b2e，0x70062b38～42 遇 3 即返回假，早于 0x7005e9c8 本地静止
检查与 0x7005ea5e 原厂删除调用。末次观察没有 0x2804 命令或完成。
已验证的是固件的拒绝条件和观察终态，未在运行中的这些指令设置停点。

peer_source_identity.c 在同一个锁内复用首次反向 START 完成检查。
原尝试号 1/2 对应首次发起或一次显式拒绝后的重提，第二次正常 START
才会公布 3。仅当两次均已受理、回执成功、令牌及请求身份匹配、
没有借用和时间回退时，故障路径才可继续检查本地静止、两条路径、
尾部额度与原厂行。没有直接调用删除、重写组或将故障改报正常释放。
旧固件没有第二次合法退场入口，保留该轮失败并隔离。

主机 Clang ASan/UBSan 的 control-final.log 155 条 PASS 和
check_host_paths.log 110 条 PASS。第一套含原请求号回绕、丢失、
重复、代次、回执发布中断和第二段时间跨界。第二套以原顺序
779/780/781 重建 300+90 与 DOWN 后归还，任一实际所有者仍借用、
信用未归还或缺少尾证据都被拒绝，仅完整夹具进入故障专用删除。
check-chain.log 条件回放用保留对象和推导的尝试号、发起时刻，
旧版未达本地静止门，新版到达。该门缺运行时槽证据，夹具返回假。
复现以工具 README 的两个主机测试为准。未在原失败轮实板补发删除。

### 2026-12-28 同成员再次 START 的目标事件取证

沿用原失效记录 d0554c685。e8badfac8 只修复故障退场检查。
原两轮同方向 32/34 个跨组退休与第二次 START 后方格下行 0/90
分别核对。前者不能单独解释第一次 START 的 209 个正常空描述符。

签名 bmic 79ff4ed4… 的 0x3d990 清零统计，0x3d9c2 计入当前 END。
在新统计段内，首个 END 未必有同段 START。实读 BMIC_INPUT 事件
197→205 对应 +198 计数 197→5。BMIC_TIMING 也有 +196 比 +198
少 1 的稳定点。由 +148 与本次 instant 独立定位统计起源，按 80 tick
回验 +92/+124。两轮留存原始快照共 70 个稳定点符合，2 个跨沿点排除。
禁止以清零后的计数重置无线事件或重建 PSN。

`artifacts/ws63-audio/hi3372-restart-queue-host-20261228/` 中
check-clocks.py、clocks.log、control-bounded.log、queue.log 分别留存
独立回读复核、155 项 C PASS、四点和 26 个拒绝场景、33 项 Python 测试。
`artifacts/ws63-audio/hi3372-restart-queue-sdk-20261228/` 中 build.sh
从 cfcb22153 的冻结基底覆盖列明的文件。复现时复制到新输出目录并改
脚本中的 a，运行 bash build.sh bounded。仅 bounded 为本次候选。
ELF 84bdf3a3e268abe991bf6a8b88300fae09de9d0fe91ca4145abc577f013ea9ec，
签名 f0982e6bb30392d8ee506b364e1e6f8477dc73ffdd4ce7e7176d326d690a4fab，
1212128 B，296 扇区内留 288 B。verify.py 核对 28 项覆盖、5 项 SDK、
13 项核心和签名内偏移 768 的二进制。二次链接检查与原清单逐字节一致。
linked、audited 和 window 是未安装的草稿。取证逻辑独立开关，
不改 PSN、时隙、安全参数及 PCM 内容。此项仅为主机和构建结果。

### 2026-12-28 三窗口留存复核

用户提供的 WS63-309-Hi3372-PCM-32plus4-independent-analysis.md
摘要 a568921b… 只作为假设。下列数值为旧实板原件离线复算。
`artifacts/ws63-audio/hi3372-32-plus-4-20261228/` 封存原报告及输入
**摘要**、标准页、试验规则、结果与测试。scope.json 的摘要为
2431277bd048d479fa9663a8830ac6dd779ae62a0830d6fdb448bc8d04ccbc0c。
旧档 phase.json 的摘要为
6733f854a41eba403049dbb967de63526cf9d26e696cac719c5517a61f4be0a8。

以名义 10 ms 的组 E 计算 (10000 E − a) mod P。三个闭区间单位 µs，
为 [0,3600]、[24400,27600]、[38400,42000]。a 在 100 µs 格点上
只用前 41 组使 0x8001 漏报加误报最少，平手取最小 a。全保留 0xa000、
0x8008、空包和边缘位置。以下为 E41 起的命中/漏报/误报，右列为
旧记录内可定位的 0x8001 在 +40/41/42 组后再次出现次数。

| 原始窗口 | 102.3 ms | 102.4 ms | 102.5 ms | 102.4 ms 相位及平手数 | +40/41/42 |
|---|---|---|---|---|---|
| BMIC_INPUT | 12/22/22 | 30/4/6 | 20/14/20 | 15200，1 | 2/22/1 |
| BMIC_TIMING | 10/25/24 | 30/5/6 | 22/13/18 | 74800，5 | 0/28/1 |
| SAME_MEMBER 前 384 项 | 10/25/26 | 29/6/10 | 22/13/20 | 84800，5 | 0/25/0 |

平手情况下后两轮命中范围为 30–32、29–33。已知部分历史结果，
这些是回顾性比较。102.4 ms 在三组中误差较小，未证明干扰源、
AP、单一晶振、调度抢占或因果。v10 剩余 109 项不补作阴性。
对报告窗口复查另用 v8/v9 原相位 15200/75200，按 +1625 µs
计算 T 相位。两种口径在 phase.json 分别保留。

* 原始 TXPD 退休记录 300+300+398 笔。+10 为 0088 的 32+34+42 笔
  全部在后一组退休，无对应 G 交付。可定位的 99 笔中同组 T 有
  98 个 0x8001，另一个为 0xa000。+10 为 0108 的 268+266+356 笔
  当组退休，G 缺 4+0+3 笔。只作实测分层，不把任何位命名为空口成败。
* 998 笔 +8 低 7 位均匹配**退休事件**的 T 预测物理信道。T/XS
  10002 V2.2.0 表 45（印刷页 325，PDF 331）物理 7、9、13 对应
  RF 8、10、14，中心为 2410、2412、2416 MHz。v8 E36、196、210、292
  分别预测 2416、2412、2412、2410。v9 E243 预测 2410 MHz、相位
  76425 µs，正式 DLI 243 有记录。不能将“低频且窗内”当作必丢。
* v10 同组归还缺 G 记录为 E43、185、467。前两个在预测低段和相位内。
  E467 对应第二段推算索引 96、2458 MHz，窗外，缺 T 的逐事件 RXPD。
  已有 G 的 95→465、97→468，不凭此猜测具体空口结果或取消时刻。
* 下一次 A/B 只隔离 T 的三个启动入口。沿用真实令牌、底层安全退休检查、
  同步图与原零填充。两方向共 26 tick 为 3250 µs，不能把新一次
  重传直接放入 6500–9500 µs。未更改分类图、时隙或播放策略。

### 309 的 TXPD+10 分账

发送适配已有节点退休原始字。仅在 WS63_AUDIO_VENDOR_TX_RETIRE 构建，
用已保存的 raw_valid 和 status10 & 0x0180 归入 m000/m080/m100/m180，
不再读控制器。一次任务态 TX_PD10_SCOPE 汇总与旧记录共用容量限制。
rows 可包含尚未编程的取消，四桶和统计有原始字的子集。omitted 非零时
不能当全量。新增私有计数 8 B，不改变 native 完成、credit、安全退休或
原来的 raw00/raw80/raw08/raw88。四桶只对应两个原始位。

可复现的 CMake/CTest 选项见
`artifacts/ws63-audio/hi3372-pd10-observation-20261228/`。
Clang Debug、AUDIO_SANITIZERS=ON，plain 为 37/37；
diagnostic 另设 -DWS63_AUDIO_VENDOR_TX_PD=1 和
-DWS63_AUDIO_VENDOR_TX_RETIRE=1，query_media / query_restart
共 31/31。含四种取值、无原生字、满容量及两段边界。
三轮旧原始字的独立复算见 d5566a398。新增汇总尚未实测。

## 2026-12-28 旧双段失败的隔离读数

SAME_MEMBER 辅助复查沿用 7c4fa1474 操作身份、d414dda1… 的 G ELF、
d7d52052… 签名及 3a3d29ed1 的历史回放。T 已报告原生退休、父链断开、
队列全空和 2 份额度，T 仍为故障态。G 断链且路径取消，最后一笔额度归还。
旧第二段 STOP 未收齐，phase=7、删除请求 0，保留 RELEASE 失败。

实板只读一次，G 短暂停核前后均在运行。两段代码见证和 48 个对象未变。
按 DWARF 另读 68 B，G owner 第 1 代 queued/inflight/dispatching 均 0，
RX 第 1 代成员 0x00a2 stopping=1，in_flight/offering 均 0，12 个播放槽全空，
ICB 额度 16。能确认任务侧已隔离。未获 G 原生调度删除回执，禁止在旧启动
内复用、强退成员或将此轮改判成功。先核对独立恢复路径，再建全新连接代次。

证据位于 `artifacts/ws63-audio/hi3372-same-member-quarantine-20261228/`。
79 个文件，清单 SHA-256 3a5065e30f04f7389ce974c06fda0896975a1369b4f28b7ef5664a704a84f981。
`isolation.json` SHA-256 c5ac4a54cc74ba44f762858c33a4e04122cd261371f3a8df78c2229c2b07b50a。
按 hi3372_peer/README.md 离线复验。未启动 PCM、未采 IQ。

### 309 启动隔离的静态门槛

按 execution-plan.txt 的 2026-12-28 修订，复核四套 309 旧产物
（bmic-input、bmic-timing、same-member、retained-start）。四套均含三项启动
入口。前三轮出现初始化记录，未由此推知 Wi-Fi 业务、雷达发射或射频抢占。

A 和 B 均从 bfb0a6b8444950409d0af03375136db0a8437dd4 构建，复用
BMIC_TIMING 的单 START 参数，B 仅多 --sle-only-boot。原构建拒绝记录保留在
`artifacts/ws63-audio/hi3372-boot-ab-20261228/build-b.log`。同目录
paired-source、paired-{a,b}.log、prior-boot.json、elf-comparison.json 可复核。
生成物目录 `build-fangge-media-309-paired-boot-{a,b}-20261228`。
A 签名 73f3d35454904ba5d8bc02736a8da4a7ebee23415c4ab7e325c03a47c40f484c，
B 签名 d94dc970fa16c7c607cee5aae222bf6cdc7f4bbcdbbd91f4e61a67d01351d3d4。

两组 SDK 构建成功，分别核对 47 项响应端链接检查。10 项与 7 项启动表按
符号、栈和优先级核对。B 去掉 wifi_host_task、radar_driver_task、
radar_feature_task 三项，保留共用初始化、GLE 中断入口与分派槽。
schedule_loop 和 gle_isr 的实际入口均移动了 80 B，不能复用 A 的地址或
301/305 的任务编号。工具 13 项主机测试通过。此处仅记录静态结果。
烧录、实际任务与 IRQ、空口、媒体及清退各自独立判定。

### 启动隔离对照的安装及故障恢复边界

沿用旧版的故障隔离条件。完整 RELEASE 失败的 SAME_MEMBER 不在同一启动
内复用。只在旧父链已断、路径取消、在途为零、双端额度归还、稳定抽样及
新 AP1 前像符合后，经原厂 RAM loader 恢复独立的 G 应用。方格芯片软复位
不保证 ULP 域清零。未获全区回读、正常引导和新空闲见证不得启动业务。

`boot_ab.py plan` 和冻结的 `hi3372-boot-ab-20261228/pair.json` 定义全部对照。
A 正常启动后 B，仅 B 去三项，方格 G 固定签名 37b3b44b…。每组只允许一次
正常媒体尝试，不重试，300 帧、320 B、10 ms，30 s 是串口观察窗。
双路固定手动增益 RX1 40 dB、RX2 0 dB，中心 2441 MHz，16 MS/s，
带宽 10 MHz，33554432 同步扫描，持续约 2.097 s。分别标记覆盖、完整性、
削顶及恢复。按 `hi3372-32-plus-4-20261228/scope.json` 选相位后盲测。
不由某通道未捕获推断未发射。联动变化先按联合隔离记录，保留完整 M0～M5。
任一身份不符、资源未安全退休或仪器未恢复均停止往下一轮推进。

309 每次必须双读前像，写 0x197000 B、复读 0x19a000 B。A 预期实装全区
1f9325be56173cb9d98f750a14f1950306b08692f344689f5029d00380feb163，
B 预期 0248004429ba391509585204ff052eae86bafb72958d80115683794b9195607a。
命令见 hi3372_peer/README.md。34 项安装、故障快照和回放测试通过，
日志在 hi3372-boot-ab-20261228/preflight/deploy-tests.log。此处均为预期值。

### 启动隔离 A 的实装与测量入口（2026-12-28）

固件源码 bfb0a6b84，测量分析 c0f3016c9。两臂原始命令及审计见
`artifacts/ws63-audio/hi3372-boot-ab-20261228/` 下 paired-{a,b}.log、
pair.json、armed.sha256、observer.sha256 及 plan-{a,b}.json。主机回归
operator-tests-full.log 163 项通过。A 前像的外层 JSON 显示命令遇到探针
标识行失败，保留原输出。两份 AP1 原始数据及回执核验一致，未为显示重读。

* `hi3372-boot-a-20261228/installed.json` 确认 309 全区读回等于上述 A 哈希，
  末 12 KiB 未改。正常启动单机等待结束，未见对端配对或连接。该记录不证明
  媒体期间存在 Wi-Fi 业务或雷达发射。
* `hi3372-boot-ab-20261228/g-restored.json` 实测方格 P2 原厂加载会话
  [0x2d000,0x155000) 写前 c3cf4be3…，写后全区
  662cdc3b176142955022926f767a785470926c15ff1d1032ab64973fa514cd36。
  已取得引导回执。idle-a.stdout 及 ready-a.stdout 核对 48 项快照、代码见证和
  安装身份。保留旧同成员退场失败，不从隔离恢复推导原故障已解决。
* A 计划 c4fd98df…、B 计划 2760636d…，观测清单 67cc7f92…。
  `boot_ab_media.py` 绑定上轮退场、仪器恢复、运行任务与 IRQ 核查。
  此处仅记录 A 实装及空闲检查，双端回调率与 B 实装待实测。

### 正常启动 A 原始结果和任务身份补证（2026-12-28）

一次。e9ab56545 执行，`artifacts/ws63-audio/hi3372-boot-a-20261228/`
的 SHA256SUMS 摘要 84174af96832fe2c17a1d0f4d19c5d3c2e8b30865facb4991620041dcaa88ec4。
同根 hi3372-boot-a-result-20261228/ 下 events.json、levels.json、layers.json
由原始证据复算。双向正式有效回调和消费 G→T 249/300、T→G 267/300，
各补零 49、33。前向的 2 个源位置未以消费或补零计入。无内容错和重复，
STOP 后无已交付取消。两端首末生成跨度为 G 2988394、T 2988361 µs。
309 的 300 个 TX 均已归还且 UNCONFIRMED。方格 16、309 两份额度恢复。
两端退出及仪器恢复通过。媒体交付率 FAIL，时延未经校准。

**原始核验失败保留。** tasks.json 的 point_verified=false。原代码把每种
背景入口的实例数预设为 1，且只读有大小的 t/T/w/W。对照 A 的实装 ELF
bb7cfa66…、原厂 acore.sym 和 LiteOS TaskCB 投影后可独立解释两个差异。

* 0x2add04 和 0x2adda0 用不同上下文进入 0x2addca，均创建 0x2ad746
  frw_task_process，两个调用点分别设置优先级 4。任务 16 和 17 与之相符。
* 0x2ecfd8 装载原厂绝对符号 frw_task_thread=0x128d80，0x2ecfde 创建，
  0x2ecffc 设置优先级 5。与唯一未命名的任务 18 一致。任何其他未命名任务、
  缺少实例、地址或优先级不符都拒绝。
* wifi_host_task 在 0x2e3e82 初始化成功后于 0x2e3e8a 调用 tcpip_init
  然后返回。0x32f270 传 tcpip_thread 给 sys_thread_new。停止后测到 TCP/IP、
  两个 Radar 和上述 FRW 实例。Host 是本轮 UART 和入口共同确认的任务 15
  schedule_loop，优先级 11。GLE IRQ 指针前后相同。单点不能证明全程调度
  或 Wi-Fi 和 Radar 收发。

原协调器按 e9ab56545 留在 hi3372-boot-ab-20261228/media-a.executed.py。
a-task-supplement.json 仅适用上述封存 A。B 安装前重新核原始文件、退出、
仪器和快照，保留 A 任务核验及媒体的原始 FAIL。plan-b-execution.json 对
plan-b.json 仅 observer_sha256 变化，未改参数、验收器、固件或轮数。
修订后协调器清单 observer-b.sha256 摘要 336e8a96…，补证 81801458…。
42 项主机回归见 supplement-checks.log。B 尚未执行。

### 2026-12-28 启动隔离 A/B 合并核验

**实板结论。** 方格 G 与 23121309 T 顺序 A→B，各执行一次，同一 G
MEMBER_EVENTS 签名 37b3b44b…、整区 662cdc3b…，Controller 79ff4ed4…。
同一 309 源 bfb0a6b84、320 B/10 ms、400 ms 先收、原加密和 MIC，
只切换 --sle-only-boot。两组均完成正常 OPEN、START、STOP 和 RELEASE。
两方向交付均未改善。保留两轮媒体 FAIL，不由这两个窗口归责 Wi-Fi 或
Radar，亦无单独拆分两项重试的依据。无 STA、SoftAP、扫描、雷达发射或
RF 抢占的直接测量。A、B 不同父链，不共用绝对相位。

**烧录和任务证据。** 两次均双读 309 前像，写入 [0x230000,0x3c7000)，
回读至 0x3ca000 不含上界。尾 12288 B 未变。各 ELF 与签名内的 g_app_tasks
逐项独立核对。A 10 项，B 7 项，仅移除 wifi_host_task、radar_driver_task、
radar_feature_task。B 的 1667008 B 签名外另有 64 B 0xff。A、B 实装摘要如下。

| 309 | 签名 SHA-256 | 1679360 B 整区 SHA-256 |
|---|---|---|
| A | 73f3d35454904ba5d8bc02736a8da4a7ebee23415c4ab7e325c03a47c40f484c | 1f9325be56173cb9d98f750a14f1950306b08692f344689f5029d00380feb163 |
| B | d94dc970fa16c7c607cee5aae222bf6cdc7f4bbcdbbd91f4e61a67d01351d3d4 | 0248004429ba391509585204ff052eae86bafb72958d80115683794b9195607a |

保留共享 init_dev_addr 和 cmu_xo_trim_init 路径。两轮 GLE IRQ 前后指针
分别 3469084、3469004，等于各自 ELF 的处理入口。按实装任务入口、
优先级与 UART 绑定 schedule_loop，A 为 15、B 为 12，优先级均为 11。
audio_task 从 14 变为 11。停止后 TaskCB 快照与启动表交叉核验，B 无
上述三项或其 TCP/IP、FRW 后续任务。A 原任务检查失败及独立补证见上节。
B 原检查通过。快照不能还原流中逐时调度。

**端点与资源。** 每方向每轮实际生成、受理各 300。源时长按方格本地
源起点至结束、309 首次生成至观察停止分别计，另列首末实际生成间隔。
缺帧按发端序号集合减对端有效回调。数字消费为本地 sink 计数，未取得
跨板校准，309 的时延已验证数为 0。补零与源集合不强行配平。

| 轮次和方向 | 源时长 / 首末生成间隔 (µs) | 有效回调 / 缺帧 | 消费 / 补零 | STOP 取消 |
|---|---:|---:|---:|---:|
| A G→T | 3000369 / 2988394 | 249 / 51 | 249 / 49 | 0 |
| A T→G | 2998483 / 2988361 | 267 / 33 | 267 / 33 | 0 |
| B G→T | 3000893 / 2988752 | 77 / 223 | 77 / 210 | 0 |
| B T→G | 2998463 / 2988401 | 258 / 42 | 257 / 43 | 0 |

两端回调内容差错、重复各 0。G→T 仍有 2、13 个源位置没有对应的消费或
补零记录。B 反向 181 已回调未消费，方格迟到 1，峰值 13113 µs。
T 的尾帧分别排空 4/4 和 5/5。各轮方格完成 300，成员 0x00a2 待还从 1
到 0，credit 回到 16。T 实际装载、退休及收集各 300，credit 回到 2，
300 笔均 UNCONFIRMED。两次均正常释放，资源对账通过，交付率低于
99.9%，不能据此通过时延、长期稳定性、异常恢复或同成员再次 START。

**按事件复核。** 309 全部 RXPD 的状态和原始长度按实测计数如下。
错误时长度可能陈旧。324 B 表示描述符读数，不能单凭此值认定空口
已发 320 B。两轮均未在这些 324 B 记录中观察到 0x8010。

| 轮次 | 事件 | 正常 0 | 正常 324 | 0x8001 / 0 | 0x8008 / 324 | 0xa000 / 96 |
|---|---:|---:|---:|---:|---:|---:|
| A | 363 | 56 | 249 | 42 | 16 | 0 |
| B | 360 | 211 | 77 | 47 | 24 | 1 |

按 T 的有效回调内容建立候选映射 A 的 G 序号 i→E52+i、B 为 E50+i。
在此假设下，A 的 300 个位置为正常载荷 249、正常零长 0、错误 35+16，
B 为 77、160、38+24+1。新增 172 个回调缺口中 160 个位置呈正常零长。
这只定位到准入之前，不能用外推位置证明 G 每帧的发射。方格同一成员
第 32 次受理处的双读，非空链头累计 A 31、B 1，T 前 32 个投影位置
为 26/0/6 和 2/27/3（有效/正常零长/拒绝）。因此继续从方格受理至
原生排队及预约事件核查，不改 T 的缓存、r1、2 ms 或 credit。

**冻结的三窗口比较。** 按前述 scope.json，仅 E0–40 选相位，E41 起
留出。单位为 µs，102400 的相位 A 71700、B 82400，并列 7、6 个，
并列解中留出命中数范围分别 31–35、26–32。下表沿用原排序选定的解。
命中/漏报/误报仅针对 T 的 0x8001。后发按 +1625 µs 单独分窗。

| 轮次 | 102300 | 102400 | 102500 | 窗内 0x8001 | 窗外 0x8001 | 留出 +40、+41、+42 再现 |
|---|---|---|---|---|---|---|
| A | 15/23/19 | 32/6/1 | 16/22/15 | 32/33 | 6/289 | 0/31、26/31、0/31 |
| B | 8/33/26 | 32/9/4 | 17/24/22 | 32/36 | 9/283 | 1/35、22/35、0/34 |

全程 +40、+41、+42 分别 A 0/35、30/35、0/35，B 1/41、25/41、1/40。
分母要求后一个事件有覆盖。留出段先发窗内/外 324 B 原始读数 A 1/264、
B 1/100，G 候选源位置 A 31/269、B 33/267，T 有效回调 A 0/249、B 0/77。
窗内实际带载证据稀少，不能以窗内错包减少判定改善。

| 留出段 T 真实装载 | 装载数 | 首查早于期限且跨组 | G 回调 | G 消费 |
|---|---:|---:|---:|---:|
| A 窗内 | 28 | 15 | 13 | 13 |
| A 窗外 | 246 | 15 | 231 | 231 |
| B 窗内 | 27 | 14 | 13 | 13 |
| B 窗外 | 245 | 20 | 223 | 222 |

每轮 300/300 次取得首次清退检查时钟。全程 A 33、B 38 次首次检查比
本地期限早 16–15、16–14 tick，全部跨一组归还且 G 缺回调。首次检查
至归还 A 102–104、B 101–104 tick（另 1 次 81）。其余各 267、262 次
晚 6–10 tick 检查并在同组归还。B 同组仍有 E24/32/122/243 四笔缺回调。
125 µs 为本地原生单位，不能当作 RF 起止时间。留存假设有预测力，
未证实来源，不能强退仍在用的 TXPD。

**离线复现与原件。** 路径均在 artifacts/ws63-audio/。操作原件
hi3372-boot-ab-20261228（SHA256SUMS 摘要 e85a6d20…）含两轮执行清单、
A 旧入口、B 补证与 47 个核验过的工具快照。A、B 的 UART、回读、
任务、退场、IQ 在 hi3372-boot-{a,b}-20261228。重放采用 e2608d4df
的 boot_ab_report.py，依赖清单版本 ce34df6b4。仅离线，输出到新目录。

```sh
python3 -IB tools/ws63_audio/hi3372_peer/boot_ab_report.py \
 --a 84174af96832fe2c17a1d0f4d19c5d3c2e8b30865facb4991620041dcaa88ec4 c4fd98df22f9f0fb37e7f427f68c23518f4cd1e260d351e305b8b2e2132fb39c \
 --b 2bcc391c6babeeca4c21b780f40c33d2366506679d1d568b6663835cff4a2ed0 1a44290ebff5806c2aee297b5042c13e0e94fc51e5808300207b14007a322529 \
 --levels --out "artifacts/ws63-audio/hi3372-boot-ab-replay-$(date +%s)"
```

对照 hi3372-boot-ab-result-20261228/{a.csv,b.csv,comparison.json}，
comparison.json 的 SHA-256 为
28142c83f4011c0cb02046bcd67e38d4ec45eab4f9c611fe8ad4ced13b03a8a3。
两份 levels 均与各轮最初复算逐字节一致。RF 独立结论见 coupler-rf-evidence.md。

### 2026-12-28 同成员 RQ01 实装前约定

A/B 后只开一个新窗口。先验证 B 原件已退场，将 309 切回此前同成员
固定的 T 固件 c60655f9…，写 [0x230000,0x3c9000)，签名 1674816 B，
填充 448 B，连同末页读至 0x3ca000。目标整区 156b3fd0…。方格现状为
MEMBER_EVENTS，使用直接安装包 50d2a605…，回退包 ace54bea…，
按 296 页核对 [0x2d000,0x155000) 全区 662cdc3b…→02dec14f…。
签名 f0982e6b…，目标 ELF 84bdf3a3…，其余 288 B 随现场前像保留。
原 boot-a、boot-b 和故障轮均不追加。不得复用未静止的成员。

固定方格 G／309 T，1 条已鉴权父链，1 次 OPEN、2 次同成员 START，
每次每方向 300 个 320 B SDU、10 ms、名义 3 s，STOP 保留数据路径，
最后正常 RELEASE。延用 400 ms 先收、60 ms 缓存、现有时隙、r1、2 ms、
MIC、credit 及 99.9% 门槛。实发时长、提交、正式回调、逐帧内容、
消费、补零、尾帧、两次 STOP 与最终清退均独立记账。失败停止，无重试，
本轮无额外 IQ。最初 384 个 T RXPD 以后的事件缺口不能补造。

在各段第 1、9 次受理后读取方格同一成员的统计段、START/END、PSN
及目标。若下一目标早在首次观察时已经过去，先查保留成员跨停顿映射。
仅有提交后目标已 START 时不得断言入队晚。禁止硬编码相差的事件数，
不清零 PSN 或改安全计数。复核入口见工具 README。准备证据在
hi3372-restart-queue-setup-20261228。56 项主机测试、程序和回退包的
离线核对通过。媒体观察接口改动后重放原 A/B，仍得 28142c83…。
本节仅固定判据，不代表完成实装。

### 2026-12-28 RQ01 一次实装与故障分账

本次仅执行 4b209b6c… 一轮，无 IQ、无追加、无 RF 或跨端时延结论。
方格 G、309 T，原厂 B0/B2、正常保护、组 8、标签/槽 0、G 成员
0x00A2、父连接 1、代次 1、instant 50440。双方安装及首次 READY 有据，
两次 START 均有请求与回复。第一段 STOP 保留成员，第二段故障，媒体和正常生命周期 FAIL。
下表缺帧以各自实际产生数减对端有效回调，未区分的环节不归入空口。
源时长从本地计划起点到源结束或超时观测，括号内为首末生成的间隔，单位 µs。

| 段及方向 | 源时长（首末生成） | 生成/受理 | 有效/缺 | 数字消费 | 补零 | 已见内容错/重复 |
|---|---:|---:|---:|---:|---:|---|
| 1 方格→309 | 3000541（2988187） | 300/300 | 188/112 | 188 | 111 | 0/0 |
| 1 309→方格 | 3001677（2989967） | 300/300 | 209/91 | 208 | 91 | 0/0 |
| 2 方格→309 | 889136（879877） | 89/89 | 0/89 | 0 | 0 | 0/缺独立重复字段 |
| 2 309→方格 | 990402（968781） | 98/98 | 67/31 | 67 | 52 | 0/0 |

309 首次 STOP 尾帧 5/5，未见已交付后取消。方格首次 i181 收到后迟到，
第二段从 i0 接收，119 个消费位置中 21 个已超过 309 实际提交范围。
309 第二段无接收 1001336 µs，未建立播放轴。QUERY_WINDOW_RX.valid 是记录有效位。
观察 42/30 s 不能当作持续源时长。见 ledger.json 的 windows、t_retirement 和 first_axis。

#### 读点与推断

| G 段/受理序次 | 传输 PSN | 预约目标 | 成员事件 E | 统计起源 | START/原 END/同段配对 END | 链头次数 |
|---|---:|---:|---:|---:|---|---:|
| 1/1 | 0 | 51 | 50 | 0 | 51/50/50 | 0 |
| 1/9 | 8 | 59 | 58 | 0 | 59/58/58 | 7 |
| 2/1 | 300 | 351 | 410 | 401 | 8/9/8 | 0 |
| 2/9 | 308 | 359 | 417 | 401 | 16/16/15 | 0 |

四点在各自任务双读区间稳定，g+71 与 m+354 均 1，g+92=51，
m+40=0，g+96=0，BN=1。按 m+376 与 A4 受理前缀核对。
首段接收首条内容 i1，188 个有效位置都满足 309 的 E=51+i。
第二段第一次读取结束 10829559 µs，早于 i1 最早生成 10832025 µs。
此时 E410 已越过后来 i8 的目标 359 达 51 组。这能排除只因第九次
读取太迟才出现倒挂。未逐笔观测等待队列的摘除、退还原因或 RF。

保留原 `event accounting gap` 及 `relation=unknown`。第二段 START 差
8、END 差 7，同段已 START 尚未 END 的计数从 0 到 1。各点分别以
E 加该差值投影首个尚未见 START 的事件，得到 51、59、410、418。
两段源起点相差 3590889 µs，309 的首笔装载事件 13→372。以上支持
同一成员跨停顿时仍按旧基准连续提交的解释。不能用事后读数授权同轮
发送，不能将 359 或 59 固化，不能仅凭读点断言中间没有其他调度缺口。

309 的 398 笔均为 UNCONFIRMED，最终 free=2。反向 276 个有效位置逐个符合
T 当地票据事件与 G 接收 DLI，内容按两个独立斜坡复核。+8/+10 bit7
均置位的 117 笔晚一组归还，无对应 G 正式回调，余下 281 笔中 E115、
199、213、429、455 也无回调。RXPD 共 494 笔，前 384 有位置。
未定位 110 笔只可扣得 77 正常空、33 个 0x8001。第二段 T 实装载 E372–469
的正常空为 62–82，0x8001 为 15–35，另有 1 个 0xa000，正常非空 0。
未以 TX 状态填补缺失的 RXPD 位置。

#### 退场与证据

方格 DOWN 后末笔归还，389 个事件中 388 个在成员有效时配对，原冲突 1。
末笔前后额度/待归还从 15/1 到 16/0。原 `matched_fault` 检查要求历史
phase 7，本次为 phase 8。保留原失败。另按实物复核故障 0x2804 命令
`a10428010008`，DLI 和 Host 完成均 `0428010008`，原厂组节点已删除，
列表空、两向取消。未见两向 0x280E 和正式 RELEASE，host_clear=0，
本地 AP.retired=0。没有据此批准同启动复用或再次删除。

证据位于 `artifacts/ws63-audio/hi3372-restart-queue-*`，日期尾缀 20261228。
SDK 见前节，309 源 22d2df89b、签名 c60655f9…，方格签名 f0982e6b…。
9cc4a30d4 与 2abf50481 的安装和操作入口，b44b7ad82 的一次故障读取。
- setup 的 armed.sha256、t-independent.json、ready.json，试验目录的
  plan.json、observe/23121309.uart.bin（复位偏移 27）、observed-3372/。
  T 写前双读 AP1 02480044…，写 [0x230000,0x3c9000)，实读至 0x3ca000
  为 156b3fd0…，含未改末页。一次离线 cmp 误用媒体目录，改核原安装
  目录后整区相同，未补烧。
- g-install 的 P2 [0x2d000,0x155000) 写前 662cdc3b…，296 页回读
  02dec14f…，尾部 288 B 不变。PMU 请求已发一次，恢复调试时报错并退出 1。
  同次签名 RAM 下载器上线、P2 全区读回和启动确认、独立双镜像身份及
  空闲快照均通过。故障读取后 records.log 为 allrunning 1，未再复位。
- result 的 joint.json（3fadcbed…）与 ledger.json（10153df0…）分别复放。
  命令见 hi3372_peer/README.md。主机 test-joint.log 40 项通过。初次测试移植
  TestCase 名称错误在 test-ledger.log，修正后才统计。正常清退、稳定性、
  标准 0x0022、B4 更新、MIC 独立同包判定和高格式低时延均未由此验收。

#### RQ01 静止复核

在 6c7b26156 的双端故障退场归档之后，独立核对同启动 49 项
（13,539 B）及两段各 72 B 镜像身份，逐字节稳定。方格 0x2804 故障删除
不重复执行。OpenOCD exit=0，恢复后 DMSTATUS 0x00000c82、allrunning=1。
此次未独立读取所有 owner/slot 标量，不提供同启动复用或正常 RELEASE 证据。
仅作后续受控维护的终态记录。未动 309、301、305 或 E310。
主机 6 项通过。命令见工具 README。两份
`artifacts/ws63-audio/hi3372-restart-queue-{quarantine,retirement}-20261228/`
的 SHA256SUMS 依序为 1ba2d26573b80ccffd3c688ebd86830bcd268aa0a0579e0e573c2e61ab28af7d
及 f7b9c1490f90186bc3e4ddb5106baace078e20004ff70cd4a8ddffa4c35c0267。

### 2026-12-28 同成员传输序号与业务位置分离

本机 T/XS 10003 V1.1.0 §7.5 图 6（PDF 15，b369695d…）给出同步 DLI 的 16 位包序号及周期无时间戳格式。
T/XS 10002 V2.2.0 §6.5.3.2、§7.3.3.3（PDF 326–327，02c610f6…）
另定义组内 SDU 的 5 位编号。前者没有给出此版本原厂 Host 跨 STOP 必须
续号或缺号的契约。以实际 SDK 消费入口、成员事件和对端行为独立验证。
不把此处 DLI 规则当作空口字段、ACK、加密计数或互通认证。

HI3372_RESTART_SLOTS 默认关闭。peer_iso_group.c 在旧窗口确认排空、
同一父代次、连接、成员、双向路径和服务授权仍有效、原始 credit 与
分发账再次闭合后，一次性接受第二段的 16 位基数 B。B 在 [300,65235]，
两段各 300 个位置，保留 65535 哨兵。旧 PSN、空隙和越界不得索引位图。
B+i 反解为业务 i，Host、HCI、A4 与末笔取消仍查 320+i，同一 i 的 PCM
样本仍为 0x1005+160i 起。原始 first_psn 不重写。观察包装器仍将原调用
原样交给 SDK，异常输入的观测拒绝不能当作 Controller 的实际拒绝。

`CC=/usr/bin/clang bash tools/ws63_audio/hi3372_peer/check_host_paths.sh <新目录>`
在 Clang ASan/UBSan 下 146 项通过（含两种尾部策略各 18 项新场景），
控制器、IRQ 和原厂回执为夹具。旧 120 份 bin/json 逐字节相同。见
`artifacts/ws63-audio/hi3372-restart-slots-host-20261228/` 下 paths.log、
compare-original.txt 和 slot-path.sha256。本次只验证所有权与映射，未据此
宣称源时钟、SDK 实装、真实发送或正常释放通过。

### 2026-12-28 RS01 同成员重新供给候选

RQ01 实际第二段第九笔目标已经过期，故只调整方格 G 的第二段 SDK DLI 序号。
不重新创建成员，不变更 309、G 无线时隙、加密、首段供给、接收策略、PCM、
credit 或门槛。G 的两段源仍在两次正式 START 之后各先收 400 ms，再按绝对
周期产生各 300 个 320 B/10 ms 位置。无新增 RF 采样。本项只允许一个新配对
窗口，故障即保留并先确认清退，不自动重试。四项独立核查为传输预约、
应用交付、实际消费、清退。目标转入未来不能抵消丢帧或错误的释放。

- 推导仅限已识别的 bmic 79ff4ed4…、组 8 成员槽 0、BN1、首笔 PSN 为零的
  有限段。令 A = g[+92] − m[+40]，核对末目标等于 A+299。按新鲜双读的
  m[+92] 事件 E，若统计段已翻转则去掉首个来自上段的 END。用
  N = E + START − 已配对 END 投影首个未见 START。差值仅可为 0、1。
  复查计数、相位、成员与授权，N−A 与源时钟推进差须小于两周期。
  此为排除陈旧输入的实验门限，不能作为同步误差界。暂留一个未见 START，
  B=N+1−A，正常 SDK 提交 B+i。没有直接写入 Controller 状态。
- 一次读时段严格短于 2 ms，必须在第二段首周期内。1 表示通过本机绑定，
  2～6 依序为身份、采样、投影、时限、最终绑定未通过。仅任务取样，
  64 B 的 RS01 不记录全部双读字段，状态不代替独立的原始时序复核。
  以同成员 RQ01 的 648 B 记录继续核对第 1、9 笔，仍可能观测到原生拒收、
  到期或其他原因丢失。原有 0x8001、早清退和跨组归还独立跟踪。

代码 81b675770 和 a22b0bf21。主机控制边界与 4 个构建驱动测试通过。
原窗口 83 项冻结输入核验一致，其中 44 份工具的原始副本位于
`hi3372-restart-slots-host-20261228/pinned-rq01.tar`，SHA256SUMS 哈希
336ffaa5… 属于整个主机证据目录。以下目录相对 artifacts/ws63-audio/。

`hi3372-restart-slots-sdk-20261228/` 的 commands.txt、verify.py 和
second-audit.json 记录实际 SDK 复现、签名正文与独立重复链接检查。
ELF 0f128ba7ba2a338ba1acceeb2faaab27bf7442e9ad9e45442d31f0dab777d68a，
签名应用 e6b8628bece7354f187d7c35e3d4c50fbd99ef662bbf770cdc1c5b50bfe4d2c2。
slot.asm 的 0x700604e8 进入绑定，0x70060c44 调用带归还复核的入口，
0x70060686–8e 将序号相加后以 320 B 提交。13 项 core、5 项 SDK 和原库
列表与 RQ01 一致。候选 1,213,712 B 超出旧区 1,296 B，297 页末尾保留
2,800 B。安装与恢复 FWPKG 的哈希记于
`hi3372-restart-slots-g-install-20261228/verified-pack/manifest.json`。
在本段记录时只完成制包、分区及 27 项主机检查，实际读写与交付另列。

RS01 预检。5a863cf6d 的一次 AP1 读回 [0x230000,0x3ca000) 与前次
逐字节一致，1,679,360 B，SHA-256
156b3fd00b530b574e5add3c54d2a817535c4ec338d19a769629315535340693。
无写入、复位，读前读后均 running。079ae652a 的 63 项解析测试和旧 31
个 G 对象、134560 B T 切片复算保留 RQ01 失收 1,001,336 µs 原判。
48 项窗口与部署测试（含前述 27 项）通过。新 50 个对象共 13,603 B，
RS01 64 B 在 0x60007110，RQ01 648 B 在 0x6000f800，另有两段 72 B
代码身份。三种 Tcl 预检通过。本次计划
`hi3372-restart-slots-20261228/plan.json` 摘要
05204e3380b35c55bec6fa02b964117234844c93c387a33bf115964d1c1eb721。
`hi3372-restart-slots-setup-20261228/armed.sha256` 固定 117 项输入，
包括双向交付与序号解析器。本段不包含实装后媒体判定。

### 2026-12-28 RS01 实测，原成员再次 START 恢复双向交付，媒体 FAIL

**边界与身份。** G 用 a22b0bf21 的方格应用及 79ff4ed4… 原厂 Controller，
T 仍用 22d2df89b 的 23121309（ELF 5f2e172f…、签名 c60655f9…）。
操作入口 1778c6e3c，实测时 HEAD c01483630，117 项冻结输入前后一致。
只写方格 [0x2d000,0x156000) 一次。原像、扩展页、末尾填充和整区
1,216,512 B 回读均已核验。写后 SHA-256
48b5280e09eb6950c9ba92459bb2f023dde723e620d4aaa8337805f50d169754。
安装脚本退出 0，外层 jq 把第一行设备身份当 JSON 失败。保留原混合输出，
单独运行 installed 重读回执与镜像验证成功，没有重烧。空闲与终态均取
50 个对象、两处代码身份并恢复运行。无新增 IQ。

**实板。** 方格 G／309 T，已鉴权加密，320 B/10 ms，400 ms 先收。
单轮、两段，不追加重试。组 8、标签 0、槽 0、G 成员 0xa2，T 本地
handle 1，B2 instant 50280。首次预约、安装与两端首图证据齐全。
同一通道两次 START、STOP，一次正常 RELEASE。两端各自时钟上的源区间和
首末生成跨度单列，单位 µs。每行生成与提交均为 300。

| 段 | 方向 | 源区间 | 首末跨度 | 正式有效 | 缺交付 | 有效消费 | 补零 |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | 方格→309 | 3001964 | 2989853 | 197 | 103 | 197 | 101 |
| 1 | 309→方格 | 3000671 | 2989966 | 247 | 53 | 247 | 53 |
| 2 | 方格→309 | 3001845 | 2991638 | 205 | 95 | 205 | 94 |
| 2 | 309→方格 | 3000946 | 2989396 | 250 | 50 | 250 | 49 |

正式内容错误、重复、已交付未消费、消费内容错误与 STOP 尾帧取消均为 0。
分向有效交付 402/600（67%）、497/600（82.83%），均未达 99.9%。
缺交付与补零按各自时间轴记录，差额不补造事件。G 四个传输边界的
序号与受理索引相符。G 600 次完成均已入账，最后一次在 DOWN 之前，
16 额度恢复、pending 0，Host 双向路径、成员及组已退。T 两次排空完成，
730 个原生事件 settled，600 票均 UNCONFIRMED，归还和收集各 600，
free 2、queued/inflight/done 各 0，父链断开。以上不证明空口 ACK。

**排程。** RS01 绑定耗时 536 µs，E411，首个尚未观察到 START 的组为
412。传输 PSN 基数从 0 切至 361，业务斜坡仍按第二段位置 0 开始。
旧锚 52，首笔目标 413，随后实读 n=1、9 的本地事件为 412、420，
目标 413、421。ΔSTART/END/E 均为 8，Δheads=7。四个目标数值
52/60/413/421 都与 T 的对应位置正式接收编号一致。该关系只在已核实的
父链、成员、两段和映射下成立。保留 RQ01 的 E351、E359 过期及超时失败。

第一段 n=9 双读 E59、START=60、code9=60，统计原点 0，不满足原判据。
n=1 的接收分类数也比配对 END 多一。分次发布是可能解释，无同刻 PC。
原四点关系 unknown，queue_issue 保留。RS01 的 verified 只确认绑定。
第二段分段复核仍使用 retained_schedule.project，没有订正任何原始计数。

**两类反向缺口。** E15–314、E375–674 各有 46 笔跨组归还，均无对应方格
回调，其中 42、43 笔在观测点已是本票链头。第一段 46 笔同时有本事件
0x8001/0。第二段只保存前 9 个装载事件的 RX 类别，跨组仅 1 笔同点可证，
另外 45 笔未知。同组缺回调为 E71/79/202/232/234/286/288 和
E436/488/591/618。不能据归还时刻断言未发或指认某种原厂错误。

T 的 RXPD 共 730，逐事件保留 E0…383，余 346 只有汇总。全窗合格非空
402、合格空 108、0x8001/0 共 115、0x8008/324 共 104、0xa000/327 共 1。
按原 A/B 规则 E0…40 拟合，E41…383 留出。102.4 ms 首个并列解 35.6 ms，
窗内 28/38、窗外 27/305，6 个并列解的窗内命中范围 28…37。
+40/+41/+42 的已知前项命中分别 3/49、32/49、1/48，配对分母各为
303/302/301。上述是相位关联，不能判定 Wi-Fi、Radar 或物理干扰。
本轮无新 RF、独立 MIC、校准单向时延或标准 0x0022 证据。

**证据与复算。** 相对 artifacts/ws63-audio/，下列 SHA256SUMS 前缀
依次属于 hi3372-restart-slots-g-install-20261228（eaa42d01）、
hi3372-restart-slots-20261228（e3883d0b）、hi3372-restart-slots-setup-20261228
（a0563d1a）、hi3372-restart-slots-result-20261228（0e674bdd）。
原始串口在 observe/23121309.uart.bin，方格终态在 observed-3372/，
原判据在 setup 目录 rs-review.json。result 目录 receipt.json 为分段补证，
independent/raw.json 保留按原始布局的交叉核对。仓库根目录执行
`bash -o pipefail artifacts/ws63-audio/hi3372-restart-slots-result-20261228/commands.txt`。
69 项主机测试通过，原始回执、分段与独立复算均逐字节一致。命令仅离线。

#### RS01 补证，沿用 6520ca7da 原判，无新增实板轮次

**原始记录。** 309 的 23 次 RX_STAMP 均有归属和两次一致的事件读数。
实际 ELF 的 0x286144…0x286168 与随固件封存的 stamp_selected 对应，
other 取前四次及其后每 8 次。E0…383 中 other 共 54，含 53 个
0x8008/324 和 E337 的 0xa000/327。后缀剩余 other 只可能为 0x8008/324。
实读顺位 56、64、72、80、88、96、104 对应 E419、458、511、550、621、
669、699。第二段区间 E413…712 含顺位 56…104 共 49 个，55 和 105 的
归属不确定。旧宽界 [5,51] 可独立收紧到 [49,51]，不推断未保存的逐包位置。

**条件外推。** 只用 E0…40 的 0x8001 拟合 100 µs 格点，按最小并列相位
对两段 QUERY_RX_MAP 斜坡位置计算回调缺口。三种周期在训练段均错 3 次。
各段比较范围均为 300 个位置，不跨 STOP 拼接。

|周期 µs|相位 µs|第一段窗内缺回调|第二段窗内缺回调|
|---:|---:|---:|---:|
|102300|36400|24/30|4/33|
|102400|35600|34/34|33/34|
|102500|35500|30/37|11/37|

102400 窗外仍缺 131/532，第一段窗内缺口含 26 个 0x8001/0 和 8 个
0x8008/324。第二段所有并列解为 33/34、34/34、31/31、31/31、31/31、
34/34。它支持连续的事件相位关联，不能判发射方、干扰源或错误位含义。

T 实装事件与对向条件轴重叠 263、262 个机会。跨组分别 40、39 笔，
在同事件均缺 T 回调，比较前一事件为 11/40、9/39，后一事件为 11/40、
10/39。按第二段全 300 票，跨组后 +40、+41、+42 再次跨组各 1/39、
29/39、3/39。两段合计 r8 低 7 位与按 **归还事件** 投影的中心序号
600/600 一致，按装载事件则 512/600。不能拿这 600 笔替代各帧实际发射信道。
各并列、分频段及未覆盖项见 phase.json。仓库根运行
`bash artifacts/ws63-audio/hi3372-restart-slots-refinement-20261228/replay.sh`。
该目录清单 38efafe4…，82 项主机验证，原 receipt.json 未改。

### TURN v1 通道接收与后发处置观测，主机阶段

沿用 RS01 的方格 G、309 T 和同一成员两段各 300 帧。要查的是原厂回调先后、
是否真正检查当前票和上张票能否在同一轮退休。保留旧的 92 次跨组与 11 次同组
缺交付。BOOT A/B 中 102.4 ms 周期与外部信号的相关性另行核对，不预先指定原因。

* 只有原保护配置 `--query-restart --vendor-turn` 增加此记录。三处别名分别将
  原始分派、flush、节点谓词交回原厂实现一次。保留原参数和返回值。记录只读
  现有 RXPD 样本与原调用已有的时钟结果。无新增时钟事务、控制器写入或应用 ISR 回调。
* 一次安装绑定原生环境、父代次、句柄和安装号。固定 768 行，每行六个 16 位字，
  单表 9240 B。退场后由任务每行 UART 至多输出 6 个事件。嵌套、缺证、计数饱和、
  溢出、同一次处置内部事件或时钟偏移改变均使证据不合格。不同事件允许正常跟踪校正。
* W0 是 RXPD+2 原值。W1 低 11 位是 DONE 时 +26 的高 11 位，
  bit11 表示 PD 来自分派 10，bit12/13/14 表示见 10/8/9，bit15 表示读到 PD。
  W2 bit14 有效时以其低 14 位及 W3 组成 30 位统计时钟，含当时偏移。
  该点在 RX 之后、FSM 上报之前，不是 RF 时刻。8 和 9 区分原始分派，保留其真实值。
* W4/W5 记在**装载**事件行。W4 低 10 位票号，bit10 原厂入参 a1，
  bit11 观察到首次 flush，bit12/13 分别为原厂对本票返回 0/1，
  bit14 看过其他头，bit15 同次先归还上一票。无谓词记录不等于返回 0。
  W5 bit15 有效，bit14 事件差，低 14 位减 8192 为相对期限的有符号 tick。
  不从信用归还推断 ACK 或正式交付，亦不从未看到谓词推断空口未发。
* `artifacts/ws63-audio/hi3372-turn-host-20261228/` 中 bounded-lsan.log
  为 13/13（新增九项及四项原回归），build-guards-path.log 为 18/18。
  EM、调度和原厂回调使用夹具。另对固定库 017a773c… 的副本实际提取三处别名，
  见 turn-alias.txt。保留早期夹具编译、沙箱 LeakSanitizer 和路径错误记录。
  命令见 tools/ws63_audio/README.txt。尚未验证最终链接、实装、真实事件或媒体。

### TURN 首个候选的构建阻断及独立审计

源码 5aeb6cd0a。首轮链接成功，签名应用 1,677,056 B，SHA-256
`2cce4e8707a1b44b91ccf87239e4fee27c6a6e96b36df0eb7ec935f2f8b68961`。
驱动退出 1，未制作发布凭据或写板。失败原因是 linked_rx_events 仍将
新增的 isr_cbk 别名送入普通构建规则，报 unexpected RX event native aliases
in ordinary build。完整目录迁入
`artifacts/ws63-audio/hi3372-turn-sdk-audit-20261228/first-link`，
原路径见同级 build.cmd，错误见 build.log。保留原结果和普通构建的拒绝逻辑。

本次只改构建审计。TURN 与 1440 B 入口互斥，原厂 evt_cbk 围栏检查保留。
以 map 输入段、nm 文本范围和 ELF 文件内实际六项数据表确认分派 8/9 到原厂
END 围栏、10 到 RX。检查原厂谓词顺序、真正的节点 free 和独立清队入口。
首个 ELF 的统计、flush 时钟返回地址分别为 0x34dec0、0x34e4ac。
这两处相对入口分别为 +8、+12，核验作用域限于固定镜像和此构建。
从工程根复现（Python 3.12）

```sh
WS63_TURN_BUILD=artifacts/ws63-audio/hi3372-turn-sdk-audit-20261228/first-link \
 PYTHONPATH=tools/ws63_audio:tools/iso_probe python3 -B -m unittest \
 test_rx_event_evidence test_device_server_evidence test_open_map_abi
```

rx-link.log 共 34/34。更改真实跳表字、错误时钟偏移、错误调用模式和
错误 PD 位来源都拒绝。相同文本的 config/LLCP 审计独立通过。
这不补发原失败候选的安装凭证，部署必须使用重新完整构建的独立产物。

### 自动抗干扰验收顺序，2026-12-28

TURN 使用 FT1，保留现有失败和固定窗口。下面按方格 G 与 23121309 T
逐项核验，不把物理层帧类型和同步链路丢弃周期记作同一个 FT。

| 项目 | 必要接入证据 | 独立验收 |
|---|---|---|
| PHY FT2 优先 | 交叉核对 bmic 签名镜像和 SDK 配组、标签与建链、309 B0/B2 解码及 TXPD/SED，按双方真实 MCS、带宽、导频和 Polar 能力求交集 | 先建新链，保留 FT1 对照，双向带载逐字段读回。空口调制、编码由独立观测另判。未确认配置时拒绝，单一命令受理不算生效 |
| 重传 | 以 BN、丢弃周期、组内实际反馈和可用收发机会计全时长 | 同一载荷与新载荷身份分开，核实实际重传、到期退休、重复抑制和迟到处置，不仅改丢弃周期 |
| 跳频 | 各实际物理信道按带载与空帧分别计机会、拒收及无覆盖，给出滞回、恢复和最小合法图 | 正常协商、双方核对生效时刻和读回，覆盖失效、撤销及回退，不用预测信道替代实读 |
| 周期避让 | 本地历史失收拟合、留出验证，记录置信度和漂移，优先合法错时错频重发 | 低置信度保持原档，禁止按单轮硬编码周期或单边移动时间基准。重传时仍检查播放期限 |
| 业务 AUTO | 沿用 airtime、service、business、资源租约与 radio planner 的同一配置身份 | 确认更新消息、实际安装／回读、旧代次事件隔离与失败回退后才开放运行期切换 |

每次只改变预先列明的因素。先检查能否保留 2 MHz、双向各 13 tick、
320 B/10 ms 及真实加密配置。任何必要变化都先核算含条件索引、协议字段、
MIC、CRC、分片、反馈、保护及父连接的完整时间和缓冲预算。保留原 r1、
2 ms、credit、鉴权和回调标准。分开计空帧／有载、0x8001、0x8008、其他、
无覆盖、正式内容、缺帧、重复、消费、补零、停止及资源退场。
Polar 对载荷的保护不能保证恢复未捕获的同步头。BOOT A/B 的外部周期信号
关联为追溯线索，不能据此确认物理碰撞、AGC 行为或每个原生错误位的含义。
E310 采样、同包身份、校准时延与标准互通分别判定。

### TURN 单片构建与部署前检查

源码 `fb394a635f089dbd3dbf2eca1b32b9f1fdb5f110`，完整 SDK 驱动退出 0。
复现命令、初始错误、输入身份和离线回执在
`artifacts/ws63-audio/hi3372-turn-sdk-audit-20261228/` 的
build-audit.cmd、build.log、candidate-pins.json、identity-and-stack.json、
final-rx-link.log 和 installation-tests.log。构建目录
`build-fangge-media-309-turn-20261228/`，清单 1529 项逐项复算一致。
首个失败构建与本次 ELF、bin、签名、符号表和反汇编逐字节一致。
头、清退与描述符原封不动。这里只增加 TURN 观测，不声明解决缺交付。

| 输入 | SHA-256 |
|---|---|
| manifest | fbbf9af5b760ffa1262ba5da84bae0868dc4b4da5b33a93a2c19cbfac4932402 |
| ELF | 9b362010d67b06ad87e37f0adc359a5f45f3baa20b0568432552cd3fa8d84ec8 |
| 签名 1,677,056 B | 2cce4e8707a1b44b91ccf87239e4fee27c6a6e96b36df0eb7ec935f2f8b68961 |
| FWPKG | 0682bbc46b5faf63501c34f977c6301dd8c306ab362d5c16d7c701fa1f349e5b |

重用首个同字节 ELF 对应的 .su，第二次增量链接没有新 .su。原分派新增
包装帧 48 B，清退包装 32 B，原谓词包装 16 B，统计取样 32 B，
退场任务 turn_report 192 B。map 留给 IRQ 的 2048 B 不变。
静态表 9240 B，连同上下文及对齐使 g_intheap_size 缩小 9280 B 至 187488 B。
这些是单帧或链接值，不是 IRQ 全路径峰值或动态堆实测。最终 ELF 分派表、
时钟和源守卫 34/34，部署原像与回执 4+13 项主机通过。没有实装结论。

安装仅针对 23121309 T。预计 [0x230000,0x3ca000) 写区，签名后 2304 B
擦除填充，加下一页 4096 B 原像作只读保护。先验证旧 RS01 双向已退场，
全读至 0x3cb000 两次、保存回退原件，离线复核后才允许一次安装。
首次异常停止。独立启动和第三次整区读回通过后才进入另行冻结的媒体阶段。

#### WS63 无线双角色矩阵

| 角色和场景 | 主动决策和回退 | 被动响应与证据 | 验收状态 |
|---|---|---|---|
| 301 G／305 T | 301 初选和更新 | 305 核验同一成员和父图、按期安装与读回 | 新 FT2 窗未执行 |
| 305 G／301 T | 305 执行相同策略 | 301 独立回报有效质量和适用范围 | 新 FT2 窗未执行 |
| 方格 G／309 T | 原厂 bmic 实际协商与写入 | 309 复核 B0/B2 实际格式、分槽、容量、原生 SED 与 TXPD | RS01 FT1 清退通过，交付失败，FT2 未执行 |
| 309 G／方格 T | 验证原厂接纳及本机决策 | 方格原厂接纳、实际安装与回调 | 原入口失败保留，未具备同级验收条件 |

G/T 共用质量记录，按接收方向、带宽、实测物理信道和有效机会作分母。
无覆盖、无效 RSSI、0x8001、0x8008、其他、重发和最终有效帧分栏。
无可验证的对端反馈时不预设对称链路。父链 0x0013 与同步子图独立核查，
方格 0x0209 的字段、发送方和实际接收处理未证实前不作同步更新依据。
以原厂机制做分类、剔除、恢复探测和滞回。G 记录选择和超时回退，
T 记录本地准入、拒绝和同步应用，两端均检查事务身份及旧事件。
正常与干扰环境分开，记录真实带载时长、正式逐帧、消费、缺帧、重复、
补零、校准误差、启停、故障恢复与全部 credit。
保留原有 99.9%、安全、长期、高格式与低时延目标。

### TURN 单次媒体试验预注册

T 安装计划 7527730a2528eb69600f9d7cb112c5fa9d40826c325bcd5f99de0523f7a9d22e。
T 整区通过才允许媒体。G 未换固件，复用已清退 RS01 的签名应用。
方格 G、309 T 开一条受保护链，正常 OPEN 一次，同一成员连续两次
START/STOP，最终 RELEASE 一次。每段每向预定 300 帧，320 B/10 ms，
G 先接收 400 ms，观察时长与实际发生器时长分列。维持 FT1、2 MHz、
13+13 tick、60 ms、r1、2 ms、credit。零重试，无 E310。
额外退场日志按满 768 行约 24 KiB，115200 8N1 至少需要 2 s，
T 的串口观察从 42 s 延至 52 s。只改变观察截止，不影响业务或清退期限。

先复核安装及前轮退场、G 独立空闲和全量签名。任何异常停止，
不追加启动或强退。分别检验原有生命周期、两段预约、正式应用内容与
数字消费。独立交叉核验原生 RX、分派、时钟、真实谓词是否访问、
归还期限和信用。未知保持未知。完整成功仍须满足 M0～M5，不以
记录完整或资源归零替代。工具前置 9 项、账本与记录 89 项主机通过，
日志在 hi3372-turn-install-audit-20261228。

### TURN 实测，首检早于期限与退场 WDT

**整轮 FAIL，执行一次，零重试。** 方格 G 沿用 RS01 原应用，309 T 来源
`fb394a635`。安装工具 `925dc7da8`，冻结工具 `7eb4c488d`，故障取证
`e231a50e1`，分账 `17aab2197`。启动前身份、隔离启动及原生读证均按原计划。
原始文件在 `artifacts/ws63-audio/` 下，以下均为 SHA-256。

|对象|标识|
|---|---|
|方格签名应用|e6b8628bece7354f187d7c35e3d4c50fbd99ef662bbf770cdc1c5b50bfe4d2c2|
|309 ELF|9b362010d67b06ad87e37f0adc359a5f45f3baa20b0568432552cd3fa8d84ec8|
|309 签名应用|2cce4e8707a1b44b91ccf87239e4fee27c6a6e96b36df0eb7ec935f2f8b68961|
|309 FWPKG|0682bbc46b5faf63501c34f977c6301dd8c306ab362d5c16d7c701fa1f349e5b|
|写前双读，含保护页|6c02700b26424a4998f8003c0511d5523023523588390856120c5435e2e31d35|
|写后整区，含保护页|6be38e34cbadb0a47924524791ff1a7c773a88adb1b8b81d8a3215a70ce6be33|
|TURN plan.json|b88ebabb11c085578cd0ef716d6c5484af4c6ee43b64c589b05eae5b1623108b|
|309 两次启动完整 UART|25ca81bb1533a541663f4be988ec84d5ea4e576d57efe09bc2c2237825fcdbae|
|方格 50 项故障终态回执|bd65424bec8f68d5a6a1e3849f279228926415a467ad904a3f390747f3cfe1af|

**实板**。写入区间 [0x230000,0x3ca000)，回读至 0x3cb000（不含），
1,683,456 B 逐字节一致。保留前像、恢复包及隔离冷启动。方格没有重写。
同一已鉴权父代次 1、组 8、标签与槽 0、方格成员 0x00a2、309 子句柄 1，
B2 instant 51000。G 实测第二段传输 PSN 359，首段预约基准 52，
第二段业务重新从索引 0 生成。额定每段每向 300 个 320 B，10 ms，
FT1、2 MHz、每向 13 tick，60 ms 缓存。没有新增 RF，CRC 解码和
唯一关联均为 0。以下时长均为源板同一时钟的观测，单位 µs。

|段与方向|源起点至停止观测|首末生成跨度|提交|正式有效|缺口|实际有效消费|补零|
|---|---:|---:|---:|---:|---:|---:|---:|
|1 方格→309|3000940|2989762|300|210|90|210|89|
|2 方格→309|3001595|2989406|300|195|105|195|103|
|1 309→方格|3000940|2989367|300|251|49|251|49|
|2 309→方格|3002175|2990015|300|243|57|243|57|

观察到的重复、错误内容、消费错误和已交付尾部取消均为 0。
补零单列，缺口并不都在播放轴开始后。G→T 405/600、T→G 494/600，
两方向均未达标。未测跨机校准时延。T 各段与 G 端计数、双向内容索引、
原生 729 行、稀疏样本、首 384 行与 TXPD 600 个票据联合验证。
按不变的序号偏移，G 两段对应 E52..351 及 E411..710。T 端前一段见
45 次 0x8001/0、43 次 0x8008/324、2 次 0xa000；后一段分别为
53、47、5。这是掩码和原始长度，错误描述符中的长度可能陈旧。

**首次处置与末次归还**。全部 600 次首检都在编程事件内、模式 1。
101 次跨组（46、55）里 95 次为 0x8001/0，6 次为 0xa000。
本地首检相位 3～5 tick，距截止 13～16 tick，实际调用所选节点的回收
谓词且都为假。编程后返回时 86 次链头已是本票，15 次可对应前票。
这些票据在次组归还，均缺方格对应 DLI 正式回调。499 次同组归还首检
已到期，未取该谓词，实际回调 494。缺 E105、216、285、376、608，
其中 E285 为 0x8008。不能用上一票占头单独解释跨组缺口。原厂处置时间
是带平移的本地粗时钟，不代表 RF 包起止或对端接收资格。未强退任何票据。

**条件推断**。首 41 组训练锁定最小并列相位，三组候选在第二段帧窗内
的漏收分别为 102.3 ms 11/32、102.4 ms 30/35、102.5 ms 11/36。
102.4 ms 窗外 75/265。两段跨组在 +41 的复现分别为 21/38、27/49。
按 T 实测初始子图、零子图切换和原模型投影，600 次 r8 低 7 位都与
归还事件预测索引相符，503 次与编程事件预测相符。没有证实现场外来
信号来源或同频道碰撞。不把这个周期直接写入决策。

**退场及失败边界**。T 两次 STOP 回执、RELEASE 回执和真实通道清退可见，
发送归还与 Host 取完成均 600，空闲 2，全部 UNCONFIRMED。G 0xA4 交接
与完成记账各 600，成员、组及两个路径已清退，额度回 16，父连接已断。
T 在最终打印 QUERY_VENDOR_RADIO_CRC 后只输出下一行开头，出现
`APP|exception:8000000c` 和 `Reboot core:2 cause 0x2008`，自动重启。
正常退出验收拒绝，原始异常见 observe-attempt/failures.json。原解析器
缺少最终交接、QUERY_VENDOR_RADIO_MAP 和 CTRL END，保留其失败。
只按首启动 [0,186074) 原字节、两次父采样、B0/B2、首末安装及方格原记录
补充分账。没有补写收尾事件。新启动只采到广播 event 3，须独立核实，
不能沿用上个启动的清退结论。

**静态核对**。SDK non_os_reboot.h 的 0x2008 是芯片 WDT。
build-fangge-media-309-turn-20261228/linked.asm 中 mepc=0x2a4980
落在 hal_uart_ctrl，ra=0x2402ec 返回 uapi_uart_write 的轮询分支。
schedule_loop 水位 0xdb8/0x2000。T 断链标记从字节 12830 开始，
至异常前至少打印 173244 B，115200 8N1 仅传输已约 15.04 秒。
TURN ELF 未启用退场节流。长同步打印是明确风险，未取本轮逐次 Idle
喂狗时刻。下一候选复用正式退场门后按行让出 CPU，不延长看门狗，
不改活动期、重传、信用或清退条件。

**重放**。主机 64 项通过，含当地归档的六项拒绝变异。正常入口保持 FAIL。
旧工具首个缺字段、初次分账错误及修正结果分开保存，使用 bound/ 下四份
结果。原始试验目录保持不添加文件。代码和历史依赖按 17aab2197 核对。

```sh
a=artifacts/ws63-audio
r=$a/hi3372-turn-result-20261228
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
(cd "$a/hi3372-turn-20261228" && sha256sum --quiet -c ../hi3372-turn-result-20261228/raw.sha256)
out=$(mktemp -d)
sh "$r/replay.sh" "$out"
for part in ledger turn report phase; do cmp "$out/$part.json" "$r/bound/$part.json"; done
```

### TURN 异常后的未建链监听（309，独立于媒体成绩）

`turn_idle.py` 在 26fb2e394 及 125a943c1 记录的两个取证入口见
`artifacts/ws63-audio/hi3372-turn-{idle-309,init-309,idle-audit}-20261228/`。
TURN 映像的初始化把 endpoint.session 设为 1。第二次只读核查两点均未见被检查的
连接、SSAP TL、广播、HCI、LLCP、媒体或底层引用。Host 发布/执行计数从
180854/180853 进至 180980/180980。采样间有真实进展，不能证明连续静止。
Host、SLE 栈和预绑定 watch 仍启用，原 needs_review 及同次启动禁止复用不变。
独立故障恢复必须另外确认对端静默、设备独占、完整前像和保护区。

对新固件的修正只作用于从未连接的已知对端服务器。未收到连接回调时 mailbox 的
BSS 连接号 0 也可能是合法句柄，不能将它传给要求未分配标志的属性回收入口。
仅在明确 STOP 及 REMOVE 回调、无父链、无鉴权/业务占用后传 UINT16_MAX，
在原生 watch 释放的临界区内再次核查连接、发现、所有者和代次。迟到连接、
未完成回调、可疑引用保持占用。没有改写已连接的清退判据。
`hi3372-unbound-guard-20261228/{compile,ctest}.log` 记录 18/18 个主机
ASan/UBSan 测试通过，包括空闲、迟到、活动连接及未完成属性四支。
实装与清退需在新候选单独验证，原 TURN 看门狗失败保留。

### 同一个 B0/B2 事务的 FT2 候选（P0，尚未实装）

* G 的公开时长例程首次 AP0 读因时钟门控拒绝，原记录保留在
  `artifacts/ws63-audio/hi3372-ft2-rom-20261228`。ae7f1a40f 的
  `hi3372-ft2-phy-code-20261228` 是已清退后独立启动的 AP2 指令取证，
  仅核对公开代码与边界见证。重放 `python3 -IB tools/ws63_audio/hi3372_peer/phy_boot.py review`。
  主机回执 `hi3372-ft2-phy-host-20261228/receipt.json` 开头含占用检查输出，
  操作状态查原始 exit.json、result.json。方格应用未在此轮发 PCM。
* G 的 cd351516b 构建使用新组，原厂 0x2811 申请 2 MHz、FT2、QPSK、
  MCS6、Polar 3/4、导频 4:1。复现入口 `bash tools/ws63_audio/hi3372_peer/build_ft2_g.sh <空的新输出路径> cd351516b`。
  封存在 `hi3372-ft2-p0-{sdk,host}-20261228`。ELF SHA-256
  `2358ce4282a13a87ab39f3405db2780b16c43cb3cc10db2e145d72a86c43bd2f`，
  签名应用 `46b43d2cc98ac6f709a7ff81ad6395d0cbd703a6bf8e51a1cbfe494481728c7e`。
  仅改候选构建参数及取证。重发丢弃周期、每组新包数、事件数仍各 1。
* 预算推导按双向每片最大 327 B、另计 4 B MIC 和 CRC24。G 原厂整数换算
  初步预测每向 1152 µs，11 tick 减之余 223 µs。标准时长模型为 1182.5 µs，
  加 125 µs 也需 11 tick。保留原 5 ms 相位和提前量 4 tick，预约共 26 tick，
  首图检查另加 250 µs。B0 两边残余、时隙、父代次、实时安全、定时与首图
  仍须逐项通过。字段不合或未绑定时拒绝。P2 只保留模型，禁止装入。
* T 在原 LLCP 和安装入口接入单一实验档。没有从 B0/B2 猜出 MCS，须独立核实
  同一 G 的实际配置。SED 92/126/154/168 掩码期望分别 4101/002a/4000/0800，
  驱动格式为 2/2、带宽选择 1/1。实际节点发布前核对原生 PD18 低 6 位为 02，
  仅修正该节点的调制与编码低四位为 0a，保留导频与高位。异常不能强退描述符。
  本机读回不能证明空口使用了 MCS6。原 FT1 与独立 4 MHz 路径保留。
* 主机 `hi3372-ft2-p0-t-host-20261228/{compile,test-phy}.log`，
  Clang Debug、AUDIO_SANITIZERS=ON，2064/2064。含 223 µs 固定值、边界、
  未绑定、动态父链、构造/回读漂移和旧档回归。LM、分配、原厂写入与调度
  由夹具模拟。真实 T 选择位与保护身份检查、SDK 联接、实板和 RF 尚未验证。

### FT2 P0 首个安装候选与退场条件（2026-12-28，未连板）

以下文件均相对 `artifacts/ws63-audio/`。原 FT1 TURN 异常、RS01 通过项、
标准建链和本次原厂兼容分别保留。P0 是同步单播 PHY 类型 2，双方向 2 MHz
MCS6 QPSK、Polar 3/4、导频选择 0，BN=1，冲刷期限仍为 1。只改变所需
物理层与相应预约，保持鉴权、加密、MIC 和 320 B / 10 ms。不能同时据此归因 FEC。

* G 侧 `cd351516b`，`hi3372-ft2-p0-sdk-20261228/`，ELF 2358ce42…，
  签名应用 46b43d2c…。原 bmic 79ff4ed4…，两处原厂表以
  `hi3372-ft2-phy-code-20261228/` 的独立启动留存复算。
  `hi3372-ft2-p0-g-tools-20261228/budget.json` 对 327+4 B 上限另计 CRC3，
  原厂取整每向 1152 µs，留 223 µs。严格预算上界 1182.5+125 µs，
  每向 11 tick 尚余 67.5 µs。预期 B0[35..40] be0adf00df00，[48..49] 1105。
  P2 的 9 tick 按相同口径差 11.5 µs，排除。G 的控制选择值和硬件字段分开。
  仅允许走正常配置去取得原始证据，预算本身不批准启动或宣告实际生效。
* `hi3372-ft2-p0-g-install-20261228/verified-pack/` 在独立进程复验，应用范围
  [0x2d000,0x156000)，RS01 前像 48b5280e…，新 1943f51e…，末 2160 B
  原样，范围外包内容逐字节相同。install fa647aaf…，restore 99e7e89e…。
* T 侧 `202d31107` 核实际 FT2 同步字及选择位，`cfce087cb` 绑定构建参数。
  `hi3372-ft2-p0-t-host-20261228/test-sync.log` 2087/2087，主机夹具。
  `hi3372-ft2-p0-t-sdk-audit-20261228{,-r2,-r3,-r4,-r5}/build.{cmd,log,status}`
  保留原命令和各次失败。重现只替换输出为全新目录。第一版被旧的 PSK4M
  互斥挡住，`2260dd8a2` 修正组合约束。第二版跳转表前两个 ff 对齐字节，
  `1311d8c42` 按实链指令和表址审查 33 条边。第三版身份函数折叠，
  `1e6d49033` 合并复核入口。第四版 T 专用镜像裁掉 G 提案和标准 0x22，
  `359c2b1fa` 区分角色并逐边核查受保护的原厂 B0/B2、首图、父链和同步字。
  原标准入口的要求独立保留。
* `build-fangge-media-309-ft2-p0-20261228-r5/manifest.json` 8efc6b27…，
  1562 项散列一致，ELF 3b75fe52…，签名 89ece8b7…，FWPKG 9715bc96…。
  构造后入队前的 PD18 低六位要求 0a。要在同一事务检查 0x61/62、B0/B2、
  双端 SED、逐包身份及收发结果，不能由指令或 SED 推出空口已用 Polar。
* T `hi3372-ft2-p0-t-host-tools-20261228/plan.json` 31d407ac…。
  `turn_quarantine.py` 只允许隔离维护，旧异常复位和旧监听未注销不变。
  309 不与方格配对时双读 [0x230000,0x3cc000)，411 页完整回退件必须包含
  [0x3ca000,0x3cb000) 非空旧页。仅烧录上述前 411 页，第 412 页仅作守卫。
  独立新启动须有未绑定超时、广播停止与移除、预绑定注销和被动退场，
  再核整区及守卫，无自动重试。这里只验证维护，无媒体。
* 复现工具见 hi3372_peer/README.md，主机 49/49 见
  `hi3372-ft2-p0-g-tools-20261228/release-tests.log`。G 实装和联合窗口另行冻结，
  两端互通、空口编码、时延与交付率均待实测。

### FT2 P0 同成员窗口预注册

* 仅一轮，原厂签名方格 G，23121309 T。T 隔离维护的完整双读、恢复件、
  整区安装和静止是前提。固定两端及工具身份后，方格整读、烧录、整读，
  空闲时读回 52 个对象。一次受保护 OPEN、两次 START 和 STOP、最后一个 RELEASE。
  重启保留原成员，按 RS01 区分业务偏移和传输 PSN，首窗先收 400 ms。
  每窗每向目标 300 帧，名义 3 秒，实测以各自时钟记录为准。
  G 30 秒、T 60 秒是观察期，T 加长只覆盖退休后分批输出。
  接收缓存 60 ms、本地派发门槛 2 ms、r1、队列及 credit 不变。
* 实测判据按同一父代、成员、B0/B2、0x61/62、有效图、方向和实际时隙绑定。
  G 原厂 SED 选择与 T 原生读回、T 首批 TXPD、两端非空机会分别核验。
  未经独立空口确认仍不得声称逐包调制／Polar 全部实证。
  G 接收与 T 接收分两窗列正式回调、逐帧正确数、缺失、重复、实际消费、
  补零与停止取消。与原 FT1 同判据，不以合计平滑某方向断档。每方向
  99.9%、零内容错误及重复、校准延迟和长期要求继续有效。单轮不能代替长期验收。
* 不增加 E310 采集。拒绝、故障或超时不自动追加测试。记录两端退出和
  已归还、仍持有的对象，保留全部失败。T 的静止与配对边界同时满足后才
  取 G 退休快照，0x2804 单项成功不足以确认共同退场。主机边界检查只用
  隔离夹具，旧 FT1 不重新归为 FT2，运行命令和副作用见 hi3372_peer/README.md。

#### 309 维护实测与联机入口

`21b5ebeb6`，实装一次，0 次配对，0 音频帧，0 IQ。
`hi3372-ft2-p0-309-install-20261228/` 下 preimage309 与 confirm309 两次
独立 AP1 均为 29b1e8cb…，完整 411 页恢复件 6be38e34…，含原末页
58e9dce6…，恢复回执 98779116…。串口写入成功，复读应用 9ae8b711…，
含第 412 页整区 9f5277e4…，未改变守卫 1eb7e3ed…。可将
ws63-audio-sign.bin 追加 1920 个 ff 和 rollback309/guard.bin 后，直接与
readback309/application.bin 比较。安装回执 `installed.json` 为 58631b7b…，
用 `ft2_p0_t.py check` 离线重验。原始 boot309 UART f24e1dbb… 显示无父链
stage=99、STOP/REMOVE 各一次、PREBIND_RETIRED 的三个队列计数为零、
PARTIAL_CONTROL_RETIRED conn=65535 acquired=0。新启动的无对端注销
实测通过，旧异常不变，不能推断协商、正常 RELEASE 或在原启动复用通过。
独立字节对账见 `hi3372-ft2-p0-t-host-tools-20261228/independent-bytes.json`。
联机入口连同验收器主机 62/62，见 `hi3372-ft2-p0-g-tools-20261228/paired-audit.log`。

#### 2026-12-28 方格 G／309 T，FT2 P0 一轮，媒体 FAIL，已封存

本节路径相对 `artifacts/ws63-audio/`。执行入口 `cadf2ef3d`，
`hi3372-ft2-p0-20261228/plan.json` 摘要 10f283bb…。
仅一次 OPEN，两个 START 共用成员，两个方向每段 300 个 320B／10ms 位置。
无重试，未启用 E310，零 RF 解码或唯一配对。60 s 仅为观察窗。
G 源 `cd351516b`，签名 bmic 79ff4ed4…，ELF 2358ce42…，签名应用
46b43d2c…，P2 于 [0x2d000,0x156000) 前像 48b5280e…，回读 1943f51e…，
1216512 B 全比对相同，保留末 2160 B。一次 PMU 启动命令退出码非零的原记录
保留，另有原厂加载器握手、整区回读、应用及 BT 代码身份、运行核与退场快照。
见 `hi3372-ft2-p0-g-install-20261228/` 及 `hi3372-ft2-p0-window-tools-20261228/g-bytes.json`。
T 源 `359c2b1fa` 对应 r5，签名 89ece8b7…，含守卫回读 9f5277e4…，延用上节。

|实板方向及段|源运行 µs|首末生成跨度 µs|有效回调 / 300|未交付|有效消费|补零|
|---|---:|---:|---:|---:|---:|---:|
|G→T 1|3000732|2988990|56|244|56|243|
|T→G 1|3000502|2988581|241|59|241|59|
|G→T 2|3000434|2987621|235|65|235|64|
|T→G 2|3001870|2990016|251|49|251|49|

已交付内容错误、重复、消费内容错误和已交付后取消均 0。G→T 为 48.50%，
T→G 为 82.00%，均未达到 99.9%。每段 T 未交付和补零差 1，保留消费窗口
边界差，未补造两次补零。T 消费无序号位图，不能逐包判定准时或跨端时延。
T 周期准入 291、派发 291、过期及溢出 0。接收成功不回填 TX 结果。

- **直接观测**。DLI 0x61/62、Host、受保护 B0/B2、组 8 标签 0 槽 0
  成员 0xa2，2 MHz、PHY FT2、MCS 6、pilot 0、2×11 tick、BN1、NSE1、
  丢弃周期 1。T SED 两向 format=2，1454 次检查 mismatch=0。
  TX_PD 低位 2→0x0a，725 次检查、600 次写入、0 fault。
  G 四个安装读点 reason=2，旧检查在 FT1 子同步字比较处退出。
  G 实际 SED、最终 PD 及空口 Polar 3/4 均缺独立证据，不能从 DLI 成功代推。
- **独立清退证据**。同一成员 STOP/START，第二段传输 PSN 359。两轮 STOP 后
  正常 RELEASE，路径撤销，G 原厂 0x2811 和同组 0x2804 的 Controller 完成均 0，
  Host 组已移除，额度恢复 16。通用 ledger 的 g_group_removed 仍为空，组证据
  来自独立原始事件。T 600 笔提交、装载、归还和取走，free=2，全部
  UNCONFIRMED。跨组归还 57/47，G 缺回调 57/47。同组 243/253，各缺 2。
  退场控制台本轮 boot_count=1，不能据此关闭历史 WDT。
- **冻结判据原样保留**。`hi3372-ft2-p0-result-20261228/frozen-review.json`
  6c83d9c5… 原三项错误，normal_release 与 media_pass 均未判定，原命令重放相同。
  原始 309 UART 4ac8f241…，G 52 个对象目录回执 fd878566…，全输入清单
  7a30d958…，结果目录校验清单 39a5ab43…。新增离线
  `ft2_p0_join.py` 输出 `census.json` 22f98de8…，命令见工具 README。
  16 项主机与留存回放测试通过。以上独立结论不覆盖原记录。
- **重放口径**。T 两次父样本同身份均 freshly revalidated。第二次旧样本复核
  -7，两个采样远端时间 51520/59520 位于已核对的新旧图两侧（56240）。
  admission revision 1 的 3500 µs 预留未跨该点。支持旧图失效解释，不能从
  -7 唯一反推原因。TURN 360 与 366 两块间第 527 行是完整晶振更新，原位保留，
  单独复原分帧并逐行反查。错误桶只有 8 个，溢出 2。用连续 726 事件交叉
  验证，额外两笔 E525/646 原始 0xa080、掩码 0xa000，raw11 为 327/304，
  未恢复未留存字段。全程正常零长 286、正常非空 291，0x8001/0 有 111，
  0x8008/324 有 30，0xa000 有 8。错误长度不解释成实际业务长度。
- **条件轴及推断**。E50..349、409..708 正常 324 B 与 T 正式回调位图
  逐位相符。两段正常零长 178/0，三类拒收按上述顺序 53/9/4 与 41/21/3。
  前 270 个位置正常非空 33，最后 30 个为 23，末次正常空在 i269。
  首段 i1..269 前组为正常时本组 3 有效、171 空、36 错误；前组为
  0x8001 时 25 有效、3 空、22 错误。均为回顾性相关。
  首段受理 n=1/9 后的稳定读点目标 50/58，E50/58，START 51/59，
  heads 1/3。第二段 n=1 无效，n=9 目标 417、E415。首笔 i0 实际有效。
  这些任务读点不能确定入队相对于 START 的先后。两段 G 业务、Host/HCI
  提交各 300 笔，仍缺少按期取队和实发证据。优先判别首段供给相位与
  无线事件预约的关系，独立看上一组结束、反馈和取队。

#### P0 的同步字观察缺口与 F2P2

签名 bmic 79ff4ed4… 与对应反汇编比对 17 段 314 条指令。0x3ddc8 安装路径
在 +192[11:10] 和 +134[14:13] 写选择字段。0x3dc64 按两个方向判断。
帧码 0 的写入路径用 SED+6、+8，两向选择均为 2 时不能要求这里非零。
0x3dda8 按帧码 1 调 ROM 0xaec90，随后依次以子 SED 字节偏移
198、200、194、196 抽取低到高半字。ROM 函数体不在该签名镜像内。
与本机 T/XS 10002-2025 V2.2.0 印刷页 12、13、23 的 PID 与同步序列对照，
运行值须由两端实际读回确认。静态复核输出在
`hi3372-ft2-phase-design-20261228/bmic-sync64.json`（3d2e5fdd…）。

新 F2P2 仅首窗四次、任务内受保护的同一成员，保留原始身份与前后事件、
保护使能、重读和拒绝检查。96 B 结构的重复事件字改存同步字高部，低部在
ISC1，独立版本拒绝混读。两向选择和两次完整同步字必须一致。只在同代次
B0 两方向 PID 绑定后核对参考序列。不从旧 32 位关系推断 FT2 安全配置。
原 F2P1 与 FT1 均保留。构建开关默认关闭。主机 15 项 Python 和三组 C
Sanitizer/Os、非法开关拒绝通过。首次沙箱 LeakSanitizer 无法在 ptrace 下运行，
在正常主机环境执行相同行为成功，保留 f2p2.log 与 f2p2-asan.log。
SDK、实板、逐包 PD 和空口均未计入本节。

#### 首段相位候选 PH01

只改变 G 第一段相位。原生 START 计数的可见边沿只能在读取区间内定位。
固定 bmic 0x3cd22 增加 START，0x3d9c2 增加正常 END，成员和组的进度
经不同路径推进。0x3c124 以 g+44 初始化 g+92，BN1 的调度项、时刻余量
和 0x3c236 等分支可能选择后续目标。实际选择由 g+92/96、m+40/376 和
原生事件证据确认。不能直接把任务看到的 E 或组进度当成首次预约。

接收开启、已借用原路径后，G 在第一段按原 owner 双读 m+92/124/148/196。
仅允许同一统计段的单个 START 增量。准备不超过 14 ms，至多 16 次有界采样，
单次双读严格小于 2 ms，跨点夹逼最多 4 ms。连续边沿不明、超时、静态配置或
成员身份不合均拒绝本次启动并进入原故障处理。准备期间保持 sink 和连接有效性
检查。以第二点实读结束为第一段 400 ms 先收起点，单列准备时长，不把准备
计入 PCM 源时长。延用 10 ms 绝对节拍，第一段 PSN 从 0 开始，第二段按
原 RS01 重新计算。未改变 B0/B2、生效时刻、加密、FT2、带宽、重传与缓存。

首段第 1/9/250/270/290 个源位置保留生成、调用前后、最后消费和双读的
成员事件、组进度、START/END、目标、heads 和深度。目标属于当时观察值，
提交前不能归给新帧。只在任务内有界读取，不等待取队，不跨链改写。
首轮与对照仍有观察开销差别，需报告实测，不从单轮判定因果。
`hi3372-ft2-phase-design-20261228/phase-{fixture,duplex}.log` 为 16 项 Python
和 C 夹具，包括接收先于 lead、21 组边界、两次各 300 帧、过期与跨读。
无线和异步控制为模拟，SDK 构建、实装及实测另验。

### PH01 一次实装对照冻结（2026-12-28）

G 源码 `328de4032`，`hi3372-ft2-phase-sdk-20261228/` 的 SHA256SUMS
`22589c3190f6742733b9406e1bb4917fe025a2b33dc558a8b40c1b77b4b9fb8a`。
同一 bmic，ELF c3394f3e…，签名应用 94ef3e19…，应用区 [0x2d000,0x156000)
预期 f857d42e…，尾 400 B 不变。FWPKG 03e8d966…，恢复包 fa647aaf… 对应原 P0。
T 沿用 309 的已读回 9f5277e4…，签名 89ece8b7…，不改写。
`hi3372-ft2-phase-design-20261228/phase-host.log` 的 21 项主机检查通过。
53 个 AP0 对象仅覆盖 14331 B，PH01 地址按本 ELF 定位。此处未做实装断言。

`ft2_phase_window.py` 固定一次正常 OPEN，同一成员 START/STOP 各两次，最后 RELEASE；
每段两端各 300 帧，名义 3 秒，G/T 观察上限 30/60 秒。仅改变 G 首次供给相位及必要观测，
沿用 FT2 P0、400 ms 先收、原 PSN、调度、保护、期限与资源。保留原 P0
`census.json` 及原 FAIL。前像、控制权、回读、启动、关联、退场任一异常均停在相应阶段，
不重跑、不追加 IQ。记录首次相位夹读跨度、目标组与 START 边沿、零长/带载及错误分布，
分别检查正式双向逐帧交付、消费、资源、重启、64 位同步字和内容，保留 99.9% 及校准时延要求。
接受后采到的目标不反推入队时刻；单次计数改善不能证明调度因果或 Polar 空口编码。

### PH01 单次对照实测　首段正常空帧消退，第二段在 PSN 绑定前中止

2026-12-28 UTC。方格 G 源 328de4032，309 T 源 359c2b1fa，操作员 ff245460c。
计划 70f32cea…，337 项清单 ddb654a1…，一次窗口、无重跑，未操作 E310。
实装前 297 页逐字节等于 P0，实装后等于签名应用加保留尾部 400 B。
启动、前后像、复位、空闲/退休和双 UART 见
`artifacts/ws63-audio/hi3372-ft2-phase{,-g-install,-sdk,-setup,-design,-result}-20261228/`。
其中 design 的 frozen-review.json 仍有 prior_result 和 TX 原始状态两项错误。
result 清单 b46242d2…，input.sha256 897b9036… 对应 230 份原件，
joint.json cd016e00…，tickets.json 8fdebb56…，23 项主机回放通过。
仓库根 `python3 -IB tools/ws63_audio/hi3372_peer/ft2_phase_result.py`，
另用 `ft2_phase_tally.py --events`。保留首次独立入口缺导入路径的空输出。

|实测方向|源运行 / 首末生成间隔 µs|提交|正式有效 / 消费|已提交中缺交付|补零|
|---|---:|---:|---:|---:|---:|
|第一次 G→T|3003291 / 2989882|300|221 / 221|79|78|
|第一次 T→G|3000607 / 2988353|300|249 / 249|51|51|
|第二次 G→T|未生成|0|0 / 0|无分母|0|
|第二次 T→G|417753 / 408789|42|24 / 24|18|10|

四项有效交付均逐帧检查内容，未见内容错误或重复，有效消费计数不含补零。
T 第二次尚有 258 帧未生成。G 第二次收到的 7 项 stopping 在 ICB 边界单列，
未当成已交付后取消。双向均未见已交付取消。T 首停 eligible/consumed=4/4。
不把观察时长或 G 第二次失败路径用时 1327 µs 计为 PCM 时长，不判校准时延。

实板见同成员 0xa2、两次双向 START 和 STOP、最终 RELEASE、两路径移除、原厂
0x2804 回执及 Host 注销。方格 300 次 Host/HCI 和事件 9，额度回到 16。
T 返回/收集 342/342，free=2，均 UNCONFIRMED。现场 #342 在 E417 编程，
E418 暂停后归还，0xfd 缺 bit1，另 341 项均 0xff。唯一的非零清退上下文由
TX_RAW_SOURCE 及逐票条件共同确认，不能单凭 r8/r10 归属。严格轨迹仍失败。
G 缺第二段 A4，原双段完成判据为假。分层回收证据不授权复用旧启动。

独立核验。首个父图发布内容相同，第二次父采样前 revision 2 正常生效，
旧引用返回 -7，新采样和绑定成立。B2 首次预约未跨切换。T 的 431 组全部结清，
固定子图与读回一致。四处 G 实读 FT2 同步字对应本次 PID 0x3c59d1，
T 四半字一致。保留原档位和调制设置，未独立验证 RF 或逐包 G 编码。
G 首个可见边沿 E10，名义 E50，实际首目标 E51。G 首笔、第九笔后目标为
E51 和 E59，heads 从 0 到 8。ISC1[2] 双读仍未看到 E51 START 计数增加，
按本地 33606 Hz 两端合计扣 60 µs，提交及 A4 记录到该计数可见分别至少
4017 和 2350 µs。不能把此值当空口或控制器的可用余量。后 3 个 PH01 点已
跨统计段，保留原值。E51..350 正常非空 221 项与 T 正式位图逐位一致。
对照 P0 正常空从 178 到 0，拒收 66 到 79，其中本轮 0x8001/0 有 47、
0x8008/324 有 28、0xa000 有 4。单轮支持提前供给的方向，尚未确定因果。

静态证据。conditions.json 由 MappedImage 重核原 bmic 57 段共 5832 B。
0x3c124、0x3c0f4 首锚受两次余量比较影响，排程项初值推导 10 tick，
未读实效。0x3cd5a 先经 0x3cb08 检查待发项到期，0x3cd68 才取队。
不能把受理或目标更新当作已装载。新 ELF 的 bind_restart_slots 在
0x700610ec / 61100 / 61108 检查第三次归属、双读、会话，再于 0x70061114
写状态 4，见 rs.asm。第二段实读 status=3，首份 E410、starts/ends=8/9、
base=51、offset=0、target=350 均已写。由此排除先前两次归属检查和后续
PSN、时间、提交门。未保存第二份读数，无法确定剩余三处的具体一处。
后续只在身份和两次读数证明为同组的单 START 边沿时重新双读一次，
原 2 ms 总限及全部准入不变，不能按推测的 360 或 361 固定传输序号。

### 2026-12-28 RS02 单窗口冻结，第二次 START 的只读边沿鉴别

PH01 的第二段停在 RS01 状态 3，首读有效，不能由一份样本断言跨 START。
仅方格 G 应用更新至 `4c228cfa4`。实际 SDK 构建与两次 ELF 审核通过，
签名 1216208 B，安装区 [0x2d000,0x156000)，保留原尾部 304 B。
文件在 `artifacts/ws63-audio/hi3372-ft2-edge-sdk-20261228/`，安装和恢复包在
同前缀 `-g-install-20261228/verified-pack/`，命令见工具 README。
主机 17 项构建及布局测试、C 内存检查与优化构建、31 项观测回放通过，
记录在 `-design-20261228/{as2,all,pack}.log`，保留首次沙箱 LSan 错误。

| 身份 | SHA-256 |
|---|---|
| SDK SHA256SUMS | d09ac151148a226dc2f7eca5bbc7b0541e7971f075d812a0d904502cf46053af |
| ELF | 1476b9cdad657709171d1f6162af4df002bc0d375a363b9e53b3bd2a70d93422 |
| 签名应用 | 6a2177ccdc1d5279f9f1fd01ddc05ebcc00ea0fe19b6a5516c7993524a620bff |
| FWPKG | 2fa8de257a07b1e79c046ef60677c8f96a6f3baa123891c7b9a1bbde3e45accf |
| 预期整区 | 472cc40dbaf3a9584900c171b09720e1d61cfe3f0bbba85ad0fcf5cd913b1fd9 |

方格 G、23121309 T，仅一轮，单次 OPEN、两段各 300 位置、每段标称 3 s、
一次最终 RELEASE。沿用 400 ms 先收、FT2 P0、加密鉴权和 MIC、同组、BN1、
320 B/10 ms、60 ms 缓存、原时隙、交付及 credit。无额外采样、无重跑。
首段 PH01 不改。第二段保留两次读数，只有同一成员、同一事件、其余 58 B
相同且两次均符合原预约序号与时间约束，仅 START 前进一格，才读取第二对。
要求新对完全延续前一末值，不发生二次变化，全程仍小于 2 ms 且在原提交期限内。
同一承载只允许一次绑定。未跨边沿时即使成功也不算实板覆盖重读分支。
所有原失败保留。区分绑定、双向真实交付、内容、消费、补零、退场及每张票核验。
任一真实路径缺证保留失败或未知。未执行前不记任何硬件通过。

### 2026-12-28 复查 FT2 P0 的信道质量分母

只重放 `hi3372-ft2-p0-20261228/observe/23121309.uart.bin`、
P0 census、真实 G 回调及 T 票据。原判据 FAIL，不增加试验。
`tools/ws63_audio/relay_radio/p0_channels.py --events` 的完整命令见同目录 README。
结果 `artifacts/ws63-audio/hi3372-ft2-p0-channels-20261228/events.json`
SHA-256 `f3d49305c941b5fb4533123b6c19b6472dece2395c83bb6b2a854e08d8926e88`。

| T 接收状态和原长 | 本地事件 | T 装载 | 该票跨组归还 | 该票对应 G 正式回调 |
|---|---:|---:|---:|---:|
| 正常 0 | 286 | 240 | 0 | 237 |
| 正常 324 | 291 | 235 | 0 | 235 |
| 0x8001 / 0 | 111 | 96 | 96 | 0 |
| 0x8008 / 324 | 30 | 21 | 0 | 20 |
| 其他 DONE | 8 | 8 | 8 | 0 |
| 合计 | 726 | 600 | 104 | 492 |

本轮固定图投影与 T 归还时读到的 TXPD+8 低七位相符 600/600，按装载组只有
497/600。111 次 0x8001 中 88 次同组没有任何票归还。用归还时的字段
代表收包频率会把最需评估的一类机会大量漏掉或移到下一组。
正式质量统计应保留 RX 事件身份及实际频道有效性，未观测留空。
上述关系不证明先发已发射、后发被硬件抑制或任何特定频点受干扰。

### 2026-12-28 RS02 双向实测与逐事件重放，正常清退，媒体 FAIL

原厂兼容方格 G／23121309 T，应用 `4c228cfa4`，冻结操作入口 `c8a7eae97`，
沿用上节固件、FT2 QPSK MCS6 Polar 3/4、2 MHz、双向各 11 tick、
每组一个机会、BN1、冲刷期限一组、鉴权加密及原接收策略。P2 实装前后读回
297 页，整区符合上节预期。309 保留 P0，无新烧写。仅运行一次，无新 IQ。
组 8、本地组 0、槽 0、标签 0、成员 0xa2、B2 instant 50280、PID e3210e。
T 侧 728 个事件，1458 次 PHY 观察无差异。G 侧首段四个 SED 读点与
P0 字段及同步字相符，未实读逐包 G TXPD，不能证明所有空口编码。

| 方向和 START | 产生／提交 | 源运行／首末跨度 µs | 正式有效／消费 | 缺帧 | 补零 | 内容错／取消 |
|---|---:|---:|---:|---:|---:|---:|
| G→T 1 | 300/300 | 3000249 / 2988126 | 212/212 | 88 | 83 | 0/0 |
| G→T 2 | 300/300 | 3001291 / 2989198 | 209/209 | 91 | 89 | 0/0 |
| T→G 1 | 300/300 | 3000615 / 2988771 | 254/254 | 46 | 46 | 0/0 |
| T→G 2 | 300/300 | 3001647 / 2988835 | 256/256 | 44 | 44 | 0/0 |

首段正常空从 P0 的 178 次到 PH01 和本轮的 0 次。三轮信道图不同，
不能将有效率变化全归于时基。首段首笔提交、A4、SDK 返回到下一次观察到
G START 计数前进的本地时间下界分别为 4255、2439、148 µs，无法替代
实际 Controller 取队或发射裕量。n=250、270、290 附近的统计断点仍未知。
第二次 START 的第一对稳定双读在 E410，耗时 535 µs，原因 [1]。同一成员
首锚 E52，首段尾目标 E351，源基准相隔 3585287 µs，传输 PSN 359
对应 E411。重启绑定和业务索引分离有实证。本轮未命中跨边沿重读分支，
不能据此确定 PH01 状态 3 的成因或宣布边沿故障已消除。

- T 的 G 源条件轴 E52..351 和 E411..710 与正式回调位图逐位相符。
  正常原长 324 分别 212、209，正常零长均 0。其余 0x8001 为 49/45，
  0x8008 为 39/42，0xa000 为 0/4。不以掩码定名 CRC、MIC 或干扰源。
  其余 128 个事件中有 107 个正常空，不计入源分母。两向重叠 262+262 个位置，
  373 个双方均交付，72 个仅 G 收到且 T 本地为 0x8008，79 个均无交付。
- 309 的 600 票对 G 回调按 DLI 与内容序号核对，510 张同组归还均交付，
  90 张跨组归还均缺，相关 T 原始类型分别为 86 次 0x8001 和 4 次 0xa000。
  相同观察不能证明发射或后发资格。TXPD 归还点的频道字段与归还组投影
  匹配 600/600，与装载组仅 513/600。保留未知实际频点与有效 RSSI。
- T 两段 STOP 都按原时轴排空，分别消费尾帧 296/299 和 295/298/299。
  在连续序轴、无重新预缓冲和按序消费条件下，第一段开头两处缺失在首个
  有效帧前，另三处位于排空段。第二段两处位于排空段。排空只消费在池有效帧，
  不补全空槽。这解释 88−83 和 91−89，但没有逐次补零时间戳。
  G 回调未见重复。原 `windows_complete` 和 `rx_dli_shape` 均假，
  保留 G 乱序全程证据不足。T 本地驻留上限观测 63382 µs，421 次均无
  跨端时延认证。两向有效率 70.17% 和 85%，未达 99.9%。
- G 有 600 次 Host/HCI/A4 成功交接，600 次归还，额度恢复 16。
  T 装载、退休、收取各 600，结果全为 UNCONFIRMED，空闲 2，无在途。
  第一段 STOP 保留通道、第二段再 START、最终 RELEASE、双向路径撤销和
  原组 0x2804 完成及 Host 注销分别核实。原生命周期汇总的组删除空值保留，
  组结论取自独立 `g_group.controller`。本轮封闭，不复用原准入。

证据位于 `artifacts/ws63-audio/hi3372-ft2-edge[-后缀]-20261228/`。
无后缀下 `observe/23121309.uart.bin` 与 `observed-3372/` 的 54 份对象为
本轮板端材料，`-design` 下原 `review.json` 的错误字典为空、正常释放为真、
媒体和完整验收仍为假。`-result` 下 `input.sha256` 锁定 228 份输入，
`joint.json` SHA-256 为 `1f90a6ea85098efab7a60050354a040990bf9a8d469064f0069bca396f7688ed`，
`SHA256SUMS` 为 `01277f257c733087a6bccc48d3f8572e3d029e77a2c2c3b4275f7705bdd4eeba`。
工具见 `tools/ws63_audio/hi3372_peer/README.md`，原判据重放一致，
23 项主机测试通过。未执行独立 RF、B4、标准 0x0022 或长测。
