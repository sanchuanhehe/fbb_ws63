# 4 MHz 固定对端的孤板发现清退

仅核对 G305（23121305，node1）和 T301（23121301，node2）。`solo.py` 只读文件，输出差分或 JSON，不导入原操作脚本，不访问设备，不签发刷写或复位许可。PAIRS 原窗口保留。旧 DUE 是板端前像和性能比较来源，未装载的 PAIRS 仅提供派生脚本及静态对照。

## 范围与证据

* 固件变更来自 `6201f4445`，实际构建来源为 `bcf8671ef`。核对 `build-host-relay-idle-node{1,2}-20261228` 中的控制源码、构建驱动、manifest、签名应用、ELF 和 FWPKG。签名 SHA256 分端固定，区间为 `[0x230000,0x3e6000)`，末尾分别补 512、320 字节 FF。离线期望和实板回读分别复核。
* 新 SDK 审查目录为 `artifacts/ws63-audio/relay-idle-sdk-20261228`。使用独立复核后的 SHA256SUMS 摘要，清单须包含 check.json 和 stack.json。静态栈、包表、完整工具树差异、前像、独占、原分区及本代真实静止状态另审。旧 PAIRS 因历史断代失败，禁止以本检查替换其准入或重用已消耗窗口。
* 新副本位于 `relay-idle-window-20261228/operator`。差分只限 install.py 的清退审查、采集尾部及证据绑定，以及 run.py 的终态补查。review.py 沿用原文。prepare.py 和 precheck.py 的身份、独立前置依据、冻结和计划须另行审核。此工具不修改上述文件。

## 孤板记录

沿用安装时本来就有的 84 秒、115200、独占和原有读超时，完整读完窗口。保留 `board/new/<序号>/solo.uart.bin` 和 `solo-window.json`，后者逐次记录单调时钟相对起止纳秒及字节数。最后一行必须完整。最终回执须在原界内完整读到，随后仍有至少一次读取并覆盖窗口末端。记录最长读耗时和间隙，未观测字节不能证明静默。与同轮写入结束、读回开始、回执、verify.json 及整区原件交叉核验。

原 `FAIL where=deadline` 始终保留。G 为阶段 2，T 为阶段 4。只接受首次、同一节点与同一代 Host 记录。phase 4 是停扫或停播请求受理。T 另有 phase 6 移除请求受理。两端须有空 prebind、连接和 HCI 退休、空父链记录、`PARTIAL_CONTROL_RETIRED generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0`，最后是 `DISCOVERY_CLEANUP node=N generation=1 phase=12 status=0x0 watch=0 irq=0`。阶段 11、缺行、重复、错序、越界或晚到活动均拒绝。阶段 7 的 Host 栈采样在清退前，不能证明后续峰值或无线任务空闲。

配对窗口保留原 60 秒、双端完整日志、原有一次且零重试和性能判据。正常终态核对原生断开及未发生 detach 错误。仅收到 FAIL 不能申请停核。清退证据独立于正式回调、2 ms 目标、有效消费、STOP、RELEASE、资源及 credit 对账。

## 只读复查

在仓库根目录运行。测试使用临时夹具和封存的旧 DUE、PAIRS 原件。后三项需要独立审阅的 SDK 清单摘要。preview 只向标准输出列出差分，review 比对新副本，evidence 须在两端实际退出、证据已归档后运行。

```sh
python3 -B -m unittest discover -s tools/ws63_audio/relay_idle -p 'test_solo.py'
python3 -B tools/ws63_audio/relay_idle/solo.py preview --sdk-sha "$REVIEWED_SDK_SHA"
python3 -B tools/ws63_audio/relay_idle/solo.py review --sdk-sha "$REVIEWED_SDK_SHA"
python3 -B tools/ws63_audio/relay_idle/solo.py evidence --sdk-sha "$REVIEWED_SDK_SHA"
```

## G305 旧 DUE 的只读发现状态

`discovery.py` 限 23121305，依赖固定 DUE 镜像、历史所有权归档、Python 3。
从根目录用 `python3 -I -B tools/ws63_audio/relay_idle/discovery.py history`
核历史，用 plan 生成读前计划。测试使用主机 Tcl，运行
`python3 -B -m unittest discover -s tools/ws63_audio/relay_idle -p test_discovery.py`。

capture-before 后跟独立核准的计划摘要，只用原 OpenOCD 经 AP1 读取
固定项目，需探针独占和 running 首尾。结果在
`artifacts/ws63-audio/relay-due-g305-discovery-before-20261228`，
verify-before 可离线复核。仅在前置一致且另有真实停扫记录时才考虑
plan-after、capture-after 和 verify-after。冲突返回 3 并保留现场。
不发 UART、不复位、不停核、不烧录。观察成功不授予写入许可。

