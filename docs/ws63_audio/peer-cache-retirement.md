# Peer state retirement before automatic PCM recovery

2026-11-01. Companion to `fault-recovery.txt` and `ssap-rx-lifetime.md`.
The complete automatic recovery and M0–M5 acceptance remain unfinished.

## Problem and actual ownership

The catalog kept discovered ranges/method/event handles and its completed phase
when binding another generation. A stale typed callback also marked the current
catalog wrong. Property state similarly retained discovered handles, read data,
media identity and copied server request IDs. A disconnected property poll could
call the native response API with an old request ID. That API does not take a
connection/generation argument; disconnected state cannot make the old ID safe.

Local registration and peer errors shared flags. Clearing all state to reconnect
would lose the registered local DB or erase an actual local registration error.
The normal control service callback forwarded results to the peer caches before
checking the callback's connection. Property discovery completion could also
overwrite the primary-service discovery completion mailbox.

## Implementation and limits

- `audio_service_catalog_retire(lcid,generation)` requires its exact prior owner,
  owning Host task and `ws63_native_ssap_quiescent`. Only peer fields are reset;
  local registered handles, local failure state and generation history survive.
  Repeated retirement is idempotent. New binding requires a strictly newer
  generation; failed native catalog registration does not publish new ownership.
  Closed/old-generation typed callbacks are ignored; malformed current-generation
  callbacks still fault the peer transaction.
- Property ownership begins on the actual connected callback, before primary
  discovery. `audio_service_properties_bind` then records the actual SSAP LCID.
  Repeated connected notification is idempotent only for the same live peer;
  it cannot resurrect a disconnected generation or reset its pending reads.
- `audio_service_properties_retire(conn,lcid,generation)` requires that exact
  recorded peer, disconnected state, owning Host task, no response callback
  executing and native SSAP quiescence. It cancels copied request metadata without
  sending it, then clears peer discovery/read/media fields. Local services and
  local failures remain. Read queues carry generation as well as connection ID.
  Foreign/disconnected callbacks are ignored before they can poison current
  discovery. A disconnected poll never responds through retained request IDs.
- Normal stage10 calls both retirement APIs after real SSAP teardown. Its new
  `PEER_CACHE_RETIRED` record means peer-cache retirement, not successful recovery.
- Fault stage99 previously returned before closing the LLCP binding. It now
  continues cleanup after parent disconnect **only for a previously attached
  PCM session**. `audio_service_session_media_quiescent` checks actual constructor,
  owner, descriptors, queues, callback activity and bindings before control
  teardown. The manager then closes/checks LLCP, checks complete service/control
  quiescence and retires peer caches. `FAULT_CONTROL_RETIRED ... state=faulted`
  explicitly preserves the failed session; no new connection or success event
  is emitted. BUSY/error never forces resource release.

The media-only witness is intentionally insufficient for core rearm: it excludes
public PCM pools and control transports. The original complete witness still
checks both native transports. Faulted endpoint/core state, source timer and
cached PCM generation must be handled before the approved reconnect/backoff flow.
The new manager path does not call rearm or reset application state speculatively.

The normal SDK property callback lacks a generation. Current connection admission
and the bound-native RX guard work together; connection ID alone is **not** proof
of old-event isolation. Pre-binding callbacks, aborted establishment before the
recorded SSAP binding, multi-peer control ownership, endpoint reset and fresh
PCM pattern/session identity remain explicit integration work. The early-failure
case is not silently certified by these retirement APIs.

## Validation and reproduction

`host-peer-cache-20261101-r2`:36 ASan/UBSan host models pass, including a new test
compiling the actual catalog and property sources with the SDK's public SSAP
types. The test tool retains six SDK headers plus hashes in its evidence output;
it does not introduce replacement protocol structs into production.

The final pre-hardware host run `host-peer-cache-20261101-r3` also passed36.
Its same-task connection model was insufficient: first hardware candidate
ed28522a (`build-pcm-peer-cache-node{1,2}-20261101-r2`) failed on BOTH boards at
stage4 with `property_response=-12` (AUDIO_E_CONTEXT), before PCM. The property
owner had been captured in the native connection callback, not the task running
the SSAP Host poll. Preserve `control-pcm-peer-cache-normal-20261101-r1` as a
failed run; neither normal PCM nor fault cleanup was verified by that image.

Correction: native connection callbacks now only post one of four bounded
connection transitions. The Host drains them in order, including during stage99,
before applying peer ownership. ISR/foreign-task producers never run property
logic. Queue overflow is explicit, retirement waits for pending transitions, and
`CONNECTION_CONTEXT` records the actual producer TID for hardware confirmation.
The model now uses producer42/Host15, ISR posting, four queued duplicates/full
queue, and pending stale disconnects before retirement. Context checks remain
strict; a timer delay or relaxed task ownership is not the repair.

