# WS63 G/T 双角色无线证据

从仓库根运行，依赖系统 Python 3.10+、原有音频审计模块、artifacts/ws63-audio
中的 20261206 两次双端 UART 与 20261217 DUE，以及四个对应的 DUE、SERVICE
SDK 构建。输入路径和散列固定在代码中。程序均离线，只读原件，不复位、
烧录、采集或打开设备。归档不全时直接报错，不改用其他窗口。

```sh
d=tools/ws63_audio/relay_radio
python3 -IB "$d/test_relay_quality.py"
python3 -IB "$d/relay_quality.py"
python3 -IB "$d/link_review.py"
```

后两个命令向标准输出写 JSON。前者按角色、方向和本地代次拆分生成、描述符、
正式交付和消费，后者在真实 ELF 核对原厂表、控制入口、码段和 4 MHz 新旧字段。
存档结果见 artifacts/ws63-audio/relay-radio-evidence-20261228。

`opportunity_fold.py` 是测试用的逐事件计数契约。每项需有同一方向和事件的
独立身份。缺频道、缺描述符、无描述符、多描述符分别处理。未接入实测频点，
不能用它将图上允许的频点或 RSSI 推断成该事件实际使用的信道。

方格 G 与 309 T 的 FT2 P0 对照用 `python3 -IB tools/ws63_audio/relay_radio/p0_channels.py --events`。
依赖原 UART、P0 的 52 份方格对象及独立 census 封条，省略 --events 只输出汇总 JSON。
`test_p0_channels.py` 复核事件轴、票据和归还。两条命令均离线，不接入设备。
每一行按 T 事件分列 RXPD、编程票、实际归还票列表，保留无归还与多票归还。
projected_mhz 是按子链 SED 的条件推演，不能当作已实测的收发信道。

### 两段源、发布余量和正式交付

从仓库根用系统 Python 3.10+，只读本机已封存的双端控制采集和对应构建，不接触设备。依赖相邻 ws63_audio 证据模块、原始 UART、清单和 control-result.json。标准输出是 JSON，统计不改变原判定。先执行旧对照和测试。

```sh
d=tools/ws63_audio/relay_radio
python3 -IB "$d/test_pair_delivery.py"
python3 -IB "$d/test_queue_slack.py"
python3 -IB "$d/pair_delivery.py" --idle control-relay-idle-g305-20261229-r1 d8f4ceeea813c978b7bd9862acba46fae0fdc86558e260f42722db19d193f18b
python3 -IB "$d/pair_delivery.py" --reference idle --candidate "$closed_name" "$seal_sha256" "$G_serial" "$G_manifest_sha256" "$T_manifest_sha256"
```

后一句使用 control- 目录基名、该轮 SHA256SUMS 文件摘要、G 物理序列号、node1 与 node2 各自构建 manifest.json 摘要。按方向和 START 比较，同板与换向要分开说明。拒绝缺失的终态、错误代次和无法核对的统计。输出 full_acceptance 固定为 false，首包失配保持原判。

预约 v3 另取两行 QUEUE_SLACK，按 slot 与代次核对受理和收集，给出 250、500、1000、2000 µs 五档及极值。第二代另核实留存前四票的原生接受上界和收集截止，其他票没有逐票身份。v2 只有第二代抽样，不反推全程余量。此量不代表 TXPD 发射或跨机延迟。

### 保留严格拒绝后的分项计数

当完整 UART 在记录的复位边界前多出一条已核对的空闲内存行，或第一代周期装配有取消时，可额外运行下列只读复算。依赖同目录的 Python 3.10+ 工具、封存的双板记录和对应构建。控制结果和 UART 取完整文件校验。命令不访问设备，不写入原目录。

```sh
python3 -IB tools/ws63_audio/relay_radio/pair_counts.py --candidate "$trial" "$seal" "$g" "$node1_manifest_sha" "$node2_manifest_sha"
```

输入与上节候选五项相同。输出为 JSON，保留原判据、严格读者的拒绝和独立的分代计数。非零前缀必须满足 `held_prefix` 的字节和复位次序约束。派发前取消必须与两次暂停、周期层和整轮保管记录同时相符。未确认的差额不填入空口损失。即使计数完整也不产生通过结论。

