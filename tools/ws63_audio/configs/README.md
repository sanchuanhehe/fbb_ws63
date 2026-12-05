`pcm-source-host-claim-guard.json` 固定 `c7d395b3` 对临时 BUSY 的修复验证，
沿用下面的角色、源时长、定位参数与设备操作。`A` 指向上一批原始对照，
本次执行 `B`。构建与证据路径见 `docs/ws63_audio/source-host-job-budget.md`。

`pcm-source-host-claim.json` 固定 `adf361fa` 签名候选的两板对照。
按 G301/T305、G305/T301 各执行一轮，每端两代 320B／10ms 加密 PCM，
名义源时长各 3 秒，UART 观察 40 秒。配置提供镜像、应用区间、工具身份和
退休预检。配套 `serial_flash.py` 和 `control_campaign.py` 会烧写及复位
301／305。源时长、实板失败和只读证据回放见
`docs/ws63_audio/source-host-job-budget.md`。

`pcm-source-deadline-wake.json` 固定 `1c8120e7` 的源 deadline 唤醒回归。先
G301/T305，再 G305/T301，各一轮、零重试，每端两代名义 3 秒。40 秒是 UART 观察窗。
实际执行烧写及复位 301/305，并在退休后回读资源和完整应用区。候选可保留。参数、
依赖、原始输出和离线复现见 `docs/ws63_audio/source-host-job-budget.md`。

`pcm-source-relay-custody.json` 固定 `697a0bc0` 的源准入及结果保管验证。先 G301/T305，
再 G305/T301，各一轮，零重试。每端两代名义 3 秒源、40 秒 UART 观察，320B/10ms
及无线、播放参数沿用上一批。新增退休门核对发布 lease、运行中、已导入待处理三项。
实际执行会烧写和复位 301/305，退休点检短暂停核后恢复，候选保留。工具、原件和只读
复现见 `docs/ws63_audio/source-host-job-budget.md`。配置本身仅记录固定试验输入。

`pcm-source-lease-publication.json` 固定 `cd86b26f` 的两板源 lease 回归，按
G301/T305、G305/T301 各执行一轮，零重试。沿用 320B/10ms 双向加密 PCM、两代各
名义 3 秒源及 40 秒 UART 观察窗。配置只记录镜像、哈希、应用范围和退休预检。实际
执行 `serial_flash.py` 与 `control_campaign.py` 会烧写及复位 301/305，并保留候选；
资源退休后的只读回验会短时暂停并恢复 CPU。实验命令、依赖以及只读回放见上级 `README.txt`
和 `docs/ws63_audio/source-host-job-budget.md`。原始日志及冻结驱动在
`artifacts/ws63-audio/source-claim-publication-hardware-20261125-r1/`。

pcm-source-owner.json freezes the serialized source-owner integration, source
57186891: G305/T301 then G301/T305, one round each, two nominal3s sources per
board,40s UART,0retry. A is archived b906 reference only, not re-executed A/B.
Same320B/10ms/BODY323/MIC4/radio/cache/r1/2ms/credit/priorities. Records exact
images, flash bounds, fresh old-image quiescence/full-readback proof and tool
identities. Build source lists match493 Git files; Controller/Host payloads match
baseline, archive containers retain their distinct hashes. This file authorizes
no extra device or raw NV/boot/calibration write and is not an acceptance result.

正式PCM回归证据封存2749文件：af0b873e379ad7ba26eb7e530d5312126941f2db5fab2d75d2b6d6176820507f，
原FAIL/FAIL不改；副本accounting逐字节回放通过。只读复现和自保存driver的副本运行
约束见docs/ws63_audio/ssap-prebind-owner.txt，不在封存目录重烧写/采集/重跑driver。

`pcm-ssap-handoff.json`已固定执行2/2，0retry，质量FAIL/FAIL；第二轮严格core记录
297完整+1partial使原汇总丢掉305分项，退出2原样保留，不在封存目录重试。独立原
组件读者确认实际PCM/首8live map及资源，不能将其升格整轮通过；详ssap-prebind-owner。
最终保留G301/node2、T305/node1，完整映像/SRAM/TaskCB/SSAP所有权点检通过，RF0。

`pcm-ssap-handoff.json`冻结b90682cf源码（生产C/H同f4cd0eae），复用2fe75027的全部
正式周期PCM构建参数，追加共同SSAP同槽生命周期修复与v2错误分类观测。双SDK/全部
486 C/H/原厂Host及Controller对象成员一致性、实际6个原消费者/重发call-site通过。
G305/T301、G301/T305各1轮；每端两代名义3秒320B/10ms双向加密源，40秒仅观察，
0retry。第一真实控制/map/内容/所有权/退休/镜像故障停止，原媒体质量FAIL不豁免。
A仅引用原候选归档，当前只执行B；串行2000kHz AP1完整读回不改变无线参数。执行
既有flash/campaign会烧写/nRESET301/305并保留候选；不操作309/E310。配置本身只读，
依赖/命令见上级README，原始输出pcm-ssap-handoff-hardware-20261123-r1。不是发现
到配置/PCM衔接或第三方互通通过，最终实板结果另报告。

v4已执行固定2/2、两个query专项PASS；每端24次同槽转交、三类溢出0，源/RF均0。
完整镜像串行回验两板匹配/CPU运行，5331文件封存SHA
35a536b6c5fffd3c5c4177139848d68b6639aa9116279d5990a0c9f6a313a29e；
不在已封存目录重跑/覆盖。v3交换FAIL及原aggregate FAIL保留，不是正式PCM通过。

v4数量更正：组件快照现486 C/H（含新增两个主机测试输入）；旧484标签过期，
矩阵及逐文件校验实际486。fe41b82f的说明先于矩阵生成，本次才提交真正v4配置；
旧原始证据与FAIL不改。依f4cd0eae Git树集合及blob重新完整验证，无设备动作。

device-server-query.json v4冻结f4cd0eae退休后server诊断，typed server2/native handoff2，
实际SDK源486 C/H一致，保持4槽和协议/无线/cache/r1/2ms/credit。两个固定物理映射
各1轮/40s/0PCM源/0RF/0retry，首真实故障停止；原同槽修复矩阵PASS/FAIL均保留。
源码策略仅移出活动链路打印，三类溢出另有错误处计数。执行既有flash/campaign会
烧写/nRESET301/305并保留候选；不操作309/E310。配置与只读观察不操作设备，详
上级README/ssap-prebind-owner.txt；原始证据ssap-server-output-hardware-20261123-r1。