The new model drives asynchronous service starts, complete typed discovery and
ten property reads, then faults/disconnects, waits for modeled native quiescence,
retires, and discovers a second generation with different remote handles/media.
It checks local registration occurs only once; current peer faults are reset
while local registration failures remain sticky; pending old request IDs are not
sent; old typed completions do not poison the new catalog; same-generation rebind,
wrong LCID, wrong task, ISR and response reentry cannot retire resources.
The service-channel model separately distinguishes media quiescence from still
bound control transports. All are models, not hardware recovery evidence.

Exploratory `build-pcm-peer-cache-node1-20261101-r1` compiled and passed existing
checks; five added PCM link checks were also applied to that ELF (37 total).
The final committed build/hardware results must be recorded separately. The
control connection callback received a subsequent narrow error-handling change;
do not call the exploratory image an exact final-source release.

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node N --service-db --service-properties --service-config --service-channel --pcm-session --pcm-restart
```

These commands build/test locally without flashing or resetting. For device
commands use the existing documented tools and the authorized301/305 pair.
Raw outputs belong under `artifacts/ws63-audio/`; normal/fault results, original
combined FAIL, formal callbacks, resource retirement and automatic recovery
must remain separate verdicts. No PCM capacity/credit/timing or TX classification
change is part of this repair.

## Corrected hardware result (5a37abd2)

Source `5a37abd2168529aeb794ef0ccf50dcf0da9d8f52`;
`build-pcm-peer-cache-node{1,2}-20261101-r3`. Both123-file source snapshots match
the commit. Both39-check PCM link audits, other linked audits and timer audits
pass; application flash exits0. G/node1 is23121305; T/node2 is23121301.

Signed image SHA-256:

- G: `b6b0c25638f31dc8f6cd28e12df7b7ebae7bcb1dbfdd424707d9b387a7982a90`
- T: `13961d366fea05664804ecf8a1afb5bc07c286f462a424a9145af560a29d0df0`

`control-pcm-peer-cache-normal-20261101-r2` directly records native connection
producer TID9 and Host TID15 on both boards. This confirms the cause of the
ed28522a context failure; the corrected image marshals those transitions instead
of relaxing the check. Both peers report `PEER_CACHE_RETIRED` after disconnect.
The two1s streams use320B/10ms and60ms cache; both restart observers pass.
Formal application callbacks197/200, digital consumption184/194, content errors,
duplicates, zero fill and ISR callbacks0. Final public pools0/credit2; native
TXPD/buffers/RX queue0. TX200/207 safely retired/collected, still UNCONFIRMED.
Normal peak stack2936/8192B on both devices, overflow0. The60s capture includes
setup/teardown; it is not60s sustained PCM. Combined PCM remains FAIL.

Two separate fault campaigns use the same images and reset one peer400ms after
both fresh official START records, with command exit0:

| Run under artifacts/ws63-audio | Reset peer | Surviving owner |
|---|---|---|
| control-pcm-peer-cache-reset-server-20261101-r1 | T23121301 | G23121305 |
| control-pcm-peer-cache-reset-client-20261101-r1 | G23121305 | T23121301 |

Both survivors emit exactly one `FAULT_CONTROL_RETIRED generation=1 ...
state=faulted` after the actual failure, disconnected callback and
`PCM_CONFIG_CLOSE`. Snapshots1/2 at about2s/5s after initial fault observation
show public TX/RX, native RX, TXPD, buffers and queued/inflight/completed counts0,
credit2, and source deadline active=0/armed=0. Initial T snapshot has two public
TX slots still owned (one queued, one completion), credit0; those are genuinely
drained on later polls, not cleared to manufacture the later result.

The retirement marker falls between snapshots1 and2; it has no independent
timestamp. This does not prove a complete two-second stop upper bound. There is
no new START or fresh PCM after the marker. Original fault results stay FAIL;
core/endpoint remain faulted. These tests verify safe old control/cache retirement,
**not** automatic reconnect/rearm or the five-second audio recovery target.
The reset peer's lost in-flight RAM counters cannot be treated as reclaimed
resource evidence. Pending server request cancellation was modeled, not forced
on hardware during these steady-stream faults.

Evidence inventory `artifacts/ws63-audio/peer-cache-evidence-20261101-r1/release.json`
pins244 files: failed and corrected builds/flash metadata, normal/fault original
UART/campaign/results, independent analyzer replays, host results/SDK headers,
and static stack/timer reports. All four analyzer replays equal their original
results; none changes the combined acceptance. Fault inventory additionally
checks reset execution, failure/disconnect/close/retirement ordering, later zero
pool snapshots and inactive deadlines, and explicitly records no recovery.

Use `control_campaign.py NEW --node1-build BUILD_G --node2-build BUILD_T
--client-serial 23121305 --seconds 60` for normal capture; add either
`--reset-server-after-stream-ms 400` or `--reset-client-after-stream-ms 400` for
the respective fault. These commands reset the authorized devices. Replay with
`analyze_control.py RUN --output RUN/independent-replay.json`; its nonzero exit
is expected while overall PCM acceptance fails. Never waive this exit globally.

Next integration: retire the endpoint/source/report state, invoke guarded core
rearm, clear connection-manager mailboxes only after producers/old callbacks are
accounted for, then apply250ms/1s/4s backoff and rebuild the session. The current
restart test pattern depends on local stream generation; a reset peer's local
counter differs, so cross-peer generation equality cannot be assumed for future
recovery content validation. Preserve the existing restart comparison and define
the recovery test pattern/session evidence explicitly; do not add private PCM
headers or accept stale payload to make the run pass.

## 2026-11-15：没有取得 CONNECTED 的失败尝试

ca4b876b保留的`control-crypto-publish-g301-20261115-r1`中，G只报告
`conn=65535/DISCONNECTED`和`prehost_parent_down`，没有完整退休记录；T的
`acquired=0`退休已观察。该原FAIL/G UNKNOWN保持，不能用后续物理复位补判软件
清理成功，也不能单靠静态分支认定它是现场唯一阻塞点。

实际旧C的新测试复现了独立必失败分支：properties只有真实CONNECTED时才建立
代次；没有CONNECTED的DISCONNECTED返回STALE且不虚构缓存，这是正确的。
但旧retire_unbound始终要求当前缓存代次/conn匹配，导致这种失败尝试无法退休。
`host-never-connected-red-20261115-r1`保存旧源码和新增测试：550组中4组失败，
包括2个原生命周期夹具扩展和2个新边界用例，均指向这一缺口；不是4种现场故障。

修复在现有`audio_service_properties_retire_unbound()`内接入一个小helper：

- 仅接受未分配连接号FFFF、严格更新的generation及inactive旧缓存。旧缓存只能
  是初始状态或已完成退休；真实active/bound/connected路径继续走原精确校验。
- 必须先通过正确peer、generation、Host任务的原生SSAP pre-watch quiet。
  调用者仍先检查通知/HCI、native peer不存在及已取得资源，不跳过任何门禁。
- 回到IRQ排除区重新检查active/generation、poll、请求、读取及连接事件队列；
  检查期间若有事件入队，返回BUSY且不发布半成品代次。Host先处理真实事件。
- 只有完整成功才在现有字段记录失败generation、connFFFF及Host任务，清除已退休
  旧LCID/bound标记；不调用CONNECT回调、不建链、不分配资源或发响应。本地服务
  句柄、注册错误及历史计数保留。无新池、credit、任务或观察队列。
- 同代次退休幂等；旧/迟到CONNECTED和回绕代次不能复活，真正下一次建立仍要求
  更大generation。此前正常已绑定缓存的重复退休和上下文/安全检查不变。

实际生产C模型覆盖：首个未连接失败、正确/错误peer和代次、错误任务/ISR、quiet
BUSY、quiet检查中CONNECTED入队不丢事件、不提前保留失败代次、既有活动缓存
不能被覆盖、以前bound缓存退休后新未连接失败、幂等/迟到和UINT32_MAX边界、保留
本地注册故障。native quiet和通知队列为模型，不能充当硬件连接/原生队列验收。

验证：550/551组ASan+UBSan（两种池），1001工具测试，当前2secure320与1默认SDK
通过；原red保留。组件SRAM/RW111207/111179B、所选OPEN2864B不变，新helper32B。
这些是组件/所选路径，不是完整RAM/IRQ/ROM/错误路径上界或实测峰值。未重验高
stereo/加密大负载/普通SLE全矩阵或长测，也未解除secure+recovery门禁。

证据：`never-connected-software-20261115-r1`保存源码、原red、模型/工具、3SDK、
map/ELF/最终链接及静态预算和提交后绑定。当前为软件候选，原G硬件UNKNOWN仍在。
只读/构建复现，不烧录/复位：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
# 第二种存储ABI增加 --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
```

