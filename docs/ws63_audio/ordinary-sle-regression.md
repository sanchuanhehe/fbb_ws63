# 普通SLE控制与空ISO生命周期回归

2026-11-07，接续a3d4d3ad；先核对Git及已确认live的cache20实验handle，未中断硬件。
该工作是M0/M1及M5普通SLE回归的一部分，不是完整普通SLE、安全、恢复或长测验收。

## 隔离配置

新增Git内tools/ws63_audio/configs/sle-control.json，复用build_audio.py与
control_campaign.py。ssap使用正常发现、属性、配置、方法和事件事务，不建立ISO；
iso_lifecycle在同样参数上增加service-channel，正常协商空ISO的OPEN/RELEASE。
无PCM发生器、正式SDU交付或消费；不能把空帧就绪当PCM。两个节点、两物理角色须
后续真机核查，保留未知句柄实际拒绝及真实清理，不改运行期判据。

## 实际修复：链接报告代码不等于启用PCM

原iso_lifecycle node1已完成SDK链接，却在build_audio.py的RX_STATUS字符串检查处
被拒：它要求报告代码是否存在精确等于pcm_session选项。当前共用service owner的
retired_detail_report→media_enabled分支保留tx_ledger_report→rx_status_report的
链接边；非PCM空ISO也可能保留函数和字符串。raw_report_once、radio_report_if_quiet
及退休明细均以实际media_enabled/退休状态门控；本夹具未绑定媒体，PCM端点标记
ws63-audio-pcm-session-1也不存在。因此代码存在不能被当成活动PCM选择。

新增rx_status_image_contract，未改固件C源码或普通analyze_control运行期检查：
- PCM选择仍要求service owner及实际RX report存在，PCM端点及原调用链检查保持；
- shared service owner允许仅链接报告；manifest新增native_rx_status_report_linked
  记录代码事实，pcm_rx_status_version仍严格由PCM选择决定，不授予观察能力；
- 没有service owner时多出的报告仍拒绝；非PCM实际UART中出现AUDIOPCM记录仍被
  既有analyze_control拒绝，version0也仍拒绝未声明的RX_STATUS记录。

这修正构建选择与链接可达性混淆，不是放宽PCM/无线/时延验收。原失败日志、SDK
raw/sign/ELF/map、源快照保留。修正后iso node1的raw和signed固件与原失败逐字节相同；
只纠正构建工具结果，没有改旧失败或为了通过检查改变设备行为。

## 软件验证与边界

102项相关工具通过（含3项新增image contract/旧version0负例），四个有效SDK结束：
ssap node1/2为r1，空ISO node1/2为r2；r1首次空ISO的工具误拒原样保存。
每构建303份C/H/CMake与当前源码及已留存404/405 ASan/UBSan源快照相同；模型复用
非本轮重跑，宏选择见manifest，不把模型等同空ISO真机行为。没有本轮新的RAM动态
峰值或Host栈峰值；PCM专用选定OPEN审计未用于SSAP-only GC镜像，不把缺失当0。

构建名build-sle-control-{ssap,iso_lifecycle}-node{1,2}-20261107-r{1,2}，具体变体/版本
与再现argv见各manifest.driver_command/driver-command.json。签名SHA-256：

| 模式 | node1 | node2 |
| --- | --- | --- |
| ssap | 550927f68d9e2b72e18d610405c178adb3792d44d55861178ad96134d582a90c | 45aaa02a1a408db1101c1b4b0b43ed20b2b960b219410b364321ce733f108160 |
| iso_lifecycle | 5b0e146008ef97603e8625321ac261ae4b17db0d973477677a024b13083df1e4 | d74aaf29be2d2c90ad03da4c40cc1c4c10f3597fee926aeb6035c0a59b9c3358 |

原始证据artifacts/ws63-audio/sle-control-software-evidence-20261107-r1/index.json2722/2722，
含工具、配置、四有效构建、前失败、模型引用、输入哈希和命令；完整性非硬件验收。
依赖/输入输出/示例见configs/README.md，构建不操作设备；serial_flash改应用并复位，
control_campaign复位/采集，沿用两设备授权。尚未烧录本配置，待当前PCM实验安全
边界执行，不能宣称普通SLE完整通过，也不阻塞N2/缓存/正常更新和M0～M5主线。

