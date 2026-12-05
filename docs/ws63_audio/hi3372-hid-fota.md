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

## 方格板的 Flash 维护边界

本次只读核对 SDK、原厂工具说明、候选 ELF 及既有实板记录。原厂《Hi3372V100R001 升级开发指南》图 1-1 的步骤 3～5 分为本地暂存包、验证包、重启到 SSB（Flashboot）安装、完成后重启。`headset/application/melody/demo_bmic_rx/ota_app/ota_upgrade_usb_processor.c` 调用 prepare、同步写包及 request_upgrade(false)，后者在 `middleware/utils/update/storage/upg_storage.c:324` 按构建选项校验并设置升级标志。`middleware/chips/socmn2/update/common/upg_common_porting.c:186` 的重启函数记录原因后发起芯片重启，`upg_watchdog_kick` 调底层喂狗。staging 和目标 ACPU 安装属于不同阶段。

《Hi3372V100R001 BurnTool工具 使用指南》§3.1 给出启动打断、传送 Loader 和工具 Reset，还单列单线 Flashboot 的 Auto burn 方式。SDK 的 `headset/interim_binary/socmn2/boot/{flashboot_signed.bin,loaderboot_signed.bin}` 为已签名镜像，对应 SHA-256 分别为 `6c815544df3f53ab3effe2600a35b46cfcbe499e9f7d784da445413b19bd5c37`、`17bdfb240dc2e5b8ff5dbaa0c98b60adb1355c2ca467c6dfe03608a1775c8d03`。实板主备 Flashboot 的镜像头声明长度和正文摘要均与 SDK 对照相符，见 `artifacts/ws63-audio/hi3372-peer-profile-20261205/flashboot-ident/result.json`。发布件未附这两个引导程序的对应完整源代码。现有记录没有证明此次实板已进入其正常烧写会话。

| 核对对象 | 本机依据（源码位置相对 headset） | 实际可证范围 |
|---|---|---|
| BT 和音频域 | `middleware/chips/socmn2/pm/pm_porting/pm_control.c:96`、`:121`、`:164`；`drivers/chips/socmn2/include/shared/socmn2_lp_ctl_{bt,audio}_rb_reg_offset{,_field}.h` | 正常运行的 PM 所有者有独立的 BT、音频域掉电及拉起接口。两个掉电函数无完成回读。BT 的 `LP_CTL_BT_STS_3` 和 DSP 的 `LP_CTL_AUDIO_STS_1` 各有 CPU/CRG/LGC 低有效复位状态；还应分别核对域电源和隔离状态。PM 缓存值仅代表软件记录。 |
| MCPU 看门狗 | `drivers/drivers/hal/watchdog/v151/hal_watchdog_v151.c:46`、`:112`、`:140`；`drivers/drivers/driver/watchdog/watchdog.c:185` | v151 HAL 有真实关闭、按模式启用／喂狗和请求锁存倒计数的操作。公共低功耗 suspend 直接返回成功。BT 寄存器表的 `CORE_DBG_WDT_HALT_EN` 属于 BT。HiSpark Studio 的 `resources/connect/CFBB/socmn2/connectCore.JLinkScript`（SHA-256 `6b4d2e85688b64a2bde8aeb1e37a52c13cacd6fc657c2c0b0f522d6cca209dfc`）初始化中有明确注释用于 chip watchdog 的写入；该脚本没有配套的状态读回、旧值保存和退出恢复。 |
| DMA 及 Flash | `drivers/drivers/hal/dma/v151/hal_dmac_v151.c:486`、`:626`；同目录 `hal_dmac_v151_regs_def.h:241`；`drivers/drivers/hal/sfc_v2/hal_sfc_v150_regs_op.h:70` | DMA 低功耗 suspend 直接成功，resume 会重置控制器。V151 为 M/SDMA 各通道提供 enable、active 状态。SFC 的 bus DMA 有独立的完成条件，NOR 另有 WIP。单次全部空闲无法证明下一时刻没有新请求。 |
| OpenOCD | `../hs-openocd-hi3372` 的 `2fbd2b7`，`opensource/openocd/doc/hi3372.md` 和 `src/flash/nor/hi3372.c` | 驱动核对 NOR/SFC busy 与保护、按页写、保存恢复 SFC 命令窗口、从 NOR 间接校验。全程独占 SFC 且其他核与 DMA 均静止属于其调用前提。该版本在方格板完成读回，擦写及恢复只做过主机模型验证。 |

原 `startup-quiescence/verdict.json` 记录了 MCPU 停在 ROM 时的一段 4 KiB 间接 NOR 读取。期间 BT 状态改变，看门狗锁存读数从 1019845 变为 839719，三次 M/SDMA enabled 和 SFC DMA 采样均为零。本轮仅复核记录，未操作板子。若走运行态 FOTA 或 BurnTool，应保留正常打断／包校验、安装结果、重启和应用身份读回。若另做调试器 Flash 资格验证，还需要跨整个操作窗口以及失败退出期间的所有者静止、看门狗状态、域状态和恢复证据。