## 旧 DUE G305 的停扫回执

仅限旧 23121305 的故障发现现场。依赖 Linux x86_64、Python 3、fuser、
已审核的 discovery.py 前样及原设备映射。根目录离线运行如下。

```sh
p=tools/ws63_audio/relay_idle
python3 -B -m unittest discover -s "$p"
python3 -I -B "$p/stopscan.py" plan
python3 -I -B "$p/stopscan.py" verify
python3 -I -B "$p/stopscan.py" pair
```

原始一秒检查在首读 64 B 时已中止，写入 0 次。原记录和原计划保留在
relay-due-g305-stopscan-20261228。后续独立八秒观察同样在写前中止。
其 64 B 前缀与首读相同，随后另有 77 B SYS INFO，记录在同级
relay-due-g305-stopscan-qualified-20261228。当前入口强制核验两次零写入。
只有 `send-once <已审核的计划摘要>` 实际打开 G 的 UART0。它不会复位、烧录、
启动 OpenOCD 或发送探测命令。端口锁、前后设备占用、115200 8N1 读回、
两条约十秒间隔的完整应用状态和第二条后的一秒静默均满足后，单次写入
AT+SLESTOPSCAN 加 CR，收三秒并恢复原终端参数。保留全部 sysinfo.uart，
只允许已见过的精确 64 B 前缀或无前缀。两条状态按完整格式解析，均需
at_recv 为零、无日志活动、已用和空闲合计 173508 B。旧的逐字节比较因
两条状态瞬时堆用量不同而在写前中止，见 relay-due-g305-sysinfo-20261228。
不主动设置 DTR、RTS，驱动开关端口的自动控制线行为另看实际接线。
只在上述设备的原有实验授权与排他窗口内使用。任何失败或短写保留原件，不重送。
新材料在 artifacts/ws63-audio/relay-due-g305-command-20261228/。
verify 仅复算串口过程。pair 需另行完成发现后样，核对同一启动、调度、UART 计数、
命令分发、管理器及应用回调。非独立 OK 仍返回 3。旧 stage 99 故障、
watch 归还、正常退出、设备恢复及新实验准入分别判定。

## DUE 两端故障隔离读数

只针对 2026-12-28 停扫回执后的 23121305 G、23121301 T，不能套用到重启后的设备。
从仓库根目录运行。依赖原有 DUE 封存件、系统 Python 3、GDB 和 tkinter 测试环境。
`fields.py` 只从历史 ELF/DWARF 和签名应用提取公开字段及代码见证。
`isolation.py` 依赖 `artifacts/ws63-audio/relay-due-calibrated-review-20261228/layout.json`。

```sh
r=tools/ws63_audio/relay_idle
python3 -I -B "$r/fields.py" | cmp - artifacts/ws63-audio/relay-due-calibrated-review-20261228/layout.json
python3 -I -B "$r/isolation.py" offline
python3 -B -m unittest discover -s "$r"
python3 -I -B "$r/isolation.py" plan 23121305
python3 -I -B "$r/isolation.py" verify 23121305
python3 -I -B "$r/isolation.py" verify 23121301
```

生成计划、重放与测试均不访问板卡。仅 `capture <序号> --reviewed-read-plan <计划摘要>`
会通过指定 OpenOCD 访问 AP1，校验六节点占用及运行态，不发 AT、不复位、不停核或烧录。
一次性输出目录为 `artifacts/ws63-audio/relay-due-isolation-<序号>-20261228/`。
用首尾主机时刻和板上启动自校准值核对 RTC 低字，保留固定 32768 Hz 的旧结果。
两种读数均不证明连续运行、回调静止或绑定释放。G 的残留 watch 仍是原始失败。

两板首点已采完，禁止重开。G 的 verify 返回 2，T 首点不符后停止，
verify 不会产出三点报告。保留两项失败。用 `python3 -I -B tools/ws63_audio/relay_idle/review_isolation.py`
离线检查首点、失败出口、当次启动时基及历史应用代码。需要 readelf，
不启用 -O。stdout 应与 `relay-due-calibrated-review-20261228/pair-replay.json` 相同。
不访问设备、不作为复位或部署放行。