device-server-query.json v3冻结SSAP同槽转交修复4642ea83，r2两端SDK/manifest/组件
源一致。两个物理client/server映射各1轮/40s UART/0PCM源/0RF/0retry，首实际故障
停止，必须新TM_HANDOFF_RETIRED与原能力查询/正常退休共同通过。配置本身无设备
操作，执行既有serial_flash/control_campaign会烧写/nRESET301/305并保留候选；
不操作309/E310。原r2队满FAIL及未执行第2槽不变；结果在artifacts/ws63-audio/
ssap-tm-handoff-hardware-20261123-r1。用途、依赖和只读复现见上级README/ssap-prebind-owner。

device-server-query.json v2实际执行：仅client301/server305第1槽；两次应用烧写/
一次带真实held-reset的40.184s观察。扫描选中标准广播、双端父连接、radio终止/删除
交接有证；server预绑定共享SSAP槽耗尽，client断链，能力查询/PCM未完成。整轮FAIL，
第2槽未执行，0通信重试/0PCM源/0RF。两端失败清理与只读native/SSAP/watch/HCI点检
退休、CPU恢复；保留0bf11df9 query候选。r1采集准入拒绝和未连接watch遗留原FAIL保持。

`device-server-query.json`冻结1b35049b标准广播已知对端服务端与候选连接客户端。
两种301/305物理映射各1轮，40s观察/0PCM源/0RF/0retry，第一异常停止。只到真实父连接、
0605/0606及PCM能力查询和正常断开，非任意配对/配置/PCM；旧固定对端回归保留。
依赖、构建和只读观察命令见上级README.txt和docs/ws63_audio/device-discovery.md。
运行既有serial_flash/control_campaign会烧录应用并nRESET301/305，保留候选；不操作309。
固件/原始UART/全部失败在artifacts/ws63-audio/device-server-hardware-20261123-r1。

`pcm-core-dispatch.json`固定2fe75027的现有核心TX dispatch时刻复用诊断。相对已修复
terminal-snapshot B仅新增--pcm-core-dispatch，不增加读钟；保持源/PCM/无线/cache/
r1/2ms/credit及全部原安全门。A为原映像只读对照，本批仅B G305/T301、B G301/T305
各1轮，每端两代名义3s源/40s UART观察/0retry，首原安全故障停止。输入是已冻结双
SDK/manifest/签名及当前静止设备回执，输出到artifacts/ws63-audio/core-dispatch-
hardware-20261123-r2；复现/依赖见上级README.txt和source-host-job-budget.md。
现有serial_flash/control_campaign会烧录/复位301/305及退休后只读TaskCB；保留候选，
不操作309/E310。配置/离线工具无设备操作，不把dispatch或记录完整算作PCM质量通过。
执行收据：2/2固定角色完成、0retry；32同owner dispatch、16同票接入交集完整。
2394生成/1279正式且消费/1098补零，32回调CRC匹配，两轮原质量仍FAIL。8正常STOP/
25尾帧全消费，再次START/RELEASE/资源/credit/整映像/TaskCB核对通过；保留G301/T305。
实际源首末2.985973–3.040491s，40s仅观察，无RF/校准E2E或性能A/B结论；证据见上述
目录及docs。只读accounting/dispatch-accounting复现不会访问设备或改变原FAIL。

`pcm-terminal-snapshot.json`冻结823f469a的终止receipt/env同锁快照修复。A保留上一
RX-wake B映像作为回滚/只读对照，本批仅执行B：G305/T301、G301/T305各1轮；每端两
段名义3s源、40s UART观察、0重试，首个原安全故障停止。保持320B/10ms、cache/r1/
2ms/credit/PHY及现有观测，唯一生产C差异native_channel.c。使用existing build_audio
和serial_flash/control_campaign，输入两node冻结build/hash、输出原始UART/资源及
映像回读到artifacts/terminal-snapshot-hardware-20261123-r1；依赖/命令见上级
README.txt及docs/ws63_audio/source-host-job-budget.md。配置与离线复核不访问设备；
执行matrix会烧录/复位301/305、短时退休后只读TaskCB，保留候选；不操作309/E310。
这是新有限修复验证，不是旧ABBA第四槽、重试、RF互通或完整质量验收。
执行收据：2/2完成、0retry，四板端正常RELEASE/资源/整映像/TaskCB通过；两轮原质量
仍FAIL，32回调CRC独立匹配，不是RF CRC。原3/4失败矩阵不变，修复B保留G301/T305。

`pcm-period-cost.json` now freezes sourceed3b9f42 complete-SDU submit SRAM B
against exact c2945a1a prepare-SRAM A images. Both retain v2 six-mark/push
observation and secure320B/10ms. Fixed ABBA: A301/B301/B305/A305 (G serial),
one round each,two nominal3s sources/board,40s UART observation,zero retries.
Only nine existing submit/collection functions move to the same SRAM copy section;
no C statement,guard,window/cache/r1/2ms/credit/PHY/source/STOP policy change.
First original safety failure stops later rounds after both resource snapshots.
Independent actual selected SRAM function bytes are required before continuing.
WILL flash/reset301/305;309/E310 unused. Dependencies/inputs/outputs:README.txt.
Historical prepare-SRAM freeze4b4eee21/prepare-sram-20261121-r1, original v1
9f118ac23/period-cost-20261121-r1 and v2 b4ec8e81/eeq-push-20261121-r1 remain.
Raw FAILs are not overwritten. Placement/push return is not WCET/HW/RF/PCM proof.
Execution receipt: submit-sram-20261122-r1,4 fixed attempts/0 retries but only
3 media rounds; last A305 failed before child READY. Both B roles retired
safely; original quality remained FAIL. Media ABBA is incomplete,B not promoted.
Final devices retain A T301/G305,code and full Flash readback verified. No rerun.

`pcm-tx-window.json` freezes source954af78b native single-PDU cutoff diagnostics:
G301/T305 then G305/T301,one round each,two nominal3s streams/board,40s UART
observation,zero retries,stop on first original safety failure after both resource
snapshots. No scheduling/format/cache/r1/2ms/credit/PHY/result changes. New counter
metadata is not quality acceptance; old FAILs retained. Existing serial_flash and
control_campaign WILL flash/reset301/305 after quiet preflight;309/E310 unused.
Exact artifacts,hashes,source durations and review commands:source-host-job-budget.md.

`pcm-body-rx-checked-copy.json`冻结8轮重复两角色对照，A为5f3b4924原字节RX复制，B
仅新增`--pcm-rx-checked-copy`（identity cacheOFF）。每端两代名义3s/40s观察，时限/PHY/
布局/credit不变；依赖、输入输出、烧录/复位及退休读回副作用见工具README.txt。
原始日志/固件在artifacts，保持历史FAIL，不以ROM调用边当质量或互通证明。