后续隔离的真实建链失败测试需有明确触发及原生DISCONNECTED/完整资源退休证据，
不能伪造SDK回调或以物理复位代替。正常PCM、源实际时长、时延校准、安全和完整
M0～M5验收继续独立；不得将软件门禁通过写成原现场已全部解释。

### 2026-11-15：真实未连接负例夹具与首个实板观察

复用同一eb537b6e固件和原生连接API，外部调试器仅作为故障刺激：G启动就绪后
重新检查DM，在真实`sle_connect_remote_device`入口设置硬件断点；T先正常广播，
G命中断点后再保持T的nRESET，移除断点并让G执行真实请求。没有改参数、写内部
环境或伪造回调。所有命令、PC、复位顺序及结束进程均保存；不是普通建链性能测量。

G301r3已实际命中0x0037124c并在T保持复位后报告真实connFFFF/DISCONNECTED、
prehost_parent_down stage4。该失败保持，随后PARTIAL_CONTROL_RETIRED gen1/connFFFF/
acquired0/pcm_attached0；pre-watch、TM、通知及选定HCI命令/定时器退休记录完整，
无后续G复位。它证明本候选一个同类失败分支完成清理，不追认原ca4b场景的UNKNOWN，
也不证明最初连接失败原因、Controller全部未来生产者或软件/安全自动恢复。
没有PCM SOURCE_RUN/正式交付，因此不能记成PCM或时延测试通过。角色交换仍待做。

