# 已持有 RX 的截止时间优先交付

fc4e97b2源后组合已真实两映射：after runs7/0与17/213，对账通过；仍有G late2/1和
native RX错误3/7、5/1，原总FAIL保持。见[due-service.md](due-service.md)硬件节；该
功能仍隔离，不能把runs/重装请求当正式交付或替代全部响应界、AUTO及M0～M5验收。

2026-11-05 接续组合候选见[due-service.md](due-service.md)首节：同一worker在入口与源
flush后分别做一次有界检查，源后在原绝对时间轴刷新wake；原2ms及所有安全/生命周期
guard保持。223/224主机模型和两SDK通过，尚须真实角色交换验证；本页v1原FAIL不改写。

2026-11-05，起点 `004504af5af092b06b59e1917663f726c89cde45`，当前 goal ACTIVE。
本工作补真实服务响应预算；不修改RF、A8/R6、250us源相位、原2ms r1硬期限、60ms缓存、
两credit或Host/relay优先级，也不扩展5ms/stereo、AUTO或M0～M5完成范围。

## 依据和修复范围

上轮88ea3de7两映射的四次G迟到全部保留，见 `schedule-response-trace.md`。其中一个
精确目标进入Host后到失败1349us，另外两个目标的前一post跨due1256/1292us；时间线
含Host、BT、relay及部分SWT/FRW，不能归为单一任务纯CPU或已证明的callback根因。

源码中可直接确认的顺序问题：入口due helper虽然早于SSAP/LLCP bulk poll，却调用普通
service-channel轮询。该轮询先跑native lifecycle；其中完整IOB poll排空新到RX队列，
之后收集TX完成、检查sync，最后才处理此前已经持有并到期的periodic SDU。因此已到期
帧可能被新RX的身份/时钟投影和TX完成工作推迟。此代码次序是直接证据；没有据此断言
它解释四次失败的全部耗时。

隔离构建 `--pcm-due-priority` 要求原 `--pcm-due-service --pcm-due-service-stage entry`
及其已有service/source/relay依赖。默认仍是原路径，两端manifest版本须一致。

## 实际执行链

```
Host callback入口
  → endpoint检查held due（查询后重新读时钟）
  → session/channel的due入口
  → 同一native生命周期，RX队列预算为0
  → 终止/安全/sync/父连接再次核对
  → 原audio_periodic_poll_timed（当前实际时钟、原始due/deadline）
  → 原Host/session/core轮询，任务上下文正式应用回调
  → 原控制、完整channel轮询及新RX排空/TX完成
  → 原端点源生成/提交及绝对wake仲裁
```

- `ws63_native_iob_poll_budget(maximum)`复用原IRQ/reentry保护、parent-loss/fault cascade和
  有界队列循环。0只做control/lifetime，不借用/回调/释放RX槽；常规poll仍使用RX_SLOTS。
  超容量参数拒绝；队列中的记录继续由固定池拥有，普通poll后来处理。
- `ws63_native_channel_poll_control`只接受既有LINK_READY/owned且未请求停止的owner。
  与普通poll共用 `ws63_native_channel_work`，包括native terminal、环境/LM销毁、故障及
  退役处理；没有删掉生命周期检查来获得更早回调，也不会用该入口构造新IOB。
- `ws63_service_channel_poll_due`仅所属Host、无busy、正确stream代次、已启用接收和timed
  槽可调用。pending/working生命周期请求优先，返回BUSY交给常规轮询。先检查父链和due，
  再走上述control-only lifecycle；native已退休/停止、terminal非0、安全失效、失步或
  父链消失均不能交付旧帧。丢失/故障沿原fence/清理机制处理，不能强制释放在途资源。
- 原periodic函数仍在回调前读真实时钟，真正过期/不完整的帧仍为LOST。没有将observed
  回填为due，没有提早交付未到期帧，也没有改验收器允许晚帧。它的私有backend交付与
  后续正式应用回调/实际消费是不同边界，继续分账。
- due入口不排空新RX、不收集TX完成、不生成源、不执行冷报告、不循环补发、不重装
  source timer。完整轮询仍在同一Host callback后续执行，正常endpoint拥有rearm和STOP。
  正式应用回调仍经过Host/session安全与状态检查；ISR不执行应用逻辑。
- 增加7个Host拥有的有界计数，冷报告 `DUE_PRIORITY_SCOPE`。checks/runs/deferred和
  实际delivered/late/incomplete分别计数，runs不能当成功帧；溢出前拒绝。它不是服务上界。

## 模型、构建与静态边界

- 默认 `host-due-priority-20261105-r3` 222/222，大池
  `host-due-priority-pool-20261105-r1` 223/223，ASan+UBSan通过。保留r1测试变量声明
  位置导致的编译失败、r2中间验证；没有改写旧输出。
- 原生真实C队列模型证明budget0后记录仍持有、没有借用回调/释放，后续正常poll照常
  排空；拒绝ISR/错误预算。原full RX、copy/release、quarantine和cascade测试继续通过。
- native-channel模型确认control入口不启动新链路、传入真实zero预算，拒绝错任务/ISR/
  polling重入/STOP，保留terminal故障和资源所有权。
- secure service/assembler模型用同一个held SDU作反例：due=2ms、deadline=4ms，普通
  路径先经过额外5ms工作而返回LOST；due路径在2ms用实际时钟交付VALID，后续完整poll
  才处理5ms普通工作。实际到4ms仍LOST。测试还覆盖pending STOP、terminal、安全、
  断链、sync超时、代次、重入及计数极限。fixture为私有backend callback，不能直接当
  正式应用或无线成功；另有原endpoint/core模型验证任务回调/STOP/rearm契约。
- 链接审计用实际ELF FUNC边界核对session→owner→due worker、同一native生命周期、
  zero-budget实际参数、terminal/security/sync、两次父链检查、原periodic交付及完整
  普通poll保留。模型负责分支/所有权；这些selected call见证不是完整CFG、ROM或WCET。
- 第一次SDK编译/链接后的旧LLCP审计要求普通poll直接调用owned start；拆出共用生命周期
  后此直接边不再成立，原r1拒绝保留。审计已核对普通poll→实际共用body→owned start
  两条真实边，并保留原直接路径支持；孤立helper或缺任一调用边均不通过，不以符号
  存在代替接入。

298项evidence工具、55项profile/stack/campaign及33项针对security/relay的工具测试通过。
node1-r3/node2-r1 SDK通过，manifest分别451/451、453/453，各245份C/H与此实现一致。
入口due审计6项及priority审计11项、LLCP64项、private install9项、secure PCM20项全部
通过。r2还保留了相同拆分导致旧reaper直接边检查失败；三处审计现在共用同一个实际
单层生命周期调用链读取器，原译码/构造/安全回收检查都保留，不放行缺边或孤立helper。
signed SHA-256分别为：

- node1 `7e8d139e0e44424246d54fe7a24682adecbcbca0830328039c074e24d2f5c0f5`。
- node2 `92054624686a61dde785fcfca0bdca07279688afecc7eb8443808f1e434f96f8`。

音频组件SRAM输入144311B、RW144283B，比88ea3de7增加32B；非SRAM代码/RO分别
182499/182633B。不是全机RAM，厂商对象、对齐、堆、任务栈和Controller EM另计。
所选OPEN2720B、构造2896B（增加16B）；urgent periodic delivery前沿144B、public poll
前沿176B分别记录，不能把顺序分支相加。实际due worker入口48B、native RX budget入口
64B；共用lifecycle128B为入口分配，不代表所有后续SP调整/ROM/间接回调/上下文保存。
源码/命令/原始失败/模型/SDK/map/静态审计索引位于
`artifacts/ws63-audio/due-priority-evidence-20261105-r1/`，receipt固定源码commit。
软件提交时本候选尚未烧录；硬件结果必须按精确镜像单列。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_budget_evidence test_pcm_profile
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy PHY_JSON
```

以上命令只构建/分析，不访问设备。完整SDK命令为既有secure1440/kernel/schedule/entry
候选增加 `--pcm-due-priority`；烧录和campaign仍单独按既有授权执行。原始固件、日志、
模型及索引放artifacts，正式工具复用README对应组。不授予PROOF_SERVICE/ALL、clock或
资源上界，不把元数据完整性通过当PCM质量通过；硬件另行记录。

下一步两板角色交换核对正式RX/实际消费、迟到/补零、source/TX持续供给、native RX
错误、正常STOP/RELEASE、栈水位和资源回收。仍需完整共享Host/IRQ响应、RX分层持有、
跨组可靠时间界、多SDU供给/加密身份、真实业务初选与正常更新；不因本修复缩小goal。

## 2c18fbb0 两映射执行：质量仍未通过

实际源码 `2c18fbb0b70c53a066c232bd1647938b470250dc`，两SDK及SHA如上，四次flash/
reset退出码均0。依次G301/T305、G305/T301，完整观察45.1995/45.1867秒；源配置3秒，
实际提交如下，不把观察窗口当持续业务。仍是secure1440B/10ms mono、A8/R6、14/13、
60ms sink和原2ms r1，没有操作GPIO、分析仪、I²C或ES8311。

| 映射/端点 | 提交 | 正式RX | 有效消费 | 补零 | native RX错 | 全部r1迟到 | priority runs/有效/迟到 |
|---|---:|---:|---:|---:|---:|---:|---|
| G301/T305：G301 | 300 | 286 | 280 | 12 | 1 | 12 | 291/280/11 |
| G301/T305：T305 | 302 | 300 | 295 | 0 | 0 | 0 | 300/300/0 |
| G305/T301：G305 | 300 | 291 | 285 | 9 | 0 | 10 | 300/291/9 |
| G305/T301：T301 | 304 | 300 | 295 | 0 | 0 | 0 | 300/300/0 |

1191次真实priority checks=runs、deferred/errors=0；其私有periodic边界有效1171、迟到20、
incomplete0。另有普通路径6次有效交付和2次迟到，不能把priority runs当正式应用帧数。
正式回调1177、实际消费1155，22帧STOP后取消；21次补零不算成功。应用内容/重复/乱序/
越界/ISR回调错误记录0，每端首4个正式回调的16份全帧CRC由独立模式重建核验；不是16份
原始全帧payload捕获。两个G的严格unfragmented对账诊断仍false，两轮原control-result
仍FAIL/exit1及1440 aggregate未覆盖；未修改任何质量验收器放行。

2644次native PHY/slot readback匹配。四端业务review仍UNKNOWN/known0、proofs/selected/
execute0，不因新交付顺序授予SERVICE/资源/clock或AUTO。1206个TX submitted=programmed=
returned=collected，结果仍UNCONFIRMED；安全退休不等于发送成功。四端正常TERM/ACK或
TERM_RX、STOP/RELEASE；已列native/RX/TXPD/buffer/public池均0、credit恢复2。
Host阶段峰最高3668/8192B、overflow0。1206个source job最大2859us、overrun0；完整
callback样本最大2879us。priority endpoint最大查询至返回2428us，包含可能抢占/应用工作，
不是纯私有控制开销或未来上界。

**该v1候选保持隔离，不提升为默认或推荐模式。** 上一88ea3de7两映射G各迟到2；本候选
本次为12/10，未显示质量改善。两组有限短测没有随机化/重复交叉，不能据此证明某一个
新增guard或代码位置就是差异根因，也不能用模型中消除5ms等待的反例覆盖真实结果。
native RX队列高水位为1；本次未单独测得新RX身份处理的完整成本，不把它当全部迟到原因。

实际首次4份故障/端（其余8/6条仅计数、缺失明细保持未知）支持继续拆分响应时间：

| 端/group | timer late | fire→enqueue | enqueue→Host | Host→失败 | 总窗口 |
|---|---:|---:|---:|---:|---:|
| G301/37 | 1531 | 154 | 81 | 251 | 2017 |
| G301/45 | 368 | 175 | 61 | 1469 | 2073 |
| G301/46 | 29 | 628 | 1141 | 256 | 2054 |
| G301/107 | 415 | 116 | 80 | 1393 | 2004 |
| G305/47 | 600 | 870 | 128 | 478 | 2076 |
| G305/75 | 241 | 1402 | 110 | 271 | 2024 |
| G305/100 | 239 | 1382 | 147 | 258 | 2026 |
| G305/137 | 291 | 1290 | 115 | 478 | 2174 |

八条均同due/token实测，不是最近timer猜配。G301/37和107前一Host post分别跨due1496/
375us；它是重叠占用，不能加到表中总计，也尚未由此确定post内部具体工作。
入口一次检查不能防止后续工作期间跨due；同时其它样本还存在fire→enqueue或enqueue→
Host等待，单补尾部也不能宣称解决全部问题。继续核查已到期工作在源/提交之后的有界
服务和绝对rearm，以及整个Host/IRQ/高优先级干扰，不扩大原期限或盲改共享任务优先级。

后续组合候选应复用已有entry/tail实现，避免重新生成源或循环追赶；只有源origin已经
完成真实对齐、代次仍匹配且处于STREAMING时才能按next source/RX/playout重装绝对wake。
回调请求STOP或故障后必须取消；source_alignment_pending时不能用旧trace origin重装。
必须用独立版本记录两处服务、保留v1失败对照。历史tail的G runs0发生于其当时相位/
实现，不能直接套到当前250us源相位；也不能先假定组合必然有效。

另保存只读工作量线索 `due-priority-next-cost-static-20261105-r1.json`：精确本候选ELF/
源码显示通用PCM生成/校验在标量循环中调用sample_word；ramp identify先计算layout，
随后通用verify再次计算。它不是函数耗时、已实现优化或根因证明。后续优化必须保留
16/24/32位、声道/回绕/溢出、完整逐字节校验及独立模式等价证据，不靠删掉内容检查减负。

本次无外部时钟校准，physical_bound_verified=false、消费calibrated=0；本地约62ms驻留
不能用作≤100ms或≤30ms证明。失步恢复/远端复位/软件重启循环、安全负面、完整普通SLE
和长测本轮未执行。单周期正常回收不扩展为跨轮资源验收。

原始run：`control-due-priority-g301-20261105-r1`、`control-due-priority-g305-20261105-r1`；
对应phy/business-review/kernel-context/runtime-budget独立JSON均通过记录完整性。
原始日志、分析命令/退出码、固件和源码索引链固定于
`artifacts/ws63-audio/due-priority-hardware-evidence-20261105-r1/`；便捷summary不是新增验证器。
当前停在G305/T301，正常清理完毕，无本轮采集在运行；goal及全部未完成验收保持ACTIVE。

## 2026-12-06 派发后覆盖下一已持有帧

上次 320 B／10 ms 冻结实板短测的 5 条同目标、同 token 记录显示，完整帧在本地目标前
485～1328 µs 已持有，普通 STREAM timer 仍在目标后 1341～1775 µs 才装载。该轮的
退场镜像身份已经另行复核。保存的 UART 没有为这 5 帧记录前一个槽何时取出，不能把
本次修正归成这 5 条失败的共同根因。原质量 FAIL 保留。[短测证据](resource-investigation.txt)

当前代码可独立复现一个缺口。较早槽已获得恰好等于本地目标的 timer 时，RX 的待重试
标志归零。后一个槽即使已经持有，在普通周期派发、快速任务派发取出较早槽后，也可能
继续等 Host 尾部的 STREAM 装载。修复在已有周期服务入口比较派发前后的槽数。只在有
槽实际退出且仍有槽待服务时，复用现有 Host timer 覆盖逻辑。已有更早的 Host 或共享
源义务保持原优先级和所有权。新覆盖继续使用当前流代次、最早的真实 assembler 目标、
既有 STOP 和 native 退休门禁。

测试复用实际 native FIFO、周期 BODY、公开任务回调及数字 sink 的组合夹具。第一帧走
原生 FIFO。后续已持有槽由夹具在真实周期 assembler 边界注入，检查两个方向、普通周期
入口和有界任务入口、正常 STOP 与回调 STOP。后一目标仍是原绝对时间。测试保持先前
已通过的较早 timer 重试、内容校验、回收、credit 和回调上下文断言。4 个场景在旧生产
C 上缺少下一覆盖，加入修复后通过。证据在
`artifacts/ws63-audio/rx-cover-next-held-20261206/{before-final,after-final}.log`。

全量 Clang ASan／UBSan 主机 1742 项、工具 1922 项通过。首次全量构建的
`/tmp` 配额失败保留，持久盘重新构建后完成。节点 1 首次签名后在 ACB 审计抽取
临时对象时遇到同一配额限制。保留原失败日志，并对同一已签名 ELF 单独重放剩余
ACB 和 IRQ 队列审计。两个审计均通过。源 timer 链接审计对旧固件仍通过 23 项。

两张 SDK 候选均完成签名核对和 24 项源 timer 链接检查。实际入口 `work`
仍为 32 B，`due_owned` 由 48 B 增至 64 B。只核对选定函数入口分配，
没有新的实板 Host 栈水位。构建命令及签名、ELF 和 FWPKG 哈希保存在
`artifacts/ws63-audio/rx-cover-next-held-20261206/{sdk-node1-command,sdk-node2-command,verified-builds}.json`。

节点 1 和节点 2 的扇区对齐写入上界分别为 `0x3e0000` 和 `0x3e1000`。
节点 2 多出一扇区。只读复核两板应用分区均为 `[0x230000,0x470000)`，
双读保存 `[0x3e0000,0x3e1000)` 并与原始备份匹配，前后 CPU 均运行。
复现使用同一证据目录的 `read-next-sector.py`，输出在 `new-sector-readiness/`。
两板保留 relay 应用。本轮未烧写、复位或启动新的 PCM／RF 试验。

构建的 `pcm_rx_cover_advance_version` 标记这个装载行为。统计 `retry` 仍记录利用
同一 timer 入口实际完成的覆盖次数，包含槽推进后的装载。独立于正式交付、消费和计时
超差。当前没有增加 timer、缓冲区或协议状态；也没有移动 r1、2ms 工程门槛或播放目标。
修复范围为两个槽的顺序交接。空口、真实 Host 等待、实际资源回收及 M0～M5 继续
按原判据验收。

### 首轮实板结果

使用 `00b25b06c` 的冻结候选。G305 节点 1 签名 SHA-256 `f8052a41e2cfd1be78a5b520829ad6063128413ed5c73197ae497c59f498bc53`，T301 节点 2 为 `563313c731395dcbe8086b4d1c4714d21e2c4308e20e5576fdb0df8e9b3a1b15`。写入回执、精确范围和旧应用恢复包保存在 `artifacts/ws63-audio/rx-cover-next-held-hardware-20261206/`。

首次写后 AP1 核验在 305 的 `0x3dff00` 读到 256 B 全零，签名内差异 120 B。原执行停在镜像门槛，未启动受控无线轮次。通过 `readback-recovery/verify_installed.py` 单独复核同一范围和最后 4 KiB 扇区，再完整读取 305 的 1,769,472 B 和 301 的 1,773,568 B，两块板均逐字节匹配，后一范围包含预期擦除尾部。复读期间没有复位或写入。首次读零的内部原因未确定。确认两块板底层资源静止、CPU 已恢复后，`readback-recovery/resume_capture.py` 继续原计划中唯一一轮。

保持 320 B／10 ms 安全周期 BODY 配置、既定缓存、时隙、credit、r1 和本地 2 ms 门槛。实测观察窗 40.047 s。下表源时长用本地首末生成时间计算，接收和消费统计是同板接收对端的计数。

| 板／媒体代次 | 实际源时长 s | 本地生成 | 正式回调 | 数字消费 | 补零 |
|---|---:|---:|---:|---:|---:|
| G305／1 | 2.989947 | 300 | 182 | 182 | 115 |
| G305／2 | 2.989944 | 300 | 212 | 212 | 88 |
| T301／1 | 3.010387 | 302 | 217 | 217 | 81 |
| T301／2 | 3.040228 | 305 | 179 | 179 | 120 |

同 child 的两个媒体代次均完成正常 STOP、复用 START 及最终 RELEASE。两方向首次封装见证匹配，首事件 live map 观察通过。正式回调共 790 帧，内容错误、重复及 ISR 应用回调均为零，独立复算 16 个回调 CRC 捕获均匹配。两端数字消费 790 帧，补零 404 次。TX 的 906 个原生提交均完成安全退休及取回，状态全部 `UNCONFIRMED`，其余 301 次为本地期限过期。两端均恢复至 credit 2、公开池当前占用为 0。退场快照确认资源静止和 CPU 恢复，随后全应用区、SRAM、TCM、策略和分派读回通过。两端 36 个 Host 栈阶段记录的最大水位分别为 G305 3656 B、T301 4532 B，栈各为 8192 B。此为本轮观测范围。

本地期限过期中，276 次在 SELECT，25 次在 PUBLISH。SELECT 的子计数中 156 次在提交收据时已过窗口，86 次在取时完成时首次越过窗口。两方向 `native programmed − RX queued` 分别差 8、14，原因未知。`RX queued − formal` 分别差 22、72，其中已记录的本地 r1 拒绝 21、70。另有 3 个差额未完成逐帧归因。两方向 9、11 个原生错误描述符单计。这些是同 child 的阶段计数差，尚不能将事件逐帧对应或归为空口丢包。

应用前的本地 r1 计数共 59 次准入迟拒、32 次派发迟到。前 4 份样本／端都关联到相同代次、目标和 timer token。完整帧早于目标 496～1327 µs 已持有，STREAM timer 晚于目标 1333～2681 µs 装载，距离前一 Host post 退出仅 33～49 µs。8 条均能关联当前 post 的阶段。2 条进入当前 post 前已超本地截止点，1 条在入口的已持有 RX 检查期间跨越截止点，另 5 条在 `root-native-rx` 的墙钟区段跨越。区段包括等待及抢占，目前只定位跨线位置。前一 post 的工作组成及准入迟拒的逐条身份仍缺失，其余 83 条没有逐条快照。上一轮相同映射为 1203 帧生成、756 帧正式回调与消费、431 次补零。本次的计数变化来自单轮对照，尚不能归因于补丁。优先定位前一 Host post 延续至目标之后的工作和两次 RX 服务机会之间的交接，同时追踪 SELECT 前的收据与取时等待。

原始质量结果仍为 FAIL。没有交换 G/T、IQ 或校准后的端到端延迟。产物目录 `artifacts/ws63-audio/control-rx-cover-next-held-g305-20261206/` 保留原 UART、原 `control-result.json` 和实际冻结分析器。可用该目录的 `analyze_control.py <该目录> --read-only` 原样重放。`readback-recovery/compare_capture.py` 按独立的启动身份、代次和资源账复核，保留既有判据。`python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/rx-cover-next-held-hardware-20261206/readback-recovery/evidence-index.json` 校验固件、原始日志、读回和复算产物。无附加无线轮次。M0～M5 均继续按原验收计划推进。

### 本次 Host 回调结束前处理已持有的到期帧

上轮八条可按同目标和 token 关联的派发失败中，帧在目标前 496～1327 µs 已持有。实际 STREAM timer 装载落在目标后 1333～2681 µs，当时上一个 Host 回调还要 33～49 µs 才退出。前一轮已经在弹出一帧后为下一持有槽补覆盖。这次处理另一处路径，即本次回调最后一次普通 RX 检查之后、重新装载 timer 之前到期的持有帧。只有六条历史样本的装载还处在原截止点内。任务能否在余量内完成所有校验和回调需实测。

`audio_pcm_endpoint_rearm_after_flush()` 只在独立源 timer、BODY 任务服务和既有 post-flush 装载同时启用时，在同一 Host 任务内为已经到交付目标的持有帧执行一次有界 RX 服务。通过原 `ws63_service_channel_poll_due()` 检查父连接、安全、无线状态和 STOP 准入，再走正式 `audio_backend_poll_rx()` 交付。控制查询的原生 RX 预算为 0。应用在回调内接受 STOP 时立即关闭准入，随后按已有 sink 排空时间轴重新选 timer。保留原绝对源时刻、r1、本地 2 ms 截止、缓存和 credit。过截止的帧仍按原迟到状态报告。

新增的 `POST_FLUSH_HELD_RX` 只在退休时输出本轮有界服务调用次数。校验器检查同一父连接及最终媒体代次、记录完整性和计数上限。判定交付及消费仍使用正式回调、sink 和现有每帧计数，调用次数可包含控制门禁挡下或已超过截止的尝试。

实际 C 回归使用原生 FIFO、周期组装器、服务通道和公开 PCM 核心。G/T 各覆盖正常接收和回调请求 STOP，验证可在原本截止内交付持有帧，等待中的第二个 RX 描述符留在队列。真实端点选择器的回归同时检验下次绝对源时刻和 STOP 唤醒。旧选择器用同一端点回归会在目标检查处失败，编译旧例时仅补了未使用变量的夹具标记。全量回归另校正了旧等待夹具，零预算的控制轮询只核对控制状态，注入等待仍发生在实际消耗 RX 的非零预算入口。

复现入口如下。原失败、回归日志、链接指令及固件清单保存在 `artifacts/ws63-audio/held-rx-flush-tail-20261206/` 及两端 SDK 构建目录。SDK 清单的编译基线为 `6ebc56e43`，实际参与编译的 app／core／platform 和 CMake 源文件按保存哈希与当前实现逐一核对。后续主机夹具修正另见主机快照。

ASan／UBSan 主机全量 1746 项和 Python 工具 1923 项通过。确认旧端点回归在指定断言失败，修复后的目标组 10 项通过。两张 SDK 签名构建完成，清单哈希分别匹配 1272／1272 和 1261／1261 个文件。两张 ELF 各 10 条直接调用边证明正式 RX 及原控制预算路径已链接，执行时序及峰值仍待实板观察。

```sh
python3 tools/ws63_audio/test_host.py <新证据目录名> --sanitize
PYTHONPATH="tools/ws63_audio:../../opensparklink/sparklink-sim/src" python3 -m unittest discover -s tools/ws63_audio
python3 tools/ws63_audio/verify_evidence.py build artifacts/ws63-audio/build-held-rx-flush-tail-node1-20261206/manifest.json
python3 tools/ws63_audio/verify_evidence.py build artifacts/ws63-audio/build-held-rx-flush-tail-node2-20261206/manifest.json
```

首轮硬件对照使用同角色 G305／T301，各端两段名义 3 秒源，观察窗口 40 秒，保持既有加密周期 BODY 和所有准入条件。两板应用写入范围均为 `[0x230000,0x3e1000)`。305 多出的一扇区纳入写前对账和恢复包。固定映射、源配置、签名及恢复范围见 `artifacts/ws63-audio/held-rx-flush-tail-hardware-20261206/plan.json`。质量、资源和是否实际执行分别记录。

### 同角色实板对照

应用 `64e6dc077` 所对应的冻结构建完成一轮 G305／T301。G305 节点 1 签名 SHA-256 为 `975cf6079261b50fbe10d3a7fbd02ee94f2315d7b4436be42dff0ac126519eae`，T301 节点 2 为 `0a290fe244043387767b535eb2f4dfb185a5135008bf0bae6c5d0ff91c29db60`。两板旧应用读取、305 扩展扇区、迁移前静止检查、应用区写后完整比对均通过。观察 40.050 秒，源运行时段按每轮首末生成计。G305 的接收来自 T301，T301 的接收来自 G305。

| 本地板／代次 | 源运行（秒） | 本地生成 | 对端帧正式回调 | 数字消费 | 补零 |
|---|---:|---:|---:|---:|---:|
| G305／1 | 2.989982 | 299 | 219 | 219 | 81 |
| G305／2 | 2.989909 | 300 | 238 | 238 | 61 |
| T301／1 | 3.019917 | 303 | 258 | 258 | 41 |
| T301／2 | 3.019921 | 303 | 277 | 277 | 23 |

同一底层通道的两次 START、两次 STOP 及最终 RELEASE 通过，第二次 START 复用通道。两个方向的首个封装见证及首事件 live map 均通过。同一启动身份下，两板内容错误和重复交付均为零，16 条正式回调 CRC 见证均通过。1,205 帧生成，其中 992 个对端帧经正式回调且已消费，补零 206。1,071 项底层 TX 安全退休和取回，状态均为 UNCONFIRMED，134 次本地 TX 过期，其中 SELECT 86、PUBLISH 48。两板公开池归零并恢复到 credit 2。36 条 Host 栈阶段记录中，G305 最大水位 3656 B，T301 为 3960 B，两端栈均为 8192 B，均未记录溢出。

| 同角色短测 | 上一轮 | 本轮 |
|---|---:|---:|
| 正式回调并消费 | 790 | 992 |
| 补零 | 404 | 206 |
| Host 准入迟到拒收 | 59 | 64 |
| Host 派发迟到 | 32 | 4 |
| 本地 TX 过期 | 301 | 134 |

退休实录显示 G305 365 次、T301 283 次本轮新增持有帧服务，均通过记录契约核对。这些值只计调用。两次短测观察到的差异不能量化由这一改动挽回的帧数。候选的 10 个原生 TX 到对端 RX 入队计数缺口仍标为 UNKNOWN。RX 入队到正式回调还有 69 个计数缺口，其中 64 次准入拒收和 4 次派发迟到，剩 1 个无法按当前原因计数对齐。按帧关联未完成。

4 次派发迟到中，3 条有同目标和 token 证据。三次异常的 Host 均提前约 2.8～3.0 ms 进入。目标时刻都落在本次 Host 的周期处理区间。两个截止点落在 source flush，另一个落在公开核心区间。上一轮八条相邻回调尾部特征在本轮这三个样本上未出现。时间区间包含中断和抢占，只能定位截止点相对任务阶段的位置。

保留式 RX 链已按父连接、媒体代次、事件组和失败序号关联 G305 两条准入迟到样本。原生队列分别在条件投影目标前 1892 和 1872 µs 发布，当时 Host 正在根 RX 阶段和 LLCP 阶段。两帧均到后续通道原生轮询才取出，各晚于目标 44 和 75 µs。入队至取出等待分别为 1936～1938 和 1947～1949 µs，时间投影阶段另耗 368 和 335 µs 墙钟时间。准入决定分别晚于目标 466 和 465 µs，仍有 1534 和 1535 µs 本地派发预算。其余 62 次准入失败未保存逐帧链。下一轮优先验证根 RX 检查之后到达的帧如何及时唤醒现有 Host 接收任务，沿用原门槛并保持控制预算隔离。

质量原判仍为 FAIL。两板退场资源快照通过，CPU 均恢复运行。完整应用区、SRAM、TCM、原生策略及分派表均通过读回，保留本轮候选及已校验的两份恢复包。没有额外轮次、G/T 交换、IQ 或校准端到端时延。原 UART 和原判据保存在 `artifacts/ws63-audio/control-held-rx-flush-tail-g305-20261206/`，冻结分析器重放与原结果逐字段一致。

硬件执行命令、完整读回及独立复算保存在 `artifacts/ws63-audio/held-rx-flush-tail-hardware-20261206/`。从仓库根目录运行 `PYTHONPATH=tools/ws63_audio python3 <该目录>/compare-capture.py --output <新输出目录>` 可复算。原数据与工具的 SHA-256 核对入口为 `python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/held-rx-flush-tail-hardware-20261206/evidence-index.json`。这轮不关闭原 M0～M5 的持续交付、同步恢复、安全及普通 SLE 验收。

### 在 LLCP 返回后检查已经发布的原生 RX

上一轮 G305 两条已关联样本的 LLCP 返回时刻分别在目标前 427 和 445 µs。原生队列发布时当前 Host 已经持有工作槽，IRQ 只通知现有唤醒事件。当前 Host 不重入，随后的属性处理、父连接鉴权及通道工作先于正常取出。在冻结的正式 PCM 镜像中，旧空 ISO 诊断路径的无条件根 RX 轮询没有链接到控制回调。两条样本的真正取出均在后续通道原生轮询。

`--pcm-rx-after-llcp` 为同一 retained BODY 配置提供单变量对照。LLCP 返回后在现有 Host 任务上读一次队首标记。只有句柄、父连接代次和 RX 代次匹配时才调用原单条预算入口。检查不借用记录、不清理通知、不启动第二个任务。原入口重做 STOP、控制事务、父连接及通道门禁，实际投递仍走周期组装及公开回调。未选本开关的构建保留原调用路径。正式 r1、2 ms 截止、缓存、无线参数、TX credit 和队列容量均沿用原配置。

退休记录 `RX_AFTER_LLCP` 单独报告检查、队首匹配、原入口运行及其组装器返回成功次数。最后一项可包括组装器接受的重复内容，正式回调和数字消费继续使用原计数。有匹配队首才记录一次 RX 阶段边界，活动态无新增打印。计数和阶段样本均没有未来延迟上界含义。

使用真实原生 FIFO、通道、周期组装和公开核心的 C 回归。主机夹具重放原路径在目标后 44 µs 取出、投影耗时 360 µs 的等待。G/T 两角色的旧路径均记录准入迟到，候选在目标前 450 µs 进入原取出路径后均能正式回调及消费。每次最多借一条。还检查了队首身份不符、空队列、父连接更新、错误任务、ISR 调用，以及正式回调内的 STOP。夹具模拟其中的时钟、原厂 Controller 和退场，实板是否有相同余量另行判断。

复现使用 `artifacts/ws63-audio/rx-after-llcp-20261206/` 下保存的 SDK 命令和实际主机日志。硬件对照沿用 G305／T301、两段名义 3 秒源和 40 秒观察的冻结条件，应用区范围 `[0x230000,0x3e1000)`，保留上一配置的恢复包。冻结计划及原始设备输出留在 `artifacts/ws63-audio/rx-after-llcp-hardware-20261206/`。

ASan／UBSan 全量 1752 项和 Python 工具 1924 项通过。针对性 14 项覆盖新回归和旧的两条持有帧服务路径。两个 SDK 均验证了 LLCP 后的位置、仅检查匹配队首、原单条预算调用，以及无单独公开派发。签名分别为节点 1 `b953cb36aaa2e55f7addeae91008cd042865268b5b8c4f40edf2569f3ae8a330`，节点 2 `402f1cd65ebcc2f06b51dca8f71ea80479e24aac7052be45d896acf56ae06f84`。两份构建清单分别核对 1360／1360 和 1262／1262 个文件。首个构建命令被旧配置允许列表拒绝，补入新开关后按同一硬件配置构建。

### LLCP 后取帧候选的实板结果

`7904fac7` 的冻结候选完成 G305／T301 单轮，观察 40.060 秒。G305 两段源为 2.989882／2.989907 秒，T301 为 3.019910／3.020089 秒。本轮各板正式回调和消费分别为 G305 221／238 帧，T301 260／264 帧。双端写前、写后全应用区比对，以及最终资源快照均通过。同一底层通道完成两次 START、两次 STOP 及最终 RELEASE，首事件 live map、首包双向封装见证和 16 条独立回调 CRC 均通过。两板内容错误和重复交付均为 0。

| 同角色短测 | 上一轮持有帧重装 | 本轮另加 LLCP 后取帧 |
|---|---:|---:|
| 生成 | 1205 | 1205 |
| 正式回调并数字消费 | 992 | 983 |
| 补零 | 206 | 211 |
| Host 准入迟到拒收 | 64 | 12 |
| Host 派发迟到 | 4 | 1 |
| 本地 TX 过期 | 134（SELECT 86／PUBLISH 48） | 193（SELECT 132／PUBLISH 61） |

冷记录核验通过。新入口在 G305 和 T301 分别实际取出并得到组装器成功返回 46 和 47 次。1,012 个 TX 安全退休，全部保持 UNCONFIRMED。两端 credit 恢复至 2，池使用量归零。仍有 10 个原生 TX 到对端 RX 入队的 UNKNOWN 计数缺口。RX 入队到正式回调有 19 个缺口，准入和派发迟到计数共 13，尚余 6 项不能按现有计数归因。质量原判保留 FAIL，单轮总交付未改善，开关保留为隔离候选。

5 条可按身份关联的剩余准入迟到，现在都已在本次 Host 回调进入前发布，并在本次根 RX 取出。G 侧 4 帧发布后前一回调仍运行 1.714～2.155 ms，当前回调直到条件目标后 61～423 µs 才进入。T 侧一帧在前一回调退出 529 µs 后发布，距下一 Host 回调进入仍有 5.050 ms。当前记录无法把这段等待唯一归到 RX 通知、生产者持有或任务调度。另 7 次准入拒收超出有界逐条记录。剩余一条派发迟到的目标与截止分别落在当前周期处理和 source flush。

优先核对源提交的 SELECT／PUBLISH 过期，以及 RX 发布到下一次 Host 入场这两类剩余等待。当前同角色对照只提供阶段和数量证据，无法单独解释增加的 TX 过期，也无法给出最坏时延或两角色结论。未交换 G/T、采集 IQ 或执行跨端时延校准。

两端退场后 CPU 均恢复运行，完整应用区、SRAM、TCM、原生策略和分派读回通过。固件保留在板上，恢复包已校验。原 UART 和原判据在 `artifacts/ws63-audio/control-rx-after-llcp-g305-20261206/`。从仓库根目录运行 `PYTHONPATH=tools/ws63_audio python3 artifacts/ws63-audio/rx-after-llcp-hardware-20261206/compare-capture.py --output <新输出目录>` 可复算，独立比较结果两次逐字节相同，冻结分析器与原判据逐字段相同。完整哈希核对入口为 `python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/rx-after-llcp-hardware-20261206/evidence-index.json`。

### 两次同角色短测的 TX 收集截止归因

离线读者先以各轮原冻结工具重放原始 UART，再按板号、父代次、源代次、票据和记录槽连接两次 STOP 计数及末代票据。四个阶段在这两轮的八份 STOP 记录均只见一种失败结果 `EXPIRED`，因此阶段／结果可以对账。今后混有其他返回码时保留边际计数。以下均为本地提交拒绝。

| 截止边界 | 持有帧重装 | 再加 LLCP 后一次取帧 |
|---|---:|---:|
| 完整 SDU 领取结束已过截止 | 33 | 52 |
| 领取及时，取钟后的观测已过截止 | 26 | 49 |
| 其余 SELECT | 27 | 31 |
| PUBLISH | 48 | 61 |
| 合计 | 134 | 193 |

增加的 59 次中，有 42 次落在领取及取钟观测两类。仅在末代保存了单独的选窗完成门禁总数。两轮末代其余 SELECT 的 8 和 10 次均为该门禁，第一代相应的 19 和 21 次未分细类。`clock_observed` 是返回后的本地时间，前段还包含准备、取钟和抢占。

本轮保存的 8 票中，2 票领取完成时已迟 439、1083 µs，3 票在取钟后的首次观测晚 491～784 µs，3 票在选窗完成仍有 237～1355 µs 余量、原生入口却已迟 520～663 µs。后 3 票均未到 EM 复制。T301 票 306、308 的 IRQ47 各覆盖原截止点，最长 BT 任务记录分别在截止前后，且不能对未保存的区间作归因。G305 票 317 无对应 IRQ 计量。G305 票 310 在领取与取钟观测之间的同票 IRQ47 也覆盖截止点。两轮末代分别保留 8/46 和 8/84 条失败票据，第一代没有该前缀。

现有 `PUBLISH_ATOMIC` 的历史固定四轮对照已显示 T 方向的 SELECT 增量可大于 PUBLISH 降幅。本轮证据把主要排查段收敛到产生后进入适配器以及取钟观测之前的调度，继续使用原收集截止、r1、2 ms、缓存、credit 和两次正式启停。IRQ 覆盖只给出同期墙钟证据。本轮未把额外 RX 入口或 IRQ 内的单个函数定为总体差额的根因。

以下复算只读文件，派生结果在 `artifacts/ws63-audio/tx-expiry-cutoff-review-20261206/`。两轮原媒体判据仍为 FAIL。

```sh
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-rx-after-llcp-g305-20261206 \
  --tx-expiry --budget-partition --preclaim --body-preparation --replay-current \
  --output /tmp/ws63-tx-expiry-review.json