`pcm-body-retained-identity.json`冻结8轮A301/B301/B305/A305/A305/B305/B301/A301，
每端两代名义3s/40s观察。A为5f3b4924原保留BODY，B仅启用既有纯身份memo及两个STOP冷
收据；明确镜像哈希、额外参数与失败停止规则，非质量通过配置。依赖、输入输出和
烧录/复位/退休后读回副作用沿用工具README.txt；原始结果留artifacts，不操作309/RF。

`pcm-body-host-history.json`：现有retained BODY显式启用旧Host阶段/history记录，固定
G301/G305/G305/G301、每端两代3s/40s观察。依赖及build/campaign/flash/退休快照副作用
同下；不新增媒体检查点、队列或任务，不改时间/无线/封装。完整prefix不足时保留UNKNOWN，
不得当根因/CPU时间；精确源码和镜像须在实际运行前冻结。

2026-11-19 `pcm-post-flush-rearm.json`：现有正式BODY/ready-project的固定4轮有限功能
回归，G301/G305/G305/G301，每端两代名义3s/40s仅观察。现有build_audio/control_campaign
和retired-only快照入口，依赖/设备副作用同下。新版本在flush后重查原绝对期限；不改无线、
缓存、r1、2ms、credit或线上字节。每批须先冻结源码/镜像/正常静止和实际角色身份，失败
保留、不重试凑通过。不是AB因果对照、RF/第三方或质量验收豁免。

`pcm-body-control-ready.json` uses the SAME `--pcm-body-control-service` flag
with semantics/metadata v2. Its resolved arguments, A=fffe control-OFF/B=v2
images and A301/B301/B305/A305 order retain the original time/radio/PCM setup.
V2 reads the existing held target first: empty/future can only defer; due or
exceptional RX state still goes through the fresh complete delivery guards.
Six additional readiness counters and a304-field retired snapshot record the
call partition, never an SDU, timing bound or quality verdict. Build/offline
commands do not access devices; existing flash/reset/capture effects are in
the parent README. The parent v1 failures below remain unchanged. No v2
quality/capability acceptance is implied by model or build results.
Actual95facd5e trials retained all4 FAILs: A367/B368 formal=consumed;
1837 empty/future queries deferred, but admission-late remained10/19.
Keep v2 OFF; this proves the readiness path, not reliable net improvement.

`pcm-body-control-service.json` pins source813f/v1 and adds only `--pcm-body-control-service` to the
source-priority recipe. Its resolved arguments, parent SHA, A/B images and
fixed A301/B301/B305/A305 sequence preserve all radio/time/cache/credit choices.
Two guarded held-SDU checkpoints reuse the existing BODY service after LLCP
and auth; neither takes native FIFO data. Incomplete held SDUs retain their
original LOST deadline. Typed paired metadata, cold call ledger and two new
retired scalars distinguish selection from actual SDU delivery. Use the same
build command pattern below with fresh output names; do not add extras twice.
Build/offline work is read-only to devices; flash/reset/campaign and retired
debug capture have the effects described in the parent README. This is an
isolated engineering candidate, not a supported capability or quality claim.
The fixed 813f523a trial retained every FAIL: A365/B355 formal=consumed;
less dispatch-late came with more admission-late. Keep this candidate OFF;
results and evidence limits are in docs/ws63_audio/post-phase-budget.md.
Its historical flag must be built at that pinned source; the current flag
implementation emits v2 and cannot silently reproduce a v1 image.

`pcm-source-priority.json` adds only `--pcm-source-priority` to the previous
native-frontier/pre-TX BODY candidate. Use its resolved `arguments` once with
build_audio.py NEW --control-node1/2, serial builds; do not append the extra
arguments again. The fixed A301/B301/B305/A305 images retain the same PCM,
radio, A/R, cache,2ms,credit and native3clock observer. It changes when the
already-due source poll/flush is serviced, not the absolute source axis or
accepted collection window. Explicit typed metadata/cold endpoint ledger and
source-phase/retirement evidence apply. Build/offline commands do not access
devices; existing flash/reset/retired-readback effects and dependencies are in
the parent README. No capability, latency, quality or M0-M5 completion claim.

`pcm-body-native-frontier.json` fixes the existing pre-TX BODY candidate plus
`--pcm-tx-native-frontier`, full resolved `arguments`, prior recipe SHA, signed
images and G301/T305 then G305/T301 diagnostic runs. Build with the same JSON
`arguments` example below and new node1/2 output names; do not append
`extra_arguments` again. Only the existing native rejection observer is enabled,
not a new radio/profile capability. Three extra native clocks are intrusive;
do not compare these rounds with observer-OFF as an unperturbed performance
benchmark. Strict paired metadata, fixed first4 rejection ownership/reached
clocks and ordinary retired output apply. Build/offline tools do not touch
hardware; existing flash/reset/readback effects are documented in the parent
README. No acceptance threshold is changed.

`pcm-pre-tx-ingress.json`复用source-flush同三时钟/H2000/正常OPEN/PCM320配置，
只追加默认OFF `--pcm-pre-tx-ingress`，固定A1f/B新四轮及镜像SHA。原budget1
native RX在public TX前多一次准入，不在前置阶段执行应用；原后置派发不动。
counter/分段解释由typed manifest决定，不能把新scope的preRX+TX段称纯TX/CPU。
输入/依赖/输出及flash/reset效果见上级README；配置/构建不操作设备。

`pcm-source-flush-phases.json`复用上一个Host预算recipe（H2000，正常A8125/R6500），
不追加业务参数；新构建POST+BODY task自动声明source_flush_version1。固定两角色
各1轮，仅在原4份source/R1记录加3个任务时钟，原始区间可对账，不新增队列。
固件/工具/文档的实际验证范围见上级README及post-phase-budget.md；采样有扰动，
不宣称性能、WCET或协议验收。配置/构建不操作设备，烧录/复位/退休读取沿旧工具。

`pcm-body-host-budget.json`复用`pcm-body-rx-chain.json`固定SHA及其父arguments，
追加`--pcm-body-host-budget-us 2000`；默认policy1/1000us，候选policy2/2000us。
这是未验证输入的正常OPEN A/R求解对照，不是本地r1/2ms改动、产品能力或AUTO。
配置固定两臂signed/ELF SHA和A301/B301/B305/A305四轮；两SDK串行，1000ms为G
STOP触发，30s为观察而非源持续时长。构建不操作设备；烧录/复位/退休读取的
既有工具与设备效果见上级README及docs/ws63_audio/post-phase-budget.md。

# 可复现的隔离构建参数