此前两次夹具设置失败均保留：r1误把OpenOCD echo的空Tcl返回当失败；r2在复位后
立即HALT遇到DM恢复窗口，且超时RPC可能错配清理回执。已明确释放复位并确认G
运行；后续分开复位/观察真实READY/重新examine，capture输出通过Tcl capture取回，
超时通道不再复用。一次清理尝试读取运行中PC被拒绝也保留，不是WS63应用异常。
独立观察器首版遗漏通知记录irq字段而拒绝解析；原FAIL保留，修正为严格实际字段。
工具错误不能冒充板端功能失败，也不能删掉作为只有成功轮次的矩阵。

正式工具prehost_failure_campaign.py执行这些明确的侵入动作但不烧录；read-only
prehost_failure_evidence.py核查真实失败/清理、触发顺序及候选最终helper调用。
9项反例测试、1010项完整工具测试通过。无C或新SDK变化，550/551/3SDK仍是eb的
软件证据。G301原始数据control-never-connected-g301-20261115-r1/r2/r3和三个设置
清理回执均保留；prehost-fixture-tools-20261115-r1封存工具/首个负例及提交后绑定。
下一物理板交换同负例，然后正常PCM回归；所有未修订M0～M5继续未完成。

## 2026-11-15：两板真实未连接失败清理及正常PCM回归

固件eb537b6e（软件3342SHA，550/551模型、1001工具及3SDK），正式夹具/观察器
提交a0c226b7（1010工具，首个负例/原设置失败49SHA）独立分账。控制及PCM格式、
缓存/r1/2ms/credit/无线参数没有改动，高目标/范围16b2和原M0～M5保持未完成。

### 真实负例：只验失败清理，不验PCM/自动恢复

- G301：control-never-connected-g301-20261115-r3，原先工作夹具的原始数据；
  G305：control-never-connected-g305-20261115-r1，使用提交后的正式工具。
- 两端作G时均真实停在sle_connect_remote_device入口0x0037124c；T已正常广播，
  保持T的nRESET之后，检查G仍在该PC，移除硬件断点并让G执行原生请求。之后没有
  G复位，没有修改内部环境/参数或伪造SDK回调。独立观察器核对完整命令/PC顺序、
  持续peer复位、图像/UART哈希及唯一真实新BOOT。调试停核是故障刺激，不是时延
  或正常建链性能测试，也没有用此方法完成正常协议协商。
- 两个G都报告conn65535/state2/reason0及prehost_parent_down stage4；失败保留，
  随后PARTIAL_CONTROL_RETIRED gen1/connFFFF/acquired0/pcm_attached0/irq0。
  各连接通知1提交/1完成，选定HCI query命令1提交/1退休、timer1创建/1删除；
  pre-watch/TM/通知/HCI各pending/fault归零。全部是实际任务输出，不是API接受。
- 此案例没有鉴权、ISO或PCM源/正式回调，不能计入PCM交付率或100次自动恢复。
  所有断点、复位和OpenOCD进程均已释放。故障阶段Host仅采到1880/8192B，非完整
  异常路径上界。原ca4b现场G缺证据仍是UNKNOWN；新测试只验证同类输入/清理分支，
  不能证明旧现场唯一阻塞点或最初连接失败的全部原因。
- 两次早期设置失败及清理/观察器首版irq字段拒绝均保留，见上一节。它们属于
  工具设置/解析结果，不当作WS63协议缺陷，也不删掉以只展示成功轮次。

### 正常320B/10ms/60ms加密配置回归

实际固件节点1签名镜像SHA256：
`12eddccc044b6bff00fc3bab27b4cf796d4b9b4e7a9c31e563da77ce760976c5`；
节点2：`c29bed065125e95662ed13e61e3c7438b00fd788d9ccbaf2726464f0c70f223e`。