```

### 同一签名固件交换物理板角色

复用 `7904fac75` 已签名的两个节点，在 G301／T305 上执行固定一轮，零重试。写前按原安装回执核对两块板的完整应用和静止资源，写后分别比对 `[0x230000,0x3e1000)` 的整区字节及填充。无线观察 40.0666 秒。G301 两段实际源首末跨度 2.989842／2.989855 秒，T305 为 3.010046／3.019951 秒。PHY、调度、r1、缓存、队列及 credit 均沿用原镜像。

| 同一对镜像 | G305／T301 先前实板 | G301／T305 本轮实板 |
|---|---:|---:|
| G 发送方向，正式回调并消费／产生 | 524／600 | 532／600 |
| T 发送方向，正式回调并消费／产生 | 459／605 | 401／605 |
| 补零 | 211 | 263 |
| 本地 TX 过期，按 G／T | 68／125 | 59／174 |
| 本地 TX 过期，按 SELECT／PUBLISH | 132／61 | 184／49 |
| RX 准入／派发迟到 | 12／1 | 23／2 |
| 原生接受并安全退休，空口状态 UNCONFIRMED | 1012 | 972 |

双向首包见证、计划频道图、首事件 live map、两次正常 STOP、同通道再次 START 及最终 RELEASE 均通过原退休观察。两端分别恢复到 credit 2，公开池归零。16 条留存回调 CRC 独立匹配，正式回调记录的内容、重复和 ISR 应用回调错误均为零。原始整链判据仍为 FAIL，独立读者继续保留每帧关联、空口封装和跨端校准的未验证状态。两端原生 TX 到对端 RX 入队的计数差分别为 4，仍为 UNKNOWN。两端从入队到正式交付缺口 31，23 次准入迟到和 2 次派发迟到后尚余 6 次未按原因闭合。本轮无 IQ。

本轮 T305 的领取结束已过窗为 95 次，其中第二段 76 次。G301 两段合计 20 次。其余阶段走势不同，T 侧 PUBLISH 过期反而由 51 降至 35。T305 第二段 `生成→Host` 和 `Host→flush` 的全量墙钟均值分别为 748.7、758.8 µs，第一段分别为 593.3、566.7 µs。两段之间 `core入口→TX drain返回` 均值则由 1996.0 降至 1802.2 µs。聚合均值与过期票据没有逐条对应。末代的两个同票 IRQ47 最大区间覆盖原截止，位置均在领取完成和取钟后观测之间。两种物理映射均呈现 T 发送方向过期更多，有限两轮无法确定角色与板号的独立影响，也无法给出 IRQ 最坏时间。后续优化应优先对照源生成至 Host 领用及 flush 前的响应时间，同时保留正式 RX 和退休的对账。

原始 UART 和结果在 `artifacts/ws63-audio/control-rx-after-llcp-g301-20261206/`，本轮冻结计划、烧录和读回、`tx-expiry.json` 及 `role-comparison.json` 在 `artifacts/ws63-audio/rx-after-llcp-role-swap-hardware-20261206/`。从仓库根目录运行 `PYTHONPATH=tools/ws63_audio python3 artifacts/ws63-audio/rx-after-llcp-role-swap-hardware-20261206/review.py /tmp/ws63-role-comparison.json` 可只读复算，不执行同目录的设备驱动。

两端退场快照确认资源静止及 CPU 恢复运行。完整应用与运行 SRAM／TCM、策略和实际中断分派复核通过。G301／T305 保留本轮候选，应用整区回读 SHA-256 分别为 `f96c647691a9b70c7805071c4e7aecb35d979e257f282e42e4e29e96375578fd` 和 `3c70457dca67a5d61b999b933a70adb778453955ff0860849f7ee4148e255120`。原读者按原结果重放，角色比较两次产生相同 JSON。`verify_evidence.py index` 核对 241／241 项，索引 SHA-256 `72e7ce564f6280e97179ce015fac1c903c9b910191156c0f5c9b09ade72b7558`。本轮只有两个授权 WS63 实验端点参与。

### LLCP 后重试领取已准备的发送帧

沿用 G301／T305 对照。T305 第二段有 76 次过期发生在完整 SDU 领取完成时或之前。该计数和逐段墙钟分布无法确认其中多少由同一回调内的等待造成。原 `ws63_native_work_kick()` 在当前 Host 项仍 pending 且没有并行 producer 时允许 relay 发布准备结果。当前任务在根 RX 后检查一次已准备帧，下一次检查要等 SSAP、LLCP、属性、通道和普通 Host poll 走完。根 RX 检查后发布的新准备，以及根检查被紧急 RX 阻挡而该 RX 随后已退休的情况，都有同回调内提前领取的机会。

在已有 `--pcm-host-source-early --pcm-rx-after-llcp` 上单独加 `--pcm-source-after-llcp`。它在 LLCP 和既有接收检查之后、属性和通道之前尝试原领取入口一次。原控制、鉴权及 STOP 检查保留，任何 RX／sink 期限或紧急工作仍可推迟领取。开始前的父连接邮箱按原方式加锁检查；领取与下交继续使用当前代次、原租约、原 credit 与公开缓冲。成功走原 `pcm_priority_pass()`，并标记本回调已经运行，使后续源路径继续保持一次 poll／flush。暂缓仍有原控制尾部机会。新检查不重新借用已退休的 RX、移动 r1、延长收集窗或变更无线参数。`SOURCE_AFTER_LLCP` 在退场报告检查及实际进入原 priority poll 的次数，不能直接用于计算成功发射或对端交付。

主机针对性用例 `post_LLCP_Host_claim_existing_slot` 覆盖入口暂缓后同回调领取、禁止第二次 flush、父链断开、STOP、无活动流和旧代次，以及领取后原 poll 未接受时显式失败。现有 endpoint 测试继续核对租约、RX/sink 期限和 credit。工具校验两端选择一致、父代次、冷报告次数及实际 ELF 调用顺序。复现使用两个 `build-source-after-llcp-node*-20261206/driver-command.json`。原 7904fac75 的 G301/T305 录制仍按原 `FAIL` 重放。

主机 ASan／UBSan 1753 项、Python 工具 1927 项通过。首次 `/tmp` 构建遇到配额，失败日志留在 `source-after-llcp-host-20261206/`。在磁盘目录重新编译，源码、JUnit 和日志在 `source-after-llcp-host-disk-20261206/`。两张 SDK 候选通过签名、各 1262 个文件的清单复核和各七项实际链接调用检查。两板候选仍使用 `[0x230000,0x3e1000)`，签名 SHA-256 分别为节点 1 `20e0de91258335f6cc40cd329d42e03fc39c8dafea3f56a57dbe0724cb57f780`，节点 2 `1f395ac5efd21dc92c852b3a8e0e3c3288fc8f7fa1b99f2029e137d686a3b024`。此处是主机与构建结果；实板对照的正常启停、开关实际命中情况和媒体损失单独验收。

两板候选写后整区回读及空闲资源通过。第一次采集命令在参数校验阶段退出 2；由签名清单转成两端采集配置时漏带 `pcm_host_source_early_version`。外层记录提前写了 `started_rounds=1`，它在该次表示命令调用，实际尚未建立采集文件或会话，未触发无线轮次的复位。保留 `source-after-llcp-hardware-20261206/campaign.log` 与 `run.json`。修复采集配置投影后，用两张真实清单离线执行到会话创建前的输出准备边界。正式无线试验复用两张已经读回的固件和原定一轮条件。

#### 同角色实板对照

固件源码 `be0433a95`，采集工具 `152dcdc2`。修正后的唯一无线轮次观察 40.058 秒，两个授权端点各复位一次，未再烧录。G301 两段实际源首末跨度 2.989991／2.989860 秒，T305 为 3.019993／3.030043 秒。320 B／10 ms、60 ms 缓存、条件 r1、2 ms 本地门槛、原收集窗和 credit 均沿用原对照。两端各完成两次 START／STOP、同通道再次 START 和最终 RELEASE，首包双向见证、首事件 live map 以及 16 个正式应用回调 CRC 保持通过。

| 原质量判据下的同角色短测 | LLCP 后取帧 | 再加 LLCP 后源领取 |
|---|---:|---:|
| G301→T305 正式回调并消费／产生 | 532／600 | 569／600 |
| T305→G301 正式回调并消费／产生 | 401／605 | 491／607 |
| 本地 TX 过期 | 233 | 95 |
| 本地过期在 SELECT／PUBLISH | 184／49 | 35／60 |
| T305 第二段领取完成已过截止 | 76 | 0 |
| RX 准入／派发迟到 | 23／2 | 35／2 |
| 数字 sink 补零 | 263 | 137 |

G301／T305 的新入口分别检查 817／747 次，实际走原 priority poll 18／14 次，记录无饱和。单轮的差额包含所有调度与无线变化，无法把减少的 138 次过期全部归到这 32 次调用。1112 个本地 TX 安全退休全部保持 UNCONFIRMED。公开池归零，两端 credit 均回到 2。正式回调的内容、重复、ISR 回调错误和两端播放过期／停止取消均为零。原生 TX 到对端 RX 入队的 UNKNOWN 分别为 4／8；T305→G301 另有 40 个入队至正式回调的缺口，其中 35 次准入迟到、2 次派发迟到、3 次仍无完整归因。原质量判据继续为 FAIL。

第二段有界记录保留七个 TX 拒绝票。五个在选窗结束时仍有 301～1446 µs 余量，到原生入口时已迟 413～708 µs，其中三票的同票 IRQ47 记录覆盖截止。另一个票在选窗完成时已迟 580 µs，最后一个票到发布点才迟 4 µs。七票中未见领取已迟。G301 首段两条带同帧原生身份的准入拒收均在本地条件目标前约 1.9 ms 入队，但根 RX 分别在目标后 1100 和 112 µs 才领取。两条派发迟到在目标前 901 和 810 µs 已完成重组，timer 安装分别比目标晚 2670 和 1923 µs，随后在当前 Host 的 source flush 区间被丢弃。这些墙钟和同票标记分别指向收包唤醒及播放交付任务的调度检查，不能推出固定 IRQ 最坏耗时或空口丢包。

实际 UART 与原结果位于 `artifacts/ws63-audio/control-source-after-llcp-g301-20261206/`。冻结计划、初次拒绝、恢复采集、读回和 `same-role-comparison.json` 位于 `artifacts/ws63-audio/source-after-llcp-hardware-20261206/`。从仓库根目录用 `source_distribution_evidence.py` 的 `--tx-expiry --budget-partition --preclaim --body-preparation --replay-current` 复算 `tx-expiry.json`，然后执行同目录 `review.py <输出路径>`，只读取文件。未采集 IQ，未做跨端校准或候选角色交换。

两端退场静止资源及 CPU 恢复通过，完整应用和运行 SRAM／TCM、策略及分派身份复核通过。应用整区 SHA-256 分别为 G301 `b77d44d1ba0d8cabcaac59dd86adcf22387c6391299340415c90a9b4f78bfe5f`，T305 `d0f1a4b571eb9891025b3b40c5e2f13c8009b1d92e32d7e5a556f838ff27e927`。8 KiB Host 栈实测峰值 3656／3960 B，无越界记录。SDK 编译报告显示新 helper 帧占 32 B，节点 1 控制外层帧仍为 384 B；这些数值各自不包含芯片中所有调用及抢占路径。两板保留候选及独立恢复包。采集工具修复后全量 1927 项测试通过，角色对照结果再次逐字节复算通过，证据索引 274／274 项匹配，SHA-256 `986ab483674142c6315ed8f7e9b0426de6a4a0ea10feb42955a472023152cc96`。

#### 接收截止边界的独立复算

`source_distribution_evidence.py --rx-expiry --replay-current` 复用两次 STOP 的周期计数、保留的 RX 所有者和既有任务阶段标记。准入以本地条件目标的 `>=` 为界，区分入队包络、前一次 Host 退出、当前 Host 进入、FIFO 领取、投影和最终决定。派发沿用原局部截止，只在同一代次、同一目标时报告 timer 装载差。仅标记覆盖该截止点的同一 Host 阶段。离线读者保留原质量判据和结果，执行范围限于文件读取和 JSON 输出。

三轮已保存 PCM 重放的原质量结果仍为 FAIL。G301 新候选第 45 组在前一 Host 退出时已超过条件目标 595 µs，第 81 组到当前 Host 的 FIFO 领取才越过目标。G301 第 20 组的派发期限落在 `control-rest`，实际丢弃决定落在后续 `source-flush`。第 24 组的派发期限落在 `source-flush`。首四个失败记录中只有两个准入样本，其余 33 个准入失败仍无逐条判定。旧 G305／T301 的三条 G 端样本记录了当前 Host 在目标之后才开始，旧 T301 第 618 组也有此现象。这些记录支持分别检查 Host 回调释放、入场等待和接收链本身的耗时。前一次 Host 退出提供了本地时间边界，整段队列等待的原因仍需逐段核实。1929 项工具测试及 16 项文件完整性校验通过，复算结果位于 `artifacts/ws63-audio/rx-expiry-replay-20261206/`。

#### 交换两块板的 G/T 角色

复用 `be0433a95` 的同一对签名镜像，交换为 G305／T301。写前按上一轮装机回执逐字节核对当前应用、静止资源和可独立恢复文件。写后完整比对 `[0x230000,0x3e1000)` 两个应用区，再执行预定的一轮无线采集。观察窗口 40.063 秒，G305 两段实际源首末跨度为 2.989850／2.989895 秒，T301 为 3.010391／3.010460 秒。两端均完成两次 START／STOP、同一底层通道再次 START 和最终 RELEASE。原无线配置、绝对源周期、条件 r1、本地 2 ms 门槛、缓存和 credit 保持基准；零重试。

| G305／T301 同角色比较 | 原 LLCP 后取帧 | 增加 LLCP 后源领取 |
|---|---:|---:|
| G305→T301 正式回调并消费／产生 | 524／600 | 561／600 |
| T301→G305 正式回调并消费／产生 | 459／605 | 518／604 |
| TX 过期总数 | 193 | 72 |
| TX SELECT／PUBLISH 过期 | 132／61 | 31／41 |
| RX 准入／派发迟到 | 12／1 | 11／30 |
| 数字 sink 补零 | 211 | 117 |

G305／T301 新入口分别检查 740／734 次，实际走原 priority poll 5／6 次。两种物理角色各自只做一轮，均观察到 TX 过期减少、正式消费增加，总差额没有归因到 11 次入口调用。1132 个 TX 安全退休保持 UNCONFIRMED，公开池归零、两侧 credit 回到 2。双向首包、首事件 live map 和 16 个留存正式回调 CRC 通过，无内容、重复或 ISR 回调错误。两个方向各有 3／6 个原生 TX 到对端 RX 入队的 UNKNOWN。T301→G305 有 43 个入队至正式回调缺口，10 次准入、30 次派发迟到，剩余 3 次未闭合。G305→T301 的单个入队后缺口与一次准入迟到对账。两种物理角色的原质量结果仍为 FAIL。

G305 有界前缀中，第 76 组在目标前 2015 µs 已入队，前一 Host 退出时已超过目标 46 µs。T301 第 171 组及时取出，到投影结束首次越过目标 265 µs。G305 三个保存的派发失败组 21／85／95 已在目标前 528～790 µs 完成重组，但派发截止落在 `public-core` 或 `source-flush`。按同一任务和接收组关联的标记，三个周期处理入口分别早于目标 229／13／91 µs，进入常规 public-core 前仍余 179／1742／1827 µs 的原派发预算。G301 上轮两个同类样本在同一边界仍余 358／688 µs。该边界已在两种物理角色上观察到，值得用现有 held RX 守卫做有界对照。样本本身未验证该守卫和回调能在剩余预算内完成，G305 其余 27 个派发失败没有逐帧时序记录。

原始输入在 `artifacts/ws63-audio/control-source-after-llcp-g305-20261206/`。冻结计划、整区读回、`tx-rx-expiry.json`、两角色四轮对比及 `held-tail-opportunity.json` 在 `artifacts/ws63-audio/source-after-llcp-role-swap-20261206/`。使用上一节的回放参数并启用 `--rx-expiry` 生成 `tx-rx-expiry.json`，再分别运行该目录的 `review.py <输出路径>` 与 `review-held-turn.py <输出路径>`。复算只读原试验文件。此次复用既有签名，无新 SDK 构建或 E310 采集，跨端校准和长期验收仍缺。

退场静止资源、CPU 恢复、应用整区及运行 SRAM／TCM、策略和分派读回均通过。G305 应用整区 SHA-256 为 `b77d44d1ba0d8cabcaac59dd86adcf22387c6391299340415c90a9b4f78bfe5f`，T301 为 `d0f1a4b571eb9891025b3b40c5e2f13c8009b1d92e32d7e5a556f838ff27e927`。实测 Host 栈峰值 3656／3960 B，无越界记录。当前保留 G305／T301 候选及写前恢复包。原观察器重放和两份对比复算均逐字节一致。证据索引 251／251 项匹配，SHA-256 `fc30e141c42a1e01aa2232f01b5acd02ec99cab5b0982d959375c205cc4b94b1`。

### 普通通道返回后优先交付已持有的帧

在 `--pcm-source-after-llcp` 的原配置上增加 `--pcm-channel-tail-rx` 作为同角色对照。仅在正常通道工作成功、当前父连接还活跃且无 STOP 请求时进入检查。endpoint 复核所属 Host 任务、父代次及当前流状态，查询同一重组器的最早交付目标，再读本地时钟。目标已到时调用已有 `audio_service_session_body_held_rx()`。原函数重新验证父连接、STOP、原生通道、安全和无线状态，使用原定 `r1` 和本地 2 ms 截止，将有效帧交给既有任务回调。空槽、未来目标或未活跃状态返回常规流程。这个入口不读取新的原生描述符、不进行 TX 提交、不改变绝对源和播放时间轴。

`CHANNEL_TAIL_RX` 只在正常退场后报告该父连接的检查和尝试数。尝试计数包括被原守卫挡住、过期或不完整的工作。是否实际交付仍由正式回调、内容校验与数字消费分别证明。

1753 项 Clang ASan／UBSan 主机用例和 1930 项工具测试通过。endpoint 用例注入目标前 13 µs 和目标后 258 µs 的边界，校验同一目标只消费一次、STOP／旧父代次／ISR 被拒，来源和定时器保持原状态。该用例的时钟和底层 held pass 采用夹具。已有原生 FIFO／重组／正式回调组合用例验证复用的 held pass，包括任务 STOP 和不借取后续原生缓存。主机完整重现使用 `python3 tools/ws63_audio/test_host.py <新目录名> --sanitize`。

两张 SDK 候选从 `build-source-after-llcp-node{1,2}-20261206/driver-command.json` 复用既有参数，修改输出目录名并追加该开关。两张 ELF 的 `channel-tail-rx-link-audit.json` 四项检查均通过。SDK 静态结果、签名和原始构建日志分别保存在 `artifacts/ws63-audio/build-channel-tail-rx-node{1,2}-20261206/`。节点 1 签名 SHA-256 为 `d11516ef6ddf82df368b80a1bf96c3400dc680f86a59f7963ba59f198931e10d`，节点 2 为 `7d3e759dd35316ab58013adbd40296aad80d9412132b976e36d04d08bc1059cb`。候选保持 320 B／10 ms、60 ms 缓存、原收发时隙和 2 个原生 credit。

#### G305／T301 固定一轮

实板源码 `df9c8f62e`。两块板写前先证明资源静止，分别整区读回现装应用并制备恢复文件。烧录仅覆盖应用范围 `[0x230000,0x3e1000)`，写后各自全读一致，再启动一次无线观察。40.051 秒是观察窗口。G305 两段实际源首末跨度为 2.989908／2.989898 秒，T301 为 3.010268／3.029943 秒。两次 START／STOP、第二次 START 复用原通道、最终 RELEASE、首事件 live map 和双向首包均有实板记录。没有启动第二轮或交换本候选角色。

| G305／T301 同角色比较 | 原候选 | 新增通道末尾 RX 检查 |
|---|---:|---:|
| G305→T301 正式回调并消费／产生 | 561／600 | 561／600 |
| T301→G305 正式回调并消费／产生 | 518／604 | 392／599 |
| 接收准入迟到 | 11 | 72 |
| 接收已准入后的派发迟到 | 30 | 0 |
| TX 本地过期 | 72 | 154 |
| 数字 sink 补零 | 117 | 239 |

新入口在 G305／T301 检查 858／750 次，进入原接收守卫 132／86 次。正式回调记录无内容、重复或 ISR 错误，两端保留的 16 个业务 CRC 样本均通过独立核验。整轮 1199 帧提交，953 帧正式回调并消费。1045 次原生 TX 安全退休仍为 UNCONFIRMED。原生 TX 至对端入队的 UNKNOWN 分别为 7／6。入队至正式交付的缺口为 18／61，其中分别观察到 13／59 次准入迟到；T301 另有 5 次 `push_other`。原质量判据仍为 FAIL，候选保持默认关闭。

T301 本地 TX 过期从 37 增至 140，第二段 94 次中有 56 次完整 SDU 领取结束时已迟。复核原记录后更正此前对三张有限样本的描述。票 301／303／305 的选窗完成分别早于截止 1343／239／348 µs，进入原生发布分别晚于截止 853／899／707 µs，均未进入 EM 复制。三票同票 IRQ47 区间均覆盖截止。票 309 则在完整 SDU 领取结束时已晚 770 µs。三张发布拒绝与 56 次领取已迟是不同的阶段证据。

复用签名镜像的 IRQ 入口审计和同轮退场后读出的 100 B 原生分发表。票 301 与 305 在 IRQ47 进入时的 EM 队头均为已就绪类型 5，分发表对应 `evt_prog_start_isr`，环指针各模前进 1。票 303 在入口无就绪队头，仍看到同一外层 IRQ 的环指针前进。三票最长外层区间为 527／549／574 µs，IRQ 内所记录的原厂取钟括号仅为 3／3／4 µs。队头只给出入口快照，分发表读回和取钟记录也无法证明外层 IRQ 唯一执行了哪个回调，或把整个区间算作某个回调耗时。复现见 `artifacts/ws63-audio/channel-tail-cutoffs-20261206/T301-irq-queue.json`，以 `irq_queue_evidence.py <node2构建> --uart <同轮T301 UART> --dispatch-file <同轮运行读回dispatch.bin>` 执行。

8 个 RX 准入失败样本的本机原生发布均早于条件目标约 1.87～2.43 ms，首次逾期分别可见于上一 Host 退出、当前 Host 入场、FIFO 领取或时间投影。有限样本支持继续区分本机调度、IRQ 和 TX／RX 期限竞争，尚不能逐帧把这些变化归到新增检查。两轮的所有原生、准入和派发分类分开保存。

候选 UART 和原结果位于 `artifacts/ws63-audio/control-channel-tail-rx-g305-20261206/`。冻结计划、镜像和恢复包校验、同角色数值与独立截止复算位于 `artifacts/ws63-audio/channel-tail-rx-hardware-20261206/`。复用前述 `source_distribution_evidence.py` 的全部截止开关，输出 `tx-rx-expiry.json` 后运行 `PYTHONPATH=tools/ws63_audio python3 <该目录>/review.py <新输出路径>`。旧观察重新计算逐字节一致，原 FAIL 保留。此次无 IQ 或跨端时钟校准，角色交换和 M0～M5 验收仍需后续证据。

退场后的静止资源、CPU 运行状态、全应用区、运行 SRAM／TCM、分派和策略均通过独立读回。公开池归零，两端 credit 恢复为 2。8 KiB Host 栈实测峰值为 3656／3960 B，无越界记录。两板保留本轮候选，G305 整区 SHA-256 为 `baf5d63033307fb626f097760cfc48efba3ba23e0d8e502981205df4747198c1`，T301 为 `9c7499bb65f87578e8128a815d2dc645153e40cf1b40d87385ffdc3e01b1bbc6`。恢复包保留上一轮签名应用。两份 SDK 清单覆盖的 1264／1263 项及本轮实板索引的 250 项均匹配。实板索引 SHA-256 为 `b22b37bb0dfa2fb2ac0c414856ab3daf979220c86aac4f70d2650bc0e8a1660d`。

### 30 秒加密 BODY 源窗口

从原 `--pcm-source-after-llcp` 配置派生，将 `--pcm-duration-ms 3000` 改为 `--pcm-duration-ms 30000`。新声明的时长修订 4 只允许保留 ISO、原生安全路径、正常 STOP 及同一通道再次 START 的 320 B／10 ms 双向加密 BODY 管线。沿用原收发时隙、60 ms 缓存、r1、2 ms 工程门槛和 credit。通道末尾增加 RX 检查的候选保持关闭。固件使用原来的源计时及结束请求，采集仍只在退场后输出有界报告。

两端修订与时长必须匹配。采集至少覆盖两段源窗口加 15 秒建链与清理余量。离线验收匹配完整的启动时长字段，独立检查每段源的实际首末完成间隔至少 29.98 秒，并保留原序号、内容、正式回调、实际消费、补零和资源判据。有效时段与有效交付率分别判定。旧的 1 秒和 3 秒候选及原结果可按旧配置复算。

冻结一轮同角色 G305／T301、每端两段名义 30 秒、90 秒观察、零无线重试。先核对应用与静止资源，实板统计以固件报告的实际源时段为准。现场若出现一段超过 300 次 TX 本地过期，即超过前 300 个绝对周期所能提供的帧数，可据此给出启动 3 秒之外过期的保守下界。RF、时钟校准和小时级验收另有证据门槛。

1931 项工具测试通过，3 秒原始观察回放逐字节一致。两张 SDK 签名构建通过，ELF 的 `audio_pcm_endpoint_duration_ms` 均返回两段合计的 60000 ms。节点 1 签名 SHA-256 为 `9bf9650bc876064844f3e637b23c74ee8d5e2d2cdf59312a69aefe55b3d68fd4`，节点 2 为 `c842ea4a04c78f38f65dc43a06bde1781415da756c93002d608d8ad462ae0b91`。构建输入、实际命令和链接检查在 `artifacts/ws63-audio/build-sustained-body-node{1,2}-20261206/`。

#### 实板 NMI 与后续故障清退

实板使用 `86da5d409` 的同一配置，固定一轮 G305／T301，执行两次计划内 nRESET。写后两端各完整回读 1,773,568 B 均匹配，G305 整区 SHA-256 为 `6b61252e21242e2f3a51c24210bc91ab2f2028a0eb2d42e7b6fd47db4b3259a6`，T301 为 `2b387dbdbb009c0339b05bc53991ad5825ddd85f057e8bb20c269b69cda28728`。两端同一 OPEN wire 均到 READY。G305 后续发生 NMI 和自行重启，采集器按故障退出。实际主机观察 59.206 秒，无额外主机复位或无线重试。G305 的原媒体计数未获确认。原整体判据为 FAIL。

T301 在同一轮接收到父链失效并进入故障。初次退场检查仍见 `channel.closing=1`。后续经原有清退路径，回读确认 `closing=0`、通道解绑、native 已退休、TXPD／缓冲／RX 队列和公开队列归零，两端 CPU 均恢复运行。T301 用旧会话快照核对 parent 1、session 1 和末代媒体 2。当前端点已停在 session 2，未观察到重新开始媒体。

| T301 同一旧会话记录 | 第 1 段 | 第 2 段 |
| --- | ---: | ---: |
| 本板 PCM 实际生成完成跨度 | 30.030372 秒 | 22.450334 秒 |
| 本板生成并由公开入口接受 | 3,004 | 2,246 |
| 对端有效 PCM 正式回调 | 2,794 | 2,090 |
| 数字 sink 实际消费 | 2,794 | 2,090 |
| 补零 | 206 | 147 |
| 段末 | 完成 STOP | 故障中断 |

T301 的八条冻结正式回调 CRC 指纹按各自代次独立复算一致。冻结端点记载内容错误、重复及 ISR 应用回调均为 0。T301 公开接受的 5,250 帧分为 4,788 次 UNCONFIRMED 安全退休、460 次本地过期和 2 次取消，最终 credit 为 2。没有两代分别的 460 次过期分布，无法以总数证明启动三秒之后仍有本地过期。G305 缺少故障前的完整源与交付计数，这轮无法计算双向交付率或校准时延。

G305 异常记录 `mcause=0x8000000c`、`mepc=0xa0e0a0`、`ra=0x2746a0`。匹配 ELF 将 MEPC 定位在 `TrapVector` 保存寄存器的指令，RA 落在 `audio_service_properties_poll`。这不足以定位首次失去进度的位置。G305 的 Host 栈水位为 3656／8192 B。异常前任务表的最后一秒／十秒 `schedule_loop` 占用 98.0%／94.9%，Idle 均显示 0.0%。当前 SDK 启动配置为 15 秒 WDT 中断，普通喂养在 Idle hook。芯片异常处理将 NMI 固定映射到 WDT 枚举，因此 UART 的 `0x2008` 仅证明这一标签。仍缺原始 NMI 源寄存器及上次喂养时刻。下一隔离候选应在保留看门狗的前提下补齐这两个边界，区分 Idle 饥饿、其他 NMI 源及高频 Host 唤醒。

原读者对两端分别保留多启动代次以及缺少同一首次收发见证的失败。离线分布工具现在会输出各自的原始错误及未知时长，退出 1。短测的 8 条关联仍逐字节复算一致。44 项针对性工具测试及含固定 SDR 依赖的 1932 项全量工具测试通过。早期探针地址预检因引用活动指针失败，改为 ELF 静态符号后完成回读。首次全量测试缺少 SDR 模型路径，原失败日志随复测同时保存。

原始 UART、冻结快照、候选和恢复包、索引在 `artifacts/ws63-audio/{control-sustained-body-g305-20261206,sustained-body-hardware-20261206}/`。从仓库根目录运行 `python3 artifacts/ws63-audio/sustained-body-hardware-20261206/review-nmi.py` 可复算八个 CRC、两段源时长和 TX 对账。结果 `failure-review.json` 的 SHA-256 为 `191e7b2ee842e96001e5b7e16011b279c845a4fbfdb379e0989ada1498034a95`。索引 `evidence-index.json` 的 264 项均匹配。两端保留此候选及上一版应用恢复包。本轮无换角、IQ、校准和正式长测。

#### NMI 源寄存器与 Idle 进度观测

`--pcm-system-nmi` 仅用于 30 秒安全周期 BODY 正常 STOP 对照。WS63 LiteOS 的 `LOS_NMIHandler` 第一处调用放在任务和栈输出之前，冻结 APPS NMI 控制器 raw／masked／enable 三个 16 位值和 32 位 RTC 低字。Fatal handler 用既有异常 UART 输出两行，并标记来自板级入口还是自身补测。采样点不清除寄存器，不调用锁、调度、共享 TCXO latch 或应用回调。异常无法到达或无法打印时，结果仍无原始源证据。

普通 Idle 保留原本一次 watchdog kick，只有原调用返回成功才记录本地 RTC 和记数。Host 保留原由 `execute()` 调用的边界，在控制回调进入和正常返回处取同一时钟。硬件 RTC 与系统休眠、标定及回绕有关，快照以模 2³² 的 tick 差呈现；单次计数和时刻可能处于相邻采样。UART 原因需要 raw、masked、enable 同时支持唯一已知来源，旧的 `0x2008` 继续作为 SDK 报告标签。有源状态也不能单独区分某个任务阻塞、唤醒频率过高或 Idle 调度不及时。

调用验证以签名候选 ELF 的有界函数为输入，检查板级 NMI 取样早于任务打印、Idle 取样位于原喂狗返回成功分支、Host 取样包住真实回调、异常输出早于原 `exception` 行。flashboot 和默认应用入口不启用此诊断。断点、喂狗模式、超时、优先级、媒体参数和资源策略沿用原配置。带诊断持久负载的结果单独归档。

1936 项工具测试通过。实际诊断 C 源在寄存器夹具中验证首份快照固定、后续寄存器变化不覆盖、fatal 备用入口和 RTC tick 对账，ASan／UBSan 通过。用新读者重放上一轮 G305 原始 UART 得到 `raw_evidence_missing`。首次诊断 SDK 构建暴露 flashboot 继承环境开关的问题，随后将 SDK 组件门槛限制在 `ws63-liteos-app`。所有中间候选保持未部署。

诊断构建重用上一轮两个节点的 `driver-command.json`，仅更改输出名并追加 `--pcm-system-nmi`。构建输入、链接审计、失败日志、模拟验证和写前全区回读保存在 `artifacts/ws63-audio/nmi-source-observation-20261206/` 与 `artifacts/ws63-audio/build-system-nmi-frozen-node{1,2}-20261206/`。实板固定一轮 G305／T301，每端两段名义 30 秒，观察窗 90 秒，无自动无线重试。原质量判据继续有效。

两张最终候选的 1273 项构建清单分别通过。两端各 295 项媒体／生命周期清单值和引导下载器逐字节沿用。节点 1 签名 SHA-256 为 `65d20c50ad54ced81dbe788de5b108ecf06c700615378bf093df4aad594afd6f`，节点 2 为 `88cf1ad2202bc0e68e99381bf8787cb03922d97cffa9942a562ba8e9317b4649`。写前整区与上一轮现场签名均匹配，原故障会话的晚到清退已确认，仍保留两份完整应用恢复包。

#### 30 秒候选实板首段中断与复位历史

`9eb340b1a` 候选固定一轮 G305／T301。两端各 1,773,568 B 应用区写后逐字节匹配，计划各一次 nRESET。观测 90.048467 秒。G305 仅运行第一段，源完成首末跨度 15.369921 秒，生成并提交 1,538 帧，正式回调并消费 1,313 帧，补零 217 次。四条留存回调 CRC 独立复算匹配，板端内容、重复及 ISR 应用回调错误均为零。T301 在这轮唯一计划复位后又出现一组完整启动标记，未取得可用于该端源时长和交付分母的正式结果。两端 UART 均未留下本次诊断的原始 NMI 记录。

G305 在 IOB 事件 1553、本地粗时钟 151860 的 map 选择阶段报 `AUDIO_E_STATE`（−3）。上一事件的实际安装为 revision 15，预留跨度 1250 µs。保留的 revision 16 记录 `effective=151840, pre=16, applied=16, acked=15, approved=0, settled=1`。其中 `applied` 计原厂生效回调入口。原厂在 G 未获 ACK 时可用旧新图并集，入口计数不能证明子事件已安装新图或两端一致。

将实际新旧图、revision 和 instant 输入真实 `audio_map_select()`，按 G 粗时钟关系和原 −1 tick 取事件起点 151859，沿用最近实际跨度。该区间起点比生效点晚 2375 µs，模型复现 −3。只有在模型输入显式补上同 revision 的批准后才选中 16。此测试证实未批准地图足以触发当前屏障。运行时也可能在更早的父链或时间检查返回相同错误，且尚无证据说明 ACK 未及时到达、处理或记录的哪个环节发生在先。现有地图保护保留。

G305 的正式故障清退对账通过，TXPD、buffer、RX 队列和公开资源归零，credit 回到 2。两端最终资源静止，运行应用全区读回复核匹配。无第二段成功、角色交换、IQ 或跨端校准。原质量及重启生命周期判据继续 FAIL。

退场后两板只读 `0x400000a0` 分别得到 T301 `0x19`、G305 `0x18`。按 `reboot_port_get_rst_reason()`，bit 0 是系统看门狗复位历史。同步数据缓存后复读一致，两端短暂停核窗口均约 24 ms，均恢复运行，未清历史位。两种 SRAM 读法都未得到合法保留区魔数，其余保留字段无效。缺本轮开始前的硬件历史位基线，仍无法将 T301 的 bit 0 归属到这次额外重启，或与 G305 地图故障建立因果或跨端时序。

正常 STOP 观察器在 G305 缺少所有权记录的情况下返回部分结构。`a9f9be05` 修正后的 `--preclaim` 回放保存原 FAIL、报告缺失的前置证据，独立生成 JSON 并退出 1。它没有匹配到完整 STOP 的时序样本，故障流读者保存的 15.369921 秒仍可独立使用。45 项定向工具测试及使用冻结 RF 模型的 1937 项全量工具测试通过。第一次全量调用未包含模型，导入失败的日志单独保留。

原始轮次在 `artifacts/ws63-audio/control-system-nmi-g305-20261206/`。复现如下。原固件、两次 SRAM 读回、`map-failure-input.json`、实际 C 重放与独立回调证据均纳入索引。313／313 项哈希匹配，索引 SHA-256 为 `ba6424ce88e77c8a7bd87a8c96dab6981f96cff489967e4bdea13bdf597b7a44`。

```sh
d=artifacts/ws63-audio/nmi-source-observation-20261206
r=artifacts/ws63-audio/control-system-nmi-g305-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-campaign.py"
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/source_distribution_evidence.py "$r" \
  --output /tmp/ws63-nmi-fault-new.json --rx-expiry --tx-expiry --budget-partition \
  --preclaim --body-preparation --replay-current