`pcm320-baseline.json`保存此前build-llcp-token-pcm320-node1-20261108-r1的完整业务
参数和driver SHA，供当前map修复后的320B回归复用：16kHz、LE16单声道、10ms、
60ms缓存、名义3000ms源、ready-gate、20个父事件lead及5000ms父超时。默认无线/
门槛/credit沿用当前实现，不用1440B压力档代替；有限源不代表持续PCM或M5通过。
读取`arguments`传给同一个build_audio.py（下方Python例可将配置文件名替换为此
文件，并省略`variants`部分）。`expected`用于核对构建清单的实际格式/长度/周期/
缓存/时长，参数编码和构建成功不是硬件支持证据。配置/构建不操作设备，烧录和
采集仍由明确会复位/写设备的既有工具执行；本阶段先过空ISO map矩阵再运行PCM。

`pcm-secure1440-timed.json`复用公开`build_audio.py`，集中保存已构建的共同参数及
baseline/core_scan/labels及新增runtime_labels独立选择。它是实验配置，不是支持能力声明；包括48kHz、
LE24单声道1440B/10ms、60ms接收缓存、两次名义3000ms源及本地观测。声明H3000/E0不
等于已证明的Host/物理时钟上界。原320B/10ms和640B/20ms仍按工程主线保留。

依赖Python3和现有SDK/交叉工具链。在仓库根目录运行，换用未使用的输出名和节点：

```sh
python3 - <<'PY'
import json, subprocess, sys
from pathlib import Path
p = json.loads(Path('tools/ws63_audio/configs/pcm-secure1440-timed.json').read_text())
subprocess.run([sys.executable, 'tools/ws63_audio/build_audio.py',
                'NEW_LABELS_NODE1', '--control-node', '1',
                *p['arguments'], *p['variants']['labels']], check=True)
PY
```

节点2将名称及`--control-node`改为2；两个SDK串行构建。`baseline`不附加新功能，
`core_scan`只启用默认关闭的空槽候选，`labels`只启用0x23/0x24参数标签交互，
两者分别验证，不把任意组合视为已测试。该参数清单已与fa351dcf下六个实际构建的
完整参数逐项比对；这些既有构建先于配置文件，不能声称当时已从该文件读取。

配置本身只保存参数；上述命令仅构建并输出artifacts内的源码快照、ELF/map/bin/
签名包/清单，不烧录、不复位、不改变设备。设备操作仍由已有serial_flash及
control_campaign单独执行。详docs/ws63_audio/core-idle-scan.md及iob-parameter-update.md。

`runtime_labels`在labels之上加`--iob-runtime-exercise`，默认关闭。在当前同一Host任务
中，等实际收发活动并延后500ms，每段流定义一个新标签，两段后停止；不改变当前
无线/PCM几何、不执行0x25/26，也不是AUTO。它的新构建与硬件结果须单独核对，不能
借用上述fa候选或旧OPEN-only结果。依赖、运行方式及设备操作边界与上文相同。

`parameter_timing`只在runtime_labels上增加默认关闭的有界计时。六组固定记录分别
观察packet编码/打印、终态scope打印、完整validate，区分无媒体和TX或RX活动阶段，
在已退休报告入口输出。保持原2s事务、2ms本地门槛、B60ms和全部无线/PCM参数；
不是日志抑制或性能优化。计时的有效性和仪器开销须独立报告，有限max不能当上界。

`retired_trace` adds `--iob-retired-trace` to `parameter_timing`: identical
finite PCM/radio/cache/thresholds, control bytes and terminal results copied
into bounded parent storage and printed at the existing retirement hook.
Default remains off. Offline `parameter_evidence.py` requires
`--runtime-exercise --parameter-timing --retired-trace --retired-render` for new
`pcm_retired_render_version=1` builds (legacy render0 omits the last flag);
record overflow or policy mismatch invalidates observation. This config does
not itself touch devices; flash/campaign commands do. Hardware comparison and
cache gradients remain separate experiments, not a declared low-latency mode.

`cache60`/`cache40`/`cache30`/`cache20` add an explicit receive-cache profile to `retired_trace`.
They retain the same PCM/radio/2ms/pools and exercise normal SSAP configuration.
The value is shared by configuration, receiver budget and playout, not a runtime
switch API. `cache60` is the explicit parameterized control; missing flag remains
historical60ms. `cache40` has finite alternating role-exchange observations,
not declared low-latency support or M5 acceptance. `cache30` continues the same
controlled gradient after those observations; eight finite role-exchange
trials are recorded in receive-cache-gradient.md, with original quality FAIL
and no E2E acceptance. `cache20` continues this controlled gradient, without
changing the radio or diagnostic timing; no20ms hardware result yet. Independent checks
use `receive_cache_evidence.py` with selected UARTs and both build manifests;
building/offline checks do not touch devices, flash/campaign commands do.

`phase250`/`phase500`/`phase750` extend `cache60` only with
`--iob-diagnostic-phase-ms`. These are diagnostic active-request delays after
four TX returns/four periodic deliveries; they do not change OPEN, radio,
receive buffer, r1,2ms, pools or credits. Default flag absence retains the old
500ms schedule without the new phase record. Each explicit build reports
actual arm, eligibility, accepted request and finish at retirement, not air
time. Normal T remains the passive responder; this is not an all-passive mode.
Build/offline tools do not access devices; flashing/campaign commands do.
Current phase models are separate from hardware and timing acceptance.

`phase500-rx-chain` keeps all `phase500` protocol/media values and adds only
`--pcm-rx-admission-trace`. This private default-OFF diagnostic changes fixed
metadata and bounded local TCXO work, not the PCM or controller queue counts.
Use `parameter_evidence.py --rx-admission-trace` with the explicit phase500
arguments and paired manifests. Its publication interval starts after the
checked copy/layout capture, not at RF arrival. Invalid/missing samples fail
observation and do not change media decisions. Compare observer OFF/ON at a
safe boundary before drawing timing conclusions; hardware is not yet verified.


`phase750-rx-chain` uses the same observer as `phase500-rx-chain`, with the
already defined750ms diagnostic arm delay. It is intended for a same-phase
observerOFF/ON check after the ongoing phase matrix, not a new radio profile.
Configuration specialization does not rerun or promote inherited host models.

`sle-control.json` is a separate normal SLE/SSAP regression recipe. `ssap`
checks discovery/properties/configuration/method/event transactions without
creating an ISO link or generating PCM. `iso_lifecycle` additionally exercises
normal configured OPEN/RELEASE on an empty native ISO link, without PCM.
Neither fixture reports an absent channel as opened or an empty frame as PCM.
Use the same Python build example with this JSON, a selected variant and node1/2;
standard `control_campaign.py` captures the installed pair. Input is this recipe
and current SDK; output is retained manifests/ELF/images and control results.
Building does not touch devices; serial_flash overwrites the application and
resets, control_campaign resets/captures. These scoped regressions do not cover
all ordinary SLE services, security, audio coexistence, recovery or long runs.