control-never-connected-pcm-g305/g301-20261115-r1均终态，G305轮复用先前已验证
的同一对已烧录镜像，明确记录复用receipt而非伪造一次新烧录；随后G301交换镜像。
两轮都通过真实鉴权/child安装、首事件map、原生事件、HCI/node、STOP/释放与资源
专项检查。两份原control-result仍FAIL，不用专项通过替代整体判据。

- 正式任务应用回调1203=数字消费1203；20/20已交付尾帧全DRAIN，取消/过期0，
  内容/重复/ISR回调错误0。G305本地有1补零和1原生RX错误；不能因计数相同就逐帧
  关联，也不命名为空口丢包、CRC/MIC或flush。补零不算成功接收或消费的有效PCM。
- 1214提交全部安全退休UNCONFIRMED，非空口ACK。RX1213 offered=freed=6 STOP
  blocked+1207 copied/returned；1207=4 service-stopped+1203 formal。与TX差1仍
  UNKNOWN；这里只是计数分账，不把原生/播放事件强行一一对应。
- 所有公开/native池和borrow归零，原生TX FREE2、queued/inflight/done0。302选定
  HCI原生FSM节点allocated=issued=真实free返回；pending/fault0，事件全执行。
  这不是Controller派生任务/所有未来消息或异常cancel/OOM的证明。
- 源first→last / first→closed（同板us）：G3012989851/2999756，T3053059601/
  3069604；G3052989699/2999951，T3013059582/3070267。实际源约3s，每轮45s仅为
  观察窗。正常Host有限峰3604/8192B、overflow0，非完整IRQ/ROM/安全失败峰值。
- 没有外部/跨端时钟校准，不判E2E30ms/旧100ms、99.9%、1h/24h、1000启停/
  100恢复/1000切换通过；本轮单START，不增加同通道再次START覆盖。正常原FAIL、
  源策略/旧观察器契约和实际数据缺口继续保留。没有普通SLE全矩阵/第三方声明。

证据`never-connected-hardware-20261115-r1`：index270SHA保存两负例、两正常轮、
所有设置失败/清理、flash/reset/debug命令、原UART、固件出处和独立结果；appendix
8项保存精确FREE2及提交文档快照，release-binding区分eb固件、a0工具及结果提交。
当前目标仍ACTIVE。同步connect API拒绝、无发现结果、主动取消和自动重连等其他
失败阶段尚需独立验证；Controller task/engine/owner通知及future producer fence仍
未闭合，secure+recovery门禁不解除。高stereo5ms/加密/低时延/AUTO、发现历史/单向、
完整安全/普通SLE/第三方/长测及原未修订M0～M5继续实施。

只读复核（不复位/停核/烧录）：

```sh
python3 tools/ws63_audio/prehost_failure_evidence.py artifacts/ws63-audio/control-never-connected-g301-20261115-r3
python3 tools/ws63_audio/prehost_failure_evidence.py artifacts/ws63-audio/control-never-connected-g305-20261115-r1
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/never-connected-hardware-20261115-r1/index.json
```

只清理本任务已停止的old-red模型/tmp构建1145047050B，CMakeCache确认其归属于
该red源快照；源/日志/JUnit和原FAIL保留，清理receipt已入硬件索引，不修改原result
在结束时的build_retained历史。没有删除/提交其他任务文件以制造干净工作区。

2026-11-23 — initial ACB timeout predicate, before another media round
------------------------------------------------------------------
Current HEAD before this milestone: efa388b7f83cd0f1954c3f6ce77f0293a3ede8a8.
Latest actual failure is submit-sram round04, A T301/G305: T has no CONNECTED,
G reports CONNECTED then raw reason28; no child/PCM. Prior round04 FAIL and sealed
submit-sram evidence remain unchanged. No other build, RF, UART or flash process
was live at the initial /proc ownership check. Existing .gitignore and20 untracked
iso_probe files are unrelated and untouched. M0–M5 remains ACTIVE; current high
format/low-latency/AUTO goals are not replaced by the320B regression.

Pinned Controller 017a773c…6ddc7f and exact A ELFs show an original native
`evt_task_gle_acb_check_timeout` branch: env+96 zero selects reason28 and threshold
`u32(env+84*6)`; otherwise reason7 uses u16(env+70)*80. The original call reads
one native clock. It computes reverse=(last-now)&0x3fffffff, requires reverse>
0x20000000 and a nonzero forward delta, then disconnects only if forward exceeds
threshold (equality does not disconnect). last is env+120. Direct callers are
idle_event_int, idle_event_abnormal, cancel_cbk; each ELF supplies actual return
PCs. Exact instructions, original code bytes, hashes and commands are retained
under artifacts/ws63-audio/parent-asymmetry-20261123-r1, not inferred from BLE.