加 `--owner-paths` 可在原始首点、DUE ELF、签名应用及旧 AP1 读回上继续核对
Host 派发、执行／取消及 SSAP watch 退休路径和 T 的正常断开回执。需要同样的
readelf 和原始文件。输出 JSON 到 stdout，不访问设备。
`python3 -I -B tools/ws63_audio/relay_idle/review_isolation.py --owner-paths`
应与 `artifacts/ws63-audio/relay-due-owner-paths-20261228/paths.json` 一致。
默认模式保持 12 函数的原始重放。扩展模式每端核 19 个，不授权开新窗口。

`python3 -I -B tools/ws63_audio/relay_idle/review_isolation.py --watch-routing`
复用以上文件和工具，另外验证 G305 在无 TL 时的预绑定入口、登记和 bind。
G 核对 25 个函数，T 保持 19 个。输出到 stdout，核对存档
`artifacts/ws63-audio/relay-due-watch-routing-20261228/review.json`。
`PYTHONPATH=tools/ws63_audio/relay_idle python3 -B -m unittest test_isolation` 回归三个模式。
不连接设备。预绑定仍在时，队列空和静止查询成功都不能解除原任务的所有权。

## DUE 两端 Host 进展的补充读数

仅用于旧 DUE 未经后续复位的 G305、T301。依赖前节封存件、系统 Python3、
tkinter.Tcl 与原只读 OpenOCD。复用 isolation 的固定地址，在两个读点分别夹读
Host 发布、执行、退还、队列头状态和时钟。额外读数不能解除旧会话持有。

从仓库根运行 `python3 -IB tools/ws63_audio/relay_idle/test_due_watch.py` 只测存档和夹具。
按如下方式导入（无设备访问），每端分别计算只读计划摘要。

```python
from pathlib import Path
import sys
sys.path.insert(0,str((Path.cwd()/'tools/ws63_audio/relay_idle').resolve()))
import due_watch as w
for serial in (w.G,w.T):
    spec,_=w.plan(serial)
    print(serial,w.sha(w.js(spec)))
```

仅在设备独占、旧启动未变且读数计划已独立核对后，才用系统 Python3 -IB 单独调用
`w.capture(serial, reviewed_sha256)`。每次只读一端，一次进程，两点，不自动重试。
不触发复位、停核、发送、写设备或打开 UART。输出到 artifacts/ws63-audio 下
relay-due-worker-序号-20261228。随后 `w.check(serial)` 离线重放，保留所有未决项。

## 故障启动的独立维护证据

原 PAIRS / DUE 失败保留。此分支隔离旧应用，不把 Host 工作进展或缓存空闲解释为
旧 watch 已退场；无法确认没有活动链、外部干预或其他占用时，停止在现场核对。
只使用既定 301/305、原 OpenOCD、Python 3 和已封存的回执。Tcl 主机测试还需 tkinter。

在仓库根目录执行离线审阅。将最后一行换成 `import unittest;unittest.main(module=None,argv=['check','test_quarantine','test_maintenance','test_maintenance_site'])` 可运行夹具。

```sh
python3 -IB - <<'PY'
import sys
sys.path.insert(0,'tools/ws63_audio/relay_idle')
import maintenance as m, maintenance_site as s
print(m.digest(m.plan()),s.digest(s.template()))
PY
```

* `quarantine.py` 重放两份旧固件、前像、PAIRS、工作快照及后续受控维护回执。仅文件解析。
* 20261228 的维护窗口在两端双读后过期。保留原目录及
  `relay-idle-maintenance-host-20261228/preimages.out`。审查会按原命令、PID、
  读取范围和哈希重放四份读数，发现旧窗口已推进或文件改变立即停止。
  双读仅作为前像与恢复依据，不延长现场时限。
* `m.freeze(已审阅计划摘要)` 只新建 `artifacts/ws63-audio/relay-idle-window-20261229`。
  `m.preflight()` 给出本次审查输入。核对占用、代次、隔离后，
  `m.capture(独立审查摘要,现场声明)` 才以 AP1 顺序重读 G、T 各一次。
  不打开 UART、不停核、不复位、不写设备。完整应用、分区、尾页、历史均对比原件。
  `m.before_package()` 和 `m.package(审阅摘要)` 仅在两端各三份读数一致后生成本地恢复件。
  从新窗口第一次设备占用见证起仍为一小时，不能沿用旧时间和隔离结论。
* `s.preflight()` 绑定上述回执和两端读数白名单。现场再次确认后，
  `s.capture(独立审查摘要,现场声明)` 仅 AP1 单次读取 T 再 G，第一次异常即停。
  `s.review()` 重放操作、地址、现场数值及 PID。所有回执在新目录 board 下。
  这两组只读操作均不含烧录、重新建链、自动重试或 RF 静默判定。