## 首轮硬件及超时记录格式修复（2026-11-07）

前序实验全部terminal后，复用冻结818efe3c的ssap两构建，G305/T301运行45s观察。
正常连接、发现、属性、配置、方法/事件、未知句柄拒绝、IOB拒绝及清理均完成；原
总结果FAIL，仅两端initial_parent_timeout_observed失败。脚本在该轮结束后退出1，
未继续复位。原UART和结果保留，不把此FAIL改写。

实测PARENT sample1/2均timeout_native=500，与请求5000ms/10一致；新版记录含
protection=0 map_pending=0，而parent_timeout.py正则仍只接受旧字段序列，导致完整
记录检查失败。修复只接受旧格式或完整成对的新字段，拒绝缺字段、非法map_pending、
越界protection和任意额外后缀；保留每boot、每generation两采样、实际native timeout
相等及错误记录完整性要求，不跳过验收项。analyze_control已有reset_offsets裁剪
保持；不将pre-reset启动或最后一个boot替代完整选定捕获。

42项相关工具通过；相同原UART独立重放PASS，只有两个timeout检查由false变true，
原control-result仍FAIL，无固件/C/无线或门槛修改。新PASS仅为该次SSAP控制流程，
不是完整普通SLE、PCM共存、定时器实际超时、恢复、安全或M0～M5验收。
artifacts/ws63-audio/sle-timeout-parser-evidence-20261107-r1/index.json保存原始失败、
新独立重放、工具/测试、实际烧录哈希与命令；后续其余物理角色/空ISO须单独执行。
用户新增补零逐帧归因优先接续，原四轮20ms的30=7+20+3仍仅计数闭合，未逐帧结案。

## 剩余硬件配置完成（2026-11-07）

在补零八轮实验全部terminal后，复用原818efe3c冻结镜像，没有新SDK/C源码行为变更：
- iso_lifecycle，G23121305/T23121301；
- ssap，G23121301/T23121305；
- iso_lifecycle，G23121301/T23121305。

三轮均45s完整观察，实际control-result PASS、各端全部checks为true，正常相反G/T角色。
加此前ssap/G305原UART的独立重放，四格隔离控制矩阵已有证据；原首轮FAIL仍保留，
不是四份原始结果全PASS。配套服务发现/属性/方法/事件/拒绝及两种角色空ISO正常
OPEN/RELEASE/parent cleanup仅按各变体实际启用项判定；没有PCM/AUDIOPCM活动，
没有将空ISO当作SDU交付。没有本轮校准时延或PCM期间/同boot音频后SLE复用结果。

artifacts/ws63-audio/sle-control-hardware-evidence-20261107-r1/index.json终态133/133
完整性通过，保存三轮原UART、reset/campaign/control-result、实际应用烧录SHA、原
失败/独立重放索引和冻结构建引用。工具driver均在退出后封存，索引不包括自己的
仍写入输出日志。复现仍用Git内sle-control.json、build_audio/serial_flash/control_campaign，
按上文矩阵选node1/2并使用新目录。烧录和nRESET沿用两设备授权，未触及其他设备。
完整普通SLE、PCM共存、安全/恢复与M5长测仍未完成；本表仅关闭此前未执行三格。

## 2026-12-05 按构建入口复核 SSAP 延后投递

本次空 ISO node1 已生成 ELF 和签名文件，原构建仍因 SSAP 链接审计未通过
而退出。实际反汇编中的 `native_finish`、`native_enqueue` 和
`gle_tm_data_recv` 都直接调用原厂 `fsm_event_func_external`。
PCM 会话 node1 的同三个入口则均指向 `__wrap_fsm_event_func_external`。
应用 CMake 仅在 `WS63_AUDIO_PCM_SESSION=1` 启用该 wrapper。