Native RX-desc code can set env+96 after its initial DONE test and before later
status/MIC/CRC checks. Therefore this is a native initial-reception flag, NOT
proof of valid/authenticated application data. env+84 is corroborated by actual
get_interval/set_interval functions. Native pointer/handle is not automatically
the public connection ID. Static evidence alone does not prove the old failure
took this branch, nor identify its RF, source, scheduling or physical cause.

Original predicate tail-calls disc_without_terminate without clobbering a1..a6:
a0=env, a1=reason, a2=threshold, a3=mask, a4=reverse, a5=last, a6=half; ra identifies
the actual check caller. An exact hardware breakpoint at the first disc
instruction can preserve these operands without another firmware clock/log.
The readonly helper checks the strict comparison,30bit wrap, original PCs,
bounded five-field copies, flag, last, threshold and MIE. Derived decision-clock
mod30 is algebra from original operands, NOT a newly observed radio timestamp,
clock calibration, one-way latency or measurement of a physical bound.

Fixed next diagnostic: one attempt/zero retries, existing A T301/G305; hold T at
its native CON_IND parser, observe unchanged G disc entry;15s boot,20s trigger,
20s retirement observation. This is a controlled interruption, not a natural
failure reproduction. Exact native Flash readback before both hardware BPs,
registers before/after coherent AP1 field reads, raw UART, complete operations
and both quiet-resource snapshots are required. Unknown halt/poisoned live Tcl
channel is preserved, never killed/reset to obtain a result. Only owned BPs and
known owned halts/resets are cleaned up. No firmware/PCM/cache/r1/2ms/credit/slot
change and no309/E310 operation. If no hit/different branch occurs, retain it and
do not add another hardware attempt. No timing/performance/recovery claim from
this intrusive run, even when the original predicate is captured correctly.

Read-only tests cover strict threshold equality,30bit wrap, invalid/raw field
sizes/addresses, stale PCs/callers, wrong native flags/operands, MIE and malformed
register types. Host tests and linked-code contract are not hardware results.
Reproduce with README.txt's prehost entries and configs/pcm-parent-timeout.json.

2026-11-23 — controlled hardware result (tool3504ff32)
---------------------------------------------------
Executed exactly1 attempt/0 retries, no flash: existing A c2945a1a T301/node1
signed8f8d2084…86ef and G305/node2 signed7dae012a…c2b retained. Full hashes/build
and last successful receipt pins: tools/ws63_audio/configs/pcm-parent-timeout.json.
Raw capture: artifacts/ws63-audio/control-parent-initial-timeout-20261123-r1.
Review, pre/post resources, static contracts,51-test log and summary:
artifacts/ws63-audio/parent-asymmetry-20261123-r1. The new readonly
--initial-timeout-capture checks the exact3504ff32 captured driver and frozen
config through Git, original Flash readbacks,90 recorded RPCs, actual PCs,
register/AP1 responses, coherent preservation, own-BP cleanup and fresh UART.
14 synthetic provenance tamper cases plus strict operand tests remain separate
from this hardware result.51 related tool tests pass; no production C changed,
no new SDK build or new C-model claim in this milestone.

Actual G305 entry PC0x35598e, RA0x355a24 (idle_event_int return); a0=0xa63fd8,
a1=28,a2=480,a3=0x3fffffff,a4=0x3ffffe1c,a5=16240,a6=0x20000000,
mstatus=0x80006080. Native scalar fields: handle44=0,timeout70=500,interval84=80,
flag96=0,last120=16240. Original forward delta484>480; derived decision-clock
mod30=16724. These are native ticks, not a new clock read or calibrated physical
time. Registers match before/after cache synchronization. The exact74B check,
64B disc and84B T CON_IND parser Flash bytes match their actual A ELFs.

T was really held at0x35d13c before G's breakpoint hit. Own BPs removed, G and T
resumed,20s retirement observation recorded; total host elapsed25.753760s is NOT
a source duration/one-way latency. Four own OpenOCD process exits0; both pre and
post snapshots:13 owned audio resources zero and CPUs running. UART confirms
both then report reason28/prehost_parent_down and partial retirement. No audio
channel was allocated; this is not credit-turnover/whole Controller fencing.
Actual PCM source0s, formal PCM0, digital consumption0, RF CRC packets0,
unique TX–RF–RX joins0.309/E310/LA/ES8311 not operated.

