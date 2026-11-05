# 已持有 RX 的截止时间优先交付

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