`rx_entry` extends `phase750-rx-chain` only with `--pcm-rx-entry`. It moves one
bounded native RX admission opportunity to the owning Host entry, after held
periodic work and before bulk control. Normal full polling and all guards still
follow. It keeps the observer ON, 750ms diagnostic delay, 60ms cache, radio,
r1/local2ms, queues and credit fixed. This is a default-OFF execution candidate,
not a declared supported mode or late-frame acceptance rule.

```sh
python3 tools/ws63_audio/control_campaign.py --help
python3 tools/ws63_audio/parameter_evidence.py G_SELECTED T_SELECTED \
  --runtime-exercise --parameter-timing --retired-trace --retired-render \
  --diagnostic-phase-ms 750 --admission-phase --rx-admission-trace --rx-entry \
  --g-build G_BUILD --t-build T_BUILD
```

Generate build arguments with the JSON-loading Python example above, replacing
`labels` with `rx_entry`; `build_audio.py` is device-free.
Capture/flash commands retain their documented reset/write effects. Offline
verification does not operate devices. Both endpoints must have the same typed
execution policy; ON requires retired `RX_ENTRY_SCOPE` and exact owner/counters.

`zero60-off` is the existing explicit500ms/RX-chain60ms configuration.
`zero60` adds only default-OFF `--pcm-zero-trace`; `zero20` then changes only
`--pcm-receive-cache-ms` to20. RX-entry ordering remains OFF. These are isolated
metadata/cache experiments, not declared new capabilities or acceptance.
Use the JSON build example above with the variant name. Existing authorized
flash/capture tools modify/reset devices; build and `zero_trace_evidence.py`
are device-free. See tools README for per-zero inputs, outputs and limits.
`native_tx_contract.ld` 是 `native_tx_contract.py` 的隔离 QEMU 链接配置，
用于实际 C 发送适配与固定原厂构造器组合。它将测试 EM 放在 `0x49010000`，
不是板端固件链接脚本，不能用于烧录。命令和依赖见上一级 `README.txt`。

`native_schedule_contract.ld` 属于隔离的软件指令组合验证。原 ROM 检查／更新片段
保留原地址和字节，以便执行其固定补丁调用；优先级、日志等函数是明确的夹具。
C、原厂函数和测试 RAM 使用独立测试区，断言容量边界；不是板端链接布局，禁止
烧录。使用方法、输入输出及局限见上一级 `README.txt` 的 native scheduler 条目。

同一链接脚本的显式 ROM-duration profile 还将原始 `es_dur_params` 和 ES 表放在
固定软件 ABI 地址，并执行对应原 ROM 段。`KEEP` 防止只通过绝对寻址使用的段被 GC；
空 profile 不增加这些块。共存入口仅有有界寄存器观察后转发，原厂状态处理器在 vendor
测试区执行；最下层共存状态适配器仍为缓存夹具。完整命令见 README.txt 的
`--duration-mode rom`，不用于板卡，不是 Wi-Fi 共存验收。

`pcm-body-block-start.json` records the fixed8 A/B matrix declared before its
first flash. Base arguments produce the secure periodic BODY/task-service/v4
report baseline; `variants.block_start` adds only the explicit F=B candidate.
F=B+4 control images in this experiment are the frozen42c8b20b builds, not
new images rebuilt at the current HEAD. `frozen_images` contains exact signed,
ELF and manifest hashes; rebuilding may yield different images and must not
claim identity with these original trials. Read the arguments with the same
build_audio.py example above, choose node1/2 and fresh artifact names. Builds
are serial; configuration/building alone does not operate hardware. No new
execution framework or second sender is introduced.

Physical tests use existing serial_flash.py/control_campaign.py and retired
periodic_native_snapshot.py, with effects listed in the configuration. Each
next reset requires the prior fixed resource proof0 and CPU resume; new faults
stop the matrix. No force-free or implicit retry. BODY3/native323/MIC4/TXPD327,
PCM320/10ms, cache60ms/r1/local2ms/credit2/PHY remain fixed. Allocator headroom2 / frame headroom0 means
allocator P0=B+2, final F=B, PCM D=B+3, not an invented linked identity header.
All original PCM failures, finite source durations and missing RF/third-party/
SDK restart/recovery evidence are retained; no full M0-M5 or AUTO conclusion.

`pcm-body-rx-chain.json` reuses the SHA-pinned `arguments` of the block-start
config, without its block-start variant, then appends only the existing
--pcm-rx-admission-trace flag. It records the two real F=B+4 builds/source and
role order. Read base configuration as a sibling file, verify its SHA, and
concatenate base['arguments']+config['extra_arguments'] in the same build_audio
example. This JSON is an explicit recipe, not a new generic config executor.
Four recorded failure slots and all original media gates remain unchanged;
uncaptured failures stay UNKNOWN. Config/build do not touch devices; flashing,
campaign reset and parked snapshot effects follow existing documented tools.

`pcm-periodic-single-fragment.json` records four actual A301/B301/B305/A305
trials. Both arms resolve the existing SHA-pinned body-rx-chain recipe with
no extra arguments; the difference is the frozen source/images, only production
core/audio_periodic.c. Do not rebuild the old arm at new HEAD and claim image
identity. It records source trigger1000ms and30s observation separately. JSON
and builds have no device effects; existing explicit flasher/campaign/parked
snapshot effects and authorization apply. Original FAILs and failed-prefix
censoring remain; this config is not an advertised mode or M0-M5 acceptance.

`pcm-tx-accept-prefix.json` freezes four normal retained BODY captures after
6392f078: G301/G305/G305/G301, two nominal3s sources/board and40s observation.
It reuses the exact existing native-frontier flag and does not change PCM,
BODY/layout, radio, source priority, cache, collection or delivery deadlines.
The new typed accept-prefix revision copies the first4 accepted native timing
records before overwrite. This is integrity/attribution evidence, not a
performance arm, all-frame coverage or an RF/air-success verdict. A missing
native record cannot change an already-accepted business submission. Stop on
unresolved lifecycle/resource debt or missing prefix evidence; no retry/force
cleanup. Normal capture flashes/resets the authorized301/305 boards; readonly
evidence replay does not. Existing source/SDK commands and final ELF/manifest/
image hashes are pinned in the config and tx-accept-prefix-software artifacts.

