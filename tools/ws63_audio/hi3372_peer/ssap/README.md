# Hi3372 原厂 SSF 服务库接入

本模块向本版 `bs_sle_ssaps_service_instance_init` 提供标准 0605／0606 模板。0605 包含音源、音宿、控制点方法 1017 和状态事件 1018。0606 包含两组属性及各自的 PCM 能力、流用途。方法与事件使用 SDK 的对应类型。属性读取由所有者检查当前连接授权，读权限同时在数据库声明。读 AP 的状态来自 WS63 与 Hi3372 共用的 `audio_as_owner_read`。

## 接口顺序和所有权

正常 SSF 所有者在其任务、消息及原生 SSAP 初始化完成后注册一次自己的 server。确认该系统没有其他 0605／0606 所有者且具备真实 PCM 后端，再分别调用 `hi3372_pcm_install_service`。传入永久模板、SDK 回调和真实 server ID。只在同一所有者收到两个正确实例的成功 start 回调后，从序列化的生命周期处理中调用 `hi3372_pcm_resolve_handles`。删除和重建在此时须互斥。部分注册失败时，由申请方撤销已获得的服务并等待删除完成。实例存储及未退休的响应值继续由原所有者持有。

表 25／26 的属性组值由 SDK 实例中的两个 16 位实际属性句柄编码。SSF 的 `item_id` 是该实例内的添加顺序。每次解析还用独立原厂接口对句柄反查 server、instance 及 item，所有十个句柄均须非零、非 FFFF、互异。发生错误时保持上一次输出完整。待连接后发现验证通过，才可将方法、AP 和本机媒体身份绑定到当前 generation，授权后对能力读取调用上一级目录的 `capability.c`。连接断开、超时或资源故障仍需走正规回收。

## 本版 ABI 依据

固定 `demo_bmic_rx/libsle_service.a:ssf_ssaps.c.obj` SHA-256 为 `6a224bd56ed8bdcbebdc4219333c01a80ce90830b81b1fc82b1e45f0d8307674`。其 service_instance_init 在 +0xc0 执行 add_service_sync，+0x1d6 执行 add_property_sync，并在 +0x23a..244 保留返回句柄。两类方法／事件在 +0x1fa 和 +0x218 经原厂 add_method_event_sync；+0x356 请求 start。公开 start 回调只有 server、instance 与 status。内层 `sle_srv_ssap_server.c.obj:ssaps_add_property_sync` +0x52..0x5a 从已添加对象取 16 位句柄。动态顺序不能从 SDK 应用层的 item_id 算术推导。

SSF 原生 notify 路径的私有 `bs_ssaps_get_handle_with_item_id(instance,item)` 从当前实例表读取 16 位句柄，找不到时返回 FFFF。反向接口 `bs_ssaps_get_service_inst_with_handle` 和 `bs_ssaps_get_item_id_with_handle` 由原厂的读请求回调使用；实例记录首两个字节分别由服务安装流程写为 server_id、instance_id。可选 overlay 仅在临时 SDK 的指定对象中将这个 getter 的 ELF 局部符号导出，保留原厂构造、锁及回调。同名低层 `sapi_gle_ssaps_get_property_handle` 只返回一次原生操作使用的全局指针。观察依据保存在 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-ssaps/`。每次 SDK 版本变更须重新核查对象、调用签名和锁的生命周期。

## 验证

在仓库根目录运行。主机测试只替代原厂注册、句柄及 UUID 接口，服务模板、属性组编码和 PCM AP 状态读取执行实际 C。覆盖动态不连续地址、反查错误、错误 server、无效权限入口、旧 generation 和已关闭的 owner。

```sh
sdk=../hi3372/headset
peer=tools/ws63_audio/hi3372_peer
audio=src/application/ws63/ws63_audio
clang -std=gnu11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -I"$sdk/include" -I"$sdk/protocol/bt/host/include/sle/sle_service" \
  -I"$sdk/include/middleware/services/bts/common" -I"$audio/core" -I"$audio/include" -I"$peer" \
  "$peer/ssap/service_db.c" "$peer/ssap/test_service_db.c" \
  "$audio/core/audio_service_config.c" "$audio/core/audio_service_owner.c" \
  "$audio/core/audio_service_wire.c" "$audio/core/audio_pcm.c" -o /tmp/hi3372-db-test
ASAN_OPTIONS=detect_leaks=0 /tmp/hi3372-db-test
~/.hs-fbb/venv/bin/python3 "$peer/build.py" "$sdk" artifacts/ws63-audio/hi3372-db-rebuild --ssap-db -j 12
```

该构建保留以上函数、真实 SSF 服务注册、原厂句柄解析及 SSAP 回复函数于完整 ACPU ELF。默认启动仍执行有界发现。未就绪的媒体后端不会在无线侧公开能力。当前实板仍需要完成 SSF 所有者初始化、安装/开始回调读回和第三方逐属性发现，以及后续控制、加密 ISO 和 PCM 数据交付。该工具只在本地临时目录编译签名，不烧录或复位。

SDK 初始化边界已定位到 `ssf_init.c.obj:sle_service_init` +0x98 的服务数据库初始化和 `bs_sle_enable` +0xaa 的 SSF 任务创建。SSF 的读／方法回调另经 `sle_get_device_id_by_conn_id`，回复按 `sle_get_remote_conn_id` 反向解析。单有 ACPU 可链接的两个服务模板还缺能处理这两种身份的真实连接管理。初始化消息队列、回调所有者和真实设备映射必须属于同一个产品实例。单独启动原生扫描后直接调用 SSAP 服务接口不能证明这些前提。组合编译证据存于 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-seek-ssap-sdu-r1`。签名应用 SHA-256 为 `942c7aae1308321075e9f1c59bd2970ca95a2a1aa801f211e573da444f188f7c`。此构建同时包含原厂 SSF 服务函数、共用 AP 状态读取、实际 ICB 接收入口；端点仍未在实板发布。