Conclusion: the original initial-ACB timeout branch demonstrably emits reason28
under this controlled pre-CON_IND interruption. NOT a root-cause closure of the
old natural ABBA round04: that T had never CONNECTED, whereas this T emits
CONNECTED after resume before reason28. Native RX qualification, real clock
progression/scheduling and parent producer history for the old spontaneous case
remain unknown. Do not increase timeout/interval, change source/cache/r1/2ms/
credit/slot parameters or retry the failed media comparison based on this run.
Next smallest useful step is to capture original native timeout operands on a
non-forced failure (bounded, identity/version controlled), while preserving the
current critical-path and resource constraints. No extra identical controlled
attempt was appended; standard encapsulation/unique packet identity, old gen2
RX0, native LATE/CANCEL, Host delivery/zero/UNKNOWN, UNCONFIRMED, high-format low
latency/AUTO/security recovery/SLE/third-party/long tests all remain open.

Authorization update recorded2026-11-23: user allows301/305/309 application
firmware to be written and retained, not only temporary installs. This run
needed no flash. Existing protected boot/calibration/NV/eFuse boundaries remain;
other worktrees, boards and physical RF connections were not changed.

New raw/build/library evidence seal:76 files/105,698,750B;
parent-asymmetry-20261123-r1/seal/input-sha256.json SHA256
`d04d42ba61fc94ed276318dd906d411bca5b4680b3c1912479e4c25bee1d5363`.
Readonly verify_evidence index matched76/76. This is listed input integrity,
not cryptographic instrument authenticity, complete RF capture or acceptance.
Prior submit-sram4942-input seal and oldFAIL were not rewritten. Foreign
.gitignore SHA remains23be6034…c2581;20 untracked iso_probe files remain outside
this milestone. Current task tools/docs are committed selectively; no push.

2026-11-23 — next normal-communication discrimination, frozen before hardware
-------------------------------------------------------------------------
Previous turn is PROGRESS:3504ff32/b4cc103f completed a real controlled original
reason28 predicate, but its deliberate T CON_IND pause cannot explain the old
spontaneous round04 T-never-CONNECTED asymmetry. At this turn's start HEAD was
b4cc103facf73c080d78f136728a249283844e28; .gitignore/20 unrelated untracked files
remain untouched; no live OpenOCD/flasher/SDR/campaign/build process was found.

Use the same post-decision breakpoint/operand reader before adding another C
observer or SDK build. Frozen configs/pcm-parent-observe.json:1 attempt,0 retries,
existing A T301/G305, G armed at its actual native disc entry while T is held in
reset and G has clean READY. Resume G before releasing T; no T application halt,
no parser BP, no peer failure/reset after release. Normal firmware executes its
own discovery/SSAP/ISO and two nominal3s PCM streams if it can.40s host observation
is not source duration. Retain no-hit outcome without retry. If hit, original
registers precede any firmware teardown but debugger dwell perturbs what follows;
not an untouched performance baseline or calibrated clock measurement.

Held-reset proof reuses the current control_campaign.held_reset_boundary and
actual Tcl assertion/release replies, not invented log markers. Existing full
build metadata and canonical boundaries feed the unchanged periodic BODY parser;
all original quality FAILs remain. No native reason28 observed is only a limited
negative observation, not proof history is fixed. A different reason/caller or
unknown halt remains separate/UNKNOWN. After40s a no-hit G is briefly halted only
to remove the owned hardware BP and resumed;20s further UART and both resource
snapshots follow. Unexpected PCs/unsafe live channels are preserved. No new C,
clock read, source/cache/r1/2ms/credit/slot changes, flash,309 or E310 operation.

Software preparation:53 related tool tests including actual driver under fake
UART/Tcl clock/device objects for normal no-hit order and unexpected-PC safety.
Those two fake runs are NOT hardware evidence; no normal hardware result yet.
Old controlled3504ff32 raw evidence replays identically through the readonly
observer. This work keeps the full active PCM/high-format/low-latency/AUTO/M0–M5
scope and all historical failures; it does not create another IOB data plane.

2026-11-23 — normal communication hardware result (freeze d2abf5f0)
-----------------------------------------------------------------
Executed1 attempt/0 retries/0 flashes on retained A T301/node1,G305/node2. Both
held in reset; G released/READY, exact74B check and64B disc Flash read back and
hardware BP installed/resumed before T release. No T halt/BP and no active-peer
reset/fault. Native disconnect was NOT observed in40.157220s host window. No
reason28 operands were fabricated. Brief post-window owned G halt removed BP;
G resumed,20s UART collected;3 own OpenOCD processes exit0. Both before/after
13 audio resources zero/CPU running; post-read also retained the eight existing
crypto-worker scalars. These do not prove whole vendor/parent fencing.