python3 tools/ws63_audio/verify_evidence.py index "$d/hardware-evidence-index.json"
```

#### 合并 Host 执行期间的原生 RX 唤醒

上一轮 G305 终态累计 3,769 posted、11,166 coalesced、3,073 rearm，RX 通知 1,320 次。它们是整个观测阶段的累计值，旧记录无法分离其中多少发生于活动期或真正唤醒过桥接任务。现行这条 RX 路径确实会在 Host 执行期间设置 RX reason 并调用 EventWrite。此时桥接任务无法取得现有唯一工作槽。试验前的另一轮诊断已读到 G305 的高 Host 占用，本节点只处理能从源码和夹具重现的冗余写入。

沿用默认关闭的 `--pcm-rx-wake-drain`。在实际 Host 回调期间，IRQ 发布 RX reason。没有到期源准备时，立即的 EventWrite 由回调结束的同一所有者负责。FIFO 已空且没有借用记录，原清空确认仍会先消费该 reason。若有剩余，原 Host 退出在同一 IRQ 排除区重新通知桥接任务。到期源准备、Host 尚未进入或已经退出时的 RX 通知及其它通知仍即时下交。原超时轮询、STOP、回收及错误处理保留。

新增 4 B 回调活动标志和 4 B 有界计数，无任务或池变化。`WORK_RX_DRAIN version=2` 的 `deferred` 记录少做的立即写入次数，属于现有 RX_WAKE 总数。它不能换算成减少的 Host 调用、CPU 时间或帧交付。保持旧 v1 读法，同时拒绝两端版本混用、缺计数或越界计数。地图、无线参数、credit、周期及源生成均沿用上一轮。

实际 C 组合验证使用原生 RX IRQ、FIFO、借用回调、工作槽和通知代码。模拟 RTOS 与硬件边界。覆盖本轮当场排空不写事件、未排空退出后再通知、FIFO 借用期间新 RX、清空后 IRQ 到达、另一绑定有数据、源准备仍能唤醒、保留其他理由及取消。旧两端 v1 观测独立重放通过。两张 30 秒候选复用原指令参数，原始构建命令和结果放在 `artifacts/ws63-audio/rx-host-wake-20261206/`。

ASan／UBSan 主机组合 1753 项、工具 1938 项通过。临时盘首次全量编译受配额中断，将全量构建改到工作区后通过。两份 SDK 签名和既有 RX wake／NMI 链接审计通过，构建索引分别为 1289／1289 和 1273／1273。各端选定的 276 个媒体／生命周期字段只有 RX wake 版本由 1 升至 2，引导下载器逐字节保持。两张签名分别为 `45207d17d01645b1e64f1043ceff84d819fb895bdc50ecea25fc2debceecca52` 和 `760278142c6ee84e5f2283fb2c1fc22eabd2f98232f5e34c1cafadd01b48f5a3`。

实板冻结同物理映射 G305／T301、加密 320 B／10 ms、每端两段名义 30 秒、90 秒观察及零重试。写前确认原应用与静止资源。采集前后只读同一系统复位历史寄存器，原 NMI 源取证继续有效。以正式回调、实际消费、地图身份和清退对账沿用原判据。实验进展及待覆盖场景独立记录。

#### RX 唤醒对照实板结果与 T301 看门狗历史

`42d429662` 固定一轮 G305／T301。只写两端应用区 `[0x230000,0x3e1000)`，各 1,773,568 B 写前和写后均逐字节匹配，原应用恢复包已封存。采集以各一次计划 nRESET 开始，观察 90.059277 秒，无重试或 IQ。两端通过正常 OPEN 到达 READY，原判据仍 FAIL。

| 项目 | G305 | T301 |
| --- | ---: | ---: |
| 可确认源跨度 | 29.989972 秒，第一段 | 未取得同一启动代次的正式结果 |
| 公开提交／正式回调／消费／补零 | 3000／2492／2492／500 | 未取得 |
| RX 通知／延后立即写入 | 2649／2204 | 未取得 |
| 额外启动标记 | 0 | 1 |
| 系统复位历史 | `0x1a → 0x18` | `0x1a → 0x19` |

G305 第一段源的 3,000 帧全部生成，实际 STOP 请求被接受。同步监督在事件 3135 报阶段 3、超时 −8，STOP 未完成，第二段未开始。事件 3134 的 readback 仍是已确认的地图 revision 29；revision 30 尚未生效。当前故障入口是 `audio_sync_watch_event()`，与上一轮阶段 1 的地图拒绝分别保留。根据本机监督逻辑，−8 表示进入连续失步判定后超过 1 秒仍未恢复，或此前已锁存这个超时。末轮四条正式回调 CRC 独立复算通过，G305 报告内容、重复交付及 ISR 应用回调错误均为零。本地原生 TX 下交 2914 条，全部已安全退休，credit 回到 2，空口结果保持未确认。

T301 同轮多出一次启动。采集复位前 bit 0 均为 0，之后只在 T301 置 1，SDK 将它定义为系统看门狗复位历史。读过程未清除此位。这个增量将 T301 的看门狗复位证据限定到本轮，仍缺原始 NMI 与最后一次喂狗时刻。两板没有校准跨端时钟，无法从日志确立 T301 复位、G305 最后收包和监督超时的精确相对时序。RX 写入合并在 G305 已实际执行，但本轮依然出现 T301 重启与原质量失败，不能从两个不同长度的单轮对照推断调度改善量。

原始采集见 `artifacts/ws63-audio/control-rx-host-wake-g305-20261206/`；`artifacts/ws63-audio/rx-host-wake-20261206/` 保留冻结计划、写前／写后读回、复位历史原始 OpenOCD 回执和独立观察。结果需区分媒体层的正式 STOP／RELEASE 和故障后的安全回收。本轮仍未覆盖角色交换、校准时延、安全恢复、普通 SLE 或长测。

收尾两板资源静止，运行应用再次整区读回匹配，CPU 保持运行且保留本轮固件。原始失败通过冻结读者独立重放一致，缺 STOP 的联表正常报告 FAIL。298／298 项证据哈希匹配，索引 SHA-256 为 `3b374d998202c1636276765f1fc1063f9da63d74299aeea0cedf56a491249f17`。以下命令只读取留存证据。

```sh
d=artifacts/ws63-audio/rx-host-wake-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-campaign.py" | cmp - "$d/final-campaign-review.json"
PYTHONPATH=tools/ws63_audio python3 "$d/review-sync-reset.py" | cmp - "$d/sync-watch-and-reset-history.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 首次看门狗中断前后的运行进度