`14b3be8e` 的构建审计根据入口要求对应的实际调用，且拒绝同一入口混用两
个目标。原厂 TM／SSAP 消费者和分配调用仍为必需。链接审计结果版本为 2，
明确输出 `fsm_post`。修订只涉及构建审计和测试。控制型与 PCM 的实际 ELF
均通过对应模式的独立复核，两者分别以错误模式复核时均被拒绝。

九项相关工具测试通过。按既有只读依赖配置运行全部 1900 项工具测试通过。
原环境漏带 RF 解析依赖的导入失败保留。SSAP、空 ISO 各 node1／2 的四份
SDK 独立构建和签名完成，均通过配置对应的链接审计。没有将这些镜像烧录
到板上。普通 SLE 实板回归及与 PCM 的同机复用仍需验证。

复现使用 `tools/ws63_audio/configs/sle-control.json` 的共同参数和变体
参数。以下命令只构建，输出到新的 artifacts 目录。

```sh
python3 tools/ws63_audio/build_audio.py NEW_SLE_SSAP_BUILD --control-node 1 \
  --service-db --service-properties --service-config
python3 tools/ws63_audio/build_audio.py NEW_SLE_ISO_BUILD --control-node 1 \
  --service-db --service-properties --service-config --service-channel
```

artifacts/ws63-audio/native-post-map-sle-builds-20261205/ 保留失败 SDK 日志及
对两种实际 ELF 的独立重放。native-post-map-sle-builds-20261205-r2/
保存完整命令、四个签名哈希、SDK 和工具日志。
`evidence-index.json` 独立核验 5342／5342 项，索引 SHA-256 为
`88d494b053735d8776d30c5fa682e9f3c618ccd7d2fb670290a3b16bed0e289f`。

## 2026-12-05 当前 SDK 的两种角色空 ISO 实板回归

`2fea58c9` 冻结相同两份 `14b3be8e` 的空 ISO SDK 候选、设备范围、镜像和
FWPKG 哈希。先核对上一轮 PCM 的完整应用读回和终态，再在同两板上重新取
资源快照，确认静止且 CPU 恢复。依计划只写两板应用，230400 baud，
先 G305/T301 再 G301/T305，每轮约 45 秒 UART 观察，实际 45.131／45.150 秒。
两轮均出具原始 PASS，均没有重试。

两种映射均通过 77 项本地检查每板，以及双方协商 wire 和配置图一致。
覆盖普通 SLE 连接、服务和属性发现、预期对端方法拒绝、正常配置、空 ISO
OPEN、原生准备、释放、父链清理。隔离构建未启用 PCM 或首事件 live map
独立审计，源运行时长为 0。同一固件下的 PCM 共存、停止后复用、纯 SSAP
变体实板、安全恢复及长测仍开放。该轮没有 RF 捕获和第三方对端。

四次应用区读回均覆盖 `[0x230000,0x3a2000)`。独立逐字节比较签名应用和
擦除尾，每板 13 项原生资源均归零，CPU 在读回前后运行。最终保留
301/node1、305/node2 的空 ISO 镜像。没有操作 309 或 E310。两份签名
SHA-256 为
`b163cfc0666bd301ffcae7fca60c2b53ecb25ee1bb35c2c0a9de5386a4ab6e00` 和
`e1c57f1bb1916f9d9e0619884d94c7d6d45d02b3a0e21efc63420273787309d0`。

`tools/ws63_audio/configs/sle-current-iso-hardware.json` 是实际冻结配置。
`artifacts/ws63-audio/current-sle-iso-hardware-20261205/` 的 `sequence.json`
保存烧录、复位、采集和回读记录，`independent-check.json` 保存相同观察器
独立重放、原结果和镜像逐字节对账。下列命令只读取证据，不操作设备。
索引独立核验 145／145 项，SHA-256 为
`4fe37e2c0cf7b3de769d890b913089848f6eb24cd42b54da9e83c8f6e2b1f511`。

```sh
base=artifacts/ws63-audio
a="$base/current-sle-iso-hardware-20261205"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
campaign="$base/control-sle-current-iso-g305-20261205"
PYTHONPATH=tools/ws63_audio python3 "$campaign/analyze_control.py" "$campaign" --read-only
```