方格作为 PCM 音源时，现有 SSF 模板支持 0614 的两项身份属性 1063/106f。媒体实例取当前音源所有者的 `local_media`。读取需要同一已启动的 SSF 服务实例、正确设备、服务器、会话代次及已核验鉴权。主机用例以互不相同的 AP、SSF 实例和媒体实例核对返回值，同时覆盖旧代次、其他设备、未鉴权、小缓冲和已关闭所有者。此处提供有限身份属性，实板从 309 反向读取和最终 OPEN 仍待接入。

本次构建位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/ssf-source-identity-r1/`。签名 SHA-256 为 `790dcb276943eb602c9de2a283edec017fc935fed23eab315746860a589d74a8`。ELF 中 `hi3372_pcm_install_service` 位于 `0x70056eea`，`hi3372_pcm_read_source_identity` 位于 `0x70056ff0`。启动仍走原来的原生扫描路径。下一接入点需明确建立 SSF 服务运行所依赖的任务及设备映射，或复用与本次实板原生 SSAP 客户端配套的同版原生 SSAPS 服务回调。随后由 309 在原鉴权父链上读取 106f，并把该值用于 AP2 的配置准入。

## 0605 单向 CONFIGURE 接入

同一个 SSF 连接所有者在方法 1017 回调中，将 SDK 的 device/server、`bs_sle_ssaps_req_call_method_cb_t`、已核对的本代身份与当前鉴权结果交给 `hi3372_pcm_configure_respond`。安装时 `hi3372_pcm_config_route` 绑定已实读的 0605 句柄、设备、代次和允许的一个方向。公开回调本身只给 device ID；复用该 ID 前，所有者须证明旧 SSF 回调和响应队列已静止。app 或 SSF 线程不得把“当前代次”直接标注到尚未查清来源的旧请求。

该节点处理方法调用中的单 AP CONFIGURE。它复用两端的 `audio_as_owner_method` 编解码表 17，执行媒体身份、格式、分步／单步以及平台配置准入。当前上限为 320B。后端缺真实通道准入、媒体处理或平台格式检查时，合法请求收到逐 AP 拒绝。成功入队的请求关联 SDK 所给 16 位 request_id。SDK 拒绝入队会恢复这次修改的唯一 AP，其余 AP、ISO association 和 streaming 均保持原状态。多 AP、其他 opcode、无响应的 command、无效身份及畸形请求交回同一控制所有者处理；该函数不会将这些返回值编码为成功响应。1018 不为 CONFIGURE 发明完成通知。

原版 `ssf_ssaps.c.obj::bs_sle_ssaps_send_method_response` 在 +0x10 分配消息、+0x3a 复制整个响应，再通过 +0x46 的 outlined helper 转入 `ssf_send_simple_msg`。工作任务的 `bs_ssaps_send_method_response_proc` 会自行解析 device 到连接并调用 `ssaps_send_method_response`。返回 `AUDIO_OK` 表示 SDK 已接收这个 Table 17 响应，仍要单独看 `receipt.ap_result`；本机入队不能证明对端读到回复。上层要从对端 SSAP 回调或双方可关联的报文验收该事务。

主机测试调用正式方法参数和回复 API 的夹具，检查本地 AP2 的 320B/10ms 单向配置，经真实 AP 属性编码读回 74B，以及错误方向、无后端、鉴权/代次错误、畸形请求、命令、重入和发送失败回滚。SDK 组合候选另行链接原生方法应答接口及 SSF 分发逻辑。原始证据位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/ssap-pcm-configure-r2/`。当前实际设备默认启动候选仍只扫描；缺少已鉴权连接、真正媒体后端及唯一 SSF 服务所有者时不发布 PCM。没有在实板执行 CONFIGURE、OPEN 或数据交付。

`r1` SDK 构建中的未启用任务被链接器裁剪，保留了应用→入队接口，缺少原厂后续分发入口。对照保留于 `ssap-pcm-configure-r1/`。在 `r2` 离线链接中保留原厂 `bs_ssap_service_handle_msg` 后，独立反汇编确认 `0x70057886` 调用真实 SDK 入队、原厂工作处理在 `0x7012f034` 调用 `ssaps_send_method_response`，后者在 `0x70127e5c` 调用 SAPI。签名应用 SHA-256 为 `8a197f3cfad96e7507ec107b07973e73af17fd62d6e324f422a94fcd87e7cb7c`。这些函数存在于最终程序，不代表 SSF 任务已经在板上运行。