Raw: artifacts/ws63-audio/control-parent-observe-20261123-r1, including actual
RPC reset replies in serial.reset.log, canonical held-reset boundaries, source
and firmware hashes, original full control-result.json (PASS=false). Readonly
normal-review-r3.json in parent-observe-20261123-r1 independently verifies the
fixed inputs/operations/own-PC cleanup and replays the existing periodic parser
as serialized JSON. Initial provenance comparator rejected tuple-vs-JSON-list
representation; normal-review-final.json is retained. Only canonical JSON
comparison was corrected, with a tuple regression test. Original quality FAIL
and all old reports/thresholds are unchanged.67 related tool/RX custody tests
pass; fake-device tests are not additional hardware attempts. No C/SDK change.

This time normal firmware actually reached two media generations on the same
retained ISO, formal callbacks/digital sink, final RELEASE and resource cleanup.
Original complete periodic/restart quality predicate remains false. Limited
local formal/retained-identity/cleanup observations are not M0–M5 acceptance:
- Public accepted1211 = native programmed/retired/collected UNCONFIRMED736 +
  EXPIRED475; FAILED/CANCELLED/completed-success0. Native credit returns2/side,
  queues/inflight/DONE0. Safe retirement does not imply ACK/peer delivery.
- Four CYCLE_TRANSPORT rows independently total1211 attempts,736 accepted,
  475 rejected, matching public totals. Their per-stream causes are not fully
  archived. Lifetime native window counters232 (before-copy218,after-copy6,
  publication8,receipt0) do NOT explain all475 public expiries. Last-stream
  service select138/publish107/expired245 is a different generation scope.
- Formal701 = digital consumed691 + local STOP-cancelled delivered tails10;
  zero-fill489; bad/duplicate0. No zero-fill is counted as valid delivery.
- Native736 → RX offered733 (3 UNKNOWN) → after4 blocked and5 before-BODY
  UNCLASSIFIED → mapped724 → after14 Host admission-late and9 dispatch-late →
  formal701. Existing rx_custody_evidence.periodic_pipeline closes both selected
  same-owner lifetimes.3 raw native error descriptors are NOT individually
  associated with the3 UNKNOWNs, no CRC/MIC/air-loss names assigned.
-16 retained formal callback CRCs independently re-created using LE16 samples,
  documented per-generation +4 test-pattern offset and observed pattern_base1.
  First temporary aggregation omitted the seq spelling then generation offset;
  analysis.log/analysis-r2.log are retained; original parser had already checked
  this correctly. Neither payload, firmware nor actual expected waveform changed.
  All701 runtime content checks report no error, but external retained witnesses
  are only16, not an external complete-payload capture or RF proof.
-1282 native events NORMAL; LATE/SKIP/CANCEL0 in this one run. Historical native
  anomalies and old gen2 RX0 remain open. Finite Host peaks3608/3912 of8192,
  overflow0; not a safety/encryption/exception stack upper bound.
- Actual four source first-to-last spans:2.991440,2.990126,3.059948,3.028329s;
 40s is NOT sustained PCM runtime.67 tests,0 new SDK builds;309/E310/LA/ES8311
  untouched; RF CRC packets0 and unique TX–RF–RX joins0.

Conclusion: one debugger-attached normal startup did not reproduce the old
parent asymmetry and did deliver both directions/two generations, with quality
still FAIL. Do not close the old natural failure, blame sequential reset or call
this automatic recovery. Old round04 reset UART offsets show G's CONNECTED line
after the saved end of T's reset command; they do not directly prove an old-peer
connection during T reset. Keep uncertainty without inventing a reset-race cause.

Next priority returns to source→Host→immutable collection cutoff: latest last-
stream3ms declared job budget overruns287/300 T jobs and171/304 G jobs, finite
max7215/7654us includes IRQ/preemption/work, not CPU time or WCET. This is concrete
budget evidence; it does not individually attribute all475 expiries. Preserve
wire/cache/r1/local2ms/credit and slots, do not move targets or promote submit-
SRAM B from the incomplete ABBA. Reuse failure-only watch with useful subsequent
candidates rather than append identical probe rounds. Native false/UNKNOWN,
security/recovery/SLE/AUTO/high-format low-latency/third-party/long tests remain
ACTIVE. Full details/commands are in parent-observe-20261123-r1/hardware-summary.json
and its saved analysis-driver.py (read-only, invoked with PYTHONPATH tools path).

New normal-watch evidence seal: 74 listed files/107,353,916B;
parent-observe-20261123-r1/seal/input-sha256.json SHA256
`cf308c09b974e66c55da4002a5642616f5f8c29550e886880fee04f24380438e`. Independent SHA verify matched74/74; prior seal76/76 also rechecked; original
quality FAILs unchanged. Foreign .gitignore23be6034…c2581 and20 untracked iso_probe files
remain outside this milestone. New tools/docs only are locally committed.