以 `04b7c5eb0` 接续，复用 `42d429662` 固件，G305／T301、加密 320 B／10 ms、两段名义 30 秒及 60 ms 缓存。两端各核对 256 B 应用切片，与此前独立整区读回一致。本轮各一次正常 nRESET，无重新烧录、零重试、无 IQ。原 PCM 观察为 90.191103 秒。各复位进程退出以后才启动两路 AP1 采样，地址取自两份原 ELF。另保留了早期 AP1 无法直接读取 APPS NMI 寄存器的尝试。

空闲对照各八次均见 Idle 和 Host 计数递增。正式轮次 G305 保留 360 次，T301 保留 359 次及一次读失败。读取字段包括 WDT 原始和屏蔽后状态、控制、重启历史，以及现有诊断的 Idle 成功喂狗、Host 进出和阶段信息。采样未读取清中断寄存器，也未请求锁存硬件倒计时。每条读取由同板 RTC 前后包围，最长约 15.8 ms，采样相邻间隔约 0.26 秒。各字段非原子。AP1 会占用调试接口，可能影响功耗或总线。

| T301 阶段 | 同板证据 |
| --- | --- |
| 中断置位前 | 样本 176～231 的成功喂狗记录保持同一 RTC 与计数。Host 退出计数从 9026 进至 11929，增加 2903 次。样本 231 的喂狗记录年龄 14.342 秒，WDT 原始、屏蔽后状态仍均为 0。 |
| 首次看到中断 | 样本 232 两个状态均为 1，最后喂狗年龄 14.598 秒。Host 进入／退出计数为 11973／11971，最后阶段标记为 5（ROOT_RX）。 |
| 中断持续与复位 | 样本 232～288 共 57 次均为两个状态置位，喂狗及 Host 进出、阶段记录全程相同。RTC 持续增加，最后一次置位样本距最后喂狗 28.963 秒。样本 289 传输读失败。样本 290 RTC 回退，进度字清零，系统复位历史由 `0x18` 变为 `0x19`，UART 多出一次启动。 |

T301 采到的 WDT 控制始终为 `0xbd`，按本机 v151 寄存器定义为使能计数、使能复位和二次中断复位模式，装载寄存器为 `0x23c346ff`。本轮证实了看门狗置位和复位过程，并看到 Host 在最后一次记录到的成功喂狗之后仍继续运行。阶段 5 是最后记录的检查点，同一个标记可覆盖多个 RX 入口。尚无证据定位某条 RX 指令，也未区分 Idle 未调度与喂狗调用未成功。NMI 快照和 UART 均未见记录。下一判别应在首次置位前记录调度所有者及 Idle 进入／喂狗结果，并保持看门狗策略。G305 无 WDT 原始置位、复位历史变化或额外启动，最大喂狗记录年龄约 9.045 秒。

G305 正式链路第一段实测 29.989963 秒，提交 3000、正式回调并消费 2538、补零 458。第一次正常 STOP 带关联完成，五个尾帧实际消费，随后再次 START。第二段实际源跨度 28.249975 秒，提交 2826、正式回调并消费 2263、补零 553。两代保留的八条回调 CRC 均独立复算通过。第二段阶段 1 在事件 5855 返回状态错误 −3（相邻已安装事件 5854），原判据仍 FAIL。该故障与 T301 看门狗单独记录，两端时钟未校准。T301 没有可验证的单启动代次终态指标。两端故障后快照均静止并恢复 CPU；G305 原生账本 5538 下交均已收回，5537 次已装载均已退休，credit 回到 2。正式 RELEASE 和正常生命周期总门槛仍未通过。

1942 项主机工具测试通过。首次测试因 `/tmp` 配额报错，换工作区临时输出后通过。本轮未修改固件或重建 SDK。原始 UART 与原判据在 `artifacts/ws63-audio/control-watchdog-progress-g305-20261206/`。另存冻结命令、AP1 原始日志、读回、静止快照及 67 项证据索引。独立回放结果 SHA-256 为 `a9c0822a9431b210c9bb29e8e99595c99cd8b5cce2a5587a718f638ae6c03a07`。

```sh
d=artifacts/ws63-audio/watchdog-live-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-round.py" | cmp - "$d/round-review.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 看门狗前的 LiteOS 任务记账

以 `b59bddba3` 接续。复用两张已写入的 `42d429662` 镜像、G305／T301 配对及相同 PCM 配置，90.027574 秒窗口一轮、两端各一次计划 nRESET、零重试。启动前复核与整区备份匹配的应用切片。新增的只读 CPUP 解析按两个已审计 ELF 核对 28 个 64 B 条目、11 条历史记录、16 B 单核状态及 Idle ID 读取入口。实际读取每四次普通采样的三个任务行。避开当前写入槽，保留两条更早的完整历史。另保留环索引改变导致的缺口和无效样本。最终传输最长 624 RTC tick，约 19.0 ms。空闲对照确认从 4 B 对齐的堆读取并获得合理结果，未部署任何新的固件。

两端 UART 分别确认 `audio_task`／`schedule_loop` 任务 ID 为 11／12，本机 Idle ID 为 2。实板 172 条可用 CPUP 点，其中符合“最后一次喂狗记录年龄至少 3 秒、看门狗原始状态尚未置位”的独立历史区间，G305 有 7 条，T301 有 12 条。两板这组区间的 Idle 记账均为零。T301 桥接任务约占 46%～99%，Host 约占 1%～54%，最后两个完整区间桥接任务占 99% 和 98%。G305 同一分组中一次较早区间桥接任务占 89%，其余六条 Host 均约占 100%。这些数值来自 LiteOS tick timer 的任务记账，已核实的 SDK 构建未启用独立 IRQ 扣账。短时调度无法用零记账排除，采样也不能把 IRQ 或整个暂存区间归因给某个函数。可读样本的 Idle 替代喂狗回调指针均为零。

T301 最后一次成功喂狗记录以后，Host 退出计数继续增加 2965 次。样本 84～138 的 55 次读回均看到看门狗原始和屏蔽后状态置位，进度冻结。最后 Host 阶段为 13（FLUSH），前轮最后阶段为 5。样本 139 读失败，140 RTC 回退且复位历史再次从 `0x18` 到 `0x19`，UART 多出一轮启动。结合两个不同的最后阶段及持续负载，下一处可优化的边界是已持有 Host 工作槽期间不能取得工作槽的桥接唤醒。后续仍需保留有效源准备和定时通知，并通过相同配置下的旧新对照观察 Idle 进展、交付与清退。

G305 第一段源实际 19.360020 秒，1937 提交、1786 正式回调并消费、144 补零，四条冻结回调 CRC 独立匹配。事件 1950 的阶段 1 报 −3。未达到正常 STOP 或第二段。T301 终态缺同一启动代次数据。原质量 FAIL 保留。两端退场快照静止并恢复 CPU，G305 已下交 1897 条原生 TX 均收回，credit 为 2。本轮无 IQ、角色交换或新 SDK 构建。

1945 项主机工具测试通过。原始 UART 与原判据在 `artifacts/ws63-audio/control-cpup-progress-g305-20261206/`。冻结工具、只读对照、ELF 指令片段、异常缺口及独立回放见 `artifacts/ws63-audio/cpup-progress-20261206/`。独立结果 SHA-256 为 `19a65f175260eec02fd4e32dde48a77c3c1a345d8f19fcc44ba7d4b372fb7a6d`，65 项哈希均匹配。

```sh
d=artifacts/ws63-audio/cpup-progress-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-round.py" | cmp - "$d/round-review.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### Host 持有工作槽期间合并普通桥接通知

沿用默认关闭的 `--pcm-rx-wake-drain`。修订 3 将同一排空规则扩到普通退休、提交和控制通知。Host 回调正在运行、桥接任务无法领取工作槽且没有已发布的源准备时，通知只保存各自的 reason。原有回调退出路径在同一 IRQ 排除区内释放工作槽并唤醒有剩余 reason 的桥接任务。截止时刻通知、已发布的源准备、显式控制交接、Host 尚未进入或已退出时的通知维持即时唤醒。原超时兜底、FIFO 空确认、停止及取消路径沿用。

`WORK_RX_DRAIN version=3` 单列延后的非 RX 即时写入计数。新解析器要求两端修订匹配，按 RX 和总通知计数检查子集边界，旧版重放保持。新增 4 B 有界计数，未更改 PCM 参数、r1、缓存、时隙、credit、优先级或看门狗行为。该修订减少了可证明无法立即获得工作槽的唤醒机会。其对实测 Idle、Host 期限及看门狗复位的影响需同配置实板对照。

ASan／UBSan 组合用真实 FIFO、Host 槽和通知代码，覆盖普通通知在回调期间保留且由退出交接，保留截止通知及可执行源准备，尚在排队的 Host 槽继续允许即时通知，以及原借用、取消和资源退场。受当前执行环境限制，LeakSanitizer 单独关闭。1946 项主机工具测试通过。上一版 v2 实板记录由新版读者重放逐字节一致。源码及原验证命令见 `artifacts/ws63-audio/relay-held-notify-20261206/`。

两张 SDK 候选构建、签名及 RX wake／NMI 链接检查通过。候选清单 1293／1277 个构建文件逐项匹配。与已装 v2 比较，各 255 项媒体、Controller 和原生标志只有 RX wake 修订从 2 变为 3。引导下载器逐字节一致，应用终点仍为 `0x3e1000`。节点 1 签名为 `d2c2d575e02937e4b15b6f991b8944f216c8505409cce0c9864f13f8684beddd`，节点 2 为 `aac1d15a369e62937952de97d8aef2f06dd3d5f3c2d2e8dcdee6ee572d2d0e3b`。按实际指令复核了两个 ELF 的 CPUP 读法。固定 G305／T301、一轮 90 秒、各两段名义 30 秒、零重试的候选和恢复包见 `artifacts/ws63-audio/relay-held-notify-hardware-20261206/`。实板结果另记。

#### 修订 3 实板双段 STOP／START 与最终释放

固件源码 `a598c24c8`，固定 G305／T301 一轮，90.197411 秒观测。两板应用区 `[0x230000,0x3e1000)` 的写前、写后各 1,773,568 B 与各自冻结镜像匹配。沿用原缓存、时隙及正式回调判据。OPEN wire 和初始选图一致。首次 STOP 维持通道关联，随后同通道再次 START。末段 STOP 后正常 RELEASE。G305 两段尾帧分别消费 5 和 6 帧，T301 各消费 3 帧，均未取消尾帧。两个方向各有一条 TX／RX 首包身份匹配的本机证据。

| 实板 | 两段源实际跨度（秒） | 公开提交 | 收到对端正式回调并消费 | 补零 |
| --- | --- | ---: | ---: | ---: |
| G305 | 29.989905／29.989801 | 6000 | 5081 | 916 |
| T301 | 30.010043／30.029931 | 5991 | 5632 | 366 |

按对端接受的源帧计算，G→T 正式交付为 5632／6000（93.87%），T→G 为 5081／5991（84.81%）。两端冻结的 16 条任务上下文正式回调样本通过独立 CRC 检查，板端内容错误和重复计数均为零。原判据保留 FAIL。两端各观测到 57 次地图切换，只有前 8 次有成对快照，溢出 49；父连接历史保留 4 条且已截断。周期链路的部分定时和所有权检查仍未闭合。有效交付率低于 99.9%，时延校准、角色交换和长期验收均仍开放。

v3 实际延后普通非 RX 即时写入 8771／5732 次，RX 写入另有 5233／3362 次，按 G305／T301 顺序。两端各 360 条看门狗样本无传输缺口，未见置位、历史位变化或额外启动。两侧各有 86 条有效 CPUP 读点。Idle 成功喂狗标记在 G305 观测尾部出现约 23.3 秒的最大年龄，硬件状态此时仍为零；标记年龄和硬件实际倒计时分开解释。单轮结果证明完成了两个真实媒体段，后续仍需观察复位能否持续消失。原版 CPUP 轮次的 G305 地图异常另用 `audio_map_select()` 核对，未获批准的 revision 20 在推算事件起点 183299 返回 −3，追加批准后选中 20。该对照不替代硬件 ACK 时序。

最终两板原生及公开资源快照静止，CPU 恢复运行；原生下交 5804／5366 条全部退休，credit 各 2，空口结果仍为未确认。退场后两张运行应用再次整区匹配，两板保留 v3。原始 UART 和原判据在 `artifacts/ws63-audio/control-relay-held-notify-g305-20261206/`。部署回执、完整读回、CPUP 日志、比较结果与恢复包在 `artifacts/ws63-audio/relay-held-notify-hardware-20261206/`。129 项证据哈希匹配。独立结果 SHA-256 为 `e61d0bcdb472c9c2682ab886da90e6b6eb7a17bdfd270d769c23bfe361b97080`。

```sh
d=artifacts/ws63-audio/relay-held-notify-hardware-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-candidate.py" | cmp - "$d/round-review.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 减少已留满样本后的 native TX 取钟

对 `control-relay-held-notify-g305-20261206` 用现有 `source_distribution_evidence.py` 重放两代源的封存记录。两向账目按公开源提交、目标窗口下交和对端正式交付核对。`OTHER` 是接收准入记录的分类，未证明实际原因。

| 方向 | 公开提交 | 源端窗口过期 | 源端 BUSY | 原生接受到对端准入尝试的计数差 | 对端准入 OTHER | 对端准入迟拒 | 对端派发迟丢 | 正式交付并消费 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| G305 → T301 | 6000 | 196 | 0 | 55 | 78 | 20 | 19 | 5632 |
| T301 → G305 | 5991 | 619 | 6 | 74 | 0 | 210 | 1 | 5081 |

计数差缺逐包交叉身份，保留未知。T301 第一代 366 次窗口过期含选窗 171 和发布 195 次。第二代 259 次拒绝中有 253 次过期和 6 次 BUSY，过期发生于发布阶段的次数只能约束在 133 至 139。两端保留的八个 TX 拒绝样本均在截止前完成 SDU 领取，之后分别在取钟、选窗、native 入口或锁内越过截止。部分同票 IRQ 间隔覆盖该点，样本无法给出纯 CPU 时间或排除其他抢占。

周期 BODY 保留原有前四条接受和前四条拒绝的诊断样本。`publish_periodic()` 在两个样本数组都满时标记本次可省略 native 观测。双锁路径在现有地址／所有者检查后才读取冻结的标记，保留 input 入口钟、元数据及发布锁和三个真正的时间准入检查。后续完整接受只需四次取钟，相较已采样路径少四次。未采样发布会使旧 native 观测失效，避免同票后续请求误读取前次结果。STOP 仍从全量计数取值，下一代照常重置样本。既有单锁隔离候选继续使用其原观测行为。无新增缓存、credit、重试、IRQ 扩张、时间窗移动或协议字段。

37 项真实 C 组合在 ASan／UBSan 下通过，LeakSanitizer 因当前环境限制单独关闭。覆盖仅在两类样本均满时省略、同票重试读回、四次必要时钟、最终发布过期回滚、下一代继续取样等。1947 项主机工具测试通过。首个 SDK 产出签名后，旧链接检查把位于 owner 调用之后的冷分支误判为时序颠倒。新检查按函数内分支验证两条路径都经过元数据锁和释放，并核验被采样路径的退出钟先于进入 owner。保留首个构建失败及原 ELF。硬件收益须由同条件对照报告。

```sh
d=artifacts/ws63-audio/tx-frontier-sampling-20261206
PYTHONPATH=tools/ws63_audio python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-relay-held-notify-g305-20261206 --output "$d/baseline-replay.json" \
  --rx-expiry --tx-expiry --budget-partition --preclaim --body-preparation --replay-current
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir "$d/host" --output-on-failure \
  -R 'native_tx_attempt|selection_freshness|single_sdu_frontier|bounded_publication'
```

#### 固定一轮实板结果与基线处置

候选源码 `a979cf396`。两张签名分别为 `8b762329bfc911484757cc4b9468c01c13a3e4fafdeeeacd6bb7b8c9c3516511`、`420a2adeb0b9130b3e916efe6a5a5ce86818f989640aef953104832adbda952b`。两份清单的 1275／1277 项哈希匹配，同节点 255 项媒体和原生配置逐项相同。用相同 G305／T301 运行 320 B／10 ms 加密双向 PCM，固定一轮，90.105434 秒为 UART 观察窗口。写前与写后均逐字节核对 `[0x230000,0x3e1000)`，预备恢复包留档。候选整套 1753 项 C 主机测试通过。

| 方向 | 候选两段实际源跨度（秒） | 公开提交，原版 → 候选 | 正式交付并消费，原版 → 候选 | 源收集窗过期，原版 → 候选 | 补零，原版 → 候选 |
| --- | --- | --- | --- | --- | --- |
| G305 → T301 | 29.990377／29.990026 | 6000 → 6000 | 5632 → 5383 | 196 → 483 | 366 → 616 |
| T301 → G305 | 30.010115／30.039942 | 5991 → 5997 | 5081 → 5107 | 619 → 601 | 916 → 888 |

原总判仍为 FAIL。两个方向分别为 89.72% 和 85.16%。候选 G305 第二段的 434 次过期中，355 次发生于选窗环节，301 次在完整 SDU 领取边界已越过截止。G305 第二段留存的四条 TX 拒绝样本全部在截止之前领取完成，一条在选择返回后超时，三条到达原生入口时超时。四条同票 IRQ47 观察都覆盖原截止，代表有限样本与时段相交。全量领取迟到和四条样本是不同证据。单轮差异无法将交付变化归因于诊断取钟减少。

两端均完成正常 STOP、同通道再次 START 和最终 RELEASE。G305 尾帧 5／6、T301 尾帧 3／3 均被消费。十六条正式回调留存样本 CRC 独立复算一致。T301 的源交接观察检查失败，运行期图和周期链检查仍有缺项。原生 5517／5392 条提交均编程并安全退休，credit 恢复至 2，退场队列静止。两板最终 CPU 运行且应用再次整区匹配，候选目前仍在两板。端到端时钟校准、空口结果、角色交换和长测继续未通过验收。

新 ELF 缺 CPUP 布局预审，两个在线观察器均拒绝启动。UART 各有一个 BOOT，前后硬件看门狗历史位均为零，期间的在线 WDT／CPUP 样本共 0 条。新增 `watchdog_progress.py --check-build` 可在部署前用同一条路径校验 ELF、布局和采样预算，验证旧两张签名通过并拒绝本轮两张未审计 ELF。工具合计 1948 项测试通过。

仓库恢复 `ca6292318` 的既有 native 取样行为，已冻结的候选和所有失败证据继续可复现。恢复后 37 项针对性 C 测试通过。保留按真实分支检查 ELF 的工具改进。本轮收益不足以推广候选，也不足以证明某项调度根因。继续跟踪完整 SDU 进入 Host 前的响应和 IRQ47 相位，保留原收集窗与消费期限。

原始 UART 和原判据在 `artifacts/ws63-audio/control-tx-frontier-sampling-g305-20261206/`，完整读回、计划、失败观察器及独立结果在 `artifacts/ws63-audio/tx-frontier-sampling-20261206/`。300 项证据哈希匹配，`round-comparison.json` SHA-256 `1f46c88c127748f0634c2ec380daf29fd8792b6874d899971dcbd875501e2cfe`。独立周期重放保留原 FAIL，其中 T301 的 RX 迟到关联仍缺记录。

```sh
d=artifacts/ws63-audio/tx-frontier-sampling-20261206
python3 "$d/round-comparison.py" | cmp - "$d/round-comparison.json"
PYTHONPATH=tools/ws63_audio python3 "$d/review-candidate.py" | cmp - "$d/round-review.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 现有截止约束下的入口源领取对照

对两轮各 3000 帧的 G305 第二段，使用同一次本地采样比较生成器与收集窗起点。原版起点相距 16104 µs，精简取钟候选为 16035 µs。生成完成至 Host 领取至少 1 ms 的次数分别为 174 和 440，平均 350.4 与 447.8 µs。到达领取入口时已经过期的帧分别为 12 和 301。分布来自全量计数，既有四条过期样本另存。这些同板分布不足以定位任务等待的成因，也没有物理跨板时钟误差上界。

候选在已经准备完整 SDU 且标准会话、父连接和代次有效时，让正常 Host 任务尝试于入口 RX 前领取。复用已有 RX、播放截止、控制和所有权守卫。守卫拒绝时继续先做入口 RX，保留原有重试机会。成功时仅运行一次现有优先处理并执行入口 RX 一次。退场记录 `SOURCE_BEFORE_ROOT_RX` 只计候选路径调用成功，正式交付仍来自对端回调。默认构建关闭该选项，原缓存、credit、r1、2 ms 门槛及无线参数继续沿用。

主机 ASan／UBSan 1754 项通过，当前环境关闭 LeakSanitizer。1948 项工具测试通过。节点 1／2 SDK 均已签名，签名 SHA-256 分别为 `689fc27d3b8697caae580a6b5343eec8245fd78e41ad5a3fbfdbbf7d4993bf0b` 和 `c5f8f89cad58a1235ab4b73159f7ce42aa272d1e4501c73f675983c28f57262d`。与 v3 实验相比，媒体和原生配置差异只有入口源领取开关。写前核对仍装在两板的精简取钟候选，资源静止且每板 1,773,568 B 应用整区匹配。冻结对照为 G305／T301 一轮，90 秒观测窗，两段各名义 30 秒源，无自动重试。实验和恢复入口位于 `artifacts/ws63-audio/before-root-source-20261206/`，正式交付与资源结果另记。

```sh
d=artifacts/ws63-audio/before-root-source-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/compare-origin.py" | cmp - "$d/origin-comparison.json"
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir "$d/host" --output-on-failure -R 'entry.*source|before_root'
```

### 入口源领取实板对照中断

以 `78729bb4` 对应的冻结候选运行 G305／T301 一轮，UART 观察 90.188049 秒。两板写后、开跑前的应用各 1,773,568 B 与签名及填充逐字节相同。两板正常进入第一段流。G305 第一段的首末生成完成跨度为 17.380022 秒，公开提交 1739 帧。本地对端正式回调及数字消费各 1428 帧，补零 302 次，四条留存回调样本均由固定 PCM 生成式独立复算匹配。没有完整的正常 STOP、第二次 START 或双端 RELEASE。T301 中途复位，首段源时长、回调和消费没有同启动终态记录。原总判继续 FAIL，不能与两个完整 30 秒对照段计算交付率变化。

两板退场资源静止，CPU 均运行。G305 退场整区再次匹配。T301 首次退场回读在 `0x002fdbc4` 中断并保留原日志。改用 1500 kHz 仅续读，4096 B 重叠字节匹配，拼接后 1,773,568 B 全区与候选匹配，SRAM、TCM、分派及策略检查也通过。两板保留冻结候选。续读期间无烧录、复位或无线重试。

G305 退场后只读出已链接 4 B 计数 `source_before_root_runs=809`，对应本轮唯一启动；中断退场缺原冷输出。这个计数确认候选任务路径已被使用。G305 原生提交 1704 条，1703 条编程并返回，1 条取消，1704 条均安全收回，credit 恢复到 2。T301 的复位后快照静止，重启前的逐帧资源退休无法从新启动快照证明。

T301 的最后一个 Idle 喂狗记录为本地 RTC 282780，随后 Host 退出计数仍由 931 增到 3911。原始看门狗状态在样本 77 至 133 置位，样本 134 出现一次读取缺口，135 记录到 RTC 回退及复位历史从 `0x18` 变为 `0x19`。UART 第二次 BOOT 与之吻合，未捕获 NMI 入口。G305 的 360 个样本没有看门狗状态置位或历史变化。两端采集为低频顺序读，无法确定两板故障的精确先后。T301 的 Host 在 Idle 喂狗记录停滞期间仍能多次完成工作，尚缺任务可运行状态及占用归因。

G305 在 IOB 事件 1754 的信道图步骤报 `-3`。故障快照中 revision 18 已到生效点且没有 ACK 批准，revision 17 是最后实际安装版本。按上一事件的本地与 remote 对应关系推算 167779 tick，晚于 revision 18 生效点 2375 µs。用实际 `audio_map_select()`、两次留存图和 1250 µs 预留复现 `-3`。在模型输入补上批准后选中 18，实板守卫保持原样。现有快照仍无法确定最后 ACK 止于接收、处理或登记的哪一处。保留原始失败，入口源领取继续默认关闭。

