# Host 批处理两侧的周期交付检查点 v1

2026-11-06，前序 `bccf98c12906a651945ddd18dd529cc1ff3fb56e`。
M0～M5，以及已批准的 stereo/5ms/1440B/4MHz/AUTO/≤30ms 目标继续 ACTIVE。
本轮保留 1440B/10ms mono 隔离候选、60ms 接收缓存、100ms 期限；
320B/10ms 和原固件仍作对照，不把该候选声明为完整支持能力。

## 证据与实现选择

`controller-provider-host-frontier-20261106-r1.json` 对 ca1addcd 两轮日志中保留的
10 条完整但迟派发样本，关联同一 failure 的 Host 入场和本地执行目标。
其中 7 条入场早于目标约 494～1090μs，3 条入场已晚约 1740～1774μs。
这是有限、保留样本，不代表所有失败，也未证明最初抢占/通知的根因。
源码普通 `work()` 在完整 native poll、TX completion 收集之后才轮到周期交付；
早先的 entry due pass 若尚早，会返回并继续这段批处理。不能把不同样本的最大值相加，
也不能将整个重组至派发等待都叫无效排队：其中包含正常等待协议目标。

本次默认关闭 `--pcm-channel-due`，SDK 要求已有 entry/priority 链及原生时钟 provider。
普通 Host `work()` 在两个位置各执行一次有界检查：

1. 已检查 RX admission 后、完整 native poll 前。
2. 完整 native poll 及其退休检查后、TX completion 收集前。

两个检查均调用原 `due_owned()`，沿用当前代次、真实父连接、owner/lifecycle、terminal、
安全与同步守卫，使用同一 `audio_periodic_poll_timed()` 和 fresh TCXO。
只处理装配器已有帧，控制 poll 的新 RX drain budget 仍为 0；之后普通 native poll/
TX completion/周期处理继续。检查点不抢占 native poll，不保证救回在该 poll 内超过期限的帧，
也不能修复进入 Host 前已经错过期限的情况。

`work()` 的正常串行 owner 和 busy 排除保持；应用回调仍在 Host 任务。
回调接受异步 STOP 后，再检查同一个正式 core admission fence，先关闭后续 RX 准入，
再回到原生/TX 工作；这里不退休借出的 TX、不修改 credit，也不报告停止已完成。
每实例持有自己的统计，没有共享可重入 static 工作区或新的 PCM/任务队列。

## 时间、原因和版本不变项

沿用 `delivery-time-contract.md`、绝对播放轴及 `controller-clock-provider.md`：
协议目标、条件投影区间、本地执行 target/cutoff、正式应用回调和实际消费分别保留。
`reference_us` 仍仅为映射后的源生成时刻，本候选 LOCAL/reference0；offset-only/rate0
不是物理误差上界。没有移动 r1、改 A/R/FT/G/P、源相位、2ms cutoff、无线槽或播放缓存。
push 的 now≥target 拒绝、完整帧 now≥deadline 为 HOST_LATE/LOST、不完整帧在目标为 LOST
均不改变；慢回调不会顺延后续目标。补零不算正式有效接收。

`pcm_channel_due_version=1` 严格成对声明，旧清单缺失为 0，不能混配，也不接受版本0日志
冒出新行。quiet `CHANNEL_DUE_SCOPE version=1 stage=0/1` 各记录 checks/runs/deferred、
有效交付/迟到/不完整/errors 和本地 max_us；parent/stream 跟原所有者关联。
两组与原 `DUE_PRIORITY_SCOPE` 分账，原外部 entry/before/after-source 计数对账不变。
runs 是一次 guarded poll，不是一次成功 SDU；每次至多处理原 12 槽。
max_us 包含检查及回调/抢占，有限观察不能签发未来响应预算或 WCET。
计量增加每检查两个 TCXO 读取，回收时打印固定两行，无逐帧输出。