`pcm-tx-irq-cost.json` inherits the previous accepted-prefix320B/10ms retained
BODY settings and adds only --pcm-tx-irq-cost. Four G301/G305/G305/G301 captures,
two nominal3s sources/board,40s observation; no performance A/B or RF verdict.
The input kernel object's weak empty cost hooks and final dispatch edges are
pinned/audited, and a task hook is borrowed only from an empty existing slot.
Only first4 accepted prefixes are stored; nesting/owner/clock/overflow failures
invalidate observation, never change the business acceptance result. IRQ and
non-Host residence may overlap; residual wall time is not CPU time. Capture
flashes/resets301/305 and takes retired-only snapshots. Evidence replay is
read-only. Stop on unresolved debt or missing new evidence; no forced cleanup.

`pcm-ready-projection-abba.json`: fixed A301/B301/B305/A305 comparison, each
endpoint two nominal3s sources and40s capture. A is frozen7c74e9d1; B adds only
explicit complete-before-projection policy. Keep the actual standard BODY,
alignment, PHY/security, r1/2ms/60ms/credits and IRQ observation unchanged.
Requires normal retirement/quiet before flash/reset or reuse; device effects
are authorized301/305 application flash/nRESET and retired-only halt/read/resume.
Late bind remains Host-after-target evidence, not on-time delivery. Preserve
all FAILs; stop on missing lifecycle/resource/selected observation evidence.

`pcm-body-relay-source.json`: four fixed R301/R305/R305/R301 retained encrypted
periodic BODY captures. Reuses security-event arguments plus only relay-source;
two nominal3s source epochs/board and40s observation. Explicit relay1/job2 mode
joins producer/public-copy/Host witnesses and per-START deltas versus lifetime
counters. No media, F/D, r1/2ms/cache/credit/radio or acceptance changes. JSON
and build only are device-free; existing flasher/campaign/retired-only snapshot
tools retain authorized301/305 app flash/nRESET/halt-read-resume effects. Stop
on unresolved retirement or missing selected evidence, retain every quality
FAIL. Not a public capability, RF/interop, WCET or M0-M5 completion statement.

`pcm-body-relay-handoff.json`: four new fixed H301/H305/H305/H301 images after
removing the legacy pre-generation full poll from relay Host import. It is not
a continuation of the stopped3ef92899 matrix (only round1 executed). Same args,
320B/10ms/BODY323/MIC4/layout/cache/r1/2ms/credit/radio; fresh session and guarded
TX checks remain in the explicit flush. Explicit retained owner-v2 receipts
join failure phases, with legacy results untouched. Build/JSON no device effects;
existing authorized flasher/capture/retired-only snapshot effects apply. Two
nominal3s source epochs,40s observation, original quality gates and stop rules.

`pcm-body-client-t.json` freezes four original BODY CANCEL observations with
application node1/client negotiated as T via normal SDK announce role, node2/G.
`client_serial` identifies the application initiator; `G`/`T` are separately
verified radio identities, not aliases for node numbers. Order client301/305/
305/301, two nominal3s streams per endpoint,40s observation. Same PCM320/10ms,
F=B+4,60ms/r1/2ms/credit/radio as the retained CANCEL control. Keep original
quality FAIL; require actual LLCP/READY/native roles, normal retained START,
CANCEL/DRAIN and safe retirement before another attempt. No retries or role
memory writes. Build recipe itself has no device effects; existing flash,
reset and retired snapshot tools retain their documented301/305-only effects.

Actual `pcm-body-client-t.json` run stopped after round3: G301's first STOP
had an empty DRAIN tail, so the frozen per-window nonempty coverage failed.
Round4 remains unexecuted. Six T-local CANCEL windows were nonempty; all
normal control/retirement evidence and separate13-field resource reads were
quiet, but neither coverage FAIL nor PCM quality FAIL was waived. See
stop-tail-policy.md and application-radio-role-hardware-20261120-r1 evidence.

`pcm-body-due-first.json`: eight fixed ABBA/ABBA entry-order observations,
client/T301,301,305,305,305,305,301,301; G is the opposite board. A is retained
9ee429b3/r2; B adds the default-OFF held-first option from2b0a3ade/r2. Same
PCM/radio/r1/2ms/cache/credit/layout, two nominal3s sources,40s observation.
Preserve original quality and nonempty-tail coverage FAIL. An empty peer DRAIN
may have normal lifecycle/retirement proved independently, with coverage left
unexercised; missing local CANCEL or selected B pass evidence, parent faults,
timeout or nonquiet resources stop the matrix. No retry/forced cleanup. Recipe
itself is data; existing flash/reset/retired snapshot side effects apply only
on authorized301/305. Models/SDK results are separate from hardware.

Actual held-first matrix: all8 fixed attempts completed. B stays default OFF
and is not promoted: formal3243/consume3203/zero1513 versus A3903/3863/867;
software admission/dispatch late also increased. All original quality FAIL
retained. A4 had an empty peer DRAIN tail, kept as unexercised nonempty
coverage with normal retirement independently proved under the frozen rule.
Native8790 collected includes8788 programmed retirements UNCONFIRMED and2
local queued expiries before programming; not air failure. Final installed
images are A/T301/G305 after normal RELEASE,13 quiet resources/credit2.
4018 inputs sealed; scope and commands in post-phase-budget.md. These finite
source segments do not satisfy long-run/quality/E2E/RF/M0-M5 acceptance.
`pcm-body-media-update.json` freezes four T-client BODY/update rounds:
T301/T305/T305/T301, two nominal3s source generations per endpoint,40s observation,
zero retries. It adds only the explicit BODY/MEDIA intersection to the existing
client-T retained relay/ready/CANCEL recipe. `build_audio.py NAME --control-node N`
with this `arguments` list builds without device access; the existing flash,
control campaign and retired-only snapshot commands retain their documented
flash/nRESET/halt-resume effects (parent README.txt). Requires the existing SDK,
compiler, Python dependencies, J-Link/OpenOCD and frozen original backups.
Outputs, firmware, UART and readbacks belong in artifacts. No RF cable changes.

This is phase-only normal0x25/0x26, not geometry/AUTO capability. New metadata
`pcm_body_media_update_version=1` is mandatory on both endpoints; default BODY
continues rejecting unselected MEDIA. Link audits require the actual accepted
timeline, same BODY publisher and canonical shape guard in addition to the old
native installer/prefix/readback paths. CLI/tool models do not establish SDK or
hardware success. Stop further flashes on missing retirement/resource proof;
preserve every failed round. Formal PCM quality, STOP/START, safe credit return,
actual update readback and post-retirement formal RX are separate verdicts.
`pcm-body-media-supply-diagnostic.json` resolves the unchanged arguments from
`pcm-body-media-update.json` and freezes ONE T305/G301 two-generation observation.
The validation matrix stopped on its first round; this separate opposite-role
diagnostic neither executes nor relabels its unexecuted rounds. Same firmware,
PCM/radio/time/credit, nominal3s per segment and40s observation, no retries. Keep
continuous-supply/quality FAILs; normal control and quiet resources remain safety
gates. Existing build/flash/control/snapshot commands and dependencies are in
README.txt; this can flash/nRESET only301/305 and halt/resume after retirement.
Raw data/frozen resolved commands go in artifacts, no RF wiring or full pass claim.