TURN 继续使用 v3 的 QUEUE_SLACK 口径。queue_slack.timing_digest 将已复核的
通道、会话和投影三份文件摘要绑定到同版 timing 适配器，旧组合仍只接受旧
timing。运行 `python3 -IB tools/ws63_audio/relay_radio/test_queue_slack.py`
核验边界及混版拒绝。TX_TURN 的 matched 不代表空口结果。

### TURN 检查点分账

仅离线读取两端已封控制根、同轮维护根与 SDK 产物。使用 Python 3.10+
标准库，在仓库根执行。下例的控制与维护清单摘要须先同
docs/ws63_audio/native-tx-copy.md 交叉核对。不会操作设备。

```sh
p=tools/ws63_audio/relay_radio
a=artifacts/ws63-audio
git_src=928d2c879a2477ad0777efd71358471ee72b0295
g=305
run=relay-turn-g$g-20261229
trial=control-$run-r1
digest() { sha256sum "$1" | cut -c1-64; }
set -- "$trial" "$(digest "$a/$trial/SHA256SUMS")" "23121$g" \
  c93998589126eca49fcde7031fbba8063493ecb53cc51cc61763f41050f9f884 \
  a646c49f94b80b1f120667e773470d6768d0a755fad4ed9004d86e9b60fab9e2
python3 -IB "$p/turn_counts.py" "$@" "$(digest "$a/$run/SHA256SUMS")" "$git_src"
python3 -IB "$p/pair_counts.py" --candidate "$@"
python3 -IB "$p/test_turn_counts.py"
```

换向用 g=301 重新生成各路径和摘要。输出 JSON。原 pair_delivery 和固件判据
独立保留。缺两段正常生命周期时 turn_counts 只列原判和原因。通过检查时
再核验整区回读与快照、FIFO 至交付分账、TX_TURN 总数及两个 START
各自的边际范围。considered 可重复，different 和失败分类会重叠，未结票
不产生范围。范围端点不可相加推断实际分段命中。历史夹具测试需要封存的
WINDOW 证据，正式统计只读原串口。

### DUPLEX 快速取队和两处 TX 检查

复用上面的 turn_counts.py 命令，输入改用 control-relay-duplex-g{305,301}-日期-r1
和对应两个封存目录的摘要、构建清单摘要，末尾位置参数指定本轮完整提交号。
仅在固定的 D 固件身份下要求两段各两行 TURN_EDGE、三行 RX_CHECKPOINT、
一行 RX_FIFO_WAIT 和已留样的 R1_RX_NOTICE。核验程序只读，不访问设备。
在仓库根执行 python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio。

TURN_EDGE 的每次检查只记录实际遇到的第一条条件。expired 是接管后提交超时，
过早、接管前已过期、已有工作、未准备和 RX 避让另计。RX_CHECKPOINT 的
0/1/2 对应 PUBLIC 前、PUBLIC 后和 source/flush 后，ready 至多取一条。
等待区间从入队结束算到取队，按 250、500、1000、2000、3000 µs 划分，
等号进后一档。active 只指当时通知与取队可对应的同一或紧邻 post，未知另记。
不把 IRQ 最近阶段当作 CPU 耗时或完整因果。分项不得覆盖原封存与正式判据。

### BALANCE 的 SINK_SPLIT

沿用 turn_counts.py 的七个参数，试验名改用 control-relay-balance-g{305,301}-日期-r1。
仅整套 BALANCE 源码及清单匹配时读取两段 SINK_SPLIT。结果在每板 ingress.sink_split.streams。
turn_due、held_due 分别是对应 TURN_EDGE 的 sink、held 子集，rx_due 与 no_hint
互斥且均属于对应 RX_CHECKPOINT 的 play。early_play 只计公开轮询前实际消费，
之后仍可复查并记录决策。dispatch 计公开轮询后持有帧已到期的调用，delivered、late
分别计调用中相应计数有变化的次数，一次调用可同时出现两者。保留原生命周期与交付判定。

### ADVANCE 的 RX_FIFO_PHASE

只读，复用上述 turn_counts.py 七个参数、同次维护摘要、两端 manifest 和
control-relay-advance-g{305,301}-20261229-r1。固件源码提交
`3360cbf513fb8e43640d72977cf50a86987758b8`，独立校验本组 17 个源码位置。
历史 BALANCE 与 DUPLEX 沿用原记录。主机回归用
`python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`，其中
test_advance 以已封存的 BALANCE G305 记录合成边界输入，不生成硬件通过结果。