正式审计复用 relay_budget_evidence、wake_budget_evidence、stack_audit。
最终 ELF FUNC/CFG 要证明两个检查实际包围完整 poll、第二个支配到 TX collection 的路径，
并调用相同 guarded worker 和 STOP admission。原 terminal/security/parent 审计仍须通过。
选定调用/CFG 见证不等于全部 ROM、间接回调、IRQ/上下文或未来时限证明。

## 验证与接续

新 ON 模型与 OFF 对照复用真实 service、周期装配器、正式 core；仅 native/内核边界为模型。
覆盖 target 前/等于/后、恰好 deadline、批处理跨 target、完整迟派发、不完整、慢回调、
新代次/回绕的既有模型、STOP 期间剩余槽取消、在途 TX/credit 不变、父连接/安全失败、
错误上下文/重入及统计溢出。模型不是无线或真实 Host 响应预算验收。
源码快照、测试/构建/最终调用审计、固件和原始失败统一放 `artifacts/ws63-audio/`。
工具 r1～r3 的新测试依赖夹具缺项失败保留，未据此声称工具通过。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_budget_evidence test_pcm_profile test_wake_budget_evidence test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK_DIRECTORY
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

SDK 复用 ca1addcd 各 node 的 driver-command.json 完整参数，仅 ON 添加 `--pcm-channel-due`；
普通构建入口 `build_audio.py` 已纳入 Git，不依赖 /tmp 编排器才能重现。
构建/审计/主机测试不操作设备。serial_flash 会烧录授权应用区并 nRESET，control_campaign
会复位、运行和捕获；仅在原轮正常静止后进行，不动 ROM/Flash 备份或外设接线。

先完成 ON/OFF 同源模型、SDK、OFF 字节等价及静态栈，独立本地提交后才烧录。
硬件仍须两种 G/T 板映射、真实源时长、正式内容/消费、交付偏差、无线描述符错误、
Host 准入/派发迟到、播放过期、TX 退休/credit/资源分账。保留旧判据 FAIL；
改善本地丢弃也不能自动宣称传输、同步或端到端时延解决。
随后再按证据处理入 Host 前的 timer/relay/不可抢占等待及 source job 超旧 3ms，
可靠预算接回业务初选与正常参数更新/回退；多 SDU、异常恢复、安全、普通 SLE、1h/24h
及外部校准测量仍未完成，不将有限 max 写成业务能力或开启 AUTO。

## 软件验证记录

`host-channel-due-20261106-r2` 为 243/243，`host-channel-due-pool-20261106-r2`
为 244/244，均 ASan+UBSan；`channel-due-tools-20261106-r6.log` 165 项通过。
新 counter/schema、成对能力声明、调用顺序、绕过检查点的分支、带副作用/间接调用的
假 helper 均有反例。未修改原 PCM 验收器使本轮通过。

SDK node1 r1 生成了镜像，但新审计最初只识别直接调用，拒绝了 GCC 的本地尾跳转。
保留该驱动失败，不把有镜像等同于完整构建通过。复用原 `logical_tail_sites()` 的严格
寄存器准备/精确 tail recognizer，额外验证它的两个真实 ra 调用者、CFG 支配关系，
没有放宽为“helper 存在即可”。node1 r2、node2 r1 的完整构建及选定审计通过。

两份 `stack-channel-due-node1/node2-20261106-r1` 显示组件 SRAM 输入 152201B，
可写 SRAM 152173B；比 ca1addcd 多 80B 两组元数据，无新增载荷池/任务。
代码/RO 另账，不含厂商对象、对齐、堆、任务栈或 Controller EM。
OPEN 所选路径仍 2720B；新增 checkpoint 局部入口 32B、共享 due_owned 48B。
所选新调用边存在，但 work 的本地尾跳转处 SP 保留量仍为 UNKNOWN，因此完整路径
`selected_path_reservation=null`；没有将入口机械求和写成峰值/完整上界。
实际 Host 栈水位、回调和 IRQ/ROM 边界待硬件另测，8KiB/≤7KiB 工程门槛不变。