`pcm-body-tx-reject-cost.json` freezes an isolated two-role diagnostic derived from
`pcm-body-media-update.json`, with only `--pcm-tx-reject-cost` added. It is not a retry
of an aborted quality matrix. Build via its `arguments`, then use the existing
serial_flash/control_campaign commands (these flash/reset the authorized boards).
Two 3s source segments per endpoint and 40s observation are distinct durations.
All quality/supply failures remain; a next role requires independent safe retirement.
Inputs are matching frozen node1/2 SDK builds, outputs remain artifacts/ws63-audio.

`pcm-input-single-lock.json`: same-source A(two metadata/native lock sections) and
B(one final native owner lock), fixed ABBA and both role mappings, no retries.
`arguments_A`/`arguments_B` are build_audio argument arrays; B adds one explicit
flag, all media/window/cache/radio inputs remain identical. Reuse the existing
flash/control driver (these commands flash/nRESET the authorized devices). Normal
retirement and resource snapshots gate progression even after a quality failure.
Preparation2 changes timestamp interleaving; compare selected-to-eligible and
acceptance/consumption, with actual IRQ-exclusion duration reported separately.

`pcm-source-clock-diag.json` freezes two role mappings for already-projected
window continuity, using unchanged `pcm-rx-pair-diag.json` build arguments.
No new policy flag: current PSK4M relay build declares diagnostic v1. Three scalar
extrema/latest records only, no full trajectory or physical clock calibration.
Two nominal3s segments per endpoint,40s observation,0 retries. Existing flash/
control/snapshot commands can flash/nRESET301/305; offline observer never does.
Safety/normal control/actual readback gates and old quality FAILs remain.

`pcm-defer-source-arm.json`: same-source A/B ABBA, both G/T mappings. B adds
`--pcm-defer-source-arm` only; no other clock/IRQ/handoff candidate. Existing
post-flush absolute selector remains mandatory; lifecycle poll is retained.
Retirement/wake-deferral ledger gates progression; original quality FAILs remain.
Uses existing build/flash/control/snapshot commands, flash/reset301/305 only.

The r3 run reuses immutable A first-core-fault images and builds B from identical
production/tool sources with the one existing flag; retained SHA/manifest checks
must establish identity, not commit labels alone. Old aborted r2 is not resumed.
Publication remains version0 for both arms, separately from wake deferral.
Freeze/results and real installed-image preflight receipts are recorded in
docs/ws63_audio/source-clock-continuity.md and artifacts/ws63-audio/.

`pcm-fault-origin-diag.json`: separate two-role first-core-fault diagnostic,
T305/G301 thenT301/G305. No wake-deferral/publication/TX-copy/internal candidate;
unchanged rx-pair base. Do not resume/relabel aborted ABBA. Existing commands may
flash/nRESET301/305 only after quiet preflight. Fault retirement is separate from
normal acceptance; original quality/map failures remain. No retries; actual source
spans must be reported rather than the40s observation window.

`pcm-source-trace-defer.json`: default-OFF diagnostic-placement ABBA, two G/T
mappings, two nominal3s source streams,40s observation,0 retries. A uses existing
parent-entry/source-slack2 recipe; B adds only `--pcm-source-trace-defer`. Existing
commands WILL flash/reset authorized301/305 after resource retirement; no309/RF.
Both snapshots precede owner interpretation. First native/core/map/resource fault
stops later rounds; original quality/empty-tail failures stay visible. Build and
Python observers do not operate devices. See source-host-job-budget.md for exact
boundaries, frozen inputs and the distinction between placement and performance.

The diagnostic-placement ABBA stopped2/4 at original native CANCEL2 gate on
G305; reverse mapping was not run,no retries. Do not resume. Candidate remains
OFF and unpromoted; quality failures retained. Current B T301/G305 receipt/ELF
and exact snapshot/review/reproduction are in source-host-job-budget.md.

`pcm-wire-codec.json`: fixed ABBA301/305 comparison of actual control-codec
implementation only. A uses frozen cancel-source SDKs, B85825ae1; otherwise
identical flags/PCM/wire/cache/deadline/credit/PHY. Two nominal3s streams,40s
observation,zero retries. Existing tools WILL flash/reset301/305 after quiet
resource/worker checks; native/core/map/resource faults stop later rounds.
Full original quality results remain separate, not waived. No309 or E310
operation; it does not replace the pending-authorized pcm-coupler-rf matrix.

`pcm-coupler-rf.json` retains the old9ec four-round experiment unchanged and adds
`followup_repaired`: exact8db MCS/history image identities, four finite role
mappings, unchanged320B/10ms secure media and a prestarted RX2 train. Status is
prepared/not-authorized/not-executed. New309 erase span ends3d8000 versus original
3d6000. Fresh double-read recovery and actual application partition evidence
are in rf-repaired-readiness-20261121-r1. This configuration grants no access;
existing hash/range guards deliberately still reject the new images. Receiver
side effects/commands/gaps/host-only launch semantics are in parent README.txt.

`pcm-parent-timeout.json` freezes one controlled initial-ACB timeout diagnostic
on the already installed A T301/G305 images. It changes neither firmware nor
media settings; it authorizes the existing campaign entry to reset/hold those
two CPUs and set/remove only its hardware breakpoints. Exact images, receipts,
wait windows and zero retries are pinned. This is not an ordinary PCM campaign
or a recovery/latency result; see `../README.txt` and `peer-cache-retirement.md`.

`pcm-parent-observe.json` selects the SAME prehost entry's normal observation:
G305 is armed before releasing reset on T301. It never holds T at a parser,
resets a running peer or injects a failure; one attempt/zero retries, fixed40s
window and20s retirement observation. Existing A images/media settings are pinned.
A hit captures the original native decision then resumes; no hit is explicitly
not a root-cause closure. Actual source duration/PCM and debugger perturbation
must be reported separately. No flash, RF or automatic-recovery claim.

`pcm-cycle-rejections.json` freezes the two exact e83aa011 SDK images and two
short role-swapped301/305 runs for existing STOP rejection-counter archival.
Same320B/10ms,cache60ms,r1/local2ms,credit2,PHY,MCS,phase/source/STOP policies;
no submit-SRAM promotion. Each role runs two nominal3s streams,40s UART observation,
zero retries. Stop later runs on the original diagnostic safety gates plus missing
or inconsistent new snapshots; original periodic quality FAIL stays visible.
Application-only erase-aligned write span [0x230000,0x3da000), inside the confirmed
application partition; original4MiB backups retain independently verified hashes.
No309/RF operation, no boot/calibration/NV/eFuse programming. See README.txt.

