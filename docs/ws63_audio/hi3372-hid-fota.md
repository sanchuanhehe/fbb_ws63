# 方格 Hi3372 正常发现候选的 USB 升级路径

2026-12-05。目标为通过正常升级机制部署 Hi3372 r4 原生主动扫描候选，再观察接耦合器的 WS63。原始板证据、下载串口实测与后续硬件状态见 [Hi3372 互通记录](hi3372-interop.md)。

## 固件、封装和恢复

参考 SDK 为上一级 `hi3372/headset`。原厂 `application/melody/demo_bmic_rx/build_demo.py::upg_config` 使用 `build/script/build_upg_pkg.py::begin`、产品 `fota.cfg` 和 `include/build_version_info.h` 的版本字符串。产品默认表包括 ACPU、BT、DSP 和 NV。本次向同一生成器仅提交完整 ACPU。两个产品包均保留 `1.1.10.00`，两份应用正文中都找到该字符串及 SDK 标记 `1.1.10.151T`。

| 本次文件 | 内容与身份 |
|---|---|
| r4 产品包 | 739984 B，SHA-256 `643b85705ee8f82d2d6fbbf0a153fb5bf009a4bdcb7ec59d1028bfce2869cb18` |
| 包内 r4 ACPU | 1141184 B，SHA-256 `07bf12e12644d3fbd57ff553b2bb2aace77eda0432a2cf6edf193b9f30d8cadd`，源码提交 `2cbbda859` |
| 原应用恢复包 | 756096 B，SHA-256 `73ad9d93e42a905a48982c1b02c7a87557e2967ee3541596caf2833acade58ba` |
| 包内原板 ACPU | 1164784 B，SHA-256 `397f34d0ceb943a627352b11e5a7bab422a2e1930f78f52b51ebe52296b80f23`，直接取自完整备份，正文哈希与实板签名头独立读值一致 |

原始结果位于 `artifacts/ws63-audio/hi3372-peer-sdk-20261205/native-seek-r4-usb-fota/{product-candidate,product-restore}/`，各含 `melody_demo_bmic_rx_update.fwpkg`、`verify.json` 和 `build.log`。同目录 `candidate/` 和 `restore/` 是首次用通用 CLI 构建的对照，未包含产品版本字段。串口 loader 包位于另一目录，使用不同封装，不能作为 HID FOTA 输入。

离线独立检验通过。两包各仅有一个 `0x4b0f2d2d` 分区镜像，key/info、索引、镜像头、压缩数据摘要相符。用 Python LZMA 展开完整镜像并逐字节比较原输入。两包分别对 key 摘要、info 摘要、索引、镜像头、压缩数据、尾部做单字节变动，全部检出，结果见 `tamper-results.json`。

产品原版 `sign_cfg/app.cfg` 与 `fota/fota.cfg` 均使用 SignSuite 4。r4 与原板 ACPU 的 256B key area 完全相同；实际 key area 和 code info 中的摘要均与 SHA-256 一致。FOTA 外层算法为 `0x2a13c856`，校验性质为哈希完整性，未验证发布方 ECC 签名。密钥与代码版本字段均为 0。芯片层 `middleware/chips/socmn2/update/common/upg_common_porting.c::upg_get_specific_verify_key_alg` 会按安全配置选择 ECC；启用防回滚时还会比较设备版本。未读该板的安全策略或升级计数器，未在板端执行版本校验。两包版本相同不能证明板端一定接受恢复；如设备要求额外签名或拒绝版本，应保留其原始拒绝结果。恢复包覆盖完整旧应用，分区未用尾部如需原样恢复，仍以原始整分区备份为依据。

复现（在 WS63 仓库根目录，用新的输出目录）：

```sh
p=artifacts/ws63-audio/hi3372-peer-sdk-20261205
b=artifacts/ws63-audio/hi3372-peer-profile-20261205/original-acpu
python3 tools/ws63_audio/hi3372_peer/fota.py ../hi3372/headset \
  "$p/native-seek-r4/application_signed.bin" /tmp/hi3372-r4-fota \
  --source-sha256 07bf12e12644d3fbd57ff553b2bb2aace77eda0432a2cf6edf193b9f30d8cadd
python3 tools/ws63_audio/hi3372_peer/fota.py ../hi3372/headset \
  "$b/acpu-partition.bin" /tmp/hi3372-restore-fota --partition-backup \
  --source-sha256 aab3cb4e403647cfce854482d110534a2c6dfea3a47728d8bb31c66c60fa37a6
```

## HID 接入和 stock 配对的边界

参考产品启用了 USB composite 和 1024B HID。正常 `main/service_init.c` 调用 `uapi_upgrade_init`，后者通过 UX 注册 `upg_hid_ota_msg_handler`。`ota_upgrade.c` 检查版本请求、许可、准备和分段传输。原厂主机示例 `build/config/target_config/socmn2/script/hid_upgrade.py` 选厂商 usage page，发送 OUT 后用 GET_INPUT_REPORT 读响应。应用名、报告号和板上 P1 的实际枚举需分别核实。探针上的 CMSIS-DAP HID 和 CherryUSB CDC 均属于探针。

`ota_device_manager_adapter.c` 可在快照无已连接从机时选择 ONLY_MASTER。`upg_master_prepare_detail` 在该模式直接向主机应答；仍使用双阶段的传输布局。第一个准备报文的 `file_len` 用于尾部 TX 暂存，`erase_size - file_len` 用于 RX 包。初始 `left_pkg_len` 固定取 TX 长度，正常 TX 阶段完成后才会改用 RX 长度并将写偏移置零。未确认存在厂商支持的“首包直接 RX”的主机路径。对无从机、仅更新本机 ACPU 的完整上位机事务，还需确认两阶段的文件和应答契约。本次只生成升级文件，未向设备发起 HID 版本查询、准备、传输或重启。

原厂 AT `whitelist_pair` 忽略附带地址。地址必须另行写入白名单，`ux_bs_filter.c` 仅在 `CONFIG_ENABLE_WHITELIST_WRITE_NV` 下写 NV；所查 headset SDK 未启用该选项。AT `pair_info` 遍历 UX 设备管理器链表并筛选 `UX_PAIR_STATE_PAIRED`，LiveMic `remote_has_paired_device` 则查独立的 88B 项目及状态字段。其配对启动分支可能删除先前绑定。AT 所示空列表不能覆盖这条分支的原厂状态，故保留 r4 通用主动扫描方案，本轮未调用 stock 配对。