原始 UART 及原判据在 `artifacts/ws63-audio/control-before-root-source-g305-20261206/`。冻结计划、原始看门狗日志、整区回读、停止快照及独立检查在 `artifacts/ws63-audio/before-root-source-20261206/`。305 项证据哈希均匹配。独立报告 SHA-256 为 `42c7cc3c74ef78a31098a69873ad95504d5a0eb8e041862a7093bbbaa3115609`。后续优先查清 Host 持续完成工作时阻止 Idle 的任务来源，并独立验证父图 ACK 与新事件前的安全收敛。两板恢复、角色交换、校准时延及完整 M0～M5 仍开放。

```sh
d=artifacts/ws63-audio/before-root-source-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-candidate.py" | cmp - "$d/round-review.json"
python3 "$d/replay-map.py" | cmp - "$d/map-replay.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 保留已排队工作槽的普通通知

上一轮 T301 的最后一次 Idle 喂狗之后，Host 又完成 2980 次回调才出现看门狗置位。更早的 CPUP 试验中，T301 复位前最后两个可用记账区间的桥接任务占 99% 和 98%。CPUP 随当前任务记入 IRQ 时间，证据不足以把占用归给某条桥接指令。

实际组合夹具确认 v3 在原厂队列已有 Host 工作时仍写入普通事件位。桥接任务在已持有工作槽且没有到时源准备的条件下不能取得新槽，或在同一 Host 工作已消耗 reason 后收到残留事件位。隔离候选 `--pcm-rx-queued-wake-defer` 在工作槽已发布给当前原厂实例时把普通退休、提交、控制和 RX reason 留给该工作槽。截止通知及能进行的源准备仍即时唤醒。执行路径依旧由 FIFO 所有者确认 RX 清空，取消路径释放工作槽并重新通知保留的 reason。发布、执行、取消及截止账本仍使用原有 IRQ 排除和回调上下文，超时兜底继续保留。

候选默认关闭，排除入口源前置领取。新版本 `WORK_RX_DRAIN version=4` 增加 4 B 计数，分别核对待执行阶段与 v3 回调期间的延后记录。旧版解析保留。主机 ASan／UBSan 全部 1755 项通过，当前环境关闭 LeakSanitizer。主机工具 1949 项通过。首次测试使用了沙箱内不可写的共享 ccache，改用本地构建绕开后通过。组合测试覆盖已排队 RX 实际交给所有者、截止通知、能执行的源准备及原厂取消重通知。主机夹具使用实际 C，原厂队列和内核事件为替身，实板阶段另记。

两张 SDK 构建及签名通过，构建清单分别为 1378／1378 和 1279／1279。签名 SHA-256 为 `42f5ff376ad8bd01d8f67500f444f66448bf5f1ea01f7793ce7285560078bb15` 和 `36113336dcd1606039e944b36ca40e6e40d9672b2b15577049ab2b5a904d5048`。两份准确 ELF 重新核查了 CPUP 分配、环更新、任务切换以及 Idle ID 入口，记录在 `artifacts/ws63-audio/queued-wake-defer-20261206/cpup-layout.json`。两块旧应用及静止资源的只读核对通过，固定对照沿用 G305／T301、90 秒观察窗及两段名义 30 秒源，保留原 320 B／10 ms、60 ms 缓存与期限。对照组为 v3 既有结果。实际结论分别读取新的占用、正式回调及生命周期记录。

```sh
d=artifacts/ws63-audio/queued-wake-defer-20261206
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir "$d/host" --output-on-failure -R 'RX_(wake_ack|queued_wake)'
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p test_rx_wake_drain.py
```

#### v4 实板交付与退场后的看门狗复位

从 `143d887b` 固定 G305／T301 一轮，UART 观察 90.025683 秒。新旧各端的 255 项媒体及原生配置只差唤醒修订。Host 归档的 99 个对象、Controller 归档的 243 个对象及引导下载器逐字节一致。两端各执行一次计划复位。有效业务为两段 320 B／10 ms 加密双向 PCM，保留原缓存与截止条件。

| 方向 | 两段源实际跨度（秒） | 正式回调并消费，v3 → v4 | 源过期，v3 → v4 | RX 准入迟拒，v3 → v4 | 补零，v3 → v4 |
| --- | --- | --- | --- | --- | --- |
| G305 → T301 | 29.989985／29.989970 | 5632／6000 → 5798／5999 | 196 → 127 | 20 → 6 | 366 → 202 |
| T301 → G305 | 30.010048／30.019931 | 5081／5991 → 5096／5999 | 619 → 518 | 210 → 322 | 916 → 899 |

两端都完成正常 STOP、同一通道再次 START 及最终 RELEASE。首次及末次尾帧分别消费 G305 的 5／4 帧和 T301 的 3／3 帧。正式回调各八条留存样本由独立生成式核对 CRC 一致。两端普通排队延后计数分别为 42／2559。原生 5872／5480 条均安全退休且 credit 归还至 2。两方向本轮交付分别为 96.65% 和 84.95%，均未达 99.9%。原判据保留 FAIL，空口 TX 状态仍未确认。此单轮结果不足以推广 v4。

T301 在媒体完成后的 AP1 样本 301 至 355 仍出现看门狗原始状态置位，356 为读取缺口，357 记录同板 RTC 回退及复位历史从 `0x18` 变为 `0x19`。T301 的 WDT 采样持续超过 UART 观察窗，UART 窗口只含计划启动。G305 未见看门狗原始置位或历史变化。CPUP 的 85／87 条可用样本已由原始 AP1 日志独立解码。两只读观察进程在解码后的报告阶段因 Python 导入不在作用域而退出 1，原命令、原日志及原脚本留档。工具修复见 `7a40d8e7`，用模拟传输复验生成报告路径，无无线重试。

T301 首个 WDT 置位点的 Host 进入／退出序号是 12309／12308，与 UART 退场账本的下交／执行序号吻合。Host 最后阶段为 CONTROL，记录的同板 TCXO 时刻 69322022 µs。退场详情输出区间为 69326716 至 80377676 µs，占 11.050960 秒。后续端点报告和安全资源输出也位于该工作回调中，NORMAL_QUIET 打点已到 83695255 µs。该回调开始后直至复位前，喂狗记录冻结。接近首次置位的 11 个完整 CPUP 区间，Host 记账为 100%，Idle 和桥接为零，记账仍包含当前任务所承受的 IRQ 时间。相比上轮活动流中的故障，本轮可将另一个复位窗口定位到正常 RELEASE 后、Host 同步输出退场证据的工作回调。个别输出调用的耗时与复位前最后执行指令仍未知。

两板退场后资源静止，CPU 均运行，每板 1,773,568 B 应用整区再次匹配。保留现场候选和 v3 对照。下一阶段在任务上下文分批输出退场报告，检查发布代次、保存范围、打印节流和停止时的所有权，并按同配置验证 Idle 进展及正常回收。完整证据在 `artifacts/ws63-audio/queued-wake-defer-20261206/` 和 `artifacts/ws63-audio/control-queued-wake-defer-g305-20261206/`。294 项证据哈希匹配。独立报告 SHA-256 为 `02e7d1701b0445bce797dff8197c6b03e7e193fe53bbdd9b0745aa07030d54aa`。工具修复后主机工具合计 1950 项通过。保持原校准时延、角色交换、安全恢复、普通 SLE、高格式、AUTO 和长测门槛。

```sh
d=artifacts/ws63-audio/queued-wake-defer-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-candidate.py" | cmp - "$d/round-review.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

### 已退休报告的 Host 调度间隔

复核 v4 的 T301 原始 UART，`CONTROL_JOURNAL_END` 到 `RETIRED_DETAIL_SCOPE` 之间有 667 行和 127,320 B（含 CRLF），单行最长 464 B。正常报告仍由同一个已退场的 Host 所有者同步输出。末次工作入口在报告开始前，直到退场打印结束才可能回到厂商队列。此前散布在媒体运行期间的 WDT 现象继续独立跟踪。

候选 `--pcm-retired-output-pacing` 仅在正常周期 BODY 的完全退场报告启用。公开 PCM 已结束、媒体与原生期限已静止、父连接和 SSAP 已退场，原控制日志按旧方式逐条输出完毕之后，才由现有 Host 任务开启本次报告范围。仍使用原 SDK 控制台，格式串完整一行返回后，每至多四行或同板累计 40 ms 时做一次两 tick 的 `LOS_TaskDelay`。40 ms 是发出调度请求的检查阈值；单次控制台调用用时和实际获得 Idle 的时长由实板测量。中断、其他任务、半行以及未开启范围均不睡眠。无需新增任务、缓冲区或协议回调。报告仍保留自己的所有权和固定快照，范围退出后不会影响下一次会话。时钟异常继续使用行数触发，内核延时失败单列计数。

`RETIRED_OUTPUT_PACING` 记录同一父代次的完整行数、成功延时次数、延时错误、时钟错误和最长批次。该记录与原始正式应用回调、内容及生命周期判据分别处理。链接检查同时要求正常静止门、日志退场、开启范围、原报告及关闭范围按顺序出现，并核对实际的内核任务延时调用。BiSheng 的展开型失败返回路径由同一检查确认是栈恢复和直接返回。ASan／UBSan 的周期测试覆盖原路径和带节流的真实端点入口、未退休拒绝、外任务／IRQ、重复开启、行数及时间触发、内核延时错误和再次读取。内核调度由测试夹具提供，设备是否实际有 Idle 喂狗由现场取证。

首次链接审计还发现 `isr_reg_list` 从 `0x183920` 移至 `0x183928`。Controller IRQ 桩仍从同一 20 B TCM BSS 对象的偏移 4 读取 GLE 路由。审计现在要求实际符号和完整读址指令相符，退场 AP1 读取同一实际地址。固定表范围、回调入口核对及原先的对象代码约束仍生效。两次初始链接审计失败和相关 ELF 保留。

复现实板计划沿用 G305／T301、320 B／10 ms 加密 PCM、两段名义 30 秒源及原有质量判据。观察延长到 115 秒以覆盖节流后退场输出和看门狗窗口，固定一轮、零无线重试。写前核对两块现有应用及静止资源，新增扇区双读并纳入可恢复范围。SDK、命令、旧故障、主机结果和后续硬件记录放 `artifacts/ws63-audio/retired-output-pacing-20261206/`。

```sh
d=artifacts/ws63-audio/retired-output-pacing-20261206
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir "$d/host" --output-on-failure -R '^actual_body_periodic_endpoint_'
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p test_service_timing_evidence.py
```

#### 实板对照在活动流中提前中断

源码 `518297a72`，固定 G305／T301 一轮，观察 115.086 s，零重试。两份签名分别为 `3da1b48c39c3328d4aadfdf36d77ebad780410c8af25d101f93a977d4bce1797`、`6143ecc48cdf1aef4fea9c6be326c76c1db0c3cfc3aca99bff0df75ef33b6c63`。两份清单 1279／1281 项全部核对。256 项媒体和原生配置仅新增退场节流标志，99 个 Host 和 243 个 Controller 归档目标文件内容分别与原版一致。写前新增一扇区各双读全 FF 并生成整区恢复包。两板 `[0x230000,0x3e2000)` 写后全量回读通过。

G305 首段按正常 STOP 收尾并再次 START。首段和中断的第二段实际源跨度 29.989920／22.219794 s，分别生成 3000／2223 帧。G305 本地累计 4086 帧正式回调并被数字端消费，补零 1129 次，独立复算留存的八条回调样本 CRC 均匹配。源跨度和本地对端消费分开记录。其 IOB 事件 5252 的事件图选择入口报 `-3`，图快照缺失，无法进一步区分父连接状态和图时间线。T301 在第二段中额外启动，缺重启前同一启动的完整源、消费和资源终态。没有跨板校准，两个故障的精确先后及因果未知。正常退场节流在两侧都没有留下执行记录，原质量仍为 FAIL。

T301 的 399 条 AP1 样本中，210 至 265 的 56 条均见原始及屏蔽后 WDT 置位，266 读缺，267 同板 RTC 回退并看到 WDT 历史 0x18→0x19。首次置位时 Idle 喂狗已停 14.770 s。同一喂狗计数保持不变的可观测区间中，Host 退出计数又增加 2968 次。置位时最后记录的阶段为 PUBLIC，有限采样只证明 Host 继续推进，仍缺占用任务及中断的归因。G305 400 条样本未见置位。此次在线 AP1 记录 Idle／Host／WDT 原值，未采 CPUP；上一轮结束后 CONTROL 退场报告窗口是独立现象。

两板最终静止，CPU 均运行，整区应用、运行 SRAM／TCM、GLE 分派及已重定位的注册槽回读通过。G305 在同一启动中归还 5163 个底层 TX 对象，其中 5162 个正常退休、1 个取消，credit 恢复到 2。T301 的静止快照来自重启后的启动，原会话逐帧退休仍未验证。正常退场输出修复保留候选，稳定连续交付及全部 M0～M5 仍待验证。

原始数据在 `artifacts/ws63-audio/control-retired-output-pacing-g305-20261206/` 与 `artifacts/ws63-audio/retired-output-pacing-20261206/`。104 项取证哈希均匹配。独立 WDT／故障结果 SHA-256 `783de0290b6cbf16f7763867b3b139c7cc00de874970936b1f19d3b8126b128b`，综合复核 `8416b6d95af4b5d528278b2d77876a13bd1e41f6274e38b596107b8edb6e29cf`。相关主机 ASan／UBSan 1756 项、工具 1951 项通过。

```sh
d=artifacts/ws63-audio/retired-output-pacing-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review-active-fault.py" | cmp - "$d/active-fault.json"
PYTHONPATH=tools/ws63_audio python3 "$d/review.py" | cmp - "$d/round-review.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 活动期调度对照在 G305 复现看门狗

`2b3e04f28` 在已安装的两份退场节流候选上增加 AP1 只读观测。两份 ELF 均重新核查 CPUP 的 28×64 B 分配、历史环和任务切换路径。另核查 LiteOS 108 B TCB 的状态、优先级和任务 ID 偏移，以及就绪位图的 CLZ 优先级。读取时核对活体数组、任务上限、已选 TCB 的 ID，前后检查任务指针、IRQ 嵌套及位图，并保留状态变化和不一致样本。正式媒体期间无停核操作。

两端用原签名和应用回读证据核准身份，空闲资源检查均通过。固定 G305／T301 各一次 nRESET，零烧录、零重试。UART 观察 115.095 秒，源仍为两段名义 30 秒的 320 B／10 ms 加密 PCM。AP1 每端计划 400 次基础观测，每四次尝试采一次调度快照和 CPUP。G305 有 42 条可用的调度快照、93 条可用 CPUP，T301 分别为 38 和 99。调度读取前后状态变化分别保留 49 和 55 次，另有 8 和 7 条点样不一致。这些数据描述有限采样区间，读取本身可能影响总线时序。

G305 于样本 177 首次出现原始及屏蔽后 WDT 置位，连续 55 次读回后出现一个 AP1 缺口，样本 233 记录 RTC 回退和 WDT 历史从 0x18 变为 0x19。UART 的第二次启动吻合。首次置位时上一次成功 Idle 喂狗已过 14.7735 秒。在取到的同一喂狗记录区间，Host 已退出 3071 次回调。最近检查点为活动期 FLUSH（阶段 13），T301 本轮无 WDT 置位。两板均无正常退场节流标记。

G305 在样本 128 和 136 两次通过调度状态检查。同启动 UART 核对桥接为任务 11、Host 为任务 12。两次均见 Idle 就绪、桥接处于有期限等待、Host 运行，采样两端 IRQ 嵌套为零。位图另有优先级 27 和 31 的就绪项。喂狗停滞窗口内读取的 14 条较早 CPUP 历史区间中，Host 记账占 83%～100%，桥接最多 17%，13 条 Idle 记账为零。CPUP 历史区间早于读取点，早一条区间可能覆盖最后喂狗前的活动。CPUP 仍把 IRQ 时间计入当前任务，两次 IRQ 为零的观察不能给出累计 IRQ 时间。此次证据在 G 角色独立确认活动期 WDT 并伴随 Host 持续工作。故障曾出现在 T，此次两轮结果均不足以判定板号或角色是根因。

T301 首段正常 STOP 后在同通道再次 START，两段实际源跨度为 30.020170 和 15.110307 秒。T301 正式回调并消费 4069 帧，补零 432 次，八条留存回调样本 CRC 经独立复算一致。T301 的原生 4514 条发送记录为 3793 条 UNCONFIRMED、719 条期限到期和 2 条取消，信用恢复为 2。G305 重启前完整对端计数缺失。最终两板静止，G305 的静止快照属于新启动。原质量结果和工具退出 1 均保留。尚待检查持续 Host 回调中工作成本及轮询节律，累计 IRQ 与任务执行时间应分开核对，再选择可在保留音频时限下验证的调度改动。

原始资料在 `artifacts/ws63-audio/active-scheduler-20261206/` 与 `artifacts/ws63-audio/control-active-scheduler-g305-20261206/`。独立复核 SHA-256 为 `fe58f5b562beddced8ca68b10b1841d1caba3e2be217fffcf4f3b93b43901108`，54 项原始证据哈希均匹配。1953 项主机工具测试通过，本轮使用原装机固件。正式交付率、校准时延、完整恢复及长测门槛仍待验证。

```sh
d=artifacts/ws63-audio/active-scheduler-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 单独记录累计 IRQ handler 驻留

复核现有 `audio_ws63_host_flush_submissions()` 的 TX 队列检查。空队列的入口不运行 session poll、专用 TX poll 或接收服务。非空队列仍需当前父连接、peer STOP、安全、TX 和期限复核。历史 T301 的 4576 次 EventRead 超时和 13463 次 deadline 通知是整次会话计数，不能直接等同于活动期冗余轮询。旧空闲超时候选只核验一个未来 timer token。当前 source timer 与 Host RX／sink timer 有各自的租约和补偿条件，当前隔离门保留。

`4868ec9c` 的 `--pcm-runtime-irq-totals` 复用 LiteOS 已链接的 handler 入口／出口。首个有效 Host 工作入口启用一个 32 B 累计记录。已有逐 SDU 计时窗口共用对应 TCXO 读值。其他外层 IRQ 在两端各取一次钟，内层包含在外层区间内，GLE 47、timer1 27 和其他外层区间分别累计。AP1 每四次普通采样读一次序列号括住的累计账，检查完成与错误数、模 2³² 的分类合计和同板 RTC 读取范围。采样间比较使用同一启动内的增量，并保存读范围。此记录覆盖实际已链接的 handler 括号，入口之前、出口之后及绕过这对 hook 的处理仍未知。候选额外时钟读取会改变调度，应与既有零烧录复现独立解读。

两张 SDK 固件都通过签名和链接检查。相对同角色的退场节流候选，执行参数只新增观测标志，已比较的 99 个 Host、243 个 Controller 目标文件逐字节一致。两端保持原 320 B／10 ms、60 ms、credit、时限、PHY、优先级和看门狗策略。节点 1 签名 `337264bdbfd0a8077294318f9a9c90e5d806dcd6f297590a0252334e80553e68`，节点 2 `76722919e3e8b29cee23d93b53d30476e2d7e048d3dd7b068386637538468960`。轮次冻结为 G305／T301，名义两段各 30 秒，观察 115 秒，零重试。相关文件位于 `artifacts/ws63-audio/runtime-irq-totals-20261206/`，`node{1,2}-command.json` 可复现 SDK 构建。主机 ASan／UBSan 1757 项、工具 1955 项通过。

写前两端 `[0x230000,0x3e2000)` 完整应用读回与备份一致，写入沿用该范围。G305 写后整段读回一次通过。T301 首次写后尝试在 AP1 CPU examination 阶段退出，未读取应用字节。保留首次失败，等待另一端读回终止后单独重接 T301，整段校验通过。未额外重烧或重启无线轮次。两端资源静止门和应用身份成立后，才执行一次 115.111 秒的固定媒体控制轮次。

T301 在活动期样本 201 出现 WDT 原始及屏蔽后状态置位，此时距最后一次成功 Idle 喂狗 14.778 秒，同一喂狗记录区间内 Host 已经退出 2806 次回调。原始状态共 54 条，之后一条读取缺失，样本 256 同板 RTC 回退且 WDT 历史变为 0x19，UART 有额外启动。G305 未见 WDT 置位，第二段在事件 5255 的事件图选择阶段以 `-3` 中断。没有跨板时序校准，两个故障间的精确先后及因果保持未知。

T301 的累计 IRQ 账有 27 条有效点，G305 有 24 条，两端各 70 个明确缺口。实时累计值在活动阶段频繁更新，大部分 AP1 序列前后不一致。T301 复位前的一个约 66.07 秒同启动区间，从启动后跨越第二段活动流和 WDT 待复位期，共记录 68,719 次外层 handler，错误差分为零，累计 11.848 秒，其中 GLE 9.791 秒、timer1 1.347 秒、其他 0.709 秒，约占该宽区间 17.93%。缺少同一喂狗停滞窗口内一对有效记录，无法据此推出置位前约 15 秒的 IRQ 比例，也无法给出纯 Host 执行占比。G305 可用的同启动长区间主要落在媒体中断后的尾部，不能与 T301 的宽区间作为稳态角色比较。

G305 两段实际源跨度为 29.989899 和 22.240030 秒。累计 2947 帧经正式回调并消费，补零 2266 次，八条留存回调样本 CRC 独立匹配。T301 重启前的完整 PCM 与资源账缺失。两端最终资源静止，G305 同一启动的信用恢复至 2，T301 静止快照来自新启动。原始质量 FAIL 保留。独立结果 SHA-256 为 `5901dbd535512365cb6020b3f7820c43dd1d779f87924f099978e0f6939bb304`，127 项证据哈希通过，完整 UART 在 `artifacts/ws63-audio/control-runtime-irq-totals-g305-20261206/`。当前代码需将 IRQ 计数发布从实时数据面分离，再以带 RTC 时刻的稳定快照验证真正的置位前窗口。

```sh
d=artifacts/ws63-audio/runtime-irq-totals-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

发布修订 2 保留相同的 IRQ 计量边界。IRQ 继续更新本地账，每经过至少 100 ms 正常 TCXO 进展时，外层 handler 退出才将计数复制到 36 B 的 AP1 记录，并保存同板 RTC。AP1 读序列围绕这份稳定记录，分析时按发布时刻取差，重复读取只算一个发布点。没有新工作任务、业务队列、定时器或任何打印。版本 1 的原始记录和重放判据仍可使用。

修订 2 的 1757 项 ASan／UBSan 测试和 1956 项工具测试通过。两份 SDK 已重新构建、签名，并检查 Host 开启点、IRQ 退出中的 RTC 读取、36 B 结构和两份实际内核的状态／优先级布局。签名分别为 `1068c48d1d31830840f31769bc275879ea4354fe606631210a37f8f8827efecb` 与 `7770daeaa1bbd13bb60b463f4e5dbe5aa8ba7a16e1b9ef419dda928f2596f3e9`。`published-node{1,2}-command.json`、`published-audit.json` 及离线探针预检位于同一证据目录。修订 2 对照前，两板仍运行已读回的修订 1 应用。置位前的 IRQ 与 Host 归因、持续质量和 M0～M5 仍待验收。

#### 稳定发布后的同一次喂狗停滞窗口

源码 `204d0f5c2`，固定 G305／T301 一轮、零重试，两段名义 30 秒，观察 115.171 秒。两块板的 `[0x230000,0x3e2000)` 写前与保留的修订 1 完整应用一致，修订 2 写后各 1,777,664 B 均逐字节匹配。每对长回读串行完成，两板静止及 CPU 恢复后启动唯一一轮。媒体设置沿用 320 B／10 ms、60 ms 缓存、原无线及期限参数，AP1 在活动流期间只读。

T301 样本 186 首见 WDT 置位，距最后一次成功 Idle 喂狗 14.595 秒。观测到的同一次喂狗停滞期间，Host 又退出 2453 次。置位后连续 55 条原始状态，样本 241 读缺，242 同板 RTC 回退、历史 `0x18`→`0x19`，UART 增加一次启动。G305 无原始置位或历史变化，可核对的最长同一喂狗区间为 12.915 秒。发布修订 2 在 G305／T301 共得到 94／97 条一致记录，T301 另有 14 条超出取证所用的 250 ms 新鲜度窗口，因此进入时间区间分析的是 94／83 条。两端分别有 5／3 条读缺，G305 有一条内部一致性失败。

T301 在样本 132 至 184 的 14 个独立发布点间，使用同板发布 RTC 取差，均属于置位前、同一次喂狗记录。13.934967 秒标称跨度中，入账 18,489 次外层 handler 括号，错误差为零，累计 3.872993 秒、约 27.79%。其中 GLE 3.366651 秒、timer1 0.331927 秒、其他 0.174415 秒。同期读出的 14 个 CPUP 历史区间中，Idle 记账为零、Host 66%～95%、桥接 5%～34%。有效调度点 160、164 都见 Idle 就绪、桥接在有期限等待、Host 运行，读时 IRQ 嵌套为零。CPUP 的历史间隔与发布 RTC 没有精确对齐，且把 IRQ 计入当前任务。该轮测到的 handler 驻留只覆盖停滞窗口的一部分，余下仍需区分 Host 执行、桥接、其他任务和 hook 外中断开销。继续优先检查可避免的 Host 派发，比较真实期限、提交、接收、控制通知和一 tick 兜底。旧单租约空闲检查仍不能直接用于现在的独立源／Host 定时路径。

G305 实际生成跨度为 29.989892／18.249975 秒，共 4826 帧提交，2704 帧正式回调后消费，2109 次补零。八条留存回调 CRC 复算一致。完成首段 STOP 和保留通道再次 START，第二段事件 4852 在事件图选择阶段报 −3。T301 重启前的完整正式回调、源跨度和资源账缺失。两板最终资源静止，G305 同一启动 credit 回到 2，T301 的退场快照属于新启动。原质量 FAIL 保留。无 RF 样本及跨板校准，独立故障的精确先后、持续交付和 M0～M5 仍待验收。

本轮 1757 项 ASan／UBSan 测试、1956 项主机工具测试及 249 项证据哈希通过。完整 UART 位于 `artifacts/ws63-audio/control-runtime-irq-published-g305-20261206/`。签名、写前后读回、故障原件与复现位于 `artifacts/ws63-audio/runtime-irq-published-20261206/`，独立报告 SHA-256 `1f04cec5b6e48151e02e29e207527b9eec5ea894a16cec84439e7f9f291c7ab9`。

```sh
d=artifacts/ws63-audio/runtime-irq-published-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 两路计时预约覆盖后的空超时派发