### IDLE 的分板维护和静止回执

沿用本目录上面的仓库根 `python3 -IB` 入口，以及隔离的固定 305 G、301 T。
先离线核对 `s.review()`。以下四行分别审阅当次 `preflight` 的实际板号、
前序、占用与摘要。禁止自动串联，任何一步异常均保留现场，禁止再调用。
每次实际入口都核对已审阅的完整摘要和真实现场隔离声明。依赖 pyserial、
已锁定的 OpenOCD、J-Link、UART、板端应用及上传工具。输出仅在既有
`relay-idle-window-20261229/` 的 `board` 和阶段回执路径。

| 导入 | 只读文件审查 | 独立设备操作 | 离线回放 |
|---|---|---|---|
| `import maintenance_g as g` | `g.preflight()` | `g.install(摘要,声明)` | `g.review()` |
| `import maintenance_ready as r` | `r.preflight()` | `r.capture(摘要,声明)` | `r.review()` |
| `import maintenance_t as t` | `t.preflight()` | `t.install(摘要,声明)` | `t.review()` |
| 同上 | `t.ready_preflight()` | `t.capture_ready(摘要,声明)` | `t.review_ready()` |

每个 install 只复位和烧写对应板应用一次，监听 84 s 孤板退出并 AP1 回读。
两端开始写入均受同一份前像读取起点后一小时限制。资源采集只短暂停核一次并
确认恢复，无写入、无复位。T 还复核 G 既有完整回执及本次前后占用。
这些采样点不能直接证明连续无线静默、旧 watch 已归还或新双端互通。
主机回归用同目录 `test_maintenance_{g,ready,t}.py` 及原隔离、维护测试。

### IDLE G305 与 T301 的一次双端验证

前提为上述新应用都已单独退出，`t.review_ready()` 和两端查件一致。
沿用系统 Python 3 隔离入口，另需本机 SDK Python 环境及两个封存的 IDLE
归档。固定 23121305 G 客户端和 23121301 T 服务端，115200 UART。
输出在同一个 board 目录，双端原始日志在
`artifacts/ws63-audio/control-relay-idle-g305-20261229-r1/`。

- `import campaign as c` 后 `c.plan()` 仅核验离线程序、工具差分和构建。
  `c.preflight()` 读取两端实际维护与静止回执。手动核对完整内容和
  `c.digest(request)`，确认两个探针和 UART 仍独占，安装后没有其他复位或业务。
  旧 DUE、PAIRS 及单板检查不能授权或触发本入口。
- `c.run(审阅摘要,当次现场声明)` 在前像起算一小时内各检查资源并恢复 CPU，
  读取启动历史，固定先复位 T 再复位 G 一次。保持现用签名镜像，加密双向
  320 B／10 ms，两个各名义 300 帧的源段。60 s 是观察时长。无烧录、
  无 E310、无重试。任一准入或终态异常保留文件，禁止从头重试。
  双端原始终态完整后才允许退出资源快照和只读 Host 记录。
- `c.review()` 离线复核身份及原判据并返回字典。退场通过和媒体通过分别记录。
  观察工具变更可能影响回放，应在变更前保留当次工具。主机验证用
  `test_campaign`，不操作真实设备。

### 续期后的单板回执

2026-12-29 的新窗口在单独进程导入 maintenance_g、maintenance_ready、
maintenance_t 或 campaign 后，调用一次 `receipt_window.bind(模块)` 再按上文
调用其方法。只绑定该模块私有的单板回执路径，不执行任何设备操作。例如

```python
import maintenance_g, receipt_window
print(receipt_window.bind(maintenance_g).review())
```

旧双读仍在 28 日目录。新回读和 UART 从 29 日目录复核。若仅最后的
`solo.evidence` 查错目录，保留原错误并使用离线 review，禁止为此重复烧录。

### 完整退场后的双板换装

`handoff.py` 复用上面的 AP1、串口烧录、判静及 campaign 入口。只适用于有完整退出回执、两个清单和原应用镜像的 301/305。不能从异常中途续写。依赖上面的主机环境和 llvm-nm。仓库根用 `python3 -IB tools/ws63_audio/relay_idle/test_handoff.py` 做离线核对，不使用设备。

每步独立用 `python3 -IB` 在仓库根导入，示例仅读取文件。

```python
import json, sys
from pathlib import Path
sys.path.insert(0, 'tools/ws63_audio/relay_idle')
import handoff as h
p = json.loads(Path(sys.argv[1]).read_text())
plan = h.plan(p)
print(json.dumps(plan, indent=1), h.digest(plan))
```