每个 START 有两行，cross 0 和 1 分别表示 ACTIVE 的同一和紧邻 Host
post/token。n 和 late 依次按缺失、PERIODIC、PUBLIC、FLUSH、ROOT_RX 和
其他入队阶段分组。all 是整段准入迟到中取队已迟、取队后越限、无目标三项。
adjacent 是三个真实检查点使用相邻组提示的次数。两个字段在两行相同，只读
一次。输出见每板 ingress.fifo_phase.streams。未激活的路由及缺证据独立
保留，禁止相加检查次数当作成功交付，不能推定某阶段占用的 CPU 时间。

### AUTHPLAY 的认证后到期消费

同一组只读命令。使用 turn_counts.py 及本节前述七个参数，试验名为
`control-relay-authplay-g{305,301}-20261229-r1`，源码提交为
`d9b30a4934283fb7447c157c6b2f86fc76941aff`。输出见 `ingress.auth_play.streams`。
按原始顺序读取 AUTH_PLAY、SINK_SPLIT，以两次 START、两端固件身份、
父和流代次核对。checked 为到达本地到期消费调用，consumed 仅计核心
已消费有效数据，open 是回调后本地接收仍开放。回调可能请求 STOP。
三个数都不能推定同票 TX 被接管或已发射。提前两处消费总和不得超过该段
有效消费；补零另计。缺项或跨版本拒绝，不改变原严格读者和实板判据。

从仓库根运行 `python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`。
test_authplay 仅合成边界输入，不操作串口或调试器，不修改固件。

### TAILPLAY 的轮尾消费

沿用上述只读命令和七个参数。试验名为
`control-relay-tailplay-g{305,301}-20261229-r1`，源码为
`2dee49d2dcf676e0be2077bdc22c24423bcfc51c`。按提交号、实际生产文件摘要、
目录、节点、报文顺序和流代次核对。每段 TAIL_PLAY 在 AUTH_PLAY 前，
输出见 `ingress.tail_play.streams`。checked 仅计存在匹配队头且已到播放
时刻后的尝试，consumed 不含补零，open 额外要求回调后接收开放且队头
身份不变。与 AUTH 和 PUBLIC 前的提前消费之和不得超过有效消费总数。
队头未借出。不能用该计数推算免于迟到的帧数。重放及单元测试均不操作设备。
### FASTPOLL 的构建身份

对照 f44bb1764 的两个角色时使用上述 `turn_counts.py` 命令，传入该提交的
完整哈希、实际角色清单和采集/维护摘要。沿用 TAILPLAY 的字段、两个
START 的顺序及拒绝条件。queue_slack 另核对 audio_core.c 和 audio_internal.h
的留存字节，防止把同一 UART 格式的其他调度候选归入本轮。没有改变旧提交的
来源清单。输出仍供计数核查，未观测到的交付、退休及无线结果不补推。
在工程根目录运行 `python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`。
只读本地清单和日志，不连接设备。

### OLDTURN 两段等待和首次让行

沿用上方 turn_counts 和 ingress 的离线入口，版本按清单和源文件哈希匹配。
不读设备、不改板端状态，历史固件保留原输出。

UPDATE_TURN 两个 START 各一条。waiting 为第二入口实际进入非空闲更新检查，包含 G。eligible 才通过 T 被动首个更新的快照检查。due 再过真实 FIFO 与原 TURN 余量门，bound 才安装票，之后按发布、过期和其他分账。不能从 waiting 推算能挽回的帧数。

RX_FIRST_BARRIER 每段一条，真实队首原锁同时读出入队时刻。任务保存首次被延后的检查点，后续相同队首不覆盖。进入周期提交时按父、流、RX 代次、句柄、原生计数及入队时标匹配。六项依次为已到期持有帧、即将到期持有帧、已到期消费、无准入提示、提示过时、消费先于准入。三个检查点依次为 PUBLIC 前、后及轮尾。late 为其中准入迟到，early 和 past 按首次观察是否早于交付目标，rest 是无匹配首次延后记录的迟到，不能归为无线丢失。unknown 和 pending 对不齐即证据失败。span 分开记录使用保留参考时的样本、迟到且被拒读钟区间在 FIFO 等待内覆盖交付线、其他合格区间和未归类项。区间不是 IRQ 执行耗时，已过目标后执行和非迟到不能混入覆盖次数。所有新增输出在退休任务中完成。

