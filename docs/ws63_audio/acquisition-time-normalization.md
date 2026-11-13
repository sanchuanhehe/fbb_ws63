# 首次同步的时间表示边界修复

2026-11-13，接续 `e27e2268`。M0～M5 继续 ACTIVE。本小里程碑不修改信道图
选择/安装屏障、56B OPEN、PCM、缓存、r1、2ms、credit、slot/PHY 或40μs提前量。
此前20轮空ISO的19 PASS及1个父链前置FAIL保留，历史1de4 T端DATA原因仍未知。

## 证据与选择

固定Controller库SHA `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`，
ROM SHA `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
原路径和提取命令在 `acquisition-fault-diagnostics.md` 及
`artifacts/ws63-audio/abi-acquisition-timing-20261113-r2/result.json`。

| 证据层次 | 结论及采用方式 |
|---|---|
| 原库反汇编 | connection_established 将 `125-(RXPD16&0x3ff)` 写入env142。raw fine0可得到ascending fine125；future instant使用env148完成事件和env49步进 |
| 现有源码 | PCM的sync_in_reservation已将ascending125规范化为下一coarse+fine0，首次同步适配器却以fine>=125拒绝，存在可构造的不一致 |
| 修复 | 允许该端点，先规范化，再保留原40μs提前；fine>125仍拒绝，原错误/身份/时间/map/资源复核均保留 |
| 未证明 | 历史DATA现场是否fine125、硬件所有端点行为、空口成功、校准误差和端到端时延；不能从算术修复倒推 |

以30bit coarse、每tick125μs表示时，提交的规范时间对满足：

```text
M = 2^30 × 125μs
target = (coarse × 125 + native_fine - 40) mod M
target_coarse = target / 125
target_fine = target % 125
```

这是同一时间点的表示修正，不扩展窗口、不移动协议r1。原RX readiness观察值也
规范化为fine0..124；它仍不是SDU交付或跨设备已校准时间。没有新增队列或更改
RX描述符释放/借用所有权。pending窗口、instant差值、SED、parent、安全epoch、
资源和最终map安装检查没有删除。

## 新观测的准确语义

已有固定map_status仅保存该installation首次规范化且底层API接受的请求，ISR不
输出。退休后任务输出 `ACQUISITION_NORMALIZED version=2`，带parent/child/role/
handle/installation、请求event/coarse/fine、accepted计数和fault。

- `accepted` 是本机native update API返回接受的次数，不是发射/ACK/对端收到。
- `normalized_request_observed` 要求版本、owner、范围及规范fine85均吻合。
- `programmed_event_observed` 另要求首8条真实START中出现相同owner/event/local
  时间、native返回0及SED/LM回读一致。这只证明编程边界，不能替代EEQ END、
  完整参数生效或RF结果；窗口外没有这条记录则保持未观测。
- ACQUISITION_FAULT v1继续按原fine>=125解释；v2按fine>125解释。旧FAIL不改写。
- 当前固件声明v2而缺少该行会失败；旧manifest不补造新证据。

## 验证与复现

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440 --temporary-build
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/channel_map_evidence.py CAPTURE
python3 tools/ws63_audio/event_fence_evidence.py CAPTURE
python3 tools/ws63_audio/tx_drain_evidence.py PCM_CAPTURE
```

以上均不烧录/复位。SDK完整argv保存在对应manifest.driver_command和
`acquisition-normalize-build-commands-r2.json`。硬件仍须先两角色空ISO，严格保留
wire/首8事件/live map/reservation/readback/EEQ和资源门槛，再320B/10ms/60ms PCM。

主机用独立模运算覆盖fine0/1/39/40/124/125和coarse回绕，fine126、pending、
错误instant、native拒绝及旧owner仍失败；fine125后续实际START和原窗口/时钟
恢复路径纳入模型。native原函数和硬件接受在模型中受控，不能当硬件验证。
首次r1模型因正例夹具漏设原parent时钟偏移而失败，补齐夹具后r2通过；没有
放宽生产校验。后续仅收紧观测名称为accepted/programmed，最终同源复核使用r3。
旧22份control/map/EEQ独立重放不改原结果。

最终结果、镜像哈希、内存/栈审计、证据索引及提交绑定在本目录后续记录和
`artifacts/ws63-audio/acquisition-normalize-*`。SRAM按实际map输入段分账；不能用
主机sizeof或填充推断零RAM增加。静态栈只是已识别调用路径，不是IRQ/ROM完整上界。
高SDU仅构建回归。TX UNCONFIRMED、Host迟到、native RX错误、自动恢复、0x25/0x26
实际安装/AUTO、安全、普通SLE完整回归、时延和长测仍分别未完成。

## 本小里程碑软件实测

最终r3默认421/421、大池422/422 ASan+UBSan；LSan因运行时ptrace限制关闭。
841项工具通过。六默认SDK和一high编译r2均通过，330项组件输入与两模型及
七manifest逐字节同源。22份旧control/map/EEQ只读重放完全一致，旧硬件索引
1344/1344完整。细节在 `acquisition-normalize-software-review-r2.json/log`。

| 构建 | 组件SRAM输入段 B | 比较基线及增量 B | 已识别OPEN路径 B |
|---|---:|---|---:|
| ISO node1 / node2 | 90290 / 90278 | 06ff同profile：各+24 | 2816 |
| PCM320 node1 / node2 | 各105806 | 1de4同profile：各+144（含此前故障观察） | 2816 |
| SSAP node1 / node2 | 各61504 | 1de4同profile：各+96（含此前故障观察） | 未链接 |
| high node1 | 148615 | 1de4同profile：+144（含此前故障观察） | 2864 |

非完整整机RAM，不含动态峰值/共享栈/Controller EM。map_report入口544B、
fault_report128B、native connection_established wrapper48B、sync_acquired64B；
不能机械相加为峰值，也不等于8KiB栈所有路径安全证明。实际目标状态结构布局
增加不能以主机ABI填充抵消。

最终签名镜像SHA-256：

```text
ISO1 07f1d6664050f093ed82bdefe37e5295a057641f49c6f74d27f259bf82b7b4a1
ISO2 66c5664d04cd330630da33c94baaf47ded3ca4474d4e20d82893e1b50bbabbba
PCM1 51d094465bff4f5cb5e0b593f2fe2e5bee0440a7eccb4f33fac326850358bc7b
PCM2 4c432470cd37c443aab42a8f6c6c98b8ca9213c14d297949a6ea610ff2456806
```

软件证据封存 `acquisition-normalize-software-evidence-20261113-r1/index.json`，
提交后由release-binding逐项核对Git/330源文件/模型/SDK/证据索引；原dirty-base
构建来源不重标。此处尚无新候选硬件结论，硬件结果另行提交。