profile 中 `prior` 为上轮 window、trial、g、tools、expected 和两个 SHA256SUMS 的摘要 window_sha、trial_sha。当前轮用全新目录，g 为物理序号，nodes 按逻辑 node1 G、node2 T 排序，sdk、sdk_sha、sdk_g 和 base 固定构建审查目录、清单、审查时 G 和固件提交。离线在创建设备 Session 前截取同参数 campaign.json，记录目录 offline 及文件摘要 offline_sha，用 h.digest 分别绑定 expected_boards 和 periodic_observer_tools。按物理序号填写 ends 和 spans。每板只写签名应用，`ends[sn]` 等于 0x230000 加签名长度向上取整到 4 KiB，须在分区 32 的右开边界 0x470000 以内。读回和恢复范围的末端 `spans[sn]` 取本次写入末端与该板上次已核验范围末端的较大值。新增扇区须在该板原始备份中全为 FF，且现场整区读与独立尾段复读均逐字节相符。应用缩短时另检全部未写尾段，并保留至下次交接。旧操作器摘要仅供已耗用窗口回放，保留原两档范围限制。

只有在独占、无其他复位和业务、实物和前序确认后，才可向以下操作传入 isolated=True 和已审阅摘要 proof。逐步检查回执，禁止无条件串联。

1. `h.prepare(p,proof,isolated=True)` 短停核核对两板静止、恢复 CPU，运行态 AP1 全区读，生成并检查各自恢复包，无复位或擦写。
2. `h.install(p,proof,sn,isolated=True)` 每次只处理 sn，先 G 后 T。会 nRESET、写该板应用、监听孤板 84 秒、全区读回及短暂停核核对退场并恢复运行。另一板须保持静止。应用缩小时另外读回未改页。
3. `h.pair(p,proof,isolated=True)` 复核两端静止和启动历史，先 T 后 G 各 nRESET 一次。留取双板 60 秒记录。完整终态后短暂停核采样资源并恢复 CPU。每轮各阶段一次，沿用前像起一小时有效期。异常原地保留，不能清空标志重试。
4. `h.review(p)` 仅离线回放。window/board 留恢复包、烧录、AP1 和静止回执，trial 留 UART 和原判据。分别封存 SHA256SUMS。清退完整和媒体失败可以同时成立。
5. 若两板已完成 `h.install` 与 `ready` 静止核验，但尚未执行 `h.pair` 且超过前像起算的一小时时限：先离线生成并核对当前窗口的 `ready` 封存清单摘要 `ready_seal`，再调用 `h.renew_ready(p,proof,ready_seal,isolated=True)`。该入口不重新烧录或复位，仅校验原 `ready` 清单未变、原时限确已过期，并在新的一小时时基下对两板顺序做运行态 AP1 全区、分区、尾页与启动计数重读比对（写入 `board/renew/`），确认隔夜无复位且镜像逐字节未变后，在新的 1 小时有效期内调用 `h.pair(p,proof,isolated=True)` 完成单次双板采集。
6. 若首板 `G` 已完成 `h.install` 与 `ready` 静止核验、`T` 尚未执行 `h.install` 且超过前像起算的一小时时限：先离线生成并核对当前窗口的 `G` 封存清单摘要 `g_seal`，再调用 `h.renew_install_g(p,proof,g_seal,isolated=True)`，在不重刷、不复位的前提下于新时基下顺序重读 `G`（新装镜像）与 `T`（原装镜像）运行态 AP1 全区、分区、尾页与启动计数（写入 `board/renew_g/`），确认无复位且镜像逐字节未变后，在新的 1 小时有效期内继续 `h.install(p,proof,T,isolated=True)` 与 `h.pair(p,proof,isolated=True)`。

### PREHOST 故障后的资源读回

双端已耗用的 60 秒记录若出现 G 未进入 CONNECTED、T 已 CONNECTED 后
reason 28 断开，保留原 `pair` 失败以及 `control-result.json`。仅在同一
小时维护窗仍有效、两端原始 UART 各自证明唯一失败代、无服务绑定、无 PCM、
控制及 HCI 资源已退且没有后续活动时，才使用
`h.prehost_readback(p,proof)` 离线核查。仍需现场隔离与同一原装应用。
显式 `isolated=True` 只运行原有末端资源采样和历史读取，各板短暂停核后立即恢复，
不重启、不刷写、不再发起连接。依赖同上。退场回执带 `prehost=true`，
`h.review(p)` 及下一次前像核对都会重验原失败和快照。该标记不证明正常
RELEASE、控制器持续静止或媒体成功，不能用于有其他未决资源的故障。