### RXGAP 的跨轮 FIFO 与 G 端预约

沿用前述 Python 3 的 `turn_counts.py` 命令和两端证据清单，按源码及固件版本
选择解析器。输出在各板 `ingress.rx_cross.streams` 和 `ingress.turn_gap.streams`。
`python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio` 可离线回归。
只读已封存的双板记录，不访问设备或签名密钥，不烧录或复位。

* `rx_cross.py` 每次 START 取原生通知与取队在相邻活动 Host 轮、最终准入迟到
  且 FIFO 等待最长的一笔，并列时保留第一笔。通知和取队的 token、post、
  现有阶段时标及原票据交叉校验。最多保留通知后六个阶段，缺失、历史截断、
  样本截断和没有相邻轮迟到分开报告。阶段墙钟包含抢占。未保留项不补猜。
* `turn_gap.py` 检查 G 在 PUBLIC 后的同轴相邻预约。GAP_BARRIER 的八个槽依次为
  身份、前组、交付、持有、投影、未决、年龄、余量。部分 EARLY 在进入八项
  检查前返回。TURN_GAP 按余量通过、绑定、发布、过期和其他分别核对，
  与 T 旧轴 UPDATE_TURN 分离且受原 TURN 总数约束。通过检查次数与成功发包、
  真实接收应分别统计。任何局部证据都不改变原质量门槛。

### REJOIN 的更新后预约

REJOIN 复用上面的命令和输入。对于该源码与清单，`turn_counts.py`
还要求每次 START 在 GAP_BARRIER 前紧邻一条 TURN_REJOIN。核对父链、
流、次序及检查通过、绑定、发布、过期、其他拒绝五个分项。该组数字只在
G 首次 START 内可能非零。每项已计入 TURN_GAP，连同未绑票的次数也要
分别对得上。缺行、错序、旧镜像多行、子集越界均失败。输出是本地调度
证据，不替代对端正式回调。此读者只访问归档，不接触板子。

### REANCHOR 的精简热路径与运行期重锚

对照 `4c3089f83779583e507bd15feb574114fb7cb023` 与 `control-relay-reanchor-g{305,301}-20261230-r1`
时沿用上述 `turn_counts.py` 七参数入口。UART 布局回归精简 `TAILPLAY`
（禁止输出 `UPDATE_TURN`、`RX_FIRST_BARRIER`、`RX_CROSS`、`TURN_GAP`、
`GAP_BARRIER`、`TURN_REJOIN` 或 `RX_PRIOR_`），同时固定 `audio_control.c`、
`ws63_service_update.{c,h}`、`ws63_service_timing.{c,h}` 与 `ws63_service_channel.{c,h}`
摘要。离线测试仍用 `python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`，不访问设备。

### QUIETLOCK 的无线事件后安静窗源唤醒锁相

对照 `80ca246b137d8d11d4ac06861ec341c64e3326a7` 与 `control-relay-quietlock-g{305,301}-20261230-r1`
时沿用上述 `turn_counts.py` 七参数入口，保持精简 `TAILPLAY` UART 布局，并固定
`audio_pcm_endpoint.c`、`audio_service_session.{c,h}`、`ws63_service_update.{c,h}`、
`ws63_service_timing.{c,h}` 与 `ws63_service_channel.c` 摘要。离线回归执行
`python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`，不连接设备。

### PHASELOCK 的角色门控收敛与跨更新安静窗跟相

对照 `e59e4a404f21baaf16f7a683739d4f01d2ee76c9` 与 `control-relay-phaselock-g{305,301}-20261230-r1`
时沿用上述 `turn_counts.py` 七参数入口，保持精简 `TAILPLAY` UART 布局，固定收敛后的
`audio_pcm_endpoint.c`、`audio_service_session.c`、`ws63_service_update.{c,h}`、
`ws63_service_timing.c` 与 `ws63_service_channel.c` 摘要。离线回归执行
`python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`，不操作设备。

### ROLELOCK 的分角色事件前后安静窗锁相

对照 `1cea7ea577c658b59802d3d1255fb5e94d786df1` 与 `control-relay-rolelock-g{305,301}-20261230-r1`
时沿用上述 `turn_counts.py` 七参数入口，保持精简 `TAILPLAY` UART 布局，固定分角色锁相的
`audio_pcm_endpoint.c`、`audio_service_session.c`、`ws63_service_timing.c` 与
`ws63_service_channel.c` 摘要。离线回归执行
`python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio`，不操作设备。