`pcm-submit-o2.json`: frozen three-function GCC scheduling ABBA, A G301/T305,
B same, B G305/T301, A same; four rounds maximum/zero retries. A reuses exact e83
images, B492fdd93 adds only --pcm-submit-o2. Two nominal3s sources/round,40s UART
observation; unchanged baseline media/window/cache/credit/PHY/STOP policies.
Existing app-only flash/control/resource/native safety gates apply; first safety
failure stops later rounds. Known original periodic quality FAIL is retained,
not an acceptance waiver. Manifest/image/archive/stack/whole-app readback
identities and raw logs are under submit-o2-20261123-r1. No309/E310/RF operation.
Result: all4 executed,zero retries. Mixed directional changes,no promotion;
A/B formal1350/1396,original quality allFAIL. Raw/independent evidence remains
under submit-o2-20261123-r1; this entry is retained for exact reproduction only.

`pcm-acb-timeout-passive.json` freezes the first natural reason28 pre-cleanup
prefix candidate, normal STOP PSK4M BODY on301/305 only. Two fixed role mappings,
two nominal3s sources per endpoint/round,40s UART observation,0retry; first actual
fault stops remaining rounds. Original protocol/quality gates unchanged. Hashes,
source,application [0x230000,0x3db000) and readback are explicit. This JSON itself
is data/read-only; using it with the archived explicit flash/campaign recipe DOES
write the authorized application and nRESET. No peer breakpoint/halt,309,RF or
peripheral operation. Retain firmware; preserve original backup and every failure.
No spontaneous trigger,PCM,STOP,RF or M0-M5 result is implied by a frozen plan.
See reconnect-manager.txt latest section and acb-timeout-passive-20261123-r1.

`pcm-irq-queue.json` freezes two role rounds on301/305 for maximum outer GLE
IRQ head metadata. Same320B/10ms PSK4M/normal DRAIN baseline,2 nominal3s sources
per endpoint/40s observation/zero retries. First original safety fault or missing
new evidence stops later rounds; original quality FAILs stay FAIL. No extra
TCXO/Controller alias or media-policy change. Table is NOBITS in ELF: actual
100B dispatch table and4B registration readback required with matched image/CPU
provenance. This JSON is data only; archived explicit flash/campaign recipe DOES
write application[0x230000,0x3db000) and nRESET. No309,RF or peripheral operation.
See source-host-job-budget.md latest section. No dispatch-count,CPU/RF/latency
or overall M0-M5 proof from an index step or a complete observer.

`pcm-relay-ready-priority.json` freezes producer readiness ABBA with exact signed
A IRQ-baseline and B producer10/Host11 images. Original BT/native task priorities,
single-slot leases,320B/10ms,60ms/r1/local2ms,credit,PHY,slots and phase stay fixed.
Order A G305/T301,B G305/T301,B G301/T305,A G301/T305;two nominal3s sources per
endpoint,40s observation,zero retries. Original native/map/core/retirement gates
remain,first fault stops later rounds;B also requires actual cold getter and
postflight TaskCB10/11/BT1 plus image readback. No RF/309 or response/WCET proof.
Config itself only describes inputs; `control_campaign.py` resets/runs devices,
`serial_flash.py` writes the authorized application. See source-host-job-budget.md.

`pcm-direct-phase-shape.json`: B G301/T305,A G301/T305,A G305/T301,B G305/T301,
fixed BAAB/zero retry,two nominal3s sources per endpoint,40s UART observation.
A exact IRQ-baseline images,B exact direct-field shape images. Both keep
producer25/Host11/BT1 and all media/radio/timing/credit policies. First real
native/map/core/resource/image/priority fault stops later rounds. No RF/309.
Manifest,archive member identity,actual ELF edges and application range pinned;
software equivalence is not hardware quality. Config itself does not operate
hardware;existing serial_flash writes application and control_campaign resets
and runs boards. See source-host-job-budget.md for evidence and remaining scope.
`pcm-source-release.json` freezes the 2026-11-23 finite source first-deadline-IRQ
diagnostic: one image pair, G301/T305 then G305/T301, two nominal3s source streams
per endpoint and40s UART observation. Zero retries; original native/map/content/
resource/image/TaskCB gates and first-real-fault stop remain. This does not waive
PCM quality or prove wake causation. Inputs include exact source, ELF/firmware,
archive and audit hashes. Existing build/flash/control_campaign/snapshot tools
are reused; executing the frozen hardware recipe burns application flash and
uses nRESET on authorized301/305. Offline config/readers do not access hardware.

`pcm-sdu-receipt-window.json` pins one G305/T301 receipt observer comparison.
Each board runs two nominal 3 s sources during a 40 s UART capture, with zero
retries. The prior same-role arithmetic campaign supplies the read-only
control. The existing capture driver and tools write the verified application
range and use nRESET. The separate postflight checks retirement, image and
task identity. The config itself is data. No 309 or RF capture is in this round.

`pcm-body-first-view.json` pins a G305/T301 comparison of reuse of the first
validated BODY view against the completed receipt-observer capture. The
existing capture driver writes the app range and uses nRESET. Postflight
reads resources, runtime code and the complete app range. The config itself
is data. One controlled round, no retries, no 309 or RF capture.

`pcm-body-first-view-230400.json` binds an independent same-role capture
after the first upload failure and verified 301 restoration. It uses the
same two signed builds with an initial 230400 baud for each app upload.
The original failed plan, terminal record and evidence index are preserved.

`pcm-rx-held-arm.json` freezes one G305/T301 encrypted 320 B/10 ms
diagnostic, with two nominal 3 s sources per board and a 40 s UART
observation. It pins the prior full-drain run, signed candidates and
the original checks. No retries. The archived capture driver writes
the application range and uses nRESET on the two listed boards.
Postflight reads back the app, running code, resources and tasks.
The JSON itself is data. See the held RX section in
`docs/ws63_audio/source-host-job-budget.md` for the offline reader and
integer arm-origin contract.

`pcm-rx-cover-retry.json` pins one further same-role comparison on
23121305/23121301 with the same encrypted PCM profile and original checks.
The candidate retains a later RX coverage request until an existing Host
checkpoint can reconsider it. Two nominal 3 s sources per board, a 40 s
UART observation, zero retries. The archived capture driver writes the
existing application range and uses nRESET. Postflight reads the signed
application and retired resources. The JSON and offline evidence readers
do not operate devices.