同一次喂狗停滞的实板数据见上节。当前先隔离一个可省的路径。桥接仍进行有一 tick 兜底的事件等待，只有收到超时才进入静止判断。在原 Host 回调完成 flush 后，`arm_stream_deadline()` 已选出源绝对目标及 RX／sink 最早目标并安装两路预约，且原音频会话控制守卫通过时，才登记这次 Host 派发的预约。记录保留两路令牌、绝对目标及代次，覆盖独立预约、同刻共用和 Host 路无任务三种形态。两路归属、模式及是否真的装载均由原 timer 管理器读回。已经错过而由 timer 管理器前滚的旧源目标不能登记。

在超时处复核本次派发、FSM 身份、两路令牌和装载状态，确认源仍在未来一个 10 ms 周期内、Host 已装载的目标未到期，并复查通知位、源准备与公开待办。仅在全部匹配时跳过这一轮兜底派发。取消、STOP、代次变化、两路重装载、任一路到期或通知到来仍走原入口。临界区后到达的通知保留在原事件中。源、RX／sink、无线和 watchdog 时限继续使用原配置。该变更旨在减少无工作时的派发，既有挂钩时间不足以确定它是看门狗的唯一成因。

`--pcm-idle-timeout` 仍默认关闭，旧单路保留修订 1。与已启用的独立源调度、post-LLCP 源和 RX 排队延后组合时使用修订 2。1758 项 ASan／UBSan 主机测试、1957 项工具测试通过。实际 C 组合使用替代的 RTOS 事件、原厂队列和 timer1，覆盖两路、同刻、无 Host 预约、到期、换代、重装载、故障和临界区后通知。两张 SDK 的签名分别为 `ffc53fefb40d0c49e09dd36f12a5cd278f4bb9d3c3435457922791086ea90a7e` 与 `6085e1fb2bbfb31746a92b3c27c3ae9e997d3caa34949ff3f77bf01b637266b3`。同节点其余媒体及原生配置、Host／Controller 归档内容均匹配。SDK 的实际调用检查核对原兜底、两路预约验证及交接顺序。

正式对照固定一轮 G305／T301，两段名义 30 秒、115 秒观察、零无线重试。AP1 复用原 WDT／IRQ／CPUP 读取，每四次额外只读检查与实际跳过两项计数及同板 RTC，以便重启前核对路径是否命中。新增扇区 `[0x3e2000,0x3e3000)` 与原本机备份两次读值一致，处于两板实际应用区 `[0x230000,0x470000)` 内。完整恢复包、冻结命令、主机及 SDK 验证在 `artifacts/ws63-audio/paired-idle-deadline-20261206/`。本节的代码、构建和读前核对与正式无线结果分别记录。

#### 实板只命中九次空超时跳过

源码 `091c1b710`，G305／T301 一轮，115.007 秒观察、零重试。两板写前和写后各 1,781,760 B 的应用区逐字节匹配，保留完整恢复包。两侧 AP1 观察各 400 点，无 WDT 原始置位、新复位历史或额外 UART 启动。两板都完成两段数字 PCM，正式回调与数字消费按同代次独立对账。

| 本地板 | 两段源实际跨度（秒） | 本地提交 | 正式 RX 回调 | 数字消费 | 补零 |
| --- | --- | --- | --- | --- | --- |
| G305 | 29.989542／29.989949 | 6000 | 3413 | 3413 | 2579 |
| T301 | 30.030247／30.009993 | 5935 | 5139 | 5138 | 857 |

16 条保留正式回调样本的 CRC 均独立匹配。T301 第一段有一帧正式回调后播放过期，单列而未计入数字消费。两侧都有两次正常 STOP 及保留通道再次 START 的记录，尾帧和 RELEASE 原始证据已保存。原严格联合生命周期给 T301 保留失败，旧退场公式没有扣除上述已交付后的播放过期。两板的周期链和 live map 验收也仍失败。按对端本地提交数计，本轮数字消费比例为 G305→T301 85.63%，T301→G305 57.51%。原质量 FAIL 保留，两板同一启动的公开 credit 恢复至 2，退场快照资源静止且 CPU 已恢复。没有 IQ 或跨板校准。

G305 退休账本有 6807 次检查、11,136 次有效预约和 9 次实际跳过，T301 为 6951 次检查、7895 次预约及 0 次跳过。启动到采样结束的在线累计也分别只见 9 与 0 次跳过，原始读取和退场账本相符。除实际跳过外，两侧其余超时检查均落入 `state`。该汇总包括工作已有所有者、预约失效、源准备和公开待办，无法从本轮再拆分。T301 从未走跳过路径，无法将该轮的 WDT 结果归因于这项优化。两路守卫保持默认关闭。继续查实持续 Host 派发的实际工作来源，并保留原期限和正式交付判据。

1758 项 ASan／UBSan、1957 项工具测试及 279 项证据哈希通过。原始 UART 位于 `artifacts/ws63-audio/control-paired-idle-deadline-g305-20261206/`，冻结计划、两板回读、在线样本和独立重放位于 `artifacts/ws63-audio/paired-idle-deadline-20261206/`。独立报告 SHA-256 `15db13ced2d8a6c829203105d28b0c46fe63525be76601723746e469b1f55bf7`。

```sh
d=artifacts/ws63-audio/paired-idle-deadline-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 无在线 AP1 时复现看门狗复位

以 `3bfe6668e` 接续，复用 `091c1b710` 的已装机签名镜像。固定 G305／T301 一轮、零无线重试，仍为 320 B／10 ms 加密 PCM、60 ms 缓存、两段名义 30 秒。两板各执行一次正常启动复位，Flash 写入为 0 B。前后分别核对 512 B 应用切片与此前完整读回、CPU 及资源状态。两次启动复位完成后至 UART 观察结束，未连接 AP1 读回或其他在线探针。原控制观测使用同一套时限和判据。

观察 115.046 秒。T301 的 UART 多出一次启动，硬件复位历史从 `0x18` 变为 `0x19`，复位历史只读且在两个外侧快照之间未清除。G305 启动一次，历史保持 `0x18`。该对照证明在线 AP1 不是本故障复现的必要条件。没有采集本轮首次看门狗置位、最后喂狗或置位前 IRQ 驻留，无法判定故障时刻或 AP1 对交付比例的影响。T301 的原媒体代次无法通过完整退场账确认，双向交付率留空。

G305 第一段实际源 29.989933 秒，公开提交 3000、正式回调并消费 1719、补零 1274，正常完成 STOP 并在保留通道上再次 START。第二段实际源 29.990023 秒，公开提交 3000、正式回调并消费 1950、补零 1044。第二段源结束后，原生同步监督于事件 6150 报阶段 3、超时 `-8`，本轮未完成正常 RELEASE。8 条留存正式回调 PCM CRC 独立复算匹配，G305 记录内容错误、重复交付及 ISR 应用回调为零。G305 的 5323 次原生提交全部编程、归还并收集，故障快照中的 credit 为 2，空口结果仍未知。两板最终资源静止且 CPU 运行。T301 的静止结果属于重启后的代次，不能据此认定旧会话正常回收。原质量为 FAIL。

`514ecc085` 的新只读 `--tx-stage-bounds` 计算 STOP 分阶段过窗的可实现范围。上一在线对照中，T301 第一段 1412 次过窗里，选窗为 640～642 次、发布为 770～772 次。第二段 1061 次过窗里，选窗为 468～475 次、发布为 586～593 次。各段范围受该段总数共同约束，不能把两个最大值相加，也不能用于逐票归因。原生 TX 的另一本总账记录 1320 次复制前过窗、45 次发布时过窗。新工具区分这些容量边界和实测的有限截止样本，保留原质量及旧回放字段。无在线对照中断后没有可用于两次完整 STOP 的同代次数据，因此不输出对应的新范围。

1959 项主机工具测试通过，本轮沿用固件，未重新构建 SDK。证据索引 67 项校验通过，独立报告 SHA-256 `354d5c94949d46c0457b02cec48f9d450b639a0b648c99ec0c547f861353702c`。原始 UART 位于 `artifacts/ws63-audio/control-paired-idle-offline-ap1-g305-20261206/`。此次未交换角色、无 IQ 或跨板时钟校准，交付、恢复和长测保持待验证。

```sh
d=artifacts/ws63-audio/paired-idle-offline-ap1-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/review.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### LLCP 空轮询缩短关中断路径

`08e833485` 保留 OPEN／UPDATE 租约期限和父连接存活检查。无故障、ACK 或待处理报文时直接恢复 IRQ。ACK 和故障只在各自分支发布投递记录。接收支路在原临界区内取走有界队列元素，恢复 IRQ 后再初始化解析对象并解码。应用回调仍在原 Host 任务，回调中的代次、opcode、归属和退出清理沿用原契约。

上一组固件的空轮询在判队列为空之前，已清零 176 B 的解码目标和 80 B 的队列副本，并写投递记录。两份新 ELF 的已链接分支在父链存活检查之后直接选到 IRQ 恢复，空队列路径不再执行这些写入。确认函数入口栈仍为 320 B。两侧各比较 99 个 Host 和 243 个 Controller 归档成员，内容一致。对应地址、对比汇编及固件身份在 `artifacts/ws63-audio/llcp-idle-scratch-20261206/build-audit.json`。没有运行时临界区耗时上界，也不能由指令减少量推导看门狗结论。

1,758 项 ASan／UBSan 测试通过，其中 13 项聚焦 LLCP 和父连接。夹具核对了空轮询到期前无回调、恰好到期的故障回调及投递元数据。第一次构建因 `/tmp` 空间不足在链接处失败，日志保留。工作盘重跑成功，保留源码、JUnit 和重现命令。两份 SDK 构建及签名通过。独立对照固定 G305／T301、一轮、两段名义 30 秒、115 秒观察、零无线重试。活动流期间不连接 AP1，保留 320 B／10 ms、60 ms 缓存、无线配置和原验收门槛。

写入范围为两板既有应用区 `[0x230000,0x3e3000)`，写前及写后每端 1,781,760 B 均逐字节匹配。恢复包保留。305 烧录终态成功后，首次 AP1 回读遇到目标复位，应用读取为 0 B。保留首次日志，恢复运行后再次只读完成整区核对。没有重复烧录 305；301 待终态和 CPU 恢复后完成第一次写后回读。两端预检静止后才开始唯一一轮无线对照。

无线观察为 115.085 秒。G305 有两次 UART 启动，计划启动前和退场后的硬件历史分别为 `0x1a` 和 `0x19`，新增 WDT 位。T301 只有一次启动，历史为 `0x1a` 到 `0x18`。相同 G/T 映射下，之前无在线 AP1 的复现发生在 T301，本轮发生在 G305。G305 重启前完整应用计数缺失。本轮没有实时喂狗样本或跨板校准，无法定位 G305 的首次置位、给出两端故障的精确先后，或判定 WDT 风险下降。

T301 第一段实际源跨度 26.160336 秒，公开提交 2611，正式回调和实际消费各 2300，补零 310。四条留存正式回调样本 CRC 均独立匹配，内容错误、重复交付及 ISR 应用回调计数均为零。事件 2631 退出于 `WS63_START_EVENT_MAP`，返回 `AUDIO_E_STALE`。此阶段尚不能区分父时钟引用失鲜和时间线选择中的其他失鲜原因。正常 STOP／START 与 RELEASE 未完成。T301 同一启动的故障退场账证实原生 1773 次提交，1772 次编程及返还，1 次取消，1773 次收集，credit 回到 2，公开及原生池清空。两板最终静止且 CPU 运行，G305 快照属重启后的新启动。原质量 FAIL、角色交换、校准时延和持续交付门槛保留。

`artifacts/ws63-audio/llcp-idle-scratch-20261206/` 包含只读补回读、接续执行入口、写前写后回读和冻结命令。原始 UART 在 `artifacts/ws63-audio/control-llcp-idle-scratch-g305-20261206/`。独立结果 SHA-256 为 `ba9d2fa96c5525ee29e41cb6e7bf29d9b1bad30dc923e60d6abf51dceddaccef`。证据索引 301 项全部匹配，本轮无 IQ。下列命令只读重放。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/llcp-idle-scratch-20261206
python3 "$d/review-pair.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 保留事件图拒绝的首个失败分支

上一轮 T301 的事件 2631 只保留了事件图的最终 `AUDIO_E_STALE`。父时钟引用、时间投影和信道图时间线各有失败出口。`e57b3168b` 在第一次失败时随既有故障快照保存分支、父连接和原生角色、事件号、所用时钟、最后引用及时间线范围。仍在同一 IRQ 排除区使用已经采到的时间值。正常事件不写入拒绝记录；退场后由任务输出 `CHANNEL_MAP_REJECT version=1` 并与 `CHANNEL_MAP_FAULT` 和同一父连接代次的资源退休记录关联。新代次复用槽位时丢弃旧记录。

两份 SDK 均构建和签名通过。290 项媒体及原生配置、Host 的 99 个归档成员、Controller 的 243 个归档成员和加载器均与上一轮一致。两份 ELF 均确认失败记录函数没有附加时钟读取或打印。链接入口栈 `ws63_native_llcp_event_map` 从 144 B 到 160 B，`event_time_locked` 保持 112 B，原生 start callback 保持 208 B。单函数静态栈只描述该入口。主机 1,758 项 ASan／UBSan 和 1,961 项工具测试通过，主机环境关闭 LeakSanitizer。原事件 2631 的历史回放仍为未分类的事件图失鲜。

工具 `64b18f765` 将保留 30 秒源的诊断编译接到既有定点复位采集，要求两端使用带类型的故障回调、关闭自动恢复，并复核两侧同次原生 OPEN READY。冻结 G305／T301 一轮，计划在双方 READY 后约 1 秒由主机请求单次复位 G305，观察窗 80 秒，活动期间无 AP1。该间隔是主机调度和 UART 观察，不能作为无线故障时刻或跨板时钟校准。源的实际运行时间单列。固件及 29 项冻结输入在 `artifacts/ws63-audio/llcp-map-reject-evidence-20261206/plan.json`。

本轮两板各烧录签名应用，写后在 `[0x230000,0x3e3000)` 各整区独立读回 1,781,760 B，含擦除填充。两次正常启动后，双方 READY 的 wire、map 和双向路径相符。主机观察到 READY 后 1.016699 秒请求单次复位 G305，复位命令退出 0。总观察 80.038506 秒，无自动重试。G305 有两次预期控制启动，T301 有一次。两板复位历史均为 `0x1a` 到 `0x18`，退场 CPU 运行且已跟踪资源静止。

T301 在父代次 1、子代次 1 的事件 132 返回 `AUDIO_E_STALE`。首个失败分支为父时钟引用，取样 `7705422 µs`，最后引用 `7604677 µs`，年龄 100745 µs，超过 100000 µs 上限。T 原生有效位仍为 1，记录未置 invalid，已记录和现行父间隔皆为 80 tick。没有进入 remote 投影或 map 选择。这个结论覆盖本次复位诱发的事件。此前自然运行的事件 2631 缺对应分支记录，原因保持未知。

T301 本地源首末生成完成跨度 1.170135 秒，提交 118，正式回调及消费各 88，补零 24。四条留存的 PCM 样本独立复算 CRC 全匹配。内容错误、重复及 ISR 应用回调均为零。底层 75 个 TX 对象中 74 个编程并返回、1 个取消，75 个均安全收集，credit 回到 2，公开池和原生池归零。原双向质量判据保留 FAIL，G305 的被复位流没有同一启动的终态。正常 STOP／再 START／RELEASE、自动恢复、角色交换及校准时延未由本轮验收。

同板 TCXO 从引用拒绝到正式故障任务采样相隔 14.944 ms，到退场报告快照相隔 8.257794 秒。资源样本 1 时媒体池已清空。从该样本到退场控制采样相隔 5.780 秒，之间 UART 留有 34,058 字节和 155 行，原厂断链通知也在此范围。媒体静止检查仍同步输出大段记录；现有证据尚不能拆分原厂断链和 Host 输出分别占用的时间。快照时刻不能作为采样源停止时刻，也不能给出自动恢复完成时间。

独立结果 SHA-256 为 `2baf8c914f10f8f7460f7d218845f1fabae86edcee8a5b36e61a74ece561565d`，索引 282 项通过。原始 UART 在 `artifacts/ws63-audio/control-llcp-map-reject-g305-20261206/`。原始复位、运行终态、SDK 和分析输入均保留。本轮无 IQ。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/llcp-map-reject-evidence-20261206
python3 "$d/review-trial.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 自然运行中拒绝未批准的已生效父图

复用上轮两份已经整区读回的固件。固定 G305／T301 一轮，115.069190 秒观察，各板正常启动一次，Flash 写入 0 B，无注入复位、在线 AP1 或 IQ。前后各板的 512 B 应用身份切片与上一轮整区读回一致。T301 有两次控制启动，复位历史从 `0x18` 到 `0x19`，G305 一次启动、历史仍为 `0x18`。本轮没有跨板校准或在线 WDT 时点，无法确定两板故障的精确先后，也无法确定 T301 看门狗的占用根因。

G305 的事件 4552 在信道图时间线选择阶段返回 `AUDIO_E_STATE`。父引用年龄仅 693 µs，投影后的 remote begin 为 `391699`，已越过第 46 版的生效点 `391680` 共 2375 µs。该版本已排队、预生效、实际生效并保留为 settled，已记录 ACK 累计仍为 45，`approved=0`。前一个事件安装的是第 45 版。用同一固件的实际 `audio_map_select()`、实测 remote begin 和留存末两版重新执行，复现 `-3`。仅在模型中把第 46 版置为已批准才选中 46。重放中早期条目的单调时间和前一个事件跨度采用夹具；正式固件继续拒绝未经批准的图，不放开 ACK 要求。当前还缺第 46 版 ACK 的接收、动作派发和入账中间证据。

G305 第一段源实际 29.989898 秒、提交 3000，正常 STOP 排空三帧并在同一通道再次 START。第二段源实际 15.249809 秒、提交 1526，最终 RELEASE 未完成。两个阶段共收到并消费 2787 帧，补零 1727，八条留存样本的独立 CRC 全部匹配。4263 个原生 TX 对象中 4262 个正常退休、1 个取消，全部收集，credit 回到 2。T301 复位前缺正式终态，最后的资源静止快照来自新启动。两板最终 CPU 运行、资源静止，原双向质量判据继续 FAIL。

原始 UART 在 `artifacts/ws63-audio/control-llcp-map-reject-natural-g305-20261206/`，只读重放在 `artifacts/ws63-audio/llcp-map-reject-natural-20261206/`。索引 221 项通过。独立结果 SHA-256 为 `a7fd3af7ef57f9a1fa9b67e38d5652951cf88bea032605694f0bc57b19238ff8`，选择器重放为 `31398d641333071da530c79b3fe84d0f9793ff567be12228fa2a8c088cf496a3`。本轮沿用装机候选和已验证的工具。自然看门狗、父图 ACK 路径、双向持续交付和恢复仍分别验收。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/llcp-map-reject-natural-20261206
python3 "$d/review-pair.py" | cmp - "$d/independent.json"
python3 "$d/replay-map.py" | cmp - "$d/replay-map.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

#### 区分 native TX 确认、原厂动作执行和父图批准

固定 WS63 Controller 的 `evt_task_gle_acb_event_int_tx_ack_tog` 将满足原厂确认条件的 TXPD 送往 `evt_task_gle_acb_tx_ack_tx_node`。原始 ACK 表中的 `13 00 4b 00 7d 00 0b 00` 把 `0x0013` 映射到父图服务 `0x004b0000 | acb` 的 `0x000b007d`。原厂等待 instant 和 instant 已过状态各有对应 ACK 动作。两条动作都设置服务数据字节 0，后者随后进 `lm_gle_acb_set_map`。第 46 版自然故障只有 `settled=1, approved=0`，缺少上面两个中间边界。证据包含 `abi-event-time-r1/{evt_task_gle_acb.c.obj.asm,evt_task_gle_acb_isr.c.obj.asm,lm_gle_acb_srv_map.c.obj.asm,evt_task_gle_acb_fsm_tbl.c.obj.data}` 和装机 `build-llcp-map-reject-node1-20261206/linked.asm`。

新观测只为当前 G 父连接保留同一版图的一条匹配确认和一条原厂动作进入记录。发送侧在原厂确认入口检查活动父环境、描述符合法范围、原生 TX 节点的 17 B 加 MIC 前长度、刷新后的 instant 及 10 B map。原厂动作侧按当前父环境及真实 service token 匹配。两处均复用现有参考序号，版本替换或 instant 刷新时清理旧记录。额外记录只在选图拒绝后由任务输出 `CHANNEL_MAP_ACK_PATH version=1`。观察到 native TX 确认只说明已有原厂确认路径被执行。现有 ABI 没有这一动作消息的投递结果，不能区分消息未成功入队与后续未执行。若确认无法关联，`unmatched` 单列。没有观察到确认也不能推出无线未发或未被对端接收。

`channel_map_evidence.py` 把这条记录与同一父／子代次和 native 事件的静止退场及选图拒绝关联，分别报告未观察到 native 确认、确认无法关联、已观察到确认但未见动作、动作已进入但图未批准。旧日志和验收规则仍保留。没有加时钟读取或活动流打印，也没有放宽 map 批准、资源退休或正式 PCM 要求。

ASan／UBSan 主机模型 1,758 项通过（LeakSanitizer 关闭），定向分析器测试 20 项通过。首次主机运行有 11 个共享夹具断言漏计了两个新增的原厂转发调用。修正预期后全量重跑通过，首轮输出保留。两份签名 SDK 的 290 项媒体及原生构建参数、99 个 Host 和 243 个 Controller 归档成员、loader 与上一轮一致。实际 ELF 检查确认观察入口先于原厂确认／动作，后续原厂处理保留。构建基线为 `f11a76fdf`，候选清单逐文件保存该次源码差异。G305 和 T301 签名哈希分别为 `0a656da4db2ea3f801ad886378756767f1dd97874196f58d2b4d2295d072330a`、`93d22ee7e4417f6d752c2ade3c68cd2aaa48d981470a7b8dbe222ee01b206218`。源码和命令见 `artifacts/ws63-audio/llcp-map-ack-path-20261206/{build-audit.json,build-pair.py,node1-command.json,node2-command.json}`。主机及构建结果只覆盖候选和观测逻辑，实际父图确认缺口仍须在自然运行中复现。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/llcp-map-ack-path-20261206
python3 "$d/audit-builds.py" | cmp - "$d/build-audit.json"
python3 -m unittest tools/ws63_audio/test_channel_map_evidence.py
```

#### 父图 ACK 候选的自然对照结果

`f24c3b974` 的冻结候选执行 G305／T301 一轮。在 `[0x230000,0x3e3000)` 写前及写后，两板各独立读回 1,781,760 B 并逐字节比对。写后整区 SHA-256 分别为 G305 `f683d51af599c9a68d4237621cd984a6270b451d1363ba2355e3785c0aac3fb4`、T301 `6286f5dacf90513207f9d9128a9ba069aa6fe3733ab56a0bcf0e56863dfb56b7`。两板各正常启动一次，观察 115.178242 秒，活动期间无在线 AP1、注入复位、重试或 IQ。源仍为 320 B／10 ms，缓存、期限、credit 和无线参数沿用对照。

| 方向 | 各段实际生成首末跨度 | 生成 | 正式回调 | 数字消费 | 接收端补零 | 发送端本地期限过期 |
|---|---|---:|---:|---:|---:|---:|
| G305 → T301 | 29.989922／29.990180 秒 | 6000 | 5301（88.35%） | 5300 | 698 | 488 |
| T301 → G305 | 30.039921／30.029990 秒 | 5969 | 4421（74.07%） | 4421 | 1574 | 1408 |

16 个留存正式样本 CRC 全部独立匹配，实板端统计的内容错误、重复及 ISR 应用回调皆为 0。T301 有一帧正式交付后播放过期，另有 48 个公开 RX 无效输入。G305 和 T301 分别有 5511 和 4557 个原生 TX 安全退休并全部收集，状态均为 `UNCONFIRMED`，两端 credit 回到 2，资源静止、CPU 恢复。源周期本地过期与对端交付缺口分别保留，未逐帧关联的余量仍记未知。两板有双向首包见证、两次正常 STOP、同通道再次 START 和最终 RELEASE 的原始记录。严格验收仍为 FAIL，T301 的 `normal_control`、源派发覆盖、preclaim 记录和公开源拒收记录未通过。未验收跨板校准时延。

首事件身份及实际 map 一致，本轮未复现事件图拒绝或看门狗。两板均报告 6038 个 IOB 事件和 60 次 map 切换。每端只留 8 次切换明细，溢出 52；父图时间线只保留最新 4 版并标记截断。完整 live map 证据判据仍为 FAIL／UNKNOWN。没有生成故障专用 `CHANNEL_MAP_ACK_PATH`，此前第 46 版 ACK 的断点待实板复现。双向交付率过低的问题在这一轮已独立复现，下一步继续用同代次的 SELECT／PUBLISH 期限证据拆分 Host 等待和调度预算。

上层工具全量 1,962 项通过。原始 UART 在 `artifacts/ws63-audio/control-llcp-map-ack-natural-g305-20261206/`，冻结配置、两板读回、恢复包和独立校验在 `artifacts/ws63-audio/llcp-map-ack-path-20261206/`。`independent.json` SHA-256 为 `c9267c0b3e204a04d600508c8721326f3d558a6629d02cccc504808774b0ca86`，索引 276 项匹配。之前的自然拒绝和实际选择器重放结果逐字节一致。本轮只覆盖一组 G/T 映射，角色交换、恢复、安全、普通 SLE 及长测继续保留原门槛。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/llcp-map-ack-path-20261206
python3 "$d/review-pair.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

##### 第二段源的 SELECT／PUBLISH 期限复核

从同一轮选定启动的 UART 重放实际适配器领取、选窗时钟和原生提交边界。只使用最终保留的第二段源记录，父代次 1、源代次 2。G305 的 151 个 SELECT 拒绝分为领取时已过窗 21、时钟工作返回已过窗 66、选窗结束已过窗 64。T301 的 294 个 SELECT 拒绝对应 74、39、180 和 1 个未分配窗口的计数差。两端选窗时钟无效和计数饱和均为零。原 PUBLISH 总数分别为 143 和 382。

每端留四条拒绝样本，合计四个 SELECT 超时未进入原生提交。四个 PUBLISH 样本中，G305 ticket 3007、T301 ticket 2994／2996 在原生入口采样时已分别超过截止 714／718／605 µs。这三个样本从选窗时钟到原生入口相隔 916／981／1012 µs。G305 ticket 3011 以 224 µs 余量进入原生提交，最终发布检查超过截止 5 µs。原截止早于这四帧的软件总期限，未发生成功发布。间隔包含适配层工作、调度和抢占，不能直接算作复制或 CPU 耗时，也不能用八条样本外推全部 PUBLISH 分布。

可复现的优先方向是拆分选窗完成到原生调用之间的等待，并同时保留发布检查。沿用原始 320 B／10 ms、窗口、容量及验收。以下重放不访问实板，原 FAIL 不变。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/llcp-map-ack-path-20261206
python3 "$d/review-tx-frontier.py" | cmp - "$d/tx-frontier-recheck.json"
```