### PRELOCK 的 T 端提前准备

`9114433f29757579cef229be2457bf3e560e8d4b` 的 301/305 两臂使用
`control-relay-prelock-g{305,301}-20261230-r1` 与原七参数 `turn_counts.py`。
输入为原始 UART、构建 manifest 与封存回执，输出 JSON。继续使用原交付与资源判据。
额外核对 T 的单条 `SOURCE_PREP_GRID`、实际源起点及独立正相位预算，G 不得产生此记录。
输出 `boards[序号].preparation` 分开记录两次 START 的初始偏移和第二段四张成功票。
初始偏移相对该段 `CYCLE_NATIVE.source_after_us`。每票以同一板、同代次、
同票号的 `TX_COLLECT.after_us` 为零点，记录生成完成、发布前后读钟和最小剩余裕量。
负的生成偏移表示提前备好。只从保留的票判断，不能外推全程、实际空口发送或跨板时延。
原读者拒绝的复位前缀仍在报告中，补充取证不改变结果。
用 `python3 -IB -m unittest discover -s tools/ws63_audio/relay_radio` 及
`python3 -B -m unittest discover -s tools/ws63_audio -p test_source_slack.py` 复查。
这些命令只读归档，不会复位或烧录。

### UPDOPEN 的更新等待期旧轴开窗放行

`c1b2b9839b1c308bb4c6457fddb97ef33a6b8341` 与 `control-relay-updopen-g{305,301}-20261231-r1`
保持 PRELOCK 的 T 提前 1500 us 准备、单条 `SOURCE_PREP_GRID` 与 `boards[序号].preparation` 复核，
同时绑定更新期旧轴开窗修复后的 `audio_service_session.c`、`ws63_service_timing.{c,h}` 及
`ws63_service_update.{c,h}` 摘要。离线回归与上述两条 `unittest` 相同。

### DUETURN 的到期播放解耦与同轮即刻补领

`24875a8dadb39d42c46149cabc53204c9ba57012` 与 `control-relay-dueturn-g{305,301}-20261231-r1`
保持 T 提前 1500 us 准备、更新期旧轴开窗放行、单条 `SOURCE_PREP_GRID` 及 `boards[序号].preparation`
复核，同时绑定解除远期暂存 RX 对到期播放封锁并同轮补领 TX 后的 `audio_pcm_endpoint.c`、
`audio_service_session.c` 与 `ws63_service_channel.c` 摘要。离线回归与上述两条 `unittest` 相同。

### MERGETURN 的双角色收益合流与远期接收槽解耦

`d99f2dc08da84ef72d3121bac8b3efa29dfecb77` 与 `control-relay-mergeturn-g{305,301}-20261231-r1`
保持上述准备、更新期开窗、单条 `SOURCE_PREP_GRID` 与 `boards[序号].preparation` 复核，同时绑定
禁止 T 通道前早退、保留非边缘未开窗令牌及解除远期未派发接收槽对当期播放阻断后的 `audio_control.c`、
`audio_pcm_endpoint.c` 与 `audio_core.c` 摘要。离线回归与上述两条 `unittest` 相同。

### OPENWAKE 的待领帧开窗唤醒与通道后接收信用即时结算

`6a2184fffbf7ce06fe6a2fccdbad40a538a456ae` 与 `control-relay-openwake-g{305,301}-20261231-r1`
回退 `audio_core.c` 远期槽放行与 `audio_control.c` T 端早退禁令，保持单条 `SOURCE_PREP_GRID` 及
`boards[序号].preparation` 复核，同时绑定 T 端待领帧 `open_after + 63 us` 开窗闹钟唤醒、通道后
`edge=1` 前未派发 `state=1` 接收槽与 `state=3` 发送完成信用即时结算、收敛 `AFTER_AUTH` 至无暂存 RX
以及更新期禁止 `SOURCE_HANDOFF` 后的 `audio_pcm_endpoint.c`、`audio_service_session.{c,h}`、
`ws63_service_channel.{c,h}`、`ws63_service_timing.{c,h}` 与 `ws63_service_update.{c,h}` 摘要。
离线回归与上述两条 `unittest` 相同。
