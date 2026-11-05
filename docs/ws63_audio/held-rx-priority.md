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