最终 ON `build-channel-due-node1-20261106-r2` 签名 SHA256：
`86690abb6f1e23be5332ec5667d1de7b52f198f57a311c9f57292fc590c10e12`；
node2 r1：`f24e8acb4bb0359c300b0b8fd7c930c41f99c87a178cf79ad5ddac0c75301d80`。
代码/RO 分别 200695/200817B。
OFF node1/node2 r1 两份完整 SDK 固件逐字节等于 ca1addcd 对应已测固件，
SHA256 仍 `7c455e8b1555650c53f7e0c4125dbd4a7d1a1e56d0d1ebafd15ee82d4e5a7d4c`、
`3047b3bfc08c352d8501a11f0919dc53978b67fe8bd1d504c38ffc3021fbffc1`。
四份构建清单完整性通过，四构建/两模型各 263 份 C/H 与定稿一致。
四个旧 PHY 对象及旧原生观测重放不变，详 `channel-due-software-proof-20261106-r1.json`。

软件证据冻结于 `channel-due-evidence-20261106-r2/index.json`，commit-receipt 关联源码提交。
本软件里程碑尚未烧录；设备仍 ca1addcd G301/T305 正常静止。后续硬件另记，不挪用 OFF
结果为 ON 验收，也不以此关闭 M0～M5/AUTO/≤30ms。

## aa8b4267 两种 G/T 板映射实测

四次应用区烧录 reset_exit/flash_exit=0，签名哈希与软件节逐一匹配。
先 G305/T301，正常 TERM/ACK/peer-term、资源归零后交换为 G301/T305。
当前安装为 G301=node1、T305=node2，均正常停止/释放，没有运行中的构建或实验。
此处只交换物理板的 G/T 映射，不声称穷举应用客户端/服务端交叉。
线上配置仍 48kHz/LE24/mono、1440B/10ms 双向加密 4MHz；60ms 缓存、100ms 期限和
本地 2ms cutoff 不变。观察窗口为 100.039391/100.040550s，源实际首末跨度如下：

| 端点 | 源首末跨度 μs | 公开/原生提交、装载、退休、取回 | 正式有效 RX | 数字有效消费 | 原生 RX 错误 | 完整帧 Host 迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|
|G305|59990103|6000|5955|5950|44|0|44|
|T301|60019428|6003|5942|5938|54|4|58|
|G301|59990054|6000|5946|5941|55|0|54|
|T305|60028992|6004|5971|5967|29|0|29|

合计正式 23814 / 有效消费 23796，18 差额为 STOP cancel_after（5/4/5/4）；
expire_before/after=0。正式已交付内容错误、重复、乱序、原生/公开 overflow、ISR 应用
回调为 0，仅限这些实际源。全部 24007 个 TX 为安全退休 UNCONFIRMED，公开 failed/
expired/cancelled=0，不能当 RF ACK 或对端应用交付。两轮正常资源对账，TXPD/buffer/
原生和公开 TX/RX 占用均 0，credit=2，channel/owner fault=0。
原生 RX 错误 182 是描述符单位，补零 185 是消费单位，Host late4 是完整 SDU，
不能因某端数字吻合就视为同一批空口丢失。LOST 导致公开 reject_invalid 的事实也不等于
正式内容错误；原因账仍将这 4 帧标为完整帧 Host 迟派发。
原两轮 control FAIL/exit1 保留，独立观察器通过不覆盖这些历史判据。

全会话正式 PCM 字节依次 8575200/8556480/8562240/8598240；按对应对端原生提交数的
全会话比例约 99.2004/99.0333/99.0340/99.5167%。包含建流及 STOP 尾部，非稳态交付率，
也不是已校准期限通过率。准确业务字节、对端实际源跨度下的名义速率及计算口径见
`channel-due-session-accounting-20261106-r1.json`，没有直接相减两板时钟。