##### IOB START 的 PHY 判定与诊断共用实读

续查同轮拒绝成本。G305 票 3007 和 T301 票 2994、2996 的选窗完成到
原生入口之间，`dts_osal_gle_isr`（IRQ47）分别占 525、550、577 µs，均覆盖
该票收集截止。扣除这一个已知区间仍有 391、431、435 µs 未分解墙钟。
G305 票 3011 的最长 IRQ 落在原生提交退出后的返回路径，不能用于解释该票
早先的发布超窗。样本不能给出 IRQ 各分支耗时、全部丢弃归因或可保证的时延界。

PSK4M 成功检查的旧 ELF 在 `phy_matches` 读取八个 SED 半字，在 `observe_phy`
再次读取同一组寄存器以保留诊断。现在每次检查共用同一组实读，保留相同掩码、
同步字比较和故障锁存。原厂 START 前和调用返回后仍各自重新取样；后读回不能用
前一次数据；默认 PHY 仍按自身三个 SED 条件检查。信道图安装及回读、时间窗口、
PCM、缓存、credit 和资源回收策略沿用对照配置。该优化针对可直接核实的重复
工作，尚未量出它在 IRQ47 墙钟中占多少。

模型分别覆盖原厂 START 前已损坏，以及原厂 START 内破坏带宽字段后被返回路径
拦截，并校验失败观测保留对应的原始 SED 值。ASan／UBSan 1759 项、工具 1962 项
通过。首次临时构建和测试的配额失败保留，复核使用项目证据目录和已释放的临时
空间。此处是软件验证，签名构建和实板结果按实际范围另记。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/phy-sample-20261206
python3 "$a/review-irq.py" | cmp - "$a/retained-irq-overlap.json"
python3 tools/ws63_audio/test_host.py phy-sample-host-reproduction --sanitize
```

##### PHY 实板对照在第二段终止

源码 `08f9c33c6`。两份 SDK 均签名成功，实际链接保留原厂 START 前后各一个
PHY 检查。活动 PSK4M 每次检查的 SED 半字读取由 16 次减至 8 次。两份清单
分别有 1280／1282 项哈希匹配。与上轮比较，290 项媒体及原生参数、99 个
Host 和 243 个 Controller 归档成员及顺序、loader 一致。期间提交的原厂
OPEN 观察只编入查询构建，两个候选均无对应链接符号。node1 在提交前打包，
node2 在提交后打包，两个候选的生产改动文件和模型夹具均与 `08f9c33c6` 一致。
签名 SHA-256 为 G305 `6bf85578a9675a844da2df0f32289872db1f2e3954b4944aca76830d228b1e97`，
T301 `42c0014bd33387a86f337c01133225f2cae60d97bcf3eb22a394962d14101766`。

已冻结 G305／T301 一轮，零重试、无故障注入，双向 320 B／10 ms、60 ms 缓存、
原 2 ms Host 门槛和 credit。每端预定两段名义 30 秒，115.067256 秒是 UART
观察窗。两端写前及写后各 1,781,760 B 完整应用匹配，写后整区 SHA-256 为 G305
`016302a528512338c3ce2de5d7279217eefb6ad104187c24e77716ab74b9efff`，T301
`5ef1e64b2bf86305d79ecd0d28c3bcbace4401bf0cc8925cf856cfcb2f9b5c17`。
初次 READY 的 OPEN wire 相同。G305 读回 9,911 次 PHY 检查、0 次不匹配。

| G305 本板统计 | 第一段 | 第二段 |
| --- | ---: | ---: |
| 源实际生成首末跨度 | 29.989953 秒 | 19.240015 秒 |
| 公开 TX 接受 | 3000 | 1925 |
| 正式应用回调并消费 | 2283 | 1467 |
| 补零 | 714 | 451 |

G305 留存的 8 帧 PCM CRC 均独立复算匹配。事件 4954 投影成功，但父图时间线
拒绝，原返回 `-3`。记录的第 51 版 effective instant 为 423920，事件投影起点
423939，比生效点晚 2.375 ms。该版 `tx_seen=0、action=0、approved=0`，当前
只定位到本地原厂确认未被观测，缺少对端收包及 ACK 证据。仍执行原安全阻断。

T301 有两次应用 BOOT，原定一次 nRESET 后出现额外启动，历史位从写后 `0x1a`
变为 `0x19`。此前同一板已匹配过 `0x19` 的看门狗置位证据。本次活动流未插入
AP1，缺少实时报错和看门狗置位前记录。T301 原启动的源时长、正式回调、消费和
退休账记缺失。两板时钟未校准，不能从各自日志判定看门狗与第 51 版 ACK 缺失
的因果或精确先后。G305 的 4721 个已编程 TX 全部安全退休，另取消 1 个未编程
TX，合计收集 4722 条，credit 恢复至 2；空口结果无独立确认。两端最终资源静止、
CPU 运行，T301 的快照来自新启动。

原质量 FAIL 保留。本轮无法量化 PHY 读回复用对 IRQ 墙钟、发布期限或双向交付率
的净影响。未交换角色，未执行 IQ／RF、校准时延、负安全、普通 SLE 或长测。
下一份可区分证据应覆盖原启动的看门狗前进度，以及第 51 版同事务的实际发送／
对端接收／确认边界，保持原父图批准和媒体准入。

原始 UART 在 `artifacts/ws63-audio/control-phy-sample-g305-20261206/`。构建、冻结
计划、读回、资源和独立分析在 `artifacts/ws63-audio/phy-sample-20261206/`。
`independent.json` SHA-256 为 `d6ab5aeeed9cd1cdec400b52261581a6e9a045bfe68d32a0d6864dd73ac75b86`，
证据索引 284／284 项匹配，SHA-256 `8b2173e5deca7e46072ddfe1e0adf28441722612e35f62d279ec9ce94bb78f16`。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/phy-sample-20261206
python3 "$a/audit-builds.py" | cmp - "$a/build-audit.json"
python3 "$a/review-pair.py" | cmp - "$a/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
```

##### 父信道图刷新区分 RAM 队列与 TXPD 载荷

第 51 版的 `refreshed` 累计由 98 增至 100，`acked` 保持 50。旧记录未保存
这两次刷新各经过哪一条路径。实板 ELF 的原厂
`evt_task_gle_acb_tx_refresh_llcp_instant` 先遍历父环境 `+208` 的待编程消息
并传入节点 `+20`，再遍历 `+232` 的 TX 描述符链。后者从节点 `+4` 取
TXPD 索引，按 28 B 步长找描述符，并把 TXPD `+4` 中的 16 位 EM 偏移换成
载荷地址。两条路径经同一 opcode 分发到原厂 map 刷新。
`build-phy-sample-verified-node1-20261206/linked.asm` 的
`0x36068e…0x3606e2` 保留这两个分支。

刷新返回后，适配按原 opcode、活动 EM 范围、程序节点所属 FSM、instant 和
已封存待批准图的 10 字节内容校验。若实际载荷与该图不同，走现有地图故障
入口，阻止子 IOB 使用该记录。原厂动作调用次数、授权来源及父级 ACK 路径不变。
仅当已有时间线成功记录刷新时，才在同一父版本及 instant 上设置来源位。发生
换版或刷新改写 instant 时，清空旧的来源及确认记录。退场前的 IRQ 路径没有新增
时钟读取或打印。退场的 `CHANNEL_MAP_ACK_PATH` 第 2 版的 `refresh_paths`
bit0 表示曾检查待编程 RAM 消息，bit1 表示曾检查 TXPD 指向的 EM 载荷；已匹配
的刷新可以直接返回，所以这两个位不要求字段此次被改写。两者各自保留，均无法
证明射频发射、对端接收或 ACK。第 1 版日志维持原含义和原失败判据。

实际 C 夹具覆盖 RAM 和 EM 两条路径、同 instant 下图内容不同、EM 边界不够
17 B、超出活动分配但在 EM 偏移范围内、换 instant 清旧见证和未批准启动被拒。
ASan／UBSan 1759 项、工具 1963 项通过。实板对照继续使用同一角色映射和既定
320 B／10 ms、缓存、时限及资源门槛。两端取证和原 PHY 对照分开归档。

##### 同配置实板对照完成两段，交付率仍低于门槛

源码 `c4c2fdbc`。两份签名构建从父提交 `f77c7cf4b` 的工作树出发，编入的
7 份组件改动文件逐个匹配本次提交。290 项媒体及原生构建设置、99 个 Host 及
243 个 Controller 归档成员和 loader 与前轮一致。两份清单分别验证 1306／1282
项。G305 签名 SHA-256 为 `8ce0095fabc28903c4c009ea06d5eaa1a04d8a4df4e6184331af299b573941fe`，
T301 为 `46785080a40c8240b3c42bb5317386952c2a4d6328b1471ecb701fd7e6a151f1`。

固定 G305／T301 一轮、零重试、无故障注入。两板应用分区
`[0x230000,0x3e3000)` 写前、写后各 1,781,760 B 逐字节匹配。写后整区 SHA-256
为 G305 `7c6dd78ec1fcff13f8f00091a2a45e38e452fed15f5c55f3f8ce1ebc976bfb29`，
T301 `de06c90a18341d114f48804764532243ba46a1e055bffeb51adcd0a8e50b3de9`。
320 B／10 ms、60 ms 缓存、原无线及期限设置。115.136192 秒是观察窗，发帧时长
按每段实际源首末生成跨度列出。

| 方向 | 各段实际生成跨度 | 生成 | 正式回调及数字消费 | 接收端补零 | 发送端本地过窗 |
| --- | --- | ---: | ---: | ---: | ---: |
| G305 → T301 | 29.989909／29.989960 秒 | 5999 | 5324（88.75%） | 675 | 521 |
| T301 → G305 | 30.010537／30.030012 秒 | 5987 | 4425（73.91%） | 1573 | 1501 |

每板 8 个留存回调样本 CRC 独立复算匹配。两端统计的内容错误、重复交付和
应用 ISR 回调均为 0。T301 有 28 个公开 RX 无效输入。两板都报告两段源完成及
正常 RELEASE。T301 原生终止队列和 ACK 各 1，G305 原生收到终止 1。G305／T301
分别安全退休并收集 5477／4482 个 TX，对空口逐包结果均保持 `UNCONFIRMED`。
两端 credit 恢复至 2，跟踪资源静止，CPU 在运行。

两板 READY wire 一致，各有 6040 个 IOB 事件、58 次图切换、0 次 map fault。
每板保留 8 条切换明细，溢出 50，完整 live map 证据仍缺失。两板各一次计划启动，
复位历史从 `0x1a` 到 `0x18`，本轮未见额外启动。没有产生拒绝后的 v2 输出，
故仍无法判别上一轮第 51 版缺失的实际发送和对端确认，也无法把没有复现归因于
本次校验。原 periodic chain、live map 和总体质量判据继续为 FAIL。

同板第二段的适配器领取已迟、取钟返回已迟、最终选窗已迟三项，G305 分别为
24／16／57，T301 为 90／140／168。八个保留拒绝样本中五个发布拒绝都在进入原生
提交前已过收集截止，其中四个有可配对的外层 IRQ 记录，和这段等待重叠
489～536 µs。另一个样本超出成本观测的有界范围。此处是本地墙钟和拒绝边界，
未评估纯 CPU 成本、端到端时延或空口丢包。后续继续优先分解 T 侧取钟及发布前
等待，按同一门槛验证持续供给。

本轮只覆盖一个角色映射，未采 IQ，CRC 解码及唯一 RF 关联包各 0。校准时延、
交换角色、负安全、自动恢复、普通 SLE 和长测仍待验。原始 UART 与原判据在
`artifacts/ws63-audio/control-map-refresh-path-g305-20261206/`，冻结计划、构建、
读回和独立报告在 `artifacts/ws63-audio/map-refresh-path-20261206/`。
独立报告 SHA-256 为 `f32e24298a3effec161d1e3a540914e1f73fa4b4f6dcd9dbc99d876d1eb4006a`，
索引 277／277 项匹配，SHA-256 `237d42b67fcbe602bf8b34433fb675e6d950126fa9b79ae012d5f65df3aba093`。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/map-refresh-path-20261206
python3 "$a/audit-builds.py" | cmp - "$a/build-audit.json"
python3 "$a/review-pair.py" | cmp - "$a/independent.json"
python3 "$a/review-deadline.py" | cmp - "$a/deadline-recheck.json"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
```

##### 单 PDU 收件只保留发布所需的窗口字段

上一轮 T301 第二段有 140 次取钟返回已晚、168 次最终选窗已晚。留存的发布
拒绝已经在进入原生提交前过窗。这个优化针对热点内已确认的额外复制，早于它
发生的等待与 IRQ 重叠需要继续独立观察。

`ws63_tx_input_freeze()` 原先在元数据锁内复制完整 48 B 收件窗口，再另存收件
结束时刻。现改为在原锁内校验收件两端，只把通过的目标计数、窗口边界及收件
结束时刻保存在私有提交结构中。释放锁后的提交仍复核所有者、安全、目标计数、
时限和资源。双 PDU 收集窗口、发布期限、源调度、缓存、时隙和 credit 沿用
上一轮设置。

实际 C 的 ASan／UBSan 全套 1759 项通过，运行时的时钟、EM 和底层回收由夹具
提供。最终新增夹具单独通过，覆盖第一把锁放开后改写调用者的窗口描述、原目标
随取消完成归还、恰在开窗时开始收件的拒绝，以及收件结束越过截止时刻的拒绝。
错误路径不写 EM。Python 工具 1963 项通过。

两份 SDK 签名构建均通过。对比 `c4c2fdbc` 的两份候选，只改变一份编入固件的
组件源码，290 项媒体／原生配置、99 个 Host 与 243 个 Controller 成员及 loader
一致。两份 ELF 的 `ws63_tx_input_freeze` 各少一处 `__wrap_memcpy` 调用，
`submit_input` 的入口栈帧从 192 B 减为 176 B，校验和发布函数的入口帧维持原值。
这些是链接指令结果，尚无周期数或实板交付改善结论。两份构建的清单分别保留
实际冻结的测试文件版本，最终夹具未编入固件。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/tx-window-snapshot-20261206
python3 "$a/audit-builds.py" | cmp - "$a/build-audit.json"
python3 tools/ws63_audio/test_host.py tx-window-snapshot-replay --sanitize
```

##### 单 PDU 收件候选的实板对照遇到看门狗复位

`3a83c17fc` 固定 G305／T301 一轮、零重试，320 B／10 ms、60 ms 缓存和原收件
时限。两份应用签名 SHA-256 为 G305 `90aae94e…`、T301 `924b8b15…`。写前及
写后分别从每块板完整回读 `[0x230000,0x3e3000)` 的 1,781,760 B，与各自期望
逐字节一致。两份构建清单的 1283／1282 项均匹配。两端 READY 的 OPEN wire 一致。

115.061 s 是观察窗。G305 唯一可证的源段跨度为 19.360084 s，共生成 1936 帧。
G305 的正式应用收到了对端 979 帧，全部由数字 sink 消费，另计 951 次补零。
四条保留的正式回调按对应源序号独立复算 CRC 均匹配。T301 有两次启动，复位
历史 `0x1a → 0x19`，新增看门狗历史位。T301 原流缺完整回调、消费、源时长和
退休记录。G305 只有计划内启动，历史 `0x1a → 0x18`。本轮缺少实时喂狗记录、
首次看门狗置位及双板时钟校准，无法确定两端故障先后或因果。两方向完整对照
数为零，单 PDU 复制优化的实板效果未获确认，原质量判据为 FAIL。

G305 在事件 1952 的时间线校验拒绝第 19 版父连接图。该版记录已到生效阶段，
累计批准确认仍为 18。v2 故障记录在本次所选 instant 只见 EM 内 TXPD 载荷刷新
见证（`refresh_paths=2`），无匹配或不匹配的确认探针及 ACK 动作入口。该记录
限于当前版及 instant，仍缺该描述符实际发送、确认来源以及对端收到本版图的
证据。保留信道图准入。G305 有收件开始超窗 8、取钟返回超窗 6 和选窗完成超窗
11。三条发布拒绝样本中两条进入原生入口时已过窗，另一次在发布区间跨窗。这些
是同板墙钟边界，不能作为空口丢包率。

G305 的 1814 个原生 TX 全部安全退休并被取走，credit 回到 2，结果保留
`UNCONFIRMED`。G305 故障清退将子链路、TXPD、缓冲、父连接和队列归零。两板
最终外侧快照均资源静止、CPU 运行。T301 复位前的资源退休及正常双端 STOP／
RELEASE 无通过证据。本轮未注入复位、未在活动流做 AP1 读取或采 IQ，RF 解码
及唯一关联均为 0。交换角色、恢复、安全、普通 SLE、校准时延及长测继续未验收。

原始 UART 和原判据见 `artifacts/ws63-audio/control-tx-window-snapshot-g305-20261206/`。
候选、计划、前任恢复包、读回和独立分析见 `artifacts/ws63-audio/tx-window-snapshot-20261206/`。
`independent.json` SHA-256 为 `9c5a4aaf8f9bd50fbdd8584c5e923b057420263fce92a51ecfdb912b399d662b`。
证据索引 287／287 项匹配，SHA-256 `46649da24d56c5b75af3ce14fc1ed025bcbdcfff7e90bacced7e6812e4c2dc07`。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/tx-window-snapshot-20261206
python3 "$a/review-pair.py" | cmp - "$a/independent.json"
python3 "$a/review-deadline.py" | cmp - "$a/deadline-recheck.json"
python3 "$a/compare-attempts.py" | cmp - "$a/comparison.json"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
```

##### 在拒绝未获批准的父连接图时读取待确认 TXPD

第 19 版实板记录已证明它的 EM 载荷曾经过刷新。此前零确认计数只能证明在该
版和 instant 没有看到确认路径入口。前轮两份实际 ELF 的
`evt_task_gle_acb_event_int_tx_ack_tog` 在父环境 `+232` 取编程链表头，按节点
`+4` 的索引读取 28 B TXPD。它测试 TXPD `+0x0a` 的 bit 7，再弹出链表头、
调用确认入口及释放。另一路 `evt_task_gle_acb_free_tx_prog_queue` 在清退时弹出
节点，软件主动置同一位再释放，未经过确认入口。`evt_task_gle_acb_prog_update_sed`
可以越过已置此位的旧节点寻找下一个待编程位置。原始位、确认入口和最终释放
分别描述三个阶段。

新快照只在 G 端因未获批准的图发生时间线拒绝时执行。沿用原有 IRQ 临界区，
最多读编程链表 16 个节点。节点地址须位于该 ROM 及链接镜像对应的 16 B 节点池，
索引必须与指针一致，重复节点或无效边界立即停止。通过 TXPD `+4` 指向的合法
260 B 公共 TX 块比对 opcode、实际图 10 B 和 instant。首节点状态、匹配位置、
索引、EM 偏移和原始半字 `+0x08／+0x0a` 保存在已有故障记录，随退休日志输出。
扫描上限、失效布局、无匹配及多个匹配分开报告。无匹配仅说明当前编程链表中没有
该图的可识别节点。原准入、确认、清退和载荷维持原路径，快照不读取密钥。

ROM SHA-256 `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
固定 Controller 库 SHA-256 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
证据目录 `artifacts/ws63-audio/map-txpd-snapshot-20261206/`。同目录 ROM 片段
分别核对 `0x13834a..0x138404` 的节点初始化和 `0x138226..0x138250` 的公共 TX
偏移。`hw_em_tx_desc_get_txpd_node` 对应两份实际链接镜像中的
`g_em_txpd_env + 12`，剩余 400 B 对应 25 个节点。运行时布局超出该预算时输出
无效记录。该只读快照和 Python 分类均不授予图批准，也不更改正式验收判据。

主机 C 的 1759 项 ASan／UBSan 测试通过，覆盖队列归属、匹配范围、原始状态、
空链表、循环、扫描上限及退休输出。底层队列和 EM 由夹具提供。首次构建遇到
`/tmp` 配额，原失败日志保留，仓库盘重跑通过。Python 工具 1964 项通过。
两份 SDK 构建复用 290 项相同配置、99 个 Host 与 243 个 Controller 归档成员。
两份链接镜像的热路径选图函数入口栈帧保持 160 B，冷读取函数入口栈帧为 48 B。
这两个入口值不代表全调用链上界。两板短测仍用固定 G305／T301，沿用前轮周期、
缓存、时限、credit 及无线参数。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/map-txpd-snapshot-20261206
sha256sum -c "$a/abi-inputs.sha256"
python3 "$a/audit-builds.py" | cmp - "$a/build-audit.json"
python3 tools/ws63_audio/test_host.py map-txpd-snapshot-host-replay --sanitize
```

##### 实板证实待确认的第 16 版父图仍在编程队首

源码 `944fccc4c`。两份签名 SHA-256 为 G305
`95f6098a942c0e5fe3292dc150af1b232950f35f3395139cb04833c6d3520321`，T301
`16d1c51608b5a5cc3f6ef50c2d431565dd0ffd555ead928310c75fafb885081c`。
两份清单分别验证 1306／1282 项。原应用和新应用在两板均完整回读
`[0x230000,0x3e3000)` 的 1,781,760 B，逐字节匹配各自预期。固定 G305／T301
一轮、零重试，参数与前一轮相同，两端 READY 的 OPEN wire 相同。

G305 事件 1553 的时间线拒绝报告同一父代次下的第 16 版图。effective instant 为
151920，本板投影的事件起点为 151939。父图历史已记录生效动作，`acked=15`、
`approved=0`。v2 仍只有 `refresh_paths=2`，原确认及 ACK 动作入口均未观察到。
新快照完整遍历当时唯一节点，匹配的描述符就在队首，TXPD 索引 18、载荷 EM
偏移 11400（`0x2c88`）、原始 `+0x08=0x0034`、`+0x0a=0x0808`。
`+0x0a` 的 bit 7 为零。这说明在拒绝边界，所见描述符仍处于原厂编程队列，
当时未满足原厂确认分支的状态条件。该版图的实际发射、对端接收、重发／反馈及
未到确认条件的原因仍未知。后续在原门槛下关联实际 ACB SED 发送指针、该 TXPD
的编程与事件返回，并核对对端监督状态。

115.070611 秒为观察窗。G305 唯一可证的源段跨度 15.369991 秒，生成 1538 帧。
其正式回调收到对端 923 帧，实际消费 923 帧，另计 607 次补零。四条留存正式
回调的 CRC 独立复算均匹配。T301 有两次启动，复位历史 `0x1a → 0x19`，新增
看门狗位，原流缺完整对账。G305 正常只启动一次，历史 `0x1a → 0x18`。无跨板
时钟校准或本轮实时喂狗记录，故障先后及因果仍未知。两方向完整交付率留空。

G305 的 1482 个已编程 TX 均返回，另有 1 个由原生队列接受后在编程前取消，1483 个均安全收集，
credit 还原为 2。G305 故障清退收回父链和媒体资源，两板最后均资源静止、CPU
运行。T301 旧代次完整清退及双端正常 STOP／RELEASE 均未验收。原判 FAIL。
本轮无故障注入、在线 AP1 或 IQ，RF 解码及唯一关联均为 0。

原始 UART 与判据见 `artifacts/ws63-audio/control-map-txpd-snapshot-g305-20261206/`。
构建、计划、回读和独立判读见 `artifacts/ws63-audio/map-txpd-snapshot-20261206/`。
`independent.json` SHA-256 为 `c0d777c5c687671bc0bd515cf19193cc7bb2cc485d60082d2e200ff81008bef3`。
索引 286／286 项匹配，SHA-256 `dead05021d19f71a901c96dc9abd7e97b10e30952a0514610969bf2019c3a451`。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/map-txpd-snapshot-20261206
python3 "$a/review-pair.py" | cmp - "$a/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
```

##### 关联父连接发送指针与已接受的 ACB 事件返回

上一轮未批准的第 16 版图在队首时 `TXPD+0x0a=0x0808`。原厂
`evt_task_gle_acb_tx_refresh_llcp_instant` 先检查 LLCP 类型，再对
`TXPD+0x0a` 做 `& 0x88`。bit 3 或 bit 7 置位均跳过这个节点的 instant 刷新。
上一轮的原始状态命中 bit 3。该分支能说明当时此描述符已不符合刷新条件，
bit 3 的硬件名称、实际发射及反馈继续未知。

在同一对链接 ELF，`evt_task_gle_acb_prog_update_sed` 将首个 bit 7 未置位的
描述符 EM 偏移写进 ACB SED `+22`。具备正常返回的 `evt_task_gle_acb_evt_cbk`
依次调用既有时钟观察入口、TX 确认处理、TX 编程和 instant 刷新。ACB 的
原始 `env+116` 同时被开始、正常返回和异常回调写入，故单独保存它的原值；
只有原时钟观察入口接受的返回会增加同一代次的 reference sequence。

本次在成功的 EM 刷新和原有拒绝点各保留一次读数。SED 指针落在经检查的
ACB TXPD 区才读取其载荷偏移和原始状态。拒绝点还保留完整匹配描述符的偏移，
按父代次、图版、instant、事件和载荷关联两点。新的图版或 instant 使旧见证
失效。reference 差值只统计两点之间通过既有校验的正常 ACB 观测。没有新增
逐事件钩子、锁、空口修改或调度门槛变化。诊断随故障清退日志输出。