| 端点 | 检查点0 checks/有效交付/max μs | 检查点1 checks/有效交付/max μs | 周期判定 min/max μs（样本） | 正式回调 min/max μs / ≥2ms | source job max μs / 超旧3ms |
|---|---|---|---|---|---|
|G305|19435/146/2173|19434/135/2130|1/1984（5955）|419/2696 /154|3298/131|
|T301|21609/913/1749|21609/338/2102|4/2141（5946）|449/2354 /222|3138/6|
|G301|20672/535/2207|20671/135/2119|136/1914（5946）|544/2428 /92|3469/211|
|T305|23876/568/2150|23876/387/1706|6/1971（5971）|453/2264 /119|5738/19|

两组 checks/runs/deferred/结果分账、parent/stream 均通过，errors/IRQ=0。
两检查点共处理 3157 个有效周期交付，这不是“救回3157帧”，也不直接等同于正式应用
成功帧数；最终正式回调另见前表。新 checkpoint late/incomplete 全为0；4 次 late 均计入
原外部 due pass，旧外部计数对账没有被内部调用污染。max 包含回调、TCXO 及抢占，
不能当净 CPU 成本或额外延迟后再与不相同帧的 source job max 机械相加。
367 个 job 仍超过旧3ms、T305 max5738μs，该声明继续无效，不签发业务能力/AUTO预算。

ca1addcd 前两轮有 Host late60、正式23780、消费23762、原生RX错误158、正式回调≥2ms853；
本轮分别4、23814、23796、182、587。场景和参数保持，但未做重复交替或干扰受控 A/B，
源实际数量/边界也有差异，不能将上述全部变化归因检查点，或以平均指标掩盖剩余失败。
当前候选继续默认关闭，保留 OFF 镜像与失败证据；没有提高 2ms、挪动 r1 或扩大缓存。

保留的4次失败全为 T301：Host 入场相对本地 target 已晚 1752/1702/1840/1767μs，
入场至失败观察335/310/301/298μs，定时回调偏差144/47/209/551μs。
相同 failure 的本地算术、源码提交及检查点顺序在 `channel-due-host-frontier-20261106-r1.json`。
其 relay wait_result=-8、ISR 打断 tid16/priority4；已有关联器四条 ordered_partition=false，
不把通知、wait 返回及当前 post 推成已证明的同一次唤醒，不能命名为纯调度延迟或归因某任务。
下一步独立核对 EventRead/原因 bit、实际通知/排队、入 Host 前等待及不可抢占工作，
并与 source job 超预算分开关联，不仅靠提高优先级、增 credit 或再次加检查点。

本地软件完整重组至数字校验的 min/max 依次为 57729/61013、58938/61897、57525/61429、
59287/61556μs；消费 tardiness max984/1724/1357/1483μs。
完整时刻包围 max61/623/351/582μs，完成至派发 max5202/7558/5148/7092μs 中包含正常
等待协议目标，不能全当额外队列。LOCAL/reference0/CALIBRATED0，未新增 LA/GPIO 测量或
物理校准界；这些数据不能验收跨端≤100ms，更不等于 stereo5ms/≤30ms 已通过。

所有已记录 Host 阶段栈峰值 G305/T301/G301/T305 为3400/3972/3400/3400B，size8192，
overflow=0，覆盖本次配置、OPEN、START、稳态、STOP、RELEASE 等21/19/21/19条阶段点。
未覆盖超时、异常、全部安全/ROM/IRQ路径，不是完整峰值上界。

原始轮次：`control-channel-due-g305/g301-20261106-r1`；各 analysis-commands 及独立 JSON、
`channel-due-hardware-summary/crosschecks/session-accounting-20261106-r1.json` 保存结果与来源。
硬件索引及源码 receipt 位于 `channel-due-hardware-evidence-20261106-r1`。
正常停止后的快照不证明1000次启停、远端复位恢复、安全负例、普通SLE全回归或长测；
这些及可靠预算/AUTO正常更新/多SDU仍未完成，goal继续ACTIVE。