主机 1759 项 ASan／UBSan、Python 工具 1965 项和两份 SDK 链接均通过。新测试
覆盖 SED 和 TXPD 边界、指针与载荷不匹配、状态原值、instant 失效和 16 位事件
编号回绕。旧实板 FAIL 由新版工具重放，结果逐字节一致。290 项媒体配置及两份
原厂有序归档成员与前轮一致；选图函数入口栈帧仍为 160 B，新读取入口为 32 B。
同一 G305／T301 对照保持 320 B／10 ms、原缓存、期限及无线参数。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/map-tx-cursor-20261206
python3 "$a/audit-builds.py" | cmp - "$a/build-audit.json"
python3 tools/ws63_audio/test_host.py map-tx-cursor-host-replay --sanitize
```

##### 实板关联第 28 版父图的发送指针和正常 ACB 返回

源码 `29d444873`。G305 签名 SHA-256
`c97e005342cf42b5019297d494440ddb5110e4e50d4667590d9a97b861eba847`，T301
`24922877a5f88ab869370c08b5215e78a5cd2c613bece6e951e2cf1296ba193b`。
两份清单分别复核 1306／1282 项。固定 G305／T301 一轮、零重试，320 B／10 ms
及原缓存、交付门槛、credit 和无线时隙。两端前任和新应用各完整回读应用区
`[0x230000,0x3e3000)` 的 1,781,760 B，逐字节匹配各自预期。两端 READY 的 OPEN
wire 相同。

G305 在 IOB 事件 2752 拒绝使用第 28 版父图。父参考年龄 664 µs，拒绝时本板
投影的 remote begin 为 247779，已过该版图的 effective instant 247760 共
2375 µs。图已执行本地生效动作，`acked=27`、`approved=0`。相同图版、instant
及载荷的原厂确认入口和 ACK 动作入口均未观察到。

| 观测项 | EM 刷新 | 时间线拒绝 |
| --- | ---: | ---: |
| SED +22 指向的描述符 EM 偏移 | 0x1f30 | 0x1f30 |
| 描述符载荷 EM 偏移 | 0x2468 | 0x2468 |
| TXPD +0x0a 原值 | 0x0000 | 0x0808 |
| ACB 原始 env+116 | 2900 | 2907 |
| 已接受的正常 ACB reference sequence | 2894 | 2902 |
| 该 reference 的返回事件号 | 2899 | 2907 |

拒绝时编程链表中只有该匹配项，TXPD 索引 14、`+0x08=0x0039`。SED 引用同一
描述符及载荷，两个采样之间正常 ACB 观测增加 8 次。该描述符在拒绝时已命中
原厂刷新函数的 bit 3 跳过条件，bit 7 仍为零。这将本轮问题收窄到 SED 已选择
但未观察到确认的路径。两个采样无法证明期间每个事件均尝试发送该描述符。
实际发射、对端收到的图报文、当次反馈、bit 3 的硬件含义仍未知。现有安全阻断
保留，下一步应优先取得同次图更新的 T 端接收和 G 端原厂反馈证据。

115.065605 秒为观察窗。G305 唯一可证的源段跨度 27.359968 秒，生成 2737 帧，
正式回调收到 2174 帧并实际消费 2174 帧，另计补零 556 次。四条留存正式回调的
PCM CRC 独立复算匹配。T301 串口记录两次启动，复位历史 `0x1a → 0x19`，新增
看门狗位，原代次账目缺失。G305 仅一次启动，历史 `0x1a → 0x18`。两板时钟
未校准，故障的跨板先后与因果未确定，双方向完整交付率留空。

G305 原生接受 2645 项，2644 项已编程并全部返回，1 项编程前取消，2645 项均
安全收集，credit 恢复为 2。G305 走故障清退，两板最终资源静止、CPU 运行。
T301 原代次的完整清退及两端正常 STOP／再 START／RELEASE 未验收，原判 FAIL。
本轮无故障注入、在线 AP1 或 IQ，RF CRC 解码及唯一关联均为 0。

原始 UART 与原判见 `artifacts/ws63-audio/control-map-tx-cursor-g305-20261206/`。
计划、固件回读和独立判读在 `artifacts/ws63-audio/map-tx-cursor-20261206/`。
`independent.json` SHA-256 为 `bde2de13d5cc803b8ba5b33a87732a35fd6ea16ff5652b0a18d7692ccb7a97b5`。
索引 279／279 项匹配，SHA-256 `b0e988722cb912cd9d9370e1e63e56041e7dfbc8b9c377bc341a268527bd5acb`。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/map-tx-cursor-20261206
python3 "$a/review-pair.py" | cmp - "$a/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
```

##### T 端收图、LM 派发与时间线生效见证

候选复用 G305 的原装机固件，只为 T301 构建新增见证的同配置候选。原厂接收
从 72 B RX 描述符取 EM 地址和长度，先调用既有 `evt_task_gle_acb_recv_llcp`
入口。16 位 opcode `0x0013` 的固定 17 B PDU 在原厂安全、角色及长度检查之前
可以取样。这里的正证据只表示到达 Controller 入口。原厂检查之后复制此 PDU
并通过现有 FSM 投递 `0x60013`，LM action 在消息 +20 取得相同 PDU。

原厂 LM action 会清除 map 第 0 字节 bit 0、第 2 字节 bit 6 和第 9 字节的
高两位，再决定拒绝、延后、调度或立即生效。因此分别保存入口原始图、action
调用当时的图，以及经过既有时间线校验且 settled 的图。延后的消息再次进入
action 时可能已经规范化。不能把 action 返回 0 等同于生效，也不能把本地
settled 记录当成硬件安装读回。

每个既有父槽保存最近 8 条版本化取证，合计 520 B。条目包含序号、父代次、ACB、
父引用序号及其事件号、effective instant 和完整 10 B 图。两次发布栅栏之间持有
原有 IRQ 排除，仅在这三处写入。没有新时钟读取、日志、分配、ISR 应用回调和
信道图决策变化。两个本地代次号只在各自节点内解释。跨板按同轮真实父连接和完整
图及 effective instant 关联。必要时仅对 LM 图使用已核对的原厂掩码。

为了保留看门狗前证据，复用 `watchdog_progress.py --parent-map-rx`，两端 nRESET
进程结束后才为 T301 启动 AP1 只读采样。每 250 ms 读取发布序号，变化才读取固定
槽位并复核序号。落盘 RAW 同时记录可见的覆写、缺样、重启和跨读不一致。正在运行的
AP1 可能影响总线，单独标明这轮条件。G305 不运行在线 AP1，原验收不变。

磁盘构建的 1759 项 C ASan／UBSan 测试通过。首次 `/tmp` 编译遇到配额，
留存失败日志。补齐本地 SDR 模块搜索路径后，1969 项 Python 工具测试通过。
T301 新 SDK 清单 1306 项核对通过，与前轮的 290 项媒体配置及 99／243 个原厂
归档成员一致。三处见证入口的栈帧仍为 80／64／128 B，新增记录函数入口 32 B。
T301 签名 SHA-256 为
`877d47659129f83695829f5c50ebbc94041557216ee382d739eda9d37fa4112f`。
对齐后的应用写入上界为 `0x3e4000`。只读核对 T301 分区表原值和新增扇区，
两次读回均与原备份一致，范围在应用分区 `[0x230000,0x470000)` 内。

构建身份、双读及只读复现命令留在
`artifacts/ws63-audio/map-rx-boundaries-20261206/`。这些结果覆盖编译、模型与
实板写前检查，运行期收图与原 PCM 验收分别保留。

##### G305 第 18 版未出现在 T301 本机 LLCP 入口

固定 G305／T301 一轮、零重试、无注入。G305 沿用 `29d444873` 对应签名，
应用写入次数为 0，写前回读 1,781,760 B。T301 使用 `8cafe8e65` 对应签名，
仅写入已核对范围 `[0x230000,0x3e4000)`，备份和写后分别完整读回 1,785,856 B。
签名、填充及原应用比对通过，备用恢复包留档。两板均以正常协商 READY，
OPEN wire 一致，320 B／10 ms、60 ms 缓存、本地交付门槛、credit 和时隙均沿用。

G305 在 IOB 事件 1651 因第 18 版父图未批准退出。图 `feffbf1f00f0ffffff3f`、
effective instant `160240`。拒绝时的 remote begin 为 `160259`。G305 两次
读到 ACB SED `+22=0x1fd8`，选中同一载荷 EM 偏移 `0x2468`。其 TXPD
`+0x0a` 从 `0x0000` 变为 `0x0808`，两点之间有 8 次被接受的 ACB 正常
返回，原厂 TX 确认和 ACK action 均无匹配。本轮仍执行原图选择和安全阻断。

在 T301 同一轮已鉴权的本地父代次 1、ACB 0，保存了 17 个 ingress、17 个
LM action、17 个 settled 记录。G305 留存的第 15、16、17 版分别用完整
10 B 图和 effective instant 在 T301 各找到了三个阶段的唯一匹配。第 18 版
在这三个软件边界均无匹配。T301 AP1 取得 359 个 watchdog 样本，见证序列
没有覆写、缺项或读裂。第 126 个 watchdog 采样在复位边界读失败，因此整个
watchdog 采样退出 1。没有匹配将本轮的排查范围缩到 T301 Controller LLCP 入口
之前，或 G305 发送及对端收到的实际内容。射频、同步或较早 RX 描述符的过滤
依然缺证据；这轮没有据此判断未发、空口丢包或 MIC 错误。

T301 watchdog 样本 68 仍为 `raw/masked=0/0`，样本 69 读到 `1/1`。
按本地 RTC 名义频率 32768 Hz，两次读完距最后一次 Idle 喂狗分别为
14.303467 和 14.562225 秒。其间 Host 退出数从 3313 增至 3352，随后
保持至样本 125。样本 127 同时记录 RTC 回退和历史位由 `0x18` 变 `0x19`，
与 T301 串口第二次启动相符。这证明本轮 Idle 喂狗停滞期间 Host 曾继续完成
工作。未识别占用 CPU 的完整任务和 IRQ 份额，亦无跨板时钟校准证明故障先后。
在线 AP1 条件单列，不与无调试器样本混作同一负载。

UART 观察窗为 115.013442 秒。G305 唯一可证的源跨度 16.370027 秒，生成
1638 帧，收到并消费 964 帧，另补零 666 次，四条正式回调样本的 PCM CRC
独立复算匹配。原生接受 1604 项，1603 项编程并返回，1 项在编程前取消，
1604 项安全回收，credit 恢复为 2。T301 缺原代次正式交付、消费和资源账；
两板最终资源静止且 CPU 运行。原判 FAIL，双向持续交付和正常 STOP／再 START／
RELEASE 仍待验收。未使用 309／E310，RF CRC 解码及唯一关联包数均为 0。

下一判别边界是 T301 在原厂 ACB RX 描述符处理中的接收和丢弃条件，同时保留
原 watchdog 调度证据，分别追踪丢图与 Idle 停滞。不得以本轮对端未见图为由
放宽 runtime map 批准门槛。

原始 UART 在 `artifacts/ws63-audio/control-map-rx-boundaries-g305-20261206/`，
运行命令、签名／回读、在线原始 AP1 和独立复判在
`artifacts/ws63-audio/map-rx-boundaries-20261206/`。复判 SHA-256
`fbb6e58748bb28536b7a77e5fb81cedc981df332e27b535c07e7a9ac5fad6675`。
证据索引 274／274 项通过，SHA-256
`ddbdc6bb594ac5d6c28d0c394b1a52d16b40e118b6f12a516f20b224bcb011d2`。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio/map-rx-boundaries-20261206
python3 "$a/review-pair.py" | cmp - "$a/independent.json"
python3 "$a/audit-build.py" | cmp - "$a/build-audit.json"
python3 tools/ws63_audio/verify_evidence.py index "$a/evidence-index.json"
```

##### 核对 T301 父连接在 LLCP 之前的原厂 RX 批次

同版 Controller 有两处真实来路。ACB 正常返回把 SED +85 的接收量减去
env +47 已处理量，余数非零才进入 `evt_task_gle_acb_recv_data_isr`。原生 RX
通知直接使用 SED +4 的高 4 位，并在返回后增加 env +47。两处均先更新
env +116 的原始父事件编号。这个字段可能由其他事件路径写入，须与本机
reference sequence 分开，不能直接与另一板本地事件编号等同。

批次逐个调用 `evt_task_gle_acb_process_rx_desc_isr`。链接指令显示：
RXPD +2 的 bit 0 命中即增加 env +138 并释放；否则原厂在
`(status & 0x3b3f) != 0` 时进入错误分支，经原厂错误处理增加 env +142
并释放；其余增加 env +136，再按实际长度决定交给内容处理还是直接释放。
内容处理的类型 3 才进入 LLCP。原厂长度取 RXPD +26 的高 11 位，在已启用
RX MIC 且原值非零时扣 4。计数发生在该长度检查之前。

诊断在 T 端绑定的父连接上读取上述三个 16 位计数在一次原厂接收批次前后的
差值。只有父连接代次、对象和 env 事件仍匹配才发布。计数按 16 位回绕计算，
若分类之和与实际批次参数不符，整个批次归入 unclassified。保留批次累计和
最近一批的原始差值，合计 120 B，不读取载荷、不额外遍历 RXPD、不改长度、
分支、清退或 ACK。原厂函数在原上下文每次调用一次。零个描述符的事件可能
没有批次，因此该记录只观测真实批次。错误掩码不能说明具体 CRC、MIC 或同步
原因。启用 AP1 时，同一进程读取这份累计记录、已有收图见证及 IRQ 驻留。

T301 SDK 签名 SHA-256
`5cfa9104f2a5a4c373de678cdf351eef051149d421265ac42dfbbf63a9365aff`。
主机 ASan／UBSan 1759 项、工具 1970 项测试、SDK 清单 1308 项均通过。
290 项媒体配置与上一轮一致，加载器和 Host 归档保持一致。Controller 归档
243 个成员中只给原厂 ACB ISR 目标文件加入别名并弱化相应定义，目标文件各
section 内容一致。最终 ELF 的两条原厂调用均到诊断入口，然后执行原函数；
诊断入口初始栈帧 80 B。G305 继续装用上轮应用。T301 仍在已核对的应用
擦除边界 `[0x230000,0x3e4000)` 内。

```sh
d=artifacts/ws63-audio/acb-rx-batches-20261206
PYTHONPATH=tools/ws63_audio python3 "$d/audit-build.py" | cmp - "$d/build-audit.json"
python3 tools/ws63_audio/test_host.py acb-rx-batches-host-replay --sanitize
```

##### 第 17 版失败前的 T301 描述符分支与 Idle 停滞

源码 `5d01f96e`，固定 G305／T301 一轮，零重试、无注入。G305 保留原
固件，写前回读 1,781,760 B。仅 T301 重新烧录，旧应用备份和新签名应用
各完整回读 1,785,856 B，一致。OPEN wire 相同，媒体及图批准门槛沿用。

G305 在 IOB 事件 1551 拒绝第 17 版父图 `0430000000000000803f`，
effective instant 151840，对应拒绝时的 remote begin 151859。队首 TXPD
索引 19，SED +22 两次均为 `0x1fbc`、载荷偏移 `0x2364`，
TXPD +0x0a 从 `0x0000` 到 `0x0808`，两次取证间接受 8 次正常
ACB 返回，无匹配原厂确认和 ACK 动作。

同轮 T301 已鉴权父代次 1、ACB 0 的日志保存了 16 次 ingress、LM action
和 settled。按图完整字节和 instant，与 G305 留存的第 14～16 版分别匹配，
第 17 版三个边界均无匹配。T301 在该启动共取得 28 个一致的批次累计快照，
33 次读期间序号变化单列。累计守恒，最后一个快照包含 1672 个描述符，
1605 通过状态检查、67 命中 bit 0 提前释放、错误掩码及 unclassified 均为
0。最后一次 settled 之后，从样本 63 到 66 增加 68 个通过状态检查的描述符，
两类丢弃计数不增长。原生批次事件编号从 1610 推进至 1678。
样本 67～121 的 55 次观测持续见同一批次发布序号，样本 122 复位边界读缺。

这说明 T301 在最后成功更新后仍处理了一段 ACB 接收批次，本轮累计没有证据
把丢图归到两个原厂状态丢弃分支。尚未逐个区分通过状态检查的描述符中有多少
为零长度或非 LLCP 类型，也无法指认哪些对应 G305 发送机会。当前要区分
G 端实际发射／重发和 T 端是否得到可解析的 LLCP 内容。没有 IQ 样本、对端
反馈或跨板校准，不能把两端本地事件编号直接相减。

T301 的 WDT 样本 65 为 raw/masked 0/0，样本 66 首见 1/1，分别距最后一次
Idle 喂狗 14.410217 和 14.676270 秒（本板 RTC 标称 32768 Hz）。
同期 Host 退出计数从 2817 到 2836。置位前的同一 Idle 停滞窗口，13 个
有效 IRQ 发布样本覆盖 13.139587 秒（标称），记录外层 handler 驻留
3.282206 秒，占 24.98%，其余时间未按任务或 IRQ 归因。其中 GLE
2.661050 秒、timer1 0.365876 秒、其他 0.255280 秒，账本错误差为零。
样本 123 同时见 RTC 回退和 WDT 历史 `0x18→0x19`，与第二次 UART 启动一致。
此读法分离了 handler 已记账时间，未测 Host 自身 CPU 上界，也未证明
看门狗与丢图的跨板先后或因果。

115.204614 秒为观察窗。G305 唯一可证的源跨度为 15.369980 秒，生成
1538 帧，正式收到并消费 1137 帧，另补零 393 次，四条正式回调的 PCM CRC
复算匹配。G305 安全回收原生接受的 1472 项，1471 项已编程并返回、1 项
编程前取消，credit 恢复至 2。T301 重启，原代次正式回调及资源账缺失。
两板最终资源静止且 CPU 运行。原判 FAIL，正常 STOP／再 START／RELEASE
未验收。309／E310 未参与，RF CRC 解码和唯一关联均为 0。

原始 UART、构建、回读、AP1 及复判在
`artifacts/ws63-audio/control-acb-rx-batches-g305-20261206/` 和
`artifacts/ws63-audio/acb-rx-batches-20261206/`。复判 SHA-256
`cc77d69f1b5038f11ff3dcc01e56c76554e373dc6c9f83db8e2f6990c7bd1cc3`；
258 项证据通过索引复核，索引 SHA-256
`0a71c7a5da1e24d35a95117d676b0c7acc08b2fd1b7edfb28c634e1d59acc727`。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/acb-rx-batches-20261206
python3 "$d/review-pair.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

##### 由同一 Host 工作槽承接 Host 专用定时器通知

上一轮 G305 记录 5094 次两类定时器通知及 9282 次已占槽时的工作合并。
这些累计值不能直接推导其中多少次是 Host 定时器唤醒。实际源码中，独立
源定时器、Host 专用定时器和共享唤醒均调用相同的即时事件写入；执行入口
还会把该理由保留为下一次生产者预约的源期限。当前只隔离 Host 专用定时器
这一支，原 320 B／10 ms、60 ms、图审批、安全及正式交付条件均沿用。

`--pcm-host-deadline-defer` 在分离定时器和既有队列唤醒策略下，使用原
`carries_source` 读取值选路。独立或共享源期限继续走原入口。Host 专用
期限使用独立理由位。如果现有工作槽已经排队或正在执行，且没有可做的源准备，
沿用现有通知延后机制。新 Host 回调在入口接管其前已到期的理由，回调进行中
留下的理由由原退场路径补发，取消也由原路径补发。未占槽或源准备可执行时
立即通知。传输、定时器期限、切换条件、资源所有权和一 tick 兜底均保持原契约。

Host 退场汇总和只读 AP1 各保留 Host 专用定时器通知、排队时延后、执行时
延后三项。它们只表达当次不写入即时唤醒，后续仍可能补发，不能拿计数替代
Host 占用、掉帧、看门狗或时延证据。对于重启，在线计数按当次启动保留，采样
前用本机 GDB 从 ELF 定位三个连续 32 位成员，并验证都落在已匹配的静态
Host 工作对象范围。每四个看门狗样本做两次只读核对。

新增两个 C 组合验证覆盖独立源、共享及 Host 专用的实际定时器路由，另覆盖
即时通知、排队接管、回调中到期、取消重通知和已到期源准备。首次测试只缺
夹具所需的编译约束和 IRQ 来源识别，保留原日志。最终主机 ASan／UBSan
1761 项、Python 1972 项均通过。T301 SDK 清单 1284 项匹配，实际链接确认
两类定时器分别到预期入口，原厂归档 99／243 个成员、加载器及原来 290 项
配置保持一致。本轮 T301 签名 SHA-256 为
`b0b8b002e06c6d11604d43b1839c350276045bd9329af5f3b6375ca2fed1e0df`，
应用写回仍在已核对范围，G305 保留原固件。

```sh
d=artifacts/ws63-audio/host-deadline-defer-20261206
export PYTHONPATH=tools/ws63_audio
python3 "$d/audit-build.py" | cmp - "$d/build-audit.json"
python3 tools/ws63_audio/test_host.py host-deadline-defer-host-replay --sanitize
```

##### Host 专用定时器策略命中，活动期故障仍复现

`f0165b785` 的 T301 候选与原 G305 各运行固定一轮，零重试、无注入。
G305 写前读回 1,781,760 B，T301 旧应用及新应用分别完整读回
1,785,856 B，均逐字节一致。两端通过原协商到达 READY，OPEN wire 相同。
115.043372 秒为观察窗，使用原 PCM、缓存、无线及接收门槛。

T301 重启前累计记录 2438 次 Host 专用定时器通知。已排队时延后 22 次，
Host 正在执行时延后 2377 次，共 2399 次跳过即时事件写入；原退场可能另行
补发。第一次 WDT 原始置位之前的样本 76 已记录 2367 次通知、2330 次延后，
故障发生前该策略已生效。样本 77～78 的 Idle 喂狗年龄为 14.332～14.616 秒
（本地 RTC 标称）。该停滞窗口内 13 个有效 IRQ 发布点覆盖约 13.047394 秒，
已记 handler 驻留 3.067186 秒，占 23.51%，其中 GLE 2.585711 秒。
样本 134 复位边界读缺，135 同时观察到 RTC 回退和 WDT 历史
`0x18→0x19`，UART 第二次启动相符。单轮 A/B 未证明净节省的 CPU 时间、
看门狗风险下降或图异常由 Host 传递。G305 第 20 版在事件 1951 因未批准
被拒绝，T301 对该图在 ingress、LM action、settled 三步仍无匹配。

在线解析原退出 1，原始 OpenOCD 命令保持 CPU 运行并结束。已有 ACB 批次
读取在第 39 个样本虽两次序号一致，但与前后累计批次不能对账。修正离线
分析将该样本作为缺口，后续从最后一致快照继续对账；没有更改原始日志、在线
退出码或质量判据。重放共保存 359 个 watchdog 样本和 1 个读取缺口，
Host 专用计数 86 个一致样本和 4 个变化缺口，ACB 批次 39 个缺口单列。
修复后的 Python 1972 项测试通过，之前 Host C 1761 项继续有效。

G305 唯一可证源跨度 19.369964 秒，生成 1938 帧，正式收到并消费
1229 帧，另补零 700 次。四条正式回调样本 PCM CRC 独立复算一致。
G305 安全回收 1893 项原生 TX，credit 恢复至 2。T301 原代次缺完整正式
交付和回收记录，两板最终资源静止。原判 FAIL，双向正常生命周期及交付率
未验收。未使用 309／E310，RF 解码和唯一关联均为 0。

原始 UART 在 `artifacts/ws63-audio/control-host-deadline-defer-g305-20261206/`。
完整计划、逐字节回读、AP1 与重放在
`artifacts/ws63-audio/host-deadline-defer-20261206/`。独立复判 SHA-256
`5db8918b90da64f5218f13b8bd81dc38d84b8f8f3429b9f71d2fcb21224b8871`，
索引 268／268 项通过，SHA-256
`a02fbf80e1fc12829fe565b7297e100ad4ccac435d78a847a42bbd97e4101f17`。

```sh
export PYTHONPATH=tools/ws63_audio
d=artifacts/ws63-audio/host-deadline-defer-20261206
python3 "$d/replay-observer.py" | cmp - "$d/observer-offline.json"
python3 "$d/review-pair.py" | cmp - "$d/independent.json"
python3 tools/ws63_audio/verify_evidence.py index "$d/evidence-index.json"
```

##### 运行期 IOB 故障后关闭两条 RX 准入入口

复核旧 G305／T301 的 `host-deadline-defer-20261206` 原始 UART、在线快照和独立判据。
G305 事件 1951 拒绝第 20 版父图，原生确认和 ACK 动作均未观察到；清退报告中
子链、两条数据路径、RX 队列、TXPD 和缓冲均已退出，1893 个原生 TX 对象已收集，
credit 回到 2。T301 的看门狗复位仍使旧代次的清退账缺失。旧媒体结果保留 FAIL。

在正常建链轮询中，`ws63_native_iob_observed()` 可能在 Host 读取 terminal 之后遇到
一次原生 IRQ 故障。旧接口仍会把缓存的取得同步观测返回给调用方。另一个窗口在原生
故障已锁存、Host 尚未安排 `cascade_parent_loss()` 时，两条 RX 入口仍会复制有效描述符。
任务派发原本会取消这样的副本，因而队列填充、缓冲复制及唤醒均无接收方。

现在建链观测在同一 IRQ 保护区内检查故障并返回原始原因，输出只在成功时写入。
RX 内容 ISR 和原厂 HCI/FSM 入口共用原有描述符验证和释放路径。已故障绑定的有效
描述符计入 stale 并原位释放，跳过长度查询、复制与发布。暂停和无效描述符的优先级
按原分支执行。故障前进入 FIFO 的副本仍由 Host 取消，已借用的缓冲仍须等回调退出。
没有更改父图批准、看门狗、TX 信用、调度或媒体门槛。

在既有原生 C 测试中先取得原厂同步观测并发布一条 RX 副本，再注入有效代次故障。
验证两个入口各释放一次描述符、故障后零新增副本、旧副本零回调、原始错误和输出
保持，以及一次清退分配失败后的正常重试。旧实现在两种 RX 夹具中均触发断言，
修订后通过。C 夹具模拟原厂环境及描述符，实际发送／接收、原始父图失败原因和
看门狗故障仍待实板。证据见 `artifacts/ws63-audio/iob-fault-rx-fence-20261209/`。

全量 ASan／UBSan 1766 项、父图及退场解析 32 项通过。旧实板判读逐字节复现，
268 项原证据哈希匹配。首次主机全量构建遇到 `/tmp` 配额，改用工作区磁盘完成。
保留失败日志、源码、JUnit 和最终结果，清理本轮可重建的主机对象。

同配置 node 2 加密周期 BODY 候选已完成 SDK 签名和链接，1394 项构建清单匹配。
最终 ELF 的两条 RX 入口均进入 `receive_descriptor()`；其 `0x28fd74` 读取
故障，非零走释放，早于 `0x28fdaa` 的长度读取。READY 查询的 `0x290b1a`
读取同一故障字段，退出发生在复制缓存观测之前。执行命令见证据目录的
`sdk-driver-command.json`，候选见 `build-iob-fault-rx-fence-node2-20261209/`，
签名 SHA-256 为 `f57411429326d58322a336df276050c3d8c33692da6d855a5b4f173728fc1b9f`。
本轮无新烧录或板端运行。301／305 上一次应用身份读回为独立中继任务镜像，
而 309／方格仍保留真实 B4 的换向门槛。

```sh
python3 tools/ws63_audio/test_host.py iob-fault-rx-fence-host-replay --sanitize
PYTHONPATH=tools/ws63_audio python3 \
  artifacts/ws63-audio/host-deadline-defer-20261206/review-pair.py | \
  cmp - artifacts/ws63-audio/host-deadline-defer-20261206/independent.json
python3 tools/ws63_audio/verify_evidence.py build \
  artifacts/ws63-audio/build-iob-fault-rx-fence-node2-20261209/manifest.json
```
